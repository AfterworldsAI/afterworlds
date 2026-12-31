"""Drawn moves on a Branching story's map, and the map's side of per-branch
history (issue #211; ADR-015 Decision 14, acceptance 17b).

Nothing here is priced: the story judges how far a drawn move gets. Sojourn
checks only the drawing's geometry over squares the Sojourner knows, and after
the narration moves the Sojourner as far as the prose let them.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from sqlalchemy.orm import Session

import afterworlds.persistence.orm.node  # noqa: F401
import afterworlds.persistence.orm.spatial  # noqa: F401
import afterworlds.persistence.orm.story  # noqa: F401
from afterworlds.mapper import coords, heights, store
from afterworlds.mapper.geometry import chebyshev
from afterworlds.mapper.models import (
    AddLevel,
    Area,
    Edge,
    Feature,
    Level,
    MoveToken,
    Pit,
    SetElevation,
    SetFeatureState,
    Snapshot,
    Token,
    WallTop,
    blank_snapshot,
)
from afterworlds.mapper.narration import PartyMember, translate
from afterworlds.mapper.updates import UpdateRefused, apply_all
from afterworlds.mapper.views import MAX_ROUTE_SQUARES, player_snapshot
from afterworlds.models.enums import IntentType, PacingStage, StoryMode
from afterworlds.models.node import (
    BranchingNodeMetadata,
    Node,
    NodeMetadata,
    StateDelta,
)
from afterworlds.models.session import BranchingSessionState, BranchNode, BranchTree
from afterworlds.models.spatial_narration import (
    CreatureReport,
    EnterPlace,
    HeightReport,
    RoomReport,
    SpatialReport,
    StopReport,
)
from afterworlds.models.story import Arc, Chapter, Story
from afterworlds.persistence.crud.node import create_node
from afterworlds.persistence.crud.session_state import (
    create_branching_session_state,
)
from afterworlds.persistence.crud.story import create_arc, create_chapter, create_story
from afterworlds.persistence.database import create_engine, create_session_factory
from afterworlds.persistence.orm.base import Base
from afterworlds.pipeline.branching.scene_map import (
    NOT_HERE,
    NOT_LAID_OUT,
    PIT_IN_WAY,
    BranchingMove,
    BranchingScene,
    BranchingSceneService,
    branch_path,
    explored_along,
    judged_allowance,
    move_text,
    party_ref,
    path_in,
    settle,
    settle_heights,
    step_refusal,
)
from afterworlds.pipeline.rpg.movement import (
    CORNER,
    NOT_AT_START,
    OCCUPIED_END,
    STALE,
    WALL,
)
from afterworlds.pipeline.rpg.spatial_narration import NarrationRecorder
from afterworlds.pipeline.rpg.spatial_turn import DrawnRoute, RouteRefused

NOW = datetime(2026, 12, 6, tzinfo=UTC)
STORY = UUID("5a5a5a5a-0000-4000-8000-000000000301")
ROOT = UUID("5a5a5a5a-0000-4000-8000-000000000310")
LEFT = UUID("5a5a5a5a-0000-4000-8000-000000000311")
RIGHT = UUID("5a5a5a5a-0000-4000-8000-000000000312")
YOU = "you"


def _you(snap: Snapshot) -> Token:
    [you] = [t for t in snap.tokens if t.token_id == YOU]
    return you


def _room(*, door: str = "closed", you_at: tuple[int, int] | None = (0, 1)) -> Snapshot:
    """Two rooms of three squares by three, a wall between them with a door
    in its middle, outdoors (so lit), all explored. You stand at A2."""
    snap = blank_snapshot(7, 3)
    vwalls = ["   |    " for _ in range(3)]
    return snap.model_copy(
        update={
            "terrain": (".......",) * 3,
            "vwalls": tuple(vwalls),
            "explored": ("1111111",) * 3,
            "areas": (
                Area(
                    area_id="west",
                    label="west room",
                    level="gridded",
                    setting="worked",
                    indoors=False,
                    bounds=(0, 0, 3, 3),
                ),
                Area(
                    area_id="east",
                    label="east room",
                    level="gridded",
                    setting="worked",
                    indoors=False,
                    bounds=(3, 0, 4, 3),
                ),
            ),
            "features": (
                Feature(
                    feature_id="oak-door",
                    kind="door",
                    label="oak door",
                    edge=Edge(orient="v", col=3, row=1),
                    state=door,
                ),
                Feature(
                    feature_id="table",
                    kind="other",
                    label="table",
                    squares=((1, 0),),
                    blocks_step=True,
                ),
            ),
            "tokens": (
                Token(
                    token_id=YOU,
                    glyph="Y",
                    ref=party_ref(STORY),
                    side="party",
                    label="You",
                    square=you_at,
                ),
            ),
        }
    )


def _gap_room() -> Snapshot:
    """One open room of seven by three: a pit at C3, a goblin at F2."""
    snap = _room(door="open")
    return snap.model_copy(
        update={
            "terrain": (".......",) * 3,
            "vwalls": ("        ",) * 3,
            "features": (snap.features[1],),
            "pits": (Pit(pit_id="sinkhole", squares=((2, 2),), depth_ft=10),),
            "tokens": (
                *snap.tokens,
                Token(
                    token_id="goblin",
                    glyph="g",
                    ref="story:goblin",
                    side="hostile",
                    label="goblin",
                    square=(5, 1),
                ),
            ),
        }
    )


def _sq(*labels: str) -> tuple[tuple[int, int], ...]:
    return tuple(coords.parse(s) for s in labels)


# -- branches -----------------------------------------------------------------


def test_a_branch_reads_the_nodes_from_the_root_to_its_own() -> None:
    nodes = {
        str(ROOT): BranchNode(node_id=ROOT, next_node_ids=[LEFT, RIGHT]),
        str(LEFT): BranchNode(node_id=LEFT),
        str(RIGHT): BranchNode(node_id=RIGHT),
    }
    assert path_in(nodes, LEFT) == frozenset({str(ROOT), str(LEFT)})
    assert path_in(nodes, RIGHT) == frozenset({str(ROOT), str(RIGHT)})
    assert path_in(nodes, ROOT) == frozenset({str(ROOT)})
    # A node the tree doesn't hold reads the story as one line.
    assert path_in(nodes, uuid4()) is None


# -- drawing -------------------------------------------------------------------


def test_the_allowance_is_judged_and_reaches_through_any_door() -> None:
    player = player_snapshot(_room(door="locked"))
    you = player.token(YOU)
    assert you is not None
    allowed = judged_allowance(player, you)
    body = allowed.as_json()
    assert body["judged"] is True and body["speed_ft"] == 0 and body["dash_ft"] == 0
    # Through the locked door: whether it opens is the story's to judge.
    assert allowed.routes["F2"] == ("A2", "B2", "C2", "D2", "E2", "F2")
    # The table and the wall are never drawn through.
    assert "B1" not in allowed.routes
    # The wall is gone round by the door, never drawn through.
    assert allowed.routes["D1"][:4] == ("A2", "B2", "C2", "D2")
    assert allowed.costs["C2"] == 10


def test_an_rpg_allowance_says_nothing_of_judging() -> None:
    from afterworlds.mapper.views import Allowance

    assert "judged" not in Allowance(token_id="x", speed_ft=30, dash_ft=60).as_json()


def test_the_allowance_skips_pits_and_creatures_squares() -> None:
    player = player_snapshot(_gap_room())
    you = player.token(YOU)
    assert you is not None
    allowed = judged_allowance(player, you)
    assert "C3" not in allowed.routes  # the pit: words say how you cross it
    assert "F2" not in allowed.routes  # the goblin's square
    assert "G2" in allowed.routes  # past the goblin: passing is judged


@pytest.fixture()
def db() -> Iterator[tuple[Session, BranchingSceneService]]:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    factory = create_session_factory(engine)
    sess = factory()
    create_story(
        sess,
        Story(
            story_id=STORY,
            title="Doors",
            mode=StoryMode.BRANCHING,
            created_at=NOW,
            updated_at=NOW,
        ),
    )
    sess.commit()
    try:
        yield sess, BranchingSceneService(factory, clock=lambda: NOW)
    finally:
        sess.close()
        engine.dispose()


def _begin(session: Session, snap: Snapshot) -> UUID:
    record = store.begin_scene(
        session,
        story_id=STORY,
        place_key="cellar",
        label="the cellar",
        snapshot=snap,
        seed=7,
        now=NOW,
    )
    session.commit()
    return record.map_id


def _hash(service: BranchingSceneService) -> str:
    view = service.view(STORY)
    assert view is not None
    return str(view["view_hash"])


def test_a_drawn_route_is_checked_for_geometry_only(
    db: tuple[Session, BranchingSceneService],
) -> None:
    session, service = db
    _begin(session, _room(door="locked"))
    good = DrawnRoute(squares=("A2", "B2", "C2", "D2", "E2"), view_hash=_hash(service))
    scene = service.check(STORY, good)
    assert scene.move is not None and scene.move.route == _sq(*good.squares)
    # The planner hears the route, the door it crosses, and who judges it.
    assert scene.move_text is not None
    assert "You along A2 B2 C2 D2 E2" in scene.move_text
    assert "crosses oak door (locked)" in scene.move_text
    assert "passes table" in scene.move_text
    assert "The story judges how far the Sojourner gets" in scene.move_text

    def refused(*squares: str, view_hash: str | None = None) -> RouteRefused:
        with pytest.raises(RouteRefused) as exc:
            service.check(STORY, DrawnRoute(squares=squares, view_hash=view_hash))
        return exc.value

    assert refused("A2", "B2", view_hash="stale").reason == STALE
    assert refused("B2", "C2").reason == NOT_AT_START
    assert refused("A2", "A1", "B1").reason == "solid square"
    assert refused("A1", "A2").reason == NOT_AT_START
    assert refused("A2", "B2", "C2", "C1", "D1").reason == WALL
    at = refused("A2", "B2", "C2", "D1")
    assert at.reason == CORNER and at.at == "D1"


def test_a_pit_and_an_occupied_end_are_refused(
    db: tuple[Session, BranchingSceneService],
) -> None:
    session, service = db
    _begin(session, _gap_room())
    with pytest.raises(RouteRefused) as pit:
        service.check(STORY, DrawnRoute(squares=("A2", "B3", "C3")))
    assert pit.value.reason == PIT_IN_WAY
    with pytest.raises(RouteRefused) as end:
        service.check(STORY, DrawnRoute(squares=("A2", "B2", "C2", "D2", "E2", "F2")))
    assert end.value.reason == OCCUPIED_END


def test_a_room_not_laid_out_or_a_story_without_you_takes_no_route(
    db: tuple[Session, BranchingSceneService],
) -> None:
    session, service = db
    _begin(session, _room(you_at=None))
    with pytest.raises(RouteRefused) as sketch:
        service.check(STORY, DrawnRoute(squares=("A2", "B2")))
    assert sketch.value.reason == NOT_LAID_OUT
    snap = _room().model_copy(update={"tokens": ()})
    record = store.active_scene(session, STORY)
    assert record is not None
    store.stage_revision(
        session,
        map_id=record[0].map_id,
        updates=[],
        base_revision=0,
        now=NOW,
    )
    session.rollback()
    store.archive_map(session, record[0].map_id)
    store.begin_scene(
        session,
        story_id=STORY,
        place_key="yard",
        label="the yard",
        snapshot=snap,
        seed=1,
        now=NOW,
    )
    session.commit()
    with pytest.raises(RouteRefused) as away:
        service.check(STORY, DrawnRoute(squares=("A2", "B2")))
    assert away.value.reason == NOT_HERE


# -- settling ------------------------------------------------------------------


def _move(*labels: str) -> BranchingMove:
    return BranchingMove(map_id=uuid4(), route=_sq(*labels), token_id=YOU)


def test_with_no_stop_the_move_goes_to_the_end_of_the_line() -> None:
    settled = settle(
        _room(door="open"), _move("A2", "B2", "C2", "D2", "E2"), [], revision=3
    )
    assert settled.update is not None
    assert settled.update.route == _sq("A2", "B2", "C2", "D2", "E2")
    assert settled.update.base_revision == 3


def test_a_door_the_story_left_shut_stops_the_move_before_it() -> None:
    settled = settle(
        _room(door="locked"), _move("A2", "B2", "C2", "D2", "E2"), [], revision=0
    )
    assert settled.update is not None
    assert settled.update.route == _sq("A2", "B2", "C2")
    assert "stopped short" in settled.note


def test_a_stop_cuts_the_move_beside_what_the_prose_names() -> None:
    settled = settle(
        _room(door="open", you_at=(0, 2)),
        _move("A3", "B3", "C2", "D2", "E2"),
        [StopReport(beside="the table")],
        revision=0,
    )
    assert settled.update is not None
    assert settled.update.route == _sq("A3", "B3", "C2")


def test_a_stop_beside_what_the_sojourner_started_beside_keeps_them_put() -> None:
    """You start beside the table at A2; the prose stops you beside it, so
    you never left, wherever the line went next."""
    settled = settle(
        _room(door="open"),
        _move("A2", "A3", "B3"),
        [StopReport(beside="table")],
        revision=0,
    )
    assert settled.update is None and "table" in settled.note


def test_a_stop_beside_something_the_line_never_reaches_keeps_you_put() -> None:
    """The prose stops you beside the table, but the drawn line never comes
    near it: the mapper doesn't guess, so you stay where you were."""
    settled = settle(
        _room(door="open", you_at=(0, 2)),
        _move("A3", "B3", "C3"),
        [StopReport(beside="table")],
        revision=0,
    )
    assert settled.update is None and "table" in settled.note


