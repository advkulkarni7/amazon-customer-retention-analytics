"""Tableau Desktop workbook for Dashboard 3, written against Tableau's official workbook schema (D-064).

    python -m src.tableau_workbook

Writes dashboards/tableau/dashboard_3_churn_and_inactivity_diagnostics.twb with:
  - one data source on the Dashboard 3 upload file (data/public_exports/tableau/), its six sheets related on
    `analysis_source` as in the build guide (Section 5);
  - the parameter `p_threshold` (the inactivity thresholds in config.yaml; default: the primary 90-day rule);
  - the chart "Threshold views": precision, recall and prevalence by inactivity threshold, level as colour, an
    orange reference line at `p_threshold`, one snapshot at a time (default: the latest snapshot that is not
    scoring-only).
Then it validates the file against Tableau's 2026.3 schema (dashboards/tableau/schema/) and checks it against the
upload file and the chart's requirements in src/dashboard_specs.py. Exits with status 1 on any problem.

The structure follows the Superstore sample workbook that ships with Tableau 2026.3, with the feature prefixes
(`_.fcp.<Feature>.<true|false>...`) resolved as the schema repository's README describes, and the version manifest
replaced by `<ManifestByVersion />`. The schema checks structure only; opening the workbook in Tableau is the
semantic check.

The workbook stays local: .twb files are git-ignored and the history scan rejects them (D-058, D-064). Run the
stage dashboard_exports first; the workbook takes its sheet and column names from the upload file.
"""

from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import uuid
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import date, datetime, time
from pathlib import Path

import openpyxl
from openpyxl.utils import get_column_letter

from src.config import PROJECT_ROOT, load_config, resolve_path, source_label
from src.dashboard_exports import UPLOAD_SUBDIR, upload_file_name
from src.dashboard_specs import CHARTS, DASHBOARDS, exports

USER_NS = "http://www.tableausoftware.com/xml/user"
ET.register_namespace("user", USER_NS)

VERSION = "26.3"            # the schema README pairs TWB version "26.3" with twb_2026.3.0.xsd
SCHEMA = PROJECT_ROOT / "dashboards" / "tableau" / "schema" / "twb_2026.3.0.xsd"
SCHEMA_SHA256 = "24ab6c057d322dae9fc6572ba4a649b56012e4b9f8a2a0305696c6a98e03a964"
USER_SCHEMA = SCHEMA.with_name("user_namespace_stub.xsd")   # ours: the user namespace is not published
OUT_DIR = PROJECT_ROOT / "dashboards" / "tableau"

DASHBOARD = "3"
CHART = "Threshold views"
SHEET = "d3_inactivity_thresholds"
MEASURES = ("precision", "recall", "prevalence")          # display order
JOIN_FIELD = "analysis_source"                            # constant on every row: holds the tables together only
PARAMETER = "p_threshold"
LEVEL_COLOURS = {"account": "#1f3a5f", "relationship": "#1a8a8a"}   # guide Section 6: navy, teal
ORANGE, NAVY, SLATE = "#e07b39", "#1f3a5f", "#5b6b7f"
RATE_FORMAT = "p0.0%"
# How Tableau 2026.3 records Excel columns (remote type, debug name, default aggregation), from its Superstore sample
REMOTE = {"string": ("130", "WSTR", "Count"), "integer": ("20", "I8", "Sum"), "real": ("5", "R8", "Sum"),
          "date": ("7", "DATE", "Year"), "datetime": ("135", "DBTIMESTAMP", "Year"),
          "boolean": ("11", "BOOL", "Count")}


@dataclass
class Table:
    """One sheet of the upload file as Tableau sees it."""
    sheet: str
    rows: int
    columns: list[tuple[str, str]]                       # (column, Tableau datatype), in sheet order
    values: dict[str, set] = field(default_factory=dict)
    object_id: str = ""
    local: dict[str, str] = field(default_factory=dict)  # column -> field name in the data source

    def field(self, column: str) -> str:
        return self.local[column]

    def datatype(self, column: str) -> str:
        return dict(self.columns)[column]


