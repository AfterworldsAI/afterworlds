"""CRD Issue 15d AC2: Hit Point Dice, creature type, subclass gain level and
the Multiclassing prerequisite, at setup, on revision and level gain, and in
the player's repair (``sheet_legality.derived_*``,
``advancement.eligibility_*``). Before these checks every case below was
accepted at setup with no failure (``review-15d-m1/m1-ac2/README.md``)."""

from __future__ import annotations

import dataclasses
from collections.abc import Callable
from uuid import uuid4

import pytest

from afterworlds.api import rpg_sheet as seam
from afterworlds.api.dto import RpgSheetRepairRequest
from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    CreatureTypeFact,
    CreatureTypeKind,
    DieSize,
    ProgressionEntryFact,
    Skill,
)
from afterworlds.models.dnd5e_state import (
    ClassLevel,
    Dnd5eAbilityScores,
    Dnd5eCharacterState,
    HitPointDicePool,
    HitPointGain,
    HitPoints,
    OriginSelection,
)
from afterworlds.models.dnd5e_vocabulary import CreatureType
from afterworlds.pipeline.rpg import (
    advancement,
    checks,
    fiend,
    rerolls,
    sheet_legality,
)
from afterworlds.pipeline.rpg import champion as champion_rules
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.services import rpg_sheet
from afterworlds.services.dnd5e_state import service as character_service
from afterworlds.services.dnd5e_state import validation
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.errors import FailureCode, InvalidStateError
from afterworlds.services.dnd5e_state.store import StoredCharacter
from afterworlds.services.dnd5e_state.turn import TurnCharacter
from tests.pipeline.rpg.test_rage import _with_facts, selected_index
from tests.services.dnd5e_state.builders import (
    counters_for,
    legal_character,
    real_index,
    with_legal_grants,
)
from tests.services.dnd5e_state.conftest import NOW, Table
from tests.services.dnd5e_state.test_sheet_advancement import advance, as_orc, with_xp
from tests.services.dnd5e_state.test_sheet_repair import (
    in_story,
    reloaded,
    repair,
    request,
    review,
)
from tests.services.dnd5e_state.test_sheet_revision import (
    FIGHTER,
    LEVEL_1,
    candidate_problems,
    fighter,
    refused,
    seeded,
    stored,
)

Seeder = Callable[..., None]
BARBARIAN = "classes.barbarian"
CHAMPION = "classes.fighter.champion"
D10, D12 = DieSize.D10, DieSize.D12


def _legal() -> Dnd5eCharacterState:
    """A legal Fighter 1 (maximum 11, one d10)."""
    return fighter((LEVEL_1,), 11)


def _champion(state: Dnd5eCharacterState) -> Dnd5eCharacterState:
    (c,) = state.classes or ()
    return state.model_copy(
        update={"classes": (c.model_copy(update={"subclass_record_key": CHAMPION}),)}
    )


def _fighter_barbarian(strength: int) -> Dnd5eCharacterState:
    """A Fighter 1 / Barbarian 1 (Dexterity 15) with its cohort and maximum."""
    index = real_index()
    base = legal_character(index, FIGHTER, 1, hit_die=D10).model_copy(
        update={
            "classes": (
                ClassLevel(class_record_key=FIGHTER, level=1, hit_die=D10),
                ClassLevel(class_record_key=BARBARIAN, level=1, hit_die=D12),
            ),
            "level_history": (FIGHTER, BARBARIAN),
            "experience_points": 300,  # a new level 2 character's (#231 AC2)
            "hit_point_gains": (LEVEL_1, HitPointGain(method="fixed")),
            "hit_point_dice": (
                HitPointDicePool(die=D10, total=1, expended=0),
                HitPointDicePool(die=D12, total=1, expended=0),
            ),
            "usage_counters": counters_for(index, FIGHTER, 1)
            + counters_for(index, BARBARIAN, 1),
            "ability_scores": Dnd5eAbilityScores(
                strength=strength,
                dexterity=15,
                constitution=13,
                intelligence=10,
                wisdom=12,
                charisma=10,
            ),
        }
    )
    state = with_legal_grants(index, base)
    maximum, why = sheet_legality.stated_maximum(index, state)
    assert maximum is not None, why
    return state.model_copy(
        update={"hit_points": HitPoints(current=maximum, maximum=maximum, temporary=0)}
    )


