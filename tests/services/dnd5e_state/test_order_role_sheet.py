"""CRD Issue 15d (#231) AC2 -- an existing Cleric's or Druid's Order role
and class cantrips, through the sheet's own repair and revision gate.

* Named and offered on the sheet view: every role, the bonus role with each
  list cantrip the character does not already know; an off-list class
  cantrip with each list cantrip to replace it. Nothing is chosen for the
  player.
* Previewed (nothing written), refused when not offered, doubled or stale
  (nothing written), confirmed once, reloaded.
* A role pick replaces what either role recorded, listed in the preview.
* The revision gate (revision, repair and advancement share it) refuses
  only a new fault: a stored fault does not refuse a revision; a
  revision dropping a recorded role or adding an off-list cantrip is
  refused; a first level in a class newly gaining the Order is not refused,
  and asks for the role afterwards.
* The class and the role stay distinct: a cantrip cited to the class never
  proves a role, and the role's cantrip is cited to the role.
"""

from __future__ import annotations

from collections.abc import Callable

import pytest

from afterworlds.api import rpg_sheet as seam
from afterworlds.api.dto import RpgSheetRepairRequest
from afterworlds.api.errors import ApiErrorResponse
from afterworlds.ingestion.mechanical.representation import DieSize
from afterworlds.models.dnd5e_state import (
    ArmorTrainingGrant,
    Dnd5eCharacterState,
    GrantSource,
    SpellAccess,
    WeaponProficiencyGrant,
)
from afterworlds.models.dnd5e_vocabulary import ArmorCategory
from afterworlds.pipeline.rpg import checks, order_roles
from afterworlds.pipeline.rpg.grants import chosen_option
from afterworlds.services.dnd5e_state.errors import (
    FailureCode,
    InvalidStateError,
    StateFailure,
)
from tests.pipeline.rpg.test_champion_c24 import c24_index
from tests.pipeline.rpg.test_order_cantrip_evidence import _access
from tests.services.dnd5e_state.builders import legal_character
from tests.services.dnd5e_state.conftest import Table
from tests.services.dnd5e_state.test_origin_setup import class_cantrip, listed
from tests.services.dnd5e_state.test_sheet_advancement import (
    Dice,
    advance,
    events,
    with_xp,
)
from tests.services.dnd5e_state.test_sheet_repair import in_story, reloaded
from tests.services.dnd5e_state.test_sheet_revision import (
    LEVEL_1,
    fighter,
    refused,
    revise,
    stored,
)

Seeder = Callable[..., None]
CLERIC = "classes.cleric"
ORDER = "classes.cleric.divine_order"
GUIDANCE = "spells.guidance"
THAUMATURGE = f"order_role:{ORDER}:thaumaturge:{GUIDANCE}"
PROTECTOR = f"order_role:{ORDER}:protector"


def _cleric(
    *access: SpellAccess, on_list: bool = True, cls: str = CLERIC
) -> Dnd5eCharacterState:
    """A legal level-1 Cleric or Druid (d8 + Con +1 = 9) recording no role
    unless *access* gives one; its class cantrip on its list unless not
    *on_list* (the builders' Fire Bolt)."""
    state = legal_character(c24_index(), cls, 1, hit_die=DieSize.D8)
    state = listed(state) if on_list else state
    hit_points = state.hit_points
    assert hit_points is not None
    return state.model_copy(
        update={
            "spell_access": (*(state.spell_access or ()), *access),
            "hit_points": hit_points.model_copy(update={"current": 9, "maximum": 9}),
            "hit_point_gains": (LEVEL_1,),
        }
    )


def _request(revision: int, confirm: bool, choose: list[str]) -> RpgSheetRepairRequest:
    return RpgSheetRepairRequest(
        expected_sheet_revision=revision, choose=choose, confirm=confirm
    )


def _status(table: Table, story: object, body: RpgSheetRepairRequest) -> int:
    with pytest.raises(ApiErrorResponse) as caught:
        seam.run_sheet_repair(table.factory, story, body)  # type: ignore[arg-type]
    return caught.value.status_code


