"""CRD Issue 15d (#231), AC2 -- Barbarian 3 gained from the sheet, with
Primal Knowledge's skill chosen at acquisition (Owner Decision B) and the
Owner's ruling for a character that already holds every skill on the
Barbarian list.

``classes.md:280-284``: Primal Knowledge gives "proficiency in another skill
of your choice from the skill list available to Barbarians at level 1" and,
separately, lets a raging Barbarian make some checks with Strength. The
Owner's ruling (relayed by the 9 December 2026 assignments; option A widened
it from a Human's Skilled feat to any eligible earlier choice): when all six
are held, the player moves one Barbarian-list skill that an earlier skill
choice alone gives (a class's, Keen Senses', Skillful's, Skilled's) to Primal
Knowledge, and that same choice takes a new, untrained skill from its own
legal options; every other grant and its provenance stay. A fixed grant never
moves. A list exhausted with no eligible choice is refused by name.

Proved on the recorded C16 package (``real_index``) and, for the player's
path, on a real database through ``rpg_sheet`` and the API seam, reloaded.
"""

from __future__ import annotations

from collections.abc import Callable
from uuid import UUID

import pytest

from afterworlds.api import rpg_sheet as seam
from afterworlds.api.dto import (
    RpgExchangeRequestDTO,
    RpgSheetAdvanceRequest,
    RpgSheetRepairRequest,
)
from afterworlds.ingestion.mechanical.representation import (
    DieSize,
    MulticlassSkillProficiencyChoiceFact,
    Skill,
)
from afterworlds.models.dnd5e_state import (
    ClassLevel,
    Dnd5eCharacterState,
    FeatSelection,
    GrantSource,
    HitPoints,
    OriginSelection,
    SkillGrant,
    UsageCounter,
    VocabularyChoice,
)
from afterworlds.models.enums import DiceHandling
from afterworlds.pipeline.rpg import advancement, checks, sheet_legality
from afterworlds.pipeline.rpg import proficiency_legality as pl
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.services import rpg_sheet
from afterworlds.services.dnd5e_state import validation
from afterworlds.services.dnd5e_state.errors import (
    InvalidStateError,
    StaleRevisionError,
)
from tests.pipeline.rpg.test_bounded_checks import _proposal as check_proposal
from tests.rpg_characters import srd_character
from tests.services.dnd5e_state.builders import (
    choice,
    complete_character,
    real_index,
    with_legal_grants,
)
from tests.services.dnd5e_state.conftest import NOW, Table
from tests.services.dnd5e_state.test_sheet_advancement import (
    BARBARIAN,
    CREATION,
    Dice,
    events,
    pending_id,
    set_dice,
)
from tests.services.dnd5e_state.test_sheet_repair import in_story, reloaded, review
from tests.services.dnd5e_state.test_sheet_revision import FIXED, LEVEL_1

Seeder = Callable[..., None]
HUMAN = "character_origins.human"
SOLDIER = "character_origins.soldier"
CORE = GrantSource(record_key=BARBARIAN, component_key="core_traits")
SKILLFUL = GrantSource(record_key=HUMAN, component_key="skillful")
VERSATILE = GrantSource(record_key=HUMAN, component_key="versatile")
SKILLED = GrantSource(
    record_key="feats.skilled", component_key="skilled", choice_id="skilled-1"
)
#: The builders' Sage background: fixed Arcana and History, never moved.
SAGE = GrantSource(
    record_key="character_origins.sage", component_key="skill_proficiencies"
)
PRIMAL = pl.PRIMAL_KNOWLEDGE
BERSERKER = f"{BARBARIAN}.path_of_the_berserker"
#: classes.md:58 "Skill Proficiencies: Choose 2: Animal Handling, Athletics,
#: Intimidation, Nature, Perception, or Survival".
BARBARIAN_LIST = {
    Skill.ANIMAL_HANDLING,
    Skill.ATHLETICS,
    Skill.INTIMIDATION,
    Skill.NATURE,
    Skill.PERCEPTION,
    Skill.SURVIVAL,
}
ALL_HELD = (Skill.ANIMAL_HANDLING, Skill.NATURE, Skill.SURVIVAL)


def human_barbarian(
    skilled: tuple[Skill, ...] = ALL_HELD,
    *,
    core: tuple[Skill, ...] = (Skill.ATHLETICS, Skill.INTIMIDATION),
    skillful: Skill = Skill.PERCEPTION,
    labelled: bool = True,
    background: str | None = None,
    primal: Skill | None = None,
) -> Dnd5eCharacterState:
    """A Human Barbarian 2 (Constitution +1, fixed Hit Points, one Rage
    spent, 900 Experience Points) whose level 1 picks are *core*, whose
    Skillful pick is *skillful* and whose Skilled feat, taken through
    Versatile, chose *skilled*. Labelled: the picks cite the Skilled choice
    record. With *primal*: a Barbarian 3 (Path of the Berserker) whose
    Primal Knowledge chose it, as a sheet stored before this check."""
    index = real_index()
    level = 2 if primal is None else 3
    base = complete_character(
        index,
        BARBARIAN,
        level,
        hit_die=DieSize.D12,
        subclass=None if primal is None else BERSERKER,
    )
    human = GrantSource(record_key=HUMAN)
    picks = (
        *(SkillGrant(skill=s, expertise=False, source=CORE) for s in core),
        SkillGrant(skill=skillful, expertise=False, source=SKILLFUL),
        *(
            SkillGrant(
                skill=s,
                expertise=False,
                source=(
                    SKILLED
                    if labelled
                    else SKILLED.model_copy(update={"choice_id": None})
                ),
            )
            for s in skilled
        ),
        *(
            (SkillGrant(skill=primal, expertise=False, source=PRIMAL),)
            if primal
            else ()
        ),
    )
    state = base.model_copy(
        update={
            "species": OriginSelection(record_key=HUMAN),
            "background": (
                base.background
                if background is None
                else OriginSelection(record_key=background)
            ),
            "choices": (
                (
                    choice(
                        index,
                        "skilled-1",
                        "feats.skilled",
                        "skilled",
                        *(
                            VocabularyChoice(vocabulary="skill", value=s.value)
                            for s in skilled
                        ),
                    ),
                )
                if labelled
                else ()
            ),
            "feats": (
                *(base.feats or ()),
                FeatSelection(
                    feat_record_key="feats.skilled",
                    source=VERSATILE,
                    choice_ids=("skilled-1",) if labelled else (),
                ),
            ),
            "languages": tuple(
                g.model_copy(update={"source": CREATION}) for g in base.languages or ()
            ),
            "speeds": tuple(
                g.model_copy(
                    update={
                        "source": human.model_copy(update={"component_key": "speed"})
                    }
                )
                for g in base.speeds or ()
            ),
            "senses": (),
            "skill_proficiencies": (),
            "experience_points": 900 if primal is None else 2700,
            "hit_point_gains": (LEVEL_1, *(FIXED,) * (level - 1)),
            "usage_counters": tuple(
                c.model_copy(update={"expended": 1}) for c in base.usage_counters or ()
            ),
        }
    )
    filled = with_legal_grants(index, pl.with_grants(state, picks))
    # The background's fixed skills, then exactly these picks, whatever the
    # filler judged of them.
    fixed = tuple(
        g
        for g in filled.skill_proficiencies or ()
        if g.source.record_key == filled.background.record_key  # type: ignore[union-attr]
    )
    filled = pl.with_grants(
        filled.model_copy(update={"skill_proficiencies": fixed}), picks
    )
    maximum, _ = sheet_legality.stated_maximum(index, filled)
    assert maximum is not None
    return filled.model_copy(
        update={"hit_points": HitPoints(current=maximum, maximum=maximum, temporary=0)}
    )


