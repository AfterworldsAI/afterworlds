"""The GameMaster's Opportunity Attack decisions (issue #211 M2b, ADR-015b
15b-42 and 15b-44).

Code checks the triggers on the move (``test_reactions``); the GameMaster
takes or declines each, in the same adjudication. A taken attack spends the
reactor's Reaction, not an action; one that changes the mover stops the
move, and the later decisions lapse. The mill yard: the hero passes a goblin
warrior at G8.
"""

from __future__ import annotations

import json
from typing import Any
from uuid import uuid4

import pytest

from afterworlds.ingestion.mechanical.representation import ConditionKind
from afterworlds.mapper import fixture
from afterworlds.mapper.models import Token
from afterworlds.models.dnd5e_state import (
    InitiativeEntry,
    SubjectReference,
    TurnCoordination,
)
from afterworlds.models.enums import DiceHandling, RollVisibility
from afterworlds.models.rpg import RollProposal
from afterworlds.pipeline.rpg import reactions
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.models import PlayerInputRequired
from afterworlds.pipeline.rpg.reactions import OpportunityTrigger
from afterworlds.pipeline.rpg.service import (
    RpgAdjudicationPassService,
    _can_continue,
)
from afterworlds.pipeline.rpg.steps import AcceptedDecision, SequenceDice
from afterworlds.services.dnd5e_state import coordination
from afterworlds.services.dnd5e_state.coordination import StoredCoordination
from afterworlds.services.dnd5e_state.turn import TurnCreature, advanced
from tests.pipeline.rpg.test_adjudication_service import (
    _STORY_ID,
    _TURN_ID,
    _FakeProvider,
    _make_assembled,
    _make_session,
)
from tests.pipeline.rpg.test_movement_conditions import _with
from tests.pipeline.rpg.test_reactions import GOBLIN_TEMPLATE, PAST
from tests.pipeline.rpg.test_weapon_attacks import _attacker, _creature, _dice

HERO = _attacker()


def _ref(subject: Any) -> dict[str, str]:
    kind = "creature" if isinstance(subject, TurnCreature) else "character"
    return {"kind": kind, "subject_id": str(subject.subject_id)}


def _reference(subject: Any) -> SubjectReference:
    return SubjectReference.model_validate(_ref(subject))


def _strike(goblin: TurnCreature, trigger: str, **over: Any) -> dict[str, Any]:
    selection = {
        "attacker": _ref(goblin),
        "entry": "Scimitar",
        "target": _ref(HERO),
        "range": "within_reach",
        "cover": "none",
        "attacker_light": "bright",
        "target_light": "bright",
        **over,
    }
    return {
        "check_label": "The goblin slashes as the hero passes",
        "subsystem_tag": "attack",
        "visibility": RollVisibility.SHOWN.value,
        "operation": "creature_attack",
        "creature_attack": selection,
        "reaction_to": trigger,
    }


def _decline(goblin: TurnCreature, trigger: str) -> dict[str, Any]:
    return {
        "check_label": "The goblin holds back",
        "subsystem_tag": "reaction",
        "visibility": RollVisibility.SHOWN.value,
        "operation": "decline_reaction",
        "subject": _ref(goblin),
        "reaction_to": trigger,
    }


def _end_turn() -> dict[str, Any]:
    return {
        "check_label": "Turn ends",
        "subsystem_tag": "turn",
        "visibility": RollVisibility.SHOWN.value,
        "operation": "end_turn",
        "subject": _ref(HERO),
    }


def _document(*goblins: TurnCreature) -> TurnCoordination:
    """Combat with the hero first and its turn begun."""
    hero = _reference(HERO)
    order = (
        InitiativeEntry(subject=hero, total=20),
        *(
            InitiativeEntry(subject=_reference(g), total=10 - n)
            for n, g in enumerate(goblins)
        ),
    )
    doc, _ = coordination.start_encounter(
        TurnCoordination(), order, encounter_id=uuid4()
    )
    doc, _ = coordination.apply_edge(doc, "begin", hero, begun_this_turn=False)
    return doc


