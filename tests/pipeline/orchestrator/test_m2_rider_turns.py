"""CRD Issue 15d (#231) M2: the attack riders on delivered Turns — Reckless
Attack and Frenzy across two attacks in one response, Advantage for a
creature's attack on the reckless Barbarian after a reload, its end at the
Barbarian's next turn, the refused late declaration, and Hunter's Prey's
option swapped by a real rest.

On the selected release (C28), recorded and certified as it is: nothing
injected, no stand-in. Nothing here is acceptance.
"""

from __future__ import annotations

from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import DieSize
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import feature_options, recovery, riders
from tests.pipeline.orchestrator.test_m2_martial_turns import (  # noqa: F401
    _creature,
    _mapped,
    _stab,
    _stored,
    candidate,
)
from tests.pipeline.orchestrator.test_m2_recovery_turns import (  # noqa: F401
    _CALM,
    _op,
    _records,
    _rest_instance,
    opened,
)
from tests.pipeline.orchestrator.test_reroll_turn import (  # noqa: F401 (fixture)
    _attacks,
    _club,
    _delivered,
    _edge,
    _ref,
    faces,
)
from tests.services.dnd5e_state.builders import legal_character

RECKLESS_SRC = f"{riders.RECKLESS}/reckless_attack"
_RAGE = {
    "check_label": "Rage",
    "subsystem_tag": "rage",
    "visibility": "shown",
    "operation": "rage",
    "rage": "enter",
}


def _berserker(index: Any) -> Any:
    state = legal_character(
        index,
        "classes.barbarian",
        5,  # Extra Attack: two swings in one Attack action
        subclass="classes.barbarian.path_of_the_berserker",
        hit_die=DieSize.D12,
    )
    return recovery.created_pool(index, state)


def _reckless(world: Any, **facts: Any) -> dict[str, Any]:
    swing = _club(world)
    attack = {**swing["weapon_attack"], "target_is_enemy": True, **facts}
    return {**swing, "weapon_attack": attack}


def _bite(world: Any) -> dict[str, Any]:
    return {
        "check_label": "Bite",
        "subsystem_tag": "attack",
        "visibility": "shown",
        "operation": "creature_attack",
        "creature_attack": {
            "attacker": _ref(world.foe),
            "entry": "Bite",
            "target": _ref(world.me),
            "range": "within_reach",
            "cover": "none",
            "attacker_light": "bright",
            "target_light": "bright",
            "allies_within_5_feet_of_target": [],
        },
    }


def _reckless_effects(world: Any) -> list[Any]:
    return [
        e
        for e in world.state().active_effects or ()
        if e.source.record_key == riders.RECKLESS
    ]


def _settle(world: Any, pick: str) -> Any:
    """Answer each pending question with *pick* (else ``keep``), resume, and
    return the sequence."""
    ready = None
    while (view := world.sequences.current(world.rig.story_id)) is not None:
        if view.pending_decision is None:
            break
        ids = [o.option_id for o in view.pending_decision.options]
        ready = world.answer(pick if pick in ids else "keep")
    assert ready is not None
    _delivered(world.resume(ready.sequence_id))
    return ready.sequence_id


