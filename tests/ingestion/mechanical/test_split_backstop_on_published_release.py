"""#231 M1: Split's resolution backstop on the production orchestrator and the
published release store (the rig of ``test_split_on_published_release``).

With the preflight's bound bypassed, a 12 of 12 jelly hit by a thrown Dagger
that Bloodies it refuses the Turn after the dice and before any write: its Hit
Points are unchanged and nothing is delivered. The controlled negative
(backstop disabled too) delivers the same hit and Bloodies it silently.
"""

from __future__ import annotations

from uuid import UUID

import pytest

from afterworlds.models.enums import DiceHandling
from afterworlds.pipeline.orchestrator.models import PipelineDisposition
from afterworlds.pipeline.rpg import disclosure, split
from tests.ingestion.mechanical.sequence_stack import Stack, Story_, scripted_dice
from tests.ingestion.mechanical.test_action_resolution_on_published_release import (
    begin,
)
from tests.ingestion.mechanical.test_creature_reward_on_published_release import (
    GM,
    _log,
    fight,
    g1_store,
    gm,
    play,
    stack,
    thrown_dagger,
)

__all__ = ["_log", "g1_store", "gm", "play", "stack"]  # fixtures used by pytest

JELLY = "monsters.ochre_jelly.ochre_jelly"


@pytest.fixture
def unbounded(monkeypatch: pytest.MonkeyPatch) -> None:
    """The preflight's bound bypassed: it never judges a hit able to Bloody."""
    monkeypatch.setattr(split, "_may_bloody", lambda *_: False)


def _throw(
    monkeypatch: pytest.MonkeyPatch, delivered: bool
) -> tuple[object, object, int]:
    """The hit's checker, and what it saw: (disposition, summary, HP before)."""
    seen: dict[str, object] = {}

    def throw(stack: Stack, gm: GM, story: Story_, b: UUID) -> None:
        seen["before"] = stack.hp(b)
        drawn = scripted_dice(monkeypatch, lambda e: (15,) if "d20" in e else (4,))
        gm.append([begin(story), thrown_dagger(stack, story, b, "shown")])
        result = stack.turn(story, "I throw my dagger.")
        seen["result"] = result
        if delivered:
            assert result.disposition is PipelineDisposition.DELIVERED, result
            return
        assert result.disposition is PipelineDisposition.PIPELINE_ERROR, result
        # Refused after the dice (the backstop), not before them (the
        # preflight, whose held Turn draws none).
        assert drawn, drawn
        assert stack.hp(b) == seen["before"]
        gm.append([begin(story)])
        assert (
            stack.turn(story, "I hold my dagger.").disposition
            is PipelineDisposition.DELIVERED
        )

    return throw, seen  # type: ignore[return-value]


def test_a_bloodying_hit_past_the_bound_refuses_and_changes_nothing(
    play: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch, unbounded: None
) -> None:
    story = play.story(DiceHandling.AI_ROLLS)
    jelly = play.creature(story, template=JELLY, hp=12, name="Jelly")
    throw, seen = _throw(monkeypatch, delivered=False)
    fight(play, gm, monkeypatch, story, (jelly,), kill=throw)
    result = seen["result"]  # type: ignore[index]
    why = result.pipeline_error_summary or ""
    # #231 M1 (AC6): neither the trait, its Reaction nor a Hit Point band.
    # The backstop's PreflightGapError carries no kind.
    assert why == f"adjudication pass failed: {disclosure.GENERIC}", why
    assert "Split" not in why and "Reaction" not in why
    assert "12" not in why
    assert play.hp(jelly)[1] == 12


def test_with_the_backstop_disabled_the_same_hit_bloodies_silently(
    play: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch, unbounded: None
) -> None:
    """Controlled negative: the wrong answer the backstop prevents."""
    monkeypatch.setattr(split, "after_damage", lambda *_: None)
    story = play.story(DiceHandling.AI_ROLLS)
    jelly = play.creature(story, template=JELLY, hp=12, name="Jelly")
    throw, _ = _throw(monkeypatch, delivered=True)
    fight(play, gm, monkeypatch, story, (jelly,), kill=throw)
    assert 0 < play.hp(jelly)[1] <= 6
