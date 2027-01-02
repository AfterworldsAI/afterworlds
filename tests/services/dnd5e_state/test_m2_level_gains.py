"""CRD Issue 15d (#231) M2, P0-02: the lawful level gains of the martial
classes, levels 2-5, each with a boundary that changes the outcome.

The per-cell positive proof (every admitted level gains a valid sheet, with
its counters, Hit Point Die and slot table) is
``test_sheet_advancement.test_every_admitted_cell_gains_a_valid_sheet``; the
whole membership check is ``test_only_reviewed_class_levels_are_gained``.
Here: the choices a gain leaves for the sheet (level 4 feat, a further
Weapon Mastery kind, unchosen prepared spells) and the precise refusals that
remain (a Thief's Jumper on a binding not typing it, a multiclass caster's
slots), each with a
controlled removal of the rule that decides it. No inventory row closes here.
"""

from __future__ import annotations

import pytest

from afterworlds.ingestion.mechanical.representation import DieSize
from afterworlds.models.dnd5e_state import (
    ClassLevel,
    Dnd5eCharacterState,
    HitPointDicePool,
    RecordChoice,
)
from afterworlds.pipeline.rpg import (
    advancement,
    feat_legality,
    mastery_legality,
    proficiency_legality,
)
from afterworlds.pipeline.rpg.spatial_turn import JUMPER, jumper_typed
from afterworlds.services import rpg_sheet
from afterworlds.services.dnd5e_state import validation
from tests.pipeline.rpg.c28_species import family, without_at
from tests.services.dnd5e_state.builders import (
    complete_character,
    legal_character,
    real_index,
)
from tests.services.dnd5e_state.test_sheet_advancement import (
    FIXED,
    LEVEL_1,
    as_orc,
)

FIGHTER = "classes.fighter"
PALADIN = "classes.paladin"
ROGUE = "classes.rogue"
THIEF = "classes.rogue.thief"


def _sheet(
    class_key: str, level: int, die: DieSize, **kw: object
) -> Dnd5eCharacterState:
    state = complete_character(real_index(), class_key, level, hit_die=die, **kw)  # type: ignore[arg-type]
    return state.model_copy(
        update={
            "hit_point_gains": (LEVEL_1, *(FIXED,) * (level - 1)),
            "saving_throw_proficiencies": (),
        }
    )


def test_rogue_3_gains_thief_where_jumper_is_typed_and_is_held_where_not() -> None:
    """Thief is the one SRD Rogue subclass. Its Second-Story Work's Jumper
    is typed in the selected release as movement applies it (C28 onwards):
    the level is offered Thief and gained with it, a valid sheet. Negative:
    on the same binding with Jumper's typing removed (prose, as C27), the
    level is refused naming the hold, before any die, and offers nothing."""
    index = real_index()
    assert jumper_typed(index)
    rogue = _sheet(ROGUE, 2, DieSize.D8)
    assert advancement.gain_refusal(index, rogue, ROGUE) is None
    found = advancement.level_choices(index, rogue, ROGUE)
    assert found is not None and found.subclasses == (THIEF,)
    three = advancement.gained_state(
        index, rogue, ROGUE, FIXED, picks=advancement.LevelPicks(subclass=THIEF)
    )
    assert [
        (c.class_record_key, c.level, c.subclass_record_key)
        for c in three.classes or ()
    ] == [(ROGUE, 3, THIEF)]
    assert validation.validate_character(index, three) == ()

    prose = without_at(index, (JUMPER,), lambda f: family(f) == "ability_substitution")
    assert not jumper_typed(prose)
    refusal = advancement.gain_refusal(prose, rogue, ROGUE)
    assert refusal is not None
    assert "Thief brings Second-Story Work's Jumper" in refusal
    assert advancement.level_choices(prose, rogue, ROGUE) is None


