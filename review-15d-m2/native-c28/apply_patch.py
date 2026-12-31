"""CRD Issue 15d -- apply ``schema40.patch`` to an export of ``src`` (stdlib).

REVIEW MATERIAL ONLY. Equivalent to ``patch -p2`` run inside SANDBOX_SRC, for
shells where ``patch`` is unavailable. Every hunk must match its context and
removed lines exactly, at the line its header names; anything else stops.
Copied from ``review-15d-m1/native-c27/apply_patch.py`` but for the patch name.

    python -I review-15d-m2/native-c28/apply_patch.py SANDBOX_SRC
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

PATCH = Path(__file__).resolve().parent / "schema40.patch"
HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def apply(root: Path) -> list[str]:
    lines = PATCH.read_bytes().decode("utf-8").split("\n")
    done, i = [], 0
    while i < len(lines):
        if not lines[i].startswith("--- a/"):
            i += 1
            continue
        rel = lines[i + 1].removeprefix("+++ b/src/")
        target = root / rel
        old = target.read_bytes().decode("utf-8").split("\n")
        new: list[str] = []
        at = 0  # next unread line of old (0-based)
        i += 2
        while i < len(lines) and lines[i].startswith("@@"):
            m = HUNK.match(lines[i])
            assert m, lines[i]
            start = int(m.group(1)) - 1 if m.group(2) != "0" else int(m.group(1))
            assert start >= at, (rel, lines[i])
            new += old[at:start]
            at = start
            i += 1
            while i < len(lines) and lines[i][:1] in (" ", "-", "+"):
                tag, body = lines[i][0], lines[i][1:]
                if tag in " -":
                    assert old[at] == body, (rel, at + 1, body)
                    at += 1
                if tag in " +":
                    new.append(body)
                i += 1
        new += old[at:]
        target.write_bytes("\n".join(new).encode("utf-8"))
        done.append(rel)
    return done


if __name__ == "__main__":
    for name in apply(Path(sys.argv[1])):
        print("patched", name)
