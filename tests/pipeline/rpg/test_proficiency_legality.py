"""CRD Issue 15d, AC2 -- proficiencies and weapon, armor and tool training
reconciled against the sources a character holds (``proficiency_legality``),
on the recorded C19 package (``real_index``).

The expected cohorts are transcribed from the SRD text below, not read from
the package, so the package's typed grants are checked against the source:
``docs/sources/community/dnd-5e-srd-markdown/classes.md`` (each class's Core
Traits table and its "As a Multiclass Character" list) and
``character-origins.md`` (backgrounds, Keen Senses, Skillful).
"""

from __future__ import annotations

import dataclasses
import time
from collections.abc import Callable
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    DieSize,
    Skill,
    WeaponCategory,
)
from afterworlds.models.dnd5e_state import (
    ArmorTrainingGrant,
    ClassLevel,
    Dnd5eCharacterState,
    FeatSelection,
    GrantSource,
    HitPointGain,
    OriginSelection,
    SavingThrowGrant,
    SkillGrant,
    ToolGrant,
    VocabularyChoice,
    WeaponProficiencyGrant,
)
from afterworlds.models.dnd5e_vocabulary import ArmorCategory
from afterworlds.pipeline.rpg import advancement, grants
from afterworlds.pipeline.rpg import proficiency_legality as pl
from afterworlds.services.dnd5e_state.errors import FailureCode, InvalidStateError
from tests.services.dnd5e_state.builders import (
    CLASSES,
    choice,
    complete_character,
    legal_character,
    real_index,
    with_expertise,
    with_legal_grants,
)

A = AbilityScore
L, M, H, S = (
    ArmorCategory.LIGHT,
    ArmorCategory.MEDIUM,
    ArmorCategory.HEAVY,
    ArmorCategory.SHIELD,
)
SIMPLE, MARTIAL = WeaponCategory.SIMPLE, WeaponCategory.MARTIAL
THIEVES = "equipment.tools.thieves_tools"

#: Core Traits (classes.md): saves, armor, weapon categories, the qualified
#: weapons (Martial with Light; Rogue: Finesse or Light), fixed tools, the
#: skill choice and the tool choice counts.
STARTING: dict[
    str,
    tuple[
        set[A], set[ArmorCategory], set[WeaponCategory], set[str], set[str], int, int
    ],
] = {
    "classes.barbarian": (
        {A.STRENGTH, A.CONSTITUTION},
        {L, M, S},
        {SIMPLE, MARTIAL},
        set(),
        set(),
        2,
        0,
    ),
    "classes.bard": ({A.DEXTERITY, A.CHARISMA}, {L}, {SIMPLE}, set(), set(), 3, 3),
    "classes.cleric": ({A.WISDOM, A.CHARISMA}, {L, M, S}, {SIMPLE}, set(), set(), 2, 0),
    "classes.druid": (
        {A.INTELLIGENCE, A.WISDOM},
        {L, S},
        {SIMPLE},
        set(),
        {"equipment.tools.herbalism_kit"},
        2,
        0,
    ),
    "classes.fighter": (
        {A.STRENGTH, A.CONSTITUTION},
        {L, M, H, S},
        {SIMPLE, MARTIAL},
        set(),
        set(),
        2,
        0,
    ),
    "classes.monk": (
        {A.STRENGTH, A.DEXTERITY},
        set(),
        {SIMPLE},
        {
            "equipment.weapons.hand_crossbow",
            "equipment.weapons.scimitar",
            "equipment.weapons.shortsword",
        },
        set(),
        2,
        1,
    ),
    "classes.paladin": (
        {A.WISDOM, A.CHARISMA},
        {L, M, H, S},
        {SIMPLE, MARTIAL},
        set(),
        set(),
        2,
        0,
    ),
    "classes.ranger": (
        {A.STRENGTH, A.DEXTERITY},
        {L, M, S},
        {SIMPLE, MARTIAL},
        set(),
        set(),
        3,
        0,
    ),
    "classes.rogue": (
        {A.DEXTERITY, A.INTELLIGENCE},
        {L},
        {SIMPLE},
        {
            "equipment.weapons.hand_crossbow",
            "equipment.weapons.rapier",
            "equipment.weapons.scimitar",
            "equipment.weapons.shortsword",
            "equipment.weapons.whip",
        },
        {THIEVES},
        4,
        0,
    ),
    "classes.sorcerer": (
        {A.CONSTITUTION, A.CHARISMA},
        set(),
        {SIMPLE},
        set(),
        set(),
        2,
        0,
    ),
    "classes.warlock": ({A.WISDOM, A.CHARISMA}, {L}, {SIMPLE}, set(), set(), 2, 0),
    "classes.wizard": ({A.INTELLIGENCE, A.WISDOM}, set(), {SIMPLE}, set(), set(), 2, 0),
}

#: "As a Multiclass Character" (classes.md): armor, weapon categories,
#: fixed tools, then the skill and tool choice counts. No class grants a
#: saving throw.
MULTICLASS: dict[
    str, tuple[set[ArmorCategory], set[WeaponCategory], set[str], int, int]
] = {
    "classes.barbarian": ({S}, {MARTIAL}, set(), 0, 0),
    "classes.bard": ({L}, set(), set(), 1, 1),
    "classes.cleric": ({L, M, S}, set(), set(), 0, 0),
    "classes.druid": ({L, S}, set(), set(), 0, 0),
    "classes.fighter": ({L, M, S}, {MARTIAL}, set(), 0, 0),
    "classes.monk": (set(), set(), set(), 0, 0),
    "classes.paladin": ({L, M, S}, {MARTIAL}, set(), 0, 0),
    "classes.ranger": ({L, M, S}, {MARTIAL}, set(), 1, 0),
    "classes.rogue": ({L}, set(), {THIEVES}, 1, 0),
    "classes.sorcerer": (set(), set(), set(), 0, 0),
    "classes.warlock": ({L}, set(), set(), 0, 0),
    "classes.wizard": (set(), set(), set(), 0, 0),
}


def bare(state: Dnd5eCharacterState) -> Dnd5eCharacterState:
    """*state* with no proficiency or training recorded."""
    return state.model_copy(update={name: () for name in pl.GRANT_FIELDS})


def held(
    index: object, state: Dnd5eCharacterState
) -> tuple[list[pl.Grant], dict[tuple[str, str | None, str], int]]:
    classes = grants._classes(state)
    fixed: list[pl.Grant] = []
    choices: dict[tuple[str, str | None, str], int] = {}
    for source, fact, times in pl._held_facts(index, state, classes):  # type: ignore[arg-type]
        fixed += pl._fixed(index, source, fact)  # type: ignore[arg-type]
        choices.update(pl._choices(source, fact, times))
    return fixed, choices


def cohort(fixed: list[pl.Grant], record: str) -> tuple[set[object], ...]:
    mine = [g for g in fixed if g.source.record_key == record]
    return (
        {g.ability for g in mine if isinstance(g, SavingThrowGrant)},
        {g.category for g in mine if isinstance(g, ArmorTrainingGrant)},
        {
            g.category
            for g in mine
            if isinstance(g, WeaponProficiencyGrant) and g.category
        },
        {
            g.weapon_record_key
            for g in mine
            if isinstance(g, WeaponProficiencyGrant) and g.weapon_record_key
        },
        {g.record_key for g in mine if isinstance(g, ToolGrant)},
    )


