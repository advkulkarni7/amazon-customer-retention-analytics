"""The Tableau Desktop workbook: all seven pages of docs/tableau_build_guide.md in one workbook (D-064).

    python -m src.tableau_workbook

Writes dashboards/tableau/amazon_customer_retention_dashboards.twb from the seven upload files in
data/public_exports/tableau/ (one data source per file, its sheets related on `analysis_source`):
Executive Overview, Customer Retention and Purchase Cycles, Churn and Inactivity Diagnostics, Seasonality and Demand
Planning, Customer Segmentation and Value, Predictive Targeting and Campaign Economics (with the simulator), and
Methodology and Data Quality. Each page has the navigation bar (seven buttons, the current page teal), its charts as
the guide's wireframe, and the footer with the provisional label. Worksheet tabs are hidden: only the pages show.

Then it checks the file and exits with status 1 on any problem:
  1. against Tableau's published 2026.3 schema (dashboards/tableau/schema/twb_2026.3.0.xsd);
  2. per page, against the upload file, the build guide's chart requirements (CHARTS in src/dashboard_specs.py),
     config.yaml and the design rules: one table per worksheet, fields present, parameters, label versions,
     footer and navigation, orange only for the selected value, and the simulator against d6_profit_sensitivity.

Where the guide's preferred form needs XML not seen in a workbook saved by Tableau, a documented equivalent is used:
intervals as Gantt bars with a line at the estimate, top-N lists with an INDEX() table calculation, fixed reference
lines through constant calculated fields, and parameters instead of single-value quick filters (no "(All)").

The workbook stays local: .twb files are git-ignored and the history scan rejects them (D-058, D-064). Run the stage
dashboard_exports first; the workbook takes its sheet and column names from the upload files.
"""

from __future__ import annotations

import getpass
import io
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from src.config import PROJECT_ROOT, load_config, resolve_path, source_label
from src.dashboard_exports import UPLOAD_SUBDIR, upload_file_name
from src.dashboard_specs import CHARTS, DASHBOARDS, TYPES, exports
from src.public_figures import TAG, check_text, read_figures
from src.tableau_xml import (FEATURES, NEWLINE, SCHEMA, SOURCE_BUILD, VERSION, Box, Calc, Model, N, Pane, Parameter,
                             Sheet, Table, View, assign_fields, axis_hidden, axis_space, axis_title, colour_range, el, fmt,
                             iso_dates, quoted, read_tables, schema_intact, validate, window_uuid, write_dashboard,
                             write_datasource, write_windows, write_worksheet)

OUT_DIR = PROJECT_ROOT / "dashboards" / "tableau"
OUTPUT_NAME = "amazon_customer_retention_dashboards.twb"
PACKAGE_NAME = "amazon_customer_retention_dashboards.twbx"     # committed (D-065): the workbook with its data
PACKAGE_DATA_DIR = "Data/public_exports"                         # where a .twbx holds the upload files
WIDTH, HEIGHT = 1400, 1600                                # fixed; taller than the guide's 900 px (owner, D-064)
NAV_H, QUESTION_H, FOOTER_H, LEGEND_H = 40, 26, 64, 34
HEIGHT_D4 = 1800                                         # Dashboard 4 has the most charts (owner, D-064)

# Guide Section 6 colours. Orange marks only the selected value (the threshold line, the selected depth, the
# selected parameter value in a title).
NAVY, SLATE, PANEL, TEAL, ORANGE, WHITE = "#1f3a5f", "#5b6b7f", "#e7ecf2", "#1a8a8a", "#e07b39", "#ffffff"
LIGHT_NAVY, GREY, PURPLE, PALE, LIGHT_TEAL = "#9fb1c6", "#9aa5b1", "#8f5ea8", "#c9d3df", "#8fc9c9"
BROWN, GREEN = "#8c564b", "#59a14f"
TYPE_COLOURS = {"holiday-seasonal": PURPLE, "replenishable": TEAL, "infrequent": NAVY, "other": GREY}
RATE, COUNT, DAYS, INDEX2, AUC = "p0.0%", "n#,##0", "n#,##0", "n0.00", "n0.000"
MONEY, MONEY_M = 'c"$"#,##0;-"$"#,##0', 'c"$"#,##0,,.0M;-"$"#,##0,,.0M'
POINTS = 'n+#,##0.0"%";-#,##0.0"%"'                         # values already in percent
RATIO, DECIMAL1 = 'n0.00"×"', "n0.0"
PAD = {"padding": "4"}
FOOTER_TEXT = ("Aggregates only. Groups under 30 accounts are withheld. Merged gift-card labels unless stated. "
               "Sample: volunteers who shared their Amazon histories and held active accounts (selection bias).")
SIMULATION_TEXT = " Simulated results under labelled assumptions, not realized savings."

PAGE_KEYS = ("1", "2", "3", "4", "5", "6", "M")
SHORT = {"1": "Overview", "2": "Retention", "3": "Churn", "4": "Seasonality", "5": "Segments", "6": "Targeting",
         "M": "Methodology"}
QUESTION = {
    "1": "How much did this panel buy, how did it change, and what are the headline findings?",
    "2": "How long do shoppers take to come back to a category, and how does that differ by type?",
    "3": "How broadly does a fixed inactivity rule fire, and what does it get right?",
    "4": "Which categories are seasonal, how does seasonality interact with purchase cycles, and how well do simple "
         "forecasts do?",
    "5": "Who are the valuable accounts, do they stay valuable, and how do survey groups differ?",
    "6": "Can the models rank who will lapse, and what would a win-back campaign need to achieve to pay?",
    "M": "Where the figures come from, what was excluded, and what was withheld."}

# Build-guide charts (CHARTS in src/dashboard_specs.py) and the worksheets that draw them
CHART_SHEETS = {
    ("1", "KPI tiles: raw and analyzed counts"): ("D1 KPI: records",),
    ("1", "KPI tiles: spending totals"): ("D1 KPI: spending",),
    ("1", "KPI tiles: January–October change"): ("D1 KPI: change",),
    ("1", "KPI tiles: Headline 1"): ("D1 KPI: Headline 1",),
    ("1", "Monthly trend"): ("D1 Monthly spending", "D1 Monthly active accounts"),
    ("1", "Decomposition"): ("D1 Decomposition",),
    ("1", "Department contribution"): ("D1 Department contribution",),
    ("1", "Department contribution: year totals"): ("D1 Department contribution",),
    ("1", "Concentration curve"): ("D1 Concentration curve",),
    ("2", "Retention heatmap"): ("D2 Retention heatmap",),
    ("2", "Repeat-rate curves"): ("D2 Repeat-rate curves",),
    ("2", "Repeat-rate curves: type and department filters"): ("D2 Repeat-rate curves",),
    ("2", "Kaplan–Meier curves"): ("D2 Kaplan-Meier curves",),
    ("2", "Kaplan–Meier curves: type filter"): ("D2 Kaplan-Meier curves",),
    ("2", "Kaplan–Meier median labels"): ("D2 Kaplan-Meier medians",),
    ("2", "Purchase-cycle distributions"): ("D2 Purchase cycles",),
    ("2", "Customer cohorts"): ("D2 Customer cohorts",),
    ("3", "Headline 1 band"): ("D3 Headline: flagged", "D3 Headline: active elsewhere", "D3 Headline: active overall"),
    ("3", "Threshold views"): ("D3 Threshold views", "D3 Threshold values"),
    ("3", "Overdue rules at their own volume"): ("D3 Overdue rules: own volume",),
    ("3", "Overdue rules at the 90-day volume"): ("D3 Overdue rules: 90-day volume",),
    ("3", "What returners rebuy"): ("D3 What returners rebuy",),
    ("3", "Return curves by type"): ("D3 Return curves by type",),
    ("4", "Seasonal heatmap"): ("D4 Seasonality by month of year",),
    ("4", "Seasonal heatmap: calendar months"): ("D4 Calendar months",),
    ("4", "Cycle vs seasonality scatter"): ("D4 Cycle vs seasonality",),
    ("4", "Signature curves: types (pooled)"): ("D4 Signature curves",),
    ("4", "Signature curves: calendars and ornaments"): ("D4 Signature curves",),
    ("4", "Holiday cohorts"): ("D4 Holiday cohorts",),
    ("4", "Holiday cohorts: totals"): ("D4 Holiday cohorts",),
    ("4", "Forecast comparison lines"): ("D4 Panel forecast",),
    ("4", "Forecast accuracy table"): ("D4 Forecast accuracy",),
    ("4", "Forecast method per type"): ("D4 Method per type",),
    ("4", "Forecasts by category"): ("D4 Category forecast",),
    ("5", "RFM mix"): ("D5 RFM mix",),
    ("5", "RFM migration"): ("D5 RFM migration",),
    ("5", "Value persistence and declining accounts"): ("D5 Value persistence", "D5 Declining accounts"),
    ("5", "Account sharing in the top decile"): ("D5 Account sharing",),
    ("5", "Survey groups"): ("D5 Survey groups",),
    ("6", "Break-even band"): ("D6 Break-even lift",),
    ("6", "Targeting precision"): ("D6 Targeting precision",),
    ("6", "Model comparison"): ("D6 Model comparison",),
    ("6", "Lift by decile"): ("D6 Lift by decile",),
    ("6", "Category-type mix"): ("D6 Category-type mix",),
    ("6", "Sharing audit"): ("D6 Sharing audit",),
    ("6", "Simulator: observed control rates"): ("D6 Simulator: control rate", "D6 Simulator: net by depth"),
    ("6", "Simulator: parameter defaults"): ("D6 Simulator inputs",),
    ("6", "Simulator: validation row"): ("D6 Simulator: export check",),
    ("M", "Lineage"): ("M Lineage",),
    ("M", "Missing categories"): ("M Missing categories",),
}
LEGEND_LABEL_MAX = 14     # characters a legend in rows shows before cutting a label (seen in Tableau 2026.3)
LEGEND_SEEN_WHOLE = {"holiday-seasonal"}    # longer, but narrow letters: drawn whole in the renders
# Sheets whose colours are explained by their own axes or rows, so they need no legend
LEGEND_EXEMPT = {"D5 Value persistence", "D5 Survey groups", "D5 Declining accounts", "D6 Simulator: steps"}
SIMULATOR_DEFAULTS = {"p_contact_cost": "contact cost per account", "p_margin_pct": "contribution margin",
                      "p_redemption_pct": "coupon redemption rate",
                      "p_purchase_value": "purchase value: mean spending per category purchase-day"}


def display_name(code: str) -> str:
    """A readable name for a category code: PET_FOOD -> "Pet food"; Amazon's broad ABIS_ codes get "(broad)"."""
    broad = code.startswith("ABIS_")
    text = (code[5:] if broad else code).replace("_", " ").lower()
    return text[:1].upper() + text[1:] + (" (broad)" if broad else "")


def code_aliases(values) -> dict[str, str]:
    """Display names for the code-like values (upper case) of one field; a code whose name would repeat another
    value of the field keeps its code."""
    values = {v for v in values if isinstance(v, str) and v}
    names = {v: display_name(v) for v in values if v == v.upper() and any(ch.isalpha() for ch in v)}
    taken = [n.lower() for n in names.values()] + [v.lower() for v in values if v not in names]
    return {v: n for v, n in names.items() if taken.count(n.lower()) == 1}


def alias_codes(m: Model, sheet: str, column: str) -> None:
    m.aliases[m.f(sheet, column)] = code_aliases(m.by_sheet[sheet].values[column])


def alias_words(m: Model, sheet: str, column: str) -> None:
    """Readable names for snake_case labels: category_repeat_rate -> "Category repeat rate"."""
    values = {v for v in m.by_sheet[sheet].values[column] if isinstance(v, str) and v}
    m.aliases[m.f(sheet, column)] = {v: (v.replace("_", " ")[:1].upper() + v.replace("_", " ")[1:]) for v in values
                                     if v == v.lower() and " " not in v}


NO_ROW_LABELS = ("worksheet", [fmt("display-field-labels", "false", scope="rows")])


def header_width(field: str, px: int) -> tuple[str, list[N]]:
    return "header", [fmt("width", str(px), field=field)]


README = PROJECT_ROOT / "README.md"


def readme_findings() -> tuple[str, list[tuple[str, str]]]:
    """The README's headline findings, still tagged with their figure IDs (<!--fig:id-->): the opening note (its
    sentences without links) and the numbered findings as (heading, text)."""
    section = README.read_text(encoding="utf-8").split("\n## Findings\n", 1)[1].split("\n## ", 1)[0]
    note = section.strip().split("\n\n", 1)[0]
    note = " ".join(s for s in re.split(r"(?<=\.) ", note) if "](" not in s)
    items = re.findall(r"^\d+\. \*\*(.+?)\*\* (.+)$", section, re.M)
    if not items or any(mark in body for _, body in items for mark in ("**", "](")):
        raise ValueError("README findings: expected numbered findings with a bold heading and plain text")
    return note, items


def findings_problems(cfg: dict) -> list[str]:
    """The README number check (src/public_figures.check_text) on the findings the dashboard quotes."""
    note, items = readme_findings()
    source = "\n".join([note] + [f"{heading} {body}" for heading, body in items])
    return check_text("README findings on Dashboard 1", source, read_figures(), cfg)


def findings_text() -> list[tuple[dict, str]]:
    """The findings panel: the README's headline findings with their figure tags removed. Every number in them is a
    figure in docs/public_figures.csv, traced by its tag in the README (D-031, Phase 13 fallback)."""
    note, items = readme_findings()
    runs = [({"bold": "true", "fontcolor": NAVY, "fontsize": "11"}, "Findings"), ({}, NEWLINE),
            small(TAG.sub("", note), "8")]
    for i, (heading, body) in enumerate(items, start=1):
        runs += [({}, NEWLINE), ({}, NEWLINE),
                 ({"bold": "true", "fontcolor": NAVY, "fontsize": "9"}, f"{i}. {heading} "),
                 ({"fontcolor": SLATE, "fontsize": "9"}, TAG.sub("", body))]
    runs += [({}, NEWLINE), ({}, NEWLINE),
             small("Numbers: docs/public_figures.csv, by the figure IDs in the README.", "8")]
    return runs


def page_name(key: str) -> str:
    return re.sub(r"^\d+\s+", "", DASHBOARDS[key])


def title(heading: str, *lines: str) -> list[tuple[dict, str]]:
    out = [({"bold": "true", "fontcolor": NAVY, "fontsize": "12"}, heading)]
    for line in lines:
        out += [({}, NEWLINE), ({"fontcolor": SLATE, "fontsize": "9"}, line)]
    return out


def param_title(before: str, param: str, after: str, *lines: str) -> list[tuple[dict, str]]:
    """A title naming the selected parameter value, in orange (the selected value)."""
    out = [({"bold": "true", "fontcolor": NAVY, "fontsize": "12"}, before),
           ({"bold": "true", "fontcolor": ORANGE, "fontsize": "12"}, f"<{param}>")]
    if after:
        out.append(({"bold": "true", "fontcolor": NAVY, "fontsize": "12"}, after))
    for line in lines:
        out += [({}, NEWLINE), ({"fontcolor": SLATE, "fontsize": "9"}, line)]
    return out


def label_line(t: Table, extra: str = "") -> str:
    labels = ", ".join(sorted({str(v) for v in t.values.get("label_version", set()) if v}))
    text = f"Labels: {labels}{extra}"
    return text if text.endswith(".") else text + "."


# --------------------------------------------------------------------------
# Build context: data sources, parameters, literal values
# --------------------------------------------------------------------------

@dataclass
class Page:
    key: str
    views: list[View]
    content: list[Box]
    footer: str
    footer_extra: str = ""
    params: list[str] = field(default_factory=list)
    height: int = HEIGHT            # Dashboard 4 is taller: its charts do not fit 1600 px readably

    @property
    def content_h(self) -> int:
        return self.height - NAV_H - QUESTION_H - FOOTER_H


class Context:
    def __init__(self, cfg: dict, folder: Path):
        self.cfg = cfg
        self.models: dict[str, Model] = {}
        for key in PAGE_KEYS:
            xlsx = folder / upload_file_name(key)
            tables = read_tables(xlsx)
            assign_fields(tables, xlsx.name)
            self.models[key] = Model(tables, xlsx.name, f"{'D' + key if key != 'M' else 'M'} {page_name(key)}",
                                     xlsx.resolve())
        self.params: dict[str, Parameter] = {}

    def lit(self, m: Model, sheet: str, column: str, value) -> str:
        """A data value written into a formula or filter: it must exist in the upload file."""
        values = m.by_sheet[sheet].values[column]
        if value not in values and str(value) not in {str(v) for v in values}:
            raise ValueError(f"{sheet}.{column} has no value {value!r}")
        if isinstance(value, bool):
            return "true" if value else "false"
        return quoted(value) if isinstance(value, str) else str(value)


def analysis_snapshots(cfg: dict) -> list[str]:
    """The primary snapshots that are not scoring-only (the October snapshots 2019-2021), oldest first."""
    scoring = {str(d) for d in cfg["snapshots"]["scoring_only"]}
    return sorted(str(d) for d in cfg["snapshots"]["primary"] if str(d) not in scoring)


# The title each parameter control shows (owner, D-064); the names stay as the guide's Section 7 gives them
CONTROL_TITLES = {
    "p_threshold": "Inactivity threshold", "p_snapshot": "Snapshot date", "p_category_type": "Category type",
    "p_department": "Department", "p_category": "Category", "p_forecast_category": "Forecast category",
    "p_year": "Calendar year", "p_basis": "Nominal or real", "p_contribution_year": "Contribution year",
    "p_method": "Forecast method", "p_cohort": "Holiday cohort", "p_segment": "Segment at the snapshot",
    "p_dimension": "Survey dimension", "p_set": "Category set", "p_volume": "Targeting volume",
    "p_objective": "Model objective", "p_version": "Model version", "p_model": "Model",
    "p_depth_pct": "Targeting depth (% of accounts)", "p_contact_cost": "Contact cost ($, assumed)",
    "p_margin_pct": "Margin (%, assumed)", "p_discount": "Discount ($, assumed)",
    "p_redemption_pct": "Redemption (%, assumed)", "p_effect_pts": "Effect (points, assumed)",
    "p_purchase_value": "Purchase value ($, observed)",
}


