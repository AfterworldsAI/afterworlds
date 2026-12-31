"""Export ``src/afterworlds`` at REV into SANDBOX_SRC/afterworlds with read-only git.

    python -I review-15d-m2/native-c28/export_sandbox.py SANDBOX_SRC

Reads committed blobs only (``git ls-tree`` plus ``git cat-file --batch``), so
other sessions' uncommitted work never reaches the sandbox. Refuses a
non-empty target. Then apply ``schema40.patch`` with ``apply_patch.py``.
Copied from ``review-15d-m1/native-c27/export_sandbox.py`` but for REV =
#266's merge, which holds recorded C27.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
REV = "98469ace"


def main() -> None:
    target = Path(sys.argv[1]).resolve()
    if target.exists() and any(target.iterdir()):
        raise SystemExit(f"{target} is not empty")
    names = subprocess.run(
        ["git", "ls-tree", "-r", "--name-only", REV, "src/afterworlds"],
        cwd=REPO,
        capture_output=True,
        check=True,
        text=True,
    ).stdout.split()
    out = subprocess.run(
        ["git", "cat-file", "--batch"],
        cwd=REPO,
        input="".join(f"{REV}:{n}\n" for n in names).encode(),
        capture_output=True,
        check=True,
    ).stdout
    at = 0
    for n in names:
        eol = out.index(b"\n", at)
        size = int(out[at:eol].split()[2])
        path = target / n[len("src/") :]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(out[eol + 1 : eol + 1 + size])
        at = eol + 1 + size + 1
    print(len(names), "files exported at", REV)


if __name__ == "__main__":
    main()
