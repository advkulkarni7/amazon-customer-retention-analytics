"""Phase 12: dashboard exports for Tableau (spec Section 23; implementation plan, Section 8).

Stage
  dashboard_exports  writes one CSV per dashboard view (src/dashboard_specs.py) to
                     data/public_exports/ in real mode (a temporary folder for
                     fixtures), applying the publication rule: a group under 30
                     accounts has every figure withheld, and one more count is
                     withheld wherever a single withheld cell could be derived from a
                     published total (complementary suppression). Data-quality groups
                     keep their count only (D-050). Every row carries the provisional
                     source label (D-031) and its category-label version (D-046).
                     Distinct-account counts get a total row at each reporting level,
                     recomputed rather than summed. The stage then re-reads every file
                     and reconciles it to DuckDB, writes the export manifest and field
                     definitions, the generated field reference for the build guide,
                     and an Excel cross-check workbook recalculated with Excel.
                     For the Tableau Public web editor, which takes uploaded .xlsx,
                     .csv or .tsv files, it also packs the exports into one .xlsx per
                     dashboard in data/public_exports/tableau/ (one sheet per export,
                     D-064), reads each file back, and runs the same checks on it.
"""

from __future__ import annotations

import re
import tempfile
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from src.config import PROJECT_ROOT, resolve_path, source_label
from src.context import StageContext, StageError
from src.dashboard_specs import CHARTS, DASHBOARDS, DIM, FIELDS, NEVER, NOAGG, SUM, Chart, Export, exports
from src.db import replace_xlsx_if_changed

PROVENANCE = ["analysis_source", "source_status", "provisional_note", "label_version"]
STRUCTURE = ["row_type", "is_suppressed", "is_complementary"]
FIELD_REFERENCE = PROJECT_ROOT / "docs" / "tableau_field_reference.md"
BUILD_GUIDE = PROJECT_ROOT / "docs" / "tableau_build_guide.md"
CROSSCHECK = PROJECT_ROOT / "excel" / "dashboard_crosscheck.xlsx"
IDENTIFIER_COLUMNS = {"customer_id", "survey_responseid", "survey response id", "responseid"}
UPLOAD_SUBDIR = "tableau"                       # data/public_exports/tableau/: one .xlsx per dashboard (D-064)
UPLOAD_MANIFEST = "_tableau_upload_files.csv"
EXTRA_SHEETS = {"M": {"export_manifest": "_export_manifest.csv"}}   # the Methodology page's suppression table
# Tableau Public's documented limits (Tableau Help, "Connect to files" and the Tableau Public FAQ, checked 2026-12-24).
TABLEAU_PUBLIC_MAX_FILE_BYTES = 1024 ** 3
TABLEAU_PUBLIC_MAX_ROWS = 15_000_000
EXCEL_MAX_ROWS = 1_048_576


# --------------------------------------------------------------------------
# Stage
# --------------------------------------------------------------------------

def dashboard_exports(ctx: StageContext) -> None:
    con, cfg = ctx.con, ctx.cfg
    tables = {f"{s}.{t}" for s, t in con.execute("SELECT table_schema, table_name FROM information_schema.tables").fetchall()}
    for needed in ("mart.economics_sensitivity", "mart.forecast_accuracy", "mart.targeting_policy"):
        if needed not in tables:
            raise StageError(f"{needed} does not exist; run the earlier stages first")
    minimum = int(cfg["publication"]["min_accounts_per_group"])
    folder = resolve_path(cfg, "public_exports_dir") if ctx.is_real else Path(tempfile.mkdtemp(prefix="exports_"))
    folder.mkdir(parents=True, exist_ok=True)
    provenance = {"analysis_source": cfg["sources"]["analysis_source"],
                  "source_status": cfg["sources"]["analysis_source_status"], "provisional_note": source_label(cfg)}

    results = []
    for spec in exports(cfg):
        raw = assemble(spec, con, provenance)
        published = suppress(raw, spec, minimum)
        path = folder / f"{spec.name}.csv"
        published.to_csv(path, index=False)
        results.append({"spec": spec, "raw": raw, "published": published, "path": path})
        n_supp = int(published["is_suppressed"].sum())
        n_comp = int(published["is_complementary"].sum())
        ctx.log(f"  {spec.name}: {len(published):,} rows" + (f"; {n_supp} withheld, {n_comp} complementary"
                                                             if n_supp or n_comp else ""))
    write_metadata(folder, results, provenance, cfg)
    uploads = write_upload_files(ctx, folder, results)

    workbook = None
    if ctx.is_real:
        workbook = write_crosscheck(ctx, results)
        FIELD_REFERENCE.write_text(render_field_reference(ctx, results), encoding="utf-8")
    checks = export_checks(ctx, results, workbook, minimum)
    checks += upload_checks(ctx, results, uploads, minimum)
    con.execute("DELETE FROM meta.analysis_checks WHERE run_id = ? AND phase = 12", [ctx.run_id])
    con.executemany("INSERT INTO meta.analysis_checks VALUES (?, 12, ?, ?, ?)",
                    [[ctx.run_id, n, bool(p), d] for n, p, d in checks])
    for name, passed, detail in checks:
        ctx.log(f"  [{'pass' if passed else 'FAIL'}] {name}: {detail}")
    failed = [n for n, p, _ in checks if not p]
    if failed:
        raise StageError(f"Phase 12 checks failed: {', '.join(failed)}")
    if ctx.is_real:
        ctx.log(f"  wrote {len(results)} exports to {folder.relative_to(PROJECT_ROOT).as_posix()}/, "
                f"{len(uploads)} Tableau upload files to {folder.relative_to(PROJECT_ROOT).as_posix()}/{UPLOAD_SUBDIR}/, "
                "docs/tableau_field_reference.md and excel/dashboard_crosscheck.xlsx")


