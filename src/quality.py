"""Phase 2: typed staging, record flags, data quality investigations, the
column utilization matrix and the data quality report.

Stages
  clean_purchases      sql/05 and sql/06: stg.purchases (every raw record, typed,
                       with a status and flags) and stg.survey (key plus the
                       seven approved fields only, decision D-022).
  data_quality_report  sql/07 investigations, column missingness, utilization
                       matrix, automated checks; in real mode it writes
                       reports/data_quality_report.md, reports/utilization_matrix.csv
                       and review tables in data/processed/phase2/.

Every output carries the source label (decision D-031). Outputs are aggregates
only: no customer identifiers, titles or record-level values leave the database.
"""

from __future__ import annotations

import csv
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import yaml

from src.calendar_windows import months_spanned, trailing_window
from src.config import APPROVED_SURVEY_FIELDS, PROJECT_ROOT, resolve_path, source_label
from src.context import StageContext, StageError
from src.db import replace_if_changed, run_sql_file, sql_literal, sql_params

UTILIZATION_MATRIX_SPEC = PROJECT_ROOT / "data" / "reference" / "utilization_matrix.yaml"
REPORT_PATH = PROJECT_ROOT / "reports" / "data_quality_report.md"
MATRIX_PATH = PROJECT_ROOT / "reports" / "utilization_matrix.csv"
REVIEW_DIR = PROJECT_ROOT / "data" / "processed" / "phase2"

MATRIX_FIELDS = (
    "meaning", "data_type", "transformations", "purpose", "derived", "dashboard",
    "exclusion", "privacy", "availability", "leakage",
)
REVIEW_TABLES = (
    "dataset_summary", "dq_flag_summary", "dq_missingness_by_month", "dq_missing_crosstab",
    "dq_product_category_counts", "dq_category_coverage_by_year", "dq_first_observed",
    "dq_first_observed_month", "dq_repeat_groups", "dq_missing_by_snapshot_window", "dq_metrics",
    "column_missingness", "dq_checks",
)
SURVEY_KEY = "Survey ResponseID"
DERIVED_SURVEY_COLUMNS = ("customer_id", "is_shared_account", "has_any_purchase_record", "has_valid_purchase")


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------

def analysis_tables(cfg: dict[str, Any]) -> dict[str, str]:
    """Raw table names for each matrix dataset, taken from the analysis source (D-031)."""
    source = cfg["sources"]["analysis_source"]
    return {
        "purchases": f"{source}_purchases",
        "survey": f"{source}_survey",
        "fields": f"{source}_fields",
        "state_density": "kaggle_state_density",
        "cpi": "fred_cpi",
    }


def _raw_tables(ctx: StageContext) -> set[str]:
    rows = ctx.con.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_schema = 'raw'"
    ).fetchall()
    return {r[0] for r in rows}


def _raw_columns(ctx: StageContext, table: str) -> list[str]:
    rows = ctx.con.execute(
        "SELECT column_name FROM information_schema.columns WHERE table_schema = 'raw' AND table_name = ? "
        "AND column_name <> 'source_row' ORDER BY ordinal_position",
        [table],
    ).fetchall()
    return [r[0] for r in rows]


