"""Phase 10 on synthetic fixtures: forecast panel, one-step-ahead baselines and checks.

The forecast panel threshold is lowered to 1 shopper, so the panel is the categories
bought in both 2018 and 2019 in tests/fixtures/amazon-purchases.csv: CALENDAR and
COFFEE. Expected forecasts are worked out by hand from the fixture, and every
forecast is also recomputed with an independent Python implementation."""

from datetime import date

import duckdb
import pytest
import yaml

from run_pipeline import main
from src.config import DEFAULT_CONFIG_PATH, load_config
from src.forecasting import METHODS, forecast_periods


@pytest.fixture(scope="module")
def db(tmp_path_factory):
    text = DEFAULT_CONFIG_PATH.read_text(encoding="utf-8")
    text = text.replace("analysis_source: kaggle", "analysis_source: harvard")
    text = text.replace("analysis_source_status: provisional", "analysis_source_status: canonical")
    cfg = yaml.safe_load(text)
    cfg["eligibility"]["forecast_min_shoppers"] = 1
    cfg["modeling"]["bootstrap_resamples"] = 20
    folder = tmp_path_factory.mktemp("phase10")
    (folder / "config.yaml").write_text(yaml.safe_dump(cfg, sort_keys=False), encoding="utf-8")
    assert main(["--fixtures", "--config", str(folder / "config.yaml"), "--database", str(folder / "f.duckdb")]) == 0
    con = duckdb.connect(str(folder / "f.duckdb"), read_only=True)
    yield con
    con.close()


def _forecasts(db, version, category, month):
    return dict(db.execute(
        "SELECT method_order, forecast FROM mart.fact_forecast WHERE label_version = ? AND category = ? "
        "AND month_start = ?", [version, category, month]).fetchall())


def test_phase10_checks_pass(db):
    results = db.execute("SELECT check_name, passed FROM meta.analysis_checks WHERE phase = 10").fetchall()
    assert len(results) == 7 and all(p for _, p in results), results


def test_panel_holds_categories_bought_in_both_panel_years(db):
    for version in ("source", "analysis"):
        panel = [r[0] for r in db.execute("SELECT category FROM mart.forecast_panel WHERE label_version = ? "
                                          "ORDER BY 1", [version]).fetchall()]
        assert panel == ["CALENDAR", "COFFEE"], version


def test_hand_computed_forecasts(db):
    # COFFEE: one purchase-day in August 2021 and none in June, July or September 2021.
    assert db.execute("SELECT actual FROM mart.fact_forecast WHERE label_version = 'analysis' AND category = 'COFFEE' "
                      "AND month_start = DATE '2021-09-01' AND method_order = 1").fetchone()[0] == 0
    f = _forecasts(db, "analysis", "COFFEE", date(2021, 9, 1))
    assert f[1] == 1 and f[2] == 0
    assert f[3] == pytest.approx(1 / 3) and f[4] == pytest.approx(1 / 6)
    # CALENDAR: bought in December 2018, 2019 and 2020 only.
    f = _forecasts(db, "analysis", "CALENDAR", date(2020, 12, 1))
    assert (f[1], f[2], f[3]) == (0, 1, 0) and f[4] == pytest.approx(0.5)
    f = _forecasts(db, "analysis", "CALENDAR", date(2021, 1, 1))
    assert (f[1], f[2]) == (1, 0) and f[3] == pytest.approx(1 / 3) and f[4] == pytest.approx(1 / 6)


def _reference(series: list[int], lag: int, k: int, weight: float) -> list[tuple[float, float, float, float] | None]:
    """Independent one-step-ahead baselines for one category's monthly series."""
    out = []
    for i in range(len(series)):
        if i < max(lag, k):
            out.append(None)
            continue
        seasonal, ma = series[i - lag], sum(series[i - k:i]) / k
        out.append((series[i - 1], seasonal, ma, weight * seasonal + (1 - weight) * ma))
    return out


