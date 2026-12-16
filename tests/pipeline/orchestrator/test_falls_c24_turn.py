"""CRD Issue 15d (#231 M1), C24: Slow Fall and the Ring of Feather Falling
through the delivered Turn (the mill's pit: a 10-ft fall, 1d6).

Authority: the recorded, selected C24 (``test_falls_c24.c24_index``; the
seeded character is bound to its projection). The move rolls the fall's die
once; the Turn records it (``_with_fall``). Slow Fall's question pauses the fall as an
action-resolution sequence, answered and resumed as Relentless Rage's is.

Whether the fall is in an encounter is what the spatial Turn read
(``SpatialTurnService._priced`` → ``MoverProfile.encounter`` →
``FallRoll.encounter``): with a coordination reader and no encounter, Slow
Fall is asked; in an encounter, or with no reader wired, it refuses.
"""

from __future__ import annotations

import dataclasses
import json
from collections.abc import Iterator
from typing import Any
from uuid import UUID, uuid4

import pytest

from afterworlds.entitlement.enums import RuntimeAccessPath
from afterworlds.ingestion.mechanical.representation import ConditionKind
from afterworlds.models.dnd5e_state import (
    ActiveTurn,
    Encounter,
    InitiativeEntry,
    SubjectReference,
    TurnCoordination,
)
from afterworlds.models.enums import RpgInteractionPhase
from afterworlds.models.rpg import DiceResult, MechanicalDecisionSubmission
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.orchestrator import service as orchestrator
from afterworlds.pipeline.rpg import falls
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import CERTIFIED_RELEASE
from afterworlds.pipeline.rpg.dice import SystemRandomDiceService
from afterworlds.pipeline.rpg.models import (
    ActionResolutionError,
    AdjudicationPassResult,
)
from afterworlds.pipeline.rpg.sequence import ActionResolutionService
from afterworlds.pipeline.rpg.steps import AcceptedDecision, SequenceDice
from afterworlds.services.dnd5e_state import store as character_store
from afterworlds.services.dnd5e_state.turn import TurnCharacter
from tests.pipeline.orchestrator import test_relentless_fall_turn as relentless
from tests.pipeline.orchestrator import test_spatial_turn as spatial
from tests.pipeline.orchestrator.test_relentless_fall_turn import _Prepares
from tests.pipeline.rpg.test_falls_c24 import c24_index, monk, ring, wizard

Rig = tuple[spatial._Rig, ActionResolutionService]


