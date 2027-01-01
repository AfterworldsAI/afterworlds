"""#231 M2 -- Tactical Mind's hidden failed-check preference taken with the
Fighter 2 level that gains it, through the sheet seam on a real database
(offer, preview, confirm, the ``advanced`` event, absent keeps Second Wind,
``player_rolls``' stored request), and never on a companion's sheet.

On the bound release (C28 types Tactical Mind); every step is the seam's
own, validation included.
"""

from __future__ import annotations

from collections.abc import Callable
from uuid import UUID

import pytest

from afterworlds.api import rpg_sheet as seam
from afterworlds.api.dto import RpgSheetAdvanceRequest
from afterworlds.ingestion.mechanical.representation import DieSize
from afterworlds.models.dnd5e_state import Dnd5eCharacterState, HitPointGain
from afterworlds.models.enums import DiceHandling
from afterworlds.pipeline.rpg import advancement, sheet_legality
from afterworlds.services import rpg_sheet
from afterworlds.services.dnd5e_state.errors import InvalidStateError
from tests.services.dnd5e_state.builders import legal_character, real_index
from tests.services.dnd5e_state.conftest import NOW, Table
from tests.services.dnd5e_state.test_sheet_advancement import events, set_dice
from tests.services.dnd5e_state.test_sheet_repair import in_story, reloaded

Seeder = Callable[..., None]
FIGHTER = "classes.fighter"
SPEND = "spend"
TOLD = "Hidden failed ability checks spend Second Wind on Tactical Mind"


def _fighter_1() -> Dnd5eCharacterState:
    """A legal stored Fighter 1 at the Experience Points that reach 2."""
    index = real_index()
    table = advancement.thresholds(index)
    assert table is not None
    state = legal_character(index, FIGHTER, 1, hit_die=DieSize.D10).model_copy(
        update={
            "hit_point_gains": (HitPointGain(method="level_1"),),
            "experience_points": table[1],
        }
    )
    maximum, _ = sheet_legality.stated_maximum(index, state)
    assert maximum is not None and state.hit_points is not None
    return state.model_copy(
        update={
            "hit_points": state.hit_points.model_copy(
                update={"maximum": maximum, "current": maximum}
            )
        }
    )


def _request(confirm: bool, **picks: object) -> RpgSheetAdvanceRequest:
    return RpgSheetAdvanceRequest.model_validate(
        {
            "expected_sheet_revision": 1,
            "class_record_key": FIGHTER,
            "method": "fixed",
            "confirm": confirm,
            **picks,
        }
    )


def _offered(table: Table, story: UUID) -> bool:
    (offer,) = [
        o
        for o in seam.read_sheet_view(table.factory, story).offers
        if o.class_record_key == FIGHTER
    ]
    return offer.tactical_mind_preference_offered


def test_set_with_the_level_through_the_seam(table: Table, srd_content: Seeder) -> None:
    story, sheet = in_story(table, srd_content, old := _fighter_1())
    assert _offered(table, story) is True
    preview = seam.run_sheet_advance(
        table.factory, story, _request(False, tactical_mind_hidden_fail=SPEND)
    )
    assert preview.level_gain is not None
    assert preview.level_gain.tactical_mind_hidden_fail == SPEND
    assert TOLD in preview.level_gain.grants
    assert reloaded(table, sheet) == (1, old)
    done = seam.run_sheet_advance(
        table.factory, story, _request(True, tactical_mind_hidden_fail=SPEND)
    )
    assert done.level == 2
    assert reloaded(table, sheet)[1].tactical_mind_hidden_fail == SPEND
    ((kind, _, _, payload),) = events(table, story)
    assert kind == "advanced"
    assert payload["picks"]["tactical_mind_hidden_fail"] == SPEND
    assert payload["before"]["tactical_mind_hidden_fail"] is None
    assert payload["after"]["tactical_mind_hidden_fail"] == SPEND


def test_absent_keeps_second_wind(table: Table, srd_content: Seeder) -> None:
    story, sheet = in_story(table, srd_content, _fighter_1())
    seam.run_sheet_advance(table.factory, story, _request(True))
    state = reloaded(table, sheet)[1]
    assert state.tactical_mind_hidden_fail is None
    assert len(state.level_history or ()) == 2


def test_a_player_rolled_level_keeps_it_with_the_request(
    table: Table, srd_content: Seeder
) -> None:
    story, sheet = in_story(table, srd_content, _fighter_1())
    set_dice(table, story, DiceHandling.PLAYER_ROLLS)
    rolled = {"method": "rolled", "tactical_mind_hidden_fail": SPEND}
    seam.run_sheet_advance(table.factory, story, _request(True, **rolled))
    view = seam.read_sheet_view(table.factory, story)
    assert view.die_request is not None
    assert view.die_request.tactical_mind_hidden_fail == SPEND
    assert reloaded(table, sheet)[1].tactical_mind_hidden_fail is None
    done = seam.run_sheet_advance(
        table.factory, story, _request(True, method="rolled", roll=4)
    )
    assert done.level == 2
    assert reloaded(table, sheet)[1].tactical_mind_hidden_fail == SPEND


def test_never_set_on_a_companions_sheet(table: Table, srd_content: Seeder) -> None:
    from afterworlds.models.rpg import CompanionItem
    from tests.services.dnd5e_state.test_companion_bind import (
        _bind,
        _proposal,
        _story,
    )
    from tests.services.dnd5e_state.test_starting_equipment import (
        COMPANION_FIGHTER_C_SAGE_B,
        _companion_sheet,
    )

    story, _ = _story(table, srd_content)
    # C28 binds a companion with its starting equipment (its picks, holdings).
    sheet = _bind(
        table,
        story,
        _proposal(
            sheet=_companion_sheet(204),
            starting_equipment=COMPANION_FIGHTER_C_SAGE_B,
            holdings=(CompanionItem(record_key="equipment.adventuring_gear.rope"),),
        ),
    )
    with (
        pytest.raises(InvalidStateError, match="Sojourner's alone"),
        table.factory() as s,
    ):
        rpg_sheet.advance(
            s,
            story,
            FIGHTER,
            "fixed",
            expected_revision=0,
            confirm=False,
            dice=None,  # type: ignore[arg-type]
            now=NOW,
            picks=advancement.LevelPicks(tactical_mind_hidden_fail=SPEND),
            companion=sheet,
        )