def test_every_forecast_matches_an_independent_implementation(db):
    cfg = load_config()
    f = cfg["forecasting"]
    grid = db.execute("SELECT label_version, category, month_start, purchase_days FROM mart.forecast_grid "
                      "ORDER BY 1, 2, 3").fetchall()
    stored = {(v, c, m, o): x for v, c, m, o, x in db.execute(
        "SELECT label_version, category, month_start, method_order, forecast FROM mart.fact_forecast").fetchall()}
    checked = 0
    for key in sorted({(v, c) for v, c, _, _ in grid}):
        rows = [(m, y) for v, c, m, y in grid if (v, c) == key]
        ref = _reference([y for _, y in rows], int(f["seasonal_lag_months"]), int(f["moving_average_months"]),
                         float(f["blend_seasonal_weight"]))
        for (month, _), r in zip(rows, ref):
            for order in range(1, len(METHODS) + 1):
                if (*key, month, order) in stored:
                    assert r is not None and stored[(*key, month, order)] == pytest.approx(r[order - 1])
                    checked += 1
    assert checked == len(stored) > 0


def test_wape_and_bias_follow_their_definitions(db):
    for version, period, method, wape, bias in db.execute(
            "SELECT label_version, period, method_order, wape, bias FROM mart.forecast_accuracy "
            "WHERE scope = 'all panel categories' AND period_type = 'period'").fetchall():
        rows = db.execute(
            "SELECT f.actual, f.forecast FROM mart.fact_forecast AS f WHERE label_version = ? AND method_order = ? "
            "AND YEAR(month_start) = ?", [version, method, int(period[-4:])]).fetchall()
        total = sum(a for a, _ in rows)
        if total:
            assert wape == pytest.approx(sum(abs(fc - a) for a, fc in rows) / total)
            assert bias == pytest.approx(sum(fc - a for a, fc in rows) / total)


def test_labelling_share_counts_records_without_a_category(db):
    # One record on 2020-06-15 has no category in the fixture.
    missing, share, records = db.execute(
        "SELECT missing_category_records, labelled_share, records FROM mart.forecast_labelling "
        "WHERE month_start = DATE '2020-06-01'").fetchone()
    assert missing == 1 and share == pytest.approx(1 - 1 / records)


def test_reporting_windows_follow_the_configuration():
    rows = forecast_periods(load_config())
    assert [(label, kind) for _, label, kind, _, _ in rows] == [
        ("2020", "period"), ("2021", "period"), ("January–October 2022", "period"),
        ("November–December 2020", "holiday months"), ("November–December 2021", "holiday months"),
        ("January–October 2020", "january to comparison month"), ("January–October 2021", "january to comparison month")]
    assert rows[3][3:] == (date(2020, 11, 1), date(2020, 12, 31))
    assert rows[5][3:] == (date(2020, 1, 1), date(2020, 10, 31))


def test_method_by_type_is_chosen_on_the_earlier_period(db):
    cfg = load_config()
    choice = cfg["forecasting"]["type_method_choice"]
    rows = db.execute("SELECT label_version, scope, chosen_method_order, chosen_on, evaluated_on FROM "
                      "mart.forecast_type_choice WHERE scope_order = 1").fetchall()
    assert rows
    for version, scope, chosen, chosen_on, evaluated_on in rows:
        assert (chosen_on, evaluated_on) == (choice["choose_on"], choice["evaluate_on"])
        best = db.execute("SELECT method_order FROM mart.forecast_accuracy WHERE label_version = ? AND scope = ? "
                          "AND period = ? ORDER BY wape, method_order LIMIT 1", [version, scope, chosen_on]).fetchone()[0]
        assert chosen == best, (version, scope)
    combined = db.execute("SELECT COUNT(*) FROM mart.forecast_type_choice WHERE scope_order = 0").fetchone()[0]
    assert combined == 2                                  # one combined row per label version


def test_panel_structure_counts_every_account_once(db):
    first, last, accounts = db.execute(
        "SELECT SUM(first_observed), SUM(last_observed), (SELECT COUNT(DISTINCT customer_id) FROM core.fact_customer_day) "
        "FROM mart.panel_structure").fetchone()
    assert first == last == accounts
