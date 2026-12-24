# KPI dictionary

**Status: final (Phase 13, amendment A6).** Every metric below is implemented, and the last column names the table that holds it. Each entry states the population, the unit of analysis, the period and the denominator, so that no two metrics with the same name can mean different things. Results built from these definitions are provisional while the analysis runs on the Kaggle copy (decision D-031). Numbers quoted in the public documents come from `docs/public_figures.csv`, which records each figure's source query.

**Conventions used throughout**

- **Valid records:** records in `core.fact_purchases` (2018-01-01 to 2022-10-31, not quarantined). Spending is nominal unless marked real.
- **Purchase-day:** a customer × date with at least one valid record (no order IDs exist). Customer-category and customer-product purchase-days are counted at their own grain.
- **Category:** the analysis label (`category`; gift-card candidates under `GIFT_CARD`, decision D-035) unless a benchmark comparison states the delivered label.
- **12 months:** 12 calendar months ending on the reference date (for example 2020-11-01 to 2021-10-31). Fixed horizons (30, 60, 90, 180, 365 days) count exact days after the index date. February 29 is an ordinary day.
- **Censoring:** a cell without full follow-up is NULL, never zero. Anything first seen in 2018 is "first observed", not new.
- **Publication:** groups under 30 accounts are suppressed; distinct-account counts are never summed across overlapping groups.

## Activity and spending

| KPI | Definition (numerator ÷ denominator) | Population | Unit | Period | Table |
|---|---|---|---|---|---|
| Valid records | Count of valid records | All participants | Record | Window or period | `core.fact_purchases` |
| Active accounts | Distinct accounts with ≥ 1 valid record | All participants | Account | Period stated | `core.fact_customer_day` |
| Observed spending (nominal) | Σ unit price × quantity (exact decimals) | Valid records | Dollar | Period stated | `core.fact_purchases` |
| Observed spending (real) | Σ monthly spending × CPI(Oct 2022) ÷ CPI(month) | Valid records | October 2022 dollar | Period stated | `mart.monthly_trends`, `mart.period_trends` |
| Purchase-days | Count of customer × date with ≥ 1 valid record | Active accounts | Purchase-day | Period stated | `core.fact_customer_day` |
| Purchase frequency | Purchase-days ÷ active accounts | Active accounts | Purchase-days per account | Period stated | `core.fact_customer_day` |
| Spending per active account | Spending ÷ active accounts | Active accounts | Dollar per account | Period stated | `core.fact_customer_day` |
| Spend per purchase-day | Spending ÷ purchase-days | Purchase-days | Dollar per purchase-day | Period stated | `core.fact_customer_day` |
| Units per purchase-day | Units ÷ purchase-days | Purchase-days | Units | Period stated | `core.fact_customer_day` |
| Average spend per unit | Spending ÷ units (unit-weighted, so the decomposition is exact; D-024). Not a price index: it mixes price changes with product mix (D-041) | Valid records | Dollar per unit | Period stated | `core.fact_purchases` |
| Category diversity | Distinct named categories ÷ active accounts | Active accounts with ≥ 1 categorized record | Categories per account | Period stated | `core.fact_customer_category_day` |
| Spending decomposition | Spending = active accounts × purchase-days per account × units per purchase-day × average spend per unit; LMDI dollar contributions (decision D-024) | Valid records | Dollar | Jan–Oct 2021 vs Jan–Oct 2022 | `mart.spending_decomposition` |
| Top-decile spending share | Spending of the top 10% of accounts ÷ total spending | Active accounts | Share | Period stated | `mart.spending_concentration_shares`, `mart.customer_value` |
| Top-decile persistence | Base-period top-10% accounts still in the next period's top 10% ÷ base-period top-10% accounts | Accounts active in the base period | Share | Consecutive 12-month periods | `mart.top_spender_persistence`, `mart.customer_value` |
| Top-decile share of next-year spending | Next-12-month spending of the base-period top-10% accounts ÷ next-12-month spending of all base-period accounts | Accounts active in the base period | Share | October snapshot and the 12 months after | `mart.customer_value` |
| Declining high-value account | Base-period top-10% account whose next-12-month spending is below half its base-period spending | Base-period top-10% accounts | Count, share | October snapshot and the 12 months after | `mart.customer_value` |
| Category spending contribution | Category spending ÷ total spending (uncategorized in the denominator) | Valid records | Share | Period stated | `core.fact_category_month` |
| Missing-category rate | Records without a category ÷ valid records | Valid records | Share | Year or month | `meta.dq_missingness_by_month` |

