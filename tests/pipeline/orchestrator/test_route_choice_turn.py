"""A move into a sketched area (issue #211, acceptance 8 and 15; ADR-015b
15b-47): refined on demand, or, after two refusals, settled on the coarse
facts or left to the Sojourner as "Path A or Path B".

The mill starts as a sketch. ``fixture.build(two_ways=True)`` adds a second
way in, the loading bay door on the line between H8 and I8, so the yard and
the mill are joined twice.
"""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest

from afterworlds.entitlement.enums import RuntimeAccessPath
from afterworlds.mapper import coords, fixture, store
from afterworlds.mapper.models import (
    MoveToken,
    PlaceToken,
    RefineArea,
    SetFeatureState,
    SetZone,
    Snapshot,
    Token,
    Zone,
)
from afterworlds.mapper.updates import UpdateRefused, apply_all
from afterworlds.models.dnd5e_state import (
    InitiativeEntry,
    ReadiedAction,
    ReadyResponse,
    ReadyTrigger,
    SubjectReference,
)
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg.models import (
    AdjudicationPassResult,
    PlayerInputRequired,
)
from afterworlds.pipeline.rpg.route_choice import PROMPT, RouteChoice, refine
from afterworlds.pipeline.rpg.sequence import Delivery
from afterworlds.pipeline.rpg.spatial_turn import UNDRAWN_HERE, RouteRefused, happened
from afterworlds.pipeline.rpg.steps import MoveContinuation, SequenceStart
from afterworlds.pipeline.safety.models import SafetyTarget
from afterworlds.services.dnd5e_state import coordination
from afterworlds.services.dnd5e_state import store as character_store
from afterworlds.services.dnd5e_state.turn import TurnCharacter
from tests.pipeline.orchestrator.test_encounter_movement import _reader
from tests.pipeline.orchestrator.test_opportunity_attack_turn import (
    _deliver,
    _Pausing,
    _Reacting,
    _Sequences,
)
from tests.pipeline.orchestrator.test_spatial_turn import (
    SOJOURNER,
    _make_rig,
    _NoRolls,
    _Rig,
)
from tests.pipeline.rpg.test_reactions import GOBLIN_TEMPLATE
from tests.pipeline.rpg.test_weapon_attacks import _creature

_HIDDEN = (fixture.HIDDEN_PIT, fixture.LURKER, fixture.SECRET_DOOR)

#: The hero a square nearer the mill than the fixture puts it, so the
#: route to either way and the step through it fit its 30-ft Speed (the step
#: through the way costs movement: Codex round 8).
_NEARER = MoveToken(
    base_revision=0,
    token_id=fixture.HERO,
    route=tuple(coords.parse(q) for q in ("B5", "C4", "D4")),
)


def _near(truth: Snapshot) -> Snapshot:
    return apply_all(truth, [_NEARER], current_revision=0, seed=fixture.SEED)


def _refused(
    truth: Snapshot, update: RefineArea, seed: int
) -> tuple[None, None, tuple[str, ...]]:
    return None, None, ("too cramped", "too cramped")


def _rig(session_factory: Any, snapshot: Snapshot, **kw: Any) -> _Rig:
    return _make_rig(session_factory, snapshot, **kw)


@pytest.fixture()
def refused_two_ways(session_factory: Any) -> Any:
    r = _rig(session_factory, _near(fixture.build(two_ways=True)), refiner=_refused)
    yield r
    r.orch.close()


def test_a_move_into_the_sketch_refines_it_first(session_factory: Any) -> None:
    r = _rig(session_factory, fixture.build())
    try:
        scene = r.spatial.prepare(r.story_id, "I head into the mill.")
        assert scene is not None and scene.intent is not None
        [staged] = scene.staged_first
        assert isinstance(staged, RefineArea) and staged.area == "mill"
        assert scene.before is not None
        assert scene.revision.revision == scene.before.revision + 1
        mill = scene.revision.snapshot.area("mill")
        assert mill is not None
        # The move ends across a way into the mill, now gridded.
        assert mill.contains(scene.intent.route[-1])
        assert scene.route_choice is None
    finally:
        r.orch.close()


def test_staging_checks_the_refinement_is_the_one_it_drew(
    session_factory: Any,
) -> None:
    """An outside edit that took the refinement's revision number is not
    mistaken for it: staging refuses the stale scene. (A second call on a
    scene already staged leaving it is covered by
    ``test_the_refinement_is_saved_ahead_of_the_move``.)"""
    r = _rig(session_factory, fixture.build())
    try:
        scene = r.spatial.prepare(r.story_id, "I head into the mill.")
        assert scene is not None and scene.before is not None
        base = scene.before.revision
        with r.session_factory() as s:
            store.stage_revision(
                s,
                map_id=scene.record.map_id,
                updates=[
                    SetFeatureState(
                        base_revision=base,
                        feature_id=fixture.MILL_DOOR,
                        state="open",
                    )
                ],
                base_revision=base,
                now=datetime.now(UTC),
            )
            assert store.current_revision(s, scene.record.map_id) == (
                scene.revision.revision
            )
            with pytest.raises(UpdateRefused):
                r.spatial.stage_first(s, scene, turn_id=uuid4())
    finally:
        r.orch.close()


def test_one_known_way_settles_the_move_on_coarse_facts(
    session_factory: Any,
) -> None:
    truth = apply_all(
        fixture.build(),
        [
            SetZone(
                base_revision=0,
                zone=Zone(zone_id=fixture.MILL_FLOOR, label="floor", area_id="mill"),
            )
        ],
        current_revision=0,
        seed=fixture.SEED,
    )
    r = _rig(session_factory, truth, refiner=_refused)
    try:
        scene = r.spatial.prepare(r.story_id, "I head into the mill.")
        assert scene is not None and scene.route_choice is None
        assert scene.intent is not None and scene.intent.coarse_hop is not None
        hop = scene.intent.coarse_hop
        assert (hop.via, hop.area) == (fixture.MILL_DOOR, "mill")
        assert scene.staged_first == ()
    finally:
        r.orch.close()


def test_ways_that_end_differently_leave_the_route_to_the_sojourner(
    refused_two_ways: _Rig,
) -> None:
    r = refused_two_ways
    scene = r.spatial.prepare(r.story_id, "I head into the mill.")
    assert scene is not None and scene.intent is None
    choice = scene.route_choice
    assert choice is not None
    assert [(c.letter, c.option_id) for c in choice.candidates] == [
        ("A", "path_a"),
        ("B", "path_b"),
    ]
    assert {c.hop.via for c in choice.candidates} == {
        fixture.LOADING_BAY,
        fixture.MILL_DOOR,
    }
    assert choice.revision == scene.revision.revision
    # The choice was judged on the player view: nothing hidden in it.
    encoded = json.dumps(choice.as_json())
    assert not any(h in encoded for h in _HIDDEN)
    assert RouteChoice.from_json(choice.as_json()) == choice
    planner = scene.planner_text()
    assert "Path A" in planner and "has not happened" in planner


