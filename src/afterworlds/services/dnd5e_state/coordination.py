"""Actor-turn coordination — CRD Issue 15c (timing contract G1).

A story's :class:`~afterworlds.models.dnd5e_state.TurnCoordination` changes
only through explicit GameMaster ``begin_turn``/``end_turn`` edges, each
validated by :func:`apply_edge`:

* ``begin`` needs no active turn, and opens the next turn instance;
* ``end`` needs the named subject's turn to be the active one;
* a delivered Turn applies at most one ``begin``, so one response cannot
  cycle begin/end/begin to reset a per-turn budget.

Outside an encounter nothing decides whose turn is next. Inside one (ADR-015b
15b-48, issue #211 M2), the document also holds the encounter state:

* ``start_encounter`` records the Initiative order the dice rails gave, ties
  already settled (:func:`start_encounter`); a turn must not be active;
* a ``begin`` is then legal only for the next combatant in that order, and
  resets the movement the turn has spent;
* ``move`` adds what the active combatant moved, so a later move is priced
  against what is left (:func:`record_move`);
* ``leave`` takes a combatant out of the order (dead, fled, out of the
  fight), keeping the same combatant next (:func:`leave`);
* ``join`` puts arrivals into the order of a fight already under way, at the
  start of a round before anyone acts in it (CRD Issue 15d, Owner decision
  of 2026-12-06), keeping everyone already in it in place (:func:`join`);
* ``reaction`` spends a combatant's Reaction until the start of its next
  turn, whose ``begin`` gives it back (:func:`take_reaction`), and ends any
  Ready it holds; a holder with a typed Reaction on every turn of combat
  (#231 M1) renews one spent in an earlier turn, keeping one record, and
  keeps its Ready past a different Reaction (:func:`react`, a second
  ``ready`` event, :func:`kept_ready`);
* ``ready`` records a Ready the active combatant holds, with its trigger and
  response, until the start of its next turn (:func:`ready`);
* ``end_encounter`` clears the encounter state; a turn must not be active.

In or out of a fight, ``size`` remembers the map tokens' sizes the
GameMaster determined for a turn's end in a shared space (#231 M2, ADR-015b
15b-56), each fixed once remembered (:func:`remember_sizes`).

A turn's events commit in its delivery transaction by compare-and-swap on the
revision it read (:func:`commit`), and each is appended to ``rpg_turn_edges``
with its payload, from which the document is reconstructable (:func:`replay`).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID, uuid4

import sqlalchemy as sa
from sqlalchemy.orm import Session

from afterworlds.models.dnd5e_state import (
    ActiveTurn,
    Encounter,
    InitiativeEntry,
    PlacedAfter,
    ReactionSpent,
    ReadiedAction,
    SizeFinding,
    SubjectReference,
    SunlightFinding,
    TurnBoundEnd,
    TurnCoordination,
    TurnUse,
)
from afterworlds.persistence.orm.dnd5e_state import (
    RpgTurnCoordinationORM,
    RpgTurnEdgeORM,
)
from afterworlds.services.dnd5e_state.errors import StaleRevisionError

__all__ = [
    "AppliedEdge",
    "EdgeRefused",
    "StoredCoordination",
    "apply_edge",
    "commit",
    "end_encounter",
    "join",
    "leave",
    "reassess",
    "remember_sizes",
    "logged",
    "place_after",
    "read",
    "record_move",
    "replay",
    "kept_ready",
    "react",
    "reaction_renewable",
    "reaction_spent",
    "reaction_spent_this_turn",
    "readied",
    "ready",
    "spent_ft",
    "start_encounter",
    "take_reaction",
    "take_use",
    "use_event",
]


class EdgeRefused(ValueError):
    """An edge that is not a legal transition of the coordination."""


@dataclass(frozen=True)
class StoredCoordination:
    story_id: UUID
    #: 0 when the story has no coordination row yet.
    revision: int
    document: TurnCoordination


@dataclass(frozen=True)
class AppliedEdge:
    """One applied turn event: a ``begin``/``end`` edge, a once-per-turn
    ``use`` of ``key``, or an encounter event (``start_encounter``,
    ``end_encounter``, ``join``, ``leave``, ``move``, ``reaction``, ``ready``,
    ``attacked``, ``sunlight``), or a ``size`` remembered. ``subject`` is
    ``None`` only for the encounter's start, end, a join, a sunlight
    reassessment and a size; ``instance`` is the
    active turn's, or 0 when none is active; ``payload`` carries what replay
    needs beyond that (the order, the feet moved and squares travelled)."""

    kind: str
    subject: SubjectReference | None
    instance: int
    key: str | None = None
    payload: dict[str, Any] | None = None


def read(session: Session, story_id: UUID) -> StoredCoordination:
    row = session.get(RpgTurnCoordinationORM, str(story_id))
    if row is None:
        return StoredCoordination(story_id, 0, TurnCoordination())
    return StoredCoordination(
        story_id, row.revision, TurnCoordination.model_validate(row.document)
    )


def apply_edge(
    document: TurnCoordination,
    kind: str,
    subject: SubjectReference,
    *,
    begun_this_turn: bool,
) -> tuple[TurnCoordination, AppliedEdge]:
    """*document* after one edge, or :class:`EdgeRefused`. Pure."""
    if subject.kind not in ("character", "creature"):
        raise EdgeRefused(f"a {subject.kind} takes no turns")
    active = document.active
    if kind == "begin":
        if begun_this_turn:
            raise EdgeRefused("a delivered Turn begins at most one actor turn")
        if active is not None:
            raise EdgeRefused(
                f"{active.subject.kind} {active.subject.subject_id}'s turn is "
                "still active; end it first"
            )
        encounter = document.encounter
        if encounter is not None:
            if subject != encounter.next_subject:
                upcoming = encounter.next_subject
                raise EdgeRefused(
                    f"{upcoming.kind} {upcoming.subject_id} is next in the "
                    f"Initiative order, not {subject.kind} {subject.subject_id}"
                )
            encounter = encounter.advanced()
        instance = document.next_instance
        after = document.model_copy(
            update={
                "active": ActiveTurn(subject=subject, instance=instance),
                "next_instance": instance + 1,
                "uses": (),
                "encounter": encounter,
            }
        )
        return after, AppliedEdge(kind, subject, instance)
    if kind == "end":
        if active is None or active.subject != subject:
            raise EdgeRefused(
                f"{subject.kind} {subject.subject_id}'s turn is not the active one"
            )
        return document.model_copy(update={"active": None}), AppliedEdge(
            kind, subject, active.instance
        )
    raise EdgeRefused(f"{kind!r} is not an actor-turn edge")


def _instance(document: TurnCoordination) -> int:
    return document.active.instance if document.active is not None else 0


def _found(
    before: tuple[SunlightFinding, ...], found: tuple[SunlightFinding, ...]
) -> tuple[SunlightFinding, ...]:
    """*before* with each of *found* recorded, the latest per combatant."""
    settled = {f.subject for f in found}
    return (*(f for f in before if f.subject not in settled), *found)


def _with_sunlight(
    payload: dict[str, Any], found: tuple[SunlightFinding, ...]
) -> dict[str, Any]:
    # Absent when nothing was settled, so an entry no sunlight bears on logs
    # the payload it always did.
    if found:
        payload["sunlight"] = [f.model_dump(mode="json") for f in found]
    return payload


def _logged_sunlight(payload: dict[str, Any]) -> tuple[SunlightFinding, ...]:
    return tuple(SunlightFinding.model_validate(f) for f in payload.get("sunlight", ()))


def start_encounter(
    document: TurnCoordination,
    order: tuple[InitiativeEntry, ...],
    *,
    encounter_id: UUID,
    sunlight: tuple[SunlightFinding, ...] = (),
) -> tuple[TurnCoordination, AppliedEdge]:
    """*document* with combat started in the recorded *order* (highest total
    first, ties settled) and the *sunlight* findings its entry settled, or
    :class:`EdgeRefused`. Pure."""
    if document.encounter is not None:
        raise EdgeRefused("an encounter is already being tracked; end it first")
    if document.active is not None:
        active = document.active.subject
        raise EdgeRefused(
            f"{active.kind} {active.subject_id}'s turn is still active; end it "
            "before combat starts"
        )
    try:
        encounter = Encounter(
            encounter_id=encounter_id, order=order, sunlight=_found((), sunlight)
        )
    except ValueError as exc:
        raise EdgeRefused(f"not an Initiative order: {exc}") from exc
    payload = _with_sunlight(
        {
            "encounter_id": str(encounter_id),
            "order": [e.model_dump(mode="json") for e in order],
        },
        sunlight,
    )
    return document.model_copy(update={"encounter": encounter}), AppliedEdge(
        "start_encounter", None, 0, payload=payload
    )


def end_encounter(document: TurnCoordination) -> tuple[TurnCoordination, AppliedEdge]:
    """*document* with its encounter state cleared, or :class:`EdgeRefused`.
    Pure."""
    if document.encounter is None:
        raise EdgeRefused("no encounter is being tracked")
    if document.active is not None:
        active = document.active.subject
        raise EdgeRefused(
            f"{active.kind} {active.subject_id}'s turn is still active; end it "
            "before combat ends"
        )
    payload = {"encounter_id": str(document.encounter.encounter_id)}
    return document.model_copy(update={"encounter": None}), AppliedEdge(
        "end_encounter", None, 0, payload=payload
    )


def join(
    document: TurnCoordination,
    order: tuple[InitiativeEntry, ...],
    sunlight: tuple[SunlightFinding, ...] = (),
) -> tuple[TurnCoordination, AppliedEdge]:
    """*document* with its encounter's order replaced by *order*, which adds
    combatants to it, or :class:`EdgeRefused`. Pure.

    CRD Issue 15d, Owner decision of 2026-12-06: an arrival enters at the
    start of a round, before its first combatant acts, so no turn is active
    and the top of the order is next; everyone already in the order keeps
    their total and their place relative to each other; and the round then
    runs from the top of the new order, so an arrival acts on its count in
    that round, first included."""
    encounter = document.encounter
    if encounter is None:
        raise EdgeRefused("no encounter is being tracked")
    if document.active is not None or encounter.upcoming != 0:
        raise EdgeRefused(
            "a combatant joins at the start of a round, before anyone acts in "
            "it: the round under way finishes first"
        )
    before = encounter.order
    if len(order) <= len(before) or tuple(e for e in order if e in before) != before:
        raise EdgeRefused(
            "a join adds combatants and keeps everyone already in the "
            "Initiative order in place"
        )
    try:
        after = Encounter.model_validate(
            {
                **encounter.model_dump(),
                "order": order,
                "sunlight": _found(encounter.sunlight, sunlight),
            }
        )
    except ValueError as exc:
        raise EdgeRefused(f"not an Initiative order: {exc}") from exc
    payload = _with_sunlight(
        {"order": [e.model_dump(mode="json") for e in order]}, sunlight
    )
    return document.model_copy(update={"encounter": after}), AppliedEdge(
        "join", None, _instance(document), payload=payload
    )


def reassess(
    document: TurnCoordination, sunlight: tuple[SunlightFinding, ...]
) -> tuple[TurnCoordination, AppliedEdge]:
    """*document* with *sunlight* recorded on its encounter, each replacing
    that creature's earlier finding, or :class:`EdgeRefused`. Pure.

    CRD Issue 15d, Owner ruling of 2026-12-06: a later roll determines the
    exposure for where and when it is made, and the determination is kept
    for the next roll in the same circumstances to reuse."""
    encounter = document.encounter
    if encounter is None:
        raise EdgeRefused("no encounter is being tracked")
    after = encounter.model_copy(
        update={"sunlight": _found(encounter.sunlight, sunlight)}
    )
    return document.model_copy(update={"encounter": after}), AppliedEdge(
        "sunlight", None, _instance(document), payload=_with_sunlight({}, sunlight)
    )


def remember_sizes(
    document: TurnCoordination, found: tuple[SizeFinding, ...]
) -> tuple[TurnCoordination, AppliedEdge | None]:
    """*document* with each of *found* remembered, and its ``size`` event
    (``None``: every one was already remembered), or :class:`EdgeRefused`
    where one differs from the size remembered for its token. Pure; needs
    no encounter (#231 M2, ADR-015b 15b-56)."""
    held = {(f.map_id, f.token, f.ref): f for f in document.sizes}
    new: list[SizeFinding] = []
    for f in found:
        was = held.get((f.map_id, f.token, f.ref))
        if was is not None:
            if was.size != f.size:
                # Names no token: it may be one the party can't see.
                raise EdgeRefused("a remembered size does not change")
            continue
        held[(f.map_id, f.token, f.ref)] = f
        new.append(f)
    if not new:
        return document, None
    after = document.model_copy(update={"sizes": (*document.sizes, *new)})
    payload = {"sizes": [f.model_dump(mode="json") for f in new]}
    return after, AppliedEdge("size", None, _instance(document), payload=payload)


def place_after(
    document: TurnCoordination, creator: SubjectReference, member: SubjectReference
) -> tuple[TurnCoordination, AppliedEdge]:
    """*document* with *member*, a creature *creator* just made (CRD Issue
    15d: a severed Troll Limb, which "acts immediately after the troll's
    turn"), placed in the order directly after *creator* and any it placed
    there before, on its total; or :class:`EdgeRefused`. Pure.

    The round keeps its place: whoever began last stays the last to have
    begun, so a member placed after a creator whose turn just ended is next
    (even where the round had wrapped), and one placed before that point
    first acts in the next round."""
    encounter = document.encounter
    if encounter is None:
        raise EdgeRefused("no encounter is being tracked")
    order = encounter.order
    subjects = [e.subject for e in order]
    if creator not in subjects:
        raise EdgeRefused(f"creature {creator.subject_id} is not in the order")
    if member in subjects:
        raise EdgeRefused(f"creature {member.subject_id} is already in the order")
    at = subjects.index(creator)
    placed = {p.member for p in encounter.placed if p.creator == creator}
    spot = at + 1
    while spot < len(order) and order[spot].subject in placed:
        spot += 1
    # The last combatant to begin a turn, and the round that turn was in.
    began = encounter.upcoming - 1
    round_ = encounter.round
    if began < 0:
        began, round_ = len(order) - 1, round_ - 1
    if round_ < 1:
        began, round_ = -1, 1  # nobody has begun a turn in this encounter
    if spot <= began:
        began += 1
    after = (
        *order[:spot],
        InitiativeEntry(subject=member, total=order[at].total),
        *order[spot:],
    )
    upcoming = began + 1
    if upcoming == len(after):
        upcoming, round_ = 0, round_ + 1
    try:
        moved = Encounter.model_validate(
            {
                **encounter.model_dump(),
                "order": after,
                "upcoming": upcoming,
                "round": round_,
                "placed": (
                    *encounter.placed,
                    PlacedAfter(creator=creator, member=member),
                ),
            }
        )
    except ValueError as exc:
        raise EdgeRefused(f"not an Initiative order: {exc}") from exc
    payload = {"creator": creator.model_dump(mode="json")}
    return document.model_copy(update={"encounter": moved}), AppliedEdge(
        "placed_after", member, _instance(document), payload=payload
    )


def leave(
    document: TurnCoordination, subject: SubjectReference
) -> tuple[TurnCoordination, AppliedEdge]:
    """*document* with *subject* out of the Initiative order, or
    :class:`EdgeRefused`. Pure."""
    encounter = document.encounter
    if encounter is None:
        raise EdgeRefused("no encounter is being tracked")
    if document.active is not None and document.active.subject == subject:
        raise EdgeRefused(
            f"{subject.kind} {subject.subject_id}'s turn is active; end it before "
            "it leaves the Initiative order"
        )
    try:
        after = encounter.without(subject)
    except ValueError as exc:
        raise EdgeRefused(f"{subject.kind} {subject.subject_id}: {exc}") from exc
    return document.model_copy(update={"encounter": after}), AppliedEdge(
        "leave", subject, _instance(document)
    )


def record_move(
    document: TurnCoordination,
    subject: SubjectReference,
    feet: int,
    squares: tuple[str, ...] = (),
) -> tuple[TurnCoordination, AppliedEdge]:
    """*document* after the active combatant moved *feet* in its turn, or
    :class:`EdgeRefused`: there must be an encounter and it must be
    *subject*'s turn. Pure.

    *squares* are the squares it travelled on the map, from where it set out
    (issue #211 M2c3): they carry on its route when they set out where the
    route ends, and start a new one otherwise. A move with none leaves no
    route, since nothing says where it went."""
    encounter = document.encounter
    active = document.active
    if encounter is None:
        raise EdgeRefused("no encounter is being tracked")
    if active is None or active.subject != subject:
        raise EdgeRefused(
            f"it is not {subject.kind} {subject.subject_id}'s turn, so it can't "
            "move in the encounter"
        )
    if feet < 0:
        raise EdgeRefused("a move spends no negative distance")
    spent = encounter.movement_spent_ft + feet
    route = encounter.travelled
    if squares and route and squares[0] == route[-1]:
        route = (*route, *squares[1:])
    else:
        route = squares
    after = encounter.model_copy(
        update={"movement_spent_ft": spent, "travelled": route}
    )
    payload: dict[str, Any] = {"feet": feet}
    if squares:
        payload["squares"] = list(squares)
    return document.model_copy(update={"encounter": after}), AppliedEdge(
        "move", subject, active.instance, payload=payload
    )


def attacked(
    document: TurnCoordination, subject: SubjectReference
) -> tuple[TurnCoordination, AppliedEdge]:
    """*document* after the active combatant attacked (issue #211 M2c3): the
    route it travelled before no longer leads up to a later hit, so a later
    attack's charge reads only what it moves after this one. Raises
    :class:`EdgeRefused` unless it is *subject*'s turn in an encounter."""
    encounter = document.encounter
    active = document.active
    if encounter is None or active is None or active.subject != subject:
        raise EdgeRefused(
            f"it is not {subject.kind} {subject.subject_id}'s turn in an encounter"
        )
    after = encounter.model_copy(update={"travelled": ()})
    return document.model_copy(update={"encounter": after}), AppliedEdge(
        "attacked", subject, active.instance
    )


def route_of(document: TurnCoordination, subject: SubjectReference) -> tuple[str, ...]:
    """The route *subject* travelled since its turn began or it last
    attacked; none unless it is the active combatant in an encounter."""
    encounter = document.encounter
    active = document.active
    if encounter is None or active is None or active.subject != subject:
        return ()
    return encounter.travelled


def take_reaction(
    document: TurnCoordination,
    subject: SubjectReference,
    *,
    every_turn: bool = False,
) -> tuple[TurnCoordination, AppliedEdge]:
    """*document* after *subject* takes its Reaction, spent until the start of
    its next turn, ending any Ready it holds (15b-43), or
    :class:`EdgeRefused`: there must be an encounter with *subject* in its
    order, and its Reaction unspent. Pure.

    *every_turn* (#231 M1): the caller read a typed allowance of one Reaction
    on every turn of combat on *subject*'s certified template (C27
    ``creature_reaction_allowance``, the Marilith's Reactive). A Reaction it
    spent in an earlier turn is then renewed (:func:`reaction_renewable`) and
    this one replaces it, so the record still holds one per subject. One
    taken in the active turn, or recorded naming no turn, still refuses.

    The logged event is unchanged (no payload): a logged take on a spent
    subject can only have been a renewal, so :func:`replay` infers it. Keeping
    a Ready past a per-turn Reaction is :func:`react`'s."""
    encounter = document.encounter
    if encounter is None:
        raise EdgeRefused("a Reaction is taken only in an encounter")
    if subject not in {e.subject for e in encounter.order}:
        raise EdgeRefused(
            f"{subject.kind} {subject.subject_id} is not in the Initiative order"
        )
    if encounter.reaction_spent(subject) and not (
        every_turn and reaction_renewable(document, subject)
    ):
        raise EdgeRefused(
            f"{subject.kind} {subject.subject_id} already took its Reaction; it "
            + (
                "has another on the next turn of combat"
                if every_turn
                else "has another at the start of its next turn"
            )
        )
    spent = ReactionSpent(
        subject=subject,
        ends=TurnBoundEnd(boundary="start", of=subject),
        taken_in_turn=document.active.instance if document.active else None,
    )
    after = encounter.model_copy(
        update={
            "reactions_spent": (
                *(r for r in encounter.reactions_spent if r.subject != subject),
                spent,
            ),
            # Its Ready, if any, could not fire again before it ends.
            "readied": tuple(r for r in encounter.readied if r.reactor != subject),
        }
    )
    return document.model_copy(update={"encounter": after}), AppliedEdge(
        "reaction", subject, _instance(document)
    )


def react(
    document: TurnCoordination,
    subject: SubjectReference,
    *,
    every_turn: bool = False,
    fires_ready: bool = False,
) -> tuple[TurnCoordination, tuple[AppliedEdge, ...]]:
    """:func:`take_reaction`, keeping a per-turn holder's Ready (#231 M1;
    rules glossary, Ready; Reactive). Taken in a turn under the allowance
    (*every_turn*), a Reaction other than the Ready firing (*fires_ready*)
    leaves the Ready: it can't fire this turn, whose Reaction is spent, and
    may fire on a later one until it expires at the start of its holder's
    turn. The kept Ready is logged as a second event (:func:`kept_ready`).
    Between turns, or for anyone else, the take is an ordinary one."""
    held = readied(document, subject)
    after, taken = take_reaction(document, subject, every_turn=every_turn)
    if held is None or not every_turn or fires_ready or document.active is None:
        return after, (taken,)
    after, kept = kept_ready(after, held)
    return after, (taken, kept)


def kept_ready(
    document: TurnCoordination, readied_action: ReadiedAction
) -> tuple[TurnCoordination, AppliedEdge]:
    """*document* with *readied_action* held again by its reactor, which just
    took a per-turn Reaction in the active turn (:func:`react`), its spent
    record marked so (``ReactionSpent.every_turn``); or :class:`EdgeRefused`.
    Logged as a ``ready`` event while its reactor's Reaction is spent in the
    active turn, which a Ready readied with :func:`ready` never is (a spent
    Reaction would end it), so :func:`replay` tells them apart. Pure."""
    encounter = document.encounter
    active = document.active
    subject = readied_action.reactor
    if encounter is None or active is None:
        raise EdgeRefused("a Ready is kept past a Reaction only in a turn")
    if encounter.readied_by(subject) is not None or not reaction_spent_this_turn(
        document, subject
    ):
        raise EdgeRefused(
            f"{subject.kind} {subject.subject_id} took no Reaction this turn that "
            "would leave its Ready"
        )
    after = encounter.model_copy(
        update={
            "reactions_spent": tuple(
                r.model_copy(update={"every_turn": True}) if r.subject == subject else r
                for r in encounter.reactions_spent
            ),
            "readied": (*encounter.readied, readied_action),
        }
    )
    return document.model_copy(update={"encounter": after}), AppliedEdge(
        "ready",
        subject,
        active.instance,
        payload=readied_action.model_dump(mode="json"),
    )


def reaction_renewable(document: TurnCoordination, subject: SubjectReference) -> bool:
    """Whether *subject*'s spent Reaction was recorded taken in a turn that is
    not the active one (#231 M1): a holder with one Reaction on every turn of
    combat has another now. ``False`` when it is unspent, no turn is active,
    or the record names no turn (stored before ``taken_in_turn``, or taken
    between turns), since which turn it belongs to is then unknown."""
    encounter = document.encounter
    active = document.active
    if encounter is None or active is None:
        return False
    return any(
        r.subject == subject
        and r.taken_in_turn is not None
        and r.taken_in_turn != active.instance
        for r in encounter.reactions_spent
    )


def ready(
    document: TurnCoordination,
    readied_action: ReadiedAction,
    *,
    every_turn: bool = False,
) -> tuple[TurnCoordination, AppliedEdge]:
    """*document* after the active combatant readies *readied_action*
    (ADR-015b 15b-43, issue #211 M2c), or :class:`EdgeRefused`: there must
    be an encounter, it must be the reactor's turn, and it holds no Ready
    already. The action it costs is spent by the Turn's economy. Pure.

    #231 M1: a reactor whose Reaction is spent (on its own turn, so this
    turn's) can't hold a Ready, which would need that Reaction: refused
    before any change, as the record could not be read back. Under a typed
    per-turn allowance (*every_turn*) its next Reaction comes on the next
    turn of combat, so the Ready is held past it (:func:`kept_ready`, the
    same logged event, which :func:`replay` reads the same way)."""
    encounter = document.encounter
    subject = readied_action.reactor
    if encounter is None:
        raise EdgeRefused("a Ready is held only in an encounter")
    active = document.active
    if active is None or active.subject != subject:
        raise EdgeRefused(
            f"it is not {subject.kind} {subject.subject_id}'s turn, so it can't "
            "ready an action"
        )
    if encounter.readied_by(subject) is not None:
        raise EdgeRefused(
            f"{subject.kind} {subject.subject_id} already holds a readied action"
        )
    if encounter.reaction_spent(subject):
        if not every_turn:
            raise EdgeRefused(
                f"{subject.kind} {subject.subject_id} took its Reaction this turn, "
                "so a Ready it holds could not fire before it ends"
            )
        return kept_ready(document, readied_action)
    after = encounter.model_copy(
        update={"readied": (*encounter.readied, readied_action)}
    )
    return document.model_copy(update={"encounter": after}), AppliedEdge(
        "ready",
        subject,
        active.instance,
        payload=readied_action.model_dump(mode="json"),
    )


def readied(
    document: TurnCoordination, subject: SubjectReference
) -> ReadiedAction | None:
    """The Ready *subject* holds, ``None`` outside an encounter or when it
    holds none."""
    encounter = document.encounter
    return None if encounter is None else encounter.readied_by(subject)


def reaction_spent(document: TurnCoordination, subject: SubjectReference) -> bool:
    """Whether *subject*'s Reaction is spent; ``False`` outside an encounter
    (a Reaction is taken in none)."""
    encounter = document.encounter
    return encounter is not None and encounter.reaction_spent(subject)


def reaction_spent_this_turn(
    document: TurnCoordination, subject: SubjectReference
) -> bool:
    """Whether *subject*'s spent Reaction was taken in the active turn, as
    recorded (#231 M1); ``False`` when it is unspent, no turn is active, or
    the record names no turn. A per-turn Reaction (the Marilith's Reactive)
    is spent only then; otherwise whether it has one is unknown here."""
    encounter = document.encounter
    active = document.active
    if encounter is None or active is None:
        return False
    return any(
        r.subject == subject and r.taken_in_turn == active.instance
        for r in encounter.reactions_spent
    )


def spent_ft(document: TurnCoordination, subject: SubjectReference) -> int | None:
    """What *subject* has moved in its active combatant turn, ``None`` when
    no encounter is tracked. Raises :class:`EdgeRefused` in an encounter
    when it is not *subject*'s turn (nothing prices a move outside it)."""
    encounter = document.encounter
    if encounter is None:
        return None
    active = document.active
    if active is None or active.subject != subject:
        raise EdgeRefused(
            f"it is not {subject.kind} {subject.subject_id}'s turn, so it can't "
            "move in the encounter"
        )
    return encounter.movement_spent_ft


def use_event(
    document: TurnCoordination, subject: SubjectReference, key: str
) -> tuple[TurnCoordination, AppliedEdge]:
    """:func:`take_use`, with the event that records it."""
    after = take_use(document, subject, key)
    assert after.active is not None
    return after, AppliedEdge("use", subject, after.active.instance, key)


def logged(session: Session, story_id: UUID) -> list[tuple[str, AppliedEdge]]:
    """The story's logged events, in sequence order, as :func:`replay` takes
    them."""
    rows = session.execute(
        sa.select(RpgTurnEdgeORM)
        .where(RpgTurnEdgeORM.story_id == str(story_id))
        .order_by(RpgTurnEdgeORM.sequence)
    ).scalars()
    return [
        (
            r.turn_id,
            AppliedEdge(
                r.kind,
                (
                    SubjectReference.model_validate(
                        {"kind": r.subject_kind, "subject_id": r.subject_id}
                    )
                    if r.subject_kind is not None
                    else None
                ),
                r.turn_instance,
                r.use_key,
                r.payload,
            ),
        )
        for r in rows
    ]


def replay(events: list[tuple[str, AppliedEdge]]) -> TurnCoordination:
    """The coordination document the logged events rebuild, from an empty
    one: each ``(delivered turn id, event)`` in sequence order."""
    document = TurnCoordination()
    begun: set[str] = set()
    for turn_id, event in events:
        if event.kind == "use":
            assert event.key is not None and event.subject is not None
            document = take_use(document, event.subject, event.key)
            continue
        if event.kind == "start_encounter":
            assert event.payload is not None
            document, _ = start_encounter(
                document,
                tuple(
                    InitiativeEntry.model_validate(e) for e in event.payload["order"]
                ),
                encounter_id=UUID(event.payload["encounter_id"]),
                sunlight=_logged_sunlight(event.payload),
            )
            continue
        if event.kind == "end_encounter":
            document, _ = end_encounter(document)
            continue
        if event.kind == "join":
            assert event.payload is not None
            document, _ = join(
                document,
                tuple(
                    InitiativeEntry.model_validate(e) for e in event.payload["order"]
                ),
                _logged_sunlight(event.payload),
            )
            continue
        if event.kind == "sunlight":
            assert event.payload is not None
            document, _ = reassess(document, _logged_sunlight(event.payload))
            continue
        if event.kind == "size":
            assert event.payload is not None
            document, _ = remember_sizes(
                document,
                tuple(SizeFinding.model_validate(f) for f in event.payload["sizes"]),
            )
            continue
        assert event.subject is not None
        if event.kind == "leave":
            document, _ = leave(document, event.subject)
            continue
        if event.kind == "placed_after":
            assert event.payload is not None
            document, _ = place_after(
                document,
                SubjectReference.model_validate(event.payload["creator"]),
                event.subject,
            )
            continue
        if event.kind == "move":
            assert event.payload is not None
            document, _ = record_move(
                document,
                event.subject,
                event.payload["feet"],
                tuple(event.payload.get("squares", ())),
            )
            continue
        if event.kind == "attacked":
            document, _ = attacked(document, event.subject)
            continue
        if event.kind == "reaction":
            # #231 M1: a take logged on a spent subject was a renewal (live,
            # anything else refused); no earlier log holds one.
            document, _ = take_reaction(
                document,
                event.subject,
                every_turn=reaction_spent(document, event.subject),
            )
            continue
        if event.kind == "ready":
            assert event.payload is not None
            action = ReadiedAction.model_validate(event.payload)
            kept = reaction_spent_this_turn(document, action.reactor)
            document, _ = (kept_ready if kept else ready)(document, action)
            continue
        document, _ = apply_edge(
            document, event.kind, event.subject, begun_this_turn=turn_id in begun
        )
        if event.kind == "begin":
            begun.add(turn_id)
    return document


#: Once-per-turn uses counted on every creature's turn, not only the user's:
#: Sneak Attack's "Once per turn" (classes.md, Rogue: Sneak Attack) and
#: Stunning Strike's (Monk; #231 M2).
ANY_TURN_USES = frozenset(
    {
        "classes.rogue.sneak_attack/sneak_attack",
        "classes.monk.stunning_strike/stunning_strike",
        # Colossus Slayer's "only once per turn" (Hunter's Prey; #231 M2).
        "classes.ranger.hunter.hunters_prey/colossus_slayer",
        # Savage Attacker's "Once per turn" (feats.md:49; #231 M2).
        "feats.savage_attacker/savage_attacker",
    }
)
#: #231 M2 gear: a hazard's "first time on a turn" / "once per turn", per
#: placed instance (``hazard:<instance>``), on any creature's turn.
ANY_TURN_PREFIXES = ("hazard:",)


def take_use(
    document: TurnCoordination, subject: SubjectReference, key: str
) -> TurnCoordination:
    """*document* after *subject* takes its once-per-turn *key* use, or
    :class:`EdgeRefused`: it must be *subject*'s active turn, and unused.
    A use in :data:`ANY_TURN_USES` is once per turn of any creature (#231
    M2: Sneak Attack on an Opportunity Attack), so it needs only an active
    turn."""
    active = document.active
    any_turn = key in ANY_TURN_USES or key.startswith(ANY_TURN_PREFIXES)
    if active is None or (active.subject != subject and not any_turn):
        raise EdgeRefused(
            f"{key} is once per turn, and it is not {subject.kind} "
            f"{subject.subject_id}'s turn"
        )
    use = TurnUse(instance=active.instance, subject=subject, key=key)
    if use in document.uses:
        raise EdgeRefused(f"{key} was already used this turn")
    return document.model_copy(update={"uses": (*document.uses, use)})


def commit(
    session: Session,
    read_state: StoredCoordination,
    after: TurnCoordination,
    edges: tuple[AppliedEdge, ...],
    *,
    turn_id: UUID,
    now: str,
) -> int:
    """Write *after* over the revision the turn read and append *edges*;
    returns the new revision. A concurrent change raises
    :class:`StaleRevisionError` so the delivery transaction rolls back --
    including when the turn only read the coordination (its timing fed an
    effect) and writes nothing: the read is still rechecked."""
    story = str(read_state.story_id)
    if not edges and after == read_state.document:
        current = session.execute(
            sa.select(RpgTurnCoordinationORM.revision).where(
                RpgTurnCoordinationORM.story_id == story
            )
        ).scalar_one_or_none()
        if (current or 0) != read_state.revision:
            raise StaleRevisionError(f"story {story}'s turn coordination changed")
        return read_state.revision
    revision = read_state.revision + 1
    document = after.model_dump(mode="json")
    if read_state.revision == 0:
        if session.get(RpgTurnCoordinationORM, story) is not None:
            raise StaleRevisionError(f"story {story}'s turn coordination changed")
        session.add(
            RpgTurnCoordinationORM(
                story_id=story, revision=revision, document=document, updated_at=now
            )
        )
        session.flush()
    else:
        result = session.execute(
            sa.update(RpgTurnCoordinationORM)
            .where(
                RpgTurnCoordinationORM.story_id == story,
                RpgTurnCoordinationORM.revision == read_state.revision,
            )
            .values(revision=revision, document=document, updated_at=now)
        )
        if result.rowcount != 1:  # type: ignore[attr-defined]
            raise StaleRevisionError(f"story {story}'s turn coordination changed")
    last = session.execute(
        sa.select(sa.func.max(RpgTurnEdgeORM.sequence)).where(
            RpgTurnEdgeORM.story_id == story
        )
    ).scalar()
    for offset, edge in enumerate(edges, start=1):
        session.add(
            RpgTurnEdgeORM(
                edge_id=str(uuid4()),
                story_id=story,
                sequence=(last or 0) + offset,
                turn_id=str(turn_id),
                kind=edge.kind,
                subject_kind=edge.subject.kind if edge.subject else None,
                subject_id=str(edge.subject.subject_id) if edge.subject else None,
                turn_instance=edge.instance,
                coordination_revision=read_state.revision,
                use_key=edge.key,
                payload=edge.payload,
                recorded_at=now,
            )
        )
    session.flush()
    return revision
