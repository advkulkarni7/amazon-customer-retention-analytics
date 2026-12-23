# Synthetic test fixtures

Every record in this folder is **synthetic**. Customer IDs start with `SYN-`, product IDs with `SYNP`, and titles with "Synthetic". These files exist only so automated tests and GitHub Actions can run without the real dataset. They are never used for analysis.

`amazon-purchases.csv` follows the documented source layout. `survey.csv` uses the real survey column names for the approved fields (checked against the Kaggle copy in Phase 1). It holds the seven approved survey fields (decision D-022) plus `Q-not-approved-example`, a stand-in for the excluded fields, so tests can confirm that excluded fields never reach the staging tables (`tests/test_quality.py`). Phase 2 tests point the analysis source at the main fixture through a temporary configuration, because it holds every edge case.

`kaggle/` holds a synthetic comparison copy for testing the Harvard-vs-Kaggle comparison: `survey.csv` is byte-identical to the main fixture, and `amazon-purchases.csv` differs by exactly one row on each side (the 2020-01-15 SYN-C006 row is missing; a 2021-04-02 row is added). Both copies end with the same seven Phase 2 edge-case rows.

## Edge cases covered

| Rows (date, customer) | Case |
|---|---|
| 2017-12-31, SYN-C001 | Purchase before the analysis window |
| 2018-01-01, SYN-C001 | First day of the analysis window |
| 2019-03-01, SYN-C001 (3 rows) | Three products on one day; two coffee products on one day |
| 2020-02-29, SYN-C001 | Leap day |
| 2021-08-02, SYN-C001 | Exactly 90 days before the 2021-10-31 snapshot |
| 2021-08-03, SYN-C001 | 89 days before the 2021-10-31 snapshot; activity in another category during the pet food inactivity window |
| 2021-11-01, SYN-C001 | One day after the snapshot |
| 2022-10-31, SYN-C001 | Exactly 365 days after the snapshot; last day of the analysis window |
| 2022-11-01, SYN-C001 | 366 days after the snapshot; outside the analysis window |
| SYN-C002 (2018–2021) | Holiday-only purchaser; annual calendar buyer; different product each year |
| 2020-06-15, SYN-C003 | Missing category and missing shipping state |
| 2020-06-15, SYN-C003 (2 rows) | Exact repeated source row |
| 2020-07-04, SYN-C003 | Gift card title; missing product ID |
| SYNP000009 | One product ID with two category labels |
| 2022-05-20, SYN-C003 | Missing title |
| 2023-01-15, SYN-C003 | After the analysis window, before collection ended |
| 2024-08-15, SYN-C003 | After collection ended (2023-03-20) |
| SYN-C004 | First observed in 2019 (no 2018 purchases); high unit price; extreme quantity |
| SYN-C005 | Survey participant with no purchases |
| SYN-C006 | Purchases with no matching survey participant |
| 2020-11-27, SYN-C004 | Promotional price ($0.99) for a product whose median is $9.99 over five records: abnormal price (Phase 2) |
| 2020-13-01, SYN-C003 | Impossible date: quarantined |
| 2021-05-05, SYN-C003 | Price finer than cents ($3.999): quarantined |
| 2021-05-06, SYN-C003 | Zero quantity: quarantined |
| 2021-12-15, SYN-C003 (3 rows) | Gift card found by title only (category says video game); a "[Digital Code]" video game that is not a gift card; a gift-card holder (accessory, not a candidate) |
