"""Schema 34 families (CRD Issue 15d, raw candidate C22): a character's sheet
grants. ``speed_grant`` (species Speed, Wood Elf, Climber, Roving),
``speed_increase`` (Fast Movement, Unarmored Movement, Roving),
``damage_response_grant`` (standing, conditional and rest-selected Resistance)
and ``condition_save_advantage`` (Dwarven Resilience).

Covers the payload boundary, the intrinsic invariants, schema legality,
placement and the relational ``chosen`` check, on the payloads the candidate
types and on wrong versions of them.
"""

from __future__ import annotations

from typing import Any

import pytest

from afterworlds.ingestion.mechanical.models import ComponentHandling
from afterworlds.ingestion.mechanical.representation import (
    ComponentDraft,
    MalformedFactPayloadError,
    RecordDraft,
    RecordKind,
    RepresentationDraft,
    fact_from_payload,
    fact_invariant_violations,
    fact_payload,
    post_schema_3_violations,
)
from afterworlds.ingestion.mechanical.schema_lift import (
    SCHEMA_33_VERSION,
    SCHEMA_34_VERSION,
)
from afterworlds.ingestion.mechanical.validation import (
    feature_effect_placement_violations,
    validate_representation,
)
from tests.ingestion.mechanical.conftest import bound_corpus, build_ledger


def _chosen(record_key: str, component_key: str, option: str) -> dict[str, Any]:
    return {
        "choice": {"record_key": record_key, "component_key": component_key},
        "option": option,
    }


def _grant(**over: Any) -> dict[str, Any]:
    return {
        "family": "damage_response_grant",
        "response": "resistance",
        "scope": "specific",
        "damage_type": "poison",
        "except_types": [],
        "authority": "standing",
        "while_in": [],
        "chosen": None,
        "selected_after": [],
        **over,
    }


