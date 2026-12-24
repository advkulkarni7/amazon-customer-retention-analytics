# Seasonality (Phase 7)

> **Provisional: based on the Kaggle copy of doi:10.7910/DVN/YGLYDY. The comparison with the Harvard Dataverse original is pending (decision D-031).**
>
> Run `f65f4035548a`, generated 2026-12-24 by `python run_pipeline.py` (stage `seasonality`). Aggregates only; groups under 30 accounts are not shown. Every table states its category-label version (D-046).

## 1. Definitions and retail calendar

- **Holiday period:** November–December. **Index years:** 2018–2021 (complete years), pooled. Rates are customer-category purchase-days per calendar day.
- **Raw holiday index:** November–December rate ÷ January–October rate. **Panel index:** the same, pooled over the panel categories. **Panel-adjusted index:** raw ÷ panel; below 1, the category's share falls in the holidays even if its purchases rise. **Year-normalized index:** the mean of each year's own raw index.
- **Frozen typology:** the holiday-seasonal type was set in Phase 3 from 2018–2020 seasons only (no 2021 outcome data); this phase describes all four complete years, so the indices differ slightly.
- **Retail calendar:** verified promotions (sources in `config.yaml`), Thanksgiving, Black Friday, Cyber Monday, Christmas, and explanatory flags for New Year's Day, Valentine's Day, Easter, Mother's Day, Father's Day, Halloween and the back-to-school window (August 1 – September 15, a labeled convention). Flags explain monthly patterns only; they are never model features or used to attribute demand to an event.