def _quote_identifier(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _scalar(ctx: StageContext, sql: str, params: list[Any] | None = None) -> Any:
    return ctx.con.execute(sql, params or []).fetchone()[0]


def dataset_summary(ctx: StageContext) -> SimpleNamespace:
    """This run's meta.dataset_summary row, with exact Python types (Decimal for money)."""
    cursor = ctx.con.execute("SELECT * FROM meta.dataset_summary WHERE run_id = ?", [ctx.run_id])
    row = cursor.fetchone()
    if row is None:
        raise StageError("meta.dataset_summary has no row for this run")
    return SimpleNamespace(**dict(zip([d[0] for d in cursor.description], row)))


def survey_select_list(ctx: StageContext, survey_table: str) -> str:
    """SELECT expressions for the approved survey fields, in a fixed order (A8)."""
    survey_cfg = ctx.cfg["survey"]
    mapping = survey_cfg["column_names"]
    unmapped = [f for f in survey_cfg["allowed_fields"] if f not in mapping]
    if unmapped:
        raise StageError(f"survey.column_names has no source column for: {', '.join(unmapped)}")
    available = set(_raw_columns(ctx, survey_table))
    missing = [mapping[f] for f in survey_cfg["allowed_fields"] if mapping[f] not in available]
    if missing:
        raise StageError(f"raw.{survey_table} lacks the mapped survey columns: {', '.join(missing)}")
    return ",\n        ".join(
        f"NULLIF(TRIM({_quote_identifier(mapping[field])}), '') AS {field}"
        for field in survey_cfg["allowed_fields"]
    )


def snapshot_windows_sql(cfg: dict[str, Any]) -> str:
    """VALUES rows (snapshot, months, start, end) for the 12- and 22-month history windows."""
    snapshots, data_start = cfg["snapshots"], cfg["analysis"]["data_start"]
    rows = []
    for snapshot in snapshots["primary"]:
        for months in (snapshots["feature_window_months"], snapshots["extended_window_months"]):
            start, end = trailing_window(snapshot, months)
            if start < data_start:  # not observed: the data starts later
                continue
            rows.append(f"(DATE '{snapshot}', {months}, DATE '{start}', DATE '{end}')")
    return ",\n        ".join(rows)


def _sql_path(path: Path) -> str:
    return path.resolve().as_posix().replace("'", "''")


def _display_path(path: Path) -> str:
    try:
        return path.resolve().relative_to(PROJECT_ROOT).as_posix()
    except ValueError:
        return path.resolve().as_posix()


# --------------------------------------------------------------------------
# Stage: clean_purchases
# --------------------------------------------------------------------------

def clean_purchases(ctx: StageContext) -> None:
    """Build the typed, flagged staging tables from the analysis source."""
    tables = analysis_tables(ctx.cfg)
    present = _raw_tables(ctx)
    for logical in ("purchases", "survey"):
        if tables[logical] not in present:
            raise StageError(f"raw.{tables[logical]} is not loaded; run audit_raw first")
    sql_dir = resolve_path(ctx.cfg, "sql_dir")
    params = {
        **sql_params(ctx.cfg),
        "purchases_table": tables["purchases"],
        "survey_table": tables["survey"],
    }
    run_sql_file(ctx.con, sql_dir / "05_stage_purchases.sql", params)
    run_sql_file(
        ctx.con,
        sql_dir / "06_stage_survey.sql",
        {
            **params,
            "survey_columns": survey_select_list(ctx, tables["survey"]),
            "single_user_label": ctx.cfg["survey"]["single_user_label"].replace("'", "''"),
        },
    )
    ctx.log(f"  staged from raw.{tables['purchases']} and raw.{tables['survey']}. {source_label(ctx.cfg)}")
    for status, records in ctx.con.execute(
        "SELECT record_status, COUNT(*) FROM stg.purchases GROUP BY 1 ORDER BY 1"
    ).fetchall():
        ctx.log(f"  {status:<14} {records:>12,} records")
    ctx.log(f"  stg.survey: {_scalar(ctx, 'SELECT COUNT(*) FROM stg.survey'):,} participants, approved fields only")


# --------------------------------------------------------------------------
# Stage: data_quality_report
# --------------------------------------------------------------------------

def record_column_missingness(ctx: StageContext) -> None:
    """Count missing values (NULL or blank) in every column of every loaded source table."""
    ctx.con.execute("DELETE FROM meta.column_missingness WHERE run_id = ?", [ctx.run_id])
    present = _raw_tables(ctx)
    for dataset, table in analysis_tables(ctx.cfg).items():
        if table not in present:
            continue
        for column in _raw_columns(ctx, table):
            col = _quote_identifier(column)
            rows, missing = ctx.con.execute(
                f"SELECT COUNT(*), COUNT(*) FILTER (WHERE NULLIF(TRIM({col}), '') IS NULL) FROM raw.{table}"
            ).fetchone()
            ctx.con.execute(
                "INSERT INTO meta.column_missingness VALUES (?, ?, ?, ?, ?)",
                [ctx.run_id, dataset, column, rows, missing],
            )


def load_matrix_spec(path: Path = UTILIZATION_MATRIX_SPEC) -> dict[str, Any]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))["datasets"]


