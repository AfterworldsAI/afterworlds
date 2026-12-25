"""CRD Issue 15d (#231 M1): a GameMaster's Parry on a delivered Turn
(:func:`afterworlds.pipeline.rpg.hit_reactions.parried`).

A Wizard's Club attack hits a Knight (``monsters-A-Z.md``:10280, Parry +2)
by exactly its AC, on backend dice. The Turn's adjudication asks the
GameMaster one typed post-hit question (``decide_reaction``) carrying the
weapon test, after the d20 and before any damage die:

* ``take``: AC + 2 against that attack, so it misses. Only the d20 is drawn,
  and the Knight's HP are unchanged;
* ``decline``: the hit stands and the damage die is drawn;
* ``inapplicable`` (not established as holding a weapon): the hit stands,
  nothing is spent, and it is audited apart from a decline.

A hit the bonus cannot change, and a miss, ask nothing. Where no decision
can be asked (no action-resolution service), the attack keeps its hold
before any die.

Authority is the recorded C27 release only: the Knight's bound template
types Parry (``creature_hit_armor_class_reaction``; :func:`_c27` checks it).
After delivery, roll evidence keeps the GameMaster's Parry hidden and never
reports the raised AC.
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import RangeClass
from afterworlds.models.rpg import DiceResult
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.provider._models import ProviderToolCallPart
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.caller import DECIDE_REACTION_TOOL_NAME
from afterworlds.pipeline.rpg.dice import SystemRandomDiceService
from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
from afterworlds.services.dnd5e_state import store as state_store
from tests.pipeline.orchestrator import test_spatial_turn as spatial
from tests.pipeline.orchestrator.test_m1_contributor_turns import (
    _club_attack,
    _Pass,
    _read,
    _story,
)
from tests.pipeline.rpg.test_adjudication_service import _FakeProvider
from tests.pipeline.rpg.test_weapon_attacks import _creature

KNIGHT = "monsters.knight.knight"
_HP = 52


def _c27(holder: Any) -> Any:
    """*holder* unchanged, once its bound template's recorded C27 fact is
    confirmed to type the Knight's Parry (:10280): +2 AC against a melee
    attack roll that hits, while holding a weapon."""
    from afterworlds.pipeline.rpg import reaction_choices

    response = reaction_choices.executable(holder, "ac_bonus")
    assert response is not None, "the bound release does not type Parry"
    assert (
        response.entry,
        response.amount,
        response.range_class,
        response.requires_holding_weapon,
    ) == ("Parry", 2, RangeClass.MELEE, True)
    return holder


class _Gm(_FakeProvider):
    """The proposals, then the GameMaster's scripted ``decide_reaction``."""

    def __init__(self, proposals: list[Any]) -> None:
        super().__init__(proposals)
        self.answers: list[tuple[str, str | None]] = []
        self.asked: list[Any] = []

    def call(self, request: Any) -> Any:
        result = super().call(request)
        if request.forced_tool_name != DECIDE_REACTION_TOOL_NAME:
            return result
        self.asked.append(request)
        decision, weapon = self.answers.pop(0)
        part = ProviderToolCallPart(
            tool_name=DECIDE_REACTION_TOOL_NAME,
            tool_input={
                "decisions": [
                    {
                        "question": 0,
                        "decision": decision,
                        "weapon": weapon,
                        "basis": "the knight's longsword is drawn",
                    }
                ]
            },
        )
        return result.model_copy(update={"content_parts": [part]})


class _Parrying(_Pass):
    """The real pass, the Knight read from the store, the GameMaster asked."""

    gm: _Gm

    def _subject(self, _story: Any, ref: Any) -> Any:
        if ref.kind != "creature":
            return self._held(self.sheet)
        with self._factory() as s:
            stored = state_store.get_creature(s, self.goblin.subject_id)
        assert stored is not None
        return dataclasses.replace(self.goblin, stored=stored)

    def adjudicate(self, ctx: Any, state: Any, sheet: Any, dice: Any, **kw: Any) -> Any:
        from unittest.mock import MagicMock

        self.sheet = sheet
        self.dice = MagicMock(wraps=dice)
        self.gm._proposals = self.rolls  # noqa: SLF001
        service = RpgAdjudicationPassService(
            adapter=D20RulesSystemAdapter(),
            subject_loader=self._subject,
            coordination_loader=lambda story: _read(self._factory, story),
            bounded_loader=lambda _story, _ref: [],
            aura_loader=lambda _story: [],
        )
        kw["provider"] = self.gm
        return service.adjudicate(ctx, state, self._held(sheet), self.dice, **kw)


