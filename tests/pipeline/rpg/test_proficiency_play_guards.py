"""CRD Issue 15d, AC2 -- the judge's gate and the play readers (#231 review).

* The gate: a historic binding that types no level-1 grant is not judged; a
  binding that types the rest but lacks (or overrides away) one family is
  judged, and only that family's field is refused, by name.
* Play: a sheet stored before the judge, missing a fixed grant a held source
  states (a Fighter's Strength save), never rolls the affected save or check
  with the wrong bonus. It is refused before any die, nothing moves, unrelated
  rolls go ahead, and after the sheet's repair the same roll carries the
  bonus once. A value two sources give is answered once, from either record.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable
from unittest.mock import MagicMock

import pytest

from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    DieSize,
    GrantContext,
    SavingThrowProficiencyGrantFact,
    Skill,
    WeaponCategory,
)
from afterworlds.models.dnd5e_state import (
    ClassLevel,
    Dnd5eCharacterState,
    HitPointGain,
    OriginSelection,
)
from afterworlds.models.dnd5e_vocabulary import ArmorCategory
from afterworlds.models.enums import RollVisibility
from afterworlds.models.rpg import DiceResult, RollProposal
from afterworlds.pipeline.rpg import proficiency_legality as pl
from afterworlds.pipeline.rpg import saves
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.errors import FailureCode
from tests.rpg_characters import srd_character
from tests.services.dnd5e_state.builders import (
    complete_character,
    legal_character,
    real_index,
    with_legal_grants,
)

A = AbilityScore
FIGHTER = "classes.fighter"
THIEVES = ("equipment.tools.thieves_tools", "thieves_tools")
LONGSWORD = "equipment.weapons.longsword"


def _stripped(
    index: AuthorityIndex,
    drop: Callable[[str, object], bool],
    overridden: frozenset[str] = frozenset(),
) -> AuthorityIndex:
    """*index* without the facts *drop* names, as a suppressing override (or
    a binding typed before C16) leaves it."""
    records = {
        key: dataclasses.replace(
            record,
            components=tuple(
                dataclasses.replace(
                    c, facts=tuple(f for f in c.facts if not drop(key, f.fact))
                )
                for c in record.components
            ),
        )
        for key, record in index.records.items()
    }
    return dataclasses.replace(index, records=records, overridden=overridden)


def _fighter_save_suppressed() -> AuthorityIndex:
    return _stripped(
        real_index(),
        lambda key, fact: key == FIGHTER
        and isinstance(fact, SavingThrowProficiencyGrantFact),
        frozenset({FIGHTER}),
    )


def _without(state: Dnd5eCharacterState, name: str, keep: Callable[[object], bool]):  # type: ignore[no-untyped-def]
    return state.model_copy(
        update={name: tuple(g for g in getattr(state, name) or () if keep(g))}
    )


def _fighter() -> Dnd5eCharacterState:
    return legal_character(real_index(), FIGHTER, 1, hit_die=DieSize.D10)


def _old_fighter() -> Dnd5eCharacterState:
    """A legal Fighter 1 stored without its Strength save."""
    return _without(
        _fighter(),
        "saving_throw_proficiencies",
        lambda g: g.ability is not A.STRENGTH,  # type: ignore[attr-defined]
    )


def _refused(call: Callable[[], object]) -> AdjudicationRefusal:
    with pytest.raises(AdjudicationRefusal) as caught:
        call()
    return caught.value


# ---------------------------------------------------------------------------
# The gate
# ---------------------------------------------------------------------------


def test_the_official_binding_judges_every_family() -> None:
    index = real_index()
    assert pl.unjudged(index, _fighter()) == {}
    assert pl.grant_failures(index, _fighter()) == ()


def test_a_suppressed_save_family_refuses_saves_and_judges_the_rest() -> None:
    """The defect: suppressing only the Fighter's level-1 save fact used to
    leave the whole cohort unjudged (an omitted Heavy training passed)."""
    index = _fighter_save_suppressed()
    no_saves = _without(_fighter(), "saving_throw_proficiencies", lambda g: False)
    no_heavy = _without(
        no_saves,
        "armor_training",
        lambda g: g.category is not ArmorCategory.HEAVY,  # type: ignore[attr-defined]
    )
    assert pl.stated(index, no_heavy)
    assert [(f.code, f.path, f.detail) for f in pl.grant_failures(index, no_heavy)] == [
        (
            FailureCode.MISSING_STATE,
            "armor_training",
            "classes.fighter/core_traits grants heavy training, which is not "
            "recorded",
        ),
        (
            FailureCode.MISSING_AUTHORITY,
            "saving_throw_proficiencies",
            "classes.fighter states no typed level-1 saving throw grant under "
            "this binding (an applied override changed it), so the character's "
            "saving throw proficiencies cannot be judged against it",
        ),
    ]
    # Repair still adds what the typed families determine, and nothing else.
    repaired, changes = pl.repaired(index, no_heavy)
    assert changes == ("heavy training from classes.fighter/core_traits added",)
    assert repaired.saving_throw_proficiencies == ()


def test_a_suppressed_family_without_an_override_marker_is_still_refused() -> None:
    """Incomplete current authority (the fact absent, no override recorded)
    is refused like an overridden one, without the override's note."""
    index = _stripped(
        real_index(),
        lambda key, fact: key == FIGHTER
        and isinstance(fact, SavingThrowProficiencyGrantFact),
    )
    state = _without(_fighter(), "saving_throw_proficiencies", lambda g: False)
    why = pl.unjudged(index, state)["saving_throw_proficiencies"]
    assert why.startswith("classes.fighter states no typed level-1 saving throw")
    assert "override" not in why


