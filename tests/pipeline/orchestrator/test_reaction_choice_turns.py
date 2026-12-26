"""CRD Issue 15d (#231 M1): post-roll Burst of Ingenuity choices on delivered
Turns, on the recorded C27 release (:mod:`afterworlds.pipeline.rpg.reaction_choices`).

A Sphinx of Wonder's Burst (``monsters-A-Z.md``:15976) is read only from its
bound template's typed C27 ``creature_roll_bonus_reaction`` fact (:func:`_c27`
checks it is there; nothing is injected).

* **The GameMaster's sphinx** stands within 30 feet of a Fighter climbing a
  wall. The check's d20 is rolled once on backend dice, the GameMaster is
  asked in the same adjudication, and a take adds 2 and spends one of two
  daily uses. Roll evidence after delivery keeps the GameMaster's take hidden.
* **The Sojourner's familiar** is a Pact of the Chain Warlock's Sphinx of
  Wonder (``classes.md``:9126 names it a special form). The Warlock's sheet
  passes validation. A shown check pauses for the Sojourner's choice, which
  is answered through production ``submit_decision`` and delivered on
  resume. This covers backend dice and a player-rolled die (``consume_roll``,
  then the familiar's question). Roll evidence after delivery proves the take
  publicly (``added``) and never reports the raw die as final.
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any
from uuid import UUID

import pytest

from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.provider._models import ProviderToolCallPart
from afterworlds.pipeline.rpg import burst, reaction_choices
from afterworlds.pipeline.rpg.caller import DECIDE_REACTION_TOOL_NAME
from afterworlds.services.dnd5e_state import store as state_store
from tests.pipeline.orchestrator import test_burst_of_ingenuity_turn as bursts
from tests.pipeline.orchestrator import test_relentless_fall_turn as falls_turn
from tests.pipeline.orchestrator import test_spatial_turn as spatial
from tests.pipeline.rpg.test_adjudication_service import _FakeProvider

rolled = falls_turn.rolled  # the backend-dice fixture (every d20 shows 15)

PACT = "classes.warlock.eldritch_invocation_options.pact_of_the_chain"
INVOCATIONS = ("classes.warlock.eldritch_invocations", "eldritch_invocations")
_COUNTER = f"{burst.SPHINX_OF_WONDER}/{burst.ENTRY}"


def _c27(holder: Any) -> Any:
    """*holder* unchanged, once its bound template's recorded C27 fact is
    confirmed to type Burst: +2 to its own and others' checks and saves within
    30 feet. Kept by name for importers (``test_gamemaster_resume_turn``)."""
    response = reaction_choices.executable(holder, "roll_bonus")
    assert response is not None, "the bound release does not type Burst"
    assert (response.entry, response.amount, response.within_ft) == (
        burst.ENTRY,
        2,
        30,
    )
    return holder


class _Answering(_FakeProvider):
    """The proposals, then the GameMaster's scripted Reaction answers."""

    def __init__(self, proposals: list[Any], answers: list[str]) -> None:
        super().__init__(proposals)
        self.answers = list(answers)
        self.asked: list[Any] = []

    def call(self, request: Any) -> Any:
        result = super().call(request)
        if request.forced_tool_name != DECIDE_REACTION_TOOL_NAME:
            return result
        self.asked.append(request)
        decision = self.answers.pop(0)
        part = ProviderToolCallPart(
            tool_name=DECIDE_REACTION_TOOL_NAME,
            tool_input={
                "decisions": [
                    {
                        "question": 0,
                        "decision": decision,
                        "weapon": None,
                        "basis": "it wants the climber to make it",
                    }
                ]
            },
        )
        return result.model_copy(update={"content_parts": [part]})


