"""Phase 3: core tables and the category framework.

Stages
  core_model          sql/08: fact_purchases (with source and analysis category
                      labels, D-035), dim_customer, dim_product, dim_date, the
                      purchase-day facts and the monthly grids; key and
                      referential checks.
  category_framework  sql/09-12: category panel on source and analysis labels,
                      gift-card relabel effects, point-in-time eligibility,
                      typology measures and assignment, departments, featured
                      categories, dim_category and dim_department; in real mode
                      it writes reports/category_framework.md and review files.

Outputs are aggregates only and carry the source label (decision D-031).
"""

from __future__ import annotations

import csv
import re
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

import yaml

from src.config import CATEGORY_TYPE_ORDER, PROJECT_ROOT, project_path, resolve_path, source_label
from src.context import StageContext, StageError
from src.db import run_sql_file, sql_list, sql_literal, sql_params

REPORT_PATH = PROJECT_ROOT / "reports" / "category_framework.md"
DEPARTMENT_DRAFT_PATH = PROJECT_ROOT / "reports" / "department_mapping_draft.csv"
TYPOLOGY_PROPOSAL_PATH = PROJECT_ROOT / "reports" / "category_typology_proposed.csv"
FROZEN_TYPOLOGY_PATH = PROJECT_ROOT / "data" / "reference" / "category_typology_frozen.csv"
LABEL_VERSIONS = {"source": "source_category", "analysis": "category"}

CORE_KEYS = {
    "fact_purchases": ["source_row"],
    "dim_customer": ["customer_id"],
    "dim_product": ["product_id"],
    "dim_date": ["date"],
    "fact_customer_day": ["customer_id", "order_date"],
    "fact_customer_category_day": ["customer_id", "category", "order_date"],
    "fact_customer_product_day": ["customer_id", "product_id", "order_date"],
    "fact_customer_month": ["customer_id", "month_start"],
    "fact_category_month": ["category", "month_start"],
}


def _scalar(ctx: StageContext, sql: str, params: list[Any] | None = None) -> Any:
    return ctx.con.execute(sql, params or []).fetchone()[0]


def _tables(ctx: StageContext, schema: str) -> set[str]:
    return {r[0] for r in ctx.con.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_schema = ?", [schema]
    ).fetchall()}


def _record_checks(ctx: StageContext, checks: list[tuple[str, bool, str]], scope: str) -> None:
    ctx.con.execute("DELETE FROM meta.core_checks WHERE run_id = ? AND check_name LIKE ?", [ctx.run_id, scope + ":%"])
    ctx.con.executemany(
        "INSERT INTO meta.core_checks VALUES (?, ?, ?, ?)",
        [[ctx.run_id, f"{scope}: {name}", bool(passed), detail] for name, passed, detail in checks],
    )
    for name, passed, detail in checks:
        ctx.log(f"  [{'pass' if passed else 'FAIL'}] {name}: {detail}")
    failed = [name for name, passed, _ in checks if not passed]
    if failed:
        raise StageError(f"{scope} checks failed: {', '.join(failed)}")


# --------------------------------------------------------------------------
# Stage: core_model
# --------------------------------------------------------------------------

def core_model(ctx: StageContext) -> None:
    """Build the core dimensions and facts from the staging layer."""
    if "purchases" not in _tables(ctx, "stg"):
        raise StageError("stg.purchases does not exist; run clean_purchases first")
    run_sql_file(ctx.con, resolve_path(ctx.cfg, "sql_dir") / "08_core_model.sql", sql_params(ctx.cfg))
    for table in CORE_KEYS:
        ctx.log(f"  core.{table:<28} {_scalar(ctx, f'SELECT COUNT(*) FROM core.{table}'):>12,} rows")
    _record_checks(ctx, core_checks(ctx), "core_model")


