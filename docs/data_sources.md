# Data sources

Status (2026-12-24, Phase 13): **the analysis uses the Kaggle mirror of doi:10.7910/DVN/YGLYDY, which matches the published totals (1,850,717 records, 5,027 participants); the comparison with the Harvard original is pending.** This is the D-031 fallback statement: Harvard Dataverse was still unavailable when the project reached Phase 13, so the statement replaces the rule that kept numbers out of public materials. Publishing anything still needs the owner's approval.

**Harvard check, 2026-12-24.** The Dataverse API redirected the dataset request for doi:10.7910/DVN/YGLYDY to its support status page (`support.dataverse.harvard.edu/status`), which is how the service responds during an outage; the home page and the dataset page returned empty responses to automated requests, and the status page refused automated access. The check was made from this machine with no credentials. The owner can confirm in a browser; if the files can be downloaded, the steps below apply and the comparison runs before any public number is final.

**Provisional analysis source (D-031).** Until the Harvard-vs-Kaggle comparison passes, the analysis runs on the Kaggle copy (`sources.analysis_source: kaggle` in `config.yaml`) and every result, report, export and public figure is labelled as based on it. When Harvard returns, its files are downloaded and compared row by row; if they differ, the affected phases are rerun and `docs/public_figures.csv` is regenerated (the public documents are checked against it automatically). Still open: the comparison, the dataset version label, the license (pending, see below) and the `fields.csv` check of the survey mapping. The survey questions documented in the dataset paper and the study website stand in for `fields.csv`.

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
