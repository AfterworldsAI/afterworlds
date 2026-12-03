"""A GameMaster creature's readied door shut on the Sojourner's move,
through the Turn (issue #211 M2c, ADR-015b 15b-38 and 15b-43).

On its own turn the goblin, at F9 beside the open gate on the line between
E8 and F8, readied shutting the gate for when anyone enters a square it
names. Kael walks from B5 through the gate to G8. Shut as he enters E8, the
gate bars the rest of his route: the move stops on E8 with the gate shut,
and he may keep going, opening it again with his one free door. Shut behind
him as he enters F8, it bars nothing: the move goes on and the gate stands
shut after it.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

import pytest

from afterworlds.mapper import coords, fixture
from afterworlds.mapper.models import Edge, Feature, Snapshot
from afterworlds.models.dnd5e_state import (
    InitiativeEntry,
    ReadiedAction,
    ReadyResponse,
    ReadyTrigger,
    SubjectReference,
    TurnCoordination,
)
from afterworlds.models.rpg import SubjectRef
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg.models import AdjudicationPassResult, PlayerInputRequired
from afterworlds.pipeline.rpg.spatial_turn import DrawnRoute
from afterworlds.pipeline.rpg.steps import SequenceStart
from afterworlds.services.dnd5e_state import coordination
from afterworlds.services.dnd5e_state.turn import TurnCreature
from tests.pipeline.orchestrator.test_encounter_movement import _kinds, _reader
from tests.pipeline.orchestrator.test_opportunity_attack_turn import (
    _deliver,
    _Reacting,
    _Sequences,
)
from tests.pipeline.orchestrator.test_spatial_turn import _facts, _make_rig, _Rig
from tests.pipeline.rpg.test_reactions import GOBLIN_TEMPLATE
from tests.pipeline.rpg.test_weapon_attacks import _creature

GATE = "gate"
#: Kael's walk from B5: C6, D7, E8, then through the gate to F8 and G8.
WALK = ("B5", "C6", "D7", "E8", "F8", "G8")
#: The same walk by way of a closed wicket between B5 and C5, which Kael
#: opens with his one free door.
BY_THE_WICKET = ("B5", "C5", "D6", "E7", "E8", "F8", "G8")


class _Shutting(_Reacting):
    """Adjudication that decides the goblin's readied door: shut (as the
    rule service records it, barring the rest of the route when the trigger
    says so) or declined."""

    def adjudicate(self, ctx: Any, _state: Any, sheet: Any, *_: Any, **kw: Any) -> Any:
        decided = super().adjudicate(ctx, _state, sheet, **kw)
        if not self.triggers or not self.taken:
            return decided
        [trigger] = self.triggers
        [record] = decided.proposals
        assert record.reaction is not None
        shut = record.model_copy(
            update={
                "door_closed": trigger.door_id,
                "reaction": record.reaction.model_copy(
                    update={"bars_route": True if trigger.bars else None}
                ),
            }
        )
        return decided.model_copy(
            update={
                "proposals": (shut,),
                "stopped_by": trigger.trigger_id if trigger.bars else None,
            }
        )


class _AskingOn(_Shutting):
    """As :class:`_Shutting`, with the shut gate asking the Sojourner
    whether to keep going (ADR-015b 15b-45)."""

    def adjudicate(self, ctx: Any, _state: Any, sheet: Any, *_: Any, **kw: Any) -> Any:
        decided = super().adjudicate(ctx, _state, sheet, **kw)
        assert self.triggers
        [trigger] = self.triggers
        start = SequenceStart(
            sequence_id=uuid4(),
            proposals=(),
            reads={},
            gm_cheating=False,
            player_rolls=True,
            # The shut gate resolved before the pause, with its Turn.
            records=tuple(decided.proposals),
            steps=(),
            pause=PlayerInputRequired(
                decision=(SimpleNamespace(prompt="Keep going, or stop here?"), 0, 0)
            ),
        )
        return AdjudicationPassResult(
            proposals=decided.proposals,
            writer_views=(*decided.writer_views, start.announcement()),
            coordination=decided.coordination,
            sequence=start,
            stopped_by=trigger.trigger_id,
        )


def _gate(edge: Edge, state: str, feature_id: str = GATE) -> Feature:
    return Feature(
        feature_id=feature_id,
        kind="door",
        label=feature_id,
        edge=edge,
        state=state,  # type: ignore[arg-type]
        fits="medium",
        blocks_sight="full",
    )


def _setup(
    session_factory: Any,
    squares: tuple[str, ...],
    *,
    taken: bool = True,
    adjudication: type[_Reacting] = _Shutting,
    sequences: Any = None,
    wicket: bool = False,
) -> tuple[_Rig, _Reacting, TurnCreature]:
    goblin = _creature(GOBLIN_TEMPLATE, hp=10)
    built = fixture.build(
        fixture.FixtureRefs(goblin_ref=f"creature:{goblin.subject_id}"),
        with_hidden=False,
    )
    doors = [_gate(Edge(orient="v", col=5, row=7), "open")]
    if wicket:
        doors.append(_gate(Edge(orient="v", col=2, row=4), "closed", "wicket"))
    snapshot = built.model_copy(
        update={
            "features": (*built.features, *doors),
            "tokens": tuple(
                (
                    t.model_copy(update={"square": (5, 8)})
                    if t.token_id == fixture.GOBLIN
                    else t
                )
                for t in built.tokens
            ),
        }
    )
    reacting = adjudication(session_factory, goblin, taken=taken, hits=taken)
    holder: dict[str, Any] = {}

    def load(_story: UUID, ref: SubjectRef) -> Any:
        if ref.kind == "creature":
            assert ref.subject_id == goblin.subject_id
            return goblin
        return holder["rig"].sheet

    rig = _make_rig(
        session_factory,
        snapshot,
        coordination_reader=_reader(session_factory),
        adjudication=reacting,
        subject_loader=load,
        sequences=sequences,
    )
    holder["rig"] = rig
    reacting.story_id = rig.story_id
    hero = SubjectReference(kind="character", subject_id=rig.sheet.sheet_id)
    goblin_ref = _goblin(goblin)
    with session_factory() as s:
        read = coordination.read(s, rig.story_id)
        doc, start = coordination.start_encounter(
            read.document,
            (
                InitiativeEntry(subject=goblin_ref, total=15),
                InitiativeEntry(subject=hero, total=9),
            ),
            encounter_id=uuid4(),
        )
        doc, begin = coordination.apply_edge(
            doc, "begin", goblin_ref, begun_this_turn=False
        )
        doc, ready = coordination.ready(
            doc,
            ReadiedAction(
                reactor=goblin_ref,
                trigger=ReadyTrigger(squares=squares),
                response=ReadyResponse(kind="close_door", door_id=GATE),
            ),
        )
        doc, end = coordination.apply_edge(doc, "end", goblin_ref, begun_this_turn=True)
        doc, kael = coordination.apply_edge(doc, "begin", hero, begun_this_turn=False)
        coordination.commit(
            s,
            read,
            doc,
            (start, begin, ready, end, kael),
            turn_id=uuid4(),
            now="t",
        )
        s.commit()
    return rig, reacting, goblin


def _goblin(goblin: TurnCreature) -> SubjectReference:
    return SubjectReference(kind="creature", subject_id=goblin.subject_id)


def _document(rig: _Rig) -> TurnCoordination:
    with rig.session_factory() as s:
        return coordination.read(s, rig.story_id).document


def _map(rig: _Rig) -> Snapshot:
    return rig.revisions()[-1].snapshot


def _gate_state(rig: _Rig, feature_id: str = GATE) -> str:
    [door] = [f for f in _map(rig).features if f.feature_id == feature_id]
    return door.state


def _hero_at(rig: _Rig) -> str:
    hero = _map(rig).token(fixture.HERO)
    assert hero is not None and hero.square is not None
    return coords.label(hero.square)


SET_UP = ["start_encounter", "begin", "ready", "end", "begin"]


@pytest.fixture()
def closing() -> Any:
    rigs: list[_Rig] = []
    yield rigs
    for rig in rigs:
        rig.orch.close()


def _walk(rig: _Rig, squares: tuple[str, ...] = WALK) -> Any:
    result = rig.turn("I head through the gate.", DrawnRoute(squares=squares))
    assert (
        result.disposition is PipelineDisposition.DELIVERED
    ), result.pipeline_error_summary
    return result


def test_a_gate_shut_across_the_route_stops_the_move_where_it_was_entered(
    session_factory: Any, closing: list[_Rig]
) -> None:
    rig, reacting, goblin = _setup(session_factory, ("E8",))
    closing.append(rig)
    _walk(rig)
    assert reacting.triggers is not None
    [trigger] = reacting.triggers
    assert trigger.door_id == GATE and trigger.bars
    assert coords.label(trigger.square) == "E8"
    facts = _facts(rig.seen.writer)
    assert facts["status"] == "stopped"
    assert facts["final_position"] == facts["interruption_point"] == "E8"
    assert facts["stopped_by"] == "a door shut in the way"
    assert facts["distance_travelled_ft"] == 15
    assert _hero_at(rig) == "E8" and _gate_state(rig) == "closed"
    assert _kinds(rig) == [*SET_UP, "move", "reaction"]
    document = _document(rig)
    assert coordination.reaction_spent(document, _goblin(goblin))
    assert coordination.readied(document, _goblin(goblin)) is None


def test_a_gate_shut_behind_the_mover_bars_nothing(
    session_factory: Any, closing: list[_Rig]
) -> None:
    rig, reacting, goblin = _setup(session_factory, ("F8",))
    closing.append(rig)
    _walk(rig)
    assert reacting.triggers is not None
    [trigger] = reacting.triggers
    assert trigger.door_id == GATE and not trigger.bars
    facts = _facts(rig.seen.writer)
    assert facts["status"] == "completed" and facts["final_position"] == "G8"
    assert _hero_at(rig) == "G8" and _gate_state(rig) == "closed"
    assert coordination.readied(_document(rig), _goblin(goblin)) is None


def test_a_declined_door_stays_open_and_the_ready_still_holds(
    session_factory: Any, closing: list[_Rig]
) -> None:
    rig, _, goblin = _setup(session_factory, ("E8",), taken=False)
    closing.append(rig)
    _walk(rig)
    assert _facts(rig.seen.writer)["final_position"] == "G8"
    assert _hero_at(rig) == "G8" and _gate_state(rig) == "open"
    assert _kinds(rig) == [*SET_UP, "move"]
    document = _document(rig)
    assert not coordination.reaction_spent(document, _goblin(goblin))
    assert coordination.readied(document, _goblin(goblin)) is not None


def test_keeping_going_opens_the_gate_again_and_walks_on(
    session_factory: Any, closing: list[_Rig]
) -> None:
    sequences = _Sequences()
    rig, _, _ = _setup(
        session_factory, ("E8",), adjudication=_AskingOn, sequences=sequences
    )
    closing.append(rig)
    _walk(rig)
    start = sequences.started
    assert start is not None and start.continuation is not None
    rest = start.continuation
    assert rest.travelled[rest.paused_at] == "E8"
    assert _hero_at(rig) == "E8" and _gate_state(rig) == "closed"
    assert _deliver(rig, sequences, None) is PipelineDisposition.DELIVERED
    facts = _facts(rig.seen.writer)
    assert facts["status"] == "completed" and facts["final_position"] == "G8"
    assert _hero_at(rig) == "G8" and _gate_state(rig) == "open"


def test_keeping_going_with_the_free_door_spent_stops_at_the_gate(
    session_factory: Any, closing: list[_Rig]
) -> None:
    sequences = _Sequences()
    rig, _, _ = _setup(
        session_factory,
        ("E8",),
        adjudication=_AskingOn,
        sequences=sequences,
        wicket=True,
    )
    closing.append(rig)
    _walk(rig, BY_THE_WICKET)
    assert _hero_at(rig) == "E8" and _gate_state(rig) == "closed"
    assert _gate_state(rig, "wicket") == "open"
    assert _deliver(rig, sequences, None) is PipelineDisposition.DELIVERED
    # The wicket used his one free door: the gate stays shut, and he stays.
    assert _hero_at(rig) == "E8" and _gate_state(rig) == "closed"
    facts = _facts(rig.seen.writer)
    assert facts["status"] == "stopped" and facts["final_position"] == "E8"
    assert facts["distance_travelled_ft"] == 0
    assert facts["stopped_by"] == "second door needs an action"
