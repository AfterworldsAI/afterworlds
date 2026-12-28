"""CRD Issue 15d (#231) M1 AC2: the sheet repair never settles the Hit Point
maximum below what an unrecorded increase may raise it to
(``rpg_sheet._open_maximum_hold``; ``open_maximum`` is play's side).

The bare Sage Wizard 1 (Constitution 13, its background increase
unrecorded) through the production repair (``rpg_sheet.repair``) and
reload. Its build states 7 Hit Points without the increase, and 8 with a
Constitution +1 or +2 (``character-creation.md``:810).
* A legacy maximum of 8, which a Constitution pick would make right, is
  never lowered before the choice. The pick keeps it. Another pick lowers
  it, as the build then states.
* A maximum of 7 is raised by the Constitution pick, and current Hit Points
  stay put.
* A reduction that may leave no maximum is not held for the GameMaster's
  death ruling until the choice is made. One that leaves none whatever the
  pick is held as before.
* Control: the same sheet with its increase recorded is repaired as before.
"""

from __future__ import annotations

from collections.abc import Callable

import pytest

from afterworlds.api import rpg_sheet as seam
from afterworlds.api.dto import RpgSheetRepairRequest
from afterworlds.ingestion.mechanical.representation import AbilityScore
from afterworlds.models.dnd5e_state import (
    AbilityAdjustment,
    Dnd5eCharacterState,
    FeatSelection,
    GrantSource,
    HitPointGain,
    HitPoints,
)
from afterworlds.pipeline.rpg import feat_legality as fl
from afterworlds.pipeline.rpg import open_maximum, sheet_legality
from afterworlds.services import rpg_sheet
from afterworlds.services.dnd5e_state.errors import FailureCode, InvalidStateError
from tests.pipeline.rpg.test_rage import selected_index
from tests.services.dnd5e_state.conftest import NOW, Table
from tests.services.dnd5e_state.test_m1_feat_choice_ids import (
    ASI,
    _fighter_with_two_asis,
)
from tests.services.dnd5e_state.test_m1_open_increase_sheet import _bare_sage
from tests.services.dnd5e_state.test_sheet_repair import in_story, reloaded

Seeder = Callable[..., None]
SAGE = "character_origins.sage/ability_scores"
_KEY = "feat_legality:raise:character_origins.sage:ability_scores:-:-:"
CON_PICK = f"{_KEY}constitution=2,intelligence=1"
OTHER_PICK = f"{_KEY}intelligence=2,wisdom=1"


def _sage(
    current: int, maximum: int, reduction: int | None = None
) -> Dnd5eCharacterState:
    return _bare_sage().model_copy(
        update={
            "hit_points": HitPoints(
                current=current,
                maximum=maximum,
                temporary=0,
                maximum_reduction=reduction,
            )
        }
    )


def _repair(
    table: Table, story: object, *choose: str, confirm: bool = True
) -> rpg_sheet.RepairProposal:
    with table.factory() as s, s.begin():
        return rpg_sheet.repair(
            s,
            story,  # type: ignore[arg-type]
            None,
            expected_revision=1,
            confirm=confirm,
            now=NOW,
            choose=choose,
        )


def _asks_first(table: Table, story: object, sheet: object, what: str) -> None:
    before = reloaded(table, sheet)  # type: ignore[arg-type]
    with pytest.raises(InvalidStateError) as caught:
        _repair(table, story)
    [failure] = caught.value.failures
    assert failure.code is FailureCode.MISSING_STATE
    assert failure.detail.startswith(f"{SAGE} gives an ability score increase")
    assert "make the choice on the sheet first" in failure.detail
    assert what in failure.detail
    assert reloaded(table, sheet) == before  # type: ignore[arg-type]


def test_a_maximum_the_constitution_pick_makes_right_is_not_lowered_first(
    table: Table, srd_content: Seeder
) -> None:
    story, sheet = in_story(table, srd_content, _sage(current=8, maximum=8))
    _asks_first(table, story, sheet, "this repair would lower the Hit Point maximum")
    done = _repair(table, story, CON_PICK)
    assert (done.maximum_from, done.maximum_to) == (8, 8)
    revision, after = reloaded(table, sheet)
    assert revision == 2 and after.hit_points == HitPoints(
        current=8, maximum=8, temporary=0
    )
    assert after.ability_scores is not None
    assert after.ability_scores.constitution == 13  # base kept; +2 recorded


def test_the_api_seam_offers_the_choice_and_records_it(
    table: Table, srd_content: Seeder
) -> None:
    """``api.rpg_sheet``: the view names the maximum problem with the choice
    to make first and offers the increase; the repair the refusal asks for
    goes through the player's own route."""
    story, sheet = in_story(table, srd_content, _sage(current=8, maximum=8))
    view = seam.read_sheet_view(table.factory, story)
    [problem] = view.problems
    assert "record 7" in problem.detail and "choose that first" in problem.detail
    [choice] = [c for c in view.grant_choices if c.kind == "ability score increase"]
    assert choice.source == SAGE and CON_PICK in {o.key for o in choice.options}
    done = seam.run_sheet_repair(
        table.factory,
        story,
        RpgSheetRepairRequest(
            expected_sheet_revision=1, choose=[CON_PICK], remove=[], confirm=True
        ),
    )
    assert done.sheet_revision == 2 and (done.maximum_hp, done.current_hp) == (8, 8)
    assert seam.read_sheet_view(table.factory, story).problems == []
    assert reloaded(table, sheet)[1].hit_points == HitPoints(
        current=8, maximum=8, temporary=0
    )