def test_a_stop_at_a_door_ends_on_the_square_next_to_it() -> None:
    """The door's own adjoining square is beside it: the move doesn't stop
    a square short of the door."""
    settled = settle(
        _room(door="closed"),
        _move("A2", "B2", "C2", "D2", "E2"),
        [StopReport(beside="oak door")],
        revision=0,
    )
    assert settled.update is not None
    assert settled.update.route == _sq("A2", "B2", "C2")


def test_a_stop_beside_nothing_or_something_unknown_keeps_you_put() -> None:
    snap = _room(door="open")
    route = _move("A2", "B2", "C2")
    assert settle(snap, route, [StopReport()], revision=0).update is None
    unknown = settle(snap, route, [StopReport(beside="a dragon")], revision=0)
    assert unknown.update is None and "a dragon" in unknown.note


def test_the_move_backs_off_a_square_someone_else_now_holds() -> None:
    snap = _gap_room()
    settled = settle(snap, _move("A2", "B2", "C2", "D2", "E2", "F2"), [], revision=0)
    assert settled.update is not None and settled.update.route[-1] == (4, 1)


def test_a_hidden_pit_stops_the_move_before_it() -> None:
    """The Sojourner could draw over it (it looks like ground), but the
    mapper never walks them over a pit; they stop on the square before."""
    snap = _gap_room()
    hidden = snap.model_copy(
        update={
            "pits": (Pit(pit_id="trap", squares=((3, 1),), depth_ft=10, hidden=True),)
        }
    )
    assert player_snapshot(hidden).pits == ()
    settled = settle(hidden, _move("A2", "B2", "C2", "D2", "E2"), [], revision=0)
    assert settled.update is not None
    assert settled.update.route == _sq("A2", "B2", "C2")


