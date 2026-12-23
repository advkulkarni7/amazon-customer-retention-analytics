# Amazon Customer Retention, Churn and Seasonality Analytics

> Version 1 specification, as supplied by the project owner on 2026-12-23. This file is the source of truth for scope. Do not edit it without the owner's approval.

We are building a professional, recruiter-facing, end-to-end data analyst portfolio project.

This message is the complete and final Version 1 specification. Do not expand the scope without identifying a genuine analytical or technical requirement.

## 1. Project objective

The central business question is:

How can an e-commerce retailer distinguish customers who are genuinely disengaging from customers who are following normal purchasing cycles, seasonal behavior or one-time purchasing patterns?

Investigate a hypothetical 90-day customer inactivity policy. It is a case-study assumption, not a known Amazon policy. Evaluate where it works, where it fails, whether alternative rules improve performance, and how a retailer could design a better retention strategy.

The project must distinguish between:

- Overall customer inactivity.
- Category-level inactivity.
- Exact product inactivity.
- Observed non-return.
- Subsequent reactivation.
- Seasonal purchasing.
- Permanent churn, which remains unobserved.

Focus actionable churn recommendations primarily on replenishable product categories. Use durable and seasonal categories to demonstrate the limitations of universal inactivity rules.

Planned headline findings. Treat these as hypotheses and present them only after the pipeline reproduces them:

1. A 90-day category-level inactivity rule flags about 98% of shoppers, and about 90% of those shoppers bought in another category during the same 90 days. About 90% of all eligible shoppers were active overall, so present this as evidence of how broadly the rule fires. A customer-level 90-day rule flags only about 10% of shoppers.
2. Seasonal purchasing changes how customer retention should be interpreted.
3. Shared accounts make up a large share of the highest-value accounts.
4. Among lapsed relationships with only one recent purchase, those with older category purchase history return about twice as often. This is mainly a descriptive finding; the predictive gain is small.
5. What returning customers actually rebuy (the same product or a different product in the category), and how that shapes a proposed test of product reminders versus category recommendations.

## 2. Technology stack

Use:

- SQL
- DuckDB
- Python
- Pandas
- NumPy
- SciPy
- Scikit-learn
- Statsmodels where useful
- Lifelines for survival analysis
- Tableau Public
- Excel
- Pytest
- GitHub Actions

dbt-duckdb is optional.

The development machine is a Windows laptop. Keep the project practical to run locally.

Do not introduce unnecessary cloud infrastructure, distributed computing or additional BI platforms. Tableau Public is the selected visualization platform.

## 3. Data sources

- Primary canonical dataset: https://doi.org/10.7910/DVN/YGLYDY
- Alternative source: https://www.kaggle.com/datasets/adarshmajhi/harvard-open-e-commerce-1-0
- Direct mirror: https://api.kaggle.com/v1/datasets/download/adarshmajhi/harvard-open-e-commerce-1-0
- Research website: https://aberke.github.io/amazon-study/
- Original research paper: https://www.nature.com/articles/s41597-024-03329-6
- Follow-up research: https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0336571
- Inflation data: https://fred.stlouisfed.org/series/CPIAUCNS (monthly U.S. CPI-U, All Items, not seasonally adjusted)

Use these source files where available:

- amazon-purchases.csv
- survey.csv
- fields.csv
- us_state_density_tiers.csv

The geographic classification file is supplementary and comes from the Kaggle mirror.

Treat Harvard Dataverse as canonical. Document source versions, download dates, file hashes, schemas and differences between sources. Do not assume the Kaggle and Harvard files are identical without verification.

Do not create synthetic analytical data. Synthetic records are permitted only for automated tests.

## 4. Project architecture

Establish:

- README.md
- a local development-rules file
- requirements.txt
- config.yaml
- run_pipeline.py
- .gitignore
- data/raw/
- data/processed/
- data/reference/
- data/public_exports/
- database/
- sql/
- src/
- notebooks/
- dashboards/
- reports/
- docs/
- tests/
- .github/workflows/

Store this specification in docs/requirements.md.

Store the permanent development rules from Section 28 in a local development-rules file, with pointers to docs/requirements.md and the progress and decisions log.

