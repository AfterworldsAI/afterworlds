"""CRD Issue 15d (#231) M1 AC2: a feat's ability minimum is judged when the
feat is taken, and a feat without a Repeatable subsection is held once.

Grappler is "Level 4+, Strength or Dexterity 13+" (``feats.md``:71). The
prerequisite is met when the feat is taken (:13), so Grappler's own +1
(:75) never qualifies it. A background's increase is gained at creation
(``character-creation.md``:162), before any level 4 feat. "A feat can be
taken only once unless its description states otherwise in a 'Repeatable'
subsection" (:17).

Before: ``grants._feat_entitled`` read base scores only. A Soldier whose
background +2 brings Dexterity to 13 was never offered Grappler, and on the
sheet it was a "not established" note. A Grappler that only its own +1
qualified, and Savage Attacker taken twice, were notes too, and setup
accepted both.
"""

from __future__ import annotations

from collections.abc import Callable

import pytest

from afterworlds.api import rpg_sheet as seam
from afterworlds.api.dto import RpgSheetRepairRequest
from afterworlds.ingestion.mechanical.representation import AbilityScore, RecordKind
from afterworlds.models.dnd5e_state import (
    AbilityAdjustment,
    Dnd5eCharacterState,
    FeatSelection,
    GrantSource,
    HitPointGain,
    HitPoints,
)
from afterworlds.pipeline.rpg import feat_legality as fl
from afterworlds.pipeline.rpg import grants
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.services import rpg_setup
from afterworlds.services.dnd5e_state.errors import FailureCode
from tests.pipeline.rpg.test_rage import selected_index
from tests.services.dnd5e_state.builders import (
    legal_character,
    rebackgrounded,
    with_legal_grants,
)
from tests.services.dnd5e_state.conftest import NOW, Table
from tests.services.dnd5e_state.test_sheet_repair import in_story, reloaded
from tests.services.dnd5e_state.test_sheet_revision import seeded

Seeder = Callable[..., None]
STR, DEX = AbilityScore.STRENGTH, AbilityScore.DEXTERITY
WIZ = "classes.wizard"
SOLDIER = "character_origins.soldier"
SOLDIER_SCORES = GrantSource(record_key=SOLDIER, component_key="ability_scores")
WIZ_ASI = GrantSource(
    record_key="classes.wizard.ability_score_improvement",
    component_key="ability_score_improvement",
)
GRAPPLER = "feats.grappler"
GRAPPLER_INCREASE = GrantSource(
    record_key=GRAPPLER, component_key="ability_score_increase"
)
ASI_FEAT = "feats.ability_score_improvement"
ASI_INCREASE = GrantSource(
    record_key=ASI_FEAT, component_key="ability_score_improvement"
)


def soldier_wizard(
    dexterity: int, *raised: tuple[AbilityScore, int]
) -> Dnd5eCharacterState:
    """A legal Soldier Wizard 4 (Savage Attacker, the Soldier's skills), base
    Strength 8 and Constitution 13 (so the maximum stands), base *dexterity*,
    and the Soldier increase *raised* (none: still to choose). Its Ability
    Score Improvement is unspent."""
    index = selected_index()
    state = legal_character(index, WIZ, 4, subclass="classes.wizard.evoker")
    state = with_legal_grants(index, rebackgrounded(index, state, SOLDIER))
    scores = state.ability_scores
    assert scores is not None
    return state.model_copy(
        update={
            # Fixed Hit Points, Constitution 13 (+1): 7 + 5 a level.
            "hit_point_gains": (
                HitPointGain(method="level_1"),
                *(HitPointGain(method="fixed") for _ in range(3)),
            ),
            "hit_points": HitPoints(current=22, maximum=22, temporary=0),
            "ability_scores": scores.model_copy(
                update={"strength": 8, "dexterity": dexterity, "constitution": 13}
            ),
            "ability_adjustments": tuple(
                AbilityAdjustment(ability=a, amount=n, source=SOLDIER_SCORES)
                for a, n in raised
            ),
        }
    )


def with_grappler(
    state: Dnd5eCharacterState, own: AbilityScore | None
) -> Dnd5eCharacterState:
    """*state* with Grappler taken through the Ability Score Improvement, and
    its own +1 to *own* recorded."""
    plus = (
        ()
        if own is None
        else (AbilityAdjustment(ability=own, amount=1, source=GRAPPLER_INCREASE),)
    )
    return state.model_copy(
        update={
            "feats": (
                *(state.feats or ()),
                FeatSelection(feat_record_key=GRAPPLER, source=WIZ_ASI),
            ),
            "ability_adjustments": (*(state.ability_adjustments or ()), *plus),
        }
    )


