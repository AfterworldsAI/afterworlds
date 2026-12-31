"""Schema 41 facts (CRD Issue 15d #231 M2, recorded C29).

C29 types 309 printed creature senses on 257 stat blocks (Darkvision,
Blindsight, Tremorsense, Truesight), reusing ``sensory_capability``; schema 41
adds only the Blindsight and Truesight vocabulary members and the
Darkvision-only ``unimpeded_by_magical_darkness`` field. The payloads are the
reviewed raw candidate's own (``review-15d-m2/native-c29/candidate/c29.json``),
read in place and never edited. The native C29 packet's drop controls,
malformed variants, SUPPLEMENT and delta cover the whole-release rules; this
module covers the payload boundary: every payload round-trips with clean
invariants and is admitted under schema 41, schema 40 refuses exactly the 106
grants that need schema 41, and plain Darkvision and Tremorsense stay admitted
under schema 40.
"""

from __future__ import annotations

import json
from collections import Counter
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
    SCHEMA_40_VERSION,
    SCHEMA_41_VERSION,
)

#: The reviewed raw candidate C29, whose 309 printed senses the recording typed.
C29_CANDIDATE = (
    Path(__file__).resolve().parents[3] / "review-15d-m2/native-c29/candidate/c29.json"
)
_RAW = json.loads(C29_CANDIDATE.read_text("utf-8"))
_ROWS: list[dict[str, Any]] = [f["fact"] for f in _RAW["facts"]]
_DISTINCT: dict[str, dict[str, Any]] = {json.dumps(p, sort_keys=True): p for p in _ROWS}
#: Every distinct payload C29 types.
ALL: list[dict[str, Any]] = list(_DISTINCT.values())
#: Those schema 40 cannot state: Blindsight, Truesight, and Darkvision
#: unimpeded by magical Darkness.
SCHEMA_41_ONLY: list[dict[str, Any]] = [
    p for p in ALL if post_schema_3_violations(fact_from_payload(p), SCHEMA_40_VERSION)
]


def _needs_41(p: dict[str, Any]) -> bool:
    return p["sense"] in ("blindsight", "truesight") or bool(
        p.get("unimpeded_by_magical_darkness")
    )


def test_the_candidate_holds_309_grants_and_exactly_106_need_schema_41() -> None:
    assert len(_ROWS) == 309
    assert len({(f["record_key"], f["component_key"]) for f in _RAW["facts"]}) == 257
    assert {p["family"] for p in _ROWS} == {"sensory_capability"}
    assert _RAW["schema_delta"]["new_families"] == []
    assert Counter(p["sense"] for p in _ROWS) == {
        "darkvision": 204,
        "blindsight": 82,
        "truesight": 17,
        "tremorsense": 6,
    }
    needing = [
        p
        for p in _ROWS
        if post_schema_3_violations(fact_from_payload(p), SCHEMA_40_VERSION)
    ]
    assert len(needing) == 106
    assert all(_needs_41(p) for p in needing)
    assert sum(1 for p in _ROWS if p.get("unimpeded_by_magical_darkness")) == 7


@pytest.mark.parametrize("payload", ALL, ids=lambda p: p["sense"])
def test_each_payload_round_trips_and_schema_41_admits_it(
    payload: dict[str, Any],
) -> None:
    fact = fact_from_payload(payload)
    assert fact_invariant_violations(fact) == ()
    assert fact_payload(fact) == payload
    assert post_schema_3_violations(fact, SCHEMA_41_VERSION) == []


@pytest.mark.parametrize("payload", SCHEMA_41_ONLY, ids=lambda p: p["sense"])
def test_schema_40_refuses_each_schema_41_only_payload(
    payload: dict[str, Any],
) -> None:
    assert _needs_41(payload)
    assert post_schema_3_violations(fact_from_payload(payload), SCHEMA_40_VERSION)


@pytest.mark.parametrize(
    "payload",
    [p for p in ALL if not _needs_41(p)],
    ids=lambda p: p["sense"],
)
def test_plain_darkvision_and_tremorsense_stay_legal_under_schema_40(
    payload: dict[str, Any],
) -> None:
    assert payload["sense"] in ("darkvision", "tremorsense")
    assert post_schema_3_violations(fact_from_payload(payload), SCHEMA_40_VERSION) == []