def _triggers(
    document: TurnCoordination, *goblins: TurnCreature, route: Any = PAST
) -> tuple[OpportunityTrigger, ...]:
    refs = fixture.FixtureRefs(
        hero_ref=f"character:{HERO.subject_id}",
        goblin_ref=f"creature:{goblins[0].subject_id}",
    )
    snap = fixture.build(refs, with_hidden=False)
    creatures = {fixture.GOBLIN: goblins[0]}
    if len(goblins) > 1:
        token = Token(
            token_id="goblin-2",
            glyph="G",
            ref=f"creature:{goblins[1].subject_id}",
            side="hostile",
            square=(2, 8),
        )
        snap = snap.model_copy(update={"tokens": (*snap.tokens, token)})
        creatures["goblin-2"] = goblins[1]
    return reactions.opportunity_triggers(
        snap,
        mover_token=fixture.HERO,
        mover=HERO,
        travelled=route,
        disengage=False,
        document=document,
        creatures=creatures,
    )


def _adjudicate(
    document: TurnCoordination,
    goblins: list[TurnCreature],
    proposals: list[dict[str, Any]],
    triggers: tuple[OpportunityTrigger, ...],
    dice: Any,
    *,
    handling: DiceHandling = DiceHandling.AI_ROLLS,
    sequences: bool = False,
) -> Any:
    return _service(document, goblins).adjudicate(
        _make_assembled(),
        _make_session(handling),
        HERO,
        dice,
        provider=_FakeProvider(proposals),
        story_id=_STORY_ID,
        originating_turn_id=_TURN_ID,
        sequences=sequences,
        triggers=triggers,
    )


def _service(
    document: TurnCoordination, goblins: list[TurnCreature]
) -> RpgAdjudicationPassService:
    by_key = {("creature", str(g.subject_id)): g for g in goblins}
    return RpgAdjudicationPassService(
        adapter=D20RulesSystemAdapter(),
        subject_loader=lambda _story, ref: by_key[(ref.kind, str(ref.subject_id))],
        coordination_loader=lambda _story: StoredCoordination(_STORY_ID, 2, document),
        bounded_loader=lambda _story, _ref: [],
        aura_loader=lambda _story: [],
    )


def _replay(
    document: TurnCoordination,
    goblins: list[TurnCreature],
    start: Any,
    dice: Any,
    option: str,
    *,
    unreached: frozenset[str] = frozenset(),
) -> tuple[list[Any], Any]:
    """Resume a paused Turn the way its sequence does: the dice it drew are
    served back, the pending decision is answered with *option*, and any
    later creature die comes from *dice*. Returns the records and the next
    pause, if any. *unreached* are the later triggers the move can't reach
    (issue #211 M2b3)."""
    service = _service(document, goblins)
    prepared = service.prepare_turn(_STORY_ID, HERO, list(start.proposals))
    snapshot, op, index = start.pause.decision
    rolls: dict[int, list[Any]] = {}
    for step in start.steps:
        if step.roll is not None:
            rolls.setdefault(step.operation, []).append(step.roll)
    sequence = SequenceDice(
        backend=dice,
        sequence_id=start.sequence_id,
        actor=("character", str(HERO.subject_id)),
        player_rolls=start.player_rolls,
        rolls=rolls,
        accept=AcceptedDecision(snapshot, option, op, index),
    )
    records = list(start.records)
    try:
        service.resolve_turn(prepared, False, sequence, records, unreached=unreached)
    except PlayerInputRequired as pause:
        return records, pause
    return records, None


def _refused(kind: RefusalKind, *args: Any) -> str:
    dice = _dice((18,), (3,))
    with pytest.raises(AdjudicationRefusal) as caught:
        _adjudicate(*args, dice)
    assert caught.value.kind is kind, caught.value
    assert dice.calls == []
    return caught.value.detail


def _goblin() -> TurnCreature:
    return _creature(GOBLIN_TEMPLATE, hp=10)


