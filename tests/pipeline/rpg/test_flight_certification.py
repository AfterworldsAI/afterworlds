"""#231 M2 (#267): certification of a Sojourner's flight on the selected C29.

The Sojourner's own move is no manifest operation, and ``creature_move``'s pin
governs a GameMaster creature's walk alone (no flight record), so a hero's
flight certifies its own pinned set where it is consumed
(``capability.certify_flight``): the walking procedure it rides on
(``movement.CITATIONS``) and every component of Flying, Fly Speed and Hover.
The hero's path reads it in ``spatial_turn.price_character`` (a Fly Speed on
uncertified authority may not fly; a walk is unaffected) and at the loss
site (``SpatialTurnService.aloft_fall``: neither staying up nor falling is
decided on it). Altered facts are built as a projection builds them
(``fact_key`` of the new payload), so they move the pin as a real change does.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
from typing import Any
from uuid import uuid4

import pytest

from afterworlds.ingestion.mechanical.representation import fact_key
from afterworlds.mapper import coords, fixture
from afterworlds.mapper.views import player_snapshot
from afterworlds.pipeline.rpg import flight
from afterworlds.pipeline.rpg.capability import (
    ADAPTER_VERSION,
    CERTIFIED_RELEASE,
    FLIGHT_FINGERPRINT,
    FLIGHT_RECORDS,
    MANIFEST,
    MANIFEST_VERSION,
    AdjudicationRefusal,
    Operation,
    RefusalKind,
    _governing,
    certify,
    certify_flight,
    flight_governing,
)
from afterworlds.pipeline.rpg.falls import fall_from, fall_record, fall_stored
from afterworlds.pipeline.rpg.movement import CITATIONS, FallRoll, MoveIntent, walk
from afterworlds.pipeline.rpg.spatial_turn import (
    FLIGHT_UNCERTIFIED,
    flight_authorities,
    price_character,
)
from afterworlds.services.dnd5e_state.authority import (
    AuthorityIndex,
    component_schema_id,
)
from tests.pipeline.rpg.c28_pending import CANDIDATE
from tests.pipeline.rpg.test_bounded_checks import _with_component
from tests.pipeline.rpg.test_c23_certification import _without
from tests.services.dnd5e_state.builders import real_index

COMPONENTS = [("glossary.flying", "falling"), ("glossary.fly_speed", "fly_speed_use")]
COMPONENTS.append(("glossary.hover", "hovering"))
_ids = [r.split(".")[1] for r, _ in COMPONENTS]


def _refused(kind: RefusalKind, call: Any, *args: Any) -> str:
    with pytest.raises(AdjudicationRefusal) as caught:
        call(*args)
    assert caught.value.kind is kind, caught.value
    return caught.value.detail


def _overridden(index: AuthorityIndex, record: str, component: str) -> AuthorityIndex:
    return _with_component(index, record, component, supplied_by_override_id="house")


def _flip(fact: Any) -> Any:
    """*fact* with its first boolean field negated."""
    for field in dataclasses.fields(fact):
        value = getattr(fact, field.name)
        if isinstance(value, bool):
            return dataclasses.replace(fact, **{field.name: not value})
    raise AssertionError(f"no boolean field on {type(fact).__name__}")


def _altered(index: AuthorityIndex, record: str, component: str) -> AuthorityIndex:
    """No override: a release whose first flight fact here says otherwise,
    keyed by its payload as a projection keys it."""
    [held] = [
        c for c in index.records[record].components if c.semantic_key == component
    ]
    first, *rest = held.facts
    changed = _flip(first.fact)
    swapped = dataclasses.replace(first, fact=changed, fact_key=fact_key(changed))
    return _with_component(index, record, component, facts=(swapped, *rest))


# -- the pinned set -------------------------------------------------------------


def test_the_flight_set_certifies_on_the_selected_release() -> None:
    index = real_index()
    assert certify_flight(index) == {
        "manifest_version": MANIFEST_VERSION,
        "adapter_version": ADAPTER_VERSION,
        "rules": "flight",
        "package_uuid": str(CERTIFIED_RELEASE[0]),
        "release_version": CERTIFIED_RELEASE[1],
        "projection_uuid": str(CERTIFIED_RELEASE[2]),
        "override_set_uuid": str(index.binding.override_set_uuid),
        "fingerprint": FLIGHT_FINGERPRINT,
    }


def test_the_pin_recomputes_from_the_binding_independently() -> None:
    """Not through ``_fingerprint``: the walk's cited components, then every
    component of the three flight records, each by its schema id."""
    index = real_index()
    entries = []
    for record, component in dict.fromkeys(CITATIONS.values()):
        found = index.component(record, component)
        assert found is not None, (record, component)
        entries.append([record, component, component_schema_id(found)])
    for record in FLIGHT_RECORDS:
        for c in index.records[record].components:
            entries.append([record, c.semantic_key, component_schema_id(c)])
    encoded = json.dumps(sorted(entries), separators=(",", ":"))
    assert hashlib.sha256(encoded.encode("utf-8")).hexdigest() == FLIGHT_FINGERPRINT


def test_the_set_is_the_walk_and_every_flight_record_the_flight_reads() -> None:
    index = real_index()
    governed = set(flight_governing(index))
    assert set(CITATIONS.values()) <= governed
    assert {r for r, _, _ in flight.PROSE.values()} == set(FLIGHT_RECORDS)
    assert {flight._FALLING, flight._HOVERING, flight._FLY_SPEED} <= governed
    assert governed == set(CITATIONS.values()) | set(COMPONENTS)


def test_creature_moves_pin_governs_no_flight_record() -> None:
    """Why the hero needs its own set: ``creature_move`` (which walks) reads
    no flight record, so an override of one leaves it certified."""
    index = real_index()
    assert not {r for r, _ in _governing(index, Operation.CREATURE_MOVE)} & set(
        FLIGHT_RECORDS
    )
    for part in COMPONENTS:
        changed = _overridden(index, *part)
        cert = certify(Operation.CREATURE_MOVE, changed)
        assert cert.fingerprint == MANIFEST[Operation.CREATURE_MOVE].fingerprint
        _refused(RefusalKind.INCOMPATIBLE_CERTIFICATION, certify_flight, changed)


@pytest.mark.parametrize("part", COMPONENTS, ids=_ids)
def test_an_overridden_altered_or_removed_flight_rule_is_not_certified(
    part: tuple[str, str],
) -> None:
    index = real_index()
    detail = _refused(
        RefusalKind.INCOMPATIBLE_CERTIFICATION,
        certify_flight,
        _overridden(index, *part),
    )
    assert detail.startswith("a flight's rules differ")
    _refused(
        RefusalKind.INCOMPATIBLE_CERTIFICATION, certify_flight, _altered(index, *part)
    )
    # Every component of the record governs: one removed changes the set.
    _refused(
        RefusalKind.INCOMPATIBLE_CERTIFICATION,
        certify_flight,
        _without(index, *part),
    )
    # The record itself removed is missing authority.
    records = {k: v for k, v in index.records.items() if k != part[0]}
    gone = dataclasses.replace(index, records=records)
    _refused(RefusalKind.MISSING_AUTHORITY, certify_flight, gone)


def test_a_changed_walking_rule_is_not_certified_for_a_flight() -> None:
    changed = _overridden(real_index(), *CITATIONS["entering_a_square"])
    _refused(RefusalKind.INCOMPATIBLE_CERTIFICATION, certify_flight, changed)


def test_another_release_refuses_the_flight() -> None:
    index = real_index()
    stale = dataclasses.replace(
        index,
        binding=index.binding.model_copy(
            update={"mechanical_projection_uuid": uuid4()}
        ),
    )
    detail = _refused(RefusalKind.INCOMPATIBLE_CERTIFICATION, certify_flight, stale)
    assert "a flight's rules" in detail


def test_an_override_of_a_rule_no_flight_reads_leaves_it_certified() -> None:
    changed = _overridden(real_index(), "play.d20_tests", "heroic_inspiration")
    assert certify_flight(changed)["fingerprint"] == FLIGHT_FINGERPRINT


# -- the hero's path: price_character, then walk -> flown --------------------------


@pytest.fixture()
def dragonborn() -> Any:
    """A level 5 Dragonborn whose Draconic Flight stands, on the selected
    release (the flight play rig's own character)."""
    if not CANDIDATE.exists():
        pytest.skip("the C28 candidate (review lane) is not here")
    from tests.pipeline.orchestrator.test_flight_play_turn import _dragonborn

    return _dragonborn()


def _on(hero: Any, index: AuthorityIndex) -> Any:
    return dataclasses.replace(hero, index=index)


def _priced(hero: Any) -> Any:
    priced = price_character(hero)
    assert priced is not None
    profile, rules = priced
    return dataclasses.replace(profile, token_id=fixture.HERO), rules


def _moved(hero: Any, *squares: str, z_ft: tuple[int, ...] | None = None) -> Any:
    profile, rules = _priced(hero)
    truth = fixture.build()
    route = tuple(coords.parse(s) for s in squares)
    return walk(
        truth,
        player_snapshot(truth),
        profile,
        rules,
        MoveIntent(route=route, z_ft=z_ft),
    )


def test_a_standing_flight_on_certified_authority_flies(dragonborn: Any) -> None:
    profile, _ = _priced(dragonborn)
    assert profile.fly_ft == profile.walk_ft > 0
    assert profile.flight_held is None
    assert flight_authorities(dragonborn) == {
        "rules:flight": FLIGHT_FINGERPRINT,
        "species:character_origins.dragonborn": flight_authorities(dragonborn)[
            "species:character_origins.dragonborn"
        ],
    }
    assert _moved(dragonborn, "B5", "B5", z_ft=(0, 5)).refused is None


@pytest.mark.parametrize("change", ["override", "altered"])
@pytest.mark.parametrize("part", COMPONENTS, ids=_ids)
def test_a_changed_flight_rule_refuses_the_flight_and_not_the_walk(
    dragonborn: Any, part: tuple[str, str], change: str
) -> None:
    index = dragonborn.index
    changed = (_overridden if change == "override" else _altered)(index, *part)
    hero = _on(dragonborn, changed)
    profile, _ = _priced(hero)
    assert profile.flight_held == FLIGHT_UNCERTIFIED
    assert profile.held is None
    assert profile.walk_ft == _priced(dragonborn)[0].walk_ft
    assert _moved(hero, "B5", "B5", z_ft=(0, 5)).refused == FLIGHT_UNCERTIFIED
    assert _moved(hero, "B5", "C5").refused is None


def test_an_overridden_draconic_flight_flies_nowhere(dragonborn: Any) -> None:
    """The Fly Speed's own source: an override of the trait refuses the
    flight (its species record is certified per read)."""
    changed = _overridden(
        dragonborn.index, "character_origins.dragonborn", "draconic_flight"
    )
    hero = _on(dragonborn, changed)
    _refused(RefusalKind.INCOMPATIBLE_CERTIFICATION, flight_authorities, hero)
    assert _moved(hero, "B5", "B5", z_ft=(0, 5)).refused is not None


# -- the fall from flight lost: its record -------------------------------------


def _fall(**kw: Any) -> FallRoll:
    return FallRoll(depth_ft=5, expression="", raw_rolls=(), total=0, prone=False, **kw)


def test_a_fall_from_flight_records_what_the_flight_was_certified_on(
    dragonborn: Any,
) -> None:
    authorities = tuple(sorted(flight_authorities(dragonborn).items()))
    fallen = _fall(flight=authorities)
    record, _ = fall_record(fallen, dragonborn, gm_cheating=False)
    assert json.loads(record.modifiers_json)["flight"] == dict(authorities)
    assert fall_from(fall_stored(fallen)) == fallen
    # Any other fall reads as before: no key, stored as before.
    plain, _ = fall_record(_fall(), dragonborn, gm_cheating=False)
    assert "flight" not in json.loads(plain.modifiers_json)
    assert "flight" not in fall_stored(_fall())
