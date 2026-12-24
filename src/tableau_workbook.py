"""Tableau Desktop workbook for Dashboard 3 (Churn and Inactivity Diagnostics), D-064.

    python -m src.tableau_workbook

Writes dashboards/tableau/dashboard_3_churn_and_inactivity_diagnostics.twb from the Dashboard 3 upload file
(data/public_exports/tableau/), following the build guide (docs/tableau_build_guide.md, Dashboard 3):
  - one data source on the upload file, its six sheets related on `analysis_source` (guide Section 5); every
    worksheet uses fields from one table only, plus parameters;
  - parameters `p_threshold` (inactivity thresholds and default from config.yaml), `p_snapshot` (the October
    snapshots, default the latest that is not scoring-only) and `p_category_type` ("All" and the four types);
  - worksheets: the Headline 1 band (three numbers), Threshold views (precision, recall and prevalence by
    threshold, a marker at each tested threshold, orange line at `p_threshold`), the value strip at the selected
    threshold, the two overdue-rule bar charts, what returners rebuy, the return curves by category type, and the
    footer with the provisional label;
  - the dashboard, 1400 x 900 px, laid out as the guide's wireframe.
Then it checks the file and exits with status 1 on any problem:
  1. against Tableau's published 2026.3 schema (dashboards/tableau/schema/twb_2026.3.0.xsd);
  2. against the upload file and the chart requirements in src/dashboard_specs.py (fields, parameters, labels).

The format is the one Tableau 2026.3 writes and loads: document version 18.1 with an explicit feature manifest
(Tableau 2026.3 refused version 26.3 with `<ManifestByVersion />`, D-064). The XML follows the sample workbooks that
ship with Tableau, with their feature prefixes resolved as the schema repository's README says. Schema checks are
structural; opening the workbook in Tableau is the final check.

The workbook stays local: .twb files are git-ignored and the history scan rejects them (D-058, D-064). Run the
stage dashboard_exports first; the workbook takes its sheet and column names from the upload file.
"""

from __future__ import annotations

import hashlib
import os
import re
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
from src.dashboard_specs import CHARTS, DASHBOARDS, TYPES, exports

USER_NS = "http://www.tableausoftware.com/xml/user"
ET.register_namespace("user", USER_NS)

VERSION = "18.1"            # the document version Tableau 2026.3 itself writes (its shipped samples)
SOURCE_BUILD = "2026.3.0 (20263.26.1214.1327)"            # the installed Tableau Desktop
# Format changes this workbook uses, listed in its manifest as Tableau lists them; Tableau checks a workbook
# against its schema with exactly these switched on.
FEATURES = ("ObjectModelEncapsulateLegacy",   # tables as objects in an object graph (relationships)
            "ObjectModelTableType",           # the per-table columns of datatype "table"
            "SchemaViewerObjectModel",        # data-pane layout without the old percentage attributes
            "SheetIdentifierTracking",        # <simple-id> on worksheets and dashboards
            "SortTagCleanup",                 # <manual-sort> and <computed-sort> in a view
            "WindowsPersistSimpleIdentifiers")  # <simple-id> on windows
SCHEMA = PROJECT_ROOT / "dashboards" / "tableau" / "schema" / "twb_2026.3.0.xsd"
SCHEMA_SHA256 = "24ab6c057d322dae9fc6572ba4a649b56012e4b9f8a2a0305696c6a98e03a964"
USER_SCHEMA = SCHEMA.with_name("user_namespace_stub.xsd")   # ours: the user namespace is not published
OUT_DIR = PROJECT_ROOT / "dashboards" / "tableau"

DASHBOARD = "3"
DASHBOARD_NAME = "Churn and Inactivity Diagnostics"
QUESTION = "How broadly does a fixed inactivity rule fire, and what does it get right?"
JOIN_FIELD = "analysis_source"                            # constant on every row: holds the tables together only
WIDTH, HEIGHT = 1400, 900                                 # guide Section 6: fixed 1400 x 900 px

# Guide Section 6 colours. Orange is kept for the threshold line (and, per the guide, holiday-seasonal).
NAVY, SLATE, PANEL, TEAL, ORANGE, WHITE = "#1f3a5f", "#5b6b7f", "#e7ecf2", "#1a8a8a", "#e07b39", "#ffffff"
LIGHT_NAVY, GREY = "#9fb1c6", "#9aa5b1"
TYPE_COLOURS = {"holiday-seasonal": ORANGE, "replenishable": TEAL, "infrequent": NAVY, "other": GREY}
RATE_FORMAT, COUNT_FORMAT = "p0.0%", "n#,##0"
IN_SAMPLE, OUT_OF_SAMPLE = "In-sample: thresholds chosen on this snapshot", "Out-of-sample"

# Tables of the upload file used by each part
ELSEWHERE, THRESHOLDS, OVERDUE = "d3_active_elsewhere", "d3_inactivity_thresholds", "d3_overdue_rules"
MATCHED, REBUY, CURVES = "d3_overdue_rules_matched", "d3_same_product_returns", "d4_return_curves"
RATES = ("precision", "recall", "prevalence")              # Threshold views, display order
REBUY_PARTS = (("identical_only", "Only products bought before"), ("mixed", "Both"),
               ("different_only", "Only new products"))
REBUY_COLOURS = (NAVY, TEAL, GREY)

# Worksheets, and the build-guide charts (CHARTS in src/dashboard_specs.py) each one draws
WS_FLAGGED, WS_ELSEWHERE, WS_OVERALL = "Headline: flagged", "Headline: active elsewhere", "Headline: active overall"
WS_LINES, WS_STRIP = "Threshold views", "Threshold values"
WS_OWN, WS_MATCHED, WS_REBUY = "Overdue rules: own volume", "Overdue rules: 90-day volume", "What returners rebuy"
WS_CURVES, WS_FOOTER = "Return curves by type", "Footer"
CHART_SHEETS = {"Headline 1 band": (WS_FLAGGED, WS_ELSEWHERE, WS_OVERALL),
                "Threshold views": (WS_LINES, WS_STRIP),
                "Overdue rules at their own volume": (WS_OWN,),
                "Overdue rules at the 90-day volume": (WS_MATCHED,),
                "What returners rebuy": (WS_REBUY,),
                "Return curves by type": (WS_CURVES,)}

# How Tableau 2026.3 records Excel columns (remote type, debug name, default aggregation), from its Superstore sample
REMOTE = {"string": ("130", "WSTR", "Count"), "integer": ("20", "I8", "Sum"), "real": ("5", "R8", "Sum"),
          "date": ("7", "DATE", "Year"), "datetime": ("135", "DBTIMESTAMP", "Year"),
          "boolean": ("11", "BOOL", "Count")}