def core_checks(ctx: StageContext) -> list[tuple[str, bool, str]]:
    """Unique keys, referential integrity and reconciliation to the staging layer."""
    checks: list[tuple[str, bool, str]] = []
    for table, key in CORE_KEYS.items():
        cols = ", ".join(key)
        duplicates = _scalar(ctx, f"SELECT COUNT(*) FROM (SELECT {cols} FROM core.{table} GROUP BY {cols} HAVING COUNT(*) > 1)")
        nulls = _scalar(ctx, f"SELECT COUNT(*) FROM core.{table} WHERE " + " OR ".join(f"{c} IS NULL" for c in key))
        checks.append((f"unique key core.{table} ({cols})", duplicates == 0 and nulls == 0,
                       f"{duplicates} duplicate and {nulls} null keys"))

    references = [
        ("fact_purchases", "customer_id", "dim_customer", "customer_id"),
        ("fact_purchases", "product_id", "dim_product", "product_id"),
        ("fact_purchases", "order_date", "dim_date", "date"),
        ("fact_customer_day", "customer_id", "dim_customer", "customer_id"),
        ("fact_customer_category_day", "customer_id", "dim_customer", "customer_id"),
        ("fact_customer_product_day", "product_id", "dim_product", "product_id"),
        ("fact_customer_month", "customer_id", "dim_customer", "customer_id"),
    ]
    for child, column, parent, parent_column in references:
        orphans = _scalar(
            ctx,
            f"SELECT COUNT(*) FROM core.{child} AS c WHERE c.{column} IS NOT NULL AND NOT EXISTS "
            f"(SELECT 1 FROM core.{parent} AS p WHERE p.{parent_column} = c.{column})",
        )
        checks.append((f"references core.{child}.{column} -> core.{parent}", orphans == 0, f"{orphans} orphan rows"))

    staged = ctx.con.execute("SELECT COUNT(*), SUM(purchase_value), SUM(quantity) FROM stg.purchases_valid").fetchone()
    totals = {
        "fact_purchases": ctx.con.execute("SELECT COUNT(*), SUM(purchase_value), SUM(quantity) FROM core.fact_purchases").fetchone(),
        "fact_customer_day": ctx.con.execute("SELECT SUM(records), SUM(spending), SUM(units) FROM core.fact_customer_day").fetchone(),
        "fact_customer_month": ctx.con.execute("SELECT SUM(records), SUM(spending), SUM(units) FROM core.fact_customer_month").fetchone(),
    }
    for table, row in totals.items():
        checks.append((f"core.{table} reconciles to the staging layer", tuple(row) == tuple(staged),
                       f"records, spending, units {row[0]:,} / {row[1]} / {row[2]:,}"))

    labelled = ctx.con.execute(
        "SELECT SUM(records), SUM(spending) FROM core.fact_customer_category_day"
    ).fetchone()
    expected = ctx.con.execute(
        "SELECT COUNT(*), SUM(purchase_value) FROM core.fact_purchases WHERE category IS NOT NULL"
    ).fetchone()
    checks.append(("customer-category days reconcile to labelled records", tuple(labelled) == tuple(expected),
                   f"{labelled[0]:,} records"))
    category_month = _scalar(ctx, "SELECT SUM(spending) FROM core.fact_category_month")
    checks.append(("category months reconcile to labelled spending", category_month == expected[1], f"{category_month}"))

    months = _scalar(ctx, "SELECT COUNT(DISTINCT month_start) FROM core.dim_date")
    grid = ctx.con.execute(
        "SELECT COUNT(*), COUNT(DISTINCT customer_id) FROM core.fact_customer_month"
    ).fetchone()
    checks.append(("customer-month grid is complete", grid[0] == grid[1] * months,
                   f"{grid[0]:,} rows = {grid[1]:,} customers x {months} months"))

    relabel = ctx.con.execute(
        "SELECT COUNT(*) FILTER (WHERE category IS DISTINCT FROM source_category AND NOT is_gift_card_candidate), "
        "COUNT(*) FILTER (WHERE is_gift_card_candidate AND source_category IS NOT NULL AND category <> ?) "
        "FROM core.fact_purchases",
        [ctx.cfg["categories"]["gift_card_analysis_category"]],
    ).fetchone()
    checks.append(("only gift-card candidates change category (D-035)", relabel == (0, 0),
                   f"{relabel[0]} other records relabelled, {relabel[1]} labelled candidates left out"))
    return checks


# --------------------------------------------------------------------------
# Stage: category_framework
# --------------------------------------------------------------------------

def _snapshot_dates_sql(cfg: dict[str, Any]) -> str:
    dates = sorted(set(cfg["snapshots"]["primary"]) | set(cfg["snapshots"]["september_sensitivity"]))
    return ", ".join(f"(DATE '{d}')" for d in dates)


