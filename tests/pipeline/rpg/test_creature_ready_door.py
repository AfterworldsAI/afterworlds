"""A GameMaster creature's readied door, shut on the Sojourner's move (issue
#211 M2c, ADR-015b 15b-38 and 15b-43).

On its own turn the goblin, standing at F9 beside an open gate on the line
between E8 and F8, readied shutting the gate for when someone enters E8.
Kael's walk from B5 enters E8 and goes through the gate to G8: code finds
the trigger before any die, and the GameMaster shuts the gate
(``close_door`` naming the goblin) or declines. A gate shut across the rest
of the route changes the move as a hit would: it stops where Kael entered
E8, and the Sojourner chooses whether to keep going.
"""

from __future__ import annotations

from typing import Any
from uuid import uuid4

import pytest

from afterworlds.mapper import fixture
from afterworlds.mapper.models import Edge, Feature, Snapshot, Square
from afterworlds.models.dnd5e_state import (
    InitiativeEntry,
    ReadiedAction,
    ReadyResponse,
    ReadyTrigger,
    SubjectReference,
    TurnCoordination,
)
from afterworlds.models.enums import DiceHandling, RollVisibility
from afterworlds.models.rpg import ResolvedAdjudicationRecord
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.movement import _player_reason
from afterworlds.pipeline.rpg.reactions import (
    can_shut,
    crosses,
    is_offer,
    material,
    ready_trigger_id,
    ready_triggers,
    touching,
)
from afterworlds.services.dnd5e_state import coordination
from afterworlds.services.dnd5e_state.turn import TurnCharacter, TurnCreature
from tests.pipeline.rpg.test_adjudication_service import (
    _STORY_ID,
    _TURN_ID,
    _FakeProvider,
    _make_assembled,
    _make_session,
)
from tests.pipeline.rpg.test_opportunity_attacks import HERO, _decline, _service
from tests.pipeline.rpg.test_opportunity_attacks import _ref as as_ref
from tests.pipeline.rpg.test_reactions import GOBLIN_TEMPLATE
from tests.pipeline.rpg.test_weapon_attacks import _creature, _dice

GATE = "gate"
#: Kael's walk from B5: C6, D7, E8, then through the gate to F8 and G8.
WALK: tuple[Square, ...] = ((1, 4), (2, 5), (3, 6), (4, 7), (5, 7), (6, 7))
#: The goblin beside the gate, at F9.
BESIDE: Square = (5, 8)


def _ref(subject: TurnCharacter | TurnCreature) -> SubjectReference:
    return SubjectReference.model_validate(as_ref(subject))


def _gate(state: str = "open") -> Feature:
    return Feature(
        feature_id=GATE,
        kind="door",
        label="gate",
        edge=Edge(orient="v", col=5, row=7),
        state=state,  # type: ignore[arg-type]
        fits="medium",
        blocks_sight="full",
    )


def _yard(
    goblin: TurnCreature,
    *,
    at: Square = BESIDE,
    gate: str = "open",
    dark: bool = False,
) -> Snapshot:
    snap = fixture.build(
        fixture.FixtureRefs(
            hero_ref=f"character:{HERO.subject_id}",
            goblin_ref=f"creature:{goblin.subject_id}",
        ),
        with_hidden=False,
    )
    areas = tuple(
        a.model_copy(update={"indoors": True}) if dark and a.area_id == "yard" else a
        for a in snap.areas
    )
    return snap.model_copy(
        update={
            "areas": areas,
            "features": (*snap.features, _gate(gate)),
            "tokens": tuple(
                (
                    t.model_copy(update={"square": at})
                    if t.token_id == fixture.GOBLIN
                    else t
                )
                for t in snap.tokens
            ),
        }
    )