def test_every_class_gains_its_subclass_at_level_3() -> None:
    """``classes.md`` prints "Level 3: <Class> Subclass" for all twelve
    classes (lines 276 to 10186); the bound progression states the same."""
    index = real_index()
    classes = sorted(
        k for k in index.records if k.startswith("classes.") and k.count(".") == 1
    )
    assert len(classes) == 12
    assert {k: advancement._subclass_level(index, k) for k in classes} == dict.fromkeys(
        classes, 3
    )


def _subclass_entry_moved(level: int | None) -> AuthorityIndex:
    """The selected release with the Fighter's subclass entry at *level*
    (``None``: removed), in memory: what an applied override's effective
    view would state."""
    index = selected_index()
    entitlement = f"{FIGHTER}.fighter_subclass"
    record = index.record(FIGHTER)
    assert record is not None
    (component,) = (
        c
        for c in record.components
        if any(
            isinstance(f.fact, ProgressionEntryFact)
            and f.fact.entitlement_key == entitlement
            for f in c.facts
        )
    )
    facts = tuple(
        (
            f.fact
            if not (
                isinstance(f.fact, ProgressionEntryFact)
                and f.fact.entitlement_key == entitlement
            )
            else dataclasses.replace(f.fact, level=level)
        )
        for f in component.facts
        if level is not None
        or not (
            isinstance(f.fact, ProgressionEntryFact)
            and f.fact.entitlement_key == entitlement
        )
    )
    return _with_facts({(FIGHTER, component.semantic_key): facts}, index)


def test_the_subclass_level_is_the_effective_one() -> None:
    """An authority that moves the subclass entry moves the judgment with
    it; one that removes it leaves the recorded subclass unjudgeable."""
    champion3 = _champion(legal_character(real_index(), FIGHTER, 3, hit_die=D10))
    path = "classes[classes.fighter].subclass_record_key"
    assert advancement.eligibility_failures(real_index(), champion3) == ()
    moved = _subclass_entry_moved(4)
    assert [
        (f.code, f.path) for f in advancement.eligibility_failures(moved, champion3)
    ] == [(FailureCode.INCONSISTENT, path)]
    removed = _subclass_entry_moved(None)
    assert [
        (f.code, f.path) for f in advancement.eligibility_failures(removed, champion3)
    ] == [(FailureCode.MISSING_AUTHORITY, path)]


def test_the_creature_type_is_the_effective_species_type() -> None:
    legal = _legal()
    assert sheet_legality.derived_failures(real_index(), legal) == ()
    fey = _with_facts(
        {
            ("character_origins.elf", "creature_type"): (
                CreatureTypeFact(type=CreatureTypeKind.FEY, type_choice=()),
            )
        }
    )
    assert [f.path for f in sheet_legality.derived_failures(fey, legal)] == [
        "creature_type"
    ]
    repaired, _ = sheet_legality.derived_repaired(fey, legal)
    assert repaired.creature_type is CreatureType.FEY
    assert sheet_legality.derived_failures(fey, repaired) == ()