RANGER = "classes.ranger"
ELF = "character_origins.elf"
RANGER_CORE = GrantSource(record_key=RANGER, component_key="core_traits")
KEEN = GrantSource(record_key=ELF, component_key="keen_senses")
#: classes.md, Ranger: "Choose 3: Animal Handling, Athletics, Insight,
#: Investigation, Nature, Perception, Stealth, or Survival".
RANGER_PICKS = (Skill.ANIMAL_HANDLING, Skill.NATURE, Skill.SURVIVAL)


def _skill(skill: Skill, source: GrantSource) -> SkillGrant:
    return SkillGrant(skill=skill, expertise=False, source=source)


def _with_maximum(state: Dnd5eCharacterState) -> Dnd5eCharacterState:
    maximum, _ = sheet_legality.stated_maximum(real_index(), state)
    assert maximum is not None
    return state.model_copy(
        update={"hit_points": HitPoints(current=maximum, maximum=maximum, temporary=0)}
    )


def elf_soldier_ranger(
    ranger: tuple[Skill, ...] = RANGER_PICKS,
    keen: Skill = Skill.PERCEPTION,
) -> Dnd5eCharacterState:
    """An ordinary Elf Soldier Ranger 1 / Barbarian 2 (Strength and Wisdom
    13 for the multiclass), each Barbarian level gained by the sheet's own
    advancement: the Soldier's fixed Athletics and Intimidation, Ranger's
    level 1 picks *ranger*, Keen Senses' *keen*. By default it holds all six
    Barbarian skills, none through a feat. One Rage spent; 2,700 Experience
    Points, so Barbarian 3 (character level 4) is due."""
    index = real_index()
    base = complete_character(index, RANGER, 1, hit_die=DieSize.D10)
    assert base.ability_scores is not None
    state = base.model_copy(
        update={
            "background": OriginSelection(record_key=SOLDIER),
            "ability_scores": base.ability_scores.model_copy(
                update={"strength": 13, "wisdom": 13}
            ),
            "skill_proficiencies": (),
            "saving_throw_proficiencies": (),
            "hit_point_gains": (LEVEL_1,),
        }
    )
    picks = (*(_skill(s, RANGER_CORE) for s in ranger), _skill(keen, KEEN))
    state = with_legal_grants(index, pl.with_grants(state, picks))
    state = _with_maximum(state)
    mastery = advancement.mastery_choice(index, state, BARBARIAN)
    assert mastery is not None
    state = advancement.gained_state(
        index, state, BARBARIAN, FIXED, mastery.kinds[: mastery.count]
    )
    state = advancement.gained_state(index, _with_maximum(state), BARBARIAN, FIXED)
    return _with_maximum(state).model_copy(
        update={
            "experience_points": 2700,
            "usage_counters": tuple(
                (
                    c.model_copy(update={"expended": 1})
                    if c.entitlement_key == "rages"
                    else c
                )
                for c in state.usage_counters or ()
            ),
        }
    )


def offered(
    found: advancement.LevelChoices | None,
) -> dict[tuple[Skill, GrantSource], set[Skill]]:
    """Each exchange offered: (skill, source) -> its replacement skills."""
    assert found is not None and found.primal_options == ()
    out = {}
    for e in found.exchanges:
        # Every replacement keeps the moved pick's own source and choice.
        assert {r.source for r in e.replacements} == {e.grant.source}
        out[(e.grant.skill, e.grant.source)] = {r.skill for r in e.replacements}
    return out


def skills(state: Dnd5eCharacterState) -> list[tuple[Skill, GrantSource]]:
    return [(g.skill, g.source) for g in state.skill_proficiencies or ()]


def key(skill: Skill, source: GrantSource) -> str:
    return pl.grant_key(SkillGrant(skill=skill, expertise=False, source=source))


def gain(
    table: Table,
    story: UUID,
    method: str = "fixed",
    *,
    revision: int = 1,
    confirm: bool = True,
    dice: Dice | None = None,
    roll: int | None = None,
    picks: advancement.LevelPicks = advancement.LevelPicks(),  # noqa: B008
) -> rpg_sheet.LevelGain:
    with table.factory() as s, s.begin():
        return rpg_sheet.advance(
            s,
            story,
            BARBARIAN,
            method,  # type: ignore[arg-type]
            expected_revision=revision,
            confirm=confirm,
            dice=dice or Dice(1),
            now=NOW,
            roll=roll,
            picks=picks,
        )


def refused(table: Table, story: UUID, **kwargs: object) -> str:
    with pytest.raises(InvalidStateError) as caught:
        gain(table, story, **kwargs)  # type: ignore[arg-type]
    return " ".join(f.detail for f in caught.value.failures)


# The exchange the tests make: Nature leaves Skilled for Primal Knowledge and
# Skilled takes Insight, which the character lacked.
MOVE = advancement.LevelPicks(
    subclass=BERSERKER,
    relinquish=key(Skill.NATURE, SKILLED),
    replacement=key(Skill.INSIGHT, SKILLED),
)


# ---------------------------------------------------------------------------
# The judge, on the bound package
# ---------------------------------------------------------------------------


def test_barbarian_3_offers_its_subclass_and_each_untrained_list_skill() -> None:
    """The ordinary path: Survival is the one Barbarian skill this character
    lacks, so it is Primal Knowledge's only option, and no exchange is
    offered. The subclass is a choice too, from the reviewed SRD subclass."""
    index = real_index()
    state = human_barbarian((Skill.ANIMAL_HANDLING, Skill.NATURE, Skill.INSIGHT))
    assert pl.grant_failures(index, state) == ()
    assert advancement.gain_refusal(index, state, BARBARIAN) is None
    found = advancement.level_choices(index, state, BARBARIAN)
    assert found is not None and found.primal_knowledge
    assert found.subclasses == (BERSERKER,)
    assert [(g.skill, g.source) for g in found.primal_options] == [
        (Skill.SURVIVAL, PRIMAL)
    ]
    assert found.exchanges == ()
    # Barbarian 2 takes neither choice.
    level_1 = state.model_copy(
        update={
            "classes": (
                ClassLevel(class_record_key=BARBARIAN, level=1, hit_die=DieSize.D12),
            ),
            "level_history": (BARBARIAN,),
        }
    )
    assert advancement.level_choices(index, level_1, BARBARIAN) is None


