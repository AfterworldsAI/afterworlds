"""CRD Issue 15d (C16, #231 policy B): creatures' printed Experience Points,
pooled per encounter and divided equally among the party members the
GameMaster names, rounded down once.

``sequence_stack``: a private copy of the published C16 release store and the
production ``build_orchestrator`` wiring (the settlement reader included),
with the fake provider; only the GameMaster's proposals and the backend dice
are scripted. The Wolf prints 50 XP and no in-lair value.

Each refusal is the one fixed public text; which rail refused is read from
the operator's log line (which names no creature) so a test cannot pass on
the wrong rail. A defeat's proof is ``creature_rewards.creature_reward``,
unchanged by pooling; its attribution cases drive it directly.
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
from afterworlds.pipeline.rpg import creature_rewards, encounter_rewards
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal
from afterworlds.pipeline.rpg.creature_rewards import REFUSAL, creature_reward
from afterworlds.services import rpg_sheet
from afterworlds.services.dnd5e_state import coordination, service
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
REASON = "The wolves that stalked the ford lie dead"
PROOF_LOG = "afterworlds.pipeline.rpg.creature_rewards"
LOG = "afterworlds.pipeline.rpg.encounter_rewards"
GUARD = "monsters.guards.guard"
MASTIFF = "animals.mastiff"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def ref(subject: UUID, kind: str = "creature") -> dict[str, str]:
    return {"kind": kind, "subject_id": str(subject)}


def hero(story: Story_) -> dict[str, str]:
    return ref(story.sheet_id, "character")


def award(*helpers: dict[str, str]) -> dict[str, Any]:
    return {
        "rolls": [],
        "experience_award": {
            "basis": "creatures",
            "helpers": list(helpers),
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


def edge(operation: str, subject: dict[str, str]) -> dict[str, Any]:
    return {
        "check_label": operation,
        "subsystem_tag": "turn",
        "visibility": "shown",
        "operation": operation,
        "subject": subject,
    }


def sheet(stack: Stack, story: Story_) -> tuple[int, int]:
    with stack.factory() as s:
        found = service.read_character(s, story.sheet_id)
        return found.revision, found.state.experience_points or 0


def loaded(value: Any) -> Any:
    return value if isinstance(value, dict | list) else json.loads(value)


def settlements(stack: Stack) -> list[Any]:
    return stack.rows(
        "SELECT settlement_id, encounter_id, turn_id, pool, helpers, share, payload"
        " FROM rpg_xp_settlements ORDER BY recorded_at"
    )


def shares(stack: Stack) -> set[tuple[str | None, str | None, int, bool]]:
    return {
        (r.sheet_id, r.creature_id, r.experience_points, r.event_id is not None)
        for r in stack.rows(
            "SELECT sheet_id, creature_id, experience_points, event_id"
            " FROM rpg_xp_shares"
        )
    }


def paid(stack: Stack) -> dict[str, tuple[int, dict[str, Any]]]:
    return {
        r.creature_id: (r.experience_points, loaded(r.evidence))
        for r in stack.rows(
            "SELECT creature_id, experience_points, evidence"
            " FROM rpg_xp_settlement_creatures"
        )
    }


def awarded(stack: Stack, story: Story_) -> list[dict[str, Any]]:
    return [
        loaded(p)
        for (p,) in stack.rows(
            "SELECT payload FROM rpg_sheet_advancements WHERE story_id = :s"
            " AND kind = 'awarded' ORDER BY sequence",
            s=str(story.story_id),
        )
    ]


def written(stack: Stack, story: Story_) -> Any:
    return (sheet(stack, story), settlements(stack), shares(stack), paid(stack))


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


def melee_kill(stack: Stack, gm: GM, story: Story_, wolf: UUID) -> None:
    """The character begins its turn and clubs a 2-HP wolf (backend dice: 15
    to hit, 4 damage), declines the knockout, and the sequence is narrated."""
    gm.append([begin(story), club_attack(stack, story, wolf)])
    announce = stack.turn(story, "I club the wolf.")
    assert announce.disposition is PipelineDisposition.DELIVERED, announce
    decide(stack, story, "no_knock_out")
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
    assert stack.hp(wolf)[1] == 0


def delivered(stack: Stack, story: Story_, text: str = "The turn passes.") -> Any:
    result = stack.turn(story, text)
    assert result.disposition is PipelineDisposition.DELIVERED, result
    return result


def to_the_character(stack: Stack, gm: GM, story: Story_) -> None:
    """End the character's turn and give every other combatant an empty turn
    until the character is next again."""
    opening = [end(story)]
    while True:
        with stack.factory() as s:
            encounter = coordination.read(s, story.story_id).document.encounter
        assert encounter is not None
        nxt = encounter.next_subject
        if nxt.kind == "character":
            return
        subject = ref(nxt.subject_id, nxt.kind)
        gm.append([*opening, edge("begin_turn", subject), edge("end_turn", subject)])
        opening = []
        delivered(stack, story)


def fight(
    stack: Stack,
    gm: GM,
    monkeypatch: pytest.MonkeyPatch,
    story: Story_,
    foes: tuple[UUID, ...],
    allies: tuple[UUID, ...] = (),
) -> UUID:
    """A tracked encounter through ordinary Turns: Initiative for the
    character, *foes* and *allies* (the character first: 20, everyone else
    1), the character clubbing one foe dead on each of its turns, then the
    encounter ended. Returns its id. Every later d20 is 15, every other die
    4."""
    combatants = [hero(story), *(ref(c) for c in (*foes, *allies))]
    initiative = [20] + [1] * (len(combatants) - 1)
    scripted_dice(
        monkeypatch,
        lambda e: ((initiative.pop(0) if initiative else 15),) if "d20" in e else (4,),
    )
    gm.append(
        [
            {
                "check_label": "Initiative",
                "subsystem_tag": "combat",
                "visibility": "shown",
                "operation": "start_encounter",
                "encounter": {
                    "combatants": combatants,
                    "surprised": [],
                    "tie_order": combatants,
                    "newcomers": [],
                },
            }
        ]
    )
    delivered(stack, story, "Steel is drawn.")
    scripted_dice(monkeypatch, lambda e: (15,) if "d20" in e else (4,))
    with stack.factory() as s:
        encounter = coordination.read(s, story.story_id).document.encounter
    assert encounter is not None and encounter.next_subject.kind == "character"
    for i, foe in enumerate(foes):
        if i:
            to_the_character(stack, gm, story)
        melee_kill(stack, gm, story, foe)
    gm.append(
        [end(story), {**begin(story), "operation": "end_encounter"} | {"subject": None}]
    )
    delivered(stack, story, "The fight is over.")
    return encounter.encounter_id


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


def unproved(
    stack: Stack, story: Story_, creature: UUID, caplog: Any, why: str
) -> None:
    """The defeat proof refuses *creature* in the fixed text, for *why*."""
    caplog.clear()
    with pytest.raises(AdjudicationRefusal) as refused_:
        reader(stack, story, creature)
    assert refused_.value.detail == REFUSAL
    assert [r.getMessage() for r in caplog.records if r.name == PROOF_LOG] == [
        f"creature reward refused: {why}"
    ]


def refused(
    stack: Stack,
    gm: GM,
    story: Story_,
    claim: dict[str, Any],
    caplog: pytest.LogCaptureFixture,
    why: str | None,
) -> None:
    """*claim* fails its Turn in the fixed text, for *why* (``None``: refused
    before any settlement is read), names no id, and writes nothing."""
    before = written(stack, story)
    caplog.clear()
    gm.append(claim)
    result = stack.turn(story, "The beasts are dealt with.")
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    summary = result.pipeline_error_summary or ""
    assert summary.endswith(f"[unsupported_capability] {REFUSAL}")
    for helper in claim["experience_award"].get("helpers", ()):
        assert helper["subject_id"] not in summary
    assert [r.getMessage() for r in caplog.records if r.name == LOG] == (
        [] if why is None else [f"encounter settlement refused: {why}"]
    )
    assert written(stack, story) == before


@pytest.fixture(autouse=True)
def _log(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger=PROOF_LOG)
    caplog.set_level(logging.INFO, logger=LOG)


# ---------------------------------------------------------------------------
# The ordinary product path: an encounter, then its settlement, once
# ---------------------------------------------------------------------------


def test_two_wolves_shared_by_three_helpers_pay_33_apiece_once(
    play: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch, caplog: Any
) -> None:
    """#231 policy B: the character kills two Wolves (50 each) in a tracked
    encounter beside a Guard and a Mastiff that never attack. The GameMaster
    names all three as helpers: the pool of 100 is divided by three and
    rounded down once, 33 each, remainder 1. The character's share moves its
    sheet with an ``awarded`` event; each companion's share is kept by its
    own identity and moves nothing on its stat-block state. The settlement is
    once: again, after a reload, and beside a later challenge award."""
    story = play.story(DiceHandling.AI_ROLLS)
    grey = play.creature(story, hp=2, name="Grey")
    black = play.creature(story, hp=2, name="Black")
    guard = play.creature(story, template=GUARD, hp=11, name="Guard")
    mastiff = play.creature(story, template=MASTIFF, hp=5, name="Mastiff")
    encounter = fight(play, gm, monkeypatch, story, (grey, black), (guard, mastiff))
    companions = {
        c: play.rows(
            "SELECT revision, document FROM dnd5e_creatures WHERE creature_id = :c",
            c=str(c),
        )
        for c in (guard, mastiff)
    }
    start = sheet(play, story)

    gm.append(award(hero(story), ref(guard), ref(mastiff)))
    result = delivered(play, story, "We catch our breath.")
    assert sheet(play, story) == (start[0] + 1, start[1] + 33)
    writer = _request_text("writer")
    assert "awards the character 33 Experience Points" in writer
    assert "divided equally among the 3 party members" in writer
    for hidden in (grey, black, guard, mastiff):
        assert str(hidden) not in writer  # the Writer sees no id

    [(settlement, encounter_id, turn, pool, helpers, share, payload)] = settlements(
        play
    )
    assert (encounter_id, turn, pool, helpers, share) == (
        str(encounter),
        str(result.turn_id),
        100,
        3,
        33,
    )
    payload = loaded(payload)
    assert (payload["remainder"], payload["reason"]) == (1, REASON)
    assert sorted(payload["creatures"]) == sorted([str(grey), str(black)])
    assert shares(play) == {
        (str(story.sheet_id), None, 33, True),
        (None, str(guard), 33, False),
        (None, str(mastiff), 33, False),
    }
    # Each companion keeps its identity and its state, untouched.
    for c, before in companions.items():
        assert (
            play.rows(
                "SELECT revision, document FROM dnd5e_creatures WHERE creature_id = :c",
                c=str(c),
            )
            == before
        )
    defeats = paid(play)
    assert set(defeats) == {str(grey), str(black)}
    for xp, evidence in defeats.values():
        assert xp == 50 and evidence["template"] == "animals.wolf"
        assert evidence["source"] == "action_resolution_events"
    [event] = awarded(play, story)
    assert (event["basis"], event["amount"], event["amount_from"]) == (
        "creatures",
        33,
        "encounter_share",
    )
    assert (event["pool"], event["helpers"], event["encounter_id"]) == (
        100,
        3,
        str(encounter),
    )
    del settlement

    # Once: the same claim again is refused, and so is any single wolf's proof.
    again = award(hero(story), ref(guard), ref(mastiff))
    refused(play, gm, story, again, caplog, "encounter already settled")
    unproved(play, story, grey, caplog, "already paid")

    # Reload: a new engine and orchestrator on the same store.
    (db,) = [r.file for r in play.rows("PRAGMA database_list") if r.name == "main"]
    engine = create_engine(f"sqlite:///{db}")
    factory = create_session_factory(engine)
    fresh = build_orchestrator(factory)
    try:
        wire(fresh, factory)
        gm.append(again)
        repeat = fresh.orchestrate_turn(
            story.story_id,
            story.node_id,
            "Again.",
            play.sojourner_id,
            RuntimeAccessPath.HOSTED,
        )
        assert repeat.disposition is PipelineDisposition.PIPELINE_ERROR
        assert (repeat.pipeline_error_summary or "").endswith(REFUSAL)
    finally:
        fresh.close()
        engine.dispose()
    assert sheet(play, story) == (start[0] + 1, start[1] + 33)

    # A challenge award stays the GameMaster's own: it pays, settles nothing.
    gm.append(challenge(25))
    delivered(play, story)
    assert sheet(play, story)[1] == start[1] + 58
    assert len(settlements(play)) == 1


def test_a_character_the_gamemaster_does_not_name_is_not_paid(
    play: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The GameMaster names only the Guard: it takes the whole 50, the
    character's sheet does not move and no ``awarded`` event is written."""
    story = play.story(DiceHandling.AI_ROLLS)
    wolf = play.creature(story, hp=2)
    guard = play.creature(story, template=GUARD, hp=11, name="Guard")
    fight(play, gm, monkeypatch, story, (wolf,), (guard,))
    start = sheet(play, story)
    gm.append(award(ref(guard)))
    delivered(play, story)
    assert sheet(play, story) == start
    assert awarded(play, story) == []
    assert shares(play) == {(None, str(guard), 50, False)}