def test_a_corner_the_story_blocked_stops_a_diagonal_step() -> None:
    """A2 to B3 was drawable; the narration then put a boulder at A3, so the
    step would cut its corner. The same rule as drawing keeps them put."""
    snap = _room(door="open")
    boulder = Feature(
        feature_id="boulder",
        kind="other",
        label="boulder",
        squares=((0, 2),),
        blocks_step=True,
    )
    assert step_refusal(snap, (0, 1), (1, 2)) is None
    blocked = snap.model_copy(update={"features": (*snap.features, boulder)})
    assert step_refusal(blocked, (0, 1), (1, 2)) == CORNER
    assert settle(blocked, _move("A2", "B3"), [], revision=0).update is None


def test_a_door_the_story_put_on_a_corner_stops_a_diagonal_step() -> None:
    """Even an open door on a corner line blocks a diagonal step, when
    drawing and when settling alike."""
    snap = _gap_room()
    door = Feature(
        feature_id="gate",
        kind="door",
        label="gate",
        edge=Edge(orient="v", col=4, row=1),
        state="open",
    )
    gated = snap.model_copy(update={"features": (*snap.features, door)})
    assert step_refusal(gated, (3, 1), (4, 0)) == CORNER
    settled = settle(gated, _move("A2", "B2", "C2", "D2", "E1"), [], revision=0)
    assert settled.update is not None
    assert settled.update.route == _sq("A2", "B2", "C2", "D2")


def test_no_route_is_offered_longer_than_a_route_can_be_sent() -> None:
    """Nothing prices a judged move, so the view caps routes at what the
    scene API accepts."""
    snap = blank_snapshot(80, 1).model_copy(
        update={
            "terrain": ("." * 80,),
            "explored": ("1" * 80,),
            "tokens": (
                Token(
                    token_id=YOU,
                    glyph="Y",
                    ref=party_ref(STORY),
                    side="party",
                    label="You",
                    square=(0, 0),
                ),
            ),
        }
    )
    allowance = judged_allowance(snap, snap.tokens[0])
    far = coords.label((MAX_ROUTE_SQUARES - 1, 0))
    assert len(allowance.routes[far]) == MAX_ROUTE_SQUARES
    assert coords.label((MAX_ROUTE_SQUARES, 0)) not in allowance.routes


def test_a_move_through_the_dark_explores_beside_every_step() -> None:
    """In a dark room the Sojourner sees only the squares beside them, so a
    walk down the middle row explores the rows either side all the way."""
    snap = blank_snapshot(7, 3).model_copy(
        update={
            "terrain": (".......",) * 3,
            "explored": ("0000000", "1111111", "0000000"),
            "areas": (
                Area(
                    area_id="cellar",
                    label="cellar",
                    level="gridded",
                    setting="worked",
                    indoors=True,
                    bounds=(0, 0, 7, 3),
                ),
            ),
            "tokens": _room().tokens,
        }
    )
    walk = MoveToken(
        base_revision=0,
        token_id=YOU,
        route=_sq("A2", "B2", "C2", "D2", "E2", "F2", "G2"),
    )
    seen = explored_along(snap, walk, 0)
    assert seen is not None
    assert set(_sq("A1", "C1", "G1", "A3", "D3", "G3")) <= set(seen.squares)


def test_a_stop_report_is_not_a_fact_about_the_place() -> None:
    snap = _room()
    out = translate(snap, [StopReport(beside="table")], revision=0, seed=1)
    assert out.updates == [] and out.refused == []


def test_move_text_names_creatures_and_pits_along_the_way() -> None:
    player = player_snapshot(_gap_room())
    text = move_text(player, _you(player), _sq("A2", "B2", "C2", "D2", "E2"))
    assert "passes goblin" in text
    assert "passes pit sinkhole, 10 ft deep" in text


# -- per-branch history (acceptance 17b) --------------------------------------


def _tree(session: Session) -> None:
    arc = Arc(story_id=STORY, title="Arc", order=0)
    create_arc(session, arc)
    chapter = Chapter(arc_id=arc.arc_id, title="Chapter", order=0)
    create_chapter(session, chapter)
    for node_id in (ROOT, LEFT, RIGHT):
        create_node(
            session,
            Node(
                node_id=node_id,
                chapter_id=chapter.chapter_id,
                content="",
                state_delta=StateDelta(),
                branching_logic=[],
                intent_type=IntentType.IN_CHARACTER_ACTION,
                metadata=NodeMetadata(timestamp=NOW),
                mode_metadata=BranchingNodeMetadata(),
            ),
        )
    create_branching_session_state(
        session,
        BranchingSessionState(
            story_id=STORY,
            pacing_stage=PacingStage.SETUP,
            branch_tree=BranchTree(
                root_node_id=ROOT,
                nodes={
                    str(ROOT): BranchNode(node_id=ROOT, next_node_ids=[LEFT, RIGHT]),
                    str(LEFT): BranchNode(node_id=LEFT),
                    str(RIGHT): BranchNode(node_id=RIGHT),
                },
            ),
            current_node_id=RIGHT,
        ),
    )
    session.commit()


