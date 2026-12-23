"""CRD Issue 15d SRD source-to-play inventory.

    python scripts/srd_inventory.py generate   # regenerate, keeping reviewed fields
    python scripts/srd_inventory.py check --baseline REF   # development check
    python scripts/srd_inventory.py check --baseline REF --release   # no open row
    python scripts/srd_inventory.py report --baseline REF  # counts, then every open id

``--baseline`` is the git revision holding the prior accepted inventory (CI
passes the pull request's base commit). Every linked proof test is run, or,
in the CI gate (``SRD_EVIDENCE_FROM``, ``SRD_EVIDENCE_SHARDS``,
``GITHUB_RUN_ID``), its outcome is read from this run's shards; see
``srd_inventory.proof_evidence``.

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
    parser.add_argument("--baseline", help="git revision of the accepted inventory")
    args = parser.parse_args()
    if args.command != "generate" and not args.baseline:
        parser.error("check and report need --baseline")

    membership = inv.generate_membership()
    if args.command == "generate":
        prior = inv.load_inventory() if inv.INVENTORY_PATH.exists() else None
        text = inv.serialize_inventory(inv.merge(membership, prior))
        inv.INVENTORY_PATH.parent.mkdir(parents=True, exist_ok=True)
        inv.INVENTORY_PATH.write_text(text, encoding="utf-8", newline="\n")
        print(inv.INVENTORY_PATH, len(membership.rows), "rows")
        return 0

    inventory = inv.load_inventory()
    report = inv.check(
        inventory,
        membership,
        inv.load_approvals(),
        evidence=inv.proof_evidence(inv.proof_tests(inventory)),
        baseline=inv.load_baseline(args.baseline),
        release=args.release,
    )
    for ident, state in sorted(report.pending.items()):
        print("PENDING", ident, state)
    if args.command == "report":
        print(f"open rows: {len(report.open_rows)} of {len(membership.rows)}")
        by = Counter((m, d, o) for _i, d, o, m in report.open_rows)
        for (milestone, disposition, owner), n in sorted(by.items()):
            print(f"  {milestone} {disposition:24} {owner:10} {n}")
        # Every open row, not a sample: milestone, owner, disposition, id.
        for ident, disposition, owner, milestone in sorted(
            report.open_rows, key=lambda r: (r[3], r[2], r[0])
        ):
            print(f"OPEN {milestone} {owner} {disposition} {ident}")
    for line in report.errors:
        print("ERROR", line)
    for ident in report.invalidated:
        print("INVALIDATED", ident)
    return 0 if report.ok else 1


if __name__ == "__main__":
    sys.exit(main())
