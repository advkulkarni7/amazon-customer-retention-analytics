"""Phase 5 on synthetic fixtures: adoption index, censoring (blank, never zero),
Kaplan-Meier, cohort retention, cycles and reactivation. Thresholds that need
hundreds of shoppers are lowered so the panel holds COFFEE (as in Phase 3 tests).
Expected values are worked out by hand from tests/fixtures/amazon-purchases.csv."""

import numpy as np
import pytest
import yaml

import duckdb
from run_pipeline import main
from src.config import DEFAULT_CONFIG_PATH
from src.retention import kaplan_meier, km_median, survival_at


@pytest.fixture(scope="module")
def db(tmp_path_factory):
    text = DEFAULT_CONFIG_PATH.read_text(encoding="utf-8")
    text = text.replace("analysis_source: kaggle", "analysis_source: harvard")
    text = text.replace("analysis_source_status: provisional", "analysis_source_status: canonical")
    cfg = yaml.safe_load(text)
    for key in ("panel_min_shoppers_per_year", "panel_min_multi_year_shoppers", "snapshot_category_min_shoppers"):
        cfg["eligibility"][key] = 1
    cfg["category_types"]["min_shoppers"] = 1
    cfg["category_types"]["min_repeat_shoppers"] = 1
    folder = tmp_path_factory.mktemp("phase5")
    config = folder / "config.yaml"
    config.write_text(yaml.safe_dump(cfg, sort_keys=False), encoding="utf-8")
    assert main(["--fixtures", "--config", str(config), "--database", str(folder / "fixture.duckdb")]) == 0
    con = duckdb.connect(str(folder / "fixture.duckdb"), read_only=True)
    yield con
    con.close()


def _rows(db, sql, params=None):
    return db.execute(sql, params or []).fetchall()


# ---------------------------------------------------------------- Kaplan-Meier

def test_kaplan_meier_matches_lifelines():
    from lifelines import KaplanMeierFitter

    rng = np.random.default_rng(20221031)
    durations = rng.integers(1, 400, size=300).astype(float)
    events = rng.random(300) < 0.6
    times, _, _, survival = kaplan_meier(durations, events)
    fitter = KaplanMeierFitter().fit(durations, events)
    for t in (1, 30, 90, 180, 365, 399):
        assert survival_at(times, survival, t) == pytest.approx(float(fitter.survival_function_at_times(t).iloc[0]))


def test_kaplan_meier_without_censoring_is_the_counted_rate():
    durations = np.array([5, 10, 10, 40, 100, 400], dtype=float)
    events = np.ones(6, dtype=bool)
    times, _, _, survival = kaplan_meier(durations, events)
    assert 1 - survival_at(times, survival, 10) == pytest.approx(3 / 6)
    assert 1 - survival_at(times, survival, 365) == pytest.approx(5 / 6)
    assert km_median(times, survival) == 10.0


def test_kaplan_meier_median_not_reached():
    times, _, _, survival = kaplan_meier(np.array([10, 500, 500, 500], dtype=float), np.array([1, 0, 0, 0], dtype=bool))
    assert km_median(times, survival) is None


# ---------------------------------------------------------------- pipeline outputs

def test_phase5_checks_pass(db):
    results = _rows(db, "SELECT check_name, passed FROM meta.analysis_checks WHERE phase = 5")
    assert len(results) == 5 and all(p for _, p in results), results


def test_adoption_index_and_leap_year_gap(db):
    rows = dict((c, r) for c, *r in _rows(
        db, "SELECT category, CAST(first_date AS VARCHAR), gap_days, follow_up_days, is_adoption "
            "FROM core.fact_category_adoption WHERE label_version = 'analysis' AND customer_id = 'SYN-C001'"))
    assert rows["PET_FOOD"] == ["2019-03-01", 365, 1340, True]   # next purchase on 2020-02-29
    assert rows["COFFEE"][0] == "2018-01-01" and rows["COFFEE"][3] is False  # 2018 is look-back, not an adoption


def test_repeat_rates_for_all_named_categories(db):
    # Adoptions 2019-01 to 2021-10 (analysis labels): PET_FOOD, ELECTRONIC_CABLE, GIFT_CARD, HEADPHONES,
    # CABLE_ACCESSORY, NUTRITIONAL_SUPPLEMENT, COFFEE (C004) and PAPER_NOTEBOOK: 8. Repeats: supplement after
    # 46 days; pet food after exactly 365 days (inclusive).
    rates = dict(_rows(db, "SELECT horizon_days, repeat_rate FROM mart.category_repeat_rates "
                           "WHERE scope = 'all named categories'"))
    adopters = _rows(db, "SELECT MAX(adopters) FROM mart.category_repeat_rates WHERE scope = 'all named categories'")
    assert adopters == [(8,)]
    assert rates[90] == pytest.approx(1 / 8)
    assert rates[365] == pytest.approx(2 / 8)


def test_unobservable_horizons_are_blank_not_zero(db):
    # 2021 adoptions (HEADPHONES, CABLE_ACCESSORY on 2021-03-10; HANGING_ORNAMENT, GIFT_CARD... in December)
    rows = _rows(db, "SELECT cohort, horizon_days, adopters_observable, repeat_rate FROM mart.category_repeat_rates "
                     "WHERE scope = 'panel by adoption year' AND label_version = 'analysis'")
    for _, _, observable, rate in rows:
        assert (observable == 0) == (rate is None)
    # The panel (COFFEE) has one adoption, C004 on 2020-11-27, never repeated: a true, observable zero.
    panel = dict(_rows(db, "SELECT horizon_days, repeat_rate FROM mart.category_repeat_rates "
                           "WHERE scope = 'panel' AND label_version = 'analysis'"))
    assert panel[365] == 0.0


def test_cohort_retention_blanks_past_the_window(db):
    rows = _rows(db, "SELECT month_offset, observable_members, retention_rate FROM mart.category_cohort_retention "
                     "WHERE group_name = 'all panel categories' AND cohort_year = 2020 ORDER BY month_offset")
    # Adopted November 2020: observable for 23 months (to October 2022), blank afterwards.
    observable = [m for m, n, _ in rows if n > 0]
    assert max(observable) == 23
    assert all(r is None for m, n, r in rows if m > 23)
    assert all(r == 0.0 for m, n, r in rows if m <= 23)


def test_customer_cohorts_flag_2018_as_left_censored(db):
    flags = dict(_rows(db, "SELECT DISTINCT cohort_year, is_left_censored FROM mart.customer_repeat_rates"))
    assert flags[2018] is True and flags[2019] is False


def test_purchase_cycles_weightings_differ(db):
    row = _rows(db, "SELECT gaps, interval_median, customer_weighted_median FROM mart.purchase_cycles "
                    "WHERE scope = 'account'")[0]
    assert row[0] > 0 and row[1] is not None and row[2] is not None


def test_reactivation_shares_sum_to_one(db):
    sums = _rows(db, "SELECT level, year, SUM(share_of_purchase_days) FROM mart.reactivation GROUP BY 1, 2")
    assert all(abs(s - 1) < 1e-9 for _, _, s in sums)
