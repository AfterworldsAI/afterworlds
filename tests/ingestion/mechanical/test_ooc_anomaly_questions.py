"""CRD Issue 15d, Owner decision on anomaly questions: an out-of-character
question about one unexpected outcome is answered by code from the story's
records, through the actual OOC chat entry.

Each question is an ordinary Turn through the production ``build_orchestrator``
wiring (``sequence_stack``), classified ``ooc`` by the scripted provider, so
it reaches ``_run_ooc`` as a player's would. An anomaly question gets the
code-owned reply as its delivered OOC Turn, with no Writer call (no model with
the hidden Story Bible composes it) and the ordinary Safety passes; any other
OOC question reaches the RPG OOC Writer with no outcome status at all.

Whether an award's cause is explained, kept secret or left unexplained is
the GameMaster's ``knowledge`` judgment on the settlement, never whether a
token was seen at Initiative: ``encounters.mint`` stamps a combatant
``unseen`` from the map's hidden tokens, and here the map's answer
(``encounters._unseen``) is scripted so no map needs drawing, to show it
decides nothing. Everything after it, the settlement included, is
production code.
"""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID

import pytest
import sqlalchemy as sa

from afterworlds.api import fake_pipeline
from afterworlds.models.enums import DiceHandling
from afterworlds.pipeline.orchestrator.models import PipelineDisposition
from afterworlds.pipeline.rpg import encounters, ooc_outcomes
from tests.ingestion.mechanical.sequence_stack import (
    Stack,
    Story_,
    no_backend_dice,
    stack,
)
from tests.ingestion.mechanical.test_action_resolution_on_published_release import (
    begin,
    club_attack,
)
from tests.ingestion.mechanical.test_bounded_d20_on_published_release import (
    REQUESTS,
    _request_text,
    g1_store,
    gm,
)
from tests.ingestion.mechanical.test_creature_reward_on_published_release import (
    GUARD,
    MASTIFF,
    REASON,
    award,
    challenge,
    delivered,
    fight,
    helper,
    hero,
    killed,
    loaded,
    play,
    ref,
    settlements,
    written,
)

__all__ = ["g1_store", "gm", "play", "stack"]  # fixtures used by pytest

# The delivered texts of the fixed replies.
ERROR, HIDDEN, NO_AWARD, UNVERIFIED, WHICH_AWARD = (
    a.text
    for a in (
        ooc_outcomes.ERROR,
        ooc_outcomes.HIDDEN,
        ooc_outcomes.NO_AWARD,
        ooc_outcomes.UNVERIFIED,
        ooc_outcomes.WHICH_AWARD,
    )
)

GM = list[Any]
#: The GameMaster's private words, never in any reply or Writer request.
HELD = "held the ford"
SECRET = "the Guard's bowman never left the reeds"


@pytest.fixture()
def ask(monkeypatch: pytest.MonkeyPatch) -> Any:
    """Send *text* as the Sojourner's OOC Turn; returns what was delivered
    and the pass ids the Turn called."""
    asking: list[bool] = []
    real = fake_pipeline.fake_intent_model_caller

    def classify(prompt: str) -> str:
        if not asking:
            return real(prompt)
        return json.dumps(
            {
                "intent_type": "ooc",
                "confidence": 0.95,
                "ambiguous": False,
                "secondary_intent": None,
            }
        )

    monkeypatch.setattr(fake_pipeline, "fake_intent_model_caller", classify)

    def _ask(stack_: Stack, story: Story_, text: str) -> tuple[str, list[str]]:
        REQUESTS.clear()
        asking.append(True)
        try:
            result = stack_.turn(story, text)
        finally:
            asking.clear()
        assert result.disposition is PipelineDisposition.OOC_HANDLED, result
        (stored,) = stack_.rows(
            "SELECT assistant_output FROM turns WHERE turn_id = :t",
            t=str(result.turn_id),
        )[0]
        assert stored == result.delivered_output
        return result.delivered_output, [r.pass_id.value for r in REQUESTS]

    return _ask


def code_owned(passes: list[str]) -> None:
    """No Writer composed the reply."""
    assert "writer" not in passes