def test_a_hit_stops_the_move_and_spends_the_goblin_s_reaction() -> None:
    """With no sequence to ask in, a hit that changes the mover stops the
    move where it was made (M2b1)."""
    goblin = _goblin()
    document = _document(goblin)
    [trigger] = _triggers(document, goblin)
    dice = _dice((18,), (3,))
    result = _adjudicate(
        document, [goblin], [_strike(goblin, trigger.trigger_id)], (trigger,), dice
    )
    assert dice.calls == ["1d20", "1d6"]
    assert result.sequence is None
    [record] = result.proposals
    assert record.outcome == "success"
    assert record.reaction is not None and record.reaction.taken
    assert record.reaction.reactor.subject_id == goblin.subject_id
    # A Reaction, not the goblin's action.
    assert record.turn_uses == ()
    assert result.stopped_by == trigger.trigger_id


@pytest.mark.parametrize("handling", [DiceHandling.AI_ROLLS, DiceHandling.PLAYER_ROLLS])
def test_after_a_hit_the_sojourner_is_asked_to_keep_going(
    handling: DiceHandling,
) -> None:
    """ADR-015b 15b-45: the hit changed the hero, who can still move, so the
    move pauses at the interruption point for the Sojourner's choice. The
    goblin's dice are drawn and kept, and the hit is this Turn's result: a
    delivery checkpoint narrates and applies it (15b-50)."""
    goblin = _goblin()
    document = _document(goblin)
    [trigger] = _triggers(document, goblin)
    dice = _dice((18,), (3,))
    result = _adjudicate(
        document,
        [goblin],
        [_strike(goblin, trigger.trigger_id)],
        (trigger,),
        dice,
        handling=handling,
        sequences=True,
    )
    assert dice.calls == ["1d20", "1d6"]
    start = result.sequence
    assert start is not None and result.proposals == start.records
    assert result.stopped_by == trigger.trigger_id
    [hit] = start.records
    assert hit.reaction is not None and hit.reaction.taken
    snapshot, op, index = start.pause.decision
    assert (op, index) == (0, 0)
    assert "The goblin slashes as the hero passes hit you" in snapshot.prompt
    assert [o.option_id for o in snapshot.options] == ["keep_going", "stop"]
    assert snapshot.source_rule_refs == (reactions.KEEP_GOING_SOURCE,)
    narrated, asked = result.writer_views
    # #231 M1: the checkpoint tells the hero (the acting character) its hit.
    assert narrated == D20RulesSystemAdapter().to_writer_view(hit, HERO.subject_id)
    assert "You took" in narrated.player_facing_summary, narrated
    assert asked.player_facing_summary.startswith("Decision needed:")


def _two_goblins() -> tuple[Any, ...]:
    first, second = _goblin(), _goblin()
    document = _document(first, second)
    route = ((5, 7), (4, 7), (3, 7), (2, 7), (1, 6))
    found = _triggers(document, first, second, route=route)
    proposals = [
        _strike(first, found[0].trigger_id),
        _strike(second, found[1].trigger_id),
        _end_turn(),
    ]
    return first, second, document, found, proposals


def test_keeping_going_meets_the_next_goblin_and_stopping_lapses_it() -> None:
    first, second, document, found, proposals = _two_goblins()
    result = _adjudicate(
        document,
        [first, second],
        proposals,
        found,
        _dice((18,), (3,)),
        sequences=True,
    )
    start = result.sequence
    assert start is not None and result.stopped_by == found[0].trigger_id
    # Keep going: the second goblin's attack resolves; it misses, so the
    # move and the Turn run to the end.
    later = _dice((2,))
    records, pause = _replay(document, [first, second], start, later, "keep_going")
    assert pause is None and later.calls == ["1d20"]
    hit, missed, ended = records
    assert missed.outcome == "failure" and missed.reaction is not None
    assert ended.turn_edge is not None and ended.turn_edge.kind == "end"
    mover = _reference(HERO)
    assert reactions.stopped_by(records, mover, {0}) is None
    # Stop: the second goblin's decision and end_turn lapse, as after an
    # M2b1 hit.
    records, pause = _replay(document, [first, second], start, _dice((2,)), "stop")
    assert pause is None
    for record in records[1:]:
        assert json.loads(record.modifiers_json).get("lapsed") == "not_triggered"
    assert reactions.stopped_by(records, mover) == found[0].trigger_id


