"""Building blocks for the Tableau workbook XML (D-064): reading the upload files, data sources, calculated fields,
parameters, worksheets, dashboards, windows, and validation against Tableau's published schema.

The page definitions are in src/tableau_workbook.py. The XML follows workbooks saved by Tableau (its shipped samples
and a public workbook with navigation buttons), with feature prefixes resolved as the schema repository's README
says, in the format Tableau 2026.3 loads: document version 18.1 with an explicit feature manifest.
"""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
import uuid
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import date, datetime, time
from pathlib import Path

import openpyxl
from openpyxl.utils import get_column_letter

from src.config import PROJECT_ROOT

USER_NS = "http://www.tableausoftware.com/xml/user"
ET.register_namespace("user", USER_NS)

VERSION = "18.1"            # the document version Tableau 2026.3 itself writes
SOURCE_BUILD = "2026.3.0 (20263.26.1214.1327)"            # the installed Tableau Desktop
# Format changes the workbook uses, listed in its manifest as Tableau lists them; Tableau checks a workbook against
# its schema with exactly these switched on.
FEATURES = ("BasicButtonObject",              # navigation buttons
            "BasicButtonObjectTextSupport",   # text captions on buttons
            "ObjectModelEncapsulateLegacy",   # tables as objects in an object graph (relationships)
            "ObjectModelTableType",           # the per-table columns of datatype "table"
            "SchemaViewerObjectModel",        # data-pane layout without the old percentage attributes
            "SheetIdentifierTracking",        # <simple-id> on worksheets and dashboards
            "SortTagCleanup",                 # <manual-sort> and <computed-sort> in a view
            "WindowsPersistSimpleIdentifiers")  # <simple-id> on windows (navigation targets)
SCHEMA = PROJECT_ROOT / "dashboards" / "tableau" / "schema" / "twb_2026.3.0.xsd"
SCHEMA_SHA256 = "24ab6c057d322dae9fc6572ba4a649b56012e4b9f8a2a0305696c6a98e03a964"
USER_SCHEMA = SCHEMA.with_name("user_namespace_stub.xsd")   # ours: the user namespace is not published
JOIN_FIELD = "analysis_source"                            # constant on every row: holds the tables together only

# How Tableau records Excel columns (remote type, debug name, default aggregation), from its Superstore sample
REMOTE = {"string": ("130", "WSTR", "Count"), "integer": ("20", "I8", "Sum"), "real": ("5", "R8", "Sum"),
          "date": ("7", "DATE", "Year"), "datetime": ("135", "DBTIMESTAMP", "Year"),
          "boolean": ("11", "BOOL", "Count")}
DERIVATION = {"None": "none", "Attribute": "attr", "Min": "min", "Max": "max", "Sum": "sum", "User": "usr"}
KIND = {"nk": "nominal", "ok": "ordinal", "qk": "quantitative"}
NEWLINE = "Æ\n"           # Tableau's line break between runs of formatted text


# --------------------------------------------------------------------------
# Reading the upload files
# --------------------------------------------------------------------------

@dataclass
class Table:
    """One sheet of an upload file as Tableau sees it."""
    sheet: str
    rows: int
    columns: list[tuple[str, str]]                       # (column, Tableau datatype), in sheet order
    values: dict[str, set] = field(default_factory=dict)
    object_id: str = ""
    local: dict[str, str] = field(default_factory=dict)  # column -> field name in the data source
    records: list[dict] = field(default_factory=list)

    def field(self, column: str) -> str:
        return self.local[column]

    def datatype(self, column: str) -> str:
        return dict(self.columns)[column]

    def has(self, column: str) -> bool:
        return column in dict(self.columns)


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
    """Sheets, row counts, column types, distinct values and rows (the files are small aggregate tables)."""
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    tables = []
    try:
        for ws in wb.worksheets:
            rows = list(ws.iter_rows(values_only=True))
            header, body = [str(h) for h in rows[0]], rows[1:]
            records = [dict(zip(header, list(r) + [None] * (len(header) - len(r)))) for r in body]
            cols = {h: [r[h] for r in records] for h in header}
            tables.append(Table(ws.title, len(body), [(h, tableau_type(cols[h])) for h in header],
                                {h: set(v) for h, v in cols.items()}, records=records))
    finally:
        wb.close()
    return tables