@pytest.mark.parametrize("class_key", sorted(STARTING))
def test_a_starting_class_states_its_srd_core_traits(class_key: str) -> None:
    index = real_index()
    fixed, choices = held(index, bare(complete_character(index, class_key)))
    saves, armor, weapons, qualified, tools, skills, tool_choice = STARTING[class_key]
    assert cohort(fixed, class_key) == (saves, armor, weapons, qualified, tools)
    assert choices.get((class_key, "core_traits", "skill"), 0) == skills
    assert choices.get((class_key, "core_traits", "tool"), 0) == tool_choice


@pytest.mark.parametrize("class_key", sorted(MULTICLASS))
def test_a_later_class_grants_only_its_srd_multiclass_traits(class_key: str) -> None:
    """Entered after a Wizard: only the "As a Multiclass Character" traits,
    never the Core Traits table's level 1 set."""
    index = real_index()
    first = "classes.wizard" if class_key != "classes.wizard" else "classes.fighter"
    state = bare(complete_character(index, first)).model_copy(
        update={
            "classes": (
                ClassLevel(class_record_key=first, level=1, hit_die=DieSize.D6),
                ClassLevel(class_record_key=class_key, level=1, hit_die=DieSize.D8),
            ),
            "level_history": (first, class_key),
        }
    )
    fixed, choices = held(index, state)
    entry = f"{class_key}.as_a_multiclass_character"
    armor, weapons, tools, skills, tool_choice = MULTICLASS[class_key]
    assert cohort(fixed, entry) == (set(), armor, weapons, set(), tools)
    assert cohort(fixed, class_key) == (set(),) * 5
    assert choices.get((entry, "as_a_multiclass_character", "multiclass"), 0) == skills
    assert (
        choices.get((entry, "as_a_multiclass_character", "multiclass-tool"), 0)
        == tool_choice
    )
    stated = pl.entry_grants(index, class_key)
    assert stated is not None and set(stated[0]) == {
        g for g in fixed if g.source.record_key == entry
    }
    assert bool(stated[1]) == bool(skills or tool_choice)


def test_origins_state_their_srd_grants() -> None:
    """character-origins.md: Sage (Arcana, History, Calligrapher's
    Supplies), Elf Keen Senses (one of Insight, Perception, Survival),
    Soldier (one kind of Gaming Set), Human Skillful (any one skill)."""
    index = real_index()
    state = bare(complete_character(index))
    fixed, choices = held(index, state)
    sage = [g for g in fixed if g.source.record_key == "character_origins.sage"]
    assert {getattr(g, "skill", None) for g in sage} - {None} == {
        Skill.ARCANA,
        Skill.HISTORY,
    }
    assert {g.record_key for g in sage if isinstance(g, ToolGrant)} == {
        "equipment.tools.calligraphers_supplies"
    }
    assert choices[("character_origins.elf", "keen_senses", "skill")] == 1
    keen = index.component("character_origins.elf", "keen_senses")
    assert keen is not None
    assert state.background is not None and state.species is not None
    soldier = {"record_key": "character_origins.soldier"}
    human = {"record_key": "character_origins.human", "choice_ids": ()}
    other = state.model_copy(
        update={
            "background": state.background.model_copy(update=soldier),
            "species": state.species.model_copy(update=human),
        }
    )
    _, choices = held(index, other)
    assert choices[("character_origins.soldier", "tool_proficiency", "tool")] == 1
    assert choices[("character_origins.human", "skillful", "skill")] == 1


@pytest.mark.parametrize(("class_key", "subclass", "die"), CLASSES)
def test_a_legal_cohort_passes_at_levels_1_3_and_15(
    class_key: str, subclass: str, die: DieSize
) -> None:
    """Positive control for every class, its subclass and the class features
    that grant proficiency when gained (Primal Knowledge at Barbarian 3,
    Bonus Proficiencies at College of Lore 3, Disciplined Survivor at Monk
    14, Slippery Mind at Rogue 15)."""
    index = real_index()
    for level in (1, 3, 15):
        state = legal_character(
            index,
            class_key,
            level,
            hit_die=die,
            subclass=subclass if level >= 3 else None,
        )
        assert pl.grant_failures(index, state) == (), (class_key, level)


def test_lore_bonus_proficiencies_count_once_eligible() -> None:
    """The sibling defect fixed in ``grants``: a College of Lore Bard of
    level 3 holds Bonus Proficiencies through its eligibility (its record is
    in no class progression), so its picks are accepted in play and here."""
    index = real_index()
    lore = "classes.bard.college_of_lore"
    state = legal_character(index, "classes.bard", 3, hit_die=DieSize.D8, subclass=lore)
    bonus = [
        g
        for g in state.skill_proficiencies or ()
        if g.source.record_key == f"{lore}.bonus_proficiencies"
    ]
    assert len(bonus) == 3
    assert grants.skill_proficiency(index, state, bonus[0].skill) == (1, None)
    below = state.model_copy(
        update={
            "classes": (
                ClassLevel(
                    class_record_key="classes.bard",
                    level=2,
                    subclass_record_key=lore,
                    hit_die=DieSize.D8,
                ),
            ),
            "level_history": ("classes.bard",) * 2,
        }
    )
    assert any("requires" in f.detail for f in pl.grant_failures(index, below))


def _wizard() -> Dnd5eCharacterState:
    return legal_character(real_index(), "classes.wizard", 1)


def _without(
    state: Dnd5eCharacterState, name: str, keep: Callable[[Any], bool]
) -> Dnd5eCharacterState:
    kept = tuple(g for g in getattr(state, name) if keep(g))
    return state.model_copy(update={name: kept})


def test_an_omitted_fixed_grant_is_named() -> None:
    index = real_index()
    state = _without(
        _wizard(), "saving_throw_proficiencies", lambda g: g.ability is not A.WISDOM
    )
    assert [(f.code, f.path, f.detail) for f in pl.grant_failures(index, state)] == [
        (
            FailureCode.MISSING_STATE,
            "saving_throw_proficiencies",
            "classes.wizard/core_traits grants wisdom saving throw proficiency, "
            "which is not recorded",
        )
    ]


def test_an_invented_grant_is_refused() -> None:
    index = real_index()
    core = GrantSource(record_key="classes.wizard", component_key="core_traits")
    state = pl.with_grants(_wizard(), (ArmorTrainingGrant(category=H, source=core),))
    (failure,) = pl.grant_failures(index, state)
    assert (failure.code, failure.path) == (FailureCode.INCONSISTENT, "armor_training")
    assert "does not grant heavy training" in failure.detail


def test_choices_must_be_made_in_full_and_not_exceeded() -> None:
    index = real_index()
    core = GrantSource(record_key="classes.wizard", component_key="core_traits")
    picks = [g for g in _wizard().skill_proficiencies or () if g.source == core]
    short = _without(_wizard(), "skill_proficiencies", lambda g: g != picks[0])
    (failure,) = pl.grant_failures(index, short)
    assert failure.code is FailureCode.MISSING_STATE
    assert failure.detail == (
        "classes.wizard/core_traits offers 2 skill choice(s); 1 recorded, "
        "choose 1 more"
    )
    extra = pl.with_grants(
        _wizard(), (SkillGrant(skill=Skill.RELIGION, expertise=False, source=core),)
    )
    (failure,) = pl.grant_failures(index, extra)
    assert failure.code is FailureCode.INCONSISTENT and "entitles 2" in failure.detail


FIGHTER_CORE = GrantSource(record_key="classes.fighter", component_key="core_traits")
SAGE_SKILLS = GrantSource(
    record_key="character_origins.sage", component_key="skill_proficiencies"
)


