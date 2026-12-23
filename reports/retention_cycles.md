# Retention and purchase cycles (Phase 5)

> **Provisional: based on the Kaggle copy of doi:10.7910/DVN/YGLYDY. The comparison with the Harvard Dataverse original is pending (decision D-031).**
>
> Run `9ca429a4020e`, generated 2026-12-23 by `python run_pipeline.py` (stage `retention_cycles`). Aggregates only; cells for groups of fewer than 30 accounts are suppressed (–).

## 1. Definitions

- **Index (category adoption):** a customer's first observed purchase-day in a category, counted from 2019-01-01 (2018 is look-back only, because nothing before 2018 is visible). A first observed purchase is not an acquisition.
- **Event:** the next purchase-day in the same category. **Repeat within k days:** it falls at most k days after the index (exact days; February 29 is an ordinary day).
- **Censoring:** every participant is observed to 2022-10-31, so the only right-censoring is the end of the window. A horizon that runs past it is not observable and is left blank, never zero.
- **Selection bias:** every participant still held an active account in 2022–2023 (decision D-004), so customer-level return rates are inflated by design; category-level results carry the main findings.
- **Labels:** analysis labels (gift cards under one category, D-035) unless marked "delivered labels".

## 2. Repeat rates for category-adoption cohorts (panel categories)

Adoptions from January 2019 to October 2021, all followed for at least 365 days:

| Labels | Adoptions | Within 30 days | Within 60 days | Within 90 days | Within 180 days | Within 365 days |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Delivered labels (cross-check basis) | 215,499 | 7.91% | 11.69% | 14.68% | 21.64% | 32.36% |
| Analysis labels | 215,375 | 7.91% | 11.69% | 14.68% | 21.64% | 32.37% |

By adoption year (analysis labels). A blank cell means the horizon runs past the end of the window for every member (or for all but too few to show), not a zero:

| Adoption year | Adoptions | Within 30 days | Within 60 days | Within 90 days | Within 180 days | Within 365 days |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2019 | 69,045 | 7.4% | 11.0% | 14.1% | 21.2% | 32.9% |
| 2020 | 84,120 | 8.3% | 12.2% | 15.4% | 22.6% | 33.4% |
| 2021 | 77,252 | 7.8% | 11.2% | 13.9% | 20.0% | 30.4% |
| 2022 | 51,705 | 7.6% | 10.9% | 13.5% | 20.0% | blank |

By category type (frozen typology; panel categories, adoptions 2019-01 to 2021-10):

| Type | Adoptions | Within 30 days | Within 60 days | Within 90 days | Within 180 days | Within 365 days |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| holiday-seasonal | 25,609 | 8.1% | 11.7% | 14.2% | 20.5% | 31.8% |
| infrequent | 32,202 | 4.2% | 5.9% | 7.4% | 11.5% | 19.3% |
| other | 126,586 | 7.8% | 11.3% | 14.2% | 21.2% | 32.2% |
| replenishable | 30,978 | 11.9% | 19.1% | 24.5% | 34.9% | 47.2% |

## 3. Featured categories

