"""Evidence for the 2026-12-11 Unarmed Strike batch addendum (CRD Issue 15d, #231).

For each recorded store given, prints its SHA-256 and the accepted batch of
every span bound to the named records' components. Spans come from
``representation.prose_bindings`` (record, component -> span) and batches
from ``acceptance.records`` (span -> batch). Then, for each batch named,
compares the proposal identity of every on-disk ``*<batch>*PROPOSAL*.json``
with that batch's schema anchor in the first store. Reads only; writes
nothing. Run from the repository root:

    python review-15d-m1/recording-c19/inventory/verify_batch_membership.py
"""

from __future__ import annotations

import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path[:0] = ["src", "."]

from afterworlds.ingestion.mechanical.oracle import (  # noqa: E402
    load_accepted_inputs,
)
from afterworlds.ingestion.mechanical.proposal import (  # noqa: E402
    load_proposal,
    proposal_identity,
)

ORACLES = Path("src/afterworlds/ingestion/mechanical/oracles")
STORES = (
    ORACLES / "srd-5-2-1-corpus-8781d4e0-a3b-c19.json",
    ORACLES / "srd-5-2-1-corpus-8781d4e0-a3b-c18.json",
)
RECORDS = ("glossary.unarmed_strike", "glossary.heroic_inspiration")
BATCHES = ("actions-pilot", "rules-glossary-completion")


def main() -> None:
    for path in STORES:
        raw = path.read_bytes()
        payload = json.loads(raw)
        batch_of = {
            r["span_id"]: r["batch_id"] for r in payload["acceptance"]["records"]
        }
        found: dict[str, set[str]] = defaultdict(set)
        for b in payload["representation"]["prose_bindings"]:
            if b["record_key"] in RECORDS:
                key = f"{b['record_key']}/{b['component_key']}"
                found[key].add(batch_of.get(b["span_id"], "NOT-ACCEPTED"))
        print(path.name, "sha256", hashlib.sha256(raw).hexdigest())
        for key in sorted(found):
            print("   ", key, sorted(found[key]))
    store = load_accepted_inputs(STORES[0])
    anchors = {x.batch_id: x.proposal_identity for x in store.schema_anchors}
    for batch in BATCHES:
        print(f"{STORES[0].name} schema anchor {batch} {anchors[batch]}")
        for f in sorted(Path(".").rglob(f"*{batch}*PROPOSAL*.json")):
            ident = proposal_identity(load_proposal(f))
            print(
                "   ",
                f.as_posix(),
                ident,
                "matches" if ident == anchors[batch] else "differs",
            )


if __name__ == "__main__":
    main()
