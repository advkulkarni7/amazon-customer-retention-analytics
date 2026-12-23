"""Phase 1 on synthetic fixtures: source register, raw loading, date profile and copy comparison."""

import csv
import hashlib
from decimal import Decimal
from pathlib import Path

import duckdb
import pytest

from run_pipeline import main
from src.config import PROJECT_ROOT, load_config
from src.sources import csv_rows_at, fingerprint, read_header

FIXTURES = Path(__file__).parent / "fixtures"
PROJECT_OUTPUTS = (
    PROJECT_ROOT / "data" / "reference" / "source_register.csv",
    PROJECT_ROOT / "data" / "processed" / "phase1",
    PROJECT_ROOT / "data" / "processed" / "phase2",
    PROJECT_ROOT / "reports" / "data_quality_report.md",
    PROJECT_ROOT / "reports" / "utilization_matrix.csv",
)


def _state(path: Path):
    return path.stat().st_mtime_ns if path.exists() else None


@pytest.fixture(scope="module")
def fixture_run(tmp_path_factory):
    before = {p: _state(p) for p in PROJECT_OUTPUTS}
    database = tmp_path_factory.mktemp("phase1") / "fixture.duckdb"
    assert main(["--fixtures", "--database", str(database)]) == 0
    after = {p: _state(p) for p in PROJECT_OUTPUTS}
    con = duckdb.connect(str(database), read_only=True)
    yield con, before, after
    con.close()


@pytest.fixture(scope="module")
def db(fixture_run):
    return fixture_run[0]


def test_fixture_runs_never_write_project_outputs(fixture_run):
    _, before, after = fixture_run
    assert before == after


def test_download_failure_becomes_a_stage_error(monkeypatch):
    import urllib.request

    from src.context import StageError
    from src.sources import _download

    def time_out(*args, **kwargs):
        raise TimeoutError("The read operation timed out")

    monkeypatch.setattr(urllib.request, "urlopen", time_out)
    messages = []
    with pytest.raises(StageError, match="could not download"):
        _download("https://example.invalid/data.csv", messages.append, attempts=2, timeout=1)
    assert len(messages) == 2


def test_fingerprint_matches_hashlib():
    path = FIXTURES / "amazon-purchases.csv"
    data = path.read_bytes()
    assert fingerprint(path) == (hashlib.sha256(data).hexdigest(), hashlib.md5(data).hexdigest())


def test_header_and_bom_detection(tmp_path):
    with_bom = tmp_path / "bom.csv"
    with_bom.write_bytes(b"\xef\xbb\xbfa,b\n1,2\n")
    assert read_header(with_bom) == (["a", "b"], True)
    assert read_header(FIXTURES / "survey.csv")[1] is False


def test_csv_rows_at_reads_positions_independently():
    rows = csv_rows_at(FIXTURES / "amazon-purchases.csv", {1, 4})
    assert rows[1][0] == "2017-12-31"
    assert rows[4][4] == "Synthetic coffee filters, 100 count"


def test_register_records_every_present_source_file(db):
    rows = db.execute(
        "SELECT source, logical_name, data_rows, n_columns, acquisition FROM meta.source_files "
        "WHERE source <> 'fred' ORDER BY source, logical_name"
    ).fetchall()
    acquisition = load_config()["sources"]["acquisition"]
    assert rows == [
        ("harvard", "purchases", 36, 8, acquisition["harvard"]),
        ("harvard", "survey", 5, 9, acquisition["harvard"]),
        ("kaggle", "purchases", 36, 8, acquisition["kaggle"]),
        ("kaggle", "survey", 5, 9, acquisition["kaggle"]),
    ]


def test_raw_load_keeps_text_values_and_file_order(db):
    assert db.execute(
        'SELECT "Order Date", "Title" FROM raw.harvard_purchases WHERE source_row = 1'
    ).fetchone() == ("2017-12-31", "Synthetic coffee beans 12oz")
    assert db.execute(
        "SELECT COUNT(*) FROM raw.harvard_purchases WHERE \"Title\" = 'Synthetic coffee filters, 100 count'"
    ).fetchone() == (1,)
    types = db.execute(
        "SELECT DISTINCT data_type FROM information_schema.columns "
        "WHERE table_schema = 'raw' AND table_name = 'harvard_purchases' AND column_name <> 'source_row'"
    ).fetchall()
    assert types == [("VARCHAR",)]


def test_raw_profile_counts_records_outside_the_window(db):
    row = db.execute(
        "SELECT records, participants, records_before_window, records_after_window, "
        "records_after_collection_end, participants_after_collection_end, unparseable_dates, "
        "CAST(min_order_date AS VARCHAR), CAST(max_order_date AS VARCHAR) "
        "FROM meta.raw_purchase_profile WHERE source = 'harvard'"
    ).fetchone()
    # One record has an impossible date (2020-13-01); it is counted, never dropped.
    assert row == (36, 5, 1, 3, 1, 1, 1, "2017-12-31", "2024-08-15")


def test_raw_profile_purchase_value_is_exact(db):
    with (FIXTURES / "amazon-purchases.csv").open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    expected = sum(Decimal(r["Purchase Price Per Unit"]) * Decimal(r["Quantity"]) for r in rows)
    value, units = db.execute(
        "SELECT purchase_value, units FROM meta.raw_purchase_profile WHERE source = 'harvard'"
    ).fetchone()
    assert value == expected
    assert units == sum(Decimal(r["Quantity"]) for r in rows)


def test_comparison_finds_the_deliberate_differences(db):
    def comparison(logical):
        return db.execute(
            "SELECT rows_harvard, rows_kaggle, rows_only_in_harvard, rows_only_in_kaggle, identical_bytes "
            "FROM meta.source_comparison WHERE logical_name = ?",
            [logical],
        ).fetchone()

    assert comparison("purchases") == (36, 36, 1, 1, False)
    assert comparison("survey") == (5, 5, 0, 0, True)
    assert db.execute('SELECT "Order Date" FROM meta.diff_purchases_only_in_harvard').fetchall() == [("2020-01-15",)]
    assert db.execute('SELECT "Order Date" FROM meta.diff_purchases_only_in_kaggle').fetchall() == [("2021-04-02",)]