def iso_dates(values: set) -> set[str]:
    return {v.date().isoformat() if isinstance(v, datetime) else str(v) for v in values if v is not None}


# --------------------------------------------------------------------------
# Stable identifiers (a rerun on the same files gives the same workbook)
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


@dataclass
class N:
    """An XML node to write later: tag, attributes, children, text."""
    tag: str
    attrs: dict = field(default_factory=dict)
    children: list[N] = field(default_factory=list)
    text: str | None = None

    def write(self, parent: ET.Element) -> ET.Element:
        node = el(parent, self.tag, self.attrs, self.text)
        for child in self.children:
            child.write(node)
        return node


def fmt(attr: str, value: str, **extra: str) -> N:
    return N("format", {"attr": attr, **extra, "value": value})


def axis_title(field_name: str, scope: str, text: str) -> N:
    return N("format", {"attr": "title", "class": "0", "field": field_name, "scope": scope, "value": text})


def axis_hidden(field_name: str, scope: str) -> N:
    return N("format", {"attr": "display", "class": "0", "field": field_name, "scope": scope, "value": "false"})


def axis_space(field_name: str, scope: str, **attrs: str) -> N:
    """Axis settings: scale="log", or fold="true" synchronized="true" for a dual axis."""
    return N("encoding", {"attr": "space", "class": "0", "field": field_name, "field-type": "quantitative",
                          **attrs, "scope": scope, "type": "space"})


def colour_range(field_name: str, colours: list[str], diverging: bool = False, center: str | None = None) -> N:
    """A continuous colour encoding with a custom palette (Tableau's custom-interpolated encoding)."""
    palette = N("color-palette", {"custom": "true", "name": "",
                                  "type": "ordered-diverging" if diverging else "ordered-sequential"},
                [N("color", text=c) for c in colours])
    return N("encoding", {"attr": "color", "center": center, "field": field_name, "type": "custom-interpolated"},
             [palette])


# --------------------------------------------------------------------------
# Data sources, calculated fields and worksheets
# --------------------------------------------------------------------------

@dataclass
class Calc:
    """A calculated field on one table (or none: parameter arithmetic). `table_calc` marks INDEX()-style fields."""
    name: str
    caption: str
    datatype: str
    formula: str
    role: str = "dimension"
    type: str = "nominal"
    default_format: str | None = None
    table: str | None = None
    table_calc: bool = False

    def attrs(self) -> dict:
        return {"caption": self.caption, "datatype": self.datatype, "default-format": self.default_format,
                "name": f"[{self.name}]", "role": self.role, "type": self.type}

    def references(self) -> set[str]:
        return set(re.findall(r"(?<!\[Parameters\]\.)\[([^\]]+)\]", self.formula)) - {"Parameters"}

    def parameters(self) -> set[str]:
        return set(re.findall(r"\[Parameters\]\.\[([^\]]+)\]", self.formula))


