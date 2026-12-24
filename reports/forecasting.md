# Forecasting (Phase 10)

> **Provisional: based on the Kaggle copy of doi:10.7910/DVN/YGLYDY. The comparison with the Harvard Dataverse original is pending (decision D-031).**
>
> Run `161b682e40d1`, generated 2026-12-24 by `python run_pipeline.py` (stage `forecasting`). Aggregates only. Every table states its category-label version (D-046): merged gift-card labels for the main figures, original labels as the basis of the reproduction checks.

## 1. Design and cautions

- **Measure:** monthly customer-category purchase-days (an account buying in a category on a given day counts once, however many items it bought).
- **Panel:** categories with at least 100 distinct shoppers in each of 2018 and 2019: 315 categories (merged gift-card labels), 315 (original labels). Eligibility uses only data from before the first forecast month. The panel holds 70.6% of all named-category purchase-days from January 2020 to October 2022 (merged gift-card labels).
- **Grid:** every panel category has every month, with zero months filled (each participant's history covers the whole window).
- **Four baselines**, each a rolling one-step-ahead forecast from earlier months only: the previous month; the same month 12 months earlier (previous-year month); the mean of the 3 months before (moving average); and the blend 0.5 × previous-year month + 0.5 × moving average. No parameter is fitted, so nothing is tuned on the evaluation periods.
- **Metrics:** WAPE = Σ|forecast − actual| ÷ Σ actual; MAE = mean absolute error in purchase-days per category-month; bias = Σ(forecast − actual) ÷ Σ actual (negative = under-forecast). Each is computed over all panel category-months in the window.
- **Cautions.** These are forecasts of purchases by this sample of participants in the panel's categories, **not Amazon-wide demand**. Participants were recruited as active account holders in 2022–2023 and supplied their own histories (selection bias). Documented shifts (R9), not corrected: the pandemic from March 2020; Prime Day held in October in 2020 and in June in 2021; the October 2022 Prime Early Access sale falls in the last forecast month.

## 2. Accuracy by period (merged gift-card labels)

Actual purchase-days: 2020 238,140 over 12 months; 2021 273,747 over 12 months; January–October 2022 224,187 over 10 months.

**WAPE**

| Method | 2020 | 2021 | January–October 2022 |
| --- | ---: | ---: | ---: |
| Previous month | 21.22% | 20.25% | 18.87% |
| Previous-year month | 35.53% | 21.89% | 17.01% |
| 3-month moving average | 22.19% | 19.43% | 18.64% |
| Blend | 24.97% | 16.58% | 15.17% |

**Bias** (negative = under-forecast)

| Method | 2020 | 2021 | January–October 2022 |
| --- | ---: | ---: | ---: |
| Previous month | -2.47% | -0.25% | 2.22% |
| Previous-year month | -31.92% | -13.01% | -2.10% |
| 3-month moving average | -5.60% | -0.68% | 3.17% |
| Blend | -18.76% | -6.85% | 0.54% |

**MAE** (purchase-days per category-month)

| Method | 2020 | 2021 | January–October 2022 |
| --- | ---: | ---: | ---: |
| Previous month | 13.37 | 14.66 | 13.43 |
| Previous-year month | 22.38 | 15.85 | 12.11 |
| 3-month moving average | 13.98 | 14.07 | 13.27 |
| Blend | 15.73 | 12.01 | 10.79 |

## 3. Reproduction on original labels

315 panel categories. WAPE:

| Method | 2020 | 2021 | January–October 2022 |
| --- | ---: | ---: | ---: |
| Previous month | 21.19% | 20.28% | 18.98% |
| Previous-year month | 35.52% | 22.19% | 17.48% |
| 3-month moving average | 22.14% | 19.45% | 18.72% |
| Blend | 24.95% | 16.66% | 15.55% |

Bias:

| Method | 2020 | 2021 | January–October 2022 |
| --- | ---: | ---: | ---: |
| Previous month | -2.48% | -0.14% | 2.20% |
| Previous-year month | -31.90% | -12.66% | -1.26% |
| 3-month moving average | -5.60% | -0.49% | 3.17% |
| Blend | -18.75% | -6.58% | 0.96% |

## 4. Holiday months and comparable January–October windows (merged gift-card labels)

The January–October 2022 period has no holiday months, so it is compared with the same months of earlier years.

**WAPE**

| Method | November–December 2020 | November–December 2021 | January–October 2020 | January–October 2021 | January–October 2022 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Previous month | 20.60% | 21.56% | 21.39% | 19.92% | 18.87% |
| Previous-year month | 29.55% | 15.38% | 37.19% | 23.50% | 17.01% |
| 3-month moving average | 24.15% | 24.98% | 21.65% | 18.06% | 18.64% |
| Blend | 24.51% | 17.21% | 25.10% | 16.42% | 15.17% |

**Bias**

| Method | November–December 2020 | November–December 2021 | January–October 2020 | January–October 2021 | January–October 2022 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Previous month | -12.15% | -12.76% | 0.22% | 2.84% | 2.22% |
| Previous-year month | -25.42% | -4.49% | -33.73% | -15.11% | -2.10% |
| 3-month moving average | -18.81% | -18.18% | -1.92% | 3.64% | 3.17% |
| Blend | -22.12% | -11.34% | -17.83% | -5.73% | 0.54% |

## 5. Forecast bias and labelling

The share of records with no category falls every year, so named-category counts rise each year even with no change in demand. **Part of any under-forecast is therefore better labelling, not demand.** The previous-year forecast is the most exposed, because it reaches back twelve months.

| Year | Records | No category | Missing-category rate | Change in labelled share (%) |
| --- | ---: | ---: | ---: | ---: |
| 2018 | 225,465 | 23,507 | 10.43% | – |
| 2019 | 266,016 | 20,345 | 7.65% | +3.1 |
| 2020 | 409,212 | 23,195 | 5.67% | +2.1 |
| 2021 | 467,870 | 16,609 | 3.55% | +2.2 |
| 2022 | 368,495 | 5,061 | 1.37% | +2.3 |

As a sensitivity, every month a forecast uses is rescaled to the forecast month's labelled share, assuming unlabelled records are spread across categories in proportion to their purchase-days (an assumption: the labels may be missing unevenly). Bias as measured and after that adjustment (merged gift-card labels):

| Method | 2020 | 2021 | January–October 2022 |
| --- | ---: | ---: | ---: |
| Previous month | -2.47% → -2.32% | -0.25% → 0.03% | 2.22% → 2.35% |
| Previous-year month | -31.92% → -30.47% | -13.01% → -10.93% | -2.10% → 0.45% |
| 3-month moving average | -5.60% → -5.32% | -0.68% → -0.13% | 3.17% → 3.43% |
| Blend | -18.76% → -17.90% | -6.85% → -5.53% | 0.54% → 1.94% |

Blend: 2020: -18.76% as measured, -17.90% adjusted (+0.86 points); 2021: -6.85% as measured, -5.53% adjusted (+1.32 points); January–October 2022: 0.54% as measured, 1.94% adjusted (+1.40 points).
After the adjustment the blend still under-forecasts in 2020, 2021 (most in 2020, -17.90%).

**What the remaining under-forecast reflects.** The data support two reasons, and neither is market demand. First, the surge in purchasing in 2020–21: panel purchase-days rose +46.9% in 2020 and +15.0% in 2021, against +20.9% in 2019 (merged gift-card labels; full years). Second, the panel's structure: accounts join over time but few leave. 734 participants were first observed after 2018, while only 194 of 5,015 (3.9%) made no purchase in 2022, because every participant still held an active account when the data were collected. Forecasts built from earlier months therefore under-forecast partly by design. **This describes the panel, not market demand.**

| Year | Accounts active | Panel purchase-days |
| --- | ---: | ---: |
| 2018 | 4,281 | 134,143 |
| 2019 | 4,520 | 162,117 |
| 2020 | 4,723 | 238,140 |
| 2021 | 4,862 | 273,747 |
| 2022 (January–October) | 4,821 | 224,187 |

## 6. Monthly errors (merged gift-card labels)

| Month | Actual | WAPE previous month | WAPE previous-year month | WAPE moving average | WAPE blend | Bias blend | Missing-category rate | Promotion |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 2020-01 | 15,746 | 54.9% | 30.1% | 29.5% | 23.4% | -7.0% | 6.51% |  |
| 2020-02 | 14,457 | 17.8% | 31.4% | 32.8% | 21.5% | -1.4% | 6.23% |  |
| 2020-03 | 16,312 | 26.2% | 36.6% | 36.2% | 31.9% | -11.1% | 6.13% |  |
| 2020-04 | 18,058 | 20.4% | 41.6% | 20.9% | 29.6% | -26.0% | 6.09% |  |
| 2020-05 | 20,345 | 18.9% | 43.6% | 24.1% | 32.5% | -30.9% | 5.46% |  |
| 2020-06 | 19,724 | 16.0% | 40.5% | 17.7% | 25.3% | -23.0% | 5.48% |  |
| 2020-07 | 20,170 | 15.2% | 33.7% | 13.2% | 20.2% | -15.8% | 5.43% |  |
| 2020-08 | 20,529 | 14.4% | 38.4% | 14.3% | 22.2% | -19.4% | 5.56% |  |
| 2020-09 | 19,193 | 18.6% | 35.7% | 17.0% | 20.0% | -13.8% | 5.48% |  |
| 2020-10 | 21,780 | 18.8% | 37.4% | 18.5% | 24.6% | -21.9% | 5.57% | Prime Day |
| 2020-11 | 23,750 | 20.3% | 33.0% | 21.0% | 24.6% | -22.2% | 5.49% |  |
| 2020-12 | 28,076 | 20.8% | 26.7% | 26.8% | 24.5% | -22.1% | 5.28% |  |
| 2021-01 | 22,057 | 36.3% | 30.7% | 22.9% | 19.5% | -8.7% | 5.06% |  |
| 2021-02 | 19,280 | 20.4% | 28.2% | 31.0% | 18.1% | 1.4% | 4.74% |  |
| 2021-03 | 24,500 | 24.2% | 36.6% | 18.5% | 23.1% | -19.5% | 4.81% |  |
| 2021-04 | 22,496 | 17.0% | 24.5% | 14.5% | 16.4% | -11.1% | 4.67% |  |
| 2021-05 | 21,731 | 14.2% | 19.7% | 15.3% | 15.2% | -2.4% | 4.11% |  |
| 2021-06 | 23,689 | 15.5% | 22.2% | 15.2% | 16.2% | -10.0% | 3.79% | Prime Day |
| 2021-07 | 20,643 | 21.1% | 18.6% | 15.5% | 13.4% | 3.7% | 3.36% |  |
| 2021-08 | 22,491 | 15.6% | 17.4% | 15.1% | 12.8% | -5.4% | 2.84% |  |
| 2021-09 | 20,762 | 17.8% | 17.5% | 16.2% | 13.0% | -0.1% | 2.77% |  |
| 2021-10 | 21,834 | 16.9% | 18.2% | 18.1% | 15.6% | -1.3% | 2.52% |  |
| 2021-11 | 25,508 | 24.1% | 17.2% | 24.1% | 18.0% | -10.9% | 2.19% |  |
| 2021-12 | 28,756 | 19.3% | 13.8% | 25.8% | 16.5% | -11.7% | 2.08% |  |
| 2022-01 | 22,139 | 38.5% | 16.0% | 25.2% | 17.4% | 7.1% | 1.89% |  |
| 2022-02 | 19,708 | 18.4% | 15.8% | 31.7% | 18.2% | 13.5% | 1.87% |  |
| 2022-03 | 22,102 | 17.4% | 18.8% | 20.6% | 17.4% | 8.7% | 1.54% |  |
| 2022-04 | 21,674 | 14.9% | 17.4% | 14.4% | 13.8% | 1.1% | 1.61% |  |
| 2022-05 | 21,851 | 15.6% | 15.6% | 15.1% | 13.7% | -1.9% | 1.45% |  |
| 2022-06 | 22,244 | 12.9% | 18.2% | 13.2% | 12.8% | 2.4% | 1.37% |  |
| 2022-07 | 25,705 | 17.4% | 21.9% | 17.8% | 18.9% | -17.2% | 1.17% | Prime Day |
| 2022-08 | 23,512 | 17.8% | 13.8% | 14.0% | 11.4% | -2.7% | 1.11% |  |
| 2022-09 | 21,463 | 18.7% | 15.6% | 18.0% | 13.6% | 3.9% | 1.07% |  |
| 2022-10 | 23,789 | 17.4% | 16.4% | 18.1% | 14.4% | -4.6% | 0.79% | Prime Early Access Sale |

Full detail by method: `data/processed/phase10/forecast_monthly.csv` (local).

## 7. By category type (merged gift-card labels; frozen Phase 3 typology)

| Type (categories) | Period | WAPE previous month | WAPE previous-year month | WAPE moving average | WAPE blend | Bias blend |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| holiday-seasonal (38) | 2020 | 38.0% | 32.7% | 45.8% | 32.3% | -16.3% |
| holiday-seasonal (38) | 2021 | 33.6% | 22.2% | 39.8% | 22.9% | -6.9% |
| holiday-seasonal (38) | January–October 2022 | 35.0% | 19.8% | 40.5% | 26.6% | 10.2% |
| replenishable (39) | 2020 | 12.1% | 43.8% | 12.3% | 26.0% | -25.6% |
| replenishable (39) | 2021 | 11.2% | 17.1% | 9.1% | 11.0% | -4.5% |
| replenishable (39) | January–October 2022 | 10.3% | 12.5% | 8.2% | 8.8% | -2.9% |
| infrequent (60) | 2020 | 28.5% | 37.1% | 27.3% | 27.0% | -14.0% |
| infrequent (60) | 2021 | 26.5% | 28.7% | 23.3% | 22.1% | -8.4% |
| infrequent (60) | January–October 2022 | 26.4% | 24.7% | 25.5% | 21.6% | 2.3% |
| other (178) | 2020 | 21.2% | 32.0% | 21.6% | 22.8% | -16.7% |
| other (178) | 2021 | 20.8% | 23.0% | 19.6% | 17.0% | -7.7% |
| other (178) | January–October 2022 | 19.3% | 17.6% | 19.2% | 15.4% | 0.4% |

**A method per type, chosen on 2021 and judged on January–October 2022** (owner, Phase 10 approval; D-054). Each type's method is the one with the lowest WAPE in 2021; the January–October 2022 column is then an honest test. The last column, the best method within January–October 2022 itself, is picked on the test period and is description only.

| Scope | Method chosen on 2021 (WAPE then) | January–October 2022: WAPE (bias) | January–October 2022: blend WAPE (bias) | Best within January–October 2022 (description only) |
| --- | --- | --- | --- | --- |
| **all panel categories** | each type's chosen method (16.03%) | 14.40% (0.16%) | 15.17% (0.54%) | Blend (15.17%) |
| holiday-seasonal | Previous-year month (22.15%) | 19.85% (-0.12%) | 26.56% (10.15%) | Previous-year month (19.85%) |
| replenishable | 3-month moving average (9.14%) | 8.20% (-0.88%) | 8.83% (-2.88%) | 3-month moving average (8.20%) |
| infrequent | Blend (22.06%) | 21.62% (2.34%) | 21.62% (2.34%) | Blend (21.62%) |
| other | Blend (17.04%) | 15.44% (0.37%) | 15.44% (0.37%) | Blend (15.44%) |

## 8. Most accurate method per category (merged gift-card labels)

Number of categories for which each method has the lowest WAPE within the period (ties go to the simpler method).

| Method | 2020 | 2021 | January–October 2022 |
| --- | ---: | ---: | ---: |
| Previous month | 81 | 33 | 38 |
| Previous-year month | 44 | 39 | 86 |
| 3-month moving average | 117 | 126 | 73 |
| Blend | 73 | 117 | 118 |

## 9. What the results show (merged gift-card labels)

- **2020:** lowest WAPE previous month (21.22%); the blend reaches 24.97%. Blend bias -18.76% (-17.90% after the labelling adjustment).
- **2021:** lowest WAPE blend (16.58%). Blend bias -6.85% (-5.53% after the labelling adjustment).
- **January–October 2022:** lowest WAPE blend (15.17%). Blend bias 0.54% (1.94% after the labelling adjustment).
- **Hypothesis that did not hold:** the blend is the most accurate baseline in every period. It is not in 2020 (it is in 2021, January–October 2022). Its seasonal half carries last year's level forward, so it fails when the level shifts: the previous-year-month bias is -31.92% in 2020.
- **November–December 2020:** lowest WAPE previous month (20.60%); moving-average bias -18.81%, previous-year-month bias -25.42%.
- **November–December 2021:** lowest WAPE previous-year month (15.38%); moving-average bias -18.18%, previous-year-month bias -4.49%: the moving average lags the holiday rise.
- **Hypothesis that did not hold:** the previous-year month is the best forecast for the holiday months. It is not in November–December 2020 (it is in November–December 2021).
- **A method per category type**, chosen on 2021 (holiday-seasonal previous-year month; replenishable 3-month moving average; infrequent blend; other blend), reaches 14.40% WAPE in January–October 2022 against 15.17% for the blend everywhere (-0.76 points): it beats the blend on a period it was not chosen on. The best method within January–October 2022 for each type is picked on the test period itself and is description only.
- **Promotion months:** blend bias October 2020 (Prime Day) -21.9%; June 2021 (Prime Day) -10.0%; July 2022 (Prime Day) -17.2%; October 2022 (Prime Early Access Sale) -4.6%. Promotions are not modelled by any baseline.

## 10. Phase 10 checks

| Check | Result | Detail |
| --- | --- | --- |
| forecast panel uses only data from before the first forecast year | pass | 315 categories (original labels), 315 (merged); 0 differ when later data are removed |
| category-month grid is complete with unique keys | pass | 36,540 rows, 36,540 keys, 36,540 expected |
| grid purchase-days reconcile with the purchase-day tables | pass | original 1,027,368 of 1,027,368; merged 1,032,334 of 1,032,334 |
| every forecast uses only earlier months (recomputed by date arithmetic) | pass | 0 forecasts differ |
| every evaluation month has all four forecasts for every panel category | pass | 85,680 of 85,680 |
| labelled-record shares are valid and cover every record | pass | 1,737,058 of 1,737,058 records; 0 invalid shares |
| period accuracy totals reconcile with the category-month forecasts | pass | 0 method totals differ |

Not claimed: these baselines say nothing about Amazon-wide demand, and none is a fitted model. They set the accuracy any more complex forecast for this panel would have to beat.

