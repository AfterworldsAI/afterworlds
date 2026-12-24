"""CRD Issue 15d (#231 M1): a Sphinx of Wonder's Burst of Ingenuity
(``monsters-A-Z.md``:15976) on delivered Turns.

A Sphinx of Wonder is stored in the story and named by no proposal (a
nonparticipating bystander). The Fighter's Athletics check is refused before
any die while the GameMaster leaves the sphinx's range unstated; stated empty,
the check is delivered with its one d20. A sphinx with both uses recorded
spent asks nothing. Nothing is written by a refused Turn, and its summary
names neither the sphinx nor its trait.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock
from uuid import UUID, uuid4

import pytest

from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import burst
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
from afterworlds.services.dnd5e_state import store as state_store
from tests.pipeline.orchestrator.test_m1_contributor_turns import _Pass, _read, _story
from tests.pipeline.orchestrator.test_rage_turn import _FakeProvider
from tests.pipeline.orchestrator.test_relentless_fall_turn import _Prepares
from tests.pipeline.rpg.test_ac1_contributor_comparison import _creature

_USES = f"{burst.SPHINX_OF_WONDER}/{burst.ENTRY}"

CLIMB: dict[str, Any] = {
    "check_label": "Athletics Check",
    "subsystem_tag": "climb",
    "visibility": "shown",
    "operation": "fixed_dc_check",
    "check_identity": "glossary.climbing/difficult_climb",
}


class _Story(_Pass):
    """The real pass, finding the story's stored sphinx by template, as
    production's loader does."""

    def _templates(self, _story: UUID, keys: frozenset[str]) -> list[Any]:
        if burst.SPHINX_OF_WONDER not in keys:
            return []
        with self._factory() as s:
            stored = state_store.get_creature(s, self.goblin.subject_id)
        assert stored is not None
        return [type(self.goblin)(stored, (), (), self.goblin.index)]

    def adjudicate(self, ctx: Any, state: Any, sheet: Any, dice: Any, **kw: Any) -> Any:
        self.sheet = sheet
        self.dice = MagicMock(wraps=dice)
        service = RpgAdjudicationPassService(
            adapter=D20RulesSystemAdapter(),
            subject_loader=self._subject,
            coordination_loader=lambda story: _read(self._factory, story),
            bounded_loader=lambda _story, _ref: [],
            aura_loader=lambda _story: [],
            template_loader=self._templates,
        )
        kw["provider"] = _FakeProvider(self.rolls)
        return service.adjudicate(ctx, state, self._held(sheet), self.dice, **kw)


def _rig(session_factory: Any, monkeypatch: pytest.MonkeyPatch, spent: int) -> Any:
    sphinx = _creature(
        {
            "creature": burst.SPHINX_OF_WONDER,
            "hp": 24,
            "spent": {f"{burst.SPHINX_OF_WONDER}/{burst.ENTRY}": [spent, 2]},
        }
    )
    rig, adjudication, _ = _story(
        session_factory, monkeypatch, {"cls": "classes.fighter", "level": 1}, sphinx
    )
    adjudication.__class__ = _Story
    with monkeypatch.context() as m, session_factory() as s:
        m.setattr(state_store, "uuid4", lambda: sphinx.subject_id)
        state_store.create_creature(
            s,
            rig.story_id,
            "Quill",
            sphinx.stored.state,
            rig.sheet.stored.binding,
            now="t",
        )
        s.commit()
    return rig, adjudication, sphinx


def _d20s(adjudication: Any) -> list[str]:
    dice = adjudication.dice
    return [] if dice is None else [c.args[0] for c in dice.roll.call_args_list]


