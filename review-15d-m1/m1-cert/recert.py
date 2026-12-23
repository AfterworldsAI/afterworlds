"""Recertification for #231 M1 playability evidence, still on the recorded,
selected C26: the C26 check (``../m1-c26-cert/recert/governing_components.py``,
loaded by path, unchanged) against ``BASE`` = ``4625fc4f`` (#259, on
``main``), with this batch's rule instead of the C25-to-C26 step's. It passes
only if ``CERTIFIED_RELEASE`` is recorded C26 at head and at ``BASE``; no
operation's governing set or fingerprint and no fall or award pin moved;
every pin equals its recomputed fingerprint; ``ADAPTER_VERSION`` moved past
``BASE``'s ``-26`` and ``MANIFEST_VERSION`` did not. Writes
``governing-components.json`` here first.

    venv/Scripts/python.exe review-15d-m1/m1-cert/recert.py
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
c26.BASE = "4625fc4f"
c26.OUT = HERE / "governing-components.json"


def problems(evidence: dict[str, Any], head: Any, base: Any) -> list[str]:
    out = []
    b = evidence["binding"]
    selected = (b["package_uuid"], b["release_version"], b["projection_uuid"])
    for name, module in (("head", head), ("base", base)):
        if tuple(map(str, module.CERTIFIED_RELEASE)) != selected:
            out.append(f"{name} CERTIFIED_RELEASE is not the selected {selected}")
    if b["projection_uuid"] != c26.C26_PROJECTION:
        out.append(f"the selected binding is not recorded C26: {selected}")
    if moved := [
        op for op, v in evidence["operations"].items() if v["added"] or v["removed"]
    ]:
        out.append(f"governing sets moved: {sorted(moved)}")
    if evidence["fingerprints_moved_from_base"]:
        out.append(f"fingerprints moved: {evidence['fingerprints_moved_from_base']}")
    if evidence["pins_differing_from_evidence"]:
        out.append(f"re-pin {evidence['pins_differing_from_evidence']}")
    if head.EXCLUSIONS != base.EXCLUSIONS:
        out.append("EXCLUSIONS moved")
    if head.ADAPTER_VERSION == base.ADAPTER_VERSION:
        out.append(f"ADAPTER_VERSION is still {base.ADAPTER_VERSION} (on main)")
    if head.MANIFEST_VERSION != base.MANIFEST_VERSION:
        out.append("MANIFEST_VERSION moved, but nothing it pins moved")
    return out


c26.problems = problems

if __name__ == "__main__":
    c26.main()
