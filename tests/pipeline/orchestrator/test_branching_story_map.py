"""A Branching story keeps the same map (issue #211 M4, acceptance 17).

Branching Mode has every feature RPG Mode has; only adjudication differs:
the story's judgment, not dice. Here the party walks into the Sunken Cave.
Looking the floor over before crossing, the story judges that the Sojourner
spots a sinkhole, and the narration says so; the pit is recorded. They fetch a
rope from the cave mouth and tie it to reach the ledge; the rope is recorded
beside it. The same story is played twice, with the same story and the same
replies, once with the map view read after every Turn and once with it never
opened: the passes see the same scene and the record is the same.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import create_engine

from afterworlds.entitlement.enums import RuntimeAccessPath
from afterworlds.mapper import coords, store
from afterworlds.mapper.narration import PartyMember
from afterworlds.models.enums import IntentType, StoryMode
from afterworlds.models.node import (
    BranchingNodeMetadata,
    Node,
    NodeMetadata,
    StateDelta,
)
from afterworlds.models.story import Arc, Chapter, Story
from afterworlds.persistence.crud.node import create_node
from afterworlds.persistence.crud.story import create_arc, create_chapter, create_story
from afterworlds.persistence.database import create_session_factory
from afterworlds.persistence.orm.base import Base
from afterworlds.pipeline.branching.scene_map import BranchingSceneService
from afterworlds.pipeline.orchestrator import (
    CapabilityProfileAwareSafetyPolicy,
    OrchestratorService,
    PipelineDisposition,
)
from afterworlds.pipeline.rpg.spatial_narration import NarrationRecorder
from afterworlds.pipeline.rpg.spatial_turn import (
    DrawnRoute,
    SpatialTurnService,
    mover_from_token_ref,
)
from tests.pipeline.orchestrator.conftest import (
    FakeContextBuilder,
    FakeContradictionService,
    FakeIntentClassifier,
    FakeSafetyService,
    fixed_mode_resolver,
    make_intent,
)
from tests.pipeline.orchestrator.test_ordinary_story_turn import _ScriptedExtractor
from tests.pipeline.orchestrator.test_service import _freeform_branching_resolver
from tests.pipeline.orchestrator.test_spatial_turn import (
    NOW,
    SOJOURNER,
    _binding,
    _LedgerAtCall,
    _Planner,
    _Writer,
)

STORY_ID = UUID("5a5a5a5a-0000-4000-8000-000000000211")
NODE_ID = UUID("5a5a5a5a-0000-4000-8000-000000000212")

TURNS: list[tuple[str, list[dict[str, Any]]]] = [
    (
        "We climb down into the Sunken Cave.",
        [
            {"kind": "enter", "place": "the Sunken Cave", "room": "cave floor"},
            {"kind": "room", "name": "cave floor", "size": "large", "natural": True},
            {"kind": "room", "name": "cave mouth", "beside": "cave floor"},
            {
                "kind": "ledge",
                "name": "high ledge",
                "room": "cave floor",
                "wall": "east",
                "height_ft": 15,
            },
            {"kind": "thing", "name": "rope", "room": "cave mouth"},
        ],
    ),
    # The story's judgment: the Sojourner looks before crossing, and spots it.
    (
        "I study the floor before I cross.",
        [{"kind": "pit", "name": "sinkhole", "room": "cave floor", "depth_ft": 20}],
    ),
    ("I go back for the rope.", [{"kind": "gone", "thing": "rope"}]),
    (
        "I tie the rope to an outcrop and climb to the ledge.",
        [
            {
                "kind": "thing",
                "name": "rope",
                "room": "cave floor",
                "beside": "high ledge",
            }
        ],
    ),
    ("I look down from the ledge.", []),
]


@dataclass
class _Run:
    """What one play-through left: what each Planner saw of the scene, and
    every revision of the cave's record."""

    scenes: list[str | None]
    revisions: list[tuple[int, Any, Any]]
    asked: list[bool]
    nodes: list[UUID | None]


