"""Phase 7: seasonality (spec Section 15).

Stage
  seasonality  writes core.retail_calendar (verified promotions, rule-based and
               fixed holidays, the back-to-school window), then sql/20 (holiday
               indices with promotion sensitivity, monthly indices, holiday
               cohorts, data for the signature return-probability chart) and the
               Phase 7 checks; in real mode it writes reports/seasonality.md.

Retail-calendar flags explain monthly patterns only (A11): they are never model
features or the basis for attributing demand to an event. Results are aggregate
and labelled with the source (D-031) and the label version (D-046).
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from src.config import PROJECT_ROOT, resolve_path, source_label
from src.context import StageContext, StageError
from src.db import run_sql_file, sql_list, sql_literal, sql_params
from src.retail_calendar import calendar_rows, rule_based_dates

REPORT_PATH = PROJECT_ROOT / "reports" / "seasonality.md"
REVIEW_DIR = PROJECT_ROOT / "data" / "processed" / "phase7"
REVIEW_TABLES = (
    "holiday_index_variants", "holiday_summary", "holiday_index_by_year", "holiday_indices", "monthly_seasonality",
    "month_of_year_index", "holiday_cohorts", "return_probability_by_recency", "return_probability_selected",
)
LABEL_NAMES = {"analysis": "merged gift-card labels", "source": "original labels"}


def write_retail_calendar(ctx: StageContext) -> None:
    years = [r[0] for r in ctx.con.execute("SELECT DISTINCT year FROM core.dim_date ORDER BY 1").fetchall()]
    rows = calendar_rows(ctx.cfg, years)
    ctx.con.execute("CREATE OR REPLACE TABLE core.retail_calendar (date DATE NOT NULL, event VARCHAR NOT NULL, "
                    "event_group VARCHAR NOT NULL, PRIMARY KEY (date, event))")
    ctx.con.executemany("INSERT INTO core.retail_calendar VALUES (?, ?, ?)", rows)


def seasonality(ctx: StageContext) -> None:
    if "category_panel" not in {r[0] for r in ctx.con.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_schema = 'core'"
    ).fetchall()}:
        raise StageError("core.category_panel does not exist; run category_framework first")
    cfg = ctx.cfg
    write_retail_calendar(ctx)
    run_sql_file(ctx.con, resolve_path(cfg, "sql_dir") / "20_seasonality.sql", {
        **sql_params(cfg),
        "index_years": sql_list(cfg["seasonality"]["index_years"]),
        "cohort_years": sql_list(cfg["seasonality"]["cohort_years"]),
        "index_threshold": str(float(cfg["seasonality"]["index_threshold"])),
        "recency_bucket_days": str(int(cfg["seasonality"]["recency_bucket_days"])),
        "signature_categories": "(" + ", ".join(sql_literal(c) for c in cfg["seasonality"]["signature_categories"]) + ")",
    })
    for version, index, raw, adjusted, calendar in ctx.con.execute(
        "SELECT label_version, panel_index, panel_categories_raw_at_threshold, panel_categories_adjusted_at_threshold, "
        "calendar_adjusted_index FROM mart.holiday_summary WHERE variant_order = 1 ORDER BY label_version DESC"
    ).fetchall():
        ctx.log(f"  {LABEL_NAMES[version]}: panel holiday index {index:.3f}; {raw} panel categories with a raw index "
                f">= {cfg['seasonality']['index_threshold']}, {adjusted} adjusted; calendar adjusted index "
                f"{'–' if calendar is None else f'{calendar:.2f}'}")

    checks = seasonality_checks(ctx)
    ctx.con.execute("DELETE FROM meta.analysis_checks WHERE run_id = ? AND phase = 7", [ctx.run_id])
    ctx.con.executemany("INSERT INTO meta.analysis_checks VALUES (?, 7, ?, ?, ?)",
                        [[ctx.run_id, n, bool(p), d] for n, p, d in checks])
    for name, passed, detail in checks:
        ctx.log(f"  [{'pass' if passed else 'FAIL'}] {name}: {detail}")
    failed = [n for n, p, _ in checks if not p]
    if failed:
        raise StageError(f"Phase 7 checks failed: {', '.join(failed)}")

    if ctx.is_real:
        REPORT_PATH.write_text(render_report(ctx, checks), encoding="utf-8")
        REVIEW_DIR.mkdir(parents=True, exist_ok=True)
        source, status = cfg["sources"]["analysis_source"], cfg["sources"]["analysis_source_status"]
        for table in REVIEW_TABLES:
            ctx.con.execute(
                f"COPY (SELECT {sql_literal(source)} AS analysis_source, {sql_literal(status)} AS source_status, * "
                f"FROM mart.{table}) TO '{(REVIEW_DIR / f'{table}.csv').as_posix()}' (HEADER)"
            )
        ctx.log("  wrote reports/seasonality.md and data/processed/phase7/")


def seasonality_checks(ctx: StageContext) -> list[tuple[str, bool, str]]:
    con, cfg = ctx.con, ctx.cfg
    checks: list[tuple[str, bool, str]] = []
    mismatches = 0
    for year in [r[0] for r in con.execute("SELECT DISTINCT year FROM core.dim_date").fetchall()]:
        for event, day in rule_based_dates(year).items():
            if event in cfg["retail_calendar"]["rule_based"]:
                found = con.execute("SELECT COUNT(*) FROM core.retail_calendar WHERE date = ? AND event = ?",
                                    [day, event]).fetchone()[0]
                mismatches += found != 1
    checks.append(("rule-based holidays are in the retail calendar on their computed dates", mismatches == 0,
                   f"{mismatches} mismatches"))
    promos = con.execute(
        "SELECT COUNT(*) FROM core.retail_calendar WHERE event_group = 'verified promotion'"
    ).fetchone()[0]
    expected = sum((e["end"] - e["start"]).days + 1 for e in cfg["retail_calendar"].get("promotional_events") or [])
    checks.append(("every verified promotion day is in the calendar", promos == expected, f"{promos} of {expected} days"))
    days = con.execute(
        "SELECT holiday_days, other_days FROM mart.holiday_index_variants WHERE variant_order = 1 LIMIT 1"
    ).fetchone()
    years = cfg["seasonality"]["index_years"]
    expect_hol = 61 * len(years)
    checks.append(("baseline indices use every November-December day of the index years",
                   days is None or days[0] == expect_hol, f"{None if days is None else days[0]} of {expect_hol} days"))
    monthly = con.execute(
        "SELECT (SELECT SUM(account_purchase_days) FROM mart.monthly_seasonality), (SELECT COUNT(*) FROM core.fact_customer_day)"
    ).fetchone()
    checks.append(("monthly account purchase-days reconcile", monthly[0] == monthly[1], f"{monthly[0]:,} of {monthly[1]:,}"))
    nesting = con.execute(
        "SELECT COUNT(*) FROM mart.holiday_cohorts WHERE NOT (returned_next_holiday_skipping_jan_oct <= returned_next_holiday "
        "AND returned_next_holiday <= eligible AND returned_jan_feb <= returned_jan_oct)"
    ).fetchone()[0]
    checks.append(("holiday cohort returns are nested consistently", nesting == 0, f"{nesting} violations"))
    return checks


# --------------------------------------------------------------------------
# Report
# --------------------------------------------------------------------------

def _pct(x: Any, digits: int = 1) -> str:
    return "–" if x is None else f"{100 * float(x):.{digits}f}%"


def _num(x: Any, digits: int = 0) -> str:
    return "–" if x is None else f"{float(x):,.{digits}f}"


def _table(headers: list[str], rows: list[list[Any]], align: str | None = None) -> str:
    align = align or "l" + "r" * (len(headers) - 1)
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---:" if a == "r" else "---" for a in align) + " |"]
    return "\n".join(lines + ["| " + " | ".join(str(c) for c in row) + " |" for row in rows])


def pool_bands(bands: list[tuple[float, int, int, int]], minimum: int, step: int) -> list[tuple[str, int, int, int]]:
    """Merge adjacent recency bands, left to right, until each holds at least `minimum` relationships.

    `bands` holds (band start, relationships, returned, holiday returned). A short tail is merged into the
    last pooled band. Returns (label, relationships, returned, holiday returned).
    """
    pooled: list[list] = []
    current: list | None = None
    for start, n, r, h in sorted(bands):
        if current is None:
            current = [start, start, 0, 0, 0]
        current[1] = start
        current[2] += n
        current[3] += r
        current[4] += h
        if current[2] >= minimum:
            pooled.append(current)
            current = None
    if current is not None:
        if pooled:
            last = pooled[-1]
            last[1] = current[1]
            last[2] += current[2]
            last[3] += current[3]
            last[4] += current[4]
        else:
            pooled.append(current)
    def label(a: float, b: float) -> str:
        end = 364 if b >= 360 else int(b) + step - 1
        return f"{int(a)}–{end}"
    return [(label(a, b), n, r, h) for a, b, n, r, h in pooled]


def add_selected_curves(con, cfg, add, minimum: int, merged: str) -> None:
    rows = con.execute(
        "SELECT category, recency_bucket_start, relationships, returned, holiday_returned "
        "FROM mart.return_probability_selected ORDER BY 1, 2"
    ).fetchall()
    if not rows:
        return
    step = cfg["seasonality"]["recency_bucket_days"]
    add(f"### Single categories: does the curve rise for last year's holiday buyers?\n")
    add(f"The type curves average many categories, so they could hide a rise among relationships last bought one "
        f"holiday season earlier (about 300–364 days before an October snapshot). Curves for "
        f"{', '.join(cfg['seasonality']['signature_categories'])} ({merged}, October 2019–2021 pooled); adjacent "
        f"{step}-day bands are merged until each holds at least {minimum} relationships.\n")
    by_cat: dict[str, list] = {}
    for c, b, n, r, h in rows:
        by_cat.setdefault(c, []).append((b, n, r, h))
    findings = []
    for category, bands in by_cat.items():
        pooled = pool_bands(bands, minimum, step)
        add(f"**{category}**\n")
        add(_table(["Days since last purchase", "Relationships", "Return within 12 months", "Return in the next holiday season"],
                   [[lab, _num(n), _pct(r / n), _pct(h / n)] for lab, n, r, h in pooled]))
        add("")
        early = [(n, r) for lab, n, r, h in pooled if int(lab.split("–")[0]) < 120]
        late = [(n, r) for lab, n, r, h in pooled if int(lab.split("–")[0]) >= 300]
        if early and late:
            e = sum(r for _, r in early) / sum(n for n, _ in early)
            l = sum(r for _, r in late) / sum(n for n, _ in late)  # noqa: E741
            findings.append((category, e, l))
    for category, e, l in findings:
        verdict = ("rises" if l - e >= 0.05 else "falls" if e - l >= 0.05 else "stays roughly flat")
        add(f"- **{category}:** the 12-month return rate {verdict}: {_pct(e)} for relationships last bought under "
            f"120 days earlier and {_pct(l)} for those last bought 300–364 days earlier.")
    add("\nWhere a single category's curve rises at 300–364 days, the falling type curve hides it: those shoppers "
        "are last year's holiday buyers, many of whom come back for the next holiday season.\n")


def render_report(ctx: StageContext, checks: list[tuple[str, bool, str]]) -> str:
    con, cfg = ctx.con, ctx.cfg
    minimum = cfg["publication"]["min_accounts_per_group"]
    threshold = cfg["seasonality"]["index_threshold"]
    years = cfg["seasonality"]["index_years"]
    merged, original = LABEL_NAMES["analysis"], LABEL_NAMES["source"]
    out: list[str] = []
    add = out.append
    add("# Seasonality (Phase 7)\n")
    add(f"> **{source_label(cfg)}**\n>\n> Run `{ctx.run_id}`, generated {datetime.now(timezone.utc):%Y-%m-%d} by "
        "`python run_pipeline.py` (stage `seasonality`). Aggregates only; groups under "
        f"{minimum} accounts are not shown. Every table states its category-label version (D-046).\n")

    add("## 1. Definitions and retail calendar\n")
    add(f"- **Holiday period:** November–December. **Index years:** {years[0]}–{years[-1]} (complete years), pooled. "
        "Rates are customer-category purchase-days per calendar day.")
    add("- **Raw holiday index:** November–December rate ÷ January–October rate. **Panel index:** the same, pooled over "
        "the panel categories. **Panel-adjusted index:** raw ÷ panel; below 1, the category's share falls in the "
        "holidays even if its purchases rise. **Year-normalized index:** the mean of each year's own raw index.")
    add("- **Frozen typology:** the holiday-seasonal type was set in Phase 3 from 2018–2020 seasons only (no 2021 "
        "outcome data); this phase describes all four complete years, so the indices differ slightly.")
    add("- **Retail calendar:** verified promotions (sources in `config.yaml`), Thanksgiving, Black Friday, Cyber Monday, "
        "Christmas, and explanatory flags for New Year's Day, Valentine's Day, Easter, Mother's Day, Father's Day, "
        "Halloween and the back-to-school window (August 1 – September 15, a labeled convention). Flags explain monthly "
        "patterns only; they are never model features or used to attribute demand to an event.\n")
    promos = cfg["retail_calendar"].get("promotional_events") or []
    add(_table(["Event", "Dates", "Source"], [[e["event"], f"{e['start']} – {e['end']}", f"[link]({e['source']})"]
                                             for e in promos], "lll"))
    add("")

    add("## 2. Monthly pattern\n")
    moy = con.execute("SELECT month, account_index, panel_index FROM mart.month_of_year_index ORDER BY month").fetchall()
    names = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
             "November", "December"]
    add(f"Each month's purchase-days per day ÷ that year's purchase-days per day, averaged over {years[0]}–{years[-1]} "
        f"(accounts: category labels not used; panel: {merged}).\n")
    add(_table(["Month", "Account index", "Panel index"], [[names[m - 1], f"{a:.3f}", f"{p:.3f}"] for m, a, p in moy]))
    peak = max(moy, key=lambda r: r[1])
    low = min(moy, key=lambda r: r[1])
    add(f"\nPeak month: {names[peak[0] - 1]} ({peak[1]:.3f}); lowest: {names[low[0] - 1]} ({low[1]:.3f}). Monthly detail "
        "with the retail events of each month: `data/processed/phase7/monthly_seasonality.csv` (local only).\n")

    add("## 3. Holiday indices\n")
    summ = con.execute(
        "SELECT variant_order, variant, label_version, panel_index, panel_categories, panel_categories_raw_at_threshold, "
        "panel_categories_adjusted_at_threshold, calendar_adjusted_index FROM mart.holiday_summary "
        "ORDER BY variant_order, label_version DESC"
    ).fetchall()
    add(f"Panel categories on both label versions; promotion sensitivity drops verified Prime Day dates from "
        "January–October and/or Black Friday to Cyber Monday from November–December.\n")
    add(_table(["Variant", "Labels", "Panel holiday index", "Panel categories", f"Raw index ≥ {threshold}",
                f"Adjusted index ≥ {threshold}", "Calendar, adjusted index"], [
        [v, LABEL_NAMES[lv], f"{pi:.3f}", _num(n), _num(r), _num(a), "–" if c is None else f"{c:.2f}"]
        for _, v, lv, pi, n, r, a, c in summ
    ], "llrrrrr"))
    top = con.execute(
        "SELECT category, raw_index, panel_adjusted_index, year_normalized_index, holiday_concentration "
        "FROM mart.holiday_indices WHERE label_version = 'analysis' AND is_panel ORDER BY panel_adjusted_index DESC LIMIT 12"
    ).fetchall()
    bottom = con.execute(
        "SELECT category, raw_index, panel_adjusted_index, year_normalized_index, holiday_concentration "
        "FROM mart.holiday_indices WHERE label_version = 'analysis' AND is_panel ORDER BY panel_adjusted_index LIMIT 8"
    ).fetchall()
    hdr = ["Category", "Raw index", "Panel-adjusted", "Year-normalized", "Share of purchase-days in Nov–Dec"]
    fmt = lambda rows: [[c, f"{r:.2f}", f"{a:.2f}", f"{y:.2f}", _pct(h)] for c, r, a, y, h in rows]  # noqa: E731
    add(f"\nMost holiday-concentrated panel categories ({merged}):\n")
    add(_table(hdr, fmt(top)))
    add(f"\nLeast holiday-concentrated panel categories ({merged}); below 1 their share of purchases falls in the "
        "holidays:\n")
    add(_table(hdr, fmt(bottom)))
    featured = [f["category"] for f in cfg["categories"]["featured"]]
    feat = con.execute(
        f"SELECT category, label_version, raw_index, panel_adjusted_index, year_normalized_index, holiday_concentration "
        f"FROM mart.holiday_indices WHERE category IN ({', '.join(sql_literal(c) for c in featured)}) "
        "ORDER BY category, label_version DESC"
    ).fetchall()
    fg: dict[str, dict[str, tuple]] = {}
    for c, v, r, a, y, h in feat:
        fg.setdefault(c, {})[v] = (r, a, y, h)
    add("\nFeatured categories, both label versions (raw index):\n")
    add(_table(["Category", f"Raw ({merged})", f"Panel-adjusted ({merged})", f"Year-normalized ({merged})",
                f"Raw ({original})"], [
        [c, f"{x['analysis'][0]:.2f}", f"{x['analysis'][1]:.2f}", f"{x['analysis'][2]:.2f}",
         f"{x['source'][0]:.2f}" if "source" in x else "–"] for c, x in sorted(fg.items(), key=lambda kv: -kv[1]["analysis"][0])
        if "analysis" in x
    ], "lrrrr"))
    add("")

    add("## 4. Holiday cohorts: same-season retention and seasonal reactivation\n")
    coh = con.execute(
        f"SELECT category, label_version, eligible, returned_jan_feb, returned_jan_oct, returned_next_holiday, "
        f"returned_next_holiday_skipping_jan_oct FROM mart.holiday_cohorts WHERE cohort = 'pooled' "
        f"AND category IN ({', '.join(sql_literal(c) for c in featured)}) ORDER BY category, label_version DESC"
    ).fetchall()
    add(f"Each shopper's first November–December purchase-day in a category during the "
        f"{cfg['seasonality']['cohort_years'][0]}–{cfg['seasonality']['cohort_years'][-1]} seasons (pooled), and returns "
        "in the next year. Seasonal reactivation: back in the next November–December without buying in its "
        "January–October. Featured categories, both label versions.\n")
    add(_table(["Category", "Labels", "First holiday buyers", "Back in Jan–Feb", "Back in Jan–Oct",
                "Back next holiday", "Back next holiday after skipping Jan–Oct"], [
        [c, LABEL_NAMES[v], _num(n), _pct(jf / n, 2), _pct(jo / n, 2), _pct(nh / n, 2), _pct(sk / n, 2)]
        for c, v, n, jf, jo, nh, sk in coh if n >= minimum
    ], "llrrrrr"))
    types = con.execute(
        "SELECT d.category_type, SUM(h.eligible), SUM(h.returned_jan_feb), SUM(h.returned_next_holiday), "
        "SUM(h.returned_next_holiday_skipping_jan_oct) FROM mart.holiday_cohorts AS h "
        "JOIN core.dim_category AS d USING (category) JOIN core.category_panel AS p "
        "ON p.label_version = 'analysis' AND p.category = h.category AND p.is_panel "
        "WHERE h.label_version = 'analysis' AND h.cohort = 'pooled' GROUP BY 1 ORDER BY 1"
    ).fetchall()
    add(f"\nBy category type (panel categories, {merged}; frozen typology):\n")
    add(_table(["Type", "First holiday buyers", "Back in Jan–Feb", "Back next holiday",
                "Back next holiday after skipping Jan–Oct"], [
        [t, _num(n), _pct(jf / n, 1), _pct(nh / n, 1), _pct(sk / n, 1)] for t, n, jf, nh, sk in types
    ]))
    share = {t: (sk / nh if nh else None, jf / n if n else None) for t, n, jf, nh, sk in types}
    if "holiday-seasonal" in share and "replenishable" in share:
        add(f"\nOf first holiday buyers who came back the next holiday season, {_pct(share['holiday-seasonal'][0])} of "
            f"holiday-seasonal buyers had not bought in the category in between, against "
            f"{_pct(share['replenishable'][0])} of replenishable buyers, who mostly return early "
            f"({_pct(share['replenishable'][1])} back in January–February). The holiday-seasonal type is defined by the "
            "holiday index alone, so this contrast does not follow from the definition.\n")

    add("## 5. Signature chart data: return probability by days since the last purchase\n")
    sig = con.execute(
        "SELECT category_type, recency_bucket_start, relationships, return_rate FROM mart.return_probability_by_recency "
        "WHERE snapshot = 'pooled' ORDER BY category_type, recency_bucket_start"
    ).fetchall()
    buckets = sorted({b for _, b, _, _ in sig})
    tg: dict[str, dict[float, tuple]] = {}
    for t, b, n, r in sig:
        tg.setdefault(t, {})[b] = (n, r)
    step = cfg["seasonality"]["recency_bucket_days"]
    add(f"Share of relationships that return to the category within 12 months, by days since the last purchase "
        f"({step}-day bands) and category type; October 2019, 2020 and 2021 snapshots pooled ({merged}). Cells under "
        f"{minimum} relationships are blank.\n")
    add(_table(["Days since last purchase"] + list(tg), [
        [f"{int(b)}–{int(b) + step - 1}" if b < 360 else "360–364"]
        + [(_pct(tg[t][b][1]) if b in tg[t] and tg[t][b][0] >= minimum else "–") for t in tg]
        for b in buckets
    ]))
    add("\nFull data for the dashboard chart (every snapshot): `data/processed/phase7/return_probability_by_recency.csv` "
        "(local only).\n")
    add_selected_curves(con, cfg, add, minimum, merged)

    add("## 6. Automated checks\n")
    add(_table(["Check", "Result", "Detail"], [[n, "pass" if p else "**FAIL**", d] for n, p, d in checks], "lll"))
    add("")
    return "\n".join(out)