def test_ways_that_end_alike_settle_on_the_first(session_factory: Any) -> None:
    """Both ways open into the same zone; only the goblin's reach sets them
    apart. Disengaging, that difference is gone: the first way settles the
    move and nothing is asked."""
    truth = apply_all(
        fixture.build(two_ways=True),
        [
            SetFeatureState(
                base_revision=0, feature_id=fixture.MILL_DOOR, state="open"
            ),
            _NEARER,
        ],
        current_revision=0,
        seed=fixture.SEED,
    )
    r = _rig(session_factory, truth, refiner=_refused)
    try:
        asked = r.spatial.prepare(r.story_id, "I head into the mill.")
        assert asked is not None and asked.route_choice is not None
        scene = r.spatial.prepare(r.story_id, "I disengage and head into the mill.")
        assert scene is not None and scene.route_choice is None
        assert scene.intent is not None and scene.intent.coarse_hop is not None
        assert scene.intent.coarse_hop.via == fixture.LOADING_BAY
        assert scene.intent.disengage
    finally:
        r.orch.close()


def test_two_shut_ways_still_differ(session_factory: Any) -> None:
    """A shut way stops the mover at it, so two shut ways end at two
    different ways: the Sojourner chooses."""
    truth = apply_all(
        fixture.build(two_ways=True),
        [
            SetFeatureState(
                base_revision=0, feature_id=fixture.LOADING_BAY, state="locked"
            ),
            SetFeatureState(
                base_revision=0, feature_id=fixture.MILL_DOOR, state="locked"
            ),
        ],
        current_revision=0,
        seed=fixture.SEED,
    )
    r = _rig(session_factory, truth, refiner=_refused)
    try:
        scene = r.spatial.prepare(r.story_id, "I head into the mill.")
        assert scene is not None and scene.route_choice is not None
        assert {c.hop.passable for c in scene.route_choice.candidates} == {False}
    finally:
        r.orch.close()


def test_a_chosen_route_resolves_through_its_way(refused_two_ways: _Rig) -> None:
    r = refused_two_ways
    scene = r.spatial.prepare(r.story_id, "I head into the mill.")
    assert scene is not None and scene.route_choice is not None
    choice = scene.route_choice
    path_b = choice.candidates[1]
    chosen = r.spatial.prepare_chosen(r.story_id, choice, "path_b")
    assert chosen.intent is not None
    assert chosen.intent.source == "chosen"
    assert chosen.intent.coarse_hop == path_b.hop
    assert chosen.intent.route == path_b.route


def test_an_answer_not_offered_is_refused(refused_two_ways: _Rig) -> None:
    r = refused_two_ways
    scene = r.spatial.prepare(r.story_id, "I head into the mill.")
    assert scene is not None and scene.route_choice is not None
    with pytest.raises(RouteRefused, match="not one offered"):
        r.spatial.prepare_chosen(r.story_id, scene.route_choice, "path_z")


def test_an_answer_on_a_map_that_moved_on_is_refused(
    refused_two_ways: _Rig,
) -> None:
    r = refused_two_ways
    scene = r.spatial.prepare(r.story_id, "I head into the mill.")
    assert scene is not None and scene.route_choice is not None
    stale = RouteChoice(
        area=scene.route_choice.area,
        area_label=scene.route_choice.area_label,
        candidates=scene.route_choice.candidates,
        revision=scene.route_choice.revision + 1,
        map_id=scene.route_choice.map_id,
    )
    with pytest.raises(RouteRefused):
        r.spatial.prepare_chosen(r.story_id, stale, "path_a")


def test_an_answer_after_another_scene_became_active_is_refused(
    refused_two_ways: _Rig,
) -> None:
    """Codex round 17: revisions count within one map, so a choice asked on
    one scene is refused once another scene is the active one, even at the
    same revision number."""
    r = refused_two_ways
    scene = r.spatial.prepare(r.story_id, "I head into the mill.")
    assert scene is not None and scene.route_choice is not None
    assert scene.route_choice.map_id == str(scene.record.map_id)
    with r.session_factory() as s:
        other = store.begin_scene(
            s,
            story_id=r.story_id,
            place_key="elsewhere",
            label="elsewhere",
            snapshot=scene.revision.snapshot,
            seed=1,
            now=datetime.now(UTC),
        )
        s.commit()
    assert other.map_id != scene.record.map_id
    assert other.revision == scene.route_choice.revision
    with pytest.raises(RouteRefused):
        r.spatial.prepare_chosen(r.story_id, scene.route_choice, "path_a")


def test_a_stored_choice_without_its_map_is_refused(refused_two_ways: _Rig) -> None:
    r = refused_two_ways
    scene = r.spatial.prepare(r.story_id, "I head into the mill.")
    assert scene is not None and scene.route_choice is not None
    stored = scene.route_choice.as_json()
    assert RouteChoice.from_json(stored) == scene.route_choice
    del stored["map_id"]
    with pytest.raises(RouteRefused):
        r.spatial.prepare_chosen(r.story_id, RouteChoice.from_json(stored), "path_a")


def test_the_candidates_start_on_the_mover(refused_two_ways: _Rig) -> None:
    r = refused_two_ways
    scene = r.spatial.prepare(r.story_id, "I head into the mill.")
    assert scene is not None and scene.route_choice is not None
    for c in scene.route_choice.candidates:
        assert coords.label(c.route[0]) == "D4"
        mill = scene.player.area("mill")
        assert mill is not None and mill.contains(c.hop.crossing)


# -- the whole Turn ----------------------------------------------------------


def _facts(r: _Rig) -> dict[str, Any]:
    [content] = [c for name, c in r.seen.writer if name == "rpg_movement"]
    return dict(json.loads(content))


def test_the_refinement_is_saved_ahead_of_the_move(session_factory: Any) -> None:
    truth = apply_all(
        fixture.build(),
        [SetFeatureState(base_revision=0, feature_id=fixture.MILL_DOOR, state="open")],
        current_revision=0,
        seed=fixture.SEED,
    )
    r = _rig(session_factory, truth)
    try:
        result = r.turn("I dash into the mill by way of E3.")
        assert result.disposition is PipelineDisposition.DELIVERED
        revs = r.revisions()
        refine, move = revs[-2], revs[-1]
        assert [u.op for u in refine.updates] == ["refine_area"]
        assert refine.turn_id == move.turn_id == result.turn_id
        assert "move_token" in [u.op for u in move.updates]
        mill = move.snapshot.area("mill")
        hero = move.snapshot.token(fixture.HERO)
        assert mill is not None and mill.level == "gridded"
        assert hero is not None and hero.square is not None
        assert _facts(r)["status"] == "completed"
        assert mill.contains(hero.square)
    finally:
        r.orch.close()


