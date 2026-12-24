"""Phase 10: baseline demand forecasts (spec Section 20).

Stage
  forecasting  builds the forecast panel, the complete category-month grid of
               customer-category purchase-days, rolling one-step-ahead forecasts
               from four baselines and their errors by period, holiday months,
               month and category type (sql/23); writes the Phase 10 checks and,
               in real mode, reports/forecasting.md.

Design (implementation plan, Phase 10; decision D-053)
- Panel: categories with at least 100 distinct shoppers in each of 2018 and 2019,
  so eligibility uses only data from before the first forecast month.
- Four baselines with no fitted parameters (nothing is tuned on the evaluation
  periods): previous month, previous-year month, trailing 3-month moving average,
  and an equal-weighted blend of the last two.
- Errors are reported separately for 2020, 2021 and January-October 2022, with
  each period's November-December and January-October months.
- A labelling sensitivity rescales forecasts for the rising share of labelled
  records, because better labelling raises named-category counts without any
  change in demand.
- Panel forecasts describe this sample of participants, not Amazon-wide demand.
"""

from __future__ import annotations

import calendar
from datetime import date, datetime, timezone
from typing import Any

from src.config import PROJECT_ROOT, resolve_path, source_label
from src.context import StageContext, StageError
from src.db import run_sql_file, sql_list, sql_literal, sql_params

REPORT_PATH = PROJECT_ROOT / "reports" / "forecasting.md"
REVIEW_DIR = PROJECT_ROOT / "data" / "processed" / "phase10"
REVIEW_TABLES = ("forecast_panel", "forecast_labelling", "forecast_accuracy", "forecast_monthly", "fact_forecast",
                 "forecast_type_choice", "panel_structure")
LABEL_NAMES = {"analysis": "merged gift-card labels", "source": "original labels"}
METHODS = ["previous month", "previous-year month", "3-month moving average",
           "blend (previous-year month and moving average)"]
SHORT = dict(zip(METHODS, ["Previous month", "Previous-year month", "3-month moving average", "Blend"]))
SCOPE_ALL = "all panel categories"


def forecast_periods(cfg: dict[str, Any]) -> list[tuple[int, str, str, date, date]]:
    """Reporting windows: each evaluation period, then its holiday months and its January-to-last-comparison-month
    months (when the period is longer than that). Rows: (order, label, type, start, end)."""
    holiday = sorted(int(m) for m in cfg["analysis"]["holiday_months"])
    last = int(cfg["exploratory"]["comparison_last_month"])
    periods = cfg["forecasting"]["evaluation_periods"]
    rows: list[tuple[int, str, str, date, date]] = []
    for p in periods:
        rows.append((len(rows) + 1, str(p["label"]), "period", p["start"], p["end"]))
    for p in periods:
        year = p["start"].year
        h_start = max(p["start"], date(year, holiday[0], 1))
        h_end = min(p["end"], date(year, holiday[-1], calendar.monthrange(year, holiday[-1])[1]))
        if h_start <= h_end:
            label = f"{calendar.month_name[holiday[0]]}–{calendar.month_name[holiday[-1]]} {year}"
            rows.append((len(rows) + 1, label, "holiday months", h_start, h_end))
    for p in periods:
        year = p["start"].year
        c_end = date(year, last, calendar.monthrange(year, last)[1])
        if p["start"] <= date(year, 1, 1) and p["end"] > c_end:
            rows.append((len(rows) + 1, f"January–{calendar.month_name[last]} {year}", "january to comparison month",
                         date(year, 1, 1), c_end))
    return rows


# --------------------------------------------------------------------------
# Stage
# --------------------------------------------------------------------------

