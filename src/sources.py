"""Phase 1: source files, CPI download, source register and raw loading.

The Harvard files are downloaded manually in a browser and the Kaggle copy is
extracted unchanged from Kaggle's public archive (decision D-027); the pipeline
only reads them. Which copy feeds the analysis is set by
sources.analysis_source (Kaggle, provisionally, until the Harvard comparison
passes: decision D-031). The CPI series is public and is downloaded once by the
pipeline if it is not already stored.

Raw tables keep every column as text, exactly as delivered, plus the row's
position in the file (source_row). Only the raw layer holds the full survey;
later layers keep the approved survey fields only (decision D-022).
"""

from __future__ import annotations

import csv
import hashlib
import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.config import ANALYSIS_FILES, PROJECT_ROOT, project_path, resolve_path
from src.context import StageContext, StageError
from src.db import copy_to_csv_if_changed, run_sql_file, sql_params

ORIGINS = {
    "harvard": "Harvard Dataverse, doi:10.7910/DVN/YGLYDY (canonical)",
    "kaggle": "Kaggle mirror adarshmajhi/harvard-open-e-commerce-1-0",
    "github": "Authors' repository github.com/aberke/amazon-study, data/survey-data",
    "fred": "FRED series CPIAUCNS (U.S. BLS CPI-U, all items, NSA)",
}
COMPARED_FILES = ("purchases", "survey")  # logical files present in both copies


@dataclass(frozen=True)
class SourceFile:
    source: str  # "harvard" or "kaggle"
    logical_name: str  # e.g. "purchases"
    path: Path
    required: bool

    @property
    def table(self) -> str:
        return f"{self.source}_{self.logical_name}"


def source_files(cfg: dict[str, Any], raw_dir: Path) -> list[SourceFile]:
    """Every configured source file, present or not.

    Only the analysis source's purchases and survey files are required (D-031).
    """
    folders = {"harvard": raw_dir, "kaggle": raw_dir / cfg["sources"]["kaggle_subdir"],
               "github": raw_dir / cfg["sources"].get("github_subdir", "github")}
    analysis_source = cfg["sources"]["analysis_source"]
    return [
        SourceFile(
            source,
            logical,
            folders[source] / spec["file"],
            required=source == analysis_source and logical in ANALYSIS_FILES,
        )
        for source, specs in cfg["sources"]["files"].items()
        for logical, spec in specs.items()
    ]


def present_files(cfg: dict[str, Any], raw_dir: Path) -> list[SourceFile]:
    return [f for f in source_files(cfg, raw_dir) if f.path.is_file()]


def fingerprint(path: Path) -> tuple[str, str]:
    """SHA-256 and MD5 of a file. Dataverse publishes MD5, so both are kept."""
    sha256, md5 = hashlib.sha256(), hashlib.md5()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            sha256.update(chunk)
            md5.update(chunk)
    return sha256.hexdigest(), md5.hexdigest()


def read_header(path: Path) -> tuple[list[str], bool]:
    """Column names from the first line, and whether the file starts with a UTF-8 BOM."""
    with path.open("rb") as handle:
        has_bom = handle.read(3) == b"\xef\xbb\xbf"
    with path.open(encoding="utf-8-sig", newline="") as handle:
        header = next(csv.reader(handle), [])
    return header, has_bom


def csv_rows_at(path: Path, positions: set[int]) -> dict[int, list[str]]:
    """Data rows at the given 1-based positions, read independently of DuckDB."""
    found: dict[int, list[str]] = {}
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle)
        next(reader, None)  # header
        for position, row in enumerate(reader, start=1):
            if position in positions:
                found[position] = row
                if len(found) == len(positions):
                    break
    return found


def _sql_path(path: Path) -> str:
    """A path safe to embed in a SQL string literal."""
    return path.resolve().as_posix().replace("'", "''")


def _display_path(path: Path) -> str:
    try:
        return path.resolve().relative_to(PROJECT_ROOT).as_posix()
    except ValueError:
        return path.resolve().as_posix()


# --------------------------------------------------------------------------
# Stage: acquire_reference
# --------------------------------------------------------------------------

def _download(url: str, log, attempts: int = 3, timeout: int = 30) -> bytes:
    """Fetch a public URL, retrying transient failures; raise StageError if all attempts fail."""
    headers = {"User-Agent": "retention-analytics-pipeline/1.0", "Accept": "text/csv,*/*"}
    last_error: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=timeout) as response:
                return response.read()
        except (OSError, urllib.error.URLError) as exc:  # timeouts, refused connections, HTTP errors
            last_error = exc
            log(f"  download attempt {attempt} of {attempts} failed: {exc}")
    raise StageError(f"could not download {url}: {last_error}")