def assemble(spec: Export, con, provenance: dict) -> pd.DataFrame:
    """Group rows, then total rows, with the provenance and structure columns in front. No suppression yet."""
    groups = con.execute(spec.sql).fetchdf()
    integers = [c for c in groups.columns if (pd.api.types.is_integer_dtype(groups[c])
                                             or FIELDS.get(c, ("", DIM))[1] in (NEVER, SUM))
                and not pd.api.types.is_bool_dtype(groups[c])]
    groups.insert(0, "row_type", "group")
    frames = [groups]
    if spec.totals_sql:
        totals = con.execute(spec.totals_sql).fetchdf()
        # The totals queries have no complete ORDER BY, so DuckDB returned them in a different order on each run
        # (D-064): sort by the export's keys, then every other column, so an unchanged result writes unchanged files.
        order = [k for k in spec.keys if k in totals.columns] + [c for c in totals.columns if c not in spec.keys]
        totals = totals.sort_values(order, kind="mergesort", na_position="first").reset_index(drop=True)
        totals.insert(0, "row_type", "total")
        frames.append(totals)
    df = pd.concat(frames, ignore_index=True, sort=False)
    columns = list(groups.columns)
    df = df[columns]
    for col in reversed(PROVENANCE):
        df.insert(0, col, provenance.get(col, spec.label_version))
    df.insert(df.columns.get_loc("row_type") + 1, "is_suppressed", False)
    df.insert(df.columns.get_loc("is_suppressed") + 1, "is_complementary", False)
    return _integers(df, integers)


def _integers(df: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    """Keep whole-number columns as nullable integers, so blank (withheld) cells do not turn them into decimals."""
    for c in columns:
        values = pd.to_numeric(df[c], errors="coerce")
        if (values.dropna() % 1 == 0).all():
            df[c] = values.astype("Int64")
    df.attrs["integers"] = columns
    return df


def _value_columns(spec: Export, df: pd.DataFrame) -> list[str]:
    fixed = set(PROVENANCE) | set(STRUCTURE) | set(spec.keys)
    return [c for c in df.columns if c not in fixed and FIELDS.get(c, ("", DIM))[1] != DIM]


def suppress(raw: pd.DataFrame, spec: Export, minimum: int) -> pd.DataFrame:
    """Withhold every figure of groups (and totals) under the minimum; data-quality groups keep only their count; then,
    wherever a partition has exactly one withheld cell and its total is published, withhold one more additive count
    (or, if no other cell can be withheld, the total itself), repeated until no partition is exposed."""
    df = raw.copy()
    if not spec.size_col:
        return df
    df.attrs["integers"] = raw.attrs.get("integers", [])
    values = _value_columns(spec, df)
    for c in values:                         # nullable integers cannot hold NaN assignments: use floats here
        if str(df[c].dtype) == "Int64":
            df[c] = df[c].astype("float64")
    size = pd.to_numeric(raw[spec.size_col], errors="coerce").astype(float).copy()   # sizes before any blanking
    dq = df[spec.dq_col].eq(True) if spec.dq_col else pd.Series(False, index=df.index)
    primary = size.notna() & (size > 0) & (size < minimum) & ~dq
    df.loc[primary, values] = np.nan
    df.loc[primary, "is_suppressed"] = True
    group = df["row_type"] == "group"
    if spec.dq_col:
        stats = [c for c in values if c != spec.size_col]
        df.loc[group & dq, stats] = np.nan
    if "withheld_in_source" in df.columns:
        source = group & df["withheld_in_source"].eq(True) & ~primary
        df.loc[source, [c for c in spec.additive_cols if c in df.columns]] = np.nan
        df.loc[source, "is_complementary"] = True
    if spec.partition_by and spec.additive_cols:
        additive = [c for c in spec.additive_cols if c in df.columns]
        extra = [] if spec.keep_complementary_rates else values
        while True:
            exposed = exposed_partitions(df, size, spec, dq)
            if not exposed:
                break
            for idx, totals in exposed:
                part = df.loc[idx]
                hidden = part["is_suppressed"] | part["is_complementary"]
                candidates = part[~hidden & (size.loc[idx] > 0) & ~dq.loc[idx]]
                if candidates.empty:
                    df.loc[totals, values] = np.nan            # nothing else to withhold: withhold the total
                    df.loc[totals, "is_suppressed"] = True
                else:
                    pick = size.loc[candidates.index].idxmin()
                    df.loc[pick, additive + extra] = np.nan
                    df.loc[pick, "is_complementary"] = True
    return _integers(df, raw.attrs.get("integers", []))


def exposed_partitions(df: pd.DataFrame, size: pd.Series, spec: Export, dq: pd.Series) -> list[tuple[pd.Index, pd.Index]]:
    """Partitions with exactly one withheld non-zero cell whose total is published (or, with no total row, may be
    derivable from shares): (group row index, matching published total row index)."""
    out = []
    group = df["row_type"] == "group"
    total_rows = df[(df["row_type"] == "total")]
    for key, idx in df[group].groupby(spec.partition_by, dropna=False).groups.items():
        key = key if isinstance(key, tuple) else (key,)
        part = df.loc[idx]
        hidden = (part["is_suppressed"] | part["is_complementary"]) & (size.loc[idx] > 0)
        if int(hidden.sum()) != 1:
            continue
        match = total_rows
        for col, value in zip(spec.partition_by, key):
            if col in match.columns:
                match = match[match[col].isna() | (match[col] == value)]
        if len(match) and match["is_suppressed"].all():
            continue                                            # the total is withheld: nothing can be derived
        out.append((idx, match.index[~match["is_suppressed"]] if len(match) else pd.Index([])))
    return out


def write_metadata(folder: Path, results: list[dict], provenance: dict, cfg: dict) -> None:
    rows, fields = [], []
    for r in results:
        spec, pub = r["spec"], r["published"]
        group = pub[pub["row_type"] == "group"]
        size = pd.to_numeric(group[spec.size_col], errors="coerce") if spec.size_col else pd.Series(dtype=float)
        dq = group[spec.dq_col].eq(True) if spec.dq_col else pd.Series(False, index=group.index)
        published_sizes = size[(size > 0) & ~dq & ~group["is_suppressed"]].dropna() if spec.size_col else size
        rows.append({**provenance, "export": spec.name, "file": f"{spec.name}.csv", "dashboard": spec.dashboard,
                     "title": spec.title, "grain": spec.grain, "label_version": spec.label_version,
                     "rows": len(pub), "total_rows": int((pub["row_type"] == "total").sum()),
                     "size_field": spec.size_col or "", "size_unit": spec.size_unit if spec.size_col else "",
                     "smallest_published_group": float(published_sizes.min()) if len(published_sizes) else None,
                     "withheld_rows": int(pub["is_suppressed"].sum()),
                     "complementary_rows": int(pub["is_complementary"].sum()), "note": spec.note})
        for col in pub.columns:
            description, rule = FIELDS.get(col, ("", ""))
            fields.append({**provenance, "export": spec.name, "field": col, "aggregation": rule,
                           "description": description})
    pd.DataFrame(rows).to_csv(folder / "_export_manifest.csv", index=False)
    pd.DataFrame(fields).to_csv(folder / "_field_definitions.csv", index=False)


# --------------------------------------------------------------------------
# Tableau upload files: one Excel workbook per dashboard (D-064)
# --------------------------------------------------------------------------

def upload_plan() -> dict[str, list[str]]:
    """Dashboard key -> the exports its charts use, in build-guide order. An export used by two dashboards goes in
    both files, so each dashboard is one upload and one data source."""
    plan: dict[str, list[str]] = {}
    for chart in CHARTS:
        names = plan.setdefault(chart.dashboard, [])
        if chart.export not in names:
            names.append(chart.export)
    return {key: plan[key] for key in DASHBOARDS if key in plan}


def upload_file_name(key: str) -> str:
    title = re.sub(r"^\d+\s+", "", DASHBOARDS[key])
    return f"dashboard_{key.lower()}_{re.sub(r'[^a-z0-9]+', '_', title.lower()).strip('_')}.xlsx"


def _excel_value(sheet, value: Any) -> Any:
    """A cell value openpyxl stores with the right Excel type; blanks stay empty cells (withheld is blank, never 0)."""
    from openpyxl.cell import WriteOnlyCell
    if value is None or (not isinstance(value, str) and pd.isna(value)) or (isinstance(value, str) and value == ""):
        return None
    if isinstance(value, (pd.Timestamp, datetime)):
        value = pd.Timestamp(value)
        return value.date() if value == value.normalize() else value.to_pydatetime()
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, (np.floating, Decimal)):
        return float(value)
    if isinstance(value, str) and value.startswith("="):
        cell = WriteOnlyCell(sheet, value=value)
        cell.data_type = "s"                    # text, never a formula
        return cell
    return value