| Event | Dates | Source |
| --- | --- | --- |
| Prime Day | 2018-07-16 – 2018-07-17 | [link](https://press.aboutamazon.com/2018/7/amazon-announces-prime-day-2018-an-epic-day-and-a-half-of-our-best-deals-starting-july-16-with-more-than-one-million-deals-worldwide) |
| Prime Day | 2019-07-15 – 2019-07-16 | [link](https://techcrunch.com/2019/06/24/amazon-prime-day-2019-expands-to-become-a-48-hour-sale-on-july-15-16/) |
| Prime Day | 2020-10-13 – 2020-10-14 | [link](https://press.aboutamazon.com/news-releases/news-release-details/prime-day-deals-revealed-jumpstart-your-holiday-shopping-october) |
| Prime Day | 2021-06-21 – 2021-06-22 | [link](https://press.aboutamazon.com/2021/6/prime-day-arrives-on-june-21-22-two-days-of-epic-savings-on-more-than-2-million-deals-globally) |
| Prime Day | 2022-07-12 – 2022-07-13 | [link](https://fortune.com/2022/06/16/amazon-prime-day-2022-dates-july-12-13) |
| Prime Early Access Sale | 2022-10-11 – 2022-10-12 | [link](https://techcrunch.com/2022/09/26/amazon-is-holding-a-prime-early-access-sale-on-october-11-and-12/) |

## 2. Monthly pattern

Each month's purchase-days per day ÷ that year's purchase-days per day, averaged over 2018–2021 (accounts: category labels not used; panel: merged gift-card labels).

| Month | Account index | Panel index |
| --- | ---: | ---: |
| January | 0.914 | 0.881 |
| February | 0.883 | 0.859 |
| March | 0.911 | 0.898 |
| April | 0.935 | 0.910 |
| May | 0.958 | 0.918 |
| June | 0.984 | 0.964 |
| July | 0.995 | 0.983 |
| August | 0.999 | 0.977 |
| September | 0.976 | 0.950 |
| October | 1.004 | 0.996 |
| November | 1.130 | 1.205 |
| December | 1.303 | 1.447 |

Peak month: December (1.303); lowest: February (0.883). Monthly detail with the retail events of each month: `data/processed/phase7/monthly_seasonality.csv` (local only).

## 3. Holiday indices

Panel categories on both label versions; promotion sensitivity drops verified Prime Day dates from January–October and/or Black Friday to Cyber Monday from November–December.

| Variant | Labels | Panel holiday index | Panel categories | Raw index ≥ 2.0 | Adjusted index ≥ 2.0 | Calendar, adjusted index |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| baseline | original labels | 1.383 | 302 | 38 | 14 | 4.70 |
| baseline | merged gift-card labels | 1.388 | 302 | 38 | 14 | 4.69 |
| excluding Prime Day dates from January-October | original labels | 1.402 | 302 | 40 | 16 | 4.67 |
| excluding Prime Day dates from January-October | merged gift-card labels | 1.407 | 302 | 40 | 16 | 4.65 |
| excluding Black Friday to Cyber Monday from November-December | original labels | 1.330 | 302 | 31 | 14 | 4.74 |
| excluding Black Friday to Cyber Monday from November-December | merged gift-card labels | 1.334 | 302 | 32 | 14 | 4.72 |
| excluding both | original labels | 1.348 | 302 | 34 | 15 | 4.71 |
| excluding both | merged gift-card labels | 1.352 | 302 | 34 | 15 | 4.69 |

Most holiday-concentrated panel categories (merged gift-card labels):

| Category | Raw index | Panel-adjusted | Year-normalized | Share of purchase-days in Nov–Dec |
| --- | ---: | ---: | ---: | ---: |
| HANGING_ORNAMENT | 7.04 | 5.08 | 7.40 | 58.5% |
| CALENDAR | 6.51 | 4.69 | 6.70 | 56.6% |
| APPAREL_GLOVES | 4.44 | 3.20 | 4.68 | 47.1% |
| SLIPPER | 4.12 | 2.97 | 4.57 | 45.2% |
| BOARD_GAME | 4.08 | 2.94 | 4.21 | 45.0% |
| GIFT_WRAP | 3.70 | 2.67 | 3.70 | 42.6% |
| NON_RIDING_TOY_VEHICLE | 3.68 | 2.65 | 4.00 | 42.5% |
| TOY_BUILDING_BLOCK | 3.52 | 2.53 | 3.67 | 41.3% |
| DIGITAL_DEVICE_3 | 3.49 | 2.51 | 4.12 | 41.2% |
| TABLETOP_GAME | 3.34 | 2.40 | 3.45 | 40.1% |
| SWEATSHIRT | 3.28 | 2.36 | 3.45 | 39.7% |
| TOY_FIGURE | 3.22 | 2.32 | 3.40 | 39.2% |

Least holiday-concentrated panel categories (merged gift-card labels); below 1 their share of purchases falls in the holidays:

| Category | Raw index | Panel-adjusted | Year-normalized | Share of purchase-days in Nov–Dec |
| --- | ---: | ---: | ---: | ---: |
| SWIMWEAR | 0.31 | 0.23 | 0.32 | 5.9% |
| SHORTS | 0.45 | 0.32 | 0.47 | 8.3% |
| SANDAL | 0.48 | 0.34 | 0.48 | 8.7% |
| SUNSCREEN | 0.52 | 0.37 | 0.51 | 9.4% |
| ELECTRIC_FAN | 0.52 | 0.37 | 0.52 | 9.4% |
| PESTICIDE | 0.55 | 0.39 | 0.54 | 9.9% |
| COSTUME_OUTFIT | 0.70 | 0.51 | 0.70 | 12.3% |
| FILE_FOLDER | 0.73 | 0.52 | 0.75 | 12.7% |

Featured categories, both label versions (raw index):

| Category | Raw (merged gift-card labels) | Panel-adjusted (merged gift-card labels) | Year-normalized (merged gift-card labels) | Raw (original labels) |
| --- | ---: | ---: | ---: | ---: |
| HANGING_ORNAMENT | 7.04 | 5.08 | 7.40 | 7.03 |
| CALENDAR | 6.51 | 4.69 | 6.70 | 6.51 |
| SLIPPER | 4.12 | 2.97 | 4.57 | 4.12 |
| BOARD_GAME | 4.08 | 2.94 | 4.21 | 4.08 |
| GIFT_WRAP | 3.70 | 2.67 | 3.70 | 3.74 |
| TOY_FIGURE | 3.22 | 2.32 | 3.40 | 3.22 |
| COFFEE_MAKER | 1.78 | 1.28 | 1.82 | 1.78 |
| ABIS_BOOK | 1.51 | 1.09 | 1.51 | 1.52 |
| VACUUM_CLEANER | 1.39 | 1.00 | 1.42 | 1.39 |
| TOILET_PAPER | 1.22 | 0.88 | 1.22 | 1.22 |
| COFFEE | 1.21 | 0.87 | 1.28 | 1.21 |
| SKIN_MOISTURIZER | 1.20 | 0.87 | 1.23 | 1.20 |
| PET_FOOD | 1.13 | 0.81 | 1.14 | 1.13 |
| NUTRITIONAL_SUPPLEMENT | 1.05 | 0.75 | 1.06 | 1.05 |
| MATTRESS | 0.86 | 0.62 | 0.89 | 0.86 |

## 4. Holiday cohorts: same-season retention and seasonal reactivation

Each shopper's first November–December purchase-day in a category during the 2018–2020 seasons (pooled), and returns in the next year. Seasonal reactivation: back in the next November–December without buying in its January–October. Featured categories, both label versions.

| Category | Labels | First holiday buyers | Back in Jan–Feb | Back in Jan–Oct | Back next holiday | Back next holiday after skipping Jan–Oct |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| ABIS_BOOK | original labels | 2,535 | 37.71% | 73.06% | 48.76% | 7.77% |
| ABIS_BOOK | merged gift-card labels | 2,527 | 37.75% | 73.21% | 48.63% | 7.76% |
| BOARD_GAME | original labels | 471 | 4.46% | 18.68% | 16.14% | 10.40% |
| BOARD_GAME | merged gift-card labels | 471 | 4.46% | 18.68% | 16.14% | 10.40% |
| CALENDAR | original labels | 336 | 5.36% | 11.31% | 25.00% | 22.62% |
| CALENDAR | merged gift-card labels | 336 | 5.36% | 11.31% | 25.00% | 22.62% |
| COFFEE | original labels | 496 | 37.10% | 57.26% | 29.64% | 3.43% |
| COFFEE | merged gift-card labels | 496 | 37.10% | 57.26% | 29.64% | 3.43% |
| COFFEE_MAKER | original labels | 231 | 3.90% | 11.26% | 6.06% | 5.19% |
| COFFEE_MAKER | merged gift-card labels | 231 | 3.90% | 11.26% | 6.06% | 5.19% |
| GIFT_WRAP | original labels | 254 | 4.33% | 20.47% | 16.54% | 10.63% |
| GIFT_WRAP | merged gift-card labels | 250 | 4.40% | 21.20% | 16.80% | 10.40% |
| HANGING_ORNAMENT | original labels | 367 | 4.63% | 13.62% | 14.71% | 11.17% |
| HANGING_ORNAMENT | merged gift-card labels | 367 | 4.63% | 13.62% | 14.71% | 11.17% |
| MATTRESS | original labels | 98 | 1.02% | 5.10% | 3.06% | 3.06% |
| MATTRESS | merged gift-card labels | 98 | 1.02% | 5.10% | 3.06% | 3.06% |
| NUTRITIONAL_SUPPLEMENT | original labels | 946 | 44.40% | 73.68% | 35.31% | 2.54% |
| NUTRITIONAL_SUPPLEMENT | merged gift-card labels | 946 | 44.40% | 73.68% | 35.31% | 2.54% |
| PET_FOOD | original labels | 870 | 56.32% | 80.57% | 47.47% | 2.41% |
| PET_FOOD | merged gift-card labels | 870 | 56.32% | 80.57% | 47.47% | 2.41% |
| SKIN_MOISTURIZER | original labels | 778 | 22.75% | 55.27% | 24.29% | 6.30% |
| SKIN_MOISTURIZER | merged gift-card labels | 778 | 22.75% | 55.27% | 24.29% | 6.30% |
| SLIPPER | original labels | 462 | 4.76% | 16.67% | 12.12% | 9.09% |
| SLIPPER | merged gift-card labels | 462 | 4.76% | 16.67% | 12.12% | 9.09% |
| TOILET_PAPER | original labels | 318 | 33.65% | 59.43% | 28.62% | 2.83% |
| TOILET_PAPER | merged gift-card labels | 318 | 33.65% | 59.43% | 28.62% | 2.83% |
| TOY_FIGURE | original labels | 990 | 10.81% | 36.26% | 29.60% | 13.13% |
| TOY_FIGURE | merged gift-card labels | 990 | 10.81% | 36.26% | 29.60% | 13.13% |
| VACUUM_CLEANER | original labels | 174 | 3.45% | 11.49% | 2.30% | 2.30% |
| VACUUM_CLEANER | merged gift-card labels | 174 | 3.45% | 11.49% | 2.30% | 2.30% |

By category type (panel categories, merged gift-card labels; frozen typology):

| Type | First holiday buyers | Back in Jan–Feb | Back next holiday | Back next holiday after skipping Jan–Oct |
| --- | ---: | ---: | ---: | ---: |
| holiday-seasonal | 15,374 | 7.9% | 18.0% | 10.1% |
| infrequent | 8,832 | 4.2% | 5.6% | 3.8% |
| other | 46,030 | 13.3% | 15.6% | 5.5% |
| replenishable | 13,776 | 31.5% | 26.0% | 3.4% |

Of first holiday buyers who came back the next holiday season, 56.1% of holiday-seasonal buyers had not bought in the category in between, against 13.1% of replenishable buyers, who mostly return early (31.5% back in January–February). The holiday-seasonal type is defined by the holiday index alone, so this contrast does not follow from the definition.

## 5. Signature chart data: return probability by days since the last purchase

Share of relationships that return to the category within 12 months, by days since the last purchase (30-day bands) and category type; October 2019, 2020 and 2021 snapshots pooled (merged gift-card labels). Cells under 30 relationships are blank.

| Days since last purchase | holiday-seasonal | infrequent | other | replenishable |
| --- | ---: | ---: | ---: | ---: |
| 0–29 | 43.7% | 22.3% | 49.7% | 73.7% |
| 30–59 | 40.8% | 21.3% | 44.7% | 63.9% |
| 60–89 | 38.3% | 20.5% | 41.2% | 56.2% |
| 90–119 | 36.9% | 19.0% | 38.3% | 51.0% |
| 120–149 | 34.4% | 18.4% | 36.4% | 46.3% |
| 150–179 | 33.3% | 17.1% | 34.0% | 41.9% |
| 180–209 | 31.6% | 16.9% | 31.8% | 39.2% |
| 210–239 | 32.0% | 15.6% | 29.7% | 36.0% |
| 240–269 | 28.7% | 16.2% | 30.4% | 34.8% |
| 270–299 | 27.6% | 16.2% | 29.0% | 32.1% |
| 300–329 | 26.7% | 15.0% | 27.6% | 30.9% |
| 330–359 | 26.7% | 14.6% | 26.8% | 29.0% |
| 360–364 | 26.6% | 14.8% | 24.5% | 29.0% |

Full data for the dashboard chart (every snapshot): `data/processed/phase7/return_probability_by_recency.csv` (local only).

### Single categories: does the curve rise for last year's holiday buyers?

The type curves average many categories, so they could hide a rise among relationships last bought one holiday season earlier (about 300–364 days before an October snapshot). Curves for CALENDAR, HANGING_ORNAMENT (merged gift-card labels, October 2019–2021 pooled); adjacent 30-day bands are merged until each holds at least 30 relationships.

**CALENDAR**

| Days since last purchase | Relationships | Return within 12 months | Return in the next holiday season |
| --- | ---: | ---: | ---: |
| 0–29 | 50 | 28.0% | 12.0% |
| 30–59 | 33 | 18.2% | 9.1% |
| 60–89 | 41 | 26.8% | 4.9% |
| 90–149 | 55 | 32.7% | 18.2% |
| 150–209 | 42 | 35.7% | 14.3% |
| 210–269 | 44 | 25.0% | 9.1% |
| 270–299 | 68 | 25.0% | 13.2% |
| 300–329 | 296 | 37.2% | 28.4% |
| 330–364 | 132 | 39.4% | 31.8% |

**HANGING_ORNAMENT**

| Days since last purchase | Relationships | Return within 12 months | Return in the next holiday season |
| --- | ---: | ---: | ---: |
| 0–29 | 68 | 27.9% | 17.6% |
| 30–59 | 54 | 24.1% | 16.7% |
| 60–89 | 40 | 27.5% | 12.5% |
| 90–119 | 34 | 14.7% | 11.8% |
| 120–179 | 56 | 21.4% | 16.1% |
| 180–239 | 56 | 21.4% | 14.3% |
| 240–269 | 30 | 30.0% | 10.0% |
| 270–299 | 30 | 36.7% | 30.0% |
| 300–329 | 178 | 24.7% | 16.3% |
| 330–364 | 189 | 23.3% | 15.9% |

- **CALENDAR:** the 12-month return rate rises: 27.4% for relationships last bought under 120 days earlier and 37.9% for those last bought 300–364 days earlier.
- **HANGING_ORNAMENT:** the 12-month return rate stays roughly flat: 24.5% for relationships last bought under 120 days earlier and 24.0% for those last bought 300–364 days earlier.

Where a single category's curve rises at 300–364 days, the falling type curve hides it: those shoppers are last year's holiday buyers, many of whom come back for the next holiday season.

## 6. Automated checks

| Check | Result | Detail |
| --- | --- | --- |
| rule-based holidays are in the retail calendar on their computed dates | pass | 0 mismatches |
| every verified promotion day is in the calendar | pass | 12 of 12 days |
| baseline indices use every November-December day of the index years | pass | 244 of 244 days |
| monthly account purchase-days reconcile | pass | 776,421 of 776,421 |
| holiday cohort returns are nested consistently | pass | 0 violations |