def category_framework(ctx: StageContext) -> None:
    """Panel, relabel effects, eligibility, typology, departments and dim_category."""
    if "fact_purchases" not in _tables(ctx, "core"):
        raise StageError("core.fact_purchases does not exist; run core_model first")
    cfg, sql_dir = ctx.cfg, resolve_path(ctx.cfg, "sql_dir")
    elig, types = cfg["eligibility"], cfg["category_types"]
    base = sql_params(cfg)

    for version, column in LABEL_VERSIONS.items():
        run_sql_file(ctx.con, sql_dir / "09_category_panel.sql", {
            **base,
            "run_id": ctx.run_id,
            "label_version": version,
            "label_column": column,
            "panel_years": sql_list(elig["panel_years"]),
            "panel_year_count": str(len(elig["panel_years"])),
            "multi_year_years": sql_list(elig["panel_multi_year_years"]),
            "min_shoppers_per_year": str(int(elig["panel_min_shoppers_per_year"])),
            "min_multi_year_shoppers": str(int(elig["panel_min_multi_year_shoppers"])),
        })
    run_sql_file(ctx.con, sql_dir / "10_gift_card_relabel.sql", {**base, "run_id": ctx.run_id})
    run_sql_file(ctx.con, sql_dir / "11_category_eligibility.sql", {
        **base,
        "snapshot_dates": _snapshot_dates_sql(cfg),
        "window_months": str(int(cfg["snapshots"]["feature_window_months"])),
        "min_shoppers": str(int(elig["snapshot_category_min_shoppers"])),
    })
    run_sql_file(ctx.con, sql_dir / "12_category_typology.sql", {
        **base,
        "data_end": types["data_end"].isoformat(),
        "holiday_seasons": sql_list(types["holiday_seasons"]),
        "reference_panel_years": sql_list(types["reference_panel_years"]),
        "reference_panel_year_count": str(len(types["reference_panel_years"])),
        "min_shoppers_per_year": str(int(elig["panel_min_shoppers_per_year"])),
        "min_multi_year_shoppers": str(int(elig["panel_min_multi_year_shoppers"])),
        "min_shoppers": str(int(types["min_shoppers"])),
        "min_repeat_shoppers": str(int(types["min_repeat_shoppers"])),
    })
    for version, categories, panel, records, spending, total_records, total_spending in ctx.con.execute(
        "SELECT label_version, named_categories, panel_categories, panel_records, panel_spending, total_records, "
        "total_spending FROM meta.panel_summary WHERE run_id = ? ORDER BY label_version DESC", [ctx.run_id]
    ).fetchall():
        ctx.log(f"  panel ({version} labels): {panel:,} of {categories:,} categories, {records:,} records, "
                f"{100 * float(spending) / float(total_spending):.2f}% of spending")
    assign_category_types(ctx)
    assign_departments(ctx)
    build_category_dimensions(ctx)
    checks = framework_checks(ctx)
    _record_checks(ctx, checks, "category_framework")
    if ctx.is_real:
        write_review_files(ctx)
        REPORT_PATH.write_text(render_framework_report(ctx, checks), encoding="utf-8")
        ctx.log(f"  wrote {_display(REPORT_PATH)}, {_display(DEPARTMENT_DRAFT_PATH)} and {_display(TYPOLOGY_PROPOSAL_PATH)}")


def _display(path: Path) -> str:
    try:
        return path.resolve().relative_to(PROJECT_ROOT).as_posix()
    except ValueError:
        return path.resolve().as_posix()


GAP_COLUMNS = {"interval": "median_gap_interval", "customer": "median_gap_customer"}


