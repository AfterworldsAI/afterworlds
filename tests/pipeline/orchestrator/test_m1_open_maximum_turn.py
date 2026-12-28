"""CRD Issue 15d (#231) M1 AC2 on ordinary delivered Turns: no death read
from a Hit Point maximum an unrecorded increase may still raise
(``open_maximum``; docs issue-15d-srd-playability.md, the 26 December "one
open AC2 reading").

The acting Wizard 3 is a legacy Sage. Its background increase (Constitution,
Intelligence or Wisdom) is unrecorded, its Constitution is 8 and its stored
maximum is the 11 its build states without the increase. A Constitution +2
makes the maximum 14 (``character-creation.md``:810). The wolf's Bite does
1d6 + 2, and at most 14 on a Critical Hit. Massive damage kills when the
remainder past 0 is at least the maximum (``playing-the-game.md``:1219).

* A Bite that could kill on the stored 11 (current 3: 14 - 3 = 11) refuses
  before any die, shown and hidden. Nothing is written or audited, and the
  shown refusal names the sheet choice.
* Control: at current 11 the Bite cannot kill (14 - 11 < 11), so it
  delivers. (A later damaging operation in the same Turn is held at the
  adapter seam, ``test_m1_open_maximum``.)
* With the guard bypassed, a Critical Bite (14) at current 1 kills on the
  understated 11. That is the wrong answer the guard prevents.
* The sheet's own repair records the Constitution pick: maximum 14, current
  unchanged. The same Critical Bite then leaves the character dying, not
  dead, because 13 < 14.

The real adjudication pass and action-resolution sequence on the selected
release (``test_reroll_turn._world``).
"""

from __future__ import annotations

from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import DieSize
from afterworlds.models.dnd5e_state import HitPointGain, HitPoints
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import open_maximum
from afterworlds.services import rpg_sheet
from afterworlds.services.dnd5e_state import service as character_service
from afterworlds.services.dnd5e_state import store as state_store
from tests.pipeline.orchestrator import test_reroll_turn as reroll
from tests.pipeline.orchestrator.test_reroll_turn import (  # noqa: F401 (fixture)
    _audit,
    _delivered,
    _World,
    faces,
)
from tests.pipeline.rpg.test_rage import selected_index
from tests.services.dnd5e_state.builders import legal_character

SAGE = "character_origins.sage/ability_scores"
CON_PICK = (
    "feat_legality:raise:character_origins.sage:ability_scores:-:-:"
    "constitution=2,intelligence=1"
)


