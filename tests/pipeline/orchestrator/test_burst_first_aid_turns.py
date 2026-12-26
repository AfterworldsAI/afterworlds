"""CRD Issue 15d (#231 M1): Burst of Ingenuity on first aid, on delivered
Turns (service-level cases: ``tests/pipeline/rpg/test_burst_turn_rolls.py``).

The acting Fighter gives first aid (``stabilize``) to a second character of
the story, Bram, at 0 Hit Points and dying. A Sphinx of Wonder stands by as a
bystander; the GameMaster states it within 30 feet. The story's dice are the
Sojourner's.

* The announce Turn pauses for the Fighter's d20 and names no sphinx.
* The reported face falls 2 short of DC 10. The delivering Turn, read by a
  fresh action-resolution service from the persisted ledger (the reload),
  asks the GameMaster once. A take makes Bram Stable and spends one use; a
  decline leaves Bram dying and spends nothing.
* Bram is read fresh from the store on every pass. The sphinx is found by
  template from the store. Certification runs on the real ``capability``
  pins, and nothing is repinned.
* An unstated range refuses before any die. A failed delivery rolls back the
  spend, the effect and the audit but keeps the committed answer. The retry,
  on a reloaded service, delivers it once without asking again.
"""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID

import pytest

from afterworlds.models.character_sheet import RpgCharacterSheetBase
from afterworlds.models.dnd5e_state import DeathState
from afterworlds.models.enums import RpgInteractionPhase
from afterworlds.persistence.crud.character_sheet import create_rpg_base_sheet
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import burst, capability
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import Operation
from afterworlds.pipeline.rpg.dice import SystemRandomDiceService
from afterworlds.pipeline.rpg.roll_evidence import RollEvidenceState
from afterworlds.pipeline.rpg.sequence import ActionResolutionService
from afterworlds.services.dnd5e_state import store as state_store
from tests.pipeline.orchestrator import test_gamemaster_resume_turn as gm
from tests.pipeline.orchestrator import test_reaction_choice_turns as turns
from tests.pipeline.orchestrator import test_spatial_turn as spatial
from tests.pipeline.orchestrator.test_retaliation_turn import _views
from tests.pipeline.rpg.test_ac1_contributor_comparison import _character
from tests.pipeline.rpg.test_rage import _with_state

_DISCLOSING = ("sphinx", "burst", "ingenuity", "wonder")
_DC = 10


class _Aiding(gm._Asking):  # noqa: SLF001
    """The real pass and advancement surface. A named character is read
    fresh from the store on the selected index, so the Turn sees Bram's
    committed state. Production's ``_make_rpg_subject_loader`` resolves the
    package from the database, which this rig does not seed (a published
    release, as ``tests/ingestion/mechanical``)."""

    def _subject(self, story: UUID, ref: Any) -> Any:
        if ref.kind == "creature":
            return super()._subject(story, ref)
        from afterworlds.services.dnd5e_state.turn import TurnCharacter
        from tests.pipeline.rpg.test_rage import selected_index

        with self._factory() as s:
            stored = state_store.get_character(s, ref.subject_id)
        assert stored is not None and stored.story_id == story
        return TurnCharacter(stored, (), (), selected_index())


def _aid_rig(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, answers: list[Any]
) -> tuple[Any, Any, Any, Any, Any, Any]:
    """``gm._rig`` (the acting Fighter, the stored sphinx, player dice and the
    GameMaster's provider) with Bram stored beside them, dying."""
    rig, adjudication, sphinx, _, master = gm._rig(  # noqa: SLF001
        session_factory, monkeypatch, answers
    )
    adjudication.__class__ = _Aiding
    bram = _with_state(
        _character(
            {
                "cls": "classes.fighter",
                "level": 1,
                "hp": 0,
                "conditions": ["unconscious"],
            }
        ),
        death_state=DeathState(successes=0, failures=1, stable=False, dead=False),
    )
    with session_factory() as s:
        create_rpg_base_sheet(
            s,
            RpgCharacterSheetBase(
                sheet_id=bram.sheet_id,
                story_id=rig.story_id,
                character_name="Bram",
                created_at=spatial.NOW,
                updated_at=spatial.NOW,
            ),
        )
        state_store.create_character_state(
            s, bram.sheet_id, bram.stored.state, bram.stored.binding, now="t"
        )
        s.commit()
    return rig, adjudication, sphinx, _reloaded(rig, adjudication), master, bram