def assign_category_types(ctx: StageContext) -> None:
    """Assign types with the configured cut-offs; when frozen, load the frozen file instead."""
    types = ctx.cfg["category_types"]
    cutoffs = ("replenishable_min_repeat_share", "replenishable_min_same_product_share", "durable_max_repeat_share")
    missing = [c for c in cutoffs if types.get(c) is None]
    if missing:
        raise StageError(f"category_types cut-offs not set: {', '.join(missing)}")
    if types["gap_measure"] not in GAP_COLUMNS:
        raise StageError(f"category_types.gap_measure must be one of {sorted(GAP_COLUMNS)}")
    run_sql_file(ctx.con, resolve_path(ctx.cfg, "sql_dir") / "13_category_types.sql", {
        "gap_column": GAP_COLUMNS[types["gap_measure"]],
        "seasonal_min_index": str(float(types["seasonal_min_panel_adjusted_holiday_index"])),
        "replenishable_min_repeat_share": str(float(types["replenishable_min_repeat_share"])),
        "replenishable_max_gap_days": str(float(types["replenishable_max_median_gap_days"])),
        "replenishable_min_same_product_share": str(float(types["replenishable_min_same_product_share"])),
        "durable_min_gap_days": str(float(types["durable_min_median_gap_days"])),
        "durable_max_repeat_share": str(float(types["durable_max_repeat_share"])),
        "always_other": "(" + ", ".join(sql_literal(c) for c in types.get("always_other") or ["__none__"]) + ")",
        "min_shoppers": str(int(types["min_shoppers"])),
        "data_end": types["data_end"].isoformat(),
    })
    if types["frozen"]:
        if not FROZEN_TYPOLOGY_PATH.is_file():
            raise StageError(f"category_types.frozen is true but {_display(FROZEN_TYPOLOGY_PATH)} does not exist")
        ctx.con.execute("ALTER TABLE core.category_types RENAME TO category_types_recomputed")
        ctx.con.execute(
            f"CREATE OR REPLACE TABLE core.category_types AS SELECT category, category_type, type_basis "
            f"FROM read_csv('{FROZEN_TYPOLOGY_PATH.as_posix()}', header = true, all_varchar = true)"
        )
        ctx.log(f"  typology: frozen file {_display(FROZEN_TYPOLOGY_PATH)}")
    counts = ctx.con.execute(
        "SELECT category_type, COUNT(*) FROM core.category_types GROUP BY 1 ORDER BY 1"
    ).fetchall()
    ctx.log("  typology: " + ", ".join(f"{t} {n:,}" for t, n in counts))


def load_department_rules(cfg: dict[str, Any]) -> dict[str, Any]:
    return yaml.safe_load(project_path(cfg["categories"]["department_rules"]).read_text(encoding="utf-8"))


def map_department(category: str, rules: dict[str, Any]) -> tuple[str, str]:
    """Department and the rule that matched, for one category name."""
    overrides = rules.get("overrides") or {}
    if category in overrides:
        return overrides[category], "owner override"
    for department in rules["departments"]:
        if category in (department.get("exact") or []):
            return department["name"], "exact name"
    for department in rules["departments"]:
        for pattern in department.get("patterns") or []:
            if re.search(pattern, category):
                return department["name"], f"pattern {pattern}"
    return rules["unmapped_department"], "no rule (review)"


def assign_departments(ctx: StageContext) -> None:
    rules = load_department_rules(ctx.cfg)
    categories = [r[0] for r in ctx.con.execute(
        "SELECT DISTINCT category FROM core.fact_customer_category_day ORDER BY 1"
    ).fetchall()]
    names = [d["name"] for d in rules["departments"]] + [rules["unmapped_department"]]
    ctx.con.execute("CREATE OR REPLACE TABLE core.dim_department (department_id INTEGER PRIMARY KEY, department VARCHAR NOT NULL UNIQUE)")
    ctx.con.executemany("INSERT INTO core.dim_department VALUES (?, ?)", [[i + 1, n] for i, n in enumerate(names)])
    ctx.con.execute("CREATE OR REPLACE TABLE core.category_departments (category VARCHAR PRIMARY KEY, department VARCHAR, department_rule VARCHAR)")
    ctx.con.executemany(
        "INSERT INTO core.category_departments VALUES (?, ?, ?)",
        [[c, *map_department(c, rules)] for c in categories],
    )


def featured_categories(cfg: dict[str, Any]) -> list[dict[str, str]]:
    return list(cfg["categories"].get("featured") or [])


