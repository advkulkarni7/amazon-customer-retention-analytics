# Category framework (Phase 3)

> **Provisional: based on the Kaggle copy of doi:10.7910/DVN/YGLYDY. The comparison with the Harvard Dataverse original is pending (decision D-031).**
>
> Run `8a79a911adb2`, generated 2026-12-23 by `python run_pipeline.py` (stages `core_model` and `category_framework`). Aggregates only.

## 1. Category panel on both label versions

A category is in the panel if it has at least 100 shoppers in each of 2018, 2019, 2020, 2021 and at least 100 shoppers who bought it in two or more calendar years of the window (2018–2022). Spending share is panel spending over all valid spending, uncategorized included.

| Labels | Named categories | Panel categories | Panel records | Panel spending share |
| --- | ---: | ---: | ---: | ---: |
| Labels as delivered | 1,870 | 302 | 1,179,823 | 63.39% |
| Analysis labels (gift cards under GIFT_CARD) | 1,863 | 302 | 1,187,633 | 63.95% |

Categories entering or leaving the panel when gift cards are relabelled: none.

## 2. Gift-card records moved to GIFT_CARD (decision D-035)

| Delivered label | Labels | Records moved | Spending moved | From panel categories |
| --- | ---: | ---: | ---: | ---: |
| another gift-card label | 5 | 7,748 | $228,580.95 | – |
| a non-gift-card label (mislabelled) | 57 | 4,364 | $124,335.60 | 4,302 |

Gift-card candidates without any delivered label stay uncategorized (no imputation): 2 records.

Panel categories that lose the most records (smaller labels are counted in the totals above only):

| Delivered label | Records moved | Share of the label's records | Panel | Holiday index before | after |
| --- | ---: | ---: | --- | ---: | ---: |
| DOWNLOADABLE_VIDEO_GAME | 3,385 | 62.6% | yes | 1.467 | 1.682 |
| SCREEN_PROTECTOR | 310 | 3.4% | yes | 1.311 | 1.304 |
| ABIS_BOOK | 186 | 0.2% | yes | 1.519 | 1.511 |
| VIDEO_GAME_ACCESSORIES | 167 | 13.6% | yes | 2.139 | 2.303 |
| GREETING_CARD | 126 | 5.2% | yes | 1.737 | 1.573 |
| EARRING | 41 | 1.4% | yes | 1.942 | 1.965 |
| MARKING_PEN | 14 | 0.3% | yes | 1.461 | 1.460 |
| FLASH_MEMORY | 13 | 0.4% | yes | 1.483 | 1.486 |
| OFFICE_PRODUCTS | 10 | 0.3% | yes | 1.050 | 1.054 |
| HEADPHONES | 7 | 0.1% | yes | 1.505 | 1.502 |
| GIFT_WRAP | 7 | 0.4% | yes | 3.744 | 3.703 |
| TOY_FIGURE | 5 | 0.0% | yes | 3.221 | 3.222 |

Raw holiday index: November–December purchase-days per day ÷ January–October purchase-days per day, 2018–2021 pooled.

## 3. Point-in-time category eligibility

Eligible: at least 100 distinct shoppers in the 12 calendar months ending on the reference date (spec Section 12); only purchases on or before that date are read. Function: `core.eligible_categories(ref_date, months, min_shoppers)`.

| Reference date | Eligible categories |
| --- | ---: |
| 2019-09-30 | 364 |
| 2019-10-31 | 368 |
| 2020-09-30 | 502 |
| 2020-10-31 | 518 |
| 2021-09-30 | 601 |
| 2021-10-31 | 595 |
| 2022-10-31 | 609 |

## 4. Category typology (proposal; not yet frozen)

Measures use purchases up to 2021-10-31 only. Holiday index: seasons 2018, 2019, 2020, divided by the same index pooled over a reference panel built from 2018, 2019, 2020, so no November 2021 or later purchase is used. Gap: median over all gaps between consecutive purchase-days. Categories with fewer than 100 shoppers by 2021-10-31 are "other".

Rules, applied in order (amendment A1):

1. **Seasonal:** panel-adjusted holiday index ≥ 1.5.
2. **Replenishable:** repeat share ≥ 0.4, median gap ≤ 90 days and same-product share of repeats ≥ 0.25.
3. **Durable:** median gap > 180 days or repeat share ≤ 0.2.
4. **Other:** everything else; also GIFT_CARD (fixed in config).

| Type | Categories | Panel categories | Records | Share of labelled spending |
| --- | ---: | ---: | ---: | ---: |
| seasonal | 128 | 35 | 161,042 | 12.10% |
| replenishable | 83 | 39 | 384,474 | 14.69% |
| durable | 440 | 55 | 231,158 | 22.09% |
| other | 1,212 | 173 | 871,667 | 51.12% |

By the rule that assigned the type:

| Type | Assigned by | Categories | Panel categories |
| --- | --- | ---: | ---: |
| seasonal | holiday index rule | 128 | 35 |
| replenishable | repeat, gap and same-product rule | 83 | 39 |
| durable | low repeat share rule | 292 | 0 |
| durable | long gap rule | 148 | 55 |
| other | fewer than 100 shoppers by 2021-10-31 | 853 | 0 |
| other | no rule met | 358 | 172 |
| other | fixed as other in config (not merchandise) | 1 | 1 |