def test_a_check_beside_a_stored_sphinx_is_refused_then_delivered(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig, adjudication, sphinx = _rig(session_factory, monkeypatch, spent=0)
    try:
        before = rig.revisions()
        adjudication.rolls = [CLIMB]
        refused = rig.turn("I climb the crumbling wall.")
        assert refused.disposition is PipelineDisposition.PIPELINE_ERROR
        summary = (refused.pipeline_error_summary or "").lower()
        assert str(sphinx.subject_id) not in summary
        for word in ("sphinx", "burst", "ingenuity", "wonder"):
            assert word not in summary, summary
        assert _d20s(adjudication) == [] and rig.revisions() == before

        # The GameMaster states no roller is within its 30 feet: delivered.
        adjudication.rolls = [{**CLIMB, "auras_in_range": []}]
        delivered = rig.turn("I climb the crumbling wall.")
        assert (
            delivered.disposition is PipelineDisposition.DELIVERED
        ), delivered.pipeline_error_summary
        assert _d20s(adjudication) == ["1d20"]
    finally:
        rig.orch.close()


class _Falling(_Prepares):
    """The fall surface (no proposals) with the real service's fall check
    over the story's *sphinx*; records the encounter document it was given."""

    def __init__(self, sphinx: Any) -> None:
        super().__init__()
        self.documents: list[Any] = []
        self._real = RpgAdjudicationPassService(
            D20RulesSystemAdapter(),
            aura_loader=lambda _story: [],
            template_loader=lambda _story, _keys: [sphinx],
        )

    def fall_auras(self, story_id: Any, mover: Any, tokens: Any, *rest: Any) -> None:
        self.documents.append(rest[0] if rest else None)
        self._real.fall_auras(story_id, mover, tokens, *rest)


@pytest.mark.parametrize(
    ("square", "reaction_spent", "delivered", "regained"),
    [
        ((5, 4), True, True, False),  # 5 ft, its Reaction spent this round
        ((5, 4), False, False, False),  # 5 ft, able: held before the question
        ((11, 4), False, True, False),  # 35 ft: out of range
        # Spent, asked; then its turn begins before the answer: refused.
        ((5, 4), True, True, True),
    ],
    ids=["spent", "able", "far", "regained-before-answer"],
)
def test_a_raging_fall_in_an_encounter_reads_the_sphinxs_reaction(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    square: tuple[int, int],
    reaction_spent: bool,
    delivered: bool,
    regained: bool,
) -> None:
    """The mill's hidden pit drops a raging Barbarian to 0: Relentless Rage's
    save is asked unless a Sphinx of Wonder can answer it. In a tracked
    encounter the fall reads the sphinx's Reaction from the coordination the
    Turn commits against. The paused save rests on that coordination: a
    change to it before the answer (the sphinx's turn begins, regaining its
    Reaction) refuses the answer before the save's die."""
    from afterworlds.mapper import fixture
    from afterworlds.mapper.models import Token
    from afterworlds.models.dnd5e_state import InitiativeEntry, SubjectReference
    from afterworlds.pipeline.rpg.dice import SystemRandomDiceService
    from afterworlds.pipeline.rpg.sequence import ActionResolutionService
    from afterworlds.services.dnd5e_state import coordination
    from afterworlds.services.dnd5e_state.turn import TurnCharacter
    from tests.pipeline.orchestrator import test_spatial_turn as spatial
    from tests.pipeline.orchestrator.test_encounter_movement import _reader
    from tests.pipeline.orchestrator.test_relentless_fall_turn import AT, _faces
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
    placed = Token(
        token_id="sphinx",
        glyph="S",
        ref=f"creature:{sphinx.subject_id}",
        side="neutral",
        square=square,
    )
    snap = snap.model_copy(update={"tokens": (*snap.tokens, placed)})
    adjudication = _Falling(sphinx)
    rig = spatial._make_rig(  # noqa: SLF001
        session_factory,
        snapshot=snap,
        adjudication=adjudication,
        coordination_reader=_reader(session_factory),
        # The encounter's combatants, for the move's Opportunity Attack check.
        subject_loader=lambda _story, ref: (
            sphinx if ref.kind == "creature" else rig.sheet
        ),
    )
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
        me = SubjectReference(kind="character", subject_id=hero.sheet_id)
        it = SubjectReference(kind="creature", subject_id=sphinx.subject_id)
        with session_factory() as s:
            read = coordination.read(s, rig.story_id)
            order = (
                InitiativeEntry(subject=me, total=15),
                InitiativeEntry(subject=it, total=9),
            )
            doc, start = coordination.start_encounter(
                read.document, order, encounter_id=uuid4()
            )
            doc, begin = coordination.apply_edge(
                doc, "begin", me, begun_this_turn=False
            )
            events = [start, begin]
            if reaction_spent:
                doc, taken = coordination.take_reaction(doc, it)
                events.append(taken)
            coordination.commit(s, read, doc, tuple(events), turn_id=uuid4(), now="t")
            s.commit()
        before = rig.revisions()
        result = rig.turn("I walk over to the mill door.")
        assert len(adjudication.documents) == 1, (
            result.disposition,
            result.pipeline_error_summary,
        )
        [document] = adjudication.documents
        assert document is not None and document.encounter is not None
        assert coordination.reaction_spent(document, it) is reaction_spent
        if delivered:
            assert (
                result.disposition is PipelineDisposition.DELIVERED
            ), result.pipeline_error_summary
            asked = sequences.current(rig.story_id)
            assert asked is not None and asked.pending_decision is not None
            assert rolled == ["1d6"]
            # The paused save, reconstructed from the ledger on resume, rolls
            # once; the fall's check is not repeated (nothing moved since).
            from afterworlds.entitlement.enums import RuntimeAccessPath
            from afterworlds.models.rpg import MechanicalDecisionSubmission
            from afterworlds.pipeline.rpg.models import ActionResolutionError

            answer = MechanicalDecisionSubmission(
                decision_request_id=asked.pending_decision.decision_request_id,
                expected_decision_revision=asked.pending_decision.decision_revision,
                option_id="relentless_rage",
            )
            if regained:
                with session_factory() as s:
                    read = coordination.read(s, rig.story_id)
                    doc, end = coordination.apply_edge(
                        read.document, "end", me, begun_this_turn=True
                    )
                    doc, begin = coordination.apply_edge(
                        doc, "begin", it, begun_this_turn=False
                    )
                    assert not coordination.reaction_spent(doc, it)
                    coordination.commit(
                        s, read, doc, (end, begin), turn_id=uuid4(), now="t"
                    )
                    s.commit()
                with pytest.raises(ActionResolutionError):
                    sequences.submit_decision(answer)
                assert rolled == ["1d6"] and _hp(current(rig.story_id)[1]) == AT
                return
            ready = sequences.submit_decision(answer)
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
            assert rolled == ["1d6", "1d20"] and len(adjudication.documents) == 1
            return
        assert result.disposition is PipelineDisposition.PIPELINE_ERROR
        summary = (result.pipeline_error_summary or "").lower()
        assert str(sphinx.subject_id) not in summary
        for word in ("sphinx", "burst", "ingenuity", "wonder"):
            assert word not in summary, summary
        assert sequences.current(rig.story_id) is None
        assert rig.revisions() == before
        # Burst's hold, and no other, refused it; nothing was applied.
        assert burst._HELD in (  # noqa: SLF001
            (result.pipeline_error_summary or "") + caplog.text
        ), (result.pipeline_error_summary, caplog.text)
        assert _hp(current(rig.story_id)[1]) == AT
        assert spatial._audit_rows(rig) == []  # noqa: SLF001
        assert rolled == ["1d6"]  # the move's own die; no save die
    finally:
        rig.orch.close()


def test_a_spent_sphinx_lets_the_check_deliver_unasked(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig, adjudication, _ = _rig(session_factory, monkeypatch, spent=2)
    try:
        adjudication.rolls = [CLIMB]
        delivered = rig.turn("I climb the crumbling wall.")
        assert (
            delivered.disposition is PipelineDisposition.DELIVERED
        ), delivered.pipeline_error_summary
        assert _d20s(adjudication) == ["1d20"]
    finally:
        rig.orch.close()
