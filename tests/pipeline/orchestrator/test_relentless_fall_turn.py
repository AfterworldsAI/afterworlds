"""A fall that would drop a raging Barbarian 11 to 0 Hit Points asks
Relentless Rage's question through the Turn (CRD Issue 15d, #231).

The fall's die is rolled once, by the move. Its damage, the Sojourner's
choice and the Constitution save are one operation of an action-resolution
sequence: the announce Turn delivers the move and asks; the answer advances
the sequence (the save on the backend dice in an AI-rolled story); the
resume Turn applies the result. Nothing is rerolled and no answer is lost.

The character's authority is the recorded, selected release
(``test_rage.selected_index``), which types the save; no published store
runs here.
"""

from __future__ import annotations

import dataclasses
import json
from collections.abc import Callable, Iterable, Iterator
from typing import Any
from uuid import UUID, uuid4

import pytest

from afterworlds.entitlement.enums import RuntimeAccessPath
from afterworlds.ingestion.mechanical.representation import ConditionKind
from afterworlds.mapper import coords, fixture
from afterworlds.mapper.models import Token
from afterworlds.models.enums import DiceHandling, RollVisibility, RpgInteractionPhase
from afterworlds.models.rpg import (
    DiceResult,
    MechanicalDecisionSubmission,
    ResolvedAdjudicationRecord,
    SheetEffect,
)
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.orchestrator.service import _with_fall
from afterworlds.pipeline.rpg import falls, rage
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.dice import SystemRandomDiceService
from afterworlds.pipeline.rpg.falls import fall_from, fall_operation, fall_record
from afterworlds.pipeline.rpg.models import AdjudicationPassResult, PlayerInputRequired
from afterworlds.pipeline.rpg.movement import FallRoll, MoveOutcome
from afterworlds.pipeline.rpg.sequence import ActionResolutionService
from afterworlds.pipeline.rpg.service import PreparedTurn, RpgAdjudicationPassService
from afterworlds.pipeline.rpg.spatial_turn import MOVE_REFUSED
from afterworlds.pipeline.rpg.steps import AcceptedDecision, SequenceDice
from afterworlds.services.dnd5e_state import store as character_store
from afterworlds.services.dnd5e_state.turn import TurnCharacter
from tests.pipeline.orchestrator import test_spatial_turn as spatial
from tests.pipeline.rpg.test_rage import selected_index
from tests.pipeline.rpg.test_relentless_persistent_rage import (
    _Decider,
    _hp,
    _own,
    _raging,
    _with_state,
)

TEN_FT = FallRoll(depth_ft=10, expression="1d6", raw_rolls=(6,), total=6, prone=True)
#: Rage's Resistance halves the 6 to 3: from 2 Hit Points, a drop to 0.
AT = 2


def _faces(expression: str) -> tuple[int, ...]:
    return {"1d6": (6,), "1d20": (15,)}[expression]


@pytest.fixture()
def rolled(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Backend dice by expression; every backend die is recorded."""
    seen: list[str] = []

    def roll(self: object, expression: str) -> DiceResult:
        seen.append(expression)
        raw = _faces(expression)
        return DiceResult(expression=expression, raw_rolls=raw, chosen=sum(raw))

    monkeypatch.setattr(SystemRandomDiceService, "roll", roll)
    return seen


def _moved(fall: FallRoll = TEN_FT) -> MoveOutcome:
    return MoveOutcome(
        token_id="hero",
        status="stopped",
        route=((1, 4), (2, 4)),
        travelled=((1, 4), (2, 4)),
        distance_ft=5,
        movement_spent_ft=5,
        final_square=(2, 4),
        stopped_by="pit:p1",
        refused=None,
        dash=False,
        disengage=False,
        source="drawn",
        fall=fall,
    )


def _guard(
    holders: list[TurnCharacter] | None = None, tokens: tuple[Token, ...] = ()
) -> Callable[[TurnCharacter], None]:
    """The adjudication service's fall aura check over *holders* (``None``:
    no reader wired) and the map's *tokens* after the move."""
    service = RpgAdjudicationPassService(
        D20RulesSystemAdapter(),
        aura_loader=None if holders is None else lambda _story: holders,
    )
    return lambda mover: service.fall_auras(uuid4(), mover, tokens)


