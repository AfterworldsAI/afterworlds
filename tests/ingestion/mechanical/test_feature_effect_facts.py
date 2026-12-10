"""Schema 29 families (CRD Issue 15d, raw candidate C17): how long Rage lasts
(``effect_lasts``), Primal Knowledge's Strength option while Rage is active
(``check_ability_option``), Rage's uses and their rest recovery
(``feature_uses``), and how Rage ends early, is extended and is capped
(``effect_ends_early``, ``effect_extension``, ``effect_maximum_duration``).
Schema 30 (raw candidate C18): Rage's entry restriction
(``effect_entry_restriction``), kept apart from donning Heavy armor while
raging.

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
    SCHEMA_30_VERSION,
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
BARBARIAN = "classes.barbarian"
#: Rage: "the number of times shown ... in the Rages column ... You regain one
#: expended use when you finish a Short Rest, and you regain all expended uses
#: when you finish a Long Rest."
RAGE_USES: dict[str, Any] = {
    "family": "feature_uses",
    "count_from": {"record_key": BARBARIAN, "component_key": "progression"},
    "entitlement_key": "rages",
    "expended_per_use": 1,
    "regain": [
        {"on": "short_rest", "uses": 1, "all_uses": False},
        {"on": "long_rest", "uses": None, "all_uses": True},
    ],
}
#: Rage: "it ends early if you don Heavy armor or have the Incapacitated
#: condition".
RAGE_ENDS_EARLY: dict[str, Any] = {
    "family": "effect_ends_early",
    "when": [
        {"dons_armor": "heavy", "has_condition": None},
        {"dons_armor": None, "has_condition": "incapacitated"},
    ],
}
#: Rage: "If your Rage is still active on your next turn, you can extend the
#: Rage ... by doing one of the following: ... Each time the Rage is extended,
#: it lasts until the end of your next turn."
RAGE_EXTENSION: dict[str, Any] = {
    "family": "effect_extension",
    "on_turn": "next",
    "turn_of": "subject",
    "by_one_of": [
        "attack_roll_against_enemy",
        "force_enemy_saving_throw",
        "bonus_action",
    ],
    "lasts": {"until": "end_of_turn", "turn": "next", "turn_of": "subject"},
}
#: Rage: "You can maintain a Rage for up to 10 minutes."
RAGE_CAP: dict[str, Any] = {
    "family": "effect_maximum_duration",
    "span": {"amount": 10, "unit": "minute", "or_until": None},
}
#: Rage (C18, schema 30): "You can enter it as a Bonus Action if you aren't
#: wearing Heavy armor." A state at entry, not the donning event above.
RAGE_ENTRY: dict[str, Any] = {
    "family": "effect_entry_restriction",
    "refused_while_wearing": "heavy",
}
#: The entry it restricts, as C17 types it.
RAGE_BONUS_ACTION: dict[str, Any] = {"family": "action_economy", "cost": "bonus_action"}
DURATION = [RAGE_LASTS, RAGE_ENDS_EARLY, RAGE_EXTENSION, RAGE_CAP]
ALL = [
    RAGE_LASTS,
    PRIMAL_STRENGTH,
    RAGE_USES,
    RAGE_ENDS_EARLY,
    RAGE_EXTENSION,
    RAGE_CAP,
]


@pytest.mark.parametrize("payload", ALL, ids=[p["family"] for p in ALL])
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
        ({**RAGE_USES, "expended_per_use": 0}, "below its least"),
        ({**RAGE_USES, "entitlement_key": " "}, "entitlement key"),
        (
            {
                **RAGE_USES,
                "regain": [{"on": "long_rest", "uses": 1, "all_uses": True}],
            },
            "exactly one of",
        ),
        (
            {
                **RAGE_USES,
                "regain": [{"on": "long_rest", "uses": None, "all_uses": False}],
            },
            "exactly one of",
        ),
        (
            {**RAGE_USES, "regain": list(reversed(RAGE_USES["regain"]))},
            "rest order",
        ),
        ({**RAGE_ENDS_EARLY, "when": []}, "at least one event"),
        (
            {
                **RAGE_ENDS_EARLY,
                "when": [{"dons_armor": "heavy", "has_condition": "incapacitated"}],
            },
            "exactly one of",
        ),
        (
            {**RAGE_ENDS_EARLY, "when": [RAGE_ENDS_EARLY["when"][0]] * 2},
            "each event once",
        ),
        ({**RAGE_EXTENSION, "by_one_of": []}, "at least one means"),
        (
            {**RAGE_EXTENSION, "by_one_of": ["bonus_action", "bonus_action"]},
            "printed order",
        ),
        (
            {
                **RAGE_EXTENSION,
                "lasts": {**RAGE_EXTENSION["lasts"], "until": "end_of_day"},
            },
            "start or end of a turn",
        ),
        (
            {**RAGE_CAP, "span": {**RAGE_CAP["span"], "or_until": "source_dies"}},
            "no alternative end",
        ),
    ],
    ids=[
        "day-edge",
        "no-skill",
        "unordered",
        "repeated",
        "athletics",
        "uses-zero",
        "uses-blank-key",
        "regain-both",
        "regain-neither",
        "regain-order",
        "ends-none",
        "ends-both",
        "ends-repeated",
        "extension-none",
        "extension-repeated",
        "extension-day",
        "cap-or-until",
    ],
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
        {**RAGE_USES, "regain": [{"on": "dawn", "uses": 1, "all_uses": False}]},
        {**RAGE_ENDS_EARLY, "when": [{"dons_armor": "plate", "has_condition": None}]},
        {**RAGE_EXTENSION, "by_one_of": ["shout"]},
        {**RAGE_CAP, "span": {"amount": 10, "unit": "fortnight", "or_until": None}},
    ],
    ids=[
        "no-turn",
        "bad-turn",
        "bad-ability",
        "bad-skill",
        "no-effect",
        "extra",
        "bad-rest",
        "bad-armor",
        "bad-means",
        "bad-unit",
    ],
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
    families = {p["family"] for p in [*ALL, RAGE_ENTRY]}
    return [f for f in found if any(x in f for x in families)]


FEATURE = RecordKind.CLASS_FEATURE
#: The Barbarian Features table's Rages column, as C16 holds it.
COLUMN = (
    BARBARIAN,
    RecordKind.CLASS,
    "progression",
    [
        {
            "family": "progression_entry",
            "level": 1,
            "entitlement_key": "rages",
            "quantity": 2,
        }
    ],
)


def test_rage_and_primal_knowledge_as_typed_are_relationally_clean() -> None:
    assert (
        _findings(
            COLUMN,
            (RAGE, FEATURE, "rage", [RAGE_USES]),
            (RAGE, FEATURE, "duration", DURATION),
            (PRIMAL, FEATURE, "primal_knowledge", [PRIMAL_STRENGTH]),
        )
        == []
    )


def test_each_family_sits_only_on_a_class_feature() -> None:
    found = _findings(
        COLUMN,
        (RAGE, FEATURE, "rage", []),
        (
            "glossary.dodge",
            RecordKind.GLOSSARY_RULE,
            "x",
            [*DURATION, PRIMAL_STRENGTH, RAGE_USES],
        ),
    )
    assert len(found) == 6 and all("sits only on a class feature" in f for f in found)


@pytest.mark.parametrize(
    "column",
    [
        {"record_key": BARBARIAN, "component_key": "missing"},
        {"record_key": RAGE, "component_key": "rage"},
    ],
    ids=["no-such-component", "no-progression-there"],
)
def test_the_uses_column_must_resolve(column: dict[str, str]) -> None:
    (finding,) = _findings(
        COLUMN, (RAGE, FEATURE, "rage", [{**RAGE_USES, "count_from": column}])
    )
    assert "holds no progression_entry of that key" in finding


def test_the_uses_key_must_be_the_columns() -> None:
    (finding,) = _findings(
        COLUMN, (RAGE, FEATURE, "rage", [{**RAGE_USES, "entitlement_key": "ki"}])
    )
    assert "'ki'" in finding and "holds no progression_entry" in finding


@pytest.mark.parametrize(
    "payload", [RAGE_ENDS_EARLY, RAGE_EXTENSION, RAGE_CAP], ids=lambda p: p["family"]
)
def test_a_duration_qualifier_sits_beside_its_effect_lasts(
    payload: dict[str, Any],
) -> None:
    (finding,) = _findings((RAGE, FEATURE, "duration", [payload]))
    assert "sits beside the effect_lasts it qualifies" in finding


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


# Schema 30 (C18): wearing Heavy armor at entry, against donning it while raging.


def test_the_entry_restriction_round_trips_and_is_schema_30_only() -> None:
    fact = fact_from_payload(RAGE_ENTRY)
    assert fact_invariant_violations(fact) == ()
    assert fact_payload(fact) == RAGE_ENTRY
    assert post_schema_3_violations(fact, SCHEMA_30_VERSION) == []
    assert post_schema_3_violations(fact, SCHEMA_29_VERSION)
    assert post_schema_3_violations(fact, SCHEMA_28_VERSION)


@pytest.mark.parametrize(
    "payload",
    [
        {**RAGE_ENTRY, "refused_while_wearing": "plate"},
        {"family": "effect_entry_restriction"},
        # Donning is the early end's event; the entry restriction cannot say it.
        {"family": "effect_entry_restriction", "dons_armor": "heavy"},
        {**RAGE_ENTRY, "dons_armor": "heavy"},
        # Wearing at entry is not an early end; the early end cannot say it.
        {
            **RAGE_ENDS_EARLY,
            "when": [{"refused_while_wearing": "heavy", "has_condition": None}],
        },
    ],
    ids=["bad-armor", "no-armor", "entry-as-donning", "entry-extra", "end-as-wearing"],
)
def test_wearing_and_donning_do_not_cross_shapes(payload: dict[str, Any]) -> None:
    with pytest.raises((MalformedFactPayloadError, ValueError, KeyError, TypeError)):
        fact = fact_from_payload(payload)
        assert not fact_invariant_violations(fact)


def test_wearing_at_entry_and_donning_while_raging_coexist() -> None:
    """Positive: the restriction beside its entry on ``rage``, the donning end
    beside its duration on ``duration``; both Heavy, neither standing for the
    other."""
    assert (
        _findings(
            COLUMN,
            (RAGE, FEATURE, "rage", [RAGE_BONUS_ACTION, RAGE_USES, RAGE_ENTRY]),
            (RAGE, FEATURE, "duration", DURATION),
        )
        == []
    )
    entry = fact_from_payload(RAGE_ENTRY)
    ends = fact_from_payload(RAGE_ENDS_EARLY)
    assert entry.FAMILY != ends.FAMILY
    assert entry.refused_while_wearing == ends.when[0].dons_armor  # type: ignore[attr-defined]


def test_each_is_refused_on_the_others_component() -> None:
    """Contrary: the entry restriction moved to the duration, and the donning
    end moved to the entry, are each refused by their own placement rule."""
    found = _findings(
        (RAGE, FEATURE, "rage", [RAGE_BONUS_ACTION, RAGE_ENDS_EARLY]),
        (RAGE, FEATURE, "duration", [RAGE_LASTS, RAGE_ENTRY]),
    )
    assert sorted(found) == sorted(
        [
            f"component {RAGE}/rage: effect_ends_early sits beside the effect_lasts "
            "it qualifies",
            f"component {RAGE}/duration: effect_entry_restriction sits beside the "
            "action_economy entry it restricts",
        ]
    )


@pytest.mark.parametrize(
    ("rage", "duration"),
    [
        ([RAGE_BONUS_ACTION], DURATION),
        ([RAGE_BONUS_ACTION, RAGE_ENTRY], [RAGE_LASTS, RAGE_EXTENSION, RAGE_CAP]),
    ],
    ids=["entry-dropped", "donning-dropped"],
)
def test_dropping_either_leaves_the_other_intact(
    rage: list[dict[str, Any]], duration: list[dict[str, Any]]
) -> None:
    assert (
        _findings((RAGE, FEATURE, "rage", rage), (RAGE, FEATURE, "duration", duration))
        == []
    )


def test_the_entry_restriction_sits_once_on_a_class_feature() -> None:
    medium = {**RAGE_ENTRY, "refused_while_wearing": "medium"}
    found = _findings(
        (RAGE, FEATURE, "rage", [RAGE_BONUS_ACTION, RAGE_ENTRY, medium]),
        (
            "glossary.dash",
            RecordKind.GLOSSARY_RULE,
            "x",
            [RAGE_BONUS_ACTION, RAGE_ENTRY],
        ),
    )
    assert sorted(found) == sorted(
        [
            f"component {RAGE}/rage: states 2 effect_entry_restriction facts; a "
            "component has at most one",
            "component glossary.dash/x: effect_entry_restriction sits only on a "
            "class feature",
        ]
    )
