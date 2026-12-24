"""Benchmark checks against the real database (docs/requirements.md, Section 25).

These tests read the latest successful real-data run in database/amazon_analytics.duckdb
and compare it with tests/benchmarks.yaml (tolerances: decision D-020). They are
skipped when the real database has not been built, for example in GitHub Actions.
The pipeline itself never reads the benchmarks.
"""

from pathlib import Path

import duckdb
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
DATABASE = ROOT / "database" / "amazon_analytics.duckdb"
BENCHMARKS = yaml.safe_load((ROOT / "tests" / "benchmarks.yaml").read_text(encoding="utf-8"))


def _latest_raw_profiles():
    """Raw purchase profiles from the latest successful real run, keyed by source."""
    if not DATABASE.is_file():
        return None
    con = duckdb.connect(str(DATABASE), read_only=True)
    try:
        tables = {r[0] for r in con.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'meta'"
        ).fetchall()}
        if "raw_purchase_profile" not in tables:
            return None
        rows = con.execute(
            """
            SELECT p.source, p.records, p.participants
            FROM meta.raw_purchase_profile AS p
            JOIN meta.pipeline_runs AS r USING (run_id)
            WHERE r.mode = 'real' AND r.status = 'succeeded'
              AND r.started_at = (
                  SELECT MAX(r2.started_at)
                  FROM meta.pipeline_runs AS r2
                  JOIN meta.raw_purchase_profile AS p2 USING (run_id)
                  WHERE r2.mode = 'real' AND r2.status = 'succeeded'
              )
            """
        ).fetchall()
    finally:
        con.close()
    return {source: {"records": records, "participants": participants} for source, records, participants in rows} or None


PROFILES = _latest_raw_profiles()
pytestmark = pytest.mark.skipif(PROFILES is None, reason="real database not built yet")


@pytest.mark.parametrize("source", ["kaggle", "harvard"])
def test_raw_counts_match_benchmarks(source):
    if source not in PROFILES:
        pytest.skip(f"{source} copy not loaded")
    expected = BENCHMARKS["dataset"]
    assert PROFILES[source]["records"] == expected["raw_purchase_records"]
    assert PROFILES[source]["participants"] == expected["raw_participants"]


# ---------------------------------------------------------------------------
# Phase 2 exit check: dataset benchmarks (analysis source of the latest run;
# provisional while it is the Kaggle copy, decision D-031).
# ---------------------------------------------------------------------------

def _latest_phase2():
    if not DATABASE.is_file():
        return None
    con = duckdb.connect(str(DATABASE), read_only=True)
    try:
        tables = {r[0] for r in con.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'meta'"
        ).fetchall()}
        if "dataset_summary" not in tables:
            return None
        run = con.execute(
            """
            SELECT r.run_id FROM meta.pipeline_runs AS r JOIN meta.dataset_summary AS d USING (run_id)
            WHERE r.mode = 'real' AND r.status = 'succeeded' ORDER BY r.started_at DESC LIMIT 1
            """
        ).fetchone()
        if run is None:
            return None
        cursor = con.execute("SELECT * FROM meta.dataset_summary WHERE run_id = ?", [run[0]])
        summary = dict(zip([d[0] for d in cursor.description], cursor.fetchone()))
        summary["missing_rate_by_year"] = dict(con.execute(
            "SELECT YEAR(order_month), 100.0 * SUM(missing_category) / SUM(records) "
            "FROM meta.dq_missingness_by_month WHERE run_id = ? GROUP BY 1", [run[0]]
        ).fetchall())
        summary["first_observed"] = dict(con.execute(
            "SELECT first_observed_year, participants FROM meta.dq_first_observed WHERE run_id = ?", [run[0]]
        ).fetchall())
    finally:
        con.close()
    return summary


PHASE2 = _latest_phase2()
phase2 = pytest.mark.skipif(PHASE2 is None, reason="Phase 2 has not run on real data")


@phase2
def test_analytical_dataset_matches_benchmarks():
    expected = BENCHMARKS["dataset"]
    assert PHASE2["valid_records"] == expected["analytical_purchase_records"]
    assert PHASE2["valid_participants"] == expected["analytical_participants"]
    assert PHASE2["analysis_months"] == expected["analytical_months"]
    assert float(PHASE2["valid_spending"]) == pytest.approx(expected["analytical_spending"], abs=0.005)
    assert PHASE2["named_categories"] == expected["named_categories"]
    assert PHASE2["missing_category_records"] == expected["missing_categories"]
    assert PHASE2["customer_purchase_days"] == expected["customer_purchase_days"]


