"""Phase 11 unit tests: the campaign calculator, break-even formula, experiment sizing and the
Excel workbook (built from synthetic inputs; recalculated with Excel when it is available)."""

import math
import os
import shutil

import numpy as np
import pytest

from src.config import load_config
from src.economics import (
    Scenario, break_even_rate, contribution_moments, evaluate, minimum_detectable_lift, power_proportions,
    sample_size_means, sample_size_proportions, wilson_interval,
)

WORKED = Scenario(accounts=4000, contact_cost=0.05, purchase_value=40, margin=0.30, discount=5, redemption=1.0,
                  control_rate=0.10, treatment_rate=0.12)


def test_calculator_by_hand():
    o = evaluate(WORKED)
    assert o["control_purchases"] == pytest.approx(400) and o["treatment_purchases"] == pytest.approx(480)
    assert o["incremental_spending"] == pytest.approx(80 * 40)
    assert o["contribution_before_costs"] == pytest.approx(80 * 40 * 0.30)
    assert o["coupon_cost"] == pytest.approx(480 * 5)                     # every treated purchaser redeems
    assert o["contact_cost_total"] == pytest.approx(4000 * 0.05)
    assert o["net_contribution"] == pytest.approx(960 - 2400 - 200)
    assert o["roi"] == pytest.approx(-1640 / 2600)


def test_break_even_formula():
    # (p_c V m + c) / (V m - r d) = (0.10 * 12 + 0.05) / (12 - 5)
    assert break_even_rate(0.10, 40, 0.30, 5, 1.0, 0.05) == pytest.approx(1.25 / 7)
    # Incremental contribution is exactly zero at the break-even rate, for any inputs with a break-even.
    rng = np.random.default_rng(1)
    for _ in range(200):
        v, m, d, r, c, pc = rng.uniform(5, 80), rng.uniform(0.1, 0.6), rng.uniform(0, 3), rng.uniform(0, 1), \
            rng.uniform(0, 0.2), rng.uniform(0, 0.3)
        be = break_even_rate(pc, v, m, d, r, c)
        if be is None:
            continue
        o = evaluate(Scenario(1000, c, v, m, d, r, pc, be))
        assert abs(o["net_contribution"]) < 1e-8
    # No break-even when a redeemed coupon costs at least the contribution of a purchase.
    assert break_even_rate(0.04, 15, 0.30, 5, 1.0, 0.05) is None
    assert evaluate(Scenario(1000, 0.05, 15, 0.30, 5, 1.0, 0.04, 0.06))["break_even_lift"] is None
    # Without a coupon the break-even lift is contact cost / contribution per purchase, whatever the control rate.
    for pc in (0.02, 0.10, 0.30):
        assert break_even_rate(pc, 40, 0.30, 0, 1.0, 0.05) - pc == pytest.approx(0.05 / 12)


def test_sample_size_for_two_proportions():
    exact, n = sample_size_proportions(0.10, 0.12, 0.05, 0.80)
    za, zb = 1.959963984540054, 0.8416212335729143
    by_hand = (za * math.sqrt(2 * 0.11 * 0.89) + zb * math.sqrt(0.10 * 0.90 + 0.12 * 0.88)) ** 2 / 0.02 ** 2
    assert exact == pytest.approx(by_hand) and n == math.ceil(by_hand)
    assert power_proportions(0.10, 0.12, n) >= 0.80 > power_proportions(0.10, 0.12, n - 1)
    # A stricter alpha needs more accounts; a larger effect needs fewer.
    assert sample_size_proportions(0.10, 0.12, 0.025)[1] > n > sample_size_proportions(0.10, 0.13)[1]


def test_minimum_detectable_lift_inverts_power():
    lift = minimum_detectable_lift(0.05, 2000)
    assert power_proportions(0.05, 0.05 + lift, 2000) == pytest.approx(0.80, abs=1e-6)
    assert minimum_detectable_lift(0.05, 8000) < lift


def test_contribution_moments_match_simulation():
    rng = np.random.default_rng(7)
    n, rate, mu, sd, m, d, r, c = 400_000, 0.08, 20.0, 15.0, 0.3, 2.0, 0.7, 0.05
    shape, scale = (mu / sd) ** 2, sd ** 2 / mu                     # gamma with the same mean and SD
    spend = rng.gamma(shape, scale, n)
    y = (rng.random(n) < rate) * (spend * m - (rng.random(n) < r) * d) - c
    mean, var = contribution_moments(rate, mu, sd, m, d, r, c)
    assert y.mean() == pytest.approx(mean, abs=0.01) and y.var() == pytest.approx(var, rel=0.02)
    exact, n_arm = sample_size_means(0.10, var, var)
    assert n_arm == math.ceil(exact) and exact == pytest.approx((1.959963984540054 + 0.8416212335729143) ** 2
                                                                * 2 * var / 0.01)


