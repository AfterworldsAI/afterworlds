"""CRD Issue 15d (#231) M1 AC2: Fighting Style choices at setup, on the
sheet and at a level gain.

C25 types no Fighting Style choice, so before this a Fighter, Champion,
Paladin or Ranger could record no style, a non-style feat, the same feat
twice, or both a feat and Blessed Warrior, and nothing judged it. Recorded
C26 types the choice (``fighting_style_feat_choice``, ``fighting_style_feat``,
``fighting_style_cantrip_option``); these tests read the selected release,
and the recorded C25, loaded by path (:func:`c25`), is the older-binding
negative control: it judges nothing and admits no style level.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import lru_cache
from uuid import UUID

import pytest

from afterworlds.ingestion.mechanical.oracle import (
    COMMITTED_ORACLE_DIR,
    load_accepted_inputs,
)
from afterworlds.ingestion.mechanical.representation import DieSize
from afterworlds.models.dnd5e_state import (
    Dnd5eCharacterState,
    FeatSelection,
    GrantSource,
    HitPointGain,
    HitPoints,
    SpellAccess,
)
from afterworlds.pipeline.rpg import advancement, order_roles
from afterworlds.pipeline.rpg import fighting_style as fs
from afterworlds.services import rpg_setup, rpg_sheet
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.errors import FailureCode, InvalidStateError
from tests.pipeline.rpg.test_rage import selected_index
from tests.services.dnd5e_state.builders import index_for, legal_character
from tests.services.dnd5e_state.conftest import NOW, Table
from tests.services.dnd5e_state.test_sheet_repair import in_story, reloaded
from tests.services.dnd5e_state.test_sheet_revision import LEVEL_1

Seeder = Callable[..., None]

FIGHTER, PALADIN, RANGER = "classes.fighter", "classes.paladin", "classes.ranger"
CHAMPION = "classes.fighter.champion"
DEFENSE, ARCHERY = "feats.defense", "feats.archery"
GWF, TWF = "feats.great_weapon_fighting", "feats.two_weapon_fighting"
ALERT = "feats.alert"
F_STYLE = GrantSource(
    record_key="classes.fighter.fighting_style", component_key="fighting_style"
)
CH_STYLE = GrantSource(
    record_key="classes.fighter.champion.additional_fighting_style",
    component_key="additional_fighting_style",
)
P_STYLE = GrantSource(
    record_key="classes.paladin.fighting_style", component_key="fighting_style"
)
BLESSED = GrantSource(
    record_key="classes.paladin.fighting_style", component_key="blessed_warrior"
)


@lru_cache(maxsize=1)
def c25() -> AuthorityIndex:
    """The recorded C25 release, which types no Fighting Style choice."""
    return index_for(
        load_accepted_inputs(
            COMMITTED_ORACLE_DIR / "srd-5-2-1-corpus-8781d4e0-a3b-c25.json"
        )
    )


def cleric_cantrips(index: AuthorityIndex) -> list[str]:
    return list(fs._list_cantrips(index, "classes.cleric"))


def _feat(key: str, source: GrantSource) -> FeatSelection:
    return FeatSelection(feat_record_key=key, source=source)


def _cantrip(spell: str, source: GrantSource = BLESSED) -> SpellAccess:
    return SpellAccess(
        pool_id=f"{source.record_key}/{source.component_key}",
        spell_record_key=spell,
        mode="cantrip_known",
        source=source,
    )


def with_(state: Dnd5eCharacterState, *feats: FeatSelection) -> Dnd5eCharacterState:
    return state.model_copy(update={"feats": (*(state.feats or ()), *feats)})


def fighter(level: int = 1, **kw: object) -> Dnd5eCharacterState:
    return legal_character(selected_index(), FIGHTER, level, hit_die=DieSize.D10, **kw)


def paladin(level: int = 2) -> Dnd5eCharacterState:
    return legal_character(selected_index(), PALADIN, level, hit_die=DieSize.D10)


def codes(index: AuthorityIndex, state: Dnd5eCharacterState) -> list[tuple[str, str]]:
    return [(f.code.value, f.path) for f in fs.failures(index, state)]


# -- legality ----------------------------------------------------------------


def test_c25_judges_nothing_and_offers_nothing() -> None:
    """C25 types no choice: no finding, no offer, so a legacy sheet is never
    refused for it (the fail-closed baseline)."""
    index = c25()
    odd = with_(fighter(), _feat(ALERT, F_STYLE), _feat(ALERT, F_STYLE))
    assert fs.failures(index, odd) == ()
    assert fs.choices(index, fighter()) == ()
    assert fs.held_style_feats(index, odd) == frozenset()
    # A Fighter 1 as a new class stays refused where the choice is untyped.
    assert "Fighting Style" in (fs.level_refusal(index, FIGHTER, 1) or "")


def test_a_legal_pick_stands_and_is_held_in_play() -> None:
    index = selected_index()
    for state in (
        with_(fighter(), _feat(DEFENSE, F_STYLE)),
        with_(paladin(), _feat(GWF, P_STYLE)),
    ):
        assert fs.failures(index, state) == ()
        assert fs.choices(index, state) == ()
    assert fs.held_style_feats(index, with_(fighter(), _feat(DEFENSE, F_STYLE))) == {
        DEFENSE
    }


def test_an_unmade_style_is_asked_for_with_every_style_feat() -> None:
    index = selected_index()
    assert codes(index, fighter()) == [
        ("missing_state", f"feats[{F_STYLE.record_key}/fighting_style].count")
    ]
    (choice,) = fs.choices(index, fighter())
    assert choice.remaining == 1
    assert sorted(o.key.rsplit(":", 1)[-1] for o in choice.options) == sorted(
        [ARCHERY, DEFENSE, GWF, TWF]
    )
    # A Paladin is offered Blessed Warrior beside the feats, then its cantrips.
    feat_choice, cantrips = fs.choices(index, paladin())
    assert any(o.key.endswith(":warrior") for o in feat_choice.options)
    assert cantrips.remaining == 2
    assert {o.key.rsplit(":", 1)[-1] for o in cantrips.options} == set(
        cleric_cantrips(index)
    )


@pytest.mark.parametrize(
    ("feats", "fault"),
    [
        # Invented: a feat that is not a Fighting Style feat.
        ((_feat(ALERT, F_STYLE),), "not a Fighting Style feat"),
        # Duplicate: the same feat twice under one feature.
        ((_feat(DEFENSE, F_STYLE), _feat(DEFENSE, F_STYLE)), "already held"),
        # Too many: two different style feats for one choice.
        ((_feat(DEFENSE, F_STYLE), _feat(ARCHERY, F_STYLE)), "grants 1"),
    ],
)
def test_invented_duplicate_and_extra_feats_are_named_and_removable(
    feats: tuple[FeatSelection, ...], fault: str
) -> None:
    index = selected_index()
    state = with_(fighter(), *feats)
    assert any(fault in f.detail for f in fs.failures(index, state))
    found = fs.findings(index, state)
    assert found and all(f.key.startswith(fs.PREFIX) for f in found)
    # Removing what is named leaves a sheet with at most the choice to make.
    repaired, _ = fs.edited(index, state, (), tuple(f.key for f in found))
    assert {f.code for f in fs.failures(index, repaired)} <= {FailureCode.MISSING_STATE}


def test_the_champions_additional_style_differs_from_the_fighters() -> None:
    index = selected_index()
    champion = fighter(7, subclass=CHAMPION)
    same = with_(champion, _feat(DEFENSE, F_STYLE), _feat(DEFENSE, CH_STYLE))
    assert any("already held" in f.detail for f in fs.failures(index, same))
    # Offers exclude a feat held from any source.
    (choice,) = fs.choices(index, with_(champion, _feat(DEFENSE, F_STYLE)))
    assert DEFENSE not in {o.key.rsplit(":", 1)[-1] for o in choice.options}
    legal = with_(champion, _feat(DEFENSE, F_STYLE), _feat(ARCHERY, CH_STYLE))
    assert fs.failures(index, legal) == ()
    assert fs.held_style_feats(index, legal) == {DEFENSE, ARCHERY}


def test_an_additional_style_before_champion_7_is_mastery_legalitys_finding() -> None:
    """A Champion 3's additional style is not gained: named once, by the
    existing feat-source check, and not judged here."""
    index = selected_index()
    early = with_(
        fighter(3, subclass=CHAMPION),
        _feat(DEFENSE, F_STYLE),
        _feat(ARCHERY, CH_STYLE),
    )
    assert fs.failures(index, early) == ()
    assert fs.held_style_feats(index, early) == {DEFENSE}


def test_blessed_warrior_takes_two_list_cantrips_instead_of_the_feat() -> None:
    index = selected_index()
    a, b, *_ = cleric_cantrips(index)
    blessed = paladin().model_copy(update={"spell_access": (_cantrip(a), _cantrip(b))})
    assert fs.failures(index, blessed) == ()
    assert fs.choices(index, blessed) == ()
    # Order roles no longer hold these entries as unprovable.
    assert order_roles.failures(index, blessed) == ()
    assert order_roles.failures(c25(), blessed)  # C25: still held, kept
    # Both a feat and the option: named, removable.
    both = with_(blessed, _feat(DEFENSE, P_STYLE))
    assert any("never both" in f.detail for f in fs.failures(index, both))
    # Off-list (a Wizard-only cantrip) and the same cantrip twice.
    wizard_only = next(
        s
        for s in fs._list_cantrips(index, "classes.wizard")
        if s not in {a, b} and s not in set(cleric_cantrips(index))
    )
    off = paladin().model_copy(
        update={"spell_access": (_cantrip(a), _cantrip(wizard_only))}
    )
    assert any("not a cantrip on" in f.detail for f in fs.failures(index, off))
    twice = paladin().model_copy(update={"spell_access": (_cantrip(a), _cantrip(a))})
    assert any("known twice" in f.detail for f in fs.failures(index, twice))
    # One cantrip: the option is chosen; one more is asked, not the feat.
    half = paladin().model_copy(update={"spell_access": (_cantrip(a),)})
    (rest,) = fs.choices(index, half)
    assert rest.remaining == 1 and a not in {o.key for o in rest.options}


def test_picks_are_made_whole_and_validated() -> None:
    index = selected_index()
    state = paladin()
    a, b, c, *_ = cleric_cantrips(index)
    feature, option = P_STYLE.record_key, "blessed_warrior"
    warrior = f"{fs.PREFIX}{feature}:{option}:warrior"
    pick = f"{fs.PREFIX}{feature}:{option}:cantrip:"
    made, changes = fs.edited(index, state, (warrior, pick + a, pick + b), ())
    assert fs.failures(index, made) == () and len(changes) == 2
    for bad in (
        (warrior, pick + a),  # a part of the cantrip choice
        (pick + a, pick + b),  # cantrips without the option
        (
            f"{fs.PREFIX}{feature}:fighting_style:feat:{DEFENSE}",
            warrior,
            pick + a,
            pick + b,
        ),  # both
        (f"{fs.PREFIX}{feature}:fighting_style:feat:{ALERT}",),  # not offered
    ):
        with pytest.raises(InvalidStateError):
            fs.edited(index, state, bad, ())
    feat, _ = fs.edited(
        index, state, (f"{fs.PREFIX}{feature}:fighting_style:feat:{DEFENSE}",), ()
    )
    assert fs.held_style_feats(index, feat) == {DEFENSE}
    # A partial option is finished with one more cantrip, no option key.
    half = state.model_copy(update={"spell_access": (_cantrip(a),)})
    done, _ = fs.edited(index, half, (pick + c,), ())
    assert fs.failures(index, done) == ()


def test_a_legacy_feat_cited_to_the_feature_alone_is_held() -> None:
    index = selected_index()
    bare = GrantSource(record_key=F_STYLE.record_key, component_key=None)
    legacy = with_(fighter(), _feat(DEFENSE, bare))
    assert fs.failures(index, legacy) == ()
    assert fs.held_style_feats(index, legacy) == {DEFENSE}
    # An invented one cited the same way is removable by its "-" key.
    odd = with_(fighter(), _feat(ALERT, bare))
    (found,) = fs.findings(index, odd)
    assert ":-:" in found.key
    repaired, _ = fs.edited(index, odd, (), (found.key,))
    assert ALERT not in {f.feat_record_key for f in repaired.feats or ()}
    # A surplus beside it is removable whichever way each is cited.
    extra = with_(fighter(), _feat(DEFENSE, F_STYLE), _feat(ARCHERY, bare))
    keys = tuple(f.key for f in fs.findings(index, extra))
    assert len(keys) == 2
    fixed, _ = fs.edited(index, extra, (), keys[1:])
    assert fs.failures(index, fixed) == ()
    # A Fighter level replaces it like any other.
    styled = legacy.model_copy(
        update={"experience_points": 300, "hit_point_gains": (LEVEL_1,)}
    )
    offer = fs.level_offer(index, styled, FIGHTER, 2)
    assert offer is not None and offer.replacing == DEFENSE
    raised = advancement.gained_state(
        index, styled, FIGHTER, HitPointGain(method="fixed")
    )
    swapped, _ = fs.level_gained(index, styled, raised, FIGHTER, 2, ARCHERY)
    assert fs.held_style_feats(index, swapped) == {ARCHERY}
    assert fs.failures(index, swapped) == ()


def test_druidic_warrior_takes_two_druid_cantrips() -> None:
    index = selected_index()
    # The builder's stray Ranger "class cantrip" is order_roles' own finding.
    ranger = legal_character(
        selected_index(), RANGER, 2, hit_die=DieSize.D10
    ).model_copy(update={"spell_access": ()})
    feature = "classes.ranger.fighting_style"
    source = GrantSource(record_key=feature, component_key="druidic_warrior")
    druid = list(fs._list_cantrips(index, "classes.druid"))
    a, b, *_ = druid
    warrior = f"{fs.PREFIX}{feature}:druidic_warrior:warrior"
    pick = f"{fs.PREFIX}{feature}:druidic_warrior:cantrip:"
    made, _ = fs.edited(index, ranger, (warrior, pick + a, pick + b), ())
    assert fs.failures(index, made) == ()
    assert order_roles.failures(index, made) == ()
    assert {
        a.spell_record_key for a in made.spell_access or () if a.source == source
    } == {a, b}
    # A Cleric-only cantrip is not on the Druid list.
    cleric_only = next(s for s in cleric_cantrips(index) if s not in set(druid))
    off = ranger.model_copy(
        update={"spell_access": (_cantrip(a, source), _cantrip(cleric_only, source))}
    )
    assert any("not a cantrip on" in f.detail for f in fs.failures(index, off))


def test_a_revision_is_refused_only_for_a_fault_it_adds() -> None:
    index = selected_index()
    unmade = fighter()
    # Not refused for the style still to choose.
    assert fs.revision_failures(index, unmade, unmade) == ()
    invented = with_(unmade, _feat(ALERT, F_STYLE))
    assert fs.revision_failures(index, unmade, invented)
    assert fs.revision_failures(index, invented, invented) == ()


# -- a level gain ----------------------------------------------------------


def test_a_fighter_level_may_replace_the_fighters_style_only() -> None:
    index = selected_index()
    styled = with_(fighter(1), _feat(DEFENSE, F_STYLE)).model_copy(
        update={"experience_points": 300, "hit_point_gains": (LEVEL_1,)}
    )
    offer = fs.level_offer(index, styled, FIGHTER, 2)
    assert offer is not None and offer.replacing == DEFENSE
    assert DEFENSE not in offer.options and ARCHERY in offer.options
    raised = advancement.gained_state(
        index, styled, FIGHTER, HitPointGain(method="fixed")
    )
    swapped, told = fs.level_gained(index, styled, raised, FIGHTER, 2, ARCHERY)
    assert fs.held_style_feats(index, swapped) == {ARCHERY}
    assert DEFENSE not in {f.feat_record_key for f in swapped.feats or ()}
    assert "replaced" in told
    # A Paladin level replaces no feat (contracts.md: Fighter only).
    assert (
        fs.level_offer(index, with_(paladin(2), _feat(DEFENSE, P_STYLE)), PALADIN, 3)
        is None
    )


def test_an_unchosen_style_is_offered_with_a_level_and_may_stay_pending() -> None:
    index = selected_index()
    unchosen = fighter(1).model_copy(
        update={"experience_points": 300, "hit_point_gains": (LEVEL_1,)}
    )
    offer = fs.level_offer(index, unchosen, FIGHTER, 2)
    assert offer is not None and offer.replacing is None
    assert set(offer.options) == {ARCHERY, DEFENSE, GWF, TWF}
    raised = advancement.gained_state(
        index, unchosen, FIGHTER, HitPointGain(method="fixed")
    )
    chosen, _ = fs.level_gained(index, unchosen, raised, FIGHTER, 2, GWF)
    assert fs.held_style_feats(index, chosen) == {GWF}
    assert fs.failures(index, chosen) == ()
    # Left pending: the level is gained, nothing is held, the sheet asks.
    assert fs.held_style_feats(index, raised) == frozenset()
    assert fs.choices(index, raised)


def test_a_first_fighter_level_as_a_new_class_stays_refused() -> None:
    """Typing the style does not admit Fighter 1 as a new class: that level
    is not reviewed (``advancement.REVIEWED_LEVELS``); on C25 the untyped
    style refuses it too."""
    index = selected_index()
    rogue = legal_character(index, "classes.rogue", 1, hit_die=DieSize.D8)
    rogue = rogue.model_copy(update={"experience_points": 300})
    assert fs.level_refusal(index, FIGHTER, 1) is None
    assert advancement.gain_refusal(index, rogue, FIGHTER) is not None
    assert ("classes.fighter", 1) not in advancement.REVIEWED_LEVELS
    assert "Fighting Style" in (fs.level_refusal(c25(), FIGHTER, 1) or "")


# -- setup, the sheet and reload, through the services ------------------------


def _review(table: Table, story: UUID) -> rpg_sheet.SheetReview:
    with table.factory() as s:
        return rpg_sheet.review(s, story, now=NOW)


def _repair(
    table: Table,
    story: UUID,
    *,
    choose: tuple[str, ...] = (),
    remove: tuple[str, ...] = (),
    revision: int = 1,
) -> rpg_sheet.RepairProposal:
    with table.factory() as s, s.begin():
        return rpg_sheet.repair(
            s,
            story,
            None,
            expected_revision=revision,
            confirm=True,
            now=NOW,
            choose=choose,
            remove=remove,
        )


def test_setup_notes_an_unmade_style_and_refuses_an_invented_one(
    table: Table, srd_content: Seeder
) -> None:
    from tests.services.dnd5e_state.test_sheet_revision import seeded

    seeded(table, srd_content)

    def judged(state: Dnd5eCharacterState) -> tuple[list[str], list[str]]:
        with table.factory() as s:
            _, problems, notes = rpg_setup._judge(
                s, table.package, state.model_dump(mode="json"), [], now=NOW
            )
        return problems, notes

    problems, notes = judged(fighter())
    assert not [p for p in problems if "fighting_style" in p]
    assert any("Fighting Style feat" in n for n in notes)
    problems, _ = judged(with_(fighter(), _feat(DEFENSE, F_STYLE)))
    assert not [p for p in problems if "fighting_style" in p]
    problems, _ = judged(with_(fighter(), _feat(ALERT, F_STYLE)))
    assert any("not a Fighting Style feat" in p for p in problems)
    # A legal pick adds no problem from any setup judge (order roles, feats).
    a, b, *_ = cleric_cantrips(selected_index())
    blessed = paladin().model_copy(
        update={
            "spell_access": (*(paladin().spell_access or ()), _cantrip(a), _cantrip(b))
        }
    )
    assert judged(blessed)[0] == judged(paladin())[0]
    champion = fighter(7, subclass=CHAMPION)
    both = with_(champion, _feat(DEFENSE, F_STYLE), _feat(ARCHERY, CH_STYLE))
    assert judged(both)[0] == judged(champion)[0]


def test_the_sheet_offers_the_style_and_the_pick_survives_reload(
    table: Table, srd_content: Seeder
) -> None:
    story, sheet = in_story(table, srd_content, paladin())
    found = _review(table, story)
    keys = {o.key for c in found.style_choices for o in c.options}
    warrior = f"{fs.PREFIX}{P_STYLE.record_key}:blessed_warrior:warrior"
    assert warrior in keys
    a, b, *_ = cleric_cantrips(selected_index())
    pick = f"{fs.PREFIX}{P_STYLE.record_key}:blessed_warrior:cantrip:"
    # A part of the choice is refused and nothing is written.
    with pytest.raises(InvalidStateError):
        _repair(table, story, choose=(warrior, pick + a))
    assert reloaded(table, sheet)[0] == 1
    proposal = _repair(table, story, choose=(warrior, pick + a, pick + b))
    assert any(a in g for g in proposal.grants)
    revision, state = reloaded(table, sheet)
    assert revision == 2
    assert {
        x.spell_record_key for x in state.spell_access or () if x.source == BLESSED
    } == {a, b}
    assert _review(table, story).style_choices == ()


def test_a_legacy_invented_style_is_repaired_to_a_legal_one_in_one_request(
    table: Table, srd_content: Seeder
) -> None:
    # Its level 1 Hit Point evidence recorded: with the Sage's increase on
    # the sheet, a feat change is judged against the maximum
    # (``sheet_legality._inputs``).
    legacy = with_(fighter(), _feat(ALERT, F_STYLE)).model_copy(
        update={
            "hit_point_gains": (LEVEL_1,),
            "hit_points": HitPoints(current=11, maximum=11, temporary=0),
        }
    )
    story, sheet = in_story(table, srd_content, legacy)
    found = _review(table, story)
    (finding,) = found.style_findings
    # The style is offered only after the removal; both go in one request.
    choose = f"{fs.PREFIX}{F_STYLE.record_key}:fighting_style:feat:{DEFENSE}"
    _repair(table, story, choose=(choose,), remove=(finding.key,))
    _, state = reloaded(table, sheet)
    assert [
        f.feat_record_key
        for f in state.feats or ()
        if f.source.record_key == F_STYLE.record_key
    ] == [DEFENSE]
    assert fs.held_style_feats(selected_index(), state) == {DEFENSE}
    assert _review(table, story).style_findings == ()


def _advance(
    table: Table,
    story: UUID,
    class_key: str,
    *,
    method: str = "fixed",
    revision: int = 1,
    roll: int | None = None,
    weapon_mastery: tuple[str, ...] = (),
    style: str | None = None,
) -> rpg_sheet.LevelGain:
    from tests.services.dnd5e_state.test_sheet_advancement import Dice

    with table.factory() as s, s.begin():
        return rpg_sheet.advance(
            s,
            story,
            class_key,
            method,  # type: ignore[arg-type]
            expected_revision=revision,
            confirm=True,
            dice=Dice(1),
            now=NOW,
            roll=roll,
            weapon_mastery=weapon_mastery,
            picks=advancement.LevelPicks(fighting_style=style),
        )


def _fighter_1_with(feat: str) -> Dnd5eCharacterState:
    from tests.services.dnd5e_state.test_sheet_revision import fighter as f1

    return with_(f1((LEVEL_1,), 11), _feat(feat, F_STYLE)).model_copy(
        update={"experience_points": 300}
    )


def test_a_fighter_level_replaces_the_style_through_a_player_die_and_reload(
    table: Table, srd_content: Seeder
) -> None:
    """The replacement is stored with the player's die request, read back
    from the log, and gained with the result, atomically."""
    from afterworlds.models.enums import DiceHandling
    from tests.services.dnd5e_state.test_sheet_advancement import set_dice

    story, sheet = in_story(table, srd_content, _fighter_1_with(DEFENSE))
    set_dice(table, story, DiceHandling.PLAYER_ROLLS)
    (offer,) = [o for o in _review(table, story).offers if o.class_level == 2]
    assert offer.fighting_style_replacing == DEFENSE
    assert ARCHERY in offer.fighting_style_options
    assert DEFENSE not in offer.fighting_style_options
    # A feat not offered is refused, and nothing is stored.
    with pytest.raises(InvalidStateError):
        _advance(table, story, FIGHTER, method="rolled", style=ALERT)
    assert _review(table, story).die_request is None
    assert reloaded(table, sheet)[0] == 1
    _advance(table, story, FIGHTER, method="rolled", style=ARCHERY)
    request = _review(table, story).die_request
    assert request is not None and request.fighting_style == ARCHERY
    assert reloaded(table, sheet)[0] == 1  # the sheet waits for the die
    _advance(table, story, FIGHTER, method="rolled", roll=6)
    revision, state = reloaded(table, sheet)
    assert revision == 2 and len(state.level_history or ()) == 2
    assert fs.held_style_feats(selected_index(), state) == {ARCHERY}
    assert DEFENSE not in {f.feat_record_key for f in state.feats or ()}


def test_a_fighter_level_keeps_the_style_when_none_is_picked(
    table: Table, srd_content: Seeder
) -> None:
    story, sheet = in_story(table, srd_content, _fighter_1_with(DEFENSE))
    _advance(table, story, FIGHTER)
    _, state = reloaded(table, sheet)
    assert fs.held_style_feats(selected_index(), state) == {DEFENSE}


def test_the_sheet_refuses_a_rogue_entering_fighter(
    table: Table, srd_content: Seeder
) -> None:
    """No player path opens Fighter 1 as a new class: refused on the offer,
    and an advance naming it writes nothing."""
    from tests.services.dnd5e_state.test_sheet_advancement import _orc_rogue

    story, sheet = in_story(table, srd_content, _orc_rogue())
    offers = [o for o in _review(table, story).offers if o.class_record_key == FIGHTER]
    assert all(o.refusal is not None for o in offers), offers
    with pytest.raises(InvalidStateError):
        _advance(table, story, FIGHTER, style=GWF)
    assert reloaded(table, sheet)[0] == 1