def _merged(
    hero: TurnCharacter,
    *,
    player_rolls: bool = False,
    auras: Callable[[TurnCharacter], None] | None = None,
    fall: FallRoll = TEN_FT,
) -> AdjudicationPassResult | str:
    return _with_fall(
        AdjudicationPassResult(proposals=(), writer_views=()),
        _moved(fall),
        ("character", str(hero.sheet_id)),
        hero,
        gm_cheating=False,
        player_rolls=player_rolls,
        backend=SystemRandomDiceService(),
        auras=auras or _guard([]),
    )


def _replayed(
    hero: TurnCharacter, paused: AdjudicationPassResult, answer: str, player_rolls: bool
) -> Any:
    """The fall operation as the sequence replays it: its die and the
    answer from the ledger, the save on the backend."""
    start = paused.sequence
    assert start is not None and start.fall is not None
    [die] = start.steps
    assert die.roll is not None and start.pause.decision is not None
    snapshot = start.pause.decision[0]
    dice = SequenceDice(
        backend=SystemRandomDiceService(),
        sequence_id=start.sequence_id,
        actor=("character", str(hero.sheet_id)),
        player_rolls=player_rolls,
        rolls={0: [die.roll]},
        accept=AcceptedDecision(snapshot, answer, 0, 0),
        holders={},  # no reroll holder (CRD Issue 15d)
    )
    with dice.operation(0, False):
        return fall_operation(fall_from(start.fall), hero, dice, gm_cheating=False)


def test_the_fall_asks_relentless_rage_after_its_die_and_applies_nothing_yet(
    rolled: list[str],
) -> None:
    hero = _raging(11, current=AT)
    merged = _merged(hero)
    assert isinstance(merged, AdjudicationPassResult)
    start = merged.sequence
    assert start is not None
    # Only the fall's record is held: nothing lands on the sheet yet.
    assert merged.proposals == ()
    assert start.fall == {"depth_ft": 10, "expression": "1d6", "prone": True}
    assert (start.proposals, start.records) == ((), ())
    # The move's own die is the operation's first step, never rolled again.
    [die] = start.steps
    assert die.roll is not None and die.roll.result.raw_rolls == (6,)
    assert die.roll.kind.value == "ai_roll"
    assert rolled == []
    # The question reveals the consequence and the player's own choice only.
    assert start.pause.decision is not None
    snapshot = start.pause.decision[0]
    assert [o.option_id for o in snapshot.options] == ["relentless_rage", "drop_to_0"]
    assert "0 Hit Points" in snapshot.prompt and "DC 10" in snapshot.prompt
    assert not any(w in snapshot.prompt.lower() for w in ("fall", "pit", "bludg", "6"))
    assert merged.writer_views[-1] == start.announcement()


def test_a_fall_that_leaves_hit_points_asks_nothing(rolled: list[str]) -> None:
    hero = _raging(11)
    merged = _merged(hero)
    assert isinstance(merged, AdjudicationPassResult) and merged.sequence is None
    [record] = merged.proposals
    assert json.loads(record.modifiers_json)["damage"]["taken"] == 3
    assert rolled == []


def test_replayed_success_sets_twice_the_level_keeps_the_rage_and_lands_prone(
    rolled: list[str],
) -> None:
    hero = _raging(11, current=AT)
    paused = _merged(hero)
    assert isinstance(paused, AdjudicationPassResult)
    record, view = _replayed(hero, paused, "relentless_rage", player_rolls=False)
    # The fall's die came from the ledger; only the save was drawn.
    assert rolled == ["1d20"]
    assert (record.raw_rolls, record.total) == ((6,), 6)
    facts = json.loads(record.modifiers_json)
    assert facts["damage"]["taken"] == 3
    assert facts["damage"]["relentless_rage"]["result"] == "succeeded"
    assert facts["prone"] == "applied"
    targets = [(e.target, e.operation) for e in record.sheet_effects]
    assert ("current_hp", "set") in targets and ("prone", "apply_condition") in targets
    assert not any(t == "rage" for t, _ in targets)
    assert "Relentless Rage kept them standing at 22 Hit Points" in (
        view.player_facing_summary
    )