def test_setup_names_each_derived_and_eligibility_fault(
    table: Table, srd_content: Seeder
) -> None:
    seeded(table, srd_content)
    legal = _legal()
    assert candidate_problems(table, legal) == []
    assert candidate_problems(table, _fighter_barbarian(15)) == []
    cases = {
        "subclass": (_champion(legal), "classes[classes.fighter].subclass_record_key"),
        "invented dice": (
            legal.model_copy(
                update={
                    "hit_point_dice": (
                        HitPointDicePool(die=D10, total=1, expended=0),
                        HitPointDicePool(die=D12, total=9, expended=0),
                    )
                }
            ),
            "hit_point_dice[d12]",
        ),
        "omitted dice": (
            legal.model_copy(update={"hit_point_dice": ()}),
            "hit_point_dice[d10]",
        ),
        "type": (
            legal.model_copy(update={"creature_type": CreatureType.FIEND}),
            "creature_type",
        ),
        "prerequisite": (_fighter_barbarian(8), f"classes[{BARBARIAN}]"),
    }
    for name, (state, path) in cases.items():
        (found,) = candidate_problems(table, state)
        assert found.startswith(f"inconsistent at {path}"), (name, found)
    assert (
        "falls short for Barbarian (Strength)"
        in candidate_problems(table, _fighter_barbarian(8))[0]
    )


def test_two_pools_of_one_die_are_legal_when_they_add_up(
    table: Table, srd_content: Seeder
) -> None:
    """``character-creation.md``:901: same-type dice *can* be pooled."""
    seeded(table, srd_content)
    split = _fighter_barbarian(15).model_copy(
        update={
            "hit_point_dice": (
                HitPointDicePool(die=D12, total=1, expended=1),
                HitPointDicePool(die=D10, total=1, expended=0),
            )
        }
    )
    assert candidate_problems(table, split) == []


def test_a_stored_sheet_has_its_dice_and_type_repaired_through_the_players_path(
    table: Table, srd_content: Seeder
) -> None:
    old = _legal().model_copy(
        update={
            "hit_point_dice": (
                HitPointDicePool(die=D10, total=3, expended=2),
                HitPointDicePool(die=D12, total=9, expended=4),
            ),
            "creature_type": CreatureType.FIEND,
        }
    )
    story, sheet = in_story(table, srd_content, old)
    found = review(table, story)
    assert found.problems == ()  # the Hit Point maximum is legal
    assert {(f.code, f.path) for f in found.grant_problems} == {
        (FailureCode.INCONSISTENT, "hit_point_dice[d10]"),
        (FailureCode.INCONSISTENT, "hit_point_dice[d12]"),
        (FailureCode.INCONSISTENT, "creature_type"),
    }
    expected = (
        "Hit Point Dice 3 d10, 9 d12 corrected to 1 d10, one per class level",
        "creature type fiend corrected to humanoid, as the species states",
    )
    assert found.proposal is not None and found.proposal.grants == expected
    preview = seam.run_sheet_repair(table.factory, story, request(1, confirm=False))
    assert preview.proposal is not None and preview.proposal.grants == list(expected)
    assert reloaded(table, sheet) == (1, old)
    done = seam.run_sheet_repair(table.factory, story, request(1))
    assert done.sheet_revision == 2
    revision, state = reloaded(table, sheet)
    assert revision == 2
    changed = {
        k
        for k in Dnd5eCharacterState.model_fields
        if getattr(state, k) != getattr(old, k)
    }
    assert changed == {"hit_point_dice", "creature_type"}
    # Spent dice of a kept die stay spent, up to its new total.
    assert state.hit_point_dice == (HitPointDicePool(die=D10, total=1, expended=1),)
    assert state.creature_type is CreatureType.HUMANOID
    left = review(table, story)
    assert left.grant_problems == () and left.proposal is None


SUBCLASS_PATH = "classes[classes.fighter].subclass_record_key"


def _removal(revision: int, *keys: str, confirm: bool = True) -> RpgSheetRepairRequest:
    return RpgSheetRepairRequest(
        expected_sheet_revision=revision, remove=list(keys), confirm=confirm
    )


