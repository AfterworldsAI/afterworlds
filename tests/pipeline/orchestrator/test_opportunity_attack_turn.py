"""A move that triggers an Opportunity Attack, through the Turn (issue #211
M2b, ADR-015b 15b-42 and 15b-44).

Code checks the trigger before any die and shows it to the GameMaster in
the ledger; the move resolves after adjudication, stopped at the
interruption point when the attack changed the mover. A taken attack's
Reaction is logged with the delivered Turn.
"""

from __future__ import annotations

import dataclasses
import json
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

import pytest

from afterworlds.entitlement.enums import RuntimeAccessPath
from afterworlds.ingestion.mechanical.representation import ConditionKind
from afterworlds.mapper import coords, fixture
from afterworlds.models.dnd5e_state import (
    InitiativeEntry,
    SubjectReference,
    TurnCoordination,
)
from afterworlds.models.enums import ConditionVisibility, RollVisibility
from afterworlds.models.rpg import ReactionRef, RollProposal, SheetEffect, SubjectRef
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.models import (
    AdjudicationPassResult,
    PlayerInputRequired,
)
from afterworlds.pipeline.rpg.reactions import OpportunityTrigger
from afterworlds.pipeline.rpg.sequence import Delivery
from afterworlds.pipeline.rpg.spatial_turn import DrawnRoute
from afterworlds.pipeline.rpg.steps import (
    MoveContinuation,
    SequenceStart,
    announcement,
)
from afterworlds.services.dnd5e_state import coordination
from afterworlds.services.dnd5e_state import store as character_store
from afterworlds.services.dnd5e_state.turn import TurnCharacter, TurnCreature
from tests.pipeline.orchestrator.test_encounter_movement import _kinds, _reader
from tests.pipeline.orchestrator.test_spatial_turn import (
    SOJOURNER,
    _facts,
    _make_rig,
    _Rig,
)
from tests.pipeline.rpg.test_reactions import GOBLIN_TEMPLATE
from tests.pipeline.rpg.test_weapon_attacks import _creature

#: Up beside the goblin at G8 (F8), then away from it (E9): leaving its
#: reach at F8.
PAST_GOBLIN = ("B5", "C6", "D7", "E8", "F8", "E9")

#: What a later pause asks the Sojourner (ADR-015b 15b-45).
KEEP_GOING = "Keep going, or stop here?"


class _Reacting:
    """Adjudication that decides the move's one Opportunity Attack: taken
    (and, when *hits*, changing the mover) or declined. It reads the
    coordination so the Turn's edge commit carries the Reaction."""

    def __init__(
        self,
        session_factory: Any,
        goblin: TurnCreature,
        *,
        taken: bool,
        hits: bool,
    ) -> None:
        self._factory = session_factory
        self._goblin = goblin
        self.taken, self.hits = taken, hits
        self.story_id: UUID | None = None
        self.triggers: tuple[OpportunityTrigger, ...] | None = None
        self.ledger: dict[str, str] = {}

    def is_adjudicable(self, sheet: object) -> bool:
        return True

    def adjudicate(self, ctx: Any, _state: Any, sheet: Any, *_: Any, **kw: Any) -> Any:
        assert self.story_id is not None
        self.triggers = kw.get("triggers")
        self.ledger = {e.pass_name: e.content for e in ctx.pass_forward_ledger.entries}
        with self._factory() as s:
            read = coordination.read(s, self.story_id)
        if not self.triggers:
            return AdjudicationPassResult(
                proposals=(), writer_views=(), coordination=read
            )
        [trigger] = self.triggers
        reactor = SubjectRef(
            kind=trigger.reactor.kind, subject_id=trigger.reactor.subject_id
        )
        decline = RollProposal(
            check_label="The goblin holds back",
            subsystem_tag="reaction",
            visibility=RollVisibility.SHOWN,
            operation="decline_reaction",
            subject=reactor,
            reaction_to=trigger.trigger_id,
        )
        adapter = D20RulesSystemAdapter()
        subjects = {("creature", str(self._goblin.subject_id)): self._goblin}
        record = adapter.resolve_roll(
            decline, sheet, None, None, False, subjects  # type: ignore[arg-type]
        )
        if self.taken:
            record = record.model_copy(
                update={
                    "reaction": ReactionRef(
                        trigger_id=trigger.trigger_id, reactor=reactor, taken=True
                    )
                }
            )
        return AdjudicationPassResult(
            proposals=(record,),
            writer_views=(adapter.to_writer_view(record),),
            coordination=read,
            stopped_by=trigger.trigger_id if self.hits else None,
        )


