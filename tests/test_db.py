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


def test_replace_if_changed_keeps_identical_files_untouched(tmp_path):
    import os
    from src.db import replace_if_changed
    target = tmp_path / "register.csv"
    target.write_bytes(b"a,b\n1,2\n")
    os.utime(target, (1_000_000, 1_000_000))
    same = tmp_path / "same.tmp"
    same.write_bytes(b"a,b\n1,2\n")
    assert replace_if_changed(same, target) is False and not same.exists()
    assert target.stat().st_mtime == 1_000_000                  # identical content: the file is not rewritten
    different = tmp_path / "different.tmp"
    different.write_bytes(b"a,b\n1,3\n")
    assert replace_if_changed(different, target) is True and target.read_bytes() == b"a,b\n1,3\n"


def test_replace_xlsx_if_changed_ignores_save_times(tmp_path):
    """openpyxl stamps the save time into every file; an unchanged workbook must still count as unchanged."""
    import os
    import time
    from openpyxl import Workbook
    from src.db import replace_xlsx_if_changed

    def save(path, value):
        wb = Workbook()
        wb.active.append(["a", value])
        wb.save(path)

    target = tmp_path / "upload.xlsx"
    save(target, 1)
    os.utime(target, (1_000_000, 1_000_000))
    time.sleep(1.1)                                                   # a later save time, inside the file too
    save(tmp_path / "same.tmp.xlsx", 1)
    assert replace_xlsx_if_changed(tmp_path / "same.tmp.xlsx", target) is False
    assert target.stat().st_mtime == 1_000_000
    save(tmp_path / "different.tmp.xlsx", 2)
    assert replace_xlsx_if_changed(tmp_path / "different.tmp.xlsx", target) is True
