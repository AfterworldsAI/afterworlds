"""CRD Issue 15d (#231 M1, fall28): a fall whose own die leaves the raging
Barbarian standing, but whose Heroic Inspiration reroll can drop it to 0.

Relentless Rage's save follows only after the reroll's question, and a
resumed sequence never scans for a Sphinx of Wonder's Burst of Ingenuity
(``monsters-A-Z.md``:15976) again. So the scan runs on the announce Turn,
before that question: an able sphinx 5 ft away holds the fall before any
reroll die, and one 35 ft away lets the reroll, the question and the save
play out once each through the delivered and resumed Turns.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

import pytest

from afterworlds.entitlement.enums import RuntimeAccessPath
from afterworlds.models.rpg import DiceResult, MechanicalDecisionSubmission
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import burst, rerolls
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.dice import SystemRandomDiceService
from afterworlds.pipeline.rpg.models import ActionResolutionError
from afterworlds.pipeline.rpg.sequence import ActionResolutionService
from afterworlds.services.dnd5e_state import store as state_store
from afterworlds.services.dnd5e_state.turn import TurnCharacter
from tests.pipeline.orchestrator.test_burst_of_ingenuity_turn import _USES, _Falling
from tests.pipeline.orchestrator.test_relentless_fall_turn import AT
from tests.pipeline.rpg.test_ac1_contributor_comparison import _creature


def _answer(pending: Any, option: str) -> MechanicalDecisionSubmission:
    return MechanicalDecisionSubmission(
        decision_request_id=pending.decision_request_id,
        expected_decision_revision=pending.decision_revision,
        option_id=option,
    )


@pytest.mark.parametrize(
    ("square", "held"),
    [((5, 4), True), ((11, 4), False)],
    ids=["able-5ft", "far-35ft"],
)
def test_a_reroll_that_could_reach_relentless_rage_reads_the_sphinx_first(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    square: tuple[int, int],
    held: bool,
) -> None:
    from afterworlds.mapper import fixture
    from afterworlds.mapper.models import Token
    from tests.pipeline.orchestrator import test_spatial_turn as spatial
    from tests.pipeline.rpg.test_rage import selected_index
    from tests.pipeline.rpg.test_relentless_persistent_rage import _hp, _raging

    sphinx = _creature(
        {"creature": burst.SPHINX_OF_WONDER, "hp": 24, "spent": {_USES: [0, 2]}}
    )
    hero = _raging(11, current=AT)
    rolled: list[str] = []

    def roll(self: object, expression: str) -> DiceResult:
        # The move's die shows 1 (Rage halves it to 0); the reroll shows 6.
        raw = {"1d6": (6,) if "1d6" in rolled else (1,), "1d20": (15,)}[expression]
        rolled.append(expression)
        return DiceResult(expression=expression, raw_rolls=raw, chosen=sum(raw))

    monkeypatch.setattr(SystemRandomDiceService, "roll", roll)
    holder = rerolls.Holder(
        subject=("character", str(hero.sheet_id)),
        heroic=rerolls.Source(rerolls.HEROIC, False, None, "digest"),
    )
    monkeypatch.setattr(
        rerolls, "holder_of", lambda c: holder if c.sheet_id == hero.sheet_id else None
    )
    monkeypatch.setattr(spatial, "srd_character", lambda: hero)
    snap = fixture.build(fixture.FixtureRefs(hero_ref=f"character:{hero.sheet_id}"))
    placed = Token(
        token_id="sphinx",
        glyph="S",
        ref=f"creature:{sphinx.subject_id}",
        side="neutral",
        square=square,
    )
    snap = snap.model_copy(update={"tokens": (*snap.tokens, placed)})
    adjudication = _Falling(sphinx)
    rig = spatial._make_rig(
        session_factory, snapshot=snap, adjudication=adjudication
    )  # noqa: SLF001
    state = rig.orch._rpg_session_resolver(rig.story_id)  # noqa: SLF001

    def current(_story: UUID) -> tuple[Any, TurnCharacter]:
        with session_factory() as s:
            stored = state_store.get_character(s, rig.sheet.sheet_id)
        assert stored is not None
        return state, TurnCharacter(stored, (), (), selected_index())

    def service() -> ActionResolutionService:
        # A fresh service per step: each advance reloads from the store.
        return ActionResolutionService(
            adjudication,  # type: ignore[arg-type]
            D20RulesSystemAdapter(),
            SystemRandomDiceService(),
            session_factory,
            current,
        )

    rig.orch._rpg_sequence_service = service()  # noqa: SLF001
    try:
        before = rig.revisions()
        result = rig.turn("I walk over to the mill door.")
        # Scanned once, on the announce Turn, before the reroll's question.
        assert len(adjudication.documents) == 1, result.pipeline_error_summary
        if held:
            assert result.disposition is PipelineDisposition.PIPELINE_ERROR
            summary = (result.pipeline_error_summary or "").lower()
            assert str(sphinx.subject_id) not in summary
            for word in ("sphinx", "burst", "ingenuity", "wonder"):
                assert word not in summary, summary
            assert service().current(rig.story_id) is None
            assert rig.revisions() == before
            assert rolled == ["1d6"]  # the move's own die; no reroll, no save
            assert _hp(current(rig.story_id)[1]) == AT
            return
        assert (
            result.disposition is PipelineDisposition.DELIVERED
        ), result.pipeline_error_summary
        asked = service().current(rig.story_id)
        assert asked is not None and asked.pending_decision is not None
        options = [o.option_id for o in asked.pending_decision.options]
        assert options == ["heroic_inspiration:0", "keep"]
        reroll = _answer(asked.pending_decision, "heroic_inspiration:0")
        rerolled = service().submit_decision(reroll)
        assert rolled == ["1d6", "1d6"]  # the reroll, drawn once
        # A replayed answer to the reroll is refused and draws nothing.
        with pytest.raises(ActionResolutionError):
            service().submit_decision(reroll)
        assert rerolled.pending_decision is not None
        relentless = [o.option_id for o in rerolled.pending_decision.options]
        assert relentless == ["relentless_rage", "drop_to_0"]
        ready = service().submit_decision(
            _answer(rerolled.pending_decision, "relentless_rage")
        )
        resumed = rig.orch.orchestrate_rpg_resume(
            rig.story_id,
            rig.node_id,
            ready.sequence_id,
            access_path=RuntimeAccessPath.HOSTED,
            sojourner_id=spatial.SOJOURNER,
        )
        assert (
            resumed.disposition is PipelineDisposition.DELIVERED
        ), resumed.pipeline_error_summary
        assert rolled == ["1d6", "1d6", "1d20"]
        assert len(adjudication.documents) == 1  # no second scan on resume
        after = current(rig.story_id)[1].stored.state
        assert after.heroic_inspiration is not True  # spent once
        assert _hp(current(rig.story_id)[1]) == 22  # twice the level
    finally:
        rig.orch.close()
