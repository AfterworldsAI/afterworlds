"""CRD Issue 15d (#231 M1, lane B): the shared post-roll Reaction path
(:meth:`.steps.SequenceDice.react`) and the ledger's reading of a take.

``react`` is what Parry (:func:`.hit_reactions.parried`) and Burst of
Ingenuity share: one Reaction per holder per run, the GameMaster asked with a
typed question (a held-weapon Reaction attested on that same question, with
``inapplicable`` recorded and replayed as itself), the Sojourner's familiar
asked on a shown roll only, and every answer on the record's provenance.
"""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID, uuid4

import pytest

from afterworlds.ingestion.mechanical.representation import RangeClass
from afterworlds.models.enums import ResolvedStepKind, RollPurpose
from afterworlds.models.rpg import (
    DiceResult,
    ResolvedAdjudicationRecord,
    RollVisibility,
)
from afterworlds.pipeline.rpg import reaction_choices
from afterworlds.pipeline.rpg.dice import DecisionOption, DecisionRequest, RollRequest
from afterworlds.pipeline.rpg.models import (
    ActionSequenceIntegrityError,
    GameMasterDecisionRequired,
    PlayerInputRequired,
)
from afterworlds.pipeline.rpg.sequence import _as_answered, _roll_payload
from afterworlds.pipeline.rpg.steps import (
    INAPPLICABLE,
    AcceptedDecision,
    AcceptedRoll,
    SequenceDice,
    can_decide,
    deciding,
)

ACTOR = str(uuid4())
KNIGHT_ID = str(uuid4())
SEQUENCE = uuid4()
PARRY = reaction_choices.Response(
    "monsters.knight.knight",
    "Parry",
    2,
    kind="ac_bonus",
    purposes=frozenset(),
    range_class=RangeClass.MELEE,
    requires_holding_weapon=True,
)
BURST = reaction_choices.Response(
    "monsters.sphinxes.sphinx_of_wonder", "Burst of Ingenuity", 2, within_ft=30
)
ATTACK = RollRequest(
    purpose=RollPurpose.ATTACK,
    roller=("character", ACTOR),
    label="Longsword attack",
    modifiers=(("Strength", 3, None),),
    dc=16,  # the Knight's AC, unparried
)


class _Backend:
    def __init__(self, face: int) -> None:
        self.face, self.calls = face, 0

    def roll(self, expression: str) -> DiceResult:
        self.calls += 1
        return DiceResult(
            expression=expression, raw_rolls=(self.face,), chosen=self.face
        )


def _responder(
    response: reaction_choices.Response = PARRY,
    chooser: tuple[str, str] | None = None,
) -> reaction_choices.Responder:
    return reaction_choices.Responder(
        holder=("creature", KNIGHT_ID),
        name="Sir Aldric",
        response=response,
        rollers=frozenset({("character", ACTOR)}),
        chooser=chooser,
        left=None,
        spend=(),
    )


def _dice(face: int = 14, **kw: object) -> SequenceDice:
    dice = SequenceDice(
        backend=_Backend(face),
        sequence_id=SEQUENCE,
        actor=("character", ACTOR),
        player_rolls=False,
        gamemaster=True,
        **kw,  # type: ignore[arg-type]
    )
    dice.holders = {}
    return dice


def _requests(
    responder: reaction_choices.Responder,
) -> tuple[DecisionRequest, DecisionRequest]:
    """What :func:`.hit_reactions.parried` passes: its own prompts, no
    question (the seam types it)."""
    take = reaction_choices.option_id(responder)
    options = (
        DecisionOption(take, "Take Parry: the attack misses", ()),
        DecisionOption(reaction_choices.DECLINE, "Decline: the attack hits", ()),
    )
    gamemaster = DecisionRequest(
        decider=("gamemaster", ""), prompt="gm", options=options, source_refs=("p",)
    )
    player = DecisionRequest(
        decider=responder.chooser or ("gamemaster", ""),
        prompt="player",
        options=options,
        source_refs=("p",),
    )
    return gamemaster, player


def _parry(dice: SequenceDice, responder: reaction_choices.Responder) -> bool:
    gamemaster, player = _requests(responder)
    with dice.operation(0, False):
        dice.roll_described("1d20", ATTACK)
        return dice.react(responder, gamemaster=gamemaster, player=player)


