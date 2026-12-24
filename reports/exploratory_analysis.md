# Exploratory analysis (Phase 4)

> **Provisional: based on the Kaggle copy of doi:10.7910/DVN/YGLYDY. The comparison with the Harvard Dataverse original is pending (decision D-031).**
>
> Run `cb66bc248ae1`, generated 2026-12-24 by `python run_pipeline.py` (stage `exploratory_analysis`). Aggregates only. Descriptive results: no causal claims. Customer-level figures describe this sample of volunteers who held active accounts in 2022–2023, not Amazon customers in general. Spending, accounts, purchase-days and units do not use category labels; category figures (categories per account, coverage, departments) use the **merged gift-card labels** (D-035, D-046).

## 1. Purchasing trends (categories per account: merged gift-card labels)

**Comparable January–October periods**

| Year | Active accounts | Purchase-days per account | Spend per purchase-day | Spending (nominal) | Spending (real, Oct 2022 $) | Nominal change | Real change | Categories per account |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2018 | 4,095 | 20.3 | $50.73 | $4,212,107 | $5,000,397 | – | – | 22.9 |
| 2019 | 4,369 | 22.7 | $49.15 | $4,878,112 | $5,690,365 | +15.81% | +13.80% | 25.9 |
| 2020 | 4,630 | 30.7 | $51.05 | $7,251,929 | $8,359,042 | +48.66% | +46.90% | 36.6 |
| 2021 | 4,787 | 34.5 | $53.72 | $8,877,844 | $9,824,087 | +22.42% | +17.53% | 41.6 |
| 2022 | 4,821 | 34.0 | $54.00 | $8,860,129 | $9,044,027 | -0.20% | -7.94% | 41.6 |

**Calendar years**

| Year | Active accounts | Purchase-days per account | Spend per purchase-day | Spending (nominal) | Spending (real, Oct 2022 $) | Nominal change | Real change | Categories per account |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2018 | 4,281 | 24.7 | $52.13 | $5,505,385 | $6,532,226 | – | – | 27.9 |
| 2019 | 4,520 | 28.0 | $50.90 | $6,435,337 | $7,495,554 | +16.89% | +14.75% | 31.8 |
| 2020 | 4,723 | 37.7 | $52.50 | $9,338,034 | $10,746,835 | +45.11% | +43.38% | 44.3 |
| 2021 | 4,862 | 41.6 | $54.93 | $11,120,070 | $12,224,423 | +19.08% | +13.75% | 49.3 |
| 2022 (Jan–Oct only) | 4,821 | 34.0 | $54.00 | $8,860,129 | $9,044,027 | – | – | 41.6 |

Reading these trends: purchase-days per account and categories per account rise sharply from 2020. Part of the rise in categories per account is mechanical: the share of spending without a category falls from 10.4% in 2018 to 1.5% in 2022 (Section 6), so later purchases are more often counted in a named category. Accounts are counted only once they appear (anything first seen after 2018 is "first observed", decision D-034), and every participant held an active account in 2022–2023 (decision D-004).

Monthly detail (active accounts, purchase-days, spending, units, spend per unit, category diversity): `data/processed/phase4/monthly_trends.csv` (local only).

## 2. Inflation adjustment

Real spending is monthly spending × CPI(October 2022) ÷ CPI(month), using CPI-U, all items, not seasonally adjusted (FRED CPIAUCNS), recomputed from the source series. **Limitation:** the general CPI measures the prices of all consumer goods and services, not the products bought on Amazon, so real spending is an approximation.

| Year | Average factor | Lowest month | Highest month |
| --- | ---: | ---: | ---: |
| 2018 | 1.187 | 1.178 | 1.202 |
| 2019 | 1.166 | 1.158 | 1.184 |
| 2020 | 1.152 | 1.144 | 1.162 |
| 2021 | 1.100 | 1.069 | 1.139 |
| 2022 | 1.022 | 1.000 | 1.060 |

The factor falls every year toward 2022. January–October 2019: $4,878,112 nominal is $5,690,365 in October 2022 dollars. (The specification noted an earlier table showing $5.89M real against $4.88M nominal for this period and called it impossible; the recomputed value replaces it.)

