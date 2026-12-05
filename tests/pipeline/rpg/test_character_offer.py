"""The Sojourner's own Opportunity Attack on a GameMaster creature's move,
its parts (issue #211 M2b3c2, ADR-015b 15b-42 and 15b-45): where the move
leaves their character's reach, how the offer reads, whether the move goes
on after it, and the question and the attack resolved as one operation.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from uuid import uuid4

import pytest

from afterworlds.mapper import fixture
from afterworlds.models.dnd5e_state import (
    InitiativeEntry,
    ReadiedAction,
    ReadyResponse,
    ReadyTrigger,
    SubjectReference,
    TurnCoordination,
)
from afterworlds.models.enums import RollVisibility
from afterworlds.models.rpg import (
    CreatureMoveRef,
    DiceResult,
    ResolvedAdjudicationRecord,
    RollProposal,
    SheetEffect,
    SubjectRef,
)
from afterworlds.pipeline.rpg import reactions
from afterworlds.pipeline.rpg.creature_moves import reach_left
from afterworlds.pipeline.rpg.dice import DecisionRequest, RollRequest
from afterworlds.pipeline.rpg.models import PreflightGapError
from afterworlds.services.dnd5e_state import coordination
from tests.pipeline.rpg.test_creature_moves import (
    HERO,
    _away,
    _combat,
    _goblin,
    _ref,
    _yard,
)
from tests.pipeline.rpg.test_opportunity_attacks import _service
from tests.pipeline.rpg.test_weapon_attacks import CLUB, _attacker, _proposal

# -- where the move leaves the reach ------------------------------------------


def test_the_step_that_leaves_the_character_s_reach_is_found() -> None:
    goblin = _goblin()
    snap, mover, hero = _yard(goblin)
    reactor = (hero, _ref(HERO), HERO)
    left = reach_left(
        snap,
        mover=mover,
        travelled=_away("G8", "H8", "H9"),
        document=_combat(goblin),
        reactor=reactor,
    )
    assert left == (5, (0,))
    # Staying within 5 feet of F8 leaves nothing.
    assert (
        reach_left(
            snap,
            mover=mover,
            travelled=_away("G8", "G9"),
            document=_combat(goblin),
            reactor=reactor,
        )
        is None
    )


def test_a_character_who_can_t_react_is_not_asked() -> None:
    goblin = _goblin()
    snap, mover, hero = _yard(goblin)
    spent, _ = coordination.take_reaction(_combat(goblin), _ref(HERO))
    for document in (spent, TurnCoordination()):
        assert (
            reach_left(
                snap,
                mover=mover,
                travelled=_away("G8", "H8"),
                document=document,
                reactor=(hero, _ref(HERO), HERO),
            )
            is None
        )


# -- the offer ---------------------------------------------------------------


def test_an_offer_names_the_mover_s_token() -> None:
    target = _goblin()
    offer = _proposal(target, CLUB).model_copy(
        update={"reaction_to": reactions.offer_for(fixture.GOBLIN)}
    )
    assert offer.reaction_to == f"opportunity_attack:{fixture.GOBLIN}"
    assert reactions.is_offer(offer)
    assert not reactions.is_offer(_proposal(target, CLUB))


MOVER = SubjectRef(kind="creature", subject_id=uuid4())


def _hit(
    *effects: tuple[str, str, Any], outcome: str = "success"
) -> ResolvedAdjudicationRecord:
    return ResolvedAdjudicationRecord(
        check_label="Club attack",
        visibility=RollVisibility.SHOWN,
        expression="1d20+2",
        raw_rolls=(15,),
        modifiers_json="{}",
        total=17,
        outcome=outcome,
        sheet_effects=tuple(
            SheetEffect(
                target=target,
                operation=op,  # type: ignore[arg-type]
                value_json=json.dumps(value),
                subject_kind="creature",
                subject_id=MOVER.subject_id,
            )
            for target, op, value in effects
        ),
        source="ai",
        gm_cheating_at_roll=False,
    )


@pytest.mark.parametrize(
    ("record", "after_hit", "goes_on"),
    [
        (_hit(outcome="failure"), "stop", True),  # a miss changes nothing
        # A hit whose damage came to nothing is still a hit.
        (_hit(), "stop", False),
        (_hit(), "keep_going", True),
        (_hit(outcome="critical_success"), "stop", False),
        (_hit(("current_hp", "set", 3)), "keep_going", True),
        (_hit(("current_hp", "set", 3)), "stop", False),
        (_hit(("current_hp", "set", 0)), "keep_going", False),
        (
            _hit(("current_hp", "set", 3), ("conditions", "apply_condition", {})),
            "keep_going",
            False,
        ),
    ],
)
def test_whether_the_move_goes_on_after_the_attack(
    record: ResolvedAdjudicationRecord, after_hit: str, goes_on: bool
) -> None:
    assert reactions.move_goes_on(record, MOVER, after_hit) is goes_on


# -- the question and the attack, one operation -------------------------------


class _Asked:
    """A sequence's dice as the resolution sees them: one operation scope,
    the Sojourner's answer, and the attack's dice."""

    def __init__(self, choice: str, d20: int = 15, damage: int = 3) -> None:
        self.choice = choice
        self.d20, self.damage = d20, damage
        self.scopes: list[tuple[int, bool]] = []
        self.asked: list[DecisionRequest] = []
        self.rolled: list[str] = []

    @contextmanager
    def operation(self, index: int, hidden: bool) -> Iterator[None]:
        self.scopes.append((index, hidden))
        yield

    def decide(self, request: DecisionRequest) -> str:
        self.asked.append(request)
        return self.choice

    def roll(self, expression: str) -> DiceResult:
        raise AssertionError("every die is described")

    def roll_described(self, expression: str, request: RollRequest) -> DiceResult:
        self.rolled.append(expression)
        value = self.d20 if "d20" in expression else self.damage
        return DiceResult(expression=expression, raw_rolls=(value,), chosen=value)


def _paused_move(goblin: Any) -> ResolvedAdjudicationRecord:
    return ResolvedAdjudicationRecord(
        check_label="The goblin moves",
        visibility=RollVisibility.SHOWN,
        expression="",
        raw_rolls=(),
        modifiers_json="{}",
        total=0,
        outcome="undetermined",
        sheet_effects=(),
        source="ai",
        gm_cheating_at_roll=False,
        creature_move=CreatureMoveRef(
            mover=SubjectRef(kind="creature", subject_id=goblin.subject_id),
            token_id=fixture.GOBLIN,
            travelled=("G8",),
            movement_spent_ft=0,
            distance_ft=0,
            paused_by="trigger-1",
            ahead=("G8", "H8"),
        ),
    )


def _resolve_offer(
    dice: _Asked, after_hit: str | None, *, hp: int = 10
) -> ResolvedAdjudicationRecord:
    goblin = _goblin(hp=hp)
    hero = _attacker(CLUB)
    offer: RollProposal = _proposal(goblin, CLUB).model_copy(
        update={"reaction_to": reactions.offer_for(fixture.GOBLIN)}
    )
    service = _service(TurnCoordination(), [goblin])
    records = [_paused_move(goblin)]
    return service._offer(  # noqa: SLF001
        offer,
        after_hit,
        1,
        records,
        hero,
        {("creature", str(goblin.subject_id)): goblin},
        None,
        False,
        dice,  # type: ignore[arg-type]
        dice.operation,
    )


def test_letting_it_go_rolls_nothing_and_keeps_the_reaction() -> None:
    dice = _Asked(reactions.LET_GO)
    record = _resolve_offer(dice, "stop")
    [asked] = dice.asked
    assert asked.decider[0] == "character"
    assert [o.option_id for o in asked.options] == [
        reactions.TAKE_ATTACK,
        reactions.LET_GO,
    ]
    assert dice.rolled == []
    assert dice.scopes == [(1, False)]
    assert record.reaction is not None
    assert (record.reaction.taken, record.reaction.move_goes_on) == (False, True)
    assert record.reaction.trigger_id == "trigger-1"
    assert json.loads(record.modifiers_json)["operation"] == "decline_reaction"


def test_taking_it_rolls_the_attack_in_the_same_operation() -> None:
    dice = _Asked(reactions.TAKE_ATTACK, d20=18, damage=3)
    record = _resolve_offer(dice, "stop")
    assert dice.scopes == [(1, False)]
    assert dice.rolled and "d20" in dice.rolled[0]
    assert record.reaction is not None and record.reaction.taken
    assert record.outcome in ("success", "critical_success")
    # The goblin was hit and the GameMaster said it stops.
    assert record.reaction.move_goes_on is False


def test_a_miss_lets_the_move_go_on() -> None:
    dice = _Asked(reactions.TAKE_ATTACK, d20=1)
    record = _resolve_offer(dice, "stop")
    assert record.reaction is not None and record.reaction.taken
    assert record.outcome == "failure"
    assert record.reaction.move_goes_on is True


def test_an_offer_after_no_paused_move_is_a_preflight_gap() -> None:
    goblin = _goblin()
    hero = _attacker(CLUB)
    offer = _proposal(goblin, CLUB).model_copy(
        update={"reaction_to": reactions.offer_for(fixture.GOBLIN)}
    )
    service = _service(TurnCoordination(), [goblin])
    dice = _Asked(reactions.TAKE_ATTACK)
    with pytest.raises(PreflightGapError):
        service._offer(  # noqa: SLF001
            offer,
            None,
            0,
            [],
            hero,
            {},
            None,
            False,
            dice,  # type: ignore[arg-type]
            dice.operation,
        )
    assert dice.asked == []


# -- a readied action (issue #211 M2c, ADR-015b 15b-38, 15b-43) ---------------


def _held(hero: Any, goblin: Any, response: ReadyResponse) -> TurnCoordination:
    """The hero readied *response* on its turn; the goblin's turn is begun."""
    h = SubjectReference(kind="character", subject_id=hero.subject_id)
    g = SubjectReference(kind="creature", subject_id=goblin.subject_id)
    doc, _ = coordination.start_encounter(
        TurnCoordination(),
        (InitiativeEntry(subject=h, total=20), InitiativeEntry(subject=g, total=10)),
        encounter_id=uuid4(),
    )
    doc, _ = coordination.apply_edge(doc, "begin", h, begun_this_turn=False)
    doc, _ = coordination.ready(
        doc,
        ReadiedAction(
            reactor=h, trigger=ReadyTrigger(squares=("C5",)), response=response
        ),
    )
    doc, _ = coordination.apply_edge(doc, "end", h, begun_this_turn=True)
    doc, _ = coordination.apply_edge(doc, "begin", g, begun_this_turn=False)
    return doc