def test_a_second_hit_after_keeping_going_asks_again_unless_it_drops_them() -> None:
    first, second, document, found, proposals = _two_goblins()
    start = _adjudicate(
        document,
        [first, second],
        proposals,
        found,
        _dice((18,), (1,)),
        sequences=True,
    ).sequence
    # The hero (7 Hit Points) is at 4 after the first hit.
    records, pause = _replay(
        document, [first, second], start, _dice((18,), (1,)), "keep_going"
    )
    assert pause is not None and pause.decision is not None
    _, op, index = pause.decision
    assert (op, index) == (1, 0)
    assert len(records) == 2 and records[1].reaction is not None
    # A second hit that drops them to 0 ends the move there, no question.
    records, pause = _replay(
        document, [first, second], start, _dice((18,), (6,)), "keep_going"
    )
    assert pause is None
    mover = _reference(HERO)
    assert reactions.stopped_by(records, mover, {0}) == found[1].trigger_id
    assert json.loads(records[2].modifiers_json).get("lapsed") == "not_triggered"


def _resumed(
    document: TurnCoordination,
    goblins: list[TurnCreature],
    start: Any,
    dice: Any,
    option: str,
) -> tuple[list[Any], Any]:
    """:func:`_replay` after the announce Turn's delivery checkpoint
    (ADR-015b 15b-50): the state read holds its hit and its Reaction."""
    hit = start.records
    mover, _ = advanced(HERO, {}, tuple(e for r in hit for e in r.sheet_effects))
    for record in hit:
        assert record.reaction is not None and record.reaction.taken
        document, _ = coordination.take_reaction(
            document, SubjectReference.model_validate(_ref(goblins[0]))
        )
    service = _service(document, goblins)
    with pytest.raises(AdjudicationRefusal, match="Reaction"):
        # Spent again, the goblin's Reaction would be refused.
        service.prepare_turn(_STORY_ID, mover, list(start.proposals))
    delivered = len(hit)
    prepared = service.prepare_turn(
        _STORY_ID, mover, list(start.proposals), delivered=delivered
    )
    snapshot, op, index = start.pause.decision
    sequence = SequenceDice(
        backend=dice,
        sequence_id=start.sequence_id,
        actor=("character", str(HERO.subject_id)),
        player_rolls=start.player_rolls,
        accept=AcceptedDecision(snapshot, option, op, index),
    )
    records = list(hit)
    try:
        service.resolve_turn(prepared, False, sequence, records, delivered=delivered)
    except PlayerInputRequired as pause:
        return records, pause
    assert sequence.accept is None  # the answer was replayed
    return records, None


@pytest.mark.parametrize("second_damage", [1, 6])
def test_a_checkpointed_hit_is_neither_spent_nor_folded_again(
    second_damage: int,
) -> None:
    """ADR-015b 15b-50: the announce Turn applied the first goblin's hit and
    spent its Reaction. Resuming from that state, the hit is not folded a
    second time and its Reaction is not spent again: the second goblin's
    attack meets the hero as the first left them, exactly as when nothing
    was applied before the end."""
    first, second, document, found, proposals = _two_goblins()
    start = _adjudicate(
        document,
        [first, second],
        proposals,
        found,
        _dice((18,), (1,)),
        sequences=True,
    ).sequence
    assert start is not None and len(start.records) == 1
    expected = _replay(
        document, [first, second], start, _dice((18,), (second_damage,)), "keep_going"
    )
    got = _resumed(
        document, [first, second], start, _dice((18,), (second_damage,)), "keep_going"
    )
    assert got[0] == expected[0]
    assert (got[1] is None) == (expected[1] is None)
    if got[1] is not None:
        assert got[1].decision[1:] == expected[1].decision[1:] == (1, 0)