def _held(goblin: TurnCreature, squares: tuple[str, ...]) -> TurnCoordination:
    """The goblin went first and readied shutting the gate; Kael's turn has
    begun."""
    doc, _ = coordination.start_encounter(
        TurnCoordination(),
        (
            InitiativeEntry(subject=_ref(goblin), total=20),
            InitiativeEntry(subject=_ref(HERO), total=10),
        ),
        encounter_id=uuid4(),
    )
    doc, _ = coordination.apply_edge(doc, "begin", _ref(goblin), begun_this_turn=False)
    doc, _ = coordination.ready(
        doc,
        ReadiedAction(
            reactor=_ref(goblin),
            trigger=ReadyTrigger(squares=squares),
            response=ReadyResponse(kind="close_door", door_id=GATE),
        ),
    )
    doc, _ = coordination.apply_edge(doc, "end", _ref(goblin), begun_this_turn=True)
    doc, _ = coordination.apply_edge(doc, "begin", _ref(HERO), begun_this_turn=False)
    return doc


def _triggers(
    goblin: TurnCreature,
    squares: tuple[str, ...] = ("E8",),
    *,
    at: Square = BESIDE,
    gate: str = "open",
    travelled: tuple[Square, ...] = WALK,
    dark: bool = False,
) -> tuple[Any, ...]:
    return ready_triggers(
        _yard(goblin, at=at, gate=gate, dark=dark),
        mover_token=fixture.HERO,
        mover_ref=_ref(HERO),
        mover=HERO,
        travelled=travelled,
        document=_held(goblin, squares),
        creatures={fixture.GOBLIN: goblin},
    )


# -- where the move sets it off ------------------------------------------------


def test_entering_the_squares_sets_off_the_readied_door() -> None:
    goblin = _creature(GOBLIN_TEMPLATE, hp=10)
    [trigger] = _triggers(goblin)
    assert trigger.trigger_id == ready_trigger_id(fixture.GOBLIN, 3, (4, 7))
    assert (trigger.kind, trigger.step, trigger.door_id) == ("ready", 3, GATE)
    assert trigger.on_entry and not trigger.last
    assert trigger.entries == () and trigger.bars
    shown = trigger.ledger()
    assert shown["response"] == "close_door" and shown["door"] == GATE
    assert shown["door_across_route"] is True
    assert "range" not in shown


def test_a_door_the_rest_of_the_route_doesn_t_cross_bars_nothing() -> None:
    goblin = _creature(GOBLIN_TEMPLATE, hp=10)
    [trigger] = _triggers(goblin, ("F8",))
    assert trigger.step == 4 and not trigger.bars


def test_a_shut_door_can_t_be_shut_as_the_mover_enters() -> None:
    goblin = _creature(GOBLIN_TEMPLATE, hp=10)
    # Kael opens the shut gate from E8, after entering it: the gate is still
    # shut as he enters, so there is nothing to shut.
    assert _triggers(goblin, gate="closed") == ()


def test_a_door_out_of_the_creature_s_reach_never_fires() -> None:
    goblin = _creature(GOBLIN_TEMPLATE, hp=10)
    assert _triggers(goblin, at=(6, 8)) == ()


def test_a_door_that_can_t_be_shut_is_passed_over_before_any_darkness() -> None:
    # Codex round 1: a door shut, or out of the creature's reach, can't be
    # shut whatever the creature sees, so a dark yard doesn't refuse the move.
    goblin = _creature(GOBLIN_TEMPLATE, hp=10)
    assert _triggers(goblin, gate="closed", dark=True) == ()
    assert _triggers(goblin, at=(6, 8), dark=True) == ()
    # One it could shut still turns on whether it sees the mover there.
    with pytest.raises(AdjudicationRefusal) as caught:
        _triggers(goblin, dark=True)
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert "E8" in str(caught.value)


def test_a_spent_reaction_sets_off_nothing() -> None:
    goblin = _creature(GOBLIN_TEMPLATE, hp=10)
    doc, _ = coordination.take_reaction(_held(goblin, ("E8",)), _ref(goblin))
    assert (
        ready_triggers(
            _yard(goblin),
            mover_token=fixture.HERO,
            mover_ref=_ref(HERO),
            mover=HERO,
            travelled=WALK,
            document=doc,
            creatures={fixture.GOBLIN: goblin},
        )
        == ()
    )