def test_a_historic_binding_is_not_judged_and_plays_as_before() -> None:
    """A binding typing no level-1 grant at all (before C16) is not judged,
    and the play readers add no refusal of their own on it."""
    index = _stripped(
        real_index(),
        lambda _, fact: getattr(fact, "context", None)
        is GrantContext.LEVEL_1_CHARACTER,
    )
    state = _without(_fighter(), "saving_throw_proficiencies", lambda g: False)
    assert not pl.stated(index, state)
    assert pl.unjudged(index, state) == {} and pl.grant_failures(index, state) == ()
    prepared = saves.prepare(srd_character(state, index=index), A.STRENGTH, 12, "x")
    assert "proficiency_bonus" not in prepared.breakdown
    # An override on the class record does not make a historic binding judged.
    touched = dataclasses.replace(index, overridden=frozenset({FIGHTER}))
    assert not pl.stated(touched, state) and pl.grant_failures(touched, state) == ()
    saves.prepare(srd_character(state, index=touched), A.STRENGTH, 12, "x")


def test_a_later_class_without_its_multiclass_grant_is_refused_by_name() -> None:
    index = _stripped(
        real_index(),
        lambda key, fact: key == "classes.rogue.as_a_multiclass_character"
        and type(fact).__name__ == "MulticlassProficiencyGrantFact",
    )
    base = _fighter()
    state = base.model_copy(
        update={
            "classes": (
                *(base.classes or ()),
                ClassLevel(class_record_key="classes.rogue", level=1, hit_die="d8"),
            ),
            "level_history": (FIGHTER, "classes.rogue"),
        }
    )
    gaps = pl.unjudged(index, state)
    assert set(gaps) == {
        "saving_throw_proficiencies",
        "armor_training",
        "weapon_proficiencies",
        "tool_proficiencies",
    }
    assert all(
        g.startswith("classes.rogue.as_a_multiclass_character states no typed")
        for g in gaps.values()
    )


# ---------------------------------------------------------------------------
# Play: affected rolls refuse before a die; unaffected ones go ahead
# ---------------------------------------------------------------------------


def test_an_omitted_save_refuses_that_save_only_and_repair_restores_it() -> None:
    index = real_index()
    old = _old_fighter()
    character = srd_character(old)
    refusal = _refused(lambda: saves.prepare(character, A.STRENGTH, 12, "x"))
    assert refusal.kind is RefusalKind.MISSING_STATE
    assert refusal.detail == (
        "strength saving throw: classes.fighter/core_traits grants strength "
        "saving throw proficiency, which the sheet does not record; repair the "
        "sheet to add it"
    )
    # Unrelated rolls: the Athletics climb (no source gives it) rolls its
    # die; the recorded Constitution save; a save no source gives.
    record, dice = _climb(character, 10)
    dice.roll.assert_called_once_with("1d20")
    assert record.total == 10 - 1  # Str 8, no Athletics proficiency
    assert (
        saves.prepare(character, A.CONSTITUTION, 12, "x").breakdown["proficiency_bonus"]
        == 2
    )
    assert "proficiency_bonus" not in (
        saves.prepare(character, A.DEXTERITY, 12, "x").breakdown
    )
    # The sheet's repair adds it; the same save then carries the bonus once.
    repaired, changes = pl.repaired(index, old)
    assert changes == (
        "strength saving throw proficiency from classes.fighter/core_traits added",
    )
    after = saves.prepare(srd_character(repaired), A.STRENGTH, 12, "x")
    assert after.breakdown == {"strength_modifier": -1, "proficiency_bonus": 2}