class Model:
    """One data source: the tables of one upload file, related on analysis_source, with its calculated fields,
    formats and colour palettes."""

    def __init__(self, tables: list[Table], seed: str, caption: str, file_path: Path):
        self.tables = tables
        self.by_sheet = {t.sheet: t for t in tables}
        self.ds = tableau_name("federated", seed)
        self.connection = tableau_name("excel-direct", seed)
        self.caption, self.file_path = caption, file_path
        self.data_path: str | None = None               # relative path used inside a packaged workbook (.twbx)
        self.owner = {t.field(c): (t.sheet, c) for t in tables for c, _ in t.columns}
        self.calcs: dict[str, Calc] = {}
        self.formats: dict[str, dict] = {}                 # field -> attributes overriding the defaults
        self.palettes: dict[str, dict[str, str]] = {}      # column instance -> {value or measure: colour}
        self.measure_names: dict[str, str] = {}            # qualified measure instance -> label
        self.aliases: dict[str, dict[str, str]] = {}       # field -> {value: display name} (Edit Aliases)

    def f(self, sheet: str, column: str) -> str:
        return self.by_sheet[sheet].field(column)

    def q(self, instance_name: str) -> str:
        return f"[{self.ds}].{instance_name}"

    def add_calc(self, sheet: str | None, calc: Calc) -> str:
        calc.table = sheet
        for r in calc.references():
            owner = self.calcs[r].table if r in self.calcs else self.owner.get(r, (None,))[0]
            if r not in self.calcs and r not in self.owner:
                raise ValueError(f"{calc.name}: unknown field {r}")
            if owner is not None and owner != sheet:
                raise ValueError(f"{calc.name} refers to {r} outside {sheet}")
        if calc.name in self.calcs and self.calcs[calc.name].formula != calc.formula:
            raise ValueError(f"{calc.name} defined twice")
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

    def table_of(self, name: str) -> str | None:
        return self.calcs[name].table if name in self.calcs else self.owner[name][0]

    def expand(self, name: str) -> list[str]:
        """A field and, for a calculated field, every field and calculated field it uses."""
        out = [name]
        if name in self.calcs:
            for r in sorted(self.calcs[name].references()):
                out += [x for x in self.expand(r) if x not in out]
        return out

    def parameters_of(self, name: str) -> set[str]:
        return set().union(*(self.calcs[x].parameters() for x in self.expand(name) if x in self.calcs))


class Sheet:
    """Collects the fields, parameters, filters and sorts a worksheet uses, so its dependencies can be written."""

    def __init__(self, model: Model, name: str, table: str):
        self.m, self.name, self.table = model, name, table
        self.instances: dict[str, tuple[str, str, str]] = {}   # instance name -> (field, derivation, type)
        self.params: list[str] = []
        self.filters: list[tuple[str, str, object]] = []        # (kind, qualified column, member or range)
        self.measure_filter: list[str] = []
        self.sorts: list[tuple[str, str, str]] = []

    def use(self, name: str, derivation: str = "None", kind: str = "nk") -> str:
        instance_name = f"[{DERIVATION[derivation]}:{name}:{kind}]"
        self.instances[instance_name] = (name, derivation, KIND[kind])
        for p in sorted(self.m.parameters_of(name)):
            self.param(p)
        return self.m.q(instance_name)

    def raw(self, column: str, derivation: str = "None", kind: str = "nk") -> str:
        return self.use(self.m.f(self.table, column), derivation, kind)

    def param(self, name: str) -> str:
        if name not in self.params:
            self.params.append(name)
        return f"[Parameters].[{name}]"

    def keep(self, qualified: str, member: str) -> None:
        """A categorical filter keeping one member: "group", true, 2022."""
        self.filters.append(("member", qualified, member))

    def keep_all(self, qualified: str) -> None:
        """A categorical filter keeping every value: the field behind a quick-filter card."""
        self.filters.append(("all", qualified, None))

    def keep_range(self, qualified: str, low: str, high: str) -> None:
        self.filters.append(("range", qualified, (low, high)))

    def keep_top(self, qualified: str, count: int, expression: str) -> None:
        """Tableau's Top filter: the `count` members with the highest `expression`, an aggregate such as
        MAX([field]). The sheet's other categorical filters become context filters, so the top members are
        chosen within the selection."""
        self.filters.append(("top", qualified, (str(count), expression)))

    def measures(self, qualified: list[str]) -> None:
        self.measure_filter = qualified

    def sort_by(self, qualified: str, using: str, direction: str = "ASC") -> None:
        self.sorts.append((qualified, using, direction))

    def fields(self) -> list[str]:
        out: list[str] = []
        for name, _, _ in self.instances.values():
            out += [x for x in self.m.expand(name) if x not in out]
        return sorted(out)


