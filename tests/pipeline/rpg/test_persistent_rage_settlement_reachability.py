"""CRD Issue 15d (#231): a shown Persistent Rage question waiting on a
credited rest interruption (``regain_waits: ask``) never strands the
character. What a creature can do in between, through the operations the
settle-first gate still admits, either leaves the settlement runnable or is
ended by operations the gate also admits (the character's own recovery).
"""

from __future__ import annotations

import json

import pytest

from afterworlds.models.enums import RollVisibility
from afterworlds.models.rpg import RollProposal, SubjectRef
from afterworlds.pipeline.rpg import rage
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.services.dnd5e_state.turn import TurnCharacter
from tests.pipeline.rpg.test_creature_attacks import _bite
from tests.pipeline.rpg.test_rage import _applied, _rages, _with_state
from tests.pipeline.rpg.test_rage_combat import _Dice
from tests.pipeline.rpg.test_relentless_persistent_rage import (
    _Decider,
    _episode_of,
    _settle,
    _stopped,
)
from tests.pipeline.rpg.test_rest import DECLINE, _step
from tests.pipeline.rpg.test_weapon_attacks import _creature

_CREDITED = ("interrupt", "rest-1.1", 70 * 60)


def _bitten(character: TurnCharacter, damage: int) -> TurnCharacter:
    """A wolf's Bite hits *character* for 1d6 + 2 (*damage* on the d6),
    through the gate the waiting question puts on the character."""
    wolf = _creature(hp=40)
    subjects = {("creature", str(wolf.subject_id)): wolf}
    adapter = D20RulesSystemAdapter()
    proposal = _bite(wolf, character)
    adapter.require_supported(proposal, character, subjects)
    record = adapter.resolve_roll(
        proposal, character, None, _Dice(19, (damage,)), False, subjects
    )
    return _applied(character, record)


def _begin_turn(character: TurnCharacter) -> RollProposal:
    return RollProposal(
        check_label="Turn",
        subsystem_tag="turn",
        visibility=RollVisibility.SHOWN,
        operation="begin_turn",
        subject=SubjectRef(kind="character", subject_id=character.subject_id),
    )


def _conditions(character: TurnCharacter) -> set[str]:
    return {c.condition.value for c in character.stored.state.conditions or ()}


def _settles_credit_first(character: TurnCharacter) -> None:
    dice = _Decider("regain_rage")
    after, record = _settle(character, _step(*_CREDITED, **DECLINE), dice)
    [asked] = dice.asked
    assert "1 use(s) of Rage are still expended" in asked.prompt
    p = json.loads(record.modifiers_json)
    assert p["credited"] is True
    assert p["persistent_rage"]["result"] == "regained"
    assert _rages(after).expended == 0
    assert _episode_of(after).regain_waits is None
    # The settlement removes no condition the creature left.
    assert _conditions(after) == _conditions(character)


def test_a_creatures_hit_and_condition_in_between_leave_it_settleable() -> None:
    """The waiting question admits the wolf's Bite on the character; what it
    leaves (damage, and any condition its hit applies) is no benefit
    refusal, so the credited settlement runs, credit first, then the offer."""
    stopped = _stopped(2)
    assert _episode_of(stopped).regain_waits == "ask"
    hurt = _bitten(stopped, 1)
    hp = hurt.stored.state.hit_points
    assert hp is not None and 0 < hp.current < hp.maximum
    assert _conditions(hurt) == {"prone"}  # the Bite's typed hit condition
    assert _episode_of(hurt).regain_waits == "ask"  # the first mark stands
    _settles_credit_first(hurt)


def test_dropped_to_0_in_between_its_own_recovery_reopens_the_settlement() -> None:
    """The Bite drops the waiting character to 0: Unconscious refuses the
    credited benefits (no bypass), and the character's own recovery, which
    the gate admits (its turn's death save), ends that; the settlement then
    runs, credit first, then the offer."""
    low = _stopped(2)
    hp = low.stored.state.hit_points
    assert hp is not None
    low = _with_state(low, hit_points=hp.model_copy(update={"current": 3}))
    down = _bitten(low, 4)
    assert down.stored.state.hit_points.current == 0  # type: ignore[union-attr]
    assert "unconscious" in _conditions(down)
    with pytest.raises(AdjudicationRefusal) as caught:
        _settle(down, _step(*_CREDITED, **DECLINE), _Decider("regain_rage"))
    assert caught.value.kind is RefusalKind.INVALID_SELECTION
    assert "Unconscious" in caught.value.detail
    adapter = D20RulesSystemAdapter()
    begin = _begin_turn(down)
    adapter.require_supported(begin, down, {})
    record = adapter.resolve_roll(begin, down, None, _Decider(None, 20), False, {})
    up = _applied(down, record)
    assert up.stored.state.hit_points.current == 1  # type: ignore[union-attr]
    assert "unconscious" not in _conditions(up)
    assert _episode_of(up).regain_waits == "ask"
    assert rage.active(up) is None
    _settles_credit_first(up)
