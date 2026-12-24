# Historical snapshots and inactivity (Phase 6)

> **Provisional: based on the Kaggle copy of doi:10.7910/DVN/YGLYDY. The comparison with the Harvard Dataverse original is pending (decision D-031).**
>
> Run `161b682e40d1`, generated 2026-12-24 by `python run_pipeline.py` (stage `snapshots_inactivity`). Aggregates only. The 2021 results are a retrospective benchmark, not a blind holdout (decision D-019).

## 1. Definitions

- **Snapshots:** October 31 of 2019–2022 (2022 is scoring-only: no outcomes yet) and September 30 of 2019–2021 (sensitivity). History tables read only purchases on or before the snapshot; outcome tables only purchases after it.
- **Eligibility:** an account with a purchase in the 12 calendar months ending on the snapshot; a relationship (account × category) with a purchase in the category in that window, in a category with at least 100 shoppers in the window.
- **Inactive at T:** days since the last purchase ≥ T. **Active elsewhere:** any purchase, uncategorized included, in the last 90 days.
- **Return / non-return:** a purchase (in the category, or anywhere for accounts) in the 12 calendar months after the snapshot. For October 2019 that window contains February 29, 2020, so it has 366 days; an exact 365-day version is kept for comparison (decision D-044).
- **Labels (decision D-046):** every table says which category labels it uses. **Merged gift-card labels** count every gift-card candidate under one gift-card category (D-035) and give the main figures; **original labels** are the labels as delivered and are the basis of the reference figures. Account-level figures do not use category labels.

## 2. Snapshot overview

Relationship level, inactive = 90+ days; both label versions.

| Snapshot | Labels | Eligible relationships | Eligible accounts | Inactive relationships | Accounts with an inactive category | … active elsewhere | Inactive relationships active elsewhere | Inactive that returned | Holiday returns |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2019-09-30 | merged gift-card labels | 98,899 | 4,367 | 65,857 | 4,185 | 3,551 (84.9%) | 62,734 (95.3%) | 20,595 | 6,634 |
| 2019-10-31 | merged gift-card labels | 101,283 | 4,389 | 68,655 | 4,204 | 3,559 (84.7%) | 65,339 (95.2%) | 21,836 | 6,934 |
| 2020-09-30 | merged gift-card labels | 154,586 | 4,634 | 100,727 | 4,487 | 3,982 (88.7%) | 97,833 (97.1%) | 31,045 | 9,684 |
| 2020-10-31 | merged gift-card labels | 161,143 | 4,648 | 105,342 | 4,517 | 4,025 (89.1%) | 102,383 (97.2%) | 32,154 | 9,971 |
| 2021-09-30 | merged gift-card labels | 199,166 | 4,787 | 138,303 | 4,700 | 4,217 (89.7%) | 134,538 (97.3%) | 39,716 | 12,438 |
| 2021-10-31 | merged gift-card labels | 198,782 | 4,803 | 136,948 | 4,713 | 4,234 (89.8%) | 133,265 (97.3%) | 39,528 | 12,267 |
| 2022-10-31 | merged gift-card labels | 203,714 | 4,853 | 139,364 | 4,755 | 4,278 (90.0%) | 135,482 (97.2%) | scoring only | – |
| 2019-09-30 | original labels | 98,923 | 4,365 | 65,891 | 4,183 | 3,550 (84.9%) | 62,767 (95.3%) | 20,586 | 6,619 |
| 2019-10-31 | original labels | 101,302 | 4,387 | 68,674 | 4,201 | 3,557 (84.7%) | 65,359 (95.2%) | 21,807 | 6,908 |
| 2020-09-30 | original labels | 154,833 | 4,633 | 100,925 | 4,487 | 3,983 (88.8%) | 98,021 (97.1%) | 31,064 | 9,672 |
| 2020-10-31 | original labels | 161,415 | 4,648 | 105,551 | 4,519 | 4,027 (89.1%) | 102,584 (97.2%) | 32,182 | 9,971 |
| 2021-09-30 | original labels | 199,713 | 4,787 | 138,734 | 4,702 | 4,219 (89.7%) | 134,954 (97.3%) | 39,713 | 12,427 |
| 2021-10-31 | original labels | 199,340 | 4,803 | 137,402 | 4,717 | 4,238 (89.8%) | 133,707 (97.3%) | 39,527 | 12,260 |
| 2022-10-31 | original labels | 204,410 | 4,852 | 139,926 | 4,760 | 4,283 (90.0%) | 136,031 (97.2%) | scoring only | – |

