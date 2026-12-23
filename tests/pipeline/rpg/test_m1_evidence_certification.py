"""CRD Issue 15d (#231) M1 playability evidence: what the batch's new reads
rest on is certified, under an unchanged manifest (``15b-manifest-19``) and
adapter ``15b-d20-27`` (``review-15d-m1/m1-cert/``).

* The Invisible Stalker's standing Invisible gives Advantage by
  ``glossary.invisible/surprise`` (``rules-glossary.md``:992), a governing
  component of ``start_encounter`` and ``join_encounter`` through
  ``CONDITION_RECORDS``: an override of it refuses either before any die.
  (An override of the stalker's own trait refuses by its template digest,
  ``test_standing_invisible.py``.)
* Legendary Resistance now refuses only a save a die can fail. That rests
  on the save rules and on a natural 1 failing only an attack roll
  (``play.d20_tests/natural_1``), which every route that makes a creature
  save governs.
* An attack with a weapon no Weapon Mastery choice covers now plays without
  the mastery only because no unmade choice could cover it: that rests on
  the held Weapon Mastery feature, and an override of it refuses through the
  choice's schema binding.
* A Fighting Style feat through an Ability Score Improvement rests on the
  feat, the choice's source, the qualifying style feature and the class; an
  override of any refuses.
* Protective Magic's silent path (the Mage cannot take a Reaction) rests on
  the target's template, certified per subject: an override of it refuses.
"""

from __future__ import annotations

import dataclasses
from typing import Any
from unittest.mock import MagicMock

import pytest

from afterworlds.ingestion.mechanical.representation import ConditionKind
from afterworlds.pipeline.rpg import capability
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    Operation,
    RefusalKind,
)
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from tests.pipeline.rpg import test_m1_asi_fighting_style_play as asi
from tests.pipeline.rpg import test_masteries as masteries
from tests.pipeline.rpg import test_weapon_attacks as attacks
from tests.pipeline.rpg.test_bounded_checks import _condition, _with_component
from tests.pipeline.rpg.test_encounters import (
    _fight,
    _join,
    _refused,
    _start,
    _subjects,
)
from tests.pipeline.rpg.test_weapon_attacks import _attacker, _creature
from tests.services.dnd5e_state.builders import real_index

STALKER = "monsters.invisible_stalker.invisible_stalker"
INVISIBLE_ADVANTAGE = ("glossary.invisible", "surprise")


@pytest.mark.parametrize(
    "operation", [Operation.START_ENCOUNTER, Operation.JOIN_ENCOUNTER]
)
def test_entry_governs_the_rule_the_standing_invisible_reads(
    operation: Operation,
) -> None:
    assert INVISIBLE_ADVANTAGE in set(capability._governing(real_index(), operation))


def _overridden_stalker() -> Any:
    changed = _with_component(
        real_index(), *INVISIBLE_ADVANTAGE, supplied_by_override_id="house-rule"
    )
    return dataclasses.replace(_creature(STALKER), index=changed)


def test_an_override_of_invisibles_initiative_rule_refuses_a_start() -> None:
    stalker = _overridden_stalker()
    _refused(
        RefusalKind.INCOMPATIBLE_CERTIFICATION, _attacker(), _start([stalker]), stalker
    )


def test_an_override_of_invisibles_initiative_rule_refuses_a_join() -> None:
    wizard, stalker = _attacker(), _overridden_stalker()
    dice = MagicMock()
    with pytest.raises(AdjudicationRefusal) as caught:
        D20RulesSystemAdapter().resolve_roll(
            _join([stalker], [wizard, stalker]),
            wizard,
            None,
            dice,
            False,
            _subjects(stalker),
            _fight((wizard, 30)),
        )
    dice.roll.assert_not_called()
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION


@pytest.mark.parametrize(
    "operation",
    [
        Operation.WEAPON_ATTACK,
        Operation.CREATURE_ATTACK,
        Operation.CREATURE_SAVE_EFFECT,
    ],
)
def test_a_creature_save_route_governs_what_cant_fail_rests_on(
    operation: Operation,
) -> None:
    governing = set(capability._governing(real_index(), operation))
    assert {
        ("play.d20_tests", "natural_1"),
        ("play.d20_tests", "saving_throws"),
        ("play.d20_tests", "save_dc"),
    } <= governing


