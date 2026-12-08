"""Schema 27 families (CRD Issue 15d, raw candidate C15): each class's printed
Primary Ability and the multiclass entry prerequisite.

Covers the payload boundary, the intrinsic invariants, schema legality and
the relational rules, on the candidate's own 13 payloads (read from its file
at its pinned digest; none is retyped here) and on wrong versions of them.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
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
    SCHEMA_26_VERSION,
    SCHEMA_27_VERSION,
)
from afterworlds.ingestion.mechanical.validation import validate_representation
from tests.ingestion.mechanical.conftest import bound_corpus, build_ledger

C15 = Path(__file__).parents[3] / "review-15d-m1/candidate-c15/c15.json"
C15_SHA256 = "658afc8ef8c88f959a6006246c46b8699aabe8264bd02af549ed4788b265c318"  # noqa: E501  # pragma: allowlist secret
_DATA = C15.read_bytes()
assert hashlib.sha256(_DATA).hexdigest() == C15_SHA256, "C15 is not the pinned one"
ROWS: list[dict[str, Any]] = json.loads(_DATA)["facts"]
BY_CLASS = {
    r["record_key"]: r["fact"]
    for r in ROWS
    if r["fact"]["family"] == "class_primary_ability"
}
(RULE,) = [r["fact"] for r in ROWS if r["fact"]["family"] == "multiclass_prerequisite"]
FIGHTER = BY_CLASS["classes.fighter"]
MONK = BY_CLASS["classes.monk"]


def test_the_candidate_keeps_each_printed_connective() -> None:
    assert len(BY_CLASS) == 12
    assert FIGHTER == {
        "family": "class_primary_ability",
        "any_of": ["strength", "dexterity"],
        "all_of": [],
    }
    assert (
        MONK["all_of"]
        == BY_CLASS["classes.ranger"]["all_of"]
        == [
            "dexterity",
            "wisdom",
        ]
    )
    assert BY_CLASS["classes.paladin"]["all_of"] == ["strength", "charisma"]
    assert sum(len(f["all_of"]) == 1 for f in BY_CLASS.values()) == 8
    assert RULE == {
        "family": "multiclass_prerequisite",
        "minimum_score": 13,
        "of_new_class": True,
        "of_current_classes": True,
    }


@pytest.mark.parametrize("row", ROWS, ids=[r["record_key"] for r in ROWS])
def test_every_candidate_payload_round_trips_and_is_schema_27_only(
    row: dict[str, Any],
) -> None:
    fact = fact_from_payload(row["fact"])
    assert fact_invariant_violations(fact) == ()
    assert fact_payload(fact) == row["fact"]
    assert post_schema_3_violations(fact, SCHEMA_27_VERSION) == []
    assert post_schema_3_violations(fact, SCHEMA_26_VERSION)


@pytest.mark.parametrize(
    ("payload", "needle"),
    [
        ({**FIGHTER, "any_of": [], "all_of": []}, "exactly one"),
        ({**FIGHTER, "all_of": ["wisdom"]}, "exactly one"),
        ({**FIGHTER, "any_of": ["strength"]}, "at least two"),
        ({**MONK, "all_of": ["wisdom", "wisdom"]}, "at most once"),
        ({**RULE, "minimum_score": 0}, "below its least source-valid value"),
        (
            {**RULE, "of_new_class": False, "of_current_classes": False},
            "new or the current",
        ),
    ],
    ids=["neither", "both", "one-member-choice", "duplicate", "score-0", "nobody"],
)
def test_a_wrong_shape_is_refused(payload: dict[str, Any], needle: str) -> None:
    findings = fact_invariant_violations(fact_from_payload(payload))
    assert any(needle in f for f in findings), findings


@pytest.mark.parametrize(
    "payload",
    [
        {**FIGHTER, "any_of": ["strength", "speed"]},
        {**FIGHTER, "any_of": "strength or dexterity"},
        {**RULE, "minimum_score": "13"},
        {**RULE, "applies_at_level_1": True},
        {k: v for k, v in RULE.items() if k != "of_current_classes"},
    ],
)
def test_a_malformed_payload_does_not_build(payload: dict[str, Any]) -> None:
    with pytest.raises((MalformedFactPayloadError, ValueError, KeyError, TypeError)):
        fact_from_payload(payload)


def _findings(*placed: tuple[str, RecordKind, str, dict[str, Any]]) -> list[str]:
    """Relational findings for facts placed on (record, kind, component)."""
    held: dict[tuple[str, str], list[Any]] = {}
    kinds: dict[str, RecordKind] = {}
    for record, kind, component, payload in placed:
        kinds[record] = kind
        held.setdefault((record, component), []).append(fact_from_payload(payload))
    draft = RepresentationDraft(
        records=tuple(RecordDraft(semantic_key=k, kind=v) for k, v in kinds.items()),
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
    found = validate_representation(draft, build_ledger(), bound_corpus())
    # The relational rules' own findings; provenance findings that merely name
    # the ``prerequisites`` component are not theirs.
    return [
        f
        for f in found
        if "class_primary_ability" in f or f.startswith("multiclass_prerequisite:")
    ]


CLASS, RULES = RecordKind.CLASS, RecordKind.CHARACTER_CREATION
EVERY = [(k, CLASS, "core_traits", f) for k, f in BY_CLASS.items()]
THE_RULE = ("character_creation.multiclassing", RULES, "prerequisites", RULE)


def test_the_candidate_placement_is_relationally_clean() -> None:
    assert _findings(*EVERY, THE_RULE) == []


def test_a_class_states_its_primary_ability_at_most_once() -> None:
    placed, counted = _findings(
        *EVERY, ("classes.monk", CLASS, "class_features", FIGHTER), THE_RULE
    )
    assert "classes.monk/class_features" in placed and "sits only on" in placed
    assert "record classes.monk: states 2" in counted and "at most one" in counted


def test_a_primary_ability_sits_only_on_a_class_core_traits() -> None:
    found = _findings(
        ("classes.monk", CLASS, "progression", MONK),
        ("character_creation.multiclassing", RULES, "prerequisites", FIGHTER),
    )
    assert len(found) == 2 and all("sits only on" in f for f in found), found


def test_a_release_states_the_prerequisite_at_most_once() -> None:
    (finding,) = _findings(
        THE_RULE, ("character_creation.multiclassing", RULES, "proficiencies", RULE)
    )
    assert "stated 2 times" in finding and "at most once" in finding


def test_a_refused_fact_is_never_read_relationally() -> None:
    bad = {**MONK, "all_of": ["wisdom", "wisdom"]}
    assert fact_invariant_violations(fact_from_payload(bad))
    assert _findings(("classes.monk", CLASS, "core_traits", MONK)) == []
    assert (
        _findings(
            ("classes.monk", CLASS, "core_traits", MONK),
            ("classes.monk", CLASS, "core_traits", bad),
        )
        == []
    )