def test_a_multiclass_casters_slots_refuse_its_caster_level_only() -> None:
    """A single class's slots are its table's; a multiclass caster's are the
    Multiclass Spellcaster table's, which this path does not record. A
    Paladin 1 / Fighter 1 is refused Paladin 2 naming the slots, and offered
    Fighter 2, whose level changes no slot (inapplicable pair)."""
    index = real_index()
    base = as_orc(_sheet(PALADIN, 1, DieSize.D10))
    state = base.model_copy(
        update={
            "classes": (
                *(base.classes or ()),
                ClassLevel(class_record_key=FIGHTER, level=1, hit_die=DieSize.D10),
            ),
            "level_history": (PALADIN, FIGHTER),
            "hit_point_gains": (LEVEL_1, FIXED),
            "hit_point_dice": (HitPointDicePool(die=DieSize.D10, total=2, expended=0),),
        }
    )
    refusal = advancement.gain_refusal(index, state, PALADIN)
    assert refusal == (
        "Level 2 in this class changes a multiclass character's spell slots, "
        "which this sheet cannot record yet."
    )
    assert advancement.gain_refusal(index, state, FIGHTER) is None


def test_paladin_prepared_spells_stay_unchosen(monkeypatch: pytest.MonkeyPatch) -> None:
    """Casting is M3 (OD-2): Paladin 2 grows prepared spells from 2 to 3 and
    the gain records none of them; the gained sheet validates and keeps its
    spell access as it was. Controlled removal: without the deferral the
    level is refused for the choice it would take."""
    index = real_index()
    paladin = _sheet(PALADIN, 1, DieSize.D10)
    assert advancement.gain_refusal(index, paladin, PALADIN) is None
    after = advancement.gained_state(index, paladin, PALADIN, FIXED)
    assert after.spell_access == paladin.spell_access
    assert validation.validate_character(index, after) == ()
    monkeypatch.setattr(advancement, "DEFERRED_KNOWN_COUNTS", frozenset())
    refusal = advancement.gain_refusal(index, paladin, PALADIN)
    assert refusal is not None and "prepared spells" in refusal


def test_fighter_4_leaves_a_mastery_kind_and_its_feat_for_the_sheet() -> None:
    """Fighter 4 grows Weapon Mastery from 3 to 4 kinds and gains an Ability
    Score Improvement. The gain records neither: the sheet offers one more
    kind and the feat, and the unmade feat blocks level 5 by name. Fighter 3
    (inapplicable pair) has neither open."""
    index = real_index()
    three = _sheet(FIGHTER, 3, DieSize.D10, subclass="classes.fighter.champion")
    assert advancement.gain_refusal(index, three, FIGHTER) is None
    four = advancement.gained_state(index, three, FIGHTER, FIXED)

    def remaining(state: Dnd5eCharacterState) -> int:
        return sum(
            c.remaining
            for c in mastery_legality.choices(index, state)
            if c.source == "Fighter Weapon Mastery"
        )

    # The builder records no kind yet: 3 to choose at Fighter 3, 4 at 4.
    assert (remaining(three), remaining(four)) == (3, 4)

    def asi(state: Dnd5eCharacterState) -> list[str]:
        return [
            str(c.source)
            for c in feat_legality.choices(index, state)
            if "ability_score_improvement" in str(c.source)
        ]

    assert asi(three) == []
    assert asi(four) == [
        "classes.fighter.ability_score_improvement/ability_score_improvement"
    ]
    blockers = rpg_sheet.advancement_blockers(
        index, four.model_copy(update={"experience_points": 6500})
    )
    assert len(blockers) == 1 and "ability_score_improvement" in blockers[0]