Account level (90+ days without any purchase; category labels not used):

| Snapshot | Eligible accounts | Inactive 90+ days | Returned within 12 months | Non-return precision |
| --- | ---: | ---: | ---: | ---: |
| 2019-09-30 | 4,435 | 679 | 581 | 14.4% |
| 2019-10-31 | 4,459 | 686 | 589 | 14.1% |
| 2020-09-30 | 4,668 | 527 | 470 | 10.8% |
| 2020-10-31 | 4,682 | 514 | 454 | 11.7% |
| 2021-09-30 | 4,809 | 499 | 424 | 15.0% |
| 2021-10-31 | 4,826 | 497 | 423 | 14.9% |

Every participant held an active account in 2022–2023, so account-level return rates are inflated by design (decision D-004); the relationship level carries the main findings.

## 3. Inactivity thresholds, 2021-10-31

| Level | Labels | Threshold (days) | Eligible | Flagged | Flagged and returned | Non-return precision | Recall | Prevalence | Lift |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| relationship | merged gift-card labels | 30 | 198,782 | 175,092 | 55,454 | 68.33% | 91.2% | 66.0% | 1.04 |
| relationship | merged gift-card labels | 60 | 198,782 | 155,480 | 46,806 | 69.90% | 82.9% | 66.0% | 1.06 |
| relationship | merged gift-card labels | 90 | 198,782 | 136,948 | 39,528 | 71.14% | 74.3% | 66.0% | 1.08 |
| relationship | merged gift-card labels | 120 | 198,782 | 121,022 | 33,769 | 72.10% | 66.5% | 66.0% | 1.09 |
| relationship | merged gift-card labels | 180 | 198,782 | 89,058 | 23,288 | 73.85% | 50.1% | 66.0% | 1.12 |
| relationship | merged gift-card labels | 270 | 198,782 | 45,818 | 11,167 | 75.63% | 26.4% | 66.0% | 1.15 |
| relationship | original labels | 30 | 199,340 | 175,623 | 55,443 | 68.43% | 91.2% | 66.1% | 1.04 |
| relationship | original labels | 60 | 199,340 | 155,984 | 46,798 | 70.00% | 82.9% | 66.1% | 1.06 |
| relationship | original labels | 90 | 199,340 | 137,402 | 39,527 | 71.23% | 74.3% | 66.1% | 1.08 |
| relationship | original labels | 120 | 199,340 | 121,420 | 33,769 | 72.19% | 66.5% | 66.1% | 1.09 |
| relationship | original labels | 180 | 199,340 | 89,303 | 23,276 | 73.94% | 50.1% | 66.1% | 1.12 |
| relationship | original labels | 270 | 199,340 | 45,986 | 11,167 | 75.72% | 26.4% | 66.1% | 1.15 |
| account | not used | 30 | 4,826 | 1,228 | 1,140 | 7.17% | 88.9% | 2.1% | 3.49 |
| account | not used | 60 | 4,826 | 754 | 671 | 11.01% | 83.8% | 2.1% | 5.37 |
| account | not used | 90 | 4,826 | 497 | 423 | 14.89% | 74.7% | 2.1% | 7.26 |
| account | not used | 120 | 4,826 | 380 | 313 | 17.63% | 67.7% | 2.1% | 8.59 |
| account | not used | 180 | 4,826 | 208 | 164 | 21.15% | 44.4% | 2.1% | 10.31 |
| account | not used | 270 | 4,826 | 70 | 50 | 28.57% | 20.2% | 2.1% | 13.93 |

