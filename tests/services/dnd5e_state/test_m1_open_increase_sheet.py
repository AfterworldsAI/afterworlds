"""CRD Issue 15d (#231) M1 AC2: the play guard on an unrecorded mandatory
increase (``open_increases``) leaves the surfaces that fix it usable.

A Sage Wizard whose background increase is unrecorded: setup asks for the
choice before Accept, the sheet view offers it with no problem the guard
raised, and the sheet repair records the pick, after which play reads the
raised score where it refused before. Production seams: ``rpg_setup._judge``,
``api.rpg_sheet.read_sheet_view`` / ``run_sheet_repair``.
"""

from __future__ import annotations

from collections.abc import Callable

import pytest

from afterworlds.api import rpg_sheet as seam
from afterworlds.api.dto import RpgSheetRepairRequest
from afterworlds.ingestion.mechanical.representation import AbilityScore, DieSize
from afterworlds.models.dnd5e_state import Dnd5eCharacterState, HitPointGain, HitPoints
from afterworlds.pipeline.rpg import open_increases
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal
from afterworlds.services import rpg_setup
from tests.pipeline.orchestrator.test_m1_open_increase_turn import GRAPPLER, _grappler
from tests.pipeline.rpg.test_rage import selected_index
from tests.services.dnd5e_state.builders import legal_character
from tests.services.dnd5e_state.conftest import NOW, Table
from tests.services.dnd5e_state.test_sheet_repair import in_story, reloaded

Seeder = Callable[..., None]
SAGE = "character_origins.sage"


def _bare_sage() -> Dnd5eCharacterState:
    """Constitution 13 (+1): 7 Hit Points at level 1."""
    state = legal_character(selected_index(), "classes.wizard", 1, hit_die=DieSize.D6)
    return state.model_copy(
        update={
            "ability_adjustments": (),
            "hit_point_gains": (HitPointGain(method="level_1"),),
            "hit_points": HitPoints(current=7, maximum=7, temporary=0),
        }
    )


def test_setup_judges_an_open_feat_increase_as_before(
    table: Table, srd_content: Seeder
) -> None:
    """Setup asks for a background's increase in the proposal (its own
    rule) and offers a feat's own increase on the setup screen
    (``test_m1_setup_feat_increase``): Grappler's open +1 is the one problem
    the recorded +1 does not have, and no note defers it. The play guard is
    not on setup's path."""
    in_story(table, srd_content, _bare_sage())

    def judged(state: Dnd5eCharacterState) -> tuple[list[str], list[str]]:
        with table.factory() as s:
            _, problems, notes = rpg_setup._judge(
                s, table.package, state.model_dump(mode="json"), [], now=NOW
            )
        return problems, notes

    open_problems, open_notes = judged(_grappler(increase=False))
    (extra,) = set(open_problems) - set(judged(_grappler(increase=True))[0])
    assert f"{GRAPPLER}/ability_score_increase" in extra
    assert "picks it on the setup screen" in extra
    assert not [n for n in open_notes if GRAPPLER in n and "after setup" in n]


def test_the_sheet_offers_and_records_the_increase_play_asks_for(
    table: Table, srd_content: Seeder
) -> None:
    story, sheet = in_story(table, srd_content, _bare_sage())
    index = selected_index()
    _, stored = reloaded(table, sheet)
    with pytest.raises(AdjudicationRefusal):
        open_increases.ability_score(index, stored, AbilityScore.INTELLIGENCE)
    view = seam.read_sheet_view(table.factory, story)
    assert view.grant_problems == [] and view.problems == []
    [choice] = [c for c in view.grant_choices if c.kind == "ability score increase"]
    assert choice.source == f"{SAGE}/ability_scores"
    pick = next(
        o.key
        for o in choice.options
        if set(o.key.rsplit(":", 1)[-1].split(",")) == {"intelligence=2", "wisdom=1"}
    )
    done = seam.run_sheet_repair(
        table.factory,
        story,
        RpgSheetRepairRequest(
            expected_sheet_revision=1, choose=[pick], remove=[], confirm=True
        ),
    )
    assert done.sheet_revision == 2
    revision, after = reloaded(table, sheet)
    assert revision == 2 and after.ability_scores is not None
    assert open_increases.ability_score(index, after, AbilityScore.INTELLIGENCE) == (
        after.ability_scores.intelligence + 2,
        (f"{SAGE}/ability_scores",),
    )