def _resolve_ready(
    dice: _Asked, offer: RollProposal, *, door: bool
) -> ResolvedAdjudicationRecord:
    goblin = _goblin()
    hero = _attacker(CLUB)
    response = (
        ReadyResponse(kind="close_door", door_id="gate")
        if door
        else ReadyResponse(kind="attack", weapon_item_id=CLUB.item_id)
    )
    document = _held(hero, goblin, response)
    service = _service(document, [goblin])
    if not door:
        offer = _proposal(goblin, CLUB).model_copy(
            update={"reaction_to": reactions.ready_offer_for(fixture.GOBLIN)}
        )
    return service._offer(  # noqa: SLF001
        offer,
        "keep_going",
        1,
        [_paused_move(goblin)],
        hero,
        {("creature", str(goblin.subject_id)): goblin},
        document,
        False,
        dice,  # type: ignore[arg-type]
        dice.operation,
    )


_SHUT = RollProposal(
    check_label="Shut the gate",
    subsystem_tag="interaction",
    operation="close_door",
    visibility=RollVisibility.SHOWN,
    reaction_to=reactions.ready_offer_for(fixture.GOBLIN),
)


def test_a_readied_door_is_asked_as_shut_or_hold() -> None:
    dice = _Asked(reactions.HOLD_READIED)
    record = _resolve_ready(dice, _SHUT, door=True)
    [asked] = dice.asked
    assert [o.option_id for o in asked.options] == [
        reactions.TAKE_READIED,
        reactions.HOLD_READIED,
    ]
    assert asked.source_refs == (reactions.READY_SOURCE,)
    assert "Shut the door" in asked.prompt
    assert dice.rolled == []
    assert record.reaction is not None
    assert (record.reaction.taken, record.reaction.move_goes_on) == (False, True)
    assert record.door_closed is None


