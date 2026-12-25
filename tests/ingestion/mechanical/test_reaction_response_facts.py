"""Schema 39 families (CRD Issue 15d, recorded C27).

C27 records three creature Reaction families from ``monsters-A-Z.md``:

- ``creature_hit_armor_class_reaction``: the seven Parry Reactions (Bandit
  Captain, Erinyes, Gladiator, Knight, Marilith, Noble, Veteran Warrior), an
  Armor Class bonus against a melee attack roll that hits, while holding a
  weapon;
- ``creature_roll_bonus_reaction``: the Sphinx of Wonder's Burst of Ingenuity,
  a bonus to an ability check or saving throw by itself or a creature within
  30 feet. Its 2/Day is the entry's accepted ``creature_entry_usage``, beside
  which it must sit;
- ``creature_reaction_allowance``: the Marilith's Reactive trait, one Reaction
  on every turn.

The payloads are those the recorded C27 candidate
(``review-15d-m1/native-c27/candidate/c27.json``) types, written out
literally. The tests cover the payload boundary, the intrinsic invariants,
schema legality, placement and Burst's usage reference, on those payloads and
on wrong versions of them. The native C27 packet's malformed variants cover
the whole-release rules.
"""

from __future__ import annotations

from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import (
    ComponentDraft,
    ComponentHandling,
    RecordKind,
    fact_from_payload,
    fact_invariant_violations,
    fact_payload,
    post_schema_3_violations,
)
from afterworlds.ingestion.mechanical.schema_lift import (
    SCHEMA_38_VERSION,
    SCHEMA_39_VERSION,
)
from afterworlds.ingestion.mechanical.validation import (
    _schema_39_references,
    feature_effect_placement_violations,
)

#: Parry (monsters-A-Z.md:1091, Bandit Captain): "The captain adds 2 to its AC
#: against one melee attack roll that would hit it. To do so, the captain must
#: be holding a weapon." Knight (:10280), Noble (:12409) and Veteran Warrior
#: (:17976) print the same +2.
PARRY_2: dict[str, Any] = {
    "family": "creature_hit_armor_class_reaction",
    "entry": "Parry",
    "section": "reaction",
    "range_class": "melee",
    "requires_holding_weapon": True,
    "armor_class_bonus": 2,
}
#: Gladiator (:7171), +3.
PARRY_3: dict[str, Any] = {**PARRY_2, "armor_class_bonus": 3}
#: Erinyes (:5882), +4.
PARRY_4: dict[str, Any] = {**PARRY_2, "armor_class_bonus": 4}
#: Marilith (:11165), +5.
PARRY_5: dict[str, Any] = {**PARRY_2, "armor_class_bonus": 5}
#: Burst of Ingenuity (:15976): a +2 bonus to an ability check or saving throw
#: of the sphinx or a creature within 30 feet of it.
BURST: dict[str, Any] = {
    "family": "creature_roll_bonus_reaction",
    "entry": "Burst of Ingenuity",
    "section": "reaction",
    "rolls": ["ability_check", "saving_throw"],
    "also_others_within_ft": 30,
    "bonus": 2,
}
#: Reactive (:11143): the marilith can take one Reaction on every turn.
REACTIVE: dict[str, Any] = {
    "family": "creature_reaction_allowance",
    "entry": "Reactive",
    "section": "trait",
    "reactions_per_turn": 1,
}
#: Burst's accepted 2/Day (C20/C21), which C27 does not restate.
BURST_USAGE: dict[str, Any] = {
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
}

#: The schema-39-only payloads C27 types (one per distinct payload).
ALL = [PARRY_2, PARRY_3, PARRY_4, PARRY_5, BURST, REACTIVE]
IDS = ["parry-2", "parry-3", "parry-4", "parry-5", "burst", "reactive"]


