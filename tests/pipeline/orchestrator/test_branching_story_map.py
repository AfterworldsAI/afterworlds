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
from afterworlds.mapper import store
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
from afterworlds.pipeline.orchestrator import (
    CapabilityProfileAwareSafetyPolicy,
    OrchestratorService,
    PipelineDisposition,
)
from afterworlds.pipeline.rpg.spatial_narration import NarrationRecorder
from afterworlds.pipeline.rpg.spatial_turn import (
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


def _play(session_factory: Any, *, open_map: bool) -> _Run:
    _seed(session_factory)
    seen = _LedgerAtCall()
    planner, writer = _Planner(), _Writer()
    planner.seen = writer.seen = seen
    # No character sheet in a Branching story, so nothing moves on the grid.
    spatial = SpatialTurnService(
        session_factory,
        mover_from_token_ref("character", lambda _sid: None),
        clock=lambda: NOW,
    )
    extractor = _ScriptedExtractor()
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
