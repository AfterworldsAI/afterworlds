"""Schema 38 families (CRD Issue 15d, recorded C26).

C26 records the four Fighting Style feats, the features that grant one, the
Paladin's and Ranger's cantrip options and the Troll's Loathsome Limbs, as
these families:

- ``fighting_style_feat``: each style feat's category;
- ``weapon_attack_roll_bonus``: Archery;
- ``armored_armor_class_bonus``: Defense;
- ``damage_die_floor``: Great Weapon Fighting;
- ``extra_attack_ability_damage``: Two-Weapon Fighting;
- ``fighting_style_feat_choice``: Fighting Style (Fighter, Paladin, Ranger)
  and the Champion's Additional Fighting Style;
- ``fighting_style_cantrip_option``: Blessed Warrior and Druidic Warrior;
- ``creature_limb_severance``: the Troll's Loathsome Limbs.

The payloads are those the recorded C26 candidate
(``review-15d-m1/native-c26/candidate/c26.json``) types, written out
literally. The tests cover the payload boundary, the intrinsic invariants,
schema legality and placement, on those payloads and on wrong versions of
them. The relational rules (``instead_of``, ``of``, ``becomes``) need a whole
release; the native C26 packet's malformed variants cover them.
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
    SCHEMA_37_VERSION,
    SCHEMA_38_VERSION,
)
from afterworlds.ingestion.mechanical.validation import (
    feature_effect_placement_violations,
)

#: feats.md:87 (and :93, :99, :105): "Fighting Style Feat".
CATEGORY: dict[str, Any] = {"family": "fighting_style_feat"}
#: Archery (feats.md:89): "+2 bonus to attack rolls you make with Ranged weapons".
ARCHERY: dict[str, Any] = {
    "family": "weapon_attack_roll_bonus",
    "bonus": 2,
    "range_class": "ranged",
}
#: Defense (feats.md:95): "While you're wearing Light, Medium, or Heavy armor,
#: you gain a +1 bonus to Armor Class."
DEFENSE: dict[str, Any] = {
    "family": "armored_armor_class_bonus",
    "bonus": 1,
    "while_wearing": ["light", "medium", "heavy"],
}
#: Great Weapon Fighting (feats.md:101): "a Melee weapon that you are holding
#: with two hands, you can treat any 1 or 2 on a damage die as a 3. The weapon
#: must have the Two-Handed or Versatile property".
GREAT_WEAPON_FIGHTING: dict[str, Any] = {
    "family": "damage_die_floor",
    "faces_at_most": 2,
    "treated_as": 3,
    "range_class": "melee",
    "held_with_two_hands": True,
    "weapon_properties_any_of": ["two_handed", "versatile"],
    "optional": True,
}
#: Two-Weapon Fighting (feats.md:107): the Light property's extra attack adds
#: the ability modifier to its damage.
TWO_WEAPON_FIGHTING: dict[str, Any] = {
    "family": "extra_attack_ability_damage",
    "of": {"component_key": "light", "record_key": "equipment.weapons.light"},
}
#: Fighter Fighting Style (classes.md:4715, :4717): one feat, replaceable
#: whenever the Fighter gains a level.
FIGHTER_STYLE: dict[str, Any] = {
    "family": "fighting_style_feat_choice",
    "count": 1,
    "gain_levels": {"entitlement_key": "classes.fighter.fighting_style"},
    "replaceable_on_class_level_gain": True,
}
#: Paladin Fighting Style (classes.md:5578), not replaceable.
PALADIN_STYLE: dict[str, Any] = {
    **FIGHTER_STYLE,
    "gain_levels": {"entitlement_key": "classes.paladin.fighting_style"},
    "replaceable_on_class_level_gain": False,
}
#: Ranger Fighting Style (classes.md:6362), not replaceable.
RANGER_STYLE: dict[str, Any] = {
    **PALADIN_STYLE,
    "gain_levels": {"entitlement_key": "classes.ranger.fighting_style"},
}
#: Champion Additional Fighting Style (classes.md:4803), not replaceable.
CHAMPION_STYLE: dict[str, Any] = {
    **PALADIN_STYLE,
    "gain_levels": {
        "entitlement_key": "classes.fighter.champion.additional_fighting_style"
    },
}
#: Blessed Warrior (classes.md:5580): two Cleric cantrips, Paladin spells with
#: Charisma, one replaceable on each Paladin level.
BLESSED_WARRIOR: dict[str, Any] = {
    "family": "fighting_style_cantrip_option",
    "instead_of": {
        "component_key": "fighting_style",
        "record_key": "classes.paladin.fighting_style",
    },
    "cantrips": 2,
    "spell_list_of": "classes.cleric",
    "counts_as_spells_of": "classes.paladin",
    "spellcasting_ability": "charisma",
    "replace_one_on_class_level_gain": True,
}
#: Druidic Warrior (classes.md:6364): two Druid cantrips, Ranger spells with
#: Wisdom.
DRUIDIC_WARRIOR: dict[str, Any] = {
    **BLESSED_WARRIOR,
    "instead_of": {
        "component_key": "fighting_style",
        "record_key": "classes.ranger.fighting_style",
    },
    "spell_list_of": "classes.druid",
    "counts_as_spells_of": "classes.ranger",
    "spellcasting_ability": "wisdom",
}
#: Loathsome Limbs (monsters-A-Z.md:17246).
LOATHSOME_LIMBS: dict[str, Any] = {
    "family": "creature_limb_severance",
    "entry": "Loathsome Limbs",
    "section": "trait",
    "at": "end_of_turn",
    "on_any_turn": True,
    "requires_bloodied": True,
    "damage_type": "slashing",
    "minimum_damage_during_turn": 15,
    "limbs_per_trigger": 1,
    "becomes": "monsters.troll.troll_limb",
    "placed_in_source_space": True,
    "exhaustion_levels_per_missing_limb": 1,
    "regrows_on_next_hit_point_regain": True,
}

#: The schema-38-only payloads C26 types (one per distinct payload).
ALL = [
    CATEGORY,
    ARCHERY,
    DEFENSE,
    GREAT_WEAPON_FIGHTING,
    TWO_WEAPON_FIGHTING,
    FIGHTER_STYLE,
    PALADIN_STYLE,
    RANGER_STYLE,
    CHAMPION_STYLE,
    BLESSED_WARRIOR,
    DRUIDIC_WARRIOR,
    LOATHSOME_LIMBS,
]
IDS = [
    "category",
    "archery",
    "defense",
    "great-weapon-fighting",
    "two-weapon-fighting",
    "fighter-style",
    "paladin-style",
    "ranger-style",
    "champion-style",
    "blessed-warrior",
    "druidic-warrior",
    "loathsome-limbs",
]
FEAT_FAMILIES = [CATEGORY, ARCHERY, DEFENSE, GREAT_WEAPON_FIGHTING, TWO_WEAPON_FIGHTING]
FEATURE_FAMILIES = [FIGHTER_STYLE, BLESSED_WARRIOR]


@pytest.mark.parametrize("payload", ALL, ids=IDS)
def test_each_payload_round_trips_and_is_schema_38_only(
    payload: dict[str, Any],
) -> None:
    fact = fact_from_payload(payload)
    assert fact_invariant_violations(fact) == ()
    assert fact_payload(fact) == payload
    assert post_schema_3_violations(fact, SCHEMA_38_VERSION) == []
    assert post_schema_3_violations(fact, SCHEMA_37_VERSION)


@pytest.mark.parametrize(
    "payload",
    [
        {**ARCHERY, "bonus": 0},
        {**DEFENSE, "bonus": 0},
        {**DEFENSE, "while_wearing": []},
        {**DEFENSE, "while_wearing": ["heavy", "medium", "light"]},
        {**GREAT_WEAPON_FIGHTING, "faces_at_most": 0},
        {**GREAT_WEAPON_FIGHTING, "treated_as": 2},
        {
            **GREAT_WEAPON_FIGHTING,
            "weapon_properties_any_of": ["versatile", "two_handed"],
        },
        {**FIGHTER_STYLE, "count": 0},
        {**BLESSED_WARRIOR, "cantrips": 0},
        {**LOATHSOME_LIMBS, "minimum_damage_during_turn": 0},
        {**LOATHSOME_LIMBS, "limbs_per_trigger": 0},
        {**LOATHSOME_LIMBS, "exhaustion_levels_per_missing_limb": 0},
    ],
    ids=[
        "archery-zero",
        "defense-zero",
        "defense-no-armor",
        "defense-armor-reversed",
        "gwf-zero-faces",
        "gwf-two-as-two",
        "gwf-properties-reversed",
        "choice-zero",
        "option-zero-cantrips",
        "limbs-zero-threshold",
        "limbs-zero-limbs",
        "limbs-zero-exhaustion",
    ],
)
def test_a_wrong_shape_is_refused(payload: dict[str, Any]) -> None:
    assert fact_invariant_violations(fact_from_payload(payload))


@pytest.mark.parametrize(
    "payload",
    [{**CATEGORY, "style": "archery"}, {**ARCHERY, "range": "ranged"}],
    ids=["category-field", "archery-field"],
)
def test_an_unknown_field_is_refused_at_the_payload_boundary(
    payload: dict[str, Any],
) -> None:
    with pytest.raises(ValueError):
        fact_from_payload(payload)


@pytest.mark.parametrize("payload", FEAT_FAMILIES, ids=IDS[: len(FEAT_FAMILIES)])
def test_a_feat_family_is_placed_once_on_a_feat(payload: dict[str, Any]) -> None:
    fact = fact_from_payload(payload)
    name = payload["family"]
    assert not feature_effect_placement_violations([fact], RecordKind.FEAT, name)
    for kind in (
        RecordKind.CLASS_FEATURE,
        RecordKind.GENERAL_RULE,
        RecordKind.CREATURE,
    ):
        assert feature_effect_placement_violations([fact], kind, name), kind
    assert feature_effect_placement_violations([fact, fact], RecordKind.FEAT, name)


@pytest.mark.parametrize("payload", FEATURE_FAMILIES, ids=["choice", "option"])
def test_a_feature_family_is_placed_once_on_a_class_feature(
    payload: dict[str, Any],
) -> None:
    fact = fact_from_payload(payload)
    name = payload["family"]
    assert not feature_effect_placement_violations(
        [fact], RecordKind.CLASS_FEATURE, name
    )
    for kind in (RecordKind.FEAT, RecordKind.GENERAL_RULE):
        assert feature_effect_placement_violations([fact], kind, name), kind
    assert feature_effect_placement_violations(
        [fact, fact], RecordKind.CLASS_FEATURE, name
    )


def test_loathsome_limbs_is_placed_once_on_a_creature() -> None:
    limbs = fact_from_payload(LOATHSOME_LIMBS)
    assert not feature_effect_placement_violations(
        [limbs], RecordKind.CREATURE, "limbs"
    )
    assert feature_effect_placement_violations(
        [limbs], RecordKind.CLASS_FEATURE, "limbs"
    )
    assert feature_effect_placement_violations(
        [limbs, limbs], RecordKind.CREATURE, "limbs"
    )
