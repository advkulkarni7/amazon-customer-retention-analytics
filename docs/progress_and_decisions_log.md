# Progress and decisions log

Read this at the start of every session. Update it at the end of every phase. Scope: [requirements.md](requirements.md). Plan: [implementation_plan.md](implementation_plan.md).

## Current status

- **Phase 0 (Setup):** exit check passed 2026-12-23.
- **Phase 1 (Get the data):** closed **provisionally** 2026-12-23 on the Kaggle copy (D-031). Harvard Dataverse was still down when work resumed, so the owner approved the Kaggle copy as a provisional source. **Open items:** Harvard-vs-Kaggle comparison, Harvard register entries, dataset version label, license, `fields.csv` check of the survey mapping (see Risks and open items).
- **All results are provisional (D-031):** they are based on the Kaggle copy until the Harvard comparison passes. No numbers go into public materials (README findings, dashboards, resume bullets) until then.
- **Phase 2 (Data quality and cleaning):** exit check passed provisionally on the Kaggle copy 2026-12-23 (run `04fd15ca8459`); flag definitions approved (D-032).
- **Phase 3 (Core tables and categories):** closed 2026-12-23 (run `28e193dad01c`). Keys, references and panel benchmarks pass; typology approved with the owner's changes and frozen (D-037, D-039); featured categories approved (D-038). Department mapping is a working draft, reviewed by the owner during Phase 4.
- **Phase 4 (Exploratory analysis):** exit check passed provisionally on the Kaggle copy 2026-12-23 (run `8a6a97b5fa64`). Phase 4 approved 2026-12-23 with two changes (D-041; same-accounts pandemic comparison); departments approved (D-038).
- **Phase 5 (Retention and purchase cycles):** exit check passed provisionally on the Kaggle copy 2026-12-23 (run `20f4e4bc7dea`); the owner's cross-checks are reproduced exactly. Approved with three report notes (department breadth, types defined by repeat behaviour, the pet food gap paradox), added.
- **Phase 6 (Snapshots and inactivity):** exit check passed provisionally on the Kaggle copy 2026-12-23 (run `af50fd662fb5`). All Section 25 snapshot benchmarks and the owner's cross-checks are reproduced; the unreproduced category-interval figure was retired by the owner and replaced by the specification's rule 5 with a robustness range (D-045). Approved 2026-12-23; reports now label every figure with its label version (D-046).
- **Phase 7 (Seasonality):** exit check passed provisionally on the Kaggle copy 2026-12-23 (run `82dad82b01be`); all Section 25 seasonality benchmarks and the owner's cross-checks reproduced exactly. Approved 2026-12-23 with one check on the signature chart: calendar and hanging-ornament curves added (calendars rise for last year's holiday buyers; ornaments do not).
- **Phase 8 (Survey, RFM and customer value):** exit check passed provisionally on the Kaggle copy 2026-12-23 (run `a998b6350044`). Section 25 account-composition benchmarks and all the owner's cross-checks reproduced exactly (D-049). Approved 2026-12-23 with four points (D-050): less-recent segment names, the lower-density count shown, real dollars for cross-year value comparisons, the calendar curve in the Dashboard 4 export.
- **Phase 9 (Prediction and targeting):** exit check passed provisionally on the Kaggle copy 2026-12-23 (run `f65f4035548a`). Every Section 25 model benchmark and the owner's holiday and context cross-checks reproduced within tolerance (D-051). Approved 2026-12-23 with one change: the replenishable results lead the targeting section, with the type mix of the selections and the population average beside every result (D-052).
- **Phase 10 (Forecasting):** exit check passed provisionally on the Kaggle copy 2026-12-23 (run `fbf5a26b53f5`; 15 stages, 89 checks passed, none failed). The Section 25 blended WAPE and all the owner's cross-checks (315 categories, 12 WAPE values) reproduced exactly (D-053). **Stopped for the owner's go-ahead before Phase 11.**
- **Git:** local repository on branch `main`; commits at the end of every phase (D-028); no remote.

## Phase status

| Phase | Status | Started | Completed | Exit check |
|---|---|---|---|---|
| 0 Setup | Complete | 2026-12-23 | 2026-12-23 | Passed |
| 1 Get the data | Complete, provisional (D-031) | 2026-12-23 | 2026-12-23 | Passed on the Kaggle copy; Harvard comparison open |
| 2 Data quality and cleaning | Complete, provisional (D-031) | 2026-12-23 | 2026-12-23 | Passed on the Kaggle copy |
| 3 Core tables and categories | Complete, provisional (D-031) | 2026-12-23 | 2026-12-23 | Passed on the Kaggle copy; typology frozen |
| 4 Exploratory analysis | Complete, provisional (D-031) | 2026-12-23 | 2026-12-23 | Passed on the Kaggle copy |
| 5 Retention and purchase cycles | Complete, provisional (D-031) | 2026-12-23 | 2026-12-23 | Passed on the Kaggle copy |
| 6 Snapshots and inactivity | Complete, provisional (D-031) | 2026-12-23 | 2026-12-23 | Passed on the Kaggle copy |
| 7 Seasonality | Complete, provisional (D-031) | 2026-12-23 | 2026-12-23 | Passed on the Kaggle copy |
| 8 Survey, RFM and customer value | Complete, provisional (D-031) | 2026-12-23 | 2026-12-23 | Passed on the Kaggle copy |
| 9 Prediction and targeting | Complete, provisional (D-031) | 2026-12-23 | 2026-12-23 | Passed on the Kaggle copy |
| 10 Forecasting | Complete, provisional (D-031); awaiting go-ahead | 2026-12-23 | 2026-12-23 | Passed on the Kaggle copy |
| 11 Campaign economics and experiment | Not started | | | |
| 12 Dashboard data and Tableau guide | Not started | | | |
| 13 Documentation and portfolio | Not started | | | |

## Decisions

