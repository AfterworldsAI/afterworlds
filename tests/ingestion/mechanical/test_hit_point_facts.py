"""Schema 25 families (CRD Issue 15d, raw candidate C13): the rules a
character's Hit Point maximum is computed from.

Covers the payload boundary, the intrinsic invariants, schema legality and
the relational rules, on the candidate's own 43 payloads (read from its file
at its pinned digest; none is retyped here) and on wrong versions of them.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.models import ComponentHandling
from afterworlds.ingestion.mechanical.representation import (
    ComponentDraft,
    DieSize,
    HitPointDieFact,
    MalformedFactPayloadError,
    MechanicalFact,
    RecordDraft,
    RecordKind,
    RepresentationDraft,
    fact_from_payload,
    fact_invariant_violations,
    fact_payload,
    post_schema_3_violations,
)
from afterworlds.ingestion.mechanical.schema_lift import (
    SCHEMA_24_VERSION,
    SCHEMA_25_VERSION,
)
from afterworlds.ingestion.mechanical.validation import validate_representation
from tests.ingestion.mechanical.conftest import bound_corpus, build_ledger

C13 = Path(__file__).parents[3] / "review-15d-m1/candidate-c13/c13.json"
C13_SHA256 = "d0b0bb4c92f4a20b3b2af350c2b729b75dd95cdefec666cdde5fda2479710221"  # noqa: E501  # pragma: allowlist secret
_DATA = C13.read_bytes()
assert hashlib.sha256(_DATA).hexdigest() == C13_SHA256, "C13 is not the pinned one"
ROWS: list[dict[str, Any]] = json.loads(_DATA)["facts"]


def _one(family: str, **where: object) -> dict[str, Any]:
    (row,) = (
        r["fact"]
        for r in ROWS
        if r["fact"]["family"] == family
        and all(r["fact"][k] == v for k, v in where.items())
    )
    return dict(row)


GAIN = _one("level_hit_point_gain")
MULTICLASS = _one("multiclass_hit_points")
FIGHTER_1 = _one("class_hit_points", when="level_1", class_key="classes.fighter")
PER_SORCERER_LEVEL = _one("hit_point_maximum_increase", class_key="classes.sorcerer")
PER_MODIFIER_POINT = _one("hit_point_maximum_increase", modifier="constitution")


def test_the_candidate_states_43_facts_in_five_families() -> None:
    assert Counter(r["fact"]["family"] for r in ROWS) == {
        "hit_point_die": 12,
        "class_hit_points": 24,
        "level_hit_point_gain": 1,
        "hit_point_maximum_increase": 5,
        "multiclass_hit_points": 1,
    }


@pytest.mark.parametrize("row", ROWS, ids=[str(i) for i in range(len(ROWS))])
def test_every_candidate_payload_round_trips_and_is_schema_25_only(
    row: dict[str, Any],
) -> None:
    fact = fact_from_payload(row["fact"])
    assert fact_invariant_violations(fact) == ()
    assert fact_payload(fact) == row["fact"]
    assert post_schema_3_violations(fact, SCHEMA_25_VERSION) == []
    assert post_schema_3_violations(fact, SCHEMA_24_VERSION)


def test_the_gain_minimum_is_one_and_the_fixed_value_stands_in_for_the_roll() -> None:
    """Owner Decision 2026-12-07: the one typed minimum governs a gained
    level whether it is rolled or fixed, so no second minimum is typed."""
    assert (GAIN["minimum_total"], GAIN["or_fixed_value"]) == (1, True)
    assert [r for r in ROWS if "minimum_total" in r["fact"]] == [
        r for r in ROWS if r["fact"]["family"] == "level_hit_point_gain"
    ]


@pytest.mark.parametrize(
    ("payload", "needle"),
    [
        ({**FIGHTER_1, "base": 0}, "below"),
        ({**GAIN, "minimum_total": 0}, "below"),
        ({**MULTICLASS, "level_1_hit_points_at_character_level": 0}, "below"),
        ({**PER_SORCERER_LEVEL, "amount": 0}, "below"),
        ({**PER_SORCERER_LEVEL, "per": "once"}, "only with level_gained"),
        ({**PER_MODIFIER_POINT, "modifier": None}, "modifier is stated exactly"),
        ({**PER_SORCERER_LEVEL, "modifier": "constitution"}, "modifier is stated"),
    ],
)
def test_an_illegal_fact_is_refused(payload: dict[str, Any], needle: str) -> None:
    findings = fact_invariant_violations(fact_from_payload(payload))
    assert any(needle in f for f in findings), findings


@pytest.mark.parametrize(
    "payload",
    [
        {"family": "hit_point_die", "die": "d7"},
        {"family": "hit_point_die", "die": "d10", "per_level": True},
        {**FIGHTER_1, "when": "level_2"},
        {**FIGHTER_1, "base": "10"},
        {**GAIN, "roll": "d20"},
        {k: v for k, v in GAIN.items() if k != "minimum_total"},
        {**PER_SORCERER_LEVEL, "per": "long_rest"},
        {**MULTICLASS, "level_1_hit_points_at_character_level": None},
    ],
)
def test_a_malformed_payload_does_not_build(payload: dict[str, Any]) -> None:
    with pytest.raises((MalformedFactPayloadError, ValueError, KeyError)):
        fact_from_payload(payload)


def _draft(
    *placed: tuple[str, str, dict[str, Any] | MechanicalFact],
    kinds: dict[str, RecordKind] | None = None,
) -> RepresentationDraft:
    """Facts placed on (record, component), on class records unless *kinds*
    says otherwise."""
    held: dict[tuple[str, str], list[MechanicalFact]] = {}
    for record, component, fact in placed:
        held.setdefault((record, component), []).append(
            fact_from_payload(fact) if isinstance(fact, dict) else fact
        )
    records = {"classes.fighter", "classes.sorcerer", *(k[0] for k in held)}
    return RepresentationDraft(
        records=tuple(
            RecordDraft(semantic_key=r, kind=(kinds or {}).get(r, RecordKind.CLASS))
            for r in sorted(records)
        ),
        components=tuple(
            ComponentDraft(
                record_key=record,
                semantic_key=component,
                handling=ComponentHandling.STRUCTURED,
                facts=tuple(facts),
            )
            for (record, component), facts in held.items()
        ),
        prose_bindings=(),
        relationships=(),
        references=(),
        provenance=(),
    )


def _findings(draft: RepresentationDraft, needle: str) -> list[str]:
    found = validate_representation(draft, build_ledger(), bound_corpus())
    return [f for f in found if needle in f]


D10 = HitPointDieFact(die=DieSize.D10)
RULES = {"rules": RecordKind.CHARACTER_CREATION}


def test_a_die_sits_once_on_a_class_records_core_traits() -> None:
    assert _findings(_draft(("classes.fighter", "core_traits", D10)), "hit_point") == []
    (finding,) = _findings(
        _draft(("classes.fighter", "second_wind", D10)), "hit_point_die"
    )
    assert "only on a class record's core_traits" in finding
    (finding,) = _findings(
        _draft(("rules", "core_traits", D10), kinds=RULES), "hit_point_die"
    )
    assert "only on a class record's core_traits" in finding
    d8 = dataclasses.replace(D10, die=DieSize.D8)
    twice = _draft(
        ("classes.fighter", "core_traits", D10), ("classes.fighter", "core_traits", d8)
    )
    (finding,) = _findings(twice, "hit_point_die")
    assert "at most one" in finding


def test_a_table_row_names_a_class_record_once_per_table() -> None:
    row = ("rules", "hit_points", FIGHTER_1)
    assert _findings(_draft(row, kinds=RULES), "class_hit_points") == []
    fixed = ("rules", "fixed", {**FIGHTER_1, "when": "level_gained_fixed", "base": 6})
    assert _findings(_draft(row, fixed, kinds=RULES), "class_hit_points") == []
    (finding,) = _findings(
        _draft(
            ("rules", "hit_points", {**FIGHTER_1, "class_key": "rules"}), kinds=RULES
        ),
        "class_hit_points",
    )
    assert "not a class record of this draft" in finding
    (finding,) = _findings(
        _draft(
            ("rules", "hit_points", {**FIGHTER_1, "class_key": "classes.rogue"}),
            kinds=RULES,
        ),
        "class_hit_points",
    )
    assert "not a class record of this draft" in finding
    again = ("rules", "elsewhere", {**FIGHTER_1, "base": 12})
    (finding,) = _findings(_draft(row, again, kinds=RULES), "class_hit_points")
    assert "at most one" in finding


def test_an_increase_naming_a_class_names_a_class_record() -> None:
    held = ("feature", "resilience", PER_SORCERER_LEVEL)
    kinds = {"feature": RecordKind.CLASS_FEATURE}
    assert _findings(_draft(held, kinds=kinds), "hit_point_maximum_increase") == []
    (finding,) = _findings(
        _draft(
            ("feature", "resilience", {**PER_SORCERER_LEVEL, "class_key": "feature"}),
            kinds=kinds,
        ),
        "hit_point_maximum_increase",
    )
    assert "not a class record of this draft" in finding


@pytest.mark.parametrize("payload", [GAIN, MULTICLASS], ids=["gain", "multiclass"])
def test_the_gain_rule_and_the_multiclass_rule_are_stated_once_in_a_release(
    payload: dict[str, Any],
) -> None:
    family = payload["family"]
    assert _findings(_draft(("rules", "a", payload), kinds=RULES), family) == []
    (finding,) = _findings(
        _draft(("rules", "a", payload), ("rules", "b", payload), kinds=RULES), family
    )
    assert "at most once" in finding


def test_a_refused_fact_is_never_read_relationally() -> None:
    bad = fact_from_payload({**PER_SORCERER_LEVEL, "per": "once", "class_key": "x"})
    assert fact_invariant_violations(bad)
    assert _findings(_draft(("classes.fighter", "core_traits", bad)), "names") == []
