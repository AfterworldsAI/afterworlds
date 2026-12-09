"""CRD Issue 15d, AC2 -- proficiencies and training through the owning
paths, on a real database with the recorded C16 records behind the binding:
setup's candidate validation (what Accept re-runs before it writes), the
player's sheet view and repair through the API seam, the revision gate, and
a level gained on a sheet stored before this check.

What is proved: a candidate's omitted, invented and unchosen grants are each
named before anything is written; a choice repeating another source's grant
is shown on the setup candidate as a note that does not block Accept (Owner
Decision A) and survives repair and a level gain; a multiclass candidate is judged
by its initial class's starting traits and the later class's multiclass
traits; a stored sheet's lost provenance and omitted fixed grants are put
right through the player's repair, previewed first, with nothing else moved
and its choices left to the player; and a sheet that carried faults before
is not refused for them when it gains a level. No inventory row closes here.
"""

from __future__ import annotations

from collections.abc import Callable
from uuid import UUID, uuid4

import pytest

from afterworlds.api import rpg_setup as setup_seam
from afterworlds.api import rpg_sheet as seam
from afterworlds.api.dto import RpgCharacterCandidateDTO
from afterworlds.api.story_bootstrap import ensure_mode_session_state
from afterworlds.ingestion.mechanical.representation import AbilityScore, DieSize, Skill
from afterworlds.models.dnd5e_state import (
    ArmorTrainingGrant,
    ClassLevel,
    Dnd5eCharacterState,
    GrantSource,
    HitPointGain,
    OriginSelection,
    SkillGrant,
)
from afterworlds.models.dnd5e_vocabulary import ArmorCategory
from afterworlds.models.enums import IntentType, RpgSetupPhase, StoryMode
from afterworlds.models.node import Node, RpgSetupMetadata
from afterworlds.models.story import Arc, Chapter
from afterworlds.persistence.crud.node import create_node
from afterworlds.persistence.crud.session_state import (
    get_rpg_session_state_by_story,
    update_rpg_session_state,
)
from afterworlds.persistence.crud.story import create_arc, create_chapter
from afterworlds.pipeline.rpg import advancement, grants
from afterworlds.pipeline.rpg import proficiency_legality as pl
from afterworlds.pipeline.rpg.setup_writer import (
    CharacterProposalResult,
    RpgSetupEnvelope,
)
from afterworlds.services import rpg_setup
from afterworlds.services.dnd5e_state.errors import FailureCode, InvalidStateError
from tests.pipeline.rpg.test_proficiency_legality import (
    A_I_M,
    A_S_AT,
    _barbarian_3,
    _twice_skilled,
)
from tests.services.dnd5e_state.builders import (
    complete_character,
    legal_character,
    real_index,
    with_legal_grants,
)
from tests.services.dnd5e_state.conftest import NOW, Table, new_story
from tests.services.dnd5e_state.test_sheet_advancement import advance, events, with_xp
from tests.services.dnd5e_state.test_sheet_repair import (
    corrections,
    in_story,
    reduced,
    reloaded,
    repair,
    request,
    review,
)
from tests.services.dnd5e_state.test_sheet_revision import (
    FIGHTER,
    FIXED,
    LEVEL_1,
    candidate_problems,
    fighter,
    refused,
    seeded,
    stored,
)

Seeder = Callable[..., None]
ROGUE = "classes.rogue"
CORE = GrantSource(record_key=FIGHTER, component_key="core_traits")


def _fighter_rogue() -> Dnd5eCharacterState:
    """A Fighter 1 / Rogue 1 with Constitution 13 and its legal cohort."""
    base = legal_character(real_index(), FIGHTER, 1, hit_die=DieSize.D10)
    state = base.model_copy(
        update={
            "classes": (
                *(base.classes or ()),
                ClassLevel(class_record_key=ROGUE, level=1, hit_die=DieSize.D8),
            ),
            "level_history": (FIGHTER, ROGUE),
            "hit_point_gains": (LEVEL_1, HitPointGain(method="fixed")),
        }
    )
    state = with_legal_grants(real_index(), with_xp(state, 300))
    assert state.hit_points is not None
    return state.model_copy(
        update={
            "hit_points": state.hit_points.model_copy(
                update={"current": 17, "maximum": 17}
            )
        }
    )


