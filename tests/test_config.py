"""Configuration completeness and internal consistency."""

import copy
from datetime import date

import pytest

from src.calendar_windows import following_window
from src.config import (
    APPROVED_SURVEY_FIELDS,
    CATEGORY_TYPE_ORDER,
    ConfigError,
    load_config,
    source_label,
    validate_config,
)


@pytest.fixture(scope="module")
def cfg():
    return load_config()


def test_config_loads_and_validates(cfg):
    assert cfg["project"]["name"] == "amazon-customer-retention-analytics"


def test_analysis_window_matches_specification(cfg):
    assert cfg["analysis"]["start_date"] == date(2018, 1, 1)
    assert cfg["analysis"]["end_date"] == date(2022, 10, 31)


def test_only_2022_snapshot_is_scoring_only(cfg):
    assert cfg["snapshots"]["scoring_only"] == [date(2022, 10, 31)]


def test_evaluated_snapshots_have_complete_outcome_windows(cfg):
    end = cfg["analysis"]["end_date"]
    snapshots = cfg["snapshots"]
    for snapshot in snapshots["primary"] + snapshots["september_sensitivity"]:
        if snapshot in snapshots["scoring_only"]:
            continue
        assert following_window(snapshot, snapshots["outcome_window_months"])[1] <= end


def test_model_snapshots_are_chronological(cfg):
    modeling = cfg["modeling"]
    assert modeling["train_snapshot"] == date(2019, 10, 31)
    assert modeling["validation_snapshot"] == date(2020, 10, 31)
    assert modeling["evaluation_snapshot"] == date(2021, 10, 31)


def test_category_type_order_follows_amendment_a1(cfg):
    assert cfg["category_types"]["assignment_order"] == CATEGORY_TYPE_ORDER
    assert CATEGORY_TYPE_ORDER == ["holiday-seasonal", "replenishable", "infrequent", "other"]  # D-039 names


def test_personal_rhythm_minimum_follows_amendment_a2(cfg):
    assert cfg["eligibility"]["personal_rhythm_min_purchase_days"] == 3
    assert cfg["eligibility"]["personal_rhythm_sensitivity_min_purchase_days"] == 4


def test_validation_rejects_wrong_category_order(cfg):
    broken = copy.deepcopy(cfg)
    broken["category_types"]["assignment_order"] = ["replenishable", "holiday-seasonal", "infrequent", "other"]
    with pytest.raises(ConfigError):
        validate_config(broken)


def test_validation_rejects_snapshot_without_full_outcome_window(cfg):
    broken = copy.deepcopy(cfg)
    broken["snapshots"]["september_sensitivity"].append(date(2022, 9, 30))
    with pytest.raises(ConfigError):
        validate_config(broken)


def test_validation_rejects_publication_threshold_below_30(cfg):
    broken = copy.deepcopy(cfg)
    broken["publication"]["min_accounts_per_group"] = 10
    with pytest.raises(ConfigError):
        validate_config(broken)


def test_survey_fields_follow_amendment_a8(cfg):
    assert set(cfg["survey"]["allowed_fields"]) == APPROVED_SURVEY_FIELDS
    assert len(APPROVED_SURVEY_FIELDS) == 7
    assert cfg["survey"]["use_as_model_features"] is False


def test_validation_rejects_unapproved_survey_field(cfg):
    broken = copy.deepcopy(cfg)
    broken["survey"]["allowed_fields"].append("health_condition")
    with pytest.raises(ConfigError):
        validate_config(broken)
    broken = copy.deepcopy(cfg)
    broken["survey"]["column_names"] = {"health_condition": "Q-some-column"}
    with pytest.raises(ConfigError):
        validate_config(broken)


def test_validation_rejects_survey_fields_as_model_features(cfg):
    broken = copy.deepcopy(cfg)
    broken["survey"]["use_as_model_features"] = True
    with pytest.raises(ConfigError):
        validate_config(broken)


def test_winsorization_percentiles_follow_amendment_a10(cfg):
    assert cfg["sensitivity"]["winsorize_percentiles"] == [0.99, 0.999]


def test_retail_calendar_flags_follow_amendment_a11(cfg):
    calendar = cfg["retail_calendar"]
    assert {"new_years_day", "valentines_day", "halloween"} <= set(calendar["fixed_dates"])
    assert {"easter", "mothers_day", "fathers_day"} <= set(calendar["rule_based"])
    # Revised A11: the window starts after Prime Day (July 15-17 in 2018 and 2019).
    assert calendar["back_to_school_window"] == {"start": "08-01", "end": "09-15"}


