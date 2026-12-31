"""#231 M2 (hero lane): species traits a map scene can't carry, Cloud's
Jaunt off the map, and a flight interrupted where the flier can't end.

* On a map scene, starting Draconic Flight refuses by name while the scene
  binds no flight geometry (:func:`.flight.bound`, Duet's), before any use or
  Bonus Action is spent; with a geometry answering ``afterworlds.flight/1``
  bound, it starts. Off the map it starts as before.
* Cloud's Jaunt (C28 ``ancestry_benefit`` kind ``teleport``): off the map, a
  Bonus Action and a Giant Ancestry use on the GameMaster's statement of the
  destination; on a map scene it refuses first (no map update teleports).
* Large Form: on a map scene its start refuses first (no map update resizes
  a token); off the map it starts, and a standing one may end anywhere.
* :meth:`.flight.FlightPlan.interrupted` ends on the last point the flier may
  end, along the flown path, at that point's cost.
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import ConditionKind
from afterworlds.mapper import coords
from afterworlds.models.dnd5e_state import ConditionInstance
from afterworlds.models.enums import ConditionVisibility, DiceHandling
from afterworlds.models.rpg import RollProposal
from afterworlds.pipeline.rpg import economy, flight, species_traits
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import RefusalKind
from afterworlds.services.dnd5e_state.coordination import StoredCoordination
from afterworlds.services.dnd5e_state.turn import TurnCharacter
from tests.pipeline.rpg.c28_pending import CANDIDATE
from tests.pipeline.rpg.movement_support import rules
from tests.pipeline.rpg.test_adjudication_service import (
    _STORY_ID,
    _TURN_ID,
    _FakeProvider,
    _make_assembled,
    _make_session,
)
from tests.pipeline.rpg.test_m2_giant_ancestry import _counter, _goliath
from tests.pipeline.rpg.test_m2_martial import Script, _tool_input, _turn
from tests.pipeline.rpg.test_m2_species_active import (
    _after,
    _c27,
    _costs,
    _hero,
    _index,
    _refused,
    _resolve,
    _trait,
)

pytestmark = pytest.mark.skipif(
    not CANDIDATE.exists(), reason="the C28 candidate (review lane) is not here"
)

GA = species_traits.GIANT_ANCESTRY


@pytest.fixture(scope="module")
def typed() -> Any:
    return _index()


class _Geometry:
    """A stand-in answering the contract's shape (Duet's binding seam)."""

    contract = flight.CONTRACT

    def position(self, snap: Any, token_id: str) -> Any:
        return None

    def surface_ft(self, snap: Any, square: Any) -> int | None:
        return 0

    def flight_steps(self, snap: Any, path: Any, footprint: int) -> Any:
        return ()


def _pass(actor: TurnCharacter, proposal: RollProposal, map_flight: bool | None) -> Any:
    """One adjudication pass of *proposal* (the service, as the Turn runs it)."""
    from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService

    document = _turn(actor)
    return RpgAdjudicationPassService(
        adapter=D20RulesSystemAdapter(),
        subject_loader=lambda _story, ref: None,
        coordination_loader=lambda _story: StoredCoordination(_STORY_ID, 1, document),
        bounded_loader=lambda _story, _ref: [],
    ).adjudicate(
        _make_assembled(),
        _make_session(DiceHandling.AI_ROLLS),
        actor,
        Script([]),
        provider=_FakeProvider([_tool_input(proposal)]),
        story_id=_STORY_ID,
        originating_turn_id=_TURN_ID,
        map_flight=map_flight,
    )


def _spent(result: Any, actor: TurnCharacter, suffix: str) -> int:
    (record,) = result.proposals
    found = [
        json.loads(e.value_json)
        for e in record.sheet_effects
        if e.target == "usage_counter"
        and e.subject_id == actor.subject_id
        and json.loads(e.value_json)["counter_id"].endswith(suffix)
    ]
    return found[-1]["expended"] if found else 0


# ---------------------------------------------------------------------------
# The capability read
# ---------------------------------------------------------------------------


def test_only_a_geometry_answering_the_contract_is_bound() -> None:
    assert flight.bound(_Geometry())
    assert not flight.bound(None)
    other = _Geometry()
    other.contract = "afterworlds.flight/0"  # type: ignore[misc]
    assert not flight.bound(other)
    partial = _Geometry()
    partial.flight_steps = None  # type: ignore[assignment,method-assign]
    assert not flight.bound(partial)


# ---------------------------------------------------------------------------
# Draconic Flight on a map scene (the pass)
# ---------------------------------------------------------------------------


def test_on_a_map_with_no_flight_bound_the_start_refuses_and_spends_nothing(
    typed: Any,
) -> None:
    hero = _hero(typed, "dragonborn")
    before = hero.stored.state.model_dump_json()
    _refused(
        lambda: _pass(hero, _trait("draconic_flight"), False),
        RefusalKind.UNSUPPORTED_CAPABILITY,
        "flying isn't on the map yet",
    )
    assert hero.stored.state.model_dump_json() == before


@pytest.mark.parametrize(
    "map_flight", [None, flight.bound(_Geometry())], ids=["off_map", "bound"]
)
def test_off_the_map_or_with_flight_bound_it_starts(
    typed: Any, map_flight: bool | None
) -> None:
    hero = _hero(typed, "dragonborn")
    result = _pass(hero, _trait("draconic_flight"), map_flight)
    assert _spent(result, hero, "draconic_flight") == 1
    (record,) = result.proposals
    assert economy.BONUS_ACTION in [u.key for u in record.turn_uses]


def test_on_a_map_ending_or_timing_a_flight_is_unchanged(typed: Any) -> None:
    hero = _hero(typed, "dragonborn")
    flying = _after(hero, _resolve(hero, _trait("draconic_flight")))
    result = _pass(flying, _trait("draconic_flight", "end"), False)
    (record,) = result.proposals
    assert not species_traits.flying(_after(flying, record))


def test_a_standing_flight_is_not_refused_by_the_map_guard(typed: Any) -> None:
    # Other traits' starts pass the guard.
    species_traits.refuse_on_map([_trait("adrenaline_rush")], False)


# ---------------------------------------------------------------------------
# Large Form: no map update resizes a token (large-form-interface.md)
# ---------------------------------------------------------------------------


def _large_goliath(typed: Any) -> TurnCharacter:
    from tests.pipeline.rpg.test_m2_giant_ancestry import ancestry

    made = _hero(typed, "goliath", sub="classes.fighter.champion")
    state = ancestry(made.stored.state, "stone_giant")
    return dataclasses.replace(
        made, stored=dataclasses.replace(made.stored, state=state)
    )


def test_on_a_map_large_form_refuses_before_any_spend(typed: Any) -> None:
    hero = _large_goliath(typed)
    before = hero.stored.state.model_dump_json()
    grow = _trait("large_form", space_for_size=True)
    for map_flight in (False, True):
        _refused(
            lambda m=map_flight: _pass(hero, grow, m),
            RefusalKind.UNSUPPORTED_CAPABILITY,
            "growing isn't on the map yet",
        )
    assert hero.stored.state.model_dump_json() == before
    # Off the map it starts as before: its use and Bonus Action spent.
    result = _pass(hero, grow, None)
    assert _spent(result, hero, "large_form") == 1
    (record,) = result.proposals
    assert economy.BONUS_ACTION in [u.key for u in record.turn_uses]
    assert species_traits.size(_after(hero, record)) is not None


def test_on_a_map_a_standing_large_form_can_still_end(typed: Any) -> None:
    """The way back to the token's size is never refused on a map."""
    hero = _large_goliath(typed)
    large = _after(hero, _resolve(hero, _trait("large_form", space_for_size=True)))
    result = _pass(large, _trait("large_form", "end"), False)
    (record,) = result.proposals
    assert species_traits.size(_after(large, record)) is None


