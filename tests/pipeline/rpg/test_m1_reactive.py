"""CRD Issue 15d (#231 M1): the Marilith's Reactive, "one Reaction on every
turn of combat" (``monsters-A-Z.md``:11143), against the encounter record.

A spent Reaction now records the turn it was taken in
(``ReactionSpent.taken_in_turn``). Spent in the active turn, the Marilith's
Reaction is spent like anyone's and its trigger is passed over. Spent on an
earlier turn, or in a record naming no turn, Reactive may have renewed it,
which the record (spent until its own next turn, ADR-015b 15b-42) cannot
keep: the Opportunity Attack it would be offered refuses before any die
rather than being silently skipped. So does one that would end a Ready the
Marilith holds. Ordinary creatures are unchanged (controls).
"""

from __future__ import annotations

import dataclasses
from typing import Any
from uuid import uuid4

import pytest

from afterworlds.ingestion.mechanical.representation import ConditionKind
from afterworlds.models.dnd5e_state import (
    Encounter,
    InitiativeEntry,
    ReactionSpent,
    ReadiedAction,
    ReadyResponse,
    ReadyTrigger,
    SubjectReference,
    TurnBoundEnd,
    TurnCoordination,
)
from afterworlds.pipeline.rpg import hit_reactions
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.reactions import OpportunityTrigger
from afterworlds.services.dnd5e_state.coordination import (
    EdgeRefused,
    apply_edge,
    reaction_spent,
    reaction_spent_this_turn,
    replay,
    start_encounter,
    take_reaction,
)
from afterworlds.services.dnd5e_state.turn import TurnCreature
from tests.pipeline.rpg.test_reactions import GOBLIN_TEMPLATE, _with, _yard
from tests.pipeline.rpg.test_weapon_attacks import _creature

MARILITH = "monsters.marilith.marilith"
OTHER = SubjectReference(kind="creature", subject_id=uuid4())
#: Beside the token at G8 (F8), then far west: leaves every reach it has.
AWAY = tuple((x, 7) for x in range(5, -1, -1))


def _ref(creature: TurnCreature) -> SubjectReference:
    return SubjectReference(kind="creature", subject_id=creature.subject_id)


# -- The record --------------------------------------------------------------


def test_a_reaction_records_its_turn_and_is_this_turn_s_only_in_it() -> None:
    hero = SubjectReference(kind="character", subject_id=uuid4())
    them = SubjectReference(kind="creature", subject_id=uuid4())
    order = (
        InitiativeEntry(subject=OTHER, total=20),
        InitiativeEntry(subject=hero, total=15),
        InitiativeEntry(subject=them, total=9),
    )
    doc, started = start_encounter(TurnCoordination(), order, encounter_id=uuid4())
    doc, begun = apply_edge(doc, "begin", OTHER, begun_this_turn=False)
    doc, reacted = take_reaction(doc, them)
    assert doc.encounter is not None
    [spent] = doc.encounter.reactions_spent
    assert spent.taken_in_turn == 1 == reacted.instance
    assert spent.ends == TurnBoundEnd(boundary="start", of=them)
    assert reacted.payload is None  # the logged event is unchanged
    assert reaction_spent_this_turn(doc, them)
    # The Reaction stays one: a second take is refused in any turn (control).
    with pytest.raises(EdgeRefused, match="already took its Reaction"):
        take_reaction(doc, them)
    doc, ended = apply_edge(doc, "end", OTHER, begun_this_turn=True)
    assert reaction_spent(doc, them) and not reaction_spent_this_turn(doc, them)
    doc, next_begun = apply_edge(doc, "begin", hero, begun_this_turn=False)
    assert reaction_spent(doc, them) and not reaction_spent_this_turn(doc, them)
    with pytest.raises(EdgeRefused, match="already took its Reaction"):
        take_reaction(doc, them)
    # Replay rebuilds the turn from the logged instance.
    log = [("t1", started), ("t1", begun), ("t1", reacted), ("t1", ended)]
    assert replay([*log, ("t2", next_begun)]) == doc