# --------------------------------------------------------------------------
# Reading the upload file
# --------------------------------------------------------------------------

def tableau_type(values: list) -> str:
    """The datatype Tableau infers for an Excel column, from the Python types openpyxl reads."""
    vals = [v for v in values if v is not None]
    if not vals:
        return "string"
    if all(isinstance(v, bool) for v in vals):
        return "boolean"
    if all(isinstance(v, (datetime, date)) for v in vals):
        return "date" if all(not isinstance(v, datetime) or v.time() == time() for v in vals) else "datetime"
    if all(isinstance(v, int) and not isinstance(v, bool) for v in vals):
        return "integer"
    if all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in vals):
        return "real"
    return "string"


def read_tables(path: Path) -> list[Table]:
    """Sheets, row counts, column types and distinct values (the files are small aggregate tables)."""
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    tables = []
    try:
        for ws in wb.worksheets:
            rows = list(ws.iter_rows(values_only=True))
            header, body = [str(h) for h in rows[0]], rows[1:]
            cols = {h: [r[i] if i < len(r) else None for r in body] for i, h in enumerate(header)}
            tables.append(Table(ws.title, len(body), [(h, tableau_type(cols[h])) for h in header],
                                {h: set(v) for h, v in cols.items()}))
    finally:
        wb.close()
    return tables


# --------------------------------------------------------------------------
# Stable identifiers (a rerun on the same file gives the same workbook)
# --------------------------------------------------------------------------

def _digest(*parts: str) -> str:
    return hashlib.sha256("\x1f".join(parts).encode("utf-8")).hexdigest()


def tableau_name(prefix: str, seed: str) -> str:
    """Names like federated.0hgpf0j1fdpvv316shikk0mmdlec: the prefix, a dot and 28 base-36 characters."""
    n, chars, out = int(_digest(prefix, seed), 16), "0123456789abcdefghijklmnopqrstuvwxyz", ""
    while len(out) < 28:
        n, r = divmod(n, 36)
        out += chars[r]
    return f"{prefix}.{out}"


def object_id(sheet: str, seed: str) -> str:
    return f"{sheet}_{_digest('object', seed, sheet)[:32].upper()}"


def stable_uuid(seed: str) -> str:
    return "{" + str(uuid.uuid5(uuid.NAMESPACE_URL, f"urn:amazon-retention-analytics:twb:{seed}")).upper() + "}"


def assign_fields(tables: list[Table], seed: str) -> None:
    """Field names as Tableau gives them when tables are added in order: a column name already used by an earlier
    table gets the table name added, e.g. `snapshot_date (d3_inactivity_thresholds)`."""
    used: set[str] = set()
    for t in tables:
        t.object_id = object_id(t.sheet, seed)
        for col, _ in t.columns:
            t.local[col] = col if col not in used else f"{col} ({t.sheet})"
            used.add(col)


# --------------------------------------------------------------------------
# XML helpers
# --------------------------------------------------------------------------

def el(parent: ET.Element, tag: str, attrib: dict | None = None, text: str | None = None) -> ET.Element:
    node = ET.SubElement(parent, tag, {k: str(v) for k, v in (attrib or {}).items()})
    if text is not None:
        node.text = text
    return node


def user(name: str) -> str:
    return f"{{{USER_NS}}}{name}"


def quoted(value: str) -> str:
    """A string literal as Tableau writes it in members and buckets: "value"."""
    return f'"{value}"'


def instance(prefix: str, local: str, kind: str) -> str:
    return f"[{prefix}:{local}:{kind}]"


# --------------------------------------------------------------------------
# Workbook parts
# --------------------------------------------------------------------------

