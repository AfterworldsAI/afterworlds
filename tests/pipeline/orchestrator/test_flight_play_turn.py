"""#231 M2 flight in delivered Turns, on Duet's map (``afterworlds.flight/1``).

The rig's map: the hero at B5, an unspotted 10-ft pit at E5. The flier is a
level 5 Dragonborn whose Draconic Flight stands (C28's typed trait, started
through the adjudication service), so the map binds flight (Duet's
``MapFlight`` by default) and the Turn prices it on Duet's typed steps. What
is checked is what the record keeps: where the token is, how high, and what
the party has found.
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any

import pytest

from afterworlds.mapper import coords, fixture, heights
from afterworlds.mapper.models import Snapshot
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import flight
from afterworlds.pipeline.rpg.movement import IN_THE_AIR, OVER_BUDGET
from afterworlds.pipeline.rpg.spatial_turn import DrawnRoute
from tests.pipeline.orchestrator import test_spatial_turn as spatial
from tests.pipeline.orchestrator.test_spatial_turn import _make_rig, _Rig
from tests.pipeline.rpg.c28_pending import CANDIDATE


def _dragonborn() -> Any:
    from afterworlds.pipeline.rpg import trait_legality
    from tests.pipeline.rpg.test_m2_species_active import (
        _after,
        _hero,
        _index,
        _resolve,
        _trait,
    )

    hero = _hero(_index(), "dragonborn")
    # The sheet records the Speeds its own sources grant (the shared builder
    # cites another species' walk Speed), so the Turn prices it unheld.
    bare = hero.stored.state.model_copy(update={"speeds": ()})
    state, _ = trait_legality.repaired(hero.index, bare)
    hero = dataclasses.replace(
        hero, stored=dataclasses.replace(hero.stored, state=state)
    )
    return _after(hero, _resolve(hero, _trait("draconic_flight")))


@pytest.fixture()
def dragonborn(monkeypatch: pytest.MonkeyPatch) -> None:
    """The rigs' character is the flying Dragonborn."""
    if not CANDIDATE.exists():
        pytest.skip("the C28 candidate (review lane) is not here")
    flying = _dragonborn()
    assert flight.ASKS  # the module the Turn prices with
    monkeypatch.setattr(spatial, "srd_character", lambda: flying)
    # The rig resolves its mover from this profile; the sheet decides R7.
    monkeypatch.setattr(spatial, "HERO", dataclasses.replace(spatial.HERO, fly_ft=30))


@pytest.fixture()
def rig(session_factory: Any, dragonborn: None) -> Any:
    r = _make_rig(session_factory)
    yield r
    r.orch.close()


def _latest(r: _Rig) -> Snapshot:
    return r.revisions()[-1].snapshot


def _hero(snap: Snapshot) -> tuple[str, int | None]:
    token = snap.token(fixture.HERO)
    assert token is not None and token.square is not None
    return coords.label(token.square), heights.z_of(snap, token)


def _pit_hidden(snap: Snapshot) -> bool:
    return next(p for p in snap.pits if p.pit_id == fixture.HIDDEN_PIT).hidden


def test_a_spoken_flight_lands_over_the_unspotted_pit_and_finds_it(rig: _Rig) -> None:
    """R6: landing where the party's map shows floor, over a pit it hadn't
    found: the pit is found and nothing falls (the flier is still up)."""
    result = rig.turn("I fly over the pit to E5.")
    assert result.disposition is PipelineDisposition.DELIVERED
    snap = _latest(rig)
    assert _hero(snap) == ("E5", 0)
    assert not _pit_hidden(snap)
    token = snap.token(fixture.HERO)
    assert token is not None and heights.is_aloft(snap, token)
    assert not any("Fell" in c for _, c in rig.seen.writer)


def test_a_drawn_flight_over_the_pit_lands_beyond_it_and_tells_nothing(
    rig: _Rig,
) -> None:
    """Flown 5 ft up across E5 and down to F5: the record keeps the heights
    (never judged), and the pit flown over stays unfound."""
    drawn = DrawnRoute(squares=("B5", "C5", "D5", "E5", "F5"), z_ft=(0, 5, 5, 5, 0))
    result = rig.turn("I go.", drawn)
    assert result.disposition is PipelineDisposition.DELIVERED
    snap = _latest(rig)
    assert _hero(snap) == ("F5", 0)
    assert _pit_hidden(snap)