def _reloaded(rig: Any, adjudication: Any) -> ActionResolutionService:
    """A fresh action-resolution service over the same store: what a process
    restart reads, the persisted ledger alone."""
    orch = rig.orch
    sequences = ActionResolutionService(
        adjudication,
        D20RulesSystemAdapter(),
        SystemRandomDiceService(),
        rig.session_factory,
        lambda story: (orch._rpg_session_resolver(story), rig.sheet),  # noqa: SLF001
    )
    orch._rpg_sequence_service = sequences  # noqa: SLF001
    return sequences


def _first_aid(bram: Any, sphinx: Any | None) -> dict[str, Any]:
    aid: dict[str, Any] = {
        "check_label": "First aid",
        "subsystem_tag": "help",
        "visibility": "shown",
        "operation": "stabilize",
        "subject": {"kind": "character", "subject_id": str(bram.sheet_id)},
    }
    if sphinx is not None:
        aid["auras_in_range"] = [
            {"kind": "creature", "subject_id": str(sphinx.subject_id)}
        ]
    return aid


def _begin(rig: Any) -> dict[str, Any]:
    return {
        "check_label": "Turn",
        "subsystem_tag": "turn",
        "visibility": "shown",
        "operation": "begin_turn",
        "subject": {"kind": "character", "subject_id": str(rig.sheet.sheet_id)},
    }


def _bram(session_factory: Any, bram: Any) -> Any:
    with session_factory() as s:
        stored = state_store.get_character(s, bram.sheet_id)
    assert stored is not None
    return stored


def _announce(rig: Any, adjudication: Any, sequences: Any, aid: dict[str, Any]) -> Any:
    """The announce Turn, then a face 2 short of the DC; returns the ready
    sequence. Nothing names the sphinx, and no provider is called yet. First
    aid takes the Fighter's Action, so their turn begins first."""
    adjudication.rolls = [_begin(rig), aid]
    announced = rig.turn("I kneel by Bram and bind his wounds.")
    assert (
        announced.disposition is PipelineDisposition.DELIVERED
    ), announced.pipeline_error_summary
    view = sequences.current(rig.story_id)
    assert view is not None and view.pending_roll is not None
    shown = view.model_dump_json().lower()
    assert all(word not in shown for word in _DISCLOSING), shown
    face = _DC - 2 - view.pending_roll.visible_modifier_total
    assert 1 < face < 20, face  # not a natural 1 or 20
    return face, gm._report(sequences, rig, face=face)  # noqa: SLF001


def test_first_aid_runs_on_the_real_certification() -> None:
    """No fixture: the recorded ``capability`` pins themselves certify the
    route (the tests below run on them too)."""
    from tests.pipeline.rpg.test_burst_turn_rolls import NEEDED, repinned

    assert NEEDED <= capability._ANSWERING_OPERATIONS  # noqa: SLF001
    assert Operation.STABILIZE in capability._ANSWERING_OPERATIONS  # noqa: SLF001
    for op, pin in repinned().items():
        assert capability.MANIFEST[op].fingerprint == pin, op


@pytest.mark.parametrize(("answer", "spent"), [("take", 1), ("decline", 0)])
def test_burst_decides_first_aid_on_a_reloaded_delivering_turn(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, answer: str, spent: int
) -> None:
    rig, adjudication, sphinx, sequences, master, bram = _aid_rig(
        session_factory, monkeypatch, [answer]
    )
    try:
        face, ready = _announce(rig, adjudication, sequences, _first_aid(bram, sphinx))
        assert master.asked == []  # the advance calls no provider
        assert ready.interaction_phase is RpgInteractionPhase.READY_FOR_NARRATION
        assert turns._expended(session_factory, sphinx) == 0  # noqa: SLF001
        assert _bram(session_factory, bram).state.death_state.stable is False

        _reloaded(rig, adjudication)
        resumed = turns._resume(rig, ready)  # noqa: SLF001
        assert (
            resumed.disposition is PipelineDisposition.DELIVERED
        ), resumed.pipeline_error_summary
        [asked] = master.asked
        question = json.loads(asked.rendered_blocks[-1].text.split("\n")[1])[0]
        assert question["reaction"] == burst.ENTRY
        assert question["roll"]["d20"] == [face]

        # The +2 decides it: Stable on a take, still dying on a decline.
        after = _bram(session_factory, bram).state
        assert after.death_state is not None
        assert after.death_state.stable is bool(spent)
        assert after.hit_points is not None and after.hit_points.current == 0
        assert turns._expended(session_factory, sphinx) == spent  # noqa: SLF001
        rows = turns._audits(session_factory, rig)  # noqa: SLF001
        [row] = [r for r in rows if r.expression.startswith("1d20")]
        others = [(r.expression, r.check_label, r.source) for r in rows if r is not row]
        # Stable rolls Bram's recovery interval. Its roller is Bram, not the
        # Sojourner's acting sheet, so it is backend dice even here.
        assert others == [("1d4", "Recovery interval", "ai")] * spent, others
        assert json.loads(row.raw_rolls_json) == [face]
        assert row.total == _DC - 2 + 2 * spent
        assert row.outcome == ("success" if spent else "failure")
        turns._explained(row, face)  # noqa: SLF001

        proofs = turns._evidence(session_factory, rig, resumed.turn_id)  # noqa: SLF001
        told = json.dumps([p.model_dump(mode="json") for p in proofs])
        assert str(sphinx.subject_id) not in told and burst.ENTRY not in told
        # The Fighter's d20, then (on a take) Bram's backend recovery die.
        assert [p.roller for p in proofs] == ["player"] + ["shown"] * spent, told
        proof = proofs[0]
        expected = (
            RollEvidenceState.INTENDED_HIDDEN if spent else RollEvidenceState.PUBLIC
        )
        assert proof.state is expected, proof
        written = json.dumps(_views(resumed)).lower()
        assert written != "[]" and str(sphinx.subject_id) not in written
        assert all(word not in written for word in _DISCLOSING), written

        # Delivered once: a replayed resume asks nothing and changes nothing.
        again = turns._resume(rig, ready)  # noqa: SLF001
        assert again.disposition is PipelineDisposition.PIPELINE_ERROR
        assert len(master.asked) == 1
        assert _bram(session_factory, bram).state == after
        assert turns._expended(session_factory, sphinx) == spent  # noqa: SLF001
        assert len(turns._audits(session_factory, rig)) == len(rows)  # noqa: SLF001
    finally:
        rig.orch.close()


