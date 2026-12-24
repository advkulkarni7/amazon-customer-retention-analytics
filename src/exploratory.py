"""Phase 4: exploratory business analysis (spec Section 9).

Stage
  exploratory_analysis  sql/14 (CPI adjustment, monthly and period trends,
                        category coverage, department and category contribution,
                        pandemic comparisons) and sql/15 (concentration with the
                        A10 outlier sensitivity, top-spender persistence), then the
                        spending decomposition below and the Phase 4 checks; in
                        real mode it writes reports/exploratory_analysis.md.

Spending decomposition (amendment A9, decision D-024):
    spending = active accounts x purchase-days per account
               x units per purchase-day x average spend per unit
with average spend per unit = spending / units, so the identity is exact. It mixes
price changes with changes in what is bought (product mix); decision D-041. Dollar
contributions use the additive log-mean (LMDI) form:
    contribution_i = L(S1, S0) x ln(f_i1 / f_i0),  L(a, b) = (a - b) / (ln a - ln b),  L(a, a) = a
which sums exactly to S1 - S0. In real terms only the price factor differs.

Everything is aggregate and labelled with the source (decision D-031).
"""

from __future__ import annotations

import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.calendar_windows import trailing_window
from src.config import PROJECT_ROOT, resolve_path, source_label
from src.context import StageContext, StageError
from src.db import run_sql_file, sql_literal, sql_params

REPORT_PATH = PROJECT_ROOT / "reports" / "exploratory_analysis.md"
REVIEW_DIR = PROJECT_ROOT / "data" / "processed" / "phase4"
FACTORS = ("active accounts", "purchase-days per account", "units per purchase-day", "average spend per unit")
VARIANTS = {
    "all valid records": "TRUE",
    "excluding gift-card candidates": "NOT is_gift_card_candidate",
}
REVIEW_TABLES = (
    "monthly_trends", "period_trends", "spending_decomposition", "spending_concentration",
    "spending_concentration_shares", "concentration_curve", "top_spender_persistence", "winsorization_caps",
    "category_coverage", "department_contribution", "pandemic_comparison", "pandemic_department_share",
    "pandemic_same_accounts",
)


def log_mean(a: float, b: float) -> float:
    """Logarithmic mean L(a, b); L(a, a) = a."""
    if a <= 0 or b <= 0:
        raise ValueError("the logarithmic mean needs positive values")
    if math.isclose(a, b, rel_tol=1e-15):
        return a
    return (a - b) / (math.log(a) - math.log(b))


def decompose(base: dict[str, float], compare: dict[str, float]) -> list[dict[str, float]]:
    """Factor values, own changes and LMDI dollar contributions for one comparison.

    `base` and `compare` hold accounts, purchase_days, units and spending.
    """
    def factors(x: dict[str, float]) -> list[float]:
        return [
            x["accounts"],
            x["purchase_days"] / x["accounts"],
            x["units"] / x["purchase_days"],
            x["spending"] / x["units"],
        ]

    f0, f1 = factors(base), factors(compare)
    s0, s1 = base["spending"], compare["spending"]
    weight = log_mean(s1, s0)
    rows = []
    for name, v0, v1 in zip(FACTORS, f0, f1):
        rows.append({
            "factor": name,
            "value_base": v0,
            "value_compare": v1,
            "change_pct": 100 * (v1 / v0 - 1),
            "log_points": 100 * math.log(v1 / v0),
            "dollar_contribution": weight * math.log(v1 / v0),
        })
    rows.append({
        "factor": "spending",
        "value_base": s0,
        "value_compare": s1,
        "change_pct": 100 * (s1 / s0 - 1),
        "log_points": 100 * math.log(s1 / s0),
        "dollar_contribution": s1 - s0,
    })
    return rows