def _order_problems(view: object) -> list[tuple[str, str]]:
    return [
        (p.code, p.path)
        for p in view.grant_problems  # type: ignore[attr-defined]
        if p.path == "spell_access"
    ]


def test_a_cleric_without_a_role_picks_thaumaturge_through_the_sheet(
    table: Table, srd_content: Seeder
) -> None:
    unrecorded = _cleric()
    story, sheet = in_story(table, srd_content, unrecorded)
    before = reloaded(table, sheet)
    view = seam.read_sheet_view(table.factory, story)
    assert _order_problems(view) == [("missing_state", "spell_access")]
    (offer,) = [c for c in view.grant_choices if c.source == ORDER]
    keys = [o.key for o in offer.options]
    assert (offer.kind, offer.remaining) == ("Divine Order role", 1)
    assert keys[0] == PROTECTOR and THAUMATURGE in keys
    # Only list cantrips the character does not already know.
    known = class_cantrip(CLERIC)
    assert f"order_role:{ORDER}:thaumaturge:{known}" not in keys
    assert all(
        k.rsplit(":", 1)[-1] in c24_index().spell_lists[CLERIC] for k in keys[1:]
    )

    preview = seam.run_sheet_repair(
        table.factory, story, _request(1, False, [THAUMATURGE])
    )
    assert preview.proposal is not None
    assert preview.proposal.grants == [
        f"thaumaturge chosen at {ORDER}, with the cantrip {GUIDANCE}"
    ]
    assert reloaded(table, sheet) == before
    for bad in (
        [f"order_role:{ORDER}:thaumaturge:spells.fire_bolt"],
        [THAUMATURGE, PROTECTOR],
    ):
        assert _status(table, story, _request(1, True, bad)) == 422
    assert _status(table, story, _request(7, True, [THAUMATURGE])) == 409
    assert reloaded(table, sheet) == before

    done = seam.run_sheet_repair(table.factory, story, _request(1, True, [THAUMATURGE]))
    assert _order_problems(view) == [(p.code, p.path) for p in view.grant_problems]
    assert (done.sheet_revision, done.problems, done.grant_problems) == (2, [], [])
    assert not [c for c in done.grant_choices if c.source == ORDER]
    revision, after = reloaded(table, sheet)
    assert revision == 2
    assert after.spell_access == (
        *(unrecorded.spell_access or ()),
        SpellAccess(
            pool_id=f"{ORDER}/thaumaturge",
            spell_record_key=GUIDANCE,
            mode="cantrip_known",
            source=GrantSource(record_key=ORDER, component_key="thaumaturge"),
        ),
    )
    changed = {
        k
        for k in Dnd5eCharacterState.model_fields
        if getattr(after, k) != getattr(unrecorded, k)
    }
    assert changed == {"spell_access"}
    # Play reads the role the player picked, and nothing is left to repair.
    assert checks._role_recorded(after, c24_index(), ORDER, "thaumaturge", {})
    assert order_roles.failures(c24_index(), after) == ()
    # The same request again is stale and applies nothing twice.
    assert _status(table, story, _request(1, True, [THAUMATURGE])) == 409
    assert reloaded(table, sheet) == (2, after)


