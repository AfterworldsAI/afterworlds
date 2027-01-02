"""CRD Issue 15d (#231) AC2 -- choices the Sojourner makes at setup.

* *Origin choice.* A GM-led candidate leaving Draconic Ancestry, Elven
  Lineage or Fiendish Legacy unmade is named, every value is offered (none
  inferred from a recorded effect), and the Sojourner's own pick is recorded
  as a new candidate revision listing what it changed, reviewed before
  Accept. Refusals change nothing.
* *Divine/Primal Order role.* Setup reads the role as play does: the bonus
  role's extra cantrip cited to the role and on the class's bound spell
  list, or the other role's training. A cantrip cited to the class proves
  neither, so nothing is inferred from it.
* The setup Writer's prompt contract (v3) says both, and directs every
  Expertise choice and a role's complete training.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from uuid import UUID, uuid4

import pytest

from afterworlds.api import rpg_setup as setup_seam
from afterworlds.api.dto import RpgCharacterCandidateDTO
from afterworlds.api.errors import ApiErrorResponse
from afterworlds.ingestion.mechanical.representation import DamageType, DieSize
from afterworlds.models.dnd5e_state import (
    Dnd5eCharacterState,
    GrantSource,
    HitPointGain,
    HitPoints,
    SpellAccess,
    VocabularyChoice,
)
from afterworlds.models.enums import RpgSetupPhase
from afterworlds.persistence.crud.session_state import get_rpg_session_state_by_story
from afterworlds.pipeline.rpg import checks, order_roles
from afterworlds.pipeline.rpg import trait_legality as tl
from afterworlds.pipeline.rpg.setup_writer import (
    CharacterProposalResult,
    RpgSetupEnvelope,
    RpgSetupWriterService,
)
from afterworlds.services import rpg_setup
from afterworlds.services.dnd5e_state.errors import FailureCode
from tests.pipeline.rpg.test_bounded_checks import _with_component
from tests.pipeline.rpg.test_champion_c24 import _legal, c24_index
from tests.pipeline.rpg.test_order_cantrip_evidence import ALTERNATIVE, ROLES, _access
from tests.services.dnd5e_state.builders import legal_character, real_index
from tests.services.dnd5e_state.conftest import NOW, Table
from tests.services.dnd5e_state.test_companion_bind import all_gold
from tests.services.dnd5e_state.test_sheet_proficiencies import _propose, _setup_story
from tests.services.dnd5e_state.test_sheet_repair import reloaded
from tests.services.dnd5e_state.test_sheet_revision import (
    LEVEL_1,
    candidate_problems,
    fighter,
    seeded,
)
from tests.services.dnd5e_state.test_trait_grant_evidence import (
    DRAGONBORN,
    _as_species,
    _fire,
    _without_lineage,
)
from tests.services.dnd5e_state.test_trait_legality import _with

Seeder = Callable[..., None]
SOURCE = f"{DRAGONBORN}/draconic_ancestry"
RED = tl.choice_key("draconic_ancestor", "red")


def _cold() -> object:
    return _fire(DRAGONBORN, "damage_resistance").model_copy(
        update={"damage_type": DamageType.COLD}
    )


def _choose(table: Table, story: UUID, revision: int, picks: list[str]) -> None:
    setup_seam.run_setup_operation(
        table.factory,
        story,
        lambda s: rpg_setup.choose_origin(s, story, revision, tuple(picks), now=NOW),
    )


def _candidate(table: Table, story: UUID) -> RpgCharacterCandidateDTO:
    with table.factory() as s:
        found = setup_seam.build_setup_view(s, story).candidate
    assert found is not None
    return found


def _proposal(table: Table, node: UUID) -> Dnd5eCharacterState:
    with table.factory() as s:
        candidate = rpg_setup.load_setup(s, node).candidate
    assert candidate is not None
    return Dnd5eCharacterState.model_validate(candidate.proposal)


# ---------------------------------------------------------------------------
# Origin choice: the Sojourner's own pick, reviewed before Accept
# ---------------------------------------------------------------------------


def test_an_unmade_ancestry_is_offered_whole_and_the_players_pick_recorded(
    table: Table, srd_content: Seeder
) -> None:
    """The GM recorded Cold Resistance without an ancestry (what the player
    wanted, not what they chose). Setup names the choice and offers every
    ancestry, not the ones Cold implies; Accept waits. The player's Red is
    recorded as a new revision: the choice, Fire added, Cold removed, each
    listed; nothing is accepted until Accept, which stores exactly that."""
    seeded(table, srd_content)
    story, node = _setup_story(table)
    inferred = _with(
        _as_species(fighter((LEVEL_1,), 11), DRAGONBORN), damage_responses=(_cold(),)
    )
    shown = _propose(table, story, node, inferred)
    assert [p.split(":")[0] for p in shown.problems] == [
        "missing_state at damage_responses"
    ]
    (offer,) = shown.origin_choices
    assert (offer.source, offer.kind, offer.remaining) == (
        SOURCE,
        "draconic ancestor",
        1,
    )
    assert len(offer.options) == 10 and RED in {o.key for o in offer.options}
    with pytest.raises(rpg_setup.SetupInvalidError), table.factory() as s, s.begin():
        rpg_setup.accept_character(s, story, shown.revision, now=NOW)

    _choose(table, story, shown.revision, [RED])
    picked = _candidate(table, story)
    assert picked.revision == shown.revision + 1
    assert (picked.problems, picked.origin_choices) == ([], [])
    assert picked.notes == [
        f"Chosen by the Sojourner: draconic ancestor red chosen at {SOURCE}",
        f"Chosen by the Sojourner: resistance to cold damage from "
        f"{DRAGONBORN}/damage_resistance removed: the choice replaces it",
        "Chosen by the Sojourner: resistance to fire damage added",
        # C26: the unchosen Fighting Style is asked for, never blocking Accept.
        "classes.fighter.fighting_style/fighting_style: choose a Fighting Style "
        "feat; the Sojourner chooses them on the character sheet after setup",
        # #231 AC2: the builders record the Sage increase, so none is asked
        # (an omitted one is: ``test_m1_feat_legality``).
    ]
    proposal = _proposal(table, node)
    assert proposal.damage_responses == (_fire(DRAGONBORN, "damage_resistance"),)
    changed = {
        k
        for k in Dnd5eCharacterState.model_fields
        if getattr(proposal, k) != getattr(inferred, k)
    }
    # ``ability_score_method``: the scripted player's stated "rolled" (#231 M2);
    # ``currency``: the exact change of ``_propose``'s all-gold pick (C28).
    assert changed == {
        "ability_score_method",
        "choices",
        "currency",
        "damage_responses",
    }
    assert proposal.ability_score_method == "rolled"
    assert proposal.currency == all_gold(inferred)[0].currency

    with table.factory() as s, s.begin():
        rpg_setup.accept_character(s, story, picked.revision, now=NOW)
        rpg = get_rpg_session_state_by_story(s, story)
        assert rpg is not None and rpg.setup_phase is RpgSetupPhase.PLAY_CONFIGURATION
        sheet = rpg.character_sheet_id
    assert reloaded(table, sheet) == (1, proposal)


def test_an_elf_lineage_pick_replaces_the_general_speed(
    table: Table, srd_content: Seeder
) -> None:
    seeded(table, srd_content)
    story, node = _setup_story(table)
    unpicked = _without_lineage(fighter((LEVEL_1,), 11))
    shown = _propose(table, story, node, unpicked)
    assert any(p.startswith("missing_state at speeds") for p in shown.problems)
    _choose(table, story, shown.revision, [tl.choice_key("elven_lineage", "wood_elf")])
    picked = _candidate(table, story)
    assert picked.problems == []
    assert [s.feet for s in _proposal(table, node).speeds or ()] == [35]
    assert any("removed: the choice replaces it" in n for n in picked.notes)


def test_a_refused_or_stale_pick_changes_nothing(
    table: Table, srd_content: Seeder
) -> None:
    seeded(table, srd_content)
    story, node = _setup_story(table)
    shown = _propose(
        table, story, node, _as_species(fighter((LEVEL_1,), 11), DRAGONBORN)
    )
    before = _proposal(table, node)
    for picks, status in (
        ([tl.choice_key("draconic_ancestor", "purple")], 422),
        ([RED, tl.choice_key("draconic_ancestor", "blue")], 422),
        ([tl.choice_key("elven_lineage", "wood_elf")], 422),
    ):
        with pytest.raises(ApiErrorResponse) as caught:
            _choose(table, story, shown.revision, picks)
        assert caught.value.status_code == status
    with pytest.raises(ApiErrorResponse) as caught:
        _choose(table, story, shown.revision + 5, [RED])
    assert caught.value.status_code == 409
    after = _candidate(table, story)
    assert after.revision == shown.revision
    assert _proposal(table, node) == before
    # Once made, it is offered no more: the same pick again is stale.
    _choose(table, story, shown.revision, [RED])
    with pytest.raises(ApiErrorResponse) as caught:
        _choose(table, story, shown.revision, [RED])
    assert caught.value.status_code == 409


def _gm_proposes(
    table: Table,
    story: UUID,
    node: UUID,
    character: dict[str, object],
    unresolved: list[str],
) -> None:
    """As ``_propose``: the Sojourner's all-gold starting-equipment pick."""
    state, picked = all_gold(Dnd5eCharacterState.model_validate(character))
    character = {**character, "currency": state.model_dump(mode="json")["currency"]}
    envelope = RpgSetupEnvelope(
        schema_version=1,
        gm_text="Here is your character.",
        result=CharacterProposalResult(
            kind="character_proposal",
            path="gm_led",
            # The method the Sojourner stated (setup prompt v5): results they
            # rolled and supplied, unless the sheet states its own.
            character={
                **character,
                "ability_score_method": character.get("ability_score_method")
                or "rolled",
            },
            unresolved=unresolved,
            starting_equipment=picked,
        ),
    )
    with table.factory() as s, s.begin():
        rpg_setup.apply_envelope(
            s, story, node, RpgSetupPhase.CHARACTER_CREATION, uuid4(), envelope, now=NOW
        )


