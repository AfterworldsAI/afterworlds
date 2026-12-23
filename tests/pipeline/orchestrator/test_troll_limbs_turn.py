"""CRD Issue 15d (#231 M1): Loathsome Limbs (``monsters-A-Z.md``:17246) on
delivered Turns, on the selected release's recorded C26
``creature_limb_severance`` (schema 38): nothing patched.

A stored Troll takes a Fighter's Slashing on one Turn; the tally is persisted
and read back when the Fighter's turn ends on the next Turn, which severs a
limb: the Troll Limb is created in the store and placed in the initiative
order right after the Troll, where its own turn later begins. Repeating the
end creates nothing.
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any
from uuid import UUID, uuid4

import pytest

from afterworlds.ingestion.mechanical.representation import ConditionKind
from afterworlds.models.dnd5e_state import InitiativeEntry, SubjectReference
from afterworlds.models.rpg import DiceResult
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import troll_limbs
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.dice import SystemRandomDiceService
from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
from afterworlds.services.dnd5e_state import coordination
from afterworlds.services.dnd5e_state import service as state_service
from afterworlds.services.dnd5e_state import store as state_store
from tests.pipeline.orchestrator.test_m1_contributor_turns import (
    LONGSWORD,
    _club_attack,
    _me,
    _Pass,
    _read,
    _story,
)
from tests.pipeline.orchestrator.test_rage_turn import _edge, _FakeProvider
from tests.pipeline.rpg.test_ac1_contributor_comparison import (
    _creature as _ac1_creature,
)
from tests.pipeline.rpg.test_troll_limbs import CONTRACT, LIMB, TROLL


class _Stored(_Pass):
    """The real pass, reading creatures from the store and finding Trolls by
    template, as production's loaders do."""

    def _subject(self, _story: UUID, ref: Any) -> Any:
        if ref.kind != "creature":
            return self._held(self.sheet)
        with self._factory() as s:
            stored = state_store.get_creature(s, ref.subject_id)
        assert stored is not None
        return dataclasses.replace(self.goblin, stored=stored)

    def _templates(self, story: UUID, keys: frozenset[str]) -> list[Any]:
        """The story's stored Troll, read afresh (production's loader:
        ``test_shared_damage_loader``)."""
        ref = SubjectReference(kind="creature", subject_id=self.goblin.subject_id)
        return [self._subject(story, ref)] if TROLL in keys else []

    def adjudicate(self, ctx: Any, state: Any, sheet: Any, dice: Any, **kw: Any) -> Any:
        self.sheet = sheet
        service = RpgAdjudicationPassService(
            adapter=D20RulesSystemAdapter(),
            subject_loader=self._subject,
            coordination_loader=lambda story: _read(self._factory, story),
            bounded_loader=lambda _story, _ref: [],
            aura_loader=lambda _story: [],
            template_loader=self._templates,
        )
        kw["provider"] = _FakeProvider(self.rolls)
        return service.adjudicate(ctx, state, self._held(sheet), dice, **kw)


