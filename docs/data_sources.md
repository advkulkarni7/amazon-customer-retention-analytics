# Data sources

Status (2026-12-24): **the analysis uses the Kaggle mirror of doi:10.7910/DVN/YGLYDY, which matches the published totals (1,850,717 records, 5,027 participants).** What is verified:

- **Survey file:** byte-for-byte identical to the authors' published copy on GitHub (github.com/aberke/amazon-study, `data/survey-data/survey.pub.csv`; same SHA-256, 0 row differences).
- **Purchase file:** reproduces all 121 published values checked from the dataset paper (Scientific Data 11:491): the approved survey fields of Tables 2 and 5, Tables 7–12 and three figures in the text (below; the tally is `paper_values_checked` in `docs/public_figures.csv`).
- **Pending:** the row-by-row comparison with the Harvard Dataverse purchase file, and the dataset version label. Harvard Dataverse is unavailable.

This is the D-031 fallback statement (updated D-063); publishing anything still needs the owner's approval.

**Harvard check, 2026-12-24.** The Dataverse API redirected the dataset request for doi:10.7910/DVN/YGLYDY to its support status page (`support.dataverse.harvard.edu/status`), which is how the service responds during an outage; the home page and the dataset page returned empty responses to automated requests, and the status page refused automated access. The check was made from this machine with no credentials. The owner can confirm in a browser; if the files can be downloaded, the steps below apply and the comparison runs before any public number is final.

**Harvard is not expected back soon (owner, 2026-12-24):** the D-031 fallback stays, and the checks below use the sources that are available: the dataset paper's published statistics, and the authors' repository.

**Provisional analysis source (D-031).** Until the Harvard-vs-Kaggle comparison passes, the analysis runs on the Kaggle copy (`sources.analysis_source: kaggle` in `config.yaml`) and every result, report, export and public figure is labelled as based on it. When Harvard returns, its files are downloaded and compared row by row; if they differ, the affected phases are rerun and `docs/public_figures.csv` is regenerated (the public documents are checked against it automatically). Still open: the Harvard comparison, the dataset version label and the license (pending, see below). The survey mapping is confirmed from the authors' repository (`fields.pub.csv` and the survey instrument stand in for Harvard's `fields.csv`; see below).

## Sources

| Source | Origin | How obtained | Location | Role |
|---|---|---|---|---|
| Open e-commerce 1.0 (canonical) | Harvard Dataverse, doi:10.7910/DVN/YGLYDY | Manual browser download by the owner, original file format, unchanged (D-027) | `data/raw/` (never committed) | All analysis once the comparison passes; not yet downloaded (Dataverse down) |
| Kaggle mirror | kaggle.com/datasets/adarshmajhi/harvard-open-e-commerce-1-0 | Downloaded from Kaggle's public download endpoint (no sign-in) on 2026-12-23; archive extracted unchanged (D-027) | `data/raw/kaggle/`; archive and download record in `data/raw/kaggle_archive/` (never committed) | **Provisional analysis source (D-031)**; source comparison; `us_state_density_tiers.csv` (D-001) |
| CPI-U, all items, not seasonally adjusted | FRED series CPIAUCNS (U.S. Bureau of Labor Statistics) | Automated download by the pipeline, once | `data/reference/cpi/CPIAUCNS.csv` (committed, public data) | Real-dollar conversion (Phase 4 onward) |

Research describing the dataset: Berke et al. (2024), *Open e-commerce 1.0*, Scientific Data; companion paper arXiv 2404.13172; follow-up study PLOS ONE 10.1371/journal.pone.0336571.

## How to obtain the data (reproduction steps)

1. **Harvard files.** Open https://doi.org/10.7910/DVN/YGLYDY in a browser. (On 2026-12-23 the service was down and every request, browser or script, was redirected to its status page.) Download each file in its **original format** (not Dataverse's tab-delimited archival version) and save it unchanged in `data/raw/`: `amazon-purchases.csv`, `survey.csv`, `fields.csv`. If the names differ (for example `survey.pub.csv`), update `sources.files.harvard` in `config.yaml`. Note the dataset version shown on the page.
2. **Kaggle copy.** Download `https://www.kaggle.com/api/v1/datasets/download/adarshmajhi/harvard-open-e-commerce-1-0` (it redirects to a signed `archive.zip`; no sign-in was needed on 2026-12-23) and extract its three CSV files unchanged into `data/raw/kaggle/`.
3. **CPI.** `python run_pipeline.py --stages acquire_reference` downloads the series if `data/reference/cpi/CPIAUCNS.csv` is absent. It never overwrites a stored copy and writes a download record (`CPIAUCNS.download.json`).
4. **Register and audit.** `python run_pipeline.py` fingerprints every file into `data/reference/source_register.csv`, loads the raw tables, profiles them and compares the two copies.