def test_a_failed_turn_saves_no_refinement(session_factory: Any) -> None:
    r = _rig(session_factory, fixture.build())
    try:
        before = r.revisions()
        writer = r.orch._writer_service
        writer.raise_exc = RuntimeError("writer down")  # type: ignore[attr-defined]
        result = r.turn("I head into the mill.")
        assert result.disposition is PipelineDisposition.PIPELINE_ERROR
        assert r.revisions() == before
    finally:
        r.orch.close()


def test_a_coarse_hop_lands_in_the_area(session_factory: Any) -> None:
    truth = apply_all(
        fixture.build(),
        [
            SetFeatureState(
                base_revision=0, feature_id=fixture.MILL_DOOR, state="open"
            ),
            SetZone(
                base_revision=0,
                zone=Zone(zone_id=fixture.MILL_FLOOR, label="floor", area_id="mill"),
            ),
            _NEARER,
        ],
        current_revision=0,
        seed=fixture.SEED,
    )
    r = _rig(session_factory, truth, refiner=_refused)
    try:
        result = r.turn("I head into the mill by way of E3.")
        assert result.disposition is PipelineDisposition.DELIVERED
        facts = _facts(r)
        assert facts["status"] == "completed"
        latest = r.revisions()[-1]
        assert latest.turn_id == result.turn_id
        [placed] = [
            p for p in latest.snapshot.coarse.placements if p.token_id == fixture.HERO
        ]
        assert placed.zone_id == fixture.MILL_FLOOR
        # Placed by the way it came through, so a later refinement keeps the
        # hero beside it (Codex round 6).
        assert placed.at is not None
        assert latest.snapshot.feature(placed.at) is not None
        hero = latest.snapshot.token(fixture.HERO)
        assert hero is not None and hero.square is None
    finally:
        r.orch.close()


def _hopped_in(session_factory: Any, refiner: Any) -> _Rig:
    """The hero stepped through the open mill door into the sketched mill."""
    truth = apply_all(
        fixture.build(),
        [
            SetFeatureState(
                base_revision=0, feature_id=fixture.MILL_DOOR, state="open"
            ),
            SetZone(
                base_revision=0,
                zone=Zone(zone_id=fixture.MILL_FLOOR, label="floor", area_id="mill"),
            ),
            _NEARER,
        ],
        current_revision=0,
        seed=fixture.SEED,
    )
    r = _rig(session_factory, truth, refiner=refiner)
    result = r.turn("I head into the mill by way of E3.")
    assert result.disposition is PipelineDisposition.DELIVERED
    hero = r.revisions()[-1].snapshot.token(fixture.HERO)
    assert hero is not None and hero.square is None
    return r


def test_a_move_from_the_sketch_draws_it_first(session_factory: Any) -> None:
    calls: list[int] = []

    def later(
        truth: Snapshot, update: RefineArea, seed: int
    ) -> tuple[Snapshot | None, RefineArea | None, tuple[str, ...]]:
        calls.append(1)
        return (
            _refused(truth, update, seed)
            if len(calls) == 1
            else refine(truth, update, seed)
        )

    r = _hopped_in(session_factory, later)
    try:
        hopped = r.revisions()[-1].revision
        # The mill is dark: the hero sees only the squares around it, and is
        # drawn in beside the door it came through (J6), so K7 is in sight.
        result = r.turn("I walk to K7.")
        assert result.disposition is PipelineDisposition.DELIVERED
        revisions = r.revisions()
        # The mill is drawn ahead of the move, then the hero walks on.
        drawn, moved = revisions[-2], revisions[-1]
        assert drawn.revision == hopped + 1
        mill = drawn.snapshot.area("mill")
        assert mill is not None and mill.level == "gridded"
        placed = drawn.snapshot.token(fixture.HERO)
        assert placed is not None and placed.square is not None
        assert mill.contains(placed.square)
        # Beside the mill door, as the hop placed it (Codex round 6).
        door = drawn.snapshot.feature(fixture.MILL_DOOR)
        assert door is not None and door.edge is not None
        assert any(
            max(abs(placed.square[0] - c), abs(placed.square[1] - row)) <= 1
            for c, row in door.edge.sides()
        )
        hero = moved.snapshot.token(fixture.HERO)
        assert hero is not None and hero.square is not None
        assert coords.label(hero.square) == "K7"
        assert _facts(r)["status"] == "completed"
    finally:
        r.orch.close()


def test_a_move_from_a_sketch_that_won_t_draw_is_held(session_factory: Any) -> None:
    r = _hopped_in(session_factory, _refused)
    try:
        before = r.revisions()
        result = r.turn("I walk back to the yard.")
        assert result.disposition is PipelineDisposition.DELIVERED
        assert r.revisions() == before
        notes = [c for name, c in r.seen.planner if name == "spatial_scene"]
        assert any(UNDRAWN_HERE in c for c in notes), notes
    finally:
        r.orch.close()


#: An ally of the hero's, for a square it only passes on the way in.
ALLY = "ally"


