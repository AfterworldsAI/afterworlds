"""Sun and shade the story established, square by square (#211; design note
``docs/architecture/mapper-sun-and-shade.md``)."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import TypeAdapter, ValidationError

from afterworlds.mapper.models import (
    Area,
    MarkExplored,
    SetSun,
    Snapshot,
    SpatialUpdate,
    blank_snapshot,
)
from afterworlds.mapper.narration import PartyMember, translate
from afterworlds.mapper.updates import UpdateRefused, apply_all, content_hash
from afterworlds.mapper.views import player_snapshot, sun_text, text_view
from afterworlds.models.spatial_narration import SpatialReport

SEED = 42
_REPORTS = TypeAdapter(list[SpatialReport])
_UPDATE = TypeAdapter(SpatialUpdate)


def _apply(snap: Snapshot, *updates: SpatialUpdate) -> Snapshot:
    return apply_all(snap, list(updates), current_revision=0, seed=SEED)


def _sun(squares: list[tuple[int, int]], exposure: str) -> SpatialUpdate:
    return _UPDATE.validate_python(
        {
            "op": "set_sun",
            "base_revision": 0,
            "squares": squares,
            "exposure": exposure,
        }
    )


def _floor(width: int, height: int) -> Snapshot:
    snap = blank_snapshot(width, height)
    return snap.model_copy(
        update={"terrain": tuple("." * width for _ in range(height))}
    )


# -- the record ---------------------------------------------------------------


def test_a_map_without_sun_keeps_its_exact_record_and_hash() -> None:
    snap = _floor(3, 2)
    dumped = snap.model_dump(mode="json")
    assert "sun" not in dumped
    # The hash is the one a map stored before sun and shade existed.
    assert content_hash(Snapshot.model_validate(dumped)) == content_hash(snap)


def test_marks_replace_square_by_square_and_clearing_all_leaves_no_rows() -> None:
    snap = _apply(_floor(4, 2), _sun([(0, 0), (1, 0), (0, 1)], "sunlit"))
    assert snap.sun == ("ss  ", "s   ")
    assert snap.sun_at((0, 0)) == "sunlit" and snap.sun_at((3, 1)) is None
    snap = _apply(snap, _sun([(1, 0), (3, 1)], "shade"))
    assert snap.sun == ("sh  ", "s  h")
    assert snap.sun_at((3, 1)) == "shade"
    assert "sun" in snap.model_dump(mode="json")
    cleared = _apply(snap, _sun([(0, 0), (1, 0), (0, 1), (3, 1)], "none"))
    assert cleared.sun == ()
    assert content_hash(cleared) == content_hash(_floor(4, 2))


def test_a_mark_off_the_map_is_refused() -> None:
    with pytest.raises(UpdateRefused):
        _apply(_floor(2, 2), _sun([(5, 5)], "shade"))


def test_a_mark_needs_squares() -> None:
    with pytest.raises(ValidationError):
        SetSun(base_revision=0, squares=(), exposure="shade")


def test_sun_rows_must_fit_the_map() -> None:
    good = _floor(2, 1)
    with pytest.raises(ValidationError):
        Snapshot.model_validate({**good.model_dump(mode="json"), "sun": ["s"]})
    with pytest.raises(ValidationError):
        Snapshot.model_validate({**good.model_dump(mode="json"), "sun": ["sx"]})
    with pytest.raises(ValidationError):
        Snapshot.model_validate({**good.model_dump(mode="json"), "sun": ["s", "s"]})


def test_a_growing_map_keeps_its_marks_in_place() -> None:
    snap = _apply(_floor(2, 1), _sun([(1, 0)], "shade"))
    grown = _apply(
        snap,
        _UPDATE.validate_python(
            {
                "op": "add_area",
                "base_revision": 0,
                "area_id": "yard",
                "label": "yard",
                "width": 4,
                "height": 3,
            }
        ),
    )
    assert grown.width >= 4 and grown.height >= 3
    assert grown.sun_at((1, 0)) == "shade"
    assert all(len(row) == grown.width for row in grown.sun)
    assert len(grown.sun) == grown.height


def test_a_map_without_marks_grows_without_sun_rows() -> None:
    grown = _apply(
        _floor(1, 1),
        _UPDATE.validate_python(
            {
                "op": "add_area",
                "base_revision": 0,
                "area_id": "yard",
                "label": "yard",
                "width": 3,
                "height": 3,
            }
        ),
    )
    assert grown.sun == ()


# -- what the party and the GameMaster see ----------------------------------


def test_the_party_sees_marks_only_on_squares_it_knows() -> None:
    snap = _apply(_floor(4, 1), _sun([(0, 0), (3, 0)], "shade"))
    snap = _apply(snap, MarkExplored(base_revision=0, squares=((0, 0),)))
    player = player_snapshot(snap, sees=frozenset())
    assert player.sun == ("h   ",)
    # Nothing known is marked: no sun rows at all.
    hidden = _apply(_floor(4, 1), _sun([(3, 0)], "shade"))
    assert player_snapshot(hidden, sees=frozenset()).sun == ()


def test_the_scene_text_lists_sun_and_shade_as_ranges() -> None:
    snap = _floor(6, 4)
    sunlit = [(c, r) for r in range(4) for c in range(4)]
    shade = [(c, r) for r in range(4) for c in (4, 5)]
    snap = _apply(snap, _sun(sunlit, "sunlit"), _sun(shade, "shade"))
    assert sun_text(snap) == "A1-D4 sunlit; E1-F4 shade"
    assert text_view(snap, label="Yard").splitlines()[-1] == (
        "Sun: A1-D4 sunlit; E1-F4 shade"
    )


def test_ragged_marks_read_as_several_ranges_and_single_squares() -> None:
    snap = _apply(_floor(3, 2), _sun([(0, 0), (1, 0), (0, 1), (2, 1)], "shade"))
    assert sun_text(snap) == "A1-B1, A2, C2 shade"


def test_no_marks_no_sun_line() -> None:
    assert "Sun:" not in text_view(_floor(3, 3), label="Cellar")


# -- from the story -----------------------------------------------------------

YARD: list[dict[str, Any]] = [
    {"kind": "enter", "place": "the Old Mill", "room": "yard"},
    {"kind": "room", "name": "yard", "outdoors": True, "width_ft": 30, "length_ft": 20},
]


def _yard(*more: dict[str, Any]) -> Any:
    return translate(
        blank_snapshot(1, 1),
        _REPORTS.validate_python([*YARD, *more]),
        revision=0,
        seed=SEED,
        party=PartyMember(ref="character:kael-sheet", label="Kael"),
    )


def _yard_area(snap: Snapshot) -> Area:
    area = snap.area("yard")
    assert area is not None
    return area


def test_the_story_marks_a_whole_room() -> None:
    out = _yard({"kind": "sun", "room": "yard", "exposure": "sunlit"})
    assert out.refused == []
    area = _yard_area(out.snapshot)
    assert all(out.snapshot.sun_at(s) == "sunlit" for s in area.squares())
    assert any(isinstance(u, SetSun) for u in out.updates)


@pytest.mark.parametrize("part", ["north", "south", "east", "west"])
def test_the_story_marks_one_half(part: str) -> None:
    out = _yard({"kind": "sun", "room": "yard", "exposure": "shade", "part": part})
    assert out.refused == []
    snap = out.snapshot
    c0, r0, w, h = _yard_area(snap).bounds
    marked = {s for s in _yard_area(snap).squares() if snap.sun_at(s) == "shade"}
    rows = {r for _, r in marked}
    cols = {c for c, _ in marked}
    expected = {
        "north": (set(range(c0, c0 + w)), set(range(r0, r0 + h // 2))),
        "south": (set(range(c0, c0 + w)), set(range(r0 + h - h // 2, r0 + h))),
        "west": (set(range(c0, c0 + w // 2)), set(range(r0, r0 + h))),
        "east": (set(range(c0 + w - w // 2, c0 + w)), set(range(r0, r0 + h))),
    }[part]
    assert (cols, rows) == expected
    assert len(marked) == len(expected[0]) * len(expected[1])


def test_a_later_report_clears_what_the_story_ended() -> None:
    first = _yard({"kind": "sun", "room": "yard", "exposure": "sunlit"})
    later = translate(
        first.snapshot,
        _REPORTS.validate_python([{"kind": "sun", "room": "yard", "exposure": "none"}]),
        revision=1,
        seed=SEED,
    )
    assert later.refused == []
    assert later.snapshot.sun == ()


def test_sun_in_a_room_the_map_does_not_have_is_dropped_with_its_reason() -> None:
    out = _yard({"kind": "sun", "room": "orchard", "exposure": "shade"})
    assert any("orchard" in reason for reason in out.refused)
    assert out.snapshot.sun == ()


def test_a_one_square_room_has_no_half() -> None:
    snap = blank_snapshot(1, 1).model_copy(
        update={
            "areas": (
                Area(
                    area_id="nook",
                    label="nook",
                    level="coarse",
                    bounds=(0, 0, 1, 1),
                ),
            )
        }
    )
    out = translate(
        snap,
        _REPORTS.validate_python(
            [{"kind": "sun", "room": "nook", "exposure": "shade", "part": "north"}]
        ),
        revision=0,
        seed=SEED,
    )
    assert out.refused and "nook" in out.refused[0]