def _asked(responder: reaction_choices.Responder) -> GameMasterDecisionRequired:
    dice = _dice()
    with pytest.raises(GameMasterDecisionRequired) as needed:
        _parry(dice, responder)
    return needed.value


def _record() -> ResolvedAdjudicationRecord:
    return ResolvedAdjudicationRecord(
        check_label="Longsword attack",
        visibility=RollVisibility.SHOWN,
        expression="1d20",
        raw_rolls=(14,),
        modifiers_json="{}",
        total=17,
        outcome="success",
        sheet_effects=(),
        source="ai",
        gm_cheating_at_roll=False,
    )


def test_parry_asks_the_gamemaster_a_typed_held_weapon_question() -> None:
    need = _asked(_responder())
    snapshot = need.decision[0]
    assert snapshot.chooser == "gamemaster"
    assert [o.option_id for o in snapshot.options] == [
        f"take:{KNIGHT_ID}",
        reaction_choices.DECLINE,
        INAPPLICABLE,
    ]
    question = need.question
    assert question is not None
    # No target_holds_weapon anywhere: the attestation is this question's,
    # with no hint from code (weapons == []).
    assert question["response"] == "ac_bonus" and question["weapons"] == []
    assert question["amount"] == 2 and question["reaction"] == "Parry"
    roll = question["roll"]
    assert roll["kind"] == "attack" and roll["d20"] == [14] and roll["total"] == 17
    assert (roll["against"], roll["against_if_taken"]) == (16, 18)


def test_the_preflight_says_whether_a_decision_can_be_asked() -> None:
    assert can_decide()
    with deciding(False):
        assert not can_decide()
        with deciding(True):
            assert can_decide()
        assert not can_decide()
    assert can_decide()


def _prepared(proposals: list[Any], *subjects: Any, **kw: Any) -> Any:
    """``prepare_turn`` where decisions can be asked, on the recorded C27
    Parry (lane A's fixtures read the real bound index; nothing injected)."""
    from afterworlds.models.dnd5e_state import TurnCoordination
    from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
    from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
    from afterworlds.services.dnd5e_state.coordination import StoredCoordination
    from tests.pipeline.rpg.test_adjudication_service import _STORY_ID
    from tests.pipeline.rpg.test_m1_hit_reactions import _encounter

    sheet, rat, _ = subjects  # by Initiative: the fighter's turn is begun
    document: TurnCoordination = _encounter(*subjects, spent=rat)
    by_id = {str(s.subject_id): s for s in subjects}
    return RpgAdjudicationPassService(
        adapter=D20RulesSystemAdapter(),
        subject_loader=lambda _story, ref: by_id[str(ref.subject_id)],
        coordination_loader=lambda _story: StoredCoordination(_STORY_ID, 1, document),
        bounded_loader=lambda _story, _ref: [],
        aura_loader=lambda _story: [],
    ).prepare_turn(_STORY_ID, sheet, proposals, decisions=True, **kw)


def _parry_turn() -> tuple[Any, Any, Any, Any, Any]:
    from tests.pipeline.rpg.test_creature_attacks import _bite
    from tests.pipeline.rpg.test_m1_hit_reactions import (
        CLUB,
        KNIGHT,
        _mastery_fighter,
        _parrying,
        _proposal,
    )
    from tests.pipeline.rpg.test_prose_holds import _turn_edge
    from tests.pipeline.rpg.test_weapon_attacks import _creature

    fighter = _mastery_fighter(items=(CLUB,))
    knight = _parrying(KNIGHT)
    rat = _creature("animals.giant_rat", hp=7)
    club = _proposal(knight, CLUB)
    edges = [_turn_edge("end_turn", fighter), _turn_edge("begin_turn", rat)]
    bite = _bite(rat, knight, target_within_5_feet=True)
    return fighter, knight, rat, [club, *edges], bite


def test_a_parry_binds_where_it_can_be_asked() -> None:
    """Control: one attack, and a turn's start with no attack before it."""
    fighter, knight, rat, (club, *edges), bite = _parry_turn()
    _prepared([club], fighter, rat, knight)
    _prepared([*edges, bite], fighter, rat, knight)


def test_a_parry_in_a_moves_interrupted_turn_holds_before_any_die() -> None:
    from afterworlds.pipeline.rpg.capability import AdjudicationRefusal
    from tests.pipeline.rpg.test_m1_hit_reactions import _named

    fighter, knight, rat, (club, *_), _ = _parry_turn()
    with pytest.raises(AdjudicationRefusal) as caught:
        _prepared([club], fighter, rat, knight, interrupted=True)
    _named(caught.value, "Parry")


