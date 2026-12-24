"""Scan the whole git history for private data before anything is published.

    python -m src.history_scan

Checks every object reachable from any ref or the reflog (not only the current files):
  - paths that must never be committed: raw data, processed data, the database, archives, credentials;
  - files over the size limit (raw extracts tend to be large);
  - blobs that look like the raw purchase file (its header) outside the synthetic test fixtures;
  - customer identifiers: the survey response ID pattern, and, when the raw survey file or the local database is
    available, the actual identifiers.
Excel files (.xlsx) are zip archives, so their parts are unpacked before the content checks.
Prints a summary and exits with status 1 if anything is found.
"""

from __future__ import annotations

import csv
import io
import re
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FORBIDDEN = [r"^data/raw/(?!\.gitkeep$)", r"^data/processed/(?!\.gitkeep$)", r"^database/(?!\.gitkeep$)",
             r"\.duckdb(\.wal)?$", r"\.zip$", r"(^|/)kaggle\.json$", r"(^|/)\.env$", r"\.parquet$", r"\.twbx?$",
             r"^local/"]
SIZE_LIMIT = 20 * 1024 * 1024
RAW_HEADER = b"Order Date,Purchase Price Per Unit,Quantity"
ID_PATTERN = re.compile(rb"\bR_[0-9A-Za-z]{15}\b")
FIXTURES = "tests/fixtures/"


def _git(*args: str) -> bytes:
    return subprocess.run(["git", "-C", str(ROOT), *args], check=True, capture_output=True).stdout


def known_identifiers() -> set[bytes]:
    """Actual participant IDs from the raw survey file or the local database, if present (never committed)."""
    for path in (ROOT / "data" / "raw" / "kaggle" / "survey.csv", ROOT / "data" / "raw" / "survey.csv"):
        if path.is_file():
            with path.open(encoding="utf-8-sig", newline="") as handle:
                reader = csv.DictReader(handle)
                key = next((c for c in reader.fieldnames or [] if "responseid" in c.lower().replace(" ", "")), None)
                if key:
                    return {row[key].encode() for row in reader if row[key]}
    database = ROOT / "database" / "amazon_analytics.duckdb"
    if database.is_file():
        try:
            import duckdb
            con = duckdb.connect(str(database), read_only=True)
            ids = {r[0].encode() for r in con.execute("SELECT customer_id FROM core.dim_customer").fetchall()}
            con.close()
            return ids
        except Exception:                          # noqa: BLE001 - the scan still runs on patterns alone
            return set()
    return set()


def _searchable(content: bytes, names: set[str]) -> bytes:
    """The bytes to search: an Excel file's unpacked parts (its cells are compressed inside a zip), else the blob."""
    if not any(n.lower().endswith((".xlsx", ".xlsm")) for n in names):
        return content
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            return b"\n".join(archive.read(n) for n in archive.namelist())
    except zipfile.BadZipFile:
        return content


def scan() -> dict:
    objects = _git("rev-list", "--objects", "--all", "--reflog").decode("utf-8", "replace").splitlines()
    commits = len(_git("rev-list", "--all", "--reflog").splitlines())
    paths: dict[str, set[str]] = {}
    for line in objects:
        sha, _, path = line.partition(" ")
        if path:
            paths.setdefault(sha, set()).add(path)
    ids = known_identifiers()
    findings: list[str] = []
    blobs = workbooks = 0
    batch = subprocess.Popen(["git", "-C", str(ROOT), "cat-file", "--batch"], stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE)
    assert batch.stdin and batch.stdout
    for sha, names in paths.items():
        batch.stdin.write(sha.encode() + b"\n")
        batch.stdin.flush()
        header = batch.stdout.readline().split()
        if len(header) < 3:
            continue
        kind, size = header[1], int(header[2])
        content = batch.stdout.read(size)
        batch.stdout.read(1)
        if kind != b"blob":
            continue
        blobs += 1
        for name in sorted(names):
            if any(re.search(p, name) for p in FORBIDDEN):
                findings.append(f"forbidden path in history: {name}")
        if size > SIZE_LIMIT:
            findings.append(f"large file in history ({size / 1e6:.1f} MB): {', '.join(sorted(names))}")
        unpacked = _searchable(content, names)
        is_workbook = unpacked is not content
        workbooks += is_workbook
        raw_like = (all(h in unpacked for h in RAW_HEADER.split(b",")) if is_workbook   # one header per cell
                    else RAW_HEADER in content[:500])
        if raw_like and not all(n.startswith(FIXTURES) for n in names):
            findings.append(f"raw purchase-file header in: {', '.join(sorted(names))}")
        matches = set(ID_PATTERN.findall(unpacked))
        real = matches & ids if ids else matches
        if real:
            findings.append(f"{len(real)} customer identifier(s) in: {', '.join(sorted(names))}")
    batch.stdin.close()
    batch.wait()
    return {"commits": commits, "blobs": blobs, "workbooks": workbooks, "paths": sum(len(v) for v in paths.values()),
            "identifiers_known": len(ids), "findings": findings}


def main() -> int:
    result = scan()
    print(f"Scanned {result['commits']} commits, {result['blobs']} blobs ({result['paths']} paths; "
          f"{result['workbooks']} Excel files unpacked) across all refs and the reflog; checked against {result['identifiers_known']:,} known customer identifiers and the ID pattern.")
    if result["findings"]:
        print(f"{len(result['findings'])} finding(s):")
        for f in result["findings"]:
            print(f"  - {f}")
        return 1
    print("No raw data, database files, archives, credentials or customer identifiers found in the history.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