# ---------------------------------------------------------------------------
# Cloud's Jaunt
# ---------------------------------------------------------------------------


def _jaunt(**fields: Any) -> RollProposal:
    return _trait("clouds_jaunt", **{"jaunt_destination": True, **fields})


def test_cloud_s_jaunt_spends_its_bonus_action_and_a_use(typed: Any) -> None:
    cloud = _goliath(typed, "cloud_giant")
    record = _resolve(cloud, _jaunt())
    assert _counter(record.sheet_effects, cloud)["expended"] == 1
    assert _costs(cloud, _jaunt()) == [economy.BONUS_ACTION]
    told = json.loads(record.modifiers_json)
    assert (told["benefit"], told["distance_ft"], told["result"]) == (
        "clouds_jaunt",
        30,
        "teleported",
    )
    # Nothing stands: no effect beyond the counter.
    assert [e.target for e in record.sheet_effects] == ["usage_counter"]
    # Its two uses (Proficiency Bonus 2), then none left.
    once = _after(cloud, record)
    twice = _after(once, _resolve(once, _jaunt()))
    _refused(
        lambda: _resolve(twice, _jaunt()),
        RefusalKind.INVALID_SELECTION,
        "no use of Giant Ancestry is left",
    )


def test_cloud_s_jaunt_needs_the_destination_statement(typed: Any) -> None:
    cloud = _goliath(typed, "cloud_giant")
    _refused(
        lambda: _resolve(cloud, _jaunt(jaunt_destination=False)),
        RefusalKind.INVALID_SELECTION,
        "unoccupied space the character can see within 30 feet",
    )
    _refused(
        lambda: _resolve(cloud, _trait("clouds_jaunt")),
        RefusalKind.INVALID_SELECTION,
        "jaunt_destination is the GameMaster's statement",
    )
    _refused(
        lambda: _resolve(
            _hero(typed, "dragonborn"),
            _trait("draconic_flight", jaunt_destination=True),
        ),
        RefusalKind.INVALID_SELECTION,
        "jaunt_destination is the GameMaster's statement",
    )