Never commit raw customer information, survey responses, customer-level predictions, detailed purchase histories or local database files.

Build a reproducible pipeline that runs from a single entry point.

## 5. Data utilization audit

Create a column-level utilization matrix covering all available datasets. Document:

- Dataset.
- Original variable.
- Business meaning.
- Data type.
- Missingness.
- Transformations.
- Analytical purpose.
- Derived features.
- Dashboard usage.
- Exclusion reason.
- Privacy considerations.
- Historical availability.
- Potential leakage.

Use every relevant field where analytically justified. Explicitly document unused variables.

Exclude unnecessary sensitive demographic, health and personal information.

Do not force every variable into predictive models.

## 6. Data cleaning and validation

Use January 1, 2018 through October 31, 2022 as the main observation period. Preserve raw source files. Investigate records outside the analytical period.

Calculate merchandise purchase value using exact decimal arithmetic: unit price multiplied by quantity.

The source lacks a reliable unique order identifier. Construct distinct:

- Customer purchase-days.
- Customer-category purchase-days.
- Customer-product purchase-days.

Retain missing-category records in customer-level and overall spending analysis. Exclude them from named category calculations.

Flag repeated source rows, gift card candidates, extreme quantities and abnormal prices. Maintain an all-valid-records version and a deduplicated sensitivity version. Do not automatically remove repeated observations.

Investigate:

- Missing categories by month and year.
- Missing categories alongside missing titles.
- Product IDs associated with multiple categories.
- Within-shopper product label consistency.
- Historical changes in metadata completeness.
- Unmatched survey participants.
- Category coverage changes.
- Participants with no observed 2018 purchases. Compare them with the original study's eligibility criteria and document the likely explanation.

Run sensitivity checks on how historical missingness affects category eligibility and features built from older time windows.

Avoid speculative category imputation. Keep category on the purchase fact table. Do not force a single historical category onto every product identifier.

## 7. Analytical data model

Build documented analytical tables including:

- fact_purchases
- dim_customer
- dim_product
- dim_category
- dim_department
- dim_date
- fact_customer_day
- fact_customer_category_day
- fact_customer_product_day
- fact_customer_month
- fact_category_month
- fact_customer_snapshot
- fact_category_snapshot
- fact_rfm_snapshot
- fact_cohort_retention
- fact_model_predictions
- fact_forecast

Document the grain, primary keys, relationships and permitted aggregations of every table.

## 8. Category coverage

Use all valid purchases for overall analysis. Analyze all named categories for spending contribution, purchasing volume and concentration.

Create a retrospective longitudinal category panel using these conditions:

- At least 100 distinct shoppers in each of 2018, 2019, 2020 and 2021.
- At least 100 shoppers purchasing from the category in two or more calendar years.

Expected retrospective panel size is approximately 302 categories.

Create a reviewed department mapping. Identify 10–15 featured categories covering replenishment, durable goods, gifting and seasonality.

Report financial coverage for core categories, remaining named categories and uncategorized purchases.

For forecasting and predictive modeling, calculate category eligibility using only information available at each historical reference date. Never use future category information to determine historical model eligibility.

## 9. Exploratory business analysis

Calculate:

- Monthly and annual purchasing trends.
- Active accounts.
- Purchase-days.
- Observed spending.
- Spending per active account.
- Spending per purchase-day.
- Purchasing frequency.
- Category diversity.
- Spending concentration.
- Top-spender persistence.
- Comparable year-over-year purchasing changes.
- Nominal and inflation-adjusted spending.
- Category spending contribution.

Decompose spending into active customers × purchase-days per customer × spending per purchase-day.

Compare January–October periods when including 2022.

Deflate monthly spending using the CPI-U series and express real spending in constant October 2022 dollars. Recompute every inflation-adjusted figure from source data; do not reuse previously supplied CPI tables. Document CPI limitations: general CPI does not measure changes in Amazon product prices.

Include descriptive pandemic-era comparisons using comparable historical periods. Avoid unsupported causal explanations.

## 10. Customer and category retention

Use category-adoption cohorts as the primary cohort retention analysis. Use annual first-observed customer cohorts as supplementary analysis where sample size permits.