def test_a_failed_delivery_rolls_back_the_settlement_and_the_retry_settles_once(
    play: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch
) -> None:
    story = play.story(DiceHandling.AI_ROLLS)
    wolf = play.creature(story, hp=2)
    guard = play.creature(story, template=GUARD, hp=11, name="Guard")
    fight(play, gm, monkeypatch, story, (wolf,), (guard,))
    before = written(play, story)
    inner = FakeProviderAdapter.call
    failing = {"writer": True}

    def call(self: FakeProviderAdapter, request: ProviderCallRequest) -> Any:
        if request.pass_id.value == "writer" and failing["writer"]:
            failing["writer"] = False
            raise RuntimeError("the Writer failed")
        return inner(self, request)

    monkeypatch.setattr(FakeProviderAdapter, "call", call)
    gm.append(award(hero(story), ref(guard)))
    assert play.turn(story).disposition is not PipelineDisposition.DELIVERED
    assert written(play, story) == before and awarded(play, story) == []
    gm.append(award(hero(story), ref(guard)))
    delivered(play, story)
    assert sheet(play, story) == (before[0][0] + 1, before[0][1] + 25)
    assert len(settlements(play)) == len(awarded(play, story)) == 1


# ---------------------------------------------------------------------------
# Refused settlements: nothing written, one fixed text
# ---------------------------------------------------------------------------