def _beside_the_door(
    session_factory: Any,
    adjudication: type[_Reacting] = _Reacting,
    sequences: Any = None,
    *,
    hero_to: str = "H5",
    goblin_to: str = "G6",
    ready_at: str | None = None,
    door_fits: str | None = None,
    ally_at: str | None = None,
) -> tuple[_Rig, _Reacting]:
    """The hero stands at the open mill door with the goblin beside it, in
    an encounter, the mill still a sketch that won't draw. With *ready_at*,
    the goblin has readied its Shortbow for when the hero enters it; with
    *door_fits*, the door is built for a creature of that size; with
    *ally_at*, an ally of the hero's stands on that square."""
    goblin = _creature(GOBLIN_TEMPLATE, hp=10)
    truth = apply_all(
        fixture.build(fixture.FixtureRefs(goblin_ref=f"creature:{goblin.subject_id}")),
        [
            SetFeatureState(
                base_revision=0, feature_id=fixture.MILL_DOOR, state="open"
            ),
            SetZone(
                base_revision=0,
                zone=Zone(zone_id=fixture.MILL_FLOOR, label="floor", area_id="mill"),
            ),
            MoveToken(
                base_revision=0,
                token_id=fixture.HERO,
                route=tuple(
                    coords.parse(q)
                    for q in ("B5", "C5", "D5", "E5", "F5", "G5", "H5")[
                        : ("B5", "C5", "D5", "E5", "F5", "G5", "H5").index(hero_to) + 1
                    ]
                ),
            ),
            MoveToken(
                base_revision=0,
                token_id=fixture.GOBLIN,
                route=tuple(
                    coords.parse(q)
                    for q in ("G8", "G7", "G6")[
                        : ("G8", "G7", "G6").index(goblin_to) + 1
                    ]
                ),
            ),
        ],
        current_revision=0,
        seed=fixture.SEED,
    )
    if ally_at is not None:
        truth = apply_all(
            truth,
            [
                PlaceToken(
                    base_revision=0,
                    token=Token(
                        token_id=ALLY,
                        glyph="A",
                        ref="npc:ally",
                        side="party",
                        label="Brannoc",
                        square=coords.parse(ally_at),
                    ),
                )
            ],
            current_revision=0,
            seed=fixture.SEED,
        )
    if door_fits is not None:
        truth = truth.model_copy(
            update={
                "features": tuple(
                    (
                        f.model_copy(update={"fits": door_fits})
                        if f.feature_id == fixture.MILL_DOOR
                        else f
                    )
                    for f in truth.features
                )
            }
        )
    reacting = adjudication(session_factory, goblin, taken=True, hits=False)
    holder: dict[str, Any] = {}

    def load(_story: Any, ref: Any) -> Any:
        return goblin if ref.kind == "creature" else holder["rig"].sheet

    r = _make_rig(
        session_factory,
        truth,
        refiner=_refused,
        coordination_reader=_reader(session_factory),
        adjudication=reacting,
        subject_loader=load,
        sequences=sequences,
    )
    holder["rig"] = r
    reacting.story_id = r.story_id
    hero = SubjectReference(kind="character", subject_id=r.sheet.sheet_id)
    goblin_ref = SubjectReference(kind="creature", subject_id=goblin.subject_id)
    with session_factory() as s:
        read = coordination.read(s, r.story_id)
        order = (
            InitiativeEntry(subject=hero, total=15),
            InitiativeEntry(subject=goblin_ref, total=9),
        )
        doc, start = coordination.start_encounter(
            read.document,
            (
                order
                if ready_at is None
                else tuple(
                    InitiativeEntry(subject=e.subject, total=24 - e.total)
                    for e in reversed(order)
                )
            ),
            encounter_id=uuid4(),
        )
        events = [start]
        if ready_at is not None:
            # The goblin's turn comes first: it readies, then ends it.
            doc, g_begin = coordination.apply_edge(
                doc, "begin", goblin_ref, begun_this_turn=False
            )
            doc, ready = coordination.ready(
                doc,
                ReadiedAction(
                    reactor=goblin_ref,
                    trigger=ReadyTrigger(squares=(ready_at,)),
                    response=ReadyResponse(kind="attack", entry="Shortbow"),
                ),
            )
            doc, g_end = coordination.apply_edge(
                doc, "end", goblin_ref, begun_this_turn=True
            )
            events += [g_begin, ready, g_end]
        doc, begin = coordination.apply_edge(doc, "begin", hero, begun_this_turn=False)
        events.append(begin)
        coordination.commit(s, read, doc, tuple(events), turn_id=uuid4(), now="t")
        s.commit()
    return r, reacting


def test_a_ready_before_an_open_way_can_stop_the_step_through_it(
    session_factory: Any,
) -> None:
    """A Ready set off on the route's last square, with the step through the
    open way still to take, is not the move's last trigger (Codex round 3):
    it can stop that step."""
    r, _ = _beside_the_door(
        session_factory, hero_to="G5", goblin_to="G8", ready_at="H5"
    )
    try:
        scene = r.spatial.prepare(r.story_id, "I head into the mill.")
        assert scene is not None and scene.intent is not None
        assert scene.intent.coarse_hop is not None
        [trigger] = [t for t in r.spatial.opportunities(scene) if t.kind == "ready"]
        assert coords.label(trigger.square) == "H5"
        assert trigger.last is False
    finally:
        r.orch.close()


def test_a_step_through_the_way_from_beside_it_can_provoke(
    session_factory: Any,
) -> None:
    """The step through the way leaves the goblin's reach, though no square
    of the yard is walked first."""
    r, reacting = _beside_the_door(session_factory)
    try:
        result = r.turn("I head into the mill.")
        assert (
            result.disposition is PipelineDisposition.DELIVERED
        ), result.pipeline_error_summary
        assert reacting.triggers is not None
        [trigger] = reacting.triggers
        assert coords.label(trigger.square) == "H5"
        assert _facts(r)["status"] == "completed"
    finally:
        r.orch.close()


@pytest.mark.parametrize("keep_going", [True, False])
def test_a_paused_step_through_the_way_keeps_its_hop(
    session_factory: Any, keep_going: bool
) -> None:
    """The goblin's attack pauses the hero at the door; keeping going still
    steps through it into the mill, and stopping leaves the hero at it."""
    sequences = _Sequences()
    r, reacting = _beside_the_door(session_factory, _Pausing, sequences)
    try:
        result = r.turn("I head into the mill.")
        assert (
            result.disposition is PipelineDisposition.DELIVERED
        ), result.pipeline_error_summary
        started = sequences.started
        assert started is not None and started.continuation is not None
        rest = started.continuation
        assert rest.hop is not None and rest.hop["zone"] == fixture.MILL_FLOOR
        assert MoveContinuation.load(rest.dump()).hop == rest.hop
        assert reacting.triggers is not None
        [trigger] = reacting.triggers
        stopped_by = None if keep_going else trigger.trigger_id
        _deliver(r, sequences, stopped_by)
        hero = r.revisions()[-1].snapshot.token(fixture.HERO)
        assert hero is not None
        if keep_going:
            assert hero.square is None
            [placed] = [
                p
                for p in r.revisions()[-1].snapshot.coarse.placements
                if p.token_id == fixture.HERO
            ]
            assert placed.zone_id == fixture.MILL_FLOOR
        else:
            assert coords.label(hero.square) == "H5"
    finally:
        r.orch.close()


def test_a_shut_way_stops_the_coarse_hop_at_it(session_factory: Any) -> None:
    truth = apply_all(
        fixture.build(),
        [
            SetZone(
                base_revision=0,
                zone=Zone(zone_id=fixture.MILL_FLOOR, label="floor", area_id="mill"),
            )
        ],
        current_revision=0,
        seed=fixture.SEED,
    )
    r = _rig(session_factory, truth, refiner=_refused)
    try:
        result = r.turn("I head into the mill by way of E3.")
        assert result.disposition is PipelineDisposition.DELIVERED
        facts = _facts(r)
        print(facts)
        assert facts["status"] == "stopped"
        assert facts["final_position"] == "H5"
        latest = r.revisions()[-1]
        hero = latest.snapshot.token(fixture.HERO)
        assert hero is not None and coords.label(hero.square) == "H5"
    finally:
        r.orch.close()


def test_a_refused_move_still_saves_the_refinement(session_factory: Any) -> None:
    """Walking, the hero can't reach the mill this Turn: the move is refused
    and the hero stays, but the mill, drawn for it, is kept."""
    r = _rig(session_factory, fixture.build())
    try:
        result = r.turn("I head into the mill by way of E3.")
        assert result.disposition is PipelineDisposition.DELIVERED
        assert _facts(r)["status"] == "refused"
        latest = r.revisions()[-1]
        assert [u.op for u in latest.updates] == ["refine_area"]
        assert latest.turn_id == result.turn_id
    finally:
        r.orch.close()


# -- asking the Sojourner, and the Turn that resolves their answer -----------


