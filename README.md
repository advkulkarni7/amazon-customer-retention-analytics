# Amazon Customer Retention, Churn and Seasonality Analytics

**How can an e-commerce retailer tell customers who are genuinely disengaging from customers who are following normal purchasing cycles, seasonal habits or one-time purchases?** This project tests a hypothetical 90-day inactivity rule against five years of crowdsourced U.S. Amazon purchase histories, and builds a reproducible SQL and Python pipeline (DuckDB, pandas, scikit-learn, statsmodels, lifelines), an Excel campaign calculator and seven Tableau dashboards to answer it.

> **Data source status (D-031).** The analysis uses the Kaggle mirror of doi:10.7910/DVN/YGLYDY, which matches the published totals (1,850,717<!--fig:raw_records--> records, 5,027<!--fig:raw_participants--> participants). **Verified:** its survey file is byte-for-byte identical to the authors' published copy on GitHub (github.com/aberke/amazon-study), and its purchase file reproduces all 121<!--fig:paper_values_checked--> published values checked from the dataset paper. **Pending:** the row-by-row comparison with the Harvard Dataverse purchase file and the dataset version label, because Harvard Dataverse is unavailable. Every figure below is labelled accordingly in the pipeline outputs; details in [docs/data_sources.md](docs/data_sources.md).

