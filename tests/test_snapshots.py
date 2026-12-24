"""Phase 6 on synthetic fixtures: snapshot windows, eligibility, inactivity,
leakage and leap-year handling. Thresholds that need hundreds of shoppers are
lowered to 1. Expected values are worked out by hand from
tests/fixtures/amazon-purchases.csv (loaded as the Harvard copy)."""

from datetime import date

import duckdb
import pytest
import yaml

from run_pipeline import main
from src.config import DEFAULT_CONFIG_PATH, load_config
from src.context import StageContext
from src.snapshots import snapshot_windows, snapshots_inactivity

S21 = date(2021, 10, 31)


def _config(folder):
    text = DEFAULT_CONFIG_PATH.read_text(encoding="utf-8")
    text = text.replace("analysis_source: kaggle", "analysis_source: harvard")
    text = text.replace("analysis_source_status: provisional", "analysis_source_status: canonical")
    cfg = yaml.safe_load(text)
    for key in ("panel_min_shoppers_per_year", "panel_min_multi_year_shoppers", "snapshot_category_min_shoppers",
                "category_rhythm_min_repeat_shoppers"):
        cfg["eligibility"][key] = 1
    cfg["category_types"]["min_shoppers"] = 1
    cfg["category_types"]["min_repeat_shoppers"] = 1
    cfg["inactivity"]["calibration_min_per_class"] = 1
    path = folder / "config.yaml"
    path.write_text(yaml.safe_dump(cfg, sort_keys=False), encoding="utf-8")
    return path


def _build(tmp_path_factory, name):
    folder = tmp_path_factory.mktemp(name)
    config = _config(folder)
    database = folder / "fixture.duckdb"
    assert main(["--fixtures", "--config", str(config), "--database", str(database)]) == 0
    return config, database


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    return _build(tmp_path_factory, "phase6")


@pytest.fixture(scope="module")
def db(built):
    con = duckdb.connect(str(built[1]), read_only=True)
    yield con
    con.close()


def _rows(db, sql, params=None):
    return db.execute(sql, params or []).fetchall()


def test_windows():
    windows = {w["snapshot_date"]: w for w in snapshot_windows(load_config())}
    oct19 = windows[date(2019, 10, 31)]
    assert (oct19["history_start"], oct19["extended_start"]) == (date(2018, 11, 1), date(2018, 1, 1))
    assert (oct19["outcome_end"], oct19["outcome_365_end"]) == (date(2020, 10, 31), date(2020, 10, 30))  # leap year
    sep19 = windows[date(2019, 9, 30)]
    assert sep19["extended_start"] is None and sep19["rhythm_start"] == date(2018, 10, 1)   # D-014
    oct21 = windows[S21]
    assert oct21["outcome_end"] == oct21["outcome_365_end"] == date(2022, 10, 31)
    assert windows[date(2022, 10, 31)]["is_scoring_only"]


def test_phase6_checks_pass(db):
    results = _rows(db, "SELECT check_name, passed FROM meta.analysis_checks WHERE phase = 6")
    assert len(results) == 9 and all(p for _, p in results), results


def test_october_2021_relationships(db):
    rows = {(c, k): r for c, k, r in _rows(
        db, "SELECT customer_id, category, recency_days FROM snap.category_snapshot "
            "WHERE snapshot_date = ? AND label_version = 'analysis'", [S21])}
    assert rows == {
        ("SYN-C001", "PET_FOOD"): 90,          # exactly 90 days: inactive (recency >= threshold)
        ("SYN-C001", "COFFEE"): 89,            # 89 days: active
        ("SYN-C002", "CALENDAR"): 327,
        ("SYN-C003", "HEADPHONES"): 235,
        ("SYN-C003", "CABLE_ACCESSORY"): 235,
        ("SYN-C004", "COFFEE"): 338,
    }


def test_october_2021_activity_elsewhere_and_returns(db):
    row = _rows(db, "SELECT inactive_relationships, inactive_active_elsewhere, accounts_with_inactive_category, "
                    "accounts_inactive_category_active_elsewhere, inactive_returned, inactive_holiday_returns "
                    "FROM mart.active_elsewhere WHERE snapshot_date = ? AND label_version = 'analysis'", [S21])
    # Pet food returns on 2021-11-01 (one day later, a holiday-season return); its account bought coffee 89 days ago.
    assert row == [(5, 1, 4, 1, 1, 1)]
    coffee = _rows(db, "SELECT returned_12m FROM outcome.category_outcome WHERE snapshot_date = ? "
                       "AND label_version = 'analysis' AND customer_id = 'SYN-C001' AND category = 'COFFEE'", [S21])
    assert coffee == [(True,)]                 # 2022-10-31: the last day of the outcome window counts