Do not publish insufficiently supported monthly customer cohorts. Do not equate a first observed purchase with actual customer acquisition.

Calculate:

- 30, 60, 90, 180 and 365-day repeat rates.
- Exact-period monthly retention.
- Cumulative repeat purchasing.
- Time to second purchase.
- Category retention.
- Department retention.
- Reactivation.
- Historical purchase intervals.

Account for left and right censoring. Never treat unavailable follow-up as zero retention.

Implement Kaplan–Meier time-to-repurchase curves for selected categories. Use a clearly defined index purchase and event, and document censoring assumptions.

Calculate both customer-weighted and interval-weighted purchase cycle statistics.

## 11. Exact product retention

Use ASIN/ISBN product identifiers. For eligible inactive category relationships that subsequently return, distinguish:

- Repurchase of an identical product.
- Repurchase of the category using different products.
- Mixed exact-product and different-product purchasing.
- Product identifiers unavailable for comparison.

Evaluate product overlap between historical and future purchase windows. Calculate separate measures for an exact product on the first return date and any exact-product repeat during follow-up.

Document differences caused by packaging, sizes, flavors, editions and replacement listings, and treat exact-product repeat rates as a lower bound on product loyalty. Avoid equating a different product identifier with customer dissatisfaction.

Use the findings to propose tests of exact-product reminders versus broader category recommendations. Do not claim which recommendation works better without experimental evidence.

## 12. Historical inactivity snapshots

Use reference dates of October 31 in 2019, 2020, 2021 and 2022. Use September 30 snapshots as a sensitivity check.

For the primary annual prediction framework, use trailing twelve-calendar-month features and subsequent twelve-calendar-month outcomes. Use exact-day horizons separately where explicitly calculating 30, 60, 90, 180 or 365-day repeat rates. Document leap-year treatment.

The October 31, 2022 snapshot is scoring-only for outcomes that cannot yet be observed.

Customer eligibility requires at least one purchase during the trailing twelve-month window.

Category eligibility requires at least one purchase from the category in that window and at least 100 distinct category shoppers in that window.

Evaluate inactivity thresholds of 30, 60, 90, 120, 180 and 270 days. Define inactivity as recency greater than or equal to the threshold.

Calculate:

- Eligible customers and relationships.
- Flagged customers and relationships.
- Customer-level inactivity.
- Category-level inactivity.
- Activity in other categories.
- Subsequent return rates.
- Non-return precision.
- Non-return recall.
- Baseline outcome prevalence.
- Lift over baseline.

Always distinguish individual accounts from shopper-category observations, and report account-level figures alongside relationship-level figures.

## 13. Purchase cycle and overdue rules

Implement and compare:

1. Fixed 90-day inactivity rule.
2. Alternative fixed thresholds.
3. Category median interval rule.
4. Category 75th percentile interval rule.
5. Category-adjusted relative inactivity score.
6. Customer-specific overdue score.
7. Historically calibrated category thresholds.

Calculate all category purchasing intervals from information available before the prediction date.

Require adequate historical observations before using personalized customer intervals. Use the fallback hierarchy: individual purchase rhythm, then category purchase rhythm, then overall historical benchmark.

Estimate improved category thresholds using historical training and validation data, and evaluate them on a later historical period.

Preserve failed approaches and explain why they may underperform. Do not assume adjusted thresholds must improve predictive performance.

## 14. Extended purchasing history

Compare twelve-month historical features with extended twenty-two-month historical features. The additional ten-month window must immediately precede the original twelve-month feature window. Use comparable historical coverage across snapshots.

For descriptive analysis, calculate:

- Earlier category purchase-days.
- Earlier category spending.
- Previous category purchase indicator.
- Historical purchase consistency.
- Previous purchasing years.
- Previously inactive and reactivated status.
- Eligibility for personalized purchase cycles.

Compare relationships with one recent purchase-day that have earlier category history against those without earlier observed category history.

The benchmark extended-history model uses only the two features listed in Section 18. Evaluate any other extended-history measures as a separate feature group.

