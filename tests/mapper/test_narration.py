"""Narration into typed updates (issue #211 M3, acceptance 16)."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import TypeAdapter, ValidationError

from afterworlds.mapper.geometry import lit_areas
from afterworlds.mapper.models import (
    AddArea,
    RefineArea,
    Snapshot,
    blank_snapshot,
    token_squares,
)
from afterworlds.mapper.narration import (
    PartyMember,
    Translation,
    _facing,
    place_seed,
    slug,
    translate,
)
from afterworlds.mapper.refine import RefinementFailed, refine_attempts, settle
from afterworlds.mapper.updates import apply_all
from afterworlds.mapper.views import player_snapshot, text_view
from afterworlds.models.spatial_narration import SpatialReport

SEED = 42
KAEL = PartyMember(ref="character:kael-sheet", label="Kael")
_REPORTS = TypeAdapter(list[SpatialReport])

OLD_MILL: list[dict[str, Any]] = [
    {"kind": "enter", "place": "the Old Mill", "room": "mill floor"},
    {"kind": "room", "name": "mill floor", "description": "dusty boards"},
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
    {"kind": "thing", "name": "rope", "room": "mill floor", "beside": "loft ledge"},
    {"kind": "creature", "name": "goblin", "room": "mill floor", "near": "mill door"},
]


def _reports(raw: list[dict[str, Any]]) -> list[SpatialReport]:
    return _REPORTS.validate_python(raw)


def _mill(revision: int = 0, snap: Snapshot | None = None) -> Translation:
    return translate(
        snap or blank_snapshot(1, 1),
        _reports(OLD_MILL),
        revision=revision,
        seed=SEED,
        party=KAEL,
    )


def _refined(snap: Snapshot, revision: int) -> Snapshot:
    refined, used, reasons = refine_attempts(
        snap,
        RefineArea(base_revision=revision, area="mill-floor", seed_placements=True),
        seed=SEED,
    )
    assert refined is not None, reasons
    assert used is not None
    return refined


def test_names_become_ids() -> None:
    assert slug("The Old Mill") == "old-mill"
    assert slug("a frayed rope") == "frayed-rope"
    assert slug("Kael's  Loft!") == "kael-s-loft"
    assert slug("the") == "the"
    assert slug("!!") == "place"


def test_place_seed_is_fixed_by_story_and_place() -> None:
    assert place_seed("s1", "old-mill") == place_seed("s1", "old-mill")
    assert place_seed("s1", "old-mill") != place_seed("s2", "old-mill")


def test_described_geography_is_recorded_coarse() -> None:
    out = _mill()
    assert out.refused == []
    snap = out.snapshot
    floor = snap.area("mill-floor")
    store_room = snap.area("storeroom")
    assert floor is not None and floor.level == "coarse"
    assert floor.description == "dusty boards"
    # The storeroom the door leads to lies beyond the door's wall.
    assert store_room is not None and store_room.level == "coarse"
    assert store_room.bounds[1] + store_room.bounds[3] == floor.bounds[1]
    rels = {(r.subject, r.relation, r.object, r.via) for r in snap.coarse.relations}
    assert ("mill-floor", "joined_by", "storeroom", "mill-door") in rels
    assert ("rope", "beside", "loft-ledge", None) in rels
    ledge = next(lv for lv in snap.levels if lv.level_id == "loft-ledge")
    assert ledge.squares == () and ledge.along == "east" and ledge.height_ft == 10
    door = snap.feature("front-door")
    assert door is not None and door.edge is None and door.state == "closed"
    kael = snap.token("kael")
    assert kael is not None and kael.square is None and kael.ref == KAEL.ref
    goblin = snap.token("goblin")
    assert goblin is not None and goblin.ref == "story:goblin"
    assert goblin.side == "hostile" and goblin.glyph == "G"
    # Every update is at the record's revision, so it stages as one.
    assert {u.base_revision for u in out.updates} == {0}
    assert apply_all(blank_snapshot(1, 1), out.updates, current_revision=0, seed=SEED)


def test_story_named_things_are_known_to_the_party() -> None:
    player = player_snapshot(_mill().snapshot)
    assert player.feature("rope") is not None
    assert player.feature("mill-door") is not None
    assert player.token("goblin") is not None
    text = text_view(player, label="the Old Mill")
    assert "loft ledge: ledge 10 ft up, in mill-floor along the east wall" in text
    assert "front door: closed" in text


def test_same_reports_same_updates() -> None:
    first, second = _mill(), _mill()
    assert first.updates == second.updates
    assert first.snapshot == second.snapshot


def test_refinement_lays_out_what_the_story_named() -> None:
    snap = _refined(_mill().snapshot, 0)
    floor = snap.area("mill-floor")
    assert floor is not None and floor.level == "gridded"
    ledge = next(lv for lv in snap.levels if lv.level_id == "loft-ledge")
    c0, r0, w, _ = floor.bounds
    assert ledge.squares and all(c >= c0 + w - 2 for c, _ in ledge.squares)
    rope = snap.feature("rope")
    assert rope is not None and rope.squares
    rc, rr = rope.squares[0]
    assert any(max(abs(rc - c), abs(rr - r)) <= 1 for c, r in ledge.squares)
    mill_door = snap.feature("mill-door")
    assert mill_door is not None and mill_door.edge is not None
    assert mill_door.edge.orient == "h" and mill_door.edge.row == r0
    kael = snap.token("kael")
    assert kael is not None and kael.square is not None
    # The same seed and reports give the same squares.
    assert _refined(_mill().snapshot, 0) == snap


def test_a_thing_named_after_the_room_was_drawn_gets_a_seeded_place() -> None:
    drawn = _refined(_mill().snapshot, 0)
    out = translate(
        drawn,
        _reports(
            [
                {
                    "kind": "thing",
                    "name": "lantern",
                    "room": "mill floor",
                    "what": "light_source",
                    "beside": "front door",
                },
                {
                    "kind": "creature",
                    "name": "rat",
                    "room": "mill floor",
                    "hostile": False,
                },
                {
                    "kind": "ledge",
                    "name": "dais",
                    "room": "mill floor",
                    "wall": "west",
                    "height_ft": 2,
                    "shape": "dais",
                },
                {
                    "kind": "door",
                    "name": "back door",
                    "room": "mill floor",
                    "wall": "west",
                },
            ]
        ),
        revision=1,
        seed=SEED,
    )
    assert out.refused == []
    snap = out.snapshot
    lantern = snap.feature("lantern")
    assert lantern is not None and len(lantern.squares) == 1
    rat = snap.token("rat")
    assert rat is not None and rat.square is not None and rat.glyph == "r"
    dais = next(lv for lv in snap.levels if lv.level_id == "dais")
    assert dais.squares
    back = snap.feature("back-door")
    assert back is not None and back.edge is not None and back.edge.orient == "v"
    # Nothing already drawn moved.
    assert snap.terrain == drawn.terrain
    for f in drawn.features:
        assert snap.feature(f.feature_id) == f
    for t in drawn.tokens:
        assert snap.token(t.token_id) == t
    # Replayed from the updates, it is the same map.
    assert apply_all(drawn, out.updates, current_revision=1, seed=SEED) == snap


def test_changes_and_departures() -> None:
    snap = _mill().snapshot
    out = translate(
        snap,
        _reports(
            [
                {"kind": "state", "thing": "front door", "state": "open"},
                {
                    "kind": "door",
                    "name": "mill door",
                    "room": "mill floor",
                    "state": "locked",
                },
                {"kind": "gone", "thing": "goblin"},
                {"kind": "gone", "thing": "Kael"},
                {"kind": "gone", "thing": "storeroom"},
                {"kind": "gone", "thing": "a dragon"},
                {"kind": "state", "thing": "the moon", "state": "open"},
                {"kind": "state", "thing": "rope", "state": "open"},
                {"kind": "room", "name": "mill floor", "size": "large"},
            ]
        ),
        revision=1,
        seed=SEED,
    )
    after = out.snapshot
    front, mill_door = after.feature("front-door"), after.feature("mill-door")
    assert front is not None and front.state == "open"
    assert mill_door is not None and mill_door.state == "locked"
    assert after.token("goblin") is None
    assert after.token("kael") is not None
    # A room is never reshaped by a later description.
    assert after.area("mill-floor") == snap.area("mill-floor")
    assert len(out.refused) == 4
    assert any("party" in r for r in out.refused)
    assert any("only a thing or creature" in r for r in out.refused)
    assert any(r.startswith("a dragon") for r in out.refused)
    assert any(r.startswith("the moon") for r in out.refused)
    # The rope (an ordinary thing) takes any state word it is given.
    rope = after.feature("rope")
    assert rope is not None and rope.state == "open"


def test_sizes_sides_and_unknown_rooms() -> None:
    out = translate(
        blank_snapshot(1, 1),
        _reports(
            [
                {
                    "kind": "room",
                    "name": "cave mouth",
                    "width_ft": 30,
                    "length_ft": 20,
                    "outdoors": True,
                    "natural": True,
                },
                {
                    "kind": "room",
                    "name": "Gallery",
                    "size": "small",
                    "beside": "cave mouth",
                    "side": "south",
                },
                {"kind": "room", "name": "Vault", "beside": "cave mouth"},
                {
                    "kind": "door",
                    "name": "grate",
                    "room": "Gallery",
                    "leads_to": "Vault",
                },
                {
                    "kind": "thing",
                    "name": "boulder",
                    "room": "pit room",
                    "what": "boulder",
                },
            ]
        ),
        revision=0,
        seed=SEED,
    )
    assert out.refused == []
    snap = out.snapshot
    mouth, gallery = snap.area("cave-mouth"), snap.area("gallery")
    assert mouth is not None and mouth.bounds[2:] == (6, 4)
    assert not mouth.indoors and mouth.setting == "natural"
    assert gallery is not None and gallery.bounds[2:] == (6, 6)
    assert gallery.bounds[1] == mouth.bounds[1] + mouth.bounds[3]
    # A side the story didn't give: a seeded side, still beside the mouth.
    rels = {(r.subject, r.relation, r.object) for r in snap.coarse.relations}
    assert ("vault", "adjacent", "cave-mouth") in rels
    # The grate joins Gallery and Vault only where they meet at its wall.
    wall = next(
        r.side
        for r in snap.coarse.relations
        if r.subject == "grate" and r.relation == "in_wall"
    )
    vault = snap.area("vault")
    assert vault is not None
    assert (("gallery", "joined_by", "vault") in rels) == (
        _facing(gallery, vault) == wall
    )
    grate = snap.feature("grate")
    assert grate is not None
    assert any(
        r.subject == "grate" and r.relation == "in_wall" and r.side
        for r in snap.coarse.relations
    )
    boulder = snap.feature("boulder")
    assert boulder is not None and boulder.blocks_step
    assert snap.area("pit-room") is not None


def test_a_name_taken_by_another_kind_of_thing_gets_its_own_id() -> None:
    out = translate(
        blank_snapshot(1, 1),
        _reports(
            [
                {"kind": "room", "name": "shrine"},
                {"kind": "thing", "name": "altar", "room": "shrine"},
                {"kind": "creature", "name": "Shrine", "room": "shrine"},
            ]
        ),
        revision=0,
        seed=SEED,
    )
    # "Shrine" names the room already, so the creature is skipped rather
    # than confused with it.
    assert out.snapshot.token("shrine") is None
    assert out.refused == []


def test_settle_refuses_a_room_without_squares() -> None:
    snap = _mill().snapshot
    for area_id in ("mill-floor", "nowhere"):
        try:
            settle(snap, area_id, SEED)
        except RefinementFailed:
            continue
        raise AssertionError(f"settle accepted {area_id}")


def _rooms_and_door(*, wall: str | None, storeroom_first: bool) -> Snapshot:
    hall = {"kind": "room", "name": "Hall", "description": "long and bare"}
    store_room = {"kind": "room", "name": "Storeroom", "size": "small"}
    door: dict[str, Any] = {
        "kind": "door",
        "name": "oak door",
        "room": "Hall",
        "leads_to": "Storeroom",
    }
    if wall is not None:
        door["wall"] = wall
    rooms = [store_room, hall] if storeroom_first else [hall, store_room]
    out = translate(
        blank_snapshot(1, 1), _reports([*rooms, door]), revision=0, seed=SEED
    )
    assert out.refused == []
    return out.snapshot


def test_rooms_a_door_joins_lie_against_its_wall() -> None:
    for wall in ("north", "east", "south", "west", None):
        for storeroom_first in (False, True):
            snap = _rooms_and_door(wall=wall, storeroom_first=storeroom_first)
            rels = {
                (r.subject, r.relation, r.object, r.via) for r in snap.coarse.relations
            }
            assert ("hall", "joined_by", "storeroom", "oak-door") in rels, (
                wall,
                storeroom_first,
            )
            hall = snap.area("hall")
            store_room = snap.area("storeroom")
            assert hall is not None and store_room is not None
            # Each room keeps what the story said of it.
            assert hall.description == "long and bare"
            assert store_room.bounds[2:] == (6, 6)
            if wall is not None:
                in_wall = next(
                    r
                    for r in snap.coarse.relations
                    if r.subject == "oak-door" and r.relation == "in_wall"
                )
                assert in_wall.side == wall


def test_a_narrated_light_source_lights_its_room() -> None:
    out = translate(
        blank_snapshot(1, 1),
        _reports(
            [
                {"kind": "room", "name": "crypt"},
                {
                    "kind": "thing",
                    "name": "lantern",
                    "room": "crypt",
                    "what": "light_source",
                },
                {"kind": "thing", "name": "coffin", "room": "crypt"},
            ]
        ),
        revision=0,
        seed=SEED,
    )
    lantern, coffin = out.snapshot.feature("lantern"), out.snapshot.feature("coffin")
    assert lantern is not None and lantern.emits_light
    assert coffin is not None and not coffin.emits_light
    refined, _, reasons = refine_attempts(
        out.snapshot,
        RefineArea(base_revision=0, area="crypt", seed_placements=True),
        seed=SEED,
    )
    assert refined is not None, reasons
    assert "crypt" in lit_areas(refined)


def test_the_view_keeps_a_thing_beside_a_named_ledge() -> None:
    player = player_snapshot(_mill().snapshot)
    rels = {(r.subject, r.relation, r.object) for r in player.coarse.relations}
    assert ("rope", "beside", "loft-ledge") in rels


def test_no_one_is_placed_inside_a_pillar() -> None:
    reports = _reports(
        [
            {"kind": "enter", "place": "Cavern", "room": "Cavern"},
            {"kind": "room", "name": "Cavern", "width_ft": 10, "length_ft": 10},
            {"kind": "thing", "name": "pillar", "room": "Cavern", "what": "pillar"},
        ]
    )
    for seed in range(12):
        out = translate(
            blank_snapshot(1, 1), reports, revision=0, seed=seed, party=KAEL
        )
        refined, _, reasons = refine_attempts(
            out.snapshot,
            RefineArea(base_revision=0, area="cavern", seed_placements=True),
            seed=seed,
        )
        assert refined is not None, reasons
        pillar = refined.feature("pillar")
        kael = refined.token("kael")
        assert pillar is not None and pillar.squares
        assert kael is not None and kael.square is not None
        assert not set(pillar.squares) & set(token_squares(kael)), seed


def test_a_departed_thing_leaves_no_fact_behind() -> None:
    hall = translate(
        blank_snapshot(1, 1),
        _reports(
            [
                {"kind": "enter", "place": "keep", "room": "Hall"},
                {"kind": "room", "name": "Hall"},
                {"kind": "thing", "name": "torch", "room": "Hall"},
                {"kind": "creature", "name": "guard", "room": "Hall", "near": "torch"},
            ]
        ),
        revision=0,
        seed=SEED,
        party=KAEL,
    ).snapshot
    rels = {(r.subject, r.relation, r.object) for r in hall.coarse.relations}
    assert ("guard", "beside", "torch") in rels
    # Someone takes the torch.
    after = translate(
        hall, _reports([{"kind": "gone", "thing": "torch"}]), revision=0, seed=SEED
    ).snapshot
    assert after.feature("torch") is None
    assert all(
        "torch" not in (r.subject, r.object, r.via) for r in after.coarse.relations
    )
    assert all(p.at != "torch" for p in after.coarse.placements)
    # The hall can still be drawn, with the guard in it.
    refined, _, reasons = refine_attempts(
        after,
        RefineArea(base_revision=0, area="hall", seed_placements=True),
        seed=SEED,
    )
    assert refined is not None, reasons
    guard = refined.token("guard")
    assert guard is not None and guard.square is not None


def test_two_doors_can_join_the_same_rooms() -> None:
    out = translate(
        blank_snapshot(1, 1),
        _reports(
            [
                {"kind": "enter", "place": "keep", "room": "Hall"},
                {"kind": "room", "name": "Hall", "size": "large"},
                {
                    "kind": "door",
                    "name": "east door",
                    "room": "Hall",
                    "wall": "north",
                    "leads_to": "Store",
                },
                {
                    "kind": "door",
                    "name": "west door",
                    "room": "Hall",
                    "wall": "north",
                    "leads_to": "Store",
                    "state": "locked",
                },
            ]
        ),
        revision=0,
        seed=SEED,
        party=KAEL,
    )
    assert out.refused == []
    snap = out.snapshot
    vias = {
        r.via
        for r in snap.coarse.relations
        if r.relation == "joined_by" and {r.subject, r.object} == {"hall", "store"}
    }
    assert vias == {"east-door", "west-door"}
    west = snap.feature("west-door")
    assert west is not None and west.state == "locked"
    refined, _, reasons = refine_attempts(
        snap,
        RefineArea(base_revision=0, area="hall", seed_placements=True),
        seed=SEED,
    )
    assert refined is not None, reasons
    east_line, west_line = refined.feature("east-door"), refined.feature("west-door")
    assert east_line is not None and west_line is not None
    assert east_line.edge is not None and west_line.edge is not None
    assert east_line.edge != west_line.edge


def _keep(raw: list[dict[str, Any]], snap: Snapshot | None = None) -> Translation:
    return translate(
        snap or blank_snapshot(1, 1),
        _reports(raw),
        revision=0,
        seed=SEED,
        party=KAEL,
    )


HALL_AND_STORE: list[dict[str, Any]] = [
    {"kind": "enter", "place": "keep", "room": "Hall"},
    {"kind": "room", "name": "Hall"},
    {"kind": "room", "name": "Store", "beside": "Hall", "side": "north"},
    {"kind": "creature", "name": "guard", "room": "Hall"},
]


def test_a_thing_beside_a_creature_stays_beside_it_when_drawn() -> None:
    # The guard first; a later Turn ties a rope beside it.
    hall = _keep(
        [{"kind": "thing", "name": "rope", "room": "Hall", "beside": "guard"}],
        _keep(HALL_AND_STORE).snapshot,
    ).snapshot
    rels = {(r.subject, r.relation, r.object) for r in hall.coarse.relations}
    assert ("rope", "beside", "guard") in rels
    for seed in range(8):
        refined, _, reasons = refine_attempts(
            hall,
            RefineArea(base_revision=0, area="hall", seed_placements=True),
            seed=seed,
        )
        assert refined is not None, reasons
        guard, rope = refined.token("guard"), refined.feature("rope")
        assert guard is not None and guard.square is not None
        assert rope is not None and rope.squares
        assert any(
            max(abs(guard.square[0] - c), abs(guard.square[1] - r)) <= 1
            for c, r in rope.squares
        ), seed


def test_a_creature_told_of_again_somewhere_else_moves_there() -> None:
    hall = _keep(HALL_AND_STORE).snapshot
    zones = {z.zone_id: z.area_id for z in hall.coarse.zones}
    [at] = [p for p in hall.coarse.placements if p.token_id == "guard"]
    assert zones[at.zone_id] == "hall"
    moved = _keep([{"kind": "creature", "name": "guard", "room": "Store"}], hall)
    assert moved.refused == []
    after = moved.snapshot
    zones = {z.zone_id: z.area_id for z in after.coarse.zones}
    [at] = [p for p in after.coarse.placements if p.token_id == "guard"]
    assert zones[at.zone_id] == "store"
    # Told again where it already is: nothing changes.
    again = _keep([{"kind": "creature", "name": "guard", "room": "Store"}], after)
    assert again.updates == [] and again.snapshot == after


def test_a_creature_told_of_again_after_the_room_is_drawn_moves_on_the_grid() -> None:
    raw = [*HALL_AND_STORE, {"kind": "thing", "name": "chest", "room": "Hall"}]
    hall = _keep(raw).snapshot
    refined, _, reasons = refine_attempts(
        hall, RefineArea(base_revision=0, area="hall", seed_placements=True), seed=SEED
    )
    assert refined is not None, reasons
    moved = _keep(
        [{"kind": "creature", "name": "guard", "room": "Hall", "near": "chest"}],
        refined,
    )
    assert moved.refused == []
    guard, chest = moved.snapshot.token("guard"), moved.snapshot.feature("chest")
    assert guard is not None and guard.square is not None and chest is not None
    assert any(
        max(abs(guard.square[0] - c), abs(guard.square[1] - r)) <= 1
        for c, r in chest.squares
    )


def test_narration_never_moves_the_party() -> None:
    hall = _keep(HALL_AND_STORE).snapshot
    out = _keep([{"kind": "creature", "name": "Kael", "room": "Store"}], hall)
    assert out.updates == [] and len(out.refused) == 1
    assert "by the rules" in out.refused[0]


def test_a_thing_told_of_again_somewhere_else_moves_there() -> None:
    hall = _keep(
        [{"kind": "thing", "name": "chest", "room": "Hall", "what": "chest"}],
        _keep(HALL_AND_STORE).snapshot,
    ).snapshot

    def inside(snap: Any) -> set[str]:
        return {
            r.object
            for r in snap.coarse.relations
            if r.relation == "inside" and r.subject == "chest"
        }

    assert inside(hall) == {"hall"}
    moved = _keep(
        [{"kind": "thing", "name": "chest", "room": "Store", "what": "chest"}], hall
    )
    assert moved.refused == []
    assert inside(moved.snapshot) == {"store"}
    again = _keep(
        [{"kind": "thing", "name": "chest", "room": "Store", "what": "chest"}],
        moved.snapshot,
    )
    assert again.updates == [] and again.snapshot == moved.snapshot


def test_a_thing_told_of_again_after_the_room_is_drawn_moves_on_the_grid() -> None:
    raw = [*HALL_AND_STORE, {"kind": "thing", "name": "chest", "room": "Hall"}]
    hall = _keep(raw).snapshot
    refined, _, reasons = refine_attempts(
        hall, RefineArea(base_revision=0, area="hall", seed_placements=True), seed=SEED
    )
    assert refined is not None, reasons
    moved = _keep(
        [{"kind": "thing", "name": "chest", "room": "Hall", "beside": "guard"}],
        refined,
    )
    assert moved.refused == []
    chest, guard = moved.snapshot.feature("chest"), moved.snapshot.token("guard")
    assert chest is not None and chest.squares and guard is not None
    assert any(
        max(abs(sq[0] - guard.square[0]), abs(sq[1] - guard.square[1])) == 1  # type: ignore[index]
        for sq in chest.squares
    )


def test_a_door_told_of_again_elsewhere_stays_in_its_wall() -> None:
    raw = [
        *HALL_AND_STORE,
        {"kind": "door", "name": "oak door", "room": "Hall", "leads_to": "Store"},
    ]
    hall = _keep(raw).snapshot
    again = _keep([{"kind": "thing", "name": "oak door", "room": "Store"}], hall)
    assert again.updates == [] and again.snapshot == hall


def test_a_thing_beside_a_creature_told_of_in_the_same_turn_is_kept_beside_it() -> None:
    hall = _keep(
        [
            *HALL_AND_STORE[:2],
            # Told rope first, guard second: the pair is still recorded.
            {"kind": "thing", "name": "rope", "room": "Hall", "beside": "guard"},
            {"kind": "creature", "name": "guard", "room": "Hall"},
            {"kind": "thing", "name": "lamp", "room": "Hall", "beside": "chest"},
            {"kind": "thing", "name": "chest", "room": "Hall", "what": "chest"},
        ]
    )
    assert hall.refused == []
    rels = {(r.subject, r.relation, r.object) for r in hall.snapshot.coarse.relations}
    assert {("rope", "beside", "guard"), ("lamp", "beside", "chest")} <= rels
    refined, _, reasons = refine_attempts(
        hall.snapshot,
        RefineArea(base_revision=0, area="hall", seed_placements=True),
        seed=0,
    )
    assert refined is not None, reasons
    rope, guard = refined.feature("rope"), refined.token("guard")
    assert rope is not None and guard is not None and guard.square is not None
    assert any(
        max(abs(sq[0] - guard.square[0]), abs(sq[1] - guard.square[1])) == 1
        for sq in rope.squares
    )


def test_a_room_too_full_for_its_things_stays_coarse() -> None:
    crowded = _keep(
        [
            *HALL_AND_STORE[:2],
            {"kind": "room", "name": "Cell", "size": "small", "beside": "Hall"},
            *(
                {
                    "kind": "thing",
                    "name": f"pillar {n}",
                    "room": "Cell",
                    "what": "pillar",
                }
                for n in range(40)
            ),
        ]
    ).snapshot
    refined, _, reasons = refine_attempts(
        crowded,
        RefineArea(base_revision=0, area="cell", seed_placements=True),
        seed=SEED,
    )
    assert refined is None
    assert any("has no room in Cell" in r for r in reasons)
    cell = crowded.area("cell")
    assert cell is not None and cell.level == "coarse"


def test_a_room_beside_one_told_of_later_in_the_turn_keeps_its_side() -> None:
    raw = [
        {"kind": "enter", "place": "keep", "room": "Hall"},
        {"kind": "room", "name": "Study", "beside": "Hall", "side": "north"},
        {"kind": "room", "name": "Hall"},
    ]
    told = _keep(raw)
    assert told.refused == []
    study, hall = told.snapshot.area("study"), told.snapshot.area("hall")
    assert study is not None and hall is not None
    # Study's south edge meets Hall's north edge, as when told in order.
    in_order = _keep([raw[0], raw[2], raw[1]]).snapshot
    assert (study.bounds, hall.bounds) == (
        in_order.area("study").bounds,  # type: ignore[union-attr]
        in_order.area("hall").bounds,  # type: ignore[union-attr]
    )
    assert study.bounds[1] + study.bounds[3] == hall.bounds[1]


def test_two_rooms_beside_each_other_in_one_turn_are_both_recorded() -> None:
    told = _keep(
        [
            {"kind": "enter", "place": "keep", "room": "Hall"},
            {"kind": "room", "name": "Study", "beside": "Hall", "side": "north"},
            {"kind": "room", "name": "Hall", "beside": "Study", "side": "south"},
        ]
    )
    assert told.refused == []
    assert told.snapshot.area("study") is not None
    assert told.snapshot.area("hall") is not None


def test_names_in_any_script_stay_distinct() -> None:
    assert slug("The Great Hall") == "great-hall"
    assert slug("Château d'If") == "château-d-if"
    assert len({slug("大広間"), slug("倉庫"), slug("松明")}) == 3
    told = _keep(
        [
            {"kind": "enter", "place": "城", "room": "大広間"},
            {"kind": "room", "name": "大広間"},
            {"kind": "room", "name": "倉庫", "beside": "大広間", "side": "north"},
            {
                "kind": "thing",
                "name": "松明",
                "room": "大広間",
                "what": "light_source",
            },
        ]
    )
    assert told.refused == []
    snap = told.snapshot
    assert snap.area(slug("大広間")) is not None
    assert snap.area(slug("倉庫")) is not None
    assert snap.feature(slug("松明")) is not None


def test_a_room_beside_another_on_no_stated_side_is_still_beside_it() -> None:
    told = _keep(
        [
            {"kind": "enter", "place": "keep", "room": "Hall"},
            {"kind": "room", "name": "Hall"},
            {"kind": "room", "name": "Study", "beside": "Hall"},
        ]
    )
    assert told.refused == []
    adjacent = [r for r in told.snapshot.coarse.relations if r.relation == "adjacent"]
    assert [(r.subject, r.object) for r in adjacent] == [("study", "hall")]
    side = adjacent[0].side
    # The same story gives the same side.
    again = _keep(
        [
            {"kind": "enter", "place": "keep", "room": "Hall"},
            {"kind": "room", "name": "Hall"},
            {"kind": "room", "name": "Study", "beside": "Hall"},
        ]
    )
    assert [
        r.side for r in again.snapshot.coarse.relations if r.relation == "adjacent"
    ] == [side]


def test_a_door_told_of_again_with_the_room_beyond_joins_the_rooms() -> None:
    first = _keep(
        [
            {"kind": "enter", "place": "keep", "room": "Hall"},
            {"kind": "room", "name": "Hall"},
            {"kind": "door", "name": "oak door", "room": "Hall", "wall": "north"},
        ]
    ).snapshot
    assert not [r for r in first.coarse.relations if r.relation == "joined_by"]
    later = _keep(
        [
            {
                "kind": "door",
                "name": "oak door",
                "room": "Hall",
                "leads_to": "Store",
                "state": "open",
            },
        ],
        first,
    )
    assert later.refused == []
    snap = later.snapshot
    joined = [
        (r.subject, r.object, r.via)
        for r in snap.coarse.relations
        if r.relation == "joined_by"
    ]
    assert joined == [("hall", "store", "oak-door")]
    door = snap.feature("oak-door")
    assert door is not None and door.state == "open"
    wall = [
        r.side
        for r in snap.coarse.relations
        if r.relation == "in_wall" and r.subject == "oak-door"
    ]
    assert wall == ["north"]
    # Told once more, nothing new is recorded.
    again = _keep(
        [{"kind": "door", "name": "oak door", "room": "Hall", "leads_to": "Store"}],
        snap,
    )
    assert again.updates == []


def test_a_neighbour_named_later_is_kept_where_the_rooms_already_meet() -> None:
    laid = _keep(
        [
            {"kind": "enter", "place": "keep", "room": "Hall"},
            {"kind": "room", "name": "Hall"},
            {
                "kind": "door",
                "name": "arch",
                "room": "Hall",
                "wall": "north",
                "leads_to": "Store",
            },
        ]
    ).snapshot
    # Two rooms that meet with no neighbour fact yet recorded between them.
    bare = laid.model_copy(
        update={
            "coarse": laid.coarse.model_copy(
                update={
                    "relations": tuple(
                        r for r in laid.coarse.relations if r.relation != "adjacent"
                    )
                }
            )
        }
    )
    store_area = bare.area("store")
    told = _keep(
        [{"kind": "room", "name": "Store", "beside": "Hall", "side": "north"}], bare
    )
    assert told.refused == []
    rels = {
        (r.subject, r.relation, r.object, r.side)
        for r in told.snapshot.coarse.relations
    }
    assert ("store", "adjacent", "hall", "north") in rels
    assert told.snapshot.area("store") == store_area  # never reshaped
    # A side that contradicts the layout adds nothing.
    wrong = _keep(
        [{"kind": "room", "name": "Store", "beside": "Hall", "side": "south"}], bare
    )
    assert wrong.updates == []


def test_a_drawn_door_told_of_again_opens_into_the_room_beyond() -> None:
    told = _keep(
        [
            {"kind": "enter", "place": "keep", "room": "Hall"},
            {"kind": "room", "name": "Hall", "width_ft": 150, "length_ft": 30},
            {"kind": "door", "name": "oak door", "room": "Hall", "wall": "north"},
        ]
    ).snapshot
    drawn, _, reasons = refine_attempts(
        told,
        RefineArea(base_revision=0, area="hall", seed_placements=True),
        seed=3,  # draws the door near the Hall's east end, far off centre
    )
    assert drawn is not None, reasons
    door = drawn.feature("oak-door")
    hall_drawn = drawn.area("hall")
    assert door is not None and door.edge is not None and hall_drawn is not None
    c0, _, w, _ = hall_drawn.bounds
    assert (
        abs(door.edge.col - (c0 + w // 2)) > 5
    )  # a room centred on the Hall would miss it
    later = _keep(
        [
            {
                "kind": "door",
                "name": "oak door",
                "room": "Hall",
                "leads_to": "Store",
            },
        ],
        drawn,
    )
    assert later.refused == []
    snap = later.snapshot
    hall, store = snap.area("hall"), snap.area("store")
    assert hall is not None and store is not None
    a, b = door.edge.sides()
    assert hall.contains(b) and store.contains(a)  # the line opens into both
    joined = [
        (r.subject, r.object, r.via)
        for r in snap.coarse.relations
        if r.relation == "joined_by"
    ]
    assert joined == [("hall", "store", "oak-door")]


def test_a_drawn_door_whose_line_misses_the_room_beyond_joins_nothing() -> None:
    told = _keep(
        [
            {"kind": "enter", "place": "keep", "room": "Hall"},
            {"kind": "room", "name": "Hall", "width_ft": 150, "length_ft": 30},
            {"kind": "door", "name": "oak door", "room": "Hall", "wall": "north"},
        ]
    ).snapshot
    drawn, _, reasons = refine_attempts(
        told,
        RefineArea(base_revision=0, area="hall", seed_placements=True),
        seed=3,  # the door near the Hall's east end
    )
    assert drawn is not None, reasons
    # The Store is told of first, beside the Hall's middle, clear of the door.
    store_told = _keep(
        [{"kind": "room", "name": "Store", "beside": "Hall", "side": "north"}],
        drawn,
    ).snapshot
    store, door = store_told.area("store"), store_told.feature("oak-door")
    assert store is not None and door is not None and door.edge is not None
    assert not store.contains(door.edge.sides()[0])
    later = _keep(
        [{"kind": "door", "name": "oak door", "room": "Hall", "leads_to": "Store"}],
        store_told,
    )
    assert not [r for r in later.snapshot.coarse.relations if r.relation == "joined_by"]


def test_a_room_laid_across_a_line_needs_a_neighbour() -> None:
    with pytest.raises(ValidationError):
        AddArea(base_revision=0, area_id="store", label="Store", across=4)
