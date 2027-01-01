"""CRD Issue 15d (#231) M2: the Grappler feat on delivered Turns — a Fighter 5
that took it at its level-4 Ability Score Improvement (the sheet's own pick
path) Punches and Grabs a wolf, and in a later delivery of the same turn its
second Unarmed Strike has Attack Advantage against the wolf it now holds,
Punch and Grab already spent (``not_used``, no save die). Each sheet is read
back from the store.

Authority: the selected release (C28), recorded and certified as it is:
nothing injected, no stand-in recertification. Nothing here is acceptance.
"""

from __future__ import annotations

from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import ConditionKind, DieSize
from afterworlds.pipeline.rpg import feat_legality, recovery, riders
from tests.pipeline.orchestrator.test_m2_grapple_turns import _wolf_conditions
from tests.pipeline.orchestrator.test_m2_recovery_turns import (  # noqa: F401
    _records,
    opened,
)
from tests.pipeline.orchestrator.test_reroll_turn import (  # noqa: F401
    _delivered,
    _edge,
    faces,
)
from tests.pipeline.rpg.test_rage import selected_index
from tests.services.dnd5e_state.builders import legal_character


@pytest.fixture(scope="module")
def typed() -> Any:
    index = selected_index()
    assert riders.grappler_typed(index)
    return index


@pytest.fixture(scope="module")
def candidate(typed: Any) -> Any:
    """``opened``'s default index: the selected release itself, so its rest
    certification remap is the identity (no overlay, no stand-in)."""
    return typed


def _picked(index: Any, state: Any, wanted: Any) -> Any:
    [key] = [
        o.key
        for c in feat_legality.choices(index, state)
        for o in c.options
        if wanted(o.key)
    ]
    return feat_legality.edited(index, state, (key,), ())[0]


def _grappler_fighter(index: Any) -> Any:
    state = legal_character(
        index,
        "classes.fighter",
        5,
        subclass="classes.fighter.champion",
        hit_die=DieSize.D10,
    )
    state = _picked(index, state, lambda k: k.endswith(":feats.grappler"))
    state = _picked(
        index,
        state,
        lambda k: k.startswith("feat_legality:raise:feats.grappler")
        and "strength" in k,
    )
    assert feat_legality.failures(index, state) == ()
    return recovery.created_pool(index, state)


def _punch(world: Any, free_hands: int, **kw: Any) -> dict[str, Any]:
    return {
        "check_label": "Unarmed Strike",
        "subsystem_tag": "attack",
        "visibility": "shown",
        "operation": "weapon_attack",
        "weapon_attack": {
            "weapon_item_id": None,
            "unarmed_strike": "damage_option",
            "target": {"kind": world.foe.kind, "subject_id": str(world.foe.subject_id)},
            "range": "within_reach",
            "cover": "none",
            "attacker_light": "bright",
            "target_light": "bright",
            "hands": {"held": [], "free_hands": free_hands},
            # #231 M2 AC3: a Champion's attack on the map names Remarkable
            # Athlete's move or declines it in advance; these Turns decline it.
            "athlete_move": False,
            **kw,
        },
    }


def test_punch_and_grab_then_attack_advantage_in_a_later_delivery(
    opened: Any, faces: list[int], typed: Any  # noqa: F811
) -> None:
    world = opened(_grappler_fighter, typed)
    # The hit (15); the wolf's failed Strength save (2). Unarmed damage is fixed.
    faces[:] = [15, 2]
    world.adjudication.rolls = [
        _edge("begin_turn", world.me),
        _punch(world, 2, punch_and_grab=True, save_ability="strength"),
    ]
    _delivered(world.rig.turn("I punch the wolf and grab it."))
    [held] = _wolf_conditions(world)
    assert held.condition is ConditionKind.GRAPPLED and held.referent == world.me
    assert faces == []
    # Extra Attack's second strike, a later delivery of the same turn: the
    # wolf is Grappled by the Fighter (Advantage: 3, 15) and Punch and Grab
    # is spent, so no save die is drawn.
    faces[:] = [3, 15]
    world.adjudication.rolls = [
        _punch(world, 1, punch_and_grab=True, save_ability="strength"),
    ]
    _delivered(world.rig.turn("I punch it again."))
    assert faces == []
    struck = _records(world, "weapon_attack")[-1]
    assert riders.GRAPPLER_ADVANTAGE in struck["advantage_sources"]
    assert struck["riders"]["punch_and_grab"]["result"] == "not_used"
    assert len(_wolf_conditions(world)) == 1  # still the one grapple
