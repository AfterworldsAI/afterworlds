"""#231 M2 -- a Monk created at level 2+ gains Uncanny Metabolism at setup,
so the candidate offers its hidden-Initiative preference (Owner, 12 December
2026: a hidden roll never asks; absent saves it for later). Through the
accept route on a real database with the bound release's records.

The bound release (C28) types its healing, so the preference is offered.
The negative control stands an untyped binding in by patching
:func:`.metabolism.typed` to ``False`` (the reader's own control is in
``tests/pipeline/rpg/test_m2_metabolism.py``): nothing is offered and Accept
refuses it. Every other step is the route's own, validation included.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import DieSize
from afterworlds.models.dnd5e_state import Dnd5eCharacterState
from afterworlds.pipeline.rpg import metabolism
from tests.services.dnd5e_state.builders import legal_character, real_index
from tests.services.dnd5e_state.conftest import Table
from tests.services.dnd5e_state.test_setup_acquisition_preferences import (
    _accept,
    _candidate,
    _refused,
    _stored,
)

Seeder = Callable[..., None]
USE = {"uncanny_metabolism_hidden_initiative": "use"}


def _monk(level: int) -> Dnd5eCharacterState:
    return legal_character(real_index(), "classes.monk", level, hit_die=DieSize.D8)


def test_untyped_nothing_is_offered_and_accept_refuses_it(
    table: Table, srd_content: Seeder, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(metabolism, "typed", lambda _index: False)
    story, shown = _candidate(table, srd_content, _monk(2))
    assert shown.problems == []
    assert shown.uncanny_metabolism_preference_offered is False
    refused = _refused(
        table, story, {"expected_candidate_revision": shown.revision, **USE}
    )
    assert refused.status_code == 422
    assert "Uncanny Metabolism" in refused.error.message
    assert _stored(table, story) is None


@pytest.mark.parametrize(("sent", "kept"), [({}, None), (USE, "use")])
def test_on_the_bound_release_a_monk_2_sets_it_on_accept(
    table: Table,
    srd_content: Seeder,
    sent: dict[str, Any],
    kept: Any,
) -> None:
    """Saving it for later is the default and is stored as absent."""
    _, first = _candidate(table, srd_content, _monk(1))
    assert first.uncanny_metabolism_preference_offered is False
    story, shown = _candidate(table, srd_content, _monk(2))
    assert shown.uncanny_metabolism_preference_offered is True
    _accept(
        table,
        story,
        {
            "expected_candidate_revision": shown.revision,
            # A Monk's calculations differ: the base AC is the player's.
            "base_armor_class": "monk_unarmored_defense",
            **sent,
        },
    )
    state = _stored(table, story)
    assert state is not None
    assert state.uncanny_metabolism_hidden_initiative == kept
