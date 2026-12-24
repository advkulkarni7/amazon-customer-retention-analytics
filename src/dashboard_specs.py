"""Phase 12 dashboard exports: what each file holds (implementation plan, Section 8; spec Section 23).

Each `Export` names its dashboard, the SQL for its group rows (aggregates from the mart
layer; merged gift-card labels unless stated, D-046), the SQL for its total rows
(distinct-account counts recomputed at the total level, never summed), and the columns
that drive suppression:

  size_col        accounts (or relationships, `size_unit`) behind each row's figures; a
                  group under the publication minimum (30) has every figure withheld
  additive_cols   columns that add up to a published total within `partition_by`; when a
                  partition has exactly one withheld cell, one more is withheld so it
                  cannot be derived (complementary suppression)
  dq_col          rows flagged as data-quality groups keep their count only (D-050)

Field meanings and the aggregation rule for every column are in FIELDS: SUM (additive),
NEVER SUM (distinct accounts: use the total row), DO NOT AGGREGATE (rates, ratios,
indices, medians, interval bounds) or DIMENSION.
"""

from __future__ import annotations

from dataclasses import dataclass, field

A = "'analysis'"
DIMS = "LEFT JOIN core.dim_category AS dc ON dc.category = {alias}.category"


@dataclass
class Export:
    name: str
    dashboard: str
    title: str
    grain: str
    sql: str
    keys: list[str]
    size_col: str | None = None
    size_unit: str = "accounts"
    totals_sql: str | None = None
    additive_cols: list[str] = field(default_factory=list)
    partition_by: list[str] | None = None
    label_version: str = "merged gift-card labels"
    dq_col: str | None = None
    keep_complementary_rates: bool = True
    excel_sum_cols: list[str] = field(default_factory=list)
    note: str = ""


DASHBOARDS = {
    "1": "1 Executive Overview",
    "2": "2 Customer Retention and Purchase Cycles",
    "3": "3 Churn and Inactivity Diagnostics",
    "4": "4 Seasonality and Demand Planning",
    "5": "5 Customer Segmentation and Value",
    "6": "6 Predictive Targeting and Campaign Economics",
    "M": "Methodology and Data Quality",
}