def test_protector_records_its_typed_training_and_replaces_an_invalid_role(
    table: Table, srd_content: Seeder
) -> None:
    """Fire Bolt cited as the Thaumaturge's cantrip (off the Cleric list):
    named, and picking Protector removes it and records the training its
    typed grant states."""
    invalid = _cleric(_access("thaumaturge", "spells.fire_bolt"))
    story, sheet = in_story(table, srd_content, invalid)
    view = seam.read_sheet_view(table.factory, story)
    assert _order_problems(view) == [("inconsistent", "spell_access")]
    preview = seam.run_sheet_repair(
        table.factory, story, _request(1, False, [PROTECTOR])
    )
    assert preview.proposal is not None
    assert preview.proposal.grants == [
        f"the cantrip spells.fire_bolt from {ORDER}/thaumaturge removed: the "
        "choice replaces it",
        f"protector chosen at {ORDER}, with its training",
    ]
    done = seam.run_sheet_repair(table.factory, story, _request(1, True, [PROTECTOR]))
    # Nothing at all is left to repair: the new training included.
    assert (done.problems, done.grant_problems) == ([], [])
    revision, after = reloaded(table, sheet)
    assert revision == 2
    assert chosen_option(c24_index(), after, ORDER, "protector")
    protector = GrantSource(record_key=ORDER, component_key="protector")
    assert ArmorTrainingGrant(category=ArmorCategory.HEAVY, source=protector) in (
        after.armor_training or ()
    )
    assert all(
        a.source.component_key != "thaumaturge" for a in after.spell_access or ()
    )
    assert order_roles.failures(c24_index(), after) == ()


@pytest.mark.parametrize("dropped", [ArmorTrainingGrant, WeaponProficiencyGrant])
def test_protector_missing_part_of_its_training_is_named_and_repaired(
    table: Table, srd_content: Seeder, dropped: type
) -> None:
    """Protector grants Martial weapons and Heavy armor together; a sheet
    citing the role with only one of them is named, not read as legal, and
    the player's Protector pick records the whole training."""
    index = c24_index()
    whole, _ = order_roles.chosen(index, _cleric(), (PROTECTOR,))
    assert order_roles.failures(index, whole) == ()

    def kept(grants: object) -> tuple[object, ...]:
        return tuple(
            g
            for g in grants or ()  # type: ignore[attr-defined]
            if not isinstance(g, dropped) or g.source.component_key != "protector"
        )

    partial = whole.model_copy(
        update={
            "armor_training": kept(whole.armor_training),
            "weapon_proficiencies": kept(whole.weapon_proficiencies),
        }
    )
    (fault,) = order_roles.failures(index, partial)
    assert fault.code is FailureCode.MISSING_STATE
    assert f"{ORDER}/protector without all its training" in fault.detail
    # A revision dropping half the training is newly wrong, so refused.
    assert order_roles.revision_failures(index, whole, partial) == (fault,)

    story, sheet = in_story(table, srd_content, partial)
    view = seam.read_sheet_view(table.factory, story)
    assert _order_problems(view) == [("missing_state", "spell_access")]
    (offer,) = [c for c in view.grant_choices if c.source == ORDER]
    assert PROTECTOR in [o.key for o in offer.options]
    # Refused (two picks for one choice, or stale): the stored sheet is kept.
    assert _status(table, story, _request(1, True, [PROTECTOR, THAUMATURGE])) == 422
    assert _status(table, story, _request(7, True, [PROTECTOR])) == 409
    assert reloaded(table, sheet) == (1, partial)
    done = seam.run_sheet_repair(table.factory, story, _request(1, True, [PROTECTOR]))
    assert (done.sheet_revision, done.problems, done.grant_problems) == (2, [], [])
    revision, after = reloaded(table, sheet)
    assert revision == 2
    assert order_roles.failures(index, after) == ()
    assert ArmorCategory.HEAVY in {g.category for g in after.armor_training or ()}
    assert chosen_option(index, after, ORDER, "protector")


