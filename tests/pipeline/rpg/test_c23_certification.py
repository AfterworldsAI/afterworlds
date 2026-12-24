"""#231 M1 (CRD Issue 15d): what C23's readers certify.

Shared rules are governing components, in the fingerprint of every operation
that reads them: Heroic Inspiration's reroll and the one-die limit (every
operation: the reroll follows a holder's die in the shared dice path), and
the Unarmed Strike and the Reaction a Retaliation's ``weapon_attack`` reads.
A change, a removed fact or a removed component refuses before any die; a
rule an operation does not read leaves it certified.

Per-subject grants (Gift of the Depths' Swim Speed, Halfling Luck,
Berserker Retaliation) are certified per read. A removed one leaves nothing
to certify, so its reader compares against the baseline (Gift) or a
code-owned contributor hold refuses instead (Luck, Retaliation); a subject
that does not hold it plays.
"""

from __future__ import annotations

import dataclasses
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import AbilityScore, DamageType
from afterworlds.pipeline.rpg import damage, rerolls, retaliation, saves, spatial_turn
from afterworlds.pipeline.rpg.capability import (
    MANIFEST,
    AdjudicationRefusal,
    Operation,
    RefusalKind,
    _governing,
    certify,
)
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from tests.pipeline.rpg.test_bounded_checks import _with_component
from tests.pipeline.rpg.test_c22_grant_certification import _MARKED, _held, _stripped
from tests.pipeline.rpg.test_c22_grant_runtime import _sheet
from tests.pipeline.rpg.test_certification import EXECUTABLE
from tests.rpg_characters import srd_character
from tests.services.dnd5e_state.builders import real_index

REROLL_RULES = (("play.d20_tests", "heroic_inspiration"), ("play.d20_tests", "rerolls"))
UNARMED = tuple(
    ("glossary.unarmed_strike", k)
    for k in ("definition", "effect_choice", "damage_option")
)
REACTION = ("glossary.reaction", "reaction")
_CHANGES = pytest.mark.parametrize(
    "change",
    [{"supplied_by_override_id": "house-rule"}, {"facts": ()}],
    ids=["override", "facts-removed"],
)


def _refused(operation: Operation, index: AuthorityIndex, kind: RefusalKind) -> None:
    with pytest.raises(AdjudicationRefusal) as caught:
        certify(operation, index)
    assert caught.value.kind is kind, operation


def _certified(operation: Operation, index: AuthorityIndex) -> None:
    assert certify(operation, index).fingerprint == MANIFEST[operation].fingerprint


def _without(index: AuthorityIndex, record: str, key: str) -> AuthorityIndex:
    found = index.records[record]
    gone = dataclasses.replace(
        found, components=tuple(c for c in found.components if c.semantic_key != key)
    )
    return dataclasses.replace(index, records={**index.records, record: gone})


# Heroic Inspiration and the one-die limit: every operation.


def test_every_operation_governs_the_reroll_rules() -> None:
    index = real_index()
    for operation, capability in MANIFEST.items():
        if capability.fingerprint:
            assert set(REROLL_RULES) <= set(_governing(index, operation)), operation


@_CHANGES
@pytest.mark.parametrize("rule", REROLL_RULES, ids=lambda r: r[1])
def test_a_changed_reroll_rule_refuses_every_operation(
    rule: tuple[str, str], change: dict[str, Any]
) -> None:
    changed = _with_component(real_index(), *rule, **change)
    for operation in EXECUTABLE:
        _refused(operation, changed, RefusalKind.INCOMPATIBLE_CERTIFICATION)


@pytest.mark.parametrize("rule", REROLL_RULES, ids=lambda r: r[1])
def test_without_a_reroll_rule_every_operation_is_missing_authority(
    rule: tuple[str, str],
) -> None:
    stripped = _without(real_index(), *rule)
    for operation in EXECUTABLE:
        _refused(operation, stripped, RefusalKind.MISSING_AUTHORITY)


def test_another_d20_tests_rule_leaves_the_operations_that_do_not_read_it() -> None:
    """Only One Heroic Inspiration is the rest's alone (S1's contest component
    on the same record: ``test_the_contest_certifies_only_with_the_s1_supplement``)."""
    changed = _with_component(
        real_index(), "play.d20_tests", "only_one_heroic_inspiration", facts=()
    )
    _refused(Operation.REST, changed, RefusalKind.INCOMPATIBLE_CERTIFICATION)
    _certified(Operation.FIXED_DC_CHECK, changed)


@pytest.mark.parametrize("how", ["suppressed", "replaced"])
def test_heroic_inspiration_an_override_removed_refuses_its_holder(how: str) -> None:
    """The reroll is read wherever a holder's die is drawn, a fall's die too,
    which no certified operation's fingerprint covers: an override that
    suppressed it, or replaced it without its reroll, refuses the holder
    rather than dropping the reroll. A character holding none never reads it."""
    holder = _sheet("classes.wizard", 3, species="human", heroic_inspiration=True)
    found = rerolls.holder_of(holder)
    assert found is not None and found.heroic is not None
    index = holder.index
    assert index is not None
    changed = (
        _without(index, *REROLL_RULES[0])
        if how == "suppressed"
        else _with_component(
            index, *REROLL_RULES[0], facts=(), supplied_by_override_id="house-rule"
        )
    )
    changed = dataclasses.replace(changed, overridden=frozenset({"play.d20_tests"}))
    with pytest.raises(AdjudicationRefusal) as caught:
        rerolls.holder_of(dataclasses.replace(holder, index=changed))
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION
    other = _sheet("classes.wizard", 3, species="human", heroic_inspiration=False)
    assert rerolls.holder_of(dataclasses.replace(other, index=changed)) is None


