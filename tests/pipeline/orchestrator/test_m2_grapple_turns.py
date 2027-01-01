"""CRD Issue 15d (#231 M2 P1-04): ending a grapple on ordinary delivered
Turns, through the orchestrator, the real adjudication pass and the real
action-resolution sequence, each sheet read back from the store.

A GameMaster-run companion escapes a grapple (its check the GameMaster's
statement, never the Sojourner's) on its own Turn, paying its own action; the
hero releases a grapple for nothing; the hero's own escape asks the
Sojourner which check through the normal pause, is committed and replayed
once on resume, and never asked again. A companion can't release a grapple
the hero holds.

Authority: the native C28 preview (:func:`tests.pipeline.rpg.test_grapple.c28`)
under the stand-in recertification (``recertified``), as the route tests.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

import pytest

from afterworlds.ingestion.mechanical.representation import ConditionKind, DieSize
from afterworlds.models.dnd5e_state import ConditionInstance, SubjectReference
from afterworlds.models.enums import ConditionVisibility
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.services.dnd5e_state import store as state_store
from afterworlds.services.dnd5e_state.holdings import Holder, HolderKind, items_held_by
from tests.pipeline.orchestrator import test_companion_turn as party
from tests.pipeline.orchestrator.test_m2_companion_recovery_turns import (
    _actions,
    _Choices,
    _companion_turn,
    _named,
    _ref,
)
from tests.pipeline.orchestrator.test_m2_recovery_turns import (  # noqa: F401
    _hero,
    candidate,
    faces,
    opened,
)
from tests.pipeline.orchestrator.test_reroll_turn import _delivered, _edge, _World
from tests.pipeline.rpg.test_grapple import c28
from tests.pipeline.rpg.test_grapple_route import recertified  # noqa: F401

pytestmark = pytest.mark.usefixtures("recertified")

# A Wizard: no feature adds to an escape check (a Fighter's Tactical Mind
# would, and refuses as not executable here).
_WIZARD = _hero("classes.wizard", 3, DieSize.D6, hp=20)


@pytest.fixture(scope="module")
def preview() -> Any:
    return c28()


def _held_by(grappler: UUID) -> ConditionInstance:
    return ConditionInstance(
        instance_id="hold",
        condition=ConditionKind.GRAPPLED,
        visibility=ConditionVisibility.VISIBLE,
        referent=SubjectReference(kind="character", subject_id=grappler),
        escape_dc=9,
    )


def _end(operation: str, grappled: UUID, grappler: UUID, skill: str | None) -> Any:
    return {
        "check_label": operation.replace("_", " ").title(),
        "subsystem_tag": "combat",
        "visibility": "shown",
        "operation": operation,
        "grapple_end": {
            "grappled": _named(grappled),
            "grappler": _named(grappler),
            "skill": skill,
        },
    }


def _conditions(world: _World, sheet: UUID) -> list[Any]:
    return list(party._sheet(world, sheet).state.conditions or ())  # noqa: SLF001


def _hold_hero(world: _World, grappler: UUID) -> None:
    with world.rig.session_factory() as s:
        stored = state_store.get_character(s, world.rig.sheet.sheet_id)
        assert stored is not None
        state_store.save_state(
            s,
            "character",
            stored.sheet_id,
            stored.state.model_copy(update={"conditions": (_held_by(grappler),)}),
            expected_revision=stored.revision,
            expected_binding=stored.binding,
            now="t",
        )
        s.commit()


def _grapple(target: SubjectReference, held: list[dict[str, Any]], **kw: Any) -> Any:
    return {
        "check_label": "Grapple",
        "subsystem_tag": "attack",
        "visibility": "shown",
        "operation": "weapon_attack",
        "weapon_attack": {
            "weapon_item_id": None,
            "unarmed_strike": "grapple_option",
            "target": {"kind": target.kind, "subject_id": str(target.subject_id)},
            "range": "within_reach",
            "cover": "none",
            "attacker_light": "bright",
            "target_light": "bright",
            "hands": {"held": held, "free_hands": 2 - len(held)},
            **kw,
        },
    }


def _wolf_conditions(world: _World) -> list[Any]:
    with world.rig.session_factory() as s:
        stored = state_store.get_creature(s, world.wolf)
    assert stored is not None
    return list(stored.state.conditions or ())


def _club(world: _World, sheet: UUID) -> list[dict[str, Any]]:
    with world.rig.session_factory() as s:
        [club] = items_held_by(s, Holder(HolderKind.CHARACTER, sheet))
    return [{"item_id": str(club.item_id), "hands": 1}]


def test_the_heros_grapple_persists_its_link_and_is_released_later(
    opened: Any, faces: list[int], preview: Any  # noqa: F811
) -> None:
    world = opened(_WIZARD, preview)
    faces[:] = [1]  # the wolf's save
    gm = _Choices(
        [
            _edge("begin_turn", world.me),
            _grapple(world.foe, [], save_ability="strength"),
        ]
    )
    party._provide(world, gm)  # noqa: SLF001
    _delivered(world.rig.turn("I seize the wolf."))
    [held] = _wolf_conditions(world)
    assert held.condition is ConditionKind.GRAPPLED and held.referent == world.me
    assert held.escape_dc is not None
    assert _actions(world, world.me) == 1
    # Read back on a later Turn: the hero lets go, for nothing.
    release = _end("release_grapple", world.wolf, world.rig.sheet.sheet_id, None)
    release["grapple_end"]["grappled"] = {
        "kind": "creature",
        "subject_id": str(world.wolf),
    }
    party._provide(world, _Choices([release]))  # noqa: SLF001
    _delivered(world.rig.turn("I let it go."))
    assert _wolf_conditions(world) == [] and world.drawn == ["1d20"]  # type: ignore[attr-defined]


def test_a_companions_grapple_on_the_hero_asks_the_sojourners_save(
    opened: Any, faces: list[int], preview: Any  # noqa: F811
) -> None:
    world = opened(_WIZARD, preview)
    sheet = party._companion(world)  # noqa: SLF001
    grab = _grapple(world.me, _club(world, sheet), save_ability=None)
    gm = _Choices(
        [
            party._as(_edge("begin_turn", _ref(sheet)), sheet),  # noqa: SLF001
            party._as(grab, sheet),  # noqa: SLF001
        ]
    )
    party._provide(world, gm)  # noqa: SLF001
    world.rig.turn("Tamsin pins the hero, in jest.")
    assert gm.asked() == []  # the hero's save is never the GameMaster's
    view = world.sequences.current(world.rig.story_id)
    assert view is not None and view.pending_decision is not None
    assert world.drawn == []  # type: ignore[attr-defined]
    faces[:] = [1]
    ready = world.answer("dexterity")
    _delivered(world.resume(ready.sequence_id))
    assert world.drawn == ["1d20"]  # type: ignore[attr-defined]
    [held] = world.state().conditions
    assert held.condition is ConditionKind.GRAPPLED and held.referent == _ref(sheet)
    assert _actions(world, _ref(sheet)) == 1 and _actions(world, world.me) == 0
    again = world.resume(ready.sequence_id)
    assert again.disposition is PipelineDisposition.PIPELINE_ERROR
    assert world.drawn == ["1d20"]  # type: ignore[attr-defined]


def test_a_companion_escapes_on_its_turn_with_the_gamemasters_check(
    opened: Any, faces: list[int], preview: Any  # noqa: F811
) -> None:
    world = opened(_WIZARD, preview)
    hero = world.rig.sheet.sheet_id
    sheet = party._companion(world, conditions=(_held_by(hero),))  # noqa: SLF001
    # Unstated, the companion's check is not guessed: refused before any die.
    blank, gm = _companion_turn(world, sheet, _end("escape_grapple", sheet, hero, None))
    assert blank.disposition is PipelineDisposition.PIPELINE_ERROR
    # A missing-state refusal is reworded for the party; the raised one names it.
    assert "stated by the GameMaster" in str(world.adjudication.raised[-1])
    assert world.drawn == [] and _conditions(world, sheet)  # type: ignore[attr-defined]
    done, gm = _companion_turn(
        world, sheet, _end("escape_grapple", sheet, hero, "acrobatics")
    )
    _delivered(done)
    assert gm.asked() == [] and world.sequences.current(world.rig.story_id) is None
    assert world.drawn == ["1d20"]  # type: ignore[attr-defined]
    assert _conditions(world, sheet) == []
    assert _actions(world, _ref(sheet)) == 1 and _actions(world, world.me) == 0


def test_the_hero_releases_for_nothing_and_a_companion_cannot_release_it(
    opened: Any, faces: list[int], preview: Any  # noqa: F811
) -> None:
    world = opened(_WIZARD, preview)
    hero = world.rig.sheet.sheet_id
    sheet = party._companion(world, conditions=(_held_by(hero),))  # noqa: SLF001
    release = _end("release_grapple", sheet, hero, None)
    # The grapple is the hero's: its companion Turn can't let it go.
    taken, _ = _companion_turn(world, sheet, release)
    assert taken.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "acting character" in (taken.pipeline_error_summary or "")
    assert _conditions(world, sheet)
    gm = _Choices([_edge("begin_turn", world.me), release])
    party._provide(world, gm)  # noqa: SLF001
    _delivered(world.rig.turn("I let Tamsin go."))
    assert world.drawn == [] and _conditions(world, sheet) == []  # type: ignore[attr-defined]
    assert _actions(world, world.me) == 0


def test_the_heros_escape_asks_the_sojourner_once_and_replays_once(
    opened: Any, faces: list[int], preview: Any  # noqa: F811
) -> None:
    world = opened(_WIZARD, preview)
    sheet = party._companion(world)  # noqa: SLF001
    _hold_hero(world, sheet)
    hero = world.rig.sheet.sheet_id
    # Stated by the GameMaster: the hero's check is the Sojourner's, refused.
    stated = _Choices(
        [
            _edge("begin_turn", world.me),
            _end("escape_grapple", hero, sheet, "athletics"),
        ]
    )
    party._provide(world, stated)  # noqa: SLF001
    refused = world.rig.turn("I break free.")
    assert refused.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "asked, never stated" in (refused.pipeline_error_summary or "")
    assert world.drawn == [] and world.state().conditions  # type: ignore[attr-defined]
    gm = _Choices(
        [_edge("begin_turn", world.me), _end("escape_grapple", hero, sheet, None)]
    )
    party._provide(world, gm)  # noqa: SLF001
    world.rig.turn("I break free.")
    assert gm.asked() == []  # never the GameMaster's
    view = world.sequences.current(world.rig.story_id)
    assert view is not None and view.pending_decision is not None
    assert world.drawn == []  # type: ignore[attr-defined] — asked before the die
    ready = world.answer("athletics")
    _delivered(world.resume(ready.sequence_id))
    assert world.drawn == ["1d20"]  # type: ignore[attr-defined]
    assert not world.state().conditions
    assert _actions(world, world.me) == 1
    again = world.resume(ready.sequence_id)
    assert again.disposition is PipelineDisposition.PIPELINE_ERROR
    assert world.drawn == ["1d20"]  # type: ignore[attr-defined] — nothing redrawn
