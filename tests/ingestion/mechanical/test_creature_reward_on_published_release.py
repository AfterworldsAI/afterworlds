"""CRD Issue 15d (C16, #231): a creature's printed Experience Points, paid for
a defeat a delivered record proves, once.

``sequence_stack``: a private copy of the published C16 release store and the
production ``build_orchestrator`` wiring (the reward reader included), with
the fake provider; only the GameMaster's proposals and, where stated, the
backend dice are scripted. The Wolf prints 50 XP and no in-lair value.

Each refusal is the one fixed public text; which rail refused is read from
the operator's log line (which names no creature) so a test cannot pass on
the wrong rail.
"""

from __future__ import annotations

import json
import logging
from typing import Any
from uuid import UUID, uuid4

import pytest

from afterworlds.api.fake_pipeline import FakeProviderAdapter
from afterworlds.api.pipeline_wiring import build_orchestrator
from afterworlds.entitlement.enums import RuntimeAccessPath
from afterworlds.models.enums import DiceHandling, RpgInteractionPhase
from afterworlds.models.rpg import MechanicalDecisionSubmission
from afterworlds.persistence.database import create_engine, create_session_factory
from afterworlds.pipeline.orchestrator.models import PipelineDisposition
from afterworlds.pipeline.provider._models import ProviderCallRequest
from afterworlds.pipeline.rpg import creature_rewards
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal
from afterworlds.pipeline.rpg.creature_rewards import REFUSAL, creature_reward
from afterworlds.services import rpg_sheet
from afterworlds.services.dnd5e_state import service
from afterworlds.services.dnd5e_state.errors import StaleRevisionError
from tests.ingestion.mechanical.sequence_stack import (
    NOW,
    Stack,
    Story_,
    no_backend_dice,
    scripted_dice,
    stack,
    wire,
)
from tests.ingestion.mechanical.test_action_resolution_on_published_release import (
    begin,
    club_attack,
)
from tests.ingestion.mechanical.test_bounded_d20_on_published_release import (
    _request_text,
    g1_store,
    gm,
)

__all__ = ["g1_store", "gm", "stack"]  # fixtures used by pytest

GM = list[Any]
REASON = "The wolf that stalked the ford lies dead"
LOG = "afterworlds.pipeline.rpg.creature_rewards"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def award(creature: UUID) -> dict[str, Any]:
    return {
        "rolls": [],
        "experience_award": {
            "basis": "creatures",
            "creature": {"kind": "creature", "subject_id": str(creature)},
            "reason": REASON,
        },
    }


def challenge(amount: int) -> dict[str, Any]:
    return {
        "rolls": [],
        "experience_award": {"basis": "challenge", "amount": amount, "reason": REASON},
    }


def end(story: Story_) -> dict[str, Any]:
    return {**begin(story), "operation": "end_turn"}


def sheet(stack: Stack, story: Story_) -> tuple[int, int]:
    with stack.factory() as s:
        found = service.read_character(s, story.sheet_id)
        return found.revision, found.state.experience_points or 0


def rewards(stack: Stack) -> list[Any]:
    return stack.rows(
        "SELECT creature_id, experience_points, turn_id, evidence"
        " FROM rpg_creature_rewards ORDER BY recorded_at"
    )


def awarded(stack: Stack, story: Story_) -> list[dict[str, Any]]:
    return [
        p if isinstance(p, dict) else json.loads(p)
        for (p,) in stack.rows(
            "SELECT payload FROM rpg_sheet_advancements WHERE story_id = :s"
            " AND kind = 'awarded' ORDER BY sequence",
            s=str(story.story_id),
        )
    ]


def melee_kill(
    stack: Stack, gm: GM, story: Story_, wolf: UUID, *, first: bool, choice: str
) -> None:
    """The character's Club on a 2-HP wolf (backend dice: 15 to hit, 4
    damage), which pauses for the knockout decision; *choice* answers it and
    the sequence is narrated."""
    opening = [begin(story)] if first else [end(story), begin(story)]
    gm.append([*opening, club_attack(stack, story, wolf)])
    announce = stack.turn(story, "I club the wolf.")
    assert announce.disposition is PipelineDisposition.DELIVERED, announce
    decide(stack, story, choice)
    # The story's ready sequence (``Stack.resume`` reads its only one).
    ((ready,),) = stack.rows(
        "SELECT sequence_id FROM action_resolution_sequences WHERE story_id = :s"
        " AND status = 'ready_for_narration'",
        s=str(story.story_id),
    )
    result = stack.orchestrator.orchestrate_rpg_resume(
        story.story_id,
        story.node_id,
        UUID(ready),
        access_path=RuntimeAccessPath.HOSTED,
        sojourner_id=stack.sojourner_id,
    )
    assert result.disposition is PipelineDisposition.DELIVERED, result