Inactive relationships whose account was active elsewhere returned to the category at 29.3%, against 14.5% for those whose account was quiet everywhere (merged gift-card labels; original labels: 29.2% and 14.3%). Inactivity in one category is mostly not account-level churn.

## 4. Overdue rules, 2021-10-31

**At each rule's own volume** (merged gift-card labels; rule 7's thresholds were chosen on the 2019 and 2020 snapshots, so 2021 is out of sample for it):

| Rule | Flagged | Flagged non-returners | Non-return precision | Recall | Lift |
| --- | ---: | ---: | ---: | ---: | ---: |
| Rule 1: fixed 90 days | 136,948 | 97,420 | 71.14% | 74.3% | 1.08 |
| Rule 2: fixed 30 days | 175,092 | 119,638 | 68.33% | 91.2% | 1.04 |
| Rule 2: fixed 60 days | 155,480 | 108,674 | 69.90% | 82.9% | 1.06 |
| Rule 2: fixed 120 days | 121,022 | 87,253 | 72.10% | 66.5% | 1.09 |
| Rule 2: fixed 180 days | 89,058 | 65,770 | 73.85% | 50.1% | 1.12 |
| Rule 2: fixed 270 days | 45,818 | 34,651 | 75.63% | 26.4% | 1.15 |
| Rule 3: category median interval | 123,636 | 84,628 | 68.45% | 64.5% | 1.04 |
| Rule 4: category 75th percentile interval | 43,561 | 28,741 | 65.98% | 21.9% | 1.00 |
| Rule 6: customer-specific rhythm (3+ purchase-days) | 123,837 | 84,458 | 68.20% | 64.4% | 1.03 |
| Rule 6 sensitivity: customer-specific rhythm (4+ purchase-days) | 125,475 | 85,098 | 67.82% | 64.9% | 1.03 |
| Rule 7: calibrated category thresholds | 115,946 | 83,132 | 71.70% | 63.4% | 1.09 |

Rule 7 flags 115,946 relationships at 71.70% precision and 63.4% recall. The fixed rule closest in volume (fixed 120 days, 121,022 flagged) reaches 72.10% and 66.5%, so calibrating thresholds by category does not beat a simple fixed threshold. (merged gift-card labels)


**At the 90-day rule's volume** (each ranking flags the same number of relationships; ties at the cut-off scored by expected precision), both label versions:

| Ranking | Expected non-returners (merged gift-card labels) | Precision (merged gift-card labels) | Expected non-returners (original labels) | Precision (original labels) |
| --- | ---: | ---: | ---: | ---: |
| Rule 1: recency (fixed 90 days) | 97,420.0 | 71.14% | 97,875.0 | 71.23% |
| Rule 4: recency / category 75th percentile interval | 93,849.0 | 68.53% | 94,358.3 | 68.67% |
| Rule 5: category-adjusted score (recency / category median interval) | 93,522.5 | 68.29% | 94,025.9 | 68.43% |
| Rule 6: customer-specific overdue score (recency / own rhythm) | 93,295.0 | 68.12% | 93,780.3 | 68.25% |
| Rule 7: recency / calibrated category threshold | 96,768.3 | 70.66% | 97,250.2 | 70.78% |

Same comparison for every evaluated snapshot (non-return precision at the 90-day volume; merged gift-card labels):

| Snapshot | Rule 1 recency | Rule 4 / p75 | Rule 5 / median | Rule 6 own rhythm | Rule 7 calibrated |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2019-09-30 | 68.73% | 67.01% | 67.16% | 67.02% | 68.73% |
| 2019-10-31 | 68.19% | 66.36% | 66.44% | 67.22% | 67.83% |
| 2020-09-30 | 69.18% | 66.51% | 66.48% | 66.76% | 69.21% |
| 2020-10-31 | 69.48% | 66.84% | 66.83% | 66.92% | 69.16% |
| 2021-09-30 | 71.28% | 68.58% | 68.42% | 68.33% | 70.79% |
| 2021-10-31 | 71.14% | 68.53% | 68.29% | 68.12% | 70.66% |

