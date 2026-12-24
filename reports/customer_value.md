# Survey, RFM and customer value (Phase 8)

> **Provisional: based on the Kaggle copy of doi:10.7910/DVN/YGLYDY. The comparison with the Harvard Dataverse original is pending (decision D-031).**
>
> Run `fbf5a26b53f5`, generated 2026-12-24 by `python run_pipeline.py` (stage `survey_rfm_value`). Aggregates only; groups under 30 accounts are not shown, with complementary suppression where a hidden count could be derived. Every table states its category-label version (D-046); most tables here use no category labels.

## 1. Scope and cautions

- **Survey fields:** only the seven approved fields (account sharing, household size, self-reported shopping frequency, state, age group, income bracket, education) are used, for description only. They are never model features (A8).
- **Window:** the survey was answered between November 2022 and March 2023, so survey-to-behaviour comparisons use the latest 12 months (2021-11-01 to 2022-10-31). Every analysed participant is included; those with no purchase in the window count with zero purchase-days and zero spending.
- **Measures:** purchase-days (distinct days with a purchase), spending in nominal dollars, and category diversity (distinct named categories bought, merged gift-card labels). Means are shown beside medians because spending is skewed.
- **Selection bias:** participants volunteered their account histories and were recruited under active-account eligibility requirements. The sample under-represents people aged 55 and over (arXiv 2404.13172), so the age breakdowns describe this sample, not Amazon's customer base.
- **Spending is not profit.** Observed spending is what these accounts paid; it says nothing about margin, returns or true lifetime profitability.
- **Household size is not account sharing.** Both are shown separately; a shared account can sit in any household size.

## 2. Shared and individual accounts

| Group | Participants | Bought in window | Median purchase-days | Mean purchase-days | Median spending | Mean spending | Categories (median / mean) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| individual | 3,537 | 96.4% | 20.0 | 31.05 | $983.41 | $1,661.86 | 26.0 / 37.5 |
| shared | 1,478 | 98.7% | 50.0 | 61.85 | $2,567.27 | $3,534.75 | 63.0 / 73.1 |

Shared accounts are 29.47% of participants. They had more purchase-days (median 50.0 against 20.0). A shared account pools several people's purchases, so higher activity is expected and is not evidence that any one person shops more.

People using the account:

| Group | Participants | Bought in window | Median purchase-days | Mean purchase-days | Median spending | Mean spending | Categories (median / mean) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 (just me!) | 3,537 | 96.4% | 20.0 | 31.05 | $983.41 | $1,661.86 | 26.0 / 37.5 |
| 2 | 1,093 | 98.5% | 46.0 | 57.39 | $2,319.73 | $3,229.07 | 59.0 / 68.4 |
| 3 | 245 | 99.6% | 60.0 | 69.53 | $3,040.77 | $4,070.45 | 67.0 / 80.1 |
| 4+ | 140 | 98.6% | 74.0 | 83.24 | $4,070.42 | $4,983.75 | 87.0 / 97.6 |

Account sharing by household size (row shares; category labels not used):

| Household size | Individual | Shared | Participants |
| --- | ---: | ---: | ---: |
| 1 (just me!) | 1,084 (90.6%) | 113 (9.4%) | 1,197 |
| 2 | 1,069 (67.5%) | 514 (32.5%) | 1,583 |
| 3 | 660 (67.2%) | 322 (32.8%) | 982 |
| 4+ | 724 (57.8%) | 529 (42.2%) | 1,253 |

## 3. Self-reported and observed frequency

| Group | Participants | Bought in window | Median purchase-days | Mean purchase-days | Median spending | Mean spending | Categories (median / mean) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Less than 5 times per month | 3,228 | 96.0% | 16.0 | 23.17 | $792.50 | $1,257.09 | 22.0 / 29.6 |
| 5 - 10 times per month | 1,407 | 98.8% | 55.0 | 61.13 | $2,728.54 | $3,338.98 | 66.0 / 71.9 |
| More than 10 times per month | 380 | 99.2% | 99.0 | 106.48 | $4,969.49 | $6,175.02 | 105.5 / 115.8 |

