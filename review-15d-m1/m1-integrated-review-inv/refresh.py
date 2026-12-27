"""M1 integrated-review refresh of the inventory (CRD Issue 15d, #231), in
memory, from ``BASE`` (``cb0f884b``, the #264 merge, which holds the
m1-reaction-coverage-inv batch). Nothing closes and no disposition moves.

    venv/Scripts/python.exe review-15d-m1/m1-integrated-review-inv/refresh.py \
        [--dry | --collect | --candidate]

m1-reaction-coverage-inv's tool (``../m1-reaction-coverage-inv/refresh.py``)
is loaded and run with this batch's data (``intinv.py``), unchanged: the
version move ``record`` (adapter ``-31 -> -32``, manifest ``-23 -> -24``,
one exclusion line, no digest), AC1, ``RETIRED``, ``RESTATE``/``APPENDS``/
``ADDED``/``LINK``, the commit-pinned detection (README.md's one
``**Reviewed commit:**`` permalink), every linked ID collecting, the stale
control and the modes.

One step is added after the chain's (``build``): m1-profiles' own ``plan``
and ``apply`` (``ev.pr``, the integration-owned profile tool) rewrite the 336
profile rows from the chain's collection, which is then reused, not run
twice. ``apply`` refuses any change outside those rows.
"""

from __future__ import annotations

import hashlib
import importlib.util
import re
import sys
from collections.abc import Iterable, Mapping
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


rc = _load(
    "m1_reaction_coverage_inv_tool",
    HERE.parent / "m1-reaction-coverage-inv" / "refresh.py",
)
d = _load("m1_integrated_review_inv_data", HERE / "intinv.py")
rr, ci, ri, ev, inv, m, REPO = rc.rr, rc.ci, rc.ri, rc.ev, rc.inv, rc.m, rc.REPO

# Every step reads this batch's data, and the pins this folder's README. The
# AC1 keys linked at BASE are the whole chain's (covinv linked none).
rc.d = rr.d = ci.d = ri.d = ev.d = d
rc.README = HERE / "README.md"
ri.prev = SimpleNamespace(AC1_LINK={**rc.ri.prev.AC1_LINK, **d.cv.AC1_LINK})

_collect = ev.collect
_collected: dict[frozenset[str], set[str]] = {}


def collect(files: Iterable[str]) -> set[str]:
    """The chain's collection, run once per file set (``build`` and
    ``main`` both ask for the same set)."""
    key = frozenset(files)
    if key not in _collected:
        _collected[key] = _collect(key)
    return _collected[key]


ev.collect = collect
_build = ci.build


def build(
    base: Mapping[str, Any],
    membership: Any,
    old: Mapping[str, Any],
    cat: Mapping[str, Any],
) -> tuple[dict[str, Any], set[str], list[str]]:
    """The chain's build, then m1-profiles' plan on its result."""
    result, touched, pending = _build(base, membership, old, cat)
    ev.pr.require_bound(result["header"])
    collected = collect(ev._wanted_files(base))  # noqa: SLF001
    planned = ev.pr.plan(result, collected)
    kept(base, planned, collected)
    return ev.pr.apply(result, planned), touched | planned.keys(), pending


def kept(
    base: Mapping[str, Any], planned: Mapping[str, Any], collected: set[str]
) -> None:
    """The profile plan replaces each row's proof and note wholesale: refuse
    if it would drop a BASE witness that still collects (``RETIRED`` aside)
    or a later batch's ``Since the …:`` clause its note does not carry."""
    rows = {r["id"]: r for r in base["rows"]}
    lost = []
    for ident, new in planned.items():
        old = rows[ident]
        tests = set((old.get("proof") or {}).get("tests", ()))
        gone = (tests & collected) - set(new["proof"]["tests"]) - d.RETIRED.keys()
        heads = re.findall(r"Since the [^:]+:", old.get("note", ""))
        missing = [h for h in heads if h not in new["note"]]
        if gone or missing:
            lost.append(f"{ident}: tests {sorted(gone)[:3]}, clauses {missing}")
    if lost:
        rr.refuse(f"the profile plan would drop BASE evidence: {lost}")


ci.build = build

CANDIDATE = HERE / "CANDIDATE-UNVERIFIED.txt"


def _stamp(text: str) -> str:
    sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return (
        "UNVERIFIED CANDIDATE - LOCAL, pending the full CI linked-proof and "
        "accepted-base check on the same head.\n"
        f"inventory sha256 {sha} (from {d.BASE}, "
        "review-15d-m1/m1-integrated-review-inv)\n"
        "No linked test was run or assumed passed to make it; it carries no "
        "evidence, credits no test and is no gate. Delete it only after that "
        "CI run, or a no-flag refresh.py run, passes.\n"
    )


ci.CANDIDATE, ci._stamp = CANDIDATE, _stamp  # noqa: SLF001

if __name__ == "__main__":
    args = sys.argv[1:]
    if args not in ([], ["--dry"], ["--collect"], ["--candidate"]):
        raise SystemExit("usage: refresh.py [--dry | --collect | --candidate]")
    # Before minutes of collection: a placeholder or a pin the commit lacks.
    rc.pins(rc.reviewed_at(), sorted({*d.REVIEWED_FILES, m.AC1_JSON}))
    ci.main(args[0] if args else None)
