"""Opportunity Attack triggers on a move (issue #211 M2b, ADR-015b 15b-42).

Code checks every trigger before anyone is offered the attack. For each
creature combatant whose token stands on the map, a trigger holds when:

* an encounter is tracked and the creature is in its Initiative order, on
  another side from the mover, with its Reaction unspent (15b-48);
* it is not dead or Incapacitated, and it can see the mover at the
  interruption point: the mapper's geometric sight from one of its squares
  to one of the mover's, that square lit (with any light the mover carries
  there), the creature not Blinded and the mover not Invisible, with any
  door the move opened on the way standing open;
* it has an eligible melee attack (15b-38): a printed melee (or melee or
  ranged) entry of its Action section that the roster executes, with a use
  left; a creature with only ranged attacks has none, and neither has a
  familiar, which can't attack (Find Familiar);
* the move, which the mover makes with its own speed, leaves that attack's
  reach (``glossary.reach``; default 5 ft), measured between the nearest
  squares the two occupy, and the mover did not Disengage.

The interruption point is the last square inside the reach, since the attack
occurs right before the mover leaves it (15b-40). Each attack's reach counts:
a creature whose attacks reach differently (a Wyvern's Bite and Sting) has a
trigger where the move leaves each, offering the attacks whose reach it
leaves there, and a move that leaves a reach, comes back and leaves it again
triggers again. The creature takes at most one, since taking one spends its
Reaction; a declined one spends nothing. A move with no tracked
encounter has no trigger, so a move outside combat is never interrupted.

A trigger square in darkness is refused: whether the creature sees the mover
there turns on senses (Darkvision) the accepted authority leaves untyped, so
code cannot judge it and will not guess.

A Marilith's Reactive gives it one Reaction on every turn of combat (#231
M1), and the record keeps a spent Reaction until its own next turn. Where
its certified template types that allowance (C27, :func:`every_turn`; never
by name alone), a Reaction recorded spent in an earlier turn is renewed: the
trigger is offered and its take replaces the record. One spent in the active
turn is passed over. A Ready it holds is kept by a take (it may still fire
on a later turn before it expires, rules glossary, Ready) and its own
trigger is passed over in the turn its Reaction was spent. Untyped (C26), a
trigger it would be offered refuses when the record names no turn (stored
before it, or taken between turns), when its Reaction is spent from an
earlier turn, or when it holds a Ready. A Hydra's
Reactive Heads give it extra Reactions only for Opportunity Attacks (:9765),
which the record (one per combatant) can't keep: its trigger refuses where
offered once its Reaction is spent or while it holds a Ready, and a move
giving it more than one trigger refuses.

This module decides nothing about the attack itself: the GameMaster decides
whether each creature takes it (15b-44), and the 15c creature attack resolves
it.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from afterworlds.ingestion.mechanical.representation import (
    ConditionKind,
    CreatureAttackFact,
    CreatureAttackRange,
    EntrySection,
)
from afterworlds.mapper import coords, heights
from afterworlds.mapper.geometry import (
    edge_between,
    lit_areas,
    seen_squares,
)
from afterworlds.mapper.models import (
    Snapshot,
    Square,
    Token,
    door_lines,
    door_sides,
    token_squares,
)
from afterworlds.mapper.views import PARTY
from afterworlds.models.dnd5e_state import SubjectReference, TurnCoordination
from afterworlds.models.rpg import (
    ResolvedAdjudicationRecord,
    RollProposal,
    SubjectRef,
)
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.conditions import effective
from afterworlds.pipeline.rpg.familiars import is_familiar
from afterworlds.services.dnd5e_state.coordination import (
    reaction_renewable,
    reaction_spent,
    reaction_spent_this_turn,
)
from afterworlds.services.dnd5e_state.turn import TurnCreature, TurnSubject

__all__ = [
    "along",
    "OpportunityTrigger",
    "ReactorRefusal",
    "can_shut",
    "creature_tokens",
    "crosses",
    "decisions",
    "entries_into",
    "in_order",
    "readied_bands",
    "readied_entry",
    "ready_triggers",
    "eligible_reaches",
    "every_turn",
    "fires_ready",
    "leaves_reach",
    "material",
    "may_still_react",
    "opportunity_triggers",
    "per_turn_holder",
    "renews",
    "stopped_by",
    "EXTRA_OPPORTUNITY",
    "KEEP_GOING",
    "KEEP_GOING_SOURCE",
    "STOP_HERE",
    "trigger_id",
]

#: The reach of a melee attack that prints none (``glossary.reach``).
DEFAULT_REACH_FT = 5
_CREATURE = "creature:"


@dataclass(frozen=True)
class OpportunityTrigger:
    """One creature's Opportunity Attack on the move, checked in code."""

    trigger_id: str
    reactor: SubjectReference
    token_id: str
    #: Index into the travelled squares of the interruption point: the step
    #: from it to the next square leaves the reach.
    step: int
    square: Square
    reach_ft: int
    #: The creature's printed entries it may make the attack with: its
    #: eligible melee entries whose reach the move leaves here, or its
    #: readied entry.
    entries: tuple[str, ...]
    #: An Opportunity Attack, as the mover leaves the square at ``step``, or
    #: the creature's Ready (issue #211 M2c), as the mover enters it.
    kind: Literal["opportunity_attack", "ready"] = "opportunity_attack"
    #: The range bands the attack may be made at from there: within reach
    #: for an Opportunity Attack; for a readied attack, as the distance
    #: there and the entry's reach and ranges allow.
    bands: tuple[str, ...] = ("within_reach",)
    #: The distance between the two there, for a readied attack.
    distance_ft: int | None = None
    #: Whether the trigger is on the move's last square, where nothing is
    #: left to keep going along.
    last: bool = False
    #: The door a creature readied to shut (issue #211 M2c), for a Ready
    #: whose response is a door rather than an attack.
    door_id: str | None = None
    #: Whether that door stands across the rest of the route from here, so
    #: that shutting it changes the move.
    bars: bool = False
    #: #231 M2: whether the mover's flight is aloft at the interruption point,
    #: so a hit there that leaves it unable to stay up ends the move with its
    #: fall, with no route left to keep going along (ADR-015b 15b-45).
    aloft: bool = False

    @property
    def on_entry(self) -> bool:
        """Whether the trigger comes as the mover enters its square (a
        Ready), before any door it opens from there, rather than as it
        leaves (an Opportunity Attack)."""
        return self.kind == "ready"

    def ledger(self) -> dict[str, object]:
        """What the GameMaster is shown to decide it."""
        shown: dict[str, object] = {
            "trigger_id": self.trigger_id,
            "kind": self.kind,
            "reactor": {
                "kind": self.reactor.kind,
                "subject_id": str(self.reactor.subject_id),
            },
            "token": self.token_id,
            "interruption_point": coords.label(self.square),
            "entries": list(self.entries),
        }
        if self.door_id is not None:
            shown["response"] = "close_door"
            shown["door"] = self.door_id
            shown["door_across_route"] = self.bars
        elif self.kind == "ready":
            shown["range"] = list(self.bands)
            shown["distance_ft"] = self.distance_ft
        else:
            shown["reach_ft"] = self.reach_ft
        return shown


