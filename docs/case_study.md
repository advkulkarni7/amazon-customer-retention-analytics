# Case study: when is an "inactive" customer actually lapsing?

> Provisional: based on the Kaggle mirror of doi:10.7910/DVN/YGLYDY, which matches the published totals; the comparison with the Harvard Dataverse original is pending (D-031). Merged gift-card labels.

## The business problem

Retention teams often flag a customer as lapsing after a fixed spell without purchases, commonly 90 days, and send a win-back offer. The rule is simple to run, but it treats a coffee buyer, a calendar buyer and a mattress buyer the same way. This project asks where such a rule works, where it fails, and what a retailer should do instead. The 90-day rule here is a case-study assumption, not a known Amazon policy.

## The data

Open e-commerce 1.0 (Berke et al., 2024): Amazon purchase histories volunteered by U.S. participants, with a short survey.

- **Audited raw data:** 1,850,717<!--fig:raw_records--> purchase records from 5,027<!--fig:raw_participants--> participants, matching the published totals.
- **Analyzed data:** 1,737,058<!--fig:analyzed_records--> records from 5,015<!--fig:analyzed_shoppers--> shoppers over 58<!--fig:analysis_months--> months (January 2018 – October 2022), $41.26 million<!--fig:analyzed_spending--> of purchases. Records after October 2022 are excluded because exports ran until each participant took part.
- **Selection bias:** participants chose to share, and had to hold an active account when the data were collected, so nobody in the sample has truly left. Return rates run high, and permanent churn is never observed.

Category labels are missing on 10.43%<!--fig:missing_rate_first_year--> of 2018 records but only 1.37%<!--fig:missing_rate_last_year--> by 2022, so named-category counts rise partly because labelling improves. The analysis treats that as a known bias throughout.

## Approach

A layered DuckDB pipeline (raw → staging → core → snapshots and outcomes → model → marts → exports), driven by Python and plain SQL, with every parameter in one configuration file and automated tests on synthetic data. Thirteen phases, each validated against reproducibility benchmarks before the next began. The main design choices:

- **Purchase-days, not records,** so a basket of ten items on one day counts once.
- **Point-in-time snapshots** each October, with history and outcomes stored in separate tables so no feature can see the future.
- **A frozen category typology** (holiday-seasonal, replenishable, infrequent, other), fixed from data up to October 2021 before any 2021 outcome was computed.
- **Honest evaluation:** models trained on 2019 and validated on 2020, with 2021 as a retrospective benchmark; customer-cluster bootstrap intervals; precision measured across ties.

## What the data show

**1. The rule fires almost everywhere.** At the October 2021 snapshot, a 90-day category rule flags 98.1%<!--fig:h1_flagged_share--> of eligible accounts (4,713<!--fig:h1_flagged_accounts--> of 4,803<!--fig:h1_eligible_accounts-->). Of those, 89.8%<!--fig:h1_active_elsewhere_share--> (4,234<!--fig:h1_active_elsewhere_accounts--> accounts) bought in another category within the same 90 days, about the same as the 90.0%<!--fig:h1_active_overall_share--> of all eligible accounts active overall. A customer-level 90-day rule would flag only 10.0%<!--fig:h1_customer_rule_share-->. The headline holds whatever eligibility threshold is used ([sensitivity analysis](../reports/sensitivity_analysis.md)).

**2. Categories run on different clocks.** The panel sells 1.39<!--fig:panel_holiday_index--> times as many purchase-days per day in November–December as in the rest of the year, and 14<!--fig:categories_adjusted_index_2--> panel categories are at least twice as seasonal as the panel. Calendars are the extreme case at 4.7<!--fig:calendar_adjusted_index-->: of 84<!--fig:calendar_next_holiday_returners--> repeat holiday buyers, 76<!--fig:calendar_skipped_jan_oct--> bought nothing in the category in between.

**3. Shared accounts sit at the top.** Shared accounts are 62.0%<!--fig:top_decile_shared_share--> of the latest top spending decile against 29.5%<!--fig:all_shared_share--> overall. More people use them, and the survey was answered after the period it describes, so this is description, not a model input.