def test_wilson_interval():
    lo, hi = wilson_interval(7, 179)
    assert lo < 7 / 179 < hi and lo == pytest.approx(0.0190, abs=5e-4) and hi == pytest.approx(0.0785, abs=5e-4)
    assert wilson_interval(0, 0) == (None, None)


def _excel_available() -> bool:
    return os.name == "nt" and shutil.which("powershell") is not None and os.environ.get("CI") is None


@pytest.fixture(scope="module")
def workbook(tmp_path_factory):
    from src.economics_workbook import build_workbook
    cfg = load_config()
    e = cfg["economics"]
    a, x = e["assumptions"], e["experiment"]
    observed = {"mean_spending": 18.5, "sd_spending": 14.2, "median_spending": 13.0, "outcome_window_days": 60,
                "candidate_accounts": 2000, "value_note": "synthetic", "candidate_note": "synthetic"}
    depths = [{"depth": d, "accounts": round(d * 2000), "control_rate": rate, "added_accounts_rate": rate}
              for d, rate in zip(e["depths"], [0.03, 0.035, 0.04, 0.05, 0.07])]
    scenarios = []
    for t in e["test_scenarios"]:
        s = Scenario(*(float(t[k]) for k in ("accounts", "contact_cost", "purchase_value", "margin", "discount",
                                             "redemption", "control_rate", "treatment_rate")))
        scenarios.append({**t, "outputs": evaluate(s)})
    sensitivity, break_even = [], []
    for disc in a["discounts"]:
        for d in depths:
            for eff in a["treatment_effects"]:
                s = Scenario(d["accounts"], a["contact_cost"], 18.5, a["contribution_margin"], disc, a["redemption_rate"],
                             d["control_rate"], d["control_rate"] + eff)
                o = evaluate(s)
                o["net_contribution_per_1000_accounts"] = 1000 * o["net_contribution"] / s.accounts
                sensitivity.append({"discount": disc, "depth": d["depth"], "effect": eff, "outputs": o})
            be = break_even_rate(d["control_rate"], 18.5, a["contribution_margin"], disc, a["redemption_rate"],
                                 a["contact_cost"])
            break_even.append({"depth": d["depth"], "discount": disc,
                               "break_even_lift": None if be is None else be - d["control_rate"]})
    p1 = 0.035
    p2 = p1 + x["assumed_lift"]
    ref_exact, ref_n = sample_size_proportions(*x["reference_rates"], x["alpha"], x["power"])
    mb, vb = contribution_moments(p1, 18.5, 14.2, a["contribution_margin"], 0.0, a["redemption_rate"], a["contact_cost"])
    mc, vc = contribution_moments(p2, 18.5, 14.2, a["contribution_margin"], x["discount"], a["redemption_rate"],
                                  a["contact_cost"])
    sizing = {"reference_exact": ref_exact, "reference_per_arm": ref_n, "reference_total": ref_n * x["arms"],
              "panel_p1": p1, "panel_per_arm": sample_size_proportions(p1, p2, x["alpha"], x["power"])[1],
              "panel_holm_per_arm": sample_size_proportions(p1, p2, x["alpha"] / x["secondary_comparisons"],
                                                            x["power"])[1],
              "contribution_delta": mc - mb, "contribution_per_arm": sample_size_means(mc - mb, vb, vc, x["alpha"],
                                                                                      x["power"])[1]}
    path = tmp_path_factory.mktemp("workbook") / "test.xlsx"
    checks = build_workbook(path, label="synthetic test", assumptions=a, observed=observed, depths=depths,
                            scenarios=scenarios, sensitivity=sensitivity, break_even=break_even,
                            curve_effects=a["treatment_effects"], curve_discount=x["discount"],
                            discounts=a["discounts"], experiment=x, sizing=sizing)
    return path, checks


def test_workbook_outputs_are_formulas(workbook):
    from openpyxl import load_workbook
    path, checks = workbook
    wb = load_workbook(path)
    assert {"README", "Inputs", "Scenarios", "Sensitivity", "Profit curve", "Break-even", "Sample size",
            "Cross-check"} <= set(wb.sheetnames)
    for c in checks:                                   # every compared output is a live formula, never a pasted value
        assert str(wb[c.sheet][c.cell].value).startswith("="), c.label
    assert "ContactCost" in wb.defined_names and "PurchaseValue" in wb.defined_names


@pytest.mark.skipif(not _excel_available(), reason="needs Windows with Excel")
def test_excel_and_python_agree_to_the_cent(workbook):
    from src.economics_workbook import compare_with_python, recalculate_with_excel
    path, checks = workbook
    ok, message = recalculate_with_excel(path)
    if not ok and "ComObject" in message:
        pytest.skip(message)
    assert ok, message
    compared, differences, summary = compare_with_python(path, checks)
    assert compared == len(checks) > 500 and not differences, differences[:5]
    assert summary.startswith("All ")
