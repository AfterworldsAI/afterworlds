"""CRD Issue 15d SRD source-to-play inventory.

    python scripts/srd_inventory.py generate   # regenerate, keeping reviewed fields
    python scripts/srd_inventory.py check      # development check (open rows allowed)
    python scripts/srd_inventory.py check --release   # also fails on any open row
    python scripts/srd_inventory.py report     # open rows by milestone and owner

The logic lives in :mod:`afterworlds.pipeline.rpg.srd_inventory`;
``tests/pipeline/rpg/test_srd_inventory.py`` runs the development check in CI.
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter

from afterworlds.pipeline.rpg import srd_inventory as inv


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("generate", "check", "report"))
    parser.add_argument("--release", action="store_true")
    args = parser.parse_args()

    membership = inv.generate_membership()
    if args.command == "generate":
        prior = inv.load_inventory() if inv.INVENTORY_PATH.exists() else None
        text = inv.serialize_inventory(inv.merge(membership, prior))
        inv.INVENTORY_PATH.parent.mkdir(parents=True, exist_ok=True)
        inv.INVENTORY_PATH.write_text(text, encoding="utf-8", newline="\n")
        print(inv.INVENTORY_PATH, len(membership.rows), "rows")
        return 0

    report = inv.check(
        inv.load_inventory(),
        membership,
        inv.load_approvals(),
        release=args.release,
    )
    if args.command == "report":
        print(f"open rows: {len(report.open_rows)} of {len(membership.rows)}")
        by = Counter((m, d, o) for _i, d, o, m in report.open_rows)
        for (milestone, disposition, owner), n in sorted(by.items()):
            print(f"  {milestone} {disposition:24} {owner:10} {n}")
        for ident, disposition, owner, milestone in report.open_rows:
            if milestone == "M1":
                print(f"  M1 {disposition} {owner} {ident}")
    for line in report.errors:
        print("ERROR", line)
    for ident in report.invalidated:
        print("INVALIDATED", ident)
    return 0 if report.ok else 1


if __name__ == "__main__":
    sys.exit(main())