def trigger_id(token_id: str, step: int, square: Square) -> str:
    """A trigger's id: the reactor and its interruption point, by its index
    among the squares travelled and its label. A reactor can have more than
    one trigger on a move (one where the move leaves each reach, or a reach
    left again); it takes at most one."""
    return f"opportunity_attack:{token_id}:{step}:{coords.label(square)}"


def creature_tokens(snap: Snapshot) -> dict[str, SubjectReference]:
    """Each placed creature token and the creature it stands for."""
    from uuid import UUID

    out: dict[str, SubjectReference] = {}
    for token in snap.tokens:
        if not token.ref.startswith(_CREATURE) or token.square is None:
            continue
        try:
            subject_id = UUID(token.ref[len(_CREATURE) :])
        except ValueError:
            continue
        out[token.token_id] = SubjectReference(kind="creature", subject_id=subject_id)
    return out


def _has(subject: TurnSubject, kind: ConditionKind) -> bool:
    assert subject.index is not None
    return any(e.condition is kind for e in effective(subject, subject.index))


def _eligible(creature: TurnCreature) -> list[CreatureAttackFact]:
    """The creature's melee attacks an Opportunity Attack can be made with.
    A familiar has none: "A familiar can't attack" (Find Familiar)."""
    from afterworlds.pipeline.rpg.creature_attacks import _attack_fact
    from afterworlds.pipeline.rpg.creature_effects import usable
    from afterworlds.pipeline.rpg.defense import facts_of
    from afterworlds.pipeline.rpg.defense import template as template_of

    assert creature.index is not None
    if is_familiar(creature):
        return []
    out: list[CreatureAttackFact] = []
    for fact in facts_of(creature.index, template_of(creature)):
        if (
            not isinstance(fact, CreatureAttackFact)
            or fact.section is not EntrySection.ACTION
            or fact.kind is CreatureAttackRange.RANGED
        ):
            continue
        try:
            _attack_fact(creature, fact.entry)
            usable(creature, fact.entry)
        except AdjudicationRefusal:
            continue  # not executable here, or no use left: not offered
        out.append(fact)
    return out


def along(
    snap: Snapshot,
    mover: Token,
    travelled: Sequence[Square],
    surfaces: tuple[tuple[Square, int], ...] = (),
    z_ft: Sequence[int] = (),
) -> list[Token]:
    """*mover* where it is at each square of *travelled*, as high as the move
    has it there: on the surface it stands on, or over a pit it jumps. The
    party steps onto a pit it hasn't found as onto floor. A flight's heights
    (*z_ft*, from its start: ``MoveIntent.z_ft``) are where it flies."""
    known = heights.as_told(snap) if mover.side == PARTY else snap
    at = (
        tuple(z_ft[: len(travelled)])
        if z_ft
        else heights.crossing_heights(known, mover, travelled, dict(surfaces))
    )
    return [
        heights.at_height(snap, mover, s, z) for s, z in zip(travelled, at, strict=True)
    ]


def _at(snap: Snapshot, placed: Token, doors: set[str]) -> Snapshot:
    """*snap* with the mover as *placed* and *doors* open."""
    tokens = tuple(placed if t.token_id == placed.token_id else t for t in snap.tokens)
    features = tuple(
        f.model_copy(update={"state": "open"}) if f.feature_id in doors else f
        for f in snap.features
    )
    return snap.model_copy(update={"tokens": tokens, "features": features})


def _sees(
    snap: Snapshot, reactor: Token, mover: Token, lit: frozenset[str]
) -> bool | None:
    """Whether *reactor* geometrically sees any square *mover* occupies, one of
    them lit (``None``: it sees only dark ones, so sight there is not
    judged)."""
    seen = seen_squares(snap, reactor, mover)
    visible = [s for s in token_squares(mover) if s in seen]
    if not visible:
        return False
    for square in visible:
        areas = [a for a in snap.areas if a.contains(square)]
        if any(a.area_id in lit for a in areas):
            return True
    return None


def sees_at(
    snap: Snapshot,
    *,
    reactor: Token,
    mover: Token,
    doors: set[str],
) -> bool | None:
    """Whether *reactor* sees *mover* where it is placed, with *doors*
    open, judged as :func:`opportunity_triggers` judges a creature reactor's
    sight (``None``: only dark squares of it are in view)."""
    scene = _at(snap, mover, doors)
    return _sees(scene, reactor, mover, lit_areas(scene))


def _reach(attack: CreatureAttackFact) -> int:
    return attack.reach_ft or DEFAULT_REACH_FT


def eligible_reaches(creature: TurnCreature) -> list[int]:
    """The reach of each melee attack *creature* could make an Opportunity
    Attack with (none for a familiar)."""
    return [_reach(a) for a in _eligible(creature)]


def leaves_reach(
    snap: Snapshot, path: Sequence[Token], token: Token, reach_ft: int
) -> bool:
    """Whether the move along *path* (:func:`along`) leaves *reach_ft* of
    *token* at any step, up and down included: from within it to beyond it.
    A gap that can't be measured counts as leaving, so a doubt refuses."""
    gaps = [heights.distance_between_ft(snap, m, token) for m in path]
    for da, db in zip(gaps, gaps[1:], strict=False):
        if da is None or db is None:
            return True
        if da <= reach_ft < db:
            return True
    return False


def _crossings(
    snap: Snapshot,
    path: Sequence[Token],
    token: Token,
    attacks: list[CreatureAttackFact],
) -> list[tuple[int, list[CreatureAttackFact]]]:
    """Each step of *path* (the mover at each square it travels) that leaves the
    reach of one or more of *attacks* (15b-42), with those attacks: from
    within an attack's reach of *token* to beyond it. A mover that comes back
    into a reach and leaves it again leaves it again."""
    out: list[tuple[int, list[CreatureAttackFact]]] = []
    gaps = [heights.distance_between_ft(snap, m, token) for m in path]
    for i, (da, db) in enumerate(zip(gaps, gaps[1:], strict=False)):
        if da is None or db is None:
            return []
        crossed = [x for x in attacks if da <= _reach(x) < db]
        if crossed:
            out.append((i, crossed))
    return out