def _rig(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, answers: list[str]
) -> tuple[Any, Any, Any, _Answering]:
    rig, adjudication, sphinx = bursts._rig(session_factory, monkeypatch, spent=0)
    sphinx = adjudication.goblin = _c27(sphinx)
    provider = _Answering([], answers)
    real = type(adjudication).adjudicate

    def adjudicate(self: Any, ctx: Any, state: Any, sheet: Any, dice: Any, **kw: Any):  # type: ignore[no-untyped-def]
        provider._proposals = self.rolls  # noqa: SLF001
        monkeypatch.setattr(bursts, "_FakeProvider", lambda _rolls: provider)
        return real(self, ctx, state, sheet, dice, **kw)

    monkeypatch.setattr(type(adjudication), "adjudicate", adjudicate)
    # Production wires the action-resolution service, so decisions can be
    # recorded.
    from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
    from afterworlds.pipeline.rpg.dice import SystemRandomDiceService
    from afterworlds.pipeline.rpg.sequence import ActionResolutionService

    rig.orch._rpg_sequence_service = ActionResolutionService(  # noqa: SLF001
        adjudication,
        D20RulesSystemAdapter(),
        SystemRandomDiceService(),
        session_factory,
        lambda _story: (None, rig.sheet),
    )
    return rig, adjudication, sphinx, provider


def _expended(session_factory: Any, sphinx: Any) -> int:
    with session_factory() as s:
        stored = state_store.get_creature(s, sphinx.subject_id)
    assert stored is not None
    counters = stored.state.usage_counters or ()
    return sum(c.expended for c in counters if c.counter_id.endswith(burst.ENTRY))


def _named(sphinx: Any) -> dict[str, Any]:
    return {
        **bursts.CLIMB,
        "auras_in_range": [{"kind": "creature", "subject_id": str(sphinx.subject_id)}],
    }


def _audits(session_factory: Any, rig: Any) -> list[Any]:
    from afterworlds.persistence.orm.rpg import RpgRollAuditORM

    with session_factory() as s:
        return list(s.query(RpgRollAuditORM).filter_by(story_id=str(rig.story_id)))


def _evidence(session_factory: Any, rig: Any, turn_id: UUID | None) -> tuple[Any, ...]:
    """What the OOC reader proves for the delivered Turn's public rolls."""
    from afterworlds.pipeline.rpg.roll_evidence import read_turn_roll_evidence

    assert turn_id is not None
    with session_factory() as s:
        return read_turn_roll_evidence(s, story_id=rig.story_id, turn_id=turn_id)


def _reaction_modifiers(row: Any) -> list[int]:
    """The audit row's stated Reaction bonuses (turn51 defect 4's fix).

    In-pass rows state a dict (``breakdown`` plus provenance ``reactions``);
    ledger/resumed rows state a list of modifier entries."""
    stated = json.loads(row.modifiers_json)
    if isinstance(stated, list):
        return [m["value"] for m in stated if m.get("source_kind") == "reaction"]
    return [int(t["added"]) for t in stated.get("reactions", [])]


def _explained(row: Any, face: int) -> None:
    """The audited total is the face plus the row's own stated modifiers:
    a take is explained there, never only added to the total."""
    stated = json.loads(row.modifiers_json)
    if isinstance(stated, list):
        stated_sum = sum(m["value"] for m in stated)
    else:
        stated_sum = sum(stated.get("breakdown", {}).values()) + sum(
            _reaction_modifiers(row)
        )
    assert row.total == face + stated_sum, row.modifiers_json


