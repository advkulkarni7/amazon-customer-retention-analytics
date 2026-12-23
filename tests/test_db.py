"""SQL rendering and execution."""

import pytest

from src.config import load_config
from src.db import connect, render_sql, run_sql_file, sql_params


def test_render_sql_substitutes_placeholders():
    sql = render_sql("SELECT DATE '${analysis_end}' AS d", {"analysis_end": "2022-10-31"})
    assert sql == "SELECT DATE '2022-10-31' AS d"


def test_render_sql_rejects_unknown_placeholder():
    with pytest.raises(KeyError):
        render_sql("SELECT ${not_configured}", {})


def test_run_sql_file_executes_every_statement(tmp_path):
    script = tmp_path / "script.sql"
    script.write_text(
        "CREATE TABLE t (d DATE);\n"
        "INSERT INTO t VALUES (DATE '${analysis_start}');\n"
        "INSERT INTO t VALUES (DATE '${analysis_end}');\n",
        encoding="utf-8",
    )
    con = connect(tmp_path / "test.duckdb")
    try:
        run_sql_file(con, script, sql_params(load_config()))
        rows = con.execute("SELECT CAST(d AS VARCHAR) FROM t ORDER BY d").fetchall()
    finally:
        con.close()
    assert rows == [("2018-01-01",), ("2022-10-31",)]


def test_sql_params_are_iso_dates():
    params = sql_params(load_config())
    assert params["analysis_start"] == "2018-01-01"
    assert params["analysis_end"] == "2022-10-31"
    assert params["collection_end"] == "2023-03-20"
