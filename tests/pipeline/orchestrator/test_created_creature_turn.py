"""#231 M1 (CRD Issue 15d): a spell's own creature enters a fight on a
delivered Turn where its spell places it.

The instance is stored with its recorded origin (the spell, and the
Sojourner's character as its creator) and passes the 2b state validation;
the real adjudication pass reads it from the store, as the service's subject
reader does. The Turn rolls the character's Initiative alone, the encounter
records the creature on its creator's count, and the next Turns run the
order. Casting the spell is not executed anywhere: the stored origin stands
in for a creation no production path performs yet.
"""

from __future__ import annotations

import dataclasses
from typing import Any
from unittest.mock import MagicMock
from uuid import UUID

import pytest

from afterworlds.models.dnd5e_state import (
    GrantSource,
    SubjectReference,
    SummonOrigin,
)
from afterworlds.models.dnd5e_vocabulary import CreatureType
from afterworlds.models.rpg import DiceResult, SubjectRef
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
from afterworlds.services.dnd5e_state import coordination
from afterworlds.services.dnd5e_state import service as state_service
from afterworlds.services.dnd5e_state import store as state_store
from afterworlds.services.dnd5e_state.turn import TurnCreature
from afterworlds.services.dnd5e_state.validation import (
    creature_readiness,
    validate_creature,
)
from tests.pipeline.orchestrator.test_rage_turn import _edge, _FakeProvider
from tests.pipeline.orchestrator.test_spatial_turn import _make_rig
from tests.pipeline.rpg.test_weapon_attacks import _creature

GOBLIN = "monsters.goblins.goblin_warrior"


class _Stored:
    """The real adjudication pass reading each creature from the store, and
    every die drawn recorded."""

    def __init__(self, factory: Any, shape: TurnCreature) -> None:
        self._factory, self.shape = factory, shape
        self.rolls: list[dict[str, Any]] = []
        self.sheet: Any = None
        self.dice: MagicMock | None = None
        #: Faces the next d20s show, when a test needs a tie.
        self.faces: list[int] = []

    def is_adjudicable(self, sheet: object) -> bool:
        return True

    def _coordination(self, story_id: UUID) -> Any:
        with self._factory() as s:
            return coordination.read(s, story_id)

    def _subject(self, _story: UUID, ref: SubjectRef) -> Any:
        if ref.kind != "creature":
            return self.sheet
        with self._factory() as s:
            stored = state_store.get_creature(s, ref.subject_id)
        assert stored is not None
        return dataclasses.replace(self.shape, stored=stored)

    def adjudicate(self, ctx: Any, state: Any, sheet: Any, dice: Any, **kw: Any) -> Any:
        self.sheet = sheet
        self.dice = MagicMock(wraps=dice)
        if self.faces:
            self.dice.roll.side_effect = lambda e: DiceResult(
                expression=e, raw_rolls=(self.faces[0],), chosen=self.faces.pop(0)
            )
        service = RpgAdjudicationPassService(
            adapter=D20RulesSystemAdapter(),
            subject_loader=self._subject,
            coordination_loader=self._coordination,
            bounded_loader=lambda _story, _ref: [],
            aura_loader=lambda _story: [],
        )
        kw["provider"] = _FakeProvider(self.rolls)
        return service.adjudicate(ctx, state, sheet, self.dice, **kw)


def _ref(who: SubjectReference) -> dict[str, str]:
    return {"kind": who.kind, "subject_id": str(who.subject_id)}


def _start(tie_order: list[SubjectReference]) -> dict[str, Any]:
    refs = [_ref(r) for r in tie_order]
    return {
        "check_label": "Initiative",
        "subsystem_tag": "combat",
        "visibility": "shown",
        "operation": "start_encounter",
        "encounter": {
            "combatants": refs,
            "surprised": [],
            "tie_order": refs,
            "newcomers": [],
        },
    }


