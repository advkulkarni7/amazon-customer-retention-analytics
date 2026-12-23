"""Phase 2 on synthetic fixtures: typed staging, flags, quarantine, survey
restriction, investigations, utilization matrix and the report.

The main fixture (tests/fixtures/amazon-purchases.csv, loaded as the Harvard
copy) holds the documented edge cases, so these tests point the analysis source
at it through a temporary configuration. Expected values are worked out by hand
from the fixture rows; see tests/fixtures/README.md.
"""

import csv
import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import duckdb
import pytest
import yaml

from run_pipeline import main
from src.config import APPROVED_SURVEY_FIELDS, DEFAULT_CONFIG_PATH, PROJECT_ROOT, load_config
from src.context import StageContext
from src.quality import load_matrix_spec, render_report, snapshot_windows_sql

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="module")
def harvard_config(tmp_path_factory):
    text = DEFAULT_CONFIG_PATH.read_text(encoding="utf-8")
    text = text.replace("analysis_source: kaggle", "analysis_source: harvard")
    text = text.replace("analysis_source_status: provisional", "analysis_source_status: canonical")
    path = tmp_path_factory.mktemp("config") / "config.yaml"
    path.write_text(text, encoding="utf-8")
    return path


@pytest.fixture(scope="module")
def db(harvard_config, tmp_path_factory):
    database = tmp_path_factory.mktemp("phase2") / "fixture.duckdb"
    assert main(["--fixtures", "--config", str(harvard_config), "--database", str(database)]) == 0
    con = duckdb.connect(str(database))
    yield con
    con.close()


def _one(db, sql, params=None):
    return db.execute(sql, params or []).fetchone()


def _summary(db):
    cursor = db.execute("SELECT * FROM meta.dataset_summary")
    return dict(zip([d[0] for d in cursor.description], cursor.fetchone()))


def _fixture_rows():
    with (FIXTURES / "amazon-purchases.csv").open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


# ---------------------------------------------------------------- staging


def test_every_raw_record_gets_exactly_one_status(db):
    counts = dict(db.execute("SELECT record_status, COUNT(*) FROM stg.purchases GROUP BY 1").fetchall())
    assert counts == {"valid": 29, "quarantined": 3, "before_window": 1, "after_window": 3}
    assert sum(counts.values()) == len(_fixture_rows())


def test_quarantine_reasons(db):
    reasons = dict(db.execute(
        "SELECT p.quarantine_reason, r.\"Order Date\" FROM stg.purchases AS p "
        "JOIN raw.harvard_purchases AS r USING (source_row) WHERE p.record_status = 'quarantined'"
    ).fetchall())
    assert reasons == {
        "missing or unparseable order date": "2020-13-01",
        "unit price finer than cents": "2021-05-05",
        "quantity not positive": "2021-05-06",
    }


def test_window_boundaries_are_inclusive(db):
    statuses = dict(db.execute(
        "SELECT CAST(order_date AS VARCHAR), record_status FROM stg.purchases "
        "WHERE customer_id = 'SYN-C001' AND order_date IN "
        "(DATE '2017-12-31', DATE '2018-01-01', DATE '2022-10-31', DATE '2022-11-01')"
    ).fetchall())
    assert statuses == {
        "2017-12-31": "before_window",
        "2018-01-01": "valid",
        "2022-10-31": "valid",
        "2022-11-01": "after_window",
    }


def test_purchase_value_is_exact_decimal(db):
    expected = Decimal("0")
    for row in _fixture_rows():
        try:
            day = date.fromisoformat(row["Order Date"])
        except ValueError:
            continue  # quarantined
        price, quantity = Decimal(row["Purchase Price Per Unit"]), Decimal(row["Quantity"])
        if quantity <= 0 or price != price.quantize(Decimal("0.01")):
            continue  # quarantined
        if date(2018, 1, 1) <= day <= date(2022, 10, 31):
            expected += price * quantity
    assert _summary(db)["valid_spending"] == expected
    types = dict(db.execute(
        "SELECT column_name, data_type FROM information_schema.columns "
        "WHERE table_schema = 'stg' AND table_name = 'purchases' "
        "AND column_name IN ('unit_price', 'quantity', 'purchase_value')"
    ).fetchall())
    assert types == {"unit_price": "DECIMAL(18,2)", "quantity": "INTEGER", "purchase_value": "DECIMAL(18,2)"}