def define_parameters(ctx: Context) -> None:
    cfg, P = ctx.cfg, ctx.params

    def add(p: Parameter) -> None:
        p.caption = CONTROL_TITLES[p.name]
        P[p.name] = p

    def values(key: str, sheet: str, column: str) -> set:
        return {v for v in ctx.models[key].by_sheet[sheet].values[column] if v is not None}

    thresholds = [str(int(x)) for x in cfg["snapshots"]["inactivity_thresholds_days"]]
    add(Parameter("p_threshold", "p_threshold", "integer", str(int(cfg["inactivity"]["primary_threshold_days"])),
                  thresholds, {t: f"{t} days" for t in thresholds}))
    snaps = analysis_snapshots(cfg)
    add(Parameter("p_snapshot", "p_snapshot", "date", f"#{snaps[-1]}#", [f"#{s}#" for s in snaps],
                  {f"#{s}#": datetime.fromisoformat(s).strftime("%B %Y") for s in snaps}))
    add(Parameter("p_category_type", "p_category_type", "string", quoted("All"),
                  [quoted(v) for v in ("All", *TYPES)]))
    departments = sorted({v for key in ("2", "4") for t in ctx.models[key].tables if t.has("department")
                          for v in t.values["department"] if v})
    add(Parameter("p_department", "p_department", "string", quoted("All"),
                  [quoted(v) for v in ("All", *departments)]))
    categories = sorted({v for key, sheet, col in (("2", "d2_purchase_cycles", "category"),
                                                   ("2", "d2_kaplan_meier", "group_name"),
                                                   ("4", "d4_category_profile", "category"),
                                                   ("4", "d4_forecast_category", "category"))
                         for v in values(key, sheet, col) if v != "all panel categories"})
    names = code_aliases(categories)
    add(Parameter("p_category", "p_category", "string", quoted("All"), [quoted(v) for v in ("All", *categories)],
                  {quoted(v): n for v, n in names.items()}))
    forecast = sorted(values("4", "d4_forecast_category", "category"))
    featured = next((c for c in ("PET_FOOD", "COFFEE", "TOILET_PAPER") if c in forecast), forecast[0])
    names = code_aliases(forecast)
    add(Parameter("p_forecast_category", "p_forecast_category", "string", quoted(featured),
                  [quoted(v) for v in forecast], {quoted(v): n for v, n in names.items()}))
    years = sorted(int(v) for v in values("4", "d4_category_month", "year"))
    add(Parameter("p_year", "p_year", "integer", str(years[-1]), [str(y) for y in years],
                  {str(y): str(y) for y in years}))
    add(Parameter("p_basis", "p_basis", "string", quoted("real"), [quoted("nominal"), quoted("real")]))
    headline_year = int(cfg["exploratory"]["decomposition_headline"][1])
    dept_years = sorted(int(v) for v in values("1", "d1_department_contribution", "year"))
    add(Parameter("p_contribution_year", "p_contribution_year", "integer", str(headline_year),
                  [str(y) for y in dept_years], {str(y): str(y) for y in dept_years}))
    monthly = ctx.models["4"].by_sheet["d4_forecast_monthly"].records
    methods = list(dict.fromkeys(r["method"] for r in sorted(monthly, key=lambda r: r["method_order"])))
    blend = next(x for x in methods if x.startswith("blend"))
    add(Parameter("p_method", "p_method", "string", quoted(blend), [quoted(x) for x in methods]))
    cohorts = sorted(str(v) for v in values("4", "d4_holiday_cohorts", "cohort"))
    add(Parameter("p_cohort", "p_cohort", "string", quoted("pooled"), [quoted(c) for c in cohorts]))
    seg_rows = sorted((r for r in ctx.models["5"].by_sheet["d5_rfm_segments"].records if r["segment"]),
                      key=lambda r: r["segment_order"])
    segments = list(dict.fromkeys(r["segment"] for r in seg_rows))
    add(Parameter("p_segment", "p_segment", "string", quoted("All"), [quoted(v) for v in ("All", *segments)]))
    add(Parameter("p_dimension", "p_dimension", "string", quoted("age group"),
                  [quoted(v) for v in ("age group", "income bracket", "education")]))
    sets = {r["set_order"]: r["category_set"] for r in ctx.models["6"].by_sheet["d6_targeting_policy"].records}
    set_alias = {str(k): (v if k != max(sets) else f"{v} (context: picks rarely-rebought categories)")
                 for k, v in sorted(sets.items())}
    add(Parameter("p_set", "p_set", "integer", "1", list(set_alias), set_alias))
    volumes = ["500 accounts", "top 5% of accounts", "top 10% of accounts", "top 20% of accounts",
               "top 5% of relationships", "top 10% of relationships", "top 20% of relationships"]
    if set(volumes) != values("6", "d6_targeting_policy", "volume_label"):
        raise ValueError("d6_targeting_policy volume labels changed")
    add(Parameter("p_volume", "p_volume", "string", quoted("500 accounts"),        # the reports' headline volume
                  [quoted(v) for v in volumes]))
    add(Parameter("p_objective", "p_objective", "string", quoted("annual"), [quoted("annual"), quoted("holiday")]))
    versions = sorted(values("6", "d6_lift_by_decile", "version"))
    add(Parameter("p_version", "p_version", "string", quoted("refit, 2020 map transferred"),
                  [quoted(v) for v in versions]))
    models = sorted(values("6", "d6_lift_by_decile", "model"))
    add(Parameter("p_model", "p_model", "string", quoted(models[0]), [quoted(v) for v in models]))
    depths = [str(round(d * 100)) for d in sorted(values("6", "d6_control_rates", "depth"))]
    add(Parameter("p_depth_pct", "p_depth_pct (% of accounts)", "integer", "10", depths,
                  {d: f"{d}% of accounts" for d in depths}))
    sim = {r["name"]: r["value"] for r in ctx.models["6"].by_sheet["d6_simulator_parameters"].records}
    add(Parameter("p_contact_cost", "p_contact_cost ($, assumed)", "real",
                  repr(float(sim[SIMULATOR_DEFAULTS["p_contact_cost"]])), domain="range", bounds=("0.0", "1.0", "0.01")))
    add(Parameter("p_margin_pct", "p_margin_pct (%, assumed)", "integer",
                  str(round(sim[SIMULATOR_DEFAULTS["p_margin_pct"]] * 100)), domain="range", bounds=("5", "80", "5")))
    add(Parameter("p_discount", "p_discount ($, assumed)", "real", "2.0", domain="range",
                  bounds=("0.0", "10.0", "0.5")))
    add(Parameter("p_redemption_pct", "p_redemption_pct (%, assumed)", "integer",
                  str(round(sim[SIMULATOR_DEFAULTS["p_redemption_pct"]] * 100)), domain="range",
                  bounds=("0", "100", "5")))
    add(Parameter("p_effect_pts", "p_effect_pts (points, assumed)", "real", "2.0", domain="range",
                  bounds=("0.0", "10.0", "0.5")))
    add(Parameter("p_purchase_value", "p_purchase_value ($, observed)", "real",
                  repr(float(sim[SIMULATOR_DEFAULTS["p_purchase_value"]])), domain="any",
                  default_format='c"$"#,##0.00'))
    add(Parameter("p_contact_cost", P["p_contact_cost"].caption, "real", P["p_contact_cost"].value, domain="range",
                  bounds=P["p_contact_cost"].bounds, default_format='c"$"#,##0.00'))
    add(Parameter("p_discount", P["p_discount"].caption, "real", P["p_discount"].value, domain="range",
                  bounds=P["p_discount"].bounds, default_format='c"$"#,##0.00'))


# --------------------------------------------------------------------------
# Shared pieces
# --------------------------------------------------------------------------

def group_rows(ctx: Context, s: Sheet, row_type: str = "group") -> None:
    if s.m.by_sheet[s.table].has("row_type"):
        s.keep(s.raw("row_type"), ctx.lit(s.m, s.table, "row_type", row_type))


def selection(m: Model, sheet: str, name: str, type_col: str | None = None, dept_col: str | None = None,
              cat_col: str | None = None, cat_exact: bool = False) -> str:
    """The guide's selection filters (Section 7) for one table, as one boolean field."""
    parts = []
    if type_col:
        parts.append(f'([Parameters].[p_category_type] = "All" OR [{m.f(sheet, type_col)}] = '
                     f"[Parameters].[p_category_type])")
    if dept_col:
        parts.append(f'([Parameters].[p_department] = "All" OR [{m.f(sheet, dept_col)}] = [Parameters].[p_department])')
    if cat_col:
        exact = f"[{m.f(sheet, cat_col)}] = [Parameters].[p_category]"
        parts.append(exact if cat_exact else f'([Parameters].[p_category] = "All" OR {exact})')
    return m.add_calc(sheet, Calc(f"calc_selected_{name}", f"Selected ({name})", "boolean", " AND ".join(parts)))


def equals_param(m: Model, sheet: str, column: str, param: str, name: str) -> str:
    return m.add_calc(sheet, Calc(f"calc_{name}", f"{column} = {param}", "boolean",
                                  f"[{m.f(sheet, column)}] = [Parameters].[{param}]"))


def colour_field(m: Model, sheet: str | None, name: str, caption: str, formula: str, colours: dict[str, str]) -> str:
    calc = m.add_calc(sheet, Calc(f"calc_colour_{name}", caption, "string", formula))
    m.palettes[f"[none:{calc}:nk]"] = colours
    return calc


def keep_top(m: Model, s: Sheet, qualified: str, sheet: str, column: str, count: int) -> None:
    """Keep the `count` members of `qualified` with the largest `column`, within the sheet's selection."""
    s.keep_top(qualified, count, f"MAX([{m.f(sheet, column)}])")


def measure_colours(m: Model, pairs: list[tuple[str, str, str]]) -> None:
    """Labels and colours of measures shown through Measure Names: (qualified measure, label, colour)."""
    for q, label, colour in pairs:
        m.measure_names[q] = label
        m.palettes.setdefault("[:Measure Names]", {})[q] = colour


def sheet_box(name: str, size: int, show_title: bool = True, style: dict | None = None) -> Box:
    return Box("sheet", size, attrs={"name": name, "show-title": None if show_title else "false"},
               style=style or PAD)


def param_box(name: str, size: int) -> Box:
    return Box("param", size, attrs={"param": f"[Parameters].[{name}]"}, style=PAD)


def legend_box(sheet_name: str, qualified: str, size: int) -> Box:
    return Box("legend", size, attrs={"name": sheet_name, "param": qualified}, style=PAD)


def with_legend(name: str, colour: str, size: int, height: int | None = None) -> Box:
    """A chart with its colour legend in a strip underneath. In a column, size is the total height; in a row, size is
    the width and height the row's height."""
    tall = height or size
    return Box("vert", size, [sheet_box(name, tall - LEGEND_H), legend_box(name, colour, LEGEND_H)])


def text_box(size: int, text: str, bold: str | None = None, colour: str = SLATE, fontsize: str = "9",
             style: dict | None = None) -> Box:
    parts = []
    if bold:
        parts += [({"bold": "true", "fontcolor": NAVY, "fontsize": "11"}, bold), ({}, NEWLINE)]
    parts.append(({"fontcolor": colour, "fontsize": fontsize}, text))
    return Box("text", size, text=parts, style=style or PAD)


def footer_view(ctx: Context, key: str, sheet: str) -> View:
    m = ctx.models[key]
    s = Sheet(m, f"{'D' + key if key != 'M' else 'M'} Footer", sheet)
    note = s.raw("provisional_note", "Attribute", "nk")
    return View(s, title("Footer"), None, None,
                [Pane("Text", encodings=[("text", note)],
                      label=[({"fontcolor": SLATE, "fontsize": "9", "italic": "true"}, f"<{note}>")])])


def frame(key: str, page: Page) -> Box:
    nav = [Box("text", 420, text=[({"bold": "true", "fontcolor": WHITE, "fontsize": "13"}, page_name(key))],
               style={"background-color": NAVY, "padding": "8"})]
    for other in PAGE_KEYS:
        nav.append(Box("button", 140, button={"caption": SHORT[other], "target": window_uuid(page_name(other)),
                                              "background": TEAL if other == key else NAVY, "colour": WHITE},
                       style={"background-color": NAVY, "padding": "4"}))
    question = text_box(QUESTION_H, QUESTION[key], fontsize="10", style={"background-color": WHITE, "padding": "4"})
    footer = Box("vert", FOOTER_H, [sheet_box(page.footer, 28, show_title=False),
                                     text_box(36, FOOTER_TEXT + page.footer_extra, fontsize="8")])
    return Box("vert", page.height, [Box("horz", NAV_H, nav, style={"background-color": NAVY}), question,
                                     Box("vert", page.content_h, page.content), footer])


def kpi(label: list[tuple[dict, str]], encodings: list[str]) -> list[Pane]:
    return [Pane("Text", encodings=[("text", q) for q in encodings], label=label, align="center")]


def big(text: str) -> tuple[dict, str]:
    return {"bold": "true", "fontcolor": NAVY, "fontsize": "20"}, text


def small(text: str, size: str = "10") -> tuple[dict, str]:
    return {"fontcolor": SLATE, "fontsize": size}, text


# --------------------------------------------------------------------------
# Dashboard 1: Executive Overview
# --------------------------------------------------------------------------