class _Asking(_NoRolls):
    """Adjudication as the announce Turn of a route choice sees it: the
    route question alone (``ask_route``), and nothing to roll after."""

    def __init__(self) -> None:
        self.asked: list[dict[str, Any]] = []
        self.adjudicated = 0

    def adjudicate(self, *args: object, **kwargs: object) -> AdjudicationPassResult:
        self.adjudicated += 1
        return super().adjudicate(*args, **kwargs)

    def ask_route(
        self, _story: Any, _state: Any, _sheet: Any, _dice: Any, choice: Any
    ) -> AdjudicationPassResult:
        self.asked.append(choice)
        start = SequenceStart(
            sequence_id=uuid4(),
            proposals=(),
            reads={},
            gm_cheating=False,
            player_rolls=True,
            records=(),
            steps=(),
            pause=PlayerInputRequired(
                decision=(SimpleNamespace(prompt=PROMPT), 0, 0)  # type: ignore[arg-type]
            ),
            route_choice=choice,
        )
        return AdjudicationPassResult(
            proposals=(), writer_views=(start.announcement(),), sequence=start
        )


def _asked(session_factory: Any) -> tuple[_Rig, _Asking, _Sequences]:
    asking, sequences = _Asking(), _Sequences()
    r = _rig(
        session_factory,
        _near(fixture.build(two_ways=True)),
        refiner=_refused,
        adjudication=asking,
        sequences=sequences,
    )
    result = r.turn("I head into the mill.")
    assert (
        result.disposition is PipelineDisposition.DELIVERED
    ), result.pipeline_error_summary
    return r, asking, sequences


def _answer(r: _Rig, sequences: _Sequences, option_id: str) -> Any:
    started = sequences.started
    assert started is not None and started.route_choice is not None
    with r.session_factory() as s:
        read = coordination.read(s, r.story_id)
        stored = character_store.get_character(s, r.sheet.sheet_id)
    assert stored is not None
    state = r.orch._rpg_session_resolver(r.story_id)  # noqa: SLF001
    sequences.delivery = Delivery(
        bundle=SimpleNamespace(  # type: ignore[arg-type]
            originating_user_input="I head into the mill.",
            writer_views=(),
            session_id=state.session_id,
            character_id=r.sheet.sheet_id,
            sequence_id=started.sequence_id,
        ),
        records=(),
        events=(),
        prepared=SimpleNamespace(  # type: ignore[arg-type]
            sheet=TurnCharacter(stored, (), (), r.sheet.index),
            subjects={},
            coordination=read,
            discovery=None,
        ),
        revision=2,
        route=(started.route_choice, option_id),
    )
    return r.orch.orchestrate_rpg_resume(
        r.story_id,
        r.node_id,
        started.sequence_id,
        access_path=RuntimeAccessPath.HOSTED,
        sojourner_id=SOJOURNER,
    )


def _option(sequences: _Sequences, via: str) -> str:
    assert sequences.started is not None
    choice = RouteChoice.from_json(sequences.started.route_choice or {})
    [option] = [c.option_id for c in choice.candidates if c.hop.via == via]
    return option


def test_the_announce_turn_asks_and_moves_nothing(session_factory: Any) -> None:
    asking, sequences = _Asking(), _Sequences()
    r = _rig(
        session_factory,
        _near(fixture.build(two_ways=True)),
        refiner=_refused,
        adjudication=asking,
        sequences=sequences,
    )
    try:
        before = r.revisions()
        result = r.turn("I head into the mill.")
        assert (
            result.disposition is PipelineDisposition.DELIVERED
        ), result.pipeline_error_summary
        assert sequences.started is not None
        [choice] = asking.asked
        assert sequences.started.route_choice == choice
        assert [c["letter"] for c in choice["candidates"]] == ["A", "B"]
        # The GameMaster adjudicates nothing on the announce Turn, and the
        # map and the hero stay as they were.
        assert asking.adjudicated == 0
        assert r.revisions() == before
        ledger = dict(r.seen.writer)
        assert "rpg_movement" not in ledger
        assert PROMPT in ledger["rpg_adjudication"]
    finally:
        r.orch.close()


def test_a_route_choice_without_the_sequence_service_fails_closed(
    session_factory: Any,
) -> None:
    r = _rig(
        session_factory,
        fixture.build(two_ways=True),
        refiner=_refused,
        adjudication=_Asking(),
    )
    try:
        before = r.revisions()
        result = r.turn("I head into the mill.")
        assert result.disposition is PipelineDisposition.PIPELINE_ERROR
        assert "sequence service" in (result.pipeline_error_summary or "")
        assert r.revisions() == before
    finally:
        r.orch.close()


def test_the_answer_moves_the_hero_through_the_chosen_way(
    session_factory: Any,
) -> None:
    """The move plays as a drawn route would, Planner and GameMaster
    included, against the map as it truly stands: the way by the mill door
    crosses the hidden pit the Sojourner chose without seeing. The answered
    sequence completes with the Turn."""
    r, asking, sequences = _asked(session_factory)
    try:
        plans = r.seen.plans
        safety = r.orch._safety_service  # noqa: SLF001
        checked = len(safety.calls)  # type: ignore[attr-defined]
        result = _answer(r, sequences, _option(sequences, fixture.MILL_DOOR))
        assert (
            result.disposition is PipelineDisposition.DELIVERED
        ), result.pipeline_error_summary
        assert sequences.completed == [sequences.delivery]
        assert asking.adjudicated == 1
        assert r.seen.plans == plans + 1
        # The Sojourner added no words: nothing new for Input Safety.
        assert SafetyTarget.INPUT not in [
            t for t, _ in safety.calls[checked:]  # type: ignore[attr-defined]
        ]
        facts = _facts(r)
        assert facts["status"] == "stopped"
        assert facts["stopped_by"] == "a hidden pit"
        assert facts["final_position"] == "E5"
        latest = r.revisions()[-1]
        assert latest.turn_id == result.turn_id
        hero = latest.snapshot.token(fixture.HERO)
        assert hero is not None and coords.label(hero.square) == "E5"
    finally:
        r.orch.close()


def test_the_other_answer_goes_by_the_other_way(session_factory: Any) -> None:
    r, _, sequences = _asked(session_factory)
    try:
        result = _answer(r, sequences, _option(sequences, fixture.LOADING_BAY))
        assert (
            result.disposition is PipelineDisposition.DELIVERED
        ), result.pipeline_error_summary
        assert sequences.completed == [sequences.delivery]
        facts = _facts(r)
        assert facts["status"] == "completed"
        assert facts["final_position"] == "the mill"
        latest = r.revisions()[-1]
        assert latest.turn_id == result.turn_id
        assert [u.op for u in latest.updates][-1] == "place_coarse"
        hero = latest.snapshot.token(fixture.HERO)
        assert hero is not None and hero.square is None
        assert fixture.HERO in [p.token_id for p in latest.snapshot.coarse.placements]
    finally:
        r.orch.close()