def test_a_later_attack_the_move_cannot_reach_lapses_before_its_die() -> None:
    """Issue #211 M2b3: keeping going, the move can't reach the second
    goblin's trigger (the hit before it left too little movement). Its
    attack lapses with no die drawn and no Reaction spent; the Turn runs on
    to its end."""
    first, second, document, found, proposals = _two_goblins()
    start = _adjudicate(
        document,
        [first, second],
        proposals,
        found,
        _dice((18,), (3,)),
        sequences=True,
    ).sequence
    assert start is not None
    later = _dice((20,))
    records, pause = _replay(
        document,
        [first, second],
        start,
        later,
        "keep_going",
        unreached=frozenset({found[1].trigger_id}),
    )
    assert pause is None and later.calls == []
    _, lapsed, ended = records
    assert json.loads(lapsed.modifiers_json).get("lapsed") == "not_triggered"
    assert lapsed.reaction is None and lapsed.raw_rolls == ()
    assert ended.turn_edge is not None and ended.turn_edge.kind == "end"


def test_stopping_after_a_checkpointed_hit_lapses_the_rest() -> None:
    first, second, document, found, proposals = _two_goblins()
    start = _adjudicate(
        document,
        [first, second],
        proposals,
        found,
        _dice((18,), (3,)),
        sequences=True,
    ).sequence
    records, pause = _resumed(document, [first, second], start, _dice((20,)), "stop")
    assert pause is None
    for record in records[1:]:
        assert json.loads(record.modifiers_json).get("lapsed") == "not_triggered"
    assert reactions.stopped_by(records, _reference(HERO)) == found[0].trigger_id


def test_no_question_when_the_mover_can_no_longer_move() -> None:
    """15b-45: with no Hit Points or no Speed left, the move ends there
    without a question."""
    assert _can_continue(HERO)
    state = HERO.stored.state
    down = state.hit_points.model_copy(update={"current": 0})  # type: ignore[union-attr]
    assert not _can_continue(_attacker(hit_points=down))
    assert not _can_continue(_with(ConditionKind.GRAPPLED))
    # Prone still crawls: it may keep going.
    assert _can_continue(_with(ConditionKind.PRONE))


def test_a_miss_lets_the_move_carry_on() -> None:
    goblin = _goblin()
    document = _document(goblin)
    [trigger] = _triggers(document, goblin)
    dice = _dice((2,))
    result = _adjudicate(
        document, [goblin], [_strike(goblin, trigger.trigger_id)], (trigger,), dice
    )
    [record] = result.proposals
    assert record.outcome == "failure" and record.reaction is not None
    assert result.stopped_by is None


def test_a_declined_attack_rolls_nothing_and_keeps_the_reaction() -> None:
    goblin = _goblin()
    document = _document(goblin)
    [trigger] = _triggers(document, goblin)
    dice = _dice((18,))
    result = _adjudicate(
        document, [goblin], [_decline(goblin, trigger.trigger_id)], (trigger,), dice
    )
    assert dice.calls == []
    [record] = result.proposals
    assert record.reaction is not None and not record.reaction.taken
    assert record.raw_rolls == () and record.sheet_effects == ()
    assert json.loads(record.modifiers_json)["reaction_to"] == trigger.trigger_id
    assert result.stopped_by is None


def test_after_a_hit_the_later_decisions_lapse_and_the_turn_is_not_ended() -> None:
    first, second = _goblin(), _goblin()
    document = _document(first, second)
    route = ((5, 7), (4, 7), (3, 7), (2, 7), (1, 6))
    found = _triggers(document, first, second, route=route)
    assert [t.token_id for t in found] == [fixture.GOBLIN, "goblin-2"]
    dice = _dice((18,), (3,))
    # Proposed out of order: code puts them in the move's order, end_turn last.
    proposals = [
        _end_turn(),
        _strike(second, found[1].trigger_id),
        _strike(first, found[0].trigger_id),
    ]
    result = _adjudicate(document, [first, second], proposals, found, dice)
    # Only the first goblin's attack rolled.
    assert dice.calls == ["1d20", "1d6"]
    hit, lapsed, ended = result.proposals
    assert hit.reaction is not None and hit.reaction.reactor.subject_id == (
        first.subject_id
    )
    for record in (lapsed, ended):
        assert json.loads(record.modifiers_json).get("lapsed") == "not_triggered"
        assert record.reaction is None and record.turn_edge is None
        assert record.raw_rolls == ()
    assert result.stopped_by == found[0].trigger_id