def page_1(ctx: Context) -> Page:
    m, cfg = ctx.models["1"], ctx.cfg
    LIN, TR, ELSE, MON = "m_data_lineage", "d1_period_trends", "d3_active_elsewhere", "d1_monthly_trend"
    DEC, DEP, CON = "d1_spending_decomposition", "d1_department_contribution", "d1_concentration_curve"
    views: list[View] = []
    base_month = datetime.fromisoformat(str(cfg["analysis"]["real_dollar_base_month"])).strftime("%B %Y")
    names = f"[{m.ds}].[:Measure Names]"

    # KPI: records and people (analyzed beside audited raw)
    s = Sheet(m, "D1 KPI: records", LIN)
    group_rows(ctx, s)
    q = {}
    for key, stage, measure in (("raw_records", "audited raw", "records"),
                                ("raw_participants", "audited raw", "participants (survey respondents)"),
                                ("records", "analyzed", "records"), ("participants", "analyzed", "participants"),
                                ("months", "analyzed", "months")):
        formula = (f"IF [{m.f(LIN, 'stage')}] = {ctx.lit(m, LIN, 'stage', stage)} AND [{m.f(LIN, 'measure')}] = "
                   f"{ctx.lit(m, LIN, 'measure', measure)} THEN [{m.f(LIN, 'value')}] END")
        name = m.add_calc(LIN, Calc(f"calc_lineage_{key}", f"{stage}: {measure}", "real", formula, "measure",
                                    "quantitative", COUNT))
        q[key] = s.use(name, "Max", "qk")
    label = [big(f"<{q['records']}>"), small(" records analyzed"), ({}, NEWLINE),
             small(f"<{q['participants']}> participants · <{q['months']}> months"), ({}, NEWLINE),
             small(f"Audited raw: <{q['raw_records']}> records, <{q['raw_participants']}> participants", "8")]
    views.append(View(s, title("Records and people", label_line(m.by_sheet[LIN])), None, None,
                      kpi(label, list(q.values()))))

    # KPI: spending (calendar-year total row)
    s = Sheet(m, "D1 KPI: spending", TR)
    group_rows(ctx, s, "total")
    s.keep(s.raw("period_type"), ctx.lit(m, TR, "period_type", "calendar year"))
    for col in ("spending_nominal", "spending_real"):
        m.fmt(TR, col, **{"default-format": MONEY_M})
    nominal, real = s.raw("spending_nominal", "Attribute", "qk"), s.raw("spending_real", "Attribute", "qk")
    label = [big(f"<{nominal}>"), small(" spent (nominal)"), ({}, NEWLINE),
             small(f"<{real}> in {base_month} dollars (real)"), ({}, NEWLINE),
             small("All calendar years in the window (the last one to October)", "8")]
    views.append(View(s, title("Spending", label_line(m.by_sheet[TR])), None, None, kpi(label, [nominal, real])))

    # KPI: January-October change
    year = int(cfg["exploratory"]["decomposition_headline"][1])
    s = Sheet(m, "D1 KPI: change", TR)
    group_rows(ctx, s)
    s.keep(s.raw("period_type"), ctx.lit(m, TR, "period_type", "January-October"))
    m.fmt(TR, "year", role="dimension", type="ordinal")
    s.keep(s.raw("year", "None", "ok"), ctx.lit(m, TR, "year", year))
    for col in ("nominal_change_pct", "real_change_pct"):
        m.fmt(TR, col, **{"default-format": POINTS})
    nom, rea = s.raw("nominal_change_pct", "Attribute", "qk"), s.raw("real_change_pct", "Attribute", "qk")
    label = [big(f"<{nom}>"), small(" nominal"), ({}, NEWLINE), small(f"<{rea}> real"), ({}, NEWLINE),
             small(f"January–October {year} vs {year - 1}", "8")]
    views.append(View(s, title("January–October change", label_line(m.by_sheet[TR])), None, None,
                      kpi(label, [nom, rea])))

    # KPI: Headline 1 at the headline snapshot
    snapshot = analysis_snapshots(cfg)[-1]
    s = Sheet(m, "D1 KPI: Headline 1", ELSE)
    group_rows(ctx, s)
    at = m.add_calc(ELSE, Calc("calc_headline_snapshot_d1", "Headline snapshot", "boolean",
                               f"[{m.f(ELSE, 'snapshot_date')}] = #{snapshot}#"))
    s.keep(s.use(at), "true")
    shares = {}
    for col in ("flagged_account_share", "active_elsewhere_share_of_flagged", "active_overall_share"):
        m.fmt(ELSE, col, **{"default-format": RATE})
        shares[col] = s.raw(col, "Attribute", "qk")
    label = [big(f"<{shares['flagged_account_share']}>"), small(" of accounts flagged"), ({}, NEWLINE),
             small("by the 90-day category rule;"), ({}, NEWLINE),
             small(f"<{shares['active_elsewhere_share_of_flagged']}> of them active elsewhere"), ({}, NEWLINE),
             small(f"<{shares['active_overall_share']}> of all accounts active"), ({}, NEWLINE),
             small(f"Account level, {datetime.fromisoformat(snapshot).strftime('%B %Y')}. Inactivity is not churn.",
                   "8")]
    views.append(View(s, title("Headline 1", label_line(m.by_sheet[ELSE])), None, None,
                      kpi(label, list(shares.values()))))

    # Monthly trend: spending (nominal and real on a dual axis) and active accounts
    s = Sheet(m, "D1 Monthly spending", MON)
    group_rows(ctx, s)
    month = s.raw("month_start", "None", "qk")
    for col in ("spending_nominal", "spending_real"):
        m.fmt(MON, col, **{"default-format": MONEY})
    nominal, real = s.raw("spending_nominal", "Attribute", "qk"), s.raw("spending_real", "Attribute", "qk")
    measure_colours(m, [(nominal, "Nominal", GREY), (real, "Real", NAVY)])
    views.append(View(s, title("Monthly spending, nominal and real",
                               f"Real = {base_month} dollars (CPI-U). " + label_line(m.by_sheet[MON])),
                      f"({nominal} + {real})", month,
                      [Pane("Line", encodings=[("color", names)]),
                       Pane("Line", "1", nominal, encodings=[("color", names)]),
                       Pane("Line", "2", real, encodings=[("color", names)])],
                      [("axis", [axis_space(real, "rows", fold="true", synchronized="true"),
                                 axis_hidden(real, "rows"), axis_title(nominal, "rows", "Spending ($)"),
                                 axis_title(month, "cols", "")])]))
    s = Sheet(m, "D1 Monthly active accounts", MON)
    group_rows(ctx, s)
    month = s.raw("month_start", "None", "qk")
    m.fmt(MON, "active_accounts", **{"default-format": COUNT})
    active = s.raw("active_accounts", "Attribute", "qk")
    start = m.f(MON, "month_start")
    pandemic = colour_field(m, MON, "pandemic", "Pandemic year 1",
                            f'IF [{start}] >= #2020-03-01# AND [{start}] <= #2021-02-01# THEN '
                            f'"Pandemic yr 1" ELSE "Other months" END',
                            {"Pandemic yr 1": SLATE, "Other months": PALE})
    views.append(View(s, title("Active accounts per month", "Darker bars: pandemic year 1 (March 2020 – February "
                               "2021). " + label_line(m.by_sheet[MON])), active, month,
                      [Pane("Bar", encodings=[("color", s.use(pandemic))],
                            tooltip=[({}, f"<{month}>: <{active}> active accounts")])],
                      [("axis", [axis_title(active, "rows", "Active accounts"), axis_title(month, "cols", "")])]))

    # Decomposition
    s = Sheet(m, "D1 Decomposition", DEC)
    group_rows(ctx, s)
    s.keep(s.raw("is_headline"), ctx.lit(m, DEC, "is_headline", True))
    s.keep(s.use(equals_param(m, DEC, "basis", "p_basis", "basis_d1")), "true")
    factor = s.raw("factor")
    s.sort_by(factor, s.raw("factor_order", "Min", "qk"))
    m.fmt(DEC, "dollar_contribution", **{"default-format": MONEY})
    value = s.raw("dollar_contribution", "Attribute", "qk")
    sign = colour_field(m, DEC, "sign_d1", "Direction",
                        f'IF [{m.f(DEC, "dollar_contribution")}] >= 0 THEN "Increase" ELSE "Decrease" END',
                        {"Increase": TEAL, "Decrease": GREY})
    (comparison,) = {r["comparison"] for r in m.by_sheet[DEC].records if r["is_headline"]}
    views.append(View(s, title(f"What changed spending: {comparison}", "Dollar contribution of each factor; nominal "
                               "or real as chosen above; both record variants. " + label_line(m.by_sheet[DEC])),
                      f"({s.raw('variant')} / {factor})", value,
                      [Pane("Bar", encodings=[("color", s.use(sign)), ("text", value)], labels=True)],
                      [("axis", [axis_title(value, "cols", "Dollar contribution")])]))

    # Department contribution
    s = Sheet(m, "D1 Department contribution", DEP)
    group_rows(ctx, s)
    s.keep(s.use(equals_param(m, DEP, "year", "p_contribution_year", "year_d1")), "true")
    m.fmt(DEP, "department", caption="Department")        # the filter card's title
    department = s.raw("department")
    s.keep_all(department)
    m.fmt(DEP, "spending", **{"default-format": MONEY})
    m.fmt(DEP, "change_pct", **{"default-format": POINTS})
    m.fmt(DEP, "shoppers", **{"default-format": COUNT})
    spending = s.raw("spending", "Attribute", "qk")
    s.sort_by(department, s.raw("spending", "Max", "qk"), "DESC")
    change, shoppers = s.raw("change_pct", "Attribute", "qk"), s.raw("shoppers", "Attribute", "qk")
    total = m.add_calc(DEP, Calc("calc_year_shoppers_d1", "Shoppers in the year (total row)", "integer",
                                 f'{{ FIXED [{m.f(DEP, "year")}] : MAX(IF [{m.f(DEP, "row_type")}] = "total" THEN '
                                 f'[{m.f(DEP, "shoppers")}] END) }}', "measure", "quantitative", COUNT))
    year_total = s.use(total, "Attribute", "qk")
    navy = colour_field(m, None, "navy_d1", "Colour", '"navy"', {"navy": NAVY})
    tooltip = [({"bold": "true"}, f"<{department}>"), ({}, f": <{spending}>"), ({}, NEWLINE),
               ({}, f"Change vs the previous year: <{change}>"), ({}, NEWLINE),
               ({}, f"Shoppers: <{shoppers}> of <{year_total}> in the year (distinct accounts)")]
    views.append(View(s, title("Department contribution", "Spending by department in the contribution year chosen "
                               "above (the last year runs to October); label = change vs the previous year. "
                               + label_line(m.by_sheet[DEP])), department, spending,
                      [Pane("Bar", encodings=[("color", s.use(navy)), ("text", change), ("lod", shoppers),
                                              ("lod", year_total)], labels=True, tooltip=tooltip)],
                      [("axis", [axis_title(spending, "cols", "Spending")])]))

    # Concentration curve
    s = Sheet(m, "D1 Concentration curve", CON)
    group_rows(ctx, s)
    s.keep(s.raw("variant"), ctx.lit(m, CON, "variant", "original (real)"))
    m.fmt(CON, "account_decile", role="dimension", type="quantitative")
    m.fmt(CON, "cumulative_spending_share", **{"default-format": RATE})
    decile = s.raw("account_decile", "None", "qk")
    share = s.raw("cumulative_spending_share", "Attribute", "qk")
    years = sorted({v.year for v in m.by_sheet[CON].values["window_end"] if v})
    shades = [PALE, LIGHT_NAVY, SLATE, NAVY][-len(years):]
    window = colour_field(m, CON, "window_d1", "12 months ending",
                          f'"To Oct " + STR(YEAR([{m.f(CON, "window_end")}]))',
                          {f"To Oct {y}": c for y, c in zip(years, shades)})
    views.append(View(s, title("Spending concentration", "Cumulative share of real spending in the 12 months to "
                               "October of each year held by the top 10%, 20%, … of accounts (decile 1 = top 10%). " + label_line(m.by_sheet[CON])),
                      share, decile, [Pane("Line", encodings=[("color", s.use(window))], markers=True)],
                      [("axis", [axis_title(decile, "cols", "Account decile (1 = top 10%)"),
                                 axis_title(share, "rows", "Cumulative share of spending")])]))
    views.append(footer_view(ctx, "1", LIN))

    kpi_style = {"background-color": PANEL, "padding": "6"}
    content = [
        Box("horz", 160, [sheet_box(n, 350, show_title=False, style=kpi_style)
                          for n in ("D1 KPI: records", "D1 KPI: spending", "D1 KPI: change", "D1 KPI: Headline 1")]),
        Box("horz", 560, [Box("vert", 930, [with_legend("D1 Monthly spending", names, 334),
                                            with_legend("D1 Monthly active accounts", m.q(f"[none:{pandemic}:nk]"),
                                                        226)]),
                          Box("vert", 470, [param_box("p_basis", 56),
                                            with_legend("D1 Decomposition", m.q(f"[none:{sign}:nk]"), 504)])]),
        Box("horz", 750, [Box("vert", 640, [Box("horz", 56, [param_box("p_contribution_year", 320),
                                                             Box("filter", 320, attrs={
                                                                 "name": "D1 Department contribution",
                                                                 "param": department}, style=PAD)]),
                                            sheet_box("D1 Department contribution", 694)]),
                          Box("vert", 380, [sheet_box("D1 Concentration curve", 680),
                                            legend_box("D1 Concentration curve", m.q(f"[none:{window}:nk]"), 70)]),
                          Box("text", 380, text=findings_text(), style={"background-color": PANEL, "padding": "10"})]),
    ]
    return Page("1", views, content, "D1 Footer", params=["p_basis", "p_contribution_year"])


# --------------------------------------------------------------------------
# Dashboard 2: Customer Retention and Purchase Cycles
# --------------------------------------------------------------------------

def page_2(ctx: Context) -> Page:
    m = ctx.models["2"]
    HEAT, REP, KM, MED = "d2_cohort_heatmap", "d2_repeat_rates", "d2_kaplan_meier", "d2_time_to_second_purchase"
    CYC, COH = "d2_purchase_cycles", "d2_customer_cohorts"
    views: list[View] = []
    for sheet, column in ((REP, "group_name"), (KM, "group_name"), (MED, "group_name"), (CYC, "category")):
        alias_codes(m, sheet, column)

    def legend_field(name: str) -> str:
        return m.q(f"[none:calc_colour_{name}:nk]")

    # Retention heatmap
    s = Sheet(m, "D2 Retention heatmap", HEAT)
    group_rows(ctx, s)
    ctx.lit(m, HEAT, "group_name", "all panel categories")
    for t in TYPES:
        ctx.lit(m, HEAT, "group_name", f"type: {t}")
    group = m.add_calc(HEAT, Calc("calc_selected_heatmap_d2", "Selected group (heatmap)", "boolean",
                                  f'[{m.f(HEAT, "group_name")}] = IF [Parameters].[p_category_type] = "All" THEN '
                                  f'"all panel categories" ELSE "type: " + [Parameters].[p_category_type] END'))
    s.keep(s.use(group), "true")
    for col, caption in (("cohort_year", "Adoption cohort"), ("month_offset", "Months since adoption")):
        m.fmt(HEAT, col, role="dimension", type="ordinal", caption=caption)
    m.fmt(HEAT, "retention_rate", **{"default-format": RATE})
    cohort, offset = s.raw("cohort_year", "None", "ok"), s.raw("month_offset", "None", "ok")
    rate = s.raw("retention_rate", "Attribute", "qk")
    blank = m.add_calc(HEAT, Calc("calc_blank_reason_d2", "Why blank", "string",
                                  f'IF [{m.f(HEAT, "is_unobservable")}] THEN "Not yet observable (follow-up ends '
                                  f'October 2022)" ELSEIF ISNULL([{m.f(HEAT, "retention_rate")}]) THEN "Withheld: '
                                  f'fewer than 30 accounts" ELSE "" END'))
    reason = s.use(blank, "Attribute", "nk")
    heat_tip = [({"bold": "true"}, f"Cohort <{cohort}>, month <{offset}>"), ({}, f": <{rate}> retained"),
                ({}, NEWLINE), ({"fontcolor": SLATE}, f"<{reason}>")]
    views.append(View(s, title("Cohort retention by month since adoption", "Share of each adoption cohort buying "
                               "again, by months since adoption. Blank cells are not yet observable (follow-up ends "
                               "October 2022) or withheld: blank is not zero.", label_line(m.by_sheet[HEAT])),
                      cohort, offset, [Pane("Square", encodings=[("color", rate), ("lod", reason)],
                                            tooltip=heat_tip)],
                      [("mark", [colour_range(rate, [PANEL, NAVY])]), header_width(cohort, 120)]))

    # Repeat-rate curves
    s = Sheet(m, "D2 Repeat-rate curves", REP)
    group_rows(ctx, s)
    f = {c: m.f(REP, c) for c in ("scope", "group_name", "department", "category_type")}
    ctx.lit(m, REP, "scope", "category")
    ctx.lit(m, REP, "scope", "category type")
    type_ok = f'([Parameters].[p_category_type] = "All" OR [{f["category_type"]}] = [Parameters].[p_category_type])'
    shown = m.add_calc(REP, Calc("calc_selected_repeat_d2", "Selected (repeat curves)", "boolean",
                                 f'IF [Parameters].[p_category] <> "All" THEN [{f["scope"]}] = "category" AND '
                                 f'[{f["group_name"]}] = [Parameters].[p_category] '
                                 f'ELSEIF [Parameters].[p_department] <> "All" THEN [{f["scope"]}] = "category" AND '
                                 f'[{f["department"]}] = [Parameters].[p_department] AND {type_ok} '
                                 f'ELSE [{f["scope"]}] = "category type" AND ([Parameters].[p_category_type] = "All" '
                                 f'OR [{f["group_name"]}] = [Parameters].[p_category_type]) END'))
    s.keep(s.use(shown), "true")
    colour = colour_field(m, REP, "type_repeat_d2", "Category type",
                          f'IF [{f["scope"]}] = "category type" THEN [{f["group_name"]}] ELSE [{f["category_type"]}] END',
                          TYPE_COLOURS)
    m.fmt(REP, "horizon_days", role="dimension", type="quantitative")
    m.fmt(REP, "repeat_rate", **{"default-format": RATE})
    horizon, rate = s.raw("horizon_days", "None", "qk"), s.raw("repeat_rate", "Attribute", "qk")
    views.append(View(s, title("Repeat-rate curves", "Share of adopters buying again within 30–365 days: category "
                               "types, or the categories of the selected department or category. Colour = type; "
                               "withheld points are gaps.", label_line(m.by_sheet[REP])), rate, horizon,
                      [Pane("Line", encodings=[("color", s.use(colour)), ("lod", s.raw("group_name"))], markers=True)],
                      [("axis", [axis_title(horizon, "cols", "Days after adoption"),
                                 axis_title(rate, "rows", "Repeat rate")])]))

    # Kaplan-Meier curves and median labels
    def km_selection(sheet: str, name: str) -> str:
        g, t_, d_ = (m.f(sheet, c) for c in ("group_name", "category_type", "department"))
        return m.add_calc(sheet, Calc(
            f"calc_selected_{name}", f"Selected ({name})", "boolean",
            f'[{g}] = "all panel categories" OR (([Parameters].[p_category_type] = "All" OR [{t_}] = '
            f'[Parameters].[p_category_type]) AND ([Parameters].[p_department] = "All" OR [{d_}] = '
            f'[Parameters].[p_department]) AND ([Parameters].[p_category] = "All" OR [{g}] = '
            f"[Parameters].[p_category]))"))

    ctx.lit(m, KM, "group_name", "all panel categories")
    s = Sheet(m, "D2 Kaplan-Meier curves", KM)
    group_rows(ctx, s)
    s.keep(s.use(km_selection(KM, "km_d2")), "true")
    colour = colour_field(m, KM, "type_km_d2", "Category type",
                          f'IFNULL([{m.f(KM, "category_type")}], "All categories")',
                          {**TYPE_COLOURS, "All categories": SLATE})
    m.fmt(KM, "day", role="dimension", type="quantitative")
    m.fmt(KM, "repeat_probability", **{"default-format": RATE})
    day, prob = s.raw("day", "None", "qk"), s.raw("repeat_probability", "Attribute", "qk")
    views.append(View(s, title("Time to the second purchase (Kaplan–Meier)", "Probability of a second purchase in the "
                               "category by days since the first; featured categories and all panel categories. Lines "
                               "stop where fewer than 30 are at risk.", label_line(m.by_sheet[KM])), prob, day,
                      [Pane("Line", encodings=[("color", s.use(colour)), ("lod", s.raw("group_name"))])],
                      [("axis", [axis_title(day, "cols", "Days since the first purchase"),
                                 axis_title(prob, "rows", "Repeat probability")])]))
    s = Sheet(m, "D2 Kaplan-Meier medians", MED)
    group_rows(ctx, s)
    s.keep(s.use(km_selection(MED, "km_median_d2")), "true")
    group = s.raw("group_name")
    days = f"[{m.f(MED, 'km_median_days')}]"
    median_text = m.add_calc(MED, Calc("calc_km_median_text_d2", "Median days to a second purchase", "string",
                                       f'IF ISNULL({days}) THEN "Not reached" '
                                       f'ELSE STR(INT(ROUND({days}, 0))) + " days" END'))
    median = s.use(median_text, "Attribute", "nk")
    order = m.add_calc(MED, Calc("calc_km_median_order_d2", "Median order (not reached last)", "real",
                                 f"IFNULL({days}, 100000)", "measure", "quantitative"))
    s.sort_by(group, s.use(order, "Min", "qk"))
    views.append(View(s, title("Median days to a second purchase", "Not reached: the estimated chance of a second "
                               "purchase stays below 50% over the observed follow-up.", label_line(m.by_sheet[MED])), group, None,
                      [Pane("Text", encodings=[("text", median)],
                            label=[({"fontcolor": NAVY, "fontsize": "9"}, f"<{median}>")])],
                      [("worksheet", [fmt("display-field-labels", "false", scope="rows")])]))

    # Purchase-cycle distributions: 25th-75th percentile bar, line at the median, top 25 by repeat customers
    s = Sheet(m, "D2 Purchase cycles", CYC)
    group_rows(ctx, s)
    s.keep(s.raw("scope"), ctx.lit(m, CYC, "scope", "category"))
    s.keep(s.use(selection(m, CYC, "cycles_d2", "category_type", "department", "category")), "true")
    category = s.raw("category")
    s.sort_by(category, s.raw("repeat_customers", "Max", "qk"), "DESC")
    keep_top(m, s, category, CYC, "repeat_customers", 25)
    for col in ("interval_p25", "interval_median", "interval_p75"):
        m.fmt(CYC, col, **{"default-format": DAYS})
    p25, median = s.raw("interval_p25", "Attribute", "qk"), s.raw("interval_median", "Attribute", "qk")
    width = m.add_calc(CYC, Calc("calc_iqr_d2", "Interquartile range (days)", "real",
                                 f"[{m.f(CYC, 'interval_p75')}] - [{m.f(CYC, 'interval_p25')}]", "measure",
                                 "quantitative", DAYS))
    colour = colour_field(m, CYC, "type_cycles_d2", "Category type", f"[{m.f(CYC, 'category_type')}]", TYPE_COLOURS)
    line = {"axis-column": p25, "enable-instant-analytics": "false", "formula": "average", "id": "refline0",
            "label-type": "none", "scope": "per-cell", "value-column": median, "z-order": "1"}
    views.append(View(s, title("Purchase-cycle distributions", "Days between purchases: bar from the 25th to the 75th "
                               "percentile, line at the median; the 25 categories with the most repeat customers in "
                               "the selection.", label_line(m.by_sheet[CYC])), category, p25,
                      [Pane("GanttBar", encodings=[("color", s.use(colour)),
                                                   ("size", s.use(width, "Attribute", "qk")), ("lod", median),
                                                   ("lod", s.raw("repeat_customers", "Attribute", "qk"))],
                            reference_lines=[line])],
                      [("axis", [axis_title(p25, "cols", "Days between purchases")]),
                       ("refline", [N("format", {"attr": "stroke-color", "id": "refline0", "value": NAVY})])]))

    # Annual customer cohorts
    s = Sheet(m, "D2 Customer cohorts", COH)
    group_rows(ctx, s)
    m.fmt(COH, "month_offset", role="dimension", type="quantitative")
    m.fmt(COH, "retention_rate", **{"default-format": RATE})
    offset, rate = s.raw("month_offset", "None", "qk"), s.raw("retention_rate", "Attribute", "qk")
    cohorts = sorted({r["cohort_year"]: r["is_left_censored"] for r in m.by_sheet[COH].records
                      if r["cohort_year"] is not None}.items())
    shades = [GREY, LIGHT_NAVY, TEAL, NAVY, SLATE]
    colour = colour_field(m, COH, "cohort_d2", "Cohort",
                          f'STR([{m.f(COH, "cohort_year")}]) + IF [{m.f(COH, "is_left_censored")}] THEN '
                          f'" (partial)" ELSE "" END',
                          {f"{y}{' (partial)' if lc else ''}": c for (y, lc), c in zip(cohorts, shades)})
    views.append(View(s, title("Annual customer cohorts (supplementary)", "Share of each first-purchase-year cohort "
                               "buying in each month since its first purchase. 2018 is left-censored (partial); the 2022 cohort "
                               "is withheld and the 2021 cohort's counts are withheld (its rates show).",
                               label_line(m.by_sheet[COH])), rate, offset,
                      [Pane("Line", encodings=[("color", s.use(colour))])],
                      [("axis", [axis_title(offset, "cols", "Months since the first purchase"),
                                 axis_title(rate, "rows", "Active share")])]))
    views.append(footer_view(ctx, "2", HEAT))

    content = [
        Box("horz", 60, [param_box("p_category_type", 350), param_box("p_department", 350),
                         param_box("p_category", 350),
                         text_box(350, "Type, department and category filter the repeat, Kaplan–Meier and cycle "
                                  "charts; the type also picks the heatmap group. Blank is not zero.")]),
        sheet_box("D2 Retention heatmap", 250),
        Box("horz", 380, [with_legend("D2 Repeat-rate curves", legend_field("type_repeat_d2"), 700, 380),
                          with_legend("D2 Kaplan-Meier curves", legend_field("type_km_d2"), 700, 380)]),
        Box("horz", 540, [sheet_box("D2 Kaplan-Meier medians", 400),
                          with_legend("D2 Purchase cycles", legend_field("type_cycles_d2"), 1000, 540)]),
        Box("vert", 240, [sheet_box("D2 Customer cohorts", 206),
                          legend_box("D2 Customer cohorts", legend_field("cohort_d2"), 34)]),
    ]
    return Page("2", views, content, "D2 Footer", params=["p_category_type", "p_department", "p_category"])


