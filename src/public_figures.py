"""Phase 13: every number quoted in the public documents, computed from the pipeline (stage `public_figures`).

Stage
  public_figures  computes each figure in FIGURES from the database into
                  docs/public_figures.csv (with its source query, label version and
                  the provisional source label), checks the public documents
                  against it, and writes two generated reports:
                  reports/sensitivity_analysis.md (spec Section 24) and
                  reports/model_and_forecast_evaluation.md.

Documents quote a figure by writing its display text followed by an invisible tag:
    98.1%<!--fig:h1_flagged_share-->
`check_documents` verifies every tag against the file and that every other number in
the document is either a configured parameter (config.yaml: a choice, not a finding)
or structural (a year, a date, a decision ID, a section number). The project page
(index.html) is checked on its visible text: markup, scripts and styles are removed first.
"""

from __future__ import annotations

import csv
import html
import io
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.config import PROJECT_ROOT, source_label
from src.context import StageContext, StageError
from src.db import replace_if_changed

FIGURES_PATH = PROJECT_ROOT / "docs" / "public_figures.csv"
SENSITIVITY_PATH = PROJECT_ROOT / "reports" / "sensitivity_analysis.md"
EVALUATION_PATH = PROJECT_ROOT / "reports" / "model_and_forecast_evaluation.md"
PUBLIC_DOCUMENTS = ["README.md", "docs/executive_memo.md", "docs/case_study.md", "docs/resume_bullets.md",
                    "docs/methodology.md",
                    "docs/recommendations.md", "docs/walkthrough_script.md", "index.html"]
MERGED, ORIGINAL, NA = "merged gift-card labels", "original labels", "no category labels"
PRESENCE = "label presence only (the same under both label versions)"
A = "'analysis'"
SNAP = "DATE '{snapshot}'"


@dataclass(frozen=True)
class Figure:
    id: str
    description: str
    sql: str
    fmt: str
    label_version: str = MERGED


def _ae(col: str) -> str:
    return f"SELECT {col} FROM mart.active_elsewhere WHERE label_version = {A} AND snapshot_date = {SNAP}"


def _tp(col: str, category_set: str, approach: str = "extended_history") -> str:
    return (f"SELECT {col} FROM mart.targeting_policy WHERE label_version = {A} AND category_set = '{category_set}' "
            f"AND policy = 'one category per account' AND approach = '{approach}' AND volume_label = '{{accounts}} accounts'")


def _perf(col: str, model: str, objective: str = "annual") -> str:
    return (f"SELECT {col} FROM mart.model_performance WHERE label_version = {A} AND objective = '{objective}' "
            f"AND population = 'inactive' AND stage = 'benchmark' AND model = '{model}'")


def _sens(col: str, discount: str, effect: str = "{lift}", depth: str = "{design_depth}") -> str:
    return (f"SELECT {col} FROM mart.economics_sensitivity WHERE ABS(discount - {discount}) < 1e-9 "
            f"AND ABS(depth - {depth}) < 1e-9 AND ABS(assumed_effect - {effect}) < 1e-9")


def _be(col: str, discount: str, depth: str = "{design_depth}") -> str:
    return (f"SELECT {col} FROM mart.economics_break_even WHERE ABS(discount - {discount}) < 1e-9 "
            f"AND ABS(depth - {depth}) < 1e-9")


REP, STRICT = "replenishable (frozen typology)", "replenishable under both gap measures"
LATEST = ("(SELECT d.* FROM meta.dataset_summary AS d JOIN meta.pipeline_runs AS r USING (run_id) "
          "ORDER BY r.started_at DESC LIMIT 1)")