# A Retaliation's weapon_attack: the Unarmed Strike and the Reaction.


def test_the_weapon_attack_governs_what_a_retaliation_reads() -> None:
    index = real_index()
    assert {*UNARMED, REACTION} <= set(_governing(index, Operation.WEAPON_ATTACK))
    # The trigger reads the Reaction after either damaging operation.
    for operation in (Operation.CREATURE_ATTACK, Operation.CREATURE_SAVE_EFFECT):
        governing = set(_governing(index, operation))
        assert REACTION in governing and not set(UNARMED) & governing


@_CHANGES
@pytest.mark.parametrize("rule", UNARMED, ids=lambda r: r[1])
def test_a_changed_unarmed_strike_refuses_the_weapon_attack_only(
    rule: tuple[str, str], change: dict[str, Any]
) -> None:
    changed = _with_component(real_index(), *rule, **change)
    _refused(Operation.WEAPON_ATTACK, changed, RefusalKind.INCOMPATIBLE_CERTIFICATION)
    _certified(Operation.CREATURE_ATTACK, changed)
    _refused(
        Operation.WEAPON_ATTACK,
        _without(real_index(), *rule),
        RefusalKind.MISSING_AUTHORITY,
    )


def test_the_unexecuted_grapple_option_governs_nothing() -> None:
    """Grapple and Shove are held by ``attacks._unarmed`` before any read."""
    changed = _with_component(
        real_index(), "glossary.unarmed_strike", "grapple_option", facts=()
    )
    _certified(Operation.WEAPON_ATTACK, changed)


def test_a_changed_reaction_rule_refuses_what_answers_damage() -> None:
    changed = _with_component(real_index(), *REACTION, supplied_by_override_id="x")
    for operation in (
        Operation.WEAPON_ATTACK,
        Operation.CREATURE_ATTACK,
        Operation.CREATURE_SAVE_EFFECT,
    ):
        _refused(operation, changed, RefusalKind.INCOMPATIBLE_CERTIFICATION)
    # A check now governs it (Burst of Ingenuity, #231 M1, -20:
    # test_m1_reactcert_certification); a death save still does not.
    _certified(Operation.DEATH_SAVING_THROW, changed)


# Per-subject grants removed by an override, or with no trace.

GIFT = "classes.warlock.eldritch_invocation_options.gift_of_the_depths"
HALFLING = "character_origins.halfling"
BERSERKER = "classes.barbarian.path_of_the_berserker"


@_MARKED
def test_a_removed_gift_swim_holds_the_move_of_its_holder_only(marked: bool) -> None:
    from tests.pipeline.rpg.test_gift_of_the_depths import _warlock

    holder = srd_character(_warlock(5, GIFT), index=real_index())
    assert _held(holder) is None
    assert spatial_turn.price_character(holder)[0].swim_ft == 30  # type: ignore[index]
    stripped = _stripped(holder, GIFT, "speed_grant", marked=marked)
    assert _held(stripped) == spatial_turn.SPEED_OVERRIDDEN
    other = srd_character(_warlock(5), index=real_index())
    assert _held(_stripped(other, GIFT, "speed_grant", marked=marked)) is None


@_MARKED
def test_a_removed_luck_refuses_through_its_contributor_hold(marked: bool) -> None:
    halfling = _sheet("classes.wizard", 3, species="halfling")
    saves.prepare(halfling, AbilityScore.DEXTERITY, 12, "test")  # the reroll's
    stripped = _stripped(halfling, HALFLING, "die_reroll", marked=marked)
    with pytest.raises(AdjudicationRefusal) as caught:
        saves.prepare(stripped, AbilityScore.DEXTERITY, 12, "test")
    assert f"{HALFLING}/luck" in caught.value.detail
    human = _sheet("classes.wizard", 3, species="human")
    saves.prepare(
        dataclasses.replace(human, index=stripped.index),
        AbilityScore.DEXTERITY,
        12,
        "test",
    )


@_MARKED
def test_a_removed_retaliation_holds_the_damage_it_could_answer(marked: bool) -> None:
    berserker = _sheet("classes.barbarian", 10, sub=BERSERKER, species="human")
    assert retaliation.typed(berserker.index)
    damage.preflight(
        berserker, DamageType.SLASHING, within_5_feet=True, retaliation=True
    )
    stripped = _stripped(
        berserker, retaliation.RETALIATION, "damage_triggered_attack", marked=marked
    )
    assert not retaliation.typed(stripped.index)
    with pytest.raises(AdjudicationRefusal) as caught:
        damage.preflight(stripped, DamageType.SLASHING, within_5_feet=True)
    assert retaliation.RETALIATION in caught.value.detail
    # Below Berserker 10 Retaliation is not held: the same binding plays.
    novice = _sheet("classes.barbarian", 9, sub=BERSERKER, species="human")
    damage.preflight(
        dataclasses.replace(novice, index=stripped.index),
        DamageType.SLASHING,
        within_5_feet=True,
    )