# --------------------------------------------------------------------------
# Dashboard 3: Churn and Inactivity Diagnostics
# --------------------------------------------------------------------------

def page_3(ctx: Context) -> Page:
    m = ctx.models["3"]
    ELSE, THR, OWN = "d3_active_elsewhere", "d3_inactivity_thresholds", "d3_overdue_rules"
    MAT, REB, CUR = "d3_overdue_rules_matched", "d3_same_product_returns", "d4_return_curves"
    views: list[View] = []
    snap = {sheet: equals_param(m, sheet, "snapshot_date", "p_snapshot", f"snapshot_selected_{sheet}")
            for sheet in (ELSE, THR, OWN, MAT, REB)}
    c = m.f(CUR, "snapshot")
    ctx.lit(m, CUR, "snapshot", "pooled")
    snap[CUR] = m.add_calc(CUR, Calc(f"calc_snapshot_selected_{CUR}", f"Snapshot selected ({CUR})", "boolean",
                                     f'[{c}] <> "pooled" AND DATE([{c}]) = [Parameters].[p_snapshot]'))

    def base(name: str, sheet: str) -> Sheet:
        s = Sheet(m, name, sheet)
        group_rows(ctx, s)
        s.keep(s.use(snap[sheet]), "true")
        return s

    # Headline 1 band
    t = m.by_sheet[ELSE]
    for col in ("flagged_account_share", "active_elsewhere_share_of_flagged", "active_overall_share"):
        m.fmt(ELSE, col, **{"default-format": RATE})
    for col in ("eligible_accounts", "accounts_with_inactive_category", "accounts_inactive_category_active_elsewhere",
                "accounts_active_recently", "eligible_relationships", "inactive_relationships"):
        m.fmt(ELSE, col, **{"default-format": COUNT})
    for name, share, text, part, whole, unit in (
            ("D3 Headline: flagged", "flagged_account_share",
             "of eligible accounts have a category with no purchase in 90 days", "accounts_with_inactive_category",
             "eligible_accounts", "accounts flagged"),
            ("D3 Headline: active elsewhere", "active_elsewhere_share_of_flagged",
             "of flagged accounts still bought something in the last 90 days",
             "accounts_inactive_category_active_elsewhere", "accounts_with_inactive_category", "flagged accounts"),
            ("D3 Headline: active overall", "active_overall_share",
             "of all eligible accounts bought something in the last 90 days", "accounts_active_recently",
             "eligible_accounts", "eligible accounts")):
        s = base(name, ELSE)
        q_share, q_part, q_whole = (s.raw(x, "Attribute", "qk") for x in (share, part, whole))
        q_rel, q_inactive = (s.raw(x, "Attribute", "qk") for x in ("eligible_relationships", "inactive_relationships"))
        label = [({"bold": "true", "fontcolor": NAVY, "fontsize": "26"}, f"<{q_share}>"), ({}, NEWLINE),
                 small(text), ({}, NEWLINE), small(f"<{q_part}> of <{q_whole}> {unit}", "9")]
        tooltip = [({"fontcolor": SLATE}, "Account level. Context, relationship level (account × category): "),
                   ({"bold": "true"}, f"<{q_inactive}>"), ({}, " of "), ({"bold": "true"}, f"<{q_rel}>"),
                   ({}, " eligible relationships inactive for 90+ days.")]
        views.append(View(s, title(name[3:], label_line(t)), None, None,
                          [Pane("Text", encodings=[("text", q_share), ("text", q_part), ("text", q_whole),
                                                   ("lod", q_rel), ("lod", q_inactive)], label=label,
                                tooltip=tooltip, align="center")]))

    # Threshold views and the value strip
    t = m.by_sheet[THR]
    rate_cols = ("precision", "recall", "prevalence")
    for col in rate_cols:
        m.fmt(THR, col, **{"default-format": RATE})
    m.fmt(THR, "threshold_days", role="dimension", type="quantitative")
    level_colour = colour_field(m, THR, "level_d3", "Level", f"[{m.f(THR, 'level')}]",
                                {"account": NAVY, "relationship": TEAL})
    export = next(e for e in exports(ctx.cfg) if e.name == THR)
    s = base("D3 Threshold views", THR)
    rates = [s.raw(r, "Attribute", "qk") for r in rate_cols]
    threshold = s.raw("threshold_days", "None", "qk")
    level = s.use(level_colour)
    line = {"axis-column": threshold, "enable-instant-analytics": "false", "formula": "average", "id": "refline0",
            "label": "Selected: <Value> days", "label-type": "custom", "scope": "per-table",
            "value-column": s.param("p_threshold"), "z-order": "1"}
    panes = [Pane("Line", encodings=[("color", level)], reference_lines=[line], markers=True)]
    panes += [Pane("Line", str(i + 1), q, encodings=[("color", level)], markers=True) for i, q in enumerate(rates)]
    views.append(View(s, title(export.title, "Precision: share of flagged that did not return. Recall: share of "
                               "non-returners flagged. Prevalence: non-returners ÷ eligible. An inactivity flag is not "
                               "churn.", label_line(t, f" for relationship rows. {export.note}")),
                      f"({' + '.join(rates)})", threshold, panes,
                      [("axis", [axis_title(threshold, "cols", "Inactivity threshold (days); a marker at each tested "
                                                               "threshold")]
                        + [axis_title(q, "rows", r.capitalize()) for q, r in zip(rates, rate_cols)]),
                       ("refline", [N("format", {"attr": "stroke-color", "id": "refline0", "value": ORANGE}),
                                    N("format", {"attr": "color", "id": "refline0", "value": ORANGE}),
                                    N("format", {"attr": "text-format", "id": "refline0", "value": "n#,##0"})])]))
    s = base("D3 Threshold values", THR)
    s.keep(s.use(equals_param(m, THR, "threshold_days", "p_threshold", "threshold_selected_d3")), "true")
    rates = [s.raw(r, "Attribute", "qk") for r in rate_cols]
    s.measures(rates)
    for q, r in zip(rates, rate_cols):
        m.measure_names[q] = r.capitalize()
    views.append(View(s, param_title("Values at the selected threshold: ", s.param("p_threshold"), "",
                                     "Account vs relationship (account × category). "
                                     + label_line(t, " for relationship rows")),
                      s.use(level_colour), f"[{m.ds}].[:Measure Names]",
                      [Pane("Text", encodings=[("text", f"[{m.ds}].[Multiple Values]")])]))

    # Overdue rules (lighter bars in-sample)
    in_sample, out_sample = "In-sample", "Out-of-sample"
    for name, sheet, measure, sort_column, heading, text, axis in (
            ("D3 Overdue rules: own volume", OWN, "precision", "rule_sort", "Overdue rules at their own volume",
             "Precision (share of flagged relationships that did not return) with each rule flagging as many as it "
             "chooses. Rule 2 has one bar per fixed threshold.", "Precision"),
            ("D3 Overdue rules: 90-day volume", MAT, "precision_at_90_day_volume", "rule_order",
             "Ranking rules at the 90-day volume", "Expected precision when every rule flags as many relationships as "
             "the 90-day rule (ties shared).", "Expected precision")):
        s = base(name, sheet)
        m.fmt(sheet, measure, **{"default-format": RATE})
        rule, value = s.raw("rule"), s.raw(measure, "Attribute", "qk")
        s.sort_by(rule, s.raw(sort_column, "Min", "qk"))
        colour = colour_field(m, sheet, f"in_sample_{sheet}", "In-sample",
                              f'IF [{m.f(sheet, "is_in_sample")}] THEN "{in_sample}" ELSE "{out_sample}" END',
                              {out_sample: NAVY, in_sample: LIGHT_NAVY})
        views.append(View(s, title(heading, text + " Lighter bars: in-sample (thresholds chosen on this snapshot).",
                                   label_line(m.by_sheet[sheet])), rule, value,
                          [Pane("Bar", encodings=[("color", s.use(colour)), ("text", value),
                                                  ("lod", s.raw("rule_order", "Attribute", "qk"))], labels=True)],
                          [("axis", [axis_title(value, "cols", axis)]),
                           ("header", [fmt("width", "370" if sheet == OWN else "230", field=rule)]),
                           ("worksheet", [fmt("display-field-labels", "false", scope="rows")])]))

    # What returners rebuy
    s = base("D3 What returners rebuy", REB)
    total_col = m.f(REB, "returners_complete_ids")
    m.fmt(REB, "returners_complete_ids", **{"default-format": COUNT})
    shares = []
    for (column, caption), colour in zip((("identical_only", "Before only"), ("mixed", "Both"),
                                          ("different_only", "New only")), (NAVY, TEAL, GREY)):
        calc = m.add_calc(REB, Calc(f"calc_share_{column}", caption, "real",
                                    f"IF [{total_col}] > 0 THEN [{m.f(REB, column)}] / [{total_col}] END", "measure",
                                    "quantitative", RATE))
        shares.append(s.use(calc, "Attribute", "qk"))
        measure_colours(m, [(shares[-1], caption, colour)])
    s.measures(shares)
    total = s.raw("returners_complete_ids", "Attribute", "qk")
    names, values = f"[{m.ds}].[:Measure Names]", f"[{m.ds}].[Multiple Values]"
    tooltip = [({}, f"<{names}>: "), ({"bold": "true"}, f"<{values}>"), ({}, NEWLINE),
               ({"fontcolor": SLATE}, f"of <{total}> returning relationships with complete product IDs")]
    views.append(View(s, title("What returning shoppers rebuy", "Returning relationships with complete product IDs: "
                               "only products bought before (before only), both, or only new products (new only).",
                               label_line(m.by_sheet[REB])), names, values,
                      [Pane("Bar", encodings=[("color", names), ("text", values), ("lod", total)],
                            labels=True, tooltip=tooltip)],
                      [("axis", [axis_hidden(values, "cols")]), NO_ROW_LABELS]))

    # Return curves by category type
    s = base("D3 Return curves by type", CUR)
    s.keep(s.raw("series_kind"), ctx.lit(m, CUR, "series_kind", "category type"))
    type_sel = m.add_calc(CUR, Calc("calc_type_selected_d3", "Category type selected", "boolean",
                                    f'[Parameters].[p_category_type] = "All" OR [{m.f(CUR, "series")}] = '
                                    f"[Parameters].[p_category_type]"))
    s.keep(s.use(type_sel), "true")
    m.fmt(CUR, "recency_bucket_start", role="dimension", type="quantitative")
    m.fmt(CUR, "return_rate", **{"default-format": RATE})
    band, rate = s.raw("recency_bucket_start", "None", "qk"), s.raw("return_rate", "Attribute", "qk")
    type_colour = colour_field(m, CUR, "type_d3", "Category type", f"[{m.f(CUR, 'series')}]", TYPE_COLOURS)
    views.append(View(s, title("Return probability by days since the last purchase", "Share of relationships "
                               "returning within 12 months, by category type, in 30-day bands of days since the last "
                               "purchase in the category. Withheld bands (fewer than 30 accounts) are gaps.",
                               label_line(m.by_sheet[CUR])), rate, band,
                      [Pane("Line", encodings=[("color", s.use(type_colour))], markers=True)],
                      [("axis", [axis_title(band, "cols", "Days since the last purchase in the category (30-day bands)"),
                                 axis_title(rate, "rows", "Return rate")])]))
    views.append(footer_view(ctx, "3", ELSE))

    kpi_style = {"background-color": PANEL, "padding": "6"}
    names = f"[{m.ds}].[:Measure Names]"
    content = [
        Box("horz", 160, [text_box(290, "The 90-day category rule flags almost every account, and most flagged "
                                   "accounts are still buying in other categories, about as often as accounts "
                                   "overall.", bold="Headline 1 (account level)", fontsize="10",
                                   style={"background-color": PANEL, "padding": "10"})]
              + [sheet_box(n, 370, show_title=False, style=kpi_style)
                 for n in ("D3 Headline: flagged", "D3 Headline: active elsewhere", "D3 Headline: active overall")]),
        Box("horz", 520, [Box("vert", 420, [param_box("p_snapshot", 56), param_box("p_threshold", 56),
                                            sheet_box("D3 Threshold values", 368),
                                            legend_box("D3 Threshold views", m.q(f"[none:{level_colour}:nk]"), 40)]),
                          sheet_box("D3 Threshold views", 980)]),
        # wide enough for the longest rule names on one line
        Box("horz", 480, [Box("vert", 560, [sheet_box("D3 Overdue rules: own volume", 446),
                                            legend_box("D3 Overdue rules: own volume",
                                                       m.q("[none:calc_colour_in_sample_d3_overdue_rules:nk]"), 34)]),
                          Box("vert", 440, [sheet_box("D3 Overdue rules: 90-day volume", 446),
                                            legend_box("D3 Overdue rules: 90-day volume",
                                                       m.q("[none:calc_colour_in_sample_d3_overdue_rules_matched:nk]"),
                                                       34)]),
                          Box("vert", 400, [sheet_box("D3 What returners rebuy", 446),
                                            legend_box("D3 What returners rebuy", names, 34)])]),
        Box("horz", 310, [sheet_box("D3 Return curves by type", 1120),
                          Box("vert", 280, [param_box("p_category_type", 56),
                                            legend_box("D3 Return curves by type", m.q(f"[none:{type_colour}:nk]"),
                                                       254)])]),
    ]
    return Page("3", views, content, "D3 Footer", params=["p_snapshot", "p_threshold", "p_category_type"])


# --------------------------------------------------------------------------
# Dashboard 4: Seasonality and Demand Planning
# --------------------------------------------------------------------------