| ID | Date | Decision | Rationale or source |
|---|---|---|---|
| D-001 | 2026-12-23 | Harvard Dataverse is the canonical source; the Kaggle copy is used for `us_state_density_tiers.csv` and for source comparison. **Temporarily overridden by D-031** while Harvard Dataverse is down. | Spec Section 3 |
| D-002 | 2026-12-23 | Analysis window is 2018-01-01 to 2022-10-31 (58 months). Every participant is fully observed through 2022-10-31. | arXiv 2404.13172: data collected Nov 2022 – 2023-03-20; participants exported history from 2018-01-01 to the day they took part |
| D-003 | 2026-12-23 | Records dated after 2023-03-20 are treated as suspect until explained; Phase 1 compares Harvard and Kaggle row by row. | Collection stopped 2023-03-20 when Amazon removed the Order History Reports page (arXiv 2404.13172) |
| D-004 | 2026-12-23 | Customer-level return rates are presented as specific to this sample; category-level analysis carries the main findings. | Eligibility required an account usable during Nov 2022 – Mar 2023 (R2) |
| D-005 | 2026-12-23 | September snapshots are run with 12-month models only. | Sept 30, 2019 would need history from Dec 2017 (R3) |
| D-006 | 2026-12-23 | One mutually exclusive category typology from data up to 2021-10-31, assigned seasonal → replenishable → durable → other. Seasonal = panel-adjusted holiday index ≥ 1.5. Same-product share measured from repeats before Nov 2021 only. Cut-offs proposed in Phase 3, signed off, frozen before any 2021 outcome is calculated. | R4, amendment A1 |
| D-007 | 2026-12-23 | One category per account: each approach picks the account's highest-risk eligible category; accounts ranked on that score; volumes count accounts for the policy and pairs for model comparisons. | R5 |
| D-008 | 2026-12-23 | The shared-account headline reports the all-account base rate and the over-representation ratio. | R6 |
| D-009 | 2026-12-23 | Headline 1 uses the 4,803 category-eligible accounts; the 4,826 customer-level figure is given alongside. "Active elsewhere" = any purchase in the last 90 days, uncategorized included. | R7 |
| D-010 | 2026-12-23 | Same-product repeat is calculated on the first return date and anywhere in follow-up. Supported categories for within-category AUC need ≥ 30 returners and ≥ 30 non-returners. Logistic regression: L2, C = 1.0, no tuning. | R8 |
| D-011 | 2026-12-23 | Pandemic and promotion shifts in training, calibration and forecast windows are documented, not corrected. | R9 |
| D-012 | 2026-12-23 | Plain SQL scripts run from Python; dbt is not used. | R10 |
| D-013 | 2026-12-23 | Development stops at every phase check for the owner's go-ahead. | R11 |
| D-014 | 2026-12-23 | Personal purchase rhythm requires ≥ 3 purchase-days (2 gaps); ≥ 4 purchase-days is a sensitivity check. Both the minimum and the rhythm estimate use the 22-month history window; 12-month coverage is also reported. The September 30, 2019 snapshot cannot have 22 months of history, so rule 6 uses its 12-month window there (the September 2020 and 2021 snapshots have 22 months available). **Confirmed by the owner 2026-12-23.** | Amendment A2; Section 14 lists personalized-cycle eligibility under extended history |
| D-015 | 2026-12-23 | The extended-history gain is judged on the paired AUC difference with a customer-bootstrap interval and a ±0.005 tolerance. | Amendment A3 |
| D-016 | 2026-12-23 | Rule-based rankings are scored by expected precision across ties at the cut-off; the fixed seed only produces account lists. | Amendment A4 |
| D-017 | 2026-12-23 | RFM monetary value is scored in real October 2022 dollars against fixed October 2020 cut-offs. | Amendment A5 (about 14% CPI inflation between Oct 2020 and Oct 2022) |
| D-018 | 2026-12-23 | KPI dictionary drafted in Phase 3, finalized in Phase 13. | Amendment A6 |
| D-019 | 2026-12-23 | **The 2021 evaluation is a retrospective benchmark, not a blind holdout.** The 2021 results were seen while the specification was written, so model and feature choices are not independent of 2021 outcomes. All public materials describe it this way. | Amendment A7 |
| D-020 | 2026-12-23 | Benchmark tolerances: counts exact; percentages to stated precision; AUC ±0.010; paired AUC gain ±0.005; precision ±1.0 point; WAPE ±0.5 points. Benchmarks live only in `tests/benchmarks.yaml`. | Implementation plan Section 7 |
| D-021 | 2026-12-23 | 12-month features and outcomes use calendar-month windows; fixed horizons count exact days; February 29 is an ordinary day. | Spec Section 12 |
| D-022 | 2026-12-23 | Only seven survey fields are loaded beyond the key: account sharing, household size, self-reported shopping frequency, state, age group, income bracket, education. Descriptive and audit use only; never model features. Every other field is excluded, with its reason in the utilization matrix. Age, income and education breakdowns of spending, purchase frequency and category diversity use the latest 12 months (Nov 2021 – Oct 2022) and suppress groups under 30 accounts. **Breakdown window confirmed by the owner 2026-12-23.** | Amendment A8; spec Section 16 (survey answered Nov 2022 – Mar 2023) |
| D-023 | 2026-12-23 | The state-density grouping uses self-reported survey state, not shipping state. **Confirmed by the owner 2026-12-23.** | Spec Section 16: shipping state is not a reliable measure of residence |
| D-024 | 2026-12-23 | Four-factor spending decomposition: active accounts × purchase-days per account × units per purchase-day × average price per unit, with average price = total spending ÷ total units so the identity is exact (**confirmed by the owner**). For Jan–Oct 2021 → 2022, nominal and real, each factor is reported with its own change (percent and log points) and its dollar contribution from the additive log-mean (LMDI) form, which sums exactly to the total dollar change. Shares of the total change are not reported, because the nominal total is only about −0.20%. | Amendment A9 as revised by the owner 2026-12-23 |
| D-025 | 2026-12-23 | Outlier sensitivity for concentration and customer value: (1) exclude records flagged in Phase 2 as extreme quantities or abnormal prices; (2) winsorize record-level purchase value at the 99th and 99.9th percentiles, computed in real October 2022 dollars over all valid analysis-window records. Original values remain primary and are used for reconciliation. **Caps on individual purchases in October 2022 dollars confirmed by the owner 2026-12-23.** | Amendment A10 |
| D-026 | 2026-12-23 | Retail calendar adds explanatory flags for New Year's Day, Valentine's Day, Easter, Mother's Day, Father's Day, back-to-school and Halloween. Rule-based dates are computed and tested. Back-to-school is a labeled window convention, **August 1 – September 15**, starting after Prime Day so July promotional spikes (Prime Day 2018: July 16–17; 2019: July 15–16) are not credited to it. These flags explain monthly patterns only; they are never model features or the basis for attributing demand. | Amendment A11 as revised by the owner 2026-12-23 |
| D-027 | 2026-12-23 | Source files are placed unchanged and never modified; the pipeline fingerprints them and records how each was obtained in the source register and README. Harvard files: manual browser download by the owner, original format, into `data/raw/` (Dataverse was down on 2026-12-23). Kaggle copy: the owner's manual download did not reach the project, so on the owner's request it was downloaded from Kaggle's public endpoint (no sign-in) and extracted unchanged into `data/raw/kaggle/`; archive and download record kept in `data/raw/kaggle_archive/`. | Owner instructions 2026-12-23 |
| D-029 | 2026-12-23 | Survey field mapping (Kaggle copy; recheck against the Harvard file and `fields.csv`): account sharing = `Q-amazon-use-howmany`, household size = `Q-amazon-use-hh-size`, shopping frequency = `Q-amazon-use-how-oft`, state = `Q-demos-state`, age group = `Q-demos-age`, income bracket = `Q-demos-income`, education = `Q-demos-education`. The other 15 survey columns are excluded. | Amendment A8; survey header and value labels ("1 (just me!)" for account users) |
| D-030 | 2026-12-23 | D-003 resolved for the Kaggle copy: the 29 records after 2023-03-20 (9 participants) are plausible late or later exports, all outside the analysis window, so no extra exclusion is needed. To be rechecked on the Harvard copy. | Phase 1 date investigation (docs/data_sources.md) |
| D-028 | 2026-12-23 | Git: commit locally at the end of every phase. No remote is created and nothing is pushed until the owner asks. | Owner instruction 2026-12-23 |
| D-031 | 2026-12-23 | **Temporary override of D-001: the Kaggle copy is the provisional analysis source** until the Harvard comparison passes (`sources.analysis_source: kaggle`, `analysis_source_status: provisional`; the configuration refuses any other pairing). Phase 1 closes as provisional. (1) Every result is labelled as based on the Kaggle copy: the label is printed at every run, stored in `meta.pipeline_runs` (`analysis_source`, `source_status`) and carried by every report and export. (2) No numbers go into public materials (README findings, dashboards, resume bullets) until the comparison passes. (3) When Harvard is back, the owner downloads its files; if they differ from the Kaggle copy, the affected phases are rerun. (4) Fallback if the outage lasts: survey question wording comes from the dataset paper and the study website in place of `fields.csv`, with the substitution noted; the license comes from the dataset paper if it states one, otherwise it stays pending; the version label is recorded once Harvard is back. (5) If Harvard is still down at Phase 13, publication is not held back: the README and docs/data_sources.md state that the analysis uses the Kaggle mirror of doi:10.7910/DVN/YGLYDY, which matches the published totals (1,850,717 records, 5,027 participants), and that the comparison with the Harvard original is pending. That statement then replaces rule (2); publishing itself still needs the owner's approval. | Owner instructions 2026-12-23. Spec Section 25 states the benchmarks were calculated from the Kaggle mirror, and the Kaggle copy reproduces the raw totals exactly |
| D-032 | 2026-12-23 | **Record flag definitions** (all in `config.yaml`; flags never remove records). *Repeated source row:* identical text in all eight source columns; every copy flagged; the de-duplicated version keeps the first copy. *Gift-card candidate:* a gift-card category label (GIFT_CARD, ABIS_GIFT_CARD, ELECTRONIC_GIFT_CARD, PHYSICAL_GIFT_CARD, CONSUMABLES_EMAIL_GIFT_CARD, Ecard Gift Certificate) or a title matching `gift card|egift|e-gift|gift code|gift certificate|amazon reload|balance reload` that does not match `holder|envelope|necklace|pendant|bracelet`. "digital code" was dropped from the Phase 0 placeholder pattern because it matched about 4,600 downloadable video games; title matching is needed because the same gift card carries unrelated category labels for different shoppers. *Extreme quantity:* 20 or more units on one record (about the 99.99th percentile). *Abnormal price:* a zero price, or a unit price at least 10× or at most 1/10 of the product's median price, for products with at least 5 valid records, gift cards excluded. **Approved by the owner 2026-12-23.** Confirmed at approval: the 17,409 repeated rows are all copies (6,498 first copies + 10,911 extra copies), and the de-duplicated version drops the 10,911 extra copies (1,726,147 records remain); all 17,022 Amazon balance reloads ("Amazon.com Gift Card Balance Reload", "Amazon Reload", 191 auto-reloads) are flagged, by both category and title. | Spec Section 6; distributions checked on the Kaggle copy before the thresholds were set |
| D-033 | 2026-12-23 | **Typing and quarantine.** Unit prices are exact `DECIMAL(18,2)` (cents) and quantities whole numbers; purchase value = price × quantity in exact decimals. A record is quarantined, with its reason, if it lacks a customer ID, has a missing or unparseable date, price or quantity, a negative price, a price finer than cents, or a quantity that is not a positive whole number. Records outside the analysis window stay in staging with a status (`before_window`, `after_window`), so the raw-to-analysis reconciliation is exact. The analysis version is `stg.purchases_valid`; the de-duplicated sensitivity version is `stg.purchases_dedup`. | Spec Section 6 (exact decimal arithmetic; preserve records) |
| D-034 | 2026-12-23 | **Participants with no observed 2018 purchase (734 of 5,015) are kept.** Anything first seen after 2018 is "first observed", not new. Likely explanation: eligibility ("an account used since at least 2018") was self-reported and not checked against the exported records; these accounts most likely placed no orders in 2018 (or the household ordered on another account), rather than 2018 records being lost. Evidence: their first purchases are spread across every month of 2019–2022 with no pile-up at the start of 2019 (2019: 23–51 per month); they report lower shopping frequency (75.9% "less than 5 times per month" vs 62.4% for participants first seen in 2018) and are active in a median 52% of months after their first purchase (79% for the 2018 group). | Phase 2 investigation; companion paper arXiv 2404.13172 (eligibility criteria) |
| D-035 | 2026-12-23 | **Gift cards under one category in category-level analyses.** Every gift-card candidate (D-032) that has a delivered label is counted under `GIFT_CARD` (the analysis label `category`), whatever its delivered label, so gift cards do not inflate other categories or their holiday indices. The delivered label is kept unchanged in the raw and staging layers and as `source_category` in `core.fact_purchases`. Gift-card candidates without any delivered label (2 records) stay uncategorized, because assigning them would be category imputation (spec Section 6). What moves (Kaggle copy): 7,748 records from five other gift-card labels (consolidation) and 4,364 from 57 non-gift-card labels. Of these 4,364, 3,890 are **third-party stored-value cards for app and game stores**: the 3,385 under DOWNLOADABLE_VIDEO_GAME are all game-store cards that Amazon files under video games (Xbox 1,090, Nintendo 947, PlayStation 549, Roblox 439, League of Legends and VALORANT 213, Blizzard 147), not mislabels, and the rest carry odd labels (309 PlayStation cards under SCREEN_PROTECTOR, 167 under VIDEO_GAME_ACCESSORIES). The genuine mislabels are 238 Amazon gift cards and 236 other brands' gift cards under unrelated labels (books, greeting cards, earrings). **Later phases (approved 2026-12-23):** benchmarks computed on delivered labels (snapshot, seasonality and model figures) are reproduced on delivered labels first, then the analysis-label result is reported. | Owner instructions 2026-12-23 (D-032 approval; Phase 3 approval) |
| D-036 | 2026-12-23 | **Panel definition as reproduced.** Panel = at least 100 shoppers in each of 2018–2021, and at least 100 shoppers who bought the category in two or more calendar years counted over the whole window (2018–2022). Panel spending share = panel spending ÷ all valid spending, uncategorized included. This reading reproduces all three benchmarks exactly (302 categories, 1,179,823 records, 63.39%); counting multi-year shoppers over 2018–2021 only gives 278 categories. The panel is retrospective (descriptive use); point-in-time eligibility for models uses `core.eligible_categories` (spec Sections 8 and 12). | Spec Section 8; tested against the Section 25 benchmarks |
| D-037 | 2026-12-23 | **Typology measures and cut-offs (approved and frozen 2026-12-23).** All measures use purchases up to 2021-10-31. Holiday index: customer-category purchase-days, holiday seasons 2018–2020 (complete years before data_end), divided by the same index over a reference panel built from 2018–2020, so no November 2021 or later purchase is used. (The same purchase-day index on 2018–2021 reproduces the Phase 7 benchmarks exactly: panel index 1.383; 38 and 14 categories ≥ 2.0; calendar 4.70.) **Gap: median over all gaps** between consecutive purchase-days. Why: every gap counts once, so it describes the typical interval in the category's purchase stream, which is what a replenishment policy acts on; it leans toward heavy buyers, who contribute many short gaps. **Sensitivity:** the per-shopper median (each repeat shopper's median gap, then the median across shoppers) moves 158 categories (100 in the panel): 129 other → infrequent, 28 replenishable → other, 1 replenishable → infrequent; no holiday-seasonal category moves. Featured categories that would change: SKIN_MOISTURIZER and TOILET_PAPER (replenishable → other). Cut-offs: holiday-seasonal ≥ 1.5; replenishable = repeat share ≥ 0.40, median gap ≤ 90 days, same-product share ≥ 0.25; infrequent = median gap > 180 days or repeat share ≤ 0.20. `GIFT_CARD` fixed as other (stored value, not merchandise). Categories with fewer than 100 shoppers by 2021-10-31 are other. Result: 128 holiday-seasonal, 83 replenishable, 440 infrequent, 1,212 other (853 for too little history). **Frozen** with `python -m src.freeze_typology` into `data/reference/category_typology_frozen.csv` before any outcome table exists; real runs load that file and fail if a recomputation would differ (0 differences on run `28e193dad01c`). | Amendment A1; owner approval 2026-12-23; reports/category_framework.md |
| D-038 | 2026-12-23 | **Departments and featured categories.** Featured categories (15, all in the panel; approved): replenishment PET_FOOD, COFFEE, NUTRITIONAL_SUPPLEMENT, SKIN_MOISTURIZER, TOILET_PAPER; durable goods (infrequent type) VACUUM_CLEANER, COFFEE_MAKER, MATTRESS; gifting TOY_FIGURE, BOARD_GAME, GIFT_WRAP; seasonality CALENDAR, HANGING_ORNAMENT, SLIPPER; frequent varied purchases (other type) ABIS_BOOK. Departments: **approved by the owner 2026-12-23** (including the 20 flagged panel categories as placed), ordered rules in `data/reference/department_rules.yaml` (owner overrides, exact names, name patterns) place 1,863 categories in 22 departments plus "Other / unmapped" (438 small categories, 1.4% of labelled spending, no panel category). Summary: `reports/department_summary.md` (each department's category count, spending share and five largest categories, plus the 20 judgment calls with the alternative considered). | Spec Section 8; owner approval 2026-12-23 |
| D-039 | 2026-12-23 | **Category type names.** "Seasonal" is renamed **holiday-seasonal**, because the rule only detects November–December peaks, and "durable" is renamed **infrequent**, because the rule (long gap or low repeat share) also captures long-cycle consumables such as water filters. Order and rules unchanged (A1): holiday-seasonal → replenishable → infrequent → other. Labels, configuration keys, code, tests and documents updated; the specification text is unchanged. | Owner instruction 2026-12-23 |
| D-040 | 2026-12-23 | **Phase 4 definitions.** Real dollars: monthly spending × CPI(October 2022) ÷ CPI(month), CPI-U all items NSA, recomputed from the FRED series (general CPI, not Amazon prices). Year-over-year changes compare complete, comparable periods only (January–October for 2022; no calendar-year change for 2022). Decomposition for every consecutive January–October pair, nominal and real, all records and gift cards excluded (D-024). Concentration and persistence: accounts with a valid purchase in the 12 months ending on each October 31 (2019–2022); top k% = the first ⌈k × accounts⌉ by spending, ties broken by account ID; Gini over all such accounts. Outlier sensitivity (A10, D-025): caps at the 99th and 99.9th percentiles of record-level purchase value in October 2022 dollars over all valid records (observed values, `QUANTILE_DISC`), and flagged records removed; every variant ranks the same accounts. Persistence: base-window top 10% still in the next window's top 10%. Pandemic comparison: three comparable 12-month periods starting in March 2019, 2020 and 2021, descriptive only. Department figures use the working draft mapping. | Spec Section 9; amendments A9 and A10 |
| D-041 | 2026-12-23 | **"Average spend per unit", not "average price per unit".** The fourth decomposition factor (spending ÷ units) mixes price changes with changes in what is bought (product mix). The −5.37% real change from January–October 2021 to 2022 does not show that prices fell: customers may have shifted toward cheaper items. Renamed in code, outputs, the KPI dictionary and the plan; D-024's identity is unchanged. | Owner instruction 2026-12-23 (Phase 4 approval) |
| D-042 | 2026-12-23 | **Phase 9 note: replenishable categories that depend on the gap measure.** 29 of the 83 replenishable categories are replenishable only under the median over all gaps: with the per-shopper median, 28 become other and 1 becomes infrequent (the owner's note said 28; the extra one is the move to infrequent). 54 categories are replenishable under both measures. **In Phase 9, the replenishable targeting comparison is also run on these 54 categories**, alongside the frozen 83. | Owner instruction 2026-12-23; Phase 3 sensitivity (reports/category_framework.md) |
| D-043 | 2026-12-23 | **Phase 5 definitions.** Category-adoption cohorts (primary): index = a customer's first observed purchase-day in a category, from 2019-01-01 (2018 is look-back; not an acquisition); event = the next purchase-day in the category; repeat within k days = next purchase-day at most k days after the index (exact days, inclusive). Right-censoring only at 2022-10-31 (every participant observed to then); a horizon that runs past it is NULL, never zero. The cross-check population is adoptions from January 2019 to October 2021 (365 days of follow-up for all). Exact-period retention: share of members buying in the category in the calendar month m months after adoption, among members observable in that month; cumulative repeat: second purchase by the end of month m. Annual first-observed customer cohorts are supplementary (2018 left-censored; cohorts under 30 suppressed). Kaplan–Meier on all adoptions from 2019, censored at the window end, for the panel and the featured categories (implemented in numpy, cross-checked against lifelines). Purchase cycles: interval-weighted (every gap) and customer-weighted (each repeat shopper's median or mean) over the whole window. Reactivation: purchase-day after at least 90 days without one (account level, or in the same panel category). Department retention: first observed purchase-day in a department and the next one in it. Both label versions are computed; analysis labels are primary (D-035). | Spec Section 10; owner's cross-check definitions (2026-12-23) |
| D-044 | 2026-12-23 | **Outcome windows across leap years.** Outcomes use the 12 calendar months after the snapshot (D-021), so the October 2019 outcome window (November 2019 – October 2020) has 366 days. The original analysis measured at least the one-purchase-day comparison over exactly 365 days, which drops returns on October 31, 2020: 43.86% / 23.74% (original) against 43.94% / 23.78% (12 calendar months). The pipeline keeps both flags (`returned_12m`, `returned_365d`); they are identical for the 2020 and 2021 snapshots. Customer-level October 2019 figures are the same either way (589 returning). | Phase 6 cross-check investigation |
| D-045 | 2026-12-23 | **Phase 6 definitions.** Eligibility: account with a purchase in the 12-month history window; relationship with a purchase in the category in that window, in a category with ≥ 100 shoppers in it. Inactive at T: recency ≥ T. Active elsewhere: any purchase, uncategorized included, in the last 90 days (recency ≤ 89). Holiday return: a category purchase in November–December right after the snapshot. Same product: products bought after the snapshot against products bought in the 12-month history window; complete identifiers = no missing product ID in either window. Overdue rules: (1) fixed 90 days; (2) fixed 30–270; (3) recency ≥ category median gap; (4) recency ≥ category 75th-percentile gap; (5) ranking by recency ÷ category median gap; (6) recency ÷ own median gap (≥ 3 purchase-days in the 22-month window, 12-month for September 2019; 4 as sensitivity), else category; (7) category thresholds chosen on the 2019 and 2020 snapshots by Youden's J (sensitivity + specificity − 1 for non-return; ties toward 90 days), needing ≥ 30 returners and ≥ 30 non-returners, else department, else overall, else the fixed rule. Category gaps use every gap ending on or before the snapshot, with ≥ 30 repeat shoppers, else department, else overall. Ranking rules are compared at the 90-day rule's volume with expected precision across ties (A4). **Category-interval figure (closed 2026-12-23 by the owner):** the official figure is the specification's rule 5, recency ÷ category median gap: 94,025.9 correct non-returns at the 90-day volume (68.43%, original labels; 93,522.5 and 68.29% on merged gift-card labels). The owner's earlier 94,406 (68.71%) is retired. Robustness: 17 alternative interval definitions, computed by the pipeline (`mart.category_interval_robustness`: pooled, discrete, per-shopper, mean and 75th-percentile gaps; 12-month, 22-month, all-history and whole-window gaps, the last two using the outcome year and shown only to bound the range; eligible-relationship gaps; fallback variants; a difference score), give 92,502.2–96,681.2 on original labels and 91,972.0–96,184.0 on merged labels, every one below the 90-day rule (97,875 and 97,420). An earlier count in this log said 17 definitions and listed figures from exploration scripts; the pipeline set has 17 alternatives plus the official definition, with the same range. | Spec Sections 11–14; owner's cross-checks and closure (2026-12-23) |
| D-046 | 2026-12-23 | **Label versions in reports and public materials.** Every figure in the reports states its category-label version: **merged gift-card labels** (every gift-card candidate under one category, D-035) or **original labels** (as delivered), or that it does not use category labels. Small differences between the two (for example 71.14% vs 71.23% for the 90-day rule, 68.29% vs 68.43% for rule 5, 39.10% vs 38.96% with earlier history, 14.8% vs 14.90% same-product repeat) come from the gift-card relabelling. **Public materials use the merged-label results as the main figures**; the original-label figures remain the basis of the reproducibility checks. | Owner instruction 2026-12-23 (Phase 6 approval) |
| D-047 | 2026-12-23 | **Retail calendar verified.** Promotional dates checked against published sources before use (spec Section 15), recorded with their source URLs in `config.yaml`: Prime Day July 16–17, 2018 (Amazon press release); July 15–16, 2019 (TechCrunch); October 13–14, 2020 (Amazon press release); June 21–22, 2021 (Amazon press release); July 12–13, 2022 (Fortune); Prime Early Access Sale October 11–12, 2022 (TechCrunch). All match the specification. Rule-based holidays (Easter, Mother's Day, Father's Day, Thanksgiving, Black Friday, Cyber Monday) are computed in `src/retail_calendar.py` and tested against a reference list for 2018–2022. Flags explain monthly patterns only (A11). | Spec Section 15; amendment A11; web verification 2026-12-23 |
| D-048 | 2026-12-23 | **Phase 7 definitions.** Holiday period November–December; index years 2018–2021 pooled; rates are customer-category purchase-days per calendar day. Raw index = Nov–Dec rate ÷ Jan–Oct rate; panel index = the same pooled over the panel categories; panel-adjusted = raw ÷ panel; year-normalized = mean of each year's raw index; counts "≥ 2.0" are over panel categories. Holiday cohorts: each shopper's first Nov–Dec purchase-day in a category during the 2018–2020 seasons; returns in Jan–Feb, Jan–Oct and Nov–Dec of the next year, and in Nov–Dec with no Jan–Oct purchase (seasonal reactivation). Promotion sensitivity drops verified Prime Day dates from Jan–Oct and/or Black Friday to Cyber Monday from Nov–Dec (purchase-days and day counts). Signature chart data: 12-month return rate by 30-day recency band and frozen category type, October snapshots, merged labels. The frozen typology's holiday index used 2018–2020 only (D-037), so it differs slightly from these descriptive indices. | Spec Section 15; owner's cross-check definitions |
| D-049 | 2026-12-23 | **Phase 8 definitions.** *Composition:* the latest 12 months (2021-11-01 to 2022-10-31), every analysed participant (5,015), with zero purchase-days and spending if no purchase in the window; participants without a survey response form their own group (none in the real data). Density tiers come from the Kaggle-only file, matched on the self-reported survey state (tier 1 Urban = higher, 2 Suburban = medium, 3 Rural = lower); the two participants who did not live in the United States are unmatched. *Multi-state shipping* counts distinct shipping states among the 50 states and DC over valid records: 2,686 (2,688 if Puerto Rico counts, because two shoppers shipped to Puerto Rico and one other state). *RFM:* recency, 12-month purchase-days and 12-month spending in real October 2022 dollars at the primary October snapshots; boundaries are the discrete 20th–80th percentiles of the 2020-10-31 snapshot (A5); a value above a boundary moves up a score (recency the other way), so ties get the same score; segments from `config.yaml` in priority order (first match wins), ending with two recency-only catch-alls so every account is assigned. *Migration:* consecutive October snapshots, with a lapsed destination for accounts with no purchase in the 12 months before the next snapshot. *Customer value:* top decile = the first ceil(10% × accounts) by 12-month spending (ties by account key) among accounts with a purchase in the 12 months; next-year share uses the same accounts' next-year spending as the denominator (32.34%; 32.08% over all accounts); persistence = share still in the top decile of next-year spending among the same accounts; declining = next-year spending below half the base year; A10 variants as in Phase 4. *Latest top decile* (Section 25, 61.95%): the first ceil(10% × 5,015) = 502 participants by spending in the latest 12 months, zero spenders included. *Report suppression:* groups under 30 are hidden; where a row or column total is shown, a line with one hidden cell gets a second hidden cell, chosen to close a rectangle (smallest such cell). | Spec Sections 16–17; owner's cross-check definitions; A5, A8, A10 |
| D-050 | 2026-12-23 | **Phase 8 approval changes (owner).** (1) RFM segments: "Slipping" renamed "Less recent" and "High spenders at risk" renamed "High spenders, less recent": with quintile cut-offs R ≤ 2 means only 15+ days since the last purchase, and short inactivity windows mislabel customers. (2) The 2 participants not matched to a state are a data-quality count, not an analytical group: their count is shown (so the lower-density count of 370 is shown too), but no figure about them is ever published; the same applies to participants without a survey response. (3) Cross-year value comparisons use real October 2022 dollars, like the RFM scores: Phase 8 next-year share, persistence and declining accounts (declining in the October 2021 decile: 20.1% real, 17.6% nominal), and Phase 4 top-spender persistence (59.9%, 63.3%, 62.5%; nominal was 60.1%, 63.8%, 62.9%). Nominal values stay as the reconciliation basis for the Section 25 figures (296 of 483; 64.90%). (4) The Dashboard 4 export includes the calendar return curve beside the type curves (Phase 12). | Owner, Phase 8 approval |
| D-051 | 2026-12-23 | **Phase 9 definitions.** *Populations:* relationships in eligible categories inactive for 90+ days at the October snapshot (primary); all eligible relationships as context. *Outcomes:* annual = return to the category in the 12 calendar months after the snapshot (`returned_12m`); holiday = return in the November–December after it. *Features* (history only; each label version's own category labels): behavioral = category recency, 12-month category purchase-days and spending, account recency, account 12-month purchase-days, active category months (distinct months with a category purchase in the 12-month history); category = shoppers, average 12-month purchase-days, repeat share (2+ purchase-days), from the snapshot's own history; extended = earlier 10-month purchase-days and spending; seasonal = November–December purchase-days in the history window, its indicator, a holiday-only indicator, and the category's November–December share of purchase-days. Counts and amounts log1p-transformed; standardized on the training rows. *Models:* logistic regression, L2, C = 1.0 (scikit-learn `alpha = 1/C`), no tuning. *Time design:* the model fitted on 2019 is validated on 2020 and supplies the calibration map; the 2021 figures come from models refitted on 2019 + 2020 (this is the configuration that reproduces every benchmark, including the holiday model's 11.40% mean prediction). *Calibration:* Platt map fitted on the 2019 model's 2020 predictions, with a weak ridge toward the identity (negligible at these sample sizes), applied to the frozen 2019 model and transferred to the refitted model. *Intervals:* 2,000 customer-cluster bootstrap resamples (seed 20221031). *Within-category AUC:* categories with 30+ positives and 30+ negatives for the objective (R8). *Targeting:* rank by likelihood of not returning; one category per account, ties inside an account scored at their average outcome and the concrete pick seeded (A4); volumes 5/10/20% and 500 accounts; baseline = mean over accounts of each account's average non-return; category sets: all eligible, replenishable (frozen 83), replenishable under both gap measures (54, D-042), the four-category benchmark. *Sensitivities:* September snapshots with 12-month models (refit on September 2019 + 2020, evaluated on September 2021); extended-history gain on accounts without uncategorized earlier purchases; performance by account sharing (audit only). | Spec Sections 18–19; implementation plan Phase 9; owner's cross-checks |
| D-052 | 2026-12-23 | **Phase 9 approval change (owner): the targeting headline.** The replenishable results lead (spec Section 19 focuses actionable recommendations on replenishable categories). Frozen typology (75 of the 83 replenishable categories are eligible at the October 2021 snapshot): extended history 88.2% against 72.1% for recency at 500 accounts (+16.1 points; +11.5 to +20.8), population average 64.9% (63.8%–66.0%). Replenishable under both gap measures (50 of 54 eligible): 87.0% against 75.3% (+11.7; +7.2 to +16.0), population average 66.9% (65.5%–68.3%). The all-category 97.6% stays as context only: none of the extended-history model's 500 picks is replenishable (313 infrequent, 102 other, 85 holiday-seasonal), so it is accurate non-return prediction, not a win-back list. Every targeting table now shows the population's average non-return rate with its customer-cluster bootstrap interval (`baseline_ci_low`/`high` in `mart.targeting_policy`); the holiday shopper table gets intervals and the population's average holiday return rate. New `mart.targeting_category_mix` (counts under 30 withheld with complementary suppression; zeros shown). The category sets are still computed in their original order, so the seeded intervals are unchanged. | Owner, Phase 9 approval |
| D-053 | 2026-12-23 | **Phase 10 definitions.** *Measure:* monthly customer-category purchase-days. *Panel:* categories with at least 100 distinct shoppers in each of 2018 and 2019, computed separately for each label version (315 both); eligibility uses no data from the evaluation periods (checked by recomputing the panel without them). *Grid:* every panel category × every month of the window, zero months filled. *Methods* (no fitted parameters, so nothing is tuned on the evaluation periods): previous month, previous-year month, trailing 3-month mean, and 0.5 × previous-year month + 0.5 × moving average, each a rolling one-step-ahead forecast from earlier months. *Metrics:* WAPE = Σ|forecast − actual| ÷ Σ actual; MAE per category-month; bias = Σ(forecast − actual) ÷ Σ actual. *Windows:* 2020, 2021 and January–October 2022, plus each period's November–December and comparable January–October months; monthly; by frozen category type. *Labelling sensitivity* (owner, Phase 9 approval): each month a forecast uses is rescaled to the forecast month's labelled-record share, assuming unlabelled records are spread across categories in proportion to their purchase-days. `mart.fact_forecast` keeps category-month shopper counts so Phase 12 can suppress category-level exports under 30 accounts. | Spec Section 20; implementation plan Phase 10; owner's cross-checks |

## Validation results

### Phase 0 (2026-12-23): passed

Exit check: tests pass on synthetic data; the pipeline runs end to end without real data.

| Check | Result |
|---|---|
| `python -m pytest` | 43 passed (calendar windows 12, config 16, SQL runner 4, fixtures 3, pipeline 5, repository hygiene 3); re-run after amendments A8–A11 were added to the configuration |
| `python run_pipeline.py --dry-run` | Lists all 16 stages across Phases 0–12; 1 implemented, 15 pending |
| `python run_pipeline.py --fixtures` | Succeeded: 8 schemas created, `check_inputs` ran, run logged in `meta.pipeline_runs` |
| `python run_pipeline.py` (real data) | Fails as intended at `check_inputs`: `amazon-purchases.csv` and `survey.csv` not yet in `data/raw/`; exit code 1 |
| `.gitignore` | Raw data, processed outputs, database files, `.venv` and `kaggle.json` ignored; `.gitkeep` placeholders and synthetic fixtures tracked |
| GitHub Actions | Workflow written (`.github/workflows/tests.yml`); not yet run, because the repository has not been pushed |

Built in Phase 0:

- Environment: `.venv` on Python 3.13.3; top-level packages pinned in `requirements.txt` (duckdb 2.0.1, pandas 2.3.3, numpy 2.5.5, pyarrow 27.0.0, scipy 1.18.1, scikit-learn 1.10.0, statsmodels 0.15.0, lifelines 0.30.3, matplotlib 3.11.2, seaborn 0.13.2, openpyxl 3.1.5, PyYAML 6.0.5, pytest 9.2.0).
- `config.yaml` with every analytical parameter, validated on load (window order, month-end snapshots, complete outcome windows for evaluated snapshots, chronological model snapshots, category-type order A1, publication threshold ≥ 30).
- `run_pipeline.py` entry point with a stage registry (`src/stages.py`), SQL runner with `${name}` placeholders (`src/db.py`), date-window helpers (`src/calendar_windows.py`) and the schema bootstrap (`sql/00_create_schemas.sql`: raw, stg, core, snap, outcome, model, mart, meta).
- Synthetic fixtures (`tests/fixtures/`) covering 20 edge cases; benchmark file (`tests/benchmarks.yaml`) with every Section 25 value and the D-020 tolerances, guarded by a test that pipeline code never reads it.
- Committed locally as `1c58c6e` (Phase 0 plus amendments A1–A11).

### Phase 1 (2026-12-23): passed provisionally on the Kaggle copy (D-031)

Exit check: "1,850,717 records and 5,027 participants reproduced or the difference explained; source comparison written up." Met on the Kaggle copy: both totals reproduced exactly, and every record outside the analysis window explained (docs/data_sources.md). The source comparison is written up for the Kaggle copy only; the Harvard half stays open until Harvard Dataverse returns.

Built and verified on synthetic data (2026-12-23):

| Item | Result |
|---|---|
| Stages | `acquire_reference` (CPI download, never overwrites), `register_sources` (SHA-256, MD5, size, timestamp, columns, parsed row count), `audit_raw` (raw text tables with verified `source_row`, purchase profile, date profile, Harvard-vs-Kaggle multiset comparison) |
| SQL | `01_load_raw_file.sql`, `02_profile_raw_purchases.sql`, `03_profile_raw_dates.sql`, `04_compare_copies.sql`; register and profile tables added to `00_create_schemas.sql` |
| Tests | 54 passed, 2 skipped (real-data benchmark checks skip until the real database exists). New tests cover hashing, BOM detection, quoted commas, text-only raw columns, file-order verification, out-of-window counts, exact decimal purchase value, the deliberate fixture differences between the two copies, download failures and crashed-run logging |
| CPI | Downloaded 2026-12-23 from FRED (25,131 bytes, SHA-256 `f6db6288…`); October 2020 / 2021 / 2022 values 260.388 / 276.589 / 298.012 match published figures |
| Robustness fixes | A network timeout on the first CPI attempt crashed the run with a traceback and left the run log at "running". Downloads now retry and fail as a clean stage error; any unexpected error now marks the run as failed before the traceback is shown |

Real data, Kaggle copy (run `594279657c63`, 2026-12-23; details in docs/data_sources.md):

| Check | Result |
|---|---|
| Raw records / participants | 1,850,717 / 5,027: exact match with the benchmarks (`test_benchmarks_real.py` passes for Kaggle) |
| Raw categories / purchase value / units | 1,871 / $44,053,633.12 / 2,014,758: exact match with the first specification |
| Parsing | 0 unparseable dates, prices or quantities; `source_row` verified against the file |
| Window | 0 records before 2018-01-01; 113,659 after 2022-10-31 (= 1,850,717 − 1,737,058); 12 participants with no in-window record (= 5,027 − 5,015) |
| After collection end | 29 records from 9 participants, all outside the window; plausible late exports (D-030) |
| Survey | 5,027 unique IDs; 0 unmatched in either direction; seven approved fields mapped (D-029); account-sharing base rate 29.5% |
| Tests | 55 passed, 1 skipped (Harvard benchmark check) |

Closing the phase provisionally (D-031): the analysis source became a configuration setting (`sources.analysis_source`), required inputs now follow it (a missing Harvard copy no longer stops a Kaggle run), and every run records its source and status. Real run `7bb3e89be38c` on the Kaggle copy succeeded with the same register and profile results. Tests: 60 passed, 1 skipped (Harvard benchmark check).

Open (D-031): Harvard files (browser download), Harvard register entries and benchmark check, Harvard-vs-Kaggle comparison, dataset version label, license, `fields.csv` check of the survey mapping.

### Phase 2 (2026-12-23): passed provisionally on the Kaggle copy (D-031)

Exit check: "Dataset benchmarks reproduced: 1,737,058 records, 5,015 participants, $41,258,953.83, 88,717 missing categories, 776,421 purchase-days, missing-category rates, first-observed counts by year." Every value reproduced exactly on run `04fd15ca8459` (`tests/test_benchmarks_real.py`).

| Benchmark | Pipeline (Kaggle copy) | Result |
|---|---|---|
| Analytical records / participants / months | 1,737,058 / 5,015 / 58 | Exact |
| Analytical spending | $41,258,953.83 | Exact |
| Named categories / missing-category records | 1,870 / 88,717 | Exact |
| Customer purchase-days | 776,421 | Exact |
| Missing-category rate, 2018 / Jan–Oct 2022 | 10.43% / 1.37% | Exact |
| First observed 2018 / 2019 / 2020 / 2021 / 2022 | 4,281 / 388 / 213 / 109 / 24 | Exact |

Built:

| Item | Detail |
|---|---|
| Stages | `clean_purchases` (sql/05, sql/06) and `data_quality_report` (sql/07, column missingness, utilization matrix, checks, report) in `src/quality.py` |
| Staging | `stg.purchases`: every raw record of the analysis source, typed, with a status (valid / before_window / after_window / quarantined), quarantine reason and flags. Views `stg.purchases_valid` (analysis version), `stg.purchases_dedup` (sensitivity version), `stg.purchases_quarantine`. `stg.survey`: key plus the seven approved fields, `is_shared_account` and purchase-presence flags |
| Investigations | 12 aggregate tables in `meta` (summary, flags, missingness by month, missing crosstab, product-category counts, label consistency, category coverage, first observation by year and month, repeated rows, snapshot-window missingness, value ranges, column missingness) |
| Automated checks | 10 checks, all passing: record reconciliation, staging keeps every raw record, unique keys (records and survey), complete valid records, purchase value reconciles to the raw text, monthly totals reconcile, de-duplicated = valid minus extra copies, survey staging holds approved fields only, no undocumented column reaches staging. The stage fails if any check fails |
| Outputs | `reports/data_quality_report.md` and `reports/utilization_matrix.csv` (aggregates only; committed; labelled provisional); review tables in `data/processed/phase2/` (local only). Hand-written matrix entries: `data/reference/utilization_matrix.yaml` (41 columns across purchases, survey, state density and CPI; `fields.csv` pending) |
| Tests | 85 passed, 1 skipped (Harvard raw benchmark). New: 22 fixture tests (`tests/test_quality.py`) and 3 real-data benchmark tests; seven edge-case rows added to both fixture copies (quarantine, title-only gift card, gift-card accessory, video game with a digital code, abnormal promotional price) |

Results (provisional, Kaggle copy; details in the report):

- **Quarantine:** none. Every record has a customer ID, a parseable date, a price in whole cents and a positive whole quantity. All 113,659 excluded records are dated after the window.
- **Flags (valid records):** repeated rows 17,409 in 6,498 groups (10,911 extra copies; $167,986.28, 0.41% of spending); gift-card candidates 38,766 (2.92% of spending; 4,366 found by title only); extreme quantities 228; abnormal prices 203 (mostly promotional prices such as $0.99 smart speakers); together, the A10 outlier set is 431 records ($46,519.59).
- **Missing metadata:** missing category and missing title go together (99.36% of missing-category records also lack a title) and both fall steadily from 2018 to 2022. Product IDs are almost always present (0.04–0.10% missing). Shipping state is missing on about 4.4–4.9% of records in every year.
- **Category labels:** 16,147 of 826,232 labelled products (2.0%) carry more than one category across shoppers, often unrelated ones (gift cards labelled as books, earrings or greeting cards). Within a shopper, no product ever has two categories. 1,043 products have both labelled and unlabelled records; the 2,983 unlabelled records are left unlabelled (no imputation).
- **Older windows:** missing categories make up 8.09% of records in the October 2019 12-month history window and 9.20% in its 22-month window, against 1.52% for October 2022. Phase 6 measures the effect on eligibility and extended-history features.
- **Survey:** 5,027 participants, all matched; 12 have no valid record in the window.

Hypotheses that did not hold (reported per Section 28):

- The Phase 0 gift-card title pattern was expected to identify gift cards; it also matched about 4,600 downloadable video games ("digital code") and was revised (D-032).
- A product ID was expected to carry one category label; across shoppers 2.0% of labelled products carry several, so category stays on the purchase record (as the specification requires) and no product-level category is derived.
- "Every month of the window has records" was first written as a must-pass check; it is a coverage fact, not an integrity rule (it fails on the sparse synthetic data), so it is reported instead (58 of 58 months on the real data).

### Phase 3 (2026-12-23): passed provisionally on the Kaggle copy (D-031)

Exit check: "Unique-key and referential tests pass; panel benchmarks reproduced (302 categories, 1,179,823 records, 63.39%); typology frozen and logged before any 2021 outcome exists."

| Check | Result |
|---|---|
| Unique keys (9 core tables) and referential integrity (7 relationships) | Pass (`meta.core_checks`: 23 core-model checks, including reconciliation of every fact to the staging layer and a complete customer-month grid of 5,015 × 58, plus 7 category-framework checks) |
| Panel on delivered labels | 302 categories, 1,179,823 records, 63.39% of spending: exact match (`test_benchmarks_real.py`) |
| Typology frozen before any 2021 outcome | Measures use data up to 2021-10-31 only (tested: adding a later purchase leaves them unchanged). Approved with the owner's changes and frozen 2026-12-23, before any outcome table exists; real runs load the frozen file and check it against a recomputation (0 differences). |

Built:

| Item | Detail |
|---|---|
| Stages | `core_model` (sql/08) and `category_framework` (sql/09–13) in `src/core_model.py` |
| Core tables | `fact_purchases` (with `source_category` and `category`, D-035), `dim_customer`, `dim_product`, `dim_date`, `dim_category`, `dim_department`, `fact_customer_day` (776,421), `fact_customer_category_day` (1,435,737), `fact_customer_product_day` (1,720,433), `fact_customer_month` (290,870), `fact_category_month` (108,054) |
| Category framework | Panel on both label versions; gift-card relabel effects; point-in-time eligibility (`core.eligible_categories` macro and `core.category_eligibility` for all 7 snapshots: 368 / 518 / 595 / 609 eligible categories in October 2019–2022); typology measures and proposed assignment; draft departments; featured categories |
| Documents | `docs/data_dictionary.md` (grain, keys, relationships, aggregations and every column; a test checks coverage), `docs/kpi_dictionary.md` (draft, A6), `reports/category_framework.md`, `reports/category_typology_proposed.csv`, `reports/department_mapping_draft.csv` (aggregates only; counts for categories with fewer than 30 shoppers are suppressed, and the report's relabel detail lists panel categories only) |
| Tests | 103 passed, 1 skipped. New: 17 fixture tests (`tests/test_core_model.py`: relabelling, keys, grids, panel and eligibility with lowered thresholds, eligibility and typology leakage, A1 order, department rules, dictionary coverage) and the real-data panel benchmark |

Gift-card relabelling (D-035), provisional:

- 12,112 records move to `GIFT_CARD`: 7,748 ($228,580.95) from five other gift-card labels (consolidation) and 4,364 ($124,335.60) from 57 non-gift-card labels (mislabelled), 4,302 of them from panel categories.
- The panel keeps the same 302 categories; panel records rise from 1,179,823 to 1,187,633 and the spending share from 63.39% to 63.95% (records moved into `GIFT_CARD` from labels outside the panel).
- Largest effects: DOWNLOADABLE_VIDEO_GAME loses 3,385 of 5,407 records (62.6%) and its raw holiday index rises from 1.467 to 1.682; VIDEO_GAME_ACCESSORIES loses 13.6% (2.139 → 2.303); GREETING_CARD loses 5.2% (1.737 → 1.573). Other panel categories change by less than 4% of their records.

Typology face-validity notes (type names as revised in D-039):

- Holiday-seasonal (128) is broader than Christmas items: winter and gift-type categories (socks, hats, blankets, toys, drinking cups) pass the holiday rule.
- Infrequent (440, formerly "durable") means rarely repurchased: long-cycle consumables such as water filters, HVAC filters and toothbrush heads fall here through the long-gap rule. Every infrequent panel category qualifies by the long-gap rule; the 292 low-repeat-share categories are all outside the panel.
- Sanity checks (in the report): PET_FOOD and COFFEE are replenishable, CALENDAR is holiday-seasonal, HEADPHONES is other (frequent repeat buying, but rarely the same product).
- Other (1,212) holds frequent but varied purchases (books, clothing, phone accessories: high repeat share, low same-product share), 853 categories with too little history and `GIFT_CARD`.

### Phase 4 (2026-12-23): passed provisionally on the Kaggle copy (D-031)

Exit check: "Decomposition multiplies back exactly in nominal and real terms, and the factor dollar contributions sum exactly to the total dollar change; −0.20% nominal and −7.94% real reproduced; the inflation adjustment factor shrinks steadily toward 2022."

| Check | Result |
|---|---|
| Decomposition multiplies back; LMDI contributions sum to the total change | Pass for every pair, basis and variant (largest relative error 1.6e-15) |
| January–October 2022 vs 2021 | Nominal −0.1995% (benchmark −0.20%), real −7.9403% (−7.94%): reproduced (`test_benchmarks_real.py`) |
| Inflation adjustment factor | Annual averages 1.187 (2018) > 1.166 > 1.152 > 1.100 > 1.022 (2022); October 2022 = 1 |
| Other checks | Monthly trends reconcile to valid spending; concentration shares consistent; winsorized totals never exceed the original; coverage groups add to total spending (`meta.analysis_checks`, 7 checks) |

Built: stage `exploratory_analysis` (`src/exploratory.py`, sql/14–15); `core.cpi_monthly`; 13 mart tables (data dictionary); `reports/exploratory_analysis.md`; review CSVs in `data/processed/phase4/` (local only). Tests: 117 passed, 1 skipped (10 new fixture tests in `tests/test_exploratory.py` and the real-data spending-change benchmark).

Results (provisional, Kaggle copy; details in the report):

- **Decomposition, January–October 2021 → 2022, nominal (−$17,714, −0.20%):** active accounts +0.71% (+$62,770), purchase-days per account −1.41% (−$125,839), units per purchase-day −2.02% (−$181,419), average spend per unit +2.59% (+$226,773). **Real (−$780,060, −7.94%):** the same volume factors, and real average spend per unit −5.37% (−$520,143), which mixes price changes with a possible shift toward cheaper items; it does not show that prices fell (D-041). Excluding gift cards: −0.18% nominal, −7.93% real.
- **Known discrepancy resolved:** January–October 2019 is $4,878,112 nominal and $5,690,365 in October 2022 dollars (the earlier $5.89M figure was wrong).
- **Growth path:** January–October spending rose 15.8% (2019), 48.7% (2020) and 22.4% (2021) in nominal terms, mainly through purchase-days per account (20.3 in 2018 to 34.5 in 2021); spend per purchase-day stayed between $49 and $54.
- **Concentration:** the top 10% of accounts hold 37.5–39.7% of 12-month spending (Gini 0.54–0.58). Capping record values at the 99th percentile ($205.04 in October 2022 dollars) lowers the top-10% share by about one point (37.6% to 36.6% for the 12 months to October 2022); removing flagged records changes almost nothing.
- **Persistence:** 60.1–63.8% of each year's top 10% stay in the next year's top 10%; almost all remain active, which is inflated by the active-account eligibility (D-004).
- **Coverage:** panel categories hold 62.6–66.0% of yearly spending (analysis labels); uncategorized spending falls from 10.4% (2018) to 1.5% (January–October 2022), which mechanically raises category counts per account over time.
- **Pandemic periods (descriptive):** from March 2019–February 2020 to March 2020–February 2021, purchase-days per account rose from 29.0 to 39.3 while real spend per purchase-day moved from $58.48 to $60.94; grocery's share of spending rose from 4.0% to 6.0%. **Same accounts (added at the owner's request):** the 4,437 accounts active in both of the first two periods went from 29.6 to 41.1 purchase-days per account, and the 4,657 active in both pandemic years from 39.9 to 43.0, so the rise is not a change in who is in the sample.
- **Departments, January–October 2021 → 2022:** largest rise clothing (+$102,118), largest fall computers (−$94,082); uncategorized spending fell by $299,148 as labels became more complete.

Hypotheses that did not hold: none were tested in this descriptive phase. One reading was corrected before publication: category diversity per account cannot be read as broader shopping without allowing for the falling share of uncategorized records.

### Phase 5 (2026-12-23): passed provisionally on the Kaggle copy (D-031)

Exit check: "No unobservable cell shown as zero; Kaplan–Meier estimates match simple counted rates where follow-up is complete."

| Check | Result |
|---|---|
| No unobservable cell shown as zero | Pass: 0 violations across repeat-rate and cohort-retention tables; 362 unobservable cells left blank (for example 365-day rates for 2022 adoptions) |
| Kaplan–Meier vs counted rates where follow-up is complete | Pass: largest difference 2.3e-15 over 85 group-horizon pairs; the numpy implementation matches lifelines in tests |
| Other checks | Unique adoption key; repeat rates rise with the horizon; reactivation classes cover every purchase-day (`meta.analysis_checks`, 5 checks) |

**Owner's cross-checks (original analysis, delivered labels): all reproduced exactly; no differences to explain.**

| Cross-check | Original | Pipeline (delivered labels) | Pipeline (analysis labels) |
|---|---|---|---|
| First category purchases, 302 panel, Jan 2019 – Oct 2021 | 215,499 | 215,499 | 215,375 (gift-card moves change the panel's adoptions slightly) |
| Repeat within 90 / 365 days | 14.68% / 32.36% | 14.68% / 32.36% | 14.68% / 32.37% |
| Pet food | 40.83% / 65.88% | 40.83% / 65.88% | same |
| Coffee | 33.49% / 54.80% | 33.49% / 54.80% | same |
| Calendars | 6.08% / 20.95% | 6.08% / 20.95% | same |
| Median gap, pet food / calendars | 22 / 346 days | 22 / 346 days (median over all gaps, whole window) | same; per-shopper medians 44.75 / 352 |

Built: stage `retention_cycles` (`src/retention.py`, sql/16); `core.fact_category_adoption` (customer-level, local only); 10 mart tables (data dictionary); `reports/retention_cycles.md`; review CSVs in `data/processed/phase5/` (local only). Tests: 129 passed, 1 skipped (11 new fixture tests in `tests/test_retention.py`, including a lifelines cross-check and a 365-day repeat across February 29, and the real-data cross-check test; the owner's figures are in `tests/benchmarks.yaml`).

Results (provisional, Kaggle copy; details in the report):

- **Panel adoptions (analysis labels), January 2019 – October 2021:** repeat within 30 / 60 / 90 / 180 / 365 days = 7.91% / 11.69% / 14.68% / 21.64% / 32.37%. Over all adoptions from 2019, Kaplan–Meier gives 31.72% at 365 days.
- **By category type:** replenishable 24.5% within 90 days and 47.2% within 365; infrequent 7.4% and 19.3%; holiday-seasonal 14.2% and 31.8%; other 14.2% and 32.2%.
- **Featured:** Kaplan–Meier median time to a second purchase 156 days for pet food and 281 for coffee; not reached for vacuum cleaners, coffee makers, mattresses, board games, calendars and ornaments.
- **Cohorts:** exact-period retention in the first month after adoption is 5.4–6.3%; cumulative repeat purchasing reaches 31.1–34.2% by month 12 and 57.3% by month 36 for 2019 adopters.
- **Cycles:** pooled gaps are much shorter than per-shopper gaps (replenishable panel categories: 42 vs 105 days median), the heavy-buyer weighting noted in D-037.
- **Reactivation:** at the account level 1.0–1.8% of purchase-days follow a gap of 90 days or more; within panel categories the reactivation share rises from 24.7% (2019) to 38.6% (2022), partly because the look-back grows each year.
- **Departments:** 365-day repeat ranges from 33.6% (musical instruments) to 77.6% (electronics).
- **Customer cohorts:** 90.7–97.3% repeat within 365 days, inflated by the active-account eligibility (D-004); the 2022 cohort (24 customers) is suppressed.

Hypotheses that did not hold: none were tested; this phase is descriptive. The cross-checks agreed exactly.

### Phase 6 (2026-12-23): passed provisionally on the Kaggle copy (D-031)

Exit check: "October 2021 benchmarks reproduced (199,340 / 4,803 / 137,402 / 4,717 / 4,238 / 39,527 / 12,260 / 5,890 of 39,519 / 7.15% and 16.65%); leakage and leap-year tests pass."

| Check | Result |
|---|---|
| October 2021 benchmarks (delivered labels) | All reproduced exactly: 199,340 relationships; 4,803 accounts; 137,402 inactive; 4,717 accounts with an inactive category (98.21%); 4,238 of them active elsewhere (89.85%; overall active rate 90.03%); 39,527 returning; 12,260 holiday returns; 5,890 of 39,519 same-product repeats (14.90%); 7.15% and 16.65% with 3+ purchase-days on 12 and 22 months (`test_benchmarks_real.py`) |
| Leakage | History tables contain no purchase after the snapshot and outcome tables only purchases inside the outcome window (runtime checks); adding future purchases leaves every history row unchanged (test) |
| Leap years | The October 2019 outcome window has 366 days; a return on its 366th day counts in the 12-month outcome and not in the 365-day flag (test); 365-day returns are always a subset (runtime check) |
| Other checks | Scoring-only snapshot has no outcomes; every evaluated relationship has one; snapshot eligibility equals the Phase 3 function; flagged counts fall with the threshold; the 90-day ranking equals the 90-day rule at its volume; every eligible category has a rule 7 threshold (9 checks) |

**Owner's cross-checks (delivered labels):**

| Cross-check | Original | Pipeline |
|---|---|---|
| Customer level, Oct 2019 / 2020 / 2021 (eligible / inactive 90+ / returning) | 4,459 / 686 / 589; 4,682 / 514 / 454; 4,826 / 497 / 423 | Identical |
| Thresholds, Oct 2021 (flagged / returned) | 30: 175,623 / 55,443; 60: 155,984 / 46,798; 120: 121,420 / 33,769; 180: 89,303 / 23,276; 270: 45,986 / 11,167 | Identical |
| Inactive relationships active elsewhere | 133,707 of 137,402 | Identical |
| 90-day rule correct non-returns | 97,875 (71.23%) | Identical |
| One-purchase-day relationships, with / without earlier history | 2021: 38.96% / 20.23%; 2020: 42.46% / 22.75%; 2019: 43.86% / 23.74% | 2020 and 2021 identical; 2019 identical on the 365-day flag, 43.94% / 23.78% on 12 calendar months (D-044) |
| Category-interval ranking at the 90-day volume | 94,406 (68.71%), retired | Official: 94,025.9 (68.43%), the specification's rule 5; robustness range 92,502.2–96,681.2 over 17 alternatives, all below the 90-day rule (D-045) |

All reproduced figures are now in `tests/benchmarks.yaml` (`inactivity_cross_checks`) and checked after every real run; the unreproduced one is not.

Built: stage `snapshots_inactivity` (`src/snapshots.py`, sql/17–18); 8 snap and outcome tables (customer-level, local only) and 9 mart tables (data dictionary); `reports/snapshots_inactivity.md`; review CSVs in `data/processed/phase6/` (local only). Tests: 140 passed, 1 skipped (9 new fixture tests in `tests/test_snapshots.py`, including the 90-day boundary, leakage and the 366th-day return, and 2 real-data tests).

Results (provisional, Kaggle copy, analysis labels, October 2021 unless stated):

- **Thresholds:** non-return precision rises from 68.3% at 30 days to 75.6% at 270 days while recall falls from 91.2% to 26.4%; prevalence is 66.0%, so lift stays between 1.04 and 1.15. At the account level, prevalence is only 2.1% (selection bias, D-004).
- **Activity elsewhere:** inactive relationships whose account bought something in the last 90 days returned to the category at 29.3%, against 14.5% for accounts quiet everywhere.
- **Overdue rules (failed approaches kept):** at the 90-day volume, plain recency (71.14%) beats every category- or customer-adjusted ranking: 75th-percentile gap 68.53%, median gap 68.29%, own rhythm 68.12%, calibrated thresholds 70.66%. Recency beats rules 4–6 in every snapshot; calibrated thresholds tie it in September 2019 and edge ahead in September 2020 (69.21% vs 69.18%), snapshots whose outcomes overlap the 2019–2020 calibration data, and fall behind out of sample in 2021. Calibrated thresholds (out of sample for 2021) flag 115,946 at 71.70% precision and 63.4% recall, below a fixed 120-day rule of similar volume (72.10%, 66.5%). The pooled category gap explains the category-rule failure (pet food: 22-day gap, 156-day Kaplan–Meier median for new buyers).
- **Extended history:** one-purchase-day relationships with earlier category history return about twice as often as those without (October 2021: 39.10% vs 20.24%); the gap persists on accounts without uncategorized earlier purchases (35.52% vs 16.53%), so missing categories do not explain it. Earlier windows lack categories more often (10.8% of records for the 2019 snapshot vs 5.7% for 2021).
- **Same product:** among inactive relationships that returned, 12.2% bought a product from their history on the first return date and 14.8% at some point in the year; 85% bought only different products (a lower bound on product loyalty).
- **September vs October:** results are close (90-day precision 71.28% vs 71.14% for 2021).

Hypotheses that did not hold: category-specific, customer-specific and calibrated thresholds were expected to beat a single fixed threshold. Out of sample (October 2021) none did at matched volume, and calibrated thresholds did not beat a fixed rule of similar volume.

### Phase 7 (2026-12-23): passed provisionally on the Kaggle copy (D-031)

Exit check: "1.383, 38, 14, 4.70 and 76 of 84 reproduced; rule-based calendar dates match a tested reference list."

| Check | Result |
|---|---|
| Section 25 seasonality benchmarks (original labels) | Panel holiday index 1.383; 38 panel categories with a raw index ≥ 2.0; 14 with a panel-adjusted index ≥ 2.0; calendar adjusted index 4.70; 76 of 84 next-holiday calendar returners had skipped January–October: all reproduced exactly (merged labels: 1.388, 38, 14, 4.69) |
| Rule-based calendar dates | Match the 2018–2022 reference list (`tests/test_retail_calendar.py`); verified promotions match the specification (D-047) |
| Other checks | Rule-based holidays and every verified promotion day in the calendar; baseline indices use all 244 November–December days of 2018–2021; monthly purchase-days reconcile (776,421); cohort returns nested consistently (5 checks) |

**Owner's cross-checks (original labels): all reproduced exactly; no differences to explain.**

| Cross-check | Original | Pipeline |
|---|---|---|
| Raw holiday index | ornaments 7.03, calendars 6.51, board games 4.08, toys and games 2.59, socks 2.18, books 1.52, coffee 1.21, pet food 1.13, supplements 1.05 | Identical |
| Holiday cohorts (eligible / Jan–Feb / next holiday / after skipping) | calendars 336 / 5.36% / 25.00% / 22.62%; board games 471 / 4.46% / 16.14% / 10.40%; ornaments 367 / 4.63% / 14.71% / 11.17%; toys and games 1,026 / 12.28% / 33.04% / 12.67%; coffee 496 / 37.10% / 29.64% / 3.43%; pet food 870 / 56.32% / 47.47% / 2.41% | Identical |

The cross-checks are in `tests/benchmarks.yaml` (`seasonality_cross_checks`) and checked after every real run. Also closed this phase (owner, Phase 6 approval): the category-interval figure (D-045; pipeline robustness table `mart.category_interval_robustness`) and label versions on every report figure (D-046).

Built: stage `seasonality` (`src/seasonality.py`, `src/retail_calendar.py`, sql/20); `core.retail_calendar`; 8 mart tables; `reports/seasonality.md`; review CSVs in `data/processed/phase7/` (local only). Tests: 155 passed, 1 skipped (5 retail-calendar tests, 6 Phase 7 fixture tests, 3 real-data tests, 1 robustness fixture test).

Results (provisional, Kaggle copy, merged gift-card labels unless stated):

- **Monthly pattern:** December is the peak month (account index 1.303; panel 1.447), February the lowest (0.883); November is the only other month above 1.1.
- **Most holiday-concentrated panel categories:** hanging ornaments (raw 7.04; adjusted 5.08; 58.5% of purchase-days in November–December), calendars (6.51; 4.69), apparel gloves, slippers, board games, gift wrap. Least: swimwear (0.31), shorts, sandals, sunscreen, electric fans: their share of purchases falls in the holidays.
- **Promotion sensitivity:** dropping Black Friday to Cyber Monday lowers the panel index from 1.388 to 1.334 and the raw ≥ 2.0 count from 38 to 32, so that weekend lifts several categories over the threshold; dropping Prime Day dates from January–October raises the index (1.407). The adjusted ≥ 2.0 count stays at 14–16 throughout.
- **Holiday cohorts by type (panel):** of first holiday buyers who came back the next holiday season, 56% of holiday-seasonal buyers had skipped January–October, against 13% of replenishable buyers, who mostly return early (31.5% in January–February). The holiday-seasonal type is defined by the holiday index alone, so this contrast is not by construction.
- **Signature chart:** the 12-month return probability falls with days since the last purchase for every type, from 73.7% (replenishable, under 30 days) to 29.0% (330–364 days); infrequent categories stay between 14.6% and 22.3% (October 2019–2021 pooled).

Hypotheses that did not hold: none tested; this phase is descriptive. The seasonal pattern was not forced: categories whose share falls in the holidays are reported as such.

### Phase 8 (2026-12-23): passed provisionally on the Kaggle copy (D-031)

Exit check: "61.95%, 296 of 483 and 64.90% reproduced; every eligible account in exactly one segment; transition rows sum to 100%; every published demographic group has ≥ 30 accounts."

| Check | Result |
|---|---|
| Section 25 account composition | Latest top decile 61.95% shared (311 of 502); October 2021 top decile 296 of 483 shared (61.28%), holding 64.90% of the decile's next-year spending: all reproduced exactly |
| Every eligible account in exactly one segment | 18,834 account-snapshots scored of 18,834 eligible; none unassigned or duplicated |
| Transition rows sum to 100% | All 18 rows; no account disappears (lapsed state) |
| Every published demographic group ≥ 30 accounts | All age, income, education, household, sharing and frequency groups have at least 32 accounts; the only smaller group (2 participants not matched to a state) is suppressed; after the owner's review it is treated as a data-quality count (count shown, no figures; D-050) |
| Other checks | Composition covers all 5,015 participants and each dimension partitions them; RFM cut-offs from one snapshot, ascending; original nominal base spending reconciles with the snapshot table (8 checks) |

**Owner's cross-checks: all reproduced exactly.** One definition to note: the multi-state count of 2,686 counts the 50 states and DC; including Puerto Rico gives 2,688 (two shoppers shipped to Puerto Rico and one other state), and counting every record regardless of status gives 2,751. The pipeline uses the 50 states and DC (D-049).

| Cross-check | Original | Pipeline |
|---|---|---|
| Shared vs individual (participants; median annual purchase-days; median spending; mean purchase-days) | 1,478 vs 3,537 (29.47%); 50 vs 20; $2,567.27 vs $983.41; 61.85 vs 31.05 | Identical |
| Self-reported frequency (participants / median purchase-days) | fewer than 5 a month 3,228 / 16; 5–10 1,407 / 55; more than 10 380 / 99 | Identical |
| State density (participants / median purchase-days) | higher 2,613 / 28; medium 2,030 / 27; lower 370 / 27.5; 5,013 of 5,015 matched | Identical |
| Shoppers shipping to more than one state | 2,686 | 2,686 (of 4,952 with a shipping state) |
| Top 10%, twelve months to October 31, 2021 | 483 of 4,826; 37.45% of spending; 32.34% of next year's | Identical |

The cross-checks are in `tests/benchmarks.yaml` (`account_composition_cross_checks`) and checked after every real run. Also closed this phase (owner, Phase 7 approval): the signature-chart check. Calendar and hanging-ornament curves, with 30-day bands pooled to at least 30 relationships: calendars rise from 27.4% (last bought under 120 days earlier) to 37.9% (300–364 days), with 28–32% returning in the next holiday season at 300+ days; hanging ornaments stay flat (24.5% to 24.0%). The falling type curve hides the calendar rise; it does not hide one for ornaments.

Built: stage `survey_rfm_value` (`src/customer_value.py`, sql/21); `stg.state_density`; 3 snap tables (customer-level, local only) and 8 mart tables (data dictionary); `reports/customer_value.md`; review CSVs in `data/processed/phase8/` (local only). Tests: 173 passed, 1 skipped (14 Phase 8 fixture tests, 2 real-data tests, 1 config test).

Results (provisional, Kaggle copy; category labels not used unless stated):

- **Sharing:** 29.47% of participants share their account. Shared accounts had 2.5 times the median purchase-days (50 vs 20) and 2.6 times the median spending. Activity rises with the number of users (median 20, 46, 60 and 74 purchase-days for 1, 2, 3 and 4+ users), consistent with pooled purchasing, not heavier individual shoppers. Sharing rises with household size (9.4% of one-person households, 42.2% of 4+), but most multi-person households use individual accounts.
- **Self-reported vs observed frequency:** 73.2% fall in the same band (purchase-days banded at 60 and 120 a year). 92.6% of "fewer than 5 a month" respondents are in that band; only 38.2% of "more than 10 a month" respondents bought on more than 120 days. A purchase-day is not an order, so this is an approximate check.
- **Age, income, education (descriptive, ≥ 30 per group):** activity rises with income (median 18 purchase-days under $25,000 to 45 at $150,000+) and from a high-school diploma (22) to a graduate degree (37); by age it peaks at 45–54 (38). The sample under-represents people aged 55 and over.
- **Density:** median purchase-days 27–28 in every tier; no difference worth reporting at state level.
- **RFM** (fixed October 2020 boundaries, real dollars): Champions grew from 17.1% of active accounts in October 2019 to 27.7% in October 2021 (27.3% in 2022) as activity rose; in October 2021 they held 59.8% of real spending and 51.0% of them were shared accounts. Champions stayed Champions at 66–73% a year; about 5–7% of Slipping accounts lapsed each year.
- **Customer value (real dollars, D-050):** the top decile held 37.4%–39.7% of its year's spending and 30.7%–32.3% of the same accounts' next-year spending; 58.3%–62.5% stayed in the top decile. Other variants move the base share by at most 0.91 points. Declining top-decile accounts (next year below half) rose from 10–11% to 20.1% for the October 2021 decile (17.6% in nominal dollars, as first reported); that next year is the year of the 2022 real spending decline (Phase 4).

Hypotheses that did not hold: none tested; this phase is descriptive. The state-density grouping shows no difference, reported as such.

### Phase 9 (2026-12-23): passed provisionally on the Kaggle copy (D-031)

Exit check: "Model AUCs within ±0.010; extended-history gain judged on the paired difference (±0.005, bootstrap interval); top-10% precision within ±1.0 point using expected precision across ties; training code refuses 2021 outcomes; a test confirms no survey field is a model feature."

| Check | Result |
|---|---|
| Annual model AUCs (original labels; benchmark → pipeline) | Recency 0.559 → 0.559; category repeat rate 0.657 → 0.657; behavioral 0.650 → 0.650; behavioral + category 0.717 → 0.717; extended history 0.727 → 0.727 |
| Extended-history gain (paired, A3) | 0.010 → 0.0097, 95% bootstrap interval 0.0085 to 0.0109 (excludes zero) |
| Within-category AUC | 325 supported categories (exact); about 0.646 → 0.646 and about 0.662 → 0.662 |
| Top-10% non-return precision | Population 71.23% (exact); recency 76.43% (exact); category repeat rate 88.84% (exact); behavioral + category 91.53% (exact); extended history 92.13% (exact) |
| Four-category benchmark, 500 accounts | Behavioral 67.4% (exact); extended history 68.2% (exact); recency 61.8% → 62.2% (0.4 points, within tolerance; see below) |
| Holiday model lift | about 2.93 → 2.94 (26.19% ÷ 8.92%) |
| Training refuses 2021 outcomes | `check_training_snapshots` raises `LeakageError` (stage check and `tests/test_modeling.py`) |
| No survey field is a model feature | Feature lists and the feature table hold none (stage check, `tests/test_modeling.py`, `tests/test_predictive.py`) |
| Other checks | Every snapshot relationship has features (2,237,509); category shopper counts match eligibility; predictions finite and inside (0, 1); one category per account in every list; calibration maps fitted on 2020 predictions only (7 checks) |

**Owner's cross-checks (original labels): all within tolerance.**

| Cross-check | Original | Pipeline |
|---|---|---|
| Holiday population | 12,260 of 137,402 (8.92%) | Identical |
| Holiday AUC (recency / behavioral / + category / seasonal) | 0.540 / 0.652 / 0.709 / 0.722 | 0.540 / 0.652 / 0.709 / 0.722 |
| Holiday top-10% return rate | 11.75% / 22.23% / 24.72% / 26.17% | 11.73% / 22.20% / 24.73% / 26.19% |
| Seasonal model mean prediction, uncalibrated | 11.40% | 11.40% |
| One category per shopper (seasonal model): top 500 / top 1,000 / all 4,717 | 233 (46.60%) / 435 (43.50%) / 1,161 (24.61%) | 233 (46.60%) / 433 (43.30%) / 1,164 (24.68%) |
| Context models, all eligible (recency / behavioral / + category / with holiday features) | 0.612 / 0.699 / 0.751 / 0.750 | 0.612 / 0.699 / 0.751 / 0.750 |

Differences explained:
- **Top-10% holiday return rates differ by at most 0.03 points.** Recency has many tied scores; the pipeline counts the tied group at the cut-off in proportion (A4) over exactly 10% of 137,402 (13,740.2 places), which an implementation that cuts at a whole number of rows and orders ties arbitrarily does not reproduce exactly. The model rows differ by similarly small amounts, consistent with solver tolerance.
- **One category per shopper: top 1,000 differs by 2 returns and all shoppers by 3; the top 500 is exact.** The pick per shopper depends on which of a shopper's categories has the highest predicted probability; where two are nearly equal, tiny numerical differences flip the pick. The rates differ by 0.20 and 0.07 points.
- **Four-category recency 62.2% against 61.8%.** Several of an account's four categories often share the same last purchase date; the pipeline scores such ties at their average outcome (A4), while the original most likely took one of the tied categories.
- Found while reproducing: holiday and active-month features must use each label version's own category labels. Built from merged-label days, the original-label seasonal model reached 0.719 and 25.98% instead of 0.722 and 26.19%.

The cross-checks are in `tests/benchmarks.yaml` (`holiday_model_cross_checks_2021`, `context_models_all_eligible_2021`) and, with every Section 25 model benchmark, checked after each real run. Also closed this phase (owner, Phase 8 approval): D-050.

Built: stage `predictive_targeting` (`src/modeling.py`, `src/predictive.py`, sql/22); 4 model tables (customer-level, local only) and 10 mart tables (data dictionary); `reports/predictive_targeting.md`; review CSVs in `data/processed/phase9/` (local only). The stage takes about 15 minutes, mostly the bootstrap. Tests: 196 passed, 1 skipped (10 modeling unit tests, 8 Phase 9 fixture tests, 5 real-data tests, 1 config test).

Results (provisional, Kaggle copy, merged gift-card labels, October 2021, inactive relationships):

- **Annual return:** AUC 0.560 recency, 0.660 category repeat rate, 0.651 behavioral, 0.719 behavioral + category, 0.729 extended history. Top-10% non-return precision 76.4%, 88.8%, 84.5%, 91.6%, 92.2% against a 71.1% base rate. The extended-history gain is 0.0096 (0.0085 to 0.0108) and persists on accounts without uncategorized earlier purchases (0.0079; 0.0049 to 0.0109), so missing categories do not explain it.
- **Holiday return:** AUC 0.541, 0.656, 0.653, 0.713, 0.720, 0.725 (seasonal); seasonal top-10% holiday return 26.7% against 9.0% (lift 2.98). Holiday features add 0.0122 (0.0102 to 0.0141) to the holiday model.
- **Calibration:** refitted models over-predict 2021 (annual 34.9% mean prediction against 28.9% observed; holiday 11.4% against 9.0%), because both training years had higher return rates. The 2020 map transferred to the refitted model brings the means to 29.3% and 9.1% and lowers the Brier score for every model.
- **Account sharing (audit):** AUCs differ by at most 0.007 between shared and individual accounts; after calibration the models over-predict individual accounts slightly more (annual extended history 28.5% predicted against 26.6% observed; shared 32.1% against 31.8%).
- **Targeting, one category per account, 500 accounts (non-return precision; headline revised by D-052):** replenishable (75 of the frozen 83 categories eligible in October 2021): extended history 88.2% against 72.1% for recency, population average 64.9%; replenishable under both gap measures (50 of 54): 87.0% against 75.3%, population 66.9%; four-category benchmark: 68.2% against 62.2% (+6.0 points, interval +0.9 to +10.7), population 50.9%. Context only: all eligible categories 97.6% against 77.9%, with none of the model's 500 picks replenishable. These are lapse rankings, not evidence that contacting the accounts would change anything.
- **Holiday targeting, one category per shopper (seasonal model):** 48.2% of the top 500 shoppers and 44.7% of the top 1,000 returned to their recommended category in November–December 2021, against 25.8% across all 4,713.
- **September vs October:** AUCs within 0.003.

Hypotheses that did not hold:
- The customer behavioral model was expected to beat the simple category repeat-rate baseline. It does not (annual 0.651 vs 0.660; holiday 0.653 vs 0.656; top-10% 84.5% vs 88.8%): which category matters more than the customer's own history.
- Holiday features were expected to help the annual objective. They do not (0.719 vs 0.719).
- In the four-category test, the category repeat rate is no better than the baseline (50.6% vs 50.9%), and adding category features does not beat the behavioral model (67.0% vs 67.6%): with only four categories, category-level features carry little information.
- Extended history's holiday gain on accounts without uncategorized earlier purchases is not distinguishable from zero (0.0035; −0.0001 to 0.0071).

### Phase 10 (2026-12-23): passed provisionally on the Kaggle copy (D-031)

Exit check: "Blended forecast WAPE of about 15.55% for January–October 2022 reproduced within ±0.5 points."

| Check | Result |
|---|---|
| Blended WAPE, January–October 2022 (original labels) | about 15.55% → 15.55% (exact) |
| Forecast panel uses only data from before 2020 | 315 categories (original labels), 315 (merged); unchanged when later records are removed |
| Complete grid | 36,540 rows = 315 × 58 months × 2 label versions, unique keys |
| Grid reconciles with the purchase-day tables | 1,027,368 (original) and 1,032,334 (merged) purchase-days |
| One step ahead | Every forecast recomputed from earlier months by date arithmetic: 0 differ (and a fixture test recomputes them in Python) |
| Coverage, labelling shares, period totals | 85,680 of 85,680 forecasts present; 1,737,058 records behind the labelled shares; totals reconcile (7 checks) |

**Owner's cross-checks (original labels): all reproduced exactly.**

| Cross-check | Original | Pipeline |
|---|---|---|
| Forecast panel | 315 categories | 315 |
| WAPE 2020 / 2021 / Jan–Oct 2022, previous month | 21.19% / 20.28% / 18.98% | Identical |
| Previous-year month | 35.52% / 22.19% / 17.48% | Identical |
| Three-month moving average | 22.14% / 19.45% / 18.72% | Identical |
| Blend | 24.95% / 16.66% / 15.55% | Identical |

No differences to explain. The cross-checks are in `tests/benchmarks.yaml` (`forecast_cross_checks`) and checked after each real run with the Section 25 value. Also closed this phase (owner, Phase 9 approval): D-052.

Built: stage `forecasting` (`src/forecasting.py`, sql/23); 6 mart tables (data dictionary); `reports/forecasting.md`; review CSVs in `data/processed/phase10/` (local only). The stage takes under a minute. Tests: 206 passed, 1 skipped (7 Phase 10 fixture tests, 2 real-data tests, 1 config test). Also fixed: the gift-card relabel table in `reports/category_framework.md` listed two categories tied at 5 records in arbitrary order between runs; it now breaks ties by name (takes effect at the next full run).

Results (provisional, Kaggle copy, merged gift-card labels; 315 categories holding 70.6% of named-category purchase-days from January 2020 to October 2022):

- **WAPE** (previous month / previous-year month / moving average / blend): 2020 21.22% / 35.53% / 22.19% / 24.97%; 2021 20.25% / 21.89% / 19.43% / 16.58%; January–October 2022 18.87% / 17.01% / 18.64% / 15.17%.
- **Bias of the blend:** −18.76% in 2020, −6.85% in 2021, +0.54% in January–October 2022. The previous-year month under-forecasts 2020 by 31.92%: the pandemic raised the level and a seasonal forecast carries last year's level forward.
- **Labelling (owner's note):** the missing-category rate falls from 10.43% of 2018 records to 1.37% in 2022, raising the labelled share by about 2–3% a year, so named-category counts rise without any change in demand and part of any under-forecast is better labelling. Rescaling the forecasts for it moves the blend's bias to −17.90% (2020), −5.53% (2021) and +1.94% (2022): labelling is a small part of the under-forecasts; the rest is growth in this sample's purchasing, including participants first observed after 2018.
- **Holiday months:** November–December 2021 is best forecast by the previous-year month (15.38%), while the moving average under-forecasts by 18.18%; November–December 2020 by the previous month (20.60%).
- **By category type, January–October 2022:** best WAPE holiday-seasonal: previous-year month (19.8%); replenishable: moving average (8.2%); infrequent and other: the blend (21.6%, 15.4%).
- **Promotion months:** the blend under-forecasts Prime Day months (October 2020 −21.9%, June 2021 −10.0%, July 2022 −17.2%) and the October 2022 Prime Early Access month by 4.6%.

Hypotheses that did not hold:
- The blend was expected to be the most accurate baseline in every period. It is not in 2020 (previous month 21.22% against the blend's 24.97%), when the level shifted.
- The previous-year month was expected to be the best forecast for holiday months. It is in November–December 2021 but not in November–December 2020.

## Known limitations

- Participants volunteered their histories and had to hold an active account since at least 2018 that they could log into during Nov 2022 – Mar 2023. Results describe this sample, not Amazon customers in general.
- Eligibility ("account used to make purchases since at least 2018") was self-reported, yet 734 participants have no observed 2018 purchases. Phase 2 documents this.
- The release already had 200 duplicate purchase histories removed, and uploads had to cover at least two years (arXiv 2404.13172).
- There are no order identifiers, so a repeated row can be a genuine repeat order on the same day or an export duplicate; both versions are kept (D-032).
- Category labels for the same product differ between shoppers, sometimes implausibly (gift cards labelled as books or jewelry). Category analysis uses the label on each purchase record as delivered.
- The stored CPI series has one missing value (outside 2018–2022, the range the analysis uses).
- All results are provisional until the Harvard comparison passes (D-031).
- Real dollars use the general CPI-U, which does not measure the prices of the products bought on Amazon (Phase 4).
- Category diversity and category coverage rise over time partly because fewer records lack a category in later years (Phases 2 and 4).
- Survey answers were given between November 2022 and March 2023 and describe the account at that time; they are compared only with the latest 12 months and never used as historical predictors (Phase 8).
- Self-reported shopping frequency counts orders or visits; the data count purchase-days, so frequency agreement is approximate (Phase 8).
- Model results are a retrospective benchmark on 2021, not a blind holdout (D-019); the 2019 and 2020 training years ran into the pandemic and had higher return rates, so uncalibrated probabilities run high (Phase 9).
- Predicted return or lapse probabilities do not measure campaign responsiveness; no incremental effect is estimated (Phases 9 and 11).
- Forecasts describe purchase-days by this sample in the 315 panel categories, not Amazon-wide demand. The labelling sensitivity assumes unlabelled records are spread across categories in proportion to their purchase-days; labels may be missing unevenly (Phase 10).

## Risks and open items

| Item | Owner | Status |
|---|---|---|
| Harvard Dataverse down (status page on 2026-12-23, still down when work resumed; reduced capacity over the winter break once restored) | Owner | Open: the Kaggle copy is the provisional source meanwhile (D-031) |
| **Harvard-vs-Kaggle comparison** (row-by-row, purchases and survey) and Harvard register entries and benchmark check | Owner downloads; analysis rerun | Open (D-031). If the copies differ, rerun the affected phases |
| **Dataset version label** | Owner | Open (D-031): recorded once Harvard is back (an earlier message contained a placeholder) |
| **License** | Analysis | Open (D-031): from the dataset page once Harvard is back, or from the dataset paper if it states one; otherwise pending |
| **`fields.csv` check of the survey mapping** (D-029) | Analysis | Open (D-031): needs `fields.csv`; if the outage lasts, use the survey questions documented in the dataset paper and study website and note the substitution |
| Harvard file names may differ from the Kaggle copy (e.g. `survey.pub.csv`) | Analysis | Open: confirm when the files are downloaded |
| All results provisional; no numbers in public materials until the comparison passes | Analysis | Standing rule (D-031); Phase 13 exception if Harvard is still down then |
| Flag definitions (D-032) | Owner | Resolved: approved 2026-12-23 |
| Typology cut-offs (D-037) | Owner | Resolved: approved with changes and frozen 2026-12-23 |
| Featured categories (D-038) | Owner | Resolved: approved, 15 with books |
| Department mapping (D-038) | Owner | Resolved: approved 2026-12-23, flagged categories kept as placed |
| Later benchmarks (Phases 6, 7, 9) were computed on delivered labels | Analysis | Approved (D-035): reproduce on delivered labels first, then report analysis labels |
| Phase 9: replenishable targeting also on the 54 categories replenishable under both gap measures | Analysis | Resolved: run alongside the frozen 83 (Phase 9, D-051) |
| RFM segment rules and names (`config.yaml`, D-049) | Owner | Resolved: approved, two renamed (D-050) |
| Dashboard 4 export: calendar return curve beside the type curves | Analysis | Open: Phase 12 (D-050) |
| Data-quality groups (no survey response, state not matched): counts only, never any figure about them | Analysis | Standing rule (D-050); Phase 12 exports must drop their statistics |
| Category-level forecast exports: category-month shopper counts can be under 30 | Analysis | Open: Phase 12 must suppress or aggregate them (`mart.fact_forecast.actual_shoppers`, D-053) |
| Category-interval ranking cross-check (94,406, 68.71%) not reproduced | Owner | Resolved: retired; official figure 94,025.9 (rule 5) with a 17-variant robustness range (D-045) |
| No Kaggle API key on this machine | Owner | Resolved by manual download (D-027) |
| Tableau Public not installed | Owner | Open: needed in Phase 12 |
| GitHub repository not created; GitHub Actions untested until the first push | Owner | Open: pushing needs the owner's approval |
| Kaggle files not in `data/raw/kaggle/` | Analysis | Resolved: downloaded from Kaggle's public endpoint (D-027) |
| Survey column names unverified | Analysis | Resolved for Kaggle (D-029); recheck on Harvard |

## Sources checked

- arXiv 2404.13172 (companion paper): collection period, export date range, eligibility, pre-release cleaning.
- PLOS ONE 10.1371/journal.pone.0336571: restricts to purchases before November 2022; filters gift cards; gives no reason for the cutoff.
- GitHub `aberke/amazon-study`: describes `survey.csv` (all cleaned responses) and `survey.pub.csv` (N = 5,027 sharers).
- Nature Scientific Data paper: not readable by automated fetch (login redirect).
