"""#231 M2 flight: the RPG consumer of ``afterworlds.flight/1`` against the
joint acceptance fixtures in ``review-15d-m2/flight/fixtures/flight-v1.json``
(the handoff's own examples), plus the Fly Speed sources and the prose the
rules read. No mapper is bound: these fixtures stand in for Duet's answers.
"""

from __future__ import annotations

import dataclasses
import functools
import json
from collections.abc import Callable, Sequence
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from afterworlds.mapper import coords
from afterworlds.pipeline.rpg import flight
from afterworlds.pipeline.rpg.flight import Flier, Point
from afterworlds.pipeline.rpg.movement import WALL, RulesChanged, profile_from_state
from tests.pipeline.rpg.movement_support import PROSE_DIR, oracle_lookup, rules

FIXTURES = (
    Path(__file__).resolve().parents[3] / "review-15d-m2/flight/fixtures/flight-v1.json"
)
_DOC = json.loads(FIXTURES.read_text(encoding="utf-8"))
CASES = {c["id"]: c for c in _DOC["cases"]}

#: The C28 ``flight_rule`` rows (inc13 frozen: equal to the live candidate's).
FLIGHT_ROWS = (
    ("glossary.fly_speed", "fly_speed_use"),
    ("glossary.flying", "falling"),
    ("glossary.hover", "hovering"),
)
#: SHA-256 of those rows' facts, canonical JSON in :data:`FLIGHT_ROWS` order,
#: as frozen in ``.claude-pr/m2-native/frozen-inc13/c28.json``.
FLIGHT_SHA256 = "26c2c3442b17f48e49c5e8f98c515a9cb0d8a4be24d1f0ae5a251cc373d68cce"  # pragma: allowlist secret  # noqa: E501


Row = tuple[tuple[str, str], dict[str, Any]]


def flight_entries() -> list[Row]:
    """The candidate's ``flight_rule`` facts, each with its component."""
    from tests.pipeline.rpg.c28_pending import _entries

    return [
        (where, e["fact"])
        for where in FLIGHT_ROWS
        for e in _entries()
        if (e["record_key"], e["component_key"]) == where
        and e["fact"]["family"] == "flight_rule"
    ]


def _family(fact: object) -> str:
    return str(getattr(type(fact), "FAMILY", ""))


def c27_lookup(record: str, component: str) -> tuple[object, ...]:
    """The selected oracle without its ``flight_rule`` facts: a binding that
    types none (as C27 did), in memory."""
    return tuple(
        f for f in oracle_lookup(record, component) if _family(f) != "flight_rule"
    )


def typed_lookup(
    entries: list[Row] | None = None,
) -> Callable[[str, str], Sequence[object]]:
    """The selected oracle, which records the flight rules (C28); with
    *entries*, those replace them, as test-only stand-ins read by family name,
    as production reads them."""
    from tests.pipeline.rpg.c28_martial import _generic

    if entries is None:
        return oracle_lookup
    by: dict[tuple[str, str], list[object]] = {}
    for where, payload in entries:
        by.setdefault(where, []).append(_generic(payload))
    return lambda r, c: [*c27_lookup(r, c), *by.get((r, c), [])]


@functools.cache
def _typed_rules() -> flight.FlightRules:
    return flight.flight_rules(typed_lookup())


def typed_rules() -> flight.FlightRules:
    """The candidate's flight rules; the test skips where the candidate (the
    native lane's) is absent, as the Draconic Flight test does."""
    from tests.pipeline.rpg.c28_pending import CANDIDATE

    if not CANDIDATE.exists():
        pytest.skip("the C28 candidate (native lane) is not here")
    return _typed_rules()


def _steps(case: dict[str, Any], key: str = "steps") -> list[flight.FlightStep]:
    return flight.steps_from_json(_DOC["contract"], case[key])


def _flier(case: dict[str, Any]) -> Flier:
    m = case["mover"]
    return Flier(
        token_id=m["token_id"],
        fly_ft=m["fly_ft"],
        hover=m["hover"],
        footprint=m["footprint"],
        side=m.get("side", "party"),
        spent_ft=m["spent_ft"],
        size=m.get("size", "medium"),
    )


