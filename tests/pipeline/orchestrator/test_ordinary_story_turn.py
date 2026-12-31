"""An ordinary story keeps its map (issue #211 M3, acceptance 16).

Kael's party walks into the Old Mill. The narration describes the mill floor,
a door north to a storeroom, the front door, a loft ledge and a goblin; it is
recorded at the story's precision, with no squares. Walking to the mill door
needs squares, so the mill floor is refined first, with seeded fill for what
the story left unsaid. Kael ties a rope beside the ledge and props the front
door open. The party leaves for the village and comes back: the rope, the
ledge and the open door are as the story left them, with the map view never
opened.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any
from uuid import UUID

import pytest
from pydantic import TypeAdapter

from afterworlds.entitlement.enums import RuntimeAccessPath
from afterworlds.mapper import store
from afterworlds.mapper.models import RefineArea, Snapshot
from afterworlds.mapper.narration import PartyMember
from afterworlds.mapper.updates import apply_all
from afterworlds.mapper.views import player_snapshot
from afterworlds.models.enums import IntentType, StoryMode
from afterworlds.models.extractor import ExtractorProposalSet, ExtractorRoutingSummary
from afterworlds.models.spatial_narration import PlannedHeights, SpatialReport
from afterworlds.pipeline.extractor.models import ExtractorResult
from afterworlds.pipeline.orchestrator import (
    CapabilityProfileAwareSafetyPolicy,
    OrchestrationResult,
    OrchestratorService,
    PipelineDisposition,
)
from afterworlds.pipeline.rpg.dice import SystemRandomDiceService
from afterworlds.pipeline.rpg.spatial_narration import NarrationRecorder
from afterworlds.pipeline.rpg.spatial_turn import (
    SpatialTurnService,
    mover_from_token_ref,
)
from tests.pipeline.orchestrator.conftest import (
    FakeContextBuilder,
    FakeContradictionService,
    FakeExtractorService,
    FakeIntentClassifier,
    FakeSafetyService,
    fixed_mode_resolver,
    make_intent,
)
from tests.pipeline.orchestrator.test_spatial_turn import (
    HERO,
    NOW,
    SOJOURNER,
    _binding,
    _LedgerAtCall,
    _NoRolls,
    _Planner,
    _seed_character,
    _seed_story,
    _Writer,
)
from tests.pipeline.rpg.movement_support import rules

_REPORTS = TypeAdapter(list[SpatialReport])

ARRIVE = [
    {"kind": "enter", "place": "the Old Mill", "room": "mill floor"},
    {"kind": "room", "name": "mill floor", "description": "flour-dusted boards"},
    {
        "kind": "door",
        "name": "mill door",
        "room": "mill floor",
        "wall": "north",
        "leads_to": "storeroom",
    },
    {"kind": "door", "name": "front door", "room": "mill floor", "wall": "south"},
    {
        "kind": "ledge",
        "name": "loft ledge",
        "room": "mill floor",
        "wall": "east",
        "height_ft": 10,
    },
    {"kind": "creature", "name": "goblin", "room": "mill floor", "near": "storeroom"},
]
TIE_ROPE = [
    {"kind": "thing", "name": "rope", "room": "mill floor", "beside": "loft ledge"},
    {"kind": "state", "thing": "front door", "state": "open"},
]
LEAVE = [{"kind": "enter", "place": "the village", "room": "square"}]
RETURN = [{"kind": "enter", "place": "The Old Mill"}]


@dataclass
class _ScriptedExtractor(FakeExtractorService):
    """Reports each Turn's places in order, and notes whether it was asked."""

    script: list[list[dict[str, Any]]] = field(default_factory=list)
    asked: list[bool] = field(default_factory=list)

    def extract(  # type: ignore[override]
        self, *args: Any, spatial: bool = False, **kwargs: Any
    ) -> ExtractorResult:
        self.asked.append(spatial)
        reports = _REPORTS.validate_python(self.script.pop(0) if self.script else [])
        return ExtractorResult(
            proposal_set=ExtractorProposalSet(proposals=[], spatial=reports),
            routed=ExtractorRoutingSummary(
                locked_fact_staged_ids=[],
                soft_fact_staged_ids=[],
                transient_state_staged_ids=[],
                unresolved_thread_staged_ids=[],
                event_ids=[],
            ),
            input_token_count=1,
            output_token_count=1,
            cache_read_token_count=0,
            cache_creation_token_count=0,
        )