def test_a_kill_outside_any_encounter_and_the_one_creature_shape_are_refused(
    play: Stack, gm: GM, caplog: pytest.LogCaptureFixture
) -> None:
    """With no encounter ended there is nothing to settle; and the earlier
    individual reward naming one creature is no longer accepted, so it cannot
    pay one character a whole defeat beside a helper."""
    story = play.story(DiceHandling.AI_ROLLS)
    wolf = play.creature(story, hp=2)
    melee_kill(play, gm, story, wolf)
    assert reader(play, story, wolf).experience_points == 50  # proved alone
    refused(play, gm, story, award(hero(story)), caplog, "no ended encounter")
    legacy = {
        "rolls": [],
        "experience_award": {
            "basis": "creatures",
            "creature": ref(wolf),
            "reason": REASON,
        },
    }
    refused(play, gm, story, legacy, caplog, None)


def test_helpers_must_be_distinct_combatants_of_the_encounter(
    play: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch, caplog: Any
) -> None:
    """A story creature that was not in the fight, another story's creature,
    an unknown id and a helper named twice are refused alike."""
    story = play.story(DiceHandling.AI_ROLLS)
    other = play.story(DiceHandling.AI_ROLLS)
    wolf = play.creature(story, hp=2)
    guard = play.creature(story, template=GUARD, hp=11, name="Guard")
    bystander = play.creature(story, template=GUARD, hp=11, name="Bystander")
    theirs = play.creature(other, template=GUARD, hp=11, name="Theirs")
    fight(play, gm, monkeypatch, story, (wolf,), (guard,))
    start = sheet(play, story)
    why = "helpers are not distinct combatants of the encounter"
    for helpers in (
        (hero(story), ref(bystander)),
        (hero(story), ref(theirs)),
        (hero(story), ref(uuid4())),
        (hero(story), ref(guard), ref(guard)),
        (hero(other),),
    ):
        refused(play, gm, story, award(*helpers), caplog, why)
    # The wolf the character killed is a foe: naming it would pay it a share.
    foe = "a helper is a creature the character killed"
    refused(play, gm, story, award(hero(story), ref(wolf)), caplog, foe)
    gm.append(award(hero(story), ref(guard)))
    delivered(play, story)  # the same encounter still settles
    assert sheet(play, story) == (start[0] + 1, start[1] + 25)


