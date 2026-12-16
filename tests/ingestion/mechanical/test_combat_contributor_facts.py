"""Schema 36 families (CRD Issue 15d, recorded C24): nine combat contributors.

Remarkable Athlete (reused ``advantage``), Heroic Warrior
(``heroic_inspiration_turn_gain``), Heroic Rally
(``turn_start_hit_point_regain``), Thaumaturge and Magician
(``ability_check_bonus``), Slow Fall (reused ``action_economy`` plus
``fall_damage_reduction``), Dark One's Blessing (``kill_temporary_hit_points``),
the Orc's Relentless Endurance (``zero_hit_point_alternative``,
``uses_until_rest``) and the Ring of Feather Falling (``slowed_descent``).

The payloads are the twelve the recorded C24 candidate
(``review-15d-m1/candidate-c24/c24.json``) types, written out literally.
Covers the payload boundary, the intrinsic invariants, schema legality and
placement, on those payloads and on wrong versions of them.
"""

from __future__ import annotations

from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import (
    RecordKind,
    fact_from_payload,
    fact_invariant_violations,
    fact_payload,
    post_schema_3_violations,
)
from afterworlds.ingestion.mechanical.schema_lift import (
    SCHEMA_35_VERSION,
    SCHEMA_36_VERSION,
)
from afterworlds.ingestion.mechanical.validation import (
    feature_effect_placement_violations,
)

#: Remarkable Athlete (classes.md:4797): "Advantage on Initiative rolls and
#: Strength (Athletics) checks" -- the accepted ``advantage`` shape, twice.
ATHLETE_INITIATIVE: dict[str, Any] = {
    "family": "advantage",
    "roll": {"ability": None, "actor": "subject", "context": "initiative"},
    "state": "advantage",
}
ATHLETE_ATHLETICS: dict[str, Any] = {
    "family": "advantage",
    "roll": {
        "ability": "strength",
        "actor": "subject",
        "context": "ability_check",
        "skill": "athletics",
    },
    "state": "advantage",
}
#: Slow Fall (classes.md:5117): "You can take a Reaction when you fall".
SLOW_FALL_REACTION: dict[str, Any] = {"family": "action_economy", "cost": "reaction"}
#: Heroic Warrior (classes.md:4807): "During combat, you can give yourself Heroic
#: Inspiration whenever you start your turn without it."
HEROIC_WARRIOR: dict[str, Any] = {
    "family": "heroic_inspiration_turn_gain",
    "during_combat": True,
}
#: Heroic Rally (classes.md:4819): "regain Hit Points equal to 5 plus your
#: Constitution modifier if you are Bloodied and have at least 1 Hit Point."
HEROIC_RALLY: dict[str, Any] = {
    "family": "turn_start_hit_point_regain",
    "base": 5,
    "adds_modifier": "constitution",
    "while_bloodied": True,
    "minimum_hit_points": 1,
}
#: Thaumaturge (classes.md:2176): "a bonus to your Intelligence (Arcana or
#: Religion) checks. The bonus equals your Wisdom modifier (minimum of +1)."
THAUMATURGE: dict[str, Any] = {
    "family": "ability_check_bonus",
    "ability": "intelligence",
    "skills": ["arcana", "religion"],
    "modifier": "wisdom",
    "minimum": 1,
}
#: Magician (classes.md:3450): Intelligence (Arcana or Nature), same bonus.
MAGICIAN: dict[str, Any] = {**THAUMATURGE, "skills": ["arcana", "nature"]}
#: Slow Fall (classes.md:5117): "reduce any damage you take from the fall by an
#: amount equal to five times your Monk level".
SLOW_FALL: dict[str, Any] = {
    "family": "fall_damage_reduction",
    "reduced_by": {"class_record_key": "classes.monk", "times": 5},
}
#: Dark One's Blessing (classes.md:9682): Charisma modifier plus Warlock level
#: (minimum of 1), also when someone else drops an enemy within 10 feet.
DARK_ONES_BLESSING: dict[str, Any] = {
    "family": "kill_temporary_hit_points",
    "modifier": "charisma",
    "plus_level": {"class_record_key": "classes.warlock", "times": 1},
    "minimum": 1,
    "also_others_within_ft": 10,
}
#: Relentless Endurance (character-origins.md:323): "you can drop to 1 Hit Point
#: instead ... Once you use this trait, you can't do so again until you finish
#: a Long Rest."
RELENTLESS: dict[str, Any] = {"family": "zero_hit_point_alternative", "hit_points": 1}
RELENTLESS_USES: dict[str, Any] = {
    "family": "uses_until_rest",
    "uses": 1,
    "regained_on_finishing": ["long_rest"],
}
#: Ring of Feather Falling (magic-items.md:3568): "you descend 60 feet per round".
FEATHER_FALLING: dict[str, Any] = {"family": "slowed_descent", "feet_per_round": 60}