@dataclass
class Pane:
    mark: str
    id: str | None = None
    y_axis: str | None = None       # the measure this pane draws; axis "x" when the measures run across columns
    axis: str = "y"
    encodings: list[tuple[str, str]] = field(default_factory=list)
    reference_lines: list[dict] = field(default_factory=list)
    markers: bool = False
    labels: bool = False
    formats: list[N] = field(default_factory=list)
    label: list[tuple[dict, str]] | None = None
    tooltip: list[tuple[dict, str]] | None = None
    align: str | None = None        # label alignment in the cell: "center" centres a KPI tile both ways


@dataclass
class View:
    sheet: Sheet
    title: list[tuple[dict, str]]
    rows: str | None
    cols: str | None
    panes: list[Pane]
    styles: list[tuple[str, list[N]]] = field(default_factory=list)   # (style-rule element, formats/encodings)
    zoom: str = "entire-view"       # how the sheet fits its dashboard zone


@dataclass
class Parameter:
    """A workbook parameter: a list, a range (min, max, step) or any value."""
    name: str
    caption: str
    datatype: str
    value: str                      # as written in the workbook: 90, #2021-10-31#, "All", 0.05
    members: list[str] = field(default_factory=list)
    aliases: dict[str, str] = field(default_factory=dict)
    domain: str = "list"
    bounds: tuple[str | None, str | None, str] | None = None
    default_format: str | None = None

    def write(self, parent: ET.Element) -> None:
        kind = "nominal" if self.datatype == "string" else "quantitative"
        col = el(parent, "column", {"alias": self.aliases.get(self.value), "caption": self.caption,
                                    "datatype": self.datatype, "default-format": self.default_format,
                                    "name": f"[{self.name}]",
                                    "param-domain-type": self.domain, "role": "measure", "type": kind,
                                    "value": self.value})
        el(col, "calculation", {"class": "tableau", "formula": self.value})
        if self.domain == "list":
            members = el(col, "members")
            for m in self.members:
                el(members, "member", {"alias": self.aliases.get(m), "value": m})
        elif self.domain == "range":
            low, high, step = self.bounds
            el(col, "range", {"granularity": step, "max": high, "min": low})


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


def write_column(parent: ET.Element, model: Model, name: str, aliases: bool = False) -> None:
    col = el(parent, "column", model.column_attrs(name))
    if name in model.calcs:
        calc = el(col, "calculation", {"class": "tableau", "formula": model.calcs[name].formula})
        if model.calcs[name].table_calc:
            el(calc, "table-calc", {"ordering-type": "Rows"})
    if aliases and model.aliases.get(name):
        node = el(col, "aliases")
        for value, label in sorted(model.aliases[name].items()):
            el(node, "alias", {"key": quoted(value), "value": label})


_INSTANCE = re.compile(r"^\[(none|attr|min|max|sum|usr):(.+):(nk|ok|qk)\]$")


def instance_parts(instance_name: str) -> tuple[str, str, str]:
    """[none:field:nk] -> (field, derivation, type)."""
    m = _INSTANCE.match(instance_name)
    derivation = {v: k for k, v in DERIVATION.items()}[m.group(1)]
    return m.group(2), derivation, KIND[m.group(3)]


