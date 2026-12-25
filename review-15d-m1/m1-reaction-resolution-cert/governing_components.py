"""Code-side recertification for #231 M1 Reaction resolution, still on C27.

Reuses ``m1-c26-cert/recert/governing_components.py`` (head vs ``BASE``'s
``capability.py`` from ``git show``, both read on the selected index; every
pin recomputed) with this batch's base and checks:

* ``BASE`` = ``87864fde`` (#262's merge: ``15b-manifest-21``/``15b-d20-29``,
  certified on recorded C27); the head certifies the same C27;
* the only governing changes are ``expected-governing.json``'s;
* every manifest, fall and award pin equals its recomputed fingerprint;
* ``EXCLUSIONS`` moved iff ``exclusions_move``; both versions moved;
* every ``service._ANSWERABLE`` operation is in ``_ANSWERING_OPERATIONS``.

Writes ``governing-components.json`` first. Run from the repository root:

    venv/Scripts/python.exe -I \
        review-15d-m1/m1-reaction-resolution-cert/governing_components.py
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
_spec = importlib.util.spec_from_file_location(
    "c26_governing", REPO / "review-15d-m1/m1-c26-cert/recert/governing_components.py"
)
assert _spec and _spec.loader  # noqa: S101 - a fixed, committed path
c26 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(c26)

C27 = "25e1654b-2db5-5d8a-b340-f0a060407f29"
c26.BASE = "87864fde"
c26.OUT = HERE / "governing-components.json"
_EXPECT = json.loads((HERE / "expected-governing.json").read_text("utf-8"))
EXPECTED: dict[str, list[list[str]]] = _EXPECT["governing"]
EXCLUSIONS_MOVE: bool = _EXPECT["exclusions_move"]


def problems(evidence: dict[str, Any], head: Any, base: Any) -> list[str]:
    from afterworlds.pipeline.rpg import service

    out = []
    b = evidence["binding"]
    selected = (b["package_uuid"], b["release_version"], b["projection_uuid"])
    if tuple(map(str, head.CERTIFIED_RELEASE)) != selected or selected[2] != C27:
        out.append(f"CERTIFIED_RELEASE / selected binding is not C27: {selected}")
    if str(base.CERTIFIED_RELEASE[2]) != C27:
        out.append("BASE did not certify C27")
    got = {
        op: {"added": v["added"], "removed": v["removed"]}
        for op, v in evidence["operations"].items()
        if v["added"] or v["removed"]
    }
    want = {op: {"added": sorted(r), "removed": []} for op, r in EXPECTED.items()}
    if got != want:
        out.append(f"governing sets moved other than expected: {got}")
    if evidence["fingerprints_moved_from_base"] != sorted(EXPECTED):
        out.append(f"fingerprints moved: {evidence['fingerprints_moved_from_base']}")
    if evidence["pins_differing_from_evidence"]:
        out.append(f"re-pin {evidence['pins_differing_from_evidence']}")
    if (head.EXCLUSIONS != base.EXCLUSIONS) != EXCLUSIONS_MOVE:
        out.append(f"EXCLUSIONS moved != {EXCLUSIONS_MOVE}")
    for name in ("MANIFEST_VERSION", "ADAPTER_VERSION"):
        if getattr(head, name) == getattr(base, name):
            out.append(f"{name} is still {getattr(base, name)} (on main)")
    answerable = {head.Operation(op) for op in service._ANSWERABLE}
    if not answerable <= head._ANSWERING_OPERATIONS:
        out.append(f"ungoverned answerable: {answerable - head._ANSWERING_OPERATIONS}")
    print("service._ANSWERABLE:", sorted(op.value for op in answerable))
    return out


c26.problems = problems

if __name__ == "__main__":
    c26.main()