def _sage_fighter_choosing(skill: Skill) -> Dnd5eCharacterState:
    """A Sage Fighter whose second Fighter skill pick is *skill*."""
    legal = legal_character(real_index(), "classes.fighter", 1)
    picks = [g for g in legal.skill_proficiencies or () if g.source == FIGHTER_CORE]
    kept = _without(legal, "skill_proficiencies", lambda g: g != picks[1])
    return pl.with_grants(
        kept, (SkillGrant(skill=skill, expertise=False, source=FIGHTER_CORE),)
    )


def test_a_choice_repeating_a_proficiency_another_source_gives_is_legal() -> None:
    """Owner Decision A (relayed 9 December 2026): a Sage Fighter may choose
    History. The choice is spent, both grants keep their sources, the bonus
    applies once, and the player is told before confirming
    (``overlap_notes``)."""
    index = real_index()
    state = _sage_fighter_choosing(Skill.HISTORY)
    assert pl.grant_failures(index, state) == ()
    history = [g for g in state.skill_proficiencies or () if g.skill is Skill.HISTORY]
    assert {g.source for g in history} == {SAGE_SKILLS, FIGHTER_CORE}
    assert grants.skill_proficiency(index, state, Skill.HISTORY) == (1, None)
    assert pl.overlap_notes(index, state) == (
        "Sage already gives History. Choosing History for Fighter spends that "
        "choice and adds no second Proficiency Bonus. Keep it, or choose another "
        "option for Fighter.",
    )
    # The choice is spent: no further pick is owed, and one more is too many.
    extra = pl.with_grants(
        state, (SkillGrant(skill=Skill.SURVIVAL, expertise=False, source=FIGHTER_CORE),)
    )
    (failure,) = pl.grant_failures(index, extra)
    assert failure.code is FailureCode.INCONSISTENT and "entitles 2" in failure.detail
    # Choosing again clears the note; the Sage's own History is never offered
    # for replacement.
    assert pl.overlap_notes(index, _sage_fighter_choosing(Skill.SURVIVAL)) == ()


def test_a_tool_choice_repeating_a_background_tool_is_legal_and_counts_once() -> None:
    """A Sage Monk's artisan's tool choice may be the Calligrapher's Supplies
    the Sage already gives."""
    index = real_index()
    legal = legal_character(index, "classes.monk", 1)
    core = GrantSource(record_key="classes.monk", component_key="core_traits")
    calligraphy = ToolGrant(
        record_key="equipment.tools.calligraphers_supplies",
        component_key="calligraphers_supplies",
        expertise=False,
        source=core,
    )
    state = pl.with_grants(
        _without(legal, "tool_proficiencies", lambda g: g.source != core),
        (calligraphy,),
    )
    assert pl.grant_failures(index, state) == ()
    assert grants.tool_proficiency(
        index, state, calligraphy.record_key, "calligraphers_supplies"
    )
    (note,) = pl.overlap_notes(index, state)
    assert note.startswith("Sage already gives Calligraphers Supplies. Choosing")
    assert note.endswith("choose another option for Monk.")


def test_genuinely_illegal_choices_are_still_refused() -> None:
    """Decision A admits a repeat of another source's grant only: one
    pick-list naming a value twice, an option the list does not offer, and
    an over-count are refused as before; a fixed/fixed overlap gives no note."""
    index = real_index()
    legal = legal_character(index, "classes.fighter", 1)
    picks = [g for g in legal.skill_proficiencies or () if g.source == FIGHTER_CORE]
    same = pl.with_grants(
        _without(legal, "skill_proficiencies", lambda g: g != picks[1]), (picks[0],)
    )
    (failure,) = pl.grant_failures(index, same)
    assert "records the same choice twice" in failure.detail
    off_list = _sage_fighter_choosing(Skill.ARCANA)  # not on the Fighter's list
    refused, owed = pl.grant_failures(index, off_list)
    assert refused.code is FailureCode.INCONSISTENT
    assert "does not grant arcana" in refused.detail
    assert owed.code is FailureCode.MISSING_STATE and "choose 1 more" in owed.detail
    both = _multiclass("classes.fighter", "classes.paladin", DieSize.D10)
    assert pl.grant_failures(index, both) == () and pl.overlap_notes(index, both) == ()


def test_a_pick_repeating_a_held_proficiency_is_legal_and_counted_once() -> None:
    """Sage gives Arcana; the Wizard's list offers it again. Owner option A
    (issue-15d-srd-playability.md, "Overlapping proficiencies"): the pick is
    legal, both grants are kept with their sources, the overlap is a warning
    and not a failure, and the proficiency counts once."""
    index = real_index()
    core = GrantSource(record_key="classes.wizard", component_key="core_traits")
    picks = [g for g in _wizard().skill_proficiencies or () if g.source == core]
    state = _without(_wizard(), "skill_proficiencies", lambda g: g != picks[0])
    state = pl.with_grants(
        state, (SkillGrant(skill=Skill.ARCANA, expertise=False, source=core),)
    )
    assert pl.grant_failures(index, state) == ()
    ((pick, other),) = pl.report(index, state).overlaps
    warning = pl.overlap(pick, other)
    assert "character_origins.sage/skill_proficiencies already gives" in warning
    assert "counts once" in warning
    assert grants.skill_proficiency(index, state, Skill.ARCANA) == (1, None)


def test_an_open_tool_choice_offers_each_kind_of_its_tool() -> None:
    """A Soldier's one kind of Gaming Set, unmade: every typed kind is
    offered (one proficiency each), nothing else, and a pick is applied."""
    index = real_index()
    base = _wizard()
    assert base.background is not None
    soldier = base.model_copy(
        update={
            "background": base.background.model_copy(
                update={"record_key": "character_origins.soldier"}
            )
        }
    )
    where = ("character_origins.soldier", "tool_proficiency")
    state = _without(
        with_legal_grants(index, soldier),
        "tool_proficiencies",
        lambda g: (g.source.record_key, g.source.component_key) != where,
    )
    (choice,) = pl.open_choices(index, state)
    assert (choice.kind, choice.remaining) == ("tool", 1)
    tools = [o.grant for o in choice.options]
    assert tools and all(isinstance(t, ToolGrant) and t.variant for t in tools)
    assert len({t.component_key for t in tools}) == 1  # Gaming Set only
    after, changes, warnings = pl.edited(index, state, (pl.grant_key(tools[0]),), ())
    assert pl.grant_failures(index, after) == () and warnings == ()
    assert changes == (f"{pl.describe(tools[0])} from {'/'.join(where)} chosen",)


def test_a_grant_the_binding_cannot_judge_is_not_offered_for_removal() -> None:
    """Tool Expertise has no typed authority: listed with the evidence that
    would settle it, and not removable (it is unjudged, not shown invalid)."""
    index = real_index()
    tool = (_wizard().tool_proficiencies or ())[0]
    state = pl.with_grants(_wizard(), (tool.model_copy(update={"expertise": True}),))
    (finding,) = pl.findings(index, state)
    assert finding.removable is False
    assert "typed authority" in finding.evidence
    with pytest.raises(InvalidStateError):
        pl.edited(index, state, (), (pl.grant_key(finding.grant),))


BARBARIAN_CORE = GrantSource(
    record_key="classes.barbarian", component_key="core_traits"
)
PRIMAL = GrantSource(
    record_key="classes.barbarian.primal_knowledge", component_key="primal_knowledge"
)


BERSERKER = "classes.barbarian.path_of_the_berserker"


