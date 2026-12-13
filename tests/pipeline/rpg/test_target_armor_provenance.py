"""CRD Issue 15d: the target's worn armor and Shield, as the Armor Class
reader actually reads them, are named by digest in an attack's record, and a
house rule (override) on one refuses only a target that wears it.

All on the recorded, selected release (``selected_index``); nothing synthetic.
"""

from __future__ import annotations

import dataclasses
from typing import Any

import pytest

from afterworlds.pipeline.rpg import defense
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    RefusalKind,
    certify_template,
)
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.turn import TurnCharacter
from tests.pipeline.rpg.test_rage import _barbarian, selected_index
from tests.pipeline.rpg.test_rage_combat import CLUB, SCALE, SHIELD, _Dice, _scored
from tests.pipeline.rpg.test_rage_target_provenance import _bitten

SCALE_KEY = SCALE.record_key
SHIELD_KEY = SHIELD.record_key


def _house_ruled(*keys: str) -> AuthorityIndex:
    return dataclasses.replace(selected_index(), overridden=frozenset(keys))


def _target(index: AuthorityIndex | None = None, *items: Any) -> TurnCharacter:
    """A calm Barbarian 3 (Dexterity 14, Constitution 16) with *items*."""
    return _scored(
        _barbarian(index=index or selected_index(), items=(CLUB, *items)),
        dexterity=14,
        constitution=16,
    )


@pytest.mark.parametrize("d20", [19, 2], ids=["hit", "miss"])
def test_a_creature_attack_names_the_worn_armor_and_shield(d20: int) -> None:
    target = _target(None, SCALE, SHIELD)
    ac = defense.armor_class(target)
    assert ac.source == SCALE_KEY and ac.breakdown["shield"] == 2
    templates = _bitten(target, d20)["templates"]
    index = selected_index()
    assert templates[f"target_source:{SCALE_KEY}"] == certify_template(index, SCALE_KEY)
    assert templates[f"target_source:{SHIELD_KEY}"] == certify_template(
        index, SHIELD_KEY
    )


def test_an_unarmored_target_names_no_armor_or_shield() -> None:
    templates = _bitten(_target(), 19)["templates"]
    assert not [k for k in templates if "equipment.armor." in k]


@pytest.mark.parametrize(
    "items,ruled",
    [((SCALE,), SCALE_KEY), ((SCALE, SHIELD), SHIELD_KEY)],
    ids=["worn-armor", "held-shield"],
)
def test_a_house_rule_on_what_the_target_wears_refuses_before_any_die(
    items: tuple[Any, ...], ruled: str
) -> None:
    dice = _Dice(19, (4,))
    with pytest.raises(AdjudicationRefusal) as caught:
        _bitten(_target(_house_ruled(ruled), *items), 19, dice)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION
    assert f"an override changed {ruled}" in caught.value.detail
    assert dice.events == []


def test_a_house_rule_on_armor_not_worn_leaves_the_target_playable() -> None:
    """Overrides of armor and a Shield this character does not wear, and of
    armor when it wears none, are never read: attacked as usual."""
    ruled = _house_ruled("equipment.armor.plate_armor", SHIELD_KEY)
    for target in (_target(ruled, SCALE), _target(ruled)):
        p = _bitten(target, 19)
        assert p["hit"] is True
        assert not [k for k in p["templates"] if "plate_armor" in k]
        assert f"target_source:{SHIELD_KEY}" not in p["templates"]
