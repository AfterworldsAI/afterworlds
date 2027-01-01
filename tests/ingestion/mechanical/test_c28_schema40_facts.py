"""Schema 40 facts (CRD Issue 15d #231 M2, recorded C28).

C28 types 270 facts on 180 components: martial class features, species
traits, gear, grappling, hit points and flight. The payloads are the reviewed
raw candidate's own (``review-15d-m2/native-c28/candidate/c28.json``), read in
place and never edited. The native C28 packet's malformed variants, its
SUPPLEMENT and its delta cover the whole-release rules; this module covers
the payload boundary: every payload round-trips with clean invariants and is
admitted under schema 40, and schema 39 refuses exactly the payloads that
need schema 40.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import (
    fact_from_payload,
    fact_invariant_violations,
    fact_payload,
    post_schema_3_violations,
)
from afterworlds.ingestion.mechanical.schema_lift import (
    SCHEMA_39_VERSION,
    SCHEMA_40_VERSION,
)

#: The reviewed raw candidate C28, whose 270 facts the recording typed.
C28_CANDIDATE = (
    Path(__file__).resolve().parents[3] / "review-15d-m2/native-c28/candidate/c28.json"
)
_RAW = json.loads(C28_CANDIDATE.read_text("utf-8"))
_DISTINCT: dict[str, dict[str, Any]] = {
    json.dumps(f["fact"], sort_keys=True): f["fact"] for f in _RAW["facts"]
}
#: Every distinct payload C28 types.
ALL: list[dict[str, Any]] = list(_DISTINCT.values())
#: Those schema 39 cannot state: the new families, and the new fields and
#: vocabulary members on accepted families.
SCHEMA_40_ONLY: list[dict[str, Any]] = [
    p for p in ALL if post_schema_3_violations(fact_from_payload(p), SCHEMA_39_VERSION)
]


def test_the_candidate_holds_270_facts_and_most_need_schema_40() -> None:
    assert len(_RAW["facts"]) == 270
    assert SCHEMA_40_ONLY and len(SCHEMA_40_ONLY) < len(ALL)
    assert {p["family"] for p in SCHEMA_40_ONLY} >= set(
        _RAW["schema_delta"]["new_families"]
    )


@pytest.mark.parametrize("payload", ALL, ids=lambda p: p["family"])
def test_each_payload_round_trips_and_schema_40_admits_it(
    payload: dict[str, Any],
) -> None:
    fact = fact_from_payload(payload)
    assert fact_invariant_violations(fact) == ()
    assert fact_payload(fact) == payload
    assert post_schema_3_violations(fact, SCHEMA_40_VERSION) == []


@pytest.mark.parametrize("payload", SCHEMA_40_ONLY, ids=lambda p: p["family"])
def test_schema_39_refuses_each_schema_40_only_payload(
    payload: dict[str, Any],
) -> None:
    assert post_schema_3_violations(fact_from_payload(payload), SCHEMA_39_VERSION)