**Why the category-interval rule underperforms the fixed rule.** Ranked by recency relative to the category's median gap, the top relationships are 68.29% non-returners, against 71.14% for plain recency at the same volume (merged gift-card labels). The category median is a pooled gap, dominated by heavy, regular buyers (pet food: 22 days, while half of new pet food buyers take more than 156 days to buy again; Phase 5), so in fast-cycling categories ordinary occasional buyers look badly overdue and fill the top of the ranking even though many of them do come back. Failed approaches are kept, as the specification requires.

### Robustness of the category-interval ranking (2021-10-31)

The official figure uses the specification's rule 5. Seventeen alternative definitions of the category interval are scored the same way at the 90-day volume; the last two use purchases after the snapshot and only bound the range (not admissible).

| # | Interval definition | Expected non-returners (merged gift-card labels) | Precision (merged gift-card labels) | Expected non-returners (original labels) | Precision (original labels) |
| --- | --- | ---: | ---: | ---: | ---: |
| official | official: specification rule 5 (pooled median; category, else department, else overall) | 93,522.5 | 68.29% | 94,025.9 | 68.43% |
| 1 | pooled median, all gaps before the snapshot | 93,484.5 | 68.26% | 93,984.0 | 68.40% |
| 2 | pooled median, gaps ending in the 12-month window | 92,728.0 | 67.71% | 93,200.2 | 67.83% |
| 3 | pooled median, gaps ending in the 22-month window | 92,908.2 | 67.84% | 93,414.2 | 67.99% |
| 4 | pooled median, both purchases in the 12-month window | 96,184.0 | 70.23% | 96,681.2 | 70.36% |
| 5 | pooled median, both purchases in the 22-month window | 95,029.3 | 69.39% | 95,528.5 | 69.52% |
| 6 | discrete median (an observed gap), all gaps | 93,506.4 | 68.28% | 94,017.0 | 68.42% |
| 7 | pooled 75th percentile, all gaps | 93,828.9 | 68.51% | 94,337.0 | 68.66% |
| 8 | pooled mean, all gaps | 94,730.0 | 69.17% | 95,243.0 | 69.32% |
| 9 | per-shopper median, all gaps | 95,099.7 | 69.44% | 95,584.0 | 69.57% |
| 10 | per-shopper median, gaps ending in the 12-month window | 94,822.0 | 69.24% | 95,257.3 | 69.33% |
| 11 | per-shopper median, gaps ending in the 22-month window | 94,860.3 | 69.27% | 95,321.3 | 69.37% |
| 12 | pooled median, gaps of eligible relationships only | 92,747.0 | 67.72% | 93,253.0 | 67.87% |
| 13 | pooled median, gaps of eligible relationships ending in the 12-month window | 92,728.0 | 67.71% | 93,200.2 | 67.83% |
| 14 | pooled median, category if >= 30 repeat shoppers, else overall | 93,557.8 | 68.32% | 94,071.3 | 68.46% |
| 15 | difference instead of ratio: recency minus pooled median | 91,972.0 | 67.16% | 92,502.2 | 67.32% |
| 16 | pooled median over the whole window (includes the outcome year) * | 92,950.2 | 67.87% | 93,444.1 | 68.01% |
| 17 | per-shopper median over the whole window (includes the outcome year) * | 94,665.0 | 69.12% | 95,138.0 | 69.24% |

\* Uses purchases after the snapshot (the whole window). Range of the 17 alternatives — merged gift-card labels: 91,972.0 to 96,184.0 against 97,420 (71.14%) for the 90-day rule, every one below it; original labels: 92,502.2 to 96,681.2 against 97,875 (71.23%) for the 90-day rule, every one below it.

## 5. Extended history

Inactive (90+ days) relationships with exactly one purchase-day in the last 12 months, by whether the category was bought in the 10 months before that window (22-month history). September 2019 has no 22-month history and is excluded. Both label versions; the 365-day column is the basis of the original analysis (D-044).

