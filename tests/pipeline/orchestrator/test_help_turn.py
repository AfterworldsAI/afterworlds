"""#231 M2 everyday: Help's attack option in delivered Turns, through the
orchestrator, the real adjudication pass and the store.

The hero helps against the wolf, naming the classed companion as its ally;
the Help is persisted on the wolf. The companion's next attack against the
wolf rolls with Advantage and spends it, so the wolf reloads without it. A
second Help, never used, ends when the hero's next turn begins. Helping an
ability check refuses the whole Turn and writes nothing.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from afterworlds.api.pipeline_wiring import _bounded_by
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.services.dnd5e_state import store as state_store
from tests.pipeline.orchestrator.test_companion_turn import (
    _as,
    _club_of,
    _companion,
    _companion_ref,
    _GameMaster,
    _provide,
)
from tests.pipeline.orchestrator.test_reroll_turn import (
    _delivered,
    _edge,
    _ref,
    _World,
    faces,  # noqa: F401 - fixture
    opened,  # noqa: F401 - fixture
)


def _help(world: _World, ally: UUID, option: str = "attack_roll") -> dict[str, Any]:
    return {
        "check_label": "Help",
        "subsystem_tag": "help",
        "visibility": "shown",
        "operation": "help",
        "help": {
            "option": option,
            "enemy": _ref(world.foe),
            "enemy_within_5_feet": True,
            "allies": [{"kind": "character", "subject_id": str(ally)}],
        },
    }


def _turn(world: _World, rolls: list[dict[str, Any]]) -> Any:
    _provide(world, _GameMaster(rolls))
    return world.rig.turn("They fight the wolf.")


def _wolf_helps(world: _World) -> list[Any]:
    """The Help effects the wolf's stored state holds, read afresh."""
    with world.rig.session_factory() as s:
        stored = state_store.get_creature(s, world.wolf)
    assert stored is not None
    return [
        e
        for e in stored.state.active_effects or ()
        if e.source.record_key == "glossary.help"
    ]


def test_a_help_is_persisted_spent_by_the_allys_attack_and_expires(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = opened()
    sheet = _companion(world)
    companion = _companion_ref(sheet)
    # Turn-bounded holders by production's own test (``_bounded_by``) over the
    # stored documents, read through the rig's reader (the rig stubs it empty
    # and binds an in-memory package production's loader cannot resolve).
    read = world.companion_read  # type: ignore[attr-defined]

    def bounded(story: UUID, ref: Any) -> list[Any]:
        with world.rig.session_factory() as s:
            wolf = state_store.get_creature(s, world.wolf)
        assert wolf is not None
        doc = wolf.state.model_dump(mode="json")
        return [read(story, world.foe)] if _bounded_by(doc, ref) else []

    world.adjudication.service._bounded_loader = bounded  # noqa: SLF001

    # Helping an ability check is refused before anything is written.
    refused = _turn(
        world, [_edge("begin_turn", world.me), _help(world, sheet, "ability_check")]
    )
    assert refused.disposition is PipelineDisposition.PIPELINE_ERROR
    assert _wolf_helps(world) == []

    _delivered(_turn(world, [_edge("begin_turn", world.me), _help(world, sheet)]))
    [helped] = _wolf_helps(world)
    assert helped.caster == world.me
    assert [t.subject_id for t in helped.targets] == [sheet]
    assert helped.ends.turn.boundary == "start" and helped.ends.turn.of == world.me

    _delivered(_turn(world, [_edge("end_turn", world.me)]))
    assert _wolf_helps(world) == [helped]  # the helper's end changes nothing

    # The companion's attack rolls two d20s and keeps the higher; spent.
    hp = world.wolf_hp()
    faces[:] = [2, 18]
    world.drawn.clear()  # type: ignore[attr-defined]
    _delivered(
        _turn(
            world,
            [_as(_edge("begin_turn", companion), sheet), _club_of(world, sheet, sheet)],
        )
    )
    assert "2d20kh1" in world.drawn  # type: ignore[attr-defined]
    assert world.wolf_hp() < hp
    assert _wolf_helps(world) == []
    _delivered(_turn(world, [_as(_edge("end_turn", companion), sheet)]))

    # A second Help, never used, ends when the hero's next turn begins.
    _delivered(_turn(world, [_edge("begin_turn", world.me), _help(world, sheet)]))
    assert len(_wolf_helps(world)) == 1
    _delivered(_turn(world, [_edge("end_turn", world.me)]))
    assert len(_wolf_helps(world)) == 1
    _delivered(_turn(world, [_edge("begin_turn", world.me)]))
    assert _wolf_helps(world) == []