def test_a_reaction_between_turns_or_stored_before_records_no_turn() -> None:
    them = SubjectReference(kind="creature", subject_id=uuid4())
    order = (InitiativeEntry(subject=them, total=9),)
    doc, _ = start_encounter(TurnCoordination(), order, encounter_id=uuid4())
    doc, _ = take_reaction(doc, them)  # no turn is active
    assert doc.encounter is not None
    assert doc.encounter.reactions_spent[0].taken_in_turn is None
    assert not reaction_spent_this_turn(doc, them)
    # Naming no turn, it dumps as a record stored before the field, and that
    # form reads back equal (saved-sequence reads: test_m1_reactive_sequence).
    stored = doc.model_dump(mode="json")
    assert "taken_in_turn" not in stored["encounter"]["reactions_spent"][0]
    assert TurnCoordination.model_validate(stored) == doc
    with pytest.raises(ValueError):
        ReactionSpent(
            subject=them,
            ends=TurnBoundEnd(boundary="start", of=them),
            taken_in_turn=0,
        )


# -- Opportunity Attacks (reactions.py) --------------------------------------


def _fight(
    creature: TurnCreature, *, spent: str | None, ready: bool = False
) -> TurnCoordination:
    """The hero's turn (instance 2) after OTHER's (1). *spent*: the
    creature's Reaction taken in ``this_turn``, an ``earlier_turn`` (OTHER's)
    or an ``unrecorded_turn`` (stored before the field). *ready*: it holds a
    Ready (readied on a turn of its own)."""
    yard = _yard(goblin=creature)
    assert yard.document.encounter is not None
    hero, them = (e.subject for e in yard.document.encounter.order)
    order = (
        InitiativeEntry(subject=OTHER, total=20),
        InitiativeEntry(subject=hero, total=15),
        InitiativeEntry(subject=them, total=9),
    )
    doc = TurnCoordination(encounter=Encounter(encounter_id=uuid4(), order=order))
    doc, _ = apply_edge(doc, "begin", OTHER, begun_this_turn=False)
    if spent == "earlier_turn":
        doc, _ = take_reaction(doc, them)
    doc, _ = apply_edge(doc, "end", OTHER, begun_this_turn=True)
    doc, _ = apply_edge(doc, "begin", hero, begun_this_turn=False)
    if spent == "this_turn":
        doc, _ = take_reaction(doc, them)
    if spent == "unrecorded_turn":
        doc, _ = take_reaction(doc, them)
        stored = doc.model_dump(mode="json")
        del stored["encounter"]["reactions_spent"][0]["taken_in_turn"]
        doc = TurnCoordination.model_validate(stored)
    if ready:
        assert doc.encounter is not None
        held = ReadiedAction(
            reactor=them,
            trigger=ReadyTrigger(squares=("A1",)),
            response=ReadyResponse(kind="attack", entry="Longsword"),
        )
        doc = doc.model_copy(
            update={"encounter": doc.encounter.model_copy(update={"readied": (held,)})}
        )
    return doc


def _triggers(
    creature: TurnCreature, document: TurnCoordination
) -> tuple[OpportunityTrigger, ...]:
    yard = dataclasses.replace(_yard(goblin=creature), document=document)
    return yard.triggers(AWAY)


def _guarded(creature: TurnCreature, document: TurnCoordination) -> str:
    with pytest.raises(AdjudicationRefusal) as caught:
        _triggers(creature, document)
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert "'s Reactive may give it a Reaction for an Opportunity Attack" in (
        caught.value.detail
    )
    # The trait is named (as a target's Parry is); a Ready never is.
    assert "Ready" not in caught.value.detail
    return caught.value.detail


def test_the_marilith_is_offered_its_opportunity_attack_with_its_reaction() -> None:
    """Ordinary: unspent, the trigger is offered (and its Reactive is read
    from the certified template)."""
    marilith = _creature(MARILITH, hp=200)
    assert MARILITH in hit_reactions.EVERY_TURN
    triggers = _triggers(marilith, _fight(marilith, spent=None))
    assert triggers and {t.reactor for t in triggers} == {_ref(marilith)}


