"""CRD Issue 15d (#231) AC2 -- an established sheet past its subclass level
that records no subclass, through the sheet's own review and repair.

* Named on the review (``missing_state``) and offered: every subclass the
  binding states under the class; a class feature is not a subclass.
* The pick records the subclass alone, then the repair puts right what it
  determines (Draconic Resilience's Hit Points) and names what its features
  leave unrecorded (domain spells, a Fighting Style feat). Nothing else is
  chosen for the player.
* A standing preference the subclass newly brings (Heroic Warrior's) is set
  with the pick, in the same request, or left unset.
* Previewed (nothing written), refused when not offered, doubled, split
  from its subclass or stale (nothing written), confirmed once, reloaded;
  play then reads the subclass's features.
"""

from __future__ import annotations

from collections.abc import Callable
from uuid import UUID

import pytest

from afterworlds.api import rpg_sheet as seam
from afterworlds.api.dto import RpgSheetRepairRequest
from afterworlds.api.errors import ApiErrorResponse
from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    DieSize,
    Skill,
)
from afterworlds.models.dnd5e_state import (
    ClassLevel,
    Dnd5eCharacterState,
    HitPointGain,
    HitPoints,
    OptionChoice,
)
from afterworlds.pipeline.rpg import (
    advancement,
    armor_class_legality,
    checks,
    feature_options,
    order_roles,
    proficiency_legality,
    sheet_legality,
    trait_legality,
)
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    Operation,
    RefusalKind,
    certify,
)
from afterworlds.services import rpg_sheet
from afterworlds.services.dnd5e_state import validation
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.errors import (
    FailureCode,
    InvalidStateError,
    StateFailure,
)
from tests.rpg_characters import srd_character
from tests.services.dnd5e_state.builders import CLASSES, legal_character, real_index
from tests.services.dnd5e_state.conftest import Table
from tests.services.dnd5e_state.test_sheet_repair import in_story, reloaded
from tests.services.dnd5e_state.test_sheet_revision import LEVEL_1

Seeder = Callable[..., None]
FIGHTER = "classes.fighter"
CHAMPION = "classes.fighter.champion"
PICK = f"subclass_pick:{FIGHTER}:{CHAMPION}"
TURN = f"subclass_preference:{CHAMPION}:heroic_warrior_hidden_turn"
REROLL = f"subclass_preference:{CHAMPION}:heroic_inspiration_hidden_reroll"
PATH = f"classes[{FIGHTER}].subclass_record_key"


def _established(cls: str, level: int, die: DieSize) -> Dnd5eCharacterState:
    """A legal *cls* *level* with fixed Hit Point evidence and its stated
    maximum, recording no subclass."""
    index = real_index()
    gains = (LEVEL_1, *(HitPointGain(method="fixed"),) * (level - 1))
    state = legal_character(index, cls, level, hit_die=die).model_copy(
        update={"hit_point_gains": gains}
    )
    maximum, why = sheet_legality.stated_maximum(index, state)
    assert maximum is not None, why
    return state.model_copy(
        update={"hit_points": HitPoints(current=maximum, maximum=maximum, temporary=0)}
    )