DERIVATION = {"None": "none", "Attribute": "attr", "Min": "min", "Sum": "sum", "User": "usr"}
KIND = {"nk": "nominal", "ok": "ordinal", "qk": "quantitative"}
NEWLINE = "Æ\n"           # Tableau's line break between runs of formatted text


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


def iso_dates(values: set) -> set[str]:
    return {v.date().isoformat() if isinstance(v, datetime) else str(v) for v in values if v is not None}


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
    node = ET.SubElement(parent, tag, {k: str(v) for k, v in (attrib or {}).items() if v is not None})
    if text is not None:
        node.text = text
    return node


def user(name: str) -> str:
    return f"{{{USER_NS}}}{name}"


def quoted(value: str) -> str:
    """A string literal as Tableau writes it in members, buckets and formulas: "value"."""
    return f'"{value}"'


def runs(parent: ET.Element, parts: list[tuple[dict, str]]) -> ET.Element:
    """Formatted text: (attributes, text) runs; NEWLINE as text is a line break."""
    text = el(parent, "formatted-text")
    for attrs, value in parts:
        el(text, "run", attrs if value != NEWLINE else {}, value)
    return text


def heading_runs(heading: str, lines: list[str]) -> list[tuple[dict, str]]:
    out = [({"bold": "true", "fontcolor": NAVY, "fontsize": "13"}, heading)]
    for line in lines:
        out += [({}, NEWLINE), ({"fontcolor": SLATE, "fontsize": "9"}, line)]
    return out


# --------------------------------------------------------------------------
# The data source as the worksheets see it
# --------------------------------------------------------------------------

@dataclass
class Calc:
    """A calculated field. Each refers to one table (plus parameters), like the worksheets."""
    name: str
    caption: str
    datatype: str
    formula: str
    role: str = "dimension"
    type: str = "nominal"
    default_format: str | None = None

    def attrs(self) -> dict:
        return {"caption": self.caption, "datatype": self.datatype, "default-format": self.default_format,
                "name": f"[{self.name}]", "role": self.role, "type": self.type}

    def references(self) -> set[str]:
        return {m for m in re.findall(r"(?<!\[Parameters\]\.)\[([^\]]+)\]", self.formula)} - {"Parameters"}


class Model:
    def __init__(self, tables: list[Table], ds_name: str, caption: str):
        self.tables = tables
        self.by_sheet = {t.sheet: t for t in tables}
        self.ds, self.caption = ds_name, caption
        self.owner = {t.field(c): (t.sheet, c) for t in tables for c, _ in t.columns}
        self.calcs: dict[str, Calc] = {}
        self.formats: dict[str, dict] = {}                 # field -> attributes overriding the defaults
        self.palettes: dict[str, dict[str, str]] = {}      # column instance -> {value or measure: colour}
        self.measure_names: dict[str, str] = {}            # qualified measure instance -> label

    def f(self, sheet: str, column: str) -> str:
        return self.by_sheet[sheet].field(column)

    def q(self, instance_name: str) -> str:
        return f"[{self.ds}].{instance_name}"

    def add_calc(self, sheet: str, calc: Calc) -> str:
        unknown = [r for r in calc.references() if self.owner.get(r, (None,))[0] != sheet]
        if unknown:
            raise ValueError(f"{calc.name} refers to fields outside {sheet}: {unknown}")
        self.calcs[calc.name] = calc
        return calc.name

    def fmt(self, sheet: str, column: str, **attrs: str) -> None:
        self.formats.setdefault(self.f(sheet, column), {}).update(attrs)

    def column_attrs(self, name: str) -> dict:
        """The <column> definition of a field or calculated field."""
        if name in self.calcs:
            return self.calcs[name].attrs()
        sheet, column = self.owner[name]
        datatype = self.by_sheet[sheet].datatype(column)
        measure = datatype in ("integer", "real")
        attrs = {"datatype": datatype, "name": f"[{name}]", "role": "measure" if measure else "dimension",
                 "type": "quantitative" if measure else ("ordinal" if datatype in ("date", "datetime") else "nominal")}
        attrs.update(self.formats.get(name, {}))
        order = ("aggregation", "caption", "datatype", "default-format", "name", "role", "type")
        return {k: attrs.get(k) for k in order if attrs.get(k) is not None}

    def table_of(self, name: str) -> str:
        if name in self.calcs:
            return self.owner[next(iter(self.calcs[name].references()))][0]
        return self.owner[name][0]


class Sheet:
    """Collects the fields, parameters and filters a worksheet uses, so its dependencies can be written."""

    def __init__(self, model: Model, name: str, table: str):
        self.m, self.name, self.table = model, name, table
        self.instances: dict[str, tuple[str, str, str]] = {}   # instance name -> (field, derivation, type)
        self.params: list[str] = []
        self.filters: list[tuple[str, str]] = []
        self.measure_filter: list[str] = []
        self.sorts: list[tuple[str, str]] = []

    def use(self, name: str, derivation: str = "None", kind: str = "nk") -> str:
        instance_name = f"[{DERIVATION[derivation]}:{name}:{kind}]"
        self.instances[instance_name] = (name, derivation, KIND[kind])
        if name in self.m.calcs:
            for p in re.findall(r"\[Parameters\]\.\[([^\]]+)\]", self.m.calcs[name].formula):
                self.param(p)
        return self.m.q(instance_name)

    def raw(self, column: str, derivation: str = "None", kind: str = "nk") -> str:
        return self.use(self.m.f(self.table, column), derivation, kind)

    def param(self, name: str) -> str:
        if name not in self.params:
            self.params.append(name)
        return f"[Parameters].[{name}]"

    def keep(self, qualified: str, member: str) -> None:
        """A categorical filter keeping one member."""
        self.filters.append((qualified, member))

    def measures(self, qualified: list[str]) -> None:
        self.measure_filter = qualified

    def sort_by(self, qualified: str, using: str) -> None:
        self.sorts.append((qualified, using))

    def fields(self) -> list[str]:
        """Every data source field this worksheet depends on (calculated fields bring the fields they use)."""
        out: list[str] = []
        for name, _, _ in self.instances.values():
            for f in ([name] + sorted(self.m.calcs[name].references()) if name in self.m.calcs else [name]):
                if f not in out:
                    out.append(f)
        return sorted(out)


@dataclass
class Pane:
    mark: str
    id: str | None = None
    y_axis: str | None = None
    encodings: list[tuple[str, str]] = field(default_factory=list)
    reference_lines: list[dict] = field(default_factory=list)
    markers: bool = False
    labels: bool = False
    label: list[tuple[dict, str]] | None = None
    tooltip: list[tuple[dict, str]] | None = None


@dataclass
class View:
    sheet: Sheet
    title: list[tuple[dict, str]]
    rows: str | None
    cols: str | None
    panes: list[Pane]
    styles: list[tuple[str, list[dict]]] = field(default_factory=list)   # (style-rule element, formats)


