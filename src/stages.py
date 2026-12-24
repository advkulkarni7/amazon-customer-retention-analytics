"""Pipeline stage registry.

Every stage in the phased plan is registered here, so `run_pipeline.py --dry-run`
shows the whole roadmap. A stage without an implementation is reported as
pending and skipped; implementations are added phase by phase.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from src.config import source_label
from src.context import StageContext, StageError
from src.campaign import campaign_economics
from src.core_model import category_framework, core_model
from src.dashboard_exports import dashboard_exports
from src.exploratory import exploratory_analysis
from src.forecasting import forecasting
from src.retention import retention_cycles
from src.customer_value import survey_rfm_value
from src.predictive import predictive_targeting
from src.public_figures import public_figures
from src.published_statistics import published_statistics
from src.seasonality import seasonality
from src.snapshots import snapshots_inactivity
from src.quality import clean_purchases, data_quality_report
from src.sources import acquire_reference, audit_raw, register_sources, source_files

__all__ = ["STAGES", "Stage", "StageContext", "StageError", "get_stages"]


@dataclass(frozen=True)
class Stage:
    name: str
    phase: int
    description: str
    run: Callable[[StageContext], None] | None = None

    @property
    def implemented(self) -> bool:
        return self.run is not None


def check_inputs(ctx: StageContext) -> None:
    """Confirm the configured source files are present in the input folders."""
    ctx.log(f"  analysis source: {ctx.cfg['sources']['analysis_source']}. {source_label(ctx.cfg)}")
    missing_required: list[str] = []
    for f in source_files(ctx.cfg, ctx.raw_dir):
        label = f"{f.source}/{f.path.name}"
        if f.path.is_file():
            ctx.log(f"  found {label} ({f.path.stat().st_size:,} bytes)")
        elif f.required:
            missing_required.append(label)
        elif f.source == "harvard":
            ctx.log(f"  not present: {label} (canonical copy; Harvard comparison pending, D-031)")
        else:
            ctx.log(f"  optional input not present: {label}")
    if missing_required:
        raise StageError(
            f"missing required input files in {ctx.raw_dir}: {', '.join(missing_required)}. "
            "Place the manually downloaded files there (see README), or use --fixtures for synthetic test data."
        )


STAGES: tuple[Stage, ...] = (
    Stage("check_inputs", 0, "Confirm the configured source files are present", check_inputs),
    Stage("acquire_reference", 1, "Download the CPI-U series once if not stored", acquire_reference),
    Stage("register_sources", 1, "Record file hashes, sizes, row counts and columns", register_sources),
    Stage("audit_raw", 1, "Load raw tables, profile dates, compare Harvard with Kaggle", audit_raw),
    Stage("clean_purchases", 2, "Typed staging, flags, analysis window, de-duplicated version", clean_purchases),
    Stage("data_quality_report", 2, "Data quality checks, investigations, utilization matrix", data_quality_report),
    Stage("published_statistics", 2, "Dataset paper statistics recomputed from the analysis copy", published_statistics),
    Stage("core_model", 3, "Dimensions, purchase-day facts and monthly grids", core_model),
    Stage("category_framework", 3, "Category panel, point-in-time eligibility, departments, typology", category_framework),
    Stage("exploratory_analysis", 4, "Trends, decomposition, CPI adjustment, concentration", exploratory_analysis),
    Stage("retention_cycles", 5, "Cohorts, repeat rates, Kaplan-Meier curves, purchase cycles", retention_cycles),
    Stage("snapshots_inactivity", 6, "Snapshot features and outcomes, thresholds, overdue rules", snapshots_inactivity),
    Stage("seasonality", 7, "Seasonal indices, holiday cohorts, retail calendar", seasonality),
    Stage("survey_rfm_value", 8, "Account composition, RFM snapshots, customer value", survey_rfm_value),
    Stage("predictive_targeting", 9, "Return models, calibration, bootstrap, targeting policy", predictive_targeting),
    Stage("forecasting", 10, "Baseline monthly forecasts and backtests", forecasting),
    Stage("campaign_economics", 11, "Financial scenario calculator and experiment sizing", campaign_economics),
    Stage("dashboard_exports", 12, "Aggregated, suppression-checked Tableau exports", dashboard_exports),
    Stage("public_figures", 13, "Public figures file, document check, sensitivity and evaluation reports", public_figures),
)


def get_stages(names: Sequence[str] | None = None) -> list[Stage]:
    """All stages, or the named ones, always in pipeline order."""
    if not names:
        return list(STAGES)
    known = {stage.name for stage in STAGES}
    unknown = [name for name in names if name not in known]
    if unknown:
        raise StageError(f"unknown stage(s): {', '.join(unknown)}")
    return [stage for stage in STAGES if stage.name in names]
