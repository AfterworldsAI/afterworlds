"""#231 M2: a resumed flight's held fall (``hold_fall``) whose answer rests
on a discovery scan, and the refusal when the story it read moves.

Built on :mod:`.test_flight_live_turn`'s live harness, in a player-rolled
story, past a goblin warrior (F8) and an Ankylosaurus (its reach-10 Tail, F10,
Prone): the Tail grounds the flier 10 ft up on what was the final delivery,
and the fall's 1d6 is the Sojourner's.

Neither question behind the scan is reachable on this path in play, so the
scan is forced (a test seam, not gameplay):

* Relentless Rage: a raging mover's map moves are held before pricing
  (``spatial_turn`` holds an active effect outside ``_NOT_SPEED``, Rage
  included, with ``EFFECT_HELD``), so a raging flier never pauses mid-move.
* Slow Fall: every Monk who has it has Deflect Attacks, and an attack on a
  Deflect holder refuses the Turn ("classes.monk.deflect_attacks can change
  attacks against it and is not executable here"), so the grounding hit never
  resolves.

The forced scan runs production's ``fall_auras`` on the production discovery
reader (``story_revisions``), which is what ``hold_fall`` stores.
"""

from __future__ import annotations

import json
from typing import Any
from uuid import uuid4

import pytest

from afterworlds.models.dnd5e_state import HitPoints
from afterworlds.persistence.orm.rpg import ActionResolutionSequenceORM
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import falls
from afterworlds.services.dnd5e_state import store as state_store
from afterworlds.services.dnd5e_state.turn import story_revisions
from tests.pipeline.orchestrator.test_flight_live_turn import (  # noqa: F401
    PAST_TWO,
    _audits,
    _delivered,
    _Live,
    _start_flight,
    live,
)
from tests.pipeline.orchestrator.test_reroll_turn import (  # noqa: F401 (fixture)
    _World,
    faces,
)


def _scanned(world: _Live, monkeypatch: pytest.MonkeyPatch) -> None:
    """Production's discovery reader and fall-aura scan on the real service
    (``api/pipeline_wiring`` wires both; the story has no aura holder), and
    the scan forced as Relentless Rage's question would run it."""
    service = world.adjudication.service
    factory = world.rig.session_factory

    def revisions(story_id: Any) -> Any:
        with factory() as s:
            return story_revisions(s, story_id)

    service._discovery_reader = revisions  # noqa: SLF001
    world.adjudication.fall_auras = service.fall_auras  # type: ignore[attr-defined]
    monkeypatch.setattr(falls, "relentless_asked", lambda _fall, _mover: True)


def _discovery(world: _Live, sequence_id: Any) -> Any:
    with world.rig.session_factory() as s:
        row = s.get(ActionResolutionSequenceORM, str(sequence_id))
        assert row is not None
        return json.loads(row.reads_json)["discovery"]


def _joined(world: _Live) -> None:
    """A second goblin joins the story: the membership the scan read moves."""
    with world.rig.session_factory() as s:
        goblin = state_store.get_creature(s, world.wolf)
        assert goblin is not None
        state_store.create_creature(
            s,
            world.rig.story_id,
            "Newcomer",
            goblin.state,
            world.adjudication.index.binding,
            now="t",
            creature_id=uuid4(),
        )
        s.commit()


def _held_and_failed(
    live: Any, faces: list[int], monkeypatch: pytest.MonkeyPatch  # noqa: F811
) -> tuple[_Live, Any, int, Any, list[str]]:
    """Past both, the Tail's fall held with the forced scan, and the held
    Turn's narration failed once."""
    world = live(
        on_map=True,
        foe="monsters.goblins.goblin_warrior",
        entry="Scimitar",
        second=("animals.ankylosaurus", "Tail", "D10"),
        hit_points=HitPoints(current=44, maximum=44, temporary=0),
        player=True,
    )
    _scanned(world, monkeypatch)
    _delivered(world.turn("I spread my spectral wings.", _start_flight()))
    faces[:] = [18, 18]
    _delivered(world.turn("I dash past them.", drawn=PAST_TWO))
    assert world.where() == ("F8", 5)
    ready = world.answer("keep_going")
    revisions = len(world.rig.revisions())
    writer = world.rig.orch._writer_service  # noqa: SLF001
    writer.raise_exc = RuntimeError("writer down")
    assert world.resume(ready.sequence_id).disposition is (
        PipelineDisposition.PIPELINE_ERROR
    )
    writer.raise_exc = None
    held = _discovery(world, ready.sequence_id)
    assert held, "the hold stored no discovery"
    drawn = list(_World.drawn)  # type: ignore[attr-defined]
    assert drawn == ["1d20", "1d6", "1d20", "1d10"]
    return world, ready, revisions, held, drawn


def test_a_held_fall_rests_on_the_story_its_scan_read_and_refuses_when_it_moves(
    live: Any, faces: list[int], monkeypatch: pytest.MonkeyPatch  # noqa: F811
) -> None:
    """The hold stores the scan's story on the sequence before narration. The
    held Turn's narration fails; then a creature joins the story. The retry is
    refused (the answer would rest on a story that moved) and nothing of it
    lands: no Tail, landing, Prone, fall audit, map revision or die, and no
    die is offered. The stored story is what the hold wrote."""
    world, ready, revisions, held, drawn = _held_and_failed(live, faces, monkeypatch)
    _joined(world)
    retried = world.resume(ready.sequence_id)
    assert retried.disposition is not PipelineDisposition.DELIVERED
    assert "changed" in str(retried.pipeline_error_summary), retried
    assert int(world.state().hit_points.current) == 44 - 5
    assert world.where() == ("F8", 5) and not world.state().conditions
    assert len(world.rig.revisions()) == revisions
    assert not any(r.check_label.startswith("Fall") for r in _audits(world))
    assert _World.drawn == drawn  # type: ignore[attr-defined]
    view = world.sequences.current(world.rig.story_id)
    assert view is not None and view.pending_roll is None
    assert _discovery(world, ready.sequence_id) == held


def test_the_same_held_fall_retries_when_the_story_stands(
    live: Any, faces: list[int], monkeypatch: pytest.MonkeyPatch  # noqa: F811
) -> None:
    """The control: with the forced scan and stored story, but nobody
    joining, the retry delivers the held Turn (Tail, landing, the die asked)
    with nothing drawn, and the Sojourner's 3 applies the fall once."""
    world, ready, _revisions, held, drawn = _held_and_failed(live, faces, monkeypatch)
    _delivered(world.resume(ready.sequence_id))
    assert int(world.state().hit_points.current) == 44 - 5 - 7
    assert world.where() == ("F10", 0)
    assert _World.drawn == drawn  # type: ignore[attr-defined]
    # The checkpoint re-read the story (the Tail moved the hero's revision):
    # the die's answer rests on the story as it now stands.
    with world.rig.session_factory() as s:
        now = story_revisions(s, world.rig.story_id)
    stored = _discovery(world, ready.sequence_id)
    assert stored != held and stored == json.loads(json.dumps(sorted(now)))
    view = world.sequences.current(world.rig.story_id)
    assert view is not None and view.pending_roll is not None
    done = world.roll(3)
    _delivered(world.resume(done.sequence_id))
    assert int(world.state().hit_points.current) == 44 - 5 - 7 - 3
    assert sum(r.check_label.startswith("Fall") for r in _audits(world)) == 1
