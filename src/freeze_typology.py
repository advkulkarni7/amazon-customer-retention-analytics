"""Freeze the category typology (decision D-037, amendment A1).

    python -m src.freeze_typology

Writes data/reference/category_typology_frozen.csv from core.category_types in
the real database, as computed by the latest category_framework run. Run once,
after the owner signs off the cut-offs and before any 2021 outcome exists; then
set category_types.frozen to true. From then on the pipeline loads this file and
fails if a recomputation with the configured cut-offs would differ.
"""

from __future__ import annotations

import sys
from datetime import date

from src.config import load_config, resolve_path
from src.core_model import FROZEN_TYPOLOGY_PATH
from src.db import connect


def main() -> int:
    cfg = load_config()
    if cfg["category_types"]["frozen"]:
        print(f"category_types.frozen is already true; {FROZEN_TYPOLOGY_PATH} is not rewritten.", file=sys.stderr)
        return 2
    con = connect(resolve_path(cfg, "database"))
    try:
        outcome_tables = con.execute(
            "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = 'outcome'"
        ).fetchone()[0]
        if outcome_tables:
            print("outcome tables already exist; the typology must be frozen before any outcome is calculated.",
                  file=sys.stderr)
            return 1
        con.execute(
            f"""COPY (
                SELECT category, category_type, type_basis,
                       DATE '{date.today()}' AS frozen_on,
                       '{cfg['category_types']['data_end']}' AS data_end,
                       '{cfg['category_types']['gap_measure']}' AS gap_measure,
                       '{cfg['sources']['analysis_source']}' AS analysis_source
                FROM core.category_types ORDER BY category
            ) TO '{FROZEN_TYPOLOGY_PATH.as_posix()}' (HEADER)"""
        )
        rows = con.execute(
            "SELECT category_type, COUNT(*) FROM core.category_types GROUP BY 1 ORDER BY 1"
        ).fetchall()
    finally:
        con.close()
    print(f"wrote {FROZEN_TYPOLOGY_PATH}: " + ", ".join(f"{t} {n}" for t, n in rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
