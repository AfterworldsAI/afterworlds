"""CRD Issue 15d (#231) -- the hidden-check preference writer and a held
sheet correction (Owner ruling of 2026-12-07).

A held correction waits at the sheet revision the player reviewed, and any
new revision lapses it. Changing Primal Knowledge's preference would write
one, so while the hold waits it is refused like every other sheet change:
the revision, the ``held`` event and the GameMaster's review all stand, and
the next Turn still settles it. Outside a hold the preference is set as ever.
"""

from __future__ import annotations

from collections.abc import Callable

import pytest

from afterworlds.api import rpg_sheet as seam
from afterworlds.api.dto import RpgPrimalPreferenceRequest
from afterworlds.api.errors import ApiErrorResponse
from afterworlds.ingestion.mechanical.representation import Skill
from afterworlds.models.dnd5e_state import Dnd5eCharacterState
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.services.dnd5e_state.errors import InvalidStateError
from tests.services.dnd5e_state.conftest import Table
from tests.services.dnd5e_state.test_primal_hidden_preference import _barbarian_3, _set
from tests.services.dnd5e_state.test_sheet_correction_turn import (
    GameMaster,
    answer,
    held_story,
    rig,
)
from tests.services.dnd5e_state.test_sheet_repair import (
    corrections,
    reduced,
    reloaded,
    waiting,
)

Seeder = Callable[..., None]


def _held_barbarian() -> Dnd5eCharacterState:
    """A Barbarian 3 with Primal Knowledge whose stored maximum is 10 above
    the one its build states, under a reduction of that whole stated
    maximum: the repair would leave no maximum, so it is held."""
    state = _barbarian_3()
    assert state.hit_points is not None
    stated = state.hit_points.maximum
    wrong = state.model_copy(
        update={
            "hit_points": state.hit_points.model_copy(update={"maximum": stated + 10})
        }
    )
    return reduced(wrong, stated)


def test_a_changed_preference_is_refused_while_a_correction_waits(
    table: Table, srd_content: Seeder
) -> None:
    story, sheet = held_story(table, srd_content, old := _held_barbarian())
    view = seam.read_sheet_view(table.factory, story)
    assert view.correction_held is True and view.primal_strength_options
    with pytest.raises(InvalidStateError) as caught:
        _set(table, story, ("stealth",), revision=1)
    assert [f.path for f in caught.value.failures] == ["hit_points.maximum_reduction"]
    with pytest.raises(ApiErrorResponse) as refused:
        seam.run_primal_preference(
            table.factory,
            story,
            RpgPrimalPreferenceRequest(
                expected_sheet_revision=1, primal_strength=["stealth"]
            ),
        )
    assert refused.value.status_code == 422
    # The preference already stored (none) writes nothing, as ever.
    _set(table, story, (), revision=1)
    # Revision, hold and its event all stand.
    assert reloaded(table, sheet) == (1, old)
    assert [(e[0], e[1]) for e in corrections(table, story)] == [("held", 1)]
    held = waiting(table, story)
    assert held is not None and held.revision == 1

    # The GameMaster's review in the next Turn still settles it.
    r = rig(table, story, GameMaster([answer("expired")]))
    try:
        result = r.turn()
    finally:
        r.orch.close()
    assert (
        result.disposition is PipelineDisposition.DELIVERED
    ), result.pipeline_error_summary
    assert [e[0] for e in corrections(table, story)] == ["held", "settled"]
    assert waiting(table, story) is None and reloaded(table, sheet)[0] == 2

    # Outside the hold the preference is set as normal.
    _set(table, story, ("stealth",), revision=2)
    assert reloaded(table, sheet)[1].primal_strength_skills == (Skill.STEALTH,)