Older windows have more missing categories (about 11% of January–October 2018 records versus about 6% of January–October 2020 records). The earlier window is therefore less complete for the 2019 training snapshot than for the 2021 evaluation snapshot. Include this in the missingness sensitivity analysis.

Evaluate the incremental predictive contribution of extended history.

## 15. Seasonality

Use complete years 2018–2021 for the main annual seasonality analysis. Define November and December as the primary holiday period.

Calculate:

- Monthly purchasing indices.
- Daily-normalized demand.
- Raw holiday demand index.
- Overall panel holiday demand index.
- Panel-adjusted holiday demand index.
- Year-normalized seasonal indices.
- Peak and off-peak months.
- Holiday purchasing concentration.
- Same-season retention.
- Seasonal reactivation.

Calculate the panel-adjusted holiday index as the category holiday index divided by the overall panel holiday index.

Distinguish absolute demand growth from relative category outperformance. A panel-adjusted index below 1 means the category's share falls during the holidays, even if its absolute purchasing rises.

Create holiday cohorts using each shopper's first observed holiday category purchase from 2018–2020. Measure returns during:

- January–February of the next year.
- January–October of the next year.
- November–December of the next year.
- November–December following no intervening January–October category purchase.

Include a year-specific retail calendar. Verify every date against Amazon press releases or other reliable sources before use:

- Prime Day: July 16–17, 2018; July 15–16, 2019; October 13–14, 2020; June 21–22, 2021; July 12–13, 2022.
- Prime Early Access Sale: October 11–12, 2022.
- Thanksgiving, Black Friday, Cyber Monday and Christmas for each year.

Conduct sensitivity analysis around major promotional periods.

Create a signature visualization showing subsequent category return probability by days since last purchase and category type.

Do not force an expected seasonal pattern if the observed data does not support it.

## 16. Survey and account composition

Join survey responses using Survey ResponseID.

Analyze:

- Individual versus shared Amazon accounts.
- Household size.
- Self-reported shopping frequency.
- Observed purchasing frequency.
- Spending distribution.
- Category diversity.
- High-value account concentration.
- RFM segment composition.
- Historical model performance by account type.

Use account sharing as descriptive context and a retrospective model audit. Keep direct survey-to-behavior comparisons focused on the latest twelve months. Do not use retrospectively collected survey information as historical model predictors.

Distinguish household size from account sharing. Avoid unsupported demographic targeting.

Evaluate state-density group differences briefly. Document that shipping state is not a reliable measure of permanent residence. Defer detailed geographic analysis.

## 17. RFM and customer value

Construct RFM using recency from the last purchase, frequency from distinct purchase-days, and monetary value from observed spending.

Use documented percentile boundaries with consistent tie handling. Create mutually exclusive primary segments.

Calculate historical RFM snapshots and segment migration. Include an explicit lapsed or no-longer-eligible destination state so inactive customers do not disappear from transition matrices.

Analyze:

- Historical customer spending.
- Subsequent twelve-month spending.
- Top spending decile persistence.
- Spending concentration.
- Declining high-value customers.
- Account-sharing composition.

Avoid claims of true lifetime profitability.

## 18. Predictive modeling

Implement two prediction objectives:

- A. Annual category return.
- B. Upcoming November–December category return.

Train and evaluate the primary win-back models only on relationships already inactive for at least 90 days at the reference date. The benchmark AUCs in Section 25 were produced this way. Keep a model trained and evaluated on all eligible relationships as methodological context only.

Compare the following models:

- Recency-only baseline.
- Historical category repeat-rate baseline.
- Customer behavioral logistic regression.
- Behavioral and category logistic regression.
- Extended-history logistic regression.
- Seasonal logistic regression for holiday prediction.

The historical category baseline uses the fraction of eligible historical shoppers purchasing on at least two distinct category purchase-days.

Behavioral features:

- Category recency.
- Category purchase-days.
- Historical category spending.
- Overall customer recency.
- Overall customer purchase-days.
- Historical active category months.

Category features:

- Category shopper count.
- Average category purchasing frequency.
- Historical category repeat share.

Extended-history features (these two define the benchmark extended-history model):

- Earlier ten-month purchase-days.
- Earlier ten-month spending.

Seasonal features:

- Previous holiday purchase-days.
- Previous holiday purchase indicator.
- Holiday-only purchasing indicator.
- Historical category holiday purchasing share.

Apply documented transformations and standardization fitted exclusively on training data. Use an interpretable logistic regression baseline.

Use the 2019 snapshot for training, 2020 for validation and 2021 for retrospective out-of-time assessment. Where appropriate, refit selected models on 2019 and 2020 before evaluating 2021.

For probability calibration, use genuinely out-of-time predictions from 2020. Keep 2021 outcomes outside model fitting, calibration and threshold selection. Document whether a calibration mapping is applied to a frozen model or transferred to a refitted model.

Evaluate:

- ROC-AUC.
- Average precision.
- Precision and recall.
- Brier score.
- Calibration.
- Lift.
- Top-decile performance.
- Within-category AUC.
- Customer-level targeting performance.
- Performance by account sharing.

Report within-category performance for sufficiently supported categories and document eligibility. Use customer-cluster bootstrap confidence intervals.

## 19. Marketing targeting policy

Separate predictive discrimination from an operational marketing policy.

For win-back comparisons:

- Restrict the candidate population before ranking.
- Require at least 90 days of category inactivity.
- Use comparable eligibility across approaches.
- Evaluate fixed marketing volumes: top 5%, 10% and 20% where feasible.
- Evaluate replenishable categories separately.
- Limit campaigns to one category recommendation per account.
- Document deterministic or randomized tie handling.
- Report the population's average non-return rate and customer-cluster bootstrap confidence intervals for every comparison.

Define replenishable categories with a documented rule computed only from data available before the 2021 evaluation snapshot (for example, historical repeat-purchase share and median repurchase interval). Fix the rule before examining 2021 outcomes.

Reproduce the preliminary four-category test (pet food, coffee, nutritional supplements and skin moisturizer; one category per account; 500 accounts) as a benchmark, then repeat it on the rule-based replenishable set. With 500 accounts, differences of a few percentage points may be noise.

Do not advertise earlier unrestricted model precision improvements as validated win-back results.

Explain that customers most likely to stop purchasing may also be difficult to influence. High predicted return probability does not establish incremental campaign responsiveness.

## 20. Forecasting

Limit forecasting to four baseline methods:

- Previous month.
- Previous-year corresponding month.
- Trailing three-month moving average.
- Equal-weighted blend of the seasonal and moving-average forecasts.

Use monthly shopper-category purchase-days. Require at least 100 distinct category shoppers in both 2018 and 2019 for the initial forecast panel. Create complete category-month grids. Use rolling one-step-ahead historical forecasts.

Evaluate WAPE, MAE, forecast bias, monthly errors and holiday-period performance. Report results separately for 2020, 2021 and January–October 2022.

Do not claim that panel forecasts represent Amazon-wide demand.

## 21. Financial scenario analysis

Build a configurable scenario simulator covering contact cost, average purchase value, contribution margin, discount amount, redemption probability, baseline purchase probability, assumed incremental treatment effect and targeting capacity.

Calculate:

- Expected incremental purchases.
- Expected incremental spending.
- Coupon expenditure.
- Contact expenditure.
- Incremental contribution.
- Break-even purchase probability.
- Break-even incremental lift.
- Marketing ROI.

Create a profit sensitivity curve across targeting capacity and assumed treatment effects.

Keep all unobserved marketing, margin and causal assumptions clearly labeled. Do not present simulated financial impacts as realized savings.

## 22. Experiment design

Design a proposed customer-level randomized test:

- Group A: business-as-usual control.
- Group B: personalized reminder without a discount.
- Group C: personalized reminder with a discount.

Primary comparison: Group C versus Group B.

Primary outcome: incremental contribution per randomized customer.

Include:

- Eligibility.
- One selected category per account.
- Randomization.
- Stratification.
- Treatment timing.
- Contact suppression.
- Sample size.
- Statistical power.
- Minimum detectable effect.
- Intent-to-treat analysis.
- Multiple-testing controls.
- Conversion and purchasing outcomes.
- Customer experience guardrails.
- Longer-term purchasing effects.

Do not fabricate experimental outcomes.

## 23. Tableau dashboards