def parameter_column(parent: ET.Element, thresholds: list[int], default: int) -> ET.Element:
    col = el(parent, "column", {"caption": PARAMETER, "datatype": "integer", "name": f"[{PARAMETER}]",
                                "param-domain-type": "list", "role": "measure", "type": "quantitative",
                                "value": str(default)})
    el(col, "calculation", {"class": "tableau", "formula": str(default)})
    members = el(col, "members")
    for t in thresholds:
        el(members, "member", {"alias": f"{t} days", "value": str(t)})
    return col


def relation(parent: ET.Element, t: Table, connection: str) -> None:
    last = f"{get_column_letter(len(t.columns))}{t.rows + 1}"
    rel = el(parent, "relation", {"connection": connection, "name": t.sheet, "table": f"[{t.sheet}$]",
                                  "type": "table"})
    cols = el(rel, "columns", {"gridOrigin": f"A1:{last}:no:A1:{last}:0", "header": "yes", "outcome": "6"})
    for i, (name, datatype) in enumerate(t.columns):
        el(cols, "column", {"datatype": datatype, "name": name, "ordinal": str(i)})


def metadata_records(parent: ET.Element, tables: list[Table]) -> None:
    records = el(parent, "metadata-records")
    for t in tables:
        last = f"{get_column_letter(len(t.columns))}{t.rows + 1}"
        rec = el(records, "metadata-record", {"class": "capability"})
        el(rec, "remote-name")
        el(rec, "remote-type", text="0")
        el(rec, "parent-name", text=f"[{t.sheet}]")
        el(rec, "remote-alias")
        el(rec, "aggregation", text="Count")
        el(rec, "contains-null", text="true")
        attrs = el(rec, "attributes")
        el(attrs, "attribute", {"datatype": "integer", "name": "context"}, "0")
        el(attrs, "attribute", {"datatype": "string", "name": "gridOrigin"}, f'"A1:{last}:no:A1:{last}:0"')
        el(attrs, "attribute", {"datatype": "boolean", "name": "header"}, "true")
        el(attrs, "attribute", {"datatype": "integer", "name": "outcome"}, "6")
    ordinal = 0
    for t in tables:
        for name, datatype in t.columns:
            remote_type, debug, aggregation = REMOTE[datatype]
            rec = el(records, "metadata-record", {"class": "column"})
            el(rec, "remote-name", text=name)
            el(rec, "remote-type", text=remote_type)
            el(rec, "local-name", text=f"[{t.field(name)}]")
            el(rec, "parent-name", text=f"[{t.sheet}]")
            el(rec, "remote-alias", text=name)
            el(rec, "ordinal", text=str(ordinal))
            el(rec, "local-type", text=datatype)
            el(rec, "aggregation", text=aggregation)
            if datatype == "real":
                el(rec, "precision", text="15")
            el(rec, "contains-null", text="true")
            if datatype == "string":
                el(rec, "collation", {"flag": "1", "name": "LEN_RUS_S2"})
            attrs = el(rec, "attributes")
            el(attrs, "attribute", {"datatype": "string", "name": "DebugRemoteType"}, f'"{debug}"')
            el(rec, "object-id", text=f"[{t.object_id}]")
            ordinal += 1


def field_columns(t: Table) -> list[dict]:
    """Column definitions the chart relies on: the threshold as a continuous dimension, rates as percentages."""
    out = [{"datatype": t.datatype("level"), "name": f"[{t.field('level')}]", "role": "dimension",
            "type": "nominal"}]
    for m in sorted(MEASURES):
        out.append({"datatype": t.datatype(m), "default-format": RATE_FORMAT, "name": f"[{t.field(m)}]",
                    "role": "measure", "type": "quantitative"})
    out += [{"datatype": t.datatype("row_type"), "name": f"[{t.field('row_type')}]", "role": "dimension",
             "type": "nominal"},
            {"datatype": t.datatype("snapshot_date"), "name": f"[{t.field('snapshot_date')}]",
             "role": "dimension", "type": "ordinal"},
            {"datatype": t.datatype("threshold_days"), "name": f"[{t.field('threshold_days')}]",
             "role": "dimension", "type": "quantitative"}]
    return out


