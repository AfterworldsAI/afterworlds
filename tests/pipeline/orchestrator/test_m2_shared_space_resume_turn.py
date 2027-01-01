"""#231 M2 (C31): a paused move's Turn resumed through the real orchestrator,
its persisted map revision and coordination, and the hero's own turn end
judged on the map the rest of the move leaves (``playing-the-game.md``
:1015, orchestrator ``_shared_ends``).

The hero slips past the goblin toward F8, where the companion Wren stands
(the encounter's roster, so a read of the Turn); the goblin's Opportunity
Attack pauses the move, and the mapper stands the hero on E8, short of her
space (a move doesn't stop in another's space). The resume delivers the
hero's ``end_turn``, judged on the stored revision with the rest landed:
stopped at E8 or walked on to E9, alone either way, and the delivery
completes (a resume is never left on a refusal). Prone owed on a resumed
end is :mod:`tests.pipeline.rpg.test_m2_shared_space_turn`'s.
"""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

import pytest

from afterworlds.entitlement.enums import RuntimeAccessPath
from afterworlds.mapper import coords, fixture, store
from afterworlds.mapper.models import Token
from afterworlds.models.dnd5e_state import SubjectReference
from afterworlds.models.enums import RollVisibility
from afterworlds.models.rpg import ResolvedAdjudicationRecord, TurnEdge
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import shared_space
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.sequence import Delivery
from afterworlds.pipeline.rpg.spatial_turn import DrawnRoute
from afterworlds.services.dnd5e_state import coordination
from afterworlds.services.dnd5e_state import store as character_store
from afterworlds.services.dnd5e_state.turn import TurnCharacter
from tests.pipeline.orchestrator.test_opportunity_attack_turn import (
    PAST_GOBLIN,
    SOJOURNER,
    _Pausing,
    _Sequences,
    _setup,
)
from tests.pipeline.orchestrator.test_spatial_turn import NOW
from tests.pipeline.rpg.test_companion_moves import _companion


def _paused(session_factory: Any) -> tuple[Any, _Sequences, TurnCharacter]:
    wren = _companion()
    ref = SubjectReference(kind="character", subject_id=wren.subject_id)
    sequences = _Sequences()
    rig, _, goblin = _setup(
        session_factory, adjudication=_Pausing, sequences=sequences, others=(ref,)
    )
    snap = fixture.build(
        fixture.FixtureRefs(
            hero_ref=f"character:{rig.sheet.sheet_id}",
            goblin_ref=f"creature:{goblin.subject_id}",
        ),
        with_hidden=False,
    )
    standing = Token(
        token_id="wren",
        glyph="W",
        ref=f"character:{wren.subject_id}",
        side="party",
        label="Wren",
        square=coords.parse("F8"),
    )
    with session_factory() as s:
        store.begin_scene(
            s,
            story_id=rig.story_id,
            place_key="shared-yard",  # a new place: the story's active scene
            label="The shared yard",
            snapshot=snap.model_copy(update={"tokens": (*snap.tokens, standing)}),
            seed=fixture.SEED,
            now=NOW,
        )
        s.commit()
    result = rig.turn("I slip past the goblin.", DrawnRoute(squares=PAST_GOBLIN))
    assert (
        result.disposition is PipelineDisposition.DELIVERED
    ), result.pipeline_error_summary
    hero = rig.revisions()[-1].snapshot.token(fixture.HERO)
    assert hero is not None and coords.label(hero.square) == "E8"
    return rig, sequences, wren


def _end(rig: Any) -> ResolvedAdjudicationRecord:
    return ResolvedAdjudicationRecord(
        check_label="The turn ends",
        visibility=RollVisibility.SHOWN,
        expression="",
        raw_rolls=(),
        modifiers_json=json.dumps({"operation": "end_turn"}),
        total=0,
        outcome="undetermined",
        sheet_effects=(),
        source="ai",
        gm_cheating_at_roll=False,
        turn_edge=TurnEdge(
            kind="end",
            subject={"kind": "character", "subject_id": rig.sheet.sheet_id},  # type: ignore[arg-type]
        ),
    )