def _price(case: dict[str, Any], **over: Any) -> flight.FlightPlan:
    truth = _steps(case)
    known = _steps(case, "known_steps") if "known_steps" in case else truth
    return flight.price(
        known,
        truth,
        dataclasses.replace(_flier(case), **over),
        rules(),
        dash_ft=case["intent"]["dash_ft"],
    )


def _check(plan: flight.FlightPlan, expect: dict[str, Any]) -> None:
    assert plan.status == expect["status"], plan
    if plan.status in ("refused", "ask"):
        assert plan.refused == expect["refused"]
        if "refused_at" in expect:
            assert plan.refused_at == Point.from_json(expect["refused_at"])
        return
    assert plan.cost_ft == expect["cost_ft"]
    assert plan.end == Point.from_json(expect["end"])
    assert plan.landed is expect["landed"]
    assert list(plan.revealed) == expect.get("revealed", [])
    if "stopped_by" in expect:
        assert plan.outcome()["stopped_by"] == expect["stopped_by"]
    if "updates" in expect:
        assert plan.updates() == expect["updates"]


PRICED = [i for i, c in CASES.items() if "steps" in c]


@pytest.mark.parametrize("case_id", PRICED)
def test_each_priced_fixture(case_id: str) -> None:
    _check(_price(CASES[case_id]), CASES[case_id]["expect"])


def test_dash_in_the_air_is_needed_and_counts_the_fly_speed() -> None:
    case = CASES["F9-dash-in-the-air"]
    without = dict(case, intent={"dash_ft": 0})
    _check(_price(without), case["expect"]["without_dash"])


@pytest.mark.parametrize(
    "case_id",
    ["F10-walked-then-flew", "F17-walked-past-speed-then-dashed-into-the-air"],
)
def test_walked_then_flew_reaches_what_the_switch_leaves(case_id: str) -> None:
    case = CASES[case_id]
    plan = _price(case)
    assert plan.refused_at == _steps(case)[case["expect"]["within_budget_steps"]].end


def test_through_a_creature_at_its_height_is_refused() -> None:
    case = CASES["F11-above-and-through-a-creature"]
    low = [
        dict(s, **{"from": dict(s["from"], z_ft=0), "to": dict(s["to"], z_ft=0)})
        for s in case["steps"]
    ]
    _check(_price(dict(case, steps=low)), case["expect"]["at_goblin_height"])


def test_another_contract_version_is_refused() -> None:
    with pytest.raises(ValueError, match="another flight contract"):
        flight.steps_from_json(
            "afterworlds.flight/2", CASES["F1-take-off-and-climb"]["steps"]
        )


def test_the_two_answers_must_cover_one_path() -> None:
    case = CASES["F1-take-off-and-climb"]
    with pytest.raises(ValueError, match="same path"):
        flight.price(_steps(case)[:1], _steps(case), _flier(case), rules())


@pytest.mark.parametrize(
    ("over", "reason"),
    [
        ({"fly_ft": 0}, flight.NO_FLY_SPEED),
        ({"crawling": True}, "while Prone you can only crawl"),
        ({"held": "an effect on you changes how you move"}, "an effect on you"),
    ],
)
def test_without_flight_nothing_moves(over: dict[str, Any], reason: str) -> None:
    plan = _price(CASES["F1-take-off-and-climb"], **over)
    assert plan.status == "refused" and plan.refused is not None
    assert plan.refused.startswith(reason) and plan.updates() == []


# -- R7: flight lost aloft ---------------------------------------------------