def _barbarian_3(primal: Skill, background: str | None = None) -> Dnd5eCharacterState:
    """A Barbarian 3 (Path of the Berserker) whose Primal Knowledge pick is
    *primal*."""
    index = real_index()
    base = complete_character(
        index, "classes.barbarian", 3, hit_die=DieSize.D12, subclass=BERSERKER
    )
    if background is not None:
        base = base.model_copy(
            update={"background": OriginSelection(record_key=background)}
        )
    legal = with_legal_grants(index, base)
    kept = _without(legal, "skill_proficiencies", lambda g: g.source != PRIMAL)
    return pl.with_grants(
        kept, (SkillGrant(skill=primal, expertise=False, source=PRIMAL),)
    )


def test_primal_knowledge_may_not_repeat_a_barbarian_level_1_pick() -> None:
    """classes.md:282: "another skill of your choice from the skill list
    available to Barbarians at level 1". Athletics chosen at level 1 cannot
    be Primal Knowledge's pick too: that pick is refused, the level 1 pick
    stands, no keep-it note is offered, play still reads Athletics once, and
    repair (which makes no choice) leaves the sheet as it is."""
    index = real_index()
    legal = legal_character(index, "classes.barbarian", 3, hit_die=DieSize.D12)
    assert pl.grant_failures(index, legal) == ()
    level_1 = {
        g.skill for g in legal.skill_proficiencies or () if g.source == BARBARIAN_CORE
    }
    assert Skill.ATHLETICS in level_1
    repeated = _barbarian_3(Skill.ATHLETICS)
    ((grant, failure),) = pl.report(index, repeated).invented
    assert grant is not None and grant.source == PRIMAL
    assert (failure.code, failure.path) == (
        FailureCode.INCONSISTENT,
        "skill_proficiencies",
    )
    assert failure.detail == (
        "classes.barbarian.primal_knowledge/primal_knowledge gives another skill, "
        "one the character was not already proficient in when it gained the "
        "feature (character level 3); athletics proficiency was already given by "
        "classes.barbarian/core_traits, so choose a different skill for "
        "classes.barbarian.primal_knowledge/primal_knowledge"
    )
    assert pl.grant_failures(index, repeated) == (failure,)
    assert pl.overlap_notes(index, repeated) == ()
    assert grants.skill_proficiency(index, repeated, Skill.ATHLETICS) == (1, None)
    assert pl.repaired(index, repeated) == (repeated, ())
    # A new skill from the list is legal.
    assert pl.grant_failures(index, _barbarian_3(Skill.SURVIVAL)) == ()


def test_primal_knowledge_may_not_repeat_a_skill_any_earlier_source_gives() -> None:
    """Owner Decision B: a Soldier's fixed Athletics ("Skill Proficiencies:
    Athletics and Intimidation") is held from level 1, before Primal
    Knowledge at Barbarian 3, so Primal Knowledge choosing it is refused (the
    Soldier's grant stands, no keep-it note), is not offered, and repair does
    not re-source it. A skill the character lacked then is accepted."""
    index = real_index()
    state = _barbarian_3(Skill.ATHLETICS, "character_origins.soldier")
    level_1 = {
        g.skill for g in state.skill_proficiencies or () if g.source == BARBARIAN_CORE
    }
    assert Skill.ATHLETICS not in level_1
    ((grant, failure),) = pl.report(index, state).invented
    assert grant is not None and grant.source == PRIMAL
    assert failure.code is FailureCode.INCONSISTENT
    assert "already given by character_origins.soldier/" in failure.detail
    assert pl.overlap_notes(index, state) == ()
    assert pl.repaired(index, state) == (state, ())
    (choice,) = pl.open_choices(index, state)
    offered = {o.grant.skill for o in choice.options}  # type: ignore[union-attr]
    assert choice.source == PRIMAL and Skill.ATHLETICS not in offered
    assert Skill.SURVIVAL in offered
    untrained = _barbarian_3(Skill.SURVIVAL, "character_origins.soldier")
    assert pl.grant_failures(index, untrained) == ()
    # Omitted from the sheet, the Soldier's Athletics is still held: refused
    # the same way, and repair adds the Soldier's grant beside it.
    omitted = _without(
        state,
        "skill_proficiencies",
        lambda g: g.source.record_key != "character_origins.soldier"
        or g.skill is not Skill.ATHLETICS,
    )
    assert any(
        f.code is FailureCode.INCONSISTENT for f in pl.grant_failures(index, omitted)
    )
    after, _ = pl.repaired(index, omitted)
    ((grant, _),) = pl.report(index, after).invented
    assert grant is not None and grant.source == PRIMAL


ROGUE = "classes.rogue"


def _rogue_barbarian(order: tuple[str, ...], rogue_pick: Skill) -> Dnd5eCharacterState:
    """A Rogue 1 / Barbarian 3 gaining its levels in *order*, its Rogue skill
    choice (level 1 or multiclass) including *rogue_pick*, and Primal
    Knowledge choosing Intimidation."""
    index = real_index()
    base = complete_character(
        index, "classes.barbarian", 3, hit_die=DieSize.D12, subclass=BERSERKER
    )
    state = base.model_copy(
        update={
            "classes": (
                *(base.classes or ()),
                ClassLevel(class_record_key=ROGUE, level=1, hit_die=DieSize.D8),
            ),
            "level_history": order,
            "hit_point_gains": None,
        }
    )
    filled = with_legal_grants(
        index,
        pl.with_grants(
            state,
            (SkillGrant(skill=Skill.INTIMIDATION, expertise=False, source=PRIMAL),),
        ),
    )
    rogue = next(
        g
        for g in filled.skill_proficiencies or ()
        if g.source.record_key.startswith(ROGUE) and not g.expertise
    )
    # The Rogue's Expertise is made after the swap: it rests on the skills.
    swapped = pl.with_grants(
        _without(
            filled, "skill_proficiencies", lambda g: g is not rogue and not g.expertise
        ),
        (rogue.model_copy(update={"skill": rogue_pick}),),
    )
    return with_expertise(index, swapped)


def test_primal_knowledge_judges_another_source_by_when_it_was_gained() -> None:
    """Owner Decision B, read from ``level_history``. A Rogue's Intimidation
    chosen at character level 1, before Barbarian 3, makes Primal Knowledge's
    Intimidation wrong. The same pick by a Rogue entered at character level 4,
    after Primal Knowledge, is an ordinary overlap: legal, noted on the Rogue's
    choice, and not a reason to refuse Primal Knowledge (no retrospective
    invalidation)."""
    index = real_index()
    earlier = _rogue_barbarian(
        (ROGUE, *(["classes.barbarian"] * 3)), Skill.INTIMIDATION
    )
    picks = {
        g.source.record_key: g.skill
        for g in earlier.skill_proficiencies or ()
        if g.skill is Skill.INTIMIDATION
    }
    assert picks == {ROGUE: Skill.INTIMIDATION, PRIMAL.record_key: Skill.INTIMIDATION}
    ((grant, failure),) = pl.report(index, earlier).invented
    assert grant is not None and grant.source == PRIMAL
    assert "(character level 4)" in failure.detail
    assert f"already given by {ROGUE}/core_traits" in failure.detail

    later = _rogue_barbarian((*(["classes.barbarian"] * 3), ROGUE), Skill.INTIMIDATION)
    entry = f"{ROGUE}.as_a_multiclass_character"
    assert {
        g.source.record_key
        for g in later.skill_proficiencies or ()
        if g.skill is Skill.INTIMIDATION
    } == {entry, PRIMAL.record_key}
    assert pl.grant_failures(index, later) == ()
    ((pick, other),) = pl.report(index, later).overlaps
    assert (pick.source.record_key, other.source) == (entry, PRIMAL)
    assert grants.skill_proficiency(index, later, Skill.INTIMIDATION) == (1, None)
    # The Rogue's later Expertise in it rests on that proficiency, gives none
    # (it replaces one of the two the fixture made).
    one = next(g for g in later.skill_proficiencies or () if g.expertise)
    expert = pl.with_grants(
        _without(later, "skill_proficiencies", lambda g: g is not one),
        (
            SkillGrant(
                skill=Skill.INTIMIDATION,
                expertise=True,
                source=GrantSource(
                    record_key=f"{ROGUE}.expertise", component_key="expertise"
                ),
            ),
        ),
    )
    found = pl.report(index, expert)
    assert (found.invented, found.undated) == ((), ())
    # Picking it is offered on the later choice; the earlier is barred from it.
    open_later = _without(
        later, "skill_proficiencies", lambda g: g.source.record_key != entry
    )
    (choice,) = pl.open_choices(index, open_later)
    assert Skill.INTIMIDATION in {o.grant.skill for o in choice.options}  # type: ignore[union-attr]
    open_earlier = _without(
        earlier,
        "skill_proficiencies",
        lambda g: g.source.record_key != ROGUE or g.skill is not Skill.INTIMIDATION,
    )
    (choice,) = pl.open_choices(index, open_earlier)
    assert Skill.INTIMIDATION not in {o.grant.skill for o in choice.options}  # type: ignore[union-attr]


