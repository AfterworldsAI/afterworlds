"""A Sphinx of Wonder's Burst of Ingenuity, held before any die — CRD Issue
15d (#231 M1, family: roll alterations, bystanders and turn triggers).

*"Burst of Ingenuity (2/Day). Trigger: The sphinx or another creature within
30 feet makes an ability check or a saving throw. Response: The sphinx adds 2
to the roll."* (``monsters-A-Z.md``:15976; C26 types the 2/Day as the
template's ``creature_entry_usage`` in its Reactions.) The one record holding
it is :data:`SPHINX_OF_WONDER`; Find Familiar's special form (and so Pact of
the Chain's familiar) names the same record, so a familiar Sphinx is found by
the same key.

Whether the sphinx spends its Reaction and a use is the choice of whoever
controls it, and no route offers that choice. So a roll it can answer is
refused before any die (milestone 1's precise refusal; the row stays open),
and every case it cannot answer rolls as before:

* it is dead, a familiar recorded away (dismissed), or unable to take
  Reactions (its own conditions: :func:`.conditions.cannot_act`);
* its Reaction is spent in the encounter, as the operation will read the turn
  document (a ``begin_turn`` of its own earlier in the Turn regains it);
* both printed uses are recorded spent (unrecorded counters leave a use
  possible, so they hold);
* nobody in the operation makes an ability check or saving throw (an attack
  or damage roll), or no roller is within 30 feet.

Range is the GameMaster's spatial fact, stated in the operation's
``auras_in_range`` as for another combatant's covering trait
(:func:`.prose_holds.check_covering`): unstated while a holder could answer,
it is asked; an empty list runs; a named holder refuses. The sphinx's own roll
needs no range. A fall's save has no GameMaster answer, so the map decides
(:func:`fall`). Details name no holder or trait: the story may hold a sphinx
the player has not met.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import TYPE_CHECKING

from afterworlds.ingestion.mechanical.representation import ActionCost
from afterworlds.models.dnd5e_state import CreaturePresence, TurnCoordination
from afterworlds.models.rpg import (
    ResolvedAdjudicationRecord,
    RollProposal,
    SubjectRef,
)
from afterworlds.pipeline.rpg import checks, creature_effects, damage, familiars
from afterworlds.pipeline.rpg.bystanders import settled_incapacitated
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    Operation,
    RefusalKind,
)
from afterworlds.pipeline.rpg.conditions import cannot_act
from afterworlds.services.dnd5e_state.turn import (
    TurnCharacter,
    TurnCreature,
    TurnSubject,
)

if TYPE_CHECKING:
    from afterworlds.mapper.models import Token

__all__ = [
    "ENTRY",
    "RANGE_FT",
    "SPHINX_OF_WONDER",
    "TEMPLATES",
    "answers",
    "check",
    "fall",
    "holds",
    "rollers",
]

SPHINX_OF_WONDER = "monsters.sphinxes.sphinx_of_wonder"
ENTRY = "Burst of Ingenuity"
TEMPLATES: frozenset[str] = frozenset({SPHINX_OF_WONDER})
#: "another creature within 30 feet" (:15976).
RANGE_FT = 30

#: Operations in which the acting character makes an ability check: the
#: check operations and first aid's Wisdom (Medicine) check.
_SHEET_CHECKS = frozenset(
    {*(o.value for o in checks.CHECK_OPERATIONS), Operation.STABILIZE.value}
)
_ENTRY_OPS = frozenset(
    {Operation.START_ENCOUNTER.value, Operation.JOIN_ENCOUNTER.value}
)

_ASKED = (
    "another creature's trait may change this ability check or saving throw; "
    "state auras_in_range (an empty list if none covers it)"
)
_HELD = (
    "a creature's Reaction can change this ability check or saving throw and "
    "is not executable here"
)
_RULED = (
    "an override changed another creature's authority, so whether its trait "
    "changes this ability check or saving throw is not certified"
)


def _key(subject: TurnSubject) -> tuple[str, str]:
    kind = "creature" if isinstance(subject, TurnCreature) else "character"
    return kind, str(subject.subject_id)


def holds(subject: TurnSubject) -> bool:
    """Whether *subject* is a Sphinx of Wonder (its stat block, familiar or
    not)."""
    return (
        isinstance(subject, TurnCreature)
        and subject.stored.state.template_record_key in TEMPLATES
    )


def may_roll(proposal: RollProposal) -> bool:
    """Whether *proposal* itself makes an ability check or rolls Initiative
    (:func:`rollers`' operation and contest cases), judged before any subject
    is read: an entry counts whoever its creating effect places. The saves
    an operation forces are the service's ``_aura_savers``."""
    return proposal.operation in _SHEET_CHECKS | _ENTRY_OPS or (
        proposal.contest is not None
    )


def rollers(
    proposal: RollProposal,
    sheet: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
    savers: Iterable[tuple[str, str]],
) -> set[tuple[str, str]]:
    """Every subject making an ability check or saving throw in *proposal*:
    the *savers* the service found (forced and zero-HP saves, a dying
    subject's death save), the acting character's check, both sides of a
    contest, and each combatant rolling Initiative as an encounter starts or
    is joined (not one its creating effect places)."""
    out = set(savers)
    if proposal.operation in _SHEET_CHECKS:
        out.add(("character", str(sheet.subject_id)))
    contest = proposal.contest
    if contest is not None:
        out |= {
            (p.subject.kind, str(p.subject.subject_id))
            for p in (contest.initiator, contest.resister)
        }
    if proposal.operation in _ENTRY_OPS:
        from afterworlds.pipeline.rpg import encounters

        try:
            prepared = encounters.prepare_start(proposal, sheet, subjects)
        except AdjudicationRefusal:
            return out  # the operation's own preflight refuses it, in order
        out |= {(m.kind, str(m.subject_id)) for g in prepared.groups for m in g.members}
    return out


def answers(
    holder: TurnSubject,
    document: TurnCoordination | None,
    *,
    edges: bool,
    unsettled: bool = False,
) -> bool:
    """Whether *holder* can answer a roll with its Reaction now. *document*:
    the turn document as the operation reads it. *edges*: the Turn has turn
    edges, at which a timed Incapacitated may lapse first, so only a settled
    one (:func:`.bystanders.settled_incapacitated`) keeps it from reacting.
    *unsettled*: an earlier operation of the Turn can change its zero-HP
    state (wake it), so no condition read before it keeps it from reacting."""
    if not holds(holder):
        return False
    assert isinstance(holder, TurnCreature)  # noqa: S101 - holds() checked
    death = holder.stored.state.death_state
    if death is not None and death.dead:
        return False
    presence = holder.stored.state.presence
    # A familiar away (its pocket dimension) is within no one's 30 feet; an
    # unrecorded presence leaves it possibly here.
    if familiars.is_familiar(holder) and presence not in (
        None,
        CreaturePresence.PRESENT,
    ):
        return False
    if damage.reaction_gone(document, holder):
        return False
    if holder.index is None:
        return True  # its conditions and uses are unread: possibly able
    try:
        blocked = cannot_act(holder, ActionCost.REACTION) is not None
    except AdjudicationRefusal as exc:
        if exc.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION:
            raise  # an overridden authority is not an unread condition
        blocked = False  # an unread condition is no answer
    if blocked and not unsettled and (not edges or settled_incapacitated(holder)):
        return False
    try:
        left = creature_effects.remaining(holder, ENTRY)
    except AdjudicationRefusal as exc:
        if exc.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION:
            raise  # a house-ruled template is refused by name, not held
        return True  # no counters recorded: whether a use is left is unknown
    return left != 0


def standing(
    holder: TurnSubject,
    document: TurnCoordination | None,
    *,
    edges: bool,
    unsettled: bool = False,
) -> bool | AdjudicationRefusal:
    """:func:`answers`, with an incompatible certification of the holder's
    reads returned rather than raised: it refuses only a roll the holder's
    answer bears on (its own, or one it is named or placed in range of), so
    a holder out of range leaves the roll as it was."""
    try:
        return answers(holder, document, edges=edges, unsettled=unsettled)
    except AdjudicationRefusal as exc:
        if exc.kind is not RefusalKind.INCOMPATIBLE_CERTIFICATION:
            raise
        # The kind is kept; the detail names no holder (it may be unmet).
        refusal = AdjudicationRefusal(RefusalKind.INCOMPATIBLE_CERTIFICATION, _RULED)
        refusal.__cause__ = exc
        return refusal


def _refusal(
    holders: Iterable[TurnSubject], refused: Mapping[str, AdjudicationRefusal]
) -> AdjudicationRefusal:
    """The refusal for *holders* bearing on a roll: a holder's incompatible
    certification first, else the hold."""
    for h in holders:
        if str(h.subject_id) in refused:
            return refused[str(h.subject_id)]
    return AdjudicationRefusal(RefusalKind.UNSUPPORTED_CAPABILITY, _HELD)


def check(
    able: Sequence[TurnSubject],
    rolling: set[tuple[str, str]],
    in_range: Iterable[SubjectRef] | None,
    refused: Mapping[str, AdjudicationRefusal] | None = None,
) -> set[str]:
    """Refuse, before any die, an operation whose ability check or saving
    throw by one of *rolling* an *able* holder (:func:`answers`) can answer:
    its own roll, or another's while the GameMaster's *in_range* names it.
    Unstated while a holder could answer another's roll, it is asked.
    *refused*: holders (by id) whose reads an override changed
    (:func:`standing`); such a holder bearing on the roll refuses with that
    certification. Returns the ids of the holders asked about (their range is
    consumed)."""
    refused = refused or {}
    if not rolling or not able:
        return set()
    own = [h for h in able if _key(h) in rolling]
    if own:
        raise _refusal(own, refused)
    asked = {str(h.subject_id) for h in able}
    if in_range is None:
        raise AdjudicationRefusal(RefusalKind.MISSING_STATE, _ASKED)
    named = asked & {str(r.subject_id) for r in in_range if r.kind == "creature"}
    if named:
        raise _refusal((h for h in able if str(h.subject_id) in named), refused)
    return asked


def fall(
    holders: Iterable[TurnSubject],
    mover: TurnCharacter,
    tokens: Iterable[Token],
    document: TurnCoordination | None = None,
    records: Sequence[ResolvedAdjudicationRecord] = (),
) -> None:
    """Refuse, before a fall's save (Relentless Rage's), one an able holder
    could answer. No GameMaster names a range for a fall, so the map as the
    move leaves it decides, as :func:`.bystanders.fall_auras` does: a holder
    with no token on the mover's map is out of range; one or the mover placed
    only coarsely refuses (unknown); one within :data:`RANGE_FT` refuses.

    *document* and *records*: the encounter's coordination the Turn read and
    the Turn's other records. The fall's order among them is not recorded, so
    a Reaction spent in *document* counts only when no record could regain it
    (the holder's own turn beginning, or any encounter event); a turn edge may
    lapse a timed Incapacitated, and a record changing the holder may wake it.
    Without a document (no encounter tracked) a Reaction is never spent.

    Certification, only where the holder bears on the save (in range, or its
    place unknown): a holder whose reads an override changed refuses with
    that certification; one whose spent Reaction alone lets the save roll
    certifies the Reaction rule as Slow Fall's does (``slow_fall_reaction``
    is exactly ``glossary.reaction/reaction``), so a fall it does not bear
    on reads nothing more."""
    from afterworlds.mapper.geometry import distance_to_token_ft
    from afterworlds.mapper.models import token_squares
    from afterworlds.pipeline.rpg.capability import certify_fall

    placed = {t.ref: t for t in tokens}
    me = placed.get(f"character:{mover.sheet_id}")
    edges = any(r.turn_edge is not None for r in records)
    moved = any(r.encounter_event is not None for r in records)
    for holder in holders:
        key = _key(holder)
        begins = any(
            r.turn_edge is not None
            and r.turn_edge.kind == "begin"
            and (r.turn_edge.subject.kind, str(r.turn_edge.subject.subject_id)) == key
            for r in records
        )
        touched = begins or any(
            e.subject_kind == key[0] and str(e.subject_id) == key[1]
            for r in records
            for e in r.sheet_effects
        )
        read = None if begins or moved else document
        # Judged without the Reaction first: only the spent read differs.
        able = standing(holder, None, edges=edges, unsettled=touched)
        if able is False:
            continue
        token = placed.get(f"creature:{holder.subject_id}")
        if token is None:
            continue
        coarse = token.square is None or me is None or me.square is None
        if not coarse:
            assert me is not None  # noqa: S101 - not coarse
            near = (distance_to_token_ft(s, token) for s in token_squares(me))
            if not any(d is None or d <= RANGE_FT for d in near):
                continue  # out of range: the save does not rest on it
        if damage.reaction_gone(read, holder):
            # Its spent Reaction alone lets the save roll (read before its
            # uses, as :func:`answers` does): certify that rule.
            if mover.index is None:
                raise AdjudicationRefusal(RefusalKind.UNSUPPORTED_CAPABILITY, _HELD)
            certify_fall(mover.index, "slow_fall_reaction")
            continue
        if isinstance(able, AdjudicationRefusal):
            raise able
        if coarse:
            raise AdjudicationRefusal(
                RefusalKind.MISSING_STATE,
                "where another creature stands is known only coarsely, so whether "
                "its trait changes this fall's save is unknown",
            )
        raise AdjudicationRefusal(RefusalKind.UNSUPPORTED_CAPABILITY, _HELD)