def test_a_door_opened_on_one_branch_is_still_shut_on_the_other(
    db: tuple[Session, BranchingSceneService],
) -> None:
    """Acceptance 17b: each branch starts from the map at its fork. The map
    view is never opened."""
    session, _ = db
    _tree(session)
    map_id = _begin(session, _room(door="closed"))
    left = branch_path(session, STORY, LEFT)
    right = branch_path(session, STORY, RIGHT)
    assert left == frozenset({str(ROOT), str(LEFT)})
    # At the fork, the room was described at the root.
    at_root = store.stage_revision(
        session,
        map_id=map_id,
        updates=[],
        base_revision=0,
        now=NOW,
        node_id=ROOT,
        path=branch_path(session, STORY, ROOT),
    )
    # On the left branch the story opens the door.
    opened = store.stage_revision(
        session,
        map_id=map_id,
        updates=[SetFeatureState(base_revision=1, feature_id="oak-door", state="open")],
        base_revision=1,
        now=NOW,
        node_id=LEFT,
        path=left,
    )
    assert opened.revision == 2 and opened.parent_revision == at_root.revision
    # The right branch still reads the fork's map: the door is shut, and a
    # change there grows from the fork, not from the left branch.
    found = store.place_record(session, story_id=STORY, place_key="cellar", path=right)
    assert found is not None and found[1].revision == 1
    door = found[1].snapshot.feature("oak-door")
    assert door is not None and door.state == "closed"
    with pytest.raises(Exception, match="moved on"):
        store.stage_revision(
            session,
            map_id=map_id,
            updates=[],
            base_revision=2,
            now=NOW,
            node_id=RIGHT,
            path=right,
        )
    locked = store.stage_revision(
        session,
        map_id=map_id,
        updates=[
            SetFeatureState(base_revision=1, feature_id="oak-door", state="locked")
        ],
        base_revision=1,
        now=NOW,
        node_id=RIGHT,
        path=right,
    )
    assert locked.revision == 3 and locked.parent_revision == 1
    on_left = store.place_record(session, story_id=STORY, place_key="cellar", path=left)
    assert on_left is not None
    assert on_left[1].snapshot.feature("oak-door").state == "open"  # type: ignore[union-attr]
    # Read as one line (no branch), the latest revision is the newest.
    assert store.active_scene(session, STORY)[1].revision == 3  # type: ignore[index]


def test_each_branch_keeps_its_own_scene(
    db: tuple[Session, BranchingSceneService],
) -> None:
    session, service = db
    _tree(session)
    left = branch_path(session, STORY, LEFT)
    right = branch_path(session, STORY, RIGHT)
    recorder = NarrationRecorder(lambda _sid: None, clock=lambda: NOW)
    recorder.record(
        session,
        STORY,
        [EnterPlace(place="the cellar")],
        turn_id=None,
        node_id=ROOT,
        path=branch_path(session, STORY, ROOT),
        branching=True,
    )
    recorder.record(
        session,
        STORY,
        [EnterPlace(place="the yard")],
        turn_id=None,
        node_id=LEFT,
        path=left,
        branching=True,
    )
    session.commit()
    on_left = store.active_scene(session, STORY, left)
    on_right = store.active_scene(session, STORY, right)
    assert on_left is not None and on_left[0].place_key == "yard"
    assert on_right is not None and on_right[0].place_key == "cellar"
    # The view follows the story's current node, the right branch.
    view = service.view(STORY)
    assert view is not None and view["label"] == "the cellar"


def test_the_recorder_hands_stops_back(
    db: tuple[Session, BranchingSceneService],
) -> None:
    session, _ = db
    _begin(session, _room())
    recorder = NarrationRecorder(lambda _sid: None, clock=lambda: NOW)
    out = recorder.record(session, STORY, [StopReport(beside="table")], turn_id=None)
    assert out.stops == [StopReport(beside="table")] and out.staged == []


# -- after the narration --------------------------------------------------------


def test_after_the_narration_the_move_is_staged_on_the_branch(
    db: tuple[Session, BranchingSceneService],
) -> None:
    session, service = db
    _tree(session)
    map_id = _begin(session, _room(door="open"))
    right = branch_path(session, STORY, RIGHT)
    move = BranchingMove(map_id=map_id, route=_sq("A2", "B2", "C2", "D2"), token_id=YOU)
    notes = service.after_narration(
        session, STORY, path=right, node_id=RIGHT, turn_id=None, move=move, stops=[]
    )
    assert notes == ["moved to D2"]
    found = store.active_scene(session, STORY, right)
    assert found is not None and found[1].revision == 1
    assert found[1].snapshot.token(YOU).square == (3, 1)  # type: ignore[union-attr]
    assert found[1].node_id == RIGHT
    # The left branch never saw the move.
    other = store.active_scene(session, STORY, branch_path(session, STORY, LEFT))
    assert other is not None and other[1].revision == 0


def test_after_the_narration_your_sketched_room_is_laid_out(
    db: tuple[Session, BranchingSceneService],
) -> None:
    session, service = db
    recorder = NarrationRecorder(
        lambda _sid: PartyMember(ref=party_ref(STORY), label="You"),
        clock=lambda: NOW,
    )
    recorder.record(
        session,
        STORY,
        [
            EnterPlace(place="the cellar", room="cellar floor"),
            RoomReport(name="cellar floor", size="small"),
        ],
        turn_id=None,
    )
    before = store.active_scene(session, STORY)
    assert before is not None
    you = before[1].snapshot.token_by_ref(party_ref(STORY))
    assert you is not None and you.square is None
    notes = service.after_narration(
        session, STORY, path=None, node_id=None, turn_id=None, move=None, stops=[]
    )
    assert notes == []
    found = store.active_scene(session, STORY)
    assert found is not None and found[1].revision == before[1].revision + 1
    you = found[1].snapshot.token_by_ref(party_ref(STORY))
    assert you is not None and you.square is not None
    area = found[1].snapshot.area("cellar-floor")
    assert area is not None and area.level == "gridded"
    # And the next move can be drawn.
    session.commit()
    view = service.view(STORY)
    assert view is not None and view["allowance"]["judged"] is True  # type: ignore[index]


# -- through the air (issue #211, flight) ---------------------------------------


def _up(snap: Snapshot, z_ft: int) -> Snapshot:
    return snap.model_copy(
        update={
            "tokens": tuple(
                t.model_copy(update={"z_ft": z_ft}) if t.token_id == YOU else t
                for t in snap.tokens
            )
        }
    )


def _walled(snap: Snapshot, top: int) -> Snapshot:
    """The wall between the rooms *top* ft high."""
    return snap.model_copy(
        update={
            "wall_tops": tuple(
                WallTop(edge=Edge(orient="v", col=3, row=r), top_ft=top)
                for r in range(3)
            )
        }
    )


def _flight(labels: tuple[str, ...], z_ft: tuple[int, ...]) -> BranchingMove:
    return replace(_move(*labels), z_ft=z_ft)


def _checked(
    db: tuple[Session, BranchingSceneService], snap: Snapshot, drawn: DrawnRoute
) -> BranchingScene:
    session, service = db
    _begin(session, snap)
    return service.check(STORY, drawn)


OVER = ("A2", "B2", "C2", "D2", "E2")


