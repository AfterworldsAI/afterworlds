"""The anomaly-question resolver (CRD Issue 15d): its reading of ordinary
wording, and the roll replies over records production derives (the roll
evidence reader's own ``_write``). The production chat entry is covered in
``tests/ingestion/mechanical/test_ooc_anomaly_questions.py``."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session

from afterworlds.models.enums import OocVerdict, ResolvedStepKind, RollPurpose
from afterworlds.models.rpg import ExperienceAwardProposal
from afterworlds.pipeline.rpg import encounter_rewards, ooc_outcomes
from afterworlds.pipeline.rpg.ooc_outcomes import (
    CLARIFY,
    ERROR,
    HIDDEN,
    UNVERIFIED,
    Question,
    anomaly,
    reply,
)
from tests.pipeline.rpg.test_roll_evidence import (
    _decide,
    _mod,
    _Story,
    _write,
    session,
)

__all__ = ["session"]  # fixture used by pytest


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Why did I get only 25 XP? Was someone helping the wolf?", Question("xp", 25)),
        ("[OOC] Why only 33 XP? Did 3 ghosts steal it?", Question("xp", 33)),
        ("I killed the wolf, where is my XP?", Question("xp", None)),
        ("Why only 25 XP the last time?", Question("xp", 25, when="latest")),
        ("Why only 25 XP the first time?", Question("xp", 25, when="first")),
        ("Why did my 17 miss?", Question("roll", 17, "failure")),
        ("why did I fail that save", Question("roll", None, "failure")),
        ("How come my 12 hit when it missed before?", Question("roll", 12, "success")),
        ("How do saving throws work?", None),
        ("How does XP work?", None),
        ("Can I only attack once? What if I hit?", None),
        ("Why do attacks miss in fog?", None),
    ],
)
def test_ordinary_wording_names_one_public_outcome(
    text: str, expected: Question | None
) -> None:
    assert anomaly(text) == expected


@pytest.mark.parametrize(
    ("share", "agrees", "expected"),
    [
        (0, True, "Your character's share"),
        (16, True, ERROR.text),
        (16, None, ERROR.text),  # an unreadable printed amount excuses nothing
    ],
)
def test_a_share_named_for_the_character_but_never_credited_is_an_error(
    monkeypatch: pytest.MonkeyPatch, share: int, agrees: bool | None, expected: str
) -> None:
    """A share rounded to nothing is explained; a positive one the
    character was named for and never awarded contradicts its ledger."""
    mine = SimpleNamespace(sheet_id="sheet", event_id=None)
    monkeypatch.setattr(ooc_outcomes, "_settlement_agrees", lambda *_: (agrees, [mine]))
    settled = SimpleNamespace(share=share, payload={"disclosure": "known"})
    found = ooc_outcomes._unpaid(None, settled, "sheet")  # type: ignore[arg-type]
    assert found.text.startswith(expected)


def test_a_hidden_modifier_gets_the_fixed_reply_for_any_guess(
    session: Session,
) -> None:
    """The player saw 16 + 2 = 18 against DC 15 and failed: a hidden -5
    decided it. Named by its die or by the total they saw, guess or no
    guess, the reply is the same fixed text."""
    story = _Story()
    _write(
        session,
        story,
        kind=ResolvedStepKind.PLAYER_ROLL,
        values=(16,),
        mods=(_mod(2), _mod(-5, hidden=True)),
        dc=15,
    )
    for text in (
        "Why did my 18 fail? Was the ground cursed?",
        "Why did my 18 fail? Was it bad luck?",
        "Why did my 16 fail?",
    ):
        question = anomaly(text)
        assert question is not None
        assert reply(session, story.story_id, question) == HIDDEN


def test_public_rolls_answer_one_and_ask_which_when_several_fit(
    session: Session,
) -> None:
    story = _Story()
    _write(session, story, kind=ResolvedStepKind.PLAYER_ROLL, values=(9,), dc=15)
    _write(session, story, kind=ResolvedStepKind.PLAYER_ROLL, values=(9,), dc=5)
    one = reply(session, story.story_id, Question("roll", 9, "failure"))
    assert one.text.startswith("Your total of 9 against DC 15 failed.")
    assert one.verdict is OocVerdict.PUBLIC
    assert reply(session, story.story_id, Question("roll", 9)) == CLARIFY
    assert reply(session, story.story_id, Question("roll", 4)) == UNVERIFIED


def test_a_roll_whose_records_disagree_is_an_error(session: Session) -> None:
    """The ledger's total is not what the dice and modifiers make."""
    story = _Story()
    _write(session, story, kind=ResolvedStepKind.PLAYER_ROLL, total_delta=3)
    assert reply(session, story.story_id, Question("roll", 12)) == ERROR