@pytest.mark.parametrize(("answer", "spent"), [("take", 1), ("decline", 0)])
def test_the_gamemaster_answers_burst_after_the_die(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, answer: str, spent: int
) -> None:
    from afterworlds.pipeline.rpg.roll_evidence import RollEvidenceState

    rig, adjudication, sphinx, provider = _rig(session_factory, monkeypatch, [answer])
    try:
        adjudication.rolls = [_named(sphinx)]
        delivered = rig.turn("I climb the crumbling wall.")
        assert (
            delivered.disposition is PipelineDisposition.DELIVERED
        ), delivered.pipeline_error_summary
        assert bursts._d20s(adjudication) == ["1d20"]  # noqa: SLF001 - drawn once
        [asked] = provider.asked
        block = asked.rendered_blocks[-1].text
        question = json.loads(block.split("\n")[1])[0]
        assert question["reaction"] == burst.ENTRY and question["amount"] == 2
        assert question["roll"]["total_if_taken"] == question["roll"]["total"] + 2
        assert _expended(session_factory, sphinx) == spent
        [row] = _audits(session_factory, rig)
        face = question["roll"]["d20"][0]
        assert json.loads(row.raw_rolls_json) == [face]
        assert row.total == question["roll"]["total"] + 2 * spent
        _explained(row, face)
        assert _reaction_modifiers(row) == [2] * spent

        # OOC: a GameMaster answer resolves in-pass with no sequence, so the
        # reader's sequence-less shortcut (roll_evidence.py:217) states
        # nothing either way: the hidden source and a raw-as-final total
        # cannot surface (turn51 finding 6).
        [proof] = _evidence(session_factory, rig, delivered.turn_id)
        shown = proof.model_dump_json()
        assert str(sphinx.subject_id) not in shown and burst.ENTRY not in shown
        assert proof.state is RollEvidenceState.UNVERIFIED, proof
        assert proof.facts is None, proof
    finally:
        rig.orch.close()


# ---------------------------------------------------------------------------
# The Sojourner's familiar: a Pact of the Chain Warlock's Sphinx of Wonder.
# ---------------------------------------------------------------------------

_D20 = 15  # test_relentless_fall_turn._faces: every backend d20 shows 15


class _Familiar(bursts._Story):  # noqa: SLF001
    """:class:`bursts._Story`, also serving the advancement surface the
    resume repeats (``prepare_turn``/``resolve_turn``) from the same real
    pass, as ``test_reroll_turn`` does."""

    def _service(self) -> Any:
        from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
        from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
        from tests.pipeline.orchestrator.test_m1_contributor_turns import _read

        return RpgAdjudicationPassService(
            adapter=D20RulesSystemAdapter(),
            subject_loader=self._subject,
            coordination_loader=lambda story: _read(self._factory, story),
            bounded_loader=lambda _story, _ref: [],
            aura_loader=lambda _story: [],
            template_loader=self._templates,
        )

    def prepare_turn(self, story_id: Any, sheet: Any, *a: Any, **kw: Any) -> Any:
        self.sheet = sheet
        return self._service().prepare_turn(story_id, self._held(sheet), *a, **kw)

    def resolve_turn(self, *a: Any, **kw: Any) -> Any:
        return self._service().resolve_turn(*a, **kw)


def _warlock() -> Any:
    """A legal Warlock 1 who took Pact of the Chain as their level-1
    invocation (no prerequisite, ``classes.md``:9122). The sheet validates."""
    from afterworlds.models.dnd5e_state import RecordChoice
    from afterworlds.services.dnd5e_state.validation import validate_character
    from tests.pipeline.rpg.test_ac1_contributor_comparison import _character
    from tests.pipeline.rpg.test_rage import _with_state, selected_index
    from tests.services.dnd5e_state.builders import choice

    index = selected_index()
    holder = _character({"cls": "classes.warlock", "level": 1})
    picked = choice(index, "invocations", *INVOCATIONS, RecordChoice(record_key=PACT))
    state = holder.stored.state
    holder = _with_state(holder, choices=(*(state.choices or ()), picked))
    failures = validate_character(index, holder.stored.state)
    assert failures == (), failures
    return holder