def test_with_every_list_skill_held_each_eligible_earlier_choice_may_move() -> None:
    """All six are held: Athletics and Intimidation (Barbarian's level 1
    choice), Perception (Skillful, the species' choice) and Animal Handling,
    Nature and Survival (Skilled, through Versatile). Primal Knowledge offers
    no skill. Each Skilled pick and Skillful's Perception may move, each with
    the untrained skills its own choice may take (any skill, for both). The
    Barbarian's own picks are offered no move: every skill on their list is
    then held, so that choice has nothing new to take."""
    index = real_index()
    state = human_barbarian()
    assert {s for s, _ in skills(state)} >= BARBARIAN_LIST
    assert pl.grant_failures(index, state) == ()
    moves = offered(advancement.level_choices(index, state, BARBARIAN))
    assert set(moves) == {
        *((s, SKILLED) for s in ALL_HELD),
        (Skill.PERCEPTION, SKILLFUL),
    }
    held = {s for s, _ in skills(state)}
    assert all(m and not m & held for m in moves.values())
    assert Skill.INSIGHT in moves[(Skill.NATURE, SKILLED)]
    assert Skill.INSIGHT in moves[(Skill.PERCEPTION, SKILLFUL)]
    # Skillful's move, once refused, now writes a clean sheet.
    after, told = advancement.gained(
        index,
        state,
        BARBARIAN,
        FIXED,
        (),
        advancement.LevelPicks(
            subclass=BERSERKER,
            relinquish=key(Skill.PERCEPTION, SKILLFUL),
            replacement=key(Skill.INSIGHT, SKILLFUL),
        ),
    )
    assert told[1:] == (
        "perception proficiency from character_origins.human/skillful moved to "
        "classes.barbarian.primal_knowledge/primal_knowledge",
        "insight proficiency from character_origins.human/skillful chosen in its "
        "place",
    )
    assert (Skill.INSIGHT, SKILLFUL) in skills(after)
    assert (Skill.PERCEPTION, PRIMAL) in skills(after)
    assert pl.grant_failures(index, after) == ()


def test_an_elf_soldier_ranger_moves_a_class_or_keen_senses_pick() -> None:
    """The ordinary Elf Soldier Ranger 1 / Barbarian 2: the Soldier's fixed
    Athletics and Intimidation never move. Ranger's level 1 picks may, each
    replaced from the Ranger list (Insight, Investigation, Stealth are the
    untrained ones), and Keen Senses' Perception may, replaced only by
    Insight (its list is Insight, Perception, Survival; Survival is held).
    The built sheet is legal, and the level is otherwise admitted."""
    index = real_index()
    state = elf_soldier_ranger()
    assert validation.validate_character(index, state) == ()
    assert pl.grant_failures(index, state) == ()
    soldier = GrantSource(record_key=SOLDIER, component_key="skill_proficiencies")
    assert {(Skill.ATHLETICS, soldier), (Skill.INTIMIDATION, soldier)} <= set(
        skills(state)
    )
    assert advancement.gain_refusal(index, state, BARBARIAN) is None
    ranger_list = {Skill.INSIGHT, Skill.INVESTIGATION, Skill.STEALTH}
    assert offered(advancement.level_choices(index, state, BARBARIAN)) == {
        **{(s, RANGER_CORE): ranger_list for s in RANGER_PICKS},
        (Skill.PERCEPTION, KEEN): {Skill.INSIGHT},
    }


def test_the_keen_senses_exchange_keeps_every_other_grant() -> None:
    """Perception leaves Keen Senses for Primal Knowledge and Keen Senses
    takes Insight: the lines name the source that changes, the Ranger and
    Soldier grants stay, the sheet is legal, and the Rage counter rises to
    three with the spent use kept."""
    index = real_index()
    state = elf_soldier_ranger()
    move = advancement.LevelPicks(
        subclass=BERSERKER,
        relinquish=key(Skill.PERCEPTION, KEEN),
        replacement=key(Skill.INSIGHT, KEEN),
    )
    after, told = advancement.gained(index, state, BARBARIAN, FIXED, (), move)
    assert told == (
        "Barbarian subclass Path of the Berserker chosen",
        "perception proficiency from character_origins.elf/keen_senses moved to "
        "classes.barbarian.primal_knowledge/primal_knowledge",
        "insight proficiency from character_origins.elf/keen_senses chosen in its "
        "place",
    )
    assert skills(after) == [
        *(
            (Skill.INSIGHT, KEEN) if (s, src) == (Skill.PERCEPTION, KEEN) else (s, src)
            for s, src in skills(state)
        ),
        (Skill.PERCEPTION, PRIMAL),
    ]
    assert pl.grant_failures(index, after) == ()
    assert validation.validate_character(index, _with_maximum(after)) == ()
    (rages,) = [c for c in after.usage_counters or () if c.entitlement_key == "rages"]
    assert (rages.maximum, rages.expended) == (3, 1)


def test_a_class_entered_later_moves_its_multiclass_pick() -> None:
    """Barbarian first: an Elf Soldier Barbarian 2 / Ranger 1 whose
    Barbarian picks are Animal Handling and Nature, whose Keen Senses is
    Perception and whose Ranger entry (one skill from the Ranger list) took
    Survival. That entry pick is filed under Ranger's multiclass record and
    may move, replaced from the Ranger list; the Barbarian's own picks are
    offered no move."""
    index = real_index()
    barbarian = GrantSource(record_key=BARBARIAN, component_key="core_traits")
    ranger_entry = _entry_choice(RANGER)
    base = complete_character(index, BARBARIAN, 2, hit_die=DieSize.D12)
    state = base.model_copy(
        update={
            "background": OriginSelection(record_key=SOLDIER),
            "classes": (
                ClassLevel(class_record_key=BARBARIAN, level=2, hit_die=DieSize.D12),
                ClassLevel(class_record_key=RANGER, level=1, hit_die=DieSize.D10),
            ),
            "level_history": (BARBARIAN, BARBARIAN, RANGER),
            "skill_proficiencies": (),
            "saving_throw_proficiencies": (),
        }
    )
    picks = (
        _skill(Skill.ANIMAL_HANDLING, barbarian),
        _skill(Skill.NATURE, barbarian),
        _skill(Skill.PERCEPTION, KEEN),
        _skill(Skill.SURVIVAL, ranger_entry),
    )
    state = with_legal_grants(index, pl.with_grants(state, picks))
    assert pl.grant_failures(index, state) == ()
    assert advancement.gain_refusal(index, state, BARBARIAN) is None
    assert offered(advancement.level_choices(index, state, BARBARIAN)) == {
        (Skill.SURVIVAL, ranger_entry): {
            Skill.INSIGHT,
            Skill.INVESTIGATION,
            Skill.STEALTH,
        },
        (Skill.PERCEPTION, KEEN): {Skill.INSIGHT},
    }


def test_duplicate_holdings_are_never_offered_either_copy() -> None:
    """A Soldier whose Barbarian picks are Athletics (the Soldier's too) and
    Nature, whose Skillful and Skilled both chose Perception, and whose
    Skilled also chose Animal Handling and Survival. Moving either copy of a
    skill held twice frees nothing, so neither is offered; Skilled's Animal
    Handling and Survival, held once, are."""
    index = real_index()
    state = human_barbarian(
        (Skill.ANIMAL_HANDLING, Skill.SURVIVAL, Skill.PERCEPTION),
        core=(Skill.ATHLETICS, Skill.NATURE),
        background=SOLDIER,
    )
    assert pl.grant_failures(index, state) == ()
    assert len(pl.report(index, state).overlaps) == 2
    assert set(offered(advancement.level_choices(index, state, BARBARIAN))) == {
        (Skill.ANIMAL_HANDLING, SKILLED),
        (Skill.SURVIVAL, SKILLED),
    }