def test_a_drawn_climb_in_place_stays_up_on_the_next_turn(rig: _Rig) -> None:
    drawn = DrawnRoute(squares=("B5", "B5", "C5"), z_ft=(0, 5, 5))
    assert rig.turn("I go.", drawn).disposition is PipelineDisposition.DELIVERED
    assert _hero(_latest(rig)) == ("C5", 5)
    before = len(rig.revisions())
    # Draconic Flight still stands: nothing falls on a Turn that moves nothing.
    assert rig.turn("I wait.").disposition is PipelineDisposition.DELIVERED
    assert len(rig.revisions()) == before
    assert _hero(_latest(rig)) == ("C5", 5)


def test_a_height_in_words_flies_straight_up(rig: _Rig) -> None:
    assert rig.turn("I fly 10 feet up.").disposition is PipelineDisposition.DELIVERED
    assert _hero(_latest(rig)) == ("B5", 10)


@pytest.mark.parametrize(
    "spoken", [True, False], ids=["spoken walk", "drawn without heights"]
)
def test_a_heightless_move_while_aloft_is_refused_by_name(
    rig: _Rig, spoken: bool
) -> None:
    """Up 10 ft, a move that gives no heights would set the flier on the
    floor; it is refused by name before anything moves (handoff §2)."""
    assert rig.turn("I fly 10 feet up.").disposition is PipelineDisposition.DELIVERED
    before = len(rig.revisions())
    if spoken:
        result = rig.turn("I walk to D5.")
    else:
        result = rig.turn("I go.", DrawnRoute(squares=("B5", "C5", "D5")))
    assert result.disposition is PipelineDisposition.DELIVERED
    assert len(rig.revisions()) == before
    # shortcut: walking's own wording (movement.walk); AIRBORNE's would fit.
    assert any(
        n == "rpg_movement" and json.loads(c)["refused"] == IN_THE_AIR
        for n, c in rig.seen.writer
    )
    assert _hero(_latest(rig)) == ("B5", 10)


def test_the_route_check_prices_a_drawn_flight_on_the_party_s_map(rig: _Rig) -> None:
    intent, seen = rig.spatial.check(
        rig.story_id,
        DrawnRoute(squares=("B5", "C5", "D5"), z_ft=(0, 5, 10)),
    )
    assert intent.z_ft == (0, 5, 10)
    assert seen.refused is None


def test_a_flight_over_budget_is_refused_and_moves_nothing(rig: _Rig) -> None:
    before = len(rig.revisions())
    drawn = DrawnRoute(squares=("B5",) * 8, z_ft=(0, 5, 10, 15, 20, 25, 30, 35))
    # As a walk over budget: the Turn tells the refusal; nothing moves.
    assert rig.turn("I go.", drawn).disposition is PipelineDisposition.DELIVERED
    assert len(rig.revisions()) == before
    assert any(
        name == "rpg_movement" and OVER_BUDGET in c for name, c in rig.seen.writer
    )


# ---------------------------------------------------------------------------
# R10: straight up out of a goblin's reach provokes; the paused flight resumes
# ---------------------------------------------------------------------------

#: Beside the goblin at G8 (F8), then straight up: its 5-ft reach is left
#: between 5 and 10 ft up, as the map measures it (R1,
#: ``heights.distance_between_ft``).
UP_FROM_GOBLIN = DrawnRoute(
    squares=("B5", "C6", "D7", "E8", "F8", "F8", "F8", "F8"),
    z_ft=(0, 0, 0, 0, 0, 5, 10, 15),
    dash=True,
)


