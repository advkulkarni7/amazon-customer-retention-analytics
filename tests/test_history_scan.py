"""The git-history scan finds private data anywhere in the history, not only in the current files."""

import subprocess

import pytest

import src.history_scan as history_scan


def _git(repo, *args):
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


@pytest.fixture()
def repo(tmp_path, monkeypatch):
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.email", "test@example.invalid")
    _git(tmp_path, "config", "user.name", "test")
    (tmp_path / "README.md").write_text("clean\n", encoding="utf-8")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-q", "-m", "clean")
    monkeypatch.setattr(history_scan, "ROOT", tmp_path)
    return tmp_path


def test_clean_history_passes(repo):
    assert history_scan.scan()["findings"] == []


def test_removed_files_are_still_found(repo):
    (repo / "database").mkdir()
    (repo / "database" / "x.duckdb").write_bytes(b"not really a database")
    (repo / "notes.csv").write_text("id\nR_" + "a1B2c3D4e5F6g7H" + "\n", encoding="utf-8")   # synthetic, pattern-shaped
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "oops")
    _git(repo, "rm", "-q", "-r", "database", "notes.csv")
    _git(repo, "commit", "-q", "-m", "remove again")              # gone from the current files, not from history
    findings = history_scan.scan()["findings"]
    assert any("database/x.duckdb" in f for f in findings)
    assert any("customer identifier" in f and "notes.csv" in f for f in findings)


def test_identifiers_inside_an_excel_file_are_found(repo):
    """Excel files are zip archives: the scan unpacks them, so an identifier in a cell is not hidden by compression."""
    from openpyxl import Workbook
    wb = Workbook()
    wb.active.append(["id"])
    wb.active.append(["R_" + "a1B2c3D4e5F6g7H"])                    # synthetic, pattern-shaped
    wb.save(repo / "upload.xlsx")
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "workbook")
    result = history_scan.scan()
    assert result["workbooks"] == 1
    assert any("customer identifier" in f and "upload.xlsx" in f for f in result["findings"])


def _package(path, members):
    import zipfile
    with zipfile.ZipFile(path, "w") as z:
        for name, data in members.items():
            z.writestr(name, data)


def test_the_allowed_packaged_workbook_is_unpacked_and_checked(repo):
    """The one allowed .twbx may hold the workbook and the public upload files only, with no local path; an
    identifier inside an Excel file inside it is still found."""
    from openpyxl import Workbook
    (repo / "dashboards" / "tableau").mkdir(parents=True)
    wb = Workbook()
    wb.active.append(["id"])
    wb.active.append(["R_" + "a1B2c3D4e5F6g7H"])                    # synthetic, pattern-shaped
    wb.save(repo / "inner.xlsx")
    allowed = repo / "dashboards" / "tableau" / "amazon_customer_retention_dashboards.twbx"
    _package(allowed, {"w.twb": b"<workbook filename='C:/Users/someone/w.xlsx'/>", "extra.txt": b"x",
                       "Data/public_exports/a.xlsx": (repo / "inner.xlsx").read_bytes()})
    _package(repo / "dashboards" / "tableau" / "other.twbx", {"w.twb": b"<workbook/>"})
    (repo / "inner.xlsx").unlink()
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "packages")
    result = history_scan.scan()
    findings = result["findings"]
    assert result["packages"] == 2
    assert not any("forbidden path" in f and "amazon_customer_retention_dashboards.twbx" in f for f in findings)
    assert any("forbidden path" in f and "other.twbx" in f for f in findings)
    assert any("unexpected file extra.txt" in f for f in findings)
    assert any("local path" in f and "C:/" in f for f in findings)
    assert any("customer identifier" in f and "amazon_customer_retention_dashboards.twbx" in f for f in findings)


def test_a_clean_packaged_workbook_passes(repo):
    (repo / "dashboards" / "tableau").mkdir(parents=True)
    _package(repo / "dashboards" / "tableau" / "amazon_customer_retention_dashboards.twbx",
             {"w.twb": b"<workbook><connection filename='Data/public_exports/a.xlsx'/></workbook>",
              "Data/public_exports/a.xlsx": b"not a real workbook"})
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "package")
    assert history_scan.scan()["findings"] == []