def _pact_familiar(owner_id: UUID, spent: int) -> Any:
    """The Warlock's familiar in its Sphinx of Wonder form: summoned through
    Pact of the Chain, a Celestial (its own type), present, with its two
    daily Burst uses recorded."""
    from afterworlds.models.dnd5e_state import (
        CreaturePresence,
        CreatureType,
        GrantSource,
        SummonOrigin,
    )
    from afterworlds.services.dnd5e_state.validation import creature_readiness
    from tests.pipeline.rpg.test_ac1_contributor_comparison import _creature

    sphinx = _creature(
        {"creature": burst.SPHINX_OF_WONDER, "hp": 24, "spent": {_COUNTER: [spent, 2]}}
    )
    state = sphinx.stored.state.model_copy(
        update={
            "summon": SummonOrigin(
                source=GrantSource(record_key=PACT), summoner_subject=owner_id
            ),
            "creature_type": CreatureType.CELESTIAL,
            "presence": CreaturePresence.PRESENT,
            "hazards": (),
        }
    )
    assert creature_readiness(state) == ()
    return _c27(
        dataclasses.replace(
            sphinx, stored=dataclasses.replace(sphinx.stored, state=state)
        )
    )


def _familiar_rig(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    spent: int = 0,
    player_rolls: bool = False,
) -> tuple[Any, Any, Any, Any]:
    """The Warlock's story with their familiar stored beside them, and the
    production action-resolution service wired (pause and resume).
    *player_rolls*: the story's dice are the Sojourner's."""
    from afterworlds.models.enums import DiceHandling
    from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
    from afterworlds.pipeline.rpg.dice import SystemRandomDiceService
    from afterworlds.pipeline.rpg.sequence import ActionResolutionService
    from tests.pipeline.orchestrator.test_m1_contributor_turns import _Pass

    holder = _warlock()
    monkeypatch.setattr(spatial, "srd_character", lambda: holder)
    adjudication = _Pass(session_factory, holder, ())  # replaced below
    rig = spatial._make_rig(session_factory, adjudication=adjudication)  # noqa: SLF001
    adjudication.sheet = rig.sheet
    adjudication.__class__ = _Familiar
    familiar = adjudication.goblin = _pact_familiar(rig.sheet.subject_id, spent)
    with monkeypatch.context() as m, session_factory() as s:
        m.setattr(state_store, "uuid4", lambda: familiar.subject_id)
        state_store.create_creature(
            s,
            rig.story_id,
            "Quill",
            familiar.stored.state,
            rig.sheet.stored.binding,
            now="t",
        )
        s.commit()
    orch = rig.orch
    by_story = orch._rpg_session_resolver  # noqa: SLF001

    def session(story: Any) -> Any:
        state = by_story(story)
        if player_rolls:
            state = state.model_copy(
                update={"dice_handling": DiceHandling.PLAYER_ROLLS}
            )
        return state

    if player_rolls:
        orch._rpg_session_resolver = session  # noqa: SLF001
        with_sheet = orch._rpg_session_sheet_resolver  # noqa: SLF001
        if with_sheet is not None:
            orch._rpg_session_sheet_resolver = (  # noqa: SLF001
                lambda story: (session(story), with_sheet(story)[1])
            )
    sequences = ActionResolutionService(
        adjudication,
        D20RulesSystemAdapter(),
        SystemRandomDiceService(),
        session_factory,
        lambda story: (session(story), rig.sheet),
    )
    orch._rpg_sequence_service = sequences  # noqa: SLF001
    return rig, adjudication, familiar, sequences


def _resume(rig: Any, ready: Any) -> Any:
    from afterworlds.entitlement.enums import RuntimeAccessPath

    return rig.orch.orchestrate_rpg_resume(
        rig.story_id,
        rig.node_id,
        ready.sequence_id,
        access_path=RuntimeAccessPath.HOSTED,
        sojourner_id=spatial.SOJOURNER,
    )


def _answer(pending: Any, option: str, revision: int | None = None) -> Any:
    from afterworlds.models.rpg import MechanicalDecisionSubmission

    return MechanicalDecisionSubmission(
        decision_request_id=pending.decision_request_id,
        expected_decision_revision=(
            pending.decision_revision if revision is None else revision
        ),
        option_id=option,
    )