def build_utilization_matrix(ctx: StageContext) -> tuple[list[dict[str, Any]], list[str]]:
    """Merge the hand-written matrix with measured missingness.

    Returns the matrix rows and the list of source columns the matrix does not
    document (they are excluded automatically and reported).
    """
    spec = load_matrix_spec()
    measured = {
        (dataset, column): (rows, missing)
        for dataset, column, rows, missing in ctx.con.execute(
            "SELECT dataset, column_name, rows, missing FROM meta.column_missingness WHERE run_id = ?",
            [ctx.run_id],
        ).fetchall()
    }
    label = source_label(ctx.cfg)
    matrix, undocumented = [], []
    for dataset, entry in spec.items():
        documented = {c["variable"] for c in entry.get("columns", [])}
        for column in entry.get("columns", []):
            rows, missing = measured.get((dataset, column["variable"]), (None, None))
            matrix.append(_matrix_row(dataset, entry["file"], column, rows, missing, label))
        for (measured_dataset, column_name), (rows, missing) in measured.items():
            if measured_dataset == dataset and column_name not in documented:
                undocumented.append(f"{dataset}.{column_name}")
                matrix.append(_matrix_row(
                    dataset, entry["file"],
                    {"variable": column_name, "exclusion": "Not documented in the utilization matrix; "
                     "not used beyond the raw layer (not an approved field)"},
                    rows, missing, label,
                ))
        if not entry.get("columns"):
            matrix.append(_matrix_row(dataset, entry["file"], {"variable": "(file)", "exclusion": entry.get("status", "")},
                                      None, None, label))
    return matrix, sorted(undocumented)


def _matrix_row(dataset: str, file: str, column: dict[str, Any], rows: int | None, missing: int | None,
                label: str) -> dict[str, Any]:
    if rows is None:
        missingness = "not measured (file not loaded)"
    else:
        missingness = f"{missing:,} of {rows:,} ({100 * missing / rows:.2f}%)" if rows else "0 rows"
    row = {"dataset": dataset, "file": file, "variable": column["variable"], "missingness": missingness}
    row.update({field: column.get(field, "") for field in MATRIX_FIELDS})
    row["used"] = "no" if row["exclusion"] else "yes"
    row["source_copy"] = label
    return row