def _block(table: Table, story: UUID, node: UUID) -> list[str]:
    with table.factory() as s:
        return rpg_setup.render_setup_block(s, story, node, now=NOW)[1].splitlines()


def test_the_gm_sees_the_pick_and_can_keep_it_or_the_player_picks_again(
    table: Table, srd_content: Seeder
) -> None:
    """After the pick the GM's next setup block carries the note and the
    recorded choices. A later proposal copying them keeps the pick; one
    dropping it reopens the offer, so the player is never left without it."""
    seeded(table, srd_content)
    story, node = _setup_story(table)
    unpicked = _as_species(fighter((LEVEL_1,), 11), DRAGONBORN)
    shown = _propose(table, story, node, unpicked)
    _choose(table, story, shown.revision, [RED])
    block = _block(table, story, node)
    assert (
        f"candidate_note: Chosen by the Sojourner: draconic ancestor red chosen "
        f"at {SOURCE}" in block
    )
    (line,) = [x for x in block if x.startswith("candidate_choices: ")]
    copied = json.loads(line.removeprefix("candidate_choices: "))
    picked = _proposal(table, node).model_dump(mode="json")
    assert copied == picked["choices"]

    # The GM keeps the pick verbatim (with what it grants): nothing reopens.
    _gm_proposes(
        table,
        story,
        node,
        {
            **unpicked.model_dump(mode="json"),
            **{"choices": copied, "damage_responses": picked["damage_responses"]},
        },
        [],
    )
    kept = _candidate(table, story)
    assert (kept.problems, kept.origin_choices) == ([], [])
    # The GM drops it: named and offered again.
    _gm_proposes(table, story, node, unpicked.model_dump(mode="json"), [])
    dropped = _candidate(table, story)
    assert dropped.origin_choices and dropped.problems