def _period_totals(ctx: StageContext, year: int, variant_filter: str) -> dict[str, float]:
    last = ctx.cfg["exploratory"]["comparison_last_month"]
    row = ctx.con.execute(
        f"""
        SELECT COUNT(DISTINCT f.customer_id), COUNT(DISTINCT (f.customer_id, f.order_date)), SUM(f.quantity),
               SUM(f.purchase_value), SUM(f.purchase_value * c.real_factor)
        FROM core.fact_purchases AS f
        JOIN core.cpi_monthly AS c ON c.month_start = DATE_TRUNC('month', f.order_date)
        WHERE YEAR(f.order_date) = ? AND MONTH(f.order_date) <= ? AND {variant_filter}
        """,
        [year, last],
    ).fetchone()
    return {"accounts": float(row[0]), "purchase_days": float(row[1]), "units": float(row[2]),
            "nominal": float(row[3]), "real": float(row[4])}


def build_decomposition(ctx: StageContext) -> None:
    """Decompose January-October spending for every consecutive pair of years."""
    years = [r[0] for r in ctx.con.execute("SELECT DISTINCT year FROM core.dim_date ORDER BY 1").fetchall()]
    headline = tuple(ctx.cfg["exploratory"]["decomposition_headline"])
    last = ctx.cfg["exploratory"]["comparison_last_month"]
    ctx.con.execute(
        """CREATE OR REPLACE TABLE mart.spending_decomposition (
            comparison VARCHAR, base_year INTEGER, compare_year INTEGER, basis VARCHAR, variant VARCHAR,
            factor_order INTEGER, factor VARCHAR, value_base DOUBLE, value_compare DOUBLE, change_pct DOUBLE,
            log_points DOUBLE, dollar_contribution DOUBLE, is_headline BOOLEAN)"""
    )
    month_name = datetime(2000, last, 1).strftime("%B")
    rows = []
    for variant, condition in VARIANTS.items():
        totals = {y: _period_totals(ctx, y, condition) for y in years}
        for y0, y1 in zip(years, years[1:]):
            for basis in ("nominal", "real"):
                base = {**totals[y0], "spending": totals[y0][basis]}
                compare = {**totals[y1], "spending": totals[y1][basis]}
                for order, r in enumerate(decompose(base, compare), start=1):
                    rows.append([
                        f"January-{month_name} {y0} to {y1}", y0, y1, basis, variant, order, r["factor"],
                        r["value_base"], r["value_compare"], r["change_pct"], r["log_points"],
                        r["dollar_contribution"], (y0, y1) == headline,
                    ])
    ctx.con.executemany(f"INSERT INTO mart.spending_decomposition VALUES ({', '.join('?' * 13)})", rows)


def _windows_sql(cfg: dict[str, Any]) -> str:
    months = cfg["snapshots"]["feature_window_months"]
    rows = []
    for end in cfg["snapshots"]["primary"]:
        start, _ = trailing_window(end, months)
        rows.append(f"(DATE '{end}', DATE '{start}')")
    return ", ".join(rows)


def _pandemic_sql(cfg: dict[str, Any]) -> str:
    return ", ".join(
        f"({sql_literal(p['label'])}, DATE '{p['start']}', DATE '{p['end']}')"
        for p in cfg["exploratory"]["pandemic_periods"]
    )


def _percentile_label(p: float) -> str:
    return "p" + f"{100 * p:.10g}"


