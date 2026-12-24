# Data quality report

> **Provisional: based on the Kaggle copy of doi:10.7910/DVN/YGLYDY. The comparison with the Harvard Dataverse original is pending (decision D-031).**
>
> Run `dc15931ac95e`, generated 2026-12-24 by `python run_pipeline.py` (stage `data_quality_report`). Aggregates only: no customer identifiers, product titles or record-level values. Specification: Section 6; plan: Phase 2. Category figures use the **original labels** (as delivered); the merged gift-card labels start in Phase 3 (decision D-035). Every other figure does not use category labels.

## 1. From raw records to the analytical dataset

| Step | Records |
| --- | ---: |
| Raw purchase records in the analysis source | 1,850,717 |
| Quarantined (unusable; see Section 3) | 0 |
| Dated before the analysis window (before 2018-01-01) | 0 |
| Dated after the analysis window (after 2022-10-31) | 113,659 |
| **Valid records in the analysis window** | **1,737,058** |

| Analytical dataset | Value |
| --- | ---: |
| Participants with at least one valid record | 5,015 |
| Months with valid records | 58 of 58 in the window (first 2018-01-01, last 2022-10-31) |
| Spending (unit price × quantity, exact decimals) | $41,258,953.83 |
| Units | 1,890,924 |
| Named categories (original labels) | 1,870 |
| Records with a missing category (original labels) | 88,717 (5.11%) |
| Customer purchase-days | 776,421 |
| Customer-category purchase-days (named categories, original labels) | 1,436,579 |
| Customer-product purchase-days (known product IDs) | 1,720,433 |
| De-duplicated version: records / spending | 1,726,147 / $41,090,967.55 |

There are no order identifiers, so the purchase-day (customer × date) is the order-level grain. Missing-category records stay in customer-level and overall spending and are excluded from named-category calculations; categories are never imputed.

## 2. Record flags

Flags never remove records. Gift-card candidates feed the include/exclude sensitivity check; extreme quantities and abnormal prices feed the outlier sensitivity check (amendment A10); the de-duplicated version drops the extra copies of repeated rows. Definitions (all set in `config.yaml`):

- **Repeated source row:** identical text in all eight source columns. All copies are flagged; copies after the first are "extra copies".
- **Gift-card candidate:** category in GIFT_CARD, ABIS_GIFT_CARD, ELECTRONIC_GIFT_CARD, PHYSICAL_GIFT_CARD, CONSUMABLES_EMAIL_GIFT_CARD, Ecard Gift Certificate; or a title matching `gift card|egift|e-gift|gift code|gift certificate|amazon reload|balance reload` that does not match `holder|envelope|necklace|pendant|bracelet` (gift-card accessories).
- **Extreme quantity:** 20 or more units on one record.
- **Abnormal price:** a zero price, or a unit price at least 10× or at most 1/10 of the product's median price, for products with at least 5 valid records (gift cards excluded, since their denominations vary).

| Flag | Rule | Records | % of valid records | Spending | % of spending | Participants |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| abnormal_price | any rule | 203 | 0.01% | $519.53 | 0.00% | 184 |
| abnormal_price | high vs product median | 15 | 0.00% | $303.39 | 0.00% | 14 |
| abnormal_price | low vs product median | 188 | 0.01% | $216.14 | 0.00% | 170 |
| extreme_quantity | quantity at or above the threshold | 228 | 0.01% | $46,000.06 | 0.11% | 121 |
| extreme_quantity_or_abnormal_price | excluded in the outlier sensitivity (A10) | 431 | 0.02% | $46,519.59 | 0.11% | 293 |
| gift_card_candidate | any rule | 38,766 | 2.23% | $1,202,967.77 | 2.92% | 3,012 |
| gift_card_candidate | category and title | 32,692 | 1.88% | $1,042,495.95 | 2.53% | 2,768 |
| gift_card_candidate | category only | 1,708 | 0.10% | $36,003.23 | 0.09% | 392 |
| gift_card_candidate | title only | 4,366 | 0.25% | $124,468.59 | 0.30% | 940 |
| repeated_row | all copies | 17,409 | 1.00% | $306,750.95 | 0.74% | 1,919 |
| repeated_row | extra copies (removed in the de-duplicated version) | 10,911 | 0.63% | $167,986.28 | 0.41% | 1,919 |

## 3. Quarantined records

None. Every record has a customer ID, a parseable date, a price in whole cents and a positive whole quantity.

## 4. Metadata completeness by year (original labels)

