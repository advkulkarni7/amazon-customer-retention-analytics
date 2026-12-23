"""Privacy rules for the repository and separation of benchmarks from pipeline code."""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def test_gitignore_excludes_private_data():
    patterns = {
        line.strip()
        for line in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    }
    for required in ("data/raw/*", "data/processed/*", "database/*", "*.duckdb", ".venv/", "kaggle.json"):
        assert required in patterns, f".gitignore must contain {required}"


def test_pipeline_code_never_reads_benchmarks():
    # Rule: never hardcode benchmark outputs. Only tests may open tests/benchmarks.yaml.
    code_files = [ROOT / "run_pipeline.py", *(ROOT / "src").rglob("*.py"), *(ROOT / "sql").rglob("*.sql")]
    offenders = [p.relative_to(ROOT) for p in code_files if "benchmarks" in p.read_text(encoding="utf-8").lower()]
    assert not offenders, f"pipeline code references the benchmarks file: {offenders}"


def test_benchmarks_file_parses_with_tolerances():
    benchmarks = yaml.safe_load((ROOT / "tests" / "benchmarks.yaml").read_text(encoding="utf-8"))
    assert benchmarks["tolerances"]["auc_paired_gain"] == 0.005
    assert benchmarks["dataset"]["raw_purchase_records"] == 1850717
    assert benchmarks["snapshot_2021_10_31"]["eligible_relationships"] == 199340