def test_a_defeat_the_earlier_solo_reward_paid_is_not_pooled_again(
    play: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch, caplog: Any
) -> None:
    """A wolf recorded in ``rpg_creature_rewards`` (the C16 individual
    reward, no longer written) is left out of the pool: only the other wolf
    pays. With nothing else defeated, there is nothing to settle."""
    from afterworlds.persistence.orm.dnd5e_state import (
        RpgCreatureRewardORM,
        RpgSheetAdvancementORM,
    )

    def solo_paid(story: Story_, creature: UUID) -> None:
        event = str(uuid4())
        with play.factory() as s:
            s.add(
                RpgSheetAdvancementORM(
                    event_id=event,
                    story_id=str(story.story_id),
                    sheet_id=str(story.sheet_id),
                    sequence=99,
                    kind="awarded",
                    sheet_revision=1,
                    turn_id=str(uuid4()),
                    payload={},
                    recorded_at=NOW,
                )
            )
            s.flush()
            s.add(
                RpgCreatureRewardORM(
                    creature_id=str(creature),
                    story_id=str(story.story_id),
                    event_id=event,
                    turn_id=str(uuid4()),
                    experience_points=50,
                    evidence={},
                    recorded_at=NOW,
                )
            )
            s.commit()

    story = play.story(DiceHandling.AI_ROLLS)
    grey = play.creature(story, hp=2, name="Grey")
    black = play.creature(story, hp=2, name="Black")
    fight(play, gm, monkeypatch, story, (grey, black))
    solo_paid(story, grey)
    start = sheet(play, story)
    gm.append(award(hero(story)))
    delivered(play, story)
    assert sheet(play, story) == (start[0] + 1, start[1] + 50)
    assert set(paid(play)) == {str(black)}

    lone = play.story(DiceHandling.AI_ROLLS)
    wolf = play.creature(lone, hp=2)
    fight(play, gm, monkeypatch, lone, (wolf,))
    solo_paid(lone, wolf)
    why = "no defeated creature to pay for"
    refused(play, gm, lone, award(hero(lone)), caplog, why)