def test_a_gm_unresolved_note_still_holds_accept_after_the_pick(
    table: Table, srd_content: Seeder
) -> None:
    """Residual, pinned: code cannot match free text to a pick, so a GM that
    lists the ancestry in ``unresolved`` (prompt v2 says not to) keeps
    Accept held after the pick until it proposes again."""
    seeded(table, srd_content)
    story, node = _setup_story(table)
    unpicked = _as_species(fighter((LEVEL_1,), 11), DRAGONBORN)
    _gm_proposes(
        table, story, node, unpicked.model_dump(mode="json"), ["Which ancestry?"]
    )
    shown = _candidate(table, story)
    _choose(table, story, shown.revision, [RED])
    after = _candidate(table, story)
    assert after.problems == ["unresolved: Which ancestry?"]
    with pytest.raises(rpg_setup.SetupInvalidError), table.factory() as s, s.begin():
        rpg_setup.accept_character(s, story, after.revision, now=NOW)


def test_a_made_choice_is_neither_offered_nor_named(
    table: Table, srd_content: Seeder
) -> None:
    """Over-refusal control: the builders' Elf records its lineage."""
    seeded(table, srd_content)
    story, node = _setup_story(table)
    shown = _propose(table, story, node, fighter((LEVEL_1,), 11))
    assert (shown.problems, shown.origin_choices) == ([], [])
    choices = [
        s
        for c in _proposal(table, node).choices or ()
        for s in c.selected
        if isinstance(s, VocabularyChoice)
    ]
    assert any(c.vocabulary == "elven_lineage" for c in choices)


