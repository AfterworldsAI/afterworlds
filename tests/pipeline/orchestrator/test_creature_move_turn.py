"""A GameMaster creature's move through the Turn (issue #211 M2b3c1,
ADR-015b Group 18).

The adjudication pass plans each ``creature_move`` on the scene's map before
any die; the delivered Turn stages the map's next revision and commits the
creature's spend with its turn's other edges. The Writer gets the moves the
party sees; the GameMaster alone gets the map as it truly is.

The real adjudication pass runs here with a stub provider. The Rules Package
types no creature Speed yet, so the goblin walks on a stand-in 30-ft Speed
(``tests.pipeline.rpg.test_creature_moves``).
"""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID, uuid4

import pytest

from afterworlds.mapper import coords, fixture
from afterworlds.models.dnd5e_state import InitiativeEntry, SubjectReference
from afterworlds.models.enums import RollVisibility
from afterworlds.models.rpg import SubjectRef
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import creature_moves
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
from afterworlds.services.dnd5e_state import coordination
from afterworlds.services.dnd5e_state.turn import TurnCreature
from tests.pipeline.orchestrator.test_encounter_movement import _kinds, _reader
from tests.pipeline.orchestrator.test_spatial_turn import _make_rig, _Rig
from tests.pipeline.rpg.test_adjudication_service import _FakeProvider
from tests.pipeline.rpg.test_creature_moves import _with_walk
from tests.pipeline.rpg.test_reactions import GOBLIN_TEMPLATE
from tests.pipeline.rpg.test_weapon_attacks import _creature


class _Pass:
    """The real adjudication pass, its provider stubbed to propose *rolls*
    and its readers on the rig's store."""

    def __init__(self, session_factory: Any, goblin: TurnCreature) -> None:
        self._factory = session_factory
        self.goblin = goblin
        self.rolls: list[dict[str, Any]] = []
        self.kw: dict[str, Any] = {}
        self.sheet: Any = None

    def is_adjudicable(self, sheet: object) -> bool:
        return True

    def _coordination(self, story_id: UUID) -> Any:
        with self._factory() as s:
            return coordination.read(s, story_id)

    def _subject(self, _story: UUID, ref: SubjectRef) -> Any:
        if ref.kind == "creature":
            assert ref.subject_id == self.goblin.subject_id
            return self.goblin
        return self.sheet

    def adjudicate(self, ctx: Any, state: Any, sheet: Any, dice: Any, **kw: Any) -> Any:
        self.kw, self.sheet = kw, sheet
        service = RpgAdjudicationPassService(
            adapter=D20RulesSystemAdapter(),
            subject_loader=self._subject,
            coordination_loader=self._coordination,
            bounded_loader=lambda _story, _ref: [],
            aura_loader=lambda _story: [],
        )
        kw["provider"] = _FakeProvider(self.rolls)
        return service.adjudicate(ctx, state, sheet, dice, **kw)


def _move(goblin: TurnCreature, *route: str, **over: Any) -> dict[str, Any]:
    return {
        "check_label": "The goblin moves",
        "subsystem_tag": "movement",
        "visibility": RollVisibility.SHOWN.value,
        "operation": "creature_move",
        "creature_move": {
            "mover": {"kind": "creature", "subject_id": str(goblin.subject_id)},
            "route": list(route),
            "dash": False,
            "disengage": False,
            "aware_of": [],
            **over,
        },
    }


def _setup(session_factory: Any) -> tuple[_Rig, _Pass, TurnCreature]:
    """The mill yard (no hidden things) in combat, the goblin's turn begun."""
    goblin = _creature(GOBLIN_TEMPLATE, hp=10)
    snapshot = fixture.build(
        fixture.FixtureRefs(goblin_ref=f"creature:{goblin.subject_id}"),
        with_hidden=False,
    )
    adjudication = _Pass(session_factory, goblin)
    rig = _make_rig(
        session_factory,
        snapshot,
        coordination_reader=_reader(session_factory),
        adjudication=adjudication,
        subject_loader=adjudication._subject,  # noqa: SLF001
    )
    adjudication.sheet = rig.sheet
    hero = SubjectReference(kind="character", subject_id=rig.sheet.sheet_id)
    goblin_ref = SubjectReference(kind="creature", subject_id=goblin.subject_id)
    order = (
        InitiativeEntry(subject=goblin_ref, total=15),
        InitiativeEntry(subject=hero, total=9),
    )
    with session_factory() as s:
        read = coordination.read(s, rig.story_id)
        doc, start = coordination.start_encounter(
            read.document, order, encounter_id=uuid4()
        )
        doc, begin = coordination.apply_edge(
            doc, "begin", goblin_ref, begun_this_turn=False
        )
        coordination.commit(s, read, doc, (start, begin), turn_id=uuid4(), now="t")
        s.commit()
    return rig, adjudication, goblin


