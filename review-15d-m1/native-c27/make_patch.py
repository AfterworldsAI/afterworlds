"""CRD Issue 15d C27 -- write ``schema39.patch`` from the sandbox (stdlib).

REVIEW MATERIAL ONLY. Diffs the four sandbox files against their committed
blobs at REV; ``--check DIR`` instead exports REV into the empty DIR, applies
the patch and proves every source file then equals the sandbox's. Copied from
``native-c26/make_patch.py`` but for REV, the sandbox and the patch name.

    python review-15d-m1/native-c27/make_patch.py
    python review-15d-m1/native-c27/make_patch.py --check EMPTY_DIR
"""

from __future__ import annotations

import difflib
import hashlib
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
REV = "08ffd5e7"
SANDBOX = HERE / "sandbox-src"
FILES = [
    f"afterworlds/ingestion/mechanical/{n}.py"
    for n in ("projection", "representation", "schema_lift", "validation")
]


def committed(rel: str) -> str:
    return subprocess.run(
        ["git", "show", f"{REV}:src/{rel}"], cwd=REPO, capture_output=True, check=True
    ).stdout.decode("utf-8")


def write() -> None:
    out: list[str] = []
    for rel in FILES:
        old = committed(rel).split("\n")
        new = (SANDBOX / rel).read_bytes().decode("utf-8").split("\n")
        assert old != new, rel
        # Git's separator also ends the previous file's last hunk for apply_patch.
        out.append(f"diff --git a/src/{rel} b/src/{rel}")
        out += difflib.unified_diff(
            old, new, f"a/src/{rel}", f"b/src/{rel}", lineterm="", n=3
        )
    (HERE / "schema39.patch").write_bytes(("\n".join(out) + "\n").encode("utf-8"))
    print("wrote schema39.patch,", len(out), "lines")


def tree(root: Path) -> dict[str, str]:
    return {
        p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in root.rglob("*")
        if p.is_file() and "__pycache__" not in p.parts
    }


def check(target: Path) -> None:
    run = [sys.executable, "-I"]
    subprocess.run([*run, str(HERE / "export_sandbox.py"), str(target)], check=True)
    subprocess.run([*run, str(HERE / "apply_patch.py"), str(target)], check=True)
    fresh, sandbox = tree(target), tree(SANDBOX)
    differ = sorted(
        k for k in fresh.keys() | sandbox.keys() if fresh.get(k) != sandbox.get(k)
    )
    assert not differ, differ
    print("export + patch == sandbox:", len(fresh), "files")
    for rel in FILES:
        print(rel, sandbox[rel])


if __name__ == "__main__":
    if sys.argv[1:2] == ["--check"]:
        check(Path(sys.argv[2]).resolve())
    else:
        write()