def test_an_early_subclass_is_offered_for_removal_and_only_it_changes(
    table: Table, srd_content: Seeder
) -> None:
    old = with_xp(_champion(_legal()), 300)
    story, sheet = in_story(table, srd_content, old)
    found = review(table, story)
    assert [(f.code, f.path) for f in found.grant_problems] == [
        (FailureCode.INCONSISTENT, SUBCLASS_PATH)
    ]
    # Never removed unasked: there is no repair until the player names it.
    assert found.proposal is None
    with pytest.raises(InvalidStateError):
        repair(table, story, None)
    view = seam.read_sheet_view(table.factory, story)
    (offered,) = [f for f in view.grant_findings if f.key.startswith("subclass:")]
    assert offered.removable and offered.label == "Champion subclass of Fighter"
    assert "level 3" in offered.problem and "choose it again" in offered.evidence
    preview = seam.run_sheet_repair(
        table.factory, story, _removal(1, offered.key, confirm=False)
    )
    assert preview.proposal is not None
    assert preview.proposal.grants == [
        "Champion subclass of Fighter removed: Fighter gains its subclass at "
        "level 3; this character is Fighter 1"
    ]
    assert reloaded(table, sheet) == (1, old)
    seam.run_sheet_repair(table.factory, story, _removal(1, offered.key))
    revision, state = reloaded(table, sheet)
    assert revision == 2
    # Only the subclass: every choice and grant is kept as recorded.
    assert {
        k
        for k in Dnd5eCharacterState.model_fields
        if getattr(state, k) != getattr(old, k)
    } == {"classes"}
    assert state.classes == _legal().classes
    assert review(table, story).grant_problems == ()
    # A key the view did not offer is refused unwritten.
    with pytest.raises(InvalidStateError), table.factory() as s, s.begin():
        rpg_sheet.repair(
            s,
            story,
            None,
            expected_revision=2,
            confirm=True,
            now=NOW,
            remove=("subclass:classes.fighter",),
        )
    assert reloaded(table, sheet)[0] == 2


def test_an_early_subclass_kept_does_not_block_a_level(
    table: Table, srd_content: Seeder
) -> None:
    old = with_xp(_champion(_legal()), 300)
    story, sheet = in_story(table, srd_content, old)
    advance(table, story)
    revision, state = reloaded(table, sheet)
    assert revision == 2 and state.hit_point_dice == (
        HitPointDicePool(die=D10, total=2, expended=0),
    )
    assert [f.path for f in advancement.subclass_failures(real_index(), state)] == [
        SUBCLASS_PATH
    ]


def test_a_foreign_or_missing_subclass_is_named_and_a_foreign_one_removable() -> None:
    """Foreign: a Wizard subclass on a Fighter, or one an authority no longer
    states under the class. Missing: a class level past the subclass entry
    with none recorded, named for the player to choose, never filled in."""
    index = real_index()
    fighter3 = legal_character(index, FIGHTER, 3, hit_die=D10)
    (c,) = fighter3.classes or ()
    foreign = fighter3.model_copy(
        update={
            "classes": (
                c.model_copy(update={"subclass_record_key": "classes.wizard.evoker"}),
            )
        }
    )
    assert [
        (f.code, f.path) for f in advancement.subclass_failures(index, foreign)
    ] == [(FailureCode.INCONSISTENT, SUBCLASS_PATH)]
    (finding,) = advancement.subclass_findings(index, foreign)
    after, _ = advancement.subclass_removed(index, foreign, (finding.key,))
    # Removed at Fighter 3, the subclass is then a choice still to make:
    # named at setup and for a revision, not on an established review.
    assert [
        (f.code, f.path)
        for f in advancement.subclass_failures(index, after, missing=True)
    ] == [(FailureCode.MISSING_STATE, SUBCLASS_PATH)]
    assert advancement.subclass_failures(index, after) == ()
    # A revision may not drop a legal subclass.
    champion = _champion(fighter3)
    assert [
        f.path
        for f in advancement.eligibility_revision_failures(index, champion, fighter3)
    ] == [SUBCLASS_PATH]
    assert advancement.subclass_findings(index, after) == ()
    champion3 = _champion(fighter3)
    assert advancement.subclass_failures(index, champion3) == ()
    # An authority that moved the Champion out of the class (in memory).
    moved = dataclasses.replace(
        index,
        records={k: v for k, v in index.records.items() if k != CHAMPION},
    )
    assert [
        (f.code, f.path) for f in advancement.subclass_failures(moved, champion3)
    ] == [(FailureCode.INCONSISTENT, SUBCLASS_PATH)]