Self-reported frequency (rows) against observed purchase-days in the same 12 months, banded at the same thresholds (under 60, 60–120, over 120 purchase-days a year). A purchase-day can hold several orders, and the survey asked about habits around the time of answering, so the bands are an approximate check, not a test of honesty:

| Self-reported | Observed < 5/month | Observed 5–10/month | Observed > 10/month | Participants |
| --- | ---: | ---: | ---: | ---: |
| Less than 5 times per month | 2,988 (92.6%) | withheld | <30 | 3,228 |
| 5 - 10 times per month | 767 (54.5%) | 536 (38.1%) | 104 (7.4%) | 1,407 |
| More than 10 times per month | 78 (20.5%) | withheld | withheld | 380 |

Same band: 73.2% of participants. 4 cells hidden.

## 4. Age, income and education (A8)

Descriptive only, latest 12 months; each group has at least 30 accounts or is suppressed. These are not targeting variables and are never model features.

**Age group**

| Age group | Participants | Bought in window | Median purchase-days | Mean purchase-days | Median spending | Mean spending | Categories (median / mean) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 18 - 24 years | 764 | 96.7% | 17.0 | 28.68 | $781.94 | $1,502.83 | 24.0 / 36.0 |
| 25 - 34 years | 1,808 | 96.5% | 24.0 | 35.30 | $1,195.89 | $2,001.07 | 33.0 / 44.7 |
| 35 - 44 years | 1,239 | 97.7% | 33.0 | 46.85 | $1,671.64 | $2,615.07 | 43.0 / 55.0 |
| 45 - 54 years | 677 | 97.3% | 38.0 | 50.50 | $1,855.78 | $2,756.14 | 45.0 / 56.6 |
| 55 - 64 years | 374 | 97.3% | 32.0 | 44.79 | $1,474.25 | $2,399.63 | 39.0 / 50.2 |
| 65 and older | 153 | 98.7% | 35.0 | 42.75 | $1,727.49 | $2,175.28 | 45.0 / 46.5 |

**Income bracket**

| Income bracket | Participants | Bought in window | Median purchase-days | Mean purchase-days | Median spending | Mean spending | Categories (median / mean) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Less than $25,000 | 684 | 95.5% | 18.0 | 27.97 | $781.49 | $1,322.91 | 24.0 / 34.1 |
| $25,000 - $49,999 | 1,185 | 97.6% | 22.0 | 32.53 | $1,044.07 | $1,640.99 | 28.0 / 39.5 |
| $50,000 - $74,999 | 1,061 | 96.8% | 27.0 | 38.21 | $1,308.86 | $2,091.73 | 35.0 / 46.4 |
| $75,000 - $99,999 | 756 | 97.4% | 32.0 | 43.56 | $1,632.73 | $2,426.99 | 42.0 / 52.4 |
| $100,000 - $149,999 | 790 | 97.7% | 41.0 | 52.62 | $2,118.92 | $3,094.17 | 51.0 / 61.7 |
| $150,000 or more | 463 | 97.4% | 45.0 | 56.54 | $2,587.34 | $3,571.44 | 52.0 / 65.4 |
| Prefer not to say | 76 | 93.4% | 22.0 | 31.03 | $906.81 | $1,326.62 | 26.5 / 35.0 |

**Education**

| Education | Participants | Bought in window | Median purchase-days | Mean purchase-days | Median spending | Mean spending | Categories (median / mean) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Some high school or less | 46 | 95.7% | 24.0 | 30.35 | $914.32 | $1,550.42 | 27.5 / 38.9 |
| High school diploma or GED | 1,853 | 97.0% | 22.0 | 35.55 | $1,045.27 | $1,890.46 | 30.0 / 43.4 |
| Bachelor's degree | 2,215 | 96.7% | 29.0 | 41.24 | $1,415.24 | $2,291.48 | 37.0 / 48.8 |
| Graduate or professional degree (MA, MS, MBA, PhD, JD, MD, DDS, etc) | 869 | 97.9% | 37.0 | 47.75 | $1,855.78 | $2,752.31 | 46.0 / 56.5 |
| Prefer not to say | 32 | 96.9% | 25.5 | 35.81 | $1,369.43 | $1,894.96 | 33.0 / 42.8 |