@pytest.fixture()
def rolled(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Backend dice: every 1d6 shows 6; every backend die is recorded."""
    seen: list[str] = []

    def roll(self: object, expression: str) -> DiceResult:
        seen.append(expression)
        return DiceResult(expression=expression, raw_rolls=(6,), chosen=6)

    monkeypatch.setattr(SystemRandomDiceService, "roll", roll)
    return seen


def _hp(hero: TurnCharacter) -> int:
    points = hero.stored.state.hit_points
    assert points is not None
    return points.current


def _prone(hero: TurnCharacter) -> bool:
    return any(
        c.condition is ConditionKind.PRONE for c in hero.stored.state.conditions or ()
    )


#: The story's coordination as the spatial Turn reads it: no encounter.
OUTSIDE = lambda _story: TurnCoordination()  # noqa: E731


def _fighting(hero: TurnCharacter) -> Any:
    """A coordination reader: *hero* alone in an encounter, on its turn."""
    me = SubjectReference(kind="character", subject_id=hero.sheet_id)
    document = TurnCoordination(
        active=ActiveTurn(subject=me, instance=1),
        next_instance=2,
        encounter=Encounter(
            encounter_id=uuid4(), order=(InitiativeEntry(subject=me, total=15),)
        ),
    )
    return lambda _story: document


def _rig(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    hero: TurnCharacter,
    *,
    wears_ring: bool = False,
    reader: Any = OUTSIDE,
) -> Iterator[Rig]:
    """The mill rig with *hero* seeded and read under the C24 index (with
    its Ring, worn and attuned, when *wears_ring*), its sequence service
    reading the stored character the same way; *reader*: the spatial
    Turn's coordination reader (``None``: none wired)."""
    assert hero.stored.binding.mechanical_projection_uuid == CERTIFIED_RELEASE[2]
    monkeypatch.setattr(spatial, "srd_character", lambda: hero)
    rig = spatial._make_rig(
        session_factory, adjudication=_Prepares(), coordination_reader=reader
    )

    def read(stored: Any) -> TurnCharacter:
        sheet = TurnCharacter(stored, (), (), c24_index())
        return dataclasses.replace(sheet, items=(ring(sheet),)) if wears_ring else sheet

    resolver = rig.orch._rpg_session_resolver  # noqa: SLF001
    assert resolver is not None
    state = resolver(rig.story_id)
    assert state is not None
    rig.orch._rpg_session_sheet_resolver = lambda _sid: (  # noqa: SLF001
        state,
        read(rig.sheet.stored),
    )

    def current(_story: UUID) -> tuple[Any, TurnCharacter]:
        with session_factory() as s:
            stored = character_store.get_character(s, rig.sheet.sheet_id)
        assert stored is not None
        return state, read(stored)

    sequences = ActionResolutionService(
        _Prepares(),  # type: ignore[arg-type]
        D20RulesSystemAdapter(),
        SystemRandomDiceService(),
        session_factory,
        current,
    )
    rig.orch._rpg_sequence_service = sequences  # noqa: SLF001
    try:
        yield rig, sequences
    finally:
        rig.orch.close()


def _stored(rig: spatial._Rig) -> TurnCharacter:
    with rig.session_factory() as s:
        stored = character_store.get_character(s, rig.sheet.sheet_id)
    assert stored is not None
    return TurnCharacter(stored, (), (), c24_index())


# -- the Ring of Feather Falling: delivered with no damage ----------------------


def test_the_turn_delivers_a_ring_fall_with_no_damage_and_no_prone(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, rolled: list[str]
) -> None:
    hero = wizard()
    for rig, sequences in _rig(session_factory, monkeypatch, hero, wears_ring=True):
        before = _hp(_stored(rig))
        result = rig.turn("I walk over to the mill door.")
        assert (
            result.disposition is PipelineDisposition.DELIVERED
        ), result.pipeline_error_summary
        assert sequences.current(rig.story_id) is None  # nothing was asked
        after = _stored(rig)
        assert _hp(after) == before and not _prone(after)
        [row] = spatial._audit_rows(rig)
        assert row.check_label == "Falling 10 ft"
        assert json.loads(row.raw_rolls_json) == [6]  # the move's die, kept
        assert rolled == ["1d6"]
        # What the Writer was handed: the record's view says no damage.
        [handed] = [c for n, c in rig.seen.writer if n == "rpg_adjudication"]
        assert "took no damage" in handed and "landed Prone" not in handed


def test_without_the_ring_the_same_fall_lands_prone(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, rolled: list[str]
) -> None:
    """The inapplicable control: the same wizard, no Ring, takes the 6."""
    for rig, _ in _rig(session_factory, monkeypatch, wizard()):
        before = _hp(_stored(rig))
        result = rig.turn("I walk over to the mill door.")
        assert result.disposition is PipelineDisposition.DELIVERED
        after = _stored(rig)
        assert _hp(after) == max(0, before - 6) and _prone(after)


# -- Slow Fall: refused where the Turn does not say, asked where it does -------


@pytest.mark.parametrize(
    ("fighting", "says"),
    [(False, "did not establish"), (True, "tracked encounter")],
    ids=["no-reader-wired", "in-an-encounter"],
)
def test_the_turn_refuses_slow_fall_where_its_reaction_is_not_handled(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    rolled: list[str],
    fighting: bool,
    says: str,
) -> None:
    """Nothing is asked or written, the map unmoved."""
    hero = monk(4)
    reader = _fighting(hero) if fighting else None
    for rig, sequences in _rig(session_factory, monkeypatch, hero, reader=reader):
        before = rig.revisions()
        result = rig.turn("I walk over to the mill door.")
        assert result.disposition is PipelineDisposition.PIPELINE_ERROR
        summary = result.pipeline_error_summary or ""
        assert falls.SLOW_FALL in summary and says in summary, summary
        assert sequences.current(rig.story_id) is None
        assert rig.revisions() == before
        assert _hp(_stored(rig)) == 30
        assert spatial._audit_rows(rig) == []


def _ask(rig: spatial._Rig, sequences: ActionResolutionService) -> Any:
    announced = rig.turn("I walk over to the mill door.")
    assert (
        announced.disposition is PipelineDisposition.DELIVERED
    ), announced.pipeline_error_summary
    asked = sequences.current(rig.story_id)
    assert asked is not None and asked.pending_decision is not None
    assert asked.interaction_phase is RpgInteractionPhase.PENDING_MECHANICAL_DECISION
    return asked


def _answer(sequences: ActionResolutionService, asked: Any, option: str) -> Any:
    return sequences.submit_decision(
        MechanicalDecisionSubmission(
            decision_request_id=asked.pending_decision.decision_request_id,
            expected_decision_revision=asked.pending_decision.decision_revision,
            option_id=option,
        )
    )


def _resume(rig: spatial._Rig, sequence_id: UUID) -> Any:
    return rig.orch.orchestrate_rpg_resume(
        rig.story_id,
        rig.node_id,
        sequence_id,
        access_path=RuntimeAccessPath.HOSTED,
        sojourner_id=spatial.SOJOURNER,
    )


def test_slow_fall_is_asked_answered_and_applied_once_through_the_turn(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, rolled: list[str]
) -> None:
    for rig, sequences in _rig(session_factory, monkeypatch, monk(4)):
        revision = _stored(rig).stored.revision
        asked = _ask(rig, sequences)
        # Nothing of the fall lands before the answer.
        assert _stored(rig).stored.revision == revision
        assert spatial._audit_rows(rig) == []
        assert "Slow Fall" in asked.pending_decision.prompt
        ready = _answer(sequences, asked, falls.USE_SLOW_FALL)
        assert ready.interaction_phase is RpgInteractionPhase.READY_FOR_NARRATION
        # A stale resubmission of the same answer is refused.
        with pytest.raises(ActionResolutionError):
            _answer(sequences, asked, falls.USE_SLOW_FALL)
        delivered = _resume(rig, ready.sequence_id)
        assert (
            delivered.disposition is PipelineDisposition.DELIVERED
        ), delivered.pipeline_error_summary
        # Reloaded: Slow Fall's 20 took all 6, so no damage and no Prone.
        after = _stored(rig)
        assert _hp(after) == 30 and not _prone(after)
        [row] = spatial._audit_rows(rig)
        assert row.check_label == "Falling 10 ft"
        assert row.turn_id == str(delivered.turn_id)
        assert rolled == ["1d6"]  # the fall's die, never drawn again
        again = _resume(rig, ready.sequence_id)
        assert again.disposition is PipelineDisposition.PIPELINE_ERROR
        assert _stored(rig).stored.revision == after.stored.revision


def test_declined_slow_fall_through_the_turn_takes_the_six_and_lands_prone(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, rolled: list[str]
) -> None:
    for rig, sequences in _rig(session_factory, monkeypatch, monk(4)):
        ready = _answer(sequences, _ask(rig, sequences), falls.FULL_DAMAGE)
        delivered = _resume(rig, ready.sequence_id)
        assert delivered.disposition is PipelineDisposition.DELIVERED
        after = _stored(rig)
        assert _hp(after) == 24 and _prone(after)


# -- _with_fall: the pause and the replay of its answer -----------------------


def test_the_pause_holds_the_die_and_the_replay_reads_the_answer(
    rolled: list[str],
) -> None:
    hero = monk(4)
    paused = orchestrator._with_fall(
        AdjudicationPassResult(proposals=(), writer_views=()),
        relentless._moved(dataclasses.replace(relentless.TEN_FT, encounter=False)),
        ("character", str(hero.sheet_id)),
        hero,
        gm_cheating=False,
        player_rolls=False,
        backend=SystemRandomDiceService(),
        auras=lambda _mover: None,
    )
    assert isinstance(paused, AdjudicationPassResult) and paused.proposals == ()
    start = paused.sequence
    assert start is not None and start.fall is not None
    assert start.fall["encounter"] is False
    [die] = start.steps
    assert die.roll is not None and start.pause.decision is not None
    snapshot = start.pause.decision[0]
    assert [o.option_id for o in snapshot.options] == ["slow_fall", "full_damage"]
    dice = SequenceDice(
        backend=SystemRandomDiceService(),
        sequence_id=start.sequence_id,
        actor=("character", str(hero.sheet_id)),
        player_rolls=False,
        rolls={0: [die.roll]},
        accept=AcceptedDecision(snapshot, falls.USE_SLOW_FALL, 0, 0),
        holders={},
    )
    with dice.operation(0, False):
        record, view = falls.fall_operation(
            falls.fall_from(start.fall), hero, dice, gm_cheating=False
        )
    assert (record.raw_rolls, record.total) == ((6,), 6)
    damage = json.loads(record.modifiers_json)["damage"]
    assert damage["taken"] == 0 and damage["slow_fall"]["result"] == "used"
    assert "Slow Fall" in view.player_facing_summary
    assert rolled == []


def test_a_reroll_of_the_fall_die_comes_before_slow_fall_and_both_replay(
    rolled: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Two questions in one fall: Heroic Inspiration's reroll of the die,
    then Slow Fall on the damage it leaves; each answer is replayed from
    the ledger and the reroll's die is drawn once."""
    from afterworlds.pipeline.rpg import rerolls
    from afterworlds.pipeline.rpg.models import PlayerInputRequired

    hero = monk(4)
    actor = ("character", str(hero.sheet_id))
    holder = rerolls.Holder(
        subject=actor, heroic=rerolls.Source(rerolls.HEROIC, False, None, "digest")
    )
    monkeypatch.setattr(
        rerolls, "holder_of", lambda c: holder if c.sheet_id == hero.sheet_id else None
    )
    paused = orchestrator._with_fall(
        AdjudicationPassResult(proposals=(), writer_views=()),
        relentless._moved(dataclasses.replace(relentless.TEN_FT, encounter=False)),
        actor,
        hero,
        gm_cheating=False,
        player_rolls=False,
        backend=SystemRandomDiceService(),
        auras=lambda _mover: None,
    )
    assert isinstance(paused, AdjudicationPassResult)
    start = paused.sequence
    assert start is not None and start.fall is not None
    assert start.pause.decision is not None
    first = start.pause.decision[0]
    assert [o.option_id for o in first.options] == ["heroic_inspiration:0", "keep"]
    [die] = start.steps
    assert die.roll is not None

    def replay(**kw: Any) -> Any:
        dice = SequenceDice(
            backend=SystemRandomDiceService(),
            sequence_id=start.sequence_id,
            actor=actor,
            player_rolls=False,
            rolls={0: [die.roll]},
            **kw,
        )
        rerolls.bind(dice, hero, {})
        with dice.operation(0, False):
            record, _ = falls.fall_operation(
                falls.fall_from(start.fall), hero, dice, gm_cheating=False
            )
        return rerolls.claim(record, dice, 0)

    # Kept the die: Slow Fall is asked next, as the second decision.
    with pytest.raises(PlayerInputRequired) as asked:
        replay(accept=AcceptedDecision(first, "keep", 0, 0))
    assert asked.value.decision is not None
    second = asked.value.decision[0]
    assert [o.option_id for o in second.options] == ["slow_fall", "full_damage"]
    record = replay(
        decisions={0: [AcceptedDecision(first, "keep", 0, 0)]},
        accept=AcceptedDecision(second, falls.FULL_DAMAGE, 0, 1),
    )
    damage = json.loads(record.modifiers_json)["damage"]
    assert damage["taken"] == 6 and damage["slow_fall"]["result"] == "declined"
    assert rolled == []  # kept: no reroll die drawn