def test_the_sojourners_own_reaction_is_explained_as_the_final_result(
    session: Session,
) -> None:
    """12 + 2 = 14 fails DC 15 on the die; the +2 their familiar's Burst of
    Ingenuity added (their choice) made 16, a success. Named by the die, the
    total before or after it, the reply is the final result; asked as a
    failure, it is never the die's "failed"."""
    story = _Story()
    _write(session, story, kind=ResolvedStepKind.PLAYER_ROLL, mods=(_mod(2),))
    _decide(session, story, chooser="sojourner")
    for number in (12, 14, 16):
        found = reply(session, story.story_id, Question("roll", number, "success"))
        assert found.verdict is OocVerdict.PUBLIC
        assert found.text.startswith(
            "Your total of 14 with the 2 the Reaction you chose to use added "
            "makes 16, which against DC 15 succeeded."
        )
    assert reply(session, story.story_id, Question("roll", 14, "failure")) == (
        UNVERIFIED
    )


def test_a_gamemasters_reaction_gets_the_fixed_reply_and_never_the_die(
    session: Session,
) -> None:
    """The GameMaster's sphinx made the Sojourner's 14 a success: the same
    fixed intended reply, naming no holder, amount or target; asked as the
    die's failure, nothing is claimed, and valid play is never an error."""
    story = _Story()
    _write(session, story, kind=ResolvedStepKind.PLAYER_ROLL, mods=(_mod(2),))
    _decide(session, story)
    for text in ("Why did my 14 succeed?", "How come my 12 hit?"):
        question = anomaly(text)
        assert question is not None
        assert reply(session, story.story_id, question) == HIDDEN
    assert reply(session, story.story_id, Question("roll", 14, "failure")) == (
        UNVERIFIED
    )
    assert reply(session, story.story_id, Question("roll", 16)) == UNVERIFIED


def test_the_familiars_take_beside_a_gamemasters_is_hidden_never_counted(
    session: Session,
) -> None:
    """The GameMaster's sphinx and the Sojourner's familiar each added 2 to
    12 + 2 = 14 (final 18). Named by the die, the 14 or the 16 the Sojourner
    saw after their own take, the reply is the fixed intended one; the final
    18 is never confirmed."""
    story = _Story()
    _write(session, story, kind=ResolvedStepKind.PLAYER_ROLL, mods=(_mod(2),))
    _decide(
        session, story, chooser="sojourner", total=18, earlier=(("gamemaster", "take"),)
    )
    for number in (12, 14, 16):
        found = reply(session, story.story_id, Question("roll", number, "success"))
        assert found == HIDDEN, number
    assert reply(session, story.story_id, Question("roll", 18)) == UNVERIFIED


def test_a_parried_hit_is_never_called_a_hit(session: Session) -> None:
    story = _Story()
    _write(
        session,
        story,
        kind=ResolvedStepKind.PLAYER_ROLL,
        mods=(_mod(2),),
        dc=13,
        purpose=RollPurpose.ATTACK,
    )
    _decide(session, story, kind="ac_bonus", total=14, outcome="failure")
    assert reply(session, story.story_id, Question("roll", 14, "failure")) == HIDDEN
    assert reply(session, story.story_id, Question("roll", 14, "success")) == (
        UNVERIFIED
    )