def decide(stack: Stack, story: Story_, choice: str) -> None:
    view = stack.sequences.current(story.story_id)
    assert view is not None and view.pending_decision is not None
    ready = stack.sequences.submit_decision(
        MechanicalDecisionSubmission(
            decision_request_id=view.pending_decision.decision_request_id,
            expected_decision_revision=view.pending_decision.decision_revision,
            option_id=choice,
        )
    )
    assert ready.interaction_phase is RpgInteractionPhase.READY_FOR_NARRATION


@pytest.fixture()
def play(stack: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch) -> Stack:
    """The stack with the scripted GameMaster and backend dice: every d20 is
    15, every other die 4."""
    del gm  # scripted per test
    scripted_dice(monkeypatch, lambda e: (15,) if "d20" in e else (4,))
    return stack


def reader(stack: Stack, story: Story_, creature: UUID) -> Any:
    with stack.factory() as s:
        return creature_reward(s, story.story_id, story.sheet_id, creature, now=NOW)


def refused(
    stack: Stack,
    gm: GM,
    story: Story_,
    creature: UUID,
    caplog: pytest.LogCaptureFixture,
    why: str,
) -> None:
    """A claim on *creature* fails its Turn in the fixed text, for *why*, and
    writes nothing."""
    before, paid = sheet(stack, story), rewards(stack)
    caplog.clear()
    gm.append(award(creature))
    result = stack.turn(story, "The beast is dealt with.")
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    assert (result.pipeline_error_summary or "").endswith(
        f"[unsupported_capability] {REFUSAL}"
    )
    assert str(creature) not in (result.pipeline_error_summary or "")
    assert [r.getMessage() for r in caplog.records if r.name == LOG] == [
        f"creature reward refused: {why}"
    ]
    assert (sheet(stack, story), rewards(stack)) == (before, paid)


@pytest.fixture(autouse=True)
def _log(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger=LOG)


# ---------------------------------------------------------------------------
# The ordinary product path: a kill, then the award, once
# ---------------------------------------------------------------------------


def test_a_killed_wolf_pays_its_printed_50_once_and_survives_reload(
    play: Stack, gm: GM, caplog: pytest.LogCaptureFixture
) -> None:
    """``ai_rolls``: the Club hit that would drop the wolf asks the knockout
    decision; declining it kills the wolf, its record completing on the
    decision event. Before the narration that record is provisional and pays
    nothing; after it, the GameMaster's award pays 50, the Writer is told
    the amount, and the defeat is consumed with the award event. A second
    claim, a fresh orchestrator on the same store, and a challenge award
    afterwards each leave that one payment as it is."""
    story = play.story(DiceHandling.AI_ROLLS)
    wolf = play.creature(story, hp=2)
    gm.append([begin(story), club_attack(play, story, wolf)])
    assert play.turn(story, "I club the wolf.").disposition is (
        PipelineDisposition.DELIVERED
    )
    decide(play, story, "no_knock_out")
    # Ready for narration: the wolf's death is provisional, not evidence.
    with pytest.raises(AdjudicationRefusal):
        reader(play, story, wolf)
    assert play.resume(story).disposition is PipelineDisposition.DELIVERED
    assert play.hp(wolf)[1] == 0

    start = sheet(play, story)
    gm.append(award(wolf))
    result = play.turn(story, "I stand over the wolf.")
    assert result.disposition is PipelineDisposition.DELIVERED, result
    assert sheet(play, story) == (start[0] + 1, start[1] + 50)
    assert "awards the character 50 Experience Points" in _request_text("writer")
    assert str(wolf) not in _request_text("writer")  # the Writer sees no id
    [payload] = awarded(play, story)
    assert (payload["basis"], payload["amount"], payload["creature_id"]) == (
        "creatures",
        50,
        str(wolf),
    )
    assert (payload["template"], payload["amount_from"]) == (
        "animals.wolf",
        "stat_block",
    )
    [(creature, xp, turn, evidence)] = rewards(play)
    evidence = evidence if isinstance(evidence, dict) else json.loads(evidence)
    assert (creature, xp, turn) == (str(wolf), 50, str(result.turn_id))
    assert evidence["source"] == "action_resolution_events"
    (kind,) = play.rows(
        "SELECT kind FROM action_resolution_events WHERE event_id = :e",
        e=evidence["event_id"],
    )[0]
    assert kind == "mechanical_decision"  # the record completed on the decision

    refused(play, gm, story, wolf, caplog, "already paid")

    # Reload: a new engine and orchestrator on the same store read the paid
    # total and the consumed defeat; the claim is refused there too.
    (db,) = [r.file for r in play.rows("PRAGMA database_list") if r.name == "main"]
    engine = create_engine(f"sqlite:///{db}")
    factory = create_session_factory(engine)
    fresh = build_orchestrator(factory)
    try:
        wire(fresh, factory)
        with factory() as s:
            found = service.read_character(s, story.sheet_id)
            assert found.state.experience_points == start[1] + 50
        gm.append(award(wolf))
        again = fresh.orchestrate_turn(
            story.story_id,
            story.node_id,
            "Again.",
            play.sojourner_id,
            RuntimeAccessPath.HOSTED,
        )
        assert again.disposition is PipelineDisposition.PIPELINE_ERROR
        assert (again.pipeline_error_summary or "").endswith(REFUSAL)
    finally:
        fresh.close()
        engine.dispose()
    assert sheet(play, story) == (start[0] + 1, start[1] + 50)

    # A challenge award stays the GameMaster's own: it pays, consumes nothing.
    gm.append(challenge(25))
    assert play.turn(story).disposition is PipelineDisposition.DELIVERED
    assert sheet(play, story)[1] == start[1] + 75
    assert len(rewards(play)) == 1