def _public_take(
    session_factory: Any, rig: Any, resumed: Any, row: Any, face: int, spent: int
) -> None:
    """OOC after delivery: the Sojourner's own take is proved publicly with
    its +2; the raw die is never reported as the final result.

    Shown checks state no total (turn51 finding 6), so raw-as-final is
    proved on the outcome: the face chosen makes a take flip it."""
    from afterworlds.pipeline.rpg.roll_evidence import RollEvidenceState

    [proof] = _evidence(session_factory, rig, resumed.turn_id)
    assert proof.state is RollEvidenceState.PUBLIC, proof
    assert proof.facts is not None
    assert proof.facts.added == 2 * spent, proof
    assert proof.facts.outcome == row.outcome, proof
    assert proof.facts.dc is not None and int(proof.facts.dc) == int(row.dc), proof
    raw_total = row.total - sum(_reaction_modifiers(row))
    assert json.loads(row.raw_rolls_json) == [face]
    raw_outcome = "success" if raw_total >= int(row.dc) else "failure"
    assert (proof.facts.outcome != raw_outcome) is (spent > 0), proof


@pytest.mark.parametrize(("answer", "spent"), [("take", 1), ("decline", 0)])
def test_the_sojourner_answers_their_familiars_burst_after_the_die(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    rolled: list[str],
    answer: str,
    spent: int,
) -> None:
    """Shown check, backend dice: the Turn pauses after one d20; the pending
    question shows faces and label only. It survives a reload (a fresh service
    reads it from the store), a stale revision is refused with nothing
    written, and the answer resolves on resume with no second die. A replayed
    submission or resume changes nothing."""
    from afterworlds.pipeline.rpg.dice import SystemRandomDiceService
    from afterworlds.pipeline.rpg.models import (
        ActionResolutionError,
        MechanicalDecisionRevisionMismatchError,
    )
    from afterworlds.pipeline.rpg.sequence import ActionResolutionService

    rig, adjudication, familiar, sequences = _familiar_rig(session_factory, monkeypatch)
    try:
        adjudication.rolls = [_named(familiar)]
        paused = rig.turn("I climb the crumbling wall.")
        assert (
            paused.disposition is PipelineDisposition.DELIVERED
        ), paused.pipeline_error_summary
        assert rolled == ["1d20"]
        assert _audits(session_factory, rig) == []
        assert _expended(session_factory, familiar) == 0

        # Reload: a fresh service finds the same pending question.
        reloaded = ActionResolutionService(
            adjudication,
            sequences._adapter,  # noqa: SLF001
            SystemRandomDiceService(),
            session_factory,
            sequences._sheet,  # noqa: SLF001
        )
        asked = reloaded.current(rig.story_id)
        assert asked is not None and asked.pending_decision is not None
        pending = asked.pending_decision
        take = f"take:{familiar.subject_id}"
        options = [o.option_id for o in pending.options]
        assert options == [take, reaction_choices.DECLINE]
        prompt = pending.prompt
        assert str(_D20) in prompt and burst.ENTRY in prompt
        assert "DC" not in prompt and "total" not in prompt.lower()

        # A stale revision is refused; nothing is written or drawn.
        with pytest.raises(MechanicalDecisionRevisionMismatchError):
            reloaded.submit_decision(
                _answer(pending, take, pending.decision_revision + 1)
            )
        assert rolled == ["1d20"] and _expended(session_factory, familiar) == 0

        option = take if answer == "take" else reaction_choices.DECLINE
        ready = reloaded.submit_decision(_answer(pending, option))
        resumed = _resume(rig, ready)
        assert (
            resumed.disposition is PipelineDisposition.DELIVERED
        ), resumed.pipeline_error_summary
        assert rolled == ["1d20"]  # served from the ledger, never redrawn
        assert _expended(session_factory, familiar) == spent
        [row] = _audits(session_factory, rig)
        assert json.loads(row.raw_rolls_json) == [_D20]
        _explained(row, _D20)
        assert _reaction_modifiers(row) == [2] * spent
        _public_take(session_factory, rig, resumed, row, _D20, spent)

        # Replay: the answered question and the delivered sequence are gone.
        with pytest.raises(ActionResolutionError):
            reloaded.submit_decision(_answer(pending, option))
        again = _resume(rig, ready)
        assert again.disposition is PipelineDisposition.PIPELINE_ERROR
        assert rolled == ["1d20"] and _expended(session_factory, familiar) == spent
        [same] = _audits(session_factory, rig)
        assert same.total == row.total
    finally:
        rig.orch.close()