def test_primal_knowledge_asks_for_evidence_the_sheet_does_not_record() -> None:
    """A Human Barbarian 4 holds Skilled twice: from Versatile (level 1) and
    its Ability Score Improvement (Barbarian 4). With Survival among Skilled
    picks citing no selection, which selection took it (before or after
    Primal Knowledge) is not recorded: the pick is neither refused nor
    passed, the evidence is asked for, and the player may replace it. Citing
    the later selection settles it as legal; the earlier, as refused."""
    index = real_index()
    first, second = (Skill.ACROBATICS, Skill.STEALTH, Skill.ATHLETICS), (
        Skill.SURVIVAL,
        Skill.INSIGHT,
        Skill.MEDICINE,
    )

    def barbarian(
        labelled: bool, order: tuple[tuple[Skill, ...], tuple[Skill, ...]]
    ) -> Dnd5eCharacterState:
        state = _twice_skilled(*order, labelled=labelled, cls="classes.barbarian")
        kept = _without(state, "skill_proficiencies", lambda g: g.source != PRIMAL)
        return pl.with_grants(
            kept, (SkillGrant(skill=Skill.SURVIVAL, expertise=False, source=PRIMAL),)
        )

    loose = barbarian(False, (first, second))
    found = pl.report(index, loose)
    assert found.invented == ()
    ((grant, failure),) = found.undated
    assert grant is not None and grant.source == PRIMAL
    assert failure.code is FailureCode.MISSING_STATE
    assert "does not record whether it was gained before then" in failure.detail
    assert pl.grant_failures(index, loose) == (failure,)
    assert pl.overlap_notes(index, loose) == ()
    (finding,) = pl.findings(index, loose)
    assert finding.removable and "before or after Primal Knowledge" in finding.evidence
    assert pl.grant_failures(index, barbarian(True, (first, second))) == ()
    (refused,) = pl.grant_failures(index, barbarian(True, (second, first)))
    assert refused.code is FailureCode.INCONSISTENT


SKILLED = GrantSource(record_key="feats.skilled", component_key="skilled")
#: Skilled twice from real sources: a Human's Versatile origin feat and a
#: Wizard 4's Ability Score Improvement ("or another feat for which you
#: qualify"); Skilled is "_Repeatable._" (feats.md:57).
SKILLED_FROM = (
    GrantSource(record_key="character_origins.human", component_key="versatile"),
    GrantSource(
        record_key="classes.wizard.ability_score_improvement",
        component_key="ability_score_improvement",
    ),
)


def _twice_skilled(
    first: tuple[Skill, ...],
    second: tuple[Skill, ...],
    *,
    labelled: bool = True,
    cls: str = "classes.wizard",
) -> Dnd5eCharacterState:
    """A Human *cls* 4 holding Skilled twice, choosing *first* and *second*.
    Labelled: each pick cites its selection's choice. Unlabelled: as a sheet
    stored before choices were recorded, no pick says which selection made it."""
    index = real_index()
    ids = ("skilled-1", "skilled-2")
    base = complete_character(
        index,
        cls,
        4,
        hit_die=DieSize.D12 if cls == "classes.barbarian" else DieSize.D6,
        # A level 4 character has gained its subclass (level 3).
        subclass={c: s for c, s, _ in CLASSES}[cls],
    )
    sources = (
        SKILLED_FROM[0],
        GrantSource(
            record_key=f"{cls}.ability_score_improvement",
            component_key="ability_score_improvement",
        ),
    )
    human = base.model_copy(
        update={
            "species": OriginSelection(record_key="character_origins.human"),
            "choices": (),
            # The builder's Elf Speed, cited from the species now held.
            "speeds": tuple(
                g.model_copy(
                    update={
                        "source": GrantSource(
                            record_key="character_origins.human", component_key="speed"
                        )
                    }
                )
                for g in base.speeds or ()
            ),
            "feats": (
                *(base.feats or ()),
                *(
                    FeatSelection(
                        feat_record_key="feats.skilled",
                        source=source,
                        choice_ids=(cid,) if labelled else (),
                    )
                    for source, cid in zip(sources, ids, strict=True)
                ),
            ),
        }
    )
    picks = tuple(
        SkillGrant(
            skill=s,
            expertise=False,
            source=SKILLED.model_copy(update={"choice_id": cid if labelled else None}),
        )
        for cid, skills in zip(ids, (first, second), strict=True)
        for s in skills
    )
    choices = tuple(
        choice(
            index,
            cid,
            "feats.skilled",
            "skilled",
            *(VocabularyChoice(vocabulary="skill", value=s.value) for s in skills),
        )
        for cid, skills in zip(ids, (first, second), strict=True)
        if labelled
    )
    # Fill the character's other choices around these picks, then restore
    # exactly these picks (the filler drops what it finds invalid).
    filled = with_legal_grants(
        index, pl.with_grants(human.model_copy(update={"choices": choices}), picks)
    )
    others = _without(
        filled,
        "skill_proficiencies",
        lambda g: g.source.record_key != SKILLED.record_key,
    )
    return pl.with_grants(others, picks)


A_S_AT = (Skill.ACROBATICS, Skill.STEALTH, Skill.ATHLETICS)
A_I_M = (Skill.ACROBATICS, Skill.INSIGHT, Skill.MEDICINE)


def test_each_skilled_selection_chooses_its_own_three() -> None:
    """feats.md:55-57: each Skilled taken gives "any combination of three
    skills or tools of your choice". Acrobatics once in each selection is
    legal; each grant keeps the choice it was made by, play reads Acrobatics
    once, and the later choice is noted (Owner Decision A)."""
    index = real_index()
    state = _twice_skilled(A_S_AT, A_I_M)
    assert pl.grant_failures(index, state) == ()
    acrobatics = [
        g for g in state.skill_proficiencies or () if g.skill is Skill.ACROBATICS
    ]
    assert [g.source.choice_id for g in acrobatics] == ["skilled-1", "skilled-2"]
    assert grants.skill_proficiency(index, state, Skill.ACROBATICS) == (1, None)
    assert pl.overlap_notes(index, state) == (
        "Your other Skilled feat already gives Acrobatics. Choosing Acrobatics for "
        "this Skilled feat spends that choice and adds no second Proficiency "
        "Bonus. Keep it, or choose another option for this Skilled feat.",
    )
    # No Expertise follows from it: Skilled grants none.
    expert = pl.with_grants(
        state,
        (
            SkillGrant(
                skill=Skill.ACROBATICS,
                expertise=True,
                source=SKILLED.model_copy(update={"choice_id": "skilled-1"}),
            ),
        ),
    )
    (failure,) = pl.grant_failures(index, expert)
    assert "feats.skilled/skilled grants no Expertise" in failure.detail