| Snapshot | Group | Relationships (merged gift-card labels) | Return rate, 12 months (merged gift-card labels) | Return rate, 12 months (original labels) | Return rate, 365 days (original labels) |
| --- | --- | ---: | ---: | ---: | ---: |
| 2019-10-31 | earlier category history | 9,629 | 43.99% | 43.94% | 43.86% |
| 2019-10-31 | no earlier category history | 46,037 | 23.83% | 23.78% | 23.74% |
| 2020-09-30 | earlier category history | 13,584 | 42.95% | 42.82% | 42.82% |
| 2020-09-30 | no earlier category history | 67,748 | 22.81% | 22.82% | 22.82% |
| 2020-10-31 | earlier category history | 13,177 | 42.60% | 42.46% | 42.46% |
| 2020-10-31 | no earlier category history | 71,579 | 22.74% | 22.75% | 22.75% |
| 2021-09-30 | earlier category history | 20,914 | 39.28% | 39.15% | 39.15% |
| 2021-09-30 | no earlier category history | 87,817 | 19.94% | 19.94% | 19.94% |
| 2021-10-31 | earlier category history | 20,632 | 39.10% | 38.96% | 38.96% |
| 2021-10-31 | no earlier category history | 87,156 | 20.24% | 20.23% | 20.23% |

All inactive (90+ days) relationships (merged gift-card labels): share with earlier category history, share with at least 3 purchase-days (eligible for a personal rhythm) on 12 and 22 months of history, share with purchases in earlier calendar years, and share reactivated after a 90-day gap within the rhythm window:

| Snapshot | Inactive relationships | Earlier history | 3+ purchase-days (12 months) | 3+ purchase-days (22 months) | Earlier calendar years | Previously reactivated |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2019-09-30 | 65,857 | – | 5.81% | – | 20.5% | 22.1% |
| 2019-10-31 | 68,655 | 21.6% | 5.93% | 14.37% | 21.6% | 23.9% |
| 2020-09-30 | 100,727 | 20.8% | 6.00% | 13.92% | 29.8% | 31.7% |
| 2020-10-31 | 105,342 | 19.5% | 6.19% | 13.55% | 29.8% | 31.7% |
| 2021-09-30 | 138,303 | 24.3% | 7.15% | 16.66% | 37.8% | 39.2% |
| 2021-10-31 | 136,948 | 24.2% | 7.12% | 16.63% | 38.8% | 40.0% |
| 2022-10-31 | 139,364 | 27.0% | 7.11% | 18.18% | 48.3% | 49.3% |

## 6. Effect of older missing categories

A relationship classed as "no earlier history" may have had earlier purchases that lack a category, and older windows lack categories more often (Phase 2), so the earlier window is less complete for the 2019 snapshot than for 2021. The table shows the missing-category rate in each earlier window (labels not used), the share of "no earlier history" relationships whose account had any uncategorized purchase in it, and the comparison repeated on accounts with no uncategorized purchase in that window (merged gift-card labels).

| Snapshot | Earlier window: records without a category | No earlier history | … account had uncategorized earlier purchases | Return rate with / without history | Same, accounts without uncategorized earlier purchases |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2019-10-31 | 10.8% | 46,037 | 85.1% | 43.99% / 23.83% | 42.07% / 19.54% |
| 2020-09-30 | 8.0% | 67,748 | 83.9% | 42.95% / 22.81% | 39.47% / 19.99% |
| 2020-10-31 | 7.8% | 71,579 | 82.2% | 42.60% / 22.74% | 36.69% / 19.80% |
| 2021-09-30 | 5.9% | 87,817 | 87.3% | 39.28% / 19.94% | 38.09% / 15.95% |
| 2021-10-31 | 5.7% | 87,156 | 86.7% | 39.10% / 20.24% | 35.52% / 16.53% |

On accounts with no uncategorized earlier purchases the gap between relationships with and without earlier history is 16.9–22.5 points, against 18.9–20.2 on all accounts, so missing categories do not explain the earlier-history effect.


## 7. Same-product returns

Inactive (90+ days) relationships that returned: products bought after the snapshot against products bought in the 12-month history window; both label versions. Exact-product repeat is a lower bound on product loyalty: packaging, sizes, flavours, editions and replacement listings change identifiers, and a different identifier is not evidence of dissatisfaction.

