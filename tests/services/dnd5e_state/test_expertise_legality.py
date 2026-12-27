"""CRD Issue 15d (#231) AC2: an Expertise choice not made is an omitted grant.

``ExpertiseChoiceFact`` (C25) gives Rogue 1 and 6 two Expertise each, Bard 2
and 9 two, Ranger 2 (Deft Explorer) one, Ranger 9 two and Wizard 2 (Scholar)
one from its list, each in a skill the character is proficient in. An
over-count, a skill without proficiency and a repeat were already refused
(``grants.skill_proficiency``); a choice left unmade was accepted. Setup now
names it, Accept stores nothing until it is made, a stored sheet picks it
through the ordinary repair (preview, confirm, stale, reload), and a level
gain is not refused for an omission the sheet already had.
"""

from __future__ import annotations

from collections.abc import Callable

import pytest

from afterworlds.api import rpg_sheet as seam
from afterworlds.ingestion.mechanical.representation import DieSize, Skill
from afterworlds.models.dnd5e_state import (
    Dnd5eCharacterState,
    GrantSource,
    HitPointGain,
    HitPoints,
    SkillGrant,
)
from afterworlds.models.enums import RpgSetupPhase
from afterworlds.persistence.crud.session_state import get_rpg_session_state_by_story
from afterworlds.pipeline.rpg import grants
from afterworlds.pipeline.rpg import proficiency_legality as pl
from afterworlds.services import rpg_setup
from afterworlds.services.dnd5e_state.store import get_character
from tests.services.dnd5e_state.builders import (
    legal_character,
    other_choices,
    real_index,
)
from tests.services.dnd5e_state.conftest import NOW, Table
from tests.services.dnd5e_state.test_sheet_advancement import advance, with_xp
from tests.services.dnd5e_state.test_sheet_proficiencies import (
    _changed,
    _edit,
    _propose,
    _setup_story,
)
from tests.services.dnd5e_state.test_sheet_repair import (
    api_refused,
    in_story,
    reloaded,
    review,
)
from tests.services.dnd5e_state.test_sheet_revision import candidate_problems, seeded

Seeder = Callable[..., None]
ROGUE = "classes.rogue"
EXPERTISE = GrantSource(record_key=f"{ROGUE}.expertise", component_key="expertise")
UNMADE = (
    "missing_state at skill_proficiencies: classes.rogue.expertise/expertise "
    "offers 2 Expertise choice(s); 0 recorded, choose 2 more"
)


def _built(class_key: str, level: int, die: DieSize) -> Dnd5eCharacterState:
    """A legal character of *class_key* (Constitution 13) with its Hit Point
    evidence (level 1, then fixed) and the maximum it states."""
    state = legal_character(real_index(), class_key, level, hit_die=die)
    fixed = {DieSize.D6: 4, DieSize.D8: 5, DieSize.D10: 6}[die]
    maximum = int(die.value[1:]) + 1 + (level - 1) * (fixed + 1)
    return state.model_copy(
        update={
            "hit_point_gains": (
                HitPointGain(method="level_1"),
                *(HitPointGain(method="fixed") for _ in range(level - 1)),
            ),
            "hit_points": HitPoints(current=maximum, maximum=maximum, temporary=0),
        }
    )


def _rogue() -> Dnd5eCharacterState:
    """A legal Rogue 1, its two Expertise made."""
    return _built(ROGUE, 1, DieSize.D8)


def _unmade(state: Dnd5eCharacterState) -> Dnd5eCharacterState:
    return state.model_copy(
        update={
            "skill_proficiencies": tuple(
                g for g in state.skill_proficiencies or () if not g.expertise
            )
        }
    )


def test_the_legal_rogue_records_two_expertise_in_skills_it_is_proficient_in() -> None:
    state = _rogue()
    plain = {g.skill for g in state.skill_proficiencies or () if not g.expertise}
    expert = [g for g in state.skill_proficiencies or () if g.expertise]
    assert [g.source for g in expert] == [EXPERTISE, EXPERTISE]
    assert {g.skill for g in expert} <= plain
    assert pl.grant_failures(real_index(), state) == ()


