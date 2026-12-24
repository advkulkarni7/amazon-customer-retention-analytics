"""Phase 9 on synthetic fixtures: model features, leakage guard and stage checks.
Eligibility thresholds are lowered to 1 (as in the Phase 6 and 7 tests) and the
bootstrap to 20 resamples. The fixture has too few relationships to fit most
models; the stage must still run, write every table and pass its checks.
Expected feature values are worked out by hand from tests/fixtures/amazon-purchases.csv."""

import duckdb
import pytest
import yaml

from run_pipeline import main
from src.config import DEFAULT_CONFIG_PATH


@pytest.fixture(scope="module")
def db(tmp_path_factory):
    text = DEFAULT_CONFIG_PATH.read_text(encoding="utf-8")
    text = text.replace("analysis_source: kaggle", "analysis_source: harvard")
    text = text.replace("analysis_source_status: provisional", "analysis_source_status: canonical")
    cfg = yaml.safe_load(text)
    for key in ("panel_min_shoppers_per_year", "panel_min_multi_year_shoppers", "snapshot_category_min_shoppers",
                "category_rhythm_min_repeat_shoppers"):
        cfg["eligibility"][key] = 1
    cfg["category_types"]["min_shoppers"] = 1
    cfg["category_types"]["min_repeat_shoppers"] = 1
    cfg["modeling"]["bootstrap_resamples"] = 20
    folder = tmp_path_factory.mktemp("phase9")
    (folder / "config.yaml").write_text(yaml.safe_dump(cfg, sort_keys=False), encoding="utf-8")
    assert main(["--fixtures", "--config", str(folder / "config.yaml"), "--database", str(folder / "f.duckdb")]) == 0
    con = duckdb.connect(str(folder / "f.duckdb"), read_only=True)
    yield con
    con.close()


def _rows(db, sql):
    return db.execute(sql).fetchall()


def test_phase9_checks_pass(db):
    results = _rows(db, "SELECT check_name, passed FROM meta.analysis_checks WHERE phase = 9")
    assert len(results) == 7 and all(p for _, p in results), results


def test_every_snapshot_relationship_has_features(db):
    assert _rows(db, "SELECT COUNT(*) FROM model.relationship_features") == \
        _rows(db, "SELECT COUNT(*) FROM snap.category_snapshot")


def test_holiday_features_for_a_calendar_buyer(db):
    # SYN-C002 bought a calendar on 2018-12-10 only in the history window of the October 2019 snapshot.
    row = _rows(db, "SELECT purchase_days_12m, holiday_purchase_days, previous_holiday_purchase, holiday_only, "
                    "active_months_12m, recency_days FROM model.relationship_features WHERE snapshot_date = DATE "
                    "'2019-10-31' AND label_version = 'analysis' AND customer_id = 'SYN-C002' AND category = 'CALENDAR'")
    assert row == [(1, 1, True, True, 1, 325)]


def test_non_holiday_features_for_a_coffee_buyer(db):
    # SYN-C001 bought coffee beans and filters on 2019-03-01: one purchase-day, outside November-December.
    row = _rows(db, "SELECT purchase_days_12m, holiday_purchase_days, previous_holiday_purchase, holiday_only, "
                    "active_months_12m FROM model.relationship_features WHERE snapshot_date = DATE '2019-10-31' "
                    "AND label_version = 'analysis' AND customer_id = 'SYN-C001' AND category = 'COFFEE'")
    assert row == [(1, 0, False, False, 1)]


def test_category_features_use_the_snapshot_history(db):
    # In the 12 months to October 2019 only SYN-C002 bought a calendar: 1 shopper, 1 purchase-day, all in the holidays.
    row = _rows(db, "SELECT category_shoppers, category_avg_purchase_days, category_repeat_share, category_holiday_share "
                    "FROM model.category_features WHERE snapshot_date = DATE '2019-10-31' AND label_version = 'analysis' "
                    "AND category = 'CALENDAR'")
    assert row == [(1, 1.0, 0.0, 1.0)]


def test_features_hold_no_survey_field(db):
    columns = {r[0] for r in _rows(db, "SELECT column_name FROM information_schema.columns WHERE table_schema = 'model' "
                                       "AND table_name = 'relationship_features'")}
    assert not columns & {"account_sharing", "household_size", "shopping_frequency", "state", "age_group",
                          "income_bracket", "education", "is_shared_account"}


def test_no_predictions_for_the_scoring_snapshot(db):
    assert _rows(db, "SELECT COUNT(*) FROM model.relationship_predictions WHERE snapshot_date = DATE '2022-10-31'") == [(0,)]


def test_every_phase9_table_exists(db):
    tables = {r[0] for r in _rows(db, "SELECT table_schema || '.' || table_name FROM information_schema.tables")}
    for name in ("mart.model_performance", "mart.model_volumes", "mart.model_gains", "mart.model_category_auc",
                 "mart.model_calibration", "mart.model_calibration_maps", "mart.model_coefficients",
                 "mart.model_sharing_audit", "mart.targeting_policy", "mart.holiday_shopper_targeting",
                 "model.relationship_predictions", "model.targeting_selections"):
        assert name in tables, name