def test_climbing_out_of_reach_pauses_and_the_rest_flies_on_resume(
    session_factory: Any, dragonborn: None
) -> None:
    from tests.pipeline.orchestrator.test_opportunity_attack_turn import (
        _deliver,
        _paused,
    )

    r, sequences, _ = _paused(session_factory, UP_FROM_GOBLIN)
    try:
        start = sequences.started
        assert start is not None and start.continuation is not None
        rest = start.continuation
        # Paused 5 ft up at F8, as it climbs out of reach: by index, not
        # by the square's label (F8 is named four times).
        assert rest.paused_at == 5
        assert rest.rest_z() == (5, 10, 15)
        assert rest.remaining(None) == (("F8", "F8", "F8"), None)
        assert type(rest).load(rest.dump()) == rest
        assert _hero(_latest(r)) == ("F8", 5)
        assert _deliver(r, sequences, None) is PipelineDisposition.DELIVERED
        assert _hero(_latest(r)) == ("F8", 15)
    finally:
        r.orch.close()


def test_the_heights_resumed_match_the_squares_left_when_a_hidden_thing_cut_it() -> (
    None
):
    """A hidden thing stopped the flight short of its intent: the heights
    resumed are those of the squares travelled, not of the whole intent."""
    from afterworlds.pipeline.rpg.steps import MoveContinuation

    rest = MoveContinuation(
        mover_token="hero",
        travelled=("B5", "C5", "D5"),
        paused_at=1,
        triggers=(("t", 1),),
        dash=False,
        disengage=False,
        kind="move",
        z_ft=(0, 5, 10, 15, 20),
    )
    assert rest.rest_z() == (5, 10)
    assert len(rest.rest_z() or ()) == len(rest.remaining(None)[0])


def test_a_disengaging_flier_climbs_out_of_reach_unchallenged(
    session_factory: Any, dragonborn: None
) -> None:
    from tests.pipeline.orchestrator.test_opportunity_attack_turn import _setup

    r, reacting, _ = _setup(session_factory)
    try:
        route = dataclasses.replace(UP_FROM_GOBLIN, disengage=True, dash=False)
        result = r.turn("I disengage and fly up.", route)
        assert result.disposition is PipelineDisposition.DELIVERED
        assert not reacting.triggers
    finally:
        r.orch.close()


# ---------------------------------------------------------------------------
# R7: a flier left aloft without flight falls when it happens
# ---------------------------------------------------------------------------


def _aloft(z_ft: int) -> Snapshot:
    snap = fixture.build()
    tokens = tuple(
        t.model_copy(update={"z_ft": z_ft}) if t.token_id == fixture.HERO else t
        for t in snap.tokens
    )
    return snap.model_copy(update={"tokens": tokens})


def test_a_flier_aloft_with_no_flight_left_falls_on_its_turn(
    session_factory: Any,
) -> None:
    """The character's sheet gives no Fly Speed (its flight ended), yet its
    token is 20 ft up: on its next Turn it falls straight down, the fall's
    die and Prone recorded with the Turn, and the token lands."""
    r = _make_rig(session_factory, _aloft(20))
    try:
        result = r.turn("I wait.")
        assert result.disposition is PipelineDisposition.DELIVERED
        assert _hero(_latest(r)) == ("B5", 0)
        assert any("Fell 20 ft" in c for _, c in r.seen.writer)
    finally:
        r.orch.close()


def test_a_refused_walk_aloft_without_flight_still_falls(
    session_factory: Any,
) -> None:
    """Its words ask to walk, which moves nothing from the air: the Turn's
    fall comes all the same (a refused move is no move)."""
    r = _make_rig(session_factory, _aloft(20))
    try:
        result = r.turn("I walk to C5.")
        assert result.disposition is PipelineDisposition.DELIVERED
        assert _hero(_latest(r)) == ("B5", 0)
        assert any("Fell 20 ft" in c for _, c in r.seen.writer)
    finally:
        r.orch.close()


def test_a_flier_left_aloft_after_its_move_is_refused_not_left_up(
    session_factory: Any,
) -> None:
    """A walker held aloft with no Fly Speed that draws a route: the route
    is refused before any spend (it can't fly), so nothing is staged; its
    next Turn without a route falls (the test above)."""
    r = _make_rig(session_factory, _aloft(20))
    try:
        before = len(r.revisions())
        drawn = DrawnRoute(squares=("B5", "C5"), z_ft=(20, 20))
        result = r.turn("I go.", drawn)
        assert result.disposition is PipelineDisposition.PIPELINE_ERROR
        assert IN_THE_AIR in (result.pipeline_error_summary or "")
        assert len(r.revisions()) == before
    finally:
        r.orch.close()