FIGURES: list[Figure] = [
    # Dataset: audited raw records versus analyzed records (specification Section 28)
    Figure("raw_records", "Audited raw purchase records", f"SELECT raw_records FROM {LATEST}", "int", NA),
    Figure("raw_participants", "Audited raw participants", f"SELECT survey_participants FROM {LATEST}", "int", NA),
    Figure("analyzed_records", "Analyzed purchase records", f"SELECT valid_records FROM {LATEST}", "int", NA),
    Figure("analyzed_shoppers", "Analyzed participants (shoppers)", f"SELECT valid_participants FROM {LATEST}", "int", NA),
    Figure("analysis_months", "Months in the analysis window", f"SELECT analysis_months FROM {LATEST}", "int", NA),
    Figure("analyzed_spending", "Analyzed spending, nominal dollars",
           f"SELECT valid_spending / 1e6 FROM {LATEST}", "musd2", NA),
    Figure("paper_values_checked", "Published values from the dataset paper recomputed and checked",
           "SELECT SUM(published_values) FROM mart.published_statistics", "int", ORIGINAL),
    Figure("panel_categories", "Core panel categories",
           f"SELECT COUNT(*) FROM core.category_panel WHERE label_version = {A} AND is_panel", "int"),
    Figure("missing_rate_first_year", "Records without a category, first year",
           "SELECT missing_category_rate FROM (SELECT YEAR(month_start) AS y, SUM(missing_category_records)::DOUBLE / "
           "SUM(records) AS missing_category_rate FROM mart.forecast_labelling WHERE records > 0 GROUP BY 1) ORDER BY y "
           "LIMIT 1", "pct2", PRESENCE),
    Figure("missing_rate_last_year", "Records without a category, last (partial) year",
           "SELECT missing_category_rate FROM (SELECT YEAR(month_start) AS y, SUM(missing_category_records)::DOUBLE / "
           "SUM(records) AS missing_category_rate FROM mart.forecast_labelling WHERE records > 0 GROUP BY 1) ORDER BY y "
           "DESC LIMIT 1", "pct2", PRESENCE),
    Figure("spend_change_nominal", "January–October 2022 vs 2021 spending, nominal",
           "SELECT nominal_change_pct / 100 FROM mart.period_trends WHERE period_type = 'January-October' AND year = 2022",
           "signed_pct2", NA),
    Figure("spend_change_real", "January–October 2022 vs 2021 spending, real (October 2022 dollars)",
           "SELECT real_change_pct / 100 FROM mart.period_trends WHERE period_type = 'January-October' AND year = 2022",
           "signed_pct2", NA),
    # Headline 1 (account level, D-009)
    Figure("h1_eligible_accounts", "Accounts with an eligible category relationship at the snapshot",
           _ae("eligible_accounts"), "int"),
    Figure("h1_flagged_accounts", "Accounts with a category inactive for 90+ days", _ae("accounts_with_inactive_category"),
           "int"),
    Figure("h1_flagged_share", "Share of eligible accounts flagged by the 90-day category rule",
           _ae("accounts_with_inactive_category::DOUBLE / eligible_accounts"), "pct1"),
    Figure("h1_active_elsewhere_accounts", "Flagged accounts with a purchase elsewhere in the last 90 days",
           _ae("accounts_inactive_category_active_elsewhere"), "int"),
    Figure("h1_active_elsewhere_share", "Share of flagged accounts with a purchase elsewhere in the last 90 days",
           _ae("accounts_inactive_category_active_elsewhere::DOUBLE / accounts_with_inactive_category"), "pct1"),
    Figure("h1_active_overall_share", "Share of eligible accounts with any purchase in the last 90 days",
           _ae("accounts_active_recently::DOUBLE / eligible_accounts"), "pct1"),
    Figure("h1_customer_rule_share", "Share of eligible accounts flagged by a customer-level 90-day rule",
           _ae("1 - accounts_active_recently::DOUBLE / eligible_accounts"), "pct1"),
    # Headline 2: seasonality
    Figure("panel_holiday_index", "Panel holiday index (Nov–Dec purchase-days per day vs Jan–Oct)",
           f"SELECT panel_index FROM mart.holiday_summary WHERE variant_order = 1 AND label_version = {A}", "f2"),
    Figure("categories_adjusted_index_2", "Panel categories with a panel-adjusted holiday index of at least 2.0",
           f"SELECT panel_categories_adjusted_at_threshold FROM mart.holiday_summary WHERE variant_order = 1 "
           f"AND label_version = {A}", "int"),
    Figure("calendar_adjusted_index", "Calendar panel-adjusted holiday index",
           f"SELECT calendar_adjusted_index FROM mart.holiday_summary WHERE variant_order = 1 AND label_version = {A}", "f1"),
    Figure("calendar_next_holiday_returners", "Calendar holiday buyers who bought again the next holiday",
           f"SELECT returned_next_holiday FROM mart.holiday_cohorts WHERE label_version = {A} AND category = 'CALENDAR' "
           "AND cohort = 'pooled'", "int"),
    Figure("calendar_skipped_jan_oct", "Of those, buyers with no calendar purchase in between (January–October)",
           f"SELECT returned_next_holiday_skipping_jan_oct FROM mart.holiday_cohorts WHERE label_version = {A} "
           "AND category = 'CALENDAR' AND cohort = 'pooled'", "int"),
    # Headline 3: shared accounts
    Figure("top_decile_shared_share", "Shared accounts in the latest top spending decile",
           "SELECT top_shared_share FROM mart.top_decile_sharing", "pct1", NA),
    Figure("all_shared_share", "Shared accounts among all participants", "SELECT base_shared_share FROM mart.top_decile_sharing",
           "pct1", NA),
    Figure("shared_over_representation", "Over-representation of shared accounts in the top decile",
           "SELECT over_representation FROM mart.top_decile_sharing", "f1", NA),
    # Headline 4: extended history
    Figure("history_return_with", "12-month return rate, one recent purchase-day, with earlier category history",
           f"SELECT return_rate_12m FROM mart.extended_history WHERE label_version = {A} AND snapshot_date = {SNAP} "
           "AND history_group = 'earlier category history'", "pct1"),
    Figure("history_return_without", "12-month return rate, one recent purchase-day, no earlier category history",
           f"SELECT return_rate_12m FROM mart.extended_history WHERE label_version = {A} AND snapshot_date = {SNAP} "
           "AND history_group = 'no earlier category history'", "pct1"),
    Figure("history_return_ratio", "Ratio of the two return rates",
           f"SELECT MAX(return_rate_12m) FILTER (WHERE history_group = 'earlier category history') / "
           f"MAX(return_rate_12m) FILTER (WHERE history_group = 'no earlier category history') FROM mart.extended_history "
           f"WHERE label_version = {A} AND snapshot_date = {SNAP}", "f1"),
    Figure("extended_auc_gain", "Paired AUC gain of the extended-history model (annual return)",
           f"SELECT auc_gain FROM mart.model_gains WHERE label_version = {A} AND objective = 'annual' "
           "AND subset = 'all relationships' AND model = 'extended_history'", "f4"),
    # Headline 5: what returners rebuy
    Figure("exact_product_share", "Returners who rebought a product from their history (complete product IDs)",
           f"SELECT exact_any::DOUBLE / returners_complete_ids FROM mart.same_product_returns WHERE label_version = {A} "
           f"AND snapshot_date = {SNAP}", "pct1"),
    # Models
    Figure("auc_recency", "Annual return AUC, recency", _perf("auc", "recency"), "f3"),
    Figure("auc_repeat_rate", "Annual return AUC, category repeat rate", _perf("auc", "category_repeat_rate"), "f3"),
    Figure("auc_extended", "Annual return AUC, extended-history model", _perf("auc", "extended_history"), "f3"),
    Figure("auc_behavioral", "Annual return AUC, customer behavioral model", _perf("auc", "behavioral"), "f3"),
    Figure("holiday_top10_rate", "Holiday model: top-10% holiday return rate", _perf("top10_return_rate", "seasonal", "holiday"),
           "pct1"),
    Figure("holiday_base_rate", "Holiday return rate, all inactive relationships", _perf("base_rate", "seasonal", "holiday"),
           "pct1"),
    # Targeting (D-052): replenishable first
    Figure("tgt_rep_categories", "Replenishable categories eligible at the snapshot", _tp("categories", REP), "int"),
    Figure("tgt_rep_accounts", "Accounts with an inactive replenishable category", _tp("candidates", REP), "int"),
    Figure("tgt_rep_extended", "Non-return precision, extended-history model, 500 accounts", _tp("precision", REP), "pct1"),
    Figure("tgt_rep_recency", "Non-return precision, recency, 500 accounts", _tp("precision", REP, "recency"), "pct1"),
    Figure("tgt_rep_population", "Population average non-return rate (no ranking)", _tp("baseline", REP), "pct1"),
    Figure("tgt_rep_gain", "Extended history minus recency", _tp("difference_vs_recency", REP), "pts1"),
    Figure("tgt_rep_gain_low", "Lower bound of the difference (95% bootstrap)", _tp("difference_ci_low", REP), "pts1"),
    Figure("tgt_strict_extended", "Stricter replenishable set: extended history", _tp("precision", STRICT), "pct1"),
    Figure("tgt_strict_recency", "Stricter replenishable set: recency", _tp("precision", STRICT, "recency"), "pct1"),
    # Forecasting
    Figure("forecast_categories", "Forecast panel categories",
           f"SELECT COUNT(*) FROM mart.forecast_panel WHERE label_version = {A}", "int"),
    Figure("forecast_blend_wape", "Blended forecast WAPE, the last evaluation period",
           f"SELECT wape FROM mart.forecast_accuracy WHERE label_version = {A} AND scope_order = 0 AND period_type = 'period' "
           "AND method_order = 4 ORDER BY period_order DESC LIMIT 1", "pct1"),
    Figure("forecast_type_wape", "Per-type method chosen on 2021: WAPE in the last evaluation period",
           f"SELECT evaluation_wape FROM mart.forecast_type_choice WHERE label_version = {A} AND scope_order = 0", "pct1"),
    # Campaign economics (simulated; labelled assumptions)
    Figure("purchase_value", "Observed spending per replenishable category purchase-day",
           "SELECT mean_spending FROM mart.economics_purchase_value", "usd2"),
    Figure("be_reminder", "Break-even lift, reminder without a discount", _be("break_even_lift", "0"), "pts2"),
    Figure("be_coupon2", "Break-even lift, $2 coupon, top 10%", _be("break_even_lift", "2"), "pts2"),
    Figure("coupon5_share", "Share of a purchase's contribution taken by a $5 coupon",
           _be("discount_share_of_unit_contribution", "5"), "pct0"),
    Figure("net1000_reminder", "Net per 1,000 targeted accounts: reminder only, top 10%, assumed lift",
           _sens("net_contribution_per_1000_accounts", "0"), "usd0"),
    Figure("net1000_coupon2", "Net per 1,000 targeted accounts: $2 coupon, top 10%, assumed lift",
           _sens("net_contribution_per_1000_accounts", "2"), "usd0"),
    Figure("net1000_coupon5", "Net per 1,000 targeted accounts: $5 coupon, top 10%, assumed lift",
           _sens("net_contribution_per_1000_accounts", "5"), "usd0"),
    Figure("control_rate_top10", "Observed 60-day control purchase rate, top 10% of accounts",
           "SELECT control_rate FROM mart.economics_control_rates WHERE ABS(depth - {design_depth}) < 1e-9", "pct1"),
    Figure("forecast_blend_wape_2020", "Blended forecast WAPE in 2020",
           f"SELECT wape FROM mart.forecast_accuracy WHERE label_version = {A} AND scope_order = 0 AND period = '2020' "
           "AND method_order = 4", "pct1"),
    Figure("forecast_prev_month_wape_2020", "Previous-month forecast WAPE in 2020",
           f"SELECT wape FROM mart.forecast_accuracy WHERE label_version = {A} AND scope_order = 0 AND period = '2020' "
           "AND method_order = 1", "pct1"),
    Figure("experiment_per_arm", "Accounts per arm, 10% vs 12% purchase rate",
           "SELECT accounts_per_arm FROM mart.experiment_sizing WHERE sizing_order = 1", "int", NA),
    Figure("experiment_total", "Accounts in three arms", "SELECT accounts_all_arms FROM mart.experiment_sizing "
           "WHERE sizing_order = 1", "int", NA),
]