def forecasting(ctx: StageContext) -> None:
    con, cfg = ctx.con, ctx.cfg
    tables = {f"{s}.{t}" for s, t in con.execute("SELECT table_schema, table_name FROM information_schema.tables").fetchall()}
    for needed in ("core.fact_purchases", "core.fact_customer_category_day", "core.category_types", "core.dim_date"):
        if needed not in tables:
            raise StageError(f"{needed} does not exist; run the earlier stages first")
    con.execute("CREATE OR REPLACE TEMP TABLE forecast_periods (period_order INTEGER, period VARCHAR, "
                "period_type VARCHAR, start_date DATE, end_date DATE)")
    con.executemany("INSERT INTO forecast_periods VALUES (?, ?, ?, ?, ?)", forecast_periods(cfg))
    f, e = cfg["forecasting"], cfg["eligibility"]
    periods = f["evaluation_periods"]
    run_sql_file(con, resolve_path(cfg, "sql_dir") / "23_forecasting.sql", {
        **sql_params(cfg),
        "forecast_panel_years": sql_list(e["forecast_panel_years"]),
        "panel_year_count": str(len(set(int(y) for y in e["forecast_panel_years"]))),
        "forecast_min_shoppers": str(int(e["forecast_min_shoppers"])),
        "ma_months": str(int(f["moving_average_months"])),
        "seasonal_lag": str(int(f["seasonal_lag_months"])),
        "blend_weight": repr(float(f["blend_seasonal_weight"])),
        "evaluation_start": periods[0]["start"].isoformat(),
        "evaluation_end": periods[-1]["end"].isoformat(),
        "choose_on": str(f["type_method_choice"]["choose_on"]).replace("'", "''"),
        "evaluate_on": str(f["type_method_choice"]["evaluate_on"]).replace("'", "''"),
    })
    for version, n in con.execute("SELECT label_version, COUNT(*) FROM mart.forecast_panel GROUP BY 1 "
                                  "ORDER BY 1 DESC").fetchall():
        wapes = con.execute(
            "SELECT period, method_order, wape FROM mart.forecast_accuracy WHERE label_version = ? AND scope = ? "
            "AND period_type = 'period' ORDER BY period_order, method_order", [version, SCOPE_ALL]).fetchall()
        text = "; ".join(f"{period} {'/'.join(_p(w, 2) for p2, _, w in wapes if p2 == period)}"
                         for period in dict.fromkeys(p for p, _, _ in wapes))
        ctx.log(f"  {LABEL_NAMES[version]}: {n} panel categories; WAPE (previous month / previous-year month / "
                f"moving average / blend): {text}")

    checks = forecasting_checks(ctx)
    con.execute("DELETE FROM meta.analysis_checks WHERE run_id = ? AND phase = 10", [ctx.run_id])
    con.executemany("INSERT INTO meta.analysis_checks VALUES (?, 10, ?, ?, ?)",
                    [[ctx.run_id, n, bool(p), d] for n, p, d in checks])
    for name, passed, detail in checks:
        ctx.log(f"  [{'pass' if passed else 'FAIL'}] {name}: {detail}")
    failed = [n for n, p, _ in checks if not p]
    if failed:
        raise StageError(f"Phase 10 checks failed: {', '.join(failed)}")

    if ctx.is_real:
        REPORT_PATH.write_text(render_report(ctx, checks), encoding="utf-8")
        REVIEW_DIR.mkdir(parents=True, exist_ok=True)
        source, status = cfg["sources"]["analysis_source"], cfg["sources"]["analysis_source_status"]
        for table in REVIEW_TABLES:
            con.execute(
                f"COPY (SELECT {sql_literal(source)} AS analysis_source, {sql_literal(status)} AS source_status, * "
                f"FROM mart.{table}) TO '{(REVIEW_DIR / f'{table}.csv').as_posix()}' (HEADER)")
        ctx.log("  wrote reports/forecasting.md and data/processed/phase10/")


# --------------------------------------------------------------------------
# Checks
# --------------------------------------------------------------------------

