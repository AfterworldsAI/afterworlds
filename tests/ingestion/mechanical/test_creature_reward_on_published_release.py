"""CRD Issue 15d (C16, #231 policy B and the Owner's decisions on it):
creatures' printed Experience Points, pooled per encounter and divided
equally among the party members the GameMaster names, rounded down once.

``sequence_stack``: a private copy of the published C18 release store and the
production ``build_orchestrator`` wiring (the settlement reader included),
with the fake provider; only the GameMaster's proposals and the backend dice
are scripted. The Wolf prints 50 XP and no in-lair value.

Each refusal is the one fixed public text; which rail refused is read from
the operator's log line (which names no creature) so a test cannot pass on
the wrong rail. A defeat's proof is ``creature_rewards.creature_reward``;
its cases drive it directly.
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
from afterworlds.models.rpg import ExperienceAwardProposal, MechanicalDecisionSubmission
from afterworlds.persistence.database import create_engine, create_session_factory
from afterworlds.pipeline.orchestrator.models import PipelineDisposition
from afterworlds.pipeline.provider._models import ProviderCallRequest
from afterworlds.pipeline.rpg import creature_rewards, encounter_rewards
from afterworlds.pipeline.rpg.creature_rewards import REFUSAL, Unproved, creature_reward
from afterworlds.services import rpg_sheet
from afterworlds.services.dnd5e_state import coordination, holdings, service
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
LOG = "afterworlds.pipeline.rpg.encounter_rewards"
GUARD = "monsters.guards.guard"
MASTIFF = "animals.mastiff"
NOT_IN_ANY = "no unsettled ended encounter has every named combatant"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def ref(subject: UUID, kind: str = "creature") -> dict[str, str]:
    return {"kind": kind, "subject_id": str(subject)}


def hero(story: Story_) -> dict[str, str]:
    return ref(story.sheet_id, "character")


def helper(subject: dict[str, str], how: str = "fought beside the party") -> Any:
    return {**subject, "contribution": how}


def killed(creature: UUID, why: str = "slain in the fight") -> dict[str, str]:
    return {**ref(creature), "outcome": "killed", "rationale": why}


def neutralized(creature: UUID, why: str = "yielded and was bound") -> Any:
    return {**ref(creature), "outcome": "neutralized", "rationale": why}


def excluded(creature: UUID, why: str = "the rangers brought it down") -> Any:
    return {**ref(creature), "rationale": why}


def award(
    defeated: list[Any], helpers: list[Any], others: list[Any] | None = None
) -> dict[str, Any]:
    return {
        "rolls": [],
        "experience_award": {
            "basis": "creatures",
            "defeated": defeated,
            "helpers": helpers,
            "reason": REASON,
        }
        | ({"excluded": others} if others else {}),
    }


def challenge(amount: int) -> dict[str, Any]:
    return {
        "rolls": [],
        "experience_award": {"basis": "challenge", "amount": amount, "reason": REASON},
    }


def end(story: Story_) -> dict[str, Any]:
    return {**begin(story), "operation": "end_turn"}


def end_encounter(story: Story_) -> dict[str, Any]:
    return {**begin(story), "operation": "end_encounter"} | {"subject": None}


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
    assert (
        result.disposition is PipelineDisposition.DELIVERED
    ), result.pipeline_error_summary
    return result


def to_the_character(
    stack: Stack,
    gm: GM,
    story: Story_,
    until: UUID | None = None,
    *,
    active: bool = True,
) -> list[dict[str, Any]]:
    """End the character's turn (when *active*) and give every other
    combatant an empty turn until the character (or the creature *until*) is
    next. Returns what is still to open the next Turn with (the character's
    ``end_turn``, if no Turn was needed)."""
    opening = [end(story)] if active else []
    while True:
        with stack.factory() as s:
            encounter = coordination.read(s, story.story_id).document.encounter
        assert encounter is not None
        nxt = encounter.next_subject
        if nxt.subject_id == (until or story.sheet_id):
            return opening
        subject = ref(nxt.subject_id, nxt.kind)
        gm.append([*opening, edge("begin_turn", subject), edge("end_turn", subject)])
        opening = []
        delivered(stack, story)


def start_encounter(combatants: list[dict[str, str]]) -> dict[str, Any]:
    return {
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


def start(
    stack: Stack,
    gm: GM,
    monkeypatch: pytest.MonkeyPatch,
    story: Story_,
    combatants: list[dict[str, str]],
) -> UUID:
    """Start a tracked encounter: the first combatant rolls 20 for
    Initiative, everyone else 1, in the listed tie order. Afterwards every
    d20 is 15, every other die 4. Returns its id."""
    initiative = [20] + [1] * (len(combatants) - 1)
    scripted_dice(
        monkeypatch,
        lambda e: ((initiative.pop(0) if initiative else 15),) if "d20" in e else (4,),
    )
    gm.append([start_encounter(combatants)])
    delivered(stack, story, "Steel is drawn.")
    scripted_dice(monkeypatch, lambda e: (15,) if "d20" in e else (4,))
    with stack.factory() as s:
        encounter = coordination.read(s, story.story_id).document.encounter
    assert encounter is not None
    return encounter.encounter_id


def fight(
    stack: Stack,
    gm: GM,
    monkeypatch: pytest.MonkeyPatch,
    story: Story_,
    foes: tuple[UUID, ...],
    others: tuple[UUID, ...] = (),
    kill: Any = None,
) -> UUID:
    """A tracked encounter through ordinary Turns: Initiative for the
    character (first), *foes* and *others*, the character killing one foe on
    each of its turns (by *kill*, a club by default), then the encounter
    ended. *others* are on the roster and take empty turns. Returns its
    id."""
    combatants = [hero(story), *(ref(c) for c in (*foes, *others))]
    encounter = start(stack, gm, monkeypatch, story, combatants)
    for i, foe in enumerate(foes):
        if i:
            to_the_character(stack, gm, story)
        (kill or melee_kill)(stack, gm, story, foe)
    gm.append([end(story), end_encounter(story)])
    delivered(stack, story, "The fight is over.")
    return encounter


@pytest.fixture()
def play(stack: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch) -> Stack:
    """The stack with the scripted GameMaster and backend dice: every d20 is
    15, every other die 4."""
    del gm  # scripted per test
    scripted_dice(monkeypatch, lambda e: (15,) if "d20" in e else (4,))
    return stack


def reader(stack: Stack, story: Story_, creature: UUID, outcome: str = "killed") -> Any:
    """The defeat proof alone, in a window that holds every Turn."""
    with stack.factory() as s:
        return creature_reward(
            s,
            story.story_id,
            creature,
            outcome,  # type: ignore[arg-type]
            within=lambda _turns: True,
            now=NOW,
        )


def unproved(stack: Stack, story: Story_, creature: UUID, why: str) -> None:
    """The defeat proof refuses *creature* for *why* (the operator's reason,
    naming no creature)."""
    with pytest.raises(Unproved) as refused_:
        reader(stack, story, creature)
    assert str(refused_.value) == why


def refused(
    stack: Stack,
    gm: GM,
    story: Story_,
    claim: dict[str, Any],
    caplog: pytest.LogCaptureFixture,
    why: str | None,
) -> str:
    """*claim* fails its Turn in the fixed text, for *why* (``None``: refused
    before any settlement is read), names no id, and writes nothing. Returns
    the public summary."""
    before = written(stack, story)
    caplog.clear()
    gm.append(claim)
    result = stack.turn(story, "The beasts are dealt with.")
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    summary = result.pipeline_error_summary or ""
    assert summary.endswith(f"[unsupported_capability] {REFUSAL}")
    award_ = claim["experience_award"]
    for named in (
        *award_.get("helpers", ()),
        *award_.get("defeated", ()),
        *award_.get("excluded", ()),
    ):
        assert named["subject_id"] not in summary
    assert [r.getMessage() for r in caplog.records if r.name == LOG] == (
        [] if why is None else [f"encounter settlement refused: {why}"]
    )
    assert written(stack, story) == before
    return summary


@pytest.fixture(autouse=True)
def _log(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger=LOG)


# ---------------------------------------------------------------------------
# The ordinary product path: an encounter, then its settlement, once
# ---------------------------------------------------------------------------


def test_two_wolves_shared_by_three_helpers_pay_33_apiece_once(
    play: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch, caplog: Any
) -> None:
    """#231 policy B: the character kills two Wolves (50 each) in a tracked
    encounter beside a Guard and a Mastiff that never attack. The GameMaster
    names both Wolves killed and all three as helpers: the pool of 100 is
    divided by three and rounded down once, 33 each, remainder 1. Only the
    character's own 33 and total reach the Writer; the pool, the helpers and
    the defeats stay on the private settlement record. Each companion's share
    is kept by its own identity and moves nothing on its stat-block state.
    The settlement is once: again, after a reload, and beside a later
    challenge award."""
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
    before = sheet(play, story)

    claim = award(
        [killed(grey), killed(black)],
        [
            helper(hero(story), "clubbed both wolves"),
            helper(ref(guard), "held the ford"),
            helper(ref(mastiff), "kept the wolves from flanking"),
        ],
    )
    gm.append(claim)
    result = delivered(play, story, "We catch our breath.")
    assert sheet(play, story) == (before[0] + 1, before[1] + 33)
    writer = _request_text("writer")
    assert (
        f"awards the character 33 Experience Points, for a total of "
        f"{before[1] + 33}" in writer
    )
    for private in (
        "divided equally",
        "party members who helped",
        "pool",
        "held the ford",
        "slain in the fight",
        REASON,
        *(str(c) for c in (grey, black, guard, mastiff)),
    ):
        assert private not in writer, private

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
    record = loaded(payload)
    assert (record["schema"], record["reason"], record["decided"]) == (
        1,
        REASON,
        "gamemaster",
    )
    assert (record["pool"], record["divisor"], record["share"]) == (100, 3, 33)
    assert record["remainder"] == 1
    assert record["encounter"]["encounter_id"] == str(encounter)
    assert {r["subject_id"] for r in record["encounter"]["roster"]} == {
        str(s) for s in (story.sheet_id, grey, black, guard, mastiff)
    }
    assert record["encounter"]["start_edge_sequence"] < (
        record["encounter"]["end_edge_sequence"]
    )
    assert record["unnamed"] == []
    assert [
        (d["subject_id"], d["outcome"], d["rationale"]) for d in record["defeated"]
    ] == sorted(
        [(str(grey), "killed", "slain in the fight")]
        + [(str(black), "killed", "slain in the fight")]
    )
    for d in record["defeated"]:
        [death] = d["evidence"]["records"]
        assert (death["source"], death["operation"]) == (
            "action_resolution_events",
            "weapon_attack",
        )
        assert d["template"] == "animals.wolf" and d["experience_points"] == 50
    assert {h["subject_id"]: h["contribution"] for h in record["helpers"]} == {
        str(story.sheet_id): "clubbed both wolves",
        str(guard): "held the ford",
        str(mastiff): "kept the wolves from flanking",
    }
    assert shares(play) == {
        (str(story.sheet_id), None, 33, True),
        (None, str(guard), 33, False),
        (None, str(mastiff), 33, False),
    }
    # Each companion keeps its identity and its state, untouched.
    for c, kept in companions.items():
        assert (
            play.rows(
                "SELECT revision, document FROM dnd5e_creatures WHERE creature_id = :c",
                c=str(c),
            )
            == kept
        )
    defeats = paid(play)
    assert set(defeats) == {str(grey), str(black)}
    for xp, evidence in defeats.values():
        assert xp == 50 and evidence["template"] == "animals.wolf"
        assert evidence["outcome"] == "killed"
    # The character's event names its own amount and the private row's id.
    [event] = awarded(play, story)
    assert set(event) == {
        "basis",
        "amount",
        "reason",
        "decided",
        "experience_points_before",
        "experience_points_after",
        "amount_from",
        "settlement_id",
    }
    assert (event["amount"], event["settlement_id"]) == (33, settlement)

    # Once: the same claim again is refused, and so is any single wolf's proof.
    refused(play, gm, story, claim, caplog, NOT_IN_ANY)
    unproved(play, story, grey, "already paid")

    # Reload: a new engine and orchestrator on the same store.
    (db,) = [r.file for r in play.rows("PRAGMA database_list") if r.name == "main"]
    engine = create_engine(f"sqlite:///{db}")
    factory = create_session_factory(engine)
    fresh = build_orchestrator(factory)
    try:
        wire(fresh, factory)
        gm.append(claim)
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
    assert sheet(play, story) == (before[0] + 1, before[1] + 33)

    # A challenge award stays the GameMaster's own: it pays, settles nothing.
    gm.append(challenge(25))
    delivered(play, story)
    assert sheet(play, story)[1] == before[1] + 58
    assert len(settlements(play)) == 1


def test_a_character_the_gamemaster_does_not_name_is_not_paid_or_told(
    play: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The GameMaster names only the Guard: it takes the whole 50, the
    character's sheet does not move, no ``awarded`` event is written and the
    Writer is told nothing about Experience Points."""
    story = play.story(DiceHandling.AI_ROLLS)
    wolf = play.creature(story, hp=2)
    guard = play.creature(story, template=GUARD, hp=11, name="Guard")
    fight(play, gm, monkeypatch, story, (wolf,), (guard,))
    before = sheet(play, story)
    gm.append(award([killed(wolf)], [helper(ref(guard))]))
    delivered(play, story)
    assert sheet(play, story) == before
    assert awarded(play, story) == []
    assert shares(play) == {(None, str(guard), 50, False)}
    assert "Experience Points" not in _request_text("writer")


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
    claim = award([killed(wolf)], [helper(hero(story)), helper(ref(guard))])
    gm.append(claim)
    assert play.turn(story).disposition is not PipelineDisposition.DELIVERED
    assert written(play, story) == before and awarded(play, story) == []
    gm.append(claim)
    delivered(play, story)
    assert sheet(play, story) == (before[0][0] + 1, before[0][1] + 25)
    assert len(settlements(play)) == len(awarded(play, story)) == 1


