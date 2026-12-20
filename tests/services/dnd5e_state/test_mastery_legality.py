"""CRD Issue 15d (#231) M1 AC2: Weapon Mastery choices at creation,
advancement and repair, on the selected C25.

Before this, a Fighter 1 or Barbarian 1 recording no Weapon Mastery choice
was accepted at setup, and so was one recording a kind its rule does not
admit (a Barbarian's Longbow), too many kinds, or a choice under a Weapon
Mastery the character never gained: play then refused or silently used no
mastery. Each is now named, offered for repair, and refused at setup and
when a revision newly makes it.
"""

from __future__ import annotations

import dataclasses
import json
from collections.abc import Callable

import pytest

from afterworlds.api import rpg_sheet as seam
from afterworlds.api.dto import RpgSheetRepairRequest
from afterworlds.api.errors import ApiErrorResponse
from afterworlds.ingestion.mechanical.representation import (
    DieSize,
    WeaponCategory,
    WeaponMasteryChoiceFact,
)
from afterworlds.models.dnd5e_state import (
    ChoiceRecord,
    Dnd5eCharacterState,
    FeatSelection,
    GrantSource,
    RecordChoice,
    WeaponProficiencyGrant,
)
from afterworlds.pipeline.rpg import grants
from afterworlds.pipeline.rpg import mastery_legality as ml
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.services import rpg_setup
from afterworlds.services.dnd5e_state.authority import component_schema_id
from afterworlds.services.dnd5e_state.errors import FailureCode, InvalidStateError
from afterworlds.services.dnd5e_state.holdings import ItemInstance
from afterworlds.services.dnd5e_state.turn import TurnCharacter
from tests.pipeline.rpg.test_rage import selected_index
from tests.pipeline.rpg.test_weapon_attacks import (
    _creature,
    _dice,
    _proposal,
    _refused,
    _run,
)
from tests.rpg_characters import item, srd_character
from tests.services.dnd5e_state.builders import complete_character, legal_character
from tests.services.dnd5e_state.conftest import NOW, Table
from tests.services.dnd5e_state.test_sheet_repair import in_story, reloaded
from tests.services.dnd5e_state.test_sheet_revision import (
    LEVEL_1,
    candidate_problems,
    fighter,
    refused,
    revise,
    seeded,
    stored,
)

Seeder = Callable[..., None]
WEAPONS = "equipment.weapons."
LONGBOW, GREATAXE, HANDAXE, DAGGER = (
    f"{WEAPONS}{n}" for n in ("longbow", "greataxe", "handaxe", "dagger")
)
GREATSWORD = f"{WEAPONS}greatsword"
RAPIER, SHORTSWORD, CLUB = (f"{WEAPONS}{n}" for n in ("rapier", "shortsword", "club"))
FIGHTER_WM = GrantSource(
    record_key="classes.fighter.weapon_mastery", component_key="weapon_mastery"
)
BARBARIAN_WM = GrantSource(
    record_key="classes.barbarian.weapon_mastery", component_key="weapon_mastery"
)


def _index():  # type: ignore[no-untyped-def]
    return selected_index()


def _choice(source: GrantSource, *kinds: str, cls: str) -> ChoiceRecord:
    component = _index().component(source.record_key, source.component_key)
    assert component is not None
    return ChoiceRecord(
        choice_id=f"{cls}:weapon_mastery",
        source=source,
        schema_id=component_schema_id(component),
        selected=tuple(RecordChoice(record_key=k) for k in kinds),
    )


def _mastery(state: Dnd5eCharacterState, *records: ChoiceRecord) -> Dnd5eCharacterState:
    """*state* with its Weapon Mastery choices replaced by *records*."""
    others = tuple(
        c
        for c in state.choices or ()
        if not c.source.record_key.endswith(".weapon_mastery")
    )
    return state.model_copy(update={"choices": (*others, *records)})


def _rule(cls: str) -> WeaponMasteryChoiceFact:
    component = _index().component(f"{cls}.weapon_mastery", "weapon_mastery")
    assert component is not None
    (rule,) = [
        f.fact for f in component.facts if isinstance(f.fact, WeaponMasteryChoiceFact)
    ]
    return rule


def _codes(state: Dnd5eCharacterState) -> list[tuple[FailureCode, str]]:
    return [(f.code, f.path) for f in ml.failures(_index(), state)]


def _kinds(state: Dnd5eCharacterState, source: GrantSource) -> list[str]:
    return [
        s.record_key
        for c in state.choices or ()
        if c.source == source
        for s in c.selected
        if isinstance(s, RecordChoice)
    ]


