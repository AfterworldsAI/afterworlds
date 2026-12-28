"""CRD Issue 15d (#231) M1 AC2: the one typed projection of open ability
score increases (``feat_legality.open_increases`` / ``reach``). The play
guard (``open_increases``) and feat prerequisite timing (``grants``) share it,
reading the typed options and cap, never option-key text.

Caps are each source's typed ``maximum_score``. The Ability Score
Improvement increases "to a maximum of 20" (``feats.md``:65), a background
too (``character-creation.md``:162), and an Epic Boon's +1 goes "to a
maximum of 30" (``feats.md``, Boon of Fate). So 20 Constitution with an
ordinary Improvement open reads, while with an Epic Boon open it does not.
"""

from __future__ import annotations

import pytest

from afterworlds.ingestion.mechanical.representation import AbilityScore
from afterworlds.models.dnd5e_state import (
    AbilityAdjustment,
    Dnd5eCharacterState,
    FeatSelection,
    GrantSource,
)
from afterworlds.pipeline.rpg import feat_legality as fl
from afterworlds.pipeline.rpg import grants, open_increases
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.feat_legality import OpenIncrease, reach
from tests.pipeline.rpg.test_rage import selected_index
from tests.services.dnd5e_state.test_m1_feat_prerequisite_order import (
    SOLDIER,
    SOLDIER_SCORES,
    WIZ_ASI,
    soldier_wizard,
)

CON, STR, DEX = AbilityScore.CONSTITUTION, AbilityScore.STRENGTH, AbilityScore.DEXTERITY
ASI = "feats.ability_score_improvement"
BOON = "feats.boon_of_fate"


def _inc(
    maximum: int | None, *options: tuple[tuple[AbilityScore, int], ...]
) -> OpenIncrease:
    return OpenIncrease(
        source=GrantSource(record_key="x", component_key="y"),
        position=None,
        options=options or None,
        maximum=maximum,
    )


# -- reach: caps, order, untyped -----------------------------------------------


def test_reach_applies_each_cap_in_the_order_that_maximises() -> None:
    improvement = _inc(20, ((CON, 2),), ((CON, 1), (DEX, 1)))
    boon = _inc(30, ((CON, 1),))
    assert reach([improvement], CON, 20) == 20  # capped: cannot raise
    assert reach([improvement], CON, 19) == 20  # +2 stops at 20
    assert reach([boon], CON, 20) == 21  # uncapped at 20
    # 19: the Improvement to 20 first, then the Boon to 21. Taken the other
    # way (19 -> 20 -> 20) it would reach less: lowest cap first.
    assert reach([boon, improvement], CON, 19) == 21
    assert reach([improvement, boon], STR, 8) == 8  # neither reaches Strength
    assert reach([improvement], DEX, 12) == 13


def test_reach_is_unknown_for_an_untyped_pattern_or_cap() -> None:
    assert reach([_inc(20)], CON, 10) is None  # pattern untyped
    assert reach([_inc(None, ((CON, 1),))], CON, 10) is None  # cap untyped
    assert reach([_inc(None, ((STR, 1),))], CON, 10) == 10  # never reaches it


def test_can_raise_reads_the_cap() -> None:
    improvement = _inc(20, ((CON, 2),))
    assert not improvement.can_raise(CON, 20)
    assert improvement.can_raise(CON, 19)
    assert improvement.can_raise(CON, None)  # unreadable: it may
    assert not improvement.can_raise(STR, 3)
    assert _inc(20).can_raise(STR, 25)  # untyped pattern: it may


# -- the projection on C27 ------------------------------------------------------


def test_the_projection_is_typed_from_the_source_and_matches_the_sheet_choice() -> None:
    """An open Soldier increase (the backgrounds rule: +2/+1 or +1/+1/+1, to
    20) and an open Grappler +1 (to 20). The sheet's choice options are made
    from the same projection."""
    index = selected_index()
    state = soldier_wizard(11).model_copy(
        update={
            "feats": (
                *(soldier_wizard(11).feats or ()),
                FeatSelection(feat_record_key="feats.grappler", source=WIZ_ASI),
            )
        }
    )
    background, grappler = fl.open_increases(index, state)
    assert background.source == SOLDIER_SCORES and background.position is None
    assert background.maximum == 20 and background.options is not None
    assert len(background.options) == 7
    assert {background.most(a) for a in (STR, DEX, CON)} == {2}
    assert background.most(AbilityScore.WISDOM) == 0
    assert grappler.source.record_key == "feats.grappler"
    assert grappler.position == len(state.feats or ()) - 1
    assert grappler.maximum == 20 and grappler.source.choice_id is not None
    assert (grappler.most(STR), grappler.most(DEX), grappler.most(CON)) == (1, 1, 0)
    faults = fl._open_increases(index, state)
    assert [f.choice.source for f in faults if f.choice] == [
        background.where,
        grappler.where,
    ]
    assert [len(f.choice.options) for f in faults if f.choice] == [7, 2]


# -- the play guard: capped, uncapped, unaffected, unheld --------------------


def _con_20(*feats: str) -> Dnd5eCharacterState:
    """A Soldier Wizard 4 at Constitution 20 (base 18, the Soldier's +2) with
    each of *feats* held through the Improvement, its increase unrecorded.
    Only the guard is under test here: an Epic Boon held at level 4 is not a
    legal build, and no reader of these abilities validates that holding."""
    state = soldier_wizard(11, (CON, 2), (DEX, 1))
    scores = state.ability_scores
    assert scores is not None
    return state.model_copy(
        update={
            "ability_scores": scores.model_copy(update={"constitution": 18}),
            "feats": (
                *(state.feats or ()),
                *(FeatSelection(feat_record_key=f, source=WIZ_ASI) for f in feats),
            ),
        }
    )


def test_an_open_improvement_capped_at_20_cannot_raise_20_constitution() -> None:
    index, state = selected_index(), _con_20(ASI)
    assert open_increases.ability_score(index, state, CON) == (
        20,
        (f"{SOLDIER}/ability_scores",),
    )
    # Strength 9 is still within its reach: refused.
    with pytest.raises(AdjudicationRefusal) as caught:
        open_increases.ability_score(index, state, STR)
    assert caught.value.kind is RefusalKind.MISSING_STATE
    assert caught.value.detail.startswith(f"{ASI}/ability_score_improvement gives")


def test_an_open_epic_boon_to_30_can_raise_20_constitution() -> None:
    index, state = selected_index(), _con_20(BOON)
    with pytest.raises(AdjudicationRefusal) as caught:
        open_increases.ability_score(index, state, CON)
    assert caught.value.kind is RefusalKind.MISSING_STATE
    assert caught.value.detail == (
        f"{BOON}/ability_score_increase gives an ability score increase the sheet "
        "does not record, and constitution is one it may raise; make the choice "
        "on the sheet first"
    )


def test_an_unheld_or_recorded_increase_is_not_projected() -> None:
    """Only a held source's unrecorded increase is projected: a feat not on
    the sheet projects nothing, and a recorded one is no longer open."""
    index = selected_index()
    assert fl.open_increases(index, _con_20()) == ()
    recorded = _con_20(ASI)
    recorded = recorded.model_copy(
        update={
            "ability_adjustments": (
                *(recorded.ability_adjustments or ()),
                AbilityAdjustment(
                    ability=STR,
                    amount=2,
                    source=GrantSource(
                        record_key=ASI, component_key="ability_score_improvement"
                    ),
                ),
            )
        }
    )
    assert fl.open_increases(index, recorded) == ()
    assert grants.ability_score(index, recorded, STR)[0] == 10