def build_category_dimensions(ctx: StageContext) -> None:
    featured = featured_categories(ctx.cfg)
    ctx.con.execute("CREATE OR REPLACE TEMP TABLE featured_input (category VARCHAR, featured_role VARCHAR)")
    if featured:
        ctx.con.executemany("INSERT INTO featured_input VALUES (?, ?)", [[f["category"], f["role"]] for f in featured])
    ctx.con.execute(
        f"""
        CREATE OR REPLACE TABLE core.dim_category AS
        WITH activity AS (
            SELECT category, MIN(order_date) AS first_purchase_date, MAX(order_date) AS last_purchase_date,
                   SUM(records) AS valid_records, SUM(spending) AS spending, COUNT(DISTINCT customer_id) AS shoppers
            FROM core.fact_customer_category_day
            GROUP BY category
        )
        SELECT
            a.category,
            d.department_id,
            cd.department,
            cd.department_rule,
            t.category_type,
            t.type_basis,
            COALESCE(p.is_panel, FALSE)                                       AS is_panel,
            f.category IS NOT NULL                                            AS is_featured,
            f.featured_role,
            a.category = {sql_literal(ctx.cfg['categories']['gift_card_analysis_category'])} AS is_gift_card_category,
            a.first_purchase_date,
            a.last_purchase_date,
            a.valid_records,
            a.spending,
            a.shoppers
        FROM activity AS a
        JOIN core.category_departments AS cd USING (category)
        JOIN core.dim_department AS d USING (department)
        LEFT JOIN core.category_types AS t USING (category)
        LEFT JOIN core.category_panel AS p ON p.label_version = 'analysis' AND p.category = a.category
        LEFT JOIN featured_input AS f USING (category)
        ORDER BY a.category
        """
    )


def framework_checks(ctx: StageContext) -> list[tuple[str, bool, str]]:
    cfg = ctx.cfg
    checks: list[tuple[str, bool, str]] = []
    named = _scalar(ctx, "SELECT COUNT(DISTINCT category) FROM core.fact_customer_category_day")
    dims = ctx.con.execute(
        "SELECT COUNT(*), COUNT(DISTINCT category), COUNT(category_type), COUNT(department_id) FROM core.dim_category"
    ).fetchone()
    checks.append(("every named category in dim_category once", dims[0] == dims[1] == named,
                   f"{dims[0]:,} rows, {named:,} named categories"))
    checks.append(("every category has one type and one department", dims[2] == dims[3] == named,
                   f"{dims[2]:,} typed, {dims[3]:,} with a department"))
    bad_types = _scalar(ctx, f"SELECT COUNT(*) FROM core.dim_category WHERE category_type NOT IN "
                             f"({', '.join(sql_literal(t) for t in CATEGORY_TYPE_ORDER)})")
    checks.append(("types come from the A1 list", bad_types == 0, f"{bad_types} unknown types"))

    if "category_types_recomputed" in _tables(ctx, "core"):
        changed = _scalar(ctx, "SELECT COUNT(*) FROM core.category_types AS f FULL JOIN core.category_types_recomputed AS r "
                               "USING (category) WHERE f.category_type IS DISTINCT FROM r.category_type")
        checks.append(("frozen typology matches a recomputation", changed == 0,
                       f"{changed} categories would change; re-freeze deliberately if the data changed"))

    if ctx.is_real:  # the synthetic fixtures are far too small for a panel of featured categories
        featured = featured_categories(cfg)
        not_panel = [f["category"] for f in featured if not _scalar(
            ctx, "SELECT COALESCE(MAX(is_panel::INT), 0) FROM core.dim_category WHERE category = ?", [f["category"]])]
        checks.append(("featured categories are panel categories", not not_panel,
                       f"{len(featured)} featured; not in panel: {', '.join(not_panel) or 'none'}"))
        checks.append(("10-15 featured categories (spec Section 8)", 10 <= len(featured) <= 15, f"{len(featured)}"))

    sample = cfg["modeling"]["evaluation_snapshot"]
    window, minimum = cfg["snapshots"]["feature_window_months"], cfg["eligibility"]["snapshot_category_min_shoppers"]
    differ = _scalar(ctx, f"""
        SELECT COUNT(*) FROM (
            (SELECT category, shoppers FROM core.eligible_categories(DATE '{sample}', {window}, {minimum})
             EXCEPT SELECT category, shoppers FROM core.category_eligibility WHERE snapshot_date = DATE '{sample}')
            UNION ALL
            (SELECT category, shoppers FROM core.category_eligibility WHERE snapshot_date = DATE '{sample}'
             EXCEPT SELECT category, shoppers FROM core.eligible_categories(DATE '{sample}', {window}, {minimum}))
        )""")
    checks.append(("eligibility macro and table agree", differ == 0, f"{differ} differences at {sample}"))

    versions = dict(ctx.con.execute(
        "SELECT label_version, COUNT(*) FROM core.category_panel GROUP BY 1"
    ).fetchall())
    source_named = _scalar(ctx, "SELECT COUNT(DISTINCT source_category) FROM core.fact_purchases")
    checks.append(("panel assessed for every category on both label versions",
                   versions.get("source") == source_named and versions.get("analysis") == named,
                   f"source {versions.get('source', 0):,} of {source_named:,}, analysis {versions.get('analysis', 0):,} of {named:,}"))
    return checks


