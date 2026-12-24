"""DuckDB connection handling and SQL-file execution.

SQL files use ${name} placeholders for configuration values, for example
DATE '${analysis_end}'. An unknown placeholder raises an error instead of
running silently. Write $$ for a literal dollar sign.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from pathlib import Path
from string import Template
from typing import Any

import duckdb


def connect(database: str | Path) -> duckdb.DuckDBPyConnection:
    """Open (or create) a DuckDB database file."""
    path = Path(database)
    path.parent.mkdir(parents=True, exist_ok=True)
    return duckdb.connect(str(path))


def render_sql(text: str, params: Mapping[str, Any]) -> str:
    """Substitute ${name} placeholders with configuration values."""
    return Template(text).substitute({key: str(value) for key, value in params.items()})


def run_sql_file(con: duckdb.DuckDBPyConnection, path: str | Path, params: Mapping[str, Any]) -> None:
    """Render one SQL file and execute all of its statements."""
    con.execute(render_sql(Path(path).read_text(encoding="utf-8"), params))


def run_sql_files(
    con: duckdb.DuckDBPyConnection, paths: Iterable[str | Path], params: Mapping[str, Any]
) -> None:
    """Execute SQL files in the order given."""
    for path in paths:
        run_sql_file(con, path, params)


def sql_literal(value: Any) -> str:
    """A value as a quoted SQL string literal."""
    return "'" + str(value).replace("'", "''") + "'"


def sql_params(cfg: dict[str, Any]) -> dict[str, str]:
    """Configuration values available to SQL files as ${name} placeholders.

    Values used inside quotes in SQL (dates, patterns) are given raw; lists are
    given as ready-made SQL lists of quoted literals.
    """
    analysis, flags = cfg["analysis"], cfg["flags"]
    return {
        "data_start": analysis["data_start"].isoformat(),
        "analysis_start": analysis["start_date"].isoformat(),
        "analysis_end": analysis["end_date"].isoformat(),
        "collection_end": analysis["collection_end"].isoformat(),
        "gift_card_categories": "(" + ", ".join(sql_literal(c) for c in flags["gift_card_categories"]) + ")",
        "gift_card_title_pattern": flags["gift_card_title_pattern"].replace("'", "''"),
        "gift_card_title_exclusion_pattern": flags["gift_card_title_exclusion_pattern"].replace("'", "''"),
        "extreme_quantity_min": str(int(flags["extreme_quantity_min"])),
        "abnormal_price_factor": str(float(flags["abnormal_price_factor"])),
        "abnormal_price_min_product_records": str(int(flags["abnormal_price_min_product_records"])),
        "max_price_decimals": str(int(flags["max_price_decimals"])),
        "min_accounts_per_group": str(cfg["publication"]["min_accounts_per_group"]),
        "holiday_months": sql_list(analysis["holiday_months"]),
        "seasonality_years": sql_list(analysis["seasonality_years"]),
        "gift_card_category": cfg["categories"]["gift_card_analysis_category"].replace("'", "''"),
    }


def sql_list(values) -> str:
    """Numbers as a SQL list, for example (11, 12)."""
    return "(" + ", ".join(str(int(v)) for v in values) + ")"


def replace_if_changed(new: Path, target: Path) -> bool:
    """Move `new` over `target` only if the bytes differ; otherwise delete `new`. Committed files rewritten with
    identical content keep their timestamp, so a run that changes nothing leaves nothing for git to report."""
    new, target = Path(new), Path(target)
    if target.is_file() and target.read_bytes() == new.read_bytes():
        new.unlink()
        return False
    new.replace(target)
    return True


def _xlsx_content(path: Path) -> dict[str, bytes]:
    """The parts of an .xlsx file, without the save timestamps that change on every write."""
    import re
    import zipfile
    with zipfile.ZipFile(path) as archive:
        parts = {name: archive.read(name) for name in archive.namelist()}
    if "docProps/core.xml" in parts:
        parts["docProps/core.xml"] = re.sub(rb"<dcterms:(created|modified)[^>]*>[^<]*</dcterms:\1>", b"",
                                            parts["docProps/core.xml"])
    return parts


def replace_xlsx_if_changed(new: Path, target: Path) -> bool:
    """replace_if_changed for Excel files: openpyxl stamps the save time into the file and the zip entries, so the
    bytes always differ; compare the parts instead, ignoring the created and modified times."""
    new, target = Path(new), Path(target)
    if target.is_file() and _xlsx_content(target) == _xlsx_content(new):
        new.unlink()
        return False
    new.replace(target)
    return True


def copy_to_csv_if_changed(con: duckdb.DuckDBPyConnection, select_sql: str, target: Path,
                           params: list | None = None) -> bool:
    """COPY a query to CSV (with header), replacing `target` only when its content changes."""
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(target.name + ".tmp")
    con.execute(f"COPY ({select_sql}) TO '{temporary.as_posix()}' (HEADER)", params or [])
    return replace_if_changed(temporary, target)
