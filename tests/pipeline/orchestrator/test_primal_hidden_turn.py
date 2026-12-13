"""CRD Issue 15d (#231), Owner ruling A: a hidden Primal Knowledge check on a
delivered Turn applies the player's stored standing preference.

The raging Barbarian 3 of ``test_rage_turn`` makes a hidden Survival check
whose ability the GameMaster names as Strength. The Turn is delivered without
asking anything; the check uses Strength only when the player opted into it
for Survival, and otherwise uses Survival's usual Wisdom. The Writer's view of
the roll names no skill, ability, total or preference.
"""

from __future__ import annotations

import json
from typing import Any
from uuid import uuid4

import pytest

from afterworlds.ingestion.mechanical.representation import Skill
from afterworlds.models.dnd5e_state import SubjectReference
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.services.dnd5e_state import coordination
from tests.pipeline.orchestrator import test_spatial_turn as spatial_rig
from tests.pipeline.orchestrator.test_rage_turn import _integrated, _Pass
from tests.pipeline.orchestrator.test_spatial_turn import _make_rig
from tests.pipeline.rpg.test_rage import RAGE, _check, _rage, selected_index
from tests.rpg_characters import srd_character


@pytest.mark.parametrize(
    ("opted", "ability", "dice"),
    [
        pytest.param((Skill.SURVIVAL,), "strength", "2d20kh1", id="opted-strength"),
        pytest.param(None, "wisdom", "1d20", id="unset-usual"),
    ],
)
def test_a_hidden_check_applies_the_standing_preference_on_a_delivered_turn(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    opted: tuple[Skill, ...] | None,
    ability: str,
    dice: str,
) -> None:
    state = _integrated().model_copy(update={"primal_strength_skills": opted})
    barbarian = srd_character(state, index=selected_index())
    monkeypatch.setattr(spatial_rig, "srd_character", lambda: barbarian)
    adjudication = _Pass(
        session_factory,
        [
            p.model_dump(mode="json", exclude_none=True)
            for p in (_rage(), _check("survival", "strength", hidden=True))
        ],
    )
    rig = _make_rig(session_factory, adjudication=adjudication)
    me = SubjectReference(kind="character", subject_id=rig.sheet.sheet_id)
    with session_factory() as s:
        read = coordination.read(s, rig.story_id)
        doc, begin = coordination.apply_edge(
            read.document, "begin", me, begun_this_turn=False
        )
        coordination.commit(s, read, doc, (begin,), turn_id=uuid4(), now="t")
        s.commit()
    try:
        result = rig.turn("I rage and quietly read the tracks.")
    finally:
        rig.orch.close()
    # Delivered: no pause, decision or pending roll stood between the player
    # and the narration.
    assert (
        result.disposition is PipelineDisposition.DELIVERED
    ), result.pipeline_error_summary
    assert result.pending_roll_redirect_message is None
    adj = result.rpg_adjudication_result
    assert adj is not None
    _, check = adj.proposals
    provenance = json.loads(check.modifiers_json)
    assert (provenance["skill"], provenance["ability"]) == ("survival", ability)
    assert provenance["ability_chosen_by"] == "standing_preference"
    assert (f"{RAGE}/strength_advantage" in provenance["advantage_sources"]) is (
        ability == "strength"
    )
    assert adjudication.dice is not None
    assert [c.args[0] for c in adjudication.dice.roll.call_args_list] == [dice]
    # The Writer sees that something was rolled, nothing of what.
    [views] = [c for name, c in rig.seen.writer if name == "rpg_adjudication"]
    hidden = json.loads(views)["views"][-1]
    assert hidden["check_label"] == ""
    assert hidden["total"] is None and hidden["outcome"] is None
    lowered = views.lower()
    assert "survival" not in lowered
    assert "standing_preference" not in lowered