def test_a_parry_after_a_turn_start_binds() -> None:
    """Club, then the rat's turn begins, then the rat's Bite: the run renews
    each holder at a turn start as the commit does (parry28,
    ``test_m1_parry_windows.py``), so the Bite's Parry is no longer held."""
    fighter, knight, rat, opening, bite = _parry_turn()
    _prepared([*opening, bite], fighter, rat, knight)


def test_burst_is_asked_with_no_weapon_test() -> None:
    dice = _dice()
    responder = _responder(BURST)
    gamemaster, player = _requests(responder)
    with (
        pytest.raises(GameMasterDecisionRequired) as needed,
        dice.operation(0, False),
    ):
        dice.roll_described("1d20", ATTACK)
        dice.react(responder, gamemaster=gamemaster, player=player)
    assert needed.value.question is not None
    assert needed.value.question["weapons"] is None
    assert INAPPLICABLE not in {o.option_id for o in needed.value.decision[0].options}


@pytest.mark.parametrize(
    ("option", "taken", "decision"),
    [
        pytest.param(f"take:{KNIGHT_ID}", True, "take", id="take"),
        (reaction_choices.DECLINE, False, "decline"),
        (INAPPLICABLE, False, "inapplicable"),
    ],
)
def test_each_answer_resolves_once_and_is_recorded_as_itself(
    option: str, taken: bool, decision: str
) -> None:
    responder = _responder()
    first = _dice()
    with pytest.raises(GameMasterDecisionRequired) as needed:
        _parry(first, responder)
    snapshot, op, index = needed.value.decision
    again = first.restarted(AcceptedDecision(snapshot, option, op, index))
    again.holders = {}
    assert _parry(again, responder) is taken
    assert first.backend.calls == 1  # type: ignore[attr-defined] - drawn once
    [step] = [s for s in again.new_steps if s.decision is not None]
    assert step.decision is not None and step.decision.option_id == option
    record = again.claim_reactions(_record(), 0)
    provenance = json.loads(record.modifiers_json)
    [answer] = provenance["reaction_decisions"]
    assert answer["decision"] == decision and answer["chooser"] == "gamemaster"
    assert answer["die"] == 0 and answer["asked"] is True
    if taken:
        [reaction] = provenance["reactions"]
        assert (reaction["response"], reaction["added"]) == ("ac_bonus", 2)
        assert [str(r.subject_id) for r in record.reactions_taken] == [KNIGHT_ID]
    else:
        assert "reactions" not in provenance and record.reactions_taken == ()
    again.unclaimed()

    # Replayed from the ledger later (a resumed advancement): the stored
    # answer is served as itself, never asked again, never read as another.
    replayed = _dice(
        rolls={0: [first.new_steps[0].roll]}, decisions={0: [step.decision]}
    )
    assert _parry(replayed, responder) is taken
    assert replayed.backend.calls == 0  # type: ignore[attr-defined]
    [again_answer] = replayed.answers[0]
    assert again_answer["decision"] == decision


def test_an_answer_to_another_question_is_refused() -> None:
    responder = _responder()
    need = _asked(responder)
    snapshot, op, index = need.decision
    stale = snapshot.model_copy(update={"prompt": "another question"})
    again = _dice().restarted(AcceptedDecision(stale, INAPPLICABLE, op, index))
    again.holders = {}
    with pytest.raises(ActionSequenceIntegrityError):
        _parry(again, responder)


class _Faces:
    """Backend dice yielding *faces* in order; any further draw fails."""

    def __init__(self, *faces: int) -> None:
        self.faces: list[int] = list(faces)
        self.drawn: list[str] = []

    def roll(self, expression: str) -> DiceResult:
        self.drawn.append(expression)
        face = self.faces.pop(0)
        return DiceResult(expression=expression, raw_rolls=(face,), chosen=face)


DAMAGE = RollRequest(
    purpose=RollPurpose.DAMAGE, roller=("character", ACTOR), label="Longsword damage"
)


