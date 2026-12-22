"""#231 M1 (CRD Issue 15d): what C24's readers certify.

C24 types its 12 facts on nine per-subject records, none in a shared
governing set: each reader certifies its record per read
(``certify_template``), and an override of one refuses that reader (the
feature tests: ``test_champion_c24``, ``test_falls_c24``,
``test_relentless_endurance_c24``, ``test_fiend_c24``,
``test_order_check_bonus``).

The shared rules two of them execute are governing components of the
operation that executes them, moved with the code on every successor alike:
Heroic Rally's Bloodied predicate and Hit Point ceiling (``begin_turn``) and
Dark One's Blessing's no-stacking of Temporary Hit Points (``weapon_attack``;
since the M1 protections also ``creature_attack`` and
``creature_save_effect``, which grant it to a bystander holder). A change
refuses that operation before any die, a removed component is missing
authority, and an operation that does not read the rule stays certified.
"""

from __future__ import annotations

from typing import Any

import pytest

from afterworlds.pipeline.rpg.capability import (
    MANIFEST,
    AdjudicationRefusal,
    Operation,
    RefusalKind,
    _governing,
    certify,
    certify_template,
)
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from tests.pipeline.rpg.test_bounded_checks import _with_component
from tests.pipeline.rpg.test_c23_certification import _without
from tests.services.dnd5e_state.builders import real_index

_DAMAGE = "play.damage_and_healing"
#: The nine records C24 types (``review-15d-m1/candidate-c24``).
C24_RECORDS = (
    "character_origins.orc",
    "classes.cleric.divine_order",
    "classes.druid.primal_order",
    "classes.fighter.champion.heroic_warrior",
    "classes.fighter.champion.remarkable_athlete",
    "classes.fighter.champion.survivor",
    "classes.monk.slow_fall",
    "classes.warlock.fiend_patron.dark_ones_blessing",
    "magic_items.ring_of_feather_falling",
)
#: The nine components those facts sit on.
C24_COMPONENTS = (
    ("character_origins.orc", "relentless_endurance"),
    ("classes.cleric.divine_order", "thaumaturge"),
    ("classes.druid.primal_order", "magician"),
    ("classes.fighter.champion.heroic_warrior", "heroic_warrior"),
    ("classes.fighter.champion.remarkable_athlete", "remarkable_athlete"),
    ("classes.fighter.champion.survivor", "heroic_rally"),
    ("classes.monk.slow_fall", "slow_fall"),
    ("classes.warlock.fiend_patron.dark_ones_blessing", "dark_ones_blessing"),
    ("magic_items.ring_of_feather_falling", "ring_of_feather_falling"),
)
BLOODIED = (
    ("glossary.bloodied", "bloodied"),
    (_DAMAGE, "bloodied"),
    (_DAMAGE, "hit_points"),
    (_DAMAGE, "temporary_hit_points"),
)
CEILING = (_DAMAGE, "receiving_healing")
NO_STACKING = (_DAMAGE, "no_stacking_temporary")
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


def test_no_operation_governs_a_component_c24_types() -> None:
    """C24's data is per-subject only: no shared set moved with it. (The Orc's
    ``creature_type``, another component of a C24 record, is governed and
    unchanged.)"""
    assert {record for record, _ in C24_COMPONENTS} == set(C24_RECORDS)
    index = real_index()
    for operation, capability in MANIFEST.items():
        if capability.fingerprint:
            governed = set(_governing(index, operation))
            assert not governed & set(C24_COMPONENTS), operation


