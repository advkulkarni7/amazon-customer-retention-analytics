"""Phase 11 Excel workbook: the campaign calculator with live formulas (spec Sections 21-22).

`build_workbook` writes every output as an Excel formula over labelled input cells
(openpyxl writes formulas without cached values). `recalculate_with_excel` opens the
file in Excel through PowerShell COM, recalculates and saves it, so the cached values
exist; `compare_with_python` then reads them back and checks every output against the
Python calculator (`src/economics.py`): money to the cent, rates and ratios to 1e-9,
sample sizes exactly. Colour convention: blue = editable input, green = link to another
sheet, black = formula; yellow fill = key assumption.
"""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from openpyxl import Workbook, load_workbook
from openpyxl.chart import Reference, ScatterChart, Series
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.workbook.defined_name import DefinedName

FONT = "Arial"
BLUE, GREEN, BLACK, WHITE = "0000FF", "008000", "000000", "FFFFFF"
NAVY, SLATE, YELLOW = "1F3A5F", "E7ECF2", "FFFF00"
MONEY, RATE, COUNT, RATIO = "$#,##0.00;($#,##0.00);-", "0.00%", "#,##0", "0.00"
MONEY_TOL, RATE_TOL = 0.005, 1e-9


@dataclass
class Check:
    """One output compared between Excel and Python."""
    label: str
    sheet: str
    cell: str
    python: Any
    kind: str           # money | rate | count | text


def _style(cell, value=None, *, color=BLACK, bold=False, fmt=None, fill=None, italic=False, wrap=False):
    if value is not None:
        cell.value = value
    cell.font = Font(name=FONT, color=color, bold=bold, italic=italic, size=10)
    if fmt:
        cell.number_format = fmt
    if fill:
        cell.fill = PatternFill("solid", fgColor=fill)
    if wrap:
        cell.alignment = Alignment(wrap_text=True, vertical="top")
    return cell


def _header(ws, row: int, labels: list[str]) -> None:
    for j, label in enumerate(labels, start=1):
        c = _style(ws.cell(row, j), label, color=WHITE, bold=True, fill=NAVY, wrap=True)
        c.alignment = Alignment(wrap_text=True, vertical="center")
    ws.row_dimensions[row].height = 42


def _effect_label(effect: float) -> str:
    points = 100 * effect
    return f"Effect +{points:g} {'pt' if abs(points - 1) < 1e-9 else 'pts'}"


def _name(wb, name: str, ref: str) -> None:
    wb.defined_names[name] = DefinedName(name, attr_text=ref)


