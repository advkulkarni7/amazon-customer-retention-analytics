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