def write_datasource(parent: ET.Element, model: Model) -> None:
    ds = el(parent, "datasource", {"caption": model.caption, "inline": "true", "name": model.ds, "version": VERSION})
    conn = el(ds, "connection", {"class": "federated"})
    named = el(el(conn, "named-connections"), "named-connection",
               {"caption": model.file_path.stem, "name": model.connection})
    el(named, "connection", {"class": "excel-direct", "cleaning": "no", "compat": "no", "dataRefreshTime": "",
                             "filename": model.data_path or model.file_path.as_posix(), "interpretationMode": "0",
                             "password": "",
                             "server": "", "validate": "no"})
    collection = el(conn, "relation", {"type": "collection"})
    for t in model.tables:
        relation(collection, t, model.connection)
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
    for name in sorted(set(model.formats) | set(model.calcs) | set(model.aliases)):
        write_column(ds, model, name, aliases=True)
    # Every field a palette or a Measure Names label refers to is declared here, as Tableau does: without these
    # declarations Tableau discards the palettes and assigns its default colours (seen in a Tableau-saved copy).
    referenced = {k for k in model.palettes if k != "[:Measure Names]"}
    referenced |= {q[len(model.ds) + 3:] for q in model.measure_names}
    referenced |= {q[len(model.ds) + 3:] for q in model.palettes.get("[:Measure Names]", {})}
    for instance_name in sorted(referenced):
        column, derivation, kind = instance_parts(instance_name)
        el(ds, "column-instance", {"column": f"[{column}]", "derivation": derivation, "name": instance_name,
                                   "pivot": "key", "type": kind})
    el(ds, "layout", {"dim-ordering": "alphabetic", "measure-ordering": "alphabetic", "show-structure": "true"})
    if model.palettes:
        rule = el(el(ds, "style"), "style-rule", {"element": "mark"})
        for instance_name, colours in model.palettes.items():
            enc = el(rule, "encoding", {"attr": "color", "field": instance_name, "type": "palette"})
            for value, colour in colours.items():
                el(el(enc, "map", {"to": colour}), "bucket", text=quoted(value))
    graph = el(ds, "object-graph")
    objects = el(graph, "objects")
    for t in model.tables:
        obj = el(objects, "object", {"caption": t.sheet, "id": t.object_id})
        relation(el(obj, "properties", {"context": ""}), t, model.connection)
    if len(model.tables) > 1:
        rels = el(graph, "relationships")
        root = model.tables[0]
        for t in model.tables[1:]:
            r = el(rels, "relationship")
            expr = el(r, "expression", {"op": "="})
            el(expr, "expression", {"op": f"[{root.field(JOIN_FIELD)}]"})
            el(expr, "expression", {"op": f"[{t.field(JOIN_FIELD)}]"})
            el(r, "first-end-point", {"object-id": root.object_id})
            el(r, "second-end-point", {"object-id": t.object_id})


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
        ci = el(deps, "column-instance", {"column": f"[{name}]", "derivation": derivation, "name": instance_name,
                                          "pivot": "key", "type": kind})
        if name in m.calcs and m.calcs[name].table_calc:
            el(ci, "table-calc", {"ordering-type": "Rows"})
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
    for column, using, direction in s.sorts:
        el(v, "computed-sort", {"column": column, "direction": direction, "using": using})
    context = "true" if any(kind == "top" for kind, _, _ in s.filters) else None
    for kind, column, value in s.filters:
        level = column[len(m.ds) + 3:]
        if kind == "top":
            top = el(el(v, "filter", {"class": "categorical", "column": column}), "groupfilter",
                     {"count": value[0], "end": "top", "function": "end", "units": "records",
                      user("ui-marker"): "end", user("ui-top-by-field"): "true"})
            order = el(top, "groupfilter", {"direction": "DESC", "expression": value[1], "function": "order",
                                            user("ui-marker"): "order"})
            el(order, "groupfilter", {"function": "level-members", "level": level, user("ui-enumeration"): "all",
                                      user("ui-marker"): "enumerate"})
        elif kind == "range":
            f = el(v, "filter", {"class": "quantitative", "column": column, "included-values": "in-range"})
            el(f, "min", text=value[0])
            el(f, "max", text=value[1])
        elif kind == "all":
            el(el(v, "filter", {"class": "categorical", "column": column, "context": context}), "groupfilter",
               {"function": "level-members", "level": level, user("ui-enumeration"): "all",
                user("ui-marker"): "enumerate"})
        else:
            el(el(v, "filter", {"class": "categorical", "column": column, "context": context}), "groupfilter",
               {"function": "member", "level": level, "member": value, user("ui-domain"): "database",
                user("ui-enumeration"): "inclusive", user("ui-marker"): "enumerate"})
        if kind != "range":
            sliced.append(column)
    if sliced:
        slices = el(v, "slices")
        for column in sliced:
            el(slices, "column", text=column)
    el(v, "aggregation", {"value": "true"})
    style = el(table, "style")
    # No "N nulls" badge: the subtitles explain withheld values (Tableau keeps this on the table style rule)
    styles = list(view.styles)
    table_rule = next((nodes for element, nodes in styles if element == "table"), None)
    if table_rule is None:
        styles.append(("table", table_rule := []))
    table_rule.append(fmt("show-null-value-warning", "false"))
    for element, nodes in styles:
        rule = el(style, "style-rule", {"element": element})
        for node in sorted(nodes, key=lambda n: n.tag != "encoding"):      # encodings before formats
            node.write(rule)
    panes = el(table, "panes")
    for p in view.panes:
        pane = el(panes, "pane", {"id": p.id, "selection-relaxation-option": "selection-relaxation-allow",
                                  f"{p.axis}-axis-name": p.y_axis})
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
        formats = list(p.formats)
        if p.labels or p.label:       # a custom label shows only with mark labels on (Tableau's sample KPI tile)
            formats.append(fmt("mark-labels-show", "true"))
        if p.markers:
            formats.append(fmt("mark-markers-mode", "all"))
        if formats or p.align:
            style = el(pane, "style")
            if p.align:             # label alignment, as Tableau stores Marks > Label > Alignment
                cell = el(style, "style-rule", {"element": "cell"})
                fmt("text-align", p.align).write(cell)
                fmt("vertical-align", p.align).write(cell)
            if formats:
                rule = el(style, "style-rule", {"element": "mark"})
                for node in formats:
                    node.write(rule)
    el(table, "rows", text=view.rows)
    el(table, "cols", text=view.cols)
    el(ws, "simple-id", {"uuid": stable_uuid(f"worksheet:{s.name}")})