# --------------------------------------------------------------------------
# Parameters
# --------------------------------------------------------------------------

@dataclass
class Parameter:
    name: str
    datatype: str
    value: str                      # as written in the workbook: 90, #2021-10-31#, "All"
    members: list[str]
    aliases: dict[str, str] = field(default_factory=dict)

    def write(self, parent: ET.Element) -> None:
        kind = "nominal" if self.datatype == "string" else "quantitative"
        col = el(parent, "column", {"alias": self.aliases.get(self.value), "caption": self.name,
                                    "datatype": self.datatype, "name": f"[{self.name}]", "param-domain-type": "list",
                                    "role": "measure", "type": kind, "value": self.value})
        el(col, "calculation", {"class": "tableau", "formula": self.value})
        members = el(col, "members")
        for m in self.members:
            el(members, "member", {"alias": self.aliases.get(m), "value": m})


def parameters(cfg: dict, tables: dict[str, Table]) -> dict[str, Parameter]:
    thresholds = [str(int(x)) for x in cfg["snapshots"]["inactivity_thresholds_days"]]
    snapshots = analysis_snapshots(cfg)
    types = [t for t in TYPES if t in tables[CURVES].values["series"]]
    return {
        "p_threshold": Parameter("p_threshold", "integer", str(int(cfg["inactivity"]["primary_threshold_days"])),
                                 thresholds, {t: f"{t} days" for t in thresholds}),
        "p_snapshot": Parameter("p_snapshot", "date", f"#{snapshots[-1]}#", [f"#{s}#" for s in snapshots],
                                {f"#{s}#": datetime.fromisoformat(s).strftime("%B %Y") for s in snapshots}),
        "p_category_type": Parameter("p_category_type", "string", quoted("All"),
                                     [quoted(v) for v in ["All", *types]]),
    }


def analysis_snapshots(cfg: dict) -> list[str]:
    """The primary snapshots that are not scoring-only (the October snapshots 2019-2021), oldest first."""
    scoring = {str(d) for d in cfg["snapshots"]["scoring_only"]}
    return sorted(str(d) for d in cfg["snapshots"]["primary"] if str(d) not in scoring)


def default_snapshot(cfg: dict) -> str:
    """The latest analysis snapshot (October 2021, the Headline 1 snapshot)."""
    return analysis_snapshots(cfg)[-1]


# --------------------------------------------------------------------------
# Data source XML
# --------------------------------------------------------------------------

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


def write_column(parent: ET.Element, model: Model, name: str) -> None:
    col = el(parent, "column", model.column_attrs(name))
    if name in model.calcs:
        el(col, "calculation", {"class": "tableau", "formula": model.calcs[name].formula})


def datasource(parent: ET.Element, model: Model, connection: str, file_path: Path) -> None:
    ds = el(parent, "datasource", {"caption": model.caption, "inline": "true", "name": model.ds, "version": VERSION})
    conn = el(ds, "connection", {"class": "federated"})
    named = el(el(conn, "named-connections"), "named-connection", {"caption": file_path.stem, "name": connection})
    el(named, "connection", {"class": "excel-direct", "cleaning": "no", "compat": "no", "dataRefreshTime": "",
                             "filename": file_path.as_posix(), "interpretationMode": "0", "password": "",
                             "server": "", "validate": "no"})
    collection = el(conn, "relation", {"type": "collection"})
    for t in model.tables:
        relation(collection, t, connection)
    cols = el(conn, "cols")
    for key, value in sorted((f"[{t.field(c)}]", f"[{t.sheet}].[{c}]") for t in model.tables for c, _ in t.columns):
        el(cols, "map", {"key": key, "value": value})
    metadata_records(conn, model.tables)
    el(ds, "aliases", {"enabled": "yes"})
    for t in model.tables:
        el(ds, "column", {"caption": t.sheet, "datatype": "table",
                          "name": f"[__tableau_internal_object_id__].[{t.object_id}]", "role": "measure",
                          "type": "quantitative"})
    names = el(ds, "column", {"datatype": "string", "name": "[:Measure Names]", "role": "dimension",
                              "type": "nominal"})
    aliases = el(names, "aliases")
    for key, label in model.measure_names.items():
        el(aliases, "alias", {"key": quoted(key), "value": label})
    for name in sorted(set(model.formats) | set(model.calcs)):
        write_column(ds, model, name)
    el(ds, "layout", {"dim-ordering": "alphabetic", "measure-ordering": "alphabetic", "show-structure": "true"})
    rule = el(el(ds, "style"), "style-rule", {"element": "mark"})
    for instance_name, colours in model.palettes.items():
        enc = el(rule, "encoding", {"attr": "color", "field": instance_name, "type": "palette"})
        for value, colour in colours.items():
            el(el(enc, "map", {"to": colour}), "bucket", text=quoted(value))
    graph = el(ds, "object-graph")
    objects = el(graph, "objects")
    for t in model.tables:
        obj = el(objects, "object", {"caption": t.sheet, "id": t.object_id})
        relation(el(obj, "properties", {"context": ""}), t, connection)
    rels = el(graph, "relationships")
    root = model.tables[0]
    for t in model.tables[1:]:
        r = el(rels, "relationship")
        expr = el(r, "expression", {"op": "="})
        el(expr, "expression", {"op": f"[{root.field(JOIN_FIELD)}]"})
        el(expr, "expression", {"op": f"[{t.field(JOIN_FIELD)}]"})
        el(r, "first-end-point", {"object-id": root.object_id})
        el(r, "second-end-point", {"object-id": t.object_id})


# --------------------------------------------------------------------------
# Worksheet XML
# --------------------------------------------------------------------------

