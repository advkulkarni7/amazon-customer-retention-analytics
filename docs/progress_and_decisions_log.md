# Progress and decisions log

Read this at the start of every session. Update it at the end of every phase. Scope: [requirements.md](requirements.md). Plan: [implementation_plan.md](implementation_plan.md).

## Current status

- **Phase 0 (Setup):** exit check passed 2026-12-23.
- **Phase 1 (Get the data):** started 2026-12-23 on the owner's go-ahead.
- **Git:** local repository on branch `main`; commits at the end of every phase (D-028); no remote.

## Phase status

| Phase | Status | Started | Completed | Exit check |
|---|---|---|---|---|
| 0 Setup | Complete | 2026-12-23 | 2026-12-23 | Passed |
| 1 Get the data | In progress | 2026-12-23 | | |
| 2 Data quality and cleaning | Not started | | | |
| 3 Core tables and categories | Not started | | | |
| 4 Exploratory analysis | Not started | | | |
| 5 Retention and purchase cycles | Not started | | | |
| 6 Snapshots and inactivity | Not started | | | |
| 7 Seasonality | Not started | | | |
| 8 Survey, RFM and customer value | Not started | | | |
| 9 Prediction and targeting | Not started | | | |
| 10 Forecasting | Not started | | | |
| 11 Campaign economics and experiment | Not started | | | |
| 12 Dashboard data and Tableau guide | Not started | | | |
| 13 Documentation and portfolio | Not started | | | |

## Decisions

| ID | Date | Decision | Rationale or source |
|---|---|---|---|
| D-001 | 2026-12-23 | Harvard Dataverse is the canonical source; the Kaggle copy is used for `us_state_density_tiers.csv` and for source comparison. | Spec Section 3 |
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
| D-027 | 2026-12-23 | Source files are downloaded manually by the owner, unchanged: Harvard files in original format into `data/raw/`, the Kaggle copy into `data/raw/kaggle/`. The pipeline does not download them; it fingerprints them and records the manual download in the source register and README. | Owner instruction 2026-12-23; Harvard Dataverse API unavailable to automated requests |
| D-028 | 2026-12-23 | Git: commit locally at the end of every phase. No remote is created and nothing is pushed until the owner asks. | Owner instruction 2026-12-23 |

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

## Known limitations

- Participants volunteered their histories and had to hold an active account since at least 2018 that they could log into during Nov 2022 – Mar 2023. Results describe this sample, not Amazon customers in general.
- Eligibility ("account used to make purchases since at least 2018") was self-reported, yet 734 participants have no observed 2018 purchases. Phase 2 documents this.
- The release already had 200 duplicate purchase histories removed, and uploads had to cover at least two years (arXiv 2404.13172).

## Risks and open items

| Item | Owner | Status |
|---|---|---|
| Harvard Dataverse API redirected automated requests to its status page on 2026-12-23 (retried in Phase 1: same result) | Owner | Resolved by manual download (D-027); dataset version and checksums cannot be read from the API |
| No Kaggle API key on this machine | Owner | Resolved by manual download (D-027) |
| Tableau Public not installed | Owner | Open: needed in Phase 12 |
| GitHub repository not created; GitHub Actions untested until the first push | Owner | Open: pushing needs the owner's approval |
| Survey column names are unverified; synthetic fixtures use provisional names | Analysis | Open: confirm in Phase 1 |
| Harvard file names may differ from the Kaggle copy (e.g. `survey.pub.csv`) | Analysis | Open: confirm in Phase 1 |

## Sources checked

- arXiv 2404.13172 (companion paper): collection period, export date range, eligibility, pre-release cleaning.
- PLOS ONE 10.1371/journal.pone.0336571: restricts to purchases before November 2022; filters gift cards; gives no reason for the cutoff.
- GitHub `aberke/amazon-study`: describes `survey.csv` (all cleaned responses) and `survey.pub.csv` (N = 5,027 sharers).
- Nature Scientific Data paper: not readable by automated fetch (login redirect).