def test_validation_rejects_missing_section(cfg):
    broken = copy.deepcopy(cfg)
    del broken["modeling"]
    with pytest.raises(ConfigError):
        validate_config(broken)


def test_kaggle_copy_is_the_provisional_analysis_source(cfg):
    # Decision D-031: Kaggle feeds the analysis until the Harvard comparison passes.
    assert cfg["sources"]["analysis_source"] == "kaggle"
    assert cfg["sources"]["analysis_source_status"] == "provisional"
    label = source_label(cfg)
    assert label.startswith("Provisional") and "Kaggle copy" in label and "pending" in label


def test_validation_ties_source_status_to_the_source(cfg):
    for source, wrong_status in (("kaggle", "canonical"), ("harvard", "provisional")):
        broken = copy.deepcopy(cfg)
        broken["sources"]["analysis_source"] = source
        broken["sources"]["analysis_source_status"] = wrong_status
        with pytest.raises(ConfigError):
            validate_config(broken)
    switched = copy.deepcopy(cfg)
    switched["sources"]["analysis_source"] = "harvard"
    switched["sources"]["analysis_source_status"] = "canonical"
    validate_config(switched)
    assert source_label(switched) == "Based on the Harvard Dataverse copy (canonical)."


def test_validation_rejects_unknown_analysis_source(cfg):
    broken = copy.deepcopy(cfg)
    broken["sources"]["analysis_source"] = "mirror"
    with pytest.raises(ConfigError):
        validate_config(broken)


def test_validation_requires_exhaustive_rfm_segments(cfg):
    broken = copy.deepcopy(cfg)
    broken["customer_value"]["segments"] = broken["customer_value"]["segments"][:-1]   # no recency catch-all left
    with pytest.raises(ConfigError):
        validate_config(broken)
    broken = copy.deepcopy(cfg)
    broken["customer_value"]["rfm_cutoff_snapshot"] = broken["snapshots"]["september_sensitivity"][0]
    with pytest.raises(ConfigError):
        validate_config(broken)
    broken = copy.deepcopy(cfg)
    broken["customer_value"]["shipping_states"] = "everywhere"
    with pytest.raises(ConfigError):
        validate_config(broken)


def test_validation_guards_the_forecast_design(cfg):
    broken = copy.deepcopy(cfg)
    broken["eligibility"]["forecast_panel_years"] = [2018, 2019, 2020]   # panel chosen with evaluation-period data
    with pytest.raises(ConfigError):
        validate_config(broken)
    broken = copy.deepcopy(cfg)
    broken["forecasting"]["evaluation_periods"][0]["end"] = date(2021, 3, 31)   # periods overlap
    with pytest.raises(ConfigError):
        validate_config(broken)
    broken = copy.deepcopy(cfg)
    broken["forecasting"]["evaluation_periods"] = [{"label": "2020-21", "start": date(2020, 7, 1),
                                                     "end": date(2021, 6, 30)}]   # crosses a calendar year
    with pytest.raises(ConfigError):
        validate_config(broken)
    broken = copy.deepcopy(cfg)
    broken["forecasting"]["blend_seasonal_weight"] = 1.5
    with pytest.raises(ConfigError):
        validate_config(broken)


def test_validation_guards_the_economics_inputs(cfg):
    broken = copy.deepcopy(cfg)
    broken["forecasting"]["type_method_choice"] = {"choose_on": "January–October 2022", "evaluate_on": "2021"}
    with pytest.raises(ConfigError):                       # the method must be chosen before the evaluation period
        validate_config(broken)
    broken = copy.deepcopy(cfg)
    broken["economics"]["assumptions"]["contribution_margin"] = 1.5
    with pytest.raises(ConfigError):
        validate_config(broken)
    broken = copy.deepcopy(cfg)
    broken["economics"]["experiment"]["design_depth"] = 0.33  # not one of the reported depths
    with pytest.raises(ConfigError):
        validate_config(broken)
    broken = copy.deepcopy(cfg)
    broken["economics"]["depths"] = [0.2, 0.1]
    with pytest.raises(ConfigError):
        validate_config(broken)