def display(value: Any, fmt: str) -> str:
    v = float(value)
    minus = "−"
    if fmt == "int":
        return f"{v:,.0f}"
    if fmt in ("pct0", "pct1", "pct2"):
        return f"{100 * v:.{fmt[-1]}f}%"
    if fmt == "signed_pct2":
        return f"{100 * v:+.2f}%".replace("-", minus)
    if fmt in ("pts1", "pts2"):
        return f"{100 * v:+.{fmt[-1]}f} pts".replace("-", minus)
    if fmt == "usd0":
        return f"{minus if v < 0 else ''}${abs(v):,.0f}"
    if fmt == "usd2":
        return f"${v:,.2f}"
    if fmt == "musd2":
        return f"${v:,.2f} million"
    if fmt in ("f1", "f2", "f3", "f4"):
        return f"{v:.{fmt[-1]}f}"
    raise ValueError(fmt)


def compute(con, cfg: dict) -> list[dict]:
    params = {"snapshot": cfg["modeling"]["evaluation_snapshot"].isoformat(),
              "accounts": int(cfg["modeling"]["benchmark_accounts"]),
              "design_depth": float(cfg["economics"]["experiment"]["design_depth"]),
              "lift": float(cfg["economics"]["experiment"]["assumed_lift"])}
    rows = []
    for f in FIGURES:
        sql = f.sql.format(**params)
        result = con.execute(sql).fetchall()
        value = result[0][0] if result else None
        rows.append({"figure_id": f.id, "display": None if value is None else display(value, f.fmt), "value": value,
                     "format": f.fmt, "label_version": f.label_version, "description": f.description,
                     "source": " ".join(sql.split())})
    return rows


