"""CRD Issue 15d (#231) M2: the general Unarmed Strike, Martial Arts (P1-03)
and Sneak Attack's ally arm (P1-02).

Positive Monk and Rogue cases run on the selected release (C28) as
recorded and certified: nothing injected. With Martial Arts stripped from it
explicitly (:func:`tests.pipeline.rpg.c28_martial.untyped`) a Monk's attack
keeps its Martial Arts hold. The Unarmed Strike's Damage option is typed
since C23, so it executes untyped too.
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any
from unittest.mock import MagicMock

import pytest

from afterworlds.models.enums import RollVisibility
from afterworlds.models.rpg import (
    HandFacts,
    HeldItem,
    RollProposal,
    SubjectRef,
    WeaponAttackSelection,
)
from afterworlds.pipeline.rpg import attacks, economy, martial
from afterworlds.pipeline.rpg.capability import RefusalKind
from afterworlds.services.dnd5e_state.turn import TurnCharacter, TurnCreature
from tests.pipeline.rpg import c28_martial
from tests.pipeline.rpg.test_ac1_contributor_comparison import _character
from tests.pipeline.rpg.test_m2_martial import (
    Script,
    _keys,
    _on,
    _refusal,
    _resolve,
    _rogue,
    _service,
    _swing,
    _wolf,
)
from tests.pipeline.rpg.test_rage import selected_index
from tests.pipeline.rpg.test_weapon_attacks import hands_for

ROLL = "glossary.attack/attack_roll"


@pytest.fixture(scope="module")
def selected() -> Any:
    return selected_index()


@pytest.fixture(scope="module")
def untyped() -> Any:
    """Explicit mutation: the selected release with every martial-lane row
    (:data:`c28_martial.MARTIAL`) typing nothing."""
    return c28_martial.untyped(selected_index(), *c28_martial.MARTIAL)


def _monk(level: int, index: Any, *items: str) -> TurnCharacter:
    spec: dict[str, Any] = {"cls": "classes.monk", "level": level, "species": "human"}
    if items:
        spec["items"] = list(items)
    return _on(_character(spec), index)


def _punch(
    attacker: TurnCharacter,
    target: Any,
    *,
    hands: HandFacts | None = None,
    **facts: Any,
) -> RollProposal:
    kind = "creature" if isinstance(target, TurnCreature) else "character"
    return RollProposal(
        check_label="Unarmed Strike",
        subsystem_tag="attack",
        visibility=RollVisibility.SHOWN,
        operation="weapon_attack",
        weapon_attack=WeaponAttackSelection(
            weapon_item_id=None,
            unarmed_strike="damage_option",
            target=SubjectRef(kind=kind, subject_id=target.subject_id),
            range="within_reach",
            cover="none",
            attacker_light="bright",
            target_light="bright",
            hands=hands or HandFacts(held=(), free_hands=2),
            **facts,
        ),
    )


def _wielding(attacker: TurnCharacter, target: Any, **facts: Any) -> RollProposal:
    item = attacker.items[0]
    return _swing(attacker, target, hands=hands_for(item), **facts)


# ---------------------------------------------------------------------------
# The Unarmed Strike: any character, one of the Attack action's attacks
# ---------------------------------------------------------------------------


def test_a_fighters_unarmed_strike_is_an_attack_action_attack() -> None:
    fighter = _on(
        _character({"cls": "classes.fighter", "level": 1, "species": "human"}),
        selected_index(),
    )
    wolf = _wolf()
    dice = Script([15])
    record = _resolve(fighter, wolf, _punch(fighter, wolf), dice)
    assert dice.calls == ["1d20"]  # 1 + Strength: no damage die
    assert record.outcome == "success"
    result = _service(fighter, [wolf], _punch(fighter, wolf))
    assert _keys(result.proposals[0]) == [
        economy.ACTION,
        f"{ROLL}#1:glossary.unarmed_strike:None",
    ]


def test_only_a_monk_makes_the_bonus_action_unarmed_strike(selected: Any) -> None:
    fighter = _on(
        _character({"cls": "classes.fighter", "level": 1, "species": "human"}),
        selected,
    )
    wolf = _wolf()
    refused = _refusal(
        lambda: _service(fighter, [wolf], _punch(fighter, wolf, extra="martial_arts"))
    )
    assert refused.kind is RefusalKind.INVALID_SELECTION
    assert "Martial Arts" in refused.detail


# ---------------------------------------------------------------------------
# Martial Arts
# ---------------------------------------------------------------------------


def test_untyped_a_monks_attack_keeps_its_hold(untyped: Any) -> None:
    monk, wolf = _monk(1, untyped), _wolf()
    dice = MagicMock()
    refused = _refusal(lambda: _resolve(monk, wolf, _punch(monk, wolf), dice))
    dice.roll.assert_not_called()
    assert martial.MARTIAL_ARTS in refused.detail


@pytest.mark.parametrize(("level", "die"), [(1, "1d6"), (5, "1d8")])
def test_a_monks_unarmed_strike_rolls_the_martial_arts_die(
    selected: Any, level: int, die: str
) -> None:
    monk, wolf = _monk(level, selected), _wolf()
    dice = Script([15, 4])
    record = _resolve(monk, wolf, _punch(monk, wolf), dice)
    assert dice.calls == ["1d20", die]
    arts = json.loads(record.modifiers_json)["martial_arts"]
    assert arts["die_rolled"] is True and arts["die"] == die[1:]


def test_dexterous_attacks_use_dexterity_for_both_rolls(selected: Any) -> None:
    monk, wolf = _monk(1, selected), _wolf()
    record = _resolve(
        monk, wolf, _punch(monk, wolf, ability="dexterity"), Script([15, 4])
    )
    provenance = json.loads(record.modifiers_json)
    assert provenance["ability"] == "dexterity"
    assert provenance["martial_arts"]["ability"] == "dexterity"
    # Not offered outside Martial Arts: a Fighter's punch is Strength's.
    fighter = _on(
        _character({"cls": "classes.fighter", "level": 1, "species": "human"}),
        selected,
    )
    assert (
        _refusal(
            lambda: _resolve(
                fighter, wolf, _punch(fighter, wolf, ability="dexterity"), Script([15])
            )
        ).kind
        is RefusalKind.INVALID_SELECTION
    )


def test_a_monk_weapon_takes_the_larger_die(selected: Any) -> None:
    monk, wolf = _monk(5, selected, "equipment.weapons.shortsword"), _wolf()
    dice = Script([15, 4])
    _resolve(monk, wolf, _wielding(monk, wolf, ability="dexterity"), dice)
    assert dice.calls == ["1d20", "1d8"]  # the d8 beats the Shortsword's d6


def test_a_non_monk_weapon_shuts_the_gate(selected: Any) -> None:
    monk, wolf = _monk(5, selected, "equipment.weapons.longsword"), _wolf()
    dice = Script([15, 4])
    record = _resolve(monk, wolf, _wielding(monk, wolf), dice)
    assert dice.calls == ["1d20", "1d8"]  # the Longsword's own d8
    assert "martial_arts" not in json.loads(record.modifiers_json)


def test_the_bonus_unarmed_strike_needs_no_attack_action_first(selected: Any) -> None:
    monk, wolf = _monk(1, selected), _wolf()
    result = _service(monk, [wolf], _punch(monk, wolf, extra="martial_arts"))
    assert _keys(result.proposals[0]) == [
        economy.MARTIAL_ARTS_STRIKE,
        economy.BONUS_ACTION,
    ]


def test_a_monk_5_makes_two_attacks_and_the_bonus_strike(selected: Any) -> None:
    monk, wolf = _monk(5, selected), _wolf()
    result = _service(
        monk,
        [wolf],
        _punch(monk, wolf),
        _punch(monk, wolf),
        _punch(monk, wolf, extra="martial_arts"),
    )
    assert [_keys(r) for r in result.proposals] == [
        [economy.ACTION, f"{ROLL}#1:glossary.unarmed_strike:None"],
        [f"{ROLL}#2:glossary.unarmed_strike:None"],
        [economy.MARTIAL_ARTS_STRIKE, economy.BONUS_ACTION],
    ]
    # One Bonus Action: a second bonus strike (Flurry is not typed) refuses.
    assert _refusal(
        lambda: _service(
            monk,
            [wolf],
            _punch(monk, wolf, extra="martial_arts"),
            _punch(monk, wolf, extra="martial_arts"),
        )
    )


def test_an_unstated_grip_with_a_weapon_equipped_refuses_before_any_die(
    selected: Any,
) -> None:
    monk, wolf = _monk(1, selected, "equipment.weapons.spear"), _wolf()
    bare = _punch(monk, wolf)
    assert bare.weapon_attack is not None
    unstated = bare.model_copy(
        update={"weapon_attack": bare.weapon_attack.model_copy(update={"hands": None})}
    )
    dice = MagicMock()
    refused = _refusal(lambda: _resolve(monk, wolf, unstated, dice))
    dice.roll.assert_not_called()
    assert "hand facts" in refused.detail


def test_holding_a_non_monk_weapon_shuts_the_unarmed_gate(selected: Any) -> None:
    monk, wolf = _monk(1, selected, "equipment.weapons.longsword"), _wolf()
    [sword] = monk.items
    held = HandFacts(held=(HeldItem(item_id=sword.item_id, hands=1),), free_hands=1)
    dice = Script([15])
    record = _resolve(monk, wolf, _punch(monk, wolf, hands=held), dice)
    assert dice.calls == ["1d20"]  # 1 + Strength again
    assert "martial_arts" not in json.loads(record.modifiers_json)


# ---------------------------------------------------------------------------
# Sneak Attack's ally arm and Disadvantage
# ---------------------------------------------------------------------------


def _ally(subjects: list[Any], **spec: Any) -> TurnCreature:
    ally = _wolf(**spec)
    subjects.append(ally)
    return ally


def _ref(subject: Any) -> SubjectRef:
    kind = "creature" if isinstance(subject, TurnCreature) else "character"
    return SubjectRef(kind=kind, subject_id=subject.subject_id)


def _with(
    record_subjects: list[Any], rogue: TurnCharacter, proposal: RollProposal, dice: Any
) -> Any:
    from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
    from tests.pipeline.rpg.test_m2_martial import _turn

    return D20RulesSystemAdapter().resolve_roll(
        proposal,
        rogue,
        None,
        dice,
        gm_cheating=False,
        subjects={attacks.subject_key(s): s for s in record_subjects},
        coordination=_turn(rogue),
    )


@pytest.mark.parametrize(
    ("conditions", "offered"), [([], True), (["unconscious"], False)]
)
def test_an_ally_near_the_target_arms_sneak_attack(
    selected: Any, conditions: list[str], offered: bool
) -> None:
    rogue, target = _rogue(selected), _wolf()
    subjects: list[Any] = [target]
    ally = _ally(subjects, conditions=conditions)
    proposal = _swing(
        rogue, target, ability="dexterity", allies_within_5_feet_of_target=(_ref(ally),)
    )
    dice = Script([15, 4, 2, 3], ["sneak_attack"])
    record = _with(subjects, rogue, proposal, dice)
    assert bool(dice.asked) is offered
    assert (economy.SNEAK_ATTACK_USE in _keys(record)) is offered


def test_no_ally_near_and_no_advantage_rolls_without_sneak_attack(
    selected: Any,
) -> None:
    rogue, target = _rogue(selected), _wolf()
    proposal = _swing(
        rogue, target, ability="dexterity", allies_within_5_feet_of_target=()
    )
    dice = Script([15, 4], ["sneak_attack"])
    _with([target], rogue, proposal, dice)
    assert dice.asked == []


@pytest.mark.parametrize(
    ("poisoned", "restrained", "with_ally", "offered", "d20"),
    [
        # Cancelled (playing-the-game.md:409): neither, so the ally arms it.
        (True, True, True, True, "1d20"),
        (True, True, False, False, "1d20"),
        # Net Disadvantage: no arm, ally or not.
        (True, False, True, False, "2d20kl1"),
        # Net Advantage: armed without any ally.
        (False, True, False, True, "2d20kh1"),
    ],
)
def test_sneak_attack_reads_the_net_advantage_and_disadvantage(
    selected: Any,
    poisoned: bool,
    restrained: bool,
    with_ally: bool,
    offered: bool,
    d20: str,
) -> None:
    """Poisoned attacker (Disadvantage), Restrained target (Advantage)."""
    rogue = _rogue(selected, conditions=["poisoned"] if poisoned else [])
    target = _wolf(conditions=["restrained"] if restrained else [])
    subjects: list[Any] = [target]
    allies = (_ref(_ally(subjects)),) if with_ally else ()
    proposal = _swing(
        rogue, target, ability="dexterity", allies_within_5_feet_of_target=allies
    )
    dice = Script([15, 15, 4, 2, 3], ["sneak_attack"])
    record = _with(subjects, rogue, proposal, dice)
    assert dice.calls[0] == d20
    assert bool(dice.asked) is offered
    assert (economy.SNEAK_ATTACK_USE in _keys(record)) is offered


def test_the_target_is_not_its_own_ally(selected: Any) -> None:
    rogue, target = _rogue(selected), _wolf()
    proposal = _swing(
        rogue,
        target,
        ability="dexterity",
        allies_within_5_feet_of_target=(_ref(target),),
    )
    dice = MagicMock()
    refused = _refusal(lambda: _with([target], rogue, proposal, dice))
    dice.roll.assert_not_called()
    assert refused.kind is RefusalKind.INVALID_SELECTION


class _Placement:
    """A stand-in for :class:`.aura_reach.Placement`: fixed distances."""

    def __init__(self, feet: int, hidden: bool = False) -> None:
        self._feet, self._hidden = feet, hidden

    def feet(self, _a: Any, _b: Any) -> int:
        return self._feet

    def hidden(self, _subjects: Any) -> bool:
        return self._hidden


@pytest.mark.parametrize(("feet", "refused"), [(5, False), (10, True)])
def test_the_map_refuses_a_named_ally_beyond_5_feet(
    selected: Any, feet: int, refused: bool
) -> None:
    rogue, target, ally = _rogue(selected), _wolf(), _wolf()
    proposal = _swing(
        rogue, target, ability="dexterity", allies_within_5_feet_of_target=(_ref(ally),)
    )
    check = lambda placement: attacks.check_sneak_map(  # noqa: E731
        proposal, [rogue, target, ally], placement
    )
    if refused:
        assert "10 feet" in _refusal(lambda: check(_Placement(feet))).detail
        hidden = _refusal(lambda: check(_Placement(feet, hidden=True)))
        assert "10 feet" not in hidden.detail  # nothing of an unseen place
    else:
        check(_Placement(feet))
    check(None)  # no map: the GameMaster's fact stands


def test_a_companions_hidden_hit_asks_the_gamemaster(selected: Any) -> None:
    """A companion holds no preference: its hidden hit is asked (the sequence
    routes the decider to the GameMaster), never applied by default."""
    from afterworlds.models.dnd5e_state import ZeroHitPointTreatment

    rogue = dataclasses.replace(
        _rogue(selected),
        zero_hit_point_treatment=ZeroHitPointTreatment(subject="character"),
    )
    target = _wolf(conditions=["restrained"])
    hidden = _swing(rogue, target, ability="dexterity").model_copy(
        update={"visibility": RollVisibility.HIDDEN}
    )
    dice = Script([15, 15, 4, 2, 3], ["sneak_attack"])  # Advantage: two d20s
    record = _resolve(rogue, target, hidden, dice)
    assert len(dice.asked) == 1
    assert dice.asked[0].decider == ("character", str(rogue.subject_id))
    assert economy.SNEAK_ATTACK_USE in _keys(record)