# ---------------------------------------------------------------------------
# Divine / Primal Order role at setup
# ---------------------------------------------------------------------------


def class_cantrip(cls: str) -> str:
    """A cantrip on *cls*'s bound list other than Guidance (kept for roles)."""
    return next(
        s
        for s in order_roles._list_cantrips(c24_index(), cls)
        if s != "spells.guidance"
    )


def listed(state: Dnd5eCharacterState) -> Dnd5eCharacterState:
    """*state* with each class-cited cantrip off its class's list (the
    builders record Fire Bolt for every caster) replaced by one on it."""
    lists = c24_index().spell_lists
    return state.model_copy(
        update={
            "spell_access": tuple(
                (
                    a.model_copy(
                        update={"spell_record_key": class_cantrip(a.source.record_key)}
                    )
                    if a.source.component_key is None
                    and a.source.record_key in lists
                    and a.spell_record_key not in lists[a.source.record_key]
                    else a
                )
                for a in state.spell_access or ()
            )
            or None
        }
    )


def _order_sheet(
    role: str, *access: object, base: object = None
) -> Dnd5eCharacterState:
    state = (
        base
        if base is not None
        else legal_character(c24_index(), ROLES[role][0], 1, hit_die=DieSize.D8)
    )
    assert isinstance(state, Dnd5eCharacterState)
    return listed(state).model_copy(
        update={
            "spell_access": (*(listed(state).spell_access or ()), *access),
            "hit_points": HitPoints(current=9, maximum=9, temporary=0),
            "hit_point_gains": (HitPointGain(method="level_1"),),
        }
    )


def _codes(state: Dnd5eCharacterState) -> list[tuple[FailureCode, str]]:
    return [
        (f.code, f.detail) for f in rpg_setup.order_role_failures(c24_index(), state)
    ]


@pytest.mark.parametrize("role", ["thaumaturge", "magician"])
def test_a_class_cited_cantrip_does_not_choose_the_role(role: str) -> None:
    state = _order_sheet(role)
    assert state.spell_access  # the class's own cantrip, cited to the class
    ((code, detail),) = _codes(state)
    assert code is FailureCode.MISSING_STATE
    assert f"{ROLES[role][1]}/{role}" in detail and "records neither" in detail
    assert "A cantrip cited to the class does not choose a role" in detail


@pytest.mark.parametrize("role", ["thaumaturge", "magician"])
def test_each_recorded_role_is_accepted(role: str) -> None:
    assert _codes(_order_sheet(role, _access(role, ROLES[role][3]))) == []
    assert _codes(_order_sheet(role, base=_legal(ALTERNATIVE[role]))) == []


@pytest.mark.parametrize("role", ["thaumaturge", "magician"])
def test_an_off_list_or_doubled_role_is_named(role: str) -> None:
    ((code, detail),) = _codes(_order_sheet(role, _access(role, "spells.fire_bolt")))
    assert code is FailureCode.INCONSISTENT
    assert f"not on the {ROLES[role][0]} spell list" in detail
    both = _order_sheet(
        role, _access(role, ROLES[role][3]), base=_legal(ALTERNATIVE[role])
    )
    ((code, detail),) = _codes(both)
    assert code is FailureCode.INCONSISTENT and "chooses one role" in detail


@pytest.mark.parametrize("role", ["thaumaturge", "magician"])
def test_an_untyped_bonus_is_not_judged_at_setup(role: str) -> None:
    """A binding typing no bonus (C23 and earlier) refuses the checks in
    play; setup does not newly require the role there."""
    feature = ROLES[role][1]
    index = _with_component(c24_index(), feature, role, facts=())
    assert checks._order_fact(index, feature, role) is None
    assert rpg_setup.order_role_failures(index, _order_sheet(role)) == ()


