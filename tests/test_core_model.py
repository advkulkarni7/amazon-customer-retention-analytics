"""Phase 3 on synthetic fixtures: core tables, gift-card labels, category panel,
point-in-time eligibility, typology (order and leakage), departments.

The thresholds that need hundreds of shoppers are lowered to 1 in a temporary
configuration so the logic can be exercised on the tiny fixture. Expected values
are worked out by hand from tests/fixtures/amazon-purchases.csv (Harvard copy).
"""

import copy
from decimal import Decimal
from pathlib import Path

import duckdb
import pytest
import yaml

from run_pipeline import main
from src.config import DEFAULT_CONFIG_PATH, ConfigError, load_config, validate_config
from src.core_model import load_department_rules, map_department
from src.db import render_sql

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def test_config(tmp_path_factory):
    cfg_text = DEFAULT_CONFIG_PATH.read_text(encoding="utf-8")
    cfg_text = cfg_text.replace("analysis_source: kaggle", "analysis_source: harvard")
    cfg_text = cfg_text.replace("analysis_source_status: provisional", "analysis_source_status: canonical")
    cfg = yaml.safe_load(cfg_text)
    cfg["eligibility"]["panel_min_shoppers_per_year"] = 1
    cfg["eligibility"]["panel_min_multi_year_shoppers"] = 1
    cfg["eligibility"]["snapshot_category_min_shoppers"] = 1
    cfg["category_types"]["min_shoppers"] = 1
    cfg["category_types"]["min_repeat_shoppers"] = 1
    path = tmp_path_factory.mktemp("config") / "config.yaml"
    path.write_text(yaml.safe_dump(cfg, sort_keys=False), encoding="utf-8")
    return path


@pytest.fixture(scope="module")
def db(test_config, tmp_path_factory):
    database = tmp_path_factory.mktemp("phase3") / "fixture.duckdb"
    assert main(["--fixtures", "--config", str(test_config), "--database", str(database)]) == 0
    con = duckdb.connect(str(database))
    yield con
    con.close()


def _rows(db, sql, params=None):
    return db.execute(sql, params or []).fetchall()


# ---------------------------------------------------------------- core tables


def test_core_checks_all_pass(db):
    results = _rows(db, "SELECT check_name, passed FROM meta.core_checks")
    assert len(results) >= 25
    assert all(passed for _, passed in results), [name for name, passed in results if not passed]


def test_gift_card_candidates_move_to_the_gift_card_category(db):
    rows = dict((t, (s, c)) for s, c, t in _rows(
        db, "SELECT f.source_category, f.category, p.title FROM core.fact_purchases AS f "
            "JOIN stg.purchases AS p USING (source_row) WHERE p.title LIKE '%ift%' OR p.title LIKE '%Digital Code%'"
    ))
    assert rows["Synthetic eGift card - email delivery"] == ("GIFT_CARD", "GIFT_CARD")
    assert rows["Synthetic game store gift card [Digital Code]"] == ("DOWNLOADABLE_VIDEO_GAME", "GIFT_CARD")
    assert rows["Synthetic video game [Digital Code]"] == ("DOWNLOADABLE_VIDEO_GAME", "DOWNLOADABLE_VIDEO_GAME")
    assert rows["Synthetic gift card holder with envelope"] == ("GREETING_CARD", "GREETING_CARD")


def test_staging_keeps_the_delivered_label(db):
    # D-035: raw and staging layers keep the original label.
    assert _rows(db, "SELECT category FROM stg.purchases WHERE title = 'Synthetic game store gift card [Digital Code]'") == [
        ("DOWNLOADABLE_VIDEO_GAME",)
    ]


def test_relabel_summary(db):
    rows = _rows(db, "SELECT source_category, source_is_gift_card_category, records FROM meta.gift_card_relabel")
    assert rows == [("DOWNLOADABLE_VIDEO_GAME", False, 1)]


def test_dim_customer_covers_survey_and_purchasers(db):
    rows = dict((r[0], r[1:]) for r in _rows(
        db, "SELECT customer_id, in_survey, has_valid_purchase, first_observed_year FROM core.dim_customer"
    ))
    assert rows["SYN-C005"] == (True, False, None)   # survey only
    assert rows["SYN-C006"] == (False, True, 2020)   # purchases, no survey row
    assert rows["SYN-C004"] == (True, True, 2019)


