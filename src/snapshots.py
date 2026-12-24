"""Phase 6: historical snapshots and inactivity (spec Sections 11-14).

Stage
  snapshots_inactivity  sql/17 (snapshot windows; history tables in schema snap,
                        outcome tables in schema outcome) and sql/18 (thresholds,
                        activity elsewhere, overdue rules 1-7, extended history,
                        missing-category sensitivity, same-product returns), then
                        the Phase 6 checks; in real mode it writes
                        reports/snapshots_inactivity.md.

Leakage control: snap tables read only purchases on or before the snapshot date,
outcome tables only purchases after it, and the checks verify both on the data.
Leap years: outcomes use 12 calendar months (366 days when they contain February
29, decision D-021); an exact 365-day flag is kept alongside (D-044).
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any

from src.calendar_windows import exact_day_horizon, following_window, trailing_window
from src.config import PROJECT_ROOT, resolve_path, source_label
from src.context import StageContext, StageError
from src.db import run_sql_file, sql_list, sql_literal, sql_params

REPORT_PATH = PROJECT_ROOT / "reports" / "snapshots_inactivity.md"
REVIEW_DIR = PROJECT_ROOT / "data" / "processed" / "phase6"
REVIEW_TABLES = (
    "inactivity_thresholds", "active_elsewhere", "overdue_rules", "overdue_rules_matched_volume",
    "calibrated_thresholds", "extended_history", "extended_history_features", "missingness_sensitivity",
    "same_product_returns", "category_interval_robustness",
)


def snapshot_windows(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    """Window bounds for every snapshot (primary and September)."""
    snaps, data_start = cfg["snapshots"], cfg["analysis"]["data_start"]
    rows = []
    for kind, dates in (("primary", snaps["primary"]), ("september", snaps["september_sensitivity"])):
        for snapshot in dates:
            history_start, _ = trailing_window(snapshot, snaps["feature_window_months"])
            extended_start, _ = trailing_window(snapshot, snaps["extended_window_months"])
            extended = extended_start if extended_start >= data_start else None
            _, outcome_end = following_window(snapshot, snaps["outcome_window_months"])
            _, outcome_365_end = exact_day_horizon(snapshot, 365)
            rows.append({
                "snapshot_date": snapshot, "kind": kind, "history_start": history_start,
                "extended_start": extended, "rhythm_start": extended or history_start,
                "outcome_end": outcome_end, "outcome_365_end": outcome_365_end,
                "is_scoring_only": snapshot in snaps["scoring_only"],
            })
    return rows


def _windows_sql(rows: list[dict[str, Any]]) -> str:
    def d(x: date | None) -> str:
        return "CAST(NULL AS DATE)" if x is None else f"DATE '{x}'"
    return ", ".join(
        f"({d(r['snapshot_date'])}, {sql_literal(r['kind'])}, {d(r['history_start'])}, {d(r['extended_start'])}, "
        f"{d(r['rhythm_start'])}, {d(r['outcome_end'])}, {d(r['outcome_365_end'])}, {str(r['is_scoring_only']).upper()})"
        for r in rows
    )


def snapshots_inactivity(ctx: StageContext) -> None:
    if "fact_customer_day" not in {r[0] for r in ctx.con.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_schema = 'core'"
    ).fetchall()}:
        raise StageError("core tables do not exist; run core_model first")
    cfg, sql_dir = ctx.cfg, resolve_path(ctx.cfg, "sql_dir")
    elig, inact = cfg["eligibility"], cfg["inactivity"]
    params = {
        **sql_params(cfg),
        "windows": _windows_sql(snapshot_windows(cfg)),
        "min_shoppers": str(int(elig["snapshot_category_min_shoppers"])),
        "rhythm_min_purchase_days": str(int(elig["personal_rhythm_min_purchase_days"])),
        "rhythm_sensitivity_min_purchase_days": str(int(elig["personal_rhythm_sensitivity_min_purchase_days"])),
        "min_repeat_shoppers": str(int(elig["category_rhythm_min_repeat_shoppers"])),
        "reactivation_min_gap_days": str(int(cfg["retention"]["reactivation_min_gap_days"])),
        "holiday_months": sql_list(inact["holiday_return_months"]),
        "thresholds": ", ".join(f"({int(t)})" for t in cfg["snapshots"]["inactivity_thresholds_days"]),
        "primary_threshold": str(int(inact["primary_threshold_days"])),
        "active_elsewhere_days": str(int(inact["active_elsewhere_days"])),
        "calibration_snapshots": "(" + ", ".join(f"DATE '{d}'" for d in inact["calibration_snapshots"]) + ")",
        "calibration_min_per_class": str(int(inact["calibration_min_per_class"])),
    }
    run_sql_file(ctx.con, sql_dir / "17_snapshots.sql", params)
    run_sql_file(ctx.con, sql_dir / "18_inactivity.sql", params)
    run_sql_file(ctx.con, sql_dir / "19_interval_robustness.sql", {
        **params, "evaluation_snapshot": cfg["modeling"]["evaluation_snapshot"].isoformat()})

    for snapshot, version, rel, accounts, inactive, returned in ctx.con.execute(
        "SELECT snapshot_date, label_version, eligible_relationships, eligible_accounts, inactive_relationships, "
        "inactive_returned FROM mart.active_elsewhere WHERE label_version = 'source' ORDER BY snapshot_date"
    ).fetchall():
        ctx.log(f"  {snapshot} (original labels): {rel:,} relationships, {accounts:,} accounts, {inactive:,} inactive "
                f"90+ days, {'scoring only' if returned is None else f'{returned:,} returned'}")

    checks = snapshot_checks(ctx)
    ctx.con.execute("DELETE FROM meta.analysis_checks WHERE run_id = ? AND phase = 6", [ctx.run_id])
    ctx.con.executemany("INSERT INTO meta.analysis_checks VALUES (?, 6, ?, ?, ?)",
                        [[ctx.run_id, n, bool(p), d] for n, p, d in checks])
    for name, passed, detail in checks:
        ctx.log(f"  [{'pass' if passed else 'FAIL'}] {name}: {detail}")
    failed = [n for n, p, _ in checks if not p]
    if failed:
        raise StageError(f"Phase 6 checks failed: {', '.join(failed)}")

    if ctx.is_real:
        REPORT_PATH.write_text(render_report(ctx, checks), encoding="utf-8")
        REVIEW_DIR.mkdir(parents=True, exist_ok=True)
        source, status = cfg["sources"]["analysis_source"], cfg["sources"]["analysis_source_status"]
        for table in REVIEW_TABLES:
            ctx.con.execute(
                f"COPY (SELECT {sql_literal(source)} AS analysis_source, {sql_literal(status)} AS source_status, * "
                f"FROM mart.{table}) TO '{(REVIEW_DIR / f'{table}.csv').as_posix()}' (HEADER)"
            )
        ctx.log("  wrote reports/snapshots_inactivity.md and data/processed/phase6/")


def snapshot_checks(ctx: StageContext) -> list[tuple[str, bool, str]]:
    con = ctx.con
    checks: list[tuple[str, bool, str]] = []
    future_in_history = con.execute(
        "SELECT (SELECT COUNT(*) FROM snap.category_snapshot WHERE last_purchase_date > snapshot_date) "
        "+ (SELECT COUNT(*) FROM snap.customer_snapshot WHERE last_purchase_date > snapshot_date)"
    ).fetchone()[0]
    checks.append(("history tables use no purchase after the snapshot", future_in_history == 0,
                   f"{future_in_history} rows"))
    bad_outcomes = con.execute(
        """SELECT (SELECT COUNT(*) FROM outcome.category_outcome AS o JOIN snap.snapshot_windows AS w USING (snapshot_date)
                   WHERE o.first_return_date <= o.snapshot_date OR o.first_return_date > w.outcome_end)
                + (SELECT COUNT(*) FROM outcome.customer_outcome AS o JOIN snap.snapshot_windows AS w USING (snapshot_date)
                   WHERE o.first_return_date <= o.snapshot_date OR o.first_return_date > w.outcome_end)"""
    ).fetchone()[0]
    checks.append(("outcome tables use only purchases inside the outcome window", bad_outcomes == 0,
                   f"{bad_outcomes} rows"))
    scoring = con.execute(
        "SELECT COUNT(*) FROM outcome.category_outcome WHERE snapshot_date IN "
        "(SELECT snapshot_date FROM snap.snapshot_windows WHERE is_scoring_only)"
    ).fetchone()[0]
    checks.append(("scoring-only snapshots have no outcomes", scoring == 0, f"{scoring} outcome rows"))
    missing = con.execute(
        """SELECT COUNT(*) FROM snap.category_snapshot AS s JOIN snap.snapshot_windows AS w USING (snapshot_date)
           LEFT JOIN outcome.category_outcome AS o USING (snapshot_date, label_version, customer_id, category)
           WHERE NOT w.is_scoring_only AND o.snapshot_date IS NULL"""
    ).fetchone()[0]
    checks.append(("every evaluated relationship has an outcome", missing == 0, f"{missing} missing"))
    differ = con.execute(
        """SELECT COUNT(*) FROM (
               (SELECT snapshot_date, category, shoppers FROM snap.eligible_categories WHERE label_version = 'analysis'
                EXCEPT SELECT snapshot_date, category, shoppers FROM core.category_eligibility)
               UNION ALL
               (SELECT snapshot_date, category, shoppers FROM core.category_eligibility
                EXCEPT SELECT snapshot_date, category, shoppers FROM snap.eligible_categories WHERE label_version = 'analysis'))"""
    ).fetchone()[0]
    checks.append(("snapshot category eligibility matches the Phase 3 function", differ == 0, f"{differ} differences"))
    leap = con.execute(
        """SELECT COUNT(*) FILTER (WHERE returned_365d AND NOT returned_12m),
                  MAX(DATE_DIFF('day', snapshot_date, outcome_end)) FILTER (WHERE snapshot_date = DATE '2019-10-31')
           FROM outcome.category_outcome JOIN snap.snapshot_windows USING (snapshot_date)"""
    ).fetchone()
    checks.append(("leap years: 365-day returns are a subset of 12-month returns",
                   leap[0] == 0, f"{leap[0]} violations; October 2019 outcome window {leap[1]} days"))
    order = con.execute(
        """SELECT COUNT(*) FROM (SELECT level, label_version, snapshot_date, LIST(flagged ORDER BY threshold_days) AS f
                                 FROM mart.inactivity_thresholds GROUP BY 1, 2, 3)
           WHERE list_reverse(list_sort(f)) <> f"""
    ).fetchone()[0]
    checks.append(("flagged counts fall as the threshold rises", order == 0, f"{order} out of order"))
    consistent = con.execute(
        """SELECT COUNT(*) FROM mart.overdue_rules_matched_volume AS m
           JOIN mart.overdue_rules AS r USING (snapshot_date, label_version)
           WHERE m.rule_order = 1 AND r.rule_order = 1 AND ABS(m.expected_nonreturned - r.flagged_nonreturned) > 1e-9"""
    ).fetchone()[0]
    checks.append(("90-day ranking at its own volume equals the 90-day rule", consistent == 0, f"{consistent} mismatches"))
    uncovered = con.execute(
        "SELECT COUNT(*) FROM (SELECT DISTINCT label_version, category FROM snap.eligible_categories) AS e "
        "LEFT JOIN mart.calibrated_thresholds AS t USING (label_version, category) WHERE t.threshold_days IS NULL"
    ).fetchone()[0]
    checks.append(("every eligible category has a calibrated threshold (rule 7)", uncovered == 0, f"{uncovered} without"))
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


LABEL_NAMES = {"analysis": "merged gift-card labels", "source": "original labels"}


def render_report(ctx: StageContext, checks: list[tuple[str, bool, str]]) -> str:
    con, cfg = ctx.con, ctx.cfg
    T = cfg["inactivity"]["primary_threshold_days"]
    evaluation = cfg["modeling"]["evaluation_snapshot"]
    merged, original = LABEL_NAMES["analysis"], LABEL_NAMES["source"]
    out: list[str] = []
    add = out.append
    add("# Historical snapshots and inactivity (Phase 6)\n")
    add(f"> **{source_label(cfg)}**\n>\n> Run `{ctx.run_id}`, generated {datetime.now(timezone.utc):%Y-%m-%d} by "
        "`python run_pipeline.py` (stage `snapshots_inactivity`). Aggregates only. The 2021 results are a retrospective "
        "benchmark, not a blind holdout (decision D-019).\n")

    add("## 1. Definitions\n")
    add("- **Snapshots:** October 31 of 2019–2022 (2022 is scoring-only: no outcomes yet) and September 30 of 2019–2021 "
        "(sensitivity). History tables read only purchases on or before the snapshot; outcome tables only purchases "
        "after it.")
    add("- **Eligibility:** an account with a purchase in the 12 calendar months ending on the snapshot; a "
        "relationship (account × category) with a purchase in the category in that window, in a category with at "
        f"least {cfg['eligibility']['snapshot_category_min_shoppers']} shoppers in the window.")
    add(f"- **Inactive at T:** days since the last purchase ≥ T. **Active elsewhere:** any purchase, uncategorized "
        f"included, in the last {cfg['inactivity']['active_elsewhere_days']} days.")
    add("- **Return / non-return:** a purchase (in the category, or anywhere for accounts) in the 12 calendar months "
        "after the snapshot. For October 2019 that window contains February 29, 2020, so it has 366 days; an exact "
        "365-day version is kept for comparison (decision D-044).")
    add(f"- **Labels (decision D-046):** every table says which category labels it uses. **{merged.capitalize()}** "
        "count every gift-card candidate under one gift-card category (D-035) and give the main figures; "
        f"**{original}** are the labels as delivered and are the basis of the reference figures. Account-level "
        "figures do not use category labels.\n")

    add("## 2. Snapshot overview\n")
    ov = con.execute(
        "SELECT snapshot_date, label_version, eligible_relationships, eligible_accounts, inactive_relationships, "
        "accounts_with_inactive_category, accounts_inactive_category_active_elsewhere, accounts_active_recently, "
        "inactive_active_elsewhere, inactive_returned, inactive_holiday_returns FROM mart.active_elsewhere "
        "ORDER BY label_version, snapshot_date"
    ).fetchall()
    add(f"Relationship level, inactive = {T}+ days; both label versions.\n")
    add(_table(["Snapshot", "Labels", "Eligible relationships", "Eligible accounts", "Inactive relationships",
                "Accounts with an inactive category", "… active elsewhere", "Inactive relationships active elsewhere",
                "Inactive that returned", "Holiday returns"], [
        [d, LABEL_NAMES[v], _num(r), _num(a), _num(i), _num(ai),
         f"{_num(ae)} ({_pct(ae / ai if ai else None)})", f"{_num(ie)} ({_pct(ie / i if i else None)})",
         "scoring only" if ret is None else _num(ret), "–" if hol is None else _num(hol)]
        for d, v, r, a, i, ai, ae, ar, ie, ret, hol in ov
    ], "llrrrrrrrr"))
    cust = con.execute(
        "SELECT snapshot_date, eligible, flagged, flagged_returned, precision FROM mart.inactivity_thresholds "
        "WHERE level = 'account' AND threshold_days = ? ORDER BY snapshot_date", [T]
    ).fetchall()
    add(f"\nAccount level ({T}+ days without any purchase; category labels not used):\n")
    add(_table(["Snapshot", "Eligible accounts", f"Inactive {T}+ days", "Returned within 12 months",
                "Non-return precision"], [[d, _num(e), _num(f), _num(r), _pct(p)] for d, e, f, r, p in cust]))
    add("\nEvery participant held an active account in 2022–2023, so account-level return rates are inflated by "
        "design (decision D-004); the relationship level carries the main findings.\n")

    add(f"## 3. Inactivity thresholds, {evaluation}\n")
    th = con.execute(
        "SELECT level, label_version, threshold_days, eligible, flagged, flagged_returned, precision, recall, prevalence, "
        "lift FROM mart.inactivity_thresholds WHERE snapshot_date = ? "
        "ORDER BY level DESC, CASE label_version WHEN 'analysis' THEN 0 WHEN 'source' THEN 1 ELSE 2 END, threshold_days",
        [evaluation]
    ).fetchall()
    add(_table(["Level", "Labels", "Threshold (days)", "Eligible", "Flagged", "Flagged and returned",
                "Non-return precision", "Recall", "Prevalence", "Lift"], [
        [lv, LABEL_NAMES.get(v, "not used"), t, _num(e), _num(f), _num(r), _pct(p, 2), _pct(rc), _pct(pv), _num(l, 2)]
        for lv, v, t, e, f, r, p, rc, pv, l in th
    ], "llrrrrrrrr"))
    ae = {v: (a, b) for v, a, b in con.execute(
        "SELECT label_version, return_rate_active_elsewhere, return_rate_not_active_elsewhere FROM mart.active_elsewhere "
        "WHERE snapshot_date = ?", [evaluation]).fetchall()}
    a_m = ae.get("analysis", (None, None))
    add(f"\nInactive relationships whose account was active elsewhere returned to the category at {_pct(a_m[0])}, "
        f"against {_pct(a_m[1])} for those whose account was quiet everywhere ({merged}; {original}: "
        f"{_pct(ae.get('source', (None,))[0])} and {_pct(ae.get('source', (None, None))[1])}). Inactivity in one "
        "category is mostly not account-level churn.\n")

    add(f"## 4. Overdue rules, {evaluation}\n")
    rules = con.execute(
        "SELECT rule, flagged, flagged_nonreturned, precision, recall, prevalence FROM mart.overdue_rules "
        "WHERE snapshot_date = ? AND label_version = 'analysis' ORDER BY rule_sort", [evaluation]
    ).fetchall()
    add(f"**At each rule's own volume** ({merged}; rule 7's thresholds were chosen on the 2019 and 2020 snapshots, so "
        "2021 is out of sample for it):\n")
    add(_table(["Rule", "Flagged", "Flagged non-returners", "Non-return precision", "Recall", "Lift"], [
        [r, _num(f), _num(n), _pct(p, 2), _pct(rc), _num(p / pv if p is not None else None, 2)]
        for r, f, n, p, rc, pv in rules
    ], "lrrrrr"))
    r7 = next((r for r in rules if r[0].startswith("Rule 7")), None)
    fixed = [r for r in rules if r[0].startswith(("Rule 1", "Rule 2"))]
    if r7 and fixed:
        near = min(fixed, key=lambda r: abs(r[1] - r7[1]))
        dominated = near[3] >= r7[3] and near[4] >= r7[4]
        add(f"\nRule 7 flags {_num(r7[1])} relationships at {_pct(r7[3], 2)} precision and {_pct(r7[4])} recall. The "
            f"fixed rule closest in volume ({near[0].split(': ')[1]}, {_num(near[1])} flagged) reaches {_pct(near[3], 2)} "
            f"and {_pct(near[4])}, so calibrating thresholds by category "
            + ("does not beat a simple fixed threshold." if dominated else "improves on the nearest fixed threshold "
               "on at least one of the two measures.") + f" ({merged})\n")
    mv = con.execute(
        "SELECT rule_order, rule, label_version, volume, expected_nonreturned, expected_precision "
        "FROM mart.overdue_rules_matched_volume WHERE snapshot_date = ? ORDER BY rule_order", [evaluation]
    ).fetchall()
    by_rule: dict[int, dict[str, tuple]] = {}
    names = {}
    for ro, r, v, vol, n, p in mv:
        by_rule.setdefault(ro, {})[v] = (vol, n, p)
        names[ro] = r
    add(f"\n**At the {T}-day rule's volume** (each ranking flags the same number of relationships; ties at the cut-off "
        "scored by expected precision), both label versions:\n")
    add(_table(["Ranking", f"Expected non-returners ({merged})", f"Precision ({merged})",
                f"Expected non-returners ({original})", f"Precision ({original})"], [
        [names[ro], _num(by_rule[ro].get("analysis", (None, None, None))[1], 1),
         _pct(by_rule[ro].get("analysis", (None, None, None))[2], 2),
         _num(by_rule[ro].get("source", (None, None, None))[1], 1),
         _pct(by_rule[ro].get("source", (None, None, None))[2], 2)] for ro in sorted(by_rule)
    ], "lrrrr"))
    across = con.execute(
        "SELECT snapshot_date, rule_order, expected_precision FROM mart.overdue_rules_matched_volume "
        "WHERE label_version = 'analysis' ORDER BY snapshot_date, rule_order"
    ).fetchall()
    grid: dict[date, dict[int, float]] = {}
    for d, ro, p in across:
        grid.setdefault(d, {})[ro] = p
    add(f"\nSame comparison for every evaluated snapshot (non-return precision at the 90-day volume; {merged}):\n")
    add(_table(["Snapshot", "Rule 1 recency", "Rule 4 / p75", "Rule 5 / median", "Rule 6 own rhythm", "Rule 7 calibrated"], [
        [d] + [_pct(grid[d].get(k), 2) for k in (1, 4, 5, 6, 7)] for d in sorted(grid)
    ]))
    pet = con.execute(
        "SELECT c.interval_median, k.km_median_days FROM mart.purchase_cycles AS c JOIN mart.time_to_second_purchase AS k "
        "ON k.label_version = c.label_version AND k.group_name = c.category WHERE c.scope = 'category' "
        "AND c.label_version = 'analysis' AND c.category = 'PET_FOOD'"
    ).fetchone() if "purchase_cycles" in {r[0] for r in con.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_schema = 'mart'").fetchall()} else None
    r1 = by_rule.get(1, {}).get("analysis", (None, None, None))[2]
    r5 = by_rule.get(5, {}).get("analysis", (None, None, None))[2]
    if r1 is not None and r5 is not None:
        verdict = "underperforms" if r5 < r1 else "outperforms"
        add(f"\n**Why the category-interval rule {verdict} the fixed rule.** Ranked by recency relative to the "
            f"category's median gap, the top relationships are {_pct(r5, 2)} non-returners, against {_pct(r1, 2)} for "
            f"plain recency at the same volume ({merged}). The category median is a pooled gap, dominated by heavy, "
            "regular buyers"
            + (f" (pet food: {pet[0]:.0f} days, while half of new pet food buyers take more than {pet[1]:.0f} days to "
               "buy again; Phase 5)" if pet and pet[1] is not None else "")
            + ", so in fast-cycling categories ordinary occasional buyers look badly overdue and fill the top of the "
            "ranking even though many of them do come back. Failed approaches are kept, as the specification requires.\n")

    rob = con.execute(
        "SELECT label_version, variant_order, variant, uses_outcome_year, expected_nonreturned, expected_precision, "
        "fixed_rule_nonreturned, fixed_rule_precision FROM mart.category_interval_robustness ORDER BY variant_order"
    ).fetchall()
    if rob:
        rgrid: dict[int, dict[str, tuple]] = {}
        rname = {}
        for v, vo, name, leak, n, p, fn, fp in rob:
            rgrid.setdefault(vo, {})[v] = (n, p, fn, fp)
            rname[vo] = (name, leak)
        add(f"### Robustness of the category-interval ranking ({evaluation})\n")
        add("The official figure uses the specification's rule 5. Seventeen alternative definitions of the category "
            "interval are scored the same way at the 90-day volume; the last two use purchases after the snapshot and "
            "only bound the range (not admissible).\n")
        add(_table(["#", "Interval definition", f"Expected non-returners ({merged})", f"Precision ({merged})",
                    f"Expected non-returners ({original})", f"Precision ({original})"], [
            ["official" if vo == 0 else vo, rname[vo][0] + (" *" if rname[vo][1] else ""),
             _num(rgrid[vo].get("analysis", (None,) * 4)[0], 1), _pct(rgrid[vo].get("analysis", (None,) * 4)[1], 2),
             _num(rgrid[vo].get("source", (None,) * 4)[0], 1), _pct(rgrid[vo].get("source", (None,) * 4)[1], 2)]
            for vo in sorted(rgrid)
        ], "llrrrr"))
        summary = []
        for v in ("analysis", "source"):
            alts = [rgrid[vo][v][0] for vo in rgrid if vo != 0 and v in rgrid[vo]]
            fixed_n = next(rgrid[vo][v][2] for vo in rgrid if v in rgrid[vo])
            fixed_p = next(rgrid[vo][v][3] for vo in rgrid if v in rgrid[vo])
            summary.append(f"{LABEL_NAMES[v]}: {_num(min(alts), 1)} to {_num(max(alts), 1)} against "
                           f"{_num(fixed_n)} ({_pct(fixed_p, 2)}) for the 90-day rule"
                           + (", every one below it" if max(alts) < fixed_n else ""))
        add("\n\\* Uses purchases after the snapshot (the whole window). Range of the 17 alternatives — "
            + "; ".join(summary) + ".\n")

    add("## 5. Extended history\n")
    ext = con.execute(
        "SELECT snapshot_date, history_group, label_version, relationships, return_rate_12m, return_rate_365d "
        "FROM mart.extended_history ORDER BY snapshot_date, history_group"
    ).fetchall()
    eg: dict[tuple, dict[str, tuple]] = {}
    for d, g, v, n, r12, r365 in ext:
        eg.setdefault((d, g), {})[v] = (n, r12, r365)
    add(f"Inactive ({T}+ days) relationships with exactly one purchase-day in the last 12 months, by whether the "
        "category was bought in the 10 months before that window (22-month history). September 2019 has no 22-month "
        "history and is excluded. Both label versions; the 365-day column is the basis of the original analysis "
        "(D-044).\n")
    blank = (None, None, None)
    add(_table(["Snapshot", "Group", f"Relationships ({merged})", f"Return rate, 12 months ({merged})",
                f"Return rate, 12 months ({original})", f"Return rate, 365 days ({original})"], [
        [d, g, _num(x.get("analysis", blank)[0]), _pct(x.get("analysis", blank)[1], 2),
         _pct(x.get("source", blank)[1], 2), _pct(x.get("source", blank)[2], 2)] for (d, g), x in eg.items()
    ], "llrrrr"))
    feats = con.execute(
        "SELECT snapshot_date, inactive_relationships, share_with_earlier_history, share_rhythm_eligible_12m, "
        "share_rhythm_eligible_22m, share_with_previous_years, share_previously_reactivated "
        "FROM mart.extended_history_features WHERE label_version = 'analysis' ORDER BY snapshot_date"
    ).fetchall()
    add(f"\nAll inactive ({T}+ days) relationships ({merged}): share with earlier category history, share with at least "
        f"{cfg['eligibility']['personal_rhythm_min_purchase_days']} purchase-days (eligible for a personal rhythm) on "
        "12 and 22 months of history, share with purchases in earlier calendar years, and share reactivated after a "
        "90-day gap within the rhythm window:\n")
    add(_table(["Snapshot", "Inactive relationships", "Earlier history", "3+ purchase-days (12 months)",
                "3+ purchase-days (22 months)", "Earlier calendar years", "Previously reactivated"], [
        [d, _num(n), _pct(e), _pct(r12, 2), _pct(r22, 2), _pct(py), _pct(re)] for d, n, e, r12, r22, py, re in feats
    ]))
    add("")

    add("## 6. Effect of older missing categories\n")
    miss = con.execute(
        "SELECT snapshot_date, earlier_window_missing_rate, without_history, share_without_history_possibly_hidden, "
        "return_rate_with_history, return_rate_without_history, return_rate_with_history_clean, "
        "return_rate_without_history_clean FROM mart.missingness_sensitivity WHERE label_version = 'analysis' "
        "ORDER BY snapshot_date"
    ).fetchall()
    add("A relationship classed as \"no earlier history\" may have had earlier purchases that lack a category, and "
        "older windows lack categories more often (Phase 2), so the earlier window is less complete for the 2019 "
        "snapshot than for 2021. The table shows the missing-category rate in each earlier window (labels not used), "
        f"the share of \"no earlier history\" relationships whose account had any uncategorized purchase in it, and the "
        f"comparison repeated on accounts with no uncategorized purchase in that window ({merged}).\n")
    add(_table(["Snapshot", "Earlier window: records without a category", "No earlier history",
                "… account had uncategorized earlier purchases", "Return rate with / without history",
                "Same, accounts without uncategorized earlier purchases"], [
        [d, _pct(mr), _num(n), _pct(sh), f"{_pct(w, 2)} / {_pct(wo, 2)}", f"{_pct(wc, 2)} / {_pct(woc, 2)}"]
        for d, mr, n, sh, w, wo, wc, woc in miss
    ], "lrrrrr"))
    gaps_all = [w - wo for _, _, _, _, w, wo, _, _ in miss if w is not None and wo is not None]
    gaps_clean = [wc - woc for *_, wc, woc in miss if wc is not None and woc is not None]
    if gaps_all and gaps_clean:
        persists = min(gaps_clean) > 0
        add(f"\nOn accounts with no uncategorized earlier purchases the gap between relationships with and without "
            f"earlier history is {100 * min(gaps_clean):.1f}–{100 * max(gaps_clean):.1f} points, against "
            f"{100 * min(gaps_all):.1f}–{100 * max(gaps_all):.1f} on all accounts, so "
            + ("missing categories do not explain the earlier-history effect." if persists else
               "part of the earlier-history effect may come from missing categories.") + "\n")
    add("")

    add("## 7. Same-product returns\n")
    sp = con.execute(
        "SELECT snapshot_date, label_version, returners, returners_complete_ids, exact_first_return, exact_any, "
        "identical_only, mixed, different_only, identifiers_unavailable FROM mart.same_product_returns "
        "ORDER BY snapshot_date, CASE label_version WHEN 'analysis' THEN 0 ELSE 1 END"
    ).fetchall()
    add(f"Inactive ({T}+ days) relationships that returned: products bought after the snapshot against products bought "
        "in the 12-month history window; both label versions. Exact-product repeat is a lower bound on product "
        "loyalty: packaging, sizes, flavours, editions and replacement listings change identifiers, and a different "
        "identifier is not evidence of dissatisfaction.\n")
    add(_table(["Snapshot", "Labels", "Returners", "With complete identifiers", "Same product on the first return date",
                "Same product anywhere in the year", "Identical only", "Mixed", "Different only",
                "Identifiers unavailable"], [
        [d, LABEL_NAMES[v], _num(r), _num(c), f"{_num(f)} ({_pct(f / c if c else None)})",
         f"{_num(a)} ({_pct(a / c if c else None, 2)})", _num(i), _num(m), _num(df), _num(u)]
        for d, v, r, c, f, a, i, m, df, u in sp
    ], "llrrrrrrrr"))
    add("")

    add("## 8. September versus October snapshots\n")
    sept = con.execute(
        "SELECT snapshot_date, eligible, flagged, precision, prevalence FROM mart.inactivity_thresholds "
        "WHERE level = 'relationship' AND label_version = 'analysis' AND threshold_days = ? ORDER BY snapshot_date", [T]
    ).fetchall()
    add(f"Relationship level, {merged}.\n")
    add(_table(["Snapshot", "Eligible relationships", f"Inactive {T}+ days", "Non-return precision", "Prevalence"], [
        [d, _num(e), _num(f), _pct(p, 2), _pct(pv, 2)] for d, e, f, p, pv in sept
    ]))
    add("")

    add("## 9. Automated checks\n")
    add(_table(["Check", "Result", "Detail"], [[n, "pass" if p else "**FAIL**", d] for n, p, d in checks], "lll"))
    add("")
    return "\n".join(out)