def test_other_classes_are_untouched() -> None:
    assert rpg_setup.order_role_failures(c24_index(), fighter((LEVEL_1,), 11)) == ()


def test_a_class_cantrip_off_its_list_is_named_and_an_on_list_one_is_not() -> None:
    """The builders record Fire Bolt (Sorcerer, Wizard) for every caster:
    on a Cleric it is off the bound list; on a Wizard it is not; a Ranger's
    list has no cantrips at all, so the class grants none."""
    index = c24_index()
    cleric = legal_character(index, "classes.cleric", 1, hit_die=DieSize.D8)
    found = [
        f for f in order_roles.failures(index, cleric) if "spells.fire_bolt" in f.detail
    ]
    assert [(f.code, f.path) for f in found] == [
        (FailureCode.INCONSISTENT, "spell_access")
    ]
    assert "not on the classes.cleric spell list" in found[0].detail
    wizard = legal_character(index, "classes.wizard", 1, hit_die=DieSize.D6)
    assert order_roles.failures(index, wizard) == ()
    assert order_roles._list_cantrips(index, "classes.ranger") == ()
    ranger = legal_character(index, "classes.ranger", 1, hit_die=DieSize.D10)
    assert [a.spell_record_key for a in ranger.spell_access or ()] == [
        "spells.fire_bolt"
    ]
    ((code, detail),) = _codes(ranger)
    assert code is FailureCode.INCONSISTENT
    assert "the classes.ranger spell list has no cantrips" in detail
    # Not stranded: the player may remove it (nothing lawful replaces it).
    ((offer,),) = [c.options for c in order_roles.choices(index, ranger)]
    assert (offer.key, offer.label) == (
        "class_cantrip:classes.ranger:-:spells.fire_bolt:",
        "Remove Fire Bolt",
    )
    assert _codes(ranger.model_copy(update={"spell_access": ()})) == []


CLERIC_KEY = "classes.cleric"


def _cleric_with(*access: SpellAccess) -> Dnd5eCharacterState:
    """A Cleric recording Protector (so no role is asked) plus *access*."""
    return _order_sheet("thaumaturge", *access, base=_legal("protector"))


def _cited(record: str, component: str | None, spell: str) -> SpellAccess:
    return SpellAccess(
        pool_id="probe",
        spell_record_key=spell,
        mode="cantrip_known",
        source=GrantSource(record_key=record, component_key=component),
    )


@pytest.mark.parametrize(
    ("entry", "code", "phrase"),
    [
        # Sibling: a class citation with an unrelated component.
        (
            _cited(CLERIC_KEY, "core_traits", "spells.guidance"),
            FailureCode.INCONSISTENT,
            "cited to classes.cleric/core_traits, which grants no cantrip",
        ),
        # Sibling: a levelled spell on the list, recorded as a cantrip.
        (
            _cited(CLERIC_KEY, None, "spells.bless"),
            FailureCode.INCONSISTENT,
            "it is a level 1 spell, not a cantrip",
        ),
        # A class the character does not have.
        (
            _cited("classes.wizard", None, "spells.fire_bolt"),
            FailureCode.INCONSISTENT,
            "the character has no classes.wizard level",
        ),
        # A feature's grant the release does not type: fails closed, kept.
        # (Blessed Warrior is typed from C26: fighting_style judges it.)
        (
            _cited("classes.fighter.second_wind", "second_wind", "spells.guidance"),
            FailureCode.MISSING_AUTHORITY,
            "types no cantrip that feature grants",
        ),
    ],
)
def test_each_class_or_feature_cantrip_is_judged_by_its_effective_source(
    entry: SpellAccess, code: FailureCode, phrase: str
) -> None:
    assert _codes(_cleric_with()) == []  # the positive control
    ((found, detail),) = _codes(_cleric_with(entry))
    assert found is code and phrase in detail


