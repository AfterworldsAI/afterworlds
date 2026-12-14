"""Schema 35 families (CRD Issue 15d, raw candidate C23): Berserker
Retaliation, Halfling Luck, Heroic Inspiration and the one-die limit under
Advantage or Disadvantage. ``damage_triggered_attack`` (Retaliation's trigger
and attack options), ``die_reroll`` (Luck, Heroic Inspiration),
``advantage_die_alteration_limit`` (playing-the-game.md:413) and the
``heroic_inspiration`` member of the accepted ``ExpendableResource``.

Covers the payload boundary, the intrinsic invariants, schema legality,
placement and the relational pairings, on the payloads the candidate types and
on wrong versions of them.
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
    representation_schema_payload,
)
from afterworlds.ingestion.mechanical.schema_lift import (
    SCHEMA_34_VERSION,
    SCHEMA_35_VERSION,
)
from afterworlds.ingestion.mechanical.validation import (
    feature_effect_placement_violations,
)

#: Retaliation (classes.md:365): "you can take a Reaction to make one melee
#: attack against that creature" -- the accepted Opportunity Attack's shape.
REACTION: dict[str, Any] = {"family": "action_economy", "cost": "reaction"}
ONE_ATTACK: dict[str, Any] = {
    "family": "action_allowance",
    "activity": "attack_roll",
    "cost": None,
    "count": 1,
    "per": "owning_effect",
}
#: "When you take damage from a creature that is within 5 feet of you, ...
#: one melee attack ..., using a weapon or an Unarmed Strike."
RETALIATION: dict[str, Any] = {
    "family": "damage_triggered_attack",
    "from_creature_within_ft": 5,
    "range_class": "melee",
    "made_with": ["weapon", "unarmed_strike"],
}
#: Halfling Luck (character-origins.md:291): "When you roll a 1 on the d20 of a
#: D20 Test, you can reroll the die, and you must use the new roll."
LUCK: dict[str, Any] = {
    "family": "die_reroll",
    "context": "d20_test",
    "on_face": 1,
    "must_use_new_roll": True,
}
#: Heroic Inspiration (playing-the-game.md:419): "you can expend it to reroll
#: any die immediately after rolling it, and you must use the new roll."
INSPIRATION_REROLL: dict[str, Any] = {
    "family": "die_reroll",
    "context": None,
    "on_face": None,
    "must_use_new_roll": True,
}
INSPIRATION_SPENT: dict[str, Any] = {
    "family": "resource_expenditure",
    "resource": "heroic_inspiration",
    "expended": True,
}
#: playing-the-game.md:413: "you can reroll or replace only one die, not both.
#: You choose which one."
ONE_DIE: dict[str, Any] = {
    "family": "advantage_die_alteration_limit",
    "at_most_dice": 1,
    "roller_chooses": True,
}
ALL = [RETALIATION, LUCK, INSPIRATION_REROLL, INSPIRATION_SPENT, ONE_DIE]
IDS = ["retaliation", "luck", "inspiration-reroll", "inspiration-spent", "one-die"]


@pytest.mark.parametrize("payload", ALL, ids=IDS)
def test_each_payload_round_trips_and_is_schema_35_only(
    payload: dict[str, Any],
) -> None:
    fact = fact_from_payload(payload)
    assert fact_invariant_violations(fact) == ()
    assert fact_payload(fact) == payload
    assert post_schema_3_violations(fact, SCHEMA_35_VERSION) == []
    assert post_schema_3_violations(fact, SCHEMA_34_VERSION)


@pytest.mark.parametrize("payload", [REACTION, ONE_ATTACK], ids=["reaction", "one"])
def test_the_reused_opportunity_attack_shape_is_legal_under_both(
    payload: dict[str, Any],
) -> None:
    fact = fact_from_payload(payload)
    assert fact_payload(fact) == payload
    assert post_schema_3_violations(fact, SCHEMA_34_VERSION) == []
    assert post_schema_3_violations(fact, SCHEMA_35_VERSION) == []


def test_the_schema_6_expendable_resources_stay_as_accepted() -> None:
    """The member is new at 35; schema 6's row is frozen, as for CoverDegree."""
    fact = fact_from_payload({**INSPIRATION_SPENT, "resource": "spell_slot"})
    assert post_schema_3_violations(fact, SCHEMA_34_VERSION) == []
    assert "heroic_inspiration" in str(representation_schema_payload())


