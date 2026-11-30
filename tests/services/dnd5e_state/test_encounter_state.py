"""Issue #211 M2, ADR-015b 15b-48 — encounter state on the actor-turn
coordination: the recorded Initiative order, whose combatant turn is next,
movement spent in the active turn, a combatant leaving, and encounter end.
Every change is an appended event the document replays from."""

from __future__ import annotations

from uuid import uuid4

import pytest
import sqlalchemy as sa

from afterworlds.models.dnd5e_state import (
    Encounter,
    InitiativeEntry,
    ReactionSpent,
    SubjectReference,
    TurnBoundEnd,
    TurnCoordination,
)
from afterworlds.persistence.orm.dnd5e_state import RpgTurnEdgeORM
from afterworlds.services.dnd5e_state import coordination
from afterworlds.services.dnd5e_state.coordination import (
    EdgeRefused,
    apply_edge,
    end_encounter,
    leave,
    reaction_spent,
    record_move,
    spent_ft,
    start_encounter,
    take_reaction,
)
from tests.services.dnd5e_state.conftest import NOW, Table, new_story

FIGHTER = SubjectReference(kind="character", subject_id=uuid4())
GOBLIN = SubjectReference(kind="creature", subject_id=uuid4())
WOLF = SubjectReference(kind="creature", subject_id=uuid4())
ORDER = (
    InitiativeEntry(subject=GOBLIN, total=17),
    InitiativeEntry(subject=FIGHTER, total=12),
    InitiativeEntry(subject=WOLF, total=12),
)
EID = uuid4()


def _started() -> TurnCoordination:
    doc, _ = start_encounter(TurnCoordination(), ORDER, encounter_id=EID)
    return doc


def _turn(doc: TurnCoordination, subject: SubjectReference) -> TurnCoordination:
    doc, _ = apply_edge(doc, "begin", subject, begun_this_turn=False)
    return doc


def _end(doc: TurnCoordination, subject: SubjectReference) -> TurnCoordination:
    doc, _ = apply_edge(doc, "end", subject, begun_this_turn=False)
    return doc


def test_a_turn_begins_only_for_the_next_combatant_and_rounds_wrap() -> None:
    doc = _started()
    assert doc.encounter is not None and doc.encounter.round == 1
    with pytest.raises(EdgeRefused, match="next in the Initiative order"):
        _turn(doc, FIGHTER)
    for subject in (GOBLIN, FIGHTER, WOLF):
        doc = _end(_turn(doc, subject), subject)
    assert doc.encounter is not None
    assert (doc.encounter.upcoming, doc.encounter.round) == (0, 2)
    with pytest.raises(EdgeRefused):
        _turn(doc, WOLF)
    doc = _turn(doc, GOBLIN)
    assert doc.active is not None and doc.active.subject == GOBLIN


def test_movement_spent_accrues_in_the_active_turn_and_resets_on_the_next() -> None:
    doc = _turn(_started(), GOBLIN)
    with pytest.raises(EdgeRefused, match="not"):
        record_move(doc, FIGHTER, 5)
    with pytest.raises(EdgeRefused):
        spent_ft(doc, FIGHTER)
    doc = _end(doc, GOBLIN)
    doc = _turn(doc, FIGHTER)
    assert spent_ft(doc, FIGHTER) == 0
    doc, event = record_move(doc, FIGHTER, 15)
    doc, _ = record_move(doc, FIGHTER, 10)
    assert spent_ft(doc, FIGHTER) == 25
    assert event.payload == {"feet": 15} and event.instance == 2
    with pytest.raises(EdgeRefused):
        record_move(doc, FIGHTER, -5)
    doc = _turn(_end(doc, FIGHTER), WOLF)
    assert spent_ft(doc, WOLF) == 0
    # Outside an encounter nothing is priced or recorded.
    assert spent_ft(TurnCoordination(), FIGHTER) is None
    with pytest.raises(EdgeRefused):
        record_move(_turn(TurnCoordination(), FIGHTER), FIGHTER, 5)


@pytest.mark.parametrize(
    ("before", "leaver", "next_up", "round_"),
    [
        # The leaver came earlier in the round: the same combatant is next.
        ((GOBLIN,), GOBLIN, FIGHTER, 1),
        # The leaver is next: the one after it is.
        ((GOBLIN,), FIGHTER, WOLF, 1),
        # The leaver was the last left in the round: a new round starts.
        ((GOBLIN, FIGHTER), WOLF, GOBLIN, 2),
    ],
)
def test_a_combatant_leaves_and_the_same_turn_stays_next(
    before: tuple[SubjectReference, ...],
    leaver: SubjectReference,
    next_up: SubjectReference,
    round_: int,
) -> None:
    doc = _started()
    for subject in before:
        doc = _end(_turn(doc, subject), subject)
    doc, event = leave(doc, leaver)
    assert event.kind == "leave" and event.subject == leaver
    assert doc.encounter is not None
    assert doc.encounter.next_subject == next_up and doc.encounter.round == round_
    assert leaver not in [e.subject for e in doc.encounter.order]