| Year | Records | Missing category | Missing title | Missing product ID | Missing shipping state |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2018 | 225,465 | 10.43% | 10.46% | 0.10% | 4.50% |
| 2019 | 266,016 | 7.65% | 7.66% | 0.06% | 4.44% |
| 2020 | 409,212 | 5.67% | 5.69% | 0.05% | 4.88% |
| 2021 | 467,870 | 3.55% | 3.55% | 0.05% | 4.84% |
| 2022 (Jan–Oct) | 368,495 | 1.37% | 1.38% | 0.04% | 4.85% |

Monthly detail: `data/processed/phase2/dq_missingness_by_month.csv` (local only).

## 5. Missing categories alongside missing titles (original labels)

| Category | Title | Product ID | Records | Spending |
| --- | --- | --- | ---: | ---: |
| missing | missing | missing | 52 | $1,442.11 |
| missing | missing | present | 88,094 | $2,285,612.72 |
| missing | present | missing | 324 | $7,879.19 |
| missing | present | present | 247 | $8,700.06 |
| present | missing | missing | 283 | $5,311.07 |
| present | missing | present | 545 | $14,415.91 |
| present | present | missing | 284 | $5,883.57 |
| present | present | present | 1,647,229 | $38,929,709.20 |

88,146 of 88,717 missing-category records (99.36%) also lack a title.

## 6. Product IDs and category labels (original labels)

| Named categories per product | Products | Records |
| --- | ---: | ---: |
| 1 | 810,085 | 1,519,535 |
| 2 | 15,951 | 124,511 |
| 3 | 192 | 3,610 |
| 4 | 3 | 103 |
| 5 | 1 | 15 |

| Label check | Value |
| --- | ---: |
| Products with a named category | 826,232 |
| … carrying more than one named category | 16,147 |
| Products with both labelled and unlabelled records | 1,043 |
| Missing-category records of those products (left missing, not imputed) | 2,983 |
| Shopper–product pairs with more than one record | 116,012 |
| … with more than one named category | 0 |
| … with more than one title | 86 |

Category stays on the purchase record and no single category is forced onto a product (spec Section 6).

## 7. Category coverage by year (original labels)

| Year | Named categories | First seen | Last seen | Uncategorized records | Uncategorized spending |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2018 | 1,677 | 1,677 | 21 | 10.43% | 10.43% |
| 2019 | 1,697 | 68 | 37 | 7.65% | 7.92% |
| 2020 | 1,711 | 58 | 30 | 5.67% | 6.50% |
| 2021 | 1,728 | 44 | 61 | 3.55% | 4.33% |
| 2022 | 1,721 | 23 | 1,721 | 1.37% | 1.47% |

"First seen" in 2018 and "last seen" in the final year include every category present at the edges of the window, so only the middle years show genuine entries and exits.

## 8. When participants were first observed

| First observed | Participants | Median purchase-days | Median active months | Shared accounts (% of survey answers) |
| --- | ---: | ---: | ---: | ---: |
| 2018 | 4,281 | 125 | 45 | 31.0% |
| 2019 | 388 | 44.5 | 21 | 22.2% |
| 2020 | 213 | 27 | 14 | 20.2% |
| 2021 | 109 | 11 | 7 | 13.8% |
| 2022 | 24 | 7.5 | 4 | suppressed (< 30) |

734 of 5,015 participants (14.64%) have no observed purchase in 2018. Anything first seen after 2018 is "first observed", not new. Monthly detail: `data/processed/phase2/dq_first_observed_month.csv` (local only). The interpretation is recorded in the progress and decisions log (Phase 2).

## 9. Survey participants and purchases

| Survey match | Participants |
| --- | ---: |
| Survey rows | 5,027 |
| Distinct survey participants | 5,027 |
| Survey participants without any purchase record | 0 |
| Survey participants without a valid purchase in the window | 12 |
| Purchasers without a survey row | 0 |

## 10. Repeated source rows

| Identical copies | Groups | Records |
| --- | ---: | ---: |
| 2 | 5,285 | 10,570 |
| 3 | 514 | 1,542 |
| 4 | 200 | 800 |
| 5 | 125 | 625 |
| 6 | 96 | 576 |
| 7 | 26 | 182 |
| 8 | 27 | 216 |
| 9 | 12 | 108 |
| 10 | 102 | 1,020 |
| 11 | 44 | 484 |
| 12 | 15 | 180 |
| 13 | 2 | 26 |
| 14 | 3 | 42 |
| 15 | 11 | 165 |
| 16 | 4 | 64 |
| 17 | 1 | 17 |
| 18 | 3 | 54 |
| 19 | 3 | 57 |
| 20 | 7 | 140 |
| 21 | 3 | 63 |
| 22 | 1 | 22 |
| 23 | 1 | 23 |
| 24 | 1 | 24 |
| 25 | 3 | 75 |
| 26 | 1 | 26 |
| 29 | 2 | 58 |
| 30 | 1 | 30 |
| 32 | 1 | 32 |
| 39 | 1 | 39 |
| 43 | 1 | 43 |
| 50 | 1 | 50 |
| 56 | 1 | 56 |

