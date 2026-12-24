"""Phase 12: suppression rules, reconciliation and the export stage on synthetic fixtures."""

import duckdb
import numpy as np
import pandas as pd
import pytest
import yaml

from run_pipeline import main
from src.config import DEFAULT_CONFIG_PATH, load_config
from src.dashboard_exports import exposed_partitions, reconcile, suppress
from src.dashboard_specs import FIELDS, Export, exports


def _frame(rows, totals=()):
    cols = ["analysis_source", "source_status", "provisional_note", "label_version", "row_type", "is_suppressed",
            "is_complementary", "year", "segment", "accounts", "share_of_accounts", "median_spending"]
    data = [["k", "p", "note", "x", "group", False, False, *r] for r in rows]
    data += [["k", "p", "note", "x", "total", False, False, *t] for t in totals]
    df = pd.DataFrame(data, columns=cols)
    df.attrs["integers"] = ["accounts"]
    return df


SPEC = Export("t", "test", "test", "year × segment", "SELECT 1", ["year", "segment"], "accounts",
              additive_cols=["accounts", "share_of_accounts"], partition_by=["year"])


def test_small_groups_are_withheld_and_complemented():
    raw = _frame([(2021, "A", 500, 0.5, 10.0), (2021, "B", 480, 0.48, 12.0), (2021, "C", 20, 0.02, 14.0)],
                 totals=[(2021, None, 1000, None, None)])
    out = suppress(raw, SPEC, 30)
    small = out[out.segment == "C"].iloc[0]
    assert small.is_suppressed and pd.isna(small.accounts) and pd.isna(small.median_spending)
    comp = out[out.is_complementary]
    assert list(comp.segment) == ["B"]                       # the smallest other group
    assert pd.isna(comp.iloc[0].accounts) and comp.iloc[0].median_spending == 12.0   # count withheld, rate kept
    assert not exposed_partitions(out, raw["accounts"].astype(float), SPEC, pd.Series(False, index=out.index))


def test_no_complement_when_the_total_is_withheld_or_two_cells_are_hidden():
    raw = _frame([(2021, "A", 20, 0.5, 1.0), (2021, "B", 5, 0.5, 2.0)], totals=[(2021, None, 25, None, None)])
    out = suppress(raw, SPEC, 30)
    assert out[out.row_type == "total"].is_suppressed.all()  # a total under 30 is withheld too
    assert not out.is_complementary.any()


def test_zero_groups_are_shown_and_a_lone_group_withholds_its_total():
    raw = _frame([(2022, "A", 0, 0.0, None), (2022, "B", 12, 1.0, 5.0)], totals=[(2022, None, 40, None, None)])
    out = suppress(raw, SPEC, 30)
    assert out[out.segment == "A"].accounts.iloc[0] == 0 and not out[out.segment == "A"].is_suppressed.iloc[0]
    assert out[out.row_type == "total"].is_suppressed.all()  # nothing else to withhold, so the total goes


def test_data_quality_groups_keep_their_count_only():
    spec = Export("t", "test", "test", "g", "SELECT 1", ["year", "segment"], "accounts", dq_col="is_dq")
    raw = _frame([(2021, "A", 500, 0.9, 10.0), (2021, "not matched", 2, 0.1, 99.0)])
    raw["is_dq"] = [False, True]
    out = suppress(raw, spec, 30)
    dq = out[out.is_dq].iloc[0]
    assert dq.accounts == 2 and pd.isna(dq.median_spending) and pd.isna(dq.share_of_accounts) and not dq.is_suppressed


def test_reconcile_catches_a_changed_cell(tmp_path):
    raw = _frame([(2021, "A", 500, 0.5, 10.0), (2021, "B", 500, 0.5, 12.0)])
    out = suppress(raw, SPEC, 30)
    path = tmp_path / "t.csv"
    out.to_csv(path, index=False)
    assert reconcile(SPEC, raw, path) == []
    tampered = pd.read_csv(path)
    tampered.loc[0, "median_spending"] = 11.0
    tampered.loc[1, "accounts"] = np.nan                     # blank without being withheld
    tampered.to_csv(path, index=False)
    problems = reconcile(SPEC, raw, path)
    assert any("median_spending" in p for p in problems) and any("blank without" in p for p in problems)


def test_every_export_has_a_defined_size_field_and_rule():
    for spec in exports(load_config()):
        assert spec.dashboard and spec.title and spec.grain
        if spec.size_col:
            assert spec.size_col in FIELDS and FIELDS[spec.size_col][1] == "NEVER SUM", spec.name
    assert all(rule in ("SUM", "NEVER SUM", "DO NOT AGGREGATE", "DIMENSION") for _, rule in FIELDS.values())


@pytest.fixture(scope="module")
def db(tmp_path_factory):
    text = DEFAULT_CONFIG_PATH.read_text(encoding="utf-8")
    text = text.replace("analysis_source: kaggle", "analysis_source: harvard")
    text = text.replace("analysis_source_status: provisional", "analysis_source_status: canonical")
    cfg = yaml.safe_load(text)
    cfg["modeling"]["bootstrap_resamples"] = 20
    folder = tmp_path_factory.mktemp("phase12")
    (folder / "config.yaml").write_text(yaml.safe_dump(cfg, sort_keys=False), encoding="utf-8")
    assert main(["--fixtures", "--config", str(folder / "config.yaml"), "--database", str(folder / "f.duckdb")]) == 0
    con = duckdb.connect(str(folder / "f.duckdb"), read_only=True)
    yield con
    con.close()