@pytest.fixture()
def sage(session_factory: Any, monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    worlds: list[_World] = []
    index = selected_index()
    # The repair's binding reads, as the rig's holdings reads are (_world).
    for module in (rpg_sheet, character_service):
        monkeypatch.setattr(module, "require_current", lambda *_a, **_k: None)
        monkeypatch.setattr(module, "authority_index", lambda *_a, **_k: index)

    def open_(current: int) -> _World:
        built = legal_character(index, "classes.wizard", 3)
        assert built.ability_scores is not None
        world = reroll._world(
            session_factory,
            monkeypatch,
            index=index,
            species=None,
            ability_adjustments=(),
            ability_scores=built.ability_scores.model_copy(update={"constitution": 8}),
            hit_point_gains=(
                HitPointGain(method="level_1"),
                HitPointGain(method="fixed"),
                HitPointGain(method="fixed"),
            ),
            hit_points=HitPoints(current=current, maximum=11, temporary=0),
        )
        # The rig's session state is the resolver's; the repair finds the
        # story's sheet as production does, by its session state.
        found = SimpleNamespace(character_sheet_id=world.rig.sheet.sheet_id)
        monkeypatch.setattr(
            rpg_sheet, "get_rpg_session_state_by_story", lambda *_a: found
        )
        worlds.append(world)
        return world

    yield open_
    for w in worlds:
        w.rig.orch.close()


def _bite(world: _World, visibility: str = "shown") -> dict[str, Any]:
    return {
        "check_label": "The wolf bites",
        "subsystem_tag": "attack",
        "visibility": visibility,
        "operation": "creature_attack",
        "creature_attack": {
            "attacker": reroll._ref(world.foe),
            "entry": "Bite",
            "target": reroll._ref(world.me),
            "range": "within_reach",
            "cover": "none",
            "attacker_light": "bright",
            "target_light": "bright",
            "allies_within_5_feet_of_target": [],
        },
    }


def _wolf_turn(world: _World, *bites: dict[str, Any]) -> Any:
    world.adjudication.rolls = [
        reroll._edge("begin_turn", world.foe),
        *bites,
        reroll._edge("end_turn", world.foe),
    ]
    return world.rig.turn("The wolf lunges.")


def _stored(world: _World) -> Any:
    with world.rig.session_factory() as s:
        stored = state_store.get_character(s, world.rig.sheet.sheet_id)
    assert stored is not None
    return stored


def test_the_legacy_sheet_is_as_described() -> None:
    index = selected_index()
    built = legal_character(index, "classes.wizard", 3)
    assert built.ability_scores is not None
    state = built.model_copy(
        update={
            "ability_adjustments": (),
            "ability_scores": built.ability_scores.model_copy(
                update={"constitution": 8}
            ),
            "hit_point_gains": (
                HitPointGain(method="level_1"),
                HitPointGain(method="fixed"),
                HitPointGain(method="fixed"),
            ),
        }
    )
    from afterworlds.pipeline.rpg import sheet_legality

    assert sheet_legality.stated_maximum(index, state)[0] == 11
    assert open_maximum.rise(index, state) == 3
    assert {c.die for c in state.hit_point_dice or ()} == {DieSize.D6}


def test_a_bite_that_could_kill_by_the_maximum_refuses_before_any_die(
    sage: Any, faces: list[int]  # noqa: F811
) -> None:
    world = sage(3)
    before = _stored(world)
    told: dict[str, str] = {}
    for visibility in ("shown", "hidden"):
        world.adjudication.raised.clear()
        refused = _wolf_turn(world, _bite(world, visibility))
        assert refused.disposition is PipelineDisposition.PIPELINE_ERROR
        assert world.drawn == [] and _audit(world) == []
        after = _stored(world)
        assert (after.revision, after.state) == (before.revision, before.state)
        assert world.wolf_hp() == 40
        # Hidden, the raised refusal is generic; its cause is the precise one.
        precise = [str(e.__cause__ or e) for e in world.adjudication.raised]
        assert any(
            SAGE in p and "this damage can reach the Hit Point maximum" in p
            for p in precise
        ), precise
        told[visibility] = refused.pipeline_error_summary or ""
    assert (
        SAGE in told["shown"] and "make the choice on the sheet first" in told["shown"]
    )
    kind = told["shown"].split("]", 1)[0] + "]"
    assert told["hidden"].startswith(kind)
    assert SAGE not in told["hidden"]


def test_a_bite_that_cannot_kill_delivers_on_the_stored_maximum(
    sage: Any, faces: list[int]  # noqa: F811
) -> None:
    """d20 15 hits, the d6 3: 5 damage, 11 -> 6."""
    world = sage(11)
    _delivered(_wolf_turn(world, _bite(world)))
    assert world.drawn == ["1d20", "1d6"], world.drawn
    assert _stored(world).state.hit_points == HitPoints(
        current=6, maximum=11, temporary=0
    )


def _critical(world: _World, d20: list[int]) -> None:
    d20[:] = [20]
    world.others[:] = [6, 6]  # type: ignore[attr-defined]
    _delivered(_wolf_turn(world, _bite(world)))
    assert world.drawn == ["1d20", "2d6"], world.drawn


def test_bypassed_the_understated_maximum_kills(
    sage: Any, faces: list[int], monkeypatch: pytest.MonkeyPatch  # noqa: F811
) -> None:
    """The controlled negative: 14 at current 1 leaves 13 past 0, at least
    the stored 11."""
    monkeypatch.setattr(open_maximum, "before_damage", lambda *_a, **_k: None)
    monkeypatch.setattr(open_maximum, "unanswered_death", lambda *_a, **_k: None)
    world = sage(1)
    _critical(world, faces)
    state = _stored(world).state
    assert state.death_state is not None and state.death_state.dead


def test_the_sheet_pick_raises_the_maximum_and_the_bite_resolves_on_it(
    sage: Any, faces: list[int]  # noqa: F811
) -> None:
    world = sage(1)
    with world.rig.session_factory() as s, s.begin():
        done = rpg_sheet.repair(
            s,
            world.rig.story_id,
            None,
            expected_revision=_stored(world).revision,
            confirm=True,
            now="t",
            choose=(CON_PICK,),
        )
    assert (done.maximum_from, done.maximum_to) == (11, 14)
    assert (done.current_from, done.current_to) == (1, 1)
    assert _stored(world).state.hit_points == HitPoints(
        current=1, maximum=14, temporary=0
    )
    _critical(world, faces)
    state = _stored(world).state
    assert state.hit_points is not None and state.hit_points.current == 0
    assert state.death_state is not None and not state.death_state.dead