#: Base Dexterity 11 + the Soldier's +2 = 13 before Grappler: qualified.
def qualified() -> Dnd5eCharacterState:
    return with_grappler(soldier_wizard(11, (DEX, 2), (STR, 1)), STR)


#: Base Dexterity 10 + 2 = 12; 13 only with Grappler's own +1: illegal.
def own_only() -> Dnd5eCharacterState:
    return with_grappler(soldier_wizard(10, (DEX, 2), (STR, 1)), DEX)


def _refusal(state: Dnd5eCharacterState, feat: str = GRAPPLER) -> AdjudicationRefusal:
    with pytest.raises(AdjudicationRefusal) as caught:
        grants._feat_entitled(selected_index(), state, grants._classes(state), feat)
    return caught.value


def _feat_failures(state: Dnd5eCharacterState, feat: str = GRAPPLER) -> list[object]:
    return [
        f for f in fl.failures(selected_index(), state) if f.path == f"feats[{feat}]"
    ]


def _offered(state: Dnd5eCharacterState) -> list[str]:
    return [
        o.label
        for c in fl.choices(selected_index(), state)
        if c.kind == "feat"
        for o in c.options
    ]


# -- the seam: met when taken -------------------------------------------------


def test_an_earlier_background_increase_qualifies_grappler() -> None:
    index, state = selected_index(), qualified()
    assert len(grants._feat_entitled(index, state, grants._classes(state), GRAPPLER))
    assert _feat_failures(state) == []
    # Its own +1 then applies: 8 + 1 (Soldier) + 1 (Grappler).
    assert grants.ability_score(index, state, STR)[0] == 10
    # And the Ability Score Improvement offers it before it is taken.
    assert "Grappler" in _offered(soldier_wizard(11, (DEX, 2), (STR, 1)))


def test_grapplers_own_increase_never_qualifies_it() -> None:
    refusal = _refusal(own_only())
    assert refusal.kind is RefusalKind.INVALID_SELECTION
    assert "Its own increase cannot qualify it" in refusal.detail
    assert "reach at most 12" in refusal.detail
    blocking = fl.blocking(selected_index(), own_only())
    assert any(f.path == f"feats[{GRAPPLER}]" for f in blocking)
    # Never offered on 12: the offer judges the same reader.
    assert "Grappler" not in _offered(soldier_wizard(10, (DEX, 2), (STR, 1)))


def test_an_open_background_increase_is_chosen_before_grappler_is_judged() -> None:
    """Base Dexterity 11, Soldier increase still to choose: +2 Dexterity
    would qualify it, so the choice is asked, not a removal. Once picked, it
    is legal. On base 9 no pick reaches 13 (9 + 2), so it is illegal now."""
    index = selected_index()
    state = with_grappler(soldier_wizard(11), STR)
    refusal = _refusal(state)
    assert refusal.kind is RefusalKind.MISSING_STATE
    assert f"({SOLDIER}/ability_scores); make that choice first" in refusal.detail
    assert not [f for f in fl.findings(index, state) if GRAPPLER in f.key]
    (choice,) = [
        c
        for c in fl.choices(index, state)
        if c.kind == "ability score increase" and c.source.startswith(SOLDIER)
    ]
    pick = next(
        o.key for o in choice.options if o.label == "+2 Dexterity and +1 Strength"
    )
    made, _ = fl.edited(index, state, (pick,), ())
    assert _feat_failures(made) == []
    hopeless = _refusal(with_grappler(soldier_wizard(9), STR))
    assert hopeless.kind is RefusalKind.INVALID_SELECTION
    assert "reach at most 11" in hopeless.detail


def _sage_wizard_8(dexterity: int, *, asi_recorded: bool = True) -> Dnd5eCharacterState:
    """A Sage Wizard 8 (no Dexterity in the Sage's increase) whose first
    Ability Score Improvement took the feat with +2 Dexterity (or, not
    *asi_recorded*, its increase still to choose), and whose second took
    Grappler (+1 Strength). Fixed Hit Points, Constitution 13: 42."""
    index = selected_index()
    state = legal_character(index, WIZ, 8, subclass="classes.wizard.evoker")
    scores = state.ability_scores
    assert scores is not None
    plus = AbilityAdjustment(ability=DEX, amount=2, source=ASI_INCREASE)
    state = state.model_copy(
        update={
            "hit_point_gains": (
                HitPointGain(method="level_1"),
                *(HitPointGain(method="fixed") for _ in range(7)),
            ),
            "hit_points": HitPoints(current=42, maximum=42, temporary=0),
            "ability_scores": scores.model_copy(update={"dexterity": dexterity}),
            "feats": (
                *(state.feats or ()),
                FeatSelection(feat_record_key=ASI_FEAT, source=WIZ_ASI),
            ),
            "ability_adjustments": (
                *(state.ability_adjustments or ()),
                *((plus,) if asi_recorded else ()),
            ),
        }
    )
    return with_grappler(state, STR)