def datasource(parent: ET.Element, tables: list[Table], ds_name: str, caption: str, connection: str,
               file_path: Path, chart_table: Table) -> None:
    ds = el(parent, "datasource", {"caption": caption, "inline": "true", "name": ds_name, "version": VERSION})
    conn = el(ds, "connection", {"class": "federated"})
    named = el(el(conn, "named-connections"), "named-connection", {"caption": file_path.stem, "name": connection})
    el(named, "connection", {"class": "excel-direct", "cleaning": "no", "compat": "no", "dataRefreshTime": "",
                             "filename": file_path.as_posix(), "interpretationMode": "0", "password": "",
                             "server": "", "validate": "no"})
    collection = el(conn, "relation", {"type": "collection"})
    for t in tables:
        relation(collection, t, connection)
    cols = el(conn, "cols")
    mapping = sorted((f"[{t.field(c)}]", f"[{t.sheet}].[{c}]") for t in tables for c, _ in t.columns)
    for key, value in mapping:
        el(cols, "map", {"key": key, "value": value})
    metadata_records(conn, tables)
    el(ds, "aliases", {"enabled": "yes"})
    for t in tables:
        el(ds, "column", {"caption": t.sheet, "datatype": "table",
                          "name": f"[__tableau_internal_object_id__].[{t.object_id}]", "role": "measure",
                          "type": "quantitative"})
    el(ds, "column", {"datatype": "string", "name": "[:Measure Names]", "role": "dimension", "type": "nominal"})
    aliases = el(ds[-1], "aliases")
    for m in MEASURES:
        el(aliases, "alias", {"key": quoted(f"[{ds_name}].{instance('attr', chart_table.field(m), 'qk')}"),
                              "value": m.capitalize()})
    for spec in field_columns(chart_table):
        el(ds, "column", spec)
    el(ds, "layout", {"dim-ordering": "alphabetic", "measure-ordering": "alphabetic", "show-structure": "true"})
    style = el(el(ds, "style"), "style-rule", {"element": "mark"})
    enc = el(style, "encoding", {"attr": "color", "field": instance("none", chart_table.field("level"), "nk"),
                                 "type": "palette"})
    for level, colour in LEVEL_COLOURS.items():
        el(el(enc, "map", {"to": colour}), "bucket", text=quoted(level))
    graph = el(ds, "object-graph")
    objects = el(graph, "objects")
    for t in tables:
        obj = el(objects, "object", {"caption": t.sheet, "id": t.object_id})
        relation(el(obj, "properties", {"context": ""}), t, connection)
    rels = el(graph, "relationships")
    root = tables[0]
    for t in tables[1:]:
        r = el(rels, "relationship")
        expr = el(r, "expression", {"op": "="})
        el(expr, "expression", {"op": f"[{root.field(JOIN_FIELD)}]"})
        el(expr, "expression", {"op": f"[{t.field(JOIN_FIELD)}]"})
        el(r, "first-end-point", {"object-id": root.object_id})
        el(r, "second-end-point", {"object-id": t.object_id})


def title(parent: ET.Element, heading: str, lines: list[str]) -> None:
    text = el(el(el(parent, "layout-options"), "title"), "formatted-text")
    el(text, "run", {"bold": "true", "fontcolor": NAVY, "fontsize": "18"}, heading)
    for i, line in enumerate(lines):
        el(text, "run", text="Æ\n")
        el(text, "run", {"fontcolor": SLATE, "fontsize": "11" if i == 0 else "9"}, line)


