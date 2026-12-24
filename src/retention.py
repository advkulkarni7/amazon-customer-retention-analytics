"""Phase 5: customer and category retention and purchase cycles (spec Section 10).

Stage
  retention_cycles  sql/16 (adoption table, k-day repeat rates, exact-period and
                    cumulative cohort retention, annual customer cohorts, purchase
                    cycles, reactivation, department repeat rates), then Kaplan-Meier
                    time-to-second-purchase estimates and the Phase 5 checks; in real
                    mode it writes reports/retention_cycles.md.

Kaplan-Meier: index = first observed category purchase-day from 2019-01-01;
event = the next purchase-day in the category; censoring at the end of the
window (2022-10-31), the only source of right-censoring because every
participant is observed to then. Where follow-up is complete for a horizon, the
estimate equals the counted repeat rate (checked).

Everything published is aggregate and labelled with the source (decision D-031).
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any

import numpy as np

from src.config import PROJECT_ROOT, resolve_path, source_label
from src.context import StageContext, StageError
from src.db import run_sql_file, sql_literal, sql_params

REPORT_PATH = PROJECT_ROOT / "reports" / "retention_cycles.md"
REVIEW_DIR = PROJECT_ROOT / "data" / "processed" / "phase5"
REVIEW_TABLES = (
    "category_repeat_rates", "category_cohort_retention", "customer_cohort_retention", "customer_repeat_rates",
    "purchase_cycles", "reactivation", "department_repeat_rates", "time_to_second_purchase",
    "kaplan_meier_horizons", "kaplan_meier_curve",
)
PANEL_GROUP = "all panel categories"


# --------------------------------------------------------------------------
# Kaplan-Meier
# --------------------------------------------------------------------------

def kaplan_meier(durations: np.ndarray, events: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Event times, number at risk, events and survival S(t) just after each event time.

    An observation censored at t is at risk at t (standard convention).
    """
    d = np.asarray(durations, dtype=float)
    e = np.asarray(events, dtype=bool)
    times = np.unique(d[e])
    if times.size == 0:
        return times, np.array([], dtype=int), np.array([], dtype=int), np.array([])
    at_risk = d.size - np.searchsorted(np.sort(d), times, side="left")
    event_sorted = np.sort(d[e])
    deaths = np.searchsorted(event_sorted, times, side="right") - np.searchsorted(event_sorted, times, side="left")
    survival = np.cumprod(1.0 - deaths / at_risk)
    return times, at_risk, deaths, survival


def survival_at(times: np.ndarray, survival: np.ndarray, t: float) -> float:
    """S(t): the survival just after the last event time at or before t."""
    idx = int(np.searchsorted(times, t, side="right")) - 1
    return 1.0 if idx < 0 else float(survival[idx])


def km_median(times: np.ndarray, survival: np.ndarray) -> float | None:
    """Smallest event time with S(t) <= 0.5, or None if the curve never gets there."""
    below = np.nonzero(survival <= 0.5)[0]
    return float(times[below[0]]) if below.size else None


