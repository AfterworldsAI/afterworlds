"""The GameMaster's Reaction questions in one Turn are bounded by the rolls
they answer, not the proposal limit (CRD Issue 15d, #231 M1; PR #262 P2).

One ``creature_save_effect`` rolls a save per target, so a Sphinx of Wonder
covering six savers (``reaction_coverage``) can be asked six times, more
than ``ADJUDICATION_MAX_ROLLS_PER_TURN`` (5, a proposal count). Each answer
is taken and the Turn resolves after the last; a question that makes no
progress fails closed before any further provider call
(:func:`.service.gamemaster_question_due`, shared with the orchestrator's
delivery Turn).
"""

from __future__ import annotations

import json
from typing import Any
from uuid import uuid4

import pytest

from afterworlds.pipeline.rpg.config import (
    ADJUDICATION_CLARIFICATION_MAX_TOKENS,
    ADJUDICATION_MAX_ROLLS_PER_TURN,
)
from afterworlds.pipeline.rpg.service import gamemaster_question_due
from afterworlds.pipeline.rpg.steps import build_decision
from tests.pipeline.rpg.test_burst_of_ingenuity import (
    _covering,
    _saves,
    _sphinx,
)
from tests.pipeline.rpg.test_creature_effects import _breath, _wyrmling
from tests.pipeline.rpg.test_prose_holds import _mob, _stating
from tests.pipeline.rpg.test_shared_damage import _fighter

_SAVERS = ADJUDICATION_MAX_ROLLS_PER_TURN + 1


def _run(
    answers: list[str], savers: int = _SAVERS, cut: bool = False
) -> dict[str, Any]:
    """A dragon's breath on *savers* wolves, a GameMaster sphinx within 30
    feet of each (sequences on, AI dice), each ``decide_reaction`` answered
    with the next of *answers* (reported stopped at the output limit if
    *cut*)."""
    from afterworlds.models.enums import DiceHandling
    from afterworlds.pipeline.provider._models import ProviderToolCallPart
    from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
    from afterworlds.pipeline.rpg.caller import DECIDE_REACTION_TOOL_NAME
    from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
    from tests.pipeline.rpg import test_shared_damage as shared
    from tests.pipeline.rpg.test_adjudication_service import (
        _STORY_ID,
        _TURN_ID,
        _FakeProvider,
        _make_assembled,
        _make_session,
    )
    from tests.pipeline.rpg.test_prose_holds import _low_dice
    from tests.pipeline.rpg.test_turn_sequencing import actor_turn

    sheet, sphinx, dragon = _fighter(), _sphinx(spent=0), _wyrmling()
    wolves = tuple(_mob("animals.wolf", hp=40) for _ in range(savers))
    breath = _covering(_stating(_breath(dragon, *wolves)), (sphinx, wolves))
    left = list(answers)
    asked: list[str] = []

    class _Deciding(_FakeProvider):  # type: ignore[misc]
        def call(self, request: Any) -> Any:
            result = super().call(request)
            if request.forced_tool_name != DECIDE_REACTION_TOOL_NAME:
                return result
            # Every reaction ask keeps the short cap (#231 M2); a failure here
            # surfaces as the pass's error, so no test below can pass with it.
            assert request.max_output_tokens == ADJUDICATION_CLARIFICATION_MAX_TOKENS
            asked.append(request.rendered_blocks[-1].text)
            decision = {"question": 0, "decision": left.pop(0), "weapon": None}
            part = ProviderToolCallPart(
                tool_name=DECIDE_REACTION_TOOL_NAME,
                tool_input={"decisions": [{**decision, "basis": "budget probe"}]},
            )
            return result.model_copy(update={"content_parts": [part], "truncated": cut})

    by_id = {str(s.subject_id): s for s in (sheet, dragon, *wolves, sphinx)}
    proposals = shared._on_its_turn(sheet, [breath])  # noqa: SLF001
    dice = _low_dice()
    result = RpgAdjudicationPassService(
        adapter=D20RulesSystemAdapter(),
        subject_loader=lambda _story, ref: by_id[str(ref.subject_id)],
        coordination_loader=actor_turn(sheet),
        bounded_loader=lambda _story, _ref: [],
        aura_loader=lambda _story: [],
        template_loader=lambda _story, keys: [sphinx],
    ).adjudicate(
        _make_assembled(),
        _make_session(DiceHandling.AI_ROLLS),
        sheet,
        dice,
        provider=_Deciding(
            [p.model_dump(mode="json", exclude_none=True) for p in proposals]
        ),
        story_id=_STORY_ID,
        originating_turn_id=_TURN_ID,
        sequences=True,
    )
    assert not left, left  # every scripted answer was asked for
    [record] = [
        r for r in result.proposals if "targets" in json.loads(r.modifiers_json or "{}")
    ]
    return {
        "result": result,
        "record": record,
        "asked": asked,
        "wolves": wolves,
        "sphinx": sphinx,
        "d20s": [c.args[0] for c in dice.roll.call_args_list].count("1d20"),
    }