def test_setup_names_every_grant_fault_before_accepting(
    table: Table, srd_content: Seeder
) -> None:
    seeded(table, srd_content)
    legal = fighter((LEVEL_1,), 11)
    assert candidate_problems(table, legal) == []
    no_heavy = legal.model_copy(
        update={
            "armor_training": tuple(
                g
                for g in legal.armor_training or ()
                if g.category is not ArmorCategory.HEAVY
            )
        }
    )
    assert candidate_problems(table, no_heavy) == [
        "missing_state at armor_training: classes.fighter/core_traits grants heavy "
        "training, which is not recorded"
    ]
    invented = pl.with_grants(
        legal,
        (
            SkillGrant(
                skill=Skill.ARCANA,
                expertise=False,
                source=GrantSource(record_key=ROGUE, component_key="core_traits"),
            ),
        ),
    )
    (problem,) = candidate_problems(table, invented)
    assert problem.startswith("inconsistent at skill_proficiencies")
    picks = [g for g in legal.skill_proficiencies or () if g.source == CORE]
    unchosen = legal.model_copy(
        update={
            "skill_proficiencies": tuple(
                g for g in legal.skill_proficiencies or () if g != picks[0]
            )
        }
    )
    assert candidate_problems(table, unchosen) == [
        "missing_state at skill_proficiencies: classes.fighter/core_traits offers 2 "
        "skill choice(s); 1 recorded, choose 1 more"
    ]
    # Sage gives History; the Fighter's list offers it again: legal under
    # Owner Decision A, a note to the player rather than a problem.
    repeated = pl.with_grants(
        unchosen, (SkillGrant(skill=Skill.HISTORY, expertise=False, source=CORE),)
    )
    assert candidate_problems(table, repeated) == []


def _setup_story(table: Table) -> tuple[UUID, UUID]:
    """An RPG story in character creation with the package selected, and its
    anchor Node: where a setup Writer turn records a candidate."""
    with table.factory() as s, s.begin():
        story = new_story(s)
        ensure_mode_session_state(s, story, StoryMode.RPG, character_name="Ilse")
        rpg = get_rpg_session_state_by_story(s, story)
        assert rpg is not None
        update_rpg_session_state(
            s, rpg.model_copy(update={"setup_phase": RpgSetupPhase.CHARACTER_CREATION})
        )
        arc = Arc(story_id=story, title="Arc", order=1)
        create_arc(s, arc)
        chapter = Chapter(arc_id=arc.arc_id, title="Chapter", order=1)
        create_chapter(s, chapter)
        node = create_node(
            s,
            Node(
                chapter_id=chapter.chapter_id,
                content="setup",
                intent_type=IntentType.IN_CHARACTER_ACTION,
            ),
        )
        rpg_setup._save_setup(
            s, node.node_id, RpgSetupMetadata(selected_package_uuid=table.package)
        )
    return story, node.node_id


def _propose(
    table: Table, story: UUID, node: UUID, state: Dnd5eCharacterState
) -> RpgCharacterCandidateDTO:
    """The GM's candidate as setup records it, and the player's view of it."""
    envelope = RpgSetupEnvelope(
        schema_version=1,
        gm_text="Here is your character.",
        result=CharacterProposalResult(
            kind="character_proposal",
            path="gm_led",
            character=state.model_dump(mode="json"),
        ),
    )
    with table.factory() as s, s.begin():
        rpg_setup.apply_envelope(
            s,
            story,
            node,
            RpgSetupPhase.CHARACTER_CREATION,
            uuid4(),
            envelope,
            now=NOW,
        )
    with table.factory() as s:
        candidate = setup_seam.build_setup_view(s, story).candidate
    assert candidate is not None
    return candidate