def test_october_2021_accounts(db):
    row = _rows(db, "SELECT eligible, flagged, flagged_returned FROM mart.inactivity_thresholds "
                    "WHERE level = 'account' AND snapshot_date = ? AND threshold_days = 90", [S21])
    assert row == [(4, 3, 3)]


def test_scoring_only_snapshot_has_features_but_no_outcomes(db):
    features = _rows(db, "SELECT COUNT(*) FROM snap.category_snapshot WHERE snapshot_date = DATE '2022-10-31'")[0][0]
    outcomes = _rows(db, "SELECT COUNT(*) FROM outcome.category_outcome WHERE snapshot_date = DATE '2022-10-31'")[0][0]
    assert features > 0 and outcomes == 0


def _rerun(config, database, statements):
    from src.config import resolve_path
    from src.core_model import _snapshot_dates_sql
    from src.db import run_sql_file, sql_params

    cfg = load_config(config)
    con = duckdb.connect(str(database))
    try:
        for sql in statements:
            con.execute(sql)
        # Keep the Phase 3 eligibility table in step with the changed purchases.
        run_sql_file(con, resolve_path(cfg, "sql_dir") / "11_category_eligibility.sql", {
            **sql_params(cfg), "snapshot_dates": _snapshot_dates_sql(cfg),
            "window_months": str(cfg["snapshots"]["feature_window_months"]),
            "min_shoppers": str(cfg["eligibility"]["snapshot_category_min_shoppers"]),
        })
        snapshots_inactivity(StageContext(cfg=cfg, con=con, raw_dir=None, mode="fixtures", run_id="rerun"))
        return con.execute(
            "SELECT * FROM snap.category_snapshot WHERE snapshot_date <= DATE '2021-10-31' "
            "ORDER BY snapshot_date, label_version, customer_id, category"
        ).fetchall(), con.execute(
            "SELECT snapshot_date, label_version, customer_id, category, returned_12m, returned_365d "
            "FROM outcome.category_outcome ORDER BY ALL"
        ).fetchall()
    finally:
        con.close()


def _purchase(customer, category, day, row):
    return [
        f"INSERT INTO core.fact_purchases (source_row, customer_id, order_date, product_id, source_category, category, "
        f"unit_price, quantity, purchase_value, is_repeated_row, repeat_copy_number, is_gift_card_candidate, "
        f"is_extreme_quantity, is_abnormal_price) VALUES ({row}, '{customer}', DATE '{day}', 'SYNPX{row}', '{category}', "
        f"'{category}', 5.00, 1, 5.00, FALSE, 1, FALSE, FALSE, FALSE)",
        f"INSERT INTO core.fact_customer_day VALUES ('{customer}', DATE '{day}', 1, 1, 5.00, 1, FALSE, 0)",
        f"INSERT INTO core.fact_customer_category_day VALUES ('{customer}', '{category}', DATE '{day}', 1, 1, 5.00)",
    ]


def test_future_purchases_never_change_history(tmp_path_factory):
    config, database = _build(tmp_path_factory, "leakage")
    before, _ = _rerun(config, database, [])
    after, _ = _rerun(config, database, _purchase("SYN-C002", "CALENDAR", "2022-06-01", 990001)
                      + _purchase("SYN-C003", "HEADPHONES", "2022-07-01", 990002))
    assert before == after


def test_leap_year_return_on_the_366th_day(tmp_path_factory):
    config, database = _build(tmp_path_factory, "leap")
    # SYN-C004 last bought the supplement on 2019-06-20; a return on 2020-10-31 is inside the 12 calendar months
    # after 2019-10-31 (366 days, because of 2020-02-29) but outside an exact 365-day window.
    _, outcomes = _rerun(config, database, _purchase("SYN-C004", "NUTRITIONAL_SUPPLEMENT", "2020-10-31", 990003))
    row = [o for o in outcomes if o[0] == date(2019, 10, 31) and o[1] == "analysis" and o[2] == "SYN-C004"
           and o[3] == "NUTRITIONAL_SUPPLEMENT"]
    assert row == [(date(2019, 10, 31), "analysis", "SYN-C004", "NUTRITIONAL_SUPPLEMENT", True, False)]


def test_matched_volume_rule_1_equals_the_90_day_rule(db):
    pairs = _rows(db, "SELECT m.expected_nonreturned, r.flagged_nonreturned FROM mart.overdue_rules_matched_volume AS m "
                      "JOIN mart.overdue_rules AS r USING (snapshot_date, label_version) "
                      "WHERE m.rule_order = 1 AND r.rule_order = 1")
    assert pairs and all(abs(a - b) < 1e-9 for a, b in pairs)


def test_interval_robustness_table(db):
    rows = _rows(db, "SELECT label_version, COUNT(*), COUNT(*) FILTER (WHERE uses_outcome_year) "
                     "FROM mart.category_interval_robustness GROUP BY 1")
    assert rows and all(n == 18 and leak == 2 for _, n, leak in rows)