def write_upload_files(ctx: StageContext, folder: Path, results: list[dict]) -> list[dict]:
    """Write one .xlsx per dashboard to <exports>/tableau/: one sheet per export (named as the export, holding its
    published rows exactly as in the CSV), and a manifest of files and sheets. Files whose content is unchanged are
    left as they are."""
    from openpyxl import Workbook

    out_dir = folder / UPLOAD_SUBDIR
    out_dir.mkdir(parents=True, exist_ok=True)
    by_name = {r["spec"].name: r for r in results}
    files, manifest = [], []
    for key, names in upload_plan().items():
        target = out_dir / upload_file_name(key)
        wb = Workbook(write_only=True)
        wb.properties.title = f"Tableau upload file: {DASHBOARDS[key]}"
        wb.properties.subject = source_label(ctx.cfg)
        wb.properties.creator = "run_pipeline.py (stage dashboard_exports)"
        for name in names:
            pub = by_name[name]["published"]
            sheet = wb.create_sheet(name)
            sheet.append(list(pub.columns))
            for record in pub.itertuples(index=False, name=None):
                sheet.append([_excel_value(sheet, v) for v in record])
            manifest.append({"dashboard": DASHBOARDS[key], "file": target.name, "sheet": name, "rows": len(pub),
                             "label_version": by_name[name]["spec"].label_version,
                             "provisional_note": source_label(ctx.cfg)})
        for name, csv_name in EXTRA_SHEETS.get(key, {}).items():
            extra = pd.read_csv(folder / csv_name)
            sheet = wb.create_sheet(name)
            sheet.append(list(extra.columns))
            for record in extra.itertuples(index=False, name=None):
                sheet.append([_excel_value(sheet, v) for v in record])
            manifest.append({"dashboard": DASHBOARDS[key], "file": target.name, "sheet": name, "rows": len(extra),
                             "label_version": f"(copy of {csv_name})", "provisional_note": source_label(ctx.cfg)})
        temporary = target.with_name(target.stem + ".tmp.xlsx")
        wb.save(temporary)
        changed = replace_xlsx_if_changed(temporary, target)
        sheets = names + list(EXTRA_SHEETS.get(key, {}))
        files.append({"key": key, "path": target, "sheets": sheets, "changed": changed})
        ctx.log(f"  {UPLOAD_SUBDIR}/{target.name}: {len(sheets)} sheets" + ("" if changed else " (unchanged)"))
    pd.DataFrame(manifest).to_csv(out_dir.parent / UPLOAD_MANIFEST, index=False)
    return files