def forecasting_checks(ctx: StageContext) -> list[tuple[str, bool, str]]:
    con, cfg = ctx.con, ctx.cfg
    f, e = cfg["forecasting"], cfg["eligibility"]
    checks: list[tuple[str, bool, str]] = []

    # 1. Point-in-time eligibility: the panel is unchanged when only records before the first forecast year exist.
    years = sorted(set(int(y) for y in e["forecast_panel_years"]))
    cutoff = date(years[-1] + 1, 1, 1).isoformat()
    rule = " AND ".join(f"COUNT(DISTINCT customer_id) FILTER (WHERE YEAR(order_date) = {y}) >= "
                        f"{int(e['forecast_min_shoppers'])}" for y in years)
    recomputed = set(con.execute(
        f"WITH d AS (SELECT DISTINCT 'source' AS lv, source_category AS c, customer_id, order_date FROM core.fact_purchases "
        f"WHERE source_category IS NOT NULL AND order_date < DATE '{cutoff}' UNION ALL SELECT 'analysis', category, "
        f"customer_id, order_date FROM core.fact_customer_category_day WHERE order_date < DATE '{cutoff}') "
        f"SELECT lv, c FROM d GROUP BY lv, c HAVING {rule}").fetchall())
    panel = set(con.execute("SELECT label_version, category FROM mart.forecast_panel").fetchall())
    counts = {v: sum(1 for lv, _ in panel if lv == v) for v in ("source", "analysis")}
    checks.append(("forecast panel uses only data from before the first forecast year", recomputed == panel,
                   f"{counts['source']} categories (original labels), {counts['analysis']} (merged); "
                   f"{len(recomputed ^ panel)} differ when later data are removed"))

    # 2. Complete grid.
    rows, keys, expected = con.execute(
        "SELECT COUNT(*), COUNT(DISTINCT (label_version, category, month_start)), "
        "(SELECT COUNT(*) FROM mart.forecast_panel) * (SELECT COUNT(DISTINCT month_start) FROM core.dim_date) "
        "FROM mart.forecast_grid").fetchone()
    checks.append(("category-month grid is complete with unique keys", rows == keys == expected,
                   f"{rows:,} rows, {keys:,} keys, {expected:,} expected"))

    # 3. Grid reconciles with the purchase-day tables.
    grid = dict(con.execute("SELECT label_version, SUM(purchase_days) FROM mart.forecast_grid GROUP BY 1").fetchall())
    source_days = con.execute(
        "SELECT COUNT(*) FROM (SELECT DISTINCT customer_id, source_category, order_date FROM core.fact_purchases AS p "
        "JOIN mart.forecast_panel AS f ON f.label_version = 'source' AND f.category = p.source_category)").fetchone()[0]
    merged_days = con.execute(
        "SELECT COUNT(*) FROM core.fact_customer_category_day AS d JOIN mart.forecast_panel AS f "
        "ON f.label_version = 'analysis' AND f.category = d.category").fetchone()[0]
    ok = (grid.get("source", 0) or 0) == source_days and (grid.get("analysis", 0) or 0) == merged_days
    checks.append(("grid purchase-days reconcile with the purchase-day tables", ok,
                   f"original {grid.get('source', 0) or 0:,} of {source_days:,}; merged "
                   f"{grid.get('analysis', 0) or 0:,} of {merged_days:,}"))

    # 4. One step ahead: every forecast recomputed from earlier months by date arithmetic.
    lag, k, w = int(f["seasonal_lag_months"]), int(f["moving_average_months"]), float(f["blend_seasonal_weight"])
    wrong = con.execute(f"""
        WITH ma AS (
            SELECT a.label_version, a.category, a.month_start, AVG(b.purchase_days) AS ma, COUNT(*) AS n
            FROM mart.forecast_grid AS a JOIN mart.forecast_grid AS b
              ON b.label_version = a.label_version AND b.category = a.category
             AND b.month_start >= CAST(a.month_start - INTERVAL {k} MONTH AS DATE) AND b.month_start < a.month_start
            GROUP BY ALL)
        SELECT COUNT(*) FROM mart.fact_forecast AS f
        LEFT JOIN mart.forecast_grid AS g1 ON g1.label_version = f.label_version AND g1.category = f.category
             AND g1.month_start = CAST(f.month_start - INTERVAL 1 MONTH AS DATE)
        LEFT JOIN mart.forecast_grid AS gs ON gs.label_version = f.label_version AND gs.category = f.category
             AND gs.month_start = CAST(f.month_start - INTERVAL {lag} MONTH AS DATE)
        LEFT JOIN ma ON ma.label_version = f.label_version AND ma.category = f.category AND ma.month_start = f.month_start
        WHERE f.forecast IS NULL
           OR (f.method_order = 1 AND f.forecast IS DISTINCT FROM g1.purchase_days)
           OR (f.method_order = 2 AND f.forecast IS DISTINCT FROM gs.purchase_days)
           OR (f.method_order = 3 AND (ma.n IS DISTINCT FROM {k} OR ABS(f.forecast - ma.ma) > 1e-9))
           OR (f.method_order = 4 AND (ma.n IS DISTINCT FROM {k}
               OR ABS(f.forecast - ({w} * gs.purchase_days + (1 - {w}) * ma.ma)) > 1e-9))""").fetchone()[0]
    checks.append(("every forecast uses only earlier months (recomputed by date arithmetic)", wrong == 0,
                   f"{wrong} forecasts differ"))

    # 5. Every evaluation month has all four forecasts for every panel category.
    have, want = con.execute(
        "SELECT COUNT(*), (SELECT COUNT(*) FROM mart.forecast_panel) * (SELECT COUNT(DISTINCT month_start) "
        f"FROM core.dim_date WHERE date BETWEEN DATE '{f['evaluation_periods'][0]['start'].isoformat()}' "
        f"AND DATE '{f['evaluation_periods'][-1]['end'].isoformat()}') * {len(METHODS)} "
        "FROM mart.fact_forecast WHERE forecast IS NOT NULL").fetchone()
    checks.append(("every evaluation month has all four forecasts for every panel category", have == want,
                   f"{have:,} of {want:,}"))

    # 6. Labelled-record shares.
    records, total, bad = con.execute(
        "SELECT SUM(records), (SELECT COUNT(*) FROM core.fact_purchases), "
        "COUNT(*) FILTER (WHERE NOT (labelled_share > 0 AND labelled_share <= 1)) FROM mart.forecast_labelling").fetchone()
    checks.append(("labelled-record shares are valid and cover every record", (records or 0) == total and bad == 0,
                   f"{records or 0:,} of {total:,} records; {bad} invalid shares"))

    # 7. Period totals reconcile with the category-month forecasts.
    diff = con.execute(
        "SELECT COUNT(*) FROM (SELECT label_version, method_order, SUM(actual_total) AS a, SUM(category_months) AS n "
        "FROM mart.forecast_accuracy WHERE scope = ? AND period_type = 'period' GROUP BY ALL) AS acc "
        "FULL JOIN (SELECT label_version, method_order, SUM(actual) AS a, COUNT(*) AS n FROM mart.fact_forecast "
        "GROUP BY ALL) AS ff USING (label_version, method_order) WHERE acc.a IS DISTINCT FROM ff.a "
        "OR acc.n IS DISTINCT FROM ff.n", [SCOPE_ALL]).fetchone()[0]
    checks.append(("period accuracy totals reconcile with the category-month forecasts", diff == 0,
                   f"{diff} method totals differ"))
    return checks


