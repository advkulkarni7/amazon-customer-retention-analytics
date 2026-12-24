"""Phase 11: campaign economics and experiment design (spec Sections 21-22).

Stage
  campaign_economics  builds the observed simulator inputs (sql/24: control purchase
                      rates by targeting depth from the Phase 9 replenishable backtest,
                      within the experiment's outcome window; spending per category
                      purchase-day), runs the calculator over every depth x discount x
                      assumed effect, the break-even analysis and the experiment sizing;
                      writes the Phase 11 checks and, in real mode, the Excel workbook
                      (recalculated with Excel and compared with Python to the cent),
                      reports/campaign_economics.md and reports/experiment_design.md.

Design (implementation plan, Phase 11; decisions D-055, D-056)
- Observed with no new intervention: control purchase rates and the purchase value.
  Margin, contact cost, discount, redemption and treatment effects are labelled
  assumptions. Simulated results are not realized savings, and a lapse ranking is
  not evidence of campaign responsiveness.
- The experiment is a proposal: no outcome is reported because none exists.
"""

from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any

import numpy as np

from src.calendar_windows import trailing_window
from src.config import PROJECT_ROOT, resolve_path, source_label
from src.context import StageContext, StageError
from src.db import run_sql_file, sql_literal, sql_params
from src.economics import (
    Scenario, break_even_rate, contribution_moments, evaluate, minimum_detectable_lift, power_proportions,
    sample_size_means, sample_size_proportions,
)
from src.modeling import interval
from src.predictive import write_table

REPORT_PATH = PROJECT_ROOT / "reports" / "campaign_economics.md"
DESIGN_PATH = PROJECT_ROOT / "reports" / "experiment_design.md"
REVIEW_DIR = PROJECT_ROOT / "data" / "processed" / "phase11"
PHASE9_SET = {"replenishable": "replenishable (frozen typology)"}
OUTPUTS = ["control_purchases", "treatment_purchases", "incremental_purchases", "incremental_spending",
           "contribution_before_costs", "coupon_cost", "contact_cost_total", "net_contribution", "roi",
           "break_even_rate", "break_even_lift"]
PER_1000 = ["incremental_purchases", "contribution_before_costs", "coupon_cost", "contact_cost_total", "net_contribution"]
SCHEMAS: dict[str, list[tuple[str, str]]] = {
    "mart.economics_inputs": [("kind", "VARCHAR"), ("name", "VARCHAR"), ("value", "DOUBLE"), ("unit", "VARCHAR"),
                              ("note", "VARCHAR")],
    "mart.economics_scenarios": [("scenario_order", "INTEGER"), ("scenario", "VARCHAR"), ("accounts", "DOUBLE"),
                                 ("contact_cost", "DOUBLE"), ("purchase_value", "DOUBLE"), ("margin", "DOUBLE"),
                                 ("discount", "DOUBLE"), ("redemption", "DOUBLE"), ("control_rate", "DOUBLE"),
                                 ("treatment_rate", "DOUBLE")] + [(k, "DOUBLE") for k in OUTPUTS],
    "mart.economics_sensitivity": [("discount", "DOUBLE"), ("depth", "DOUBLE"), ("accounts", "BIGINT"),
                                   ("control_rate", "DOUBLE"), ("assumed_effect", "DOUBLE"), ("treatment_rate", "DOUBLE")]
                                  + [(k, "DOUBLE") for k in OUTPUTS]
                                  + [(f"{k}_per_1000_accounts", "DOUBLE") for k in PER_1000]
                                  + [("coupon_cost_per_incremental_purchase", "DOUBLE")],
    "mart.economics_break_even": [("depth", "DOUBLE"), ("accounts", "BIGINT"), ("control_rate", "DOUBLE"),
                                  ("discount", "DOUBLE"), ("break_even_rate", "DOUBLE"), ("break_even_lift", "DOUBLE"),
                                  ("discount_share_of_unit_contribution", "DOUBLE")],
    "mart.experiment_sizing": [("sizing_order", "INTEGER"), ("sizing", "VARCHAR"), ("outcome", "VARCHAR"),
                               ("alpha", "DOUBLE"), ("power", "DOUBLE"), ("rate_1", "DOUBLE"), ("rate_2", "DOUBLE"),
                               ("difference", "DOUBLE"), ("accounts_per_arm_exact", "DOUBLE"),
                               ("accounts_per_arm", "BIGINT"), ("arms", "INTEGER"), ("accounts_all_arms", "BIGINT"),
                               ("note", "VARCHAR")],
    "mart.experiment_detectable_effects": [("arm_size_label", "VARCHAR"), ("accounts_per_arm", "DOUBLE"),
                                           ("alpha", "DOUBLE"), ("control_rate", "DOUBLE"),
                                           ("detectable_rate_lift", "DOUBLE"),
                                           ("detectable_contribution_difference", "DOUBLE")],
}
REVIEW_TABLES = [t.split(".")[1] for t in SCHEMAS] + ["economics_control_rates", "economics_purchase_value"]


# --------------------------------------------------------------------------
# Stage
# --------------------------------------------------------------------------

