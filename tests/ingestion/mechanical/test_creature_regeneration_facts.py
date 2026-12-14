"""Schema 33 family (CRD Issue 15d, raw candidate C21): the monster
Regeneration trait (``creature_regeneration``) on the Troll, Troll Limb, Oni
and Shield Guardian; and Danger Sense, which reuses the accepted ``advantage``
family.

Covers the payload boundary, the intrinsic invariants, schema legality and
placement, on the payloads the candidate types and on wrong versions of them.
"""

from __future__ import annotations

from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import (
    MalformedFactPayloadError,
    RecordKind,
    fact_from_payload,
    fact_invariant_violations,
    fact_payload,
    post_schema_3_violations,
)
from afterworlds.ingestion.mechanical.schema_lift import (
    SCHEMA_32_VERSION,
    SCHEMA_33_VERSION,
)
from afterworlds.ingestion.mechanical.validation import (
    feature_effect_placement_violations,
)


def _regeneration(
    hit_points: int, minimum: int | None, troll_like: bool
) -> dict[str, Any]:
    return {
        "family": "creature_regeneration",
        "entry": "Regeneration",
        "section": "trait",
        "subject": "self",
        "hit_points": hit_points,
        "at": "start_of_turn",
        "turn_of": "source",
        "minimum_hit_points": minimum,
        "suppressed_by": ["acid", "fire"] if troll_like else [],
        "suppressed_turn": "next" if troll_like else None,
        "death_only_if_starts_turn_at_zero_without_regenerating": troll_like,
    }


#: Troll (monsters-A-Z.md:17248): "The troll regains 15 Hit Points at the start
#: of each of its turns. If the troll takes Acid or Fire damage, this trait
#: doesn't function on the troll's next turn. The troll dies only if it starts
#: its turn with 0 Hit Points and doesn't regenerate."
TROLL = _regeneration(15, None, True)
#: Troll Limb (:17329), the same with 5 Hit Points.
TROLL_LIMB = _regeneration(5, None, True)
#: Oni (:12637): "The oni regains 10 Hit Points at the start of each of its
#: turns if it has at least 1 Hit Point."
ONI = _regeneration(10, 1, False)
#: Shield Guardian (:15131), the same as the Oni.
SHIELD_GUARDIAN = _regeneration(10, 1, False)
ALL = [TROLL, TROLL_LIMB, ONI, SHIELD_GUARDIAN]
IDS = ["troll", "troll-limb", "oni", "shield-guardian"]
#: Danger Sense (classes.md:270): "You have Advantage on Dexterity saving
#: throws unless you have the Incapacitated condition." The accepted
#: ``advantage`` family, the payload Dodge already records; no schema-33 family.
DANGER_SENSE: dict[str, Any] = {
    "family": "advantage",
    "roll": {"ability": "dexterity", "actor": "subject", "context": "saving_throw"},
    "state": "advantage",
}


@pytest.mark.parametrize("payload", ALL, ids=IDS)
def test_each_payload_round_trips_and_is_schema_33_only(
    payload: dict[str, Any],
) -> None:
    fact = fact_from_payload(payload)
    assert fact_invariant_violations(fact) == ()
    assert fact_payload(fact) == payload
    assert post_schema_3_violations(fact, SCHEMA_33_VERSION) == []
    assert post_schema_3_violations(fact, SCHEMA_32_VERSION)


def test_danger_sense_reuses_an_accepted_family_legal_at_32_and_33() -> None:
    fact = fact_from_payload(DANGER_SENSE)
    assert fact_invariant_violations(fact) == ()
    assert fact_payload(fact) == DANGER_SENSE
    assert post_schema_3_violations(fact, SCHEMA_32_VERSION) == []
    assert post_schema_3_violations(fact, SCHEMA_33_VERSION) == []


@pytest.mark.parametrize(
    ("payload", "needle"),
    [
        ({**TROLL, "hit_points": 0}, "below its least"),
        ({**ONI, "minimum_hit_points": 0}, "below its least"),
        ({**TROLL, "suppressed_by": ["fire", "acid"]}, "each once, in order"),
        ({**TROLL, "suppressed_by": ["fire", "fire"]}, "each once, in order"),
        ({**TROLL, "suppressed_turn": None}, "exactly when"),
        ({**ONI, "suppressed_turn": "next"}, "exactly when"),
        ({**TROLL, "minimum_hit_points": 1}, "alive at 0"),
    ],
    ids=[
        "regains-zero",
        "gate-zero",
        "suppression-order",
        "suppression-repeated",
        "suppression-without-turn",
        "turn-without-suppression",
        "gated-death-override",
    ],
)
def test_a_wrong_shape_is_refused(payload: dict[str, Any], needle: str) -> None:
    findings = fact_invariant_violations(fact_from_payload(payload))
    assert any(needle in f for f in findings), findings


@pytest.mark.parametrize(
    "payload",
    [
        {**TROLL, "section": "lair"},
        {**TROLL, "at": "start_of_round"},
        {**TROLL, "turn_of": "owner"},
        {**TROLL, "suppressed_by": ["holy"]},
        {**TROLL, "suppressed_turn": "following"},
        # The 0-Hit-Point state is the general Falling Unconscious rule (C21).
        {**TROLL, "at_zero": "unconscious"},
        {k: v for k, v in TROLL.items() if k != "minimum_hit_points"},
    ],
    ids=[
        "bad-section",
        "bad-boundary",
        "bad-owner",
        "bad-damage",
        "bad-turn",
        "no-condition-field",
        "gate-required",
    ],
)
def test_a_malformed_payload_does_not_build(payload: dict[str, Any]) -> None:
    with pytest.raises((MalformedFactPayloadError, ValueError, KeyError, TypeError)):
        fact = fact_from_payload(payload)
        assert not fact_invariant_violations(fact)


def test_regeneration_sits_only_on_a_creature_once() -> None:
    fact = fact_from_payload(TROLL)
    for kind in (RecordKind.GENERAL_RULE, RecordKind.CLASS_FEATURE):
        assert feature_effect_placement_violations([fact], kind, "component x/y") == [
            "component x/y: creature_regeneration sits only on a creature"
        ]
    assert (
        feature_effect_placement_violations([fact], RecordKind.CREATURE, "c x/y") == []
    )
    assert feature_effect_placement_violations(
        [fact, fact], RecordKind.CREATURE, "component x/y"
    ) == [
        "component x/y: states 2 creature_regeneration facts; a component has at "
        "most one"
    ]
