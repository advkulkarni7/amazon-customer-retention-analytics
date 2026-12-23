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