def test_cloud_s_jaunt_is_the_cloud_giant_s_and_c28_s_alone(typed: Any) -> None:
    _refused(
        lambda: _resolve(_goliath(typed, "fire_giant"), _jaunt()),
        RefusalKind.INVALID_SELECTION,
        "is Fire's Burn, not Cloud's Jaunt",
    )
    _refused(
        lambda: _resolve(_goliath(_c27(), "cloud_giant"), _jaunt()),
        RefusalKind.UNSUPPORTED_CAPABILITY,
        "types no limited uses",
    )
    _refused(
        lambda: _resolve(_hero(typed, "dragonborn"), _jaunt()),
        RefusalKind.INVALID_SELECTION,
        "has no Giant Ancestry",
    )
    _refused(
        lambda: _resolve(
            _goliath(typed, "cloud_giant"),
            _trait("clouds_jaunt", "end", jaunt_destination=True),
        ),
        RefusalKind.INVALID_SELECTION,
        "taken, not standing",
    )


def _gripped(subject: Any, by: Any) -> Any:
    """*subject* Grappled by *by*."""
    from afterworlds.pipeline.rpg.mastery import reference

    grip = ConditionInstance(
        instance_id=f"grip-{by.subject_id}",
        condition=ConditionKind.GRAPPLED,
        visibility=ConditionVisibility.VISIBLE,
        referent=reference(by),
    )
    state = subject.stored.state.model_copy(update={"conditions": (grip,)})
    return dataclasses.replace(
        subject, stored=dataclasses.replace(subject.stored, state=state)
    )


def _ref(subject: Any) -> Any:
    from afterworlds.models.rpg import SubjectRef

    kind = "character" if isinstance(subject, TurnCharacter) else "creature"
    return SubjectRef(kind=kind, subject_id=subject.subject_id)


def _cleared(record: Any, subject: Any) -> list[str]:
    return [
        json.loads(e.value_json)["instance_id"]
        for e in record.sheet_effects
        if e.operation == "clear_condition" and e.subject_id == subject.subject_id
    ]


def test_a_jaunt_beyond_the_grapplers_range_ends_the_grapple(typed: Any) -> None:
    from tests.pipeline.rpg.test_weapon_attacks import _creature

    wolf = _creature()
    held = _gripped(_goliath(typed, "cloud_giant"), wolf)
    subjects = {("creature", str(wolf.subject_id)): wolf}
    # Unstated: whether the destination leaves the wolf's range is unknown.
    _refused(
        lambda: _resolve(held, _jaunt(), subjects=subjects),
        RefusalKind.MISSING_STATE,
        "jaunt_out_of_reach",
    )
    gone = _resolve(held, _jaunt(jaunt_out_of_reach=(_ref(wolf),)), subjects=subjects)
    assert _cleared(gone, held) == [f"grip-{wolf.subject_id}"]
    told = json.loads(gone.modifiers_json)["grapples_ended"]
    assert [g["grappled"] for g in told] == [str(held.subject_id)]
    # Stated within range (empty): the grapple stays; the jaunt still spends.
    kept = _resolve(held, _jaunt(jaunt_out_of_reach=()), subjects=subjects)
    assert _cleared(kept, held) == []
    assert _counter(kept.sheet_effects, held)["expended"] == 1