@pytest.mark.parametrize(
    ("class_key", "level", "die", "source", "count"),
    [
        (ROGUE, 1, DieSize.D8, "classes.rogue.expertise/expertise", 2),
        ("classes.bard", 2, DieSize.D8, "classes.bard.expertise/expertise", 2),
        ("classes.ranger", 2, DieSize.D10, "classes.ranger.deft_explorer/expertise", 1),
        ("classes.wizard", 2, DieSize.D6, "classes.wizard.scholar/scholar", 1),
    ],
)
def test_setup_names_each_unmade_expertise(
    table: Table,
    srd_content: Seeder,
    class_key: str,
    level: int,
    die: DieSize,
    source: str,
    count: int,
) -> None:
    """Every class whose level 1 or 2 gives Expertise, through setup's
    candidate validation (what Accept re-runs). The made sheet names none."""
    seeded(table, srd_content)
    made = _built(class_key, level, die)

    def named(state: Dnd5eCharacterState) -> list[str]:
        return [p for p in candidate_problems(table, state) if "Expertise" in p]

    assert named(made) == []
    assert named(_unmade(made)) == [
        f"missing_state at skill_proficiencies: {source} offers {count} Expertise "
        f"choice(s); 0 recorded, choose {count} more"
    ]


def test_setup_still_refuses_invented_expertise(
    table: Table, srd_content: Seeder
) -> None:
    """The invented half is unchanged: a third pick, and one in a skill the
    Rogue is not proficient in, are named."""
    seeded(table, srd_content)
    state = _rogue()
    plain = [g for g in state.skill_proficiencies or () if not g.expertise]
    expert = [g for g in state.skill_proficiencies or () if g.expertise]
    spare = next(g.skill for g in plain if g.skill not in {e.skill for e in expert})
    third = pl.with_grants(
        state, (SkillGrant(skill=spare, expertise=True, source=EXPERTISE),)
    )
    assert any(
        "entitles 2 Expertise choice(s); the character records 3" in p
        for p in candidate_problems(table, third)
    )
    held = {g.skill for g in plain}
    other = next(s for s in Skill if s not in held)
    untrained = pl.with_grants(
        _unmade(state),
        (
            expert[0],
            SkillGrant(skill=other, expertise=True, source=EXPERTISE),
        ),
    )
    assert any(
        f"Expertise in {other.value} requires proficiency" in p
        for p in candidate_problems(table, untrained)
    )


def test_accept_refuses_an_unmade_expertise_and_stores_the_made_one(
    table: Table, srd_content: Seeder
) -> None:
    """Creation end to end: the GM's Rogue candidate without Expertise shows
    the omission and Accept stores nothing; the candidate with its two picks
    is accepted, and both survive reload as the play reader's Expertise."""
    seeded(table, srd_content)
    story, node = _setup_story(table)
    legal = _rogue()
    bad = _propose(table, story, node, _unmade(legal))
    assert bad.problems == [UNMADE]
    with pytest.raises(rpg_setup.SetupInvalidError), table.factory() as s, s.begin():
        rpg_setup.accept_character(s, story, bad.revision, now=NOW)
    with table.factory() as s:
        rpg = get_rpg_session_state_by_story(s, story)
        assert rpg is not None
        assert rpg.setup_phase is RpgSetupPhase.CHARACTER_CREATION
        sheet = rpg.character_sheet_id
        assert get_character(s, sheet) is None
    good = _propose(table, story, node, legal)
    assert good.problems == []
    with table.factory() as s, s.begin():
        rpg_setup.accept_character(s, story, good.revision, now=NOW)
    revision, state = reloaded(table, sheet)
    assert revision == 1
    assert state.skill_proficiencies == legal.skill_proficiencies
    for g in state.skill_proficiencies or ():
        if g.expertise:
            assert grants.skill_proficiency(real_index(), state, g.skill) == (
                2,
                f"{ROGUE}.expertise/expertise",
            )