def test_an_off_list_class_cantrip_is_replaced_by_a_list_one(
    table: Table, srd_content: Seeder
) -> None:
    """The role is recorded; the class's own Fire Bolt is not on its list.
    The class keeps its cantrip slot: the pick replaces the entry, cited to
    the class still, and the role is untouched."""
    index = c24_index()
    off = _cleric(_access("thaumaturge", GUIDANCE), on_list=False)
    story, sheet = in_story(table, srd_content, off)
    view = seam.read_sheet_view(table.factory, story)
    (problem,) = [p for p in view.grant_problems if p.path == "spell_access"]
    assert "spells.fire_bolt" in problem.detail
    (offer,) = [c for c in view.grant_choices if c.source == CLERIC]
    assert offer.kind == "cantrip in place of Fire Bolt"
    new = class_cantrip(CLERIC)
    key = f"class_cantrip:{CLERIC}:-:spells.fire_bolt:{new}"
    assert key in {o.key for o in offer.options}
    assert f"class_cantrip:{CLERIC}:-:spells.fire_bolt:{GUIDANCE}" not in {
        o.key for o in offer.options
    }  # already known, as the role's
    done = seam.run_sheet_repair(table.factory, story, _request(1, True, [key]))
    assert (done.problems, done.grant_problems) == ([], [])
    _, after = reloaded(table, sheet)
    by_source = {
        (a.source.record_key, a.source.component_key): a.spell_record_key
        for a in after.spell_access or ()
    }
    assert by_source == {(CLERIC, None): new, (ORDER, "thaumaturge"): GUIDANCE}
    assert order_roles.failures(index, after) == ()


def test_a_druid_without_a_role_picks_warden_through_the_sheet(
    table: Table, srd_content: Seeder
) -> None:
    druid_order = "classes.druid.primal_order"
    warden = f"order_role:{druid_order}:warden"
    unrecorded = _cleric(cls="classes.druid")
    story, sheet = in_story(table, srd_content, unrecorded)
    view = seam.read_sheet_view(table.factory, story)
    assert [(p.code, p.path) for p in view.grant_problems] == [
        ("missing_state", "spell_access")
    ]
    (offer,) = [c for c in view.grant_choices if c.source == druid_order]
    keys = [o.key for o in offer.options]
    assert offer.kind == "Primal Order role"
    assert keys[0] == warden
    assert f"order_role:{druid_order}:magician:{GUIDANCE}" in keys
    done = seam.run_sheet_repair(table.factory, story, _request(1, True, [warden]))
    assert (done.sheet_revision, done.problems, done.grant_problems) == (2, [], [])
    _, after = reloaded(table, sheet)
    assert chosen_option(c24_index(), after, druid_order, "warden")
    assert order_roles.failures(c24_index(), after) == ()


def test_two_picks_naming_one_cantrip_are_refused(
    table: Table, srd_content: Seeder
) -> None:
    """No role and an off-list class cantrip: both offers include the same
    list cantrip; picking it for both would know it twice."""
    unrecorded = _cleric(on_list=False)
    story, sheet = in_story(table, srd_content, unrecorded)
    spell = class_cantrip(CLERIC)
    both = [
        f"order_role:{ORDER}:thaumaturge:{spell}",
        f"class_cantrip:{CLERIC}:-:spells.fire_bolt:{spell}",
    ]
    offered = {
        o.key
        for c in seam.read_sheet_view(table.factory, story).grant_choices
        for o in c.options
    }
    assert set(both) <= offered
    for confirm in (False, True):
        assert _status(table, story, _request(1, confirm, both)) == 422
    assert reloaded(table, sheet) == (1, unrecorded)
    # Different cantrips for each are made together, in one revision.
    other = f"class_cantrip:{CLERIC}:-:spells.fire_bolt:{spell}"
    done = seam.run_sheet_repair(
        table.factory, story, _request(1, True, [THAUMATURGE, other])
    )
    assert (done.sheet_revision, done.problems, done.grant_problems) == (2, [], [])


def test_the_revision_gate_refuses_only_new_faults(
    table: Table, srd_content: Seeder
) -> None:
    thaumaturge = _cleric(_access("thaumaturge", GUIDANCE))
    sheet = stored(table, srd_content, thaumaturge)
    # Dropping the recorded role, or adding an off-list class cantrip.
    fire_bolt = SpellAccess(
        pool_id=f"{CLERIC}:spells",
        spell_record_key="spells.fire_bolt",
        mode="cantrip_known",
        source=GrantSource(record_key=CLERIC),
    )
    for proposed in (
        _cleric(),
        thaumaturge.model_copy(
            update={"spell_access": (*(thaumaturge.spell_access or ()), fire_bolt)}
        ),
    ):
        caught = refused(table, sheet, proposed)
        assert [f.path for f in caught.failures] == ["spell_access"]
        assert reloaded(table, sheet) == (1, thaumaturge)
    # A sheet already at fault is not refused for it.
    unrecorded = stored(table, srd_content, _cleric())
    revise(table, unrecorded, _cleric().model_copy(update={"heroic_inspiration": True}))
    assert reloaded(table, unrecorded)[0] == 2