def test_another_feats_open_increase_is_not_asked_first() -> None:
    """The Improvement's +2 is still to choose: choosing it would only lead
    to the unrecorded order, so the refusal names the order, not the
    choice. Choosing Dexterity there cannot make Grappler legal."""
    refusal = _refusal(_sage_wizard_8(11, asi_recorded=False))
    assert refusal.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert f"increase from {ASI_FEAT}," in refusal.detail


def test_an_invalid_origin_increase_qualifies_nothing() -> None:
    """+2 Dexterity cited to the Sage (Constitution, Intelligence or Wisdom
    only) does not qualify Grappler. The increase is its own finding, and
    Grappler is illegal on the base 11, not "unordered"."""
    index = selected_index()
    sage = GrantSource(
        record_key="character_origins.sage", component_key="ability_scores"
    )
    state = legal_character(index, WIZ, 4, subclass="classes.wizard.evoker")
    scores = state.ability_scores
    assert scores is not None
    state = with_grappler(
        state.model_copy(
            update={
                "ability_scores": scores.model_copy(update={"dexterity": 11}),
                "ability_adjustments": (
                    AbilityAdjustment(ability=DEX, amount=2, source=sage),
                    AbilityAdjustment(
                        ability=AbilityScore.INTELLIGENCE, amount=1, source=sage
                    ),
                ),
            }
        ),
        STR,
    )
    refusal = _refusal(state)
    assert refusal.kind is RefusalKind.INVALID_SELECTION
    assert "reach at most 11" in refusal.detail
    assert any(
        f.path == "ability_adjustments" and "cannot increase dexterity" in f.detail
        for f in fl.failures(index, state)
    )


def test_another_feats_increase_leaves_the_order_unestablished() -> None:
    """Dexterity 11 + the Ability Score Improvement's +2 = 13 is legal only if
    that feat came first. The sheet records no order between the two, so
    nothing is guessed: not established, never legal, and no removal."""
    index, state = selected_index(), _sage_wizard_8(11)
    refusal = _refusal(state)
    assert refusal.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert refusal.detail == (
        f"{GRAPPLER} requires strength or dexterity 13+ when it is taken. It is "
        f"met only with the increase from {ASI_FEAT}, and the sheet records no "
        f"order between that and {GRAPPLER}"
    )
    (failure,) = _feat_failures(state)
    assert failure.code is FailureCode.MISSING_AUTHORITY  # type: ignore[attr-defined]
    assert not [f for f in fl.blocking(index, state) if f.path == failure.path]  # type: ignore[attr-defined]
    # Control: on base 9 no order reaches 13 (9 + 2), so it is illegal.
    assert _refusal(_sage_wizard_8(9)).kind is RefusalKind.INVALID_SELECTION


# -- the seam: a feat held once -----------------------------------------------


def test_only_the_srds_repeatable_feats_have_a_repeatable_subsection() -> None:
    """Pins the discriminator on C27 (``feats.md``:43, :57, :67)."""
    index = selected_index()
    assert {
        k
        for k in index.records
        if index.kind(k) is RecordKind.FEAT and grants._states_repeatable(index, k)
    } == {ASI_FEAT, "feats.magic_initiate", "feats.skilled"}


def _again(state: Dnd5eCharacterState, feat: str) -> Dnd5eCharacterState:
    """*state* with *feat* also taken through the Ability Score Improvement's
    "or another feat ... for which you qualify"."""
    return state.model_copy(
        update={
            "feats": (
                *(state.feats or ()),
                FeatSelection(feat_record_key=feat, source=WIZ_ASI),
            )
        }
    )