def test_feature_grants_are_kept_and_other_sources_untouched() -> None:
    """Blessed Warrior and Druidic Warrior (``classes.md``:5580, :6364) are
    typed from C26 and judged by :mod:`.fighting_style`, not here: on a
    Cleric with neither class, it names them; order roles neither names nor
    offers them. A species-cited cantrip is not this check's."""
    from afterworlds.pipeline.rpg import fighting_style

    index = c24_index()  # the selected release
    for feature, component in (
        ("classes.paladin.fighting_style", "blessed_warrior"),
        ("classes.ranger.fighting_style", "druidic_warrior"),
    ):
        component_ = index.component(feature, component)
        assert component_ is not None and component_.facts != ()
        state = _cleric_with(_cited(feature, component, "spells.guidance"))
        assert order_roles.choices(index, state) == ()
        assert order_roles.failures(index, state) == ()
        assert fighting_style.failures(index, state)
    elf = _cleric_with(
        _cited("character_origins.elf", "elven_lineage", "spells.fire_bolt")
    )
    assert _codes(elf) == []


def test_the_role_reader_is_what_finds_it(monkeypatch: pytest.MonkeyPatch) -> None:
    """Controlled negative: with the class-list reader bypassed (any entry
    proves the role), the class-cited-only Cleric passes unnamed."""
    monkeypatch.setattr(checks, "_role_recorded", lambda *_: True)
    assert _codes(_order_sheet("thaumaturge")) == []


def test_setup_names_the_unchosen_role_through_the_real_judge(
    table: Table, srd_content: Seeder
) -> None:
    seeded(table, srd_content)
    unchosen = candidate_problems(table, _order_sheet("thaumaturge"))
    assert [p for p in unchosen if "records neither" in p] == unchosen
    assert len(unchosen) == 1 and unchosen[0].startswith(
        "missing_state at spell_access"
    )
    chosen = _order_sheet("thaumaturge", _access("thaumaturge", "spells.guidance"))
    assert candidate_problems(table, chosen) == []


# ---------------------------------------------------------------------------
# The setup Writer's prompt contract
# ---------------------------------------------------------------------------


def test_the_setup_prompt_v2_asks_for_the_players_own_choices() -> None:
    prompt = RpgSetupWriterService()._system_prompt
    assert "*Version: v8*" in prompt
    assert "Never work one out from an effect they want" in prompt
    assert "classes.cleric.divine_order" in prompt and "cantrip_known" in prompt
    assert "A cantrip cited to the class itself does not choose a role" in prompt


def test_the_setup_prompt_v3_directs_expertise_and_complete_order_training() -> None:
    """Every Expertise source the judge counts on the bound rules, cited as it
    keys them, and each training grant Protector and Warden state (#231 AC2)."""
    prompt = RpgSetupWriterService()._system_prompt
    index = real_index()
    counted: set[tuple[str, str | None]] = set()
    for class_key, die in (
        ("classes.rogue", DieSize.D8),
        ("classes.bard", DieSize.D8),
        ("classes.ranger", DieSize.D10),
        ("classes.wizard", DieSize.D6),
    ):
        state = legal_character(index, class_key, 9, hit_die=die)
        counted |= {
            (g.source.record_key, g.source.component_key)
            for g in state.skill_proficiencies or ()
            if g.expertise
        }
    assert len(counted) == 5
    for record, component in counted:
        assert f"`{record}` / `{component}`" in prompt or (
            f'"record_key": "{record}", "component_key": "{component}"' in prompt
        )
    assert [
        order_roles._describe(g)
        for role in (
            ("classes.cleric.divine_order", "protector"),
            ("classes.druid.primal_order", "warden"),
        )
        for g in order_roles._alternative_grants(index, *role)
    ] == [
        "heavy training",
        "martial weapon proficiency",
        "medium training",
        "martial weapon proficiency",
    ]
    assert "with `expertise` `true`, beside the skill's proficiency entry" in prompt
    assert (
        "Protector is Martial weapon proficiency (`weapon_proficiencies` `category` "
        "`martial`) and Heavy armor training (`armor_training` `category` `heavy`); "
        "Warden is Martial weapon proficiency and Medium armor training" in prompt
    )
    assert "a `candidate_problem` naming an unmade choice or missing training" in (
        prompt
    )


def test_the_origin_choice_route_is_registered_with_its_request() -> None:
    """Import-level only: the HTTP client (``httpx2``) is absent here."""
    from afterworlds.api.dto import RpgChooseOriginRequest
    from afterworlds.api.routes import rpg_setup as routes

    paths = {getattr(r, "path", None) for r in routes.router.routes}
    assert "/api/stories/{story_id}/rpg/setup/origin-choice" in paths
    with pytest.raises(ValueError):
        RpgChooseOriginRequest(expected_candidate_revision=1, choose=[])
