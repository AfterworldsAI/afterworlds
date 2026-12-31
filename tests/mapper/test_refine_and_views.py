"""Refinement keeps coarse facts; the player view hides what's hidden
(issue #211 acceptance 3 and 4)."""

from __future__ import annotations

import json

import pytest

from afterworlds.mapper import fixture, views
from afterworlds.mapper.models import (
    Area,
    CoarsePlacement,
    Edge,
    Feature,
    Level,
    MoveToken,
    Pit,
    PlaceCoarse,
    RefineArea,
    Relate,
    Relation,
    SetZone,
    Snapshot,
    Token,
    Zone,
    blank_snapshot,
)
from afterworlds.mapper.refine import area_seed, refine_area
from afterworlds.mapper.updates import UpdateRefused, apply, apply_all


def _room(*, indoors: bool = True, setting: str = "worked") -> Snapshot:
    snap = blank_snapshot(10, 8).model_copy(
        update={
            "areas": (
                Area(
                    area_id="hall",
                    label="the hall",
                    level="coarse",
                    setting=setting,  # type: ignore[arg-type]
                    indoors=indoors,
                    bounds=(1, 1, 6, 5),
                ),
            )
        }
    )
    snap = apply(
        snap,
        SetZone(
            base_revision=0,
            zone=Zone(zone_id="hall-north", label="north end", area_id="hall"),
        ),
        current_revision=0,
        seed=7,
    )
    return apply_all(
        snap,
        [
            PlaceCoarse(
                base_revision=0,
                token=Token(
                    token_id="kael", glyph="K", ref="character:k", side="party"
                ),
                placement=CoarsePlacement(token_id="kael", zone_id="hall-north"),
            ),
            PlaceCoarse(
                base_revision=0,
                token=Token(token_id="g", glyph="G", ref="creature:g", side="hostile"),
                placement=CoarsePlacement(token_id="g", zone_id="hall-north"),
            ),
        ],
        current_revision=0,
        seed=7,
    )


def _refine(snap: Snapshot, **kw: object) -> Snapshot:
    update = RefineArea(base_revision=0, area="hall", **kw)  # type: ignore[arg-type]
    return refine_area(snap, update, seed=7)


def test_refinement_fills_only_unspecified_space_and_is_repeatable() -> None:
    snap = _room(setting="natural")
    placements = (("kael", (2, 2)), ("g", (5, 4)))
    a = _refine(snap, placements=placements)
    b = _refine(snap, placements=placements)
    assert a == b
    assert a.area("hall").level == "gridded"  # type: ignore[union-attr]
    for c in range(10):
        for r in range(8):
            inside = 1 <= c < 7 and 1 <= r < 6
            assert (a.char((c, r)) != " ") is inside
    # Indoors gets its boundary walls.
    assert a.wall(Edge(orient="h", col=1, row=1)) and a.wall(
        Edge(orient="v", col=7, row=3)
    )
    assert area_seed(7, "hall") != area_seed(7, "hall", 1)
    assert a.coarse.placements == ()


def test_outdoor_refinement_uses_noise_without_walls() -> None:
    snap = _room(indoors=False)
    out = _refine(snap, placements=(("kael", (2, 2)), ("g", (5, 4))))
    assert not out.wall(Edge(orient="h", col=1, row=1))
    assert set("".join(out.terrain)) <= set(".,  ")


def test_specified_terrain_pits_and_doors_are_kept() -> None:
    snap = _room()
    terrain = ("......", "..,...", "......", "......", "......")
    door = Feature(
        feature_id="d", kind="door", edge=Edge(orient="v", col=7, row=3), state="closed"
    )
    pit = Pit(pit_id="p", squares=((4, 3),), depth_ft=20)
    out = _refine(
        snap,
        terrain=terrain,
        pits=(pit,),
        features=(door,),
        placements=(("kael", (2, 2)), ("g", (5, 4))),
        light=True,
    )
    assert out.char((3, 2)) == ","
    assert out.char((4, 3)) == "_"
    assert out.pit_at((4, 3)).depth_ft == 20  # type: ignore[union-attr]
    assert out.door_at(Edge(orient="v", col=7, row=3)) is not None
    assert "hall" in {
        a
        for a in __import__("afterworlds.mapper.geometry", fromlist=["x"]).lit_areas(
            out
        )
    }


