"""CRD Issue 15d -- what an incoming operation on a raging character rests on.

A creature attack, a creature save effect or a fall on a raging Barbarian
reads Rage: its typed Resistance halves the damage, and the Armor Class
reader waives Rage as an executed effect (``rage.executed``). The record
names the Rage feature's certified digest for that character
(``character:<id>/classes.barbarian.rage`` in ``templates``), as the
attacker's own Rage (``feature:``) and the target's Unarmored Defense
(``target_source:``) already are. An override of Rage refuses a raging
target before any die; a character that is not raging reads nothing of Rage,
so the same house rule leaves it playable and its record names no Rage.
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any

import pytest

from afterworlds.pipeline.orchestrator.service import _with_fall
from afterworlds.pipeline.rpg import attacks, rage
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    RefusalKind,
    certify_template,
)
from afterworlds.pipeline.rpg.dice import SystemRandomDiceService
from afterworlds.pipeline.rpg.models import AdjudicationPassResult
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.turn import TurnCharacter
from tests.pipeline.rpg.test_creature_attacks import _bite
from tests.pipeline.rpg.test_falls import _moved
from tests.pipeline.rpg.test_rage import _barbarian
from tests.pipeline.rpg.test_rage_combat import (
    CLUB,
    UNARMORED,
    _Dice,
    _raging,
    _scored,
    _trampled,
)
from tests.pipeline.rpg.test_weapon_attacks import _creature

RAGE = rage.RAGE


def _key(character: TurnCharacter) -> str:
    return f"character:{character.subject_id}/{RAGE}"


def _typed() -> AuthorityIndex:
    """The binding the raging Barbarian is built on, which types Rage's
    combat benefits (the C19 facts)."""
    index = _raging().index
    assert index is not None
    return index


def _digest() -> str:
    return certify_template(_typed(), RAGE)


def _house_ruled() -> AuthorityIndex:
    """That binding with a house rule (override) on Rage."""
    return dataclasses.replace(_typed(), overridden=frozenset({RAGE}))


def _bitten(target: TurnCharacter, d20: int, dice: Any = None) -> dict[str, Any]:
    wolf = _creature(hp=40)
    record = D20RulesSystemAdapter().resolve_roll(
        _bite(wolf, target),
        target,
        None,
        dice or _Dice(d20, (4,)),
        False,
        {attacks.subject_key(wolf): wolf},
    )
    provenance: dict[str, Any] = json.loads(record.modifiers_json)
    return provenance


@pytest.mark.parametrize("d20", [19, 2], ids=["hit-resisted", "miss-ac-only"])
def test_a_creature_attack_names_the_targets_rage(d20: int) -> None:
    """Hit or miss: the Armor Class reader relied on Rage, and on a hit its
    Resistance halved the Bite. Unarmored Defense stays named beside it."""
    barbarian = _scored(_raging(items=(CLUB,)), dexterity=14, constitution=16)
    p = _bitten(barbarian, d20)
    assert p["templates"][_key(barbarian)] == _digest()
    assert f"target_source:{UNARMORED}" in p["templates"]
    if d20 == 19:
        assert p["damage"][0]["responses"] == ["resistance"]


def test_a_creature_save_effect_names_the_targets_rage() -> None:
    barbarian = _raging(level=1)
    record = _trampled(barbarian)
    p = json.loads(record.modifiers_json)
    assert p["targets"][0]["damage"]["taken"] == 3  # 7 bludgeoning, halved
    assert p["templates"][_key(barbarian)] == _digest()


def test_a_fall_names_the_movers_rage_and_a_calm_fall_names_none() -> None:
    def fell(mover: TurnCharacter) -> dict[str, Any]:
        merged = _with_fall(
            AdjudicationPassResult(proposals=(), writer_views=()),
            _moved(),
            ("character", str(mover.sheet_id)),
            mover,
            gm_cheating=False,
            player_rolls=False,
            backend=SystemRandomDiceService(7),
            auras=lambda _mover: None,  # no aura holder in the story
        )
        assert isinstance(merged, AdjudicationPassResult)
        provenance: dict[str, Any] = json.loads(merged.proposals[-1].modifiers_json)
        return provenance

    barbarian = _raging()
    raging = fell(barbarian)
    assert raging["damage"]["responses"] == ["resistance"]
    assert raging["templates"] == {_key(barbarian): _digest()}
    # Not raging: Rage is not read, so the fall's provenance is as before.
    assert "templates" not in fell(_barbarian(index=_typed()))


def test_a_target_not_raging_names_no_rage() -> None:
    calm = _scored(
        _barbarian(index=_typed(), items=(CLUB,)), dexterity=14, constitution=16
    )
    p = _bitten(calm, 19)
    assert not [k for k in p["templates"] if RAGE in k]
    assert p["damage"][0]["responses"] == []


def test_a_house_rule_on_rage_refuses_a_raging_target_before_any_die() -> None:
    barbarian = _scored(
        _raging(index=_house_ruled(), items=(CLUB,)), dexterity=14, constitution=16
    )
    dice = _Dice(19, (4,))
    with pytest.raises(AdjudicationRefusal) as caught:
        _bitten(barbarian, 19, dice)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION
    assert f"an override changed {RAGE}" in caught.value.detail
    assert dice.events == []


def test_the_same_house_rule_leaves_a_calm_character_playable() -> None:
    """The override touches only what reads Rage: a Barbarian who is not
    raging is still attacked, and its record names no Rage."""
    calm = _scored(
        _barbarian(index=_house_ruled(), items=(CLUB,)),
        dexterity=14,
        constitution=16,
    )
    p = _bitten(calm, 19)
    assert p["hit"] is True
    assert not [k for k in p["templates"] if RAGE in k]