## 3. Spending decomposition, January–October 2021 to 2022

Spending = active accounts × purchase-days per account × units per purchase-day × average spend per unit (spending ÷ units). **Average spend per unit is not a price index:** it mixes price changes with changes in what is bought, so a fall can mean a shift toward cheaper items rather than lower prices (decision D-041). Each factor shows its own change and its dollar contribution (additive log-mean form, which sums exactly to the total change); shares of the total change are not used because the total change is close to zero.

**Nominal**

| Factor | 2021 | 2022 | Change | Log points | Dollar contribution |
| --- | ---: | ---: | ---: | ---: | ---: |
| active accounts | 4,787 | 4,821 | +0.71% | +0.71 | +$62,770 |
| purchase-days per account | 34.522 | 34.036 | -1.41% | -1.42 | −$125,839 |
| units per purchase-day | 2.496 | 2.446 | -2.02% | -2.05 | −$181,419 |
| average spend per unit | $21.52 | $22.08 | +2.59% | +2.56 | +$226,773 |
| spending | $8,877,844 | $8,860,129 | -0.20% | -0.20 | −$17,714 |

**Real (October 2022 dollars)**

| Factor | 2021 | 2022 | Change | Log points | Dollar contribution |
| --- | ---: | ---: | ---: | ---: | ---: |
| active accounts | 4,787 | 4,821 | +0.71% | +0.71 | +$66,731 |
| purchase-days per account | 34.522 | 34.036 | -1.41% | -1.42 | −$133,780 |
| units per purchase-day | 2.496 | 2.446 | -2.02% | -2.05 | −$192,868 |
| average spend per unit | $23.81 | $22.54 | -5.37% | -5.52 | −$520,143 |
| spending | $9,824,087 | $9,044,027 | -7.94% | -8.27 | −$780,060 |

Sensitivity, gift-card candidates excluded: nominal -0.18%, real -7.93%.

Earlier comparable periods (all valid records):

| Comparison | Nominal change | Real change |
| --- | ---: | ---: |
| January-October 2018 to 2019 | +15.81% | +13.80% |
| January-October 2019 to 2020 | +48.66% | +46.90% |
| January-October 2020 to 2021 | +22.42% | +17.53% |
| January-October 2021 to 2022 | -0.20% | -7.94% |

Factor-level results for every pair: `data/processed/phase4/spending_decomposition.csv` (local only).

## 4. Spending concentration

Accounts with a valid purchase in the 12 months ending on each date, ranked by spending. Top k% = the first ⌈k × accounts⌉ accounts (every group here has more than 30 accounts).

| 12 months ending | Active accounts | Top 1% share | Top 10% share | Top 20% share | Gini |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2019-10-31 | 4,459 | 7.9% | 39.7% | 59.6% | 0.579 |
| 2020-10-31 | 4,682 | 7.5% | 38.4% | 57.6% | 0.557 |
| 2021-10-31 | 4,826 | 7.7% | 37.5% | 56.3% | 0.543 |
| 2022-10-31 | 4,867 | 7.9% | 37.6% | 56.7% | 0.546 |

**Outlier sensitivity (A10), 12 months ending 2022-10-31.** Caps on record-level purchase value, in October 2022 dollars, over all valid records: p99 = $205.04, p99.9 = $664.20.

| Variant | Total spending | Top 1% | Top 10% | Top 20% | Gini |
| --- | ---: | ---: | ---: | ---: | ---: |
| original (nominal) | $11,102,355 | 7.9% | 37.6% | 56.7% | 0.546 |
| original (real) | $11,444,364 | 7.8% | 37.5% | 56.7% | 0.546 |
| excluding flagged records (real) | $11,431,539 | 7.8% | 37.5% | 56.6% | 0.546 |
| winsorized at p99 (real) | $10,642,057 | 7.5% | 36.6% | 55.8% | 0.537 |
| winsorized at p99.9 (real) | $11,238,201 | 7.6% | 37.1% | 56.2% | 0.542 |

## 5. Top-spender persistence

Share of the top 10% of accounts (by spending over 12 months, real October 2022 dollars, because the comparison spans years) still in the top group over the next 12 months.

