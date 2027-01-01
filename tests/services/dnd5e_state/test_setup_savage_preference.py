"""#231 M2 -- a Soldier gains Savage Attacker at setup, so the candidate
offers its hidden-hit preference (a hidden roll never asks; absent, it is not
used). Through the accept route on a real database with the bound release's
records (C28 types the feat's rule).

Proposed as a completed sheet: on C28 a GM-led candidate is asked its
starting equipment first, which these tests are not about.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

from afterworlds.models.dnd5e_state import Dnd5eCharacterState
from afterworlds.pipeline.rpg import riders
from tests.services.dnd5e_state.builders import (
    legal_character,
    real_index,
    rebackgrounded,
    with_legal_grants,
)
from tests.services.dnd5e_state.conftest import Table
from tests.services.dnd5e_state.test_setup_acquisition_preferences import (
    _accept,
    _candidate,
    _refused,
    _stored,
)

Seeder = Callable[..., None]
USE = {"savage_attacker_hidden_hit": "use"}
SHEET = "completed_sheet"


def _soldier() -> Dnd5eCharacterState:
    index = real_index()
    return with_legal_grants(
        index,
        rebackgrounded(index, legal_character(index), "character_origins.soldier"),
    )


@pytest.mark.parametrize("untyped", [False, True])
def test_not_offered_unless_held_and_typed_and_accept_refuses_it(
    table: Table, srd_content: Seeder, monkeypatch: pytest.MonkeyPatch, untyped: bool
) -> None:
    """A Sage does not hold the feat; a Soldier on a release that does not
    type its rule (as C27) is not offered it either."""
    if untyped:
        monkeypatch.setattr(riders, "savage_typed", lambda _index: False)
    state = _soldier() if untyped else legal_character(real_index())
    story, shown = _candidate(table, srd_content, state, SHEET)
    assert shown.problems == []
    assert shown.savage_attacker_preference_offered is False
    refused = _refused(
        table, story, {"expected_candidate_revision": shown.revision, **USE}
    )
    assert refused.status_code == 422
    assert "Savage Attacker" in refused.error.message
    assert _stored(table, story) is None


@pytest.mark.parametrize(("sent", "kept"), [({}, None), (USE, "use")])
def test_a_soldier_sets_it_on_accept(
    table: Table, srd_content: Seeder, sent: dict[str, Any], kept: Any
) -> None:
    """Not using it is the default and is stored as absent."""
    story, shown = _candidate(table, srd_content, _soldier(), SHEET)
    assert shown.problems == []
    assert shown.savage_attacker_preference_offered is True
    _accept(table, story, {"expected_candidate_revision": shown.revision, **sent})
    state = _stored(table, story)
    assert state is not None
    assert state.savage_attacker_hidden_hit == kept