# -- the SRD counts and kinds ---------------------------------------------


@pytest.mark.parametrize(
    ("cls", "level", "count"),
    [
        ("classes.fighter", 1, 3),
        ("classes.fighter", 4, 4),
        ("classes.fighter", 16, 6),
        ("classes.barbarian", 1, 2),
        ("classes.barbarian", 10, 4),
    ],
)
def test_an_unmade_choice_is_named_with_the_classes_count(
    cls: str, level: int, count: int
) -> None:
    """classes.md Weapon Mastery columns: Fighter 3/4/6, Barbarian 2/4. The
    legal builder makes it."""
    index = _index()
    legal = legal_character(index, cls, level)
    assert ml.failures(index, legal) == ()
    unmade = _mastery(legal)
    (failure,) = ml.failures(index, unmade)
    assert failure.code is FailureCode.MISSING_STATE
    assert f"choose {count} kinds" in failure.detail
    (offer,) = ml.choices(index, unmade)
    assert offer.remaining == count and len(offer.options) >= count


def test_a_class_without_weapon_mastery_is_not_asked() -> None:
    for cls in ("classes.wizard", "classes.monk", "classes.cleric"):
        state = legal_character(_index(), cls, 1)
        assert (ml.failures(_index(), state), ml.choices(_index(), state)) == ((), ())


def test_a_barbarian_cannot_take_a_ranged_kind_and_a_fighter_can() -> None:
    """Barbarian: "Simple or Martial Melee weapons"; Fighter: "Simple or
    Martial weapons" (classes.md:264, :4729)."""
    index = _index()
    barbarian = _mastery(
        legal_character(index, "classes.barbarian", 1),
        _choice(BARBARIAN_WM, GREATAXE, LONGBOW, cls="classes.barbarian"),
    )
    found = ml.failures(index, barbarian)
    assert (
        FailureCode.INCONSISTENT,
        f"choices[{BARBARIAN_WM.record_key}/weapon_mastery].{LONGBOW}",
    ) in [(f.code, f.path) for f in found]
    assert any(f.key.endswith(LONGBOW) for f in ml.findings(index, barbarian))
    fighter_ = _mastery(
        legal_character(index, "classes.fighter", 1),
        _choice(FIGHTER_WM, GREATAXE, LONGBOW, HANDAXE, cls="classes.fighter"),
    )
    assert ml.failures(index, fighter_) == ()
    assert grants.weapon_mastery(index, fighter_, LONGBOW, None) is True


@pytest.mark.parametrize(
    ("cls", "offered", "withheld"),
    [
        # classes.md:5570 Paladin: Simple and Martial weapons.
        ("classes.paladin", (DAGGER, GREATSWORD, LONGBOW), ()),
        # :6345 Ranger: Simple and Martial weapons.
        ("classes.ranger", (DAGGER, GREATSWORD, LONGBOW), ()),
        # :6974 Rogue: Simple, and Martial with Finesse or Light.
        ("classes.rogue", (DAGGER, RAPIER, SHORTSWORD), (GREATSWORD, LONGBOW)),
    ],
)
def test_a_proficiency_limited_mastery_is_asked_from_proficient_kinds(
    cls: str, offered: tuple[str, ...], withheld: tuple[str, ...]
) -> None:
    """Paladin, Ranger, Rogue: "two kinds of weapons ... with which you have
    proficiency". Asked like a Fighter's, offered exactly what play admits
    (the one predicate, ``grants.mastery_kind_refusal``, with the character)."""
    index = _index()
    legal = legal_character(index, cls, 1)
    assert ml.failures(index, legal) == () and ml.choices(index, legal) == ()
    (made,) = [c for c in legal.choices or () if c.choice_id == f"{cls}:weapon_mastery"]
    assert len(made.selected) == 2
    unmade = _mastery(legal)
    (failure,) = ml.failures(index, unmade)
    assert failure.code is FailureCode.MISSING_STATE
    assert "choose 2 kinds" in failure.detail
    (offer,) = ml.choices(index, unmade)
    keys = {o.key.rsplit(":", 1)[-1] for o in offer.options}
    assert offer.remaining == 2
    assert set(offered) <= keys and not set(withheld) & keys
    rule = _rule(cls)
    for kind in keys:
        assert grants.mastery_kind_refusal(index, rule, kind, unmade) is None