def test_the_marilith_s_reaction_spent_this_turn_passes_its_trigger_over() -> None:
    marilith = _creature(MARILITH, hp=200)
    assert _triggers(marilith, _fight(marilith, spent="this_turn")) == ()


@pytest.mark.parametrize("spent", ["earlier_turn", "unrecorded_turn"])
def test_the_marilith_s_reaction_from_another_turn_refuses_where_offered(
    spent: str,
) -> None:
    marilith = _creature(MARILITH, hp=200)
    _guarded(marilith, _fight(marilith, spent=spent))


def test_a_ready_the_marilith_holds_refuses_the_attack_that_would_end_it() -> None:
    marilith = _creature(MARILITH, hp=200)
    _guarded(marilith, _fight(marilith, spent=None, ready=True))


@pytest.mark.parametrize(
    "condition", [ConditionKind.BLINDED, ConditionKind.INCAPACITATED]
)
def test_a_marilith_that_could_not_react_anyway_is_passed_over(
    condition: ConditionKind,
) -> None:
    """Precision: the guard refuses only a trigger that would be offered."""
    marilith = _with(_creature(MARILITH, hp=200), condition)
    assert _triggers(marilith, _fight(marilith, spent="earlier_turn")) == ()
    assert _triggers(marilith, _fight(marilith, spent=None, ready=True)) == ()
    # And a move that leaves no reach triggers nothing.
    staying = dataclasses.replace(
        _yard(goblin=_creature(MARILITH, hp=200)),
        document=_fight(_creature(MARILITH, hp=200), spent="earlier_turn"),
    )
    assert staying.triggers(((5, 7), (5, 8))) == ()


@pytest.mark.parametrize("next_turn", [False, True])
def test_a_turn_begun_in_the_same_delivered_turn_is_read_for_the_parry(
    next_turn: bool,
) -> None:
    """A delivered Turn: the Marilith's Reaction was taken in the fighter's
    turn. With no edge, the fighter's Club on it rolls (spent this turn). With
    ``end_turn`` fighter and ``begin_turn`` rat in the same Turn (one begin,
    so the service allows it), the Bite reads the rat's turn: the Reaction is
    an earlier turn's, and the Parry holds before any die."""
    from tests.pipeline.rpg.test_creature_attacks import _bite
    from tests.pipeline.rpg.test_m1_hit_reactions import (
        CLUB,
        _encounter,
        _foe,
        _mastery_fighter,
        _named,
        _proposal,
    )
    from tests.pipeline.rpg.test_prose_holds import _many, _turn_edge

    fighter = _mastery_fighter(items=(CLUB,))
    marilith, rat = _foe(MARILITH), _creature("animals.giant_rat", hp=7)
    bite = _bite(rat, marilith, target_within_5_feet=True)
    document = _encounter(fighter, rat, marilith, spent=marilith)
    if not next_turn:
        # Control: still the fighter's turn, its Club hit rolls.
        club = _proposal(marilith, CLUB)
        assert _many(fighter, [club], marilith, rat, document=document).roll.called
        return
    edges = [_turn_edge("end_turn", fighter), _turn_edge("begin_turn", rat)]
    with pytest.raises(AdjudicationRefusal) as caught:
        _many(fighter, [*edges, bite], marilith, rat, document=document)
    _named(caught.value, "Parry")


@pytest.mark.parametrize("spent", ["earlier_turn", "unrecorded_turn", "this_turn"])
def test_an_ordinary_creature_s_spent_reaction_is_passed_over(spent: str) -> None:
    """Control: no Reactive, a spent Reaction is spent until its next turn."""
    goblin = _creature(GOBLIN_TEMPLATE, hp=10)
    assert _triggers(goblin, _fight(goblin, spent=spent)) == ()


def test_an_ordinary_creature_holding_a_ready_is_still_offered() -> None:
    goblin = _creature(GOBLIN_TEMPLATE, hp=10)
    held = _fight(goblin, spent=None, ready=True)
    assert held.encounter is not None and held.encounter.readied
    assert [t.reactor for t in _triggers(goblin, held)] == [_ref(goblin)]