def test_missing_text_becomes_null(db):
    row = _one(db, "SELECT category, shipping_state FROM stg.purchases WHERE title = 'Synthetic item without category'")
    assert row == (None, None)
    assert _one(db, "SELECT COUNT(*) FROM stg.purchases_valid WHERE title IS NULL")[0] == 1
    assert _one(db, "SELECT COUNT(*) FROM stg.purchases_valid WHERE product_id IS NULL")[0] == 1


# ---------------------------------------------------------------- flags


def test_repeated_rows_are_flagged_and_kept(db):
    rows = db.execute(
        "SELECT repeat_group_size, repeat_copy_number, is_repeated_row FROM stg.purchases "
        "WHERE title = 'Synthetic phone cable' AND order_date = DATE '2020-06-15' ORDER BY source_row"
    ).fetchall()
    assert rows == [(2, 1, True), (2, 2, True)]
    s = _summary(db)
    assert (s["valid_records"], s["dedup_records"]) == (29, 28)
    assert s["valid_spending"] - s["dedup_spending"] == Decimal("14.97")


def test_gift_card_candidates(db):
    flags = dict(db.execute(
        "SELECT title, gift_card_rule FROM stg.purchases_valid WHERE title LIKE '%ift%'"
    ).fetchall())
    assert flags == {
        "Synthetic eGift card - email delivery": "category and title",
        "Synthetic game store gift card [Digital Code]": "title only",
        "Synthetic gift card holder with envelope": None,  # accessory, excluded
    }
    game = _one(db, "SELECT is_gift_card_candidate FROM stg.purchases WHERE title = 'Synthetic video game [Digital Code]'")
    assert game == (False,)  # "digital code" alone is not a gift card


def test_extreme_quantity_and_abnormal_price(db):
    assert db.execute("SELECT title FROM stg.purchases_valid WHERE is_extreme_quantity").fetchall() == [
        ("Synthetic paper cups",)
    ]
    abnormal = db.execute(
        "SELECT customer_id, unit_price, abnormal_price_rule, product_median_unit_price "
        "FROM stg.purchases_valid WHERE is_abnormal_price"
    ).fetchall()
    # SYNP000001 has five valid records (median 9.99); 0.99 is at most a tenth of it.
    assert abnormal == [("SYN-C004", Decimal("0.99"), "low vs product median", Decimal("9.99"))]
    # The expensive laptop is not abnormal: its product has too few records for a median.
    assert _one(db, "SELECT is_abnormal_price FROM stg.purchases WHERE title = 'Synthetic laptop'") == (False,)


def test_flags_never_remove_records(db):
    flagged = _one(db, "SELECT COUNT(*) FROM stg.purchases_valid WHERE is_repeated_row OR is_gift_card_candidate "
                       "OR is_extreme_quantity OR is_abnormal_price")[0]
    assert flagged == 6
    assert _one(db, "SELECT COUNT(*) FROM stg.purchases_valid")[0] == 29


# ---------------------------------------------------------------- survey


def test_survey_staging_keeps_only_approved_fields(db):
    columns = {r[0] for r in db.execute(
        "SELECT column_name FROM information_schema.columns WHERE table_schema = 'stg' AND table_name = 'survey'"
    ).fetchall()}
    assert columns == APPROVED_SURVEY_FIELDS | {"customer_id", "is_shared_account", "has_any_purchase_record",
                                                "has_valid_purchase"}
    assert not any("not-approved" in c or "not_approved" in c for c in columns)


def test_shared_accounts_and_purchase_presence(db):
    rows = dict((r[0], r[1:]) for r in db.execute(
        "SELECT customer_id, is_shared_account, has_any_purchase_record, has_valid_purchase FROM stg.survey"
    ).fetchall())
    assert rows["SYN-C001"] == (False, True, True)
    assert rows["SYN-C002"] == (True, True, True)
    assert rows["SYN-C005"] == (False, False, False)


def test_survey_matching(db):
    s = _summary(db)
    assert (s["survey_participants"], s["survey_without_any_purchase"], s["survey_without_valid_purchase"],
            s["purchasers_without_survey"]) == (5, 1, 1, 1)
    assert _one(db, "SELECT has_survey_response FROM stg.purchases WHERE customer_id = 'SYN-C006' LIMIT 1") == (False,)