def test_a_rogues_recorded_kind_is_judged_by_proficiency() -> None:
    """Rogue (classes.md:6976): a recorded kind is judged; Greatsword (no
    proficiency) is named, Dagger is not, and the place it leaves is asked."""
    index = _index()
    rogue = legal_character(index, "classes.rogue", 1)
    source = GrantSource(
        record_key="classes.rogue.weapon_mastery", component_key="weapon_mastery"
    )
    bad = _mastery(rogue, _choice(source, DAGGER, GREATSWORD, cls="classes.rogue"))
    failure, short = ml.failures(index, bad)
    assert (
        failure.code is FailureCode.INCONSISTENT and "no proficiency" in failure.detail
    )
    assert failure.path.endswith(GREATSWORD)
    assert short.code is FailureCode.MISSING_STATE and "(1 chosen)" in short.detail


def test_too_many_kinds_and_a_choice_never_gained_are_named() -> None:
    index = _index()
    fighter_ = legal_character(index, "classes.fighter", 1)
    four = _mastery(
        fighter_,
        _choice(FIGHTER_WM, GREATAXE, HANDAXE, LONGBOW, DAGGER, cls="classes.fighter"),
    )
    assert [c for c, _ in _codes(four)] == [FailureCode.BOUND_EXCEEDED]
    wizard = legal_character(index, "classes.wizard", 1)
    invented = _mastery(wizard, _choice(FIGHTER_WM, GREATAXE, cls="classes.fighter"))
    (failure,) = ml.failures(index, invented)
    assert failure.code is FailureCode.INCONSISTENT and "not gained" in failure.detail
    after, changes = ml.edited(
        index, invented, (), tuple(f.key for f in ml.findings(index, invented))
    )
    assert ml.failures(index, after) == () and changes


# -- repair: remove, then choose; refusals --------------------------------


def test_the_repair_removes_a_bad_kind_and_chooses_in_one_request() -> None:
    index = _index()
    state = _mastery(
        legal_character(index, "classes.barbarian", 1),
        _choice(BARBARIAN_WM, GREATAXE, LONGBOW, cls="classes.barbarian"),
    )
    remove = tuple(f.key for f in ml.findings(index, state))
    pick = f"{ml.PREFIX}{BARBARIAN_WM.record_key}:weapon_mastery:{HANDAXE}"
    # A kind the rule refuses takes no place in the count: the pick alone is
    # allowed and leaves the Longbow named.
    alone, _ = ml.edited(index, state, (pick,), ())
    assert [f.path.rsplit(".", 1)[-1] for f in ml.failures(index, alone)] == ["longbow"]
    after, changes = ml.edited(index, state, (pick,), remove)
    assert _kinds(after, BARBARIAN_WM) == [GREATAXE, HANDAXE]
    assert ml.failures(index, after) == ()
    assert len(changes) == 2


def test_the_repair_refuses_picks_past_the_count_and_unoffered_kinds() -> None:
    index = _index()
    unmade = _mastery(legal_character(index, "classes.barbarian", 1))
    keys = [o.key for c in ml.choices(index, unmade) for o in c.options]
    with pytest.raises(InvalidStateError):
        ml.edited(index, unmade, tuple(keys[:3]), ())
    with pytest.raises(InvalidStateError):
        ml.edited(
            index,
            unmade,
            (f"{ml.PREFIX}{BARBARIAN_WM.record_key}:weapon_mastery:{LONGBOW}",),
            (),
        )
    partial, _ = ml.edited(index, unmade, tuple(keys[:1]), ())
    assert ml.revision_failures(index, unmade, partial) == ()  # one of two: still short
    (left,) = ml.choices(index, partial)
    assert left.remaining == 1


# -- setup, the revision gate, review and repair in the database -----------


def test_setup_names_each_fault_and_accepts_the_legal_build(
    table: Table, srd_content: Seeder
) -> None:
    seeded(table, srd_content)
    legal = fighter((LEVEL_1,), 11)
    assert candidate_problems(table, legal) == []
    # Unmade: a proposal cannot state the choice's schema, so it is a note
    # for the Sojourner, made on the sheet after setup, not a refusal.
    with table.factory() as s:
        _, unmade, notes = rpg_setup._judge(
            s, table.package, _mastery(legal).model_dump(mode="json"), [], now=NOW
        )
    assert unmade == []
    assert [n for n in notes if "Weapon Mastery" in n] == [
        f"{FIGHTER_WM.record_key}/weapon_mastery: choose 3 kinds of weapon for "
        "Weapon Mastery (0 chosen); the Sojourner chooses them on the character "
        "sheet after setup"
    ]
    four = _mastery(
        legal,
        _choice(FIGHTER_WM, GREATAXE, HANDAXE, LONGBOW, DAGGER, cls="classes.fighter"),
    )
    assert [p.split(" at ")[0] for p in candidate_problems(table, four)] == [
        "bound_exceeded"
    ]
    barbarian_bow = _mastery(
        legal_character(_index(), "classes.barbarian", 1, hit_die=DieSize.D12),
        _choice(BARBARIAN_WM, GREATAXE, LONGBOW, cls="classes.barbarian"),
    )
    assert any(
        p.startswith("inconsistent at choices[") and LONGBOW in p
        for p in candidate_problems(table, barbarian_bow)
    )