#: #231 M1, Reactive Heads: "For each head the hydra has beyond one, it gets
#: an extra Reaction that can be used only for Opportunity Attacks" (:9765).
#: No state records its heads or those extra Reactions.
EXTRA_OPPORTUNITY = frozenset({"monsters.hydra.hydra"})


class ReactorRefusal(AdjudicationRefusal):
    """A guarded refusal naming one reactor (#231 M1: Reactive, Reactive
    Heads, a Ready it holds; AC6: its square dark, its distance unmeasurable,
    or its creature unread). *token_id* lets the player-facing
    boundary withhold the detail when the party doesn't see that token
    (:meth:`.spatial_turn.SpatialTurnService.opportunities`)."""

    def __init__(
        self,
        token_id: str,
        detail: str,
        kind: RefusalKind = RefusalKind.UNSUPPORTED_CAPABILITY,
    ) -> None:
        super().__init__(kind, detail)
        self.token_id = token_id


def _per_turn_certified(token_id: str, creature: TurnCreature) -> None:
    """Refuse a trigger that only the typed per-turn allowance offers (a
    renewed Reaction, or one that keeps a Ready) unless the Reaction rule it
    replaces is the certified one (#231 M1, R4): ``glossary.reaction`` with
    the rest of the Opportunity Attack procedure, certified as
    ``decline_reaction`` pins it. The Sojourner-move route runs under no
    operation certificate, so this is its consuming read. The detail names no
    token or trait, so it reaches the player as it is."""
    from afterworlds.pipeline.rpg.capability import Operation, certify

    assert creature.index is not None  # noqa: S101 — every_turn read it
    try:
        certify(Operation.DECLINE_REACTION, creature.index)
    except AdjudicationRefusal as exc:
        raise ReactorRefusal(
            token_id,
            "this move can't be resolved here yet: a rule it rests on differs "
            "from the authority this adapter was certified against",
            exc.kind,
        ) from exc


def _holds(creature: TurnCreature, table: frozenset[str]) -> bool:
    """Whether *creature*'s certified template is in *table*."""
    from afterworlds.pipeline.rpg.defense import template

    recorded = creature.stored.state.template_record_key
    return recorded in table and template(creature) == recorded


def _reactive(creature: TurnCreature) -> bool:
    """Whether *creature* may have one Reaction on every turn of combat
    (:data:`.hit_reactions.EVERY_TURN`, the Marilith): a hold, which keeps
    its guards. Taking a renewed Reaction needs :func:`every_turn`."""
    from afterworlds.pipeline.rpg.hit_reactions import EVERY_TURN

    return _holds(creature, EVERY_TURN)


def every_turn(creature: TurnCreature) -> bool:
    """Whether *creature*'s certified template types one Reaction on every
    turn of combat (#231 M1, C27 ``creature_reaction_allowance``: Reactive,
    ``monsters-A-Z.md``:11143), a Traits entry, once, of exactly one per
    turn: the one count the record (one spent Reaction per combatant) keeps.
    ``False`` on an authority without it (C26 keeps Reactive in prose), so
    the name alone authorizes nothing."""
    from afterworlds.ingestion.mechanical.representation import (
        CreatureReactionAllowanceFact,
        EntrySection,
    )
    from afterworlds.pipeline.rpg.defense import facts_of, template

    if creature.index is None:
        return False  # no authority read: nothing typed
    found = [
        f
        for f in facts_of(creature.index, template(creature))
        if isinstance(f, CreatureReactionAllowanceFact)
    ]
    return (
        len(found) == 1
        and found[0].section is EntrySection.TRAIT
        and found[0].reactions_per_turn == 1
    )


def per_turn_holder(subject: TurnSubject | None) -> bool:
    """Whether *subject* takes its Reactions under a typed per-turn allowance
    (:func:`every_turn`): the ``every_turn`` a take of its commits with."""
    return isinstance(subject, TurnCreature) and every_turn(subject)


def fires_ready(trigger_id: str | None) -> bool:
    """Whether a take answering *trigger_id* is its reactor's Ready firing."""
    return trigger_id is not None and trigger_id.startswith(READY_PREFIX)


def renews(
    document: TurnCoordination, subject: SubjectReference, creature: TurnCreature
) -> bool:
    """Whether *creature*'s Reaction, recorded spent in an earlier turn of
    this encounter, is renewed for the active one and can be taken and
    recorded (#231 M1): its typed allowance (:func:`every_turn`) and a record
    naming that turn (:func:`.coordination.reaction_renewable`). Take it
    with ``take_reaction(..., every_turn=True)``."""
    return reaction_renewable(document, subject) and every_turn(creature)


def post_roll_spent(
    document: TurnCoordination, record: ResolvedAdjudicationRecord
) -> TurnCoordination:
    """*document* with *record*'s post-roll takes (Parry, Burst of
    Ingenuity) spent as the Turn's commit spends them (the orchestrator's
    ``_commit_coordination``): each holder in the Initiative order, a typed
    per-turn holder's under its allowance (#231 M1). A later operation of
    the same resolution then reads that Reaction as spent, as the commit
    will, until a turn start renews it."""
    from afterworlds.services.dnd5e_state.coordination import react

    for by in record.reactions_taken:
        holder = _ref(by)
        encounter = document.encounter
        if encounter is not None and holder in {e.subject for e in encounter.order}:
            document, _ = react(
                document, holder, every_turn=by in record.reactions_every_turn
            )
    return document


def renew_in_run(
    dice: object,
    document: TurnCoordination,
    subjects: dict[tuple[str, str], TurnSubject],
) -> None:
    """Let a sequence's *dice* ask again, after a turn start, every combatant
    whose Reaction *document* shows back (#231 M1). SRD 5.2.1 Reactions: a
    Reaction taken can't be taken again "until the start of your next turn";
    Reactive (C27 ``creature_reaction_allowance``) gives one "on every turn
    of combat". Both are read as the commit reads them (the holder's own
    turn start clears its record; :func:`renews`), so the run asks exactly
    where the commit would accept the take. A holder outside the Initiative
    order keeps the run's one take."""
    from afterworlds.pipeline.rpg.rerolls import _source_of

    source = _source_of(dice)
    renew = getattr(type(source), "renew", None)
    encounter = document.encounter
    if renew is None or encounter is None:
        return
    back = []
    for entry in encounter.order:
        ref = entry.subject
        creature = subjects.get((ref.kind, str(ref.subject_id)))
        if not reaction_spent(document, ref) or (
            isinstance(creature, TurnCreature) and renews(document, ref, creature)
        ):
            back.append((ref.kind, str(ref.subject_id)))
    renew(source, back)