Repeat rates for adoptions from January 2019 to October 2021; Kaplan–Meier median time to the second purchase-day over all adoptions from 2019 (censored at the end of the window); median gaps over the whole window, interval-weighted (every gap once) and customer-weighted (each repeat shopper's median gap once).

| Category | Type | Adoptions | Within 90 days | Within 365 days | KM median (days) | Median gap, all gaps | Median gap, per shopper |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| PET_FOOD | replenishable | 1,014 | 40.8% | 65.9% | 156 | 22 | 44.8 |
| COFFEE | replenishable | 854 | 33.5% | 54.8% | 281 | 34 | 64.0 |
| NUTRITIONAL_SUPPLEMENT | replenishable | 1,375 | 28.4% | 55.2% | 287 | 35 | 83.5 |
| SKIN_MOISTURIZER | replenishable | 1,461 | 19.0% | 47.4% | 414 | 80 | 152.0 |
| TOILET_PAPER | replenishable | 597 | 24.6% | 47.7% | 461 | 61 | 102.2 |
| VACUUM_CLEANER | infrequent | 688 | 5.8% | 15.0% | not reached | 294 | 355.0 |
| COFFEE_MAKER | infrequent | 630 | 6.2% | 16.8% | not reached | 275 | 350.0 |
| MATTRESS | infrequent | 464 | 8.4% | 16.4% | not reached | 287 | 326.0 |
| TOY_FIGURE | holiday-seasonal | 1,134 | 17.5% | 39.0% | 605 | 63 | 165.0 |
| BOARD_GAME | holiday-seasonal | 582 | 8.6% | 23.9% | not reached | 161 | 255.5 |
| GIFT_WRAP | holiday-seasonal | 492 | 13.2% | 28.9% | 1,087 | 120 | 183.5 |
| CALENDAR | holiday-seasonal | 444 | 6.1% | 20.9% | not reached | 346 | 352.0 |
| HANGING_ORNAMENT | holiday-seasonal | 485 | 13.4% | 26.8% | not reached | 230 | 282.0 |
| SLIPPER | holiday-seasonal | 753 | 12.1% | 25.8% | 1,028 | 200 | 258.0 |
| ABIS_BOOK | other | 1,469 | 28.7% | 60.0% | 255 | 32 | 81.0 |

## 4. Kaplan–Meier check against counted rates

All panel adoptions from 2019. On the adoptions with complete follow-up for a horizon, the Kaplan–Meier estimate equals the counted rate (exit check). Over all adoptions, Kaplan–Meier also uses the partly followed ones, so it can differ from the counted rate, which uses only the complete ones.

| Horizon (days) | Adoptions with complete follow-up | Counted rate | Kaplan–Meier, same adoptions | All adoptions | Kaplan–Meier, all adoptions |
| --- | ---: | ---: | ---: | ---: | ---: |
| 30 | 276,895 | 7.799% | 7.799% | 282,122 | 7.784% |
| 60 | 272,155 | 11.443% | 11.443% | 282,122 | 11.423% |
| 90 | 267,056 | 14.354% | 14.354% | 282,122 | 14.311% |
| 180 | 251,194 | 21.233% | 21.233% | 282,122 | 21.109% |
| 365 | 215,375 | 32.366% | 32.366% | 282,122 | 31.718% |

## 5. Exact-period monthly retention and cumulative repeat purchasing

Panel category adoptions by adoption year. Retention in month m: the share of members who bought in the category in the calendar month m months after adopting, among members observable in that month. Blank: not observable.

**Exact-period retention**

| Adoption year | Adoptions | Month 1 | Month 3 | Month 6 | Month 12 | Month 24 | Month 36 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2019 | 69,045 | 5.5% | 4.3% | 4.2% | 5.1% | 5.3% | 4.7% |
| 2020 | 84,120 | 6.3% | 4.8% | 4.6% | 4.8% | 4.0% | blank |
| 2021 | 77,252 | 5.6% | 3.9% | 3.5% | 3.8% | blank | blank |
| 2022 | 51,705 | 5.4% | 4.0% | 3.7% | blank | blank | blank |

**Cumulative repeat purchasing** (bought again in the category by the end of month m)

| Adoption year | Adoptions | Month 1 | Month 3 | Month 6 | Month 12 | Month 24 | Month 36 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2019 | 69,045 | 9.3% | 15.4% | 22.4% | 34.0% | 47.9% | 57.3% |
| 2020 | 84,120 | 10.4% | 16.8% | 23.9% | 34.2% | 47.5% | blank |
| 2021 | 77,252 | 9.6% | 15.2% | 21.0% | 31.1% | blank | blank |
| 2022 | 51,705 | 9.3% | 14.9% | 21.1% | blank | blank | blank |

Full grids (every month, every category type): `data/processed/phase5/category_cohort_retention.csv` (local only).

## 6. Annual first-observed customer cohorts (supplementary)

Customers by the year of their first observed purchase; repeat = any next purchase-day. The 2018 cohort is left-censored (its members may have bought before 2018). Cohorts under the publication minimum are suppressed.

| First observed | Customers | Within 30 days | Within 60 days | Within 90 days | Within 180 days | Within 365 days |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2018 (left-censored) | 4,281 | 66.7% | 78.7% | 84.1% | 91.9% | 97.3% |
| 2019 | 388 | 43.6% | 57.0% | 64.2% | 78.6% | 90.7% |
| 2020 | 213 | 57.7% | 68.5% | 76.5% | 84.0% | 92.0% |
| 2021 | 109 | 49.5% | 67.9% | 78.0% | 87.2% | 96.5% |
| 2022 | < 30 | – | – | – | – | – |

## 7. Purchase cycles

Days between consecutive purchase-days over the whole window. Interval-weighted statistics count every gap once (frequent buyers weigh more); customer-weighted statistics count each repeat shopper once (for the category-type rows, each shopper–category relationship once).

| Group | Repeat shoppers | Gaps | Median (all gaps) | 25th–75th percentile | Median (per shopper) | Mean (all gaps) | Mean (per shopper) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| all purchases | 5,001 | 771,406 | 4 | 2–9 | 8.0 | 10.0 | 33.0 |
| panel, holiday-seasonal | 20,616 | 61,564 | 115 | 27–322 | 213.0 | 220.0 | 322.0 |
| panel, infrequent | 17,216 | 30,742 | 237 | 77–509 | 308.0 | 342.6 | 405.9 |
| panel, other | 102,690 | 366,154 | 88 | 22–263 | 196.0 | 194.6 | 316.8 |
| panel, replenishable | 31,336 | 200,269 | 42 | 17–115 | 105.0 | 111.6 | 227.1 |

## 8. Reactivation

Purchase-days by the gap since the previous one: reactivation = at least 90 days without a purchase (at the account level, or in the same category for relationships). 2018 has no look-back, so its "first observed" share is inflated, and the share keeps falling in later years partly because the look-back grows longer: a purchase after a gap reaching back before 2018 is counted as first observed.

| Level | Year | First observed | Repeat | Reactivation |
| --- | --- | ---: | ---: | ---: |
| account (any purchase) | 2018 (no look-back) | 4.1% | 94.6% | 1.3% |
| account (any purchase) | 2019 | 0.3% | 97.9% | 1.8% |
| account (any purchase) | 2020 | 0.1% | 98.6% | 1.3% |
| account (any purchase) | 2021 | 0.1% | 99.0% | 1.0% |
| account (any purchase) | 2022 | 0.0% | 99.0% | 1.0% |
| customer x panel category (analysis labels) | 2018 (no look-back) | 61.8% | 28.6% | 9.6% |
| customer x panel category (analysis labels) | 2019 | 43.1% | 32.2% | 24.7% |
| customer x panel category (analysis labels) | 2020 | 35.6% | 35.7% | 28.6% |
| customer x panel category (analysis labels) | 2021 | 28.5% | 37.1% | 34.4% |
| customer x panel category (analysis labels) | 2022 | 23.2% | 38.1% | 38.6% |

## 9. Department retention

First observed purchase-day in a department (any of its categories) from January 2019 to October 2021, and the next one in the same department.

| Department | Adoptions | Within 30 days | Within 60 days | Within 90 days | Within 180 days | Within 365 days |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Electronics | 1,477 | 23.3% | 34.2% | 43.7% | 59.6% | 77.6% |
| Home & Kitchen | 1,492 | 23.7% | 35.3% | 44.2% | 59.5% | 76.3% |
| Clothing, Shoes & Jewelry | 1,569 | 24.5% | 34.5% | 41.4% | 56.3% | 73.9% |
| Health & Wellness | 1,870 | 20.5% | 31.4% | 39.6% | 56.2% | 73.3% |
| Beauty & Personal Care | 1,738 | 21.1% | 31.4% | 39.8% | 56.3% | 73.0% |
| Grocery & Gourmet Food | 1,910 | 22.0% | 31.3% | 38.7% | 52.5% | 69.0% |
| Tools & Home Improvement | 2,017 | 18.1% | 25.5% | 32.7% | 48.9% | 68.5% |
| Pet Supplies | 1,442 | 21.5% | 31.8% | 39.2% | 52.3% | 66.9% |
| Household Supplies | 1,983 | 14.4% | 23.9% | 30.9% | 45.7% | 65.1% |
| Books, Music & Movies | 1,388 | 16.2% | 24.4% | 30.3% | 45.7% | 62.0% |
| Office & School Supplies | 1,808 | 13.8% | 19.7% | 25.4% | 40.4% | 60.8% |
| Computers & Accessories | 1,915 | 15.3% | 22.6% | 27.2% | 40.8% | 57.2% |
| Sports & Outdoors | 1,904 | 13.2% | 19.2% | 24.7% | 37.3% | 56.9% |
| Arts, Crafts & Sewing | 1,953 | 14.4% | 21.2% | 26.3% | 37.6% | 55.5% |
| Toys & Games | 1,604 | 13.7% | 19.8% | 25.4% | 37.0% | 55.4% |
| Patio, Lawn & Garden | 1,750 | 12.9% | 19.7% | 24.3% | 36.5% | 53.7% |
| Gift Cards & Digital | 1,580 | 15.9% | 22.4% | 26.8% | 38.7% | 52.9% |
| Party, Gifting & Seasonal | 1,618 | 11.9% | 17.2% | 21.1% | 31.5% | 48.3% |
| Automotive | 1,577 | 11.9% | 17.2% | 21.9% | 31.3% | 46.8% |
| Video Games | 1,135 | 11.8% | 16.5% | 20.6% | 29.9% | 41.9% |
| Other / unmapped | 1,817 | 7.6% | 11.7% | 15.9% | 26.1% | 41.9% |
| Baby | 937 | 10.8% | 17.0% | 20.8% | 28.4% | 38.2% |
| Musical Instruments | 840 | 11.2% | 15.7% | 18.5% | 24.5% | 33.6% |

## 10. Automated checks

| Check | Result | Detail |
| --- | --- | --- |
| no unobservable cell is shown as zero | pass | 0 violations; 362 unobservable cells left blank |
| Kaplan-Meier equals the counted rate where follow-up is complete | pass | largest difference 2.3e-15 over 85 group-horizon pairs |
| unique key: adoption per customer, category and label version | pass | 0 duplicates |
| repeat rates rise with the horizon (complete follow-up cohorts) | pass | 0 groups out of order |
| reactivation classes cover every purchase-day | pass | 0 level-years off |