def test_illegal_encounter_events_refuse() -> None:
    doc = _started()
    with pytest.raises(EdgeRefused, match="already"):
        start_encounter(doc, ORDER, encounter_id=uuid4())
    active = _turn(TurnCoordination(), FIGHTER)
    with pytest.raises(EdgeRefused, match="still active"):
        start_encounter(active, ORDER, encounter_id=uuid4())
    with pytest.raises(EdgeRefused, match="not an Initiative order"):
        start_encounter(TurnCoordination(), tuple(reversed(ORDER)), encounter_id=EID)
    with pytest.raises(EdgeRefused, match="no encounter"):
        end_encounter(TurnCoordination())
    with pytest.raises(EdgeRefused, match="still active"):
        end_encounter(_turn(doc, GOBLIN))
    with pytest.raises(EdgeRefused, match="no encounter"):
        leave(TurnCoordination(), GOBLIN)
    with pytest.raises(EdgeRefused, match="active"):
        leave(_turn(doc, GOBLIN), GOBLIN)
    stranger = SubjectReference(kind="creature", subject_id=uuid4())
    with pytest.raises(EdgeRefused, match="not in the Initiative order"):
        leave(doc, stranger)
    alone, _ = start_encounter(TurnCoordination(), ORDER[:1], encounter_id=uuid4())
    with pytest.raises(EdgeRefused, match="last combatant"):
        leave(alone, GOBLIN)


@pytest.mark.parametrize(
    "order",
    [
        (ORDER[0], ORDER[0]),
        (
            InitiativeEntry(
                subject=SubjectReference(kind="cast_member", subject_id=uuid4()),
                total=3,
            ),
        ),
    ],
)
def test_an_order_is_unique_combatants(order: tuple[InitiativeEntry, ...]) -> None:
    with pytest.raises(ValueError):
        Encounter(encounter_id=EID, order=order)


def test_encounter_end_clears_it_and_outside_one_turns_are_free() -> None:
    doc = _end(_turn(_started(), GOBLIN), GOBLIN)
    doc, event = end_encounter(doc)
    assert doc.encounter is None and event.subject is None
    assert event.payload == {"encounter_id": str(EID)}
    # 15c's free turns again: any subject may begin.
    assert _turn(doc, WOLF).active is not None


def test_encounter_events_commit_log_and_replay(table: Table) -> None:
    with table.factory() as session:
        story = new_story(session)
        session.commit()
    with table.factory() as session:
        read = coordination.read(session, story)
    doc, started = start_encounter(read.document, ORDER, encounter_id=EID)
    doc, begun = apply_edge(doc, "begin", GOBLIN, begun_this_turn=False)
    doc, ended = apply_edge(doc, "end", GOBLIN, begun_this_turn=True)
    events = [started, begun, ended]
    with table.factory() as session:
        coordination.commit(session, read, doc, tuple(events), turn_id=uuid4(), now=NOW)
        session.commit()
    with table.factory() as session:
        read = coordination.read(session, story)
    doc, begun = apply_edge(read.document, "begin", FIGHTER, begun_this_turn=False)
    doc, moved = record_move(doc, FIGHTER, 20)
    doc, ended = apply_edge(doc, "end", FIGHTER, begun_this_turn=True)
    doc, left = leave(doc, WOLF)
    doc, finished = end_encounter(doc)
    second = (begun, moved, ended, left, finished)
    assert read.document.encounter is not None
    assert _replayed(read.document, second) == doc
    with table.factory() as session:
        coordination.commit(session, read, doc, second, turn_id=uuid4(), now=NOW)
        session.commit()
    with table.factory() as session:
        stored = coordination.read(session, story).document
        log = coordination.logged(session, story)
        kinds = session.execute(
            sa.select(RpgTurnEdgeORM.kind, RpgTurnEdgeORM.subject_id)
            .where(RpgTurnEdgeORM.story_id == str(story))
            .order_by(RpgTurnEdgeORM.sequence)
        ).all()
    assert [k for k, _ in kinds] == [
        "start_encounter",
        "begin",
        "end",
        "begin",
        "move",
        "end",
        "leave",
        "end_encounter",
    ]
    assert kinds[0][1] is None and kinds[-1][1] is None
    assert stored.encounter is None
    assert coordination.replay(log) == stored


def _replayed(
    document: TurnCoordination, events: tuple[coordination.AppliedEdge, ...]
) -> TurnCoordination:
    begun = False
    for event in events:
        if event.kind == "move":
            assert event.subject is not None and event.payload is not None
            document, _ = record_move(document, event.subject, event.payload["feet"])
        elif event.kind == "leave":
            assert event.subject is not None
            document, _ = leave(document, event.subject)
        elif event.kind == "end_encounter":
            document, _ = end_encounter(document)
        else:
            assert event.subject is not None
            document, _ = apply_edge(
                document, event.kind, event.subject, begun_this_turn=begun
            )
            begun = begun or event.kind == "begin"
    return document