def campaign_economics(ctx: StageContext) -> None:
    con, cfg = ctx.con, ctx.cfg
    e = cfg["economics"]
    tables = {f"{s}.{t}" for s, t in con.execute("SELECT table_schema, table_name FROM information_schema.tables").fetchall()}
    for needed in ("model.relationship_predictions", "model.relationship_features", "core.category_types"):
        if needed not in tables:
            raise StageError(f"{needed} does not exist; run predictive_targeting first")
    snapshot = cfg["modeling"]["evaluation_snapshot"]
    months = int(e["purchase_value_window_months"])
    value_start, _ = trailing_window(snapshot, months)
    run_sql_file(con, resolve_path(cfg, "sql_dir") / "24_campaign_economics.sql", {
        **sql_params(cfg),
        "evaluation_snapshot": snapshot.isoformat(),
        "outcome_window_days": str(int(e["outcome_window_days"])),
        "targeting_model": str(e["targeting_model"]).replace("'", "''"),
        "targeting_category_type": str(e["targeting_category_type"]).replace("'", "''"),
        "value_start": value_start.isoformat(),
        "depths": "[" + ", ".join(repr(float(d)) for d in e["depths"]) + "]",
    })
    add_control_rate_intervals(con, cfg)
    inputs = observed_inputs(con)
    results = compute(cfg, inputs)
    for name, schema in SCHEMAS.items():
        write_table(con, name, schema, results[name])
    for d in inputs["depths"]:
        ctx.log(f"  depth {d['depth']:.0%}: {d['accounts']:,} accounts, observed {e['outcome_window_days']}-day "
                f"control rate {_p(d['control_rate'], 2)}")
    if inputs["value"]:
        ctx.log(f"  purchase value ${inputs['value']['mean_spending']:.2f} per category purchase-day "
                f"(median ${inputs['value']['median_spending']:.2f})")

    workbook_result = None
    if ctx.is_real:
        workbook_result = write_workbook(ctx, inputs, results)
    checks = economics_checks(ctx, inputs, results, workbook_result)
    con.execute("DELETE FROM meta.analysis_checks WHERE run_id = ? AND phase = 11", [ctx.run_id])
    con.executemany("INSERT INTO meta.analysis_checks VALUES (?, 11, ?, ?, ?)",
                    [[ctx.run_id, n, bool(p), d] for n, p, d in checks])
    for name, passed, detail in checks:
        ctx.log(f"  [{'pass' if passed else 'FAIL'}] {name}: {detail}")
    failed = [n for n, p, _ in checks if not p]
    if failed:
        raise StageError(f"Phase 11 checks failed: {', '.join(failed)}")

    if ctx.is_real:
        REPORT_PATH.write_text(render_report(ctx, inputs, checks, workbook_result), encoding="utf-8")
        DESIGN_PATH.write_text(render_design(ctx, inputs), encoding="utf-8")
        REVIEW_DIR.mkdir(parents=True, exist_ok=True)
        source, status = cfg["sources"]["analysis_source"], cfg["sources"]["analysis_source_status"]
        for table in REVIEW_TABLES:
            con.execute(
                f"COPY (SELECT {sql_literal(source)} AS analysis_source, {sql_literal(status)} AS source_status, * "
                f"FROM mart.{table}) TO '{(REVIEW_DIR / f'{table}.csv').as_posix()}' (HEADER)")
        ctx.log("  wrote reports/campaign_economics.md, reports/experiment_design.md, the workbook and "
                "data/processed/phase11/")


def add_control_rate_intervals(con, cfg: dict) -> None:
    """Bootstrap intervals for each depth's control rate: resample the targeted accounts with replacement (each account
    is one row: one selected category), 2,000 times with the project seed."""
    returned = np.array([r[0] for r in con.execute(
        "SELECT returned_in_window::INT FROM model.economics_ranking ORDER BY lapse_rank").fetchall()], dtype=float)
    con.execute("ALTER TABLE mart.economics_control_rates ADD COLUMN IF NOT EXISTS ci_low DOUBLE")
    con.execute("ALTER TABLE mart.economics_control_rates ADD COLUMN IF NOT EXISTS ci_high DOUBLE")
    rng = np.random.default_rng(int(cfg["modeling"]["random_seed"]))
    resamples = int(cfg["modeling"]["bootstrap_resamples"])
    for depth, accounts in con.execute("SELECT depth, accounts FROM mart.economics_control_rates ORDER BY depth").fetchall():
        n = int(accounts)
        if n == 0 or n > len(returned):
            continue
        draws = returned[:n][rng.integers(0, n, (resamples, n))].mean(axis=1)
        low, high = interval(list(draws))
        con.execute("UPDATE mart.economics_control_rates SET ci_low = ?, ci_high = ? WHERE depth = ?", [low, high, depth])


def observed_inputs(con) -> dict[str, Any]:
    cols = ["depth", "candidate_accounts", "accounts", "returned_in_window", "control_rate", "added_accounts",
            "added_accounts_rate", "return_rate_12m", "mean_predicted_return_12m", "outcome_window_days", "ci_low",
            "ci_high"]
    depths = []
    for r in con.execute(f"SELECT {', '.join(cols)} FROM mart.economics_control_rates ORDER BY depth").fetchall():
        d = dict(zip(cols, r))
        d["depth"] = float(d["depth"])
        depths.append(d)
    vcols = ["category_type", "window_start", "window_end", "purchase_days", "accounts", "mean_spending", "sd_spending",
             "median_spending"]
    v = con.execute(f"SELECT {', '.join(vcols)} FROM mart.economics_purchase_value").fetchone()
    value = dict(zip(vcols, v)) if v and v[3] else None
    return {"depths": [d for d in depths if d["accounts"]], "value": value}


