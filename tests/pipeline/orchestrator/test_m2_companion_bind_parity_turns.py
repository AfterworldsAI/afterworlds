"""#231 M2 (OD-M2-1; classes lane F1, F2): what a real companion bind stores
is what ordinary delivered Turns play.

Each companion sheet here is the one ``companions.bind`` stored on a real
database (the production judge and bind, nothing hand-built), then played
through the orchestrator, the real adjudication pass and the
action-resolution sequence on the selected release.

* F2: the wolf's Bite (+4) rolls 8, a total of 12, against the route's Oska
  as bound. With the GameMaster's Unarmored Defense (AC 13) it misses; with
  the ordinary base (AC 11) it hits. Before F2 every bind read 11.
* F1: a freshly bound Paladin 1's Lay on Hands delivers, spending its own
  recorded pool; the same sheet without the pool (as bound before F1) is
  refused by name, nothing invented.
"""

from __future__ import annotations

from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import DieSize
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import recovery
from tests.pipeline.orchestrator import test_companion_turn as party
from tests.pipeline.orchestrator.test_m2_companion_recovery_turns import (
    _companion_turn,
    _named,
)
from tests.pipeline.orchestrator.test_m2_companion_relentless_endurance_turn import (
    _WIZARD,
    _delivered,
    _turn,
)
from tests.pipeline.orchestrator.test_m2_recovery_turns import (  # noqa: F401
    _op,
    candidate,
    opened,
)
from tests.pipeline.orchestrator.test_reroll_turn import faces  # noqa: F401
from tests.pipeline.rpg.test_rage import selected_index
from tests.services.dnd5e_state.builders import legal_character
from tests.services.dnd5e_state.conftest import (  # noqa: F401 - fixtures
    srd_content,
    table,
)
from tests.services.dnd5e_state.test_companion_bind import _bind, _proposal, _story
from tests.services.dnd5e_state.test_companion_bind_parity import (
    BARBARIAN,
    DEFAULT,
    _oska,
    _stored,
    picks_for,
    sheet_of,
)
from tests.services.rules_authority.conftest import runtime  # noqa: F401


@pytest.mark.parametrize(
    ("pick", "hit"), [(BARBARIAN, False), (DEFAULT, True)], ids=["ud_13", "base_11"]
)
def test_a_bite_reads_the_armor_class_the_bind_stored(
    table: Any,  # noqa: F811
    srd_content: Any,  # noqa: F811
    opened: Any,  # noqa: F811
    faces: list[int],  # noqa: F811
    pick: str,
    hit: bool,
) -> None:
    story, _ = _story(table, srd_content)
    bound = _stored(table, _oska(table, story, pick)).state
    w = opened(_WIZARD, selected_index())
    sheet = party._companion(w, bound)  # noqa: SLF001
    before = party._sheet(w, sheet).state.hit_points.current  # noqa: SLF001
    faces[:] = [8]
    result, _ = _turn(w, sheet, "shown")
    _delivered(w, result)
    after = party._sheet(w, sheet).state.hit_points.current  # noqa: SLF001
    assert (after < before) is hit, (before, after)


@pytest.mark.parametrize("pool", [True, False], ids=["as_bound", "legacy_no_pool"])
def test_a_freshly_bound_paladin_lays_on_hands(
    table: Any,  # noqa: F811
    srd_content: Any,  # noqa: F811
    opened: Any,  # noqa: F811
    faces: list[int],  # noqa: F811
    pool: bool,
) -> None:
    story, _ = _story(table, srd_content)
    state = sheet_of("classes.paladin", DieSize.D10)
    bound = _stored(
        table,
        _bind(
            table,
            story,
            _proposal(sheet=state.model_dump(mode="json"), picks=picks_for(state)),
        ),
    ).state
    if not pool:
        bound = bound.model_copy(
            update={
                "usage_counters": tuple(
                    c
                    for c in bound.usage_counters
                    if c.counter_id != recovery.LAY_ON_HANDS_COUNTER
                )
            }
        )
    w = opened(lambda ix: legal_character(ix, "classes.fighter", 1))
    sheet = party._companion(w, bound)  # noqa: SLF001
    heal = _op(
        "lay_on_hands", subject=_named(w.rig.sheet.sheet_id), recipient_within=True
    )
    result, _ = _companion_turn(w, sheet, heal, choices=("5",))
    summary = str(result.pipeline_error_summary)
    counters = party._sheet(w, sheet).state.usage_counters  # noqa: SLF001
    held = [c for c in counters if c.counter_id == recovery.LAY_ON_HANDS_COUNTER]
    if pool:
        assert result.disposition is PipelineDisposition.DELIVERED, summary
        assert [(c.maximum, c.expended) for c in held] == [(5, 5)]
    else:
        assert result.disposition is PipelineDisposition.PIPELINE_ERROR
        assert "records no Lay on Hands pool" in summary
        assert held == []  # nothing invented