# --------------------------------------------------------------------------
# Document check (also used by tests/test_public_figures.py)
# --------------------------------------------------------------------------

TAG = re.compile(r"<!--fig:([a-z0-9_]+)-->")
STRUCTURAL = [
    r"\b\d{3,4} × \d{3,4}\b",                       # screen and canvas sizes (production settings)
    r"\bSHA-\d+\b", r"\bMD5\b",
    r"\b(?:January|February|March|April|May|June|July|August|September|October|November|December) \d{1,2}\b",
    r"```.*?```", r"`[^`]*`", r"<!--(?!fig:).*?-->", r"https?://\S+", r"\]\([^)]*\)",
    r"doi:\S+", r"arXiv \d+\.\d+", r"\b10\.\d{4,}/\S+", r"e-commerce 1\.0",
    r"\b\d{4}-\d{2}-\d{2}\b", r"\b(?:19|20)\d{2}(?:[–-](?:19|20)?\d{2})?\b",
    r"\b[DAR]-?\d{1,3}\b", r"\bPhases? \d+(?:[–-]\d+)?\b", r"\bSections? \d+(?:[–-]\d+)?\b",
    r"\bDashboards? \d(?:[–-]\d)?\b", r"\bHeadlines? \d(?:[–-]\d)?\b", r"\bStep \d+\b", r"\bpage \d\b",
    r"^\s*\d+\.\s", r"^#+\s*\d+(?:\.\d+)?\.?", r"\b\d+:\d{2}\b", r"\bper 1,000\b",
]
NUMBER = re.compile(r"(?<![\w.])[−+-]?\$?\d[\d,]*(?:\.\d+)?(?:%| pts?)?(?![\w])")


def _config_numbers(cfg: dict) -> set[float]:
    out: set[float] = set()

    def walk(x):
        if isinstance(x, bool):
            return
        if isinstance(x, (int, float)):
            out.update({float(x), round(float(x) * 100, 6)})
        elif isinstance(x, dict):
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    walk(cfg)
    return out


def check_text(name: str, text: str, figures: list[dict], cfg: dict) -> list[str]:
    """Problems in one text: a tag whose figure is unknown or whose preceding text is not the figure's display, or a
    number that is neither tagged, a configured parameter, nor structural."""
    shown = {f["figure_id"]: f["display"] for f in figures}
    allowed = _config_numbers(cfg)
    problems = []
    for m in TAG.finditer(text):
        fid = m.group(1)
        want = shown.get(fid)
        before = text[:m.start()]
        if want is None:
            problems.append(f"{name}: unknown figure {fid}")
        elif not before.endswith(want):
            problems.append(f"{name}: {fid} should read {want!r} but reads {before[-len(want) - 5:]!r}")
    stripped = text
    for fid, want in sorted(shown.items(), key=lambda kv: -len(kv[1] or "")):
        if want:
            stripped = stripped.replace(f"{want}<!--fig:{fid}-->", " ")
    for pattern in STRUCTURAL:
        stripped = re.sub(pattern, " ", stripped, flags=re.S | re.M)
    for line in stripped.splitlines():
        for m in NUMBER.finditer(line):
            token = m.group(0)
            core = re.sub(r"[^\d.]", "", token.replace(",", ""))
            if not core or core == ".":
                continue
            if float(core) in allowed:
                continue
            problems.append(f"{name}: untraced number {token!r} near {line.strip()[:70]!r}")
    return problems


def html_text(page: str) -> str:
    """The visible text of an HTML page, keeping the figure tags: scripts, styles, the head and every other tag
    (with its attributes) are removed and character references decoded."""
    text = re.sub(r"<(script|style|head)\b.*?</\1\s*>", " ", page, flags=re.S | re.I)
    text = re.sub(r"<!--(?!fig:).*?-->", " ", text, flags=re.S)
    text = re.sub(r"<(?!!--fig:)[^>]*>", " ", text)
    return html.unescape(text)


