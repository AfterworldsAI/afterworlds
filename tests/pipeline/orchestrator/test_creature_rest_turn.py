"""CRD Issue 15d (#231): a creature's rest on delivered Turns.

The GameMaster names the resting creature in each rest step's ``subject``.
The real adjudication pass reads the Vrock from the store each Turn, as the
service's subject reader does, and the orchestrator writes the rest's
effects to the Vrock's own row; the character's sheet is untouched.
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any
from uuid import UUID

import pytest

from afterworlds.models.rpg import SubjectRef
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.services.dnd5e_state import store as state_store
from afterworlds.services.dnd5e_state.turn import TurnCreature
from tests.pipeline.orchestrator.test_creature_move_turn import _Pass
from tests.pipeline.orchestrator.test_rage_turn import _SLEPT, HOUR, _rest
from tests.pipeline.orchestrator.test_spatial_turn import _make_rig
from tests.pipeline.rpg.test_rest_creature import VROCK, _counter, _vrock


class _Stored(_Pass):
    """The pass, reading the Vrock from the store on every Turn."""

    def _subject(self, _story: UUID, ref: SubjectRef) -> Any:
        if ref.kind != "creature":
            return self.sheet
        with self._factory() as s:
            stored = state_store.get_creature(s, ref.subject_id)
        assert stored is not None
        return dataclasses.replace(self.goblin, stored=stored)


def _who(vrock: TurnCreature) -> dict[str, Any]:
    return {"subject": {"kind": "creature", "subject_id": str(vrock.subject_id)}}


def test_a_vrocks_rests_on_delivered_turns_give_back_its_uses(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    vrock = _vrock("Spores", "Stunning Screech")
    adjudication = _Stored(session_factory, vrock)
    rig = _make_rig(session_factory, adjudication=adjudication)
    try:
        with monkeypatch.context() as m, session_factory() as s:
            m.setattr(state_store, "uuid4", lambda: vrock.subject_id)
            state_store.create_creature(
                s,
                rig.story_id,
                "Skreel",
                vrock.stored.state,
                rig.sheet.stored.binding,
                now="t",
            )
            s.commit()

        def stored() -> Any:
            with session_factory() as s:
                found = state_store.get_creature(s, vrock.subject_id)
                sheet = state_store.get_character(s, rig.sheet.sheet_id)
            assert found is not None and sheet is not None
            return found.state, sheet.revision

        def turn(*proposals: dict[str, Any]) -> Any:
            adjudication.rolls = list(proposals)
            result = rig.turn("Skreel settles on the ridge.")
            assert (
                result.disposition is PipelineDisposition.DELIVERED
            ), result.pipeline_error_summary
            return result.rpg_adjudication_result

        def spent(state: Any) -> dict[str, int]:
            return {
                c.counter_id.rsplit("/", 1)[-1]: c.expended
                for c in state.usage_counters
            }

        _, sheet_revision = stored()
        # A Short Rest over two Turns: the Recharge entry back, not the 1/Day.
        turn(_rest("start", rest="short", **_who(vrock)))
        state, _ = stored()
        assert state.rest_anchors.episode.segment == "rest-1.1"
        short = _rest(
            "finish",
            "rest-1.1",
            HOUR,
            hit_point_dice="decline",
            rest_activity={"beyond_light_activity": False},
            **_who(vrock),
        )
        turn(short)
        state, _ = stored()
        assert spent(state) == {"Spores": 0, "Stunning Screech": 1}
        assert state.rest_anchors.last_short_rest_marker == "rest-1"
        # The same finish again: no rest in progress, nothing given twice.
        adjudication.rolls = [short]
        rig_result = rig.turn("Again.")
        assert rig_result.disposition is PipelineDisposition.PIPELINE_ERROR
        assert "no rest in progress" in str(rig_result.pipeline_error_summary)

        # A Long Rest in one Turn: the daily use back and Hit Points whole.
        result = turn(
            _rest("start", rest="long", **_who(vrock)),
            _rest("finish", "rest-2.1", 8 * HOUR, rest_activity=_SLEPT, **_who(vrock)),
        )
        state, revision = stored()
        assert spent(state) == {"Spores": 0, "Stunning Screech": 0}
        assert state.hit_points.current == state.hit_points.maximum == 104
        assert state.rest_anchors.last_long_rest_marker == "rest-2"
        assert revision == sheet_revision  # the character's sheet is untouched
        finished = json.loads(result.proposals[-1].modifiers_json)
        assert finished["subject"]["subject_id"] == str(vrock.subject_id)
        assert finished["uses"] == [
            {
                "counter": _counter(VROCK, "Stunning Screech").counter_id,
                "expended_before": 1,
                "expended_after": 0,
            }
        ]
    finally:
        rig.orch.close()
