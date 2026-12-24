# Sensitivity analysis (spec Section 24)

> **Provisional: based on the Kaggle copy of doi:10.7910/DVN/YGLYDY. The comparison with the Harvard Dataverse original is pending (decision D-031).**
>
> Run `93b499d4c39d`, generated 2026-12-24 by `python run_pipeline.py` (stage `public_figures`). Aggregates only; every number comes from the database at run time. Merged gift-card labels unless a table says otherwise (D-046).

## 1. Gift cards: merged versus original category labels

Merged labels count every labelled gift-card candidate under one gift-card category (D-035); original labels keep the delivered label. Key results under both:

| Result | Merged labels | Original labels |
| --- | ---: | ---: |
| Headline 1: flagged share of eligible accounts | 98.1% | 98.2% |
| Annual AUC, extended history | 0.729 | 0.727 |
| Replenishable targeting, 500 accounts: extended history | 88.2% | 87.6% |
| Blended forecast WAPE, last period | 15.2% | 15.5% |

Spending change January–October 2021 → 2022 (sum of the factor contributions), with and without gift cards:

| Variant | Basis | Change ($) |
| --- | ---: | ---: |
| all valid records | nominal | -35,429 |
| all valid records | real | -1,560,119 |
| excluding gift-card candidates | nominal | -31,261 |
| excluding gift-card candidates | real | -1,515,284 |

## 2. Repeated rows

There are no order identifiers, so a repeated row may be a genuine repeat order or an export duplicate (D-032). Removing exact repeats leaves 1,726,147 of 1,737,058 records (0.63% fewer) and $41,090,968 of $41,258,954 spending (0.41% less). The analysis keeps every row; purchase-day measures count a customer once per day either way.

## 3. Historical category missingness

Records without a category in the earlier (extended) history window: 5.7%. Return rates of one-purchase-day relationships with and without earlier category history, all accounts against accounts with no uncategorized earlier purchases:

| Accounts | With earlier history | Without | Ratio |
| --- | ---: | ---: | ---: |
| all | 39.1% | 20.2% | 1.93 |
| no uncategorized earlier purchases | 35.5% | 16.5% | 2.15 |

Extended-history AUC gain (paired, 95% bootstrap interval):

| Relationships | Gain | Interval |
| --- | ---: | ---: |
| all relationships | 0.0096 | 0.0085 to 0.0108 |
| accounts without uncategorized earlier purchases | 0.0079 | 0.0049 to 0.0109 |

## 4. Category eligibility threshold

Headline 1 at 2021-10-31 when a category needs at least N distinct shoppers in the 12 months before the snapshot (the configured threshold is 100; computed here from the purchase-day table and checked against the snapshot tables at that threshold):

| Min shoppers | Categories | Relationships | Inactive relationships | Eligible accounts | Flagged share | Active elsewhere (of flagged) | Active overall |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 30 | 1,136 | 230,414 | 160,618 | 4,814 | 98.3% | 89.7% | 89.9% |
| 50 | 906 | 221,326 | 153,767 | 4,813 | 98.2% | 89.7% | 89.9% |
| 100 | 595 | 198,782 | 136,948 | 4,803 | 98.1% | 89.8% | 90.0% |
| 200 | 354 | 164,686 | 111,983 | 4,793 | 98.0% | 89.9% | 90.1% |
| 500 | 104 | 88,276 | 58,185 | 4,729 | 97.5% | 90.6% | 90.8% |

The headline barely moves: the 90-day category rule flags nearly every account at any threshold.

## 5. Inactivity threshold

