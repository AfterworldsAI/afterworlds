"""CRD Issue 15d (#231 M2, D4): the recovery lane on ordinary delivered Turns.

Through the orchestrator, the real adjudication pass and the real
action-resolution sequence (``test_reroll_turn._world``), each sheet read
back from the store: Second Wind, Lay on Hands (the Owner's ruling: the cure
of Poisoned for its separate cost, then any legal amount, each its own
question), a Potion of Healing, a Short Rest's Hit Point Dice one die at a
time and a Long Rest's Weapon Mastery swap, kind by kind. Each question
pauses the Turn; the answer is committed and replayed on resume, never asked
again, and a replayed resume changes nothing.

Authority: the selected C28 release, which types these rules itself
(schema 40); its facts equal the reviewed candidate's. A fact removed in
memory (:mod:`tests.pipeline.rpg.c28_selected`) refuses visibly by name
before any die.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import DieSize, HealingFact
from afterworlds.models.dnd5e_state import ConditionInstance, ConditionKind
from afterworlds.models.enums import ConditionVisibility, RpgInteractionPhase
from afterworlds.models.rpg import MechanicalDecisionSubmission
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import recovery
from afterworlds.pipeline.rpg.models import ActionResolutionError
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.holdings import Holder, HolderKind, create_item
from tests.pipeline.orchestrator import test_reroll_turn as reroll
from tests.pipeline.orchestrator import test_spatial_turn as spatial
from tests.pipeline.orchestrator.test_reroll_turn import (  # noqa: F401 (fixture)
    _audit,
    _delivered,
    _edge,
    _World,
    faces,
)
from tests.pipeline.rpg.c28_selected import as_candidate, without
from tests.pipeline.rpg.test_rage import selected_index
from tests.services.dnd5e_state.builders import legal_character

StateOf = Callable[[AuthorityIndex], Any]
POTION = "equipment.adventuring_gear.potion_of_healing"
POISONED = ConditionInstance(
    instance_id="venom",
    condition=ConditionKind.POISONED,
    visibility=ConditionVisibility.VISIBLE,
)


def _hero(
    class_key: str, level: int, die: DieSize, *, hp: int, **update: Any
) -> StateOf:
    def build(index: AuthorityIndex) -> Any:
        state = legal_character(index, class_key, level, hit_die=die)
        state = recovery.created_pool(index, state)
        points = state.hit_points
        assert points is not None
        points = points.model_copy(update={"current": hp, "maximum": 40})
        return state.model_copy(update={"hit_points": points, **update})

    return build


@pytest.fixture(scope="module")
def candidate() -> Any:
    """The selected C28 release: it types the recovery rules itself."""
    return selected_index()


@pytest.fixture()
def opened(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, candidate: Any
) -> Iterator[Any]:
    worlds: list[_World] = []

    def open_(state_of: StateOf, index: Any = None) -> _World:
        monkeypatch.setattr(
            reroll, "legal_character", lambda ix, *_a, **_k: state_of(ix)
        )
        worlds.append(
            reroll._world(  # noqa: SLF001
                session_factory, monkeypatch, index=index or candidate, species=None
            )
        )
        return worlds[-1]

    yield open_
    for w in worlds:
        w.rig.orch.close()


def _op(operation: str, **fields: Any) -> dict[str, Any]:
    return {
        "check_label": operation.replace("_", " ").title(),
        "subsystem_tag": "healing",
        "visibility": "shown",
        "operation": operation,
        **fields,
    }


def _records(world: _World, operation: str) -> list[dict[str, Any]]:
    """The delivered audit's records of *operation*."""
    loaded = (json.loads(r.modifiers_json) for r in _audit(world))
    return [
        m for m in loaded if isinstance(m, dict) and m.get("operation") == operation
    ]


def _pending(world: _World) -> Any:
    view = world.sequences.current(world.rig.story_id)
    assert view is not None and view.pending_decision is not None
    return view.pending_decision


def _counter(world: _World, counter_id: str) -> Any:
    return next(
        c for c in world.state().usage_counters or () if c.counter_id == counter_id
    )


def _bonus_used(world: _World) -> int:
    document = world.adjudication._coordination(
        world.rig.story_id
    ).document  # noqa: SLF001
    return sum(
        1
        for u in document.uses
        if u.key == "play.actions/one_bonus_action" and u.subject == world.me
    )


# ---------------------------------------------------------------------------
# Second Wind
# ---------------------------------------------------------------------------