def exports(cfg: dict) -> list[Export]:
    snapshot = cfg["modeling"]["evaluation_snapshot"].isoformat()
    last_month = int(cfg["exploratory"]["comparison_last_month"])
    years = ", ".join(str(int(y)) for y in cfg["seasonality"]["index_years"])
    forecast_start = f"{min(int(y) for y in cfg['eligibility']['forecast_panel_years']) + 1}-01-01"
    minimum = int(cfg["publication"]["min_accounts_per_group"])
    holiday = ", ".join(str(int(m)) for m in cfg["analysis"]["holiday_months"])
    out: list[Export] = []
    add = out.append

    # ------------------------------------------------------------ 1 Executive
    add(Export(
        "d1_monthly_trend", DASHBOARDS["1"], "Monthly activity and spending", "month (total row: whole window)",
        """SELECT month_start, active_accounts, purchase_days, records, units, spending_nominal, spending_real,
                  spending_per_active_account, spend_per_purchase_day, purchase_days_per_account, category_diversity,
                  gift_card_spending, uncategorized_spending
           FROM mart.monthly_trends ORDER BY month_start""",
        ["month_start"], "active_accounts",
        totals_sql="""SELECT CAST(NULL AS DATE) AS month_start, COUNT(DISTINCT customer_id) AS active_accounts,
                             COUNT(*) AS purchase_days, SUM(records) AS records, SUM(units) AS units,
                             SUM(spending) AS spending_nominal,
                             (SELECT SUM(spending_real) FROM mart.monthly_trends) AS spending_real
                      FROM core.fact_customer_day""",
        label_version="no category labels (account level)",
        excel_sum_cols=["purchase_days", "spending_nominal", "spending_real"]))
    add(Export(
        "d1_period_trends", DASHBOARDS["1"], "Calendar years and comparable January–October periods",
        "period type × year (total row per period type)",
        """SELECT period_type, year, period_start, period_end, is_complete_period, active_accounts, purchase_days,
                  spending_nominal, spending_real, spending_per_active_account, spend_per_purchase_day,
                  purchase_days_per_account, category_diversity, nominal_change_pct, real_change_pct
           FROM mart.period_trends ORDER BY period_type, year""",
        ["period_type", "year"], "active_accounts",
        totals_sql=f"""SELECT 'calendar year' AS period_type, COUNT(DISTINCT customer_id) AS active_accounts,
                              COUNT(*) AS purchase_days, SUM(spending) AS spending_nominal,
                              (SELECT SUM(spending_real) FROM mart.period_trends WHERE period_type = 'calendar year')
                                  AS spending_real
                       FROM core.fact_customer_day
                       UNION ALL
                       SELECT 'January-October', COUNT(DISTINCT customer_id), COUNT(*), SUM(spending),
                              (SELECT SUM(spending_real) FROM mart.period_trends WHERE period_type = 'January-October')
                       FROM core.fact_customer_day WHERE MONTH(order_date) <= {last_month}""",
        label_version="no category labels (account level)"))
    add(Export(
        "d1_spending_decomposition", DASHBOARDS["1"], "January–October spending change in four factors",
        "comparison × basis × variant × factor",
        """SELECT comparison, base_year, compare_year, basis, variant, factor_order, factor, is_headline, value_base,
                  value_compare, change_pct, log_points, dollar_contribution
           FROM mart.spending_decomposition ORDER BY comparison, basis, variant, factor_order""",
        ["comparison", "basis", "variant", "factor_order"], label_version="no category labels (account level)"))
    add(Export(
        "d1_department_contribution", DASHBOARDS["1"], "January–October spending by department",
        "year × department (total row per year)",
        """SELECT year, department, spending, shoppers, spending_share, change_vs_previous_year, change_pct
           FROM mart.department_contribution ORDER BY year, spending DESC""",
        ["year", "department"], "shoppers",
        totals_sql=f"""SELECT YEAR(order_date) AS year, SUM(purchase_value) AS spending,
                              COUNT(DISTINCT customer_id) AS shoppers
                       FROM core.fact_purchases WHERE MONTH(order_date) <= {last_month} GROUP BY 1""",
        additive_cols=["spending", "change_vs_previous_year"], partition_by=["year"],
        excel_sum_cols=["spending"]))
    add(Export(
        "d1_concentration_curve", DASHBOARDS["1"], "Cumulative share of spending by account decile",
        "12-month window × variant × account decile",
        """SELECT window_end, variant, account_decile, cumulative_spending_share
           FROM mart.concentration_curve ORDER BY window_end, variant, account_decile""",
        ["window_end", "variant", "account_decile"], label_version="no category labels (account level)",
        note="Each decile is 10% of the window's active accounts (over 400 accounts)."))

    # ------------------------------------------------------------ 2 Retention
    add(Export(
        "d2_cohort_heatmap", DASHBOARDS["2"], "Category-adoption cohort retention by month since adoption",
        "category group × adoption year × month since adoption",
        """SELECT group_name, cohort_year, month_offset, cohort_size, observable_members, active_members,
                  retention_rate, cumulative_repeat_rate, observable_members = 0 AS is_unobservable
           FROM mart.category_cohort_retention ORDER BY group_name, cohort_year, month_offset""",
        ["group_name", "cohort_year", "month_offset"], "observable_members", size_unit="relationships",
        note="Blank is not zero: months past the end of the window are unobservable (is_unobservable)."))
    add(Export(
        "d2_repeat_rates", DASHBOARDS["2"], "k-day repeat rates for category-adoption cohorts",
        "scope × group × cohort × horizon",
        f"""SELECT r.scope, r.group_name, dc.department, dc.category_type, r.cohort, r.horizon_days, r.adopters,
                   r.adopters_observable, r.repeaters, r.repeat_rate
            FROM mart.category_repeat_rates AS r
            LEFT JOIN core.dim_category AS dc ON r.scope = 'category' AND dc.category = r.group_name
            WHERE r.label_version = {A} ORDER BY r.scope, r.group_name, r.cohort, r.horizon_days""",
        ["scope", "group_name", "cohort", "horizon_days"], "adopters_observable", size_unit="relationships",
        note="For a single category each relationship is one account; for groups of categories, relationships."))
    add(Export(
        "d2_kaplan_meier", DASHBOARDS["2"], "Kaplan–Meier probability of a second purchase in the category",
        "group × day since first purchase",
        f"""SELECT k.group_name, dc.department, dc.category_type, k.day, k.at_risk, k.repeat_events, k.survival,
                   1 - k.survival AS repeat_probability
            FROM mart.kaplan_meier_curve AS k LEFT JOIN core.dim_category AS dc ON dc.category = k.group_name
            WHERE k.label_version = {A} ORDER BY k.group_name, k.day""",
        ["group_name", "day"], "at_risk", size_unit="relationships",
        keep_complementary_rates=False, note="Points with fewer than 30 relationships at risk are withheld."))
    add(Export(
        "d2_time_to_second_purchase", DASHBOARDS["2"], "Median days to a second purchase (Kaplan–Meier)", "group",
        f"""SELECT t.group_name, dc.department, dc.category_type, t.adopters, t.repeat_events, t.censored,
                   t.km_median_days
            FROM mart.time_to_second_purchase AS t LEFT JOIN core.dim_category AS dc ON dc.category = t.group_name
            WHERE t.label_version = {A} ORDER BY t.group_name""",
        ["group_name"], "adopters", size_unit="relationships"))
    add(Export(
        "d2_purchase_cycles", DASHBOARDS["2"], "Purchase-cycle distributions (gaps between purchase-days)",
        "scope × category (total row: accounts with a repeat in any category)",
        f"""SELECT p.scope, p.category, dc.department, dc.category_type, p.repeat_customers, p.gaps, p.interval_p25,
                   p.interval_median, p.interval_p75, p.interval_mean, p.customer_weighted_median, p.customer_weighted_mean
            FROM mart.purchase_cycles AS p {DIMS.format(alias='p')}
            WHERE p.label_version = {A} ORDER BY p.scope, p.category""",
        ["scope", "category"], "repeat_customers",
        totals_sql="""SELECT 'category' AS scope, 'All categories' AS category, COUNT(DISTINCT customer_id) AS repeat_customers
                      FROM (SELECT customer_id, category FROM core.fact_customer_category_day
                            GROUP BY 1, 2 HAVING COUNT(*) >= 2)""",
        note="For category types, the count is customer-category pairs (relationships)."))
    add(Export(
        "d2_customer_cohorts", DASHBOARDS["2"], "Annual first-observed customer cohorts (supplementary)",
        "first-observed year × month offset (total row: all participants)",
        """SELECT cohort_year, is_left_censored, month_offset, cohort_size, observable_members, active_members,
                  retention_rate
           FROM mart.customer_cohort_retention ORDER BY cohort_year, month_offset""",
        ["cohort_year", "month_offset"], "cohort_size",
        totals_sql="SELECT COUNT(*) AS cohort_size FROM core.dim_customer WHERE has_valid_purchase",
        additive_cols=["cohort_size", "observable_members", "active_members"], partition_by=["month_offset"],
        label_version="no category labels (account level)",
        note="The 2018 cohort is left-censored: its members may have bought before 2018."))

    # ------------------------------------------------------------ 3 Churn
    add(Export(
        "d3_inactivity_thresholds", DASHBOARDS["3"], "Inactivity rules from 30 to 270 days",
        "level × snapshot × threshold",
        f"""SELECT level, snapshot_date, threshold_days, eligible, nonreturners, flagged, flagged_returned,
                   flagged_nonreturned, precision, recall, prevalence, lift
            FROM mart.inactivity_thresholds WHERE label_version = {A} OR level = 'account'
            ORDER BY level, snapshot_date, threshold_days""",
        ["level", "snapshot_date", "threshold_days"], "flagged", size_unit="accounts or relationships (level)",
        note="Account-level rows count any purchase, so they do not depend on category labels."))
    add(Export(
        "d3_active_elsewhere", DASHBOARDS["3"], "Headline 1: inactive in a category, active elsewhere (account level)",
        "snapshot",
        f"""SELECT snapshot_date, eligible_accounts, accounts_with_inactive_category,
                   accounts_with_inactive_category::DOUBLE / eligible_accounts AS flagged_account_share,
                   accounts_inactive_category_active_elsewhere,
                   accounts_inactive_category_active_elsewhere::DOUBLE / NULLIF(accounts_with_inactive_category, 0)
                       AS active_elsewhere_share_of_flagged,
                   accounts_active_recently, accounts_active_recently::DOUBLE / eligible_accounts AS active_overall_share,
                   eligible_relationships, inactive_relationships, return_rate_active_elsewhere,
                   return_rate_not_active_elsewhere, inactive_returned, inactive_holiday_returns
            FROM mart.active_elsewhere WHERE label_version = {A} ORDER BY snapshot_date""",
        ["snapshot_date"], "eligible_accounts",
        note="Headline 1 is at account level (D-009, owner's Phase 12 note). Relationship counts are context only."))
    add(Export(
        "d3_overdue_rules", DASHBOARDS["3"], "Overdue rules 1–7 at their own volume and at the 90-day rule's volume",
        "snapshot × rule",
        f"""SELECT snapshot_date, rule_order, rule_sort, rule, is_in_sample, eligible, nonreturners, flagged,
                   flagged_nonreturned, precision, recall, prevalence
            FROM mart.overdue_rules WHERE label_version = {A} ORDER BY snapshot_date, rule_order, rule_sort""",
        ["snapshot_date", "rule_order", "rule"], "flagged", size_unit="relationships",
        note="Each rule at its own volume. Rule 2 has one row per fixed threshold; Rule 6 has a 4+ purchase-day "
             "sensitivity row."))
    add(Export(
        "d3_overdue_rules_matched", DASHBOARDS["3"], "Ranking rules at the 90-day rule's volume (expected precision "
        "across ties)", "snapshot × ranking rule",
        f"""SELECT snapshot_date, rule_order, rule, is_in_sample, volume AS matched_volume,
                   expected_precision AS precision_at_90_day_volume
            FROM mart.overdue_rules_matched_volume WHERE label_version = {A} ORDER BY snapshot_date, rule_order""",
        ["snapshot_date", "rule_order"], "matched_volume", size_unit="relationships",
        note="Every ranking rule flags the same number of relationships as the fixed 90-day rule, so precisions compare "
             "like for like. Rule 5 here is the official category-interval figure (D-045)."))
    add(Export(
        "d3_same_product_returns", DASHBOARDS["3"], "What returning shoppers rebuy", "snapshot",
        f"""SELECT snapshot_date, returners, returners_complete_ids, exact_first_return, exact_any, identical_only,
                   mixed, different_only, identifiers_unavailable,
                   exact_any::DOUBLE / NULLIF(returners_complete_ids, 0) AS exact_any_share
            FROM mart.same_product_returns WHERE label_version = {A} ORDER BY snapshot_date""",
        ["snapshot_date"], "returners_complete_ids", size_unit="relationships"))

    # ------------------------------------------------------------ 4 Seasonality
    panel = f"JOIN core.category_panel AS cp ON cp.label_version = {A} AND cp.category = {{alias}}.category AND cp.is_panel"
    add(Export(
        "d4_category_month", DASHBOARDS["4"], "Panel categories by calendar month",
        "category × month (total row per month: all panel categories)",
        f"""SELECT m.category, dc.department, dc.category_type, m.month_start, YEAR(m.month_start) AS year,
                   MONTH(m.month_start) AS month, m.purchase_days, m.shoppers
            FROM core.fact_category_month AS m {panel.format(alias='m')} {DIMS.format(alias='m')}
            ORDER BY m.category, m.month_start""",
        ["category", "month_start"], "shoppers",
        totals_sql=f"""SELECT CAST(DATE_TRUNC('month', d.order_date) AS DATE) AS month_start,
                              YEAR(d.order_date) AS year, MONTH(d.order_date) AS month,
                              COUNT(*) AS purchase_days, COUNT(DISTINCT d.customer_id) AS shoppers
                       FROM core.fact_customer_category_day AS d {panel.format(alias='d')} GROUP BY 1, 2, 3""",
        additive_cols=["purchase_days"], partition_by=["month_start"], excel_sum_cols=["purchase_days"],
        note="Cells with fewer than 30 shoppers are withheld; use d4_category_month_of_year for the heatmap."))
    add(Export(
        "d4_category_month_of_year", DASHBOARDS["4"], "Seasonal heatmap: panel categories by month of year",
        f"category × month of year, pooled over {years} (total row per month)",
        f"""WITH d AS (
                SELECT d.category, MONTH(d.order_date) AS month, d.customer_id, d.order_date
                FROM core.fact_customer_category_day AS d {panel.format(alias='d')}
                WHERE YEAR(d.order_date) IN ({years})),
            days AS (SELECT MONTH(date) AS month, COUNT(*) AS calendar_days FROM core.dim_date
                     WHERE year IN ({years}) GROUP BY 1),
            cells AS (SELECT category, month, COUNT(*) AS purchase_days, COUNT(DISTINCT customer_id) AS shoppers
                      FROM d GROUP BY 1, 2),
            rates AS (SELECT c.*, c.purchase_days::DOUBLE / days.calendar_days AS purchase_days_per_day
                      FROM cells AS c JOIN days USING (month))
            SELECT r.category, dc.department, dc.category_type, hi.panel_adjusted_index, r.month, r.purchase_days,
                   r.shoppers, r.purchase_days_per_day,
                   r.purchase_days_per_day / (SUM(r.purchase_days) OVER (PARTITION BY r.category)
                       / (SELECT SUM(calendar_days) FROM days)) AS monthly_index
            FROM rates AS r {DIMS.format(alias='r')}
            LEFT JOIN mart.holiday_indices AS hi ON hi.label_version = {A} AND hi.category = r.category
            ORDER BY r.category, r.month""",
        ["category", "month"], "shoppers",
        totals_sql=f"""SELECT MONTH(d.order_date) AS month, COUNT(*) AS purchase_days,
                              COUNT(DISTINCT d.customer_id) AS shoppers
                       FROM core.fact_customer_category_day AS d {panel.format(alias='d')}
                       WHERE YEAR(d.order_date) IN ({years}) GROUP BY 1""",
        additive_cols=["purchase_days"], partition_by=["month"], excel_sum_cols=["purchase_days"],
        note="Monthly index = the month's purchase-days per calendar day ÷ the category's average per day (1 = average)."))
    add(Export(
        "d4_category_profile", DASHBOARDS["4"], "Holiday indices and purchase cycles by panel category",
        "panel category",
        f"""SELECT h.category, dc.department, dc.category_type, dc.shoppers AS category_shoppers,
                   h.holiday_purchase_days, h.other_purchase_days, h.holiday_concentration, h.raw_index,
                   h.panel_adjusted_index, h.year_normalized_index,
                   CASE WHEN p.repeat_customers >= {minimum} THEN p.repeat_customers END AS repeat_customers,
                   CASE WHEN p.repeat_customers >= {minimum} THEN p.interval_median END AS interval_median,
                   CASE WHEN p.repeat_customers >= {minimum} THEN p.customer_weighted_median END AS customer_weighted_median
            FROM mart.holiday_indices AS h {DIMS.format(alias='h')}
            LEFT JOIN mart.purchase_cycles AS p ON p.label_version = h.label_version AND p.scope = 'category'
                                               AND p.category = h.category
            WHERE h.label_version = {A} AND h.is_panel ORDER BY h.category""",
        ["category"], "category_shoppers",
        note="Cycle versus seasonality scatter: interval_median (x) against panel_adjusted_index (y). The median gap "
             "is withheld (blank) where fewer than 30 shoppers repeated."))
    add(Export(
        "d4_holiday_cohorts", DASHBOARDS["4"], "First holiday buyers and their returns", "panel category × cohort "
        "(total row per cohort: accounts in any panel category)",
        f"""SELECT h.category, dc.department, dc.category_type, h.cohort, h.eligible, h.returned_jan_feb,
                   h.returned_jan_oct, h.returned_next_holiday, h.returned_next_holiday_skipping_jan_oct,
                   h.returned_next_holiday::DOUBLE / h.eligible AS next_holiday_rate,
                   h.returned_jan_oct::DOUBLE / h.eligible AS jan_oct_rate
            FROM mart.holiday_cohorts AS h {panel.format(alias='h')} {DIMS.format(alias='h')}
            WHERE h.label_version = {A} ORDER BY h.category, h.cohort""",
        ["category", "cohort"], "eligible",
        totals_sql=f"""WITH firsts AS (
                           SELECT d.category, d.customer_id, MIN(d.order_date) AS first_date
                           FROM core.fact_customer_category_day AS d {panel.format(alias='d')}
                           WHERE MONTH(d.order_date) IN ({holiday})
                             AND YEAR(d.order_date) IN ({', '.join(str(int(y)) for y in cfg['seasonality']['cohort_years'])})
                           GROUP BY 1, 2)
                       SELECT CAST(YEAR(first_date) AS VARCHAR) AS cohort, COUNT(DISTINCT customer_id) AS eligible
                       FROM firsts GROUP BY 1
                       UNION ALL SELECT 'pooled', COUNT(DISTINCT customer_id) FROM firsts""",
        note="Each row counts accounts in one category; the total row counts accounts across all panel categories."))
    add(Export(
        "d4_return_curves", DASHBOARDS["4"], "Signature chart: return probability by days since the last purchase",
        "series (category type or single category) × snapshot × 30-day recency band",
        """SELECT 'category type' AS series_kind, category_type AS series, snapshot, recency_bucket_start,
                  relationships, return_rate, holiday_return_rate
           FROM mart.return_probability_by_recency
           UNION ALL
           SELECT 'single category', category, 'pooled', recency_bucket_start, relationships,
                  returned::DOUBLE / relationships, holiday_returned::DOUBLE / relationships
           FROM mart.return_probability_selected
           ORDER BY 1, 2, 3, 4""",
        ["series_kind", "series", "snapshot", "recency_bucket_start"], "relationships", size_unit="relationships",
        keep_complementary_rates=False,
        note="Calendars and hanging ornaments sit beside the type curves (D-050); their bands are pooled to reach 30 "
             "accounts. Also used by Dashboard 3 (category type filter)."))
    add(Export(
        "d4_forecast_monthly", DASHBOARDS["4"], "Forecast comparison: panel totals by month and method",
        "month × method (315 panel categories)",
        f"""SELECT month_start, method_order, method, actual_total, forecast_total, wape, bias, bias_labelling_adjusted,
                   missing_category_rate
            FROM mart.forecast_monthly WHERE label_version = {A} ORDER BY month_start, method_order""",
        ["month_start", "method_order"],
        note="Panel forecasts describe this sample, not Amazon-wide demand."))
    add(Export(
        "d4_forecast_accuracy", DASHBOARDS["4"], "Forecast accuracy by period, holiday months and category type",
        "scope × period × method",
        f"""SELECT scope_order, scope, period_order, period, period_type, method_order, method, categories, months,
                   category_months, actual_total, forecast_total, wape, mae, bias, wape_labelling_adjusted,
                   bias_labelling_adjusted
            FROM mart.forecast_accuracy WHERE label_version = {A} ORDER BY scope_order, scope, period_order, method_order""",
        ["scope", "period", "method_order"]))
    add(Export(
        "d4_forecast_type_choice", DASHBOARDS["4"], "A forecast method per category type, chosen on 2021 (D-054)",
        "scope",
        f"""SELECT scope_order, scope, chosen_on, chosen_method, choice_wape, evaluated_on, evaluation_wape,
                   evaluation_bias, evaluation_wape_blend, evaluation_bias_blend, evaluation_best_method,
                   evaluation_best_wape
            FROM mart.forecast_type_choice WHERE label_version = {A} ORDER BY scope_order, scope""",
        ["scope"], note="evaluation_best_* is picked on the evaluation period itself: description only."))
    add(Export(
        "d4_forecast_category", DASHBOARDS["4"], "Forecasts for categories with 30+ shoppers in every month",
        "category × month × method",
        f"""WITH ok AS (SELECT category FROM mart.forecast_grid WHERE label_version = {A}
                        AND month_start >= DATE '{forecast_start}' GROUP BY 1 HAVING MIN(shoppers) >= {minimum})
            SELECT f.category, dc.department, dc.category_type, f.month_start, f.method_order, f.method, f.actual,
                   f.actual_shoppers, f.forecast, f.error, f.abs_error
            FROM mart.fact_forecast AS f JOIN ok USING (category) {DIMS.format(alias='f')}
            WHERE f.label_version = {A} ORDER BY f.category, f.month_start, f.method_order""",
        ["category", "month_start", "method_order"], "actual_shoppers",
        note="Only categories with 30+ shoppers in every month from 2019 on: a forecast from earlier months would "
             "otherwise reveal a withheld month. All 315 categories are in the panel totals."))

    # ------------------------------------------------------------ 5 Segmentation
    add(Export(
        "d5_rfm_segments", DASHBOARDS["5"], "RFM segments (fixed real-dollar cut-offs, A5)",
        "snapshot × segment (total row per snapshot)",
        """SELECT snapshot_date, segment_order, segment, accounts, share_of_accounts, median_recency_days,
                  median_purchase_days, median_real_spending, share_of_real_spending, shared_share
           FROM mart.rfm_segments ORDER BY snapshot_date, segment_order""",
        ["snapshot_date", "segment_order"], "accounts",
        totals_sql="SELECT snapshot_date, COUNT(DISTINCT customer_id) AS accounts FROM snap.rfm_scores GROUP BY 1",
        additive_cols=["accounts", "share_of_accounts", "share_of_real_spending"], partition_by=["snapshot_date"],
        label_version="no category labels (account level)", excel_sum_cols=["accounts"],
        note="Segment names describe recency; none implies churn (D-050)."))
    add(Export(
        "d5_rfm_migration", DASHBOARDS["5"], "RFM migration with a lapsed state",
        "base snapshot × base segment × next segment (total row per base segment)",
        """SELECT base_snapshot, next_snapshot, base_segment_order, base_segment, next_segment_order, next_segment,
                  accounts, row_share
           FROM mart.rfm_migration ORDER BY base_snapshot, base_segment_order, next_segment_order""",
        ["base_snapshot", "base_segment_order", "next_segment_order"], "accounts",
        totals_sql="""SELECT base_snapshot, next_snapshot, base_segment_order, base_segment, SUM(accounts) AS accounts
                      FROM mart.rfm_migration GROUP BY 1, 2, 3, 4""",
        additive_cols=["accounts", "row_share"], partition_by=["base_snapshot", "base_segment_order"],
        label_version="no category labels (account level)", excel_sum_cols=["accounts"],
        note="Each base-segment row partitions that segment's accounts, so its total is a sum over disjoint cells."))
    add(Export(
        "d5_customer_value", DASHBOARDS["5"], "Top-decile value persistence and declining high-value accounts",
        "snapshot × value variant",
        """SELECT snapshot_date, variant_order, variant, accounts, base_spending, next_year_spending, top_accounts,
                  top_share_of_base_spending, top_share_of_next_year_spending, persistence, top_shared, top_shared_share,
                  shared_share_of_top_next_year_spending, top_declining, top_declining_share
           FROM mart.customer_value ORDER BY snapshot_date, variant_order""",
        ["snapshot_date", "variant_order"], "top_accounts", label_version="no category labels (account level)",
        note="Main figures: the 'original (real)' variant (D-050)."))
    add(Export(
        "d5_top_decile_sharing", DASHBOARDS["5"], "Shared accounts in the latest top spending decile", "one row",
        """SELECT participants, top_accounts, top_shared, top_shared_share, base_shared_share, over_representation
           FROM mart.top_decile_sharing""",
        [], "top_accounts", label_version="no category labels (account level)",
        note="Sharing was asked after the period it describes (November 2022 – March 2023)."))
    add(Export(
        "d5_account_composition", DASHBOARDS["5"], "Spending, purchase frequency and category diversity by survey group",
        "dimension × group (total row per dimension)",
        """SELECT dimension, group_value, participants, active_participants, median_purchase_days, mean_purchase_days,
                  median_spending, mean_spending, median_categories, mean_categories, is_data_quality_group,
                  is_suppressed OR count_withheld_complementary AS withheld_in_source
           FROM mart.account_composition ORDER BY dimension, group_value""",
        ["dimension", "group_value"], "participants",
        totals_sql="""SELECT d.dimension, COUNT(*) AS participants
                      FROM core.dim_customer AS c CROSS JOIN (SELECT DISTINCT dimension FROM mart.account_composition) AS d
                      WHERE c.has_valid_purchase GROUP BY 1""",
        additive_cols=["participants", "active_participants"], partition_by=["dimension"],
        dq_col="is_data_quality_group", label_version="no category labels (account level)",
        excel_sum_cols=["participants"],
        note="Latest 12 months. Data-quality groups (no survey response, state not matched) show a count only (D-050)."))

    # ------------------------------------------------------------ 6 Targeting and economics
    add(Export(
        "d6_model_comparison", DASHBOARDS["6"], "Model comparison (inactive relationships)",
        "objective × stage × model",
        f"""SELECT objective, stage, model_order, model, relationships, accounts, positives, base_rate, auc, auc_ci_low,
                   auc_ci_high, average_precision, top10_return_rate, top10_return_ci_low, top10_return_ci_high,
                   top10_non_return_precision, top10_non_return_ci_low, top10_non_return_ci_high, mean_predicted,
                   mean_predicted_calibrated, brier, brier_calibrated, supported_categories, within_category_mean_auc
            FROM mart.model_performance WHERE label_version = {A} AND population = 'inactive'
            ORDER BY objective, stage, model_order""",
        ["objective", "stage", "model_order"], "accounts",
        note="2021 is a retrospective benchmark, not a blind holdout (D-019)."))
    add(Export(
        "d6_lift_by_decile", DASHBOARDS["6"], "Observed return rate and lift by decile of predicted probability",
        "objective × model × calibration version × decile",
        f"""SELECT c.objective, c.model, c.version, c.decile, c.relationships, c.mean_predicted, c.observed_rate,
                   c.observed_rate / p.base_rate AS lift
            FROM mart.model_calibration AS c
            JOIN mart.model_performance AS p ON p.label_version = c.label_version AND p.objective = c.objective
                 AND p.model = c.model AND p.population = 'inactive' AND p.stage = 'benchmark'
            WHERE c.label_version = {A} ORDER BY c.objective, c.model, c.version, c.decile""",
        ["objective", "model", "version", "decile"], "relationships", size_unit="relationships"))
    add(Export(
        "d6_targeting_policy", DASHBOARDS["6"], "Win-back precision at fixed volumes (replenishable sets lead, D-052)",
        "category set × policy × approach × volume",
        f"""SELECT CASE category_set WHEN 'replenishable (frozen typology)' THEN 1
                                     WHEN 'replenishable under both gap measures' THEN 2
                                     WHEN 'four-category benchmark' THEN 3 ELSE 4 END AS set_order,
                   category_set, category_set LIKE 'replenishable%' AS is_headline, policy, approach_order, approach,
                   volume_label, categories, candidates, ROUND(selected, 6) AS selected, precision, ci_low, ci_high, baseline, baseline_ci_low,
                   baseline_ci_high, difference_vs_recency, difference_ci_low, difference_ci_high
            FROM mart.targeting_policy WHERE label_version = {A}
            ORDER BY set_order, policy, approach_order, volume_label""",
        ["category_set", "policy", "approach", "volume_label"], "selected",
        size_unit="accounts or relationships (policy)",
        note="Non-return precision ranks lapse risk; it does not measure campaign responsiveness."))
    add(Export(
        "d6_category_mix", DASHBOARDS["6"], "Category-type mix of the selected accounts",
        "category set × approach × volume × category type (total row per selection)",
        f"""SELECT category_set, approach_order, approach, volume_label, type_order, category_type, accounts, share,
                   non_return_rate
            FROM mart.targeting_category_mix WHERE label_version = {A}
            ORDER BY category_set, approach_order, volume_label, type_order""",
        ["category_set", "approach", "volume_label", "type_order"], "accounts",
        totals_sql=f"""SELECT category_set, approach_order, approach, volume_label, SUM(accounts) AS accounts
                       FROM mart.targeting_category_mix WHERE label_version = {A} GROUP BY 1, 2, 3, 4""",
        additive_cols=["accounts", "share"], partition_by=["category_set", "approach", "volume_label"],
        excel_sum_cols=["accounts"],
        note="Each account has one selected category, so the types partition the selection."))
    add(Export(
        "d6_sharing_audit", DASHBOARDS["6"], "Model performance by account sharing (audit only)",
        "objective × account group × model",
        f"""SELECT objective, account_group, model, relationships, accounts, base_rate, auc, top10_return_rate,
                   top10_non_return_precision, mean_predicted, mean_predicted_calibrated
            FROM mart.model_sharing_audit WHERE label_version = {A} AND account_group IN ('shared', 'individual')
            ORDER BY objective, model, account_group""",
        ["objective", "account_group", "model"], "accounts",
        note="Account sharing is never a model feature; the survey was answered after the evaluation year."))
    add(Export(
        "d6_control_rates", DASHBOARDS["6"], "Simulator input: observed 60-day control purchase rate by depth",
        "targeting depth",
        """SELECT depth, candidate_accounts, accounts, returned_in_window AS purchases, control_rate, ci_low, ci_high,
                  added_accounts, added_accounts_rate, return_rate_12m, outcome_window_days
           FROM mart.economics_control_rates ORDER BY depth""",
        ["depth"], "accounts",
        note="Observed with no new intervention (D-055). Depths are nested: never sum accounts or purchases across "
             "rows. Within 5–20% the differences are noise (owner, Phase 11 approval)."))
    add(Export(
        "d6_simulator_parameters", DASHBOARDS["6"], "Simulator parameters and observed inputs", "parameter",
        """SELECT kind, name, value, unit, note FROM mart.economics_inputs ORDER BY kind DESC, name""",
        ["kind", "name"], label_version="merged gift-card labels (observed inputs)"))
    add(Export(
        "d6_profit_sensitivity", DASHBOARDS["6"], "Net incremental contribution per 1,000 targeted accounts",
        "discount × depth × assumed effect",
        """SELECT discount, depth, accounts, control_rate, assumed_effect, treatment_rate,
                  incremental_purchases_per_1000_accounts, contribution_before_costs_per_1000_accounts,
                  coupon_cost_per_1000_accounts, contact_cost_total_per_1000_accounts, net_contribution_per_1000_accounts,
                  roi, break_even_rate, break_even_lift, coupon_cost_per_incremental_purchase
           FROM mart.economics_sensitivity ORDER BY discount, depth, assumed_effect""",
        ["discount", "depth", "assumed_effect"], "accounts",
        note="Simulated under labelled assumptions; not realized savings. Money per 1,000 targeted accounts."))
    add(Export(
        "d6_break_even", DASHBOARDS["6"], "Break-even lift by depth and discount (headline)", "depth × discount",
        """SELECT depth, accounts, control_rate, discount, break_even_rate, break_even_lift,
                  break_even_rate > 1 AS is_unreachable, discount_share_of_unit_contribution
           FROM mart.economics_break_even ORDER BY discount, depth""",
        ["depth", "discount"], "accounts"))

    # ------------------------------------------------------------ Methodology
    add(Export(
        "m_data_lineage", DASHBOARDS["M"], "Audited raw records to analyzed records", "measure",
        """WITH s AS (SELECT d.* FROM meta.dataset_summary AS d JOIN meta.pipeline_runs AS r USING (run_id)
                      ORDER BY r.started_at DESC LIMIT 1)
           SELECT 1 AS step, 'audited raw' AS stage, 'records' AS measure, raw_records::DOUBLE AS value FROM s
           UNION ALL SELECT 2, 'audited raw', 'participants (survey respondents)', survey_participants FROM s
           UNION ALL SELECT 3, 'excluded', 'records after the analysis window', records_after_window FROM s
           UNION ALL SELECT 4, 'excluded', 'records before the analysis window', records_before_window FROM s
           UNION ALL SELECT 5, 'excluded', 'quarantined records', quarantined_records FROM s
           UNION ALL SELECT 6, 'excluded', 'participants without a valid purchase', survey_without_valid_purchase FROM s
           UNION ALL SELECT 7, 'analyzed', 'records', valid_records FROM s
           UNION ALL SELECT 8, 'analyzed', 'participants', valid_participants FROM s
           UNION ALL SELECT 9, 'analyzed', 'months', analysis_months FROM s
           UNION ALL SELECT 10, 'analyzed', 'spending (nominal $)', valid_spending FROM s
           UNION ALL SELECT 11, 'analyzed', 'named categories', named_categories FROM s
           UNION ALL SELECT 12, 'analyzed', 'records without a category', missing_category_records FROM s
           UNION ALL SELECT 13, 'analyzed', 'customer purchase-days', customer_purchase_days FROM s
           UNION ALL SELECT 14, 'sensitivity', 'records after removing repeated rows', dedup_records FROM s
           ORDER BY step""",
        ["step"], label_version="no category labels",
        note="Public materials distinguish audited raw records from analyzed records."))
    add(Export(
        "m_missing_categories", DASHBOARDS["M"], "Records without a category by year", "year",
        """SELECT YEAR(month_start) AS year, SUM(records) AS records, SUM(missing_category_records) AS missing_category_records,
                  SUM(missing_category_records)::DOUBLE / SUM(records) AS missing_category_rate
           FROM mart.forecast_labelling WHERE records > 0 GROUP BY 1 ORDER BY 1""",
        ["year"], label_version="no category labels", excel_sum_cols=["records", "missing_category_records"]))
    return out


