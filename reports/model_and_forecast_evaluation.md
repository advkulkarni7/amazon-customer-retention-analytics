# Model and forecast evaluation (summary)

> **Provisional: based on the Kaggle copy of doi:10.7910/DVN/YGLYDY. The comparison with the Harvard Dataverse original is pending (decision D-031).**
>
> Run `5f3dc5cc91e6`, generated 2026-12-24 by `python run_pipeline.py` (stage `public_figures`). Aggregates only; every number comes from the database at run time. Merged gift-card labels unless a table says otherwise (D-046).

Full detail: [predictive_targeting.md](predictive_targeting.md), [forecasting.md](forecasting.md), [campaign_economics.md](campaign_economics.md). The 2021 results are a retrospective benchmark, not a blind holdout (D-019).

## 1. Return models (inactive relationships, October 2021)

**Return within 12 months** (base rate 28.9%):

| Model | AUC (95% CI) | Top 10%: non-return precision | Brier (refit → calibrated) |
| --- | ---: | ---: | ---: |
| recency | 0.560 (0.555–0.564) | 76.4% | – |
| category_repeat_rate | 0.660 (0.656–0.664) | 88.8% | – |
| behavioral | 0.651 (0.646–0.656) | 84.5% | 0.1923 → 0.1910 |
| behavioral_category | 0.719 (0.716–0.723) | 91.6% | 0.1820 → 0.1783 |
| extended_history | 0.729 (0.725–0.732) | 92.2% | 0.1796 → 0.1759 |
| seasonal | 0.719 (0.715–0.723) | 91.7% | 0.1822 → 0.1783 |

**Return in November–December** (base rate 9.0%):

| Model | AUC (95% CI) | Top 10%: holiday return rate | Brier (refit → calibrated) |
| --- | ---: | ---: | ---: |
| recency | 0.541 (0.535–0.547) | 11.8% | – |
| category_repeat_rate | 0.656 (0.651–0.662) | 17.4% | – |
| behavioral | 0.653 (0.647–0.660) | 22.5% | 0.0790 → 0.0787 |
| behavioral_category | 0.713 (0.707–0.718) | 25.3% | 0.0775 → 0.0767 |
| extended_history | 0.720 (0.715–0.725) | 26.1% | 0.0772 → 0.0764 |
| seasonal | 0.725 (0.719–0.730) | 26.7% | 0.0768 → 0.0762 |

## 2. Targeting (one category per account, 500 accounts)

| Category set | Approach | Non-return precision (95% CI) | Population average |
| --- | ---: | ---: | ---: |
| replenishable (frozen typology) | extended_history | 88.2% (85.0%–90.8%) | 64.9% |
| replenishable (frozen typology) | recency | 72.1% (68.0%–75.6%) | 64.9% |
| replenishable under both gap measures | extended_history | 87.0% (84.2%–90.2%) | 66.9% |
| replenishable under both gap measures | recency | 75.3% (71.9%–79.3%) | 66.9% |
| all eligible categories (context only) | extended_history | 97.6% (96.0%–98.8%) | 75.8% |
| all eligible categories (context only) | recency | 77.9% (74.4%–81.3%) | 75.8% |
| four-category benchmark | extended_history | 68.2% (64.0%–72.4%) | 50.9% |
| four-category benchmark | recency | 62.2% (58.1%–66.9%) | 50.9% |

Non-return precision measures who will lapse, not whether contacting them would change anything.

## 3. Forecasts (315-category panel, rolling one step ahead)

| Method | WAPE 2020 | WAPE 2021 | WAPE January–October 2022 |
| --- | ---: | ---: | ---: |
| previous month | 21.22% | 20.25% | 18.87% |
| previous-year month | 35.53% | 21.89% | 17.01% |
| 3-month moving average | 22.19% | 19.43% | 18.64% |
| blend (previous-year month and moving average) | 24.97% | 16.58% | 15.17% |

A method per category type chosen on 2021 reaches 14.40% WAPE in January–October 2022 against 15.17% for the blend everywhere (D-054).