Largest panel categories of each type:

- **seasonal:** SOCKS, TOYS_AND_GAMES, DRINKING_CUP, TOY_FIGURE, HAT, BLANKET, TABLETOP_GAME, STRING_LIGHT
- **replenishable:** HEALTH_PERSONAL_CARE, NUTRITIONAL_SUPPLEMENT, SKIN_MOISTURIZER, MEDICATION, SKIN_CLEANING_AGENT, PET_SUPPLIES, PET_FOOD, GROCERY
- **durable:** WEIGH_SCALE, INPUT_MOUSE, BACKPACK, BLANK_BOOK, CLEANING_BRUSH, SPEAKERS, HAIR_BRUSH, WALLET
- **other:** ABIS_BOOK, ELECTRONIC_CABLE, CELLULAR_PHONE_CASE, SHIRT, HEADPHONES, GIFT_CARD, CHARGING_ADAPTER, SHOES

Full measures for every category: [category_typology_proposed.csv](category_typology_proposed.csv).

## 5. Departments (draft for review)

| Department | Categories | Panel categories | Records | Share of labelled spending |
| --- | ---: | ---: | ---: | ---: |
| Home & Kitchen | 264 | 53 | 204,705 | 16.38% |
| Clothing, Shoes & Jewelry | 96 | 36 | 177,906 | 10.96% |
| Electronics | 100 | 25 | 130,407 | 10.79% |
| Computers & Accessories | 53 | 14 | 36,364 | 7.41% |
| Health & Wellness | 57 | 19 | 131,550 | 7.00% |
| Grocery & Gourmet Food | 83 | 19 | 206,203 | 5.70% |
| Beauty & Personal Care | 92 | 39 | 142,998 | 5.38% |
| Tools & Home Improvement | 154 | 19 | 85,124 | 5.14% |
| Pet Supplies | 35 | 12 | 80,873 | 4.26% |
| Books, Music & Movies | 11 | 4 | 98,232 | 3.97% |
| Gift Cards & Digital | 8 | 2 | 42,079 | 3.41% |
| Sports & Outdoors | 119 | 6 | 30,068 | 2.85% |
| Toys & Games | 44 | 7 | 50,593 | 2.84% |
| Office & School Supplies | 46 | 13 | 49,643 | 2.09% |
| Household Supplies | 29 | 12 | 53,008 | 2.03% |
| Patio, Lawn & Garden | 48 | 3 | 22,469 | 1.83% |
| Video Games | 10 | 3 | 11,452 | 1.64% |
| Other / unmapped | 442 | 0 | 11,416 | 1.50% |
| Automotive | 65 | 2 | 17,406 | 1.43% |
| Arts, Crafts & Sewing | 44 | 6 | 33,592 | 1.28% |
| Baby | 23 | 1 | 10,546 | 0.81% |
| Party, Gifting & Seasonal | 28 | 6 | 16,941 | 0.78% |
| Musical Instruments | 12 | 1 | 4,766 | 0.50% |

Every category with its department and the rule that placed it: [department_mapping_draft.csv](department_mapping_draft.csv). Rules: `data/reference/department_rules.yaml`.

## 6. Featured categories (proposal)

| Role | Category | Type | Department | Shoppers |
| --- | --- | --- | --- | ---: |
| durable goods | VACUUM_CLEANER | durable | Home & Kitchen | 1,205 |
| durable goods | COFFEE_MAKER | durable | Home & Kitchen | 1,082 |
| durable goods | MATTRESS | durable | Home & Kitchen | 785 |
| gifting | TOY_FIGURE | seasonal | Toys & Games | 2,166 |
| gifting | BOARD_GAME | seasonal | Toys & Games | 1,106 |
| gifting | GIFT_WRAP | seasonal | Party, Gifting & Seasonal | 852 |
| replenishment | NUTRITIONAL_SUPPLEMENT | replenishable | Health & Wellness | 2,691 |
| replenishment | SKIN_MOISTURIZER | replenishable | Beauty & Personal Care | 2,597 |
| replenishment | PET_FOOD | replenishable | Pet Supplies | 1,998 |
| replenishment | COFFEE | replenishable | Grocery & Gourmet Food | 1,450 |
| replenishment | TOILET_PAPER | replenishable | Household Supplies | 993 |
| seasonality | SLIPPER | seasonal | Clothing, Shoes & Jewelry | 1,230 |
| seasonality | HANGING_ORNAMENT | seasonal | Party, Gifting & Seasonal | 823 |
| seasonality | CALENDAR | seasonal | Office & School Supplies | 785 |

## 7. Automated checks

| Check | Result | Detail |
| --- | --- | --- |
| category_framework: 10-15 featured categories (spec Section 8) | pass | 14 |
| category_framework: eligibility macro and table agree | pass | 0 differences at 2021-10-31 |
| category_framework: every category has one type and one department | pass | 1,863 typed, 1,863 with a department |
| category_framework: every named category in dim_category once | pass | 1,863 rows, 1,863 named categories |
| category_framework: featured categories are panel categories | pass | 14 featured; not in panel: none |
| category_framework: panel assessed for every category on both label versions | pass | source 1,870 of 1,870, analysis 1,863 of 1,863 |
| category_framework: types come from the A1 list | pass | 0 unknown types |