def _decisions(record: Any) -> list[dict[str, Any]]:
    return list(json.loads(record.modifiers_json).get("reaction_decisions") or [])


@pytest.mark.parametrize("last", ["decline", "take"])
def test_six_covered_savers_are_each_asked_and_the_turn_resolves(last: str) -> None:
    """Six wolves' saves, the sphinx declining the first five: the sixth is
    asked and its answer taken (a take adds 2 to that save alone), and the
    Turn resolves after it. Each die is drawn once, one decision per die."""
    answers = ["decline"] * (_SAVERS - 1) + [last]
    out = _run(answers)
    record, wolves, sphinx = out["record"], out["wolves"], out["sphinx"]
    assert len(out["asked"]) == _SAVERS
    # Each question names its own wolf, in roll order.
    for question, wolf in zip(out["asked"], wolves, strict=True):
        assert str(wolf.subject_id) in question
    assert out["d20s"] == _SAVERS  # one save die per wolf, none drawn twice
    decided = _decisions(record)
    assert [d["decision"] for d in decided] == answers
    assert len({d["die"] for d in decided}) == _SAVERS
    taken = json.loads(record.modifiers_json).get("reactions") or []
    on_sphinx = [e for e in record.sheet_effects if e.subject_id == sphinx.subject_id]
    saves = _saves(record)
    if last == "take":
        [take] = taken
        assert take["die"] == decided[-1]["die"] and take["added"] == 2
        assert [str(r.subject_id) for r in record.reactions_taken] == [
            str(sphinx.subject_id)
        ]
        assert len(on_sphinx) == 1  # one use, spent once
        totals = [saves[str(w.subject_id)]["total"] for w in wolves]
        assert totals[-1] == totals[0] + 2 and len(set(totals[:-1])) == 1
    else:
        assert not taken and not record.reactions_taken and not on_sphinx
    # The usage of every question is the Turn's.
    usage = out["result"]
    assert usage.provider is not None and usage.input_token_count is not None


def test_a_first_take_ends_the_questions() -> None:
    """A take on the first save spends the Reaction: nothing more is asked."""
    out = _run(["take"])
    assert len(out["asked"]) == 1 and out["d20s"] == _SAVERS
    [take] = json.loads(out["record"].modifiers_json)["reactions"]
    assert take["die"] == _decisions(out["record"])[0]["die"]


def test_a_cut_off_reaction_answer_fails_the_pass() -> None:
    """#231 M2: a well-formed "take" stopped at the output limit is refused;
    the Reaction is not spent and no result (record) is returned."""
    from afterworlds.pipeline.rpg.models import AdjudicationPassError

    with pytest.raises(AdjudicationPassError, match="cut off at the output limit"):
        _run(["take"], cut=True)


def _snapshot() -> Any:
    from afterworlds.pipeline.rpg.dice import DecisionOption, DecisionRequest

    return build_decision(
        DecisionRequest(
            decider=("creature", str(uuid4())),
            prompt="p",
            options=(DecisionOption("decline", "Decline", ()),),
            source_refs=("r",),
        ),
        sequence_id=uuid4(),
        operation=0,
        index=0,
        gamemaster=True,
    )