def may_still_react(
    document: TurnCoordination, subject: SubjectReference, creature: TurnCreature
) -> bool:
    """Whether *creature*'s Reaction, recorded spent, may still leave it one
    the record can't keep (#231 M1): a Hydra's extra Reactions for
    Opportunity Attacks, or a Reactive Marilith's renewed on a later turn
    (not when spent in the active turn)."""
    return _holds(creature, EXTRA_OPPORTUNITY) or (
        _per_turn(creature) and not reaction_spent_this_turn(document, subject)
    )


def _per_turn(creature: TurnCreature) -> bool:
    """Held by name or typed (:func:`every_turn`): either keeps the trigger
    from being silently passed over."""
    return _reactive(creature) or every_turn(creature)


def opportunity_triggers(
    snap: Snapshot,
    *,
    mover_token: str,
    mover: TurnSubject,
    travelled: tuple[Square, ...],
    disengage: bool,
    document: TurnCoordination,
    creatures: dict[str, TurnCreature],
    opened: tuple[tuple[int, str], ...] = (),
    surfaces: tuple[tuple[Square, int], ...] = (),
    z_ft: Sequence[int] = (),
) -> tuple[OpportunityTrigger, ...]:
    """Every Opportunity Attack the move along *travelled* (the squares it
    passes, in order, from where it starts) triggers, ordered by where it
    interrupts the move and then by Initiative. *creatures* holds the
    creature each token stands for, read for the Turn; a combatant whose
    creature was not read refuses. *opened* holds each door the move opens,
    with the travelled square from which it stands open: sight and light are
    judged as the scene stands when the attack happens. *surfaces* is the
    move's own (``MoveIntent.surfaces``), *z_ft* a flight's heights: reach
    and sight count height (R10: straight up out of reach provokes)."""
    encounter = document.encounter
    if encounter is None or disengage or len(travelled) < 2:
        return ()
    moving = snap.token(mover_token)
    if moving is None:
        return ()
    order = [e.subject for e in encounter.order]
    if _has(mover, ConditionKind.INVISIBLE):
        return ()
    path = along(snap, moving, travelled, surfaces, z_ft)
    found: list[tuple[int, int, OpportunityTrigger]] = []
    for token_id, subject in creature_tokens(snap).items():
        token = snap.token(token_id)
        assert token is not None
        if token_id == mover_token or token.side == moving.side:
            continue
        if subject not in order:
            continue
        # #231 M1: a Reaction the record can't keep (a Hydra's extra ones for
        # Opportunity Attacks; a Reactive creature's from a turn not
        # recorded, or without its typed allowance), or a Ready that taking
        # this one would end, refuses where the trigger would be offered. A
        # typed Reactive one from an earlier recorded turn is renewed and
        # offered, and taking it keeps its Ready (coordination.take_reaction).
        # Any other spent Reaction is passed over, read or not.
        spent = reaction_spent(document, subject)
        creature = creatures.get(token_id)
        extra = creature is not None and _holds(creature, EXTRA_OPPORTUNITY)
        if spent and (
            creature is None or not may_still_react(document, subject, creature)
        ):
            continue
        if creature is None:
            raise ReactorRefusal(
                token_id,
                f"combatant {token_id} was not read for its Opportunity Attack",
                RefusalKind.MISSING_STATE,
            )
        typed = not extra and every_turn(creature)
        guarded = (spent and not (typed and reaction_renewable(document, subject))) or (
            encounter.readied_by(subject) is not None
            and (extra or (_reactive(creature) and not typed))
        )
        # Named as a target's own Reaction is (hit_reactions); no Ready named.
        trait = (
            "Reactive Heads may give it an extra Reaction"
            if extra
            else "Reactive may give it a Reaction"
        )
        death = creature.stored.state.death_state
        if death is not None and death.dead:
            continue  # a dead creature takes no Reaction
        if _has(creature, ConditionKind.INCAPACITATED) or _has(
            creature, ConditionKind.BLINDED
        ):
            continue
        attacks = _eligible(creature)
        if not attacks:
            continue
        for step, crossed in _crossings(snap, path, token, attacks):
            square = travelled[step]
            # The scene as it is when the attack happens: a torch the mover
            # carries lights the interruption point's area, and a door the
            # move opened on the way no longer blocks sight.
            scene = _at(snap, path[step], {d for i, d in opened if i <= step})
            sees = _sees(scene, token, path[step], lit_areas(scene))
            if sees is False:
                continue
            if sees is None:
                raise ReactorRefusal(
                    token_id,
                    f"the mover leaves {token_id}'s reach at "
                    f"{coords.label(square)}, which is dark: whether it sees the "
                    "mover there turns on senses the accepted authority leaves "
                    "untyped",
                )
            if guarded:
                raise ReactorRefusal(
                    token_id,
                    f"{token_id}'s {trait} for an Opportunity Attack at "
                    f"{coords.label(square)}, which is not executable here",
                )
            if typed and (spent or encounter.readied_by(subject) is not None):
                _per_turn_certified(token_id, creature)
            found.append(
                (
                    step,
                    order.index(subject),
                    OpportunityTrigger(
                        trigger_id=trigger_id(token_id, step, square),
                        reactor=subject,
                        token_id=token_id,
                        step=step,
                        square=square,
                        reach_ft=max(_reach(a) for a in crossed),
                        entries=tuple(a.entry for a in crossed),
                    ),
                )
            )
    triggers = tuple(t for _, _, t in sorted(found, key=lambda f: (f[0], f[1])))
    for t in triggers:
        held = creatures[t.token_id]
        if (
            _holds(held, EXTRA_OPPORTUNITY)
            and sum(u.reactor == t.reactor for u in triggers) > 1
        ):
            # The Hydra could take more than one; the record keeps one.
            raise ReactorRefusal(
                t.token_id,
                f"{t.token_id}'s Reactive Heads may give it more than one "
                "Opportunity Attack on this move, which is not executable here",
            )
    return triggers


# ---------------------------------------------------------------------------
# A GameMaster creature's Ready on the move (issue #211 M2c, 15b-43)
# ---------------------------------------------------------------------------


