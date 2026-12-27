"""#231 C24 -- a Champion created at Fighter 10 gains Heroic Warrior at setup,
so the candidate offers Heroic Inspiration's hidden-roll preference as it
does for Resourceful (Owner, 12 December 2026: a hidden roll never asks; the
stored preference decides, absent saves it). Through the accept route itself
on a real database with the bound release's records.

Setup is the only route today: Fighter 10 is not yet an admitted advancement
level (``advancement.REVIEWED_LEVELS``); the level offer is proved beneath
that guard in ``tests/pipeline/rpg/test_heroic_warrior_preference.py``.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import DieSize
from afterworlds.models.dnd5e_state import Dnd5eCharacterState
from tests.services.dnd5e_state.builders import (
    legal_character,
    real_index,
    with_feat_picks,
)
from tests.services.dnd5e_state.conftest import Table
from tests.services.dnd5e_state.test_setup_acquisition_preferences import (
    _accept,
    _candidate,
    _refused,
    _stored,
)

Seeder = Callable[..., None]


def _champion(level: int) -> Dnd5eCharacterState:
    # Its Ability Score Improvement feats taken: setup asks them before Accept.
    index = real_index()
    return with_feat_picks(
        index,
        legal_character(
            index,
            "classes.fighter",
            level,
            hit_die=DieSize.D10,
            subclass="classes.fighter.champion",
        ),
    )


def test_offered_only_once_heroic_warrior_is_gained(
    table: Table, srd_content: Seeder
) -> None:
    _, ninth = _candidate(table, srd_content, _champion(9))
    _, tenth = _candidate(table, srd_content, _champion(10))
    assert (ninth.problems, tenth.problems) == ([], [])
    assert ninth.heroic_inspiration_preference_offered is False
    assert tenth.heroic_inspiration_preference_offered is True


@pytest.mark.parametrize(
    ("sent", "kept"),
    [
        ({}, None),
        ({"heroic_inspiration_hidden_reroll": "reroll_natural_1"}, "reroll_natural_1"),
    ],
)
def test_a_champion_10_sets_it_on_accept(
    table: Table, srd_content: Seeder, sent: dict[str, Any], kept: Any
) -> None:
    """Saving it is the default and is stored as absent."""
    story, shown = _candidate(table, srd_content, _champion(10))
    _accept(table, story, {"expected_candidate_revision": shown.revision, **sent})
    state = _stored(table, story)
    assert state is not None
    assert state.heroic_inspiration_hidden_reroll == kept


def test_a_champion_9_cannot_set_it(table: Table, srd_content: Seeder) -> None:
    story, shown = _candidate(table, srd_content, _champion(9))
    refused = _refused(
        table,
        story,
        {
            "expected_candidate_revision": shown.revision,
            "heroic_inspiration_hidden_reroll": "reroll_natural_1",
        },
    )
    assert refused.status_code == 422
    assert "or Heroic Warrior" in refused.error.message
    assert _stored(table, story) is None
