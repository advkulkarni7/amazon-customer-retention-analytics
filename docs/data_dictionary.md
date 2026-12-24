# Data dictionary

Tables in `database/amazon_analytics.duckdb` (local only, never committed), layer by layer. For each table: grain, primary key, relationships, permitted aggregations and columns. Built by `python run_pipeline.py`; SQL in `sql/`. Results are provisional while the analysis runs on the Kaggle copy (decision D-031).

**Aggregation rules that apply everywhere.** Spending, units and record counts add across any dimension. Purchase-days add only within their own table's grain (customer, customer × category, customer × product). Distinct account counts (`shoppers`, participants) never add across categories, departments or periods; they are recomputed for each reporting level.

**Category labels (decision D-035).** `source_category` is the label as delivered; `category` is the analysis label, with every gift-card candidate that has a label counted under `GIFT_CARD`. The raw and staging layers keep only the delivered label.

## Staging layer (Phase 2)

### stg.purchases
- **Grain:** one row per raw record of the analysis source, every record kept. **Key:** `source_row` (position in the source file).
- **Views:** `stg.purchases_valid` (status `valid`: the analysis version), `stg.purchases_dedup` (valid, first copy of each group of identical rows: sensitivity version), `stg.purchases_quarantine`.
- **Columns:** `source_row`, `customer_id` (Survey ResponseID), `order_date`, `unit_price` (DECIMAL(18,2)), `quantity` (whole units), `purchase_value` (= unit price × quantity, exact), `shipping_state`, `title`, `product_id` (ASIN/ISBN), `category` (delivered label), `record_status` (valid / before_window / after_window / quarantined), `quarantine_reason`, `repeat_group_size`, `repeat_copy_number`, `is_repeated_row`, `is_gift_card_candidate`, `gift_card_rule`, `is_extreme_quantity`, `abnormal_price_rule`, `product_median_unit_price`, `has_survey_response`, `is_abnormal_price`. Flag definitions: decision D-032.

### stg.survey
- **Grain:** one row per survey participant. **Key:** `customer_id`.
- **Columns:** `customer_id`, the seven approved fields (`account_sharing`, `household_size`, `shopping_frequency`, `state`, `age_group`, `income_bracket`, `education`; decision D-022), `is_shared_account`, `has_any_purchase_record`, `has_valid_purchase`. No other survey field leaves the raw layer. Never model features.