def acquire_reference(ctx: StageContext) -> None:
    """Download the CPI-U series from FRED once. Never overwrites a stored copy."""
    target = project_path(ctx.cfg["sources"]["cpi_file"])
    if target.is_file():
        ctx.log(f"  CPI file present: {_display_path(target)} (not re-downloaded)")
        return
    if not ctx.is_real:
        ctx.log("  CPI file absent; fixture runs never download")
        return
    url = ctx.cfg["sources"]["cpi_url"]
    payload = _download(url, ctx.log)
    if ctx.cfg["sources"]["cpi_series"].encode() not in payload.splitlines()[0]:
        raise StageError(f"unexpected CPI download from {url}: header line is {payload.splitlines()[0]!r}")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(payload)
    sha256, _ = fingerprint(target)
    record = {
        "url": url,
        "downloaded_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "bytes": len(payload),
        "sha256": sha256,
    }
    target.with_suffix(".download.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    ctx.log(f"  downloaded {len(payload):,} bytes to {_display_path(target)}")


# --------------------------------------------------------------------------
# Stage: register_sources
# --------------------------------------------------------------------------

REGISTER_COLUMNS = (
    "run_id", "source", "logical_name", "file_name", "relative_path", "acquisition", "origin",
    "size_bytes", "modified_at_utc", "sha256", "md5", "has_bom", "n_columns", "columns", "data_rows",
)


def _register_row(ctx: StageContext, source: str, logical: str, path: Path, acquisition: str) -> dict[str, Any]:
    sha256, md5 = fingerprint(path)
    header, has_bom = read_header(path)
    data_rows = ctx.con.execute(
        f"SELECT COUNT(*) FROM read_csv('{_sql_path(path)}', all_varchar = true, header = true, sample_size = -1)"
    ).fetchone()[0]
    modified = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc).replace(tzinfo=None)
    return {
        "run_id": ctx.run_id,
        "source": source,
        "logical_name": logical,
        "file_name": path.name,
        "relative_path": _display_path(path),
        "acquisition": acquisition,
        "origin": ORIGINS[source],
        "size_bytes": path.stat().st_size,
        "modified_at_utc": modified,
        "sha256": sha256,
        "md5": md5,
        "has_bom": has_bom,
        "n_columns": len(header),
        "columns": json.dumps(header),
        "data_rows": data_rows,
    }


def register_sources(ctx: StageContext) -> None:
    """Fingerprint every source file and record it in meta.source_files."""
    rows = [
        _register_row(ctx, f.source, f.logical_name, f.path, ctx.cfg["sources"]["acquisition"][f.source])
        for f in present_files(ctx.cfg, ctx.raw_dir)
    ]
    cpi = project_path(ctx.cfg["sources"]["cpi_file"])
    if cpi.is_file():
        rows.append(_register_row(ctx, "fred", "cpi", cpi, "automated download by the pipeline"))

    ctx.con.execute("DELETE FROM meta.source_files WHERE run_id = ?", [ctx.run_id])
    placeholders = ", ".join("?" for _ in REGISTER_COLUMNS)
    ctx.con.executemany(
        f"INSERT INTO meta.source_files ({', '.join(REGISTER_COLUMNS)}) VALUES ({placeholders})",
        [[row[c] for c in REGISTER_COLUMNS] for row in rows],
    )
    for row in rows:
        ctx.log(
            f"  {row['source']:<8} {row['logical_name']:<14} {row['data_rows']:>10,} rows  "
            f"{row['n_columns']:>3} cols  sha256 {row['sha256'][:12]}..."
        )
    if ctx.is_real:  # the register holds file metadata only, so it is committed
        export = PROJECT_ROOT / "data" / "reference" / "source_register.csv"
        changed = copy_to_csv_if_changed(
            ctx.con, "SELECT * EXCLUDE (run_id) FROM meta.source_files WHERE run_id = ? ORDER BY source, logical_name",
            export, [ctx.run_id])
        ctx.log(f"  {'wrote' if changed else 'unchanged:'} {_display_path(export)}")


# --------------------------------------------------------------------------
# Stage: audit_raw
# --------------------------------------------------------------------------

def _load_raw(ctx: StageContext, table: str, path: Path) -> None:
    run_sql_file(
        ctx.con,
        resolve_path(ctx.cfg, "sql_dir") / "01_load_raw_file.sql",
        {"table": table, "path": _sql_path(path)},
    )
    _verify_row_order(ctx, table, path)


