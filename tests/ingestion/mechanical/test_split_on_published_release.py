"""#231 M1: Split on the production orchestrator and the published release
store (the stack and helpers of ``test_creature_reward_on_published_release``).

A hit Split could answer refuses the Turn before any die and changes nothing;
a hit it cannot answer kills; neither defeat pays, the template staying held
(``unexecuted_hit_point_change``) until Split executes.
"""

from __future__ import annotations

from uuid import UUID

import pytest

from afterworlds.models.enums import DiceHandling
from afterworlds.pipeline.orchestrator.models import PipelineDisposition
from afterworlds.pipeline.rpg import disclosure
from tests.ingestion.mechanical.sequence_stack import Stack, Story_, scripted_dice
from tests.ingestion.mechanical.test_action_resolution_on_published_release import (
    begin,
)
from tests.ingestion.mechanical.test_creature_reward_family_on_published_release import (  # noqa: E501
    battle,
    solo,
)
from tests.ingestion.mechanical.test_creature_reward_on_published_release import (
    GM,
    _log,
    fight,
    g1_store,
    gm,
    play,
    refused,
    stack,
    thrown_dagger,
)

__all__ = ["_log", "g1_store", "gm", "play", "stack"]  # fixtures used by pytest

JELLY = "monsters.ochre_jelly.ochre_jelly"
NOT_PAID = "a defeat is not proved (template not reviewed)"


def test_a_held_hit_on_a_jelly_changes_nothing_and_pays_nothing(
    play: Stack,
    gm: GM,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """12 Hit Points of 12: the thrown Dagger can deal at least 8 (both d4
    faces of a Critical Hit), leaving 4, at most half: it could Bloody the
    jelly, so the Turn refuses before any die."""
    story = play.story(DiceHandling.AI_ROLLS)
    jelly = play.creature(story, template=JELLY, hp=12, name="Jelly")

    def held_throw(stack: Stack, gm: GM, story: Story_, b: UUID) -> None:
        before = stack.hp(b)
        thrown = scripted_dice(monkeypatch, lambda e: (15,) if "d20" in e else (4,))
        gm.append([begin(story), thrown_dagger(stack, story, b, "shown")])
        result = stack.turn(story, "I throw my dagger.")
        assert result.disposition is PipelineDisposition.PIPELINE_ERROR, result
        why = result.pipeline_error_summary or ""
        # #231 M1 (AC6): the party reads neither the trait nor its Reaction.
        assert f"[unsupported_capability] {disclosure.GENERIC}" in why, why
        assert "Split" not in why and "Reaction" not in why
        assert "12" not in why
        assert thrown == []
        assert stack.hp(b) == before
        gm.append([begin(story)])
        begun = stack.turn(story, "I hold my dagger.")
        assert begun.disposition is PipelineDisposition.DELIVERED, begun

    fight(play, gm, monkeypatch, story, (jelly,), kill=held_throw)
    assert play.hp(jelly)[1] == 12
    refused(play, gm, story, solo(story, jelly), caplog, NOT_PAID)


def test_a_bounded_hit_on_a_healthy_jelly_is_delivered(
    play: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch
) -> None:
    """40 Hit Points: the Dagger's bound can't reach half (20), so the Turn
    delivers its damage, with no death and no refusal."""
    story = play.story(DiceHandling.AI_ROLLS)
    jelly = play.creature(story, template=JELLY, hp=40, name="Jelly")

    def throw(stack: Stack, gm: GM, story: Story_, b: UUID) -> None:
        scripted_dice(monkeypatch, lambda e: (15,) if "d20" in e else (4,))
        gm.append([begin(story), thrown_dagger(stack, story, b, "shown")])
        result = stack.turn(story, "I throw my dagger.")
        assert result.disposition is PipelineDisposition.DELIVERED, result

    fight(play, gm, monkeypatch, story, (jelly,), kill=throw)
    assert 20 < play.hp(jelly)[1] < 40


def test_a_jelly_below_ten_hit_points_dies_and_pays_nothing(
    play: Stack,
    gm: GM,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """2 Hit Points: Split cannot answer, the Dagger kills it, and the kill
    stays unpaid on the held template."""
    story = play.story(DiceHandling.AI_ROLLS)
    jelly = play.creature(story, template=JELLY, hp=2, name="Jelly")
    battle(play, gm, monkeypatch, story, jelly)
    assert play.hp(jelly)[1] == 0
    refused(play, gm, story, solo(story, jelly), caplog, NOT_PAID)