# --------------------------------------------------------------------------
# Field definitions: (description, aggregation rule)
# --------------------------------------------------------------------------
SUM, NEVER, NOAGG, DIM = "SUM", "NEVER SUM", "DO NOT AGGREGATE", "DIMENSION"

FIELDS: dict[str, tuple[str, str]] = {
    # provenance and structure
    "analysis_source": ("Source copy behind the figures (kaggle until the Harvard comparison passes)", DIM),
    "source_status": ("provisional or canonical (D-031)", DIM),
    "provisional_note": ("The provisional label to show in every dashboard footer", DIM),
    "label_version": ("Category-label version of the figures (D-046)", DIM),
    "row_type": ("group = one row of the grain; total = the total for its reporting level (distinct counts "
                 "recomputed, never summed)", DIM),
    "is_suppressed": ("True when the group has fewer than 30 accounts: its figures are withheld (blank)", DIM),
    "is_complementary": ("True when a count is withheld so that a small group cannot be derived from a total", DIM),
    # time and keys
    "month_start": ("First day of the month", DIM), "year": ("Calendar year", DIM), "month": ("Month number (1–12)", DIM),
    "period_type": ("calendar year or january-october (comparable periods)", DIM),
    "period_start": ("First day of the period", DIM), "period_end": ("Last day of the period", DIM),
    "is_complete_period": ("True when the period is fully inside the window", DIM),
    "snapshot_date": ("Snapshot date (end of the history window)", DIM), "snapshot": ("Snapshot label", DIM),
    "base_snapshot": ("Snapshot the accounts are scored at", DIM), "next_snapshot": ("Following snapshot", DIM),
    "window_end": ("Last day of the 12-month window", DIM), "variant": ("Calculation variant", DIM),
    "variant_order": ("Display order of the variant", DIM),
    "comparison": ("Years compared", DIM), "base_year": ("Earlier year", DIM), "compare_year": ("Later year", DIM),
    "basis": ("nominal or real (October 2022 dollars)", DIM), "factor_order": ("Display order of the factor", DIM),
    "factor": ("Decomposition factor", DIM), "is_headline": ("True for the headline rows", DIM),
    "department": ("Department of the category (approved mapping, D-038)", DIM),
    "category": ("Named category (merged gift-card labels unless stated)", DIM),
    "category_type": ("Frozen category type (holiday-seasonal, replenishable, infrequent, other)", DIM),
    "group_name": ("Category group (all panel categories, a category type, a department or a category)", DIM),
    "scope": ("Level of the row (category, category type, department, account, all)", DIM),
    "cohort": ("Cohort (year or pooled)", DIM), "cohort_year": ("Adoption or first-observed year", DIM),
    "is_left_censored": ("True for the 2018 cohort: earlier purchases are not observed", DIM),
    "month_offset": ("Months since adoption (0 = adoption month)", DIM),
    "horizon_days": ("Days after the first purchase", DIM), "day": ("Days since the first purchase in the category", DIM),
    "level": ("account or relationship (account × category)", DIM), "threshold_days": ("Inactivity threshold (days)", DIM),
    "rule_order": ("Overdue rule number (1 = fixed 90 days)", DIM), "rule": ("Overdue rule", DIM),
    "rule_sort": ("Display order within the rule (thresholds, sensitivity rows)", DIM),
    "is_in_sample": ("True when the rule's thresholds were chosen on this snapshot (in-sample)", DIM),
    "series_kind": ("category type or single category", DIM), "series": ("Curve name", DIM),
    "recency_bucket_start": ("Start of the 30-day band of days since the last purchase", DIM),
    "method_order": ("Forecast method number", DIM), "method": ("Forecast method", DIM),
    "scope_order": ("Display order of the scope", DIM), "period_order": ("Display order of the period", DIM),
    "period": ("Evaluation period", DIM), "chosen_on": ("Period the method was chosen on", DIM),
    "chosen_method": ("Method chosen on the earlier period", DIM), "evaluated_on": ("Period the choice is judged on", DIM),
    "evaluation_best_method": ("Best method within the evaluation period itself: description only", DIM),
    "segment_order": ("Segment priority order", DIM), "segment": ("RFM segment", DIM),
    "base_segment_order": ("Order of the base segment", DIM), "base_segment": ("Segment at the base snapshot", DIM),
    "next_segment_order": ("Order of the next segment", DIM), "next_segment": ("Segment at the next snapshot (Lapsed = "
                                                                              "no purchase in its 12 months)", DIM),
    "dimension": ("Survey dimension", DIM), "group_value": ("Survey group", DIM),
    "is_data_quality_group": ("True for no-survey-response and state-not-matched groups: count only (D-050)", DIM),
    "withheld_in_source": ("True when the Phase 8 table already withheld the group", DIM),
    "objective": ("annual (12-month return) or holiday (November–December return)", DIM),
    "stage": ("Lineage stage, or for models: validation (2019 model on 2020), benchmark (2021) or september", DIM),
    "model_order": ("Display order of the model", DIM), "model": ("Model or baseline", DIM),
    "version": ("Calibration version", DIM), "decile": ("Decile of predicted probability (1 = lowest)", DIM),
    "set_order": ("Display order: replenishable sets first (D-052)", DIM), "category_set": ("Candidate category set", DIM),
    "policy": ("relationships or one category per account", DIM), "approach_order": ("Display order", DIM),
    "approach": ("Ranking approach", DIM), "volume_label": ("Targeting volume", DIM),
    "type_order": ("Display order of the category type", DIM), "account_group": ("shared or individual account", DIM),
    "depth": ("Targeting depth: share of candidate accounts targeted", DIM), "kind": ("observed or assumption", DIM),
    "name": ("Input name", DIM), "unit": ("Unit", DIM), "note": ("Note", DIM), "discount": ("Discount per coupon ($)", DIM),
    "assumed_effect": ("Assumed absolute increase in the purchase rate (assumption)", DIM),
    "step": ("Lineage step", DIM), "measure": ("Lineage measure", DIM),
    "is_unobservable": ("True when no member can be observed yet: blank, not zero", DIM),
    "is_unreachable": ("True when the break-even rate is above 100%", DIM),
    "account_decile": ("Account decile by spending (1 = top 10%)", DIM),
    # distinct-account counts: never sum
    "active_accounts": ("Distinct accounts with a purchase in the period", NEVER),
    "shoppers": ("Distinct accounts buying in the category (or group) in the period", NEVER),
    "category_shoppers": ("Distinct accounts that ever bought in the category", NEVER),
    "accounts": ("Distinct accounts", NEVER), "participants": ("Distinct analysed participants", NEVER),
    "active_participants": ("Distinct participants with a purchase in the latest 12 months", NEVER),
    "eligible_accounts": ("Distinct accounts with at least one eligible category relationship", NEVER),
    "accounts_with_inactive_category": ("Distinct accounts with an inactive (90+ days) category: flagged", NEVER),
    "accounts_inactive_category_active_elsewhere": ("Flagged accounts with any purchase in the last 90 days", NEVER),
    "accounts_active_recently": ("Eligible accounts with any purchase in the last 90 days", NEVER),
    "repeat_customers": ("Distinct accounts with two or more purchase-days (pairs for category types)", NEVER),
    "cohort_size": ("Members of the cohort at adoption", NEVER),
    "observable_members": ("Cohort members observable in the month", NEVER),
    "active_members": ("Cohort members active in the month", NEVER),
    "eligible": ("Eligible accounts or relationships (see level)", NEVER),
    "top_accounts": ("Accounts in the top spending decile", NEVER), "top_shared": ("Top-decile accounts that are shared", NEVER),
    "top_declining": ("Top-decile accounts whose next-year real spending fell below half", NEVER),
    "candidate_accounts": ("Accounts in the targeting backtest", NEVER),
    "added_accounts": ("Accounts added since the previous depth", NEVER),
    "purchases": ("Targeted accounts that bought in their selected category within the window", NEVER),
    "selected": ("Accounts or relationships selected at the volume", NEVER),
    "candidates": ("Candidate accounts or relationships", NEVER), "categories": ("Number of categories", NEVER),
    "actual_shoppers": ("Distinct accounts buying in the category in the month", NEVER),
    "relationships": ("Account × category relationships", NEVER), "adopters": ("Category adoptions", NEVER),
    "adopters_observable": ("Adoptions with full follow-up for the horizon", NEVER),
    "repeaters": ("Adoptions followed by a repeat within the horizon", NEVER),
    "at_risk": ("Adoptions still at risk on the day", NEVER), "repeat_events": ("Repeat purchases observed", NEVER),
    "censored": ("Adoptions censored before a repeat", NEVER), "positives": ("Relationships that returned", NEVER),
    "nonreturners": ("Eligible accounts or relationships that did not return", NEVER),
    "flagged": ("Accounts or relationships flagged by the rule", NEVER),
    "flagged_returned": ("Flagged that returned", NEVER), "flagged_nonreturned": ("Flagged that did not return", NEVER),
    "eligible_relationships": ("Eligible relationships", NEVER), "inactive_relationships": ("Inactive relationships", NEVER),
    "inactive_returned": ("Inactive relationships that returned within 12 months", NEVER),
    "inactive_holiday_returns": ("Inactive relationships returning in November–December", NEVER),
    "returners": ("Returning relationships", NEVER), "returners_complete_ids": ("Returners with complete product IDs", NEVER),
    "exact_first_return": ("Returners rebuying a history product on the first return day", NEVER),
    "exact_any": ("Returners rebuying a history product at any time in follow-up", NEVER),
    "identical_only": ("Returners buying only history products", NEVER), "mixed": ("Returners buying both", NEVER),
    "different_only": ("Returners buying only new products", NEVER),
    "identifiers_unavailable": ("Returners without complete product IDs", NEVER),
    "returned_jan_feb": ("Cohort accounts returning in January–February", NEVER),
    "returned_jan_oct": ("Cohort accounts returning in January–October", NEVER),
    "returned_next_holiday": ("Cohort accounts returning in the next November–December", NEVER),
    "returned_next_holiday_skipping_jan_oct": ("Next-holiday returners with no January–October purchase", NEVER),
    "supported_categories": ("Categories with 30+ returners and 30+ non-returners", NEVER),
    "months": ("Months in the period", NEVER), "category_months": ("Category-months in the period", NEVER),
    "matched_volume": ("Relationships flagged by the 90-day rule (the matched volume)", NEVER),
    # additive measures
    "purchase_days": ("Customer(-category) purchase-days: an account buying on a day counts once", SUM),
    "records": ("Valid purchase records", SUM), "units": ("Units bought", SUM),
    "spending": ("Spending, nominal dollars", SUM), "spending_nominal": ("Spending, nominal dollars", SUM),
    "spending_real": ("Spending in October 2022 dollars", SUM), "gift_card_spending": ("Gift-card spending, nominal", SUM),
    "uncategorized_spending": ("Spending on records without a category, nominal", SUM),
    "change_vs_previous_year": ("Change in spending from the previous year, nominal dollars", SUM),
    "dollar_contribution": ("LMDI dollar contribution of the factor (sums to the total change)", SUM),
    "holiday_purchase_days": ("November–December purchase-days, index years pooled", SUM),
    "other_purchase_days": ("January–October purchase-days, index years pooled", SUM),
    "actual": ("Actual purchase-days in the month", SUM), "forecast": ("One-step-ahead forecast of purchase-days", SUM),
    "error": ("Forecast minus actual (positive = over-forecast)", SUM), "abs_error": ("Absolute error", SUM),
    "actual_total": ("Actual purchase-days, all categories in scope", SUM),
    "forecast_total": ("Forecast purchase-days, all categories in scope", SUM),
    "base_spending": ("Base-year spending", SUM), "next_year_spending": ("Next-year spending of the same accounts", SUM),
    "missing_category_records": ("Records without a category", SUM), "gaps": ("Gaps between purchase-days", SUM),
    "value": ("Value", NOAGG),
    # rates, ratios, indices, medians: do not aggregate
    **{k: (d, NOAGG) for k, d in {
        "spending_per_active_account": "Spending ÷ active accounts", "spend_per_purchase_day": "Spending ÷ purchase-days",
        "purchase_days_per_account": "Purchase-days ÷ active accounts",
        "category_diversity": "Distinct named categories per active account",
        "nominal_change_pct": "Change from the previous comparable period, nominal (%)",
        "real_change_pct": "Change from the previous comparable period, real (%)",
        "value_base": "Factor value in the earlier year", "value_compare": "Factor value in the later year",
        "change_pct": "Change (%)", "log_points": "Change in log points", "spending_share": "Share of the year's spending",
        "cumulative_spending_share": "Cumulative share of spending", "retention_rate": "Active ÷ observable members",
        "cumulative_repeat_rate": "Share that repeated by the month", "repeat_rate": "Repeaters ÷ observable adopters",
        "survival": "Kaplan–Meier probability of no repeat yet", "repeat_probability": "1 − survival",
        "km_median_days": "Kaplan–Meier median days to a second purchase",
        "interval_p25": "25th percentile gap (days)", "interval_median": "Median gap over all gaps (days)",
        "interval_p75": "75th percentile gap (days)", "interval_mean": "Mean gap (days)",
        "customer_weighted_median": "Median of shoppers' median gaps (days)",
        "customer_weighted_mean": "Mean of shoppers' mean gaps (days)", "precision": "Share of flagged that did not return",
        "recall": "Share of non-returners flagged", "prevalence": "Non-returners ÷ eligible", "lift": "Precision ÷ prevalence",
        "flagged_account_share": "Flagged accounts ÷ eligible accounts",
        "active_elsewhere_share_of_flagged": "Flagged accounts active elsewhere ÷ flagged accounts",
        "active_overall_share": "Eligible accounts with any purchase in the last 90 days ÷ eligible accounts",
        "return_rate_active_elsewhere": "12-month return rate of inactive relationships active elsewhere",
        "return_rate_not_active_elsewhere": "12-month return rate of inactive relationships not active elsewhere",
        "precision_at_90_day_volume": "Expected precision at the 90-day rule's volume (ties shared)",
        "exact_any_share": "Exact-product repeat ÷ returners with complete IDs",
        "purchase_days_per_day": "Purchase-days per calendar day", "monthly_index": "Monthly index (1 = average)",
        "holiday_concentration": "Share of purchase-days in November–December", "raw_index": "Raw holiday index",
        "panel_adjusted_index": "Raw index ÷ panel index", "year_normalized_index": "Mean of yearly raw indices",
        "next_holiday_rate": "Next-holiday returners ÷ eligible", "jan_oct_rate": "January–October returners ÷ eligible",
        "return_rate": "Share returning within 12 months", "holiday_return_rate": "Share returning in November–December",
        "wape": "Σ|forecast − actual| ÷ Σ actual", "mae": "Mean absolute error per category-month", "bias":
            "Σ(forecast − actual) ÷ Σ actual", "bias_labelling_adjusted": "Bias after the labelling adjustment",
        "wape_labelling_adjusted": "WAPE after the labelling adjustment", "missing_category_rate":
            "Records without a category ÷ records", "choice_wape": "WAPE in the choice period",
        "evaluation_wape": "WAPE of the chosen method(s) in the evaluation period",
        "evaluation_bias": "Bias of the chosen method(s) in the evaluation period",
        "evaluation_wape_blend": "WAPE of the blend in the evaluation period",
        "evaluation_bias_blend": "Bias of the blend in the evaluation period",
        "evaluation_best_wape": "Best WAPE within the evaluation period (description only)",
        "share_of_accounts": "Segment accounts ÷ all accounts", "median_recency_days": "Median days since the last purchase",
        "median_purchase_days": "Median purchase-days", "median_real_spending": "Median real spending",
        "share_of_real_spending": "Share of real spending", "shared_share": "Share of accounts that are shared",
        "row_share": "Share of the base segment", "top_share_of_base_spending": "Top decile's share of base spending",
        "top_share_of_next_year_spending": "Top decile's share of next-year spending",
        "persistence": "Share of the top decile still in the next top decile", "top_shared_share": "Shared ÷ top accounts",
        "shared_share_of_top_next_year_spending": "Shared accounts' share of the top decile's next-year spending",
        "top_declining_share": "Declining ÷ top accounts", "base_shared_share": "Shared share among all participants",
        "over_representation": "Top-decile shared share ÷ overall shared share",
        "mean_purchase_days": "Mean purchase-days", "median_spending": "Median spending", "mean_spending": "Mean spending",
        "median_categories": "Median distinct categories", "mean_categories": "Mean distinct categories",
        "base_rate": "Share of positives in the population", "auc": "Area under the ROC curve", "auc_ci_low":
            "AUC, 95% bootstrap lower bound", "auc_ci_high": "AUC, 95% bootstrap upper bound",
        "average_precision": "Average precision", "top10_return_rate": "Return rate among the top 10%",
        "top10_return_ci_low": "Lower bound", "top10_return_ci_high": "Upper bound",
        "top10_non_return_precision": "Non-return precision among the top 10% by lapse risk",
        "top10_non_return_ci_low": "Lower bound", "top10_non_return_ci_high": "Upper bound",
        "mean_predicted": "Mean predicted probability (refit, uncalibrated)",
        "mean_predicted_calibrated": "Mean predicted probability after the transferred 2020 map",
        "brier": "Brier score (refit)", "brier_calibrated": "Brier score after calibration",
        "within_category_mean_auc": "Mean within-category AUC", "observed_rate": "Observed return rate in the decile",
        "ci_low": "95% bootstrap lower bound", "ci_high": "95% bootstrap upper bound",
        "baseline": "Population average non-return rate (no ranking)", "baseline_ci_low": "Lower bound",
        "baseline_ci_high": "Upper bound", "difference_vs_recency": "Precision minus recency's",
        "difference_ci_low": "Lower bound", "difference_ci_high": "Upper bound", "share": "Share of the selection",
        "non_return_rate": "Non-return rate of the picks of this type", "control_rate":
            "Observed purchase rate within the outcome window (no intervention)",
        "added_accounts_rate": "Rate among accounts added since the previous depth",
        "return_rate_12m": "12-month return rate (context)", "outcome_window_days": "Outcome window (days)",
        "treatment_rate": "Control rate + assumed effect",
        "incremental_purchases_per_1000_accounts": "Incremental purchases per 1,000 targeted accounts",
        "contribution_before_costs_per_1000_accounts": "Contribution before costs per 1,000 accounts ($)",
        "coupon_cost_per_1000_accounts": "Coupon cost per 1,000 accounts ($)",
        "contact_cost_total_per_1000_accounts": "Contact cost per 1,000 accounts ($)",
        "net_contribution_per_1000_accounts": "Net incremental contribution per 1,000 targeted accounts ($)",
        "roi": "Net ÷ (coupon + contact cost)", "break_even_rate": "Treatment rate at which net contribution is zero",
        "break_even_lift": "Break-even rate − control rate (absolute)",
        "coupon_cost_per_incremental_purchase": "Coupon cost ÷ incremental purchases ($)",
        "discount_share_of_unit_contribution": "Redeemed discount ÷ contribution per purchase",
    }.items()},
}


