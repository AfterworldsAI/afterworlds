"""Schema 37 families (CRD Issue 15d, recorded C25).

C25 records the GameMaster's Heroic Inspiration award, the Paladin auras and
Mindless Rage, as these families:

- ``heroic_inspiration_award``: the GameMaster's award;
- ``feature_aura``, ``aura_save_bonus`` and ``aura_benefit_exclusivity``:
  Aura of Protection;
- ``aura_size_replacement``: Aura Expansion;
- ``aura_condition_immunity``: Aura of Courage and Aura of Devotion;
- ``condition_immunity_while_active``: Mindless Rage.

The payloads are the eight the recorded C25 candidate
(``review-15d-m1/candidate-c25/c25.json``) types, written out literally. The
tests cover the payload boundary, the intrinsic invariants, schema legality
and placement, on those payloads and on wrong versions of them.
"""

from __future__ import annotations

from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import (
    RecordKind,
    fact_from_payload,
    fact_invariant_violations,
    fact_payload,
    post_schema_3_violations,
)
from afterworlds.ingestion.mechanical.schema_lift import (
    SCHEMA_36_VERSION,
    SCHEMA_37_VERSION,
)
from afterworlds.ingestion.mechanical.validation import (
    feature_effect_placement_violations,
)

_AURA_OF_PROTECTION = {
    "component_key": "aura_of_protection",
    "record_key": "classes.paladin.aura_of_protection",
}
#: Playing the Game: "Your GM can give you Heroic Inspiration for a variety of
#: reasons."
AWARD: dict[str, Any] = {"family": "heroic_inspiration_award"}
#: Aura of Protection (classes.md:5623): "a 10-foot Emanation ... inactive
#: while you have the Incapacitated condition."
AURA: dict[str, Any] = {
    "family": "feature_aura",
    "emanation_ft": 10,
    "inactive_while_holder_has": "incapacitated",
}
#: "a bonus to saving throws equal to your Charisma modifier (minimum bonus of
#: +1)."
SAVE_BONUS: dict[str, Any] = {
    "family": "aura_save_bonus",
    "modifier": "charisma",
    "minimum": 1,
}
#: "a creature can benefit from only one Aura of Protection at a time; the
#: creature chooses which aura while in them."
EXCLUSIVITY: dict[str, Any] = {
    "family": "aura_benefit_exclusivity",
    "at_most": 1,
    "beneficiary_chooses": True,
}
#: Aura Expansion: "Your Aura of Protection is now a 30-foot Emanation."
EXPANSION: dict[str, Any] = {
    "family": "aura_size_replacement",
    "of": _AURA_OF_PROTECTION,
    "emanation_ft": 30,
}
#: Aura of Courage (classes.md:5635): Immunity to the Frightened condition.
COURAGE: dict[str, Any] = {
    "family": "aura_condition_immunity",
    "condition": "frightened",
    "aura": _AURA_OF_PROTECTION,
}
#: Aura of Devotion (classes.md:5978): Immunity to the Charmed condition.
DEVOTION: dict[str, Any] = {**COURAGE, "condition": "charmed"}
#: Mindless Rage (classes.md:361): "Immunity to the Charmed and Frightened
#: conditions while your Rage is active."
MINDLESS_RAGE: dict[str, Any] = {
    "family": "condition_immunity_while_active",
    "conditions": ["charmed", "frightened"],
    "while_active": {"component_key": "rage", "record_key": "classes.barbarian.rage"},
}

#: The eight schema-37-only payloads C25 types.
ALL = [
    AWARD,
    AURA,
    SAVE_BONUS,
    EXCLUSIVITY,
    EXPANSION,
    COURAGE,
    DEVOTION,
    MINDLESS_RAGE,
]
IDS = [
    "award",
    "aura",
    "save-bonus",
    "exclusivity",
    "expansion",
    "courage",
    "devotion",
    "mindless-rage",
]