def test_two_wolves_are_two_defeats_each_paid_once(
    play: Stack, gm: GM, caplog: pytest.LogCaptureFixture
) -> None:
    story = play.story(DiceHandling.AI_ROLLS)
    first = play.creature(story, hp=2, name="Grey")
    second = play.creature(story, hp=2, name="Black")
    start = sheet(play, story)[1]
    melee_kill(play, gm, story, first, first=True, choice="no_knock_out")
    # The first wolf's death pays nothing for the second, still alive.
    refused(play, gm, story, second, caplog, "not dead")
    melee_kill(play, gm, story, second, first=False, choice="no_knock_out")
    for wolf in (second, first):
        gm.append(award(wolf))
        assert play.turn(story).disposition is PipelineDisposition.DELIVERED
    assert sheet(play, story)[1] == start + 100
    assert sorted(r.creature_id for r in rewards(play)) == sorted(
        [str(first), str(second)]
    )
    refused(play, gm, story, first, caplog, "already paid")


def test_a_failed_delivery_rolls_back_the_award_and_the_retry_pays_once(
    play: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch
) -> None:
    story = play.story(DiceHandling.AI_ROLLS)
    wolf = play.creature(story, hp=2)
    melee_kill(play, gm, story, wolf, first=True, choice="no_knock_out")
    start = sheet(play, story)
    inner = FakeProviderAdapter.call
    failing = {"writer": True}

    def call(self: FakeProviderAdapter, request: ProviderCallRequest) -> Any:
        if request.pass_id.value == "writer" and failing["writer"]:
            failing["writer"] = False
            raise RuntimeError("the Writer failed")
        return inner(self, request)

    monkeypatch.setattr(FakeProviderAdapter, "call", call)
    gm.append(award(wolf))
    assert play.turn(story).disposition is not PipelineDisposition.DELIVERED
    assert (sheet(play, story), rewards(play), awarded(play, story)) == (
        start,
        [],
        [],
    )
    gm.append(award(wolf))
    assert play.turn(story).disposition is PipelineDisposition.DELIVERED
    assert sheet(play, story) == (start[0] + 1, start[1] + 50)
    assert len(rewards(play)) == len(awarded(play, story)) == 1


