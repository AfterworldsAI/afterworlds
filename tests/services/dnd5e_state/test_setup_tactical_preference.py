"""#231 M2 -- a Fighter created at level 2+ gains Tactical Mind at setup, so
the candidate offers its hidden failed-check preference (a hidden roll never
asks; absent keeps Second Wind). Through the accept route on a real
database with the bound release's records (C28 types it).

Proposed as a completed sheet: on C28 a GM-led candidate is asked its
starting equipment first, which these tests are not about.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import DieSize
from afterworlds.models.dnd5e_state import Dnd5eCharacterState
from afterworlds.pipeline.rpg import tactical
from tests.services.dnd5e_state.builders import legal_character, real_index
from tests.services.dnd5e_state.conftest import Table
from tests.services.dnd5e_state.test_setup_acquisition_preferences import (
    _accept,
    _candidate,
    _refused,
    _stored,
)

Seeder = Callable[..., None]
SPEND = {"tactical_mind_hidden_fail": "spend"}


def _fighter(level: int) -> Dnd5eCharacterState:
    return legal_character(real_index(), "classes.fighter", level, hit_die=DieSize.D10)


@pytest.mark.parametrize("untyped", [False, True])
def test_not_offered_unless_gained_and_typed_and_accept_refuses_it(
    table: Table, srd_content: Seeder, monkeypatch: pytest.MonkeyPatch, untyped: bool
) -> None:
    """A Fighter 1 has not gained it; a Fighter 2 on a release that does not
    type it (as C27) is not offered it either."""
    if untyped:
        monkeypatch.setattr(tactical, "typed", lambda _index: None)
    level = 2 if untyped else 1
    story, shown = _candidate(table, srd_content, _fighter(level), "completed_sheet")
    assert shown.problems == []
    assert shown.tactical_mind_preference_offered is False
    refused = _refused(
        table, story, {"expected_candidate_revision": shown.revision, **SPEND}
    )
    assert refused.status_code == 422
    assert "Tactical Mind" in refused.error.message
    assert _stored(table, story) is None


@pytest.mark.parametrize(("sent", "kept"), [({}, None), (SPEND, "spend")])
def test_a_fighter_2_sets_it_on_accept(
    table: Table, srd_content: Seeder, sent: dict[str, Any], kept: Any
) -> None:
    """Keeping Second Wind is the default and is stored as absent."""
    story, shown = _candidate(table, srd_content, _fighter(2), "completed_sheet")
    assert shown.problems == []
    assert shown.tactical_mind_preference_offered is True
    _accept(table, story, {"expected_candidate_revision": shown.revision, **sent})
    state = _stored(table, story)
    assert state is not None
    assert state.tactical_mind_hidden_fail == kept
