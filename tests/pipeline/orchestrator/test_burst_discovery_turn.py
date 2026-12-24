"""#261 P2 (CRD Issue 15d, #231 M1): Burst of Ingenuity's story scan rests
on the story's discovery snapshot, taken before it and rechecked at commit.

A check, contest or Initiative scans the story for a Sphinx of Wonder
(``service._burst``); finding none lets the roll play, so a sphinx added
between that read and the Turn's commit must fail the commit, as a new aura
holder does. The fall's holder scans (``service.fall_auras``) take their own
snapshot for the same reason. Controls: the same Turns with nothing added are
delivered; an operation no Burst holder bears on, or a service with no story
reader, takes no snapshot.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

import pytest

from afterworlds.api.pipeline_wiring import (
    _make_rpg_discovery_reader,
    _make_rpg_template_loader,
)
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import burst
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
from afterworlds.services.dnd5e_state import store as state_store
from afterworlds.services.dnd5e_state.turn import RpgTurnHold
from tests.pipeline.orchestrator.test_m1_contributor_turns import (
    _Pass,
    _read,
    _story,
)
from tests.pipeline.orchestrator.test_rage_turn import _FakeProvider
from tests.pipeline.rpg.test_ac1_contributor_comparison import _creature

CLIMB: dict[str, Any] = {
    "check_label": "Athletics Check",
    "subsystem_tag": "climb",
    "visibility": "shown",
    "operation": "fixed_dc_check",
    "check_identity": "glossary.climbing/difficult_climb",
}


def _sphinx() -> Any:
    return _creature(
        {
            "creature": burst.SPHINX_OF_WONDER,
            "hp": 24,
            "spent": {f"{burst.SPHINX_OF_WONDER}/{burst.ENTRY}": [0, 2]},
        }
    )


def _add(factory: Any, story_id: UUID, creature: Any, binding: Any) -> None:
    """A creature joins the story (another writer, mid-Turn)."""
    with factory() as s:
        state_store.create_creature(
            s, story_id, "Quill", creature.stored.state, binding, now="t"
        )
        s.commit()


def _service(factory: Any, **kw: Any) -> RpgAdjudicationPassService:
    return RpgAdjudicationPassService(
        adapter=D20RulesSystemAdapter(),
        aura_loader=lambda _story: [],
        discovery_reader=_make_rpg_discovery_reader(factory),
        template_loader=_make_rpg_template_loader(factory),
        **kw,
    )


class _Racing(_Pass):
    """The real pass with production's story readers; *race* runs after the
    pass read the story and before the Turn commits."""

    race: Any = None
    prepared: Any = None

    def adjudicate(self, ctx: Any, state: Any, sheet: Any, dice: Any, **kw: Any) -> Any:
        self.sheet = sheet
        service = _service(
            self._factory,
            subject_loader=self._subject,
            coordination_loader=lambda story: _read(self._factory, story),
            bounded_loader=lambda _story, _ref: [],
        )
        kw["provider"] = _FakeProvider(self.rolls)
        result = service.adjudicate(ctx, state, self._held(sheet), dice, **kw)
        self.prepared = result
        if self.race is not None:
            self.race()
        return result


def _rig(session_factory: Any, monkeypatch: pytest.MonkeyPatch) -> Any:
    rig, adjudication, _ = _story(
        session_factory, monkeypatch, {"cls": "classes.fighter", "level": 1}
    )
    adjudication.__class__ = _Racing
    # The commit-time recheck (production wires it).
    rig.orch._rpg_turn_hold = RpgTurnHold(  # noqa: SLF001
        session_factory, lambda: "2026-01-01T00:00:00Z"
    )
    return rig, adjudication


@pytest.mark.parametrize("raced", [False, True], ids=["control", "sphinx-added"])
def test_a_sphinx_added_before_commit_fails_the_checks_turn(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, raced: bool
) -> None:
    rig, adjudication = _rig(session_factory, monkeypatch)
    try:
        adjudication.rolls = [CLIMB]  # no range stated: no sphinx in the story
        if raced:
            adjudication.race = lambda: _add(
                session_factory, rig.story_id, _sphinx(), rig.sheet.stored.binding
            )
        result = rig.turn("I climb the crumbling wall.")
        if raced:
            assert (
                result.disposition is PipelineDisposition.PIPELINE_ERROR
            ), result.disposition
            assert "changed during the turn" in (result.pipeline_error_summary or "")
        else:
            assert (
                result.disposition is PipelineDisposition.DELIVERED
            ), result.pipeline_error_summary
        # The scan's snapshot is the Turn's, taken before it.
        assert adjudication.prepared.discovery is not None
    finally:
        rig.orch.close()


def test_only_a_roll_burst_scans_for_takes_a_snapshot(session_factory: Any) -> None:
    """Service level: a check and an encounter's start (its Initiative) each
    snapshot, though no sphinx is found (a check has no edge or forced save,
    so before #261 it took none); an attack with no forced save does not;
    nor does any roll with no story reader wired."""
    from afterworlds.models.rpg import RollProposal
    from tests.pipeline.rpg.test_encounters import _start
    from tests.pipeline.rpg.test_shared_damage import _fighter
    from tests.pipeline.rpg.test_turn_sequencing import actor_turn
    from tests.pipeline.rpg.test_weapon_attacks import _proposal

    fighter, wolf = _fighter(), _creature({"creature": "animals.wolf", "hp": 11})
    story = uuid4()

    from afterworlds.models.dnd5e_state import TurnCoordination
    from afterworlds.services.dnd5e_state.coordination import StoredCoordination

    def discovery(proposal: RollProposal, **kw: Any) -> Any:
        idle = kw.pop("idle", False)  # no turn active: combat can start
        service = (_service if not kw.pop("unwired", False) else _unwired)(
            session_factory,
            subject_loader=lambda _s, _r: wolf,
            coordination_loader=(
                (lambda _s: StoredCoordination(story, 1, TurnCoordination()))
                if idle
                else actor_turn(fighter)
            ),
            bounded_loader=lambda _story, _ref: [],
        )
        return service.prepare_turn(story, fighter, [proposal]).discovery

    climb = RollProposal.model_validate(CLIMB)
    assert discovery(climb) is not None
    assert discovery(_start([fighter, wolf]), idle=True) is not None
    assert discovery(_proposal(wolf, fighter.items[0])) is None  # an attack
    assert discovery(climb, unwired=True) is None


def _unwired(_factory: Any, **kw: Any) -> RpgAdjudicationPassService:
    return RpgAdjudicationPassService(
        adapter=D20RulesSystemAdapter(), aura_loader=lambda _story: [], **kw
    )


def test_the_fall_scan_returns_the_snapshot_it_took_first(
    session_factory: Any,
) -> None:
    from tests.pipeline.rpg.test_burst_of_ingenuity import _token
    from tests.pipeline.rpg.test_shared_damage import _fighter

    fighter, story = _fighter(), uuid4()
    tokens = [_token(f"character:{fighter.sheet_id}", (0, 0))]
    snapshot = _service(session_factory).fall_auras(story, fighter, tokens)
    assert snapshot is not None and snapshot[0] == story
    assert _unwired(session_factory).fall_auras(story, fighter, tokens) is None


def _fall_rig(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, raced: bool
) -> tuple[Any, Any, list[Any], list[str]]:
    """The raging fall into the mill's pit (no sphinx anywhere), with the
    real fall check, production's story readers and the commit recheck.
    *raced*: a creature joins the story right after the fall's scan. Returns
    the rig, its sequence service, the fall's snapshots and the dice drawn."""
    from afterworlds.mapper import fixture
    from afterworlds.pipeline.rpg.dice import SystemRandomDiceService
    from afterworlds.pipeline.rpg.sequence import ActionResolutionService
    from afterworlds.services.dnd5e_state.turn import TurnCharacter
    from tests.pipeline.orchestrator import test_spatial_turn as spatial
    from tests.pipeline.orchestrator.test_relentless_fall_turn import (
        AT,
        _faces,
        _Prepares,
    )
    from tests.pipeline.rpg.test_rage import selected_index
    from tests.pipeline.rpg.test_relentless_persistent_rage import _raging

    rolled: list[str] = []

    def roll(self: object, expression: str) -> Any:
        from afterworlds.models.rpg import DiceResult

        rolled.append(expression)
        raw = _faces(expression)
        return DiceResult(expression=expression, raw_rolls=raw, chosen=sum(raw))

    monkeypatch.setattr(SystemRandomDiceService, "roll", roll)
    hero = _raging(11, current=AT)
    monkeypatch.setattr(spatial, "srd_character", lambda: hero)
    real = _service(session_factory)
    scans: list[Any] = []

    class _Falling(_Prepares):
        def fall_auras(self, story_id: Any, mover: Any, *rest: Any) -> Any:
            snapshot = real.fall_auras(story_id, mover, *rest)
            scans.append(snapshot)
            if raced:
                _add(session_factory, story_id, _sphinx(), mover.stored.binding)
            return snapshot

    adjudication = _Falling()
    snap = fixture.build(fixture.FixtureRefs(hero_ref=f"character:{hero.sheet_id}"))
    rig = spatial._make_rig(  # noqa: SLF001
        session_factory, snapshot=snap, adjudication=adjudication
    )
    rig.orch._rpg_turn_hold = RpgTurnHold(  # noqa: SLF001
        session_factory, lambda: "2026-01-01T00:00:00Z"
    )
    state = rig.orch._rpg_session_resolver(rig.story_id)  # noqa: SLF001

    def current(_story: UUID) -> Any:
        with session_factory() as s:
            stored = state_store.get_character(s, rig.sheet.sheet_id)
        assert stored is not None
        return state, TurnCharacter(stored, (), (), selected_index())

    sequences = ActionResolutionService(
        adjudication,  # type: ignore[arg-type]
        D20RulesSystemAdapter(),
        SystemRandomDiceService(),
        session_factory,
        current,
    )
    rig.orch._rpg_sequence_service = sequences  # noqa: SLF001
    return rig, sequences, scans, rolled


@pytest.mark.parametrize("raced", [False, True], ids=["control", "creature-added"])
def test_a_creature_added_before_commit_fails_the_falls_turn(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, raced: bool
) -> None:
    """The save is asked and the announce Turn delivered. A creature added
    after the fall's scan and before that Turn commits fails it; the control
    delivers."""
    rig, _, scans, _ = _fall_rig(session_factory, monkeypatch, raced)
    try:
        result = rig.turn("I walk over to the mill door.")
        assert len(scans) == 1 and scans[0] is not None
        if raced:
            assert result.disposition is PipelineDisposition.PIPELINE_ERROR
            assert "changed during the turn" in (
                result.pipeline_error_summary or ""
            ), result.pipeline_error_summary
        else:
            assert (
                result.disposition is PipelineDisposition.DELIVERED
            ), result.pipeline_error_summary
    finally:
        rig.orch.close()


@pytest.mark.parametrize("added", [None, "before-answer", "before-delivery"])
def test_the_paused_falls_scan_is_rechecked_at_answer_and_delivery(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, added: str | None
) -> None:
    """The fall pauses on the Relentless Rage question; its scan found no
    sphinx. A creature added before the answer refuses the answer before the
    save's die; one added after the answer fails the resume Turn. Neither
    touches HP. Unchanged, the answer rolls the save once and delivers."""
    from afterworlds.entitlement.enums import RuntimeAccessPath
    from afterworlds.models.rpg import MechanicalDecisionSubmission
    from afterworlds.pipeline.rpg.models import ActionSequenceStateConflictError
    from tests.pipeline.orchestrator import test_spatial_turn as spatial
    from tests.pipeline.orchestrator.test_relentless_fall_turn import AT, _stored
    from tests.pipeline.rpg.test_relentless_persistent_rage import _hp

    rig, sequences, scans, rolled = _fall_rig(session_factory, monkeypatch, False)
    try:
        announced = rig.turn("I walk over to the mill door.")
        assert (
            announced.disposition is PipelineDisposition.DELIVERED
        ), announced.pipeline_error_summary
        assert len(scans) == 1 and scans[0] is not None
        asked = sequences.current(rig.story_id)
        assert asked is not None and asked.pending_decision is not None
        assert rolled == ["1d6"]
        binding = _stored(rig).stored.binding
        if added == "before-answer":
            _add(session_factory, rig.story_id, _sphinx(), binding)
        answer = MechanicalDecisionSubmission(
            decision_request_id=asked.pending_decision.decision_request_id,
            expected_decision_revision=asked.pending_decision.decision_revision,
            option_id="relentless_rage",
        )
        if added == "before-answer":
            with pytest.raises(ActionSequenceStateConflictError):
                sequences.submit_decision(answer)
            assert rolled == ["1d6"]  # no save die on a stale read
            assert _hp(_stored(rig)) == AT
            return
        ready = sequences.submit_decision(answer)
        assert rolled == ["1d6", "1d20"]
        if added == "before-delivery":
            _add(session_factory, rig.story_id, _sphinx(), binding)
        delivered = rig.orch.orchestrate_rpg_resume(
            rig.story_id,
            rig.node_id,
            ready.sequence_id,
            access_path=RuntimeAccessPath.HOSTED,
            sojourner_id=spatial.SOJOURNER,
        )
        if added == "before-delivery":
            assert delivered.disposition is PipelineDisposition.PIPELINE_ERROR
            assert _hp(_stored(rig)) == AT
        else:
            assert (
                delivered.disposition is PipelineDisposition.DELIVERED
            ), delivered.pipeline_error_summary
            assert _hp(_stored(rig)) == 22
        assert rolled == ["1d6", "1d20"]
    finally:
        rig.orch.close()
