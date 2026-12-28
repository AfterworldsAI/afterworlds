"""M1 owner-play-and-legality refresh of the inventory (CRD Issue 15d, #231),
in memory, from ``BASE`` (``08caa06a``, the #265 merge, which holds the
m1-integrated-review-inv batch). Nothing closes and no disposition moves.

    venv/Scripts/python.exe review-15d-m1/m1-owner-play-legality-inv/refresh.py \
        [--dry | --collect | --candidate]

m1-integrated-review-inv's tool (``../m1-integrated-review-inv/refresh.py``)
is loaded and run with this batch's data (``legalinv.py``), unchanged: its
chain (the version move ``record``, AC1, ``RETIRED``, ``RESTATE``/
``APPENDS``/``ADDED``/``LINK``, the commit-pinned detection on README.md's one
``**Reviewed commit:**`` permalink, every linked ID collecting, the stale
control, the modes) and its added m1-profiles step (``plan``/``apply`` on the
336 profile rows from the same collection, ``kept`` refusing a dropped BASE
witness or clause). This data edits no profile row.

Every ``DRAFTS`` entry is pending, so each mode but ``--dry`` and
``--collect`` refuses while one stands; the pins are checked before any
collection, so the placeholder README refuses every mode first.
"""

from __future__ import annotations

import hashlib
import importlib.util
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


ir = _load(
    "m1_integrated_review_inv_tool",
    HERE.parent / "m1-integrated-review-inv" / "refresh.py",
)
d = _load("m1_owner_play_legality_inv_data", HERE / "legalinv.py")
rc, rr, ci, ri, ev, inv, m, REPO = (
    ir.rc,
    ir.rr,
    ir.ci,
    ir.ri,
    ir.ev,
    ir.inv,
    ir.m,
    ir.REPO,
)

# Loading ``ir`` wired its own data; every step (``ir.kept`` included) now
# reads this batch's, and the pins this folder's README. The AC1 keys linked
# at BASE are the whole chain's (m1-integrated-review-inv linked none).
ir.d = rc.d = rr.d = ci.d = ri.d = ev.d = d
rc.README = HERE / "README.md"
ri.prev = SimpleNamespace(AC1_LINK={**ri.prev.AC1_LINK, **d.iv.AC1_LINK})

CANDIDATE = HERE / "CANDIDATE-UNVERIFIED.txt"


def _stamp(text: str) -> str:
    sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return (
        "UNVERIFIED CANDIDATE - LOCAL, pending the full CI linked-proof and "
        "accepted-base check on the same head.\n"
        f"inventory sha256 {sha} (from {d.BASE}, "
        "review-15d-m1/m1-owner-play-legality-inv)\n"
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