def test_an_overridden_save_family_refuses_saves_but_not_checks() -> None:
    index = _fighter_save_suppressed()
    state = _without(_fighter(), "saving_throw_proficiencies", lambda g: False)
    character = srd_character(state, index=index)
    refusal = _refused(lambda: saves.prepare(character, A.STRENGTH, 12, "x"))
    assert refusal.kind is RefusalKind.MISSING_AUTHORITY
    assert "an applied override changed it" in refusal.detail
    record, dice = _climb(character, 10)
    dice.roll.assert_called_once_with("1d20")
    assert record.outcome == "failure"


CLIMB = RollProposal(
    check_label="Athletics Check",
    subsystem_tag="climb",
    visibility=RollVisibility.SHOWN,
    operation="fixed_dc_check",
    check_identity="glossary.climbing/difficult_climb",
)


def _climb(character: object, raw: int) -> tuple[object, MagicMock]:
    dice = MagicMock()
    dice.roll.side_effect = lambda e: DiceResult(
        expression=e, raw_rolls=(raw,), chosen=raw
    )
    record = D20RulesSystemAdapter().resolve_roll(
        CLIMB, character, None, dice, gm_cheating=False  # type: ignore[arg-type]
    )
    return record, dice


def _soldier() -> Dnd5eCharacterState:
    """A legal Fighter with the Soldier background (Athletics, Intimidation)."""
    index = real_index()
    base = complete_character(index, FIGHTER, 1, hit_die=DieSize.D10)
    return with_legal_grants(
        index,
        base.model_copy(
            update={
                "background": OriginSelection(record_key="character_origins.soldier")
            }
        ),
    )


def test_an_omitted_background_skill_refuses_its_check_before_the_die() -> None:
    index = real_index()
    old = _without(
        _soldier(),
        "skill_proficiencies",
        lambda g: g.skill is not Skill.ATHLETICS,  # type: ignore[attr-defined]
    )
    character = srd_character(old)
    dice = MagicMock()
    with pytest.raises(AdjudicationRefusal) as caught:
        D20RulesSystemAdapter().resolve_roll(
            CLIMB, character, None, dice, gm_cheating=False
        )
    dice.roll.assert_not_called()
    assert caught.value.kind is RefusalKind.MISSING_STATE
    assert caught.value.detail.startswith(
        "athletics check: character_origins.soldier/skill_proficiencies grants "
        "athletics proficiency"
    )
    # A save is unaffected by the missing skill.
    assert (
        saves.prepare(character, A.STRENGTH, 12, "x").breakdown["proficiency_bonus"]
        == 2
    )
    repaired, _ = pl.repaired(index, old)
    record, _ = _climb(srd_character(repaired), 10)
    assert record.total == 10 - 1 + 2  # Str 8 and the bonus, once


def test_armor_weapon_and_tool_omissions_refuse_only_their_own_reading() -> None:
    index = real_index()
    fighter = _fighter()
    no_heavy = _without(
        fighter,
        "armor_training",
        lambda g: g.category is not ArmorCategory.HEAVY,  # type: ignore[attr-defined]
    )
    refusal = _refused(lambda: pl.armor_training(index, no_heavy, ArmorCategory.HEAVY))
    assert refusal.kind is RefusalKind.MISSING_STATE and "heavy" in refusal.detail
    assert pl.armor_training(index, no_heavy, ArmorCategory.LIGHT)
    no_martial = _without(
        fighter,
        "weapon_proficiencies",
        lambda g: g.category is not WeaponCategory.MARTIAL,  # type: ignore[attr-defined]
    )
    refusal = _refused(
        lambda: pl.weapon_proficiency(
            index, no_martial, LONGSWORD, WeaponCategory.MARTIAL, frozenset()
        )
    )
    assert refusal.detail.startswith(f"attack with {LONGSWORD}: classes.fighter")
    assert pl.weapon_proficiency(
        index,
        no_martial,
        "equipment.weapons.dagger",
        WeaponCategory.SIMPLE,
        frozenset(),
    )
    rogue = legal_character(index, "classes.rogue", 1, hit_die=DieSize.D8)
    assert pl.tool_proficiency(index, rogue, *THIEVES)
    no_tools = _without(rogue, "tool_proficiencies", lambda g: False)
    refusal = _refused(lambda: pl.tool_proficiency(index, no_tools, *THIEVES))
    assert "classes.rogue/core_traits grants thieves_tools" in refusal.detail
    # A tool no held source gives is simply not proficient.
    assert not pl.tool_proficiency(
        index, rogue, "equipment.tools.herbalism_kit", "herbalism_kit"
    )