**4. History helps describe, less to predict.** Lapsed relationships with one recent purchase-day return at 39.1%<!--fig:history_return_with--> with earlier category history and 20.2%<!--fig:history_return_without--> without. In a model, that history adds only 0.0096<!--fig:extended_auc_gain--> of AUC.

**5. Returners buy something new.** Only 14.8%<!--fig:exact_product_share--> of returning shoppers rebought a product from their history.

## Can lapse risk be ranked?

On relationships inactive for 90 days or more, a logistic model with category features and extended history reaches an AUC of 0.729<!--fig:auc_extended-->, against 0.560<!--fig:auc_recency--> for recency alone. For win-back, the targeting compares approaches on the categories a campaign would actually target. In replenishable categories (75<!--fig:tgt_rep_categories--> categories; 3,575<!--fig:tgt_rep_accounts--> accounts with a lapsed one), picking each account's least-likely category and taking 500 accounts, the model reaches 88.2%<!--fig:tgt_rep_extended--> non-return precision against 72.1%<!--fig:tgt_rep_recency--> for recency and a 64.9%<!--fig:tgt_rep_population--> population average. A stricter replenishable set gives 87.0%<!--fig:tgt_strict_extended--> against 75.3%<!--fig:tgt_strict_recency-->.

This identifies lapsed relationships. It does not show that an offer would bring anyone back: the customers most likely to lapse may be the hardest to influence.

## Would a campaign pay?

A calculator in Python and in Excel (live formulas, checked against each other to the cent) uses observed inputs, the purchase value and the 60-day control purchase rate at each targeting depth, plus labelled assumptions for margin, costs and effect. At $16.91<!--fig:purchase_value--> per purchase and an assumed 30% margin:

- a reminder without a discount needs a lift of +0.99 pts<!--fig:be_reminder--> in the purchase rate to break even;
- a $2 coupon needs +3.81 pts<!--fig:be_coupon2-->, because coupons also go to customers who would have bought anyway;
- a $5 coupon takes 99%<!--fig:coupon5_share--> of a purchase's contribution and cannot break even.

Per 1,000 targeted accounts at the top 10%, with an assumed 2-point lift: reminder only $51<!--fig:net1000_reminder-->, $2 coupon −$56<!--fig:net1000_coupon2-->, $5 coupon −$216<!--fig:net1000_coupon5-->. These are simulations, not savings. The proposed three-arm experiment (business as usual, reminder, reminder with discount) needs 3,841<!--fig:experiment_per_arm--> accounts per arm for a 10% vs 12% purchase rate.

## Planning demand

Four baseline forecasts on 315<!--fig:forecast_categories--> categories, rolling one month ahead. The blend of last year's month and a 3-month moving average reaches 15.2%<!--fig:forecast_blend_wape--> WAPE for January–October 2022, and a method chosen per category type on 2021 reaches 14.4%<!--fig:forecast_type_wape-->.

## What did not work

- The customer behavioral model alone did not beat a category repeat-rate baseline (AUC 0.651<!--fig:auc_behavioral--> against 0.660<!--fig:auc_repeat_rate-->).
- The blended forecast lost to the previous month in 2020 (25.0%<!--fig:forecast_blend_wape_2020--> against 21.2%<!--fig:forecast_prev_month_wape_2020--> WAPE), when the pandemic shifted the level.
- Whether control purchase rates rise with targeting depth within the top 5–20% is inconclusive: the rates rest on a few dozen purchases.

## Recommendations

Retire the universal 90-day rule in favour of category-aware rules; keep seasonal and rarely-rebought categories out of win-back; rank replenishable lapses with the model; prefer reminders to discounts; and run the three-arm test before any rollout ([recommendations](recommendations.md)).

## Dashboards

Seven Tableau pages (six dashboards and a methodology page), built in Tableau Desktop from the validated, suppression-checked exports ([build guide](tableau_build_guide.md)). The interactive version is on [Tableau Public](https://public.tableau.com/app/profile/advait.kulkarni1696/viz/AmazonCustomerRetentionAnalytics/ExecutiveOverview); the [project page](https://advkulkarni7.github.io/amazon-customer-retention-analytics/#dashboards) shows them as full-page images, and the packaged workbook, [amazon_customer_retention_dashboards.twbx](../dashboards/tableau/amazon_customer_retention_dashboards.twbx), carries its data and opens in Tableau Desktop.