def test_a_line_through_the_air_goes_over_a_wall(
    db: tuple[Session, BranchingSceneService],
) -> None:
    drawn = DrawnRoute(squares=("A3", "B3", "C3", "D3"), z_ft=(0, 5, 10, 10))
    scene = _checked(db, _walled(_room(you_at=(0, 2)), 10), drawn)
    assert scene.move is not None
    assert scene.move.z_ft == (0, 5, 10, 10)
    assert scene.move_text is not None
    assert "A3 (0 ft up) B3 (5 ft up) C3 (10 ft up) D3 (10 ft up)" in scene.move_text
    assert "goes through the air and ends in the air" in scene.move_text
    assert "is the story's to judge" in scene.move_text


@pytest.mark.parametrize(
    ("z_ft", "reason", "at"),
    [
        ((0, 5, 5, 5), "a wall is in the way", "D3"),
        ((0, 10, 10, 10), "it rises more than one step", "B3"),
        ((5, 5, 10, 10), NOT_AT_START, "A3"),
    ],
)
def test_a_line_through_the_air_is_refused_where_the_map_stops_it(
    db: tuple[Session, BranchingSceneService],
    z_ft: tuple[int, ...],
    reason: str,
    at: str,
) -> None:
    session, service = db
    _begin(session, _walled(_room(you_at=(0, 2)), 10))
    with pytest.raises(RouteRefused) as no:
        service.check(STORY, DrawnRoute(squares=("A3", "B3", "C3", "D3"), z_ft=z_ft))
    assert (no.value.reason, no.value.at) == (reason, at)


@pytest.mark.parametrize("z_ft", [None, (0, 0), (0, 5, 0, 0)])
def test_the_steps_on_foot_are_checked_whether_or_not_heights_are_drawn(
    db: tuple[Session, BranchingSceneService], z_ft: tuple[int, ...] | None
) -> None:
    """A corner and a thing stop a walk drawn with heights as they stop one
    drawn without, after a landing too (Codex review of PR 267)."""
    landing = z_ft is not None and len(z_ft) == 4
    start = ("A1", "B1") if landing else ()
    corner = _walled(_room(you_at=(0, 0) if landing else (2, 0)), 10)
    pillar = _room(you_at=(0, 0) if landing else (2, 0)).model_copy(
        update={
            "features": (
                Feature(
                    feature_id="p",
                    kind="pillar",
                    label="pillar",
                    squares=((3, 1),),
                    blocks_step=True,
                ),
            )
        }
    )
    for snap in (corner, pillar):
        with pytest.raises(RouteRefused) as caught:
            _checked(db, snap, DrawnRoute(squares=(*start, "C1", "D2"), z_ft=z_ft))
        assert caught.value.at == "D2"


@pytest.mark.parametrize("z_ft", [None, (10, 10, 10, 10)])
def test_a_bridge_over_a_low_wall_is_drawn_and_settled(
    z_ft: tuple[int, ...] | None,
) -> None:
    from tests.pipeline.rpg.test_movement_heights import bridge_over_a_wall

    low, high = bridge_over_a_wall(3), bridge_over_a_wall(12)
    assert "E5" in judged_allowance(low, low.tokens[0]).routes
    assert "E5" not in judged_allowance(high, high.tokens[0]).routes
    for squares in (("B5", "C5", "D5", "E5"), ("B5", "C5", "D4", "E5")):
        line = replace(_move(*squares), z_ft=z_ft, token_id="hero")
        [ended] = _ends(low, line)
        assert ended == "E5"
        [stopped] = _ends(high, line)
        assert stopped == "C5"


def _ends(snap: Snapshot, line: BranchingMove) -> list[str]:
    done = settle(snap, line, [], revision=0)
    assert done.update is not None
    moved = apply_all(snap, [done.update], current_revision=0, seed=1)
    return [coords.label(t.square) for t in moved.tokens if t.square is not None]


def test_a_way_on_top_is_offered_past_a_shorter_way_beneath() -> None:
    from tests.pipeline.rpg.test_movement_heights import over_the_crates

    snap = over_the_crates("B9")
    offered = judged_allowance(snap, snap.tokens[0])
    assert offered.routes["E9"][-4:] == ("B9", "C9", "D9", "E9")


@pytest.mark.parametrize("z_ft", [None, (10, 10)])
def test_no_line_goes_on_foot_through_the_wall_above_a_door(
    db: tuple[Session, BranchingSceneService], z_ft: tuple[int, int] | None
) -> None:
    """Open or shut (Codex review of PR 267)."""
    from tests.pipeline.rpg.test_movement_heights import over_a_doorway

    line = replace(_move("E5", "F5"), z_ft=z_ft, token_id="hero")
    for state in ("open", "closed"):
        blocked, over = (
            snap.model_copy(
                update={
                    "features": tuple(
                        f.model_copy(update={"state": state}) for f in snap.features
                    )
                }
            )
            for snap in (over_a_doorway(), over_a_doorway(8))
        )
        offered = judged_allowance(blocked, blocked.tokens[0]).routes
        assert offered.get("F5") != ("E5", "F5")
        assert settle(blocked, line, [], revision=0).update is None
        offered = judged_allowance(over, over.tokens[0]).routes
        assert offered["F5"] == ("E5", "F5")
        assert _ends(over, line) == ["F5"]
    you = blocked.tokens[0].model_copy(
        update={"token_id": YOU, "ref": party_ref(STORY)}
    )
    drawn = DrawnRoute(squares=("E5", "F5"), z_ft=z_ft)
    with pytest.raises(RouteRefused) as caught:
        seen = tuple("1" * blocked.width for _ in range(blocked.height))
        lit = blocked.model_copy(update={"tokens": (you,), "explored": seen})
        _checked(db, lit, drawn)
    assert (caught.value.reason, caught.value.at) == (WALL, "F5")


def test_a_bridge_carries_the_line_across_a_pit() -> None:
    from tests.pipeline.rpg.test_movement_heights import ACROSS, chasm

    snap = chasm("C5")
    offered = judged_allowance(snap, snap.tokens[0]).routes
    assert offered["E5"] == ACROSS[:3]
    for z_ft in (None, (10,) * 5):
        line = replace(_move(*ACROSS), z_ft=z_ft, token_id="hero")
        assert _ends(snap, line) == ["G5"]
    # From the edge of the pit, 10 ft below the bridge, it is the pit.
    edge = chasm("C6")
    assert "E5" not in judged_allowance(edge, edge.tokens[0]).routes
    line = replace(_move("C6", "D5"), token_id="hero")
    assert settle(edge, line, [], revision=0).update is None


def test_no_line_is_drawn_where_there_is_no_height_to_stand() -> None:
    from tests.pipeline.rpg.test_movement_heights import under_a_ceiling

    low, enough = under_a_ceiling(8), under_a_ceiling(10)
    assert "B5" not in judged_allowance(low, low.tokens[0]).routes
    assert "B5" in judged_allowance(enough, enough.tokens[0]).routes
    line = replace(_move("A5", "B5"), token_id="hero")
    assert settle(low, line, [], revision=0).update is None
    assert settle(enough, line, [], revision=0).update is not None


