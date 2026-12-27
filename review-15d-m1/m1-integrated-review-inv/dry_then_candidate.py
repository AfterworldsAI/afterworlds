"""``refresh.py --dry`` then, only if it passes, ``--candidate``, in one
process so the chain's memoised collection is reused (not run twice).

    venv/Scripts/python.exe review-15d-m1/m1-integrated-review-inv/dry_then_candidate.py

Any refusal in ``--dry`` is a SystemExit, so ``--candidate`` never runs."""

from __future__ import annotations

import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "m1_integrated_review_inv_refresh", Path(__file__).resolve().parent / "refresh.py"
)
assert _spec and _spec.loader  # noqa: S101 - a fixed path
rf = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rf)

rf.rc.pins(rf.rc.reviewed_at(), sorted({*rf.d.REVIEWED_FILES, rf.m.AC1_JSON}))
print("=== --dry")
rf.ci.main("--dry")
print("=== --candidate (collection reused:", len(rf._collected), "set)")
rf.ci.main("--candidate")