def _house_ruled(index: AuthorityIndex, record_key: str) -> AuthorityIndex:
    """*index* with every component of *record_key* marked as an override's."""
    for c in index.records[record_key].components:
        index = _with_component(
            index, record_key, c.semantic_key, supplied_by_override_id="house-rule"
        )
    return index


def test_an_uncovered_mastery_attack_refuses_a_house_ruled_weapon_mastery() -> None:
    """Fighter 1, its 3 kinds chosen and none the carried Quarterstaff: the
    attack plays with no mastery on the source; with the Fighter's Weapon
    Mastery house-ruled it refuses before any die, never plays stale: the
    recorded choice is bound to the rule's override-aware schema
    (``grants.weapon_mastery``), so no extra certification is needed."""
    wolf = attacks._creature(hp=40)
    fighter = masteries._fighter("mace", items=(masteries.STAFF,))
    proposal = attacks._proposal(wolf, masteries.STAFF)
    dice = attacks._dice((15,), (3,))
    assert attacks._run(fighter, wolf, proposal, dice) is not None
    assert dice.calls[0] == "1d20"
    assert fighter.index is not None
    ruled = dataclasses.replace(
        fighter, index=_house_ruled(fighter.index, "classes.fighter.weapon_mastery")
    )
    refusal = attacks._refused(RefusalKind.INVALID_SELECTION, ruled, wolf, proposal)
    assert "classes.fighter.weapon_mastery" in refusal.detail
    assert "another schema" in refusal.detail


@pytest.mark.parametrize(
    "record", sorted(k.removeprefix("source:") for k in asi.ASI_ROUTE)
)
def test_an_asi_style_feat_refuses_when_its_route_is_house_ruled(record: str) -> None:
    archer = asi._character(
        asi.F4,
        asi.FIGHTER_4,
        asi._pick(asi.DEFENSE, asi.STYLE),
        asi._pick(asi.ARCHERY, asi._asi(asi.FTR)),
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        asi.grants.fighting_style(
            _house_ruled(asi.play.c26_index(), record),
            archer.stored.state,
            asi.ARCHERY,
        )
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION
    assert record in caught.value.detail


def test_an_attack_on_the_stalker_refuses_a_house_ruled_invisible() -> None:
    """The stalker's standing Invisible now also governs attacks on it
    (``attacks._conditions``) by ``glossary.invisible/attacks_affected``: an
    override of it refuses a weapon attack on the stalker before any die."""
    stalker = attacks._creature(STALKER, hp=40)
    wizard = attacks._attacker(attacks.CLUB)
    assert wizard.index is not None
    ruled = dataclasses.replace(
        wizard,
        index=_with_component(
            wizard.index,
            "glossary.invisible",
            "attacks_affected",
            supplied_by_override_id="house-rule",
        ),
    )
    attacks._refused(
        RefusalKind.INCOMPATIBLE_CERTIFICATION,
        ruled,
        stalker,
        attacks._proposal(stalker),
    )


MAGE = "monsters.mages.mage"


def test_protective_magics_silent_path_refuses_a_house_ruled_mage() -> None:
    """An Incapacitated Mage takes no Reaction, so the hit is not held
    (``prose_holds.refuse_hit_reaction``); the attack then rests on the
    Mage's template, and an override of it refuses before any die."""
    base = attacks._creature(MAGE, hp=40)
    state = base.stored.state.model_copy(
        update={"conditions": (_condition(ConditionKind.INCAPACITATED),)}
    )
    mage = dataclasses.replace(
        base, stored=dataclasses.replace(base.stored, state=state)
    )
    wizard = attacks._attacker(attacks.CLUB)
    proposal = attacks._proposal(mage)
    assert attacks._run(wizard, mage, proposal, attacks._dice((15,), (3,))) is not None
    assert mage.index is not None
    ruled = dataclasses.replace(mage, index=_house_ruled(mage.index, MAGE))
    attacks._refused(RefusalKind.INCOMPATIBLE_CERTIFICATION, wizard, ruled, proposal)
