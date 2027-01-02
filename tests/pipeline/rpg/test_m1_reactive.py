"""CRD Issue 15d (#231 M1): the Marilith's Reactive, "one Reaction on every
turn of combat" (``monsters-A-Z.md``:11143), against the encounter record.

A spent Reaction records the turn it was taken in
(``ReactionSpent.taken_in_turn``). The selected authority (C27, projection
25e1654b) types Reactive as ``CreatureReactionAllowanceFact``: spent in the
active turn, the Marilith's Reaction is spent like anyone's and its trigger
is passed over; spent on an earlier recorded turn, it is renewed (offered,
the take replacing the one record, logged for exact replay); a Ready it
holds is kept past a different Reaction until it fires or expires. A record
naming no turn still refuses before any die. Controls replace or remove the
recorded fact: an authority keeping Reactive in prose (C26) executes nothing
from the name and keeps the guards; ordinary creatures and the Hydra are
unchanged.
"""

from __future__ import annotations

import dataclasses
from typing import Any
from uuid import uuid4

import pytest

from afterworlds.ingestion.mechanical.representation import (
    ConditionKind,
    CreatureReactionAllowanceFact,
    EntrySection,
)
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
from afterworlds.pipeline.rpg.reactions import OpportunityTrigger, every_turn
from afterworlds.services.dnd5e_state.coordination import (
    EdgeRefused,
    apply_edge,
    kept_ready,
    react,
    reaction_renewable,
    reaction_spent,
    reaction_spent_this_turn,
    ready,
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


def test_the_marilith_s_reaction_of_no_recorded_turn_refuses_where_offered() -> None:
    """Legacy record: which turn it was spent in can't be told, so whether
    Reactive renewed it can't either, even under the typed allowance."""
    marilith = _creature(MARILITH, hp=200)
    assert every_turn(marilith)
    _guarded(marilith, _fight(marilith, spent="unrecorded_turn"))


@pytest.mark.parametrize("spent", ["earlier_turn", "unrecorded_turn"])
def test_an_untyped_marilith_s_reaction_from_another_turn_refuses_where_offered(
    monkeypatch: pytest.MonkeyPatch, spent: str
) -> None:
    """Control: an authority keeping Reactive in prose (C26) executes nothing
    from the name; the guard holds."""
    _authority(monkeypatch, None)
    marilith = _creature(MARILITH, hp=200)
    _guarded(marilith, _fight(marilith, spent=spent))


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


# -- A typed Reactive renews (C27 creature_reaction_allowance) ---------------


def _allowance(
    *, section: EntrySection = EntrySection.TRAIT, reactions_per_turn: int = 1
) -> CreatureReactionAllowanceFact:
    """The schema-39 fact C27 types for Reactive (``monsters-A-Z.md``:11143)."""
    return CreatureReactionAllowanceFact(
        entry="Reactive", section=section, reactions_per_turn=reactions_per_turn
    )


def _authority(
    monkeypatch: pytest.MonkeyPatch, fact: CreatureReactionAllowanceFact | None
) -> None:
    """Controls only: the Marilith's certified template with its recorded
    allowance (C27) replaced by *fact*, or removed (``None``: an authority
    keeping Reactive in prose, as C26 did)."""
    from afterworlds.pipeline.rpg import defense

    real = defense.facts_of

    def facts_of(index: Any, record: str, component: str | None = None) -> Any:
        found = real(index, record, component)
        if record != MARILITH:
            return found
        kept = [f for f in found if not isinstance(f, CreatureReactionAllowanceFact)]
        return kept if fact is None else [*kept, fact]

    monkeypatch.setattr(defense, "facts_of", facts_of)


def _rounds() -> tuple[TurnCoordination, list[tuple[str, Any]], SubjectReference]:
    """OTHER's turn (1), where the Marilith takes its Reaction, then the
    hero's (2): the logged events and the Marilith."""
    hero = SubjectReference(kind="character", subject_id=uuid4())
    them = SubjectReference(kind="creature", subject_id=uuid4())
    order = (
        InitiativeEntry(subject=OTHER, total=20),
        InitiativeEntry(subject=hero, total=15),
        InitiativeEntry(subject=them, total=9),
    )
    log: list[tuple[str, Any]] = []
    doc, e = start_encounter(TurnCoordination(), order, encounter_id=uuid4())
    log.append(("t1", e))
    doc, e = apply_edge(doc, "begin", OTHER, begun_this_turn=False)
    log.append(("t1", e))
    doc, e = take_reaction(doc, them)  # historical form: no allowance logged
    assert e.payload is None
    log.append(("t1", e))
    doc, e = apply_edge(doc, "end", OTHER, begun_this_turn=True)
    log.append(("t1", e))
    doc, e = apply_edge(doc, "begin", hero, begun_this_turn=False)
    log.append(("t2", e))
    return doc, log, them


def test_an_every_turn_reaction_renews_one_from_an_earlier_turn() -> None:
    doc, log, them = _rounds()
    assert reaction_renewable(doc, them)
    # Without the allowance, nothing changes (control).
    with pytest.raises(EdgeRefused, match="start of its next turn"):
        take_reaction(doc, them)
    doc, renewed = take_reaction(doc, them, every_turn=True)
    assert doc.encounter is not None
    [spent] = doc.encounter.reactions_spent  # one record per subject
    assert spent.subject == them and spent.taken_in_turn == 2 == renewed.instance
    assert renewed.payload is None  # the edge keeps its stored form
    # No fresh Reaction on the same active turn.
    assert not reaction_renewable(doc, them)
    with pytest.raises(EdgeRefused, match="next turn of combat"):
        take_reaction(doc, them, every_turn=True)
    # Replay is exact: the historical event as stored, the renewal inferred
    # (a take on a spent subject was one), and a JSON round trip.
    assert replay([*log, ("t2", renewed)]) == doc
    assert TurnCoordination.model_validate(doc.model_dump(mode="json")) == doc
    # Its own turn still gives it back, as for anyone.
    doc, _ = apply_edge(doc, "end", _active(doc), begun_this_turn=True)
    doc, _ = apply_edge(doc, "begin", them, begun_this_turn=False)
    assert not reaction_spent(doc, them)


def _active(doc: TurnCoordination) -> SubjectReference:
    assert doc.active is not None
    return doc.active.subject


def test_an_every_turn_reaction_does_not_renew_one_of_no_recorded_turn() -> None:
    doc, _, them = _rounds()
    stored = doc.model_dump(mode="json")
    del stored["encounter"]["reactions_spent"][0]["taken_in_turn"]
    legacy = TurnCoordination.model_validate(stored)
    assert not reaction_renewable(legacy, them)
    with pytest.raises(EdgeRefused, match="already took its Reaction"):
        take_reaction(legacy, them, every_turn=True)
    # Between turns (none active), which turn it is can't be told either.
    between, _ = apply_edge(doc, "end", _active(doc), begun_this_turn=True)
    assert not reaction_renewable(between, them)
    with pytest.raises(EdgeRefused, match="already took its Reaction"):
        take_reaction(between, them, every_turn=True)


def test_a_per_turn_reaction_keeps_a_ready_unless_it_fires_it() -> None:
    """Rules glossary, Ready (:1201-07) and Reactive (:11143): a different
    Reaction keeps the Ready for a later turn; the Ready firing ends it. An
    ordinary Reaction still ends it (15b-43, control), and the record keeps
    that invariant for ordinary spends."""
    marilith = _creature(MARILITH, hp=200)
    document = _fight(marilith, spent=None, ready=True)
    assert document.encounter is not None
    [held] = document.encounter.readied
    kept, (taken, again) = react(document, held.reactor, every_turn=True)
    assert kept.encounter is not None and kept.encounter.readied == (held,)
    [spent] = kept.encounter.reactions_spent
    assert spent.every_turn and spent.taken_in_turn == 2
    assert (taken.kind, taken.payload) == ("reaction", None)
    assert (again.kind, again.subject, again.instance) == ("ready", held.reactor, 2)
    assert again.payload == held.model_dump(mode="json")
    stored = kept.model_dump(mode="json")
    assert stored["encounter"]["reactions_spent"][0]["every_turn"] is True
    assert TurnCoordination.model_validate(stored) == kept
    fired, edges = react(document, held.reactor, every_turn=True, fires_ready=True)
    assert fired.encounter is not None and not fired.encounter.readied
    assert [e.kind for e in edges] == ["reaction"]
    ordinary, edges = react(document, held.reactor)
    assert ordinary.encounter is not None and not ordinary.encounter.readied
    assert [(e.kind, e.payload) for e in edges] == [("reaction", None)]
    [plain] = ordinary.encounter.reactions_spent
    assert "every_turn" not in plain.model_dump(mode="json")  # legacy form
    # An ordinary spend beside a Ready is still not a state.
    with pytest.raises(ValueError, match="Ready ends"):
        Encounter.model_validate(
            {
                **kept.encounter.model_dump(),
                "reactions_spent": [plain.model_dump()],
            }
        )
    with pytest.raises(ValueError, match="names the turn"):
        ReactionSpent(
            subject=held.reactor,
            ends=TurnBoundEnd(boundary="start", of=held.reactor),
            every_turn=True,
        )


def test_a_per_turn_reaction_between_turns_is_an_ordinary_one() -> None:
    them = SubjectReference(kind="creature", subject_id=uuid4())
    held = ReadiedAction(
        reactor=them,
        trigger=ReadyTrigger(squares=("A1",)),
        response=ReadyResponse(kind="attack", entry="Pact Blade"),
    )
    order = (InitiativeEntry(subject=them, total=9),)
    log: list[tuple[str, Any]] = []
    doc, e = start_encounter(TurnCoordination(), order, encounter_id=uuid4())
    log.append(("t1", e))
    doc, e = apply_edge(doc, "begin", them, begun_this_turn=False)
    log.append(("t1", e))
    doc, e = ready(doc, held)
    log.append(("t1", e))
    doc, e = apply_edge(doc, "end", them, begun_this_turn=True)
    log.append(("t1", e))
    after, edges = react(doc, them, every_turn=True)  # no turn is active
    assert after.encounter is not None and not after.encounter.readied
    assert not after.encounter.reactions_spent[0].every_turn
    assert len(edges) == 1
    assert replay([*log, *(("t2", x) for x in edges)]) == after


def test_a_ready_after_a_reaction_on_its_own_turn() -> None:
    """Spent on its own turn (a Parry against the Sojourner's Opportunity
    Attack, say), a creature then readying: an ordinary one refuses before
    any change, since the Ready could not fire before the turn that gives its
    Reaction back (15b-43); under the per-turn allowance it keeps the Ready,
    and the logged ``ready`` event replays to the live result."""
    them = SubjectReference(kind="creature", subject_id=uuid4())
    held = ReadiedAction(
        reactor=them,
        trigger=ReadyTrigger(squares=("A1",)),
        response=ReadyResponse(kind="attack", entry="Pact Blade"),
    )
    order = (InitiativeEntry(subject=them, total=9),)
    log: list[tuple[str, Any]] = []
    doc, e = start_encounter(TurnCoordination(), order, encounter_id=uuid4())
    log.append(("t1", e))
    doc, e = apply_edge(doc, "begin", them, begun_this_turn=False)
    log.append(("t1", e))
    doc, e = take_reaction(doc, them)
    log.append(("t1", e))
    before = doc.model_dump(mode="json")
    with pytest.raises(EdgeRefused, match="could not fire before it ends"):
        ready(doc, held)
    assert doc.model_dump(mode="json") == before
    after, e = ready(doc, held, every_turn=True)
    assert after.encounter is not None and after.encounter.readied == (held,)
    [spent] = after.encounter.reactions_spent
    assert spent.every_turn and spent.taken_in_turn == 1
    assert (e.kind, e.payload) == ("ready", held.model_dump(mode="json"))
    assert replay([*log, ("t1", e)]) == after
    assert TurnCoordination.model_validate(after.model_dump(mode="json")) == after
    with pytest.raises(EdgeRefused):  # one Ready at a time
        ready(after, held, every_turn=True)


def test_a_typed_marilith_is_offered_its_renewed_opportunity_attack() -> None:
    from afterworlds.pipeline.rpg.reactions import per_turn_holder, renews

    marilith = _creature(MARILITH, hp=200)
    document = _fight(marilith, spent="earlier_turn")
    [trigger, *_] = triggers = _triggers(marilith, document)
    assert {t.reactor for t in triggers} == {_ref(marilith)}
    assert renews(document, trigger.reactor, marilith)
    assert per_turn_holder(marilith) and not per_turn_holder(None)
    # The take it offers commits, once this turn.
    after, edge = take_reaction(document, trigger.reactor, every_turn=True)
    assert edge.payload is None
    assert reaction_spent_this_turn(after, trigger.reactor)
    assert _triggers(marilith, after) == ()  # spent this turn: passed over
    with pytest.raises(EdgeRefused):
        take_reaction(after, trigger.reactor, every_turn=True)


def test_the_adjudication_stamps_a_renewed_opportunity_attack_for_its_commit() -> None:
    """The real pass, the Marilith's Opportunity Attack on the hero's move
    with its Reaction spent on OTHER's turn: offered, resolved, and its record
    carries the reactor in ``reactions_every_turn`` (read from the state it
    resolved on), so the commit renews rather than refusing; the committed
    log replays to the same document."""
    from tests.pipeline.rpg import test_opportunity_attacks as oa

    marilith, other = _creature(MARILITH, hp=200), _creature(GOBLIN_TEMPLATE, hp=10)
    me, them = _ref(marilith), _ref(other)
    hero = oa._reference(oa.HERO)
    order = (
        InitiativeEntry(subject=hero, total=20),
        InitiativeEntry(subject=me, total=10),
        InitiativeEntry(subject=them, total=5),
    )
    # One delivered Turn per actor turn, as the log keeps them.
    doc, e = start_encounter(TurnCoordination(), order, encounter_id=uuid4())
    log: list[tuple[str, Any]] = [("t0", e)]
    for n, (kind, who) in enumerate(
        (
            ("begin", hero),
            ("end", hero),
            ("begin", me),
            ("end", me),
            ("begin", them),
            ("react", me),
            ("end", them),
            ("begin", hero),
        )
    ):
        if kind == "react":
            doc, e = take_reaction(doc, who)
        else:
            doc, e = apply_edge(doc, kind, who, begun_this_turn=False)
        log.append((f"t{(n + 1) // 2}", e))
    [trigger] = oa._triggers(doc, marilith)
    assert trigger.reactor == me
    result = oa._adjudicate(
        doc,
        [marilith, other],
        [oa._strike(marilith, trigger.trigger_id, entry="Pact Blade")],
        (trigger,),
        oa._dice((2,)),  # a miss: the move carries on
    )
    [record] = result.proposals
    assert record.reaction is not None and record.reaction.taken
    assert record.reactions_every_turn == (record.reaction.reactor,)
    # As delivery commits it (_commit_turn_edges).
    after, edges = react(
        doc,
        me,
        every_turn=record.reaction.reactor in record.reactions_every_turn,
        fires_ready=False,
    )
    assert [x.kind for x in edges] == ["reaction"]
    assert replay([*log, *(("t5", x) for x in edges)]) == after


def test_a_typed_marilith_keeps_its_guards_and_this_turn_s_spend() -> None:
    marilith = _creature(MARILITH, hp=200)
    assert _triggers(marilith, _fight(marilith, spent="this_turn")) == ()
    _guarded(marilith, _fight(marilith, spent="unrecorded_turn"))
    # Holding a Ready, its attack keeps the Ready: offered, not guarded.
    held = _fight(marilith, spent=None, ready=True)
    assert {t.reactor for t in _triggers(marilith, held)} == {_ref(marilith)}


def test_an_untyped_marilith_holding_a_ready_stays_guarded(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Control: C26's prose-only Reactive, the Ready's end is guarded."""
    _authority(monkeypatch, None)
    marilith = _creature(MARILITH, hp=200)
    _guarded(marilith, _fight(marilith, spent=None, ready=True))


# -- Its Ready, kept past another Reaction, fires on a later turn ------------


def _readied_marilith() -> (
    tuple[Any, TurnCreature, TurnCoordination, list[tuple[str, Any]]]
):
    """The Marilith's turn (1), where it readies its Pact Blade on F8; then
    OTHER's (2), where it takes another Reaction (its Parry, say): the hero,
    the Marilith, the document in OTHER's turn and the logged events."""
    from tests.pipeline.rpg.test_weapon_attacks import CLUB, _attacker

    hero, marilith = _attacker(CLUB), _creature(MARILITH, hp=200)
    me = _ref(marilith)
    hero_ref = SubjectReference(kind="character", subject_id=hero.subject_id)
    order = (
        InitiativeEntry(subject=me, total=20),
        InitiativeEntry(subject=OTHER, total=15),
        InitiativeEntry(subject=hero_ref, total=10),
    )
    log: list[tuple[str, Any]] = []
    doc, e = start_encounter(TurnCoordination(), order, encounter_id=uuid4())
    log.append(("t1", e))
    doc, e = apply_edge(doc, "begin", me, begun_this_turn=False)
    log.append(("t1", e))
    doc, e = ready(
        doc,
        ReadiedAction(
            reactor=me,
            trigger=ReadyTrigger(squares=("F8",)),
            response=ReadyResponse(kind="attack", entry="Pact Blade"),
        ),
    )
    log.append(("t1", e))
    doc, e = apply_edge(doc, "end", me, begun_this_turn=True)
    log.append(("t1", e))
    doc, e = apply_edge(doc, "begin", OTHER, begun_this_turn=False)
    log.append(("t2", e))
    doc, edges = react(doc, me, every_turn=True)  # a different Reaction
    log.extend(("t2", e) for e in edges)
    return hero, marilith, doc, log


def _ready_fires(hero: Any, marilith: TurnCreature, doc: TurnCoordination) -> Any:
    from tests.pipeline.rpg.test_creature_ready import PAST
    from tests.pipeline.rpg.test_creature_ready import _triggers as ready_at

    return ready_at(hero, marilith, doc, PAST)


def test_a_kept_ready_can_t_fire_in_the_turn_its_reaction_was_spent() -> None:
    hero, marilith, doc, log = _readied_marilith()
    assert doc.encounter is not None and doc.encounter.readied
    assert replay(log) == doc  # the kept Ready replays from its ``ready`` event
    assert _ready_fires(hero, marilith, doc) == ()
    with pytest.raises(EdgeRefused):  # never two Reactions in one turn
        react(doc, _ref(marilith), every_turn=True, fires_ready=True)


def test_a_kept_ready_fires_on_a_later_turn_once() -> None:
    hero, marilith, doc, log = _readied_marilith()
    me = _ref(marilith)
    doc, e = apply_edge(doc, "end", OTHER, begun_this_turn=True)
    log.append(("t2", e))
    doc, e = apply_edge(doc, "begin", _active_ref(hero), begun_this_turn=False)
    log.append(("t3", e))
    [trigger] = _ready_fires(hero, marilith, doc)
    assert trigger.reactor == me and trigger.kind == "ready"
    from afterworlds.pipeline.rpg.reactions import fires_ready

    assert fires_ready(trigger.trigger_id)
    doc, edges = react(doc, me, every_turn=True, fires_ready=True)
    log.extend(("t3", e) for e in edges)
    assert doc.encounter is not None and not doc.encounter.readied
    [spent] = doc.encounter.reactions_spent  # one record, this turn's
    assert spent.taken_in_turn == 3
    with pytest.raises(EdgeRefused):
        take_reaction(doc, me, every_turn=True)
    # Exact replay of the whole log, old-form edges included.
    assert replay(log) == doc


def test_an_unfired_kept_ready_expires_at_its_holder_s_turn() -> None:
    hero, marilith, doc, log = _readied_marilith()
    steps = (
        ("t2", "end", OTHER),
        ("t3", "begin", _active_ref(hero)),
        ("t3", "end", _active_ref(hero)),
        ("t4", "begin", _ref(marilith)),
    )
    for turn, kind, subject in steps:
        doc, e = apply_edge(doc, kind, subject, begun_this_turn=kind == "end")
        log.append((turn, e))
    assert doc.encounter is not None
    assert not doc.encounter.readied and not doc.encounter.reactions_spent
    assert replay(log) == doc


# -- R4: the Reaction rule a per-turn trigger rests on is certified ---------


def _house_ruled_reaction(creature: TurnCreature) -> TurnCreature:
    """*creature* read under a binding whose ``glossary.reaction/reaction``
    (the rule Reactive replaces) an override supplied."""
    from tests.pipeline.rpg.test_bounded_checks import _with_component

    assert creature.index is not None
    index = _with_component(
        creature.index, "glossary.reaction", "reaction", supplied_by_override_id="x"
    )
    return dataclasses.replace(creature, index=index)


def _incompatible(call: Any) -> AdjudicationRefusal:
    from afterworlds.pipeline.rpg.reactions import ReactorRefusal

    with pytest.raises(ReactorRefusal) as caught:
        call()
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION, caught.value
    # The player may not see the reactor: nothing of it is named.
    for leak in (caught.value.token_id, "arilith", "Reactive", "Reaction", "Ready"):
        assert leak not in caught.value.detail, leak
    return caught.value


@pytest.mark.parametrize(
    ("spent", "ready"), [("earlier_turn", False), (None, True)], ids=["renewed", "kept"]
)
def test_a_per_turn_opportunity_attack_refuses_under_a_changed_reaction_rule(
    spent: str | None, ready: bool
) -> None:
    """Renewed, or keeping a Ready, the trigger exists only by the allowance
    replacing the Reaction rule; with that rule overridden it refuses before
    it is offered (incompatible certification)."""
    marilith = _house_ruled_reaction(_creature(MARILITH, hp=200))
    _incompatible(
        lambda: _triggers(marilith, _fight(marilith, spent=spent, ready=ready))
    )


def test_an_ordinary_move_under_a_changed_reaction_rule_is_unchanged() -> None:
    """Controls: the unspent Marilith's ordinary trigger is offered as before
    (its attack certifies the rule itself), and a spent holder the move
    never leaves the reach of refuses nothing."""
    marilith = _house_ruled_reaction(_creature(MARILITH, hp=200))
    assert _triggers(marilith, _fight(marilith, spent=None))
    staying = dataclasses.replace(
        _yard(goblin=marilith), document=_fight(marilith, spent="earlier_turn")
    )
    assert staying.triggers(((5, 7), (5, 8))) == ()
    assert _triggers(marilith, _fight(marilith, spent="this_turn")) == ()


def test_a_renewed_ready_refuses_under_a_changed_reaction_rule() -> None:
    """The kept Ready firing on a later turn rests on the renewal too; an
    unspent Ready firing (ordinary, 15b-43) does not."""
    hero, marilith, doc, _ = _readied_marilith()
    changed = _house_ruled_reaction(marilith)
    doc, _ = apply_edge(doc, "end", OTHER, begun_this_turn=True)
    doc, _ = apply_edge(doc, "begin", _active_ref(hero), begun_this_turn=False)
    assert _ready_fires(hero, marilith, doc)  # control: the certified rule
    _incompatible(lambda: _ready_fires(hero, changed, doc))
    # Control: the same Ready, its Reaction unspent.
    assert doc.encounter is not None
    unspent = doc.model_copy(
        update={"encounter": doc.encounter.model_copy(update={"reactions_spent": ()})}
    )
    assert _ready_fires(hero, changed, unspent)


def test_a_stale_renewal_does_not_replay() -> None:
    """A logged renewal replayed onto a turn whose Reaction is already spent
    (a stale or reordered log) refuses rather than spending twice."""
    doc, log, them = _rounds()
    _, renewed = take_reaction(doc, them, every_turn=True)
    assert replay([*log, ("t2", renewed)])
    with pytest.raises(EdgeRefused):
        replay([*log, ("t2", renewed), ("t2", renewed)])
    # A kept-Ready event with no Reaction before it in the turn refuses too.
    held = ReadiedAction(
        reactor=them,
        trigger=ReadyTrigger(squares=("A1",)),
        response=ReadyResponse(kind="attack", entry="Pact Blade"),
    )
    with pytest.raises(EdgeRefused):
        kept_ready(doc, held)


def _active_ref(hero: Any) -> SubjectReference:
    return SubjectReference(kind="character", subject_id=hero.subject_id)


@pytest.mark.parametrize(
    "fact",
    [
        _allowance(reactions_per_turn=2),
        _allowance(section=EntrySection.ACTION),
    ],
)
def test_an_allowance_the_record_cannot_keep_stays_guarded(
    monkeypatch: pytest.MonkeyPatch, fact: CreatureReactionAllowanceFact
) -> None:
    _authority(monkeypatch, fact)
    marilith = _creature(MARILITH, hp=200)
    assert not every_turn(marilith)
    _guarded(marilith, _fight(marilith, spent="earlier_turn"))


def test_the_selected_authority_types_reactive_on_the_marilith_s_traits() -> None:
    """C27 (projection 25e1654b) records Reactive as schema 39's
    ``CreatureReactionAllowanceFact`` on the Marilith's Traits: one, of one
    Reaction per turn, which is what the reader executes. The selected C31
    (``89a0913e``, #231 M2, schema 43) carries it unchanged."""
    from afterworlds.pipeline.rpg.capability import CERTIFIED_RELEASE

    assert str(CERTIFIED_RELEASE[2]).startswith("89a0913e")
    marilith = _creature(MARILITH, hp=200)
    assert marilith.index is not None
    record = marilith.index.record(MARILITH)
    assert record is not None
    [traits] = [c for c in record.components if c.semantic_key.endswith("traits")]
    [fact] = [
        f.fact
        for f in traits.facts
        if isinstance(f.fact, CreatureReactionAllowanceFact)
    ]
    assert fact == _allowance()
    assert every_turn(marilith)
    # Ordinary creatures and the Hydra type none.
    assert not every_turn(_creature(GOBLIN_TEMPLATE, hp=10))
    assert not every_turn(_hydra())


def test_a_typed_marilith_needs_no_name_table(monkeypatch: pytest.MonkeyPatch) -> None:
    """With the name hold emptied, the typed allowance alone still renews,
    so a prior turn never silently blocks it."""
    monkeypatch.setattr(hit_reactions, "EVERY_TURN", frozenset())
    marilith = _creature(MARILITH, hp=200)
    assert _triggers(marilith, _fight(marilith, spent="earlier_turn"))
    assert _triggers(marilith, _fight(marilith, spent=None, ready=True))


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
    """Controlled negative: untyped and without the table, the spent Marilith
    is silently passed over and its Ready's end goes unguarded."""
    _authority(monkeypatch, None)
    monkeypatch.setattr(hit_reactions, "EVERY_TURN", frozenset())
    marilith = _creature(MARILITH, hp=200)
    assert _triggers(marilith, _fight(marilith, spent="earlier_turn")) == ()
    assert _triggers(marilith, _fight(marilith, spent=None, ready=True))