def entries_into(
    mover: Token, travelled: tuple[Square, ...], labels: tuple[str, ...]
) -> list[int]:
    """Each step of *travelled*, in order, at which *mover*'s squares enter
    the squares *labels* name from outside them."""
    wanted: set[Square] = set()
    for label in labels:
        try:
            wanted.add(coords.parse(label))
        except ValueError:
            continue

    def inside(square: Square) -> bool:
        placed = mover.model_copy(update={"square": square})
        return bool(wanted & set(token_squares(placed)))

    return [
        step
        for step in range(1, len(travelled))
        if inside(travelled[step]) and not inside(travelled[step - 1])
    ]


def readied_entry(creature: TurnCreature, entry: str) -> CreatureAttackFact:
    """The printed attack a creature readies (``glossary.ready``: one
    action, here an attack of its Action section, melee or ranged), executed
    here with a use left; a typed refusal otherwise. A familiar can't attack
    (Find Familiar), and a Multiattack is not one attack."""
    from afterworlds.pipeline.rpg.creature_attacks import _attack_fact
    from afterworlds.pipeline.rpg.creature_effects import usable

    if is_familiar(creature):
        raise AdjudicationRefusal(
            RefusalKind.INVALID_SELECTION, "a familiar can't attack, so can't ready one"
        )
    fact = _attack_fact(creature, entry)
    if fact.section is not EntrySection.ACTION:
        raise AdjudicationRefusal(
            RefusalKind.INVALID_SELECTION,
            f"{entry} is not an attack of the creature's actions, which a Ready "
            "takes",
        )
    usable(creature, entry)
    return fact


def readied_bands(fact: CreatureAttackFact, gap: int) -> tuple[str, ...]:
    """The range bands *fact* can be made at against a target *gap* feet
    away (``play.combat``): within reach for a melee attack, within normal
    range or beyond it within long range for a ranged one; empty when the
    target is beyond all of them."""
    bands: list[str] = []
    if fact.kind is not CreatureAttackRange.RANGED and gap <= _reach(fact):
        bands.append("within_reach")
    if fact.kind is not CreatureAttackRange.MELEE and fact.normal_range_ft:
        if gap <= fact.normal_range_ft:
            bands.append("within_normal_range")
        elif fact.long_range_ft is not None and gap <= fact.long_range_ft:
            bands.append("beyond_normal_within_long_range")
    return tuple(bands)


def ready_triggers(
    snap: Snapshot,
    *,
    mover_token: str,
    mover_ref: SubjectReference,
    mover: TurnSubject,
    travelled: tuple[Square, ...],
    document: TurnCoordination,
    creatures: dict[str, TurnCreature],
    opened: tuple[tuple[int, str], ...] = (),
    surfaces: tuple[tuple[Square, int], ...] = (),
    z_ft: Sequence[int] = (),
) -> tuple[OpportunityTrigger, ...]:
    """Every readied attack a GameMaster creature holds that the move along
    *travelled* sets off (ADR-015b 15b-43): each step at which the mover
    enters the Ready's squares from outside them, the Ready naming the mover
    or anyone, where the creature can make the attack. Its Reaction is
    unspent (or, under a typed per-turn allowance, renewed); it is in the
    Initiative order, on another side, not dead,
    Incapacitated or Blinded; it sees the mover there, judged as the scene
    stands as the mover enters, before any door it opens from that square
    (15b-40); its readied entry still has a use; and the mover there is
    within the entry's reach, or its normal or long range. An entry where it
    can't is passed over; a dark one refuses, as for an Opportunity Attack.
    A declined Ready still holds, so each later entry triggers again, and a
    creature takes at most one."""
    encounter = document.encounter
    if encounter is None or not encounter.readied or len(travelled) < 2:
        return ()
    moving = snap.token(mover_token)
    if moving is None or _has(mover, ConditionKind.INVISIBLE):
        return ()  # the trigger is a circumstance the creature perceives
    order = [e.subject for e in encounter.order]
    path = along(snap, moving, travelled, surfaces, z_ft)
    found: list[OpportunityTrigger] = []
    for token_id, subject in creature_tokens(snap).items():
        held = encounter.readied_by(subject)
        if held is None or held.reactor.kind != "creature":
            continue
        door = held.response.door_id
        if held.response.entry is None and door is None:
            continue
        token = snap.token(token_id)
        assert token is not None
        if token_id == mover_token or token.side == moving.side:
            continue
        if held.trigger.by is not None and held.trigger.by != mover_ref:
            continue
        spent = reaction_spent(document, subject)
        # #231 M1: a Ready kept past a per-turn Reaction fires on a later
        # turn only; in the turn the Reaction was spent it can't.
        if subject not in order or (
            spent and not reaction_renewable(document, subject)
        ):
            continue
        steps = entries_into(moving, travelled, held.trigger.squares)
        if not steps:
            continue
        creature = creatures.get(token_id)
        if creature is None:
            raise ReactorRefusal(
                token_id,
                f"combatant {token_id} was not read for its readied attack",
                RefusalKind.MISSING_STATE,
            )
        if spent and not every_turn(creature):
            continue  # its renewal is no longer typed: it can't fire
        death = creature.stored.state.death_state
        if death is not None and death.dead:
            continue
        if _has(creature, ConditionKind.INCAPACITATED) or _has(
            creature, ConditionKind.BLINDED
        ):
            continue
        fact: CreatureAttackFact | None = None
        if held.response.entry is not None:
            try:
                fact = readied_entry(creature, held.response.entry)
            except AdjudicationRefusal:
                continue  # no use left, or no longer executable: it can't fire
        for step in steps:
            square = travelled[step]
            before = {d for i, d in opened if i < step}
            # What the Ready can do there is judged before sight, so a
            # response that can't land (a door shut or out of reach, an
            # attack out of range) never turns on senses left untyped.
            gap: int | None = None
            bands: tuple[str, ...] = ()
            if door is not None:
                # Issue #211 M2c: a readied door, shut as the mover enters
                # the square, if the creature can reach it then.
                if not can_shut(snap, door, token, moving, square, before):
                    continue
            else:
                assert fact is not None  # noqa: S101 — an attack names its entry
                gap = heights.distance_between_ft(snap, path[step], token)
                if gap is not None:
                    bands = readied_bands(fact, gap)
                    if not bands:
                        continue
            sees = sees_at(
                snap,
                reactor=token,
                mover=path[step],
                doors=before,
            )
            if sees is False:
                continue
            if sees is None:
                raise ReactorRefusal(
                    token_id,
                    f"the mover enters the squares {token_id} readied an "
                    f"attack for at {coords.label(square)}, which is dark: "
                    "whether it sees the mover there turns on senses the "
                    "accepted authority leaves untyped",
                )
            if spent:  # only the typed per-turn allowance renewed it
                _per_turn_certified(token_id, creature)
            if door is not None:
                found.append(
                    OpportunityTrigger(
                        trigger_id=ready_trigger_id(token_id, step, square),
                        reactor=subject,
                        token_id=token_id,
                        step=step,
                        square=square,
                        reach_ft=0,
                        entries=(),
                        kind="ready",
                        bands=(),
                        last=step == len(travelled) - 1,
                        door_id=door,
                        bars=crosses(snap, door, moving, travelled[step:]),
                    )
                )
                continue
            assert fact is not None  # noqa: S101 — an attack names its entry
            if gap is None:
                raise ReactorRefusal(
                    token_id,
                    f"how far {token_id} is from the mover at "
                    f"{coords.label(square)} can't be measured",
                )
            found.append(
                OpportunityTrigger(
                    trigger_id=ready_trigger_id(token_id, step, square),
                    reactor=subject,
                    token_id=token_id,
                    step=step,
                    square=square,
                    reach_ft=_reach(fact) if "within_reach" in bands else 0,
                    entries=(fact.entry,),
                    kind="ready",
                    bands=bands,
                    distance_ft=gap,
                    last=step == len(travelled) - 1,
                )
            )
    return tuple(found)