def page_4(ctx: Context) -> Page:
    m, cfg = ctx.models["4"], ctx.cfg
    MOY, CM, PROF, CUR = "d4_category_month_of_year", "d4_category_month", "d4_category_profile", "d4_return_curves"
    HOL, FM, ACC, TC, FC = ("d4_holiday_cohorts", "d4_forecast_monthly", "d4_forecast_accuracy",
                            "d4_forecast_type_choice", "d4_forecast_category")
    views: list[View] = []
    names, values = f"[{m.ds}].[:Measure Names]", f"[{m.ds}].[Multiple Values]"
    for sheet in (MOY, CM, PROF, HOL, FC):
        alias_codes(m, sheet, "category")

    # Seasonality by month of year: the 25 most seasonal categories in the selection
    s = Sheet(m, "D4 Seasonality by month of year", MOY)
    group_rows(ctx, s)
    s.keep(s.use(selection(m, MOY, "moy_d4", "category_type", "department", "category")), "true")
    category = s.raw("category")
    s.sort_by(category, s.raw("panel_adjusted_index", "Max", "qk"), "DESC")
    keep_top(m, s, category, MOY, "panel_adjusted_index", 25)
    m.fmt(MOY, "month", role="dimension", type="ordinal")
    m.fmt(MOY, "monthly_index", **{"default-format": INDEX2})
    month, index = s.raw("month", "None", "ok"), s.raw("monthly_index", "Attribute", "qk")
    views.append(View(s, title("Seasonality by month of year", "Monthly index (1 = an average month) for the 25 most "
                               "seasonal categories in the selection; purple above 1, teal below.", label_line(m.by_sheet[MOY])), category, month,
                      [Pane("Square", encodings=[("color", index)])],
                      [("mark", [colour_range(index, [TEAL, WHITE, PURPLE], diverging=True, center="1.0")]),
                       header_width(category, 140), NO_ROW_LABELS]))

    # Calendar months of the selected year
    s = Sheet(m, "D4 Calendar months", CM)
    group_rows(ctx, s)
    s.keep(s.use(equals_param(m, CM, "year", "p_year", "year_d4")), "true")
    s.keep(s.use(selection(m, CM, "calendar_d4", "category_type", "department", "category")), "true")
    category = s.raw("category")
    s.sort_by(category, s.raw("purchase_days", "Sum", "qk"), "DESC")
    keep_top(m, s, category, CM, "purchase_days", 25)
    m.fmt(CM, "month", role="dimension", type="ordinal")
    m.fmt(CM, "purchase_days", **{"default-format": COUNT})
    month, days = s.raw("month", "None", "ok"), s.raw("purchase_days", "Attribute", "qk")
    m.fmt(CM, "shoppers", **{"default-format": COUNT})
    shoppers = s.raw("shoppers", "Attribute", "qk")
    cm_tip = [({"bold": "true"}, f"<{category}>, month <{month}>"), ({}, NEWLINE),
              ({}, f"<{days}> purchase-days by <{shoppers}> shoppers (blank: withheld, fewer than 30 accounts)")]
    views.append(View(s, param_title("Calendar months of ", s.param("p_year"), "", "Purchase-days by category and "
                                     "month for the 25 largest categories; about half the cells are withheld (fewer "
                                     "than 30 accounts) and show blank. " + label_line(m.by_sheet[CM])),
                      category, month, [Pane("Square", encodings=[("color", days), ("lod", shoppers)],
                                              tooltip=cm_tip)],
                      [("mark", [colour_range(days, [PANEL, NAVY])]), header_width(category, 140),
                       ("worksheet", [fmt("display-field-labels", "false", scope="rows"),
                                      fmt("display-field-labels", "false", scope="cols")])]))

    # Cycle vs seasonality scatter (log x), lines at index 1 and the primary threshold
    s = Sheet(m, "D4 Cycle vs seasonality", PROF)
    group_rows(ctx, s)
    s.keep(s.use(selection(m, PROF, "profile_d4", "category_type", "department", "category")), "true")
    m.fmt(PROF, "interval_median", **{"default-format": DAYS})
    m.fmt(PROF, "panel_adjusted_index", **{"default-format": INDEX2})
    m.fmt(PROF, "category_shoppers", **{"default-format": COUNT})
    x, y = s.raw("interval_median", "Attribute", "qk"), s.raw("panel_adjusted_index", "Attribute", "qk")
    days = int(cfg["inactivity"]["primary_threshold_days"])
    # constants tied to this table (a field naming no table is left out of the related-table query plan)
    one = m.add_calc(PROF, Calc("calc_index_one", "Average month (index 1)", "real",
                                f"1 + 0 * [{m.f(PROF, 'interval_median')}]", "measure", "quantitative"))
    threshold = m.add_calc(PROF, Calc("calc_threshold_days", f"{days} days", "real",
                                      f"{days} + 0 * [{m.f(PROF, 'panel_adjusted_index')}]", "measure",
                                      "quantitative"))
    q_one, q_threshold = s.use(one, "Attribute", "qk"), s.use(threshold, "Attribute", "qk")
    colour = colour_field(m, PROF, "type_profile_d4", "Category type", f"[{m.f(PROF, 'category_type')}]",
                          TYPE_COLOURS)
    # The 90-day line is a reference line on the x axis. A reference line on the y axis was kept by Tableau but not
    # drawn, so index 1 is a thin line on a synchronized second y axis (the dual-axis form of Dashboards 1 and 6).
    lines = [{"axis-column": x, "enable-instant-analytics": "false", "formula": "average", "id": "refline0",
              "label-type": "none", "scope": "per-table", "value-column": q_threshold, "z-order": "1"}]
    slate = colour_field(m, PROF, "index_line_d4", "Index 1", '"index 1"', {"index 1": SLATE})
    views.append(View(s, title("Purchase cycle vs seasonality", f"Each dot is a category: median days between "
                               f"purchases (log scale) against the panel-adjusted seasonal index; lines at index 1 and "
                               f"{days} days. Categories with too few repeat customers drop out.",
                               label_line(m.by_sheet[PROF])), f"({y} + {q_one})", x,
                      [Pane("Circle", encodings=[("color", s.use(colour)), ("lod", s.raw("category"))],
                            reference_lines=lines),
                       Pane("Circle", "1", y, encodings=[("color", s.use(colour)),
                                                         ("size", s.raw("category_shoppers", "Attribute", "qk")),
                                                         ("lod", s.raw("category")), ("lod", q_threshold)],
                            reference_lines=lines),
                       Pane("Line", "2", q_one, encodings=[("color", s.use(slate)), ("lod", s.raw("category"))])],
                      [("axis", [axis_space(x, "cols", scale="log"),
                                 axis_space(q_one, "rows", fold="true", synchronized="true"), axis_hidden(q_one, "rows"),
                                 axis_title(x, "cols", "Median days between purchases (log scale)"),
                                 axis_title(y, "rows", "Seasonal index")]),
                       ("refline", [N("format", {"attr": "stroke-color", "id": "refline0", "value": SLATE})])]))

    # Signature curves (pooled)
    s = Sheet(m, "D4 Signature curves", CUR)
    group_rows(ctx, s)
    s.keep(s.raw("snapshot"), ctx.lit(m, CUR, "snapshot", "pooled"))
    for series in ("CALENDAR", "HANGING_ORNAMENT"):
        ctx.lit(m, CUR, "series", series)
    m.fmt(CUR, "recency_bucket_start", role="dimension", type="quantitative")
    m.fmt(CUR, "return_rate", **{"default-format": RATE})
    band, rate = s.raw("recency_bucket_start", "None", "qk"), s.raw("return_rate", "Attribute", "qk")
    series = m.f(CUR, "series")
    colour = colour_field(m, CUR, "series_d4", "Curve",
                          f'CASE [{series}] WHEN "CALENDAR" THEN "{display_name("CALENDAR")}" WHEN "HANGING_ORNAMENT" '
                          f'THEN "Ornament" ELSE [{series}] END',
                          {**TYPE_COLOURS, display_name("CALENDAR"): BROWN, "Ornament": GREEN})
    kind = s.raw("series_kind")
    curve = s.use(colour)
    sig_tip = [({"bold": "true"}, f"<{curve}>"), ({}, f" (<{kind}>), <{band}>+ days: <{rate}> returned")]
    views.append(View(s, title("Signature return curves (pooled snapshots)", "Share returning within 12 months by days "
                               "since the last purchase: the four category types and the calendar and hanging-ornament "
                               "curves. Calendar buyers come back a year later, so a 90-day rule mislabels them.",
                               label_line(m.by_sheet[CUR])), rate, band,
                      [Pane("Line", encodings=[("color", curve), ("lod", kind)], markers=True, tooltip=sig_tip)],
                      [("axis", [axis_title(band, "cols", "Days since the last purchase (30-day bands)"),
                                 axis_title(rate, "rows", "Return rate")])]))

    # Holiday cohorts: two rates side by side, the 20 largest categories
    s = Sheet(m, "D4 Holiday cohorts", HOL)
    group_rows(ctx, s)
    s.keep(s.use(equals_param(m, HOL, "cohort", "p_cohort", "cohort_d4")), "true")
    s.keep(s.use(selection(m, HOL, "holiday_d4", "category_type", "department", "category")), "true")
    category = s.raw("category")
    s.sort_by(category, s.raw("eligible", "Max", "qk"), "DESC")
    keep_top(m, s, category, HOL, "eligible", 15)
    for col in ("next_holiday_rate", "jan_oct_rate"):
        m.fmt(HOL, col, **{"default-format": RATE})
    m.fmt(HOL, "eligible", **{"default-format": COUNT})
    nxt, jo = s.raw("next_holiday_rate", "Attribute", "qk"), s.raw("jan_oct_rate", "Attribute", "qk")
    measure_colours(m, [(nxt, "Next holiday", NAVY), (jo, "Jan–Oct", TEAL)])
    total = m.add_calc(HOL, Calc("calc_cohort_accounts_d4", "Accounts in the cohort (total row)", "integer",
                                 f'{{ FIXED [{m.f(HOL, "cohort")}] : MAX(IF [{m.f(HOL, "row_type")}] = "total" THEN '
                                 f'[{m.f(HOL, "eligible")}] END) }}', "measure", "quantitative", COUNT))
    q_total, q_elig = s.use(total, "Attribute", "qk"), s.raw("eligible", "Attribute", "qk")
    tooltip = [({"bold": "true"}, f"<{category}>"), ({}, NEWLINE), ({}, f"Next holiday season: <{nxt}>"),
               ({}, NEWLINE), ({}, f"January–October: <{jo}>"), ({}, NEWLINE),
               ({}, f"Eligible in this category: <{q_elig}> of <{q_total}> accounts in the cohort (distinct)")]
    panes = [Pane("Bar", encodings=[("color", names), ("lod", q_total), ("lod", q_elig)], tooltip=tooltip)]
    panes += [Pane("Bar", str(i + 1), q, axis="x", encodings=[("color", names), ("text", q), ("lod", q_total),
                                                               ("lod", q_elig)], labels=True, tooltip=tooltip)
              for i, q in enumerate((nxt, jo))]
    views.append(View(s, param_title("Holiday cohort ", s.param("p_cohort"), "", "Share of holiday buyers buying again "
                                     "in the next holiday season vs January–October, for the 15 largest categories in "
                                     "the selection. " + label_line(m.by_sheet[HOL])), category, f"({nxt} + {jo})",
                      panes, [NO_ROW_LABELS, ("axis", [axis_title(nxt, "cols", "Next holiday season"),
                                                       axis_title(jo, "cols", "January–October")])]))

    # Panel forecast and category forecast (actual vs forecast for the selected method)
    for name, sheet, actual_col, forecast_col, sel in (
            ("D4 Panel forecast", FM, "actual_total", "forecast_total", None),
            ("D4 Category forecast", FC, "actual", "forecast", "category")):
        s = Sheet(m, name, sheet)
        group_rows(ctx, s)
        s.keep(s.use(equals_param(m, sheet, "method", "p_method", f"method_{sheet}")), "true")
        tip = None
        if sel:
            s.keep(s.use(equals_param(m, sheet, "category", "p_forecast_category", "forecast_category_d4")), "true")
            cat, kind, dept = s.raw("category"), s.raw("category_type"), s.raw("department")
            tip = [({"bold": "true"}, f"<{cat}>"), ({}, f" (<{kind}>, <{dept}>)")]
        for col in (actual_col, forecast_col):
            m.fmt(sheet, col, **{"default-format": COUNT})
        month = s.raw("month_start", "None", "qk")
        actual, forecast = s.raw(actual_col, "Attribute", "qk"), s.raw(forecast_col, "Attribute", "qk")
        s.measures([actual, forecast])
        if sel:     # Tableau keeps one alias per label in a data source: the second chart uses field captions
            m.fmt(sheet, actual_col, caption="Actual")
            m.fmt(sheet, forecast_col, caption="Forecast")
            m.palettes.setdefault("[:Measure Names]", {}).update({actual: NAVY, forecast: TEAL})
        else:
            measure_colours(m, [(actual, "Actual", NAVY), (forecast, "Forecast", TEAL)])
        method = s.param("p_method")
        if sel:
            heading = param_title("Forecast for ", s.param("p_forecast_category"), "", "One of the 60 categories with "
                                  "30+ shoppers in every month, chosen under Forecast category; method from Forecast method. "
                                  + label_line(m.by_sheet[sheet]))
        else:
            heading = param_title("Panel forecast: ", method, "", "Monthly purchase-days in the panel categories. "
                                  "Panel forecasts describe this sample, not Amazon-wide demand; part of any "
                                  "under-forecast is better labelling and the panel's structure (D-054). "
                                  + label_line(m.by_sheet[sheet]))
        encodings = [("color", names)] + ([("lod", s.raw("category_type")), ("lod", s.raw("department")),
                                            ("lod", s.raw("category"))] if sel else [])
        views.append(View(s, heading, values, month, [Pane("Line", encodings=encodings, tooltip=tip)],
                          [("axis", [axis_title(values, "rows", "Purchase-days"), axis_title(month, "cols", "")])]))

    # Forecast accuracy and the method chosen per type
    s = Sheet(m, "D4 Forecast accuracy", ACC)
    group_rows(ctx, s)
    s.keep(s.raw("period_type"), ctx.lit(m, ACC, "period_type", "period"))
    ctx.lit(m, ACC, "scope", "all panel categories")
    scope_sel = m.add_calc(ACC, Calc("calc_scope_accuracy_d4", "Scope selected (accuracy)", "boolean",
                                     f'[{m.f(ACC, "scope")}] = IF [Parameters].[p_category_type] = "All" THEN '
                                     f'"all panel categories" ELSE [Parameters].[p_category_type] END'))
    s.keep(s.use(scope_sel), "true")
    for col, fmt_ in (("wape", RATE), ("bias", RATE), ("mae", DECIMAL1)):
        m.fmt(ACC, col, **{"default-format": fmt_})
    m.fmt(ACC, "method", caption="Forecast method")
    m.fmt(ACC, "period", caption="Period")
    period, method = s.raw("period"), s.raw("method")
    s.sort_by(period, s.raw("period_order", "Min", "qk"))
    s.sort_by(method, s.raw("method_order", "Min", "qk"))
    measures = [s.raw(col, "Attribute", "qk") for col in ("wape", "mae", "bias")]
    s.measures(measures)
    m.measure_names.update(dict(zip(measures, ("WAPE", "MAE", "Bias"))))
    views.append(View(s, title("Forecast accuracy", "All panel categories or the selected category type; periods 2020, "
                               "2021 and January–October 2022.", label_line(m.by_sheet[ACC])),
                      f"({period} / {method})", names, [Pane("Text", encodings=[("text", values)])],
                      [header_width(method, 290), header_width(period, 90)]))
    s = Sheet(m, "D4 Method per type", TC)
    group_rows(ctx, s)
    for col in ("evaluation_wape", "evaluation_wape_blend"):
        m.fmt(TC, col, **{"default-format": RATE})
    for col, caption in (("scope", "Category scope"), ("chosen_method", "Chosen method"),
                         ("evaluation_best_method", "Best in the evaluation period")):
        m.fmt(TC, col, caption=caption)
    scope = s.raw("scope")
    s.sort_by(scope, s.raw("scope_order", "Min", "qk"))
    measures = [s.raw(col, "Attribute", "qk") for col in ("evaluation_wape", "evaluation_wape_blend")]
    s.measures(measures)
    m.measure_names.update(dict(zip(measures, ("WAPE, chosen", "WAPE, blend"))))
    views.append(View(s, title("Method chosen per category type", "Chosen on 2021, judged on January–October 2022 "
                               "against the blend; the best method within the evaluation period (last column) is "
                               "description only.", label_line(m.by_sheet[TC])),
                      f"({scope} / {s.raw('chosen_method')} / {s.raw('evaluation_best_method')})", names,
                      [Pane("Text", encodings=[("text", values)])],
                      [("header", [fmt("width", "120", field=scope), fmt("width", "185", field=s.raw("chosen_method")),
                                   fmt("width", "185", field=s.raw("evaluation_best_method"))])]))
    views.append(footer_view(ctx, "4", MOY))

    controls = [param_box(p, 200) for p in ("p_category_type", "p_department", "p_category", "p_year", "p_cohort",
                                            "p_method", "p_forecast_category")]
    content = [
        Box("horz", 60, controls),
        Box("horz", 470, [sheet_box("D4 Seasonality by month of year", 700), sheet_box("D4 Calendar months", 700)]),
        Box("horz", 370, [with_legend("D4 Cycle vs seasonality", m.q("[none:calc_colour_type_profile_d4:nk]"), 700, 370),
                          Box("vert", 700, [sheet_box("D4 Signature curves", 310),
                                            legend_box("D4 Signature curves", m.q("[none:calc_colour_series_d4:nk]"),
                                                       60)])]),
        Box("horz", 430, [with_legend("D4 Holiday cohorts", names, 700, 430), sheet_box("D4 Method per type", 700)]),
        Box("horz", 340, [with_legend("D4 Panel forecast", names, 350, 340),
                          with_legend("D4 Category forecast", names, 350, 340),
                          sheet_box("D4 Forecast accuracy", 700)]),
    ]
    return Page("4", views, content, "D4 Footer", height=HEIGHT_D4,
                params=["p_category_type", "p_department", "p_category", "p_year", "p_cohort", "p_method",
                        "p_forecast_category"])


# --------------------------------------------------------------------------
# Dashboard 5: Customer Segmentation and Value
# --------------------------------------------------------------------------