def test_a_dead_combatant_whose_defeat_is_not_proved_holds_the_settlement(
    play: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch, caplog: Any
) -> None:
    """A second wolf dies in the encounter with no delivered attack behind
    it (as a companion's kill would today): the settlement is refused rather
    than settled without it, since an encounter settles once."""
    story = play.story(DiceHandling.AI_ROLLS)
    wolf = play.creature(story, hp=2)
    other = play.creature(story, hp=2, name="Other")
    fight(play, gm, monkeypatch, story, (wolf,), (other,))
    with play.factory() as s:
        found = service.read_creature(s, other)
        state = found.state
        assert state.hit_points is not None and state.death_state is not None
        service.update_creature(
            s,
            other,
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
    why = "a defeated combatant's reward is not proved"
    refused(play, gm, story, award(hero(story)), caplog, why)


def test_a_stale_settlement_and_a_second_delivery_write_nothing(
    play: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch
) -> None:
    """At delivery a settlement that differs from the one re-proved there (or
    an amount that is not the character's share) is stale; and two deliveries
    priced from the same settlement (a race the reader's check cannot see,
    simulated by reusing its answer) write once: the second fails on the
    keys."""
    story = play.story(DiceHandling.AI_ROLLS)
    wolf = play.creature(story, hp=2)
    guard = play.creature(story, template=GUARD, hp=11, name="Guard")
    fight(play, gm, monkeypatch, story, (wolf,), (guard,))
    helpers = (("character", story.sheet_id), ("creature", guard))
    with play.factory() as s:
        proof = encounter_rewards.encounter_settlement(
            s, story.story_id, story.sheet_id, helpers, now=NOW
        )
    assert (proof.pool, proof.share, proof.remainder) == (50, 25, 0)
    start = sheet(play, story)

    def pay(amount: int, settled: Any) -> None:
        with play.factory() as s:
            rpg_sheet.award_experience(
                s,
                story.story_id,
                rpg_sheet.ExperienceAward(
                    amount=amount, reason=REASON, settlement=settled
                ),
                turn_id=uuid4(),
                expected_revision=service.read_character(s, story.sheet_id).revision,
                now=NOW,
            )
            s.commit()

    changed = encounter_rewards.EncounterSettlement(
        proof.encounter_id, proof.rewards, proof.helpers, proof.pool + 1, proof.share
    )
    for amount, priced in ((25, changed), (24, proof)):
        with pytest.raises(StaleRevisionError, match="evidence changed"):
            pay(amount, priced)
    assert sheet(play, story) == start and settlements(play) == []

    pay(25, proof)
    monkeypatch.setattr(
        encounter_rewards, "encounter_settlement", lambda *_a, **_k: proof
    )
    with pytest.raises(StaleRevisionError, match="already settled"):
        pay(25, proof)
    assert sheet(play, story) == (start[0] + 1, start[1] + 25)
    assert len(settlements(play)) == len(awarded(play, story)) == 1


# ---------------------------------------------------------------------------
# A defeat's proof (unchanged by pooling): attribution and visibility
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("choice", "dead"), [("no_knock_out", True), ("knock_out", False)]
)
def test_a_player_rolled_kill_is_proved_through_its_decision(
    stack: Stack,
    gm: GM,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    choice: str,
    dead: bool,
) -> None:
    """``player_rolls``: the Sojourner rolls 15 to hit and 4 damage on a
    2-HP wolf and answers the knockout decision. A kill is proved once the
    sequence is narrated (never before); a knockout is not a kill."""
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
    if not dead:
        unproved(stack, story, wolf, caplog, "not dead")
        return
    proof = reader(stack, story, wolf)
    assert (proof.experience_points, proof.evidence["source"]) == (
        50,
        "action_resolution_events",
    )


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
def test_a_ranged_kill_is_proved_from_its_audit_row_unless_hidden(
    play: Stack, gm: GM, caplog: pytest.LogCaptureFixture, visibility: str
) -> None:
    """A thrown Dagger kills the wolf in a Turn with no sequence; its
    ``rpg_roll_audit`` row is the delivered record. A kill the GameMaster
    rolled hidden was not seen by the Sojourner and proves nothing."""
    story = play.story(DiceHandling.AI_ROLLS)
    wolf = play.creature(story, hp=2)
    gm.append([begin(story), thrown_dagger(play, story, wolf, visibility)])
    delivered(play, story, "I throw my dagger.")
    assert play.hp(wolf)[1] == 0
    if visibility == "hidden":
        unproved(play, story, wolf, caplog, "0 delivered killing weapon attacks")
        return
    assert reader(play, story, wolf).evidence["source"] == "rpg_roll_audit"


