"""Recertification for #231 M1 creature reactions, still on the recorded,
selected C26: the C26 check (``../m1-c26-cert/recert/governing_components.py``,
loaded by path, unchanged) against ``BASE`` = ``51525934`` (#260, on
``main``), with this batch's rule. It passes only if ``CERTIFIED_RELEASE`` is
recorded C26 at head and at ``BASE``; the only governing change is
:data:`EXPECTED` (Burst of Ingenuity's Reaction read: ``glossary.reaction``
added to the nine operations whose check or save rollers it reads, nothing
removed); no fall or award pin moved; every pin equals its recomputed
fingerprint; ``EXCLUSIONS`` unchanged; both versions moved past ``BASE``'s
``-19``/``-27``. Writes ``governing-components.json`` here first.

    venv/Scripts/python.exe review-15d-m1/m1-reactcert/recert.py
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
SCRIPT = HERE.parents[0] / "m1-c26-cert" / "recert" / "governing_components.py"

spec = importlib.util.spec_from_file_location("c26_recert", SCRIPT)
assert spec and spec.loader  # noqa: S101 - a fixed, committed path
c26 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c26)
c26.BASE = "51525934"
c26.OUT = HERE / "governing-components.json"

REACTION = [["glossary.reaction", "reaction"]]
EXPECTED = {
    op: REACTION
    for op in (
        "begin_turn",
        "contest",
        "difficulty_check",
        "fixed_dc_check",
        "initiative",
        "join_encounter",
        "stabilize",
        "start_encounter",
        "tool_check",
    )
}


def problems(evidence: dict[str, Any], head: Any, base: Any) -> list[str]:
    out = []
    b = evidence["binding"]
    selected = (b["package_uuid"], b["release_version"], b["projection_uuid"])
    for name, module in (("head", head), ("base", base)):
        if tuple(map(str, module.CERTIFIED_RELEASE)) != selected:
            out.append(f"{name} CERTIFIED_RELEASE is not the selected {selected}")
    if b["projection_uuid"] != c26.C26_PROJECTION:
        out.append(f"the selected binding is not recorded C26: {selected}")
    got = {
        op: {"added": v["added"], "removed": v["removed"]}
        for op, v in evidence["operations"].items()
        if v["added"] or v["removed"]
    }
    want = {op: {"added": rows, "removed": []} for op, rows in EXPECTED.items()}
    if got != want:
        out.append(f"governing sets moved other than expected: {got}")
    if evidence["fingerprints_moved_from_base"] != sorted(EXPECTED):
        out.append(f"fingerprints moved: {evidence['fingerprints_moved_from_base']}")
    if evidence["pins_differing_from_evidence"]:
        out.append(f"re-pin {evidence['pins_differing_from_evidence']}")
    if head.EXCLUSIONS != base.EXCLUSIONS:
        out.append("EXCLUSIONS moved")
    for name in ("MANIFEST_VERSION", "ADAPTER_VERSION"):
        if getattr(head, name) == getattr(base, name):
            out.append(f"{name} is still {getattr(base, name)} (on main)")
    return out


c26.problems = problems

if __name__ == "__main__":
    c26.main()
