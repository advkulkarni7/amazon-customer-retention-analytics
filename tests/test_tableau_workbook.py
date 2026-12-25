"""The Tableau workbook (D-064): all seven pages built from the committed upload files, valid against Tableau's
published 2026.3 schema, consistent with the upload files, the build guide's chart requirements and config.yaml, and
kept out of git. The check against the schema inside the installed Tableau is a local, git-ignored script (local/),
never part of these tests."""

import io
import os
import re
import zipfile
import subprocess
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

import pytest

from src.config import load_config
from src.dashboard_exports import upload_file_name
from src.history_scan import ALLOWED, FORBIDDEN
from src.tableau_workbook import (CONTROL_TITLES, HEIGHT, HEIGHT_D4, ORANGE, PAGE_KEYS, PURPLE, SHORT, TEAL, WIDTH, build,
                                  check, findings_problems, package_bytes, package_problems, page_name,
                                  readme_findings, simulate, upload_folder)
from src.tableau_xml import (FEATURES, SCHEMA, USER_SCHEMA, Box, Table, assign_fields, place, schema_intact,
                             tableau_type, validate)

ROOT = Path(__file__).resolve().parents[1]
ALLOWED_PACKAGE = "dashboards/tableau/amazon_customer_retention_dashboards.twbx"
windows_only = pytest.mark.skipif(os.name != "nt", reason="schema validation uses the .NET validator in Windows")


@pytest.fixture(scope="module")
def built():
    cfg = load_config()
    if not all((upload_folder(cfg) / upload_file_name(k)).is_file() for k in PAGE_KEYS):
        pytest.skip("upload files not generated")
    content, ctx, pages = build(cfg)
    return cfg, content, ctx, pages, ET.fromstring(content)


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


def test_dashboard_zones_must_fill_their_container():
    parent = ET.Element("zones")
    place(parent, Box("vert", 100, [Box("text", 60), Box("text", 40)]), 0, 0, 1400, 100, [0], None, (1400, 900))
    with pytest.raises(ValueError):
        place(parent, Box("vert", 100, [Box("text", 60), Box("text", 30)]), 0, 0, 1400, 100, [0], None, (1400, 900))


def test_every_page_passes_its_checks(built):
    _, content, ctx, pages, _ = built
    problems = check(content, ctx, pages)
    assert problems == {name: [] for name in problems}, {k: v for k, v in problems.items() if v}


def test_format_is_the_one_tableau_loads(built):
    _, content, *_, root = built
    # Tableau 2026.3 refused version 26.3 with <ManifestByVersion /> (D-064); it writes 18.1 with a feature list.
    assert root.get("version") == "18.1" and root.get("original-version") is None
    assert tuple(c.tag for c in root.find("document-format-change-manifest")) == FEATURES
    assert not re.search(rb"_\.fcp\.", content), "authored workbooks must not use feature prefixes"


def test_only_the_seven_pages_show(built):
    *_, root = built
    windows = list(root.iter("window"))
    assert [w.get("name") for w in windows if w.get("hidden") != "true"] == [page_name(k) for k in PAGE_KEYS]
    assert all(w.get("hidden") == "true" for w in windows if w.get("class") == "worksheet")
    assert [w.get("name") for w in windows if w.get("maximized")] == [page_name("1")]
    for d in root.iter("dashboard"):
        tall = HEIGHT_D4 if d.get("name") == page_name("4") else HEIGHT
        assert d.find("size").attrib == {"maxheight": str(tall), "maxwidth": str(WIDTH), "minheight": str(tall),
                                         "minwidth": str(WIDTH)}
    assert (WIDTH, HEIGHT, HEIGHT_D4) == (1400, 1600, 1800)     # tall enough that no chart scrolls (owner, D-064)


def test_navigation_buttons_reach_every_page(built):
    *_, root = built
    ids = {w.get("name"): w.find("simple-id").get("uuid") for w in root.iter("window") if w.get("class") == "dashboard"}
    targets = {f'tabdoc:goto-sheet window-id="{ids[page_name(k)]}"' for k in PAGE_KEYS}
    for d in root.iter("dashboard"):
        buttons = list(d.iter("button"))
        assert {b.get("action") for b in buttons} == targets and len(buttons) == 7
        teal = [b.find("button-visual-state/caption").text for b in buttons
                if b.find("button-visual-state/format").get("value") == TEAL]
        key = next(k for k in PAGE_KEYS if page_name(k) == d.get("name"))
        assert teal == [SHORT[key]]


def test_holiday_seasonal_is_purple_and_orange_marks_only_the_selected_value(built):
    *_, root = built
    holiday = [m.get("to") for m in root.iter("map") if any(b.text == '"holiday-seasonal"' for b in m.iter("bucket"))]
    assert holiday and set(holiday) == {PURPLE}
    assert all(m.get("to", "").lower() != ORANGE for m in root.iter("map"))
    orange_uses = {f.get("id") for f in root.iter("format") if (f.get("value") or "").lower() == ORANGE}
    assert orange_uses == {"refline0"}            # the threshold line and the selected-depth line
    assert all(ORANGE not in (c.text or "") for c in root.iter("color"))


