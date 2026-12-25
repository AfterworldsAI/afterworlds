"""CRD Issue 15d (#231 M1): a Reaction taken in an operation the durable
replay does not re-run stays spent (``sequence._replay``).

A human Fighter with Heroic Inspiration attacks a Knight (Parry,
``monsters-A-Z.md``:10280) twice in one Turn on backend dice: the Attack
action's Dagger, then Light's extra attack with a second Dagger. Each shown
d20 pauses for Heroic Inspiration. The first is kept and hits by exactly the
Knight's AC; the delivery Turn asks the GameMaster, who takes Parry, so the
attack misses. That Turn is a checkpoint: the first operation is resolved
and recorded, and the second die pauses again. Inspiration is spent on it,
and the reroll hits by exactly the AC once more.

The replay that resolves the reroll does not re-run the first operation. Its
take must still count: the Knight's one Reaction is spent, so Parry is not
offered again, the hit stands and the Turn delivers. One take, one question.
"""

from __future__ import annotations

from typing import Any

import pytest

from afterworlds.models.dnd5e_state import SubjectReference
from afterworlds.models.enums import RpgInteractionPhase
from afterworlds.pipeline.provider._models import ProviderToolCallPart
from afterworlds.pipeline.rpg import rerolls
from afterworlds.pipeline.rpg.caller import DECIDE_REACTION_TOOL_NAME
from afterworlds.services.dnd5e_state import store as state_store
from afterworlds.services.dnd5e_state.holdings import Holder, HolderKind, create_item
from tests.pipeline.orchestrator import test_reroll_turn as reroll
from tests.pipeline.orchestrator.test_parry_turns import _HP, KNIGHT, _c27
from tests.pipeline.orchestrator.test_reroll_turn import (  # noqa: F401 (fixtures)
    faces,
    opened,
)
from tests.pipeline.rpg.test_adjudication_service import _FakeProvider
from tests.pipeline.rpg.test_weapon_attacks import _creature
from tests.services.dnd5e_state.builders import legal_character


class _GameMaster:
    """Takes Parry on every ``decide_reaction``; counts each question."""

    def __init__(self) -> None:
        self.asked: list[Any] = []

    def call(self, request: Any) -> Any:
        assert request.forced_tool_name == DECIDE_REACTION_TOOL_NAME, request
        self.asked.append(request)
        part = ProviderToolCallPart(
            tool_name=DECIDE_REACTION_TOOL_NAME,
            tool_input={
                "decisions": [
                    {
                        "question": 0,
                        "decision": "take",
                        "weapon": "Longsword",
                        "basis": "the knight's longsword is drawn",
                    }
                ]
            },
        )
        return (
            _FakeProvider([]).call(request).model_copy(update={"content_parts": [part]})
        )


def _fighter(index: Any, _cls: str, _level: int) -> Any:
    return legal_character(index, "classes.fighter", 1)


def _dagger(world: Any, item_id: Any, target: Any, extra: str | None) -> dict[str, Any]:
    held = [i for i in world.adjudication.character().items if "dagger" in i.record_key]
    selection: dict[str, Any] = {
        "weapon_item_id": str(item_id),
        "target": reroll._ref(target),
        "range": "within_reach",
        "cover": "none",
        "attacker_light": "bright",
        "target_light": "bright",
        "ability": "dexterity",
        "hands": {
            "held": [{"item_id": str(i.item_id), "hands": 1} for i in held],
            "free_hands": 0,
        },
    }
    if extra is not None:
        selection["extra"] = extra
    return {
        "check_label": "Dagger attack",
        "subsystem_tag": "attack",
        "visibility": "shown",
        "operation": "weapon_attack",
        "weapon_attack": selection,
    }


def _taken(world: Any, sequence_id: Any) -> list[Any]:
    return [
        t for r in reroll._records(world, sequence_id) for t in r["reactions_taken"]
    ]


def test_a_reaction_taken_before_a_durable_replay_stays_spent(
    opened: Any,  # noqa: F811 (the imported fixture)
    faces: list[int],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(reroll, "legal_character", _fighter)
    world = opened(species="human", heroic_inspiration=True)
    rig, adjudication = world.rig, world.adjudication
    index = adjudication.index
    knight = _c27(_creature(KNIGHT, hp=_HP))
    with rig.session_factory() as s:
        ser_hale = state_store.create_creature(
            s, rig.story_id, "Ser Hale", knight.stored.state, index.binding, now="t"
        ).creature_id
        me = Holder(HolderKind.CHARACTER, rig.sheet.sheet_id)
        daggers = [
            create_item(
                s, index, me, "equipment.weapons.dagger", equipped=True, now="t"
            )
            for _ in range(2)
        ]
        s.commit()
    first, second = (d.item_id for d in daggers)
    target = SubjectReference(kind="creature", subject_id=ser_hale)
    gm = _GameMaster()
    adjudication.ask_reaction = adjudication.service.ask_reaction
    adapter = rig.orch._provider_resolver.resolve_for_turn(  # noqa: SLF001
        None, None
    ).adapter
    monkeypatch.setattr(type(adapter), "call", lambda _self, request: gm.call(request))

    def hp() -> int:
        with rig.session_factory() as s:
            stored = state_store.get_creature(s, ser_hale)
        assert stored is not None and stored.state.hit_points is not None
        return stored.state.hit_points.current

    # Calibration: a kept miss (Parry is not asked) gives the attack bonus and
    # the Knight's AC.
    faces[:] = [2]
    adjudication.rolls = [
        reroll._edge("begin_turn", world.me),
        _dagger(world, first, target, None),
        reroll._edge("end_turn", world.me),
    ]
    reroll._delivered(rig.turn("I stab at the knight."))
    reroll._delivered(world.resume(world.answer(rerolls.KEEP).sequence_id))
    assert gm.asked == []
    [row] = [r for r in reroll._audit(world) if r.expression]
    bonus, ac = row.total - 2, int(row.dc)
    exact = ac - bonus  # hits by exactly the AC: Parry's +2 can change it
    assert 2 <= exact <= 19 and world.state().heroic_inspiration is True

    faces[:] = [exact, 2, exact]  # first die; second die, then its reroll
    adjudication.rolls = [
        reroll._edge("begin_turn", world.me),
        _dagger(world, first, target, None),
        _dagger(world, second, target, "light"),
        reroll._edge("end_turn", world.me),
    ]
    reroll._delivered(rig.turn("I stab at the knight with both daggers."))
    ready = world.answer(rerolls.KEEP)  # the first die, kept
    reroll._delivered(world.resume(ready.sequence_id))  # a checkpoint
    # The GameMaster took Parry on the first attack; the second die waits.
    assert len(gm.asked) == 1 and hp() == _HP
    view = world.sequences.current(rig.story_id)
    assert view is not None and view.interaction_phase is (
        RpgInteractionPhase.PENDING_MECHANICAL_DECISION
    )
    ready = world.answer(reroll.HEROIC_AT_0)  # the second die, rerolled
    reroll._delivered(world.resume(ready.sequence_id))

    # Parry was not offered again: one question, one take, the hit lands.
    assert len(gm.asked) == 1, "the Knight's spent Reaction was offered again"
    assert [t["subject_id"] for t in _taken(world, ready.sequence_id)] == [
        str(ser_hale)
    ]
    assert hp() < _HP
    assert world.state().heroic_inspiration is False
    assert world.sequences.current(rig.story_id) is None
