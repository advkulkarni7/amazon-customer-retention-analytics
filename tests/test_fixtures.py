"""The synthetic fixtures match the source layout, are clearly synthetic and keep their edge cases."""

from pathlib import Path

import pandas as pd
import pytest

from src.source_schema import PURCHASE_COLUMNS, SURVEY_KEY

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="module")
def purchases():
    return pd.read_csv(FIXTURES / "amazon-purchases.csv", dtype=str, keep_default_na=False)


@pytest.fixture(scope="module")
def survey():
    return pd.read_csv(FIXTURES / "survey.csv", dtype=str, keep_default_na=False)


def test_purchase_fixture_has_the_source_columns_in_order(purchases):
    assert tuple(purchases.columns) == PURCHASE_COLUMNS


def test_every_record_is_marked_synthetic(purchases, survey):
    assert purchases["Survey ResponseID"].str.startswith("SYN-").all()
    assert survey[SURVEY_KEY].str.startswith("SYN-").all()
    product_ids = purchases["ASIN/ISBN (Product Code)"]
    assert (product_ids.eq("") | product_ids.str.startswith("SYNP")).all()
    titles = purchases["Title"]
    assert (titles.eq("") | titles.str.startswith("Synthetic")).all()


def test_edge_cases_are_present(purchases, survey):
    dates = purchases["Order Date"]
    assert (dates < "2018-01-01").any(), "purchase before the analysis window"
    assert (dates > "2022-10-31").any(), "purchase after the analysis window"
    assert (dates > "2023-03-20").any(), "purchase after collection ended"
    assert (dates == "2020-02-29").any(), "leap-day purchase"
    assert purchases["Category"].eq("").any(), "missing category"
    assert purchases["ASIN/ISBN (Product Code)"].eq("").any(), "missing product ID"
    assert purchases["Title"].eq("").any(), "missing title"
    assert purchases.duplicated().any(), "exact repeated source row"
    assert purchases["Title"].str.lower().str.contains("gift card").any(), "gift card title"
    same_day = purchases.groupby(["Survey ResponseID", "Order Date"]).size()
    assert (same_day >= 3).any(), "three products on one day"
    labels = purchases[purchases["Category"] != ""].groupby("ASIN/ISBN (Product Code)")["Category"].nunique()
    assert (labels > 1).any(), "product ID with several category labels"
    buyers, respondents = set(purchases["Survey ResponseID"]), set(survey[SURVEY_KEY])
    assert respondents - buyers, "survey participant without purchases"
    assert buyers - respondents, "purchases without a survey participant"