def test_parameter_controls_show_the_current_value(built):
    *_, root = built
    params = root.find("datasources/datasource[@name='Parameters']")
    for p in params.findall("column"):
        aliases = {x.get("value"): x.get("alias") for x in p.iter("member")}
        if aliases:
            assert aliases.get(p.get("value")) == p.get("alias"), p.get("name")
    snapshot = params.find("column[@name='[p_snapshot]']")
    assert snapshot.get("alias") == "October 2021"
    assert [x.get("value") for x in snapshot.iter("member")] == ["#2019-10-31#", "#2020-10-31#", "#2021-10-31#"]


def test_top_lists_use_tableaus_top_filter_within_the_selection(built):
    *_, root = built
    tops = {"D2 Purchase cycles": "25", "D4 Seasonality by month of year": "25", "D4 Calendar months": "25",
            "D4 Holiday cohorts": "15"}
    for ws in root.iter("worksheet"):
        name, filters = ws.get("name"), ws.findall("table/view/filter")
        top = [f for f in filters if f.find("groupfilter[@function='end']") is not None]
        if name in tops:
            assert len(top) == 1, name
            end = top[0].find("groupfilter")
            assert (end.get("count"), end.get("end")) == (tops[name], "top"), name
            assert end.find("groupfilter").get("function") == "order", name
            others = [f for f in filters if f is not top[0] and f.get("class") == "categorical"]
            assert others and all(f.get("context") == "true" for f in others), name
        else:
            assert not top, name
    assert "INDEX()" not in "".join(c.get("formula", "") for c in root.iter("calculation"))


def test_no_null_badges_centred_tiles_and_unreached_medians(built):
    *_, root = built
    for ws in root.iter("worksheet"):
        rule = ws.find("table/style/style-rule[@element='table']")
        assert rule is not None and rule.find("format[@attr='show-null-value-warning']").get("value") == "false"
    tile = next(w for w in root.iter("worksheet") if w.get("name") == "D1 KPI: records")
    cell = tile.find("table/panes/pane/style/style-rule[@element='cell']")
    assert {f.get("attr"): f.get("value") for f in cell} == {"text-align": "center", "vertical-align": "center"}
    legends = [z for z in root.iter("zone") if z.get("type-v2") == "color"]
    assert {z.get("leg-item-layout") for z in legends} == {"horz", "grid", "vert"}
    medians = next(w for w in root.iter("worksheet") if w.get("name") == "D2 Kaplan-Meier medians")
    text = medians.find("table/panes/pane/encodings/text").get("column")
    formulas = {c.get("name"): c.find("calculation").get("formula") for c in root.iter("column")
                if c.find("calculation") is not None}
    assert '"Not reached"' in formulas[re.search(r":(calc_[^:]+):", text).group(1).join("[]")]


def test_controls_have_readable_titles_and_no_text_names_a_parameter(built):
    *_, root = built
    params = root.find("datasources/datasource[@name='Parameters']").findall("column")
    assert {p.get("name")[1:-1]: p.get("caption") for p in params} == CONTROL_TITLES
    assert not any(t.startswith("p_") for t in CONTROL_TITLES.values())
    shown = [r.text or "" for r in root.iter("run")]
    assert not [s for s in shown if re.search(r"\bp_[a-z_]+\b", re.sub(r"\[Parameters\]\.\[p_[a-z_]+\]", "", s))]


def test_findings_panel_quotes_the_readme_with_every_number_traced(built):
    cfg, _, _, _, root = built
    assert findings_problems(cfg) == []
    note, items = readme_findings()
    assert len(items) == 5 and "Kaggle copy" in note and "merged gift-card labels" in note
    page = next(d for d in root.iter("dashboard") if d.get("name") == page_name("1"))
    panel = "".join(r.text or "" for z in page.iter("zone") if z.get("type-v2") == "text" for r in z.iter("run"))
    for heading, body in items:
        assert heading in panel and re.sub(r"<!--fig:[a-z0-9_]+-->", "", body) in panel
    assert "<!--" not in panel


def test_threshold_chart_formats_markers_and_line(built):
    *_, root = built
    ws = next(w for w in root.iter("worksheet") if w.get("name") == "D3 Threshold views")
    rows = ws.find("table/rows").text
    assert rows.count(" + ") == 2 and "Multiple Values" not in rows      # one percentage axis per measure
    panes = ws.findall("table/panes/pane")
    assert all(p.find("style/style-rule/format[@attr='mark-markers-mode']").get("value") == "all" for p in panes)
    (line,) = ws.iter("reference-line")
    assert line.get("value-column") == "[Parameters].[p_threshold]"