@pytest.mark.parametrize(
    ("low", "z_ft"),
    [({"height_ft": 5, "underside_ft": 4}, (0, 0)), ({"ceiling_ft": 12}, (0, 10))],
)
def test_a_step_on_foot_needs_the_height_to_stand(
    db: tuple[Session, BranchingSceneService],
    low: dict[str, int],
    z_ft: tuple[int, int],
) -> None:
    """Beneath a balcony with 4 ft under it, or on top of one with 2 ft over
    it (Codex review of PR 267)."""
    ceiling = low.pop("ceiling_ft", None)
    base = _room(you_at=(0, 0))
    balcony = Level(
        level_id="b",
        kind="balcony",
        label="balcony",
        squares=((0, 1),),
        **{"height_ft": 10, "underside_ft": 9, **low},
    )
    snap = base.model_copy(
        update={
            "levels": (balcony,),
            "areas": tuple(
                a.model_copy(update={"ceiling_ft": ceiling}) for a in base.areas
            ),
        }
    )
    with pytest.raises(RouteRefused) as caught:
        _checked(db, snap, DrawnRoute(squares=("A1", "A2"), z_ft=z_ft))
    assert (caught.value.reason, caught.value.at) == ("there isn't the height", "A2")


def test_a_wall_of_unknown_height_is_the_storys_to_judge(
    db: tuple[Session, BranchingSceneService],
) -> None:
    drawn = DrawnRoute(squares=("A3", "B3", "C3", "D3"), z_ft=(0, 5, 10, 10))
    assert _checked(db, _room(you_at=(0, 2)), drawn).move is not None


def test_a_line_flies_through_a_shut_door_as_a_walk_does(
    db: tuple[Session, BranchingSceneService],
) -> None:
    """Whether the door opens is the story's; the flight ends before one it
    left shut, in the air where it was."""
    snap = _room(door="closed")
    drawn = DrawnRoute(squares=OVER, z_ft=(0, 1, 1, 1, 1))
    scene = _checked(db, snap, drawn)
    assert scene.move is not None
    settled = settle(snap, scene.move, [], revision=0)
    assert settled.update is not None
    assert (settled.update.route, settled.update.z_ft) == (
        _sq("A2", "B2", "C2"),
        (0, 1, 1),
    )


def test_a_settled_flight_stays_in_the_air() -> None:
    snap = _walled(_room(you_at=(0, 2)), 10)
    move = _flight(("A3", "B3", "C3", "D3"), (0, 5, 10, 10))
    settled = settle(snap, move, [], revision=0)
    assert settled.update is not None
    after = apply_all(snap, [settled.update], current_revision=0, seed=1)
    you = after.token(YOU)
    assert you is not None
    assert (you.square, you.z_ft) == ((3, 2), 10)


def test_a_line_in_the_air_with_no_heights_keeps_the_one_it_is_at(
    db: tuple[Session, BranchingSceneService],
) -> None:
    snap = _up(_walled(_room(you_at=(0, 2)), 10), 15)
    scene = _checked(db, snap, DrawnRoute(squares=("A3", "B3", "C3")))
    assert scene.move is not None
    assert scene.move.z_ft == (15, 15, 15)


def test_in_the_air_the_sojourner_can_draw_past_what_is_below() -> None:
    snap = _walled(_room(), 10)
    ground = judged_allowance(player_snapshot(snap), snap.tokens[0])
    assert ground.flying
    assert "B1" not in ground.costs  # the table is there
    aloft = _up(snap, 10)
    air = judged_allowance(player_snapshot(aloft), aloft.tokens[0])
    # Over the table, whose top the story never gave, and over the wall.
    assert {"B1", "D3", "G1"} <= set(air.costs)


def test_the_prose_brings_the_sojourner_down_after_the_flight() -> None:
    snap = _walled(_room(you_at=(0, 2)), 10)
    move = _flight(("A3", "B3", "C3", "D3"), (0, 5, 10, 10))
    settled = settle(snap, move, [], revision=0)
    assert settled.update is not None
    after = apply_all(snap, [settled.update], current_revision=0, seed=1)
    lands = HeightReport(who="You", height_ft=0)
    down = settle_heights(after, YOU, [lands], revision=0)
    assert down is not None
    landed = apply_all(after, [down], current_revision=0, seed=1).token(YOU)
    assert landed is not None
    assert landed.z_ft is None
    assert settle_heights(after, YOU, [], revision=0) is None
    still = HeightReport(who="You", height_ft=10)
    assert settle_heights(after, YOU, [still], revision=0) is None


def test_the_drawn_flight_says_what_it_passes_over_and_under() -> None:
    snap = _room(you_at=(0, 0))
    beam = Feature(
        feature_id="beam",
        kind="beam",
        label="beam",
        squares=((2, 0),),
        blocks_step=True,
        bottom_ft=20,
        top_ft=21,
    )
    table = snap.features[1].model_copy(update={"top_ft": 3})
    snap = snap.model_copy(update={"features": (snap.features[0], table, beam)})
    text = move_text(snap, _you(snap), _sq("A1", "B1", "C1"), (0, 5, 5))
    assert "passes over table" in text
    assert "passes under beam" in text


def test_who_hovers_over_the_sojourner_is_not_the_one_who_walks() -> None:
    """Codex review of PR 267: a bat listed first, straight above them."""
    snap = _room(you_at=(0, 0))
    you = _you(snap)
    bat = you.model_copy(
        update={
            "token_id": "bat",
            "ref": "story:bat",
            "label": "bat",
            "side": "hostile",
            "z_ft": 15,
        }
    )
    snap = snap.model_copy(update={"tokens": (bat, *snap.tokens)})
    text = move_text(snap, you, _sq("A1", "B1"))
    assert "through the air" not in text
    assert "passes bat" in text


def test_flying_over_a_pit_is_drawn_where_walking_in_is_not(
    db: tuple[Session, BranchingSceneService],
) -> None:
    snap = _room().model_copy(
        update={"pits": (Pit(pit_id="shaft", squares=((2, 1),), depth_ft=10),)}
    )
    session, service = db
    _begin(session, snap)
    over = DrawnRoute(squares=("A2", "B2", "C2"), z_ft=(0, 0, 0))
    assert service.check(STORY, over).move is not None
    into = DrawnRoute(squares=("A2", "B2", "C2"), z_ft=(0, 0, -10))
    with pytest.raises(RouteRefused) as no:
        service.check(STORY, into)
    assert no.value.reason == PIT_IN_WAY


