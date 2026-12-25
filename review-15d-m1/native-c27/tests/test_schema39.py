"""CRD Issue 15d C27 -- focused tests of the schema-39 families, run against
the sandbox (``../sandbox-src``), never the shared ``src``.

REVIEW MATERIAL ONLY. Run from the checkout's root:

    python -I -m pytest -c review-15d-m1/native-c27/tests/pytest.ini \
        review-15d-m1/native-c27/tests/test_schema39.py

The facts under test are read from the raw candidate (``../candidate/c27.json``).
"""

from __future__ import annotations

import dataclasses
import json
import sys
from pathlib import Path
from typing import Any

import pytest

HERE = Path(__file__).resolve().parent
SANDBOX = HERE.parent / "sandbox-src"
assert "afterworlds" not in sys.modules, "afterworlds was imported before the sandbox"
sys.path.insert(0, str(SANDBOX))

import afterworlds  # noqa: E402
from afterworlds.ingestion.mechanical.representation import (  # noqa: E402
    REPRESENTATION_SCHEMA_VERSION,
    ComponentDraft,
    ComponentHandling,
    CreatureEntryUsageFact,
    CreatureHitArmorClassReactionFact,
    CreatureReactionAllowanceFact,
    CreatureRollBonusReactionFact,
    EntrySection,
    RecordKind,
    RollContext,
    fact_from_payload,
    fact_invariant_violations,
    fact_payload,
    post_schema_3_violations,
    representation_schema_hash,
)
from afterworlds.ingestion.mechanical.schema_lift import (  # noqa: E402
    SCHEMA_38_HASH,
    SCHEMA_38_VERSION,
    SCHEMA_39_HASH,
    SCHEMA_39_VERSION,
    lift_for,
)
from afterworlds.ingestion.mechanical.validation import (  # noqa: E402
    _schema_39_references,
    feature_effect_placement_violations,
)

assert Path(afterworlds.__file__).resolve().is_relative_to(SANDBOX)

CANDIDATE = json.loads((HERE.parent / "candidate/c27.json").read_text("utf-8"))
PARRY, BURST, REACTIVE = (
    CreatureHitArmorClassReactionFact,
    CreatureRollBonusReactionFact,
    CreatureReactionAllowanceFact,
)
#: The printed Parry bonus of each stat block (monsters-A-Z.md).
PARRY_BONUS = {
    "monsters.bandits.bandit_captain": 2,
    "monsters.erinyes.erinyes": 4,
    "monsters.gladiator.gladiator": 3,
    "monsters.knight.knight": 2,
    "monsters.marilith.marilith": 5,
    "monsters.noble.noble": 2,
    "monsters.warriors.veteran_warrior": 2,
}
SPHINX = "monsters.sphinxes.sphinx_of_wonder"


def facts(cls: type) -> list[tuple[str, Any]]:
    return [
        (f["record_key"], fact_from_payload(f["fact"]))
        for f in CANDIDATE["facts"]
        if f["fact"]["family"] == cls.FAMILY.value  # type: ignore[attr-defined]
    ]


def only(cls: type) -> Any:
    ((_, fact),) = facts(cls)
    return fact


def burst_usage(**changes: Any) -> CreatureEntryUsageFact:
    payload = {
        "family": "creature_entry_usage",
        "entry": "Burst of Ingenuity",
        "section": "reaction",
        "kind": "per_day",
        "uses": 2,
        "in_lair": None,
        "minimum_d6": None,
        "forms": [],
        "recharge_after_long_rest": None,
        "requires_entry": None,
        **changes,
    }
    return fact_from_payload(payload)  # type: ignore[return-value]


def test_schema_39_identity_and_lift() -> None:
    assert REPRESENTATION_SCHEMA_VERSION == SCHEMA_39_VERSION
    assert representation_schema_hash() == SCHEMA_39_HASH
    lift = lift_for(
        (SCHEMA_38_VERSION, SCHEMA_38_HASH), (SCHEMA_39_VERSION, SCHEMA_39_HASH)
    )
    assert lift.lift_id == "5d-lift-schema-38-to-39"


def test_candidate_facts_round_trip_and_are_admitted_only_under_39() -> None:
    assert len(CANDIDATE["facts"]) == 9
    for row in CANDIDATE["facts"]:
        fact = fact_from_payload(row["fact"])
        assert fact_payload(fact) == row["fact"]
        assert not fact_invariant_violations(fact), row
        assert not post_schema_3_violations(fact, SCHEMA_39_VERSION), row
        assert post_schema_3_violations(fact, SCHEMA_38_VERSION), row