@pytest.mark.parametrize("payload", ALL, ids=IDS)
def test_each_payload_round_trips_and_is_schema_37_only(
    payload: dict[str, Any],
) -> None:
    fact = fact_from_payload(payload)
    assert fact_invariant_violations(fact) == ()
    assert fact_payload(fact) == payload
    assert post_schema_3_violations(fact, SCHEMA_37_VERSION) == []
    assert post_schema_3_violations(fact, SCHEMA_36_VERSION)


@pytest.mark.parametrize(
    "payload",
    [
        {**AURA, "emanation_ft": 0},
        {**SAVE_BONUS, "minimum": 0},
        {**EXCLUSIVITY, "at_most": 0},
        {**EXPANSION, "emanation_ft": 0},
        {**MINDLESS_RAGE, "conditions": []},
        {**MINDLESS_RAGE, "conditions": ["frightened", "charmed"]},
        {**MINDLESS_RAGE, "conditions": ["charmed", "charmed"]},
    ],
    ids=[
        "aura-zero",
        "bonus-minimum-zero",
        "at-most-zero",
        "expansion-zero",
        "no-conditions",
        "conditions-reversed",
        "condition-twice",
    ],
)
def test_a_wrong_shape_is_refused(payload: dict[str, Any]) -> None:
    assert fact_invariant_violations(fact_from_payload(payload))


@pytest.mark.parametrize(
    "payload",
    [{**AWARD, "reason": "heroic"}, {**AURA, "radius_ft": 10}],
    ids=["award-field", "aura-field"],
)
def test_an_unknown_field_is_refused_at_the_payload_boundary(
    payload: dict[str, Any],
) -> None:
    with pytest.raises(ValueError):
        fact_from_payload(payload)


def _facts(*payloads: dict[str, Any]) -> list[object]:
    return [fact_from_payload(p) for p in payloads]


def test_aura_of_protection_is_placed_once_on_a_class_feature() -> None:
    facts = _facts(AURA, SAVE_BONUS, EXCLUSIVITY)
    assert not feature_effect_placement_violations(
        facts, RecordKind.CLASS_FEATURE, "aura"
    )
    assert feature_effect_placement_violations(facts, RecordKind.SPECIES, "aura")
    assert feature_effect_placement_violations(
        [*facts, fact_from_payload(AURA)], RecordKind.CLASS_FEATURE, "aura"
    )


@pytest.mark.parametrize("payload", [SAVE_BONUS, EXCLUSIVITY], ids=["bonus", "only"])
def test_an_aura_benefit_sits_beside_its_feature_aura(payload: dict[str, Any]) -> None:
    findings = feature_effect_placement_violations(
        _facts(payload), RecordKind.CLASS_FEATURE, "aura"
    )
    assert any("beside the feature_aura" in f for f in findings), findings


@pytest.mark.parametrize(
    "payload",
    [EXPANSION, COURAGE, MINDLESS_RAGE],
    ids=["expansion", "courage", "mindless-rage"],
)
def test_the_referring_families_are_placed_once_on_a_class_feature(
    payload: dict[str, Any],
) -> None:
    fact = fact_from_payload(payload)
    name = payload["family"]
    assert not feature_effect_placement_violations(
        [fact], RecordKind.CLASS_FEATURE, name
    )
    assert feature_effect_placement_violations([fact], RecordKind.GENERAL_RULE, name)
    assert feature_effect_placement_violations(
        [fact, fact], RecordKind.CLASS_FEATURE, name
    )


def test_the_award_is_placed_once_on_a_general_rule() -> None:
    award = fact_from_payload(AWARD)
    assert not feature_effect_placement_violations(
        [award], RecordKind.GENERAL_RULE, "award"
    )
    assert feature_effect_placement_violations(
        [award], RecordKind.CLASS_FEATURE, "award"
    )
    assert feature_effect_placement_violations(
        [award, award], RecordKind.GENERAL_RULE, "award"
    )
