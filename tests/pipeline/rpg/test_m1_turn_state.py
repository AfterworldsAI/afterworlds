"""#231 M1 turn-state accounting (CRD Issue 15d).

* **A creature's readied door** (issue #211 M2c; ADR-015b 15b-43, 15b-50).
  Shut on the Sojourner's move, it spends the creature's Reaction. Delivery
  always did; the Turn's preflight ledger now does too, so a later operation
  of the Turn is checked against the Reaction already spent, and a resume
  after the delivery checkpoint does not spend it a second time.
* **Loathsome Limbs' tally outside a turn.** Slashing landing while no turn
  is active is "during no turn" (``troll_limbs.stamp``, instance 0). That is
  unreachable on the weapon route: an attack needs its attacker's active
  turn, in or out of a tracked fight, and refuses before any die otherwise.
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any
from uuid import uuid4

import pytest

from afterworlds.models.dnd5e_state import (
    HitPoints,
    InitiativeEntry,
    SubjectReference,
    TurnCoordination,
)
from afterworlds.models.enums import DiceHandling
from afterworlds.models.rpg import RollProposal
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.models import PlayerInputRequired
from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService, _ledger
from afterworlds.pipeline.rpg.steps import AcceptedDecision, SequenceDice
from afterworlds.services.dnd5e_state import coordination
from afterworlds.services.dnd5e_state.coordination import StoredCoordination
from afterworlds.services.dnd5e_state.turn import TurnCreature
from tests.pipeline.rpg.test_adjudication_service import (
    _STORY_ID,
    _TURN_ID,
    _FakeProvider,
    _make_assembled,
    _make_session,
)
from tests.pipeline.rpg.test_creature_ready_door import _held, _shut, _triggers
from tests.pipeline.rpg.test_opportunity_attacks import (
    HERO,
    _decline,
    _end_turn,
    _service,
    _strike,
)
from tests.pipeline.rpg.test_reactions import GOBLIN_TEMPLATE
from tests.pipeline.rpg.test_weapon_attacks import _creature, _dice

# ---------------------------------------------------------------------------
# A creature's readied door in the preflight ledger
# ---------------------------------------------------------------------------


def _goblin() -> TurnCreature:
    return _creature(GOBLIN_TEMPLATE, hp=10)


def _me(goblin: TurnCreature) -> SubjectReference:
    return SubjectReference(kind="creature", subject_id=goblin.subject_id)


def _ledgered(goblin: TurnCreature, proposals: list[dict[str, Any]]) -> Any:
    return _ledger(
        _held(goblin, ("E8",)),
        [RollProposal.model_validate(p) for p in proposals],
        HERO,
        {("creature", str(goblin.subject_id)): goblin},
        {},
    )


def test_a_shut_door_spends_its_creatures_reaction_in_the_ledger() -> None:
    goblin = _goblin()
    [trigger] = _triggers(goblin)
    document = _ledgered(goblin, [_shut(goblin, trigger.trigger_id)])
    assert coordination.reaction_spent(document, _me(goblin))
    assert coordination.readied(document, _me(goblin)) is None


def test_a_declined_door_spends_nothing_and_the_ready_holds() -> None:
    goblin = _goblin()
    [trigger] = _triggers(goblin)
    document = _ledgered(goblin, [_decline(goblin, trigger.trigger_id)])
    assert not coordination.reaction_spent(document, _me(goblin))
    assert coordination.readied(document, _me(goblin)) is not None


def test_a_second_reaction_after_the_door_refuses_before_any_die() -> None:
    """The ledger used to leave the door uncounted, so a later Reaction by
    the same goblin passed the preflight and could only fail at delivery."""
    goblin = _goblin()
    [trigger] = _triggers(goblin)
    alone = _ledgered(goblin, [_strike(goblin, trigger.trigger_id)])
    assert coordination.reaction_spent(alone, _me(goblin))  # control: it may react
    with pytest.raises(AdjudicationRefusal) as caught:
        _ledgered(
            goblin,
            [_shut(goblin, trigger.trigger_id), _strike(goblin, trigger.trigger_id)],
        )
    assert caught.value.kind is RefusalKind.INVALID_SELECTION
    assert "already took its Reaction" in caught.value.detail


def _shut_and_paused() -> tuple[TurnCreature, TurnCoordination, Any]:
    """Kael enters E8; the goblin shuts the gate across the rest of his
    route. The Turn pauses to ask whether he keeps going."""
    goblin = _goblin()
    document = _held(goblin, ("E8",))
    [trigger] = _triggers(goblin)
    dice = _dice((10,))
    result = _service(document, [goblin]).adjudicate(
        _make_assembled(),
        _make_session(DiceHandling.AI_ROLLS),
        HERO,
        dice,
        provider=_FakeProvider([_shut(goblin, trigger.trigger_id), _end_turn()]),
        story_id=_STORY_ID,
        originating_turn_id=_TURN_ID,
        sequences=True,
        triggers=(trigger,),
    )
    assert dice.calls == []
    start = result.sequence
    assert start is not None and result.stopped_by == trigger.trigger_id
    [shut] = start.records
    assert shut.door_closed == "gate" and shut.reaction is not None
    assert shut.reaction.taken and shut.reaction.reactor.kind == "creature"
    return goblin, document, start


@pytest.mark.parametrize("option", ["keep_going", "stop"])
def test_a_resume_after_the_checkpoint_spends_the_door_once(option: str) -> None:
    """ADR-015b 15b-50: the announce Turn delivered the shut door and its
    Reaction. The resume reads that state: re-checking the door would spend
    the Reaction again and refuses; past the checkpoint it resolves on."""
    goblin, document, start = _shut_and_paused()
    checkpointed, _ = coordination.take_reaction(document, _me(goblin))
    service = _service(checkpointed, [goblin])
    with pytest.raises(AdjudicationRefusal, match="already took its Reaction"):
        service.prepare_turn(_STORY_ID, HERO, list(start.proposals))
    delivered = len(start.records)
    prepared = service.prepare_turn(
        _STORY_ID, HERO, list(start.proposals), delivered=delivered
    )
    snapshot, op, index = start.pause.decision
    dice = _dice((10,))
    sequence = SequenceDice(
        backend=dice,
        sequence_id=start.sequence_id,
        actor=("character", str(HERO.subject_id)),
        player_rolls=start.player_rolls,
        accept=AcceptedDecision(snapshot, option, op, index),
    )
    records = list(start.records)
    try:
        service.resolve_turn(prepared, False, sequence, records, delivered=delivered)
    except PlayerInputRequired:  # pragma: no cover - nothing is left to ask
        pytest.fail("the resumed Turn asked again")
    assert sequence.accept is None and dice.calls == []
    assert records[0] is start.records[0]  # folded, not resolved again
    assert len(records) == 2


# ---------------------------------------------------------------------------
# Loathsome Limbs: no Slashing lands on a typed Troll outside an active turn
# ---------------------------------------------------------------------------

TROLL = "monsters.troll.troll"


def _armed() -> tuple[Any, Any]:
    """A Fighter 1 and the Scimitar it wields."""
    from tests.pipeline.rpg.test_fighting_style_play import _wielded
    from tests.pipeline.rpg.test_masteries import _fighter

    blade = _wielded("weapons.scimitar")
    return _fighter(items=(blade,)), blade


def _scimitar_on(
    troll: TurnCreature,
    armed: tuple[Any, Any],
    document: TurnCoordination,
) -> Any:
    """*armed*'s Scimitar attack on *troll* with *document* as the story's
    turn coordination: the real pass, the dice counted."""
    from tests.pipeline.rpg.test_troll_limbs import _maximum_dice
    from tests.pipeline.rpg.test_weapon_attacks import _proposal

    fighter, blade = armed
    dice = _maximum_dice()
    result = RpgAdjudicationPassService(
        adapter=D20RulesSystemAdapter(),
        subject_loader=lambda _story, _ref: troll,
        coordination_loader=lambda _story: StoredCoordination(_STORY_ID, 1, document),
        bounded_loader=lambda _story, _ref: [],
    ).adjudicate(
        _make_assembled(),
        _make_session(DiceHandling.AI_ROLLS),
        fighter,
        dice,
        provider=_FakeProvider(
            [_proposal(troll, blade, ability="dexterity").model_dump(mode="json")]
        ),
        story_id=_STORY_ID,
        originating_turn_id=_TURN_ID,
    )
    return result, dice


def _troll() -> TurnCreature:
    base = _creature(template=TROLL, hp=94)
    state = base.stored.state.model_copy(
        update={
            "hit_points": HitPoints(current=40, maximum=94, temporary=0),
            "usage_counters": (),
        }
    )
    return dataclasses.replace(
        base, stored=dataclasses.replace(base.stored, state=state)
    )


def _fight(troll: TurnCreature, fighter_id: Any) -> TurnCoordination:
    """A tracked fight between turns: its order is set, no turn is active."""
    document, _ = coordination.start_encounter(
        TurnCoordination(),
        (
            InitiativeEntry(subject=_me(troll), total=15),
            InitiativeEntry(
                subject=SubjectReference(kind="character", subject_id=fighter_id),
                total=10,
            ),
        ),
        encounter_id=uuid4(),
    )
    assert document.active is None
    return document


def test_a_slashing_attack_between_turns_of_a_fight_refuses_before_any_die() -> None:
    troll, armed = _troll(), _armed()
    with pytest.raises(AdjudicationRefusal) as caught:
        _scimitar_on(troll, armed, _fight(troll, armed[0].subject_id))
    assert caught.value.kind is RefusalKind.INVALID_SELECTION
    assert "once per turn" in caught.value.detail


def test_a_slashing_attack_outside_any_turn_or_fight_refuses_before_any_die() -> None:
    with pytest.raises(AdjudicationRefusal) as caught:
        _scimitar_on(_troll(), _armed(), TurnCoordination())
    assert caught.value.kind is RefusalKind.INVALID_SELECTION
    assert "once per turn" in caught.value.detail


def test_on_the_attackers_turn_the_same_attack_is_tallied_for_that_turn() -> None:
    """Control: the attack the two refusals stop lands in an active turn,
    and its Slashing is stamped with that turn."""
    from afterworlds.models.dnd5e_state import ActiveTurn

    armed = _armed()
    document = TurnCoordination(
        active=ActiveTurn(
            subject=SubjectReference(kind="character", subject_id=armed[0].subject_id),
            instance=3,
        ),
        next_instance=4,
    )
    result, dice = _scimitar_on(_troll(), armed, document)
    assert dice.roll.call_args_list != []
    [record] = result.proposals
    [tally] = [e for e in record.sheet_effects if e.target == "turn_slashing"]
    value = json.loads(tally.value_json)
    assert value["instance"] == 3 and value["taken"] > 0