def test_an_overlap_answers_once_from_either_record() -> None:
    """Fighter then Paladin: Martial weapons and Heavy-free armor from both.
    With one source's record gone the other still answers (a provenance
    omission for review and repair, not a wrong roll); with both gone the
    reading refuses."""
    index = real_index()
    base = complete_character(index, FIGHTER, 1, hit_die=DieSize.D10)
    both = with_legal_grants(
        index,
        base.model_copy(
            update={
                "classes": (
                    *(base.classes or ()),
                    ClassLevel(
                        class_record_key="classes.paladin", level=1, hit_die="d10"
                    ),
                ),
                "level_history": (FIGHTER, "classes.paladin"),
                "hit_point_gains": (
                    HitPointGain(method="level_1"),
                    HitPointGain(method="fixed"),
                ),
            }
        ),
    )

    def martial(keep: Callable[[object], bool]) -> Dnd5eCharacterState:
        return _without(
            both,
            "weapon_proficiencies",
            lambda g: g.category is not WeaponCategory.MARTIAL or keep(g),  # type: ignore[attr-defined]
        )

    def proficient(state: Dnd5eCharacterState) -> bool:
        return pl.weapon_proficiency(
            index, state, LONGSWORD, WeaponCategory.MARTIAL, frozenset()
        )

    assert proficient(both) is True
    paladin_only = martial(lambda g: g.source.record_key != FIGHTER)  # type: ignore[attr-defined]
    assert proficient(paladin_only) is True
    assert any(
        f.path == "weapon_proficiencies" for f in pl.grant_failures(index, paladin_only)
    )
    neither = martial(lambda g: False)
    assert _refused(lambda: proficient(neither)).kind is RefusalKind.MISSING_STATE


# ---------------------------------------------------------------------------
# The same readings through the operations that consume them
# ---------------------------------------------------------------------------


def _no_dice(run: Callable[[MagicMock], object]) -> AdjudicationRefusal:
    dice = MagicMock()
    with pytest.raises(AdjudicationRefusal) as caught:
        run(dice)
    dice.roll.assert_not_called()
    return caught.value


def test_a_weapon_attack_refuses_an_omitted_martial_proficiency_before_the_die() -> (
    None
):
    from tests.pipeline.rpg.test_weapon_attacks import (
        _creature,
        _dice,
        _proposal,
        _run,
        _wielded,
    )

    longsword = _wielded(LONGSWORD)
    no_martial = _without(
        _fighter(),
        "weapon_proficiencies",
        lambda g: g.category is not WeaponCategory.MARTIAL,  # type: ignore[attr-defined]
    )
    wolf = _creature()
    attacker = srd_character(no_martial, items=(longsword,))
    refusal = _no_dice(lambda d: _run(attacker, wolf, _proposal(wolf, longsword), d))
    assert refusal.kind is RefusalKind.MISSING_STATE
    assert refusal.detail.startswith(f"attack with {LONGSWORD}: classes.fighter")
    trained = srd_character(_fighter(), items=(longsword,))
    record = _run(trained, wolf, _proposal(wolf, longsword), _dice((15,), (3,)))
    assert '"proficiency_bonus": 2' in record.modifiers_json


def test_armor_class_refuses_an_omitted_shield_training_before_the_die() -> None:
    from tests.pipeline.rpg.test_creature_attacks import _bite, _resolve, _subjects
    from tests.pipeline.rpg.test_weapon_attacks import SHIELD, _creature, _dice

    no_shield = _without(
        _fighter(),
        "armor_training",
        lambda g: g.category is not ArmorCategory.SHIELD,  # type: ignore[attr-defined]
    )
    wolf = _creature()
    target = srd_character(no_shield, items=(SHIELD,))
    refusal = _no_dice(
        lambda d: _resolve(_bite(wolf, target), target, _subjects(wolf), d)
    )
    assert refusal.kind is RefusalKind.MISSING_STATE and "shield" in refusal.detail
    trained = srd_character(_fighter(), items=(SHIELD,))
    record = _resolve(_bite(wolf, trained), trained, _subjects(wolf), _dice((2,)))
    assert record.outcome == "failure"


def test_a_creature_save_effect_refuses_an_omitted_save_before_the_die() -> None:
    """The Sphinx's Mind-Rending Roar (a Wisdom save) against a Wizard stored
    without its Wisdom save: refused before any die."""
    from tests.pipeline.rpg.test_before_dice import _changed, _roar
    from tests.pipeline.rpg.test_creature_attacks import _subjects
    from tests.pipeline.rpg.test_weapon_attacks import _creature

    sphinx = _changed(
        _creature("monsters.sphinxes.sphinx_of_lore", hp=170), usage_counters=()
    )
    old = complete_character(real_index(), "classes.wizard", 3)
    wizard = srd_character(old.model_copy(update={"size": "medium"}))
    refusal = _no_dice(
        lambda d: D20RulesSystemAdapter().resolve_roll(
            _roar(sphinx, (wizard,), (wizard,)),
            wizard,
            None,
            d,
            False,
            _subjects(sphinx),
        )
    )
    assert refusal.kind is RefusalKind.MISSING_STATE
    assert "wisdom saving throw proficiency" in refusal.detail