def test_one_skilled_selection_still_chooses_three_different_options() -> None:
    index = real_index()
    same = _twice_skilled(
        (Skill.ACROBATICS, Skill.ACROBATICS, Skill.STEALTH), A_I_M[1:] + (Skill.NATURE,)
    )
    (failure,) = pl.grant_failures(index, same)
    assert failure.detail == "feats.skilled/skilled records the same choice twice"
    four = _twice_skilled(A_S_AT + (Skill.NATURE,), A_I_M[:2])
    (failure,) = pl.grant_failures(index, four)
    assert failure.detail == (
        "feats.skilled/skilled entitles 3 choice(s) per selection; one selection's "
        "choices record 4"
    )
    over = _twice_skilled(A_S_AT, A_I_M + (Skill.NATURE,))
    (failure,) = pl.grant_failures(index, over)
    assert "entitles 6 choice(s); the character records 7" in failure.detail


def test_unlabelled_skilled_picks_are_judged_without_inventing_their_selection() -> (
    None
):
    """A sheet stored before choices were recorded: the six picks cite no
    selection. Acrobatics twice can be one per selection, so it is legal; no
    selection is assigned to either pick, by report or by repair. Acrobatics
    three times cannot be, and is named for the player to repair."""
    index = real_index()
    legacy = _twice_skilled(A_S_AT, A_I_M, labelled=False)
    assert pl.grant_failures(index, legacy) == ()
    assert pl.repaired(index, legacy) == (legacy, ())
    assert grants.skill_proficiency(index, legacy, Skill.ACROBATICS) == (1, None)
    thrice = _twice_skilled(
        A_S_AT, (Skill.ACROBATICS, Skill.ACROBATICS, Skill.NATURE), labelled=False
    )
    (failure,) = pl.grant_failures(index, thrice)
    assert failure.code is FailureCode.INCONSISTENT
    assert failure.detail == (
        "feats.skilled/skilled was taken 2 times, each choosing 3 different "
        "option(s); the picks that cite no selection's choice cannot be divided "
        "that way: cite each pick's choice, or choose another option"
    )
    assert pl.repaired(index, thrice) == (thrice, ())
    # Two equal picks that divide are of different selections, whichever
    # they are: the overlap is noted as for labelled picks.
    assert pl.overlap_notes(index, legacy) == pl.overlap_notes(
        index, _twice_skilled(A_S_AT, A_I_M)
    )


def test_an_impossible_legacy_division_is_refused_promptly() -> None:
    """Skilled held eight times (an origin feat and seven Fighter Ability
    Score Improvements), 24 unlabelled picks of which nine are Acrobatics:
    no division gives each selection three different skills. Capacity
    matching answers at once; a placement search would first try every
    arrangement of the fifteen other picks."""
    others = [("skill", s, False) for s in Skill if s is not Skill.ACROBATICS][:15]
    acrobatics = ("skill", Skill.ACROBATICS, False)
    start = time.perf_counter()
    assert not pl._divisible(
        [set() for _ in range(8)], [3] * 8, [*others, *[acrobatics] * 9]
    )
    assert pl._divisible(
        [set() for _ in range(8)], [3] * 8, [*others, *[acrobatics] * 8]
    )
    assert time.perf_counter() - start < 1


def test_repair_offers_primal_knowledge_another_skill_in_place_of_a_repeat() -> None:
    """The refused repeat does not fill Primal Knowledge's choice: repair
    offers the Barbarian list less its level 1 picks, and the player removes
    the repeat and picks another in one request. A pick beside the repeat,
    or the repeat chosen again, is refused."""
    index = real_index()
    repeated = _barbarian_3(Skill.ATHLETICS)
    level_1 = {
        g.skill
        for g in repeated.skill_proficiencies or ()
        if g.source == BARBARIAN_CORE
    }
    (finding,) = pl.findings(index, repeated)
    assert finding.removable and finding.grant.source == PRIMAL
    (choice,) = pl.open_choices(index, repeated)
    assert (choice.source, choice.remaining) == (PRIMAL, 1)
    offered = {o.grant.skill for o in choice.options if isinstance(o.grant, SkillGrant)}
    assert Skill.SURVIVAL in offered and not offered & level_1
    survival = pl.grant_key(
        SkillGrant(skill=Skill.SURVIVAL, expertise=False, source=PRIMAL)
    )
    athletics = pl.grant_key(finding.grant)
    for choose, remove in (((survival,), ()), ((athletics,), (athletics,))):
        with pytest.raises(InvalidStateError):
            pl.edited(index, repeated, choose, remove)
    state, changes, warnings = pl.edited(index, repeated, (survival,), (athletics,))
    assert pl.grant_failures(index, state) == () and warnings == ()
    assert changes == (
        "athletics proficiency from "
        "classes.barbarian.primal_knowledge/primal_knowledge removed",
        "survival proficiency from "
        "classes.barbarian.primal_knowledge/primal_knowledge chosen",
    )


def test_repair_lets_a_second_skilled_selection_repeat_the_first() -> None:
    """The second Skilled selection is one pick short. Stealth, which only
    the first selection took, is offered with the overlap warning; Insight,
    which the second already took, is not. The pick cites no selection."""
    index = real_index()
    state = _twice_skilled(A_S_AT, A_I_M[1:])
    (choice,) = pl.open_choices(index, state)
    assert choice.remaining == 1
    options = {
        o.grant.skill: o for o in choice.options if isinstance(o.grant, SkillGrant)
    }
    assert Skill.INSIGHT not in options and options[Skill.RELIGION].overlap is None
    stealth = options[Skill.STEALTH]
    assert stealth.overlap == (
        "feats.skilled/skilled is chosen as stealth proficiency, which another "
        "feats.skilled/skilled selection already gives; both are kept and it "
        "counts once"
    )
    assert stealth.grant.source.choice_id is None
    done, _, warnings = pl.edited(index, state, (pl.grant_key(stealth.grant),), ())
    assert pl.grant_failures(index, done) == () and warnings == (stealth.overlap,)
    # Once the second selection holds Acrobatics, Acrobatics is not offered.
    (choice,) = pl.open_choices(index, _twice_skilled(A_S_AT, A_I_M[:2]))
    assert Skill.ACROBATICS not in {
        o.grant.skill for o in choice.options if isinstance(o.grant, SkillGrant)
    }