#: Dwarf (character-origins.md:166): "Speed: 30 feet".
SPECIES_SPEED: dict[str, Any] = {
    "family": "speed_grant",
    "mode": "walk",
    "feet": 30,
    "equal_to_speed": False,
    "chosen": None,
}
#: Wood Elf (:222): "Your Speed increases to 35 feet."
WOOD_ELF = {
    **SPECIES_SPEED,
    "feet": 35,
    "chosen": _chosen("character_origins.elf", "elven_lineage", "wood_elf"),
}
#: Thief Climber (classes.md:7072): "You gain a Climb Speed equal to your Speed."
CLIMBER = {**SPECIES_SPEED, "mode": "climb", "feet": None, "equal_to_speed": True}
#: Fast Movement (classes.md:296): "Your speed increases by 10 feet while you
#: aren't wearing Heavy armor."
FAST_MOVEMENT: dict[str, Any] = {
    "family": "speed_increase",
    "feet": 10,
    "feet_by_level": [],
    "not_wearing": ["heavy"],
    "not_wielding_shield": False,
}
#: Unarmored Movement (:5093), the Monk Features column.
UNARMORED_MOVEMENT: dict[str, Any] = {
    "family": "speed_increase",
    "feet": None,
    "feet_by_level": [
        {"level": level, "bonus": 10 + 5 * ((level - 2) // 4)} for level in range(2, 21)
    ],
    "not_wearing": ["light", "medium", "heavy"],
    "not_wielding_shield": True,
}
#: Dwarven Resilience (character-origins.md:172): "You have Resistance to
#: Poison damage."
DWARVEN_RESISTANCE = _grant()
#: "You also have Advantage on saving throws you make to avoid or end the
#: Poisoned condition."
DWARVEN_SAVE: dict[str, Any] = {
    "family": "condition_save_advantage",
    "state": "advantage",
    "condition": "poisoned",
}
#: Dragonborn Damage Resistance (:156), the Black row of Draconic Ancestry.
DRAGONBORN_BLACK = _grant(
    damage_type="acid",
    chosen=_chosen("character_origins.dragonborn", "draconic_ancestry", "black"),
)
#: Boon of the Night Spirit Shadowy Form (feats.md:173).
NIGHT_SPIRIT = _grant(
    scope="all",
    damage_type=None,
    except_types=["psychic", "radiant"],
    authority="conditional",
    while_in=["dim_light", "darkness"],
)
#: Fiendish Resilience (classes.md:9725), the Acid option.
FIENDISH_ACID = _grant(
    damage_type="acid",
    authority="rest_selected",
    chosen=_chosen(
        "classes.warlock.fiend_patron.fiendish_resilience",
        "fiendish_resilience",
        "acid",
    ),
    selected_after=["short_rest", "long_rest"],
)
ALL = [
    SPECIES_SPEED,
    WOOD_ELF,
    CLIMBER,
    FAST_MOVEMENT,
    UNARMORED_MOVEMENT,
    DWARVEN_RESISTANCE,
    DWARVEN_SAVE,
    DRAGONBORN_BLACK,
    NIGHT_SPIRIT,
    FIENDISH_ACID,
]
IDS = [
    "species-speed",
    "wood-elf",
    "climber",
    "fast-movement",
    "unarmored-movement",
    "dwarven-resistance",
    "dwarven-save",
    "dragonborn-black",
    "night-spirit",
    "fiendish-acid",
]


@pytest.mark.parametrize("payload", ALL, ids=IDS)
def test_each_payload_round_trips_and_is_schema_34_only(
    payload: dict[str, Any],
) -> None:
    fact = fact_from_payload(payload)
    assert fact_invariant_violations(fact) == ()
    assert fact_payload(fact) == payload
    assert post_schema_3_violations(fact, SCHEMA_34_VERSION) == []
    assert post_schema_3_violations(fact, SCHEMA_33_VERSION)


@pytest.mark.parametrize(
    ("payload", "needle"),
    [
        ({**SPECIES_SPEED, "feet": 0}, "below its least"),
        ({**SPECIES_SPEED, "equal_to_speed": True}, "exactly one of"),
        ({**CLIMBER, "equal_to_speed": False}, "exactly one of"),
        ({**CLIMBER, "mode": "walk"}, "never Walk"),
        ({**FAST_MOVEMENT, "feet": 0}, "below its least"),
        (
            {**FAST_MOVEMENT, "feet_by_level": UNARMORED_MOVEMENT["feet_by_level"]},
            "exactly one of",
        ),
        ({**FAST_MOVEMENT, "feet": None}, "exactly one of"),
        (
            {
                **UNARMORED_MOVEMENT,
                "feet_by_level": UNARMORED_MOVEMENT["feet_by_level"][::-1],
            },
            "each level once, ascending",
        ),
        ({**FAST_MOVEMENT, "not_wearing": ["heavy", "light"]}, "armor category"),
        ({**FAST_MOVEMENT, "not_wearing": ["heavy", "heavy"]}, "armor category"),
        ({**DWARVEN_RESISTANCE, "damage_type": None}, "exactly when its scope"),
        ({**NIGHT_SPIRIT, "damage_type": "fire"}, "exactly when its scope"),
        ({**DWARVEN_RESISTANCE, "except_types": ["fire"]}, "qualify all damage"),
        ({**NIGHT_SPIRIT, "except_types": ["radiant", "psychic"]}, "type order"),
        ({**NIGHT_SPIRIT, "while_in": []}, "exactly when conditional"),
        ({**NIGHT_SPIRIT, "while_in": ["darkness", "dim_light"]}, "in order"),
        ({**DWARVEN_RESISTANCE, "while_in": ["darkness"]}, "exactly when cond"),
        ({**FIENDISH_ACID, "selected_after": []}, "exactly when rest-selected"),
        (
            {**FIENDISH_ACID, "selected_after": ["long_rest", "short_rest"]},
            "rest order",
        ),
        ({**DWARVEN_RESISTANCE, "selected_after": ["long_rest"]}, "rest-selected"),
        ({**FIENDISH_ACID, "chosen": None}, "names the option it is"),
        (
            {
                **DRAGONBORN_BLACK,
                "chosen": {**DRAGONBORN_BLACK["chosen"], "option": "Black"},
            },
            "lower snake case",
        ),
    ],
    ids=[
        "speed-zero",
        "speed-feet-and-equal",
        "speed-neither",
        "equal-walk",
        "increase-zero",
        "increase-both",
        "increase-neither",
        "levels-descending",
        "armor-order",
        "armor-repeated",
        "specific-untyped",
        "all-typed",
        "exceptions-on-specific",
        "exceptions-order",
        "conditional-without-light",
        "light-order",
        "standing-with-light",
        "rest-selected-without-rest",
        "rest-order",
        "standing-with-rest",
        "rest-selected-unchosen",
        "option-case",
    ],
)
def test_a_wrong_shape_is_refused(payload: dict[str, Any], needle: str) -> None:
    findings = fact_invariant_violations(fact_from_payload(payload))
    assert any(needle in f for f in findings), findings


@pytest.mark.parametrize(
    "payload",
    [
        {**SPECIES_SPEED, "mode": "teleport"},
        {**FAST_MOVEMENT, "not_wearing": ["shield"]},
        {**DWARVEN_RESISTANCE, "authority": "always"},
        {**NIGHT_SPIRIT, "while_in": ["bright_light"]},
        {**DWARVEN_SAVE, "condition": "sleepy"},
        {k: v for k, v in DWARVEN_RESISTANCE.items() if k != "authority"},
        {k: v for k, v in SPECIES_SPEED.items() if k != "chosen"},
        {**WOOD_ELF, "chosen": {"option": "wood_elf"}},
    ],
    ids=[
        "bad-mode",
        "bad-armor",
        "bad-authority",
        "bad-illumination",
        "bad-condition",
        "authority-required",
        "chosen-required",
        "choice-required",
    ],
)
def test_a_malformed_payload_does_not_build(payload: dict[str, Any]) -> None:
    with pytest.raises((MalformedFactPayloadError, ValueError, KeyError, TypeError)):
        fact = fact_from_payload(payload)
        assert not fact_invariant_violations(fact)


@pytest.mark.parametrize("payload", ALL, ids=IDS)
def test_a_grant_sits_only_on_a_species_class_feature_or_feat(
    payload: dict[str, Any],
) -> None:
    fact = fact_from_payload(payload)
    for kind in (RecordKind.SPECIES, RecordKind.CLASS_FEATURE, RecordKind.FEAT):
        assert feature_effect_placement_violations([fact, fact], kind, "c x/y") == []
    for kind in (RecordKind.CREATURE, RecordKind.GENERAL_RULE, RecordKind.SPELL, None):
        assert feature_effect_placement_violations([fact], kind, "component x/y") == [
            f"component x/y: {payload['family']} sits only on a species, class "
            "feature or feat"
        ]


def _chosen_findings(*components: tuple[str, str, list[dict[str, Any]]]) -> list[str]:
    """Relational findings about a grant's ``chosen`` component."""
    draft = RepresentationDraft(
        records=tuple(
            RecordDraft(semantic_key=k, kind=RecordKind.SPECIES)
            for k in sorted({c[0] for c in components})
        ),
        components=tuple(
            ComponentDraft(
                record_key=record,
                semantic_key=component,
                handling=ComponentHandling.MIXED,
                facts=tuple(fact_from_payload(p) for p in payloads),
            )
            for record, component, payloads in components
        ),
        prose_bindings=(),
        relationships=(),
        references=(),
        provenance=(),
    )
    found = validate_representation(draft, build_ledger(), bound_corpus())
    return [f for f in found if ".chosen names" in f]


DRAGONBORN = "character_origins.dragonborn"


def test_a_chosen_option_names_a_component_of_this_release() -> None:
    held = (DRAGONBORN, "damage_resistance", [DRAGONBORN_BLACK])
    assert (
        _chosen_findings((DRAGONBORN, "draconic_ancestry", [SPECIES_SPEED]), held) == []
    )
    (finding,) = _chosen_findings(held)
    assert finding == (
        f"component {DRAGONBORN}/damage_resistance: damage_response_grant.chosen "
        f"names {DRAGONBORN}/draconic_ancestry, which is no component of this "
        "release"
    )
