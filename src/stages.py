"""Pipeline stage registry.

Every stage in the phased plan is registered here, so `run_pipeline.py --dry-run`
shows the whole roadmap. A stage without an implementation is reported as
pending and skipped; implementations are added phase by phase.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import duckdb


class StageError(RuntimeError):
    """A stage could not complete; the pipeline stops with a failure."""


@dataclass
class StageContext:
    cfg: dict[str, Any]
    con: duckdb.DuckDBPyConnection
    raw_dir: Path
    mode: str  # "real" or "fixtures"
    log: Callable[[str], None] = print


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
    """Confirm the configured source files are present in the input folder."""
    missing_required: list[str] = []
    for spec in ctx.cfg["sources"]["files"].values():
        path = ctx.raw_dir / spec["file"]
        if path.is_file():
            ctx.log(f"  found {spec['file']} ({path.stat().st_size:,} bytes)")
        elif spec["required"]:
            missing_required.append(spec["file"])
        else:
            ctx.log(f"  optional input not present: {spec['file']}")
    if missing_required:
        raise StageError(
            f"missing required input files in {ctx.raw_dir}: {', '.join(missing_required)}. "
            "Run Phase 1 data acquisition first, or use --fixtures for synthetic test data."
        )


STAGES: tuple[Stage, ...] = (
    Stage("check_inputs", 0, "Confirm the configured source files are present", check_inputs),
    Stage("acquire_sources", 1, "Download sources; record versions, hashes and schemas"),
    Stage("audit_raw", 1, "Load raw tables; compare Harvard with the Kaggle copy"),
    Stage("clean_purchases", 2, "Typed staging, flags, analysis window, de-duplicated version"),
    Stage("data_quality_report", 2, "Data quality checks, investigations, utilization matrix"),
    Stage("core_model", 3, "Dimensions, purchase-day facts and monthly grids"),
    Stage("category_framework", 3, "Category panel, point-in-time eligibility, departments, typology"),
    Stage("exploratory_analysis", 4, "Trends, decomposition, CPI adjustment, concentration"),
    Stage("retention_cycles", 5, "Cohorts, repeat rates, Kaplan-Meier curves, purchase cycles"),
    Stage("snapshots_inactivity", 6, "Snapshot features and outcomes, thresholds, overdue rules"),
    Stage("seasonality", 7, "Seasonal indices, holiday cohorts, retail calendar"),
    Stage("survey_rfm_value", 8, "Account composition, RFM snapshots, customer value"),
    Stage("predictive_targeting", 9, "Return models, calibration, bootstrap, targeting policy"),
    Stage("forecasting", 10, "Baseline monthly forecasts and backtests"),
    Stage("campaign_economics", 11, "Financial scenario calculator and experiment sizing"),
    Stage("dashboard_exports", 12, "Aggregated, suppression-checked Tableau exports"),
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