def _verify_row_order(ctx: StageContext, table: str, path: Path) -> None:
    """Check that source_row matches the file's own row order (first, middle, last rows)."""
    total = ctx.con.execute(f"SELECT COUNT(*) FROM raw.{table}").fetchone()[0]
    if total == 0:
        return
    positions = {1, (total + 1) // 2, total}
    expected = csv_rows_at(path, positions)
    for position in sorted(positions):
        loaded = ctx.con.execute(
            f"SELECT * EXCLUDE (source_row) FROM raw.{table} WHERE source_row = ?", [position]
        ).fetchone()
        loaded_values = ["" if value is None else value for value in loaded]
        if loaded_values != expected.get(position):
            raise StageError(f"raw.{table}: row {position} does not match the file; source_row is unreliable")


def _columns(ctx: StageContext, table: str) -> list[str]:
    rows = ctx.con.execute(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_schema = 'raw' AND table_name = ? AND column_name <> 'source_row' ORDER BY ordinal_position",
        [table],
    ).fetchall()
    return [r[0] for r in rows]


def _compare_copies(ctx: StageContext, logical: str) -> dict[str, Any]:
    table_a, table_b = f"harvard_{logical}", f"kaggle_{logical}"
    cols_a, cols_b = _columns(ctx, table_a), _columns(ctx, table_b)
    shared = [c for c in cols_a if c in cols_b]
    run_sql_file(
        ctx.con,
        resolve_path(ctx.cfg, "sql_dir") / "04_compare_copies.sql",
        {
            "logical_name": logical,
            "table_a": table_a,
            "table_b": table_b,
            "columns": ", ".join('"' + c.replace('"', '""') + '"' for c in shared),
        },
    )
    count = lambda t: ctx.con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]  # noqa: E731
    hashes = dict(
        ctx.con.execute(
            "SELECT source, sha256 FROM meta.source_files WHERE run_id = ? AND logical_name = ?",
            [ctx.run_id, logical],
        ).fetchall()
    )
    result = {
        "run_id": ctx.run_id,
        "logical_name": logical,
        "rows_harvard": count(f"raw.{table_a}"),
        "rows_kaggle": count(f"raw.{table_b}"),
        "rows_only_in_harvard": count(f"meta.diff_{logical}_only_in_harvard"),
        "rows_only_in_kaggle": count(f"meta.diff_{logical}_only_in_kaggle"),
        "columns_compared": len(shared),
        "columns_only_in_harvard": json.dumps([c for c in cols_a if c not in cols_b]),
        "columns_only_in_kaggle": json.dumps([c for c in cols_b if c not in cols_a]),
        "identical_bytes": hashes.get("harvard") is not None and hashes.get("harvard") == hashes.get("kaggle"),
    }
    ctx.con.execute("DELETE FROM meta.source_comparison WHERE run_id = ? AND logical_name = ?", [ctx.run_id, logical])
    ctx.con.execute(
        f"INSERT INTO meta.source_comparison ({', '.join(result)}) VALUES ({', '.join('?' for _ in result)})",
        list(result.values()),
    )
    return result


def _compare_github(ctx: StageContext, logical: str) -> dict[str, Any]:
    """The authors' repository survey file against the Kaggle survey, as multisets of rows over the shared columns.
    Rows are compared whole (no column is analysed); differences stay in the local database."""
    table_a, table_b = f"github_{logical}", "kaggle_survey"
    cols_a, cols_b = _columns(ctx, table_a), _columns(ctx, table_b)
    shared = ", ".join('"' + c.replace('"', '""') + '"' for c in cols_a if c in cols_b)
    only_a = ctx.con.execute(f"SELECT COUNT(*) FROM (SELECT {shared} FROM raw.{table_a} EXCEPT ALL "
                             f"SELECT {shared} FROM raw.{table_b})").fetchone()[0]
    only_b = ctx.con.execute(f"SELECT COUNT(*) FROM (SELECT {shared} FROM raw.{table_b} EXCEPT ALL "
                             f"SELECT {shared} FROM raw.{table_a})").fetchone()[0]
    hashes = {(s, n): h for s, n, h in ctx.con.execute(
        "SELECT source, logical_name, sha256 FROM meta.source_files WHERE run_id = ?", [ctx.run_id]).fetchall()}
    result = {
        "run_id": ctx.run_id, "github_file": logical, "compared_with": "kaggle survey",
        "rows_github": ctx.con.execute(f"SELECT COUNT(*) FROM raw.{table_a}").fetchone()[0],
        "rows_kaggle": ctx.con.execute(f"SELECT COUNT(*) FROM raw.{table_b}").fetchone()[0],
        "columns_compared": len([c for c in cols_a if c in cols_b]),
        "columns_only_in_github": len([c for c in cols_a if c not in cols_b]),
        "columns_only_in_kaggle": len([c for c in cols_b if c not in cols_a]),
        "rows_only_in_github": only_a, "rows_only_in_kaggle": only_b,
        "identical_bytes": hashes.get(("github", logical)) is not None
        and hashes.get(("github", logical)) == hashes.get(("kaggle", "survey")),
    }
    ctx.con.execute("CREATE TABLE IF NOT EXISTS meta.github_comparison (run_id VARCHAR, github_file VARCHAR, "
                    "compared_with VARCHAR, rows_github BIGINT, rows_kaggle BIGINT, columns_compared INTEGER, "
                    "columns_only_in_github INTEGER, columns_only_in_kaggle INTEGER, rows_only_in_github BIGINT, "
                    "rows_only_in_kaggle BIGINT, identical_bytes BOOLEAN)")
    ctx.con.execute("DELETE FROM meta.github_comparison WHERE run_id = ? AND github_file = ?", [ctx.run_id, logical])
    ctx.con.execute(f"INSERT INTO meta.github_comparison ({', '.join(result)}) VALUES ({', '.join('?' for _ in result)})",
                    list(result.values()))
    return result