@pytest.mark.parametrize(
    ("payload", "needle"),
    [
        ({**RETALIATION, "made_with": []}, "each means once, in printed order"),
        (
            {**RETALIATION, "made_with": ["unarmed_strike", "weapon"]},
            "each means once, in printed order",
        ),
        (
            {**RETALIATION, "made_with": ["weapon", "weapon"]},
            "each means once, in printed order",
        ),
        ({**RETALIATION, "from_creature_within_ft": 0}, "below its least"),
        ({**LUCK, "context": None}, "a face only of the d20 it names"),
        ({**LUCK, "on_face": 21}, "a face only of the d20 it names"),
        ({**LUCK, "on_face": 0}, "below its least"),
        ({**ONE_DIE, "at_most_dice": 0}, "below its least"),
    ],
    ids=[
        "means-empty",
        "means-reversed",
        "means-twice",
        "within-zero",
        "face-without-context",
        "face-21",
        "face-0",
        "limit-zero",
    ],
)
def test_a_wrong_shape_is_refused(payload: dict[str, Any], needle: str) -> None:
    findings = fact_invariant_violations(fact_from_payload(payload))
    assert any(needle in f for f in findings), findings


@pytest.mark.parametrize(
    "payload",
    [
        {**RETALIATION, "range_class": "reach"},
        {**RETALIATION, "made_with": ["spell"]},
        {**LUCK, "context": "damage_roll"},
        {**LUCK, "must_use_new_roll": "yes"},
        {k: v for k, v in ONE_DIE.items() if k != "roller_chooses"},
        {**INSPIRATION_SPENT, "resource": "inspiration"},
    ],
    ids=[
        "bad-range",
        "bad-means",
        "bad-context",
        "must-use-not-bool",
        "chooser-required",
        "bad-resource",
    ],
)
def test_a_malformed_payload_does_not_build(payload: dict[str, Any]) -> None:
    with pytest.raises((MalformedFactPayloadError, ValueError, KeyError, TypeError)):
        fact = fact_from_payload(payload)
        assert not fact_invariant_violations(fact)


def _facts(*payloads: dict[str, Any]) -> list[Any]:
    return [fact_from_payload(p) for p in payloads]


RETALIATION_FACTS = (REACTION, ONE_ATTACK, RETALIATION)


def test_the_candidate_components_place_cleanly() -> None:
    for kind in (RecordKind.SPECIES, RecordKind.CLASS_FEATURE, RecordKind.FEAT):
        assert (
            feature_effect_placement_violations(
                _facts(*RETALIATION_FACTS), kind, "c x/y"
            )
            == []
        )
    assert (
        feature_effect_placement_violations(_facts(LUCK), RecordKind.SPECIES, "c") == []
    )
    assert (
        feature_effect_placement_violations(
            _facts(INSPIRATION_REROLL, INSPIRATION_SPENT), RecordKind.GENERAL_RULE, "c"
        )
        == []
    )
    assert (
        feature_effect_placement_violations(
            _facts(ONE_DIE), RecordKind.GENERAL_RULE, "c"
        )
        == []
    )


@pytest.mark.parametrize(
    ("facts", "kind", "finding"),
    [
        (
            RETALIATION_FACTS,
            RecordKind.GENERAL_RULE,
            "damage_triggered_attack sits only on a species, class feature or feat",
        ),
        (
            (ONE_ATTACK, RETALIATION),
            RecordKind.CLASS_FEATURE,
            "damage_triggered_attack sits beside the Reaction and the one attack "
            "roll it is taken with",
        ),
        (
            (REACTION, RETALIATION),
            RecordKind.CLASS_FEATURE,
            "damage_triggered_attack sits beside the Reaction and the one attack "
            "roll it is taken with",
        ),
        (
            (INSPIRATION_SPENT,),
            RecordKind.GENERAL_RULE,
            "spending heroic_inspiration sits beside the die_reroll it pays for",
        ),
        (
            (ONE_DIE,),
            RecordKind.SPECIES,
            "advantage_die_alteration_limit sits only on a general rule",
        ),
        (
            (ONE_DIE, ONE_DIE),
            RecordKind.GENERAL_RULE,
            "states 2 advantage_die_alteration_limit facts; a component has at most "
            "one",
        ),
    ],
    ids=[
        "attack-on-a-rule",
        "attack-without-reaction",
        "attack-without-one-attack",
        "spent-without-reroll",
        "limit-on-a-species",
        "limit-twice",
    ],
)
def test_a_misplaced_or_unpaired_fact_is_refused(
    facts: tuple[dict[str, Any], ...], kind: RecordKind, finding: str
) -> None:
    assert feature_effect_placement_violations(_facts(*facts), kind, "x") == [
        f"x: {finding}"
    ]
