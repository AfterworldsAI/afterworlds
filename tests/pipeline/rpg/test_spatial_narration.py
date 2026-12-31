"""Recording places from narration on the story's records (issue #211 M3)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import pytest
from pydantic import TypeAdapter
from sqlalchemy.orm import Session

import afterworlds.persistence.orm.node  # noqa: F401
import afterworlds.persistence.orm.spatial  # noqa: F401
import afterworlds.persistence.orm.story  # noqa: F401
from afterworlds.mapper import store
from afterworlds.mapper.narration import PartyMember, place_seed
from afterworlds.models.enums import StoryMode
from afterworlds.models.spatial_narration import PlannedHeights, SpatialReport
from afterworlds.models.story import Story
from afterworlds.persistence.crud.story import create_story
from afterworlds.persistence.database import create_engine, create_session_factory
from afterworlds.persistence.orm.base import Base
from afterworlds.pipeline.rpg.spatial_narration import NarrationRecorder

NOW = datetime(2026, 12, 6, tzinfo=UTC)
KAEL = PartyMember(ref="character:kael-sheet", label="Kael")
_REPORTS = TypeAdapter(list[SpatialReport])


@pytest.fixture()
def session() -> Iterator[Session]:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    sess = create_session_factory(engine)()
    try:
        yield sess
    finally:
        sess.close()
        engine.dispose()


def _story(session: Session) -> UUID:
    story = Story(title="mill", mode=StoryMode.RPG, created_at=NOW, updated_at=NOW)
    create_story(session, story)
    return story.story_id


def _recorder(party: PartyMember | None = KAEL) -> NarrationRecorder:
    return NarrationRecorder(lambda _sid: party, clock=lambda: NOW)


def _r(*raw: dict[str, Any]) -> list[SpatialReport]:
    return _REPORTS.validate_python(list(raw))


def _active(session: Session, story_id: UUID) -> tuple[Any, Any]:
    scene = store.active_scene(session, story_id)
    assert scene is not None
    return scene


def test_entering_a_new_place_starts_its_record(session: Session) -> None:
    story_id = _story(session)
    done = _recorder().record(
        session,
        story_id,
        _r(
            {"kind": "enter", "place": "The Old Mill", "room": "mill floor"},
            {"kind": "door", "name": "front door", "room": "mill floor"},
        ),
        turn_id=None,
    )
    assert done.refused == [] and done.active_place == "old-mill"
    record, revision = _active(session, story_id)
    assert record.place_key == "old-mill" and record.label == "The Old Mill"
    assert record.seed == place_seed(str(story_id), "old-mill")
    assert revision.revision == 1 and len(done.staged) == 1
    kael = revision.snapshot.token_by_ref(KAEL.ref)
    assert kael is not None and kael.side == "party"
    assert revision.snapshot.feature("front-door") is not None


def test_nothing_reported_records_nothing(session: Session) -> None:
    story_id = _story(session)
    done = _recorder().record(session, story_id, [], turn_id=None)
    assert done.staged == [] and store.active_scene(session, story_id) is None


def test_a_report_before_any_place_is_dropped(session: Session) -> None:
    story_id = _story(session)
    done = _recorder().record(
        session,
        story_id,
        _r({"kind": "thing", "name": "crate", "room": "hold"}),
        turn_id=None,
    )
    assert done.staged == [] and len(done.refused) == 1
    assert "hasn't placed the party" in done.refused[0]


def test_leaving_and_returning_finds_the_place_as_left(session: Session) -> None:
    story_id = _story(session)
    rec = _recorder()
    rec.record(
        session,
        story_id,
        _r(
            {"kind": "enter", "place": "the Old Mill", "room": "mill floor"},
            {
                "kind": "door",
                "name": "front door",
                "room": "mill floor",
                "state": "open",
            },
        ),
        turn_id=None,
    )
    mill_before = _active(session, story_id)[1].snapshot
    rec.record(
        session,
        story_id,
        _r(
            {"kind": "enter", "place": "the village", "room": "square"},
            # Told while away: the storm tore the mill's door off.
            {
                "kind": "state",
                "place": "the Old Mill",
                "thing": "front door",
                "state": "broken",
            },
            # A place heard of but never visited gets its own record.
            {"kind": "room", "place": "the Crypt", "name": "nave"},
        ),
        turn_id=None,
    )
    record, revision = _active(session, story_id)
    assert record.place_key == "village"
    crypt = store.place_record(session, story_id=story_id, place_key="crypt")
    assert crypt is not None and crypt[0].status == "archived"
    assert crypt[1].snapshot.area("nave") is not None
    # The village has the party; the crypt doesn't.
    assert revision.snapshot.token_by_ref(KAEL.ref) is not None
    assert crypt[1].snapshot.token_by_ref(KAEL.ref) is None

    back = rec.record(
        session,
        story_id,
        _r({"kind": "enter", "place": "The Old Mill"}),
        turn_id=None,
    )
    assert back.staged == []  # the party is already on its record
    record, revision = _active(session, story_id)
    assert record.place_key == "old-mill"
    after = revision.snapshot
    door = after.feature("front-door")
    assert door is not None and door.state == "broken"
    assert after.areas == mill_before.areas
    assert after.tokens == mill_before.tokens


def test_play_waiting_on_a_roll_keeps_the_party_in_place(session: Session) -> None:
    story_id = _story(session)
    rec = _recorder()
    rec.record(
        session,
        story_id,
        _r({"kind": "enter", "place": "the Old Mill", "room": "mill floor"}),
        turn_id=None,
    )
    done = rec.record(
        session,
        story_id,
        _r(
            {"kind": "enter", "place": "the village"},
            {"kind": "thing", "name": "barrel", "room": "mill floor"},
            # Re-entering the place it is in is no move at all.
            {"kind": "enter", "place": "old mill"},
        ),
        turn_id=None,
        hold_place=True,
    )
    assert len(done.refused) == 1 and "waits on a roll" in done.refused[0]
    record, revision = _active(session, story_id)
    assert record.place_key == "old-mill"
    assert revision.snapshot.feature("barrel") is not None
    assert store.place_record(session, story_id=story_id, place_key="village") is None


def test_no_party_character_records_the_place_without_a_token(session: Session) -> None:
    story_id = _story(session)
    _recorder(None).record(
        session,
        story_id,
        _r({"kind": "enter", "place": "the Old Mill", "room": "mill floor"}),
        turn_id=None,
    )
    _, revision = _active(session, story_id)
    assert revision.snapshot.tokens == ()
    assert revision.snapshot.area("mill-floor") is not None


def test_begin_scene_archived_keeps_the_active_scene(session: Session) -> None:
    from afterworlds.mapper.models import blank_snapshot

    story_id = _story(session)
    store.begin_scene(
        session,
        story_id=story_id,
        place_key="here",
        label="here",
        snapshot=blank_snapshot(1, 1),
        seed=1,
        now=NOW,
    )
    elsewhere = store.begin_scene(
        session,
        story_id=story_id,
        place_key="there",
        label="there",
        snapshot=blank_snapshot(1, 1),
        seed=2,
        now=NOW,
        activate=False,
    )
    assert elsewhere.status == "archived"
    again = store.begin_scene(
        session,
        story_id=story_id,
        place_key="there",
        label="there",
        snapshot=blank_snapshot(2, 2),
        seed=3,
        now=NOW,
        activate=False,
    )
    assert again.map_id == elsewhere.map_id and again.seed == 2
    assert _active(session, story_id)[0].place_key == "here"


def test_reports_before_the_enter_belong_to_the_place_entered(session: Session) -> None:
    story_id = _story(session)
    done = _recorder().record(
        session,
        story_id,
        _r(
            # The enter comes last; the room and torch are still the Mill's.
            {"kind": "room", "name": "Hall"},
            {"kind": "thing", "name": "torch", "room": "Hall", "what": "light_source"},
            {"kind": "enter", "place": "Mill", "room": "Hall"},
        ),
        turn_id=None,
    )
    assert done.refused == [] and done.active_place == "mill"
    record, revision = _active(session, story_id)
    assert record.place_key == "mill"
    assert revision.snapshot.area("hall") is not None
    assert revision.snapshot.feature("torch") is not None


def test_places_named_in_another_script_keep_their_own_maps(session: Session) -> None:
    story_id = _story(session)
    rec = _recorder()
    rec.record(session, story_id, _r({"kind": "enter", "place": "城"}), turn_id=None)
    done = rec.record(
        session, story_id, _r({"kind": "enter", "place": "洞窟"}), turn_id=None
    )
    assert done.active_place == "洞窟"
    assert store.place_record(session, story_id=story_id, place_key="城") is not None
    assert store.place_record(session, story_id=story_id, place_key="洞窟") is not None


@pytest.mark.parametrize("branching", [False, True])
def test_sun_and_shade_the_story_tells_of_are_kept_with_the_place(
    session: Session, branching: bool
) -> None:
    """The story's shade is stored with the place and reloads intact, in both
    modes (mapper-sun-and-shade doc)."""
    story_id = _story(session)
    done = _recorder().record(
        session,
        story_id,
        _r(
            {"kind": "enter", "place": "The Old Mill", "room": "yard"},
            {"kind": "room", "name": "yard", "outdoors": True},
            {"kind": "sun", "room": "yard", "exposure": "shade", "part": "west"},
        ),
        turn_id=None,
        branching=branching,
    )
    assert done.refused == []
    session.flush()
    session.expire_all()
    _, revision = _active(session, story_id)
    yard = revision.snapshot.area("yard")
    assert yard is not None
    c0, r0, w, h = yard.bounds
    assert revision.snapshot.sun_at((c0, r0)) == "shade"
    assert revision.snapshot.sun_at((c0 + w - 1, r0)) is None


def test_the_planners_heights_reach_the_place_the_party_is_in(session: Session) -> None:
    story_id = _story(session)
    planned = [
        PlannedHeights(name="mill floor", ceiling_ft=25),
        PlannedHeights(name="nave", ceiling_ft=60),
    ]
    arrive = _r(
        {"kind": "enter", "place": "The Old Mill", "room": "mill floor"},
        {"kind": "room", "place": "the Crypt", "name": "nave"},
    )
    _recorder().record(session, story_id, arrive, turn_id=None, planned=planned)
    floor = _active(session, story_id)[1].snapshot.area("mill-floor")
    assert floor.ceiling_ft == 25
    crypt = store.place_record(session, story_id=story_id, place_key="crypt")
    assert crypt is not None
    nave = crypt[1].snapshot.area("nave")
    assert nave is not None
    assert nave.ceiling_ft is None


def test_the_planners_heights_settle_a_room_told_of_before(session: Session) -> None:
    story_id = _story(session)
    enter = _r({"kind": "enter", "place": "The Old Mill", "room": "mill floor"})
    _recorder().record(session, story_id, enter, turn_id=None)
    planned = [PlannedHeights(name="mill floor", ceiling_ft=25)]
    first = _recorder().record(session, story_id, [], turn_id=None, planned=planned)
    again = _recorder().record(session, story_id, [], turn_id=None, planned=planned)
    assert (len(first.staged), len(again.staged)) == (1, 0)
    assert _active(session, story_id)[1].snapshot.area("mill-floor").ceiling_ft == 25


def test_planned_heights_before_any_place_record_nothing(session: Session) -> None:
    story_id = _story(session)
    planned = [PlannedHeights(name="mill floor", ceiling_ft=25)]
    done = _recorder().record(session, story_id, [], turn_id=None, planned=planned)
    assert done.staged == []
    assert store.active_scene(session, story_id) is None


def test_only_a_judged_story_lifts_the_party_by_narration(session: Session) -> None:
    for judged in (False, True):
        story_id = _story(session)
        done = _recorder().record(
            session,
            story_id,
            _r(
                {"kind": "enter", "place": "The Old Mill", "room": "mill floor"},
                {"kind": "height", "who": "Kael", "height_ft": 10},
            ),
            turn_id=None,
            branching=judged,
        )
        assert bool(done.refused) is not judged
