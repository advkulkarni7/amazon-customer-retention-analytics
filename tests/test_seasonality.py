"""Phase 7 on synthetic fixtures: holiday cohorts, indices and checks. Panel and
eligibility thresholds are lowered to 1 (as in the Phase 3 and 6 tests).
Expected values are worked out by hand from tests/fixtures/amazon-purchases.csv."""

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
    folder = tmp_path_factory.mktemp("phase7")
    (folder / "config.yaml").write_text(yaml.safe_dump(cfg, sort_keys=False), encoding="utf-8")
    assert main(["--fixtures", "--config", str(folder / "config.yaml"), "--database", str(folder / "f.duckdb")]) == 0
    con = duckdb.connect(str(folder / "f.duckdb"), read_only=True)
    yield con
    con.close()


def _rows(db, sql):
    return db.execute(sql).fetchall()


def test_phase7_checks_pass(db):
    results = _rows(db, "SELECT check_name, passed FROM meta.analysis_checks WHERE phase = 7")
    assert len(results) == 5 and all(p for _, p in results), results


def test_calendar_buyer_returns_next_holiday_after_skipping(db):
    # SYN-C002 first bought a calendar on 2018-12-10, nothing in Jan-Oct 2019, again on 2019-12-12.
    row = _rows(db, "SELECT eligible, returned_jan_feb, returned_jan_oct, returned_next_holiday, "
                    "returned_next_holiday_skipping_jan_oct FROM mart.holiday_cohorts "
                    "WHERE label_version = 'analysis' AND category = 'CALENDAR' AND cohort = 'pooled'")
    assert row == [(1, 0, 0, 1, 1)]


def test_holiday_buyer_who_never_returns(db):
    # SYN-C004 bought coffee on 2020-11-27 (2020 season) and never again.
    row = _rows(db, "SELECT eligible, returned_jan_feb, returned_jan_oct, returned_next_holiday FROM mart.holiday_cohorts "
                    "WHERE label_version = 'analysis' AND category = 'COFFEE' AND cohort = 'pooled'")
    assert row == [(1, 0, 0, 0)]


def test_category_bought_only_in_the_holidays_has_no_finite_index(db):
    # Calendars were bought only in December, so January-October is empty: the index is undefined, not an error.
    assert _rows(db, "SELECT raw_index FROM mart.holiday_indices WHERE label_version = 'analysis' AND category = 'CALENDAR'") == [(None,)]


def test_variants_drop_promotion_days(db):
    days = dict(_rows(db, "SELECT variant_order, other_days FROM mart.holiday_index_variants GROUP BY ALL"))
    # 2018-2021 January-October days: 304 x 4 + 1 (2020 leap year) = 1,217; Prime Day 2018-2021 removes 8.
    assert days[1] == 1217 and days[2] == 1217 - 8


def test_month_of_year_index_has_twelve_months(db):
    assert _rows(db, "SELECT COUNT(*) FROM mart.month_of_year_index") == [(12,)]


def test_pool_bands_reaches_the_minimum():
    from src.seasonality import pool_bands

    bands = [(0, 50, 10, 5), (30, 20, 4, 1), (60, 15, 3, 1), (90, 40, 8, 2), (360, 5, 1, 1)]
    pooled = pool_bands(bands, 30, 30)
    assert [p[0] for p in pooled] == ["0–29", "30–89", "90–364"]      # 20 + 15 merged; the short tail joins the last band
    assert [p[1] for p in pooled] == [50, 35, 45]
    assert sum(p[2] for p in pooled) == 26
