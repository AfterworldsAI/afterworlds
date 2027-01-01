"""CRD Issue 15d (#231 M2): choices made as Initiative is rolled, on delivered
Turns through the orchestrator, the real adjudication pass and the real
action-resolution sequence, with fresh services between every step (a
reload): each answer is read back from the store, replayed, never asked
again, and a replayed resume changes nothing.

* Alert's Initiative Swap: the hero's swap is the Sojourner's question; the
  companion's willingness is the GameMaster's, asked on the resume. The
  order lands swapped once.
* Uncanny Metabolism over a running rest: the Initiative stops the rest and
  the question waits; meanwhile the hero's own next roll is refused (no
  Focus or Initiative used before the answer); the interruption's
  settlement asks it, and the answer lands once.

Authority: the selected C28 release, which types Alert's and Uncanny
Metabolism's rules itself (schema 40).
"""

from __future__ import annotations

from typing import Any

import pytest

from afterworlds.models.dnd5e_state import HitPoints
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import metabolism
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.dice import SystemRandomDiceService
from afterworlds.pipeline.rpg.sequence import ActionResolutionService
from tests.pipeline.orchestrator import test_companion_turn as party
from tests.pipeline.orchestrator.test_m2_companion_recovery_turns import _Choices
from tests.pipeline.orchestrator.test_m2_recovery_turns import (  # noqa: F401
    _op,
    _rest_instance,
    candidate,
    faces,
    opened,
)
from tests.pipeline.orchestrator.test_rage_turn import _start_encounter
from tests.pipeline.orchestrator.test_reroll_turn import _delivered, _World
from tests.pipeline.rpg.test_m2_alert import typed_index
from tests.services.dnd5e_state.builders import (
    complete_character,
    legal_character,
    rebackgrounded,
    with_legal_grants,
)

OPEN_HAND = "classes.monk.warrior_of_the_open_hand"
_INITIATIVE = {
    "check_label": "Initiative",
    "subsystem_tag": "check",
    "visibility": "shown",
    "operation": "initiative",
}


def _reload(world: _World, session_factory: Any) -> None:
    fresh = ActionResolutionService(
        world.adjudication,  # type: ignore[arg-type]
        D20RulesSystemAdapter(),
        SystemRandomDiceService(),
        session_factory,
        world.rig.orch._rpg_session_sheet_resolver,  # noqa: SLF001
    )
    world.sequences = fresh
    world.rig.orch._rpg_sequence_service = fresh  # noqa: SLF001


def _criminal(index: Any) -> Any:
    """A legal Criminal Fighter 1: its origin feat is Alert."""
    base = complete_character(index, "classes.fighter", 1)
    return with_legal_grants(
        index, rebackgrounded(index, base, "character_origins.criminal")
    )