def test_the_exchange_frees_the_moved_skill_and_keeps_the_rest() -> None:
    """Nature moves to Primal Knowledge; the freed Skilled selection takes
    Insight. Animal Handling and Survival stay with Skilled, every pick keeps
    its source and choice, the choice record selects Insight in Nature's
    place, the feat selection is unchanged, and the sheet is legal."""
    index = real_index()
    state = human_barbarian()
    after, told = advancement.gained(index, state, BARBARIAN, FIXED, (), MOVE)
    assert told == (
        "Barbarian subclass Path of the Berserker chosen",
        "nature proficiency from feats.skilled/skilled (choice skilled-1) moved to "
        "classes.barbarian.primal_knowledge/primal_knowledge",
        "insight proficiency from feats.skilled/skilled (choice skilled-1) chosen "
        "in its place",
    )
    assert skills(after) == [
        (Skill.ARCANA, SAGE),
        (Skill.HISTORY, SAGE),
        (Skill.ATHLETICS, CORE),
        (Skill.INTIMIDATION, CORE),
        (Skill.PERCEPTION, SKILLFUL),
        (Skill.ANIMAL_HANDLING, SKILLED),
        (Skill.INSIGHT, SKILLED),
        (Skill.SURVIVAL, SKILLED),
        (Skill.NATURE, PRIMAL),
    ]
    (record,) = [c for c in after.choices or () if c.choice_id == "skilled-1"]
    assert [s.value for s in record.selected] == [  # type: ignore[union-attr]
        "animal_handling",
        "insight",
        "survival",
    ]
    assert after.feats == state.feats
    assert pl.grant_failures(index, after) == ()
    assert validation.validate_character(index, after) == ()
    (barbarian,) = after.classes or ()
    assert (barbarian.level, barbarian.subclass_record_key) == (3, BERSERKER)


def test_a_skill_another_source_also_gives_is_not_freed_by_moving() -> None:
    """A Soldier's Athletics is also a Skilled pick here: relinquishing the
    Skilled grant would not free Athletics, so it is not offered (Primal
    Knowledge would repeat the Soldier's fixed grant, which never moves).
    Animal Handling, which only Skilled gives, is, and so is Skillful's
    Perception; the Barbarian's Nature and Survival have no untrained list
    skill to take instead."""
    index = real_index()
    state = human_barbarian(
        (Skill.ANIMAL_HANDLING, Skill.ATHLETICS, Skill.HISTORY),
        core=(Skill.NATURE, Skill.SURVIVAL),
        background=SOLDIER,
    )
    assert pl.grant_failures(index, state) == ()
    assert set(offered(advancement.level_choices(index, state, BARBARIAN))) == {
        (Skill.ANIMAL_HANDLING, SKILLED),
        (Skill.PERCEPTION, SKILLFUL),
    }


def test_the_ordinary_path_offers_no_exchange_beside_a_skillful_pick() -> None:
    """Survival from Skillful is held from level 1, so Primal Knowledge does
    not offer it; the one list skill this Soldier lacks, Perception, is
    offered, and with a skill left to take nothing is offered to move."""
    index = real_index()
    state = human_barbarian(
        (Skill.HISTORY, Skill.INSIGHT, Skill.MEDICINE),
        core=(Skill.ANIMAL_HANDLING, Skill.NATURE),
        skillful=Skill.SURVIVAL,
        background=SOLDIER,
    )
    assert pl.grant_failures(index, state) == ()
    assert {s for s, _ in skills(state)} | {Skill.PERCEPTION} >= BARBARIAN_LIST
    found = advancement.level_choices(index, state, BARBARIAN)
    assert found is not None and found.exchanges == ()
    assert [g.skill for g in found.primal_options] == [Skill.PERCEPTION]