## Categories and panel

| KPI | Definition | Population | Unit | Period | Table |
|---|---|---|---|---|---|
| Panel category | ≥ 100 shoppers in each of 2018–2021 and ≥ 100 shoppers buying in two or more calendar years of the window | Named categories | Category | 2018–2022 | `core.category_panel` |
| Panel spending share | Panel category spending ÷ all valid spending | Valid records | Share | Window | `meta.panel_summary` |
| Eligible category (point in time) | ≥ 100 distinct shoppers in the 12 months ending on the reference date | Named categories | Category | Reference date | `core.category_eligibility` |
| Repeat share (typology) | Shoppers with ≥ 2 category purchase-days ÷ category shoppers | Category shoppers | Share | Up to 2021-10-31 | `core.category_type_metrics` |
| Median gap (typology) | Median days between consecutive category purchase-days, over all gaps (interval-weighted) | Repeat shoppers (≥ 30 per category) | Days | Up to 2021-10-31 | `core.category_type_metrics` |
| Same-product share of repeats | Repeat purchase-days rebuying a product bought earlier in the category ÷ repeat purchase-days with a known product ID | Repeat purchase-days | Share | Up to 2021-10-31 | `core.category_type_metrics` |

## Retention and cycles (Phases 5–6)

| KPI | Definition | Population | Unit | Period | Table |
|---|---|---|---|---|---|
| k-day repeat rate | Index purchase-days followed by another within k days ÷ index purchase-days with ≥ k days of follow-up | Customer or customer-category index purchase-days | Share | k = 30, 60, 90, 180, 365 | `mart.category_repeat_rates` |
| Exact-period retention | Cohort members active in month m ÷ cohort members observable in month m | Category-adoption cohorts (2019+), annual first-observed cohorts | Share | Month since cohort start | `mart.category_cohort_retention` |
| Time to second purchase | Kaplan–Meier median days from the first observed category purchase-day to the next; censored at 2022-10-31 | Category adopters | Days | Window | `mart.time_to_second_purchase`, `mart.kaplan_meier_curve` |
| Recency | Snapshot date − last purchase date | Eligible accounts or relationships | Days | Snapshot | `snap.category_snapshot` |
| Inactive at T | Recency ≥ T | Eligible accounts or relationships | Flag | T = 30–270 days | `mart.inactivity_thresholds` |
| Non-return (12 months) | No purchase in the same category (or anywhere, at account level) in the 12 months after the snapshot | Eligible relationships or accounts | Flag | Snapshot + 12 months | `outcome.category_outcome` |
| Non-return precision / recall | Flagged non-returners ÷ flagged; flagged non-returners ÷ all non-returners | Eligible relationships | Share | Snapshot | `mart.inactivity_thresholds`, `mart.overdue_rules`, `mart.model_volumes` |
| Baseline prevalence / lift | Non-returners ÷ eligible; precision ÷ prevalence | Eligible relationships | Share / ratio | Snapshot | `mart.inactivity_thresholds`, `mart.model_volumes` |
| Active elsewhere | Accounts with an inactive category that made any purchase in the last T days (uncategorized included) ÷ accounts with an inactive category | Category-eligible accounts | Share | Snapshot | `mart.active_elsewhere` |
| Same-product repeat (two versions) | Returners who rebought a product from their history window ÷ returners with complete product IDs; on the first return date, and anywhere in follow-up | Returning inactive relationships | Share | Snapshot + 12 months | `mart.same_product_returns` |

## Seasonality (Phase 7)