### stg.state_density
- **Grain:** one row per state in the Kaggle-only density file (50 states and DC). **Key:** `state`. Written by the Phase 8 stage; empty when the file is not part of the analysis source.
- **Columns:** `state` (name, matched to the self-reported survey state), `state_code`, `density_per_sq_mile`, `geo_tier` (1–3), `geo_tier_label` (higher / medium / lower density), `source_tier_label` (the file's Urban / Suburban / Rural).

## Core layer (Phase 3)

### core.fact_purchases
- **Grain:** one valid record (inside 2018-01-01 to 2022-10-31). **Key:** `source_row`.
- **Relationships:** `customer_id` → `core.dim_customer`; `product_id` → `core.dim_product` (NULL when unknown); `order_date` → `core.dim_date`; `category` → `core.dim_category` (NULL when uncategorized).
- **Aggregations:** spending, units and records add freely.
- **Columns:** `source_row`, `customer_id`, `order_date`, `product_id`, `source_category`, `category`, `unit_price`, `quantity`, `purchase_value`, `is_repeated_row`, `repeat_copy_number`, `is_gift_card_candidate`, `is_extreme_quantity`, `is_abnormal_price`.

### core.dim_customer
- **Grain:** one participant (survey participants plus any purchaser without a survey row). **Key:** `customer_id`.
- **Columns:** `customer_id`, `account_sharing`, `household_size`, `shopping_frequency`, `state`, `age_group`, `income_bracket`, `education`, `is_shared_account`, `in_survey`, `has_valid_purchase`, `first_purchase_date`, `last_purchase_date`, `first_observed_year` ("first observed", not acquisition: nothing before 2018 is visible), `valid_records`, `purchase_days`.

### core.dim_product
- **Grain:** one product ID with at least one valid record. **Key:** `product_id`.
- **Columns:** `product_id`, `first_purchase_date`, `last_purchase_date`, `valid_records`, `shoppers`, `analysis_categories`, `source_categories` (counts of distinct labels; no single category is forced onto a product).

### core.dim_date
- **Grain:** one calendar day of the analysis window. **Key:** `date`. Retail-calendar flags are added in Phase 7.
- **Columns:** `date`, `year`, `quarter`, `month`, `month_start`, `day_of_month`, `iso_day_of_week` (1 = Monday), `day_name`, `is_weekend`, `is_holiday_period` (November–December), `days_in_month`.

### core.dim_category
- **Grain:** one named analysis category. **Key:** `category`. **Relationship:** `department_id` → `core.dim_department`.
- **Columns:** `category`, `department_id`, `department`, `department_rule` (rule that placed it), `category_type` (holiday-seasonal / replenishable / infrequent / other; decision D-006, amendment A1, names D-039; frozen), `type_basis`, `is_panel` (panel on analysis labels), `is_featured`, `featured_role`, `is_gift_card_category`, `first_purchase_date`, `last_purchase_date`, `valid_records`, `spending`, `shoppers` (distinct accounts over the window; do not add across categories).

### core.dim_department
- **Grain:** one department (owner-approved mapping, D-038). **Key:** `department_id`.
- **Columns:** `department_id`, `department`.

### core.fact_customer_day
- **Grain:** customer × purchase date (the purchase-day: there are no order IDs). **Key:** (`customer_id`, `order_date`).
- **Aggregations:** rows count purchase-days; spending, units and records add freely.
- **Columns:** `customer_id`, `order_date`, `records`, `units`, `spending`, `named_categories`, `has_uncategorized`, `gift_card_spending`.

### core.fact_customer_category_day
- **Grain:** customer × named analysis category × purchase date. **Key:** (`customer_id`, `category`, `order_date`). Uncategorized records are excluded.
- **Aggregations:** rows count customer-category purchase-days; they add within a category, not into customer purchase-days.
- **Columns:** `customer_id`, `category`, `order_date`, `records`, `units`, `spending`.

### core.fact_customer_product_day
- **Grain:** customer × product ID × purchase date. **Key:** (`customer_id`, `product_id`, `order_date`). Records without a product ID are excluded.
- **Columns:** `customer_id`, `product_id`, `order_date`, `records`, `units`, `spending`.

### core.fact_customer_month
- **Grain:** customer × month, every month of the window, zero months filled. **Key:** (`customer_id`, `month_start`). Every participant's export covers the whole window, so an empty month is a true zero.
- **Columns:** `customer_id`, `month_start`, `purchase_days`, `records`, `units`, `spending`, `named_categories`, `is_active`.

### core.fact_category_month
- **Grain:** named analysis category × month, zero months filled. **Key:** (`category`, `month_start`).
- **Aggregations:** `shoppers` never adds across months; `purchase_days` counts customer-category purchase-days.
- **Columns:** `category`, `month_start`, `purchase_days`, `shoppers`, `records`, `units`, `spending`.

### core.category_panel
- **Grain:** label version × category. **Key:** (`label_version`, `category`). `label_version` is `source` (labels as delivered, used for the benchmarks) or `analysis`.
- **Columns:** `label_version`, `category`, `years_meeting_minimum`, `multi_year_shoppers`, `is_panel`.

### core.category_eligibility
- **Grain:** reference date × eligible category. **Key:** (`snapshot_date`, `category`). Same rule as the table macro `core.eligible_categories(ref_date, window_months, min_shoppers)`: at least 100 distinct shoppers in the trailing 12 calendar months, reading only purchases on or before the reference date.
- **Columns:** `snapshot_date`, `window_months`, `category`, `shoppers`.

### core.category_type_metrics
- **Grain:** one analysis category with at least 100 shoppers by 2021-10-31. **Key:** `category`. Every measure uses purchases up to 2021-10-31 only.
- **Columns:** `category`, `shoppers`, `repeat_shoppers`, `repeat_share`, `median_gap_customer`, `median_gap_interval`, `repeat_days_with_product`, `same_product_share`, `holiday_purchase_days`, `other_purchase_days`, `holiday_index_raw`, `holiday_index_panel_adjusted`, `reference_panel_holiday_index`, `in_reference_panel`.

### core.category_types
- **Grain:** one named analysis category. **Key:** `category`. Frozen 2026-12-23: loaded from `data/reference/category_typology_frozen.csv` (`category_types.frozen: true`); the pipeline also recomputes it (`core.category_types_recomputed`) and fails if the two differ.
- **Columns:** `category`, `category_type`, `type_basis`.

### core.category_types_gap_sensitivity
- **Grain:** one named analysis category. **Key:** `category`. The same rules with the other gap measure (the per-shopper median gap when the primary measure is the median over all gaps); a sensitivity check only, never used downstream.
- **Columns:** `category`, `category_type`, `type_basis`.

### core.category_departments
- **Grain:** one named analysis category. **Key:** `category`. Owner-approved mapping from `data/reference/department_rules.yaml` (D-038).
- **Columns:** `category`, `department`, `department_rule`.

### core.cpi_monthly
- **Grain:** one month of the analysis window. **Key:** `month_start`. CPI-U, all items, not seasonally adjusted (FRED CPIAUCNS).
- **Columns:** `month_start`, `cpi`, `real_factor` (= CPI(October 2022) ÷ CPI(month); multiply nominal dollars by it to get October 2022 dollars).

### core.fact_category_adoption
- **Grain:** label version × category × customer (customer-level; local only, never exported). **Key:** (`label_version`, `category`, `customer_id`). `label_version` is `source` (delivered labels) or `analysis`.
- **Columns:** `label_version`, `category`, `customer_id`, `first_date` (first observed purchase-day in the category), `second_date` (next purchase-day; NULL if none), `gap_days`, `follow_up_days` (days from `first_date` to the end of the window), `is_adoption` (`first_date` on or after 2019-01-01; 2018 is look-back), `purchase_days`.

### core.retail_calendar
- **Grain:** date × event. **Key:** (`date`, `event`). Verified promotions (Prime Day, Prime Early Access, with sources in `config.yaml`), rule-based holidays computed in `src/retail_calendar.py` (Easter, Mother's Day, Father's Day, Thanksgiving, Black Friday, Cyber Monday), fixed holidays, the Black Friday to Cyber Monday window and the back-to-school window. Explanatory only: never model features (A11).
- **Columns:** `date`, `event`, `event_group` (verified promotion / rule-based holiday / fixed holiday / promotion window / labeled window convention).

## Snapshot layers (Phase 6)

History tables (schema `snap`) read only purchases on or before the snapshot date; outcome tables (schema `outcome`) read only purchases after it (checked on every run and by tests). Both label versions are stored (`label_version` = `source` or `analysis`). Customer-level; local only.

| Table | Grain | Key columns and notes |
|---|---|---|
| `snap.snapshot_windows` | Snapshot | History, extended (22-month; NULL when it would start before the data), rhythm and outcome window bounds; `outcome_365_end` for the exact-365-day flag; `is_scoring_only` |
| `snap.eligible_categories` | Snapshot × label version × category | Categories with at least 100 shoppers in the 12-month history window |
| `snap.category_rhythm` | Snapshot × label version × category | Median and 75th-percentile gap from gaps ending on or before the snapshot; basis category, department or overall (at least 30 repeat shoppers) |
| `snap.customer_snapshot` | Snapshot × customer | Accounts with a purchase in the history window: purchase-days, spending, last purchase, recency, 22-month purchase-days |
| `snap.category_snapshot` | Snapshot × label version × customer × category | Eligible relationships: 12-month purchase-days and spending, recency, earlier (10-month) history, previous purchase years, personal rhythm (3+ and 4+ purchase-days), category rhythm, account recency |
| `snap.rfm_inputs` | Snapshot × customer | Primary snapshots (Phase 8): recency, 12-month purchase-days, 12-month spending in real October 2022 dollars |
| `snap.rfm_cutoffs` | One row | Recency, frequency and monetary boundaries (discrete percentiles of the 2020-10-31 snapshot, A5) |
| `snap.rfm_scores` | Snapshot × customer | R, F, M scores 1–5 (ties get the same score) and the segment, assigned in the configured priority order |
| `outcome.customer_outcome` | Snapshot × customer | Return in the 12 calendar months after the snapshot (and in 365 days), first return date, next-12-month purchase-days and spending; evaluated snapshots only |
| `outcome.category_outcome` | Snapshot × label version × customer × category | Return in the category (12 calendar months; 365 days), first return date, holiday-season return |
| `outcome.category_product_return` | Snapshot × label version × customer × category | Returning relationships: complete product IDs, same product on the first return date or anywhere in the year, return kind |

## Model layer (Phase 9)

Customer-level; local only, never exported.

| Table | Grain | Key columns and notes |
|---|---|---|
| `model.relationship_features` | Snapshot × label version × customer × category | Every snapshot relationship: behavioral (category recency, 12-month purchase-days and spending, account recency, account purchase-days, active category months), extended (earlier 10-month purchase-days and spending), seasonal (previous-holiday purchase-days and indicator, holiday-only indicator), category features, `is_inactive` (recency ≥ 90), frozen category type, `replenishable_both_gap_measures`, `account_earlier_uncategorized`. History only; no survey field |
| `model.category_features` | Snapshot × label version × category | Shoppers, average 12-month purchase-days, repeat share (2+ purchase-days), holiday share of purchase-days, from the snapshot's 12-month history |
| `model.relationship_predictions` | Snapshot × label version × objective × customer × category × model | 2021 inactive relationships: refitted-model probability and the probability after the transferred 2020 calibration map |
| `model.targeting_selections` | Label version × category set × approach × volume × rank | One category per account: the accounts selected at each volume (seeded tie-breaks, A4) |
| `model.economics_ranking` | Account | Phase 11: each replenishable candidate account's category least likely to return (extended-history model), its lapse rank, and whether it returned within the outcome window and within 12 months |

## Mart layer (Phase 4 onward)

Aggregated analysis tables; small-group suppression is applied when they are exported (Phase 12). Spending is nominal unless the column says real.

| Table | Grain | Notes |
|---|---|---|
| `mart.monthly_trends` | Month | Active accounts, purchase-days, records, units, nominal and real spending, per-account and per-purchase-day ratios, category diversity, gift-card and uncategorized spending |
| `mart.period_trends` | Period type × year | Calendar years and comparable January–October periods; changes only between complete, comparable periods |
| `mart.spending_decomposition` | Comparison × basis × variant × factor | Four-factor decomposition with own change, log points and LMDI dollar contribution (D-024); variants: all valid records, gift cards excluded |
| `mart.spending_concentration` / `_shares` / `concentration_curve` | 12-month window × variant (× top share or decile) | Original and A10 outlier variants; Gini; decile curve |
| `mart.winsorization_caps` | Percentile | Record-level caps in October 2022 dollars over all valid records |
| `mart.top_spender_persistence` | Base window | Top-10% accounts still in the next window's top 10% |
| `mart.category_coverage` | Label version × period × group | Panel / other named / uncategorized records and spending |
| `mart.department_contribution` / `mart.category_contribution` | Year × department or category | January–October spending, shares and changes (analysis labels; shoppers never add across groups) |
| `mart.pandemic_comparison` / `mart.pandemic_department_share` | Comparable 12-month period (× department) | Descriptive only; `mart.pandemic_same_accounts` restricts each pair of periods to accounts active in both |
| `mart.category_repeat_rates` | Label version × scope × group × cohort × horizon | k-day repeat rates for category-adoption cohorts; `repeat_rate` is NULL when no adopter is observable for the horizon |
| `mart.category_cohort_retention` | Group × adoption year × month since adoption | Exact-period retention and cumulative repeat purchasing; NULL past the window |
| `mart.customer_cohort_retention` / `mart.customer_repeat_rates` | First-observed year × month or horizon | Supplementary; the 2018 cohort is left-censored |
| `mart.purchase_cycles` | Scope × label version × category | Interval-weighted and customer-weighted gap statistics |
| `mart.reactivation` | Level × year × purchase kind | First observed / repeat / reactivation (gap ≥ 90 days) |
| `mart.department_repeat_rates` | Department × horizon | Department adoption cohorts, 2019-01 to 2021-10 |
| `mart.time_to_second_purchase` / `mart.kaplan_meier_horizons` / `mart.kaplan_meier_curve` | Label version × group (× horizon or event time) | Kaplan–Meier estimates, censored at the end of the window; checked against counted rates |
| `mart.department_category_repeat` | Department | Number of categories and the average category-level repeat rate, beside department-level rates |
| `mart.inactivity_thresholds` | Level × label version × snapshot × threshold | Relationship and account level: eligible, flagged, returned, precision, recall, prevalence, lift |
| `mart.active_elsewhere` | Snapshot × label version | Eligible and inactive relationships and accounts, activity elsewhere, returns and holiday returns (NULL for scoring-only snapshots) |
| `mart.calibrated_thresholds` | Label version × category | Rule 7 thresholds chosen on the 2019 and 2020 snapshots (Youden's J; category, department, overall or fixed-rule fallback) |
| `mart.overdue_rules` / `mart.overdue_rules_matched_volume` | Snapshot × label version × rule | Rules 1–7 at their own volume, and ranking rules at the 90-day rule's volume (expected precision across ties) |
| `mart.extended_history` / `mart.extended_history_features` | Snapshot × label version (× group) | One-purchase-day relationships with and without earlier history; history coverage and features |
| `mart.missingness_sensitivity` | Snapshot × label version | Earlier-window missing-category rate, exposure, and the history comparison on accounts without uncategorized earlier purchases |
| `mart.same_product_returns` | Snapshot × label version | Same-product repeat among returning inactive relationships, by return kind |
| `mart.category_interval_robustness` | Label version × interval definition | The official rule 5 figure and 17 alternative interval definitions at the 90-day volume (D-045) |
| `mart.holiday_index_variants` / `mart.holiday_summary` | Variant × label version (× category) | Raw holiday indices and the panel summary, baseline and promotion-sensitivity variants |
| `mart.holiday_indices` / `mart.holiday_index_by_year` | Label version × category (× year) | Raw, panel-adjusted and year-normalized indices; holiday concentration |
| `mart.monthly_seasonality` / `mart.month_of_year_index` | Month | Purchase-days per day and monthly indices (accounts and panel), retail events per month |
| `mart.holiday_cohorts` | Label version × category × cohort | First holiday buyers and their returns in Jan–Feb, Jan–Oct and the next holiday (with and without a Jan–Oct purchase) |
| `mart.return_probability_by_recency` | Snapshot × category type × recency band | Data for the signature chart (merged gift-card labels) |
| `mart.return_probability_selected` | Category × recency band | Calendar and hanging-ornament curves, bands pooled to at least 30 accounts |
| `mart.account_composition` | Dimension × group | Latest 12 months, every analysed participant (zero if no purchase): purchase-days, spending, category diversity (medians and means); `is_suppressed` (under 30) and `count_withheld_complementary` |
| `mart.sharing_by_household` / `mart.frequency_agreement` | Household size × sharing; self-reported × observed frequency | Latest 12 months; suppression flag per cell (complementary suppression is applied in the report) |
| `mart.multi_state_shipping` | One row | Shoppers with a shipping state and those shipping to more than one of the 50 states and DC |
| `mart.top_decile_sharing` | One row | Latest 12 months, top decile of all participants by spending: shared accounts and over-representation |
| `mart.rfm_segments` | Snapshot × segment | Accounts, shares, medians, share of real spending, shared share |
| `mart.rfm_migration` | Base snapshot × base segment × next segment | Accounts and row shares; `Lapsed` when no purchase in the 12 months before the next snapshot |
| `mart.customer_value` | Evaluated snapshot × value variant | Top-decile share of base and next-year spending, persistence, sharing composition, declining accounts; original nominal and A10 variants |
| `mart.model_performance` | Label version × objective × population × stage × model | AUC with bootstrap interval, average precision, top-10% return rate and non-return precision (expected across ties) with intervals, mean predicted (refit and calibrated), Brier scores, within-category mean AUC; stages: validation (2019 model on 2020), benchmark (refit on 2019 + 2020, 2021), september |
| `mart.model_volumes` | Label version × objective × model × target × volume | Precision, recall and lift at 5/10/20% of 2021 inactive relationships, for return and non-return rankings |
| `mart.model_gains` | Label version × objective × subset × comparison | Paired AUC differences on the same relationships with bootstrap intervals (A3); subset without uncategorized earlier purchases |
| `mart.model_category_auc` | Label version × objective × category × model | Supported categories only (30+ returners and 30+ non-returners) |
| `mart.model_calibration` / `mart.model_calibration_maps` | Label version × objective × model × version × decile | Predicted vs observed by decile: refit, refit with the transferred 2020 map, frozen 2019 model with the map; map coefficients and where they were fitted |
| `mart.model_coefficients` | Label version × objective × model × feature | Standardized coefficients of the refitted models |
| `mart.model_sharing_audit` | Label version × objective × account group × model | Performance by account sharing (audit only; never a feature) |
| `mart.targeting_policy` | Label version × category set × policy × approach × volume | Win-back non-return precision with bootstrap intervals; the population's average non-return rate (`baseline`) with its bootstrap interval; difference from recency with interval; number of categories in the set; relationship level and one category per account |
| `mart.targeting_category_mix` | Label version × category set × approach × volume × category type | One category per account: accounts whose concrete pick (seeded) is of each frozen type, their share and non-return rate (D-052). Counts under 30 are withheld in the report |
| `mart.holiday_shopper_targeting` | Label version × approach × volume | One category per shopper with the holiday models: expected holiday returns among the top shoppers, with bootstrap intervals, and the population's average holiday return rate with its interval |
| `mart.forecast_panel` | Label version × category | Phase 10 panel: at least 100 distinct shoppers in each of 2018 and 2019; smallest yearly shopper count; frozen category type |
| `mart.forecast_grid` | Label version × category × month | Complete grid, 2018-01 to 2022-10: customer-category purchase-days and distinct shoppers (zero months filled; shoppers never add across months) |
| `mart.forecast_labelling` | Month | Valid records, records without a category, missing-category rate and labelled share (used by the labelling sensitivity) |
| `mart.fact_forecast` | Label version × category × month × method | Rolling one-step-ahead forecasts for the evaluation months (2020-01 to 2022-10): actual purchase-days and shoppers, forecast, error (positive = over-forecast), absolute error, labelling-adjusted forecast. Category-month shopper counts can be under 30: suppress before any category-level export (Phase 12) |
| `mart.forecast_accuracy` | Label version × scope × period × method | WAPE, MAE, bias, and labelling-adjusted WAPE and bias; scope = all panel categories or a frozen category type; periods: 2020, 2021, January–October 2022, each period's November–December and comparable January–October months |
| `mart.forecast_monthly` | Label version × month × method | Monthly totals, WAPE, bias and labelling-adjusted bias over all panel categories, with the month's missing-category rate |
| `mart.forecast_type_choice` | Label version × scope | A method per frozen category type chosen on 2021 (lowest WAPE) and judged on January–October 2022, the combined forecast, the blend, and the evaluation period's own best method (description only; D-054) |
| `mart.panel_structure` | Year | Accounts first and last observed, accounts active, and panel purchase-days by label version: accounts join the panel over time and few leave (D-054) |
| `mart.economics_inputs` | Input | Every simulator input, labelled `observed` (no new intervention) or `assumption`, with unit and note (D-055) |
| `mart.economics_control_rates` | Targeting depth | Phase 9 replenishable backtest: accounts targeted, accounts returning within the experiment's outcome window (60 days), control rate, rate among accounts added since the previous depth, 12-month return rate, mean predicted return |
| `mart.economics_purchase_value` | One row | Spending per customer-category purchase-day in replenishable categories over the 12 months before the 2021 snapshot: mean, SD, median |
| `mart.economics_scenarios` | Test scenario | Inputs and every calculator output (owner's worked example first) |
| `mart.economics_sensitivity` | Discount × depth × assumed effect | Incremental purchases and spending, contribution, coupon and contact cost, net contribution (total and per account), ROI, break-even rate and lift, coupon cost per incremental purchase |
| `mart.economics_break_even` | Depth × discount | Break-even treatment rate and lift; discount as a share of the contribution per purchase |
| `mart.experiment_sizing` / `mart.experiment_detectable_effects` | Sizing / arm size | Accounts per arm and in all arms for each sizing (owner's reference, panel-based, Holm step, contribution outcome); detectable purchase-rate lift and contribution difference at given arm sizes |

## Dataset paper statistics

`mart.published_statistics` (table reference × statistic × label): the statistics published in the dataset paper (Scientific Data 11:491, Tables 2, 5 and 7–12 and the text), recomputed from the analysis copy with the paper's definitions by stage `published_statistics`; survey counts come from `stg.survey` (approved fields only). `meta.github_comparison`: the authors' repository survey files against the Kaggle survey, by run (D-062).

## Public exports (Phase 12)

Aggregated, suppression-checked CSV files for the Tableau dashboards in `data/public_exports/`, one or more per dashboard view, built by stage `dashboard_exports` from the mart tables above (specifications in `src/dashboard_specs.py`, D-058). `_export_manifest.csv` lists each file's dashboard, grain, label version, group-size field and suppression counts; `_field_definitions.csv` and the generated [tableau_field_reference.md](tableau_field_reference.md) give every field's meaning and aggregation rule. Every row carries the provisional source label; groups under 30 accounts are withheld, with complementary suppression; distinct-account counts have total rows at each reporting level.

## Public figures (Phase 13)

`docs/public_figures.csv` holds every number quoted in the public documents (README, executive memo, case study, resume bullets, recommendations, walkthrough script, methodology): figure ID, display text, value, format, label version, description, the SQL that computes it, and the provisional source label. Stage `public_figures` regenerates it on every run and checks the documents against it (D-060).

## Meta layer

Run log (`meta.pipeline_runs`, with `analysis_source` and `source_status`), source register (`meta.source_files`), raw profiles (Phase 1), data quality tables (Phase 2: `meta.dataset_summary`, `meta.dq_*`, `meta.column_missingness`, `meta.dq_checks`) and Phase 3 summaries (`meta.panel_summary`, `meta.gift_card_relabel`, `meta.core_checks`). All are aggregates keyed by `run_id`; definitions are in `sql/00_create_schemas.sql`.
