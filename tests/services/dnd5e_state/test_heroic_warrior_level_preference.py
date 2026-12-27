"""#231 C24 -- Heroic Warrior's hidden-roll preference taken with the level
that gains it, through the sheet seam on a real database (preview, confirm,
the ``advanced`` event, a retry, and ``player_rolls``' stored request).

Fighter 10 is not yet an admitted advancement level (its fourth Weapon
Mastery and other features are unreviewed: ``advancement.REVIEWED_LEVELS``),
so these run beneath :func:`advancement.gain_refusal`; every other part of
the offer, the picks and the write runs as it does. Admitting Fighter 10 is
not this change.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any
from uuid import UUID

import pytest

from afterworlds.api import rpg_sheet as seam
from afterworlds.api.dto import RpgSheetAdvanceRequest
from afterworlds.api.errors import ApiErrorResponse
from afterworlds.ingestion.mechanical.representation import DieSize
from afterworlds.models.dnd5e_state import Dnd5eCharacterState, HitPointGain
from afterworlds.models.enums import DiceHandling
from afterworlds.pipeline.rpg import advancement, sheet_legality
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from tests.services.dnd5e_state.builders import (
    legal_character,
    real_index,
    with_feat_picks,
    with_mastery,
)
from tests.services.dnd5e_state.conftest import Table
from tests.services.dnd5e_state.test_sheet_advancement import events, set_dice
from tests.services.dnd5e_state.test_sheet_repair import in_story, reloaded

Seeder = Callable[..., None]
FIGHTER = "classes.fighter"
REROLL = "reroll_natural_1"
TOLD = (
    "Hidden D20 Tests rolling a natural 1 spend Heroic Inspiration to reroll "
    "(Heroic Warrior)"
)


@pytest.fixture(autouse=True)
def _beneath_admission(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(advancement, "gain_refusal", lambda *_: None)
    # Fighter 10's fifth Weapon Mastery kind is part of what is unreviewed
    # (gain_refusal refuses that growth): model it here, test-only, so the
    # revision gate still judges the whole gained sheet.
    gained = advancement.gained

    def _with_fifth_kind(
        index: AuthorityIndex, *args: Any
    ) -> tuple[Dnd5eCharacterState, tuple[str, ...]]:
        state, told = gained(index, *args)
        return with_mastery(index, state), told

    monkeypatch.setattr(advancement, "gained", _with_fifth_kind)


def _champion_9() -> Dnd5eCharacterState:
    """A legal stored Champion 9 at the Experience Points that reach 10."""
    index = real_index()
    # Its Ability Score Improvement feats taken: a level waits for them.
    state = with_feat_picks(
        index,
        legal_character(
            index, FIGHTER, 9, hit_die=DieSize.D10, subclass="classes.fighter.champion"
        ),
    )
    table = advancement.thresholds(index)
    assert table is not None
    state = state.model_copy(
        update={
            "hit_point_gains": (HitPointGain(method="level_1"),)
            + (HitPointGain(method="fixed"),) * 8,
            "experience_points": table[9],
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


def _offer(table: Table, story: UUID) -> bool:
    (offer,) = [
        o
        for o in seam.read_sheet_view(table.factory, story).offers
        if o.class_record_key == FIGHTER
    ]
    return offer.heroic_inspiration_preference_offered


def test_set_with_the_level_through_the_seam(table: Table, srd_content: Seeder) -> None:
    story, sheet = in_story(table, srd_content, old := _champion_9())
    assert _offer(table, story) is True
    preview = seam.run_sheet_advance(
        table.factory, story, _request(False, heroic_inspiration_hidden_reroll=REROLL)
    )
    assert preview.level_gain is not None
    assert preview.level_gain.heroic_inspiration_hidden_reroll == REROLL
    assert TOLD in preview.level_gain.grants
    assert reloaded(table, sheet) == (1, old)
    done = seam.run_sheet_advance(
        table.factory, story, _request(True, heroic_inspiration_hidden_reroll=REROLL)
    )
    assert done.level == 10
    assert reloaded(table, sheet)[1].heroic_inspiration_hidden_reroll == REROLL
    ((kind, _, _, payload),) = events(table, story)
    assert kind == "advanced"
    assert payload["picks"]["heroic_inspiration_hidden_reroll"] == REROLL
    assert payload["before"]["heroic_inspiration_hidden_reroll"] is None
    assert payload["after"]["heroic_inspiration_hidden_reroll"] == REROLL
    # A retry is stale.
    with pytest.raises(ApiErrorResponse) as caught:
        seam.run_sheet_advance(
            table.factory,
            story,
            _request(True, heroic_inspiration_hidden_reroll=REROLL),
        )
    assert caught.value.status_code == 409


def test_absent_is_saved(table: Table, srd_content: Seeder) -> None:
    story, sheet = in_story(table, srd_content, _champion_9())
    seam.run_sheet_advance(table.factory, story, _request(True))
    state = reloaded(table, sheet)[1]
    assert state.heroic_inspiration_hidden_reroll is None
    assert len(state.level_history or ()) == 10


def test_a_player_rolled_level_keeps_it_with_the_request(
    table: Table, srd_content: Seeder
) -> None:
    story, sheet = in_story(table, srd_content, _champion_9())
    set_dice(table, story, DiceHandling.PLAYER_ROLLS)
    rolled = {"method": "rolled", "heroic_inspiration_hidden_reroll": REROLL}
    seam.run_sheet_advance(table.factory, story, _request(True, **rolled))
    view = seam.read_sheet_view(table.factory, story)
    assert view.die_request is not None
    assert view.die_request.heroic_inspiration_hidden_reroll == REROLL
    assert reloaded(table, sheet)[1].heroic_inspiration_hidden_reroll is None
    # The result alone completes it, with the choice made at the request.
    done = seam.run_sheet_advance(
        table.factory, story, _request(True, method="rolled", roll=4)
    )
    assert done.level == 10
    assert reloaded(table, sheet)[1].heroic_inspiration_hidden_reroll == REROLL