def _seed(session_factory: Any) -> None:
    with session_factory() as s:
        story = Story(
            story_id=STORY_ID,
            title="Cave",
            mode=StoryMode.BRANCHING,
            created_at=NOW,
            updated_at=NOW,
        )
        create_story(s, story)
        arc = Arc(story_id=STORY_ID, title="Arc", order=0)
        create_arc(s, arc)
        chapter = Chapter(arc_id=arc.arc_id, title="Chapter", order=0)
        create_chapter(s, chapter)
        create_node(
            s,
            Node(
                node_id=NODE_ID,
                chapter_id=chapter.chapter_id,
                content="",
                state_delta=StateDelta(),
                branching_logic=[],
                intent_type=IntentType.IN_CHARACTER_ACTION,
                metadata=NodeMetadata(timestamp=NOW),
                mode_metadata=BranchingNodeMetadata(),
            ),
        )
        s.commit()


@pytest.fixture()
def fresh_db() -> Iterator[Any]:
    """A database of its own, so the same story can be played again."""

    def make() -> Any:
        eng = create_engine("sqlite://")
        Base.metadata.create_all(eng)
        engines.append(eng)
        return create_session_factory(eng)

    engines: list[Any] = []
    yield make
    for eng in engines:
        eng.dispose()


def _orchestrator(
    session_factory: Any,
    seen: _LedgerAtCall,
    extractor: _ScriptedExtractor,
    *,
    judged_moves: bool,
) -> tuple[OrchestratorService, SpatialTurnService, BranchingSceneService | None]:
    planner, writer = _Planner(), _Writer()
    planner.seen = writer.seen = seen
    # No character sheet in a Branching story, so nothing is priced.
    spatial = SpatialTurnService(
        session_factory,
        mover_from_token_ref("character", lambda _sid: None),
        clock=lambda: NOW,
    )
    branching = (
        BranchingSceneService(session_factory, clock=lambda: NOW)
        if judged_moves
        else None
    )
    orch = OrchestratorService(
        intent_classifier=FakeIntentClassifier(
            make_intent(IntentType.IN_CHARACTER_ACTION)
        ),
        context_builder=FakeContextBuilder(),
        safety_service=FakeSafetyService(),
        planner_service=planner,
        writer_service=writer,
        extractor_service=extractor,
        contradiction_service=FakeContradictionService(),
        session_factory=session_factory,
        safety_policy=CapabilityProfileAwareSafetyPolicy(),
        provider_resolver=_binding(),  # type: ignore[arg-type]
        mode_resolver=fixed_mode_resolver(StoryMode.BRANCHING),
        branching_session_resolver=_freeform_branching_resolver,
        spatial_turn_service=spatial,
        narration_recorder=NarrationRecorder(
            lambda _sid: PartyMember(ref=f"party:{STORY_ID}", label="You"),
            clock=lambda: NOW,
        ),
        branching_scene_service=branching,
    )
    return orch, spatial, branching


def _play(session_factory: Any, *, open_map: bool, judged_moves: bool = False) -> _Run:
    _seed(session_factory)
    seen = _LedgerAtCall()
    extractor = _ScriptedExtractor()
    orch, spatial, branching = _orchestrator(
        session_factory, seen, extractor, judged_moves=judged_moves
    )
    scenes: list[str | None] = []
    try:
        for text, reports in TURNS:
            extractor.script.append(reports)
            result = orch.orchestrate_turn(
                STORY_ID, NODE_ID, text, SOJOURNER, RuntimeAccessPath.HOSTED
            )
            assert result.disposition is PipelineDisposition.DELIVERED, result
            scene = dict(seen.planner).get("spatial_scene")
            assert dict(seen.writer).get("spatial_scene") == scene
            scenes.append(scene)
            if open_map:
                spatial.view(STORY_ID)
                if branching is not None:
                    branching.view(STORY_ID)
    finally:
        orch.close()
    with session_factory() as s:
        found = store.place_record(s, story_id=STORY_ID, place_key="sunken-cave")
        assert found is not None
        revs = store.revisions(s, found[0].map_id)
    return _Run(
        scenes,
        [(r.revision, r.snapshot, r.updates) for r in revs],
        extractor.asked,
        [r.node_id for r in revs],
    )


