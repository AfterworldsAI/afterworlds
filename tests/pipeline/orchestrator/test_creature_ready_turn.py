"""A GameMaster creature's readied attack set off by the Sojourner's move
(issue #211 M2c, ADR-015b 15b-43 and 15b-44).

On its own turn the goblin at G8 readied its Shortbow for when anyone enters
D7. Kael's walk from B5 to E8 enters D7 on its second step: code checks the
trigger before any die and lists it for the GameMaster, who takes it (a
Reaction, which ends the Ready) or declines it (the Ready still holds). A hit
that changes Kael stops the move on D7, the square it was made as he
entered; on the move's last square it stops nothing.
"""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID, uuid4

import pytest

from afterworlds.mapper import coords, fixture
from afterworlds.mapper.models import Token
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
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.spatial_turn import DrawnRoute, _creature_readies_met
from afterworlds.services.dnd5e_state import coordination
from afterworlds.services.dnd5e_state.turn import TurnCreature
from tests.pipeline.orchestrator.test_encounter_movement import _kinds, _reader
from tests.pipeline.orchestrator.test_opportunity_attack_turn import (
    _deliver,
    _Pausing,
    _Reacting,
    _Sequences,
)
from tests.pipeline.orchestrator.test_spatial_turn import _facts, _make_rig, _Rig
from tests.pipeline.rpg.test_reactions import GOBLIN_TEMPLATE
from tests.pipeline.rpg.test_weapon_attacks import _creature

#: Kael's walk from B5: C6, D7 (15 ft from the goblin) and E8, never within
#: its reach.
WALK = ("B5", "C6", "D7", "E8")


def _setup(
    session_factory: Any,
    squares: tuple[str, ...],
    *,
    taken: bool = True,
    hits: bool = True,
    adjudication: type[_Reacting] = _Reacting,
    sequences: Any = None,
) -> tuple[_Rig, _Reacting, TurnCreature]:
    goblin = _creature(GOBLIN_TEMPLATE, hp=10)
    snapshot = fixture.build(
        fixture.FixtureRefs(goblin_ref=f"creature:{goblin.subject_id}"),
        with_hidden=False,
    )
    reacting = adjudication(session_factory, goblin, taken=taken, hits=hits)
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
    goblin_ref = SubjectReference(kind="creature", subject_id=goblin.subject_id)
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
                response=ReadyResponse(kind="attack", entry="Shortbow"),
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


def _document(rig: _Rig) -> TurnCoordination:
    with rig.session_factory() as s:
        return coordination.read(s, rig.story_id).document


def _goblin(goblin: TurnCreature) -> SubjectReference:
    return SubjectReference(kind="creature", subject_id=goblin.subject_id)


SET_UP = ["start_encounter", "begin", "ready", "end", "begin"]


@pytest.fixture()
def closing() -> Any:
    rigs: list[_Rig] = []
    yield rigs
    for rig in rigs:
        rig.orch.close()


def _walk(rig: _Rig) -> Any:
    result = rig.turn("I walk toward the mill.", DrawnRoute(squares=WALK))
    assert (
        result.disposition is PipelineDisposition.DELIVERED
    ), result.pipeline_error_summary
    return result


def test_a_readied_hit_stops_the_move_on_the_square_entered(
    session_factory: Any, closing: list[_Rig]
) -> None:
    rig, reacting, goblin = _setup(session_factory, ("D7",))
    closing.append(rig)
    _walk(rig)
    # The GameMaster saw the trigger, checked in code before any move.
    assert reacting.triggers is not None
    [trigger] = reacting.triggers
    assert trigger.kind == "ready" and coords.label(trigger.square) == "D7"
    listed = json.loads(reacting.ledger["rpg_opportunity_attacks"])
    [shown] = listed["opportunity_attacks"]
    assert shown["trigger_id"] == trigger.trigger_id
    assert shown["kind"] == "ready" and shown["range"] == ["within_normal_range"]
    facts = _facts(rig.seen.writer)
    assert facts["status"] == "stopped"
    assert facts["final_position"] == facts["interruption_point"] == "D7"
    assert facts["stopped_by"] == "a readied attack"
    assert facts["distance_travelled_ft"] == 10
    hero = rig.revisions()[-1].snapshot.token(fixture.HERO)
    assert hero is not None and coords.label(hero.square) == "D7"
    assert _kinds(rig) == [*SET_UP, "move", "reaction"]
    document = _document(rig)
    assert coordination.reaction_spent(document, _goblin(goblin))
    # Taking it ended the Ready.
    assert coordination.readied(document, _goblin(goblin)) is None


