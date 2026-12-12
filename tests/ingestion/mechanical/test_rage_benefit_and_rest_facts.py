"""Schema 31 families (CRD Issue 15d, raw candidate C19): the rest of Rage's
benefits (``attack_damage_bonus``, ``effect_prohibition``), the rest rules
that give its uses back (``rest_start_requirement``, ``rest_minimum_duration``,
``rest_interruption``, ``rest_resumption``, ``rest_activity``,
``rest_alternative``), Human Resourceful and the Heroic Inspiration limit
(``heroic_inspiration_gain``, ``heroic_inspiration_limit``) and Barbarian
Unarmored Defense (``unarmored_armor_class``).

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
    SCHEMA_30_VERSION,
    SCHEMA_31_VERSION,
)
from afterworlds.ingestion.mechanical.validation import (
    feature_effect_placement_violations,
    validate_representation,
)
from tests.ingestion.mechanical.conftest import bound_corpus, build_ledger

RAGE, BARBARIAN = "classes.barbarian.rage", "classes.barbarian"
LONG, SHORT = "glossary.long_rest", "glossary.short_rest"
ELF = "character_origins.elf"

#: Rage Damage: "When you make an attack using Strength—with either a weapon or
#: an Unarmed Strike—and deal damage to the target, you gain a bonus to the
#: damage ... as shown in the Rage Damage column of the Barbarian Features table."
#: The column as printed: +2 at levels 1-8, +3 at 9-15, +4 at 16-20.
RAGE_DAMAGE: dict[str, Any] = {
    "family": "attack_damage_bonus",
    "ability": "strength",
    "made_with": ["weapon", "unarmed_strike"],
    "bonus_by_level": [
        {"level": n, "bonus": 2 if n < 9 else 3 if n < 16 else 4} for n in range(1, 21)
    ],
}
#: "You can't maintain Concentration, and you can't cast spells."
NO_CONCENTRATION: dict[str, Any] = {
    "family": "effect_prohibition",
    "cannot": ["maintain_concentration", "cast_spells"],
}
#: "To start a Long Rest, you must have at least 1 Hit Point."
LONG_START: dict[str, Any] = {
    "family": "rest_start_requirement",
    "rest": "long_rest",
    "minimum_hit_points": 1,
}
SHORT_START: dict[str, Any] = {**LONG_START, "rest": "short_rest"}
#: "A Long Rest is a period of extended downtime—at least 8 hours—"
LONG_LENGTH: dict[str, Any] = {
    "family": "rest_minimum_duration",
    "rest": "long_rest",
    "at_least_hours": 8,
}
#: Long Rest interruptions, and ":1050" as printed.
LONG_INTERRUPTION: dict[str, Any] = {
    "family": "rest_interruption",
    "rest": "long_rest",
    "stopped_by": [
        {"event": "rolling_initiative", "hours": None},
        {"event": "casting_spell_other_than_cantrip", "hours": None},
        {"event": "taking_damage", "hours": None},
        {"event": "physical_exertion", "hours": 1},
    ],
    "benefits_of": "short_rest",
    "if_rested_at_least_hours": 1,
}
#: "An interrupted Short Rest confers no benefits."
SHORT_INTERRUPTION: dict[str, Any] = {
    "family": "rest_interruption",
    "rest": "short_rest",
    "stopped_by": LONG_INTERRUPTION["stopped_by"][:3],
    "benefits_of": None,
    "if_rested_at_least_hours": None,
}
#: "You can resume a Long Rest immediately after an interruption. If you do
#: so, the rest requires 1 additional hour per interruption to finish."
LONG_RESUMPTION: dict[str, Any] = {
    "family": "rest_resumption",
    "rest": "long_rest",
    "added_hours_per_interruption": 1,
}
#: "During a Long Rest, you sleep for at least 6 hours and perform no more than
#: 2 hours of light activity"
LONG_ACTIVITY: dict[str, Any] = {
    "family": "rest_activity",
    "rest": "long_rest",
    "sleep_at_least_hours": 6,
    "light_activity_at_most_hours": 2,
    "nothing_more_strenuous_than": None,
}
#: "a creature does nothing more strenuous than reading, talking, eating, or
#: standing watch"
SHORT_ACTIVITY: dict[str, Any] = {
    "family": "rest_activity",
    "rest": "short_rest",
    "sleep_at_least_hours": None,
    "light_activity_at_most_hours": None,
    "nothing_more_strenuous_than": "light_activity",
}
#: Elf Trance: "You can finish a Long Rest in 4 hours if you spend those hours
#: in a trancelike meditation, during which you retain consciousness."
TRANCE: dict[str, Any] = {
    "family": "rest_alternative",
    "rest": "long_rest",
    "finish_in_hours": 4,
    "spent_in": "trancelike_meditation",
    "retains_consciousness": True,
}
HUMAN, D20 = "character_origins.human", "play.d20_tests"
UNARMORED = "classes.barbarian.unarmored_defense"
#: Human Resourceful: "You gain Heroic Inspiration whenever you finish a Long
#: Rest."
RESOURCEFUL: dict[str, Any] = {
    "family": "heroic_inspiration_gain",
    "on_finishing": "long_rest",
}
#: "You can never have more than one instance of Heroic Inspiration. If
#: something gives you Heroic Inspiration and you already have it, you can give
#: it to a player character in your group who lacks it."
INSPIRATION_LIMIT: dict[str, Any] = {
    "family": "heroic_inspiration_limit",
    "at_most": 1,
    "duplicate_may_go_to": "player_character_in_group_who_lacks_it",
}
#: Barbarian Unarmored Defense: "While you aren't wearing any armor, your base
#: Armor Class equals 10 plus your Dexterity and Constitution modifiers. You
#: can use a Shield and still gain this benefit."
UNARMORED_DEFENSE: dict[str, Any] = {
    "family": "unarmored_armor_class",
    "base": 10,
    "adds_modifiers": ["dexterity", "constitution"],
    "shield_allowed": True,
}
ALL = [
    RAGE_DAMAGE,
    NO_CONCENTRATION,
    LONG_START,
    SHORT_START,
    LONG_LENGTH,
    LONG_INTERRUPTION,
    SHORT_INTERRUPTION,
    LONG_RESUMPTION,
    LONG_ACTIVITY,
    SHORT_ACTIVITY,
    TRANCE,
    RESOURCEFUL,
    INSPIRATION_LIMIT,
    UNARMORED_DEFENSE,
]
IDS = [
    "rage-damage",
    "no-concentration",
    "long-start",
    "short-start",
    "long-length",
    "long-interruption",
    "short-interruption",
    "long-resumption",
    "long-activity",
    "short-activity",
    "trance",
    "resourceful",
    "inspiration-limit",
    "unarmored-defense",
]


@pytest.mark.parametrize("payload", ALL, ids=IDS)
def test_each_payload_round_trips_and_is_schema_31_only(
    payload: dict[str, Any],
) -> None:
    fact = fact_from_payload(payload)
    assert fact_invariant_violations(fact) == ()
    assert fact_payload(fact) == payload
    assert post_schema_3_violations(fact, SCHEMA_31_VERSION) == []
    assert post_schema_3_violations(fact, SCHEMA_30_VERSION)


@pytest.mark.parametrize(
    ("payload", "needle"),
    [
        ({**RAGE_DAMAGE, "made_with": []}, "each means once"),
        ({**RAGE_DAMAGE, "made_with": ["unarmed_strike", "weapon"]}, "printed order"),
        ({**RAGE_DAMAGE, "made_with": ["weapon", "weapon"]}, "each means once"),
        ({**RAGE_DAMAGE, "bonus_by_level": []}, "each level once, ascending"),
        (
            {**RAGE_DAMAGE, "bonus_by_level": RAGE_DAMAGE["bonus_by_level"][::-1]},
            "each level once, ascending",
        ),
        (
            {**RAGE_DAMAGE, "bonus_by_level": RAGE_DAMAGE["bonus_by_level"][:1] * 2},
            "each level once, ascending",
        ),
        (
            {**RAGE_DAMAGE, "bonus_by_level": [{"level": 1, "bonus": 0}]},
            "below its least",
        ),
        ({**NO_CONCENTRATION, "cannot": []}, "each activity once"),
        (
            {**NO_CONCENTRATION, "cannot": ["cast_spells", "maintain_concentration"]},
            "printed order",
        ),  # noqa: E501
        ({**LONG_START, "minimum_hit_points": 0}, "below its least"),
        ({**LONG_LENGTH, "at_least_hours": 0}, "below its least"),
        ({**LONG_RESUMPTION, "added_hours_per_interruption": 0}, "below its least"),
        ({**LONG_INTERRUPTION, "stopped_by": []}, "each event once"),
        (
            {**LONG_INTERRUPTION, "stopped_by": LONG_INTERRUPTION["stopped_by"][::-1]},
            "printed order",
        ),
        (
            {
                **LONG_INTERRUPTION,
                "stopped_by": [{"event": "physical_exertion", "hours": None}],
            },
            "hours exactly for exertion",
        ),
        (
            {
                **SHORT_INTERRUPTION,
                "stopped_by": [{"event": "taking_damage", "hours": 1}],
            },
            "hours exactly for exertion",
        ),
        ({**LONG_INTERRUPTION, "if_rested_at_least_hours": None}, "stated together"),
        ({**SHORT_INTERRUPTION, "benefits_of": "long_rest"}, "stated together"),
        ({**LONG_INTERRUPTION, "benefits_of": "long_rest"}, "its own benefits"),
        ({**LONG_INTERRUPTION, "if_rested_at_least_hours": 0}, "below its least"),
        (
            {
                **LONG_ACTIVITY,
                "sleep_at_least_hours": None,
                "light_activity_at_most_hours": None,
            },
            "at least one bound",
        ),
        ({**LONG_ACTIVITY, "sleep_at_least_hours": 0}, "below its least"),
        ({**TRANCE, "finish_in_hours": 0}, "below its least"),
        ({**INSPIRATION_LIMIT, "at_most": 0}, "below its least"),
        ({**UNARMORED_DEFENSE, "base": 0}, "below its least"),
        ({**UNARMORED_DEFENSE, "adds_modifiers": []}, "each once"),
        (
            {**UNARMORED_DEFENSE, "adds_modifiers": ["dexterity", "dexterity"]},
            "each once",
        ),
    ],
    ids=[
        "means-none",
        "means-order",
        "means-repeated",
        "levels-none",
        "levels-descending",
        "levels-repeated",
        "bonus-zero",
        "prohibition-none",
        "prohibition-order",
        "start-zero",
        "length-zero",
        "resume-zero",
        "interrupt-none",
        "interrupt-order",
        "exertion-no-hours",
        "damage-with-hours",
        "benefits-without-hours",
        "hours-without-benefits",
        "own-benefits",
        "rested-zero",
        "activity-unbounded",
        "sleep-zero",
        "trance-zero",
        "limit-zero",
        "unarmored-base-zero",
        "unarmored-no-modifier",
        "unarmored-repeated-modifier",
    ],
)
def test_a_wrong_shape_is_refused(payload: dict[str, Any], needle: str) -> None:
    findings = fact_invariant_violations(fact_from_payload(payload))
    assert any(needle in f for f in findings), findings


@pytest.mark.parametrize(
    "payload",
    [
        {**RAGE_DAMAGE, "ability": "might"},
        {**RAGE_DAMAGE, "made_with": ["spell"]},
        {**RAGE_DAMAGE, "melee": True},
        {k: v for k, v in RAGE_DAMAGE.items() if k != "bonus_by_level"},
        # The column is on the fact, not addressed in a progression table.
        {
            **RAGE_DAMAGE,
            "count_from": {"record_key": BARBARIAN, "component_key": "progression"},
        },
        {**NO_CONCENTRATION, "cannot": ["concentration_broken"]},
        {**LONG_START, "rest": "nap"},
        {**LONG_INTERRUPTION, "stopped_by": [{"event": "walking", "hours": 1}]},
        # The exact length of a rest stays rest_duration; the least length
        # cannot be stated with its field.
        {**LONG_LENGTH, "hours": 8},
        {k: v for k, v in LONG_RESUMPTION.items() if k != "rest"},
        {**SHORT_ACTIVITY, "nothing_more_strenuous_than": "exertion"},
        {**TRANCE, "spent_in": "sleep"},
        # The trance's no-sleep clause is not stated on this fact.
        {**TRANCE, "needs_no_sleep": True},
        {**RESOURCEFUL, "on_finishing": "nap"},
        {**INSPIRATION_LIMIT, "duplicate_may_go_to": "anyone"},
        {**UNARMORED_DEFENSE, "adds_modifiers": ["luck"]},
        # Wearing no armor is the family's meaning, not a field.
        {**UNARMORED_DEFENSE, "while_wearing": "none"},
    ],
    ids=[
        "bad-ability",
        "bad-means",
        "extra",
        "no-column",
        "column-addressed",
        "bad-activity",
        "bad-rest",
        "bad-event",
        "length-as-exact",
        "resume-no-rest",
        "bad-activity-level",
        "bad-alternative",
        "trance-extra",
        "gain-bad-rest",
        "limit-bad-recipient",
        "unarmored-bad-ability",
        "unarmored-extra",
    ],
)
def test_a_malformed_payload_does_not_build(payload: dict[str, Any]) -> None:
    with pytest.raises((MalformedFactPayloadError, ValueError, KeyError, TypeError)):
        fact = fact_from_payload(payload)
        assert not fact_invariant_violations(fact)


def _findings(*placed: tuple[str, RecordKind, str, list[dict[str, Any]]]) -> list[str]:
    """Relational findings naming a schema-31 family or a rest."""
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
    needles = {p["family"] for p in ALL} | {"a rest's record names one rest"}
    return [f for f in found if any(x in f for x in needles)]


FEATURE, GLOSSARY = RecordKind.CLASS_FEATURE, RecordKind.GLOSSARY_RULE
SHORT_REST_LENGTH = {"family": "rest_duration", "rest": "short_rest", "hours": 1}
TYPED = (
    (RAGE, FEATURE, "rage_damage", [RAGE_DAMAGE]),
    (RAGE, FEATURE, "no_concentration_or_spells", [NO_CONCENTRATION]),
    (LONG, GLOSSARY, "long_rest", [LONG_LENGTH, LONG_ACTIVITY]),
    (LONG, GLOSSARY, "starting", [LONG_START]),
    (LONG, GLOSSARY, "interruptions", [LONG_INTERRUPTION]),
    (LONG, GLOSSARY, "resuming", [LONG_RESUMPTION]),
    (SHORT, GLOSSARY, "short_rest", [SHORT_REST_LENGTH, SHORT_ACTIVITY]),
    (SHORT, GLOSSARY, "starting", [SHORT_START]),
    (SHORT, GLOSSARY, "interruptions", [SHORT_INTERRUPTION]),
    (ELF, RecordKind.SPECIES, "trance", [TRANCE]),
    (HUMAN, RecordKind.SPECIES, "resourceful", [RESOURCEFUL]),
    (D20, RecordKind.GENERAL_RULE, "only_one_heroic_inspiration", [INSPIRATION_LIMIT]),
    (UNARMORED, FEATURE, "unarmored_defense", [UNARMORED_DEFENSE]),
)


@pytest.mark.parametrize(
    ("payload", "kind", "label"),
    [
        (RESOURCEFUL, RecordKind.SPECIES, "a species"),
        (INSPIRATION_LIMIT, RecordKind.GENERAL_RULE, "a general rule"),
        (UNARMORED_DEFENSE, RecordKind.CLASS_FEATURE, "a class feature"),
    ],
    ids=["resourceful", "inspiration-limit", "unarmored-defense"],
)
def test_the_playability_families_sit_only_where_printed(
    payload: dict[str, Any], kind: RecordKind, label: str
) -> None:
    """Each sits clean on its own record kind and is refused on the others."""
    assert _findings(("x.home", kind, "c", [payload])) == []
    for other in (
        RecordKind.SPECIES,
        RecordKind.GENERAL_RULE,
        RecordKind.CLASS_FEATURE,
        RecordKind.GLOSSARY_RULE,
    ):
        if other is not kind:
            found = _findings(("x.away", other, "c", [payload]))
            assert found == [
                f"component x.away/c: {payload['family']} sits only on {label}"
            ], (other, found)


def test_the_candidate_as_typed_is_relationally_clean() -> None:
    assert _findings(*TYPED) == []


def test_the_rage_families_sit_only_on_a_class_feature() -> None:
    found = _findings(
        ("glossary.dodge", GLOSSARY, "x", [RAGE_DAMAGE, NO_CONCENTRATION])
    )
    assert sorted(found) == [
        "component glossary.dodge/x: attack_damage_bonus sits only on a class "
        "feature",
        "component glossary.dodge/x: effect_prohibition sits only on a class "
        "feature",
    ]


def test_the_rest_families_sit_only_on_a_glossary_rule() -> None:
    found = _findings(
        (LONG, GLOSSARY, "interruptions", [LONG_INTERRUPTION]),
        (
            RAGE,
            FEATURE,
            "x",
            [LONG_START, LONG_LENGTH, LONG_RESUMPTION, LONG_ACTIVITY],
        ),
        (ELF, RecordKind.SPECIES, "y", [SHORT_ACTIVITY]),
    )
    # The misplaced resumption also lacks its interruption; that rule has its own test.
    found = [f for f in found if "sits only on a glossary rule" in f]
    assert sorted(found) == sorted(
        [
            *(
                f"component {RAGE}/x: {f} sits only on a glossary rule"
                for f in (
                    "rest_start_requirement",
                    "rest_minimum_duration",
                    "rest_resumption",
                    "rest_activity",
                )
            ),
            f"component {ELF}/y: rest_activity sits only on a glossary rule",
        ]
    )


@pytest.mark.parametrize(
    "placed",
    [(LONG, GLOSSARY, "long_rest"), (RAGE, FEATURE, "rage")],
    ids=["glossary", "class-feature"],
)
def test_a_rest_alternative_sits_only_on_a_species(
    placed: tuple[str, RecordKind, str],
) -> None:
    (finding,) = _findings((*placed, [TRANCE]))
    assert finding == (
        f"component {placed[0]}/{placed[2]}: rest_alternative sits only on a species"
    )


def test_the_trance_is_kept_apart_from_the_glossary_long_rest() -> None:
    """Elf Trance is an alternative on the species, not an amendment of the
    Long Rest's own least length or activity, which stay as printed."""
    clean = _findings(
        (LONG, GLOSSARY, "long_rest", [LONG_LENGTH, LONG_ACTIVITY]),
        (ELF, RecordKind.SPECIES, "trance", [TRANCE]),
    )
    assert clean == []
    assert fact_from_payload(TRANCE).retains_consciousness is True