def test_with_no_hit_every_decision_resolves_and_the_turn_ends() -> None:
    first, second = _goblin(), _goblin()
    document = _document(first, second)
    route = ((5, 7), (4, 7), (3, 7), (2, 7), (1, 6))
    found = _triggers(document, first, second, route=route)
    proposals = [
        _decline(first, found[0].trigger_id),
        _strike(second, found[1].trigger_id),
        _end_turn(),
    ]
    result = _adjudicate(document, [first, second], proposals, found, _dice((2,)))
    declined, missed, ended = result.proposals
    assert declined.reaction is not None and not declined.reaction.taken
    assert missed.outcome == "failure"
    assert ended.turn_edge is not None and ended.turn_edge.kind == "end"
    assert result.stopped_by is None


def test_every_trigger_needs_exactly_one_decision() -> None:
    goblin = _goblin()
    document = _document(goblin)
    [trigger] = _triggers(document, goblin)
    detail = _refused(RefusalKind.INVALID_SELECTION, document, [goblin], [], (trigger,))
    assert trigger.trigger_id in detail
    twice = [_decline(goblin, trigger.trigger_id), _strike(goblin, trigger.trigger_id)]
    _refused(RefusalKind.INVALID_SELECTION, document, [goblin], twice, (trigger,))
    unknown = [_decline(goblin, "opportunity_attack:nobody")]
    _refused(RefusalKind.INVALID_SELECTION, document, [goblin], unknown, (trigger,))


@pytest.mark.parametrize(
    "over",
    [
        {"entry": "Shortbow"},
        {"range": "within_normal_range"},
        {"multiattack": True},
    ],
)
def test_an_opportunity_attack_is_one_listed_melee_attack_in_reach(
    over: dict[str, Any],
) -> None:
    goblin = _goblin()
    document = _document(goblin)
    [trigger] = _triggers(document, goblin)
    _refused(
        RefusalKind.INVALID_SELECTION,
        document,
        [goblin],
        [_strike(goblin, trigger.trigger_id, **over)],
        (trigger,),
    )


def test_only_the_reactor_attacks_and_only_the_mover() -> None:
    goblin, other = _goblin(), _goblin()
    document = _document(goblin, other)
    [trigger] = _triggers(document, goblin)
    by_other = _strike(goblin, trigger.trigger_id, attacker=_ref(other))
    _refused(
        RefusalKind.INVALID_SELECTION, document, [goblin, other], [by_other], (trigger,)
    )
    at_other = _strike(goblin, trigger.trigger_id, target=_ref(other))
    _refused(
        RefusalKind.INVALID_SELECTION, document, [goblin, other], [at_other], (trigger,)
    )
    declined_by_other = _decline(other, trigger.trigger_id)
    _refused(
        RefusalKind.INVALID_SELECTION,
        document,
        [goblin, other],
        [declined_by_other],
        (trigger,),
    )


def test_acting_after_an_interrupted_move_waits_for_a_later_turn() -> None:
    goblin = _goblin()
    document = _document(goblin)
    [trigger] = _triggers(document, goblin)
    swing = _strike(goblin, trigger.trigger_id)
    del swing["reaction_to"]
    detail = _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY,
        document,
        [goblin],
        [_decline(goblin, trigger.trigger_id), swing],
        (trigger,),
    )
    assert "later Turn" in detail


def test_a_reaction_decision_with_nothing_on_offer_is_refused() -> None:
    goblin = _goblin()
    document = _document(goblin)
    [trigger] = _triggers(document, goblin)
    for proposal in (
        _strike(goblin, trigger.trigger_id),
        _decline(goblin, trigger.trigger_id),
    ):
        _refused(RefusalKind.INVALID_SELECTION, document, [goblin], [proposal], ())


def test_a_spent_reaction_is_refused_before_any_die() -> None:
    goblin = _goblin()
    document = _document(goblin)
    [trigger] = _triggers(document, goblin)
    spent, _ = coordination.take_reaction(document, _reference(goblin))
    detail = _refused(
        RefusalKind.INVALID_SELECTION,
        spent,
        [goblin],
        [_strike(goblin, trigger.trigger_id)],
        (trigger,),
    )
    assert "Reaction" in detail