def test_a_feat_without_a_repeatable_subsection_held_twice_is_illegal() -> None:
    """The Soldier's Savage Attacker, again through the Improvement: illegal,
    and only the Improvement's copy is offered for removal (the repair would
    add the background's back). Removed, the sheet is clean."""
    index = selected_index()
    feat = "feats.savage_attacker"
    state = _again(soldier_wizard(14, (DEX, 2), (STR, 1)), feat)
    refusal = _refusal(state, feat)
    assert refusal.kind is RefusalKind.INVALID_SELECTION
    assert f"{feat}'s has none" in refusal.detail
    (finding,) = [f for f in fl.findings(index, state) if feat in f.key]
    assert finding.key == f"{fl.PREFIX}feat:1:{feat}"
    assert state.feats is not None and state.feats[1].source == WIZ_ASI
    fixed, _ = fl.edited(index, state, (), (finding.key,))
    assert _feat_failures(fixed, feat) == []
    assert fl.repaired(index, fixed)[1] == ()


def test_magic_initiate_twice_stays_not_established() -> None:
    """Control: Magic Initiate is repeatable "but you must choose a different
    spell list each time" (``feats.md``:43), which no fact types. Its repeat
    is neither legal nor removed."""
    index = selected_index()
    state = _again(
        legal_character(index, WIZ, 4, subclass="classes.wizard.evoker"),
        "feats.magic_initiate",
    )
    refusal = _refusal(state, "feats.magic_initiate")
    assert refusal.kind is RefusalKind.MISSING_AUTHORITY
    assert not [f for f in fl.findings(index, state) if "magic_initiate" in f.key]


# -- production: setup and the sheet's repair ----------------------------------


def _setup_problems(table: Table, state: Dnd5eCharacterState) -> list[str]:
    with table.factory() as s:
        _, problems, _ = rpg_setup._judge(
            s, table.package, state.model_dump(mode="json"), [], now=NOW
        )
    return problems


def test_setup_refuses_the_illegal_grappler_and_keeps_the_legal_one(
    table: Table, srd_content: Seeder
) -> None:
    seeded(table, srd_content)
    assert not [p for p in _setup_problems(table, qualified()) if GRAPPLER in p]
    # Its +1 rests on it, so the increase (and the maximum's Constitution
    # read, which judges every increase) is named too.
    found = [p for p in _setup_problems(table, own_only()) if GRAPPLER in p]
    assert found and all(
        p.startswith("inconsistent") and "cannot qualify it" in p for p in found
    )
    assert any(p.startswith(f"inconsistent at feats[{GRAPPLER}]") for p in found)
    duplicate = _again(soldier_wizard(14, (DEX, 2), (STR, 1)), "feats.savage_attacker")
    assert any(
        p.startswith("inconsistent") and "savage_attacker's has none" in p
        for p in _setup_problems(table, duplicate)
    )


def test_an_unestablished_order_is_held_at_setup_and_on_the_sheet(
    table: Table, srd_content: Seeder
) -> None:
    """Never accepted as legal: the maximum's Constitution read names the
    unrecorded order as a setup problem. On the sheet it is shown with no
    removal, since nothing on it is shown wrong."""
    seeded(table, srd_content)
    order = "the sheet records no order between that and feats.grappler"
    problems = _setup_problems(table, _sage_wizard_8(11))
    assert any(p.startswith("missing_authority") and order in p for p in problems)
    story, _ = in_story(table, srd_content, _sage_wizard_8(11))
    view = seam.read_sheet_view(table.factory, story)
    assert any(order in p.detail for p in view.grant_problems)
    assert not [f for f in view.grant_findings if GRAPPLER in f.key]


def test_the_sheet_removes_the_illegal_grappler_with_its_increase(
    table: Table, srd_content: Seeder
) -> None:
    """The repair takes Grappler and its +1, then offers the Improvement's
    feat again; the result survives reload."""
    story, sheet = in_story(table, srd_content, own_only())
    view = seam.read_sheet_view(table.factory, story)
    (finding,) = [f for f in view.grant_findings if f.key.endswith(f":{GRAPPLER}")]
    assert finding.removable
    seam.run_sheet_repair(
        table.factory,
        story,
        RpgSheetRepairRequest(
            expected_sheet_revision=1, choose=[], remove=[finding.key], confirm=True
        ),
    )
    revision, after = reloaded(table, sheet)
    assert revision == 2
    assert GRAPPLER not in {f.feat_record_key for f in after.feats or ()}
    assert not [
        a for a in after.ability_adjustments or () if a.source.record_key == GRAPPLER
    ]
    again = seam.read_sheet_view(table.factory, story)
    assert any(c.kind == "feat" for c in again.grant_choices)
