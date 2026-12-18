"""Read-only: for every test file changed since ``BASE`` (tracked edits) that
the inventory links, collect its node IDs and list linked IDs that no longer
collect (renamed or removed), with the rows that link them.

    venv/Scripts/python.exe review-15d-m1/m1-protections/inventory/linked_ids.py
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
BASE = "fdf3e992"
PY = sys.executable


def changed_test_files() -> list[str]:
    out = subprocess.run(
        ["git", "diff", "--name-only", BASE, "--", "tests"],
        cwd=REPO,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return sorted(p for p in out.split() if p.endswith(".py"))


def collected(files: list[str]) -> set[str]:
    out = subprocess.run(
        [PY, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider", *files],
        cwd=REPO,
        capture_output=True,
        text=True,
    ).stdout
    return {line.strip() for line in out.splitlines() if "::" in line}


def main() -> None:
    inv = json.loads(
        (REPO / "docs/architecture/issue-15d-srd-inventory/inventory.json").read_text(
            "utf-8"
        )
    )
    linked: dict[str, list[str]] = {}
    for row in inv["rows"]:
        for t in (row.get("proof") or {}).get("tests") or []:
            linked.setdefault(t, []).append(row["id"])
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import protections_refresh as p

    added = {t for ids in p.ADDED.values() for t in ids}
    files = sorted(
        {f for f in changed_test_files() if any(t.startswith(f + "::") for t in linked)}
        | {t.partition("::")[0] for t in added}
    )
    print("changed linked files and files of added IDs:", files)
    ids = collected(files)
    print("collected:", len(ids))
    absent = sorted(t for t in linked if t.partition("::")[0] in files and t not in ids)
    print("linked but not collected:", len(absent))
    for t in absent:
        print("  ", t, "<-", linked[t])
    missing = sorted(added - ids)
    print("added but not collected:", len(missing))
    for t in missing:
        print("  ", t)


if __name__ == "__main__":
    main()
