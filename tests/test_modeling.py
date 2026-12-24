"""Phase 9 building blocks: leakage guard, survey exclusion, tie-aware metrics,
calibration and one-category-per-account picks. Small hand-made arrays only."""

from datetime import date

import numpy as np
import pandas as pd
import pytest
from sklearn.metrics import roc_auc_score

from src.config import APPROVED_SURVEY_FIELDS
from src.modeling import (
    FEATURE_GROUPS, LeakageError, all_model_features, apply_platt, auc, bootstrap_weights, check_training_snapshots,
    fit_platt, model_features, one_per_account, rank_summary, ranking, survey_fields_in_features, top_share,
)

OUTCOME_END = {date(2019, 10, 31): date(2020, 10, 31), date(2020, 10, 31): date(2021, 10, 31),
               date(2021, 10, 31): date(2022, 10, 31)}


def test_training_refuses_the_evaluation_snapshot():
    evaluation = date(2021, 10, 31)
    check_training_snapshots([date(2019, 10, 31), date(2020, 10, 31)], OUTCOME_END, evaluation)   # allowed
    with pytest.raises(LeakageError):
        check_training_snapshots([date(2019, 10, 31), evaluation], OUTCOME_END, evaluation)
    with pytest.raises(LeakageError):   # 2020 outcomes would end after a 2020-12-31 evaluation date
        check_training_snapshots([date(2020, 10, 31)], OUTCOME_END, date(2021, 6, 30))


def test_no_survey_field_is_a_model_feature():
    assert survey_fields_in_features() == set()
    assert not (set(APPROVED_SURVEY_FIELDS) | {"is_shared_account"}) & all_model_features()


def test_extended_model_adds_exactly_the_two_earlier_window_features():
    assert set(model_features("extended_history")) - set(model_features("behavioral_category")) == set(FEATURE_GROUPS["extended"])
    assert FEATURE_GROUPS["extended"] == ["earlier_purchase_days", "earlier_spending"]


def test_auc_counts_ties_as_one_half_and_matches_sklearn():
    score = np.array([3, 3, 2, 2, 2, 1, 0, 0], dtype=float)
    y = np.array([1, 0, 1, 1, 0, 0, 1, 0], dtype=float)
    assert auc(ranking(score), y) == pytest.approx(roc_auc_score(y, score))
    w = np.array([2, 1, 0, 1, 3, 1, 1, 2], dtype=float)
    assert auc(ranking(score), y, w) == pytest.approx(roc_auc_score(y, score, sample_weight=w))


def test_top_share_splits_the_tied_group_at_the_cut_off():
    # Scores 5, 4, 4, 4, 1: the top 40% (2 places) takes the 5 and one of three tied 4s,
    # which hold 2 positives between them: expected positives 1 + 2/3.
    score = np.array([5, 4, 4, 4, 1], dtype=float)
    y = np.array([1, 1, 1, 0, 0], dtype=float)
    precision, recall = top_share(ranking(score), y, 0.4)
    assert precision == pytest.approx((1 + 2 / 3) / 2)
    assert recall == pytest.approx((1 + 2 / 3) / 3)


def test_rank_summary_non_return_ranks_from_the_lowest_score():
    score = np.array([0.9, 0.8, 0.2, 0.1])
    y = np.array([1, 1, 0, 1], dtype=float)
    s = rank_summary(ranking(score), y, [0.25, 0.5])
    assert s["return"][0][0] == 1.0                        # 0.9 returned
    assert s["non_return"][0][0] == 0.0                    # 0.1 returned, so it is not a non-return
    assert s["non_return"][1][0] == pytest.approx(0.5)     # 0.1 and 0.2: one non-return


def test_platt_map_recovers_a_shift_in_base_rate():
    # Two groups predicted at 40% and 80% that return at 20% and 60%: two parameters fit both groups exactly.
    p = np.array([0.4] * 10 + [0.8] * 10)
    y = np.array([1] * 2 + [0] * 8 + [1] * 6 + [0] * 4, dtype=float)
    a, b = fit_platt(p, y, ridge=0.0)
    q = apply_platt(p, a, b)
    assert q[:10].mean() == pytest.approx(0.2, abs=1e-6) and q[10:].mean() == pytest.approx(0.6, abs=1e-6)


def test_platt_map_stays_finite_when_a_small_sample_is_separated():
    a, b = fit_platt(np.array([0.2, 0.2, 0.8, 0.8]), np.array([0, 0, 1, 1], dtype=float))
    q = apply_platt(np.array([0.2, 0.8]), a, b)
    assert np.isfinite([a, b]).all() and 0 < q[0] < q[1] < 1


def test_bootstrap_weights_repeat_whole_accounts():
    clusters = np.array([0, 0, 1, 2, 2, 2])
    w = bootstrap_weights(np.random.default_rng(1), clusters, 3)
    assert w[0] == w[1] and w[3] == w[4] == w[5]
    assert sum(w[i] for i in (0, 2, 3)) == 3                # three accounts drawn


def test_one_per_account_scores_ties_by_their_expected_outcome():
    frame = pd.DataFrame({"customer_id": ["A", "A", "A", "B", "B"], "category": ["x", "y", "z", "x", "y"]})
    score = np.array([200.0, 200.0, 95.0, 120.0, 300.0])     # A: x and y tie at 200
    non_return = np.array([1.0, 0.0, 1.0, 1.0, 1.0])
    picks = one_per_account(frame, score, non_return, np.random.default_rng(7)).set_index("customer_id")
    assert picks.loc["A", "score"] == 200.0 and picks.loc["A", "expected_outcome"] == 0.5
    assert picks.loc["A", "picked_category"] in {"x", "y"}
    assert picks.loc["A", "average_outcome"] == pytest.approx(2 / 3)
    assert picks.loc["B", "picked_category"] == "y" and picks.loc["B", "expected_outcome"] == 1.0
