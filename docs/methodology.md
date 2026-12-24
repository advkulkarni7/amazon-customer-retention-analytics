# Statistical methodology

How every result in this project is produced. Parameters are in [config.yaml](../config.yaml); decisions are numbered in the [progress and decisions log](progress_and_decisions_log.md); definitions of each measure are in the [KPI dictionary](kpi_dictionary.md). Results are provisional while the analysis runs on the Kaggle copy (D-031).

## 1. Data handling

- **Sources.** Purchase histories and survey answers from Open e-commerce 1.0 (doi:10.7910/DVN/YGLYDY), currently the Kaggle mirror (D-031); CPI-U (FRED series CPIAUCNS) for real dollars. Files are loaded unchanged, fingerprinted (SHA-256, MD5) and never modified.
- **Analysis window.** January 2018 – October 2022. Records after October 2022 are excluded because each participant's export ran until the day they took part; records after collection ended (2023-03-20) are investigated, not trusted.
- **Flags, not deletions.** Repeated rows, gift cards, extreme quantities and abnormal prices are flagged; no valid record is removed. A de-duplicated version is kept for sensitivity checks (D-032).
- **Category labels (D-035, D-046).** Merged gift-card labels count every labelled gift-card candidate under one category and are the main figures; the delivered (original) labels are the basis of the reproducibility checks.
- **Survey fields (A8).** Only seven fields are used (account sharing, household size, self-reported shopping frequency, state, age group, income bracket, education), for description and audit only, never as model features.

## 2. Units and windows

- **Purchase-day:** a customer (or customer × category, or customer × product) with at least one valid record on a date. There are no order identifiers, so purchase-days stand in for orders.
- **12 months** means 12 calendar months ending on the reference date; fixed horizons count exact days. February 29 is an ordinary day.
- **Censoring.** A cell without full follow-up is blank, never zero. Anything first seen in 2018 is "first observed", not new.
- **Real dollars:** monthly spending × CPI(October 2022) ÷ CPI(month).

## 3. Snapshots and eligibility

- **Snapshots** on October 31 of 2019–2022 (2022 scoring-only) and September 30 of 2019–2021 (sensitivity). History tables and outcome tables are physically separate, so no feature can see the future.
- **History windows:** 12 months, and an extended 22 months (the 12 months plus the 10 before them).
- **Category eligibility** is decided at each snapshot from that snapshot's history only: at least 100 distinct shoppers in the 12 months before it.
- **Inactive:** a relationship (account × category) with no purchase for 90 days or more at the snapshot. **Active elsewhere:** any purchase in the last 90 days, uncategorized included (D-009). **Non-return:** no purchase in the category in the 12 months after the snapshot.

## 4. Category typology (A1, D-037)

Each category gets one type, assigned in order: holiday-seasonal (panel-adjusted holiday index ≥ 1.5), replenishable (median gap ≤ 90 days, repeat share ≥ 40%, same-product share of repeats ≥ 25%), infrequent (median gap > 180 days or repeat share ≤ 20%), other. All measures use data up to October 2021 only; the typology was frozen before any 2021 outcome was computed.

## 5. Retention and purchase cycles

