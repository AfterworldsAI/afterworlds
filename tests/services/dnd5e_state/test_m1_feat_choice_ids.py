"""CRD Issue 15d (#231) M1 AC2: ``feat_legality``'s revision gate, choice
ids and removals (AC2 integration review of the sheet30 batch).

Before: a stored fault's identity carried no value, so a revision could
change an invalid base score or increase to another invalid one; a feat's
increase was cited by ``record#position``, so after an earlier selection was
removed a new increase minted an id a kept selection already held; and
removing one selection of a repeatable feat left its increase and choice
record behind (only a feat's last selection took them).
"""

from __future__ import annotations

from collections.abc import Callable

import pytest

from afterworlds.api import rpg_sheet as seam
from afterworlds.api.dto import RpgSheetRepairRequest
from afterworlds.ingestion.mechanical.representation import AbilityScore, DieSize
from afterworlds.models.dnd5e_state import (
    AbilityAdjustment,
    Dnd5eCharacterState,
    FeatSelection,
    GrantSource,
    HitPointGain,
    HitPoints,
)
from afterworlds.pipeline.rpg import feat_legality as fl
from afterworlds.pipeline.rpg import sheet_legality
from afterworlds.services import rpg_sheet
from afterworlds.services.dnd5e_state.errors import FailureCode, InvalidStateError
from tests.pipeline.rpg.test_rage import selected_index
from tests.services.dnd5e_state.builders import legal_character
from tests.services.dnd5e_state.conftest import NOW, Table
from tests.services.dnd5e_state.test_sheet_repair import in_story, reloaded

Seeder = Callable[..., None]
SAGE = GrantSource(record_key="character_origins.sage", component_key="ability_scores")
ASI = "feats.ability_score_improvement"
SAGE_PLUS = (
    AbilityAdjustment(ability=AbilityScore.INTELLIGENCE, amount=2, source=SAGE),
    AbilityAdjustment(ability=AbilityScore.WISDOM, amount=1, source=SAGE),
)


def _key(state: Dnd5eCharacterState, kind: str, label_or_suffix: str) -> str:
    index = selected_index()
    return next(
        o.key
        for c in fl.choices(index, state)
        if c.kind == kind
        for o in c.options
        if o.key.endswith(label_or_suffix) or o.label == label_or_suffix
    )


def _fighter_with_two_asis() -> Dnd5eCharacterState:
    """A legal Champion 6 (Ability Score Improvement at 4 and 6), each taken
    through the sheet's own picks: +2 Strength, then +2 Constitution."""
    index = selected_index()
    state = legal_character(
        index,
        "classes.fighter",
        6,
        hit_die=DieSize.D10,
        subclass="classes.fighter.champion",
    ).model_copy(update={"ability_adjustments": SAGE_PLUS})
    for raised in ("+2 Strength", "+2 Constitution"):
        state, _ = fl.edited(index, state, (_key(state, "feat", ASI),), ())
        state, _ = fl.edited(
            index, state, (_key(state, "ability score increase", raised),), ()
        )
    assert fl.failures(index, state) == ()
    return state


def _ids(state: Dnd5eCharacterState) -> list[str]:
    return [c.choice_id for c in state.choices or ()]


def test_repeated_feat_increases_cite_distinct_ids_and_go_with_their_selection(
    table: Table, srd_content: Seeder
) -> None:
    """A third, unearned Ability Score Improvement is named for removal with
    the other two; the player removes the first one (+2 Strength) through
    the sheet: its increase and choice record go with it, the second keeps
    +2 Constitution, and the kept third's increase is offered under a fresh
    id, chosen, and the sheet is legal after reload."""
    index = selected_index()
    two = _fighter_with_two_asis()
    first, second = [f for f in two.feats or () if f.feat_record_key == ASI]
    assert (
        len(set(_ids(two))) == len(_ids(two)) and first.choice_ids != second.choice_ids
    )
    extra = FeatSelection(feat_record_key=ASI, source=first.source)
    maximum, _ = sheet_legality.stated_maximum(
        index,
        two.model_copy(
            update={
                "hit_point_gains": (
                    HitPointGain(method="level_1"),
                    *(HitPointGain(method="fixed") for _ in range(5)),
                )
            }
        ),
    )
    assert maximum is not None
    start = two.model_copy(
        update={
            "feats": (*(two.feats or ()), extra),
            "hit_point_gains": (
                HitPointGain(method="level_1"),
                *(HitPointGain(method="fixed") for _ in range(5)),
            ),
            "hit_points": HitPoints(current=maximum, maximum=maximum, temporary=0),
        }
    )
    story, sheet = in_story(table, srd_content, start)
    view = seam.read_sheet_view(table.factory, story)
    drops = [
        f.key for f in view.grant_findings if f.key.startswith(f"{fl.PREFIX}feat:")
    ]
    assert len(drops) == 3  # each selection of the over-taken feat
    position = (start.feats or ()).index(first)
    (drop,) = [k for k in drops if k.startswith(f"{fl.PREFIX}feat:{position}:")]
    seam.run_sheet_repair(
        table.factory,
        story,
        RpgSheetRepairRequest(
            expected_sheet_revision=1, choose=[], remove=[drop], confirm=True
        ),
    )
    revision, after = reloaded(table, sheet)
    assert revision == 2
    assert not any(i in _ids(after) for i in first.choice_ids)
    assert {(a.ability, a.amount) for a in after.ability_adjustments or ()} == {
        (AbilityScore.INTELLIGENCE, 2),
        (AbilityScore.WISDOM, 1),
        (AbilityScore.CONSTITUTION, 2),
    }
    # The kept third selection's increase is open under an id no choice holds.
    pick = _key(after, "ability score increase", "+2 Dexterity")
    assert not any(f":{i}:" in pick for i in _ids(after))
    view = seam.read_sheet_view(table.factory, story)
    assert pick in {o.key for c in view.grant_choices for o in c.options}
    seam.run_sheet_repair(
        table.factory,
        story,
        RpgSheetRepairRequest(
            expected_sheet_revision=2, choose=[pick], remove=[], confirm=True
        ),
    )
    _, final = reloaded(table, sheet)
    assert fl.failures(index, final) == ()
    assert len(set(_ids(final))) == len(_ids(final))
    cited = [i for f in final.feats or () for i in f.choice_ids]
    assert len(set(cited)) == len(cited)