# --------------------------------------------------------------------------
# Dashboards and windows
# --------------------------------------------------------------------------

@dataclass
class Box:
    """A dashboard zone: a container (vert/horz) or an item; size is in px along the parent's direction."""
    kind: str                        # vert, horz, sheet, text, param, legend, filter, button
    size: int
    children: list[Box] = field(default_factory=list)
    attrs: dict = field(default_factory=dict)
    text: list[tuple[dict, str]] | None = None
    style: dict = field(default_factory=dict)
    button: dict | None = None       # caption, target (window uuid), background, colour


def place(parent: ET.Element, box: Box, x: int, y: int, w: int, h: int, ids: list[int], axis: str | None,
          canvas: tuple[int, int]) -> None:
    width, height = canvas

    def ux(px: int) -> int:
        return round(px * 100000 / width)

    def uy(px: int) -> int:
        return round(px * 100000 / height)

    ids[0] += 1
    attrs = {"fixed-size": str(box.size) if axis else None, "h": str(uy(y + h) - uy(y)), "id": str(ids[0]),
             "is-fixed": "true" if axis else None}
    kinds = {"vert": {"param": "vert", "type-v2": "layout-flow"}, "horz": {"param": "horz", "type-v2": "layout-flow"},
             "text": {"type-v2": "text"}, "param": {"mode": "compact", "type-v2": "paramctrl"},
             "legend": {"leg-item-layout": "horz", "pane-specification-id": "0", "show-title": "false",
                        "type-v2": "color"},
             "filter": {"mode": "checkdropdown", "type-v2": "filter"}, "button": {"type-v2": "dashboard-object"}}
    attrs.update(kinds.get(box.kind, {}))
    if box.kind == "legend":        # one row in a strip; a grid when two rows fit; a column when tall and narrow
        attrs["leg-item-layout"] = "horz" if h < 50 else "grid" if w >= 2 * h else "vert"
    attrs.update(box.attrs)
    attrs.update({"w": str(ux(x + w) - ux(x)), "x": str(ux(x)), "y": str(uy(y))})
    zone = el(parent, "zone", dict(sorted(attrs.items())))
    if box.text:
        runs(zone, box.text)
    offset = 0
    for child in box.children:
        if box.kind == "vert":
            place(zone, child, x, y + offset, w, child.size, ids, "vert", canvas)
        else:
            place(zone, child, x + offset, y, child.size, h, ids, "horz", canvas)
        offset += child.size
    if box.children and offset != (h if box.kind == "vert" else w):
        raise ValueError(f"zone sizes add up to {offset}, not {h if box.kind == 'vert' else w}")
    if box.button:
        b = box.button
        button = el(zone, "button", {"action": f'tabdoc:goto-sheet window-id="{b["target"]}"', "button-type": "text"})
        state = el(button, "button-visual-state")
        el(state, "caption", text=b["caption"])
        el(state, "button-caption-font-style", {"bold": "true", "fontcolor": b["colour"], "fontname": "Tableau Bold",
                                                "fontsize": "10"})
        el(state, "format", {"attr": "background-color", "value": b["background"]})
    if box.style:
        style = el(zone, "zone-style")
        for key, value in box.style.items():
            el(style, "format", {"attr": key, "value": value})


