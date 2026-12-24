"""Phase 9 building blocks: feature sets, logistic models, tie-aware metrics,
customer-cluster bootstrap and probability calibration (spec Sections 18-19).

Everything here is a pure function of arrays or data frames, so it can be
tested without the database. The stage that uses it is src/predictive.py.

Conventions
- Scores are "return-oriented": a higher score means a higher chance that the
  relationship returns. Non-return (lapse) rankings use the negated score.
- Rule-based rankings have many ties. Every ranking metric here is computed on
  groups of equal scores: at a volume cut-off inside a tied group, the group
  contributes its positives in proportion to the places it fills (expected
  precision across ties, amendment A4). AUC counts ties as one half.
- Rows can carry weights; the customer-cluster bootstrap uses them to repeat
  every relationship of a resampled account.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.special import expit
from sklearn.linear_model import LogisticRegression

from src.config import APPROVED_SURVEY_FIELDS

# --------------------------------------------------------------------------
# Feature sets (spec Section 18). Columns of model.relationship_features.
# --------------------------------------------------------------------------

FEATURE_GROUPS: dict[str, list[str]] = {
    "behavioral": ["recency_days", "purchase_days_12m", "spending_12m", "account_recency_days",
                   "customer_purchase_days_12m", "active_months_12m"],
    "category": ["category_shoppers", "category_avg_purchase_days", "category_repeat_share"],
    "extended": ["earlier_purchase_days", "earlier_spending"],
    "seasonal": ["holiday_purchase_days", "previous_holiday_purchase", "holiday_only", "category_holiday_share"],
}
# Skewed counts and amounts are log1p-transformed before standardization; shares and indicators are not.
LOG_FEATURES = {
    "recency_days", "purchase_days_12m", "spending_12m", "account_recency_days", "customer_purchase_days_12m",
    "active_months_12m", "earlier_purchase_days", "earlier_spending", "holiday_purchase_days", "category_shoppers",
    "category_avg_purchase_days",
}
MODELS: dict[str, tuple[str, list[str]]] = {
    "behavioral": ("Behavioral", ["behavioral"]),
    "behavioral_category": ("Behavioral + category", ["behavioral", "category"]),
    "extended_history": ("Extended history", ["behavioral", "category", "extended"]),
    "seasonal": ("Seasonal (behavioral + category + holiday)", ["behavioral", "category", "seasonal"]),
}
BASELINES: dict[str, str] = {
    "recency": "Recency only",
    "category_repeat_rate": "Category repeat rate",
}
TWELVE_MONTH_MODELS = ("behavioral", "behavioral_category", "seasonal")   # usable on September snapshots (D-005)


def model_features(name: str) -> list[str]:
    return [f for group in MODELS[name][1] for f in FEATURE_GROUPS[group]]


def all_model_features() -> set[str]:
    return {f for group in FEATURE_GROUPS.values() for f in group}


def survey_fields_in_features() -> set[str]:
    """Survey fields used as model features: must be empty (A8)."""
    survey = set(APPROVED_SURVEY_FIELDS) | {"is_shared_account", "in_survey"}
    return survey & all_model_features()


# --------------------------------------------------------------------------
# Leakage guard
# --------------------------------------------------------------------------

class LeakageError(RuntimeError):
    """Raised when training or calibration would read an outcome after the evaluation snapshot."""


def check_training_snapshots(training: list, outcome_end: dict, evaluation_snapshot) -> None:
    """Every training or calibration snapshot's outcome window must end on or before the evaluation snapshot."""
    for snapshot in training:
        if snapshot == evaluation_snapshot or outcome_end[snapshot] > evaluation_snapshot:
            raise LeakageError(f"snapshot {snapshot} has outcomes after the evaluation snapshot {evaluation_snapshot}; "
                               "it cannot be used for training, calibration or threshold selection")


# --------------------------------------------------------------------------
# Logistic models
# --------------------------------------------------------------------------

@dataclass
class FittedModel:
    name: str
    features: list[str]
    mean: np.ndarray
    scale: np.ndarray
    coefficients: np.ndarray
    intercept: float
    training_rows: int


def design_matrix(frame: pd.DataFrame, features: list[str]) -> np.ndarray:
    x = frame[features].astype(float).to_numpy(copy=True)
    for j, f in enumerate(features):
        if f in LOG_FEATURES:
            x[:, j] = np.log1p(np.clip(x[:, j], 0, None))
    return x