def test_a_door_s_reach_is_the_squares_its_line_touches() -> None:
    # The line between E8 and F8 touches them and the squares above and
    # below each.
    assert touching(((4, 7), (5, 7))) == {
        (4, 6),
        (4, 7),
        (4, 8),
        (5, 6),
        (5, 7),
        (5, 8),
    }
    # A line between two squares one above the other runs left to right.
    assert touching(((2, 3), (2, 4))) == {
        (1, 3),
        (2, 3),
        (3, 3),
        (1, 4),
        (2, 4),
        (3, 4),
    }


def test_can_shut_needs_the_door_open_and_the_mover_not_across_it() -> None:
    goblin = _creature(GOBLIN_TEMPLATE, hp=10)
    snap = _yard(goblin)
    shutter = snap.token(fixture.GOBLIN)
    mover = snap.token(fixture.HERO)
    assert shutter is not None and mover is not None
    assert can_shut(snap, GATE, shutter, mover, (4, 7), set())
    assert not can_shut(snap, "barrels", shutter, mover, (4, 7), set())
    assert not can_shut(snap, "nowhere", shutter, mover, (4, 7), set())
    shut = _yard(goblin, gate="closed")
    assert not can_shut(shut, GATE, shutter, mover, (4, 7), set())
    # A door the move opened on its way there is open.
    assert can_shut(shut, GATE, shutter, mover, (4, 7), {GATE})


def test_crosses_follows_the_mover_s_steps() -> None:
    goblin = _creature(GOBLIN_TEMPLATE, hp=10)
    snap = _yard(goblin)
    mover = snap.token(fixture.HERO)
    assert mover is not None
    assert crosses(snap, GATE, mover, WALK[3:])
    assert crosses(snap, GATE, mover, ((5, 7), (4, 7)))
    assert not crosses(snap, GATE, mover, WALK[4:])
    assert not crosses(snap, GATE, mover, WALK[:4])
    assert not crosses(snap, "barrels", mover, WALK)


def test_a_door_shut_in_the_way_is_said_plainly() -> None:
    assert _player_reason("door_shut:ready:goblin:3:E8") == "a door shut in the way"


# -- the GameMaster's decision --------------------------------------------------


def _shut(goblin: TurnCreature, trigger: str, **over: Any) -> dict[str, Any]:
    return {
        "check_label": "The goblin slams the gate",
        "subsystem_tag": "interaction",
        "visibility": RollVisibility.SHOWN.value,
        "operation": "close_door",
        "subject": as_ref(goblin),
        "reaction_to": trigger,
        **over,
    }


def _on_the_move(
    squares: tuple[str, ...], proposals: Any, *, sequences: bool = False
) -> tuple[Any, Any, Any]:
    goblin = _creature(GOBLIN_TEMPLATE, hp=10)
    [trigger] = _triggers(goblin, squares)
    dice = _dice((18,), (3,))
    result = _service(_held(goblin, squares), [goblin]).adjudicate(
        _make_assembled(),
        _make_session(DiceHandling.AI_ROLLS),
        HERO,
        dice,
        provider=_FakeProvider(proposals(goblin, trigger.trigger_id)),
        story_id=_STORY_ID,
        originating_turn_id=_TURN_ID,
        sequences=sequences,
        triggers=(trigger,),
    )
    return result, trigger, dice


def test_shutting_it_across_the_route_stops_the_move_where_it_was_entered() -> None:
    result, trigger, dice = _on_the_move(("E8",), lambda g, t: [_shut(g, t)])
    assert dice.calls == []
    [record] = result.proposals
    assert record.door_closed == GATE
    assert record.reaction is not None and record.reaction.taken
    assert record.reaction.bars_route is True
    assert record.reaction.reactor.kind == "creature"
    assert result.stopped_by == trigger.trigger_id


