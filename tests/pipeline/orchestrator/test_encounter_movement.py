"""Movement spent in a combatant's turn (issue #211 M2, ADR-015b 15b-48).

During an encounter a move is priced against what the mover has left in its
active turn, its spend is an appended ``move`` event committed with the
delivered Turn, and a combatant whose turn it isn't doesn't move.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

import pytest

from afterworlds.models.dnd5e_state import (
    InitiativeEntry,
    SubjectReference,
    TurnCoordination,
)
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.orchestrator.service import EncounterMove, _moved_on
from afterworlds.pipeline.rpg.models import AdjudicationPassResult
from afterworlds.pipeline.rpg.spatial_turn import (
    NOT_YOUR_TURN,
    DrawnRoute,
    RouteRefused,
)
from afterworlds.pipeline.rpg.steps import SequenceStart
from afterworlds.services.dnd5e_state import coordination
from tests.pipeline.orchestrator.test_spatial_turn import (
    BY_E3,
    _facts,
    _make_rig,
    _Rig,
)

GOBLIN = SubjectReference(kind="creature", subject_id=uuid4())


def _hero(rig: _Rig) -> SubjectReference:
    return SubjectReference(kind="character", subject_id=rig.sheet.sheet_id)


def _reader(session_factory: Any) -> Any:
    def read(story_id: UUID) -> TurnCoordination:
        with session_factory() as s:
            return coordination.read(s, story_id).document

    return read


def _seed_encounter(rig: _Rig, *, hero_first: bool) -> None:
    """Combat with the hero and a goblin, and the first combatant's turn
    begun."""
    hero = _hero(rig)
    order = (
        (
            InitiativeEntry(subject=hero, total=15),
            InitiativeEntry(subject=GOBLIN, total=9),
        )
        if hero_first
        else (
            InitiativeEntry(subject=GOBLIN, total=15),
            InitiativeEntry(subject=hero, total=9),
        )
    )
    with rig.session_factory() as s:
        read = coordination.read(s, rig.story_id)
        doc, start = coordination.start_encounter(
            read.document, order, encounter_id=uuid4()
        )
        doc, begin = coordination.apply_edge(
            doc, "begin", order[0].subject, begun_this_turn=False
        )
        coordination.commit(s, read, doc, (start, begin), turn_id=uuid4(), now="t")
        s.commit()


def _document(rig: _Rig) -> TurnCoordination:
    with rig.session_factory() as s:
        return coordination.read(s, rig.story_id).document


def _kinds(rig: _Rig) -> list[str]:
    with rig.session_factory() as s:
        return [e.kind for _, e in coordination.logged(s, rig.story_id)]


@pytest.fixture()
def wired(session_factory: Any) -> Any:
    r = _make_rig(session_factory, coordination_reader=_reader(session_factory))
    yield r
    r.orch.close()


def test_a_move_in_its_turn_is_spent_and_logged_with_the_turn(wired: _Rig) -> None:
    _seed_encounter(wired, hero_first=True)
    result = wired.turn("I go.", DrawnRoute(squares=BY_E3))
    assert result.disposition is PipelineDisposition.DELIVERED
    assert _facts(wired.seen.writer)["distance_travelled_ft"] == 30
    assert _kinds(wired) == ["start_encounter", "begin", "move"]
    with wired.session_factory() as s:
        [(turn_id, move)] = [
            (t, e)
            for t, e in coordination.logged(s, wired.story_id)
            if e.kind == "move"
        ]
    assert turn_id == str(result.turn_id)
    assert move.subject == _hero(wired) and move.payload == {"feet": 30}
    document = _document(wired)
    assert coordination.spent_ft(document, _hero(wired)) == 30


def test_what_is_left_prices_the_next_move(wired: _Rig) -> None:
    _seed_encounter(wired, hero_first=True)
    wired.turn("I go.", DrawnRoute(squares=BY_E3))
    view = wired.spatial.view(wired.story_id)
    assert view is not None
    allowance = view["allowance"]
    assert isinstance(allowance, dict)
    assert allowance["speed_ft"] == 0
    # Every square left is reachable only with Dash.
    assert allowance["costs"]
    assert set(allowance["warnings"].values()) == {"uses your Dash"}
    # A plain step past the 30 feet spent is over the budget: nothing moves.
    result = wired.turn("I go.", DrawnRoute(squares=("H5", "H4")))
    assert result.disposition is PipelineDisposition.DELIVERED
    facts = _facts(wired.seen.writer)
    assert facts["status"] == "refused"
    assert facts["refused"] == "over the movement budget"
    assert facts["distance_travelled_ft"] == 0
    assert coordination.spent_ft(_document(wired), _hero(wired)) == 30


def test_out_of_turn_a_drawn_route_is_refused_and_nothing_moves(wired: _Rig) -> None:
    _seed_encounter(wired, hero_first=False)
    before = wired.revisions()
    result = wired.turn("I go.", DrawnRoute(squares=BY_E3))
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    assert NOT_YOUR_TURN in (result.pipeline_error_summary or "")
    assert wired.revisions() == before
    assert _kinds(wired) == ["start_encounter", "begin"]
    with pytest.raises(RouteRefused):
        wired.spatial.check(wired.story_id, DrawnRoute(squares=BY_E3))


def test_out_of_turn_words_tell_the_planner_and_move_nothing(wired: _Rig) -> None:
    _seed_encounter(wired, hero_first=False)
    before = wired.revisions()[-1].snapshot
    result = wired.turn("I walk over to the mill door.")
    assert result.disposition is PipelineDisposition.DELIVERED
    assert wired.revisions()[-1].snapshot == before
    assert any(NOT_YOUR_TURN in content for _, content in wired.seen.planner)
    assert _kinds(wired) == ["start_encounter", "begin"]


def test_the_view_holds_a_combatant_out_of_turn(wired: _Rig) -> None:
    _seed_encounter(wired, hero_first=False)
    view = wired.spatial.view(wired.story_id)
    assert view is not None
    allowance = view["allowance"]
    assert isinstance(allowance, dict)
    assert allowance["costs"] == {} and allowance["routes"] == {}


def test_outside_an_encounter_a_move_logs_no_spend(wired: _Rig) -> None:
    result = wired.turn("I go.", DrawnRoute(squares=BY_E3))
    assert result.disposition is PipelineDisposition.DELIVERED
    assert _kinds(wired) == []


# -- a Turn that moves and then pauses for the Sojourner --------------------


class _Pausing:
    """Adjudication that reads the coordination and pauses for a roll, as a
    move-and-attack Turn does: its sequence rests on the coordination read."""

    def is_adjudicable(self, sheet: object) -> bool:
        return True

    def __init__(self, session_factory: Any) -> None:
        self._factory = session_factory
        self.story_id: UUID | None = None

    def adjudicate(self, *args: object, **kwargs: object) -> Any:
        assert self.story_id is not None
        with self._factory() as s:
            read = coordination.read(s, self.story_id)
        reads = {
            "coordination": {
                "revision": read.revision,
                "document": read.document.model_dump(mode="json"),
            }
        }
        start = SequenceStart(
            sequence_id=uuid4(),
            proposals=(),
            reads=reads,
            gm_cheating=False,
            player_rolls=True,
            records=(),
            steps=(),
            pause=None,  # type: ignore[arg-type]  # the orchestrator never reads it
        )
        return AdjudicationPassResult(
            proposals=(), writer_views=(), coordination=read, sequence=start
        )


class _Sequences:
    """Captures the sequence a paused Turn starts."""

    def __init__(self) -> None:
        self.started: list[SequenceStart] = []

    def unresolved(self, story_id: UUID) -> None:
        return None

    def start(self, session: Any, start: SequenceStart, **kwargs: object) -> None:
        self.started.append(start)


def test_a_paused_turn_s_sequence_rests_on_the_coordination_after_its_move(
    session_factory: Any,
) -> None:
    """The move commits with the announce Turn, so the sequence's saved read
    must be the coordination that commit leaves; resuming rechecks it."""
    sequences = _Sequences()
    pausing = _Pausing(session_factory)
    rig = _make_rig(
        session_factory,
        coordination_reader=_reader(session_factory),
        adjudication=pausing,
        sequences=sequences,
    )
    pausing.story_id = rig.story_id
    try:
        _seed_encounter(rig, hero_first=True)
        result = rig.turn("I close in and swing.", DrawnRoute(squares=BY_E3))
        assert (
            result.disposition is PipelineDisposition.DELIVERED
        ), result.pipeline_error_summary
        assert _kinds(rig) == ["start_encounter", "begin", "move"]
        [start] = sequences.started
        with rig.session_factory() as s:
            now = coordination.read(s, rig.story_id)
        assert start.reads["coordination"] == {
            "revision": now.revision,
            "document": now.document.model_dump(mode="json"),
        }
    finally:
        rig.orch.close()


# -- the spend is checked against what was priced ---------------------------


def _active(subject: SubjectReference, spent: int) -> TurnCoordination:
    doc, _ = coordination.start_encounter(
        TurnCoordination(),
        (InitiativeEntry(subject=subject, total=10),),
        encounter_id=uuid4(),
    )
    doc, _ = coordination.apply_edge(doc, "begin", subject, begun_this_turn=False)
    if spent:
        doc, _ = coordination.record_move(doc, subject, spent)
    return doc


def test_a_spend_that_moved_since_pricing_raises() -> None:
    doc = _active(GOBLIN, 10)
    with pytest.raises(RuntimeError, match="moved after pricing"):
        _moved_on(doc, EncounterMove(GOBLIN, 5, spent_at_pricing=0))
    after, event = _moved_on(doc, EncounterMove(GOBLIN, 5, spent_at_pricing=10))
    assert event is not None and event.payload == {"feet": 5}
    assert coordination.spent_ft(after, GOBLIN) == 15


def test_combat_started_after_pricing_raises() -> None:
    with pytest.raises(RuntimeError, match="combat started"):
        _moved_on(_active(GOBLIN, 0), EncounterMove(GOBLIN, 5, spent_at_pricing=None))
    doc, event = _moved_on(
        TurnCoordination(), EncounterMove(GOBLIN, 5, spent_at_pricing=None)
    )
    assert event is None and doc == TurnCoordination()