# --------------------------------------------------------------------------
# Review files and report (real mode only)
# --------------------------------------------------------------------------

def write_review_files(ctx: StageContext) -> None:
    label = source_label(ctx.cfg).replace("'", "''")
    DEPARTMENT_DRAFT_PATH.parent.mkdir(parents=True, exist_ok=True)
    # Committed review files follow the publication rule: counts for groups under the
    # minimum number of accounts are suppressed.
    minimum = int(ctx.cfg["publication"]["min_accounts_per_group"])
    ctx.con.execute(
        f"COPY (SELECT category, department, department_rule, category_type, is_panel, "
        f"CASE WHEN shoppers >= {minimum} THEN CAST(shoppers AS VARCHAR) ELSE '<{minimum}' END AS shoppers, "
        f"CASE WHEN shoppers >= {minimum} THEN CAST(valid_records AS VARCHAR) ELSE 'suppressed' END AS valid_records, "
        f"'{label}' AS source_copy FROM core.dim_category ORDER BY department, dim_category.valid_records DESC) "
        f"TO '{DEPARTMENT_DRAFT_PATH.as_posix()}' (HEADER)"
    )
    ctx.con.execute(
        f"""COPY (
            SELECT t.category, t.category_type, t.type_basis, d.is_panel, m.shoppers, m.repeat_shoppers,
                   ROUND(m.repeat_share, 4) AS repeat_share, m.median_gap_interval, m.median_gap_customer,
                   ROUND(m.same_product_share, 4) AS same_product_share,
                   ROUND(m.holiday_index_raw, 4) AS holiday_index_raw,
                   ROUND(m.holiday_index_panel_adjusted, 4) AS holiday_index_panel_adjusted,
                   '{label}' AS source_copy
            FROM core.category_types AS t
            JOIN core.dim_category AS d USING (category)
            LEFT JOIN core.category_type_metrics AS m USING (category)
            ORDER BY t.category_type, m.shoppers DESC NULLS LAST
        ) TO '{TYPOLOGY_PROPOSAL_PATH.as_posix()}' (HEADER)"""
    )


def _n(value: Any) -> str:
    return "–" if value is None else f"{int(value):,}"


def _pct(part: Any, whole: Any, digits: int = 2) -> str:
    return "–" if part is None or not whole else f"{100 * float(part) / float(whole):.{digits}f}%"


def _table(headers: list[str], rows: list[list[Any]], align: str | None = None) -> str:
    align = align or "l" + "r" * (len(headers) - 1)
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---:" if a == "r" else "---" for a in align) + " |"]
    return "\n".join(lines + ["| " + " | ".join(str(c) for c in row) + " |" for row in rows])


