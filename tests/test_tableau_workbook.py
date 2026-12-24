"""The Dashboard 3 Tableau workbook (D-064): built from the committed upload file, valid against Tableau's official
2026.3 schema, consistent with the upload file and the chart requirements, and kept out of git."""

import os
import re
import subprocess
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

import pytest

from src.config import load_config
from src.history_scan import FORBIDDEN
from src.tableau_workbook import (SCHEMA, USER_SCHEMA, Table, assign_fields, build, check, schema_intact,
                                  tableau_type, upload_path, validate)

ROOT = Path(__file__).resolve().parents[1]
windows_only = pytest.mark.skipif(os.name != "nt", reason="schema validation uses the .NET validator in Windows")


@pytest.fixture(scope="module")
def built():
    cfg = load_config()
    if not upload_path(cfg).is_file():
        pytest.skip("Dashboard 3 upload file not generated")
    content, tables = build(cfg)
    return cfg, content, tables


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


def test_workbook_matches_the_upload_file_and_the_chart(built):
    cfg, content, tables = built
    assert check(content, tables, cfg) == []
    root = ET.fromstring(content)
    assert root.get("version") == root.get("original-version") == "26.3"
    assert root.find("document-format-change-manifest/ManifestByVersion") is not None
    assert not re.search(rb"_\.fcp\.", content), "authored workbooks must not use feature prefixes"
    assert [w.get("name") for w in root.iter("worksheet")] == ["Threshold views"]


def test_workbook_holds_no_data_rows(built):
    _, content, tables = built
    text = content.decode("utf-8")
    numbers = {str(v) for t in tables for c, kind in t.columns if kind in ("integer", "real")
               for v in t.values[c] if v is not None and abs(v) >= 1000}
    leaked = sorted(n for n in numbers if re.search(rf"(?<![\w.]){re.escape(n)}(?![\w.])", text))
    assert not leaked, f"export values found in the workbook: {leaked[:5]}"


def test_build_is_repeatable(built):
    cfg, content, _ = built
    assert build(cfg)[0] == content


@windows_only
def test_workbook_is_valid_against_the_official_schema(built, tmp_path):
    _, content, _ = built
    twb = tmp_path / "d3.twb"
    twb.write_bytes(content)
    assert validate(twb) == []


@windows_only
def test_validator_reports_schema_errors(built, tmp_path):
    _, content, _ = built
    broken = content.replace(b"<worksheets>", b"<not-a-tableau-element />\n  <worksheets>", 1)
    twb = tmp_path / "broken.twb"
    twb.write_bytes(broken)
    issues = validate(twb)
    assert issues and "not-a-tableau-element" in issues[0]


def test_tableau_workbooks_stay_out_of_git():
    patterns = {line.strip() for line in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()}
    assert {"*.twb", "*.twbx"} <= patterns
    assert any(re.search(p, "dashboards/tableau/x.twb") for p in FORBIDDEN)
    tracked = subprocess.run(["git", "-C", str(ROOT), "ls-files", "*.twb", "*.twbx"], capture_output=True,
                             text=True, check=True).stdout.split()
    assert not tracked