def test_simulator_reproduces_the_exported_sensitivity_row(built):
    _, _, ctx, *_ = built
    m = ctx.models["6"]
    control = next(r["control_rate"] for r in m.by_sheet["d6_control_rates"].records if round(r["depth"] * 100) == 10)
    row = next(r for r in m.by_sheet["d6_profit_sensitivity"].records
               if r["discount"] == 2 and round(r["depth"] * 100) == 10 and round(r["assumed_effect"] * 100) == 2)
    defaults = {p.name: float(p.value) for p in ctx.params.values()
                if p.name in ("p_effect_pts", "p_margin_pct", "p_redemption_pct", "p_purchase_value", "p_discount",
                              "p_contact_cost")}
    assert simulate(control, defaults) == pytest.approx(row["net_contribution_per_1000_accounts"], abs=0.01)


def test_workbook_holds_no_data_rows(built):
    _, content, ctx, *_ = built
    # Structural numbers can equal a count by chance: zone geometry, the canvas size, generated IDs, parameter lists
    # and formulas (1000 accounts), and year labels. Everything else must not be an export value.
    text = content.decode("utf-8")
    for pattern in (r' (?:x|y|w|h|fixed-size|max\w*|min\w*)="\d+"', r'uuid="\{[^}]*\}"', r'formula="[^"]*"',
                    r'<member [^>]*/>', r'<column [^>]*param-domain-type[^>]*>'):
        text = re.sub(pattern, "", text)
    tokens = set(re.findall(r"(?<![\w.])\d+(?:\.\d+)?(?![\w.])", text))
    numbers = {str(v) for m in ctx.models.values() for t in m.tables for c, kind in t.columns
               if kind in ("integer", "real") for v in t.values[c] if v is not None and abs(v) >= 1000}
    leaked = sorted(n for n in numbers & tokens if not (n.isdigit() and 1900 <= int(n) <= 2100))
    assert not leaked, f"export values found in the workbook: {leaked[:5]}"


def test_build_is_repeatable(built):
    cfg, content, *_ = built
    assert build(cfg)[0] == content


@windows_only
def test_workbook_is_valid_against_the_published_schema(built, tmp_path):
    _, content, *_ = built
    twb = tmp_path / "workbook.twb"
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


def test_tableau_working_files_and_local_checks_stay_out_of_git():
    """Only the packaged workbook is committed (D-065); the .twb, other packages and local/ stay out."""
    patterns = {line.strip() for line in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()}
    assert {"*.twb", "*.twbx", "local/", "!" + ALLOWED_PACKAGE} <= patterns
    for path in ("dashboards/tableau/x.twb", "dashboards/tableau/x.twbx", "local/tableau_load_check.py"):
        assert any(re.search(p, path) for p in FORBIDDEN), path
    assert ALLOWED == {ALLOWED_PACKAGE}
    tracked = subprocess.run(["git", "-C", str(ROOT), "ls-files"], capture_output=True, text=True,
                             check=True).stdout.split()
    assert not [p for p in tracked if (p.endswith((".twb", ".twbx")) and p != ALLOWED_PACKAGE)
                or p.startswith("local/")]


def test_package_holds_the_workbook_and_the_public_files_only(built):
    cfg = built[0]
    data, _, _ = package_bytes(cfg)
    assert package_problems(data, cfg) == []
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names = sorted(z.namelist())
        twb = z.read(names[-1] if names[-1].endswith(".twb") else "amazon_customer_retention_dashboards.twb")
    assert len(names) == 8 and sum(n.startswith("Data/public_exports/") for n in names) == 7
    assert b'filename="Data/public_exports/dashboard_1_executive_overview.xlsx"' in twb
    assert package_bytes(cfg)[0] == data                          # repeatable bytes
    # the check catches a local path, a stray file and a changed upload file
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        members = {n: z.read(n) for n in z.namelist()}
    members["amazon_customer_retention_dashboards.twb"] = members["amazon_customer_retention_dashboards.twb"].replace(
        b'filename="Data/public_exports/', b'filename="C:/Users/someone/', 1)
    members["notes.txt"] = b"x"
    first_xlsx = next(n for n in members if n.endswith(".xlsx"))
    members[first_xlsx] = members[first_xlsx] + b"!"
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        for n, d in members.items():
            z.writestr(n, d)
    problems = " | ".join(package_problems(buffer.getvalue(), cfg))
    assert "C:/" in problems and "notes.txt" in problems and "differs from the committed upload file" in problems


def test_no_tracked_file_reads_tableaus_program_files():
    # The owner moved the check against the schema inside Tableau's program files to local/ (licence terms).
    markers = ("tablang" + "res", "TQRC_" + "FILEFORMAT", "rcc_" + "resources")
    tracked = subprocess.run(["git", "-C", str(ROOT), "ls-files"], capture_output=True, text=True,
                             check=True).stdout.split()
    offenders = [p for p in tracked if p.endswith((".py", ".md", ".yaml", ".yml", ".txt", ".xsd"))
                 and any(x in (ROOT / p).read_text(encoding="utf-8", errors="replace") for x in markers)]
    assert not offenders, offenders