def fit_logistic(frame: pd.DataFrame, name: str, target: str, c: float) -> FittedModel | None:
    """L2 logistic regression with fixed C, standardized on the training rows only. None if not estimable."""
    y = frame[target].astype(int).to_numpy()
    if len(y) == 0 or y.min() == y.max():
        return None
    features = model_features(name)
    x = design_matrix(frame, features)
    mean, scale = x.mean(axis=0), x.std(axis=0)
    scale[scale == 0] = 1.0
    model = LogisticRegression(alpha=1.0 / c, max_iter=5000).fit((x - mean) / scale, y)
    return FittedModel(name, features, mean, scale, model.coef_[0].copy(), float(model.intercept_[0]), len(y))


def predict(model: FittedModel, frame: pd.DataFrame) -> np.ndarray:
    z = ((design_matrix(frame, model.features) - model.mean) / model.scale) @ model.coefficients + model.intercept
    return expit(z)


def baseline_score(name: str, frame: pd.DataFrame) -> np.ndarray:
    """Return-oriented rule-based scores: recent purchases and high-repeat categories return more often."""
    if name == "recency":
        return -frame["recency_days"].to_numpy(dtype=float)
    if name == "category_repeat_rate":
        return frame["category_repeat_share"].to_numpy(dtype=float)
    raise KeyError(name)


# --------------------------------------------------------------------------
# Calibration (Platt scaling on out-of-time predictions)
# --------------------------------------------------------------------------

def _logit(p: np.ndarray) -> np.ndarray:
    p = np.clip(p, 1e-12, 1 - 1e-12)
    return np.log(p / (1 - p))


def fit_platt(p: np.ndarray, y: np.ndarray, iterations: int = 100, ridge: float = 1.0) -> tuple[float, float]:
    """Calibration map p -> sigmoid(a * logit(p) + b), by Newton-Raphson on the log-likelihood.

    A weak ridge pulls (a, b) toward the identity map (1, 0), so the map stays finite when a small
    sample is perfectly separated; with tens of thousands of predictions its effect is negligible."""
    x = _logit(np.asarray(p, dtype=float))
    y = np.asarray(y, dtype=float)
    a, b = 1.0, 0.0
    for _ in range(iterations):
        q = expit(a * x + b)
        w = q * (1 - q)
        grad = np.array([np.sum((y - q) * x) - ridge * (a - 1.0), np.sum(y - q) - ridge * b])
        hess = np.array([[np.sum(w * x * x) + ridge, np.sum(w * x)], [np.sum(w * x), np.sum(w) + ridge]])
        step = np.linalg.solve(hess, grad)
        a, b = a + step[0], b + step[1]
        if np.max(np.abs(step)) < 1e-10:
            break
    return float(a), float(b)


def apply_platt(p: np.ndarray, a: float, b: float) -> np.ndarray:
    return expit(a * _logit(np.asarray(p, dtype=float)) + b)


# --------------------------------------------------------------------------
# Tie-aware weighted metrics
# --------------------------------------------------------------------------

@dataclass
class Ranking:
    """A score reduced to groups of equal values, ordered from the highest score down."""
    index: np.ndarray       # group of each row (0 = highest score)
    groups: int


def ranking(score: np.ndarray) -> Ranking:
    values, inverse = np.unique(np.asarray(score, dtype=float), return_inverse=True)
    return Ranking(len(values) - 1 - inverse, len(values))


def _counts(r: Ranking, y: np.ndarray, w: np.ndarray | None) -> tuple[np.ndarray, np.ndarray]:
    w = np.ones(len(y)) if w is None else w
    return (np.bincount(r.index, weights=w, minlength=r.groups),
            np.bincount(r.index, weights=w * y, minlength=r.groups))


def _auc_from_counts(total: np.ndarray, pos: np.ndarray) -> float | None:
    neg = total - pos
    if pos.sum() <= 0 or neg.sum() <= 0:
        return None
    neg_below = neg[::-1].cumsum()[::-1] - neg          # negatives in lower-scoring groups
    return float((np.sum(pos * neg_below) + 0.5 * np.sum(pos * neg)) / (pos.sum() * neg.sum()))