def test_an_answer_on_a_map_that_moved_on_fails_closed(
    session_factory: Any,
) -> None:
    r, _, sequences = _asked(session_factory)
    try:
        assert sequences.started is not None
        # The loading bay is shut before the answer resolves.
        with r.session_factory() as s:
            head = r.revisions()[-1]
            store.stage_revision(
                s,
                map_id=head.map_id,
                updates=[
                    SetFeatureState(
                        base_revision=head.revision,
                        feature_id=fixture.LOADING_BAY,
                        state="closed",
                    )
                ],
                base_revision=head.revision,
                now=datetime.now(tz=UTC),
            )
            s.commit()
        before = r.revisions()
        result = _answer(r, sequences, _option(sequences, fixture.LOADING_BAY))
        assert result.disposition is PipelineDisposition.PIPELINE_ERROR
        assert "route refused" in (result.pipeline_error_summary or "")
        assert sequences.completed == []
        assert r.revisions() == before
    finally:
        r.orch.close()


def test_a_trigger_before_an_open_way_is_not_the_move_s_last() -> None:
    """A trigger on the last gridded square, with a step through an open way
    still to take, can stop that step (Codex round 3): it is not counted
    among the last square's triggers, which stop nothing."""
    from afterworlds.pipeline.rpg.sequence import _ends

    rest = MoveContinuation(
        mover_token=fixture.HERO,
        travelled=("B5", "C5", "D5"),
        paused_at=1,
        triggers=(("early", 1), ("late", 2)),
    )
    assert _ends(rest) == frozenset({"late"})
    hop = {"via": "mill_door", "area": "mill", "zone": "z", "crossing": "E5"}
    assert _ends(replace(rest, hop={**hop, "passable": True})) == frozenset()
    shut = replace(rest, hop={**hop, "passable": False})
    assert _ends(shut) == frozenset({"late"})