**Household size**

| Household size | Participants | Bought in window | Median purchase-days | Mean purchase-days | Median spending | Mean spending | Categories (median / mean) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 (just me!) | 1,197 | 97.1% | 23.0 | 32.04 | $1,080.67 | $1,802.36 | 29.0 / 39.5 |
| 2 | 1,583 | 97.5% | 30.0 | 41.25 | $1,430.80 | $2,254.11 | 38.0 / 49.2 |
| 3 | 982 | 97.1% | 25.0 | 39.97 | $1,279.35 | $2,164.20 | 35.0 / 47.1 |
| 4+ | 1,253 | 96.3% | 32.0 | 46.58 | $1,568.08 | $2,594.91 | 42.0 / 55.3 |

## 5. State density (brief check)

Tiers from the Kaggle-only density file (higher = its tier 1 'Urban', medium = tier 2 'Suburban', lower = tier 3 'Rural'), matched on the self-reported survey state, not the shipping state.

| Group | Participants | Bought in window | Median purchase-days | Mean purchase-days | Median spending | Mean spending | Categories (median / mean) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| higher density | 2,613 | 97.1% | 28.0 | 40.47 | $1,343.75 | $2,272.81 | 36.0 / 48.4 |
| medium density | 2,030 | 97.0% | 27.0 | 39.58 | $1,313.49 | $2,140.48 | 34.0 / 47.4 |
| lower density | 370 | 97.0% | 27.5 | 40.79 | $1,328.75 | $2,195.43 | 38.0 / 48.2 |
| not matched to a state | 2 | not reported (data-quality count) | – | – | – | – | – |

Participants not matched to a state answered that they did not live in the United States; they are a data-quality count, and no figure about them is reported.

Median purchase-days range from 27.0 to 28.0 across the tiers shown. A whole state is too coarse a unit to separate urban from rural shopping, so geographic analysis is deferred (spec Section 16).

**Shipping state is not a measure of residence:** 2,686 of 4,952 shoppers with a shipping state (54.2%) shipped to more than one of the 50 states and DC (Puerto Rico and other territories are left out of this count). Gifts, workplaces, moves and shared accounts all produce several states.

## 6. RFM segments

- **Inputs** at each October snapshot (accounts with a purchase in the 12 months before it): recency = days since the last purchase; frequency = purchase-days in the 12 months; monetary = spending in the 12 months in real October 2022 dollars (A5).
- **Scores 1–5** from fixed boundaries: the 20th, 40th, 60th, 80th percentiles of the 2020-10-31 snapshot (discrete percentiles, so every boundary is an observed value). A value above a boundary moves up a score; tied values always get the same score, so score groups are not exactly fifths. Fixing the boundaries means inflation and later growth do not move accounts by themselves.
- **Segments** are assigned in priority order, first match wins, so each account is in exactly one:

| Segment | Rule (R, F, M scores) |
| --- | --- |
| Champions | R ≥ 4, F ≥ 4, M ≥ 4 |
| Loyal regulars | R ≥ 3, F ≥ 4 |
| High spenders, less recent | R ≤ 2, M ≥ 4 |
| Recent light buyers | R ≥ 4, F ≤ 2 |
| Steady | R ≥ 3 |
| Less recent | R ≤ 2 |

| Boundary | Recency (days) | Purchase-days | Real spending |
| --- | ---: | ---: | ---: |
| 20th percentile | 2 | 7 | $348.10 |
| 40th percentile | 6 | 17 | $919.26 |
| 60th percentile | 15 | 32 | $1,800.74 |
| 80th percentile | 44 | 59 | $3,380.05 |