def _share_from_counts(total: np.ndarray, pos: np.ndarray, fraction: float) -> tuple[float, float]:
    k = fraction * total.sum()
    if k <= 0:
        return float("nan"), float("nan")
    cum = total.cumsum()
    cut = int(np.searchsorted(cum, k - 1e-9))
    before = cum[cut - 1] if cut > 0 else 0.0
    selected = pos[:cut].sum()
    if cut < len(total) and total[cut] > 0:
        selected += pos[cut] * (k - before) / total[cut]
    all_pos = pos.sum()
    return float(selected / k), float(selected / all_pos) if all_pos > 0 else float("nan")


def auc(r: Ranking, y: np.ndarray, w: np.ndarray | None = None) -> float | None:
    """Probability that a random positive outranks a random negative (ties count one half)."""
    return _auc_from_counts(*_counts(r, y, w))


def top_share(r: Ranking, y: np.ndarray, fraction: float, w: np.ndarray | None = None) -> tuple[float, float]:
    """Expected positives among the top `fraction` of weight, with ties shared in proportion.

    Returns (precision, recall). `y` may be fractional (an expected outcome)."""
    return _share_from_counts(*_counts(r, y, w), fraction)


def rank_summary(r: Ranking, y: np.ndarray, fractions: list[float], w: np.ndarray | None = None) -> dict:
    """AUC, and precision and recall at each volume for the return ranking (highest score first) and the
    non-return ranking (lowest score first, outcome 1 - y), from one pair of counts."""
    total, pos = _counts(r, y, w)
    total_r, non_r = total[::-1], (total - pos)[::-1]
    return {"auc": _auc_from_counts(total, pos),
            "return": [_share_from_counts(total, pos, f) for f in fractions],
            "non_return": [_share_from_counts(total_r, non_r, f) for f in fractions]}


def average_precision(score: np.ndarray, y: np.ndarray) -> float | None:
    from sklearn.metrics import average_precision_score
    return None if y.min() == y.max() else float(average_precision_score(y, score))


def brier(p: np.ndarray, y: np.ndarray) -> float:
    return float(np.mean((p - y) ** 2))


def calibration_table(p: np.ndarray, y: np.ndarray, bins: int = 10) -> list[tuple[int, int, float, float]]:
    """(decile, rows, mean predicted, observed rate) by decile of predicted probability."""
    order = np.argsort(p, kind="stable")
    rows = []
    for i, part in enumerate(np.array_split(order, bins), start=1):
        if len(part):
            rows.append((i, len(part), float(p[part].mean()), float(y[part].mean())))
    return rows


# --------------------------------------------------------------------------
# Customer-cluster bootstrap
# --------------------------------------------------------------------------

def cluster_index(customers: pd.Series) -> tuple[np.ndarray, int]:
    codes, uniques = pd.factorize(customers)
    return codes, len(uniques)


def bootstrap_weights(rng: np.random.Generator, clusters: np.ndarray, n_clusters: int) -> np.ndarray:
    """Row weights for one resample of accounts with replacement."""
    counts = np.bincount(rng.integers(0, n_clusters, n_clusters), minlength=n_clusters)
    return counts[clusters].astype(float)


def interval(values: list[float], level: float = 0.95) -> tuple[float | None, float | None]:
    v = np.array([x for x in values if x is not None and not np.isnan(x)])
    if len(v) == 0:
        return None, None
    tail = (1 - level) / 2 * 100
    return float(np.percentile(v, tail)), float(np.percentile(v, 100 - tail))


# --------------------------------------------------------------------------
# One category per account (R5)
# --------------------------------------------------------------------------

def one_per_account(frame: pd.DataFrame, score: np.ndarray, outcome: np.ndarray,
                    rng: np.random.Generator) -> pd.DataFrame:
    """For each account, the candidate category with the highest score.

    Ties within an account are scored by their expected outcome (the mean over the
    tied categories); the concrete pick among ties is random with a fixed seed.
    Returns one row per account: the score, the expected outcome of the pick, the
    picked category, and the account's average outcome over all its candidates."""
    t = pd.DataFrame({"customer_id": frame["customer_id"].to_numpy(), "category": frame["category"].to_numpy(),
                      "score": score, "outcome": outcome, "tie": rng.random(len(frame))})
    best = t.groupby("customer_id")["score"].transform("max")
    tied = t[t["score"] == best]
    picks = tied.sort_values(["customer_id", "tie"]).groupby("customer_id").agg(
        score=("score", "first"), expected_outcome=("outcome", "mean"), picked_category=("category", "first"))
    picks["average_outcome"] = t.groupby("customer_id")["outcome"].mean()
    return picks.reset_index()
