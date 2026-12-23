"""CRD Issue 15d (#231 M1): ordinary Magic Resistance on a creature's save.

"The <creature> has Advantage on saving throws against spells and other
magical effects" (e.g. ``monsters-A-Z.md``:924), typed in C25 as
``creature_roll_modifier`` stated ``forcing_effect_is_a_spell_or_magical``.
"An effect is magical if it is created by a spell, a magic item, or a
phenomenon that a rule labels as magical" (``rules-glossary.md``:1062).

The save is told whether its forcing effect is magical: a roster entry by
``prose_holds.MAGICAL_EFFECTS`` (the reviewed ``magic_scan``), Topple and a
death save are never magical. Magical: Advantage, combined with every other
contributor; nonmagical: an ordinary roll; not established: refused by name.
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any
from unittest.mock import MagicMock

import pytest

from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    ConditionKind,
    ContributorStated,
    CreatureRollModifierFact,
    CreatureSaveOverrideFact,
)
from afterworlds.models.dnd5e_state import ConditionInstance
from afterworlds.models.enums import RollVisibility
from afterworlds.models.rpg import CreatureSaveEffectSelection, DiceResult, RollProposal
from afterworlds.pipeline.rpg import lifecycle
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.defense import facts_of
from afterworlds.pipeline.rpg.saves import prepare as prepare_save
from afterworlds.services.dnd5e_state.turn import TurnCreature
from tests.pipeline.rpg.test_ac1_contributor_comparison import (
    _begin_turn as _ac1_begin_turn,
)
from tests.pipeline.rpg.test_ac1_contributor_comparison import (
    _creature as _spec_creature,
)
from tests.pipeline.rpg.test_creature_attacks import _bite, _medium_wizard, _ref
from tests.pipeline.rpg.test_creature_effects import _breath, _wyrmling
from tests.pipeline.rpg.test_masteries import STAFF, _fighter, _mastery
from tests.pipeline.rpg.test_weapon_attacks import _creature, _proposal, _run
from tests.services.dnd5e_state.builders import real_index

VROCK = "monsters.vrock.vrock"
MR = f"{VROCK}/Magic Resistance"
SPHINX = "monsters.sphinxes.sphinx_of_valor"
GHOUL = "monsters.ghoul.ghoul"


def _holders() -> dict[str, bool]:
    """Every typed ordinary Magic Resistance holder: whether it also has a
    save override (Legendary Resistance), which must keep refusing."""
    index = real_index()
    out = {}
    for key in index.records:
        if not key.startswith("monsters."):
            continue
        facts = list(facts_of(index, key))
        if any(
            isinstance(f, CreatureRollModifierFact)
            and f.applies_when is not None
            and f.applies_when.stated
            is ContributorStated.FORCING_EFFECT_IS_A_SPELL_OR_MAGICAL
            for f in facts
        ):
            out[key] = any(isinstance(f, CreatureSaveOverrideFact) for f in facts)
    return out


HOLDERS = _holders()


class _Dice:
    """Scripted d20s: each call takes the next tuple of faces, keeps the
    highest for ``kh``, lowest for ``kl``; other dice roll 3 each."""

    def __init__(self, *d20s: tuple[int, ...]) -> None:
        self.d20s: list[tuple[int, ...]] = list(d20s)
        self.calls: list[str] = []
        self.mock = MagicMock()
        self.mock.roll.side_effect = self.roll

    def roll(self, expression: str) -> DiceResult:
        self.calls.append(expression)
        if "d20" not in expression:
            return DiceResult(expression=expression, raw_rolls=(3,), chosen=3)
        faces = self.d20s.pop(0)
        chosen = min(faces) if "kl" in expression else max(faces)
        return DiceResult(expression=expression, raw_rolls=faces, chosen=chosen)


def _with_conditions(creature: TurnCreature, *kinds: ConditionKind) -> TurnCreature:
    conditions = tuple(
        ConditionInstance(
            instance_id=f"mr-{k.value}",
            condition=k,
            visibility="visible",  # type: ignore[arg-type]
        )
        for k in kinds
    )
    state = creature.stored.state.model_copy(update={"conditions": conditions})
    return dataclasses.replace(
        creature, stored=dataclasses.replace(creature.stored, state=state)
    )


def _roar(source: TurnCreature, target: TurnCreature, dice: _Dice) -> dict[str, Any]:
    proposal = RollProposal(
        check_label="Third Roar",
        subsystem_tag="save_effect",
        visibility=RollVisibility.SHOWN,
        operation="creature_save_effect",
        creature_save_effect=CreatureSaveEffectSelection(
            source=_ref(source),
            entry="Third Roar",
            targets=(_ref(target),),
            enemies_in_area=(_ref(target),),
        ),
    )
    record = D20RulesSystemAdapter().resolve_roll(
        proposal,
        _medium_wizard(),
        None,
        dice.mock,
        False,
        {("creature", str(s.subject_id)): s for s in (source, target)},
    )
    [result] = json.loads(record.modifiers_json)["targets"]
    return dict(result)


# ---------------------------------------------------------------------------
# Membership: every holder, each classification
# ---------------------------------------------------------------------------


def test_the_typed_holders_are_the_34_ordinary_holders() -> None:
    assert len(HOLDERS) == 34
    assert sorted(k for k, lr in HOLDERS.items() if lr) == [
        "monsters.balor.balor",
        "monsters.mummies.mummy_lord",
        "monsters.pit_fiend.pit_fiend",
        "monsters.solar.solar",
        "monsters.tarrasque.tarrasque",
        "monsters.unicorn.unicorn",
    ]
    # Greater Magic Resistance is a separate, untyped prose hold.
    assert "monsters.rakshasa.rakshasa" not in HOLDERS


@pytest.mark.parametrize("template", sorted(HOLDERS))
def test_each_holder_saves_by_the_forcing_effects_classification(
    template: str,
) -> None:
    holder = _creature(template, hp=50)
    where = f"{template}/Magic Resistance"
    if HOLDERS[template]:
        # Legendary Resistance is not disregarded once Magic Resistance is
        # settled: it still refuses, by name, either way.
        for magical in (True, False):
            with pytest.raises(AdjudicationRefusal) as caught:
                prepare_save(holder, AbilityScore.DEXTERITY, 15, "t", magical=magical)
            assert "Legendary Resistance" in caught.value.detail
    else:
        magical = prepare_save(holder, AbilityScore.DEXTERITY, 15, "t", magical=True)
        assert magical.advantage_sources == (where,)
        assert magical.expression == "2d20kh1"
        plain = prepare_save(holder, AbilityScore.DEXTERITY, 15, "t", magical=False)
        assert plain.advantage_sources == () and plain.expression == "1d20"
        assert plain.modifier == magical.modifier
    # Unestablished: refused, never assumed either way.
    with pytest.raises(AdjudicationRefusal) as caught:
        prepare_save(holder, AbilityScore.DEXTERITY, 15, "t")
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY


def test_advantage_and_restrained_disadvantage_cancel() -> None:
    restrained = _with_conditions(_creature(VROCK, hp=104), ConditionKind.RESTRAINED)
    save = prepare_save(restrained, AbilityScore.DEXTERITY, 15, "t", magical=True)
    assert save.advantage_sources == (MR,)
    assert save.disadvantage_sources and save.expression == "1d20"
    # Not on a Constitution save: Restrained concerns Dexterity only.
    con = prepare_save(restrained, AbilityScore.CONSTITUTION, 15, "t", magical=True)
    assert con.expression == "2d20kh1"


def test_magic_resistance_beside_paralysis_keeps_the_automatic_failure() -> None:
    paralyzed = _with_conditions(_creature(VROCK, hp=104), ConditionKind.PARALYZED)
    save = prepare_save(paralyzed, AbilityScore.DEXTERITY, 15, "t", magical=True)
    assert save.advantage_sources == (MR,) and save.automatic_failure


# ---------------------------------------------------------------------------
# Production routes
# ---------------------------------------------------------------------------


def test_a_magical_roar_gives_the_holder_advantage() -> None:
    """'The sphinx emits a magical roar' (:16154): Constitution DC 20, the
    higher of 3 and 18 kept."""
    dice = _Dice((3, 18))
    result = _roar(_creature(SPHINX, hp=200), _creature(VROCK, hp=104), dice)
    assert "2d20kh1" in dice.calls
    save = result["save"]
    assert save["raw_rolls"] == [3, 18] and MR in json.dumps(save)


def test_the_same_roar_on_a_creature_without_the_trait_rolls_one_die() -> None:
    dice = _Dice((3,))
    result = _roar(_creature(SPHINX, hp=200), _creature("monsters.ogre.ogre", 68), dice)
    assert "2d20kh1" not in dice.calls and result["save"]["raw_rolls"] == [3]


def test_a_breath_on_the_holder_is_an_ordinary_save() -> None:
    """A dragon's breath is no spell, magic item or labelled phenomenon."""
    dice = _Dice((20,))
    dragon, vrock = _wyrmling(), _creature(VROCK, hp=104)
    record = D20RulesSystemAdapter().resolve_roll(
        _breath(dragon, vrock),
        _medium_wizard(),
        None,
        dice.mock,
        False,
        {("creature", str(s.subject_id)): s for s in (dragon, vrock)},
    )
    [result] = json.loads(record.modifiers_json)["targets"]
    assert [c for c in dice.calls if "d20" in c] == ["1d20"]
    assert "Magic Resistance" not in json.dumps(result)
    assert result["save"]["raw_rolls"] == [20]