def write_worksheet(parent: ET.Element, view: View, params: dict[str, Parameter]) -> None:
    s, m = view.sheet, view.sheet.m
    ws = el(parent, "worksheet", {"name": s.name})
    runs(el(el(ws, "layout-options"), "title"), view.title)
    table = el(ws, "table")
    v = el(table, "view")
    sources = el(v, "datasources")
    el(sources, "datasource", {"caption": m.caption, "name": m.ds})
    if s.params:
        el(sources, "datasource", {"name": "Parameters"})
        deps = el(v, "datasource-dependencies", {"datasource": "Parameters"})
        for p in s.params:
            params[p].write(deps)
    deps = el(v, "datasource-dependencies", {"datasource": m.ds})
    for name in s.fields():
        write_column(deps, m, name)
    for instance_name, (name, derivation, kind) in sorted(s.instances.items()):
        el(deps, "column-instance", {"column": f"[{name}]", "derivation": derivation, "name": instance_name,
                                     "pivot": "key", "type": kind})
    sliced = []
    if s.measure_filter:
        names = el(el(v, "filter", {"class": "categorical", "column": f"[{m.ds}].[:Measure Names]"}), "groupfilter",
                   {"function": "union", user("op"): "manual"})
        for q in s.measure_filter:
            el(names, "groupfilter", {"function": "member", "level": "[:Measure Names]", "member": quoted(q)})
        order = el(el(v, "manual-sort", {"column": f"[{m.ds}].[:Measure Names]", "direction": "ASC"}),
                   "dictionary")
        for q in s.measure_filter:
            el(order, "bucket", text=quoted(q))
        sliced.append(f"[{m.ds}].[:Measure Names]")
    for column, using in s.sorts:
        el(v, "computed-sort", {"column": column, "direction": "ASC", "using": using})
    for column, member in s.filters:
        level = column[len(m.ds) + 3:]
        el(el(v, "filter", {"class": "categorical", "column": column}), "groupfilter",
           {"function": "member", "level": level, "member": member, user("ui-domain"): "database",
            user("ui-enumeration"): "inclusive", user("ui-marker"): "enumerate"})
        sliced.append(column)
    if sliced:
        slices = el(v, "slices")
        for column in sliced:
            el(slices, "column", text=column)
    el(v, "aggregation", {"value": "true"})
    style = el(table, "style")
    if view.styles:
        for element, formats in view.styles:
            rule = el(style, "style-rule", {"element": element})
            for attrs in formats:
                el(rule, "format", attrs)
    panes = el(table, "panes")
    for p in view.panes:
        pane = el(panes, "pane", {"id": p.id, "selection-relaxation-option": "selection-relaxation-allow",
                                  "y-axis-name": p.y_axis})
        el(el(pane, "view"), "breakdown", {"value": "auto"})
        el(pane, "mark", {"class": p.mark})
        if p.encodings:
            enc = el(pane, "encodings")
            for kind, column in p.encodings:
                el(enc, kind, {"column": column})
        for line in p.reference_lines:
            el(pane, "reference-line", line)
        if p.tooltip:
            runs(el(pane, "customized-tooltip"), p.tooltip)
        if p.label:
            runs(el(pane, "customized-label"), p.label)
        if p.markers or p.labels:
            rule = el(el(pane, "style"), "style-rule", {"element": "mark"})
            if p.labels:
                el(rule, "format", {"attr": "mark-labels-show", "value": "true"})
            if p.markers:
                el(rule, "format", {"attr": "mark-markers-mode", "value": "all"})
    el(table, "rows", text=view.rows)
    el(table, "cols", text=view.cols)
    el(ws, "simple-id", {"uuid": stable_uuid(f"worksheet:{s.name}")})


def axis_title(field_name: str, scope: str, text: str) -> dict:
    return {"attr": "title", "class": "0", "field": field_name, "scope": scope, "value": text}


# --------------------------------------------------------------------------
# The worksheets of Dashboard 3
# --------------------------------------------------------------------------

def common_filters(s: Sheet, snapshot_calc: str) -> None:
    """Every worksheet: group rows only, and the snapshot chosen in p_snapshot."""
    s.keep(s.raw("row_type"), quoted("group"))
    s.keep(s.use(snapshot_calc), "true")


def label_line(t: Table, extra: str = "") -> str:
    (labels,) = t.values["label_version"]
    text = f"Labels: {labels}{extra}"
    return text if text.endswith(".") else text + "."


def define_calcs(m: Model) -> dict[str, str]:
    """Calculated fields, one table each, and the formats and palettes the charts use."""
    c: dict[str, str] = {}
    for sheet in (ELSEWHERE, THRESHOLDS, OVERDUE, MATCHED, REBUY):
        c[f"snapshot:{sheet}"] = m.add_calc(sheet, Calc(
            f"calc_snapshot_selected_{sheet}", f"Snapshot selected ({sheet})", "boolean",
            f"[{m.f(sheet, 'snapshot_date')}] = [Parameters].[p_snapshot]"))
    snap = m.f(CURVES, "snapshot")
    c[f"snapshot:{CURVES}"] = m.add_calc(CURVES, Calc(
        f"calc_snapshot_selected_{CURVES}", f"Snapshot selected ({CURVES})", "boolean",
        f'[{snap}] <> "pooled" AND DATE([{snap}]) = [Parameters].[p_snapshot]'))
    c["threshold"] = m.add_calc(THRESHOLDS, Calc(
        "calc_threshold_selected", "Threshold selected", "boolean",
        f"[{m.f(THRESHOLDS, 'threshold_days')}] = [Parameters].[p_threshold]"))
    c["type"] = m.add_calc(CURVES, Calc(
        "calc_type_selected", "Category type selected", "boolean",
        f'[Parameters].[p_category_type] = "All" OR [{m.f(CURVES, "series")}] = [Parameters].[p_category_type]'))
    c["level"] = m.add_calc(THRESHOLDS, Calc("calc_level", "Level", "string", f"[{m.f(THRESHOLDS, 'level')}]"))
    c["category_type"] = m.add_calc(CURVES, Calc("calc_category_type", "Category type", "string",
                                                 f"[{m.f(CURVES, 'series')}]"))
    for key, sheet in (("in_sample_own", OVERDUE), ("in_sample_matched", MATCHED)):
        c[key] = m.add_calc(sheet, Calc(
            f"calc_in_sample_{sheet}", f"In-sample ({sheet})", "string",
            f'IF [{m.f(sheet, "is_in_sample")}] THEN "{IN_SAMPLE}" ELSE "{OUT_OF_SAMPLE}" END'))
    total = m.f(REBUY, "returners_complete_ids")
    for column, caption in REBUY_PARTS:
        c[f"share:{column}"] = m.add_calc(REBUY, Calc(
            f"calc_share_{column}", caption, "real",
            f"IF [{total}] > 0 THEN [{m.f(REBUY, column)}] / [{total}] END", "measure", "quantitative",
            RATE_FORMAT))
    for sheet, column in ([(THRESHOLDS, r) for r in RATES]
                          + [(OVERDUE, "precision"), (MATCHED, "precision_at_90_day_volume"), (CURVES, "return_rate")]
                          + [(ELSEWHERE, x) for x in ("flagged_account_share", "active_elsewhere_share_of_flagged",
                                                       "active_overall_share")]):
        m.fmt(sheet, column, **{"default-format": RATE_FORMAT})
    for column in ("eligible_accounts", "accounts_with_inactive_category", "accounts_inactive_category_active_elsewhere",
                   "accounts_active_recently", "eligible_relationships", "inactive_relationships"):
        m.fmt(ELSEWHERE, column, **{"default-format": COUNT_FORMAT})
    m.fmt(REBUY, "returners_complete_ids", **{"default-format": COUNT_FORMAT})
    for sheet, column in ((THRESHOLDS, "threshold_days"), (CURVES, "recency_bucket_start")):
        m.fmt(sheet, column, role="dimension", type="quantitative")
    m.palettes[f"[none:{c['level']}:nk]"] = {"account": NAVY, "relationship": TEAL}
    for key in ("in_sample_own", "in_sample_matched"):
        m.palettes[f"[none:{c[key]}:nk]"] = {OUT_OF_SAMPLE: NAVY, IN_SAMPLE: LIGHT_NAVY}
    m.palettes[f"[none:{c['category_type']}:nk]"] = {t: TYPE_COLOURS[t] for t in TYPES}
    return c


