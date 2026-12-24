"""Campaign economics and experiment sizing (spec Sections 21-22): pure functions.

Every input that is not observed (margin, costs, discount, redemption, treatment
effect) is a labelled assumption supplied by the caller. Nothing here is a realized
saving: the calculator answers "what would a campaign earn if these assumptions
held", and the experiment design is how the assumptions would be tested.

Notation (implementation plan, Section 5):
  N   accounts targeted          p_c  purchase rate without the campaign (control)
  V   average purchase value     p_t  purchase rate with the campaign (treatment)
  m   contribution margin        r    coupon redemption rate among treated purchasers
  d   discount per coupon        c    contact cost per account

  incremental contribution = N(p_t - p_c)·V·m - N·p_t·r·d - N·c
  break-even purchase rate p_t* = (p_c·V·m + c) / (V·m - r·d)

Coupons go to every treated purchaser who redeems, including those who would have
bought anyway: that is why coupon cost grows with p_c.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from scipy.stats import norm


@dataclass(frozen=True)
class Scenario:
    accounts: float
    contact_cost: float
    purchase_value: float
    margin: float
    discount: float
    redemption: float
    control_rate: float
    treatment_rate: float


def break_even_rate(control_rate: float, purchase_value: float, margin: float, discount: float, redemption: float,
                    contact_cost: float) -> float | None:
    """Treatment purchase rate at which incremental contribution is zero; None when every extra purchase loses
    money (the redeemed discount is at least the contribution of a purchase), so no rate breaks even."""
    unit = purchase_value * margin - redemption * discount
    if unit <= 0:
        return None
    return (control_rate * purchase_value * margin + contact_cost) / unit


def evaluate(s: Scenario) -> dict[str, float | None]:
    """Every Section 21 output for one scenario."""
    control = s.accounts * s.control_rate
    treated = s.accounts * s.treatment_rate
    incremental = treated - control
    spending = incremental * s.purchase_value
    contribution = spending * s.margin
    coupons = treated * s.redemption * s.discount
    contact = s.accounts * s.contact_cost
    net = contribution - coupons - contact
    costs = coupons + contact
    be = break_even_rate(s.control_rate, s.purchase_value, s.margin, s.discount, s.redemption, s.contact_cost)
    return {
        "control_purchases": control,
        "treatment_purchases": treated,
        "incremental_purchases": incremental,
        "incremental_spending": spending,
        "contribution_before_costs": contribution,
        "coupon_cost": coupons,
        "contact_cost_total": contact,
        "net_contribution": net,
        "roi": net / costs if costs else None,
        "break_even_rate": be,
        "break_even_lift": None if be is None else be - s.control_rate,
    }


# --------------------------------------------------------------------------
# Experiment sizing
# --------------------------------------------------------------------------

def _z(alpha: float, power: float, two_sided: bool = True) -> tuple[float, float]:
    return norm.ppf(1 - alpha / 2 if two_sided else 1 - alpha), norm.ppf(power)


def sample_size_proportions(p1: float, p2: float, alpha: float = 0.05, power: float = 0.80,
                            two_sided: bool = True) -> tuple[float, int]:
    """Accounts per arm to detect p1 vs p2 (pooled variance under the null, unpooled under the alternative; no
    continuity correction). Returns (exact value, rounded up)."""
    za, zb = _z(alpha, power, two_sided)
    pbar = (p1 + p2) / 2
    n = (za * math.sqrt(2 * pbar * (1 - pbar)) + zb * math.sqrt(p1 * (1 - p1) + p2 * (1 - p2))) ** 2 / (p2 - p1) ** 2
    return n, math.ceil(n - 1e-9)


def power_proportions(p1: float, p2: float, n: float, alpha: float = 0.05, two_sided: bool = True) -> float:
    """Power of the two-proportion test with n accounts per arm (the same approximation as the sample size)."""
    za = norm.ppf(1 - alpha / 2 if two_sided else 1 - alpha)
    pbar = (p1 + p2) / 2
    se0, se1 = math.sqrt(2 * pbar * (1 - pbar) / n), math.sqrt((p1 * (1 - p1) + p2 * (1 - p2)) / n)
    return float(norm.cdf((abs(p2 - p1) - za * se0) / se1))


def minimum_detectable_lift(p1: float, n: float, alpha: float = 0.05, power: float = 0.80) -> float:
    """Smallest increase over p1 detectable with n accounts per arm (bisection on the power function)."""
    lo, hi = 1e-9, 1 - p1 - 1e-9
    if power_proportions(p1, p1 + hi, n, alpha) < power:
        return math.nan
    for _ in range(200):
        mid = (lo + hi) / 2
        if power_proportions(p1, p1 + mid, n, alpha) >= power:
            hi = mid
        else:
            lo = mid
    return hi


def contribution_moments(rate: float, value_mean: float, value_sd: float, margin: float, discount: float,
                         redemption: float, contact_cost: float) -> tuple[float, float]:
    """Mean and variance of contribution per randomized account: Y = I·(S·m - R·d) - c, where I ~ Bernoulli(rate),
    S is spending per purchase-day (observed mean and SD) and R ~ Bernoulli(redemption), all independent."""
    es = value_mean * margin - redemption * discount
    # E[(S·m - R·d)^2] = m²E[S²] - 2·m·d·E[S]·r + d²·r
    es2 = margin ** 2 * (value_sd ** 2 + value_mean ** 2) - 2 * margin * discount * value_mean * redemption \
        + discount ** 2 * redemption
    mean = rate * es - contact_cost
    var = rate * es2 - (rate * es) ** 2
    return mean, var


def sample_size_means(delta: float, var1: float, var2: float, alpha: float = 0.05, power: float = 0.80) -> tuple[float, int]:
    """Accounts per arm to detect a difference in means `delta` with per-account variances var1 and var2."""
    za, zb = _z(alpha, power)
    n = (za + zb) ** 2 * (var1 + var2) / delta ** 2
    return n, math.ceil(n - 1e-9)


def wilson_interval(successes: int, n: int, level: float = 0.95) -> tuple[float | None, float | None]:
    if n == 0:
        return None, None
    z = norm.ppf(1 - (1 - level) / 2)
    p = successes / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return centre - half, centre + half
