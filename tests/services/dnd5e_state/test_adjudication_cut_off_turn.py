"""#231 M2: the GameMaster's answer has room for the largest output the
existing bounds allow, and an answer cut off at the output limit is refused
before anything it names is applied.

The real orchestrator and adjudication pass service run on a real database
with a scripted provider (``test_sheet_correction_turn.rig``) whose answers
are marked as stopped at the limit. Each answer below would be accepted if it
had finished (the controls deliver); cut off, the Turn fails with nothing
written and the Writer is never called. The clarification asks keep the
earlier 512 cap and are held to the same rule (sunlight and reduction here;
reaction in ``test_reaction_question_budget``; choice in
``tests/pipeline/orchestrator/test_companion_choice_cut_off``). Native SDK
stop signals are proved in ``tests/pipeline/provider/test_adapter_cut_off``.

The size check is an estimate from serialized characters, not a token count:
no tokenizer is called, and the characters-per-token figure is a planning
assumption for compact JSON, not a property of every model.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass

import pytest

from afterworlds.api.pipeline_wiring import _make_rpg_companion_checker
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.provider._models import (
    ProviderCallRequest,
    ProviderCallResult,
)
from afterworlds.pipeline.rpg.config import (
    ADJUDICATION_CLARIFICATION_MAX_TOKENS,
    ADJUDICATION_MAX_ROLLS_PER_TURN,
    ADJUDICATION_MAX_TOKENS,
)
from afterworlds.pipeline.rpg.models import AdjudicationPassError
from tests.services.dnd5e_state.conftest import Table
from tests.services.dnd5e_state.test_companion_bind_turn import _bind, _registry, _rig
from tests.services.dnd5e_state.test_experience_award_turn import (
    OLD,
    ROLL,
    awarded,
    playing,
    proposals,
)
from tests.services.dnd5e_state.test_sheet_advancement import events
from tests.services.dnd5e_state.test_sheet_correction_turn import OLD as HELD
from tests.services.dnd5e_state.test_sheet_correction_turn import (
    GameMaster,
    corrections,
    held_story,
    rig,
    waiting,
)
from tests.services.dnd5e_state.test_sheet_correction_turn import answer as timed
from tests.services.dnd5e_state.test_sheet_repair import reloaded

Seeder = Callable[..., None]


@dataclass
class CutOff(GameMaster):
    """The same scripted answer, reported as stopped at the output limit."""

    def call(self, request: ProviderCallRequest) -> ProviderCallResult:
        return super().call(request).model_copy(update={"truncated": True})


ANSWERS = {
    "award": awarded(),
    "companion_bind": proposals(companion_bind=_bind()),
    "a_roll_prefix": proposals(rolls=[ROLL]),
    "ordinary": proposals(),
}


@pytest.mark.parametrize("answer", ANSWERS)
def test_a_cut_off_answer_fails_the_turn_and_writes_nothing(
    table: Table, srd_content: Seeder, answer: str
) -> None:
    story, hero = playing(table, srd_content)
    cut = CutOff([ANSWERS[answer]])
    r = rig(table, story, cut)
    service = r.orch._rpg_adjudication_service  # noqa: SLF001 - test wiring
    service._companion_checker = _make_rpg_companion_checker(table.factory)
    try:
        result = r.turn()
    finally:
        r.orch.close()
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "cut off at the output limit" in (result.pipeline_error_summary or "")
    assert len(cut.requests) == 1  # one call: no retry, no second ask
    assert cut.requests[0].max_output_tokens == ADJUDICATION_MAX_TOKENS
    assert reloaded(table, hero) == (1, OLD) and events(table, story) == []
    assert _registry(table, story) == ([], 1)
    assert r.writer.calls == []


@pytest.mark.parametrize("answer", ["award", "companion_bind", "ordinary"])
def test_the_same_answer_finished_is_delivered(
    table: Table, srd_content: Seeder, answer: str
) -> None:
    story, _ = playing(table, srd_content)
    r = _rig(table, story, ANSWERS[answer])
    try:
        result = r.turn()
    finally:
        r.orch.close()
    assert (
        result.disposition is PipelineDisposition.DELIVERED
    ), result.pipeline_error_summary
    assert r.gamemaster.requests[0].max_output_tokens == ADJUDICATION_MAX_TOKENS


def test_a_cut_off_clarification_fails_the_pass_and_flips_no_coin() -> None:
    """The sunlight ask: an answer that would settle the roll, cut off."""
    from tests.pipeline.rpg.test_sunlight_at_roll import (
        _answer,
        _call,
        _Dice,
        _Gm,
        _no_fight,
        _pair,
        _topple,
        _turn,
    )

    class _CutAsk(_Gm):
        def call(self, request: ProviderCallRequest) -> ProviderCallResult:
            result = super().call(request)
            asked = request.forced_tool_name == "determine_sunlight"
            return result.model_copy(update={"truncated": asked})

    fighter, shadow = _pair()
    answer = _answer(_call(shadow, "none") | {"request": 0})
    gm, dice = _CutAsk([_topple(shadow)], answer), _Dice()
    with pytest.raises(AdjudicationPassError, match="cut off at the output limit"):
        _turn(fighter, shadow, _no_fight(fighter), gm, dice)
    assert len(gm.requests) == 2 and dice.calls == []
    main, ask = gm.requests
    assert main.max_output_tokens == ADJUDICATION_MAX_TOKENS
    assert ask.max_output_tokens == ADJUDICATION_CLARIFICATION_MAX_TOKENS == 512


def test_a_cut_off_reduction_answer_writes_nothing(
    table: Table, srd_content: Seeder
) -> None:
    """The sheet-correction ask: a valid timing, cut off. The correction stays
    held, the sheet unchanged, and the ask had the short cap."""
    story, sheet = held_story(table, srd_content, HELD)
    cut = CutOff([timed("expired")])
    r = rig(table, story, cut)
    try:
        result = r.turn()
    finally:
        r.orch.close()
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "cut off at the output limit" in (result.pipeline_error_summary or "")
    [asked] = cut.requests
    assert asked.forced_tool_name == "determine_reduction"
    assert asked.max_output_tokens == ADJUDICATION_CLARIFICATION_MAX_TOKENS
    assert reloaded(table, sheet) == (1, HELD)
    assert [e[0] for e in corrections(table, story)] == ["held"]
    assert waiting(table, story) is not None and r.writer.calls == []


#: Planning assumption for compact JSON (keys, short strings, numbers):
#: deliberately below the 3 to 4 characters per token usually seen for such
#: text. An estimate, not a guarantee: some model's tokenizer may do worse.
PLANNING_CHARS_PER_TOKEN = 2.5


def test_the_largest_bounded_outputs_fit_the_cap_by_estimate() -> None:
    """The M2 companions' complete binds (the route's own payloads) and a
    complex Turn at the roll bound: five weapon attacks with mastery and a
    sunlight call each, and a long reasoning note. Each fits 4096 under the
    planning ratio; the old 512 was too small even at 4 characters a token."""
    from tests.ingestion.mechanical.m2_owner_play import _bind as route_bind
    from tests.pipeline.rpg.test_sunlight_at_roll import NOON, _call, _pair, _topple
    from tests.services.dnd5e_state.builders import real_index

    index = real_index()
    _, shadow = _pair()
    attack = _topple(shadow, _call(shadow, "sunlight", NOON))
    outputs = {
        "Wren": route_bind(index, "Wren", "R", ("leather_armor", "shortsword")),
        "Oska": route_bind(index, "Oska", "B", ("greataxe",)),
        "five attacks": {
            "rolls": [attack.model_dump(mode="json", exclude_none=True)]
            * ADJUDICATION_MAX_ROLLS_PER_TURN,
            "reasoning_note": "The fighter presses the Shadow across the yard. " * 6,
        },
    }
    for name, output in outputs.items():
        characters = len(json.dumps(output, separators=(",", ":")))
        assert characters / 4 > 512, name  # the defect: over the old cap
        estimate = characters / PLANNING_CHARS_PER_TOKEN
        assert estimate <= ADJUDICATION_MAX_TOKENS, (name, characters)


def _estimate(output: object) -> float:
    return len(json.dumps(output, separators=(",", ":"))) / PLANNING_CHARS_PER_TOKEN


def test_the_short_asks_fit_their_cap_at_every_schema_maximum_but_sunlight() -> None:
    """Every string at its schema maxLength. Reduction, choice and reaction
    (asked one question at a time) are bounded and fit 512 by estimate.
    Sunlight's ``sunlight`` array has no bound: one call per position, and at
    the 400-character basis three differently placed creatures already pass
    512 by estimate. Kept at 512 by decision; such an answer is refused, not
    read (the open question in the playability doc)."""
    from tests.pipeline.rpg.test_sunlight_at_roll import _call, _pair

    basis = "b" * 400
    bounded = {
        "reduction": {"timing": "active_later_round", "basis": basis},
        "choice": {"option_id": "o" * 200, "basis": basis},
        "reaction": {
            "decisions": [
                {"question": 0, "decision": "decline", "weapon": "w" * 80}
                | {"basis": basis}
            ]
        },
    }
    for name, output in bounded.items():
        assert _estimate(output) <= ADJUDICATION_CLARIFICATION_MAX_TOKENS, name
    shadows = [_pair()[1] for _ in range(3)]
    calls = [
        _call(s, "sunlight", basis) | {"request": 0, "same_as": None} for s in shadows
    ]
    assert _estimate({"sunlight": calls[:2]}) <= ADJUDICATION_CLARIFICATION_MAX_TOKENS
    assert _estimate({"sunlight": calls}) > ADJUDICATION_CLARIFICATION_MAX_TOKENS