def compute(cfg: dict, inputs: dict) -> dict[str, list]:
    """Every simulator, break-even and sizing result (pure; no database access)."""
    e = cfg["economics"]
    a, x = e["assumptions"], e["experiment"]
    c, m, r = float(a["contact_cost"]), float(a["contribution_margin"]), float(a["redemption_rate"])
    out: dict[str, list] = {name: [] for name in SCHEMAS}

    for i, t in enumerate(e["test_scenarios"], start=1):
        s = Scenario(*(float(t[k]) for k in ("accounts", "contact_cost", "purchase_value", "margin", "discount",
                                             "redemption", "control_rate", "treatment_rate")))
        o = evaluate(s)
        out["mart.economics_scenarios"].append((i, t["name"], s.accounts, s.contact_cost, s.purchase_value, s.margin,
                                                s.discount, s.redemption, s.control_rate, s.treatment_rate,
                                                *[o[k] for k in OUTPUTS]))

    value = inputs["value"]
    depths = inputs["depths"]
    obs = out["mart.economics_inputs"]
    window = int(e["outcome_window_days"])
    if value:
        obs += [("observed", "purchase value: mean spending per category purchase-day", value["mean_spending"], "$",
                 f"{value['category_type']} categories, {value['window_start']} to {value['window_end']}"),
                ("observed", "purchase value: standard deviation", value["sd_spending"], "$", ""),
                ("observed", "purchase value: median", value["median_spending"], "$", "context only"),
                ("observed", "purchase-days behind the purchase value", value["purchase_days"], "purchase-days", "")]
    for d in depths:
        obs.append(("observed", f"control purchase rate, top {d['depth']:.0%} of accounts", d["control_rate"], "share",
                    f"{d['accounts']} of {d['candidate_accounts']} accounts; return within {window} days"))
    obs += [("assumption", "contact cost per account", c, "$", "owner's worked example"),
            ("assumption", "contribution margin", m, "share", "owner's worked example"),
            ("assumption", "coupon redemption rate", r, "share", "owner's worked example")]
    obs += [("assumption", f"discount per coupon ({i})", float(d), "$", "") for i, d in enumerate(a["discounts"], 1)]
    obs += [("assumption", f"treatment effect ({i})", float(t), "absolute rate", "")
            for i, t in enumerate(a["treatment_effects"], 1)]

    if value:
        v = float(value["mean_spending"])
        for disc in a["discounts"]:
            for d in depths:
                for eff in a["treatment_effects"]:
                    s = Scenario(float(d["accounts"]), c, v, m, float(disc), r, d["control_rate"], d["control_rate"] + eff)
                    o = evaluate(s)
                    out["mart.economics_sensitivity"].append((
                        float(disc), d["depth"], d["accounts"], d["control_rate"], float(eff), s.treatment_rate,
                        *[o[k] for k in OUTPUTS], *[1000 * o[k] / s.accounts for k in PER_1000],
                        o["coupon_cost"] / o["incremental_purchases"] if o["incremental_purchases"] else None))
                be = break_even_rate(d["control_rate"], v, m, float(disc), r, c)
                out["mart.economics_break_even"].append((
                    d["depth"], d["accounts"], d["control_rate"], float(disc), be,
                    None if be is None else be - d["control_rate"], r * float(disc) / (v * m)))

    alpha, power, arms = float(x["alpha"]), float(x["power"]), int(x["arms"])
    sizing = out["mart.experiment_sizing"]
    p1, p2 = (float(v) for v in x["reference_rates"])
    exact, n = sample_size_proportions(p1, p2, alpha, power)
    sizing.append((1, "owner's reference rates", "purchase rate", alpha, power, p1, p2, p2 - p1, exact, n, arms,
                   n * arms, "pooled variance under the null; rounded up to whole accounts"))
    design = next((d for d in depths if abs(d["depth"] - float(x["design_depth"])) < 1e-9), None)
    if design and value:
        q1 = design["control_rate"]
        q2 = q1 + float(x["assumed_lift"])
        exact, n = sample_size_proportions(q1, q2, alpha, power)
        sizing.append((2, f"observed control rate at the top {design['depth']:.0%}", "purchase rate", alpha, power, q1, q2,
                       q2 - q1, exact, n, arms, n * arms, f"{window}-day observed rate; assumed lift"))
        k = int(x["secondary_comparisons"])
        exact, n = sample_size_proportions(q1, q2, alpha / k, power)
        sizing.append((3, "secondary comparison at the first Holm step", "purchase rate", alpha / k, power, q1, q2,
                       q2 - q1, exact, n, arms, n * arms, f"alpha / {k}"))
        v, sd = float(value["mean_spending"]), float(value["sd_spending"])
        mb, vb = contribution_moments(q1, v, sd, m, 0.0, r, c)
        mc, vc = contribution_moments(q2, v, sd, m, float(x["discount"]), r, c)
        exact, n = sample_size_means(mc - mb, vb, vc, alpha, power)
        sizing.append((4, "contribution per randomized account, C vs B", "contribution ($ per account)", alpha, power,
                       q1, q2, mc - mb, exact, n, arms, n * arms,
                       f"observed spending mean and SD; margin {m:.0%}; C discount ${float(x['discount']):.2f}"))
        reference_n = sizing[0][9]
        for label, per_arm in ((f"owner's reference size ({reference_n:,} per arm)", reference_n),
                               (f"all {design['candidate_accounts']:,} panel candidates in {arms} arms",
                                design["candidate_accounts"] / arms)):
            za, zb = _z(alpha, power)
            out["mart.experiment_detectable_effects"].append((
                label, per_arm, alpha, q1, minimum_detectable_lift(q1, per_arm, alpha, power),
                (za + zb) * math.sqrt((vb + vc) / per_arm)))
    return out


def _z(alpha: float, power: float) -> tuple[float, float]:
    from scipy.stats import norm
    return float(norm.ppf(1 - alpha / 2)), float(norm.ppf(power))


# --------------------------------------------------------------------------
# Workbook
# --------------------------------------------------------------------------