def check_documents(figures: list[dict], cfg: dict, paths: list[Path]) -> list[str]:
    """check_text for each public document (also used for the dashboard findings, which quote the README)."""
    problems = []
    for path in paths:
        if not path.is_file():
            problems.append(f"{path.name}: missing")
            continue
        text = path.read_text(encoding="utf-8")
        if path.suffix.lower() == ".html":
            text = html_text(text)
        problems += check_text(path.name, text, figures, cfg)
    return problems


# --------------------------------------------------------------------------
# Stage
# --------------------------------------------------------------------------

def public_figures(ctx: StageContext) -> None:
    con, cfg = ctx.con, ctx.cfg
    figures = compute(con, cfg)
    missing = [f["figure_id"] for f in figures if f["value"] is None]
    for f in figures:
        ctx.log(f"  {f['figure_id']:32s} {f['display']}")
    if ctx.is_real:
        checks: list[tuple[str, bool, str]] = [
            ("every public figure is computed from the database", not missing,
             f"{len(figures)} figures" + (f"; missing: {missing}" if missing else ""))]
    else:                                    # synthetic fixtures are too small for most marts: report, do not require
        checks = [("public figures computable on the synthetic fixtures (not required)", True,
                   f"{len(figures) - len(missing)} of {len(figures)} figures")]
    threshold = eligibility_sensitivity(con, cfg)
    base = next((r for r in threshold if r["min_shoppers"] == int(cfg["eligibility"]["snapshot_category_min_shoppers"])),
                None)
    h1 = con.execute(f"SELECT eligible_accounts, accounts_with_inactive_category, accounts_inactive_category_active_elsewhere "
                     f"FROM mart.active_elsewhere WHERE label_version = {A} AND snapshot_date = ?",
                     [cfg["modeling"]["evaluation_snapshot"]]).fetchone()
    found = None if base is None else (base["accounts"], base["flagged_accounts"], base["active_elsewhere"])
    same = found is not None and (found == tuple(h1) if h1 is not None else found == (0, 0, 0))
    checks.append(("eligibility sensitivity reproduces Headline 1 at the configured threshold", bool(same),
                   f"{found} vs {tuple(h1) if h1 is not None else 'no snapshot rows'}"))
    if ctx.is_real:
        write_figures(figures, cfg)
        problems = check_documents(figures, cfg, [PROJECT_ROOT / p for p in PUBLIC_DOCUMENTS])
        checks.append(("every number in the public documents traces to docs/public_figures.csv or config.yaml",
                       not problems, f"{len(PUBLIC_DOCUMENTS)} documents" + (f"; {len(problems)} problems, first: "
                                                                             f"{problems[0]}" if problems else "")))
        SENSITIVITY_PATH.write_text(render_sensitivity(ctx, threshold), encoding="utf-8")
        EVALUATION_PATH.write_text(render_evaluation(ctx), encoding="utf-8")
    con.execute("DELETE FROM meta.analysis_checks WHERE run_id = ? AND phase = 13", [ctx.run_id])
    con.executemany("INSERT INTO meta.analysis_checks VALUES (?, 13, ?, ?, ?)",
                    [[ctx.run_id, n, bool(p), d] for n, p, d in checks])
    for name, passed, detail in checks:
        ctx.log(f"  [{'pass' if passed else 'FAIL'}] {name}: {detail}")
    failed = [n for n, p, _ in checks if not p]
    if failed:
        raise StageError(f"Phase 13 checks failed: {', '.join(failed)}")