def test_a_stored_fault_may_shrink_but_never_grow() -> None:
    """Two unearned Ability Score Improvements: removing one leaves the fault
    smaller and the revision (the repair's own gate) passes; adding a third
    is refused."""
    index = selected_index()
    two = _fighter_with_two_asis()
    first = next(f for f in two.feats or () if f.feat_record_key == ASI)
    extra = FeatSelection(feat_record_key=ASI, source=first.source)
    four = two.model_copy(update={"feats": (*(two.feats or ()), extra, extra)})
    drop = next(
        f.key
        for f in fl.findings(index, four)
        if f.key.startswith(f"{fl.PREFIX}feat:{len(four.feats or ()) - 1}:")
    )
    three, _ = fl.edited(index, four, (), (drop,))
    assert any(f.code is FailureCode.INCONSISTENT for f in fl.failures(index, three))
    assert fl.revision_failures(index, four, three) == ()
    five = four.model_copy(update={"feats": (*(four.feats or ()), extra)})
    assert fl.revision_failures(index, four, five) != ()


def test_removing_an_increase_takes_its_choice_record_and_cited_id() -> None:
    """An invalid feat increase removed: its record and the selection's id go,
    so choosing again records one increase, not a second record."""
    index = selected_index()
    two = _fighter_with_two_asis()
    second = [f for f in two.feats or () if f.feat_record_key == ASI][1]
    (cid,) = second.choice_ids
    bad = tuple(
        a.model_copy(update={"amount": 3}) if a.source.choice_id == cid else a
        for a in two.ability_adjustments or ()
    )
    state = two.model_copy(update={"ability_adjustments": bad})
    (drop,) = [f.key for f in fl.findings(index, state) if f":{cid}" in f.key]
    state, _ = fl.edited(index, state, (), (drop,))
    assert cid not in _ids(state)
    assert all(cid not in f.choice_ids for f in state.feats or ())
    state, _ = fl.edited(
        index, state, (_key(state, "ability score increase", "+2 Constitution"),), ()
    )
    assert fl.failures(index, state) == ()
    assert len(set(_ids(state))) == len(_ids(state))


def test_a_stored_fault_changed_is_refused_as_new(
    table: Table, srd_content: Seeder
) -> None:
    """The revision gate keeps a stored fault as it is, never lets it change
    into another wrong value: base Strength 30 kept passes, 31 is refused;
    a stored +3 increase kept passes, +4 is refused (nothing written)."""
    index = selected_index()
    good = legal_character(index).model_copy(update={"ability_adjustments": SAGE_PLUS})
    scores = good.ability_scores
    assert scores is not None
    thirty = good.model_copy(
        update={"ability_scores": scores.model_copy(update={"strength": 30})}
    )
    assert fl.revision_failures(index, thirty, thirty) == ()
    (found,) = fl.revision_failures(
        index,
        thirty,
        good.model_copy(
            update={"ability_scores": scores.model_copy(update={"strength": 31})}
        ),
    )
    assert found.code is FailureCode.BOUND_EXCEEDED and "31" in found.detail

    def plus(n: int) -> Dnd5eCharacterState:
        return good.model_copy(
            update={
                "ability_adjustments": (
                    AbilityAdjustment(
                        ability=AbilityScore.INTELLIGENCE, amount=n, source=SAGE
                    ),
                )
            }
        )

    assert fl.revision_failures(index, plus(3), plus(3)) == ()
    assert fl.revision_failures(index, plus(3), plus(4)) != ()
    # Production revision: the stored +3 sheet cannot become +4.
    story, sheet = in_story(table, srd_content, plus(3))
    del story
    with table.factory() as s, pytest.raises(InvalidStateError):
        rpg_sheet.revise_character(s, sheet, plus(4), expected_revision=1, now=NOW)
    assert reloaded(table, sheet)[1] == plus(3)