@pytest.fixture()
def turn(session_factory: Any, monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.setattr(creature_moves, "_template_facts", _with_walk)
    rig, adjudication, goblin = _setup(session_factory)
    yield rig, adjudication, goblin
    rig.orch.close()


def _square(rig: _Rig, token_id: str) -> str:
    token = rig.revisions()[-1].snapshot.token(token_id)
    assert token is not None and token.square is not None
    return coords.label(token.square)


def _ledger(rig: _Rig, name: str) -> list[str]:
    return [c for n, c in rig.seen.writer if n == name]


def test_the_goblin_s_move_is_staged_and_its_spend_committed(turn: Any) -> None:
    rig, adjudication, goblin = turn
    adjudication.rolls = [_move(goblin, "E8")]
    before = len(rig.revisions())
    result = rig.turn("I wait for it, sword ready.")
    assert (
        result.disposition is PipelineDisposition.DELIVERED
    ), result.pipeline_error_summary
    assert _square(rig, fixture.GOBLIN) == "E8"
    assert len(rig.revisions()) == before + 1
    assert _kinds(rig) == ["start_encounter", "begin", "move"]
    with rig.session_factory() as s:
        document = coordination.read(s, rig.story_id).document
    goblin_ref = SubjectReference(kind="creature", subject_id=goblin.subject_id)
    assert coordination.spent_ft(document, goblin_ref) == 10
    [facts] = _ledger(rig, "rpg_creature_movement")
    [moved] = json.loads(facts)["creature_moves"]
    assert moved["creature"] == "goblin warrior"
    assert (moved["from"], moved["to"]) == ("G8", "E8")
    assert moved["distance_travelled_ft"] == 10
    assert moved["stopped_short"] is False


def test_only_the_gamemaster_sees_the_map_as_it_is(turn: Any) -> None:
    rig, adjudication, goblin = turn
    adjudication.rolls = [_move(goblin, "E8")]
    rig.turn("I wait for it, sword ready.")
    gm_map = adjudication.kw["gamemaster_map"]
    assert gm_map is not None
    assert f"token {fixture.GOBLIN} is creature:{goblin.subject_id}" in gm_map
    assert all("GameMaster map" not in c for _, c in rig.seen.writer)


def test_a_creature_runs_into_a_party_member_it_did_not_know_was_there(
    turn: Any,
) -> None:
    """The Owner's call: it knows the ground, not where the hero is unless
    it perceived them. Its planned route runs through the hero's square."""
    rig, adjudication, goblin = turn
    adjudication.rolls = [_move(goblin, "C5", "B5")]
    result = rig.turn("I hold my breath in the shadows.")
    assert (
        result.disposition is PipelineDisposition.DELIVERED
    ), result.pipeline_error_summary
    assert _square(rig, fixture.GOBLIN) == "C5"
    [facts] = _ledger(rig, "rpg_creature_movement")
    [moved] = json.loads(facts)["creature_moves"]
    assert moved["stopped_short"] is True


def test_a_creature_that_knows_where_the_hero_is_cannot_walk_through_them(
    turn: Any,
) -> None:
    rig, adjudication, goblin = turn
    adjudication.rolls = [_move(goblin, "C5", "B5", aware_of=[fixture.HERO])]
    before = rig.revisions()
    result = rig.turn("I hold my ground.")
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    assert rig.revisions() == before
    assert _kinds(rig) == ["start_encounter", "begin"]


def test_a_route_beyond_its_speed_is_refused_and_nothing_changes(turn: Any) -> None:
    rig, adjudication, goblin = turn
    adjudication.rolls = [_move(goblin, "A1")]
    before = rig.revisions()
    result = rig.turn("I wait.")
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "refused" in (result.pipeline_error_summary or "")
    assert rig.revisions() == before
    assert _kinds(rig) == ["start_encounter", "begin"]


def test_a_dash_lasts_the_creature_s_whole_turn_across_turns(turn: Any) -> None:
    """``glossary.dash``: extra movement "for the current turn". A creature
    that Dashed on one leg walks its next leg, a Turn later, on the doubled
    budget without spending another action."""
    rig, adjudication, goblin = turn
    adjudication.rolls = [_move(goblin, "E8", dash=True)]
    first = rig.turn("I wait for it, sword ready.")
    assert (
        first.disposition is PipelineDisposition.DELIVERED
    ), first.pipeline_error_summary
    adjudication.rolls = [_move(goblin, "H1")]
    second = rig.turn("I keep still.")
    assert (
        second.disposition is PipelineDisposition.DELIVERED
    ), second.pipeline_error_summary
    assert _square(rig, fixture.GOBLIN) == "H1"
    with rig.session_factory() as s:
        document = coordination.read(s, rig.story_id).document
    goblin_ref = SubjectReference(kind="creature", subject_id=goblin.subject_id)
    spent = coordination.spent_ft(document, goblin_ref)
    assert spent is not None and 30 < spent <= 60
    keys = [u.key for u in document.uses if u.subject == goblin_ref]
    assert keys == ["glossary.action/action", "glossary.dash/dash"]