def _seed(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    rig: Any,
    shape: TurnCreature,
    spell: str | None,
    creator: UUID | None = None,
) -> SubjectReference:
    """*shape* stored in the rig's story: with *spell* as its recorded origin
    and its *creator* (by default the Sojourner's character), legal under
    the story's binding, its references in this story."""
    update: dict[str, Any] = {"hazards": ()}
    if spell is not None:
        update["summon"] = SummonOrigin(
            source=GrantSource(record_key=spell, component_key="effect"),
            summoner_subject=creator or rig.sheet.sheet_id,
        )
    if spell == "spells.find_steed":
        update["creature_type"] = CreatureType.FEY  # the caster's choice
    state = shape.stored.state.model_copy(update=update)
    assert shape.index is not None
    assert validate_creature(shape.index, state) == ()
    assert creature_readiness(state) == ()
    with monkeypatch.context() as m, session_factory() as s:
        state_service.check_references(s, rig.story_id, state)
        m.setattr(state_store, "uuid4", lambda: shape.subject_id)
        state_store.create_creature(
            s, rig.story_id, "Ally", state, rig.sheet.stored.binding, now="t"
        )
        s.commit()
    return SubjectReference(kind="creature", subject_id=shape.subject_id)


def _round(rig: Any, adjudication: _Stored) -> None:
    """Every combatant takes an empty turn: the round under way finishes."""
    with rig.session_factory() as s:
        encounter = coordination.read(s, rig.story_id).document.encounter
    assert encounter is not None
    for entry in encounter.order[encounter.upcoming :]:
        who = entry.subject
        adjudication.rolls = [_edge("begin_turn", who), _edge("end_turn", who)]
        step = rig.turn("The turn passes.")
        assert (
            step.disposition is PipelineDisposition.DELIVERED
        ), step.pipeline_error_summary


INSECT = ("spells.giant_insect.giant_insect", "spells.giant_insect")