def _choosing(state: Dnd5eCharacterState, skill: Skill) -> Dnd5eCharacterState:
    """*state* with its first Fighter skill pick replaced by *skill*."""
    picks = [g for g in state.skill_proficiencies or () if g.source == CORE]
    return pl.with_grants(
        state.model_copy(
            update={
                "skill_proficiencies": tuple(
                    g for g in state.skill_proficiencies or () if g != picks[0]
                )
            }
        ),
        (SkillGrant(skill=skill, expertise=False, source=CORE),),
    )


def test_a_sage_fighter_sees_a_repeated_history_choice_and_keeps_or_changes_it(
    table: Table, srd_content: Seeder
) -> None:
    """The player's setup surface (Owner Decision A): the candidate shows the
    overlap before Accept without blocking it; a new proposal choosing
    another skill clears it; keeping it, Accept stores both grants with
    their sources, and the sheet reads History once."""
    seeded(table, srd_content)
    story, node = _setup_story(table)
    legal = fighter((LEVEL_1,), 11)
    history = _choosing(legal, Skill.HISTORY)
    note = (
        "Sage already gives History. Choosing History for Fighter spends that "
        "choice and adds no second Proficiency Bonus. Keep it, or choose another "
        "option for Fighter."
    )
    shown = _propose(table, story, node, history)
    assert (shown.problems, shown.notes) == ([], [note])
    with table.factory() as s:
        _, block = rpg_setup.render_setup_block(s, story, node, now=NOW)
    assert f"candidate_note: {note}" in block.splitlines()
    # Choosing again: the note goes.
    other = _propose(table, story, node, _choosing(legal, Skill.SURVIVAL))
    assert (other.problems, other.notes) == ([], [])
    # Keeping it: Accept writes the sheet.
    kept = _propose(table, story, node, history)
    assert kept.notes == [note]
    with table.factory() as s, s.begin():
        rpg_setup.accept_character(s, story, kept.revision, now=NOW)
        rpg = get_rpg_session_state_by_story(s, story)
        assert rpg is not None and rpg.setup_phase is RpgSetupPhase.PLAY_CONFIGURATION
        sheet = rpg.character_sheet_id
    _, state = reloaded(table, sheet)
    assert {
        g.source.record_key
        for g in state.skill_proficiencies or ()
        if g.skill is Skill.HISTORY
    } == {"character_origins.sage", FIGHTER}
    assert grants.skill_proficiency(real_index(), state, Skill.HISTORY) == (1, None)


def test_a_stored_overlap_advances_and_repair_leaves_it(
    table: Table, srd_content: Seeder
) -> None:
    """A Sage Fighter stored with a History choice: the sheet review names
    no grant problem, repair proposes nothing for it, and the sheet gains a
    level with the choice and both sources kept."""
    stored_state = with_xp(_choosing(fighter((LEVEL_1,), 11), Skill.HISTORY), 300)
    story, sheet = in_story(table, srd_content, stored_state)
    found = review(table, story)
    assert found.grant_problems == () and found.proposal is None
    advance(table, story)
    revision, state = reloaded(table, sheet)
    assert revision == 2 and len(state.level_history or ()) == 2
    assert state.skill_proficiencies == stored_state.skill_proficiencies
    assert pl.grant_failures(real_index(), state) == ()


def test_setup_judges_a_multiclass_candidate_by_both_sets_of_traits(
    table: Table, srd_content: Seeder
) -> None:
    seeded(table, srd_content)
    state = _fighter_rogue()
    assert candidate_problems(table, state) == []
    entry = GrantSource(
        record_key=f"{ROGUE}.as_a_multiclass_character",
        component_key="as_a_multiclass_character",
    )
    # The Rogue's starting four skills are its initial class's only.
    starting = pl.with_grants(
        state,
        (
            SkillGrant(
                skill=Skill.STEALTH,
                expertise=False,
                source=GrantSource(record_key=ROGUE, component_key="core_traits"),
            ),
        ),
    )
    assert any(
        "granted to a level-1 classes.rogue only" in p
        for p in candidate_problems(table, starting)
    )
    no_light = state.model_copy(
        update={
            "armor_training": tuple(
                g for g in state.armor_training or () if g.source != entry
            )
        }
    )
    assert candidate_problems(table, no_light) == [
        "missing_state at armor_training: classes.rogue.as_a_multiclass_character/"
        "as_a_multiclass_character grants light training, which is not recorded"
    ]


