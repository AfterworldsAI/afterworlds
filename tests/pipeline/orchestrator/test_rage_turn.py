"""CRD Issue 15d (#231): Rage and a Primal Knowledge check on a delivered Turn.

The orchestrator runs the real adjudication pass (provider stubbed) for a
Barbarian 3 whose turn the GameMaster began outside initiative. The Turn
enters Rage and makes an Intimidation check as a Strength check; it is
delivered, and the persisted sheet and coordination show the Rage, the spent
use and the Bonus Action. Isolated like ``tests/pipeline/rpg/test_rage.py``:
C17's typed facts injected in memory and the pending clauses patched. This
rig wires no action-resolution sequence, so the GameMaster's proposed ability
stands; the player's choice through a sequence is proved in that module.
"""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from afterworlds.ingestion.mechanical.representation import Skill
from afterworlds.models.dnd5e_state import HitPoints, SubjectReference
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import advancement, rage, sheet_legality
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
from afterworlds.services.dnd5e_state import coordination
from afterworlds.services.dnd5e_state import store as state_store
from tests.pipeline.orchestrator import test_spatial_turn as spatial_rig
from tests.pipeline.orchestrator.test_spatial_turn import _make_rig
from tests.pipeline.rpg.test_adjudication_service import _FakeProvider
from tests.pipeline.rpg.test_rage import PENDING, RAGE, _check, _rage, c17_index
from tests.rpg_characters import srd_character
from tests.services.dnd5e_state.builders import real_index


class _Pass:
    """The real adjudication pass over the stored coordination."""

    def __init__(self, factory: Any, rolls: list[dict[str, Any]]) -> None:
        self._factory, self.rolls = factory, rolls
        self.dice: MagicMock | None = None

    def is_adjudicable(self, sheet: object) -> bool:
        return True

    def _coordination(self, story_id: Any) -> Any:
        with self._factory() as s:
            return coordination.read(s, story_id)

    def adjudicate(self, ctx: Any, state: Any, sheet: Any, dice: Any, **kw: Any) -> Any:
        self.dice = MagicMock(wraps=dice)
        service = RpgAdjudicationPassService(
            adapter=D20RulesSystemAdapter(),
            subject_loader=lambda _story, _ref: sheet,
            coordination_loader=self._coordination,
            bounded_loader=lambda _story, _ref: [],
            aura_loader=lambda _story: [],
        )
        kw["provider"] = _FakeProvider(self.rolls)
        return service.adjudicate(ctx, state, sheet, self.dice, **kw)


def _integrated() -> Any:
    """A Human Barbarian 2 gaining level 3 on the level-up path: Path of the
    Berserker, and Survival for Primal Knowledge's skill."""
    from tests.services.dnd5e_state.test_primal_knowledge_exchange import (
        BARBARIAN,
        BERSERKER,
        PRIMAL,
        human_barbarian,
        key,
    )
    from tests.services.dnd5e_state.test_sheet_revision import FIXED

    index = real_index()
    second = human_barbarian(
        skilled=(Skill.ANIMAL_HANDLING, Skill.NATURE, Skill.INSIGHT)
    )
    picks = advancement.LevelPicks(
        subclass=BERSERKER, primal_knowledge=key(Skill.SURVIVAL, PRIMAL)
    )
    assert advancement.gain_refusal(index, second, BARBARIAN) is None
    third = advancement.gained_state(index, second, BARBARIAN, FIXED, (), picks)
    maximum, _ = sheet_legality.stated_maximum(index, third)
    assert maximum is not None
    return third.model_copy(
        update={"hit_points": HitPoints(current=maximum, maximum=maximum, temporary=0)}
    )


def test_rage_and_a_strength_option_check_on_a_delivered_turn(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(rage, "pending_terms", lambda _index: PENDING)
    state = _integrated()
    assert state.classes is not None
    assert [(c.level, c.subclass_record_key) for c in state.classes] == [
        (3, "classes.barbarian.path_of_the_berserker")
    ]
    [before] = [c for c in state.usage_counters or () if c.entitlement_key == "rages"]
    barbarian = srd_character(state, index=c17_index())
    monkeypatch.setattr(spatial_rig, "srd_character", lambda: barbarian)
    adjudication = _Pass(
        session_factory,
        [
            p.model_dump(mode="json", exclude_none=True)
            for p in (_rage(), _check("survival", "strength"))
        ],
    )
    rig = _make_rig(session_factory, adjudication=adjudication)
    me = SubjectReference(kind="character", subject_id=rig.sheet.sheet_id)
    # Outside initiative, the GameMaster began the character's turn.
    with session_factory() as s:
        read = coordination.read(s, rig.story_id)
        doc, begin = coordination.apply_edge(
            read.document, "begin", me, begun_this_turn=False
        )
        coordination.commit(s, read, doc, (begin,), turn_id=uuid4(), now="t")
        s.commit()
    try:
        result = rig.turn("I let the fury take me and glare the guard down.")
    finally:
        rig.orch.close()
    assert (
        result.disposition is PipelineDisposition.DELIVERED
    ), result.pipeline_error_summary
    adj = result.rpg_adjudication_result
    assert adj is not None
    entered, check = adj.proposals
    uses = json.loads(entered.modifiers_json)["uses"]
    assert (uses["expended_before"], uses["expended_after"]) == (
        before.expended,
        before.expended + 1,
    )
    provenance = json.loads(check.modifiers_json)
    assert provenance["ability"] == "strength"
    assert provenance["skill"] == "survival"
    # Survival's training is Primal Knowledge's own grant, at Barbarian 3.
    assert provenance["breakdown"]["proficiency_bonus"] == 2
    assert f"source:{rage.PRIMAL_KNOWLEDGE}" in provenance["authorities"]
    assert provenance["ability_chosen_by"] == "gamemaster"
    assert f"{RAGE}/strength_advantage" in provenance["advantage_sources"]
    assert adjudication.dice is not None
    adjudication.dice.roll.assert_called_once_with("2d20kh1")
    with session_factory() as s:
        stored = state_store.get_character(s, rig.sheet.sheet_id)
        document = coordination.read(s, rig.story_id).document
    assert stored is not None
    [effect] = stored.state.active_effects or ()
    assert (effect.source.record_key, effect.source.component_key) == (RAGE, "rage")
    assert effect.ends is not None and effect.ends.turn is not None
    assert document.active is not None
    assert effect.ends.turn.created_in_turn == document.active.instance
    [counter] = [
        c for c in stored.state.usage_counters or () if c.entitlement_key == "rages"
    ]
    assert (counter.expended, counter.maximum) == (before.expended + 1, 3)
    assert [u.key for u in document.uses if u.subject == me] == [
        "play.actions/one_bonus_action"
    ]