def test_a_branching_story_records_its_places_by_judgment(fresh_db: Any) -> None:
    run = _play(fresh_db(), open_map=False)
    # The Extractor is asked about places on every Branching Turn.
    assert run.asked == [True] * len(TURNS)
    # The first Turn has no place yet; each later pass sees the cave.
    assert run.scenes[0] is None
    assert all(s is not None for s in run.scenes[1:])
    # The pit the story spotted, 10 ft across by default, 20 ft deep as told.
    after_pit = run.scenes[2]
    assert after_pit is not None
    assert "pit sinkhole (sinkhole) in cave-floor, 10 ft across, 20 ft deep" in (
        after_pit
    )
    final = run.revisions[-1][1]
    sinkhole = next(p for p in final.pits if p.pit_id == "sinkhole")
    assert sinkhole.depth_ft == 20 and not sinkhole.hidden
    # The rope, fetched from the cave mouth, is beside the ledge.
    rope = final.feature("rope")
    assert rope is not None
    rels = {(r.subject, r.relation, r.object) for r in final.coarse.relations}
    assert ("rope", "inside", "cave-floor") in rels
    assert ("rope", "beside", "high-ledge") in rels
    assert "high ledge: ledge 15 ft up" in (run.scenes[-1] or "")
    # The party is the Sojourner, with no character sheet.
    you = final.token_by_ref(f"party:{STORY_ID}")
    assert you is not None and you.label == "You"
    # Each change after the place began is recorded against the story's node.
    assert run.nodes[1:] == [NODE_ID] * (len(run.nodes) - 1)


def test_the_same_story_with_the_map_open_or_never_opened_is_the_same(
    fresh_db: Any,
) -> None:
    closed = _play(fresh_db(), open_map=False)
    opened = _play(fresh_db(), open_map=True)
    assert opened.scenes == closed.scenes
    assert opened.revisions == closed.revisions


def test_with_drawn_moves_wired_the_map_open_or_never_opened_is_the_same(
    fresh_db: Any,
) -> None:
    closed = _play(fresh_db(), open_map=False, judged_moves=True)
    opened = _play(fresh_db(), open_map=True, judged_moves=True)
    assert opened.scenes == closed.scenes
    assert opened.revisions == closed.revisions
    # The cave floor the Sojourner stands in was laid out with the first
    # Turn, so a move can be drawn from the second.
    # (revision 0 begins the place, 1 records the narration, 2 lays it out)
    laid = closed.revisions[2][1]
    assert laid.token_by_ref(f"party:{STORY_ID}").square is not None
    assert laid.area("cave-floor").level == "gridded"


def _drawn_story(session_factory: Any) -> tuple[Any, ...]:
    _seed(session_factory)
    seen = _LedgerAtCall()
    extractor = _ScriptedExtractor()
    orch, _, branching = _orchestrator(
        session_factory, seen, extractor, judged_moves=True
    )
    assert branching is not None
    # A lantern lights the cave floor: in the dark the Sojourner sees, and
    # so can draw, only the squares beside them, as in an RPG story.
    lit = [
        *TURNS[0][1],
        {
            "kind": "thing",
            "name": "lantern",
            "room": "cave floor",
            "what": "light_source",
        },
    ]
    extractor.script.append(lit)
    result = orch.orchestrate_turn(
        STORY_ID, NODE_ID, TURNS[0][0], SOJOURNER, RuntimeAccessPath.HOSTED
    )
    assert result.disposition is PipelineDisposition.DELIVERED, result
    return orch, branching, extractor, seen


def _you(session_factory: Any) -> tuple[int, int] | None:
    with session_factory() as s:
        found = store.active_scene(s, STORY_ID)
        assert found is not None
        you = found[1].snapshot.token_by_ref(f"party:{STORY_ID}")
        assert you is not None
        return you.square


def _far_route(branching: BranchingSceneService) -> tuple[dict[str, Any], list[str]]:
    view = branching.view(STORY_ID)
    assert view is not None and view["allowance"] is not None
    allowance: dict[str, Any] = view["allowance"]  # type: ignore[assignment]
    assert allowance["judged"] is True
    route = max(allowance["routes"].values(), key=len)
    assert len(route) >= 3
    return view, list(route)