R ≤ 2 means more than 15 days since the last purchase at the snapshot, often an ordinary gap between orders, so segments on that side are named 'less recent': segment names describe RFM position only, not a churn prediction, and no account is treated as permanently lost.

Segment mix (category labels not used):

| Segment | Oct 2019 | Oct 2020 | Oct 2021 | Oct 2022 |
| --- | ---: | ---: | ---: | ---: |
| Champions | 763 (17.1%) | 1,147 (24.5%) | 1,336 (27.7%) | 1,331 (27.3%) |
| Loyal regulars | 437 (9.8%) | 527 (11.3%) | 619 (12.8%) | 664 (13.6%) |
| High spenders, less recent | 206 (4.6%) | 252 (5.4%) | 320 (6.6%) | 241 (5.0%) |
| Recent light buyers | 297 (6.7%) | 276 (5.9%) | 223 (4.6%) | 238 (4.9%) |
| Steady | 856 (19.2%) | 867 (18.5%) | 761 (15.8%) | 826 (17.0%) |
| Less recent | 1,900 (42.6%) | 1,613 (34.5%) | 1,567 (32.5%) | 1,567 (32.2%) |

Because the boundaries are fixed, segment shares move with real activity: Champions were 17.1% of accounts with a purchase in the 12 months to 2019-10-31 and 27.3% at 2022-10-31.

Profile at 2021-10-31 (real dollars):

| Segment | Accounts | Share of real spending | Shared accounts | Median recency (days) | Median purchase-days | Median real spending |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Champions | 1,336 | 59.8% | 51.0% | 2 | 78 | $4,290.01 |
| Loyal regulars | 619 | 15.1% | 40.2% | 9 | 49 | $2,348.76 |
| High spenders, less recent | 320 | 8.2% | 26.9% | 25 | 37 | $2,718.94 |
| Recent light buyers | 223 | 1.2% | 11.7% | 3 | 11 | $529.15 |
| Steady | 761 | 8.0% | 21.3% | 7 | 22 | $1,114.32 |
| Less recent | 1,567 | 7.6% | 15.5% | 54 | 9 | $469.99 |

**Migration** to the next October snapshot (row shares). Accounts with no purchase in the 12 months before the next snapshot move to the lapsed state, so no account disappears. Lapsed means inactive for a year, not permanently churned.

*Oct 2019 → Oct 2020*

| From \ to | Champions | Loyal regulars | High spenders, less recent | Recent light buyers | Steady | Less recent | Lapsed | Accounts |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Champions | 556 (72.9%) | 124 (16.3%) | 43 (5.6%) | <30 | <30 | <30 | <30 | 763 |
| Loyal regulars | 231 (52.9%) | 116 (26.5%) | 34 (7.8%) | <30 | withheld | <30 | <30 | 437 |
| High spenders, less recent | 59 (28.6%) | 31 (15.0%) | <30 | <30 | 36 (17.5%) | 50 (24.3%) | <30 | 206 |
| Recent light buyers | 38 (12.8%) | <30 | <30 | <30 | 79 (26.6%) | 126 (42.4%) | <30 | 297 |
| Steady | 153 (17.9%) | withheld | 66 (7.7%) | 44 (5.1%) | 235 (27.5%) | 223 (26.1%) | <30 | 856 |
| Less recent | 93 (4.9%) | 101 (5.3%) | 60 (3.2%) | 159 (8.4%) | 417 (21.9%) | 935 (49.2%) | 135 (7.1%) | 1,900 |

17 cells hidden (under 30 accounts or complementary).

*Oct 2020 → Oct 2021*

