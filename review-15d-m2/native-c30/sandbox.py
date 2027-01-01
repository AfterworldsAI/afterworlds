"""CRD Issue 15d C30 -- the schema-42 sandbox (stdlib).

REVIEW MATERIAL ONLY: records, selects and publishes nothing; never writes
``src/``. The sandbox is the checked-in, recorded and selected C29 (``REV``)
plus only the schema-42 identity correction:

    export(REV)  +  schema42.patch

    venv/Scripts/python.exe -I review-15d-m2/native-c30/sandbox.py build EMPTY_DIR
    venv/Scripts/python.exe -I review-15d-m2/native-c30/sandbox.py check SANDBOX_DIR

Ported from ``review-15d-m2/native-c29/sandbox.py`` with only the pins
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
#: The C29 check-in: recorded and selected C29 under schema 41, with the M2
#: adapter certified against it (``CERTIFIED_RELEASE`` = C29's projection).
REV = "85a4f2f646bc1234a9e1d999aa4bfead6411555d"
PATCH = HERE / "schema42.patch"
PATCH_SHA = "14020c5eb037d8d4b1463242b819ab05b93bf29cf79afd7afb2f985fd03991b7"  # noqa: E501  # pragma: allowlist secret
#: The files the patch changes, at their schema-42 digests.
FILES = {
    "afterworlds/ingestion/mechanical/projection.py": "1083c1ca266b4999aa4c26295dc406afec1ad39c23b3f8204c9037b35290206f",  # noqa: E501  # pragma: allowlist secret
    "afterworlds/ingestion/mechanical/representation.py": "f10e6f6f13f5dec4c03479a124ff0fde1f314a05048dd9b33274c235dc1926c6",  # noqa: E501  # pragma: allowlist secret
    "afterworlds/ingestion/mechanical/schema_lift.py": "6fb88c82939e99b5312bfb2023237891b6ab7b8add314d442a8184b54d25e4d2",  # noqa: E501  # pragma: allowlist secret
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
    assert sha(patch) == PATCH_SHA, "schema42.patch moved"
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