def test_parry_values_are_as_printed() -> None:
    found = dict(facts(PARRY))
    assert {k: f.armor_class_bonus for k, f in found.items()} == PARRY_BONUS
    for fact in found.values():
        assert fact.entry == "Parry" and fact.section is EntrySection.REACTION
        assert fact.range_class.value == "melee" and fact.requires_holding_weapon


def test_burst_and_reactive_values_are_as_printed() -> None:
    burst = only(BURST)
    assert (burst.entry, burst.section) == ("Burst of Ingenuity", EntrySection.REACTION)
    assert burst.rolls == (RollContext.ABILITY_CHECK, RollContext.SAVING_THROW)
    assert (burst.also_others_within_ft, burst.bonus) == (30, 2)
    reactive = only(REACTIVE)
    assert (reactive.entry, reactive.section) == ("Reactive", EntrySection.TRAIT)
    assert reactive.reactions_per_turn == 1


@pytest.mark.parametrize(
    ("cls", "changes", "needle"),
    [
        (PARRY, {"armor_class_bonus": 0}, "below its least source-valid value"),
        (PARRY, {"section": EntrySection.TRAIT}, "printed under Reactions"),
        (BURST, {"bonus": 0}, "below its least source-valid value"),
        (BURST, {"also_others_within_ft": 0}, "below its least source-valid value"),
        (BURST, {"section": EntrySection.ACTION}, "printed under Reactions"),
        (BURST, {"rolls": ()}, "names each roll once, in order"),
        (
            BURST,
            {"rolls": (RollContext.SAVING_THROW, RollContext.ABILITY_CHECK)},
            "names each roll once, in order",
        ),
        (
            BURST,
            {"rolls": (RollContext.ABILITY_CHECK, RollContext.ABILITY_CHECK)},
            "names each roll once, in order",
        ),
        (REACTIVE, {"reactions_per_turn": 0}, "below its least source-valid value"),
        (REACTIVE, {"section": EntrySection.REACTION}, "printed under Traits"),
    ],
)
def test_shape_refusals(cls: type, changes: dict[str, Any], needle: str) -> None:
    bad = dataclasses.replace(
        only(cls) if cls is not PARRY else facts(cls)[0][1], **changes
    )
    found = fact_invariant_violations(bad)
    assert any(needle in x for x in found), found


def test_self_only_roll_bonus_is_admitted() -> None:
    """``also_others_within_ft`` unset is the holder's own rolls only."""
    assert not fact_invariant_violations(
        dataclasses.replace(only(BURST), also_others_within_ft=None)
    )


@pytest.mark.parametrize("cls", [PARRY, BURST, REACTIVE])
def test_placement_creature_only_and_once(cls: type) -> None:
    fact = facts(cls)[0][1]
    assert not feature_effect_placement_violations([fact], RecordKind.CREATURE, "c")
    elsewhere = feature_effect_placement_violations(
        [fact], RecordKind.CLASS_FEATURE, "c"
    )
    assert f"c: {cls.FAMILY.value} sits only on a creature" in elsewhere  # type: ignore[attr-defined]
    twice = feature_effect_placement_violations([fact, fact], RecordKind.CREATURE, "c")
    assert any("a component has at most one" in x for x in twice), twice


def _component(*facts_: Any) -> ComponentDraft:
    return ComponentDraft(
        record_key=SPHINX,
        semantic_key="reactions",
        handling=ComponentHandling.MIXED,
        irreducibility_reason_code="contextual_applicability",
        facts=facts_,
    )


def test_burst_sits_beside_its_own_usage() -> None:
    burst = only(BURST)
    assert not _schema_39_references(burst, _component(burst_usage(), burst), "c")
    beside = "creature_roll_bonus_reaction sits beside the creature_entry_usage"
    for component in (
        _component(burst),
        _component(burst_usage(entry="Rend"), burst),
        _component(burst_usage(section="action"), burst),
    ):
        found = _schema_39_references(burst, component, "c")
        assert found and beside in found[0], found


def test_parry_and_reactive_need_no_usage() -> None:
    for cls in (PARRY, REACTIVE):
        fact = facts(cls)[0][1]
        assert not _schema_39_references(fact, _component(fact), "c")