# --------------------------------------------------------------------------
# Report
# --------------------------------------------------------------------------

def _p(x: Any, digits: int = 1) -> str:
    return "–" if x is None else f"{100 * float(x):.{digits}f}%"


def _pts(x: Any, digits: int = 1) -> str:
    return "–" if x is None else f"{100 * float(x):+.{digits}f}"


def _n(x: Any, digits: int = 0) -> str:
    return "–" if x is None else f"{float(x):,.{digits}f}"


def _table(headers: list[str], rows: list[list[Any]], align: str | None = None) -> str:
    align = align or "l" + "r" * (len(headers) - 1)
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---:" if a == "r" else "---" for a in align) + " |"]
    return "\n".join(lines + ["| " + " | ".join(str(c) for c in row) + " |" for row in rows])


def render_report(ctx: StageContext, checks: list[tuple[str, bool, str]]) -> str:
    con, cfg = ctx.con, ctx.cfg
    f, e = cfg["forecasting"], cfg["eligibility"]
    merged, original = LABEL_NAMES["analysis"], LABEL_NAMES["source"]
    cols = ["label_version", "scope", "period_order", "period", "period_type", "method_order", "method", "categories",
            "months", "category_months", "actual_total", "forecast_total", "wape", "mae", "bias",
            "wape_labelling_adjusted", "bias_labelling_adjusted"]
    acc = [dict(zip(cols, r)) for r in con.execute(
        f"SELECT {', '.join(cols)} FROM mart.forecast_accuracy ORDER BY scope_order, scope, period_order, method_order"
    ).fetchall()]

    def cell(version, period, method, scope=SCOPE_ALL):
        return next((r for r in acc if (r["label_version"], r["period"], r["method"], r["scope"])
                     == (version, period, method, scope)), None)

    def periods_of(kind, version="analysis"):
        return list(dict.fromkeys(r["period"] for r in acc if r["period_type"] == kind and r["label_version"] == version))

    main_periods = periods_of("period")
    out: list[str] = []
    add = out.append
    add("# Forecasting (Phase 10)\n")
    add(f"> **{source_label(cfg)}**\n>\n> Run `{ctx.run_id}`, generated {datetime.now(timezone.utc):%Y-%m-%d} by "
        "`python run_pipeline.py` (stage `forecasting`). Aggregates only. Every table states its category-label "
        f"version (D-046): {merged} for the main figures, {original} as the basis of the reproduction checks.\n")

    panel = dict(con.execute("SELECT label_version, COUNT(*) FROM mart.forecast_panel GROUP BY 1").fetchall())
    start, end = f["evaluation_periods"][0]["start"], f["evaluation_periods"][-1]["end"]
    coverage = con.execute(
        "SELECT (SELECT SUM(purchase_days) FROM mart.forecast_grid WHERE label_version = 'analysis' AND month_start "
        "BETWEEN ? AND ?), (SELECT COUNT(*) FROM core.fact_customer_category_day WHERE order_date BETWEEN ? AND ?)",
        [start, end, start, end]).fetchone()
    years = sorted(set(int(y) for y in e["forecast_panel_years"]))
    add("## 1. Design and cautions\n")
    add("- **Measure:** monthly customer-category purchase-days (an account buying in a category on a given day counts "
        "once, however many items it bought).")
    add(f"- **Panel:** categories with at least {e['forecast_min_shoppers']} distinct shoppers in each of "
        f"{' and '.join(map(str, years))}: {panel.get('analysis', 0)} categories ({merged}), "
        f"{panel.get('source', 0)} ({original}). Eligibility uses only data from before the first forecast month. "
        + (f"The panel holds {_p(coverage[0] / coverage[1])} of all named-category purchase-days from "
           f"{start:%B %Y} to {end:%B %Y} ({merged})." if coverage[1] else ""))
    add("- **Grid:** every panel category has every month, with zero months filled (each participant's history covers "
        "the whole window).")
    add(f"- **Four baselines**, each a rolling one-step-ahead forecast from earlier months only: the previous month; "
        f"the same month {f['seasonal_lag_months']} months earlier (previous-year month); the mean of the "
        f"{f['moving_average_months']} months before (moving average); and the blend "
        f"{f['blend_seasonal_weight']} × previous-year month + {1 - float(f['blend_seasonal_weight'])} × moving average. "
        "No parameter is fitted, so nothing is tuned on the evaluation periods.")
    add("- **Metrics:** WAPE = Σ|forecast − actual| ÷ Σ actual; MAE = mean absolute error in purchase-days per "
        "category-month; bias = Σ(forecast − actual) ÷ Σ actual (negative = under-forecast). Each is computed over all "
        "panel category-months in the window.")
    add("- **Cautions.** These are forecasts of purchases by this sample of participants in the panel's categories, "
        "**not Amazon-wide demand**. Participants were recruited as active account holders in 2022–2023 and supplied "
        "their own histories (selection bias). Documented shifts (R9), not corrected: the pandemic from March 2020; "
        "Prime Day held in October in 2020 and in June in 2021; the October 2022 Prime Early Access sale falls in the "
        "last forecast month.\n")

    def method_table(version, periods, key, fmt):
        body = []
        for method in METHODS:
            row = [SHORT[method]]
            for period in periods:
                c = cell(version, period, method)
                row.append(fmt(c[key]) if c else "–")
            body.append(row)
        return _table(["Method"] + periods, body)

    add(f"## 2. Accuracy by period ({merged})\n")
    totals = [cell("analysis", p, METHODS[0]) for p in main_periods]
    add("Actual purchase-days: " + "; ".join(f"{p} {_n(c['actual_total'])} over {c['months']} months"
                                             for p, c in zip(main_periods, totals) if c) + ".\n")
    add("**WAPE**\n")
    add(method_table("analysis", main_periods, "wape", lambda x: _p(x, 2)))
    add("\n**Bias** (negative = under-forecast)\n")
    add(method_table("analysis", main_periods, "bias", lambda x: _p(x, 2)))
    add("\n**MAE** (purchase-days per category-month)\n")
    add(method_table("analysis", main_periods, "mae", lambda x: _n(x, 2)))
    add("")

    add(f"## 3. Reproduction on {original}\n")
    add(f"{panel.get('source', 0)} panel categories. WAPE:\n")
    add(method_table("source", periods_of("period", "source"), "wape", lambda x: _p(x, 2)))
    add("\nBias:\n")
    add(method_table("source", periods_of("period", "source"), "bias", lambda x: _p(x, 2)))
    add("")

    holiday_periods = periods_of("holiday months")
    last_month = int(cfg["exploratory"]["comparison_last_month"])
    window = periods_of("january to comparison month") + [
        str(p["label"]) for p in f["evaluation_periods"]
        if (p["start"].month, p["start"].day) == (1, 1) and p["end"].month == last_month
        and p["end"].day == calendar.monthrange(p["end"].year, last_month)[1]]
    add(f"## 4. Holiday months and comparable January–{calendar.month_name[int(cfg['exploratory']['comparison_last_month'])]}"
        f" windows ({merged})\n")
    add("The January–October 2022 period has no holiday months, so it is compared with the same months of earlier "
        "years.\n")
    if holiday_periods or window:
        add("**WAPE**\n")
        add(method_table("analysis", holiday_periods + window, "wape", lambda x: _p(x, 2)))
        add("\n**Bias**\n")
        add(method_table("analysis", holiday_periods + window, "bias", lambda x: _p(x, 2)))
        add("")

    add("## 5. Forecast bias and labelling\n")
    add("The share of records with no category falls every year, so named-category counts rise each year even with "
        "no change in demand. **Part of any under-forecast is therefore better labelling, not demand.** The "
        "previous-year forecast is the most exposed, because it reaches back twelve months.\n")
    labelling = con.execute(
        "SELECT YEAR(month_start) AS year, SUM(records), SUM(missing_category_records) FROM mart.forecast_labelling "
        "WHERE records > 0 GROUP BY 1 ORDER BY 1").fetchall()
    body, previous = [], None
    for year, records, missing in labelling:
        share = 1 - missing / records if records else None
        body.append([str(year), _n(records), _n(missing), _p(missing / records if records else None, 2),
                     _pts(share / previous - 1, 1) if previous and share else "–"])
        previous = share
    add(_table(["Year", "Records", "No category", "Missing-category rate", "Change in labelled share (%)"], body))
    add("\nAs a sensitivity, every month a forecast uses is rescaled to the forecast month's labelled share, assuming "
        "unlabelled records are spread across categories in proportion to their purchase-days (an assumption: the "
        f"labels may be missing unevenly). Bias as measured and after that adjustment ({merged}):\n")
    body = []
    for method in METHODS:
        row = [SHORT[method]]
        for period in main_periods:
            c = cell("analysis", period, method)
            row.append(f"{_p(c['bias'], 2)} → {_p(c['bias_labelling_adjusted'], 2)}" if c else "–")
        body.append(row)
    add(_table(["Method"] + main_periods, body))
    blend_rows = [(p, cell("analysis", p, METHODS[3])) for p in main_periods]
    lines = []
    for p, c in blend_rows:
        if c and c["bias"] is not None and c["bias_labelling_adjusted"] is not None:
            shift = c["bias_labelling_adjusted"] - c["bias"]
            lines.append(f"{p}: {_p(c['bias'], 2)} as measured, {_p(c['bias_labelling_adjusted'], 2)} adjusted "
                         f"({_pts(shift, 2)} points)")
    if lines:
        add("\nBlend: " + "; ".join(lines) + ".")
        under = [(p, c) for p, c in blend_rows if c and c["bias_labelling_adjusted"] is not None
                 and c["bias_labelling_adjusted"] < 0]
        if under:
            worst = min(under, key=lambda pc: pc[1]["bias_labelling_adjusted"])
            add(f"After the adjustment the blend still under-forecasts in {', '.join(p for p, _ in under)} (most in "
                f"{worst[0]}, {_p(worst[1]['bias_labelling_adjusted'], 2)}).")
        add("")
    structure = con.execute(
        "SELECT year, first_observed, last_observed, active_accounts, panel_purchase_days_merged "
        "FROM mart.panel_structure ORDER BY year").fetchall()
    if len(structure) >= 2:
        first_year, last_year = structure[0][0], structure[-1][0]
        joined_later = sum(r[1] for r in structure[1:])
        left_early = sum(r[2] for r in structure[:-1])
        accounts = sum(r[1] for r in structure)
        days = {r[0]: r[4] for r in structure}
        growth = {y: days[y] / days[y - 1] - 1 for y in sorted(days) if y - 1 in days and days[y - 1]}
        full_years = sorted({q["start"].year for q in f["evaluation_periods"]
                             if (q["start"].month, q["start"].day, q["end"].month, q["end"].day) == (1, 1, 12, 31)})
        before = [y for y in growth if full_years and y < full_years[0]]
        surge_years = [y for y in full_years if y in growth]
        add("**What the remaining under-forecast reflects.** The data support two reasons, and neither is market "
            f"demand. First, the surge in purchasing in {surge_years[0]}–{str(surge_years[-1])[-2:]}: panel "
            "purchase-days rose " + " and ".join(f"{_pts(growth[y], 1)}% in {y}" for y in surge_years)
            + (f", against {_pts(growth[before[-1]], 1)}% in {before[-1]}" if before else "")
            + f" ({merged}; full years). Second, the panel's "
            f"structure: accounts join over time but few leave. {joined_later:,} participants were first observed after "
            f"{first_year}, while only {left_early:,} of {accounts:,} ({_p(left_early / accounts, 1)}) made no purchase "
            f"in {last_year}, because every participant still held an active account when the data were collected. "
            "Forecasts built from earlier months therefore under-forecast partly by design. **This describes the panel, "
            "not market demand.**\n")
        end = cfg["analysis"]["end_date"]
        add(_table(["Year", "Accounts active", "Panel purchase-days"],
                   [[f"{y} (January–{end:%B})" if y == end.year and end.month != 12 else str(y), _n(a), _n(d)]
                    for y, _, _, a, d in structure]))
        add("")

    add(f"## 6. Monthly errors ({merged})\n")
    monthly = con.execute(
        "SELECT month_start, method_order, actual_total, wape, bias, missing_category_rate FROM mart.forecast_monthly "
        "WHERE label_version = 'analysis' ORDER BY month_start, method_order").fetchall()
    events: dict[tuple[int, int], list[str]] = {}
    for ev in cfg["retail_calendar"].get("promotional_events") or []:
        events.setdefault((ev["start"].year, ev["start"].month), []).append(ev["event"])
    by_month: dict[date, dict[int, tuple]] = {}
    for month, order, actual, wape, bias, missing in monthly:
        by_month.setdefault(month, {})[order] = (actual, wape, bias, missing)
    body = []
    for month, m in by_month.items():
        actual = next(iter(m.values()))[0]
        body.append([f"{month:%Y-%m}", _n(actual)] + [_p(m[o][1], 1) if o in m else "–" for o in (1, 2, 3, 4)]
                    + [_p(m[4][2], 1) if 4 in m else "–", _p(next(iter(m.values()))[3], 2),
                       ", ".join(events.get((month.year, month.month), []))])
    add(_table(["Month", "Actual", "WAPE previous month", "WAPE previous-year month", "WAPE moving average",
                "WAPE blend", "Bias blend", "Missing-category rate", "Promotion"], body, "lrrrrrrrl"))
    add("\nFull detail by method: `data/processed/phase10/forecast_monthly.csv` (local).\n")

    add(f"## 7. By category type ({merged}; frozen Phase 3 typology)\n")
    types = list(cfg["category_types"]["assignment_order"])
    type_counts = dict(con.execute("SELECT category_type, COUNT(*) FROM mart.forecast_panel WHERE label_version = "
                                   "'analysis' GROUP BY 1").fetchall())
    body = []
    for t in types + sorted(set(type_counts) - set(types)):
        for period in main_periods:
            cs = [cell("analysis", period, method, t) for method in METHODS]
            if not any(cs):
                continue
            body.append([f"{t} ({type_counts.get(t, 0)})", period] + [_p(c["wape"], 1) if c else "–" for c in cs]
                        + [_p(cs[3]["bias"], 1) if cs[3] else "–"])
    add(_table(["Type (categories)", "Period", "WAPE previous month", "WAPE previous-year month",
                "WAPE moving average", "WAPE blend", "Bias blend"], body, "llrrrrr"))
    add("")
    choice_cols = ["scope_order", "scope", "chosen_on", "chosen_method", "choice_wape", "evaluated_on",
                   "evaluation_wape", "evaluation_bias", "evaluation_wape_blend", "evaluation_bias_blend",
                   "evaluation_best_method", "evaluation_best_wape"]
    choice = [dict(zip(choice_cols, r)) for r in con.execute(
        f"SELECT {', '.join(choice_cols)} FROM mart.forecast_type_choice WHERE label_version = 'analysis' "
        "ORDER BY scope_order, scope").fetchall()]
    if choice:
        chosen_on, evaluated_on = choice[0]["chosen_on"], choice[0]["evaluated_on"]
        order = {t: i for i, t in enumerate(types)}
        rows = sorted(choice, key=lambda r: (r["scope_order"], order.get(r["scope"], len(order)), r["scope"]))
        add(f"**A method per type, chosen on {chosen_on} and judged on {evaluated_on}** (owner, Phase 10 approval; "
            f"D-054). Each type's method is the one with the lowest WAPE in {chosen_on}; the {evaluated_on} column is "
            f"then an honest test. The last column, the best method within {evaluated_on} itself, is picked on the test "
            "period and is description only.\n")
        add(_table(["Scope", f"Method chosen on {chosen_on} (WAPE then)", f"{evaluated_on}: WAPE (bias)",
                    f"{evaluated_on}: blend WAPE (bias)", f"Best within {evaluated_on} (description only)"],
                   [[r["scope"] if r["scope_order"] else f"**{r['scope']}**",
                     f"{SHORT.get(r['chosen_method'], r['chosen_method'])} ({_p(r['choice_wape'], 2)})",
                     f"{_p(r['evaluation_wape'], 2)} ({_p(r['evaluation_bias'], 2)})",
                     f"{_p(r['evaluation_wape_blend'], 2)} ({_p(r['evaluation_bias_blend'], 2)})",
                     f"{SHORT.get(r['evaluation_best_method'], r['evaluation_best_method'])} "
                     f"({_p(r['evaluation_best_wape'], 2)})"] for r in rows], "lllll"))
        add("")

    add(f"## 8. Most accurate method per category ({merged})\n")
    wins = con.execute("""
        WITH c AS (
            SELECT f.label_version, p.period_order, p.period, f.category, f.method_order,
                   SUM(f.abs_error) / NULLIF(SUM(f.actual), 0) AS wape
            FROM mart.fact_forecast AS f
            JOIN forecast_periods AS p ON f.month_start BETWEEN p.start_date AND p.end_date
            WHERE p.period_type = 'period' AND f.label_version = 'analysis'
            GROUP BY ALL),
        best AS (
            SELECT *, ROW_NUMBER() OVER (PARTITION BY period, category ORDER BY wape, method_order) AS r FROM c
            WHERE wape IS NOT NULL)
        SELECT period_order, period, method_order, COUNT(*) FROM best WHERE r = 1 GROUP BY ALL ORDER BY 1, 3
    """).fetchall()
    table = {(p, m): n for _, p, m, n in wins}
    add("Number of categories for which each method has the lowest WAPE within the period (ties go to the simpler "
        "method).\n")
    add(_table(["Method"] + main_periods,
               [[SHORT[method]] + [str(table.get((p, i), 0)) for p in main_periods]
                for i, method in enumerate(METHODS, start=1)]))
    add("")

    add(f"## 9. What the results show ({merged})\n")
    promo_bias = [(f"{month:%B %Y}", by_month[month][4][2], ", ".join(events[(month.year, month.month)]))
                  for month in by_month if (month.year, month.month) in events and 4 in by_month[month]]
    for line in _findings(cell, main_periods, holiday_periods, types, promo_bias, choice):
        add(line)
    add("")

    add("## 10. Phase 10 checks\n")
    add(_table(["Check", "Result", "Detail"], [[n, "pass" if p else "FAIL", d] for n, p, d in checks], "lll"))
    add("\nNot claimed: these baselines say nothing about Amazon-wide demand, and none is a fitted model. They set the "
        "accuracy any more complex forecast for this panel would have to beat.\n")
    return "\n".join(out) + "\n"


