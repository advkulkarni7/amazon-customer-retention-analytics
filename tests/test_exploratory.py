"""Phase 4 on synthetic fixtures: LMDI decomposition, CPI adjustment, trends,
concentration and persistence. Expected totals are worked out by hand from
tests/fixtures/kaggle/amazon-purchases.csv (the default analysis source)."""

import math
from decimal import Decimal

import duckdb
import pytest

from run_pipeline import main
from src.exploratory import decompose, log_mean


@pytest.fixture(scope="module")
def db(tmp_path_factory):
    database = tmp_path_factory.mktemp("phase4") / "fixture.duckdb"
    assert main(["--fixtures", "--database", str(database)]) == 0
    con = duckdb.connect(str(database), read_only=True)
    yield con
    con.close()


def _rows(db, sql, params=None):
    return db.execute(sql, params or []).fetchall()


def test_log_mean_properties():
    assert log_mean(5.0, 5.0) == 5.0
    assert log_mean(2.0, 8.0) == pytest.approx(log_mean(8.0, 2.0))
    assert 2.0 < log_mean(2.0, 8.0) < 8.0
    assert log_mean(2.0, 8.0) == pytest.approx(6.0 / math.log(4.0))


def test_decomposition_is_exact():
    base = {"accounts": 100.0, "purchase_days": 2500.0, "units": 6000.0, "spending": 125000.0}
    compare = {"accounts": 104.0, "purchase_days": 2450.0, "units": 6100.0, "spending": 131000.0}
    rows = decompose(base, compare)
    factors, total = rows[:4], rows[4]
    assert math.prod(r["value_base"] for r in factors) == pytest.approx(base["spending"], rel=1e-12)
    assert math.prod(r["value_compare"] for r in factors) == pytest.approx(compare["spending"], rel=1e-12)
    assert sum(r["dollar_contribution"] for r in factors) == pytest.approx(compare["spending"] - base["spending"], abs=1e-6)
    assert total["dollar_contribution"] == compare["spending"] - base["spending"]


def test_decomposition_without_change_has_zero_contributions():
    same = {"accounts": 10.0, "purchase_days": 20.0, "units": 30.0, "spending": 40.0}
    assert all(abs(r["dollar_contribution"]) < 1e-12 for r in decompose(same, dict(same)))


def test_phase4_checks_pass(db):
    results = _rows(db, "SELECT check_name, passed FROM meta.analysis_checks WHERE phase = 4")
    assert len(results) == 7
    assert all(p for _, p in results), [n for n, p in results if not p]


def test_january_october_totals(db):
    rows = dict((y, s) for y, s in _rows(
        db, "SELECT year, spending_nominal FROM mart.period_trends WHERE period_type = 'January-October'"))
    # 2021: 39.99 + 4.99 + 6.50 + 24.00 + 9.99 (December and quarantined rows excluded)
    assert rows[2021] == Decimal("85.47")
    # 2022: 1999.99 + 2.50 x 120 + 4.99 + 10.49
    assert rows[2022] == Decimal("2315.47")
    change = _rows(db, "SELECT change_pct FROM mart.spending_decomposition WHERE is_headline AND basis = 'nominal' "
                       "AND variant = 'all valid records' AND factor = 'spending'")[0][0]
    assert change == pytest.approx(100 * (2315.47 / 85.47 - 1))


def test_incomplete_calendar_year_has_no_change(db):
    assert _rows(db, "SELECT nominal_change_pct, real_change_pct FROM mart.period_trends "
                     "WHERE period_type = 'calendar year' AND year = 2022") == [(None, None)]


def test_real_dollars_use_the_base_month(db):
    factor, cpi = _rows(db, "SELECT real_factor, cpi FROM core.cpi_monthly WHERE month_start = DATE '2022-10-01'")[0]
    assert float(factor) == 1.0 and cpi == Decimal("298.012")
    jan_2018 = _rows(db, "SELECT real_factor FROM core.cpi_monthly WHERE month_start = DATE '2018-01-01'")[0][0]
    assert float(jan_2018) == pytest.approx(298.012 / 247.867, rel=1e-9)


def test_monthly_real_spending_applies_the_factor(db):
    nominal, real, factor = _rows(db, "SELECT spending_nominal, spending_real, real_factor FROM mart.monthly_trends "
                                      "WHERE month_start = DATE '2018-01-01'")[0]
    assert nominal == Decimal("9.99")
    assert float(real) == pytest.approx(9.99 * float(factor), abs=0.005)


def test_concentration_and_persistence_tables(db):
    windows = _rows(db, "SELECT COUNT(DISTINCT window_end) FROM mart.spending_concentration")[0][0]
    assert windows == 4
    variants = {r[0] for r in _rows(db, "SELECT DISTINCT variant FROM mart.spending_concentration")}
    assert variants == {"original (nominal)", "original (real)", "excluding flagged records (real)",
                        "winsorized at p99 (real)", "winsorized at p99.9 (real)"}
    assert _rows(db, "SELECT COUNT(*) FROM mart.top_spender_persistence")[0][0] == 3
    curve = _rows(db, "SELECT MAX(cumulative_spending_share) FROM mart.concentration_curve")[0][0]
    assert curve == pytest.approx(1.0)