def test_straight_up_and_down_is_checked_told_and_settled(
    db: tuple[Session, BranchingSceneService],
) -> None:
    """Codex review of PR 267: take off on the spot, over the wall, and land
    on the spot, as the map draws it."""
    session, service = db
    snap = _walled(_room(door="open"), 10)
    squares = ("A2", "A2", "A2", "B2", "C2", "D2", "D2", "D2")
    drawn = DrawnRoute(squares=squares, z_ft=(0, 5, 10, 10, 10, 10, 5, 0))
    scene = _checked(db, snap, drawn)
    assert scene.move is not None and scene.move_text is not None
    assert "passes over oak door" in scene.move_text
    assert "crosses oak door" not in scene.move_text
    notes = service.after_narration(
        session,
        STORY,
        path=None,
        node_id=None,
        turn_id=None,
        move=scene.move,
        stops=[],
    )
    assert notes == ["moved to D2, 0 ft up"]
    found = store.active_scene(session, STORY)
    assert found is not None
    you = found[1].snapshot.token(YOU)
    assert you is not None and (you.square, you.z_ft) == ((3, 1), None)


def test_a_line_through_the_doorway_says_it_crosses_the_door() -> None:
    snap = _walled(_room(door="open"), 10)
    said = move_text(snap, _you(snap), _sq("B2", "C2", "D2"), (0, 2, 2))
    assert "crosses oak door (open)" in said


def test_a_flight_that_lands_in_a_pit_walks_on_along_its_floor(
    db: tuple[Session, BranchingSceneService],
) -> None:
    """Codex review of PR 267: the floor counts from where the line lands,
    not from where it starts; and back out it is a pit again."""
    pit = Pit(pit_id="shaft", squares=((1, 1), (2, 1), (2, 2)), depth_ft=10)
    snap = _room().model_copy(update={"pits": (pit,)})
    drawn = DrawnRoute(squares=("A2", "B2", "C2", "C3"), z_ft=(0, -5, -10, -10))
    scene = _checked(db, snap, drawn)
    assert scene.move is not None
    settled = settle(snap, scene.move, [], revision=0)
    assert settled.update is not None
    assert settled.update.route == _sq("A2", "B2", "C2", "C3")
    [you] = [t for t in snap.tokens if t.token_id == YOU]
    below = you.model_copy(update={"square": (2, 1), "z_ft": None})
    inside = snap.model_copy(update={"tokens": (below,)})
    offered = judged_allowance(inside, below).routes
    assert offered["C3"] == ("C2", "C3")
    assert "B2" in offered
    climbs = replace(_move("C2", "C1", "B2"), token_id=YOU)
    [ended] = _ends(inside, climbs)
    assert ended == "C1"


def test_the_sojourners_height_waits_for_their_drawn_move(
    db: tuple[Session, BranchingSceneService],
) -> None:
    session, _ = db
    recorder = NarrationRecorder(
        lambda _sid: PartyMember(ref=party_ref(STORY), label="You"), clock=lambda: NOW
    )
    rise = HeightReport(who="you", height_ft=10)
    moving = recorder.record(session, STORY, [rise], turn_id=None, moving=True)
    assert (moving.rises, moving.staged) == ([rise], [])
    # The height report has the last word, as when no move is drawn (Codex
    # review of PR 267).
    seen = CreatureReport(name="You", room="cellar", height_ft=20)
    for told in ([seen, rise], [rise, seen]):
        both = recorder.record(session, STORY, told, turn_id=None, moving=True)
        assert [r.height_ft for r in both.rises] == [20, 10]
    assert recorder.record(session, STORY, [rise], turn_id=None).rises == []


def _trapped(z_ft: int) -> Snapshot:
    """The Sojourner *z_ft* up over a pit no one has found, two squares in."""
    from tests.mapper.test_flight_contract import ground, token, with_pit

    you = token("hero", "D2", z_ft, "party")
    if z_ft == 0:
        you = you.model_copy(update={"z_ft": 0})
    return with_pit(ground(), "D2", 10, "trap", True).model_copy(
        update={"tokens": (you,)}
    )


def test_someone_set_down_on_a_hidden_pit_stands_there_and_walks_on() -> None:
    """The map shows them on plain floor, so it goes on as plain floor."""
    snap = _trapped(10)
    down = settle_heights(
        snap, "hero", [HeightReport(who="You", height_ft=0)], revision=0
    )
    assert down is not None and down.z_ft == 0
    landed = apply_all(snap, [down], current_revision=0, seed=1)
    shown = player_snapshot(landed)
    [you] = shown.tokens
    assert (you.z_ft, shown.pits) == (None, ())
    assert judged_allowance(shown, you).routes["F2"] == ("D2", "E2", "F2")
    line = replace(_move("D2", "E2", "F2"), token_id="hero")
    assert _ends(landed, line) == ["F2"]
    assert _ends(landed, replace(line, z_ft=(0, 5, 0))) == ["F2"]


def test_words_for_a_line_along_a_pits_floor_do_not_go_under_it() -> None:
    from tests.mapper.test_flight_contract import ground, token

    pit = Pit(pit_id="shaft", label="shaft", squares=_sq("D2", "E2"), depth_ft=10)
    rows = [list(r) for r in ground().terrain]
    rows[1][3] = rows[1][4] = "_"
    snap = ground().model_copy(
        update={
            "pits": (pit,),
            "terrain": tuple(map("".join, rows)),
            "tokens": (token("hero", "D2", 0, "party"),),
        }
    )
    said = move_text(snap, snap.tokens[0], _sq("D2", "E2"), (-10, -10))
    assert "under pit" not in said and "shaft" in said


def test_someone_who_lands_where_another_stands_comes_down_beside_them() -> None:
    from tests.mapper.test_flight_contract import ground, token

    you = token("hero", "D4", 10, "party")
    snap = ground().model_copy(
        update={"tokens": (you, token("goblin", "D4", 0, "hostile"))}
    )
    down = settle_heights(
        snap, "hero", [HeightReport(who="You", height_ft=0)], revision=0
    )
    assert down is not None
    landed = apply_all(snap, [down], current_revision=0, seed=1).token("hero")
    assert landed is not None and landed.square is not None
    assert (landed.z_ft, chebyshev(landed.square, _sq("D4")[0])) == (None, 1)


def test_a_low_ceiling_holds_whoever_the_prose_lifts() -> None:
    from tests.mapper.test_flight_contract import ground, token

    room = ground(indoors=True, ceiling_ft=12)
    snap = room.model_copy(update={"tokens": (token("hero", "D4", 0, "party"),)})
    up = settle_heights(
        snap, "hero", [HeightReport(who="You", height_ft=20)], revision=0
    )
    assert isinstance(up, SetElevation) and up.z_ft == 7