def write_workbook(ctx: StageContext, inputs: dict, results: dict) -> dict | None:
    from src.economics_workbook import build_workbook, compare_with_python, recalculate_with_excel
    cfg = ctx.cfg
    e = cfg["economics"]
    value = inputs["value"]
    if not value or not inputs["depths"]:
        return None
    path = PROJECT_ROOT / e["workbook"]
    a, x = e["assumptions"], e["experiment"]
    scen_cols = [col for col, _ in SCHEMAS["mart.economics_scenarios"]]
    scenarios = []
    for row in results["mart.economics_scenarios"]:
        d = dict(zip(scen_cols, row))
        scenarios.append({"name": d["scenario"], **{k: d[k] for k in ("accounts", "contact_cost", "purchase_value",
                                                                       "margin", "discount", "redemption",
                                                                       "control_rate", "treatment_rate")},
                          "outputs": {k: d[k] for k in OUTPUTS}})
    sens_cols = [col for col, _ in SCHEMAS["mart.economics_sensitivity"]]
    sensitivity = [{"discount": d["discount"], "depth": d["depth"], "effect": d["assumed_effect"],
                    "outputs": {**{k: d[k] for k in OUTPUTS},
                                "net_contribution_per_1000_accounts": d["net_contribution_per_1000_accounts"]}}
                   for d in (dict(zip(sens_cols, row)) for row in results["mart.economics_sensitivity"])]
    be_cols = [col for col, _ in SCHEMAS["mart.economics_break_even"]]
    break_even = [dict(zip(be_cols, row)) for row in results["mart.economics_break_even"]]
    sz = {row[0]: row for row in results["mart.experiment_sizing"]}
    sizing = {"reference_exact": sz[1][8], "reference_per_arm": sz[1][9], "reference_total": sz[1][11],
              "panel_p1": sz[2][5], "panel_per_arm": sz[2][9], "panel_holm_per_arm": sz[3][9],
              "contribution_delta": sz[4][7], "contribution_per_arm": sz[4][9]}
    observed = {
        "mean_spending": float(value["mean_spending"]), "sd_spending": float(value["sd_spending"]),
        "median_spending": float(value["median_spending"]), "outcome_window_days": int(e["outcome_window_days"]),
        "candidate_accounts": int(inputs["depths"][0]["candidate_accounts"]),
        "value_note": f"Spending per customer-category purchase-day in {value['category_type']} categories, "
                      f"{value['window_start']} to {value['window_end']} ({value['purchase_days']:,} purchase-days).",
        "candidate_note": "Accounts with an inactive (90+ days) replenishable category at the 2021-10-31 snapshot; "
                          "each account's category least likely to return, ranked by the extended-history model.",
    }
    checks = build_workbook(
        path, label=f"{source_label(cfg)} Run {ctx.run_id}.", assumptions=a, observed=observed,
        depths=inputs["depths"], scenarios=scenarios, sensitivity=sensitivity, break_even=break_even,
        curve_effects=[float(t) for t in a["treatment_effects"]], curve_discount=float(x["discount"]),
        discounts=[float(d) for d in a["discounts"]], experiment=x, sizing=sizing)
    ok, message = recalculate_with_excel(path)
    result = {"path": path, "recalculated": ok, "message": message, "outputs": len(checks)}
    if ok:
        compared, differences, summary = compare_with_python(path, checks)
        result.update(compared=compared, differences=differences, summary=summary)
    ctx.log(f"  workbook {e['workbook']}: {message}")
    return result


# --------------------------------------------------------------------------
# Checks
# --------------------------------------------------------------------------

def economics_checks(ctx: StageContext, inputs: dict, results: dict, workbook: dict | None) -> list[tuple[str, bool, str]]:
    con, cfg = ctx.con, ctx.cfg
    e = cfg["economics"]
    a = e["assumptions"]
    checks: list[tuple[str, bool, str]] = []

    phase9 = PHASE9_SET.get(e["targeting_category_type"])
    differ, compared = con.execute(
        "SELECT COUNT(*) FILTER (WHERE r.customer_id IS NULL OR r.picked_category <> s.picked_category "
        "OR r.lapse_rank > s.n), COUNT(*) FROM (SELECT *, COUNT(*) OVER (PARTITION BY volume_label) AS n "
        "FROM model.targeting_selections WHERE label_version = 'analysis' AND category_set = ? AND approach = ?) AS s "
        "LEFT JOIN model.economics_ranking AS r USING (customer_id)", [phase9, e["targeting_model"]]).fetchone()
    checks.append(("targeting depths reproduce the Phase 9 targeting lists", differ == 0,
                   f"{compared:,} listed accounts compared; {differ} differ"))

    minimum = int(cfg["publication"]["min_accounts_per_group"])
    small = [d for d in inputs["depths"] if d["accounts"] < minimum]
    checks.append((f"every reported targeting depth has at least {minimum} accounts", not small,
                   f"{len(inputs['depths'])} depths; smallest {min((d['accounts'] for d in inputs['depths']), default=0):,}"))

    cols = [col for col, _ in SCHEMAS["mart.economics_sensitivity"]]
    rows = [dict(zip(cols, r)) for r in results["mart.economics_sensitivity"]] + \
        [dict(zip([col for col, _ in SCHEMAS["mart.economics_scenarios"]], r)) for r in results["mart.economics_scenarios"]]
    bad = sum(abs(r["contribution_before_costs"] - r["coupon_cost"] - r["contact_cost_total"] - r["net_contribution"]) > 1e-9
              for r in rows)
    checks.append(("net contribution = contribution - coupons - contacts in every scenario", bad == 0,
                   f"{len(rows)} scenarios; {bad} differ"))

    worst = 0.0
    tested = 0
    value = inputs["value"]
    if value:
        v, m, r, c = float(value["mean_spending"]), float(a["contribution_margin"]), float(a["redemption_rate"]), \
            float(a["contact_cost"])
        for row in results["mart.economics_break_even"]:
            depth, accounts, rate, disc, be = row[0], row[1], row[2], row[3], row[4]
            if be is None:
                continue
            o = evaluate(Scenario(float(accounts), c, v, m, disc, r, rate, be))
            worst = max(worst, abs(o["net_contribution"]))
            tested += 1
    for t in e["test_scenarios"]:
        be = break_even_rate(*(float(t[k]) for k in ("control_rate", "purchase_value", "margin", "discount", "redemption",
                                                     "contact_cost")))
        if be is not None:
            o = evaluate(Scenario(*(float(t[k]) for k in ("accounts", "contact_cost", "purchase_value", "margin",
                                                          "discount", "redemption", "control_rate")), be))
            worst = max(worst, abs(o["net_contribution"]))
            tested += 1
    checks.append(("net contribution is zero at every break-even rate", worst < 1e-6,
                   f"{tested} break-even rates; largest |net| ${worst:.2e}"))

    x = e["experiment"]
    failures = 0
    for row in results["mart.experiment_sizing"]:
        if row[2] != "purchase rate":
            continue
        _, _, _, alpha, power, q1, q2, _, _, n, *_ = row
        if not (power_proportions(q1, q2, n, alpha) >= power - 1e-12 > power_proportions(q1, q2, n - 1, alpha)):
            failures += 1
    checks.append(("each purchase-rate sample size reaches the target power and one account fewer does not",
                   failures == 0, f"{sum(1 for r in results['mart.experiment_sizing'] if r[2] == 'purchase rate')} "
                                  f"sizings; {failures} fail (power {float(x['power']):.0%})"))

    if workbook is not None:
        if not workbook["recalculated"]:
            checks.append(("Excel and Python agree to the cent", False, workbook["message"]))
        else:
            diffs = workbook["differences"]
            checks.append(("Excel and Python agree to the cent", not diffs,
                           f"{workbook['compared']:,} outputs compared after Excel recalculated the workbook; "
                           f"{len(diffs)} differ" + (f" (first: {diffs[0]})" if diffs else "")))
    return checks