def test_what_a_gain_leaves_unrecorded_is_named_with_it() -> None:
    """A gained feature whose choice no field records yet is named in the
    gain's record, never recorded or executed: with Oath of Devotion picked
    at Paladin 3, its always-prepared spells (M3). Ranger 2's Deft Explorer
    languages are typed on the selected release (a grant choice made with
    the gain, ``test_class_languages``), so not named; with their typing
    removed (prose, as C27) they are. Paladin 2 (inapplicable pair) names
    neither."""
    index = real_index()
    ranger = _sheet("classes.ranger", 1, DieSize.D10)
    _, told = advancement.gained(index, ranger, "classes.ranger", FIXED)
    named = "Deft Explorer (Ranger 2): two languages of your choice is not recorded"
    assert named not in told
    prose = without_at(
        index,
        (("classes.ranger.deft_explorer", "languages"),),
        lambda f: family(f) == "language_grant",
    )
    _, told = advancement.gained(prose, ranger, "classes.ranger", FIXED)
    assert named in told
    two = _sheet(PALADIN, 1, DieSize.D10)
    _, told = advancement.gained(index, two, PALADIN, FIXED)
    assert not [t for t in told if "not recorded" in t]
    devotion = "classes.paladin.oath_of_devotion"
    three = _sheet(PALADIN, 2, DieSize.D10)
    _, told = advancement.gained(
        index, three, PALADIN, FIXED, picks=advancement.LevelPicks(subclass=devotion)
    )
    assert (
        "Oath of Devotion Spells (Paladin 3): always-prepared spells is not recorded"
        in told
    )


MARTIAL = ("barbarian", "fighter", "monk", "paladin", "ranger", "rogue")


@pytest.mark.parametrize("level", [2, 3, 4, 5])
@pytest.mark.parametrize("name", MARTIAL)
def test_a_higher_level_start_records_the_minimum_xp_and_no_false_choice(
    name: str, level: int
) -> None:
    """``character-creation.md``:839: a character started at level 2-5
    "begin[s] with the minimum amount of XP required to reach your starting
    level". Setup's check takes exactly that total (300, 900, 2,700, 6,500),
    refusing one XP fewer or more. The same start owes no Weapon Mastery or
    skill choice it has made already; one mastery kind removed is exactly one
    kind to choose, never more; an extra one is a fault."""
    index = real_index()
    table = advancement.thresholds(index)
    assert table is not None and table[:5] == (0, 300, 900, 2700, 6500)
    minimum = table[level - 1]
    state = legal_character(index, f"classes.{name}", level).model_copy(
        update={"experience_points": minimum}
    )
    assert feat_legality.starting_xp_failures(index, state) == ()
    for wrong in (minimum - 1, minimum + 1):
        (failure,) = feat_legality.starting_xp_failures(
            index, state.model_copy(update={"experience_points": wrong})
        )
        assert f"begins with {minimum} XP" in failure.detail
    assert mastery_legality.failures(index, state) == ()
    assert mastery_legality.choices(index, state) == ()
    assert proficiency_legality.grant_failures(index, state) == ()
    assert proficiency_legality.open_choices(index, state) == ()
    # Negative controls on the recorded mastery count.
    recorded = [c for c in state.choices or () if c.choice_id.endswith("mastery")]
    if name == "monk":  # no Weapon Mastery: none recorded or asked
        assert recorded == []
        return
    (picked,) = recorded
    column = [
        e.quantity
        for e in index.progression(f"classes.{name}")
        if e.level == level and e.entitlement_key == "weapon_mastery"
    ]
    if column:  # Barbarian and Fighter count by table column
        assert len(picked.selected) == column[0]

    def mastered(selected: tuple[object, ...]) -> Dnd5eCharacterState:
        return state.model_copy(
            update={
                "choices": tuple(
                    c.model_copy(update={"selected": selected}) if c is picked else c
                    for c in state.choices or ()
                )
            }
        )

    fewer = mastered(picked.selected[:-1])
    (left,) = mastery_legality.choices(index, fewer)
    assert left.remaining == 1
    spare = next(o for o in left.options if o.key != picked.selected[-1].record_key)
    more = mastered((*picked.selected, RecordChoice(record_key=spare.key)))
    assert mastery_legality.failures(index, more) != ()