def test_a_pick_the_sheet_does_not_date_never_moves(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Chronology: a choice moves only when the sheet records it as made
    before Primal Knowledge. A Soldier whose Barbarian picks are Perception
    and Nature, whose Skillful chose Stealth (off the list) and whose Skilled
    chose Animal Handling, Survival and Insight: taken through Versatile, the
    Skilled picks are dated (character level 1) and those two may move.

    The one undated construction tried (a Skilled feat cited to an Ability
    Score Improvement not yet gained) is itself refused, so the sheet's
    dating is withheld here for Skilled alone. Its picks still bar Primal
    Knowledge but are not offered, no other choice is eligible (the
    Barbarian's picks have nothing new to take), and the level is refused by
    name, asking for the evidence: incomplete evidence is not "no path", so
    ruling C's specialization is not offered."""
    index = real_index()
    state = human_barbarian(
        (Skill.ANIMAL_HANDLING, Skill.SURVIVAL, Skill.INSIGHT),
        core=(Skill.PERCEPTION, Skill.NATURE),
        skillful=Skill.STEALTH,
        background=SOLDIER,
    )
    assert pl.grant_failures(index, state) == ()
    assert set(offered(advancement.level_choices(index, state, BARBARIAN))) == {
        (Skill.ANIMAL_HANDLING, SKILLED),
        (Skill.SURVIVAL, SKILLED),
    }
    dated = pl._when

    def undated(
        index: object, state: Dnd5eCharacterState, source: GrantSource
    ) -> frozenset[int] | None:
        if source.record_key == SKILLED.record_key:
            return None
        return dated(index, state, source)  # type: ignore[arg-type]

    monkeypatch.setattr(pl, "_when", undated)
    refusal = advancement.gain_refusal(index, state, BARBARIAN)
    assert refusal == advancement.PRIMAL_EVIDENCE_NEEDED.format(
        gap="animal_handling proficiency from feats.skilled/skilled (choice "
        "skilled-1) could move to classes.barbarian.primal_knowledge/"
        "primal_knowledge, but the sheet does not record when (or under which "
        "selection) it was chosen"
    )
    assert advancement.level_choices(index, state, BARBARIAN) is None


def _entry_choice(class_key: str) -> GrantSource:
    """The skill choice of *class_key*'s multiclass entry record."""
    entry = f"{class_key}.as_a_multiclass_character"
    record = real_index().record(entry)
    assert record is not None
    (component,) = [
        c.semantic_key
        for c in record.components
        for f in c.facts
        if isinstance(f.fact, MulticlassSkillProficiencyChoiceFact)
    ]
    return GrantSource(record_key=entry, component_key=component)


def test_a_later_pick_is_not_moved_and_not_invalidated() -> None:
    """A stored Human Barbarian 3 whose Primal Knowledge repeated Athletics
    (refused), then a Ranger level (character level 4) whose entry pick is
    Survival, which Skilled also chose. The Ranger pick came after Primal
    Knowledge, so it neither bars Skilled's Survival from moving nor is ever
    offered itself. Repaired (the repeat removed, Survival moved, Medicine
    chosen for Skilled), the later Ranger pick stands as an ordinary overlap
    and the sheet judges clean."""
    index = real_index()
    entry = _entry_choice(RANGER)
    stored = human_barbarian(primal=Skill.ATHLETICS)
    later = stored.model_copy(
        update={
            "classes": (
                *(stored.classes or ()),
                ClassLevel(class_record_key=RANGER, level=1, hit_die=DieSize.D10),
            ),
            "level_history": (*(stored.level_history or ()), RANGER),
        }
    )
    later, _ = pl.repaired(
        index, pl.with_grants(later, (_skill(Skill.SURVIVAL, entry),))
    )
    (failure,) = pl.grant_failures(index, later)
    assert "choose a different skill" in failure.detail
    moves = offered(
        advancement.LevelChoices(
            primal_knowledge=True, exchanges=pl.primal_exchanges(index, later)
        )
    )
    assert set(moves) == {
        *((s, SKILLED) for s in ALL_HELD),
        (Skill.PERCEPTION, SKILLFUL),
    }
    after, changes, _ = pl.edited(
        index,
        later,
        (),
        (key(Skill.ATHLETICS, PRIMAL),),
        (key(Skill.SURVIVAL, SKILLED), key(Skill.MEDICINE, SKILLED)),
    )
    assert changes[1:] == (
        "survival proficiency from feats.skilled/skilled (choice skilled-1) moved "
        "to classes.barbarian.primal_knowledge/primal_knowledge",
        "medicine proficiency from feats.skilled/skilled (choice skilled-1) chosen "
        "in its place",
    )
    assert pl.grant_failures(index, after) == ()
    assert (Skill.SURVIVAL, entry) in skills(after)
    assert (Skill.SURVIVAL, PRIMAL) in skills(after)
    # The two Survival grants are one legal overlap (Decision A), not a fault.
    ((pick, other),) = pl.report(index, after).overlaps
    assert {pick.source, other.source} == {entry, PRIMAL}


@pytest.mark.parametrize(
    ("picks", "reason"),
    [
        (
            advancement.LevelPicks(),
            "Choose this level's subclass: Path of the Berserker",
        ),
        (
            advancement.LevelPicks(subclass=f"{BARBARIAN}.path_of_the_zealot"),
            "Choose this level's subclass",
        ),
        (
            advancement.LevelPicks(subclass=BERSERKER),
            "Choose one of the earlier choices' skills offered",
        ),
        (
            advancement.LevelPicks(
                subclass=BERSERKER, primal_knowledge=key(Skill.NATURE, PRIMAL)
            ),
            "holds every skill Primal Knowledge offers",
        ),
        (
            advancement.LevelPicks(
                subclass=BERSERKER,
                relinquish=key(Skill.ATHLETICS, CORE),
                replacement=key(Skill.INSIGHT, CORE),
            ),
            "Choose one of the earlier choices' skills offered",
        ),
        (
            advancement.LevelPicks(
                subclass=BERSERKER,
                relinquish=key(Skill.ARCANA, SAGE),
                replacement=key(Skill.INSIGHT, SAGE),
            ),
            "Choose one of the earlier choices' skills offered",
        ),
        (
            advancement.LevelPicks(
                subclass=BERSERKER,
                relinquish=key(Skill.NATURE, SKILLED),
                replacement=key(Skill.ARCANA, SKILLED),
            ),
            "Choose one of the new skills offered for feats.skilled/skilled "
            "(choice skilled-1)",
        ),
        (
            advancement.LevelPicks(
                subclass=BERSERKER,
                relinquish=key(Skill.PERCEPTION, SKILLFUL),
                replacement=key(Skill.INSIGHT, SKILLED),
            ),
            "Choose one of the new skills offered for character_origins.human/skillful",
        ),
        (
            advancement.LevelPicks(
                subclass=BERSERKER,
                relinquish=key(Skill.NATURE, SKILLED),
                replacement=key(Skill.NATURE, SKILLED),
            ),
            "Choose one of the new skills offered",
        ),
        (
            advancement.LevelPicks(
                subclass=BERSERKER,
                relinquish=key(Skill.NATURE, SKILLED),
                replacement=key(Skill.ATHLETICS, SKILLED),
            ),
            "Choose one of the new skills offered",
        ),
        (
            advancement.LevelPicks(
                subclass=BERSERKER,
                relinquish=key(Skill.NATURE, SKILLED),
                replacement=pl.grant_key(
                    SkillGrant(
                        skill=Skill.INSIGHT,
                        expertise=False,
                        source=SKILLED.model_copy(update={"choice_id": None}),
                    )
                ),
            ),
            "Choose one of the new skills offered",
        ),
    ],
    ids=[
        "nothing",
        "unknown-subclass",
        "no-exchange",
        "primal-pick-when-all-held",
        "class-pick-with-nothing-new",
        "fixed-grant",
        "held-replacement",
        "replacement-for-another-source",
        "moved-skill-back",
        "core-skill-replacement",
        "replacement-losing-its-choice",
    ],
)
def test_an_invalid_selection_is_refused_by_name(
    picks: advancement.LevelPicks, reason: str
) -> None:
    index = real_index()
    state = human_barbarian()
    found = advancement.level_choices(index, state, BARBARIAN)
    refusal = advancement.picks_refusal(found, picks)
    assert refusal is not None and reason in refusal


def test_the_ordinary_path_refuses_an_exchange_and_a_trained_skill() -> None:
    index = real_index()
    state = human_barbarian((Skill.ANIMAL_HANDLING, Skill.NATURE, Skill.INSIGHT))
    found = advancement.level_choices(index, state, BARBARIAN)
    assert "no earlier choice's skill moves" in str(
        advancement.picks_refusal(
            found,
            advancement.LevelPicks(
                subclass=BERSERKER,
                relinquish=key(Skill.NATURE, SKILLED),
                replacement=key(Skill.SURVIVAL, SKILLED),
            ),
        )
    )
    for trained in (Skill.ATHLETICS, Skill.NATURE, Skill.ARCANA):
        assert "Choose one of the skills offered" in str(
            advancement.picks_refusal(
                found,
                advancement.LevelPicks(
                    subclass=BERSERKER, primal_knowledge=key(trained, PRIMAL)
                ),
            )
        )


# ---------------------------------------------------------------------------
# The player's sheet: level-up, refusals, the player's die
# ---------------------------------------------------------------------------


def test_the_ordinary_path_gains_barbarian_3_through_the_sheet(
    table: Table, srd_content: Seeder
) -> None:
    """Survival, untrained, is chosen for Primal Knowledge with the subclass;
    previewed (nothing written), confirmed and reloaded."""
    old = human_barbarian((Skill.ANIMAL_HANDLING, Skill.NATURE, Skill.INSIGHT))
    story, sheet = in_story(table, srd_content, old)
    (offer,) = [
        o for o in review(table, story).offers if o.class_record_key == BARBARIAN
    ]
    assert offer.refusal is None and offer.subclass_options == (BERSERKER,)
    assert [g.skill for g in offer.primal_knowledge_options] == [Skill.SURVIVAL]
    picks = advancement.LevelPicks(
        subclass=BERSERKER, primal_knowledge=key(Skill.SURVIVAL, PRIMAL)
    )
    preview = gain(table, story, confirm=False, picks=picks)
    assert preview.grants == (
        "Barbarian subclass Path of the Berserker chosen",
        "survival proficiency from "
        "classes.barbarian.primal_knowledge/primal_knowledge chosen",
    )
    assert reloaded(table, sheet) == (1, old) and events(table, story) == []
    gain(table, story, picks=picks)
    revision, state = reloaded(table, sheet)
    assert revision == 2
    assert skills(state) == [*skills(old), (Skill.SURVIVAL, PRIMAL)]
    assert review(table, story).grant_problems == ()


def test_the_exchange_gains_barbarian_3_through_the_player_sheet_flow(
    table: Table, srd_content: Seeder
) -> None:
    """The Owner's exchange end to end, through the API seam the Sheet panel
    calls: offered on the view, previewed with every move named and nothing
    written, confirmed, then read again from the database. The level, the
    subclass, a third Rage (the spent one still spent), the moved and new
    skills with their sources, and the advanced event naming the picks;
    no grant problem; a retry is stale. Primal Knowledge's separate Rage
    clause is held from the class level: the check guard now names it."""
    old = human_barbarian()
    story, sheet = in_story(table, srd_content, old)
    view = seam.read_sheet_view(table.factory, story)
    # Offered only with the level: the repair form has no exchange to show.
    assert view.grant_exchanges == []
    (offer,) = [o for o in view.offers if o.class_record_key == BARBARIAN]
    assert offer.refusal is None and offer.primal_knowledge_options == []
    assert offer.subclass_options == [BERSERKER]
    nature = next(e for e in offer.primal_knowledge_exchanges if "nature" in e.label)
    assert nature.key == MOVE.relinquish
    assert MOVE.replacement in {r.key for r in nature.replacements}
    # Each move and replacement names the source and choice that changes.
    assert nature.label == (
        "nature proficiency from feats.skilled/skilled (choice skilled-1)"
    )
    assert "insight proficiency for feats.skilled/skilled (choice skilled-1)" in {
        r.label for r in nature.replacements
    }
    labels = {e.label for e in offer.primal_knowledge_exchanges}
    assert "perception proficiency from character_origins.human/skillful" in labels
    assert not any("core_traits" in label for label in labels)

    def request(confirm: bool, revision: int = 1) -> RpgSheetAdvanceRequest:
        return RpgSheetAdvanceRequest(
            expected_sheet_revision=revision,
            class_record_key=BARBARIAN,
            method="fixed",
            confirm=confirm,
            subclass=BERSERKER,
            exchange=RpgExchangeRequestDTO(
                relinquish=nature.key, replacement=str(MOVE.replacement)
            ),
        )

    preview = seam.run_sheet_advance(table.factory, story, request(False))
    assert preview.level_gain is not None
    assert len(preview.level_gain.grants) == 3
    assert "moved to classes.barbarian.primal_knowledge" in preview.level_gain.grants[1]
    assert reloaded(table, sheet) == (1, old) and events(table, story) == []

    done = seam.run_sheet_advance(table.factory, story, request(True))
    assert (done.level, done.sheet_revision, done.grant_problems) == (3, 2, [])
    revision, state = reloaded(table, sheet)
    assert revision == 2
    after = seam.read_sheet_view(table.factory, story)
    assert (after.level, after.grant_problems, after.grant_choices) == (3, [], [])
    assert after.grant_exchanges == []
    assert (Skill.NATURE, PRIMAL) in skills(state)
    assert (Skill.INSIGHT, SKILLED) in skills(state)
    assert (Skill.NATURE, SKILLED) not in skills(state)
    (barbarian,) = state.classes or ()
    assert barbarian.subclass_record_key == BERSERKER
    assert state.usage_counters == (
        UsageCounter(
            counter_id=f"{BARBARIAN}:rages",
            source=GrantSource(record_key=BARBARIAN),
            entitlement_key="rages",
            maximum=3,
            expended=1,
        ),
    )
    index = real_index()
    assert pl.grant_failures(index, state) == ()
    assert validation.validate_character(index, state) == ()
    ((kind, _, _, payload),) = events(table, story)
    assert kind == "advanced"
    assert payload["picks"] == {
        "subclass": BERSERKER,
        "relinquish": nature.key,
        "replacement": MOVE.replacement,
    }
    assert payload["recorded"] == list(preview.level_gain.grants)
    assert set(payload["before"]) >= {"skill_proficiencies", "choices", "classes"}
    # Retried: stale, and nothing doubled.
    with pytest.raises(Exception) as caught:
        seam.run_sheet_advance(table.factory, story, request(True))
    assert getattr(caught.value, "status_code", None) == 409
    assert reloaded(table, sheet)[0] == 2 and len(events(table, story)) == 1
    # Level 2 refused checks for Rage; level 3 holds Primal Knowledge, whose
    # Rage clause can change a check, and the guard names it before any die.
    for sheet_state, feature in ((old, "rage"), (state, "primal_knowledge")):
        with pytest.raises(AdjudicationRefusal) as refusal:
            checks.prepare(check_proposal(), srd_character(sheet_state))
        assert refusal.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY
        assert f"classes.barbarian.{feature}" in refusal.value.detail


@pytest.mark.parametrize(
    "picks",
    [
        advancement.LevelPicks(),
        advancement.LevelPicks(
            subclass=BERSERKER,
            relinquish=key(Skill.ATHLETICS, CORE),
            replacement=key(Skill.INSIGHT, CORE),
        ),
        advancement.LevelPicks(
            subclass=BERSERKER,
            relinquish=key(Skill.NATURE, SKILLED),
            replacement=key(Skill.ATHLETICS, SKILLED),
        ),
    ],
    ids=["nothing", "class-pick-with-nothing-new", "held-replacement"],
)
def test_an_invalid_selection_writes_nothing(
    table: Table, srd_content: Seeder, picks: advancement.LevelPicks
) -> None:
    """Refused before any die, in preview and on confirmation, under either
    dice mode and method: no revision, event, request or roll."""
    old = human_barbarian()
    story, sheet = in_story(table, srd_content, old)
    dice = Dice(6)
    for handling in DiceHandling:
        set_dice(table, story, handling)
        for method in ("fixed", "rolled"):
            for confirm in (False, True):
                assert refused(
                    table, story, method=method, confirm=confirm, dice=dice, picks=picks
                )
    assert dice.asked == [] and events(table, story) == []
    assert reloaded(table, sheet) == (1, old)
    assert review(table, story).die_request is None


def test_a_stale_selection_writes_nothing(table: Table, srd_content: Seeder) -> None:
    """A selection made against an older revision is refused as stale; one
    naming a pick the sheet no longer records is refused by name."""
    old = human_barbarian()
    story, sheet = in_story(table, srd_content, old)
    with pytest.raises(StaleRevisionError):
        gain(table, story, revision=7, picks=MOVE)
    gone = advancement.LevelPicks(
        subclass=BERSERKER,
        relinquish=key(Skill.MEDICINE, SKILLED),
        replacement=key(Skill.INSIGHT, SKILLED),
    )
    assert "Choose one of the earlier choices' skills offered" in refused(
        table, story, picks=gone
    )
    assert reloaded(table, sheet) == (1, old) and events(table, story) == []


def test_a_player_rolled_level_keeps_its_exchange_with_the_request(
    table: Table, srd_content: Seeder
) -> None:
    """``player_rolls``: the picks are stored with the d12 request, judged
    first; other picks are refused while it is open; the result alone gains
    the level with the request's picks."""
    story, sheet = in_story(table, srd_content, human_barbarian())
    set_dice(table, story, DiceHandling.PLAYER_ROLLS)
    gain(table, story, "rolled", picks=MOVE)
    request = review(table, story).die_request
    assert request is not None
    assert request == rpg_sheet.DieRequest(
        class_record_key=BARBARIAN,
        class_level=3,
        level=3,
        die="d12",
        event_id=pending_id(table, story),
        subclass=BERSERKER,
        relinquish=MOVE.relinquish,
        replacement=MOVE.replacement,
        grants=request.grants,
    )
    # The reviewed lines are kept with the request, shown again on reload.
    assert request.grants[0] == "Barbarian subclass Path of the Berserker chosen"
    assert "moved to" in request.grants[1] and len(request.grants) == 3
    other = advancement.LevelPicks(
        subclass=BERSERKER,
        relinquish=key(Skill.SURVIVAL, SKILLED),
        replacement=key(Skill.INSIGHT, SKILLED),
    )
    assert "cannot be changed now" in refused(
        table, story, method="rolled", roll=5, picks=other
    )
    done = gain(table, story, "rolled", roll=5)
    assert (done.roll, done.relinquish, done.grants) == (
        5,
        MOVE.relinquish,
        request.grants,
    )
    state = reloaded(table, sheet)[1]
    assert (Skill.NATURE, PRIMAL) in skills(state)
    assert pl.grant_failures(real_index(), state) == ()


# ---------------------------------------------------------------------------
# Legacy repair (AC2): a stored Barbarian 3 whose Primal Knowledge repeated
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("labelled", [True, False], ids=["labelled", "unlabelled"])
def test_legacy_repair_removes_the_repeat_and_makes_the_exchange(
    table: Table, srd_content: Seeder, labelled: bool
) -> None:
    """A sheet stored before Decision B: Primal Knowledge chose Athletics,
    a level 1 pick, and every list skill is held. Review names the repeat,
    offers it for removal and offers the exchange; one repair request removes
    the repeat and moves Nature, previewed (nothing written) and confirmed.
    Unlabelled Skilled picks (stored before choices were recorded) belong to
    the Human's only Skilled selection, so they may move too."""
    old = human_barbarian(labelled=labelled, primal=Skill.ATHLETICS)
    index = real_index()
    (failure,) = pl.grant_failures(index, old)
    assert "choose a different skill" in failure.detail
    story, sheet = in_story(table, srd_content, old)
    view = seam.read_sheet_view(table.factory, story)
    (finding,) = view.grant_findings
    assert finding.removable and finding.key == key(Skill.ATHLETICS, PRIMAL)
    skilled = SKILLED if labelled else SKILLED.model_copy(update={"choice_id": None})
    nature = next(
        e for e in view.grant_exchanges if e.key == key(Skill.NATURE, skilled)
    )
    insight = key(Skill.INSIGHT, skilled)
    assert insight in {r.key for r in nature.replacements}

    def request(confirm: bool, remove: tuple[str, ...]) -> RpgSheetRepairRequest:
        return RpgSheetRepairRequest(
            expected_sheet_revision=1,
            remove=list(remove),
            exchange=RpgExchangeRequestDTO(relinquish=nature.key, replacement=insight),
            confirm=confirm,
        )

    # The repeat must be named for removal: nothing is removed for the player.
    with pytest.raises(Exception) as caught:
        seam.run_sheet_repair(table.factory, story, request(True, ()))
    assert getattr(caught.value, "status_code", None) == 422
    preview = seam.run_sheet_repair(
        table.factory, story, request(False, (finding.key,))
    )
    assert preview.proposal is not None
    assert preview.proposal.grants == [
        "athletics proficiency from "
        "classes.barbarian.primal_knowledge/primal_knowledge removed",
        f"nature proficiency from {pl.where(skilled)} moved to "
        "classes.barbarian.primal_knowledge/primal_knowledge",
        f"insight proficiency from {pl.where(skilled)} chosen in its place",
    ]
    assert reloaded(table, sheet) == (1, old)
    done = seam.run_sheet_repair(table.factory, story, request(True, (finding.key,)))
    assert done.sheet_revision == 2 and done.grant_problems == []
    state = reloaded(table, sheet)[1]
    assert (Skill.NATURE, PRIMAL) in skills(state)
    assert (Skill.ATHLETICS, PRIMAL) not in skills(state)
    assert pl.grant_failures(index, state) == ()
    assert state.feats == old.feats


@pytest.mark.parametrize(
    "exchange",
    [
        (key(Skill.ARCANA, SAGE), key(Skill.INSIGHT, SAGE)),
        (key(Skill.INTIMIDATION, CORE), key(Skill.INSIGHT, CORE)),
    ],
    ids=["fixed-grant", "class-pick-with-nothing-new"],
)
def test_legacy_repair_refuses_a_move_not_offered(
    table: Table, srd_content: Seeder, exchange: tuple[str, str]
) -> None:
    """A fixed grant never moves, and the Barbarian's own pick has no
    untrained list skill to take: either is refused by name, nothing written."""
    old = human_barbarian(primal=Skill.ATHLETICS)
    story, sheet = in_story(table, srd_content, old)
    with pytest.raises(InvalidStateError) as caught, table.factory() as s, s.begin():
        rpg_sheet.repair(
            s,
            story,
            None,
            expected_revision=1,
            confirm=True,
            now=NOW,
            remove=(key(Skill.ATHLETICS, PRIMAL),),
            exchange=exchange,
        )
    assert "not one this sheet may move" in caught.value.failures[0].detail
    assert reloaded(table, sheet) == (1, old)


# ---------------------------------------------------------------------------
# The ordinary Elf Soldier Ranger, on a real database
# ---------------------------------------------------------------------------

#: Nature leaves the Ranger's level 1 choice for Primal Knowledge, and the
#: Ranger's choice takes Stealth.
RANGER_MOVE = (key(Skill.NATURE, RANGER_CORE), key(Skill.STEALTH, RANGER_CORE))


def test_an_elf_soldier_ranger_gains_barbarian_3_through_the_player_sheet_flow(
    table: Table, srd_content: Seeder
) -> None:
    """The Ranger's exchange end to end through the API seam: offered with
    the source named, previewed with nothing written, confirmed, reloaded.
    The moved and new skills keep the Ranger's source, Keen Senses and the
    Soldier's grants are untouched, the Rage counter is three with the spent
    use kept, the event names the picks, a retry is stale, and the check
    guard names Primal Knowledge's Rage clause before any die."""
    old = elf_soldier_ranger()
    story, sheet = in_story(table, srd_content, old)
    first = review(table, story)
    assert first.problems == () and first.grant_problems == ()
    view = seam.read_sheet_view(table.factory, story)
    (offer,) = [o for o in view.offers if o.class_record_key == BARBARIAN]
    assert offer.refusal is None and offer.primal_knowledge_options == []
    nature = next(
        e for e in offer.primal_knowledge_exchanges if e.key == RANGER_MOVE[0]
    )
    assert nature.label == "nature proficiency from classes.ranger/core_traits"
    assert {r.label for r in nature.replacements} == {
        f"{s} proficiency for classes.ranger/core_traits"
        for s in ("insight", "investigation", "stealth")
    }
    assert not any("soldier" in e.label for e in offer.primal_knowledge_exchanges)

    def request(confirm: bool) -> RpgSheetAdvanceRequest:
        return RpgSheetAdvanceRequest(
            expected_sheet_revision=1,
            class_record_key=BARBARIAN,
            method="fixed",
            confirm=confirm,
            subclass=BERSERKER,
            exchange=RpgExchangeRequestDTO(
                relinquish=RANGER_MOVE[0], replacement=RANGER_MOVE[1]
            ),
        )

    preview = seam.run_sheet_advance(table.factory, story, request(False))
    assert preview.level_gain is not None
    assert preview.level_gain.grants[1:] == [
        "nature proficiency from classes.ranger/core_traits moved to "
        "classes.barbarian.primal_knowledge/primal_knowledge",
        "stealth proficiency from classes.ranger/core_traits chosen in its place",
    ]
    assert reloaded(table, sheet) == (1, old) and events(table, story) == []

    done = seam.run_sheet_advance(table.factory, story, request(True))
    assert (done.level, done.sheet_revision, done.grant_problems) == (4, 2, [])
    revision, state = reloaded(table, sheet)
    assert revision == 2
    assert skills(state) == [
        *(
            (
                (Skill.STEALTH, RANGER_CORE)
                if (s, src) == (Skill.NATURE, RANGER_CORE)
                else (s, src)
            )
            for s, src in skills(old)
        ),
        (Skill.NATURE, PRIMAL),
    ]
    (barbarian,) = [c for c in state.classes or () if c.class_record_key == BARBARIAN]
    assert (barbarian.level, barbarian.subclass_record_key) == (3, BERSERKER)
    (rages,) = [c for c in state.usage_counters or () if c.entitlement_key == "rages"]
    assert (rages.maximum, rages.expended) == (3, 1)
    index = real_index()
    assert pl.grant_failures(index, state) == ()
    assert validation.validate_character(index, state) == ()
    after = seam.read_sheet_view(table.factory, story)
    assert (after.grant_problems, after.grant_choices, after.grant_exchanges) == (
        [],
        [],
        [],
    )
    ((kind, _, _, payload),) = events(table, story)
    assert kind == "advanced"
    assert payload["picks"] == {
        "subclass": BERSERKER,
        "relinquish": RANGER_MOVE[0],
        "replacement": RANGER_MOVE[1],
    }
    assert payload["recorded"] == list(preview.level_gain.grants)
    # Retried: stale, and nothing doubled.
    with pytest.raises(Exception) as caught:
        seam.run_sheet_advance(table.factory, story, request(True))
    assert getattr(caught.value, "status_code", None) == 409
    assert reloaded(table, sheet)[0] == 2 and len(events(table, story)) == 1
    with pytest.raises(AdjudicationRefusal) as refusal:
        checks.prepare(check_proposal(), srd_character(state))
    assert "classes.barbarian.primal_knowledge" in refusal.value.detail


def test_an_elf_soldier_ranger_legacy_repair_moves_keen_senses(
    table: Table, srd_content: Seeder
) -> None:
    """A stored Ranger 1 / Barbarian 3 whose Primal Knowledge repeated the
    Soldier's Athletics (a sheet stored before Decision B). Review names the
    repeat and offers the Ranger and Keen Senses moves; one repair removes
    the repeat and moves Keen Senses' Perception, Insight taking its place,
    previewed (nothing written), confirmed and reloaded; the same request
    again is stale."""
    index = real_index()
    gained = advancement.gained_state(
        index,
        elf_soldier_ranger(),
        BARBARIAN,
        FIXED,
        picks=advancement.LevelPicks(
            subclass=BERSERKER, relinquish=RANGER_MOVE[0], replacement=RANGER_MOVE[1]
        ),
    )
    # As stored before Decision B: the Ranger kept Nature, Primal Knowledge
    # took Athletics.
    old = _with_maximum(
        gained.model_copy(
            update={
                "skill_proficiencies": (
                    *(elf_soldier_ranger().skill_proficiencies or ()),
                    _skill(Skill.ATHLETICS, PRIMAL),
                )
            }
        )
    )
    (failure,) = pl.grant_failures(index, old)
    assert "choose a different skill" in failure.detail
    story, sheet = in_story(table, srd_content, old)
    view = seam.read_sheet_view(table.factory, story)
    (finding,) = view.grant_findings
    assert finding.key == key(Skill.ATHLETICS, PRIMAL) and finding.removable
    assert {e.key for e in view.grant_exchanges} == {
        *(key(s, RANGER_CORE) for s in RANGER_PICKS),
        key(Skill.PERCEPTION, KEEN),
    }
    move = (key(Skill.PERCEPTION, KEEN), key(Skill.INSIGHT, KEEN))

    def request(confirm: bool, revision: int = 1) -> RpgSheetRepairRequest:
        return RpgSheetRepairRequest(
            expected_sheet_revision=revision,
            remove=[finding.key],
            exchange=RpgExchangeRequestDTO(relinquish=move[0], replacement=move[1]),
            confirm=confirm,
        )

    preview = seam.run_sheet_repair(table.factory, story, request(False))
    assert preview.proposal is not None
    assert preview.proposal.grants == [
        "athletics proficiency from "
        "classes.barbarian.primal_knowledge/primal_knowledge removed",
        "perception proficiency from character_origins.elf/keen_senses moved to "
        "classes.barbarian.primal_knowledge/primal_knowledge",
        "insight proficiency from character_origins.elf/keen_senses chosen in its "
        "place",
    ]
    assert reloaded(table, sheet) == (1, old)
    done = seam.run_sheet_repair(table.factory, story, request(True))
    assert done.sheet_revision == 2 and done.grant_problems == []
    state = reloaded(table, sheet)[1]
    assert (Skill.PERCEPTION, PRIMAL) in skills(state)
    assert (Skill.INSIGHT, KEEN) in skills(state)
    assert (Skill.ATHLETICS, PRIMAL) not in skills(state)
    assert [(s, src) for s, src in skills(state) if src == RANGER_CORE] == [
        (s, RANGER_CORE) for s in RANGER_PICKS
    ]
    assert pl.grant_failures(index, state) == ()
    with pytest.raises(Exception) as caught:
        seam.run_sheet_repair(table.factory, story, request(True))
    assert getattr(caught.value, "status_code", None) == 409
    assert reloaded(table, sheet)[0] == 2