## Source register

`register_sources` records, for every source file: source, file name and path, how it was obtained, origin, size, file timestamp, SHA-256, MD5 (Dataverse publishes MD5 checksums), whether it starts with a byte-order mark, its column names and its number of data rows (counted by parsing the CSV). It is stored in `meta.source_files` and exported to [data/reference/source_register.csv](../data/reference/source_register.csv), which holds file metadata only.

| Source | File | Data rows | Bytes | SHA-256 |
|---|---|---|---|---|
| Kaggle | `amazon-purchases.csv` | 1,850,717 | 313,070,173 | `6efb098a6e01a9acb6e215402a450f4a848ed1b102ca016f9be6c4f03c585e1e` |
| Kaggle | `survey.csv` | 5,027 | 1,342,356 | `ac9c733b2948daeeb35638ab2771ae9f3c5055b8a1d224c19308a8d768c7d103` |
| Kaggle | `us_state_density_tiers.csv` | 51 | 2,212 | `b019db2f05bdfc427087075f942759c643cdc83dd1174dc65d2da687aa82d150` |
| FRED | `CPIAUCNS.csv` | 1,367 (1913-01 to 2026-11) | 25,131 | `f6db628852b6dc4cb4a7b5c881ccaba61f2ea12edbf7fb16df564b3017be4876` |
| Harvard | `amazon-purchases.csv`, `survey.csv`, `fields.csv` | Pending | Pending | Pending |

Kaggle archive: `archive.zip`, 106,055,587 bytes, SHA-256 `8393fe8da024134148c42700a4910689e2b7c6c16760e0949419dea7042a9497`; Kaggle storage path `kaggle-data-sets/10502694/16383316/bundle/archive.zip` (dataset 10502694, version bundle 16383316).

CPI spot checks against published values: October 2020 = 260.388, October 2021 = 276.589, October 2022 = 298.012 (October 2020 → October 2022 inflation 14.4%).

## Dataset paper statistics reproduced (D-062)

The dataset paper (Berke et al., 2024, *Scientific Data* 11:491; full text PMC11091104, read through the Europe PMC and NCBI E-utilities XML services because the PMC web page shows a bot check) publishes exact statistics. Stage `published_statistics` recomputes them from the Kaggle copy with the paper's own definitions; the tests compare them with the published values (`tests/benchmarks.yaml`, `dataset_paper`).