def test_second_wind_heals_spends_a_use_and_the_bonus_action(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = opened(_hero("classes.fighter", 2, DieSize.D10, hp=5))
    world.others[:] = [6]
    world.adjudication.rolls = [_edge("begin_turn", world.me), _op("second_wind")]
    _delivered(world.rig.turn("I catch my breath."))
    state = world.state()  # reloaded from the store
    assert state.hit_points.current == 5 + 6 + 2
    assert _counter(world, "classes.fighter:second_wind").expended == 1
    assert _bonus_used(world) == 1
    assert "1d10" in world.drawn
    # One Bonus Action a turn: a second Second Wind is refused, nothing spent.
    world.adjudication.rolls = [_op("second_wind")]
    refused = world.rig.turn("Again.")
    assert refused.disposition is PipelineDisposition.PIPELINE_ERROR
    assert _counter(world, "classes.fighter:second_wind").expended == 1
    assert world.state().hit_points.current == 13


def test_second_wind_outside_its_turn_refuses_before_any_die(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = opened(_hero("classes.fighter", 2, DieSize.D10, hp=5))
    world.adjudication.rolls = [_op("second_wind")]
    refused = world.rig.turn("I catch my breath.")
    assert refused.disposition is PipelineDisposition.PIPELINE_ERROR
    assert world.drawn == [] and world.state().hit_points.current == 5


def test_without_its_typed_healing_second_wind_refuses_visibly(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    assert as_candidate(selected_index(), *recovery.SECOND_WIND, HealingFact)
    world = opened(
        _hero("classes.fighter", 2, DieSize.D10, hp=5),
        index=without(selected_index(), *recovery.SECOND_WIND, HealingFact),
    )
    world.adjudication.rolls = [_edge("begin_turn", world.me), _op("second_wind")]
    refused = world.rig.turn("I catch my breath.")
    assert refused.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "second_wind types no healing" in (refused.pipeline_error_summary or "")
    assert world.drawn == [] and world.state().hit_points.current == 5


# ---------------------------------------------------------------------------
# Lay on Hands: each choice its own question, committed and replayed
# ---------------------------------------------------------------------------


def test_lay_on_hands_asks_the_cure_then_the_amount_and_replays_once(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = opened(
        _hero("classes.paladin", 2, DieSize.D10, hp=4, conditions=(POISONED,))
    )
    world.adjudication.rolls = [_edge("begin_turn", world.me), _op("lay_on_hands")]
    _delivered(world.rig.turn("I lay my hand on my own wound."))
    cure = _pending(world)
    assert [o.option_id for o in cure.options] == ["cure_poisoned", "no_cure"]
    # Nothing lands before the answers.
    assert world.state().conditions and world.state().hit_points.current == 4
    world.answer("cure_poisoned")
    amount = _pending(world)
    assert [o.option_id for o in amount.options] == [str(n) for n in range(6)]
    ready = world.answer("3")
    assert ready.interaction_phase is RpgInteractionPhase.READY_FOR_NARRATION
    with pytest.raises(ActionResolutionError):
        world.sequences.submit_decision(
            MechanicalDecisionSubmission(
                decision_request_id=amount.decision_request_id,
                expected_decision_revision=amount.decision_revision,
                option_id="3",
            )
        )
    _delivered(world.resume(ready.sequence_id))
    state = world.state()
    assert not state.conditions and state.hit_points.current == 7
    pool = _counter(world, recovery.LAY_ON_HANDS_COUNTER)
    assert (pool.maximum, pool.expended) == (10, 8)
    assert _bonus_used(world) == 1
    # A replayed resume is refused and changes nothing.
    again = world.resume(ready.sequence_id)
    assert again.disposition is PipelineDisposition.PIPELINE_ERROR
    assert _counter(world, recovery.LAY_ON_HANDS_COUNTER).expended == 8
    assert world.state().hit_points.current == 7


def test_a_failed_delivery_applies_nothing_and_the_retry_delivers_once(
    opened: Any, faces: list[int], monkeypatch: pytest.MonkeyPatch  # noqa: F811
) -> None:
    world = opened(
        _hero("classes.paladin", 2, DieSize.D10, hp=4, conditions=(POISONED,))
    )
    world.adjudication.rolls = [_edge("begin_turn", world.me), _op("lay_on_hands")]
    _delivered(world.rig.turn("I lay my hand on my own wound."))
    world.answer("cure_poisoned")
    ready = world.answer("3")
    real = spatial._Writer.write  # noqa: SLF001

    def fail(*_a: Any, **_k: Any) -> Any:
        raise RuntimeError("writer unavailable")

    monkeypatch.setattr(spatial._Writer, "write", fail)  # noqa: SLF001
    blocked = world.resume(ready.sequence_id)
    assert blocked.disposition is not PipelineDisposition.DELIVERED
    assert world.state().conditions and world.state().hit_points.current == 4
    assert _counter(world, recovery.LAY_ON_HANDS_COUNTER).expended == 0
    monkeypatch.setattr(spatial._Writer, "write", real)  # noqa: SLF001
    _delivered(world.resume(ready.sequence_id))
    assert not world.state().conditions and world.state().hit_points.current == 7
    assert _counter(world, recovery.LAY_ON_HANDS_COUNTER).expended == 8


def test_an_unrecorded_pool_refuses_before_any_question(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    def bare(index: AuthorityIndex) -> Any:
        state = _hero("classes.paladin", 2, DieSize.D10, hp=4)(index)
        return state.model_copy(
            update={
                "usage_counters": tuple(
                    c
                    for c in state.usage_counters or ()
                    if c.counter_id != recovery.LAY_ON_HANDS_COUNTER
                )
            }
        )

    world = opened(bare)
    world.adjudication.rolls = [_edge("begin_turn", world.me), _op("lay_on_hands")]
    refused = world.rig.turn("I lay my hand on my wound.")
    assert refused.disposition is PipelineDisposition.PIPELINE_ERROR
    assert world.sequences.current(world.rig.story_id) is None
    assert world.state().hit_points.current == 4


# ---------------------------------------------------------------------------
# A Potion of Healing
# ---------------------------------------------------------------------------


def test_a_potion_is_drunk_once_with_the_bonus_action(
    opened: Any, faces: list[int], candidate: Any  # noqa: F811
) -> None:
    world = opened(_hero("classes.fighter", 1, DieSize.D10, hp=3))
    with world.rig.session_factory() as s:
        create_item(
            s,
            candidate,
            Holder(HolderKind.CHARACTER, world.rig.sheet.sheet_id),
            POTION,
            now="t",
        )
        s.commit()
    [potion] = [
        i for i in world.adjudication.character().items if i.record_key == POTION
    ]
    world.others[:] = [2, 4]
    world.adjudication.rolls = [
        _edge("begin_turn", world.me),
        _op("healing_item", healing_item_id=str(potion.item_id)),
    ]
    _delivered(world.rig.turn("I drink the potion."))
    assert world.state().hit_points.current == 3 + 2 + 4 + 2
    held = [i for i in world.adjudication.character().items if i.record_key == POTION]
    assert held == [] or held[0].quantity == 0
    assert _bonus_used(world) == 1


# ---------------------------------------------------------------------------
# A Short Rest's Hit Point Dice and a Long Rest's swap, one question each
# ---------------------------------------------------------------------------


_CALM = {"rest_activity": {"beyond_light_activity": False}}


def _rest_instance(world: _World) -> str:
    anchors = world.state().rest_anchors
    assert anchors is not None and anchors.episode is not None
    return f"{anchors.episode.instance_id}.1"


def test_hit_point_dice_are_asked_one_at_a_time_on_delivered_turns(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = opened(_hero("classes.fighter", 2, DieSize.D10, hp=5))
    world.adjudication.rolls = [
        _op("rest", check_label="Rest", rest_step="start", rest="short")
    ]
    _delivered(world.rig.turn("We rest a while."))
    world.others[:] = [7]
    world.adjudication.rolls = [
        _op(
            "rest",
            check_label="Rest",
            rest_step="finish",
            hit_point_dice="spend",
            attestation={"instance_id": _rest_instance(world), "elapsed_seconds": 3600},
            **_CALM,
        )
    ]
    _delivered(world.rig.turn("An hour later."))
    first = _pending(world)
    assert [o.option_id for o in first.options] == ["d10", "stop"]
    world.answer("d10")
    second = _pending(world)  # asked after the die
    assert second.decision_request_id != first.decision_request_id
    ready = world.answer("stop")
    _delivered(world.resume(ready.sequence_id))
    state = world.state()
    assert [p.expended for p in state.hit_point_dice or ()] == [1]
    assert state.hit_points.current > 5
    [finished] = [
        m
        for r in reroll._records(world, ready.sequence_id)  # noqa: SLF001
        if "hit_point_dice" in (m := json.loads(r["modifiers_json"]))
    ]
    assert finished["hit_point_dice"]["ended"] == "stopped"
    assert [d["face"] for d in finished["hit_point_dice"]["dice"]] == [7]


def test_a_long_rests_weapon_mastery_swap_is_asked_kind_by_kind(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = opened(_hero("classes.fighter", 1, DieSize.D10, hp=40))
    before = [
        s.record_key
        for c in world.state().choices or ()
        if c.choice_id == "classes.fighter:weapon_mastery"
        for s in c.selected
    ]
    world.adjudication.rolls = [
        _op("rest", check_label="Rest", rest_step="start", rest="long")
    ]
    _delivered(world.rig.turn("We make camp."))
    world.adjudication.rolls = [
        _op(
            "rest",
            check_label="Rest",
            rest_step="finish",
            rest_options="take",
            attestation={
                "instance_id": _rest_instance(world),
                "elapsed_seconds": 8 * 3600,
            },
            rest_activity={"sleep_seconds": 6 * 3600, "light_activity_seconds": 7200},
        )
    ]
    _delivered(world.rig.turn("Morning."))
    asked = _pending(world)
    assert asked.options[0].option_id == "keep"
    pick = asked.options[1].option_id
    ready = world.answer(pick)
    _delivered(world.resume(ready.sequence_id))
    after = [
        s.record_key
        for c in world.state().choices or ()
        if c.choice_id == "classes.fighter:weapon_mastery"
        for s in c.selected
    ]
    assert after[1:] == before[1:] and after[0] == pick.rsplit(":", 1)[-1]
