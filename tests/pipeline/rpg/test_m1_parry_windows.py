"""CRD Issue 15d (#231 M1): one Parry per holder per legal window, across a
turn start inside one resolution (:func:`.reactions.renew_in_run`,
:func:`.reactions.post_roll_spent`).

SRD 5.2.1, Reactions: after taking one, a creature "can't take another one
until the start of its next turn". Reactive (Marilith, C27
``creature_reaction_allowance``): "one Reaction on every turn of combat".

The run: a Fighter's Club hits a Parry holder by exactly its AC on the
Fighter's turn, the Fighter ends it, a Giant Rat's turn begins and its Bite
hits the holder by exactly its AC. Resolved as the adjudication pass does
(every GameMaster ask restarts the run with the answer, no die redrawn):

* a Knight that parried the Club has no Reaction for the Bite (the Rat's
  turn start is not its own), so the Bite lands unasked;
* a Knight that declined is asked again;
* a Marilith that parried is asked again: the Rat's turn is another turn of
  combat, and the commit accepts that second take.
"""

from __future__ import annotations

from typing import Any
from uuid import uuid4

import pytest

from afterworlds.models.dnd5e_state import SubjectReference
from afterworlds.models.rpg import DiceResult
from afterworlds.pipeline.rpg import reactions
from afterworlds.pipeline.rpg.mastery import reference
from afterworlds.pipeline.rpg.models import GameMasterDecisionRequired
from afterworlds.pipeline.rpg.steps import AcceptedDecision, SequenceDice
from afterworlds.services.dnd5e_state import coordination
from tests.pipeline.rpg.test_creature_attacks import _bite
from tests.pipeline.rpg.test_m1_hit_reactions import (
    CLUB,
    KNIGHT,
    MARILITH,
    _encounter,
    _mastery_fighter,
    _parrying,
    _proposal,
)
from tests.pipeline.rpg.test_prose_holds import _turn_edge
from tests.pipeline.rpg.test_weapon_attacks import _creature


class _Faces:
    """Backend dice: each d20 is scripted to hit the holder's AC exactly;
    any other die shows 1."""

    def __init__(self) -> None:
        self.d20: list[int] = []
        self.drawn: list[str] = []

    def roll(self, expression: str) -> DiceResult:
        self.drawn.append(expression)
        face = self.d20.pop(0) if "d20" in expression else 1
        return DiceResult(expression=expression, raw_rolls=(face,), chosen=face)


def _service(document: Any, *subjects: Any) -> Any:
    from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
    from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
    from afterworlds.services.dnd5e_state.coordination import StoredCoordination
    from tests.pipeline.rpg.test_adjudication_service import _STORY_ID

    by_id = {str(s.subject_id): s for s in subjects}
    return RpgAdjudicationPassService(
        adapter=D20RulesSystemAdapter(),
        subject_loader=lambda _story, ref: by_id[str(ref.subject_id)],
        coordination_loader=lambda _story: StoredCoordination(_STORY_ID, 1, document),
        bounded_loader=lambda _story, _ref: [],
        aura_loader=lambda _story: [],
    )


#: The Fighter's Club (+1) and the Giant Rat's Bite (+5) to hit.
CLUB_BONUS, BITE_BONUS = 1, 5


def _cast(holder_template: str) -> tuple[Any, Any, Any]:
    """(the Fighter, the holder, the Giant Rat)."""
    fighter = _mastery_fighter(items=(CLUB,))
    return fighter, _parrying(holder_template), _creature("animals.giant_rat", hp=7)