- Category-adoption cohorts from 2019 (2018 is look-back); k-day repeat rates only over adopters with full follow-up; exact-period and cumulative retention with unobservable months blank.
- Kaplan–Meier curves for the time to a second purchase in a category, censored at the end of the window, checked against counted rates where follow-up is complete.
- Purchase cycles as interval-weighted (all gaps) and customer-weighted (each shopper's median) statistics.

## 6. Inactivity rules

Seven overdue rules, from the fixed 90-day rule to rules based on each category's cycle, each shopper's own rhythm (at least 3 purchase-days in the extended window, A2) and thresholds calibrated on the 2019 and 2020 snapshots. Rules are compared at their own volume and at the 90-day rule's volume, with ties at the cut-off shared in proportion (A4).

## 7. Seasonality

Raw holiday index = November–December purchase-days per calendar day ÷ January–October purchase-days per calendar day, over 2018–2021. The panel index pools the core panel categories; the panel-adjusted index divides a category's index by the panel's. Year-normalized indices average each year's own index. Retail-calendar dates (Prime Day, Thanksgiving, Cyber Monday and others) only explain monthly patterns.

## 8. Customer value

RFM scores with fixed October 2020 quintile cut-offs, monetary value in real dollars (A5); six segments assigned in priority order; migration matrices with a lapsed state. Value persistence of the top spending decile in real dollars, with extreme-purchase and winsorized sensitivity (A10).

## 9. Return models

- **Objectives:** return to the category within 12 months; return in the following November–December.
- **Population:** relationships inactive for 90 days or more (all eligible relationships as context only).
- **Models:** logistic regression, L2 penalty, C = 1.0, no tuning; counts and amounts log1p-transformed and standardized on the training rows. Feature groups: behavioral, category, extended history, seasonal. Baselines: recency and the category's repeat rate.
- **Time design:** trained on 2019, validated on 2020, refitted on 2019 + 2020 for the 2021 benchmark, which is retrospective, not a blind holdout (A7, D-019). Training code refuses any snapshot whose outcomes reach the evaluation snapshot.
- **Calibration:** a Platt map fitted on the 2019 model's 2020 predictions and transferred to the refitted model.
- **Uncertainty:** 2,000 customer-cluster bootstrap resamples (accounts drawn with replacement, all their relationships with them); the extended-history gain is a paired AUC difference on the same relationships (A3).
- **Ranking metrics:** AUC counts ties as one half; precision at a volume shares a tied group at the cut-off in proportion (A4).

## 10. Targeting

Candidates are restricted before ranking (inactive for 90+ days, eligible categories). Each approach ranks by the likelihood of not returning. One category per account: the candidate the approach rates least likely to return, with ties inside an account scored at their average outcome; accounts are then ranked. Volumes: 5%, 10% and 20%, and 500 accounts. Every result is shown beside the population's average non-return rate and its bootstrap interval. Replenishable categories lead (D-052).

## 11. Forecasting

Monthly customer-category purchase-days for categories with at least 100 shoppers in each of 2018 and 2019, on a complete grid. Four baselines, each a rolling one-step-ahead forecast from earlier months only: previous month, previous-year month, 3-month moving average, and their equal blend. WAPE, MAE and bias for 2020, 2021 and January–October 2022; a method per category type is chosen on 2021 and judged on 2022 (D-054). A labelling sensitivity rescales forecasts for the rising share of labelled records (D-053).

## 12. Campaign economics and experiment

- **Calculator:** incremental contribution = N(p_t − p_c)·V·m − N·p_t·r·d − N·c; break-even p_t = (p_c·V·m + c) ÷ (V·m − r·d). Observed inputs: the 60-day control purchase rate at each targeting depth and spending per category purchase-day; margin, costs, discount, redemption and effect are labelled assumptions. Money is shown per 1,000 targeted accounts. Python and an Excel workbook with live formulas must agree to the cent (D-055, D-057).
- **Experiment (D-056):** three arms (business as usual, reminder, reminder with discount), customer-level randomization stratified by model-score band; primary comparison reminder with discount against reminder, on contribution per randomized customer, intent to treat, two-sided α = 0.05; Holm correction for the secondary comparisons. Two-proportion sample sizes use the pooled variance under the null, with 80% power.

## 13. Publication and reproducibility

- **Aggregates only.** Groups under 30 accounts are withheld, with complementary suppression where a withheld count could be derived from a total; distinct-account counts are recomputed for every reporting level, never summed (D-058).
- **Benchmarks** from the specification live only in `tests/benchmarks.yaml` and are compared after each run; pipeline code never reads them (enforced by a test).
- **Public numbers** come from `docs/public_figures.csv`, generated by the pipeline; a test checks every number in the public documents against it.
- **Tests** run on synthetic fixtures, so they need no real data.
