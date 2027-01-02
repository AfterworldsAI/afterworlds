"""CRD Issue 15d C31 -- write ``schema43.patch`` from two src trees (stdlib).

REVIEW MATERIAL ONLY. ``OLD`` is export(REV) (``sandbox.py``'s ``committed``),
``NEW`` the same tree with the schema-43 edits; only ``sandbox.FILES`` may
differ. The patch is unified with three lines of context, LF, in the form
``sandbox.apply`` reads:

    venv/Scripts/python.exe -I review-15d-m2/native-c31/make_patch.py OLD NEW
"""

from __future__ import annotations

import difflib
import hashlib
import importlib.util
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("c31_sandbox", HERE / "sandbox.py")
assert _spec and _spec.loader
sb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sb)


def main(old: Path, new: Path) -> None:
    before, after = sb.tree(old), sb.tree(new)
    differ = sorted(
        k for k in before.keys() | after.keys() if before.get(k) != after.get(k)
    )
    assert differ == sorted(sb.FILES), differ
    out: list[str] = []
    for rel in differ:
        a = (old / rel).read_text(encoding="utf-8").split("\n")
        b = (new / rel).read_text(encoding="utf-8").split("\n")
        name = f"src/{rel}"
        out.append(f"diff --git a/{name} b/{name}")
        out.extend(
            difflib.unified_diff(a, b, f"a/{name}", f"b/{name}", n=3, lineterm="")
        )
    data = ("\n".join(out) + "\n").encode("utf-8")
    assert b"\r" not in data
    (HERE / "schema43.patch").write_bytes(data)
    print(hashlib.sha256(data).hexdigest(), len(out), "lines")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