def test_a_missing_subclass_is_asked_by_setup_and_a_gaining_revision(
    table: Table, srd_content: Seeder
) -> None:
    """The GM proposes the whole sheet, subclass included, so setup names a
    missing one; a revision that gains the subclass level without one is
    refused, and an earlier gap is not."""
    seeded(table, srd_content)
    index = real_index()
    fighter2 = legal_character(index, FIGHTER, 2, hit_die=D10)
    fighter3 = legal_character(index, FIGHTER, 3, hit_die=D10)
    assert [
        f.path
        for f in advancement.eligibility_revision_failures(index, fighter2, fighter3)
    ] == [SUBCLASS_PATH]
    assert advancement.eligibility_revision_failures(index, fighter3, fighter3) == ()
    assert (
        advancement.eligibility_revision_failures(index, fighter2, _champion(fighter3))
        == ()
    )
    gains = (LEVEL_1, HitPointGain(method="fixed"), HitPointGain(method="fixed"))
    without = legal_character(index, FIGHTER, 3, hit_die=D10).model_copy(
        update={"hit_point_gains": gains}
    )
    maximum, why = sheet_legality.stated_maximum(index, without)
    assert maximum is not None, why
    without = without.model_copy(
        update={"hit_points": HitPoints(current=maximum, maximum=maximum, temporary=0)}
    )
    assert any(
        p.startswith(f"missing_state at {SUBCLASS_PATH}")
        for p in candidate_problems(table, without)
    )
    assert not any(
        SUBCLASS_PATH in p for p in candidate_problems(table, _champion(without))
    )


def test_an_established_multiclass_entry_is_not_judged_on_todays_scores(
    table: Table, srd_content: Seeder
) -> None:
    """Strength 8 now: at setup the entry is refused; stored, the sheet is
    not flagged, keeps both classes and gains a level in one it holds. A new
    entry is still judged."""
    seeded(table, srd_content)
    # An Orc: an Elf's character level 3 brings a lineage spell no gain records.
    weak = with_xp(as_orc(_fighter_barbarian(8)), 900)
    assert any("falls short" in p for p in candidate_problems(table, weak))
    story, sheet = in_story(table, srd_content, weak)
    found = review(table, story)
    assert not any(f.path.startswith("classes[") for f in found.grant_problems)
    advance(table, story)
    revision, state = reloaded(table, sheet)
    assert revision == 2
    assert {c.class_record_key for c in state.classes or ()} == {FIGHTER, BARBARIAN}
    index = real_index()
    assert advancement.eligibility_revision_failures(index, weak, state) == ()
    # Entering a third class now is judged on these scores.
    entering = state.model_copy(
        update={
            "classes": (
                *(state.classes or ()),
                ClassLevel(
                    class_record_key="classes.monk", level=1, hit_die=DieSize.D8
                ),
            ),
            "level_history": (*(state.level_history or ()), "classes.monk"),
        }
    )
    assert [
        f.path
        for f in advancement.eligibility_revision_failures(index, state, entering)
    ] == ["classes[classes.monk]"]


