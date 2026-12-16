"""CRD Issue 15d (#231 M1), C24: Orc Relentless Endurance through the
delivered Turn (the mill's pit: a 10-ft fall, 1d6 shows 6, onto an Orc at 4
Hit Points).

Authority: the recorded, selected C24 (``test_relentless_endurance_c24.c24``
asserts the trait's recorded facts), read by the falls rig
(``test_falls_c24_turn._rig``). A fall is shown, so the question pauses the
fall as an action-resolution sequence, answered and resumed as Relentless
Rage's is; reload, a stale answer and a replayed resume are checked.
"""

from __future__ import annotations

from typing import Any

import pytest

from afterworlds.models.enums import RpgInteractionPhase
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import orc
from afterworlds.pipeline.rpg.models import ActionResolutionError
from tests.pipeline.orchestrator import test_falls_c24_turn as falls_turn
from tests.pipeline.orchestrator import test_spatial_turn as spatial
from tests.pipeline.orchestrator.test_falls_c24_turn import (
    _answer,
    _ask,
    _hp,
    _prone,
    _resume,
    _rig,
    _stored,
    rolled,  # noqa: F401 - the backend-dice fixture
)
from tests.pipeline.rpg.test_relentless_endurance_c24 import _orc, _used, c24


@pytest.fixture(autouse=True)
def _c24_orc(monkeypatch: pytest.MonkeyPatch) -> None:
    """The falls rig reads its characters under the C24 Orc index."""
    monkeypatch.setattr(falls_turn, "c24_index", c24)


def test_the_fall_asks_and_used_it_lands_at_1_hit_point_once(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    rolled: list[str],  # noqa: F811
) -> None:
    for rig, sequences in _rig(session_factory, monkeypatch, _orc(4)):
        revision = _stored(rig).stored.revision
        asked = _ask(rig, sequences)
        # Nothing of the fall lands before the answer.
        assert _stored(rig).stored.revision == revision
        assert spatial._audit_rows(rig) == []
        assert "Relentless Endurance" in asked.pending_decision.prompt
        ready = _answer(sequences, asked, orc.USE)
        assert ready.interaction_phase is RpgInteractionPhase.READY_FOR_NARRATION
        with pytest.raises(ActionResolutionError):  # a stale resubmission
            _answer(sequences, asked, orc.USE)
        delivered = _resume(rig, ready.sequence_id)
        assert (
            delivered.disposition is PipelineDisposition.DELIVERED
        ), delivered.pipeline_error_summary
        # Reloaded: 1 Hit Point, the use spent, Prone (it took damage).
        after = _stored(rig)
        assert _hp(after) == 1 and _used(after) == 1 and _prone(after)
        [row] = spatial._audit_rows(rig)
        assert row.check_label == "Falling 10 ft"
        assert row.turn_id == str(delivered.turn_id)
        assert rolled == ["1d6"]  # the fall's die, never drawn again
        [handed] = [c for n, c in rig.seen.writer if n == "rpg_adjudication"]
        assert "Relentless Endurance" in handed and "Unconscious" not in handed
        again = _resume(rig, ready.sequence_id)
        assert again.disposition is PipelineDisposition.PIPELINE_ERROR
        assert _stored(rig).stored.revision == after.stored.revision


def test_declined_through_the_turn_it_drops_to_0_and_keeps_the_use(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    rolled: list[str],  # noqa: F811
) -> None:
    for rig, sequences in _rig(session_factory, monkeypatch, _orc(4)):
        ready = _answer(sequences, _ask(rig, sequences), orc.DROP)
        delivered = _resume(rig, ready.sequence_id)
        assert delivered.disposition is PipelineDisposition.DELIVERED
        after = _stored(rig)
        assert _hp(after) == 0 and _used(after) == 0


def test_spent_the_turn_asks_nothing_and_the_drop_is_delivered(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    rolled: list[str],  # noqa: F811
) -> None:
    for rig, sequences in _rig(session_factory, monkeypatch, _orc(4, expended=1)):
        result = rig.turn("I walk over to the mill door.")
        assert (
            result.disposition is PipelineDisposition.DELIVERED
        ), result.pipeline_error_summary
        assert sequences.current(rig.story_id) is None
        assert _hp(_stored(rig)) == 0
