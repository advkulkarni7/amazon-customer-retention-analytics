"""Load and validate config.yaml.

Every analytical parameter (windows, snapshots, thresholds, seeds) comes from
config.yaml. Benchmark values are kept out of configuration on purpose (specification
Section 28): they are compared with pipeline outputs only after a run.
"""

from __future__ import annotations

import hashlib
from datetime import date
from pathlib import Path
from typing import Any

import yaml

from src.calendar_windows import following_window, is_month_end

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config.yaml"

REQUIRED_SECTIONS = (
    "project",
    "paths",
    "sources",
    "analysis",
    "snapshots",
    "eligibility",
    "categories",
    "category_types",
    "exploratory",
    "retention",
    "inactivity",
    "customer_value",
    "modeling",
    "forecasting",
    "economics",
    "publication",
    "survey",
    "sensitivity",
    "retail_calendar",
    "seasonality",
    "flags",
)

# Amendment A1: category types are mutually exclusive, assigned in this order.
# Names as revised by the owner 2026-12-23 (D-039).
CATEGORY_TYPE_ORDER = ["holiday-seasonal", "replenishable", "infrequent", "other"]

# Amendment A8: the only survey fields that may be loaded beyond the key.
APPROVED_SURVEY_FIELDS = {
    "account_sharing",
    "household_size",
    "shopping_frequency",
    "state",
    "age_group",
    "income_bracket",
    "education",
}


# Files the analysis cannot run without, taken from the configured analysis source.
ANALYSIS_FILES = ("purchases", "survey")

# Decision D-031: the canonical Harvard copy is "canonical"; any other copy is
# "provisional" until the Harvard comparison passes.
SOURCE_STATUS = {"harvard": "canonical", "kaggle": "provisional"}
SOURCE_NAMES = {"harvard": "Harvard Dataverse copy", "kaggle": "Kaggle copy"}


def source_label(cfg: dict[str, Any]) -> str:
    """Human-readable label attached to every result, report and export."""
    source = cfg["sources"]["analysis_source"]
    if cfg["sources"]["analysis_source_status"] == "canonical":
        return f"Based on the {SOURCE_NAMES[source]} (canonical)."
    return (
        f"Provisional: based on the {SOURCE_NAMES[source]} of doi:10.7910/DVN/YGLYDY. "
        "The comparison with the Harvard Dataverse original is pending (decision D-031)."
    )


class ConfigError(ValueError):
    """config.yaml is missing a section or is internally inconsistent."""


def load_config(path: str | Path | None = None) -> dict[str, Any]:
    """Read and validate the configuration file."""
    config_path = Path(path) if path else DEFAULT_CONFIG_PATH
    with config_path.open(encoding="utf-8") as handle:
        cfg = yaml.safe_load(handle)
    validate_config(cfg)
    return cfg


def config_sha256(path: str | Path | None = None) -> str:
    """Fingerprint of the configuration file, recorded with every pipeline run."""
    config_path = Path(path) if path else DEFAULT_CONFIG_PATH
    return hashlib.sha256(config_path.read_bytes()).hexdigest()


def project_path(path: str | Path) -> Path:
    """Absolute path for a path written relative to the project root."""
    path = Path(path)
    return path if path.is_absolute() else PROJECT_ROOT / path


def resolve_path(cfg: dict[str, Any], key: str) -> Path:
    """Absolute path for an entry in the `paths` section."""
    return project_path(cfg["paths"][key])


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ConfigError(message)


