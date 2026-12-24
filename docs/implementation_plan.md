# Implementation plan: Version 1

Approved by the project owner on 2026-12-23, with amendments A1–A11 (Section 2). Scope is defined by [requirements.md](requirements.md). Decisions and validation results are recorded in [progress_and_decisions_log.md](progress_and_decisions_log.md).

## 1. Approved decisions from the specification review

| ID | Decision |
|---|---|
| R1 | **Records dated after collection ended.** The Kaggle copy has records up to 2024-08-15, but collection stopped on 2023-03-20. Before trusting it, compare it row by row with the Harvard files and find out which participants and dates are affected (Phase 1). |
| R2 | **Selection bias.** Participants had to be able to log into their account between November 2022 and March 2023, so every participant still held an account just after the last outcome window. Customer-level return rates are inflated by design. Present customer-level figures as specific to this sample; category-level analysis carries the main findings. |
| R3 | **September snapshots.** The September 30, 2019 snapshot would need a 22-month history starting December 2017, before the data begins. Run the September sensitivity check with the 12-month models only. |
| R4 | **Category types** (amended by A1). One mutually exclusive typology, computed from data up to October 31, 2021, assigned in a fixed order: holiday-seasonal (panel-adjusted holiday index ≥ 1.5), then replenishable (high repeat share, median gap ≤ 90 days, high same-product share of repeats), then infrequent (median gap > 180 days or low repeat share), then other (type names revised in D-039; formerly "seasonal" and "durable"). Cut-offs are proposed in Phase 3, checked for face validity, signed off by the owner and frozen before any 2021 outcome is calculated. |
| R5 | **One category per account.** Each approach picks, for each account, the eligible category it rates most likely to lapse. Accounts are then ranked on that score. The 5/10/20% volumes count accounts for this policy and shopper–category pairs for model comparisons. The baseline is the average non-return rate across each account's eligible categories. Tie handling: see A4. |
| R6 | **Shared-account headline.** Report the share of shared accounts across all eligible accounts and the over-representation ratio, not only the share within the top decile. Note that shared accounts spend more partly because more people use them, and that sharing was asked after October 2021. Check whether Harvard's survey file has 6,325 rows (non-sharers included) or 5,027. |
| R7 | **Headline 1 population.** Use the 4,803 category-eligible accounts for the side-by-side comparison and give the 4,826 customer-level figure alongside. "Active in another category" means any purchase in the last 90 days, including uncategorized purchases. |
| R8 | **Benchmark definitions.** Calculate same-product repeat both on the first return date and anywhere in the follow-up year. A category is "supported" for per-category AUC with at least 30 returners and 30 non-returners. Logistic regression uses fixed settings (L2, C = 1.0) with no tuning. |
| R9 | **Documented shifts.** The 2019 training outcomes run into the pandemic; the 2020 calibration holiday season was a pandemic season; Prime Day 2020 (October 13–14) falls in the last 90 days before the October 2020 snapshot; the October 2022 Prime Early Access sale falls in the last forecast month. These are documented, not corrected. |
| R10 | Plain SQL scripts run from Python. No dbt. |
| R11 | Development stops at every phase check for the owner's go-ahead. |

## 2. Amendments (2026-12-23)

