"""Recertification for #231 M1 integrated play, still on the recorded C25:
the C25 check (``../m1-c25-cert/recert/governing_components.py``, loaded by
path, unchanged) run against ``BASE`` = ``0f8a5830`` (#255), with this
batch's acceptance rule instead of the C24-to-C25 step's:

* ``CERTIFIED_RELEASE`` is the selected binding, recorded C25, at head and
  at ``BASE``;
* no operation's governing set or fingerprint moved, no fall or award pin
  moved, and every pin equals its recomputed fingerprint;
* ``ADAPTER_VERSION`` moved past ``BASE``'s (``-22``, on ``main``: runtime
  behaviour changed) and ``MANIFEST_VERSION`` did not (nothing it pins moved).

Writes ``governing-components.json`` here first, then refuses or passes.

    venv/Scripts/python.exe review-15d-m1/m1-integrated-inventory/recert.py
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
SCRIPT = HERE.parents[0] / "m1-c25-cert" / "recert" / "governing_components.py"

spec = importlib.util.spec_from_file_location("c25_recert", SCRIPT)
assert spec and spec.loader  # noqa: S101 - a fixed, committed path
c25 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c25)
c25.BASE = "0f8a5830"
c25.OUT = HERE / "governing-components.json"


def problems(evidence: dict[str, Any], head: Any, base: Any) -> list[str]:
    out = []
    b = evidence["binding"]
    selected = (b["package_uuid"], b["release_version"], b["projection_uuid"])
    for name, module in (("head", head), ("base", base)):
        if tuple(map(str, module.CERTIFIED_RELEASE)) != selected:
            out.append(f"{name} CERTIFIED_RELEASE is not the selected {selected}")
    if b["projection_uuid"] != c25.C25_PROJECTION:
        out.append(f"the selected binding is not recorded C25: {selected}")
    if moved := [
        op for op, v in evidence["operations"].items() if v["added"] or v["removed"]
    ]:
        out.append(f"governing sets moved: {sorted(moved)}")
    if evidence["fingerprints_moved_from_base"]:
        out.append(f"fingerprints moved: {evidence['fingerprints_moved_from_base']}")
    if head.AWARD_FINGERPRINT != base.AWARD_FINGERPRINT:
        out.append("the award pin moved")
    if evidence["pins_differing_from_evidence"]:
        out.append(f"re-pin {evidence['pins_differing_from_evidence']}")
    if head.ADAPTER_VERSION == base.ADAPTER_VERSION:
        out.append(f"ADAPTER_VERSION is still {base.ADAPTER_VERSION} (on main)")
    if head.MANIFEST_VERSION != base.MANIFEST_VERSION:
        out.append("MANIFEST_VERSION moved, but nothing it pins moved")
    return out


c25.problems = problems

if __name__ == "__main__":
    c25.main()