def validate_config(cfg: dict[str, Any]) -> None:
    """Check that the configuration is complete and internally consistent."""
    _require(isinstance(cfg, dict), "config.yaml must contain a mapping")
    missing = [section for section in REQUIRED_SECTIONS if section not in cfg]
    _require(not missing, f"config.yaml is missing sections: {', '.join(missing)}")

    sources = cfg["sources"]
    source = sources.get("analysis_source")
    _require(source in SOURCE_STATUS, f"sources.analysis_source must be one of {sorted(SOURCE_STATUS)}")
    _require(
        sources.get("analysis_source_status") == SOURCE_STATUS[source],
        f"sources.analysis_source_status must be '{SOURCE_STATUS[source]}' when the analysis source is "
        f"'{source}' (decision D-031)",
    )
    missing_files = [name for name in ANALYSIS_FILES if name not in sources["files"].get(source, {})]
    _require(not missing_files, f"sources.files.{source} must define {', '.join(missing_files)}")

    analysis = cfg["analysis"]
    for key in ("data_start", "start_date", "end_date", "collection_end"):
        _require(isinstance(analysis.get(key), date), f"analysis.{key} must be a date")
    _require(
        analysis["data_start"] <= analysis["start_date"] < analysis["end_date"] < analysis["collection_end"],
        "expected data_start <= start_date < end_date < collection_end",
    )

    snapshots = cfg["snapshots"]
    evaluated = snapshots["primary"] + snapshots["september_sensitivity"]
    for snapshot in evaluated:
        _require(isinstance(snapshot, date), f"snapshot {snapshot!r} must be a date")
        _require(is_month_end(snapshot), f"snapshot {snapshot} must be a month-end")
        _require(
            analysis["start_date"] < snapshot <= analysis["end_date"],
            f"snapshot {snapshot} is outside the analysis window",
        )
    _require(
        set(snapshots["scoring_only"]) <= set(snapshots["primary"]),
        "scoring-only snapshots must also be primary snapshots",
    )
    # Every snapshot whose outcomes are evaluated needs a complete outcome window.
    for snapshot in evaluated:
        if snapshot in snapshots["scoring_only"]:
            continue
        _, outcome_end = following_window(snapshot, snapshots["outcome_window_months"])
        _require(
            outcome_end <= analysis["end_date"],
            f"snapshot {snapshot} has an outcome window ending {outcome_end}, after the analysis window",
        )
    for key in ("inactivity_thresholds_days", "repeat_horizons_days"):
        values = snapshots[key]
        _require(values == sorted(set(values)) and values[0] > 0, f"snapshots.{key} must be positive and ascending")

    modeling = cfg["modeling"]
    roles = ("train_snapshot", "validation_snapshot", "evaluation_snapshot")
    for role in roles:
        _require(modeling[role] in snapshots["primary"], f"modeling.{role} must be a primary snapshot")
        _require(modeling[role] not in snapshots["scoring_only"], f"modeling.{role} cannot be scoring-only")
    _require(
        modeling["train_snapshot"] < modeling["validation_snapshot"] < modeling["evaluation_snapshot"],
        "expected train < validation < evaluation snapshots",
    )

    _require(
        cfg["category_types"]["assignment_order"] == CATEGORY_TYPE_ORDER,
        f"category_types.assignment_order must be {CATEGORY_TYPE_ORDER} (amendment A1)",
    )
    types = cfg["category_types"]
    for key in ("holiday_seasons", "reference_panel_years"):
        _require(
            all(date(year, 12, 31) <= types["data_end"] for year in types[key]),
            f"category_types.{key} must be complete years on or before data_end (no 2021 outcome data)",
        )
    exploratory = cfg["exploratory"]
    shares = exploratory["concentration_top_shares"]
    _require(shares == sorted(set(shares)) and all(0 < x < 1 for x in shares),
             "exploratory.concentration_top_shares must be ascending values between 0 and 1")
    for period in exploratory["pandemic_periods"]:
        _require(analysis["start_date"] <= period["start"] < period["end"] <= analysis["end_date"],
                 f"pandemic period {period['label']} must lie inside the analysis window")
    _require(1 <= exploratory["comparison_last_month"] <= analysis["end_date"].month,
             "exploratory.comparison_last_month must not pass the last month of the window")
    inactivity = cfg["inactivity"]
    _require(inactivity["primary_threshold_days"] in snapshots["inactivity_thresholds_days"],
             "inactivity.primary_threshold_days must be one of snapshots.inactivity_thresholds_days")
    for snapshot in inactivity["calibration_snapshots"]:
        _require(snapshot in snapshots["primary"] and snapshot < modeling["evaluation_snapshot"],
                 "inactivity.calibration_snapshots must be primary snapshots before the evaluation snapshot")
    _require(inactivity["calibration_objective"] == "youden", "inactivity.calibration_objective must be youden")
    calendar = cfg["retail_calendar"]
    for event in calendar.get("promotional_events") or []:
        _require(event["start"] <= event["end"] and str(event.get("source", "")).startswith("http"),
                 f"promotional event {event} needs start <= end and a source URL")
    _require(not calendar.get("promotional_events") or calendar["promotional_events_verified"] is True,
             "promotional events must be verified against sources before use (spec Section 15)")
    seasonality = cfg["seasonality"]
    _require(all(date(y, 12, 31) <= analysis["end_date"] for y in seasonality["index_years"]),
             "seasonality.index_years must be complete calendar years inside the window")
    _require(all(y + 1 in seasonality["index_years"] or date(y + 1, 12, 31) <= analysis["end_date"]
                 for y in seasonality["cohort_years"]),
             "seasonality.cohort_years need the following year's holiday season inside the window")
    value = cfg["customer_value"]
    _require(value["rfm_cutoff_snapshot"] in snapshots["primary"], "customer_value.rfm_cutoff_snapshot must be a primary snapshot")
    q = value["rfm_quantiles"]
    _require(q == sorted(set(q)) and all(0 < x < 1 for x in q), "customer_value.rfm_quantiles must be ascending in (0, 1)")
    last_two = value["segments"][-2:]
    _require(
        len(last_two) == 2 and set(last_two[0]) == {"name", "r_min"} and set(last_two[1]) == {"name", "r_max"}
        and last_two[1]["r_max"] == last_two[0]["r_min"] - 1,
        "customer_value.segments must end with two catch-all segments split on recency only, so every account is assigned",
    )
    _require(0 < value["top_share"] < 1 and 0 < value["decline_ratio"] < 1,
             "customer_value.top_share and decline_ratio must be in (0, 1)")
    _require(value["shipping_states"] in ("fifty_states_and_dc", "all"),
             "customer_value.shipping_states must be fifty_states_and_dc or all")
    modeling = cfg["modeling"]
    _require(modeling["train_snapshot"] < modeling["validation_snapshot"] < modeling["evaluation_snapshot"]
             and {modeling["train_snapshot"], modeling["validation_snapshot"], modeling["evaluation_snapshot"]}
             <= set(snapshots["primary"]),
             "modeling: train < validation < evaluation, all primary snapshots")
    _require(all(0 < v < 1 for v in modeling["targeting_volumes"]), "modeling.targeting_volumes must be in (0, 1)")
    _require(int(modeling["benchmark_accounts"]) > 0 and int(modeling["within_category_min_class"]) > 0
             and int(modeling["bootstrap_resamples"]) > 0, "modeling counts must be positive")
    forecasting = cfg["forecasting"]
    _require(int(forecasting["moving_average_months"]) >= 1 and int(forecasting["seasonal_lag_months"]) >= 1,
             "forecasting.moving_average_months and seasonal_lag_months must be at least 1")
    _require(0 <= float(forecasting["blend_seasonal_weight"]) <= 1, "forecasting.blend_seasonal_weight must be in [0, 1]")
    periods = forecasting["evaluation_periods"]
    _require(len(periods) > 0 and all(p["start"] <= p["end"] for p in periods)
             and all(a["end"] < b["start"] for a, b in zip(periods, periods[1:])),
             "forecasting.evaluation_periods must be ordered and must not overlap")
    _require(all(p["start"].year == p["end"].year for p in periods),
             "forecasting.evaluation_periods must each lie within one calendar year")
    labels = [str(p["label"]) for p in periods]
    choice = forecasting["type_method_choice"]
    _require(str(choice["choose_on"]) in labels and str(choice["evaluate_on"]) in labels
             and labels.index(str(choice["choose_on"])) < labels.index(str(choice["evaluate_on"])),
             "forecasting.type_method_choice: choose_on must be an evaluation period before evaluate_on")
    econ = cfg["economics"]
    _require(int(econ["outcome_window_days"]) > 0, "economics.outcome_window_days must be positive")
    _require(all(0 < float(x) <= 1 for x in econ["depths"]) and list(econ["depths"]) == sorted(set(econ["depths"])),
             "economics.depths must be ascending shares in (0, 1]")
    _require(econ["targeting_category_type"] in CATEGORY_TYPE_ORDER, "economics.targeting_category_type must be a category type")
    a = econ["assumptions"]
    _require(0 < float(a["contribution_margin"]) <= 1 and 0 <= float(a["redemption_rate"]) <= 1
             and float(a["contact_cost"]) >= 0 and all(float(d) >= 0 for d in a["discounts"])
             and all(0 < float(e) < 1 for e in a["treatment_effects"]),
             "economics.assumptions: margin in (0, 1], redemption in [0, 1], costs and discounts >= 0, effects in (0, 1)")
    x = econ["experiment"]
    _require(0 < float(x["alpha"]) < 1 and 0 < float(x["power"]) < 1 and int(x["arms"]) >= 2
             and float(x["design_depth"]) in [float(v) for v in econ["depths"]],
             "economics.experiment: alpha and power in (0, 1), at least 2 arms, design_depth one of economics.depths")
    for t in econ["test_scenarios"]:
        _require(0 <= float(t["control_rate"]) <= 1 and 0 <= float(t["treatment_rate"]) <= 1 and float(t["accounts"]) > 0,
                 f"economics.test_scenarios: rates in [0, 1] and positive accounts ({t.get('name')})")
    _require(analysis["start_date"] <= periods[0]["start"] and periods[-1]["end"] <= analysis["end_date"],
             "forecasting.evaluation_periods must lie inside the analysis window")
    panel_end = max(int(y) for y in cfg["eligibility"]["forecast_panel_years"])
    _require(periods[0]["start"].year > panel_end,
             "forecasting: the forecast panel must be chosen from years before the first evaluation period")
    first = analysis["start_date"].year * 12 + analysis["start_date"].month - 1
    start = periods[0]["start"].year * 12 + periods[0]["start"].month - 1
    _require(start - first >= max(int(forecasting["seasonal_lag_months"]), int(forecasting["moving_average_months"])),
             "forecasting: every method needs its full history before the first evaluation month")
    retention = cfg["retention"]
    from datetime import timedelta
    _require(analysis["data_start"] < retention["adoption_start"] < analysis["end_date"],
             "retention.adoption_start must leave a look-back period after data_start")
    _require(
        retention["complete_follow_up_end"] + timedelta(days=max(snapshots["repeat_horizons_days"])) <= analysis["end_date"],
        "retention.complete_follow_up_end must leave the longest repeat horizon inside the window",
    )
    _require(
        set(cfg["eligibility"]["panel_years"]) <= set(cfg["eligibility"]["panel_multi_year_years"]),
        "eligibility.panel_years must be part of panel_multi_year_years",
    )
    _require(
        cfg["publication"]["min_accounts_per_group"] >= 30,
        "publication.min_accounts_per_group must be at least 30",
    )

    survey = cfg["survey"]
    _require(
        set(survey["allowed_fields"]) == APPROVED_SURVEY_FIELDS,
        f"survey.allowed_fields must be exactly {sorted(APPROVED_SURVEY_FIELDS)} (amendment A8)",
    )
    _require(
        set(survey["column_names"]) <= APPROVED_SURVEY_FIELDS,
        "survey.column_names may only map approved survey fields (amendment A8)",
    )
    _require(survey["use_as_model_features"] is False, "survey fields must never be model features (amendment A8)")

    percentiles = cfg["sensitivity"]["winsorize_percentiles"]
    _require(
        percentiles == sorted(set(percentiles)) and all(0.9 < p < 1 for p in percentiles),
        "sensitivity.winsorize_percentiles must be ascending values between 0.9 and 1",
    )