def page_5(ctx: Context) -> Page:
    m = ctx.models["5"]
    SEG, MIG, VAL, SHR, COMP = ("d5_rfm_segments", "d5_rfm_migration", "d5_customer_value", "d5_top_decile_sharing",
                                "d5_account_composition")
    views: list[View] = []
    names = f"[{m.ds}].[:Measure Names]"
    seg_rows = sorted((r for r in m.by_sheet[SEG].records if r["segment"]), key=lambda r: r["segment_order"])
    segments = list(dict.fromkeys(r["segment"] for r in seg_rows))
    seg_colours = dict(zip(segments, (NAVY, TEAL, SLATE, LIGHT_NAVY, LIGHT_TEAL, GREY)))

    # RFM mix
    s = Sheet(m, "D5 RFM mix", SEG)
    group_rows(ctx, s)
    m.fmt(SEG, "share_of_accounts", **{"default-format": RATE})
    for col in ("median_recency_days", "median_purchase_days"):
        m.fmt(SEG, col, **{"default-format": DAYS})
    m.fmt(SEG, "median_real_spending", **{"default-format": MONEY})
    snapshot, share = s.raw("snapshot_date", "None", "ok"), s.raw("share_of_accounts", "Attribute", "qk")
    segment = s.use(colour_field(m, SEG, "segment_d5", "Segment", f"[{m.f(SEG, 'segment')}]", seg_colours))
    s.sort_by(segment, s.raw("segment_order", "Min", "qk"))
    medians = [s.raw(x, "Attribute", "qk") for x in ("median_recency_days", "median_purchase_days",
                                                     "median_real_spending")]
    tooltip = [({"bold": "true"}, f"<{segment}>"), ({}, f": <{share}> of accounts"), ({}, NEWLINE),
               ({}, f"Median days since the last purchase: <{medians[0]}>"), ({}, NEWLINE),
               ({}, f"Median purchase-days: <{medians[1]}> · median real spending: <{medians[2]}>")]
    views.append(View(s, title("RFM segment mix by snapshot", "Share of accounts in each segment; segment names describe "
                               "recency only.", label_line(m.by_sheet[SEG])), snapshot, share,
                      [Pane("Bar", encodings=[("color", segment)] + [("lod", q) for q in medians], tooltip=tooltip)],
                      [NO_ROW_LABELS, ("axis", [axis_title(share, "cols", "Share of accounts")])]))

    # Migration (highlight table)
    s = Sheet(m, "D5 RFM migration", MIG)
    group_rows(ctx, s)
    s.keep(s.use(equals_param(m, MIG, "base_snapshot", "p_snapshot", "base_snapshot_d5")), "true")
    seg_sel = m.add_calc(MIG, Calc("calc_segment_selected_d5", "Segment selected", "boolean",
                                   f'[Parameters].[p_segment] = "All" OR [{m.f(MIG, "base_segment")}] = '
                                   f"[Parameters].[p_segment]"))
    s.keep(s.use(seg_sel), "true")
    ctx.lit(m, MIG, "next_segment", "Lapsed (no purchase in the last 12 months)")
    m.fmt(MIG, "row_share", **{"default-format": RATE})
    m.fmt(MIG, "accounts", **{"default-format": COUNT})
    m.fmt(MIG, "base_segment", caption="Segment at the snapshot")
    m.fmt(MIG, "next_segment", caption="Segment 12 months later")
    base, nxt = s.raw("base_segment"), s.raw("next_segment")
    s.sort_by(base, s.raw("base_segment_order", "Min", "qk"))
    s.sort_by(nxt, s.raw("next_segment_order", "Min", "qk"))
    row_share, accounts = s.raw("row_share", "Attribute", "qk"), s.raw("accounts", "Attribute", "qk")
    views.append(View(s, title("Where each segment is a year later", "Rows: segment at the selected snapshot; columns: "
                               "segment 12 months later (Lapsed = no purchase in its 12 months). Colour = share of the "
                               "row; label = accounts. Withheld cells are blank.", label_line(m.by_sheet[MIG])),
                      base, nxt,
                      [Pane("Square", encodings=[("color", row_share), ("text", row_share), ("text", accounts)],
                            labels=True, label=[({"fontsize": "8"}, f"<{row_share}>"), ({}, NEWLINE),
                                                ({"fontsize": "7"}, f"<{accounts}>")])],
                      [("mark", [colour_range(row_share, [PANEL, NAVY])])]))

    # Value persistence and declining accounts (original, real)
    for name, measures, heading, text in (
            ("D5 Value persistence", (("top_share_of_base_spending", "Share of base-year spending"),
                                      ("top_share_of_next_year_spending", "Share of next-year spending"),
                                      ("persistence", "Still in the top decile")),
             "Does the top decile stay valuable?", "Top 10% of accounts: their share of spending in the base year and "
             "the next year, and the share still in the top decile."),
            ("D5 Declining accounts", (("top_declining_share", "Declining top accounts"),),
             "Declining top accounts", "Share of the top decile whose real spending fell the next year.")):
        s = Sheet(m, name, VAL)
        group_rows(ctx, s)
        s.keep(s.raw("variant"), ctx.lit(m, VAL, "variant", "original (real)"))
        snapshot = s.raw("snapshot_date", "None", "ok")
        qs = []
        for (col, label_text), colour in zip(measures, (NAVY, TEAL, SLATE)):
            m.fmt(VAL, col, **{"default-format": RATE})
            qs.append(s.raw(col, "Attribute", "qk"))
            measure_colours(m, [(qs[-1], label_text, colour)])
        if len(qs) > 1:
            panes = [Pane("Bar", encodings=[("color", names)])]
            panes += [Pane("Bar", str(i + 1), q, axis="x", encodings=[("color", names), ("text", q)], labels=True)
                      for i, q in enumerate(qs)]
            cols = f"({' + '.join(qs)})"
        else:
            panes, cols = [Pane("Bar", encodings=[("color", names), ("text", qs[0])], labels=True)], qs[0]
        short = {"Share of base-year spending": "Base-year share", "Share of next-year spending": "Next-year share",
                 "Still in the top decile": "Still top decile"}
        views.append(View(s, title(heading, text + " Real dollars.", label_line(m.by_sheet[VAL])), snapshot, cols,
                          panes, [NO_ROW_LABELS, ("axis", [axis_title(q, "cols", short.get(m.measure_names[q],
                                                                                           m.measure_names[q]))
                                                           for q in qs])]))

    # Account sharing in the top decile
    s = Sheet(m, "D5 Account sharing", SHR)
    group_rows(ctx, s)
    for col in ("top_shared_share", "base_shared_share"):
        m.fmt(SHR, col, **{"default-format": RATE})
    m.fmt(SHR, "over_representation", **{"default-format": RATIO})
    top, base_share, over = (s.raw(x, "Attribute", "qk") for x in ("top_shared_share", "base_shared_share",
                                                                   "over_representation"))
    label = [big(f"<{top}>"), small(" of top-decile accounts are shared"), ({}, NEWLINE),
             small(f"vs <{base_share}> of all accounts (<{over}> the share)"), ({}, NEWLINE),
             small("Sharing was asked after the period it describes; shared accounts spend more partly because more "
                   "people use them.", "8")]
    views.append(View(s, title("Account sharing in the top decile", label_line(m.by_sheet[SHR])), None, None,
                      kpi(label, [top, base_share, over])))

    # Survey groups (data-quality groups only as a count)
    dim_sel = equals_param(m, COMP, "dimension", "p_dimension", "dimension_d5")
    for col, fmt_ in (("median_spending", MONEY), ("median_purchase_days", DECIMAL1),
                      ("median_categories", DECIMAL1), ("participants", COUNT)):
        m.fmt(COMP, col, **{"default-format": fmt_})
    s = Sheet(m, "D5 Survey groups", COMP)
    group_rows(ctx, s)
    s.keep(s.raw("is_data_quality_group"), ctx.lit(m, COMP, "is_data_quality_group", False))
    s.keep(s.use(dim_sel), "true")
    m.fmt(COMP, "group_value", caption="Survey group")
    group = s.raw("group_value")
    qs = []
    for col, colour, label_text in (("median_spending", NAVY, "Median spending"),
                                    ("median_purchase_days", TEAL, "Median purchase-days"),
                                    ("median_categories", SLATE, "Median categories")):
        qs.append(s.raw(col, "Attribute", "qk"))
        measure_colours(m, [(qs[-1], label_text, colour)])
    panes = [Pane("Bar", encodings=[("color", names)])]
    panes += [Pane("Bar", str(i + 1), q, axis="x", encodings=[("color", names), ("text", q)], labels=True)
              for i, q in enumerate(qs)]
    views.append(View(s, param_title("Survey groups by ", s.param("p_dimension"), "", "Medians per participant over the "
                                     "latest 12 months; groups under 30 accounts are withheld; survey answers are never "
                                     "model features. " + label_line(m.by_sheet[COMP])),
                      group, f"({' + '.join(qs)})", panes,
                      [("axis", [axis_title(q, "cols", m.measure_names[q]) for q in qs])]))
    s = Sheet(m, "D5 Data-quality groups", COMP)
    group_rows(ctx, s)
    s.keep(s.raw("is_data_quality_group"), ctx.lit(m, COMP, "is_data_quality_group", True))
    s.keep(s.use(dim_sel), "true")
    count = s.raw("participants", "Attribute", "qk")
    views.append(View(s, title("Not shown as bars", "Data-quality groups (no survey response, state not matched): "
                               "counts only (D-050). Empty when the dimension has none.", label_line(m.by_sheet[COMP])),
                      s.raw("group_value"), None,
                      [Pane("Text", encodings=[("text", count)], label=[({}, f"<{count}> participants")])]))
    views.append(footer_view(ctx, "5", SEG))

    content = [
        Box("horz", 60, [param_box("p_snapshot", 350), param_box("p_segment", 350), param_box("p_dimension", 350),
                         text_box(350, "The snapshot and segment pick the migration rows; the dimension picks the "
                                  "survey groups.")]),
        Box("horz", 480, [sheet_box("D5 RFM mix", 380),
                          legend_box("D5 RFM mix", m.q("[none:calc_colour_segment_d5:nk]"), 210),
                          sheet_box("D5 RFM migration", 810)]),
        Box("horz", 420, [sheet_box("D5 Value persistence", 560),
                          sheet_box("D5 Account sharing", 480, style={"background-color": PANEL, "padding": "8"}),
                          sheet_box("D5 Declining accounts", 360)]),
        Box("horz", 510, [sheet_box("D5 Survey groups", 1050), sheet_box("D5 Data-quality groups", 350)]),
    ]
    return Page("5", views, content, "D5 Footer", params=["p_snapshot", "p_segment", "p_dimension"])


# --------------------------------------------------------------------------
# Dashboard 6: Predictive Targeting and Campaign Economics (with the simulator)
# --------------------------------------------------------------------------

SIM = {  # the guide's simulator fields (Section 8), on d6_control_rates; {control_rate} = that column's field
    "calc_effect": ("Effect", "[Parameters].[p_effect_pts] / 100", None),
    "calc_margin": ("Margin", "[Parameters].[p_margin_pct] / 100", None),
    "calc_redemption": ("Redemption", "[Parameters].[p_redemption_pct] / 100", None),
    "calc_treatment_rate": ("Treatment rate", "[{control_rate}] + [calc_effect]", RATE),
    "calc_contribution_per_purchase": ("Contribution per purchase",
                                       "[Parameters].[p_purchase_value] * [calc_margin]", 'c"$"#,##0.00'),
    "calc_incremental_per_1000": ("Incremental purchases / 1,000", "1000 * [calc_effect]", DECIMAL1),
    "calc_contribution_per_1000": ("Contribution / 1,000", "1000 * [calc_effect] * [calc_contribution_per_purchase]",
                                   MONEY),
    "calc_coupon_cost_per_1000": ("Coupon cost / 1,000",
                                  "1000 * [calc_treatment_rate] * [calc_redemption] * [Parameters].[p_discount]", MONEY),
    "calc_contact_cost_per_1000": ("Contact cost / 1,000", "1000 * [Parameters].[p_contact_cost]", MONEY),
    "calc_net_per_1000": ("Net / 1,000", "[calc_contribution_per_1000] - [calc_coupon_cost_per_1000] - "
                                         "[calc_contact_cost_per_1000]", MONEY),
    "calc_break_even_lift": ("Break-even lift", "IF [calc_contribution_per_purchase] - [calc_redemption] * "
                             "[Parameters].[p_discount] <= 0 THEN NULL ELSE ([{control_rate}] * "
                             "[calc_contribution_per_purchase] + [Parameters].[p_contact_cost]) / "
                             "([calc_contribution_per_purchase] - [calc_redemption] * [Parameters].[p_discount]) - "
                             "[{control_rate}] END", RATE),
    "calc_coupon_negative": ("Coupons", "-[calc_coupon_cost_per_1000]", MONEY),
    "calc_contact_negative": ("Contacts", "-[calc_contact_cost_per_1000]", MONEY),
}


def simulate(control_rate: float, params: dict[str, float]) -> float:
    """Net per 1,000 accounts: the same arithmetic as the simulator fields (for the check against the export)."""
    effect, margin = params["p_effect_pts"] / 100, params["p_margin_pct"] / 100
    redemption = params["p_redemption_pct"] / 100
    contribution = 1000 * effect * params["p_purchase_value"] * margin
    coupons = 1000 * (control_rate + effect) * redemption * params["p_discount"]
    return contribution - coupons - 1000 * params["p_contact_cost"]