@pytest.mark.parametrize("n", range(len(CASES["F8-flight-lost-aloft"]["losses"])))
def test_flight_lost_aloft_falls_unless_what_remains_holds_it(n: int) -> None:
    case = CASES["F8-flight-lost-aloft"]
    loss = case["losses"][n]
    at = case["position"]
    fall = flight.flight_loss(
        z_ft=at["z_ft"],
        surface_ft=at["surface_ft"],
        cause=loss["cause"],
        fly_after=loss["fly_after"],
        hover_after=loss["hover_after"],
        rules=rules(),
        flight=typed_rules(),
    )
    want = loss["expect"]["fall_ft"]
    if want is None:
        assert fall is None
        return
    assert fall is not None
    assert (fall.depth_ft, fall.expression, fall.prone) == (
        want,
        loss["expect"]["dice"],
        True,
    )
    assert [flight.landed_update("hero")] == case["expect_updates_after_fall"]


def test_the_flight_rules_are_the_frozen_candidate_s() -> None:
    import hashlib

    payloads = [p for _, p in flight_entries()]
    canonical = json.dumps(payloads, sort_keys=True, separators=(",", ":"))
    assert hashlib.sha256(canonical.encode()).hexdigest() == FLIGHT_SHA256
    assert (
        flight.FlightRules(
            fall_conditions=frozenset({"incapacitated", "prone"}),
            fall_on_fly_speed_zero=True,
            hover_holds=True,
        )
        == typed_rules()
    )
    # The selected release's own rows read as the reviewed candidate's.
    assert typed_rules() == flight.flight_rules(typed_lookup(flight_entries()))


def test_under_c27_no_flight_rule_is_read() -> None:
    """No product fallback: untyped, a flight loss can't be adjudicated."""
    with pytest.raises(RulesChanged, match="falls_on_trigger"):
        flight.flight_rules(c27_lookup)


@pytest.mark.parametrize(
    ("change", "match"),
    [
        (
            lambda w, p: None if p["rule"] == "falls_on_trigger" else p,
            "falls_on_trigger",
        ),
        (
            lambda w, p: (
                dict(p, hover_holds_against={"record_key": "x", "component_key": "y"})
                if w == ("glossary.hover", "hovering")
                and p["rule"] == "hover_holds_aloft"
                else p
            ),
            "not against",
        ),
        (
            lambda w, p: (
                None
                if w == ("glossary.hover", "hovering")
                and p["rule"] == "hover_holds_aloft"
                else p
            ),
            "on Flying and on Hover",
        ),
        (
            lambda w, p: None if p["rule"] == "aloft_until_land_fall_or_die" else p,
            "aloft",
        ),
        (
            lambda w, p: (
                dict(p, fall_conditions=[], fall_on_fly_speed_zero=False)
                if p["rule"] == "falls_on_trigger"
                else p
            ),
            "no trigger",
        ),
    ],
)
def test_a_changed_flight_rule_is_refused(change: Any, match: str) -> None:
    changed: list[Row] = []
    for where, payload in flight_entries():
        p = change(where, payload)
        if p is not None:
            changed.append((where, p))
    with pytest.raises(RulesChanged, match=match):
        flight.flight_rules(typed_lookup(changed))


def test_the_typed_triggers_decide_the_fall() -> None:
    """Prone off the typed list: a Prone flier stays up; Speed 0 not a
    trigger: it stays up; hover not holding: a hovering Prone flier falls."""
    lost: dict[str, Any] = {"z_ft": 20, "surface_ft": 0, "rules": rules()}
    only_incapacitated = dataclasses.replace(
        typed_rules(), fall_conditions=frozenset({"incapacitated"})
    )
    prone = {"cause": "prone", "fly_after": 30, "hover_after": False}
    assert flight.flight_loss(**lost, **prone, flight=only_incapacitated) is None
    assert flight.flight_loss(**lost, **prone, flight=typed_rules()) is not None
    no_speed_zero = dataclasses.replace(typed_rules(), fall_on_fly_speed_zero=False)
    zero = {"cause": "speed_0", "fly_after": 0, "hover_after": False}
    assert flight.flight_loss(**lost, **zero, flight=no_speed_zero) is None
    no_hold = dataclasses.replace(typed_rules(), hover_holds=False)
    hovering = {"cause": "prone", "fly_after": 30, "hover_after": True}
    assert flight.flight_loss(**lost, **hovering, flight=typed_rules()) is None
    assert flight.flight_loss(**lost, **hovering, flight=no_hold) is not None