**Live page:** [advkulkarni7.github.io/amazon-customer-retention-analytics](https://advkulkarni7.github.io/amazon-customer-retention-analytics/) · **Interactive dashboards:** [Open the interactive dashboards on Tableau Public](https://public.tableau.com/app/profile/advait.kulkarni1696/viz/AmazonCustomerRetentionAnalytics/ExecutiveOverview)

## Dashboards

Seven Tableau pages built from the suppression-checked exports in `data/public_exports/tableau/` (D-065, D-071). [Open the interactive dashboards](https://public.tableau.com/app/profile/advait.kulkarni1696/viz/AmazonCustomerRetentionAnalytics/ExecutiveOverview) on Tableau Public, with every filter and parameter. The packaged workbook, [dashboards/tableau/amazon_customer_retention_dashboards.twbx](dashboards/tableau/amazon_customer_retention_dashboards.twbx), opens in Tableau Desktop (the free edition is enough) and carries its data, so every control works offline. The images are full-page exports of each page at its default settings; select one to see it at full size. Figures are provisional (Kaggle copy, D-031).

| | |
|---|---|
| **Executive Overview**<br>[![Executive Overview](dashboards/screenshots/01_overview.png)](dashboards/screenshots/01_overview.png) | **Customer Retention and Purchase Cycles**<br>[![Customer Retention and Purchase Cycles](dashboards/screenshots/02_retention.png)](dashboards/screenshots/02_retention.png) |
| **Churn and Inactivity Diagnostics**<br>[![Churn and Inactivity Diagnostics](dashboards/screenshots/03_churn.png)](dashboards/screenshots/03_churn.png) | **Seasonality and Demand Planning**<br>[![Seasonality and Demand Planning](dashboards/screenshots/04_seasonality.png)](dashboards/screenshots/04_seasonality.png) |
| **Customer Segmentation and Value**<br>[![Customer Segmentation and Value](dashboards/screenshots/05_segments.png)](dashboards/screenshots/05_segments.png) | **Predictive Targeting and Campaign Economics**<br>[![Predictive Targeting and Campaign Economics](dashboards/screenshots/06_targeting.png)](dashboards/screenshots/06_targeting.png) |
| **Methodology and Data Quality**<br>[![Methodology and Data Quality](dashboards/screenshots/07_methodology.png)](dashboards/screenshots/07_methodology.png) | |

## Data

Berke, A., et al. (2024). *Open e-commerce 1.0, five years of crowdsourced U.S. Amazon purchase histories with user demographics.* Scientific Data. Dataset: Harvard Dataverse, doi:10.7910/DVN/YGLYDY.

**License: pending (D-031).** The dataset's license will be recorded from the dataset paper or the Harvard Dataverse page. Neither could be read yet: the Scientific Data article redirects automated requests to a login page and Harvard Dataverse is unavailable. The companion paper (arXiv 2404.13172) states no license for the dataset; the Creative Commons licence on its arXiv page covers the paper, not the data.

**Terms of use.** The dataset paper states: "We are publishing this data for research purposes only; the data may not be used to re-identify study participants." This project uses the data for research and portfolio analysis only and publishes aggregates only: every published group has at least 30 accounts (with complementary suppression), no export contains a participant identifier (each is checked), and raw data, processed data and the database are never committed. Details: [docs/data_sources.md](docs/data_sources.md).

| | Records | Participants | Period |
|---|---|---|---|
| **Audited raw** (as published) | 1,850,717<!--fig:raw_records--> | 5,027<!--fig:raw_participants--> | 2018 to 2024 (exports ran until each participant took part) |
| **Analyzed** | 1,737,058<!--fig:analyzed_records--> | 5,015<!--fig:analyzed_shoppers--> shoppers | January 2018 – October 2022, 58<!--fig:analysis_months--> months, $41.26 million<!--fig:analyzed_spending--> |

Participants volunteered their histories and had to hold an active account when the data were collected, so results describe this sample, not Amazon's customers (selection bias). The raw files are never committed and never modified; the pipeline fingerprints them in [data/reference/source_register.csv](data/reference/source_register.csv). Full provenance: [docs/data_sources.md](docs/data_sources.md).

## Findings

Provisional (Kaggle copy); October 2021 snapshot unless stated. Category-based figures use merged gift-card labels; account-level figures such as spending and account sharing use no category labels. The full write-up is in the [case study](docs/case_study.md) and the [executive memo](docs/executive_memo.md).

1. **A 90-day category rule fires almost everywhere.** It flags 98.1%<!--fig:h1_flagged_share--> of eligible accounts (4,713<!--fig:h1_flagged_accounts--> of 4,803<!--fig:h1_eligible_accounts-->), and 89.8%<!--fig:h1_active_elsewhere_share--> of those were buying in another category in the same 90 days, about the same as the 90.0%<!--fig:h1_active_overall_share--> of all eligible accounts active overall. A customer-level 90-day rule flags only 10.0%<!--fig:h1_customer_rule_share-->. Category inactivity mostly reflects purchase cycles, not disengagement.
2. **Seasonality changes what "inactive" means.** Calendars sell at 4.7<!--fig:calendar_adjusted_index--> times their usual rate in November–December relative to the panel. Of 84<!--fig:calendar_next_holiday_returners--> calendar holiday buyers who bought again the next holiday, 76<!--fig:calendar_skipped_jan_oct--> bought nothing in the category in between: a 90-day rule would have labelled them lost for most of the year.
3. **Shared accounts dominate the top of the value distribution.** Shared accounts are 62.0%<!--fig:top_decile_shared_share--> of the latest top spending decile against 29.5%<!--fig:all_shared_share--> of all participants (2.1<!--fig:shared_over_representation--> times over-represented), partly because more people use them. Sharing was asked after the period it describes.
4. **Older history matters descriptively, less predictively.** Lapsed relationships with one recent purchase-day return within 12 months at 39.1%<!--fig:history_return_with--> when there is earlier category history and 20.2%<!--fig:history_return_without--> when there is none (1.9<!--fig:history_return_ratio--> times), but adding that history to a model raises the AUC by only 0.0096<!--fig:extended_auc_gain-->.
5. **Returning shoppers mostly buy something different.** Only 14.8%<!--fig:exact_product_share--> of returners rebought a product from their history, which shapes the proposed test of product reminders against category recommendations.

**Targeting (replenishable categories lead, D-052).** Among accounts with a lapsed replenishable category, picking each account's category least likely to return and taking the top 500 accounts, an extended-history model identifies non-returning relationships with 88.2%<!--fig:tgt_rep_extended--> precision against 72.1%<!--fig:tgt_rep_recency--> for a recency rule and a 64.9%<!--fig:tgt_rep_population--> population average. That identifies lapsed relationships; it does not show that contacting them would change anything.

**Campaign economics (simulated, labelled assumptions).** At the observed $16.91<!--fig:purchase_value--> per purchase and an assumed 30% margin, a reminder without a discount breaks even with a lift of +0.99 pts<!--fig:be_reminder--> in the purchase rate, a $2 coupon needs +3.81 pts<!--fig:be_coupon2-->, and a $5 coupon takes 99%<!--fig:coupon5_share--> of a purchase's contribution, so it cannot break even. A three-arm test sized for 10% vs 12% needs 3,841<!--fig:experiment_per_arm--> accounts per arm ([experiment design](reports/experiment_design.md)).

**Forecasting.** Across 315<!--fig:forecast_categories--> categories, an equal blend of the previous-year month and a 3-month moving average reaches 15.2%<!--fig:forecast_blend_wape--> WAPE for January–October 2022; choosing a method per category type on 2021 brings it to 14.4%<!--fig:forecast_type_wape-->.

### Hypotheses that did not hold

- The customer behavioral model did not beat a simple category repeat-rate baseline (AUC 0.651<!--fig:auc_behavioral--> against 0.660<!--fig:auc_repeat_rate-->): which category it is matters more than the customer's own history.
- The blended forecast was not the most accurate in 2020: the previous month reached 21.2%<!--fig:forecast_prev_month_wape_2020--> WAPE against the blend's 25.0%<!--fig:forecast_blend_wape_2020-->, because the pandemic shifted the level.
- A discount large enough to look attractive does not pay at the observed purchase value: a $5 coupon cannot break even at any lift.

Every number in this README, the memo, the case study and the resume bullets is generated by the pipeline into [docs/public_figures.csv](docs/public_figures.csv), and a test checks each quoted figure against that file.

## How it works

| Layer | What it does |
|---|---|
| Raw → staging | Loads the source files unchanged, profiles them, flags repeated rows, gift cards and extreme values (flags never delete rows) |
| Core | Purchase-day facts at customer, category and product grain; complete monthly grids; a frozen category typology (holiday-seasonal, replenishable, infrequent, other) |
| Snapshots | History and outcome tables physically separated, so no feature can see the future |
| Marts | Retention and Kaplan–Meier curves, inactivity rules, seasonality indices, RFM, return models with bootstrap intervals, forecasts, campaign economics |
| Exports | Suppression-checked aggregates for Tableau (no group under 30 accounts, complementary suppression, total rows for distinct counts) |

Methods: [docs/methodology.md](docs/methodology.md). Sensitivity checks: [reports/sensitivity_analysis.md](reports/sensitivity_analysis.md). Model and forecast evaluation: [reports/model_and_forecast_evaluation.md](reports/model_and_forecast_evaluation.md).

## Run it (Windows PowerShell)

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pytest                     # automated tests (synthetic fixtures; no real data needed)
python run_pipeline.py --dry-run     # list the pipeline stages
python run_pipeline.py --fixtures    # run end to end on synthetic data
python run_pipeline.py               # run on the real data placed in data/raw/
```

The real data is not in the repository: follow [docs/data_sources.md](docs/data_sources.md) to download it. All analytical parameters are in [config.yaml](config.yaml). The tests and the fixture run work on any system (GitHub Actions runs them on Linux). A real-data run also recalculates the two Excel workbooks in Excel and checks them against Python, so it needs Windows with Excel installed; elsewhere those two checks report that Excel is unavailable.

## Outputs

| Output | Where |
|---|---|
| Phase reports (data quality, exploratory, retention, inactivity, seasonality, customer value, prediction, forecasting, economics) | [reports/](https://github.com/advkulkarni7/amazon-customer-retention-analytics/tree/main/reports/) |
| Executive memo, recommendations, case study, resume bullets, walkthrough script | [docs/](https://github.com/advkulkarni7/amazon-customer-retention-analytics/tree/main/docs/) |
| Experiment design (proposal; no outcomes) | [reports/experiment_design.md](reports/experiment_design.md) |
| Excel campaign calculator (live formulas, checked against Python to the cent) | [excel/campaign_economics.xlsx](excel/campaign_economics.xlsx) |
| Tableau workbook (packaged, opens in Tableau Desktop), page images, exports, build guide | [dashboards/](https://github.com/advkulkarni7/amazon-customer-retention-analytics/tree/main/dashboards/), [data/public_exports/](https://github.com/advkulkarni7/amazon-customer-retention-analytics/tree/main/data/public_exports/), [docs/tableau_build_guide.md](docs/tableau_build_guide.md) |
| Data and KPI dictionaries | [docs/data_dictionary.md](docs/data_dictionary.md), [docs/kpi_dictionary.md](docs/kpi_dictionary.md) |

## Limitations and rules this project follows

- Inactivity is not churn: permanent churn is never observed, and participants held active accounts at collection.
- A predicted probability of lapsing is not evidence that a campaign would work; the experiment design is how that would be measured.
- Simulated campaign results use labelled assumptions and are not savings.
- The 2021 model results are a retrospective benchmark, not a blind holdout: they were seen while the specification was written.
- Only aggregates are published; groups under 30 accounts are withheld.

## Project documents

[Specification](docs/requirements.md) · [Implementation plan](docs/implementation_plan.md) · [Progress and decisions log](docs/progress_and_decisions_log.md) · [Data sources](docs/data_sources.md)