def _report(sequences: Any, rig: Any, face: int) -> Any:
    """The Sojourner's own d20, reported through production ``consume_roll``."""
    from afterworlds.models.rpg import PlayerRollTermResult, RawPlayerRollSubmission

    view = sequences.current(rig.story_id)
    assert view is not None and view.pending_roll is not None
    pending = view.pending_roll
    [term] = pending.terms
    return sequences.consume_roll(
        RawPlayerRollSubmission(
            source="physical_self_report",
            pending_roll_request_id=pending.pending_roll_request_id,
            expected_instruction_revision=pending.instruction_revision,
            term_results=(PlayerRollTermResult(term_id=term.term_id, values=(face,)),),
        )
    )


def test_a_player_rolled_check_then_the_familiars_choice_is_delivered(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, rolled: list[str]
) -> None:
    """Player-rolled story: the announce Turn pauses for the Warlock's d20;
    reporting it (``consume_roll``) leads to the familiar's question, not the
    narration; the take is submitted (``submit_decision``) and the resume
    Turn delivers it. No backend die is drawn; the evidence proves the take."""
    from afterworlds.models.enums import RpgInteractionPhase

    face = _D20  # 15 - 1 misses DC 15; the take's +2 makes it
    rig, adjudication, familiar, sequences = _familiar_rig(
        session_factory, monkeypatch, player_rolls=True
    )
    try:
        adjudication.rolls = [_named(familiar)]
        announced = rig.turn("I climb the crumbling wall.")
        assert (
            announced.disposition is PipelineDisposition.DELIVERED
        ), announced.pipeline_error_summary
        after_roll = _report(sequences, rig, face)
        assert (
            after_roll.interaction_phase
            is RpgInteractionPhase.PENDING_MECHANICAL_DECISION
        )
        pending = after_roll.pending_decision
        assert pending is not None and str(face) in pending.prompt
        assert "DC" not in pending.prompt
        take = f"take:{familiar.subject_id}"
        ready = sequences.submit_decision(_answer(pending, take))
        assert ready.interaction_phase is RpgInteractionPhase.READY_FOR_NARRATION
        resumed = _resume(rig, ready)
        assert (
            resumed.disposition is PipelineDisposition.DELIVERED
        ), resumed.pipeline_error_summary
        assert rolled == []  # the Sojourner's die only
        assert _expended(session_factory, familiar) == 1
        [row] = _audits(session_factory, rig)
        assert json.loads(row.raw_rolls_json) == [face]
        _explained(row, face)
        assert _reaction_modifiers(row) == [2]
        _public_take(session_factory, rig, resumed, row, face, 1)
        [proof] = _evidence(session_factory, rig, resumed.turn_id)
        assert proof.facts is not None and proof.facts.player_dice == (face,), proof
    finally:
        rig.orch.close()


def test_a_hidden_check_beside_the_familiar_keeps_the_use_unasked(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, rolled: list[str]
) -> None:
    """Hidden: the Sojourner is never asked; the Turn delivers at once,
    nothing is spent, and no public evidence names the roll."""
    rig, adjudication, familiar, sequences = _familiar_rig(session_factory, monkeypatch)
    try:
        adjudication.rolls = [{**_named(familiar), "visibility": "hidden"}]
        delivered = rig.turn("I climb the crumbling wall.")
        assert (
            delivered.disposition is PipelineDisposition.DELIVERED
        ), delivered.pipeline_error_summary
        assert sequences.current(rig.story_id) is None
        assert rolled == ["1d20"] and _expended(session_factory, familiar) == 0
        [row] = _audits(session_factory, rig)
        assert _reaction_modifiers(row) == []
        assert _evidence(session_factory, rig, delivered.turn_id) == ()
    finally:
        rig.orch.close()


