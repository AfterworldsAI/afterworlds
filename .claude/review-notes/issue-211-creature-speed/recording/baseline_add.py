"""Add narrow ``.secrets.baseline`` entries for this PR's checksum files.

Scans only the files named on the command line, with the baseline's own
plugins and filters, and adds what is found to the baseline as
``is_secret: false``. Every existing entry, the scanner configuration and
``generated_at`` are left as they are. For a file already in the baseline,
only findings it does not hold yet are added, and an entry whose literal has
moved to another line gets its new line number (the hook otherwise rewrites
the whole baseline to do that). Prints the per-file counts.
Run from the repository root:

    venv/Scripts/python.exe <this file> FILE [FILE ...]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from detect_secrets.core import baseline
from detect_secrets.core.secrets_collection import SecretsCollection

BASELINE = Path(".secrets.baseline")


def _key(entry: dict[str, object]) -> str:
    """An entry without its line number."""
    return json.dumps({k: v for k, v in entry.items() if k != "line_number"})


def main() -> None:
    raw = json.loads(BASELINE.read_text("utf-8"))
    before = [_key(e) for v in raw["results"].values() for e in v]
    baseline.load(json.loads(BASELINE.read_text("utf-8")), str(BASELINE))
    found = SecretsCollection()
    for name in sys.argv[1:]:
        found.scan_file(name)
    total = 0
    for name, entries in sorted(found.json().items()):
        held = raw["results"].setdefault(name, [])
        known = {e["hashed_secret"] for e in held}
        new = [e for e in entries if e["hashed_secret"] not in known]
        moved = 0
        for hashed in known:
            now = sorted(
                e["line_number"] for e in entries if e["hashed_secret"] == hashed
            )
            mine = sorted(
                (e for e in held if e["hashed_secret"] == hashed),
                key=lambda e: e["line_number"],
            )
            assert len(now) == len(mine), (name, hashed)
            for entry, line in zip(mine, now, strict=True):
                moved += entry["line_number"] != line
                entry["line_number"] = line
        for entry in new:
            assert entry["type"] == "Hex High Entropy String", entry["type"]
            entry["is_secret"] = False
        held.extend(new)
        total += len(new)
        print(len(new), "added,", moved, "line numbers moved:", name)
    after = [_key(e) for v in raw["results"].values() for e in v]
    assert sorted(after) == sorted([*before, *after[len(before) :]])
    assert len(after) == len(before) + total
    raw["results"] = dict(sorted(raw["results"].items()))
    BASELINE.write_text(json.dumps(raw, indent=2) + "\n", "utf-8", newline="\n")
    print("added", total, "entries")


if __name__ == "__main__":
    main()