def test_ways_are_compared_on_each_creature_s_own_reach(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With the goblin at E3, both ways leave its 5-ft reach alike, so the
    first settles the move; a 10-ft reach is left by only one of them, so
    the Sojourner is asked (Codex round 4). The hero dashes, as from B5
    neither way and the step through it fits its Speed alone."""
    base = apply_all(
        fixture.build(two_ways=True),
        [SetFeatureState(base_revision=0, feature_id=fixture.MILL_DOOR, state="open")],
        current_revision=0,
        seed=fixture.SEED,
    )
    truth = base.model_copy(
        update={
            "tokens": tuple(
                (
                    t.model_copy(update={"square": coords.parse("E3")})
                    if t.token_id == fixture.GOBLIN
                    else t
                )
                for t in base.tokens
            )
        }
    )
    r = _rig(session_factory, truth, refiner=_refused)
    try:
        settled = r.spatial.prepare(r.story_id, "I dash into the mill.")
        assert settled is not None and settled.route_choice is None
        assert settled.intent is not None and settled.intent.coarse_hop is not None
        monkeypatch.setattr(r.spatial, "_reaches", lambda *_: {fixture.GOBLIN: (10,)})
        asked = r.spatial.prepare(r.story_id, "I dash into the mill.")
        assert asked is not None and asked.route_choice is not None
    finally:
        r.orch.close()


def test_the_reaches_compared_are_the_creatures_own(session_factory: Any) -> None:
    """In an encounter, each creature the Sojourner sees is compared on the
    reaches of the attacks it could make an Opportunity Attack with."""
    r, _ = _beside_the_door(session_factory)
    try:
        scene = r.spatial.prepare(r.story_id, "I look around.")
        assert scene is not None
        assert r.spatial._reaches(r.story_id, scene.player) == {fixture.GOBLIN: (5,)}
    finally:
        r.orch.close()


def test_a_resumed_step_through_the_way_leaves_the_last_square(
    session_factory: Any,
) -> None:
    """Walking on from a pause through an open way steps off the route's
    last square, so an Opportunity Attack there still comes (Codex round
    6): it is counted among the squares the mover left."""
    r, _ = _beside_the_door(session_factory, hero_to="F5")
    try:
        scene = r.spatial.prepare(r.story_id, "I head into the mill.")
        assert scene is not None and scene.intent is not None
        assert scene.mover is not None and scene.intent.coarse_hop is not None
        route = scene.intent.route
        assert [coords.label(q) for q in route] == ["F5", "G5", "H5"]
        [trigger] = r.spatial.opportunities(scene)
        assert coords.label(trigger.square) == "H5"
        legs, left, _, reached = r.spatial.walk_on(scene, ((scene.mover, None, ""),))
        assert legs[-1][1].entered is not None
        assert left == len(route)
        assert happened(trigger.trigger_id, trigger.step, left, reached)
    finally:
        r.orch.close()


def test_a_later_pause_before_an_open_way_keeps_its_attack(
    session_factory: Any,
) -> None:
    """A resumed move that pauses again before an open way still reaches the
    Opportunity Attack as it steps through it (Codex round 7): the later
    pause walks only to its own square, but the triggers past it are judged
    with the step through the way."""
    from afterworlds.pipeline.rpg.spatial_turn import hop_data

    r, _ = _beside_the_door(session_factory, hero_to="F5")
    try:
        scene = r.spatial.prepare(r.story_id, "I head into the mill.")
        assert scene is not None and scene.intent is not None
        assert scene.intent.coarse_hop is not None
        entrance = "opportunity_attack:goblin:2"
        rest = MoveContinuation(
            mover_token=fixture.HERO,
            travelled=("F5", "G5", "H5"),
            paused_at=0,
            triggers=(("first", 0), ("second", 1), (entrance, 2)),
            paused_by="first",
            hop=hop_data(scene.intent.coarse_hop),
        )
        delivery = SimpleNamespace(
            continuation=rest,
            due="second",
            stopped_by="second",
            prepared=SimpleNamespace(sheet=r.sheet),
            records=(),
            delivered=0,
            landed=False,
        )
        out = r.orch._remainder(r.story_id, delivery)
        assert out is not None and out.paused is not None
        paused, unreached = out.paused
        assert paused.paused_by == "second" and paused.hop == rest.hop
        assert unreached == ()
    finally:
        r.orch.close()


@pytest.mark.parametrize(("spent", "through"), [(25, True), (30, False)])
def test_the_step_through_the_way_costs_movement(
    session_factory: Any, spent: int, through: bool
) -> None:
    """The step through an open way into the sketch is a step like any other
    (Codex round 8): it costs a square's movement, and a mover with none
    left stays beside the way, out of movement, with no attack as it would
    have stepped through."""
    from afterworlds.pipeline.rpg.dice import SystemRandomDiceService

    r, _ = _beside_the_door(session_factory)
    try:
        scene = r.spatial.prepare(r.story_id, "I head into the mill.")
        assert scene is not None and scene.intent is not None
        assert scene.mover is not None and scene.intent.coarse_hop is not None
        assert scene.mover.profile.walk_ft == 30
        mover = replace(
            scene.mover, profile=replace(scene.mover.profile, spent_ft=spent)
        )
        scene = replace(scene, mover=mover)
        outcome = r.spatial.resolve(scene, dice=SystemRandomDiceService(1))
        assert outcome is not None
        if through:
            assert outcome.status == "completed" and outcome.entered is not None
            assert outcome.movement_spent_ft == 5
            assert r.spatial.opportunities(scene) != ()
        else:
            assert outcome.status == "stopped"
            assert outcome.stopped_by == "out_of_movement"
            assert outcome.entered is None
            assert coords.label(outcome.final_square) == "H5"
            assert r.spatial.opportunities(scene) == ()
        legs, left, _, _ = r.spatial.walk_on(scene, ((mover, None, ""),))
        assert (legs[-1][1].entered is not None) is through
        assert left == (1 if through else 0)
    finally:
        r.orch.close()


def test_a_way_too_narrow_for_the_mover_stops_it_beside_the_way(
    session_factory: Any,
) -> None:
    """A Medium hero can't fit through a way built for a Tiny creature (Codex
    round 12): as on the grid, where such a step is refused as too narrow,
    the hero stays beside the way, and no attack comes as they would have
    stepped through it."""
    from afterworlds.pipeline.rpg.dice import SystemRandomDiceService

    r, _ = _beside_the_door(session_factory, door_fits="tiny")
    try:
        scene = r.spatial.prepare(r.story_id, "I head into the mill.")
        assert scene is not None and scene.mover is not None
        assert scene.mover.profile.size == "medium"
        outcome = r.spatial.resolve(scene, dice=SystemRandomDiceService(1))
        assert outcome is not None
        assert outcome.status == "stopped"
        assert outcome.stopped_by == "narrow:mill door"
        assert outcome.entered is None
        assert coords.label(outcome.final_square) == "H5"
        assert r.spatial.opportunities(scene) == ()
        _, left, _, _ = r.spatial.walk_on(scene, ((scene.mover, None, ""),))
        assert left == 0
    finally:
        r.orch.close()


@pytest.mark.parametrize(("spent", "through"), [(0, True), (20, True), (25, False)])
def test_squeezing_through_a_smaller_way_costs_the_squeeze(
    session_factory: Any, spent: int, through: bool
) -> None:
    """A Medium hero squeezes through a way built for a Small creature (Codex
    round 12), as on the grid: the step costs 10 ft, not 5, the squeeze is
    reported, and with only 5 ft left the hero stays beside the way, with no
    attack as they would have stepped through it."""
    from afterworlds.pipeline.rpg.dice import SystemRandomDiceService

    r, _ = _beside_the_door(session_factory, door_fits="small")
    try:
        scene = r.spatial.prepare(r.story_id, "I head into the mill.")
        assert scene is not None and scene.mover is not None
        mover = replace(
            scene.mover, profile=replace(scene.mover.profile, spent_ft=spent)
        )
        scene = replace(scene, mover=mover)
        outcome = r.spatial.resolve(scene, dice=SystemRandomDiceService(1))
        assert outcome is not None
        if through:
            assert outcome.status == "completed" and outcome.entered is not None
            assert outcome.movement_spent_ft == 10
            assert outcome.squeezing is True
            assert [c.kind for c in outcome.consequences].count("squeezing") == 1
            assert r.spatial.opportunities(scene) != ()
        else:
            assert outcome.status == "stopped"
            assert outcome.stopped_by == "out_of_movement"
            assert outcome.entered is None
            assert r.spatial.opportunities(scene) == ()
    finally:
        r.orch.close()


def test_ways_are_compared_on_whether_the_mover_fits_through(
    session_factory: Any,
) -> None:
    """Both ways open into the mill floor, but the mill door is built for a
    Tiny creature (Codex round 12): only the loading bay lets the hero in, so
    the two ways no longer end alike and the Sojourner is asked."""
    from afterworlds.pipeline.rpg.route_choice import coarse_ways

    truth = apply_all(
        fixture.build(two_ways=True),
        [
            SetFeatureState(
                base_revision=0, feature_id=fixture.MILL_DOOR, state="open"
            ),
            _NEARER,
        ],
        current_revision=0,
        seed=fixture.SEED,
    )
    narrow = truth.model_copy(
        update={
            "features": tuple(
                (
                    f.model_copy(update={"fits": "tiny"})
                    if f.feature_id == fixture.MILL_DOOR
                    else f
                )
                for f in truth.features
            )
        }
    )
    for snapshot, asked in ((truth, False), (narrow, True)):
        r = _rig(session_factory, snapshot, refiner=_refused)
        try:
            scene = r.spatial.prepare(r.story_id, "I disengage and head into the mill.")
            assert scene is not None and scene.mover is not None
            mill = scene.player.area("mill")
            hero = scene.player.token(fixture.HERO)
            assert mill is not None and hero is not None and hero.square
            ways = coarse_ways(
                scene.player,
                scene.mover.profile,
                scene.mover.rules,
                (hero.square,),
                mill,
                dash=False,
                disengage=True,
                source="words",
                revision=scene.revision.revision,
                map_id=str(scene.record.map_id),
            )
            assert (ways.choice is not None) is asked
        finally:
            r.orch.close()


@pytest.mark.parametrize(
    ("words", "via"),
    [
        ("I disengage and head into the mill via the mill door.", fixture.MILL_DOOR),
        (
            "I disengage and head into the mill through the loading bay door.",
            fixture.LOADING_BAY,
        ),
    ],
)
def test_a_named_way_into_the_sketch_is_the_way_taken(
    session_factory: Any, words: str, via: str
) -> None:
    """Both ways into the mill are open and end alike, so unnamed the move
    settles on the first (Codex round 12); named, it goes by the way the
    Sojourner named, never quietly by the other."""
    truth = apply_all(
        fixture.build(two_ways=True),
        [
            SetFeatureState(
                base_revision=0, feature_id=fixture.MILL_DOOR, state="open"
            ),
            _NEARER,
        ],
        current_revision=0,
        seed=fixture.SEED,
    )
    r = _rig(session_factory, truth, refiner=_refused)
    try:
        scene = r.spatial.prepare(r.story_id, words)
        assert scene is not None and scene.intent is not None
        assert scene.route_choice is None
        assert scene.intent.coarse_hop is not None
        assert scene.intent.coarse_hop.via == via
    finally:
        r.orch.close()


@pytest.mark.parametrize("via", [fixture.MILL_DOOR, fixture.LOADING_BAY])
def test_a_named_way_into_a_drawn_area_is_the_way_taken(
    session_factory: Any, via: str
) -> None:
    """When the mill is drawn for the move, the cheapest way in is taken
    unless the Sojourner named one (Codex round 12): then the move ends
    across the way named, whichever is cheaper."""
    from afterworlds.mapper.views import player_snapshot
    from afterworlds.pipeline.rpg.route_choice import known_ways

    truth = apply_all(
        fixture.build(two_ways=True),
        [
            SetFeatureState(
                base_revision=0, feature_id=fixture.MILL_DOOR, state="open"
            ),
            _NEARER,
        ],
        current_revision=0,
        seed=fixture.SEED,
    )
    r = _rig(session_factory, truth)
    try:
        way = truth.feature(via)
        assert way is not None and way.label
        scene = r.spatial.prepare(
            r.story_id, f"I head into the mill by way of the {way.label}."
        )
        assert scene is not None and scene.intent is not None
        assert scene.staged_first
        known = player_snapshot(scene.revision.snapshot)
        hero = known.token(fixture.HERO)
        assert hero is not None and hero.square is not None
        here = known.area_at(hero.square)
        assert here is not None
        [far] = [f for v, _, f in known_ways(known, here.area_id, "mill") if v == via]
        assert scene.intent.route[-1] == far
    finally:
        r.orch.close()


def test_ways_are_compared_on_the_movement_left_for_the_step_through(
    session_factory: Any,
) -> None:
    """Both ways open into the mill floor, and disengaging leaves nothing
    else to tell them apart; but with 5 ft already spent only the mill door
    leaves the movement for the step through it, so the Sojourner is asked
    (Codex round 8)."""
    from afterworlds.pipeline.rpg.route_choice import coarse_ways

    truth = apply_all(
        fixture.build(two_ways=True),
        [
            SetFeatureState(
                base_revision=0, feature_id=fixture.MILL_DOOR, state="open"
            ),
            _NEARER,
        ],
        current_revision=0,
        seed=fixture.SEED,
    )
    r = _rig(session_factory, truth, refiner=_refused)
    try:
        scene = r.spatial.prepare(r.story_id, "I disengage and head into the mill.")
        assert scene is not None and scene.mover is not None
        mill = scene.player.area("mill")
        assert mill is not None
        hero = scene.player.token(fixture.HERO)
        assert hero is not None and hero.square is not None

        def ways(spent: int) -> Any:
            return coarse_ways(
                scene.player,
                replace(scene.mover.profile, spent_ft=spent),
                scene.mover.rules,
                (hero.square,),
                mill,
                dash=False,
                disengage=True,
                source="words",
                revision=scene.revision.revision,
                map_id=str(scene.record.map_id),
            )

        assert ways(0).choice is None
        assert ways(5).choice is not None
    finally:
        r.orch.close()


def _at_the_door_rest(scene: Any) -> MoveContinuation:
    """A move paused on its last square, beside the open mill door, by the
    first of two attacks as it steps through."""
    from afterworlds.pipeline.rpg.spatial_turn import hop_data

    return MoveContinuation(
        mover_token=fixture.HERO,
        travelled=("H5",),
        paused_at=0,
        triggers=(("first", 0), ("second", 0)),
        paused_by="first",
        hop=hop_data(scene.intent.coarse_hop),
    )


def test_a_pause_on_the_last_square_still_reaches_the_step_through(
    session_factory: Any,
) -> None:
    """Two attacks as the mover steps through the way: the first pauses it on
    the route's last square, and the second is still reached by that step,
    so it doesn't lapse (Codex round 9)."""
    r, _ = _beside_the_door(session_factory)
    try:
        scene = r.spatial.prepare(r.story_id, "I head into the mill.")
        assert scene is not None and scene.intent is not None
        assert scene.mover is not None and scene.intent.coarse_hop is not None
        assert [coords.label(q) for q in scene.intent.route] == ["H5"]
        rest = _at_the_door_rest(scene)
        assert r.spatial.unreached(scene, rest, scene.mover) == ()
    finally:
        r.orch.close()