@dataclass
class _Story:
    orch: OrchestratorService
    spatial: SpatialTurnService
    extractor: _ScriptedExtractor
    seen: _LedgerAtCall
    story_id: UUID
    node_id: UUID
    session_factory: Any
    party_ref: str

    def turn(self, text: str, reports: list[dict[str, Any]]) -> OrchestrationResult:
        self.extractor.script.append(reports)
        result = self.orch.orchestrate_turn(
            self.story_id, self.node_id, text, SOJOURNER, RuntimeAccessPath.HOSTED
        )
        assert result.disposition is PipelineDisposition.DELIVERED, result
        return result

    def place(self, key: str) -> tuple[Any, Any]:
        with self.session_factory() as s:
            found = store.place_record(s, story_id=self.story_id, place_key=key)
            assert found is not None
            return found

    def active_key(self) -> str:
        with self.session_factory() as s:
            scene = store.active_scene(s, self.story_id)
            assert scene is not None
            return scene[0].place_key

    def revisions(self, key: str) -> list[Any]:
        with self.session_factory() as s:
            return store.revisions(s, self.place(key)[0].map_id)


def _make_story(session_factory: Any, *, record_places: bool = True) -> _Story:
    story_id, node_id = _seed_story(session_factory)
    state, sheet = _seed_character(session_factory, story_id)
    sheet_key = str(sheet.sheet_id)

    def profile_for(_sid: UUID) -> tuple[Any, Any]:
        return replace(HERO, token_id=sheet_key), rules()

    seen = _LedgerAtCall()
    planner, writer = _Planner(), _Writer()
    planner.seen = writer.seen = seen
    spatial = SpatialTurnService(
        session_factory,
        mover_from_token_ref("character", profile_for),
        clock=lambda: NOW,
    )
    party = PartyMember(ref=f"character:{sheet_key}", label="Kael")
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
        mode_resolver=fixed_mode_resolver(StoryMode.RPG),
        rpg_session_resolver=lambda _sid: state,
        rpg_dice_service=SystemRandomDiceService(7),
        spatial_turn_service=spatial,
        narration_recorder=(
            NarrationRecorder(lambda _sid: party, clock=lambda: NOW)
            if record_places
            else None
        ),
        rpg_adjudication_service=_NoRolls(),
        rpg_session_sheet_resolver=lambda _sid: (state, sheet),
    )
    return _Story(
        orch, spatial, extractor, seen, story_id, node_id, session_factory, party.ref
    )


@pytest.fixture()
def story(session_factory: Any) -> Any:
    s = _make_story(session_factory)
    yield s
    s.orch.close()


def _play_to_rope(story: _Story) -> Snapshot:
    story.turn("We step into the Old Mill.", ARRIVE)
    story.turn("I walk to the mill door.", [])
    story.turn(
        "I tie my rope beside the loft ledge and prop the front door open.", TIE_ROPE
    )
    return story.place("old-mill")[1].snapshot


def test_described_geography_is_recorded_coarse(story: _Story) -> None:
    story.turn("We step into the Old Mill.", ARRIVE)
    assert story.extractor.asked == [True]
    assert story.active_key() == "old-mill"
    record, revision = story.place("old-mill")
    assert record.label == "the Old Mill" and revision.revision == 1
    snap = revision.snapshot
    floor = snap.area("mill-floor")
    assert floor is not None and floor.level == "coarse"
    assert snap.area("storeroom") is not None
    kael = snap.token_by_ref(story.party_ref)
    assert kael is not None and kael.square is None
    # The next Turn's Planner sees what the story established.
    story.turn("I look around.", [])
    [scene_text] = [c for name, c in story.seen.planner if name == "spatial_scene"]
    assert "loft ledge: ledge 10 ft up, in mill-floor along the east wall" in scene_text
    assert "mill door: closed" in scene_text


def test_a_move_that_needs_squares_refines_first(story: _Story) -> None:
    story.turn("We step into the Old Mill.", ARRIVE)
    story.turn("I walk to the mill door.", [])
    revs = story.revisions("old-mill")
    refined = [r for r in revs if any(isinstance(u, RefineArea) for u in r.updates)]
    assert len(refined) == 1 and refined[0].revision == 2
    snap = revs[-1].snapshot
    floor = snap.area("mill-floor")
    assert floor is not None and floor.level == "gridded"
    kael = snap.token_by_ref(story.party_ref)
    assert kael is not None and kael.square is not None
    ledge = next(lv for lv in snap.levels if lv.level_id == "loft-ledge")
    assert ledge.squares
    door = snap.feature("mill-door")
    assert door is not None and door.edge is not None