def test_a_hidden_kill_and_a_companions_kill_are_paid(
    play: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Owner decision: no observation or roll-visibility prerequisite, and a
    companion's contribution counts. A thrown Dagger the GameMaster rolled
    hidden kills one wolf; the Guard's Spear kills the other on its own turn.
    Both pay, the Guard's kill recorded as its own ``creature_attack``."""
    story = play.story(DiceHandling.AI_ROLLS)
    grey = play.creature(story, hp=2, name="Grey")
    black = play.creature(story, hp=2, name="Black")
    guard = play.creature(story, template=GUARD, hp=11, name="Guard")
    start(
        play, gm, monkeypatch, story, [hero(story), ref(guard), ref(grey), ref(black)]
    )
    gm.append([begin(story), thrown_dagger(play, story, grey, "hidden")])
    delivered(play, story, "I throw my dagger.")
    assert play.hp(grey)[1] == 0
    gm.append(
        [
            *to_the_character(play, gm, story, until=guard),
            edge("begin_turn", ref(guard)),
            spear(guard, black),
            edge("end_turn", ref(guard)),
        ]
    )
    delivered(play, story, "The guard lunges.")
    assert play.hp(black)[1] == 0
    gm.append([end_encounter(story)])
    delivered(play, story, "It is over.")
    before = sheet(play, story)
    gm.append(
        award(
            [killed(grey), killed(black)],
            [helper(hero(story)), helper(ref(guard), "speared the black wolf")],
        )
    )
    delivered(play, story)
    assert sheet(play, story) == (before[0] + 1, before[1] + 50)
    [(_, _, _, _, _, _, payload)] = settlements(play)
    deaths = {
        d["subject_id"]: d["evidence"]["records"] for d in loaded(payload)["defeated"]
    }
    [hidden] = deaths[str(grey)]
    assert (hidden["operation"], hidden["visibility"], hidden["source"]) == (
        "weapon_attack",
        "hidden",
        "rpg_roll_audit",
    )
    [speared] = deaths[str(black)]
    assert speared["operation"] == "creature_attack"
    assert speared["actor"] == ref(guard)


LEFT_OUT = "a casualty is left out"


def test_attribution_is_the_gamemasters_and_omitted_casualties_block(
    play: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch, caplog: Any
) -> None:
    """A three-sided fight. The character clubs its own Ally by accident; an
    independent Ranger spears both Wolves (50 each). The GameMaster rules
    that the party wore Grey down (defeated, though the Ranger struck last),
    that the Ranger alone brought Black down (excluded) and that the Ally
    helped. Leaving Black out, whoever killed it, is refused before any
    write, and so is excluding the living Ranger; the corrected claim pools
    50, and the fallen Ally takes a share and is never priced. Who struck,
    and the rationales, reach the Writer nowhere."""
    story = play.story(DiceHandling.AI_ROLLS)
    grey = play.creature(story, hp=2, name="Grey")
    black = play.creature(story, hp=2, name="Black")
    ranger = play.creature(story, template=GUARD, hp=11, name="Ranger")
    ally = play.creature(story, template=GUARD, hp=2, name="Ally")
    start(
        play,
        gm,
        monkeypatch,
        story,
        [hero(story), ref(ranger), ref(ally), ref(grey), ref(black)],
    )
    melee_kill(play, gm, story, ally)  # friendly fire
    active = True
    for wolf in (grey, black):
        opening = to_the_character(play, gm, story, until=ranger, active=active)
        active = False
        gm.append(
            [
                *opening,
                edge("begin_turn", ref(ranger)),
                spear(ranger, wolf),
                edge("end_turn", ref(ranger)),
            ]
        )
        delivered(play, story, "The ranger strikes.")
        assert play.hp(wolf)[1] == 0
    gm.append([end_encounter(story)])
    delivered(play, story, "It is over.")

    party = [helper(hero(story)), helper(ref(ally), "drew the wolves off")]
    worn_down = killed(grey, "we wore it down; the ranger finished it")
    summary = refused(play, gm, story, award([worn_down], party), caplog, LEFT_OUT)
    assert str(black) not in summary
    claim = award([worn_down], party, [excluded(black), excluded(ranger)])
    not_dead = "an excluded creature did not die within the encounter"
    refused(play, gm, story, claim, caplog, not_dead)

    before = sheet(play, story)
    gm.append(award([worn_down], party, [excluded(black)]))
    delivered(play, story)
    assert sheet(play, story) == (before[0] + 1, before[1] + 25)
    assert set(paid(play)) == {str(grey)}
    assert shares(play) == {
        (str(story.sheet_id), None, 25, True),
        (None, str(ally), 25, False),
    }
    writer = _request_text("writer")
    for private in ("ranger finished", "rangers brought", "drew the wolves"):
        assert private not in writer, private
    record = loaded(settlements(play)[0].payload)
    assert (record["pool"], record["divisor"]) == (50, 2)
    [(other, why, [death])] = [
        (x["subject_id"], x["rationale"], x["records"]) for x in record["excluded"]
    ]
    assert (other, why) == (str(black), "the rangers brought it down")
    assert death["actor"] == ref(ranger)
    [grey_death] = record["defeated"][0]["evidence"]["records"]
    assert grey_death["actor"] == ref(ranger)
    assert {h["subject_id"]: h["dead"] for h in record["helpers"]}[str(ally)]
    assert record["unnamed"] == [ref(ranger)]


def test_a_kill_after_the_end_or_before_the_start_in_the_same_turn_is_outside(
    play: Stack, gm: GM, caplog: Any
) -> None:
    """Turn timestamps cannot order operations within one Turn: each
    operation is bound to the encounter it ran in. A Wolf killed before
    ``start_encounter`` in the Turn that starts the fight, and one killed
    after ``end_encounter`` in the Turn that ends it (through a sequence
    resumed after the Sojourner's knockout decision), are outside it. An
    older record with no binding, delivered in either boundary Turn, cannot
    be ordered against the edge and is outside it too."""
    story = play.story(DiceHandling.AI_ROLLS)
    early = play.creature(story, hp=2, name="Early")
    late = play.creature(story, hp=2, name="Late")
    gm.append(
        [
            begin(story),
            thrown_dagger(play, story, early, "shown"),
            end(story),
            start_encounter([hero(story), ref(early), ref(late)]),
        ]
    )
    delivered(play, story, "I throw, and steel is drawn.")
    assert play.hp(early)[1] == 0
    gm.append([end_encounter(story), begin(story), club_attack(play, story, late)])
    announce = play.turn(story, "It is over; I club it anyway.")
    assert announce.disposition is PipelineDisposition.DELIVERED, announce
    decide(play, story, "no_knock_out")  # the sequence paused here
    assert play.resume(story).disposition is PipelineDisposition.DELIVERED
    assert play.hp(late)[1] == 0
    you = [helper(hero(story))]
    outside = "a defeat is not proved (its death is not within the encounter)"
    for wolf, source in (
        (early, "rpg_roll_audit"),
        (late, "action_resolution_events"),
    ):
        refused(play, gm, story, award([killed(wolf)], you), caplog, outside)
        [death] = reader(play, story, wolf).evidence["records"]
        assert (death["source"], death["in_encounter"]) == (source, None)
    deaths = [reader(play, story, w).evidence["records"][0] for w in (early, late)]
    with play.factory() as s:
        [fought] = encounter_rewards.ended_encounters(s, story.story_id)
        within = encounter_rewards._within(s, fought)
        for death in deaths:  # the start Turn's, then the end Turn's
            assert within({**death, "in_encounter": str(fought.encounter_id)})
            legacy = {k: v for k, v in death.items() if k != "in_encounter"}
            assert not within(legacy)  # unbound in a boundary Turn: uncertain


def test_an_unbound_older_kill_counts_only_in_interior_turns(
    play: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A record older than the encounter binding is within it when every
    Turn that delivered it lies strictly between the start and end Turns;
    one Turn at either edge makes it uncertain, so it is not."""
    story = play.story(DiceHandling.AI_ROLLS)
    wolf = play.creature(story, hp=2)
    fight(play, gm, monkeypatch, story, (wolf,))
    [death] = reader(play, story, wolf).evidence["records"]
    legacy = {k: v for k, v in death.items() if k != "in_encounter"}
    with play.factory() as s:
        [fought] = encounter_rewards.ended_encounters(s, story.story_id)
        within = encounter_rewards._within(s, fought)
        assert fought.start_turn_id not in legacy["turn_ids"]
        assert fought.end_turn_id not in legacy["turn_ids"]
        assert within(legacy)  # interior Turns only
        for edge_turn in (fought.start_turn_id, fought.end_turn_id):
            assert not within({**legacy, "turn_ids": [edge_turn]})
            assert not within({**legacy, "turn_ids": [*legacy["turn_ids"], edge_turn]})


def test_a_kill_before_the_end_in_the_same_turn_pays(
    play: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The legitimate case: the character's last blow and ``end_encounter``
    in one Turn, through a sequence resumed after the Sojourner's knockout
    decision. The kill is bound to the encounter and pays."""
    story = play.story(DiceHandling.AI_ROLLS)
    wolf = play.creature(story, hp=2)
    encounter = start(play, gm, monkeypatch, story, [hero(story), ref(wolf)])
    gm.append(
        [
            begin(story),
            club_attack(play, story, wolf),
            end(story),
            end_encounter(story),
        ]
    )
    announce = play.turn(story, "I club the wolf, and it is over.")
    assert announce.disposition is PipelineDisposition.DELIVERED, announce
    decide(play, story, "no_knock_out")  # the sequence paused here
    assert play.resume(story).disposition is PipelineDisposition.DELIVERED
    assert play.hp(wolf)[1] == 0
    with play.factory() as s:
        assert coordination.read(s, story.story_id).document.encounter is None
    before = sheet(play, story)
    gm.append(award([killed(wolf)], [helper(hero(story))]))
    delivered(play, story)
    assert sheet(play, story) == (before[0] + 1, before[1] + 50)
    [death] = paid(play)[str(wolf)][1]["records"]
    assert (death["source"], death["in_encounter"]) == (
        "action_resolution_events",
        str(encounter),
    )


def test_a_neutralized_foe_pays_when_alive_and_not_when_dead(
    play: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch, caplog: Any
) -> None:
    """A Wolf that yields alive is a defeat the GameMaster determines; one
    named neutralized that is dead is refused (it was killed, or it died)."""
    story = play.story(DiceHandling.AI_ROLLS)
    grey = play.creature(story, hp=2, name="Grey")
    black = play.creature(story, hp=2, name="Black")
    fight(play, gm, monkeypatch, story, (black,), (grey,))
    why = "a defeat is not proved (a neutralized creature is dead)"
    refused(
        play,
        gm,
        story,
        award([neutralized(grey), neutralized(black)], [helper(hero(story))]),
        caplog,
        why,
    )
    before = sheet(play, story)
    gm.append(
        award(
            [neutralized(grey, "pinned, it bared its throat"), killed(black)],
            [helper(hero(story))],
        )
    )
    delivered(play, story)
    assert sheet(play, story) == (before[0] + 1, before[1] + 100)
    record = loaded(settlements(play)[0].payload)
    assert {
        d["subject_id"]: (d["outcome"], d["rationale"]) for d in record["defeated"]
    }[str(grey)] == ("neutralized", "pinned, it bared its throat")
    assert paid(play)[str(grey)][1]["records"] == []


def test_an_older_ended_encounter_is_not_abandoned_by_a_newer_one(
    play: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Two fights end before any reward: the older settles while the newer
    waits, then the newer settles."""
    story = play.story(DiceHandling.AI_ROLLS)
    grey = play.creature(story, hp=2, name="Grey")
    black = play.creature(story, hp=2, name="Black")
    first = fight(play, gm, monkeypatch, story, (grey,))
    second = fight(play, gm, monkeypatch, story, (black,))
    before = sheet(play, story)
    gm.append(award([killed(grey)], [helper(hero(story))]))
    delivered(play, story)
    gm.append(award([killed(black)], [helper(hero(story))]))
    delivered(play, story)
    assert sheet(play, story) == (before[0] + 2, before[1] + 100)
    assert [r.encounter_id for r in settlements(play)] == [str(first), str(second)]


def test_a_defeat_on_two_rosters_settles_in_the_encounter_it_died_in(
    play: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The Wolf killed in the first fight is carried, dead, onto the second
    fight's roster. The newest candidate cannot prove its death, so the
    claim falls through to the older encounter it died in."""
    story = play.story(DiceHandling.AI_ROLLS)
    grey = play.creature(story, hp=2, name="Grey")
    black = play.creature(story, hp=2, name="Black")
    first = fight(play, gm, monkeypatch, story, (grey,))
    fight(play, gm, monkeypatch, story, (black,), (grey,))
    gm.append(award([killed(grey)], [helper(hero(story))]))
    delivered(play, story)
    assert [r.encounter_id for r in settlements(play)] == [str(first)]


# ---------------------------------------------------------------------------
# A recurring foe: each defeat paid once, a renewed threat again
# ---------------------------------------------------------------------------

RETURNS = "freed by the cult, it came back hunting the party"


def renewed(defeat: dict[str, Any], how: str = RETURNS) -> dict[str, Any]:
    return {**defeat, "renewed": how}


def defeats(stack: Stack) -> list[tuple[str, int, str, dict[str, Any]]]:
    """Every paid defeat: creature, occurrence, settlement, evidence."""
    return [
        (r.creature_id, r.occurrence, r.settlement_id, loaded(r.evidence))
        for r in stack.rows(
            "SELECT creature_id, occurrence, settlement_id, evidence"
            " FROM rpg_xp_settlement_creatures ORDER BY creature_id, occurrence"
        )
    ]


def standoff(
    stack: Stack,
    gm: GM,
    monkeypatch: pytest.MonkeyPatch,
    story: Story_,
    others: tuple[UUID, ...],
) -> None:
    """A tracked encounter with the character and *others* that ends with no
    blow struck (they yield)."""
    start(stack, gm, monkeypatch, story, [hero(story), *(ref(c) for c in others)])
    gm.append([end_encounter(story)])
    delivered(stack, story, "They yield.")


def solo_paid(
    stack: Stack, story: Story_, creature: UUID, turn: UUID, sequence: int = 99
) -> None:
    """Record *creature* as paid by the C16 individual reward (no longer
    written) in the Turn *turn*."""
    from afterworlds.persistence.orm.dnd5e_state import (
        RpgCreatureRewardORM,
        RpgSheetAdvancementORM,
    )

    event = str(uuid4())
    with stack.factory() as s:
        s.add(
            RpgSheetAdvancementORM(
                event_id=event,
                story_id=str(story.story_id),
                sheet_id=str(story.sheet_id),
                sequence=sequence,
                kind="awarded",
                sheet_revision=1,
                turn_id=str(turn),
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
                turn_id=str(turn),
                experience_points=50,
                evidence={},
                recorded_at=NOW,
            )
        )
        s.commit()


def test_a_renewed_threat_is_a_new_defeat_paid_once_in_a_later_encounter(
    play: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch, caplog: Any
) -> None:
    """The SRD pays for defeating or otherwise neutralizing a monster. Grey
    yields in the first fight and is paid. Freed, it hunts the party again
    and the character kills it in a second fight: named without the
    GameMaster's renewal it is the first defeat again and is refused; with
    it, the second defeat pays once, anchored to the first. A renewal for a
    creature never paid is refused, and the settled fights are not paid
    again."""
    story = play.story(DiceHandling.AI_ROLLS)
    grey = play.creature(story, hp=2, name="Grey")
    black = play.creature(story, hp=2, name="Black")
    white = play.creature(story, hp=2, name="White")
    you = [helper(hero(story))]
    first = fight(play, gm, monkeypatch, story, (black,), (grey,))
    gm.append(award([killed(black), neutralized(grey)], you))
    delivered(play, story)
    second = fight(play, gm, monkeypatch, story, (grey,), (white,))
    refused(
        play,
        gm,
        story,
        award([killed(grey)], you),
        caplog,
        "a defeat is not proved (already paid)",
    )
    refused(
        play,
        gm,
        story,
        award([renewed(killed(grey)), renewed(neutralized(white))], you),
        caplog,
        "a defeat is not proved (a renewal with no earlier paid defeat)",
    )
    before = sheet(play, story)
    claim = award([renewed(killed(grey))], you)
    gm.append(claim)
    delivered(play, story)
    assert sheet(play, story) == (before[0] + 1, before[1] + 50)
    initial, renewal = settlements(play)
    assert renewal.encounter_id == str(second)
    ((creature, occurrence, settlement, evidence),) = [
        d for d in defeats(play) if d[0] == str(grey) and d[1] == 1
    ]
    assert settlement == renewal.settlement_id
    assert evidence["renews"] == {
        "source": "rpg_xp_settlement_creatures",
        "occurrence": 0,
        "settlement_id": initial.settlement_id,
        "encounter_id": str(first),
        "end_edge_sequence": loaded(initial.payload)["encounter"]["end_edge_sequence"],
        "determination": RETURNS,
    }
    assert [
        (d["occurrence"], d["outcome"]) for d in loaded(renewal.payload)["defeated"]
    ] == [(1, "killed")]
    refused(play, gm, story, claim, caplog, NOT_IN_ANY)  # each fight settles once


def test_a_renewal_must_follow_the_defeat_it_renews(
    play: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch, caplog: Any
) -> None:
    """Grey yields in two fights that both end before any reward. The newer
    settles first and pays Grey; Grey named renewed in the older fight is
    refused, since that fight did not begin after the paid defeat (a held
    case: the older yielding is no longer payable); the older fight's own
    kill still pays."""
    story = play.story(DiceHandling.AI_ROLLS)
    grey = play.creature(story, hp=2, name="Grey")
    black = play.creature(story, hp=2, name="Black")
    you = [helper(hero(story))]
    fight(play, gm, monkeypatch, story, (black,), (grey,))
    standoff(play, gm, monkeypatch, story, (grey,))
    gm.append(award([neutralized(grey)], you))
    delivered(play, story)
    refused(
        play,
        gm,
        story,
        award([killed(black), renewed(neutralized(grey))], you),
        caplog,
        "a defeat is not proved (a renewal not after its earlier paid defeat)",
    )
    gm.append(award([killed(black)], you))
    delivered(play, story)
    assert sorted((d[0], d[1]) for d in defeats(play)) == sorted(
        [(str(grey), 0), (str(black), 0)]
    )


def test_a_creature_the_former_solo_reward_paid_can_return_as_a_renewed_threat(
    play: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch, caplog: Any
) -> None:
    """A former individual receipt is that creature's first paid defeat,
    anchored to the Turn that paid it: a fight that began after it may pay a
    renewed threat, once; one anchored to an unknown Turn may not."""
    story = play.story(DiceHandling.AI_ROLLS)
    grey = play.creature(story, hp=2, name="Grey")
    black = play.creature(story, hp=2, name="Black")
    paid_in = delivered(play, story).turn_id
    solo_paid(play, story, grey, paid_in)
    solo_paid(play, story, black, uuid4(), sequence=98)
    standoff(play, gm, monkeypatch, story, (grey, black))
    you = [helper(hero(story))]
    refused(
        play,
        gm,
        story,
        award([renewed(neutralized(black))], you),
        caplog,
        "a defeat is not proved (a renewal not after its earlier paid defeat)",
    )
    before = sheet(play, story)
    gm.append(award([renewed(neutralized(grey))], you))
    delivered(play, story)
    assert sheet(play, story) == (before[0] + 1, before[1] + 50)
    ((_, occurrence, _, evidence),) = defeats(play)
    assert occurrence == 1
    assert evidence["renews"] == {
        "source": "rpg_creature_rewards",
        "occurrence": 0,
        "turn_id": str(paid_in),
        "determination": RETURNS,
    }


# ---------------------------------------------------------------------------
# Refused settlements: nothing written, one fixed text
# ---------------------------------------------------------------------------


def test_a_kill_outside_any_encounter_and_the_retired_shapes_are_refused(
    play: Stack, gm: GM, caplog: pytest.LogCaptureFixture
) -> None:
    """With no encounter ended there is nothing to settle; and the earlier
    rewards naming one creature, or helpers alone, are no longer accepted."""
    story = play.story(DiceHandling.AI_ROLLS)
    wolf = play.creature(story, hp=2)
    melee_kill(play, gm, story, wolf)
    assert reader(play, story, wolf).experience_points == 50  # proved alone
    claim = award([killed(wolf)], [helper(hero(story))])
    refused(play, gm, story, claim, caplog, "no ended encounter")
    for legacy in (
        {"basis": "creatures", "creature": ref(wolf), "reason": REASON},
        {"basis": "creatures", "helpers": [hero(story)], "reason": REASON},
        {
            "basis": "creatures",
            "defeated": [ref(wolf)],
            "helpers": [helper(hero(story))],
            "reason": REASON,
        },
    ):
        refused(
            play, gm, story, {"rolls": [], "experience_award": legacy}, caplog, None
        )


def test_named_subjects_must_be_distinct_combatants_of_one_encounter(
    play: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch, caplog: Any
) -> None:
    """A story creature that was not in the fight, another story's creature,
    an unknown id, another story's character, and a subject named twice
    (in any two lists) are refused."""
    story = play.story(DiceHandling.AI_ROLLS)
    other = play.story(DiceHandling.AI_ROLLS)
    grey = play.creature(story, hp=2, name="Grey")
    black = play.creature(story, hp=2, name="Black")
    guard = play.creature(story, template=GUARD, hp=11, name="Guard")
    bystander = play.creature(story, template=GUARD, hp=11, name="Bystander")
    theirs = play.creature(other, template=GUARD, hp=11, name="Theirs")
    fight(play, gm, monkeypatch, story, (grey, black), (guard,))
    before = sheet(play, story)
    wolves = [killed(grey), killed(black)]
    for helpers in (
        [helper(hero(story)), helper(ref(bystander))],
        [helper(hero(story)), helper(ref(theirs))],
        [helper(hero(story)), helper(ref(uuid4()))],
        [helper(hero(other))],
    ):
        refused(play, gm, story, award(wolves, helpers), caplog, NOT_IN_ANY)
    refused(
        play,
        gm,
        story,
        award([killed(bystander)], [helper(hero(story))]),
        caplog,
        NOT_IN_ANY,
    )
    twice = "a combatant is named twice"
    refused(
        play,
        gm,
        story,
        award(wolves, [helper(hero(story)), helper(ref(guard)), helper(ref(guard))]),
        caplog,
        twice,
    )
    refused(play, gm, story, award(wolves, [helper(ref(grey))]), caplog, twice)
    refused(
        play,
        gm,
        story,
        award(wolves, [helper(hero(story))], [excluded(grey)]),
        caplog,
        twice,
    )
    gm.append(award(wolves, [helper(hero(story)), helper(ref(guard))]))
    delivered(play, story)  # the same encounter still settles
    assert sheet(play, story) == (before[0] + 1, before[1] + 50)


def test_a_companion_is_never_a_defeated_foe(
    play: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch, caplog: Any
) -> None:
    """The Mastiff is the character's animal companion: named killed or
    neutralized, the claim is refused, so an ally's death earns no one
    anything; left unnamed, it costs nothing and is kept as unnamed."""
    story = play.story(DiceHandling.AI_ROLLS)
    wolf = play.creature(story, hp=2)
    mastiff = play.creature(story, template=MASTIFF, hp=2, name="Mastiff")
    with play.factory() as s:
        holdings.associate(
            s,
            mastiff,
            holdings.AssociationKind.ANIMAL_COMPANION,
            holdings.Holder(holdings.HolderKind.CHARACTER, story.sheet_id),
            now=NOW,
        )
        s.commit()
    fight(play, gm, monkeypatch, story, (wolf, mastiff))
    assert play.hp(mastiff)[1] == 0
    why = "a defeated creature is the party's companion"
    for outcome in (killed, neutralized):
        claim = award([killed(wolf), outcome(mastiff)], [helper(hero(story))])
        refused(play, gm, story, claim, caplog, why)
    before = sheet(play, story)
    gm.append(award([killed(wolf)], [helper(hero(story))]))
    delivered(play, story)
    assert sheet(play, story) == (before[0] + 1, before[1] + 50)
    record = loaded(settlements(play)[0].payload)
    assert record["unnamed"] == [ref(mastiff)]


def test_a_dead_roster_entry_earns_nothing(
    play: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch, caplog: Any
) -> None:
    """A Wolf killed before the fight began, one that died with no delivered
    record, and one killed after the fight ended are none of them defeats in
    it; a dead creature whose death lies outside the fight is no helper."""
    story = play.story(DiceHandling.AI_ROLLS)
    early = play.creature(story, hp=2, name="Early")
    late = play.creature(story, hp=2, name="Late")
    silent = play.creature(story, hp=2, name="Silent")
    guard = play.creature(story, template=GUARD, hp=11, name="Guard")
    melee_kill(play, gm, story, early)
    gm.append([end(story)])
    delivered(play, story)
    roster = [hero(story), *(ref(c) for c in (early, late, silent, guard))]
    start(play, gm, monkeypatch, story, roster)
    gm.append([end_encounter(story)])
    delivered(play, story, "They scatter.")
    _dead(play, silent)
    melee_kill(play, gm, story, late)
    you = [helper(hero(story))]
    outside = "a defeat is not proved (its death is not within the encounter)"
    refused(play, gm, story, award([killed(early)], you), caplog, outside)
    refused(play, gm, story, award([killed(late)], you), caplog, outside)
    no_record = "a defeat is not proved (no delivered record of its death)"
    refused(play, gm, story, award([killed(silent)], you), caplog, no_record)
    dead_helper = "a helper was dead outside the encounter"
    claim = award([neutralized(guard)], [*you, helper(ref(early))])
    refused(play, gm, story, claim, caplog, dead_helper)


def test_a_defeat_the_earlier_solo_reward_paid_is_not_pooled_again(
    play: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch, caplog: Any
) -> None:
    """A wolf recorded in ``rpg_creature_rewards`` (the C16 individual
    reward, no longer written) is refused if named again: only the other
    wolf pays."""
    story = play.story(DiceHandling.AI_ROLLS)
    grey = play.creature(story, hp=2, name="Grey")
    black = play.creature(story, hp=2, name="Black")
    fight(play, gm, monkeypatch, story, (grey, black))
    solo_paid(play, story, grey, uuid4())
    you = [helper(hero(story))]
    why = "a defeat is not proved (already paid)"
    refused(play, gm, story, award([killed(grey), killed(black)], you), caplog, why)
    before = sheet(play, story)
    gm.append(award([killed(black)], you))
    delivered(play, story)
    assert sheet(play, story) == (before[0] + 1, before[1] + 50)
    assert set(paid(play)) == {str(black)}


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
    claim = ExperienceAwardProposal.model_validate(
        award([killed(wolf)], [helper(hero(story)), helper(ref(guard))])[
            "experience_award"
        ]
    )
    with play.factory() as s:
        proof = encounter_rewards.encounter_settlement(
            s, story.story_id, story.sheet_id, claim, now=NOW
        )
    assert (proof.pool, proof.share, proof.remainder) == (50, 25, 0)
    before = sheet(play, story)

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

    from dataclasses import replace

    for amount, priced in ((25, replace(proof, pool=proof.pool + 1)), (24, proof)):
        with pytest.raises(StaleRevisionError, match="evidence changed"):
            pay(amount, priced)
    assert sheet(play, story) == before and settlements(play) == []

    pay(25, proof)
    monkeypatch.setattr(
        encounter_rewards, "encounter_settlement", lambda *_a, **_k: proof
    )
    with pytest.raises(StaleRevisionError, match="already settled"):
        pay(25, proof)
    assert sheet(play, story) == (before[0] + 1, before[1] + 25)
    assert len(settlements(play)) == len(awarded(play, story)) == 1


# ---------------------------------------------------------------------------
# A defeat's proof: any delivered death record, at any visibility
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("choice", "dead"), [("no_knock_out", True), ("knock_out", False)]
)
def test_a_player_rolled_kill_is_proved_through_its_decision(
    stack: Stack,
    gm: GM,
    monkeypatch: pytest.MonkeyPatch,
    choice: str,
    dead: bool,
) -> None:
    """``player_rolls``: the Sojourner rolls 15 to hit and 4 damage on a
    2-HP wolf and answers the knockout decision. A kill is proved once the
    sequence is narrated (never before); a knockout is not a kill, but the
    creature may be named neutralized."""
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
    with pytest.raises(Unproved):
        reader(stack, story, wolf)  # ready for narration: provisional
    assert stack.resume(story).disposition is PipelineDisposition.DELIVERED
    if not dead:
        unproved(stack, story, wolf, "not dead")
        assert reader(stack, story, wolf, "neutralized").experience_points == 50
        return
    [death] = reader(stack, story, wolf).evidence["records"]
    assert death["source"] == "action_resolution_events"
    assert death["turn_ids"]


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


def spear(attacker: UUID, target: UUID) -> dict[str, Any]:
    return {
        "check_label": "Guard spear",
        "subsystem_tag": "attack",
        "visibility": "shown",
        "operation": "creature_attack",
        "creature_attack": {
            "attacker": ref(attacker),
            "entry": "Spear",
            "target": ref(target),
            "range": "within_reach",
            "cover": "none",
            "attacker_light": "bright",
            "target_light": "bright",
            "target_within_5_feet": True,
            "allies_within_5_feet_of_target": [],
        },
    }


@pytest.mark.parametrize("visibility", ["shown", "hidden"])
def test_a_ranged_kill_is_proved_from_its_audit_row_at_any_visibility(
    play: Stack, gm: GM, visibility: str
) -> None:
    """A thrown Dagger kills the wolf in a Turn with no sequence; its
    ``rpg_roll_audit`` row is the delivered record, shown or hidden."""
    story = play.story(DiceHandling.AI_ROLLS)
    wolf = play.creature(story, hp=2)
    gm.append([begin(story), thrown_dagger(play, story, wolf, visibility)])
    result = delivered(play, story, "I throw my dagger.")
    assert play.hp(wolf)[1] == 0
    [death] = reader(play, story, wolf).evidence["records"]
    assert (death["source"], death["visibility"], death["turn_ids"]) == (
        "rpg_roll_audit",
        visibility,
        [str(result.turn_id)],
    )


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
    [death] = reader(stack, story, wolf).evidence["records"]
    assert death["source"] == "action_resolution_events"
    (kind,) = stack.rows(
        "SELECT kind FROM action_resolution_events WHERE event_id = :e",
        e=death["event_id"],
    )[0]
    assert kind != "mechanical_decision", kind


def test_a_nonfatal_attack_proves_no_kill(play: Stack, gm: GM) -> None:
    story = play.story(DiceHandling.AI_ROLLS)
    sturdy = play.creature(story, hp=11, name="Sturdy")
    gm.append([begin(story), club_attack(play, story, sturdy)])
    delivered(play, story)
    assert play.hp(sturdy)[1] == 8
    unproved(play, story, sturdy, "not dead")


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
        ("animals.wolf", False, "no delivered record of its death"),
        ("monsters.zombies.zombie", False, "template not reviewed"),
        (
            "monsters.white_dragons.adult_white_dragon",
            True,
            "no single printed value without a lair variant",
        ),
    ],
    ids=["dead_with_no_record", "unreviewed_template", "lair_variant"],
)
def test_a_held_or_unproven_defeat_is_not_proved(
    play: Stack,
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
    unproved(play, story, creature, why)


def test_unknown_foreign_changed_and_out_of_window_proofs_are_refused(
    play: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch
) -> None:
    story = play.story(DiceHandling.AI_ROLLS)
    other = play.story(DiceHandling.AI_ROLLS)
    theirs = play.creature(other, hp=2)
    melee_kill(play, gm, other, theirs)
    unreadable = "creature not readable (SubjectNotFoundError)"
    unproved(play, story, uuid4(), unreadable)
    unproved(play, story, theirs, unreadable)
    with monkeypatch.context() as m:
        m.setattr(creature_rewards, "certify_template", lambda *_a: "not-the-digest")
        unproved(play, other, theirs, "template changed since the defeat")
    with play.factory() as s, pytest.raises(Unproved, match="not within"):
        creature_reward(
            s, other.story_id, theirs, "killed", within=lambda _t: False, now=NOW
        )


def test_the_roster_holds_starters_and_joiners_and_open_fights_are_not_ended(
    play: Stack,
) -> None:
    """A combatant that joined mid-fight is on its encounter's roster; an
    encounter still under way is not ended; ended ones come newest first,
    with the Turns and edges that bound them."""
    from afterworlds.persistence.orm.dnd5e_state import RpgTurnEdgeORM

    story = play.story(DiceHandling.AI_ROLLS)
    a, b, c, d = uuid4(), uuid4(), uuid4(), uuid4()
    first, second = uuid4(), uuid4()

    def order(*subjects: UUID) -> dict[str, Any]:
        return {"order": [{"subject": ref(s), "total": 10} for s in subjects]}

    log = [
        ("start_encounter", "t1", {"encounter_id": str(first), **order(a, b)}),
        ("join", "t2", order(a, b, c)),
        ("end_encounter", "t3", {"encounter_id": str(first)}),
        ("start_encounter", "t4", {"encounter_id": str(second), **order(d)}),
    ]

    def write(entries: list[tuple[str, str, dict[str, Any]]], at: int) -> None:
        with play.factory() as s:
            for i, (kind, turn, payload) in enumerate(entries, start=at):
                s.add(
                    RpgTurnEdgeORM(
                        edge_id=str(uuid4()),
                        story_id=str(story.story_id),
                        sequence=1000 + i,
                        turn_id=turn,
                        kind=kind,
                        turn_instance=0,
                        coordination_revision=0,
                        payload=payload,
                        recorded_at=NOW,
                    )
                )
            s.commit()

    write(log, 0)
    with play.factory() as s:
        [only] = encounter_rewards.ended_encounters(s, story.story_id)
    assert (only.encounter_id, only.combatants) == (
        first,
        frozenset(("creature", s) for s in (a, b, c)),
    )
    assert (only.start_turn_id, only.end_turn_id) == ("t1", "t3")
    assert (only.start_sequence, only.end_sequence) == (1000, 1002)
    write([("end_encounter", "t5", {"encounter_id": str(second)})], 4)
    with play.factory() as s:
        newest, oldest = encounter_rewards.ended_encounters(s, story.story_id)
    assert (newest.encounter_id, newest.combatants) == (
        second,
        frozenset({("creature", d)}),
    )
    assert oldest == only