def test_a_revision_may_not_add_a_mastery_fault_but_a_stored_one_stays(
    table: Table, srd_content: Seeder
) -> None:
    legal = fighter((LEVEL_1,), 11)
    sheet = stored(table, srd_content, legal)
    bad = _mastery(
        legal,
        _choice(
            FIGHTER_WM,
            GREATAXE,
            HANDAXE,
            "equipment.weapons.no_such",
            cls="classes.fighter",
        ),
    )
    caught = refused(table, sheet, bad)
    # The unknown kind, and the place it leaves short.
    assert {f.code for f in caught.failures} == {
        FailureCode.INCONSISTENT,
        FailureCode.MISSING_STATE,
    }
    assert reloaded(table, sheet)[1] == legal
    old = stored(table, srd_content, _mastery(legal))
    revise(table, old, _mastery(legal).model_copy(update={"heroic_inspiration": True}))


def test_a_stored_sheet_without_the_choice_is_repaired_through_the_sheet(
    table: Table, srd_content: Seeder
) -> None:
    legal = legal_character(_index(), "classes.fighter", 1, hit_die=DieSize.D10)
    hit_points = legal.hit_points
    assert hit_points is not None
    legal = legal.model_copy(
        update={
            "hit_point_gains": (LEVEL_1,),
            "hit_points": hit_points.model_copy(update={"current": 11, "maximum": 11}),
        }
    )
    story, sheet = in_story(table, srd_content, _mastery(legal))
    view = seam.read_sheet_view(table.factory, story)
    (offer,) = [c for c in view.grant_choices if c.kind == "weapon mastery kind"]
    assert offer.remaining == 3
    assert any(p.code == "missing_state" for p in view.grant_problems)
    picks = [o.key for o in offer.options][:3]
    body = RpgSheetRepairRequest(expected_sheet_revision=1, choose=picks, confirm=False)
    preview = seam.run_sheet_repair(table.factory, story, body)
    assert preview.sheet_revision == 1
    assert reloaded(table, sheet)[0] == 1
    done = seam.run_sheet_repair(
        table.factory, story, body.model_copy(update={"confirm": True})
    )
    assert (done.sheet_revision, done.grant_problems) == (2, [])
    _, after = reloaded(table, sheet)
    assert _kinds(after, FIGHTER_WM) == [k.rsplit(":", 1)[-1] for k in picks]
    assert ml.failures(_index(), after) == ()


def test_the_sheet_removes_an_invented_kind(table: Table, srd_content: Seeder) -> None:
    legal = legal_character(_index(), "classes.barbarian", 1, hit_die=DieSize.D12)
    hit_points = legal.hit_points
    assert hit_points is not None
    bad = _mastery(
        legal.model_copy(
            update={
                "hit_point_gains": (LEVEL_1,),
                "hit_points": hit_points.model_copy(
                    update={"current": 13, "maximum": 13}
                ),
            }
        ),
        _choice(BARBARIAN_WM, GREATAXE, LONGBOW, cls="classes.barbarian"),
    )
    story, sheet = in_story(table, srd_content, bad)
    view = seam.read_sheet_view(table.factory, story)
    (finding,) = [f for f in view.grant_findings if f.key.startswith(ml.PREFIX)]
    (offer,) = [c for c in view.grant_choices if c.kind == "weapon mastery kind"]
    pick = next(o.key for o in offer.options if o.key.endswith(HANDAXE))
    body = RpgSheetRepairRequest(
        expected_sheet_revision=1, choose=[pick], remove=[finding.key], confirm=True
    )
    done = seam.run_sheet_repair(table.factory, story, body)
    assert done.sheet_revision == 2
    _, after = reloaded(table, sheet)
    assert _kinds(after, BARBARIAN_WM) == [GREATAXE, HANDAXE]