| ID | Amendment | Applied in |
|---|---|---|
| A1 | Category types are mutually exclusive, assigned in the order holiday-seasonal → replenishable → infrequent → other (calendars and ornaments meet both the holiday-seasonal and infrequent rules; names revised in D-039). The same-product share used in the replenishable rule is measured from repeats before November 2021 only; the 14.90% benchmark comes from the outcome year and is not used. | R4, Phase 3, Section 6 |
| A2 | Personal purchase rhythm requires at least 3 purchase-days (2 gaps), matching the 7.15% / 16.65% coverage benchmarks. 4 purchase-days (3 gaps) is a sensitivity check. | Phase 6, Section 6 |
| A3 | The extended-history gain is judged on the paired AUC difference (extended-history minus behavioral-plus-category, on the same 2021 pairs), with a customer-bootstrap interval and a ±0.005 tolerance against the 0.010 benchmark gain. | Phase 9, Section 7 |
| A4 | Rule-based rankings (recency, category repeat rate) are scored by expected precision across ties at the cut-off, which is how the benchmarks were computed. The fixed seed is used only to produce actual account lists. | R5, Phase 9, Section 6 |
| A5 | RFM monetary value is scored in real (CPI-adjusted, October 2022) dollars against fixed October 2020 cut-offs, so inflation alone does not move accounts between segments. | Phase 8, Section 6 |
| A6 | The KPI dictionary is drafted in Phase 3 and finalized in Phase 13. | Phases 3 and 13, Section 9 |
| A7 | The 2021 results were seen while the specification was written. The 2021 test is described everywhere as a retrospective benchmark, not a blind holdout. | Phase 9, Section 6, decisions log |
| A8 | Survey fields: use only account sharing, household size, self-reported shopping frequency, state, age group, income bracket and education. Add age, income and education breakdowns of spending, purchase frequency and category diversity (descriptive, ≥ 30 accounts). Never use them as model features. Every other survey field is excluded, with the reason recorded in the utilization matrix. | Phases 1, 2, 8, 9; Dashboard 5; Section 6 |
| A9 | Extend the spending decomposition one level: spend per purchase-day = units per purchase-day × average spend per unit. Show it for January–October 2021 vs 2022, nominal and real. *Revised:* report each part's own change (percent and log points) and its dollar contribution, not its share of the total change (the nominal total is only −0.20%, so shares would be huge and meaningless). | Phase 4, Sections 5 and 6 |
| A10 | Recompute spending concentration and customer-value results with extreme purchases excluded, and with spending winsorized at the 99th and 99.9th percentiles. Original values remain the basis for reconciliation. | Phases 4 and 8, Section 6 |
| A11 | Add Valentine's Day, Easter, Mother's Day, Father's Day, back-to-school, Halloween and New Year to the retail calendar as date flags, used only to explain monthly patterns. *Revised:* the back-to-school window is August 1 – September 15, so it starts after Prime Day (July 16–17, 2018 and July 15–16, 2019 would otherwise fall inside it). | Phase 7, Section 6 |
| A12 | *Owner, 2026-12-23 (with the D-032 approval):* in category-level analyses every gift-card candidate with a label is counted under the gift-card category, whatever its delivered label; the delivered label stays in the raw and staging layers. Benchmarks are reproduced on the delivered labels first, then the effect is reported (decision D-035). | Phase 3 onward |

Amendments A8–A12 are descriptive only and add no dashboards.

## 3. Phases, dependencies and exit checks

Phases run strictly in order. Each phase ends with a pass/fail entry in the progress log and a stop for the owner's go-ahead.