def run_checks(ctx: StageContext, undocumented: list[str]) -> list[tuple[str, bool, str]]:
    """Automated Phase 2 checks. Every check must pass."""
    s = dataset_summary(ctx)
    tables = analysis_tables(ctx.cfg)
    checks: list[tuple[str, bool, str]] = []

    def add(name: str, passed: bool, detail: str) -> None:
        checks.append((name, bool(passed), detail))

    parts = s.quarantined_records + s.records_before_window + s.records_after_window + s.valid_records
    add("Record reconciliation", s.raw_records == parts,
        f"raw {s.raw_records:,} = quarantined {s.quarantined_records:,} + before {s.records_before_window:,} "
        f"+ after {s.records_after_window:,} + valid {s.valid_records:,}")

    raw_rows = _scalar(ctx, f"SELECT COUNT(*) FROM raw.{tables['purchases']}")
    add("Staging keeps every raw record", raw_rows == s.raw_records, f"raw table {raw_rows:,}, staging {s.raw_records:,}")

    duplicates = _scalar(ctx, "SELECT COUNT(*) - COUNT(DISTINCT source_row) FROM stg.purchases")
    add("Unique key: source_row", duplicates == 0, f"{duplicates} duplicate keys")

    incomplete = _scalar(
        ctx,
        "SELECT COUNT(*) FROM stg.purchases_valid WHERE customer_id IS NULL OR order_date IS NULL "
        "OR unit_price IS NULL OR quantity IS NULL OR quantity <= 0 OR unit_price < 0",
    )
    add("Valid records are complete", incomplete == 0, f"{incomplete} incomplete valid records")

    recomputed = _scalar(
        ctx,
        f"SELECT SUM(CAST(r.\"Purchase Price Per Unit\" AS DECIMAL(18, 6)) * CAST(r.\"Quantity\" AS DECIMAL(18, 6))) "
        f"FROM raw.{tables['purchases']} AS r JOIN stg.purchases_valid AS v USING (source_row)",
    )
    add("Purchase value reconciles to the raw text", Decimal(recomputed or 0) == Decimal(s.valid_spending),
        f"recomputed from the raw text {_money(recomputed)}, staged {_money(s.valid_spending)}")

    month_records, month_spending = ctx.con.execute(
        "SELECT SUM(records), SUM(spending) FROM meta.dq_missingness_by_month WHERE run_id = ?", [ctx.run_id]
    ).fetchone()
    add("Monthly totals reconcile", month_records == s.valid_records and Decimal(month_spending) == Decimal(s.valid_spending),
        f"months sum to {month_records:,} records and {_money(month_spending)}")

    extra = _scalar(ctx, "SELECT COUNT(*) FROM stg.purchases_valid WHERE repeat_copy_number > 1")
    add("De-duplicated version = valid minus extra copies", s.dedup_records == s.valid_records - extra,
        f"{s.dedup_records:,} = {s.valid_records:,} - {extra:,}")

    survey_duplicates = _scalar(ctx, "SELECT COUNT(*) - COUNT(DISTINCT customer_id) FROM stg.survey")
    add("Unique key: survey participant", survey_duplicates == 0, f"{survey_duplicates} duplicate survey keys")

    staged = {r[0] for r in ctx.con.execute(
        "SELECT column_name FROM information_schema.columns WHERE table_schema = 'stg' AND table_name = 'survey'"
    ).fetchall()}
    allowed = set(DERIVED_SURVEY_COLUMNS) | APPROVED_SURVEY_FIELDS
    add("Staged survey holds approved fields only (A8)", staged <= allowed,
        "unexpected: " + (", ".join(sorted(staged - allowed)) or "none"))

    staged_survey_sources = {ctx.cfg["survey"]["column_names"][f] for f in ctx.cfg["survey"]["allowed_fields"]}
    leaked = [c for c in undocumented if c.split(".", 1)[1] in staged_survey_sources or c.startswith("purchases.")]
    add("No undocumented column reaches staging", not leaked,
        f"undocumented columns (excluded): {', '.join(undocumented) or 'none'}")
    return checks


def data_quality_report(ctx: StageContext) -> None:
    """Run the investigations and checks; write the report in real mode."""
    if "purchases" not in {r[0] for r in ctx.con.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_schema = 'stg'"
    ).fetchall()}:
        raise StageError("stg.purchases does not exist; run clean_purchases first")
    sql_dir = resolve_path(ctx.cfg, "sql_dir")
    run_sql_file(ctx.con, sql_dir / "07_data_quality.sql", {
        "run_id": ctx.run_id,
        "analysis_source": ctx.cfg["sources"]["analysis_source"],
        "source_status": ctx.cfg["sources"]["analysis_source_status"],
        "snapshot_windows": snapshot_windows_sql(ctx.cfg),
    })
    record_column_missingness(ctx)
    matrix, undocumented = build_utilization_matrix(ctx)
    checks = run_checks(ctx, undocumented)
    ctx.con.execute("DELETE FROM meta.dq_checks WHERE run_id = ?", [ctx.run_id])
    ctx.con.executemany("INSERT INTO meta.dq_checks VALUES (?, ?, ?, ?)", [[ctx.run_id, *c] for c in checks])

    summary = ctx.con.execute(
        "SELECT valid_records, valid_participants, valid_spending, customer_purchase_days "
        "FROM meta.dataset_summary WHERE run_id = ?", [ctx.run_id]
    ).fetchone()
    ctx.log(f"  valid: {summary[0]:,} records, {summary[1]:,} participants, spending {summary[2]:,.2f}, "
            f"{summary[3]:,} customer purchase-days")
    for name, passed, detail in checks:
        ctx.log(f"  [{'pass' if passed else 'FAIL'}] {name}: {detail}")
    if undocumented:
        ctx.log(f"  note: columns not documented in the utilization matrix (excluded): {', '.join(undocumented)}")

    failed = [name for name, passed, _ in checks if not passed]
    if failed:
        raise StageError(f"data quality checks failed: {', '.join(failed)}")

    if ctx.is_real:
        REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
        REPORT_PATH.write_text(render_report(ctx, matrix, checks), encoding="utf-8")
        write_matrix_csv(matrix, MATRIX_PATH)
        REVIEW_DIR.mkdir(parents=True, exist_ok=True)
        source, status = ctx.cfg["sources"]["analysis_source"], ctx.cfg["sources"]["analysis_source_status"]
        for table in REVIEW_TABLES:
            ctx.con.execute(
                f"COPY (SELECT {sql_literal(source)} AS analysis_source, {sql_literal(status)} AS source_status, * "
                f"EXCLUDE (run_id) FROM meta.{table} WHERE run_id = ?) TO '{_sql_path(REVIEW_DIR / (table + '.csv'))}' (HEADER)",
                [ctx.run_id],
            )
        ctx.log(f"  wrote {_display_path(REPORT_PATH)}, {_display_path(MATRIX_PATH)} and {_display_path(REVIEW_DIR)}")


