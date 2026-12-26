"""CRD Issue 15d (#231 M1, lane B): a GameMaster's post-roll Reaction choice
reached after the Sojourner's own die (ADR-015b 15b-44 as amended).

The story's dice are player-rolled. A Sphinx of Wonder (the GameMaster's)
stands within 30 feet of the Fighter climbing a wall. The announce Turn
pauses for the Fighter's d20. Submitting it is a deterministic advance:
no provider is called and nothing is settled. The sequence then holds the
GameMaster's question privately and reports itself ready for narration.
The delivery Turn asks the GameMaster (forced ``decide_reaction``, on that
Turn's access path and stable prefix), takes the answer by a deterministic
advance and narrates; the question's usage is the Turn's. The sphinx's Burst
is its own recorded C27 fact (record27.md), read through the real accessor.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from afterworlds.models.enums import DiceHandling
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.provider._models import ProviderToolCallPart
from afterworlds.pipeline.rpg import reaction_choices
from afterworlds.pipeline.rpg.caller import DECIDE_REACTION_TOOL_NAME
from afterworlds.services.dnd5e_state import store as state_store
from tests.pipeline.orchestrator import test_burst_of_ingenuity_turn as bursts
from tests.pipeline.orchestrator import test_reaction_choice_turns as turns
from tests.pipeline.rpg.test_adjudication_service import _FakeProvider

_FACE = 9  # the Fighter's reported d20


class _Asking(turns._Familiar):  # noqa: SLF001
    """The real pass and advancement surface, and the real GameMaster
    question the delivery Turn asks (``ask_reaction``)."""

    def ask_reaction(self, *a: Any, **kw: Any) -> Any:
        return self._service().ask_reaction(*a, **kw)

    def _held(self, sheet: Any) -> Any:
        # The character's stored holdings only: an item held in memory alone
        # is a holding the advancement's recheck (rightly) finds changed.
        return sheet


class _GameMaster:
    """The binding's provider: scripted ``decide_reaction`` answers; any
    other call fails, as the rig's adapter does."""

    def __init__(self, answers: list[Any]) -> None:
        self.answers = list(answers)
        self.asked: list[Any] = []

    def call(self, request: Any) -> Any:
        if request.forced_tool_name != DECIDE_REACTION_TOOL_NAME:
            raise AssertionError("no other provider call in these tests")
        self.asked.append(request)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        result = _FakeProvider([]).call(request)
        part = ProviderToolCallPart(
            tool_name=DECIDE_REACTION_TOOL_NAME,
            tool_input={
                "decisions": [
                    {
                        "question": 0,
                        "decision": answer,
                        "weapon": None,
                        "basis": "the sphinx wants the climber to fall",
                    }
                ]
            },
        )
        return result.model_copy(update={"content_parts": [part]})


def _rig(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, answers: list[Any]
) -> tuple[Any, Any, Any, Any, _GameMaster]:
    from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
    from afterworlds.pipeline.rpg.dice import SystemRandomDiceService
    from afterworlds.pipeline.rpg.sequence import ActionResolutionService

    rig, adjudication, sphinx = bursts._rig(  # noqa: SLF001
        session_factory, monkeypatch, spent=0
    )
    adjudication.__class__ = _Asking
    # The sphinx's own recorded C27 Burst (record27.md): nothing injected.
    assert reaction_choices.executable(sphinx, "roll_bonus") is not None
    orch = rig.orch
    by_story = orch._rpg_session_resolver  # noqa: SLF001

    def player(story: Any) -> Any:
        return by_story(story).model_copy(
            update={"dice_handling": DiceHandling.PLAYER_ROLLS}
        )

    orch._rpg_session_resolver = player  # noqa: SLF001
    with_sheet = orch._rpg_session_sheet_resolver  # noqa: SLF001
    if with_sheet is not None:

        def player_sheet(story: Any) -> Any:
            _, sheet = with_sheet(story)
            return player(story), sheet

        orch._rpg_session_sheet_resolver = player_sheet  # noqa: SLF001
    gm = _GameMaster(answers)
    adapter = orch._provider_resolver.resolve_for_turn(
        None, None
    ).adapter  # noqa: SLF001
    monkeypatch.setattr(type(adapter), "call", lambda _self, request: gm.call(request))
    sequences = ActionResolutionService(
        adjudication,
        D20RulesSystemAdapter(),
        SystemRandomDiceService(),
        session_factory,
        lambda story: (player(story), rig.sheet),
    )
    orch._rpg_sequence_service = sequences  # noqa: SLF001
    return rig, adjudication, sphinx, sequences, gm