def test_a_stored_spell_creature_enters_on_its_creators_count(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    template, spell = INSECT
    shape = _creature(template)
    adjudication = _Stored(session_factory, shape)
    rig = _make_rig(session_factory, adjudication=adjudication)
    try:
        me = SubjectReference(kind="character", subject_id=rig.sheet.sheet_id)
        made = _seed(session_factory, monkeypatch, rig, shape, spell)

        # The tie order puts the creature first.
        adjudication.rolls = [_start([made, me])]
        result = rig.turn("Battle is joined.")
        assert (
            result.disposition is PipelineDisposition.DELIVERED
        ), result.pipeline_error_summary
        assert adjudication.dice is not None
        # One d20: the character's. The creature draws nothing.
        assert [c.args[0] for c in adjudication.dice.roll.call_args_list] == ["1d20"]
        with session_factory() as s:
            document = coordination.read(s, rig.story_id).document
            assert coordination.replay(coordination.logged(s, rig.story_id)) == document
        assert document.encounter is not None
        order = [(e.subject, e.total) for e in document.encounter.order]
        assert order[0][1] == order[1][1]  # one count, the character's
        # Giant Insect's creature goes behind its creator whatever the tie
        # order says.
        assert [s for s, _ in order] == [me, made]

        # The order runs: each in turn on the next Turns.
        _round(rig, adjudication)
        with session_factory() as s:
            again = coordination.read(s, rig.story_id).document.encounter
        assert again is not None and (again.round, again.upcoming) == (2, 0)
    finally:
        rig.orch.close()


def test_a_stored_spell_creature_joins_behind_its_creator_with_no_die(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The character fights a goblin; at the start of the next round the
    giant insect joins: a join Turn that draws no die, its creature on the
    character's standing count, immediately behind it."""
    shape = _creature("spells.giant_insect.giant_insect")
    adjudication = _Stored(session_factory, shape)
    rig = _make_rig(session_factory, adjudication=adjudication)
    try:
        me = SubjectReference(kind="character", subject_id=rig.sheet.sheet_id)
        foe = _seed(session_factory, monkeypatch, rig, _creature(GOBLIN), None)
        adjudication.rolls = [_start([me, foe])]
        started = rig.turn("Battle is joined.")
        assert (
            started.disposition is PipelineDisposition.DELIVERED
        ), started.pipeline_error_summary
        _round(rig, adjudication)
        made = _seed(session_factory, monkeypatch, rig, shape, "spells.giant_insect")
        with session_factory() as s:
            before = coordination.read(s, rig.story_id).document.encounter
        assert before is not None
        standing = [e.subject for e in before.order]
        # The tie order (everyone afterwards, those standing in their order)
        # puts the insect first: it goes behind its creator all the same.
        join = _start([made, *standing]) | {"operation": "join_encounter"}
        join["encounter"]["combatants"] = [_ref(made)]
        adjudication.rolls = [join]
        joined = rig.turn("The insect scuttles in.")
        assert (
            joined.disposition is PipelineDisposition.DELIVERED
        ), joined.pipeline_error_summary
        assert adjudication.dice is not None
        assert adjudication.dice.roll.call_args_list == []
        with session_factory() as s:
            document = coordination.read(s, rig.story_id).document
            assert coordination.replay(coordination.logged(s, rig.story_id)) == document
        after = document.encounter
        assert after is not None
        totals = {e.subject: e.total for e in before.order}
        expected = (
            [(s, totals[s]) for s in standing[: standing.index(me) + 1]]
            + [(made, totals[me])]
            + [(s, totals[s]) for s in standing[standing.index(me) + 1 :]]
        )
        assert [(e.subject, e.total) for e in after.order] == expected
    finally:
        rig.orch.close()


def test_a_reinforcement_tied_with_the_creator_joins_after_its_creature(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The insect stands immediately behind the character on its count. A
    goblin joins next round rolling the same total, and the tie order puts
    it between them: the Turn reads the standing insect from the store, and
    the goblin goes after it."""
    template, spell = INSECT
    shape = _creature(template)
    adjudication = _Stored(session_factory, shape)
    rig = _make_rig(session_factory, adjudication=adjudication)
    try:
        me = SubjectReference(kind="character", subject_id=rig.sheet.sheet_id)
        made = _seed(session_factory, monkeypatch, rig, shape, spell)
        adjudication.faces = [10]
        adjudication.rolls = [_start([me, made])]
        started = rig.turn("Battle is joined.")
        assert (
            started.disposition is PipelineDisposition.DELIVERED
        ), started.pipeline_error_summary
        _round(rig, adjudication)
        with session_factory() as s:
            before = coordination.read(s, rig.story_id).document.encounter
        assert before is not None
        assert [e.subject for e in before.order] == [me, made]
        count = before.order[0].total

        foe = _seed(session_factory, monkeypatch, rig, _creature(GOBLIN), None)
        adjudication.faces = [count - 2]  # the goblin's +2: a tie
        join = _start([me, foe, made]) | {"operation": "join_encounter"}
        join["encounter"]["combatants"] = [_ref(foe)]
        adjudication.rolls = [join]
        joined = rig.turn("A goblin charges in.")
        assert (
            joined.disposition is PipelineDisposition.DELIVERED
        ), joined.pipeline_error_summary
        assert adjudication.dice is not None
        assert [c.args[0] for c in adjudication.dice.roll.call_args_list] == ["1d20"]
        with session_factory() as s:
            document = coordination.read(s, rig.story_id).document
            assert coordination.replay(coordination.logged(s, rig.story_id)) == document
        assert document.encounter is not None
        assert [(e.subject, e.total) for e in document.encounter.order] == [
            (me, count),
            (made, count),
            (foe, count),
        ]
    finally:
        rig.orch.close()


def _riding(proposal: dict[str, Any], steed: SubjectReference, ridden: bool) -> Any:
    entry = {"steed": _ref(steed), "ridden": ridden}
    if "encounter" in proposal:
        proposal["encounter"]["riding"] = [entry]
    else:
        proposal["riding"] = [entry]
    return proposal


@pytest.mark.parametrize("ridden", [None, True])
def test_a_steed_ridden_or_unstated_fails_the_turn_closed(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, ridden: bool | None
) -> None:
    """The character is not Incapacitated, and the GameMaster states no
    riding, or says it is ridden (a controlled mount, not executed): no
    die, no encounter."""
    shape = _creature("spells.find_steed.otherworldly_steed")
    adjudication = _Stored(session_factory, shape)
    rig = _make_rig(session_factory, adjudication=adjudication)
    try:
        me = SubjectReference(kind="character", subject_id=rig.sheet.sheet_id)
        made = _seed(session_factory, monkeypatch, rig, shape, "spells.find_steed")
        start = _start([made, me])
        adjudication.rolls = [start if ridden is None else _riding(start, made, True)]
        result = rig.turn("Battle is joined.")
        assert result.disposition is not PipelineDisposition.DELIVERED
        expected = "is not stated" if ridden is None else "controlled mount"
        assert expected in (result.pipeline_error_summary or "")
        assert adjudication.dice is not None
        assert adjudication.dice.roll.call_args_list == []
        with session_factory() as s:
            stored = coordination.read(s, rig.story_id)
        assert stored.document.encounter is None
    finally:
        rig.orch.close()


def test_an_unridden_steed_enters_and_its_turns_need_riding_restated(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """D2 a on delivered Turns: the steed nobody rides enters on the
    character's count with no die, the tie order putting it first. Its turn
    begins only with riding stated again: unstated (or ridden since), the
    Turn fails closed and the order stays where it was."""
    shape = _creature("spells.find_steed.otherworldly_steed")
    adjudication = _Stored(session_factory, shape)
    rig = _make_rig(session_factory, adjudication=adjudication)
    try:
        me = SubjectReference(kind="character", subject_id=rig.sheet.sheet_id)
        made = _seed(session_factory, monkeypatch, rig, shape, "spells.find_steed")
        adjudication.rolls = [_riding(_start([made, me]), made, False)]
        started = rig.turn("Battle is joined.")
        assert (
            started.disposition is PipelineDisposition.DELIVERED
        ), started.pipeline_error_summary
        assert adjudication.dice is not None
        assert [c.args[0] for c in adjudication.dice.roll.call_args_list] == ["1d20"]
        with session_factory() as s:
            document = coordination.read(s, rig.story_id).document
        assert document.encounter is not None
        order = [(e.subject, e.total) for e in document.encounter.order]
        assert [s for s, _ in order] == [made, me] and order[0][1] == order[1][1]

        unstated = _edge("begin_turn", made)
        mounted = _riding(_edge("begin_turn", made), made, True)
        for refused in (unstated, mounted):
            adjudication.rolls = [refused]
            step = rig.turn("The steed waits.")
            assert step.disposition is not PipelineDisposition.DELIVERED
            with session_factory() as s:
                still = coordination.read(s, rig.story_id).document
            assert still == document
        adjudication.rolls = [
            _riding(_edge("begin_turn", made), made, False),
            _edge("end_turn", made),
        ]
        step = rig.turn("The steed paws the ground.")
        assert (
            step.disposition is PipelineDisposition.DELIVERED
        ), step.pipeline_error_summary
    finally:
        rig.orch.close()


def test_a_creature_creators_steed_is_read_with_its_turn(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An archmage's unridden steed: its begin_turn names only the steed, and
    the Turn reads the archmage too, whose Incapacitated condition decides
    whether the riding fact governs. Delivered."""
    shape = _creature("spells.find_steed.otherworldly_steed")
    adjudication = _Stored(session_factory, shape)
    rig = _make_rig(session_factory, adjudication=adjudication)
    try:
        me = SubjectReference(kind="character", subject_id=rig.sheet.sheet_id)
        archmage = _creature("monsters.mages.archmage")
        mage = _seed(session_factory, monkeypatch, rig, archmage, None)
        made = _seed(
            session_factory,
            monkeypatch,
            rig,
            shape,
            "spells.find_steed",
            mage.subject_id,
        )
        adjudication.rolls = [_riding(_start([made, mage, me]), made, False)]
        started = rig.turn("Battle is joined.")
        assert (
            started.disposition is PipelineDisposition.DELIVERED
        ), started.pipeline_error_summary
        with session_factory() as s:
            encounter = coordination.read(s, rig.story_id).document.encounter
        assert encounter is not None
        for entry in encounter.order:
            who = entry.subject
            begin = _edge("begin_turn", who)
            adjudication.rolls = [
                _riding(begin, made, False) if who == made else begin,
                _edge("end_turn", who),
            ]
            step = rig.turn("The turn passes.")
            assert (
                step.disposition is PipelineDisposition.DELIVERED
            ), step.pipeline_error_summary
    finally:
        rig.orch.close()
