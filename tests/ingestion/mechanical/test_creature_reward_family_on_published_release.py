"""CRD Issue 15d (C16, #231): the reviewed creature-reward family beyond the
Wolf, on the production orchestrator and the published C19 release store
(which carries C16's XP facts unchanged)
(the stack, fixtures and helpers of
``test_creature_reward_on_published_release``), each through an ordinary
tracked encounter and its settlement.

A kill pays each Challenge Rating's printed value; a real kill of one member
of each held class that the damage path records dead is refused; and a
delivered settlement that reaches a level threshold survives a failed
delivery and a reload and leads to the ordinary advancement.
"""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID

import pytest

from afterworlds.api import rpg_sheet as seam
from afterworlds.api.dto import RpgSheetAdvanceRequest
from afterworlds.api.fake_pipeline import FakeProviderAdapter
from afterworlds.api.pipeline_wiring import build_orchestrator
from afterworlds.entitlement.enums import RuntimeAccessPath
from afterworlds.models.enums import DiceHandling
from afterworlds.persistence.database import create_engine, create_session_factory
from afterworlds.pipeline.orchestrator.models import PipelineDisposition
from afterworlds.pipeline.provider._models import ProviderCallRequest
from afterworlds.pipeline.rpg import disclosure
from afterworlds.pipeline.rpg.creature_rewards import REFUSAL
from tests.ingestion.mechanical.sequence_stack import (
    Stack,
    Story_,
    scripted_dice,
    wire,
)
from tests.ingestion.mechanical.test_action_resolution_on_published_release import (
    begin,
)
from tests.ingestion.mechanical.test_bounded_d20_on_published_release import (
    _request_text,
)
from tests.ingestion.mechanical.test_creature_reward_on_published_release import (
    GM,
    _log,
    award,
    awarded,
    challenge,
    fight,
    g1_store,
    gm,
    helper,
    hero,
    killed,
    paid,
    play,
    refused,
    sheet,
    stack,
    thrown_dagger,
)
from tests.services.dnd5e_state.test_sheet_revision import LEVEL_1, fighter

__all__ = ["_log", "g1_store", "gm", "play", "stack"]  # fixtures used by pytest


def dagger_kill(stack: Stack, gm: GM, story: Story_, creature: UUID) -> None:
    """On the character's turn, a shown thrown Dagger that drops *creature*
    (2 Hit Points) to 0 (the club misses the higher Armor Classes)."""
    gm.append([begin(story), thrown_dagger(stack, story, creature, "shown")])
    result = stack.turn(story, "I throw my dagger.")
    assert result.disposition is PipelineDisposition.DELIVERED, result
    assert stack.hp(creature)[1] == 0


def battle(
    stack: Stack, gm: GM, mp: pytest.MonkeyPatch, story: Story_, b: UUID
) -> None:
    fight(stack, gm, mp, story, (b,), kill=dagger_kill)


def solo(story: Story_, beast: UUID) -> dict[str, Any]:
    """The character's own reward for *beast*: it alone helped."""
    return award([killed(beast)], [helper(hero(story), "struck it down")])


@pytest.mark.parametrize(
    ("template", "xp"),
    [
        ("animals.rat", 10),  # CR 0 printing 10
        ("animals.giant_rat", 25),  # CR 1/8
        ("monsters.ogre.ogre", 450),  # CR 2
        ("animals.tyrannosaurus_rex", 3900),  # CR 8
    ],
)
def test_a_kill_pays_the_printed_value_at_each_challenge_rating(
    play: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch, template: str, xp: int
) -> None:
    story = play.story(DiceHandling.AI_ROLLS)
    beast = play.creature(story, template=template, hp=2, name="Beast")
    battle(play, gm, monkeypatch, story, beast)
    before = sheet(play, story)
    gm.append(solo(story, beast))
    assert play.turn(story).disposition is PipelineDisposition.DELIVERED
    assert sheet(play, story) == (before[0] + 1, before[1] + xp)
    [payload] = awarded(play, story)
    assert payload["amount"] == xp
    assert paid(play)[str(beast)][1]["template"] == template
    assert f"awards the character {xp} Experience Points" in _request_text("writer")