def audit_raw(ctx: StageContext) -> None:
    """Load raw tables, profile the purchase files and compare the two copies."""
    params = sql_params(ctx.cfg)
    sql_dir = resolve_path(ctx.cfg, "sql_dir")
    loaded = set()
    for f in present_files(ctx.cfg, ctx.raw_dir):
        _load_raw(ctx, f.table, f.path)
        loaded.add((f.source, f.logical_name))
        ctx.log(f"  loaded raw.{f.table}")
    cpi = project_path(ctx.cfg["sources"]["cpi_file"])
    if cpi.is_file():
        _load_raw(ctx, "fred_cpi", cpi)
        ctx.log("  loaded raw.fred_cpi")

    for source in ("harvard", "kaggle"):
        if (source, "purchases") not in loaded:
            continue
        source_params = {**params, "run_id": ctx.run_id, "source": source, "table": f"{source}_purchases"}
        run_sql_file(ctx.con, sql_dir / "02_profile_raw_purchases.sql", source_params)
        run_sql_file(ctx.con, sql_dir / "03_profile_raw_dates.sql", source_params)
        profile = ctx.con.execute(
            "SELECT records, participants, named_categories, purchase_value, min_order_date, max_order_date, "
            "records_after_window, records_after_collection_end, unparseable_dates "
            "FROM meta.raw_purchase_profile WHERE run_id = ? AND source = ?",
            [ctx.run_id, source],
        ).fetchone()
        ctx.log(
            f"  {source}: {profile[0]:,} records, {profile[1]:,} participants, {profile[2]:,} categories, "
            f"value {profile[3]:,.2f}, dates {profile[4]} to {profile[5]}, "
            f"{profile[6]:,} after the window, {profile[7]:,} after collection end, {profile[8]:,} unparseable dates"
        )

    for logical in ("survey", "survey_all"):
        if ("github", logical) in loaded and ("kaggle", "survey") in loaded:
            r = _compare_github(ctx, logical)
            ctx.log(f"  compare github {logical} with kaggle survey: {r['rows_github']:,} vs {r['rows_kaggle']:,} rows on "
                    f"{r['columns_compared']} shared columns; {r['rows_only_in_github']:,} only in github, "
                    f"{r['rows_only_in_kaggle']:,} only in kaggle; identical bytes: {r['identical_bytes']}")

    for logical in COMPARED_FILES:
        if ("harvard", logical) in loaded and ("kaggle", logical) in loaded:
            r = _compare_copies(ctx, logical)
            ctx.log(
                f"  compare {logical}: harvard {r['rows_harvard']:,} vs kaggle {r['rows_kaggle']:,} rows; "
                f"{r['rows_only_in_harvard']:,} only in harvard, {r['rows_only_in_kaggle']:,} only in kaggle; "
                f"identical bytes: {r['identical_bytes']}"
            )
        else:
            ctx.log(f"  compare {logical}: skipped (both copies needed)")

    if ctx.is_real:  # aggregates for review; kept out of git with the other processed outputs
        out = PROJECT_ROOT / "data" / "processed" / "phase1"
        out.mkdir(parents=True, exist_ok=True)
        for table in ("raw_purchase_profile", "raw_records_by_month", "raw_participant_last_month", "source_comparison"):
            ctx.con.execute(
                f"COPY (SELECT * FROM meta.{table} WHERE run_id = ?) TO '{_sql_path(out / (table + '.csv'))}' (HEADER)",
                [ctx.run_id],
            )
        ctx.log(f"  wrote review tables to {_display_path(out)}")