def test_reaction_to_is_only_for_reaction_decisions() -> None:
    goblin = _goblin()
    document = _document(goblin)
    [trigger] = _triggers(document, goblin)
    ended = {**_end_turn(), "reaction_to": trigger.trigger_id}
    with pytest.raises(AdjudicationRefusal) as caught:
        D20RulesSystemAdapter().require_supported(
            RollProposal.model_validate(ended), HERO, {}
        )
    assert caught.value.kind is RefusalKind.INVALID_SELECTION


def test_a_taken_attack_is_material_only_when_it_changed_the_mover() -> None:
    goblin = _goblin()
    document = _document(goblin)
    [trigger] = _triggers(document, goblin)
    hit = _adjudicate(
        document,
        [goblin],
        [_strike(goblin, trigger.trigger_id)],
        (trigger,),
        _dice((18,), (3,)),
    ).proposals[0]
    mover = _reference(HERO)
    assert reactions.material(hit, mover)
    assert not reactions.material(hit.model_copy(update={"sheet_effects": ()}), mover)
    assert not reactions.material(hit.model_copy(update={"reaction": None}), mover)


def test_a_rider_save_the_sojourner_rolls_pauses_the_move() -> None:
    """A Ghast's Claw asks the mover to save against Paralyzed. With
    player-rolled dice that is the Sojourner's die: the move pauses at the
    interruption point for it, after the ghast's own dice (issue #211
    M2b2; #217 refused it)."""
    ghast = _creature("monsters.ghast.ghast", hp=40)
    document = _document(ghast)
    [trigger] = _triggers(document, ghast)
    claw = [_strike(ghast, trigger.trigger_id, entry="Claw")]
    dice = _dice((18,), (3,))
    result = _adjudicate(
        document,
        [ghast],
        claw,
        (trigger,),
        dice,
        handling=DiceHandling.PLAYER_ROLLS,
        sequences=True,
    )
    assert dice.calls == ["1d20", "2d6"]
    start = result.sequence
    assert start is not None and result.stopped_by == trigger.trigger_id
    assert start.pause.roll is not None and start.pause.roll.operation_index == 0
    assert start.records == ()


def test_a_creature_takes_at_most_one_of_its_triggers() -> None:
    """Codex review on #217: a Wyvern has a trigger where the hero leaves
    its Bite's reach and another where it leaves its Sting's. Taking the
    Bite spends its Reaction, so the Sting needs no decision and cannot also
    be taken; declining the Bite leaves the Sting to decide."""
    wyvern = _creature("monsters.wyvern.wyvern", hp=200)
    document = _document(wyvern)
    bite, sting = _triggers(document, wyvern)
    assert (bite.entries, sting.entries) == (("Bite",), ("Sting",))

    def strike(trigger: OpportunityTrigger, entry: str) -> dict[str, Any]:
        return _strike(wyvern, trigger.trigger_id, entry=entry)

    both = [strike(bite, "Bite"), strike(sting, "Sting")]
    detail = _refused(
        RefusalKind.INVALID_SELECTION, document, [wyvern], both, (bite, sting)
    )
    assert "spends its Reaction" in detail
    # Declining the Bite leaves the Sting undecided: refused.
    _refused(
        RefusalKind.INVALID_SELECTION,
        document,
        [wyvern],
        [_decline(wyvern, bite.trigger_id)],
        (bite, sting),
    )
    # The Bite alone, a miss: the Sting needs no decision and the move goes on.
    taken = _adjudicate(
        document, [wyvern], [strike(bite, "Bite")], (bite, sting), _dice((2,))
    )
    [missed] = taken.proposals
    assert missed.reaction is not None and missed.reaction.trigger_id == bite.trigger_id
    assert taken.stopped_by is None
    # Declined at the Bite, taken at the Sting.
    later = _adjudicate(
        document,
        [wyvern],
        [_decline(wyvern, bite.trigger_id), strike(sting, "Sting")],
        (bite, sting),
        _dice((2,)),
    )
    declined, stung = later.proposals
    assert declined.reaction is not None and not declined.reaction.taken
    assert stung.reaction is not None and stung.reaction.taken