def test_a_question_without_progress_fails_before_the_provider() -> None:
    """The shared guard: a question already answered, or more questions than
    rolls drawn, is refused; a new question about a drawn roll is due."""
    from afterworlds.pipeline.rpg.models import AdjudicationPassError

    snapshot = _snapshot()
    gamemaster_question_due(snapshot, set(), 1)
    with pytest.raises(AdjudicationPassError, match="asked again"):
        gamemaster_question_due(snapshot, {snapshot.decision_id}, 6)
    with pytest.raises(AdjudicationPassError, match="drew rolls"):
        gamemaster_question_due(snapshot, {uuid4()}, 1)
    with pytest.raises(AdjudicationPassError, match="drew rolls"):
        gamemaster_question_due(snapshot, set(), 0)


def test_two_holders_double_the_budget_per_roll() -> None:
    """Two GameMaster sphinxes each covering six wolves: twelve questions on
    six rolls, every one asked and answered, and the Turn resolves (a bound
    of one question per roll would fail it at the seventh). The guard allows
    *per_roll* questions per roll, never more."""
    from afterworlds.pipeline.rpg.models import AdjudicationPassError
    from tests.pipeline.rpg.test_burst_of_ingenuity import _choose

    dragon = _wyrmling()
    first, second = sorted(
        (_sphinx(spent=0), _sphinx(spent=0)), key=lambda h: str(h.subject_id)
    )
    wolves = tuple(_mob("animals.wolf", hp=40) for _ in range(_SAVERS))
    breath = _covering(
        _stating(_breath(dragon, *wolves)), (first, wolves), (second, wolves)
    )
    out = _choose(
        [breath],
        dragon,
        *wolves,
        stored=(first, second),
        answers=("decline",) * (2 * _SAVERS),
    )
    assert len(out["asked"]) == 2 * _SAVERS and not out["unasked"]
    for n, question in enumerate(out["asked"]):
        assert str(wolves[n // 2].subject_id) in question
        assert str((first, second)[n % 2].subject_id) in question
    snapshot = _snapshot()
    gamemaster_question_due(snapshot, {uuid4()}, 1, per_roll=2)
    with pytest.raises(AdjudicationPassError, match="drew rolls"):
        gamemaster_question_due(snapshot, {uuid4(), uuid4()}, 1, per_roll=2)


def test_the_budget_counts_every_holder_answered_for() -> None:
    """:func:`.service.gamemaster_per_roll`: the GameMaster's bound holders
    and every holder of a question already asked (a delivery checkpoint's
    applied operation is not prepared again), at least one; the Sojourner's
    own holder is not the GameMaster's."""
    from types import SimpleNamespace

    from afterworlds.pipeline.rpg.dice import DecisionOption, DecisionRequest
    from afterworlds.pipeline.rpg.reaction_choices import Answering
    from afterworlds.pipeline.rpg.service import gamemaster_per_roll

    a, b, c = (str(uuid4()) for _ in range(3))
    prepared = SimpleNamespace(
        answering={
            0: (
                Answering(("creature", a), frozenset(), None),
                Answering(("creature", b), frozenset(), ("character", c)),
            )
        }
    )
    assert gamemaster_per_roll(SimpleNamespace(answering={})) == 1  # type: ignore[arg-type]
    assert gamemaster_per_roll(prepared) == 1  # type: ignore[arg-type]
    earlier = build_decision(
        DecisionRequest(
            decider=("gamemaster", ""),
            prompt="p",
            options=(
                DecisionOption(f"take:{c}", "Take", ()),
                DecisionOption("decline", "Decline", ()),
            ),
            source_refs=("r",),
        ),
        sequence_id=uuid4(),
        operation=0,
        index=0,
        gamemaster=True,
    )
    assert gamemaster_per_roll(prepared, [earlier]) == 2  # type: ignore[arg-type]


def test_a_repeated_question_is_never_asked_twice(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A replay that reaches the same question again (its answer lost)
    fails the pass after one provider call, never a second: a second ask
    would find no scripted answer."""
    import dataclasses

    from afterworlds.pipeline.rpg.models import AdjudicationPassError
    from afterworlds.pipeline.rpg.steps import SequenceDice

    real = SequenceDice.restarted

    def lost(self: Any, answer: Any) -> Any:
        return dataclasses.replace(real(self, answer), accept=None)

    monkeypatch.setattr(SequenceDice, "restarted", lost)
    with pytest.raises(AdjudicationPassError, match="asked again"):
        _run(["decline"])