def page_6(ctx: Context) -> Page:
    m = ctx.models["6"]
    BE, TP, MC, LD, CMX = ("d6_break_even", "d6_targeting_policy", "d6_model_comparison", "d6_lift_by_decile",
                           "d6_category_mix")
    SA, CR, SP, PS = "d6_sharing_audit", "d6_control_rates", "d6_simulator_parameters", "d6_profit_sensitivity"
    views: list[View] = []
    names, values = f"[{m.ds}].[:Measure Names]", f"[{m.ds}].[Multiple Values]"
    light = colour_field(m, None, "interval_d6", "Colour", '"interval"', {"interval": LIGHT_NAVY})
    navy = colour_field(m, None, "navy_d6", "Colour", '"navy"', {"navy": NAVY})

    # Break-even band (headline)
    s = Sheet(m, "D6 Break-even lift", BE)
    group_rows(ctx, s)
    depth_label = m.add_calc(BE, Calc("calc_depth_label_d6", "Targeting depth", "string",
                                      f'STR(ROUND([{m.f(BE, "depth")}] * 100, 0)) + "% of accounts"'))
    discount_label = m.add_calc(BE, Calc("calc_discount_label_d6", "Discount", "string",
                                         f'"$" + STR([{m.f(BE, "discount")}]) + " coupon"'))
    cell = m.add_calc(BE, Calc("calc_break_even_label_d6", "Break-even lift (points)", "string",
                               f'IF [{m.f(BE, "is_unreachable")}] THEN "unreachable" ELSE '
                               f'STR(DIV(INT(ROUND([{m.f(BE, "break_even_lift")}] * 1000, 0)), 10)) + "." + '
                               f'STR(INT(ROUND([{m.f(BE, "break_even_lift")}] * 1000, 0)) % 10) + " pts" END'))
    rows, cols = s.use(depth_label), s.use(discount_label)
    s.sort_by(rows, s.raw("depth", "Min", "qk"))
    s.sort_by(cols, s.raw("discount", "Min", "qk"))
    lift = s.use(cell, "Attribute", "nk")
    views.append(View(s, title("Break-even lift (percentage points)", "The extra purchase rate a win-back campaign "
                               "needs to pay for coupons and contacts, by targeting depth and discount; simulated "
                               "under labelled assumptions. " + label_line(m.by_sheet[BE])), rows, cols,
                      [Pane("Text", encodings=[("text", lift), ("lod", s.raw("break_even_lift", "Attribute", "qk")),
                                               ("lod", s.raw("is_unreachable", "Attribute", "nk"))],
                            label=[({"bold": "true", "fontcolor": NAVY, "fontsize": "11"}, f"<{lift}>")])]))

    # Simulator inputs
    s = Sheet(m, "D6 Simulator inputs", SP)
    group_rows(ctx, s)
    wanted = " OR ".join(f"[{m.f(SP, 'name')}] = {ctx.lit(m, SP, 'name', n)}" for n in SIMULATOR_DEFAULTS.values())
    s.keep(s.use(m.add_calc(SP, Calc("calc_simulator_default_d6", "Simulator default", "boolean", wanted))), "true")
    m.fmt(SP, "value", **{"default-format": "n#,##0.00##"})
    v, unit = f"[{m.f(SP, 'value')}]", f"[{m.f(SP, 'unit')}]"
    cents = f"INT(ROUND({v} * 100, 0))"
    shown = m.add_calc(SP, Calc("calc_input_value_d6", "Value", "string",
                                f'IF {unit} = {ctx.lit(m, SP, "unit", "$")} THEN "$" + STR(DIV({cents}, 100)) + "." + '
                                f'RIGHT("0" + STR({cents} % 100), 2) ELSEIF {unit} = {ctx.lit(m, SP, "unit", "share")} '
                                f'THEN STR({cents}) + "%" ELSE STR({v}) END'))
    name_field = s.raw("name")
    q_shown = s.use(shown, "Attribute", "nk")
    views.append(View(s, title("Simulator inputs (defaults)", "Observed = measured, no new intervention; assumption = "
                               "labelled input. " + label_line(m.by_sheet[SP])),
                      f"({s.raw('kind')} / {name_field})", None,
                      [Pane("Text", encodings=[("text", q_shown), ("lod", s.raw("value", "Attribute", "qk"))],
                            label=[({"fontcolor": NAVY, "fontsize": "10"}, f"<{q_shown}>")])],
                      [header_width(name_field, 330), NO_ROW_LABELS]))

    # Targeting precision: interval bars with a line at the estimate, population average lines
    s = Sheet(m, "D6 Targeting precision", TP)
    group_rows(ctx, s)
    s.keep(s.use(equals_param(m, TP, "set_order", "p_set", "set_d6")), "true")
    s.keep(s.use(equals_param(m, TP, "volume_label", "p_volume", "volume_d6")), "true")
    for col in ("precision", "ci_low", "ci_high", "baseline", "baseline_ci_low", "baseline_ci_high"):
        m.fmt(TP, col, **{"default-format": RATE})
    alias_words(m, TP, "approach")
    approach = s.raw("approach")
    s.sort_by(approach, s.raw("approach_order", "Min", "qk"))
    low, high, precision = (s.raw(x, "Attribute", "qk") for x in ("ci_low", "ci_high", "precision"))
    width = m.add_calc(TP, Calc("calc_ci_width_tp_d6", "Interval width", "real",
                                f"[{m.f(TP, 'ci_high')}] - [{m.f(TP, 'ci_low')}]", "measure", "quantitative", RATE))
    baseline = [s.raw(x, "Attribute", "qk") for x in ("baseline", "baseline_ci_low", "baseline_ci_high")]
    lines = [{"axis-column": low, "enable-instant-analytics": "false", "formula": "average", "id": "refline0",
              "label-type": "none", "scope": "per-cell", "value-column": precision, "z-order": "2"}]
    lines += [{"axis-column": low, "enable-instant-analytics": "false", "formula": "average", "id": f"refline{i + 1}",
               "label": "Population average, no ranking" if i == 0 else None,
               "label-type": "custom" if i == 0 else "none", "scope": "per-table", "value-column": q, "z-order": "1"}
              for i, q in enumerate(baseline)]
    category_set = s.raw("category_set")
    tooltip = [({"bold": "true"}, f"<{approach}>"),
               ({}, f": <{precision}> did not return (95% interval <{low}> to <{high}>)"), ({}, NEWLINE),
               ({"fontcolor": SLATE}, f"Categories: <{category_set}>")]
    views.append(View(s, [({"bold": "true", "fontcolor": NAVY, "fontsize": "12"}, "Targeting precision: "),
                          ({"bold": "true", "fontcolor": ORANGE, "fontsize": "12"},
                           f"<{s.param('p_set')}>, <{s.param('p_volume')}>"), ({}, NEWLINE),
                          small("Share of selected relationships that did not return within 12 months: 95% interval "
                                "(bar), estimate (line); grey lines: population average and its interval. Predicted "
                                "lapse is not campaign responsiveness. " + label_line(m.by_sheet[TP]), "9")],
                      approach, low,
                      [Pane("GanttBar", encodings=[("color", s.use(light)), ("size", s.use(width, "Attribute", "qk")),
                                                   ("text", precision), ("lod", high), ("lod", category_set)]
                                                  + [("lod", q) for q in baseline],
                            reference_lines=lines, tooltip=tooltip,
                            label=[({"bold": "true", "fontcolor": NAVY, "fontsize": "9"}, f"<{precision}>")],
                            formats=[fmt("mark-labels-cull", "false")])],
                      [NO_ROW_LABELS, ("axis", [axis_title(low, "cols", "Did not return within 12 months")]),
                       ("refline", [N("format", {"attr": "stroke-color", "id": "refline0", "value": NAVY})]
                        + [N("format", {"attr": "stroke-color", "id": f"refline{i}", "value": GREY})
                           for i in (1, 2, 3)])]))

    # Model comparison (2021 benchmark)
    s = Sheet(m, "D6 Model comparison", MC)
    group_rows(ctx, s)
    s.keep(s.raw("stage"), ctx.lit(m, MC, "stage", "benchmark"))
    s.keep(s.use(equals_param(m, MC, "objective", "p_objective", "objective_mc_d6")), "true")
    for col in ("auc", "auc_ci_low", "auc_ci_high"):
        m.fmt(MC, col, **{"default-format": AUC})
    alias_words(m, MC, "model")
    model = s.raw("model")
    s.sort_by(model, s.raw("model_order", "Min", "qk"))
    low, auc, high = (s.raw(x, "Attribute", "qk") for x in ("auc_ci_low", "auc", "auc_ci_high"))
    width = m.add_calc(MC, Calc("calc_ci_width_mc_d6", "AUC interval width", "real",
                                f"[{m.f(MC, 'auc_ci_high')}] - [{m.f(MC, 'auc_ci_low')}]", "measure", "quantitative",
                                AUC))
    line = {"axis-column": low, "enable-instant-analytics": "false", "formula": "average", "id": "refline0",
            "label-type": "none", "scope": "per-cell", "value-column": auc, "z-order": "1"}
    views.append(View(s, param_title("Model comparison, ", s.param("p_objective"), "", "AUC with 95% intervals (bar) "
                                     "and the estimate (line). 2021 is a retrospective benchmark, not a blind holdout. "
                                     + label_line(m.by_sheet[MC])), model, low,
                      [Pane("GanttBar", encodings=[("color", s.use(light)), ("size", s.use(width, "Attribute", "qk")),
                                                   ("lod", auc), ("lod", high)], reference_lines=[line],
                            tooltip=[({"bold": "true"}, f"<{model}>"),
                                     ({}, f": AUC <{auc}> (95% interval <{low}> to <{high}>)")])],
                      [NO_ROW_LABELS, ("axis", [axis_space(low, "cols", **{"min": "0.5", "range-type": "fixedmin"}),
                                                axis_title(low, "cols", "AUC")]),
                       ("refline", [N("format", {"attr": "stroke-color", "id": "refline0", "value": NAVY})])]))

    # Lift by decile: observed bars with the mean prediction as a line (dual axis)
    s = Sheet(m, "D6 Lift by decile", LD)
    group_rows(ctx, s)
    for col, param, name in (("objective", "p_objective", "objective_ld_d6"), ("version", "p_version", "version_d6"),
                             ("model", "p_model", "model_d6")):
        s.keep(s.use(equals_param(m, LD, col, param, name)), "true")
    m.fmt(LD, "decile", role="dimension", type="ordinal")
    for col in ("observed_rate", "mean_predicted"):
        m.fmt(LD, col, **{"default-format": RATE})
    decile = s.raw("decile", "None", "ok")
    observed, predicted = s.raw("observed_rate", "Attribute", "qk"), s.raw("mean_predicted", "Attribute", "qk")
    measure_colours(m, [(observed, "Observed", LIGHT_NAVY), (predicted, "Mean predicted", NAVY)])
    views.append(View(s, title("Observed vs predicted by decile", "Bars: observed 12-month return rate by decile of "
                               "predicted probability; line: mean predicted (the selected model, objective and version). "
                               + label_line(m.by_sheet[LD])), f"({observed} + {predicted})", decile,
                      [Pane("Bar", encodings=[("color", names)]),
                       Pane("Bar", "1", observed, encodings=[("color", names)]),
                       Pane("Line", "2", predicted, encodings=[("color", names)], markers=True)],
                      [("axis", [axis_space(predicted, "rows", fold="true", synchronized="true"),
                                 axis_hidden(predicted, "rows"), axis_title(observed, "rows", "Return rate"),
                                 axis_title(decile, "cols", "Decile of predicted probability (10 = highest)")])]))

    # Category-type mix of the selections
    s = Sheet(m, "D6 Category-type mix", CMX)
    group_rows(ctx, s)
    s.keep(s.use(equals_param(m, CMX, "volume_label", "p_volume", "volume_mix_d6")), "true")
    sets = sorted({r["set_order"]: r["category_set"] for r in m.by_sheet[TP].records}.items())
    for _, v in sets:
        ctx.lit(m, CMX, "category_set", v)
    set_sel = m.add_calc(CMX, Calc("calc_set_mix_d6", "Set selected (mix)", "boolean",
                                   f"[{m.f(CMX, 'category_set')}] = CASE [Parameters].[p_set] "
                                   + " ".join(f"WHEN {k} THEN {quoted(v)}" for k, v in sets) + " END"))
    s.keep(s.use(set_sel), "true")
    m.fmt(CMX, "share", **{"default-format": RATE})
    alias_words(m, CMX, "approach")
    approach = s.raw("approach")
    s.sort_by(approach, s.raw("approach_order", "Min", "qk"))
    share = s.raw("share", "Attribute", "qk")
    shown_share = s.use(m.add_calc(CMX, Calc("calc_share_label_d6", "Share (label; none when zero)", "real",
                                             f"IF [{m.f(CMX, 'share')}] > 0 THEN [{m.f(CMX, 'share')}] END",
                                             "measure", "quantitative", RATE)), "Attribute", "qk")
    colour = colour_field(m, CMX, "type_mix_d6", "Category type", f"[{m.f(CMX, 'category_type')}]", TYPE_COLOURS)
    views.append(View(s, title("Category-type mix of the selections", "Share of selected accounts by category type for "
                               "the selected set and volume (account volumes only); withheld cells are blank. "
                               + label_line(m.by_sheet[CMX])), approach, share,
                      [Pane("Bar", encodings=[("color", s.use(colour)), ("text", shown_share)], labels=True)],
                      [NO_ROW_LABELS, ("axis", [axis_title(share, "cols", "Share of selected accounts")])]))

    # Sharing audit
    s = Sheet(m, "D6 Sharing audit", SA)
    group_rows(ctx, s)
    s.keep(s.use(equals_param(m, SA, "objective", "p_objective", "objective_sa_d6")), "true")
    m.fmt(SA, "auc", **{"default-format": AUC})
    alias_words(m, SA, "model")
    auc = s.raw("auc", "Attribute", "qk")
    group = s.use(colour_field(m, SA, "account_group_d6", "Account group", f"[{m.f(SA, 'account_group')}]",
                               {"shared": TEAL, "individual": NAVY}))
    views.append(View(s, title("Sharing audit", "AUC for shared and individual accounts per model; account sharing is "
                               "never a model feature. " + label_line(m.by_sheet[SA])),
                      f"({s.raw('model')} / {group})", auc,
                      [Pane("Bar", encodings=[("color", group), ("text", auc)], labels=True)],
                      [NO_ROW_LABELS, ("axis", [axis_space(auc, "cols", **{"min": "0.5", "range-type": "fixedmin"}),
                                 axis_title(auc, "cols", "AUC")])]))

    # Financial simulator
    cr = m.f(CR, "control_rate")
    for name, (caption, formula, fmt_) in SIM.items():
        m.add_calc(CR, Calc(name, caption, "real", formula.replace("{control_rate}", cr), "measure", "quantitative",
                            fmt_))
    depth_sel = m.add_calc(CR, Calc("calc_depth_selected_d6", "Depth selected", "boolean",
                                    f"ROUND([{m.f(CR, 'depth')}] * 100, 0) = [Parameters].[p_depth_pct]"))
    for col in ("control_rate", "ci_low", "ci_high"):
        m.fmt(CR, col, **{"default-format": RATE})
    for col in ("purchases", "accounts"):
        m.fmt(CR, col, **{"default-format": COUNT})

    s = Sheet(m, "D6 Simulator: net", CR)
    group_rows(ctx, s)
    s.keep(s.use(depth_sel), "true")
    net, contribution, coupons, contacts = (s.use(x, "Attribute", "qk") for x in (
        "calc_net_per_1000", "calc_contribution_per_1000", "calc_coupon_cost_per_1000", "calc_contact_cost_per_1000"))
    label = [big(f"<{net}>"), small(" simulated net per 1,000 targeted accounts", "9"), ({}, NEWLINE),
             small(f"Contribution <{contribution}> − coupons <{coupons}> − contacts <{contacts}>", "9")]
    views.append(View(s, title("Simulated net per 1,000 accounts", label_line(m.by_sheet[CR])), None, None,
                      kpi(label, [net, contribution, coupons, contacts])))
    s = Sheet(m, "D6 Simulator: control rate", CR)
    group_rows(ctx, s)
    s.keep(s.use(depth_sel), "true")
    rate, lo, hi, purchases, accounts = (s.raw(x, "Attribute", "qk") for x in ("control_rate", "ci_low", "ci_high",
                                                                               "purchases", "accounts"))
    label = [small("Observed control purchase rate (no new intervention): ", "9"),
             ({"bold": "true", "fontcolor": NAVY, "fontsize": "9"}, f"<{rate}>"),
             small(f" (95% interval <{lo}>–<{hi}>), <{purchases}> purchases of <{accounts}> accounts.", "9"),
             ({}, NEWLINE), small("Within 5–20% the differences between depths are noise.", "8")]
    views.append(View(s, title("Observed control rate", label_line(m.by_sheet[CR])), None, None,
                      kpi(label, [rate, lo, hi, purchases, accounts])))
    s = Sheet(m, "D6 Simulator: steps", CR)
    group_rows(ctx, s)
    s.keep(s.use(depth_sel), "true")
    steps = [s.use(x, "Attribute", "qk") for x in ("calc_contribution_per_1000", "calc_coupon_negative",
                                                   "calc_contact_negative", "calc_net_per_1000")]
    s.measures(steps)
    measure_colours(m, list(zip(steps, ("Contribution", "Coupons", "Contacts", "Net"), (TEAL, GREY, GREY, NAVY))))
    views.append(View(s, title("From contribution to net", "Per 1,000 targeted accounts at the selected depth "
                               "(simulated). " + label_line(m.by_sheet[CR])), names, values,
                      [Pane("Bar", encodings=[("color", names), ("text", values)], labels=True)],
                      [("axis", [axis_hidden(values, "cols")])]))
    s = Sheet(m, "D6 Simulator: net by depth", CR)
    group_rows(ctx, s)
    depth_pct = m.add_calc(CR, Calc("calc_depth_pct_d6", "Depth (% of accounts)", "real",
                                    f"[{m.f(CR, 'depth')}] * 100", "dimension", "quantitative", "n0"))
    x = s.use(depth_pct, "None", "qk")
    net = s.use("calc_net_per_1000", "Attribute", "qk")
    line = {"axis-column": x, "enable-instant-analytics": "false", "formula": "average", "id": "refline0",
            "label": "Selected depth", "label-type": "custom", "scope": "per-table",
            "value-column": s.param("p_depth_pct"), "z-order": "1"}
    views.append(View(s, title("Net per 1,000 accounts by depth", "Simulated with the current parameters; the orange "
                               "line marks the selected depth. " + label_line(m.by_sheet[CR])), net, x,
                      [Pane("Line", encodings=[("color", s.use(navy))], reference_lines=[line], markers=True)],
                      [("axis", [axis_title(x, "cols", "Targeting depth (% of accounts)"),
                                 axis_title(net, "rows", "Net per 1,000 ($)")]),
                       ("refline", [N("format", {"attr": "stroke-color", "id": "refline0", "value": ORANGE})])]))
    s = Sheet(m, "D6 Simulator: export check", PS)
    group_rows(ctx, s)
    match = m.add_calc(PS, Calc("calc_export_match_d6", "Matches the parameters", "boolean",
                                f"ABS([{m.f(PS, 'discount')}] - [Parameters].[p_discount]) < 0.001 AND "
                                f"ABS([{m.f(PS, 'depth')}] * 100 - [Parameters].[p_depth_pct]) < 0.5 AND "
                                f"ABS([{m.f(PS, 'assumed_effect')}] * 100 - [Parameters].[p_effect_pts]) < 0.001"))
    s.keep(s.use(match), "true")
    m.fmt(PS, "net_contribution_per_1000_accounts", **{"default-format": MONEY})
    exported = s.raw("net_contribution_per_1000_accounts", "Attribute", "qk")
    views.append(View(s, title("Export check", label_line(m.by_sheet[PS])), None, None,
                      kpi([small("d6_profit_sensitivity for this discount, depth and effect at the default costs: "
                                 f"<{exported}> (blank off its grid).", "8")], [exported])))
    views.append(footer_view(ctx, "6", BE))

    sim_a = [param_box(p, h) for p, h in (("p_depth_pct", 98), ("p_discount", 98), ("p_effect_pts", 97),
                                          ("p_redemption_pct", 97))]
    sim_b = [param_box(p, h) for p, h in (("p_margin_pct", 98), ("p_contact_cost", 98), ("p_purchase_value", 97))]
    sim_b.append(text_box(97, "Purchase value and control rates: observed (no new intervention). Margin, costs, "
                              "discount, redemption and effect: assumptions.", fontsize="8"))
    content = [
        Box("horz", 260, [sheet_box("D6 Break-even lift", 760), sheet_box("D6 Simulator inputs", 640)]),
        Box("horz", 420, [Box("vert", 260, [param_box("p_set", 60), param_box("p_volume", 60),
                                            text_box(300, "Replenishable sets first (D-052). The set and volume drive "
                                                          "the precision and mix charts.")]),
                          sheet_box("D6 Targeting precision", 560), sheet_box("D6 Model comparison", 580)]),
        Box("horz", 400, [Box("vert", 560, [Box("horz", 60, [param_box("p_objective", 186), param_box("p_version", 187),
                                                             param_box("p_model", 187)]),
                                            sheet_box("D6 Lift by decile", 306),
                                            legend_box("D6 Lift by decile", names, 34)]),
                          Box("vert", 420, [sheet_box("D6 Category-type mix", 340),
                                            legend_box("D6 Category-type mix", m.q("[none:calc_colour_type_mix_d6:nk]"), 60)]),
                          Box("vert", 420, [sheet_box("D6 Sharing audit", 366),
                                            legend_box("D6 Sharing audit",
                                                       m.q("[none:calc_colour_account_group_d6:nk]"), 34)])]),
        Box("horz", 390, [Box("vert", 200, sim_a), Box("vert", 200, sim_b),
                          Box("vert", 300, [sheet_box("D6 Simulator: net", 160, show_title=False,
                                                      style={"background-color": PANEL, "padding": "6"}),
                                            sheet_box("D6 Simulator: control rate", 130, show_title=False),
                                            sheet_box("D6 Simulator: export check", 100, show_title=False)]),
                          sheet_box("D6 Simulator: steps", 350), sheet_box("D6 Simulator: net by depth", 350)]),
    ]
    params = ["p_set", "p_volume", "p_objective", "p_version", "p_model", "p_depth_pct", "p_discount", "p_effect_pts",
              "p_redemption_pct", "p_margin_pct", "p_contact_cost", "p_purchase_value"]
    return Page("6", views, content, "D6 Footer", SIMULATION_TEXT, params)


# --------------------------------------------------------------------------
# Methodology and Data Quality
# --------------------------------------------------------------------------

def page_m(ctx: Context) -> Page:
    m = ctx.models["M"]
    LIN, MISS, MAN = "m_data_lineage", "m_missing_categories", "export_manifest"
    views: list[View] = []

    s = Sheet(m, "M Lineage", LIN)
    group_rows(ctx, s)
    m.fmt(LIN, "step", role="dimension", type="ordinal")
    m.fmt(LIN, "value", **{"default-format": COUNT})
    value = s.raw("value", "Attribute", "qk")
    stage = s.use(colour_field(m, LIN, "stage_m", "Stage", f"[{m.f(LIN, 'stage')}]",
                               {"audited raw": NAVY, "excluded": GREY, "analyzed": TEAL, "sensitivity": SLATE}))
    views.append(View(s, title("From audited raw records to the analysis", "Audited raw records and participants, the "
                               "exclusions, and the analyzed records, participants and months; the sensitivity row "
                               "removes repeated rows. " + label_line(m.by_sheet[LIN])),
                      f"({s.raw('step', 'None', 'ok')} / {stage} / {s.raw('measure')})", None,
                      [Pane("Text", encodings=[("text", value), ("color", stage)])],
                      [header_width(s.raw("measure"), 300)]))

    s = Sheet(m, "M Missing categories", MISS)
    group_rows(ctx, s)
    m.fmt(MISS, "year", role="dimension", type="ordinal")
    m.fmt(MISS, "missing_category_rate", **{"default-format": RATE})
    year, rate = s.raw("year", "None", "ok"), s.raw("missing_category_rate", "Attribute", "qk")
    navy = colour_field(m, None, "navy_m", "Colour", '"navy"', {"navy": NAVY})
    views.append(View(s, title("Records without a category, by year", "Falling missingness raises named-category counts "
                               "in later years. " + label_line(m.by_sheet[MISS])), rate, year,
                      [Pane("Bar", encodings=[("color", s.use(navy)), ("text", rate)], labels=True)],
                      [("axis", [axis_title(rate, "rows", "Share of records")])]))

    s = Sheet(m, "M Suppression", MAN)
    for col in ("rows", "withheld_rows", "complementary_rows", "smallest_published_group"):
        m.fmt(MAN, col, **{"default-format": COUNT})
    measures = [s.raw(col, "Attribute", "qk") for col in ("rows", "withheld_rows", "complementary_rows",
                                                          "smallest_published_group")]
    s.measures(measures)
    m.measure_names.update(dict(zip(measures, ("Rows", "Withheld", "Complementary", "Smallest group"))))
    views.append(View(s, title("Suppression by export", "Rows published, rows withheld (fewer than 30 accounts), rows "
                               "with counts withheld so a small group cannot be derived, and the smallest published "
                               "group. Labels: as in each export."),
                      f"({s.raw('dashboard')} / {s.raw('export')})", f"[{m.ds}].[:Measure Names]",
                      [Pane("Text", encodings=[("text", f"[{m.ds}].[Multiple Values]")])],
                      [header_width(s.raw("export"), 210)]))
    views.append(footer_view(ctx, "M", LIN))

    text = [({"bold": "true", "fontcolor": NAVY, "fontsize": "11"}, "Method and limits"), ({}, NEWLINE),
            small(source_label(ctx.cfg), "9"), ({}, NEWLINE), ({}, NEWLINE)]
    for heading, body in (
            ("Records. ", "The lineage separates the audited raw records and participants from the analyzed records, "
                          "participants and months."),
            ("Labels. ", "Merged gift-card labels are the main figures; the original labels are the basis of the "
                         "reproducibility checks (D-046). Each chart states its label version."),
            ("Privacy. ", "Aggregates only. Every group under 30 accounts is withheld (blank, never zero), with "
                          "complementary suppression where a withheld count could be derived; distinct counts are "
                          "never summed across overlapping groups."),
            ("Selection bias. ", "Participants volunteered their histories and had to hold an active account; results "
                                 "describe this sample, not Amazon customers in general."),
            ("Limits. ", "Inactivity is not churn. Predicted lapse is not campaign responsiveness. Campaign economics "
                         "are simulations under labelled assumptions. Forecasts describe this panel's purchase-days. "
                         "Real dollars use CPI-U. Survey answers describe the account when surveyed and are never model "
                         "features. Model results are a retrospective 2021 benchmark, not a blind holdout.")):
        text += [({"bold": "true", "fontcolor": NAVY, "fontsize": "9"}, heading), small(body, "9"), ({}, NEWLINE)]
    content = [
        Box("horz", 560, [Box("vert", 700, [sheet_box("M Lineage", 526),
                                            legend_box("M Lineage", m.q("[none:calc_colour_stage_m:nk]"), 34)]),
                          sheet_box("M Missing categories", 700)]),
        Box("horz", 910, [sheet_box("M Suppression", 840),
                          Box("text", 560, text=text, style={"background-color": PANEL, "padding": "12"})]),
    ]
    return Page("M", views, content, "M Footer")


# --------------------------------------------------------------------------
# Build, check
# --------------------------------------------------------------------------

def upload_folder(cfg: dict) -> Path:
    return resolve_path(cfg, "public_exports_dir") / UPLOAD_SUBDIR


def output_path() -> Path:
    return OUT_DIR / OUTPUT_NAME


def package_path() -> Path:
    return OUT_DIR / PACKAGE_NAME


def package_bytes(cfg: dict, first: str | None = None) -> tuple[bytes, Context, list[Page]]:
    """The packaged workbook (.twbx): the workbook, with data paths relative to the package, and the seven public
    upload files under Data/public_exports/. Fixed timestamps, so an unchanged build gives identical bytes."""
    content, ctx, pages = build(cfg, upload_folder(cfg), first, packaged=True)
    members = [(OUTPUT_NAME, content)] + [(m.data_path, m.file_path.read_bytes()) for m in ctx.models.values()]
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        for name, data in members:
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type, info.external_attr = zipfile.ZIP_DEFLATED, 0o644 << 16
            z.writestr(info, data)
    return buffer.getvalue(), ctx, pages


# Signs of this computer or an account in a workbook: drive or home paths, Tableau's local folders, e-mail addresses
LOCAL_TRACES = re.compile(r"\b[A-Za-z]:[\\/]|\\\\[\w.-]+\\|/(?:Users|home)/|AppData|My Tableau Repository|TableauTemp"
                          r"|[\w.+-]+@[\w-]+\.[\w.-]+", re.I)