# -- Paladin, Ranger, Rogue: from the sheet to the attack -------------------
#
# Before: ``grants.mastery_kind_refusal`` refused every kind of a rule
# naming no category, so any recorded Paladin, Ranger or Rogue choice
# refused every weapon attack, and the sheet withheld the choice.

ROGUE_WM = GrantSource(
    record_key="classes.rogue.weapon_mastery", component_key="weapon_mastery"
)


#: Slow: the target's Speed is reduced by 10 feet (classes.md "Slow").
SLOWED = {"mastery": "slow", "result": "applied", "speed_reduction_ft": 10}


def _wielding(state: Dnd5eCharacterState, weapon: ItemInstance) -> TurnCharacter:
    return srd_character(state, items=(weapon,), index=_index())


def _club() -> ItemInstance:
    return dataclasses.replace(item(CLUB), equipped=True)


def _slow(state: Dnd5eCharacterState) -> object:
    """A hit with a Club selecting its Slow mastery (classes.md "Slow"),
    which the player opts into, on a Wolf."""
    club, wolf = _club(), _creature(hp=40)
    record = _run(
        _wielding(state, club),
        wolf,
        _proposal(wolf, club, mastery=True),
        _dice((15,), (3,)),
    )
    return json.loads(record.modifiers_json).get("mastery")


def _plain_hit(state: Dnd5eCharacterState) -> object:
    """The same hit, selecting no mastery: it lands and uses none."""
    club, wolf = _club(), _creature(hp=40)
    record = _run(
        _wielding(state, club), wolf, _proposal(wolf, club), _dice((15,), (3,))
    )
    assert record.outcome == "success"
    return json.loads(record.modifiers_json).get("mastery")


@pytest.mark.parametrize("cls", ["classes.rogue", "classes.paladin", "classes.ranger"])
def test_a_chosen_proficient_kind_applies_its_mastery_in_an_attack(cls: str) -> None:
    """The kinds the sheet offers are the kinds play admits: a Club chosen
    applies Slow, and a hit not selecting it uses none. The same character
    choosing other kinds cannot select Slow (refused before any die) and
    still hits with the Club (counterpart control)."""
    index = _index()
    source = GrantSource(
        record_key=f"{cls}.weapon_mastery", component_key="weapon_mastery"
    )
    with_club = _mastery(
        legal_character(index, cls, 1), _choice(source, CLUB, DAGGER, cls=cls)
    )
    assert ml.failures(index, with_club) == ()
    assert grants.weapon_mastery(index, with_club, CLUB, None) is True
    assert _slow(with_club) == SLOWED
    assert _plain_hit(with_club) is None
    without = _mastery(with_club, _choice(source, DAGGER, SHORTSWORD, cls=cls))
    assert ml.failures(index, without) == ()
    assert grants.weapon_mastery(index, without, CLUB, None) is False
    club, wolf = _club(), _creature(hp=40)
    _refused(
        RefusalKind.INVALID_SELECTION,
        _wielding(without, club),
        wolf,
        _proposal(wolf, club, mastery=True),
    )
    assert _plain_hit(without) is None


def test_a_fighters_choice_is_unchanged_control() -> None:
    fighter_ = _mastery(
        legal_character(_index(), "classes.fighter", 1),
        _choice(FIGHTER_WM, CLUB, GREATAXE, LONGBOW, cls="classes.fighter"),
    )
    assert _slow(fighter_) == SLOWED


def test_a_kind_without_proficiency_refuses_before_any_die() -> None:
    """Rogue Greatsword (Martial, Heavy, Two-Handed: no Rogue proficiency):
    named and removable on the sheet; play refuses rather than ignoring
    it; once repaired the attack applies the mastery chosen."""
    index = _index()
    bad = _mastery(
        legal_character(index, "classes.rogue", 1),
        _choice(ROGUE_WM, DAGGER, GREATSWORD, cls="classes.rogue"),
    )
    club, wolf = _club(), _creature(hp=40)
    refusal = _refused(
        RefusalKind.INVALID_SELECTION, _wielding(bad, club), wolf, _proposal(wolf, club)
    )
    assert "no proficiency" in refusal.detail and GREATSWORD in refusal.detail
    (finding,) = ml.findings(index, bad)
    pick = f"{ml.PREFIX}{ROGUE_WM.record_key}:weapon_mastery:{CLUB}"
    after, _ = ml.edited(index, bad, (pick,), (finding.key,))
    assert ml.failures(index, after) == ()
    assert _slow(after) == SLOWED