def test_a_stored_rogue_picks_its_expertise_through_the_sheet(
    table: Table, srd_content: Seeder
) -> None:
    """Repair end to end through the API seam: named, offered only on
    skills the Rogue is proficient in, a partial or unoffered pick refused
    unwritten, previewed with nothing written, confirmed as one revision
    changing only the skill field, a repeat refused as stale, and reloaded."""
    old = _unmade(_rogue())
    story, sheet = in_story(table, srd_content, old)
    view = seam.read_sheet_view(table.factory, story)
    assert [p.detail for p in view.grant_problems] == [UNMADE.split(": ", 1)[1]]
    (choice,) = other_choices(view.grant_choices)
    assert (choice.source, choice.kind, choice.remaining) == (
        "classes.rogue.expertise/expertise",
        "expertise",
        2,
    )
    plain = {g.skill.value for g in old.skill_proficiencies or ()}
    offered = {o.label.removesuffix(" Expertise") for o in choice.options}
    assert offered == plain
    first, second = choice.options[:2]
    # A choice is made whole: one of two would leave a new unmade failure.
    assert api_refused(table, story, _edit(1, choose=(first.key,))) == (
        422,
        "validation_failed",
    )
    untrained = next(s for s in Skill if s.value not in plain)
    stray = pl.grant_key(SkillGrant(skill=untrained, expertise=True, source=EXPERTISE))
    assert api_refused(table, story, _edit(1, choose=(first.key, stray))) == (
        422,
        "validation_failed",
    )
    body = _edit(1, choose=(first.key, second.key), confirm=False)
    preview = seam.run_sheet_repair(table.factory, story, body)
    assert preview.proposal is not None
    assert [g for g in preview.proposal.grants if "Expertise" in g] == [
        f"{first.label} from classes.rogue.expertise/expertise chosen",
        f"{second.label} from classes.rogue.expertise/expertise chosen",
    ]
    assert reloaded(table, sheet) == (1, old)
    confirmed = body.model_copy(update={"confirm": True})
    done = seam.run_sheet_repair(table.factory, story, confirmed)
    assert done.sheet_revision == 2 and done.grant_problems == []
    assert api_refused(table, story, confirmed) == (409, "sheet_revision_stale")
    revision, state = reloaded(table, sheet)
    assert revision == 2
    assert _changed(old, state) == {"skill_proficiencies"}
    assert pl.grant_failures(real_index(), state) == ()
    picked = {
        g.skill.value
        for g in state.skill_proficiencies or ()
        if g.expertise and g.source == EXPERTISE
    }
    assert picked == {
        first.label.removesuffix(" Expertise"),
        second.label.removesuffix(" Expertise"),
    }
    assert review(table, story).choices == ()


def test_a_refused_expertise_is_removed_and_replaced_in_one_request(
    table: Table, srd_content: Seeder
) -> None:
    """A stored Rogue whose second Expertise is in a skill it is not
    proficient in: the pick is listed for removal, the slot it leaves is
    offered with every proficient skill but the one already taken, removal
    alone is refused (it would leave the choice unmade), and removing it
    with a replacement is one revision."""
    legal = _rogue()
    plain = [g for g in legal.skill_proficiencies or () if not g.expertise]
    kept = next(g for g in legal.skill_proficiencies or () if g.expertise)
    untrained = next(s for s in Skill if s not in {g.skill for g in plain})
    bad = SkillGrant(skill=untrained, expertise=True, source=EXPERTISE)
    old = legal.model_copy(update={"skill_proficiencies": (*plain, kept, bad)})
    story, sheet = in_story(table, srd_content, old)
    view = seam.read_sheet_view(table.factory, story)
    (finding,) = view.grant_findings
    assert finding.removable
    assert finding.label.startswith(f"{untrained.value} Expertise from")
    (choice,) = other_choices(view.grant_choices)
    assert choice.remaining == 1
    assert {o.label.removesuffix(" Expertise") for o in choice.options} == {
        g.skill.value for g in plain
    } - {kept.skill.value}
    assert api_refused(table, story, _edit(1, remove=(finding.key,))) == (
        422,
        "validation_failed",
    )
    assert reloaded(table, sheet) == (1, old)
    pick = choice.options[0]
    done = seam.run_sheet_repair(
        table.factory, story, _edit(1, choose=(pick.key,), remove=(finding.key,))
    )
    assert done.sheet_revision == 2 and done.grant_problems == []
    revision, state = reloaded(table, sheet)
    assert revision == 2 and _changed(old, state) == {"skill_proficiencies"}
    assert pl.grant_failures(real_index(), state) == ()


def test_a_stored_rogue_without_expertise_still_gains_rogue_2(
    table: Table, srd_content: Seeder
) -> None:
    """A sheet stored before this check is not refused for what it was: the
    gain is written, and the omission is still named and offered after it.
    (No admitted level gives Expertise: Rogue 6, Bard 2 and 9, Ranger 2 and 9
    and Wizard 2 are refused for their other features, so a gain never newly
    opens one.)"""
    old = with_xp(_unmade(_rogue()), 300)
    story, sheet = in_story(table, srd_content, old)
    gained = advance(table, story, ROGUE)
    assert (gained.level, gained.class_level) == (2, 2)
    revision, state = reloaded(table, sheet)
    assert revision == 2 and state.classes is not None
    assert state.classes[0].level == 2
    assert state.skill_proficiencies == old.skill_proficiencies
    (choice,) = review(table, story).choices
    assert (choice.kind, choice.remaining) == ("expertise", 2)
