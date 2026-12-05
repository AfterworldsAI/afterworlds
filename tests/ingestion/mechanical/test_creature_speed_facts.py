"""Schema 23 ``creature_speed`` fields (#211 M2b3c, raw candidate C10).

The five omit-when-unset fields on :class:`CreatureSpeedFact`: ``hover`` and
the four conditions on when a speed applies (``form``, ``variant``,
``minimum_spell_level``, ``gamemaster_choice``). Covers the intrinsic
invariants (manifested, inside the schema hash), the payload boundary, schema
legality and the relational rule. Shaped on the printed speeds of the vampire,
werebear, Giant Insect, Otherworldly Steed and Swarm of Insects.
"""

from __future__ import annotations

from typing import Any

import pytest

from afterworlds.ingestion.mechanical.models import ComponentHandling
from afterworlds.ingestion.mechanical.representation import (
    ComponentDraft,
    CreatureSize,
    CreatureSizeFact,
    CreatureSpeedFact,
    MalformedFactPayloadError,
    MechanicalFact,
    MovementMode,
    RecordDraft,
    RecordKind,
    RepresentationDraft,
    fact_from_payload,
    fact_invariant_violations,
    fact_key,
    fact_payload,
    post_schema_3_violations,
)
from afterworlds.ingestion.mechanical.schema_lift import (
    SCHEMA_22_VERSION,
    SCHEMA_23_VERSION,
)
from afterworlds.ingestion.mechanical.validation import (
    _validate_creature_speeds,
    validate_representation,
)
from tests.ingestion.mechanical.conftest import bound_corpus, build_ledger


def _speed(mode: str, feet: int, **fields: object) -> dict[str, Any]:
    return {"family": "creature_speed", "mode": mode, "feet": feet, **fields}


PRINTED = {
    "walk": _speed("walk", 40),
    "hover": _speed("fly", 90, hover=True),
    "mist-form": _speed("fly", 20, form="mist", hover=True),
    "bear-form": _speed("climb", 30, form="bear"),
    "wasp": _speed("fly", 40, variant="wasp"),
    "level-4": _speed("fly", 60, minimum_spell_level=4),
    "gm-choice": _speed("climb", 20, gamemaster_choice=True),
}


@pytest.mark.parametrize("payload", list(PRINTED.values()), ids=list(PRINTED))
def test_round_trip(payload: dict[str, Any]) -> None:
    fact = fact_from_payload(payload)
    assert type(fact) is CreatureSpeedFact
    assert fact_invariant_violations(fact) == ()
    assert fact_payload(fact) == payload


def test_an_unconditioned_speed_keeps_its_schema_3_payload_and_key() -> None:
    """Every new field is omitted when unset, so a plain speed's canonical
    payload, and the fact key derived from it, are what schema 3 wrote."""
    fact = CreatureSpeedFact(MovementMode.WALK, 30)
    assert fact_payload(fact) == {
        "family": "creature_speed",
        "mode": "walk",
        "feet": 30,
    }
    assert fact_key(fact) == fact_key(fact_from_payload(_speed("walk", 30)))


@pytest.mark.parametrize(
    "fields",
    [
        pytest.param({"hover": False}, id="hover-false"),
        pytest.param({"gamemaster_choice": False}, id="choice-false"),
        pytest.param({"form": None, "variant": None}, id="names-null"),
        pytest.param({"minimum_spell_level": None}, id="level-null"),
    ],
)
def test_a_field_at_its_default_reads_as_absent(fields: dict[str, object]) -> None:
    fact = fact_from_payload(_speed("walk", 30, **fields))
    assert fact == CreatureSpeedFact(MovementMode.WALK, 30)
    assert fact_payload(fact) == _speed("walk", 30)


@pytest.mark.parametrize(
    "payload",
    [
        pytest.param(_speed("walk", 40, hover=True), id="hover-on-walk"),
        pytest.param(_speed("swim", 40, hover=True), id="hover-on-swim"),
        pytest.param(
            _speed("fly", 40, variant="wasp", minimum_spell_level=4),
            id="two-conditions",
        ),
        pytest.param(
            _speed("fly", 40, form="bat", gamemaster_choice=True), id="form-and-choice"
        ),
        pytest.param(_speed("fly", 60, minimum_spell_level=0), id="level-0"),
        pytest.param(_speed("fly", 60, minimum_spell_level=10), id="level-10"),
        pytest.param(_speed("walk", 40, form=""), id="empty-form"),
        pytest.param(_speed("walk", 40, form="Wolf"), id="capital-form"),
        pytest.param(_speed("walk", 40, variant=" wasp"), id="padded-variant"),
    ],
)
def test_an_illegal_speed_is_refused(payload: dict[str, Any]) -> None:
    assert fact_invariant_violations(fact_from_payload(payload)), payload