| # | Phase | Main work | Exit check |
|---|---|---|---|
| 0 | Setup | Python environment, pinned packages, `config.yaml`, `run_pipeline.py`, `.gitignore`, folders, local git, GitHub Actions file, synthetic test data, progress log | Tests pass on synthetic data; the pipeline runs end to end without real data |
| 1 | Get the data | Harvard files (original format), Kaggle copy, FRED CPI; source register (address, version, download date, SHA-256, size, rows, columns); row-by-row Harvard vs Kaggle comparison; records after 2022 and after 2023-03-20; actual column names for the seven approved survey fields | 1,850,717 records and 5,027 participants reproduced or the difference explained; source comparison written up |
| 2 | Data quality and cleaning | Typed staging tables; quarantined records; exact decimal purchase values; flags (repeated rows, gift cards, extreme quantities, abnormal prices); full and de-duplicated versions; all Section 6 investigations; column-use matrix (every excluded survey field listed with its reason); data quality report | Dataset benchmarks reproduced: 1,737,058 records, 5,015 participants, $41,258,953.83, 88,717 missing categories, 776,421 purchase-days, missing-category rates, first-observed counts by year |
| 3 | Core tables and categories | Dimensions; purchase-day tables (customer, category, product); monthly grids; 302-category panel; point-in-time category eligibility function; department mapping (draft for owner review); featured categories; locked category typology; **draft KPI dictionary** | Unique-key and referential tests pass; panel benchmarks reproduced (302 categories, 1,179,823 records, 63.39%); typology frozen and logged before any 2021 outcome exists |
| 4 | Exploratory analysis | Trends; four-factor spending decomposition (active accounts × purchase-days per account × units per purchase-day × average spend per unit), January–October 2021 vs 2022, nominal and real; CPI-adjusted spending in October 2022 dollars; concentration, with extreme-purchase and winsorized sensitivity; top-spender persistence; category coverage (core / other named / uncategorized); pandemic comparisons | Decomposition multiplies back exactly in nominal and real terms, and the factor dollar contributions sum exactly to the total dollar change; −0.20% nominal and −7.94% real reproduced; the inflation adjustment factor shrinks steadily toward 2022 |
| 5 | Retention and purchase cycles | Category-adoption cohorts (primary) and annual first-observed customer cohorts; censoring-aware repeat rates; exact-period and cumulative retention; time to second purchase; Kaplan–Meier curves; customer- and interval-weighted cycles; reactivation; department retention | No unobservable cell shown as zero; Kaplan–Meier estimates match simple counted rates where follow-up is complete |
| 6 | Snapshots and inactivity | Separate history and outcome tables (October 2019–2022; September 2019–2021; 12- and 22-month history); thresholds 30–270 at account and pair level; activity elsewhere; overdue rules 1–7; extended-history descriptive comparison; same-product retention; effect of older missing categories | October 2021 benchmarks reproduced (199,340 / 4,803 / 137,402 / 4,717 / 4,238 / 39,527 / 12,260 / 5,890 of 39,519 / 7.15% and 16.65%); leakage and leap-year tests pass |
| 7 | Seasonality | Monthly, raw, panel and panel-adjusted holiday indices; year-normalized indices; holiday cohorts; retail calendar (verified Prime Day and Prime Early Access dates; Thanksgiving, Black Friday, Cyber Monday, Christmas; explanatory flags for Valentine's Day, Easter, Mother's Day, Father's Day, back-to-school, Halloween, New Year); promotion sensitivity; data for the signature return-probability chart | 1.383, 38, 14, 4.70 and 76 of 84 reproduced; rule-based calendar dates match a tested reference list |
| 8 | Survey, RFM and customer value | Survey join (seven approved fields only); sharing vs household size; self-reported vs observed frequency; age, income and education breakdowns of spending, purchase frequency and category diversity (latest 12 months); brief state-density check; RFM snapshots on fixed real-dollar cut-offs; migration including a lapsed state; value persistence, with extreme-purchase and winsorized sensitivity | 61.95%, 296 of 483 and 64.90% reproduced; every eligible account in exactly one segment; transition rows sum to 100%; every published demographic group has ≥ 30 accounts |
| 9 | Prediction and targeting | Annual and holiday models; train 2019, select on 2020, retrospective benchmark on 2021; refit on 2019+2020; calibration on 2020; customer-cluster bootstrap; within-category AUC; account-sharing audit; targeting policy (5/10/20%, replenishable set, one category per account, four-category benchmark) | Model AUCs within ±0.010; extended-history gain judged on the paired difference (±0.005, bootstrap interval); top-10% precision within ±1.0 point using expected precision across ties; training code refuses 2021 outcomes; a test confirms no survey field is a model feature |
| 10 | Forecasting | Four baselines, rolling one-step-ahead, on categories with ≥ 100 shoppers in both 2018 and 2019; error and bias by period | Blended forecast WAPE of about 15.55% for January–October 2022 reproduced within ±0.5 points |
| 11 | Campaign economics and experiment | Python calculator and Excel workbook with live formulas; profit sensitivity curves; experiment design with power calculations | Python and Excel agree to the cent on test scenarios; break-even formula unit-tested |
| 12 | Dashboard data and Tableau guide | Aggregated marts at every reporting level; small-group and complementary suppression; field definitions, calculated fields, parameters, wireframes, build guide; Excel cross-check sheets | Every export reconciles to DuckDB; no published group under 30 accounts; no customer identifiers |
| 13 | Documentation and portfolio | README, data dictionary, **final KPI dictionary**, methodology, sensitivity report, model and forecast evaluation, memo, recommendations, experiment design, case study, resume bullets, walkthrough script and recording plan | Every public number traces to a pipeline output; automated tests pass |

## 4. Database architecture

One DuckDB file (`database/amazon_analytics.duckdb`, never committed), organized in layers: `raw` → `stg` → `core` → `snap` (history only) / `outcome` (future only) → `model` → `mart`, plus `meta` for run logs. Several Section 7 tables are implemented as a pair (history and outcome) so that future information is physically separate from features.

| Table | Grain | Key |
|---|---|---|
| fact_purchases | Valid source row in the analysis window, with flags | Source row ID |
| dim_customer | Participant (the seven approved survey fields only) | customer_id |
| dim_product | Product identifier; no single category forced on it | product_id |
| dim_category / dim_department | Named category / department | category / department_id |
| dim_date | Calendar day, with retail-calendar flags | date |
| fact_customer_day | Customer × date | (customer_id, date) |
| fact_customer_category_day | Customer × named category × date | (customer_id, category, date) |
| fact_customer_product_day | Customer × product × date | (customer_id, product_id, date) |
| fact_customer_month | Customer × month, zero months filled | (customer_id, month) |
| fact_category_month | Category × month, zero months filled | (category, month) |
| fact_customer_snapshot + outcome | Customer × snapshot date | (customer_id, snapshot_date) |
| fact_category_snapshot + outcome | Customer × category × snapshot date | (customer_id, category, snapshot_date) |
| fact_rfm_snapshot | Customer × scoring date | (customer_id, snapshot_date) |
| fact_cohort_retention | Cohort type × cohort × period (unobservable = NULL) | (cohort_type, cohort, period) |
| fact_model_predictions | Model × snapshot × customer × category | all four |
| fact_forecast | Category × month × method | all three |

Permitted aggregations: spending, units and record counts add across any dimension. Purchase-days add only within their own table's level. Distinct account counts never add across categories, departments or periods; they are calculated separately for each reporting level.

## 5. Core KPI definitions

The full KPI dictionary (population, unit of analysis, period and denominator for every metric) is drafted in Phase 3 and finalized in Phase 13.

| KPI | Definition |
|---|---|
| Active accounts | Distinct accounts with at least one valid purchase in the period |
| Observed spending (nominal / real) | Σ unit price × quantity; real = monthly spending × CPI(Oct 2022) ÷ CPI(month) |
| Purchase frequency / spend per purchase-day | Purchase-days ÷ active accounts / spending ÷ purchase-days |
| Units per purchase-day / average spend per unit | Units ÷ purchase-days / spending ÷ units (unit-weighted, so the decomposition is exact; mixes price and product mix, D-041) |
| Category diversity | Distinct named categories per active account |
| Top-decile share / persistence | Spending of the top 10% ÷ total / share of the base-period top 10% still in the next period's top 10% |
| k-day repeat rate | Next purchase-day within k days of the index purchase ÷ those with at least k days of follow-up |
| Exact-period retention | Cohort members active in month m ÷ cohort members observable in month m |
| Recency / inactive at T | Snapshot date − last purchase date (days) / recency ≥ T |
| Non-return (12 months) | No purchase in the same category (or anywhere, at account level) in the 12 calendar months after the snapshot |
| Non-return precision / recall | Flagged non-returners ÷ flagged / flagged non-returners ÷ all non-returners |
| Baseline prevalence / lift | Non-returners ÷ eligible / precision ÷ prevalence |
| Active elsewhere | Account with an inactive category that made any purchase in the last T days |
| Holiday index (raw / panel / adjusted) | Nov–Dec purchase-days per calendar day ÷ Jan–Oct purchase-days per calendar day, 2018–2021 pooled; panel = pooled over panel categories; adjusted = raw ÷ panel |
| Same-product repeat (two versions) | Returners who rebought a product from their history window ÷ returners with complete product identifiers; on the first return date, and anywhere in follow-up |
| WAPE / bias | Σ\|actual − forecast\| ÷ Σ actual / Σ(forecast − actual) ÷ Σ actual |
| Incremental contribution | N(p_t − p_c)·V·m − N·p_t·r·d − N·c |
| Break-even purchase rate | p_t = (p_c·V·m + c) ÷ (V·m − r·d) |

N = customers targeted; p_c, p_t = purchase rates without and with the campaign; V = average purchase value; m = contribution margin; r = coupon redemption rate; d = discount; c = contact cost per customer.

## 6. Analytical methods

- **Time windows.** Purchase-day grain throughout. "12 months" means 12 calendar months (for example, November 1, 2020 to October 31, 2021). Fixed horizons (30, 60, 90, 180, 365 days) count exact days after the index date. February 29 counts as an ordinary day; a 12-calendar-month window containing it has 366 days.
- **Censoring.** Cells without follow-up are NULL, never zero. Nothing before 2018 is observed, so anything first seen in 2018 is "first observed", not new. Category-adoption cohorts start in 2019, with 2018 as look-back.
- **Kaplan–Meier.** Index = first observed purchase-day in a category; event = next purchase-day in the same category; censoring at October 31, 2022.
- **Overdue rules.** Purchase gaps use only data before the snapshot. A customer's own rhythm is used with at least 3 purchase-days (2 gaps) in the 22-month history window, and the rhythm is estimated from that same window (A2, D-014; 4 purchase-days as sensitivity); otherwise the category rhythm (at least 30 repeat shoppers); otherwise the overall benchmark. Coverage is reported for 12- and 22-month windows. The September 30, 2019 snapshot cannot have 22 months of history, so rule 6 uses its 12-month window there. Calibrated category thresholds are chosen from the 30–270 grid using 2019 and 2020, falling back to department level for small categories, then evaluated on 2021.
- **Category typology (A1).** Computed from data up to October 31, 2021; assigned in the order holiday-seasonal → replenishable → infrequent → other (names: D-039); same-product share measured from repeats before November 2021 only; gap = median over all gaps, with the per-shopper median as a sensitivity check; frozen 2026-12-23 before any 2021 outcome was calculated (D-037).
- **Seasonality.** Indices use per-calendar-day rates; year-normalized indices are computed per year and averaged across 2018–2021.
- **RFM (A5).** Recency from last purchase, frequency from distinct purchase-days, monetary value in real October 2022 dollars. Fixed cut-offs from the October 2020 snapshot. Tied values always receive the same score. Segments are assigned in a documented priority order. Migration matrices include a lapsed / no-longer-eligible state.
- **Models.** Logistic regression (L2, C = 1.0). Skewed counts and amounts are log1p-transformed and standardized using training data only. Calibration is fitted on 2020 predictions from the 2019 model and checked on 2021, with the transfer to any refitted model documented. Confidence intervals come from 2,000 customer-cluster bootstrap resamples. The 2021 evaluation is a retrospective benchmark, not a blind holdout (A7).
- **Ties (A4).** Rule-based rankings are scored by expected precision across ties at the cut-off: when the cut-off falls inside a tied group, that group contributes its share of positives in proportion to the places it fills. The fixed seed is used only to produce concrete account lists.
- **Extended history (A3).** The gain is the paired AUC difference on the same 2021 pairs, with a customer-cluster bootstrap interval.
- **Spending decomposition (A9).** Spending = active accounts × purchase-days per account × units per purchase-day × average spend per unit. Average spend per unit is spending ÷ units (unit-weighted, not the mean of listed prices), so the identity is exact. For the January–October 2021 → 2022 change, each factor is reported with its own change (percent and log points) and its dollar contribution, never as a share of the total change. Dollar contributions use the additive log-mean (LMDI) form: contribution of factor i = L(S₂₀₂₂, S₂₀₂₁) × ln(fᵢ,₂₀₂₂ ÷ fᵢ,₂₀₂₁), where L(a, b) = (a − b) ÷ (ln a − ln b) and L(a, a) = a. The contributions sum exactly to the total dollar change, do not depend on factor order, and stay well defined when the total change is near zero. In real terms only the price factor changes.
- **Outlier sensitivity (A10).** Original values stay the primary results and the basis for reconciliation. Spending concentration (Phase 4) and customer-value results (Phase 8) are recomputed (1) excluding records flagged in Phase 2 as extreme quantities or abnormal prices, and (2) with record-level purchase value winsorized at the 99th and 99.9th percentiles. The percentiles are computed in real October 2022 dollars over all valid records in the analysis window, so one cap applies across years.
- **Survey fields (A8).** Only seven fields are loaded beyond the key: account sharing, household size, self-reported shopping frequency, state, age group, income bracket and education. They are used for description and the model audit only, never as model features (enforced by a test). The survey was answered between November 2022 and March 2023, so survey-to-behavior breakdowns use the latest 12 months (November 2021 – October 2022). Groups under 30 accounts are suppressed. Each breakdown notes that the sample under-represents people aged 55 and over (arXiv 2404.13172). The state-density grouping uses self-reported state, not shipping state.
- **Retail calendar (A11).** Rule-based dates are computed in code and tested against a reference list: Easter, Mother's Day (second Sunday of May), Father's Day (third Sunday of June), Thanksgiving (fourth Thursday of November), Black Friday and Cyber Monday. Fixed dates: New Year's Day, Valentine's Day, Halloween and Christmas. Back-to-school has no official date and is flagged as a labeled window convention (August 1 – September 15), starting after Prime Day so July promotional spikes are not credited to back-to-school. Prime Day and Prime Early Access dates are verified against sources before use. The A11 flags only explain monthly patterns; they are never model features or the basis for attributing demand to an event. Easter falls in April in every analysis year (2018–2022), so it never moves between months.
- **Forecasting (D-053).** Monthly customer-category purchase-days on a complete grid of the panel categories (at least 100 distinct shoppers in each of 2018 and 2019, so eligibility uses no evaluation-period data). Four baselines with no fitted parameters, each a rolling one-step-ahead forecast: previous month, previous-year month, trailing 3-month mean, and their equal-weighted blend (previous-year month and moving average). WAPE, MAE and bias for 2020, 2021 and January–October 2022, each with its November–December and comparable January–October months, by month and by frozen category type. A labelling sensitivity rescales the forecasts for the rising share of labelled records. A method per category type is chosen on 2021 and judged on January–October 2022; winners picked on the test period itself are description only (D-054).
- **Campaign economics (D-055).** Observed inputs, with no new intervention: the control purchase rate is the share of accounts selected at each targeting depth (5/10/20%, plus 50% and 100%) in the Phase 9 replenishable backtest that bought in their selected category within the experiment's 60-day outcome window; the purchase value is spending per category purchase-day. Margin, contact cost, discount, redemption and treatment effect are labelled assumptions. The Python calculator and an Excel workbook with live formulas must agree to the cent (Excel recalculates the workbook through COM).
- **Experiment (D-056).** Arms A (business as usual), B (reminder) and C (reminder with discount); primary comparison C vs B on contribution per randomized customer, intent to treat. Two-proportion sample sizes for conversion (pooled null variance, no continuity correction, rounded up); contribution variance from observed spending under labelled margin assumptions; minimum detectable effects for given arm sizes; Holm correction for the secondary comparisons.

## 7. Validation criteria

- Counts and totals: exact match expected; any difference is investigated and documented (source version, definitions, ties).
- Percentages: match to the stated precision.
- Model AUC: ±0.010. Extended-history gain: paired difference within ±0.005 of 0.010, reported with its bootstrap interval. Precision: ±1.0 point. WAPE: ±0.5 points.
- Benchmarks live only in `tests/benchmarks.yaml` and are compared after a run. Pipeline code never reads them (enforced by a test).
- Automated tests cover every Section 24 check using synthetic fixtures, so GitHub Actions never needs the real dataset.

## 8. Dashboard architecture

| Page | Main views | Interactivity |
|---|---|---|
| 1 Executive Overview | KPI tiles (nominal and real), monthly trend, 2021→2022 spending decomposition, department contribution, concentration curve, findings panel | Date, department |
| 2 Retention and Purchase Cycles | Category-adoption cohort heatmap (blank ≠ zero), repeat-rate curves, Kaplan–Meier curves, purchase-cycle distributions, annual customer cohorts | Category, department, horizon |
| 3 Churn and Inactivity Diagnostics | Account vs pair flags, precision, recall, prevalence, lift, active elsewhere, overdue-rule comparison, same-product returns | Threshold parameter 30–270, category type |
| 4 Seasonality and Demand Planning | Month × category heatmap, raw vs adjusted holiday indices, cycle vs seasonality scatter, holiday cohorts, signature return curve with the calendar curve beside the type curves (owner, Phase 8 approval; D-050), forecast comparison | Category, department, year |
| 5 Customer Segmentation and Value | RFM mix, migration matrix with lapsed state, value persistence, top decile by account sharing, declining high-value accounts, spending / purchase frequency / category diversity by age, income and education (≥ 30 accounts per group) | Snapshot, segment, demographic dimension |
| 6 Predictive Targeting and Campaign Economics | Model comparison, lift by decile, precision at 5/10/20% (all vs replenishable), calibration, sharing audit, financial simulator and profit sensitivity | Volume, simulator parameters |
| Methodology and Data Quality | Lineage, raw vs analyzed counts, data quality summary, limitations, suppression rule | — |

Only aggregates are published. Groups under 30 accounts are suppressed, with complementary suppression where a hidden cell could be derived. Distinct counts are precomputed for each reporting level. The exports, field rules and publishing workflow are in [tableau_build_guide.md](tableau_build_guide.md) (D-058): work stays local (.twbx) until the owner approves publishing.

## 9. Deliverables by phase

| Phase | Deliverables |
|---|---|
| 0 | Environment, configuration, pipeline entry point, GitHub Actions workflow, progress log |
| 1 | Source register and source comparison |
| 2 | Data quality report, column-level utilization matrix |
| 3 | Data dictionary, department mapping, category typology, draft KPI dictionary |
| 4–10 | SQL scripts, `src/` modules, analytical outputs, model evaluation, forecast evaluation |
| 11 | Financial scenario calculator, Excel workbook, experiment design |
| 12 | Dashboard exports and Tableau build guide (the owner builds the dashboards) |
| 13 | Final KPI dictionary, methodology, sensitivity report, README, executive memo, recommendations, case study, resume bullets, walkthrough script and recording plan |

## 10. Effort estimates

| Phases | Build and review (hours) |
|---|---|
| 0–1 Setup and data | 4–7 |
| 2–3 Data quality and core tables | 12–16 |
| 4–5 Exploration and retention | 11–14 |
| 6 Snapshots and inactivity | 9–12 |
| 7–8 Seasonality, survey, RFM | 12–17 |
| 9 Prediction and targeting | 9–12 |
| 10–11 Forecasting and economics | 7–10 |
| 12–13 Exports and documentation | 13–17 |
| **Subtotal** | **77–105** |
| Owner's own work: mapping review, Tableau build, recording | 18–30 |
| **Total** | **≈ 95–135** |

Amendments A8–A11 add about 3–4 hours (Phases 4, 7 and 8).

## 11. External dependencies

- Harvard Dataverse was down on 2026-12-23 (service outage; reduced capacity over the winter break once restored). Meanwhile the Kaggle copy is the provisional analysis source and Phase 1 is closed provisionally (decision D-031). When Harvard returns, the owner downloads the files in a browser into `data/raw/`, the pipeline records their hashes and compares them row by row with the Kaggle copy, and any phase affected by a difference is rerun. Downloads must use the original file format, not Dataverse's converted `.tab` files.
- The Kaggle copy needs a Kaggle API key or a manual download; it is required for `us_state_density_tiers.csv` and the source comparison.
- Tableau Public (free desktop app) must be installed by the owner, who builds the dashboards from the delivered exports and guide.
- Creating the GitHub repository and pushing count as publishing and wait for the owner's approval; GitHub Actions cannot run until then.