def render_framework_report(ctx: StageContext, checks: list[tuple[str, bool, str]]) -> str:
    con, run, cfg = ctx.con, ctx.run_id, ctx.cfg
    types, gift = cfg["category_types"], cfg["categories"]["gift_card_analysis_category"]
    out: list[str] = []
    add = out.append
    add("# Category framework (Phase 3)\n")
    add(f"> **{source_label(cfg)}**\n>\n> Run `{run}`, generated {datetime.now(timezone.utc):%Y-%m-%d} by `python run_pipeline.py` "
        "(stages `core_model` and `category_framework`). Aggregates only.\n")

    add("## 1. Category panel on both label versions\n")
    add("A category is in the panel if it has at least "
        f"{cfg['eligibility']['panel_min_shoppers_per_year']} shoppers in each of {', '.join(map(str, cfg['eligibility']['panel_years']))} "
        f"and at least {cfg['eligibility']['panel_min_multi_year_shoppers']} shoppers who bought it in two or more calendar years "
        f"of the window ({cfg['eligibility']['panel_multi_year_years'][0]}–{cfg['eligibility']['panel_multi_year_years'][-1]}). "
        "Spending share is panel spending over all valid spending, uncategorized included.\n")
    rows = con.execute(
        "SELECT label_version, named_categories, panel_categories, panel_records, panel_spending, total_spending "
        "FROM meta.panel_summary WHERE run_id = ? ORDER BY label_version DESC", [run]
    ).fetchall()
    names = {"source": "Labels as delivered", "analysis": f"Analysis labels (gift cards under {gift})"}
    add(_table(["Labels", "Named categories", "Panel categories", "Panel records", "Panel spending share"], [
        [names[v], _n(c), _n(p), _n(r), _pct(s, t)] for v, c, p, r, s, t in rows
    ]))
    changed = con.execute(
        "SELECT s.category, s.is_panel, a.is_panel FROM core.category_panel AS s "
        "LEFT JOIN core.category_panel AS a ON a.label_version = 'analysis' AND a.category = s.category "
        "WHERE s.label_version = 'source' AND (s.is_panel OR COALESCE(a.is_panel, FALSE)) "
        "AND s.is_panel IS DISTINCT FROM COALESCE(a.is_panel, FALSE) ORDER BY 1"
    ).fetchall()
    add(f"\nCategories entering or leaving the panel when gift cards are relabelled: "
        f"{', '.join(f'{c} ({'leaves' if s else 'enters'})' for c, s, _ in changed) or 'none'}.\n")

    add(f"## 2. Gift-card records moved to {gift} (decision D-035)\n")
    moved = con.execute(
        "SELECT source_is_gift_card_category, COUNT(*), SUM(records), SUM(spending), "
        "SUM(records) FILTER (WHERE panel_on_source_labels) FROM meta.gift_card_relabel WHERE run_id = ? GROUP BY 1 ORDER BY 1 DESC",
        [run],
    ).fetchall()
    add(_table(["Delivered label", "Labels", "Records moved", "Spending moved", "From panel categories"], [
        ["another gift-card label" if g else "a non-gift-card label (mislabelled)", _n(k), _n(r), f"${s:,.2f}", _n(p)]
        for g, k, r, s, p in moved
    ]))
    unlabelled = _scalar(ctx, "SELECT COUNT(*) FROM core.fact_purchases WHERE is_gift_card_candidate AND source_category IS NULL")
    add(f"\nGift-card candidates without any delivered label stay uncategorized (no imputation): {_n(unlabelled)} records.\n")
    top = con.execute(
        "SELECT source_category, records, source_category_records, panel_on_source_labels, holiday_index_source_labels, "
        "holiday_index_analysis_labels FROM meta.gift_card_relabel WHERE run_id = ? AND NOT source_is_gift_card_category "
        "AND panel_on_source_labels ORDER BY records DESC LIMIT 12", [run]
    ).fetchall()
    add("Panel categories that lose the most records (smaller labels are counted in the totals above only):\n")
    fmt = lambda x: "–" if x is None else f"{x:.3f}"  # noqa: E731
    add(_table(["Delivered label", "Records moved", "Share of the label's records", "Panel", "Holiday index before", "after"], [
        [c, _n(r), _pct(r, t, 1), "yes" if p else "no", fmt(hb), fmt(ha)] for c, r, t, p, hb, ha in top
    ], "lrrlrr"))
    add(f"\nRaw holiday index: November–December purchase-days per day ÷ January–October purchase-days per day, "
        f"{cfg['analysis']['seasonality_years'][0]}–{cfg['analysis']['seasonality_years'][-1]} pooled.\n")

    add("## 3. Point-in-time category eligibility\n")
    add(f"Eligible: at least {cfg['eligibility']['snapshot_category_min_shoppers']} distinct shoppers in the "
        f"{cfg['snapshots']['feature_window_months']} calendar months ending on the reference date (spec Section 12); "
        "only purchases on or before that date are read. Function: `core.eligible_categories(ref_date, months, min_shoppers)`.\n")
    add(_table(["Reference date", "Eligible categories"], [
        [d, _n(n)] for d, n in con.execute(
            "SELECT snapshot_date, COUNT(*) FROM core.category_eligibility GROUP BY 1 ORDER BY 1").fetchall()
    ]))
    add("")

    add("## 4. Category typology (proposal; not yet frozen)\n" if not types["frozen"] else "## 4. Category typology (frozen)\n")
    add(f"Measures use purchases up to {types['data_end']} only. Holiday index: seasons "
        f"{', '.join(map(str, types['holiday_seasons']))}, divided by the same index pooled over a reference panel built from "
        f"{', '.join(map(str, types['reference_panel_years']))}, so no November 2021 or later purchase is used. "
        f"Gap: {'median over all gaps between consecutive purchase-days' if types['gap_measure'] == 'interval' else 'median of shoppers medians'}. "
        f"Categories with fewer than {types['min_shoppers']} shoppers by {types['data_end']} are \"other\".\n")
    add("Rules, applied in order (amendment A1):\n")
    add(f"1. **Seasonal:** panel-adjusted holiday index ≥ {types['seasonal_min_panel_adjusted_holiday_index']}.")
    add(f"2. **Replenishable:** repeat share ≥ {types['replenishable_min_repeat_share']}, median gap ≤ "
        f"{types['replenishable_max_median_gap_days']} days and same-product share of repeats ≥ {types['replenishable_min_same_product_share']}.")
    add(f"3. **Durable:** median gap > {types['durable_min_median_gap_days']} days or repeat share ≤ {types['durable_max_repeat_share']}.")
    add(f"4. **Other:** everything else; also {', '.join(types.get('always_other') or []) or 'none'} (fixed in config).\n")
    counts = con.execute(
        "SELECT category_type, COUNT(*), COUNT(*) FILTER (WHERE is_panel), SUM(valid_records), SUM(spending) "
        "FROM core.dim_category GROUP BY 1"
    ).fetchall()
    order = {t: i for i, t in enumerate(CATEGORY_TYPE_ORDER)}
    total_spend = sum(float(c[4]) for c in counts)
    add(_table(["Type", "Categories", "Panel categories", "Records", "Share of labelled spending"], [
        [t, _n(n), _n(p), _n(r), _pct(s, total_spend)] for t, n, p, r, s in sorted(counts, key=lambda c: order[c[0]])
    ]))
    basis = con.execute(
        "SELECT category_type, type_basis, COUNT(*), COUNT(*) FILTER (WHERE is_panel) FROM core.dim_category "
        "GROUP BY 1, 2"
    ).fetchall()
    add("\nBy the rule that assigned the type:\n")
    add(_table(["Type", "Assigned by", "Categories", "Panel categories"], [
        [t, b, _n(n), _n(p)] for t, b, n, p in sorted(basis, key=lambda r: (order[r[0]], -r[2]))
    ], "llrr"))
    examples = con.execute(
        "SELECT category_type, LIST(category ORDER BY shoppers DESC)[1:8] FROM core.dim_category "
        "WHERE is_panel GROUP BY 1"
    ).fetchall()
    add("\nLargest panel categories of each type:\n")
    for t, cats in sorted(examples, key=lambda e: order[e[0]]):
        add(f"- **{t}:** {', '.join(cats)}")
    add(f"\nFull measures for every category: [category_typology_proposed.csv](category_typology_proposed.csv).\n")

    add("## 5. Departments (draft for review)\n")
    deps = con.execute(
        "SELECT department, COUNT(*), COUNT(*) FILTER (WHERE is_panel), SUM(valid_records), SUM(spending) "
        "FROM core.dim_category GROUP BY 1 ORDER BY SUM(spending) DESC"
    ).fetchall()
    add(_table(["Department", "Categories", "Panel categories", "Records", "Share of labelled spending"], [
        [d, _n(n), _n(p), _n(r), _pct(s, total_spend)] for d, n, p, r, s in deps
    ]))
    add("\nEvery category with its department and the rule that placed it: "
        "[department_mapping_draft.csv](department_mapping_draft.csv). Rules: `data/reference/department_rules.yaml`.\n")

    add("## 6. Featured categories (proposal)\n")
    featured = con.execute(
        "SELECT featured_role, category, category_type, department, shoppers FROM core.dim_category "
        "WHERE is_featured ORDER BY featured_role, shoppers DESC"
    ).fetchall()
    add(_table(["Role", "Category", "Type", "Department", "Shoppers"], [
        [r, c, t, d, _n(s)] for r, c, t, d, s in featured
    ], "llllr"))
    add("")

    add("## 7. Automated checks\n")
    core = con.execute("SELECT check_name, passed, detail FROM meta.core_checks WHERE run_id = ? ORDER BY check_name", [run]).fetchall()
    add(_table(["Check", "Result", "Detail"], [[n, "pass" if p else "**FAIL**", d] for n, p, d in core], "lll"))
    add("")
    return "\n".join(out)