@phase2
def test_missing_category_rates_match_benchmarks():
    expected = BENCHMARKS["dataset"]
    rates = PHASE2["missing_rate_by_year"]
    assert round(rates[2018], 2) == expected["missing_category_rate_2018_pct"]
    assert round(rates[2022], 2) == expected["missing_category_rate_2022_jan_oct_pct"]  # 2022 = Jan-Oct


@phase2
def test_first_observed_participants_match_benchmarks():
    assert PHASE2["first_observed"] == BENCHMARKS["dataset"]["first_observed_participants_by_year"]


# ---------------------------------------------------------------------------
# Phase 3 exit check: category panel benchmarks on the labels as delivered.
# ---------------------------------------------------------------------------

def _latest_panel():
    if not DATABASE.is_file():
        return None
    con = duckdb.connect(str(DATABASE), read_only=True)
    try:
        tables = {r[0] for r in con.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'meta'"
        ).fetchall()}
        if "panel_summary" not in tables:
            return None
        row = con.execute(
            """
            SELECT p.panel_categories, p.panel_records, p.panel_spending, p.total_spending
            FROM meta.panel_summary AS p JOIN meta.pipeline_runs AS r USING (run_id)
            WHERE r.mode = 'real' AND r.status = 'succeeded' AND p.label_version = 'source'
            ORDER BY r.started_at DESC LIMIT 1
            """
        ).fetchone()
    finally:
        con.close()
    return row


PANEL = _latest_panel()


@pytest.mark.skipif(PANEL is None, reason="Phase 3 has not run on real data")
def test_category_panel_matches_benchmarks():
    expected = BENCHMARKS["category_panel"]
    categories, records, spending, total = PANEL
    assert categories == expected["core_categories"]
    assert records == expected["core_purchase_records"]
    assert round(100 * float(spending) / float(total), 2) == expected["core_spending_share_pct"]


# ---------------------------------------------------------------------------
# Phase 4 exit check: January-October 2022 vs 2021, nominal and real.
# ---------------------------------------------------------------------------

def _latest_decomposition():
    if not DATABASE.is_file():
        return None
    con = duckdb.connect(str(DATABASE), read_only=True)
    try:
        tables = {r[0] for r in con.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'mart'"
        ).fetchall()}
        if "spending_decomposition" not in tables:
            return None
        return dict(con.execute(
            "SELECT basis, change_pct FROM mart.spending_decomposition WHERE is_headline AND factor = 'spending' "
            "AND variant = 'all valid records'"
        ).fetchall())
    finally:
        con.close()


DECOMPOSITION = _latest_decomposition()


@pytest.mark.skipif(DECOMPOSITION is None, reason="Phase 4 has not run on real data")
def test_spending_change_matches_benchmarks():
    other = BENCHMARKS["other"]
    assert round(DECOMPOSITION["nominal"], 2) == other["spending_change_jan_oct_2022_vs_2021_nominal_pct"]["value"]
    assert round(DECOMPOSITION["real"], 2) == other["spending_change_jan_oct_2022_vs_2021_real_pct"]["value"]


# ---------------------------------------------------------------------------
# Phase 5 cross-checks (owner, original analysis; delivered labels).
# ---------------------------------------------------------------------------

def _latest_retention():
    if not DATABASE.is_file():
        return None
    con = duckdb.connect(str(DATABASE), read_only=True)
    try:
        tables = {r[0] for r in con.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'mart'"
        ).fetchall()}
        if "category_repeat_rates" not in tables:
            return None
        rates = con.execute(
            "SELECT scope, group_name, horizon_days, adopters, repeat_rate FROM mart.category_repeat_rates "
            "WHERE label_version = 'source' AND cohort = 'adopted 2019-01 to 2021-10' AND scope IN ('panel', 'category')"
        ).fetchall()
        gaps = dict(con.execute(
            "SELECT category, interval_median FROM mart.purchase_cycles WHERE scope = 'category' AND label_version = 'source'"
        ).fetchall())
    finally:
        con.close()
    return {"rates": {(s, g, h): (n, r) for s, g, h, n, r in rates}, "gaps": gaps}