| Base 12 months ending | Next 12 months ending | Top accounts | Still active | Still in the top group | Persistence |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2019-10-31 | 2020-10-31 | 446 | 445 | 267 | 59.9% |
| 2020-10-31 | 2021-10-31 | 469 | 469 | 297 | 63.3% |
| 2021-10-31 | 2022-10-31 | 483 | 483 | 302 | 62.5% |

Every participant held an active account when the data were collected (November 2022 – March 2023), so "still active" is inflated by design (selection bias, decision D-004).

## 6. Category coverage (merged gift-card labels)

Share of spending by category group (merged gift-card labels; the panel figure of 63.39% uses the original labels, see the category framework report).

| Period | Panel categories | Other named categories | Uncategorized |
| --- | ---: | ---: | ---: |
| 2018 | 62.7% | 26.9% | 10.4% |
| 2019 | 63.8% | 28.2% | 7.9% |
| 2020 | 62.6% | 30.9% | 6.5% |
| 2021 | 64.2% | 31.5% | 4.3% |
| 2022 (Jan–Oct) | 66.0% | 32.5% | 1.5% |
| whole window | 64.0% | 30.5% | 5.6% |

## 7. Department contribution, January–October 2021 to 2022 (merged gift-card labels)

Departments: owner-approved mapping (decision D-038). The fall in "Uncategorized" reflects more complete category labels in 2022, not lower demand; part of the rise in other departments is the same effect.

| Department | Spending 2021 | Spending 2022 | Share 2022 | Dollar change | Change |
| --- | ---: | ---: | ---: | ---: | ---: |
| Home & Kitchen | $1,463,755 | $1,471,219 | 16.6% | +$7,463 | +0.5% |
| Clothing, Shoes & Jewelry | $939,436 | $1,041,554 | 11.8% | +$102,118 | +10.9% |
| Electronics | $852,728 | $879,608 | 9.9% | +$26,880 | +3.2% |
| Health & Wellness | $614,622 | $641,721 | 7.2% | +$27,099 | +4.4% |
| Grocery & Gourmet Food | $531,859 | $588,903 | 6.6% | +$57,044 | +10.7% |
| Computers & Accessories | $628,445 | $534,363 | 6.0% | −$94,082 | -15.0% |
| Beauty & Personal Care | $450,367 | $512,657 | 5.8% | +$62,290 | +13.8% |
| Tools & Home Improvement | $457,673 | $480,958 | 5.4% | +$23,285 | +5.1% |
| Pet Supplies | $371,245 | $406,646 | 4.6% | +$35,401 | +9.5% |
| Sports & Outdoors | $248,244 | $259,780 | 2.9% | +$11,536 | +4.6% |
| Gift Cards & Digital | $258,141 | $255,383 | 2.9% | −$2,758 | -1.1% |
| Books, Music & Movies | $273,301 | $235,014 | 2.7% | −$38,288 | -14.0% |
| Toys & Games | $199,095 | $203,551 | 2.3% | +$4,455 | +2.2% |
| Household Supplies | $175,629 | $203,400 | 2.3% | +$27,771 | +15.8% |
| Patio, Lawn & Garden | $182,978 | $187,981 | 2.1% | +$5,002 | +2.7% |
| Office & School Supplies | $167,199 | $173,375 | 2.0% | +$6,177 | +3.7% |
| Automotive | $129,294 | $150,253 | 1.7% | +$20,959 | +16.2% |
| Uncategorized | $429,472 | $130,324 | 1.5% | −$299,148 | -69.7% |
| Other / unmapped | $114,672 | $115,648 | 1.3% | +$976 | +0.9% |
| Arts, Crafts & Sewing | $103,763 | $109,827 | 1.2% | +$6,065 | +5.8% |
| Video Games | $114,069 | $98,954 | 1.1% | −$15,116 | -13.3% |
| Baby | $64,107 | $74,384 | 0.8% | +$10,277 | +16.0% |
| Party, Gifting & Seasonal | $63,499 | $73,412 | 0.8% | +$9,912 | +15.6% |
| Musical Instruments | $44,251 | $31,217 | 0.4% | −$13,034 | -29.5% |

