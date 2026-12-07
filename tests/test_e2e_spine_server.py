"""The built-app proof's completed-sheet fixture
(``scripts/e2e_spine_server.py``): what setup is asked to accept is a legal,
ready character under the recorded package, evidence included."""

from __future__ import annotations

from afterworlds.models.dnd5e_state import Dnd5eCharacterState
from afterworlds.pipeline.rpg.sheet_legality import hit_point_failures
from afterworlds.services.dnd5e_state.validation import (
    character_readiness,
    validate_character,
)
from scripts.e2e_spine_server import completed_sheet
from tests.services.dnd5e_state.builders import real_index


def test_the_completed_sheet_fixture_is_legal_with_its_hit_point_evidence() -> None:
    index = real_index()
    state = Dnd5eCharacterState.model_validate(completed_sheet(index))
    assert validate_character(index, state) == ()
    assert character_readiness(index, state) == ()
    assert hit_point_failures(index, state) == ()
    # Without the evidence the maximum is not established, and setup says so.
    (missing,) = hit_point_failures(
        index, state.model_copy(update={"hit_point_gains": None})
    )
    assert "record how each level's Hit Points were gained" in str(missing)