def test_a_repeat_within_one_skilled_selection_is_removed_by_its_choice() -> None:
    """The first selection records Acrobatics twice, the second once. The
    grants are told apart by the choice each cites: the first selection's
    repeat is removed and replaced, and the second's Acrobatics stands."""
    index = real_index()
    state = _twice_skilled((Skill.ACROBATICS, Skill.ACROBATICS, Skill.STEALTH), A_I_M)
    found = {
        f.grant.source.choice_id: f
        for f in pl.findings(index, state)
        if isinstance(f.grant, SkillGrant) and f.grant.skill is Skill.ACROBATICS
    }
    assert set(found) == {"skilled-1", "skilled-2"}  # one row per distinct grant
    assert pl.where(found["skilled-1"].grant.source) == (
        "feats.skilled/skilled (choice skilled-1)"
    )
    (choice,) = pl.open_choices(index, state)
    religion = next(
        o
        for o in choice.options
        if isinstance(o.grant, SkillGrant) and o.grant.skill is Skill.RELIGION
    )
    done, _, _ = pl.edited(
        index,
        state,
        (pl.grant_key(religion.grant),),
        (pl.grant_key(found["skilled-1"].grant),),
    )
    assert pl.grant_failures(index, done) == ()
    assert sorted(
        g.source.choice_id or "-"
        for g in done.skill_proficiencies or ()
        if g.skill is Skill.ACROBATICS
    ) == ["skilled-1", "skilled-2"]


def test_mixed_evidence_is_divided_around_the_labelled_picks() -> None:
    """The first selection's three picks cite its choice; three more cite
    none. They must all be the second selection's, so Nature twice among
    them is refused although the total is within the allowance."""
    index = real_index()
    labelled = _twice_skilled(A_S_AT, (Skill.NATURE, Skill.INSIGHT, Skill.MEDICINE))
    loose = tuple(
        SkillGrant(skill=s, expertise=False, source=SKILLED)
        for s in (Skill.NATURE, Skill.NATURE, Skill.INSIGHT)
    )
    mixed = pl.with_grants(
        _without(
            labelled,
            "skill_proficiencies",
            lambda g: g.source.choice_id != "skilled-2",
        ),
        loose,
    )
    (failure,) = pl.grant_failures(index, mixed)
    assert "cannot be divided that way" in failure.detail
    fine = pl.with_grants(
        _without(
            labelled,
            "skill_proficiencies",
            lambda g: g.source.choice_id != "skilled-2",
        ),
        tuple(
            g.model_copy(update={"source": SKILLED})
            for g in labelled.skill_proficiencies or ()
            if g.source.choice_id == "skilled-2"
        ),
    )
    assert pl.grant_failures(index, fine) == ()


def test_a_primal_knowledge_repeat_is_refused_entering_not_retroactively() -> None:
    """A revision that makes Primal Knowledge repeat a level 1 pick is
    refused for it; a sheet already stored that way is not refused for an
    unrelated revision."""
    index = real_index()
    legal = legal_character(index, "classes.barbarian", 3, hit_die=DieSize.D12)
    repeated = _barbarian_3(Skill.ATHLETICS)
    (failure,) = pl.revision_failures(index, legal, repeated)
    assert "primal_knowledge gives another skill" in failure.detail
    later = repeated.model_copy(update={"experience_points": 2700})
    assert pl.revision_failures(index, repeated, later) == ()


def test_two_choices_from_different_sources_give_one_note_on_the_later() -> None:
    """An Elf's Keen Senses and a Fighter's skill choice both name
    Perception: one note, on the choice recorded later (the Fighter's), not
    one on each."""
    index = real_index()
    legal = legal_character(index, "classes.fighter", 1)
    keen = GrantSource(record_key="character_origins.elf", component_key="keen_senses")
    picks = [g for g in legal.skill_proficiencies or () if g.source == FIGHTER_CORE]
    state = pl.with_grants(
        _without(
            legal,
            "skill_proficiencies",
            lambda g: g.source != keen and g != picks[1],
        ),
        (
            SkillGrant(skill=Skill.PERCEPTION, expertise=False, source=keen),
            SkillGrant(skill=Skill.PERCEPTION, expertise=False, source=FIGHTER_CORE),
        ),
    )
    assert pl.grant_failures(index, state) == ()
    assert pl.overlap_notes(index, state) == (
        "Elf already gives Perception. Choosing Perception for Fighter spends that "
        "choice and adds no second Proficiency Bonus. Keep it, or choose another "
        "option for Fighter.",
    )


def _multiclass(first: str, then: str, die: DieSize) -> Dnd5eCharacterState:
    index = real_index()
    base = complete_character(index, first, 1)
    state = base.model_copy(
        update={
            "classes": (
                *(base.classes or ()),
                ClassLevel(class_record_key=then, level=1, hit_die=die),
            ),
            "level_history": (first, then),
            "hit_point_gains": (
                HitPointGain(method="level_1"),
                HitPointGain(method="fixed"),
            ),
        }
    )
    return with_legal_grants(index, state)


def test_a_multiclass_character_holds_the_entry_traits_not_the_starting_set() -> None:
    """Fighter then Rogue: Light armor, Thieves' Tools and one Rogue skill
    from the Rogue's multiclass traits; the Rogue's Core Traits (Dexterity
    and Intelligence saves, four skills) are its initial class's only."""
    index = real_index()
    state = _multiclass("classes.fighter", "classes.rogue", DieSize.D8)
    assert pl.grant_failures(index, state) == ()
    entry = GrantSource(
        record_key="classes.rogue.as_a_multiclass_character",
        component_key="as_a_multiclass_character",
    )
    assert ToolGrant(
        record_key=THIEVES, component_key="thieves_tools", expertise=False, source=entry
    ) in (state.tool_proficiencies or ())
    assert [
        g.source
        for g in state.skill_proficiencies or ()
        if g.source.record_key.startswith("classes.rogue") and not g.expertise
    ] == [entry]
    core = GrantSource(record_key="classes.rogue", component_key="core_traits")
    starting = pl.with_grants(
        state, (SavingThrowGrant(ability=A.DEXTERITY, source=core),)
    )
    (failure,) = pl.grant_failures(index, starting)
    assert "granted to a level-1 classes.rogue only" in failure.detail
    wrong_way = pl.with_grants(
        legal_character(index, "classes.rogue", 1),
        (ArmorTrainingGrant(category=L, source=entry),),
    )
    (failure,) = pl.grant_failures(index, wrong_way)
    assert "applies only to a class taken after the first" in failure.detail


def test_an_overlap_of_fixed_grants_keeps_both_provenances() -> None:
    """Fighter then Paladin: Martial weapons, Light and Medium armor and
    Shields from both. Both are recorded and valid; dropping the Paladin's
    own record of one is an omission, not a duplicate."""
    index = real_index()
    state = _multiclass("classes.fighter", "classes.paladin", DieSize.D10)
    assert pl.grant_failures(index, state) == ()
    martial = [g for g in state.weapon_proficiencies or () if g.category is MARTIAL]
    assert {g.source.record_key for g in martial} == {
        "classes.fighter",
        "classes.paladin.as_a_multiclass_character",
    }
    dropped = _without(state, "weapon_proficiencies", lambda g: g != martial[1])
    (failure,) = pl.grant_failures(index, dropped)
    assert failure.code is FailureCode.MISSING_STATE and "martial" in failure.detail


def test_play_reads_a_proficiency_two_sources_give_once() -> None:
    """A Criminal Rogue records Thieves' Tools from the background and the
    Core Traits; a Fighter/Paladin records Martial weapons, Light and Medium
    armor and Shields twice. Repair adds the second record to an old sheet,
    so the play readers must answer for it, not refuse it."""
    index = real_index()
    base = complete_character(index, "classes.rogue", 1)
    criminal = base.model_copy(
        update={"background": OriginSelection(record_key="character_origins.criminal")}
    )
    rogue = with_legal_grants(index, criminal)
    assert pl.grant_failures(index, rogue) == ()
    thieves = [g for g in rogue.tool_proficiencies or () if g.record_key == THIEVES]
    assert {g.source.record_key for g in thieves} == {
        "character_origins.criminal",
        "classes.rogue",
    }
    assert grants.tool_proficiency(index, rogue, THIEVES, "thieves_tools")
    for skill in (Skill.SLEIGHT_OF_HAND, Skill.STEALTH):
        assert grants.skill_proficiency(index, rogue, skill) == (1, None)
    both = _multiclass("classes.fighter", "classes.paladin", DieSize.D10)
    for category in (L, M, S):
        assert grants.armor_training(index, both, category)
    assert grants.weapon_proficiency(
        index, both, "equipment.weapons.longsword", MARTIAL, frozenset()
    )