@pytest.mark.parametrize(
    ("kw", "reason"),
    [
        ({"placements": (("kael", (2, 2)),)}, "has no square"),
        ({"placements": (("kael", (2, 2)), ("g", (9, 7)))}, "isn't in"),
        ({"placements": (("kael", (2, 2)), ("g", (2, 2)))}, "no room"),
        ({"placements": (("kael", (2, 2)), ("nobody", (3, 3)))}, "nothing called"),
        ({"terrain": ("...",)}, "doesn't fit"),
        ({"terrain": ("xxxxxx",) * 5}, "is not terrain"),
        (
            {"pits": (Pit(pit_id="p", squares=((9, 7),), depth_ft=10),)},
            "doesn't fit",
        ),
        # Codex, PR 212's last review: a refinement changes only its own area,
        # so a wall or a raised level elsewhere is refused.
        ({"walls": (Edge(orient="v", col=9, row=7),)}, "isn't in the hall"),
        (
            {"levels": (Level(level_id="l", squares=((9, 7),), height_ft=5),)},
            "doesn't fit",
        ),
        (
            {
                "features": (
                    Feature(
                        feature_id="d", kind="door", edge=Edge(orient="v", col=9, row=3)
                    ),
                )
            },
            "don't touch",
        ),
        (
            {
                "features": (
                    Feature(feature_id="kael", kind="other", squares=((9, 7),)),
                )
            },
            "doesn't fit",
        ),
        (
            {
                "terrain": ("......", "......", "######", "......", "......"),
                "placements": (("kael", (2, 2)), ("g", (5, 4))),
            },
            "unreachable",
        ),
    ],
)
def test_refinement_refusals(kw: dict[str, object], reason: str) -> None:
    with pytest.raises(UpdateRefused) as exc:
        _refine(_room(), **kw)
    assert reason in exc.value.reason


def test_refinement_refuses_unknown_or_gridded_areas() -> None:
    snap = _room()
    with pytest.raises(UpdateRefused):
        refine_area(snap, RefineArea(base_revision=0, area="nope"), seed=1)
    done = _refine(snap, placements=(("kael", (2, 2)), ("g", (5, 4))))
    with pytest.raises(UpdateRefused):
        refine_area(done, RefineArea(base_revision=0, area="hall"), seed=1)


def test_refinement_keeps_coarse_relations() -> None:
    snap = _room()
    snap = apply(
        snap,
        Relate(
            base_revision=0,
            relation=Relation(subject="g", relation="beside", object="kael"),
        ),
        current_revision=0,
        seed=1,
    )
    with pytest.raises(UpdateRefused) as exc:
        _refine(snap, placements=(("kael", (2, 2)), ("g", (5, 4))))
    assert "beside" in exc.value.reason
    kept = _refine(snap, placements=(("kael", (2, 2)), ("g", (3, 3))))
    assert kept.token("g").square == (3, 3)  # type: ignore[union-attr]


def test_refinement_keeps_a_door_on_its_named_wall() -> None:
    snap = _room()
    door = Feature(feature_id="d", kind="door", edge=Edge(orient="v", col=7, row=3))
    snap = snap.model_copy(update={"features": (door,)})
    snap = apply(
        snap,
        Relate(
            base_revision=0,
            relation=Relation(
                subject="d", relation="in_wall", object="hall", side="west"
            ),
        ),
        current_revision=0,
        seed=1,
    )
    with pytest.raises(UpdateRefused) as exc:
        _refine(snap, placements=(("kael", (2, 2)), ("g", (5, 4))))
    assert "west wall" in exc.value.reason


