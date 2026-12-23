# Amazon Customer Retention, Churn and Seasonality Analytics

**Status: in development (Phase 0 of 13).** No findings are published yet; results are added only after the pipeline reproduces them.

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

Download instructions, file hashes and source versions will be documented in Phase 1.

## Project documents

- [Specification](docs/requirements.md)
- [Implementation plan](docs/implementation_plan.md)
- [Progress and decisions log](docs/progress_and_decisions_log.md)