def can_shut(
    truth: Snapshot,
    door_id: str,
    reactor: Token,
    mover: Token,
    square: Square,
    opened: set[str],
) -> bool:
    """Whether *reactor* can shut *door_id* as the mover stands on *square*
    (issue #211 M2c, a readied door): a door (not a portcullis) that is
    open, or that the move opened on its way there, on a grid line that
    touches a square the reactor fills (one of the two squares it divides,
    or one beside either along the line: within 5 feet of the door), and
    with the mover not standing across it."""
    door = truth.feature(door_id)
    if door is None or door.kind not in ("door", "secret_door"):
        return False
    if door.edge is None:
        return False
    if door.state != "open" and door_id not in opened:
        return False
    # Every line of a wide door counts, for reach and for standing across it.
    lines = door_sides(door)
    if not {s for sides in lines for s in touching(sides)} & set(
        token_squares(reactor)
    ):
        return False
    standing = set(token_squares(mover.model_copy(update={"square": square})))
    return not any(set(sides) <= standing for sides in lines)


def touching(sides: tuple[Square, Square]) -> set[Square]:
    """The squares a grid line touches, given the two it divides: those two
    and each one beside them along the line, which share a corner with it."""
    (ac, ar), (bc, br) = sides
    along = (0, 1) if ac != bc else (1, 0)
    return {(c + k * along[0], r + k * along[1]) for c, r in sides for k in (-1, 0, 1)}


def crosses(
    truth: Snapshot, door_id: str, mover: Token, route: tuple[Square, ...]
) -> bool:
    """Whether the mover's footprint crosses *door_id*'s grid line on any
    step along *route* (issue #211 M2c: a door shut across the rest of a
    move). Only an orthogonal step crosses a grid line: a diagonal step past
    a door's corner is never walkable."""
    door = truth.feature(door_id)
    if door is None or door.edge is None:
        return False
    for a, b in zip(route, route[1:], strict=False):
        dc, dr = b[0] - a[0], b[1] - a[1]
        if abs(dc) + abs(dr) != 1:
            continue
        for sq in token_squares(mover.model_copy(update={"square": a})):
            if edge_between(sq, (sq[0] + dc, sq[1] + dr)) in door_lines(door):
                return True
    return False


def in_order(
    triggers: tuple[OpportunityTrigger, ...], document: TurnCoordination
) -> tuple[OpportunityTrigger, ...]:
    """*triggers* in the order they come on the move: by step; on one
    square, a Ready (as the mover enters it) before an Opportunity Attack
    (as it leaves); then by Initiative."""
    encounter = document.encounter
    order = [] if encounter is None else [e.subject for e in encounter.order]

    def key(t: OpportunityTrigger) -> tuple[int, int, int]:
        rank = order.index(t.reactor) if t.reactor in order else len(order)
        return (t.step, 0 if t.on_entry else 1, rank)

    return tuple(sorted(triggers, key=key))


# ---------------------------------------------------------------------------
# The GameMaster's decisions (15b-44)
# ---------------------------------------------------------------------------

_DECLINE = "decline_reaction"
_ATTACK = "creature_attack"
_DOOR = "close_door"
_TAKES = frozenset({_ATTACK, _DOOR})
_END_TURN = "end_turn"


def _ref(ref: SubjectRef) -> SubjectReference:
    return SubjectReference(kind=ref.kind, subject_id=ref.subject_id)


def decisions(
    proposals: list[RollProposal],
    triggers: tuple[OpportunityTrigger, ...],
    mover: SubjectReference,
) -> list[RollProposal]:
    """*proposals* checked as the decisions on *triggers* and put in the
    order code resolves them: the triggers' order, then the mover's
    ``end_turn``, if any, last. Before any die.

    With triggers, a Turn holds exactly one decision per trigger (its
    reactor's Opportunity Attack on the mover, or its ``decline_reaction``)
    and at most the mover's ``end_turn``: acting after an interrupted move
    comes in a later Turn. A reactor takes at most one of its triggers, so
    once it takes one, its later triggers need no decision and may only be
    declined. Without triggers, no proposal is a Reaction decision. Anything
    else is a typed refusal."""
    if not triggers:
        for p in proposals:
            if is_offer(p) or is_gm_answer(p):
                continue  # checked with its move (M2b3c2; #231 M2)
            if p.reaction_to is not None or p.operation == _DECLINE:
                raise AdjudicationRefusal(
                    RefusalKind.INVALID_SELECTION,
                    f"{p.check_label!r} decides a Reaction, and no Opportunity "
                    "Attack is on offer this Turn",
                )
        return proposals
    by_id = {t.trigger_id: t for t in triggers}
    decided: dict[str, RollProposal] = {}
    ends: list[RollProposal] = []
    for p in proposals:
        if p.operation == _END_TURN and p.reaction_to is None:
            if p.subject is None or _ref(p.subject) != mover or ends:
                raise AdjudicationRefusal(
                    RefusalKind.INVALID_SELECTION,
                    "an interrupted move's Turn may end only the mover's turn, " "once",
                )
            ends.append(p)
            continue
        if p.reaction_to is None or p.operation not in (_ATTACK, _DOOR, _DECLINE):
            raise AdjudicationRefusal(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"{p.check_label!r}: a Turn whose move triggers an Opportunity "
                "Attack holds only the Reaction decisions and the mover's "
                "end_turn; acting after the move comes in a later Turn",
            )
        trigger = by_id.get(p.reaction_to)
        if trigger is None:
            raise AdjudicationRefusal(
                RefusalKind.INVALID_SELECTION,
                f"{p.check_label!r} names {p.reaction_to!r}, which is not an "
                "Opportunity Attack or readied attack this move triggers",
            )
        if trigger.trigger_id in decided:
            raise AdjudicationRefusal(
                RefusalKind.INVALID_SELECTION,
                f"{trigger.trigger_id} is decided more than once",
            )
        _check(p, trigger, mover)
        decided[trigger.trigger_id] = p
    taken: dict[SubjectReference, str] = {}
    missing: list[str] = []
    for t in triggers:
        choice = decided.get(t.trigger_id)
        earlier = taken.get(t.reactor)
        if earlier is not None:
            if choice is not None and choice.operation in _TAKES:
                raise AdjudicationRefusal(
                    RefusalKind.INVALID_SELECTION,
                    f"{choice.check_label!r}: {t.token_id} takes {earlier}, which "
                    f"spends its Reaction, so it cannot also take {t.trigger_id}",
                )
            continue  # moot once the earlier one is taken: no decision needed
        if choice is None:
            missing.append(t.trigger_id)
        elif choice.operation in _TAKES:
            taken[t.reactor] = t.trigger_id
    if missing:
        raise AdjudicationRefusal(
            RefusalKind.INVALID_SELECTION,
            f"the move triggers {', '.join(missing)}, which the GameMaster did "
            "not decide: each is taken or declined",
        )
    return [
        *(decided[t.trigger_id] for t in triggers if t.trigger_id in decided),
        *ends,
    ]