@pytest.mark.parametrize(
    "template",
    [
        "monsters.zombies.zombie",
        "monsters.lemure.lemure",
        "monsters.shield_guardian.shield_guardian",
        "monsters.mephits.dust_mephit",
        "monsters.invisible_stalker.invisible_stalker",
    ],
    ids=[
        "death_replaced",
        "revives",
        "unexecuted_hit_point_change",
        "on_death_effect",
        "unapplied_defense",
    ],
)
def test_a_held_template_kill_pays_nothing(
    play: Stack,
    gm: GM,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    template: str,
) -> None:
    """The engine records each of these dead by its generic monster death
    (for the Zombie, after a Critical Hit, which Undead Fortitude excludes),
    except the Mephit, held before any die, which lives (C24 holds damage
    that can kill a Death Burst holder). The Stalker's standing Invisible
    (``monsters-A-Z.md``:10103) was held as untyped sight until C29 typed the
    senses (#231 M2): the character, who can't see it, now throws at the
    computed Disadvantage and kills it. Its template stays unreviewed for the
    reward (``creature_rewards.REVIEWED_TEMPLATES``), so in every case the
    claim is refused and nothing is written."""
    story = play.story(DiceHandling.AI_ROLLS)
    beast = play.creature(story, template=template, hp=2, name="Beast")
    held = {
        # #231 M1 (AC6): the party isn't told the mephit's trait or template.
        "monsters.mephits.dust_mephit": disclosure.GENERIC,
    }
    if template == "monsters.invisible_stalker.invisible_stalker":

        def unseen_kill(stack: Stack, gm: GM, story: Story_, b: UUID) -> None:
            rolled = scripted_dice(
                monkeypatch,
                lambda e: (
                    (15, 15) if e.startswith("2d20") else (15,) if "d20" in e else (4,)
                ),
            )
            dagger_kill(stack, gm, story, b)
            assert any(e.startswith("2d20kl1") for e in rolled), rolled
            (throw,) = [
                m
                for r in stack.audit(story)
                if "play.combat/unseen_target"
                in (m := json.loads(r.modifiers_json)).get("disadvantage_sources", ())
            ]
            assert throw["sight"]["attacker"]["sees"] is False

        fight(play, gm, monkeypatch, story, (beast,), kill=unseen_kill)
        assert play.hp(beast)[1] == 0
    elif template == "monsters.zombies.zombie":

        def critical_kill(stack: Stack, gm: GM, story: Story_, b: UUID) -> None:
            scripted_dice(monkeypatch, lambda e: (20,) if "d20" in e else (4,))
            dagger_kill(stack, gm, story, b)

        fight(play, gm, monkeypatch, story, (beast,), kill=critical_kill)
        assert play.hp(beast)[1] == 0
    elif template in held:

        def held_throw(stack: Stack, gm: GM, story: Story_, b: UUID) -> None:
            before = stack.hp(b)
            thrown = scripted_dice(monkeypatch, lambda e: (15,) if "d20" in e else (4,))
            gm.append([begin(story), thrown_dagger(stack, story, b, "shown")])
            result = stack.turn(story, "I throw my dagger.")
            assert result.disposition is PipelineDisposition.PIPELINE_ERROR, result
            why = result.pipeline_error_summary or ""
            assert f"[unsupported_capability] {held[template]}" in why, result
            assert thrown == []
            assert stack.hp(b) == before
            # Nothing of the refused Turn committed: its turn still begins.
            gm.append([begin(story)])
            begun = stack.turn(story, "I hold my dagger.")
            assert begun.disposition is PipelineDisposition.DELIVERED, begun

        fight(play, gm, monkeypatch, story, (beast,), kill=held_throw)
        assert play.hp(beast)[1] == 2
    else:
        battle(play, gm, monkeypatch, story, beast)
        assert play.hp(beast)[1] == 0
    why = "a defeat is not proved (template not reviewed)"
    refused(play, gm, story, solo(story, beast), caplog, why)


def test_a_kill_that_reaches_a_level_survives_retry_and_reload_and_advances(
    play: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A Fighter 1 with 100 Experience Points kills a Death Dog (CR 1, 200).
    The settlement's delivery fails once and pays nothing; the retry pays 200
    once, reaching exactly 300. A fresh engine on the same store refuses a
    repeat claim and reads level 2 as reached, and the ordinary advancement
    seam gains Fighter 2."""
    story = play.story(DiceHandling.AI_ROLLS, character=fighter((LEVEL_1,), 11))
    dog = play.creature(
        story, template="monsters.death_dog.death_dog", hp=2, name="Dog"
    )
    gm.append(challenge(100))
    assert play.turn(story).disposition is PipelineDisposition.DELIVERED
    battle(play, gm, monkeypatch, story, dog)
    below = seam.read_sheet_view(play.factory, story.story_id)
    assert (below.experience_points, below.advancement_available) == (100, False)
    before = sheet(play, story)

    inner = FakeProviderAdapter.call
    failing = {"writer": True}

    def call(self: FakeProviderAdapter, request: ProviderCallRequest) -> Any:
        if request.pass_id.value == "writer" and failing["writer"]:
            failing["writer"] = False
            raise RuntimeError("the Writer failed")
        return inner(self, request)

    monkeypatch.setattr(FakeProviderAdapter, "call", call)
    gm.append(solo(story, dog))
    assert play.turn(story).disposition is not PipelineDisposition.DELIVERED
    assert (sheet(play, story), paid(play)) == (before, {})
    gm.append(solo(story, dog))
    assert play.turn(story).disposition is PipelineDisposition.DELIVERED
    assert sheet(play, story) == (before[0] + 1, 300)

    (db,) = [r.file for r in play.rows("PRAGMA database_list") if r.name == "main"]
    engine = create_engine(f"sqlite:///{db}")
    factory = create_session_factory(engine)
    fresh = build_orchestrator(factory)
    try:
        wire(fresh, factory)
        gm.append(solo(story, dog))
        again = fresh.orchestrate_turn(
            story.story_id,
            story.node_id,
            "Again.",
            play.sojourner_id,
            RuntimeAccessPath.HOSTED,
        )
        assert again.disposition is PipelineDisposition.PIPELINE_ERROR
        assert (again.pipeline_error_summary or "").endswith(REFUSAL)
        view = seam.read_sheet_view(factory, story.story_id)
        assert (view.level, view.experience_points, view.reached_level) == (1, 300, 2)
        assert view.advancement_available and view.next_level_at == 300
        done = seam.run_sheet_advance(
            factory,
            story.story_id,
            RpgSheetAdvanceRequest(
                expected_sheet_revision=view.sheet_revision,
                class_record_key="classes.fighter",
                method="fixed",
                confirm=True,
            ),
        )
    finally:
        fresh.close()
        engine.dispose()
    assert (done.level, done.experience_points) == (2, 300)
    kinds = [
        (p if isinstance(p, dict) else json.loads(p)).get("basis", kind)
        for kind, p in play.rows(
            "SELECT kind, payload FROM rpg_sheet_advancements WHERE story_id = :s"
            " ORDER BY sequence",
            s=str(story.story_id),
        )
    ]
    assert kinds == ["challenge", "creatures", "advanced"]
    assert len(paid(play)) == 1
