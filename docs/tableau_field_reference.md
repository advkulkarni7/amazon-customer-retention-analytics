# Tableau field reference (generated)

> **Provisional: based on the Kaggle copy of doi:10.7910/DVN/YGLYDY. The comparison with the Harvard Dataverse original is pending (decision D-031).**
>
> Generated 2026-12-24 by `python run_pipeline.py` (stage `dashboard_exports`, run `add1028f3e5a`). Companion to [tableau_build_guide.md](tableau_build_guide.md). The same content is in `data/public_exports/_field_definitions.csv` and `_export_manifest.csv`. For the Tableau Public web editor, each export is also a sheet of its dashboard's upload file in `data/public_exports/tableau/` (build guide, Section 5).

Aggregation rules: **SUM** additive (safe to sum across the export's rows within one filter context); **NEVER SUM** distinct accounts or overlapping counts (use the `row_type = total` row, or show one row at a time); **DO NOT AGGREGATE** rates, ratios, indices, medians and interval bounds (show per row; set the default aggregation to Attribute or Minimum on a single row); **DIMENSION** keys and labels.

## Fields that must never be summed in Tableau

`accounts`, `accounts_active_recently`, `accounts_inactive_category_active_elsewhere`, `accounts_with_inactive_category`, `active_accounts`, `active_members`, `active_participants`, `actual_shoppers`, `added_accounts`, `adopters`, `adopters_observable`, `at_risk`, `candidate_accounts`, `candidates`, `categories`, `category_months`, `category_shoppers`, `censored`, `cohort_size`, `different_only`, `eligible`, `eligible_accounts`, `eligible_relationships`, `exact_any`, `exact_first_return`, `flagged`, `flagged_nonreturned`, `flagged_returned`, `identical_only`, `identifiers_unavailable`, `inactive_holiday_returns`, `inactive_relationships`, `inactive_returned`, `matched_volume`, `mixed`, `months`, `nonreturners`, `observable_members`, `participants`, `positives`, `purchases`, `relationships`, `repeat_customers`, `repeat_events`, `repeaters`, `returned_jan_feb`, `returned_jan_oct`, `returned_next_holiday`, `returned_next_holiday_skipping_jan_oct`, `returners`, `returners_complete_ids`, `selected`, `shoppers`, `supported_categories`, `top_accounts`, `top_declining`, `top_shared`

Set their default aggregation to **Attribute** (or Minimum) if the editor offers a default aggregation; in any case use `ATTR()` (or `MIN()` on a single row) in each view, never `SUM()`, and read totals from the `row_type = total` rows.

## 1 Executive Overview

### `d1_monthly_trend.csv`: Monthly activity and spending

Upload file: `dashboard_1_executive_overview.xlsx`.

grain: month (total row: whole window); 59 rows; labels: no category labels (account level); group size: `active_accounts` (accounts); 1 total rows.


| Field | Aggregation | Meaning |
| --- | --- | --- |
| `month_start` | DIMENSION | First day of the month |
| `active_accounts` | NEVER SUM | Distinct accounts with a purchase in the period |
| `purchase_days` | SUM | Customer(-category) purchase-days: an account buying on a day counts once |
| `records` | SUM | Valid purchase records |
| `units` | SUM | Units bought |
| `spending_nominal` | SUM | Spending, nominal dollars |
| `spending_real` | SUM | Spending in October 2022 dollars |
| `spending_per_active_account` | DO NOT AGGREGATE | Spending ÷ active accounts |
| `spend_per_purchase_day` | DO NOT AGGREGATE | Spending ÷ purchase-days |
| `purchase_days_per_account` | DO NOT AGGREGATE | Purchase-days ÷ active accounts |
| `category_diversity` | DO NOT AGGREGATE | Distinct named categories per active account |
| `gift_card_spending` | SUM | Gift-card spending, nominal |
| `uncategorized_spending` | SUM | Spending on records without a category, nominal |

### `d1_period_trends.csv`: Calendar years and comparable January–October periods

Upload file: `dashboard_1_executive_overview.xlsx`.

grain: period type × year (total row per period type); 12 rows; labels: no category labels (account level); group size: `active_accounts` (accounts); 2 total rows.


| Field | Aggregation | Meaning |
| --- | --- | --- |
| `period_type` | DIMENSION | calendar year or january-october (comparable periods) |
| `year` | DIMENSION | Calendar year |
| `period_start` | DIMENSION | First day of the period |
| `period_end` | DIMENSION | Last day of the period |
| `is_complete_period` | DIMENSION | True when the period is fully inside the window |
| `active_accounts` | NEVER SUM | Distinct accounts with a purchase in the period |
| `purchase_days` | SUM | Customer(-category) purchase-days: an account buying on a day counts once |
| `spending_nominal` | SUM | Spending, nominal dollars |
| `spending_real` | SUM | Spending in October 2022 dollars |
| `spending_per_active_account` | DO NOT AGGREGATE | Spending ÷ active accounts |
| `spend_per_purchase_day` | DO NOT AGGREGATE | Spending ÷ purchase-days |
| `purchase_days_per_account` | DO NOT AGGREGATE | Purchase-days ÷ active accounts |
| `category_diversity` | DO NOT AGGREGATE | Distinct named categories per active account |
| `nominal_change_pct` | DO NOT AGGREGATE | Change from the previous comparable period, nominal (%) |
| `real_change_pct` | DO NOT AGGREGATE | Change from the previous comparable period, real (%) |

### `d1_spending_decomposition.csv`: January–October spending change in four factors

Upload file: `dashboard_1_executive_overview.xlsx`.

grain: comparison × basis × variant × factor; 80 rows; labels: no category labels (account level).


| Field | Aggregation | Meaning |
| --- | --- | --- |
| `comparison` | DIMENSION | Years compared |
| `base_year` | DIMENSION | Earlier year |
| `compare_year` | DIMENSION | Later year |
| `basis` | DIMENSION | nominal or real (October 2022 dollars) |
| `variant` | DIMENSION | Calculation variant |
| `factor_order` | DIMENSION | Display order of the factor |
| `factor` | DIMENSION | Decomposition factor |
| `is_headline` | DIMENSION | True for the headline rows |
| `value_base` | DO NOT AGGREGATE | Factor value in the earlier year |
| `value_compare` | DO NOT AGGREGATE | Factor value in the later year |
| `change_pct` | DO NOT AGGREGATE | Change (%) |
| `log_points` | DO NOT AGGREGATE | Change in log points |
| `dollar_contribution` | SUM | LMDI dollar contribution of the factor (sums to the total change) |

### `d1_department_contribution.csv`: January–October spending by department

Upload file: `dashboard_1_executive_overview.xlsx`.

grain: year × department (total row per year); 125 rows; labels: merged gift-card labels; group size: `shoppers` (accounts); 5 total rows.


| Field | Aggregation | Meaning |
| --- | --- | --- |
| `year` | DIMENSION | Calendar year |
| `department` | DIMENSION | Department of the category (approved mapping, D-038) |
| `spending` | SUM | Spending, nominal dollars |
| `shoppers` | NEVER SUM | Distinct accounts buying in the category (or group) in the period |
| `spending_share` | DO NOT AGGREGATE | Share of the year's spending |
| `change_vs_previous_year` | SUM | Change in spending from the previous year, nominal dollars |
| `change_pct` | DO NOT AGGREGATE | Change (%) |

### `d1_concentration_curve.csv`: Cumulative share of spending by account decile

Upload file: `dashboard_1_executive_overview.xlsx`.

grain: 12-month window × variant × account decile; 80 rows; labels: no category labels (account level).
 Each decile is 10% of the window's active accounts (over 400 accounts).


| Field | Aggregation | Meaning |
| --- | --- | --- |
| `window_end` | DIMENSION | Last day of the 12-month window |
| `variant` | DIMENSION | Calculation variant |
| `account_decile` | DIMENSION | Account decile by spending (1 = top 10%) |
| `cumulative_spending_share` | DO NOT AGGREGATE | Cumulative share of spending |

## 2 Customer Retention and Purchase Cycles

### `d2_cohort_heatmap.csv`: Category-adoption cohort retention by month since adoption

Upload file: `dashboard_2_customer_retention_and_purchase_cycles.xlsx`.

grain: category group × adoption year × month since adoption; 900 rows; labels: merged gift-card labels; group size: `observable_members` (relationships).
 Blank is not zero: months past the end of the window are unobservable (is_unobservable).


| Field | Aggregation | Meaning |
| --- | --- | --- |
| `group_name` | DIMENSION | Category group (all panel categories, a category type, a department or a category) |
| `cohort_year` | DIMENSION | Adoption or first-observed year |
| `month_offset` | DIMENSION | Months since adoption (0 = adoption month) |
| `cohort_size` | NEVER SUM | Members of the cohort at adoption |
| `observable_members` | NEVER SUM | Cohort members observable in the month |
| `active_members` | NEVER SUM | Cohort members active in the month |
| `retention_rate` | DO NOT AGGREGATE | Active ÷ observable members |
| `cumulative_repeat_rate` | DO NOT AGGREGATE | Share that repeated by the month |
| `is_unobservable` | DIMENSION | True when no member can be observed yet: blank, not zero |

### `d2_repeat_rates.csv`: k-day repeat rates for category-adoption cohorts

Upload file: `dashboard_2_customer_retention_and_purchase_cycles.xlsx`.

grain: scope × group × cohort × horizon; 1,560 rows; labels: merged gift-card labels; group size: `adopters_observable` (relationships).
 For a single category each relationship is one account; for groups of categories, relationships.


| Field | Aggregation | Meaning |
| --- | --- | --- |
| `scope` | DIMENSION | Level of the row (category, category type, department, account, all) |
| `group_name` | DIMENSION | Category group (all panel categories, a category type, a department or a category) |
| `department` | DIMENSION | Department of the category (approved mapping, D-038) |
| `category_type` | DIMENSION | Frozen category type (holiday-seasonal, replenishable, infrequent, other) |
| `cohort` | DIMENSION | Cohort (year or pooled) |
| `horizon_days` | DIMENSION | Days after the first purchase |
| `adopters` | NEVER SUM | Category adoptions |
| `adopters_observable` | NEVER SUM | Adoptions with full follow-up for the horizon |
| `repeaters` | NEVER SUM | Adoptions followed by a repeat within the horizon |
| `repeat_rate` | DO NOT AGGREGATE | Repeaters ÷ observable adopters |

### `d2_kaplan_meier.csv`: Kaplan–Meier probability of a second purchase in the category

Upload file: `dashboard_2_customer_retention_and_purchase_cycles.xlsx`.

grain: group × day since first purchase; 5,721 rows; labels: merged gift-card labels; group size: `at_risk` (relationships); 8 rows withheld, 0 complementary.
 Points with fewer than 30 relationships at risk are withheld.


| Field | Aggregation | Meaning |
| --- | --- | --- |
| `group_name` | DIMENSION | Category group (all panel categories, a category type, a department or a category) |
| `department` | DIMENSION | Department of the category (approved mapping, D-038) |
| `category_type` | DIMENSION | Frozen category type (holiday-seasonal, replenishable, infrequent, other) |
| `day` | DIMENSION | Days since the first purchase in the category |
| `at_risk` | NEVER SUM | Adoptions still at risk on the day |
| `repeat_events` | NEVER SUM | Repeat purchases observed |
| `survival` | DO NOT AGGREGATE | Kaplan–Meier probability of no repeat yet |
| `repeat_probability` | DO NOT AGGREGATE | 1 − survival |

### `d2_time_to_second_purchase.csv`: Median days to a second purchase (Kaplan–Meier)

Upload file: `dashboard_2_customer_retention_and_purchase_cycles.xlsx`.

grain: group; 16 rows; labels: merged gift-card labels; group size: `adopters` (relationships).


| Field | Aggregation | Meaning |
| --- | --- | --- |
| `group_name` | DIMENSION | Category group (all panel categories, a category type, a department or a category) |
| `department` | DIMENSION | Department of the category (approved mapping, D-038) |
| `category_type` | DIMENSION | Frozen category type (holiday-seasonal, replenishable, infrequent, other) |
| `adopters` | NEVER SUM | Category adoptions |
| `repeat_events` | NEVER SUM | Repeat purchases observed |
| `censored` | NEVER SUM | Adoptions censored before a repeat |
| `km_median_days` | DO NOT AGGREGATE | Kaplan–Meier median days to a second purchase |

### `d2_purchase_cycles.csv`: Purchase-cycle distributions (gaps between purchase-days)

Upload file: `dashboard_2_customer_retention_and_purchase_cycles.xlsx`.

grain: scope × category (total row: accounts with a repeat in any category); 1,622 rows; labels: merged gift-card labels; group size: `repeat_customers` (accounts); 757 rows withheld, 0 complementary; 1 total rows.
 For category types, the count is customer-category pairs (relationships).


| Field | Aggregation | Meaning |
| --- | --- | --- |
| `scope` | DIMENSION | Level of the row (category, category type, department, account, all) |
| `category` | DIMENSION | Named category (merged gift-card labels unless stated) |
| `department` | DIMENSION | Department of the category (approved mapping, D-038) |
| `category_type` | DIMENSION | Frozen category type (holiday-seasonal, replenishable, infrequent, other) |
| `repeat_customers` | NEVER SUM | Distinct accounts with two or more purchase-days (pairs for category types) |
| `gaps` | SUM | Gaps between purchase-days |
| `interval_p25` | DO NOT AGGREGATE | 25th percentile gap (days) |
| `interval_median` | DO NOT AGGREGATE | Median gap over all gaps (days) |
| `interval_p75` | DO NOT AGGREGATE | 75th percentile gap (days) |
| `interval_mean` | DO NOT AGGREGATE | Mean gap (days) |
| `customer_weighted_median` | DO NOT AGGREGATE | Median of shoppers' median gaps (days) |
| `customer_weighted_mean` | DO NOT AGGREGATE | Mean of shoppers' mean gaps (days) |

### `d2_customer_cohorts.csv`: Annual first-observed customer cohorts (supplementary)

Upload file: `dashboard_2_customer_retention_and_purchase_cycles.xlsx`.

grain: first-observed year × month offset (total row: all participants); 286 rows; labels: no category labels (account level); group size: `cohort_size` (accounts); 57 rows withheld, 57 complementary; 1 total rows.
 The 2018 cohort is left-censored: its members may have bought before 2018.


| Field | Aggregation | Meaning |
| --- | --- | --- |
| `cohort_year` | DIMENSION | Adoption or first-observed year |
| `is_left_censored` | DIMENSION | True for the 2018 cohort: earlier purchases are not observed |
| `month_offset` | DIMENSION | Months since adoption (0 = adoption month) |
| `cohort_size` | NEVER SUM | Members of the cohort at adoption |
| `observable_members` | NEVER SUM | Cohort members observable in the month |
| `active_members` | NEVER SUM | Cohort members active in the month |
| `retention_rate` | DO NOT AGGREGATE | Active ÷ observable members |

## 3 Churn and Inactivity Diagnostics

### `d3_inactivity_thresholds.csv`: Inactivity rules from 30 to 270 days

Upload file: `dashboard_3_churn_and_inactivity_diagnostics.xlsx`.

grain: level × snapshot × threshold; 72 rows; labels: merged gift-card labels; group size: `flagged` (accounts or relationships (level)).
 Account-level rows count any purchase, so they do not depend on category labels.


| Field | Aggregation | Meaning |
| --- | --- | --- |
| `level` | DIMENSION | account or relationship (account × category) |
| `snapshot_date` | DIMENSION | Snapshot date (end of the history window) |
| `threshold_days` | DIMENSION | Inactivity threshold (days) |
| `eligible` | NEVER SUM | Eligible accounts or relationships (see level) |
| `nonreturners` | NEVER SUM | Eligible accounts or relationships that did not return |
| `flagged` | NEVER SUM | Accounts or relationships flagged by the rule |
| `flagged_returned` | NEVER SUM | Flagged that returned |
| `flagged_nonreturned` | NEVER SUM | Flagged that did not return |
| `precision` | DO NOT AGGREGATE | Share of flagged that did not return |
| `recall` | DO NOT AGGREGATE | Share of non-returners flagged |
| `prevalence` | DO NOT AGGREGATE | Non-returners ÷ eligible |
| `lift` | DO NOT AGGREGATE | Precision ÷ prevalence |

### `d3_active_elsewhere.csv`: Headline 1: inactive in a category, active elsewhere (account level)

Upload file: `dashboard_1_executive_overview.xlsx`, `dashboard_3_churn_and_inactivity_diagnostics.xlsx`.

grain: snapshot; 7 rows; labels: merged gift-card labels; group size: `eligible_accounts` (accounts).
 Headline 1 is at account level (D-009, owner's Phase 12 note). Relationship counts are context only.


| Field | Aggregation | Meaning |
| --- | --- | --- |
| `snapshot_date` | DIMENSION | Snapshot date (end of the history window) |
| `eligible_accounts` | NEVER SUM | Distinct accounts with at least one eligible category relationship |
| `accounts_with_inactive_category` | NEVER SUM | Distinct accounts with an inactive (90+ days) category: flagged |
| `flagged_account_share` | DO NOT AGGREGATE | Flagged accounts ÷ eligible accounts |
| `accounts_inactive_category_active_elsewhere` | NEVER SUM | Flagged accounts with any purchase in the last 90 days |
| `active_elsewhere_share_of_flagged` | DO NOT AGGREGATE | Flagged accounts active elsewhere ÷ flagged accounts |
| `accounts_active_recently` | NEVER SUM | Eligible accounts with any purchase in the last 90 days |
| `active_overall_share` | DO NOT AGGREGATE | Eligible accounts with any purchase in the last 90 days ÷ eligible accounts |
| `eligible_relationships` | NEVER SUM | Eligible relationships |
| `inactive_relationships` | NEVER SUM | Inactive relationships |
| `return_rate_active_elsewhere` | DO NOT AGGREGATE | 12-month return rate of inactive relationships active elsewhere |
| `return_rate_not_active_elsewhere` | DO NOT AGGREGATE | 12-month return rate of inactive relationships not active elsewhere |
| `inactive_returned` | NEVER SUM | Inactive relationships that returned within 12 months |
| `inactive_holiday_returns` | NEVER SUM | Inactive relationships returning in November–December |

### `d3_overdue_rules.csv`: Overdue rules 1–7 at their own volume and at the 90-day rule's volume

Upload file: `dashboard_3_churn_and_inactivity_diagnostics.xlsx`.

grain: snapshot × rule; 66 rows; labels: merged gift-card labels; group size: `flagged` (relationships).
 Each rule at its own volume. Rule 2 has one row per fixed threshold; Rule 6 has a 4+ purchase-day sensitivity row.


| Field | Aggregation | Meaning |
| --- | --- | --- |
| `snapshot_date` | DIMENSION | Snapshot date (end of the history window) |
| `rule_order` | DIMENSION | Overdue rule number (1 = fixed 90 days) |
| `rule_sort` | DIMENSION | Display order within the rule (thresholds, sensitivity rows) |
| `rule` | DIMENSION | Overdue rule |
| `is_in_sample` | DIMENSION | True when the rule's thresholds were chosen on this snapshot (in-sample) |
| `eligible` | NEVER SUM | Eligible accounts or relationships (see level) |
| `nonreturners` | NEVER SUM | Eligible accounts or relationships that did not return |
| `flagged` | NEVER SUM | Accounts or relationships flagged by the rule |
| `flagged_nonreturned` | NEVER SUM | Flagged that did not return |
| `precision` | DO NOT AGGREGATE | Share of flagged that did not return |
| `recall` | DO NOT AGGREGATE | Share of non-returners flagged |
| `prevalence` | DO NOT AGGREGATE | Non-returners ÷ eligible |

### `d3_overdue_rules_matched.csv`: Ranking rules at the 90-day rule's volume (expected precision across ties)

Upload file: `dashboard_3_churn_and_inactivity_diagnostics.xlsx`.

grain: snapshot × ranking rule; 30 rows; labels: merged gift-card labels; group size: `matched_volume` (relationships).
 Every ranking rule flags the same number of relationships as the fixed 90-day rule, so precisions compare like for like. Rule 5 here is the official category-interval figure (D-045).


| Field | Aggregation | Meaning |
| --- | --- | --- |
| `snapshot_date` | DIMENSION | Snapshot date (end of the history window) |
| `rule_order` | DIMENSION | Overdue rule number (1 = fixed 90 days) |
| `rule` | DIMENSION | Overdue rule |
| `is_in_sample` | DIMENSION | True when the rule's thresholds were chosen on this snapshot (in-sample) |
| `matched_volume` | NEVER SUM | Relationships flagged by the 90-day rule (the matched volume) |
| `precision_at_90_day_volume` | DO NOT AGGREGATE | Expected precision at the 90-day rule's volume (ties shared) |

### `d3_same_product_returns.csv`: What returning shoppers rebuy

Upload file: `dashboard_3_churn_and_inactivity_diagnostics.xlsx`.

grain: snapshot; 6 rows; labels: merged gift-card labels; group size: `returners_complete_ids` (relationships).


| Field | Aggregation | Meaning |
| --- | --- | --- |
| `snapshot_date` | DIMENSION | Snapshot date (end of the history window) |
| `returners` | NEVER SUM | Returning relationships |
| `returners_complete_ids` | NEVER SUM | Returners with complete product IDs |
| `exact_first_return` | NEVER SUM | Returners rebuying a history product on the first return day |
| `exact_any` | NEVER SUM | Returners rebuying a history product at any time in follow-up |
| `identical_only` | NEVER SUM | Returners buying only history products |
| `mixed` | NEVER SUM | Returners buying both |
| `different_only` | NEVER SUM | Returners buying only new products |
| `identifiers_unavailable` | NEVER SUM | Returners without complete product IDs |
| `exact_any_share` | DO NOT AGGREGATE | Exact-product repeat ÷ returners with complete IDs |

## 4 Seasonality and Demand Planning

### `d4_category_month.csv`: Panel categories by calendar month

Upload file: `dashboard_4_seasonality_and_demand_planning.xlsx`.

grain: category × month (total row per month: all panel categories); 17,574 rows; labels: merged gift-card labels; group size: `shoppers` (accounts); 8037 rows withheld, 0 complementary; 58 total rows.
 Cells with fewer than 30 shoppers are withheld; use d4_category_month_of_year for the heatmap.


| Field | Aggregation | Meaning |
| --- | --- | --- |
| `category` | DIMENSION | Named category (merged gift-card labels unless stated) |
| `department` | DIMENSION | Department of the category (approved mapping, D-038) |
| `category_type` | DIMENSION | Frozen category type (holiday-seasonal, replenishable, infrequent, other) |
| `month_start` | DIMENSION | First day of the month |
| `year` | DIMENSION | Calendar year |
| `month` | DIMENSION | Month number (1–12) |
| `purchase_days` | SUM | Customer(-category) purchase-days: an account buying on a day counts once |
| `shoppers` | NEVER SUM | Distinct accounts buying in the category (or group) in the period |

### `d4_category_month_of_year.csv`: Seasonal heatmap: panel categories by month of year

Upload file: `dashboard_4_seasonality_and_demand_planning.xlsx`.

grain: category × month of year, pooled over 2018, 2019, 2020, 2021 (total row per month); 3,636 rows; labels: merged gift-card labels; group size: `shoppers` (accounts); 13 rows withheld, 2 complementary; 12 total rows.
 Monthly index = the month's purchase-days per calendar day ÷ the category's average per day (1 = average).


| Field | Aggregation | Meaning |
| --- | --- | --- |
| `category` | DIMENSION | Named category (merged gift-card labels unless stated) |
| `department` | DIMENSION | Department of the category (approved mapping, D-038) |
| `category_type` | DIMENSION | Frozen category type (holiday-seasonal, replenishable, infrequent, other) |
| `panel_adjusted_index` | DO NOT AGGREGATE | Raw index ÷ panel index |
| `month` | DIMENSION | Month number (1–12) |
| `purchase_days` | SUM | Customer(-category) purchase-days: an account buying on a day counts once |
| `shoppers` | NEVER SUM | Distinct accounts buying in the category (or group) in the period |
| `purchase_days_per_day` | DO NOT AGGREGATE | Purchase-days per calendar day |
| `monthly_index` | DO NOT AGGREGATE | Monthly index (1 = average) |

### `d4_category_profile.csv`: Holiday indices and purchase cycles by panel category

Upload file: `dashboard_4_seasonality_and_demand_planning.xlsx`.

grain: panel category; 302 rows; labels: merged gift-card labels; group size: `category_shoppers` (accounts).
 Cycle versus seasonality scatter: interval_median (x) against panel_adjusted_index (y). The median gap is withheld (blank) where fewer than 30 shoppers repeated.


| Field | Aggregation | Meaning |
| --- | --- | --- |
| `category` | DIMENSION | Named category (merged gift-card labels unless stated) |
| `department` | DIMENSION | Department of the category (approved mapping, D-038) |
| `category_type` | DIMENSION | Frozen category type (holiday-seasonal, replenishable, infrequent, other) |
| `category_shoppers` | NEVER SUM | Distinct accounts that ever bought in the category |
| `holiday_purchase_days` | SUM | November–December purchase-days, index years pooled |
| `other_purchase_days` | SUM | January–October purchase-days, index years pooled |
| `holiday_concentration` | DO NOT AGGREGATE | Share of purchase-days in November–December |
| `raw_index` | DO NOT AGGREGATE | Raw holiday index |
| `panel_adjusted_index` | DO NOT AGGREGATE | Raw index ÷ panel index |
| `year_normalized_index` | DO NOT AGGREGATE | Mean of yearly raw indices |
| `repeat_customers` | NEVER SUM | Distinct accounts with two or more purchase-days (pairs for category types) |
| `interval_median` | DO NOT AGGREGATE | Median gap over all gaps (days) |
| `customer_weighted_median` | DO NOT AGGREGATE | Median of shoppers' median gaps (days) |

### `d4_holiday_cohorts.csv`: First holiday buyers and their returns

Upload file: `dashboard_4_seasonality_and_demand_planning.xlsx`.

grain: panel category × cohort (total row per cohort: accounts in any panel category); 1,212 rows; labels: merged gift-card labels; group size: `eligible` (accounts); 75 rows withheld, 0 complementary; 4 total rows.
 Each row counts accounts in one category; the total row counts accounts across all panel categories.


| Field | Aggregation | Meaning |
| --- | --- | --- |
| `category` | DIMENSION | Named category (merged gift-card labels unless stated) |
| `department` | DIMENSION | Department of the category (approved mapping, D-038) |
| `category_type` | DIMENSION | Frozen category type (holiday-seasonal, replenishable, infrequent, other) |
| `cohort` | DIMENSION | Cohort (year or pooled) |
| `eligible` | NEVER SUM | Eligible accounts or relationships (see level) |
| `returned_jan_feb` | NEVER SUM | Cohort accounts returning in January–February |
| `returned_jan_oct` | NEVER SUM | Cohort accounts returning in January–October |
| `returned_next_holiday` | NEVER SUM | Cohort accounts returning in the next November–December |
| `returned_next_holiday_skipping_jan_oct` | NEVER SUM | Next-holiday returners with no January–October purchase |
| `next_holiday_rate` | DO NOT AGGREGATE | Next-holiday returners ÷ eligible |
| `jan_oct_rate` | DO NOT AGGREGATE | January–October returners ÷ eligible |

### `d4_return_curves.csv`: Signature chart: return probability by days since the last purchase

Upload file: `dashboard_3_churn_and_inactivity_diagnostics.xlsx`, `dashboard_4_seasonality_and_demand_planning.xlsx`.

grain: series (category type or single category) × snapshot × 30-day recency band; 234 rows; labels: merged gift-card labels; group size: `relationships` (relationships); 9 rows withheld, 0 complementary.
 Calendars and hanging ornaments sit beside the type curves (D-050); their bands are pooled to reach 30 accounts. Also used by Dashboard 3 (category type filter).


| Field | Aggregation | Meaning |
| --- | --- | --- |
| `series_kind` | DIMENSION | category type or single category |
| `series` | DIMENSION | Curve name |
| `snapshot` | DIMENSION | Snapshot label |
| `recency_bucket_start` | DIMENSION | Start of the 30-day band of days since the last purchase |
| `relationships` | NEVER SUM | Account × category relationships |
| `return_rate` | DO NOT AGGREGATE | Share returning within 12 months |
| `holiday_return_rate` | DO NOT AGGREGATE | Share returning in November–December |

### `d4_forecast_monthly.csv`: Forecast comparison: panel totals by month and method

Upload file: `dashboard_4_seasonality_and_demand_planning.xlsx`.

grain: month × method (315 panel categories); 136 rows; labels: merged gift-card labels.
 Panel forecasts describe this sample, not Amazon-wide demand.


| Field | Aggregation | Meaning |
| --- | --- | --- |
| `month_start` | DIMENSION | First day of the month |
| `method_order` | DIMENSION | Forecast method number |
| `method` | DIMENSION | Forecast method |
| `actual_total` | SUM | Actual purchase-days, all categories in scope |
| `forecast_total` | SUM | Forecast purchase-days, all categories in scope |
| `wape` | DO NOT AGGREGATE | Σ|forecast − actual| ÷ Σ actual |
| `bias` | DO NOT AGGREGATE | Σ(forecast − actual) ÷ Σ actual |
| `bias_labelling_adjusted` | DO NOT AGGREGATE | Bias after the labelling adjustment |
| `missing_category_rate` | DO NOT AGGREGATE | Records without a category ÷ records |

### `d4_forecast_accuracy.csv`: Forecast accuracy by period, holiday months and category type

Upload file: `dashboard_4_seasonality_and_demand_planning.xlsx`.

grain: scope × period × method; 140 rows; labels: merged gift-card labels.


| Field | Aggregation | Meaning |
| --- | --- | --- |
| `scope_order` | DIMENSION | Display order of the scope |
| `scope` | DIMENSION | Level of the row (category, category type, department, account, all) |
| `period_order` | DIMENSION | Display order of the period |
| `period` | DIMENSION | Evaluation period |
| `period_type` | DIMENSION | calendar year or january-october (comparable periods) |
| `method_order` | DIMENSION | Forecast method number |
| `method` | DIMENSION | Forecast method |
| `categories` | NEVER SUM | Number of categories |
| `months` | NEVER SUM | Months in the period |
| `category_months` | NEVER SUM | Category-months in the period |
| `actual_total` | SUM | Actual purchase-days, all categories in scope |
| `forecast_total` | SUM | Forecast purchase-days, all categories in scope |
| `wape` | DO NOT AGGREGATE | Σ|forecast − actual| ÷ Σ actual |
| `mae` | DO NOT AGGREGATE | Mean absolute error per category-month |
| `bias` | DO NOT AGGREGATE | Σ(forecast − actual) ÷ Σ actual |
| `wape_labelling_adjusted` | DO NOT AGGREGATE | WAPE after the labelling adjustment |
| `bias_labelling_adjusted` | DO NOT AGGREGATE | Bias after the labelling adjustment |

### `d4_forecast_type_choice.csv`: A forecast method per category type, chosen on 2021 (D-054)

Upload file: `dashboard_4_seasonality_and_demand_planning.xlsx`.

grain: scope; 5 rows; labels: merged gift-card labels.
 evaluation_best_* is picked on the evaluation period itself: description only.


| Field | Aggregation | Meaning |
| --- | --- | --- |
| `scope_order` | DIMENSION | Display order of the scope |
| `scope` | DIMENSION | Level of the row (category, category type, department, account, all) |
| `chosen_on` | DIMENSION | Period the method was chosen on |
| `chosen_method` | DIMENSION | Method chosen on the earlier period |
| `choice_wape` | DO NOT AGGREGATE | WAPE in the choice period |
| `evaluated_on` | DIMENSION | Period the choice is judged on |
| `evaluation_wape` | DO NOT AGGREGATE | WAPE of the chosen method(s) in the evaluation period |
| `evaluation_bias` | DO NOT AGGREGATE | Bias of the chosen method(s) in the evaluation period |
| `evaluation_wape_blend` | DO NOT AGGREGATE | WAPE of the blend in the evaluation period |
| `evaluation_bias_blend` | DO NOT AGGREGATE | Bias of the blend in the evaluation period |
| `evaluation_best_method` | DIMENSION | Best method within the evaluation period itself: description only |
| `evaluation_best_wape` | DO NOT AGGREGATE | Best WAPE within the evaluation period (description only) |

### `d4_forecast_category.csv`: Forecasts for categories with 30+ shoppers in every month

Upload file: `dashboard_4_seasonality_and_demand_planning.xlsx`.

grain: category × month × method; 8,160 rows; labels: merged gift-card labels; group size: `actual_shoppers` (accounts).
 Only categories with 30+ shoppers in every month from 2019 on: a forecast from earlier months would otherwise reveal a withheld month. All 315 categories are in the panel totals.


| Field | Aggregation | Meaning |
| --- | --- | --- |
| `category` | DIMENSION | Named category (merged gift-card labels unless stated) |
| `department` | DIMENSION | Department of the category (approved mapping, D-038) |
| `category_type` | DIMENSION | Frozen category type (holiday-seasonal, replenishable, infrequent, other) |
| `month_start` | DIMENSION | First day of the month |
| `method_order` | DIMENSION | Forecast method number |
| `method` | DIMENSION | Forecast method |
| `actual` | SUM | Actual purchase-days in the month |
| `actual_shoppers` | NEVER SUM | Distinct accounts buying in the category in the month |
| `forecast` | SUM | One-step-ahead forecast of purchase-days |
| `error` | SUM | Forecast minus actual (positive = over-forecast) |
| `abs_error` | SUM | Absolute error |

## 5 Customer Segmentation and Value

### `d5_rfm_segments.csv`: RFM segments (fixed real-dollar cut-offs, A5)

Upload file: `dashboard_5_customer_segmentation_and_value.xlsx`.

grain: snapshot × segment (total row per snapshot); 28 rows; labels: no category labels (account level); group size: `accounts` (accounts); 4 total rows.
 Segment names describe recency; none implies churn (D-050).


| Field | Aggregation | Meaning |
| --- | --- | --- |
| `snapshot_date` | DIMENSION | Snapshot date (end of the history window) |
| `segment_order` | DIMENSION | Segment priority order |
| `segment` | DIMENSION | RFM segment |
| `accounts` | NEVER SUM | Distinct accounts |
| `share_of_accounts` | DO NOT AGGREGATE | Segment accounts ÷ all accounts |
| `median_recency_days` | DO NOT AGGREGATE | Median days since the last purchase |
| `median_purchase_days` | DO NOT AGGREGATE | Median purchase-days |
| `median_real_spending` | DO NOT AGGREGATE | Median real spending |
| `share_of_real_spending` | DO NOT AGGREGATE | Share of real spending |
| `shared_share` | DO NOT AGGREGATE | Share of accounts that are shared |

### `d5_rfm_migration.csv`: RFM migration with a lapsed state

Upload file: `dashboard_5_customer_segmentation_and_value.xlsx`.

grain: base snapshot × base segment × next segment (total row per base segment); 136 rows; labels: no category labels (account level); group size: `accounts` (accounts); 32 rows withheld, 6 complementary; 18 total rows.
 Each base-segment row partitions that segment's accounts, so its total is a sum over disjoint cells.


| Field | Aggregation | Meaning |
| --- | --- | --- |
| `base_snapshot` | DIMENSION | Snapshot the accounts are scored at |
| `next_snapshot` | DIMENSION | Following snapshot |
| `base_segment_order` | DIMENSION | Order of the base segment |
| `base_segment` | DIMENSION | Segment at the base snapshot |
| `next_segment_order` | DIMENSION | Order of the next segment |
| `next_segment` | DIMENSION | Segment at the next snapshot (Lapsed = no purchase in its 12 months) |
| `accounts` | NEVER SUM | Distinct accounts |
| `row_share` | DO NOT AGGREGATE | Share of the base segment |

### `d5_customer_value.csv`: Top-decile value persistence and declining high-value accounts

Upload file: `dashboard_5_customer_segmentation_and_value.xlsx`.

grain: snapshot × value variant; 15 rows; labels: no category labels (account level); group size: `top_accounts` (accounts).
 Main figures: the 'original (real)' variant (D-050).


| Field | Aggregation | Meaning |
| --- | --- | --- |
| `snapshot_date` | DIMENSION | Snapshot date (end of the history window) |
| `variant_order` | DIMENSION | Display order of the variant |
| `variant` | DIMENSION | Calculation variant |
| `accounts` | NEVER SUM | Distinct accounts |
| `base_spending` | SUM | Base-year spending |
| `next_year_spending` | SUM | Next-year spending of the same accounts |
| `top_accounts` | NEVER SUM | Accounts in the top spending decile |
| `top_share_of_base_spending` | DO NOT AGGREGATE | Top decile's share of base spending |
| `top_share_of_next_year_spending` | DO NOT AGGREGATE | Top decile's share of next-year spending |
| `persistence` | DO NOT AGGREGATE | Share of the top decile still in the next top decile |
| `top_shared` | NEVER SUM | Top-decile accounts that are shared |
| `top_shared_share` | DO NOT AGGREGATE | Shared ÷ top accounts |
| `shared_share_of_top_next_year_spending` | DO NOT AGGREGATE | Shared accounts' share of the top decile's next-year spending |
| `top_declining` | NEVER SUM | Top-decile accounts whose next-year real spending fell below half |
| `top_declining_share` | DO NOT AGGREGATE | Declining ÷ top accounts |

### `d5_top_decile_sharing.csv`: Shared accounts in the latest top spending decile

Upload file: `dashboard_5_customer_segmentation_and_value.xlsx`.

grain: one row; 1 rows; labels: no category labels (account level); group size: `top_accounts` (accounts).
 Sharing was asked after the period it describes (November 2022 – March 2023).


| Field | Aggregation | Meaning |
| --- | --- | --- |
| `participants` | NEVER SUM | Distinct analysed participants |
| `top_accounts` | NEVER SUM | Accounts in the top spending decile |
| `top_shared` | NEVER SUM | Top-decile accounts that are shared |
| `top_shared_share` | DO NOT AGGREGATE | Shared ÷ top accounts |
| `base_shared_share` | DO NOT AGGREGATE | Shared share among all participants |
| `over_representation` | DO NOT AGGREGATE | Top-decile shared share ÷ overall shared share |

### `d5_account_composition.csv`: Spending, purchase frequency and category diversity by survey group

Upload file: `dashboard_5_customer_segmentation_and_value.xlsx`.

grain: dimension × group (total row per dimension); 45 rows; labels: no category labels (account level); group size: `participants` (accounts); 0 rows withheld, 2 complementary; 9 total rows.
 Latest 12 months. Data-quality groups (no survey response, state not matched) show a count only (D-050).


| Field | Aggregation | Meaning |
| --- | --- | --- |
| `dimension` | DIMENSION | Survey dimension |
| `group_value` | DIMENSION | Survey group |
| `participants` | NEVER SUM | Distinct analysed participants |
| `active_participants` | NEVER SUM | Distinct participants with a purchase in the latest 12 months |
| `median_purchase_days` | DO NOT AGGREGATE | Median purchase-days |
| `mean_purchase_days` | DO NOT AGGREGATE | Mean purchase-days |
| `median_spending` | DO NOT AGGREGATE | Median spending |
| `mean_spending` | DO NOT AGGREGATE | Mean spending |
| `median_categories` | DO NOT AGGREGATE | Median distinct categories |
| `mean_categories` | DO NOT AGGREGATE | Mean distinct categories |
| `is_data_quality_group` | DIMENSION | True for no-survey-response and state-not-matched groups: count only (D-050) |
| `withheld_in_source` | DIMENSION | True when the Phase 8 table already withheld the group |

## 6 Predictive Targeting and Campaign Economics

### `d6_model_comparison.csv`: Model comparison (inactive relationships)

Upload file: `dashboard_6_predictive_targeting_and_campaign_economics.xlsx`.

grain: objective × stage × model; 34 rows; labels: merged gift-card labels; group size: `accounts` (accounts).
 2021 is a retrospective benchmark, not a blind holdout (D-019).


| Field | Aggregation | Meaning |
| --- | --- | --- |
| `objective` | DIMENSION | annual (12-month return) or holiday (November–December return) |
| `stage` | DIMENSION | Lineage stage, or for models: validation (2019 model on 2020), benchmark (2021) or september |
| `model_order` | DIMENSION | Display order of the model |
| `model` | DIMENSION | Model or baseline |
| `relationships` | NEVER SUM | Account × category relationships |
| `accounts` | NEVER SUM | Distinct accounts |
| `positives` | NEVER SUM | Relationships that returned |
| `base_rate` | DO NOT AGGREGATE | Share of positives in the population |
| `auc` | DO NOT AGGREGATE | Area under the ROC curve |
| `auc_ci_low` | DO NOT AGGREGATE | AUC, 95% bootstrap lower bound |
| `auc_ci_high` | DO NOT AGGREGATE | AUC, 95% bootstrap upper bound |
| `average_precision` | DO NOT AGGREGATE | Average precision |
| `top10_return_rate` | DO NOT AGGREGATE | Return rate among the top 10% |
| `top10_return_ci_low` | DO NOT AGGREGATE | Lower bound |
| `top10_return_ci_high` | DO NOT AGGREGATE | Upper bound |
| `top10_non_return_precision` | DO NOT AGGREGATE | Non-return precision among the top 10% by lapse risk |
| `top10_non_return_ci_low` | DO NOT AGGREGATE | Lower bound |
| `top10_non_return_ci_high` | DO NOT AGGREGATE | Upper bound |
| `mean_predicted` | DO NOT AGGREGATE | Mean predicted probability (refit, uncalibrated) |
| `mean_predicted_calibrated` | DO NOT AGGREGATE | Mean predicted probability after the transferred 2020 map |
| `brier` | DO NOT AGGREGATE | Brier score (refit) |
| `brier_calibrated` | DO NOT AGGREGATE | Brier score after calibration |
| `supported_categories` | NEVER SUM | Categories with 30+ returners and 30+ non-returners |
| `within_category_mean_auc` | DO NOT AGGREGATE | Mean within-category AUC |

### `d6_lift_by_decile.csv`: Observed return rate and lift by decile of predicted probability

Upload file: `dashboard_6_predictive_targeting_and_campaign_economics.xlsx`.

grain: objective × model × calibration version × decile; 240 rows; labels: merged gift-card labels; group size: `relationships` (relationships).


| Field | Aggregation | Meaning |
| --- | --- | --- |
| `objective` | DIMENSION | annual (12-month return) or holiday (November–December return) |
| `model` | DIMENSION | Model or baseline |
| `version` | DIMENSION | Calibration version |
| `decile` | DIMENSION | Decile of predicted probability (1 = lowest) |
| `relationships` | NEVER SUM | Account × category relationships |
| `mean_predicted` | DO NOT AGGREGATE | Mean predicted probability (refit, uncalibrated) |
| `observed_rate` | DO NOT AGGREGATE | Observed return rate in the decile |
| `lift` | DO NOT AGGREGATE | Precision ÷ prevalence |

### `d6_targeting_policy.csv`: Win-back precision at fixed volumes (replenishable sets lead, D-052)

Upload file: `dashboard_6_predictive_targeting_and_campaign_economics.xlsx`.

grain: category set × policy × approach × volume; 140 rows; labels: merged gift-card labels; group size: `selected` (accounts or relationships (policy)).
 Non-return precision ranks lapse risk; it does not measure campaign responsiveness.


| Field | Aggregation | Meaning |
| --- | --- | --- |
| `set_order` | DIMENSION | Display order: replenishable sets first (D-052) |
| `category_set` | DIMENSION | Candidate category set |
| `is_headline` | DIMENSION | True for the headline rows |
| `policy` | DIMENSION | relationships or one category per account |
| `approach_order` | DIMENSION | Display order |
| `approach` | DIMENSION | Ranking approach |
| `volume_label` | DIMENSION | Targeting volume |
| `categories` | NEVER SUM | Number of categories |
| `candidates` | NEVER SUM | Candidate accounts or relationships |
| `selected` | NEVER SUM | Accounts or relationships selected at the volume |
| `precision` | DO NOT AGGREGATE | Share of flagged that did not return |
| `ci_low` | DO NOT AGGREGATE | 95% bootstrap lower bound |
| `ci_high` | DO NOT AGGREGATE | 95% bootstrap upper bound |
| `baseline` | DO NOT AGGREGATE | Population average non-return rate (no ranking) |
| `baseline_ci_low` | DO NOT AGGREGATE | Lower bound |
| `baseline_ci_high` | DO NOT AGGREGATE | Upper bound |
| `difference_vs_recency` | DO NOT AGGREGATE | Precision minus recency's |
| `difference_ci_low` | DO NOT AGGREGATE | Lower bound |
| `difference_ci_high` | DO NOT AGGREGATE | Upper bound |

### `d6_category_mix.csv`: Category-type mix of the selected accounts

Upload file: `dashboard_6_predictive_targeting_and_campaign_economics.xlsx`.

grain: category set × approach × volume × category type (total row per selection); 400 rows; labels: merged gift-card labels; group size: `accounts` (accounts); 7 rows withheld, 5 complementary; 80 total rows.
 Each account has one selected category, so the types partition the selection.


| Field | Aggregation | Meaning |
| --- | --- | --- |
| `category_set` | DIMENSION | Candidate category set |
| `approach_order` | DIMENSION | Display order |
| `approach` | DIMENSION | Ranking approach |
| `volume_label` | DIMENSION | Targeting volume |
| `type_order` | DIMENSION | Display order of the category type |
| `category_type` | DIMENSION | Frozen category type (holiday-seasonal, replenishable, infrequent, other) |
| `accounts` | NEVER SUM | Distinct accounts |
| `share` | DO NOT AGGREGATE | Share of the selection |
| `non_return_rate` | DO NOT AGGREGATE | Non-return rate of the picks of this type |

### `d6_sharing_audit.csv`: Model performance by account sharing (audit only)

Upload file: `dashboard_6_predictive_targeting_and_campaign_economics.xlsx`.

grain: objective × account group × model; 16 rows; labels: merged gift-card labels; group size: `accounts` (accounts).
 Account sharing is never a model feature; the survey was answered after the evaluation year.


| Field | Aggregation | Meaning |
| --- | --- | --- |
| `objective` | DIMENSION | annual (12-month return) or holiday (November–December return) |
| `account_group` | DIMENSION | shared or individual account |
| `model` | DIMENSION | Model or baseline |
| `relationships` | NEVER SUM | Account × category relationships |
| `accounts` | NEVER SUM | Distinct accounts |
| `base_rate` | DO NOT AGGREGATE | Share of positives in the population |
| `auc` | DO NOT AGGREGATE | Area under the ROC curve |
| `top10_return_rate` | DO NOT AGGREGATE | Return rate among the top 10% |
| `top10_non_return_precision` | DO NOT AGGREGATE | Non-return precision among the top 10% by lapse risk |
| `mean_predicted` | DO NOT AGGREGATE | Mean predicted probability (refit, uncalibrated) |
| `mean_predicted_calibrated` | DO NOT AGGREGATE | Mean predicted probability after the transferred 2020 map |

### `d6_control_rates.csv`: Simulator input: observed 60-day control purchase rate by depth

Upload file: `dashboard_6_predictive_targeting_and_campaign_economics.xlsx`.

grain: targeting depth; 5 rows; labels: merged gift-card labels; group size: `accounts` (accounts).
 Observed with no new intervention (D-055). Depths are nested: never sum accounts or purchases across rows. Within 5–20% the differences are noise (owner, Phase 11 approval).


| Field | Aggregation | Meaning |
| --- | --- | --- |
| `depth` | DIMENSION | Targeting depth: share of candidate accounts targeted |
| `candidate_accounts` | NEVER SUM | Accounts in the targeting backtest |
| `accounts` | NEVER SUM | Distinct accounts |
| `purchases` | NEVER SUM | Targeted accounts that bought in their selected category within the window |
| `control_rate` | DO NOT AGGREGATE | Observed purchase rate within the outcome window (no intervention) |
| `ci_low` | DO NOT AGGREGATE | 95% bootstrap lower bound |
| `ci_high` | DO NOT AGGREGATE | 95% bootstrap upper bound |
| `added_accounts` | NEVER SUM | Accounts added since the previous depth |
| `added_accounts_rate` | DO NOT AGGREGATE | Rate among accounts added since the previous depth |
| `return_rate_12m` | DO NOT AGGREGATE | 12-month return rate (context) |
| `outcome_window_days` | DO NOT AGGREGATE | Outcome window (days) |

### `d6_simulator_parameters.csv`: Simulator parameters and observed inputs

Upload file: `dashboard_6_predictive_targeting_and_campaign_economics.xlsx`.

grain: parameter; 19 rows; labels: merged gift-card labels (observed inputs).


| Field | Aggregation | Meaning |
| --- | --- | --- |
| `kind` | DIMENSION | observed or assumption |
| `name` | DIMENSION | Input name |
| `value` | DO NOT AGGREGATE | Value |
| `unit` | DIMENSION | Unit |
| `note` | DIMENSION | Note |

### `d6_profit_sensitivity.csv`: Net incremental contribution per 1,000 targeted accounts

Upload file: `dashboard_6_predictive_targeting_and_campaign_economics.xlsx`.

grain: discount × depth × assumed effect; 60 rows; labels: merged gift-card labels; group size: `accounts` (accounts).
 Simulated under labelled assumptions; not realized savings. Money per 1,000 targeted accounts.


| Field | Aggregation | Meaning |
| --- | --- | --- |
| `discount` | DIMENSION | Discount per coupon ($) |
| `depth` | DIMENSION | Targeting depth: share of candidate accounts targeted |
| `accounts` | NEVER SUM | Distinct accounts |
| `control_rate` | DO NOT AGGREGATE | Observed purchase rate within the outcome window (no intervention) |
| `assumed_effect` | DIMENSION | Assumed absolute increase in the purchase rate (assumption) |
| `treatment_rate` | DO NOT AGGREGATE | Control rate + assumed effect |
| `incremental_purchases_per_1000_accounts` | DO NOT AGGREGATE | Incremental purchases per 1,000 targeted accounts |
| `contribution_before_costs_per_1000_accounts` | DO NOT AGGREGATE | Contribution before costs per 1,000 accounts ($) |
| `coupon_cost_per_1000_accounts` | DO NOT AGGREGATE | Coupon cost per 1,000 accounts ($) |
| `contact_cost_total_per_1000_accounts` | DO NOT AGGREGATE | Contact cost per 1,000 accounts ($) |
| `net_contribution_per_1000_accounts` | DO NOT AGGREGATE | Net incremental contribution per 1,000 targeted accounts ($) |
| `roi` | DO NOT AGGREGATE | Net ÷ (coupon + contact cost) |
| `break_even_rate` | DO NOT AGGREGATE | Treatment rate at which net contribution is zero |
| `break_even_lift` | DO NOT AGGREGATE | Break-even rate − control rate (absolute) |
| `coupon_cost_per_incremental_purchase` | DO NOT AGGREGATE | Coupon cost ÷ incremental purchases ($) |

### `d6_break_even.csv`: Break-even lift by depth and discount (headline)

Upload file: `dashboard_6_predictive_targeting_and_campaign_economics.xlsx`.

grain: depth × discount; 15 rows; labels: merged gift-card labels; group size: `accounts` (accounts).


| Field | Aggregation | Meaning |
| --- | --- | --- |
| `depth` | DIMENSION | Targeting depth: share of candidate accounts targeted |
| `accounts` | NEVER SUM | Distinct accounts |
| `control_rate` | DO NOT AGGREGATE | Observed purchase rate within the outcome window (no intervention) |
| `discount` | DIMENSION | Discount per coupon ($) |
| `break_even_rate` | DO NOT AGGREGATE | Treatment rate at which net contribution is zero |
| `break_even_lift` | DO NOT AGGREGATE | Break-even rate − control rate (absolute) |
| `is_unreachable` | DIMENSION | True when the break-even rate is above 100% |
| `discount_share_of_unit_contribution` | DO NOT AGGREGATE | Redeemed discount ÷ contribution per purchase |

## Methodology and Data Quality

### `m_data_lineage.csv`: Audited raw records to analyzed records

Upload file: `dashboard_1_executive_overview.xlsx`, `dashboard_m_methodology_and_data_quality.xlsx`.

grain: measure; 14 rows; labels: no category labels.
 Public materials distinguish audited raw records from analyzed records.


| Field | Aggregation | Meaning |
| --- | --- | --- |
| `step` | DIMENSION | Lineage step |
| `stage` | DIMENSION | Lineage stage, or for models: validation (2019 model on 2020), benchmark (2021) or september |
| `measure` | DIMENSION | Lineage measure |
| `value` | DO NOT AGGREGATE | Value |

### `m_missing_categories.csv`: Records without a category by year

Upload file: `dashboard_m_methodology_and_data_quality.xlsx`.

grain: year; 5 rows; labels: no category labels.


| Field | Aggregation | Meaning |
| --- | --- | --- |
| `year` | DIMENSION | Calendar year |
| `records` | SUM | Valid purchase records |
| `missing_category_records` | SUM | Records without a category |
| `missing_category_rate` | DO NOT AGGREGATE | Records without a category ÷ records |

Every file also has `analysis_source`, `source_status`, `provisional_note`, `label_version`, `row_type`, `is_suppressed` and `is_complementary`.