def test_another_pick_lowers_the_maximum_as_its_build_states(
    table: Table, srd_content: Seeder
) -> None:
    story, sheet = in_story(table, srd_content, _sage(current=8, maximum=8))
    done = _repair(table, story, OTHER_PICK)
    assert (done.maximum_to, done.current_to) == (7, 7)
    _, after = reloaded(table, sheet)
    assert after.hit_points == HitPoints(current=7, maximum=7, temporary=0)


def test_the_constitution_pick_raises_the_maximum_and_not_current_hit_points(
    table: Table, srd_content: Seeder
) -> None:
    """Production before/after: 3 of 7, then 3 of 8, across reload."""
    story, sheet = in_story(table, srd_content, _sage(current=3, maximum=7))
    done = _repair(table, story, CON_PICK)
    assert (done.maximum_from, done.maximum_to) == (7, 8)
    assert (done.current_from, done.current_to) == (3, 3)
    _, after = reloaded(table, sheet)
    assert after.hit_points == HitPoints(current=3, maximum=8, temporary=0)


def test_a_reduction_the_pick_may_survive_is_not_held_for_a_death_ruling(
    table: Table, srd_content: Seeder
) -> None:
    """A legacy 6 corrected: 7 less 7 leaves none on the build as recorded,
    8 less 7 leaves 1."""
    story, sheet = in_story(table, srd_content, _sage(3, 6, reduction=7))
    _asks_first(table, story, sheet, "the reduction may leave no Hit Point maximum")


def test_a_reduction_no_pick_survives_is_held_as_before(
    table: Table, srd_content: Seeder
) -> None:
    """8 less 8 leaves none whatever the pick: held for the GameMaster."""
    story, _ = in_story(table, srd_content, _sage(3, 6, reduction=8))
    assert _repair(table, story, confirm=False).held


def test_control_a_recorded_increase_is_repaired_as_before(
    table: Table, srd_content: Seeder
) -> None:
    """Intelligence +2 and Wisdom +1 recorded: the legacy 8 is lowered to the
    7 the build states, with no choice to ask."""
    source = GrantSource(
        record_key="character_origins.sage", component_key="ability_scores"
    )
    recorded = _sage(current=8, maximum=8).model_copy(
        update={
            "ability_adjustments": (
                AbilityAdjustment(
                    ability=AbilityScore.INTELLIGENCE, amount=2, source=source
                ),
                AbilityAdjustment(ability=AbilityScore.WISDOM, amount=1, source=source),
            )
        }
    )
    story, sheet = in_story(table, srd_content, recorded)
    done = _repair(table, story)
    assert (done.maximum_from, done.maximum_to) == (8, 7)
    _, after = reloaded(table, sheet)
    assert after.hit_points == HitPoints(current=7, maximum=7, temporary=0)


def test_an_unreadable_constitution_still_lets_the_feat_removal_through(
    table: Table, srd_content: Seeder
) -> None:
    """An over-taken Ability Score Improvement leaves Constitution unreadable
    (``grants`` refuses it) while its increase is open. The review still
    names the feat removals, and the removal repair is not crashed by the
    Hit Point check: the unreadable score counts as one the increase may
    raise (as ``open_increases`` reads it), never as none."""
    index = selected_index()
    two = _fighter_with_two_asis()
    gains = (
        HitPointGain(method="level_1"),
        *(HitPointGain(method="fixed") for _ in range(5)),
    )
    maximum, _ = sheet_legality.stated_maximum(
        index, two.model_copy(update={"hit_point_gains": gains})
    )
    assert maximum is not None
    first = next(f for f in two.feats or () if f.feat_record_key == ASI)
    start = two.model_copy(
        update={
            "feats": (
                *(two.feats or ()),
                FeatSelection(feat_record_key=ASI, source=first.source),
            ),
            "hit_point_gains": gains,
            # Above the stated maximum, so the review names the maximum too.
            "hit_points": HitPoints(current=maximum, maximum=maximum + 1, temporary=0),
        }
    )
    assert open_maximum.rise(index, start) is None
    story, sheet = in_story(table, srd_content, start)
    view = seam.read_sheet_view(table.factory, story)
    drops = [
        f.key for f in view.grant_findings if f.key.startswith(f"{fl.PREFIX}feat:")
    ]
    assert len(drops) == 3
    position = (start.feats or ()).index(first)
    (drop,) = [k for k in drops if k.startswith(f"{fl.PREFIX}feat:{position}:")]
    # The increase cannot be picked while the feat is over-taken ("the
    # Constitution modifier is not established"), so the removal goes first.
    seam.run_sheet_repair(
        table.factory,
        story,
        RpgSheetRepairRequest(
            expected_sheet_revision=1, choose=[], remove=[drop], confirm=True
        ),
    )
    revision, after = reloaded(table, sheet)
    assert revision == 2
    assert after.hit_points is not None
    # Asking first was futile, so the repair went first as before this
    # change; the pick then puts the maximum right.
    assert after.hit_points.maximum == maximum
    view = seam.read_sheet_view(table.factory, story)
    pick = next(
        o.key
        for c in view.grant_choices
        for o in c.options
        if o.key.endswith("constitution=2")
    )
    seam.run_sheet_repair(
        table.factory,
        story,
        RpgSheetRepairRequest(
            expected_sheet_revision=2, choose=[pick], remove=[], confirm=True
        ),
    )
    _, final = reloaded(table, sheet)
    assert fl.failures(index, final) == ()
    assert final.hit_points is not None and final.hit_points.maximum > maximum