def write_dashboard(parent: ET.Element, name: str, root: Box, params: dict[str, Parameter], used: list[str],
                    canvas: tuple[int, int]) -> list[str]:
    width, height = canvas
    d = el(parent, "dashboard", {"name": name})
    runs(el(el(d, "layout-options"), "title"), [({}, name)])
    el(d, "size", {"maxheight": str(height), "maxwidth": str(width), "minheight": str(height),
                   "minwidth": str(width)})
    if used:
        el(el(d, "datasources"), "datasource", {"name": "Parameters"})
        deps = el(d, "datasource-dependencies", {"datasource": "Parameters"})
        for p in used:
            params[p].write(deps)
    zones = el(d, "zones")
    basic = el(zones, "zone", {"h": "100000", "id": "1", "type-v2": "layout-basic", "w": "100000", "x": "0",
                               "y": "0"})
    place(basic, root, 0, 0, width, height, [1], None, canvas)
    el(d, "simple-id", {"uuid": stable_uuid(f"dashboard:{name}")})
    return [z.get("name") for z in d.iter("zone") if z.get("name") and z.get("type-v2") is None]


def window_uuid(name: str) -> str:
    return stable_uuid(f"window:{name}")


def write_windows(parent: ET.Element, dashboards: list[tuple[str, list[str]]], views: list[View],
                  first: str | None = None) -> None:
    """Dashboard windows first (`first`, or else the first, opens maximized), each sheet fitted to its zone (Entire
    View unless the view says otherwise); every worksheet window hidden, so only the pages show as tabs."""
    zoom = {v.sheet.name: v.zoom for v in views}
    first = first or dashboards[0][0]
    windows = el(parent, "windows", {"source-height": "30"})
    for name, sheets in dashboards:
        win = el(windows, "window", {"class": "dashboard", "maximized": "true" if name == first else None,
                                     "name": name})
        points = el(win, "viewpoints")
        for sheet in sorted(set(sheets)):
            el(el(points, "viewpoint", {"name": sheet}), "zoom", {"type": zoom.get(sheet, "entire-view")})
        el(win, "active", {"id": "-1"})
        el(win, "simple-id", {"uuid": window_uuid(name)})
    for view in views:
        s = view.sheet
        win = el(windows, "window", {"class": "worksheet", "hidden": "true", "name": s.name})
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
        el(win, "simple-id", {"uuid": window_uuid(s.name)})


# --------------------------------------------------------------------------
# Validation against the published schema
# --------------------------------------------------------------------------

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


def schema_intact(schema: Path = SCHEMA) -> bool:
    return hashlib.sha256(schema.read_bytes()).hexdigest() == SCHEMA_SHA256