# --------------------------------------------------------------------------
# Reports
# --------------------------------------------------------------------------

def _p(x: Any, digits: int = 1) -> str:
    return "–" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{100 * float(x):.{digits}f}%"


def _pts(x: Any, digits: int = 2) -> str:
    return "–" if x is None else f"{100 * float(x):+.{digits}f}"


def _usd(x: Any, digits: int = 2) -> str:
    if x is None:
        return "–"
    x = float(x)
    return f"−${abs(x):,.{digits}f}" if x < 0 else f"${x:,.{digits}f}"


def _n(x: Any, digits: int = 0) -> str:
    return "–" if x is None else f"{float(x):,.{digits}f}"


def _pt(x: Any, digits: int = 2) -> str:
    """An absolute change in a rate, in percentage points."""
    if x is None:
        return "–"
    v = 100 * float(x)
    text = f"{v:.{digits}f}".rstrip("0").rstrip(".") if digits == 0 else f"{v:.{digits}f}"
    return f"+{text} {'pt' if abs(v - 1) < 1e-9 else 'pts'}"


def _break_even_text(rate: Any, lift: Any) -> str:
    if rate is None:
        return "none"
    if rate > 1:
        return "unreachable (p_t* > 100%)"
    return _pt(lift)


def _ratio(x: Any) -> str:
    return "–" if x is None else f"{float(x):.2f}".replace("-", "−")


def _table(headers: list[str], rows: list[list[Any]], align: str | None = None) -> str:
    align = align or "l" + "r" * (len(headers) - 1)
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---:" if a == "r" else "---" for a in align) + " |"]
    return "\n".join(lines + ["| " + " | ".join(str(c) for c in row) + " |" for row in rows])


def _fetch(con, table: str, order: str) -> list[dict]:
    cols = [c for c, _ in SCHEMAS[table]]
    return [dict(zip(cols, r)) for r in con.execute(f"SELECT {', '.join(cols)} FROM {table} ORDER BY {order}").fetchall()]


