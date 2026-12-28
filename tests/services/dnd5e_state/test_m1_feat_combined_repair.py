"""CRD Issue 15d (#231) M1 AC2: one sheet repair that removes a feat
selection and picks a kept selection's open increase
(``feat_legality.edited``; hp31 hold 11).

A pick key names its selection by position and minted choice id, both
read on the sheet the player saw. Removals shift both, so the pick is
carried to the same option of the same selection's increase and judged on
the post-removal sheet. A pick on a removed selection, or a feat increase
key the sheet did not offer, is refused with nothing written; it is never
moved onto another selection.

The over-taken Champion 6 (``_fighter_with_two_asis`` plus a third Ability
Score Improvement) stores the Hit Points its build states once the kept
selection's increase is +2 Constitution. Removing the over-taken selection
alone clamps current Hit Points. Pairing that removal with the
Constitution pick in one request keeps them.
"""

from __future__ import annotations

from collections.abc import Callable

import pytest

from afterworlds.api import rpg_sheet as seam
from afterworlds.api.dto import RpgSheetRepairRequest
from afterworlds.api.errors import ApiErrorCode, ApiErrorResponse
from afterworlds.ingestion.mechanical.representation import AbilityScore
from afterworlds.models.dnd5e_state import (
    Dnd5eCharacterState,
    FeatSelection,
    HitPointGain,
    HitPoints,
)
from afterworlds.pipeline.rpg import feat_legality as fl
from afterworlds.pipeline.rpg import sheet_legality
from afterworlds.services.dnd5e_state.errors import InvalidStateError
from tests.pipeline.rpg.test_rage import selected_index
from tests.services.dnd5e_state.conftest import Table
from tests.services.dnd5e_state.test_m1_feat_choice_ids import (
    ASI,
    _fighter_with_two_asis,
)
from tests.services.dnd5e_state.test_sheet_repair import in_story, reloaded

Seeder = Callable[..., None]
GAINS = (
    HitPointGain(method="level_1"),
    *(HitPointGain(method="fixed") for _ in range(5)),
)
CON_2 = "constitution=2"


def _over_taken(open_first: bool) -> Dnd5eCharacterState:
    """Champion 6 with a third, uncited Ability Score Improvement: last
    (``open_first`` False) or just before the two cited ones."""
    two = _fighter_with_two_asis()
    feats = list(two.feats or ())
    first = next(i for i, f in enumerate(feats) if f.feat_record_key == ASI)
    extra = FeatSelection(feat_record_key=ASI, source=feats[first].source)
    feats.insert(first if open_first else len(feats), extra)
    return two.model_copy(update={"feats": tuple(feats), "hit_point_gains": GAINS})


def _with_hp(state: Dnd5eCharacterState, hp: int) -> Dnd5eCharacterState:
    return state.model_copy(
        update={"hit_points": HitPoints(current=hp, maximum=hp, temporary=0)}
    )


def _drop(state: Dnd5eCharacterState, position: int) -> str:
    (key,) = [
        f.key
        for f in fl.findings(selected_index(), state)
        if f.key.startswith(f"{fl.PREFIX}feat:{position}:")
    ]
    return key


def _pick(state: Dnd5eCharacterState, position: int, suffix: str = CON_2) -> str:
    (key,) = [
        o.key
        for c in fl.choices(selected_index(), state)
        for o in c.options
        if o.key.endswith(suffix) and f":{position}:" in o.key
    ]
    return key


def _maximum(state: Dnd5eCharacterState) -> int:
    maximum, _ = sheet_legality.stated_maximum(selected_index(), state)
    assert maximum is not None
    return maximum


def _cited_constitution(state: Dnd5eCharacterState) -> int:
    return sum(
        a.amount
        for a in state.ability_adjustments or ()
        if a.ability is AbilityScore.CONSTITUTION
    )


def _refused(
    table: Table, story: object, choose: list[str], remove: list[str], why: str
) -> None:
    with pytest.raises(ApiErrorResponse) as caught:
        _repair(table, story, 1, choose, remove)
    assert caught.value.status_code == 422
    assert caught.value.error.error_code is ApiErrorCode.VALIDATION_FAILED
    assert why in (caught.value.error.detail or {}).get("problems", "")