@pytest.mark.parametrize("payload", ALL, ids=IDS)
def test_each_payload_round_trips_and_is_schema_39_only(
    payload: dict[str, Any],
) -> None:
    fact = fact_from_payload(payload)
    assert fact_invariant_violations(fact) == ()
    assert fact_payload(fact) == payload
    assert post_schema_3_violations(fact, SCHEMA_39_VERSION) == []
    assert post_schema_3_violations(fact, SCHEMA_38_VERSION)


def test_a_self_only_roll_bonus_is_admitted() -> None:
    """``also_others_within_ft`` unset is the holder's own rolls only."""
    fact = fact_from_payload({**BURST, "also_others_within_ft": None})
    assert fact_invariant_violations(fact) == ()


@pytest.mark.parametrize(
    "payload",
    [
        {**PARRY_2, "armor_class_bonus": 0},
        {**PARRY_2, "section": "trait"},
        {**BURST, "bonus": 0},
        {**BURST, "also_others_within_ft": 0},
        {**BURST, "section": "action"},
        {**BURST, "rolls": []},
        {**BURST, "rolls": ["saving_throw", "ability_check"]},
        {**BURST, "rolls": ["ability_check", "ability_check"]},
        {**REACTIVE, "reactions_per_turn": 0},
        {**REACTIVE, "section": "reaction"},
    ],
    ids=[
        "parry-zero",
        "parry-as-a-trait",
        "burst-zero",
        "burst-zero-range",
        "burst-as-an-action",
        "burst-no-rolls",
        "burst-rolls-reversed",
        "burst-roll-twice",
        "reactive-zero",
        "reactive-as-a-reaction",
    ],
)
def test_a_wrong_shape_is_refused(payload: dict[str, Any]) -> None:
    assert fact_invariant_violations(fact_from_payload(payload))


@pytest.mark.parametrize(
    "payload",
    [{**PARRY_2, "trigger": "hit"}, {**REACTIVE, "per_round": 1}],
    ids=["parry-field", "reactive-field"],
)
def test_an_unknown_field_is_refused_at_the_payload_boundary(
    payload: dict[str, Any],
) -> None:
    with pytest.raises(ValueError):
        fact_from_payload(payload)


@pytest.mark.parametrize(
    "payload", [PARRY_2, BURST, REACTIVE], ids=["parry", "burst", "reactive"]
)
def test_each_family_is_placed_once_on_a_creature(payload: dict[str, Any]) -> None:
    fact = fact_from_payload(payload)
    name = payload["family"]
    assert not feature_effect_placement_violations([fact], RecordKind.CREATURE, name)
    for kind in (RecordKind.CLASS_FEATURE, RecordKind.FEAT, RecordKind.GENERAL_RULE):
        assert feature_effect_placement_violations([fact], kind, name), kind
    assert feature_effect_placement_violations([fact, fact], RecordKind.CREATURE, name)


def _component(*payloads: dict[str, Any]) -> ComponentDraft:
    return ComponentDraft(
        record_key="monsters.sphinxes.sphinx_of_wonder",
        semantic_key="reactions",
        handling=ComponentHandling.MIXED,
        irreducibility_reason_code="contextual_applicability",
        facts=tuple(fact_from_payload(p) for p in payloads),
    )


def test_burst_sits_beside_its_own_entrys_usage() -> None:
    burst = fact_from_payload(BURST)
    assert not _schema_39_references(burst, _component(BURST_USAGE, BURST), "c")
    for component in (
        _component(BURST),
        _component({**BURST_USAGE, "entry": "Rend"}, BURST),
        _component({**BURST_USAGE, "section": "action"}, BURST),
    ):
        assert _schema_39_references(burst, component, "c"), component


@pytest.mark.parametrize("payload", [PARRY_2, REACTIVE], ids=["parry", "reactive"])
def test_parry_and_reactive_need_no_usage(payload: dict[str, Any]) -> None:
    fact = fact_from_payload(payload)
    assert not _schema_39_references(fact, _component(payload), "c")