def render_report(ctx: StageContext, inputs: dict, checks: list, workbook: dict | None) -> str:
    con, cfg = ctx.con, ctx.cfg
    e = cfg["economics"]
    a = e["assumptions"]
    window = int(e["outcome_window_days"])
    value = inputs["value"]
    depths = inputs["depths"]
    spec_volumes = [float(v) for v in cfg["modeling"]["targeting_volumes"]]
    out: list[str] = []
    add = out.append
    add("# Campaign economics (Phase 11)\n")
    add(f"> **{source_label(cfg)}**\n>\n> Run `{ctx.run_id}`, generated {datetime.now(timezone.utc):%Y-%m-%d} by "
        "`python run_pipeline.py` (stage `campaign_economics`). Aggregates only. Observed inputs use merged gift-card "
        "labels (D-046).\n")
    add("**Simulated results, not realized savings.** Every financial figure below is what a campaign *would* earn if "
        "the labelled assumptions held. Margin, contact cost, discount, redemption and treatment effect are assumptions; "
        "only the control purchase rate and the purchase value are observed, with no new intervention. A high predicted "
        "lapse probability is not evidence that a reminder or coupon would change behaviour: the experiment design "
        "(`reports/experiment_design.md`) is how the treatment effect would be measured. Money is shown **per 1,000 "
        "targeted accounts**, because totals on a research panel of a few thousand accounts say little about a "
        "retailer's scale.\n")

    be = _fetch(con, "mart.economics_break_even", "discount, depth")
    if be and value:
        unit = float(value["mean_spending"]) * float(a["contribution_margin"])
        add("## 1. Headline: the lift a campaign needs to break even\n")
        add(f"Break-even lift = the increase in the purchase rate, in percentage points, at which the extra contribution "
            f"pays for coupons and contacts. Each extra purchase contributes V·m = ${unit:.2f} (observed purchase value × "
            "assumed margin). Coupons go to every treated purchaser, including those who would have bought anyway, so with "
            "a coupon the break-even lift grows with the control rate. \"Unreachable\" means the break-even rate is above "
            "100%.\n")
        discounts = sorted({b["discount"] for b in be})

        def lift(depth: float, disc: float) -> str:
            b = next(b for b in be if b["discount"] == disc and abs(b["depth"] - depth) < 1e-9)
            return _break_even_text(b["break_even_rate"], b["break_even_lift"])

        shares = {d: next(b["discount_share_of_unit_contribution"] for b in be if b["discount"] == d) for d in discounts}
        add(_table(["Depth", "Observed control rate"]
                   + [("Reminder, no discount" if d == 0 else f"Discount {_usd(d)}") + f" ({_p(shares[d], 0)} of V·m)"
                      for d in discounts],
                   [[f"top {d['depth']:.0%}", _p(d["control_rate"], 2)] + [lift(d["depth"], disc) for disc in discounts]
                    for d in depths]))
        add("")

    add(f"## 2. Observed inputs (no new intervention; {window}-day outcome window)\n")
    if depths:
        cand = depths[0]["candidate_accounts"]
        add(f"**Control purchase rate by targeting depth.** The Phase 9 replenishable backtest at "
            f"{cfg['modeling']['evaluation_snapshot']}: {cand:,} accounts with an inactive (90+ days) replenishable "
            "category; each account's category it is least likely to return to (extended-history model), accounts "
            f"ranked from least to most likely to return. The control rate is the share that bought in that category "
            f"within {window} days after the snapshot, the same window as the experiment's outcome. Intervals: 95% "
            f"bootstrap ({int(cfg['modeling']['bootstrap_resamples']):,} resamples of the targeted accounts). The "
            f"{', '.join(f'{d:.0%}' for d in spec_volumes)} depths are the specification's volumes; 50% and 100% show "
            "the deep end.\n")
        add(_table(["Depth", "Accounts targeted", f"Purchases within {window} days", "Control rate (95% CI)",
                    "Rate among accounts added", "12-month return rate (context)"],
                   [[f"top {d['depth']:.0%}", _n(d["accounts"]), _n(d["returned_in_window"]),
                     f"{_p(d['control_rate'], 2)} ({_p(d['ci_low'], 1)}–{_p(d['ci_high'], 1)})",
                     _p(d["added_accounts_rate"], 2), _p(d["return_rate_12m"], 1)] for d in depths]))
        add("")
        spec = [d for d in depths if any(abs(d["depth"] - v) < 1e-9 for v in spec_volumes)]
        if spec:
            overlap = max(d["ci_low"] for d in spec) <= min(d["ci_high"] for d in spec)
            add(f"**Within {spec[0]['depth']:.0%}–{spec[-1]['depth']:.0%} the pattern is inconclusive.** The rates rest on "
                + ", ".join(f"{d['returned_in_window']:,}" for d in spec) + " purchases among "
                + ", ".join(f"{d['accounts']:,}" for d in spec) + " accounts"
                + (", and their intervals overlap, so the differences between them are noise." if overlap
                   else "; their intervals do not all overlap, but counts this small make any difference fragile.")
                + " The calculator uses each depth's observed rate as it stands.\n")
    if value:
        add(f"**Purchase value:** ${float(value['mean_spending']):.2f} mean spending per customer-category purchase-day in "
            f"{value['category_type']} categories from {value['window_start']} to {value['window_end']} "
            f"({value['purchase_days']:,} purchase-days by {value['accounts']:,} accounts; median "
            f"${float(value['median_spending']):.2f}, standard deviation ${float(value['sd_spending']):.2f}). Nominal "
            "dollars of that period.\n")
    add(f"**Assumptions (labelled):** contact cost ${float(a['contact_cost']):.2f} per account, margin "
        f"{float(a['contribution_margin']):.0%}, redemption {float(a['redemption_rate']):.0%} (all from the owner's "
        f"worked example); discounts {', '.join(_usd(d) for d in a['discounts'])} per coupon ($0 = a reminder without a "
        f"discount); treatment effects {', '.join(_pt(t, 0) for t in a['treatment_effects'])} in the purchase rate.\n")

    sens = _fetch(con, "mart.economics_sensitivity", "discount, depth, assumed_effect")
    if sens:
        add("## 3. Net incremental contribution per 1,000 targeted accounts\n")
        add("Rows are targeting depths; columns are assumed treatment effects; each depth uses its observed control rate. "
            "Per 1,000 accounts the figures scale to any campaign size under the same rates and assumptions.\n")
        effects = sorted({s["assumed_effect"] for s in sens})
        for disc in sorted({s["discount"] for s in sens}):
            add(f"**{'Reminder without a discount' if disc == 0 else f'Discount {_usd(disc)}'}**\n")
            body = []
            for d in depths:
                cells = []
                for eff in effects:
                    row = next(s for s in sens if s["discount"] == disc and abs(s["depth"] - d["depth"]) < 1e-9
                               and s["assumed_effect"] == eff)
                    cells.append(_usd(row["net_contribution_per_1000_accounts"], 0))
                body.append([f"top {d['depth']:.0%}"] + cells)
            add(_table(["Depth"] + [f"Effect {_pt(eff, 0)}" for eff in effects], body))
            add("")
        add("Full grid (totals and per 1,000 accounts: incremental purchases, contribution, coupon and contact costs, ROI, "
            f"break-even): `data/processed/phase11/economics_sensitivity.csv` (local) and the workbook `{e['workbook']}`.\n")

    add("## 4. What the results show\n")
    for line in _findings(cfg, inputs, be, sens):
        add(line)
    add("")

    add("## 5. The calculator and test scenarios\n")
    add("For N targeted accounts with control purchase rate p_c and treatment purchase rate p_t, purchase value V, margin "
        "m, discount d, redemption r and contact cost c:\n")
    add("- incremental purchases = N(p_t − p_c); incremental spending = incremental purchases × V; contribution before "
        "costs = incremental spending × m")
    add("- coupon cost = N·p_t·r·d (every treated purchaser who redeems is paid, including those who would have bought "
        "anyway); contact cost = N·c")
    add("- net incremental contribution = contribution before costs − coupon cost − contact cost; marketing ROI = net ÷ "
        "(coupon + contact cost)")
    add("- break-even treatment rate p_t* = (p_c·V·m + c) ÷ (V·m − r·d), none when V·m ≤ r·d; break-even lift = p_t* − p_c\n")
    scen = _fetch(con, "mart.economics_scenarios", "scenario_order")
    add("Test scenarios (inputs in `config.yaml`; the first is the owner's worked example; totals, since each scenario "
        "states its own N):\n")
    add(_table(["Scenario", "N", "c", "V", "m", "d", "r", "p_c → p_t", "Purchases (control → treated)",
                "Incremental purchases", "Incremental spending", "Contribution before costs", "Coupons", "Contact",
                "Net", "ROI", "Break-even p_t"],
               [[s["scenario"], _n(s["accounts"]), _usd(s["contact_cost"]), _usd(s["purchase_value"]), _p(s["margin"], 0),
                 _usd(s["discount"]), _p(s["redemption"], 0), f"{_p(s['control_rate'])} → {_p(s['treatment_rate'])}",
                 f"{_n(s['control_purchases'])} → {_n(s['treatment_purchases'])}", _n(s["incremental_purchases"]),
                 _usd(s["incremental_spending"]), _usd(s["contribution_before_costs"]), _usd(s["coupon_cost"]),
                 _usd(s["contact_cost_total"]), _usd(s["net_contribution"]), _ratio(s["roi"]),
                 "none" if s["break_even_rate"] is None else _p(s["break_even_rate"], 2)] for s in scen],
               "lrrrrrrlrrrrrrrrr"))
    add("")

    add("## 6. Excel workbook\n")
    if workbook is None:
        add("Not written (no observed inputs).\n")
    else:
        add(f"`{e['workbook']}`: inputs (assumptions in blue on yellow, observed inputs in green), the test scenarios, "
            "the full sensitivity grid with money per 1,000 targeted accounts, the profit curve per 1,000 accounts with a "
            "chart, break-even and the experiment sizing, all as live formulas, plus a cross-check sheet against the "
            "Python values. "
            + (f"Excel recalculated the workbook and all {workbook['compared']:,} outputs agree with Python (money to the "
               f"cent; rates to 1e-9; sample sizes exactly). The workbook's own cross-check reads: "
               f"\"{workbook['summary']}\"." if workbook.get("recalculated") and not workbook.get("differences")
               else f"Agreement not confirmed: {workbook.get('message')}") + "\n")

    add("## 7. Phase 11 checks\n")
    add(_table(["Check", "Result", "Detail"], [[n, "pass" if p else "FAIL", d] for n, p, d in checks], "lll"))
    add("\nNot claimed: any realized saving, any causal effect of a reminder or a coupon, or that the panel's rates hold "
        "for a retailer's full customer base.\n")
    return "\n".join(out) + "\n"