# --------------------------------------------------------------------------
# What each chart in docs/tableau_build_guide.md needs from its export
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class Chart:
    """A build-guide chart: the fields it uses must exist; for each filter column, every listed value must have rows
    of `row_type`; among those rows each measure must have at least one published (non-blank) value."""
    dashboard: str
    name: str
    export: str
    fields: tuple[str, ...]
    rows: tuple[tuple[str, tuple], ...] = ()
    measures: tuple[str, ...] = ()
    row_type: str = "group"


OCTOBERS = ("2019-10-31", "2020-10-31", "2021-10-31")
TYPES = ("holiday-seasonal", "replenishable", "infrequent", "other")
METHOD_NAMES = ("previous month", "previous-year month", "3-month moving average",
                "blend (previous-year month and moving average)")

CHARTS: list[Chart] = [
    # 1 Executive Overview
    Chart("1", "KPI tiles: raw and analyzed counts", "m_data_lineage", ("stage", "measure", "value"),
          (("stage", ("audited raw", "analyzed")),), ("value",)),
    Chart("1", "KPI tiles: spending totals", "d1_period_trends", ("period_type", "spending_nominal", "spending_real"),
          (("period_type", ("calendar year", "January-October")),), ("spending_nominal", "spending_real"), "total"),
    Chart("1", "KPI tiles: January–October change", "d1_period_trends",
          ("period_type", "year", "nominal_change_pct", "real_change_pct"),
          (("year", (2022,)),), ("nominal_change_pct", "real_change_pct")),
    Chart("1", "KPI tiles: Headline 1", "d3_active_elsewhere",
          ("snapshot_date", "flagged_account_share", "active_elsewhere_share_of_flagged", "active_overall_share"),
          (("snapshot_date", ("2021-10-31",)),), ("flagged_account_share",)),
    Chart("1", "Monthly trend", "d1_monthly_trend", ("month_start", "spending_nominal", "spending_real", "active_accounts"),
          (), ("spending_nominal", "spending_real", "active_accounts")),
    Chart("1", "Decomposition", "d1_spending_decomposition", ("factor", "dollar_contribution", "basis", "is_headline"),
          (("is_headline", (True,)), ("basis", ("nominal", "real"))), ("dollar_contribution",)),
    Chart("1", "Department contribution", "d1_department_contribution",
          ("year", "department", "spending", "change_pct", "shoppers"), (("year", (2021, 2022)),), ("spending",)),
    Chart("1", "Department contribution: year totals", "d1_department_contribution", ("year", "shoppers"),
          (("year", (2021, 2022)),), ("shoppers",), "total"),
    Chart("1", "Concentration curve", "d1_concentration_curve", ("variant", "account_decile", "cumulative_spending_share"),
          (("variant", ("original (real)",)),), ("cumulative_spending_share",)),
    # 2 Retention and purchase cycles
    Chart("2", "Retention heatmap", "d2_cohort_heatmap",
          ("group_name", "cohort_year", "month_offset", "retention_rate", "is_unobservable"),
          (("group_name", ("all panel categories",) + tuple(f"type: {t}" for t in TYPES)),), ("retention_rate",)),
    Chart("2", "Repeat-rate curves", "d2_repeat_rates",
          ("scope", "group_name", "horizon_days", "repeat_rate", "department", "category_type"),
          (("scope", ("category type", "category")),), ("repeat_rate",)),
    Chart("2", "Repeat-rate curves: type and department filters", "d2_repeat_rates", ("category_type", "department"),
          (("category_type", TYPES),), ("repeat_rate",)),
    Chart("2", "Kaplan–Meier curves", "d2_kaplan_meier",
          ("group_name", "day", "repeat_probability", "category_type", "department"),
          (("group_name", ("all panel categories", "CALENDAR", "PET_FOOD")),), ("repeat_probability",)),
    Chart("2", "Kaplan–Meier curves: type filter", "d2_kaplan_meier", ("category_type",),
          (("category_type", TYPES),), ("repeat_probability",)),
    Chart("2", "Kaplan–Meier median labels", "d2_time_to_second_purchase",
          ("group_name", "km_median_days", "category_type", "department"),
          (("group_name", ("all panel categories",)),), ("km_median_days",)),
    Chart("2", "Purchase-cycle distributions", "d2_purchase_cycles",
          ("scope", "category", "category_type", "department", "repeat_customers", "interval_p25", "interval_median",
           "interval_p75"), (("scope", ("category",)), ("category_type", TYPES)), ("interval_median",)),
    Chart("2", "Customer cohorts", "d2_customer_cohorts", ("cohort_year", "month_offset", "retention_rate",
                                                         "is_left_censored"),
          (("cohort_year", (2018, 2019, 2020, 2021)),), ("retention_rate",)),
    # 3 Churn and inactivity
    Chart("3", "Headline 1 band", "d3_active_elsewhere",
          ("snapshot_date", "flagged_account_share", "active_elsewhere_share_of_flagged", "active_overall_share",
           "accounts_with_inactive_category", "eligible_accounts", "accounts_inactive_category_active_elsewhere",
           "accounts_active_recently"), (("snapshot_date", OCTOBERS),), ("flagged_account_share", "eligible_accounts")),
    Chart("3", "Threshold views", "d3_inactivity_thresholds",
          ("level", "snapshot_date", "threshold_days", "precision", "recall", "prevalence"),
          (("level", ("account", "relationship")), ("snapshot_date", OCTOBERS), ("threshold_days", (30, 90, 270))),
          ("precision", "recall", "prevalence")),
    Chart("3", "Overdue rules at their own volume", "d3_overdue_rules",
          ("snapshot_date", "rule_order", "rule", "precision", "is_in_sample"),
          (("snapshot_date", OCTOBERS), ("rule_order", (1, 2, 3, 4, 6, 7))), ("precision",)),
    Chart("3", "Overdue rules at the 90-day volume", "d3_overdue_rules_matched",
          ("snapshot_date", "rule", "precision_at_90_day_volume"),
          (("snapshot_date", OCTOBERS), ("rule_order", (1, 4, 5, 6, 7))), ("precision_at_90_day_volume",)),
    Chart("3", "What returners rebuy", "d3_same_product_returns",
          ("snapshot_date", "identical_only", "mixed", "different_only", "returners_complete_ids"),
          (("snapshot_date", OCTOBERS),), ("identical_only", "different_only")),
    Chart("3", "Return curves by type", "d4_return_curves",
          ("series_kind", "series", "snapshot", "recency_bucket_start", "return_rate"),
          (("series_kind", ("category type",)), ("series", TYPES), ("snapshot", OCTOBERS)), ("return_rate",)),
    # 4 Seasonality and demand planning
    Chart("4", "Seasonal heatmap", "d4_category_month_of_year",
          ("category", "month", "monthly_index", "panel_adjusted_index", "category_type", "department"),
          (("month", tuple(range(1, 13))), ("category_type", TYPES)), ("monthly_index", "panel_adjusted_index")),
    Chart("4", "Seasonal heatmap: calendar months", "d4_category_month",
          ("category", "year", "month", "purchase_days", "shoppers", "category_type", "department"),
          (("year", (2018, 2019, 2020, 2021, 2022)),), ("purchase_days",)),
    Chart("4", "Cycle vs seasonality scatter", "d4_category_profile",
          ("category", "interval_median", "panel_adjusted_index", "category_type", "category_shoppers"),
          (("category_type", TYPES),), ("interval_median", "panel_adjusted_index")),
    Chart("4", "Signature curves: types (pooled)", "d4_return_curves", ("series_kind", "series", "snapshot", "return_rate"),
          (("series", TYPES), ("snapshot", ("pooled",))), ("return_rate",)),
    Chart("4", "Signature curves: calendars and ornaments", "d4_return_curves",
          ("series_kind", "series", "snapshot", "return_rate"),
          (("series", ("CALENDAR", "HANGING_ORNAMENT")), ("snapshot", ("pooled",))), ("return_rate",)),
    Chart("4", "Holiday cohorts", "d4_holiday_cohorts", ("category", "cohort", "next_holiday_rate", "jan_oct_rate"),
          (("cohort", ("2018", "2019", "2020", "pooled")),), ("next_holiday_rate",)),
    Chart("4", "Holiday cohorts: totals", "d4_holiday_cohorts", ("cohort", "eligible"),
          (("cohort", ("2018", "2019", "2020", "pooled")),), ("eligible",), "total"),
    Chart("4", "Forecast comparison lines", "d4_forecast_monthly", ("month_start", "method", "actual_total", "forecast_total"),
          (("method", METHOD_NAMES),), ("actual_total", "forecast_total")),
    Chart("4", "Forecast accuracy table", "d4_forecast_accuracy", ("scope", "period", "method", "wape", "mae", "bias"),
          (("period", ("2020", "2021", "January–October 2022")), ("method", METHOD_NAMES)), ("wape", "mae", "bias")),
    Chart("4", "Forecast method per type", "d4_forecast_type_choice",
          ("scope", "chosen_method", "evaluation_wape", "evaluation_wape_blend", "evaluation_best_method"),
          (("scope", ("all panel categories",)),), ("evaluation_wape", "evaluation_wape_blend")),
    Chart("4", "Forecasts by category", "d4_forecast_category", ("category", "month_start", "method", "actual", "forecast",
                                                                "category_type", "department"),
          (("method", METHOD_NAMES),), ("actual", "forecast")),
    # 5 Segmentation and value
    Chart("5", "RFM mix", "d5_rfm_segments", ("snapshot_date", "segment", "share_of_accounts"),
          (("snapshot_date", OCTOBERS),), ("share_of_accounts",)),
    Chart("5", "RFM migration", "d5_rfm_migration", ("base_snapshot", "base_segment", "next_segment", "row_share", "accounts"),
          (("next_segment", ("Lapsed (no purchase in the last 12 months)",)),), ("row_share",)),
    Chart("5", "Value persistence and declining accounts", "d5_customer_value",
          ("snapshot_date", "variant", "top_share_of_base_spending", "top_share_of_next_year_spending", "persistence",
           "top_declining_share"), (("variant", ("original (real)",)),),
          ("top_share_of_base_spending", "persistence", "top_declining_share")),
    Chart("5", "Account sharing in the top decile", "d5_top_decile_sharing",
          ("top_shared_share", "base_shared_share", "over_representation"), (), ("top_shared_share",)),
    Chart("5", "Survey groups", "d5_account_composition",
          ("dimension", "group_value", "median_spending", "median_purchase_days", "median_categories",
           "is_data_quality_group"), (("dimension", ("age group", "income bracket", "education")),),
          ("median_spending", "median_purchase_days", "median_categories")),
    # 6 Targeting and economics
    Chart("6", "Break-even band", "d6_break_even", ("depth", "discount", "break_even_lift", "is_unreachable"),
          (("discount", (0, 2, 5)),), ("break_even_lift",)),
    Chart("6", "Targeting precision", "d6_targeting_policy",
          ("set_order", "category_set", "approach", "volume_label", "precision", "ci_low", "ci_high", "baseline",
           "baseline_ci_low", "baseline_ci_high"),
          (("set_order", (1, 2, 3, 4)), ("volume_label", ("500 accounts", "top 10% of accounts"))),
          ("precision", "ci_low", "baseline", "baseline_ci_low")),
    Chart("6", "Model comparison", "d6_model_comparison", ("objective", "stage", "model", "auc", "auc_ci_low", "auc_ci_high"),
          (("stage", ("benchmark",)), ("objective", ("annual", "holiday"))), ("auc", "auc_ci_low")),
    Chart("6", "Lift by decile", "d6_lift_by_decile", ("objective", "model", "version", "decile", "observed_rate",
                                                      "mean_predicted"),
          (("version", ("refit, uncalibrated", "refit, 2020 map transferred")),), ("observed_rate", "mean_predicted")),
    Chart("6", "Category-type mix", "d6_category_mix", ("category_set", "approach", "volume_label", "category_type", "share"),
          (("volume_label", ("500 accounts",)),), ("share",)),
    Chart("6", "Sharing audit", "d6_sharing_audit", ("objective", "account_group", "model", "auc"),
          (("account_group", ("shared", "individual")),), ("auc",)),
    Chart("6", "Simulator: observed control rates", "d6_control_rates",
          ("depth", "control_rate", "ci_low", "ci_high", "purchases", "accounts"),
          (("depth", (0.05, 0.10, 0.20, 0.50, 1.00)),), ("control_rate", "ci_low", "purchases")),
    Chart("6", "Simulator: parameter defaults", "d6_simulator_parameters", ("kind", "name", "value"),
          (("name", ("contact cost per account", "contribution margin", "coupon redemption rate",
                     "purchase value: mean spending per category purchase-day")),), ("value",)),
    Chart("6", "Simulator: validation row", "d6_profit_sensitivity",
          ("discount", "depth", "assumed_effect", "net_contribution_per_1000_accounts"),
          (("discount", (2,)), ("depth", (0.10,)), ("assumed_effect", (0.02,))), ("net_contribution_per_1000_accounts",)),
    # Methodology and data quality
    Chart("M", "Lineage", "m_data_lineage", ("step", "stage", "measure", "value"),
          (("stage", ("audited raw", "excluded", "analyzed")),), ("value",)),
    Chart("M", "Missing categories", "m_missing_categories", ("year", "missing_category_rate"),
          (("year", (2018, 2019, 2020, 2021, 2022)),), ("missing_category_rate",)),
]