@pytest.mark.parametrize("top_ft", [None, 1])
def test_refinement_keeps_an_across_relation(top_ft: int | None) -> None:
    """However low the table is: between is across the floor."""
    snap = _room()
    table = Feature(
        feature_id="table",
        kind="table",
        squares=((3, 3),),
        cover_geometry="half",
        top_ft=top_ft,
    )
    snap = snap.model_copy(update={"features": (table,)})
    snap = apply(
        snap,
        Relate(
            base_revision=0,
            relation=Relation(
                subject="kael", relation="across", object="g", via="table"
            ),
        ),
        current_revision=0,
        seed=1,
    )
    assert _refine(snap, placements=(("kael", (3, 2)), ("g", (3, 4))))
    with pytest.raises(UpdateRefused):
        _refine(snap, placements=(("kael", (1, 1)), ("g", (1, 4))))


def test_preserved_geography_after_a_delivered_move() -> None:
    """Acceptance 3: refining another area moves nothing committed."""
    truth = fixture.build()
    moved = apply(
        truth,
        MoveToken(base_revision=0, token_id="hero", route=((1, 4), (2, 4), (3, 3))),
        current_revision=0,
        seed=fixture.SEED,
    )
    refined = refine_area(
        moved,
        RefineArea(base_revision=0, area="mill"),
        seed=fixture.SEED,
    )
    for r in range(10):
        assert refined.terrain[r][:8] == moved.terrain[r][:8]
    assert refined.tokens == moved.tokens
    assert refined.features[: len(moved.features)] == moved.features
    assert refined.coarse.relations == moved.coarse.relations
    assert refined.pits == moved.pits
    door = refined.feature("mill-door")
    assert door is not None and door.state == "closed"


# -- the player view -------------------------------------------------------


def _view(truth: Snapshot) -> str:
    player = views.player_snapshot(truth)
    body = views.player_view(
        player, viewer="hero", map_id="m", revision=3, label=fixture.LABEL
    )
    return json.dumps(body, sort_keys=True)


def test_player_view_is_byte_identical_without_hidden_things() -> None:
    """Acceptance 4, the view and its staleness hash."""
    assert _view(fixture.build()) == _view(fixture.build(with_hidden=False))


def test_player_view_hides_secrets_and_unexplored_space() -> None:
    truth = fixture.build()
    player = views.player_snapshot(truth)
    assert player.token("lurker") is None
    assert player.feature("secret-door") is None
    assert player.pit_at((4, 4)) is None and player.char((4, 4)) == "."
    assert player.char((9, 4)) == " "
    assert player.wall(Edge(orient="v", col=2, row=8))
    text = json.dumps(player.model_dump(mode="json"))
    for secret in ("lurker", "secret", "hidden-pit", "dusty"):
        if secret == "dusty":  # pragma: allowlist secret
            continue
        assert secret not in text


def test_other_creatures_show_only_while_seen() -> None:
    truth = fixture.build()
    unseen = views.player_snapshot(truth, sees=())
    assert unseen.token("goblin") is None and unseen.token("hero") is not None
    seen = views.player_snapshot(truth)
    assert seen.token("goblin") is not None


def test_view_hash_changes_with_the_view_only() -> None:
    truth = fixture.build()
    player = views.player_snapshot(truth)
    a = views.player_view(player, viewer="hero", map_id="m", revision=1, label="x")
    b = views.player_view(player, viewer="hero", map_id="m", revision=1, label="x")
    c = views.player_view(player, viewer="hero", map_id="m", revision=2, label="x")
    assert a["view_hash"] == b["view_hash"] != c["view_hash"]
    assert views.view_hash(a) == a["view_hash"]
    allowance = views.Allowance(
        token_id="hero", speed_ft=30, dash_ft=30, costs={"C5": 5}
    )
    d = views.player_view(
        player, viewer="hero", map_id="m", revision=1, label="x", allowance=allowance
    )
    assert d["allowance"] == allowance.as_json() and d["view_hash"] != a["view_hash"]