def _two_asks(dice: SequenceDice) -> SequenceDice:
    """Two operations, each asking the GameMaster after its d20; the first
    then draws a die after its answer. Resolved as the adjudication pass
    does (``service.adjudicate.resolve``): each ask restarts the run with
    the answer, decline first, then take."""
    responder = _responder(BURST)
    gamemaster, player = _requests(responder)
    answers = [reaction_choices.DECLINE, f"take:{KNIGHT_ID}"]
    for _ in range(3):
        dice.holders = {}  # bound per run, as resolve_turn binds them
        try:
            with dice.operation(0, False):
                dice.roll_described("1d20", ATTACK)
                dice.react(responder, gamemaster=gamemaster, player=player)
                dice.roll_described("1d6", DAMAGE)
            with dice.operation(1, False):
                dice.roll_described("1d20", ATTACK)
                dice.react(responder, gamemaster=gamemaster, player=player)
            return dice
        except GameMasterDecisionRequired as need:
            snapshot, op, index = need.decision
            answer = AcceptedDecision(snapshot, answers.pop(0), op, index)
            dice = dice.restarted(answer)
    raise AssertionError("more asks than the run has")


def test_two_gamemaster_asks_in_one_run_replay_every_step_once() -> None:
    """A second ask restarts a run that was itself restarted: the first
    run's steps are folded into the accepted dice once, so the die drawn
    after the first answer is served as itself, nothing is drawn twice, and
    each answer is a step exactly once."""
    backend = _Faces(11, 4, 9)
    first = SequenceDice(
        backend=backend,
        sequence_id=SEQUENCE,
        actor=("character", ACTOR),
        player_rolls=False,
        gamemaster=True,
    )
    first.holders = {}
    done = _two_asks(first)
    assert backend.drawn == ["1d20", "1d6", "1d20"] and backend.faces == []
    assert done.accept is None
    steps = [
        (
            ("roll", s.roll.snapshot.operation_index, s.roll.result.chosen)
            if s.roll is not None
            else ("decision", s.decision.operation, s.decision.option_id)
        )
        for s in done.new_steps
        if s.roll is not None or s.decision is not None
    ]
    assert steps == [
        ("roll", 0, 11),
        ("decision", 0, reaction_choices.DECLINE),
        ("roll", 0, 4),
        ("roll", 1, 9),
        ("decision", 1, f"take:{KNIGHT_ID}"),
    ]
    assert [t.die for t in done.taken[1]] == [0] and 0 not in done.taken
    assert [a["decision"] for a in done.answers[0]] == ["decline"]
    assert [a["decision"] for a in done.answers[1]] == ["take"]
    # The accepted lists hold each step once (what a further restart serves).
    again = done.restarted(done.new_steps[-1].decision)  # type: ignore[arg-type]
    assert [len(v) for _, v in sorted(again.rolls.items())] == [2, 1]
    assert [len(v) for _, v in sorted(again.decisions.items())] == [1, 1]


def test_one_reaction_per_holder_in_the_run() -> None:
    responder = _responder()
    need = _asked(responder)
    snapshot, op, index = need.decision
    again = _dice().restarted(
        AcceptedDecision(snapshot, f"take:{KNIGHT_ID}", op, index)
    )
    again.holders = {}
    gamemaster, player = _requests(responder)
    with again.operation(0, False):
        again.roll_described("1d20", ATTACK)
        assert again.react(responder, gamemaster=gamemaster, player=player)
        again.roll_described("1d20", ATTACK)
        # Spent: not asked again in the run.
        assert not again.react(responder, gamemaster=gamemaster, player=player)


def test_the_sojourners_familiar_is_asked_on_a_shown_roll_only() -> None:
    mine = _responder(BURST, chooser=("character", ACTOR))
    gamemaster, player = _requests(mine)
    shown = _dice()
    with pytest.raises(PlayerInputRequired) as paused, shown.operation(0, False):
        shown.roll_described("1d20", ATTACK)
        shown.react(mine, gamemaster=gamemaster, player=player)
    assert not isinstance(paused.value, GameMasterDecisionRequired)
    assert paused.value.decision[0].chooser == "sojourner"

    hidden = _dice()
    with hidden.operation(0, True):
        hidden.roll_described("1d20", ATTACK)
        assert not hidden.react(mine, gamemaster=gamemaster, player=player)
    assert all(s.decision is None for s in hidden.new_steps)  # never asked
    [kept] = hidden.answers[0]
    assert (kept["decision"], kept["asked"]) == ("decline", False)