def _run(
    holder_template: str,
    answers: list[str],
    ac: int | None = None,
    *,
    cast: tuple[Any, Any, Any] | None = None,
    done: tuple[Any, ...] = (),
    checkpoint: bool = False,
) -> tuple[list[Any], list[Any], Any, Any]:
    """(the GameMaster's questions, the records, the holder): the Club, the
    Fighter's end, the Rat's begin and its Bite, each attack hitting *ac*
    exactly (``None``: both miss, which reads the AC). *answers*: ``take``
    or ``decline``, in the order asked.

    *done*: records of the operations already resolved, prefilled and the
    run's reacted set seeded from their takes as ``sequence._replay`` builds
    a later run. *checkpoint*: those were delivered (15b-50), so the state
    read already holds the take and the turn edges."""
    from tests.pipeline.rpg.test_adjudication_service import _STORY_ID

    fighter, holder, rat = cast or _cast(holder_template)
    document = _encounter(fighter, rat, holder, spent=rat)
    if checkpoint:
        every_turn = reactions.per_turn_holder(holder)
        document, _ = coordination.react(document, _ref(holder), every_turn=every_turn)
        document, _ = coordination.apply_edge(
            document, "end", reference(fighter), begun_this_turn=True
        )
        document, _ = coordination.apply_edge(
            document, "begin", _ref(rat), begun_this_turn=False
        )
    delivered = len(done) if checkpoint else 0
    service = _service(document, fighter, rat, holder)
    proposals = [
        _proposal(holder, CLUB),
        _turn_edge("end_turn", fighter),
        _turn_edge("begin_turn", rat),
        _bite(rat, holder, target_within_5_feet=True),
    ]
    prepared = service.prepare_turn(
        _STORY_ID, fighter, proposals, decisions=True, delivered=delivered
    )
    backend = _Faces()
    # A restarted run serves the dice already drawn; only new ones pop.
    faces = [1, 1] if ac is None else [ac - CLUB_BONUS, ac - BITE_BONUS]
    backend.d20 = faces[1 if done else 0 :]
    asked: list[Any] = []
    dice = SequenceDice(
        backend=backend,
        sequence_id=uuid4(),
        actor=("character", str(fighter.subject_id)),
        player_rolls=False,
        gamemaster=True,
        _reacted={(r.kind, str(r.subject_id)) for d in done for r in d.reactions_taken},
    )
    for _ in range(len(answers) + 1):
        records: list[Any] = list(done)
        try:
            service.resolve_turn(prepared, False, dice, records, delivered=delivered)
            return asked, records, holder, document
        except GameMasterDecisionRequired as need:
            snapshot, op, index = need.decision
            asked.append(need.question)
            answer = answers.pop(0)
            option = f"take:{holder.subject_id}" if answer == "take" else answer
            dice = dice.restarted(AcceptedDecision(snapshot, option, op, index))
    raise AssertionError("more GameMaster questions than answers")


@pytest.mark.parametrize("checkpoint", [False, True], ids=["replay", "checkpoint"])
@pytest.mark.parametrize("template", [KNIGHT, MARILITH])
def test_a_later_run_keeps_the_club_take_and_the_window(
    template: str, checkpoint: bool
) -> None:
    """The Bite resolved on a later run, the Club take and the Rat's turn
    start already resolved (a replay's prefilled records, or a delivery
    checkpoint's state read): the Knight stays spent, the Marilith's
    Reactive gives it the Rat's turn (PR262 P1, C27)."""
    ac = _ac(template)
    cast = _cast(template)
    _, first, holder, _ = _run(template, ["take", "take"], ac, cast=cast)
    assert [r.subject_id for r in first[0].reactions_taken] == [holder.subject_id]
    asked, records, _, _ = _run(
        template, ["take"], ac, cast=cast, done=tuple(first[:3]), checkpoint=checkpoint
    )
    bite = records[3]
    if template == KNIGHT:
        assert (asked, bite.outcome, bite.reactions_taken) == ([], "success", ())
    else:
        assert [q["roll"]["label"] for q in asked] == ["Bite attack"]
        assert bite.outcome == "failure"
        assert [r.subject_id for r in bite.reactions_taken] == [holder.subject_id]


def _ref(holder: Any) -> SubjectReference:
    return SubjectReference(kind="creature", subject_id=holder.subject_id)


def _ac(template: str) -> int:
    _, records, _, _ = _run(template, [])
    assert [r.outcome for r in records if r.dc is not None] == ["failure"] * 2
    return int(records[0].dc)


def _attacks(records: list[Any]) -> list[Any]:
    return [r for r in records if r.dc is not None]


