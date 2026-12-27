"""CRD Issue 15d (#231) M1 AC2: ``open_maximum.rise`` reads each open
increase's typed cap through the shared projection
(``feat_legality.open_increases`` / ``reach``).

An Ability Score Improvement goes "to a maximum of 20" (``feats.md``:65) and
an Epic Boon's +1 "to a maximum of 30". "When your Constitution modifier
increases by 1, your Hit Point maximum increases by 1 for each level you
have attained" (``character-creation.md``:810), so the rise is the modifier
steps the capped reach adds, times the level (a Wizard 4 here). An
unreadable sheet is unknown (``None``), never an error.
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
from afterworlds.pipeline.rpg import grants, open_maximum
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal
from tests.pipeline.rpg.test_m1_open_increase_projection import ASI, BOON, _con_20
from tests.pipeline.rpg.test_rage import selected_index
from tests.rpg_characters import srd_character
from tests.services.dnd5e_state.test_m1_feat_prerequisite_order import (
    GRAPPLER,
    WIZ_ASI,
)

CON = AbilityScore.CONSTITUTION
LEVELS = 4


def _con(score: int, *feats: str) -> Dnd5eCharacterState:
    """``_con_20`` at Constitution *score*, each of *feats* held with its
    increase unrecorded. Up to 20 the base is *score* - 2 with the Soldier's
    +2; above 20 that +2 stops at its own cap (20), so the base stands for a
    score an earlier Boon raised (the guard alone is under test)."""
    state = _con_20(*feats)
    assert state.ability_scores is not None
    state = state.model_copy(
        update={
            "ability_scores": state.ability_scores.model_copy(
                update={"constitution": score - 2 if score <= 20 else score}
            )
        }
    )
    assert grants.ability_score(selected_index(), state, CON)[0] == score
    return state


@pytest.mark.parametrize(
    ("score", "feats", "steps"),
    [
        # The ordinary cap of 20.
        (20, (ASI,), 0),  # at the cap: no raise (the old reading held 1 step)
        (19, (ASI,), 1),  # +2 stops at 20: 19 (+4) -> 20 (+5)
        (21, (ASI,), 0),  # already past its cap
        # An Epic Boon, to 30.
        (20, (BOON,), 0),  # 21 keeps +5
        (21, (BOON,), 1),  # past 20, still under 30: 22 (+6)
        (30, (BOON,), 0),  # at its cap
        # Both: the capped Improvement first, then the Boon.
        (20, (ASI, BOON), 0),  # 20 -> 20 -> 21
        (21, (ASI, BOON), 1),  # 21 -> 21 -> 22
    ],
)
def test_the_rise_reads_each_typed_cap(
    score: int, feats: tuple[str, ...], steps: int
) -> None:
    assert open_maximum.rise(selected_index(), _con(score, *feats)) == steps * LEVELS


def test_no_open_increase_to_constitution_is_no_rise() -> None:
    assert open_maximum.rise(selected_index(), _con(13)) == 0


def _over_taken() -> Dnd5eCharacterState:
    """Grappler taken twice (no Repeatable subsection, ``feats.md``:17), one
    +1 Strength recorded from it, beside an open Improvement that may reach
    Constitution: the recorded feat increase is judged on any score read,
    and refuses, so Constitution is unreadable."""
    state = _con(13, ASI)
    grappler = FeatSelection(feat_record_key=GRAPPLER, source=WIZ_ASI)
    strength = AbilityAdjustment(
        ability=AbilityScore.STRENGTH,
        amount=1,
        source=GrantSource(record_key=GRAPPLER, component_key="ability_score_increase"),
    )
    return state.model_copy(
        update={
            "feats": (*(state.feats or ()), grappler, grappler),
            "ability_adjustments": (*(state.ability_adjustments or ()), strength),
        }
    )


def test_an_unrecorded_duplicate_boon_is_projected_never_narrower() -> None:
    """Boon of Fate held twice, both increases unrecorded: the score reads
    (no recorded feat increase to judge), and both copies project, 20 -> 22,
    so the hold is never narrower than the legal sheet's. The duplicate
    itself is the sheet legality's to refuse."""
    assert open_maximum.rise(selected_index(), _con(20, BOON, BOON)) == LEVELS


def test_an_over_taken_feat_makes_the_rise_unknown_not_an_error() -> None:
    index, state = selected_index(), _over_taken()
    with pytest.raises(AdjudicationRefusal):
        grants.ability_score(index, state, CON)
    assert open_maximum.rise(index, state) is None


def test_an_unknown_rise_holds_damage_by_name_never_an_assertion() -> None:
    """Production turn reads (``holds``, ``before_damage``) on that sheet:
    the damage that could reach the maximum refuses as a typed refusal;
    damage that cannot reach the stored maximum plays (negative control)."""
    index = selected_index()
    target = srd_character(_over_taken(), index=index)
    assert open_maximum.holds(target)
    with pytest.raises(AdjudicationRefusal) as caught:
        open_maximum.before_damage(target, None, kills_at_zero=False)
    assert "the Hit Point maximum" in caught.value.detail
    open_maximum.before_damage(target, 1, kills_at_zero=False)  # 1 of 22 left


def test_a_capped_increase_does_not_hold_damage() -> None:
    """At the ordinary cap the open Improvement cannot raise the maximum, so
    even unbounded damage is not held by it (old reading: held)."""
    target = srd_character(_con(20, ASI), index=selected_index())
    assert not open_maximum.holds(target)
    open_maximum.before_damage(target, None, kills_at_zero=False)