def build_workbook(path: Path, *, label: str, assumptions: dict, observed: dict, depths: list[dict],
                   scenarios: list[dict], sensitivity: list[dict], break_even: list[dict], curve_effects: list[float],
                   curve_discount: float, discounts: list[float], experiment: dict, sizing: dict) -> list[Check]:
    """Write the workbook and return the outputs to compare with Python after Excel recalculates it."""
    wb = Workbook()
    checks: list[Check] = []

    # ------------------------------------------------------------------ README
    ws = wb.active
    ws.title = "README"
    ws.column_dimensions["A"].width = 110
    lines = [
        ("Campaign economics workbook (Phase 11)", True),
        (label, True),
        ("Category labels: merged gift-card labels (D-046). Aggregates only; no customer records.", False),
        ("", False),
        ("What this is: a calculator for a hypothetical win-back campaign. Every output is a live formula; change an "
         "input and the workbook recalculates. Simulated results are not realized savings.", False),
        ("Observed inputs (green on the Inputs sheet) come from the pipeline with no new intervention: the control "
         "purchase rate is the share of accounts selected at each targeting depth in the Phase 9 replenishable backtest "
         "that bought in their selected category within the experiment's outcome window; the purchase value is spending "
         "per category purchase-day.", False),
        ("Assumptions (blue on yellow) are not observed: contact cost, contribution margin, discount, redemption and "
         "treatment effect. Change them to explore scenarios.", False),
        ("", False),
        ("Sheets: Inputs; Scenarios (test scenarios, including the owner's worked example); Sensitivity (every depth x "
         "discount x assumed effect); Profit curve (net contribution by accounts targeted, chart); Break-even; Sample "
         "size (experiment sizing); Cross-check (Excel against the Python calculator).", False),
        ("Colours: blue text = editable input; green text = link to another sheet; black text = formula; yellow fill = "
         "key assumption.", False),
        ("Formulas: incremental contribution = N(p_t - p_c)*V*m - N*p_t*r*d - N*c; break-even p_t = (p_c*V*m + c) / "
         "(V*m - r*d), 'none' when V*m <= r*d (every extra purchase then loses money on the coupon). A break-even rate "
         "above 100% cannot be reached. Lifts and effects are absolute changes in the purchase rate.", False),
    ]
    for i, (text, bold) in enumerate(lines, start=1):
        _style(ws.cell(i, 1), text, bold=bold, wrap=True)

    # ------------------------------------------------------------------ Inputs
    ws = wb.create_sheet("Inputs")
    for col, width in zip("ABCD", (52, 16, 22, 70)):
        ws.column_dimensions[col].width = width
    _style(ws["A1"], "Inputs", bold=True)
    _style(ws["A2"], label, italic=True)
    _style(ws["A4"], "Assumptions (labelled, not observed): edit the blue cells", bold=True)
    rows = [("Contact cost per account ($)", "ContactCost", assumptions["contact_cost"], MONEY,
             "Owner's worked example"),
            ("Contribution margin", "Margin", assumptions["contribution_margin"], RATE, "Owner's worked example"),
            ("Coupon redemption rate among treated purchasers", "Redemption", assumptions["redemption_rate"], RATE,
             "Owner's worked example: full redemption"),
            ("Discount per coupon for the Profit curve sheet ($)", "CurveDiscount", curve_discount, MONEY,
             "Choose any value; 0 = reminder without a discount")]
    for i, (text, name, value, fmt, note) in enumerate(rows, start=5):
        _style(ws.cell(i, 1), text)
        _style(ws.cell(i, 2), value, color=BLUE, fmt=fmt, fill=YELLOW)
        _style(ws.cell(i, 4), note, italic=True)
        _name(wb, name, f"Inputs!$B${i}")
    _style(ws["A10"], "Observed with no new intervention (from the pipeline)", bold=True)
    obs_rows = [("Average purchase value ($ per category purchase-day)", "PurchaseValue", observed["mean_spending"], MONEY),
                ("Standard deviation of purchase value ($)", "PurchaseValueSD", observed["sd_spending"], MONEY),
                ("Median purchase value ($), context only", None, observed["median_spending"], MONEY),
                ("Outcome window (days)", "WindowDays", observed["outcome_window_days"], COUNT),
                ("Candidate accounts in the backtest", "CandidateAccounts", observed["candidate_accounts"], COUNT)]
    for i, (text, name, value, fmt) in enumerate(obs_rows, start=11):
        _style(ws.cell(i, 1), text)
        _style(ws.cell(i, 2), value, color=GREEN, fmt=fmt, fill=SLATE)
        if name:
            _name(wb, name, f"Inputs!$B${i}")
    _style(ws["D11"], observed["value_note"], italic=True, wrap=True)
    _style(ws["D15"], observed["candidate_note"], italic=True, wrap=True)
    _header(ws, 17, ["Targeting depth (share of candidate accounts)", "Accounts targeted",
                     "Observed control purchase rate (outcome window)", "Rate among accounts added since the previous depth"])
    first_depth_row = 18
    for i, d in enumerate(depths):
        r = first_depth_row + i
        _style(ws.cell(r, 1), d["depth"], color=GREEN, fmt="0%", fill=SLATE)
        _style(ws.cell(r, 2), d["accounts"], color=GREEN, fmt=COUNT, fill=SLATE)
        _style(ws.cell(r, 3), d["control_rate"], color=GREEN, fmt=RATE, fill=SLATE)
        _style(ws.cell(r, 4), d["added_accounts_rate"], color=GREEN, fmt=RATE, fill=SLATE)
    last_depth_row = first_depth_row + len(depths) - 1
    _name(wb, "DepthList", f"Inputs!$A${first_depth_row}:$A${last_depth_row}")
    _name(wb, "DepthAccounts", f"Inputs!$B${first_depth_row}:$B${last_depth_row}")
    _name(wb, "DepthRates", f"Inputs!$C${first_depth_row}:$C${last_depth_row}")

    x0 = last_depth_row + 2
    _style(ws.cell(x0, 1), "Experiment assumptions (labelled)", bold=True)
    exp_rows = [("Significance level (two-sided)", "Alpha", experiment["alpha"], RATE),
                ("Power", "Power", experiment["power"], RATE),
                ("Arms (A control, B reminder, C reminder with discount)", "Arms", experiment["arms"], COUNT),
                ("Secondary comparisons (Holm)", "SecondaryComparisons", experiment["secondary_comparisons"], COUNT),
                ("Reference purchase rate, arm 1 (owner's example)", "RefRate1", experiment["reference_rates"][0], RATE),
                ("Reference purchase rate, arm 2 (owner's example)", "RefRate2", experiment["reference_rates"][1], RATE),
                ("Targeting depth for the panel-based sizing", "DesignDepth", experiment["design_depth"], "0%"),
                ("Assumed lift of C over B (absolute)", "AssumedLift", experiment["assumed_lift"], RATE),
                ("Discount per coupon in arm C ($)", "ArmCDiscount", experiment["discount"], MONEY)]
    for i, (text, name, value, fmt) in enumerate(exp_rows, start=x0 + 1):
        _style(ws.cell(i, 1), text)
        _style(ws.cell(i, 2), value, color=BLUE, fmt=fmt, fill=YELLOW)
        _name(wb, name, f"Inputs!$B${i}")

    # --------------------------------------------------------------- Scenarios
    ws = wb.create_sheet("Scenarios")
    _style(ws["A1"], "Test scenarios: inputs (blue) and live outputs", bold=True)
    _style(ws["A2"], label, italic=True)
    heads = ["Scenario", "Accounts N", "Contact cost c ($)", "Purchase value V ($)", "Margin m", "Discount d ($)",
             "Redemption r", "Control rate p_c", "Treatment rate p_t", "Control purchases", "Treatment purchases",
             "Incremental purchases", "Incremental spending ($)", "Contribution before costs ($)", "Coupon cost ($)",
             "Contact cost ($)", "Net incremental contribution ($)", "Marketing ROI", "Break-even p_t",
             "Break-even lift (points of rate)"]
    _header(ws, 4, heads)
    ws.column_dimensions["A"].width = 40
    for j in range(2, len(heads) + 1):
        ws.column_dimensions[get_column_letter(j)].width = 15
    out_keys = [("J", "control_purchases", COUNT, "count"), ("K", "treatment_purchases", COUNT, "count"),
                ("L", "incremental_purchases", COUNT, "count"), ("M", "incremental_spending", MONEY, "money"),
                ("N", "contribution_before_costs", MONEY, "money"), ("O", "coupon_cost", MONEY, "money"),
                ("P", "contact_cost_total", MONEY, "money"), ("Q", "net_contribution", MONEY, "money"),
                ("R", "roi", RATIO, "rate"), ("S", "break_even_rate", RATE, "rate"), ("T", "break_even_lift", RATE, "rate")]
    for i, s in enumerate(scenarios, start=5):
        _style(ws.cell(i, 1), s["name"])
        for j, (key, fmt) in enumerate([("accounts", COUNT), ("contact_cost", MONEY), ("purchase_value", MONEY),
                                        ("margin", RATE), ("discount", MONEY), ("redemption", RATE),
                                        ("control_rate", RATE), ("treatment_rate", RATE)], start=2):
            _style(ws.cell(i, j), s[key], color=BLUE, fmt=fmt)
        f = {
            "J": f"=B{i}*H{i}", "K": f"=B{i}*I{i}", "L": f"=K{i}-J{i}", "M": f"=L{i}*D{i}", "N": f"=M{i}*E{i}",
            "O": f"=K{i}*G{i}*F{i}", "P": f"=B{i}*C{i}", "Q": f"=N{i}-O{i}-P{i}",
            "R": f'=IF(O{i}+P{i}=0,"",Q{i}/(O{i}+P{i}))',
            "S": f'=IF(D{i}*E{i}-G{i}*F{i}<=0,"none",(H{i}*D{i}*E{i}+C{i})/(D{i}*E{i}-G{i}*F{i}))',
            "T": f'=IF(ISNUMBER(S{i}),S{i}-H{i},"none")',
        }
        for col, key, fmt, kind in out_keys:
            _style(ws[f"{col}{i}"], f[col], fmt=fmt)
            value = s["outputs"][key]
            checks.append(Check(f"{s['name']}: {key}", "Scenarios", f"{col}{i}",
                                value if value is not None else ("none" if key.startswith("break_even") else ""),
                                "text" if value is None else kind))

    # ------------------------------------------------------------- Sensitivity
    ws = wb.create_sheet("Sensitivity")
    _style(ws["A1"], "Sensitivity: every targeting depth x discount x assumed treatment effect (live formulas)", bold=True)
    _style(ws["A2"], label, italic=True)
    heads = ["Discount d ($)", "Targeting depth", "Accounts targeted", "Observed control rate",
             "Assumed effect (absolute change in rate)",
             "Treatment rate", "Incremental purchases", "Incremental spending ($)", "Contribution before costs ($)",
             "Coupon cost ($)", "Contact cost ($)", "Net incremental contribution ($)", "Marketing ROI",
             "Break-even p_t", "Break-even lift", "Net per 1,000 targeted accounts ($)"]
    _header(ws, 4, heads)
    for j in range(1, len(heads) + 1):
        ws.column_dimensions[get_column_letter(j)].width = 15
    for i, row in enumerate(sensitivity, start=5):
        _style(ws.cell(i, 1), row["discount"], color=BLUE, fmt=MONEY)
        _style(ws.cell(i, 2), row["depth"], color=BLUE, fmt="0%")
        _style(ws.cell(i, 3), f"=INDEX(DepthAccounts,MATCH(B{i},DepthList,0))", color=GREEN, fmt=COUNT)
        _style(ws.cell(i, 4), f"=INDEX(DepthRates,MATCH(B{i},DepthList,0))", color=GREEN, fmt=RATE)
        _style(ws.cell(i, 5), row["effect"], color=BLUE, fmt=RATE)
        formulas = [(6, f"=D{i}+E{i}", RATE), (7, f"=C{i}*(F{i}-D{i})", COUNT), (8, f"=G{i}*PurchaseValue", MONEY),
                    (9, f"=H{i}*Margin", MONEY), (10, f"=C{i}*F{i}*Redemption*A{i}", MONEY),
                    (11, f"=C{i}*ContactCost", MONEY), (12, f"=I{i}-J{i}-K{i}", MONEY),
                    (13, f'=IF(J{i}+K{i}=0,"",L{i}/(J{i}+K{i}))', RATIO),
                    (14, f'=IF(PurchaseValue*Margin-Redemption*A{i}<=0,"none",'
                         f'(D{i}*PurchaseValue*Margin+ContactCost)/(PurchaseValue*Margin-Redemption*A{i}))', RATE),
                    (15, f'=IF(ISNUMBER(N{i}),N{i}-D{i},"none")', RATE),
                    (16, f'=IF(C{i}=0,"",L{i}/C{i}*1000)', MONEY)]
        for j, formula, fmt in formulas:
            _style(ws.cell(i, j), formula, fmt=fmt)
        o = row["outputs"]
        for col, key, kind in (("G", "incremental_purchases", "count"), ("H", "incremental_spending", "money"),
                               ("J", "coupon_cost", "money"), ("K", "contact_cost_total", "money"),
                               ("L", "net_contribution", "money"), ("M", "roi", "rate"),
                               ("N", "break_even_rate", "rate"), ("O", "break_even_lift", "rate"),
                               ("P", "net_contribution_per_1000_accounts", "money")):
            v = o[key]
            checks.append(Check(f"Sensitivity d={row['discount']:.2f} depth={row['depth']:.0%} effect={row['effect']:.0%}: "
                                f"{key}", "Sensitivity", f"{col}{i}",
                                v if v is not None else ("none" if key.startswith("break_even") else ""),
                                "text" if v is None else kind))

    # ------------------------------------------------------------ Profit curve
    ws = wb.create_sheet("Profit curve")
    _style(ws["A1"], "Net incremental contribution per 1,000 targeted accounts ($), at the discount set on the Inputs sheet",
           bold=True)
    _style(ws["A2"], label, italic=True)
    _style(ws["A3"], "Control rates are observed at each depth; the assumed effects (blue) are not observed.", italic=True)
    _header(ws, 5, ["Targeting depth", "Accounts targeted", "Observed control rate"]
            + [_effect_label(e) for e in curve_effects])
    _style(ws.cell(6, 1), "Assumed effect (absolute change in rate):", italic=True)
    for k, e in enumerate(curve_effects):
        _style(ws.cell(6, 4 + k), e, color=BLUE, fmt=RATE, fill=YELLOW)
    for col in range(1, 4 + len(curve_effects)):
        ws.column_dimensions[get_column_letter(col)].width = 16
    for i, d in enumerate(depths):
        r = 7 + i
        src = first_depth_row + i
        _style(ws.cell(r, 1), f"=Inputs!A{src}", color=GREEN, fmt="0%")
        _style(ws.cell(r, 2), f"=Inputs!B{src}", color=GREEN, fmt=COUNT)
        _style(ws.cell(r, 3), f"=Inputs!C{src}", color=GREEN, fmt=RATE)
        for k in range(len(curve_effects)):
            col = get_column_letter(4 + k)
            _style(ws.cell(r, 4 + k), f"=1000*({col}$6*PurchaseValue*Margin-($C{r}+{col}$6)*Redemption*CurveDiscount"
                                      f"-ContactCost)", fmt=MONEY)
            match = next((row for row in sensitivity if abs(row["discount"] - curve_discount) < 1e-9
                          and abs(row["depth"] - d["depth"]) < 1e-9 and abs(row["effect"] - curve_effects[k]) < 1e-9), None)
            if match is not None:
                checks.append(Check(f"Profit curve depth={d['depth']:.0%} effect={curve_effects[k]:.0%}: net per 1,000",
                                    "Profit curve", f"{col}{r}", match["outputs"]["net_contribution_per_1000_accounts"],
                                    "money"))
    last = 7 + len(depths) - 1
    chart = ScatterChart()
    chart.title = "Net incremental contribution per 1,000 targeted accounts"
    chart.style = 13
    chart.x_axis.title = "Targeting depth (share of candidate accounts)"
    chart.y_axis.title = "Net per 1,000 targeted accounts ($)"
    chart.x_axis.number_format = "0%"
    xs = Reference(ws, min_col=1, min_row=7, max_row=last)
    for k in range(len(curve_effects)):
        ys = Reference(ws, min_col=4 + k, min_row=7, max_row=last)
        series = Series(ys, xs, title=_effect_label(curve_effects[k]))
        series.marker.symbol = "circle"
        chart.series.append(series)
    chart.scatterStyle = "lineMarker"
    chart.roundedCorners = False
    chart.legend.overlay = False
    for title in (chart.title, chart.x_axis.title, chart.y_axis.title):
        title.overlay = False
    chart.x_axis.delete = False
    chart.y_axis.delete = False
    chart.height, chart.width = 9, 18
    ws.add_chart(chart, f"A{last + 3}")

    # -------------------------------------------------------------- Break-even
    ws = wb.create_sheet("Break-even")
    _style(ws["A1"], "Break-even lift: the increase in purchase rate a campaign needs to cover its coupons and contacts",
           bold=True)
    _style(ws["A2"], label, italic=True)
    _header(ws, 4, ["Targeting depth", "Observed control rate"] + [f"Break-even lift, d = ${d:.2f}" for d in discounts])
    _style(ws.cell(5, 1), "Discount per coupon ($):", italic=True)
    for k, d in enumerate(discounts):
        _style(ws.cell(5, 3 + k), d, color=BLUE, fmt=MONEY, fill=YELLOW)
    for col in range(1, 3 + len(discounts)):
        ws.column_dimensions[get_column_letter(col)].width = 18
    be_index = {(round(b["depth"], 6), round(b["discount"], 6)): b for b in break_even}
    for i, d in enumerate(depths):
        r = 6 + i
        src = first_depth_row + i
        _style(ws.cell(r, 1), f"=Inputs!A{src}", color=GREEN, fmt="0%")
        _style(ws.cell(r, 2), f"=Inputs!C{src}", color=GREEN, fmt=RATE)
        for k, disc in enumerate(discounts):
            col = get_column_letter(3 + k)
            _style(ws.cell(r, 3 + k), f'=IF(PurchaseValue*Margin-Redemption*{col}$5<=0,"none",'
                                      f'($B{r}*PurchaseValue*Margin+ContactCost)/(PurchaseValue*Margin-Redemption*{col}$5)-$B{r})',
                   fmt=RATE)
            b = be_index[(round(d["depth"], 6), round(disc, 6))]
            checks.append(Check(f"Break-even lift depth={d['depth']:.0%} d={disc:.2f}", "Break-even", f"{col}{r}",
                                "none" if b["break_even_lift"] is None else b["break_even_lift"],
                                "text" if b["break_even_lift"] is None else "rate"))

    # ------------------------------------------------------------- Sample size
    ws = wb.create_sheet("Sample size")
    ws.column_dimensions["A"].width = 64
    ws.column_dimensions["B"].width = 18
    ws.column_dimensions["C"].width = 60
    _style(ws["A1"], "Experiment sizing (two-sided test; pooled variance under the null; no continuity correction)",
           bold=True)
    _style(ws["A2"], label, italic=True)
    blocks = [
        ("1. Owner's reference: purchase rate p1 vs p2", [
            ("p1", "=RefRate1", RATE), ("p2", "=RefRate2", RATE),
            ("z for alpha", "=NORMSINV(1-Alpha/2)", "0.0000"), ("z for power", "=NORMSINV(Power)", "0.0000"),
            ("Pooled rate", "=(B5+B6)/2", RATE),
            ("Accounts per arm (exact)", "=(B7*SQRT(2*B9*(1-B9))+B8*SQRT(B5*(1-B5)+B6*(1-B6)))^2/(B6-B5)^2", "#,##0.00"),
            ("Accounts per arm (rounded up)", "=ROUNDUP(B10-0.000000001,0)", COUNT),
            ("All arms", "=Arms*B11", COUNT)]),
        ("2. Panel-based: observed control rate at the design depth vs the assumed lift", [
            ("p1 (observed control rate)", "=INDEX(DepthRates,MATCH(DesignDepth,DepthList,0))", RATE),
            ("p2 = p1 + assumed lift", "=B15+AssumedLift", RATE), ("Pooled rate", "=(B15+B16)/2", RATE),
            ("Accounts per arm (exact)", "=(B7*SQRT(2*B17*(1-B17))+B8*SQRT(B15*(1-B15)+B16*(1-B16)))^2/(B16-B15)^2",
             "#,##0.00"),
            ("Accounts per arm (rounded up)", "=ROUNDUP(B18-0.000000001,0)", COUNT), ("All arms", "=Arms*B19", COUNT),
            ("Per arm at the first Holm step for secondary comparisons (alpha / comparisons)",
             "=ROUNDUP((NORMSINV(1-Alpha/SecondaryComparisons/2)*SQRT(2*B17*(1-B17))+B8*SQRT(B15*(1-B15)+B16*(1-B16)))^2"
             "/(B16-B15)^2-0.000000001,0)", COUNT)]),
        ("3. Primary outcome: contribution per randomized account, C vs B", [
            ("B: purchase rate (= p1)", "=B15", RATE), ("C: purchase rate (= p2)", "=B16", RATE),
            ("B: mean contribution per account ($)", "=B24*PurchaseValue*Margin-ContactCost", MONEY),
            ("B: variance per account", "=B24*Margin^2*(PurchaseValueSD^2+PurchaseValue^2)-(B24*PurchaseValue*Margin)^2",
             "#,##0.0000"),
            ("C: mean contribution per account ($)", "=B25*(PurchaseValue*Margin-Redemption*ArmCDiscount)-ContactCost", MONEY),
            ("C: variance per account",
             "=B25*(Margin^2*(PurchaseValueSD^2+PurchaseValue^2)-2*Margin*ArmCDiscount*PurchaseValue*Redemption"
             "+ArmCDiscount^2*Redemption)-(B25*(PurchaseValue*Margin-Redemption*ArmCDiscount))^2", "#,##0.0000"),
            ("Difference C - B ($ per account)", "=B28-B26", MONEY),
            ("Accounts per arm (exact)", "=(B7+B8)^2*(B27+B29)/B30^2", "#,##0.00"),
            ("Accounts per arm (rounded up)", "=ROUNDUP(B31-0.000000001,0)", COUNT), ("All arms", "=Arms*B32", COUNT)]),
    ]
    row = 4                          # block 1 starts in row 5, block 2 in row 15, block 3 in row 24
    for _, items in blocks:
        for label_text, formula, fmt in items:
            row += 1
            _style(ws.cell(row, 1), label_text)
            _style(ws.cell(row, 2), formula, fmt=fmt)
        row += 2
    # Block titles sit in column C beside each block's first row.
    for title, first in (("1. Owner's reference: purchase rate p1 vs p2", 5),
                         ("2. Panel-based: observed control rate at the design depth vs the assumed lift", 15),
                         ("3. Primary outcome: contribution per randomized account, C vs B", 24)):
        _style(ws.cell(first, 3), title, bold=True, wrap=True)
    for text, cell, key, kind in (("Reference: accounts per arm (exact)", "B10", "reference_exact", "rate"),
                                  ("Reference: accounts per arm", "B11", "reference_per_arm", "count"),
                                  ("Reference: all arms", "B12", "reference_total", "count"),
                                  ("Panel-based: control rate", "B15", "panel_p1", "rate"),
                                  ("Panel-based: accounts per arm", "B19", "panel_per_arm", "count"),
                                  ("Panel-based: Holm first step per arm", "B21", "panel_holm_per_arm", "count"),
                                  ("Contribution: difference per account", "B30", "contribution_delta", "money"),
                                  ("Contribution: accounts per arm", "B32", "contribution_per_arm", "count")):
        checks.append(Check(text, "Sample size", cell, sizing[key], kind))

    # ------------------------------------------------------------- Cross-check
    ws = wb.create_sheet("Cross-check")
    for col, width in zip("ABCDEF", (70, 18, 18, 14, 12, 10)):
        ws.column_dimensions[col].width = width
    _style(ws["A1"], "Excel formulas against the Python calculator (src/economics.py)", bold=True)
    _style(ws["A2"], "Python values are written by the pipeline as fixed numbers; Excel values are live formulas. "
                     "Money must agree to the cent; rates and ratios to 1e-9; sample sizes exactly.", italic=True, wrap=True)
    _header(ws, 4, ["Output", "Excel (live)", "Python (fixed)", "Difference", "Tolerance", "Result"])
    numeric = [c for c in checks if c.kind != "text"]
    for i, c in enumerate(numeric, start=5):
        ref = f"'{c.sheet}'!{c.cell}" if " " in c.sheet or "-" in c.sheet else f"{c.sheet}!{c.cell}"
        tol = MONEY_TOL if c.kind == "money" else (0 if c.kind == "count" and float(c.python).is_integer() else RATE_TOL)
        fmt = MONEY if c.kind == "money" else (RATE if c.kind == "rate" else "#,##0.00")
        _style(ws.cell(i, 1), c.label)
        _style(ws.cell(i, 2), f"={ref}", color=GREEN, fmt=fmt)
        _style(ws.cell(i, 3), float(c.python), color=BLUE, fmt=fmt)
        _style(ws.cell(i, 4), f"=B{i}-C{i}", fmt="0.000000000")
        _style(ws.cell(i, 5), tol if tol else 1e-9, fmt="0.000000000")
        _style(ws.cell(i, 6), f'=IF(ABS(D{i})<=E{i},"agree","DIFFER")')
    last = 4 + len(numeric)
    _style(ws["H4"], "Summary", bold=True)
    _style(ws["H5"], f'=IF(COUNTIF(F5:F{last},"DIFFER")=0,"All "&COUNTA(F5:F{last})&" outputs agree",'
                     f'COUNTIF(F5:F{last},"DIFFER")&" outputs differ")', bold=True)
    ws.column_dimensions["H"].width = 30

    for sheet in wb.worksheets:
        sheet.sheet_view.showGridLines = sheet.title in ("Sensitivity", "Scenarios", "Cross-check")
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return checks