def _findings(cfg: dict, inputs: dict, be: list[dict], sens: list[dict]) -> list[str]:
    e = cfg["economics"]
    a, x = e["assumptions"], e["experiment"]
    lines: list[str] = []
    depths, value = inputs["depths"], inputs["value"]
    if not depths or not value:
        return lines
    unit = float(value["mean_spending"]) * float(a["contribution_margin"])
    spec_volumes = [float(v) for v in cfg["modeling"]["targeting_volumes"]]
    spec = [b for b in be if any(abs(b["depth"] - v) < 1e-9 for v in spec_volumes)]
    for disc in sorted({b["discount"] for b in be}):
        rows = [b for b in spec if b["discount"] == disc] or [b for b in be if b["discount"] == disc]
        share = rows[0]["discount_share_of_unit_contribution"]
        name = "A reminder without a discount" if disc == 0 else f"A {_usd(disc)} coupon"
        if all(b["break_even_rate"] is None or b["break_even_rate"] > 1 for b in rows):
            lines.append(f"- **{name}** takes {_p(share, 0)} of the ${unit:.2f} contribution of each purchase at the "
                         "observed purchase value, so no achievable lift breaks even.")
            continue
        lifts = [b["break_even_lift"] for b in rows]
        if max(lifts) - min(lifts) < 1e-9:
            lines.append(f"- **{name}** needs a lift of {_pt(lifts[0])} to break even at every depth: with no coupon, the "
                         "lift only has to pay for contacts (contact cost ÷ contribution per purchase).")
            continue
        lines.append(f"- **{name}** needs a lift of {_pt(min(lifts))} to {_pt(max(lifts))} at the "
                     f"{', '.join(f'{v:.0%}' for v in spec_volumes)} depths: the coupon takes {_p(share, 0)} of each "
                     f"purchase's ${unit:.2f} contribution and is also paid to accounts that would have bought anyway.")
    spec_depths = [d for d in depths if any(abs(d["depth"] - v) < 1e-9 for v in spec_volumes)]
    if spec_depths:
        lines.append(f"- **Control rates within the specification's volumes are inconclusive:** "
                     + "; ".join(f"{_p(d['control_rate'], 1)} at the top {d['depth']:.0%} ({d['returned_in_window']:,} of "
                                 f"{d['accounts']:,} accounts)" for d in spec_depths)
                     + ". Counts this small cannot show whether the rate changes between these depths.")
    if sens:
        ref_depth = float(x["design_depth"])
        eff = float(x["assumed_lift"])
        ref = [s for s in sens if abs(s["depth"] - ref_depth) < 1e-9 and s["assumed_effect"] == eff]
        if ref:
            def offer(discount: float) -> str:
                return "reminder only" if discount == 0 else f"{_usd(discount)} coupon"

            lines.append(f"- **Per 1,000 accounts at the top {ref_depth:.0%}, assumed effect {_pt(eff, 0)}:** "
                         + "; ".join(f"{offer(r['discount'])} {_usd(r['net_contribution_per_1000_accounts'], 0)}"
                                     for r in ref) + " net incremental contribution.")
    scen = e["test_scenarios"][0]
    be0 = break_even_rate(*(float(scen[k]) for k in ("control_rate", "purchase_value", "margin", "discount", "redemption",
                                                     "contact_cost")))
    if be0 is not None:
        treated = float(scen["accounts"]) * float(scen["treatment_rate"])
        extra = treated - float(scen["accounts"]) * float(scen["control_rate"])
        lines.append(f"- **The owner's worked example loses money** because its coupons go to all {treated:,.0f} treated "
                     f"purchasers, not only the {extra:,.0f} extra ones: it breaks even at a treatment rate of "
                     f"{_p(be0, 2)}, against the assumed {_p(float(scen['treatment_rate']), 0)}.")
    return lines