def test_an_erased_proficiency_grant_unseats_its_kind() -> None:
    """The Simple weapon grant the Club rests on is removed: the kind is no
    longer admitted, named on the sheet and refused in play, not silently
    ignored."""
    index = _index()
    legal = _mastery(
        legal_character(index, "classes.rogue", 1),
        _choice(ROGUE_WM, CLUB, DAGGER, cls="classes.rogue"),
    )
    erased = legal.model_copy(
        update={
            "weapon_proficiencies": tuple(
                g
                for g in legal.weapon_proficiencies or ()
                if g.category is not WeaponCategory.SIMPLE
            )
        }
    )
    assert len(erased.weapon_proficiencies or ()) < len(
        legal.weapon_proficiencies or ()
    )
    paths = [f.path for f in ml.failures(index, erased)]
    assert all(any(p.endswith(f"].{k}") for p in paths) for k in (CLUB, DAGGER))
    with pytest.raises(AdjudicationRefusal) as caught:
        grants.weapon_mastery(index, erased, CLUB, None)
    assert caught.value.kind is RefusalKind.INVALID_SELECTION


MARTIAL_FROM_ROGUE = WeaponProficiencyGrant(
    category=WeaponCategory.MARTIAL,
    source=GrantSource(record_key="classes.rogue", component_key="core_traits"),
)


def _wrong_martial(state: Dnd5eCharacterState) -> Dnd5eCharacterState:
    """*state* recording Martial weapons from the Rogue's core traits (the
    class grants only Finesse or Light Martial ones) and Dagger and
    Greatsword for Weapon Mastery."""
    return _mastery(
        state.model_copy(
            update={
                "weapon_proficiencies": (
                    *(state.weapon_proficiencies or ()),
                    MARTIAL_FROM_ROGUE,
                )
            }
        ),
        _choice(ROGUE_WM, DAGGER, GREATSWORD, cls="classes.rogue"),
    )


def test_a_wrongly_recorded_proficiency_is_not_offered_nor_named_twice() -> None:
    """Proficiency legality names the invented grant; mastery does not name
    the Greatsword again, but offers its removal and its place, never a
    Martial kind resting on that grant; play refuses."""
    index = _index()
    wrong = _wrong_martial(legal_character(index, "classes.rogue", 1))
    assert not [f for f in ml.failures(index, wrong) if GREATSWORD in f.path]
    assert [f.key for f in ml.findings(index, wrong)] == [
        f"{ml.PREFIX}{ROGUE_WM.record_key}:weapon_mastery:{GREATSWORD}"
    ]
    (offer,) = ml.choices(index, wrong)
    assert offer.remaining == 1
    assert not [o for o in offer.options if o.key.endswith((GREATSWORD, LONGBOW))]
    assert [o for o in offer.options if o.key.endswith(CLUB)]
    with pytest.raises(AdjudicationRefusal):
        grants.weapon_mastery(index, wrong, GREATSWORD, None)


def test_the_sheet_repairs_the_grant_and_the_kind_resting_on_it(
    table: Table, srd_content: Seeder
) -> None:
    """Through the sheet: the invented grant and the Greatsword removed, a
    Club chosen in their place, in one request; the reloaded sheet attacks
    with Slow. Removing only the grant would newly make the Greatsword
    wrong, and is refused with nothing written."""
    rogue = legal_character(_index(), "classes.rogue", 1, hit_die=DieSize.D8)
    hit_points = rogue.hit_points
    assert hit_points is not None
    state = _wrong_martial(
        rogue.model_copy(
            update={
                "hit_point_gains": (LEVEL_1,),
                "hit_points": hit_points.model_copy(
                    update={"current": 9, "maximum": 9}
                ),
            }
        )
    )
    story, sheet = in_story(table, srd_content, state)
    view = seam.read_sheet_view(table.factory, story)
    grant, kind = (f.key for f in view.grant_findings)
    assert grant.startswith("weapon_proficiencies:") and kind.endswith(GREATSWORD)
    (offer,) = [c for c in view.grant_choices if c.kind == "weapon mastery kind"]
    (pick,) = [o.key for o in offer.options if o.key.endswith(CLUB)]
    with pytest.raises(ApiErrorResponse):
        seam.run_sheet_repair(
            table.factory,
            story,
            RpgSheetRepairRequest(
                expected_sheet_revision=1, remove=[grant], confirm=True
            ),
        )
    assert reloaded(table, sheet)[0] == 1
    done = seam.run_sheet_repair(
        table.factory,
        story,
        RpgSheetRepairRequest(
            expected_sheet_revision=1,
            remove=[grant, kind],
            choose=[pick],
            confirm=True,
        ),
    )
    assert (done.sheet_revision, done.grant_problems) == (2, [])
    _, after = reloaded(table, sheet)
    assert MARTIAL_FROM_ROGUE not in (after.weapon_proficiencies or ())
    assert sorted(_kinds(after, ROGUE_WM)) == sorted([CLUB, DAGGER])
    assert _slow(after) == SLOWED