@pytest.mark.parametrize("ceiling_ft", [40, 12])
def test_a_flight_into_another_place_ends_there_as_high_as_the_prose_says(
    db: tuple[Session, BranchingSceneService], ceiling_ft: int
) -> None:
    session, service = db
    _begin(session, _room(you_at=(0, 2)))
    recorder = NarrationRecorder(
        lambda _sid: PartyMember(ref=party_ref(STORY), label="You"),
        clock=lambda: NOW,
    )
    move = _flight(("A3", "B3"), (0, 5))
    told = recorder.record(
        session,
        STORY,
        [
            EnterPlace(place="the tower", room="belfry"),
            RoomReport(name="belfry", ceiling_ft=ceiling_ft),
            HeightReport(who="You", height_ft=10),
        ],
        turn_id=None,
        branching=True,
        moving=True,
    )
    service.after_narration(
        session,
        STORY,
        path=None,
        node_id=None,
        turn_id=None,
        move=move,
        stops=[],
        rises=told.rises,
    )
    found = store.active_scene(session, STORY)
    assert found is not None and found[0].place_key == "tower"
    snap = found[1].snapshot
    you = snap.token_by_ref(party_ref(STORY))
    assert you is not None and you.square is not None
    assert heights.z_of(snap, you) == min(10, ceiling_ft - 5)


@pytest.mark.parametrize("z_ft", [None, (0, 12)])
def test_a_climb_from_a_pit_no_one_found_goes_as_from_the_floor(
    z_ft: tuple[int, ...] | None,
) -> None:
    ledge = Level(
        level_id="ledge", kind="ledge", label="ledge", squares=_sq("E2"), height_ft=12
    )
    snap = _trapped(0).model_copy(update={"levels": (ledge,)})
    shown = player_snapshot(snap)
    assert judged_allowance(shown, shown.tokens[0]).routes["E2"] == ("D2", "E2")
    line = replace(_move("D2", "E2"), token_id="hero", z_ft=z_ft)
    assert _ends(snap, line) == ["E2"]


@pytest.mark.parametrize("as_creature", [False, True])
def test_a_ceiling_told_as_the_sojourner_lands_under_it_is_kept(
    db: tuple[Session, BranchingSceneService], as_creature: bool
) -> None:
    """Codex review of PR 267: it waits for the drawn move and the landing."""
    session, service = db
    map_id = _begin(session, _up(_room(you_at=(0, 2)), 20))
    recorder = NarrationRecorder(
        lambda _sid: PartyMember(ref=party_ref(STORY), label="You"),
        clock=lambda: NOW,
    )
    [room, *_] = _room().areas
    lands: SpatialReport = HeightReport(who="You", height_ft=0)
    if as_creature:
        lands = CreatureReport(name="You", room=room.label, height_ft=0)
    told = recorder.record(
        session,
        STORY,
        [RoomReport(name=room.label, ceiling_ft=8), lands],
        turn_id=None,
        branching=True,
        moving=True,
    )
    notes = service.after_narration(
        session,
        STORY,
        path=None,
        node_id=None,
        turn_id=None,
        move=replace(_flight(("A3", "B3"), (20, 20)), map_id=map_id),
        stops=[],
        rises=told.rises,
        again=told.again,
    )
    found = store.active_scene(session, STORY)
    assert found is not None
    snap = found[1].snapshot
    you = snap.token_by_ref(party_ref(STORY))
    assert you is not None and you.square == (1, 2), notes
    assert heights.z_of(snap, you) == 0
    kept = snap.area(room.area_id)
    assert kept is not None and kept.ceiling_ft == 8


def test_a_ledge_told_under_the_start_of_a_flight_does_not_stop_it() -> None:
    from tests.mapper.test_flight_contract import ground, token

    snap = ground().model_copy(update={"tokens": (token("hero", "B2", 0, "party"),)})
    ledge = Level(
        level_id="ledge", kind="ledge", label="ledge", squares=_sq("B2"), height_ft=5
    )
    told = apply_all(
        snap, [AddLevel(base_revision=0, level=ledge)], current_revision=0, seed=1
    )
    line = replace(_flight(("B2", "C2", "D2"), (0, 5, 10)), token_id="hero")
    assert _ends(told, line) == ["D2"]


def _with_gallery(you_at: tuple[int, int], up_ft: int = 0) -> Snapshot:
    gallery = Level(
        level_id="gallery",
        kind="balcony",
        label="gallery",
        squares=_sq("B2", "C2"),
        height_ft=10,
        underside_ft=9,
    )
    snap = _room(door="open", you_at=you_at)
    snap = snap.model_copy(update={"levels": (gallery,)})
    return _up(snap, up_ft) if up_ft else snap


def test_the_drawn_flight_counts_its_height_as_the_scene_and_the_story_do(
    db: tuple[Session, BranchingSceneService],
) -> None:
    session, service = db
    _begin(session, _with_gallery((1, 1), 15))
    scene = service.check(STORY, DrawnRoute(squares=("B2", "C2", "D2")))
    assert "in the air, 5 ft up" in scene.scene_text
    assert scene.move_text is not None
    assert "B2 (5 ft up) C2 (5 ft up) D2 (15 ft up)" in scene.move_text


def test_a_flight_that_lands_on_a_balcony_is_told_so() -> None:
    snap = _with_gallery((0, 1))
    you = _you(snap)
    over = move_text(snap, you, _sq("A2", "A2", "B2"), (0, 5, 10))
    assert "B2 (on gallery)" in over
    assert "goes onto gallery" in over and "over gallery" not in over
    past = move_text(snap, you, _sq("A2", "B2", "C2"), (15, 15, 15))
    assert "passes over gallery" in past


def test_who_rises_where_there_is_no_room_goes_up_through_no_floor() -> None:
    """A stage whose underside is 4 ft up, beside someone beneath a beam."""
    side = tuple((c, r) for c in (0, 1) for r in range(3))
    stage = Level(
        level_id="stage", kind="platform", squares=side, height_ft=5, underside_ft=4
    )
    beam = Feature(
        feature_id="beam",
        kind="beam",
        squares=((2, 0), (2, 1), (2, 2)),
        blocks_step=True,
        bottom_ft=6,
        top_ft=30,
    )
    snap = _room(you_at=(2, 1), door="open").model_copy(
        update={"levels": (stage,), "features": (beam,), "vwalls": ("        ",) * 3}
    )
    up = settle_heights(snap, YOU, [HeightReport(who="You", height_ft=10)], revision=0)
    assert up is not None
    # Nowhere in the room is there the space, so they stay where they are.
    with pytest.raises(UpdateRefused):
        apply_all(snap, [up], current_revision=0, seed=1)


def test_a_height_in_the_place_they_left_is_not_theirs_in_the_next(
    db: tuple[Session, BranchingSceneService],
) -> None:
    session, _ = db
    _begin(session, _room(you_at=(0, 2)))
    recorder = NarrationRecorder(
        lambda _sid: PartyMember(ref=party_ref(STORY), label="You"), clock=lambda: NOW
    )
    old = HeightReport(who="You", height_ft=20, place="the cellar")
    seen = CreatureReport(name="You", room="hall", height_ft=15, place="the cellar")
    new = HeightReport(who="You", height_ft=5, place="the tower")
    enter = EnterPlace(place="the tower", room="belfry")
    for told, rises in (([old, seen, enter], []), ([old, enter, new], [new])):
        out = recorder.record(
            session, STORY, told, turn_id=None, branching=True, moving=True
        )
        assert out.rises == rises