def headline_views(m: Model, c: dict[str, str]) -> list[View]:
    t = m.by_sheet[ELSEWHERE]
    specs = ((WS_FLAGGED, "flagged_account_share", "of eligible accounts have a category with no purchase in 90 days",
              "accounts_with_inactive_category", "eligible_accounts", "accounts flagged"),
             (WS_ELSEWHERE, "active_elsewhere_share_of_flagged",
              "of flagged accounts still bought something in the last 90 days",
              "accounts_inactive_category_active_elsewhere", "accounts_with_inactive_category", "flagged accounts"),
             (WS_OVERALL, "active_overall_share", "of all eligible accounts bought something in the last 90 days",
              "accounts_active_recently", "eligible_accounts", "eligible accounts"))
    views = []
    for name, share, text, part, whole, unit in specs:
        s = Sheet(m, name, ELSEWHERE)
        common_filters(s, c[f"snapshot:{ELSEWHERE}"])
        q_share, q_part, q_whole = (s.raw(x, "Attribute", "qk") for x in (share, part, whole))
        q_rel, q_inactive = (s.raw(x, "Attribute", "qk") for x in ("eligible_relationships", "inactive_relationships"))
        label = [({"bold": "true", "fontcolor": NAVY, "fontsize": "26"}, f"<{q_share}>"), ({}, NEWLINE),
                 ({"fontcolor": SLATE, "fontsize": "10"}, text), ({}, NEWLINE),
                 ({"fontcolor": SLATE, "fontsize": "9"}, f"<{q_part}> of <{q_whole}> {unit}")]
        tooltip = [({"fontcolor": SLATE}, "Account level. Context, relationship level (account × category): "),
                   ({"bold": "true"}, f"<{q_inactive}>"), ({}, " of "), ({"bold": "true"}, f"<{q_rel}>"),
                   ({}, " eligible relationships inactive for 90+ days.")]
        views.append(View(s, heading_runs(name, [label_line(t)]),
                          None, None,
                          [Pane("Text", encodings=[("text", q_share), ("text", q_part), ("text", q_whole),
                                                   ("lod", q_rel), ("lod", q_inactive)],
                                label=label, tooltip=tooltip)]))
    return views


def threshold_views(m: Model, c: dict[str, str], export_title: str, note: str) -> list[View]:
    t = m.by_sheet[THRESHOLDS]
    s = Sheet(m, WS_LINES, THRESHOLDS)
    common_filters(s, c[f"snapshot:{THRESHOLDS}"])
    rates = [s.raw(r, "Attribute", "qk") for r in RATES]
    threshold = s.raw("threshold_days", "None", "qk")
    level = s.use(c["level"])
    p = s.param("p_threshold")
    line = {"axis-column": threshold, "enable-instant-analytics": "false", "formula": "average", "id": "refline0",
            "label": "Selected: <Value> days", "label-type": "custom", "scope": "per-table", "value-column": p,
            "z-order": "1"}
    panes = [Pane("Line", encodings=[("color", level)], reference_lines=[line], markers=True)]
    panes += [Pane("Line", id=str(i + 1), y_axis=q, encodings=[("color", level)], markers=True)
              for i, q in enumerate(rates)]
    styles = [("axis", [axis_title(threshold, "cols", "Inactivity threshold (days); a marker at each tested threshold")]
               + [axis_title(q, "rows", r.capitalize()) for q, r in zip(rates, RATES)]),
              ("refline", [{"attr": "stroke-color", "id": "refline0", "value": ORANGE},
                           {"attr": "color", "id": "refline0", "value": ORANGE},
                           {"attr": "text-format", "id": "refline0", "value": "n#,##0"}])]
    title = heading_runs(export_title, [
        "Precision: share of flagged that did not return. Recall: share of non-returners flagged. Prevalence: "
        "non-returners ÷ eligible. An inactivity flag is not churn.",
        label_line(t, f" for relationship rows. {note}")])
    lines = View(s, title, f"({' + '.join(rates)})", threshold, panes, styles)

    s = Sheet(m, WS_STRIP, THRESHOLDS)
    common_filters(s, c[f"snapshot:{THRESHOLDS}"])
    s.keep(s.use(c["threshold"]), "true")
    rates = [s.raw(r, "Attribute", "qk") for r in RATES]
    s.measures(rates)
    for q, r in zip(rates, RATES):
        m.measure_names[q] = r.capitalize()
    p = s.param("p_threshold")
    title = [({"bold": "true", "fontcolor": NAVY, "fontsize": "13"}, "Values at the selected threshold: "),
             ({"bold": "true", "fontcolor": ORANGE, "fontsize": "13"}, f"<{p}>"), ({}, NEWLINE),
             ({"fontcolor": SLATE, "fontsize": "9"}, "Account vs relationship (account × category). "
              + label_line(t, " for relationship rows"))]
    strip = View(s, title, s.use(c["level"]), f"[{m.ds}].[:Measure Names]",
                 [Pane("Text", encodings=[("text", f"[{m.ds}].[Multiple Values]")])])
    return [lines, strip]


def overdue_views(m: Model, c: dict[str, str]) -> list[View]:
    views = []
    for name, sheet, measure, sort_column, heading, text, key, axis in (
            (WS_OWN, OVERDUE, "precision", "rule_sort", "Overdue rules at their own volume",
             "Precision (share of flagged relationships that did not return) with each rule flagging as many as it "
             "chooses. Rule 2 has one bar per fixed threshold.", "in_sample_own", "Precision"),
            (WS_MATCHED, MATCHED, "precision_at_90_day_volume", "rule_order", "Ranking rules at the 90-day volume",
             "Expected precision when every rule flags as many relationships as the 90-day rule (ties shared).",
             "in_sample_matched", "Expected precision")):
        t = m.by_sheet[sheet]
        s = Sheet(m, name, sheet)
        common_filters(s, c[f"snapshot:{sheet}"])
        rule = s.raw("rule")
        value = s.raw(measure, "Attribute", "qk")
        s.sort_by(rule, s.raw(sort_column, "Min", "qk"))
        colour = s.use(c[key])
        number = s.raw("rule_order", "Attribute", "qk")
        title = heading_runs(heading, [text + " Lighter bars: in-sample (thresholds chosen on this snapshot).",
                                       label_line(t)])
        styles = [("axis", [axis_title(value, "cols", axis)])]
        views.append(View(s, title, rule, value,
                          [Pane("Bar", encodings=[("color", colour), ("text", value), ("lod", number)], labels=True)],
                          styles))
    return views


