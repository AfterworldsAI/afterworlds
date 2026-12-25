"""Code-side recertification for #231 M1 Reaction choices (Parry x7, Burst of
Ingenuity, Marilith Reactive) on C27.

Reuses ``m1-c26-cert/recert/governing_components.py`` (head vs ``BASE``'s
``capability.py`` from ``git show``, both read on the selected index; every
pin recomputed) with this batch's base and checks:

* ``BASE`` = ``08ffd5e7`` (#261's merge: ``15b-manifest-20``/``15b-d20-28``,
  certified on recorded C26);
* the only governing changes are those in ``expected-governing.json``
  (operation -> added ``[record, component]`` rows; nothing removed). It is
  ``{}`` until the seam owner decides which shared rules an executed Reaction
  newly rests on (``cert27.md`` "Open choices"); the run prints what moved;
* every manifest, fall and award pin equals its recomputed fingerprint, and
  ``EXCLUSIONS`` is unchanged;
* ``ADAPTER_VERSION`` moved (Parry, Burst and Reactive now execute: runtime
  behaviour changes); ``MANIFEST_VERSION`` moved if and only if a governing
  set, fall or award pin moved;
* ``CERTIFIED_RELEASE`` is the selected binding and is ``--release``'s:
  ``c26`` (before the selection; schema 38 in ``src``) or ``c27`` (after it;
  the projection the native preview derived, which the recording must equal).

Writes ``governing-components-<release>.json`` first. Run from the root:

    venv/Scripts/python.exe -I \
        review-15d-m1/m1-c27-cert/recert/governing_components.py --release c26
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
_spec = importlib.util.spec_from_file_location(
    "c26_governing", REPO / "review-15d-m1/m1-c26-cert/recert/governing_components.py"
)
assert _spec and _spec.loader  # noqa: S101 - a fixed, committed path
c26 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(c26)

RELEASE = sys.argv[sys.argv.index("--release") + 1] if "--release" in sys.argv else ""
PROJECTIONS = {
    "c26": "e2a302e9-ace9-542f-93cb-ba29ed6a16ca",
    #: ``c27-preview-delta.json`` ``c27_projection``.
    "c27": "25e1654b-2db5-5d8a-b340-f0a060407f29",
}
if RELEASE not in PROJECTIONS:
    raise SystemExit("--release c26|c27")
c26.BASE = "08ffd5e7"
c26.OUT = HERE / f"governing-components-{RELEASE}.json"
_EXPECT = json.loads((HERE / "expected-governing.json").read_text("utf-8"))
EXPECTED: dict[str, list[list[str]]] = _EXPECT["governing"]
#: Whether the seam owner rewrites ``EXCLUSIONS`` (its "feature Reactions"
#: line no longer holds once Parry and Burst execute; ``cert27.md``).
EXCLUSIONS_MOVE: bool = _EXPECT["exclusions_move"]


def problems(evidence: dict[str, Any], head: Any, base: Any) -> list[str]:
    out = []
    b = evidence["binding"]
    selected = (b["package_uuid"], b["release_version"], b["projection_uuid"])
    if tuple(map(str, head.CERTIFIED_RELEASE)) != selected:
        out.append(f"CERTIFIED_RELEASE is not the selected binding {selected}")
    if b["projection_uuid"] != PROJECTIONS[RELEASE]:
        out.append(f"the selected binding is not {RELEASE}: {selected}")
    if str(base.CERTIFIED_RELEASE[2]) != PROJECTIONS["c26"]:
        out.append("BASE did not certify C26")
    got = {
        op: {"added": v["added"], "removed": v["removed"]}
        for op, v in evidence["operations"].items()
        if v["added"] or v["removed"]
    }
    want = {op: {"added": sorted(rows), "removed": []} for op, rows in EXPECTED.items()}
    if got != want:
        out.append(f"governing sets moved other than expected: {got}")
    if evidence["fingerprints_moved_from_base"] != sorted(EXPECTED):
        out.append(f"fingerprints moved: {evidence['fingerprints_moved_from_base']}")
    if evidence["pins_differing_from_evidence"]:
        out.append(f"re-pin {evidence['pins_differing_from_evidence']}")
    exclusions_moved = head.EXCLUSIONS != base.EXCLUSIONS
    if exclusions_moved != EXCLUSIONS_MOVE:
        out.append(f"EXCLUSIONS moved={exclusions_moved}, expected {EXCLUSIONS_MOVE}")
    described = sorted(
        op.value
        for op, c in head.MANIFEST.items()
        if op in base.MANIFEST
        and (c.inputs, c.effects, c.held_by)
        != (
            base.MANIFEST[op].inputs,
            base.MANIFEST[op].effects,
            base.MANIFEST[op].held_by,
        )
    )
    print("capability descriptions changed (reported, not required):", described)
    if head.ADAPTER_VERSION == base.ADAPTER_VERSION:
        out.append(f"ADAPTER_VERSION is still {base.ADAPTER_VERSION} (on main)")
    manifest_moved = head.MANIFEST_VERSION != base.MANIFEST_VERSION
    needs = bool(evidence["fingerprints_moved_from_base"]) or exclusions_moved
    if manifest_moved != needs:
        out.append(
            f"MANIFEST_VERSION {head.MANIFEST_VERSION} moved={manifest_moved}; "
            f"pins moved {evidence['fingerprints_moved_from_base']}, "
            f"EXCLUSIONS moved {exclusions_moved}"
        )
    return out


c26.problems = problems

if __name__ == "__main__":
    c26.main()
