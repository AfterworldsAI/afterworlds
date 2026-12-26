"""CRD Issue 15d (#231 M1): Burst of Ingenuity on delivered Turns for the
``initiative`` operation and a turn start's death save
(:mod:`afterworlds.pipeline.rpg.burst`; service-level cases in
``tests/pipeline/rpg/test_burst_turn_rolls.py``).

The GameMaster's Sphinx of Wonder is stored in the story, found by the
production template reader, and its Burst is its own recorded C27 fact.

* **Initiative, backend dice.** The GameMaster is asked in the same
  adjudication; a take adds 2 to the delivered total and spends one use.
* **The Fighter's own death save, player-rolled.** The announce Turn pauses
  for the Fighter's d20. Submitting it calls no provider; the delivering
  Turn (a fresh read of the ledger) asks the GameMaster once and applies the
  answer. An 8 succeeds with the take and fails with the decline, from the
  store; the audited total is the face plus its stated modifiers. A second
  resume changes nothing, and no player surface names the sphinx.

These routes execute once the capability change (the integration session's)
certifies them; the ``certified`` fixture applies it as that change does.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from afterworlds.models.dnd5e_state import DeathState
from afterworlds.models.enums import DiceHandling
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import burst
from afterworlds.services.dnd5e_state import store as state_store
from tests.pipeline.orchestrator import test_burst_of_ingenuity_turn as bursts
from tests.pipeline.orchestrator import test_gamemaster_resume_turn as gm
from tests.pipeline.orchestrator import test_reaction_choice_turns as turns
from tests.pipeline.orchestrator.test_m1_contributor_turns import _story
from tests.pipeline.rpg.test_ac1_contributor_comparison import _creature
from tests.pipeline.rpg.test_burst_turn_rolls import certified  # noqa: F401

_COUNTER = f"{burst.SPHINX_OF_WONDER}/{burst.ENTRY}"
_DISCLOSING = ("sphinx", "burst", "ingenuity", "wonder")


def _stated(proposal: dict[str, Any], sphinx: Any) -> dict[str, Any]:
    return {
        **proposal,
        "auras_in_range": [{"kind": "creature", "subject_id": str(sphinx.subject_id)}],
    }


INITIATIVE: dict[str, Any] = {
    "check_label": "Initiative",
    "subsystem_tag": "check",
    "visibility": "shown",
    "operation": "initiative",
}


@pytest.mark.usefixtures("certified")
@pytest.mark.parametrize(("answer", "spent"), [("take", 1), ("decline", 0)])
def test_the_gamemaster_answers_burst_on_a_delivered_initiative(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, answer: str, spent: int
) -> None:
    rig, adjudication, sphinx, provider = turns._rig(  # noqa: SLF001
        session_factory, monkeypatch, [answer]
    )
    try:
        adjudication.rolls = [_stated(INITIATIVE, sphinx)]
        delivered = rig.turn("I ready myself as the doors open.")
        assert (
            delivered.disposition is PipelineDisposition.DELIVERED
        ), delivered.pipeline_error_summary
        assert bursts._d20s(adjudication) == ["1d20"]  # noqa: SLF001
        [asked] = provider.asked
        question = json.loads(asked.rendered_blocks[-1].text.split("\n")[1])[0]
        assert question["reaction"] == burst.ENTRY
        assert turns._expended(session_factory, sphinx) == spent  # noqa: SLF001
        [row] = turns._audits(session_factory, rig)  # noqa: SLF001
        face = question["roll"]["d20"][0]
        assert row.total == question["roll"]["total"] + 2 * spent
        turns._explained(row, face)  # noqa: SLF001
    finally:
        rig.orch.close()


def _dying_rig(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    answers: list[str],
    successes: int = 0,
) -> tuple[Any, Any, Any, Any, Any]:
    """A Fighter at 0 Hit Points and Unconscious with *successes* recorded,
    the story's dice theirs, the GameMaster's sphinx stored beside them:
    ``gm._rig`` with a dying sheet."""
    from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
    from afterworlds.pipeline.rpg.dice import SystemRandomDiceService
    from afterworlds.pipeline.rpg.sequence import ActionResolutionService
    from tests.pipeline.orchestrator import test_m1_contributor_turns as m1
    from tests.pipeline.rpg.test_rage import _with_state

    built = m1._character  # noqa: SLF001
    death = DeathState(successes=successes, failures=0, stable=False, dead=False)
    monkeypatch.setattr(
        m1, "_character", lambda spec: _with_state(built(spec), death_state=death)
    )
    sphinx = _creature(
        {"creature": burst.SPHINX_OF_WONDER, "hp": 24, "spent": {_COUNTER: [0, 2]}}
    )
    spec = {
        "cls": "classes.fighter",
        "level": 1,
        "hp": 0,
        "conditions": ["unconscious"],
    }
    rig, adjudication, _ = _story(session_factory, monkeypatch, spec, sphinx)
    adjudication.__class__ = gm._Asking  # noqa: SLF001
    with monkeypatch.context() as m, session_factory() as s:
        m.setattr(state_store, "uuid4", lambda: sphinx.subject_id)
        state_store.create_creature(
            s,
            rig.story_id,
            "Quill",
            sphinx.stored.state,
            rig.sheet.stored.binding,
            now="t",
        )
        s.commit()
    orch = rig.orch
    by_story = orch._rpg_session_resolver  # noqa: SLF001

    def player(story: Any) -> Any:
        return by_story(story).model_copy(
            update={"dice_handling": DiceHandling.PLAYER_ROLLS}
        )

    orch._rpg_session_resolver = player  # noqa: SLF001
    with_sheet = orch._rpg_session_sheet_resolver  # noqa: SLF001
    if with_sheet is not None:
        orch._rpg_session_sheet_resolver = (  # noqa: SLF001
            lambda story: (player(story), with_sheet(story)[1])
        )
    master = gm._GameMaster(answers)  # noqa: SLF001
    adapter = orch._provider_resolver.resolve_for_turn(  # noqa: SLF001
        None, None
    ).adapter
    monkeypatch.setattr(
        type(adapter), "call", lambda _self, request: master.call(request)
    )

    def current(_story: Any) -> Any:
        from afterworlds.services.dnd5e_state.turn import TurnCharacter
        from tests.pipeline.rpg.test_rage import selected_index

        with session_factory() as s:
            stored = state_store.get_character(s, rig.sheet.sheet_id)
        assert stored is not None
        return player(_story), TurnCharacter(stored, (), (), selected_index())

    sequences = ActionResolutionService(
        adjudication,
        D20RulesSystemAdapter(),
        SystemRandomDiceService(),
        session_factory,
        current,
    )
    orch._rpg_sequence_service = sequences  # noqa: SLF001
    return rig, adjudication, sphinx, sequences, master


def _death_state(session_factory: Any, rig: Any) -> DeathState:
    with session_factory() as s:
        stored = state_store.get_character(s, rig.sheet.sheet_id)
    assert stored is not None and stored.state.death_state is not None
    return stored.state.death_state


@pytest.mark.usefixtures("certified")
@pytest.mark.parametrize(("answer", "spent"), [("take", 1), ("decline", 0)])
def test_the_delivering_turn_asks_burst_on_the_fighters_own_death_save(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, answer: str, spent: int
) -> None:
    from afterworlds.models.enums import RpgInteractionPhase
    from tests.pipeline.orchestrator.test_retaliation_turn import _views

    rig, adjudication, sphinx, sequences, master = _dying_rig(
        session_factory, monkeypatch, [answer]
    )
    try:
        me = {"kind": "character", "subject_id": str(rig.sheet.sheet_id)}
        begin = {
            "check_label": "Turn",
            "subsystem_tag": "turn",
            "visibility": "shown",
            "operation": "begin_turn",
            "subject": me,
        }
        adjudication.rolls = [_stated(begin, sphinx)]
        announced = rig.turn("I fight to stay alive.")
        assert (
            announced.disposition is PipelineDisposition.DELIVERED
        ), announced.pipeline_error_summary
        view = sequences.current(rig.story_id)
        assert view is not None and view.pending_roll is not None
        shown = view.model_dump_json().lower()
        assert str(sphinx.subject_id) not in shown
        assert all(word not in shown for word in _DISCLOSING)

        ready = gm._report(sequences, rig, face=8)  # noqa: SLF001
        assert master.asked == []  # the advance calls no provider
        assert ready.interaction_phase is RpgInteractionPhase.READY_FOR_NARRATION
        assert ready.pending_decision is None

        resumed = turns._resume(rig, ready)  # noqa: SLF001
        assert (
            resumed.disposition is PipelineDisposition.DELIVERED
        ), resumed.pipeline_error_summary
        [asked] = master.asked
        question = json.loads(asked.rendered_blocks[-1].text.split("\n")[1])[0]
        assert question["roll"]["d20"] == [8]
        after = _death_state(session_factory, rig)
        assert (after.successes, after.failures) == (spent, 1 - spent)
        assert turns._expended(session_factory, sphinx) == spent  # noqa: SLF001
        [row] = turns._audits(session_factory, rig)  # noqa: SLF001
        assert json.loads(row.raw_rolls_json) == [8]
        assert row.total == 8 + 2 * spent
        assert row.outcome == ("success" if spent else "failure")
        turns._explained(row, 8)  # noqa: SLF001
        # OOC: the GameMaster's take is never disclosed; the die is never
        # stated as the final total.
        from afterworlds.pipeline.rpg.roll_evidence import RollEvidenceState

        [proof] = turns._evidence(session_factory, rig, resumed.turn_id)  # noqa: SLF001
        told = proof.model_dump_json()
        assert str(sphinx.subject_id) not in told and burst.ENTRY not in told
        expected = (
            RollEvidenceState.INTENDED_HIDDEN if spent else RollEvidenceState.PUBLIC
        )
        assert proof.state is expected, proof
        # The Writer's view never names the holder, its trait or its take.
        written = json.dumps(_views(resumed)).lower()
        assert written != "[]" and str(sphinx.subject_id) not in written
        assert all(word not in written for word in _DISCLOSING), written

        # Delivered once: a replayed resume asks nothing and changes nothing.
        again = turns._resume(rig, ready)  # noqa: SLF001
        assert again.disposition is PipelineDisposition.PIPELINE_ERROR
        assert len(master.asked) == 1
        assert _death_state(session_factory, rig) == after
        assert turns._expended(session_factory, sphinx) == spent  # noqa: SLF001
    finally:
        rig.orch.close()


@pytest.mark.usefixtures("certified")
def test_a_take_on_the_delivering_turn_makes_the_third_success_stable(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Two successes recorded and a reported 8: only the GameMaster's take
    makes it the third, so the recovery interval is rolled after the answer,
    on the delivering Turn, and the Fighter is Stable from the store."""
    rig, adjudication, sphinx, sequences, master = _dying_rig(
        session_factory, monkeypatch, ["take"], successes=2
    )
    try:
        me = {"kind": "character", "subject_id": str(rig.sheet.sheet_id)}
        begin = {
            "check_label": "Turn",
            "subsystem_tag": "turn",
            "visibility": "shown",
            "operation": "begin_turn",
            "subject": me,
        }
        adjudication.rolls = [_stated(begin, sphinx)]
        announced = rig.turn("I fight to stay alive.")
        assert (
            announced.disposition is PipelineDisposition.DELIVERED
        ), announced.pipeline_error_summary
        ready = gm._report(sequences, rig, face=8)  # noqa: SLF001
        checkpoint = turns._resume(rig, ready)  # noqa: SLF001
        assert (
            checkpoint.disposition is PipelineDisposition.DELIVERED
        ), checkpoint.pipeline_error_summary
        # The take made the third success; the recovery die is the
        # Sojourner's too, so the delivering Turn checkpoints (15b-50) and
        # pauses for it, with nothing applied yet.
        assert len(master.asked) == 1
        assert _death_state(session_factory, rig).successes == 2
        view = sequences.current(rig.story_id)
        assert view is not None and view.pending_roll is not None
        [term] = view.pending_roll.terms
        assert (term.count, term.sides) == (1, 4)
        resumed = turns._resume(  # noqa: SLF001
            rig, gm._report(sequences, rig, face=3)  # noqa: SLF001
        )
        assert (
            resumed.disposition is PipelineDisposition.DELIVERED
        ), resumed.pipeline_error_summary
        assert len(master.asked) == 1
        after = _death_state(session_factory, rig)
        assert after.stable and after.stable_recovery is not None
        assert (after.successes, after.failures) == (0, 0)
        assert turns._expended(session_factory, sphinx) == 1  # noqa: SLF001
    finally:
        rig.orch.close()
