"""Phase 8 on synthetic fixtures: account composition, RFM, migration and customer
value. Expected values are worked out by hand from tests/fixtures/amazon-purchases.csv
(Harvard copy: SYN-C006 has purchases but no survey response; SYN-C005 answered the
survey but has no valid purchase, so it is not an analysed participant)."""

import shutil

import duckdb
import pytest
import yaml

from run_pipeline import main
from src.config import DEFAULT_CONFIG_PATH
from src.customer_value import segment_sql, suppress_matrix


def _config(folder):
    text = DEFAULT_CONFIG_PATH.read_text(encoding="utf-8")
    text = text.replace("analysis_source: kaggle", "analysis_source: harvard")
    text = text.replace("analysis_source_status: provisional", "analysis_source_status: canonical")
    path = folder / "config.yaml"
    path.write_text(yaml.safe_dump(yaml.safe_load(text), sort_keys=False), encoding="utf-8")
    return path


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    folder = tmp_path_factory.mktemp("phase8")
    config = _config(folder)
    assert main(["--fixtures", "--config", str(config), "--database", str(folder / "f.duckdb")]) == 0
    return folder, config


@pytest.fixture(scope="module")
def db(built):
    folder, _ = built
    con = duckdb.connect(str(folder / "f.duckdb"), read_only=True)
    yield con
    con.close()


def _rows(db, sql):
    return db.execute(sql).fetchall()


def test_phase8_checks_pass(db):
    results = _rows(db, "SELECT check_name, passed FROM meta.analysis_checks WHERE phase = 8")
    assert len(results) == 8 and all(p for _, p in results), results


def test_composition_includes_participants_without_purchases_in_the_window(db):
    # Nov 2021 - Oct 2022: C001 2 purchase-days $34.49; C002 1 day $16.50; C003 2 days $81.97;
    # C004 2 days $2,299.99; C006 nothing (zero). Medians 2 days and $34.49; mean 1.4 days.
    row = _rows(db, "SELECT participants, active_participants, median_purchase_days, mean_purchase_days, median_spending "
                    "FROM mart.account_composition WHERE dimension = 'all participants'")
    (participants, active, median_days, mean_days, median_spending), = row
    assert (participants, active, median_days, mean_days) == (5, 4, 2.0, 1.4)
    assert float(median_spending) == pytest.approx(34.49)


def test_missing_survey_response_is_its_own_group(db):
    groups = dict(_rows(db, "SELECT group_value, participants FROM mart.account_composition "
                            "WHERE dimension = 'account sharing'"))
    assert groups == {"individual": 2, "shared": 2, "no survey response": 1}


def test_small_groups_are_flagged_for_suppression(db):
    # Every fixture group is under the publication minimum of 30.
    assert _rows(db, "SELECT COUNT(*) FROM mart.account_composition WHERE NOT is_suppressed") == [(0,)]


def test_every_account_snapshot_has_exactly_one_segment(db):
    scored = _rows(db, "SELECT snapshot_date, COUNT(*), COUNT(segment) FROM snap.rfm_scores GROUP BY 1 ORDER BY 1")
    assert [(n, k) for _, n, k in scored] == [(3, 3), (4, 4), (4, 4), (4, 4)]


def test_tied_values_get_the_same_score(db):
    # Three of the four October 2020 accounts have 1 purchase-day, so the 20th-60th percentile boundaries are all 1.
    assert _rows(db, "SELECT frequency_bounds FROM snap.rfm_cutoffs") == [([1, 1, 1, 2],)]
    scores = set(_rows(db, "SELECT frequency, f_score FROM snap.rfm_scores"))
    assert scores == {(1, 1), (2, 4)}


def test_lapsed_accounts_stay_in_the_migration_matrix(db):
    # C004 bought nothing from Nov 2019 to Oct 2020; C006 nothing from Nov 2020 to Oct 2021.
    lapsed = _rows(db, "SELECT base_snapshot, accounts FROM mart.rfm_migration WHERE next_segment LIKE 'Lapsed%' ORDER BY 1")
    assert [(str(d), n) for d, n in lapsed] == [("2019-10-31", 1), ("2020-10-31", 1)]