def worksheet(parent: ET.Element, ds_name: str, caption: str, t: Table, thresholds: list[int], default: int,
              snapshot: str, heading: str, lines: list[str]) -> str:
    ws = el(parent, "worksheet", {"name": CHART})
    title(ws, heading, lines)
    table = el(ws, "table")
    view = el(table, "view")
    sources = el(view, "datasources")
    el(sources, "datasource", {"caption": caption, "name": ds_name})
    el(sources, "datasource", {"name": "Parameters"})
    parameter_column(el(view, "datasource-dependencies", {"datasource": "Parameters"}), thresholds, default)
    deps = el(view, "datasource-dependencies", {"datasource": ds_name})
    for spec in field_columns(t):
        el(deps, "column", spec)
    q = f"[{ds_name}]."
    level = instance("none", t.field("level"), "nk")
    rates = {m: instance("attr", t.field(m), "qk") for m in MEASURES}
    row_type = instance("none", t.field("row_type"), "nk")
    snap = instance("none", t.field("snapshot_date"), "ok")
    threshold = instance("none", t.field("threshold_days"), "qk")
    for name, column, derivation, kind in (
            [(level, t.field("level"), "None", "nominal")]
            + [(rates[m], t.field(m), "Attribute", "quantitative") for m in sorted(MEASURES)]
            + [(row_type, t.field("row_type"), "None", "nominal"),
               (snap, t.field("snapshot_date"), "None", "ordinal"),
               (threshold, t.field("threshold_days"), "None", "quantitative")]):
        el(deps, "column-instance", {"column": f"[{column}]", "derivation": derivation, "name": name,
                                     "pivot": "key", "type": kind})
    names = el(el(view, "filter", {"class": "categorical", "column": f"{q}[:Measure Names]"}), "groupfilter",
               {"function": "union", user("op"): "manual"})
    for m in MEASURES:
        el(names, "groupfilter", {"function": "member", "level": "[:Measure Names]",
                                  "member": quoted(q + rates[m])})
    order = el(el(view, "manual-sort", {"column": f"{q}[:Measure Names]", "direction": "ASC"}), "dictionary")
    for m in MEASURES:
        el(order, "bucket", text=quoted(q + rates[m]))
    for column, member in ((row_type, quoted("group")), (snap, f"#{snapshot}#")):
        el(el(view, "filter", {"class": "categorical", "column": q + column}), "groupfilter",
           {"function": "member", "level": column, "member": member, user("ui-domain"): "database",
            user("ui-enumeration"): "inclusive", user("ui-marker"): "enumerate"})
    slices = el(view, "slices")
    for column in ("[:Measure Names]", row_type, snap):
        el(slices, "column", text=q + column)
    el(view, "aggregation", {"value": "true"})
    style = el(table, "style")
    axis = el(style, "style-rule", {"element": "axis"})
    el(axis, "format", {"attr": "title", "class": "0", "field": q + threshold, "scope": "cols",
                        "value": "Inactivity threshold (days)"})
    el(axis, "format", {"attr": "title", "class": "0", "field": f"{q}[Multiple Values]", "scope": "rows",
                        "value": "Share"})
    refline = el(style, "style-rule", {"element": "refline"})
    el(refline, "format", {"attr": "stroke-color", "id": "refline0", "value": ORANGE})
    el(refline, "format", {"attr": "color", "id": "refline0", "value": ORANGE})
    el(refline, "format", {"attr": "text-format", "id": "refline0", "value": "n#,##0"})
    pane = el(el(table, "panes"), "pane", {"selection-relaxation-option": "selection-relaxation-allow"})
    el(el(pane, "view"), "breakdown", {"value": "auto"})
    el(pane, "mark", {"class": "Line"})
    el(el(pane, "encodings"), "color", {"column": q + level})
    el(pane, "reference-line", {"axis-column": q + threshold, "enable-instant-analytics": "false",
                                "formula": "average", "id": "refline0", "label": "Selected threshold: <Value> days",
                                "label-type": "custom", "scope": "per-table",
                                "value-column": f"[Parameters].[{PARAMETER}]", "z-order": "1"})
    el(table, "rows", text=f"({q}[:Measure Names] * {q}[Multiple Values])")
    el(table, "cols", text=q + threshold)
    el(ws, "simple-id", {"uuid": stable_uuid(f"worksheet:{CHART}")})
    return q + snap