def test_a_stored_sheet_with_wrong_dice_gains_a_level_no_worse_and_is_repaired(
    table: Table, srd_content: Seeder
) -> None:
    """The gain adds the class's own die, so the gap stays 9 d12; the
    revalidated repair then gives 2 d10."""
    old = with_xp(
        _legal().model_copy(
            update={
                "hit_point_dice": (
                    HitPointDicePool(die=D10, total=1, expended=0),
                    HitPointDicePool(die=D12, total=9, expended=0),
                )
            }
        ),
        300,
    )
    story, sheet = in_story(table, srd_content, old)
    advance(table, story)
    revision, state = reloaded(table, sheet)
    assert revision == 2
    assert [f.path for f in sheet_legality.derived_failures(real_index(), state)] == [
        "hit_point_dice[d12]"
    ]
    seam.run_sheet_repair(table.factory, story, request(2))
    revision, state = reloaded(table, sheet)
    assert revision == 3
    assert state.hit_point_dice == (HitPointDicePool(die=D10, total=2, expended=0),)


def test_a_wrong_pool_never_gets_worse_or_spent() -> None:
    index = real_index()
    stored_ = _legal().model_copy(
        update={
            "hit_point_dice": (
                HitPointDicePool(die=D10, total=1, expended=0),
                HitPointDicePool(die=D12, total=9, expended=2),
            )
        }
    )

    def gate(d12: HitPointDicePool) -> list[str]:
        proposed = stored_.model_copy(
            update={"hit_point_dice": (stored_.hit_point_dice or ())[:1] + (d12,)}
        )
        return [
            f.detail
            for f in sheet_legality.derived_revision_failures(index, stored_, proposed)
        ]

    assert gate(HitPointDicePool(die=D12, total=9, expended=2)) == []
    assert gate(HitPointDicePool(die=D12, total=8, expended=2)) == []  # closer
    (wider,) = gate(HitPointDicePool(die=D12, total=10, expended=2))
    assert "further from them" in wider
    (spent,) = gate(HitPointDicePool(die=D12, total=9, expended=3))
    assert "no d12 may be spent" in spent
    hold = sheet_legality.hit_point_dice_hold(index, stored_)
    assert hold is not None and "repair the sheet before spending any" in hold
    assert sheet_legality.hit_point_dice_hold(index, _legal()) is None


def test_a_revision_that_adds_a_derived_or_eligibility_fault_is_refused(
    table: Table, srd_content: Seeder
) -> None:
    legal = _legal()
    sheet = stored(table, srd_content, legal)
    for bad, path in (
        (_champion(legal), "classes[classes.fighter].subclass_record_key"),
        (legal.model_copy(update={"hit_point_dice": ()}), "hit_point_dice[d10]"),
        (
            legal.model_copy(update={"creature_type": CreatureType.FIEND}),
            "creature_type",
        ),
    ):
        caught = refused(table, sheet, bad)
        assert [f.path for f in caught.failures] == [path]


def _champion10(**prefs: object) -> Dnd5eCharacterState:
    """A Champion Fighter 10 (Heroic Warrior gained) with *prefs* set."""
    gains = (LEVEL_1, *(HitPointGain(method="fixed"),) * 9)
    maximum, why = sheet_legality.stated_maximum(real_index(), fighter(gains, 1))
    assert maximum is not None, why
    return fighter(gains, maximum).model_copy(update=prefs)


def _without_champion(index: AuthorityIndex) -> AuthorityIndex:
    """An authority that no longer states the Champion under the Fighter (in
    memory)."""
    members = {**index.members, FIGHTER: index.members[FIGHTER] - {CHAMPION}}
    return dataclasses.replace(index, members=members)


PREFS = {
    "heroic_warrior_hidden_turn": "decline",
    "heroic_inspiration_hidden_reroll": "reroll_natural_1",
}


def _changed(a: Dnd5eCharacterState, b: Dnd5eCharacterState) -> set[str]:
    return {
        k for k in Dnd5eCharacterState.model_fields if getattr(a, k) != getattr(b, k)
    }


def test_no_foreign_class_claims_heroic_warrior() -> None:
    index = real_index()
    champion = _champion10()
    assert rerolls.warrior_gained(index, champion)
    (c,) = champion.classes or ()
    barbarian = champion.model_copy(
        update={
            "classes": (c.model_copy(update={"class_record_key": BARBARIAN}),),
            "level_history": (BARBARIAN,) * 10,
        }
    )
    assert not rerolls.warrior_gained(index, barbarian)
    assert not rerolls.warrior_gained(_without_champion(index), champion)


