"""Single entry point for the analytics pipeline.

    python run_pipeline.py                  run every implemented stage on data/raw/
    python run_pipeline.py --fixtures       run on synthetic test fixtures (temporary database)
    python run_pipeline.py --dry-run        list the stages and whether they are implemented
    python run_pipeline.py --stages A B     run only the named stages (in pipeline order)

Exit codes: 0 success, 1 a stage failed, 2 invalid arguments.
"""

from __future__ import annotations

import argparse
import sys
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path

from src.config import config_sha256, load_config, resolve_path, source_label
from src.db import connect, run_sql_file, sql_params
from src.stages import Stage, StageContext, StageError, get_stages

BOOTSTRAP_SQL = "00_create_schemas.sql"


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Amazon customer retention analytics pipeline")
    parser.add_argument("--config", type=Path, default=None, help="path to config.yaml")
    parser.add_argument("--fixtures", action="store_true", help="use synthetic test fixtures instead of data/raw/")
    parser.add_argument("--raw-dir", type=Path, default=None, help="override the input folder")
    parser.add_argument("--database", type=Path, default=None, help="override the DuckDB database path")
    parser.add_argument("--stages", nargs="+", metavar="STAGE", help="run only these stages")
    parser.add_argument("--dry-run", action="store_true", help="list stages without running them")
    return parser.parse_args(argv)


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def print_stage_list(stages: list[Stage]) -> None:
    print(f"{'Phase':<6} {'Stage':<22} {'Status':<12} Description")
    for stage in stages:
        status = "implemented" if stage.implemented else "pending"
        print(f"{stage.phase:<6} {stage.name:<22} {status:<12} {stage.description}")


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    cfg = load_config(args.config)
    try:
        stages = get_stages(args.stages)
    except StageError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.dry_run:
        print_stage_list(stages)
        return 0

    mode = "fixtures" if args.fixtures else "real"
    raw_dir = args.raw_dir or resolve_path(cfg, "fixtures_dir" if args.fixtures else "raw_dir")
    if args.database:
        database = args.database
    elif args.fixtures:
        database = Path(tempfile.mkdtemp(prefix="amazon_fixture_run_")) / "fixture_run.duckdb"
    else:
        database = resolve_path(cfg, "database")

    run_id = uuid.uuid4().hex[:12]
    print(f"Run {run_id} | mode: {mode} | inputs: {raw_dir} | database: {database}")
    print(source_label(cfg))

    status, ran, pending, failed_stage = "succeeded", [], [], None
    con = connect(database)
    try:
        run_sql_file(con, resolve_path(cfg, "sql_dir") / BOOTSTRAP_SQL, sql_params(cfg))
        con.execute(
            "INSERT INTO meta.pipeline_runs (run_id, started_at, mode, status, config_sha256, analysis_source, "
            "source_status) VALUES (?, ?, ?, 'running', ?, ?, ?)",
            [
                run_id,
                utc_now(),
                mode,
                config_sha256(args.config),
                cfg["sources"]["analysis_source"],
                cfg["sources"]["analysis_source_status"],
            ],
        )
        ctx = StageContext(cfg=cfg, con=con, raw_dir=raw_dir, mode=mode, run_id=run_id)
        for stage in stages:
            if not stage.implemented:
                pending.append(stage.name)
                print(f"[skip] {stage.name} (pending, Phase {stage.phase})")
                continue
            print(f"[run ] {stage.name}: {stage.description}")
            try:
                stage.run(ctx)
            except StageError as exc:
                sys.stdout.flush()  # keep the error after the progress lines
                print(f"[fail] {stage.name}: {exc}", file=sys.stderr, flush=True)
                status, failed_stage = "failed", stage.name
                break
            except Exception:
                # Unexpected error: record the failed run, then show the full traceback.
                sys.stdout.flush()
                print(f"[fail] {stage.name}: unexpected error", file=sys.stderr, flush=True)
                con.execute(
                    "UPDATE meta.pipeline_runs SET finished_at = ?, status = 'failed', stages_run = ? WHERE run_id = ?",
                    [utc_now(), ",".join(ran), run_id],
                )
                raise
            ran.append(stage.name)
        con.execute(
            "UPDATE meta.pipeline_runs SET finished_at = ?, status = ?, stages_run = ? WHERE run_id = ?",
            [utc_now(), status, ",".join(ran), run_id],
        )
    finally:
        con.close()

    if failed_stage:
        print(f"Run {run_id} failed at stage {failed_stage}; {len(ran)} stage(s) completed before it.")
        return 1
    print(f"Run {run_id} succeeded: {len(ran)} stage(s) run, {len(pending)} pending.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