def window(parent: ET.Element, ds_name: str, t: Table, snap_column: str) -> None:
    win = el(el(parent, "windows", {"source-height": "30"}), "window",
             {"class": "worksheet", "maximized": "true", "name": CHART})
    cards = el(win, "cards")
    left = el(el(cards, "edge", {"name": "left"}), "strip", {"size": "160"})
    for kind in ("pages", "filters", "marks"):
        el(left, "card", {"type": kind})
    top = el(cards, "edge", {"name": "top"})
    for kind, size in (("columns", "2147483647"), ("rows", "2147483647"), ("title", "31")):
        el(el(top, "strip", {"size": size}), "card", {"type": kind})
    right = el(el(cards, "edge", {"name": "right"}), "strip", {"size": "180"})
    el(right, "card", {"param": f"[Parameters].[{PARAMETER}]", "type": "parameter"})
    el(right, "card", {"mode": "radiolist", "param": snap_column, "type": "filter"})
    el(right, "card", {"pane-specification-id": "0",
                       "param": f"[{ds_name}].{instance('none', t.field('level'), 'nk')}", "type": "color"})
    el(win, "simple-id", {"uuid": stable_uuid(f"window:{CHART}")})


# --------------------------------------------------------------------------
# Build, validate, check
# --------------------------------------------------------------------------

def upload_path(cfg: dict) -> Path:
    return resolve_path(cfg, "public_exports_dir") / UPLOAD_SUBDIR / upload_file_name(DASHBOARD)


def output_path() -> Path:
    return OUT_DIR / upload_file_name(DASHBOARD).replace(".xlsx", ".twb")


def default_snapshot(cfg: dict) -> str:
    """The latest primary snapshot that is not scoring-only (October 2021, the Headline 1 snapshot)."""
    scoring = {str(d) for d in cfg["snapshots"]["scoring_only"]}
    return max(str(d) for d in cfg["snapshots"]["primary"] if str(d) not in scoring)


def build(cfg: dict, xlsx: Path | None = None) -> tuple[bytes, list[Table]]:
    """The workbook as UTF-8 bytes, and the tables it reads."""
    xlsx = xlsx or upload_path(cfg)
    tables = read_tables(xlsx)
    seed = xlsx.name
    assign_fields(tables, seed)
    chart_table = next(t for t in tables if t.sheet == SHEET)
    export = next(e for e in exports(cfg) if e.name == SHEET)
    thresholds = [int(x) for x in cfg["snapshots"]["inactivity_thresholds_days"]]
    default = int(cfg["inactivity"]["primary_threshold_days"])
    snapshot = default_snapshot(cfg)
    caption = "D3 " + DASHBOARDS[DASHBOARD].split(" ", 1)[1]
    ds_name, connection = tableau_name("federated", seed), tableau_name("excel-direct", seed)
    (note,) = chart_table.values["provisional_note"]
    (labels,) = chart_table.values["label_version"]

    root = ET.Element("workbook", {"original-version": VERSION, "source-build": "0.0.0 (0000.0.0.0)",
                                   "source-platform": "win", "version": VERSION})
    el(el(root, "document-format-change-manifest"), "ManifestByVersion")
    sources = el(root, "datasources")
    params = el(sources, "datasource", {"hasconnection": "false", "inline": "true", "name": "Parameters",
                                        "version": VERSION})
    el(params, "aliases", {"enabled": "yes"})
    parameter_column(params, thresholds, default)
    datasource(sources, tables, ds_name, caption, connection, xlsx.resolve(), chart_table)
    lines = ["Precision, recall and prevalence of the inactivity flag at each threshold. "
             "A flag means no purchase within the threshold; it is not churn.",
             f"Labels: {labels} for relationship rows. {export.note}",
             note]
    snap_column = worksheet(el(root, "worksheets"), ds_name, caption, chart_table, thresholds, default, snapshot,
                            export.title, lines)
    window(root, ds_name, chart_table, snap_column)
    ET.indent(root, space="  ")
    body = ET.tostring(root, encoding="unicode")
    return ("<?xml version='1.0' encoding='utf-8' ?>\n\n" + body + "\n").encode("utf-8"), tables