def test_play_holds_a_champion_feature_only_for_the_fighters_champion() -> None:
    """``champion._held`` reads membership as the sheet checks do: a valid
    Champion holds Heroic Warrior and Survivor; a Champion recorded on another
    class, or one the authority no longer states under the Fighter, refuses
    play until the sheet is repaired, and is never silently held."""
    index = real_index()
    champion = _champion10()

    def held(state: Dnd5eCharacterState, at: AuthorityIndex, feature: str) -> bool:
        stored_ = StoredCharacter(uuid4(), uuid4(), "Ilse", 1, at.binding, state)
        return champion_rules._held(TurnCharacter(stored_, (), index=at), feature)

    assert held(champion, index, champion_rules.HEROIC_WARRIOR)
    assert not held(_legal(), index, champion_rules.HEROIC_WARRIOR)
    (c,) = champion.classes or ()
    barbarian = champion.model_copy(
        update={
            "classes": (c.model_copy(update={"class_record_key": BARBARIAN}),),
            "level_history": (BARBARIAN,) * 10,
        }
    )
    for state, at in ((barbarian, index), (champion, _without_champion(index))):
        for feature in (champion_rules.HEROIC_WARRIOR, champion_rules.HEROIC_RALLY):
            with pytest.raises(AdjudicationRefusal) as refused_:
                held(state, at, feature)
            assert refused_.value.kind is RefusalKind.INVALID_SELECTION
            assert "repair the sheet" in str(refused_.value)


def _on(state: Dnd5eCharacterState, class_key: str) -> Dnd5eCharacterState:
    """*state*'s one class, with its subclass, recorded as *class_key*."""
    (c,) = state.classes or ()
    return state.model_copy(
        update={
            "classes": (c.model_copy(update={"class_record_key": class_key}),),
            "level_history": (class_key,) * c.level,
        }
    )


def _unlisted(index: AuthorityIndex, class_key: str, sub: str) -> AuthorityIndex:
    """*index* no longer stating *sub* under *class_key* (in memory)."""
    members = {**index.members, class_key: index.members[class_key] - {sub}}
    return dataclasses.replace(index, members=members)


def _refuses_invalid_selection(call: Callable[..., object], *args: object) -> None:
    with pytest.raises(AdjudicationRefusal) as refused_:
        call(*args)
    assert refused_.value.kind is RefusalKind.INVALID_SELECTION
    assert "repair the sheet" in str(refused_.value)


def test_remarkable_athlete_holds_only_for_the_fighters_champion() -> None:
    """Valid: a Champion Fighter's Initiative and Strength (Athletics) take
    its Advantage. A Champion on another class, or one the authority no
    longer states under the Fighter, refuses those rolls; a roll Remarkable
    Athlete never touches reads as before."""
    index = real_index()
    champion = _champion10()

    def athlete(
        state: Dnd5eCharacterState,
        at: AuthorityIndex,
        initiative: bool = True,
        ability: AbilityScore = AbilityScore.DEXTERITY,
        skill: Skill | None = None,
    ) -> object:
        return checks._remarkable_athlete(state, at, initiative, ability, skill)

    assert athlete(champion, index) is not None
    assert athlete(champion, index, False, AbilityScore.STRENGTH, Skill.ATHLETICS)
    assert athlete(_legal(), index) is None
    moved = _unlisted(index, FIGHTER, CHAMPION)
    for state, at in ((_on(champion, BARBARIAN), index), (champion, moved)):
        _refuses_invalid_selection(athlete, state, at)
        _refuses_invalid_selection(
            athlete, state, at, False, AbilityScore.STRENGTH, Skill.ATHLETICS
        )
        # Unrelated: a Charisma (Persuasion) check is not Remarkable Athlete's.
        assert (
            athlete(state, at, False, AbilityScore.CHARISMA, Skill.PERSUASION) is None
        )