| KPI | Definition | Population | Unit | Period | Table |
|---|---|---|---|---|---|
| Raw holiday index | Nov–Dec customer-category purchase-days per calendar day ÷ Jan–Oct purchase-days per calendar day | Category | Ratio | 2018–2021 pooled | `mart.holiday_indices` |
| Panel holiday index | The same ratio pooled over panel categories | Panel categories | Ratio | 2018–2021 pooled | `mart.holiday_summary` |
| Panel-adjusted holiday index | Raw index ÷ panel index (below 1: the category's share falls in the holidays) | Category | Ratio | 2018–2021 pooled | `mart.holiday_indices` |

## Customer value, prediction and economics (Phases 8–11)

| KPI | Definition | Population | Unit | Period | Table |
|---|---|---|---|---|---|
| RFM segment | Recency, frequency (purchase-days) and real monetary value scored on fixed October 2020 cut-offs (A5) | Accounts eligible at the snapshot | Segment | Snapshot | `mart.rfm_segments`, `snap.rfm_scores` |
| Shared-account share | Accounts used by more than one person ÷ accounts answering | Survey participants (or a stated subgroup) | Share | Survey (Nov 2022 – Mar 2023) | `core.dim_customer` |
| Model AUC | Probability that a random returning relationship is scored above a random non-returning one (ties count one half; the same value for the return and non-return directions) | Eligible inactive relationships | Score | 2021 retrospective benchmark (A7) | `mart.model_performance` |
| Paired AUC gain | AUC of one model minus another on the same relationships, with a customer-cluster bootstrap interval (A3) | Eligible inactive relationships | Score difference | 2021 retrospective benchmark | `mart.model_gains` |
| Within-category AUC | Mean of per-category AUCs over categories with 30+ positives and 30+ negatives (R8) | Supported categories | Score | 2021 retrospective benchmark | `mart.model_category_auc`, `mart.model_performance` |
| Top-10% precision (expected across ties) | Positives among the top 10% of a ranking ÷ places, with a tied group at the cut-off counted in proportion (A4) | Ranked relationships or accounts | Share | 2021 retrospective benchmark | `mart.model_performance` |
| Brier score / mean predicted | Mean squared difference between predicted probability and outcome / mean predicted probability, before and after calibration | Eligible inactive relationships | Score / share | 2021 retrospective benchmark | `mart.model_performance`, `mart.model_calibration` |
| Top-k% precision | Non-returners among the top k% ranked ÷ k% of the population (expected precision across ties, A4) | Eligible relationships or accounts | Share | Snapshot | `mart.model_volumes`, `mart.targeting_policy` |
| Population average non-return rate | Non-returners ÷ candidates with no ranking: over candidate relationships, or over accounts as the mean of each account's average across its candidates; shown with a customer-cluster bootstrap interval beside every targeting result | Win-back candidates (inactive 90+ days) | Share | 2021 retrospective benchmark | `mart.targeting_policy` |
| WAPE / bias | Σ\|forecast − actual\| ÷ Σ actual; Σ(forecast − actual) ÷ Σ actual (negative = under-forecast) | Forecast panel category-months | Share | 2020, 2021, Jan–Oct 2022 (and their Nov–Dec and Jan–Oct months) | `mart.forecast_accuracy` |
| MAE | Mean of \|forecast − actual\| | Forecast panel category-months | Purchase-days per category-month | As WAPE | `mart.forecast_accuracy` |
| Labelling-adjusted bias | Bias after rescaling every month a forecast uses to the forecast month's labelled-record share (assumes unlabelled records are spread across categories in proportion to their purchase-days); sensitivity only | Forecast panel category-months | Share | As WAPE | `mart.forecast_accuracy`, `mart.forecast_monthly` |
| Control purchase rate (observed) | Targeted accounts that bought in their selected category within the outcome window (60 days) ÷ targeted accounts; no new intervention | Phase 9 replenishable backtest accounts at each targeting depth | Share | 60 days after the 2021-10-31 snapshot | `mart.economics_control_rates` |
| Average purchase value (observed) | Spending ÷ customer-category purchase-days | Replenishable categories | Dollars per purchase-day (nominal) | 12 months before the 2021 snapshot | `mart.economics_purchase_value` |
| Incremental contribution | N(p_t − p_c)·V·m − N·p_t·r·d − N·c (labelled assumptions; no claimed savings) | Hypothetical campaign | Dollar | Scenario | `mart.economics_scenarios`, `mart.economics_sensitivity` |
| Break-even purchase rate / lift | p_t* = (p_c·V·m + c) ÷ (V·m − r·d), none when V·m ≤ r·d, unreachable above 100%; lift = p_t* − p_c (percentage points) | Hypothetical campaign | Rate / points | Scenario | `mart.economics_break_even` |
| Marketing ROI | Net incremental contribution ÷ (coupon cost + contact cost) | Hypothetical campaign | Ratio | Scenario | `mart.economics_sensitivity` |
| Contribution per randomized customer | Margin on purchases in the outcome window minus redeemed discounts and contact cost, averaged over every randomized account (intent to treat) | Proposed experiment | Dollars per account | Outcome window | `mart.experiment_sizing` (experiment design) |
| Accounts per arm / minimum detectable effect | Two-proportion size with pooled null variance, no continuity correction, rounded up; the smallest lift (or contribution difference) detectable at α and power for a given arm size | Proposed experiment | Accounts / points / dollars | — | `mart.experiment_sizing`, `mart.experiment_detectable_effects` |