def exploratory_analysis(ctx: StageContext) -> None:
    if "dim_category" not in {r[0] for r in ctx.con.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_schema = 'core'"
    ).fetchall()}:
        raise StageError("core.dim_category does not exist; run category_framework first")
    cfg, sql_dir = ctx.cfg, resolve_path(ctx.cfg, "sql_dir")
    base_month = cfg["analysis"]["real_dollar_base_month"]
    run_sql_file(ctx.con, sql_dir / "14_exploratory.sql", {
        **sql_params(cfg),
        "base_month": base_month.isoformat(),
        "comparison_last_month": str(int(cfg["exploratory"]["comparison_last_month"])),
        "pandemic_periods": _pandemic_sql(cfg),
    })
    missing_cpi = ctx.con.execute("SELECT COUNT(*) FROM core.cpi_monthly WHERE cpi IS NULL").fetchone()[0]
    if missing_cpi:
        raise StageError(f"CPI is missing for {missing_cpi} month(s) of the analysis window")
    run_sql_file(ctx.con, sql_dir / "15_concentration.sql", {
        "windows": _windows_sql(cfg),
        "cap_selects": "\nUNION ALL\n".join(
            f"SELECT {float(p)} AS percentile, {sql_literal(_percentile_label(p))} AS label, "
            f"QUANTILE_DISC(real_value, {float(p)}) AS cap_real_dollars FROM real_values"
            for p in cfg["sensitivity"]["winsorize_percentiles"]),
        "top_shares": ", ".join(f"({s})" for s in cfg["exploratory"]["concentration_top_shares"]),
        "persistence_top_share": str(float(cfg["exploratory"]["persistence_top_share"])),
    })
    build_decomposition(ctx)

    headline = ctx.con.execute(
        "SELECT basis, change_pct FROM mart.spending_decomposition WHERE is_headline AND factor = 'spending' "
        "AND variant = 'all valid records' ORDER BY basis"
    ).fetchall()
    if headline:
        ctx.log("  January-October " + " to ".join(map(str, cfg["exploratory"]["decomposition_headline"])) + ": "
                + ", ".join(f"{b} {c:+.2f}%" for b, c in headline))

    checks = analysis_checks(ctx)
    ctx.con.execute("DELETE FROM meta.analysis_checks WHERE run_id = ? AND phase = 4", [ctx.run_id])
    ctx.con.executemany("INSERT INTO meta.analysis_checks VALUES (?, 4, ?, ?, ?)",
                        [[ctx.run_id, n, bool(p), d] for n, p, d in checks])
    for name, passed, detail in checks:
        ctx.log(f"  [{'pass' if passed else 'FAIL'}] {name}: {detail}")
    failed = [n for n, p, _ in checks if not p]
    if failed:
        raise StageError(f"Phase 4 checks failed: {', '.join(failed)}")

    if ctx.is_real:
        REPORT_PATH.write_text(render_report(ctx, checks), encoding="utf-8")
        REVIEW_DIR.mkdir(parents=True, exist_ok=True)
        source, status = cfg["sources"]["analysis_source"], cfg["sources"]["analysis_source_status"]
        for table in REVIEW_TABLES:
            target = (REVIEW_DIR / f"{table}.csv").as_posix()
            ctx.con.execute(
                f"COPY (SELECT {sql_literal(source)} AS analysis_source, {sql_literal(status)} AS source_status, * "
                f"FROM mart.{table}) TO '{target}' (HEADER)"
            )
        ctx.log("  wrote reports/exploratory_analysis.md and data/processed/phase4/")