def test_nothing_falls_on_the_surface_and_a_short_drop_rolls_no_die() -> None:
    lost: dict[str, Any] = {
        "cause": "prone",
        "fly_after": 30,
        "hover_after": False,
        "rules": rules(),
        "flight": typed_rules(),
    }
    assert flight.flight_loss(z_ft=0, surface_ft=0, **lost) is None
    short = flight.flight_loss(z_ft=5, surface_ft=0, **lost)
    assert short is not None and (short.expression, short.prone) == ("", False)
    fall = CASES["F18-exact-heights"]["fall"]
    exact = flight.flight_loss(z_ft=fall["z_ft"], surface_ft=fall["surface_ft"], **lost)
    assert exact is not None
    assert (exact.depth_ft, exact.expression) == (
        fall["expect"]["fall_ft"],
        fall["expect"]["dice"],
    )


# -- R1, R10: reach ------------------------------------------------------------


def test_straight_up_out_of_reach_provokes() -> None:
    case = CASES["F2-straight-up-leaves-reach"]
    r = case["reactor"]
    path = [Point.from_json(p) for p in case["path"]]
    other = Point(coords.parse(r["square"]), r["z_ft"])
    at = flight.leaves_reach_at(
        path, case["mover"]["footprint"], other, r["footprint"], r["reach_ft"]
    )
    assert at == case["expect"]["leaves_reach_at_step"]


def test_the_gap_is_the_larger_of_across_and_up() -> None:
    a = Point(coords.parse("A1"), 0)
    assert flight.gap_ft(a, 1, Point(coords.parse("C1"), 5), 1) == 10
    assert flight.gap_ft(a, 1, Point(coords.parse("B1"), 15), 1) == 15
    # A Large creature's cube reaches 10 ft up.
    assert flight.gap_ft(a, 2, Point(coords.parse("A1"), 15), 1) == 10


# -- spoken and drawn agree (handoff §4) -------------------------------------


def test_spoken_and_drawn_flight_are_one_path() -> None:
    case = CASES["F12-spoken-and-drawn-agree"]
    assert flight.says_flight(case["words"])
    start = Point.from_json(case["start"])
    height = flight.height_from_words(case["words"])
    assert height == 15
    path = flight.canonical_path(
        [coords.parse(s) for s in case["horizontal_route"]],
        start.z_ft,
        case["destination_surface_ft"] + height,
    )
    want = [Point.from_json(p) for p in case["expect"]["path"]]
    assert list(path) == want == [Point.from_json(p) for p in case["drawn"]]


def test_a_climb_taller_than_the_route_finishes_straight_up() -> None:
    path = flight.canonical_path([coords.parse("A1"), coords.parse("B1")], 0, 15)
    assert [(coords.label(p.square), p.z_ft) for p in path] == [
        ("A1", 0),
        ("B1", 5),
        ("B1", 10),
        ("B1", 15),
    ]


@pytest.mark.parametrize(
    ("words", "flies"),
    [
        ("I fly over the pit to E3.", True),
        ("We take off and soar.", True),
        ("I fly up to the balcony.", True),
        ("I watch the bats.", False),
        ("I take off my cloak and walk to the mill door.", False),
        ("I let fly an arrow.", False),
        ("The arrows fly across the yard as I run to H5.", False),
        ("I fly up 20 feet.", True),
        ("I walk to the mill door.", False),
        ("I swat the fly on the table.", False),
        ("I take the Dash action and fly to E5.", True),
        ("I disengage and then soar away.", True),
        ("I shoot and let fly at the goblin.", False),
    ],
)
def test_flight_words(words: str, flies: bool) -> None:
    assert flight.says_flight(words) is flies


def test_land_is_height_zero() -> None:
    assert flight.height_from_words("I land at H9.") == 0
    assert flight.height_from_words("I fly to H9.") is None


# -- Fly Speed sources -------------------------------------------------------


