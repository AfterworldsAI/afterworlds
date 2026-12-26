"""CRD Issue 15d (#231 M1, fall29): the established map order a fall's
holder scan rests on.

A fall's Burst/aura scan reads the map as the Sojourner's move leaves it,
without the Turn's GameMaster creature moves, which stage after the
Sojourner's own (``orchestrator.service``: "stage after the Sojourner's
own"). Untriggered, those moves are planned on the map after the move, so
that order is the fiction's. A move that triggers Opportunity Attacks
resolves after adjudication, and its creature moves would be planned on the
map before it; that Turn admits no creature move at all, so the scan never
reads a map that a creature's move has made stale. This pins that admission.
"""

from __future__ import annotations

import pytest

from afterworlds.pipeline.rpg import service
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal
from afterworlds.pipeline.rpg.service import PreparedTurn
from tests.pipeline.rpg.test_rage import selected_index
from tests.pipeline.rpg.test_relentless_persistent_rage import _barbarian


def test_a_triggered_move_admits_no_creature_move_before_any_die() -> None:
    hero = _barbarian(level=11, index=selected_index())
    prepared = PreparedTurn(
        proposals=[],
        sheet=hero,
        subjects={},
        coordination=None,
        discovery=None,
        openers={},
        moves={0: None},  # type: ignore[dict-item]
    )
    triggered = (object(),)  # any Opportunity Attack the move triggers
    with pytest.raises(AdjudicationRefusal) as caught:
        service._moves_alone(  # noqa: SLF001
            prepared, D20RulesSystemAdapter(), False, triggered  # type: ignore[arg-type]
        )
    assert "triggers Opportunity Attacks" in caught.value.detail
    # Untriggered, the same creature move is admitted (planned after the move).
    service._moves_alone(prepared, D20RulesSystemAdapter(), False, ())  # noqa: SLF001