def analysis_checks(ctx: StageContext) -> list[tuple[str, bool, str]]:
    con = ctx.con
    checks: list[tuple[str, bool, str]] = []

    worst = 0.0
    for comparison, basis, variant in con.execute(
        "SELECT DISTINCT comparison, basis, variant FROM mart.spending_decomposition"
    ).fetchall():
        rows = con.execute(
            "SELECT factor, value_base, value_compare, dollar_contribution FROM mart.spending_decomposition "
            "WHERE comparison = ? AND basis = ? AND variant = ? ORDER BY factor_order",
            [comparison, basis, variant],
        ).fetchall()
        factors, total = rows[:4], rows[4]
        for column in (1, 2):
            product = math.prod(r[column] for r in factors)
            worst = max(worst, abs(product - total[column]) / total[column])
        gap = abs(sum(r[3] for r in factors) - total[3])
        worst = max(worst, gap / max(1.0, abs(total[1])))
    checks.append(("decomposition multiplies back and contributions sum to the change (nominal and real)",
                   worst < 1e-9, f"largest relative error {worst:.2e}"))

    nominal, total_nominal = con.execute(
        "SELECT SUM(spending_nominal), (SELECT SUM(purchase_value) FROM core.fact_purchases) FROM mart.monthly_trends"
    ).fetchone()
    checks.append(("monthly trends reconcile to valid spending", nominal == total_nominal, f"{nominal}"))

    factors = [r[1] for r in con.execute(
        "SELECT YEAR(month_start), AVG(real_factor) FROM core.cpi_monthly GROUP BY 1 ORDER BY 1"
    ).fetchall()]
    steady = all(a > b for a, b in zip(factors, factors[1:]))
    checks.append(("inflation adjustment factor shrinks every year toward the base year", steady,
                   " > ".join(f"{float(f):.3f}" for f in factors)))
    base_factor = con.execute(
        "SELECT real_factor FROM core.cpi_monthly WHERE month_start = ?", [ctx.cfg["analysis"]["real_dollar_base_month"]]
    ).fetchone()[0]
    checks.append(("base month factor is 1", float(base_factor) == 1.0, f"{base_factor}"))

    bad_shares = con.execute(
        """SELECT COUNT(*) FROM (
               SELECT window_end, variant, LIST(spending_share ORDER BY top_share) AS s
               FROM mart.spending_concentration_shares GROUP BY 1, 2)
           WHERE list_sort(s) <> s OR s[1] < 0 OR s[-1] > 1"""
    ).fetchone()[0]
    checks.append(("concentration shares rise with the group size and stay within 0-1", bad_shares == 0,
                   f"{bad_shares} inconsistent windows"))
    winsor = con.execute(
        """SELECT COUNT(*) FROM mart.spending_concentration AS w
           JOIN mart.spending_concentration AS o ON o.window_end = w.window_end AND o.variant = 'original (real)'
           WHERE w.variant LIKE 'winsorized%' AND w.total_spending > o.total_spending + 1e-6"""
    ).fetchone()[0]
    checks.append(("winsorized totals never exceed the original", winsor == 0, f"{winsor} violations"))

    coverage = con.execute(
        """SELECT COUNT(*) FROM (
               SELECT label_version, period, SUM(spending) AS s FROM mart.category_coverage GROUP BY 1, 2) AS c
           JOIN (SELECT CAST(YEAR(order_date) AS VARCHAR) AS period, SUM(purchase_value) AS s FROM core.fact_purchases GROUP BY 1
                 UNION ALL SELECT 'whole window', SUM(purchase_value) FROM core.fact_purchases) AS t USING (period)
           WHERE c.s <> t.s"""
    ).fetchone()[0]
    checks.append(("category coverage groups add up to total spending", coverage == 0, f"{coverage} mismatches"))
    return checks


# --------------------------------------------------------------------------
# Report
# --------------------------------------------------------------------------

def _money(x: Any, digits: int = 0) -> str:
    return "–" if x is None else f"${float(x):,.{digits}f}"


def _num(x: Any, digits: int = 0) -> str:
    return "–" if x is None else f"{float(x):,.{digits}f}"


def _signed(x: Any, digits: int = 2, suffix: str = "%") -> str:
    return "–" if x is None else f"{float(x):+.{digits}f}{suffix}"


def _dollars(x: Any) -> str:
    """Signed whole dollars, for example +$1,234 or −$567."""
    if x is None:
        return "–"
    return ("+" if x >= 0 else "−") + f"${abs(float(x)):,.0f}"


def _table(headers: list[str], rows: list[list[Any]], align: str | None = None) -> str:
    align = align or "l" + "r" * (len(headers) - 1)
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---:" if a == "r" else "---" for a in align) + " |"]
    return "\n".join(lines + ["| " + " | ".join(str(c) for c in row) + " |" for row in rows])