def test_customer_month_grid_fills_zero_months(db):
    total, active, months = _rows(
        db, "SELECT COUNT(*), COUNT(*) FILTER (WHERE is_active), COUNT(DISTINCT month_start) FROM core.fact_customer_month"
    )[0]
    assert (total, months) == (5 * 58, 58)
    feb_2020 = _rows(db, "SELECT purchase_days, spending, is_active FROM core.fact_customer_month "
                         "WHERE customer_id = 'SYN-C001' AND month_start = DATE '2020-02-01'")
    assert feb_2020 == [(1, Decimal("24.00"), True)]  # leap-day purchase
    mar_2020 = _rows(db, "SELECT purchase_days, spending, is_active FROM core.fact_customer_month "
                         "WHERE customer_id = 'SYN-C001' AND month_start = DATE '2020-03-01'")
    assert mar_2020 == [(0, Decimal("0.00"), False)]


def test_products_keep_every_category(db):
    assert _rows(db, "SELECT analysis_categories FROM core.dim_product WHERE product_id = 'SYNP000009'") == [(2,)]


# ---------------------------------------------------------------- panel and eligibility


def test_panel_with_lowered_thresholds(db):
    # Only COFFEE has shoppers in each of 2018-2021 (C001 2018, 2019, 2021; C004 2020).
    for version in ("source", "analysis"):
        assert _rows(db, "SELECT category FROM core.category_panel WHERE label_version = ? AND is_panel", [version]) == [
            ("COFFEE",)
        ]
    summary = _rows(db, "SELECT panel_records, panel_spending FROM meta.panel_summary WHERE label_version = 'analysis'")
    assert summary == [(6, Decimal("58.93"))]


def test_eligibility_uses_only_the_trailing_window(db):
    eligible = _rows(db, "SELECT category, shoppers FROM core.category_eligibility "
                         "WHERE snapshot_date = DATE '2021-10-31' ORDER BY category")
    assert eligible == [("CABLE_ACCESSORY", 1), ("CALENDAR", 1), ("COFFEE", 2), ("HEADPHONES", 1), ("PET_FOOD", 1)]
    # Categories bought only after the reference date are never eligible.
    assert "HANGING_ORNAMENT" not in {c for c, _ in eligible}


def test_eligibility_macro_ignores_future_purchases(db):
    before = _rows(db, "SELECT * FROM core.eligible_categories(DATE '2019-10-31', 12, 1) ORDER BY 1")
    db.execute("INSERT INTO core.fact_customer_category_day VALUES ('SYN-C001', 'FUTURE_ONLY', DATE '2020-01-01', 1, 1, 1.00)")
    after = _rows(db, "SELECT * FROM core.eligible_categories(DATE '2019-10-31', 12, 1) ORDER BY 1")
    db.execute("DELETE FROM core.fact_customer_category_day WHERE category = 'FUTURE_ONLY'")
    assert before == after
    assert ("HANGING_ORNAMENT", 1) not in before


# ---------------------------------------------------------------- typology


def test_typology_measures_ignore_data_after_data_end(db, test_config):
    cfg = load_config(test_config)
    from src.core_model import category_framework  # noqa: F401  (stage registered)

    snapshot = _rows(db, "SELECT * FROM core.category_type_metrics ORDER BY category")
    db.execute("INSERT INTO core.fact_customer_category_day VALUES ('SYN-C001', 'COFFEE', DATE '2021-11-15', 1, 1, 9.99)")
    db.execute("INSERT INTO core.fact_purchases (source_row, customer_id, order_date, product_id, source_category, category, "
               "unit_price, quantity, purchase_value, is_repeated_row, repeat_copy_number, is_gift_card_candidate, "
               "is_extreme_quantity, is_abnormal_price) VALUES (999999, 'SYN-C001', DATE '2021-11-15', 'SYNP000001', "
               "'COFFEE', 'COFFEE', 9.99, 1, 9.99, FALSE, 1, FALSE, FALSE, FALSE)")
    try:
        from src.context import StageContext
        from src.core_model import category_framework as run_framework

        run_framework(StageContext(cfg=cfg, con=db, raw_dir=ROOT, mode="fixtures", run_id="leakage-test"))
        assert _rows(db, "SELECT * FROM core.category_type_metrics ORDER BY category") == snapshot
    finally:
        db.execute("DELETE FROM core.fact_customer_category_day WHERE order_date = DATE '2021-11-15'")
        db.execute("DELETE FROM core.fact_purchases WHERE source_row = 999999")