def test_a_player_rolled_ranged_kill_is_proved_from_its_roll_event(
    stack: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch
) -> None:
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
    evidence = reader(stack, story, wolf).evidence
    assert evidence["source"] == "action_resolution_events"
    (kind,) = stack.rows(
        "SELECT kind FROM action_resolution_events WHERE event_id = :e",
        e=evidence["event_id"],
    )[0]
    assert kind != "mechanical_decision", kind


def test_a_nonfatal_or_hidden_melee_attack_proves_no_kill(
    play: Stack, gm: GM, caplog: pytest.LogCaptureFixture
) -> None:
    story = play.story(DiceHandling.AI_ROLLS)
    sturdy = play.creature(story, hp=11, name="Sturdy")
    gm.append([begin(story), club_attack(play, story, sturdy)])
    delivered(play, story)
    assert play.hp(sturdy)[1] == 8
    unproved(play, story, sturdy, caplog, "not dead")
    # A hidden melee attack is refused before any die: its knockout decision
    # would reveal the hit.
    wolf = play.creature(story, hp=2)
    gm.append(
        [
            end(story),
            begin(story),
            {**club_attack(play, story, wolf), "visibility": "hidden"},
        ]
    )
    hit = play.turn(story, "I club the wolf.")
    assert hit.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "hidden melee attack" in (hit.pipeline_error_summary or "")
    unproved(play, story, wolf, caplog, "not dead")