def _old_fighter() -> Dnd5eCharacterState:
    """A Fighter stored before this check: the Strength save's source lost,
    Heavy armor and Shield training omitted, one skill choice not made, and an
    Intelligence save no source gives. Its Hit Points are legal."""
    legal = fighter((LEVEL_1,), 11)
    picks = [g for g in legal.skill_proficiencies or () if g.source == CORE]
    lost = GrantSource(record_key=FIGHTER)
    return legal.model_copy(
        update={
            "saving_throw_proficiencies": (
                *(
                    (
                        g.model_copy(update={"source": lost})
                        if g.ability is AbilityScore.STRENGTH
                        else g
                    )
                    for g in legal.saving_throw_proficiencies or ()
                ),
                complete_character(real_index(), FIGHTER).saving_throw_proficiencies[0],  # type: ignore[index]
            ),
            "armor_training": tuple(
                g
                for g in legal.armor_training or ()
                if g.category not in (ArmorCategory.HEAVY, ArmorCategory.SHIELD)
            ),
            "skill_proficiencies": tuple(
                g for g in legal.skill_proficiencies or () if g != picks[0]
            ),
        }
    )


def test_a_stored_sheet_is_repaired_through_the_players_path(
    table: Table, srd_content: Seeder
) -> None:
    old = _old_fighter()
    story, sheet = in_story(table, srd_content, old)
    found = review(table, story)
    assert found.problems == ()  # the Hit Point maximum is legal
    assert {(f.code, f.path) for f in found.grant_problems} == {
        (FailureCode.INCONSISTENT, "saving_throw_proficiencies"),
        (FailureCode.MISSING_STATE, "saving_throw_proficiencies"),
        (FailureCode.MISSING_STATE, "armor_training"),
        (FailureCode.MISSING_STATE, "skill_proficiencies"),
    }
    expected = (
        "strength saving throw proficiency: source classes.fighter/- -> "
        "classes.fighter/core_traits",
        "heavy training from classes.fighter/core_traits added",
        "shield training from classes.fighter/core_traits added",
    )
    assert found.proposal is not None and found.proposal.grants == expected
    assert (found.proposal.maximum_from, found.proposal.maximum_to) == (11, 11)
    # Previewed over the seam: shown, nothing written.
    preview = seam.run_sheet_repair(table.factory, story, request(1, confirm=False))
    assert preview.proposal is not None and preview.proposal.grants == list(expected)
    assert {p.path for p in preview.grant_problems} >= {"armor_training"}
    assert reloaded(table, sheet) == (1, old)
    # Confirmed: those grants and nothing else.
    done = seam.run_sheet_repair(table.factory, story, request(1))
    assert done.sheet_revision == 2
    revision, state = reloaded(table, sheet)
    assert revision == 2
    changed = {
        k
        for k in Dnd5eCharacterState.model_fields
        if getattr(state, k) != getattr(old, k)
    }
    assert changed == {"saving_throw_proficiencies", "armor_training"}
    assert {g.category for g in state.armor_training or ()} == set(ArmorCategory)
    # What the sources do not determine is left, and still named: the choice
    # is the player's, the Intelligence save the GameMaster's or the player's.
    left = review(table, story)
    assert {(f.code, f.path) for f in left.grant_problems} == {
        (FailureCode.INCONSISTENT, "saving_throw_proficiencies"),
        (FailureCode.MISSING_STATE, "skill_proficiencies"),
    }
    assert left.proposal is None
    with pytest.raises(InvalidStateError):
        repair(table, story, None, revision=2)
    assert reloaded(table, sheet)[0] == 2