def test_a_first_level_gaining_the_order_asks_for_the_role_afterwards() -> None:
    """Pure gate: from a Fighter to a sheet holding a Cleric level that
    records no role, the unrecorded role is not a revision fault (it is
    asked for on the sheet); an off-list class cantrip still is."""
    index = c24_index()
    before = fighter((LEVEL_1,), 11)
    gained = _cleric()
    assert order_roles.revision_failures(index, before, gained) == ()
    assert [f.code for f in order_roles.failures(index, gained)] == [
        FailureCode.MISSING_STATE
    ]
    with_fire_bolt = _cleric(on_list=False)
    assert [
        f.code for f in order_roles.revision_failures(index, before, with_fire_bolt)
    ] == [FailureCode.INCONSISTENT]


def test_a_cleric_level_gain_is_refused_before_the_order_gate(
    table: Table, srd_content: Seeder
) -> None:
    """Cleric 2 (and a Fighter multiclass) bring choices the sheet cannot
    record yet, so advancement refuses them for that (level_history) before
    the Order gate runs; nothing is written, and the role is still offered.
    The gate on an actual gain is
    :func:`test_an_actual_level_gain_runs_the_order_gate` (a Monk level)."""
    unrecorded = with_xp(_cleric(), 300)
    story, sheet = in_story(table, srd_content, unrecorded)
    with pytest.raises(InvalidStateError) as caught:
        advance(table, story, CLERIC)
    assert [f.path for f in caught.value.failures] == ["level_history"]
    assert reloaded(table, sheet) == (1, unrecorded)
    view = seam.read_sheet_view(table.factory, story)
    assert _order_problems(view) == [("missing_state", "spell_access")]
    assert [c for c in view.grant_choices if c.source == ORDER]


MONK = "classes.monk"


def _multiclassing(state: Dnd5eCharacterState) -> Dnd5eCharacterState:
    """*state* with Dexterity 13 and Wisdom 15, so a first Monk level meets
    the Multiclassing prerequisite (Monk: Dexterity and Wisdom; Cleric:
    Wisdom), and 300 XP (level 2)."""
    scores = state.ability_scores
    assert scores is not None
    return with_xp(
        state.model_copy(
            update={
                "ability_scores": scores.model_copy(
                    update={"dexterity": 13, "wisdom": 15}
                )
            }
        ),
        300,
    )