def test_replayed_decline_drops_to_0_and_spends_no_use(rolled: list[str]) -> None:
    hero = _raging(11, current=AT)
    paused = _merged(hero)
    assert isinstance(paused, AdjudicationPassResult)
    record, view = _replayed(hero, paused, "drop_to_0", player_rolls=False)
    assert rolled == []
    facts = json.loads(record.modifiers_json)
    assert facts["damage"]["outcome"] == "unconscious_and_dying"
    assert facts["damage"]["relentless_rage"]["result"] == "declined"
    assert "usage_counter" not in [e.target for e in record.sheet_effects]
    assert "Unconscious" in view.player_facing_summary


def test_a_heroic_inspiration_holder_may_reroll_the_falls_die(
    rolled: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """CRD Issue 15d: the move's die, accepted as rolled, is described as
    the operation describes it, so the holder is asked once it shows and
    the replay reproduces it; the reroll's die is the fall's damage."""
    from afterworlds.pipeline.rpg import rerolls

    hero = _raging(11)
    actor = ("character", str(hero.sheet_id))
    holder = rerolls.Holder(
        subject=actor, heroic=rerolls.Source(rerolls.HEROIC, False, None, "digest")
    )
    monkeypatch.setattr(
        rerolls, "holder_of", lambda c: holder if c.sheet_id == hero.sheet_id else None
    )
    merged = _merged(hero)
    assert isinstance(merged, AdjudicationPassResult)
    start = merged.sequence
    assert start is not None and start.pause.decision is not None
    snapshot = start.pause.decision[0]
    assert [o.option_id for o in snapshot.options] == ["heroic_inspiration:0", "keep"]
    assert rolled == []
    [die] = start.steps
    assert die.roll is not None and die.roll.snapshot.adjustment_options
    dice = SequenceDice(
        backend=SystemRandomDiceService(),
        sequence_id=start.sequence_id,
        actor=actor,
        player_rolls=False,
        rolls={0: [die.roll]},
        accept=AcceptedDecision(snapshot, "heroic_inspiration:0", 0, 0),
    )
    assert start.fall is not None
    rerolls.bind(dice, hero, {})
    with dice.operation(0, False):
        record, _ = fall_operation(fall_from(start.fall), hero, dice, gm_cheating=False)
    assert rolled == ["1d6"]  # the reroll, drawn once
    claimed = rerolls.claim(record, dice, 0)
    assert [e.target for e in claimed.sheet_effects][-1:] == ["heroic_inspiration"]
    [taken] = json.loads(claimed.modifiers_json)["rerolls"]
    assert taken["ability"] == "heroic_inspiration"
    dice.unclaimed()


def test_a_reroll_that_could_reach_the_save_is_scanned_before_its_question(
    rolled: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """#231 M1 (fall28): the fall's die shows 1, which Rage halves to 0, but
    Heroic Inspiration's reroll of that die can reach the drop to 0 that
    Relentless Rage's save follows. The pause is the reroll's question, and
    the resumed save is never scanned (``sequence._replay`` has no scan), so
    the aura and Burst scan runs before that question; a holder bearing on
    the save refuses the fall there. Without a reroll the 1 scans nothing."""
    from afterworlds.pipeline.rpg import rerolls

    hero = _raging(11, current=AT)
    actor = ("character", str(hero.sheet_id))
    low = dataclasses.replace(TEN_FT, raw_rolls=(1,), total=1)
    scanned: list[TurnCharacter] = []
    # No reroll: the 1 leaves Hit Points, so no save and no scan.
    merged = _merged(hero, fall=low, auras=scanned.append)
    assert isinstance(merged, AdjudicationPassResult) and merged.sequence is None
    assert scanned == []

    holder = rerolls.Holder(
        subject=actor, heroic=rerolls.Source(rerolls.HEROIC, False, None, "digest")
    )
    monkeypatch.setattr(
        rerolls, "holder_of", lambda c: holder if c.sheet_id == hero.sheet_id else None
    )
    merged = _merged(hero, fall=low, auras=scanned.append)
    assert isinstance(merged, AdjudicationPassResult)
    start = merged.sequence
    assert start is not None and start.pause.decision is not None
    assert [o.option_id for o in start.pause.decision[0].options] == [
        "heroic_inspiration:0",
        "keep",
    ]
    assert len(scanned) == 1  # before the reroll's question

    # The resume can reach the save: the reroll (a 6) drops it to 0 and the
    # Relentless question follows, with no scan of its own.
    [die] = start.steps
    assert die.roll is not None and start.fall is not None
    dice = SequenceDice(
        backend=SystemRandomDiceService(),
        sequence_id=start.sequence_id,
        actor=actor,
        player_rolls=False,
        rolls={0: [die.roll]},
        accept=AcceptedDecision(start.pause.decision[0], "heroic_inspiration:0", 0, 0),
    )
    rerolls.bind(dice, hero, {})
    with dice.operation(0, False), pytest.raises(PlayerInputRequired) as asked:
        fall_operation(fall_from(start.fall), hero, dice, gm_cheating=False)
    assert asked.value.decision is not None
    assert [o.option_id for o in asked.value.decision[0].options] == [
        "relentless_rage",
        "drop_to_0",
    ]
    assert rolled == ["1d6"]

    def bearing(_mover: TurnCharacter) -> None:
        raise AdjudicationRefusal(RefusalKind.UNSUPPORTED_CAPABILITY, "held")

    refused = _merged(hero, fall=low, auras=bearing)
    assert isinstance(refused, str) and "held" in refused


def test_a_player_rolled_story_asks_for_the_save_die_next(rolled: list[str]) -> None:
    hero = _raging(11, current=AT)
    paused = _merged(hero, player_rolls=True)
    assert isinstance(paused, AdjudicationPassResult)
    with pytest.raises(PlayerInputRequired) as asked:
        _replayed(hero, paused, "relentless_rage", player_rolls=True)
    assert asked.value.roll is not None and asked.value.roll.operation_index == 0
    assert rolled == []


def test_without_the_typed_save_the_fall_still_refuses_after_its_die() -> None:
    """On the superseded C19 (its pinned file) nothing types the save: a
    fall that drops the raging holder to 0 refuses (no silent drop)."""
    from tests.pipeline.rpg.test_rage import c19_index

    hero = _raging(11, current=AT, index=c19_index())
    assert "could not be adjudicated" in str(_merged(hero))


# -- through the Turn, the sequence service and the resume ------------------


class _Prepares(spatial._NoRolls):
    """The adjudication surface a fall's sequence repeats: no proposals.
    Its fall aura check is the service's, over *holders*."""

    def __init__(self, holders: list[TurnCharacter] | None = None) -> None:
        self.holders = [] if holders is None else holders

    def fall_auras(
        self, story_id: UUID, mover: TurnCharacter, tokens: Iterable[Token], *_: Any
    ) -> None:
        _guard(self.holders, tuple(tokens))(mover)

    def prepare_turn(
        self, _story: UUID, sheet: TurnCharacter, proposals: list[Any], **_: Any
    ) -> PreparedTurn:
        assert proposals == []
        return PreparedTurn([], sheet, {}, None, None, {})

    def resolve_turn(self, *_: Any, **__: Any) -> list[Any]:
        return []


#: A record beside the fall that changes the mover but not its Hit Points,
#: Rage or rest: a failed save that leaves it Charmed.
CHARMED = ResolvedAdjudicationRecord(
    check_label="Wisdom saving throw",
    visibility=RollVisibility.SHOWN,
    expression="1d20",
    raw_rolls=(9,),
    modifiers_json="{}",
    total=9,
    dc=13,
    outcome="failure",
    sheet_effects=(
        SheetEffect(
            target="charmed",
            operation="apply_condition",
            value_json=json.dumps({"condition": "charmed", "visibility": "visible"}),
        ),
    ),
    source="ai",
    gm_cheating_at_roll=False,
)


class _Charms(_Prepares):
    def adjudicate(self, *_: Any, **__: Any) -> AdjudicationPassResult:
        view = D20RulesSystemAdapter().to_writer_view(CHARMED)
        return AdjudicationPassResult(proposals=(CHARMED,), writer_views=(view,))


Turned = tuple[spatial._Rig, ActionResolutionService]


@pytest.fixture()
def turned(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, rolled: list[str]
) -> Iterator[Turned]:
    yield from _turned(session_factory, monkeypatch, _Prepares())


@pytest.fixture()
def charmed(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, rolled: list[str]
) -> Iterator[Turned]:
    yield from _turned(session_factory, monkeypatch, _Charms())


def _turned(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    adjudication: _Prepares,
    barbarian: TurnCharacter | None = None,
    snapshot: Any = None,
) -> Iterator[Turned]:
    seeded = barbarian or _raging(11, current=AT)
    monkeypatch.setattr(spatial, "srd_character", lambda: seeded)
    rig = spatial._make_rig(
        session_factory, snapshot=snapshot, adjudication=adjudication
    )
    state = rig.orch._rpg_session_resolver(rig.story_id)  # noqa: SLF001
    assert state is not None and state.dice_handling is DiceHandling.AI_ROLLS

    def current(_story: UUID) -> tuple[Any, TurnCharacter]:
        with session_factory() as s:
            stored = character_store.get_character(s, rig.sheet.sheet_id)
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
    try:
        yield rig, sequences
    finally:
        rig.orch.close()


def _stored(rig: spatial._Rig) -> TurnCharacter:
    with rig.session_factory() as s:
        stored = character_store.get_character(s, rig.sheet.sheet_id)
    assert stored is not None
    return TurnCharacter(stored, (), (), selected_index())


def test_the_turn_asks_the_answer_advances_and_the_resume_applies_it(
    turned: tuple[spatial._Rig, ActionResolutionService], rolled: list[str]
) -> None:
    rig, sequences = turned
    revision = rig.sheet.stored.revision
    announced = rig.turn("I walk over to the mill door.")
    assert (
        announced.disposition is PipelineDisposition.DELIVERED
    ), announced.pipeline_error_summary
    # The move is delivered: the mover stands in the pit.
    hero = rig.revisions()[-1].snapshot.token(fixture.HERO)
    assert hero is not None and coords.label(hero.square) == "E5"
    # Nothing of the fall lands yet, and nothing is audited.
    assert _stored(rig).stored.revision == revision
    assert _hp(_stored(rig)) == AT
    assert spatial._audit_rows(rig) == []
    [pending] = [c for n, c in rig.seen.writer if n == "rpg_adjudication"]
    instruction = json.loads(pending)["pending_player_roll_instruction"]
    assert "0 Hit Points" in instruction
    asked = sequences.current(rig.story_id)
    assert asked is not None and asked.pending_decision is not None
    assert asked.interaction_phase is RpgInteractionPhase.PENDING_MECHANICAL_DECISION
    assert rolled == ["1d6"]

    ready = sequences.submit_decision(
        MechanicalDecisionSubmission(
            decision_request_id=asked.pending_decision.decision_request_id,
            expected_decision_revision=asked.pending_decision.decision_revision,
            option_id="relentless_rage",
        )
    )
    assert ready.interaction_phase is RpgInteractionPhase.READY_FOR_NARRATION
    # The fall's die is never drawn again; the save is the one new die.
    assert rolled == ["1d6", "1d20"]

    delivered = rig.orch.orchestrate_rpg_resume(
        rig.story_id,
        rig.node_id,
        ready.sequence_id,
        access_path=RuntimeAccessPath.HOSTED,
        sojourner_id=spatial.SOJOURNER,
    )
    assert (
        delivered.disposition is PipelineDisposition.DELIVERED
    ), delivered.pipeline_error_summary
    after = _stored(rig)
    assert _hp(after) == 22
    assert rage.active(after) is not None
    assert _own(after, rage.RELENTLESS_COUNTER) == 1
    kinds = {c.condition for c in after.stored.state.conditions or ()}
    assert ConditionKind.PRONE in kinds and ConditionKind.UNCONSCIOUS not in kinds
    rows = spatial._audit_rows(rig)
    assert [r.check_label for r in rows].count("Falling 10 ft") == 1
    assert len(rows) == 2  # the fall's die and the save
    assert {r.turn_id for r in rows} == {str(delivered.turn_id)}
    assert sequences.current(rig.story_id) is None
    # A replayed resume is refused, not applied twice.
    again = rig.orch.orchestrate_rpg_resume(
        rig.story_id,
        rig.node_id,
        ready.sequence_id,
        access_path=RuntimeAccessPath.HOSTED,
        sojourner_id=spatial.SOJOURNER,
    )
    assert again.disposition is PipelineDisposition.PIPELINE_ERROR
    assert _hp(_stored(rig)) == 22


def _answered(
    rig: spatial._Rig, sequences: ActionResolutionService, option: str
) -> Any:
    """The announce Turn delivered, then *option* answered: the ready result."""
    announced = rig.turn("I walk over to the mill door.")
    assert (
        announced.disposition is PipelineDisposition.DELIVERED
    ), announced.pipeline_error_summary
    asked = sequences.current(rig.story_id)
    assert asked is not None and asked.pending_decision is not None
    return sequences.submit_decision(
        MechanicalDecisionSubmission(
            decision_request_id=asked.pending_decision.decision_request_id,
            expected_decision_revision=asked.pending_decision.decision_revision,
            option_id=option,
        )
    )


def _resumed(rig: spatial._Rig, sequence_id: UUID) -> Any:
    delivered = rig.orch.orchestrate_rpg_resume(
        rig.story_id,
        rig.node_id,
        sequence_id,
        access_path=RuntimeAccessPath.HOSTED,
        sojourner_id=spatial.SOJOURNER,
    )
    assert (
        delivered.disposition is PipelineDisposition.DELIVERED
    ), delivered.pipeline_error_summary
    return delivered


def test_declining_drops_to_0_ends_the_rage_and_audits_only_the_fall(
    turned: Turned, rolled: list[str]
) -> None:
    rig, sequences = turned
    ready = _answered(rig, sequences, "drop_to_0")
    assert ready.interaction_phase is RpgInteractionPhase.READY_FOR_NARRATION
    assert rolled == ["1d6"]  # no save is made
    delivered = _resumed(rig, ready.sequence_id)
    after = _stored(rig)
    assert _hp(after) == 0
    assert rage.active(after) is None
    assert _own(after, rage.RELENTLESS_COUNTER) == 0
    kinds = {c.condition for c in after.stored.state.conditions or ()}
    assert {ConditionKind.UNCONSCIOUS, ConditionKind.PRONE} <= kinds
    [row] = spatial._audit_rows(rig)
    assert row.check_label == "Falling 10 ft" and row.turn_id == str(delivered.turn_id)
    assert json.loads(row.raw_rolls_json) == [6]


def test_a_record_beside_the_fall_is_delivered_first_and_audited_once(
    charmed: Turned, rolled: list[str]
) -> None:
    """The Turn's other record lands and is audited with the announce Turn;
    the fall's sequence rests on the state that leaves, so the answer meets
    no conflict, and the resume applies only the fall."""
    rig, sequences = charmed
    revision = rig.sheet.stored.revision
    ready = _answered(rig, sequences, "relentless_rage")
    assert ready.interaction_phase is RpgInteractionPhase.READY_FOR_NARRATION
    [first] = spatial._audit_rows(rig)
    assert first.check_label == "Wisdom saving throw"
    delivered = _resumed(rig, ready.sequence_id)
    after = _stored(rig)
    assert after.stored.revision == revision + 2  # the charm, then the fall
    assert _hp(after) == 22
    charms = [
        c
        for c in after.stored.state.conditions or ()
        if c.condition is ConditionKind.CHARMED
    ]
    assert len(charms) == 1
    labels = [r.check_label for r in spatial._audit_rows(rig)]
    assert labels.count("Wisdom saving throw") == 1 and len(labels) == 3
    assert first.turn_id != str(delivered.turn_id)


def test_rage_resistance_decides_whether_the_question_comes(
    rolled: list[str],
) -> None:
    """6 bludgeoning at 4 Hit Points would drop an unraging mover; Rage's
    Resistance halves it to 3, so nothing is asked."""
    merged = _merged(_raging(11, current=4))
    assert isinstance(merged, AdjudicationPassResult) and merged.sequence is None
    [record] = merged.proposals
    damage = json.loads(record.modifiers_json)["damage"]
    assert damage["taken"] == 3 and "relentless_rage" not in damage


def test_the_turn_without_a_sequence_service_fails_closed(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, rolled: list[str]
) -> None:
    barbarian = _raging(11, current=AT)
    monkeypatch.setattr(spatial, "srd_character", lambda: barbarian)
    rig = spatial._make_rig(session_factory, adjudication=_Prepares())
    try:
        before = rig.revisions()
        result = rig.turn("I walk over to the mill door.")
        assert result.disposition is PipelineDisposition.PIPELINE_ERROR
        assert "action sequence service" in (result.pipeline_error_summary or "")
        assert rig.revisions() == before
        assert _hp(_stored(rig)) == AT
    finally:
        rig.orch.close()


# -- Prone's authority is settled before the question -----------------------


def _prone_immune(character: TurnCharacter) -> TurnCharacter:
    """*character* with a recorded Prone immunity, which the fall's Prone
    cannot validate (``defense.condition_immune`` refuses it)."""
    state = character.stored.state.model_copy(
        update={"condition_immunities": (ConditionKind.PRONE,)}
    )
    return dataclasses.replace(
        character, stored=dataclasses.replace(character.stored, state=state)
    )


def _asked_nothing(hero: TurnCharacter, fall: FallRoll = TEN_FT) -> None:
    """The fall refuses with no question asked and no die drawn."""
    dice = _Decider("relentless_rage", 15)
    with pytest.raises(AdjudicationRefusal):
        fall_record(fall, hero, gm_cheating=False, dice=dice)  # type: ignore[arg-type]
    assert dice.asked == [] and dice.rolled == []


def test_an_unsettleable_prone_immunity_refuses_before_relentless_is_asked(
    rolled: list[str],
) -> None:
    hero = _prone_immune(_raging(11, current=AT))
    _asked_nothing(hero)
    refused = _merged(hero)
    assert isinstance(refused, str) and "could not be adjudicated" in refused
    assert rolled == []


def test_a_mismatched_prone_on_landing_refuses_before_relentless_is_asked(
    monkeypatch: pytest.MonkeyPatch, rolled: list[str]
) -> None:
    monkeypatch.setattr(falls, "_prone_needs_damage", lambda _m: False)
    hero = _raging(11, current=AT)
    _asked_nothing(hero)
    refused = _merged(hero)
    assert isinstance(refused, str) and "prone_on_landing" in refused


def test_a_prone_immunity_still_refuses_only_where_prone_is_needed() -> None:
    """Unchanged where nothing lands Prone: a fall that kills outright never
    reads the immunity, so it is delivered as before."""
    hero = _prone_immune(_raging(11, current=1))
    deep = FallRoll(
        depth_ft=200, expression="20d6", raw_rolls=(), total=400, prone=True
    )
    record, _ = fall_record(deep, hero, gm_cheating=False)
    assert json.loads(record.modifiers_json)["prone"] == "dead"
    # Where Prone is needed and no question arises, it refuses as before.
    with pytest.raises(AdjudicationRefusal):
        fall_record(TEN_FT, _prone_immune(_raging(11)), gm_cheating=False)


def test_the_turn_refuses_the_fall_and_leaves_nothing_pending(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, rolled: list[str]
) -> None:
    """Through the Turn: the fall refuses typed, nothing is asked, the move
    and the sheet are untouched and no sequence waits for an answer. It is
    refused before the fall's die, naming no pit; the cause is logged."""
    barbarian = _prone_immune(_raging(11, current=AT))
    for rig, sequences in _turned(session_factory, monkeypatch, _Prepares(), barbarian):
        before = rig.revisions()
        result = rig.turn("I walk over to the mill door.")
        assert result.disposition is PipelineDisposition.PIPELINE_ERROR
        summary = result.pipeline_error_summary or ""
        assert MOVE_REFUSED in summary and "prone" not in summary, summary
        assert rolled == []
        assert sequences.current(rig.story_id) is None
        assert rig.revisions() == before
        assert _hp(_stored(rig)) == AT
        assert spatial._audit_rows(rig) == []


# -- an aura that could change the fall's save (CRD Issue 15d, AC1) ----------


def _holder(cls: str = "classes.paladin", level: int = 6) -> TurnCharacter:
    from tests.pipeline.rpg.test_save_contributor_discovery import _pc

    return _pc(cls, level)


def _token(holder: TurnCharacter, **kw: Any) -> Token:
    return Token(
        token_id="holder",
        glyph="P",
        ref=f"character:{holder.sheet_id}",
        side="party",
        **({"square": (3, 4)} | kw),
    )


@pytest.mark.parametrize(
    ("placed", "says"),
    [
        ({}, "reach"),  # on the map: no fact types how far its aura reaches
        ({"hidden": True}, "reach"),  # hidden from the party, still there
        ({"square": None}, "coarsely"),  # where it is is unknown
    ],
)
def test_a_holder_on_the_movers_map_refuses_before_the_question(
    rolled: list[str], placed: dict[str, Any], says: str
) -> None:
    paladin = _holder()
    refused = _merged(
        _raging(11, current=AT), auras=_guard([paladin], (_token(paladin, **placed),))
    )
    assert isinstance(refused, str) and says in refused, refused
    assert str(paladin.sheet_id) in refused
    assert rolled == []  # no save die


@pytest.mark.parametrize(
    "holders",
    [
        [],  # no holder in the story
        [_holder()],  # a Paladin 6 not on the mover's map: out of range
    ],
)
def test_no_holder_on_the_map_asks_the_question(
    rolled: list[str], holders: list[TurnCharacter]
) -> None:
    merged = _merged(_raging(11, current=AT), auras=_guard(holders))
    assert isinstance(merged, AdjudicationPassResult) and merged.sequence is not None


@pytest.mark.parametrize(
    "holder",
    [
        _holder(level=5),  # no aura yet
        _holder("classes.bard", 7),  # Countercharm: never this save
    ],
)
def test_a_holder_whose_aura_cannot_change_the_save_is_no_question(
    rolled: list[str], holder: TurnCharacter
) -> None:
    merged = _merged(_raging(11, current=AT), auras=_guard([holder], (_token(holder),)))
    assert isinstance(merged, AdjudicationPassResult) and merged.sequence is not None


def test_unread_holders_refuse_rather_than_omit(rolled: list[str]) -> None:
    unread = dataclasses.replace(_holder(), index=None)
    for auras, says in ((_guard(None), "no reader"), (_guard([unread]), "authority")):
        refused = _merged(_raging(11, current=AT), auras=auras)
        assert isinstance(refused, str) and says in refused, refused
    assert rolled == []


def test_a_fall_that_brings_no_save_reads_no_aura(rolled: list[str]) -> None:
    """A fall that leaves Hit Points, or drops a calm Barbarian: no save is
    offered, so even an unreadable aura answer is never asked for."""

    def never(_mover: TurnCharacter) -> None:
        raise AssertionError("no save, no aura question")

    calm = _with_state(_raging(11, current=AT), active_effects=())
    for hero in (_raging(11), calm):
        merged = _merged(hero, auras=never)
        assert isinstance(merged, AdjudicationPassResult) and merged.sequence is None


def _with_holder(holder: TurnCharacter, **placed: Any) -> Any:
    snap = fixture.build()
    return snap.model_copy(update={"tokens": (*snap.tokens, _token(holder, **placed))})


def test_the_turn_refuses_a_covered_fall_and_leaves_nothing_pending(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    rolled: list[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Through the Turn: the move's die is drawn (the move rolls it), then
    the fall refuses before the question: no sequence, no map revision,
    sheet or audit row. The pit stays hidden, so the summary names neither
    the fall nor the holder (fall29, AC6); the precise reason is logged."""
    paladin = _holder()
    for rig, sequences in _turned(
        session_factory,
        monkeypatch,
        _Prepares([paladin]),
        snapshot=_with_holder(paladin),
    ):
        before = rig.revisions()
        result = rig.turn("I walk over to the mill door.")
        assert result.disposition is PipelineDisposition.PIPELINE_ERROR
        summary = result.pipeline_error_summary or ""
        from tests.pipeline.orchestrator.test_m1_refusal_disclosure_turn import HELD

        assert summary == HELD and MOVE_REFUSED in HELD, summary
        assert "reach" in caplog.text and str(paladin.sheet_id) in caplog.text
        assert sequences.current(rig.story_id) is None
        assert rig.revisions() == before
        assert _hp(_stored(rig)) == AT
        assert spatial._audit_rows(rig) == []
        assert rolled == ["1d6"]


def test_an_out_of_range_holder_leaves_the_turn_and_its_replay_as_before(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, rolled: list[str]
) -> None:
    """A holder in the story but not on the mover's map: asked, answered,
    and the resume (the fall's replay from the ledger) applies the save."""
    for rig, sequences in _turned(session_factory, monkeypatch, _Prepares([_holder()])):
        ready = _answered(rig, sequences, "relentless_rage")
        assert ready.interaction_phase is RpgInteractionPhase.READY_FOR_NARRATION
        _resumed(rig, ready.sequence_id)
        assert _hp(_stored(rig)) == 22
        assert rolled == ["1d6", "1d20"]