HYDRA = "monsters.hydra.hydra"
#: Away from the Hydra at G8, back into its 10-ft reach and out again.
TWICE = ((5, 7), (4, 7), (3, 7), (4, 7), (3, 7))


def _hydra() -> TurnCreature:
    return _creature(HYDRA, hp=184)


def _extra(creature: TurnCreature, document: TurnCoordination, route: Any) -> str:
    yard = dataclasses.replace(_yard(goblin=creature), document=document)
    with pytest.raises(AdjudicationRefusal) as caught:
        yard.triggers(route)
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert "'s Reactive Heads may give it" in caught.value.detail
    assert "Ready" not in caught.value.detail
    return caught.value.detail


def test_the_hydra_s_reactive_heads_are_read_from_the_source() -> None:
    from tests.pipeline.rpg.test_m1_hit_reactions import _MONSTERS

    lines = _MONSTERS.splitlines()
    assert lines[9764] == (
        "**_Reactive Heads._** For each head the hydra has beyond one, it gets an "
        "extra Reaction that can be used only for Opportunity Attacks."
    )
    assert lines[9693] == "### Hydra"
    from afterworlds.pipeline.rpg.reactions import EXTRA_OPPORTUNITY

    assert {HYDRA} == EXTRA_OPPORTUNITY


def test_the_hydra_is_offered_its_one_opportunity_attack_as_ever() -> None:
    """Ordinary: unspent, one trigger on the move, it is offered (Bite)."""
    hydra = _hydra()
    [trigger] = _triggers(hydra, _fight(hydra, spent=None))
    assert trigger.reactor == _ref(hydra) and trigger.entries == ("Bite",)


@pytest.mark.parametrize("spent", ["this_turn", "earlier_turn", "unrecorded_turn"])
def test_a_spent_hydra_refuses_where_its_attack_would_be_offered(spent: str) -> None:
    """Its extra Reactions for Opportunity Attacks remain while a head beyond
    one does; the record keeps one spent Reaction, so it can't count them."""
    hydra = _hydra()
    _extra(hydra, _fight(hydra, spent=spent), AWAY)


def test_a_hydra_holding_a_ready_or_triggered_twice_refuses() -> None:
    hydra = _hydra()
    _extra(hydra, _fight(hydra, spent=None, ready=True), AWAY)
    detail = _extra(hydra, _fight(hydra, spent=None), TWICE)
    assert "more than one" in detail


def test_a_hydra_that_could_not_react_anyway_is_passed_over() -> None:
    # The Hydra is immune to Blinded; Incapacitated still rules it out.
    blind = _with(_hydra(), ConditionKind.INCAPACITATED)
    assert _triggers(blind, _fight(blind, spent="this_turn")) == ()
    staying = dataclasses.replace(
        _yard(goblin=_hydra()), document=_fight(_hydra(), spent="this_turn")
    )
    assert staying.triggers(((5, 7), (5, 8))) == ()


def test_with_extra_opportunity_emptied_the_spent_hydra_is_silent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Controlled negative, the behaviour before the guard: the spent Hydra's
    attack is silently passed over, and a double trigger is offered."""
    from afterworlds.pipeline.rpg import reactions

    monkeypatch.setattr(reactions, "EXTRA_OPPORTUNITY", frozenset())
    hydra = _hydra()
    assert _triggers(hydra, _fight(hydra, spent="earlier_turn")) == ()
    yard = dataclasses.replace(_yard(goblin=hydra), document=_fight(hydra, spent=None))
    assert len(yard.triggers(TWICE)) == 2


def test_with_every_turn_emptied_the_marilith_is_ordinary(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Controlled negative: without the table, the spent Marilith is
    silently passed over and its Ready's end goes unguarded."""
    monkeypatch.setattr(hit_reactions, "EVERY_TURN", frozenset())
    marilith = _creature(MARILITH, hp=200)
    assert _triggers(marilith, _fight(marilith, spent="earlier_turn")) == ()
    assert _triggers(marilith, _fight(marilith, spent=None, ready=True))