| From \ to | Champions | Loyal regulars | High spenders, less recent | Recent light buyers | Steady | Less recent | Lapsed | Accounts |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Champions | 788 (68.7%) | 221 (19.3%) | 75 (6.5%) | <30 | 35 (3.1%) | <30 | <30 | 1,147 |
| Loyal regulars | 246 (46.7%) | 141 (26.8%) | 41 (7.8%) | <30 | 45 (8.5%) | 54 (10.2%) | <30 | 527 |
| High spenders, less recent | withheld | withheld | 42 (16.7%) | <30 | 44 (17.5%) | withheld | <30 | 252 |
| Recent light buyers | <30 | <30 | <30 | <30 | 73 (26.4%) | 136 (49.3%) | <30 | 276 |
| Steady | 134 (15.5%) | 114 (13.1%) | withheld | 38 (4.4%) | 207 (23.9%) | 304 (35.1%) | <30 | 867 |
| Less recent | 73 (4.5%) | 87 (5.4%) | 78 (4.8%) | 138 (8.6%) | 322 (20.0%) | 832 (51.6%) | 83 (5.1%) | 1,613 |

17 cells hidden (under 30 accounts or complementary).

*Oct 2021 → Oct 2022*

| From \ to | Champions | Loyal regulars | High spenders, less recent | Recent light buyers | Steady | Less recent | Lapsed | Accounts |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Champions | 878 (65.7%) | 267 (20.0%) | 88 (6.6%) | <30 | 49 (3.7%) | 48 (3.6%) | <30 | 1,336 |
| Loyal regulars | 245 (39.6%) | 186 (30.0%) | 32 (5.2%) | <30 | 71 (11.5%) | 80 (12.9%) | <30 | 619 |
| High spenders, less recent | 73 (22.8%) | 49 (15.3%) | 34 (10.6%) | <30 | 67 (20.9%) | 82 (25.6%) | <30 | 320 |
| Recent light buyers | <30 | <30 | <30 | <30 | 52 (23.3%) | 120 (53.8%) | <30 | 223 |
| Steady | 81 (10.6%) | 89 (11.7%) | withheld | 42 (5.5%) | 234 (30.7%) | 265 (34.8%) | <30 | 761 |
| Less recent | withheld | withheld | 32 (2.0%) | 136 (8.7%) | 334 (21.3%) | 876 (55.9%) | 95 (6.1%) | 1,567 |

15 cells hidden (under 30 accounts or complementary).

## 7. Customer value and the top spending decile

- **Top decile:** the first ceil(10% × accounts) accounts by spending in the 12 months to each October snapshot (ties broken by account key), among accounts with a purchase in those 12 months.
- **Next-year share:** the decile's share of the same accounts' spending in the following 12 months. **Persistence:** share of the decile still in the top decile of next-year spending among the same accounts. **Declining:** next-year spending below 50% of the base year.
- **Dollars:** these measures compare one year with the next, so the main figures use real October 2022 dollars ('original (real)'), like the RFM scores. Original nominal values reproduce the Section 25 figures and are kept for reconciliation. Sensitivity variants (A10): records flagged as extreme quantities or abnormal prices set to zero, and record values winsorized at the 99th and 99.9th percentiles (real dollars, all valid records). Category labels are not used.

**Main figures (real October 2022 dollars):**

| Snapshot | Accounts | Top decile | Share of spending | Share of next-year spending | Persistence | Shared in decile | Shared share of decile's next-year spending | Declining |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2019-10-31 | 4,459 | 446 | 39.71% | 30.67% | 58.3% | 256 (57.40%) | 63.58% | 11.0% |
| 2020-10-31 | 4,682 | 469 | 38.36% | 31.09% | 62.5% | 281 (59.91%) | 64.67% | 10.2% |
| 2021-10-31 | 4,826 | 483 | 37.44% | 32.35% | 62.3% | 298 (61.70%) | 65.08% | 20.1% |

The top decile held 37.4%–39.7% of its year's spending and 30.7%–32.3% of the same accounts' next-year spending; 58.3%–62.5% stayed in the top decile; 10.2%–20.1% spent less than half as much the next year. The other variants move the base-year share by at most 0.91 points, so the concentration is not an artefact of a few extreme records.

**Reconciliation and sensitivity (all variants):**

