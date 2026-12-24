"""CRD Issue 15d (#231 M1): the Marilith's Reactive through a delivered
Turn (``test_opportunity_attack_turn``'s mill yard, a Marilith at G8).

Ordinary delivery: its Opportunity Attack is offered and taken, and the
committed Reaction records the turn it was taken in. Spent on an earlier
turn, in the stored document or one stored before ``taken_in_turn``, the move
past it refuses before anything is committed; spent in the hero's own turn,
the move goes through untouched.
"""

from __future__ import annotations

from typing import Any
from uuid import uuid4

import pytest
import sqlalchemy as sa

from afterworlds.models.dnd5e_state import SubjectReference
from afterworlds.persistence.orm.dnd5e_state import RpgTurnCoordinationORM
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg.spatial_turn import DrawnRoute
from afterworlds.services.dnd5e_state import coordination
from tests.pipeline.orchestrator import test_opportunity_attack_turn as yard
from tests.pipeline.orchestrator.test_encounter_movement import _kinds
from tests.pipeline.orchestrator.test_opportunity_attack_turn import (
    PAST_GOBLIN,
    _document,
    _setup,
)
from tests.pipeline.orchestrator.test_spatial_turn import _facts, _Rig

MARILITH = "monsters.marilith.marilith"
OTHER = SubjectReference(kind="creature", subject_id=uuid4())


@pytest.fixture()
def closing() -> Any:
    rigs: list[_Rig] = []
    yield rigs
    for rig in rigs:
        rig.orch.close()