def test_a_recorded_fly_speed_and_its_hover_reach_the_profile() -> None:
    def speed(mode: str, feet: int, hover: bool | None = None) -> Any:
        return SimpleNamespace(mode=SimpleNamespace(value=mode), feet=feet, hover=hover)

    state = SimpleNamespace(
        speeds=(speed("walk", 30), speed("fly", 60, True)),
        ability_scores=SimpleNamespace(strength=10),
        size=None,
    )
    profile = profile_from_state("hero", state)
    assert profile is not None and (profile.fly_ft, profile.hover) == (60, True)
    plain = SimpleNamespace(
        speeds=(speed("walk", 30),), ability_scores=state.ability_scores, size=None
    )
    walker = profile_from_state("hero", plain)
    assert walker is not None and (walker.fly_ft, walker.hover) == (0, False)


# -- the rules read ------------------------------------------------------------


@pytest.mark.parametrize("rule", sorted(flight.PROSE))
def test_each_flight_rule_reads_its_prose_and_is_typed_in_c28(rule: str) -> None:
    record, component, sentence = flight.PROSE[rule]
    text = " ".join(
        (PROSE_DIR / "rules-glossary.md").read_text(encoding="utf-8").split()
    )
    assert sentence in text, rule
    # The selected release types the rule its prose states; C27 typed none.
    typed = [_family(f) for f in oracle_lookup(record, component)]
    assert typed and set(typed) == {"flight_rule"}, (rule, typed)
    assert c27_lookup(record, component) == (), rule


def test_draconic_flight_gives_a_fly_speed_equal_to_speed_while_it_stands() -> None:
    """C28 candidate (test-only facts): standing, the priced profile has a
    Fly Speed equal to the Speed; ended (retracted), none, so a flier aloft
    would fall (R7, ``flight_ended``)."""
    from tests.pipeline.rpg.c28_pending import CANDIDATE

    if not CANDIDATE.exists():
        pytest.skip("the C28 candidate (review lane) is not here")
    from afterworlds.pipeline.rpg.spatial_turn import price_character
    from tests.pipeline.rpg.test_m2_species_active import (
        _after,
        _hero,
        _index,
        _resolve,
        _trait,
    )

    hero = _hero(_index(), "dragonborn")
    flying = _after(hero, _resolve(hero, _trait("draconic_flight")))
    landed = _after(flying, _resolve(flying, _trait("draconic_flight", "end")))
    walker, flier, after = (price_character(c) for c in (hero, flying, landed))
    assert walker is not None and flier is not None and after is not None
    assert walker[0].fly_ft == 0
    assert flier[0].fly_ft == flier[0].walk_ft > 0 and not flier[0].hover
    assert after[0].fly_ft == 0


def test_the_prompt_says_moves_on_the_map_walk() -> None:
    from afterworlds.pipeline.rpg.service import load_adjudication_prompt

    prompt = " ".join(load_adjudication_prompt().split())
    assert "A `creature_move` walks: the map has no heights yet" in prompt
    assert "The Sojourner's own flight on the map is refused the same way" in prompt


# -- R11 forced movement and interruptions -----------------------------------


@pytest.mark.parametrize("n", range(2))
def test_a_creature_pushed_aloft_keeps_its_height(n: int) -> None:
    case = CASES["F13-pushed-aloft"]
    push = case["pushes"][n]
    steps = flight.steps_from_json(_DOC["contract"], push["steps"])
    moved = flight.pushed(steps, _flier(case))
    end = moved[-1] if moved else steps[0].start
    assert end == Point.from_json(push["expect"]["end"])