def rebuy_view(m: Model, c: dict[str, str]) -> View:
    t = m.by_sheet[REBUY]
    s = Sheet(m, WS_REBUY, REBUY)
    common_filters(s, c[f"snapshot:{REBUY}"])
    shares = [s.use(c[f"share:{column}"], "Attribute", "qk") for column, _ in REBUY_PARTS]
    s.measures(shares)
    for q, (_, caption), colour in zip(shares, REBUY_PARTS, REBUY_COLOURS):
        m.measure_names[q] = caption
        m.palettes.setdefault("[:Measure Names]", {})[q] = colour
    total = s.raw("returners_complete_ids", "Attribute", "qk")
    names, values = f"[{m.ds}].[:Measure Names]", f"[{m.ds}].[Multiple Values]"
    title = heading_runs("What returning shoppers rebuy", [
        "Returning relationships with complete product IDs: products bought before only, both, or new products only.",
        label_line(t)])
    tooltip = [({}, f"<{names}>: "), ({"bold": "true"}, f"<{values}>"), ({}, NEWLINE),
               ({"fontcolor": SLATE}, f"of <{total}> returning relationships with complete product IDs")]
    styles = [("axis", [{"attr": "display", "class": "0", "field": values, "scope": "cols", "value": "false"}])]
    return View(s, title, None, values,
                [Pane("Bar", encodings=[("color", names), ("text", names), ("text", values), ("lod", total)],
                      labels=True, tooltip=tooltip)], styles)


def curves_view(m: Model, c: dict[str, str]) -> View:
    t = m.by_sheet[CURVES]
    s = Sheet(m, WS_CURVES, CURVES)
    common_filters(s, c[f"snapshot:{CURVES}"])
    s.keep(s.raw("series_kind"), quoted("category type"))
    s.keep(s.use(c["type"]), "true")
    s.param("p_category_type")
    s.param("p_snapshot")
    band = s.raw("recency_bucket_start", "None", "qk")
    rate = s.raw("return_rate", "Attribute", "qk")
    title = heading_runs("Return probability by days since the last purchase", [
        "Share of relationships returning within 12 months, by category type, in 30-day bands of days since the last "
        "purchase in the category. Withheld bands (fewer than 30 accounts) are gaps.", label_line(t)])
    styles = [("axis", [axis_title(band, "cols", "Days since the last purchase in the category (30-day bands)"),
                        axis_title(rate, "rows", "Return rate")])]
    return View(s, title, rate, band, [Pane("Line", encodings=[("color", s.use(c["category_type"]))], markers=True)],
                styles)


def footer_view(m: Model) -> View:
    s = Sheet(m, WS_FOOTER, ELSEWHERE)
    note = s.raw("provisional_note", "Attribute", "nk")
    return View(s, heading_runs("Footer", []), None, None,
                [Pane("Text", encodings=[("text", note)],
                      label=[({"fontcolor": SLATE, "fontsize": "9", "italic": "true"}, f"<{note}>")])])


# --------------------------------------------------------------------------
# Dashboard XML
# --------------------------------------------------------------------------

@dataclass
class Box:
    """A dashboard zone: a container (vert/horz) or an item; size is in px along the parent's direction."""
    kind: str                        # vert, horz, sheet, text, param, legend
    size: int
    children: list[Box] = field(default_factory=list)
    attrs: dict = field(default_factory=dict)
    text: list[tuple[dict, str]] | None = None
    style: dict = field(default_factory=dict)


def place(parent: ET.Element, box: Box, x: int, y: int, w: int, h: int, ids: list[int], axis: str | None) -> None:
    def ux(px: int) -> int:
        return round(px * 100000 / WIDTH)

    def uy(px: int) -> int:
        return round(px * 100000 / HEIGHT)

    ids[0] += 1
    attrs = {"fixed-size": str(box.size) if axis else None, "h": str(uy(y + h) - uy(y)), "id": str(ids[0]),
             "is-fixed": "true" if axis else None}
    if box.kind in ("vert", "horz"):
        attrs.update({"param": box.kind, "type-v2": "layout-flow"})
    elif box.kind == "text":
        attrs["type-v2"] = "text"
    elif box.kind == "param":
        attrs.update({"mode": "compact", "type-v2": "paramctrl"})
    elif box.kind == "legend":
        attrs.update({"pane-specification-id": "0", "type-v2": "color"})
    attrs.update(box.attrs)
    attrs.update({"w": str(ux(x + w) - ux(x)), "x": str(ux(x)), "y": str(uy(y))})
    zone = el(parent, "zone", dict(sorted(attrs.items())))
    if box.text:
        runs(zone, box.text)
    offset = 0
    for child in box.children:
        if box.kind == "vert":
            place(zone, child, x, y + offset, w, child.size, ids, "vert")
        else:
            place(zone, child, x + offset, y, child.size, h, ids, "horz")
        offset += child.size
    if box.children and offset != (h if box.kind == "vert" else w):
        raise ValueError(f"zone sizes add up to {offset}, not {h if box.kind == 'vert' else w}")
    if box.style:
        style = el(zone, "zone-style")
        for key, value in box.style.items():
            el(style, "format", {"attr": key, "value": value})


def layout(m: Model, c: dict[str, str]) -> Box:
    """The guide's wireframe for Dashboard 3 on a 1400 x 900 canvas."""
    pad = {"padding": "4"}

    def sheet(name: str, size: int, title: bool = True) -> Box:
        return Box("sheet", size, attrs={"name": name, "show-title": None if title else "false"}, style=pad)

    def param(name: str, size: int) -> Box:
        return Box("param", size, attrs={"param": f"[Parameters].[{name}]"}, style=pad)

    def legend(sheet_name: str, instance_name: str, size: int) -> Box:
        return Box("legend", size, attrs={"name": sheet_name, "param": m.q(instance_name)}, style=pad)

    title = Box("text", 56, text=[({"bold": "true", "fontcolor": WHITE, "fontsize": "18"}, DASHBOARD_NAME),
                                  ({"fontcolor": PANEL, "fontsize": "11"}, f"   {QUESTION}")],
                style={"background-color": NAVY, "padding": "12"})
    headline_text = Box("text", 290, text=[
        ({"bold": "true", "fontcolor": NAVY, "fontsize": "12"}, "Headline 1 (account level)"), ({}, NEWLINE),
        ({"fontcolor": SLATE, "fontsize": "10"}, "The 90-day category rule flags almost every account, and most "
         "flagged accounts are still buying in other categories, about as often as accounts overall.")],
        style={"background-color": PANEL, "padding": "10"})
    kpi_style = {"background-color": PANEL, "padding": "6"}
    headline = Box("horz", 130, [headline_text] + [Box("sheet", 370, attrs={"name": n, "show-title": "false"},
                                                       style=kpi_style)
                                                   for n in (WS_FLAGGED, WS_ELSEWHERE, WS_OVERALL)])
    left = Box("vert", 420, [param("p_snapshot", 52), param("p_threshold", 52), sheet(WS_STRIP, 130),
                             legend(WS_LINES, f"[none:{c['level']}:nk]", 36)])
    thresholds = Box("horz", 270, [left, sheet(WS_LINES, 980)])
    rules = Box("horz", 220, [sheet(WS_OWN, 470), sheet(WS_MATCHED, 470), sheet(WS_REBUY, 460)])
    curves = Box("horz", 170, [sheet(WS_CURVES, 1120),
                               Box("vert", 280, [param("p_category_type", 52),
                                                 legend(WS_CURVES, f"[none:{c['category_type']}:nk]", 118)])])
    footer = Box("horz", 54, [sheet(WS_FOOTER, 700, title=False),
                              Box("text", 700, text=[({"fontcolor": SLATE, "fontsize": "8"},
                                  "Aggregates only. Groups under 30 accounts are withheld. Merged gift-card labels "
                                  "unless stated. Sample: volunteers who shared their Amazon histories and held "
                                  "active accounts (selection bias).")], style=pad)])
    return Box("vert", HEIGHT, [title, headline, thresholds, rules, curves, footer])