def knows(entry: dict[str, Any], known: bool = True, anchor: str = "") -> Any:
    """*entry* with the GameMaster's judgment of what the character knows."""
    return {
        **entry,
        "knowledge": {"known": known, "anchor": anchor or "it fought in plain view"},
    }


def disclosure(stack_: Stack) -> str | None:
    (settlement,) = settlements(stack_)
    return loaded(settlement.payload).get("disclosure")


def shared_fight(
    play: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch, unseen_guard: bool = False
) -> Any:
    """Two Wolves (50 each) beside a Guard and a Mastiff, the character
    clubbing both; the map hides the Guard at Initiative when
    *unseen_guard*."""
    story = play.story(DiceHandling.AI_ROLLS)
    grey = play.creature(story, hp=2, name="Grey")
    black = play.creature(story, hp=2, name="Black")
    guard = play.creature(story, template=GUARD, hp=11, name="Guard")
    mastiff = play.creature(story, template=MASTIFF, hp=5, name="Mastiff")
    with monkeypatch.context() as m:
        m.setattr(
            encounters,
            "_unseen",
            lambda selection, _tokens: tuple(
                r
                for r in selection.combatants
                if unseen_guard and r.subject_id == guard
            ),
        )
        fight(play, gm, monkeypatch, story, (grey, black), (guard, mastiff))
    return story, (grey, black, guard, mastiff)


def shared_award(
    story: Story_, ids: tuple[UUID, ...], guard: bool | None = True
) -> Any:
    """The GameMaster's claim: both Wolves killed, the character, Guard and
    Mastiff helping (100 among three: 33). Every other part is judged known;
    the Guard's part as *guard* says (``None``: no judgment)."""
    grey, black, guard_id, mastiff = ids
    held = helper(ref(guard_id), HELD)
    return award(
        [knows(killed(grey)), knows(killed(black))],
        [
            helper(hero(story), "clubbed both wolves"),
            held if guard is None else knows(held, guard, "" if guard else SECRET),
            knows(helper(ref(mastiff), "kept the wolves from flanking")),
        ],
    )


def private(story: Story_, ids: tuple[UUID, ...]) -> tuple[str, ...]:
    return (
        *(str(i) for i in (*ids, story.sheet_id)),
        "Guard",
        "Mastiff",
        HELD,
        SECRET,
        "slain in the fight",
        REASON,
        "party members",
        "disclosure",
    )


# --- Experience Points ------------------------------------------------------


def test_a_share_the_gamemaster_judges_secret_gets_one_reply_whatever_the_guess(
    play: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch, ask: Any
) -> None:
    """The GameMaster judges the Guard's part unknown to the character,
    though its token was seen at Initiative. The narration is told only the
    character's 33; a right guess and a wrong one, numbers included, get the
    same fixed reply, naming nothing and writing nothing."""
    story, ids = shared_fight(play, gm, monkeypatch)
    gm.append(shared_award(story, ids, guard=False))
    delivered(play, story, "We catch our breath.")
    assert disclosure(play) == "hidden"
    narration = _request_text("writer")
    assert "awards the character 33 Experience Points" in narration
    for leak in private(story, ids):
        assert leak not in narration, leak
    before = written(play, story)

    right, passes = ask(
        play, story, "[OOC] Why did I get only 33 XP? Did the guard and the dog help?"
    )
    wrong, _ = ask(play, story, "[OOC] Why only 33 XP? Did 3 ghosts steal it?")
    assert right == wrong == HIDDEN
    code_owned(passes)
    for leak in private(story, ids):
        assert leak not in right
    # An award it does not name never gets this one's verdict; a short
    # follow-up naming it from that exchange gets the same fixed reply.
    for unnamed in ("[OOC] Where is the rest of my XP?", "[OOC] Where is my XP?"):
        assert ask(play, story, unnamed)[0] == WHICH_AWARD
    follow_up, passes = ask(play, story, "[OOC] 33")
    assert follow_up == HIDDEN
    code_owned(passes)
    assert written(play, story) == before