RETENTION = _latest_retention()


@pytest.mark.skipif(RETENTION is None, reason="Phase 5 has not run on real data")
def test_retention_cross_checks():
    expected = BENCHMARKS["retention_cross_checks"]
    rates = RETENTION["rates"]
    adopters, r90 = rates[("panel", "all panel categories", 90)]
    assert adopters == expected["panel_first_purchases_2019_01_to_2021_10"]
    assert round(100 * r90, 2) == expected["panel_repeat_90_pct"]
    assert round(100 * rates[("panel", "all panel categories", 365)][1], 2) == expected["panel_repeat_365_pct"]
    for category, values in expected["categories"].items():
        assert round(100 * rates[("category", category, 90)][1], 2) == values["repeat_90_pct"]
        assert round(100 * rates[("category", category, 365)][1], 2) == values["repeat_365_pct"]
        if "median_gap_days" in values:
            assert RETENTION["gaps"][category] == values["median_gap_days"]


# ---------------------------------------------------------------------------
# Phase 6: October 2021 snapshot benchmarks (Section 25) and the owner's
# cross-checks, on delivered labels.
# ---------------------------------------------------------------------------

def _latest_snapshots():
    if not DATABASE.is_file():
        return None
    con = duckdb.connect(str(DATABASE), read_only=True)
    try:
        tables = {r[0] for r in con.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'mart'"
        ).fetchall()}
        if "active_elsewhere" not in tables:
            return None
        q = lambda sql: con.execute(sql).fetchall()  # noqa: E731
        return {
            "active": q("SELECT * FROM mart.active_elsewhere WHERE label_version = 'source' AND snapshot_date = DATE '2021-10-31'"),
            "active_cols": [d[0] for d in con.execute("SELECT * FROM mart.active_elsewhere LIMIT 0").description],
            "thresholds": q("SELECT level, snapshot_date, threshold_days, eligible, flagged, flagged_returned, "
                            "flagged_nonreturned, precision FROM mart.inactivity_thresholds "
                            "WHERE label_version IN ('source', 'all purchases')"),
            "same_product": q("SELECT returners_complete_ids, exact_any FROM mart.same_product_returns "
                              "WHERE label_version = 'source' AND snapshot_date = DATE '2021-10-31'"),
            "coverage": q("SELECT share_rhythm_eligible_12m, share_rhythm_eligible_22m FROM mart.extended_history_features "
                          "WHERE label_version = 'source' AND snapshot_date = DATE '2021-10-31'"),
            "extended": q("SELECT snapshot_date, history_group, return_rate_365d FROM mart.extended_history "
                          "WHERE label_version = 'source'"),
        }
    finally:
        con.close()


SNAPSHOTS = _latest_snapshots()
phase6 = pytest.mark.skipif(SNAPSHOTS is None, reason="Phase 6 has not run on real data")


@phase6
def test_october_2021_snapshot_matches_benchmarks():
    b = BENCHMARKS["snapshot_2021_10_31"]
    a = dict(zip(SNAPSHOTS["active_cols"], SNAPSHOTS["active"][0]))
    assert a["eligible_relationships"] == b["eligible_relationships"]
    assert a["eligible_accounts"] == b["eligible_accounts"]
    assert a["inactive_relationships"] == b["inactive_90_relationships"]
    assert a["accounts_with_inactive_category"] == b["accounts_with_inactive_category"]
    assert round(100 * a["accounts_with_inactive_category"] / a["eligible_accounts"], 2) == b["accounts_with_inactive_category_pct"]
    assert a["accounts_inactive_category_active_elsewhere"] == b["accounts_active_elsewhere"]
    assert round(100 * a["accounts_inactive_category_active_elsewhere"] / a["accounts_with_inactive_category"], 2) == b["accounts_active_elsewhere_pct"]
    assert round(100 * a["accounts_active_recently"] / a["eligible_accounts"], 2) == b["overall_active_rate_pct"]
    assert a["inactive_returned"] == b["inactive_returning_within_year"]
    assert a["inactive_holiday_returns"] == b["inactive_holiday_returns"]
    complete, exact = SNAPSHOTS["same_product"][0]
    assert (exact, complete) == (b["exact_product_repeat_returners"], b["returners_with_complete_product_ids"])
    assert round(100 * exact / complete, 2) == b["exact_product_repeat_pct"]
    r12, r22 = SNAPSHOTS["coverage"][0]
    assert round(100 * r12, 2) == b["inactive_with_3plus_purchase_days_12m_pct"]
    assert round(100 * r22, 2) == b["inactive_with_3plus_purchase_days_22m_pct"]