def test_an_actual_level_gain_runs_the_order_gate(
    table: Table, srd_content: Seeder, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A legal Thaumaturge Cleric 1 gains a first Monk level in the
    database: the Order gate judges the gained sheet, the role is kept and
    play still reads it. A stored Cleric with no role is not refused for
    what it was. No real gain can add an Order fault (a gain does not touch
    ``spell_access``), so the refusal is proved by injecting one: nothing is
    rolled, written or logged."""
    thaumaturge = _multiclassing(_cleric(_access("thaumaturge", GUIDANCE)))
    story, sheet = in_story(table, srd_content, thaumaturge)
    view = seam.read_sheet_view(table.factory, story)
    assert (view.problems, view.grant_problems) == ([], [])
    (offer,) = [o for o in view.offers if o.class_record_key == MONK]
    assert offer.refusal is None
    real = order_roles.revision_failures
    judged: list[Dnd5eCharacterState] = []

    def watched(*args: Dnd5eCharacterState) -> tuple[object, ...]:
        judged.append(args[2])
        return real(*args)  # type: ignore[arg-type]

    monkeypatch.setattr(order_roles, "revision_failures", watched)
    advance(table, story, MONK)
    assert {c.class_record_key for c in judged[-1].classes or ()} == {CLERIC, MONK}
    revision, after = reloaded(table, sheet)
    assert revision == 2 and after.level_history == (CLERIC, MONK)
    assert after.spell_access == thaumaturge.spell_access
    assert checks._role_recorded(after, c24_index(), ORDER, "thaumaturge", {})
    assert order_roles.failures(c24_index(), after) == ()

    # Stored without a role: the same gain is not refused for it.
    unrecorded = _multiclassing(_cleric())
    story2, sheet2 = in_story(table, srd_content, unrecorded)
    advance(table, story2, MONK)
    assert reloaded(table, sheet2)[0] == 2

    # Injected: the gate's refusal stops the gain before any die.
    injected = StateFailure(FailureCode.INCONSISTENT, "spell_access", "injected")
    monkeypatch.setattr(order_roles, "revision_failures", lambda *a: (injected,))
    story3, sheet3 = in_story(table, srd_content, thaumaturge)
    dice = Dice(4)
    with pytest.raises(InvalidStateError) as caught:
        advance(table, story3, MONK, "rolled", dice=dice)
    assert [f.path for f in caught.value.failures] == ["spell_access"]
    assert dice.asked == []
    assert reloaded(table, sheet3) == (1, thaumaturge)
    assert events(table, story3) == []


def test_older_bindings_keep_the_role_unjudged() -> None:
    """A binding typing no bonus (C23 and earlier) asks for no role and
    offers none; the class list is still the class list."""
    from tests.pipeline.rpg.test_bounded_checks import _with_component

    index = _with_component(c24_index(), ORDER, "thaumaturge", facts=())
    assert order_roles.failures(index, _cleric()) == ()
    assert order_roles.choices(index, _cleric()) == ()


# ---------------------------------------------------------------------------
# Class cantrips judged by their effective source (review correction)
# ---------------------------------------------------------------------------

RANGER = "classes.ranger"


def _ranger() -> Dnd5eCharacterState:
    """A Ranger 1 (d10 + Con +1 = 11) as the builders make it: with a Fire
    Bolt cited to the class, whose list has no cantrips."""
    state = legal_character(c24_index(), RANGER, 1, hit_die=DieSize.D10)
    hit_points = state.hit_points
    assert hit_points is not None
    return state.model_copy(
        update={
            "hit_points": hit_points.model_copy(update={"current": 11, "maximum": 11}),
            "hit_point_gains": (LEVEL_1,),
        }
    )


def _cited(component: str | None, spell: str, record: str = CLERIC) -> SpellAccess:
    return SpellAccess(
        pool_id=f"{record}:spells",
        spell_record_key=spell,
        mode="cantrip_known",
        source=GrantSource(record_key=record, component_key=component),
    )


def test_an_unsupported_ranger_class_cantrip_is_removed_by_the_player(
    table: Table, srd_content: Seeder
) -> None:
    """Not exempted, not stranded: named, its removal offered (nothing
    lawful replaces it), previewed, and removed only on confirmation."""
    unsupported = _ranger()
    story, sheet = in_story(table, srd_content, unsupported)
    view = seam.read_sheet_view(table.factory, story)
    (problem,) = view.grant_problems
    assert (problem.code, problem.path) == ("inconsistent", "spell_access")
    assert "the classes.ranger spell list has no cantrips" in problem.detail
    (offer,) = view.grant_choices
    remove = f"class_cantrip:{RANGER}:-:spells.fire_bolt:"
    assert [(o.key, o.label) for o in offer.options] == [(remove, "Remove Fire Bolt")]
    preview = seam.run_sheet_repair(table.factory, story, _request(1, False, [remove]))
    assert preview.proposal is not None
    assert preview.proposal.grants == [
        f"{RANGER} cantrip spells.fire_bolt from {RANGER} removed"
    ]
    assert reloaded(table, sheet) == (1, unsupported)
    done = seam.run_sheet_repair(table.factory, story, _request(1, True, [remove]))
    assert (done.sheet_revision, done.problems, done.grant_problems) == (2, [], [])
    assert reloaded(table, sheet)[1].spell_access == ()


def test_a_class_cantrip_with_an_unrelated_component_is_re_cited(
    table: Table, srd_content: Seeder
) -> None:
    """A list cantrip cited to classes.cleric/core_traits: the lawful
    correction keeps the spell, cited to the class itself."""
    spell = next(
        s
        for s in order_roles._list_cantrips(c24_index(), CLERIC)
        if s not in {GUIDANCE, class_cantrip(CLERIC)}
    )
    state = _cleric(_access("thaumaturge", GUIDANCE), _cited("core_traits", spell))
    story, sheet = in_story(table, srd_content, state)
    view = seam.read_sheet_view(table.factory, story)
    (problem,) = view.grant_problems
    assert "cited to classes.cleric/core_traits, which grants no cantrip" in (
        problem.detail
    )
    keep = f"class_cantrip:{CLERIC}:core_traits:{spell}:{spell}"
    (offer,) = view.grant_choices
    assert keep in {o.key for o in offer.options}
    done = seam.run_sheet_repair(table.factory, story, _request(1, True, [keep]))
    assert (done.problems, done.grant_problems) == ([], [])
    after = reloaded(table, sheet)[1]
    assert _cited(None, spell) in (after.spell_access or ())
    assert order_roles.failures(c24_index(), after) == ()


def test_the_gate_refuses_new_unsupported_cantrips_and_keeps_feature_grants(
    table: Table, srd_content: Seeder
) -> None:
    thaumaturge = _cleric(_access("thaumaturge", GUIDANCE))
    sheet = stored(table, srd_content, thaumaturge)
    blessed = _cited(
        "blessed_warrior", "spells.sacred_flame", "classes.paladin.fighting_style"
    )
    for added, code in (
        (_cited(None, "spells.bless"), FailureCode.INCONSISTENT),  # levelled
        (_cited("core_traits", "spells.light"), FailureCode.INCONSISTENT),
        # C26 types Blessed Warrior: on a character with no Paladin level the
        # cantrip is invented (fighting_style names it), no longer untyped.
        (blessed, FailureCode.INCONSISTENT),
    ):
        proposed = thaumaturge.model_copy(
            update={"spell_access": (*(thaumaturge.spell_access or ()), added)}
        )
        caught = refused(table, sheet, proposed)
        assert [f.code for f in caught.failures] == [code]
        assert all(f.path.startswith("spell_access") for f in caught.failures)
        assert reloaded(table, sheet) == (1, thaumaturge)
    # A stored feature grant is kept: named, never offered for removal, and
    # it does not block an unrelated revision.
    kept = _cleric(_access("thaumaturge", GUIDANCE), blessed)
    held = stored(table, srd_content, kept)
    assert order_roles.choices(c24_index(), kept) == ()
    revise(table, held, kept.model_copy(update={"heroic_inspiration": True}))
    assert reloaded(table, held)[1].spell_access == kept.spell_access


def test_supported_cantrips_pass() -> None:
    """Positive fixtures: a class list cantrip cited to the class, a role's
    cantrip, a Wizard's Fire Bolt, a Ranger recording none, and a
    species-cited cantrip (not this check's)."""
    index = c24_index()
    thaumaturge = _cleric(_access("thaumaturge", GUIDANCE))
    assert order_roles.failures(index, thaumaturge) == ()
    wizard = legal_character(index, "classes.wizard", 1, hit_die=DieSize.D6)
    assert order_roles.failures(index, wizard) == ()
    none = _ranger().model_copy(update={"spell_access": ()})
    assert order_roles.failures(index, none) == ()
    elf = _cited("elven_lineage", "spells.fire_bolt", "character_origins.elf")
    assert (
        order_roles.failures(index, _cleric(_access("thaumaturge", GUIDANCE), elf))
        == ()
    )