# ---------------------------------------------------------------------------
# The player's own dice and decision
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(("choice", "paid"), [("no_knock_out", 50), ("knock_out", 0)])
def test_a_player_rolled_kill_pays_through_its_decision(
    stack: Stack,
    gm: GM,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    choice: str,
    paid: int,
) -> None:
    """``player_rolls``: the Sojourner rolls 15 to hit and 4 damage on a
    2-HP wolf and answers the knockout decision. Killing it pays 50 once the
    sequence is narrated (never before); knocking it out is a nonfatal
    neutralization, held, and pays nothing."""
    no_backend_dice(monkeypatch)
    story = stack.story(DiceHandling.PLAYER_ROLLS)
    wolf = stack.creature(story, hp=2)
    gm.append([begin(story), club_attack(stack, story, wolf)])
    stack.turn(story, "I club the wolf.")
    view = stack.sequences.current(story.story_id)
    assert view is not None and view.pending_roll is not None
    damage = stack.roll(view.pending_roll, 15).pending_roll
    assert damage is not None
    stack.roll(damage, 4)
    decide(stack, story, choice)
    with pytest.raises(AdjudicationRefusal):
        reader(stack, story, wolf)  # ready for narration: provisional
    assert stack.resume(story).disposition is PipelineDisposition.DELIVERED
    start = sheet(stack, story)
    if not paid:
        refused(stack, gm, story, wolf, caplog, "not dead")
        return
    gm.append(award(wolf))
    assert stack.turn(story).disposition is PipelineDisposition.DELIVERED
    assert sheet(stack, story) == (start[0] + 1, start[1] + paid)
    [(_, _, _, evidence)] = rewards(stack)
    evidence = evidence if isinstance(evidence, dict) else json.loads(evidence)
    assert evidence["source"] == "action_resolution_events"


# ---------------------------------------------------------------------------
# A Turn resolved without a sequence: the audit row is the record
# ---------------------------------------------------------------------------


def thrown_dagger(
    stack: Stack, story: Story_, target: UUID, visibility: str
) -> dict[str, Any]:
    dagger = str(stack.item(story, "equipment.weapons.dagger", equipped=True))
    return {
        "check_label": "Dagger throw",
        "subsystem_tag": "attack",
        "visibility": visibility,
        "operation": "weapon_attack",
        "weapon_attack": {
            "weapon_item_id": dagger,
            "target": {"kind": "creature", "subject_id": str(target)},
            "range": "within_normal_range",
            "cover": "none",
            "attacker_light": "bright",
            "target_light": "bright",
            "thrown": True,
            "hostiles_within_5_feet": [],
            "ability": "dexterity",
            "hands": {"held": [{"item_id": dagger, "hands": 1}], "free_hands": 1},
        },
    }


@pytest.mark.parametrize("visibility", ["shown", "hidden"])
def test_a_ranged_kill_pays_from_its_audit_row_unless_hidden(
    play: Stack, gm: GM, caplog: pytest.LogCaptureFixture, visibility: str
) -> None:
    """A thrown Dagger (ranged: no knockout to decide) kills the wolf in a
    Turn with no sequence; its ``rpg_roll_audit`` row is the delivered
    record. A kill the GameMaster rolled hidden was not seen by the
    Sojourner, and pays nothing."""
    story = play.story(DiceHandling.AI_ROLLS)
    wolf = play.creature(story, hp=2)
    gm.append([begin(story), thrown_dagger(play, story, wolf, visibility)])
    assert play.turn(story, "I throw my dagger.").disposition is (
        PipelineDisposition.DELIVERED
    )
    assert play.hp(wolf)[1] == 0
    assert play.rows("SELECT 1 FROM action_resolution_sequences") == []
    if visibility == "hidden":
        refused(play, gm, story, wolf, caplog, "0 delivered killing weapon attacks")
        return
    start = sheet(play, story)
    gm.append(award(wolf))
    assert play.turn(story).disposition is PipelineDisposition.DELIVERED
    assert sheet(play, story) == (start[0] + 1, start[1] + 50)
    [(_, _, _, evidence)] = rewards(play)
    evidence = evidence if isinstance(evidence, dict) else json.loads(evidence)
    assert evidence["source"] == "rpg_roll_audit"


def test_a_nonfatal_hit_pays_nothing(
    play: Stack, gm: GM, caplog: pytest.LogCaptureFixture
) -> None:
    story = play.story(DiceHandling.AI_ROLLS)
    wolf = play.creature(story, hp=11)
    gm.append([begin(story), club_attack(play, story, wolf)])
    assert play.turn(story).disposition is PipelineDisposition.DELIVERED
    assert play.hp(wolf)[1] == 8  # 4 - 1 damage, alive
    refused(play, gm, story, wolf, caplog, "not dead")


# ---------------------------------------------------------------------------
# Held and insufficient claims
# ---------------------------------------------------------------------------