Create exactly six primary dashboards:

1. Executive Overview.
2. Customer Retention and Purchase Cycles.
3. Churn and Inactivity Diagnostics.
4. Seasonality and Demand Planning.
5. Customer Segmentation and Value.
6. Predictive Targeting and Campaign Economics, including the financial simulator.

Add a supporting methodology and data quality page.

Prepare validated aggregate exports, field definitions, calculated fields, parameter logic, filters, navigation, tooltips and dashboard construction instructions.

Include:

- Interactive inactivity thresholds.
- Category and department filters.
- Retention heatmaps.
- Purchase-cycle distributions.
- Kaplan–Meier visualization.
- Category cycle versus seasonality scatter plot.
- Seasonal demand heatmap.
- RFM migration.
- Model comparison.
- Forecast comparison.
- Financial sensitivity analysis.

Use a professional design with navy, white, slate, teal and selective orange accents.

Do not publish customer-level records. Use a minimum public reporting threshold of 30 distinct accounts per published analytical group, and apply complementary suppression where necessary. Never sum preaggregated distinct-customer counts across overlapping categories.

If Tableau is unavailable locally, prepare complete validated exports and construction specifications without claiming a workbook has been created.

## 24. Validation and sensitivity

Create automated checks for:

- Source schemas and row counts.
- Historical coverage.
- Purchase value reconciliation.
- Unique table keys.
- Referential integrity.
- Missing values.
- Duplicate candidates.
- Product-category consistency.
- Cohort eligibility.
- Right censoring.
- Snapshot boundaries.
- Leap years.
- Historical feature availability.
- Model leakage.
- Training and evaluation separation.
- Dashboard reconciliation.

Conduct sensitivity analysis covering:

- Including and excluding gift cards.
- Repeated row treatment.
- Historical category missingness, including its effect on extended-history features.
- Alternative category eligibility thresholds.
- Alternative inactivity thresholds.
- September versus October snapshots.
- Extended historical windows.
- Customer-weighted versus interval-weighted metrics.
- Overall versus replenishable category populations.
- Shared versus individual accounts.

Use synthetic fixtures for automated testing. Configure GitHub Actions to run tests without requiring access to the real customer dataset.

## 25. Reproducibility benchmarks

These preliminary figures were calculated from the Kaggle mirror. Independently reproduce or reconcile them. Do not hardcode results.

Treat every benchmark as independently testable. Document discrepancies arising from data versions, eligibility, calendar definitions, transformations, historical windows, rounding and model settings.

Dataset:

- Raw purchase records: 1,850,717.
- Raw participants: 5,027.
- Analytical purchase records: 1,737,058.
- Analytical participants: 5,015.
- Analytical months: 58.
- Analytical spending: $41,258,953.83.
- Named categories: 1,870.
- Missing categories: 88,717.
- Customer purchase-days: 776,421.
- Missing-category rate: 10.43% of 2018 records, falling to 1.37% of January–October 2022 records.
- First-observed participants by year: 2018: 4,281; 2019: 388; 2020: 213; 2021: 109; 2022: 24.

Category panel:

- Core categories: 302.
- Core purchase records: 1,179,823.
- Core spending share: 63.39%.

October 2021 category snapshot:

- Eligible relationships: 199,340.
- Eligible individual accounts: 4,803.
- Inactive (90+ days) relationships: 137,402.
- Accounts with an inactive category: 4,717 (98.21% of eligible accounts).
- Of those, accounts active in another category: 4,238 (89.85%), against an overall active rate of 90.03%.
- Inactive relationships returning within one year: 39,527.
- Holiday returns among inactive relationships: 12,260.
- Exact-product repeat among returners with complete product identifiers: 5,890 of 39,519 (14.90%).
- Inactive relationships with at least three purchase-days: 7.15% using twelve months; 16.65% using twenty-two months.

Account composition:

- Shared accounts among the latest top spending decile: 61.95%.
- October 2021 top spending decile: 296 of 483 accounts shared (61.28%), holding 64.90% of the group's subsequent spending.

Seasonality:

- Overall panel holiday index: 1.383.
- Categories with a raw holiday index of at least 2.0: 38.
- Categories with a panel-adjusted holiday index of at least 2.0: 14.
- Calendar panel-adjusted holiday index: 4.70.
- Next-holiday calendar returners who skipped January–October: 76 of 84.

Annual return models, October 2021, trained and evaluated on inactive relationships:

- Recency AUC: 0.559.
- Category repeat-rate baseline AUC: 0.657.
- Behavioral model AUC: 0.650.
- Behavioral plus category AUC: 0.717.
- Extended-history model AUC: 0.727.
- Average within-category AUC across 325 supported categories: about 0.646 (behavioral plus category) and about 0.662 (extended history).

Top 10% of the 137,402 inactive relationships, non-return precision:

- Population average: 71.23%.
- Recency ranking: 76.43%.
- Category repeat-rate ranking: 88.84%.
- Behavioral plus category model: 91.53%.
- Extended-history model: 92.13%.

Four replenishable categories, one category per account, 500 accounts, non-return precision:

- Recency: 61.8%.
- Behavioral model: 67.4%.
- Extended-history model: 68.2%.

Other:

- Uncalibrated holiday model top-decile lift: about 2.93.
- Blended forecast WAPE for January–October 2022: about 15.55%.
- January–October 2022 versus 2021: nominal spending about −0.20%; CPI-adjusted spending about −7.94%.

Known discrepancy: a previously supplied table showed January–October 2019 real spending as $5.89M against $4.88M nominal. That implies a larger inflation adjustment than 2018's, which is impossible because prices rose between 2018 and 2019. Recompute all real-spending values.

## 26. Final deliverables

Produce:

- Reproducible SQL and Python pipeline.
- DuckDB analytical database.
- Organized SQL scripts.
- Data dictionary.
- KPI dictionary.
- Dataset utilization matrix.
- Data quality report.
- Statistical methodology.
- Sensitivity analysis.
- Predictive model evaluation.
- Forecast evaluation.
- Automated tests.
- GitHub Actions configuration.
- Six Tableau dashboards or complete build assets.
- Excel validation and scenario workbook.
- One-page executive decision memo.
- Business recommendations.
- Experiment design.
- Professional GitHub README.
- Portfolio case study.
- Verified resume bullets.
- Two-to-three-minute dashboard walkthrough script and recording plan.

Do not claim that external publication or a video recording has been completed unless it actually has.

## 27. Version 2: deferred features

Do not implement during Version 1:

- BG/NBD.
- Advanced product recommendations.
- Market basket affinity.
- Sequential category analysis.
- Advanced quantity analysis.
- Observational price-change analysis.
- Detailed geography.
- Emerging long-tail category analysis.
- Product title NLP.
- Advanced customer value prediction.
- SARIMA or Prophet.
- Uplift modeling.

Do not build a standalone web application.

## 28. Development rules

- Work one phase at a time.
- Maintain a project progress and decisions log.
- Validate each phase before proceeding.
- Never hardcode benchmark outputs.
- Never fabricate business findings.
- Never claim actual financial savings without supporting evidence.
- Never infer permanent churn from inactivity alone.
- Never present customer purchase propensity as causal marketing effectiveness.
- Acknowledge historical selection bias: participants voluntarily supplied account histories and were recruited under active-account eligibility requirements.
- In all public materials, distinguish audited raw records (1,850,717 records; 5,027 participants) from analyzed records (1,737,058 records; 5,015 participants; 58 months).
- Report unsuccessful hypotheses.
- Do not publish anything externally without my approval.
- Prioritize understandable SQL, defensible metrics, reproducibility and business communication.

## First action

1. If docs/requirements.md does not already contain this specification, save it there. Create a local development-rules file with the Section 28 rules. Make no other changes yet.
2. Inspect the existing project directory.
3. Review these requirements and identify any remaining critical methodological errors or implementation blockers.
4. Present one consolidated implementation plan with:
   - Development phases.
   - Dependencies.
   - Database architecture.
   - KPI definitions.
   - Analytical methodologies.
   - Validation criteria.
   - Dashboard architecture.
   - Expected deliverables.
   - Realistic effort estimates.

Do not propose additional optional features. Wait for my approval before beginning development.
