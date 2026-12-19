"""Paladin auras and Mindless Rage on delivered Turns — CRD Issue 15d (#231)
M1, on recorded C25 (selected in the worktree; nothing published).

The Sprite's Enchanting Bow, which failed the Turn closed under C24 (the
retired ``test_m1_contributor_turns`` no-save-charm cases), plays through the
orchestrator and the real pass: the hit rolls, the damage lands, and no
Charmed is recorded (the holder is immune). C24's refusals stay shown on the
superseded index in ``tests/pipeline/rpg/test_auras.py``.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import ConditionKind
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.services.dnd5e_state.turn import TurnCharacter
from tests.pipeline.orchestrator import test_m1_contributor_turns as m1
from tests.pipeline.orchestrator import test_spatial_turn as spatial
from tests.pipeline.orchestrator.test_rage_turn import _edge
from tests.pipeline.orchestrator.test_relentless_fall_turn import _stored
from tests.pipeline.rpg.test_auras import C25
from tests.pipeline.rpg.test_weapon_attacks import _creature


class _C25Pass(m1._Pass):
    """The real pass on the store's binding (recorded C25), each result
    kept."""

    returned: list[Any] = []

    def _held(self, sheet: TurnCharacter) -> TurnCharacter:
        held = super()._held(sheet)
        assert held.index is not None and held.index.binding == C25.binding
        return held

    def adjudicate(self, ctx: Any, state: Any, sheet: Any, dice: Any, **kw: Any) -> Any:
        found = super().adjudicate(ctx, state, sheet, dice, **kw)
        self.returned = [*self.returned, found]
        return found


@pytest.mark.parametrize(
    "spec",
    [
        pytest.param(
            {
                "cls": "classes.paladin",
                "level": 7,
                "sub": "classes.paladin.oath_of_devotion",
                "species": "human",
            },
            id="aura-of-devotion",
        ),
        pytest.param(
            {
                "cls": "classes.barbarian",
                "level": 6,
                "sub": "classes.barbarian.path_of_the_berserker",
                "species": "human",
                "raging": True,
            },
            id="mindless-rage",
        ),
    ],
)
def test_an_immune_holder_is_hit_and_not_charmed(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, spec: dict[str, Any]
) -> None:
    m1._faces(monkeypatch, {"d20": 15, "d4": 1, "d6": 1, "d8": 1})
    sprite = _creature("monsters.sprite.sprite", hp=10)
    monkeypatch.setattr(m1, "_Pass", _C25Pass)
    rig, adjudication, _ = m1._story(session_factory, monkeypatch, spec, sprite)
    try:
        assert isinstance(adjudication, _C25Pass)
        before = _stored(rig).stored.state
        foe = m1._foe(sprite)
        bow = m1._enchanting_bow(sprite, rig.sheet)
        adjudication.rolls = [_edge("begin_turn", foe), bow, _edge("end_turn", foe)]
        result = rig.turn("I hold my ground.")
        assert (
            result.disposition is PipelineDisposition.DELIVERED
        ), result.pipeline_error_summary
        assert adjudication.raised == []
        assert adjudication.dice is not None
        assert adjudication.dice.roll.call_args_list != []
        after = _stored(rig).stored.state
        assert ConditionKind.CHARMED not in {
            c.condition for c in after.conditions or ()
        }
        # It was hit: the damage is audited (a raging Barbarian's Resistance
        # may halve the Sprite's 1 Piercing to 0).
        hits = [
            json.loads(r.modifiers_json)["damage"]
            for r in spatial._audit_rows(rig)
            if json.loads(r.modifiers_json).get("damage")
        ]
        assert hits, [r.modifiers_json for r in spatial._audit_rows(rig)]
        assert before.hit_points is not None and after.hit_points is not None
        assert after.hit_points.current == before.hit_points.current - sum(
            h["taken"] for hit in hits for h in hit
        )
    finally:
        rig.orch.close()


def test_a_paladin_6_saves_against_a_breath_with_its_aura(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Its own Aura of Protection through the orchestrator: a wyrmling's
    breath forces the Paladin's save, and the real pass's record carries its
    Charisma modifier with the feature's authority. (Recorded C24 refuses
    this save before any die: ``test_save_contributor_discovery``.) This rig
    never stores the dragon, so committing its breath's recharge fails
    afterwards: the rig's limit (as ``test_m1_contributor_turns``' Paladin 6
    control), not the aura's; the pass itself raised nothing."""
    from tests.pipeline.rpg.test_creature_effects import _breath, _wyrmling

    m1._faces(monkeypatch, {"d20": 10, "d6": 1, "d8": 1, "d10": 1})
    dragon = _wyrmling()
    spec = {"cls": "classes.paladin", "level": 6, "species": "human"}
    monkeypatch.setattr(m1, "_Pass", _C25Pass)
    rig, adjudication, _ = m1._story(session_factory, monkeypatch, spec, dragon)
    try:
        foe = m1._foe(dragon)
        breath = m1._json(_breath(dragon, rig.sheet))
        adjudication.rolls = [_edge("begin_turn", foe), breath, _edge("end_turn", foe)]
        result = rig.turn("I brace.")
        assert adjudication.raised == [], result.pipeline_error_summary
        assert isinstance(adjudication, _C25Pass)
        [passed] = adjudication.returned
        saved = [
            json.loads(r.modifiers_json)
            for r in passed.proposals
            if "aura_of_protection" in r.modifiers_json
        ]
        assert saved, [r.modifiers_json for r in passed.proposals]
        assert "feature:classes.paladin.aura_of_protection" in json.dumps(saved)
        assert "no longer current" in str(result.pipeline_error_summary)  # the rig
    finally:
        rig.orch.close()
