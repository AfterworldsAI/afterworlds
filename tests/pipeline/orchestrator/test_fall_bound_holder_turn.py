"""CRD Issue 15d (#231 M1, fall29): a fall's Relentless Rage save beside a
Sphinx of Wonder whose map token this same Turn binds.

The raging Barbarian's walk to the mill door drops it into the hidden pit
and to 0 Hit Points, so Relentless Rage's save is asked unless a Sphinx of
Wonder within 30 ft could answer it (Burst of Ingenuity,
``monsters-A-Z.md``:15976). Here the story placed the sphinx as a plain
``story:`` token, and a record of the same Turn (an entry into combat) binds
that token to it (``encounters.bind``, which commits after the move and only
renames the token). Before fall29 the scan read the token by its old name, so
the sphinx counted as off the map and the save was asked beside it.

* A stored sphinx bound 5 ft away holds the fall before its question; bound
  35 ft away, or never bound, the question is asked.
* A newcomer sphinx (admitted by the entry, not yet stored) bound 5 ft away
  holds too; 35 ft away it is asked.

The GameMaster's record is built by hand (like ``test_relentless_fall_turn``'s
``CHARMED``): only its ``tokens_bound`` and ``admitted`` provenance matter.
"""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID, uuid4

import pytest

from afterworlds.entitlement.enums import RuntimeAccessPath
from afterworlds.mapper import fixture, store
from afterworlds.mapper.models import Token
from afterworlds.models.enums import RollVisibility, RpgInteractionPhase
from afterworlds.models.rpg import (
    MechanicalDecisionSubmission,
    ResolvedAdjudicationRecord,
    SubjectRef,
    TokenBinding,
)
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import burst
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.dice import SystemRandomDiceService
from afterworlds.pipeline.rpg.models import AdjudicationPassResult
from afterworlds.pipeline.rpg.sequence import ActionResolutionService
from afterworlds.services.dnd5e_state import store as state_store
from afterworlds.services.dnd5e_state.turn import TurnCharacter
from tests.pipeline.orchestrator.test_burst_of_ingenuity_turn import _USES, _Falling
from tests.pipeline.orchestrator.test_relentless_fall_turn import AT, _faces
from tests.pipeline.rpg.test_ac1_contributor_comparison import _creature

NEAR, FAR = (5, 4), (11, 4)  # 5 ft and 35 ft from where the hero lands


class _Binding(_Falling):
    """The fall surface, whose adjudication returns one entry record binding
    the story token ``mystery`` to *bound* (``None``: no record)."""

    def __init__(
        self, sphinx: Any, bound: UUID | None, *, admitted: bool = False
    ) -> None:
        super().__init__(sphinx)
        self.bound, self.admitted = bound, admitted
        self.map_id: UUID | None = None

    def adjudicate(self, *_: Any, **__: Any) -> AdjudicationPassResult:
        if self.bound is None:
            return AdjudicationPassResult(proposals=(), writer_views=())
        provenance: dict[str, Any] = {"operation": "join_encounter"}
        if self.admitted:
            provenance["admitted"] = [
                {"subject_id": str(self.bound), "template": burst.SPHINX_OF_WONDER}
            ]
        record = ResolvedAdjudicationRecord(
            check_label="The sphinx steps out",
            visibility=RollVisibility.SHOWN,
            expression="",
            raw_rolls=(),
            modifiers_json=json.dumps(provenance),
            total=0,
            outcome="undetermined",
            sheet_effects=(),
            source="ai",
            gm_cheating_at_roll=False,
            tokens_bound=(
                TokenBinding(
                    subject=SubjectRef(kind="creature", subject_id=self.bound),
                    token="mystery",
                    map_id=self.map_id,
                ),
            ),
        )
        view = D20RulesSystemAdapter().to_writer_view(record)
        return AdjudicationPassResult(proposals=(record,), writer_views=(view,))