def test_a_hit_aloft_stops_the_flight_and_prone_brings_it_down() -> None:
    """F14: the ogre's reach is left at point 1; the flight stops there; a
    Prone hit then drops the flier 10 ft (1d6, Prone)."""
    case = CASES["F14-hit-aloft-and-knocked-down"]
    want = case["expect"]
    plan = _price(case)
    _check(plan, want)
    r = case["reactor"]
    at = flight.leaves_reach_at(
        (plan.start, *plan.points),
        1,
        Point(coords.parse(r["square"]), r["z_ft"]),
        r["footprint"],
        r["reach_ft"],
    )
    assert at == want["leaves_reach_at_step"]
    stopped = plan.interrupted(at, "opportunity_attack:ogre")
    assert stopped.end == Point.from_json(want["interrupted"]["end"])
    assert stopped.cost_ft == want["interrupted"]["cost_ft"]
    assert stopped.updates()[0]["z_ft"] == [10, 10]
    fall = flight.flight_loss(
        z_ft=stopped.end.z_ft,
        surface_ft=0,
        cause="prone",
        fly_after=30,
        hover_after=False,
        rules=rules(),
        flight=typed_rules(),
    )
    down = want["knocked_prone"]
    assert fall is not None
    assert (fall.depth_ft, fall.expression, fall.prone) == (
        down["fall_ft"],
        down["dice"],
        down["prone"],
    )
    with pytest.raises(ValueError, match="not a point"):
        plan.interrupted(5, "x")


def test_the_flight_fall_is_recorded_as_every_fall_is() -> None:
    """The fall :func:`flight.flight_loss` reads, once its die is rolled, is
    recorded by :func:`.falls.fall_record`: damage on the sheet and Prone."""
    import json as _json

    from afterworlds.pipeline.rpg import falls
    from tests.pipeline.rpg.test_ac1_contributor_comparison import _character

    fall = flight.flight_loss(
        z_ft=20,
        surface_ft=0,
        cause="flight_ended",
        fly_after=0,
        hover_after=False,
        rules=rules(),
        flight=typed_rules(),
    )
    assert fall is not None
    rolled = dataclasses.replace(fall, raw_rolls=(3, 4), total=7)
    hero = _character({"cls": "classes.fighter", "level": 5, "species": "dragonborn"})
    record, _ = falls.fall_record(rolled, hero, gm_cheating=False)
    facts = _json.loads(record.modifiers_json)
    assert facts["damage"]["taken"] == 7, facts
    assert facts["prone"], facts


# -- passing creatures aloft, as walking does ---------------------------------


def _row(who: dict[str, Any], *, ends_there: bool) -> list[dict[str, Any]]:
    """A1-B1-C1 at 5 ft with *who* at B1 (the flight ending there if
    *ends_there*)."""
    pairs = (("A1", "B1"),) if ends_there else (("A1", "B1"), ("B1", "C1"))
    return [
        {
            "from": {"square": a, "z_ft": 5},
            "to": {"square": b, "z_ft": 5},
            "on_map": True,
            "end_char": ".",
            "wall_crossed": False,
            "corner_blocked": False,
            "surface_ft": 0,
            "headroom": {"kind": "open"},
            "obstacle": None,
            "pit_id": None,
            "occupants": [who] if b == "B1" else [],
        }
        for a, b in pairs
    ]


@pytest.mark.parametrize(
    "n", range(len(CASES["F15-passing-creatures-aloft"]["passes"]))
)
def test_passing_a_creature_aloft_follows_the_walking_rules(n: int) -> None:
    case = CASES["F15-passing-creatures-aloft"]
    p = case["passes"][n]
    who = p["who"]
    mark = frozenset({who["token_id"]})
    flier = dataclasses.replace(
        _flier(case),
        incapacitated=mark if p.get("incapacitated") else frozenset(),
        dead=mark if p.get("dead") else frozenset(),
        through_footprint=p.get("through_footprint", 0),
    )
    known = flight.steps_from_json(
        _DOC["contract"], _row(who, ends_there=p.get("ends_there", False))
    )
    plan = flight.price(known, known, flier, rules())
    assert plan.status == p["expect"]["status"], plan
    if plan.status == "refused":
        assert plan.refused == p["expect"]["refused"]
    else:
        assert plan.cost_ft == p["expect"]["cost_ft"]


def test_a_low_wall_is_flown_over_only_above_its_top() -> None:
    case = CASES["F21-over-a-low-wall"]
    low = [
        dict(s, **{"from": dict(s["from"], z_ft=5), "to": dict(s["to"], z_ft=5)})
        for s in case["steps"]
    ]
    plan = _price(dict(case, steps=low))
    assert (plan.status, plan.refused) == ("refused", WALL)