def write_matrix_csv(matrix: list[dict[str, Any]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = ["dataset", "file", "variable", "used", "missingness", *MATRIX_FIELDS, "source_copy"]
    temporary = path.with_name(path.name + ".tmp")
    with temporary.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows({f: row[f] for f in fields} for row in matrix)
    replace_if_changed(temporary, path)          # identical content keeps the committed file untouched


# --------------------------------------------------------------------------
# Report
# --------------------------------------------------------------------------

def _n(value: Any) -> str:
    return "–" if value is None else f"{int(value):,}"


def _money(value: Any) -> str:
    return "–" if value is None else f"${Decimal(value):,.2f}"


def _pct(part: Any, whole: Any, digits: int = 2) -> str:
    if part is None or not whole:
        return "–"
    return f"{100 * float(part) / float(whole):.{digits}f}%"


def _table(headers: list[str], rows: list[list[Any]], align: str | None = None) -> str:
    align = align or "l" + "r" * (len(headers) - 1)
    marks = ["---:" if a == "r" else "---" for a in align]
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join(marks) + " |"]
    lines += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return "\n".join(lines)


def render_report(ctx: StageContext, matrix: list[dict[str, Any]], checks: list[tuple[str, bool, str]]) -> str:
    """The data quality report as Markdown, built from this run's meta tables."""
    con, run = ctx.con, ctx.run_id
    cfg, flags = ctx.cfg, ctx.cfg["flags"]
    min_group = cfg["publication"]["min_accounts_per_group"]
    s = dataset_summary(ctx)
    metric = dict(
        ((sec, m), v) for sec, m, v in con.execute(
            "SELECT section, metric, value FROM meta.dq_metrics WHERE run_id = ?", [run]
        ).fetchall()
    )
    out: list[str] = []
    add = out.append
    generated = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    add("# Data quality report\n")
    add(f"> **{source_label(cfg)}**\n>\n> Run `{run}`, generated {generated} by `python run_pipeline.py` "
        "(stage `data_quality_report`). Aggregates only: no customer identifiers, product titles or "
        "record-level values. Specification: Section 6; plan: Phase 2. Category figures use the **original labels** "
        "(as delivered); the merged gift-card labels start in Phase 3 (decision D-035). Every other figure does not "
        "use category labels.\n")

    add("## 1. From raw records to the analytical dataset\n")
    add(_table(["Step", "Records"], [
        ["Raw purchase records in the analysis source", _n(s.raw_records)],
        ["Quarantined (unusable; see Section 3)", _n(s.quarantined_records)],
        [f"Dated before the analysis window (before {cfg['analysis']['start_date']})", _n(s.records_before_window)],
        [f"Dated after the analysis window (after {cfg['analysis']['end_date']})", _n(s.records_after_window)],
        ["**Valid records in the analysis window**", f"**{_n(s.valid_records)}**"],
    ]))
    add("")
    add(_table(["Analytical dataset", "Value"], [
        ["Participants with at least one valid record", _n(s.valid_participants)],
        ["Months with valid records", f"{_n(s.analysis_months)} of {months_spanned(cfg['analysis']['start_date'], cfg['analysis']['end_date'])} "
         f"in the window (first {s.first_valid_date}, last {s.last_valid_date})"],
        ["Spending (unit price × quantity, exact decimals)", _money(s.valid_spending)],
        ["Units", _n(s.valid_units)],
        ["Named categories (original labels)", _n(s.named_categories)],
        ["Records with a missing category (original labels)", f"{_n(s.missing_category_records)} ({_pct(s.missing_category_records, s.valid_records)})"],
        ["Customer purchase-days", _n(s.customer_purchase_days)],
        ["Customer-category purchase-days (named categories, original labels)", _n(s.customer_category_purchase_days)],
        ["Customer-product purchase-days (known product IDs)", _n(s.customer_product_purchase_days)],
        ["De-duplicated version: records / spending", f"{_n(s.dedup_records)} / {_money(s.dedup_spending)}"],
    ]))
    add("\nThere are no order identifiers, so the purchase-day (customer × date) is the order-level grain. "
        "Missing-category records stay in customer-level and overall spending and are excluded from named-category "
        "calculations; categories are never imputed.\n")

    add("## 2. Record flags\n")
    add("Flags never remove records. Gift-card candidates feed the include/exclude sensitivity check; extreme "
        "quantities and abnormal prices feed the outlier sensitivity check (amendment A10); the de-duplicated "
        "version drops the extra copies of repeated rows. Definitions (all set in `config.yaml`):\n")
    add(f"- **Repeated source row:** identical text in all eight source columns. All copies are flagged; copies after the first are \"extra copies\".")
    add(f"- **Gift-card candidate:** category in {', '.join(flags['gift_card_categories'])}; or a title matching "
        f"`{flags['gift_card_title_pattern']}` that does not match `{flags['gift_card_title_exclusion_pattern']}` "
        "(gift-card accessories).")
    add(f"- **Extreme quantity:** {flags['extreme_quantity_min']} or more units on one record.")
    add(f"- **Abnormal price:** a zero price, or a unit price at least {flags['abnormal_price_factor']}× or at most "
        f"1/{flags['abnormal_price_factor']} of the product's median price, for products with at least "
        f"{flags['abnormal_price_min_product_records']} valid records (gift cards excluded, since their denominations vary).\n")
    flag_rows = con.execute(
        "SELECT flag, rule, records, spending, participants FROM meta.dq_flag_summary "
        "WHERE run_id = ? AND flag <> 'quarantined' ORDER BY flag, rule", [run]
    ).fetchall()
    add(_table(["Flag", "Rule", "Records", "% of valid records", "Spending", "% of spending", "Participants"], [
        [f, r, _n(n), _pct(n, s.valid_records), _money(v), _pct(v, s.valid_spending), _n(p)]
        for f, r, n, v, p in flag_rows
    ], "llrrrrr"))
    add("")

    add("## 3. Quarantined records\n")
    quarantine = con.execute(
        "SELECT rule, records FROM meta.dq_flag_summary WHERE run_id = ? AND flag = 'quarantined' ORDER BY records DESC",
        [run],
    ).fetchall()
    if quarantine:
        add(_table(["Reason", "Records"], [[r, _n(n)] for r, n in quarantine]))
    else:
        add("None. Every record has a customer ID, a parseable date, a price in whole cents and a positive whole quantity.")
    add("")

    add("## 4. Metadata completeness by year (original labels)\n")
    years = con.execute(
        "SELECT YEAR(order_month), SUM(records), SUM(missing_category), SUM(missing_title), SUM(missing_product_id), "
        "SUM(missing_shipping_state) FROM meta.dq_missingness_by_month WHERE run_id = ? GROUP BY 1 ORDER BY 1", [run]
    ).fetchall()
    add(_table(["Year", "Records", "Missing category", "Missing title", "Missing product ID", "Missing shipping state"], [
        [y if y != cfg["analysis"]["end_date"].year else f"{y} (Jan–{cfg['analysis']['end_date']:%b})", _n(n),
         _pct(c, n), _pct(t, n), _pct(p, n), _pct(st, n)]
        for y, n, c, t, p, st in years
    ]))
    add("\nMonthly detail: `data/processed/phase2/dq_missingness_by_month.csv` (local only).\n")

    add("## 5. Missing categories alongside missing titles (original labels)\n")
    cross = con.execute(
        "SELECT category_missing, title_missing, product_id_missing, records, spending FROM meta.dq_missing_crosstab "
        "WHERE run_id = ? ORDER BY 1 DESC, 2 DESC, 3 DESC", [run]
    ).fetchall()
    yes_no = lambda b: "missing" if b else "present"  # noqa: E731
    add(_table(["Category", "Title", "Product ID", "Records", "Spending"],
               [[yes_no(c), yes_no(t), yes_no(p), _n(n), _money(v)] for c, t, p, n, v in cross], "lllrr"))
    both = sum(n for c, t, _, n, _ in cross if c and t)
    add(f"\n{_n(both)} of {_n(s.missing_category_records)} missing-category records "
        f"({_pct(both, s.missing_category_records)}) also lack a title.\n")

    add("## 6. Product IDs and category labels (original labels)\n")
    counts = con.execute(
        "SELECT categories_per_product, products, records FROM meta.dq_product_category_counts WHERE run_id = ? ORDER BY 1",
        [run],
    ).fetchall()
    add(_table(["Named categories per product", "Products", "Records"], [[c, _n(p), _n(n)] for c, p, n in counts]))
    m = lambda key: metric.get(("product_labels", key))  # noqa: E731
    add("")
    add(_table(["Label check", "Value"], [
        ["Products with a named category", _n(m("products_with_named_category"))],
        ["… carrying more than one named category", _n(m("products_with_several_named_categories"))],
        ["Products with both labelled and unlabelled records", _n(m("products_with_named_and_missing_category"))],
        ["Missing-category records of those products (left missing, not imputed)", _n(m("missing_category_records_of_labelled_products"))],
        ["Shopper–product pairs with more than one record", _n(m("shopper_product_pairs_with_several_records"))],
        ["… with more than one named category", _n(m("shopper_product_pairs_with_several_named_categories"))],
        ["… with more than one title", _n(m("shopper_product_pairs_with_several_titles"))],
    ]))
    add("\nCategory stays on the purchase record and no single category is forced onto a product (spec Section 6).\n")

    add("## 7. Category coverage by year (original labels)\n")
    coverage = con.execute(
        "SELECT order_year, named_categories, first_seen_categories, last_seen_categories, uncategorized_records, "
        "records, uncategorized_spending, spending FROM meta.dq_category_coverage_by_year WHERE run_id = ? ORDER BY 1",
        [run],
    ).fetchall()
    add(_table(["Year", "Named categories", "First seen", "Last seen", "Uncategorized records", "Uncategorized spending"], [
        [y, _n(c), _n(f), _n(l), _pct(u, n), _pct(us, sp)] for y, c, f, l, u, n, us, sp in coverage
    ]))
    add("\n\"First seen\" in 2018 and \"last seen\" in the final year include every category present at the edges of "
        "the window, so only the middle years show genuine entries and exits.\n")

    add("## 8. When participants were first observed\n")
    first = con.execute(
        "SELECT first_observed_year, participants, median_purchase_days, median_active_months, shared_accounts, "
        "survey_answered FROM meta.dq_first_observed WHERE run_id = ? ORDER BY 1", [run]
    ).fetchall()
    add(_table(["First observed", "Participants", "Median purchase-days", "Median active months",
                "Shared accounts (% of survey answers)"], [
        [y, _n(p), f"{d:g}", f"{a:g}",
         _pct(sh, ans, 1) if ans and ans >= min_group else f"suppressed (< {min_group})"]
        for y, p, d, a, sh, ans in first
    ]))
    start_year = cfg["analysis"]["start_date"].year
    later = sum(p for y, p, *_ in first if y > start_year)
    add(f"\n{_n(later)} of {_n(s.valid_participants)} participants ({_pct(later, s.valid_participants)}) have no "
        f"observed purchase in {start_year}. Anything first seen after {start_year} is \"first observed\", not new. "
        "Monthly detail: `data/processed/phase2/dq_first_observed_month.csv` (local only). The interpretation is "
        "recorded in the progress and decisions log (Phase 2).\n")

    add("## 9. Survey participants and purchases\n")
    add(_table(["Survey match", "Participants"], [
        ["Survey rows", _n(s.survey_rows)],
        ["Distinct survey participants", _n(s.survey_participants)],
        ["Survey participants without any purchase record", _n(s.survey_without_any_purchase)],
        ["Survey participants without a valid purchase in the window", _n(s.survey_without_valid_purchase)],
        ["Purchasers without a survey row", _n(s.purchasers_without_survey)],
    ]))
    add("")

    add("## 10. Repeated source rows\n")
    repeats = con.execute(
        "SELECT group_size, groups, records FROM meta.dq_repeat_groups WHERE run_id = ? ORDER BY 1", [run]
    ).fetchall()
    if repeats:
        add(_table(["Identical copies", "Groups", "Records"], [[g, _n(n), _n(r)] for g, n, r in repeats]))
    else:
        add("None.")
    add("\nWithout order identifiers, a repeated row can be a genuine second order of the same item on the same day or "
        "a duplicate in the export. Repeated rows are kept; the de-duplicated version is a sensitivity check.\n")

    add("## 11. Missing categories inside snapshot history windows (original labels)\n")
    windows = con.execute(
        "SELECT snapshot_date, window_months, window_start, window_end, records, missing_category_records, participants, "
        "participants_with_missing_category FROM meta.dq_missing_by_snapshot_window WHERE run_id = ? ORDER BY 1, 2",
        [run],
    ).fetchall()
    add(_table(["Snapshot", "History window", "Records", "Missing category", "Participants with a missing-category record"], [
        [sd, f"{wm} months ({ws} to {we})", _n(n), _pct(mc, n), _pct(pm, p)] for sd, wm, ws, we, n, mc, p, pm in windows
    ], "llrrr"))
    add("\nOlder windows hold more unlabelled records, so category features from older history are less complete. "
        "Phase 6 measures the effect on category eligibility and extended-history features.\n")

    add("## 12. Value ranges (valid records)\n")
    v = lambda key: metric.get(("values", key))  # noqa: E731
    add(_table(["Measure", "Value"], [
        ["Unit price: minimum / median / maximum", f"{_money(v('min_unit_price'))} / {_money(v('median_unit_price'))} / {_money(v('max_unit_price'))}"],
        ["Quantity: minimum / maximum", f"{_n(v('min_quantity'))} / {_n(v('max_quantity'))}"],
        ["Records with more than one unit", _n(v("records_with_quantity_above_1"))],
    ]))
    add("")

    add("## 13. Automated checks\n")
    add(_table(["Check", "Result", "Detail"], [[n, "pass" if p else "**FAIL**", d] for n, p, d in checks], "lll"))
    add("")

    add("## 14. Column utilization matrix\n")
    datasets: dict[str, list[int]] = {}
    for row in matrix:
        if row["variable"] == "(file)":
            continue
        used, excluded = datasets.setdefault(row["dataset"], [0, 0])
        datasets[row["dataset"]] = [used + (row["used"] == "yes"), excluded + (row["used"] == "no")]
    add(_table(["Dataset", "Columns", "Used", "Excluded"],
               [[d, u + e, u, e] for d, (u, e) in datasets.items()]))
    excluded_survey = [r["variable"] for r in matrix if r["dataset"] == "survey" and r["used"] == "no"]
    add(f"\nExcluded survey columns ({len(excluded_survey)}): {', '.join(f'`{c}`' for c in excluded_survey)}. "
        "Reasons, missingness, privacy, historical availability and leakage for every column: "
        "[utilization_matrix.csv](utilization_matrix.csv). Harvard's `fields.csv` is unavailable (D-031); the authors' `fields.pub.csv` and survey instrument stand in for it and confirm the seven approved survey fields (D-062).\n")
    return "\n".join(out)
