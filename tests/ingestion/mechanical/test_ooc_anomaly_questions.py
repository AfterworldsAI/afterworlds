"""CRD Issue 15d, Owner decision on anomaly questions: an out-of-character
question about an unexpected Experience Point outcome is answered from what
code verified against the story's records.

Each question is an ordinary Turn through the production ``build_orchestrator``
wiring (``sequence_stack``), classified ``ooc`` by the scripted provider, so
it reaches ``_run_ooc`` and the RPG OOC handler as a player's would. What the
handler's Writer is given is read from its provider request.
"""

from __future__ import annotations

import json
import re
from typing import Any

import pytest

from afterworlds.api import fake_pipeline
from afterworlds.models.enums import DiceHandling
from afterworlds.pipeline.orchestrator.models import PipelineDisposition
from afterworlds.pipeline.rpg import ooc_outcomes
from tests.ingestion.mechanical.sequence_stack import Stack, Story_, stack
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
    hero,
    play,
    ref,
    written,
)

__all__ = ["g1_store", "gm", "play", "stack"]  # fixtures used by pytest

GM = list[Any]
BLOCK = re.compile(r"## Outcome Checks\n(?:Checked|The records)[^\n]*(?:\n- [^\n]*)*")


@pytest.fixture()
def ask(monkeypatch: pytest.MonkeyPatch) -> Any:
    """Send *text* as the Sojourner's OOC Turn; returns the result and the
    ``Outcome Checks`` block the OOC Writer was given (``None`` if absent)."""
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

    def _ask(stack_: Stack, story: Story_, text: str) -> tuple[Any, str | None]:
        REQUESTS.clear()
        asking.append(True)
        try:
            result = stack_.turn(story, text)
        finally:
            asking.clear()
        assert result.disposition is PipelineDisposition.OOC_HANDLED, result
        found = BLOCK.search(_request_text("writer"))
        return result, None if found is None else found.group(0).strip()

    return _ask


def test_a_share_with_hidden_helpers_is_intended_and_reveals_nothing(
    play: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch, ask: Any
) -> None:
    """Two Wolves (50 each) shared by the character, a Guard and a Mastiff:
    33 each. Asked why, with a right guess and a wrong one, the handler is
    told the same thing: intended, cause hidden. It never sees an id, a name,
    the helper count, the pool or the GameMaster's reason, and asking writes
    nothing."""
    story = play.story(DiceHandling.AI_ROLLS)
    grey = play.creature(story, hp=2, name="Grey")
    black = play.creature(story, hp=2, name="Black")
    guard = play.creature(story, template=GUARD, hp=11, name="Guard")
    mastiff = play.creature(story, template=MASTIFF, hp=5, name="Mastiff")
    fight(play, gm, monkeypatch, story, (grey, black), (guard, mastiff))
    gm.append(award(hero(story), ref(guard), ref(mastiff)))
    delivered(play, story, "We catch our breath.")
    before = written(play, story)

    _, right = ask(play, story, "[OOC] Did the guard and the dog take my XP?")
    _, wrong = ask(play, story, "[OOC] Why only 33 XP? Did a ghost steal it?")
    assert right == wrong
    assert right is not None
    assert "+33 (total 0 -> 33). Verdict: intended_hidden." in right
    assert "Sheet total: 33 XP, matching the recorded awards." in right
    for secret in (grey, black, guard, mastiff, story.sheet_id):
        assert str(secret) not in right
    for secret in ("Grey", "Black", "Guard", "Mastiff", "100", " 3 ", REASON):
        assert secret not in right
    assert written(play, story) == before
    # Only the fake Writer's prose is in history here. A real narrative Writer
    # is told the helper count at delivery (pipeline/rpg/service.py) and may
    # narrate it into the history this Writer reads: surfaced, not fixed here.
    assert "3 party members" not in _request_text("writer")


def test_a_share_the_character_alone_earned_is_public(
    play: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch, ask: Any
) -> None:
    """The character alone helped against one Wolf: all 50 are its own, and
    a later challenge award is the GameMaster's to size. Both are public."""
    story = play.story(DiceHandling.AI_ROLLS)
    wolf = play.creature(story, hp=2)
    fight(play, gm, monkeypatch, story, (wolf,))
    gm.append(award(hero(story)))
    delivered(play, story)
    gm.append(challenge(25))
    delivered(play, story)

    _, block = ask(play, story, "[OOC] Where did my XP come from?")
    assert block is not None
    assert (
        "+50 (total 0 -> 50). Verdict: public. Basis: the printed Experience "
        "Points of the creatures your character defeated in that fight, all "
        "of them yours." in block
    )
    assert "+25 (total 50 -> 75). Verdict: public." in block
    assert "Sheet total: 75 XP, matching the recorded awards." in block
    assert REASON not in block


def test_records_that_disagree_are_an_error_without_hidden_detail(
    play: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch, ask: Any
) -> None:
    """A settlement whose share no longer follows the pool, and a sheet total
    the ledger does not reach, are reported as errors, naming only the
    character's own numbers."""
    story = play.story(DiceHandling.AI_ROLLS)
    wolf = play.creature(story, hp=2)
    guard = play.creature(story, template=GUARD, hp=11, name="Guard")
    fight(play, gm, monkeypatch, story, (wolf,), (guard,))
    gm.append(award(hero(story), ref(guard)))
    delivered(play, story)
    with play.factory() as s:
        import sqlalchemy as sa

        s.execute(sa.text("UPDATE rpg_xp_settlements SET share = 30"))
        s.execute(
            sa.text(
                "UPDATE dnd5e_character_states SET document = json_set(document,"
                " '$.experience_points', 99) WHERE sheet_id = :s"
            ),
            {"s": str(story.sheet_id)},
        )
        s.commit()

    _, block = ask(play, story, "[OOC] My XP looks wrong.")
    assert block is not None
    assert (
        "+25 (total 0 -> 25). Verdict: error. Basis: this encounter reward's "
        "records disagree." in block
    )
    assert (
        "your sheet shows 99 XP, but the recorded awards do not add up to it. "
        "Verdict: error." in block
    )
    for secret in (str(guard), "Guard", "50", "30"):
        assert secret not in block


def test_without_a_record_the_answer_is_no_record(
    play: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch, ask: Any
) -> None:
    """No award yet, then a fight that ended with no reward recorded: each is
    ``no_record``, never intended."""
    story = play.story(DiceHandling.AI_ROLLS)
    _, block = ask(play, story, "[OOC] Why haven't I got any XP?")
    assert block is not None
    assert "No Experience Point award is recorded in this story." in block
    assert "intended" not in block

    wolf = play.creature(story, hp=2)
    fight(play, gm, monkeypatch, story, (wolf,))
    _, block = ask(play, story, "[OOC] I killed the wolf, where is my XP?")
    assert block is not None
    assert (
        "The most recently ended fight has no Experience Point reward "
        "recorded yet. Verdict: no_record." in block
    )
    assert "intended" not in block


def test_a_failed_check_still_answers_the_question(
    play: Stack, ask: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """If the records cannot be read, ordinary OOC still answers, told the
    outcome could not be checked."""

    def broken(*_: Any) -> str:
        raise RuntimeError("store unavailable")

    monkeypatch.setattr(ooc_outcomes, "xp_outcomes", broken)
    story = play.story(DiceHandling.AI_ROLLS)
    _, block = ask(play, story, "[OOC] How do saving throws work?")
    assert block == (
        "## Outcome Checks\nThe records could not be checked this turn. "
        "Verdict: no_record."
    )