#: The nine schema-36-only payloads of the twelve C24 types.
ALL = [
    HEROIC_WARRIOR,
    HEROIC_RALLY,
    THAUMATURGE,
    MAGICIAN,
    SLOW_FALL,
    DARK_ONES_BLESSING,
    RELENTLESS,
    RELENTLESS_USES,
    FEATHER_FALLING,
]
IDS = [
    "heroic-warrior",
    "heroic-rally",
    "thaumaturge",
    "magician",
    "slow-fall",
    "dark-ones-blessing",
    "relentless",
    "relentless-uses",
    "feather-falling",
]


@pytest.mark.parametrize("payload", ALL, ids=IDS)
def test_each_payload_round_trips_and_is_schema_36_only(
    payload: dict[str, Any],
) -> None:
    fact = fact_from_payload(payload)
    assert fact_invariant_violations(fact) == ()
    assert fact_payload(fact) == payload
    assert post_schema_3_violations(fact, SCHEMA_36_VERSION) == []
    assert post_schema_3_violations(fact, SCHEMA_35_VERSION)


@pytest.mark.parametrize(
    "payload",
    [ATHLETE_INITIATIVE, ATHLETE_ATHLETICS, SLOW_FALL_REACTION],
    ids=["athlete-initiative", "athlete-athletics", "slow-fall-reaction"],
)
def test_the_reused_shapes_are_legal_under_both(payload: dict[str, Any]) -> None:
    fact = fact_from_payload(payload)
    assert fact_payload(fact) == payload
    assert post_schema_3_violations(fact, SCHEMA_35_VERSION) == []
    assert post_schema_3_violations(fact, SCHEMA_36_VERSION) == []


@pytest.mark.parametrize(
    "payload",
    [
        {**HEROIC_RALLY, "base": 0},
        {**HEROIC_RALLY, "minimum_hit_points": 0},
        {**THAUMATURGE, "skills": ["arcana", "insight"]},
        {**THAUMATURGE, "skills": ["religion", "arcana"]},
        {**THAUMATURGE, "skills": []},
        {**THAUMATURGE, "minimum": 0},
        {**SLOW_FALL, "reduced_by": {"class_record_key": "classes.monk", "times": 0}},
        {**DARK_ONES_BLESSING, "also_others_within_ft": 0},
        {**DARK_ONES_BLESSING, "minimum": 0},
        {**RELENTLESS, "hit_points": 0},
        {**RELENTLESS_USES, "uses": 0},
        {**RELENTLESS_USES, "regained_on_finishing": []},
        {**RELENTLESS_USES, "regained_on_finishing": ["long_rest", "short_rest"]},
        {**FEATHER_FALLING, "feet_per_round": 0},
    ],
    ids=[
        "rally-base-zero",
        "rally-minimum-zero",
        "skill-of-another-ability",
        "skills-reversed",
        "no-skills",
        "bonus-minimum-zero",
        "fall-times-zero",
        "within-zero",
        "temp-minimum-zero",
        "zero-hit-points",
        "zero-uses",
        "no-rest",
        "rests-reversed",
        "descent-zero",
    ],
)
def test_a_wrong_shape_is_refused(payload: dict[str, Any]) -> None:
    assert fact_invariant_violations(fact_from_payload(payload))


_CLASS_FEATURE = [
    HEROIC_WARRIOR,
    HEROIC_RALLY,
    THAUMATURGE,
    SLOW_FALL,
    DARK_ONES_BLESSING,
]


@pytest.mark.parametrize("payload", _CLASS_FEATURE, ids=lambda p: p["family"])
def test_class_feature_families_are_placed_once_on_a_class_feature(
    payload: dict[str, Any],
) -> None:
    fact = fact_from_payload(payload)
    name = payload["family"]
    assert not feature_effect_placement_violations(
        [fact], RecordKind.CLASS_FEATURE, name
    )
    assert feature_effect_placement_violations([fact], RecordKind.SPECIES, name)
    assert feature_effect_placement_violations(
        [fact, fact], RecordKind.CLASS_FEATURE, name
    )


@pytest.mark.parametrize("payload", [RELENTLESS, RELENTLESS_USES], ids=["alt", "uses"])
def test_the_orc_trait_families_belong_on_a_species(payload: dict[str, Any]) -> None:
    fact = fact_from_payload(payload)
    name = payload["family"]
    assert not feature_effect_placement_violations([fact], RecordKind.SPECIES, name)
    assert feature_effect_placement_violations([fact], RecordKind.GENERAL_RULE, name)


def test_slowed_descent_is_placed_once_on_a_magic_item() -> None:
    ring = fact_from_payload(FEATHER_FALLING)
    assert not feature_effect_placement_violations(
        [ring], RecordKind.MAGIC_ITEM, "ring"
    )
    assert feature_effect_placement_violations([ring], RecordKind.CLASS_FEATURE, "ring")
    assert feature_effect_placement_violations(
        [ring, ring], RecordKind.MAGIC_ITEM, "ring"
    )