@pytest.mark.parametrize(("face", "prone"), [(1, True), (20, False)])
def test_topple_on_the_holder_is_an_ordinary_save(face: int, prone: bool) -> None:
    vrock = _creature(VROCK, hp=104)
    fighter = _fighter("quarterstaff", items=(STAFF,))
    dice = _Dice((15,), (face,))
    record = _run(fighter, vrock, _proposal(vrock, STAFF, mastery=True), dice.mock)
    save = _mastery(record)["save"]
    assert dice.calls.count("1d20") == 2 and "2d20kh1" not in dice.calls
    assert save["ability"] == "constitution" and "Magic Resistance" not in str(save)
    applied = [e for e in record.sheet_effects if e.operation == "apply_condition"]
    assert bool(applied) is prone


def test_a_ghoul_claw_rider_on_the_holder_is_an_ordinary_save() -> None:
    ghoul, vrock = _creature(GHOUL, hp=22), _creature(VROCK, hp=104)
    proposal = _bite(ghoul, vrock)
    assert proposal.creature_attack is not None
    proposal = proposal.model_copy(
        update={
            "creature_attack": proposal.creature_attack.model_copy(
                update={"entry": "Claw"}
            )
        }
    )
    dice = _Dice((19,), (2,))  # the claw hits; the Vrock fails its save
    record = D20RulesSystemAdapter().resolve_roll(
        proposal,
        _medium_wizard(),
        None,
        dice.mock,
        False,
        {("creature", str(s.subject_id)): s for s in (ghoul, vrock)},
    )
    assert "2d20kh1" not in dice.calls
    assert "Magic Resistance" not in record.modifiers_json
    paralyzed = [
        json.loads(e.value_json)["condition"]
        for e in record.sheet_effects
        if e.operation == "apply_condition"
    ]
    assert paralyzed == ["paralyzed"]