@pytest.fixture
def d20s(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    """Backend dice: each d20 pops the next scripted face; damage dice show
    their maximum. Every expression drawn is kept on ``d20s.drawn``."""

    class _Faces(list[int]):
        drawn: list[str]

    faces = _Faces()
    drawn: list[str] = []

    def roll(self: object, expression: str) -> DiceResult:
        drawn.append(expression)
        if expression == "1d20":
            raw: tuple[int, ...] = (faces.pop(0),)
        else:
            count, sides = expression.split("d")
            raw = (int(sides.split("+")[0].split("-")[0]),) * int(count or 1)
        return DiceResult(expression=expression, raw_rolls=raw, chosen=sum(raw))

    monkeypatch.setattr(SystemRandomDiceService, "roll", roll)
    faces.drawn = drawn  # type: ignore[attr-defined]
    return faces


def _rig(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    sequences: bool = True,
) -> tuple[Any, _Parrying, Any]:
    """*sequences*: the action-resolution service wired, as production's
    pipeline wiring does (decisions can be asked and recorded)."""
    knight = _c27(_creature(KNIGHT, hp=_HP))
    rig, adjudication, _ = _story(
        session_factory, monkeypatch, {"cls": "classes.wizard", "level": 3}, knight
    )
    adjudication.__class__ = _Parrying
    adjudication.gm = _Gm([])
    with monkeypatch.context() as m, session_factory() as s:
        m.setattr(state_store, "uuid4", lambda: knight.subject_id)
        state_store.create_creature(
            s,
            rig.story_id,
            "Ser Hale",
            knight.stored.state,
            rig.sheet.stored.binding,
            now="t",
        )
        s.commit()
    if sequences:
        from afterworlds.pipeline.rpg.sequence import ActionResolutionService

        rig.orch._rpg_sequence_service = ActionResolutionService(  # noqa: SLF001
            adjudication,  # type: ignore[arg-type]
            D20RulesSystemAdapter(),
            SystemRandomDiceService(),
            session_factory,
            lambda _story: (
                rig.orch._rpg_session_resolver(_story),
                rig.sheet,
            ),  # noqa: SLF001
        )
    return rig, adjudication, knight


def _knight_hp(session_factory: Any, knight: Any) -> int:
    with session_factory() as s:
        stored = state_store.get_creature(s, knight.subject_id)
    assert stored is not None
    return int(stored.state.hit_points.current)


def _attack_rows(rig: Any) -> list[Any]:
    return [
        r for r in spatial._audit_rows(rig) if "attack" in r.check_label.lower()
    ]  # noqa: SLF001


def _swing(rig: Any, knight: Any) -> list[dict[str, Any]]:
    """The Wizard's own turn: begin it, swing the Club, end it."""
    from tests.pipeline.orchestrator.test_m1_contributor_turns import _me
    from tests.pipeline.orchestrator.test_rage_turn import _edge

    me = _me(rig)
    return [_edge("begin_turn", me), _club_attack(knight), _edge("end_turn", me)]


def _calibrate(
    rig: Any, adjudication: _Parrying, knight: Any, d20s: list[int]
) -> tuple[int, int, Any]:
    """(attack bonus, AC, the OOC state of that plain attack): one Turn whose
    natural 2 misses and asks nothing."""
    d20s.append(2)
    adjudication.rolls = _swing(rig, knight)
    first = rig.turn("I swing my club at the knight.")
    assert (
        first.disposition is PipelineDisposition.DELIVERED
    ), first.pipeline_error_summary
    assert adjudication.gm.asked == []
    [row] = _attack_rows(rig)
    from afterworlds.pipeline.rpg.roll_evidence import read_turn_roll_evidence

    with rig.session_factory() as s:
        [plain] = read_turn_roll_evidence(
            s, story_id=rig.story_id, turn_id=first.turn_id
        )
    return row.total - 2, int(row.dc), plain.state


@pytest.mark.parametrize(
    ("answer", "weapon", "hits"),
    [
        ("take", "Longsword", False),
        ("decline", "Longsword", True),
        ("inapplicable", None, True),
    ],
)
def test_the_gamemaster_answers_parry_after_a_melee_hit(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    d20s: list[int],
    answer: str,
    weapon: str | None,
    hits: bool,
) -> None:
    rig, adjudication, knight = _rig(session_factory, monkeypatch)
    try:
        bonus, ac, plain = _calibrate(rig, adjudication, knight, d20s)
        face = ac - bonus  # hits by exactly its AC: the +2 can change it
        assert 2 <= face <= 19, (bonus, ac)
        drawn = d20s.drawn  # type: ignore[attr-defined]
        del drawn[:]
        d20s.append(face)
        adjudication.gm.answers = [(answer, weapon)]
        adjudication.rolls = _swing(rig, knight)
        delivered = rig.turn("I swing my club at the knight.")
        assert (
            delivered.disposition is PipelineDisposition.DELIVERED
        ), delivered.pipeline_error_summary

        # One typed post-hit question, the weapon test on it, backend only.
        [asked] = adjudication.gm.asked
        block = asked.rendered_blocks[-1].text
        [question] = json.loads(block.split("\n")[1])
        assert question["reaction"] == "Parry" and question["response"] == "ac_bonus"
        assert question["amount"] == 2 and isinstance(question["weapons"], list)
        assert str(knight.subject_id) not in (delivered.delivered_output or "")

        # The die, once; the damage die only where the hit stands.
        assert drawn[0] == "1d20" and drawn.count("1d20") == 1
        assert (len(drawn) > 1) is hits, drawn
        assert (_knight_hp(session_factory, knight) < _HP) is hits

        row = _attack_rows(rig)[-1]
        took = answer == "take"
        assert json.loads(row.raw_rolls_json) == [face] and row.total == ac
        assert row.outcome == ("failure" if took else "success"), row.outcome
        provenance = json.loads(row.modifiers_json)
        decisions = provenance.get("reaction_decisions", [])
        assert [(d["decision"], d["chooser"]) for d in decisions] == [
            (answer, "gamemaster")
        ], provenance
        taken = provenance.get("reactions", [])
        assert [t["added"] for t in taken] == ([2] if took else [])
        # The row explains its outcome: the AC it states plus the take's +2.
        # (The in-pass row keeps ``dc`` at the base AC: turn51 finding 5.)
        assert int(row.dc) == ac, (row.dc, ac)
        hit = row.total >= int(row.dc) + sum(t["added"] for t in taken)
        assert hit is (row.outcome == "success")

        # OOC: the GameMaster's Parry stays hidden; the raised AC is never
        # given, and the raw hit is never reported as final.
        from afterworlds.pipeline.rpg.roll_evidence import (
            RollEvidenceState,
            read_turn_roll_evidence,
        )

        with session_factory() as s:
            proofs = read_turn_roll_evidence(
                s, story_id=rig.story_id, turn_id=delivered.turn_id
            )
        [proof] = proofs  # this Turn's one public roll (edges carry no dice)
        shown = proof.model_dump_json()
        assert str(knight.subject_id) not in shown and "Parry" not in shown
        # A backend in-pass attack row has no sequence, so the reader's
        # sequence-less shortcut (roll_evidence.py:217) leaves every answer
        # as unprovable as the same Club attack with no Reaction (the
        # calibration Turn): nothing is stated, so neither the hidden take nor
        # a raw-as-final total can surface (turn51 finding 6).
        assert proof.state is plain is RollEvidenceState.UNVERIFIED, (proof, plain)
        assert proof.facts is None, proof
    finally:
        rig.orch.close()


@pytest.mark.parametrize("extra", [0, 2], ids=["miss", "unchangeable-hit"])
def test_parry_is_not_asked_where_it_cannot_change_the_result(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, d20s: list[int], extra: int
) -> None:
    """A miss, and a hit by AC + 2 (the raised AC is still hit), ask nothing."""
    rig, adjudication, knight = _rig(session_factory, monkeypatch)
    try:
        bonus, ac, _ = _calibrate(rig, adjudication, knight, d20s)
        face = ac - bonus - 1 if extra == 0 else ac - bonus + extra
        assert 2 <= face <= 19
        d20s.append(face)
        adjudication.rolls = _swing(rig, knight)
        delivered = rig.turn("I swing my club at the knight.")
        assert (
            delivered.disposition is PipelineDisposition.DELIVERED
        ), delivered.pipeline_error_summary
        assert adjudication.gm.asked == []
        assert "reaction_decisions" not in json.loads(
            _attack_rows(rig)[-1].modifiers_json
        )
    finally:
        rig.orch.close()


def test_where_no_decision_can_be_asked_parry_keeps_its_hold_before_the_die(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, d20s: list[int]
) -> None:
    """No action-resolution service (``steps.can_decide()`` false): refused
    before any die, nothing written (turn51 defect 2, lane A's gate)."""
    rig, adjudication, knight = _rig(session_factory, monkeypatch, sequences=False)
    try:
        d20s.append(15)
        adjudication.rolls = _swing(rig, knight)
        refused = rig.turn("I swing my club at the knight.")
        assert refused.disposition is PipelineDisposition.PIPELINE_ERROR
        assert "after earlier dice" not in (refused.pipeline_error_summary or "")
        assert d20s.drawn == [] and adjudication.gm.asked == []  # type: ignore[attr-defined]
        assert spatial._audit_rows(rig) == []  # noqa: SLF001
        assert _knight_hp(session_factory, knight) == _HP
    finally:
        rig.orch.close()