| Snapshot | Variant | Accounts | Top decile | Share of spending | Share of next-year spending | Persistence | Shared in decile | Shared share of decile's next-year spending | Declining |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2019-10-31 | original (nominal) | 4,459 | 446 | 39.72% | 30.73% | 58.5% | 257 (57.62%) | 63.68% | 10.8% |
| 2019-10-31 | original (real) | 4,459 | 446 | 39.71% | 30.67% | 58.3% | 256 (57.40%) | 63.58% | 11.0% |
| 2019-10-31 | excluding flagged records (real) | 4,459 | 446 | 39.69% | 30.64% | 58.3% | 256 (57.40%) | 63.56% | 11.0% |
| 2019-10-31 | winsorized at p99 (real) | 4,459 | 446 | 38.79% | 30.88% | 60.5% | 262 (58.74%) | 64.76% | 8.1% |
| 2019-10-31 | winsorized at p99.9 (real) | 4,459 | 446 | 39.35% | 30.65% | 58.7% | 259 (58.07%) | 64.18% | 9.6% |
| 2020-10-31 | original (nominal) | 4,682 | 469 | 38.36% | 31.12% | 62.7% | 282 (60.13%) | 64.71% | 9.0% |
| 2020-10-31 | original (real) | 4,682 | 469 | 38.36% | 31.09% | 62.5% | 281 (59.91%) | 64.67% | 10.2% |
| 2020-10-31 | excluding flagged records (real) | 4,682 | 469 | 38.34% | 31.08% | 62.7% | 281 (59.91%) | 64.73% | 10.0% |
| 2020-10-31 | winsorized at p99 (real) | 4,682 | 469 | 37.74% | 31.21% | 64.6% | 286 (60.98%) | 64.83% | 8.3% |
| 2020-10-31 | winsorized at p99.9 (real) | 4,682 | 469 | 38.05% | 31.10% | 63.5% | 287 (61.19%) | 65.35% | 9.0% |
| 2021-10-31 | original (nominal) | 4,826 | 483 | 37.45% | 32.34% | 62.7% | 296 (61.28%) | 64.90% | 17.6% |
| 2021-10-31 | original (real) | 4,826 | 483 | 37.44% | 32.35% | 62.3% | 298 (61.70%) | 65.08% | 20.1% |
| 2021-10-31 | excluding flagged records (real) | 4,826 | 483 | 37.42% | 32.37% | 62.5% | 297 (61.49%) | 65.02% | 19.9% |
| 2021-10-31 | winsorized at p99 (real) | 4,826 | 483 | 36.88% | 32.41% | 66.7% | 303 (62.73%) | 65.84% | 15.9% |
| 2021-10-31 | winsorized at p99.9 (real) | 4,826 | 483 | 37.20% | 32.24% | 63.8% | 300 (62.11%) | 65.34% | 18.4% |

**Latest top decile (2021-11-01 to 2022-10-31, all 5,015 participants, zero spenders included):** 311 of 502 accounts shared (61.95%), against 29.47% of all participants, 2.10 times their share. Shared accounts pool several people, so this is composition, not a sign that sharers are better customers; targeting on sharing would be unsupported.

## 8. Phase 8 checks

| Check | Result | Detail |
| --- | --- | --- |
| composition covers every analysed participant, including those with no purchase in the window | pass | 5,015 of 5,015 |
| every published demographic group has at least the minimum accounts (smaller groups flagged) | pass | 0 groups flagged incorrectly; minimum 30 |
| each composition dimension partitions the participants | pass | 0 dimensions do not sum to 5,015 |
| every eligible account is in exactly one RFM segment | pass | 18,834 scored of 18,834 eligible account-snapshots; 0 unassigned; 0 duplicated |
| RFM cut-offs come from one snapshot and are in ascending order | pass | 1 cut-off rows |
| migration rows sum to 100% | pass | 0 of 18 rows off |
| no account disappears from the migration matrix (lapsed state included) | pass | 0 segments whose accounts are not all carried forward |
| original nominal base spending and accounts reconcile with the snapshot table | pass | 0 of 3 snapshots differ |

The historical model performance by account type (spec Section 16) is part of the Phase 9 model audit.

