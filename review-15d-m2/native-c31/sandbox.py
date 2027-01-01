"""CRD Issue 15d C31 -- the schema-43 sandbox (stdlib).

REVIEW MATERIAL ONLY: records, selects and publishes nothing; never writes
``src/``. The sandbox is ``main`` after #268 (``REV``: recorded and selected
C30, with the M2 adapter certified against it) plus only schema 43:

    export(REV)  +  schema43.patch

    venv/Scripts/python.exe -I review-15d-m2/native-c31/sandbox.py build EMPTY_DIR
    venv/Scripts/python.exe -I review-15d-m2/native-c31/sandbox.py check SANDBOX_DIR

Ported from ``review-15d-m2/native-c30/sandbox.py`` with only the pins
changed. ``build`` exports ``REV``'s committed ``src/afterworlds`` (git blobs
only, so no working-tree file reaches it), applies the pinned patch (every hunk
must match exactly) and proves the result: exactly ``FILES`` differ from
``REV``, each at its pinned digest. ``check`` rebuilds in a temporary directory
and requires an existing sandbox to be identical, file for file.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
#: ``main`` after #268: recorded and selected C30 under schema 42, with the
#: M2 adapter certified against it (``CERTIFIED_RELEASE`` = C30's projection).
REV = "5d59a8f57d1f8dd0a8a42444cea6bcfc8adb213c"
PATCH = HERE / "schema43.patch"
PATCH_SHA = "f2c988c0f11abfa9ecd421082958dcad3a8ea83d93da0d5b04be6a96bc1b3e30"  # noqa: E501  # pragma: allowlist secret
#: The files the patch changes, at their schema-43 digests.
FILES = {
    "afterworlds/ingestion/mechanical/projection.py": "78f8535410363a13fdfb44e865be61a3450458800a2ccbcbb8c3d8010812feb4",  # noqa: E501  # pragma: allowlist secret
    "afterworlds/ingestion/mechanical/representation.py": "7a905d67f7175675e45115270e7806218a0bc034f8e88acafbe0012a05870c46",  # noqa: E501  # pragma: allowlist secret
    "afterworlds/ingestion/mechanical/schema_lift.py": "005b03656f451a4a82c8df57b068926b70c1811deae3b28e3bdc1fc9c69adc95",  # noqa: E501  # pragma: allowlist secret
}
HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def committed() -> dict[str, bytes]:
    """``src/afterworlds`` at ``REV``, keyed below ``src/``."""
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
    blobs, at = {}, 0
    for n in names:
        eol = out.index(b"\n", at)
        size = int(out[at:eol].split()[2])
        blobs[n[len("src/") :]] = out[eol + 1 : eol + 1 + size]
        at = eol + 1 + size + 1
    return blobs


def apply(patch: bytes, files: dict[str, bytes]) -> list[str]:
    """``patch -p2`` on *files*: every hunk matches exactly or stops."""
    lines = patch.decode("utf-8").split("\n")
    done, i = [], 0
    while i < len(lines):
        if not lines[i].startswith("--- a/"):
            i += 1
            continue
        rel = lines[i + 1].removeprefix("+++ b/src/")
        old = files[rel].decode("utf-8").split("\n")
        new: list[str] = []
        at = 0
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
        files[rel] = "\n".join(new).encode("utf-8")
        done.append(rel)
    return done


def tree(root: Path) -> dict[str, str]:
    return {
        p.relative_to(root).as_posix(): sha(p.read_bytes())
        for p in sorted(root.rglob("*"))
        if p.is_file() and "__pycache__" not in p.parts
    }


def build(target: Path) -> dict[str, object]:
    if target.exists() and any(target.iterdir()):
        raise SystemExit(f"{target} is not empty")
    patch = PATCH.read_bytes()
    assert sha(patch) == PATCH_SHA, "schema43.patch moved"
    head = committed()
    files = dict(head)
    patched = apply(patch, files)
    for rel, data in files.items():
        path = target / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    built = tree(target)
    head_sha = {k: sha(v) for k, v in head.items()}
    differ = sorted(
        k for k in built.keys() | head_sha if built.get(k) != head_sha.get(k)
    )
    proof: dict[str, object] = {
        "rev": REV,
        "patch_sha256": PATCH_SHA,
        "files": len(built),
        "patched": sorted(patched),
        "differing_from_rev": differ,
        "differing": {k: built[k] for k in differ},
        "tree_sha256": sha(json.dumps(built, sort_keys=True).encode()),
        "no_crlf": not any(b"\r\n" in files[k] for k in differ),
    }
    assert differ == sorted(FILES) == sorted(patched), proof
    assert proof["no_crlf"], proof
    assert all(built[k] == d for k, d in FILES.items()), proof["differing"]
    return proof


def check(sandbox: Path) -> dict[str, object]:
    with tempfile.TemporaryDirectory() as tmp:
        proof = build(Path(tmp) / "fresh")
        fresh = tree(Path(tmp) / "fresh")
    have = tree(sandbox)
    differ = sorted(
        k for k in fresh.keys() | have.keys() if fresh.get(k) != have.get(k)
    )
    assert not differ, differ[:10]
    return {**proof, "sandbox": str(sandbox), "identical_to_a_fresh_build": True}


if __name__ == "__main__":
    cmd, *rest = sys.argv[1:] or [""]
    if cmd == "build" and rest:
        print(json.dumps(build(Path(rest[0]).resolve()), indent=1))
    elif cmd == "check" and rest:
        print(json.dumps(check(Path(rest[0]).resolve()), indent=1))
    else:
        raise SystemExit(__doc__)