def test_a_sheet_stored_with_faults_still_gains_a_level(
    table: Table, srd_content: Seeder
) -> None:
    """No regression: the faults a sheet already carried do not block a
    level, and the level adds none."""
    old = with_xp(_old_fighter(), 300)
    story, sheet = in_story(table, srd_content, old)
    before = pl.grant_failures(real_index(), old)
    advance(table, story)
    revision, state = reloaded(table, sheet)
    assert revision == 2 and len(state.level_history or ()) == 2
    assert set(pl.grant_failures(real_index(), state)) == set(before)


def test_a_revision_that_adds_a_grant_fault_is_refused_unwritten(
    table: Table, srd_content: Seeder
) -> None:
    legal = fighter((LEVEL_1,), 11)
    sheet = stored(table, srd_content, legal)
    invented = pl.with_grants(
        legal,
        (
            ArmorTrainingGrant(
                category=ArmorCategory.HEAVY,
                source=GrantSource(record_key=ROGUE, component_key="core_traits"),
            ),
        ),
    )
    (failure,) = refused(table, sheet, invented).failures
    assert (failure.code, failure.path) == (FailureCode.INCONSISTENT, "armor_training")
    assert reloaded(table, sheet) == (1, legal)


def test_a_held_correction_writes_no_grant_repair(
    table: Table, srd_content: Seeder
) -> None:
    """A Hit Point correction held for the GameMaster changes no field, so
    the grant repair waits with it: the omitted Heavy training stays named."""
    full = reduced(fighter((LEVEL_1, FIXED), 30, current=25, level=2), 18)
    old = full.model_copy(
        update={
            "armor_training": tuple(
                g
                for g in full.armor_training or ()
                if g.category is not ArmorCategory.HEAVY
            )
        }
    )
    story, sheet = in_story(table, srd_content, old)
    found = review(table, story)
    assert [f.path for f in found.grant_problems] == ["armor_training"]
    assert found.proposal is not None
    assert (found.proposal.held, found.proposal.grants) == (True, ())
    assert repair(table, story, None).held is True
    assert reloaded(table, sheet) == (1, old)
    assert [e[0] for e in corrections(table, story)] == ["held"]
    assert [f.path for f in review(table, story).grant_problems] == ["armor_training"]