def _dead(stack: Stack, creature: UUID) -> None:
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
def test_a_held_or_unproven_defeat_is_not_proved(
    play: Stack,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
    template: str,
    reviewed: bool,
    why: str,
) -> None:
    if reviewed:
        monkeypatch.setattr(
            creature_rewards,
            "REVIEWED_TEMPLATES",
            creature_rewards.REVIEWED_TEMPLATES | {template},
        )
    story = play.story(DiceHandling.AI_ROLLS)
    creature = play.creature(story, template=template, hp=2, name="Beast")
    _dead(play, creature)
    unproved(play, story, creature, caplog, why)


def test_unknown_foreign_and_changed_proofs_are_refused(
    play: Stack,
    gm: GM,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    story = play.story(DiceHandling.AI_ROLLS)
    other = play.story(DiceHandling.AI_ROLLS)
    theirs = play.creature(other, hp=2)
    melee_kill(play, gm, other, theirs)
    unreadable = "creature not readable (SubjectNotFoundError)"
    unproved(play, story, uuid4(), caplog, unreadable)
    unproved(play, story, theirs, caplog, unreadable)
    with monkeypatch.context() as m:
        m.setattr(creature_rewards, "certify_template", lambda *_a: "not-the-digest")
        unproved(play, other, theirs, caplog, "template changed since the defeat")


def test_the_roster_is_the_latest_ended_encounters_starters_and_joiners(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A combatant that joined mid-fight is on its encounter's roster; an
    encounter still under way is not settled, the latest ended one is."""
    from afterworlds.services.dnd5e_state.coordination import AppliedEdge

    a, b, c, d = uuid4(), uuid4(), uuid4(), uuid4()
    first, second = uuid4(), uuid4()

    def order(*subjects: UUID) -> list[dict[str, Any]]:
        return [{"subject": ref(s), "total": 10} for s in subjects]

    log = [
        AppliedEdge(
            "start_encounter",
            None,
            0,
            payload={"encounter_id": str(first), "order": order(a, b)},
        ),
        AppliedEdge("join", None, 1, payload={"order": order(a, b, c)}),
        AppliedEdge("end_encounter", None, 0, payload={"encounter_id": str(first)}),
        AppliedEdge(
            "start_encounter",
            None,
            0,
            payload={"encounter_id": str(second), "order": order(d)},
        ),
    ]
    monkeypatch.setattr(coordination, "logged", lambda *_a: [("t", e) for e in log])
    roster = {("creature", s) for s in (a, b, c)}
    assert encounter_rewards.last_ended_encounter(None, uuid4()) == (  # type: ignore[arg-type]
        first,
        frozenset(roster),
    )
    log.append(
        AppliedEdge("end_encounter", None, 0, payload={"encounter_id": str(second)})
    )
    assert encounter_rewards.last_ended_encounter(None, uuid4()) == (  # type: ignore[arg-type]
        second,
        frozenset({("creature", d)}),
    )


def test_only_the_characters_weapon_attack_is_a_kill() -> None:
    """Attribution: a ``weapon_attack`` is always the Turn's own character's;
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
    assert not creature_rewards._killed(
        {"operation": "weapon_attack", "target": target}, "hidden", kill, wolf
    )