def test_customer_value_october_2021(db):
    # Base Nov 2020 - Oct 2021: C001 $33.99, C002 $16.00, C003 $44.98, C004 $0.99 (total $95.96); top decile = 1 account
    # (C003, shared). Next year the same accounts spend $2,432.95, of which C003 $81.97; C004 is next year's top spender.
    row = _rows(db, "SELECT accounts, top_accounts, base_spending, next_year_spending, top_share_of_base_spending, "
                    "top_share_of_next_year_spending, persistence, top_shared, top_declining FROM mart.customer_value "
                    "WHERE snapshot_date = DATE '2021-10-31' AND variant_order = 1")[0]
    assert row[:2] == (4, 1)
    assert row[2] == pytest.approx(95.96) and row[3] == pytest.approx(2432.95)
    assert row[4] == pytest.approx(44.98 / 95.96) and row[5] == pytest.approx(81.97 / 2432.95)
    assert row[6:] == (0.0, 1, 0)


def test_outlier_variants_drop_flagged_records(db):
    # The $0.99 coffee (abnormal price, base year) and the 120 paper cups (extreme quantity, next year) are set to zero.
    real, flagged = _rows(db, "SELECT base_spending, next_year_spending FROM mart.customer_value "
                              "WHERE snapshot_date = DATE '2021-10-31' AND variant_order IN (2, 3) ORDER BY variant_order")
    cpi = dict(_rows(db, "SELECT month_start, real_factor FROM core.cpi_monthly"))
    from datetime import date
    assert real[0] - flagged[0] == pytest.approx(0.99 * cpi[date(2020, 11, 1)])
    assert real[1] - flagged[1] == pytest.approx(300.00 * cpi[date(2022, 2, 1)])


def test_declining_top_account(db):
    # October 2019: the top account (C004, $60.00) bought nothing in the next 12 months.
    assert _rows(db, "SELECT top_declining FROM mart.customer_value WHERE snapshot_date = DATE '2019-10-31' "
                     "AND variant_order = 1") == [(1,)]


def test_multi_state_shipping_excludes_puerto_rico(built, tmp_path):
    folder, config = built
    copy = tmp_path / "m.duckdb"
    shutil.copy(folder / "f.duckdb", copy)
    con = duckdb.connect(str(copy))
    # C001 (MA) also ships to NY; C002 (NY) also ships to Puerto Rico, which is not counted.
    con.execute("INSERT INTO stg.purchases SELECT * REPLACE ('NY' AS shipping_state) FROM stg.purchases_valid "
                "WHERE customer_id = 'SYN-C001' LIMIT 1")
    con.execute("INSERT INTO stg.purchases SELECT * REPLACE ('PR' AS shipping_state) FROM stg.purchases_valid "
                "WHERE customer_id = 'SYN-C002' LIMIT 1")
    con.close()
    assert main(["--fixtures", "--config", str(config), "--database", str(copy), "--stages", "survey_rfm_value"]) == 0
    con = duckdb.connect(str(copy), read_only=True)
    assert con.execute("SELECT shoppers_with_state, shoppers_with_several_states FROM mart.multi_state_shipping"
                       ).fetchall() == [(5, 1)]
    con.close()


def test_suppress_matrix_closes_a_rectangle():
    # One small cell: the complement completes a 2 x 2 rectangle, so no hidden value can be derived from totals.
    cells = [[2988, 217, 23], [767, 536, 104], [78, 157, 145]]
    hide = suppress_matrix(cells, 30)
    hidden = {(i, j) for i in range(3) for j in range(3) if hide[i][j]}
    assert (0, 2) in hidden and len(hidden) == 4
    for line in [[(i, j) for j in range(3)] for i in range(3)] + [[(i, j) for i in range(3)] for j in range(3)]:
        assert sum(c in hidden for c in line) != 1


def test_suppress_matrix_leaves_large_cells_alone():
    assert suppress_matrix([[40, 50], [60, None]], 30) == [[False, False], [False, False]]


def test_segment_sql_follows_priority_order():
    name, order = segment_sql([{"name": "A", "r_min": 4, "f_min": 4}, {"name": "B", "r_min": 3}, {"name": "C", "r_max": 2}])
    assert name == ("CASE WHEN r_score >= 4 AND f_score >= 4 THEN 'A' WHEN r_score >= 3 THEN 'B' "
                    "WHEN r_score <= 2 THEN 'C' END")
    assert order.startswith("CASE WHEN r_score >= 4 AND f_score >= 4 THEN 1 ")
