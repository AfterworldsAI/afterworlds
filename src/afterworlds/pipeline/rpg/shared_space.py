"""Ending a turn in another creature's space — CRD Issue 15d (#231 M2).

*"You can't willingly end a move in a space occupied by another creature. If
you somehow end a turn in a space with another creature, you have the Prone
condition (see "Rules Glossary") unless you are Tiny or are of a larger size
than the other creature."* (``playing-the-game.md``:1015, ``play.combat ›
ending_in_occupied_space``.)

Only the second sentence is here. The first stays with movement
(``movement._can_end``, ``flight._sharer``: a willing move can't end there).

* **Gated on the typed clause, read exactly** (:func:`read`). The component
  must carry the non-negated ``ends_turn_in_occupied_space`` trigger and one
  fact, Prone applies, qualified "unless Tiny or at least one size larger
  than the other creature". ``component_schema_id`` (the certificate's
  component identity) covers none of ``applies_when``, the qualifier or
  ``recurs``, so this read compares them itself, as
  ``capability.require_grant_baseline`` compares what the fingerprint can't
  see. C31 types it; C30 types no trigger, so on a subject bound to C30,
  where a creature that may be living shares the space, the end refuses
  (never skips). A fall's landing is left to the subject's own
  next end, except where that can't judge it: the release doesn't type the
  rule, or the subject's own end in the same records came after what
  brought the fall (``orchestrator._shared_landing_held``, logged as
  ``spatial_turn.SHARED_LANDING``).
* **When.** At the end of the subject's own turn, on the map as it stands
  then, after everything that turn's end itself ends (:func:`edge_end`):
  not on landing. A creature that moved clear owes nothing; one that was
  joined owes it.
* **Who shares.** The mapper's own reading (``heights.sharing_space``: the
  same squares and overlapping heights; a placed token's span is always
  known, one with no square has none and shares nothing). A dead creature's
  body holds no space (``spatial_turn.body_state``, each creature's own
  state). No rider and mount is excepted: nothing binds them (Mounted
  Combat isn't executed). A trait that lets a creature share or stop in
  another's space (Swarm, Air Form) is a permission, not a Prone immunity:
  the general rule applies (Owner/Codex, 31 Dec).
* **Sizes.** Each creature's true size (``grapple.sizes_of``: a recorded
  size, Large Form's, or every size a stat block prints), never a token's
  footprint, which is one square for Tiny, Small and Medium alike.
* **Sizes the GameMaster determines** (ADR-015b 15b-56, Owner decision A of
  1 January 2027). Where the verdict turns on a size nothing typed settles
  (a story-placed token, which has no instance, or a stat block printing
  several), the GameMaster privately determines it once, before any die
  (:func:`to_determine`, ``service._sizes_determined``). The size is
  remembered on the story's coordination for that token on that map while
  the token keeps its ref (:func:`remembered`), and the engine applies what
  follows. A story token counts as a living creature. Another creature
  instance on the map is read (``service._load_sharers``), never guessed.
* **Each other creature** is judged on its own: Prone, not Prone, or not
  known, over every size each may be (one not read may be any size, or a
  body). Prone is owed where any one is Prone; not where every one is not.
  Otherwise the answer is unsettled, which refuses (``MISSING_STATE``)
  unless nothing can change either way: the subject already Prone or immune
  to it.
* **Hidden.** What it records names no creature: one there may be unseen.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from itertools import combinations, product
from typing import TYPE_CHECKING, Any, Literal
from uuid import UUID

from afterworlds.ingestion.mechanical.representation import (
    Applicability,
    ApplicabilityKind,
    ConditionEffectFact,
    ConditionEffectKind,
    ConditionKind,
    CreatureSize,
    ParticipantRole,
    SizeComparison,
    SizeRelation,
)
from afterworlds.mapper import heights
from afterworlds.mapper.models import Snapshot
from afterworlds.mapper.views import STORY_REF
from afterworlds.models.dnd5e_state import SizeFinding
from afterworlds.models.enums import ConditionVisibility
from afterworlds.models.rpg import ResolvedAdjudicationRecord, SheetEffect
from afterworlds.pipeline.rpg import (
    capability,
    conditions,
    defense,
    grapple,
    ids,
    spatial_turn,
)
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.services.dnd5e_state.authority import (
    AuthorityIndex,
    component_schema_id,
)
from afterworlds.services.dnd5e_state.turn import (
    TurnCharacter,
    TurnCreature,
    TurnSubject,
    with_effects,
)

if TYPE_CHECKING:
    from afterworlds.pipeline.rpg.creature_moves import CreatureMovePlan
    from afterworlds.pipeline.rpg.grapple_moves import Pushes

logger = logging.getLogger(__name__)

__all__ = [
    "CLAUSE",
    "COMPONENT",
    "ENDS_TURN_IN_OCCUPIED_SPACE",
    "EXCEPTION",
    "RECORD",
    "TRIGGER",
    "Scene",
    "TurnEndSharing",
    "at_turn_end",
    "edge_end",
    "ends_turn",
    "findings",
    "judged",
    "moved",
    "preflight",
    "read",
    "remembered",
    "settle",
    "settle_resumed",
    "to_determine",
]

RECORD = "play.combat"
COMPONENT = "ending_in_occupied_space"
#: C31's schema-43 trigger.
ENDS_TURN_IN_OCCUPIED_SPACE = ApplicabilityKind.ENDS_TURN_IN_OCCUPIED_SPACE

#: The exact clause executed here; ``TRIGGER`` and ``EXCEPTION`` compare
#: equal field by field.
TRIGGER = Applicability(kind=ENDS_TURN_IN_OCCUPIED_SPACE)
PRONE = ConditionEffectFact(
    condition=ConditionKind.PRONE, effect=ConditionEffectKind.APPLIES
)
TINY_ARM = SizeComparison(measured=ParticipantRole.SUBJECT, category=CreatureSize.TINY)
LARGER_ARM = SizeComparison(
    measured=ParticipantRole.SUBJECT,
    relation=SizeRelation.LARGER,
    at_least=1,
    reference=ParticipantRole.COUNTERPART,
)
#: "unless you are Tiny or are of a larger size than the other creature"
EXCEPTION = Applicability(
    kind=ApplicabilityKind.SIZE_COMPARISON,
    negated=True,
    any_of=(TINY_ARM, LARGER_ARM),
)
CLAUSE = f"{RECORD}/{COMPONENT}"

_ORDER = tuple(CreatureSize)

UNTYPED = (
    f"{RECORD} › {COMPONENT} (ending a turn in another creature's space) has no "
    "typed trigger under this rules release"
)
CHANGED = (
    f"{RECORD} › {COMPONENT} is not the clause this adapter executes (Prone "
    "unless Tiny or larger, at the end of a turn in a shared space)"
)
OVERRIDDEN = (
    f"an override changed {RECORD} › {COMPONENT}; this adapter is certified "
    "against the accepted source records only"
)
UNKNOWN = (
    "whether ending the turn in a shared space leaves it Prone turns on a "
    "creature or size that is not known"
)

Status = Literal["alone", "unplaced", "dead", "exempt", "owed", "unsettled"]


def read(index: AuthorityIndex | None) -> dict[str, str]:
    """The component's certificate entry, once it is read as exactly the
    executed clause; otherwise ``AdjudicationRefusal``.

    A per-component check on the subject's own binding, outside the
    ``end_turn`` governing set (that edge certifies the acting character's
    index, not this subject's): the binding must be the certified release
    (``capability._require_release``), and the entry carries it. What the
    component's identity can't see is checked here:

    * absent: ``MISSING_AUTHORITY``;
    * an override supplied the component, its fact or its qualifier:
      ``INCOMPATIBLE_CERTIFICATION`` (``certify_template``'s policy). A
      suppressed fact or qualifier leaves no marker, and fails the exact
      clause below instead;
    * no trigger, as C30 has: ``UNSUPPORTED_CAPABILITY``;
    * any other trigger, fact, qualifier, option or recurrence:
      ``INCOMPATIBLE_CERTIFICATION``, as ``require_grant_baseline`` refuses.
    """
    found = None if index is None else index.component(RECORD, COMPONENT)
    if index is None or found is None:
        raise AdjudicationRefusal(RefusalKind.MISSING_AUTHORITY, UNTYPED)
    capability._require_release(index, CLAUSE)  # noqa: SLF001
    if found.supplied_by_override_id is not None or any(
        f.supplied_by_override_id is not None
        or (f.qualifier is not None and f.qualifier.supplied_by_override_id)
        for f in found.facts
    ):
        raise AdjudicationRefusal(RefusalKind.INCOMPATIBLE_CERTIFICATION, OVERRIDDEN)
    if found.applies_when is None:
        raise AdjudicationRefusal(RefusalKind.UNSUPPORTED_CAPABILITY, UNTYPED)
    only = found.facts[0] if len(found.facts) == 1 else None
    qualifier = None if only is None or only.qualifier is None else only.qualifier
    exact = (
        found.applies_when == TRIGGER
        and not found.options
        and found.recurs is None
        and only is not None
        and only.option_key is None
        and only.fact == PRONE
        and qualifier is not None
        and _is_exception(qualifier.applies_when)
    )
    if not exact:
        raise AdjudicationRefusal(RefusalKind.INCOMPATIBLE_CERTIFICATION, CHANGED)
    b = index.binding
    return {
        f"rule:{CLAUSE}": component_schema_id(found),
        "package_uuid": str(b.package_uuid),
        "release_version": b.release_version,
        "projection_uuid": str(b.mechanical_projection_uuid),
        "override_set_uuid": str(b.override_set_uuid),
    }


def _is_exception(when: Applicability) -> bool:
    """The size exception, its two arms in either order and nothing else."""
    return (
        len(when.any_of) == 2
        and set(when.any_of) == {TINY_ARM, LARGER_ARM}
        and replace(when, any_of=EXCEPTION.any_of) == EXCEPTION
    )


def _prone(mine: CreatureSize, theirs: CreatureSize) -> bool:
    """The exact clause :func:`read` admitted: not Tiny, and not larger."""
    tiny = mine == CreatureSize.TINY  # a sheet's size may be its plain value
    return not (tiny or _ORDER.index(mine) - _ORDER.index(theirs) >= 1)


@dataclass(frozen=True)
class TurnEndSharing:
    """What the end of the subject's turn owes under the rule."""

    #: ``alone``: no creature that is or may be living shares its space;
    #: ``unplaced``: no square on the map (the rule isn't read off the map);
    #: ``dead``: the subject is a body; ``exempt``: the exception holds
    #: against every creature there; ``owed``: Prone is owed against at least
    #: one; ``unsettled``: it turns on what isn't known, and can't matter
    #: (see :attr:`prone`).
    status: Status
    #: ``applied`` (see :attr:`effects`), ``already_prone`` or ``immune``;
    #: set when owed or unsettled.
    prone: Literal["applied", "already_prone", "immune"] | None = None
    #: The creatures judged (token ids). For the GameMaster and the audit log
    #: only: one may be unseen, so never told to the party.
    sharers: tuple[str, ...] = ()
    effects: tuple[SheetEffect, ...] = ()
    #: :func:`read`'s certificate entry, when the rule was read.
    certificate: Mapping[str, str] | None = None

    def record(self) -> dict[str, object]:
        """Provenance for the ``end_turn`` edge record: names no creature."""
        return {
            "source_refs": [f"{RECORD} › {COMPONENT}"],
            "status": self.status,
            **({"prone": self.prone} if self.prone is not None else {}),
            **({"certificate": dict(self.certificate)} if self.certificate else {}),
        }


def at_turn_end(
    subject: TurnSubject,
    token_id: str,
    truth: Snapshot,
    others: Mapping[str, TurnSubject],
    *,
    known: Mapping[str, CreatureSize] | None = None,
    new_id: Callable[[], str] = ids.new_id,
) -> TurnEndSharing:
    """The rule at the end of *subject*'s own turn, its token *token_id* on
    *truth* (the map as it stands then, hidden creatures included), *subject*
    and *others* as that end leaves them (:func:`edge_end`). *others*: the
    other creatures on the map by token id, as read (one missing is not
    known). *known*: the sizes the GameMaster determined, by token id
    (:func:`remembered`). Raises ``AdjudicationRefusal`` where a creature
    that may be living shares the space and the rule can't be read, or
    where what is not known could change the result: nothing is skipped."""
    if spatial_turn.body_state(subject) == "dead":
        return TurnEndSharing("dead")
    token = truth.token(token_id)
    if token is None or token.square is None:
        return TurnEndSharing("unplaced")
    sizes = known or {}
    there = [(t, others.get(t.token_id)) for t in heights.sharing_space(truth, token)]
    living = [
        (t, o) for t, o in there if o is None or spatial_turn.body_state(o) != "dead"
    ]
    sharers = tuple(t.token_id for t, _ in living)
    if not sharers:
        return TurnEndSharing("alone")
    certificate = read(subject.index)
    decided = _decides(_sizes(token_id, subject, sizes), living, sizes)
    if decided is False:
        return TurnEndSharing("exempt", sharers=sharers, certificate=certificate)
    status: Status = "owed" if decided else "unsettled"
    moot = _moot(subject)
    if moot is not None:
        return TurnEndSharing(status, moot, sharers, certificate=certificate)
    if status == "unsettled":
        raise AdjudicationRefusal(RefusalKind.MISSING_STATE, UNKNOWN)
    creature = isinstance(subject, TurnCreature)
    effect = SheetEffect(
        target="prone",
        operation="apply_condition",
        value_json=json.dumps(
            {
                "instance_id": new_id(),
                "condition": ConditionKind.PRONE.value,
                "visibility": ConditionVisibility.VISIBLE.value,
                "source": {"record_key": RECORD, "component_key": COMPONENT},
            }
        ),
        subject_kind="creature" if creature else "character",
        subject_id=subject.subject_id,
    )
    return TurnEndSharing("owed", "applied", sharers, (effect,), certificate)


def _moot(subject: TurnSubject) -> Literal["already_prone", "immune"] | None:
    """Why no Prone could be applied whatever the verdict, if so."""
    index = subject.index
    assert index is not None  # noqa: S101 - read() read it already
    if any(
        e.condition is ConditionKind.PRONE for e in conditions.effective(subject, index)
    ):
        return "already_prone"
    if defense.condition_immune(subject, ConditionKind.PRONE):
        return "immune"
    return None


def _verdict(
    mine: tuple[CreatureSize, ...], theirs: tuple[CreatureSize, ...] | None
) -> bool | None:
    """Prone against one creature in the space: the one answer every size the
    two may be gives, or ``None`` where they differ. *theirs* ``None``: not
    known, so any size, or a body (which owes nothing)."""
    answers = {_prone(m, t) for m in mine for t in theirs or _ORDER}
    if theirs is None:
        answers.add(False)
    return answers.pop() if len(answers) == 1 else None


def _decides(
    mine: tuple[CreatureSize, ...],
    living: Sequence[tuple[Any, TurnSubject | None]],
    known: Mapping[str, CreatureSize],
) -> bool | None:
    """Prone at one end on one map, against every living creature there
    (token, instance or ``None``): owed where any one owes it, whatever the
    others are; not where none does; otherwise not known. The one reading
    :func:`at_turn_end`, :func:`preflight` and :func:`to_determine` share."""
    verdicts = [_verdict(mine, _theirs(t, o, known)) for t, o in living]
    if True in verdicts:
        return True
    return None if None in verdicts else False


def _sizes(
    token_id: str | None, subject: TurnSubject, known: Mapping[str, CreatureSize]
) -> tuple[CreatureSize, ...]:
    """Every size *subject* may be (``grapple.sizes_of``), its printed choice
    settled by the size the GameMaster determined for its token, if any."""
    printed = grapple.sizes_of(subject) or _ORDER
    size = None if token_id is None else known.get(token_id)
    return (size,) if size is not None and size in printed else printed


def _theirs(
    token: Any, other: TurnSubject | None, known: Mapping[str, CreatureSize]
) -> tuple[CreatureSize, ...] | None:
    """A sharer's sizes: its instance's, or, with no instance read, the size
    determined for a story token (a story token is the narration's creature,
    so living); ``None``: not known."""
    if other is not None:
        return _sizes(token.token_id, other, known)
    size = known.get(token.token_id)
    return None if size is None else (size,)


def remembered(
    found: Sequence[Any], map_id: UUID | None, truth: Snapshot
) -> dict[str, CreatureSize]:
    """The sizes *found* (``SizeFinding``, ``BystanderSize``) give the tokens
    of map *map_id* as *truth* lists them, by token id: each only while its
    token keeps the ref it was determined for (bound to an instance since,
    the instance's own size governs)."""
    refs = {t.token_id: t.ref for t in truth.tokens}
    return {
        f.token: CreatureSize(f.size)
        for f in found
        if map_id is not None and f.map_id == map_id and refs.get(f.token) == f.ref
    }


def findings(record: ResolvedAdjudicationRecord) -> tuple[SizeFinding, ...]:
    """*record*'s determined sizes as the coordination remembers them."""
    return tuple(
        SizeFinding(
            map_id=s.map_id,
            token=s.token,
            ref=s.ref,
            size=CreatureSize(s.size),
            basis=s.basis,
        )
        for s in record.bystander_sizes
        if s.map_id is not None and s.ref is not None
    )


def edge_end(
    subject: TurnSubject,
    expired: Sequence[SheetEffect],
    token_id: str,
    truth: Snapshot,
    others: Mapping[str, TurnSubject],
    *,
    acting_id: UUID | None = None,
    known: Mapping[str, CreatureSize] | None = None,
    new_id: Callable[[], str] = ids.new_id,
) -> TurnEndSharing:
    """:func:`at_turn_end` for an ``end_turn`` edge (``adapter._resolve_edge``),
    judged on the state that edge leaves: *expired*, every effect the edge
    already ends or applies (a Large Form, a condition or a death ended by
    that end), applied to *subject* and to each of *others* first. An
    effect naming no subject is the acting character's (*acting_id*), as the
    Turn applies it. Only reads; the edge keeps its own effects."""
    return at_turn_end(
        _after(subject, expired, acting_id),
        token_id,
        truth,
        {t: _after(o, expired, acting_id) for t, o in others.items()},
        known=known,
        new_id=new_id,
    )


#: A resumed turn end whose Prone a later operation of the delivery (not a
#: turn edge, which reads no other creature's Prone) resolved without.
LATER = (
    "the turn ended in a shared space with operations after it, which would "
    "resolve without the Prone that end owes"
)


@dataclass(frozen=True)
class Scene:
    """The map a Turn's operations act on, first run: *base* as the
    Sojourner's own move leaves it (``creature_moves.base``), and the moves
    planned before any die. Which of them happened is read from the records,
    as the commit stages them (``service.adjudicate``'s ``finished``). Every
    creature it judges is a subject the Turn read (the encounter's roster is
    admitted with the Turn, ``service._load_sharers``), so a first run and
    its resume judge the same reads, rechecked at commit."""

    base: Snapshot
    moves: Mapping[int, CreatureMovePlan]
    pushes: Pushes
    withdraws: Mapping[int, CreatureMovePlan]
    #: The sizes the GameMaster determined, by token id (:func:`remembered`):
    #: the coordination's and this Turn's own (ADR-015b 15b-56).
    known: Mapping[str, CreatureSize] = field(default_factory=dict)
    #: #231 M2: a replay's map (the story's active map as the resume reads
    #: it, nothing planned): an end a move came before is left to the delivery.
    resumed: bool = False

    def judges(self, records: Sequence[Any]) -> bool:
        """Whether an end after *records* is judged on this map now: always
        on a first run; on a replay only if none of them moved a token."""
        return not self.resumed or not any(moves_a_token(r) for r in records)

    def truth_at(self, index: int, records: Sequence[Any]) -> Snapshot:
        """The map as the operations before *index* leave it."""
        return moved(self.base, self.landed(records[:index]))

    def landed(self, done: Sequence[Any]) -> list[tuple[int, CreatureMovePlan]]:
        """The planned moves the records *done* took, by operation index."""
        from afterworlds.pipeline.rpg import grapple_moves, withdraw

        return [
            *(
                (i, p)
                for i, p in self.moves.items()
                if i < len(done) and done[i].creature_move is not None
            ),
            *(
                (i, p)
                for i, p in self.withdraws.items()
                if i < len(done) and withdraw.withdrew(done[i])
            ),
            *(
                (i, p)
                for i, p, _ in grapple_moves._taken(self.pushes, done)  # noqa: SLF001
            ),
        ]

    def planned(self, index: int) -> list[tuple[int, CreatureMovePlan]]:
        """Every move planned before *index* (each push branch included)."""
        return [
            *((i, p) for i, p in self.moves.items() if i < index),
            *((i, p) for i, p in self.withdraws.items() if i < index),
            *((i, p) for (i, _), (p, _) in self.pushes.items() if i < index),
        ]


def moved(base: Snapshot, landed: Sequence[tuple[int, CreatureMovePlan]]) -> Snapshot:
    """*base* with what each landed plan moved (every token it leaves other
    than it found it: its mover, a creature it drags), in operation order.
    A halted leg, which the records lapse, lands nothing."""
    tokens = {t.token_id: t for t in base.tokens}
    for _, plan in sorted(landed, key=lambda p: p[0]):
        before = {t.token_id: t for t in plan.scene.truth.tokens}
        for now in plan.after.truth.tokens:
            if before.get(now.token_id) != now:
                tokens[now.token_id] = now
    return base.model_copy(update={"tokens": tuple(tokens.values())})


def preflight(
    scene: Scene,
    proposals: Sequence[Any],
    hero: TurnSubject,
    subjects: Mapping[tuple[str, str], TurnSubject],
    *,
    pause_at: int | None = None,
    stops: Sequence[tuple[str, Any]] = (),
) -> None:
    """Before any die, and before any durable pause, refuse the turn ends
    that could only refuse later.

    * An end the first run resolves (before *pause_at*, the first operation
      that can pause the Turn; ``None``: none can): where its subject shares
      a space with a creature that may be living both on the map before the
      Turn's moves and with every planned one landed (certainly, with no move
      before it), its rule is read now, so C30's untyped clause refuses before
      other dice roll.
    * An end a resume would resolve (at or after *pause_at*): the map then is
      the rest of a move, so each place a mover may stop counts (*stops*:
      ``(token id, square)``, the interrupted move's stops and each paused
      creature move's squares ahead). Where its subject may share a space
      with a creature that may be living, the rule is read now, and the end
      refuses now if Prone could be owed while a later non-edge operation
      would resolve without it (:data:`LATER`; not where :func:`fixed_map`
      holds, which the replay judges in order), or if what isn't known could
      decide it (:data:`UNKNOWN`). A committed resume is then never left on a
      refusal it can't get past.

    The subject's own turn-end effects (a Large Form ending) are the edge's:
    they change a known size to another, never to an unknown one."""
    for index, subject, mine in _ends(proposals, hero, subjects):
        resumed = pause_at is not None and index >= pause_at
        if not resumed:
            shared = [
                _living_sharers(truth, mine, hero, subjects)
                for truth in (scene.base, _landings(scene, index)[0])
            ]
            if all(shared):
                _read_or_hide(subject, [t for s in shared for t in s])
            continue
        per_map = [
            _living_sharers(truth, mine, hero, subjects)
            for truth in _resumed_maps(scene, index, stops)
        ]
        sharing = [t for there in per_map for t in there]
        if not sharing:
            continue
        _read_or_hide(subject, sharing)
        own = scene.base.token_by_ref(mine)
        sizes = _sizes(None if own is None else own.token_id, subject, scene.known)
        # Each map on its own: a creature owing the Prone on one map settles
        # that map only, never an unknown on another.
        verdicts = {
            _decides(
                sizes, [(t, _by_ref(t.ref, hero, subjects)) for t in there], scene.known
            )
            for there in per_map
        }
        if verdicts <= {False} or _moot(subject) is not None:
            continue
        if None in verdicts:
            _hide(sharing, AdjudicationRefusal(RefusalKind.MISSING_STATE, UNKNOWN))
        if not fixed_map(scene, index, stops) and any(
            p.operation not in ("begin_turn", "end_turn")
            for p in proposals[index + 1 :]
        ):
            _hide(
                sharing, AdjudicationRefusal(RefusalKind.UNSUPPORTED_CAPABILITY, LATER)
            )


def _pushed(record: Any) -> bool:
    data = json.loads(record.modifiers_json or "{}")
    return isinstance(data, dict) and data.get("result") == "pushed"


def moves_a_token(record: Any) -> bool:
    """Whether *record* moved a token: a creature's move, a Withdraw, or a
    landed push."""
    from afterworlds.pipeline.rpg import withdraw

    return (
        record.creature_move is not None or withdraw.withdrew(record) or _pushed(record)
    )


def fixed_map(scene: Scene, index: int, stops: Sequence[tuple[str, Any]]) -> bool:
    """Whether the end at *index* is judged on the map the resume reads, in
    operation order (ADR-015b 15b-50 note): nothing planned before it moves
    a token and the Sojourner's move did not pause (no *stops*), so the
    replay judges it before the operations after it."""
    return not stops and not scene.planned(index)


def _ends(
    proposals: Sequence[Any],
    hero: TurnSubject,
    subjects: Mapping[tuple[str, str], TurnSubject],
) -> list[tuple[int, TurnSubject, str]]:
    """Each read ``end_turn``: its index, subject and map ref."""
    out = []
    for index, proposal in enumerate(proposals):
        ref = getattr(proposal, "subject", None)
        if proposal.operation != "end_turn" or ref is None:
            continue
        kind, sid = ref.kind, str(ref.subject_id)
        subject = _subject(kind, sid, hero, subjects)
        if subject is not None:
            out.append((index, subject, f"{kind}:{sid}"))
    return out


def _landings(scene: Scene, index: int) -> list[Snapshot]:
    """Each map the moves planned before *index* may leave, the first with
    all of them landed and the last with none: every combination of the
    creature moves and Withdraws (each lands whole or not at all), with each
    course the pushes may take. A push is planned on the branch the earlier
    pushes took (``grapple_moves.plan_pushes``: each landed or resisted), so
    only that branch's plan lands with them: never one planned on an earlier
    push landed when it was resisted, or the reverse."""
    free = [
        *((i, p) for i, p in scene.moves.items() if i < index),
        *((i, p) for i, p in scene.withdraws.items() if i < index),
    ]
    ops = sorted({i for i, _ in scene.pushes if i < index})
    out = []
    for course in product((True, False), repeat=len(ops)):
        landed = [(i, scene.pushes.get((i, course[:k]))) for k, i in enumerate(ops)]
        pushed = [
            (i, p[0]) for (i, p), took in zip(landed, course, strict=True) if took and p
        ]
        if len(pushed) != sum(course):
            continue  # a branch not planned: not a course the pushes can take
        for n in range(len(free), -1, -1):
            for some in combinations(free, n):
                out.append(moved(scene.base, [*some, *pushed]))
    return out


def _resumed_maps(
    scene: Scene, index: int, stops: Sequence[tuple[str, Any]]
) -> list[Snapshot]:
    """The maps an end a resume resolves may be judged on: each the Turn's
    moves may leave (:func:`_landings`, before them included), and each
    place a mover may stop on each of those."""
    ahead = [
        (p.token_id, square)
        for _, p in scene.planned(index)
        if p.pause is not None
        for square in p.pause.ahead
    ]
    landings = _landings(scene, index)
    return landings + [
        _placed(truth, token_id, square)
        for truth in landings
        for token_id, square in (*stops, *ahead)
    ]


#: What the GameMaster is asked for one token (:func:`to_determine`): its
#: ref on the map, and the sizes it may be.
Asked = tuple[str, tuple[CreatureSize, ...]]


def to_determine(
    scene: Scene,
    proposals: Sequence[Any],
    hero: TurnSubject,
    subjects: Mapping[tuple[str, str], TurnSubject],
    *,
    pause_at: int | None = None,
    stops: Sequence[tuple[str, Any]] = (),
) -> dict[int, dict[str, Asked]]:
    """The sizes the GameMaster must determine before any die (ADR-015b
    15b-56, Owner decision A), by ``end_turn`` index, then token id.

    For each end whose rule can be read and whose Prone could still be
    applied: on each map it may be judged on (before the Turn's moves, with
    all or each of them landed, and, for an end a resume resolves, each
    place a mover may stop), each creature that may share its space and
    whose verdict turns on a size nothing typed or remembered settles
    (``scene.known``), on a map where no creature there already owes the
    Prone (that map needs no size: Owner decision A, "when needed"). Of
    those, only what the GameMaster can settle is asked: a story token's
    size (any size), and the size of a creature, the end's own included,
    whose stat block prints several (those sizes). A creature not read
    stays unknown and refuses, fail closed. The moves are taken in every
    combination that can land together (:func:`_landings`)."""
    out: dict[int, dict[str, Asked]] = {}
    for index, subject, mine in _ends(proposals, hero, subjects):
        try:
            read(subject.index)
        except AdjudicationRefusal:
            continue  # preflight refuses it
        if _moot(subject) is not None:
            continue
        maps = (
            _resumed_maps(scene, index, stops)
            if pause_at is not None and index >= pause_at
            else _landings(scene, index)
        )
        asked: dict[str, Asked] = {}
        for truth in maps:
            own = truth.token_by_ref(mine)
            if own is None:
                continue
            sizes = _sizes(own.token_id, subject, scene.known)
            living = [
                (t, _by_ref(t.ref, hero, subjects))
                for t in _living_sharers(truth, mine, hero, subjects)
            ]
            # A map already decided (:func:`_decides`: owed where any one is,
            # or owed by none) needs no size: ask nothing on it.
            if _decides(sizes, living, scene.known) is not None:
                continue
            for t, other in living:
                if _verdict(sizes, _theirs(t, other, scene.known)) is not None:
                    continue
                if len(sizes) > 1 and isinstance(subject, TurnCreature):
                    asked[own.token_id] = (own.ref, sizes)
                if other is None and t.ref.startswith(STORY_REF):
                    if t.token_id not in scene.known:
                        asked[t.token_id] = (t.ref, _ORDER)
                elif other is not None and isinstance(other, TurnCreature):
                    theirs = _sizes(t.token_id, other, scene.known)
                    if len(theirs) > 1:
                        asked[t.token_id] = (t.ref, theirs)
        if asked:
            out[index] = asked
    return out


def _placed(truth: Snapshot, token_id: str, square: Any) -> Snapshot:
    """*truth* with *token_id* standing on *square* (on its top)."""
    return truth.model_copy(
        update={
            "tokens": tuple(
                (
                    t.model_copy(update={"square": square, "z_ft": None})
                    if t.token_id == token_id
                    else t
                )
                for t in truth.tokens
            )
        }
    )


def _read_or_hide(subject: TurnSubject, sharing: Sequence[Any]) -> None:
    try:
        read(subject.index)
    except AdjudicationRefusal as exc:
        _hide(sharing, exc)


def _hide(sharing: Sequence[Any], exc: AdjudicationRefusal) -> None:
    """Raise *exc*; where a creature the party can't see is among *sharing*,
    as ``MOVE_REFUSED`` (15b-55), the precise reason logged."""
    if any(t.hidden and t.side != "party" for t in sharing):
        logger.warning("a shared-space turn end was refused: %s", exc)
        raise AdjudicationRefusal(exc.kind, spatial_turn.MOVE_REFUSED) from exc
    raise exc


def _living_sharers(
    truth: Snapshot,
    ref: str,
    hero: TurnSubject,
    subjects: Mapping[tuple[str, str], TurnSubject],
) -> list[Any]:
    token = truth.token_by_ref(ref)
    if token is None or token.square is None:
        return []
    return [
        t
        for t in heights.sharing_space(truth, token)
        if (o := _by_ref(t.ref, hero, subjects)) is None
        or spatial_turn.body_state(o) != "dead"
    ]


def ends_turn(record: Any) -> bool:
    edge = getattr(record, "turn_edge", None)
    return edge is not None and edge.kind == "end"


def judged(record: Any) -> bool:
    """Whether *record*'s turn end was already judged here."""
    data = json.loads(record.modifiers_json or "{}")
    return isinstance(data, dict) and COMPONENT in data


def unjudged(record: ResolvedAdjudicationRecord) -> ResolvedAdjudicationRecord:
    """*record*, a judged turn end, as it was before :func:`settle`: its
    ``ending_in_occupied_space`` provenance and the Prone it applied gone."""
    data = json.loads(record.modifiers_json or "{}")
    data.pop(COMPONENT, None)

    def applied_here(e: SheetEffect) -> bool:
        if e.operation != "apply_condition":
            return False
        source = json.loads(e.value_json or "{}").get("source")
        return bool(source == {"record_key": RECORD, "component_key": COMPONENT})

    return record.model_copy(
        update={
            "sheet_effects": tuple(
                e for e in record.sheet_effects if not applied_here(e)
            ),
            "modifiers_json": json.dumps(data, sort_keys=True),
        }
    )


def settle(
    record: ResolvedAdjudicationRecord,
    truth: Snapshot,
    hero: TurnSubject,
    subjects: Mapping[tuple[str, str], TurnSubject],
    *,
    known: Mapping[str, CreatureSize] | None = None,
    new_id: Callable[[], str] = ids.new_id,
) -> ResolvedAdjudicationRecord:
    """*record*, an ``end_turn`` edge, with the rule applied on *truth* (the
    map at that end): its Prone appended to its effects and its
    :meth:`TurnEndSharing.record` under ``ending_in_occupied_space``.
    *hero* and *subjects*: the Turn's state before this edge, its reads only
    (a sharer not among them is not known); *known*: the sizes determined
    (:func:`remembered`). A refusal where an unseen creature shares the
    space reads as ``MOVE_REFUSED``."""
    edge = record.turn_edge
    assert edge is not None  # noqa: S101 - ends_turn(record)
    kind, sid = edge.subject.kind, str(edge.subject.subject_id)
    subject = _subject(kind, sid, hero, subjects)
    token = truth.token_by_ref(f"{kind}:{sid}")
    if subject is None:
        raise AdjudicationRefusal(
            RefusalKind.MISSING_STATE, "the creature whose turn ended isn't read"
        )
    if token is None:
        result = TurnEndSharing("unplaced")
    else:
        sharers = heights.sharing_space(truth, token)
        others: dict[str, TurnSubject] = {}
        for t in sharers:
            found = _by_ref(t.ref, hero, subjects)
            if found is not None:
                others[t.token_id] = found
        try:
            result = edge_end(
                subject,
                record.sheet_effects,
                token.token_id,
                truth,
                others,
                acting_id=hero.subject_id,
                known=known,
                new_id=new_id,
            )
        except AdjudicationRefusal as exc:
            _hide(sharers, exc)
    data = json.loads(record.modifiers_json or "{}")
    data[COMPONENT] = result.record()
    return record.model_copy(
        update={
            "sheet_effects": (*record.sheet_effects, *result.effects),
            "modifiers_json": json.dumps(data, sort_keys=True),
        }
    )


def settle_resumed(
    records: Sequence[ResolvedAdjudicationRecord],
    truth_at: Callable[[int], Snapshot],
    hero: TurnCharacter,
    subjects: Mapping[tuple[str, str], TurnSubject],
    known: Mapping[str, CreatureSize] | None = None,
) -> tuple[ResolvedAdjudicationRecord, ...]:
    """A resumed delivery's *records* (the Turn's state *hero*, *subjects*
    before the first) with each turn end not yet judged settled on
    ``truth_at(position)``: the map as the stored revision and the rest of a
    paused move leave it, which only the delivery plans. The announce Turn's
    :func:`preflight` refused every end that could refuse here; a Prone owed
    before a later non-edge record still refuses (:data:`LATER`), defensively.
    An end the replay judged in order (:func:`fixed_map`) is left as judged."""
    from afterworlds.services.dnd5e_state.turn import advanced

    out = list(records)
    for at, record in enumerate(records):
        if not ends_turn(record) or judged(record):
            continue
        now, around = advanced(
            hero, dict(subjects), tuple(e for r in out[:at] for e in r.sheet_effects)
        )
        settled = settle(record, truth_at(at), now, around, known=known)
        if len(settled.sheet_effects) != len(record.sheet_effects) and any(
            r.turn_edge is None for r in out[at + 1 :]
        ):
            raise AdjudicationRefusal(RefusalKind.UNSUPPORTED_CAPABILITY, LATER)
        out[at] = settled
    return tuple(out)


def _by_ref(
    ref: str, hero: TurnSubject, subjects: Mapping[tuple[str, str], TurnSubject]
) -> TurnSubject | None:
    kind, _, sid = ref.partition(":")
    return _subject(kind, sid, hero, subjects) if sid else None


def _subject(
    kind: str,
    sid: str,
    hero: TurnSubject,
    subjects: Mapping[tuple[str, str], TurnSubject],
) -> TurnSubject | None:
    if kind == "character" and sid == str(hero.subject_id):
        return hero
    return subjects.get((kind, sid))


def _after(
    subject: TurnSubject, expired: Sequence[SheetEffect], acting_id: UUID | None
) -> TurnSubject:
    sid = subject.subject_id
    if isinstance(subject, TurnCreature):
        mine = [
            e for e in expired if e.subject_kind == "creature" and e.subject_id == sid
        ]
    else:
        # As the Turn's own reading (``orchestrator._own_effects``): no kind
        # or no id is the acting character's.
        mine = [
            e
            for e in expired
            if e.subject_kind in (None, "character")
            and (e.subject_id == sid or (e.subject_id is None and sid == acting_id))
        ]
    return with_effects(subject, mine) if mine else subject