def test_dark_ones_blessing_holds_only_for_the_warlocks_fiend() -> None:
    """Valid: a Fiend Patron Warlock 3 holds Dark One's Blessing. The Fiend
    Patron on another class, or one the authority no longer states under the
    Warlock, refuses (before any die: every damage path reads holders first)."""
    index = real_index()
    warlock = "classes.warlock"
    fiend_patron = "classes.warlock.fiend_patron"
    fiendish = legal_character(
        index, warlock, 3, hit_die=DieSize.D8, subclass=fiend_patron
    )

    def holds(state: Dnd5eCharacterState, at: AuthorityIndex) -> bool:
        stored_ = StoredCharacter(uuid4(), uuid4(), "Ilse", 1, at.binding, state)
        return fiend.holds(TurnCharacter(stored_, (), index=at))

    assert holds(fiendish, index)
    assert not holds(legal_character(index, warlock, 3, hit_die=DieSize.D8), index)
    moved = _unlisted(index, warlock, fiend_patron)
    for state, at in ((_on(fiendish, FIGHTER), index), (fiendish, moved)):
        _refuses_invalid_selection(holds, state, at)


def test_removing_the_champion_clears_only_what_it_alone_offered() -> None:
    """Resourceful (a Human's) still offers the reroll preference, so it is
    kept; Heroic Warrior's own turn preference goes with the subclass."""
    index = _without_champion(real_index())
    for species, kept in (
        ("character_origins.elf", set()),
        ("character_origins.human", {"heroic_inspiration_hidden_reroll"}),
    ):
        old = _champion10(**PREFS, species=OriginSelection(record_key=species))
        (finding,) = advancement.subclass_findings(index, old)
        after, lines = advancement.subclass_removed(index, old, (finding.key,))
        assert {p for p in PREFS if getattr(after, p) is not None} == kept
        assert _changed(old, after) == {"classes", *(set(PREFS) - kept)}
        assert len(lines) == 1 + len(PREFS) - len(kept)
        # The subclass alone removed: the validator refuses it on any write.
        bare = old.model_copy(update={"classes": after.classes})
        assert {f.path for f in validation.validate_character(index, bare)} & set(PREFS)
        assert not {f.path for f in validation.validate_character(index, after)} & set(
            PREFS
        )


def test_a_foreign_champion_with_its_preferences_is_repaired_not_stranded(
    table: Table, srd_content: Seeder, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Stored while the Champion was the Fighter's; the authority then drops
    it. Removing the subclass alone would leave preferences the validator
    refuses on every write; the previewed, confirmed repair clears them too."""
    old = _champion10(**PREFS)
    story, sheet = in_story(table, srd_content, old)
    for module in (rpg_sheet, character_service):
        real = module.authority_index

        def moved(*a: object, _real: object = real, **k: object) -> AuthorityIndex:
            return _without_champion(_real(*a, **k))  # type: ignore[operator]

        monkeypatch.setattr(module, "authority_index", moved)
    view = seam.read_sheet_view(table.factory, story)
    (offered,) = [f for f in view.grant_findings if f.key.startswith("subclass:")]
    preview = seam.run_sheet_repair(
        table.factory, story, _removal(1, offered.key, confirm=False)
    )
    assert preview.proposal is not None
    assert preview.proposal.grants[1:] == [
        "Heroic Warrior's hidden-turn preference cleared: it came with the "
        "removed subclass",
        "Heroic Inspiration's hidden-roll preference cleared: it came with the "
        "removed subclass",
    ]
    assert reloaded(table, sheet) == (1, old)
    seam.run_sheet_repair(table.factory, story, _removal(1, offered.key))
    revision, state = reloaded(table, sheet)
    assert revision == 2
    assert _changed(old, state) == {"classes", *PREFS}