_VALIDATOR = r"""
$ErrorActionPreference = 'Stop'
$settings = New-Object System.Xml.XmlReaderSettings
$settings.ValidationType = [System.Xml.ValidationType]::Schema
$settings.ValidationFlags = [System.Xml.Schema.XmlSchemaValidationFlags]::ReportValidationWarnings -bor `
    [System.Xml.Schema.XmlSchemaValidationFlags]::ProcessIdentityConstraints
$issues = New-Object System.Collections.Generic.List[string]
try {
    [void]$settings.Schemas.Add('http://www.tableausoftware.com/xml/user', $env:TWB_USER_SCHEMA)
    [void]$settings.Schemas.Add($null, $env:TWB_SCHEMA)
    $settings.Schemas.Compile()
} catch { $issues.Add(('Error|0|0|schema: {0}' -f $_.Exception.Message)); 'checked'; $issues; exit 0 }
$settings.add_ValidationEventHandler({ param($s, $e)
    $issues.Add(('{0}|{1}|{2}|{3}' -f $e.Severity, $e.Exception.LineNumber, $e.Exception.LinePosition, $e.Message)) })
try {
    $reader = [System.Xml.XmlReader]::Create($env:TWB_FILE, $settings)
    try { while ($reader.Read()) {} } finally { $reader.Close() }
} catch { $issues.Add(('Error|0|0|{0}' -f $_.Exception.Message)) }
'checked'
$issues
"""


def validate(twb: Path, schema: Path = SCHEMA, user_schema: Path = USER_SCHEMA) -> list[str]:
    """Schema problems (errors and warnings) from the .NET XML Schema validator that ships with Windows, with the
    official schema plus our stub for the unpublished user namespace. Raises if the validator cannot run."""
    if os.name != "nt":
        raise RuntimeError("validation uses the .NET XML Schema validator in Windows PowerShell")
    env = {**os.environ, "TWB_FILE": str(twb), "TWB_SCHEMA": str(schema), "TWB_USER_SCHEMA": str(user_schema)}
    result = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", _VALIDATOR],
                            capture_output=True, text=True, env=env, timeout=300)
    lines = [line.strip() for line in result.stdout.splitlines() if line.strip()]
    if result.returncode != 0 or "checked" not in lines:
        raise RuntimeError(f"validator did not run: {result.stderr.strip() or result.stdout.strip()}")
    return [line for line in lines if line != "checked"]