def test_the_log_refuses_an_encounter_event_without_its_payload(
    table: Table,
) -> None:
    with table.factory() as session:
        story = new_story(session)
        session.commit()
    with table.factory() as session, pytest.raises(sa.exc.IntegrityError):
        session.add(
            RpgTurnEdgeORM(
                edge_id=str(uuid4()),
                story_id=str(story),
                sequence=1,
                turn_id=str(uuid4()),
                kind="move",
                subject_kind="character",
                subject_id=str(FIGHTER.subject_id),
                turn_instance=1,
                coordination_revision=0,
                use_key=None,
                payload=None,
                recorded_at=NOW,
            )
        )
        session.flush()


def test_a_reaction_is_spent_until_the_start_of_its_taker_s_next_turn() -> None:
    """15b-42, 15b-48: one Reaction, on anyone's turn, renewed when its
    taker's own turn begins (``TurnBoundEnd(start, of=reactor)``)."""
    doc = _turn(_started(), GOBLIN)
    doc, event = take_reaction(doc, FIGHTER)  # on the goblin's turn
    assert (event.kind, event.subject, event.payload) == ("reaction", FIGHTER, None)
    assert reaction_spent(doc, FIGHTER) and not reaction_spent(doc, WOLF)
    assert doc.encounter is not None
    assert doc.encounter.reactions_spent == (
        ReactionSpent(subject=FIGHTER, ends=TurnBoundEnd(boundary="start", of=FIGHTER)),
    )
    with pytest.raises(EdgeRefused, match="already took its Reaction"):
        take_reaction(doc, FIGHTER)
    doc = _end(doc, GOBLIN)
    doc = _turn(doc, FIGHTER)  # its turn starts: the Reaction is back
    assert not reaction_spent(doc, FIGHTER)
    doc, _ = take_reaction(doc, FIGHTER)  # and can be spent on its own turn
    doc, _ = take_reaction(doc, GOBLIN)
    doc = _end(doc, FIGHTER)
    doc = _turn(doc, WOLF)  # another's turn renews nothing
    assert reaction_spent(doc, FIGHTER) and reaction_spent(doc, GOBLIN)


def test_a_reaction_needs_an_encounter_and_a_combatant() -> None:
    with pytest.raises(EdgeRefused, match="only in an encounter"):
        take_reaction(TurnCoordination(), FIGHTER)
    assert not reaction_spent(TurnCoordination(), FIGHTER)
    stranger = SubjectReference(kind="creature", subject_id=uuid4())
    with pytest.raises(EdgeRefused, match="not in the Initiative order"):
        take_reaction(_started(), stranger)


def test_leaving_or_ending_the_encounter_clears_a_spent_reaction() -> None:
    doc, _ = take_reaction(_started(), WOLF)
    doc, _ = leave(doc, WOLF)
    assert doc.encounter is not None and doc.encounter.reactions_spent == ()
    doc, _ = take_reaction(doc, GOBLIN)
    doc, _ = end_encounter(doc)
    assert doc.encounter is None


def test_a_spent_reaction_is_a_combatant_s_and_only_once() -> None:
    spent = ReactionSpent(
        subject=GOBLIN, ends=TurnBoundEnd(boundary="start", of=GOBLIN)
    )
    with pytest.raises(ValueError, match="one Reaction"):
        Encounter(encounter_id=EID, order=ORDER, reactions_spent=(spent, spent))
    stranger = SubjectReference(kind="creature", subject_id=uuid4())
    with pytest.raises(ValueError, match="combatant in the order"):
        Encounter(
            encounter_id=EID,
            order=ORDER,
            reactions_spent=(
                ReactionSpent(
                    subject=stranger, ends=TurnBoundEnd(boundary="start", of=stranger)
                ),
            ),
        )
    with pytest.raises(ValueError, match="until the start"):
        ReactionSpent(subject=GOBLIN, ends=TurnBoundEnd(boundary="end", of=GOBLIN))


def test_a_reaction_commits_logs_and_replays(table: Table) -> None:
    with table.factory() as session:
        story = new_story(session)
        session.commit()
    with table.factory() as session:
        read = coordination.read(session, story)
    doc, started = start_encounter(read.document, ORDER, encounter_id=EID)
    doc, begun = apply_edge(doc, "begin", GOBLIN, begun_this_turn=False)
    doc, reacted = take_reaction(doc, FIGHTER)
    events = (started, begun, reacted)
    with table.factory() as session:
        coordination.commit(session, read, doc, events, turn_id=uuid4(), now=NOW)
        session.commit()
    with table.factory() as session:
        stored = coordination.read(session, story).document
        log = coordination.logged(session, story)
    assert [e.kind for _, e in log] == ["start_encounter", "begin", "reaction"]
    assert stored == doc and coordination.replay(log) == stored