def write_dashboard(parent: ET.Element, m: Model, c: dict[str, str], params: dict[str, Parameter]) -> list[str]:
    d = el(parent, "dashboard", {"name": DASHBOARD_NAME})
    runs(el(el(d, "layout-options"), "title"), [({}, DASHBOARD_NAME)])
    el(d, "size", {"maxheight": str(HEIGHT), "maxwidth": str(WIDTH), "minheight": str(HEIGHT),
                   "minwidth": str(WIDTH)})
    el(el(d, "datasources"), "datasource", {"name": "Parameters"})
    deps = el(d, "datasource-dependencies", {"datasource": "Parameters"})
    for p in ("p_snapshot", "p_threshold", "p_category_type"):
        params[p].write(deps)
    root = layout(m, c)
    zones = el(d, "zones")
    basic = el(zones, "zone", {"h": "100000", "id": "1", "type-v2": "layout-basic", "w": "100000", "x": "0",
                               "y": "0"})
    place(basic, root, 0, 0, WIDTH, HEIGHT, [1], None)
    el(d, "simple-id", {"uuid": stable_uuid(f"dashboard:{DASHBOARD_NAME}")})
    return [z.get("name") for z in d.iter("zone") if z.get("name") and z.get("type-v2") is None]


def write_windows(parent: ET.Element, views: list[View], sheets_on_dashboard: list[str]) -> None:
    windows = el(parent, "windows", {"source-height": "30"})
    win = el(windows, "window", {"class": "dashboard", "maximized": "true", "name": DASHBOARD_NAME})
    points = el(win, "viewpoints")
    for name in sorted(set(sheets_on_dashboard)):
        el(points, "viewpoint", {"name": name})
    el(win, "active", {"id": "-1"})
    el(win, "simple-id", {"uuid": stable_uuid(f"window:{DASHBOARD_NAME}")})
    for view in views:
        s = view.sheet
        win = el(windows, "window", {"class": "worksheet", "name": s.name})
        cards = el(win, "cards")
        left = el(el(cards, "edge", {"name": "left"}), "strip", {"size": "160"})
        for kind in ("pages", "filters", "marks"):
            el(left, "card", {"type": kind})
        top = el(cards, "edge", {"name": "top"})
        for kind, size in (("columns", "2147483647"), ("rows", "2147483647"), ("title", "31")):
            el(el(top, "strip", {"size": size}), "card", {"type": kind})
        colours = [col for p in view.panes[:1] for kind, col in p.encodings if kind == "color"]
        if s.params or colours:
            right = el(el(cards, "edge", {"name": "right"}), "strip", {"size": "180"})
            for p in s.params:
                el(right, "card", {"mode": "compact", "param": f"[Parameters].[{p}]", "type": "parameter"})
            for col in colours:
                el(right, "card", {"pane-specification-id": "0", "param": col, "type": "color"})
        el(win, "simple-id", {"uuid": stable_uuid(f"window:{s.name}")})


# --------------------------------------------------------------------------
# Build, validate, check
# --------------------------------------------------------------------------

def upload_path(cfg: dict) -> Path:
    return resolve_path(cfg, "public_exports_dir") / UPLOAD_SUBDIR / upload_file_name(DASHBOARD)


def output_path() -> Path:
    return OUT_DIR / upload_file_name(DASHBOARD).replace(".xlsx", ".twb")