def test_reckless_and_frenzy_across_two_attacks_then_the_wolfs_advantage(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = opened(_berserker)
    # The reckless swing misses (Advantage: 3, 3); the next, checked before
    # the first's effect existed, resolves with it: Advantage and Frenzy.
    faces[:] = [3, 3, 15, 15]
    world.adjudication.rolls = [
        _edge("begin_turn", world.me),
        _RAGE,
        _reckless(world, reckless_attack=True),
        _reckless(world),
    ]
    _delivered(world.rig.turn("I rage and swing wildly, twice."))
    sequence = _settle(world, "keep_rage")  # Rage's own question, per attack
    missed, struck = _attacks(world, sequence)
    assert missed["hit"] is False and RECKLESS_SRC in missed["advantage_sources"]
    assert struck["hit"] is True and RECKLESS_SRC in struck["advantage_sources"]
    assert struck["riders"]["frenzy"]["dice"] == "2d6"
    assert world.drawn.count("2d20kh1") == 2 and "2d6" in world.drawn
    assert len(_reckless_effects(world)) == 1  # reloaded from the store
    # The wolf's turn: its Bite on the reckless Barbarian has Advantage.
    world.adjudication.rolls = [
        _edge("end_turn", world.me),
        _edge("begin_turn", world.foe),
        _bite(world),
        _edge("end_turn", world.foe),
    ]
    _delivered(world.rig.turn("The wolf lunges back."))
    [bite] = _records(world, "creature_attack")
    assert RECKLESS_SRC in bite["advantage_sources"]
    # The Barbarian's next turn starts: Reckless Attack ends.
    world.adjudication.rolls = [_edge("begin_turn", world.me)]
    _delivered(world.rig.turn("My turn again."))
    assert _reckless_effects(world) == []


def test_reckless_attack_on_the_second_attack_refuses_before_any_die(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = opened(_berserker)
    world.adjudication.rolls = [
        _edge("begin_turn", world.me),
        _reckless(world),
        _reckless(world, reckless_attack=True),
    ]
    refused = world.rig.turn("A swing, then a reckless one.")
    assert refused.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "first attack roll" in str(refused.pipeline_error_summary)
    assert not any("d20" in d for d in world.drawn)


# ---------------------------------------------------------------------------
# Cunning Strike's Poison: Poisoned, the save repeated at the wolf's turn end
# ---------------------------------------------------------------------------


def _rogue5(index: Any) -> Any:
    state = legal_character(
        index, "classes.rogue", 5, subclass="classes.rogue.thief", hit_die=DieSize.D8
    )
    return recovery.created_pool(index, state)


def test_poison_is_repeated_at_the_end_of_the_wolfs_turn(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    from afterworlds.services.dnd5e_state.holdings import (
        Holder,
        HolderKind,
        create_item,
    )

    world = opened(_rogue5)
    hound = _creature(world, "animals.wolf", "Hound", hp=11)
    _mapped(world, hound, (7, 7))
    stab = _stab(world, hound)
    with world.rig.session_factory() as s:
        create_item(
            s,
            world.adjudication.index,
            Holder(HolderKind.CHARACTER, world.rig.sheet.sheet_id),
            "equipment.tools.poisoners_kit",
            equipped=False,
            now="t",
        )
        s.commit()
    stab["weapon_attack"]["cunning_strike"] = "poison"
    # The hit (15); the wolf's Constitution save fails (2).
    faces[:] = [15, 2]
    world.adjudication.rolls = [_edge("begin_turn", world.me), stab]
    _delivered(world.rig.turn("I stab the wolf with a poisoned blade."))
    sequence = _settle(world, "sneak_attack")
    [struck] = _attacks(world, sequence)
    assert struck["riders"]["cunning_strike"]["result"] == "poisoned"

    def poisoned() -> list[Any]:
        return [  # reloaded from the store
            c
            for c in _stored(world, world.wolf).conditions or ()
            if c.condition.value == "poisoned"
        ]

    [held] = poisoned()
    assert held.repeat_save is not None and held.repeat_save.ability.value == (
        "constitution"
    )
    assert held.elapsed_seconds == 0
    # Each end of the wolf's turn carries the GameMaster's attested time since
    # it was poisoned (Owner ruling A); code repeats the save under the
    # minute, and at the minute ends it with no save (no face is left).
    for seconds, drawn, kept in ((6, [4], 6), (12, [3], 12), (60, [], None)):
        faces[:] = drawn
        end = _edge("end_turn", world.foe)
        end["attestation"] = {
            "instance_id": held.instance_id,
            "elapsed_seconds": seconds,
        }
        world.adjudication.rolls = [
            _edge("end_turn", world.me),
            _edge("begin_turn", world.foe),
            end,
        ]
        _delivered(world.rig.turn("The wolf reels."))
        assert [c.elapsed_seconds for c in poisoned()] == (
            [kept] if kept is not None else []
        )
        assert faces == []  # exactly the saves drawn
        world.adjudication.rolls = [_edge("begin_turn", world.me)]
        _delivered(world.rig.turn("My turn."))


def test_two_poisons_on_one_wolf_keep_their_own_minutes(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    """Poisoned twice (#231 M2): two instances, each timed and saved for on
    its own at the wolf's turn end; ending one leaves the other."""
    import copy

    from afterworlds.services.dnd5e_state.holdings import (
        Holder,
        HolderKind,
        create_item,
    )

    world = opened(_rogue5)
    hound = _creature(world, "animals.wolf", "Hound", hp=40)
    _mapped(world, hound, (7, 7))
    stabbing = _stab(world, hound)  # before the kit: it reads the one weapon
    with world.rig.session_factory() as s:
        create_item(
            s,
            world.adjudication.index,
            Holder(HolderKind.CHARACTER, world.rig.sheet.sheet_id),
            "equipment.tools.poisoners_kit",
            equipped=False,
            now="t",
        )
        s.commit()

    def poisoned() -> list[Any]:
        return [
            c
            for c in _stored(world, world.wolf).conditions or ()
            if c.condition.value == "poisoned"
        ]

    def poison(begin: bool) -> None:
        stab = copy.deepcopy(stabbing)
        stab["weapon_attack"]["cunning_strike"] = "poison"
        faces[:] = [15, 2]  # the hit; the wolf's failed save
        world.adjudication.rolls = [
            *([_edge("begin_turn", world.me)] if begin else []),
            stab,
        ]
        _delivered(world.rig.turn("I stab the wolf with a poisoned blade."))
        _settle(world, "sneak_attack")

    def wolfs_turn(timed: list[tuple[str, int]], drawn: list[int]) -> None:
        faces[:] = drawn
        end = _edge("end_turn", world.foe)
        (first, s0), *rest = timed
        end["attestation"] = {"instance_id": first, "elapsed_seconds": s0}
        if rest:
            end["attestations"] = [
                {"instance_id": i, "elapsed_seconds": s} for i, s in rest
            ]
        world.adjudication.rolls = [
            _edge("end_turn", world.me),
            _edge("begin_turn", world.foe),
            end,
        ]
        _delivered(world.rig.turn("The wolf reels."))
        assert faces == []  # exactly the saves drawn

    poison(begin=True)
    [older] = poisoned()
    wolfs_turn([(older.instance_id, 54)], [3])  # stays, 54 s
    world.adjudication.rolls = [_edge("begin_turn", world.me)]
    _delivered(world.rig.turn("My turn."))
    poison(begin=False)
    newer = next(c for c in poisoned() if c.instance_id != older.instance_id)
    assert len(poisoned()) == 2
    # Only the older one's attested time: the newer one's is missing.
    end = _edge("end_turn", world.foe)
    end["attestation"] = {"instance_id": older.instance_id, "elapsed_seconds": 60}
    world.adjudication.rolls = [
        _edge("end_turn", world.me),
        _edge("begin_turn", world.foe),
        end,
    ]
    faces[:] = []
    refused = world.rig.turn("The wolf reels.")
    assert refused.disposition is PipelineDisposition.PIPELINE_ERROR
    assert newer.instance_id in str(refused.pipeline_error_summary)
    # Both attested: the older one reaches its minute and ends with no save;
    # the newer one's save fails (3), so it alone stays, timed 6 s.
    wolfs_turn([(older.instance_id, 60), (newer.instance_id, 6)], [3])
    assert [(c.instance_id, c.elapsed_seconds) for c in poisoned()] == [
        (newer.instance_id, 6)
    ]


# ---------------------------------------------------------------------------
# Hunter's Prey: the option, swapped by a real rest
# ---------------------------------------------------------------------------


def _hunter(index: Any, option: str = "colossus_slayer") -> Any:
    state = legal_character(
        index,
        "classes.ranger",
        3,
        subclass="classes.ranger.hunter",
        hit_die=DieSize.D10,
    )
    state = recovery.created_pool(index, state)
    # As the sheet records it at gain (the repair's ``choose``).
    state, _ = feature_options.chosen(
        index,
        state,
        (feature_options.key(riders.HUNTERS_PREY, riders.PREY_COMPONENT, option),),
    )
    return state


def _follow(swing: dict[str, Any], target: Any) -> dict[str, Any]:
    """Horde Breaker's attack with *swing*'s weapon at *target*."""
    return {
        **swing,
        "weapon_attack": {
            **swing["weapon_attack"],
            "target": {"kind": "creature", "subject_id": str(target)},
            "extra": "horde_breaker",
            "horde_breaker_within_5_feet": True,
        },
    }


def test_horde_breaker_follows_an_attack_of_an_earlier_delivery(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    """The turn's record keeps the attack (weapon, creature) it follows, so a
    later chat Turn of the same game turn may make it; once per turn."""
    world = opened(lambda index: _hunter(index, "horde_breaker"))
    second = _creature(world, "animals.wolf", "Second wolf", hp=40)
    third = _creature(world, "animals.wolf", "Third wolf", hp=40)
    swing = _club(world)
    faces[:] = [2]  # the club misses the wolf
    world.adjudication.rolls = [_edge("begin_turn", world.me), swing]
    _delivered(world.rig.turn("I swing at the wolf."))
    faces[:] = [15]
    world.adjudication.rolls = [_follow(swing, second)]
    _delivered(world.rig.turn("Then at the wolf beside it."))
    [broke] = _records(world, "weapon_attack")[-1:]
    assert broke["hit"] is True and broke["contextual_facts"]["extra"] == (
        "horde_breaker"
    )
    assert world.drawn.count("1d20") == 2
    # No die drawn for: a creature attacked this turn (either), or a third,
    # unattacked one — Horde Breaker is once on each turn.
    for again in (
        _follow(swing, second),
        _follow(swing, world.wolf),
        _follow(swing, third),
    ):
        world.adjudication.rolls = [again]
        refused = world.rig.turn("Again.")
        assert refused.disposition is PipelineDisposition.PIPELINE_ERROR
        assert world.drawn.count("1d20") == 2


@pytest.mark.parametrize("kind", ["short", "long"])
def test_a_rest_replaces_the_hunters_prey_option(
    opened: Any, faces: list[int], kind: str  # noqa: F811
) -> None:
    world = opened(_hunter)
    world.adjudication.rolls = [
        _op("rest", check_label="Rest", rest_step="start", rest=kind)
    ]
    _delivered(world.rig.turn("We rest."))
    finish: dict[str, Any] = {
        "rest_step": "finish",
        "rest_options": "take",
        "attestation": {
            "instance_id": _rest_instance(world),
            "elapsed_seconds": 3600 if kind == "short" else 8 * 3600,
        },
    }
    if kind == "short":
        finish |= _CALM | {"hit_point_dice": "decline"}
    else:
        finish["rest_activity"] = {
            "sleep_seconds": 6 * 3600,
            "light_activity_seconds": 7200,
        }
    world.adjudication.rolls = [_op("rest", check_label="Rest", **finish)]
    _delivered(world.rig.turn("Rested."))
    _settle(world, "horde_breaker")
    picked = [
        s.option_key
        for c in world.state().choices or ()  # reloaded from the store
        if c.source.record_key == riders.HUNTERS_PREY
        for s in c.selected
    ]
    assert picked == ["horde_breaker"]
    # Used after the swap: the club's attack, then Horde Breaker's at another
    # creature beside the wolf (a miss still lets it follow).
    goblin = _creature(world, "animals.wolf", "Second wolf", hp=40)
    swing = _club(world)
    follow = {
        **swing,
        "weapon_attack": {
            **swing["weapon_attack"],
            "target": {"kind": "creature", "subject_id": str(goblin)},
            "extra": "horde_breaker",
            "horde_breaker_within_5_feet": True,
        },
    }
    faces[:] = [2, 15]
    world.adjudication.rolls = [_edge("begin_turn", world.me), swing, follow]
    _delivered(world.rig.turn("I swing at the wolf, then the goblin."))
    missed, broke = _records(world, "weapon_attack")[-2:]
    assert missed["hit"] is False and broke["hit"] is True
    assert world.drawn.count("1d20") == 2
    # Once on each turn: a second follow-up in a later delivery is refused.
    world.adjudication.rolls = [swing, follow]
    refused = world.rig.turn("Again.")
    assert refused.disposition is PipelineDisposition.PIPELINE_ERROR
    assert world.drawn.count("1d20") == 2