def _dead(stack: Stack, creature: UUID) -> None:
    """Record *creature* dead at 0 Hit Points, with no attack behind it."""
    with stack.factory() as s:
        found = service.read_creature(s, creature)
        state = found.state
        assert state.hit_points is not None and state.death_state is not None
        service.update_creature(
            s,
            creature,
            state.model_copy(
                update={
                    "hit_points": state.hit_points.model_copy(update={"current": 0}),
                    "death_state": state.death_state.model_copy(update={"dead": True}),
                }
            ),
            expected_revision=found.revision,
            now=NOW,
        )
        s.commit()


@pytest.mark.parametrize(
    ("template", "reviewed", "why"),
    [
        ("animals.wolf", False, "0 delivered killing weapon attacks"),
        ("animals.ape", False, "template not reviewed"),
        (
            "monsters.white_dragons.adult_white_dragon",
            True,
            "no single printed value without a lair variant",
        ),
    ],
    ids=["dead_with_no_attack", "unreviewed_template", "lair_variant"],
)
def test_a_held_or_unproven_claim_pays_nothing(
    play: Stack,
    gm: GM,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
    template: str,
    reviewed: bool,
    why: str,
) -> None:
    """A creature dead in its store with no delivered attack behind it; one
    whose stat block is not reviewed for this reward; and a lair-variant
    stat block even were it reviewed (the SRD defines no lair)."""
    if reviewed:
        monkeypatch.setattr(
            creature_rewards,
            "REVIEWED_TEMPLATES",
            creature_rewards.REVIEWED_TEMPLATES | {template},
        )
    story = play.story(DiceHandling.AI_ROLLS)
    creature = play.creature(story, template=template, hp=2, name="Beast")
    _dead(play, creature)
    refused(play, gm, story, creature, caplog, why)


def test_unknown_foreign_and_shared_claims_are_refused_alike(
    play: Stack, gm: GM, caplog: pytest.LogCaptureFixture
) -> None:
    """An unknown id and another story's killed wolf read as the same fixed
    refusal; a beneficiary who is not the story's one character (a party:
    dividing a reward is held) is refused by the reader."""
    story = play.story(DiceHandling.AI_ROLLS)
    other = play.story(DiceHandling.AI_ROLLS)
    theirs = play.creature(other, hp=2)
    melee_kill(play, gm, other, theirs, first=True, choice="no_knock_out")
    unreadable = "creature not readable (SubjectNotFoundError)"
    refused(play, gm, story, uuid4(), caplog, unreadable)
    refused(play, gm, story, theirs, caplog, unreadable)
    with play.factory() as s, pytest.raises(AdjudicationRefusal):
        creature_reward(s, other.story_id, story.sheet_id, theirs, now=NOW)
    assert caplog.records[-1].getMessage().endswith("not a single-character story")


def test_a_hidden_melee_attack_kills_nothing_and_pays_nothing(
    play: Stack, gm: GM, caplog: pytest.LogCaptureFixture
) -> None:
    """The sequence path has no hidden kill to pay: a hidden melee attack is
    refused before any die (its knockout decision would reveal the hit), so
    the wolf lives and a claim on it is refused."""
    story = play.story(DiceHandling.AI_ROLLS)
    wolf = play.creature(story, hp=2)
    gm.append(
        [begin(story), {**club_attack(play, story, wolf), "visibility": "hidden"}]
    )
    hit = play.turn(story, "I club the wolf.")
    assert hit.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "hidden melee attack" in (hit.pipeline_error_summary or "")
    assert play.hp(wolf)[1] == 2
    assert play.rows("SELECT 1 FROM action_resolution_sequences") == []
    refused(play, gm, story, wolf, caplog, "not dead")


