# Amazon Customer Retention, Churn and Seasonality Analytics

**Status: in development (Phase 10 of 13).** No findings are published yet; results are added only after the pipeline reproduces them and the source check below is complete.

How can an e-commerce retailer tell customers who are genuinely disengaging from customers who are following normal purchasing cycles, seasonal behavior or one-time purchasing patterns? This project tests a hypothetical 90-day inactivity policy against five years of crowdsourced U.S. Amazon purchase histories, using SQL (DuckDB), Python, Tableau Public and Excel.

## Setup (Windows PowerShell)

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

## Running

```powershell
python -m pytest                     # automated tests (synthetic data only)
python run_pipeline.py --dry-run     # list pipeline stages and their status
python run_pipeline.py --fixtures    # run the pipeline on synthetic test data
python run_pipeline.py               # run on the real data in data/raw/
```

## Data

The source data is not included in this repository. It comes from:

Berke, A., et al. (2024). *Open e-commerce 1.0, five years of crowdsourced U.S. Amazon purchase histories with user demographics.* Scientific Data. Dataset: Harvard Dataverse, doi:10.7910/DVN/YGLYDY.

The files are placed unchanged in the project:

- Harvard Dataverse files (canonical), downloaded **manually in a browser** in original format: `data/raw/amazon-purchases.csv`, `data/raw/survey.csv`, `data/raw/fields.csv`
- Kaggle mirror, downloaded from Kaggle's public download endpoint and extracted unchanged: `data/raw/kaggle/`

**Provisional source.** Harvard Dataverse was unavailable when the analysis started, so the pipeline currently runs on the Kaggle mirror (`sources.analysis_source` in `config.yaml`). Every result is labelled as provisional until the row-by-row comparison with the Harvard original passes.

The pipeline never modifies them. It records each file's SHA-256, MD5, size, timestamp, columns and row count in [data/reference/source_register.csv](data/reference/source_register.csv). The CPI-U series used for inflation adjustment is downloaded once from FRED and stored in `data/reference/cpi/`. Full steps and source details: [docs/data_sources.md](docs/data_sources.md).

## Project documents

- [Specification](docs/requirements.md)
- [Implementation plan](docs/implementation_plan.md)
- [Progress and decisions log](docs/progress_and_decisions_log.md)
- [Data sources](docs/data_sources.md)