def test_a_knight_that_parried_has_no_reaction_on_another_s_turn() -> None:
    """Not its own turn start: the Bite lands unasked, nothing spent twice."""
    asked, records, knight, _ = _run(KNIGHT, ["take"], _ac(KNIGHT))
    assert [q["reaction"] for q in asked] == ["Parry"]
    club, bite = _attacks(records)
    assert (club.outcome, bite.outcome) == ("failure", "success")
    assert [r.subject_id for r in club.reactions_taken] == [knight.subject_id]
    assert (
        bite.reactions_taken == () and "reaction_decisions" not in bite.modifiers_json
    )


def test_a_knight_that_declined_is_asked_again() -> None:
    asked, records, _, _ = _run(KNIGHT, ["decline", "decline"], _ac(KNIGHT))
    assert [q["roll"]["label"] for q in asked] == ["Club attack", "Bite attack"]
    assert [r.outcome for r in _attacks(records)] == ["success", "success"]


def test_a_marilith_that_parried_is_asked_again_on_the_next_turn_of_combat() -> None:
    """Reactive renews at the Rat's turn start (the delivered commit:
    tests/pipeline/orchestrator/test_parry_window_turns.py)."""
    asked, records, marilith, _ = _run(MARILITH, ["take", "take"], _ac(MARILITH))
    assert len(asked) == 2
    club, bite = _attacks(records)
    assert (club.outcome, bite.outcome) == ("failure", "failure")
    for record in (club, bite):
        assert [r.subject_id for r in record.reactions_every_turn] == [
            marilith.subject_id
        ]


@pytest.mark.parametrize("template", [KNIGHT, MARILITH])
@pytest.mark.parametrize("own", [True, False], ids=["own-turn", "another-s-turn"])
def test_a_turn_start_renews_in_the_run_exactly_where_the_commit_would(
    template: str, own: bool
) -> None:
    """A holder that took its Reaction in the Fighter's turn: its own turn
    start gives it back (SRD 5.2.1, Reactions); another's turn start gives
    it back only under Reactive's typed allowance (C27)."""
    fighter = _mastery_fighter(items=(CLUB,))
    holder = _parrying(template)
    rat = _creature("animals.giant_rat", hp=7)
    first = [fighter, holder, rat] if own else [fighter, rat, holder]
    document = _encounter(*first, spent=rat)
    per_turn = reactions.per_turn_holder(holder)
    assert per_turn is (template == MARILITH)
    document, _ = coordination.react(document, _ref(holder), every_turn=per_turn)
    document, _ = coordination.apply_edge(
        document, "end", reference(fighter), begun_this_turn=True
    )
    starting = holder if own else rat
    document, _ = coordination.apply_edge(
        document, "begin", _ref(starting), begun_this_turn=False
    )
    key = ("creature", str(holder.subject_id))
    dice = SequenceDice(
        backend=_Faces(),
        sequence_id=uuid4(),
        actor=("character", str(fighter.subject_id)),
        player_rolls=False,
        _reacted={key},
    )
    subjects = {("creature", str(s.subject_id)): s for s in (holder, rat)}
    reactions.renew_in_run(dice, document, subjects)
    assert (key in dice._reacted) is not (own or per_turn)  # noqa: SLF001


@pytest.mark.parametrize("every_turn", [True, False], ids=["reactive", "ordinary"])
def test_a_take_folded_in_the_run_keeps_a_ready_only_under_reactive(
    every_turn: bool,
) -> None:
    """The run folds a record's take as the commit does: a per-turn
    holder's Parry keeps its Ready for a later turn, an ordinary Reaction
    ends it (rules glossary, Ready; Reactive; 15b-43)."""
    from types import SimpleNamespace

    from afterworlds.models.rpg import SubjectRef
    from tests.pipeline.rpg.test_m1_reactive import _fight

    marilith = _creature(MARILITH, hp=200)
    document = _fight(marilith, spent=None, ready=True)
    assert document.encounter is not None
    [held] = document.encounter.readied
    by = SubjectRef(kind="creature", subject_id=held.reactor.subject_id)
    record = SimpleNamespace(
        reactions_taken=(by,), reactions_every_turn=(by,) if every_turn else ()
    )
    after = reactions.post_roll_spent(document, record)  # type: ignore[arg-type]
    assert after.encounter is not None
    assert coordination.reaction_spent(after, held.reactor)
    assert after.encounter.readied == ((held,) if every_turn else ())