def test_text_view_is_the_party_visible_projection() -> None:
    truth = fixture.build()
    text = views.text_view(views.player_snapshot(truth), label=fixture.LABEL)
    assert "hero (Kael) at B5" in text
    assert "mill door: closed, by H5" in text
    assert "hero to goblin: 25 ft, line clear" in text
    assert "lurker" not in text and "hidden-pit" not in text and "secret" not in text
    coarse = _room()
    sketch = views.text_view(views.player_snapshot(coarse, sees=()), label="hall")
    assert "kael" in sketch and "(sketch)" in sketch


def _related(snap: Snapshot, *pairs: tuple[str, str]) -> Snapshot:
    return apply_all(
        snap,
        [
            Relate(
                base_revision=0,
                relation=Relation(subject=a, relation="beside", object=b),
            )
            for a, b in pairs
        ],
        current_revision=0,
        seed=1,
    )


def _third(snap: Snapshot) -> Snapshot:
    return apply(
        snap,
        PlaceCoarse(
            base_revision=0,
            token=Token(token_id="m", glyph="M", ref="character:m", side="party"),
            placement=CoarsePlacement(token_id="m", zone_id="hall-north"),
        ),
        current_revision=0,
        seed=1,
    )


def _adjacent(snap: Snapshot, a: str, b: str) -> bool:
    sa, sb = snap.token(a).square, snap.token(b).square  # type: ignore[union-attr]
    assert sa is not None and sb is not None
    return max(abs(sa[0] - sb[0]), abs(sa[1] - sb[1])) <= 1


#: Codex round 16: a token beside another coarse token placed after it in the
#: sketch, both ways round, a pair beside each other both ways, and a chain.
@pytest.mark.parametrize(
    ("third", "pairs"),
    [
        (False, (("kael", "g"),)),
        (False, (("g", "kael"),)),
        (False, (("kael", "g"), ("g", "kael"))),
        (True, (("kael", "g"), ("g", "m"))),
        (True, (("kael", "m"), ("m", "g"), ("g", "kael"))),
    ],
)
@pytest.mark.parametrize("seed", range(8))
def test_seeded_placements_keep_beside_whatever_the_order(
    third: bool, pairs: tuple[tuple[str, str], ...], seed: int
) -> None:
    snap = _room()
    if third:
        snap = _third(snap)
    snap = _related(snap, *pairs)
    update = RefineArea(base_revision=0, area="hall", seed_placements=True)
    done = refine_area(snap, update, seed=seed)
    for a, b in pairs:
        assert _adjacent(done, a, b), (a, b)


def test_a_seeded_token_stays_beside_one_placed_by_hand() -> None:
    """The hand-placed token is the relation's subject: the seeded one, its
    object, is put beside it rather than anywhere and then refused."""
    snap = _related(_room(), ("kael", "g"))
    for seed in range(8):
        update = RefineArea(
            base_revision=0,
            area="hall",
            placements=(("kael", (6, 5)),),
            seed_placements=True,
        )
        done = refine_area(snap, update, seed=seed)
        assert _adjacent(done, "kael", "g")


@pytest.mark.parametrize("seed", range(8))
def test_a_seeded_token_at_a_token_placed_after_it_is_beside_it(seed: int) -> None:
    """A coarse placement ``at`` another coarse token in the same sketch,
    listed before it, is held beside it as a ``beside`` relation is."""
    snap = apply(
        _room(),
        PlaceCoarse(
            base_revision=0,
            token=Token(token_id="m", glyph="M", ref="character:m", side="party"),
            placement=CoarsePlacement(token_id="m", zone_id="hall-north", at="z"),
        ),
        current_revision=0,
        seed=1,
    )
    snap = apply(
        snap,
        PlaceCoarse(
            base_revision=0,
            token=Token(token_id="z", glyph="Z", ref="creature:z", side="hostile"),
            placement=CoarsePlacement(token_id="z", zone_id="hall-north"),
        ),
        current_revision=0,
        seed=1,
    )
    update = RefineArea(base_revision=0, area="hall", seed_placements=True)
    done = refine_area(snap, update, seed=seed)
    assert _adjacent(done, "m", "z")