def _dice(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every d20 a 20 (a Critical Hit) and every other die its maximum."""

    def roll(self: object, expression: str) -> DiceResult:
        count, _, rest = expression.partition("d")
        sides = int("".join(c for c in rest if c.isdigit()) or 0)
        faces = (sides,) * int(count or 1)
        return DiceResult(expression=expression, raw_rolls=faces, chosen=sum(faces))

    monkeypatch.setattr(SystemRandomDiceService, "roll", roll)


def test_a_troll_loses_a_limb_when_the_fighters_turn_ends_a_turn_later(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    _dice(monkeypatch)
    troll = _ac1_creature({"creature": TROLL, "hp": 60, "max_hp": 94})
    # The selected release (recorded C26) types the trait: nothing patched.
    assert troll_limbs.severance(troll) == CONTRACT
    rig, adjudication, _ = _story(
        session_factory, monkeypatch, {"cls": "classes.fighter", "level": 2}, troll
    )
    adjudication.__class__ = _Stored
    adjudication.items = (LONGSWORD,)
    # The rig stores no Rules Package: its binding and index stand in for it
    # when the limb is created (as ``test_reroll_turn`` does for holdings).
    binding = rig.sheet.stored.binding
    monkeypatch.setattr(state_service, "current_binding", lambda *_a, **_k: binding)
    monkeypatch.setattr(state_service, "authority_index", lambda *_a, **_k: troll.index)
    me = _me(rig)
    foe = SubjectReference(kind="creature", subject_id=troll.subject_id)

    def stored(subject_id: UUID) -> Any:
        with session_factory() as s:
            found = state_store.get_creature(s, subject_id)
        assert found is not None
        return found.state

    def turn(*proposals: dict[str, Any]) -> Any:
        adjudication.rolls = list(proposals)
        result = rig.turn("I swing.")
        assert (
            result.disposition is PipelineDisposition.DELIVERED
        ), result.pipeline_error_summary
        return result.rpg_adjudication_result

    try:
        with monkeypatch.context() as m, session_factory() as s:
            m.setattr(state_store, "uuid4", lambda: troll.subject_id)
            state_store.create_creature(
                s,
                rig.story_id,
                "Grukk",
                troll.stored.state,
                rig.sheet.stored.binding,
                now="t",
            )
            read = coordination.read(s, rig.story_id)
            doc, start = coordination.start_encounter(
                read.document,
                (
                    InitiativeEntry(subject=me, total=15),
                    InitiativeEntry(subject=foe, total=9),
                ),
                encounter_id=uuid4(),
            )
            coordination.commit(s, read, doc, (start,), turn_id=uuid4(), now="t")
            s.commit()

        # Turn 1: the Fighter's turn begins and its Longsword lands a Critical
        # Hit. The Troll is not yet Bloodied; the Slashing is tallied.
        turn(_edge("begin_turn", me), _club_attack(troll, LONGSWORD))
        hit = stored(troll.subject_id)
        assert hit.turn_slashing is not None
        assert hit.turn_slashing.taken == 60 - hit.hit_points.current >= 15
        assert hit.hit_points.current <= 47  # Bloodied (half of 94)

        # Turn 2's commit fails: the whole Turn rolls back, so the Troll is as
        # it was and no limb exists; the same end then severs exactly once.
        real_commit = coordination.commit

        def broken(*_a: Any, **_k: Any) -> None:
            raise RuntimeError("the store went away")

        monkeypatch.setattr(coordination, "commit", broken)
        adjudication.rolls = [_edge("end_turn", me)]
        failed = rig.turn("I step back.")
        monkeypatch.setattr(coordination, "commit", real_commit)
        assert failed.disposition is PipelineDisposition.PIPELINE_ERROR
        assert stored(troll.subject_id) == hit
        assert failed.rpg_adjudication_result is not None
        [lost] = failed.rpg_adjudication_result.proposals[0].created
        with session_factory() as s:
            assert state_store.get_creature(s, lost.subject.subject_id) is None
        assert len(_read(session_factory, rig.story_id).document.encounter.order) == 2

        # Turn 3: the Fighter's turn ends: the reloaded tally severs a limb.
        adj = turn(_edge("end_turn", me))
        [end] = adj.proposals
        [created] = end.created
        provenance = json.loads(end.modifiers_json)["loathsome_limbs"]
        assert provenance[0]["slashing_taken"] == hit.turn_slashing.taken
        after = stored(troll.subject_id)
        [exhaustion] = [
            c for c in after.conditions or () if c.condition is ConditionKind.EXHAUSTION
        ]
        assert exhaustion.level == 1
        [counter] = after.usage_counters or ()
        assert (counter.expended, counter.maximum) == (1, 4)
        limb = stored(created.subject.subject_id)
        assert limb.template_record_key == LIMB
        assert (limb.hit_points.current, limb.hit_points.maximum) == (14, 14)
        encounter = _read(session_factory, rig.story_id).document.encounter
        assert [e.subject.subject_id for e in encounter.order] == [
            me.subject_id,
            foe.subject_id,
            created.subject.subject_id,
        ]

        # The same end again: no turn is active; nothing is severed twice.
        adjudication.rolls = [_edge("end_turn", me)]
        again = rig.turn("Again.")
        assert again.disposition is PipelineDisposition.PIPELINE_ERROR
        assert stored(troll.subject_id).usage_counters == after.usage_counters

        # The Troll's turn, then the Limb's own turn, right after it.
        limb_ref = SubjectReference(
            kind="creature", subject_id=created.subject.subject_id
        )
        turn(_edge("begin_turn", foe), _edge("end_turn", foe))
        # Regeneration at the start of its turn regrew the limb.
        regrown = stored(troll.subject_id)
        assert regrown.hit_points.current == after.hit_points.current + 15
        assert not [
            c
            for c in regrown.conditions or ()
            if c.condition is ConditionKind.EXHAUSTION
        ]
        turn(_edge("begin_turn", limb_ref))
        active = _read(session_factory, rig.story_id).document.active
        assert active is not None and active.subject == limb_ref

        # Round 2, in one Turn: the Fighter's turn begins, its hit lands and
        # its turn ends; the in-Turn tally severs a second limb.
        turn(_edge("end_turn", limb_ref))
        adj = turn(
            _edge("begin_turn", me),
            _club_attack(troll, LONGSWORD),
            _edge("end_turn", me),
        )
        [second] = adj.proposals[-1].created
        twice = stored(troll.subject_id)
        [exhaustion] = [
            c for c in twice.conditions or () if c.condition is ConditionKind.EXHAUSTION
        ]
        assert exhaustion.level == 1  # one limb missing: the first regrew
        [counter] = twice.usage_counters or ()
        assert counter.expended == 2
        encounter = _read(session_factory, rig.story_id).document.encounter
        assert [e.subject.subject_id for e in encounter.order] == [
            me.subject_id,
            foe.subject_id,
            created.subject.subject_id,
            second.subject.subject_id,
        ]
    finally:
        rig.orch.close()