def _report(sequences: Any, rig: Any, face: int = _FACE) -> Any:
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


def _decisions(session_factory: Any, rig: Any) -> list[Any]:
    from afterworlds.persistence.orm.rpg import ActionResolutionEventORM

    with session_factory() as s:
        rows = s.query(ActionResolutionEventORM).filter_by(story_id=str(rig.story_id))
        return [
            json.loads(r.payload_json)
            for r in rows.order_by(ActionResolutionEventORM.event_order)
            if r.kind == "mechanical_decision"
        ]


def _paused(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, answers: list[Any]
) -> tuple[Any, Any, Any, Any, _GameMaster, Any]:
    """The announce Turn, then the Fighter's d20: the GameMaster's question
    pending, nothing asked yet."""
    rig, adjudication, sphinx, sequences, gm = _rig(
        session_factory, monkeypatch, answers
    )
    adjudication.rolls = [turns._named(sphinx)]  # noqa: SLF001
    announced = rig.turn("I climb the crumbling wall.")
    assert (
        announced.disposition is PipelineDisposition.DELIVERED
    ), announced.pipeline_error_summary
    assert bursts._d20s(adjudication) == []  # noqa: SLF001 - the player's die
    ready = _report(sequences, rig)
    return rig, adjudication, sphinx, sequences, gm, ready


@pytest.mark.parametrize(("answer", "spent"), [("take", 1), ("decline", 0)])
def test_the_delivery_turn_asks_the_gamemaster_after_the_players_die(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, answer: str, spent: int
) -> None:
    from afterworlds.models.enums import RpgInteractionPhase
    from afterworlds.models.rpg import MechanicalDecisionSubmission
    from afterworlds.pipeline.rpg.models import ActionResolutionError

    rig, _, sphinx, sequences, gm, ready = _paused(
        session_factory, monkeypatch, [answer]
    )
    try:
        # The submission was deterministic: no provider, nothing settled,
        # and the GameMaster's question is never the Sojourner's to see.
        assert (
            gm.asked == [] and turns._audits(session_factory, rig) == []
        )  # noqa: SLF001
        assert ready.interaction_phase is RpgInteractionPhase.READY_FOR_NARRATION
        assert ready.pending_decision is None and ready.pending_roll is None
        view = sequences.current(rig.story_id)
        assert view.interaction_phase is RpgInteractionPhase.READY_FOR_NARRATION
        held = sequences.unresolved(rig.story_id)
        assert "sphinx" not in held.redirect_message.lower()
        from afterworlds.persistence.orm.rpg import ActionResolutionSequenceORM

        with session_factory() as s:
            row = s.get(ActionResolutionSequenceORM, str(ready.sequence_id))
            decision_id = json.loads(row.plan_json)["gamemaster"]["snapshot"][
                "decision_id"
            ]
            assert row.current_decision_request_id is None
        # The Sojourner cannot answer it, even knowing its id.
        with pytest.raises(ActionResolutionError):
            sequences.submit_decision(
                MechanicalDecisionSubmission(
                    decision_request_id=decision_id,
                    expected_decision_revision=1,
                    option_id=f"take:{sphinx.subject_id}",
                )
            )
        # Nor is anything else theirs to submit first.
        assert view.pending_roll is None and view.pending_decision is None

        resumed = turns._resume(rig, ready)  # noqa: SLF001
        assert (
            resumed.disposition is PipelineDisposition.DELIVERED
        ), resumed.pipeline_error_summary
        [asked] = gm.asked
        assert asked.forced_tool_name == DECIDE_REACTION_TOOL_NAME
        question = json.loads(asked.rendered_blocks[-1].text.split("\n")[1])[0]
        assert question["roll"]["d20"] == [_FACE] and question["weapons"] is None
        # One key set, whichever producer built it (prompt contract v51).
        assert question["holder"] == {
            "kind": "creature",
            "subject_id": str(sphinx.subject_id),
        }
        assert set(question["roll"]["roller"]) == {"kind", "subject_id"}
        assert "dc" not in question["roll"]
        # The usage is the delivery Turn's, settled with it.
        usage = resumed.rpg_adjudication_result
        assert usage is not None and usage.provider is not None
        assert usage.input_token_count is not None

        assert turns._expended(session_factory, sphinx) == spent  # noqa: SLF001
        [row] = turns._audits(session_factory, rig)  # noqa: SLF001
        assert json.loads(row.raw_rolls_json) == [_FACE]
        assert row.total == question["roll"]["total"] + 2 * spent
        dc = question["roll"]["against"]
        assert row.outcome == ("success" if row.total >= dc else "failure")
        [decided] = _decisions(session_factory, rig)
        assert decided["decision_snapshot"]["chooser"] == "gamemaster"
        assert decided["accepted_decision_option_id"] == (
            f"take:{sphinx.subject_id}" if spent else burst_decline()
        )

        # Delivered once: a second resume asks nothing and changes nothing.
        again = turns._resume(rig, ready)  # noqa: SLF001
        assert again.disposition is PipelineDisposition.PIPELINE_ERROR
        assert (
            len(gm.asked) == 1 and len(turns._audits(session_factory, rig)) == 1
        )  # noqa: SLF001
    finally:
        rig.orch.close()