def _check(
    proposal: RollProposal, trigger: OpportunityTrigger, mover: SubjectReference
) -> None:
    """One decision against the trigger code checked."""
    if proposal.operation == _DECLINE:
        if proposal.subject is None or _ref(proposal.subject) != trigger.reactor:
            raise AdjudicationRefusal(
                RefusalKind.INVALID_SELECTION,
                f"{trigger.trigger_id} is declined by its reactor only",
            )
        return
    if (proposal.operation == _DOOR) != (trigger.door_id is not None):
        raise AdjudicationRefusal(
            RefusalKind.INVALID_SELECTION,
            f"{proposal.check_label!r}: {trigger.trigger_id} is taken with "
            + (
                "close_door, the creature's readied door"
                if trigger.door_id is not None
                else "the creature's attack"
            ),
        )
    if proposal.operation == _DOOR:
        if proposal.subject is None or _ref(proposal.subject) != trigger.reactor:
            raise AdjudicationRefusal(
                RefusalKind.INVALID_SELECTION,
                f"{trigger.trigger_id}'s door is shut by its reactor only",
            )
        return
    sel = proposal.creature_attack
    if sel is None:
        raise AdjudicationRefusal(
            RefusalKind.INVALID_SELECTION, "an Opportunity Attack names its attack"
        )
    what = "a readied attack" if trigger.kind == "ready" else "an Opportunity Attack"
    problem = None
    if _ref(sel.attacker) != trigger.reactor:
        problem = "is made by the creature it triggers for"
    elif _ref(sel.target) != mover:
        problem = "targets the creature that moved"
    elif sel.entry not in trigger.entries:
        problem = f"is made with one of {', '.join(trigger.entries)}"
    elif sel.range not in trigger.bands:
        problem = (
            f"is made at {' or '.join(trigger.bands)}, as the distance at "
            "the interruption point has it"
        )
    elif sel.multiattack or sel.follows_up:
        problem = "is one attack, not part of a Multiattack or follow-up"
    elif (
        trigger.distance_ft is not None
        and sel.target_within_5_feet is not None
        and sel.target_within_5_feet != (trigger.distance_ft <= 5)
    ):
        problem = (
            "states target_within_5_feet as the interruption point has it "
            f"({trigger.distance_ft} feet)"
        )
    if problem is not None:
        raise AdjudicationRefusal(
            RefusalKind.INVALID_SELECTION,
            f"{proposal.check_label!r}: {what} {problem}",
        )


#: The Sojourner's "keep going?" after an Opportunity Attack changed their
#: character mid-move (ADR-015b 15b-45, issue #211 M2b2): Afterworlds
#: interaction policy, not an SRD rule, so its source names the decision.
KEEP_GOING = "keep_going"
STOP_HERE = "stop"
KEEP_GOING_SOURCE = "adr-015b.15b-45.keep_going"


def material(record: ResolvedAdjudicationRecord, mover: SubjectReference) -> bool:
    """Whether *record* is a taken Opportunity Attack that changed the
    mover's sheet: hit points or a condition, or a creature's readied door
    shut across the rest of the route (issue #211 M2c). The move stops
    there. The mover is the Turn's acting character, whom an effect naming
    no subject means."""
    if record.reaction is None or not record.reaction.taken:
        return False
    if record.reaction.trigger_id.startswith("retaliation:"):
        return False  # the Sojourner's Retaliation stops no move (CRD 15d)
    if record.reaction.bars_route:
        return True  # a readied door shut across the route (issue #211 M2c)
    return any(
        e.subject_kind is None
        or (e.subject_kind, e.subject_id) == (mover.kind, mover.subject_id)
        for e in record.sheet_effects
    )


def stopped_by(
    records: tuple[ResolvedAdjudicationRecord, ...] | list[ResolvedAdjudicationRecord],
    mover: SubjectReference,
    kept: frozenset[int] | set[int] = frozenset(),
    ends: frozenset[str] = frozenset(),
) -> str | None:
    """The trigger the move stopped at: the first material Opportunity
    Attack after which the Sojourner did not keep going (*kept*: those
    operations' indices, ADR-015b 15b-45), or ``None`` when the move
    completes. A trigger on the move's last square (*ends*, issue #211
    M2c: a readied attack as the mover enters it) stops nothing, as the
    move ends there anyway, so the decisions after it still come."""
    for index, record in enumerate(records):
        if index in kept:
            continue
        if material(record, mover):
            assert record.reaction is not None
            if record.reaction.trigger_id in ends:
                continue
            return record.reaction.trigger_id
    return None


# ---------------------------------------------------------------------------
# The Sojourner's own Opportunity Attack on a creature's move (M2b3c2)
# ---------------------------------------------------------------------------

