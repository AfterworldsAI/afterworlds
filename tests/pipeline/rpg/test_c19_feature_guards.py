"""CRD Issue 15d (#231): the C19 feature guards are per subject.

The recorded C19 types Barbarian Unarmored Defense, Rage's combat benefits,
Trance and Resourceful on subject-specific records. No operation's shared
governing set (its pinned fingerprint) includes them. Each read certifies
the record for the subject that holds it (``capability.certify_template``):
``defense._character_ac`` for Unarmored Defense, ``rage.terms`` for Rage, and
``rest`` for the species records. An override on one of these records
refuses that record's holder before any die. It never blocks a character
who does not hold it: there is no whole-class switch.

Marking a record in ``overridden`` is how ``AuthorityIndex.from_authority``
marks any applied override (``test_rage.py`` uses the same in-memory probe).
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any

import pytest

from afterworlds.pipeline.rpg import attacks, defense, rage
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from tests.pipeline.rpg.test_creature_attacks import _bite
from tests.pipeline.rpg.test_rage import _rages, selected_index
from tests.pipeline.rpg.test_rage_combat import (
    CLUB,
    SCALE,
    _attack,
    _Dice,
    _raging,
    _scored,
    _turn_of,
)
from tests.pipeline.rpg.test_rest import (
    HUMAN,
    _barb,
    _long_finish,
    _refused,
    _run,
    _species,
    _start,
)
from tests.pipeline.rpg.test_weapon_attacks import _creature, _fighter

RAGE, UNARMORED = rage.RAGE, defense.BARBARIAN_UNARMORED
ELF = "character_origins.elf"


def _marked(*keys: str) -> AuthorityIndex:
    return dataclasses.replace(selected_index(), overridden=frozenset(keys))


def _bitten(target: Any, dice: _Dice) -> dict[str, Any]:
    wolf = _creature(hp=40)
    record = D20RulesSystemAdapter().resolve_roll(
        _bite(wolf, target),
        target,
        None,
        dice,
        False,
        {attacks.subject_key(wolf): wolf},
    )
    found: dict[str, Any] = json.loads(record.modifiers_json)
    return found


def _refused_bite(target: Any) -> AdjudicationRefusal:
    dice = _Dice(19, (4,))
    with pytest.raises(AdjudicationRefusal) as caught:
        _bitten(target, dice)
    assert dice.events == []  # refused before any die
    return caught.value


def _fighter_on(index: AuthorityIndex) -> Any:
    return dataclasses.replace(_fighter(), index=index)


@pytest.mark.parametrize("items", [(CLUB,), (SCALE,)], ids=["unarmored", "armored"])
def test_an_unarmored_defense_override_refuses_only_its_holder(items: Any) -> None:
    """Unarmored Defense is certified for a Barbarian who holds it. With armor
    worn it is still certified, because its being inert rests on it. A
    Fighter on the same binding is bitten as usual."""
    index = _marked(UNARMORED)
    barbarian = _scored(
        _raging(index=index, items=items), dexterity=14, constitution=16
    )
    refusal = _refused_bite(barbarian)
    assert refusal.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION
    assert refusal.detail.startswith(f"an override changed {UNARMORED}")
    p = _bitten(_fighter_on(index), _Dice(19, (4,)))
    assert p["hit"] is True
    assert not any(UNARMORED in k for k in p["templates"])


def test_a_rage_override_refuses_the_raging_target_and_attacker_only() -> None:
    """``rage.terms`` certifies Rage for every reader of a standing Rage:
    damage taken by a raging target, and a raging attacker's attack, are
    refused before any die. A Fighter on the same binding is unaffected."""
    index = _marked(RAGE)
    target = _scored(_raging(index=index, items=(CLUB,)), dexterity=14, constitution=16)
    refusal = _refused_bite(target)
    assert refusal.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION
    assert refusal.detail.startswith(f"an override changed {RAGE}")
    attacker = _raging(index=index)
    dice = _Dice(15)
    with pytest.raises(AdjudicationRefusal) as caught:
        _attack(attacker, dice, _turn_of(attacker))
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION
    assert dice.events == []
    p = _bitten(_fighter_on(index), _Dice(19, (4,)))
    assert p["hit"] is True and p["damage"][0]["responses"] == []


def test_species_overrides_refuse_only_that_species_rest() -> None:
    """Overrides on the Human and Elf records refuse a Human's Long Rest.
    A Halfling Barbarian's Long Rest on the same binding still finishes and
    gives back its Rage."""
    index = _marked(HUMAN, ELF)
    human = _start(_species(_barb(index=index), HUMAN), "long")
    assert f"an override changed {HUMAN}" in _refused(
        RefusalKind.INCOMPATIBLE_CERTIFICATION, human, _long_finish()
    )
    halfling = _start(_barb(index=index, expended=1), "long")
    assert _rages(halfling).expended == 1
    after, _ = _run(halfling, _long_finish())
    assert _rages(after).expended == 0
