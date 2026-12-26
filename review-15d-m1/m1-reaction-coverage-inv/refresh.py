"""C27 Reaction-coverage refresh of the inventory (CRD Issue 15d, #231), in
memory, from ``BASE`` (``fa3aab04``, the #263 merge, which holds the
m1-reaction-resolution-inv batch). Nothing closes and no disposition moves.

    venv/Scripts/python.exe review-15d-m1/m1-reaction-coverage-inv/refresh.py \
        [--dry | --collect | --candidate]

m1-reaction-resolution-inv's tool (``../m1-reaction-resolution-inv/
refresh.py``) is loaded and run with this batch's data (``covinv.py``). Its
step 1, the version move ``record``, is reused as is: the release stays C27,
the header moves by ``HEADER_CHANGE`` exactly (adapter ``-30 -> -31``,
manifest ``-22 -> -23``), the exclusions by ``EXCLUSION_CHANGE``, no digest
moves, generated fields move only on ``INPUTS_GAINED`` rows by those labels,
and every proof is rebound to the header. Every ``DRAFTS`` entry is pending.

Only detection's pins change form. Every reviewed test file, and the AC1
catalogue, is pinned by one immutable commit, named only by the canonical
GitHub permalink on README.md's ``**Reviewed commit:**`` line
(:func:`reviewed_commit`); the exact full id is read from that link locally
(:func:`reviewed_at`, no network). Each pin is that path's
blob in the commit (``git ls-tree``), never the working
tree's or HEAD's, and no hash is copied into the data. A file whose working
blob (``git hash-object``, no object written) is its pin is handed to the
chain's detection as reviewed at its current bytes; any other is handed on
as unreviewed, so every gate (a changed linked file not reviewed at its
content, an unsettled or other catalogue) still blocks the write. A short
or unknown commit, or a reviewed path the commit lacks, is refused.
"""

from __future__ import annotations

import hashlib
import importlib.util
import re
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

HERE = Path(__file__).resolve().parent


