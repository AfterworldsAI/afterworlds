"""Schema 28 family (CRD Issue 15d, raw candidate C16): the Experience Points
a creature's stat block prints, with its printed in-lair alternative.

Covers the payload boundary, the intrinsic invariants, schema legality and the
relational rule, on the candidate's own 336 payloads (read from its file at
its pinned digest; none is retyped here) and on wrong versions of them.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.models import ComponentHandling
from afterworlds.ingestion.mechanical.representation import (
    ComponentDraft,
    MalformedFactPayloadError,
    RecordDraft,
    RecordKind,
    RepresentationDraft,
    fact_from_payload,
    fact_invariant_violations,
    fact_payload,
    post_schema_3_violations,
)
from afterworlds.ingestion.mechanical.schema_lift import (
    SCHEMA_27_VERSION,
    SCHEMA_28_VERSION,
)
from afterworlds.ingestion.mechanical.validation import validate_representation
from tests.ingestion.mechanical.conftest import bound_corpus, build_ledger

C16 = Path(__file__).parents[3] / "review-15d-m1/candidate-c16/c16.json"
C16_SHA256 = "98a0be63fa5b5cc3714a911e5bac7eff9bb2a3bae498048125e42b64443a2e9e"  # noqa: E501  # pragma: allowlist secret
_DATA = C16.read_bytes()
assert hashlib.sha256(_DATA).hexdigest() == C16_SHA256, "C16 is not the pinned one"
ROWS: list[dict[str, Any]] = json.loads(_DATA)["facts"]
BY_RECORD = {r["record_key"]: r for r in ROWS}
RED = BY_RECORD["monsters.red_dragons.adult_red_dragon"]["fact"]
GOBLIN = BY_RECORD["monsters.goblins.goblin_warrior"]["fact"]
SIZE = {"family": "creature_size", "sizes": ["small"]}


def test_the_candidate_keeps_each_printed_value() -> None:
    assert len(BY_RECORD) == 336
    assert RED == {
        "family": "creature_experience_points",
        "experience_points": 18000,
        "in_lair": 20000,
    }
    assert GOBLIN["experience_points"] == 50 and GOBLIN["in_lair"] is None
    # Printed, not the table's 8,400: the conflict is the Owner's to rule on.
    assert BY_RECORD["monsters.mages.archmage"]["fact"]["experience_points"] == 8000
    # CR 0 prints 0 or 10 per stat block; no CR prints 0.
    assert BY_RECORD["animals.cat"]["fact"]["experience_points"] == 10
    assert BY_RECORD["animals.seahorse"]["fact"]["experience_points"] == 0
    assert BY_RECORD["spells.summon_dragon.draconic_spirit"]["fact"] == {
        "family": "creature_experience_points",
        "experience_points": 0,
        "in_lair": None,
    }
    assert sum(r["fact"]["in_lair"] is not None for r in ROWS) == 27


@pytest.mark.parametrize("row", ROWS, ids=[r["record_key"] for r in ROWS])
def test_every_candidate_payload_round_trips_and_is_schema_28_only(
    row: dict[str, Any],
) -> None:
    fact = fact_from_payload(row["fact"])
    assert fact_invariant_violations(fact) == ()
    assert fact_payload(fact) == row["fact"]
    assert post_schema_3_violations(fact, SCHEMA_28_VERSION) == []
    assert post_schema_3_violations(fact, SCHEMA_27_VERSION)


@pytest.mark.parametrize(
    ("payload", "needle"),
    [
        ({**GOBLIN, "experience_points": -50}, "below its least source-valid value"),
        ({**GOBLIN, "in_lair": 0}, "below its least source-valid value"),
        ({**GOBLIN, "in_lair": 50}, "states no alternative"),
    ],
    ids=["negative", "lair-zero", "lair-equal"],
)
def test_a_wrong_shape_is_refused(payload: dict[str, Any], needle: str) -> None:
    findings = fact_invariant_violations(fact_from_payload(payload))
    assert any(needle in f for f in findings), findings


@pytest.mark.parametrize(
    "payload",
    [
        {**GOBLIN, "experience_points": "50"},
        {**GOBLIN, "experience_points": 50.0},
        {**GOBLIN, "challenge_rating": "1/4"},
        {k: v for k, v in GOBLIN.items() if k != "in_lair"},
        {k: v for k, v in GOBLIN.items() if k != "experience_points"},
    ],
    ids=["string", "float", "extra-field", "no-lair-key", "no-xp"],
)
def test_a_malformed_payload_does_not_build(payload: dict[str, Any]) -> None:
    with pytest.raises((MalformedFactPayloadError, ValueError, KeyError, TypeError)):
        fact = fact_from_payload(payload)
        assert not fact_invariant_violations(fact)


def _findings(*placed: tuple[str, RecordKind, str, list[dict[str, Any]]]) -> list[str]:
    """Relational findings for facts placed on (record, kind, component)."""
    draft = RepresentationDraft(
        records=tuple(
            RecordDraft(semantic_key=k, kind=v)
            for k, v in {p[0]: p[1] for p in placed}.items()
        ),
        components=tuple(
            ComponentDraft(
                record_key=record,
                semantic_key=component,
                handling=ComponentHandling.STRUCTURED,
                facts=tuple(fact_from_payload(p) for p in payloads),
            )
            for record, _, component, payloads in placed
        ),
        prose_bindings=(),
        relationships=(),
        references=(),
        provenance=(),
    )
    found = validate_representation(draft, build_ledger(), bound_corpus())
    return [f for f in found if "creature_experience_points" in f]


CREATURE = RecordKind.CREATURE
GOBLIN_KEY = "monsters.goblins.goblin_warrior"


def test_a_profile_with_its_xp_is_relationally_clean() -> None:
    assert _findings((GOBLIN_KEY, CREATURE, "goblin_warrior", [SIZE, GOBLIN])) == []


def test_a_profile_states_its_xp_at_most_once() -> None:
    (finding,) = _findings(
        (GOBLIN_KEY, CREATURE, "goblin_warrior", [SIZE, GOBLIN, RED]),
    )
    assert "states 2 creature_experience_points" in finding and "at most one" in finding


@pytest.mark.parametrize(
    ("kind", "component", "payloads"),
    [
        (CREATURE, "actions", [GOBLIN]),
        (RecordKind.GENERAL_RULE, "experience_points", [SIZE, GOBLIN]),
    ],
    ids=["creature-without-size", "rule-record"],
)
def test_xp_sits_only_on_a_creature_profile(
    kind: RecordKind, component: str, payloads: list[dict[str, Any]]
) -> None:
    (finding,) = _findings((GOBLIN_KEY, kind, component, payloads))
    assert "sits only on a creature profile" in finding


def test_a_refused_fact_is_never_read_relationally() -> None:
    bad = {**GOBLIN, "in_lair": 50}
    assert fact_invariant_violations(fact_from_payload(bad))
    assert (
        _findings((GOBLIN_KEY, CREATURE, "goblin_warrior", [SIZE, GOBLIN, bad])) == []
    )