def test_a_later_pause_on_the_last_square_before_an_open_way(
    session_factory: Any,
) -> None:
    """The second of two attacks as the mover steps through the way pauses
    it again on the same square: there is no square to walk, but the step
    through the way is still ahead, so the pause is taken (Codex round 9)."""
    r, _ = _beside_the_door(session_factory)
    try:
        scene = r.spatial.prepare(r.story_id, "I head into the mill.")
        assert scene is not None and scene.intent is not None
        rest = _at_the_door_rest(scene)
        delivery = SimpleNamespace(
            continuation=rest,
            due="second",
            stopped_by="second",
            prepared=SimpleNamespace(sheet=r.sheet),
            records=(),
            delivered=0,
            landed=False,
        )
        out = r.orch._remainder(r.story_id, delivery)
        assert out is not None and out.paused is not None
        paused, unreached = out.paused
        assert paused.paused_by == "second" and paused.hop == rest.hop
        assert unreached == ()
    finally:
        r.orch.close()


def test_a_later_pause_on_the_last_square_after_walking_to_it(
    session_factory: Any,
) -> None:
    """A move paused at F5 walks on to a later attack on H5, the last square
    before the open mill door: the mover leaves H5 only by the step through
    the door, taken after the decision, so the pause is taken rather than
    refused as no longer reached (Codex round 10)."""
    from afterworlds.pipeline.rpg.spatial_turn import hop_data

    r, _ = _beside_the_door(session_factory, hero_to="F5")
    try:
        scene = r.spatial.prepare(r.story_id, "I head into the mill.")
        assert scene is not None and scene.intent is not None
        assert scene.intent.coarse_hop is not None
        rest = MoveContinuation(
            mover_token=fixture.HERO,
            travelled=("F5", "G5", "H5"),
            paused_at=0,
            triggers=(("first", 0), ("opportunity_attack:goblin:2", 2)),
            paused_by="first",
            hop=hop_data(scene.intent.coarse_hop),
        )
        delivery = SimpleNamespace(
            continuation=rest,
            due="opportunity_attack:goblin:2",
            stopped_by="opportunity_attack:goblin:2",
            prepared=SimpleNamespace(sheet=r.sheet),
            records=(),
            delivered=0,
            landed=False,
        )
        out = r.orch._remainder(r.story_id, delivery)
        assert out is not None and out.paused is not None
        paused, unreached = out.paused
        assert paused.paused_by == "opportunity_attack:goblin:2"
        assert paused.hop == rest.hop and unreached == ()
        [(_, walked)] = out.legs
        assert coords.label(walked.final_square) == "H5" and walked.entered is None
    finally:
        r.orch.close()


def test_a_hit_on_the_last_square_prices_the_step_through(
    session_factory: Any,
) -> None:
    """A hit on the route's last square that leaves the mover Prone is felt
    by the step through the way after it: crawled, it costs 10 ft, not 5
    (found auditing Codex round 10)."""
    r, _ = _beside_the_door(session_factory, hero_to="F5")
    try:
        scene = r.spatial.prepare(r.story_id, "I head into the mill.")
        assert scene is not None and scene.mover is not None
        prone = replace(
            scene.mover, profile=replace(scene.mover.profile, crawling=True)
        )
        legs, _, _, _ = r.spatial.walk_on(
            scene, ((scene.mover, 2, "hit"), (prone, None, ""))
        )
        outcome = legs[-1][1]
        assert outcome.status == "completed" and outcome.entered is not None
        assert outcome.movement_spent_ft == 20
    finally:
        r.orch.close()