def read_upload_file(path: Path) -> dict[str, pd.DataFrame]:
    """Each sheet with the cell types the file stores (as Tableau reads them). pandas.read_excel is not used: it
    turns a true/false column with blank cells into 1.0/0.0."""
    from openpyxl import load_workbook

    def all_of(values: pd.Series, test) -> bool:
        return bool(len(values)) and bool(values.map(test).all())

    wb = load_workbook(path, read_only=True, data_only=True)
    frames: dict[str, pd.DataFrame] = {}
    for sheet in wb.worksheets:
        rows = [list(r) for r in sheet.iter_rows(values_only=True)]
        header = rows[0] if rows else []
        body = [(r + [None] * len(header))[:len(header)] for r in rows[1:]]
        df = pd.DataFrame(body, columns=header, dtype=object)
        for col in df.columns:
            values = df[col].dropna()
            if values.empty:
                df[col] = np.nan
            elif all_of(values, lambda v: isinstance(v, bool)):
                if len(values) == len(df):
                    df[col] = df[col].astype(bool)          # with blanks it stays True/False/None
            elif all_of(values, lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)):
                df[col] = pd.to_numeric(df[col])
            elif all_of(values, lambda v: isinstance(v, datetime)):
                df[col] = pd.to_datetime(df[col])
        frames[sheet.title] = df
    wb.close()
    return frames


def _cells_differ(published: pd.DataFrame, sheet: pd.DataFrame) -> int:
    """Cells that differ between an export and its sheet: blanks must be blank in both, numbers equal to 12
    significant digits (Excel stores 15-17), everything else equal as text."""
    if list(published.columns) != list(sheet.columns) or len(published) != len(sheet):
        return -1
    bad = 0
    for col in published.columns:
        a = _normal(published[col]).reset_index(drop=True)            # empty text is a blank cell, as in the CSV
        b = _file_values(sheet[col]).reset_index(drop=True)
        blank_a, blank_b = a.isna(), b.isna()
        bad += int((blank_a != blank_b).sum())
        both = ~blank_a & ~blank_b
        if pd.api.types.is_numeric_dtype(b) and not pd.api.types.is_bool_dtype(b):
            expected = pd.to_numeric(a[both], errors="coerce").astype(float)     # DuckDB decimals included
            ok = np.isclose(expected, b[both].astype(float), rtol=1e-12, atol=0)
            bad += int((~ok).sum())
        else:
            bad += int((a[both].map(_norm) != b[both].map(_norm)).sum())
    return bad


def upload_checks(ctx: StageContext, results: list[dict], uploads: list[dict], minimum: int) -> list[tuple[str, bool, str]]:
    """Read every upload file back and check it: the right sheets in the right file, within Tableau Public's
    limits, identical to the CSV exports (withheld cells blank), then the full Phase 12 checks again on the sheets."""
    by_name = {r["spec"].name: r for r in results}
    plan = upload_plan()
    layout, differ, package, chart_sets = [], [], [], []
    sizes, total_rows, sheets = [], 0, 0
    for upload in uploads:
        path, key = upload["path"], upload["key"]
        frames = read_upload_file(path)
        sizes.append(path.stat().st_size)
        if path.stat().st_size > TABLEAU_PUBLIC_MAX_FILE_BYTES:
            layout.append(f"{path.name} is over 1 GB")
        extras = EXTRA_SHEETS.get(key, {})
        if list(frames) != plan[key] + list(extras):
            layout.append(f"{path.name} sheets {list(frames)} instead of {plan[key] + list(extras)}")
        for name, frame in frames.items():
            sheets += 1
            total_rows += len(frame)
            if len(frame) + 1 > EXCEL_MAX_ROWS:
                layout.append(f"{path.name}:{name} has more rows than an Excel sheet holds")
            if name in extras:                          # a copy of a metadata CSV: identical, no export checks
                bad = _cells_differ(pd.read_csv(path.parent.parent / extras[name]), frame)
                if bad:
                    differ.append(f"{path.name}:{name} ({'shape or columns' if bad < 0 else f'{bad} cells'})")
                continue
            if name not in by_name:
                layout.append(f"{path.name}:{name} is not an export")
                continue
            for col in ("is_suppressed", "is_complementary"):
                if col in frame.columns and frame.empty:
                    frame[col] = frame[col].astype(bool)        # no rows (synthetic fixtures): nothing to read back
                elif col in frame.columns and not pd.api.types.is_bool_dtype(frame[col]):
                    layout.append(f"{path.name}:{name}.{col} did not read back as true/false")
            bad = _cells_differ(by_name[name]["published"], frame)
            if bad:
                differ.append(f"{path.name}:{name} ({'shape or columns' if bad < 0 else f'{bad} cells'})")
            package.append({**by_name[name], "published": frame, "frame": frame})
        chart_sets.append((frames, [c for c in CHARTS if c.dashboard == key]))
    missing = sorted(set(by_name) - {n for names in plan.values() for n in names})
    if missing:
        layout.append(f"exports in no upload file: {missing}")
    if total_rows > TABLEAU_PUBLIC_MAX_ROWS:
        layout.append(f"{total_rows:,} rows is over Tableau Public's 15 million rows per workbook")
    checks = [("Tableau upload files: one per dashboard, holding exactly its charts' exports", not layout,
               f"{len(uploads)} files, {sheets} sheets, {total_rows:,} rows, {sum(sizes) / 1024:,.0f} KB in all "
               f"(largest {max(sizes, default=0) / 1024:,.0f} KB); Tableau Public accepts .xlsx up to 1 GB per file "
               "and 15 million rows per workbook" + (f"; problems: {layout}" if layout else "")),
              ("Tableau upload files: every sheet is identical to its CSV file, withheld cells blank", not differ,
               f"{sheets} sheets compared cell by cell" + (f"; differ: {differ}" if differ else ""))]
    if layout or differ:
        return checks
    return checks + export_checks(ctx, package, None, minimum, prefix="Tableau upload files: ", chart_sets=chart_sets)