def test_a_drawn_move_goes_as_far_as_the_story_lets_it(fresh_db: Any) -> None:
    """ADR-015 Decision 14: the story judges, Sojourn records."""
    factory = fresh_db()
    orch, branching, extractor, seen = _drawn_story(factory)
    try:
        view, route = _far_route(branching)
        extractor.script.append([])
        result = orch.orchestrate_turn(
            STORY_ID,
            NODE_ID,
            "I cross the cave floor.",
            SOJOURNER,
            RuntimeAccessPath.HOSTED,
            drawn_route=DrawnRoute(
                squares=tuple(route), view_hash=str(view["view_hash"])
            ),
        )
        assert result.disposition is PipelineDisposition.DELIVERED, result
        scene = dict(seen.planner).get("spatial_scene") or ""
        assert f"Intended move (drawn): You along {' '.join(route)}." in scene
        assert "The story judges how far the Sojourner gets" in scene
        assert dict(seen.writer).get("spatial_scene") == scene
        # Nothing stopped them: the end of the line.
        assert _you(factory) == coords.parse(route[-1])
        # Back the other way, the prose stops them at once.
        view, back = _far_route(branching)
        extractor.script.append([{"kind": "stop"}])
        before = _you(factory)
        result = orch.orchestrate_turn(
            STORY_ID,
            NODE_ID,
            "I start back, but freeze.",
            SOJOURNER,
            RuntimeAccessPath.HOSTED,
            drawn_route=DrawnRoute(
                squares=tuple(back), view_hash=str(view["view_hash"])
            ),
        )
        assert result.disposition is PipelineDisposition.DELIVERED, result
        assert _you(factory) == before
    finally:
        orch.close()


def test_a_drawn_flight_is_judged_and_the_prose_lands_it(fresh_db: Any) -> None:
    """ADR-015 Decision 15: the line climbs, every pass reads that whether the
    Sojourner flies is the story's to judge, and the prose brings them down."""
    factory = fresh_db()
    orch, branching, extractor, seen = _drawn_story(factory)

    def fly(z_ft: list[int], route: list[str], says: list[dict[str, Any]]) -> None:
        view = branching.view(STORY_ID)
        assert view is not None
        extractor.script.append(says)
        result = orch.orchestrate_turn(
            STORY_ID,
            NODE_ID,
            "I spread my wings.",
            SOJOURNER,
            RuntimeAccessPath.HOSTED,
            drawn_route=DrawnRoute(
                squares=tuple(route),
                z_ft=tuple(z_ft),
                view_hash=str(view["view_hash"]),
            ),
        )
        assert result.disposition is PipelineDisposition.DELIVERED, result

    def height() -> int | None:
        view = branching.view(STORY_ID)
        assert view is not None
        snapshot: dict[str, Any] = view["snapshot"]  # type: ignore[assignment]
        [you] = [t for t in snapshot["tokens"] if t["label"] == "You"]
        return you.get("z_ft")

    try:
        _, route = _far_route(branching)
        climb = [min(5 * i, 10) for i in range(len(route))]
        fly(climb, route, [])
        scene = dict(seen.planner).get("spatial_scene") or ""
        assert "goes through the air" in scene
        assert "is the story's to judge" in scene
        assert _you(factory) == coords.parse(route[-1])
        assert height() == climb[-1]
        # Level flight back, and the prose drops them at its end.
        back = list(reversed(route))
        fall = [{"kind": "height", "who": "You", "height_ft": 0}]
        fly([climb[-1]] * len(back), back, fall)
        assert _you(factory) == coords.parse(back[-1])
        assert height() is None
    finally:
        orch.close()


def test_a_stale_drawn_move_is_refused_before_the_story_runs(fresh_db: Any) -> None:
    factory = fresh_db()
    orch, branching, extractor, seen = _drawn_story(factory)
    try:
        _, route = _far_route(branching)
        result = orch.orchestrate_turn(
            STORY_ID,
            NODE_ID,
            "I cross.",
            SOJOURNER,
            RuntimeAccessPath.HOSTED,
            drawn_route=DrawnRoute(squares=tuple(route), view_hash="old"),
        )
        assert result.disposition is not PipelineDisposition.DELIVERED
        assert "spatial route refused" in str(result)
    finally:
        orch.close()