@phase6
def test_inactivity_cross_checks():
    x = BENCHMARKS["inactivity_cross_checks"]
    rows = {(lv, str(d), t): (e, f, r, n, p) for lv, d, t, e, f, r, n, p in SNAPSHOTS["thresholds"]}
    for day, v in x["customer_level"].items():
        e, f, r, _, _ = rows[("account", day, 90)]
        assert (e, f, r) == (v["eligible"], v["inactive_90"], v["returned"])
    for t, v in x["thresholds_2021_10_31"].items():
        _, f, r, _, _ = rows[("relationship", "2021-10-31", t)]
        assert (f, r) == (v["flagged"], v["returned"])
    _, _, _, n, p = rows[("relationship", "2021-10-31", 90)]
    assert n == x["fixed_90_day_rule_correct_nonreturns_2021_10_31"]
    assert round(100 * p, 2) == x["fixed_90_day_rule_precision_2021_10_31_pct"]
    a = dict(zip(SNAPSHOTS["active_cols"], SNAPSHOTS["active"][0]))
    assert a["inactive_active_elsewhere"] == x["inactive_relationships_active_elsewhere_2021_10_31"]
    ext = {(str(d), g): r for d, g, r in SNAPSHOTS["extended"]}
    for day, v in x["one_purchase_day_return_pct_365_days"].items():
        assert round(100 * ext[(day, "earlier category history")], 2) == v["with_earlier_history"]
        assert round(100 * ext[(day, "no earlier category history")], 2) == v["without_earlier_history"]


# ---------------------------------------------------------------------------
# Phase 6 robustness (D-045) and Phase 7 seasonality benchmarks and cross-checks.
# ---------------------------------------------------------------------------