def _repair(
    table: Table, story: object, revision: int, choose: list[str], remove: list[str]
) -> None:
    seam.run_sheet_repair(
        table.factory,
        story,  # type: ignore[arg-type]
        RpgSheetRepairRequest(
            expected_sheet_revision=revision,
            choose=choose,
            remove=remove,
            confirm=True,
        ),
    )


def test_pure_edit_carries_the_pick_to_the_kept_selection() -> None:
    """``edited`` alone: the pre-removal key (position 3, id #2) lands on
    the same selection, now position 2, under the id the post-removal sheet
    offers; the result has no feat problem and +4 Constitution."""
    index = selected_index()
    start = _over_taken(open_first=False)
    first = next(i for i, f in enumerate(start.feats or ()) if f.choice_ids)
    pick = _pick(start, 3)
    # What ``edited`` reads as offered is what the sheet offers.
    positioned = {
        fl._option_key(i.source, o, i.position)
        for i in fl.open_increases(index, start)
        if i.position is not None and i.options
        for o in i.options
    }
    shown = {o.key for c in fl.choices(index, start) for o in c.options}
    assert positioned and positioned == {
        k for k in shown if k.startswith(f"{fl.PREFIX}raise:") and ":-:" not in k
    }
    done, _ = fl.edited(index, start, (pick,), (_drop(start, first),))
    assert fl.failures(index, done) == ()
    assert _cited_constitution(done) == 4
    kept = (done.feats or ())[2]
    assert kept.feat_record_key == ASI and len(kept.choice_ids) == 1
    assert {a.source.choice_id for a in done.ability_adjustments or ()} >= set(
        kept.choice_ids
    )


def test_removal_with_the_constitution_pick_keeps_current_hit_points(
    table: Table, srd_content: Seeder
) -> None:
    """hp31 hold 11 (53/53 there): the stored maximum is the build's with
    the kept selection at +2 Constitution. Control: removal alone clamps
    current to the lower maximum. Paired with the pick in one request,
    current and maximum stay."""
    index = selected_index()
    start = _over_taken(open_first=False)
    first = next(i for i, f in enumerate(start.feats or ()) if f.choice_ids)
    drop, pick = _drop(start, first), _pick(start, 3)
    target = _maximum(fl.edited(index, start, (pick,), (drop,))[0])
    removed_only = _maximum(fl.edited(index, start, (), (drop,))[0])
    assert removed_only < target  # removal alone would clamp
    start = _with_hp(start, target)

    # Control: removal alone.
    story, sheet = in_story(table, srd_content, start)
    view = seam.read_sheet_view(table.factory, story)
    assert drop in {f.key for f in view.grant_findings}
    assert pick in {o.key for c in view.grant_choices for o in c.options}
    _repair(table, story, 1, [], [drop])
    _, alone = reloaded(table, sheet)
    assert alone.hit_points == HitPoints(
        current=removed_only, maximum=removed_only, temporary=0
    )

    # Paired: the same keys the view offered, one request.
    story, sheet = in_story(table, srd_content, start)
    _repair(table, story, 1, [pick], [drop])
    revision, after = reloaded(table, sheet)
    assert revision == 2
    assert fl.failures(index, after) == ()
    assert after.hit_points == HitPoints(current=target, maximum=target, temporary=0)
    assert _cited_constitution(after) == 4
    assert [f.feat_record_key for f in after.feats or ()].count(ASI) == 2


