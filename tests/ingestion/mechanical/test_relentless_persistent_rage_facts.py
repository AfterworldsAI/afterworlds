"""Schema 32 families (CRD Issue 15d, raw candidate C20): Relentless Rage
(``zero_hit_point_save_option``) and Persistent Rage
(``feature_use_restoration``, ``effect_duration_replacement``,
``effect_ends_early_replacement``); and Feral Instinct, which reuses the
accepted ``advantage`` family.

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
    SCHEMA_31_VERSION,
    SCHEMA_32_VERSION,
)
from afterworlds.ingestion.mechanical.validation import (
    feature_effect_placement_violations,
    validate_representation,
)
from tests.ingestion.mechanical.conftest import bound_corpus, build_ledger
from tests.ingestion.mechanical.test_feature_effect_facts import (
    COLUMN,
    DURATION,
    RAGE_USES,
)

RAGE, BARBARIAN = "classes.barbarian.rage", "classes.barbarian"
RELENTLESS = "classes.barbarian.relentless_rage"
PERSISTENT = "classes.barbarian.persistent_rage"
FEATURE = RecordKind.CLASS_FEATURE

#: Relentless Rage (classes.md:315, :317): "If you drop to 0 Hit Points while
#: your Rage is active and don't die outright, you can make a DC 10
#: Constitution saving throw. If you succeed, your Hit Points instead change to
#: a number equal to twice your Barbarian level. Each time you use this
#: feature after the first, the DC increases by 5. When you finish a Short or
#: Long Rest, the DC resets to 10."
RELENTLESS_SAVE: dict[str, Any] = {
    "family": "zero_hit_point_save_option",
    "while_active": {"record_key": RAGE, "component_key": "rage"},
    "save": "constitution",
    "dc": 10,
    "dc_increase_per_later_use": 5,
    "dc_resets_on_finishing": ["short_rest", "long_rest"],
    "hit_points_on_success": {"class_record_key": BARBARIAN, "times": 2},
}
#: Persistent Rage (:329): "When you roll Initiative, you can regain all
#: expended uses of Rage. After you regain uses of Rage in this way, you can't
#: do so again until you finish a Long Rest."
INITIATIVE_REGAIN: dict[str, Any] = {
    "family": "feature_use_restoration",
    "uses_of": {"record_key": RAGE, "component_key": "rage"},
    "on": "rolling_initiative",
    "not_again_until_finishing": "long_rest",
}
#: (:331) "your Rage is so fierce that it now lasts for 10 minutes without you
#: needing to do anything to extend it from round to round."
PERSISTENT_DURATION: dict[str, Any] = {
    "family": "effect_duration_replacement",
    "of": {"record_key": RAGE, "component_key": "duration"},
    "lasts": {"amount": 10, "unit": "minute", "or_until": None},
}
#: (:331) "Your Rage ends early if you have the Unconscious condition (not just
#: the Incapacitated condition) or don Heavy armor."
PERSISTENT_ENDS_EARLY: dict[str, Any] = {
    "family": "effect_ends_early_replacement",
    "of": {"record_key": RAGE, "component_key": "duration"},
    "when": [
        {"dons_armor": None, "has_condition": "unconscious"},
        {"dons_armor": "heavy", "has_condition": None},
    ],
}
#: Playing the Game, Receiving Healing (playing-the-game.md:1205): "Your Hit
#: Points can't exceed your Hit Point maximum", the ceiling a Relentless Rage
#: success is held under.
HIT_POINT_CEILING: dict[str, Any] = {
    "family": "hit_point_ceiling",
    "at_most": "hit_point_maximum",
}
#: The four Barbarian feature families, each naming another feature.
FEATURE_FAMILIES = [
    RELENTLESS_SAVE,
    INITIATIVE_REGAIN,
    PERSISTENT_DURATION,
    PERSISTENT_ENDS_EARLY,
]
FEATURE_IDS = [
    "relentless",
    "initiative-regain",
    "persistent-duration",
    "persistent-end",
]
#: Feral Instinct (classes.md:300): "Your instincts are so honed that you have
#: Advantage on Initiative rolls." The accepted ``advantage`` family, the same
#: payload the recorded Invisible condition states; no schema-32 family.
FERAL_INSTINCT: dict[str, Any] = {
    "family": "advantage",
    "roll": {"ability": None, "actor": "subject", "context": "initiative"},
    "state": "advantage",
}
FERAL = "classes.barbarian.feral_instinct"
ALL = [*FEATURE_FAMILIES, HIT_POINT_CEILING]
IDS = [*FEATURE_IDS, "hit-point-ceiling"]
FAMILIES = {p["family"] for p in ALL}
HEALING = "play.damage_and_healing"


@pytest.mark.parametrize("payload", ALL, ids=IDS)
def test_each_payload_round_trips_and_is_schema_32_only(
    payload: dict[str, Any],
) -> None:
    fact = fact_from_payload(payload)
    assert fact_invariant_violations(fact) == ()
    assert fact_payload(fact) == payload
    assert post_schema_3_violations(fact, SCHEMA_32_VERSION) == []
    assert post_schema_3_violations(fact, SCHEMA_31_VERSION)


@pytest.mark.parametrize(
    ("payload", "needle"),
    [
        ({**RELENTLESS_SAVE, "dc": 0}, "below its least"),
        ({**RELENTLESS_SAVE, "dc_increase_per_later_use": 0}, "below its least"),
        ({**RELENTLESS_SAVE, "dc_resets_on_finishing": []}, "in rest order"),
        (
            {**RELENTLESS_SAVE, "dc_resets_on_finishing": ["long_rest", "short_rest"]},
            "in rest order",
        ),
        (
            {**RELENTLESS_SAVE, "dc_resets_on_finishing": ["long_rest", "long_rest"]},
            "in rest order",
        ),
        (
            {
                **RELENTLESS_SAVE,
                "hit_points_on_success": {"class_record_key": BARBARIAN, "times": 0},
            },
            "below its least",
        ),
        (
            {
                **PERSISTENT_DURATION,
                "lasts": {
                    "amount": 10,
                    "unit": "minute",
                    "or_until": "source_dies",
                },
            },
            "no alternative end",
        ),
        ({**PERSISTENT_ENDS_EARLY, "when": []}, "at least one event"),
        (
            {
                **PERSISTENT_ENDS_EARLY,
                "when": [{"dons_armor": "heavy", "has_condition": "unconscious"}],
            },
            "exactly one",
        ),
        (
            {
                **PERSISTENT_ENDS_EARLY,
                "when": PERSISTENT_ENDS_EARLY["when"][:1] * 2,
            },
            "each event once",
        ),
    ],
    ids=[
        "dc-zero",
        "step-zero",
        "resets-none",
        "resets-order",
        "resets-repeated",
        "times-zero",
        "duration-alternative",
        "end-none",
        "end-both",
        "end-repeated",
    ],
)
def test_a_wrong_shape_is_refused(payload: dict[str, Any], needle: str) -> None:
    findings = fact_invariant_violations(fact_from_payload(payload))
    assert any(needle in f for f in findings), findings


@pytest.mark.parametrize(
    "payload",
    [
        {**RELENTLESS_SAVE, "save": "luck"},
        {**RELENTLESS_SAVE, "dc_resets_on_finishing": ["nap"]},
        # The option and "don't die outright" are the family's meaning.
        {**RELENTLESS_SAVE, "optional": True},
        {k: v for k, v in RELENTLESS_SAVE.items() if k != "hit_points_on_success"},
        {**RELENTLESS_SAVE, "hit_points_on_success": {"times": 2}},
        {**INITIATIVE_REGAIN, "on": "short_rest"},
        {**INITIATIVE_REGAIN, "not_again_until_finishing": "nap"},
        # A rest regain stays feature_uses; this family has no rest trigger.
        {**INITIATIVE_REGAIN, "all_uses": True},
        {**PERSISTENT_DURATION, "lasts": {"until": "end_of_turn"}},
        {k: v for k, v in PERSISTENT_ENDS_EARLY.items() if k != "of"},
        {**PERSISTENT_ENDS_EARLY, "when": [{"has_condition": "asleep"}]},
        {**HIT_POINT_CEILING, "at_most": "twice_the_maximum"},
        {**HIT_POINT_CEILING, "minimum_current": 0},
    ],
    ids=[
        "bad-save",
        "bad-rest",
        "save-extra",
        "no-hit-points",
        "multiple-no-class",
        "regain-bad-event",
        "regain-bad-rest",
        "regain-extra",
        "duration-turn-edge",
        "end-no-target",
        "end-bad-condition",
        "ceiling-bad",
        "ceiling-is-not-the-floor",
    ],
)
def test_a_malformed_payload_does_not_build(payload: dict[str, Any]) -> None:
    with pytest.raises((MalformedFactPayloadError, ValueError, KeyError, TypeError)):
        fact = fact_from_payload(payload)
        assert not fact_invariant_violations(fact)


def _findings(*placed: tuple[str, RecordKind, str, list[dict[str, Any]]]) -> list[str]:
    """Relational findings naming a schema-32 family."""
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
    return [f for f in found if any(x in f for x in FAMILIES)]


RAGE_TYPED = (
    COLUMN,
    (RAGE, FEATURE, "rage", [RAGE_USES]),
    (RAGE, FEATURE, "duration", DURATION),
)
TYPED = (
    *RAGE_TYPED,
    (RELENTLESS, FEATURE, "relentless_rage", [RELENTLESS_SAVE]),
    (
        PERSISTENT,
        FEATURE,
        "persistent_rage",
        [INITIATIVE_REGAIN, PERSISTENT_DURATION, PERSISTENT_ENDS_EARLY],
    ),
    (HEALING, RecordKind.GENERAL_RULE, "receiving_healing", [HIT_POINT_CEILING]),
    (FERAL, FEATURE, "feral_instinct", [FERAL_INSTINCT]),
)


def test_the_candidate_as_typed_is_relationally_clean() -> None:
    assert _findings(*TYPED) == []


def test_feral_instinct_reuses_an_accepted_family_legal_at_31_and_32() -> None:
    fact = fact_from_payload(FERAL_INSTINCT)
    assert fact_invariant_violations(fact) == ()
    assert fact_payload(fact) == FERAL_INSTINCT
    assert post_schema_3_violations(fact, SCHEMA_31_VERSION) == []
    assert post_schema_3_violations(fact, SCHEMA_32_VERSION) == []
    # Initiative is always the subject's own roll.
    roll = {**FERAL_INSTINCT["roll"], "actor": "against_subject"}
    against = {**FERAL_INSTINCT, "roll": roll}
    assert fact_invariant_violations(fact_from_payload(against))


def test_the_ceiling_sits_only_on_a_general_rule_once() -> None:
    fact = fact_from_payload(HIT_POINT_CEILING)
    for kind in (RecordKind.GLOSSARY_RULE, FEATURE, RecordKind.SPECIES):
        assert feature_effect_placement_violations([fact], kind, "component x/y") == [
            "component x/y: hit_point_ceiling sits only on a general rule"
        ]
    assert feature_effect_placement_violations(
        [fact, fact], RecordKind.GENERAL_RULE, "component x/y"
    ) == [
        "component x/y: states 2 hit_point_ceiling facts; a component has at most one"
    ]


@pytest.mark.parametrize("payload", FEATURE_FAMILIES, ids=FEATURE_IDS)
def test_each_family_sits_only_on_a_class_feature_once(
    payload: dict[str, Any],
) -> None:
    fact = fact_from_payload(payload)
    away = feature_effect_placement_violations(
        [fact], RecordKind.GLOSSARY_RULE, "component x/y"
    )
    assert away == [f"component x/y: {payload['family']} sits only on a class feature"]
    twice = feature_effect_placement_violations(
        [fact, fact], RecordKind.CLASS_FEATURE, "component x/y"
    )
    assert twice == [
        f"component x/y: states 2 {payload['family']} facts; a component has at "
        "most one"
    ]


@pytest.mark.parametrize(
    ("payload", "missing"),
    [
        (INITIATIVE_REGAIN, "feature_uses"),
        (PERSISTENT_DURATION, "effect_lasts"),
        (PERSISTENT_ENDS_EARLY, "effect_ends_early"),
    ],
    ids=["regain", "duration", "end"],
)
def test_a_reference_must_name_the_component_holding_what_it_changes(
    payload: dict[str, Any], missing: str
) -> None:
    # Rage's components exist, but the reference points at the other one.
    other = "duration" if payload["family"] == "feature_use_restoration" else "rage"
    moved = {
        **payload,
        next(iter(k for k in ("uses_of", "of") if k in payload)): {
            "record_key": RAGE,
            "component_key": other,
        },
    }
    (finding,) = _findings(*RAGE_TYPED, (PERSISTENT, FEATURE, "p", [moved]))
    assert finding.endswith(f"holding {missing}"), finding
    assert f"{RAGE}/{other}" in finding


@pytest.mark.parametrize("payload", FEATURE_FAMILIES, ids=FEATURE_IDS)
def test_a_reference_must_name_another_class_features_component(
    payload: dict[str, Any],
) -> None:
    field = next(k for k in ("while_active", "uses_of", "of") if k in payload)
    absent = {**payload, field: {"record_key": RAGE, "component_key": "nothing"}}
    (finding,) = _findings(*RAGE_TYPED, (PERSISTENT, FEATURE, "p", [absent]))
    assert f"{payload['family']}.{field} names {RAGE}/nothing" in finding
    # A feature naming its own component is not modifying another feature.
    own = {**payload, field: {"record_key": PERSISTENT, "component_key": "p"}}
    found = _findings(
        *RAGE_TYPED,
        (PERSISTENT, FEATURE, "p", [own, RAGE_USES, *DURATION]),
    )
    assert any(f"{payload['family']}.{field} names {PERSISTENT}/p" in f for f in found)


def test_the_hit_points_name_a_class() -> None:
    wrong = {
        **RELENTLESS_SAVE,
        "hit_points_on_success": {"class_record_key": RAGE, "times": 2},
    }
    (finding,) = _findings(*RAGE_TYPED, (RELENTLESS, FEATURE, "r", [wrong]))
    assert finding == (
        f"component {RELENTLESS}/r: zero_hit_point_save_option counts the level "
        f"of {RAGE}, which is no class of this release"
    )