def test_a_jaunt_out_of_reach_ends_the_goliaths_own_grapple(typed: Any) -> None:
    from tests.pipeline.rpg.test_weapon_attacks import _creature

    cloud = _goliath(typed, "cloud_giant")
    wolf = _gripped(_creature(), cloud)
    subjects = {("creature", str(wolf.subject_id)): wolf}
    gone = _resolve(cloud, _jaunt(jaunt_out_of_reach=(_ref(wolf),)), subjects=subjects)
    assert _cleared(gone, wolf) == [f"grip-{cloud.subject_id}"]
    # Naming a creature in no grapple with the Goliath, or twice, refuses.
    other = _creature()
    _refused(
        lambda: _resolve(
            cloud,
            _jaunt(jaunt_out_of_reach=(_ref(other),)),
            subjects={**subjects, ("creature", str(other.subject_id)): other},
        ),
        RefusalKind.INVALID_SELECTION,
        "only creatures in a grapple",
    )
    _refused(
        lambda: _resolve(
            cloud, _jaunt(jaunt_out_of_reach=(_ref(wolf),) * 2), subjects=subjects
        ),
        RefusalKind.INVALID_SELECTION,
        "each once",
    )
    _refused(
        lambda: _resolve(cloud, _jaunt(jaunt_out_of_reach=(_ref(wolf),))),
        RefusalKind.INVALID_SELECTION,
        "in no grapple",
    )


def test_on_a_map_cloud_s_jaunt_refuses_before_any_spend(typed: Any) -> None:
    cloud = _goliath(typed, "cloud_giant")
    for map_flight in (False, True):
        _refused(
            lambda m=map_flight: _pass(cloud, _jaunt(), m),  # type: ignore[misc]
            RefusalKind.UNSUPPORTED_CAPABILITY,
            "teleporting isn't on the map yet",
        )
    assert _spent(_pass(cloud, _jaunt(), None), cloud, "giant_ancestry") == 1


# ---------------------------------------------------------------------------
# A flight interrupted where the flier can't end
# ---------------------------------------------------------------------------


def _step(a: str, b: str, z: int, *occupants: str) -> dict[str, Any]:
    return {
        "from": {"square": a, "z_ft": z},
        "to": {"square": b, "z_ft": z},
        "on_map": True,
        "end_char": ".",
        "wall_crossed": False,
        "corner_blocked": False,
        "surface_ft": 0,
        "headroom": {"kind": "open"},
        "obstacle": None,
        "pit_id": None,
        "occupants": [
            {"token_id": o, "side": "party", "z_ft": z, "footprint": 1}
            for o in occupants
        ],
    }


def _plan(*shared: int) -> flight.FlightPlan:
    """A flight 10 ft up from B2 along row 2 to F2, allies aloft at the
    points numbered in *shared* (1 is C2)."""
    squares = ["B2", "C2", "D2", "E2", "F2"]
    steps = flight.steps_from_json(
        flight.CONTRACT,
        [
            _step(a, b, 10, *((f"ally{i}",) if i in shared else ()))
            for i, (a, b) in enumerate(zip(squares, squares[1:], strict=False), 1)
        ],
    )
    hero = flight.Flier("hero", 60, False, 1, "party", spent_ft=0)
    plan = flight.price(steps, steps, hero, rules())
    assert plan.status == "completed" and plan.cost_ft == 20
    return plan


def test_an_interruption_in_an_ally_s_space_ends_on_the_last_free_point() -> None:
    plan = _plan(2, 3)  # D2 and E2 aloft are allies'
    stopped = plan.interrupted(3, "opportunity_attack:ogre")  # leaving E2
    assert stopped.end == flight.Point(coords.parse("C2"), 10)  # a prefix, no jump
    assert stopped.cost_ft == 5 <= plan.costs[2]
    (move,) = stopped.updates()
    assert move["route"] == ["B2", "C2"] and move["z_ft"] == [10, 10]
    assert stopped.outcome()["movement_spent_ft"] == 5


def test_an_interruption_with_every_point_shared_ends_where_it_started() -> None:
    plan = _plan(1, 2)
    stopped = plan.interrupted(2, "opportunity_attack:ogre")
    assert stopped.end == plan.start and stopped.cost_ft == 0
    assert stopped.updates() == []


def test_an_interruption_at_a_free_point_is_unchanged() -> None:
    plan = _plan(2)
    stopped = plan.interrupted(1, "opportunity_attack:ogre")
    assert stopped.end == plan.points[0] and stopped.cost_ft == 5


def test_a_plan_without_its_endings_refuses_to_be_interrupted() -> None:
    plan = dataclasses.replace(_plan(), ends=())
    with pytest.raises(ValueError, match="no ending for each point"):
        plan.interrupted(1, "x")