def test_a_flight_refused_or_asked_about_changes_nothing() -> None:
    for case_id in ("F5-low-ceiling", "F20-unknown-top-asks"):
        plan = _price(CASES[case_id])
        assert plan.updates() == [] and plan.cost_ft == 0
        assert plan.outcome()["movement_spent_ft"] == 0


def test_a_hidden_pit_under_unknown_headroom_is_still_found_not_asked() -> None:
    """R6 indoors with no ceiling recorded: the flier lands on what it
    believes is the floor, so no headroom question, and the pit is found."""
    case = CASES["F4-landing-on-a-hidden-pit"]
    unknown = {"kind": "unknown"}
    plan = _price(
        dict(
            case,
            known_steps=[dict(s, headroom=unknown) for s in case["known_steps"]],
            steps=[dict(s, headroom=unknown) for s in case["steps"]],
        )
    )
    _check(plan, case["expect"])


def test_truth_that_differs_without_a_hidden_thing_fails_closed() -> None:
    case = CASES["F1-take-off-and-climb"]
    truth = _steps(case)
    walled = [dataclasses.replace(truth[0], wall_crossed=True), truth[1]]
    with pytest.raises(ValueError, match="disagree"):
        flight.price(truth, walled, _flier(case), rules())


# -- the meter and a paused flight ------------------------------------------


def test_the_meter_is_the_outcome_and_a_pause_resumes_from_the_record() -> None:
    plan = _price(CASES["F14-hit-aloft-and-knocked-down"])
    out = plan.outcome()
    assert out["movement_spent_ft"] == 10
    assert out["final_position"] == {"square": "J8", "z_ft": 10}
    paused = plan.continuation(revision=7, triggers=[("opportunity_attack:ogre", 1)])
    again = flight.FlightContinuation.load(json.loads(json.dumps(paused.dump())))
    assert again == paused and again.spent_ft == 5
    rest, stop = again.remaining(None)
    assert [coords.label(p.square) for p in rest] == ["I8", "J8"] and stop is None
    assert again.remaining("opportunity_attack:ogre")[1] == 0
    assert again.resumable(Point(coords.parse("I8"), 10))
    # Knocked down (or pushed) meanwhile: the rest of the flight is void.
    assert not again.resumable(Point(coords.parse("I8"), 0))
    with pytest.raises(ValueError, match="another flight contract"):
        flight.FlightContinuation.load(dict(paused.dump(), contract="x"))


def test_a_route_without_heights_never_lands_a_creature_aloft() -> None:
    assert flight.ground_route_refusal(10, 0) == flight.AIRBORNE
    assert flight.ground_route_refusal(0, 0) is None
    assert flight.ground_route_refusal(0, None) == flight.AIRBORNE


# -- climbing early or late ----------------------------------------------------


def _labels(path: Sequence[Point]) -> list[tuple[str, int]]:
    return [(coords.label(p.square), p.z_ft) for p in path]


def test_exact_heights_climb_without_overshooting() -> None:
    a1, b1, c1 = (coords.parse(s) for s in ("A1", "B1", "C1"))
    assert _labels(flight.canonical_path([a1, b1], 0, 3)) == [("A1", 0), ("B1", 3)]
    assert _labels(flight.canonical_path([a1, b1, c1], 0, 10, late=True)) == [
        ("A1", 0),
        ("B1", 5),
        ("C1", 10),
    ]
    assert _labels(flight.canonical_path([a1, b1], 0, 15, late=True)) == [
        ("A1", 0),
        ("A1", 5),
        ("A1", 10),
        ("B1", 15),
    ]


def test_a_climb_that_matters_is_asked_not_assumed() -> None:
    one = _price(CASES["F1-take-off-and-climb"])
    assert not flight.choice_matters(one, one)
    assert flight.choice_matters(one, _price(CASES["F5-low-ceiling"]))