@pytest.mark.parametrize("record, component", C24_COMPONENTS)
def test_an_override_of_a_c24_component_refuses_its_reader(
    record: str, component: str
) -> None:
    """Each reader certifies its record per read; on recorded C24 that
    certifies, and an override of the typed component refuses it."""
    assert certify_template(real_index(), record)
    changed = _with_component(
        real_index(), record, component, supplied_by_override_id="house-rule"
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        certify_template(changed, record)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION


# Heroic Rally at begin_turn: the Bloodied predicate and the Hit Point ceiling.


def test_the_turn_start_governs_what_heroic_rally_reads() -> None:
    index = real_index()
    assert {*BLOODIED, CEILING} <= set(_governing(index, Operation.BEGIN_TURN))
    # end_turn shares the turn procedure but heals no one. Since #231 M1
    # combat styles it reads Bloodied for Loathsome Limbs (test_c26_
    # certification); the death save still reads neither.
    for operation in (Operation.END_TURN, Operation.DEATH_SAVING_THROW):
        assert CEILING not in set(_governing(index, operation)), operation
    assert BLOODIED[0] not in set(_governing(index, Operation.DEATH_SAVING_THROW))


@_CHANGES
def test_a_changed_ceiling_refuses_the_turn_start_only(change: dict[str, Any]) -> None:
    changed = _with_component(real_index(), *CEILING, **change)
    _refused(Operation.BEGIN_TURN, changed, RefusalKind.INCOMPATIBLE_CERTIFICATION)
    for operation in (Operation.END_TURN, Operation.WEAPON_ATTACK, Operation.REST):
        _certified(operation, changed)


def test_the_turn_start_without_the_ceiling_is_missing_authority() -> None:
    _refused(
        Operation.BEGIN_TURN,
        _without(real_index(), *CEILING),
        RefusalKind.MISSING_AUTHORITY,
    )


def test_a_changed_bloodied_rule_refuses_the_turn_start() -> None:
    # Prose-bound (no facts to remove): an override is the change.
    changed = _with_component(
        real_index(), *BLOODIED[0], supplied_by_override_id="house-rule"
    )
    _refused(Operation.BEGIN_TURN, changed, RefusalKind.INCOMPATIBLE_CERTIFICATION)
    # Loathsome Limbs reads it at any turn's end (#231 M1 combat styles); a
    # death save reads no Bloodied rule.
    _refused(Operation.END_TURN, changed, RefusalKind.INCOMPATIBLE_CERTIFICATION)
    _certified(Operation.DEATH_SAVING_THROW, changed)


# Dark One's Blessing: Temporary Hit Points don't stack. The holder's own drop
# is a weapon_attack; since the M1 protections a bystander holder named within
# 10 feet also gains on a creature attack or save effect (fiend.bystander_gains).
_GRANTING = (
    Operation.WEAPON_ATTACK,
    Operation.CREATURE_ATTACK,
    Operation.CREATURE_SAVE_EFFECT,
)
#: Operations that grant no Blessing (no drop by damage): certified controls.
_NOT_GRANTING = (Operation.BEGIN_TURN, Operation.END_TURN, Operation.REST)


def test_every_route_granting_the_blessing_governs_the_no_stacking_rule() -> None:
    index = real_index()
    for operation in _GRANTING:
        assert NO_STACKING in set(_governing(index, operation)), operation
    for operation in _NOT_GRANTING:
        assert NO_STACKING not in set(_governing(index, operation)), operation


def test_a_changed_no_stacking_rule_refuses_every_granting_route() -> None:
    # Prose-bound in C23 and C24 (no facts to remove): an override is the change.
    changed = _with_component(
        real_index(), *NO_STACKING, supplied_by_override_id="house-rule"
    )
    for operation in _GRANTING:
        _refused(operation, changed, RefusalKind.INCOMPATIBLE_CERTIFICATION)
    for operation in _NOT_GRANTING:
        _certified(operation, changed)


def test_a_granting_route_without_the_no_stacking_rule_is_missing_authority() -> None:
    removed = _without(real_index(), *NO_STACKING)
    for operation in _GRANTING:
        _refused(operation, removed, RefusalKind.MISSING_AUTHORITY)
    _certified(Operation.BEGIN_TURN, removed)