def test_shutting_the_readied_door_rolls_nothing_and_the_move_goes_on() -> None:
    dice = _Asked(reactions.TAKE_READIED)
    record = _resolve_ready(dice, _SHUT, door=True)
    assert dice.rolled == []
    assert record.door_closed == "gate"
    assert record.reaction is not None
    assert (record.reaction.taken, record.reaction.move_goes_on) == (True, True)


def test_taking_the_readied_attack_rolls_it_and_follows_after_hit() -> None:
    dice = _Asked(reactions.TAKE_READIED, d20=18, damage=3)
    record = _resolve_ready(dice, _SHUT, door=False)
    [asked] = dice.asked
    assert "readied attack" in asked.prompt
    assert dice.rolled and "d20" in dice.rolled[0]
    assert record.reaction is not None and record.reaction.taken
    assert record.reaction.move_goes_on is True  # keep_going


def test_a_ready_offer_names_the_mover_s_token() -> None:
    assert reactions.ready_offer_for(fixture.GOBLIN) == f"ready:{fixture.GOBLIN}"
    assert reactions.is_offer(_SHUT)


@pytest.mark.parametrize(
    ("record", "goes_on"),
    [
        (_hit(), True),
        (_hit(outcome="critical_success"), True),
        (_hit(("current_hp", "set", 3)), True),
        # Knocked Prone, it still goes on, crawling if it must (15b-46).
        (_hit(("current_hp", "set", 3), ("conditions", "apply_condition", {})), True),
        (_hit(("current_hp", "set", 0)), False),
        (_hit(("death_state", "set", {"dead": True})), False),
    ],
)
def test_a_committed_move_goes_on_unless_the_hit_drops_it(
    record: ResolvedAdjudicationRecord, goes_on: bool
) -> None:
    """Issue #211 M2c3: a committed move keeps its route whatever the
    GameMaster would have chosen; only 0 Hit Points or death ends it."""
    assert reactions.committed_goes_on(record, MOVER) is goes_on