@pytest.fixture(autouse=True)
def _a_marilith(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(yard, "GOBLIN_TEMPLATE", MARILITH)


def _ref(creature: Any) -> SubjectReference:
    return SubjectReference(kind="creature", subject_id=creature.subject_id)


def _spend(rig: _Rig, marilith: Any, *, earlier: bool, legacy: bool = False) -> None:
    """Commit the Marilith's Reaction in the hero's turn or, *earlier*, in
    OTHER's turn before the hero's next one. *legacy*: then strip
    ``taken_in_turn`` from the stored JSON."""
    hero = SubjectReference(kind="character", subject_id=rig.sheet.sheet_id)
    them = _ref(marilith)
    with rig.session_factory() as s:
        read = coordination.read(s, rig.story_id)
        doc, edges = read.document, []
        if earlier:
            # hero (15), marilith (9), OTHER (5): the Marilith reacts on
            # OTHER's turn, and the next round's hero turn begins.
            for kind, who in (
                ("end", hero),
                ("begin", them),
                ("end", them),
                ("begin", OTHER),
            ):
                doc, edge = coordination.apply_edge(
                    doc, kind, who, begun_this_turn=False
                )
                edges.append(edge)
        doc, edge = coordination.take_reaction(doc, them)
        edges.append(edge)
        if earlier:
            for kind, who in (("end", OTHER), ("begin", hero)):
                doc, edge = coordination.apply_edge(
                    doc, kind, who, begun_this_turn=False
                )
                edges.append(edge)
        coordination.commit(s, read, doc, tuple(edges), turn_id=uuid4(), now="t")
        s.commit()
    if legacy:
        with rig.session_factory() as s:
            row = s.get(RpgTurnCoordinationORM, str(rig.story_id))
            assert row is not None
            stored = dict(row.document)
            encounter = dict(stored["encounter"])
            encounter["reactions_spent"] = [
                {k: v for k, v in r.items() if k != "taken_in_turn"}
                for r in encounter["reactions_spent"]
            ]
            s.execute(
                sa.update(RpgTurnCoordinationORM)
                .where(RpgTurnCoordinationORM.story_id == str(rig.story_id))
                .values(document={**stored, "encounter": encounter})
            )
            s.commit()


def test_the_marilith_s_attack_is_offered_and_its_turn_recorded(
    session_factory: Any, closing: list[_Rig]
) -> None:
    rig, reacting, marilith = _setup(session_factory, hits=False, others=(OTHER,))
    closing.append(rig)
    assert marilith.stored.state.template_record_key == MARILITH
    result = rig.turn("I slip past the marilith.", DrawnRoute(squares=PAST_GOBLIN))
    assert (
        result.disposition is PipelineDisposition.DELIVERED
    ), result.pipeline_error_summary
    assert reacting.triggers and reacting.triggers[0].reactor == _ref(marilith)
    assert _kinds(rig) == ["start_encounter", "begin", "move", "reaction"]
    document = _document(rig)
    assert document.encounter is not None and document.active is not None
    [spent] = document.encounter.reactions_spent
    assert spent.taken_in_turn == document.active.instance
    assert coordination.reaction_spent_this_turn(document, _ref(marilith))


@pytest.mark.parametrize("legacy", [False, True])
def test_a_reaction_from_an_earlier_turn_refuses_the_move_before_any_commit(
    session_factory: Any, closing: list[_Rig], legacy: bool
) -> None:
    rig, reacting, marilith = _setup(session_factory, others=(OTHER,))
    closing.append(rig)
    _spend(rig, marilith, earlier=True, legacy=legacy)
    kinds, before = _kinds(rig), rig.revisions()
    result = rig.turn("I slip past the marilith.", DrawnRoute(squares=PAST_GOBLIN))
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "'s Reactive may give it" in (result.pipeline_error_summary or ""), result
    assert reacting.triggers is None  # never offered
    assert rig.revisions() == before and _kinds(rig) == kinds


#: PAST_GOBLIN, then out of the Hydra's 10-ft reach (E9 is 10 ft from G8).
PAST_HYDRA = (*PAST_GOBLIN, "D9")


@pytest.mark.parametrize("spent", [False, True])
def test_a_hydra_s_attack_is_offered_and_its_spent_reaction_refuses(
    session_factory: Any,
    closing: list[_Rig],
    monkeypatch: pytest.MonkeyPatch,
    spent: bool,
) -> None:
    """Reactive Heads (:9765), through the Turn. Ordinary: the unspent Hydra's
    one trigger is offered and taken. With its Reaction already spent in the
    hero's turn, the move past it refuses before any commit, where the record
    alone would have silently passed it over."""
    monkeypatch.setattr(yard, "GOBLIN_TEMPLATE", "monsters.hydra.hydra")
    rig, reacting, hydra = _setup(session_factory, hits=False, others=(OTHER,))
    closing.append(rig)
    route = DrawnRoute(squares=PAST_HYDRA)
    if not spent:
        result = rig.turn("I slip past the hydra.", route)
        assert (
            result.disposition is PipelineDisposition.DELIVERED
        ), result.pipeline_error_summary
        assert reacting.triggers and reacting.triggers[0].reactor == _ref(hydra)
        assert _kinds(rig) == ["start_encounter", "begin", "move", "reaction"]
        assert coordination.reaction_spent(_document(rig), _ref(hydra))
        return
    _spend(rig, hydra, earlier=False)
    kinds, before = _kinds(rig), rig.revisions()
    again = rig.turn("I slip past the hydra.", route)
    assert again.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "Reactive Heads may give it an extra Reaction" in (
        again.pipeline_error_summary or ""
    ), again
    assert reacting.triggers is None
    assert rig.revisions() == before and _kinds(rig) == kinds


@pytest.mark.parametrize(
    ("template", "earlier"),
    [(MARILITH, True), ("monsters.hydra.hydra", False)],
)
def test_an_unseen_reactor_s_guard_is_not_named_to_the_player(
    session_factory: Any,
    closing: list[_Rig],
    monkeypatch: pytest.MonkeyPatch,
    template: str,
    earlier: bool,
) -> None:
    """The same guards with the G8 reactor hidden from the party: the move
    still refuses before any commit, but the player's summary names neither
    the token, the creature, its trait nor its Reaction. The tests above are
    the shown controls."""
    monkeypatch.setattr(yard, "GOBLIN_TEMPLATE", template)
    build = yard.fixture.build

    def hidden_build(*args: Any, **kwargs: Any) -> Any:
        snap = build(*args, **kwargs)
        return snap.model_copy(
            update={
                "tokens": tuple(
                    (
                        t.model_copy(update={"hidden": True})
                        if t.token_id == yard.fixture.GOBLIN
                        else t
                    )
                    for t in snap.tokens
                )
            }
        )

    monkeypatch.setattr(yard.fixture, "build", hidden_build)
    rig, reacting, creature = _setup(session_factory, others=(OTHER,))
    closing.append(rig)
    _spend(rig, creature, earlier=earlier)
    kinds, before = _kinds(rig), rig.revisions()
    route = PAST_HYDRA if template != MARILITH else PAST_GOBLIN
    result = rig.turn("I slip across the yard.", DrawnRoute(squares=route))
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    summary = (result.pipeline_error_summary or "").lower()
    assert "can't be resolved here yet" in summary, summary
    for leak in (yard.fixture.GOBLIN, "marilith", "hydra", "reactive", "reaction"):
        assert leak not in summary, (leak, summary)
    assert reacting.triggers is None
    assert rig.revisions() == before and _kinds(rig) == kinds


def test_a_reaction_spent_this_turn_lets_the_move_through(
    session_factory: Any, closing: list[_Rig]
) -> None:
    rig, reacting, marilith = _setup(session_factory, others=(OTHER,))
    closing.append(rig)
    _spend(rig, marilith, earlier=False)
    result = rig.turn("I slip past the marilith.", DrawnRoute(squares=PAST_GOBLIN))
    assert (
        result.disposition is PipelineDisposition.DELIVERED
    ), result.pipeline_error_summary
    assert not reacting.triggers
    assert _facts(rig.seen.writer)["final_position"] == "E9"