def test_a_readied_miss_lets_the_whole_move_through_and_ends_the_ready(
    session_factory: Any, closing: list[_Rig]
) -> None:
    rig, _, goblin = _setup(session_factory, ("D7",), hits=False)
    closing.append(rig)
    _walk(rig)
    facts = _facts(rig.seen.writer)
    assert facts["status"] == "completed" and facts["final_position"] == "E8"
    assert _kinds(rig) == [*SET_UP, "move", "reaction"]
    assert coordination.readied(_document(rig), _goblin(goblin)) is None


def test_a_declined_ready_still_holds(
    session_factory: Any, closing: list[_Rig]
) -> None:
    rig, _, goblin = _setup(session_factory, ("D7",), taken=False, hits=False)
    closing.append(rig)
    _walk(rig)
    assert _facts(rig.seen.writer)["final_position"] == "E8"
    assert _kinds(rig) == [*SET_UP, "move"]
    document = _document(rig)
    assert not coordination.reaction_spent(document, _goblin(goblin))
    assert coordination.readied(document, _goblin(goblin)) is not None


def test_a_readied_hit_on_the_last_square_stops_nothing(
    session_factory: Any, closing: list[_Rig]
) -> None:
    rig, reacting, goblin = _setup(session_factory, ("E8",))
    closing.append(rig)
    _walk(rig)
    assert reacting.triggers is not None
    [trigger] = reacting.triggers
    assert trigger.last
    facts = _facts(rig.seen.writer)
    assert facts["status"] == "completed" and facts["final_position"] == "E8"
    assert _kinds(rig) == [*SET_UP, "move", "reaction"]
    assert coordination.readied(_document(rig), _goblin(goblin)) is None


def test_a_walk_that_stays_out_of_the_squares_sets_off_nothing(
    session_factory: Any, closing: list[_Rig]
) -> None:
    rig, reacting, goblin = _setup(session_factory, ("A1",))
    closing.append(rig)
    _walk(rig)
    assert not reacting.triggers
    assert "rpg_opportunity_attacks" not in reacting.ledger
    assert _facts(rig.seen.writer)["final_position"] == "E8"
    assert coordination.readied(_document(rig), _goblin(goblin)) is not None


def test_keeping_going_after_a_readied_hit_walks_on_from_the_square_entered(
    session_factory: Any, closing: list[_Rig]
) -> None:
    sequences = _Sequences()
    rig, _, _ = _setup(
        session_factory, ("D7",), adjudication=_Pausing, sequences=sequences
    )
    closing.append(rig)
    _walk(rig)
    start = sequences.started
    assert start is not None and start.continuation is not None
    rest = start.continuation
    assert rest.travelled[rest.paused_at] == "D7"
    assert rest.remaining(None)[0] == ("D7", "E8")
    hero = rig.revisions()[-1].snapshot.token(fixture.HERO)
    assert hero is not None and coords.label(hero.square) == "D7"
    assert _deliver(rig, sequences, None) is PipelineDisposition.DELIVERED
    facts = _facts(rig.seen.writer)
    assert facts["status"] == "completed" and facts["final_position"] == "E8"
    assert facts["distance_travelled_ft"] == 5
    hero = rig.revisions()[-1].snapshot.token(fixture.HERO)
    assert hero is not None and coords.label(hero.square) == "E8"


# -- a GameMaster creature's own route into another side's Ready ----------------


def test_a_creature_route_into_another_side_s_ready_is_refused() -> None:
    goblin, wolf = _creature(GOBLIN_TEMPLATE, hp=10), _creature(GOBLIN_TEMPLATE, hp=10)
    goblin_ref, wolf_ref = _goblin(goblin), _goblin(wolf)
    doc, _ = coordination.start_encounter(
        TurnCoordination(),
        (
            InitiativeEntry(subject=wolf_ref, total=15),
            InitiativeEntry(subject=goblin_ref, total=9),
        ),
        encounter_id=uuid4(),
    )
    doc, _ = coordination.apply_edge(doc, "begin", wolf_ref, begun_this_turn=False)
    doc, _ = coordination.ready(
        doc,
        ReadiedAction(
            reactor=wolf_ref,
            trigger=ReadyTrigger(squares=("F8",)),
            response=ReadyResponse(kind="attack", entry="Scimitar"),
        ),
    )
    mover = Token(
        token_id="goblin", glyph="G", ref="creature:x", side="hostile", square=(6, 7)
    )
    ally = Token(
        token_id="ally", glyph="A", ref="creature:y", side="party", square=(5, 6)
    )
    friend = ally.model_copy(update={"side": "hostile"})
    route = ((6, 7), (5, 7), (4, 7))
    with pytest.raises(AdjudicationRefusal) as caught:
        _creature_readies_met(mover, goblin, route, doc, [(ally, wolf_ref, wolf)])
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    # Its own side's Ready, or a route that stays out, is let through.
    _creature_readies_met(mover, goblin, route, doc, [(friend, wolf_ref, wolf)])
    _creature_readies_met(
        mover, goblin, ((6, 7), (6, 8)), doc, [(ally, wolf_ref, wolf)]
    )