@pytest.mark.parametrize(
    "payload",
    [
        pytest.param(_speed("fly", 40, hover="yes"), id="string-hover"),
        pytest.param(_speed("fly", 40, hover=1), id="int-hover"),
        pytest.param(_speed("walk", 40, form=7), id="int-form"),
        pytest.param(_speed("fly", 60, minimum_spell_level="4"), id="string-level"),
        pytest.param(_speed("fly", 60, minimum_spell_level=True), id="bool-level"),
        pytest.param(_speed("climb", 20, gamemaster_choice="gm"), id="string-choice"),
        pytest.param(_speed("walk", 40, size="large"), id="extra-key"),
    ],
)
def test_a_malformed_payload_does_not_build(payload: dict[str, Any]) -> None:
    with pytest.raises(MalformedFactPayloadError):
        fact_from_payload(payload)


@pytest.mark.parametrize("name", [k for k in PRINTED if k != "walk"])
def test_schema_22_cannot_state_the_new_fields(name: str) -> None:
    """The field registry refuses each under 22 and admits it under 23."""
    fact = fact_from_payload(PRINTED[name])
    assert post_schema_3_violations(fact, SCHEMA_22_VERSION)
    assert post_schema_3_violations(fact, SCHEMA_23_VERSION) == []


def test_a_plain_speed_is_legal_under_schema_22() -> None:
    fact = fact_from_payload(PRINTED["walk"])
    assert post_schema_3_violations(fact, SCHEMA_22_VERSION) == []


# --- the relational rule ---------------------------------------------------

LARGE = CreatureSizeFact(sizes=(CreatureSize.LARGE,))
WALK = CreatureSpeedFact(MovementMode.WALK, 30)
BEAR_WALK = CreatureSpeedFact(MovementMode.WALK, 40, form="bear")
BEAR_CLIMB = CreatureSpeedFact(MovementMode.CLIMB, 30, form="bear")
CHOICE_CLIMB = CreatureSpeedFact(MovementMode.CLIMB, 20, gamemaster_choice=True)
CHOICE_FLY = CreatureSpeedFact(MovementMode.FLY, 20, gamemaster_choice=True)


def _draft(*facts: MechanicalFact, kind: RecordKind = RecordKind.CREATURE) -> Any:
    component = ComponentDraft(
        record_key="monsters.werebear.werebear",
        semantic_key="werebear",
        handling=ComponentHandling.STRUCTURED,
        facts=facts,
    )
    return RepresentationDraft(
        records=(RecordDraft(semantic_key=component.record_key, kind=kind),),
        components=(component,),
        prose_bindings=(),
        relationships=(),
        references=(),
        provenance=(),
    )


def test_a_profile_with_a_true_form_and_a_beast_form_validates() -> None:
    """Werebear: Speed 30 ft., and 40 ft. and Climb 30 ft. in bear form. The
    two walking Speeds are in different scopes, so neither is a duplicate."""
    assert _validate_creature_speeds(_draft(LARGE, WALK, BEAR_WALK, BEAR_CLIMB)) == []


def test_a_gamemasters_choice_of_two_validates() -> None:
    assert (
        _validate_creature_speeds(_draft(LARGE, WALK, CHOICE_CLIMB, CHOICE_FLY)) == []
    )


def test_a_mode_twice_in_one_scope_is_refused() -> None:
    (finding,) = _validate_creature_speeds(
        _draft(LARGE, WALK, CreatureSpeedFact(MovementMode.WALK, 40))
    )
    assert "twice in one scope" in finding
    (finding,) = _validate_creature_speeds(
        _draft(
            LARGE,
            WALK,
            BEAR_WALK,
            CreatureSpeedFact(MovementMode.WALK, 50, form="bear"),
        )
    )
    assert "twice in one scope" in finding


def test_a_choice_of_one_is_refused() -> None:
    (finding,) = _validate_creature_speeds(_draft(LARGE, WALK, CHOICE_CLIMB))
    assert "at least two" in finding


def test_a_non_creature_record_is_refused() -> None:
    (finding,) = _validate_creature_speeds(_draft(LARGE, WALK, kind=RecordKind.SPELL))
    assert "only on a creature profile" in finding


def test_a_creature_component_without_a_size_is_refused() -> None:
    (finding,) = _validate_creature_speeds(_draft(WALK))
    assert "only on a creature profile" in finding


def test_refused_structure_is_never_read_relationally() -> None:
    """A refused speed is not counted; a refused size leaves the profile
    unjudged."""
    hover_walk = CreatureSpeedFact(MovementMode.WALK, 40, hover=True)
    assert fact_invariant_violations(hover_walk)
    assert _validate_creature_speeds(_draft(LARGE, WALK, hover_walk)) == []
    assert _validate_creature_speeds(_draft(CreatureSizeFact(sizes=()), WALK)) == []


def test_the_rule_runs_inside_validate_representation() -> None:
    """Wired into the candidate validation path, not only callable."""

    def findings(draft: RepresentationDraft) -> list[str]:
        found = validate_representation(draft, build_ledger(), bound_corpus())
        return [f for f in found if "speed" in f]

    assert findings(_draft(LARGE, WALK)) == []
    assert findings(_draft(WALK))
    assert findings(_draft(LARGE, WALK, CHOICE_CLIMB))
