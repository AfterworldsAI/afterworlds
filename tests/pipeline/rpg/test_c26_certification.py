"""CRD Issue 15d (#231) M1 combat styles: certification on the recorded,
selected C26 (``review-15d-m1/m1-c26-cert/``).

``end_turn`` executes Loathsome Limbs, so it governs what that reads; the
three routes that settle Magic Resistance govern the Magical Effect rule;
every operation already governs Exhaustion's D20 Test reduction (a condition
record); and no shared set governs a component the C26 candidate types, so
C26's data moves no pin (its readers certify those records per subject)."""

from __future__ import annotations

import pytest

from afterworlds.pipeline.rpg.capability import (
    AWARD_RULES,
    FALL_RULES,
    MANIFEST,
    AdjudicationRefusal,
    CapabilityStatus,
    Operation,
    RefusalKind,
    _governing,
    certify,
    fall_governing,
)
from tests.pipeline.rpg.test_bounded_checks import _with_component
from tests.services.dnd5e_state.builders import real_index

#: What ``end_turn`` reads for Loathsome Limbs (``troll_limbs``): the Bloodied
#: predicate, the severed limb's printed Hit Points, the order it joins.
LIMBS_READ = (
    ("glossary.bloodied", "bloodied"),
    ("monsters.parts_of_a_stat_block", "hit_points"),
    ("play.combat", "initiative_order"),
    ("play.damage_and_healing", "bloodied"),
    ("play.damage_and_healing", "hit_points"),
    ("play.damage_and_healing", "temporary_hit_points"),
)
EXHAUSTION_D20 = ("glossary.exhaustion", "d20_tests_affected")
#: The rule Magic Resistance turns on (``rules-glossary.md``:1062), and the
#: routes that classify the forcing effect (``saves.prepare``'s ``magical``).
MAGICAL_EFFECT = ("glossary.magical_effect", "magical_effect")
CLASSIFYING = (
    Operation.WEAPON_ATTACK,
    Operation.CREATURE_ATTACK,
    Operation.CREATURE_SAVE_EFFECT,
    # #231 M2: a Breath Weapon's save is "magical energy", so a target's
    # Magic Resistance reads the same rule (species_traits, hero lane).
    Operation.BREATH_WEAPON,
)
#: The 15 components the C26 candidate types
#: (``review-15d-m1/native-c26/reports/c26-delta.json``).
C26_COMPONENTS = (
    ("classes.fighter.champion.additional_fighting_style", "additional_fighting_style"),
    ("classes.fighter.fighting_style", "fighting_style"),
    ("classes.paladin.fighting_style", "blessed_warrior"),
    ("classes.paladin.fighting_style", "fighting_style"),
    ("classes.ranger.fighting_style", "druidic_warrior"),
    ("classes.ranger.fighting_style", "fighting_style"),
    ("feats.archery", "archery"),
    ("feats.archery", "category"),
    ("feats.defense", "category"),
    ("feats.defense", "defense"),
    ("feats.great_weapon_fighting", "category"),
    ("feats.great_weapon_fighting", "great_weapon_fighting"),
    ("feats.two_weapon_fighting", "category"),
    ("feats.two_weapon_fighting", "two_weapon_fighting"),
    ("monsters.troll.troll", "traits"),
)
PINNED = [
    op for op, cap in MANIFEST.items() if cap.status is CapabilityStatus.EXECUTABLE
]


def test_end_turn_governs_what_loathsome_limbs_reads() -> None:
    index = real_index()
    assert set(LIMBS_READ) <= set(_governing(index, Operation.END_TURN))
    # Its own set: the turn procedure the turn start and death save share
    # gains none of the limb's creation or placement.
    for operation in (Operation.BEGIN_TURN, Operation.DEATH_SAVING_THROW):
        governed = set(_governing(index, operation))
        assert ("monsters.parts_of_a_stat_block", "hit_points") not in governed
        assert ("play.combat", "initiative_order") not in governed


@pytest.mark.parametrize("component", LIMBS_READ, ids="/".join)
def test_an_override_of_a_limbs_rule_refuses_end_turn(
    component: tuple[str, str],
) -> None:
    changed = _with_component(
        real_index(), *component, supplied_by_override_id="house-rule"
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        certify(Operation.END_TURN, changed)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION


def test_an_unrelated_override_leaves_end_turn_certified() -> None:
    changed = _with_component(
        real_index(),
        "glossary.climbing",
        "difficult_climb",
        supplied_by_override_id="house-rule",
    )
    certificate = certify(Operation.END_TURN, changed)
    assert certificate.fingerprint == MANIFEST[Operation.END_TURN].fingerprint


def test_every_d20_route_governs_exhaustions_reduction() -> None:
    """Every operation (and a damaging fall's save) governs the condition
    records, so Exhaustion's typed reduction is pinned wherever it applies."""
    index = real_index()
    assert index.component(*EXHAUSTION_D20) is not None
    for operation in PINNED:
        assert EXHAUSTION_D20 in set(_governing(index, operation)), operation
    assert EXHAUSTION_D20 in set(fall_governing(index, "fall_damage"))


def test_an_override_of_exhaustions_reduction_refuses_a_check() -> None:
    changed = _with_component(
        real_index(), *EXHAUSTION_D20, supplied_by_override_id="house-rule"
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        certify(Operation.FIXED_DC_CHECK, changed)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION


def test_the_routes_settling_magic_resistance_govern_the_magical_effect_rule() -> None:
    index = real_index()
    for operation in PINNED:
        governed = MAGICAL_EFFECT in set(_governing(index, operation))
        assert governed is (operation in CLASSIFYING), operation


def test_an_override_of_the_magical_effect_rule_refuses_only_its_routes() -> None:
    changed = _with_component(
        real_index(), *MAGICAL_EFFECT, supplied_by_override_id="house-rule"
    )
    for operation in CLASSIFYING:
        with pytest.raises(AdjudicationRefusal) as caught:
            certify(operation, changed)
        assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION
    for operation in (Operation.FIXED_DC_CHECK, Operation.END_TURN):
        assert certify(operation, changed).fingerprint == (
            MANIFEST[operation].fingerprint
        )


def test_no_shared_set_governs_a_component_c26_types() -> None:
    """C26's facts are on per-subject feat, class feature and creature
    records, certified per read: selecting it moves no pin."""
    index = real_index()
    for record, component in C26_COMPONENTS:
        assert index.component(record, component) is not None
    c26 = set(C26_COMPONENTS)
    for operation in PINNED:
        assert not set(_governing(index, operation)) & c26, operation
    for rules in FALL_RULES:
        assert not set(fall_governing(index, rules)) & c26, rules
    assert not set(AWARD_RULES) & c26