def test_a_component_states_each_at_most_once() -> None:
    found = _findings(
        (
            RAGE,
            FEATURE,
            "rage_damage",
            [RAGE_DAMAGE, {**RAGE_DAMAGE, "made_with": ["weapon"]}],
        ),  # noqa: E501
        (
            LONG,
            GLOSSARY,
            "starting",
            [LONG_START, {**LONG_START, "minimum_hit_points": 2}],
        ),  # noqa: E501
    )
    assert sorted(found) == [
        f"component {RAGE}/rage_damage: states 2 attack_damage_bonus facts; a "
        "component has at most one",
        f"component {LONG}/starting: states 2 rest_start_requirement facts; a "
        "component has at most one",
    ]


def test_the_damage_column_rides_on_the_fact() -> None:
    """Not ``progression_entry`` rows: delivered readers take every row of a
    level as something gained there, and the classes packet kept this column
    as prose for being a bonus, not an entitlement."""
    fact = fact_from_payload(RAGE_DAMAGE)
    assert [(r.level, r.bonus) for r in fact.bonus_by_level][7:10] == [
        (8, 2),
        (9, 3),
        (10, 3),
    ]
    assert "progression_entry" not in str(fact_payload(fact))


def test_a_rests_record_names_one_rest() -> None:
    (finding,) = _findings(
        (LONG, GLOSSARY, "starting", [SHORT_START]),
        (LONG, GLOSSARY, "long_rest", [LONG_LENGTH]),
    )
    assert finding == (
        f"record {LONG}: its rest facts name ['long_rest', 'short_rest']; a rest's "
        "record names one rest"
    )


def test_a_resumption_needs_its_interruption() -> None:
    (finding,) = _findings((LONG, GLOSSARY, "resuming", [LONG_RESUMPTION]))
    assert "resumes long_rest after an interruption its record does not state" in (
        finding
    )


def test_the_override_path_asks_the_same_placement() -> None:
    """``rules_authority.application`` asks this function with the final
    state; a rest rule left on a class feature is refused there too."""
    found = feature_effect_placement_violations(
        [fact_from_payload(LONG_RESUMPTION)], RecordKind.CLASS_FEATURE, "here"
    )
    assert found == ["here: rest_resumption sits only on a glossary rule"]
    assert (
        feature_effect_placement_violations(
            [fact_from_payload(RAGE_DAMAGE)], RecordKind.CLASS_FEATURE, "here"
        )
        == []
    )


def test_the_hour_threshold_carries_no_counting_basis() -> None:
    """``:1050`` as printed: one hour, with no field saying from when it is
    counted. The Owner's fresh-hour-since-resumption ruling is runtime's."""
    fact = fact_from_payload(LONG_INTERRUPTION)
    assert set(fact_payload(fact)) == {
        "family",
        "rest",
        "stopped_by",
        "benefits_of",
        "if_rested_at_least_hours",
    }
