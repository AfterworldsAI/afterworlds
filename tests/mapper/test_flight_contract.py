"""The flight contract's shared examples, answered by the map (issue #211).

``fixtures/flight-v1.json`` is a copy of the rules side's examples for
``afterworlds.flight/1``. Each case gives the step records it expects of the
map. These tests build a map to match each one, out of the mapper's own typed
updates where one exists, and compare the map's answer to the example exactly.
What the rules layer decides from them is its own side's to test.

A case can't be reproduced only where the document says so: F15's records
leave out squares of the larger creatures, and F8 and F12 ask nothing of the
map but a position.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from afterworlds.mapper import coords
from afterworlds.mapper.flight import CONTRACT, MapFlight
from afterworlds.mapper.models import (
    Area,
    Edge,
    Feature,
    Level,
    MoveToken,
    Pit,
    SetElevation,
    SetHidden,
    SetWallTop,
    Snapshot,
    Token,
    blank_snapshot,
)
from afterworlds.mapper.updates import apply_all
from afterworlds.mapper.views import player_snapshot

FIXTURE = Path(__file__).parent / "fixtures" / "flight-v1.json"
DOC: dict[str, Any] = json.loads(FIXTURE.read_text(encoding="utf-8"))
CASES: dict[str, dict[str, Any]] = {c["id"]: c for c in DOC["cases"]}
SIZE = 16


def ground(*, indoors: bool = False, ceiling_ft: int | None = None) -> Snapshot:
    snap = blank_snapshot(SIZE, SIZE)
    return snap.model_copy(
        update={
            "terrain": tuple("." * SIZE for _ in range(SIZE)),
            "areas": (
                Area(
                    area_id="yard",
                    label="the yard",
                    level="gridded",
                    indoors=indoors,
                    bounds=(0, 0, SIZE, SIZE),
                    ceiling_ft=ceiling_ft,
                ),
            ),
        }
    )


def with_pit(snap: Snapshot, at: str, depth: int, pit_id: str, hidden: bool) -> Any:
    c, r = coords.parse(at)
    rows = [list(row) for row in snap.terrain]
    rows[r][c] = "_"
    pit = Pit(pit_id=pit_id, squares=((c, r),), depth_ft=depth, hidden=hidden)
    return snap.model_copy(
        update={"pits": (pit,), "terrain": tuple("".join(x) for x in rows)}
    )


def token(token_id: str, at: str, z_ft: int, side: str, footprint: int = 1) -> Token:
    return Token(
        token_id=token_id,
        glyph=token_id[0],
        ref=f"creature:{token_id}",
        side=side,  # type: ignore[arg-type]
        square=coords.parse(at),
        footprint=footprint,
        z_ft=z_ft or None,
    )


def thing(feature_id: str, at: str, top: Any, hidden: bool = False) -> Feature:
    return Feature(
        feature_id=feature_id,
        kind="other",
        squares=(coords.parse(at),),
        blocks_step=True,
        top_ft=top,
        hidden=hidden,
    )


def build(case: dict[str, Any], steps: list[dict[str, Any]]) -> Snapshot:
    """The map *steps* describe: every fact in them, and no other."""
    rooms = [s["headroom"] for s in steps]
    ceiling = next((h["ceiling_ft"] for h in rooms if h["kind"] == "ceiling"), None)
    unknown = any(h["kind"] == "unknown" for h in rooms)
    snap = ground(indoors=unknown or ceiling is not None, ceiling_ft=ceiling)
    mover = case["mover"]
    first = steps[0]["from"]
    tokens = [
        token(mover["token_id"], first["square"], first["z_ft"], "party"),
    ]
    features, levels = [], []
    for s in steps:
        at = s["to"]["square"]
        if s["pit_id"] is not None and not snap.pits:
            hidden = s["pit_id"] == "pit_hidden"
            snap = with_pit(snap, at, -s["surface_ft"], s["pit_id"], hidden)
        elif (s["surface_ft"] or 0) > 0:
            square = (coords.parse(at),)
            levels.append(
                Level(
                    level_id="dais",
                    kind="dais",
                    squares=square,
                    height_ft=s["surface_ft"],
                )
            )
        if s["obstacle"] is not None:
            top = s["obstacle"]["top_ft"]
            name = s["obstacle"]["feature_id"]
            top = "full" if top is None else None if top == "unknown" else top
            features.append(thing(name, at, top, hidden=name == "beam_hidden"))
        for o in s["occupants"]:
            tokens.append(
                token(o["token_id"], at, o["z_ft"], o["side"], o["footprint"])
            )
    snap = snap.model_copy(
        update={
            "tokens": tuple(tokens),
            "features": tuple(features),
            "levels": tuple(levels),
        }
    )
    wall = next((s for s in steps if s["wall_crossed"]), None)
    if wall is not None:
        a, b = coords.parse(wall["from"]["square"]), coords.parse(wall["to"]["square"])
        col = max(a[0], b[0])
        rows = [list(r) for r in snap.vwalls]
        rows[a[1]][col] = "|"
        snap = snap.model_copy(update={"vwalls": tuple("".join(r) for r in rows)})
        edge = Edge(orient="v", col=col, row=a[1])
        snap = apply_all(
            snap,
            [SetWallTop(base_revision=0, edges=(edge,), top_ft=wall["wall_top_ft"])],
            current_revision=0,
            seed=1,
        )
    return snap


def path_of(steps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [steps[0]["from"], *(s["to"] for s in steps)]


def step_lists() -> list[Any]:
    out = []
    for case in CASES.values():
        if "steps" in case:
            out.append(pytest.param(case, case["steps"], id=case["id"]))
        for i, push in enumerate(case.get("pushes", ())):
            out.append(pytest.param(case, push["steps"], id=f"{case['id']}-{i}"))
    return out


def test_the_examples_are_the_contract_the_map_answers() -> None:
    assert DOC["contract"] == CONTRACT == MapFlight(ground()).contract


@pytest.mark.parametrize(("case", "steps"), step_lists())
def test_the_map_answers_each_example(
    case: dict[str, Any], steps: list[dict[str, Any]]
) -> None:
    truth = build(case, steps)
    answer = MapFlight(truth).flight_steps(path_of(steps), case["mover"]["footprint"])
    for got, want in zip(answer, steps, strict=True):
        # Each unknown height is named besides, so its answer can be saved.
        named = got.pop("missing", None)
        assert (named is not None) == ("unknown" in json.dumps(want))
        assert got == want


@pytest.mark.parametrize(
    "case_id", ["F4-landing-on-a-hidden-pit", "F16-stops-before-two-shared-spaces"]
)
def test_what_the_player_knows_answers_the_known_steps(case_id: str) -> None:
    case = CASES[case_id]
    truth = build(case, case["steps"])
    unseen = {"goblin"}
    truth = truth.model_copy(
        update={
            "tokens": tuple(
                t.model_copy(update={"hidden": t.token_id in unseen})
                for t in truth.tokens
            )
        }
    )
    known = MapFlight(player_snapshot(truth))
    assert known.flight_steps(path_of(case["known_steps"])) == case["known_steps"]


def test_a_hidden_beam_is_not_in_what_the_player_knows() -> None:
    case = CASES["F19-hidden-beam"]
    known = MapFlight(player_snapshot(build(case, case["steps"])))
    assert known.flight_steps(path_of(case["known_steps"])) == case["known_steps"]


def saves(case: dict[str, Any]) -> Snapshot:
    ops = {"move_token": MoveToken, "set_hidden": SetHidden}
    updates = []
    for u in case["expect"]["updates"]:
        data = {**u, "base_revision": 0}
        if "route" in data:
            data["route"] = [coords.parse(s) for s in data["route"]]
        updates.append(ops[u["op"]].model_validate(data))
    return apply_all(
        build(case, case["steps"]), updates, current_revision=0, seed=1  # type: ignore[arg-type]
    )


@pytest.mark.parametrize(
    "case_id",
    [
        "F1-take-off-and-climb",
        "F4-landing-on-a-hidden-pit",
        "I1-straight-ascent",
    ],
)
def test_the_record_takes_the_examples_updates(case_id: str) -> None:
    case = CASES[case_id]
    after = MapFlight(saves(case)).position("hero")
    assert after is not None
    assert {"square": after["square"], "z_ft": after["z_ft"]} == case["expect"]["end"]


def test_a_fall_puts_the_creature_on_the_surface_below() -> None:
    case = CASES["F8-flight-lost-aloft"]
    snap = ground().model_copy(update={"tokens": (token("hero", "H10", 20, "party"),)})
    assert MapFlight(snap).position("hero") == case["position"]
    update = case["expect_updates_after_fall"][0]
    after = apply_all(
        snap,
        [SetElevation.model_validate({**update, "base_revision": 0})],
        current_revision=0,
        seed=1,
    )
    assert MapFlight(after).position("hero") == {
        "square": "H10",
        "z_ft": 0,
        "surface_ft": 0,
    }
    assert after.token("hero") == token("hero", "H10", 0, "party")