def burst_decline() -> str:
    from afterworlds.pipeline.rpg import reaction_choices

    return reaction_choices.DECLINE


def test_a_failed_narration_keeps_the_answer_and_never_asks_again(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The answer is committed before narration. A Writer failure (a dropped
    or blocked delivery) rolls the Turn back, and the retry narrates on that
    answer: no second question, no die drawn, the use spent once."""
    from tests.pipeline.orchestrator import test_spatial_turn as spatial

    rig, adjudication, sphinx, _, gm, ready = _paused(
        session_factory, monkeypatch, ["take"]
    )
    try:
        real = spatial._Writer.write  # noqa: SLF001

        def fail(*_a: Any, **_k: Any) -> Any:
            raise RuntimeError("connection dropped")

        monkeypatch.setattr(spatial._Writer, "write", fail)  # noqa: SLF001
        blocked = turns._resume(rig, ready)  # noqa: SLF001
        assert blocked.disposition is not PipelineDisposition.DELIVERED
        assert len(gm.asked) == 1
        assert turns._expended(session_factory, sphinx) == 0  # noqa: SLF001
        assert turns._audits(session_factory, rig) == []  # noqa: SLF001
        assert len(_decisions(session_factory, rig)) == 1  # the answer stands

        monkeypatch.setattr(spatial._Writer, "write", real)  # noqa: SLF001
        delivered = turns._resume(rig, ready)  # noqa: SLF001
        assert (
            delivered.disposition is PipelineDisposition.DELIVERED
        ), delivered.pipeline_error_summary
        assert len(gm.asked) == 1 and bursts._d20s(adjudication) == []  # noqa: SLF001
        assert turns._expended(session_factory, sphinx) == 1  # noqa: SLF001
        assert len(turns._audits(session_factory, rig)) == 1  # noqa: SLF001
    finally:
        rig.orch.close()


def test_a_failure_after_the_answer_keeps_its_usage_on_the_result(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A later exit of the delivery Turn (here, the paused move's rest) still
    reports the question it asked; the Turn is not delivered, so nothing is
    settled, and the retry narrates on the committed answer unasked."""
    rig, _, sphinx, _, gm, ready = _paused(session_factory, monkeypatch, ["take"])
    try:

        def broken(*_a: Any, **_k: Any) -> Any:
            raise RuntimeError("map unavailable")

        real = rig.orch._remainder  # noqa: SLF001
        monkeypatch.setattr(rig.orch, "_remainder", broken)
        failed = turns._resume(rig, ready)  # noqa: SLF001
        assert failed.disposition is PipelineDisposition.PIPELINE_ERROR
        usage = failed.rpg_adjudication_result
        assert usage is not None and usage.input_token_count is not None
        assert len(gm.asked) == 1

        monkeypatch.setattr(rig.orch, "_remainder", real)
        delivered = turns._resume(rig, ready)  # noqa: SLF001
        assert (
            delivered.disposition is PipelineDisposition.DELIVERED
        ), delivered.pipeline_error_summary
        assert len(gm.asked) == 1
        assert turns._expended(session_factory, sphinx) == 1  # noqa: SLF001
    finally:
        rig.orch.close()


@pytest.mark.parametrize(
    "failure",
    [RuntimeError("provider unavailable"), "not-an-answer"],
    ids=["provider-failure", "malformed-answer"],
)
def test_a_failed_question_commits_nothing_and_is_asked_again(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, failure: Any
) -> None:
    rig, _, sphinx, sequences, gm, ready = _paused(
        session_factory, monkeypatch, [failure, "take"]
    )
    try:
        failed = turns._resume(rig, ready)  # noqa: SLF001
        assert failed.disposition is PipelineDisposition.PIPELINE_ERROR
        assert _decisions(session_factory, rig) == []
        view = sequences.current(rig.story_id)
        assert view is not None and view.pending_decision is None
        delivered = turns._resume(rig, ready)  # noqa: SLF001
        assert (
            delivered.disposition is PipelineDisposition.DELIVERED
        ), delivered.pipeline_error_summary
        assert len(gm.asked) == 2
        assert turns._expended(session_factory, sphinx) == 1  # noqa: SLF001
    finally:
        rig.orch.close()


def test_stale_state_refuses_before_the_question(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The sphinx changed after the die was submitted: the delivery refuses
    before any provider call, and nothing is written."""
    rig, _, sphinx, _, gm, ready = _paused(session_factory, monkeypatch, ["take"])
    try:
        with session_factory() as s:
            stored = state_store.get_creature(s, sphinx.subject_id)
            assert stored is not None
            state_store.save_state(
                s,
                "creature",
                sphinx.subject_id,
                stored.state,
                expected_revision=stored.revision,
                expected_binding=stored.binding,
                now="t2",
            )
            s.commit()
        stale = turns._resume(rig, ready)  # noqa: SLF001
        assert stale.disposition is PipelineDisposition.PIPELINE_ERROR
        assert gm.asked == [] and _decisions(session_factory, rig) == []
        assert turns._expended(session_factory, sphinx) == 0  # noqa: SLF001
    finally:
        rig.orch.close()


class _TwoSphinxes(_Asking):
    """:class:`_Asking` with a second GameMaster sphinx stored in the story
    (``self.wild``), found by template and by id like the first."""

    wild: Any

    def _templates(self, _story: Any, keys: frozenset[str]) -> list[Any]:
        from afterworlds.pipeline.rpg import burst

        if burst.SPHINX_OF_WONDER not in keys:
            return []
        found = []
        with self._factory() as s:
            for holder in (self.goblin, self.wild):
                stored = state_store.get_creature(s, holder.subject_id)
                assert stored is not None
                found.append(type(holder)(stored, (), (), holder.index))
        return found

    def _subject(self, story: Any, ref: Any) -> Any:
        if ref.kind == "creature" and ref.subject_id == self.wild.subject_id:
            return self.wild
        return super()._subject(story, ref)


@pytest.mark.parametrize("script", [("take", "take"), ("decline", "take")])
def test_two_gamemaster_sphinxes_are_asked_by_the_delivery_turn(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, script: tuple[str, str]
) -> None:
    """Two GameMaster sphinxes in range of a player-rolled climb. After the
    Fighter's die the delivery Turn asks each in turn (by id), two questions
    on one roll (the budget counts holders, ``gamemaster_per_roll``), and
    delivers once: the audited total is the face plus its stated modifiers,
    each take spends that sphinx's use alone. A replayed resume asks and
    changes nothing."""
    from afterworlds.pipeline.rpg import burst
    from tests.pipeline.rpg.test_ac1_contributor_comparison import _creature

    rig, adjudication, sphinx, sequences, gm = _rig(
        session_factory, monkeypatch, list(script)
    )
    wild = turns._c27(  # noqa: SLF001
        _creature(
            {
                "creature": burst.SPHINX_OF_WONDER,
                "hp": 24,
                "spent": {f"{burst.SPHINX_OF_WONDER}/{burst.ENTRY}": [0, 2]},
            }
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
    adjudication.__class__ = _TwoSphinxes
    adjudication.goblin, adjudication.wild = sphinx, wild
    try:
        both = [
            {"kind": "creature", "subject_id": str(h.subject_id)}
            for h in (sphinx, wild)
        ]
        adjudication.rolls = [{**bursts.CLIMB, "auras_in_range": both}]
        announced = rig.turn("I climb the crumbling wall.")
        assert (
            announced.disposition is PipelineDisposition.DELIVERED
        ), announced.pipeline_error_summary
        ready = _report(sequences, rig)
        assert gm.asked == []
        resumed = turns._resume(rig, ready)  # noqa: SLF001
        assert (
            resumed.disposition is PipelineDisposition.DELIVERED
        ), resumed.pipeline_error_summary
        order = sorted((sphinx, wild), key=lambda h: str(h.subject_id))
        assert len(gm.asked) == 2
        for asked, holder in zip(gm.asked, order, strict=True):
            question = json.loads(asked.rendered_blocks[-1].text.split("\n")[1])[0]
            assert question["holder"]["subject_id"] == str(holder.subject_id)
            assert question["roll"]["d20"] == [_FACE]
        for holder, answer in zip(order, script, strict=True):
            assert turns._expended(session_factory, holder) == (  # noqa: SLF001
                answer == "take"
            )
        [row] = turns._audits(session_factory, rig)  # noqa: SLF001
        assert json.loads(row.raw_rolls_json) == [_FACE]
        turns._explained(row, _FACE)  # noqa: SLF001
        assert sorted(turns._reaction_modifiers(row)) == [
            2
        ] * script.count(  # noqa: SLF001
            "take"
        )
        decided = _decisions(session_factory, rig)
        assert [d["decision_snapshot"]["chooser"] for d in decided] == [
            "gamemaster",
            "gamemaster",
        ]
        again = turns._resume(rig, ready)  # noqa: SLF001
        assert again.disposition is PipelineDisposition.PIPELINE_ERROR
        assert len(gm.asked) == 2 and len(turns._audits(session_factory, rig)) == 1
    finally:
        rig.orch.close()


def test_the_answer_leading_to_another_die_is_delivered_before_it(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Two climbs: the GameMaster answers the first's Burst; the second asks
    the Fighter for a die. That pause is delivered by the same Turn (a
    checkpoint, 15b-50): no empty Turn, and no second Sojourner action is
    needed to reach it. The final delivery completes the sequence."""
    from afterworlds.models.enums import RpgInteractionPhase

    rig, adjudication, sphinx, sequences, gm = _rig(
        session_factory, monkeypatch, ["decline"]
    )
    try:
        second = {
            **bursts.CLIMB,
            "check_label": "Athletics Check",
            "auras_in_range": [],
        }
        adjudication.rolls = [turns._named(sphinx), second]  # noqa: SLF001
        rig.turn("I climb the crumbling wall, then the tower.")
        ready = _report(sequences, rig)
        checkpoint = turns._resume(rig, ready)  # noqa: SLF001
        assert (
            checkpoint.disposition is PipelineDisposition.DELIVERED
        ), checkpoint.pipeline_error_summary
        assert len(gm.asked) == 1
        view = sequences.current(rig.story_id)
        assert view.interaction_phase is RpgInteractionPhase.PENDING_ROLL
        # The GameMaster's (declined) answer is no step of the Sojourner's:
        # the second die is their second step, so nothing tells it happened.
        assert view.pending_roll.progress.step_index == 2
        assert len(_decisions(session_factory, rig)) == 1  # privately audited
        [first] = turns._audits(session_factory, rig)  # noqa: SLF001 - checkpointed
        assert json.loads(first.raw_rolls_json) == [_FACE]

        done = _report(sequences, rig, face=12)
        final = turns._resume(rig, done)  # noqa: SLF001
        assert (
            final.disposition is PipelineDisposition.DELIVERED
        ), final.pipeline_error_summary
        assert len(gm.asked) == 1 and sequences.current(rig.story_id) is None
        assert len(turns._audits(session_factory, rig)) == 2  # noqa: SLF001
    finally:
        rig.orch.close()


def test_the_sphinxs_own_turn_start_renews_burst_within_a_delivered_turn(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """In a tracked fight (the Fighter, then the sphinx), one backend-dice
    Turn holds a climb, the Fighter's end, the sphinx's own turn start and a
    second climb. The GameMaster takes Burst on both: SRD 5.2.1 gives its
    Reaction back at the start of its next turn, so the commit accepts both
    takes, both daily uses are spent, and its Reaction is stored as spent
    (the second take, in its own turn)."""
    from uuid import uuid4

    from afterworlds.models.dnd5e_state import InitiativeEntry, SubjectReference
    from afterworlds.services.dnd5e_state import coordination
    from tests.pipeline.orchestrator.test_m1_contributor_turns import _me
    from tests.pipeline.orchestrator.test_rage_turn import _edge

    rig, adjudication, sphinx, provider = turns._rig(  # noqa: SLF001
        session_factory, monkeypatch, ["take", "take"]
    )
    ref = SubjectReference(kind="creature", subject_id=sphinx.subject_id)
    with session_factory() as s:
        read = coordination.read(s, rig.story_id)
        order = (
            InitiativeEntry(subject=_me(rig), total=20),
            InitiativeEntry(subject=ref, total=10),
        )
        doc, start = coordination.start_encounter(
            read.document, order, encounter_id=uuid4()
        )
        doc, begin = coordination.apply_edge(
            doc, "begin", _me(rig), begun_this_turn=False
        )
        coordination.commit(s, read, doc, (start, begin), turn_id=uuid4(), now="t")
        s.commit()
    try:
        adjudication.rolls = [
            turns._named(sphinx),  # noqa: SLF001
            _edge("end_turn", _me(rig)),
            _edge("begin_turn", ref),
            turns._named(sphinx),  # noqa: SLF001
        ]
        delivered = rig.turn("I climb the wall, then the tower beside it.")
        assert (
            delivered.disposition is PipelineDisposition.DELIVERED
        ), delivered.pipeline_error_summary
        assert len(provider.asked) == 2
        assert turns._expended(session_factory, sphinx) == 2  # noqa: SLF001
        climbs = [
            r
            for r in turns._audits(session_factory, rig)  # noqa: SLF001
            if r.check_label == bursts.CLIMB["check_label"]
        ]
        assert len(climbs) == 2
        for row in climbs:
            assert turns._reaction_modifiers(row) == [2]  # noqa: SLF001
        with session_factory() as s:
            document = coordination.read(s, rig.story_id).document
        assert coordination.reaction_spent(document, ref)
    finally:
        rig.orch.close()