def _latest_mart(query_map):
    if not DATABASE.is_file():
        return None
    con = duckdb.connect(str(DATABASE), read_only=True)
    try:
        tables = {r[0] for r in con.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'mart'").fetchall()}
        if not all(t in tables for t in query_map["requires"]):
            return None
        return {k: con.execute(q).fetchall() for k, q in query_map.items() if k != "requires"}
    finally:
        con.close()


ROBUSTNESS = _latest_mart({
    "requires": ["category_interval_robustness", "overdue_rules_matched_volume"],
    "variants": "SELECT label_version, variant_order, expected_nonreturned, fixed_rule_nonreturned "
                "FROM mart.category_interval_robustness",
    "rule5": "SELECT label_version, expected_nonreturned FROM mart.overdue_rules_matched_volume "
             "WHERE rule_order = 5 AND snapshot_date = DATE '2021-10-31'",
})


@pytest.mark.skipif(ROBUSTNESS is None, reason="Phase 6 robustness has not run on real data")
def test_category_interval_robustness():
    rule5 = dict(ROBUSTNESS["rule5"])
    for version in ("source", "analysis"):
        rows = [r for r in ROBUSTNESS["variants"] if r[0] == version]
        assert len(rows) == 18                                    # the official definition and 17 alternatives
        official = next(r for r in rows if r[1] == 0)
        assert abs(official[2] - rule5[version]) < 1e-9           # the official figure is rule 5
        assert all(r[2] < r[3] for r in rows)                     # every definition ranks below the 90-day rule


SEASONALITY = _latest_mart({
    "requires": ["holiday_summary", "holiday_indices", "holiday_cohorts"],
    "summary": "SELECT panel_index, panel_categories_raw_at_threshold, panel_categories_adjusted_at_threshold, "
               "calendar_adjusted_index FROM mart.holiday_summary WHERE variant_order = 1 AND label_version = 'source'",
    "indices": "SELECT category, raw_index FROM mart.holiday_indices WHERE label_version = 'source'",
    "cohorts": "SELECT category, eligible, returned_jan_feb, returned_next_holiday, returned_next_holiday_skipping_jan_oct "
               "FROM mart.holiday_cohorts WHERE label_version = 'source' AND cohort = 'pooled'",
})
phase7 = pytest.mark.skipif(SEASONALITY is None, reason="Phase 7 has not run on real data")


@phase7
def test_seasonality_matches_benchmarks():
    b = BENCHMARKS["seasonality"]
    panel_index, raw2, adjusted2, calendar = SEASONALITY["summary"][0]
    assert round(panel_index, 3) == b["overall_panel_holiday_index"]
    assert raw2 == b["categories_raw_holiday_index_ge_2"]
    assert adjusted2 == b["categories_panel_adjusted_index_ge_2"]
    assert round(calendar, 2) == b["calendar_panel_adjusted_holiday_index"]
    cohorts = {c: rest for c, *rest in SEASONALITY["cohorts"]}
    _, _, next_holiday, skipped = cohorts["CALENDAR"]
    assert (next_holiday, skipped) == (b["calendar_next_holiday_returners"], b["calendar_next_holiday_returners_skipped_jan_oct"])


@phase7
def test_seasonality_cross_checks():
    x = BENCHMARKS["seasonality_cross_checks"]
    indices = dict(SEASONALITY["indices"])
    for category, value in x["raw_holiday_index"].items():
        assert round(indices[category], 2) == value, category
    cohorts = {c: rest for c, *rest in SEASONALITY["cohorts"]}
    for category, v in x["holiday_cohorts"].items():
        n, jf, nh, sk = cohorts[category]
        assert n == v["eligible"], category
        assert round(100 * jf / n, 2) == v["jan_feb_pct"]
        assert round(100 * nh / n, 2) == v["next_holiday_pct"]
        assert round(100 * sk / n, 2) == v["next_holiday_skipping_pct"]


# ---------------------------------------------------------------------------
# Phase 8 account composition and customer value.
# ---------------------------------------------------------------------------

COMPOSITION = _latest_mart({
    "requires": ["account_composition", "multi_state_shipping", "top_decile_sharing", "customer_value"],
    "groups": "SELECT dimension, group_value, participants, median_purchase_days, median_spending, mean_purchase_days "
              "FROM mart.account_composition",
    "multi_state": "SELECT shoppers_with_several_states FROM mart.multi_state_shipping",
    "latest": "SELECT top_accounts, top_shared, top_shared_share FROM mart.top_decile_sharing",
    "value": "SELECT accounts, top_accounts, top_share_of_base_spending, top_share_of_next_year_spending, top_shared, "
             "top_shared_share, shared_share_of_top_next_year_spending FROM mart.customer_value "
             "WHERE snapshot_date = DATE '2021-10-31' AND variant_order = 1",
})
phase8 = pytest.mark.skipif(COMPOSITION is None, reason="Phase 8 has not run on real data")


@phase8
def test_account_composition_matches_benchmarks():
    b = BENCHMARKS["account_composition"]
    _, _, latest_share = COMPOSITION["latest"][0]
    assert round(100 * latest_share, 2) == b["shared_share_latest_top_decile_pct"]
    _, top, _, _, shared, shared_share, shared_next = COMPOSITION["value"][0]
    assert (top, shared) == (b["top_decile_2021_accounts"], b["top_decile_2021_shared_accounts"])
    assert round(100 * shared_share, 2) == b["top_decile_2021_shared_pct"]
    assert round(100 * shared_next, 2) == b["top_decile_2021_shared_subsequent_spend_pct"]


@phase8
def test_account_composition_cross_checks():
    x = BENCHMARKS["account_composition_cross_checks"]
    groups = {(d, g): rest for d, g, *rest in COMPOSITION["groups"]}
    for group, v in x["sharing"].items():
        n, mpd, msp, apd = groups[("account sharing", group)]
        assert n == v["participants"] and mpd == v["median_purchase_days"], group
        assert round(float(msp), 2) == v["median_spending"] and round(apd, 2) == v["mean_purchase_days"], group
    total = groups[("all participants", "all")][0]
    assert round(100 * groups[("account sharing", "shared")][0] / total, 2) == x["shared_pct"]
    for group, v in x["self_reported_frequency"].items():
        n, mpd, _, _ = groups[("self-reported shopping frequency", group)]
        assert (n, mpd) == (v["participants"], v["median_purchase_days"]), group
    matched = 0
    for group, v in x["state_density"].items():
        n, mpd, _, _ = groups[("state density tier", group)]
        assert (n, mpd) == (v["participants"], v["median_purchase_days"]), group
        matched += n
    assert matched == x["matched_to_state"]
    assert COMPOSITION["multi_state"][0][0] == x["multi_state_shippers"]
    accounts, top, base_share, next_share, *_ = COMPOSITION["value"][0]
    t = x["top_decile_2021"]
    assert (accounts, top) == (t["accounts"], t["top_accounts"])
    assert round(100 * base_share, 2) == t["share_of_spending_pct"]
    assert round(100 * next_share, 2) == t["share_of_next_year_spending_pct"]


# ---------------------------------------------------------------------------
# Phase 9 prediction and targeting (original labels; tolerances D-020).
# ---------------------------------------------------------------------------

MODELS9 = _latest_mart({
    "requires": ["model_performance", "model_gains", "targeting_policy", "holiday_shopper_targeting"],
    "perf": "SELECT objective, population, model, relationships, positives, auc, top10_return_rate, "
            "top10_non_return_precision, base_rate, mean_predicted, supported_categories, within_category_mean_auc "
            "FROM mart.model_performance WHERE label_version = 'source' AND stage = 'benchmark'",
    "gain": "SELECT auc_gain, ci_low, ci_high FROM mart.model_gains WHERE label_version = 'source' AND objective = 'annual' "
            "AND subset = 'all relationships' AND model = 'extended_history'",
    "four": "SELECT approach, precision FROM mart.targeting_policy WHERE label_version = 'source' "
            "AND category_set = 'four-category benchmark' AND policy = 'one category per account' "
            "AND volume_label = '500 accounts'",
    "shoppers": "SELECT accounts, expected_returns, return_rate FROM mart.holiday_shopper_targeting "
                "WHERE label_version = 'source' AND approach = 'seasonal' ORDER BY accounts",
})
phase9 = pytest.mark.skipif(MODELS9 is None, reason="Phase 9 has not run on real data")
TOL = BENCHMARKS["tolerances"]


def _perf(objective, population="inactive"):
    return {r[2]: r for r in MODELS9["perf"] if r[0] == objective and r[1] == population}


def _approx(value, benchmark):
    """Values marked 'about': within one unit of the last stated decimal place."""
    target = benchmark["value"]
    places = len(str(target).split(".")[1]) if "." in str(target) else 0
    return abs(value - target) <= 10 ** -places + 1e-12


@phase9
def test_annual_models_match_benchmarks():
    b, p = BENCHMARKS["annual_return_models_2021"], _perf("annual")
    for model in ("recency", "category_repeat_rate", "behavioral", "behavioral_category", "extended_history"):
        assert abs(p[model][5] - b[f"auc_{model}"]) <= TOL["auc"], model
    gain, low, high = MODELS9["gain"][0]
    assert abs(gain - b["paired_auc_gain_extended_vs_behavioral_category"]) <= TOL["auc_paired_gain"]
    assert low > 0                                                    # the bootstrap interval excludes zero (A3)
    assert p["behavioral_category"][10] == b["within_category_supported_categories"]
    assert _approx(p["behavioral_category"][11], b["within_category_mean_auc_behavioral_category"])
    assert _approx(p["extended_history"][11], b["within_category_mean_auc_extended_history"])


@phase9
def test_top_decile_precision_matches_benchmarks():
    b, p = BENCHMARKS["top_decile_non_return_precision_pct"], _perf("annual")
    assert round(100 * (1 - p["recency"][8]), 2) == b["population_average"]
    for model in ("recency", "category_repeat_rate", "behavioral_category", "extended_history"):
        assert abs(100 * p[model][7] - b[model]) <= TOL["precision_points"], model


@phase9
def test_four_category_benchmark():
    b, four = BENCHMARKS["four_category_500_accounts_non_return_precision_pct"], dict(MODELS9["four"])
    for approach in ("recency", "behavioral", "extended_history"):
        assert abs(100 * four[approach] - b[approach]) <= TOL["precision_points"], approach


@phase9
def test_holiday_model_matches_benchmark_and_cross_checks():
    x, p = BENCHMARKS["holiday_model_cross_checks_2021"], _perf("holiday")
    seasonal = p["seasonal"]
    assert (seasonal[3], seasonal[4]) == (x["inactive_relationships"], x["holiday_returners"])
    assert round(100 * seasonal[8], 2) == x["holiday_return_pct"]
    for model, value in x["auc"].items():
        assert abs(p[model][5] - value) <= TOL["auc"], model
    for model, value in x["top_decile_holiday_return_pct"].items():
        assert abs(100 * p[model][6] - value) <= TOL["precision_points"], model
    assert round(100 * seasonal[9], 2) == x["seasonal_mean_predicted_uncalibrated_pct"]
    assert _approx(seasonal[6] / seasonal[8], BENCHMARKS["other"]["holiday_model_top_decile_lift_uncalibrated"])
    shoppers = {n: rate for n, _, rate in MODELS9["shoppers"]}
    for row in x["one_category_per_shopper"]:
        assert abs(100 * shoppers[row["shoppers"]] - row["return_pct"]) <= TOL["precision_points"], row


@phase9
def test_context_models_on_all_eligible_relationships():
    x, p = BENCHMARKS["context_models_all_eligible_2021"], _perf("annual", "all")
    for model, value in x["auc"].items():
        assert abs(p[model][5] - value) <= TOL["auc"], model


# ---------------------------------------------------------------------------
# Phase 10 forecasting (original labels; tolerance D-020: WAPE within 0.5 points
# for the Section 25 value; the owner's cross-checks at their stated precision).
# ---------------------------------------------------------------------------

FORECAST10 = _latest_mart({
    "requires": ["forecast_panel", "forecast_accuracy"],
    "panel": "SELECT COUNT(*) FROM mart.forecast_panel WHERE label_version = 'source'",
    "wape": "SELECT period_order, method_order, wape FROM mart.forecast_accuracy WHERE label_version = 'source' "
            "AND scope = 'all panel categories' AND period_type = 'period'",
})
phase10 = pytest.mark.skipif(FORECAST10 is None, reason="Phase 10 has not run on real data")
FORECAST_PERIODS = {"2020": 1, "2021": 2, "2022_jan_oct": 3}
FORECAST_METHODS = {"previous_month": 1, "previous_year_month": 2, "moving_average": 3, "blend": 4}


@phase10
def test_blended_forecast_wape_matches_benchmark():
    wape = {(p, m): w for p, m, w in FORECAST10["wape"]}
    b = BENCHMARKS["other"]["blended_forecast_wape_2022_jan_oct_pct"]
    assert abs(100 * wape[(FORECAST_PERIODS["2022_jan_oct"], FORECAST_METHODS["blend"])] - b["value"]) \
        <= TOL["wape_points"]


@phase10
def test_forecast_cross_checks():
    x = BENCHMARKS["forecast_cross_checks"]
    assert FORECAST10["panel"][0][0] == x["panel_categories"]
    wape = {(p, m): w for p, m, w in FORECAST10["wape"]}
    for period, methods in x["wape_pct"].items():
        for method, value in methods.items():
            got = 100 * wape[(FORECAST_PERIODS[period], FORECAST_METHODS[method])]
            assert round(got, 2) == value, (period, method, got)


# ---------------------------------------------------------------------------
# Phase 11 campaign economics (owner's cross-checks; money to the cent).
# ---------------------------------------------------------------------------

ECONOMICS11 = _latest_mart({
    "requires": ["economics_scenarios", "experiment_sizing"],
    "worked": "SELECT control_purchases, treatment_purchases, incremental_purchases, incremental_spending, "
              "contribution_before_costs, coupon_cost, contact_cost_total, net_contribution, break_even_rate "
              "FROM mart.economics_scenarios WHERE scenario_order = 1",
    "sizing": "SELECT accounts_per_arm_exact, accounts_per_arm, accounts_all_arms, arms FROM mart.experiment_sizing "
              "WHERE sizing_order = 1",
})
phase11 = pytest.mark.skipif(ECONOMICS11 is None, reason="Phase 11 has not run on real data")


@phase11
def test_worked_example_matches_cross_checks():
    x = BENCHMARKS["campaign_economics_cross_checks"]
    keys = ["control_purchases", "treatment_purchases", "incremental_purchases", "incremental_spending",
            "contribution_before_costs", "coupon_cost", "contact_cost_total", "net_contribution"]
    row = dict(zip(keys + ["break_even_rate"], ECONOMICS11["worked"][0]))
    for key in keys:
        assert abs(row[key] - x["worked_example"][key]) < 0.005, key
    assert round(100 * row["break_even_rate"], 2) == x["break_even_treatment_rate_pct"]


@phase11
def test_sample_size_matches_cross_checks():
    x = BENCHMARKS["campaign_economics_cross_checks"]
    exact, per_arm, total, arms = ECONOMICS11["sizing"][0]
    assert _approx(exact, x["sample_size_per_arm"])              # 3,840.8 exact: "about 3,840"
    assert total == arms * per_arm == 3 * per_arm
    # The owner's 11,520 is 3 x 3,840; the pipeline rounds each arm up to whole accounts (3 x 3,841 = 11,523).
    assert abs(3 * exact - x["sample_size_three_arms"]["value"]) <= 3


# ---------------------------------------------------------------------------
# Dataset paper statistics (Scientific Data 11:491), recomputed by stage published_statistics (D-062).
# ---------------------------------------------------------------------------

PAPER = _latest_mart({
    "requires": ["published_statistics"],
    "rows": "SELECT table_ref, statistic, label, value FROM mart.published_statistics",
})
paper = pytest.mark.skipif(PAPER is None, reason="published statistics not computed on real data")


def _paper(table_ref, statistic, label=""):
    hits = [v for t, s, lab, v in PAPER["rows"] if (t, s, lab) == (table_ref, statistic, label)]
    assert len(hits) == 1, (table_ref, statistic, label)
    return hits[0]


@paper
def test_paper_survey_counts_for_approved_fields():
    b = BENCHMARKS["dataset_paper"]
    for table in ("table_2", "table_5"):
        ref = table.replace("_", " ")
        assert _paper(ref, "respondents") == b["respondents"]
        for field, groups in b[table].items():
            for label, (count, pct) in groups.items():
                got = _paper(ref, field, label)
                assert got == count, (field, label, got)
                assert round(100 * got / b["respondents"], 1) == pct, (field, label)


@paper
def test_paper_distributions():
    b = BENCHMARKS["dataset_paper"]
    for table in ("table_7", "table_8", "table_9", "table_12"):
        for stat, value in b[table].items():
            got = _paper(table.replace("_", " "), stat)
            assert round(got, 2) == value, (table, stat, got)


@paper
def test_paper_top_products_and_categories():
    b = BENCHMARKS["dataset_paper"]
    for table, key in (("table_10", "product"), ("table_11", "category")):
        for rank, row in enumerate(b[table], start=1):
            for measure in ("users", "purchases", "spend"):
                got = _paper(table.replace("_", " "), f"rank {rank} {measure}", row[key])
                assert round(got, 2) == row[measure], (table, rank, measure, got)


@paper
def test_paper_gift_card_users_and_users_without_gift_cards():
    b = BENCHMARKS["dataset_paper"]
    assert _paper("text", "gift-card users, code rule") == b["gift_card_users_code_rule"]
    assert _paper("text", "users without gift cards 2018-01-01 to 2022-10-31, text rule") \
        == b["users_without_gift_cards_text_rule"]
    assert _paper("text", "gift-card purchases 2018-01-01 to 2022-10-31, code rule") \
        == b["gift_card_purchases_code_rule_in_window"]


@paper
def test_paper_values_checked_equals_the_benchmarks():
    """The pipeline's tally of published values (docs/public_figures.csv, README) is the number the tests check."""
    b = BENCHMARKS["dataset_paper"]
    expected = sum(2 * len(groups) for t in ("table_2", "table_5") for groups in b[t].values())
    expected += sum(len(b[t]) for t in ("table_7", "table_8", "table_9", "table_12"))
    expected += sum(3 * len(b[t]) for t in ("table_10", "table_11"))
    expected += 3          # gift-card users, users without gift cards, in-window gift-card purchases
    con = duckdb.connect(str(DATABASE), read_only=True)
    try:
        tally = con.execute("SELECT SUM(published_values) FROM mart.published_statistics").fetchone()[0]
    finally:
        con.close()
    assert tally == expected == 121
