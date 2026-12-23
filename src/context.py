"""Shared types for pipeline stages."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import duckdb


class StageError(RuntimeError):
    """A stage could not complete; the pipeline stops with a failure."""


@dataclass
class StageContext:
    cfg: dict[str, Any]
    con: duckdb.DuckDBPyConnection
    raw_dir: Path
    mode: str  # "real" or "fixtures"
    run_id: str = "adhoc"
    log: Callable[[str], None] = print

    @property
    def is_real(self) -> bool:
        return self.mode == "real"