def test_alert_swap_is_asked_replayed_after_reload_and_lands_once(
    opened: Any,  # noqa: F811
    faces: list[int],  # noqa: F811
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    index = typed_index()
    world = opened(_criminal, index)
    sheet = party._companion(  # noqa: SLF001
        world, legal_character(index, "classes.fighter", 1)
    )
    me = ("character", str(world.me.subject_id))
    gm = _Choices(
        [
            _start_encounter(world.me, party._companion_ref(sheet), world.foe)
        ],  # noqa: SLF001
        "willing",
    )
    party._provide(world, gm)  # noqa: SLF001
    # On the resume the delivery Turn asks the GameMaster (its willingness).
    world.adjudication.ask_reaction = (  # type: ignore[attr-defined]
        world.adjudication.service.ask_reaction
    )
    adapter = world.rig.orch._provider_resolver.resolve_for_turn(  # noqa: SLF001
        None, None
    ).adapter
    monkeypatch.setattr(type(adapter), "call", lambda _self, request: gm.call(request))
    faces[:] = [3, 18, 10]  # the hero low, the companion high
    _delivered(world.rig.turn("Bandits at the ford!"))
    assert party._order(world) == []  # noqa: SLF001 — nothing lands before the answer
    assert gm.asked() == []
    _reload(world, session_factory)
    view = world.sequences.current(world.rig.story_id)
    assert view is not None and view.pending_decision is not None
    assert f"swap:{sheet}" in [o.option_id for o in view.pending_decision.options]
    ready = world.answer(f"swap:{sheet}")
    _reload(world, session_factory)
    _delivered(world.resume(ready.sequence_id))
    asked = gm.asked()
    assert len(asked) == 1 and "[Companion choice]" in asked[0]  # its willingness
    order = party._order(world)  # noqa: SLF001
    assert order[0] == me and len(order) == 3
    assert world.drawn.count("1d20") == 3, world.drawn  # type: ignore[attr-defined]
    again = world.resume(ready.sequence_id)
    assert again.disposition is PipelineDisposition.PIPELINE_ERROR
    assert party._order(world) == order  # noqa: SLF001
    assert len(gm.asked()) == 1


@pytest.fixture()
def tired_monk_world(opened: Any) -> _World:  # noqa: F811
    """A Monk 3 on the selected C28 release, 2 Focus Points expended, 3 of
    20 Hit Points."""
    index = _base()

    def build(ix: Any) -> Any:
        state = legal_character(ix, "classes.monk", 3, subclass=OPEN_HAND)
        counters = tuple(
            (
                c.model_copy(update={"expended": 2})
                if c.counter_id == "classes.monk:focus_points"
                else c
            )
            for c in state.usage_counters or ()
        )
        hp = HitPoints(current=3, maximum=20, temporary=0)
        return state.model_copy(update={"usage_counters": counters, "hit_points": hp})

    return opened(build, index)  # type: ignore[no-any-return]


def _base() -> Any:
    from tests.pipeline.rpg.test_rage import selected_index

    return selected_index()


def _focus(world: _World) -> int:
    return next(
        c.expended
        for c in world.state().usage_counters or ()
        if c.counter_id == "classes.monk:focus_points"
    )


def _episode(world: _World) -> Any:
    anchors = world.state().rest_anchors
    assert anchors is not None
    return anchors.episode


def test_metabolism_waits_on_the_interrupted_rest_and_settles_once_after_reload(
    tired_monk_world: _World, faces: list[int], session_factory: Any  # noqa: F811
) -> None:
    world = tired_monk_world
    world.adjudication.rolls = [
        _op("rest", check_label="Rest", rest_step="start", rest="long")
    ]
    _delivered(world.rig.turn("We make camp."))
    instance = _rest_instance(world)
    # Initiative stops the rest; Uncanny Metabolism waits on its settlement.
    world.adjudication.rolls = [_INITIATIVE]
    _delivered(world.rig.turn("Wolves circle the camp!"))
    assert world.sequences.current(world.rig.story_id) is None
    episode = _episode(world)
    assert episode.stopped_by is not None and episode.metabolism_waits == "ask"
    assert _focus(world) == 2 and world.state().hit_points.current == 3
    _reload(world, session_factory)
    # Before the settlement, the hero's own next roll waits: refused, and
    # nothing (no Focus) is used.
    world.adjudication.rolls = [_INITIATIVE]
    early = world.rig.turn("I roll again.")
    assert early.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "interruption is unsettled" in (early.pipeline_error_summary or "")
    assert _focus(world) == 2
    # The settlement (10 fresh minutes earn nothing) asks the question.
    world.adjudication.rolls = [
        _op(
            "rest",
            check_label="Rest",
            rest_step="interrupt",
            attestation={"instance_id": instance, "elapsed_seconds": 600},
        )
    ]
    _delivered(world.rig.turn("The wolves are upon us."))
    _reload(world, session_factory)
    view = world.sequences.current(world.rig.story_id)
    assert view is not None and view.pending_decision is not None
    assert "Uncanny Metabolism" in view.pending_decision.prompt
    ready = world.answer(metabolism.TAKE)
    _reload(world, session_factory)
    _delivered(world.resume(ready.sequence_id))
    # Read back: every Focus Point regained, 3 + the die's 3 + Monk level 3.
    assert _focus(world) == 0 and world.state().hit_points.current == 9
    [limit] = [
        c
        for c in world.state().usage_counters or ()
        if c.counter_id == metabolism.COUNTER
    ]
    assert limit.expended == 1
    again = world.resume(ready.sequence_id)
    assert again.disposition is PipelineDisposition.PIPELINE_ERROR
    assert _focus(world) == 0 and world.state().hit_points.current == 9