def test_an_unstated_binding_is_not_judged() -> None:
    index = real_index()
    state = _wizard().model_copy(
        update={
            "classes": (
                ClassLevel(
                    class_record_key="classes.nonesuch", level=1, hit_die=DieSize.D6
                ),
            ),
            "level_history": ("classes.nonesuch",),
        }
    )
    assert not pl.stated(index, state) and pl.grant_failures(index, state) == ()


def test_a_revision_never_refuses_what_a_sheet_already_was() -> None:
    """A sheet accepted before this check keeps its faults through an
    unrelated revision; a revision that adds a fault is refused."""
    index = real_index()
    old = complete_character(index, "classes.fighter", 1)
    assert pl.grant_failures(index, old)
    assert (
        pl.revision_failures(
            index, old, old.model_copy(update={"experience_points": 300})
        )
        == ()
    )
    gained = old.model_copy(
        update={
            "classes": (
                ClassLevel(
                    class_record_key="classes.fighter", level=2, hit_die=DieSize.D10
                ),
            ),
            "level_history": ("classes.fighter",) * 2,
        }
    )
    assert pl.revision_failures(index, old, gained) == ()
    worse = _without(gained, "weapon_proficiencies", lambda g: False)
    (failure,) = pl.revision_failures(index, old, worse)
    assert failure.path == "weapon_proficiencies" and "simple" in failure.detail


def test_repair_restores_a_lost_source_and_adds_fixed_grants_only() -> None:
    index = real_index()
    legal = legal_character(index, "classes.fighter", 1)
    lost = GrantSource(record_key="classes.fighter")
    saves = tuple(
        g.model_copy(update={"source": lost}) if g.ability is A.STRENGTH else g
        for g in legal.saving_throw_proficiencies or ()
    )
    no_heavy = _without(legal, "armor_training", lambda g: g.category is not H)
    core = GrantSource(record_key="classes.fighter", component_key="core_traits")
    picks = [g for g in legal.skill_proficiencies or () if g.source == core]
    broken = _without(
        no_heavy, "skill_proficiencies", lambda g: g != picks[0]
    ).model_copy(update={"saving_throw_proficiencies": saves})
    state, changes = pl.repaired(index, broken)
    assert changes == (
        "strength saving throw proficiency: source classes.fighter/- -> "
        "classes.fighter/core_traits",
        "heavy training from classes.fighter/core_traits added",
    )
    assert state.saving_throw_proficiencies == legal.saving_throw_proficiencies
    assert set(state.armor_training or ()) == set(legal.armor_training or ())
    # The missing choice is the player's: it is reported, never made.
    (failure,) = pl.grant_failures(index, state)
    assert "choose 1 more" in failure.detail
    for name in ("skill_proficiencies", "tool_proficiencies", "weapon_proficiencies"):
        assert getattr(state, name) == getattr(broken, name)
    assert pl.repaired(index, state) == (state, ())


def test_repair_leaves_an_invented_grant_it_cannot_place() -> None:
    index = real_index()
    old = complete_character(
        index, "classes.fighter", 1
    )  # an Intelligence save no source gives
    state, _ = pl.repaired(index, old)
    assert SavingThrowGrant(
        ability=A.INTELLIGENCE,
        source=GrantSource(record_key="classes.fighter", component_key="core_traits"),
    ) in (state.saving_throw_proficiencies or ())
    assert any(
        "does not grant intelligence saves" in f.detail
        for f in pl.grant_failures(index, state)
    )


def test_a_new_class_entry_records_its_fixed_multiclass_grants(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``gained_state`` on entering Fighter records exactly its multiclass
    traits, sourced to them, and nothing from the Core Traits. Fighter 1 is
    not an admitted cell (Fighting Style, Weapon Mastery): the roster and the
    untyped-style refusal are patched here to reach the write, which no player
    can do."""
    index = real_index()
    base = legal_character(index, "classes.wizard", 1).model_copy(
        update={"hit_point_gains": (HitPointGain(method="level_1"),)}
    )
    reviewed = dict(advancement.REVIEWED_LEVELS)
    reviewed[("classes.fighter", 1)] = frozenset(
        e.entitlement_key for e in index.progression("classes.fighter") if e.level == 1
    )
    monkeypatch.setattr(advancement, "REVIEWED_LEVELS", reviewed)
    monkeypatch.setattr(
        advancement.fighting_style, "level_refusal", lambda *a, **k: None
    )
    # Fighter's Weapon Mastery (three kinds) is chosen with the gain.
    picks = tuple(f"equipment.weapons.{k}" for k in ("club", "dagger", "mace"))
    after = advancement.gained_state(
        index, base, "classes.fighter", HitPointGain(method="fixed"), picks
    )
    added = set(pl._recorded(after)) - set(pl._recorded(base))
    fixed, choices = pl.entry_grants(index, "classes.fighter") or ((), ())
    assert added == set(fixed) and choices == ()
    assert {g.source.record_key for g in added} == {
        "classes.fighter.as_a_multiclass_character"
    }
    assert {getattr(g, "category", None) for g in added} == {MARTIAL, L, M, S}
    assert pl.grant_failures(index, after) == ()


@pytest.mark.parametrize(
    "class_key", ["classes.bard", "classes.ranger", "classes.rogue"]
)
def test_an_entry_that_needs_a_choice_is_held_by_name(class_key: str) -> None:
    refusal = advancement._entry_grants(real_index(), class_key)
    assert refusal is not None and "which a level gain cannot take yet" in refusal
    assert "skill proficiency choice" in refusal


@pytest.mark.parametrize(
    "class_key",
    sorted(set(MULTICLASS) - {"classes.bard", "classes.ranger", "classes.rogue"}),
)
def test_an_entry_of_fixed_grants_only_is_not_refused_for_its_grants(
    class_key: str,
) -> None:
    """The blanket refusal is gone: what still refuses these entries (all but
    Monk) is their level 1 features, named as before."""
    index = real_index()
    assert advancement._entry_grants(index, class_key) is None
    first = "classes.fighter" if class_key == "classes.wizard" else "classes.wizard"
    refusal = advancement.gain_refusal(
        index, legal_character(index, first, 1), class_key
    )
    assert refusal is None or "multiclass character" not in refusal


def test_an_override_on_the_entry_record_still_refuses() -> None:
    """The existing rule is kept: an applied override on the class's entry
    record refuses the entry (``rests_on``). Only a synthetic ``overridden``
    set is exercised; the bound package has none."""
    index = real_index()
    state = legal_character(index, "classes.fighter", 1)
    assert state.ability_scores is not None
    state = state.model_copy(
        update={
            "ability_scores": state.ability_scores.model_copy(update={"wisdom": 13})
        }
    )
    assert advancement.gain_refusal(index, state, "classes.monk") is None
    changed = dataclasses.replace(
        index, overridden=frozenset({"classes.monk.as_a_multiclass_character"})
    )
    refusal = advancement.gain_refusal(changed, state, "classes.monk")
    assert refusal is not None and "override" in refusal
