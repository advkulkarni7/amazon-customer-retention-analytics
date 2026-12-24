"""The Dashboard 3 Tableau workbook (D-064): built from the committed upload file, valid against Tableau's published
2026.3 schema, consistent with the upload file, the build guide's chart requirements and config.yaml, and kept out
of git. The check against the schema inside the installed Tableau is a local, git-ignored script (local/), never
part of these tests."""

import os
import re
import subprocess
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

import pytest

from src.config import load_config
from src.history_scan import FORBIDDEN
from src.tableau_workbook import (CHART_SHEETS, DASHBOARD_NAME, FEATURES, HEIGHT, ORANGE, SCHEMA, USER_SCHEMA, WIDTH,
                                  WS_LINES, Box, Table, assign_fields, build, check, place, schema_intact,
                                  tableau_type, upload_path, validate)

ROOT = Path(__file__).resolve().parents[1]
windows_only = pytest.mark.skipif(os.name != "nt", reason="schema validation uses the .NET validator in Windows")


@pytest.fixture(scope="module")
def built():
    cfg = load_config()
    if not upload_path(cfg).is_file():
        pytest.skip("Dashboard 3 upload file not generated")
    content, tables = build(cfg)
    return cfg, content, tables, ET.fromstring(content)


def test_schema_copy_is_tableaus_published_file():
    assert schema_intact(), f"{SCHEMA.name} differs from the file published by Tableau"
    stub = USER_SCHEMA.read_text(encoding="utf-8")
    assert "NOT part of Tableau's published schema" in stub and stub.count("<xs:attributeGroup ") == 1


def test_tableau_types_follow_the_excel_cells():
    assert tableau_type([True, False, None]) == "boolean"
    assert tableau_type([1, 2, None]) == "integer"
    assert tableau_type([1, 2.5]) == "real"
    assert tableau_type([datetime(2021, 10, 31), None]) == "date"
    assert tableau_type([datetime(2021, 10, 31, 12, 30)]) == "datetime"
    assert tableau_type(["a", None]) == "string" and tableau_type([None]) == "string"


def test_repeated_column_names_get_the_table_name():
    tables = [Table("a", 1, [("snapshot_date", "date"), ("x", "real")]),
              Table("b", 1, [("snapshot_date", "date"), ("y", "real")])]
    assign_fields(tables, "seed")
    assert tables[0].field("snapshot_date") == "snapshot_date"
    assert tables[1].field("snapshot_date") == "snapshot_date (b)" and tables[1].field("y") == "y"
    assert tables[0].object_id != tables[1].object_id


def test_dashboard_zones_must_fill_their_container():
    parent = ET.Element("zones")
    place(parent, Box("vert", 100, [Box("text", 60), Box("text", 40)]), 0, 0, WIDTH, 100, [0], None)
    with pytest.raises(ValueError):
        place(parent, Box("vert", 100, [Box("text", 60), Box("text", 30)]), 0, 0, WIDTH, 100, [0], None)


def test_workbook_meets_the_guide_and_the_upload_file(built):
    cfg, content, tables, root = built
    assert check(content, tables, cfg) == []
    # The format Tableau 2026.3 writes and loads: version 18.1 with an explicit feature manifest. It refused to load
    # version 26.3 with <ManifestByVersion /> (D-064).
    assert root.get("version") == "18.1" and root.get("original-version") is None
    assert tuple(c.tag for c in root.find("document-format-change-manifest")) == FEATURES
    assert not re.search(rb"_\.fcp\.", content), "authored workbooks must not use feature prefixes"
    sheets = {w.get("name") for w in root.iter("worksheet")}
    assert set().union(*CHART_SHEETS.values()) <= sheets


def test_dashboard_is_fixed_size_and_opens_first(built):
    *_, root = built
    dash = root.find("dashboards/dashboard")
    assert dash.get("name") == DASHBOARD_NAME
    size = dash.find("size").attrib
    assert size == {"maxheight": str(HEIGHT), "maxwidth": str(WIDTH), "minheight": str(HEIGHT),
                    "minwidth": str(WIDTH)}
    first = root.find("windows/window")
    assert first.get("class") == "dashboard" and first.get("maximized") == "true"
    assert [w.get("name") for w in root.iter("window") if w.get("maximized")] == [DASHBOARD_NAME]
    controls = {z.get("param") for z in dash.iter("zone") if z.get("type-v2") == "paramctrl"}
    assert controls == {"[Parameters].[p_snapshot]", "[Parameters].[p_threshold]", "[Parameters].[p_category_type]"}
    assert all(z.get("mode") == "compact" for z in dash.iter("zone") if z.get("type-v2") == "paramctrl")


