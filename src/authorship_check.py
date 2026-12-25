"""Check that the owner is the only author of the repository's history (D-066).

    python -m src.authorship_check

Every commit on every ref must have the owner as author and committer, and no commit message may carry a
co-author trailer or a "Generated with" line. Prints a summary and exits with status 1 if any commit fails.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OWNER = ("Advait Kulkarni", "145232246+advkulkarni7@users.noreply.github.com")   # GitHub no-reply address
FORBIDDEN_LINE = re.compile(r"^[ \t]*co-authored-by[ \t]*:|^[^\w]*generated with\b", re.I)
FIELD, RECORD = "\x1f", "\x1e"


def commits(root: Path = ROOT) -> list[dict]:
    """Every commit reachable from any ref: hash, author, committer and message."""
    fmt = FIELD.join(["%H", "%an", "%ae", "%cn", "%ce", "%B"]) + RECORD
    out = subprocess.run(["git", "-C", str(root), "log", "--all", f"--format={fmt}"], check=True,
                         capture_output=True, text=True, encoding="utf-8").stdout
    keys = ("hash", "author_name", "author_email", "committer_name", "committer_email", "message")
    return [dict(zip(keys, r.strip("\n").split(FIELD))) for r in out.split(RECORD) if r.strip()]


def problems(records: list[dict], owner: tuple[str, str] = OWNER) -> list[str]:
    found = []
    for c in records:
        short = c["hash"][:7]
        if (c["author_name"], c["author_email"]) != owner:
            found.append(f"{short}: author is {c['author_name']} <{c['author_email']}>")
        if (c["committer_name"], c["committer_email"]) != owner:
            found.append(f"{short}: committer is {c['committer_name']} <{c['committer_email']}>")
        for line in c["message"].splitlines():
            if FORBIDDEN_LINE.search(line):
                found.append(f"{short}: message line {line.strip()!r}")
    return found


def main() -> int:
    records = commits()
    found = problems(records)
    print(f"Checked {len(records)} commits on all refs: author and committer must be {OWNER[0]} <{OWNER[1]}>, "
          "with no co-author trailer or \"Generated with\" line.")
    if found:
        print(f"{len(found)} finding(s):")
        for f in found:
            print(f"  - {f}")
        return 1
    print("Every commit has the owner as its only author and committer.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