CHECK = RollRequest(
    purpose=RollPurpose.SKILL_CHECK,
    roller=("character", ACTOR),
    label="Athletics check",
    modifiers=(("Strength", 3, None),),
    dc=20,
)


def _burst(holder: str, chooser: tuple[str, str] | None) -> Any:
    return reaction_choices.Responder(
        holder=("creature", holder),
        name="Pip" if chooser else "Riddler",
        response=BURST,
        rollers=frozenset({("character", ACTOR)}),
        chooser=chooser,
        left=2,
        spend=(),
    )


def test_a_gamemaster_and_a_sojourner_holder_answer_one_die_through_a_pause() -> None:
    """One shown check answered by a GameMaster sphinx and the Sojourner's
    familiar (the engine's order: the GameMaster's first). The GameMaster is
    asked in the adjudication; the Sojourner is then paused with the faces
    and label only, never the GameMaster's holder, answer or a total; on
    resume each answer is replayed once, the die is drawn once, and both
    takes add (14 + 3 + 2 + 2)."""
    gm_id, mine_id = sorted((str(uuid4()), str(uuid4())))
    gm, mine = _burst(gm_id, None), _burst(mine_id, ("character", ACTOR))
    backend = _Backend(14)

    def run(dice: SequenceDice) -> DiceResult:
        dice.holders = {}
        dice.responders = (gm, mine)
        with dice.operation(0, False):
            return dice.roll_described("1d20", CHECK)

    dice = SequenceDice(
        backend=backend,
        sequence_id=SEQUENCE,
        actor=("character", ACTOR),
        player_rolls=False,
        gamemaster=True,
    )
    with pytest.raises(GameMasterDecisionRequired) as asked:
        run(dice)
    snapshot, op, index = asked.value.decision
    assert {o.option_id for o in snapshot.options} == {f"take:{gm_id}", "decline"}
    dice = dice.restarted(AcceptedDecision(snapshot, f"take:{gm_id}", op, index))
    with pytest.raises(PlayerInputRequired) as paused:
        run(dice)
    assert not isinstance(paused.value, GameMasterDecisionRequired)
    pending, op, index = paused.value.decision
    assert pending.chooser == "sojourner"
    dumped = json.dumps(pending.model_dump(mode="json"))
    assert gm_id not in dumped and gm.name not in dumped
    text = " ".join(
        (pending.prompt, *(o.player_visible_label for o in pending.options))
    )
    for leaked in ("total", "DC", "19", "21", "decline"):
        assert leaked not in text, (leaked, text)
    assert "Athletics check" in pending.prompt and "14" in pending.prompt
    dice = dice.restarted(AcceptedDecision(pending, f"take:{mine_id}", op, index))
    result = run(dice)
    assert backend.calls == 1 and result.chosen == 14 and result.bonus == 4
    assert [t.responder.holder[1] for t in dice.taken[0]] == [gm_id, mine_id]
    assert [(a["chooser"], a["decision"]) for a in dice.answers[0]] == [
        ("gamemaster", "take"),
        ("player", "take"),
    ]


def test_a_reaction_before_any_die_is_a_defect() -> None:
    responder = _responder()
    gamemaster, player = _requests(responder)
    dice = _dice()
    with dice.operation(0, False), pytest.raises(ActionSequenceIntegrityError):
        dice.react(responder, gamemaster=gamemaster, player=player)