#: What the GameMaster names as ``reaction_to`` on the ``weapon_attack`` it
#: offers the Sojourner's character when *token*'s move leaves their reach:
#: one offer a move, which code matches to the trigger it checked.
OFFER_PREFIX = "opportunity_attack:"
#: The Sojourner's answer, asked as the offer's decision (15b-39, 15b-42:
#: Sojourn never takes a Reaction for them; Owner, 2026-11-25).
TAKE_ATTACK = "take_opportunity_attack"
LET_GO = "let_it_go"
OFFER_SOURCE = "glossary.opportunity_attacks"
#: Effects on the mover that only take Hit Points: a hit that did no more
#: than these lets the GameMaster's ``after_hit`` choice stand.
_HIT_POINTS_ONLY = frozenset({"current_hp", "temporary_hp"})


def offer_for(token_id: str) -> str:
    """The ``reaction_to`` of the Sojourner's offered Opportunity Attack on
    the creature whose token is *token_id*."""
    return f"{OFFER_PREFIX}{token_id}"


def is_offer(proposal: RollProposal) -> bool:
    """Whether *proposal* is a Reaction offered to the Sojourner on the
    creature move just before it: their Opportunity Attack, or their Ready's
    response (issue #211 M2c), a ``weapon_attack`` or ``close_door`` naming
    a Reaction trigger. A classed companion's answer is never the
    Sojourner's (#231 M2, :func:`is_companion_answer`)."""
    if proposal.reaction_to is None or proposal.actor is not None:
        return False
    if proposal.operation == "close_door":
        # A creature's readied door names the creature (issue #211 M2c).
        return proposal.subject is None
    return proposal.operation == "weapon_attack" and proposal.weapon_attack is not None


def is_companion_answer(proposal: RollProposal) -> bool:
    """Whether *proposal* is the GameMaster's answer for a classed companion
    (its ``actor``) to a creature's move leaving its reach (#231 M2, A-44;
    split at the exit, Owner 30 December 2026): its Opportunity Attack, a
    ``weapon_attack``, or its ``decline_reaction``, naming the mover's
    :func:`offer_for` between the move's two legs."""
    return (
        proposal.actor is not None
        and proposal.reaction_to is not None
        and proposal.reaction_to.startswith(OFFER_PREFIX)
        and (
            (
                proposal.operation == "weapon_attack"
                and proposal.weapon_attack is not None
            )
            or proposal.operation == _DECLINE
        )
    )


def is_creature_answer(proposal: RollProposal) -> bool:
    """Whether *proposal* is the GameMaster's creature's answer to a classed
    companion's move leaving its reach (#231 M2, A-44's mirror; split at the
    exit): its Opportunity Attack, a ``creature_attack``, or its
    ``decline_reaction`` (the creature its subject), naming the companion's
    :func:`offer_for` exactly, never a trigger of the Sojourner's own move
    (``opportunity_attack:<token>:<step>:<square>``)."""
    to = proposal.reaction_to
    if proposal.actor is not None or to is None or not to.startswith(OFFER_PREFIX):
        return False
    if ":" in to[len(OFFER_PREFIX) :]:
        return False
    if proposal.operation == _ATTACK:
        return proposal.creature_attack is not None
    return (
        proposal.operation == _DECLINE
        and proposal.subject is not None
        and proposal.subject.kind == "creature"
    )


def is_gm_answer(proposal: RollProposal) -> bool:
    """A GameMaster-run reactor's answer to a move between its two legs:
    a companion's (:func:`is_companion_answer`) or a creature's
    (:func:`is_creature_answer`)."""
    return is_companion_answer(proposal) or is_creature_answer(proposal)


def answer_reactor(proposal: RollProposal) -> SubjectReference:
    """Who answers in a :func:`is_gm_answer` *proposal*: the companion (its
    ``actor``), the attacking creature, or the declining one."""
    if proposal.actor is not None:
        return _ref(proposal.actor)
    if proposal.creature_attack is not None:
        return _ref(proposal.creature_attack.attacker)
    assert proposal.subject is not None  # noqa: S101 — a creature's decline
    return _ref(proposal.subject)


#: The ``reaction_to`` prefix of a readied response (issue #211 M2c).
READY_PREFIX = "ready:"
#: The Sojourner's answer to their Ready's trigger (ADR-015b 15b-43: react,
#: or ignore the trigger and keep the Ready).
TAKE_READIED = "take_readied_action"
HOLD_READIED = "hold_it"
READY_SOURCE = "glossary.ready"


def ready_offer_for(token_id: str) -> str:
    """The ``reaction_to`` of the Sojourner's readied response on the
    creature whose token is *token_id*."""
    return f"{READY_PREFIX}{token_id}"


def ready_trigger_id(token_id: str, step: int, square: Square) -> str:
    """The trigger id of the Ready whose holder's token is *token_id*, set
    off where a move enters *square*, the *step*-th square it travelled."""
    return f"{READY_PREFIX}{token_id}:{step}:{coords.label(square)}"


#: A taken Opportunity Attack's outcomes that are hits.
_HITS = frozenset({"success", "critical_success"})


def move_goes_on(
    record: ResolvedAdjudicationRecord,
    mover: SubjectRef,
    after_hit: str | None,
) -> bool:
    """Whether the creature's move goes on past the Sojourner's taken
    Opportunity Attack *record* (ADR-015b 15b-45): a miss changes nothing; a
    hit that only took Hit Points, leaving some, or none at all (a damage
    roll that came to nothing), follows the GameMaster's *after_hit*;
    anything more (a condition, an effect, 0 Hit Points or death) ends the
    move where it was hit."""
    mine = [
        e
        for e in record.sheet_effects
        if e.subject_kind == mover.kind and e.subject_id == mover.subject_id
    ]
    if not mine:
        return record.outcome not in _HITS or after_hit == "keep_going"
    if any(e.target not in _HIT_POINTS_ONLY for e in mine):
        return False
    current = [e for e in mine if e.target == "current_hp"]
    if current and int(json.loads(current[-1].value_json)) <= 0:
        return False
    return after_hit == "keep_going"


def committed_goes_on(record: ResolvedAdjudicationRecord, mover: SubjectRef) -> bool:
    """Whether a committed move (issue #211 M2c3, ADR-015b 15b-46) goes on
    past the Sojourner's taken reaction *record*: it keeps its declared route
    and continues on its own, whatever the hit did, unless it left the mover
    at 0 Hit Points or dead (15b-41). Whether the rest can still be walked
    (Speed 0, a door shut) is judged when it is walked, on the map as it then
    stands."""
    mine = [
        e
        for e in record.sheet_effects
        if e.subject_kind == mover.kind and e.subject_id == mover.subject_id
    ]
    if any(e.target == "death_state" for e in mine):
        return False
    current = [e for e in mine if e.target == "current_hp"]
    return not (current and int(json.loads(current[-1].value_json)) <= 0)
