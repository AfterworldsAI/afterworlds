"""Schema 35 families (CRD Issue 15d, raw candidate C23): Berserker
Retaliation, Halfling Luck, Heroic Inspiration, the one-die limit under
Advantage or Disadvantage, and the Unarmed Strike. ``damage_triggered_attack``
(Retaliation's trigger and attack options), ``die_reroll`` (Luck, Heroic
Inspiration), ``advantage_die_alteration_limit`` (playing-the-game.md:413), the
``heroic_inspiration`` member of the accepted ``ExpendableResource``, and
``attack_reach``, ``effect_option_choice`` and ``formula_attack``
(rules-glossary.md:1493-1497). Gift of the Depths reuses the accepted
schema-34 ``speed_grant``.

Covers the payload boundary, the intrinsic invariants, schema legality,
placement and the relational pairings, on the payloads the candidate types and
on wrong versions of them.
"""

from __future__ import annotations

from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import (
    ComponentDraft,
    ComponentHandling,
    MalformedFactPayloadError,
    RecordDraft,
    RecordKind,
    RepresentationDraft,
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
    _validate_feature_effects,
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
#: The Unarmed Strike (rules-glossary.md:1493): "a melee attack ... a target
#: within 5 feet of you".
UNARMED_REACH: dict[str, Any] = {
    "family": "attack_reach",
    "range_class": "melee",
    "reach_feet": 5,
}
#: :1495: "Whenever you use your Unarmed Strike, choose one of the following
#: options for its effect."
UNARMED_CHOICE: dict[str, Any] = {
    "family": "effect_option_choice",
    "options": ["damage_option", "grapple_option", "shove_option"],
}
#: :1497: "Your bonus to the roll equals your Strength modifier plus your
#: Proficiency Bonus. On a hit, the target takes Bludgeoning damage equal to 1
#: plus your Strength modifier."
UNARMED_DAMAGE: dict[str, Any] = {
    "family": "formula_attack",
    "attack_ability": "strength",
    "adds_proficiency_bonus": True,
    "damage_type": "bludgeoning",
    "damage_base": 1,
    "damage_ability": "strength",
}
#: Gift of the Depths (classes.md:9040): "you gain a Swim Speed equal to your
#: Speed" -- the accepted schema-34 shape Climber uses.
GIFT_SWIM: dict[str, Any] = {
    "family": "speed_grant",
    "mode": "swim",
    "feet": None,
    "equal_to_speed": True,
    "chosen": None,
}
ALL = [
    RETALIATION,
    LUCK,
    INSPIRATION_REROLL,
    INSPIRATION_SPENT,
    ONE_DIE,
    UNARMED_REACH,
    UNARMED_CHOICE,
    UNARMED_DAMAGE,
]
IDS = [
    "retaliation",
    "luck",
    "inspiration-reroll",
    "inspiration-spent",
    "one-die",
    "unarmed-reach",
    "unarmed-choice",
    "unarmed-damage",
]


@pytest.mark.parametrize("payload", ALL, ids=IDS)
def test_each_payload_round_trips_and_is_schema_35_only(
    payload: dict[str, Any],
) -> None:
    fact = fact_from_payload(payload)
    assert fact_invariant_violations(fact) == ()
    assert fact_payload(fact) == payload
    assert post_schema_3_violations(fact, SCHEMA_35_VERSION) == []
    assert post_schema_3_violations(fact, SCHEMA_34_VERSION)


@pytest.mark.parametrize(
    "payload", [REACTION, ONE_ATTACK, GIFT_SWIM], ids=["reaction", "one", "gift-swim"]
)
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
        ({**UNARMED_REACH, "reach_feet": 0}, "below its least"),
        ({**UNARMED_DAMAGE, "damage_base": -1}, "below its least"),
        (
            {**UNARMED_CHOICE, "options": ["damage_option"]},
            "at least two distinct option components",
        ),
        (
            {**UNARMED_CHOICE, "options": ["damage_option", "damage_option"]},
            "at least two distinct option components",
        ),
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
        "reach-zero",
        "damage-base-negative",
        "one-option",
        "option-twice",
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
        {**UNARMED_REACH, "range_class": "reach"},
        {**UNARMED_DAMAGE, "attack_ability": "brawn"},
        {**UNARMED_DAMAGE, "damage_type": "blunt"},
        {**UNARMED_DAMAGE, "adds_proficiency_bonus": "yes"},
        {k: v for k, v in UNARMED_DAMAGE.items() if k != "damage_ability"},
        {**UNARMED_CHOICE, "options": "damage_option"},
    ],
    ids=[
        "bad-range",
        "bad-means",
        "bad-context",
        "must-use-not-bool",
        "chooser-required",
        "bad-resource",
        "reach-bad-range",
        "bad-attack-ability",
        "bad-damage-type",
        "proficiency-not-bool",
        "damage-ability-required",
        "options-not-a-list",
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
    for unarmed in (UNARMED_REACH, UNARMED_CHOICE, UNARMED_DAMAGE):
        assert (
            feature_effect_placement_violations(
                _facts(unarmed), RecordKind.GLOSSARY_RULE, "c"
            )
            == []
        )
    assert (
        feature_effect_placement_violations(
            _facts(GIFT_SWIM), RecordKind.CLASS_FEATURE, "c"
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
        (
            (UNARMED_DAMAGE,),
            RecordKind.CLASS_FEATURE,
            "formula_attack sits only on a glossary rule",
        ),
        (
            (UNARMED_REACH,),
            RecordKind.GENERAL_RULE,
            "attack_reach sits only on a glossary rule",
        ),
        (
            (UNARMED_CHOICE, UNARMED_CHOICE),
            RecordKind.GLOSSARY_RULE,
            "states 2 effect_option_choice facts; a component has at most one",
        ),
    ],
    ids=[
        "attack-on-a-rule",
        "attack-without-reaction",
        "attack-without-one-attack",
        "spent-without-reroll",
        "limit-on-a-species",
        "limit-twice",
        "formula-on-a-feature",
        "reach-on-a-general-rule",
        "choice-twice",
    ],
)
def test_a_misplaced_or_unpaired_fact_is_refused(
    facts: tuple[dict[str, Any], ...], kind: RecordKind, finding: str
) -> None:
    assert feature_effect_placement_violations(_facts(*facts), kind, "x") == [
        f"x: {finding}"
    ]


def _unarmed_draft(options: list[str]) -> RepresentationDraft:
    key = "glossary.unarmed_strike"
    siblings = ("damage_option", "grapple_option", "shove_option")
    return RepresentationDraft(
        records=(RecordDraft(semantic_key=key, kind=RecordKind.GLOSSARY_RULE),),
        components=(
            ComponentDraft(
                record_key=key,
                semantic_key="effect_choice",
                handling=ComponentHandling.STRUCTURED,
                facts=(fact_from_payload({**UNARMED_CHOICE, "options": options}),),
            ),
            *(
                ComponentDraft(
                    record_key=key,
                    semantic_key=s,
                    handling=ComponentHandling.STRUCTURED,
                )
                for s in siblings
            ),
        ),
        prose_bindings=(),
        relationships=(),
        references=(),
        provenance=(),
    )


def test_an_effect_choice_names_only_sibling_components() -> None:
    assert _validate_feature_effects(_unarmed_draft(UNARMED_CHOICE["options"])) == []
    for options, stray in (
        (["damage_option", "kick_option"], "kick_option"),
        (["effect_choice", "shove_option"], "effect_choice"),
    ):
        findings = _validate_feature_effects(_unarmed_draft(options))
        assert findings == [
            "component glossary.unarmed_strike/effect_choice: effect_option_choice "
            f"names {[stray]}, which are no other component of this record"
        ], findings
