"""C27 Reaction-resolution refresh of the inventory (CRD Issue 15d, #231), in
memory, from ``BASE`` (``87864fde``, the #262 merge, which holds the
m1-choice-inv batch). Nothing closes and no disposition moves.

    venv/Scripts/python.exe review-15d-m1/m1-reaction-resolution-inv/refresh.py \
        [--dry | --collect | --candidate]

m1-choice-inv's tool (``../m1-choice-inv/refresh.py``) is loaded and run with
this batch's data (``resinv.py``); only its step 1 is replaced. The release
stays C27, so this is a version move, not a recording (``record``): the
regenerated header differs from ``BASE``'s in ``HEADER_CHANGE`` exactly (the
adapter and manifest), the exclusions by ``EXCLUSION_CHANGE`` exactly, the
release label not at all; no digest moves; generated fields move only on
``INPUTS_GAINED`` rows, by those certificate labels. Every proof is rebound
to the header and must already pin its row's digest.

The rest is m1-choice-inv's, unchanged: AC1 (m1-reactinv's ``ac1``, BASE's
controls being m1-choice-inv's), ``RETIRED``, ``RESTATE``/``APPENDS``/
``ADDED``/``LINK``, detection (a changed linked file not ``REVIEWED`` at its
content, an AC1 catalogue other than ``AC1_CATALOGUE_SHA``, an unexplained
collected node, staged-new files included), every linked ID collecting, the
stale control (``BASE``'s proofs fail on the new membership) and the modes:
no flag runs every linked ID; ``--dry`` assumes them passed and writes
nothing; ``--collect`` stops after detection; ``--candidate`` writes an
UNVERIFIED candidate and ``CANDIDATE-UNVERIFIED.txt`` beside this file,
crediting no pass. Every ``DRAFTS`` entry is pending: each mode but
``--dry`` and ``--collect`` refuses while one stands.
"""

from __future__ import annotations

import copy
import hashlib
import importlib.util
import sys
from collections.abc import Mapping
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


ci = _load("m1_choice_inv_tool", HERE.parent / "m1-choice-inv" / "refresh.py")
d = _load("m1_reaction_resolution_inv_data", HERE / "resinv.py")
ri, ev, inv, m, refuse = ci.ri, ci.ev, ci.inv, ci.m, ci.refuse

# Every step reads this batch's data. The AC1 keys linked at BASE are
# m1-evidence's and m1-reactinv's (m1-choice-inv linked none).
ci.d = ri.d = ev.d = d
ri.prev = SimpleNamespace(
    AC1_LINK={**d.rd.prev.AC1_LINK, **d.rd.AC1_LINK, **d.cd.AC1_LINK}
)


def _ids(cat: Mapping[str, Any], key: str, *, new: bool) -> set[str]:
    """A key's AC1 IDs; BASE's controls are m1-choice-inv's."""
    ids = set(ci.sr.ac1_ids(cat, key))
    if not cat[key].get("cases"):  # no probe, so no outcome node
        ids.discard(f"{ri.A1}test_the_code_matches_the_reviewed_outcome[{key}]")
    controls = d.AC1_CONTROLS if new else d.cd.AC1_CONTROLS
    return ids | {ri.A1 + t for t, keys in controls.items() if key in keys}


ri._ids = _ids  # noqa: SLF001


def record(base: Mapping[str, Any], membership: Any) -> tuple[dict[str, Any], set[str]]:
    """Step 1 on a copy of *base*: the version move. Returns it and no moved
    proved rows (no digest moves)."""
    gen = membership.header
    was, now = d.EXCLUSION_CHANGE
    want = [now if x == was else x for x in base["header"]["exclusions"]]
    if base["header"]["exclusions"].count(was) != 1 or gen["exclusions"] != want:
        refuse("the exclusions moved other than EXCLUSION_CHANGE")
    moved_header = {
        k: (base["header"].get(k), v)
        for k, v in gen.items()
        if base["header"].get(k) != v and k != "exclusions"
    }
    if moved_header != d.HEADER_CHANGE:
        refuse(f"the header moved {moved_header}, expected {d.HEADER_CHANGE}")
    result = copy.deepcopy(dict(base))
    header = result["header"] = {**gen, "retired": base["header"]["retired"]}
    if m.release_label(base["header"]) != m.release_label(header):
        refuse("the release label moved: this is a recording, not a version move")
    rows = {row["id"]: row for row in result["rows"]}
    if rows.keys() != membership.rows.keys():
        refuse("the generated identities differ from BASE's")
    gained = set()
    for ident, g in membership.rows.items():
        fields = sorted(k for k, v in g.items() if rows[ident].get(k) != v)
        if not fields:
            continue
        labels = d.INPUTS_GAINED.get(ident)
        old = rows[ident].get("certificate_inputs", [])
        if (
            labels is None
            or fields != ["certificate_inputs"]
            or g["certificate_inputs"] != sorted({*old, *labels})
        ):
            refuse(f"{ident}: generated fields {fields} moved unpinned; review them")
        if rows[ident].get("proof"):
            refuse(f"{ident}: INPUTS_GAINED names a proved row")
        rows[ident].update(g)
        gained.add(ident)
    if stale := sorted(d.INPUTS_GAINED.keys() - gained):
        refuse(f"INPUTS_GAINED rows whose inputs did not move: {stale}")
    for ident, row in rows.items():
        if proof := row.get("proof"):
            if proof.get("digest") != row["digest"]:
                refuse(f"{ident}: its proof is bound to another digest")
            for k in inv._PROOF_BINDING:  # noqa: SLF001
                if k in moved_header:
                    proof[k] = header[k]
                elif proof.get(k) != header[k]:
                    refuse(f"{ident}: proof {k} is not the header's")
    return result, set()


_detect = ri.detect


def detect(linked: set[str], collected: set[str]) -> list[str]:
    """m1-choice-inv's detection, plus every unsettled ``DRAFTS`` entry."""
    return _detect(linked, collected) + [f"draft: {x}" for x in d.DRAFTS]


CANDIDATE = HERE / "CANDIDATE-UNVERIFIED.txt"


def _stamp(text: str) -> str:
    sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return (
        "UNVERIFIED CANDIDATE - LOCAL, pending the full CI linked-proof and "
        "accepted-base check on the same head.\n"
        f"inventory sha256 {sha} (from {d.BASE}, "
        "review-15d-m1/m1-reaction-resolution-inv)\n"
        "No linked test was run or assumed passed to make it; it carries no "
        "evidence, credits no test and is no gate. Delete it only after that "
        "CI run, or a no-flag refresh.py run, passes.\n"
    )


ci.record, ri.detect = record, detect
ci.moved_unrebound = lambda base, result: []  # no digest moves (record checks)
ci.CANDIDATE, ci._stamp = CANDIDATE, _stamp  # noqa: SLF001

if __name__ == "__main__":
    args = sys.argv[1:]
    if args not in ([], ["--dry"], ["--collect"], ["--candidate"]):
        raise SystemExit("usage: refresh.py [--dry | --collect | --candidate]")
    ci.main(args[0] if args else None)