def test_a_blocked_resume_rolls_back_then_delivers_once(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, rolled: list[str]
) -> None:
    """A narration failure on resume leaves the ready sequence and the
    familiar's uses as they were; the retry delivers one take, one die."""
    rig, adjudication, familiar, sequences = _familiar_rig(session_factory, monkeypatch)
    try:
        adjudication.rolls = [_named(familiar)]
        rig.turn("I climb the crumbling wall.")
        pending = sequences.current(rig.story_id).pending_decision
        ready = sequences.submit_decision(
            _answer(pending, f"take:{familiar.subject_id}")
        )
        real = spatial._Writer.write  # noqa: SLF001

        def fail(*_a: Any, **_k: Any) -> Any:
            raise RuntimeError("writer unavailable")

        monkeypatch.setattr(spatial._Writer, "write", fail)  # noqa: SLF001
        blocked = _resume(rig, ready)
        assert blocked.disposition is not PipelineDisposition.DELIVERED
        assert _expended(session_factory, familiar) == 0
        assert _audits(session_factory, rig) == []
        monkeypatch.setattr(spatial._Writer, "write", real)  # noqa: SLF001
        delivered = _resume(rig, ready)
        assert (
            delivered.disposition is PipelineDisposition.DELIVERED
        ), delivered.pipeline_error_summary
        assert rolled == ["1d20"] and _expended(session_factory, familiar) == 1
        assert len(_audits(session_factory, rig)) == 1
    finally:
        rig.orch.close()


# ---------------------------------------------------------------------------
# Two responders on one die: the GameMaster's sphinx and the familiar.
# ---------------------------------------------------------------------------


class _Both(_Familiar):
    """:class:`_Familiar` with a second, GameMaster-controlled sphinx stored
    in the story (``self.wild``): both are found by template and by id."""

    wild: Any

    def _templates(self, _story: UUID, keys: frozenset[str]) -> list[Any]:
        if burst.SPHINX_OF_WONDER not in keys:
            return []
        found = []
        with self._factory() as s:
            for holder in (self.wild, self.goblin):
                stored = state_store.get_creature(s, holder.subject_id)
                assert stored is not None
                found.append(type(holder)(stored, (), (), holder.index))
        return found

    def _subject(self, story: UUID, ref: Any) -> Any:
        if ref.kind == "creature" and ref.subject_id == self.wild.subject_id:
            return self.wild
        return super()._subject(story, ref)