def render_design(ctx: StageContext, inputs: dict) -> str:
    con, cfg = ctx.con, ctx.cfg
    e = cfg["economics"]
    x = e["experiment"]
    window = int(e["outcome_window_days"])
    sizing = _fetch(con, "mart.experiment_sizing", "sizing_order")
    mde = _fetch(con, "mart.experiment_detectable_effects", "accounts_per_arm DESC")
    out: list[str] = []
    add = out.append
    add("# Experiment design: win-back reminder and discount test (proposal)\n")
    add(f"> **{source_label(cfg)}**\n>\n> Run `{ctx.run_id}`, generated {datetime.now(timezone.utc):%Y-%m-%d}. "
        "**A proposal, not a result:** no experiment has been run and no outcome is reported. The panel supplies only "
        "planning inputs (observed control rates and purchase values); the treatment effects are assumptions the test "
        "would measure.\n")
    add("## 1. Question\n")
    add("Does a personalized reminder with a discount earn more contribution per customer than the same reminder "
        "without one, among accounts that have stopped buying a replenishable category? Secondary: does a reminder "
        "alone, or with a discount, beat business as usual?\n")
    add("## 2. Arms and primary comparison\n")
    add("- **A: business as usual** (control; no win-back message).")
    add("- **B: personalized reminder** for the selected category, without a discount.")
    add("- **C: personalized reminder with a discount** on the selected category.")
    add("- **Primary comparison: C vs B.** It isolates the discount, the costly part. **Primary outcome: incremental "
        "contribution per randomized customer** (margin on purchases in the outcome window, minus redeemed discounts "
        "and contact costs), averaged over everyone randomized.\n")
    add("## 3. Eligibility and the selected category\n")
    add("- Accounts with at least one replenishable category (frozen typology) last bought 90 or more days before the "
        "campaign date, in categories with at least 100 shoppers in the prior 12 months (the Phase 6 and 9 rules).")
    add(f"- **One selected category per account**, fixed before randomization: the eligible category the "
        f"{e['targeting_model'].replace('_', '-')} model rates least likely to return (Phase 9), so every arm is "
        "defined on the same category.")
    add("- Exclusions (contact suppression): accounts that opted out of marketing, accounts contacted by any campaign in "
        "the previous 30 days, accounts with an open service complaint, and employees and test accounts.\n")
    add("## 4. Randomization and stratification\n")
    add("- Customer-level randomization, equal allocation to A, B and C, with a fixed, logged seed.")
    add("- Stratified by model-score band (deciles of predicted return probability) and by the selected category's "
        "department, so arms are balanced on the targeting score and the product mix. Survey answers are never used.")
    add("- Randomization happens after eligibility and category selection; assignment is final (no re-randomization).\n")
    add("## 5. Timing and contact rules\n")
    add(f"- One message at the campaign start; outcomes counted for {window} days, the window used for the observed "
        "control rates. The discount expires at the end of the window.")
    add("- Avoid launching within two weeks of Prime Day, Prime Early Access or the November–December peak, or stratify by "
        "launch date if several waves run: the backtest window (November–December 2021) included the holidays.")
    add("- No other marketing about the selected category to any arm during the window; global frequency caps apply "
        "equally to all arms.\n")
    add("## 6. Outcomes\n")
    add("- **Primary:** contribution per randomized customer over the window (C vs B).")
    add("- **Conversion:** purchase in the selected category within the window.")
    add("- **Purchasing:** spending and purchase-days in the selected category; purchases in other categories (to detect "
        "substitution); discount redemption.")
    add("- **Guardrails (customer experience):** unsubscribe and complaint rates, returns of discounted items, "
        "customer-service contacts. A guardrail worse than control by a pre-set margin stops the arm.")
    add("- **Longer-term effects:** purchase-days and spending in the selected category at 6 and 12 months, full-price "
        "repurchase after the discount (coupon dependence), and continued inactivity, with a long-term holdout from A.\n")
    add("## 7. Analysis plan\n")
    add("- **Intent to treat:** every randomized account is analysed in its assigned arm, whether or not the message "
        "was delivered or opened; contribution per randomized customer is the mean over all of them.")
    add("- Differences in means with 95% intervals (unequal variances); conversion as a difference in proportions. "
        "Covariate adjustment for the stratification variables only, specified in advance.")
    add(f"- **Multiple testing:** the primary comparison (C vs B) is tested at α = {float(x['alpha']):.2f}. The "
        f"{int(x['secondary_comparisons'])} secondary comparisons (B vs A, C vs A) use the Holm correction at the same "
        "family level; conversion, purchasing and guardrail outcomes are reported with intervals as supporting evidence.")
    add("- Pre-registration of the outcomes, window, exclusions and analysis before launch.\n")

    add("## 8. Sample size, power and minimum detectable effect\n")
    add(f"Two-sided α = {float(x['alpha']):.2f}, power {float(x['power']):.0%}; two-proportion sizes use the pooled "
        "variance under the null and no continuity correction, rounded up to whole accounts.\n")
    add(_table(["Sizing", "Outcome", "Rates or difference", "α", "Accounts per arm", f"All {int(x['arms'])} arms", "Note"],
               [[s["sizing"], s["outcome"],
                 (f"{_p(s['rate_1'], 2)} vs {_p(s['rate_2'], 2)}" if s["outcome"] == "purchase rate"
                  else f"{_usd(s['difference'], 4)} per account"), f"{s['alpha']:.3f}",
                 f"{_n(s['accounts_per_arm'])} ({s['accounts_per_arm_exact']:,.1f} exact)", _n(s["accounts_all_arms"]),
                 s["note"]] for s in sizing], "llllrrl"))
    add("")
    ref = next((s for s in sizing if s["sizing_order"] == 1), None)
    if ref:
        add(f"The owner's reference (10% vs 12%) needs {ref['accounts_per_arm_exact']:,.1f} accounts per arm, so "
            f"{ref['accounts_per_arm']:,} rounded up and {ref['accounts_all_arms']:,} for three equal arms.\n")
    contrib = next((s for s in sizing if s["sizing_order"] == 4), None)
    if contrib:
        add(f"**The primary outcome is hard to power.** Under the planning assumptions (B's purchase rate equal to the "
            f"observed control rate, i.e. the reminder alone adds nothing; C {_pt(x['assumed_lift'], 0)} above B; a "
            f"{_usd(x['discount'])} discount in C), C's extra purchases are almost "
            f"exactly paid for by coupons to all of C's purchasers, so the expected contribution difference is "
            f"{_usd(contrib['difference'], 4)} per account and detecting it would take {contrib['accounts_per_arm']:,} "
            "accounts per arm. That is a planning result in itself: the test can show whether the discount pays, but only "
            "a smaller discount or a larger lift than assumed would produce a difference a feasible test can detect. The "
            "table below gives the differences a test of a given size can detect.\n")
    if mde:
        add(_table(["Arm size", "Accounts per arm", "Control rate", "Detectable lift in purchase rate",
                    "Detectable difference in contribution per account"],
                   [[d["arm_size_label"], _n(d["accounts_per_arm"]), _p(d["control_rate"], 2),
                     _pt(d["detectable_rate_lift"]), _usd(d["detectable_contribution_difference"])] for d in mde],
                   "lrrrr"))
        add("")
        panel = next((d for d in mde if "panel" in d["arm_size_label"]), None)
        if panel:
            add(f"The research panel itself is far too small to run the test ({_n(panel['accounts_per_arm'])} accounts per "
                "arm); the design is meant for a retailer's own eligible customer base, with the panel's rates as "
                "planning inputs only.\n")
    add("## 9. A possible follow-up test\n")
    add("Phase 6 found that most shoppers who return to a category buy a different product from before. A later test "
        "could compare "
        "exact-product reminders with broader category recommendations, using the same design. No claim is made about "
        "which works better without that evidence.\n")
    return "\n".join(out) + "\n"