def test_a_first_level_in_a_new_class_writes_and_logs_its_entry_grants(
    table: Table, srd_content: Seeder, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Wizard 1 enters Fighter. Fighter 1 is refused in the product (its
    Weapon Mastery choice and unreviewed features), so the refusal is
    patched out to reach the write: no player can do this yet. The sheet
    gains exactly the Fighter's multiclass traits, the ``advanced`` event
    records them, and they survive reload."""
    index = real_index()
    wizard = legal_character(index, "classes.wizard", 1).model_copy(
        update={"hit_point_gains": (LEVEL_1,)}
    )
    reviewed = dict(advancement.REVIEWED_LEVELS)
    reviewed[(FIGHTER, 1)] = frozenset(
        e.entitlement_key for e in index.progression(FIGHTER) if e.level == 1
    )
    monkeypatch.setattr(advancement, "REVIEWED_LEVELS", reviewed)
    monkeypatch.setattr(advancement, "gain_refusal", lambda *_: None)
    story, sheet = in_story(table, srd_content, with_xp(wizard, 300))
    advance(table, story, FIGHTER)
    revision, state = reloaded(table, sheet)
    assert revision == 2 and state.level_history == ("classes.wizard", FIGHTER)
    entry = f"{FIGHTER}.as_a_multiclass_character"
    added = set(pl._recorded(state)) - set(pl._recorded(wizard))
    assert {g.source.record_key for g in added} == {entry}
    assert pl.grant_failures(index, state) == ()
    kind, _, _, payload = events(table, story)[-1]
    assert kind == "advanced"
    assert set(payload["before"]) - {
        "hit_points",
        "hit_point_dice",
        "usage_counters",
    } == {
        "armor_training",
        "weapon_proficiencies",
    }
    logged = {g["source"]["record_key"] for g in payload["after"]["armor_training"]}
    assert entry in logged


def test_a_stored_primal_knowledge_repeat_is_named_and_not_chosen_for(
    table: Table, srd_content: Seeder
) -> None:
    """Through the player's review and repair: a stored Barbarian 3 whose
    Primal Knowledge repeats its level 1 Athletics (classes.md:282) is named
    on that pick; repair, which makes no choice, proposes and writes no
    grant change."""
    barbarian = _barbarian_3(Skill.ATHLETICS)
    story, sheet = in_story(table, srd_content, barbarian)
    found = review(table, story)
    (problem,) = found.grant_problems
    assert (problem.code, problem.path) == (
        FailureCode.INCONSISTENT,
        "skill_proficiencies",
    )
    assert "primal_knowledge gives another skill" in problem.detail
    assert found.proposal is None or found.proposal.grants == ()
    assert reloaded(table, sheet) == (1, barbarian)


def test_a_stored_unlabelled_twice_skilled_sheet_reads_legal(
    table: Table, srd_content: Seeder
) -> None:
    """A stored Human Wizard 4 holding Skilled twice with Acrobatics in each
    (feats.md:57) and no pick citing its selection is read as legal, read
    once in play, and repair assigns no selection."""
    legacy = _twice_skilled(A_S_AT, A_I_M, labelled=False)
    story, sheet = in_story(table, srd_content, legacy)
    found = review(table, story)
    assert found.grant_problems == ()
    assert found.proposal is None or found.proposal.grants == ()
    _, state = reloaded(table, sheet)
    assert state.skill_proficiencies == legacy.skill_proficiencies
    assert grants.skill_proficiency(real_index(), state, Skill.ACROBATICS) == (1, None)


def test_a_proficiency_two_sources_give_is_repaired_and_accepted(
    table: Table, srd_content: Seeder
) -> None:
    """A Criminal Rogue stored with Thieves' Tools from its background only:
    the Rogue's Core Traits give them too. Repair adds that second record
    through the owner path, and setup accepts the sheet holding both
    (nothing refuses a proficiency recorded once per source)."""
    index = real_index()
    criminal = complete_character(index, ROGUE, 1, hit_die=DieSize.D8).model_copy(
        update={"background": OriginSelection(record_key="character_origins.criminal")}
    )
    assert criminal.hit_points is not None
    legal = with_legal_grants(index, criminal).model_copy(
        update={
            "hit_point_gains": (LEVEL_1,),
            # d8 at level 1 plus Constitution 13's +1.
            "hit_points": criminal.hit_points.model_copy(
                update={"current": 9, "maximum": 9}
            ),
        }
    )
    core = GrantSource(record_key=ROGUE, component_key="core_traits")
    old = legal.model_copy(
        update={
            "tool_proficiencies": tuple(
                g for g in legal.tool_proficiencies or () if g.source != core
            )
        }
    )
    story, sheet = in_story(table, srd_content, old)
    found = review(table, story)
    assert found.proposal is not None
    (added,) = found.proposal.grants
    assert "thieves" in added and added.endswith("classes.rogue/core_traits added")
    repair(table, story, None)
    revision, state = reloaded(table, sheet)
    assert revision == 2
    thieves = [
        g for g in state.tool_proficiencies or () if g.component_key == "thieves_tools"
    ]
    assert {g.source.record_key for g in thieves} == {
        "character_origins.criminal",
        ROGUE,
    }
    assert review(table, story).grant_problems == ()
    fields = tuple(f" at {name}:" for name in pl.GRANT_FIELDS)
    found_problems = candidate_problems(table, state)
    assert [p for p in found_problems if any(f in p for f in fields)] == []
