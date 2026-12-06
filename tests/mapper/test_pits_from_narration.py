"""Pits the story names, recorded the same way in any mode (issue #211 M4)."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import TypeAdapter, ValidationError

from afterworlds.mapper.models import (
    AddPit,
    Pit,
    RefineArea,
    Snapshot,
    blank_snapshot,
    token_squares,
)
from afterworlds.mapper.narration import PartyMember, translate
from afterworlds.mapper.refine import _pit_shape, refine_attempts
from afterworlds.mapper.updates import UpdateRefused, apply, apply_all
from afterworlds.mapper.views import player_snapshot, text_view
from afterworlds.models.spatial_narration import SpatialReport

SEED = 42
KAEL = PartyMember(ref="character:kael-sheet", label="Kael")
_REPORTS = TypeAdapter(list[SpatialReport])

CAVE: list[dict[str, Any]] = [
    {"kind": "enter", "place": "the Sunken Cave", "room": "cave mouth"},
    {"kind": "room", "name": "cave mouth", "size": "large", "natural": True},
    {"kind": "pit", "name": "sinkhole", "room": "cave mouth"},
]


def _translate(
    raw: list[dict[str, Any]], snap: Snapshot | None = None, revision: int = 0
) -> Any:
    return translate(
        snap or blank_snapshot(1, 1),
        _REPORTS.validate_python(raw),
        revision=revision,
        seed=SEED,
        party=KAEL,
    )


def _refined(
    snap: Snapshot, area: str, revision: int, *, seeded: bool = True
) -> Snapshot:
    refined, _, reasons = refine_attempts(
        snap,
        RefineArea(base_revision=revision, area=area, seed_placements=seeded),
        seed=SEED,
    )
    assert refined is not None, reasons
    return refined


def test_a_pit_of_no_stated_size_is_ten_feet_across_and_deep() -> None:
    out = _translate(CAVE)
    assert out.refused == []
    pit = out.snapshot.pits[0]
    assert (pit.pit_id, pit.label, pit.area_id) == (
        "sinkhole",
        "sinkhole",
        "cave-mouth",
    )
    assert (pit.width_ft, pit.depth_ft, pit.squares) == (10, 10, ())
    # The party knows of it at the story's precision.
    text = text_view(player_snapshot(out.snapshot), label="the Sunken Cave")
    assert "pit sinkhole (sinkhole) in cave-mouth, 10 ft across, 10 ft deep" in text
    # Told of again, it is the same pit.
    again = _translate(CAVE[2:], out.snapshot, revision=1)
    assert again.updates == [] and len(again.snapshot.pits) == 1


def test_laying_out_the_room_digs_the_pit_inside_it() -> None:
    snap = _refined(_translate(CAVE).snapshot, "cave-mouth", 0)
    room = snap.area("cave-mouth")
    assert room is not None
    pit = snap.pits[0]
    assert len(pit.squares) == 4
    c0, r0, w, h = room.bounds
    for c, r in pit.squares:
        # Clear of the walls by a square, and marked on the floor.
        assert c0 < c < c0 + w - 1 and r0 < r < r0 + h - 1
        assert snap.char((c, r)) == "_"
    kael = snap.token("kael")
    assert kael is not None and kael.square not in pit.squares
    # Laying out a room digs its pits even when nothing else is seeded.
    plain = _refined(_translate(CAVE[1:]).snapshot, "cave-mouth", 0, seeded=False)
    assert plain.pits[0].squares
    # The same seed digs the same squares.
    assert _refined(_translate(CAVE).snapshot, "cave-mouth", 0) == snap


def test_a_pit_told_of_after_the_room_is_drawn_is_dug_on_the_grid() -> None:
    drawn = _refined(_translate(CAVE[:2]).snapshot, "cave-mouth", 0)
    report = {"kind": "pit", "name": "shaft", "room": "cave mouth", "width_ft": 15}
    report["depth_ft"] = 40
    out = _translate([report], drawn, revision=1)
    assert out.refused == []
    shaft = next(p for p in out.snapshot.pits if p.pit_id == "shaft")
    assert len(shaft.squares) == 9 and shaft.depth_ft == 40
    assert all(out.snapshot.char(s) == "_" for s in shaft.squares)
    assert all(drawn.char(s) != "_" for s in shaft.squares)
    # Replayed from its updates, it is the same map.
    assert apply_all(drawn, out.updates, current_revision=1, seed=SEED) == out.snapshot
    # Known squares show it as any pit.
    assert "pit shaft at " in text_view(
        player_snapshot(out.snapshot), label="the Sunken Cave"
    )


def test_terrain_the_layout_states_keeps_the_dug_pit_open() -> None:
    raw = [
        {"kind": "room", "name": "hall", "width_ft": 40, "length_ft": 40},
        {"kind": "pit", "name": "well", "room": "hall"},
    ]
    snap = _translate(raw).snapshot
    hall = snap.area("hall")
    assert hall is not None
    _, _, w, h = hall.bounds
    floor = tuple("." * w for _ in range(h))
    refined, _, reasons = refine_attempts(
        snap, RefineArea(base_revision=0, area="hall", terrain=floor), seed=SEED
    )
    assert refined is not None, reasons
    well = refined.pits[0]
    assert len(well.squares) == 4
    assert all(refined.char(sq) == "_" for sq in well.squares)


def test_a_creature_or_a_thing_near_a_pit_stands_at_its_rim() -> None:
    raw = [
        {"kind": "room", "name": "hall", "width_ft": 40, "length_ft": 40},
        {"kind": "pit", "name": "well", "room": "hall"},
        {"kind": "creature", "name": "goblin", "room": "hall", "near": "well"},
        {"kind": "thing", "name": "bucket", "room": "hall", "beside": "well"},
    ]
    out = _translate(raw)
    assert out.refused == []
    rels = {(r.subject, r.relation, r.object) for r in out.snapshot.coarse.relations}
    assert ("bucket", "beside", "well") in rels
    snap = _refined(out.snapshot, "hall", 0)
    well = set(snap.pits[0].squares)

    def at_rim(sq: tuple[int, int]) -> bool:
        return sq not in well and any(
            max(abs(sq[0] - c), abs(sq[1] - r)) <= 1 for c, r in well
        )

    goblin = snap.token("goblin")
    assert goblin is not None and goblin.square is not None
    assert at_rim(goblin.square)
    bucket = snap.feature("bucket")
    assert bucket is not None and len(bucket.squares) == 1
    assert at_rim(bucket.squares[0])


def test_a_pit_told_of_later_is_never_dug_under_a_ledge_or_a_thing() -> None:
    raw = [
        {"kind": "room", "name": "hall", "width_ft": 40, "length_ft": 40},
        {"kind": "ledge", "name": "balcony", "room": "hall", "wall": "north"},
        {"kind": "thing", "name": "chest", "room": "hall"},
    ]
    raw[1]["height_ft"] = 10
    drawn = _refined(_translate(raw).snapshot, "hall", 0)
    balcony = drawn.levels[0]
    assert balcony.squares
    chest = drawn.feature("chest")
    assert chest is not None and chest.squares
    kept = set(balcony.squares) | set(chest.squares)
    for i in range(8):
        report = {"kind": "pit", "name": f"pit{i}", "room": "hall", "width_ft": 15}
        out = _translate([report], drawn, revision=1)
        assert out.refused == []
        pit = next(p for p in out.snapshot.pits if p.pit_id == f"pit{i}")
        assert len(pit.squares) == 9 and not kept & set(pit.squares)
    # Nor may a pit update open one there.
    on = next(iter(balcony.squares))
    with pytest.raises(UpdateRefused, match="can't open under"):
        apply(
            drawn,
            AddPit(base_revision=1, pit=Pit(pit_id="p", depth_ft=10, squares=(on,))),
            current_revision=1,
            seed=SEED,
        )


def test_a_narrated_pit_is_never_dug_on_squares_the_layout_states() -> None:
    raw = [
        {"kind": "room", "name": "hall", "width_ft": 40, "length_ft": 40},
        {"kind": "pit", "name": "well", "room": "hall"},
    ]
    snap = _translate(raw).snapshot
    hall = snap.area("hall")
    assert hall is not None
    c0, r0, w, h = hall.bounds
    inner = [
        (c, r) for r in range(r0 + 1, r0 + h - 1) for c in range(c0 + 1, c0 + w - 1)
    ]
    for sq in inner:
        shaft = Pit(pit_id="shaft", depth_ft=50, squares=(sq,))
        refined, _, reasons = refine_attempts(
            snap, RefineArea(base_revision=0, area="hall", pits=(shaft,)), seed=SEED
        )
        assert refined is not None, reasons
        well = next(p for p in refined.pits if p.pit_id == "well")
        assert sq not in well.squares
        hole = refined.pit_at(sq)
        assert hole is not None and hole.depth_ft == 50


def test_a_room_too_small_for_its_pit_stays_coarse() -> None:
    raw = [
        {"kind": "room", "name": "closet", "width_ft": 10, "length_ft": 10},
        {"kind": "pit", "name": "well", "room": "closet", "width_ft": 30},
    ]
    snap = _translate(raw).snapshot
    refined, _, reasons = refine_attempts(
        snap, RefineArea(base_revision=0, area="closet"), seed=SEED
    )
    assert refined is None
    assert all("well has no room in closet" in r for r in reasons)


def test_outdoors_a_wide_pit_is_a_rough_circle_and_indoors_a_square() -> None:
    assert len(_pit_shape(10, indoors=False)) == 4
    assert len(_pit_shape(20, indoors=True)) == 16
    circle = set(_pit_shape(20, indoors=False))
    assert (0, 0) not in circle and (1, 1) in circle and len(circle) == 12


def test_the_pit_update_checks_its_place() -> None:
    snap = _translate(CAVE[:2]).snapshot
    with pytest.raises(ValidationError, match="names the area"):
        Pit(pit_id="p", depth_ft=10)
    with pytest.raises(UpdateRefused, match="no area"):
        apply(
            snap,
            AddPit(base_revision=0, pit=Pit(pit_id="p", depth_ft=10, area_id="x")),
            current_revision=0,
            seed=SEED,
        )
    with pytest.raises(UpdateRefused, match="already exists"):
        apply(
            snap,
            AddPit(
                base_revision=0,
                pit=Pit(pit_id="cave-mouth", depth_ft=10, area_id="cave-mouth"),
            ),
            current_revision=0,
            seed=SEED,
        )
    drawn = _refined(snap, "cave-mouth", 0)
    kael = drawn.token("kael")
    assert kael is not None and kael.square is not None
    room = drawn.area("cave-mouth")
    assert room is not None
    c0, r0, w, _ = room.bounds
    for pit, why in (
        (Pit(pit_id="p", depth_ft=10, area_id="cave-mouth"), "already has squares"),
        (
            Pit(pit_id="p", depth_ft=10, area_id="cave-mouth", squares=((c0 + w, r0),)),
            "isn't in",
        ),
        (Pit(pit_id="p", depth_ft=10, squares=(kael.square,)), "stands at"),
    ):
        with pytest.raises(UpdateRefused, match=why):
            apply(
                drawn,
                AddPit(base_revision=1, pit=pit),
                current_revision=1,
                seed=SEED,
            )
    # A square already open as a pit takes no second one.
    free = next(
        sq
        for sq in room.squares()
        if drawn.char(sq) == "." and sq not in token_squares(kael)
    )
    dug = apply(
        drawn,
        AddPit(base_revision=1, pit=Pit(pit_id="p", depth_ft=10, squares=(free,))),
        current_revision=1,
        seed=SEED,
    )
    assert dug.char(free) == "_"
    with pytest.raises(UpdateRefused, match="can't open"):
        apply(
            dug,
            AddPit(base_revision=1, pit=Pit(pit_id="q", depth_ft=5, squares=(free,))),
            current_revision=1,
            seed=SEED,
        )