def _assign(metrics_rows, cfg_types):
    con = duckdb.connect()
    con.execute("CREATE SCHEMA core")
    con.execute("CREATE TABLE core.category_type_metrics (category VARCHAR, repeat_share DOUBLE, median_gap_interval DOUBLE, "
                "median_gap_customer DOUBLE, same_product_share DOUBLE, holiday_index_panel_adjusted DOUBLE)")
    con.executemany("INSERT INTO core.category_type_metrics VALUES (?, ?, ?, ?, ?, ?)", metrics_rows)
    con.execute("CREATE TABLE core.fact_customer_category_day (customer_id VARCHAR, category VARCHAR, order_date DATE)")
    con.execute("INSERT INTO core.fact_customer_category_day VALUES ('x', 'TINY', DATE '2019-01-01')")
    sql = render_sql((ROOT / "sql" / "13_category_types.sql").read_text(encoding="utf-8"), {
        "gap_column": "median_gap_interval",
        "holiday_seasonal_min_index": cfg_types["holiday_seasonal_min_panel_adjusted_holiday_index"],
        "replenishable_min_repeat_share": cfg_types["replenishable_min_repeat_share"],
        "replenishable_max_gap_days": cfg_types["replenishable_max_median_gap_days"],
        "replenishable_min_same_product_share": cfg_types["replenishable_min_same_product_share"],
        "infrequent_min_gap_days": cfg_types["infrequent_min_median_gap_days"],
        "infrequent_max_repeat_share": cfg_types["infrequent_max_repeat_share"],
        "always_other": "('GIFT_CARD')",
        "min_shoppers": 100,
        "data_end": "2021-10-31",
    })
    con.execute(sql)
    return dict(con.execute("SELECT category, category_type FROM core.category_types").fetchall())


def test_typology_order_follows_amendment_a1():
    types = load_config()["category_types"]
    result = _assign([
        # category, repeat share, interval gap, customer gap, same-product share, adjusted holiday index
        ("ORNAMENT_LIKE", 0.10, 300, 300, 0.05, 5.0),    # holiday-seasonal and infrequent -> holiday-seasonal (A1)
        ("PET_FOOD_LIKE", 0.75, 23, 43, 0.68, 0.8),      # replenishable
        ("TV_LIKE", 0.14, 255, 338, 0.07, 1.4),           # infrequent (long gap)
        ("DESK_LIKE", 0.17, 150, 211, 0.11, 1.0),         # infrequent (low repeat share)
        ("BOOK_LIKE", 0.84, 31, 76, 0.03, 1.0),           # frequent but different products -> other
        ("GIFT_CARD", 0.70, 18, 87, 0.69, 2.0),           # fixed as other in config
    ], types)
    assert result == {
        "ORNAMENT_LIKE": "holiday-seasonal",
        "PET_FOOD_LIKE": "replenishable",
        "TV_LIKE": "infrequent",
        "DESK_LIKE": "infrequent",
        "BOOK_LIKE": "other",
        "GIFT_CARD": "other",
        "TINY": "other",                                  # too little history
    }


def test_typology_cut_offs_must_use_complete_years_before_data_end():
    cfg = load_config()
    broken = copy.deepcopy(cfg)
    broken["category_types"]["holiday_seasons"] = [2018, 2019, 2020, 2021]  # Nov-Dec 2021 is after data_end
    with pytest.raises(ConfigError):
        validate_config(broken)


# ---------------------------------------------------------------- departments


