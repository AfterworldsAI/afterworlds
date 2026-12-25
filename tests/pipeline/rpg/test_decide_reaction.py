"""#231 M1 (CRD Issue 15d): prompt v51 and the GameMaster's ``decide_reaction``
forced tool for post-roll Reactions (Parry, ``monsters-A-Z.md``:10280; Burst
of Ingenuity, :15976). The answer is checked against its own questions:
nothing is defaulted, a held-weapon trigger names a listed weapon, and
``inapplicable`` exists only where the trigger needs a held weapon."""

from __future__ import annotations

import json
from typing import Any

import pytest

from afterworlds.pipeline.rpg.caller import (
    DECIDE_REACTION_TOOL_NAME,
    DECIDE_REACTION_TOOL_SPEC,
    ReactionQuestion,
    parse_reaction_decisions,
    reaction_question_block,
)
from afterworlds.pipeline.rpg.service import load_adjudication_prompt

_KNIGHT = {"kind": "creature", "subject_id": "00000000-0000-0000-0000-00000000000a"}
_SPHINX = {"kind": "creature", "subject_id": "00000000-0000-0000-0000-00000000000b"}
PARRY = ReactionQuestion(
    question=0,
    holder=_KNIGHT,
    reaction="Parry",
    response="ac_bonus",
    amount=2,
    roll={"kind": "attack", "d20": 14, "total": 19, "against": 18},
    weapons=["Greatsword"],
)
BURST = ReactionQuestion(
    question=1,
    holder=_SPHINX,
    reaction="Burst of Ingenuity",
    response="roll_bonus",
    amount=2,
    roll={"kind": "save", "d20": 11, "total": 13, "against": 14},
)


def _d(q: int, decision: str, weapon: str | None = None) -> dict[str, Any]:
    return {"question": q, "decision": decision, "weapon": weapon, "basis": "seen"}


def test_take_decline_and_inapplicable_parse() -> None:
    got = parse_reaction_decisions(
        {"decisions": [_d(0, "take", "Greatsword"), _d(1, "decline")]},
        [PARRY, BURST],
    )
    assert got[0].decision == "take" and got[0].weapon == "Greatsword"
    assert got[1].decision == "decline" and got[1].weapon is None
    [only] = parse_reaction_decisions(
        {"decisions": [_d(0, "inapplicable")]}, [PARRY]
    ).values()
    assert only.decision == "inapplicable"


@pytest.mark.parametrize("weapons", [["Greatsword"], []])
@pytest.mark.parametrize("decision", ["take", "decline"])
def test_any_held_weapon_qualifies_the_list_is_a_hint(
    weapons: list[str], decision: str
) -> None:
    """SRD Parry: "while holding a weapon". A knight that dropped its sword
    and drew a dagger the story shows still parries; an empty list too."""
    asked = PARRY.model_copy(update={"weapons": weapons})
    [got] = parse_reaction_decisions(
        {"decisions": [_d(0, decision, "Dagger")]}, [asked]
    ).values()
    assert got.decision == decision and got.weapon == "Dagger"


def test_the_held_record_governs_when_given() -> None:
    record = PARRY.model_copy(update={"held": ["Dagger"]})
    assert parse_reaction_decisions({"decisions": [_d(0, "take", "dagger")]}, [record])
    for wrong in (_d(0, "take", "Greatsword"), _d(0, "inapplicable")):
        with pytest.raises(ValueError):
            parse_reaction_decisions({"decisions": [wrong]}, [record])
    empty = PARRY.model_copy(update={"held": []})
    assert parse_reaction_decisions({"decisions": [_d(0, "inapplicable")]}, [empty])
    with pytest.raises(ValueError):
        parse_reaction_decisions({"decisions": [_d(0, "take", "Dagger")]}, [empty])


@pytest.mark.parametrize(
    ("decisions", "asked"),
    [
        ([_d(0, "take")], [PARRY]),  # take with no weapon: never assumed
        ([_d(0, "decline")], [PARRY]),  # decline names the held weapon too
        ([_d(0, "take", "   ")], [PARRY]),  # blank is no weapon
        ([_d(0, "take", "x" * 81)], [PARRY]),  # bounded
        ([_d(0, "inapplicable", "Greatsword")], [PARRY]),
        ([_d(1, "inapplicable")], [BURST]),  # no held-weapon trigger
        ([_d(1, "take", "Greatsword")], [BURST]),
        ([], [PARRY]),  # unanswered
        ([_d(0, "take", "Greatsword"), _d(0, "decline")], [PARRY]),  # repeated
        ([_d(5, "decline")], [PARRY]),  # unasked
        ([{**_d(0, "decline"), "basis": ""}], [PARRY]),
        ([{**_d(0, "decline"), "amount": 9}], [PARRY]),  # no number from model
        ([_d(0, "maybe")], [PARRY]),
        ([{**_d(1, "decline"), "question": True}], [BURST]),  # bool is no number
    ],
)
def test_an_answer_code_cannot_take_fails(
    decisions: list[dict[str, Any]], asked: list[ReactionQuestion]
) -> None:
    with pytest.raises(ValueError):
        parse_reaction_decisions({"decisions": decisions}, asked)


def test_not_a_list_and_repeated_questions_fail() -> None:
    with pytest.raises(ValueError):
        parse_reaction_decisions({"decisions": None}, [PARRY])
    with pytest.raises(ValueError):
        parse_reaction_decisions({"decisions": []}, [PARRY, PARRY])


def test_the_block_carries_the_questions_and_the_tool_takes_no_number() -> None:
    block = reaction_question_block([PARRY, BURST])
    assert block.startswith("[Reaction decision]")
    asked = json.loads(block.splitlines()[1])
    assert asked == [q.model_dump(mode="json") for q in (PARRY, BURST)]
    assert "Do not ask the Sojourner" in block and "never assume" in block
    item = DECIDE_REACTION_TOOL_SPEC["input_schema"]["properties"]["decisions"]
    assert set(item["items"]["properties"]) == {
        "question",
        "decision",
        "weapon",
        "basis",
    }
    assert DECIDE_REACTION_TOOL_SPEC["name"] == DECIDE_REACTION_TOOL_NAME
    # The typed schema and the parser bound the weapon alike.
    weapon = item["items"]["properties"]["weapon"]["oneOf"][0]
    assert (weapon["minLength"], weapon["maxLength"]) == (1, 80)


def test_prompt_v52_keeps_the_v51_decision_contract() -> None:
    prompt = " ".join(load_adjudication_prompt().split())
    assert "*Version: v52 (CRD Issue 15d, #231 M1 Reaction resolution" in prompt
    assert "v51 (CRD Issue 15d, #231 M1 Reaction decisions" in prompt
    for text in (
        "### When a Reaction waits on you",
        "`decide_reaction`",
        "Never use `inapplicable` to decline, or because the weapon it holds"
        " is not listed.",
        "Never assume or invent a weapon from its stat block, its gear or the list",
        "a weapon in its hand that is not listed counts the same",
        "your answer must agree with it",
        "State no number or outcome, and do not ask the Sojourner.",
        "never reaches you",
    ):
        assert text in prompt, text
