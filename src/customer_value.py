"""Phase 8: survey and account composition, RFM and customer value (spec Sections 16-17).

Stage
  survey_rfm_value  writes stg.state_density (from the Kaggle-only density file,
                    or an empty table when it is absent), then sql/21 (account
                    composition for the latest 12 months, sharing by household
                    size, self-reported vs observed frequency, multi-state
                    shipping, RFM scores on fixed real-dollar cut-offs, segment
                    migration with a lapsed state, customer value with the A10
                    outlier variants) and the Phase 8 checks; in real mode it
                    writes reports/customer_value.md.

The seven approved survey fields describe accounts only; they are never model
features (A8). Results are aggregates, labelled with the source (D-031) and the
category-label version (D-046). Groups under the publication minimum are not
shown, with complementary suppression where a hidden count could be derived.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from src.config import PROJECT_ROOT, resolve_path, source_label
from src.context import StageContext, StageError
from src.db import run_sql_file, sql_list, sql_literal, sql_params

REPORT_PATH = PROJECT_ROOT / "reports" / "customer_value.md"
REVIEW_DIR = PROJECT_ROOT / "data" / "processed" / "phase8"
REVIEW_TABLES = (
    "account_composition", "sharing_by_household", "frequency_agreement", "multi_state_shipping", "top_decile_sharing",
    "rfm_segments", "rfm_migration", "customer_value",
)
# The 50 states and the District of Columbia (USPS codes). Shipping to Puerto Rico
# or other territories is left out of the multi-state count (customer_value.shipping_states).
US_STATE_CODES = (
    "AK", "AL", "AR", "AZ", "CA", "CO", "CT", "DC", "DE", "FL", "GA", "HI", "IA", "ID", "IL", "IN", "KS", "KY", "LA",
    "MA", "MD", "ME", "MI", "MN", "MO", "MS", "MT", "NC", "ND", "NE", "NH", "NJ", "NM", "NV", "NY", "OH", "OK", "OR",
    "PA", "RI", "SC", "SD", "TN", "TX", "UT", "VA", "VT", "WA", "WI", "WV", "WY",
)
DENSITY_LABELS = {"1": "higher density", "2": "medium density", "3": "lower density"}
LAPSED = "Lapsed (no purchase in the last 12 months)"
MAIN_VARIANT = "original (real)"      # cross-year value comparisons use real dollars (owner, Phase 8 approval)


def write_state_density(ctx: StageContext) -> bool:
    """stg.state_density from the Kaggle-only density file; empty when the file was not loaded."""
    raw = {r[0] for r in ctx.con.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_schema = 'raw'").fetchall()}
    labels = " ".join(f"WHEN {sql_literal(k)} THEN {sql_literal(v)}" for k, v in DENSITY_LABELS.items())
    if "kaggle_state_density" in raw:
        ctx.con.execute(f"""
            CREATE OR REPLACE TABLE stg.state_density AS
            SELECT TRIM(state) AS state, TRIM(state_code) AS state_code,
                   TRY_CAST(density_per_sq_mile AS DOUBLE) AS density_per_sq_mile,
                   TRY_CAST(TRIM(geo_tier) AS INTEGER) AS geo_tier,
                   CASE TRIM(geo_tier) {labels} END AS geo_tier_label,
                   TRIM(geo_tier_label) AS source_tier_label
            FROM raw.kaggle_state_density""")
        return True
    ctx.con.execute("CREATE OR REPLACE TABLE stg.state_density (state VARCHAR, state_code VARCHAR, "
                    "density_per_sq_mile DOUBLE, geo_tier INTEGER, geo_tier_label VARCHAR, source_tier_label VARCHAR)")
    return False


def segment_sql(segments: list[dict[str, Any]]) -> tuple[str, str]:
    """CASE expressions for the segment name and its priority order (first match wins)."""
    bounds = {"r_min": "r_score >=", "r_max": "r_score <=", "f_min": "f_score >=", "f_max": "f_score <=",
              "m_min": "m_score >=", "m_max": "m_score <="}
    names, orders = [], []
    for i, seg in enumerate(segments, start=1):
        cond = " AND ".join(f"{bounds[k]} {int(v)}" for k, v in seg.items() if k in bounds) or "TRUE"
        names.append(f"WHEN {cond} THEN {sql_literal(seg['name'])}")
        orders.append(f"WHEN {cond} THEN {i}")
    return "CASE " + " ".join(names) + " END", "CASE " + " ".join(orders) + " END"


def survey_rfm_value(ctx: StageContext) -> None:
    con, cfg = ctx.con, ctx.cfg
    tables = {f"{s}.{t}" for s, t in con.execute(
        "SELECT table_schema, table_name FROM information_schema.tables").fetchall()}
    for needed in ("snap.customer_snapshot", "mart.winsorization_caps", "core.dim_customer"):
        if needed not in tables:
            raise StageError(f"{needed} does not exist; run the earlier stages first")
    has_density = write_state_density(ctx)
    cv = cfg["customer_value"]
    end = cfg["analysis"]["end_date"]
    start = end.replace(year=end.year - 1) + timedelta(days=1)   # the latest 12 months
    case_name, case_order = segment_sql(cv["segments"])
    run_sql_file(con, resolve_path(cfg, "sql_dir") / "21_customer_value.sql", {
        **sql_params(cfg),
        "composition_start": start.isoformat(),
        "composition_end": end.isoformat(),
        "min_accounts_per_group": str(int(cfg["publication"]["min_accounts_per_group"])),
        "rfm_cutoff_snapshot": cv["rfm_cutoff_snapshot"].isoformat(),
        "rfm_quantiles": "[" + ", ".join(str(float(q)) for q in cv["rfm_quantiles"]) + "]",
        "segment_case": case_name,
        "segment_order_case": case_order,
        "top_share": str(float(cv["top_share"])),
        "decline_ratio": str(float(cv["decline_ratio"])),
        "shipping_state_filter": "AND shipping_state IN (" + ", ".join(sql_literal(c) for c in US_STATE_CODES) + ")"
        if cv["shipping_states"] == "fifty_states_and_dc" else "",
    })
    ctx.log(f"  composition window {start} to {end}; state density file "
            f"{'loaded' if has_density else 'absent (density tiers not available)'}")
    for d, n, top, sh in con.execute(
        "SELECT snapshot_date, accounts, top_accounts, top_shared_share FROM mart.customer_value "
        "WHERE variant_order = 1 ORDER BY 1").fetchall():
        ctx.log(f"  {d}: top decile {top} of {n} accounts, {100 * sh:.2f}% shared")

    checks = customer_value_checks(ctx)
    con.execute("DELETE FROM meta.analysis_checks WHERE run_id = ? AND phase = 8", [ctx.run_id])
    con.executemany("INSERT INTO meta.analysis_checks VALUES (?, 8, ?, ?, ?)",
                    [[ctx.run_id, n, bool(p), d] for n, p, d in checks])
    for name, passed, detail in checks:
        ctx.log(f"  [{'pass' if passed else 'FAIL'}] {name}: {detail}")
    failed = [n for n, p, _ in checks if not p]
    if failed:
        raise StageError(f"Phase 8 checks failed: {', '.join(failed)}")

    if ctx.is_real:
        REPORT_PATH.write_text(render_report(ctx, checks, start, end, has_density), encoding="utf-8")
        REVIEW_DIR.mkdir(parents=True, exist_ok=True)
        source, status = cfg["sources"]["analysis_source"], cfg["sources"]["analysis_source_status"]
        for table in REVIEW_TABLES:
            con.execute(
                f"COPY (SELECT {sql_literal(source)} AS analysis_source, {sql_literal(status)} AS source_status, * "
                f"FROM mart.{table}) TO '{(REVIEW_DIR / f'{table}.csv').as_posix()}' (HEADER)"
            )
        ctx.log("  wrote reports/customer_value.md and data/processed/phase8/")


def customer_value_checks(ctx: StageContext) -> list[tuple[str, bool, str]]:
    con, cfg = ctx.con, ctx.cfg
    minimum = int(cfg["publication"]["min_accounts_per_group"])
    checks: list[tuple[str, bool, str]] = []

    total, comp = con.execute(
        "SELECT (SELECT COUNT(*) FROM core.dim_customer WHERE has_valid_purchase), "
        "(SELECT participants FROM mart.account_composition WHERE dimension = 'all participants')").fetchone()
    checks.append(("composition covers every analysed participant, including those with no purchase in the window",
                   total == comp, f"{comp:,} of {total:,}"))
    bad_groups = con.execute(
        "SELECT COUNT(*) FROM mart.account_composition WHERE (participants < ?) <> is_suppressed", [minimum]).fetchone()[0]
    sums = con.execute(
        "SELECT COUNT(*) FROM (SELECT dimension, SUM(participants) AS n FROM mart.account_composition "
        "GROUP BY 1) WHERE n <> ?", [total]).fetchone()[0]
    checks.append(("every published demographic group has at least the minimum accounts (smaller groups flagged)",
                   bad_groups == 0, f"{bad_groups} groups flagged incorrectly; minimum {minimum}"))
    checks.append(("each composition dimension partitions the participants", sums == 0,
                   f"{sums} dimensions do not sum to {total:,}"))

    scored, missing, dupes, eligible = con.execute(
        "SELECT COUNT(*), COUNT(*) FILTER (WHERE segment IS NULL), COUNT(*) - COUNT(DISTINCT (snapshot_date, customer_id)), "
        "(SELECT COUNT(*) FROM snap.customer_snapshot JOIN snap.snapshot_windows USING (snapshot_date) "
        " WHERE snapshot_kind = 'primary') FROM snap.rfm_scores").fetchone()
    checks.append(("every eligible account is in exactly one RFM segment",
                   missing == 0 and dupes == 0 and scored == eligible,
                   f"{scored:,} scored of {eligible:,} eligible account-snapshots; {missing} unassigned; {dupes} duplicated"))
    bounds = con.execute("SELECT recency_bounds, frequency_bounds, monetary_bounds FROM snap.rfm_cutoffs").fetchall()
    ordered = len(bounds) == 1 and all(b is not None and list(b) == sorted(b) for b in bounds[0])
    checks.append(("RFM cut-offs come from one snapshot and are in ascending order", ordered,
                   f"{len(bounds)} cut-off rows"))
    rows, bad_rows = con.execute(
        "SELECT COUNT(*), COUNT(*) FILTER (WHERE ABS(s - 1) > 1e-9) FROM (SELECT base_snapshot, base_segment, "
        "SUM(row_share) AS s FROM mart.rfm_migration GROUP BY 1, 2)").fetchone()
    checks.append(("migration rows sum to 100%", bad_rows == 0, f"{bad_rows} of {rows} rows off"))
    lost = con.execute(
        "SELECT COUNT(*) FROM (SELECT b.snapshot_date, b.segment, COUNT(*) AS n FROM snap.rfm_scores AS b "
        "WHERE b.snapshot_date < (SELECT MAX(snapshot_date) FROM snap.rfm_scores) GROUP BY 1, 2) AS b "
        "LEFT JOIN (SELECT base_snapshot, base_segment, SUM(accounts) AS n FROM mart.rfm_migration GROUP BY 1, 2) AS m "
        "ON m.base_snapshot = b.snapshot_date AND m.base_segment = b.segment WHERE m.n IS DISTINCT FROM b.n").fetchone()[0]
    checks.append(("no account disappears from the migration matrix (lapsed state included)", lost == 0,
                   f"{lost} segments whose accounts are not all carried forward"))
    recon, evaluated = con.execute(
        "SELECT COUNT(*) FILTER (WHERE NOT ABS(v.base_spending - s.v) < 0.005 OR v.accounts IS DISTINCT FROM s.n), COUNT(*) "
        "FROM mart.customer_value AS v LEFT JOIN (SELECT snapshot_date, SUM(spending_12m) AS v, COUNT(*) AS n "
        "FROM snap.customer_snapshot GROUP BY 1) AS s USING (snapshot_date) WHERE v.variant_order = 1").fetchone()
    checks.append(("original nominal base spending and accounts reconcile with the snapshot table",
                   recon == 0 and evaluated > 0, f"{recon} of {evaluated} snapshots differ"))
    return checks


# --------------------------------------------------------------------------
# Suppression helpers (report display)
# --------------------------------------------------------------------------

def suppress_matrix(cells: list[list[int | None]], minimum: int) -> list[list[bool]]:
    """Cells to hide: counts under the minimum, then complementary cells.

    Row and column totals are published, so a row or column with exactly one
    hidden cell would let the hidden count be derived; one more cell of that row
    or column is hidden too, repeated until stable. The complement is the
    smallest cell whose crossing line also has a single hidden cell (closing a
    rectangle), or else the smallest visible cell. Empty cells (None) are
    structural and never hidden.
    """
    hide = [[c is not None and c < minimum for c in row] for row in cells]

    n_rows, n_cols = len(cells), max((len(r) for r in cells), default=0)
    rows = [[(i, j) for j in range(len(cells[i]))] for i in range(n_rows)]
    cols = [[(i, j) for i in range(n_rows) if j < len(cells[i])] for j in range(n_cols)]

    def hidden_in(line):
        return sum(hide[i][j] for i, j in line)

    changed = True
    while changed:
        changed = False
        for kind, lines in (("row", rows), ("col", cols)):
            for line in lines:
                if hidden_in(line) != 1:
                    continue
                visible = [(i, j) for i, j in line if not hide[i][j] and cells[i][j] is not None]
                if not visible:
                    continue
                crossing = (lambda i, j: cols[j]) if kind == "row" else (lambda i, j: rows[i])
                i, j = min(visible, key=lambda c: (hidden_in(crossing(*c)) != 1, cells[c[0]][c[1]]))
                hide[i][j] = True
                changed = True
    return hide


def _group_key(label: str) -> tuple[int, float, str]:
    """Display order for survey groups: ordered by their leading amount or level, 'prefer not to say' last."""
    low = label.lower()
    if "prefer not" in low or "not matched" in low:
        return (3, 0.0, low)
    levels = ("some high school", "high school", "some college", "associate", "bachelor", "graduate")
    for i, word in enumerate(levels):
        if low.startswith(word):
            return (1, float(i), low)
    if low.startswith("less than"):
        return (0, 0.0, low)
    digits = "".join(ch for ch in low.split("-")[0] if ch.isdigit())
    return (1, float(digits) if digits else 1e18, low)


def _pct(x: Any, digits: int = 1) -> str:
    return "–" if x is None else f"{100 * float(x):.{digits}f}%"


def _num(x: Any, digits: int = 0) -> str:
    return "–" if x is None else f"{float(x):,.{digits}f}"


def _usd(x: Any) -> str:
    return "–" if x is None else f"${float(x):,.2f}"


def _table(headers: list[str], rows: list[list[Any]], align: str | None = None) -> str:
    align = align or "l" + "r" * (len(headers) - 1)
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---:" if a == "r" else "---" for a in align) + " |"]
    return "\n".join(lines + ["| " + " | ".join(str(c) for c in row) + " |" for row in rows])


def _crosstab(con, sql: str, row_order: list[str], col_order: list[str], minimum: int) -> tuple[list[list[Any]], int]:
    """Counts by row and column with suppression applied; returns display rows and the number of hidden cells."""
    counts = {(r, c): n for r, c, n in con.execute(sql).fetchall()}
    cells = [[counts.get((r, c), 0) for c in col_order] for r in row_order]
    hide = suppress_matrix(cells, minimum)
    out = []
    for r, row, h in zip(row_order, cells, hide):
        total = sum(row)
        if total == 0:
            continue
        out.append([r] + [f"<{minimum}" if hh and n < minimum else ("withheld" if hh else f"{n:,} ({_pct(n / total)})")
                          for n, hh in zip(row, h)] + [f"{total:,}" if total >= minimum else f"<{minimum}"])
    return out, sum(sum(h) for h in hide)


# --------------------------------------------------------------------------
# Report
# --------------------------------------------------------------------------

def render_report(ctx: StageContext, checks: list[tuple[str, bool, str]], start, end, has_density: bool) -> str:
    con, cfg = ctx.con, ctx.cfg
    cv = cfg["customer_value"]
    minimum = int(cfg["publication"]["min_accounts_per_group"])
    out: list[str] = []
    add = out.append
    add("# Survey, RFM and customer value (Phase 8)\n")
    add(f"> **{source_label(cfg)}**\n>\n> Run `{ctx.run_id}`, generated {datetime.now(timezone.utc):%Y-%m-%d} by "
        "`python run_pipeline.py` (stage `survey_rfm_value`). Aggregates only; groups under "
        f"{minimum} accounts are not shown, with complementary suppression where a hidden count could be derived. "
        "Every table states its category-label version (D-046); most tables here use no category labels.\n")

    add("## 1. Scope and cautions\n")
    add(f"- **Survey fields:** only the seven approved fields (account sharing, household size, self-reported shopping "
        "frequency, state, age group, income bracket, education) are used, for description only. They are never model "
        "features (A8).")
    add(f"- **Window:** the survey was answered between November 2022 and March 2023, so survey-to-behaviour comparisons "
        f"use the latest 12 months ({start.isoformat()} to {end.isoformat()}). Every analysed participant is included; "
        "those with no purchase in the window count with zero purchase-days and zero spending.")
    add("- **Measures:** purchase-days (distinct days with a purchase), spending in nominal dollars, and category "
        "diversity (distinct named categories bought, merged gift-card labels). Means are shown beside medians because "
        "spending is skewed.")
    add("- **Selection bias:** participants volunteered their account histories and were recruited under active-account "
        "eligibility requirements. The sample under-represents people aged 55 and over (arXiv 2404.13172), so the age "
        "breakdowns describe this sample, not Amazon's customer base.")
    add("- **Spending is not profit.** Observed spending is what these accounts paid; it says nothing about margin, "
        "returns or true lifetime profitability.")
    add("- **Household size is not account sharing.** Both are shown separately; a shared account can sit in any "
        "household size.\n")

    # ---- 2. Account sharing
    add("## 2. Shared and individual accounts\n")
    comp = {(d, g): r for d, g, *r in con.execute(
        "SELECT dimension, group_value, participants, active_participants, median_purchase_days, mean_purchase_days, "
        "median_spending, mean_spending, median_categories, mean_categories, is_suppressed, count_withheld_complementary, "
        "is_data_quality_group FROM mart.account_composition").fetchall()}

    def comp_rows(dimension: str, order: list[str] | None = None) -> list[list[Any]]:
        groups = [g for d, g in comp if d == dimension]
        groups = [g for g in (order or []) if g in groups] + sorted((g for g in groups if g not in (order or [])),
                                                                    key=_group_key)
        rows = []
        for g in groups:
            n, act, mpd, apd, msp, asp, mcat, acat, sup, withheld, quality = comp[(dimension, g)]
            if quality:
                rows.append([g, f"{n:,}"] + ["not reported (data-quality count)"] + ["–"] * 5)
            elif sup:
                rows.append([g, f"<{minimum}"] + ["suppressed"] * 6)
            else:
                rows.append([g, "withheld" if withheld else f"{n:,}", _pct(act / n), _num(mpd, 1), _num(apd, 2),
                             _usd(msp), _usd(asp), f"{_num(mcat, 1)} / {_num(acat, 1)}"])
        return rows

    headers = ["Group", "Participants", "Bought in window", "Median purchase-days", "Mean purchase-days",
               "Median spending", "Mean spending", "Categories (median / mean)"]
    add(_table(headers, comp_rows("account sharing", ["individual", "shared"])))
    shared, individual = comp[("account sharing", "shared")], comp[("account sharing", "individual")]
    note = (f" They had more purchase-days (median {_num(shared[2], 1)} against {_num(individual[2], 1)}). A shared "
            "account pools several people's purchases, so higher activity is expected and is not evidence that any one "
            "person shops more." if shared[2] > individual[2] else "")
    add(f"\nShared accounts are {_pct(shared[0] / comp[('all participants', 'all')][0], 2)} of participants.{note}\n")
    add("People using the account:\n")
    add(_table(headers, comp_rows("people using the account")))
    add("\nAccount sharing by household size (row shares; category labels not used):\n")
    hh_order = [g for d, g in sorted(comp) if d == "household size"]
    rows, hidden = _crosstab(con, "SELECT household_size, account_sharing, participants FROM mart.sharing_by_household",
                             hh_order, ["individual", "shared"], minimum)
    add(_table(["Household size", "Individual", "Shared", "Participants"], rows))
    if hidden:
        add(f"\n{hidden} cells hidden (under {minimum} accounts or complementary).")
    add("")

    # ---- 3. Frequency
    add("## 3. Self-reported and observed frequency\n")
    freq_order = ["Less than 5 times per month", "5 - 10 times per month", "More than 10 times per month"]
    add(_table(headers, comp_rows("self-reported shopping frequency", freq_order)))
    add("\nSelf-reported frequency (rows) against observed purchase-days in the same 12 months, banded at the same "
        "thresholds (under 60, 60–120, over 120 purchase-days a year). A purchase-day can hold several orders, and the "
        "survey asked about habits around the time of answering, so the bands are an approximate check, not a test "
        "of honesty:\n")
    rows, hidden = _crosstab(con, "SELECT shopping_frequency, observed_frequency, participants FROM mart.frequency_agreement",
                             freq_order, freq_order, minimum)
    add(_table(["Self-reported", "Observed < 5/month", "Observed 5–10/month", "Observed > 10/month", "Participants"],
               rows))
    agree = con.execute("SELECT SUM(participants) FILTER (WHERE shopping_frequency = observed_frequency) / SUM(participants) "
                        "FROM mart.frequency_agreement").fetchone()[0]
    add(f"\nSame band: {_pct(agree)} of participants." + (f" {hidden} cells hidden." if hidden else "") + "\n")

    # ---- 4. Demographics
    add("## 4. Age, income and education (A8)\n")
    add("Descriptive only, latest 12 months; each group has at least "
        f"{minimum} accounts or is suppressed. These are not targeting variables and are never model features.\n")
    for dim, title in (("age group", "Age group"), ("income bracket", "Income bracket"), ("education", "Education"),
                       ("household size", "Household size")):
        add(f"**{title}**\n")
        add(_table([title] + headers[1:], comp_rows(dim)))
        add("")

    # ---- 5. Density and shipping state
    add("## 5. State density (brief check)\n")
    if has_density:
        add("Tiers from the Kaggle-only density file (higher = its tier 1 'Urban', medium = tier 2 'Suburban', lower = "
            "tier 3 'Rural'), matched on the self-reported survey state, not the shipping state.\n")
        add(_table(headers, comp_rows("state density tier", ["higher density", "medium density", "lower density"])))
        add("\nParticipants not matched to a state answered that they did not live in the United States; they are a "
            "data-quality count, and no figure about them is reported.")
        tiers = [comp[k][2] for k in comp if k[0] == "state density tier" and not comp[k][8] and not comp[k][10]]
        add(f"\nMedian purchase-days range from {_num(min(tiers), 1)} to {_num(max(tiers), 1)} across the tiers shown. "
            "A whole state is too coarse a unit to separate urban from rural shopping, so geographic analysis is "
            "deferred (spec Section 16).\n" if tiers else "")
    else:
        add("The density file is not part of this source, so tiers are not available.\n")
    ms = con.execute("SELECT shoppers_with_state, shoppers_with_several_states, share_with_several_states "
                     "FROM mart.multi_state_shipping").fetchone()
    add(f"**Shipping state is not a measure of residence:** {ms[1]:,} of {ms[0]:,} shoppers with a shipping state "
        f"({_pct(ms[2])}) shipped to more than one of the 50 states and DC (Puerto Rico and other territories are left "
        "out of this count). Gifts, workplaces, moves and shared accounts all produce several states.\n")

    # ---- 6. RFM
    add("## 6. RFM segments\n")
    cut = con.execute("SELECT recency_bounds, frequency_bounds, monetary_bounds FROM snap.rfm_cutoffs").fetchone()
    add(f"- **Inputs** at each October snapshot (accounts with a purchase in the 12 months before it): recency = days "
        "since the last purchase; frequency = purchase-days in the 12 months; monetary = spending in the 12 months in "
        "real October 2022 dollars (A5).")
    add(f"- **Scores 1–5** from fixed boundaries: the {', '.join(f'{100 * q:.0f}th' for q in cv['rfm_quantiles'])} "
        f"percentiles of the {cv['rfm_cutoff_snapshot']} snapshot (discrete percentiles, so every boundary is an observed "
        "value). A value above a boundary moves up a score; tied values always get the same score, so score groups "
        "are not exactly fifths. Fixing the boundaries means inflation and later growth do not move accounts by "
        "themselves.")
    add("- **Segments** are assigned in priority order, first match wins, so each account is in exactly one:\n")
    seg_rows = []
    for s in cv["segments"]:
        rule = ", ".join(f"{k[0].upper()} {'≥' if k.endswith('min') else '≤'} {v}" for k, v in s.items() if k != "name")
        seg_rows.append([s["name"], rule])
    add(_table(["Segment", "Rule (R, F, M scores)"], seg_rows, "ll"))
    add("")
    add(_table(["Boundary", "Recency (days)", "Purchase-days", "Real spending"],
               [[f"{100 * q:.0f}th percentile", _num(r), _num(f), _usd(m)]
                for q, r, f, m in zip(cv["rfm_quantiles"], *cut)]))
    r_max = cv["segments"][-1]["r_max"]
    add(f"\nR ≤ {r_max} means more than {_num(cut[0][len(cut[0]) - r_max])} days since the last purchase at the snapshot, "
        "often an ordinary gap between orders, so segments on that side are named 'less recent': segment names describe "
        "RFM position only, not a churn prediction, and no account is treated as permanently lost.\n")
    snaps = [r[0] for r in con.execute("SELECT DISTINCT snapshot_date FROM mart.rfm_segments ORDER BY 1").fetchall()]
    seg_names = [s["name"] for s in cv["segments"]]
    mix = {(d, s): r for d, s, *r in con.execute(
        "SELECT snapshot_date, segment, accounts, share_of_accounts, share_of_real_spending, shared_share, "
        "median_recency_days, median_purchase_days, median_real_spending FROM mart.rfm_segments").fetchall()}
    add("Segment mix (category labels not used):\n")
    rows = []
    for s in seg_names:
        row = [s]
        for d in snaps:
            r = mix.get((d, s))
            row.append("–" if r is None else (f"<{minimum}" if r[0] < minimum else f"{r[0]:,} ({_pct(r[1])})"))
        rows.append(row)
    add(_table(["Segment"] + [f"{d:%b %Y}" for d in snaps], rows))
    first, top = mix.get((snaps[0], seg_names[0])), mix.get((snaps[-1], seg_names[0]))
    if first and top and len(snaps) > 1:
        add(f"\nBecause the boundaries are fixed, segment shares move with real activity: {seg_names[0]} were "
            f"{_pct(first[1])} of accounts with a purchase in the 12 months to {snaps[0]} and {_pct(top[1])} at "
            f"{snaps[-1]}.")
    evaluation = cfg["modeling"]["evaluation_snapshot"]
    latest_eval = evaluation if evaluation in snaps else snaps[-1]
    add(f"\nProfile at {latest_eval} (real dollars):\n")
    rows = []
    for s in seg_names:
        r = mix.get((latest_eval, s))
        if r is None or r[0] < minimum:
            continue
        rows.append([s, f"{r[0]:,}", _pct(r[2]), _pct(r[3]), _num(r[4]), _num(r[5]), _usd(r[6])])
    add(_table(["Segment", "Accounts", "Share of real spending", "Shared accounts", "Median recency (days)",
                "Median purchase-days", "Median real spending"], rows))
    add("")

    add("**Migration** to the next October snapshot (row shares). Accounts with no purchase in the 12 months before "
        "the next snapshot move to the lapsed state, so no account disappears. Lapsed means inactive for a year, not "
        "permanently churned.\n")
    cols = seg_names + [LAPSED]
    for base, nxt in con.execute("SELECT DISTINCT base_snapshot, next_snapshot FROM mart.rfm_migration ORDER BY 1").fetchall():
        rows, hidden = _crosstab(
            con, f"SELECT base_segment, next_segment, accounts FROM mart.rfm_migration WHERE base_snapshot = DATE '{base}'",
            seg_names, cols, minimum)
        add(f"*{base:%b %Y} → {nxt:%b %Y}*\n")
        add(_table([f"From \\ to"] + [c if c != LAPSED else "Lapsed" for c in cols] + ["Accounts"], rows))
        add(f"\n{hidden} cells hidden (under {minimum} accounts or complementary).\n" if hidden else "")

    # ---- 7. Customer value
    add("## 7. Customer value and the top spending decile\n")
    add(f"- **Top decile:** the first ceil({cv['top_share']:.0%} × accounts) accounts by spending in the 12 months to "
        "each October snapshot (ties broken by account key), among accounts with a purchase in those 12 months.")
    add("- **Next-year share:** the decile's share of the same accounts' spending in the following 12 months. "
        "**Persistence:** share of the decile still in the top decile of next-year spending among the same accounts. "
        f"**Declining:** next-year spending below {cv['decline_ratio']:.0%} of the base year.")
    add(f"- **Dollars:** these measures compare one year with the next, so the main figures use real October 2022 "
        f"dollars ('{MAIN_VARIANT}'), like the RFM scores. Original nominal values reproduce the Section 25 figures and "
        "are kept for reconciliation. Sensitivity variants (A10): records flagged as extreme quantities or abnormal "
        "prices set to zero, and record values winsorized at the 99th and 99.9th percentiles (real dollars, all valid "
        "records). Category labels are not used.\n")
    value = con.execute(
        "SELECT snapshot_date, variant, accounts, top_accounts, top_share_of_base_spending, top_share_of_next_year_spending, "
        "persistence, top_shared, top_shared_share, shared_share_of_top_next_year_spending, top_declining_share "
        "FROM mart.customer_value ORDER BY snapshot_date, variant_order").fetchall()
    value_headers = ["Snapshot", "Accounts", "Top decile", "Share of spending", "Share of next-year spending",
                     "Persistence", "Shared in decile", "Shared share of decile's next-year spending", "Declining"]

    def value_row(r, with_variant=False):
        d, v, n, t, b, nx, p, ts, tss, ss, dc = r
        return [f"{d}"] + ([v] if with_variant else []) + [f"{n:,}", f"{t:,}", _pct(b, 2), _pct(nx, 2), _pct(p),
                                                          f"{ts:,} ({_pct(tss, 2)})", _pct(ss, 2), _pct(dc)]

    main = [r for r in value if r[1] == MAIN_VARIANT]
    add(f"**Main figures (real October 2022 dollars):**\n")
    add(_table(value_headers, [value_row(r) for r in main]))
    if main:
        rng = lambda k: f"{_pct(min(r[k] for r in main))}–{_pct(max(r[k] for r in main))}"
        base_by = {(r[0], r[1]): r[4] for r in value}
        moves = [abs(base_by[(d, v)] - base_by[(d, MAIN_VARIANT)]) for d, v in base_by if v != MAIN_VARIANT]
        add(f"\nThe top decile held {rng(4)} of its year's spending and {rng(5)} of the same accounts' next-year "
            f"spending; {rng(6)} stayed in the top decile; {rng(10)} spent less than half as much the next year. The other "
            f"variants move the base-year share by at most {100 * max(moves):.2f} points, so the concentration is not an "
            "artefact of a few extreme records.")
    add("\n**Reconciliation and sensitivity (all variants):**\n")
    add(_table(value_headers[:1] + ["Variant"] + value_headers[1:], [value_row(r, True) for r in value],
               "llrrrrrrrr"))
    tds = con.execute("SELECT participants, top_accounts, top_shared, top_shared_share, base_shared_share, "
                      "over_representation FROM mart.top_decile_sharing").fetchone()
    add(f"\n**Latest top decile ({start.isoformat()} to {end.isoformat()}, all {tds[0]:,} participants, zero spenders "
        f"included):** {tds[2]:,} of {tds[1]:,} accounts shared ({_pct(tds[3], 2)}), against {_pct(tds[4], 2)} of all "
        f"participants, {tds[5]:.2f} times their share. Shared accounts pool several people, so this is composition, "
        "not a sign that sharers are better customers; targeting on sharing would be unsupported.\n")

    add("## 8. Phase 8 checks\n")
    add(_table(["Check", "Result", "Detail"], [[n, "pass" if p else "FAIL", d] for n, p, d in checks], "lll"))
    add("\nThe historical model performance by account type (spec Section 16) is part of the Phase 9 model audit.\n")
    return "\n".join(out) + "\n"