def render_report(ctx: StageContext, checks: list[tuple[str, bool, str]]) -> str:
    con, cfg = ctx.con, ctx.cfg
    min_group = cfg["publication"]["min_accounts_per_group"]
    headline = cfg["exploratory"]["decomposition_headline"]
    out: list[str] = []
    add = out.append
    add("# Exploratory analysis (Phase 4)\n")
    add(f"> **{source_label(cfg)}**\n>\n> Run `{ctx.run_id}`, generated {datetime.now(timezone.utc):%Y-%m-%d} by "
        "`python run_pipeline.py` (stage `exploratory_analysis`). Aggregates only. Descriptive results: no causal claims. "
        "Customer-level figures describe this sample of volunteers who held active accounts in 2022–2023, not Amazon "
        "customers in general. Spending, accounts, purchase-days and units do not use category labels; category "
        "figures (categories per account, coverage, departments) use the **merged gift-card labels** (D-035, D-046).\n")

    add("## 1. Purchasing trends (categories per account: merged gift-card labels)\n")
    rows = con.execute(
        "SELECT period_type, year, is_complete_period, active_accounts, purchase_days_per_account, spend_per_purchase_day, "
        "spending_nominal, spending_real, nominal_change_pct, real_change_pct, category_diversity "
        "FROM mart.period_trends ORDER BY period_type DESC, year"
    ).fetchall()
    for kind, title in (("January-October", "Comparable January–October periods"), ("calendar year", "Calendar years")):
        add(f"**{title}**\n")
        add(_table(["Year", "Active accounts", "Purchase-days per account", "Spend per purchase-day", "Spending (nominal)",
                    "Spending (real, Oct 2022 $)", "Nominal change", "Real change", "Categories per account"], [
            [f"{y}{'' if complete else ' (Jan–Oct only)'}", _num(a), _num(f, 1), _money(sp, 2), _money(n), _money(r),
             _signed(nc), _signed(rc), _num(d, 1)]
            for k, y, complete, a, f, sp, n, r, nc, rc, d in rows if k == kind
        ]))
        add("")
    unc = con.execute(
        "SELECT period, spending_share FROM mart.category_coverage WHERE label_version = 'analysis' "
        "AND coverage_group = 'uncategorized' AND period <> 'whole window' ORDER BY period"
    ).fetchall()
    first_unc, last_unc = unc[0], unc[-1]
    add("Reading these trends: purchase-days per account and categories per account rise sharply from 2020. Part of "
        f"the rise in categories per account is mechanical: the share of spending without a category falls from "
        f"{100 * first_unc[1]:.1f}% in {first_unc[0]} to {100 * last_unc[1]:.1f}% in {last_unc[0]} (Section 6), so later "
        "purchases are more often counted in a named category. Accounts are counted only once they appear (anything first seen after 2018 is \"first observed\", "
        "decision D-034), and every participant held an active account in 2022–2023 (decision D-004).\n")
    add("Monthly detail (active accounts, purchase-days, spending, units, spend per unit, category diversity): "
        "`data/processed/phase4/monthly_trends.csv` (local only).\n")

    add("## 2. Inflation adjustment\n")
    add(f"Real spending is monthly spending × CPI({cfg['analysis']['real_dollar_base_month']:%B %Y}) ÷ CPI(month), using "
        "CPI-U, all items, not seasonally adjusted (FRED CPIAUCNS), recomputed from the source series. **Limitation:** "
        "the general CPI measures the prices of all consumer goods and services, not the products bought on Amazon, so "
        "real spending is an approximation.\n")
    factors = con.execute(
        "SELECT YEAR(month_start), AVG(real_factor), MIN(real_factor), MAX(real_factor) FROM core.cpi_monthly GROUP BY 1 ORDER BY 1"
    ).fetchall()
    add(_table(["Year", "Average factor", "Lowest month", "Highest month"],
               [[y, f"{a:.3f}", f"{lo:.3f}", f"{hi:.3f}"] for y, a, lo, hi in factors]))
    jo19 = next((r for r in rows if r[0] == "January-October" and r[1] == 2019), None)
    if jo19:
        add(f"\nThe factor falls every year toward 2022. January–October 2019: {_money(jo19[6])} nominal is "
            f"{_money(jo19[7])} in October 2022 dollars. (The specification noted an earlier table showing $5.89M real "
            "against $4.88M nominal for this period and called it impossible; the recomputed value replaces it.)\n")

    add(f"## 3. Spending decomposition, January–October {headline[0]} to {headline[1]}\n")
    add("Spending = active accounts × purchase-days per account × units per purchase-day × average spend per unit "
        "(spending ÷ units). **Average spend per unit is not a price index:** it mixes price changes with changes in what "
        "is bought, so a fall can mean a shift toward cheaper items rather than lower prices (decision D-041). Each factor shows its own change and its dollar contribution (additive log-mean "
        "form, which sums exactly to the total change); shares of the total change are not used because the total "
        "change is close to zero.\n")
    for basis in ("nominal", "real"):
        drows = con.execute(
            "SELECT factor, value_base, value_compare, change_pct, log_points, dollar_contribution "
            "FROM mart.spending_decomposition WHERE is_headline AND basis = ? AND variant = 'all valid records' "
            "ORDER BY factor_order", [basis]
        ).fetchall()
        add(f"**{basis.capitalize()}{' (October 2022 dollars)' if basis == 'real' else ''}**\n")
        fmt = lambda f, v: _money(v, 2) if f in ("average spend per unit",) else (_money(v) if f == "spending" else _num(v, 3 if "per" in f else 0))  # noqa: E731
        add(_table(["Factor", str(headline[0]), str(headline[1]), "Change", "Log points", "Dollar contribution"], [
            [f, fmt(f, v0), fmt(f, v1), _signed(c), _signed(lp, 2, ""), _dollars(dc)]
            for f, v0, v1, c, lp, dc in drows
            ]))
        add("")
    gift = con.execute(
        "SELECT basis, change_pct FROM mart.spending_decomposition WHERE is_headline AND factor = 'spending' "
        "AND variant = 'excluding gift-card candidates' ORDER BY basis"
    ).fetchall()
    add("Sensitivity, gift-card candidates excluded: " + ", ".join(f"{b} {_signed(c)}" for b, c in gift) + ".\n")
    earlier = con.execute(
        "SELECT comparison, MAX(change_pct) FILTER (WHERE basis = 'nominal'), MAX(change_pct) FILTER (WHERE basis = 'real') "
        "FROM mart.spending_decomposition WHERE factor = 'spending' AND variant = 'all valid records' "
        "GROUP BY comparison ORDER BY comparison"
    ).fetchall()
    add("Earlier comparable periods (all valid records):\n")
    add(_table(["Comparison", "Nominal change", "Real change"], [[c, _signed(n), _signed(r)] for c, n, r in earlier]))
    add("\nFactor-level results for every pair: `data/processed/phase4/spending_decomposition.csv` (local only).\n")

    add("## 4. Spending concentration\n")
    shares = con.execute(
        "SELECT window_end, variant, top_share, spending_share FROM mart.spending_concentration_shares ORDER BY 1, 2, 3"
    ).fetchall()
    conc = {(w, v): (a, t, g) for w, v, a, t, g in con.execute(
        "SELECT window_end, variant, active_accounts, total_spending, gini FROM mart.spending_concentration").fetchall()}
    tops = sorted({float(s) for _, _, s, _ in shares})
    by = {}
    for w, v, s, sh in shares:
        by.setdefault((w, v), {})[float(s)] = sh
    windows = sorted({w for w, _ in by})
    add(f"Accounts with a valid purchase in the 12 months ending on each date, ranked by spending. Top k% = the first "
        f"⌈k × accounts⌉ accounts (every group here has more than {min_group} accounts).\n")
    add(_table(["12 months ending", "Active accounts"] + [f"Top {100 * s:g}% share" for s in tops] + ["Gini"], [
        [w, _num(conc[(w, 'original (nominal)')][0])] + [f"{100 * by[(w, 'original (nominal)')][s]:.1f}%" for s in tops]
        + [f"{conc[(w, 'original (nominal)')][2]:.3f}"] for w in windows
    ]))
    caps = con.execute("SELECT label, cap_real_dollars FROM mart.winsorization_caps ORDER BY percentile").fetchall()
    last = windows[-1] if windows else None
    variants = [v for (w, v) in by if w == last]
    add(f"\n**Outlier sensitivity (A10), 12 months ending {last}.** Caps on record-level purchase value, in October 2022 "
        "dollars, over all valid records: " + ", ".join(f"{label} = {_money(cap, 2)}" for label, cap in caps) + ".\n")
    order = ["original (nominal)", "original (real)", "excluding flagged records (real)"] + sorted(
        v for v in variants if v.startswith("winsorized"))
    add(_table(["Variant", "Total spending"] + [f"Top {100 * s:g}%" for s in tops] + ["Gini"], [
        [v, _money(conc[(last, v)][1])] + [f"{100 * by[(last, v)][s]:.1f}%" for s in tops] + [f"{conc[(last, v)][2]:.3f}"]
        for v in order if (last, v) in conc
    ], "lr" + "r" * (len(tops) + 1)))
    add("")

    add("## 5. Top-spender persistence\n")
    pers = con.execute(
        "SELECT base_window_end, next_window_end, base_top_accounts, still_active_next, still_top_next, persistence_share "
        "FROM mart.top_spender_persistence ORDER BY 1"
    ).fetchall()
    add(f"Share of the top {100 * cfg['exploratory']['persistence_top_share']:g}% of accounts (by spending over 12 months, "
        "real October 2022 dollars, because the comparison spans years) still in the top group over the next 12 months.\n")
    add(_table(["Base 12 months ending", "Next 12 months ending", "Top accounts", "Still active", "Still in the top group",
                "Persistence"], [
        [b, n, _num(t), _num(a), _num(s), f"{100 * p:.1f}%"] for b, n, t, a, s, p in pers
    ]))
    add("\nEvery participant held an active account when the data were collected (November 2022 – March 2023), so "
        "\"still active\" is inflated by design (selection bias, decision D-004).\n")

    add("## 6. Category coverage (merged gift-card labels)\n")
    cov = con.execute(
        "SELECT period, coverage_group, spending_share FROM mart.category_coverage WHERE label_version = 'analysis' "
        "ORDER BY period, coverage_group"
    ).fetchall()
    periods = sorted({p for p, _, _ in cov}, key=lambda p: (p == "whole window", p))
    groups = ["panel", "other named", "uncategorized"]
    lookup = {(p, g): s for p, g, s in cov}
    add("Share of spending by category group (merged gift-card labels; the panel figure of 63.39% uses the original "
        "labels, see the category framework report).\n")
    add(_table(["Period", "Panel categories", "Other named categories", "Uncategorized"], [
        [p + (" (Jan–Oct)" if p == str(cfg["analysis"]["end_date"].year) else "")]
        + [f"{100 * lookup.get((p, g), 0):.1f}%" for g in groups] for p in periods
    ]))
    add("")

    add(f"## 7. Department contribution, January–October {headline[0]} to {headline[1]} (merged gift-card labels)\n")
    deps = con.execute(
        "SELECT department, MAX(spending) FILTER (WHERE year = ?), MAX(spending) FILTER (WHERE year = ?), "
        "MAX(spending_share) FILTER (WHERE year = ?), MAX(change_vs_previous_year) FILTER (WHERE year = ?), "
        "MAX(change_pct) FILTER (WHERE year = ?) FROM mart.department_contribution GROUP BY 1 ORDER BY 3 DESC NULLS LAST",
        [headline[0], headline[1], headline[1], headline[1], headline[1]],
    ).fetchall()
    add("Departments: owner-approved mapping (decision D-038). The fall in "
        "\"Uncategorized\" reflects more complete category labels in 2022, not lower demand; part of the rise in other "
        "departments is the same effect.\n")
    add(_table(["Department", f"Spending {headline[0]}", f"Spending {headline[1]}", f"Share {headline[1]}",
                "Dollar change", "Change"], [
        [d, _money(a), _money(b), f"{100 * float(s):.1f}%" if s is not None else "–",
         _dollars(c), _signed(p, 1)]
        for d, a, b, s, c, p in deps
    ]))
    movers = con.execute(
        f"""SELECT category, department, change_vs_previous_year FROM mart.category_contribution
            WHERE year = ? AND is_panel AND shoppers >= {min_group} AND change_vs_previous_year IS NOT NULL
            ORDER BY change_vs_previous_year""", [headline[1]]
    ).fetchall()
    if movers:
        fall, rise = movers[:5], movers[-5:][::-1]
        add("\nLargest dollar changes among panel categories (each with at least "
            f"{min_group} shoppers): rises: " + "; ".join(f"{c} {_dollars(v)}" for c, _, v in rise)
            + ". Falls: " + "; ".join(f"{c} {_dollars(v)}" for c, _, v in fall) + ".\n")

    add("## 8. Pandemic-era comparison (descriptive; categories and departments: merged gift-card labels)\n")
    pand = con.execute(
        "SELECT period_label, days, active_accounts, purchase_days_per_account, real_spend_per_purchase_day, "
        "units_per_purchase_day, spending_real, category_diversity FROM mart.pandemic_comparison ORDER BY period_start"
    ).fetchall()
    add("Comparable 12-month periods starting in March (the U.S. national emergency was declared on 2020-03-13). The "
        "periods differ in many ways at once (the sample's tenure, Amazon's offer, prices), so differences are described, "
        "not attributed to the pandemic.\n")
    add(_table(["Period", "Days", "Active accounts", "Purchase-days per account", "Real spend per purchase-day",
                "Units per purchase-day", "Real spending", "Categories per account"], [
        [l, d, _num(a), _num(f, 1), _money(s, 2), _num(u, 2), _money(r), _num(c, 1)] for l, d, a, f, s, u, r, c in pand
    ]))
    same = con.execute(
        "SELECT comparison, period_label, accounts, purchase_days_per_account, real_spend_per_purchase_day, "
        "units_per_purchase_day, category_diversity, real_spending_per_account FROM mart.pandemic_same_accounts "
        "ORDER BY comparison_order, period_start"
    ).fetchall()
    add("\n**Same accounts.** Each pair of consecutive periods restricted to the accounts active in both, so the change "
        "is not partly a change in who is in the sample:\n")
    add(_table(["Comparison", "Period", "Accounts", "Purchase-days per account", "Real spend per purchase-day",
                "Units per purchase-day", "Categories per account", "Real spending per account"], [
        [c, l, _num(a), _num(f, 1), _money(sp, 2), _num(u, 2), _num(d, 1), _money(r)]
        for c, l, a, f, sp, u, d, r in same
    ], "llrrrrrr"))
    shares = con.execute(
        "SELECT department, LIST(spending_share ORDER BY period_start) FROM mart.pandemic_department_share "
        "GROUP BY 1 ORDER BY MAX(spending_share) DESC LIMIT 8"
    ).fetchall()
    add("\nShare of spending by department (largest eight):\n")
    add(_table(["Department"] + [p[0] for p in pand], [
        [d] + [f"{100 * x:.1f}%" for x in s] for d, s in shares
    ]))
    add("")

    add("## 9. Automated checks\n")
    add(_table(["Check", "Result", "Detail"], [[n, "pass" if p else "**FAIL**", d] for n, p, d in checks], "lll"))
    add("")
    return "\n".join(out)