def test_parameter_controls_show_the_current_value(built):
    *_, root = built
    params = root.find("datasources/datasource[@name='Parameters']")
    threshold = params.find("column[@name='[p_threshold]']")
    assert threshold.get("value") == "90" and threshold.get("alias") == "90 days"
    snapshot = params.find("column[@name='[p_snapshot]']")
    assert snapshot.get("value") == "#2021-10-31#" and snapshot.get("alias") == "October 2021"
    # A parameter offers no "(All)": snapshots cannot be combined.
    assert [m.get("value") for m in snapshot.iter("member")] == ["#2019-10-31#", "#2020-10-31#", "#2021-10-31#"]


def test_threshold_chart_formats_markers_and_colours(built):
    *_, root = built
    ws = root.find(f"worksheets/worksheet[@name='{WS_LINES}']")
    rows = ws.find("table/rows").text
    assert rows.count(" + ") == 2 and "Multiple Values" not in rows      # one percentage axis per measure
    panes = ws.findall("table/panes/pane")
    assert all(p.find("mark").get("class") == "Line" for p in panes)
    assert all(p.find("style/style-rule/format[@attr='mark-markers-mode']").get("value") == "all" for p in panes)
    (line,) = ws.iter("reference-line")
    assert line.get("value-column") == "[Parameters].[p_threshold]"
    assert ws.find("table/style/style-rule[@element='refline']/format[@attr='stroke-color']").get("value") == ORANGE
    ds = next(d for d in root.iter("datasource") if d.get("name", "").startswith("federated."))
    colours = {b.text.strip('"'): m.get("to") for enc in ds.iter("encoding") if "calc_level" in enc.get("field")
               for m in enc.iter("map") for b in m.iter("bucket")}
    assert set(colours) == {"account", "relationship"} and ORANGE not in colours.values()
    for name in ("precision", "recall", "prevalence"):
        assert ds.find(f"column[@name='[{name}]']").get("default-format") == "p0.0%"


def test_workbook_holds_no_data_rows(built):
    _, content, tables, _ = built
    # Zone geometry (x, y, w, h in 1/100,000ths of the dashboard; fixed sizes in px) can equal a count by chance.
    text = re.sub(r' (?:x|y|w|h|fixed-size)="\d+"', "", content.decode("utf-8"))
    numbers = {str(v) for t in tables for c, kind in t.columns if kind in ("integer", "real")
               for v in t.values[c] if v is not None and abs(v) >= 1000}
    leaked = sorted(n for n in numbers if re.search(rf"(?<![\w.]){re.escape(n)}(?![\w.])", text))
    assert not leaked, f"export values found in the workbook: {leaked[:5]}"


def test_build_is_repeatable(built):
    cfg, content, *_ = built
    assert build(cfg)[0] == content


@windows_only
def test_workbook_is_valid_against_the_published_schema(built, tmp_path):
    _, content, *_ = built
    twb = tmp_path / "d3.twb"
    twb.write_bytes(content)
    assert validate(twb) == []


@windows_only
def test_validator_reports_schema_errors(built, tmp_path):
    _, content, *_ = built
    broken = content.replace(b"<worksheets>", b"<not-a-tableau-element />\n  <worksheets>", 1)
    twb = tmp_path / "broken.twb"
    twb.write_bytes(broken)
    issues = validate(twb)
    assert issues and "not-a-tableau-element" in issues[0]


def test_tableau_workbooks_and_local_checks_stay_out_of_git():
    patterns = {line.strip() for line in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()}
    assert {"*.twb", "*.twbx", "local/"} <= patterns
    for path in ("dashboards/tableau/x.twb", "local/tableau_load_check.py"):
        assert any(re.search(p, path) for p in FORBIDDEN), path
    tracked = subprocess.run(["git", "-C", str(ROOT), "ls-files"], capture_output=True, text=True,
                             check=True).stdout.split()
    assert not [p for p in tracked if p.endswith((".twb", ".twbx")) or p.startswith("local/")]


def test_no_tracked_file_reads_tableaus_program_files():
    # The owner moved the check against the schema inside Tableau's program files to local/ (licence terms).
    markers = ("tablang" + "res", "TQRC_" + "FILEFORMAT", "rcc_" + "resources")
    tracked = subprocess.run(["git", "-C", str(ROOT), "ls-files"], capture_output=True, text=True,
                             check=True).stdout.split()
    offenders = [p for p in tracked if p.endswith((".py", ".md", ".yaml", ".yml", ".txt", ".xsd"))
                 and any(m in (ROOT / p).read_text(encoding="utf-8", errors="replace") for m in markers)]
    assert not offenders, offenders
