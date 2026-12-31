"""CRD Issue 15d (#231 M2): Savage Attacker on a delivered Turn.

Through the orchestrator, the real adjudication pass and the action-resolution
sequence (``test_reroll_turn._world``), the sheet read back from the store: a
Soldier Fighter 1 hits the wolf with its Club; the player is asked whether to
use Savage Attacker, the damage dice are rolled twice, and asked which roll to
use. The services are reloaded between the questions. The resume deals the
chosen roll once and takes the once-per-turn use once; a replayed resume is
refused and changes nothing.

Authority: the selected release's recorded ``feat_rule`` (the C28
candidate's, checked equal by :mod:`tests.pipeline.rpg.c28_pending`).
Nothing here is acceptance or a recording.
"""

from __future__ import annotations

from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import AbilityScore, DieSize
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import grants, recovery, riders
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.dice import SystemRandomDiceService
from afterworlds.pipeline.rpg.sequence import ActionResolutionService
from tests.pipeline.orchestrator import test_reroll_turn as rr
from tests.pipeline.orchestrator.test_m2_recovery_turns import (  # noqa: F401
    opened,
)
from tests.pipeline.orchestrator.test_reroll_turn import (  # noqa: F401 (fixture)
    _club,
    _delivered,
    _edge,
    faces,
)
from tests.pipeline.rpg import c28_martial
from tests.pipeline.rpg.c28_pending import (
    CANDIDATE,
    recovery_index,
    require_recorded,
)
from tests.pipeline.rpg.test_rage import selected_index
from tests.services.dnd5e_state.builders import (
    legal_character,
    rebackgrounded,
    with_legal_grants,
)

pytestmark = pytest.mark.skipif(
    not CANDIDATE.exists(), reason="the C28 candidate (review lane) is not here"
)

SAVAGE = riders.SAVAGE_ATTACKER


@pytest.fixture(scope="module")
def candidate() -> Any:  # overrides the recovery module's: + Savage Attacker
    """The selected release, which must record these rules itself."""
    index = c28_martial.martial_index(recovery_index(selected_index()))
    return require_recorded(index, (SAVAGE, "savage_attacker"))


def _soldier(index: Any) -> Any:
    """A legal Soldier Fighter 1: Savage Attacker from its background."""
    state = legal_character(index, "classes.fighter", 1, hit_die=DieSize.D10)
    state = with_legal_grants(
        index, rebackgrounded(index, state, "character_origins.soldier")
    )
    assert any(f.feat_record_key == SAVAGE for f in state.feats or ())
    return recovery.created_pool(index, state)


def _uses(world: Any) -> int:
    with world.rig.session_factory() as s:
        from afterworlds.services.dnd5e_state import coordination

        stored = coordination.read(s, world.rig.story_id)
    return sum(u.key == riders.SAVAGE_USE for u in stored.document.uses)


def test_savage_attacker_is_asked_rolled_twice_and_dealt_once_across_a_reload(
    opened: Any, faces: list[int], session_factory: Any  # noqa: F811
) -> None:
    world = opened(_soldier)
    before = world.wolf_hp()
    faces[:] = [15]
    world.others[:] = [1, 4]  # the Club's 1d4, then its second roll
    world.adjudication.rolls = [_edge("begin_turn", world.me), _club(world)]
    _delivered(world.rig.turn("I bring my club down on the wolf."))
    assert world.drawn == ["1d20"] and world.wolf_hp() == before

    def reload() -> None:
        fresh = ActionResolutionService(
            world.adjudication,  # type: ignore[arg-type]
            D20RulesSystemAdapter(),
            SystemRandomDiceService(),
            session_factory,
            world.rig.orch._rpg_session_sheet_resolver,  # noqa: SLF001
        )
        world.sequences = fresh
        world.rig.orch._rpg_sequence_service = fresh  # noqa: SLF001

    world.answer("savage_attacker")
    assert world.drawn == ["1d20", "1d4", "1d4"]
    reload()
    view = world.sequences.current(world.rig.story_id)
    assert view is not None and view.pending_decision is not None
    assert [o.option_id for o in view.pending_decision.options] == [
        "first_roll",
        "second_roll",
    ]
    ready = world.answer("second_roll")
    reload()
    _delivered(world.resume(ready.sequence_id))
    assert world.drawn == ["1d20", "1d4", "1d4"]  # nothing drawn again
    strength = grants.ability_score(
        world.adjudication.index, world.state(), AbilityScore.STRENGTH
    )[0]
    dealt = 4 + (strength - 10) // 2
    assert world.wolf_hp() == before - dealt
    assert _uses(world) == 1
    [attack] = rr._attacks(world, ready.sequence_id)  # noqa: SLF001
    assert attack["riders"]["savage_attacker"]["kept"] == "second_roll"
    again = world.resume(ready.sequence_id)
    assert again.disposition is PipelineDisposition.PIPELINE_ERROR
    assert world.wolf_hp() == before - dealt and _uses(world) == 1