def _resume(
    rig: Any, sequences: _Sequences, wren: TurnCharacter, stopped_by: str | None
) -> Any:
    """The resume, its delivery as the sequence service prepares it: the
    mover as it stands and the Turn's reads, the encounter's roster
    (``service._load_sharers``) among them."""
    assert sequences.started is not None
    with rig.session_factory() as s:
        read = coordination.read(s, rig.story_id)
        stored = character_store.get_character(s, rig.sheet.sheet_id)
    assert stored is not None
    sheet = TurnCharacter(stored, (), (), rig.sheet.index)
    state = rig.orch._rpg_session_resolver(rig.story_id)  # noqa: SLF001
    records = (_end(rig),)
    sequences.delivery = Delivery(
        bundle=SimpleNamespace(  # type: ignore[arg-type]
            originating_user_input="I slip past the goblin.",
            writer_views=tuple(
                D20RulesSystemAdapter().to_writer_view(r) for r in records
            ),
            session_id=state.session_id,
            character_id=rig.sheet.sheet_id,
            sequence_id=sequences.started.sequence_id,
        ),
        records=records,
        events=(),
        prepared=SimpleNamespace(  # type: ignore[arg-type]
            sheet=sheet,
            subjects={("character", str(wren.subject_id)): wren},
            coordination=read,
            discovery=None,
            proposals=list(sequences.started.proposals),
        ),
        revision=2,
        continuation=sequences.started.continuation,
        stopped_by=stopped_by,
        delivered=0,
        due=None,
        announcement=None,
    )
    return rig.orch.orchestrate_rpg_resume(
        rig.story_id,
        rig.node_id,
        sequences.started.sequence_id,
        access_path=RuntimeAccessPath.HOSTED,
        sojourner_id=SOJOURNER,
    )


def _prone(rig: Any) -> bool:
    with rig.session_factory() as s:
        stored = character_store.get_character(s, rig.sheet.sheet_id)
    assert stored is not None
    return any(c.condition.value == "prone" for c in stored.state.conditions or ())


@pytest.fixture()
def closing() -> Any:
    rigs: list[Any] = []
    yield rigs
    for rig in rigs:
        rig.orch.close()


def _judged(monkeypatch: pytest.MonkeyPatch) -> list[Any]:
    """Each result ``_shared_ends`` hands the commit (observed, unchanged)."""
    from afterworlds.pipeline.orchestrator.service import OrchestratorService

    seen: list[Any] = []
    original = OrchestratorService._shared_ends  # noqa: SLF001

    def spy(self: Any, *args: Any) -> Any:
        out = original(self, *args)
        seen.append(out)
        return out

    monkeypatch.setattr(OrchestratorService, "_shared_ends", spy)
    return seen


def _status(seen: list[Any]) -> Any:
    [judged] = seen
    [ended] = judged.proposals
    return json.loads(ended.modifiers_json)[shared_space.COMPONENT]


def test_a_resumed_end_stopped_short_of_a_companion_s_space_is_alone(
    session_factory: Any, closing: list[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    seen = _judged(monkeypatch)
    rig, sequences, wren = _paused(session_factory)
    closing.append(rig)
    assert sequences.started is not None and sequences.started.continuation
    [(trigger, _)] = sequences.started.continuation.triggers
    result = _resume(rig, sequences, wren, trigger)
    assert (
        result.disposition is PipelineDisposition.DELIVERED
    ), result.pipeline_error_summary
    assert len(sequences.completed) == 1
    # Judged on the stored revision: the hero found there, at E8, alone.
    assert _status(seen) == {
        "source_refs": ["play.combat › ending_in_occupied_space"],
        "status": "alone",
    }
    assert not _prone(rig)


def test_a_resumed_end_the_rest_of_the_move_takes_on_is_alone(
    session_factory: Any, closing: list[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Walked on through Wren's space to E9: the end is judged where the
    rest of the move lands, not where it paused or passed."""
    seen = _judged(monkeypatch)
    rig, sequences, wren = _paused(session_factory)
    closing.append(rig)
    result = _resume(rig, sequences, wren, None)
    assert (
        result.disposition is PipelineDisposition.DELIVERED
    ), result.pipeline_error_summary
    hero = rig.revisions()[-1].snapshot.token(fixture.HERO)
    assert hero is not None and coords.label(hero.square) == "E9"
    assert len(sequences.completed) == 1
    assert _status(seen)["status"] == "alone"
    assert not _prone(rig)