def write_figures(figures: list[dict], cfg: dict) -> None:
    buffer = io.StringIO()
    fields = ["figure_id", "display", "value", "format", "label_version", "description", "source",
              "analysis_source", "source_status", "provisional_note"]
    writer = csv.DictWriter(buffer, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    for f in figures:
        writer.writerow({**f, "value": repr(float(f["value"])) if f["value"] is not None else "",
                         "analysis_source": cfg["sources"]["analysis_source"],
                         "source_status": cfg["sources"]["analysis_source_status"], "provisional_note": source_label(cfg)})
    temporary = FIGURES_PATH.with_name(FIGURES_PATH.name + ".tmp")
    temporary.write_text(buffer.getvalue(), encoding="utf-8")
    replace_if_changed(temporary, FIGURES_PATH)


def read_figures(path: Path = FIGURES_PATH) -> list[dict]:
    with path.open(encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


# --------------------------------------------------------------------------
# Generated reports
# --------------------------------------------------------------------------

def eligibility_sensitivity(con, cfg: dict) -> list[dict]:
    """Headline 1 at the evaluation snapshot for alternative category eligibility thresholds (spec Section 24):
    a category is eligible with at least N distinct shoppers in the 12 months before the snapshot."""
    snapshot = cfg["modeling"]["evaluation_snapshot"].isoformat()
    days = int(cfg["inactivity"]["primary_threshold_days"])
    elsewhere = int(cfg["inactivity"]["active_elsewhere_days"])
    rows = []
    for n in sorted({30, 50, int(cfg["eligibility"]["snapshot_category_min_shoppers"]), 200, 500}):
        r = con.execute(f"""
            WITH hist AS (
                SELECT customer_id, category, MAX(order_date) AS last_date
                FROM core.fact_customer_category_day
                WHERE order_date > DATE '{snapshot}' - INTERVAL 12 MONTH AND order_date <= DATE '{snapshot}'
                GROUP BY 1, 2),
            eligible AS (SELECT category FROM hist GROUP BY 1 HAVING COUNT(*) >= {n}),
            rel AS (SELECT h.* FROM hist AS h JOIN eligible USING (category)),
            recent AS (SELECT DISTINCT customer_id FROM core.fact_customer_day
                       WHERE order_date > DATE '{snapshot}' - INTERVAL {elsewhere} DAY AND order_date <= DATE '{snapshot}'),
            acc AS (SELECT customer_id, BOOL_OR(DATE_DIFF('day', last_date, DATE '{snapshot}') >= {days}) AS flagged
                    FROM rel GROUP BY 1)
            SELECT (SELECT COUNT(*) FROM eligible), (SELECT COUNT(*) FROM rel),
                   (SELECT COUNT(*) FROM rel WHERE DATE_DIFF('day', last_date, DATE '{snapshot}') >= {days}),
                   COUNT(*), COUNT(*) FILTER (WHERE flagged),
                   COUNT(*) FILTER (WHERE flagged AND customer_id IN (SELECT customer_id FROM recent)),
                   COUNT(*) FILTER (WHERE customer_id IN (SELECT customer_id FROM recent))
            FROM acc""").fetchone()
        rows.append(dict(zip(["categories", "relationships", "inactive_relationships", "accounts", "flagged_accounts",
                              "active_elsewhere", "active_overall"], r), min_shoppers=n))
    return rows


def _p(x: Any, d: int = 1) -> str:
    return "–" if x is None else f"{100 * float(x):.{d}f}%"


def _f(x: Any, d: int = 3) -> str:
    return "–" if x is None else f"{float(x):.{d}f}"


def _n(x: Any) -> str:
    return "–" if x is None else f"{float(x):,.0f}"


def _table(headers: list[str], rows: list[list[Any]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join(["---"] + ["---:"] * (len(headers) - 1)) + " |"]
    return "\n".join(lines + ["| " + " | ".join(str(c) for c in r) + " |" for r in rows])


def _header(ctx: StageContext, title: str) -> list[str]:
    return [f"# {title}\n", f"> **{source_label(ctx.cfg)}**\n>\n> Run `{ctx.run_id}`, generated "
            f"{datetime.now(timezone.utc):%Y-%m-%d} by `python run_pipeline.py` (stage `public_figures`). Aggregates "
            "only; every number comes from the database at run time. Merged gift-card labels unless a table says "
            "otherwise (D-046).\n"]


def render_sensitivity(ctx: StageContext, threshold: list[dict]) -> str:
    con, cfg = ctx.con, ctx.cfg
    snap = cfg["modeling"]["evaluation_snapshot"]
    out = _header(ctx, "Sensitivity analysis (spec Section 24)")
    add = out.append

    add("## 1. Gift cards: merged versus original category labels\n")
    add("Merged labels count every labelled gift-card candidate under one gift-card category (D-035); original labels "
        "keep the delivered label. Key results under both:\n")
    rows = []
    for label, sql in [
        ("Headline 1: flagged share of eligible accounts",
         f"SELECT label_version, accounts_with_inactive_category::DOUBLE / eligible_accounts FROM mart.active_elsewhere "
         f"WHERE snapshot_date = DATE '{snap}'"),
        ("Annual AUC, extended history",
         "SELECT label_version, auc FROM mart.model_performance WHERE objective = 'annual' AND population = 'inactive' "
         "AND stage = 'benchmark' AND model = 'extended_history'"),
        ("Replenishable targeting, 500 accounts: extended history",
         "SELECT label_version, precision FROM mart.targeting_policy WHERE category_set = 'replenishable (frozen "
         "typology)' AND policy = 'one category per account' AND approach = 'extended_history' AND volume_label = "
         f"'{cfg['modeling']['benchmark_accounts']} accounts'"),
        ("Blended forecast WAPE, last period",
         "SELECT label_version, wape FROM mart.forecast_accuracy WHERE scope_order = 0 AND period_type = 'period' AND "
         "method_order = 4 AND period_order = (SELECT MAX(period_order) FROM mart.forecast_accuracy WHERE period_type = "
         "'period')")]:
        values = dict(con.execute(sql).fetchall())
        fmt = _f if "AUC" in label else _p
        rows.append([label, fmt(values.get("analysis")), fmt(values.get("source"))])
    add(_table(["Result", "Merged labels", "Original labels"], rows))
    decomposition = con.execute(
        "SELECT variant, basis, SUM(dollar_contribution) FROM mart.spending_decomposition WHERE is_headline GROUP BY 1, 2 "
        "ORDER BY 1, 2").fetchall()
    if decomposition:
        add("\nSpending change January–October 2021 → 2022 (sum of the factor contributions), with and without gift cards:\n")
        add(_table(["Variant", "Basis", "Change ($)"], [[v, b, f"{float(c):,.0f}"] for v, b, c in decomposition]))
    add("")

    add("## 2. Repeated rows\n")
    d = con.execute("SELECT valid_records, dedup_records, valid_spending, dedup_spending FROM meta.dataset_summary AS d "
                    "JOIN meta.pipeline_runs AS r USING (run_id) ORDER BY r.started_at DESC LIMIT 1").fetchone()
    if d:
        add(f"There are no order identifiers, so a repeated row may be a genuine repeat order or an export duplicate "
            f"(D-032). Removing exact repeats leaves {_n(d[1])} of {_n(d[0])} records "
            f"({_p(1 - d[1] / d[0], 2)} fewer) and ${float(d[3]):,.0f} of ${float(d[2]):,.0f} spending "
            f"({_p(1 - float(d[3]) / float(d[2]), 2)} less). The analysis keeps every row; purchase-day measures "
            "count a customer once per day either way.\n")

    add("## 3. Historical category missingness\n")
    m = con.execute(f"SELECT earlier_window_missing_rate, return_rate_with_history, return_rate_without_history, "
                    f"return_rate_with_history_clean, return_rate_without_history_clean FROM mart.missingness_sensitivity "
                    f"WHERE label_version = {A} AND snapshot_date = DATE '{snap}'").fetchone()
    g = con.execute(f"SELECT subset, auc_gain, ci_low, ci_high FROM mart.model_gains WHERE label_version = {A} "
                    "AND objective = 'annual' AND model = 'extended_history' ORDER BY subset DESC").fetchall()
    if m:
        add(f"Records without a category in the earlier (extended) history window: {_p(m[0])}. Return rates of "
            "one-purchase-day relationships with and without earlier category history, all accounts against accounts "
            "with no uncategorized earlier purchases:\n")
        add(_table(["Accounts", "With earlier history", "Without", "Ratio"],
                   [["all", _p(m[1]), _p(m[2]), _f(m[1] / m[2], 2)],
                    ["no uncategorized earlier purchases", _p(m[3]), _p(m[4]), _f(m[3] / m[4], 2) if m[4] else "–"]]))
    if g:
        add("\nExtended-history AUC gain (paired, 95% bootstrap interval):\n")
        add(_table(["Relationships", "Gain", "Interval"], [[s, _f(v, 4), f"{_f(lo, 4)} to {_f(hi, 4)}"] for s, v, lo, hi in g]))
    add("")

    add("## 4. Category eligibility threshold\n")
    add(f"Headline 1 at {snap} when a category needs at least N distinct shoppers in the 12 months before the snapshot "
        f"(the configured threshold is {cfg['eligibility']['snapshot_category_min_shoppers']}; computed here from the "
        "purchase-day table and checked against the snapshot tables at that threshold):\n")
    add(_table(["Min shoppers", "Categories", "Relationships", "Inactive relationships", "Eligible accounts",
                "Flagged share", "Active elsewhere (of flagged)", "Active overall"],
               [[r["min_shoppers"], _n(r["categories"]), _n(r["relationships"]), _n(r["inactive_relationships"]),
                 _n(r["accounts"]), _p(r["flagged_accounts"] / r["accounts"]),
                 _p(r["active_elsewhere"] / r["flagged_accounts"]), _p(r["active_overall"] / r["accounts"])]
                for r in threshold]))
    add("\nThe headline barely moves: the 90-day category rule flags nearly every account at any threshold.\n"
        if threshold and max(r["flagged_accounts"] / r["accounts"] for r in threshold)
        - min(r["flagged_accounts"] / r["accounts"] for r in threshold) < 0.05 else "")

    add("## 5. Inactivity threshold\n")
    t = con.execute(f"SELECT level, threshold_days, flagged, precision, recall, prevalence FROM mart.inactivity_thresholds "
                    f"WHERE (label_version = {A} OR level = 'account') AND snapshot_date = DATE '{snap}' "
                    "ORDER BY level, threshold_days").fetchall()
    add(_table(["Level", "Threshold (days)", "Flagged", "Precision (did not return)", "Recall", "Prevalence"],
               [[lv, th, _n(fl), _p(pr), _p(rc), _p(pv)] for lv, th, fl, pr, rc, pv in t]))
    add("")

    add("## 6. September versus October snapshots\n")
    s = con.execute(f"""SELECT s.objective, s.model, s.auc, o.auc FROM mart.model_performance AS s
                        JOIN mart.model_performance AS o ON o.label_version = s.label_version AND o.objective = s.objective
                         AND o.model = s.model AND o.population = 'inactive' AND o.stage = 'benchmark'
                        WHERE s.label_version = {A} AND s.stage = 'september' ORDER BY s.objective, s.model_order""").fetchall()
    add("12-month models refitted on September 2019 + 2020 and evaluated on September 2021 (D-005):\n")
    add(_table(["Objective", "Model", "AUC September", "AUC October"], [[a, b, _f(c), _f(e)] for a, b, c, e in s]))
    add("")

    add("## 7. Extended historical windows\n")
    e = con.execute(f"SELECT share_with_earlier_history, share_rhythm_eligible_12m, share_rhythm_eligible_22m FROM "
                    f"mart.extended_history_features WHERE label_version = {A} AND snapshot_date = DATE '{snap}'").fetchone()
    if e:
        add(f"Inactive relationships with any purchase in the earlier 10 months: {_p(e[0])}. With at least three "
            f"purchase-days (a personal rhythm): {_p(e[1], 2)} using 12 months of history, {_p(e[2], 2)} using 22 "
            "months.\n")

    add("## 8. Customer-weighted versus interval-weighted purchase cycles\n")
    c = con.execute(f"SELECT category, interval_median, customer_weighted_median, gaps, repeat_customers FROM "
                    f"mart.purchase_cycles WHERE label_version = {A} AND scope = 'category type (panel)' ORDER BY category"
                    ).fetchall()
    add(_table(["Category type (panel)", "Median gap, all gaps (days)", "Median of shoppers' medians (days)", "Gaps"],
               [[cat, _f(a, 0), _f(b, 0), _n(n)] for cat, a, b, n, _ in c]))
    add("\nFrequent buyers contribute many short gaps, so the interval-weighted median is shorter than the "
        "customer-weighted one wherever the two differ.\n")

    add("## 9. Overall versus replenishable populations\n")
    tp = con.execute(f"SELECT category_set, approach, precision, baseline FROM mart.targeting_policy WHERE label_version = "
                     f"{A} AND policy = 'one category per account' AND volume_label = "
                     f"'{cfg['modeling']['benchmark_accounts']} accounts' AND approach IN ('recency', 'extended_history') "
                     "ORDER BY category_set, approach").fetchall()
    sets = sorted({r[0] for r in tp}, key=lambda x: (not x.startswith("replenishable"), x))
    add(_table(["Category set", "Recency", "Extended history", "Population average"],
               [[cs, _p(next(r[2] for r in tp if r[0] == cs and r[1] == "recency")),
                 _p(next(r[2] for r in tp if r[0] == cs and r[1] == "extended_history")),
                 _p(next(r[3] for r in tp if r[0] == cs))] for cs in sets]))
    add("\nAll eligible categories are context only: there the model picks rarely-rebought categories (D-052).\n")

    add("## 10. Shared versus individual accounts\n")
    sa = con.execute(f"SELECT objective, model, account_group, accounts, base_rate, auc FROM mart.model_sharing_audit "
                     f"WHERE label_version = {A} AND account_group IN ('shared', 'individual') AND model IN "
                     "('recency', 'extended_history', 'seasonal') ORDER BY objective, model, account_group").fetchall()
    add(_table(["Objective", "Model", "Accounts", "Observed rate", "AUC"],
               [[o, f"{m_} – {g_}", _n(n), _p(b), _f(a)] for o, m_, g_, n, b, a in sa]))
    add("\nAccount sharing comes from the survey answered after the evaluation year and is never a model feature.\n")
    return "\n".join(out) + "\n"


def render_evaluation(ctx: StageContext) -> str:
    con, cfg = ctx.con, ctx.cfg
    out = _header(ctx, "Model and forecast evaluation (summary)")
    add = out.append
    add("Full detail: [predictive_targeting.md](predictive_targeting.md), [forecasting.md](forecasting.md), "
        "[campaign_economics.md](campaign_economics.md). The 2021 results are a retrospective benchmark, not a blind "
        "holdout (D-019).\n")
    add("## 1. Return models (inactive relationships, October 2021)\n")
    for objective, title in (("annual", "Return within 12 months"), ("holiday", "Return in November–December")):
        rows = con.execute(f"SELECT model, auc, auc_ci_low, auc_ci_high, top10_return_rate, top10_non_return_precision, "
                           f"base_rate, brier, brier_calibrated FROM mart.model_performance WHERE label_version = {A} AND "
                           f"objective = '{objective}' AND population = 'inactive' AND stage = 'benchmark' "
                           "ORDER BY model_order").fetchall()
        add(f"**{title}** (base rate {_p(rows[0][6]) if rows else '–'}):\n")
        add(_table(["Model", "AUC (95% CI)", "Top 10%: " + ("non-return precision" if objective == "annual"
                                                             else "holiday return rate"), "Brier (refit → calibrated)"],
                   [[m, f"{_f(a)} ({_f(lo)}–{_f(hi)})", _p(nr if objective == "annual" else tr),
                     f"{_f(b, 4)} → {_f(bc, 4)}" if b is not None else "–"] for m, a, lo, hi, tr, nr, _, b, bc in rows]))
        add("")
    add("## 2. Targeting (one category per account, 500 accounts)\n")
    rows = con.execute(f"SELECT category_set, approach, precision, ci_low, ci_high, baseline FROM mart.targeting_policy "
                       f"WHERE label_version = {A} AND policy = 'one category per account' AND volume_label = "
                       f"'{cfg['modeling']['benchmark_accounts']} accounts' AND approach IN ('recency', 'extended_history') "
                       "ORDER BY CASE WHEN category_set LIKE 'replenishable%' THEN 0 ELSE 1 END, category_set, approach"
                       ).fetchall()
    add(_table(["Category set", "Approach", "Non-return precision (95% CI)", "Population average"],
               [[cs + (" (context only)" if cs == "all eligible categories" else ""), a, f"{_p(p)} ({_p(lo)}–{_p(hi)})",
                 _p(b)] for cs, a, p, lo, hi, b in rows]))
    add("\nNon-return precision measures who will lapse, not whether contacting them would change anything.\n")
    panel = con.execute(f"SELECT COUNT(*) FROM mart.forecast_panel WHERE label_version = {A}").fetchone()[0]
    add(f"## 3. Forecasts ({panel:,}-category panel, rolling one step ahead)\n")
    rows = con.execute(f"SELECT period, method, wape, bias FROM mart.forecast_accuracy WHERE label_version = {A} AND "
                       "scope_order = 0 AND period_type = 'period' ORDER BY period_order, method_order").fetchall()
    periods = list(dict.fromkeys(r[0] for r in rows))
    methods = list(dict.fromkeys(r[1] for r in rows))
    add(_table(["Method"] + [f"WAPE {p}" for p in periods],
               [[m] + [_p(next(r[2] for r in rows if r[0] == p and r[1] == m), 2) for p in periods] for m in methods]))
    choice = con.execute(f"SELECT chosen_on, evaluated_on, evaluation_wape, evaluation_wape_blend FROM "
                         f"mart.forecast_type_choice WHERE label_version = {A} AND scope_order = 0").fetchone()
    if choice:
        add(f"\nA method per category type chosen on {choice[0]} reaches {_p(choice[2], 2)} WAPE in {choice[1]} "
            f"against {_p(choice[3], 2)} for the blend everywhere (D-054).\n")
    return "\n".join(out) + "\n"