def check(content: bytes, tables: list[Table], cfg: dict) -> list[str]:
    """Checks the schema cannot make: every field the worksheet uses exists in the upload file; the chart's
    required fields are on it; the parameter matches config.yaml; the filter value has rows; labels are shown."""
    problems = []
    root = ET.fromstring(content)
    ds = next(d for d in root.iter("datasource") if d.get("name", "").startswith("federated."))
    mapping = {m.get("key"): m.get("value") for m in ds.findall("connection/cols/map")}
    by_sheet = {t.sheet: t for t in tables}
    for key, value in mapping.items():
        sheet, column = value[1:-1].split("].[")
        if sheet not in by_sheet or column not in dict(by_sheet[sheet].columns):
            problems.append(f"data source field {key} -> {value} is not in the upload file")
    for t in tables:
        if any(f"[{t.field(c)}]" not in mapping for c, _ in t.columns):
            problems.append(f"{t.sheet}: not every column is in the data source")
    ws = root.find("worksheets/worksheet")
    used = {c.get("column") for c in ws.iter("column-instance")}
    for column in used:
        if column not in mapping:
            problems.append(f"worksheet uses {column}, which is not a data source field")
        elif not mapping[column].startswith(f"[{SHEET}]."):
            problems.append(f"worksheet uses {column} from another table: {mapping[column]}")
    chart = next(c for c in CHARTS if c.dashboard == DASHBOARD and c.name == CHART)
    t = by_sheet[chart.export]
    for f in chart.fields:
        if f"[{t.field(f)}]" not in used:
            problems.append(f"chart requirement: field {f} is not on the worksheet")
    params = [c for c in root.iter("column") if c.get("name") == f"[{PARAMETER}]"]
    expected = [str(x) for x in cfg["snapshots"]["inactivity_thresholds_days"]]
    for p in params:
        if [m.get("value") for m in p.iter("member")] != expected:
            problems.append(f"{PARAMETER} members differ from config.yaml {expected}")
        if p.get("value") != str(cfg["inactivity"]["primary_threshold_days"]):
            problems.append(f"{PARAMETER} default is not the primary threshold")
    if {str(v) for v in t.values["threshold_days"]} != set(expected):
        problems.append(f"{SHEET}.threshold_days values differ from {PARAMETER} members")
    snapshot = default_snapshot(cfg)
    if snapshot not in {v.date().isoformat() for v in t.values["snapshot_date"] if isinstance(v, datetime)}:
        problems.append(f"no {SHEET} rows at the default snapshot {snapshot}")
    if not any(r.get("value-column") == f"[Parameters].[{PARAMETER}]" for r in ws.iter("reference-line")):
        problems.append(f"no reference line at {PARAMETER}")
    title_text = "".join(r.text or "" for r in ws.iter("run"))
    for required in (next(iter(t.values["provisional_note"])), next(iter(t.values["label_version"])), "not churn"):
        if required not in title_text:
            problems.append(f"title does not state: {required}")
    if next(iter(t.values["provisional_note"])) != source_label(cfg):
        problems.append("provisional note in the upload file differs from source_label()")
    return problems


def schema_intact(schema: Path = SCHEMA) -> bool:
    return hashlib.sha256(schema.read_bytes()).hexdigest() == SCHEMA_SHA256


def main() -> int:
    cfg = load_config()
    xlsx = upload_path(cfg)
    if not xlsx.is_file():
        print(f"Missing {xlsx.relative_to(PROJECT_ROOT)}: run the pipeline stage dashboard_exports first.")
        return 1
    if not schema_intact():
        print(f"{SCHEMA.relative_to(PROJECT_ROOT)} differs from Tableau's published schema (SHA-256).")
        return 1
    content, tables = build(cfg, xlsx)
    out = output_path()
    out.parent.mkdir(parents=True, exist_ok=True)
    changed = not out.is_file() or out.read_bytes() != content
    if changed:
        out.write_bytes(content)
    issues = validate(out)
    problems = check(content, tables, cfg)
    rel = out.relative_to(PROJECT_ROOT).as_posix()
    print(f"{rel}: {len(content):,} bytes" + ("" if changed else " (unchanged)"))
    print(f"  data source: {xlsx.relative_to(PROJECT_ROOT).as_posix()}, {len(tables)} sheets related on "
          f"{JOIN_FIELD}; parameter {PARAMETER}; worksheet '{CHART}'")
    print(f"  schema {SCHEMA.name}: " + ("valid" if not issues else f"{len(issues)} problem(s)"))
    for issue in issues:
        severity, line, pos, message = issue.split("|", 3)
        print(f"    {severity} line {line}:{pos} {message}")
    print("  checks against the upload file and chart requirements: " + ("pass" if not problems else "FAIL"))
    for p in problems:
        print(f"    {p}")
    return 0 if not issues and not problems else 1


if __name__ == "__main__":
    sys.exit(main())