# --------------------------------------------------------------------------
# Reconciliation and checks
# --------------------------------------------------------------------------

def _normal(series: pd.Series) -> pd.Series:
    """Database values as they read back from CSV: dates as ISO text, empty text as blank."""
    if pd.api.types.is_datetime64_any_dtype(series):
        return series.dt.strftime("%Y-%m-%d").where(series.notna(), None)
    if series.dtype == object:
        return series.where(~series.map(lambda v: isinstance(v, str) and v == ""), None)
    return series


def _file_values(series: pd.Series) -> pd.Series:
    """Values as read back from a file: dates (which Excel stores as dates) as ISO text, like the CSV."""
    if pd.api.types.is_datetime64_any_dtype(series):
        return series.dt.strftime("%Y-%m-%d").where(series.notna(), None)
    return series


def reconcile(spec: Export, raw: pd.DataFrame, path: Path | pd.DataFrame) -> list[str]:
    """The file (a CSV path, or a sheet already read from an upload file) against DuckDB: same rows in the same
    order; every published cell equals the database value; every blank cell is blank in the database or belongs to a
    withheld row."""
    problems: list[str] = []
    csv = path if isinstance(path, pd.DataFrame) else pd.read_csv(path, keep_default_na=True)
    if len(csv) != len(raw) or list(csv.columns) != list(raw.columns):
        return [f"{spec.name}: shape {csv.shape} vs {raw.shape} or columns differ"]
    withheld = csv["is_suppressed"].astype(bool) | csv["is_complementary"].astype(bool)
    if spec.dq_col:
        withheld |= csv[spec.dq_col].eq(True)
    for col in raw.columns:
        if col in STRUCTURE:
            continue
        expected = _normal(raw[col])
        got = _file_values(csv[col])
        both = got.notna() & expected.notna()
        if pd.api.types.is_numeric_dtype(got) and not pd.api.types.is_bool_dtype(got):
            exp_num = pd.to_numeric(expected, errors="coerce").astype(float)
            ok = np.isclose(got[both].astype(float), exp_num[both], rtol=1e-9, atol=1e-12)
            bad = int((~ok).sum())
        else:
            bad = int((got[both].astype(str).str.lower() != expected[both].astype(str).str.lower()).sum())
        if bad:
            problems.append(f"{spec.name}.{col}: {bad} published cells differ from DuckDB")
        appeared = got.notna() & expected.isna()
        if appeared.any():
            problems.append(f"{spec.name}.{col}: {int(appeared.sum())} cells filled that are blank in DuckDB")
        blanked = got.isna() & expected.notna() & ~withheld
        if blanked.any():
            problems.append(f"{spec.name}.{col}: {int(blanked.sum())} cells blank without being withheld")
    return problems


