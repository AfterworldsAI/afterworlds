"""CRD Issue 15d (#231) M1: the Invisible Stalker's standing Invisible at
combat entry.

"The stalker has the Invisible condition" (``monsters-A-Z.md``:10103) and
"If you're Invisible when you roll Initiative, you have Advantage on the
roll" (``rules-glossary.md``:992). Surprise gives Disadvantage
(``rules-glossary.md``:1435), and the two together cancel to one d20
(``playing-the-game.md``:409). The trait is read at the roll only
(``encounters._with_standing``): nothing is stored, so no other route and no
player surface learns of a condition from it.
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import (
    ConditionKind,
    CreatureConditionGrantFact,
)
from afterworlds.models.dnd5e_state import ActiveEffect, GrantSource
from afterworlds.models.rpg import EncounterSelection
from afterworlds.pipeline.rpg import encounters
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    Operation,
    RefusalKind,
    _governing,
)
from tests.pipeline.rpg.test_bounded_checks import _condition, _with_component
from tests.pipeline.rpg.test_encounters import (
    _dice,
    _fight,
    _join,
    _order,
    _ref,
    _refused,
    _resolve,
    _start,
    _subjects,
)
from tests.pipeline.rpg.test_weapon_attacks import _attacker, _creature
from tests.services.dnd5e_state.builders import real_index

STALKER = "monsters.invisible_stalker.invisible_stalker"
WOLF = "animals.wolf"
ADVANTAGE = ["glossary.invisible/surprise"]


def _rolls(record: Any) -> list[dict[str, Any]]:
    return list(json.loads(record.modifiers_json)["rolls"])


def _with(creature: Any, **state: Any) -> Any:
    changed = creature.stored.state.model_copy(update=state)
    return dataclasses.replace(
        creature, stored=dataclasses.replace(creature.stored, state=changed)
    )


def test_a_stalker_rolls_with_advantage_and_stores_nothing() -> None:
    wizard, stalker = _attacker(), _creature(STALKER)
    dice = _dice(10, 4)
    record = _resolve(wizard, _start([wizard, stalker]), dice, stalker)
    assert dice.calls == ["1d20", "2d20kh1"]
    _, mine = _rolls(record)
    assert (mine["advantage_sources"], mine["disadvantage_sources"]) == (ADVANTAGE, [])
    assert dict(_order(record))[str(stalker.subject_id)] == 4 + 7
    # Read for this roll only: the creature's state, and so its sheet, the
    # attack and defense routes and the scene, are untouched.
    assert stalker.stored.state.conditions == ()
    assert record.sheet_effects == ()


def test_the_writer_is_told_totals_and_never_the_condition_or_the_dice() -> None:
    """A shown start: the Writer's summary names the totals only, so neither
    the condition, its rule nor the two dice reach a player surface (the
    faces stay in the audit row, which no API reads)."""
    wizard, stalker = _attacker(), _creature(STALKER)
    record = _resolve(wizard, _start([wizard, stalker]), _dice(10, 4), stalker)
    view = D20RulesSystemAdapter().to_writer_view(record)
    assert view.player_facing_summary == (
        "Combat begins. Initiative: you 12, another creature 11. "
        "Acting order: you (12), another creature (11)."
    )
    told = view.model_dump_json().lower()
    assert "invisib" not in told and "glossary" not in told and "2d20" not in told


def test_an_unaware_stalker_joining_rolls_one_d20() -> None:
    wizard, stalker = _attacker(), _creature(STALKER)
    dice = _dice(13)
    record = D20RulesSystemAdapter().resolve_roll(
        _join([stalker], [wizard, stalker], unaware=[stalker]),
        wizard,
        None,
        dice,
        False,
        _subjects(stalker),
        _fight((wizard, 30)),
    )
    assert dice.calls == ["1d20"]
    (roll,) = _rolls(record)
    assert roll["advantage_sources"] == ADVANTAGE
    assert roll["disadvantage_sources"] == ["surprise/surprised"]


@pytest.mark.parametrize(
    "operation", [Operation.START_ENCOUNTER, Operation.JOIN_ENCOUNTER]
)
def test_both_doors_govern_the_invisible_initiative_rule(
    operation: Operation,
) -> None:
    """An override of the rule the Advantage names refuses the entry."""
    assert ("glossary.invisible", "surprise") in set(
        _governing(real_index(), operation)
    )


def test_a_recorded_invisible_is_not_counted_twice() -> None:
    wizard = _attacker()
    stalker = _with(
        _creature(STALKER), conditions=(_condition(ConditionKind.INVISIBLE),)
    )
    record = _resolve(wizard, _start([stalker]), _dice(10), stalker)
    assert [r["advantage_sources"] for r in _rolls(record)] == [ADVANTAGE]


def test_surprise_cancels_the_advantage_to_one_d20() -> None:
    wizard, stalker = _attacker(), _creature(STALKER)
    dice = _dice(9)
    record = _resolve(wizard, _start([stalker], surprised=[stalker]), dice, stalker)
    assert dice.calls == ["1d20"]
    (roll,) = _rolls(record)
    assert roll["advantage_sources"] == ADVANTAGE
    assert roll["disadvantage_sources"] == ["surprise/surprised"]
    assert _order(record) == [(str(stalker.subject_id), 16)]


def test_a_stalker_recorded_invisible_and_one_unrecorded_share_one_roll() -> None:
    wizard = _attacker()
    plain = _creature(STALKER)
    recorded = _with(
        _creature(STALKER), conditions=(_condition(ConditionKind.INVISIBLE),)
    )
    dice = _dice(10)
    record = _resolve(wizard, _start([plain, recorded]), dice, plain, recorded)
    assert dice.calls == ["2d20kh1"]
    assert [len(r["members"]) for r in _rolls(record)] == [2]


def test_an_unseen_stalker_rolls_hidden_and_apart_from_a_seen_one() -> None:
    wizard = _attacker()
    seen, unseen = _creature(STALKER), _creature(STALKER)
    proposal = _start([seen, unseen])
    assert proposal.encounter is not None
    hidden = proposal.model_copy(
        update={
            "encounter": EncounterSelection.model_validate(
                {
                    **proposal.encounter.model_dump(mode="json"),
                    "unseen": [_ref(unseen)],
                }
            )
        }
    )
    dice = _dice(10, 10)
    record = _resolve(wizard, hidden, dice, seen, unseen)
    assert dice.calls == ["2d20kh1", "2d20kh1"]
    rolls = {r["members"][0]["subject_id"]: r for r in _rolls(record)}
    assert rolls[str(unseen.subject_id)]["unseen"] is True
    assert rolls[str(seen.subject_id)]["unseen"] is False
    assert rolls[str(unseen.subject_id)]["advantage_sources"] == ADVANTAGE


def test_an_override_of_the_stalkers_traits_refuses_before_any_die() -> None:
    changed = _with_component(
        real_index(), STALKER, "traits", supplied_by_override_id="house-rule"
    )
    stalker = dataclasses.replace(_creature(STALKER), index=changed)
    _refused(
        RefusalKind.INCOMPATIBLE_CERTIFICATION,
        _attacker(),
        _start([stalker]),
        stalker,
    )


def test_an_active_effect_on_the_stalker_refuses_before_any_die() -> None:
    """Something that could suppress or change its Invisible (a recorded
    effect such as Faerie Fire) is not read here, so it refuses."""
    effect = ActiveEffect(
        instance_id="faerie-fire",
        source=GrantSource(record_key="spells.faerie_fire"),
        concentration=True,
    )
    stalker = _with(_creature(STALKER), active_effects=(effect,))
    detail = _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY, _attacker(), _start([stalker]), stalker
    )
    assert "spells.faerie_fire" in detail


@pytest.mark.parametrize(
    "change", [{"applies_when": "while in dim light"}, {"qualifier": "sometimes"}]
)
def test_a_grant_this_code_cannot_place_refuses(change: dict[str, Any]) -> None:
    index = real_index()
    record = index.records[STALKER]
    components = tuple(
        (
            (
                dataclasses.replace(
                    c,
                    facts=tuple(dataclasses.replace(f, **change) for f in c.facts),
                )
                if "qualifier" in change
                else dataclasses.replace(c, **change)
            )
            if c.semantic_key == "traits"
            else c
        )
        for c in record.components
    )
    changed = dataclasses.replace(
        index,
        records={
            **index.records,
            STALKER: dataclasses.replace(record, components=components),
        },
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        encounters._with_standing(_creature(STALKER), changed, STALKER)  # noqa: SLF001
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert "Invisibility" in caught.value.detail


def test_a_creature_without_a_standing_condition_is_unchanged() -> None:
    wolf = _creature(WOLF)
    assert encounters._with_standing(wolf, real_index(), WOLF) is wolf  # noqa: SLF001


def test_only_the_stalker_has_a_standing_condition_in_c26() -> None:
    """The sibling audit: no other record types a condition its own stat
    block gives it, so no other creature's entry changes."""
    index = real_index()
    holders = {
        key
        for key, record in index.records.items()
        for component in record.components
        for ef in component.facts
        if isinstance(ef.fact, CreatureConditionGrantFact)
    }
    assert holders == {STALKER}