def test_a_share_known_to_the_character_is_explained_though_unseen_at_initiative(
    play: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch, ask: Any
) -> None:
    """The Guard entered unseen, but the GameMaster judges every part known
    now: the reply explains the rule and what was checked (the printed
    amounts, the arithmetic, the sheet), names no one and no count, says it
    re-judges nothing, and is the same for any guess."""
    story, ids = shared_fight(play, gm, monkeypatch, unseen_guard=True)
    gm.append(shared_award(story, ids))
    delivered(play, story, "We catch our breath.")
    assert disclosure(play) == "known"

    right, passes = ask(
        play, story, "[OOC] Why did I get only 33 XP? Was someone helping the wolf?"
    )
    wrong, _ = ask(play, story, "[OOC] Why only 33 XP? Was it the innkeeper?")
    assert right == wrong
    assert right.startswith("Your 33 Experience Points are your share")
    assert "printed" in right and "rounded down" in right
    assert "doesn't re-judge" in right and "can't change the award" in right
    assert right != HIDDEN and "intended" not in right
    for leak in (" 3 ", "100", *private(story, ids)):
        assert leak not in right, leak
    code_owned(passes)


def test_a_share_with_no_judgment_is_unverified_never_secret(
    play: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch, ask: Any
) -> None:
    """The Guard entered unseen and the GameMaster said nothing of what the
    character knows of it: neither the token nor the silence makes it a
    secret. The amount is confirmed, the cause unverified, never intended."""
    story, ids = shared_fight(play, gm, monkeypatch, unseen_guard=True)
    gm.append(shared_award(story, ids, guard=None))
    delivered(play, story)
    assert disclosure(play) == "unknown"

    right, passes = ask(play, story, "[OOC] Why did I only get 33 XP? The guard?")
    wrong, _ = ask(play, story, "[OOC] Why did I only get 33 XP? A ghost?")
    assert right == wrong
    assert right.startswith("Your 33 Experience Points are recorded")
    assert "can't verify why" in right and "intended" not in right
    assert right != HIDDEN
    code_owned(passes)


def test_records_that_disagree_are_an_error_naming_nothing(
    play: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch, ask: Any
) -> None:
    """A settlement whose share no longer follows its pool is a platform
    error, whatever the question guesses."""
    story, ids = shared_fight(play, gm, monkeypatch)
    gm.append(shared_award(story, ids))
    delivered(play, story)
    with play.factory() as s:
        s.execute(sa.text("UPDATE rpg_xp_settlements SET share = 30"))
        s.commit()

    reply, passes = ask(play, story, "[OOC] My XP looks wrong, why only 33 XP?")
    assert reply == ERROR
    code_owned(passes)


def test_a_consistent_ledger_off_the_printed_amounts_is_an_error(
    play: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch, ask: Any
) -> None:
    """Every row and the private record agree with one another (60 and 40
    still pool 100, 33 each), but a Wolf prints 50 under the binding the
    settlement recorded: arithmetic that adds up is not a valid award."""
    story, ids = shared_fight(play, gm, monkeypatch)
    gm.append(shared_award(story, ids))
    delivered(play, story)
    first, second = sorted((str(ids[0]), str(ids[1])))
    with play.factory() as s:
        for i, (creature, xp) in enumerate(((first, 60), (second, 40))):
            s.execute(
                sa.text(
                    "UPDATE rpg_xp_settlement_creatures SET experience_points = :x"
                    " WHERE creature_id = :c"
                ),
                {"x": xp, "c": creature},
            )
            s.execute(
                sa.text(
                    "UPDATE rpg_xp_settlements SET payload = json_set(payload,"
                    f" '$.defeated[{i}].experience_points', :x)"
                ),
                {"x": xp},
            )
        s.commit()

    reply, passes = ask(play, story, "[OOC] Why did I get only 33 XP?")
    assert reply == ERROR
    code_owned(passes)


def test_awards_are_found_by_the_amount_named_or_said_to_be_missing(
    play: Stack, gm: GM, ask: Any
) -> None:
    """No award yet; then a challenge award, which is public; an amount that
    matches no award is unverified, never explained or called intended."""
    story = play.story(DiceHandling.AI_ROLLS)
    assert ask(play, story, "[OOC] Why haven't I got any XP?")[0] == NO_AWARD

    gm.append(challenge(25))
    delivered(play, story)
    reply, passes = ask(play, story, "Why did I get only 25 XP for that?")
    assert reply.startswith("Your 25 Experience Points were the GameMaster's")
    code_owned(passes)
    assert ask(play, story, "Why did I only get 40 XP?")[0] == UNVERIFIED