def test_reversed_order_removes_the_later_selection(
    table: Table, srd_content: Seeder
) -> None:
    """The open selection comes first; the later +2 Constitution selection
    is removed and its +2 re-chosen on the open one. Position stays, the
    minted id shifts; Hit Points stay."""
    index = selected_index()
    start = _over_taken(open_first=True)
    feats = start.feats or ()
    open_at = next(
        i for i, f in enumerate(feats) if f.feat_record_key == ASI and not f.choice_ids
    )
    later = max(i for i, f in enumerate(feats) if f.choice_ids)
    drop, pick = _drop(start, later), _pick(start, open_at)
    done, _ = fl.edited(index, start, (pick,), (drop,))
    target = _maximum(done)
    legal = _fighter_with_two_asis().model_copy(update={"hit_point_gains": GAINS})
    assert target == _maximum(legal)
    # Removal alone drops the +2 Constitution, so it would clamp.
    assert _maximum(fl.edited(index, start, (), (drop,))[0]) < target
    start = _with_hp(start, target)
    story, sheet = in_story(table, srd_content, start)
    _repair(table, story, 1, [pick], [drop])
    revision, after = reloaded(table, sheet)
    assert revision == 2 and fl.failures(index, after) == ()
    assert after.hit_points == HitPoints(current=target, maximum=target, temporary=0)
    assert _cited_constitution(after) == 2
    kept = (after.feats or ())[open_at]
    assert kept.feat_record_key == ASI and kept.choice_ids


def test_a_pick_on_the_removed_selection_is_refused_with_nothing_written(
    table: Table, srd_content: Seeder
) -> None:
    index = selected_index()
    start = _with_hp(_over_taken(open_first=False), 40)
    with pytest.raises(InvalidStateError, match="removed in the same repair"):
        fl.edited(index, start, (_pick(start, 3),), (_drop(start, 3),))
    story, sheet = in_story(table, srd_content, start)
    _refused(
        table,
        story,
        [_pick(start, 3)],
        [_drop(start, 3)],
        "removed in the same repair",
    )
    assert reloaded(table, sheet) == (1, start)


def test_a_removed_selections_key_equal_to_a_survivors_offer_is_refused() -> None:
    """Two uncited extra selections (positions 3 and 4); removing 3 gives
    the survivor exactly the key position 3 had (``…:3:…#2:…``). That key
    is refused, not applied to the survivor; the survivor's own key lands
    on it."""
    index = selected_index()
    over = _over_taken(open_first=False)
    extra = (over.feats or ())[3]
    start = over.model_copy(update={"feats": (*(over.feats or ()), extra)})
    drop = _drop(start, 3)
    gone, survivor = _pick(start, 3), _pick(start, 4)
    removed_only, _ = fl.edited(index, start, (), (drop,))
    assert _pick(removed_only, 3) == gone  # the collision
    with pytest.raises(InvalidStateError, match="removed in the same repair"):
        fl.edited(index, start, (gone,), (drop,))
    # Still three selections for two entitled: only the pick's landing is read.
    done, _ = fl.edited(index, start, (survivor,), (drop,))
    assert _cited_constitution(done) == 4
    assert (done.feats or ())[3].choice_ids == ("feats.ability_score_improvement#2",)


def test_a_post_removal_key_is_never_moved_onto_another_selection(
    table: Table, srd_content: Seeder
) -> None:
    """The key the sheet would offer only after the removal (position 2,
    id #0) names, on the sheet the player saw, the cited +2 Constitution
    selection. It is refused, not applied to whatever sits at position 2
    afterwards; a key never offered is refused as before."""
    index = selected_index()
    start = _with_hp(_over_taken(open_first=False), 40)
    first = next(i for i, f in enumerate(start.feats or ()) if f.choice_ids)
    drop = _drop(start, first)
    later = _pick(fl.edited(index, start, (), (drop,))[0], 2)
    assert later not in {o.key for c in fl.choices(index, start) for o in c.options}
    for key in (later, f"{fl.PREFIX}raise:nonsense"):
        with pytest.raises(InvalidStateError, match="not one the sheet offers"):
            fl.edited(index, start, (key,), (drop,))
    story, sheet = in_story(table, srd_content, start)
    _refused(table, story, [later], [drop], "not one the sheet offers")
    assert reloaded(table, sheet) == (1, start)


def test_without_removals_picks_are_judged_as_before() -> None:
    """No removal: the offered key applies unchanged; a twice-applied pick
    is refused on the state it is made on."""
    index = selected_index()
    start = _over_taken(open_first=False)
    pick = _pick(start, 3)
    done, _ = fl.edited(index, start, (pick,), ())
    assert pick.split(":")[5] in (done.feats or ())[3].choice_ids
    with pytest.raises(InvalidStateError, match="not one the sheet offers"):
        fl.edited(index, done, (pick,), ())