def test_a_take_its_record_cannot_prove_is_unverified_never_an_error(
    session: Session,
) -> None:
    story = _Story()
    _write(session, story, kind=ResolvedStepKind.PLAYER_ROLL, mods=(_mod(2),))
    _decide(session, story, chooser="sojourner", carry=False)
    for outcome in ("success", "failure"):
        found = reply(session, story.story_id, Question("roll", 14, outcome))
        assert found == UNVERIFIED


def test_a_declined_reaction_leaves_the_roll_explained(session: Session) -> None:
    story = _Story()
    _write(session, story, kind=ResolvedStepKind.PLAYER_ROLL, mods=(_mod(2),))
    _decide(session, story, "decline", total=14, outcome="failure")
    found = reply(session, story.story_id, Question("roll", 14, "failure"))
    assert found.verdict is OocVerdict.PUBLIC
    assert found.text.startswith("Your total of 14 against DC 15 failed.")


def test_an_unproven_roll_is_unverified_never_intended(session: Session) -> None:
    story = _Story()
    _write(session, story, kind=ResolvedStepKind.PLAYER_ROLL, write_event=False)
    assert reply(session, story.story_id, Question("roll", 12)) == UNVERIFIED


@pytest.mark.parametrize(
    ("guard", "wolf", "expected"),
    [
        (True, True, "known"),
        (False, True, "hidden"),
        (True, False, "hidden"),
        (None, True, "unknown"),
        (True, None, "unknown"),
        (None, False, "hidden"),
    ],
)
def test_disclosure_is_the_gamemasters_judgment_never_a_default(
    guard: bool | None, wolf: bool | None, expected: str
) -> None:
    """Known only when every defeat and every other helper is judged known;
    secret only when one is judged unknown; otherwise unknown. The
    character's own help needs no judgment."""

    def judged(entry: dict[str, Any], known: bool | None) -> dict[str, Any]:
        if known is None:
            return entry
        return {**entry, "knowledge": {"known": known, "anchor": "in the story"}}

    hero = uuid4()
    claim = ExperienceAwardProposal.model_validate(
        {
            "basis": "creatures",
            "reason": "the wolves are dead",
            "defeated": [
                judged(
                    {
                        "kind": "creature",
                        "subject_id": str(uuid4()),
                        "outcome": "killed",
                        "rationale": "slain",
                    },
                    wolf,
                )
            ],
            "helpers": [
                {"kind": "character", "subject_id": str(hero), "contribution": "x"},
                judged(
                    {
                        "kind": "creature",
                        "subject_id": str(uuid4()),
                        "contribution": "y",
                    },
                    guard,
                ),
            ],
        }
    )
    assert encounter_rewards.disclosure(claim, hero) == expected


def test_a_companion_helpers_part_needs_the_gamemasters_judgment() -> None:
    """#231 M2 (A-29): only the hero's own help is exempt; a classed
    companion's part is judged like any other helper's."""
    hero, companion = uuid4(), uuid4()
    known = {"known": True, "anchor": "in the story"}
    claim = ExperienceAwardProposal.model_validate(
        {
            "basis": "creatures",
            "reason": "the wolf is dead",
            "defeated": [
                {
                    "kind": "creature",
                    "subject_id": str(uuid4()),
                    "outcome": "killed",
                    "rationale": "slain",
                    "knowledge": known,
                }
            ],
            "helpers": [
                {"kind": "character", "subject_id": str(hero), "contribution": "x"},
                {
                    "kind": "character",
                    "subject_id": str(companion),
                    "contribution": "y",
                },
            ],
        }
    )
    assert encounter_rewards.disclosure(claim, hero) == "unknown"
    assert encounter_rewards.disclosure(claim, companion) == "unknown"
    judged = claim.model_copy(
        update={
            "helpers": [
                claim.helpers[0],
                claim.helpers[1].model_copy(
                    update={"knowledge": claim.defeated[0].knowledge}
                ),
            ]
        }
    )
    assert encounter_rewards.disclosure(judged, hero) == "known"