| Level | Threshold (days) | Flagged | Precision (did not return) | Recall | Prevalence |
| --- | ---: | ---: | ---: | ---: | ---: |
| account | 30 | 1,228 | 7.2% | 88.9% | 2.1% |
| account | 60 | 754 | 11.0% | 83.8% | 2.1% |
| account | 90 | 497 | 14.9% | 74.7% | 2.1% |
| account | 120 | 380 | 17.6% | 67.7% | 2.1% |
| account | 180 | 208 | 21.2% | 44.4% | 2.1% |
| account | 270 | 70 | 28.6% | 20.2% | 2.1% |
| relationship | 30 | 175,092 | 68.3% | 91.2% | 66.0% |
| relationship | 60 | 155,480 | 69.9% | 82.9% | 66.0% |
| relationship | 90 | 136,948 | 71.1% | 74.3% | 66.0% |
| relationship | 120 | 121,022 | 72.1% | 66.5% | 66.0% |
| relationship | 180 | 89,058 | 73.9% | 50.1% | 66.0% |
| relationship | 270 | 45,818 | 75.6% | 26.4% | 66.0% |

## 6. September versus October snapshots

12-month models refitted on September 2019 + 2020 and evaluated on September 2021 (D-005):

| Objective | Model | AUC September | AUC October |
| --- | ---: | ---: | ---: |
| annual | recency | 0.561 | 0.560 |
| annual | category_repeat_rate | 0.660 | 0.660 |
| annual | behavioral | 0.651 | 0.651 |
| annual | behavioral_category | 0.719 | 0.719 |
| annual | seasonal | 0.719 | 0.719 |
| holiday | recency | 0.544 | 0.541 |
| holiday | category_repeat_rate | 0.657 | 0.656 |
| holiday | behavioral | 0.653 | 0.653 |
| holiday | behavioral_category | 0.713 | 0.713 |
| holiday | seasonal | 0.725 | 0.725 |

## 7. Extended historical windows

Inactive relationships with any purchase in the earlier 10 months: 24.2%. With at least three purchase-days (a personal rhythm): 7.12% using 12 months of history, 16.63% using 22 months.

## 8. Customer-weighted versus interval-weighted purchase cycles

| Category type (panel) | Median gap, all gaps (days) | Median of shoppers' medians (days) | Gaps |
| --- | ---: | ---: | ---: |
| type: holiday-seasonal | 115 | 213 | 61,564 |
| type: infrequent | 237 | 308 | 30,742 |
| type: other | 88 | 196 | 366,154 |
| type: replenishable | 42 | 105 | 200,269 |

Frequent buyers contribute many short gaps, so the interval-weighted median is shorter than the customer-weighted one wherever the two differ.

## 9. Overall versus replenishable populations

| Category set | Recency | Extended history | Population average |
| --- | ---: | ---: | ---: |
| replenishable (frozen typology) | 72.1% | 88.2% | 64.9% |
| replenishable under both gap measures | 75.3% | 87.0% | 66.9% |
| all eligible categories | 77.9% | 97.6% | 75.8% |
| four-category benchmark | 62.2% | 68.2% | 50.9% |

All eligible categories are context only: there the model picks rarely-rebought categories (D-052).

## 10. Shared versus individual accounts

| Objective | Model | Accounts | Observed rate | AUC |
| --- | ---: | ---: | ---: | ---: |
| annual | extended_history – individual | 3,277 | 26.6% | 0.726 |
| annual | extended_history – shared | 1,436 | 31.8% | 0.728 |
| annual | recency – individual | 3,277 | 26.6% | 0.558 |
| annual | recency – shared | 1,436 | 31.8% | 0.562 |
| annual | seasonal – individual | 3,277 | 26.6% | 0.716 |
| annual | seasonal – shared | 1,436 | 31.8% | 0.719 |
| holiday | extended_history – individual | 3,277 | 8.2% | 0.722 |
| holiday | extended_history – shared | 1,436 | 9.9% | 0.716 |
| holiday | recency – individual | 3,277 | 8.2% | 0.541 |
| holiday | recency – shared | 1,436 | 9.9% | 0.541 |
| holiday | seasonal – individual | 3,277 | 8.2% | 0.726 |
| holiday | seasonal – shared | 1,436 | 9.9% | 0.720 |

Account sharing comes from the survey answered after the evaluation year and is never a model feature.