def _adoptions(ctx: StageContext, label_version: str, group: str) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Durations, events and follow-up days for the adoptions of one group."""
    if group == PANEL_GROUP:
        where = ("EXISTS (SELECT 1 FROM core.category_panel AS p WHERE p.label_version = a.label_version "
                 "AND p.category = a.category AND p.is_panel)")
        params: list[Any] = [label_version]
    else:
        where = "a.category = ?"
        params = [label_version, group]
    rows = ctx.con.execute(
        f"""SELECT COALESCE(a.gap_days, a.follow_up_days) AS duration, a.second_date IS NOT NULL AS event,
                   a.follow_up_days
            FROM core.fact_category_adoption AS a
            WHERE a.label_version = ? AND a.is_adoption AND {where}""",
        params,
    ).fetchnumpy()
    return rows["duration"].astype(float), rows["event"].astype(bool), rows["follow_up_days"].astype(float)


def build_kaplan_meier(ctx: StageContext) -> None:
    cfg = ctx.cfg
    horizons = cfg["snapshots"]["repeat_horizons_days"]
    groups = [("analysis", PANEL_GROUP)] + [("analysis", f["category"]) for f in cfg["categories"]["featured"]]
    groups += [("source", PANEL_GROUP)]
    ctx.con.execute(
        """CREATE OR REPLACE TABLE mart.time_to_second_purchase (label_version VARCHAR, group_name VARCHAR,
           adopters BIGINT, repeat_events BIGINT, censored BIGINT, km_median_days DOUBLE)"""
    )
    ctx.con.execute(
        """CREATE OR REPLACE TABLE mart.kaplan_meier_horizons (label_version VARCHAR, group_name VARCHAR,
           horizon_days INTEGER, km_repeat_all_adoptions DOUBLE, adopters_all BIGINT,
           km_repeat_complete_follow_up DOUBLE, counted_repeat_complete_follow_up DOUBLE, adopters_complete BIGINT)"""
    )
    ctx.con.execute(
        """CREATE OR REPLACE TABLE mart.kaplan_meier_curve (label_version VARCHAR, group_name VARCHAR,
           day DOUBLE, at_risk BIGINT, repeat_events BIGINT, survival DOUBLE)"""
    )
    summary, horizon_rows, curve_rows = [], [], []
    for label_version, group in groups:
        durations, events, follow_up = _adoptions(ctx, label_version, group)
        if durations.size == 0:
            continue
        times, at_risk, deaths, survival = kaplan_meier(durations, events)
        summary.append([label_version, group, int(durations.size), int(events.sum()), int((~events).sum()),
                        km_median(times, survival)])
        curve_rows += [[label_version, group, float(t), int(n), int(k), float(s)]
                       for t, n, k, s in zip(times, at_risk, deaths, survival)]
        for horizon in horizons:
            complete = follow_up >= horizon
            if complete.any():
                t_c, _, _, s_c = kaplan_meier(durations[complete], events[complete])
                km_complete = 1.0 - survival_at(t_c, s_c, horizon)
                counted = float(np.mean(events[complete] & (durations[complete] <= horizon)))
            else:
                km_complete = counted = None
            horizon_rows.append([label_version, group, horizon, 1.0 - survival_at(times, survival, horizon),
                                 int(durations.size), km_complete, counted, int(complete.sum())])
    ctx.con.executemany("INSERT INTO mart.time_to_second_purchase VALUES (?, ?, ?, ?, ?, ?)", summary)
    ctx.con.executemany("INSERT INTO mart.kaplan_meier_horizons VALUES (?, ?, ?, ?, ?, ?, ?, ?)", horizon_rows)
    ctx.con.executemany("INSERT INTO mart.kaplan_meier_curve VALUES (?, ?, ?, ?, ?, ?)", curve_rows)


# --------------------------------------------------------------------------
# Stage
# --------------------------------------------------------------------------

def _months_between(start: date, end: date) -> int:
    return (end.year - start.year) * 12 + end.month - start.month


def retention_cycles(ctx: StageContext) -> None:
    if "dim_category" not in {r[0] for r in ctx.con.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_schema = 'core'"
    ).fetchall()}:
        raise StageError("core.dim_category does not exist; run category_framework first")
    cfg = ctx.cfg
    end = cfg["analysis"]["end_date"]
    last_month = end.replace(day=1)
    run_sql_file(ctx.con, resolve_path(cfg, "sql_dir") / "16_retention.sql", {
        **sql_params(cfg),
        "last_month": last_month.isoformat(),
        "adoption_start": cfg["retention"]["adoption_start"].isoformat(),
        "complete_follow_up_end": cfg["retention"]["complete_follow_up_end"].isoformat(),
        "horizons": ", ".join(f"({int(h)})" for h in cfg["snapshots"]["repeat_horizons_days"]),
        "max_month_offset": str(_months_between(cfg["retention"]["adoption_start"], last_month)),
        "max_customer_offset": str(_months_between(cfg["analysis"]["start_date"], last_month)),
        "reactivation_min_gap_days": str(int(cfg["retention"]["reactivation_min_gap_days"])),
    })
    build_kaplan_meier(ctx)

    panel = ctx.con.execute(
        "SELECT label_version, MAX(adopters), MAX(repeat_rate) FILTER (WHERE horizon_days = 90), "
        "MAX(repeat_rate) FILTER (WHERE horizon_days = 365) FROM mart.category_repeat_rates "
        "WHERE scope = 'panel' GROUP BY 1 ORDER BY 1 DESC"
    ).fetchall()
    for version, adopters, r90, r365 in panel:
        ctx.log(f"  panel adoptions 2019-01 to 2021-10 ({version} labels): {adopters:,}; "
                f"repeat within 90 days {100 * r90:.2f}%, within 365 days {100 * r365:.2f}%")

    checks = retention_checks(ctx)
    ctx.con.execute("DELETE FROM meta.analysis_checks WHERE run_id = ? AND phase = 5", [ctx.run_id])
    ctx.con.executemany("INSERT INTO meta.analysis_checks VALUES (?, 5, ?, ?, ?)",
                        [[ctx.run_id, n, bool(p), d] for n, p, d in checks])
    for name, passed, detail in checks:
        ctx.log(f"  [{'pass' if passed else 'FAIL'}] {name}: {detail}")
    failed = [n for n, p, _ in checks if not p]
    if failed:
        raise StageError(f"Phase 5 checks failed: {', '.join(failed)}")

    if ctx.is_real:
        REPORT_PATH.write_text(render_report(ctx, checks), encoding="utf-8")
        REVIEW_DIR.mkdir(parents=True, exist_ok=True)
        source, status = cfg["sources"]["analysis_source"], cfg["sources"]["analysis_source_status"]
        for table in REVIEW_TABLES:
            ctx.con.execute(
                f"COPY (SELECT {sql_literal(source)} AS analysis_source, {sql_literal(status)} AS source_status, * "
                f"FROM mart.{table}) TO '{(REVIEW_DIR / f'{table}.csv').as_posix()}' (HEADER)"
            )
        ctx.log("  wrote reports/retention_cycles.md and data/processed/phase5/")


def retention_checks(ctx: StageContext) -> list[tuple[str, bool, str]]:
    con = ctx.con
    checks: list[tuple[str, bool, str]] = []

    zero_as_unobservable = con.execute(
        """SELECT
             (SELECT COUNT(*) FROM mart.category_repeat_rates
               WHERE (adopters_observable = 0 AND repeat_rate IS NOT NULL) OR (adopters_observable > 0 AND repeat_rate IS NULL))
           + (SELECT COUNT(*) FROM mart.customer_repeat_rates
               WHERE (observable = 0 AND repeat_rate IS NOT NULL) OR (observable > 0 AND repeat_rate IS NULL))
           + (SELECT COUNT(*) FROM mart.category_cohort_retention
               WHERE (observable_members = 0 AND (retention_rate IS NOT NULL OR cumulative_repeat_rate IS NOT NULL
                                                  OR active_members IS NOT NULL))
                  OR (observable_members > 0 AND retention_rate IS NULL))
           + (SELECT COUNT(*) FROM mart.customer_cohort_retention
               WHERE (observable_members = 0 AND (retention_rate IS NOT NULL OR active_members IS NOT NULL))
                  OR (observable_members > 0 AND retention_rate IS NULL))"""
    ).fetchone()[0]
    unobservable = con.execute(
        "SELECT (SELECT COUNT(*) FROM mart.category_repeat_rates WHERE repeat_rate IS NULL) "
        "+ (SELECT COUNT(*) FROM mart.category_cohort_retention WHERE retention_rate IS NULL)"
    ).fetchone()[0]
    checks.append(("no unobservable cell is shown as zero", zero_as_unobservable == 0,
                   f"{zero_as_unobservable} violations; {unobservable:,} unobservable cells left blank"))

    worst, compared = con.execute(
        "SELECT COALESCE(MAX(ABS(km_repeat_complete_follow_up - counted_repeat_complete_follow_up)), 0), COUNT(*) "
        "FROM mart.kaplan_meier_horizons WHERE counted_repeat_complete_follow_up IS NOT NULL"
    ).fetchone()
    checks.append(("Kaplan-Meier equals the counted rate where follow-up is complete", worst < 1e-12,
                   f"largest difference {worst:.1e} over {compared} group-horizon pairs"))

    duplicates = con.execute(
        "SELECT COUNT(*) - COUNT(DISTINCT (label_version, category, customer_id)) FROM core.fact_category_adoption"
    ).fetchone()[0]
    checks.append(("unique key: adoption per customer, category and label version", duplicates == 0,
                   f"{duplicates} duplicates"))

    non_monotonic = con.execute(
        """SELECT COUNT(*) FROM (
               SELECT label_version, scope, group_name, cohort, LIST(repeat_rate ORDER BY horizon_days) AS r
               FROM mart.category_repeat_rates WHERE cohort = 'adopted 2019-01 to 2021-10' GROUP BY 1, 2, 3, 4)
           WHERE list_sort(r) <> r OR r[1] < 0 OR r[-1] > 1"""
    ).fetchone()[0]
    checks.append(("repeat rates rise with the horizon (complete follow-up cohorts)", non_monotonic == 0,
                   f"{non_monotonic} groups out of order"))

    shares = con.execute(
        "SELECT COUNT(*) FROM (SELECT level, year, SUM(share_of_purchase_days) AS s FROM mart.reactivation "
        "GROUP BY 1, 2) WHERE ABS(s - 1) > 1e-9"
    ).fetchone()[0]
    checks.append(("reactivation classes cover every purchase-day", shares == 0, f"{shares} level-years off"))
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


def render_report(ctx: StageContext, checks: list[tuple[str, bool, str]]) -> str:
    con, cfg = ctx.con, ctx.cfg
    minimum = cfg["publication"]["min_accounts_per_group"]
    horizons = cfg["snapshots"]["repeat_horizons_days"]
    out: list[str] = []
    add = out.append
    add("# Retention and purchase cycles (Phase 5)\n")
    add(f"> **{source_label(cfg)}**\n>\n> Run `{ctx.run_id}`, generated {datetime.now(timezone.utc):%Y-%m-%d} by "
        "`python run_pipeline.py` (stage `retention_cycles`). Aggregates only; cells for groups of fewer than "
        f"{minimum} accounts are suppressed (–).\n")
    add("## 1. Definitions\n")
    add(f"- **Index (category adoption):** a customer's first observed purchase-day in a category, counted from "
        f"{cfg['retention']['adoption_start']} (2018 is look-back only, because nothing before 2018 is visible). A "
        "first observed purchase is not an acquisition.")
    add("- **Event:** the next purchase-day in the same category. **Repeat within k days:** it falls at most k days "
        "after the index (exact days; February 29 is an ordinary day).")
    add(f"- **Censoring:** every participant is observed to {cfg['analysis']['end_date']}, so the only right-censoring is "
        "the end of the window. A horizon that runs past it is not observable and is left blank, never zero.")
    add("- **Selection bias:** every participant still held an active account in 2022–2023 (decision D-004), so "
        "customer-level return rates are inflated by design; category-level results carry the main findings.")
    add("- **Labels (D-046):** every table says which category labels it uses: **merged gift-card labels** (every "
        "gift-card candidate under one category, D-035; the main figures) or **original labels** (as delivered; the "
        "cross-check basis). Customer-level and account-level figures do not use category labels.\n")

    add("## 2. Repeat rates for category-adoption cohorts (panel categories)\n")
    panel = con.execute(
        "SELECT label_version, horizon_days, adopters, repeat_rate FROM mart.category_repeat_rates "
        "WHERE scope = 'panel' ORDER BY label_version DESC, horizon_days"
    ).fetchall()
    by_version: dict[str, dict[int, Any]] = {}
    counts = {}
    for v, h, n, r in panel:
        by_version.setdefault(v, {})[h] = r
        counts[v] = n
    names = {"source": "Original labels (cross-check basis)", "analysis": "Merged gift-card labels"}
    add("Adoptions from January 2019 to October 2021, all followed for at least 365 days:\n")
    add(_table(["Labels", "Adoptions"] + [f"Within {h} days" for h in horizons], [
        [names[v], _num(counts[v])] + [_pct(by_version[v].get(h), 2) for h in horizons] for v in by_version
    ]))
    years = con.execute(
        "SELECT cohort, horizon_days, adopters, adopters_observable, repeat_rate FROM mart.category_repeat_rates "
        "WHERE scope = 'panel by adoption year' AND label_version = 'analysis' ORDER BY cohort, horizon_days"
    ).fetchall()
    grid: dict[str, dict[int, Any]] = {}
    sizes = {}
    for c, h, n, obs, r in years:
        grid.setdefault(c, {})[h] = (obs, r)
        sizes[c] = n
    add("\nBy adoption year (merged gift-card labels). A blank cell means the horizon runs past the end of the window for "
        "every member (or for all but too few to show), not a zero:\n")
    add(_table(["Adoption year", "Adoptions"] + [f"Within {h} days" for h in horizons], [
        [c, _num(sizes[c])] + [_pct(r, 1) if r is not None and obs >= minimum else "blank" for obs, r in
                                (grid[c][h] for h in horizons)] for c in grid
    ]))
    types = con.execute(
        "SELECT group_name, MAX(adopters), LIST(repeat_rate ORDER BY horizon_days) FROM mart.category_repeat_rates "
        "WHERE scope = 'category type' GROUP BY 1 ORDER BY 1"
    ).fetchall()
    add("\nBy category type (frozen typology; panel categories, adoptions 2019-01 to 2021-10; merged gift-card labels). **Read with care:** "
        "replenishable and infrequent were defined partly by repeat behaviour (repeat share and gap up to 2021-10-31), "
        "so most of the gap between them is by construction. The holiday-seasonal rule uses only the holiday index, "
        "so the comparison of holiday-seasonal with the other types is the one that does not depend on the definition.\n")
    add(_table(["Type", "Adoptions"] + [f"Within {h} days" for h in horizons],
               [[t, _num(n)] + [_pct(x, 1) for x in r] for t, n, r in types]))
    add("")

    add("## 3. Featured categories (merged gift-card labels; original labels give the same figures for these categories)\n")
    featured = cfg["categories"]["featured"]
    rows = []
    for f in featured:
        rates = dict(con.execute(
            "SELECT horizon_days, repeat_rate FROM mart.category_repeat_rates WHERE scope = 'category' "
            "AND label_version = 'analysis' AND group_name = ? ", [f["category"]]).fetchall())
        n = con.execute("SELECT MAX(adopters) FROM mart.category_repeat_rates WHERE scope = 'category' "
                        "AND label_version = 'analysis' AND group_name = ?", [f["category"]]).fetchone()[0]
        km = con.execute("SELECT km_median_days FROM mart.time_to_second_purchase WHERE label_version = 'analysis' "
                         "AND group_name = ?", [f["category"]]).fetchone()
        cyc = con.execute("SELECT interval_median, customer_weighted_median FROM mart.purchase_cycles "
                          "WHERE scope = 'category' AND label_version = 'analysis' AND category = ?",
                          [f["category"]]).fetchone()
        ctype = con.execute("SELECT category_type FROM core.dim_category WHERE category = ?", [f["category"]]).fetchone()
        if n is None or n < minimum:
            continue
        rows.append([f["category"], ctype[0] if ctype else "–", _num(n), _pct(rates.get(90), 1), _pct(rates.get(365), 1),
                     "not reached" if km is None or km[0] is None else _num(km[0]),
                     _num(cyc[0]) if cyc else "–", _num(cyc[1], 1) if cyc else "–"])
    add("Repeat rates for adoptions from January 2019 to October 2021; Kaplan–Meier median time to the second "
        "purchase-day over all adoptions from 2019 (censored at the end of the window); median gaps over the whole "
        "window, interval-weighted (every gap once) and customer-weighted (each repeat shopper's median gap once).\n")
    add(_table(["Category", "Type", "Adoptions", "Within 90 days", "Within 365 days", "KM median (days)",
                "Median gap, all gaps", "Median gap, per shopper"], rows, "llrrrrrr"))
    add("")
    pet = con.execute(
        "SELECT c.interval_median, c.customer_weighted_median, k.km_median_days FROM mart.purchase_cycles AS c "
        "JOIN mart.time_to_second_purchase AS k ON k.label_version = c.label_version AND k.group_name = c.category "
        "WHERE c.scope = 'category' AND c.label_version = 'analysis' AND c.category = 'PET_FOOD'"
    ).fetchone()
    if pet and pet[2] is not None:
        add(f"**Why the typical gap misleads.** Pet food's median gap between purchase-days is {pet[0]:.0f} days, yet "
            f"half of new pet food buyers take more than {pet[2]:.0f} days to buy pet food again (Kaplan–Meier median). "
            "Both are correct: the pooled gap is dominated by heavy, regular buyers, who contribute many short gaps, "
            f"while a typical shopper's own median gap is {pet[1]:.0f} days and many new buyers never return within a "
            "year. A rule that treats a relationship as overdue once it passes the category's pooled gap therefore "
            "flags new and occasional buyers far too early; Phase 6 tests this (category-interval rule, "
            "reports/snapshots_inactivity.md).\n")

    add("## 4. Kaplan–Meier check against counted rates (merged gift-card labels)\n")
    km = con.execute(
        "SELECT group_name, horizon_days, km_repeat_complete_follow_up, counted_repeat_complete_follow_up, "
        "km_repeat_all_adoptions, adopters_complete, adopters_all FROM mart.kaplan_meier_horizons "
        "WHERE label_version = 'analysis' AND group_name = ? ORDER BY horizon_days", [PANEL_GROUP]
    ).fetchall()
    add("All panel adoptions from 2019. On the adoptions with complete follow-up for a horizon, the Kaplan–Meier "
        "estimate equals the counted rate (exit check). Over all adoptions, Kaplan–Meier also uses the partly "
        "followed ones, so it can differ from the counted rate, which uses only the complete ones.\n")
    add(_table(["Horizon (days)", "Adoptions with complete follow-up", "Counted rate", "Kaplan–Meier, same adoptions",
                "All adoptions", "Kaplan–Meier, all adoptions"], [
        [h, _num(nc), _pct(cr, 3), _pct(kc, 3), _num(na), _pct(ka, 3)] for _, h, kc, cr, ka, nc, na in km
    ]))
    add("")

    add("## 5. Exact-period monthly retention and cumulative repeat purchasing (merged gift-card labels)\n")
    offsets = [1, 3, 6, 12, 24, 36]
    ret = con.execute(
        "SELECT cohort_year, cohort_size, month_offset, observable_members, retention_rate, cumulative_repeat_rate "
        "FROM mart.category_cohort_retention WHERE group_name = ? ORDER BY cohort_year, month_offset", [PANEL_GROUP]
    ).fetchall()
    cells: dict[int, dict[int, tuple]] = {}
    csize = {}
    for y, n, m, obs, r, c in ret:
        cells.setdefault(y, {})[m] = (obs, r, c)
        csize[y] = n
    show = lambda cell, i: (_pct(cell[i], 1) if cell and cell[0] and cell[0] >= minimum and cell[i] is not None  # noqa: E731
                            else "blank")
    add("Panel category adoptions by adoption year. Retention in month m: the share of members who bought in the "
        "category in the calendar month m months after adopting, among members observable in that month. Blank: "
        "not observable.\n")
    add("**Exact-period retention**\n")
    add(_table(["Adoption year", "Adoptions"] + [f"Month {m}" for m in offsets],
               [[y, _num(csize[y])] + [show(cells[y].get(m), 1) for m in offsets] for y in cells]))
    add("\n**Cumulative repeat purchasing** (bought again in the category by the end of month m)\n")
    add(_table(["Adoption year", "Adoptions"] + [f"Month {m}" for m in offsets],
               [[y, _num(csize[y])] + [show(cells[y].get(m), 2) for m in offsets] for y in cells]))
    add("\nFull grids (every month, every category type): `data/processed/phase5/category_cohort_retention.csv` "
        "(local only).\n")

    add("## 6. Annual first-observed customer cohorts (supplementary; category labels not used)\n")
    cust = con.execute(
        "SELECT cohort_year, is_left_censored, horizon_days, cohort_size, observable, repeat_rate "
        "FROM mart.customer_repeat_rates ORDER BY cohort_year, horizon_days"
    ).fetchall()
    cgrid: dict[int, dict[int, tuple]] = {}
    cinfo = {}
    for y, lc, h, n, obs, r in cust:
        cgrid.setdefault(y, {})[h] = (obs, r)
        cinfo[y] = (n, lc)
    add("Customers by the year of their first observed purchase; repeat = any next purchase-day. The 2018 cohort is "
        "left-censored (its members may have bought before 2018). Cohorts under the publication minimum are suppressed.\n")
    add(_table(["First observed", "Customers"] + [f"Within {h} days" for h in horizons], [
        [f"{y}{' (left-censored)' if lc else ''}", _num(n) if n >= minimum else f"< {minimum}"]
        + [("–" if n < minimum else (_pct(r, 1) if r is not None and obs >= minimum else "blank"))
           for obs, r in (cgrid[y][h] for h in horizons)]
        for y, (n, lc) in cinfo.items()
    ]))
    add("")

    add("## 7. Purchase cycles (merged gift-card labels; \"all purchases\" does not use category labels)\n")
    cycles = con.execute(
        "SELECT category, repeat_customers, gaps, interval_median, interval_p25, interval_p75, customer_weighted_median, "
        "interval_mean, customer_weighted_mean FROM mart.purchase_cycles WHERE scope IN ('account', 'category type (panel)') "
        "ORDER BY scope, category"
    ).fetchall()
    add("Days between consecutive purchase-days over the whole window. Interval-weighted statistics count every gap "
        "once (frequent buyers weigh more); customer-weighted statistics count each repeat shopper once (for the "
        "category-type rows, each shopper–category relationship once).\n")
    add(_table(["Group", "Repeat shoppers", "Gaps", "Median (all gaps)", "25th–75th percentile", "Median (per shopper)",
                "Mean (all gaps)", "Mean (per shopper)"], [
        [c.replace("type: ", "panel, "), _num(n), _num(g), _num(m), f"{_num(p25)}–{_num(p75)}", _num(cm, 1), _num(mean, 1),
         _num(cmean, 1)] for c, n, g, m, p25, p75, cm, mean, cmean in cycles
    ], "lrrrrrrr"))
    add("")

    add("## 8. Reactivation (relationships: merged gift-card labels; accounts: category labels not used)\n")
    react = con.execute(
        "SELECT level, year, is_left_censored, purchase_kind, share_of_purchase_days FROM mart.reactivation ORDER BY 1, 2, 4"
    ).fetchall()
    rgrid: dict[tuple, dict[str, float]] = {}
    for lvl, y, lc, kind, share in react:
        rgrid.setdefault((lvl, y, lc), {})[kind] = share
    add(f"Purchase-days by the gap since the previous one: reactivation = at least "
        f"{cfg['retention']['reactivation_min_gap_days']} days without a purchase (at the account level, or in the same "
        "category for relationships). 2018 has no look-back, so its \"first observed\" share is inflated, and the share "
        "keeps falling in later years partly because the look-back grows longer: a purchase after a gap reaching back "
        "before 2018 is counted as first observed.\n")
    add(_table(["Level", "Year", "First observed", "Repeat", "Reactivation"], [
        [lvl, f"{y}{' (no look-back)' if lc else ''}", _pct(g.get('first observed')), _pct(g.get('repeat')),
         _pct(g.get('reactivation'))] for (lvl, y, lc), g in rgrid.items()
    ], "llrrr"))
    add("")

    add("## 9. Department retention (merged gift-card labels)\n")
    deps = con.execute(
        f"""SELECT d.department, MAX(d.adopters), LIST(d.repeat_rate ORDER BY d.horizon_days), b.categories,
                   b.categories_with_enough_adoptions, b.mean_category_repeat_90, b.mean_category_repeat_365
            FROM mart.department_repeat_rates AS d JOIN mart.department_category_repeat AS b USING (department)
            GROUP BY d.department, b.categories, b.categories_with_enough_adoptions, b.mean_category_repeat_90,
                     b.mean_category_repeat_365
            HAVING MAX(d.adopters) >= {minimum}
            ORDER BY LIST(d.repeat_rate ORDER BY d.horizon_days)[-1] DESC"""
    ).fetchall()
    import numpy as _np
    dept_365 = _np.array([r[2][-1] for r in deps], dtype=float)
    breadth = _np.array([r[3] for r in deps], dtype=float)
    cat_365 = _np.array([r[6] if r[6] is not None else _np.nan for r in deps], dtype=float)
    rank = lambda x: _np.argsort(_np.argsort(x)).astype(float)  # noqa: E731
    rho_breadth = float(_np.corrcoef(rank(dept_365), rank(breadth))[0, 1])
    ok = ~_np.isnan(cat_365)
    rho_category = float(_np.corrcoef(rank(dept_365[ok]), rank(cat_365[ok]))[0, 1])
    ratio = float(_np.nanmedian(dept_365[ok] / cat_365[ok]))
    verdict = ("so the department ranking mostly reflects breadth" if rho_breadth > rho_category
               else "although here the ranking follows the category-level rates more closely than breadth")
    add("First observed purchase-day in a department (any of its categories) from January 2019 to October 2021, and "
        "the next one in the same department. **A department repeats more easily the more categories it holds**, "
        f"because a purchase in any of them counts as a return, {verdict}: across departments, the rank correlation "
        f"between the 365-day department rate and the number of categories is {rho_breadth:.2f}, against "
        f"{rho_category:.2f} with the average category-level rate, and a department's rate is typically "
        f"{ratio:.1f} times its average category rate. The average category-level rate covers categories with at "
        f"least {minimum} adoptions in the same period.\n")
    add(_table(["Department", "Categories", "Adoptions"] + [f"Within {h} days" for h in horizons]
               + ["Average category rate, 90 days", "Average category rate, 365 days"],
               [[d, _num(nc), _num(n)] + [_pct(x, 1) for x in r] + [_pct(c90, 1), _pct(c365, 1)]
                for d, n, r, nc, _, c90, c365 in deps]))
    add("")

    add("## 10. Automated checks\n")
    add(_table(["Check", "Result", "Detail"], [[n, "pass" if p else "**FAIL**", d] for n, p, d in checks], "lll"))
    add("")
    return "\n".join(out)