def test_a_choice_under_another_schema_is_named_and_chosen_again() -> None:
    """Play refuses a stale choice; the sheet names its kinds, removes them
    and records the new choice under the current schema."""
    index = _index()
    current = _choice(ROGUE_WM, CLUB, DAGGER, cls="classes.rogue")
    stale = _mastery(
        legal_character(index, "classes.rogue", 1),
        current.model_copy(update={"schema_id": "0" * 64}),
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        grants.weapon_mastery(index, stale, CLUB, None)
    assert "another schema" in caught.value.detail
    remove = tuple(f.key for f in ml.findings(index, stale))
    assert len(remove) == 2
    picks = tuple(
        f"{ml.PREFIX}{ROGUE_WM.record_key}:weapon_mastery:{k}" for k in (CLUB, DAGGER)
    )
    after, _ = ml.edited(index, stale, picks, remove)
    (made,) = [c for c in after.choices or () if c.source == ROGUE_WM]
    assert made == current
    assert _slow(after) == SLOWED
    # A pick while a stale kind stays goes on a current record, never the
    # stale one; the stale kind stays named.
    (offer,) = ml.choices(index, stale)
    assert offer.remaining == 2
    sword = f"{ml.PREFIX}{ROGUE_WM.record_key}:weapon_mastery:{SHORTSWORD}"
    partial, _ = ml.edited(index, stale, (sword,), ())
    fresh = [c for c in partial.choices or () if c.schema_id == current.schema_id]
    assert [s.record_key for c in fresh for s in c.selected] == [SHORTSWORD]
    assert tuple(f.key for f in ml.findings(index, partial)) == remove
    with pytest.raises(AdjudicationRefusal):  # the stale record still refuses
        grants.weapon_mastery(index, partial, SHORTSWORD, None)


def test_missing_evidence_is_missing_authority_not_a_verdict() -> None:
    """No character to judge proficiency by, or a rule typing neither a
    category nor proficiency: missing authority (advancement's no-state
    call fails closed), never an admitted kind."""
    index = _index()
    rule = _rule("classes.rogue")
    refusal = grants.mastery_kind_refusal(index, rule, DAGGER)
    assert refusal is not None and refusal.kind is RefusalKind.MISSING_AUTHORITY
    untyped = dataclasses.replace(rule, requires_weapon_proficiency=False)
    rogue = legal_character(index, "classes.rogue", 1)
    refusal = grants.mastery_kind_refusal(index, untyped, DAGGER, rogue)
    assert refusal is not None and refusal.kind is RefusalKind.MISSING_AUTHORITY
    not_weapon = grants.mastery_kind_refusal(index, rule, "classes.rogue", rogue)
    assert not_weapon is not None and not_weapon.kind is RefusalKind.INVALID_SELECTION


def test_a_stored_rogue_chooses_on_the_sheet_and_attacks_with_it(
    table: Table, srd_content: Seeder
) -> None:
    """A stored Rogue sheet without the choice (the peer withheld it): the
    view asks, preview writes nothing, confirm and reload record it, and
    the reloaded sheet's attack applies the mastery chosen."""
    legal = legal_character(_index(), "classes.rogue", 1, hit_die=DieSize.D8)
    hit_points = legal.hit_points
    assert hit_points is not None
    legal = legal.model_copy(
        update={
            "hit_point_gains": (LEVEL_1,),
            "hit_points": hit_points.model_copy(update={"current": 9, "maximum": 9}),
        }
    )
    story, sheet = in_story(table, srd_content, _mastery(legal))
    view = seam.read_sheet_view(table.factory, story)
    (offer,) = [c for c in view.grant_choices if c.kind == "weapon mastery kind"]
    assert offer.remaining == 2
    keys = [o.key for o in offer.options]
    assert not [k for k in keys if k.endswith(GREATSWORD)]
    picks = [k for k in keys if k.endswith((CLUB, RAPIER))]
    body = RpgSheetRepairRequest(expected_sheet_revision=1, choose=picks, confirm=False)
    assert seam.run_sheet_repair(table.factory, story, body).sheet_revision == 1
    assert reloaded(table, sheet)[0] == 1
    done = seam.run_sheet_repair(
        table.factory, story, body.model_copy(update={"confirm": True})
    )
    assert (done.sheet_revision, done.grant_problems) == (2, [])
    _, after = reloaded(table, sheet)
    assert sorted(_kinds(after, ROGUE_WM)) == sorted([CLUB, RAPIER])
    assert _slow(after) == SLOWED


# -- a Fighting Style feat from a feature not gained -----------------------

STYLE = GrantSource(
    record_key="classes.fighter.fighting_style", component_key="fighting_style"
)
ADDITIONAL = GrantSource(
    record_key="classes.fighter.champion.additional_fighting_style",
    component_key="additional_fighting_style",
)
CHAMPION = "classes.fighter.champion"


def _feat(
    state: Dnd5eCharacterState, feat: str, source: GrantSource
) -> Dnd5eCharacterState:
    return state.model_copy(
        update={
            "feats": (
                *(state.feats or ()),
                FeatSelection(feat_record_key=feat, source=source),
            )
        }
    )


def test_a_fighting_style_feat_without_the_feature_is_named_and_removable() -> None:
    index = _index()
    wizard = _feat(legal_character(index, "classes.wizard", 1), "feats.archery", STYLE)
    (failure,) = ml.failures(index, wizard)
    assert (failure.code, failure.path) == (
        FailureCode.INCONSISTENT,
        "feats[feats.archery]",
    )
    (finding,) = ml.findings(index, wizard)
    after, changes = ml.edited(index, wizard, (), (finding.key,))
    assert [f.feat_record_key for f in after.feats or ()] == ["feats.magic_initiate"]
    assert ml.failures(index, after) == () and changes


@pytest.mark.parametrize(
    ("level", "named"),
    [(6, True), (7, False)],
    ids=["champion-6", "champion-7"],
)
def test_additional_fighting_style_counts_from_its_own_level(
    level: int, named: bool
) -> None:
    """classes.md:4801: Champion's Additional Fighting Style at Fighter 7."""
    index = _index()
    state = _feat(
        legal_character(index, "classes.fighter", level, subclass=CHAMPION),
        "feats.defense",
        ADDITIONAL,
    )
    assert bool(ml.failures(index, state)) is named


def test_the_sheet_removes_a_fighting_style_feat_never_gained(
    table: Table, srd_content: Seeder
) -> None:
    wizard = legal_character(_index(), "classes.wizard", 1)
    hit_points = wizard.hit_points
    assert hit_points is not None
    state = _feat(
        wizard.model_copy(
            update={
                "hit_point_gains": (LEVEL_1,),
                "hit_points": hit_points.model_copy(
                    update={"current": 7, "maximum": 7}
                ),
            }
        ),
        "feats.archery",
        STYLE,
    )
    story, sheet = in_story(table, srd_content, state)
    view = seam.read_sheet_view(table.factory, story)
    (finding,) = [f for f in view.grant_findings if f.key.startswith(ml.FEAT_PREFIX)]
    assert any(p.path == "feats[feats.archery]" for p in view.grant_problems)
    body = RpgSheetRepairRequest(
        expected_sheet_revision=1, remove=[finding.key], confirm=True
    )
    done = seam.run_sheet_repair(table.factory, story, body)
    assert done.sheet_revision == 2
    assert not [p for p in done.grant_problems if p.path.startswith("feats")]
    _, after = reloaded(table, sheet)
    assert [f.feat_record_key for f in after.feats or ()] == ["feats.magic_initiate"]


def test_a_gained_fighting_style_feat_is_kept_unjudged() -> None:
    """Which feats a gained Fighting Style admits is untyped on C25: a
    Defense feat, or even an Origin feat, there is not judged here."""
    index = _index()
    fighter_ = legal_character(index, "classes.fighter", 1)
    for feat in ("feats.defense", "feats.alert"):
        assert ml.failures(index, _feat(fighter_, feat, STYLE)) == ()


def test_the_choice_the_builder_makes_is_a_level_one_choice() -> None:
    """The fixture's choice has the shape advancement writes (choice id,
    component, schema), so legal sheets and gained ones agree."""
    state = complete_character(_index(), "classes.fighter", 1)
    from tests.services.dnd5e_state.builders import with_mastery

    (made,) = [
        c for c in with_mastery(_index(), state).choices or () if c.source == FIGHTER_WM
    ]
    assert made.choice_id == "classes.fighter:weapon_mastery"
    kinds = [s.record_key for s in made.selected if isinstance(s, RecordChoice)]
    assert made == _choice(FIGHTER_WM, *kinds, cls="classes.fighter")