def test_a_take_after_a_reroll_is_stated_once_on_the_standing_die() -> None:
    """A hidden save rolls a 1, Luck rerolls it (15), then the GameMaster's
    Burst takes +2. The replaced die's row keeps its facts as rolled; the
    take is stated once, on the reroll's row (the die as it stood)."""
    from afterworlds.pipeline.rpg import rerolls
    from afterworlds.pipeline.rpg.sequence import audit_rows
    from tests.pipeline.rpg.test_rerolls import (
        HERO,
        LUCK,
        Scripted,
        _ledger,
        _save,
    )
    from tests.pipeline.rpg.test_rerolls import (
        SEQUENCE as LEDGER,  # _ledger's events name this sequence
    )

    burst = reaction_choices.Responder(
        holder=("creature", KNIGHT_ID),
        name="Quill",
        response=BURST,
        rollers=frozenset({HERO}),
        chooser=None,
        left=None,
        spend=(),
    )
    gamemaster, player = _requests(burst)
    gamemaster = DecisionRequest(
        decider=("gamemaster", ""),
        prompt="gm",
        options=(
            DecisionOption(reaction_choices.option_id(burst), "Take", ()),
            DecisionOption(reaction_choices.DECLINE, "Decline", ()),
        ),
        source_refs=("s",),
    )
    holders = {HERO: rerolls.Holder(subject=HERO, luck=LUCK)}

    def run(dice: SequenceDice) -> bool:
        dice.holders = holders
        with dice.operation(0, True):
            dice.roll_described("1d20", _save())
            return dice.react(burst, gamemaster=gamemaster, player=player)

    first = SequenceDice(
        backend=Scripted(1, 15),
        sequence_id=LEDGER,
        actor=HERO,
        player_rolls=False,
        gamemaster=True,
    )
    with pytest.raises(GameMasterDecisionRequired) as needed:
        run(first)
    snapshot, op, index = needed.value.decision
    again = first.restarted(
        AcceptedDecision(snapshot, reaction_choices.option_id(burst), op, index)
    )
    assert run(again)
    record = again.claim_reactions(rerolls.claim(_record(), again, 0), 0)
    events = list(_ledger(again))
    carried = {
        "records": [{"operation_index": 0, "record": record.model_dump(mode="json")}]
    }
    events[-1] = events[-1].model_copy(
        update={"mechanical_provenance": json.dumps(carried)}
    )
    replaced, standing = audit_rows(tuple(events), uuid4())
    # The die Luck replaced: as rolled, no take on it.
    assert json.loads(replaced.raw_rolls_json) == [1]
    assert replaced.total == 1 + sum(
        m["value"] for m in json.loads(replaced.modifiers_json)
    )
    assert "reaction" not in replaced.modifiers_json
    # The die as it stood: its face and the take, stated once.
    assert json.loads(standing.raw_rolls_json) == [15]
    [stated] = json.loads(standing.modifiers_json)
    assert (stated["source_kind"], stated["value"]) == ("reaction", 2)
    assert standing.total == 17 and standing.outcome == "undetermined"


@pytest.mark.parametrize(
    ("takes", "face", "outcome"),
    [
        ((), 14, "success"),  # 17 hits AC 16 as rolled
        ((("ac_bonus", 2, "Parry", "k/Parry"),), 14, "failure"),  # misses AC 18
        ((("ac_bonus", 2, "Parry", "k/Parry"),), 20, "success"),  # natural 20
        ((("roll_bonus", 2, "Burst", "s/Burst"),), 11, "success"),  # 16 meets 16
    ],
)
def test_the_ledger_audit_reads_the_take(
    takes: tuple[tuple[str, int, str, str], ...], face: int, outcome: str
) -> None:
    from afterworlds.pipeline.rpg.sequence import _stated
    from afterworlds.pipeline.rpg.steps import build_snapshot

    request = (
        ATTACK
        if not takes or takes[0][0] == "ac_bonus"
        else RollRequest(
            purpose=RollPurpose.SAVING_THROW,
            roller=("character", ACTOR),
            label="Dexterity Save",
            modifiers=(("Dexterity", 3, None),),
            dc=16,
        )
    )
    if request is ATTACK:
        request = RollRequest(
            purpose=ATTACK.purpose,
            roller=ATTACK.roller,
            label=ATTACK.label,
            modifiers=ATTACK.modifiers,
            dc=ATTACK.dc,
            naturals=((20, "success"), (1, "failure")),
        )
    snapshot = build_snapshot(
        "1d20", request, sequence_id=SEQUENCE, operation=0, die=0, revision=1
    )
    payload = _roll_payload(
        AcceptedRoll(
            snapshot,
            DiceResult(expression="1d20", raw_rolls=(face,), chosen=face),
            ResolvedStepKind.AI_ROLL,
        ),
        gm_cheating=False,
    )
    total, judged = _as_answered(payload, takes)
    bonus = sum(a for k, a, _, _ in takes if k == "roll_bonus")
    assert total == face + 3 + bonus and judged == outcome
    assert UUID(str(snapshot.step_id))  # the die's own event is unchanged
    # The row explains itself: face + its own modifiers = its total, and a
    # raised AC is its DC.
    modifiers, dc = _stated(snapshot, takes)
    assert face + sum(m["value"] for m in modifiers) == total
    assert dc == 16 + sum(a for k, a, _, _ in takes if k == "ac_bonus")