def test_department_rules():
    rules = load_department_rules(load_config())
    assert map_department("PET_FOOD", rules)[0] == "Pet Supplies"
    assert map_department("PET_TOY", rules)[0] == "Pet Supplies"          # pets before toys
    assert map_department("TOY_FIGURE", rules)[0] == "Toys & Games"
    assert map_department("FOOD_STORAGE_BAG", rules)[0] == "Household Supplies"  # exact beats the ^FOOD_ pattern
    assert map_department("NOT_A_REAL_CATEGORY", rules) == ("Other / unmapped", "no rule (review)")


def test_no_category_is_listed_in_two_departments():
    rules = load_department_rules(load_config())
    seen: dict[str, str] = {}
    for department in rules["departments"]:
        for category in department.get("exact") or []:
            assert seen.setdefault(category, department["name"]) == department["name"], category


def test_framework_tables_are_complete(db):
    rows = _rows(db, "SELECT COUNT(*), COUNT(category_type), COUNT(department_id) FROM core.dim_category")
    named = _rows(db, "SELECT COUNT(DISTINCT category) FROM core.fact_customer_category_day")[0][0]
    assert rows == [(named, named, named)]


def test_data_dictionary_documents_every_core_and_staging_column(db):
    """Every table and column in the core and staging layers is named in docs/data_dictionary.md."""
    text = (ROOT / "docs" / "data_dictionary.md").read_text(encoding="utf-8")
    sections = {}
    for block in text.split("\n### ")[1:]:
        heading, _, body = block.partition("\n")
        sections[heading.strip()] = body
    columns = _rows(db, "SELECT table_schema || '.' || table_name, column_name FROM information_schema.columns "
                        "WHERE table_schema IN ('core', 'stg') AND table_name NOT LIKE '%recomputed' "
                        "AND table_name NOT IN ('purchases_valid', 'purchases_dedup', 'purchases_quarantine')")
    missing = [f"{t}.{c}" for t, c in columns if t not in sections or f"`{c}`" not in sections[t]]
    assert not missing, f"undocumented: {missing}"


def test_gap_sensitivity_covers_every_category(db):
    rows = _rows(db, "SELECT COUNT(*) FROM core.category_types_gap_sensitivity")
    assert rows == _rows(db, "SELECT COUNT(*) FROM core.category_types")


def test_frozen_typology_check_detects_changes(db, test_config, tmp_path):
    """Loading a frozen file that matches passes the check; one changed type fails it."""
    from src.context import StageContext
    from src.core_model import framework_checks, load_frozen_typology

    ctx = StageContext(cfg=load_config(test_config), con=db, raw_dir=ROOT, mode="fixtures", run_id="freeze-test")
    frozen = tmp_path / "frozen.csv"
    db.execute(f"COPY (SELECT category, category_type, type_basis FROM core.category_types) TO '{frozen.as_posix()}' (HEADER)")
    original = _rows(db, "SELECT * FROM core.category_types ORDER BY category")
    try:
        load_frozen_typology(ctx, frozen)
        check = {n: p for n, p, _ in framework_checks(ctx)}
        assert check["frozen typology matches a recomputation"] is True
        db.execute("UPDATE core.category_types SET category_type = CASE WHEN category_type = 'other' "
                   "THEN 'infrequent' ELSE 'other' END WHERE category = 'COFFEE'")
        check = {n: p for n, p, _ in framework_checks(ctx)}
        assert check["frozen typology matches a recomputation"] is False
    finally:
        db.execute("DROP TABLE IF EXISTS core.category_types")
        db.execute("ALTER TABLE core.category_types_recomputed RENAME TO category_types")
        assert _rows(db, "SELECT * FROM core.category_types ORDER BY category") == original


def test_department_review_flags_are_complete():
    rules = load_department_rules(load_config())
    names = {d["name"] for d in rules["departments"]}
    for category, flag in (rules.get("review_flags") or {}).items():
        assert flag["reason"] and flag["alternative"], category
        assert flag["alternative"].replace(" (kept)", "") in names, (category, flag["alternative"])


def test_frozen_typology_file_matches_the_type_names():
    import csv as _csv

    from src.config import CATEGORY_TYPE_ORDER

    path = ROOT / "data" / "reference" / "category_typology_frozen.csv"
    with path.open(newline="", encoding="utf-8") as handle:
        types = {row["category_type"] for row in _csv.DictReader(handle)}
    assert types <= set(CATEGORY_TYPE_ORDER)
