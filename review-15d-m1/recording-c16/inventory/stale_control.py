"""Stale-input control: the C15-bound inventory is refused against C16 (#231).

Copied unchanged in logic from ``../../recording-c15/inventory/stale_control.py``.
Checks the inventory as committed at ``HEAD`` before this change (bound to the
C15 successor) against the membership generated from the selected C16
successor, and prints the errors by kind. It must not pass. It also prints what
the regeneration changed, row by row. Run from the repository root:

    python -c "import sys; sys.path[:0] = ['src', '.']; sys.argv[1:] = ['REF']; \
import runpy; runpy.run_path('review-15d-m1/recording-c16/inventory/stale_control.py', \
run_name='__main__')"
"""

from __future__ import annotations

import re
import sys
from collections import Counter

from afterworlds.pipeline.rpg import srd_inventory as inv


def main() -> None:
    stale = inv.load_baseline(sys.argv[1])
    membership = inv.generate_membership()
    report = inv.check(
        stale,
        membership,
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
    assert not report.ok

    current = inv.load_inventory()
    before = {r["id"]: r for r in stale["rows"]}
    after = {r["id"]: r for r in current["rows"]}
    print(
        "rows",
        len(before),
        "->",
        len(after),
        "added",
        sorted(after.keys() - before.keys()),
        "retired",
        sorted(before.keys() - after.keys()),
    )
    for ident in sorted(after):
        changed = sorted(
            k
            for k in after[ident].keys() | before[ident].keys()
            if after[ident].get(k) != before[ident].get(k)
        )
        if changed:
            print(
                "changed",
                ident,
                {
                    k: [before[ident].get(k), after[ident].get(k)]
                    for k in changed
                    if k != "digest"
                }
                | ({"digest": "moved"} if "digest" in changed else {}),
            )
    print(
        "header",
        {
            k: [stale["header"].get(k), v]
            for k, v in current["header"].items()
            if stale["header"].get(k) != v
        },
    )
    print(
        "dispositions",
        sorted(Counter(r["disposition"] for r in current["rows"]).items()),
    )
    assert Counter(r["disposition"] for r in stale["rows"]) == Counter(
        r["disposition"] for r in current["rows"]
    )


if __name__ == "__main__":
    main()