def build(cfg: dict, xlsx: Path | None = None) -> tuple[bytes, list[Table]]:
    """The workbook as UTF-8 bytes, and the tables it reads."""
    xlsx = xlsx or upload_path(cfg)
    tables = read_tables(xlsx)
    seed = xlsx.name
    assign_fields(tables, seed)
    params = parameters(cfg, {t.sheet: t for t in tables})
    model = Model(tables, tableau_name("federated", seed), "D3 " + DASHBOARDS[DASHBOARD].split(" ", 1)[1])
    calcs = define_calcs(model)
    export = next(e for e in exports(cfg) if e.name == THRESHOLDS)
    views = (headline_views(model, calcs) + threshold_views(model, calcs, export.title, export.note)
             + overdue_views(model, calcs) + [rebuy_view(model, calcs), curves_view(model, calcs),
                                              footer_view(model)])
    for view in views:
        if any(model.table_of(name) != view.sheet.table for name, _, _ in view.sheet.instances.values()):
            raise ValueError(f"{view.sheet.name} uses fields from more than one table")

    root = ET.Element("workbook", {"source-build": SOURCE_BUILD, "source-platform": "win", "version": VERSION})
    manifest = el(root, "document-format-change-manifest")
    for feature in FEATURES:
        el(manifest, feature)
    sources = el(root, "datasources")
    pds = el(sources, "datasource", {"hasconnection": "false", "inline": "true", "name": "Parameters",
                                     "version": VERSION})
    el(pds, "aliases", {"enabled": "yes"})
    for p in params.values():
        p.write(pds)
    datasource(sources, model, tableau_name("excel-direct", seed), xlsx.resolve())
    worksheets = el(root, "worksheets")
    for view in views:
        write_worksheet(worksheets, view, params)
    on_dashboard = write_dashboard(el(root, "dashboards"), model, calcs, params)
    write_windows(root, views, on_dashboard)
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
    published schema plus our stub for the unpublished user namespace. Raises if the validator cannot run."""
    if os.name != "nt":
        raise RuntimeError("validation uses the .NET XML Schema validator in Windows PowerShell")
    env = {**os.environ, "TWB_FILE": str(twb), "TWB_SCHEMA": str(schema), "TWB_USER_SCHEMA": str(user_schema)}
    result = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", _VALIDATOR],
                            capture_output=True, text=True, env=env, timeout=300)
    lines = [line.strip() for line in result.stdout.splitlines() if line.strip()]
    if result.returncode != 0 or "checked" not in lines:
        raise RuntimeError(f"validator did not run: {result.stderr.strip() or result.stdout.strip()}")
    return [line for line in lines if line != "checked"]


def _referenced(ws: ET.Element) -> set[str]:
    """Data source fields a worksheet uses: column instances, and the fields inside its calculated fields."""
    out = {c.get("column")[1:-1] for c in ws.iter("column-instance")}
    for col in ws.iter("column"):
        calc = col.find("calculation")
        if calc is not None and col.get("param-domain-type") is None:
            out |= set(re.findall(r"(?<!\[Parameters\]\.)\[([^\]]+)\]", calc.get("formula"))) - {"Parameters"}
    return out


def check(content: bytes, tables: list[Table], cfg: dict) -> list[str]:
    """Checks the schema cannot make: fields exist in the upload file; each worksheet uses one table; the build
    guide's chart requirements are met; parameters match config.yaml and the data; labels are shown."""
    problems = []
    root = ET.fromstring(content)
    ds = next(d for d in root.iter("datasource") if d.get("name", "").startswith("federated."))
    mapping = {m.get("key")[1:-1]: m.get("value") for m in ds.findall("connection/cols/map")}
    calcs = {c.get("name")[1:-1] for c in ds.findall("column") if c.find("calculation") is not None}
    by_sheet = {t.sheet: t for t in tables}
    for key, value in mapping.items():
        sheet, column = value[1:-1].split("].[")
        if sheet not in by_sheet or column not in dict(by_sheet[sheet].columns):
            problems.append(f"data source field {key} -> {value} is not in the upload file")
    for t in tables:
        if any(t.field(c) not in mapping for c, _ in t.columns):
            problems.append(f"{t.sheet}: not every column is in the data source")
    sheets = {ws.get("name"): ws for ws in root.iter("worksheet")}
    used_by_sheet = {}
    for name, ws in sheets.items():
        used = _referenced(ws) - calcs - {"Multiple Values", ":Measure Names"}
        missing = sorted(u for u in used if u not in mapping)
        if missing:
            problems.append(f"{name} uses fields that are not in the data source: {missing}")
        owners = {mapping[u][1:].split("]")[0] for u in used if u in mapping}
        if len(owners) > 1:
            problems.append(f"{name} uses fields from more than one table: {sorted(owners)}")
        used_by_sheet[name] = {tuple(mapping[u][1:-1].split("].[")) for u in used if u in mapping}
    for chart in (ch for ch in CHARTS if ch.dashboard == DASHBOARD):
        drawn = set().union(*(used_by_sheet.get(n, set()) for n in CHART_SHEETS.get(chart.name, ())))
        for f in chart.fields:
            if (chart.export, f) not in drawn:
                problems.append(f"chart requirement ({chart.name}): field {f} is not used")
    params = {c.get("name")[1:-1]: c for c in root.find("datasources/datasource[@name='Parameters']").findall("column")}
    thresholds = [str(int(x)) for x in cfg["snapshots"]["inactivity_thresholds_days"]]
    snapshots = analysis_snapshots(cfg)
    expected = {"p_threshold": (thresholds, str(int(cfg["inactivity"]["primary_threshold_days"]))),
                "p_snapshot": ([f"#{s}#" for s in snapshots], f"#{snapshots[-1]}#"),
                "p_category_type": ([quoted(v) for v in ("All", *TYPES)], quoted("All"))}
    for name, (members, default) in expected.items():
        p = params.get(name)
        if p is None:
            problems.append(f"parameter {name} is missing")
            continue
        if [m.get("value") for m in p.iter("member")] != members or p.get("value") != default:
            problems.append(f"{name}: members or default differ from config.yaml and the data")
        aliases = {m.get("value"): m.get("alias") for m in p.iter("member")}
        if aliases.get(p.get("value")) != p.get("alias"):
            problems.append(f"{name}: the control would not show the current value's label")
    if set(thresholds) != {str(v) for v in by_sheet[THRESHOLDS].values["threshold_days"]}:
        problems.append(f"{THRESHOLDS}.threshold_days values differ from p_threshold members")
    for t in tables:
        dates = iso_dates(t.values.get("snapshot_date", set()) or t.values.get("snapshot", set()))
        if not set(snapshots) <= dates:
            problems.append(f"{t.sheet}: no rows for some p_snapshot members")
    lines = sheets.get(WS_LINES)
    if lines is None or not any(r.get("value-column") == "[Parameters].[p_threshold]"
                                for r in lines.iter("reference-line")):
        problems.append("no reference line at p_threshold")
    for name, ws in sheets.items():
        if name != WS_FOOTER and "Labels: " not in "".join(r.text or "" for r in ws.find("layout-options").iter("run")):
            problems.append(f"{name}: the title does not state the label version")
    note = next(iter(by_sheet[ELSEWHERE].values["provisional_note"]))
    if note != source_label(cfg):
        problems.append("provisional note in the upload file differs from source_label()")
    footer = sheets.get(WS_FOOTER)
    if footer is None or not any("provisional_note" in (r.text or "") for r in footer.iter("run")):
        problems.append("the footer does not show provisional_note")
    dash = root.find("dashboards/dashboard")
    on_dashboard = {z.get("name") for z in dash.iter("zone") if z.get("name")} if dash is not None else set()
    for name in sheets:
        if name not in on_dashboard:
            problems.append(f"{name} is not on the dashboard")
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
    root = ET.fromstring(content)
    print(f"{out.relative_to(PROJECT_ROOT).as_posix()}: {len(content):,} bytes" + ("" if changed else " (unchanged)"))
    print(f"  data source: {xlsx.relative_to(PROJECT_ROOT).as_posix()}, {len(tables)} sheets related on "
          f"{JOIN_FIELD}")
    print(f"  {len(list(root.iter('worksheet')))} worksheets, dashboard '{DASHBOARD_NAME}' "
          f"({WIDTH} x {HEIGHT}); parameters p_threshold, p_snapshot, p_category_type")
    print(f"  format: version {VERSION}, features {', '.join(FEATURES)}")
    print(f"  published schema {SCHEMA.name}: " + ("valid" if not issues else f"{len(issues)} problem(s)"))
    for issue in issues:
        severity, line, pos, message = issue.split("|", 3)
        print(f"    {severity} line {line}:{pos} {message}")
    print("  checks against the upload file, the build guide and config.yaml: " + ("pass" if not problems else "FAIL"))
    for p in problems:
        print(f"    {p}")
    return 0 if not issues and not problems else 1


if __name__ == "__main__":
    sys.exit(main())