| Published item | Result |
|---|---|
| Table 2, approved fields (age, household income, education; 18 rows, count and percent, N = 5,027) | All match exactly |
| Table 5, account usage (people sharing the account, household size, purchase frequency; 11 rows) | All match exactly |
| Table 7, purchases per user (mean, SD, min, quartiles, max) | All match exactly |
| Table 8, total spend per user | All match exactly |
| Table 9, unit prices | All match exactly |
| Table 10, top 5 products excluding gift cards (users, purchases, spend) | All match exactly |
| Table 11, top 5 categories (users, purchases, spend) | All match exactly |
| Table 12, gift-card purchases per user (count, mean, SD, min, quartiles, 99th percentile, max) | All match exactly, with the gift-card rule in the authors' code |
| Text: 3,220 users with gift-card purchases | Matches (authors' code rule) |
| Text: 5,014 users without gift cards, January 2018 – October 2022 | Matches (the paper's stated title rule) |
| Text: 40,368 gift-card purchases out of 1,850,717 | Matches when counted with the authors' code rule within January 2018 – October 2022, the paper's analysis window. The sentence mixes this in-window count with all-date totals (1,850,717 purchases, 3,220 users); over every date the code rule gives 43,060, as Table 12 implies (D-063) |

Not reproduced by design: Table 2's gender rows and Table 5's life-change rows are survey fields this project excludes (A8), so they were not read. Tables 3, 4, 6 and 13 were not requested.

Definitions the reproduction confirms (from the paper's text and the authors' notebook `data-analysis/descriptive-statistics-and-validation.ipynb`, read but not run):

- A "purchase" is a row of the purchase file, over the whole file (every date).
- Table 8's "total spend per user" is the sum of unit prices, without quantity; Tables 10 and 11 use price × quantity. This project always uses price × quantity.
- Gift cards: the paper's text defines them by title ("gift card", "gift code", "digital code", "Amazon reload"); the authors' code also counts Category = GIFT_CARD. The paper's 5,014 users follow the title rule and its Table 12 follows the code rule. This project's own gift-card flag (D-032) is a third, separate definition.

All 121 published values checked reproduce: the 29 survey rows count twice (count and percent), Tables 7–9 seven statistics each, Table 12 nine, Tables 10 and 11 fifteen each, and three figures in the text. On D-062 the 40,368 figure was first reported as a mismatch (counted over every date); D-063 found the window it was counted in, with the single variant the owner allowed.

## Authors' repository (github.com/aberke/amazon-study)

The study website points to the repository's `/data` folder. Checked on 2026-12-24 (branch `master`):

- **`data/survey-data`** holds the survey files: `survey.pub.csv` (the published survey, 5,027 rows), `survey.csv` (every cleaned response, 6,325 rows, including people who did not share purchases), `fields.pub.csv` and `fields.csv` (question wording). **There is no purchase file**: the purchase histories are only on Harvard Dataverse (and the Kaggle mirror).
- The rest of `/data` is not participant data: census tables, Google mobility, COVID validation data, a prescreen survey and one example Amazon export.
- The four survey files were downloaded unchanged into `data/raw/github/` (never committed; git blob hashes verified against GitHub) and are in the source register.
- The repository's MIT license covers its code; it is not stated as the dataset's license.

| File | Rows | Bytes | SHA-256 | Comparison with the Kaggle copy |
|---|---|---|---|---|
| `survey.pub.csv` | 5,027 | 1,342,356 | `ac9c733b2948daeeb35638ab2771ae9f3c5055b8a1d224c19308a8d768c7d103` | **Byte-for-byte identical** to the Kaggle `survey.csv`; row by row, 0 differences on all 23 columns |
| `survey.csv` | 6,325 | 2,344,476 | `a550d9d1cecfc644cc503be572a045197274de65b2cd66506c4c462539c3ed31` | No response-ID column; on the 16 columns it shares with the Kaggle file, every Kaggle row appears in it, and 1,298 rows (the non-sharers) do not appear in the Kaggle file |
| `fields.pub.csv` | 23 | 2,532 | `efc8cd46cb8508cdeb41b908cf6964ca953755e7d1b339e1ccadc839b62f636e` | Question wording for the published columns |
| `fields.csv` | 45 | 8,322 | `688f4c3c7808963225f73c8878cbe11cc5953bfb3ca98521576f5e9e88079e5c` | Question wording for the full survey (it lacks the age question) |

The comparison runs in stage `audit_raw` (`meta.github_comparison`), compares whole rows without analysing any column, and leaves the differences in the local database.

### Survey mapping confirmed (substitution for Harvard's `fields.csv`, D-029)

The survey instrument (`instrument/survey-instrument.pdf`, SHA-256 `1dfa140af73a722fb80a8d2449305e839b52c774c700d9a49889c05c4ccd4e40`, kept in `data/raw/github/`) and `fields.pub.csv` stand in for Harvard's `fields.csv`. Both give the same wording for the seven approved fields, and the answer options match the values in the data:

| Field (config) | Column | Question |
|---|---|---|
| account sharing | `Q-amazon-use-howmany` | How many people do you share your Amazon account with? i.e. how many people log in and make orders using your account? (1 (just me!), 2, 3, 4+) |
| household size | `Q-amazon-use-hh-size` | How many people are in your "household"? (1 (just me!), 2, 3, 4+) |
| shopping frequency | `Q-amazon-use-how-oft` | How often do you (+ anyone you share your account with) order deliveries from Amazon? (less than 5, 5–10, more than 10 times per month) |
| state | `Q-demos-state` | In 2021 which U.S. State did you live in? (`fields.pub.csv`: "50 States, D.C. and Puerto Rico") |
| age group | `Q-demos-age` | What is your age group? |
| income bracket | `Q-demos-income` | What was your total household income before taxes during the past 12 months? |
| education | `Q-demos-education` | What is the highest level of education you have completed? |

One finding: the state question asks where the respondent lived **in 2021**, not at the time of the survey. Phase 8's state-density check uses it as the respondent's state; read it as 2021 residence.

## Terms of use

The dataset paper states: "We are publishing this data for research purposes only; the data may not be used to re-identify study participants." It states no license (see License). This project meets the terms:

- **Research and portfolio analysis only**; no attempt to identify anyone.
- **Aggregates only**: no participant-level record, identifier or purchase history is published or committed; raw data, processed data and the database are git-ignored, and a scan of the whole git history finds none (`python -m src.history_scan`).
- **A 30-account minimum** for every published group, with complementary suppression where a withheld count could be derived from a total, and data-quality groups shown as counts only.
- **No IDs in any export**: every export is searched for every participant identifier before it is written.
- Survey use is limited to seven approved fields, never used as model features.

## License

**Pending (D-031).** Rule: the license comes from the dataset paper if it states one; otherwise it stays pending until the Harvard Dataverse page can be read. Checked on 2026-12-24:

- **Dataset paper** (Berke et al., 2024, *Open e-commerce 1.0*, Scientific Data): not readable by automated requests (redirected to a login page), so whether it states a license is unknown.
- **Companion paper** (arXiv 2404.13172, published in PACM HCI / CSCW): its text gives no license or terms of use for the dataset; its data availability section points to the dataset and the code repository without naming terms. The Creative Commons Attribution licence shown on its arXiv page applies to the paper itself, not to the data.
- **Harvard Dataverse dataset page:** unavailable (see the Harvard check above).

Next step: read the license from the Scientific Data article or the Dataverse page in a browser and record it here and in the README.

## Dataset version

Harvard Dataverse was down on 2026-12-23: every request, from the browser as well as from scripts, was redirected to its status page ("Service Temporarily Unavailable"; reduced capacity over the winter break once restored). The dataset version, license text and published MD5 checksums will be recorded from the dataset page when it returns. Checked again on 2026-12-24: still unavailable to automated requests (the API redirects to the status page).

## How the raw files are loaded and compared

- **Raw tables** keep every column as text, exactly as delivered, plus `source_row`, the record's position in the file. After loading, the first, middle and last rows are re-read with Python's CSV reader and compared, so `source_row` is verified, not assumed.
- **Profile** (per purchase file): records, participants, named categories, exact-decimal purchase value and units, unparseable values, date range, and records and participants before the analysis window, after it, and after data collection ended (2023-03-20).
- **Comparison** (purchases and survey): the copies are compared as multisets of complete rows, so a row matches only if every shared column is identical and repeated rows appear equally often in both. Leftover rows are kept in the local database and never exported.
- **Date investigation** (D-003): records and participants by order month; participants by the month of their last record.

## Results: Kaggle copy (run `594279657c63`, 2026-12-23)

### Raw benchmarks

| Measure | Kaggle copy | Benchmark | Result |
|---|---|---|---|
| Purchase records | 1,850,717 | 1,850,717 | Exact match |
| Participants | 5,027 | 5,027 | Exact match |
| Named categories | 1,871 | 1,871 (first specification) | Exact match |
| Purchase value (unit price × quantity) | $44,053,633.12 | $44,053,633.12 (first specification) | Exact match |
| Units | 2,014,758 | 2,014,758 (first specification) | Exact match |
| Unparseable dates / prices / quantities | 0 / 0 / 0 | — | — |
| Records after the analysis window (from 2022-11-01) | 113,659 | 1,850,717 − 1,737,058 = 113,659 | Consistent |
| Participants with no record inside the window | 12 | 5,027 − 5,015 = 12 | Consistent |

The date range is 2018-01-01 to 2024-08-15. No record precedes the analysis window.

### Records outside the analysis window

- **November 2022 – 2023-03-20 (113,630 records):** expected. Each participant's export ran from 2018-01-01 to the day they took part, and collection ran from November 2022 to 2023-03-20. The month of each participant's last record matches that: November 2022 (1,218 participants), December (857), January 2023 (312), February (614), March (1,246). These records are outside the analysis window and are excluded from analysis.
- **After 2023-03-20 (29 records, 9 participants):** none falls inside the analysis window, so the window filter already excludes them.
  - 11 records on 2023-03-21 and 22, from 7 participants whose other records run up to 18–20 March. These look like submissions a day or two after the stated stop date, or a time-zone effect.
  - 17 records from one participant, May to September 2023: ordinary household purchases, apparently from a later export.
  - 1 record dated 2024-08-15 (a $1.84 protection plan) from a participant with no other record anywhere in the file (one of the 12 participants with no record inside the window).
  - Total: 11 + 17 + 1 = 29 records, from 7 + 1 + 1 = 9 participants (checked against the database on 2026-12-23).
- **Participants whose last record is before November 2022:** 778 participants have no purchase between their last record and their submission (at least November 2022), for example 6 whose last record is in 2018. With complete exports this is observed inactivity, not missing data; it is consistent with D-002 and is examined in Phase 2.

### Survey file

- 5,027 rows, one per participant, with 23 columns. Every purchase ID has a survey row and every survey row has purchases (no unmatched participants in either direction). This is the sharers-only file.
- The seven approved fields (D-022) map to: account sharing `Q-amazon-use-howmany`, household size `Q-amazon-use-hh-size`, shopping frequency `Q-amazon-use-how-oft`, state `Q-demos-state`, age group `Q-demos-age`, income bracket `Q-demos-income`, education `Q-demos-education`. The other 15 columns are excluded (reasons recorded in the Phase 2 utilization matrix).
- Account sharing base rate: 1,481 of 5,027 participants (29.5%) share their account with at least one other person. This is the base rate for the shared-account headline (D-008).
- Small groups to watch under the 30-account rule: age 65 and older (155), income "Prefer not to say" (76), education "Some high school or less" (46) and "Prefer not to say" (32). Education has no "Some college" category in this file.
- State has 52 values, including "I did not reside in the United States" (2 participants).

## Results: Harvard copy

Pending: Harvard Dataverse is down (2026-12-23).