def test_a_player_rolled_ranged_kill_pays_from_its_roll_event(
    stack: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``player_rolls``: the Sojourner's thrown Dagger (15, then 4) kills the
    wolf with no decision; the record completes on the damage roll's event."""
    no_backend_dice(monkeypatch)
    story = stack.story(DiceHandling.PLAYER_ROLLS)
    wolf = stack.creature(story, hp=2)
    gm.append([begin(story), thrown_dagger(stack, story, wolf, "shown")])
    stack.turn(story, "I throw my dagger.")
    view = stack.sequences.current(story.story_id)
    assert view is not None and view.pending_roll is not None
    damage = stack.roll(view.pending_roll, 15).pending_roll
    assert damage is not None
    stack.roll(damage, 4)
    assert stack.resume(story).disposition is PipelineDisposition.DELIVERED
    assert stack.hp(wolf)[1] == 0
    start = sheet(stack, story)
    gm.append(award(wolf))
    assert stack.turn(story).disposition is PipelineDisposition.DELIVERED
    assert sheet(stack, story) == (start[0] + 1, start[1] + 50)
    [(_, _, _, evidence)] = rewards(stack)
    evidence = evidence if isinstance(evidence, dict) else json.loads(evidence)
    assert evidence["source"] == "action_resolution_events"
    (kind,) = stack.rows(
        "SELECT kind FROM action_resolution_events WHERE event_id = :e",
        e=evidence["event_id"],
    )[0]
    assert kind != "mechanical_decision", kind


def test_a_changed_binding_or_proof_pays_nothing(
    play: Stack,
    gm: GM,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The template digest certified now is not the one the kill recorded;
    and at delivery a re-proof that differs from the priced one (or an
    amount that is not the proof's) is stale. Nothing is written."""
    story = play.story(DiceHandling.AI_ROLLS)
    wolf = play.creature(story, hp=2)
    melee_kill(play, gm, story, wolf, first=True, choice="no_knock_out")
    proof = reader(play, story, wolf)
    start = sheet(play, story)

    with monkeypatch.context() as m:
        m.setattr(creature_rewards, "certify_template", lambda *_a: "not-the-digest")
        refused(play, gm, story, wolf, caplog, "template changed since the defeat")

    changed = creature_rewards.CreatureReward(
        proof.creature_id,
        proof.template,
        proof.experience_points,
        {**proof.evidence, "digest": "older"},
    )
    for amount, priced in ((50, changed), (49, proof)):
        with play.factory() as s:
            with pytest.raises(StaleRevisionError, match="evidence changed"):
                rpg_sheet.award_experience(
                    s,
                    story.story_id,
                    rpg_sheet.ExperienceAward(
                        amount=amount, reason=REASON, creature=priced
                    ),
                    turn_id=uuid4(),
                    expected_revision=start[0],
                    now=NOW,
                )
            s.rollback()
    assert (sheet(play, story), rewards(play), awarded(play, story)) == (start, [], [])


def test_only_the_characters_weapon_attack_is_a_kill() -> None:
    """Attribution: a ``weapon_attack`` is always the Turn's own character's
    (``attacks.prepare`` takes the character as actor and its held weapon);
    a creature's attack is ``creature_attack`` and never proves a reward."""
    from afterworlds.models.rpg import SheetEffect

    wolf = uuid4()
    kill = [
        SheetEffect(
            subject_kind="creature",
            subject_id=wolf,
            target="death_state",
            operation="set",
            value_json=json.dumps({"dead": True}),
        )
    ]
    target = {"kind": "creature", "subject_id": str(wolf)}
    assert creature_rewards._killed(
        {"operation": "weapon_attack", "target": target}, "shown", kill, wolf
    )
    assert not creature_rewards._killed(
        {"operation": "creature_attack", "target": target}, "shown", kill, wolf
    )
    # A sequence record's visibility is required; a hidden one is never seen.
    assert not creature_rewards._killed(
        {"operation": "weapon_attack", "target": target}, "hidden", kill, wolf
    )


def test_the_database_pays_a_defeat_once_whatever_the_check_said(
    play: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Two deliveries priced from the same proof (a race the reader's own
    check cannot see, simulated by reusing its answer): the second fails at
    ``rpg_creature_rewards`` and writes nothing."""
    story = play.story(DiceHandling.AI_ROLLS)
    wolf = play.creature(story, hp=2)
    melee_kill(play, gm, story, wolf, first=True, choice="no_knock_out")
    start = sheet(play, story)[1]
    proof = reader(play, story, wolf)
    monkeypatch.setattr(creature_rewards, "creature_reward", lambda *_a, **_k: proof)
    paid = rpg_sheet.ExperienceAward(amount=50, reason=REASON, creature=proof)

    def pay(s: Any) -> None:
        rpg_sheet.award_experience(
            s,
            story.story_id,
            paid,
            turn_id=uuid4(),
            expected_revision=service.read_character(s, story.sheet_id).revision,
            now=NOW,
        )

    with play.factory() as s:
        pay(s)
        s.commit()
    with play.factory() as s:
        with pytest.raises(StaleRevisionError, match="already paid"):
            pay(s)
        s.rollback()
    assert len(rewards(play)) == len(awarded(play, story)) == 1
    assert sheet(play, story)[1] == start + 50