| Snapshot | Labels | Returners | With complete identifiers | Same product on the first return date | Same product anywhere in the year | Identical only | Mixed | Different only | Identifiers unavailable |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2019-09-30 | merged gift-card labels | 20,595 | 20,575 | 2,310 (11.2%) | 2,789 (13.56%) | 1,519 | 1,270 | 17,786 | 20 |
| 2019-09-30 | original labels | 20,586 | 20,566 | 2,346 (11.4%) | 2,814 (13.68%) | 1,546 | 1,268 | 17,752 | 20 |
| 2019-10-31 | merged gift-card labels | 21,836 | 21,817 | 2,466 (11.3%) | 3,012 (13.81%) | 1,620 | 1,392 | 18,805 | 19 |
| 2019-10-31 | original labels | 21,807 | 21,788 | 2,503 (11.5%) | 3,034 (13.93%) | 1,648 | 1,386 | 18,754 | 19 |
| 2020-09-30 | merged gift-card labels | 31,045 | 31,039 | 3,735 (12.0%) | 4,589 (14.78%) | 2,616 | 1,973 | 26,450 | 6 |
| 2020-09-30 | original labels | 31,064 | 31,058 | 3,778 (12.2%) | 4,624 (14.89%) | 2,673 | 1,951 | 26,434 | 6 |
| 2020-10-31 | merged gift-card labels | 32,154 | 32,149 | 3,906 (12.1%) | 4,820 (14.99%) | 2,705 | 2,115 | 27,329 | 5 |
| 2020-10-31 | original labels | 32,182 | 32,177 | 3,951 (12.3%) | 4,859 (15.10%) | 2,756 | 2,103 | 27,318 | 5 |
| 2021-09-30 | merged gift-card labels | 39,716 | 39,707 | 4,868 (12.3%) | 5,900 (14.86%) | 3,308 | 2,592 | 33,807 | 9 |
| 2021-09-30 | original labels | 39,713 | 39,704 | 4,912 (12.4%) | 5,936 (14.95%) | 3,343 | 2,593 | 33,768 | 9 |
| 2021-10-31 | merged gift-card labels | 39,528 | 39,520 | 4,830 (12.2%) | 5,860 (14.83%) | 3,273 | 2,587 | 33,660 | 8 |
| 2021-10-31 | original labels | 39,527 | 39,519 | 4,869 (12.3%) | 5,890 (14.90%) | 3,306 | 2,584 | 33,629 | 8 |

## 8. September versus October snapshots

Relationship level, merged gift-card labels.

| Snapshot | Eligible relationships | Inactive 90+ days | Non-return precision | Prevalence |
| --- | ---: | ---: | ---: | ---: |
| 2019-09-30 | 98,899 | 65,857 | 68.73% | 63.54% |
| 2019-10-31 | 101,283 | 68,655 | 68.19% | 63.28% |
| 2020-09-30 | 154,586 | 100,727 | 69.18% | 63.61% |
| 2020-10-31 | 161,143 | 105,342 | 69.48% | 63.92% |
| 2021-09-30 | 199,166 | 138,303 | 71.28% | 66.15% |
| 2021-10-31 | 198,782 | 136,948 | 71.14% | 65.98% |

## 9. Automated checks

| Check | Result | Detail |
| --- | --- | --- |
| history tables use no purchase after the snapshot | pass | 0 rows |
| outcome tables use only purchases inside the outcome window | pass | 0 rows |
| scoring-only snapshots have no outcomes | pass | 0 outcome rows |
| every evaluated relationship has an outcome | pass | 0 missing |
| snapshot category eligibility matches the Phase 3 function | pass | 0 differences |
| leap years: 365-day returns are a subset of 12-month returns | pass | 0 violations; October 2019 outcome window 366 days |
| flagged counts fall as the threshold rises | pass | 0 out of order |
| 90-day ranking at its own volume equals the 90-day rule | pass | 0 mismatches |
| every eligible category has a calibrated threshold (rule 7) | pass | 0 without |
