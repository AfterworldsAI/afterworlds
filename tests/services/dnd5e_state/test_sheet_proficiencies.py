"""CRD Issue 15d, AC2 -- proficiencies and training through the owning
paths, on a real database with the recorded C19 records behind the binding:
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
from typing import Any, Literal
from uuid import UUID, uuid4

import pytest

from afterworlds.api import rpg_setup as setup_seam
from afterworlds.api import rpg_sheet as seam
from afterworlds.api.dto import (
    RpgCharacterCandidateDTO,
    RpgGrantOptionDTO,
    RpgSheetRepairRequest,
    RpgSheetViewDTO,
)
from afterworlds.api.story_bootstrap import ensure_mode_session_state
from afterworlds.ingestion.mechanical.representation import AbilityScore, DieSize, Skill
from afterworlds.models.dnd5e_state import (
    ArmorTrainingGrant,
    ClassLevel,
    Dnd5eCharacterState,
    GrantSource,
    HitPointDicePool,
    HitPointGain,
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
from afterworlds.services import rpg_setup, rpg_sheet
from afterworlds.services.dnd5e_state.errors import FailureCode, InvalidStateError
from tests.pipeline.rpg.test_proficiency_legality import (
    A_I_M,
    A_S_AT,
    _barbarian_3,
    _rogue_barbarian,
    _twice_skilled,
)
from tests.services.dnd5e_state.builders import (
    complete_character,
    legal_character,
    real_index,
    rebackgrounded,
    with_expertise,
    with_legal_grants,
)
from tests.services.dnd5e_state.conftest import NOW, Table, new_story
from tests.services.dnd5e_state.test_sheet_advancement import advance, events, with_xp
from tests.services.dnd5e_state.test_sheet_repair import (
    api_refused,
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


def _grant_choices(view: Any) -> list[Any]:
    """The view's proficiency choices, without a Fighter's unchosen style
    (C26 offers it beside them; ``test_fighting_style`` covers it) or the
    builders' unrecorded background increase (``test_m1_feat_legality``)."""
    return [
        c
        for c in view.grant_choices
        if not any(
            o.key.startswith(("fighting_style:", "feat_legality:")) for o in c.options
        )
    ]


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
            "hit_point_dice": (
                *(base.hit_point_dice or ()),
                HitPointDicePool(die=DieSize.D8, total=1, expended=0),
            ),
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
    table: Table,
    story: UUID,
    node: UUID,
    state: Dnd5eCharacterState,
    path: Literal["gm_led", "completed_sheet"] = "gm_led",
) -> RpgCharacterCandidateDTO:
    """The GM's candidate as setup records it, and the player's view of it.
    ``gm_led`` states the Sojourner's all-gold starting-equipment pick (C28
    asks for one), the sheet's coins its exact change; ``completed_sheet``: a
    sheet stating no starting equipment is not asked for it."""
    from tests.services.dnd5e_state.test_companion_bind import all_gold

    picked: dict[str, object] | None = None
    if path == "gm_led":
        state, picked = all_gold(state)
    envelope = RpgSetupEnvelope(
        schema_version=1,
        gm_text="Here is your character.",
        result=CharacterProposalResult(
            kind="character_proposal",
            path=path,
            # The method the Sojourner stated (setup prompt v5): results they
            # rolled and supplied, unless the sheet states its own.
            character=(
                state
                if state.ability_score_method
                else state.model_copy(update={"ability_score_method": "rolled"})
            ).model_dump(mode="json"),
            starting_equipment=picked,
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

    def notes(found: Any) -> list[str]:  # the unchosen style and increase too
        return [
            n
            for n in found.notes
            if "fighting_style" not in n and "ability score increase" not in n
        ]

    shown = _propose(table, story, node, history)
    assert (shown.problems, notes(shown)) == ([], [note])
    with table.factory() as s:
        _, block = rpg_setup.render_setup_block(s, story, node, now=NOW)
    assert f"candidate_note: {note}" in block.splitlines()
    # Choosing again: the note goes.
    other = _propose(table, story, node, _choosing(legal, Skill.SURVIVAL))
    assert (other.problems, notes(other)) == ([], [])
    # Keeping it: Accept writes the sheet.
    kept = _propose(table, story, node, history)
    assert notes(kept) == [note]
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
    # Fighter's Weapon Mastery (three kinds) is chosen with the gain.
    picks = tuple(f"equipment.weapons.{k}" for k in ("club", "dagger", "mace"))
    advance(table, story, FIGHTER, weapon_mastery=picks)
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
        "choices",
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
    if found.proposal is not None:  # a Hit Point repair may still apply
        repair(table, story, None)
    _, state = reloaded(table, sheet)
    assert state.skill_proficiencies == barbarian.skill_proficiencies
    assert [p.detail for p in review(table, story).grant_problems] == [problem.detail]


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
    criminal = rebackgrounded(
        index,
        complete_character(index, ROGUE, 1, hit_die=DieSize.D8),
        "character_origins.criminal",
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


# ---------------------------------------------------------------------------
# The player's own picks and removals (#231, AC2 player-facing repair)
# ---------------------------------------------------------------------------


def _edit(
    revision: int,
    *,
    choose: tuple[str, ...] = (),
    remove: tuple[str, ...] = (),
    confirm: bool = True,
) -> RpgSheetRepairRequest:
    return RpgSheetRepairRequest(
        expected_sheet_revision=revision,
        choose=list(choose),
        remove=list(remove),
        confirm=confirm,
    )


def _option(view: RpgSheetViewDTO, label: str) -> RpgGrantOptionDTO:
    (choice,) = _grant_choices(view)
    return next(o for o in choice.options if o.label == label)


def _changed(before: Dnd5eCharacterState, after: Dnd5eCharacterState) -> set[str]:
    return {
        k
        for k in Dnd5eCharacterState.model_fields
        if getattr(after, k) != getattr(before, k)
    }


def _no_evidence_fighter() -> Dnd5eCharacterState:
    """A level 2 Fighter with no Hit Point evidence (its maximum cannot be
    established), Heavy training omitted and one skill choice unmade."""
    full = fighter(None, 7, level=2)
    picks = [g for g in full.skill_proficiencies or () if g.source == CORE]
    return full.model_copy(
        update={
            "armor_training": tuple(
                g
                for g in full.armor_training or ()
                if g.category is not ArmorCategory.HEAVY
            ),
            "skill_proficiencies": tuple(
                g for g in full.skill_proficiencies or () if g != picks[0]
            ),
        }
    )


def test_grants_are_repaired_and_chosen_without_hit_point_evidence(
    table: Table, srd_content: Seeder
) -> None:
    """The grant repair no longer waits on Hit Point provenance: a sheet
    recording no evidence gets its omitted training and the player's pick,
    and its Hit Points, evidence and every other field stay as stored."""
    old = _no_evidence_fighter()
    story, sheet = in_story(table, srd_content, old)
    view = seam.read_sheet_view(table.factory, story)
    assert [p.code for p in view.problems] == ["missing_state"]
    assert len(view.asks) == 2  # the evidence is still asked for
    assert view.proposal is not None
    assert (view.proposal.maximum_from, view.proposal.maximum_to) == (7, 7)
    assert view.proposal.grants == [
        "heavy training from classes.fighter/core_traits added"
    ]
    (choice,) = _grant_choices(view)
    assert (choice.source, choice.kind, choice.remaining) == (
        "classes.fighter/core_traits",
        "skill",
        1,
    )
    # Bounded to the Fighter's list, less what this choice already took.
    taken = {g.skill.value for g in old.skill_proficiencies or () if g.source == CORE}
    assert {o.label.removesuffix(" proficiency") for o in choice.options} == {
        "acrobatics",
        "animal_handling",
        "athletics",
        "history",
        "insight",
        "intimidation",
        "persuasion",
        "perception",
        "survival",
    } - taken
    pick = next(o for o in choice.options if o.overlap is None)
    # Previewed: shown, nothing written.
    preview = seam.run_sheet_repair(
        table.factory, story, _edit(1, choose=(pick.key,), confirm=False)
    )
    assert preview.proposal is not None
    assert preview.proposal.grants == [
        "heavy training from classes.fighter/core_traits added",
        f"{pick.label} from classes.fighter/core_traits chosen",
    ]
    assert preview.proposal.warnings == []
    assert reloaded(table, sheet) == (1, old)
    done = seam.run_sheet_repair(table.factory, story, _edit(1, choose=(pick.key,)))
    assert done.sheet_revision == 2
    revision, state = reloaded(table, sheet)
    assert revision == 2
    assert _changed(old, state) == {"armor_training", "skill_proficiencies"}
    assert state.hit_points == old.hit_points and state.hit_point_gains is None
    assert done.grant_problems == [] and _grant_choices(done) == []
    assert len(done.asks) == 2 and done.problems  # still the player's to supply
    # The same request again is a typed conflict, and writes nothing.
    assert api_refused(table, story, _edit(1, choose=(pick.key,))) == (
        409,
        "sheet_revision_stale",
    )
    assert reloaded(table, sheet)[0] == 2


def test_a_pick_or_removal_the_view_did_not_offer_is_refused_unwritten(
    table: Table, srd_content: Seeder
) -> None:
    old = _old_fighter()
    story, sheet = in_story(table, srd_content, old)
    view = seam.read_sheet_view(table.factory, story)
    offered = _option(view, "athletics proficiency")
    # Not on the Fighter's list: not offered, so not taken.
    stealth = pl.grant_key(
        SkillGrant(skill=Skill.STEALTH, expertise=False, source=CORE)
    )
    assert stealth not in {o.key for c in view.grant_choices for o in c.options}
    # A valid grant is not the player's to remove.
    valid = pl.grant_key((old.skill_proficiencies or ())[0])
    for body in (
        _edit(1, choose=(stealth,)),
        _edit(1, remove=(valid,)),
        _edit(1, choose=(offered.key, offered.key)),
    ):
        assert api_refused(table, story, body) == (422, "validation_failed")
    assert api_refused(table, story, _edit(2, choose=(offered.key,))) == (
        409,
        "sheet_revision_stale",
    )
    assert reloaded(table, sheet) == (1, old)


def test_a_choice_is_made_whole_or_not_at_all(
    table: Table, srd_content: Seeder
) -> None:
    """Both Fighter picks unmade: one pick alone would leave a different
    unmade-choice failure, which a revision may not add, so it is refused
    unwritten; both picks are taken."""
    legal = fighter((LEVEL_1,), 11)
    old = legal.model_copy(
        update={
            "skill_proficiencies": tuple(
                g for g in legal.skill_proficiencies or () if g.source != CORE
            )
        }
    )
    story, sheet = in_story(table, srd_content, old)
    view = seam.read_sheet_view(table.factory, story)
    (choice,) = _grant_choices(view)
    assert choice.remaining == 2
    one, two = [o.key for o in choice.options if o.overlap is None][:2]
    assert api_refused(table, story, _edit(1, choose=(one,))) == (
        422,
        "validation_failed",
    )
    assert reloaded(table, sheet) == (1, old)
    seam.run_sheet_repair(table.factory, story, _edit(1, choose=(one, two)))
    revision, state = reloaded(table, sheet)
    assert revision == 2 and _changed(old, state) == {"skill_proficiencies"}
    assert review(table, story).grant_problems == ()


def test_a_pick_recorded_twice_is_replaced_in_one_request(
    table: Table, srd_content: Seeder
) -> None:
    """Both Fighter picks are the same skill. The repeat is listed for
    removal and its slot is offered as an open choice, so one request
    removes it and picks another; removing it alone is refused at preview,
    as confirming would be (it would leave an unmade choice)."""
    legal = fighter((LEVEL_1,), 11)
    picks = [g for g in legal.skill_proficiencies or () if g.source == CORE]
    old = legal.model_copy(
        update={
            "skill_proficiencies": tuple(
                g if g != picks[1] else picks[0]
                for g in legal.skill_proficiencies or ()
            )
        }
    )
    story, sheet = in_story(table, srd_content, old)
    view = seam.read_sheet_view(table.factory, story)
    findings = {f.key for f in view.grant_findings}
    assert findings == {pl.grant_key(picks[0])}
    (repeat,) = findings
    (choice,) = _grant_choices(view)
    assert choice.remaining == 1
    pick = next(o for o in choice.options if o.overlap is None)
    for confirm in (False, True):
        assert api_refused(
            table, story, _edit(1, remove=(repeat,), confirm=confirm)
        ) == (422, "validation_failed")
    preview = seam.run_sheet_repair(
        table.factory,
        story,
        _edit(1, choose=(pick.key,), remove=(repeat,), confirm=False),
    )
    assert preview.proposal is not None and reloaded(table, sheet) == (1, old)
    seam.run_sheet_repair(
        table.factory, story, _edit(1, choose=(pick.key,), remove=(repeat,))
    )
    revision, state = reloaded(table, sheet)
    assert revision == 2 and _changed(old, state) == {"skill_proficiencies"}
    assert review(table, story).grant_problems == ()


def test_a_pick_another_source_gives_is_warned_then_kept_with_both_sources(
    table: Table, srd_content: Seeder
) -> None:
    """Owner option A: the Sage background gives History and the Fighter's
    list offers it. The option and the preview warn; the player may go back
    and pick another, or confirm: both grants stay, each with its source,
    and the proficiency counts once."""
    old = _old_fighter()
    story, sheet = in_story(table, srd_content, old)
    history = _option(seam.read_sheet_view(table.factory, story), "history proficiency")
    assert history.overlap is not None
    assert "character_origins.sage/skill_proficiencies already gives" in (
        history.overlap
    )
    preview = seam.run_sheet_repair(
        table.factory, story, _edit(1, choose=(history.key,), confirm=False)
    )
    assert preview.proposal is not None
    assert preview.proposal.warnings == [history.overlap]
    assert reloaded(table, sheet) == (1, old)
    done = seam.run_sheet_repair(table.factory, story, _edit(1, choose=(history.key,)))
    assert done.sheet_revision == 2 and done.grant_overlaps == [history.overlap]
    _, state = reloaded(table, sheet)
    assert {
        g.source.record_key
        for g in state.skill_proficiencies or ()
        if g.skill is Skill.HISTORY
    } == {"character_origins.sage", FIGHTER}
    assert grants.skill_proficiency(real_index(), state, Skill.HISTORY) == (1, None)
    # Only the invented save is left, and it is still named.
    assert [(p.code, p.path) for p in done.grant_problems] == [
        ("inconsistent", "saving_throw_proficiencies")
    ]


def test_an_invented_grant_is_removed_only_when_the_player_names_it(
    table: Table, srd_content: Seeder
) -> None:
    """The Intelligence save no held source gives: listed with the evidence
    that would establish it (none recorded, no override invented), kept by
    every request that does not name it, and removed, previewed first, when
    the player does. The lost Strength save is the repair's, not listed."""
    old = _old_fighter()
    story, sheet = in_story(table, srd_content, old)
    view = seam.read_sheet_view(table.factory, story)
    (finding,) = view.grant_findings
    assert finding.removable and "intelligence saving throw" in finding.label
    assert "recorded GameMaster ruling" in finding.evidence
    athletics = _option(view, "athletics proficiency")
    preview = seam.run_sheet_repair(
        table.factory,
        story,
        _edit(1, choose=(athletics.key,), remove=(finding.key,), confirm=False),
    )
    assert preview.proposal is not None
    removed = [g for g in preview.proposal.grants if g.endswith(" removed")]
    assert removed == [f"{finding.label} removed"]
    assert reloaded(table, sheet) == (1, old)
    done = seam.run_sheet_repair(
        table.factory, story, _edit(1, choose=(athletics.key,), remove=(finding.key,))
    )
    assert done.grant_problems == [] and done.grant_findings == []
    revision, state = reloaded(table, sheet)
    assert revision == 2
    assert _changed(old, state) == {
        "saving_throw_proficiencies",
        "armor_training",
        "skill_proficiencies",
    }
    assert {g.ability for g in state.saving_throw_proficiencies or ()} == {
        AbilityScore.STRENGTH,
        AbilityScore.CONSTITUTION,
    }


def test_a_primal_knowledge_repeat_is_replaced_through_the_players_repair(
    table: Table, srd_content: Seeder
) -> None:
    """classes.md:282, through the ordinary repair: the repeated Athletics is
    listed for removal and Primal Knowledge's choice is offered without the
    level 1 picks. A pick beside the repeat is refused unwritten; removing
    it and picking Survival in one request is previewed, then written."""
    old = _barbarian_3(Skill.ATHLETICS)
    story, sheet = in_story(table, srd_content, old)
    view = seam.read_sheet_view(table.factory, story)
    (finding,) = view.grant_findings
    assert finding.removable and finding.label.startswith("athletics proficiency")
    (choice,) = _grant_choices(view)
    assert choice.source == "classes.barbarian.primal_knowledge/primal_knowledge"
    labels = {o.label for o in choice.options}
    assert "athletics proficiency" not in labels
    survival = _option(view, "survival proficiency")
    assert api_refused(table, story, _edit(1, choose=(survival.key,))) == (
        422,
        "validation_failed",
    )
    body = _edit(1, choose=(survival.key,), remove=(finding.key,), confirm=False)
    preview = seam.run_sheet_repair(table.factory, story, body)
    assert preview.proposal is not None
    assert [g for g in preview.proposal.grants if "primal_knowledge" in g] == [
        f"{finding.label} removed",
        "survival proficiency from "
        "classes.barbarian.primal_knowledge/primal_knowledge chosen",
    ]
    assert reloaded(table, sheet) == (1, old)
    done = seam.run_sheet_repair(
        table.factory, story, body.model_copy(update={"confirm": True})
    )
    assert done.sheet_revision == 2 and done.grant_problems == []
    _, state = reloaded(table, sheet)
    assert {
        g.skill
        for g in state.skill_proficiencies or ()
        if g.source.record_key == "classes.barbarian.primal_knowledge"
    } == {Skill.SURVIVAL}


def _skill_problems(table: Table, state: Dnd5eCharacterState) -> list[str]:
    return [p for p in candidate_problems(table, state) if "skill_proficiencies" in p]


def test_owner_decision_b_at_setup(table: Table, srd_content: Seeder) -> None:
    """Owner Decision B through setup's candidate validation (what Accept
    re-runs before writing): a Soldier Barbarian 3 whose Primal Knowledge
    takes the Soldier's Athletics is refused before anything is written; an
    untrained Survival is accepted; and a Rogue entered after Barbarian 3
    may take Primal Knowledge's skill again, legal and noted (Decision A)."""
    seeded(table, srd_content)
    soldier = "character_origins.soldier"
    (problem,) = _skill_problems(table, _barbarian_3(Skill.ATHLETICS, soldier))
    assert problem.startswith("inconsistent at skill_proficiencies")
    assert "already given by character_origins.soldier/" in problem
    assert _skill_problems(table, _barbarian_3(Skill.SURVIVAL, soldier)) == []
    barbarian = ("classes.barbarian",) * 3
    later = _rogue_barbarian((*barbarian, ROGUE), Skill.INTIMIDATION)
    assert _skill_problems(table, later) == []
    assert pl.overlap_notes(real_index(), later) != ()
    earlier = _rogue_barbarian((ROGUE, *barbarian), Skill.INTIMIDATION)
    (problem,) = _skill_problems(table, earlier)
    assert "already given by classes.rogue/core_traits" in problem


def test_owner_decision_b_through_the_players_repair(
    table: Table, srd_content: Seeder
) -> None:
    """Owner Decision B on stored sheets, through the ordinary repair. A
    Soldier Barbarian 3 whose Primal Knowledge took the Soldier's Athletics:
    that pick is listed for removal, Athletics is not offered, and removing
    it with Survival in one request is written. A Barbarian 3 / Rogue 1
    (Rogue entered after Barbarian 3) whose Rogue choice is still open is
    offered Primal Knowledge's Intimidation with the overlap warning, and
    taking it is written with no problem: a later pickup is legal and does
    not make Primal Knowledge wrong."""
    old = _barbarian_3(Skill.ATHLETICS, "character_origins.soldier")
    story, sheet = in_story(table, srd_content, old)
    view = seam.read_sheet_view(table.factory, story)
    (finding,) = view.grant_findings
    assert finding.removable and finding.label.startswith("athletics proficiency")
    assert "athletics proficiency" not in {
        o.label for c in view.grant_choices for o in c.options
    }
    survival = _option(view, "survival proficiency")
    done = seam.run_sheet_repair(
        table.factory, story, _edit(1, choose=(survival.key,), remove=(finding.key,))
    )
    assert done.sheet_revision == 2 and done.grant_problems == []
    _, state = reloaded(table, sheet)
    assert {
        (g.source.record_key, g.skill)
        for g in state.skill_proficiencies or ()
        if g.skill in {Skill.ATHLETICS, Skill.SURVIVAL}
    } == {
        ("character_origins.soldier", Skill.ATHLETICS),
        ("classes.barbarian.primal_knowledge", Skill.SURVIVAL),
    }

    entry = f"{ROGUE}.as_a_multiclass_character"
    full = _rogue_barbarian((*("classes.barbarian",) * 3, ROGUE), Skill.STEALTH)
    assert full.ability_scores is not None
    # The Rogue's Expertise is re-made after the entry pick is opened, so
    # it rests on the skills left and only the entry choice stays open.
    open_rogue = full.model_copy(
        update={
            "skill_proficiencies": tuple(
                g
                for g in full.skill_proficiencies or ()
                if g.source.record_key != entry and not g.expertise
            ),
            # Legal entry into Rogue: Barbarian's Strength 13 and a d8 for it.
            "ability_scores": full.ability_scores.model_copy(update={"strength": 13}),
            "hit_point_dice": (
                *(full.hit_point_dice or ()),
                HitPointDicePool(die=DieSize.D8, total=1, expended=0),
            ),
        }
    )
    open_rogue = with_expertise(real_index(), open_rogue)
    story, sheet = in_story(table, srd_content, open_rogue)
    view = seam.read_sheet_view(table.factory, story)
    assert view.grant_findings == []
    (choice,) = _grant_choices(view)
    assert choice.source.startswith(entry)
    intimidation = _option(view, "intimidation proficiency")
    assert intimidation.overlap is not None
    done = seam.run_sheet_repair(
        table.factory, story, _edit(1, choose=(intimidation.key,))
    )
    assert done.sheet_revision == 2 and done.grant_problems == []
    _, state = reloaded(table, sheet)
    assert {
        g.source.record_key
        for g in state.skill_proficiencies or ()
        if g.skill is Skill.INTIMIDATION
    } == {entry, "classes.barbarian.primal_knowledge"}


def test_a_second_skilled_selection_is_completed_and_a_repeat_removed_by_choice(
    table: Table, srd_content: Seeder
) -> None:
    """feats.md:57, through the ordinary repair. A second Skilled selection
    one pick short may take Stealth, which the first took: offered and
    previewed with the warning, then written citing no selection. A sheet
    whose first selection repeats Acrobatics lists each selection's
    Acrobatics by the choice it cites, and removing the first's repeat with
    a replacement leaves the second's standing."""
    short = _twice_skilled(A_S_AT, A_I_M[1:])
    story, sheet = in_story(table, srd_content, short)
    view = seam.read_sheet_view(table.factory, story)
    stealth = _option(view, "stealth proficiency")
    assert stealth.overlap is not None and "another feats.skilled/skilled" in (
        stealth.overlap
    )
    assert "insight proficiency" not in {o.label for o in view.grant_choices[0].options}
    preview = seam.run_sheet_repair(
        table.factory, story, _edit(1, choose=(stealth.key,), confirm=False)
    )
    assert preview.proposal is not None
    assert preview.proposal.warnings == [stealth.overlap]
    seam.run_sheet_repair(table.factory, story, _edit(1, choose=(stealth.key,)))
    revision, state = reloaded(table, sheet)
    assert revision == 2 and review(table, story).grant_problems == ()
    assert [
        g.source.choice_id
        for g in state.skill_proficiencies or ()
        if g.skill is Skill.STEALTH
    ] == ["skilled-1", None]

    repeat = _twice_skilled((Skill.ACROBATICS, Skill.ACROBATICS, Skill.STEALTH), A_I_M)
    story, sheet = in_story(table, srd_content, repeat)
    view = seam.read_sheet_view(table.factory, story)
    acrobatics = [f for f in view.grant_findings if f.label.startswith("acrobatics")]
    assert sorted(f.label for f in acrobatics) == [
        "acrobatics proficiency from feats.skilled/skilled (choice skilled-1)",
        "acrobatics proficiency from feats.skilled/skilled (choice skilled-2)",
    ]
    first = next(f for f in acrobatics if "skilled-1" in f.label)
    religion = _option(view, "religion proficiency")
    seam.run_sheet_repair(
        table.factory, story, _edit(1, choose=(religion.key,), remove=(first.key,))
    )
    revision, state = reloaded(table, sheet)
    assert revision == 2 and review(table, story).grant_problems == ()
    assert sorted(
        g.source.choice_id or "-"
        for g in state.skill_proficiencies or ()
        if g.skill is Skill.ACROBATICS
    ) == ["skilled-1", "skilled-2"]


def test_an_unlabelled_skilled_sheet_that_cannot_divide_is_repaired(
    table: Table, srd_content: Seeder
) -> None:
    """Skilled twice, no pick citing its selection, Acrobatics three times:
    no division works. An Acrobatics is the refused pick, so the view offers
    its replacement; removing one and picking Religion is written, and the
    remaining picks still cite no selection."""
    old = _twice_skilled(
        A_S_AT, (Skill.ACROBATICS, Skill.ACROBATICS, Skill.NATURE), labelled=False
    )
    story, sheet = in_story(table, srd_content, old)
    view = seam.read_sheet_view(table.factory, story)
    acrobatics = next(f for f in view.grant_findings if f.label.startswith("acrob"))
    religion = _option(view, "religion proficiency")
    seam.run_sheet_repair(
        table.factory, story, _edit(1, choose=(religion.key,), remove=(acrobatics.key,))
    )
    revision, state = reloaded(table, sheet)
    assert revision == 2 and review(table, story).grant_problems == ()
    skilled = [
        g
        for g in state.skill_proficiencies or ()
        if g.source.record_key == "feats.skilled"
    ]
    assert sorted(g.skill.value for g in skilled) == sorted(
        ["acrobatics", "stealth", "athletics", "acrobatics", "nature", "religion"]
    )
    assert {g.source.choice_id for g in skilled} == {None}


def test_a_held_correction_takes_no_pick_or_removal(
    table: Table, srd_content: Seeder
) -> None:
    """The held-correction contract stands: it changes no field, so picks
    sent with it are refused, and while it waits nothing is offered."""
    full = reduced(fighter((LEVEL_1, FIXED), 30, current=25, level=2), 18)
    picks = [g for g in full.skill_proficiencies or () if g.source == CORE]
    old = full.model_copy(
        update={
            "skill_proficiencies": tuple(
                g for g in full.skill_proficiencies or () if g != picks[0]
            )
        }
    )
    story, sheet = in_story(table, srd_content, old)
    # The repair on offer is held, so no pick is offered with it.
    found = review(table, story)
    assert found.proposal is not None and found.proposal.held
    assert (found.choices, found.findings) == ((), ())
    (choice,) = pl.open_choices(real_index(), old)
    key = pl.grant_key(choice.options[0].grant)
    with table.factory() as s, s.begin(), pytest.raises(InvalidStateError):
        rpg_sheet.repair(
            s, story, None, expected_revision=1, confirm=True, now=NOW, choose=(key,)
        )
    assert reloaded(table, sheet) == (1, old) and corrections(table, story) == []
    assert repair(table, story, None).held is True
    waiting = review(table, story)
    assert (waiting.choices, waiting.findings) == ((), ())
    assert reloaded(table, sheet) == (1, old)