Largest dollar changes among panel categories (each with at least 30 shoppers): rises: PET_FOOD +$26,086; DRESS +$17,691; VACUUM_CLEANER +$15,730; SANDAL +$13,154; SHOES +$11,943. Falls: NOTEBOOK_COMPUTER −$45,006; ABIS_BOOK −$24,126; CELLULAR_PHONE −$16,277; COMPUTER_DRIVE_OR_STORAGE −$9,616; MONITOR −$9,351.

## 8. Pandemic-era comparison (descriptive; categories and departments: merged gift-card labels)

Comparable 12-month periods starting in March (the U.S. national emergency was declared on 2020-03-13). The periods differ in many ways at once (the sample's tenure, Amazon's offer, prices), so differences are described, not attributed to the pandemic.

| Period | Days | Active accounts | Purchase-days per account | Real spend per purchase-day | Units per purchase-day | Real spending | Categories per account |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Mar 2019 - Feb 2020 (before) | 366 | 4,544 | 29.0 | $58.48 | 2.31 | $7,704,730 | 33.1 |
| Mar 2020 - Feb 2021 (pandemic year 1) | 365 | 4,740 | 39.3 | $60.94 | 2.53 | $11,341,200 | 46.0 |
| Mar 2021 - Feb 2022 (pandemic year 2) | 365 | 4,862 | 41.5 | $59.77 | 2.51 | $12,069,136 | 49.3 |

**Same accounts.** Each pair of consecutive periods restricted to the accounts active in both, so the change is not partly a change in who is in the sample:

| Comparison | Period | Accounts | Purchase-days per account | Real spend per purchase-day | Units per purchase-day | Categories per account | Real spending per account |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Mar 2019 - Feb 2020 (before) vs Mar 2020 - Feb 2021 (pandemic year 1) | Mar 2019 - Feb 2020 (before) | 4,437 | 29.6 | $58.44 | 2.31 | 33.8 | $1,729 |
| Mar 2019 - Feb 2020 (before) vs Mar 2020 - Feb 2021 (pandemic year 1) | Mar 2020 - Feb 2021 (pandemic year 1) | 4,437 | 41.1 | $60.93 | 2.53 | 48.1 | $2,505 |
| Mar 2020 - Feb 2021 (pandemic year 1) vs Mar 2021 - Feb 2022 (pandemic year 2) | Mar 2020 - Feb 2021 (pandemic year 1) | 4,657 | 39.9 | $60.93 | 2.53 | 46.7 | $2,429 |
| Mar 2020 - Feb 2021 (pandemic year 1) vs Mar 2021 - Feb 2022 (pandemic year 2) | Mar 2021 - Feb 2022 (pandemic year 2) | 4,657 | 43.0 | $59.81 | 2.51 | 50.9 | $2,570 |

Share of spending by department (largest eight):

| Department | Mar 2019 - Feb 2020 (before) | Mar 2020 - Feb 2021 (pandemic year 1) | Mar 2021 - Feb 2022 (pandemic year 2) |
| --- | ---: | ---: | ---: |
| Home & Kitchen | 13.9% | 15.7% | 16.4% |
| Electronics | 11.0% | 9.7% | 10.1% |
| Clothing, Shoes & Jewelry | 11.0% | 8.6% | 10.9% |
| Uncategorized | 7.7% | 6.5% | 3.7% |
| Computers & Accessories | 7.6% | 7.2% | 6.9% |
| Health & Wellness | 6.2% | 6.8% | 6.9% |
| Grocery & Gourmet Food | 4.0% | 6.0% | 5.8% |
| Tools & Home Improvement | 4.3% | 4.8% | 5.2% |

## 9. Automated checks

| Check | Result | Detail |
| --- | --- | --- |
| decomposition multiplies back and contributions sum to the change (nominal and real) | pass | largest relative error 1.40e-15 |
| monthly trends reconcile to valid spending | pass | 41258953.83 |
| inflation adjustment factor shrinks every year toward the base year | pass | 1.187 > 1.166 > 1.152 > 1.100 > 1.022 |
| base month factor is 1 | pass | 1.0 |
| concentration shares rise with the group size and stay within 0-1 | pass | 0 inconsistent windows |
| winsorized totals never exceed the original | pass | 0 violations |
| category coverage groups add up to total spending | pass | 0 mismatches |