Without order identifiers, a repeated row can be a genuine second order of the same item on the same day or a duplicate in the export. Repeated rows are kept; the de-duplicated version is a sensitivity check.

## 11. Missing categories inside snapshot history windows (original labels)

| Snapshot | History window | Records | Missing category | Participants with a missing-category record |
| --- | --- | ---: | ---: | ---: |
| 2019-10-31 | 12 months (2018-11-01 to 2019-10-31) | 254,516 | 8.09% | 76.77% |
| 2019-10-31 | 22 months (2018-01-01 to 2019-10-31) | 428,284 | 9.20% | 85.13% |
| 2020-10-31 | 12 months (2019-11-01 to 2020-10-31) | 384,123 | 5.97% | 80.20% |
| 2020-10-31 | 22 months (2019-01-01 to 2020-10-31) | 586,942 | 6.61% | 86.08% |
| 2021-10-31 | 12 months (2020-11-01 to 2021-10-31) | 466,780 | 4.17% | 76.65% |
| 2021-10-31 | 22 months (2020-01-01 to 2021-10-31) | 787,706 | 4.81% | 85.55% |
| 2022-10-31 | 12 months (2021-11-01 to 2022-10-31) | 457,871 | 1.52% | 52.85% |
| 2022-10-31 | 22 months (2021-01-01 to 2022-10-31) | 836,365 | 2.59% | 77.72% |

Older windows hold more unlabelled records, so category features from older history are less complete. Phase 6 measures the effect on category eligibility and extended-history features.

## 12. Value ranges (valid records)

| Measure | Value |
| --- | ---: |
| Unit price: minimum / median / maximum | $0.01 / $13.99 / $6,398.95 |
| Quantity: minimum / maximum | 1 / 339 |
| Records with more than one unit | 96,667 |

## 13. Automated checks

| Check | Result | Detail |
| --- | --- | --- |
| Record reconciliation | pass | raw 1,850,717 = quarantined 0 + before 0 + after 113,659 + valid 1,737,058 |
| Staging keeps every raw record | pass | raw table 1,850,717, staging 1,850,717 |
| Unique key: source_row | pass | 0 duplicate keys |
| Valid records are complete | pass | 0 incomplete valid records |
| Purchase value reconciles to the raw text | pass | recomputed from the raw text $41,258,953.83, staged $41,258,953.83 |
| Monthly totals reconcile | pass | months sum to 1,737,058 records and $41,258,953.83 |
| De-duplicated version = valid minus extra copies | pass | 1,726,147 = 1,737,058 - 10,911 |
| Unique key: survey participant | pass | 0 duplicate survey keys |
| Staged survey holds approved fields only (A8) | pass | unexpected: none |
| No undocumented column reaches staging | pass | undocumented columns (excluded): none |

## 14. Column utilization matrix

| Dataset | Columns | Used | Excluded |
| --- | ---: | ---: | ---: |
| purchases | 8 | 8 | 0 |
| survey | 23 | 8 | 15 |
| state_density | 7 | 3 | 4 |
| cpi | 2 | 2 | 0 |
| fields | 2 | 2 | 0 |
| fields_all | 2 | 2 | 0 |
| survey_all | 41 | 0 | 41 |

Excluded survey columns (15): `Q-demos-hispanic`, `Q-demos-race`, `Q-demos-gender`, `Q-sexual-orientation`, `Q-substance-use-cigarettes`, `Q-substance-use-marijuana`, `Q-substance-use-alcohol`, `Q-personal-diabetes`, `Q-personal-wheelchair`, `Q-life-changes`, `Q-sell-YOUR-data`, `Q-sell-consumer-data`, `Q-small-biz-use`, `Q-census-use`, `Q-research-society`. Reasons, missingness, privacy, historical availability and leakage for every column: [utilization_matrix.csv](utilization_matrix.csv). Harvard's `fields.csv` is unavailable (D-031); the authors' `fields.pub.csv` and survey instrument stand in for it and confirm the seven approved survey fields (D-062).