def test_a_gamemasters_and_the_familiars_takes_on_one_die_deliver_and_conceal(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, rolled: list[str]
) -> None:
    """Shown check, backend dice, one d20 (15 - 1 = 14 against DC 15). The
    GameMaster's sphinx is asked in the pass and takes (+2); the Sojourner
    is then asked about their familiar with faces and label only (no
    GameMaster answer, holder or total) and takes (+2). Delivered: 18, both
    uses spent. OOC evidence shows the Sojourner what they saw (14 + their
    own 2), never the GameMaster's take, its holder or the final 18; a
    replayed resume changes nothing, the evidence included."""
    from afterworlds.pipeline.rpg.roll_evidence import RollEvidenceState
    from tests.pipeline.rpg.test_ac1_contributor_comparison import _creature

    rig, adjudication, familiar, sequences = _familiar_rig(session_factory, monkeypatch)
    wild = _c27(
        _creature(
            {"creature": burst.SPHINX_OF_WONDER, "hp": 24, "spent": {_COUNTER: [0, 2]}}
        )
    )
    with monkeypatch.context() as m, session_factory() as s:
        m.setattr(state_store, "uuid4", lambda: wild.subject_id)
        state_store.create_creature(
            s,
            rig.story_id,
            "Riddle",
            wild.stored.state,
            rig.sheet.stored.binding,
            now="t",
        )
        s.commit()
    adjudication.__class__ = _Both
    adjudication.wild = wild
    provider = _Answering([], ["take", "take"])
    real = _Both.adjudicate

    def adjudicate(self: Any, ctx: Any, state: Any, sheet: Any, dice: Any, **kw: Any):  # type: ignore[no-untyped-def]
        provider._proposals = self.rolls  # noqa: SLF001
        monkeypatch.setattr(bursts, "_FakeProvider", lambda _rolls: provider)
        return real(self, ctx, state, sheet, dice, **kw)

    monkeypatch.setattr(_Both, "adjudicate", adjudicate)
    try:
        adjudication.rolls = [
            {
                **bursts.CLIMB,
                "auras_in_range": [
                    {"kind": "creature", "subject_id": str(wild.subject_id)},
                    {"kind": "creature", "subject_id": str(familiar.subject_id)},
                ],
            }
        ]
        paused = rig.turn("I climb the crumbling wall.")
        assert (
            paused.disposition is PipelineDisposition.DELIVERED
        ), paused.pipeline_error_summary
        assert rolled == ["1d20"] and len(provider.asked) == 1
        pending = sequences.current(rig.story_id).pending_decision
        assert pending is not None
        assert [o.option_id for o in pending.options] == [
            f"take:{familiar.subject_id}",
            reaction_choices.DECLINE,
        ]
        shown = pending.model_dump_json()
        assert str(wild.subject_id) not in shown and "Riddle" not in shown
        assert "total" not in pending.prompt.lower() and "DC" not in pending.prompt

        ready = sequences.submit_decision(
            _answer(pending, f"take:{familiar.subject_id}")
        )
        resumed = _resume(rig, ready)
        assert (
            resumed.disposition is PipelineDisposition.DELIVERED
        ), resumed.pipeline_error_summary
        assert rolled == ["1d20"]
        assert _expended(session_factory, wild) == 1
        assert _expended(session_factory, familiar) == 1
        [row] = _audits(session_factory, rig)
        assert json.loads(row.raw_rolls_json) == [_D20]
        _explained(row, _D20)
        assert sorted(_reaction_modifiers(row)) == [2, 2]
        assert row.outcome == "success"

        [proof] = _evidence(session_factory, rig, resumed.turn_id)
        dumped = proof.model_dump_json()
        for hidden in (str(wild.subject_id), str(familiar.subject_id), burst.ENTRY):
            assert hidden not in dumped
        assert proof.state is RollEvidenceState.INTENDED_HIDDEN, proof
        assert proof.facts is not None
        assert proof.facts.added == 2, proof
        assert proof.facts.total is None  # a shown roll states no total
        assert proof.facts.outcome == row.outcome

        again = _resume(rig, ready)
        assert again.disposition is PipelineDisposition.PIPELINE_ERROR
        assert rolled == ["1d20"]
        assert _expended(session_factory, wild) == 1
        assert _expended(session_factory, familiar) == 1
        assert _evidence(session_factory, rig, resumed.turn_id) == (proof,)
    finally:
        rig.orch.close()


def test_a_familiar_with_no_uses_left_asks_nothing(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, rolled: list[str]
) -> None:
    rig, adjudication, familiar, sequences = _familiar_rig(
        session_factory, monkeypatch, spent=2
    )
    try:
        adjudication.rolls = [_named(familiar)]
        delivered = rig.turn("I climb the crumbling wall.")
        assert (
            delivered.disposition is PipelineDisposition.DELIVERED
        ), delivered.pipeline_error_summary
        assert sequences.current(rig.story_id) is None
        assert rolled == ["1d20"] and _expended(session_factory, familiar) == 2
    finally:
        rig.orch.close()