def _all_failures(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> set[StateFailure]:
    """What setup's ``_judge`` checks, for one state."""
    return set(
        validation.validate_character(index, state)
        + validation.character_readiness(index, state)
        + sheet_legality.hit_point_failures(index, state)
        + proficiency_legality.grant_failures(index, state)
        + armor_class_legality.failures(index, state)
        + trait_legality.failures(index, state)
        + sheet_legality.derived_failures(index, state)
        + advancement.eligibility_failures(index, state)
        + order_roles.failures(index, state)
    )


@pytest.mark.parametrize(("cls", "sub", "die"), CLASSES, ids=[c for c, _, _ in CLASSES])
def test_every_class_offers_its_subclass_and_the_pick_passes_the_gate(
    cls: str, sub: str, die: DieSize
) -> None:
    """All twelve at level 3: named, offered alone, and the picked sheet
    (with any choice the subclass opens) passes the revision gate and newly
    fails nothing setup checks."""
    index = real_index()
    state = _established(cls, 3, die)
    path = f"classes[{cls}].subclass_record_key"
    assert [
        (f.code, f.path)
        for f in advancement.subclass_failures(index, state, missing=True)
    ] == [(FailureCode.MISSING_STATE, path)]
    (choice,) = advancement.subclass_choices(index, state)
    (option,) = choice.options
    assert option.subclass_key == sub
    # Only the College of Lore opens a typed choice (three skills).
    assert [(p.source.record_key, p.remaining) for p in option.choices] == (
        [("classes.bard.college_of_lore.bonus_proficiencies", 3)]
        if sub == "classes.bard.college_of_lore"
        else []
    )
    if option.choices:
        # Without its skills the pick is a new fault the gate refuses.
        alone = rpg_sheet._full_repair(index, state, None, choose=(option.key,))[0]
        with pytest.raises(InvalidStateError):
            rpg_sheet._judge_revision(index, state, alone)
    skills = tuple(
        proficiency_legality.grant_key(o.grant)
        for p in option.choices
        for o in p.options[: p.remaining]
    )
    after, held, changes, _ = rpg_sheet._full_repair(
        index, state, None, choose=(option.key, *skills)
    )
    unrecorded = option.unrecorded
    assert not held and changes[0].endswith(f"subclass {option.label} chosen")
    rpg_sheet._judge_revision(index, state, after)
    assert advancement.subclass_failures(index, after, missing=True) == ()
    # Nothing setup checks is newly wrong: Draconic Resilience's maximum is
    # put right with the pick, and Lore's skills are chosen with it.
    new = _all_failures(index, after) - _all_failures(index, state)
    assert new == set(), new
    # Untyped acquisitions are named, only those gained by level 3. A typed
    # standing option (Hunter's Prey under C29) is not: it stays an open
    # choice, offered with the pick and on the sheet, never a failure.
    gained3 = [
        k
        for k in advancement.UNRECORDED_ACQUISITIONS
        if k.startswith(f"{sub}.")
        and advancement._gain_level(index, k) == 3
        and feature_options.unrecorded(index, k)
    ]
    assert len(unrecorded) == len(gained3), unrecorded
    prey = "classes.ranger.hunter.hunters_prey"
    assert [(c.source, [o.key for o in c.options]) for c in option.feature_options] == (
        [
            (
                "Hunters Prey",
                [
                    feature_options.key(prey, "hunters_prey", o)
                    for o in ("colossus_slayer", "horde_breaker")
                ],
            )
        ]
        if sub == "classes.ranger.hunter"
        else []
    )
    assert feature_options.choices(index, after) == option.feature_options
    if option.feature_options:
        # Chosen with the pick, the one option is recorded at its component.
        (offered,) = option.feature_options
        made = rpg_sheet._full_repair(
            index, state, None, choose=(option.key, offered.options[0].key)
        )[0]
        rpg_sheet._judge_revision(index, state, made)
        assert [
            (c.source.record_key, c.source.component_key, c.selected)
            for c in made.choices or ()
            if c.source.record_key == prey
        ] == [(prey, "hunters_prey", (OptionChoice(option_key="colossus_slayer"),))]
        assert feature_options.choices(index, made) == ()


def test_a_class_feature_is_not_a_subclass() -> None:
    """Action Surge is a member of the Fighter, not a subclass: recorded as
    one it is named and removable, and it is never offered."""
    index = real_index()
    assert advancement.subclasses(index, FIGHTER) == (CHAMPION,)
    state = _established(FIGHTER, 3, DieSize.D10)
    surge = advancement._with_subclass(state, FIGHTER, "classes.fighter.action_surge")
    assert [(f.code, f.path) for f in advancement.subclass_failures(index, surge)] == [
        (FailureCode.INCONSISTENT, PATH)
    ]
    (finding,) = advancement.subclass_findings(index, surge)
    assert finding.key == f"subclass:{FIGHTER}"


def test_a_binding_stating_no_subclass_names_missing_authority() -> None:
    import dataclasses

    index = real_index()
    bare = dataclasses.replace(
        index, members={**index.members, FIGHTER: index.members[FIGHTER] - {CHAMPION}}
    )
    state = _established(FIGHTER, 3, DieSize.D10)
    assert [
        (f.code, f.path)
        for f in advancement.subclass_failures(bare, state, missing=True)
    ] == [(FailureCode.MISSING_AUTHORITY, PATH)]
    assert advancement.subclass_choices(bare, state) == ()


def _request(revision: int, confirm: bool, *choose: str) -> RpgSheetRepairRequest:
    return RpgSheetRepairRequest(
        expected_sheet_revision=revision, choose=list(choose), confirm=confirm
    )


def _status(table: Table, story: UUID, body: RpgSheetRepairRequest) -> int:
    with pytest.raises(ApiErrorResponse) as caught:
        seam.run_sheet_repair(table.factory, story, body)
    return caught.value.status_code


def _changed(a: Dnd5eCharacterState, b: Dnd5eCharacterState) -> set[str]:
    return {
        k for k in Dnd5eCharacterState.model_fields if getattr(a, k) != getattr(b, k)
    }


def _athlete(state: Dnd5eCharacterState) -> object:
    return checks._remarkable_athlete(
        state, real_index(), False, AbilityScore.STRENGTH, Skill.ATHLETICS
    )


def _initiative(state: Dnd5eCharacterState) -> checks.PreparedCheck:
    """The stored sheet's Initiative as play prepares it."""
    index = real_index()
    return checks.initiative_check(
        srd_character(state, index=index), certify(Operation.INITIATIVE, index)
    )


def test_a_fighter_3_picks_the_champion_through_the_sheet(
    table: Table, srd_content: Seeder
) -> None:
    old = _established(FIGHTER, 3, DieSize.D10)
    story, sheet = in_story(table, srd_content, old)
    view = seam.read_sheet_view(table.factory, story)
    assert [(p.code, p.path) for p in view.grant_problems] == [("missing_state", PATH)]
    (offer,) = [c for c in view.grant_choices if c.kind == "subclass"]
    assert (offer.source, offer.remaining) == ("Fighter", 1)
    assert [(o.key, o.label) for o in offer.options] == [(PICK, "Champion")]
    # Fighter 3 gains no preference with the Champion.
    assert not [c for c in view.grant_choices if "preference" in c.kind]
    assert _athlete(old) is None
    # Play does not roll its Initiative without Remarkable Athlete: it refuses,
    # pointing at the repair.
    with pytest.raises(AdjudicationRefusal) as caught:
        _initiative(old)
    assert caught.value.kind is RefusalKind.MISSING_STATE
    assert "repair" in caught.value.detail

    preview = seam.run_sheet_repair(table.factory, story, _request(1, False, PICK))
    assert preview.proposal is not None
    assert preview.proposal.grants == ["Fighter subclass Champion chosen"]
    assert preview.proposal.unrecorded == []
    assert reloaded(table, sheet) == (1, old)
    for bad in (
        (f"subclass_pick:{FIGHTER}:classes.fighter.action_surge",),
        (PICK, PICK),
        (PICK, TURN),  # Fighter 3 gains no Heroic Warrior
        (TURN,),
    ):
        assert _status(table, story, _request(1, True, *bad)) == 422, bad
    assert _status(table, story, _request(5, True, PICK)) == 409
    assert reloaded(table, sheet) == (1, old)

    done = seam.run_sheet_repair(table.factory, story, _request(1, True, PICK))
    assert (done.sheet_revision, done.problems, done.grant_problems) == (2, [], [])
    assert not [c for c in done.grant_choices if c.kind == "subclass"]
    revision, after = reloaded(table, sheet)
    assert revision == 2 and _changed(old, after) == {"classes"}
    (c,) = after.classes or ()
    assert c.subclass_record_key == CHAMPION
    # Play reads it: Remarkable Athlete's Advantage on Strength (Athletics)
    # and on the Initiative that refused before the repair.
    assert _athlete(after) is not None
    assert _initiative(after).expression == "2d20kh1"
    # The same request again is stale and records nothing twice.
    assert _status(table, story, _request(1, True, PICK)) == 409
    assert reloaded(table, sheet) == (2, after)


def test_a_fighter_10_sets_heroic_warriors_preferences_with_the_pick(
    table: Table, srd_content: Seeder
) -> None:
    """Heroic Warrior (Fighter 10) offers both hidden-roll preferences at
    acquisition; Additional Fighting Style (Fighter 7) is named, not
    recorded. An Elf has no Resourceful, so both are new."""
    old = _established(FIGHTER, 10, DieSize.D10)
    story, sheet = in_story(table, srd_content, old)
    view = seam.read_sheet_view(table.factory, story)
    prefs = [c for c in view.grant_choices if "preference" in c.kind]
    assert sorted(o.key for c in prefs for o in c.options) == sorted([TURN, REROLL])
    assert {c.source for c in prefs} == {"Fighter subclass Champion"}

    preview = seam.run_sheet_repair(
        table.factory, story, _request(1, False, PICK, TURN)
    )
    assert preview.proposal is not None
    assert preview.proposal.grants == [
        "Fighter subclass Champion chosen",
        "Begin hidden turns without taking Heroic Warrior's Heroic Inspiration",
    ]
    assert preview.proposal.unrecorded == [
        "Additional Fighting Style (Fighter 7): a Fighting Style feat of your "
        "choice (asked for on the sheet afterwards where the Rules Package "
        "types it) is not recorded"
    ]
    assert reloaded(table, sheet) == (1, old)
    seam.run_sheet_repair(table.factory, story, _request(1, True, PICK, TURN))
    revision, after = reloaded(table, sheet)
    assert revision == 2
    assert _changed(old, after) == {"classes", "heroic_warrior_hidden_turn"}
    assert after.heroic_warrior_hidden_turn == "decline"
    # Unset, the reroll keeps its default; the setting is still offered by
    # the sheet's own preference surfaces, not this repair's.
    assert after.heroic_inspiration_hidden_reroll is None
    assert validation.heroic_inspiration_preference_offered(real_index(), after)


def test_draconic_resilience_raises_the_maximum_with_the_pick(
    table: Table, srd_content: Seeder
) -> None:
    """The pick comes first, so the Hit Point increase it determines is put
    right in the same repair instead of refusing it as a new fault."""
    sorcerer, draconic = "classes.sorcerer", "classes.sorcerer.draconic_sorcery"
    old = _established(sorcerer, 3, DieSize.D6)
    story, sheet = in_story(table, srd_content, old)
    key = f"subclass_pick:{sorcerer}:{draconic}"
    preview = seam.run_sheet_repair(table.factory, story, _request(1, False, key))
    assert preview.proposal is not None
    assert old.hit_points is not None
    assert preview.proposal.maximum_to == old.hit_points.maximum + 3
    assert preview.proposal.unrecorded == [
        "Draconic Spells (Sorcerer 3): always-prepared spells is not recorded"
    ]
    seam.run_sheet_repair(table.factory, story, _request(1, True, key))
    revision, after = reloaded(table, sheet)
    assert revision == 2 and after.hit_points is not None
    assert after.hit_points.maximum == old.hit_points.maximum + 3
    # Current Hit Points do not move with the maximum.
    assert after.hit_points.current == old.hit_points.current
    assert sheet_legality.hit_point_failures(real_index(), after) == ()


def test_lore_without_its_skills_is_refused_on_confirm_and_nothing_written(
    table: Table, srd_content: Seeder
) -> None:
    """The revision gate itself refuses the pick that leaves the College of
    Lore's three skills unchosen: 422, the sheet as it was. With them, one
    revision."""
    bard = "classes.bard"
    old = _established(bard, 3, DieSize.D8)
    story, sheet = in_story(table, srd_content, old)
    (choice,) = advancement.subclass_choices(real_index(), old)
    (option,) = choice.options
    view = seam.read_sheet_view(table.factory, story)
    assert any("with this subclass" in c.kind for c in view.grant_choices)
    assert _status(table, story, _request(1, True, option.key)) == 422
    assert reloaded(table, sheet) == (1, old)
    skills = tuple(
        proficiency_legality.grant_key(o.grant)
        for p in option.choices
        for o in p.options[: p.remaining]
    )
    done = seam.run_sheet_repair(
        table.factory, story, _request(1, True, option.key, *skills)
    )
    # The builder's Bard keeps its stored (unrelated) cantrip fault; only the
    # subclass is put right.
    assert done.sheet_revision == 2
    assert not [p for p in done.grant_problems if p.path.startswith("classes[")]
    revision, after = reloaded(table, sheet)
    assert revision == 2
    assert {c.subclass_record_key for c in after.classes or ()} == {option.subclass_key}


def test_a_pick_with_a_held_correction_is_refused() -> None:
    """A correction held for the GameMaster writes no field, so it takes no
    subclass pick either."""
    index = real_index()
    state = _established(FIGHTER, 3, DieSize.D10)
    assert state.hit_points is not None
    state = state.model_copy(
        update={
            "hit_points": state.hit_points.model_copy(
                update={"maximum_reduction": state.hit_points.maximum + 5}
            )
        }
    )
    with pytest.raises(InvalidStateError):
        rpg_sheet._full_repair(index, state, None, choose=(PICK,))


def test_a_multiclass_sheet_picks_one_subclass_per_class() -> None:
    index = real_index()
    base = _established(FIGHTER, 3, DieSize.D10)
    (c,) = base.classes or ()
    both = base.model_copy(
        update={
            "classes": (
                c,
                ClassLevel(
                    class_record_key="classes.rogue", level=3, hit_die=DieSize.D8
                ),
            ),
            "level_history": (FIGHTER,) * 3 + ("classes.rogue",) * 3,
        }
    )
    keys = {
        o.key for ch in advancement.subclass_choices(index, both) for o in ch.options
    }
    assert keys == {PICK, "subclass_pick:classes.rogue:classes.rogue.thief"}
    after, told, _ = advancement.subclass_chosen(index, both, tuple(sorted(keys)))
    assert {cl.subclass_record_key for cl in after.classes or ()} == {
        CHAMPION,
        "classes.rogue.thief",
    }
    assert len(told) == 2