# --- rolls ------------------------------------------------------------------


def missed(stack_: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch) -> Story_:
    """The Sojourner rolls a 3 to hit a Wolf with a Club (1d20 + 1) and
    misses; the sequence is narrated."""
    no_backend_dice(monkeypatch)
    story = stack_.story(DiceHandling.PLAYER_ROLLS)
    wolf = stack_.creature(story)
    gm.append([begin(story), club_attack(stack_, story, wolf)])
    stack_.turn(story, "I swing at the wolf.")
    view = stack_.sequences.current(story.story_id)
    assert view is not None and view.pending_roll is not None
    stack_.roll(view.pending_roll, 3)
    assert stack_.resume(story).disposition is PipelineDisposition.DELIVERED
    return story


def test_why_did_my_roll_miss_is_checked_against_the_delivered_roll(
    stack: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch, ask: Any
) -> None:
    """The delivered roll's arithmetic is proved from the ledger and the
    reply says what that proves and what it cannot (the target's Armor
    Class is not public). A claim that it hit is not confirmed."""
    story = missed(stack, gm, monkeypatch)

    reply, passes = ask(stack, story, "[OOC] Why did my 3 miss? Was its AC 20?")
    assert reply.startswith("Your attack total of 4 failed against the target's")
    assert "isn't shown to players" in reply
    assert "doesn't re-judge" in reply and "can't change the outcome" in reply
    code_owned(passes)
    same, _ = ask(stack, story, "Why did my 3 miss? Was its AC 12?")
    assert same == reply
    assert ask(stack, story, "Why did my 3 hit?")[0] == UNVERIFIED


def test_the_code_owned_reply_still_passes_both_safety_passes(
    play: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch, ask: Any
) -> None:
    """Where the Safety policy requires them (this fake route may skip
    them), the preflight checks the question and the output audit checks
    the code-owned reply, as for any OOC Turn."""
    policy = play.orchestrator._safety_policy  # noqa: SLF001
    monkeypatch.setattr(policy, "should_run_input_preflight", lambda _ctx: True)
    monkeypatch.setattr(policy, "should_run_output_audit", lambda _ctx: True)
    story = play.story(DiceHandling.AI_ROLLS)
    gm.append(challenge(25))
    delivered(play, story)
    reply, passes = ask(play, story, "Why did I get only 25 XP?")
    assert reply.startswith("Your 25 Experience Points")
    assert "input_safety" in passes and "output_safety" in passes
    code_owned(passes)


# --- ordinary OOC and failures ----------------------------------------------


def test_a_follow_up_guess_reaches_the_writer_with_no_outcome_status(
    play: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch, ask: Any
) -> None:
    """After the fixed reply to a secret share, a follow-up guess with no
    question about the outcome, and a rules question, are ordinary OOC: the
    Writer answers them and is told no recipient, rationale, judgment or
    status, so it cannot confirm or deny the guess from the records."""
    story, ids = shared_fight(play, gm, monkeypatch)
    gm.append(shared_award(story, ids, guard=False))
    delivered(play, story)
    assert ask(play, story, "[OOC] Why only 33 XP?")[0] == HIDDEN

    for text in ("[OOC] Was it the guard?", "[OOC] How do saving throws work?"):
        reply, passes = ask(play, story, text)
        assert "writer" in passes and reply != HIDDEN
        told = _request_text("writer")
        for status in ("Outcome Checks", "Verdict", *private(story, ids)):
            assert status not in told, status


def test_an_ordinary_question_never_reads_the_records(
    play: Stack, ask: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A broken check does not touch an ordinary question (a raised check is
    a pipeline error: ``test_ooc_diagnostic_billing``)."""

    def broken(*_: Any) -> str:
        raise RuntimeError("store unavailable")

    monkeypatch.setattr(ooc_outcomes, "reply", broken)
    story = play.story(DiceHandling.AI_ROLLS)
    assert "writer" in ask(play, story, "[OOC] How does XP work?")[1]