def export_checks(ctx: StageContext, results: list[dict], workbook: dict | None, minimum: int, prefix: str = "",
                  chart_sets: list[tuple[dict[str, pd.DataFrame], list[Chart]]] | None = None) -> list[tuple[str, bool, str]]:
    """The Phase 12 checks. With `prefix` and `chart_sets` they run on the sheets read back from the Tableau upload
    files: each result's `frame` is what the file holds, and each chart is checked in its own dashboard's file."""
    con = ctx.con
    checks: list[tuple[str, bool, str]] = []

    problems = [p for r in results
                for p in reconcile(r["spec"], r["raw"], r["frame"] if "frame" in r else r["path"])]
    rows = sum(len(r["published"]) for r in results)
    checks.append((prefix + "every export reconciles to DuckDB", not problems,
                   f"{len(results)} exports, {rows:,} rows re-read and compared; {len(problems)} problems"
                   + (f" (first: {problems[0]})" if problems else "")))

    small = []
    smallest: dict[str, float] = {}
    for r in results:
        spec, pub = r["spec"], r["published"]
        if not spec.size_col:
            continue
        rows_ = pub[(pub["row_type"] == "group") & ~pub["is_suppressed"].astype(bool)]
        if spec.dq_col:
            rows_ = rows_[~rows_[spec.dq_col].eq(True)]
        # Groups whose figures are shown: the size is published, or (complementary) the rates are.
        raw_size = pd.to_numeric(r["raw"].loc[rows_.index, spec.size_col], errors="coerce").astype(float)
        shown = raw_size[raw_size > 0]
        if len(shown):
            smallest[spec.size_unit] = min(smallest.get(spec.size_unit, np.inf), float(shown.min()))
            if shown.min() < minimum:
                small.append(f"{spec.name} ({shown.min():g})")
        totals = pd.to_numeric(pub.loc[(pub["row_type"] == "total") & ~pub["is_suppressed"], spec.size_col],
                               errors="coerce").astype(float).dropna()
        totals = totals[totals > 0]
        if len(totals) and totals.min() < minimum:
            small.append(f"{spec.name} total ({totals.min():g})")
    checks.append((prefix + f"no published group under {minimum} accounts", not small,
                   "; ".join(f"smallest {u}: {v:,.0f}" for u, v in sorted(smallest.items()))
                   + (f"; under the minimum: {', '.join(small)}" if small else "")))

    derivable = []
    for r in results:
        spec, pub, raw = r["spec"], r["published"], r["raw"]
        if not (spec.partition_by and spec.additive_cols and spec.size_col):
            continue
        size = pd.to_numeric(raw[spec.size_col], errors="coerce").astype(float)
        dq = pub[spec.dq_col].eq(True) if spec.dq_col else pd.Series(False, index=pub.index)
        exposed = exposed_partitions(pub, size, spec, dq)
        if exposed:
            derivable.append(f"{spec.name} ({len(exposed)})")
    checks.append((prefix + "no withheld count can be derived from a published total (complementary suppression)",
                   not derivable, f"{sum(1 for r in results if r['spec'].partition_by)} partitioned exports; "
                                  + (", ".join(derivable) if derivable else "no exposed partition")))

    sums = []
    for name, col in ([] if prefix else (("d5_rfm_segments", "accounts"), ("d5_account_composition", "participants"),
                      ("d6_category_mix", "accounts"), ("d5_rfm_migration", "accounts"))):
        r = next((x for x in results if x["spec"].name == name), None)
        if r is None:
            continue
        raw, spec = r["raw"], r["spec"]
        g = raw[raw["row_type"] == "group"].groupby(spec.partition_by, dropna=False)[col].sum()
        keys = [k for k in spec.partition_by if k in raw.columns]
        t = raw[raw["row_type"] == "total"].set_index(keys)[col]
        joined = pd.concat([g.rename("groups"), t.rename("total")], axis=1)
        bad = joined[(joined["groups"] - joined["total"]).abs() > 1e-9]
        if len(bad):
            sums.append(f"{name} ({len(bad)})")
    if not prefix:
        checks.append(("partition groups add up to their independently computed total rows", not sums,
                       "rfm segments, account composition, category mix, rfm migration"
                       + (f"; differ: {', '.join(sums)}" if sums else "")))

    ids = {r[0] for r in con.execute("SELECT customer_id FROM core.dim_customer").fetchall()}
    leaks = []
    for r in results:
        pub = r["published"]
        if IDENTIFIER_COLUMNS & {c.lower() for c in pub.columns}:
            leaks.append(f"{r['spec'].name} (column)")
        for col in pub.columns:
            if pub[col].dtype == object and pub[col].isin(ids).any():
                leaks.append(f"{r['spec'].name}.{col}")
    checks.append((prefix + "no customer identifiers in any export", not leaks,
                   f"{len(ids):,} identifiers searched in {len(results)} exports" + (f"; found: {leaks}" if leaks else "")))

    undefined = sorted({f"{r['spec'].name}.{c}" for r in results for c in r["published"].columns if c not in FIELDS})
    rules = {}
    for r in results:
        for c in r["published"].columns:
            rule = FIELDS.get(c, ("", ""))[1]
            rules[rule] = rules.get(rule, 0) + 1
    checks.append((prefix + "every field has a definition and an aggregation rule", not undefined,
                   ", ".join(f"{k}: {v}" for k, v in sorted(rules.items())) + (f"; undefined: {undefined}" if undefined else "")))

    label = source_label(ctx.cfg)
    unlabelled = [r["spec"].name for r in results
                  if not set(PROVENANCE) <= set(r["published"].columns)
                  or (r["published"]["provisional_note"] != label).any()]
    checks.append((prefix + "every export carries the source label on every row", not unlabelled,
                   f"{len(results)} exports" + (f"; missing: {unlabelled}" if unlabelled else "")))

    dq_bad = []
    for r in results:
        spec, pub = r["spec"], r["published"]
        if not spec.dq_col:
            continue
        rows_ = pub[(pub["row_type"] == "group") & pub[spec.dq_col].eq(True)]
        stats = [c for c in _value_columns(spec, pub) if c != spec.size_col]
        if rows_[stats].notna().any().any():
            dq_bad.append(spec.name)
    checks.append((prefix + "data-quality groups carry a count and no figures (D-050)", not dq_bad,
                   "account composition" + (f"; figures found: {dq_bad}" if dq_bad else "")))

    if chart_sets is None:
        chart_sets = [({r["spec"].name: r["published"] for r in results}, CHARTS)]
    chart_issues = [p for frames, charts in chart_sets for p in chart_problems(frames, charts)]
    uncovered = sorted(guide_exports() - {c.export for c in CHARTS}) if BUILD_GUIDE.is_file() and not prefix else []
    if ctx.is_real or not chart_issues:
        checks.append((prefix + "every build-guide chart finds its fields, rows and published values",
                       not chart_issues and not uncovered,
                       f"{len(CHARTS)} charts over {len({c.export for c in CHARTS})} exports"
                       + (f"; {len(chart_issues)} problems, first: {chart_issues[0]}" if chart_issues else "")
                       + (f"; guide exports without chart requirements: {uncovered}" if uncovered else "")))
    else:                                   # the synthetic fixtures are too small to fill most charts
        checks.append((prefix + "build-guide charts on the synthetic fixtures (not required)", True,
                       f"{len(CHARTS) - len({p.split(':')[0] for p in chart_issues})} of {len(CHARTS)} charts filled"))

    duplicate_keys = []
    for r in results:
        spec, pub = r["spec"], r["published"]
        if spec.keys:
            groups = pub[pub["row_type"] == "group"]
            dup = groups.duplicated(subset=spec.keys).sum()
            if dup:
                duplicate_keys.append(f"{spec.name} ({dup})")
    checks.append((prefix + "export keys are unique", not duplicate_keys,
                   f"{len(results)} exports" + (f"; duplicates: {', '.join(duplicate_keys)}" if duplicate_keys else "")))

    if workbook is not None:
        if not workbook["recalculated"]:
            checks.append(("Excel cross-check sheets agree with DuckDB", False, workbook["message"]))
        else:
            checks.append(("Excel cross-check sheets agree with DuckDB", not workbook["differences"],
                           f"{workbook['compared']} totals recomputed by Excel formulas over the export data; "
                           f"{len(workbook['differences'])} differ"
                           + (f" (first: {workbook['differences'][0]})" if workbook["differences"] else "")))
    return checks


# --------------------------------------------------------------------------
# Excel cross-check workbook
# --------------------------------------------------------------------------