def test_an_unstated_range_refuses_first_aid_before_any_die(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig, adjudication, sphinx, sequences, master, bram = _aid_rig(
        session_factory, monkeypatch, []
    )
    try:
        before = _bram(session_factory, bram)
        adjudication.rolls = [_begin(rig), _first_aid(bram, None)]
        refused = rig.turn("I kneel by Bram and bind his wounds.")
        assert refused.disposition is PipelineDisposition.PIPELINE_ERROR
        summary = (refused.pipeline_error_summary or "").lower()
        assert str(sphinx.subject_id) not in summary
        assert all(word not in summary for word in _DISCLOSING), summary
        assert sequences.current(rig.story_id) is None
        assert master.asked == []
        assert _bram(session_factory, bram) == before
        assert turns._expended(session_factory, sphinx) == 0  # noqa: SLF001
        assert turns._audits(session_factory, rig) == []  # noqa: SLF001
    finally:
        rig.orch.close()


def test_a_failed_delivery_rolls_the_take_back_then_delivers_once(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig, adjudication, sphinx, sequences, master, bram = _aid_rig(
        session_factory, monkeypatch, ["take"]
    )
    try:
        face, ready = _announce(rig, adjudication, sequences, _first_aid(bram, sphinx))
        before = _bram(session_factory, bram)
        real = spatial._Writer.write  # noqa: SLF001

        def fail(*_a: Any, **_k: Any) -> Any:
            raise RuntimeError("writer unavailable")

        monkeypatch.setattr(spatial._Writer, "write", fail)  # noqa: SLF001
        blocked = turns._resume(rig, ready)  # noqa: SLF001
        assert blocked.disposition is not PipelineDisposition.DELIVERED
        assert _bram(session_factory, bram) == before
        assert turns._expended(session_factory, sphinx) == 0  # noqa: SLF001
        assert turns._audits(session_factory, rig) == []  # noqa: SLF001
        assert len(master.asked) == 1
        assert len(gm._decisions(session_factory, rig)) == 1  # noqa: SLF001

        monkeypatch.setattr(spatial._Writer, "write", real)  # noqa: SLF001
        _reloaded(rig, adjudication)
        delivered = turns._resume(rig, ready)  # noqa: SLF001
        assert (
            delivered.disposition is PipelineDisposition.DELIVERED
        ), delivered.pipeline_error_summary
        after = _bram(session_factory, bram).state.death_state
        assert after is not None and after.stable
        # One use and one Reaction, however many times the GameMaster was asked.
        assert turns._expended(session_factory, sphinx) == 1  # noqa: SLF001
        rows = turns._audits(session_factory, rig)  # noqa: SLF001
        assert sorted(r.expression[:4] for r in rows) == ["1d20", "1d4"], rows
        [row] = [r for r in rows if r.expression.startswith("1d20")]
        assert json.loads(row.raw_rolls_json) == [face] and row.outcome == "success"
        # The answer was committed before narration: never asked again.
        assert len(master.asked) == 1
    finally:
        rig.orch.close()