def test_shutting_it_across_the_route_asks_the_sojourner_to_keep_going() -> None:
    result, _, _ = _on_the_move(("E8",), lambda g, t: [_shut(g, t)], sequences=True)
    assert result.sequence is not None
    snapshot, _, _ = result.sequence.pause.decision
    assert [o.option_id for o in snapshot.options] == ["keep_going", "stop"]


def test_shutting_a_door_off_the_route_stops_nothing() -> None:
    result, _, _ = _on_the_move(("F8",), lambda g, t: [_shut(g, t)], sequences=True)
    assert result.sequence is None
    [record] = result.proposals
    assert record.door_closed == GATE
    assert record.reaction is not None and record.reaction.taken
    assert not record.reaction.bars_route
    assert result.stopped_by is None


def test_a_declined_door_stays_open() -> None:
    result, _, dice = _on_the_move(("E8",), lambda g, t: [_decline(g, t)])
    assert dice.calls == []
    [record] = result.proposals
    assert record.door_closed is None
    assert record.reaction is not None and not record.reaction.taken
    assert result.stopped_by is None


@pytest.mark.parametrize(
    "decision",
    [
        # Its readied response is the door, not an attack.
        lambda g, t: {
            "check_label": "The goblin shoots instead",
            "subsystem_tag": "attack",
            "visibility": RollVisibility.SHOWN.value,
            "operation": "creature_attack",
            "creature_attack": {
                "attacker": as_ref(g),
                "entry": "Shortbow",
                "target": as_ref(HERO),
                "range": "within_normal_range",
                "cover": "none",
                "attacker_light": "bright",
                "target_light": "bright",
                "hostiles_within_5_feet": [],
            },
            "reaction_to": t,
        },
        # The door is shut by the creature that readied it, named.
        lambda g, t: {**_shut(g, t), "subject": None},
        lambda g, t: {**_shut(g, t), "subject": as_ref(HERO)},
    ],
)
def test_the_door_is_shut_by_its_creature_only(decision: Any) -> None:
    with pytest.raises(AdjudicationRefusal) as caught:
        _on_the_move(("E8",), lambda g, t: [decision(g, t)])
    assert caught.value.kind is RefusalKind.INVALID_SELECTION


def test_a_creature_s_door_names_nothing_else() -> None:
    with pytest.raises(AdjudicationRefusal) as caught:
        _on_the_move(
            ("E8",),
            lambda g, t: [
                _shut(
                    g,
                    t,
                    ready={
                        "squares": ["E8"],
                        "response": "close_door",
                        "door_id": GATE,
                    },
                )
            ],
        )
    assert caught.value.kind is RefusalKind.INVALID_SELECTION


def test_a_creature_s_door_answers_a_trigger_on_offer() -> None:
    with pytest.raises(AdjudicationRefusal):
        _on_the_move(("E8",), lambda g, t: [_shut(g, "ready:goblin:9:Z9")])


def test_a_creature_s_door_is_not_the_sojourner_s_offer() -> None:
    from afterworlds.models.rpg import RollProposal

    goblin = _creature(GOBLIN_TEMPLATE, hp=10)
    theirs = RollProposal.model_validate(_shut(goblin, "ready:goblin:3:E8"))
    assert not is_offer(theirs)
    offer = RollProposal.model_validate(
        {**_shut(goblin, "ready:goblin"), "subject": None}
    )
    assert is_offer(offer)


def test_a_door_shut_across_the_route_is_material() -> None:
    result, _, _ = _on_the_move(("E8",), lambda g, t: [_shut(g, t)])
    [taken] = result.proposals
    assert taken.reaction is not None

    def record(bars: bool | None, taken_: bool = True) -> ResolvedAdjudicationRecord:
        assert taken.reaction is not None
        reaction = taken.reaction.model_copy(
            update={"bars_route": bars, "taken": taken_}
        )
        return taken.model_copy(update={"reaction": reaction})

    mover = _ref(HERO)
    assert material(record(True), mover)
    assert not material(record(None), mover)
    assert not material(record(False), mover)
    assert not material(record(True, taken_=False), mover)