def test_phase12_checks_pass_on_fixtures(db):
    results = dict(db.execute("SELECT check_name, passed FROM meta.analysis_checks WHERE phase = 12").fetchall())
    assert len(results) >= 8 and all(results.values()), results
    assert "no customer identifiers in any export" in results


def test_no_export_query_returns_an_identifier_column(db):
    for spec in exports(load_config()):
        for sql in filter(None, (spec.sql, spec.totals_sql)):
            columns = [d[0].lower() for d in db.execute(sql).description]
            assert "customer_id" not in columns and all(c in FIELDS for c in columns), (spec.name, columns)


EXPORT_DIR = load_config()["paths"]["public_exports_dir"]


def _committed_exports():
    from pathlib import Path
    from src.config import PROJECT_ROOT
    folder = PROJECT_ROOT / EXPORT_DIR
    return {spec.name: pd.read_csv(folder / f"{spec.name}.csv") for spec in exports(load_config())
            if (folder / f"{spec.name}.csv").is_file()}


def test_every_build_guide_chart_finds_its_rows_and_fields():
    """The committed exports carry every field, filter value and published row the build guide's charts use."""
    from src.dashboard_exports import chart_problems
    frames = _committed_exports()
    assert len(frames) == len(exports(load_config()))
    problems = chart_problems(frames)
    assert problems == [], "\n".join(problems)


def test_every_export_named_in_the_build_guide_has_chart_requirements():
    from src.dashboard_exports import guide_exports
    from src.dashboard_specs import CHARTS
    named = guide_exports()
    assert named and named <= {c.export for c in CHARTS}, sorted(named - {c.export for c in CHARTS})
    assert {c.export for c in CHARTS} <= {s.name for s in exports(load_config())}


def test_committed_export_keys_are_unique():
    for spec in exports(load_config()):
        df = _committed_exports()[spec.name]
        if spec.keys:
            assert not df[df["row_type"] == "group"].duplicated(subset=spec.keys).any(), spec.name


def test_chart_check_catches_a_missing_level():
    """The Dashboard 3 gap of Phase 12 (account-level rows missing) fails the chart check."""
    from src.dashboard_exports import chart_problems
    frames = _committed_exports()
    frames["d3_inactivity_thresholds"] = frames["d3_inactivity_thresholds"].query("level != 'account'")
    assert any("level = account" in p for p in chart_problems(frames))


def _committed_upload_files():
    from src.config import PROJECT_ROOT
    from src.dashboard_exports import UPLOAD_SUBDIR, read_upload_file, upload_file_name, upload_plan
    folder = PROJECT_ROOT / EXPORT_DIR / UPLOAD_SUBDIR
    return {key: read_upload_file(folder / upload_file_name(key)) for key in upload_plan()
            if (folder / upload_file_name(key)).is_file()}


def test_one_upload_file_per_dashboard_holds_its_charts_exports():
    """Seven .xlsx files (Dashboards 1-6 and Methodology); each sheet is one export, every export is in a file."""
    from src.dashboard_exports import EXTRA_SHEETS, upload_plan
    plan = upload_plan()
    assert list(plan) == ["1", "2", "3", "4", "5", "6", "M"]
    assert {n for names in plan.values() for n in names} == {s.name for s in exports(load_config())}
    files = _committed_upload_files()
    assert set(files) == set(plan)
    for key, frames in files.items():
        assert list(frames) == plan[key] + list(EXTRA_SHEETS.get(key, {})), key


def test_committed_upload_files_match_the_csv_exports_and_charts():
    """Every sheet equals its committed CSV cell by cell (withheld cells blank), and every chart finds its fields,
    rows and published values in its own dashboard's file."""
    from src.config import PROJECT_ROOT
    from src.dashboard_exports import EXTRA_SHEETS, _cells_differ, chart_problems
    from src.dashboard_specs import CHARTS
    csvs = _committed_exports()
    for key, frames in _committed_upload_files().items():
        extras = EXTRA_SHEETS.get(key, {})
        for name, sheet in frames.items():
            csv = pd.read_csv(PROJECT_ROOT / EXPORT_DIR / extras[name]) if name in extras else csvs[name]
            assert _cells_differ(csv, sheet) == 0, (key, name)
        problems = chart_problems(frames, [c for c in CHARTS if c.dashboard == key])
        assert problems == [], "\n".join(problems)


def test_upload_files_keep_true_false_columns_with_blanks(tmp_path):
    """A true/false column with withheld (blank) cells reads back as true/false, not 1.0/0.0, and a text cell that
    starts with '=' is stored as text, never as a formula."""
    from openpyxl import Workbook
    from src.dashboard_exports import _excel_value, read_upload_file
    wb = Workbook(write_only=True)
    sheet = wb.create_sheet("s")
    sheet.append(["flag", "text", "day"])
    for row in ([True, "=1+1", pd.Timestamp("2021-10-31")], [np.nan, "plain", pd.NaT], [False, "", None]):
        sheet.append([_excel_value(sheet, v) for v in row])
    wb.save(tmp_path / "t.xlsx")
    frame = read_upload_file(tmp_path / "t.xlsx")["s"]
    assert frame["flag"].tolist()[0] is True and frame["flag"].tolist()[2] is False and pd.isna(frame["flag"][1])
    assert frame["text"].tolist()[0] == "=1+1" and pd.isna(frame["text"][2])
    assert str(frame["day"][0].date()) == "2021-10-31" and pd.isna(frame["day"][1])
