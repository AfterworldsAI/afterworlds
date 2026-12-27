"""#231 M1 (CRD Issue 15d): a figurine's Giant Fly read under a binding whose
override disabled the figurine, on delivered Turns.

The fly is stored legally with its figurine origin; the real adjudication
pass then reads it under the certified release with the figurine record
disabled (a real ``DISABLE``, production override path). The figurine is in
no governing set, so the operation still certifies; before the pin
(``capability.ITEM_CREATURES``) the fly silently rolled its printed +1. Now
the Turn fails closed with no die and no encounter, riding stated or not.
Negative control: an unridden fly on the clean binding is still delivered
(``test_item_created_creature_turn``), and here the same rig starts a fight
without it.
"""

from __future__ import annotations

import dataclasses
from typing import Any

import pytest

from afterworlds.models.dnd5e_state import SubjectReference
from afterworlds.pipeline.orchestrator import PipelineDisposition
from tests.pipeline.orchestrator.test_created_creature_turn import (
    GOBLIN,
    _riding,
    _start,
    _Stored,
)
from tests.pipeline.orchestrator.test_item_created_creature_turn import (
    FIGURINE,
    FLY,
    _delivered,
    _document,
    _seed,
)
from tests.pipeline.orchestrator.test_spatial_turn import _make_rig
from tests.pipeline.rpg.test_item_creature_binding import _disabled
from tests.pipeline.rpg.test_weapon_attacks import _creature


def test_a_fly_whose_figurine_is_disabled_fails_the_turn_closed(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    shape = _creature(FLY)
    disabled = dataclasses.replace(shape, index=_disabled("record"))
    adjudication = _Stored(session_factory, disabled)
    rig = _make_rig(session_factory, adjudication=adjudication)
    try:
        me = SubjectReference(kind="character", subject_id=rig.sheet.sheet_id)
        # Stored legally under the clean binding, read under the disabled one.
        fly = _seed(session_factory, monkeypatch, rig, shape, item=True)
        for proposal in (_start([me, fly]), _riding(_start([me, fly]), fly, False)):
            adjudication.rolls = [proposal]
            result = rig.turn("Battle is joined.")
            assert result.disposition is not PipelineDisposition.DELIVERED
            assert f"template {FIGURINE} is absent" in (
                result.pipeline_error_summary or ""
            )
            assert adjudication.dice is not None
            assert adjudication.dice.roll.call_args_list == []
            assert _document(rig).encounter is None
    finally:
        rig.orch.close()


def test_the_same_rig_still_starts_a_fight_without_it(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    shape = _creature(GOBLIN)
    disabled = dataclasses.replace(shape, index=_disabled("record"))
    adjudication = _Stored(session_factory, disabled)
    rig = _make_rig(session_factory, adjudication=adjudication)
    try:
        me = SubjectReference(kind="character", subject_id=rig.sheet.sheet_id)
        foe = _seed(session_factory, monkeypatch, rig, shape, item=False)
        adjudication.rolls = [_start([me, foe])]
        _delivered(rig.turn("Battle is joined."))
        assert adjudication.dice is not None
        assert [c.args[0] for c in adjudication.dice.roll.call_args_list] == [
            "1d20",
            "1d20",
        ]
        encounter = _document(rig).encounter
        assert encounter is not None and len(encounter.order) == 2
    finally:
        rig.orch.close()