def test_a_death_save_under_character_treatment_is_not_against_magic() -> None:
    """A Vrock the GameMaster treats as a character, at 0 Hit Points: no
    effect forces a death save, so Magic Resistance neither applies nor
    refuses it."""
    vrock = _spec_creature(
        {"creature": VROCK, "hp": 104, "down": True, "treatment": "character"}
    )
    prepared = lifecycle.prepare(vrock)
    assert prepared.expression == "1d20"
    assert prepared.advantage_sources == ()


def test_the_turn_start_death_save_route_rolls_it_plain() -> None:
    """The same Vrock through the adapter's ``begin_turn``: its death save
    rolls one die (a 10, a success) with no Magic Resistance."""
    result = _ac1_begin_turn(
        {
            "subject": {
                "creature": VROCK,
                "hp": 104,
                "down": True,
                "treatment": "character",
            }
        }
    )
    modifiers = result["modifiers"]
    assert modifiers["operation"] == "death_saving_throw"
    assert modifiers["result"] == "success"
    assert modifiers["advantage_sources"] == []
    assert "Magic Resistance" not in json.dumps(modifiers)
    [(target, value)] = result["effects"]
    assert target == "death_state" and json.loads(value)["successes"] == 1


def test_the_unestablished_direct_save_still_refuses_by_name() -> None:
    with pytest.raises(AdjudicationRefusal) as caught:
        prepare_save(_creature(VROCK, hp=104), AbilityScore.DEXTERITY, 13, "t")
    assert "Magic Resistance" in caught.value.detail