def _setup(
    session_factory: Any,
    *,
    taken: bool = True,
    hits: bool = True,
    adjudication: type[_Reacting] = _Reacting,
    sequences: Any = None,
    with_hidden: bool = False,
    others: tuple[SubjectReference, ...] = (),
) -> tuple[_Rig, _Reacting, TurnCreature]:
    goblin = _creature(GOBLIN_TEMPLATE, hp=10)
    snapshot = fixture.build(
        fixture.FixtureRefs(goblin_ref=f"creature:{goblin.subject_id}"),
        with_hidden=with_hidden,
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
    order = (
        InitiativeEntry(subject=hero, total=15),
        InitiativeEntry(subject=goblin_ref, total=9),
        *(InitiativeEntry(subject=o, total=5) for o in others),
    )
    with session_factory() as s:
        read = coordination.read(s, rig.story_id)
        doc, start = coordination.start_encounter(
            read.document, order, encounter_id=uuid4()
        )
        doc, begin = coordination.apply_edge(doc, "begin", hero, begun_this_turn=False)
        coordination.commit(s, read, doc, (start, begin), turn_id=uuid4(), now="t")
        s.commit()
    return rig, reacting, goblin


def _document(rig: _Rig) -> TurnCoordination:
    with rig.session_factory() as s:
        return coordination.read(s, rig.story_id).document


@pytest.fixture()
def closing() -> Any:
    rigs: list[_Rig] = []
    yield rigs
    for rig in rigs:
        rig.orch.close()


def test_a_hit_stops_the_move_at_the_interruption_point(
    session_factory: Any, closing: list[_Rig]
) -> None:
    rig, reacting, goblin = _setup(session_factory)
    closing.append(rig)
    result = rig.turn("I slip past the goblin.", DrawnRoute(squares=PAST_GOBLIN))
    assert (
        result.disposition is PipelineDisposition.DELIVERED
    ), result.pipeline_error_summary
    # The GameMaster saw the trigger, checked in code, before any move.
    assert reacting.triggers is not None
    [trigger] = reacting.triggers
    assert coords.label(trigger.square) == "F8"
    offered = json.loads(reacting.ledger["rpg_opportunity_attacks"])
    assert offered["opportunity_attacks"][0]["trigger_id"] == trigger.trigger_id
    assert "rpg_movement" not in reacting.ledger
    facts = _facts(rig.seen.writer)
    assert facts["status"] == "stopped"
    assert facts["final_position"] == facts["interruption_point"] == "F8"
    assert facts["stopped_by"] == "an Opportunity Attack"
    assert facts["distance_travelled_ft"] == 20
    hero = rig.revisions()[-1].snapshot.token(fixture.HERO)
    assert hero is not None and coords.label(hero.square) == "F8"
    assert _kinds(rig) == ["start_encounter", "begin", "move", "reaction"]
    document = _document(rig)
    goblin_ref = SubjectReference(kind="creature", subject_id=goblin.subject_id)
    assert coordination.reaction_spent(document, goblin_ref)
    hero_ref = SubjectReference(kind="character", subject_id=rig.sheet.sheet_id)
    assert coordination.spent_ft(document, hero_ref) == 20


def test_a_miss_lets_the_whole_move_through(
    session_factory: Any, closing: list[_Rig]
) -> None:
    rig, _, goblin = _setup(session_factory, hits=False)
    closing.append(rig)
    result = rig.turn("I slip past the goblin.", DrawnRoute(squares=PAST_GOBLIN))
    assert (
        result.disposition is PipelineDisposition.DELIVERED
    ), result.pipeline_error_summary
    facts = _facts(rig.seen.writer)
    assert facts["status"] == "completed" and facts["final_position"] == "E9"
    assert _kinds(rig) == ["start_encounter", "begin", "move", "reaction"]
    goblin_ref = SubjectReference(kind="creature", subject_id=goblin.subject_id)
    assert coordination.reaction_spent(_document(rig), goblin_ref)


def test_a_declined_attack_keeps_the_reaction(
    session_factory: Any, closing: list[_Rig]
) -> None:
    rig, _, goblin = _setup(session_factory, taken=False, hits=False)
    closing.append(rig)
    result = rig.turn("I slip past the goblin.", DrawnRoute(squares=PAST_GOBLIN))
    assert (
        result.disposition is PipelineDisposition.DELIVERED
    ), result.pipeline_error_summary
    assert _facts(rig.seen.writer)["final_position"] == "E9"
    assert _kinds(rig) == ["start_encounter", "begin", "move"]
    goblin_ref = SubjectReference(kind="creature", subject_id=goblin.subject_id)
    assert not coordination.reaction_spent(_document(rig), goblin_ref)


def test_disengaging_triggers_nothing(
    session_factory: Any, closing: list[_Rig]
) -> None:
    rig, reacting, _ = _setup(session_factory)
    closing.append(rig)
    route = DrawnRoute(squares=PAST_GOBLIN, disengage=True)
    result = rig.turn("I disengage past the goblin.", route)
    assert (
        result.disposition is PipelineDisposition.DELIVERED
    ), result.pipeline_error_summary
    assert not reacting.triggers
    assert "rpg_opportunity_attacks" not in reacting.ledger
    assert "rpg_movement" in reacting.ledger
    assert _facts(rig.seen.writer)["final_position"] == "E9"


def test_a_trigger_without_adjudication_fails_closed(
    session_factory: Any, closing: list[_Rig]
) -> None:
    rig, reacting, _ = _setup(session_factory)
    closing.append(rig)
    rig.orch._rpg_adjudication_service = None  # noqa: SLF001 — not wired
    before = rig.revisions()
    result = rig.turn("I slip past the goblin.", DrawnRoute(squares=PAST_GOBLIN))
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "Opportunity Attack" in (result.pipeline_error_summary or "")
    assert rig.revisions() == before
    assert _kinds(rig) == ["start_encounter", "begin"]


# -- M2b2: a move paused for the Sojourner, and the rest of it ---------------


class _Pausing(_Reacting):
    """Adjudication whose taken attack paused for the Sojourner: the hit
    asks them whether to keep going (ADR-015b 15b-45)."""

    def adjudicate(self, ctx: Any, _state: Any, sheet: Any, *_: Any, **kw: Any) -> Any:
        decided = super().adjudicate(ctx, _state, sheet, **kw)
        assert self.triggers
        [trigger] = self.triggers
        decision = SimpleNamespace(prompt="Keep going, or stop here?")
        start = SequenceStart(
            sequence_id=uuid4(),
            proposals=(),
            reads={},
            gm_cheating=False,
            player_rolls=True,
            records=(),
            steps=(),
            pause=PlayerInputRequired(decision=(decision, 0, 0)),
        )
        return AdjudicationPassResult(
            proposals=(),
            writer_views=(start.announcement(),),
            coordination=decided.coordination,
            sequence=start,
            stopped_by=trigger.trigger_id,
        )


class _Sequences:
    """The action-sequence service's surface these Turns use: the announce
    Turn's start, and the resume's delivery and completion."""

    def __init__(self) -> None:
        self.started: SequenceStart | None = None
        self.delivery: Any = None
        self.completed: list[Any] = []
        self.checkpoints: list[tuple[UUID, int, UUID]] = []
        #: What each checkpoint recorded of a later pause: the move's new
        #: continuation and the triggers it can't reach (issue #211 M2b3).
        self.paused: list[tuple[MoveContinuation | None, tuple[str, ...] | None]] = []

    def unresolved(self, _story_id: UUID) -> None:
        return None

    def start(self, _session: Any, start: SequenceStart, **_: Any) -> None:
        self.started = start

    def prepare_delivery(self, *_: Any) -> Any:
        return self.delivery

    def complete(self, _session: Any, delivery: Any, _turn_id: UUID) -> None:
        self.completed.append(delivery)

    def checkpoint(
        self,
        _session: Any,
        sequence_id: UUID,
        *,
        delivered: int,
        turn_id: UUID,
        continuation: MoveContinuation | None = None,
        unreached: tuple[str, ...] | None = None,
    ) -> None:
        self.checkpoints.append((sequence_id, delivered, turn_id))
        self.paused.append((continuation, unreached))


def _paused(
    session_factory: Any,
    route: DrawnRoute | None = None,
    *,
    with_hidden: bool = False,
    others: tuple[SubjectReference, ...] = (),
    adjudication: type[_Reacting] = _Pausing,
) -> tuple[_Rig, _Sequences, TurnCreature]:
    sequences = _Sequences()
    rig, _, goblin = _setup(
        session_factory,
        adjudication=adjudication,
        sequences=sequences,
        with_hidden=with_hidden,
        others=others,
    )
    result = rig.turn(
        "I slip past the goblin.", route or DrawnRoute(squares=PAST_GOBLIN)
    )
    assert (
        result.disposition is PipelineDisposition.DELIVERED
    ), result.pipeline_error_summary
    return rig, sequences, goblin


def _deliver(
    rig: _Rig,
    sequences: _Sequences,
    stopped_by: str | None,
    records: tuple[Any, ...] = (),
    continuation: MoveContinuation | None = None,
    delivered: int = 0,
) -> PipelineDisposition:
    result = _resume(rig, sequences, stopped_by, records, continuation, delivered)
    assert result.pipeline_error_summary is None, result.pipeline_error_summary
    return result.disposition


def _resume(
    rig: _Rig,
    sequences: _Sequences,
    stopped_by: str | None,
    records: tuple[Any, ...] = (),
    continuation: MoveContinuation | None = None,
    delivered: int = 0,
    *,
    due: str | None = None,
) -> Any:
    assert sequences.started is not None
    with rig.session_factory() as s:
        read = coordination.read(s, rig.story_id)
        stored = character_store.get_character(s, rig.sheet.sheet_id)
    assert stored is not None
    # The mover as it now stands, as the sequence's delivery reads it.
    sheet = TurnCharacter(stored, (), (), rig.sheet.index)
    state = rig.orch._rpg_session_resolver(rig.story_id)  # noqa: SLF001
    sequences.delivery = Delivery(
        bundle=SimpleNamespace(  # type: ignore[arg-type]
            originating_user_input="I slip past the goblin.",
            # One Writer view per operation, as the bundle stores them.
            writer_views=tuple(
                D20RulesSystemAdapter().to_writer_view(r) for r in records
            ),
            session_id=state.session_id,
            character_id=rig.sheet.sheet_id,
            sequence_id=sequences.started.sequence_id,
        ),
        records=records,
        events=(),
        prepared=SimpleNamespace(  # type: ignore[arg-type]
            sheet=sheet, subjects={}, coordination=read, discovery=None
        ),
        revision=2,
        continuation=continuation or sequences.started.continuation,
        stopped_by=stopped_by if due is None else due,
        delivered=delivered,
        due=due,
        announcement=(
            None
            if due is None
            else announcement(None, SimpleNamespace(prompt=KEEP_GOING))  # type: ignore[arg-type]
        ),
    )
    return rig.orch.orchestrate_rpg_resume(
        rig.story_id,
        rig.node_id,
        sequences.started.sequence_id,
        access_path=RuntimeAccessPath.HOSTED,
        sojourner_id=SOJOURNER,
    )


def test_a_paused_move_stops_at_the_interruption_point_and_keeps_the_rest(
    session_factory: Any, closing: list[_Rig]
) -> None:
    rig, sequences, _ = _paused(session_factory)
    closing.append(rig)
    start = sequences.started
    assert start is not None and start.continuation is not None
    # The rest of the route, from the interruption point, is the sequence's.
    rest = start.continuation
    assert rest.travelled[rest.paused_at] == "F8"
    assert rest.remaining(None) == (("F8", "E9"), None)
    # It walks on from F8 at a run, not from a standstill: four squares on
    # foot (two count toward a jump's run-up), no door opened.
    assert rest.carried == (0, 2)
    assert MoveContinuation.load(rest.dump()).carried == (0, 2)
    old = {k: v for k, v in rest.dump().items() if k != "carried"}
    assert MoveContinuation.load(old).carried == (0, 0)
    # The map's revision for the leg walked is the sequence's.
    head = rig.revisions()[-1]
    assert head.sequence_id == start.sequence_id
    hero = head.snapshot.token(fixture.HERO)
    assert hero is not None and coords.label(hero.square) == "F8"
    # The leg's spend is committed now; the paused sequence rests on it.
    hero_ref = SubjectReference(kind="character", subject_id=rig.sheet.sheet_id)
    assert coordination.spent_ft(_document(rig), hero_ref) == 20
    assert start.reads["coordination"]["revision"] >= 1


def test_keeping_going_walks_the_rest_of_the_route_on_resume(
    session_factory: Any, closing: list[_Rig]
) -> None:
    rig, sequences, _ = _paused(session_factory)
    closing.append(rig)
    assert _deliver(rig, sequences, None) is PipelineDisposition.DELIVERED
    assert len(sequences.completed) == 1
    facts = _facts(rig.seen.writer)
    assert facts["status"] == "completed" and facts["final_position"] == "E9"
    assert facts["distance_travelled_ft"] == 5
    assert sequences.started is not None
    head = rig.revisions()[-1]
    assert head.sequence_id == sequences.started.sequence_id
    hero = head.snapshot.token(fixture.HERO)
    assert hero is not None and coords.label(hero.square) == "E9"
    hero_ref = SubjectReference(kind="character", subject_id=rig.sheet.sheet_id)
    assert coordination.spent_ft(_document(rig), hero_ref) == 25


def test_stopping_leaves_the_mover_where_the_attack_landed(
    session_factory: Any, closing: list[_Rig]
) -> None:
    rig, sequences, _ = _paused(session_factory)
    closing.append(rig)
    before = rig.revisions()
    assert sequences.started is not None and sequences.started.continuation
    [(trigger, _)] = sequences.started.continuation.triggers
    assert _deliver(rig, sequences, trigger) is PipelineDisposition.DELIVERED
    assert rig.revisions() == before
    assert not [n for n, _ in rig.seen.writer if n == "rpg_movement"]
    hero_ref = SubjectReference(kind="character", subject_id=rig.sheet.sheet_id)
    assert coordination.spent_ft(_document(rig), hero_ref) == 20


def test_a_rest_that_would_fall_stops_on_the_square_before_it(
    session_factory: Any, closing: list[_Rig]
) -> None:
    """Interim: the fall's die is not yet on the sequence's ledger, so the
    rest stops short of the unspotted pit at E5 rather than roll it."""
    into_pit = DrawnRoute(
        squares=("B5", "C6", "D7", "E8", "F8", "E9", "D8", "D7", "D6", "E5"),
        dash=True,
    )
    rig, sequences, _ = _paused(session_factory, into_pit, with_hidden=True)
    closing.append(rig)
    assert _deliver(rig, sequences, None) is PipelineDisposition.DELIVERED
    facts = _facts(rig.seen.writer)
    assert facts["status"] == "stopped" and facts["final_position"] == "D6"
    assert facts["stopped_by"] == "a step this Turn can't yet resolve"
    hero = rig.revisions()[-1].snapshot.token(fixture.HERO)
    assert hero is not None and coords.label(hero.square) == "D6"
    pit = next(
        p for p in rig.revisions()[-1].snapshot.pits if p.pit_id == fixture.HIDDEN_PIT
    )
    assert pit.hidden


#: Past the goblin and on west: F8 (the goblin's trigger), E9, D8, D7, D6.
PAST_AND_ON = ("B5", "C6", "D7", "E8", "F8", "E9", "D8", "D7", "D6")


def _hit(
    rig: _Rig,
    goblin: TurnCreature,
    trigger_id: str,
    reactor: SubjectReference,
    condition: ConditionKind,
) -> Any:
    """A taken Opportunity Attack at *trigger_id* that left the hero with
    *condition*."""
    return _hit_on(rig.sheet, goblin, trigger_id, reactor, condition)


def _hit_on(
    sheet: Any,
    goblin: TurnCreature,
    trigger_id: str,
    reactor: SubjectReference,
    condition: ConditionKind,
) -> Any:
    ref = SubjectRef(kind="creature", subject_id=goblin.subject_id)
    base = D20RulesSystemAdapter().resolve_roll(
        RollProposal(
            check_label="The goblin's Scimitar",
            subsystem_tag="reaction",
            visibility=RollVisibility.SHOWN,
            operation="decline_reaction",
            subject=ref,
            reaction_to=trigger_id,
        ),
        sheet,
        None,
        None,
        False,
        {("creature", str(goblin.subject_id)): goblin},  # type: ignore[arg-type]
    )
    effect = SheetEffect(
        target=condition.value,
        operation="apply_condition",
        value_json=json.dumps(
            {
                "instance_id": str(uuid4()),
                "condition": condition.value,
                "visibility": ConditionVisibility.VISIBLE.value,
                "source": {"record_key": "test.hit", "component_key": "rider"},
            }
        ),
        subject_kind="character",
        subject_id=sheet.sheet_id,
    )
    return base.model_copy(
        update={
            "reaction": ReactionRef(
                trigger_id=trigger_id,
                reactor=SubjectRef(kind=reactor.kind, subject_id=reactor.subject_id),
                taken=True,
            ),
            "sheet_effects": (effect,),
        }
    )


def _with_later(rig: _Rig, sequences: _Sequences, step: int) -> MoveContinuation:
    """The paused move's continuation with one more trigger at *step*."""
    assert sequences.started is not None
    rest = sequences.started.continuation
    assert rest is not None and rest.paused_by
    return dataclasses.replace(
        rest, triggers=(*rest.triggers, (f"opportunity_attack:other:{step}:x", step))
    )


def _spent(rig: _Rig) -> int:
    hero_ref = SubjectReference(kind="character", subject_id=rig.sheet.sheet_id)
    return coordination.spent_ft(_document(rig), hero_ref)


def test_a_hit_that_makes_them_crawl_walks_as_far_as_they_can(
    session_factory: Any, closing: list[_Rig]
) -> None:
    """Prone at F8 with 10 ft of their 30 left: they crawl one square."""
    rig, sequences, goblin = _paused(
        session_factory, DrawnRoute(squares=PAST_GOBLIN + ("D8",))
    )
    closing.append(rig)
    rest = sequences.started.continuation if sequences.started else None
    assert rest is not None
    goblin_ref = SubjectReference(kind="creature", subject_id=goblin.subject_id)
    prone = _hit(rig, goblin, rest.paused_by, goblin_ref, ConditionKind.PRONE)
    assert _deliver(rig, sequences, None, (prone,)) is PipelineDisposition.DELIVERED
    facts = _facts(rig.seen.writer)
    assert facts["status"] == "stopped" and facts["final_position"] == "E9"
    assert facts["stopped_by"] == "no movement left"
    assert _spent(rig) == 30


def test_a_later_hit_they_keep_going_past_changes_only_the_rest_after_it(
    session_factory: Any, closing: list[_Rig]
) -> None:
    """Prone from a later attack at D8: walked F8 to D8 (10 ft), crawled D8
    to D6 (20 ft), with Dash."""
    other = SubjectReference(kind="creature", subject_id=uuid4())
    rig, sequences, goblin = _paused(
        session_factory, DrawnRoute(squares=PAST_AND_ON, dash=True), others=(other,)
    )
    closing.append(rig)
    later = _with_later(rig, sequences, 6)
    prone = _hit(rig, goblin, later.triggers[-1][0], other, ConditionKind.PRONE)
    disposition = _deliver(rig, sequences, None, (prone,), later)
    assert disposition is PipelineDisposition.DELIVERED
    facts = _facts(rig.seen.writer)
    assert facts["status"] == "completed" and facts["final_position"] == "D6"
    assert facts["distance_travelled_ft"] == 20
    assert _spent(rig) == 50
    # Two stretches, each its own revision of the map, both the sequence's.
    assert sequences.started is not None
    tagged = [
        r for r in rig.revisions() if r.sequence_id == sequences.started.sequence_id
    ]
    assert len(tagged) == 3


def test_a_later_hit_that_stops_them_counts_only_from_its_own_square(
    session_factory: Any, closing: list[_Rig]
) -> None:
    """Paralyzed by a later attack at D8: the move reaches D8 and stops there,
    rather than being refused from F8 for the Speed 0 it leaves."""
    other = SubjectReference(kind="creature", subject_id=uuid4())
    rig, sequences, goblin = _paused(
        session_factory, DrawnRoute(squares=PAST_AND_ON, dash=True), others=(other,)
    )
    closing.append(rig)
    later = _with_later(rig, sequences, 6)
    trigger = later.triggers[-1][0]
    held = _hit(rig, goblin, trigger, other, ConditionKind.PARALYZED)
    disposition = _deliver(rig, sequences, trigger, (held,), later)
    assert disposition is PipelineDisposition.DELIVERED
    facts = _facts(rig.seen.writer)
    assert facts["status"] == "stopped" and facts["final_position"] == "D8"
    assert facts["stopped_by"] == "an Opportunity Attack"
    assert _spent(rig) == 30


def test_a_later_attack_the_mover_never_reaches_never_comes(
    session_factory: Any, closing: list[_Rig]
) -> None:
    """Prone at F8 with Dash: 40 ft left crawls E9, D8, D7 and D6, with none
    left to step off D6. The other creature's attack there, which would have
    Paralyzed them, never comes: no effect, no Reaction spent."""
    other = SubjectReference(kind="creature", subject_id=uuid4())
    rig, sequences, goblin = _paused(
        session_factory,
        DrawnRoute(squares=(*PAST_AND_ON, "E5"), dash=True),
        others=(other,),
    )
    closing.append(rig)
    later = _with_later(rig, sequences, 8)
    trigger = later.triggers[-1][0]
    goblin_ref = SubjectReference(kind="creature", subject_id=goblin.subject_id)
    prone = _hit(rig, goblin, later.paused_by, goblin_ref, ConditionKind.PRONE)
    held = _hit(rig, goblin, trigger, other, ConditionKind.PARALYZED)
    disposition = _deliver(rig, sequences, trigger, (prone, held), later)
    assert disposition is PipelineDisposition.DELIVERED
    facts = _facts(rig.seen.writer)
    assert facts["status"] == "stopped" and facts["final_position"] == "D6"
    assert facts["stopped_by"] == "no movement left"
    assert _spent(rig) == 60
    assert not coordination.reaction_spent(_document(rig), other)
    with rig.session_factory() as s:
        stored = character_store.get_character(s, rig.sheet.sheet_id)
    assert stored is not None
    held_by = {c.condition.value for c in stored.state.conditions or ()}
    assert "prone" in held_by and "paralyzed" not in held_by


def test_a_hit_that_rules_out_a_later_jump_walks_up_to_it(
    session_factory: Any, closing: list[_Rig]
) -> None:
    """Prone at F8 with Dash, the route's jump over the visible pit at B8 is
    no longer theirs to make: they crawl to B7, before it, and stop."""
    rig, sequences, goblin = _paused(
        session_factory,
        DrawnRoute(squares=(*PAST_GOBLIN, "D8", "C7", "B7", "B8", "B9"), dash=True),
    )
    closing.append(rig)
    rest = sequences.started.continuation if sequences.started else None
    assert rest is not None
    goblin_ref = SubjectReference(kind="creature", subject_id=goblin.subject_id)
    prone = _hit(rig, goblin, rest.paused_by, goblin_ref, ConditionKind.PRONE)
    assert _deliver(rig, sequences, None, (prone,)) is PipelineDisposition.DELIVERED
    facts = _facts(rig.seen.writer)
    assert facts["status"] == "stopped" and facts["final_position"] == "B7"
    assert _spent(rig) == 60


def test_a_later_attack_at_a_jump_take_off_comes_as_they_jump(
    session_factory: Any, closing: list[_Rig]
) -> None:
    """A later attack at B7, the take-off square for the jump over the
    visible pit at B8: the mover can leave B7 only by jumping to B9, and
    can, so the attack comes. It Paralyzes them, and the move stops at B7."""
    other = SubjectReference(kind="creature", subject_id=uuid4())
    rig, sequences, goblin = _paused(
        session_factory,
        DrawnRoute(squares=(*PAST_GOBLIN, "D8", "C7", "B7", "B8", "B9"), dash=True),
        others=(other,),
    )
    closing.append(rig)
    later = _with_later(rig, sequences, 8)
    trigger = later.triggers[-1][0]
    held = _hit(rig, goblin, trigger, other, ConditionKind.PARALYZED)
    disposition = _deliver(rig, sequences, trigger, (held,), later)
    assert disposition is PipelineDisposition.DELIVERED
    facts = _facts(rig.seen.writer)
    assert facts["status"] == "stopped" and facts["final_position"] == "B7"
    assert facts["stopped_by"] == "an Opportunity Attack"
    assert coordination.reaction_spent(_document(rig), other)


# -- M2b3: the announce Turn is a delivery checkpoint (ADR-015b 15b-50) ------


class _Checkpointing(_Reacting):
    """Adjudication whose taken attack hit before the pause: the hit (Prone)
    is the announce Turn's result, and the sequence asks "keep going?"."""

    def adjudicate(self, ctx: Any, _state: Any, sheet: Any, *_: Any, **kw: Any) -> Any:
        decided = super().adjudicate(ctx, _state, sheet, **kw)
        assert self.triggers
        [trigger] = self.triggers
        goblin_ref = SubjectReference(
            kind="creature", subject_id=self._goblin.subject_id
        )
        hit = _hit_on(
            sheet, self._goblin, trigger.trigger_id, goblin_ref, ConditionKind.PRONE
        )
        decision = SimpleNamespace(prompt="Keep going, or stop here?")
        start = SequenceStart(
            sequence_id=uuid4(),
            proposals=(),
            reads={},
            gm_cheating=False,
            player_rolls=True,
            records=(hit,),
            steps=(),
            pause=PlayerInputRequired(decision=(decision, 0, 0)),
        )
        adapter = D20RulesSystemAdapter()
        return AdjudicationPassResult(
            proposals=(hit,),
            writer_views=(adapter.to_writer_view(hit), start.announcement()),
            coordination=decided.coordination,
            sequence=start,
            stopped_by=trigger.trigger_id,
        )


def _prone(rig: _Rig) -> int:
    with rig.session_factory() as s:
        stored = character_store.get_character(s, rig.sheet.sheet_id)
    assert stored is not None
    return sum(1 for c in stored.state.conditions or () if c.condition.value == "prone")


def test_the_announce_turn_applies_the_hit_it_narrates(
    session_factory: Any, closing: list[_Rig]
) -> None:
    rig, sequences, goblin = _paused(
        session_factory,
        DrawnRoute(squares=PAST_GOBLIN + ("D8",)),
        adjudication=_Checkpointing,
    )
    closing.append(rig)
    start = sequences.started
    assert start is not None
    # The hit is applied and its Reaction spent with the Turn that narrates
    # it, and the sequence checkpoints that one operation.
    assert _prone(rig) == 1
    goblin_ref = SubjectReference(kind="creature", subject_id=goblin.subject_id)
    assert coordination.reaction_spent(_document(rig), goblin_ref)
    [(sequence_id, delivered, _turn)] = sequences.checkpoints
    assert (sequence_id, delivered) == (start.sequence_id, 1)
    assert _kinds(rig)[-2:] == ["move", "reaction"]
    # The Writer narrates the hit, then the question.
    ledger = json.loads(dict(rig.seen.writer)["rpg_adjudication"])
    hit, asked = ledger["views"]
    view = D20RulesSystemAdapter().to_writer_view(start.records[0])
    assert hit == view.model_dump(mode="json")
    assert asked["player_facing_summary"].startswith("Decision needed:")
    # What the Writer asks the Sojourner for is the question, not the hit.
    assert ledger["pending_player_roll_instruction"] == asked["player_facing_summary"]
    # The move went as far as the interruption point.
    hero = rig.revisions()[-1].snapshot.token(fixture.HERO)
    assert hero is not None and coords.label(hero.square) == "F8"
    assert _spent(rig) == 20


def test_resuming_after_the_checkpoint_applies_nothing_twice(
    session_factory: Any, closing: list[_Rig]
) -> None:
    """Prone at F8 from the announce Turn: the resume crawls on from there
    with what is left, and neither adds Prone again nor spends the goblin's
    Reaction a second time (which would be refused)."""
    rig, sequences, goblin = _paused(
        session_factory,
        DrawnRoute(squares=PAST_GOBLIN + ("D8",)),
        adjudication=_Checkpointing,
    )
    closing.append(rig)
    assert sequences.started is not None
    hit = sequences.started.records
    disposition = _deliver(rig, sequences, None, hit, delivered=1)
    assert disposition is PipelineDisposition.DELIVERED
    facts = _facts(rig.seen.writer)
    assert facts["status"] == "stopped" and facts["final_position"] == "E9"
    assert facts["stopped_by"] == "no movement left"
    assert _spent(rig) == 30
    assert _prone(rig) == 1
    assert _kinds(rig).count("reaction") == 1
    # The resume narrates only what comes after the checkpoint.
    assert "rpg_adjudication" not in dict(rig.seen.writer)


# -- M2b3b: a resumed move's later pause is its own Turn (ADR-015b 15b-50) ---


def _with_triggers(sequences: _Sequences, *steps: int) -> MoveContinuation:
    """The paused move's continuation with a later trigger at each of
    *steps*."""
    assert sequences.started is not None
    rest = sequences.started.continuation
    assert rest is not None and rest.paused_by
    later = tuple((f"opportunity_attack:other:{n}:x", n) for n in steps)
    return dataclasses.replace(rest, triggers=(*rest.triggers, *later))


def test_a_later_pause_narrates_its_hit_and_asks_again(
    session_factory: Any, closing: list[_Rig]
) -> None:
    """Prone at F8, kept going; a later attack at D8 asks again. The Turn
    crawls only to D8, narrates both hits and the question, and checkpoints
    there: the move now rests at D8, and the attack at D6, which a crawl
    from D8 with 20 ft left can't leave, never comes."""
    other = SubjectReference(kind="creature", subject_id=uuid4())
    rig, sequences, goblin = _paused(
        session_factory,
        DrawnRoute(squares=(*PAST_AND_ON, "E5"), dash=True),
        others=(other,),
    )
    closing.append(rig)
    later = _with_triggers(sequences, 6, 8)
    second, third = (t for t, _ in later.triggers[-2:])
    goblin_ref = SubjectReference(kind="creature", subject_id=goblin.subject_id)
    prone = _hit(rig, goblin, later.paused_by, goblin_ref, ConditionKind.PRONE)
    hit = _hit(rig, goblin, second, other, ConditionKind.POISONED)
    result = _resume(rig, sequences, None, (prone, hit), later, due=second)
    assert result.pipeline_error_summary is None, result.pipeline_error_summary
    assert result.disposition is PipelineDisposition.DELIVERED
    # A checkpoint, not the end of the sequence.
    assert not sequences.completed
    [(sequence_id, delivered, _)] = sequences.checkpoints
    assert sequences.started is not None
    assert (sequence_id, delivered) == (sequences.started.sequence_id, 2)
    [(rest, unreached)] = sequences.paused
    assert rest is not None
    assert (rest.paused_at, rest.paused_by) == (6, second)
    assert rest.travelled[rest.paused_at] == "D8"
    assert unreached == (third,)
    # The move went as far as the later pause, crawling.
    hero = rig.revisions()[-1].snapshot.token(fixture.HERO)
    assert hero is not None and coords.label(hero.square) == "D8"
    assert _spent(rig) == 40
    # Both hits are applied and both Reactions spent with this Turn.
    assert _prone(rig) == 1
    assert coordination.reaction_spent(_document(rig), goblin_ref)
    assert coordination.reaction_spent(_document(rig), other)
    # The Writer narrates the hits, then asks again.
    ledger = json.loads(dict(rig.seen.writer)["rpg_adjudication"])
    *hits, asked = ledger["views"]
    assert len(hits) == 2
    assert asked["player_facing_summary"] == f"Decision needed: {KEEP_GOING}"
    assert ledger["pending_player_roll_instruction"] == asked["player_facing_summary"]


def test_a_later_pause_resumes_from_where_it_last_paused(
    session_factory: Any, closing: list[_Rig]
) -> None:
    """After the later pause at D8 is delivered, the final delivery walks on
    from D8, narrating only what came after it."""
    other = SubjectReference(kind="creature", subject_id=uuid4())
    rig, sequences, goblin = _paused(
        session_factory, DrawnRoute(squares=PAST_AND_ON, dash=True), others=(other,)
    )
    closing.append(rig)
    later = _with_triggers(sequences, 6)
    [(second, _)] = later.triggers[-1:]
    hit = _hit(rig, goblin, second, other, ConditionKind.POISONED)
    paused = _resume(rig, sequences, None, (hit,), later, due=second)
    assert paused.pipeline_error_summary is None, paused.pipeline_error_summary
    [(rest, _)] = sequences.paused
    assert rest is not None
    disposition = _deliver(rig, sequences, None, (hit,), rest, delivered=1)
    assert disposition is PipelineDisposition.DELIVERED
    assert len(sequences.completed) == 1
    facts = _facts(rig.seen.writer)
    assert facts["status"] == "completed" and facts["final_position"] == "D6"
    assert facts["distance_travelled_ft"] == 10
    assert _spent(rig) == 40
    assert "rpg_adjudication" not in dict(rig.seen.writer)


def test_a_later_pause_at_the_same_attack_moves_nothing(
    session_factory: Any, closing: list[_Rig]
) -> None:
    """The announce Turn delivered the hit at F8; the sequence then asks
    again at the same attack (its rider's save came first). The Turn moves
    no one: the move still rests at F8."""
    rig, sequences, goblin = _paused(
        session_factory,
        DrawnRoute(squares=PAST_GOBLIN + ("D8",)),
        adjudication=_Checkpointing,
    )
    closing.append(rig)
    start = sequences.started
    assert start is not None and start.continuation is not None
    before = rig.revisions()
    # Any operation the checkpoint did not deliver: here, the hit's record
    # again with no Reaction or effect of its own.
    save = start.records[0].model_copy(update={"reaction": None, "sheet_effects": ()})
    paused_by = start.continuation.paused_by
    result = _resume(
        rig, sequences, None, (*start.records, save), delivered=1, due=paused_by
    )
    assert result.pipeline_error_summary is None, result.pipeline_error_summary
    assert rig.revisions() == before
    assert _spent(rig) == 20 and _prone(rig) == 1
    assert not sequences.completed
    assert sequences.checkpoints[-1][1] == 2
    rest, _ = sequences.paused[-1]
    assert rest is not None
    assert (rest.paused_at, rest.paused_by) == (
        start.continuation.paused_at,
        paused_by,
    )


def test_a_later_pause_the_move_no_longer_reaches_fails_typed(
    session_factory: Any, closing: list[_Rig]
) -> None:
    """Prone at F8 with Dash, the crawl can't leave D6: a pause due there
    names an attack the move doesn't reach, and the Turn fails rather than
    narrate it."""
    other = SubjectReference(kind="creature", subject_id=uuid4())
    rig, sequences, goblin = _paused(
        session_factory,
        DrawnRoute(squares=(*PAST_AND_ON, "E5"), dash=True),
        others=(other,),
    )
    closing.append(rig)
    later = _with_triggers(sequences, 8)
    [(trigger, _)] = later.triggers[-1:]
    goblin_ref = SubjectReference(kind="creature", subject_id=goblin.subject_id)
    prone = _hit(rig, goblin, later.paused_by, goblin_ref, ConditionKind.PRONE)
    before = rig.revisions()
    result = _resume(rig, sequences, None, (prone,), later, due=trigger)
    assert result.disposition is not PipelineDisposition.DELIVERED
    assert "no longer reaches" in (result.pipeline_error_summary or "")
    assert rig.revisions() == before
    assert not sequences.checkpoints and not sequences.completed


def test_the_announce_turn_records_the_attacks_its_hit_rules_out(
    session_factory: Any, closing: list[_Rig], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Prone at F8 with Dash: the crawl can't leave D6, so a later attack
    there never comes, and the announce Turn's sequence says so; one at D8
    still can."""
    from afterworlds.pipeline.rpg.spatial_turn import SpatialTurnService

    real = SpatialTurnService.continuation

    def with_later(*args: Any) -> MoveContinuation:
        rest = real(*args)
        later = (
            ("opportunity_attack:other:6:x", 6),
            ("opportunity_attack:other:8:x", 8),
        )
        return dataclasses.replace(rest, triggers=(*rest.triggers, *later))

    monkeypatch.setattr(SpatialTurnService, "continuation", staticmethod(with_later))
    rig, sequences, _ = _paused(
        session_factory,
        DrawnRoute(squares=(*PAST_AND_ON, "E5"), dash=True),
        adjudication=_Checkpointing,
    )
    closing.append(rig)
    assert sequences.started is not None
    assert sequences.started.unreached == ("opportunity_attack:other:8:x",)
