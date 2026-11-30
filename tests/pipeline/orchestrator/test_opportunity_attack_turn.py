"""A move that triggers an Opportunity Attack, through the Turn (issue #211
M2b, ADR-015b 15b-42 and 15b-44).

Code checks the trigger before any die and shows it to the GameMaster in
the ledger; the move resolves after adjudication, stopped at the
interruption point when the attack changed the mover. A taken attack's
Reaction is logged with the delivered Turn.
"""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID, uuid4

import pytest

from afterworlds.mapper import coords, fixture
from afterworlds.models.dnd5e_state import (
    InitiativeEntry,
    SubjectReference,
    TurnCoordination,
)
from afterworlds.models.enums import RollVisibility
from afterworlds.models.rpg import ReactionRef, RollProposal, SubjectRef
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.models import AdjudicationPassResult
from afterworlds.pipeline.rpg.reactions import OpportunityTrigger
from afterworlds.pipeline.rpg.spatial_turn import DrawnRoute
from afterworlds.services.dnd5e_state import coordination
from afterworlds.services.dnd5e_state.turn import TurnCreature
from tests.pipeline.orchestrator.test_encounter_movement import _kinds, _reader
from tests.pipeline.orchestrator.test_spatial_turn import _facts, _make_rig, _Rig
from tests.pipeline.rpg.test_reactions import GOBLIN_TEMPLATE
from tests.pipeline.rpg.test_weapon_attacks import _creature

#: Up beside the goblin at G8 (F8), then away from it (E9): leaving its
#: reach at F8.
PAST_GOBLIN = ("B5", "C6", "D7", "E8", "F8", "E9")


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
    session_factory: Any, *, taken: bool = True, hits: bool = True
) -> tuple[_Rig, _Reacting, TurnCreature]:
    goblin = _creature(GOBLIN_TEMPLATE, hp=10)
    snapshot = fixture.build(
        fixture.FixtureRefs(goblin_ref=f"creature:{goblin.subject_id}"),
        with_hidden=False,
    )
    reacting = _Reacting(session_factory, goblin, taken=taken, hits=hits)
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
    )
    holder["rig"] = rig
    reacting.story_id = rig.story_id
    hero = SubjectReference(kind="character", subject_id=rig.sheet.sheet_id)
    goblin_ref = SubjectReference(kind="creature", subject_id=goblin.subject_id)
    order = (
        InitiativeEntry(subject=hero, total=15),
        InitiativeEntry(subject=goblin_ref, total=9),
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