def package_problems(data: bytes, cfg: dict) -> list[str]:
    """What a .twbx may hold (D-065): the workbook and the seven public upload files, byte for byte as committed,
    with no local path, server, user name, password or e-mail address."""
    folder = upload_folder(cfg)
    want = {OUTPUT_NAME} | {f"{PACKAGE_DATA_DIR}/{upload_file_name(k)}" for k in PAGE_KEYS}
    problems = []
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names = set(z.namelist())
        if names != want:
            problems.append(f"package members differ: extra {sorted(names - want)}, missing {sorted(want - names)}")
        for name in sorted(names & want - {OUTPUT_NAME}):
            if z.read(name) != (folder / Path(name).name).read_bytes():
                problems.append(f"{name} differs from the committed upload file")
        if OUTPUT_NAME not in names:
            return problems
        text = z.read(OUTPUT_NAME).decode("utf-8")
    root = ET.fromstring(text)
    for c in root.iter("connection"):
        if c.get("filename") is not None and not c.get("filename").startswith(PACKAGE_DATA_DIR + "/"):
            problems.append(f"data path not inside the package: {c.get('filename')}")
        for attr in ("server", "username", "password", "directory", "workgroup", "site"):
            if c.get(attr):
                problems.append(f"connection {attr} is set")
    if root.find(".//repository-location") is not None:
        problems.append("the workbook records a server or Tableau Public location")
    for m in LOCAL_TRACES.finditer(text):
        problems.append(f"local path or account detail: {m.group(0)!r}")
    user = getpass.getuser()          # as a folder in a path (C:\Users\<user>\...); a bare word can be a category
    if user and re.search(rf"[\\/]{re.escape(user)}[\\/]", text, re.I):
        problems.append("the workbook names this computer's user in a path")
    return problems


def build(cfg: dict, folder: Path | None = None, first: str | None = None,
          packaged: bool = False) -> tuple[bytes, Context, list[Page]]:
    """The workbook as UTF-8 bytes; `first` names the page it opens on (default: the Executive Overview).
    `packaged`: the data sources name their files relative to a .twbx (Data/public_exports/...), as Tableau's own
    packaged workbooks do, instead of by their path on this computer."""
    ctx = Context(cfg, folder or upload_folder(cfg))
    if packaged:
        for m in ctx.models.values():
            m.data_path = f"{PACKAGE_DATA_DIR}/{m.file_path.name}"
    define_parameters(ctx)
    pages = [page_1(ctx), page_2(ctx), page_3(ctx), page_4(ctx), page_5(ctx), page_6(ctx), page_m(ctx)]
    names = [v.sheet.name for p in pages for v in p.views]
    if len(names) != len(set(names)):
        raise ValueError("worksheet names repeat")
    for page in pages:
        for view in page.views:
            tables = {view.sheet.m.table_of(n) for n, _, _ in view.sheet.instances.values()} - {None}
            if tables - {view.sheet.table}:
                raise ValueError(f"{view.sheet.name} uses fields from more than one table: {sorted(tables)}")

    root = ET.Element("workbook", {"source-build": SOURCE_BUILD, "source-platform": "win", "version": VERSION})
    manifest = el(root, "document-format-change-manifest")
    for feature in FEATURES:
        el(manifest, feature)
    sources = el(root, "datasources")
    pds = el(sources, "datasource", {"hasconnection": "false", "inline": "true", "name": "Parameters",
                                     "version": VERSION})
    el(pds, "aliases", {"enabled": "yes"})
    for p in ctx.params.values():
        p.write(pds)
    for key in PAGE_KEYS:
        write_datasource(sources, ctx.models[key])
    worksheets = el(root, "worksheets")
    for page in pages:
        for view in page.views:
            write_worksheet(worksheets, view, ctx.params)
    dashboards = el(root, "dashboards")
    placed = []
    for page in pages:
        sheets = write_dashboard(dashboards, page_name(page.key), frame(page.key, page), ctx.params, page.params,
                                 (WIDTH, page.height))
        placed.append((page_name(page.key), sheets))
    write_windows(root, placed, [v for p in pages for v in p.views], first)
    ET.indent(root, space="  ")
    body = ET.tostring(root, encoding="unicode")
    return ("<?xml version='1.0' encoding='utf-8' ?>\n\n" + body + "\n").encode("utf-8"), ctx, pages


def _referenced(ws: ET.Element) -> set[str]:
    """Fields a worksheet uses: column instances and the fields inside its calculated fields."""
    out = {c.get("column")[1:-1] for c in ws.iter("column-instance")}
    for col in ws.iter("column"):
        calc = col.find("calculation")
        if calc is not None and col.get("param-domain-type") is None:
            out |= set(re.findall(r"(?<!\[Parameters\]\.)\[([^\]]+)\]", calc.get("formula"))) - {"Parameters"}
    return out


def check(content: bytes, ctx: Context, pages: list[Page]) -> dict[str, list[str]]:
    """Problems by page (and "workbook"): what the schema cannot check."""
    problems: dict[str, list[str]] = {page_name(k): [] for k in PAGE_KEYS}
    problems["workbook"] = []
    root = ET.fromstring(content)

    # Dashboard 1 findings: the README's tagged findings, every number traced to docs/public_figures.csv
    problems[page_name("1")] += findings_problems(ctx.cfg)
    shown = "".join(r.text or "" for d in root.iter("dashboard") if d.get("name") == page_name("1")
                    for z in d.iter("zone") if z.get("type-v2") == "text" for r in z.iter("run"))
    note, items = readme_findings()
    for _, body in items:
        if TAG.sub("", body) not in shown:
            problems[page_name("1")].append(f"findings panel does not quote the README: {body[:50]!r}")
    sources = {d.get("name"): d for d in root.find("datasources")}
    mappings = {name: {x.get("key")[1:-1]: x.get("value") for x in d.findall("connection/cols/map")}
                for name, d in sources.items()}
    calcs = {name: {c.get("name")[1:-1] for c in d.findall("column") if c.find("calculation") is not None}
             for name, d in sources.items()}
    sheets = {ws.get("name"): ws for ws in root.iter("worksheet")}
    page_of = {v.sheet.name: page_name(p.key) for p in pages for v in p.views}

    # fields: present in the upload files, one table per worksheet, chart requirements
    for key in PAGE_KEYS:
        m = ctx.models[key]
        for local, value in mappings[m.ds].items():
            sheet, column = value[1:-1].split("].[")
            if sheet not in m.by_sheet or not m.by_sheet[sheet].has(column):
                problems[page_name(key)].append(f"{local} -> {value} is not in {m.file_path.name}")
    used: dict[str, set[tuple[str, str]]] = {}
    for name, ws in sheets.items():
        ds = [d.get("name") for d in ws.find("table/view/datasources") if d.get("name") != "Parameters"]
        if len(ds) != 1:
            problems[page_of[name]].append(f"{name} uses {len(ds)} data sources")
            continue
        mapping = mappings[ds[0]]
        fields = _referenced(ws) - calcs[ds[0]] - {"Multiple Values", ":Measure Names"}
        missing = sorted(x for x in fields if x not in mapping)
        if missing:
            problems[page_of[name]].append(f"{name} uses fields not in its data source: {missing}")
        owners = {mapping[x][1:].split("]")[0] for x in fields if x in mapping}
        if len(owners) > 1:
            problems[page_of[name]].append(f"{name} uses fields from more than one table: {sorted(owners)}")
        used[name] = {tuple(mapping[x][1:-1].split("].[")) for x in fields if x in mapping}
    for chart in CHARTS:
        names = CHART_SHEETS.get((chart.dashboard, chart.name))
        where = page_name(chart.dashboard)
        if not names:
            problems[where].append(f"chart requirement ({chart.name}) has no worksheet")
            continue
        drawn = set().union(*(used.get(n, set()) for n in names))
        missing = [x for x in chart.fields if (chart.export, x) not in drawn]
        if missing:
            problems[where].append(f"chart requirement ({chart.name}): not used: {missing}")

    # pages: footer, navigation, parameter controls, label versions, every worksheet on one page
    dashboards = {d.get("name"): d for d in root.iter("dashboard")}
    windows = list(root.iter("window"))
    window_ids = {w.get("name"): w.find("simple-id").get("uuid") for w in windows if w.get("class") == "dashboard"}
    targets = {f'tabdoc:goto-sheet window-id="{window_ids.get(page_name(k))}"' for k in PAGE_KEYS}
    placed: dict[str, int] = {}
    for page in pages:
        name = page_name(page.key)
        d = dashboards.get(name)
        if d is None:
            problems[name].append("dashboard missing")
            continue
        zones = {z.get("name") for z in d.iter("zone") if z.get("name") and z.get("type-v2") is None}
        for z in zones:
            placed[z] = placed.get(z, 0) + 1
        if page.footer not in zones or "provisional_note" not in "".join(
                r.text or "" for r in sheets[page.footer].iter("run")):
            problems[name].append("no footer with the provisional label")
        texts = " ".join(r.text or "" for z in d.iter("zone") if z.get("type-v2") == "text" for r in z.iter("run"))
        if FOOTER_TEXT not in texts or (page.key == "6" and SIMULATION_TEXT.strip() not in texts):
            problems[name].append("footer text missing")
        buttons = list(d.iter("button"))
        if {b.get("action") for b in buttons} != targets or len(buttons) != len(PAGE_KEYS):
            problems[name].append("navigation buttons do not reach every page's window")
        current = [b.find("button-visual-state/caption").text for b in buttons
                   if b.find("button-visual-state/format").get("value") == TEAL]
        if current != [SHORT[page.key]]:
            problems[name].append("the current page's button is not the only teal one")
        controls = {z.get("param")[len("[Parameters]."):][1:-1] for z in d.iter("zone")
                    if z.get("type-v2") == "paramctrl"}
        needed = {p for v in page.views for p in v.sheet.params}
        if needed - controls:
            problems[name].append(f"parameters used without a control on the page: {sorted(needed - controls)}")
    for name in sheets:
        if placed.get(name) != 1:
            problems[page_of[name]].append(f"{name} is on {placed.get(name, 0)} pages, not 1")
        if not name.endswith("Footer") and "Labels: " not in "".join(
                r.text or "" for r in sheets[name].find("layout-options").iter("run")):
            problems[page_of[name]].append(f"{name}: the title does not state the label version")
    visible = [w.get("name") for w in windows if w.get("hidden") != "true"]
    if visible != [page_name(k) for k in PAGE_KEYS]:
        problems["workbook"].append(f"visible tabs are not the seven pages in order: {visible}")
    if [w.get("name") for w in windows if w.get("maximized")] != [page_name("1")]:
        problems["workbook"].append("the workbook does not open on the Executive Overview")

    # layout: canvas, fit, legends, room for every sheet, panes matched to their measure's axis
    for page in pages:
        name = page_name(page.key)
        d = dashboards[name]
        size = d.find("size").attrib
        if (size.get("minwidth"), size.get("minheight")) != (str(WIDTH), str(page.height)) or \
                size.get("maxheight") != str(page.height) or page.height not in (HEIGHT, HEIGHT_D4):
            problems[name].append(f"the page is not fixed at 1400 x {page.height}")
        window = next(w for w in windows if w.get("name") == name)
        for vp in window.iter("viewpoint"):
            if vp.find("zoom") is None:
                problems[name].append(f"{vp.get('name')} has no fit setting")
        legends = {z.get("name") for z in d.iter("zone") if z.get("type-v2") == "color"}
        by_name = {v.sheet.name: v for v in page.views}
        for z in d.iter("zone"):      # a legend laid out in rows cuts labels longer than about 14 characters
            if z.get("type-v2") != "color" or z.get("leg-item-layout") == "vert":
                continue
            sheet = by_name[z.get("name")].sheet
            field = z.get("param")[len(sheet.m.ds) + 3:]
            if field == "[:Measure Names]":
                labels = [sheet.m.measure_names[sheet.m.q(i)] for i in sheet.instances
                          if sheet.m.q(i) in sheet.m.measure_names]
            else:
                labels = list(sheet.m.palettes.get(field, {}))
            long = [x for x in labels if len(x) > LEGEND_LABEL_MAX and x not in LEGEND_SEEN_WHOLE]
            if long:
                problems[name].append(f"{z.get('name')}: legend labels Tableau would cut: {long}")
        for v in page.views:
            sheet_name = v.sheet.name
            colours = {c for p_ in v.panes for kind, c in p_.encodings if kind == "color"}
            needs = [c for c in colours if c.endswith("[:Measure Names]") or
                     len(v.sheet.m.palettes.get(c[len(v.sheet.m.ds) + 3:], {})) > 1]
            if needs and sheet_name not in legends and sheet_name not in LEGEND_EXEMPT:
                problems[name].append(f"{sheet_name}: colour carries meaning but has no legend")
            zone = next((z for z in d.iter("zone") if z.get("name") == sheet_name and z.get("type-v2") is None), None)
            if zone is not None and not sheet_name.endswith("Footer"):
                if int(zone.get("h")) * page.height / 100000 < 99.5:
                    problems[name].append(f"{sheet_name} is under 100 px tall")
            for shelf in ("rows", "cols"):
                text = sheets[sheet_name].find(f"table/{shelf}").text or ""
                if " + " in text:
                    wanted = "y-axis-name" if shelf == "rows" else "x-axis-name"
                    wrong = [p_ for p_ in sheets[sheet_name].iter("pane") if p_.get("id") and p_.get(wanted) is None]
                    if wrong:
                        problems[name].append(f"{sheet_name}: panes not matched to their {shelf} measures")
    for d in sources.values():
        declared = {c.get("name") for c in d.findall("column-instance")}
        for enc in d.iter("encoding"):
            if enc.get("field") != "[:Measure Names]" and enc.get("field") not in declared:
                problems["workbook"].append(f"palette field {enc.get('field')} of {d.get('caption')} is not declared")

    # colours: orange only for the selected value; holiday-seasonal purple; every colour field has a palette
    for d in sources.values():
        for enc in d.iter("encoding"):
            for mp in enc.iter("map"):
                if mp.get("to", "").lower() == ORANGE:
                    problems["workbook"].append(f"orange in a palette of {d.get('caption')}")
                if any(b.text == quoted("holiday-seasonal") for b in mp.iter("bucket")) and mp.get("to") != PURPLE:
                    problems["workbook"].append(f"holiday-seasonal is not purple in {d.get('caption')}")
    for name, ws in sheets.items():
        if any((c.text or "").lower() == ORANGE for c in ws.iter("color")):
            problems[page_of[name]].append(f"{name}: orange in a colour range")
        for col in {e.get("column") for e in ws.iter("color") if e.get("column")}:
            ds_name, instance_name = col[1:].split("].", 1)
            palettes = {enc.get("field") for enc in sources[ds_name].iter("encoding")}
            continuous = any(enc.get("field") == col for enc in ws.iter("encoding"))
            if instance_name not in palettes and not continuous:
                problems[page_of[name]].append(f"{name}: colour field {instance_name} has no palette")

    # parameters: config.yaml, display labels, simulator defaults
    params = {c.get("name")[1:-1]: c for c in sources["Parameters"].findall("column")}
    cfg = ctx.cfg
    snaps = analysis_snapshots(cfg)
    for name, members, default in (
            ("p_threshold", [str(int(x)) for x in cfg["snapshots"]["inactivity_thresholds_days"]],
             str(int(cfg["inactivity"]["primary_threshold_days"]))),
            ("p_snapshot", [f"#{s}#" for s in snaps], f"#{snaps[-1]}#"),
            ("p_category_type", [quoted(v) for v in ("All", *TYPES)], quoted("All"))):
        p = params[name]
        if [x.get("value") for x in p.iter("member")] != members or p.get("value") != default:
            problems["workbook"].append(f"{name}: members or default differ from config.yaml")
    for name, p in params.items():
        aliases = {x.get("value"): x.get("alias") for x in p.iter("member")}
        if aliases and aliases.get(p.get("value")) != p.get("alias"):
            problems["workbook"].append(f"{name}: the control would not show the current value's label")
    for t in ctx.models["3"].tables:
        if t.has("snapshot_date") and not set(snaps) <= iso_dates(t.values["snapshot_date"]):
            problems[page_name("3")].append(f"{t.sheet}: no rows for some p_snapshot members")
    note = next(iter(ctx.models["1"].by_sheet["m_data_lineage"].values["provisional_note"]))
    if note != source_label(cfg):
        problems["workbook"].append("provisional note in the upload files differs from source_label()")

    # simulator: the same arithmetic as its fields, against the export's validation row (guide Section 8)
    defaults = {n: float(params[n].get("value")) for n in ("p_effect_pts", "p_margin_pct", "p_redemption_pct",
                                                           "p_purchase_value", "p_discount", "p_contact_cost",
                                                           "p_depth_pct")}
    m6 = ctx.models["6"]
    control = next(r["control_rate"] for r in m6.by_sheet["d6_control_rates"].records
                   if round(r["depth"] * 100) == defaults["p_depth_pct"])
    expected = [r["net_contribution_per_1000_accounts"] for r in m6.by_sheet["d6_profit_sensitivity"].records
                if abs(r["discount"] - defaults["p_discount"]) < 1e-9 and round(r["depth"] * 100) ==
                defaults["p_depth_pct"] and abs(r["assumed_effect"] * 100 - defaults["p_effect_pts"]) < 1e-9]
    simulated = simulate(control, defaults)
    if len(expected) != 1 or abs(simulated - expected[0]) > 0.01:
        problems[page_name("6")].append(f"simulator gives {simulated:.2f} per 1,000, the export {expected}")
    for name, (_, formula, _) in SIM.items():
        if m6.calcs[name].formula != formula.replace("{control_rate}", m6.f("d6_control_rates", "control_rate")):
            problems[page_name("6")].append(f"simulator field {name} differs from the guide")
    return problems


def main() -> int:
    cfg = load_config()
    folder = upload_folder(cfg)
    missing = [upload_file_name(k) for k in PAGE_KEYS if not (folder / upload_file_name(k)).is_file()]
    if missing:
        print(f"Missing upload files {missing}: run the pipeline stage dashboard_exports first.")
        return 1
    if not schema_intact():
        print(f"{SCHEMA.relative_to(PROJECT_ROOT)} differs from Tableau's published schema (SHA-256).")
        return 1
    content, ctx, pages = build(cfg, folder)
    packed, _, _ = package_bytes(cfg)
    pkg = package_path()
    if not pkg.is_file() or pkg.read_bytes() != packed:
        pkg.write_bytes(packed)
    pkg_problems = package_problems(packed, cfg)
    out = output_path()
    out.parent.mkdir(parents=True, exist_ok=True)
    changed = not out.is_file() or out.read_bytes() != content
    if changed:
        out.write_bytes(content)
    issues = validate(out)
    problems = check(content, ctx, pages)
    print(f"{out.relative_to(PROJECT_ROOT).as_posix()}: {len(content):,} bytes" + ("" if changed else " (unchanged)"))
    print(f"  {len(pages)} pages, {sum(len(p.views) for p in pages)} worksheets (tabs hidden), {len(ctx.params)} "
          f"parameters, {len(ctx.models)} data sources; format version {VERSION}")
    print(f"  published schema {SCHEMA.name}: " + ("valid" if not issues else f"{len(issues)} problem(s)"))
    for issue in issues[:40]:
        severity, line, pos, message = issue.split("|", 3)
        print(f"    {severity} line {line}:{pos} {message}")
    for name, found in problems.items():
        print(f"  {name}: " + ("pass" if not found else "FAIL"))
        for p in found:
            print(f"    {p}")
    print(f"{pkg.relative_to(PROJECT_ROOT).as_posix()}: {len(packed):,} bytes; workbook and the seven upload files, "
          "no local paths or account details: " + ("pass" if not pkg_problems else "FAIL"))
    for p in pkg_problems:
        print(f"    {p}")
    return 0 if not issues and not any(problems.values()) and not pkg_problems else 1


if __name__ == "__main__":
    sys.exit(main())