def _findings(cell, main_periods: list[str], holiday_periods: list[str], types: list[str],
              promo_bias: list[tuple[str, float, str]], choice: list[dict]) -> list[str]:
    """Data-driven statements, including hypotheses that did not hold."""
    lines: list[str] = []
    blend, seasonal_method = METHODS[3], METHODS[1]
    for period in main_periods:
        cs = {m: cell("analysis", period, m) for m in METHODS}
        if not all(cs.values()):
            continue
        best = min(METHODS, key=lambda m: cs[m]["wape"])
        text = f"- **{period}:** lowest WAPE {SHORT[best].lower()} ({_p(cs[best]['wape'], 2)})"
        if best != blend:
            text += f"; the blend reaches {_p(cs[blend]['wape'], 2)}"
        text += (f". Blend bias {_p(cs[blend]['bias'], 2)} ({_p(cs[blend]['bias_labelling_adjusted'], 2)} after the "
                 "labelling adjustment).")
        lines.append(text)
    complete = [p for p in main_periods if all(cell("analysis", p, m) for m in METHODS)]
    blend_best = [p for p in complete if min(METHODS, key=lambda m: cell("analysis", p, m)["wape"]) == blend]
    not_best = [p for p in complete if p not in blend_best]
    if not_best:
        worst = min(not_best, key=lambda p: cell("analysis", p, seasonal_method)["bias"])
        lines.append(f"- **Hypothesis that did not hold:** the blend is the most accurate baseline in every period. It is "
                     f"not in {', '.join(not_best)}" + (f" (it is in {', '.join(blend_best)})" if blend_best else "")
                     + ". Its seasonal half carries last year's level forward, so it fails when the level shifts: the "
                     f"previous-year-month bias is {_p(cell('analysis', worst, seasonal_method)['bias'], 2)} in {worst}.")
    elif complete:
        lines.append("- The blend is the most accurate baseline in every period.")
    for period in holiday_periods:
        cs = {m: cell("analysis", period, m) for m in METHODS}
        if not all(cs.values()):
            continue
        best = min(METHODS, key=lambda m: cs[m]["wape"])
        ma, seasonal = cs[METHODS[2]], cs[seasonal_method]
        text = (f"- **{period}:** lowest WAPE {SHORT[best].lower()} ({_p(cs[best]['wape'], 2)}); moving-average bias "
                f"{_p(ma['bias'], 2)}, previous-year-month bias {_p(seasonal['bias'], 2)}")
        if ma["bias"] < 0 and ma["bias"] < seasonal["bias"]:
            text += ": the moving average lags the holiday rise"
        lines.append(text + ".")
    holiday_complete = [p for p in holiday_periods if all(cell("analysis", p, m) for m in METHODS)]
    seasonal_best = [p for p in holiday_complete
                     if min(METHODS, key=lambda m: cell("analysis", p, m)["wape"]) == seasonal_method]
    seasonal_not = [p for p in holiday_complete if p not in seasonal_best]
    if seasonal_not:
        lines.append("- **Hypothesis that did not hold:** the previous-year month is the best forecast for the holiday "
                     f"months. It is not in {', '.join(seasonal_not)}"
                     + (f" (it is in {', '.join(seasonal_best)})" if seasonal_best else "") + ".")
    total = next((r for r in choice if r["scope_order"] == 0), None)
    typed = [r for r in choice if r["scope_order"] == 1 and r["scope"] in types]
    if total and typed:
        picks = "; ".join(f"{r['scope']} {SHORT.get(r['chosen_method'], r['chosen_method']).lower()}"
                          for r in sorted(typed, key=lambda r: types.index(r["scope"])))
        diff = total["evaluation_wape"] - total["evaluation_wape_blend"]
        verdict = ("beats the blend" if diff < -0.0005 else "does no better than the blend" if diff > 0.0005
                   else "matches the blend")
        lines.append(f"- **A method per category type**, chosen on {total['chosen_on']} ({picks}), reaches "
                     f"{_p(total['evaluation_wape'], 2)} WAPE in {total['evaluated_on']} against "
                     f"{_p(total['evaluation_wape_blend'], 2)} for the blend everywhere ({_pts(diff, 2)} points): it "
                     f"{verdict} on a period it was not chosen on. The best method within {total['evaluated_on']} for "
                     "each type is picked on the test period itself and is description only.")
    if promo_bias:
        lines.append("- **Promotion months:** blend bias " + "; ".join(f"{m} ({e}) {_p(b, 1)}" for m, b, e in promo_bias)
                     + ". Promotions are not modelled by any baseline.")
    return lines