def write_crosscheck(ctx: StageContext, results: list[dict]) -> dict:
    """One sheet per export with summable fields (its published rows as values) and a Checks sheet whose Excel
    formulas recompute row counts and totals from those rows; each is compared with the same total computed in
    DuckDB."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    from src.economics_workbook import FONT, NAVY, WHITE, recalculate_with_excel

    wb = Workbook()
    readme = wb.active
    readme.title = "README"
    readme.column_dimensions["A"].width = 120
    for i, text in enumerate([
            "Dashboard export cross-check (Phase 12)", source_label(ctx.cfg) + f" Run {ctx.run_id}.",
            "Each data sheet holds an export's published rows as written to data/public_exports/. The Checks sheet "
            "recomputes the number of rows and the totals of summable fields with Excel formulas (COUNTA, SUMIFS) and "
            "compares them with the same totals computed in DuckDB from the database, with withheld cells left out.",
            "Distinct-account fields are never summed: the check compares each total row with DuckDB instead."], start=1):
        readme.cell(i, 1, text).font = Font(name=FONT, bold=i <= 2, size=10)
    checks_ws = wb.create_sheet("Checks")
    headers = ["Export", "Measure", "Excel (formula over the export rows)", "DuckDB", "Difference", "Result"]
    for j, h in enumerate(headers, start=1):
        c = checks_ws.cell(1, j, h)
        c.font = Font(name=FONT, bold=True, color=WHITE, size=10)
        c.fill = PatternFill("solid", fgColor=NAVY)
    for col, width in zip("ABCDEF", (30, 46, 24, 24, 14, 10)):
        checks_ws.column_dimensions[col].width = width
    expected: list[tuple[int, float]] = []
    row = 2
    for r in results:
        spec, pub, raw = r["spec"], r["published"], r["raw"]
        if not spec.excel_sum_cols:
            continue
        sheet = wb.create_sheet(spec.name[:31])
        cols = list(pub.columns)
        for j, c in enumerate(cols, start=1):
            sheet.cell(1, j, c).font = Font(name=FONT, bold=True, size=10)
        for i, rec in enumerate(pub.itertuples(index=False), start=2):
            for j, v in enumerate(rec, start=1):
                if v is None or (not isinstance(v, str) and pd.isna(v)):
                    continue
                if isinstance(v, (pd.Timestamp, datetime)):
                    v = v.date()
                elif isinstance(v, (np.integer,)):
                    v = int(v)
                elif isinstance(v, (np.floating,)):
                    v = float(v)
                elif isinstance(v, (np.bool_,)):
                    v = bool(v)
                sheet.cell(i, j, v)
        n = len(pub) + 1
        type_col = get_column_letter(cols.index("row_type") + 1)
        ref = f"'{sheet.title}'"
        measures = [("rows", f"=COUNTA({ref}!A2:A{n})", float(len(raw)))]
        for c in spec.excel_sum_cols:
            letter = get_column_letter(cols.index(c) + 1)
            raw_values = pd.to_numeric(raw[c], errors="coerce")
            published_values = raw_values.where(pub[c].notna())
            measures.append((f"sum of {c}, published group rows",
                             f'=SUMIFS({ref}!{letter}2:{letter}{n},{ref}!{type_col}2:{type_col}{n},"group")',
                             float(published_values[raw["row_type"] == "group"].sum())))
            if (raw["row_type"] == "total").any():
                measures.append((f"sum of {c}, total rows",
                                 f'=SUMIFS({ref}!{letter}2:{letter}{n},{ref}!{type_col}2:{type_col}{n},"total")',
                                 float(raw_values[raw["row_type"] == "total"].sum())))
        for label, formula, value in measures:
            checks_ws.cell(row, 1, spec.name)
            checks_ws.cell(row, 2, label)
            checks_ws.cell(row, 3, formula)
            checks_ws.cell(row, 4, value)
            checks_ws.cell(row, 5, f"=C{row}-D{row}")
            checks_ws.cell(row, 6, f'=IF(ABS(E{row})<=MAX(0.005,ABS(D{row})*1E-9),"agree","DIFFER")')
            expected.append((row, value))
            row += 1
    checks_ws.cell(1, 8, "Summary").font = Font(name=FONT, bold=True, size=10)
    checks_ws.cell(2, 8, f'=IF(COUNTIF(F2:F{row - 1},"DIFFER")=0,"All "&COUNTA(F2:F{row - 1})&" checks agree",'
                         f'COUNTIF(F2:F{row - 1},"DIFFER")&" checks differ")')
    checks_ws.column_dimensions["H"].width = 30
    CROSSCHECK.parent.mkdir(parents=True, exist_ok=True)
    wb.save(CROSSCHECK)
    ok, message = recalculate_with_excel(CROSSCHECK)
    result: dict[str, Any] = {"recalculated": ok, "message": message, "compared": len(expected), "differences": []}
    if ok:
        from openpyxl import load_workbook
        values = load_workbook(CROSSCHECK, data_only=True)["Checks"]
        for r_, want in expected:
            got = values.cell(r_, 3).value
            if not isinstance(got, (int, float)) or abs(got - want) > max(0.005, abs(want) * 1e-9):
                result["differences"].append(f"{values.cell(r_, 1).value} {values.cell(r_, 2).value}: Excel {got}, "
                                             f"DuckDB {want}")
        result["summary"] = values.cell(2, 8).value
    ctx.log(f"  cross-check workbook: {message}")
    return result


# --------------------------------------------------------------------------
# Generated field reference for the build guide
# --------------------------------------------------------------------------

def render_field_reference(ctx: StageContext, results: list[dict]) -> str:
    out = ["# Tableau field reference (generated)\n",
           f"> **{source_label(ctx.cfg)}**\n>\n> Generated {datetime.now(timezone.utc):%Y-%m-%d} by `python run_pipeline.py` "
           f"(stage `dashboard_exports`, run `{ctx.run_id}`). Companion to "
           "[tableau_build_guide.md](tableau_build_guide.md). The same content is in "
           "`data/public_exports/_field_definitions.csv` and `_export_manifest.csv`. For the Tableau Public web editor, "
           f"each export is also a sheet of its dashboard's upload file in `data/public_exports/{UPLOAD_SUBDIR}/` "
           "(build guide, Section 5).\n",
           "Aggregation rules: **SUM** additive (safe to sum across the export's rows within one filter context); "
           "**NEVER SUM** distinct accounts or overlapping counts (use the `row_type = total` row, or show one row at "
           "a time); **DO NOT AGGREGATE** rates, ratios, indices, medians and interval bounds (show per row; set the "
           "default aggregation to Attribute or Minimum on a single row); **DIMENSION** keys and labels.\n"]
    never = sorted({c for r in results for c in r["published"].columns if FIELDS.get(c, ("", ""))[1] == NEVER})
    out.append("## Fields that must never be summed in Tableau\n")
    out.append(", ".join(f"`{c}`" for c in never) + "\n")
    out.append("Set their default aggregation to **Attribute** (or Minimum) if the editor offers a default "
               "aggregation; in any case use `ATTR()` (or `MIN()` on a single row) in each view, never `SUM()`, and "
               "read totals from the `row_type = total` rows.\n")
    files: dict[str, list[str]] = {}
    for key, names in upload_plan().items():
        for name in names:
            files.setdefault(name, []).append(upload_file_name(key))
    by_dashboard: dict[str, list[dict]] = {}
    for r in results:
        by_dashboard.setdefault(r["spec"].dashboard, []).append(r)
    for dashboard, items in by_dashboard.items():
        out.append(f"## {dashboard}\n")
        for r in items:
            spec, pub = r["spec"], r["published"]
            out.append(f"### `{spec.name}.csv`: {spec.title}\n")
            out.append("Upload file: " + ", ".join(f"`{f}`" for f in files.get(spec.name, [])) + ".\n")
            details = [f"grain: {spec.grain}", f"{len(pub):,} rows", f"labels: {spec.label_version}"]
            if spec.size_col:
                details.append(f"group size: `{spec.size_col}` ({spec.size_unit})")
                withheld, comp = int(pub["is_suppressed"].sum()), int(pub["is_complementary"].sum())
                if withheld or comp:
                    details.append(f"{withheld} rows withheld, {comp} complementary")
            if (pub["row_type"] == "total").any():
                details.append(f"{int((pub['row_type'] == 'total').sum())} total rows")
            out.append("; ".join(details) + ".")
            if spec.note:
                out.append(f" {spec.note}")
            out.append("\n")
            fields = [c for c in pub.columns if c not in PROVENANCE and c not in STRUCTURE]
            out.append("| Field | Aggregation | Meaning |\n| --- | --- | --- |")
            out.extend(f"| `{c}` | {FIELDS[c][1]} | {FIELDS[c][0]} |" for c in fields if c in FIELDS)
            out.append("")
    out.append("Every file also has `analysis_source`, `source_status`, `provisional_note`, `label_version`, "
               "`row_type`, `is_suppressed` and `is_complementary`.\n")
    return "\n".join(out) + "\n"


# --------------------------------------------------------------------------
# Build guide against exports (also used by tests/test_dashboard_exports.py)
# --------------------------------------------------------------------------

def _norm(value: Any) -> str | None:
    """Cell values compared the same way whether they come from DuckDB or from the CSV files."""
    if value is None or (not isinstance(value, str) and pd.isna(value)):
        return None
    if isinstance(value, (bool, np.bool_)) or (isinstance(value, str) and value in ("True", "False")):
        return str(value).lower()
    if isinstance(value, (pd.Timestamp, datetime)):
        return value.strftime("%Y-%m-%d")
    if hasattr(value, "isoformat") and not isinstance(value, str):
        return value.isoformat()
    try:
        return repr(float(value))
    except (TypeError, ValueError):
        return str(value)


def chart_problems(frames: dict[str, pd.DataFrame], charts: list[Chart] | None = None) -> list[str]:
    """Every chart in the build guide finds its fields, the rows its filters select, and published values in them."""
    problems = []
    for chart in CHARTS if charts is None else charts:
        df = frames.get(chart.export)
        label = f"Dashboard {chart.dashboard} – {chart.name} ({chart.export})"
        if df is None:
            problems.append(f"{label}: export missing")
            continue
        missing = [f for f in chart.fields + chart.measures if f not in df.columns]
        missing += [c for c, _ in chart.rows if c not in df.columns]
        if missing:
            problems.append(f"{label}: fields missing {sorted(set(missing))}")
            continue
        base = df[df["row_type"] == chart.row_type]
        subsets = [(None, base)] if not chart.rows else [
            (f"{col} = {value}", base[base[col].map(_norm) == _norm(value)]) for col, values in chart.rows for value in values]
        for where, sub in subsets:
            if sub.empty:
                problems.append(f"{label}: no {chart.row_type} rows" + (f" where {where}" if where else ""))
                continue
            for measure in chart.measures:
                if sub[measure].notna().sum() == 0:
                    problems.append(f"{label}: {measure} has no published value" + (f" where {where}" if where else ""))
    return problems


def guide_exports(path: Path = BUILD_GUIDE) -> set[str]:
    """Export files named in the dashboard section of the build guide."""
    text = path.read_text(encoding="utf-8")
    start = re.search(r"^## \d+\. Dashboards", text, flags=re.M)
    end = re.search(r"^## ", text[start.end():], flags=re.M) if start else None
    if start is None or end is None:
        raise ValueError(f"{path.name}: no 'Dashboards' section followed by another section")
    section = text[start.start():start.end() + end.start()]
    return set(re.findall(r"`((?:d[1-6]|m)_[a-z0-9_]+)`", section))