def test_leaving_and_returning_finds_the_mill_as_left_map_never_opened(
    story: _Story,
) -> None:
    left = _play_to_rope(story)
    rope = left.feature("rope")
    assert rope is not None and rope.squares
    front = left.feature("front-door")
    assert front is not None and front.state == "open"
    mill_rev = story.place("old-mill")[1].revision

    story.turn("We head out to the village.", LEAVE)
    assert story.active_key() == "village"
    record, _ = story.place("old-mill")
    assert record.status == "archived"

    story.turn("We come back to the Old Mill.", RETURN)
    assert story.active_key() == "old-mill"
    _, revision = story.place("old-mill")
    # Nothing moved or was redrawn while the party was away.
    assert revision.revision == mill_rev
    assert revision.snapshot == left
    back = revision.snapshot
    back_rope, back_front = back.feature("rope"), back.feature("front-door")
    assert back_rope is not None and back_rope.squares == rope.squares
    assert back_front is not None and back_front.state == "open"
    assert [lv.squares for lv in back.levels] == [lv.squares for lv in left.levels]


def test_the_view_shows_what_was_established(story: _Story) -> None:
    truth = _play_to_rope(story)
    record, revision = story.place("old-mill")
    before = story.revisions("old-mill")
    view = story.spatial.view(story.story_id)
    assert view is not None
    # The view is the recorded revision, as the party knows it: opening it
    # generates, moves and records nothing.
    assert view["map_id"] == str(record.map_id)
    assert view["revision"] == revision.revision
    assert story.revisions("old-mill") == before
    assert story.place("old-mill")[1].snapshot == truth
    # Whatever of it the party can see is exactly what was recorded.
    player = player_snapshot(truth)
    for f in player.features:
        assert f == truth.feature(f.feature_id)
    for lv in player.levels:
        assert lv in truth.levels


def test_the_same_seed_and_turns_give_the_same_squares(story: _Story) -> None:
    _play_to_rope(story)
    record, _ = story.place("old-mill")
    revs = story.revisions("old-mill")
    for parent, child in zip(revs, revs[1:], strict=False):
        replayed = apply_all(
            parent.snapshot,
            child.updates,
            current_revision=parent.revision,
            seed=record.seed,
        )
        assert replayed == child.snapshot


def test_without_the_recorder_the_extractor_is_not_asked(
    session_factory: Any,
) -> None:
    s = _make_story(session_factory, record_places=False)
    try:
        s.turn("We step into the Old Mill.", ARRIVE)
        assert s.extractor.asked == [False]
        with session_factory() as session:
            assert store.active_scene(session, s.story_id) is None
    finally:
        s.orch.close()


def test_the_planner_sets_the_ceilings_of_a_new_place(story: _Story) -> None:
    planner = story.orch._planner_service
    planned = [PlannedHeights(name="mill floor", ceiling_ft=25)]
    plan = planner.plan

    def with_heights(*args: Any, **kwargs: Any) -> Any:
        result = plan(*args, **kwargs)
        return result.model_copy(
            update={"plan": result.plan.model_copy(update={"heights": planned})}
        )

    planner.plan = with_heights  # type: ignore[method-assign]
    story.turn("We step into the Old Mill.", ARRIVE)
    floor = story.place("old-mill")[1].snapshot.area("mill-floor")
    assert floor is not None
    assert floor.ceiling_ft == 25
    # The Writer describes the room the map will show.
    assert any("ceiling_ft" in text for _, text in story.seen.writer)
    # Said once, it stays: the story's own word changes it, the plan doesn't.
    planned[:] = [PlannedHeights(name="mill floor", ceiling_ft=40)]
    story.turn("I look up.", [])
    assert story.place("old-mill")[1].snapshot.area("mill-floor").ceiling_ft == 25
    story.turn(
        "I look up again.", [{"kind": "room", "name": "mill floor", "ceiling_ft": 30}]
    )
    assert story.place("old-mill")[1].snapshot.area("mill-floor").ceiling_ft == 30
