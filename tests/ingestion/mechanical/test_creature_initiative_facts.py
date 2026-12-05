"""Schema 24 families (CRD Issue 15d, raw candidate C11).

``creature_initiative``: a creature profile's printed Initiative, or the
positive statement that its stat block prints none. ``created_creature_turn``:
the turn placement a creating effect prints (Owner Decision 2026-12-05, D1 A
and D2 a). Covers the payload boundary, the intrinsic invariants, schema
legality and the relational rules, on printed shapes: the Archmage's +7 (17),
the Gray Ooze's -2 (13), the Giant Insect's missing entry, and the turn
clauses of Giant Insect, Simulacrum, Find Familiar and Find Steed.
"""

from __future__ import annotations

import dataclasses
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.models import ComponentHandling
from afterworlds.ingestion.mechanical.representation import (
    ComponentDraft,
    CreatedCreatureTurn,
    CreatedCreatureTurnFact,
    CreatureInitiativeFact,
    CreatureSize,
    CreatureSizeFact,
    MalformedFactPayloadError,
    MechanicalFact,
    RecordDraft,
    RecordKind,
    RepresentationDraft,
    fact_from_payload,
    fact_invariant_violations,
    fact_payload,
    post_schema_3_violations,
)
from afterworlds.ingestion.mechanical.schema_lift import (
    SCHEMA_23_VERSION,
    SCHEMA_24_VERSION,
)
from afterworlds.ingestion.mechanical.validation import validate_representation
from tests.ingestion.mechanical.conftest import bound_corpus, build_ledger


def _initiative(modifier: int | None, score: int | None) -> dict[str, Any]:
    return {"family": "creature_initiative", "modifier": modifier, "score": score}


def _turn(turn: str, ridden: bool = False, incapacitated: bool = False) -> Any:
    return {
        "family": "created_creature_turn",
        "turn": turn,
        "controlled_while_ridden": ridden,
        "independent_after_incapacitated_creator": incapacitated,
    }


PRINTED = {
    "archmage": _initiative(7, 17),
    "gray-ooze": _initiative(-2, 13),
    "prints-none": _initiative(None, None),
    "giant-insect": _turn("after_creator"),
    "simulacrum": _turn("on_creator_turn"),
    "find-familiar": _turn("own_roll"),
    "black-pudding-split": _turn("inherits_creator_count"),
    "find-steed": _turn("shares_creator_count", ridden=True, incapacitated=True),
}


@pytest.mark.parametrize("payload", list(PRINTED.values()), ids=list(PRINTED))
def test_round_trip_and_schema_legality(payload: dict[str, Any]) -> None:
    fact = fact_from_payload(payload)
    assert type(fact) in (CreatureInitiativeFact, CreatedCreatureTurnFact)
    assert fact_invariant_violations(fact) == ()
    assert fact_payload(fact) == payload
    assert post_schema_3_violations(fact, SCHEMA_24_VERSION) == []
    assert post_schema_3_violations(fact, SCHEMA_23_VERSION)


@pytest.mark.parametrize(
    ("payload", "needle"),
    [
        (_initiative(7, None), "both modifier and score"),
        (_initiative(None, 17), "both modifier and score"),
        (_initiative(7, -1), "below"),
        (_turn("after_creator", ridden=True), "shared Initiative count"),
        (_turn("own_roll", incapacitated=True), "shared Initiative count"),
    ],
)
def test_an_illegal_fact_is_refused(payload: dict[str, Any], needle: str) -> None:
    findings = fact_invariant_violations(fact_from_payload(payload))
    assert any(needle in f for f in findings), findings


@pytest.mark.parametrize(
    "payload",
    [
        {"family": "creature_initiative", "modifier": 7},
        {**_initiative(7, 17), "advantage": True},
        _turn("immediately_before_creator"),
        {k: v for k, v in _turn("own_roll").items() if k != "controlled_while_ridden"},
    ],
)
def test_a_malformed_payload_does_not_build(payload: dict[str, Any]) -> None:
    with pytest.raises((MalformedFactPayloadError, ValueError, KeyError)):
        fact_from_payload(payload)


def test_the_score_is_not_derived_from_the_modifier() -> None:
    """The SRD prints the Gray Ooze at -2 (13): typed as printed."""
    assert (
        fact_invariant_violations(CreatureInitiativeFact(modifier=-2, score=13)) == ()
    )


LARGE = CreatureSizeFact(sizes=(CreatureSize.LARGE,))
INITIATIVE = CreatureInitiativeFact(modifier=1, score=11)
AFTER = CreatedCreatureTurnFact(
    turn=CreatedCreatureTurn.AFTER_CREATOR,
    controlled_while_ridden=False,
    independent_after_incapacitated_creator=False,
)


def _draft(*facts: MechanicalFact, kind: RecordKind = RecordKind.CREATURE) -> Any:
    component = ComponentDraft(
        record_key="monsters.troll.troll",
        semantic_key="troll",
        handling=ComponentHandling.STRUCTURED,
        facts=facts,
    )
    return RepresentationDraft(
        records=(RecordDraft(semantic_key=component.record_key, kind=kind),),
        components=(component,),
        prose_bindings=(),
        relationships=(),
        references=(),
        provenance=(),
    )


def _findings(draft: RepresentationDraft, family: str) -> list[str]:
    found = validate_representation(draft, build_ledger(), bound_corpus())
    return [f for f in found if family in f]


def test_initiative_sits_once_on_a_creature_profile() -> None:
    assert _findings(_draft(LARGE, INITIATIVE), "creature_initiative") == []
    (finding,) = _findings(_draft(INITIATIVE), "creature_initiative")
    assert "only on a creature profile" in finding
    (finding,) = _findings(
        _draft(LARGE, INITIATIVE, kind=RecordKind.SPELL), "creature_initiative"
    )
    assert "only on a creature profile" in finding
    twice = _draft(LARGE, INITIATIVE, CreatureInitiativeFact(modifier=2, score=12))
    (finding,) = _findings(twice, "creature_initiative")
    assert "at most one" in finding


def test_a_turn_placement_sits_once_on_the_creating_effect() -> None:
    assert _findings(_draft(AFTER, kind=RecordKind.SPELL), "created_creature") == []
    (finding,) = _findings(_draft(LARGE, AFTER), "created_creature")
    assert "never on a creature profile" in finding
    own = dataclasses.replace(AFTER, turn=CreatedCreatureTurn.OWN_ROLL)
    (finding,) = _findings(
        _draft(AFTER, own, kind=RecordKind.SPELL), "created_creature"
    )
    assert "at most one" in finding


def test_a_refused_fact_is_never_read_relationally() -> None:
    bad = CreatureInitiativeFact(modifier=1, score=None)
    assert fact_invariant_violations(bad)
    assert _findings(_draft(bad), "sits only") == []
