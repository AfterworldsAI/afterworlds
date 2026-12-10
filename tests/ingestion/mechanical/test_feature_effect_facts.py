"""Schema 29 families (CRD Issue 15d, raw candidate C17): how long Rage lasts
(``effect_lasts``) and Primal Knowledge's Strength option while Rage is
active (``check_ability_option``).

Covers the payload boundary, the intrinsic invariants, schema legality and the
relational rules, on the payloads the candidate types and on wrong versions of
them.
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
    SCHEMA_28_VERSION,
    SCHEMA_29_VERSION,
)
from afterworlds.ingestion.mechanical.validation import validate_representation
from tests.ingestion.mechanical.conftest import bound_corpus, build_ledger

#: Rage: "The Rage lasts until the end of your next turn".
RAGE_LASTS: dict[str, Any] = {
    "family": "effect_lasts",
    "duration": {"until": "end_of_turn", "turn": "next", "turn_of": "subject"},
}
#: Primal Knowledge: "you can make it as a Strength check ... Acrobatics,
#: Intimidation, Perception, Stealth, or Survival", while Rage is active.
PRIMAL_STRENGTH: dict[str, Any] = {
    "family": "check_ability_option",
    "ability": "strength",
    "skills": ["acrobatics", "intimidation", "perception", "stealth", "survival"],
    "while_active": {"record_key": "classes.barbarian.rage", "component_key": "rage"},
}
RAGE, PRIMAL = "classes.barbarian.rage", "classes.barbarian.primal_knowledge"


@pytest.mark.parametrize("payload", [RAGE_LASTS, PRIMAL_STRENGTH])
def test_each_payload_round_trips_and_is_schema_29_only(
    payload: dict[str, Any],
) -> None:
    fact = fact_from_payload(payload)
    assert fact_invariant_violations(fact) == ()
    assert fact_payload(fact) == payload
    assert post_schema_3_violations(fact, SCHEMA_29_VERSION) == []
    assert post_schema_3_violations(fact, SCHEMA_28_VERSION)


@pytest.mark.parametrize(
    ("payload", "needle"),
    [
        (
            {
                **RAGE_LASTS,
                "duration": {**RAGE_LASTS["duration"], "until": "end_of_day"},
            },
            "not of a day",
        ),
        ({**PRIMAL_STRENGTH, "skills": []}, "at least one skill"),
        (
            {**PRIMAL_STRENGTH, "skills": ["stealth", "acrobatics"]},
            "in alphabetical order",
        ),
        (
            {**PRIMAL_STRENGTH, "skills": ["stealth", "stealth"]},
            "each skill once",
        ),
        (
            {**PRIMAL_STRENGTH, "skills": ["athletics", "stealth"]},
            "already governs",
        ),
    ],
    ids=["day-edge", "no-skill", "unordered", "repeated", "athletics"],
)
def test_a_wrong_shape_is_refused(payload: dict[str, Any], needle: str) -> None:
    findings = fact_invariant_violations(fact_from_payload(payload))
    assert any(needle in f for f in findings), findings


@pytest.mark.parametrize(
    "payload",
    [
        {**RAGE_LASTS, "duration": {"until": "end_of_turn", "turn_of": "subject"}},
        {**RAGE_LASTS, "duration": {**RAGE_LASTS["duration"], "turn": "after"}},
        {**PRIMAL_STRENGTH, "ability": "might"},
        {**PRIMAL_STRENGTH, "skills": ["sneaking"]},
        {k: v for k, v in PRIMAL_STRENGTH.items() if k != "while_active"},
        {**PRIMAL_STRENGTH, "optional": True},
    ],
    ids=["no-turn", "bad-turn", "bad-ability", "bad-skill", "no-effect", "extra"],
)
def test_a_malformed_payload_does_not_build(payload: dict[str, Any]) -> None:
    with pytest.raises((MalformedFactPayloadError, ValueError, KeyError, TypeError)):
        fact = fact_from_payload(payload)
        assert not fact_invariant_violations(fact)


def _findings(*placed: tuple[str, RecordKind, str, list[dict[str, Any]]]) -> list[str]:
    """Relational findings for facts placed on (record, kind, component)."""
    draft = RepresentationDraft(
        records=tuple(
            RecordDraft(semantic_key=k, kind=v)
            for k, v in {p[0]: p[1] for p in placed}.items()
        ),
        components=tuple(
            ComponentDraft(
                record_key=record,
                semantic_key=component,
                handling=ComponentHandling.MIXED,
                facts=tuple(fact_from_payload(p) for p in payloads),
            )
            for record, _, component, payloads in placed
        ),
        prose_bindings=(),
        relationships=(),
        references=(),
        provenance=(),
    )
    found = validate_representation(draft, build_ledger(), bound_corpus())
    return [f for f in found if "effect_lasts" in f or "check_ability_option" in f]


FEATURE = RecordKind.CLASS_FEATURE


def test_rage_and_primal_knowledge_as_typed_are_relationally_clean() -> None:
    assert (
        _findings(
            (RAGE, FEATURE, "rage", []),
            (RAGE, FEATURE, "duration", [RAGE_LASTS]),
            (PRIMAL, FEATURE, "primal_knowledge", [PRIMAL_STRENGTH]),
        )
        == []
    )


def test_each_family_sits_only_on_a_class_feature() -> None:
    found = _findings(
        (RAGE, FEATURE, "rage", []),
        (
            "glossary.dodge",
            RecordKind.GLOSSARY_RULE,
            "x",
            [RAGE_LASTS, PRIMAL_STRENGTH],
        ),
    )
    assert len(found) == 2 and all("sits only on a class feature" in f for f in found)


def test_a_component_states_each_at_most_once() -> None:
    twice = {**RAGE_LASTS, "duration": {**RAGE_LASTS["duration"], "turn": "this"}}
    (finding,) = _findings((RAGE, FEATURE, "duration", [RAGE_LASTS, twice]))
    assert "states 2 effect_lasts" in finding and "at most one" in finding


@pytest.mark.parametrize(
    "target",
    [
        {"record_key": RAGE, "component_key": "missing"},
        {"record_key": "glossary.dodge", "component_key": "x"},
    ],
    ids=["no-such-component", "not-a-class-feature"],
)
def test_the_awaited_effect_must_be_a_class_feature_component(
    target: dict[str, str],
) -> None:
    (finding,) = _findings(
        (RAGE, FEATURE, "rage", []),
        ("glossary.dodge", RecordKind.GLOSSARY_RULE, "x", []),
        (
            PRIMAL,
            FEATURE,
            "primal_knowledge",
            [{**PRIMAL_STRENGTH, "while_active": target}],
        ),
    )
    assert "no class feature component of this release" in finding


def test_a_refused_fact_is_never_read_relationally() -> None:
    bad = {**PRIMAL_STRENGTH, "skills": []}
    assert fact_invariant_violations(fact_from_payload(bad))
    assert _findings(("glossary.dodge", RecordKind.GLOSSARY_RULE, "x", [bad])) == []