def _load(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader  # noqa: S101 - a fixed, committed path
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rr = _load(
    "m1_reaction_resolution_inv_tool",
    HERE.parent / "m1-reaction-resolution-inv" / "refresh.py",
)
d = _load("m1_reaction_coverage_inv_data", HERE / "covinv.py")
ci, ri, ev, inv, m, REPO = rr.ci, rr.ri, rr.ev, rr.inv, rr.m, rr.ev.REPO

# Every step reads this batch's data (rr.record, rr._ids and rr.detect read
# rr.d). The AC1 keys linked at BASE are the whole chain's.
rr.d = ci.d = ri.d = ev.d = d
ri.prev = SimpleNamespace(
    AC1_LINK={
        **d.rv.rd.prev.AC1_LINK,
        **d.rv.rd.AC1_LINK,
        **d.rv.cd.AC1_LINK,
        **d.rv.AC1_LINK,
    }
)

SAID = "linked file changed, not reviewed at this content: "
_UNREVIEWED = "unreviewed"  # never a sha256, so the chain reports the file


def blobs(paths: list[str]) -> dict[str, str]:
    """Each file's git blob id as it would be committed (writes nothing)."""
    if not paths:
        return {}
    out = ev._git("hash-object", "--", *paths).split()  # noqa: SLF001
    if len(out) != len(paths):
        rr.refuse(f"git hash-object gave {len(out)} ids for {len(paths)} files")
    return dict(zip(paths, out, strict=True))


PERMALINK = "https://github.com/AfterworldsAI/afterworlds/commit/"
README = HERE / "README.md"
MARKER = "**Reviewed commit:**"


def reviewed_commit(text: str | None = None) -> str:
    """The one reviewed-commit link in README.md (or *text*): exactly one
    ``**Reviewed commit:** <link>`` line, and exactly one commit link in the
    whole file. Missing, duplicated or malformed fails closed."""
    text = README.read_text(encoding="utf-8") if text is None else text
    marked = [line for line in text.splitlines() if MARKER in line]
    links = re.findall(re.escape(PERMALINK) + r"[^\s>)\]`]+", text)
    if len(marked) != 1 or len(links) != 1:
        rr.refuse(
            f"README.md needs exactly one {MARKER} line and one commit link; "
            f"found {len(marked)} and {len(links)}"
        )
    found = re.fullmatch(re.escape(MARKER) + r" <(\S+)>", marked[0].strip())
    if found is None or found.group(1) != links[0]:
        rr.refuse(f"README.md's {MARKER} line is not '{MARKER} <link>'")
    return str(links[0])


def reviewed_at(reference: str | None = None) -> str:
    """The commit id in *reference* (default :func:`reviewed_commit`), which
    must be the canonical permalink; :func:`pins` then checks it is exact,
    full and a commit here. Nothing is fetched."""
    reference = reviewed_commit() if reference is None else reference
    if not reference.startswith(PERMALINK):
        rr.refuse(f"REVIEWED_COMMIT is not a {PERMALINK}<id> link: {reference!r}")
    return reference.removeprefix(PERMALINK)


def pins(revision: str, paths: list[str]) -> dict[str, str]:
    """Each path's blob id in *revision*, an exact full commit id. A short,
    unknown or non-commit id, or a path the commit lacks, is refused."""
    if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", revision):
        rr.refuse(f"REVIEWED_COMMIT's id is not a full commit id: {revision!r}")
    try:
        found = ev._git(
            "rev-parse", "--verify", f"{revision}^{{commit}}"
        )  # noqa: SLF001
    except subprocess.CalledProcessError:
        rr.refuse(f"REVIEWED_COMMIT's id {revision} is not a commit in this repository")
    if found.strip() != revision:
        rr.refuse(f"REVIEWED_COMMIT's id {revision} resolves to {found.strip()}")
    listed = ev._git("ls-tree", "-z", revision, "--", *paths)  # noqa: SLF001
    tree = {}
    for entry in filter(None, listed.split("\0")):
        meta, path = entry.split("\t", 1)
        kind, blob = meta.split()[1:]
        if kind == "blob":
            tree[path] = blob
    missing = sorted(set(paths) - tree.keys())
    if missing:
        rr.refuse(f"reviewed files absent from {revision}: {missing}")
    return {p: tree[p] for p in paths}


def _sha(path: str) -> str:
    return hashlib.sha256((REPO / path).read_bytes()).hexdigest()


def translate() -> dict[str, str]:
    """Sets the chain's sha256 pins from the blobs at ``REVIEWED_COMMIT``: a
    file is reviewed only where its working-tree blob is that commit's.
    Returns every working-tree blob."""
    paths = sorted({*d.REVIEWED_FILES, m.AC1_JSON})
    pinned = pins(reviewed_at(), paths)
    now = blobs([p for p in paths if (REPO / p).exists()])
    d.REVIEWED = {
        p: (_sha(p) if now.get(p) == pinned[p] else _UNREVIEWED, how)
        for p, how in d.REVIEWED_FILES.items()
    }
    d.AC1_CATALOGUE_SHA = (
        None
        if d.AC1_CATALOGUE_REVIEWED is None
        else _sha(m.AC1_JSON) if now.get(m.AC1_JSON) == pinned[m.AC1_JSON] else ""
    )
    return now


def detect(linked: set[str], collected: set[str]) -> list[str]:
    """The chain's detection on blob pins, each message naming the blob."""
    now = translate()
    pending = rr.detect(linked, collected)
    said = {
        p: p.removeprefix(SAID).split(" (now ")[0]
        for p in pending
        if p.startswith(SAID)
    }
    now |= blobs(sorted(set(said.values()) - now.keys()))
    catalogue = (
        "unsettled"
        if d.AC1_CATALOGUE_REVIEWED is None
        else f"not the one reviewed at {reviewed_commit()}"
    )
    out = []
    for p in pending:
        if p in said:
            p = f"{SAID}{said[p]} (now blob {now[said[p]]})"
        elif p.startswith("the AC1 catalogue"):
            p = f"the AC1 catalogue is {catalogue} (now blob {now[m.AC1_JSON]})"
        out.append(p)
    return out


CANDIDATE = HERE / "CANDIDATE-UNVERIFIED.txt"


def _stamp(text: str) -> str:
    sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return (
        "UNVERIFIED CANDIDATE - LOCAL, pending the full CI linked-proof and "
        "accepted-base check on the same head.\n"
        f"inventory sha256 {sha} (from {d.BASE}, "
        "review-15d-m1/m1-reaction-coverage-inv)\n"
        "No linked test was run or assumed passed to make it; it carries no "
        "evidence, credits no test and is no gate. Delete it only after that "
        "CI run, or a no-flag refresh.py run, passes.\n"
    )


ri.detect = detect
ci.CANDIDATE, ci._stamp = CANDIDATE, _stamp  # noqa: SLF001

if __name__ == "__main__":
    args = sys.argv[1:]
    if args not in ([], ["--dry"], ["--collect"], ["--candidate"]):
        raise SystemExit("usage: refresh.py [--dry | --collect | --candidate]")
    ci.main(args[0] if args else None)
