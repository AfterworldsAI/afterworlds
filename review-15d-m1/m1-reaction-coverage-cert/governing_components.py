"""Code-side recertification for #231 M1 Reaction coverage, still on C27.

Reuses ``m1-reaction-resolution-cert/governing_components.py`` (itself the
C26 head-vs-``BASE`` recompute of every pin) with this batch's base,
expectations and one extra check:

* ``BASE`` = ``fa3aab04`` (#263's merge: ``15b-manifest-22``/``15b-d20-30``);
* the only governing changes are ``expected-governing.json``'s;
* every certificate ``service._ANSWERABLE_ONCE_CERTIFIED`` rests on is in
  ``_ANSWERING_OPERATIONS`` (else the runtime keeps those holds).

Run from the repository root (optional argument: the directory for the full
per-operation dump, default the system temp directory):

    venv/Scripts/python.exe -I \
        review-15d-m1/m1-reaction-coverage-cert/governing_components.py [DIR]
"""

from __future__ import annotations

import importlib.util
import json
import sys
import tempfile
from pathlib import Path
from typing import Any

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
_spec = importlib.util.spec_from_file_location(
    "c27_resolution",
    REPO / "review-15d-m1/m1-reaction-resolution-cert/governing_components.py",
)
assert _spec and _spec.loader  # noqa: S101 - a fixed, committed path
prior = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(prior)

prior.c26.BASE = "fa3aab04"
# The full per-operation dump stays out of the evidence (the delta is
# ``expected-governing.json``); pass a path to keep it elsewhere.
prior.c26.OUT = (
    Path(sys.argv[1] if len(sys.argv) > 1 else tempfile.gettempdir())
    / "m1-reaction-coverage-governing.json"
)
_EXPECT = json.loads((HERE / "expected-governing.json").read_text("utf-8"))
prior.EXPECTED = _EXPECT["governing"]
prior.EXCLUSIONS_MOVE = _EXPECT["exclusions_move"]
_inherited = prior.problems


def problems(evidence: dict[str, Any], head: Any, base: Any) -> list[str]:
    from afterworlds.pipeline.rpg import service

    out: list[str] = _inherited(evidence, head, base)
    needs = set().union(*service._ANSWERABLE_ONCE_CERTIFIED.values())
    if not needs <= head._ANSWERING_OPERATIONS:
        out.append(f"still held by certification: {needs - head._ANSWERING_OPERATIONS}")
    print("service._ANSWERABLE_ONCE_CERTIFIED needs:", sorted(o.value for o in needs))
    return out


prior.c26.problems = problems

if __name__ == "__main__":
    prior.c26.main()