@pytest.mark.parametrize(
    ("who", "square", "held"),
    [
        ("stored", NEAR, True),
        ("stored", FAR, False),
        ("unbound", NEAR, False),
        ("newcomer", NEAR, True),
        ("newcomer", FAR, False),
    ],
)
def test_a_token_bound_this_turn_places_the_sphinx_for_the_falls_save(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    who: str,
    square: tuple[int, int],
    held: bool,
) -> None:
    from tests.pipeline.orchestrator import test_spatial_turn as spatial
    from tests.pipeline.rpg.test_rage import selected_index
    from tests.pipeline.rpg.test_relentless_persistent_rage import _hp, _raging

    sphinx = _creature(
        {"creature": burst.SPHINX_OF_WONDER, "hp": 24, "spent": {_USES: [0, 2]}}
    )
    hero = _raging(11, current=AT)
    rolled: list[str] = []

    def roll(self: object, expression: str) -> Any:
        from afterworlds.models.rpg import DiceResult

        rolled.append(expression)
        raw = _faces(expression)
        return DiceResult(expression=expression, raw_rolls=raw, chosen=sum(raw))

    monkeypatch.setattr(SystemRandomDiceService, "roll", roll)
    monkeypatch.setattr(spatial, "srd_character", lambda: hero)
    snap = fixture.build(fixture.FixtureRefs(hero_ref=f"character:{hero.sheet_id}"))
    story_token = Token(
        token_id="mystery",
        glyph="?",
        ref="story:mystery",
        side="neutral",
        square=square,
    )
    snap = snap.model_copy(update={"tokens": (*snap.tokens, story_token)})
    bound = {"stored": sphinx.subject_id, "unbound": None, "newcomer": uuid4()}[who]
    adjudication = _Binding(sphinx, bound, admitted=who == "newcomer")
    rig = spatial._make_rig(  # noqa: SLF001
        session_factory, snapshot=snap, adjudication=adjudication
    )
    with session_factory() as s:
        scene = store.active_scene(s, rig.story_id)
        assert scene is not None
        adjudication.map_id = scene[0].map_id
    state = rig.orch._rpg_session_resolver(rig.story_id)  # noqa: SLF001

    def current(_story: UUID) -> tuple[Any, TurnCharacter]:
        with session_factory() as s:
            stored = state_store.get_character(s, rig.sheet.sheet_id)
        assert stored is not None
        return state, TurnCharacter(stored, (), (), selected_index())

    sequences = ActionResolutionService(
        adjudication,  # type: ignore[arg-type]
        D20RulesSystemAdapter(),
        SystemRandomDiceService(),
        session_factory,
        current,
    )
    rig.orch._rpg_sequence_service = sequences  # noqa: SLF001
    try:
        before = rig.revisions()
        result = rig.turn("I walk over to the mill door.")
        assert len(adjudication.documents) == 1, result.pipeline_error_summary
        assert rolled == ["1d6"]  # the move's die; no save drawn either way
        if held:
            assert result.disposition is PipelineDisposition.PIPELINE_ERROR
            summary = (result.pipeline_error_summary or "").lower()
            assert str(bound) not in summary
            for word in ("sphinx", "burst", "ingenuity", "wonder", "mystery"):
                assert word not in summary, summary
            assert sequences.current(rig.story_id) is None
            assert rig.revisions() == before
            assert _hp(current(rig.story_id)[1]) == AT
            return
        assert (
            result.disposition is PipelineDisposition.DELIVERED
        ), result.pipeline_error_summary
        asked = sequences.current(rig.story_id)
        assert asked is not None and asked.pending_decision is not None
        options = [o.option_id for o in asked.pending_decision.options]
        assert options == ["relentless_rage", "drop_to_0"]
        # The bind and admission committed with the announce; the answer's
        # recheck of the paused scan must still let the save play through.
        ready = sequences.submit_decision(
            MechanicalDecisionSubmission(
                decision_request_id=asked.pending_decision.decision_request_id,
                expected_decision_revision=asked.pending_decision.decision_revision,
                option_id="relentless_rage",
            )
        )
        assert ready.interaction_phase is RpgInteractionPhase.READY_FOR_NARRATION
        delivered = rig.orch.orchestrate_rpg_resume(
            rig.story_id,
            rig.node_id,
            ready.sequence_id,
            access_path=RuntimeAccessPath.HOSTED,
            sojourner_id=spatial.SOJOURNER,
        )
        assert (
            delivered.disposition is PipelineDisposition.DELIVERED
        ), delivered.pipeline_error_summary
    finally:
        rig.orch.close()