def recalculate_with_excel(path: Path, timeout: int = 300) -> tuple[bool, str]:
    """Open the workbook in Excel (PowerShell COM), recalculate everything and save, so the file carries cached
    values. Returns (succeeded, message). Windows with Excel installed only."""
    if os.name != "nt":
        return False, "Excel recalculation needs Windows with Excel installed"
    target = str(Path(path).resolve()).replace("'", "''")
    script = (
        "$ErrorActionPreference = 'Stop'; $x = New-Object -ComObject Excel.Application; "
        "try { $x.Visible = $false; $x.DisplayAlerts = $false; "
        f"$wb = $x.Workbooks.Open('{target}'); $x.CalculateFull(); $wb.Save(); $wb.Close($false) }} "
        "finally { $x.Quit(); [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($x) }")
    try:
        done = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                              capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, f"Excel recalculation failed: {exc}"
    if done.returncode != 0:
        return False, f"Excel recalculation failed: {(done.stderr or done.stdout).strip()[:300]}"
    return True, "recalculated with Excel"


def compare_with_python(path: Path, checks: list[Check]) -> tuple[int, list[str], str | None]:
    """Read Excel's cached values and compare each with Python. Returns (compared, differences, cross-check summary)."""
    wb = load_workbook(path, data_only=True)
    differences: list[str] = []
    for c in checks:
        got = wb[c.sheet][c.cell].value
        want = c.python
        if c.kind == "text":
            ok = (got in (None, "")) if want in (None, "") else (isinstance(got, str) and got == want)
        elif not isinstance(got, (int, float)):
            ok = False
        elif c.kind == "money":
            ok = abs(got - want) < MONEY_TOL
        elif c.kind == "count" and float(want).is_integer():
            ok = abs(got - want) < 1e-9
        else:
            ok = abs(got - want) <= RATE_TOL * max(1.0, abs(want))
        if not ok:
            differences.append(f"{c.label}: Excel {got!r}, Python {want!r}")
    summary = wb["Cross-check"]["H5"].value
    return len(checks), differences, summary
