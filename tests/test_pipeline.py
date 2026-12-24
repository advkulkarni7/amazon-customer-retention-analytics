"""End-to-end runs of the pipeline entry point without real data."""

import duckdb

from run_pipeline import main
from src.stages import STAGES

EXPECTED_SCHEMAS = {"raw", "stg", "core", "snap", "outcome", "model", "mart", "meta"}


def _run_log(database):
    con = duckdb.connect(str(database), read_only=True)
    try:
        schemas = {row[0] for row in con.execute("SELECT schema_name FROM information_schema.schemata").fetchall()}
        runs = con.execute("SELECT mode, status, stages_run, finished_at IS NOT NULL FROM meta.pipeline_runs").fetchall()
    finally:
        con.close()
    return schemas, runs


def test_dry_run_lists_every_stage(capsys):
    assert main(["--dry-run"]) == 0
    output = capsys.readouterr().out
    for stage in STAGES:
        assert stage.name in output


def test_fixture_run_succeeds_and_is_logged(tmp_path):
    database = tmp_path / "fixture.duckdb"
    assert main(["--fixtures", "--database", str(database)]) == 0
    schemas, runs = _run_log(database)
    assert EXPECTED_SCHEMAS <= schemas
    stages = ("check_inputs,acquire_reference,register_sources,audit_raw,clean_purchases,data_quality_report,"
              "published_statistics,"
              "core_model,category_framework,exploratory_analysis,retention_cycles,snapshots_inactivity,"
              "seasonality,survey_rfm_value,predictive_targeting,forecasting,campaign_economics,dashboard_exports,"
              "public_figures")
    assert runs == [("fixtures", "succeeded", stages, True)]


def test_real_mode_without_inputs_fails_clearly(tmp_path, capsys):
    empty = tmp_path / "raw"
    empty.mkdir()
    database = tmp_path / "real.duckdb"
    assert main(["--raw-dir", str(empty), "--database", str(database)]) == 1
    assert "missing required input files" in capsys.readouterr().err
    _, runs = _run_log(database)
    assert runs == [("real", "failed", "", True)]


def test_unexpected_error_is_recorded_as_a_failed_run(tmp_path, monkeypatch):
    import pytest

    import src.stages as stages

    def explode(ctx):
        raise RuntimeError("boom")

    monkeypatch.setattr(stages, "STAGES", (stages.Stage("explode", 0, "always fails", explode),))
    database = tmp_path / "crash.duckdb"
    with pytest.raises(RuntimeError):
        main(["--fixtures", "--database", str(database)])
    _, runs = _run_log(database)
    assert runs == [("fixtures", "failed", "", True)]


def test_unknown_stage_is_rejected(capsys):
    assert main(["--stages", "no_such_stage", "--dry-run"]) == 2
    assert "unknown stage" in capsys.readouterr().err


def test_stages_are_unique_and_in_phase_order():
    names = [stage.name for stage in STAGES]
    phases = [stage.phase for stage in STAGES]
    assert len(names) == len(set(names))
    assert phases == sorted(phases)


def test_runs_record_the_analysis_source(tmp_path, capsys):
    # Decision D-031: every run is labelled with the copy that fed it.
    database = tmp_path / "fixture.duckdb"
    assert main(["--fixtures", "--database", str(database), "--stages", "check_inputs"]) == 0
    assert "Provisional: based on the Kaggle copy" in capsys.readouterr().out
    con = duckdb.connect(str(database), read_only=True)
    try:
        assert con.execute("SELECT analysis_source, source_status FROM meta.pipeline_runs").fetchall() == [
            ("kaggle", "provisional")
        ]
    finally:
        con.close()


def test_missing_harvard_copy_does_not_block_a_kaggle_run(tmp_path, capsys):
    import shutil
    from pathlib import Path

    raw = tmp_path / "raw"
    shutil.copytree(Path(__file__).parent / "fixtures" / "kaggle", raw / "kaggle")
    database = tmp_path / "real.duckdb"
    assert main(["--raw-dir", str(raw), "--database", str(database), "--stages", "check_inputs"]) == 0
    output = capsys.readouterr().out
    assert "not present: harvard/amazon-purchases.csv (canonical copy; Harvard comparison pending, D-031)" in output