# ---------------------------------------------------------------- investigations


def test_dataset_summary(db):
    s = _summary(db)
    assert (s["analysis_source"], s["source_status"]) == ("harvard", "canonical")
    assert s["valid_participants"] == 5
    assert s["analysis_months"] == 20
    assert s["named_categories"] == 14
    assert s["missing_category_records"] == 1
    assert s["customer_purchase_days"] == 22


def test_first_observed_years(db):
    rows = db.execute("SELECT first_observed_year, participants FROM meta.dq_first_observed ORDER BY 1").fetchall()
    assert rows == [(2018, 2), (2019, 1), (2020, 2)]


def test_product_label_consistency(db):
    metrics = dict(db.execute(
        "SELECT metric, value FROM meta.dq_metrics WHERE section = 'product_labels'"
    ).fetchall())
    assert metrics["products_with_several_named_categories"] == 1  # SYNP000009
    assert metrics["shopper_product_pairs_with_several_records"] == 4
    assert metrics["shopper_product_pairs_with_several_named_categories"] == 1
    assert metrics["shopper_product_pairs_with_several_titles"] == 0


def test_missing_metadata_by_month(db):
    june = _one(db, "SELECT records, missing_category, missing_shipping_state FROM meta.dq_missingness_by_month "
                    "WHERE order_month = DATE '2020-06-01'")
    assert june == (3, 1, 1)


def test_snapshot_windows_skip_unobserved_history():
    sql = snapshot_windows_sql(load_config())
    assert "(DATE '2019-10-31', 22, DATE '2018-01-01', DATE '2019-10-31')" in sql
    assert sql.count("DATE '2019-10-31',") == 2  # both windows observed for October 2019
    assert "2017" not in sql


def test_all_checks_pass(db):
    results = db.execute("SELECT check_name, passed FROM meta.dq_checks").fetchall()
    assert len(results) == 10
    assert all(passed for _, passed in results)


# ---------------------------------------------------------------- utilization matrix and report


def test_matrix_documents_every_column_of_the_registered_files():
    """Every column of every real source file (per the committed register) is in the matrix."""
    register = PROJECT_ROOT / "data" / "reference" / "source_register.csv"
    spec = load_matrix_spec()
    documented = {(d, c["variable"]) for d, entry in spec.items() for c in entry.get("columns", [])}
    with register.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            for column in json.loads(row["columns"]):
                assert (row["logical_name"], column) in documented, f"{row['logical_name']}.{column} undocumented"


def test_matrix_exclusions_follow_amendment_a8():
    cfg = load_config()
    approved_columns = set(cfg["survey"]["column_names"].values()) | {"Survey ResponseID"}
    for column in load_matrix_spec()["survey"]["columns"]:
        if column["variable"] in approved_columns:
            assert not column["exclusion"], column["variable"]
            assert "never a model feature" in column["leakage"].lower() or column["variable"] == "Survey ResponseID"
        else:
            assert column["exclusion"], f"{column['variable']} needs an exclusion reason"


def test_report_is_labelled_and_has_no_identifiers(db, harvard_config):
    ctx = StageContext(cfg=load_config(harvard_config), con=db, raw_dir=FIXTURES, mode="fixtures",
                       run_id=_one(db, "SELECT run_id FROM meta.dataset_summary")[0])
    from src.quality import build_utilization_matrix, run_checks

    matrix, undocumented = build_utilization_matrix(ctx)
    assert undocumented == ["survey.Q-not-approved-example"]
    report = render_report(ctx, matrix, run_checks(ctx, undocumented))
    assert report.startswith("# Data quality report")
    assert "Based on the Harvard Dataverse copy (canonical)." in report
    assert "SYN-C" not in report and "SYNP" not in report and "Synthetic" not in report


def test_default_fixture_run_is_labelled_provisional(tmp_path):
    database = tmp_path / "kaggle.duckdb"
    assert main(["--fixtures", "--database", str(database)]) == 0
    con = duckdb.connect(str(database), read_only=True)
    try:
        assert con.execute("SELECT analysis_source, source_status FROM meta.dataset_summary").fetchall() == [
            ("kaggle", "provisional")
        ]
    finally:
        con.close()
