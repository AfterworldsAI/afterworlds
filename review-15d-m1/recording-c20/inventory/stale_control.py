"""Stale-input control: the C19-bound inventory is refused against C20 (#231).

The C16 control's logic (``../../recording-c16/inventory/stale_control.py``),
with one change. C20 guards the rows in ``dispositions.NEW`` (Feral
Instinct) from ``open``. So instead of requiring equal disposition counts,
it requires that exactly those rows moved, ``open`` to ``guarded_refusal``,
and nothing else changed disposition. Run it from the repository root after
``dispositions.py`` and the rebind. REF is the commit before the inventory
change:

    python review-15d-m1/recording-c20/inventory/stale_control.py REF
"""

from __future__ import annotations

import re
import sys
from collections import Counter
from collections.abc import Mapping
from pathlib import Path
from typing import Any

sys.path[:0] = [str(Path(__file__).resolve().parent), "src", "."]

import dispositions as d  # noqa: E402

from afterworlds.pipeline.rpg import srd_inventory as inv  # noqa: E402


def changed_dispositions(
    stale: Mapping[str, Any], current: Mapping[str, Any]
) -> dict[str, tuple[str, str]]:
    before = {r["id"]: r["disposition"] for r in stale["rows"]}
    after = {r["id"]: r["disposition"] for r in current["rows"]}
    return {
        i: (before[i], after[i])
        for i in sorted(before.keys() & after.keys())
        if before[i] != after[i]
    }


def main(ref: str) -> None:
    stale = inv.load_baseline(ref)
    report = inv.check(
        stale,
        inv.generate_membership(),
        inv.load_approvals(),
        evidence=inv.run_evidence(inv.proof_tests(stale)),
        baseline=stale,
    )
    kinds = Counter(
        "header" if e.startswith("header") else re.sub(r"^\S+: ", "", e)
        for e in report.errors
    )
    print("ok", report.ok, "errors", len(report.errors))
    print(sorted(kinds.items(), key=lambda kv: (-kv[1], kv[0])))
    print("invalidated", sorted(report.invalidated))
    if report.ok:
        raise SystemExit("refused: the C19-bound inventory passed against C20")
    changed = changed_dispositions(stale, inv.load_inventory())
    expected = {i: ("open", d.GUARDED) for i in d.NEW}
    print("changed dispositions", changed)
    if changed != expected:
        raise SystemExit(f"refused: expected exactly {expected}")


if __name__ == "__main__":
    main(sys.argv[1])
