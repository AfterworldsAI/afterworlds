"""A Sphinx of Wonder's Burst of Ingenuity, held before any die — CRD Issue
15d (#231 M1, family: roll alterations, bystanders and turn triggers).

*"Burst of Ingenuity (2/Day). Trigger: The sphinx or another creature within
30 feet makes an ability check or a saving throw. Response: The sphinx adds 2
to the roll."* (``monsters-A-Z.md``:15976; the 2/Day is the template's
``creature_entry_usage`` in its Reactions, and C27 types the response as its
``creature_roll_bonus_reaction``.) The one record holding it is
:data:`SPHINX_OF_WONDER`, the discovery key (tests pin it to the bound
release's typed membership); Find Familiar's special form (and so Pact of the
Chain's familiar) names the same record, so a familiar Sphinx is found by the
same key. Nothing here executes the response: that is read from the holder's
own bound fact (:func:`.reaction_choices.executable`).

Whether the sphinx spends its Reaction and a use is the choice of whoever
controls it. Where the pass can ask it after the die (the service's
``_answering``: sequences on, a settled sheet check, first aid's check or
standalone Initiative, a creature's save effect, a contest, an encounter's
Initiative or a turn start's death save, every bearing holder executable,
each answering one roller by the list or several per roller), each is asked
there in turn; the operations added last answer only once their
certificates govern the Reaction-answer rules (``_answerable``). Any other
roll it can answer is refused before any die (the precise refusal: a fall's
save, whose route does not ask it yet), and every case it cannot answer
rolls as before:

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
needs no range. One naming cannot say which of several rollers is near, so an
operation with several rollers (a creature's save effect, a contest, an
encounter's Initiative) states it per roller in ``reaction_coverage``
(:func:`coverage`): the holder bears on exactly the rollers named and its own
roll, each asked in turn until it takes, and a list naming it where it could
answer two or more refuses; another holder's range left unstated there is
asked before any die. A shared Initiative roll is one roll: answering any
member answers its whole group (:func:`shared_rolls`). A fall's save has no
GameMaster answer, so the map decides (:func:`fall`). Details name no holder
or trait: the story may hold a sphinx the player has not met.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import TYPE_CHECKING

from afterworlds.ingestion.mechanical.representation import ActionCost
from afterworlds.models.dnd5e_state import CreaturePresence, TurnCoordination
from afterworlds.models.rpg import (
    CreatureSaveEffectSelection,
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
    "bearing_on",
    "check",
    "coverage",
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
    "state auras_in_range (an empty list if none covers it), or, where the "
    "operation has several rollers, reaction_coverage per roller"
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
    # #231 M2 everyday: a find's check is its seeker's, a creature hide's the
    # creature's; a passive find rolls nothing.
    if proposal.find is not None:
        if not proposal.find.passive:
            out.add((proposal.find.seeker.kind, str(proposal.find.seeker.subject_id)))
    elif proposal.hide is not None and proposal.hide.hider is not None:
        out.add((proposal.hide.hider.kind, str(proposal.hide.hider.subject_id)))
    elif proposal.operation in _SHEET_CHECKS:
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


def shared_rolls(
    proposal: RollProposal,
    sheet: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
) -> dict[tuple[str, str], frozenset[tuple[str, str]]]:
    """Each combatant rolling Initiative in *proposal* with every member of
    its group: "the GM makes a single roll, so each member of the group has
    the same Initiative" (``playing-the-game.md``:891). A Reaction answering
    one member's Initiative answers that one roll, the whole group's. Empty
    for any other operation, or one its own preflight refuses."""
    if proposal.operation not in _ENTRY_OPS:
        return {}
    from afterworlds.pipeline.rpg import encounters

    try:
        prepared = encounters.prepare_start(proposal, sheet, subjects)
    except AdjudicationRefusal:
        return {}  # the operation's own preflight refuses it, in order
    out: dict[tuple[str, str], frozenset[tuple[str, str]]] = {}
    for group in prepared.groups:
        keys = frozenset((m.kind, str(m.subject_id)) for m in group.members)
        out.update(dict.fromkeys(keys, keys))
    return out


def grouped(
    bearing: list[tuple[TurnSubject, frozenset[tuple[str, str]]]],
    groups: Mapping[tuple[str, str], frozenset[tuple[str, str]]],
) -> tuple[list[tuple[TurnSubject, frozenset[tuple[str, str]]]], set[str]]:
    """*bearing* with each holder's rollers widened to the whole of every
    shared roll it answers (:func:`shared_rolls`), and the ids of holders so
    widened whose rollers are now exactly one roll each (its own group's, or
    the groups the GameMaster's per-roller range names)."""
    if not groups:
        return bearing, set()
    out: list[tuple[TurnSubject, frozenset[tuple[str, str]]]] = []
    exact: set[str] = set()
    for holder, rollers in bearing:
        wide = frozenset().union(*(groups.get(r, frozenset({r})) for r in rollers))
        out.append((holder, wide))
        if wide != rollers:
            exact.add(str(holder.subject_id))
    return out, exact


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
    covered: Mapping[str, frozenset[tuple[str, str]]] | None = None,
) -> set[str]:
    """Refuse, before any die, an operation whose ability check or saving
    throw by one of *rolling* an *able* holder (:func:`answers`) can answer:
    its own roll, or another's while the GameMaster's *in_range* (or, for a
    save effect, its per-roller *covered*: :func:`bearing_on`) places it in
    range. Unstated while a holder could answer another's roll, it is asked.
    *refused*: holders (by id) whose reads an override changed
    (:func:`standing`); such a holder bearing on the roll refuses with that
    certification. Returns the ids of the holders asked about (their range is
    consumed)."""
    asked, bearing = bearing_on(able, rolling, in_range, covered)
    if bearing:
        own = [h for h, _ in bearing if _key(h) in rolling]
        raise _refusal(own or [h for h, _ in bearing], refused or {})
    return asked


def coverage(
    proposal: RollProposal,
    holders: Iterable[str],
    rolling: Iterable[tuple[str, str]] = (),
) -> dict[str, frozenset[tuple[str, str]]] | None:
    """*proposal*'s per-roller range (``reaction_coverage``) where it has
    several rollers and states range per roller: a creature's save effect
    (its targets), a contest (both participants) or an encounter's start or
    join (*rolling*: every combatant rolling Initiative, :func:`rollers`).
    ``None`` for any other operation (one ``auras_in_range`` naming).

    Each holder id maps to exactly the other rollers the GameMaster places
    within its range. Refused before any die: a holder that is no Burst
    holder of the story (*holders*, by id), one named twice or also in
    ``auras_in_range``, and rollers that repeat, name the holder itself (its
    own roll needs no range) or are not the operation's rollers. Details
    name no holder (it may be unmet)."""
    selection: CreatureSaveEffectSelection | RollProposal
    targets: set[tuple[str, str]]
    entry = proposal.operation in _ENTRY_OPS
    if proposal.reaction_coverage and proposal.contest is None and not entry:
        # Never silently dropped: only a contest and an encounter's
        # Initiative read it at this level.
        raise AdjudicationRefusal(
            RefusalKind.INVALID_SELECTION,
            "reaction_coverage is stated on an operation that does not read it",
        )
    if proposal.creature_save_effect is not None:
        selection = proposal.creature_save_effect
        targets = {(t.kind, str(t.subject_id)) for t in selection.targets}
    elif proposal.contest is not None:
        selection = proposal
        targets = {
            (p.subject.kind, str(p.subject.subject_id))
            for p in (proposal.contest.initiator, proposal.contest.resister)
        }
    elif entry:
        selection = proposal
        targets = set(rolling)
    else:
        return None
    known = set(holders)
    named = {
        str(r.subject_id)
        for r in selection.auras_in_range or ()
        if r.kind == "creature"
    }
    out: dict[str, frozenset[tuple[str, str]]] = {}
    for c in selection.reaction_coverage or ():
        holder = str(c.holder.subject_id)
        rollers = [(r.kind, str(r.subject_id)) for r in c.rollers]
        if c.holder.kind != "creature" or holder not in known:
            detail = "names a creature whose Reaction cannot answer these saves"
        elif holder in out:
            detail = "names one holder twice"
        elif holder in named:
            detail = "names a holder also named in auras_in_range"
        elif len(set(rollers)) != len(rollers):
            detail = "names one roller twice for a holder"
        elif ("creature", holder) in rollers:
            detail = "lists a holder's own save, which needs no range"
        elif set(rollers) - targets:
            detail = "names a roller that is not a roller of this operation"
        else:
            out[holder] = frozenset(rollers)
            continue
        raise AdjudicationRefusal(
            RefusalKind.INVALID_SELECTION, f"reaction_coverage {detail}"
        )
    return out


def bearing_on(
    able: Sequence[TurnSubject],
    rolling: set[tuple[str, str]],
    in_range: Iterable[SubjectRef] | None,
    covered: Mapping[str, frozenset[tuple[str, str]]] | None = None,
) -> tuple[set[str], list[tuple[TurnSubject, frozenset[tuple[str, str]]]]]:
    """:func:`check` without its hold: the ids asked about, and each *able*
    holder that can answer a roll here with the rollers it can answer (its
    own roll; every roller of the operation when the GameMaster's *in_range*
    names it). Unstated while a holder could answer another's roll, it is
    asked (``MISSING_STATE``).

    *covered*: for an operation stating per-roller range (a creature's save
    effect, :func:`coverage`; ``None`` for any other), holder ids with the
    other rollers in range; such a holder answers exactly those and its own
    roll. There, *in_range* naming a holder that would answer two or more
    rollers (its own counted) says nothing of which, so it refuses
    (``INVALID_SELECTION``), and any other holder's range to a roller not its
    own, unstated in both, is asked before anything else bears (a second
    holder is never left out beside one that bears, nor a roller's own save
    widened to every roller)."""
    if not rolling or not able:
        return set(), []
    cover = covered or {}
    out: list[tuple[TurnSubject, frozenset[tuple[str, str]]]] = []
    others = [
        h for h in able if _key(h) not in rolling and str(h.subject_id) not in cover
    ]
    named_ids = (
        None
        if in_range is None
        else {str(r.subject_id) for r in in_range if r.kind == "creature"}
    )
    if (
        covered is not None
        and named_ids is None
        and any(str(h.subject_id) not in cover and rolling - {_key(h)} for h in able)
    ):
        raise AdjudicationRefusal(RefusalKind.MISSING_STATE, _ASKED)
    for h in able:
        if str(h.subject_id) in cover:
            exact = (cover[str(h.subject_id)] | {_key(h)}) & rolling
            if exact:
                out.append((h, frozenset(exact)))
        elif _key(h) in rolling:
            # Beside other rollers, unless the stated list leaves it out it
            # may be in range of them too: never only its own roll silently.
            beside = bool(rolling - {_key(h)}) and (
                named_ids is None or str(h.subject_id) in named_ids
            )
            out.append((h, frozenset(rolling if beside else {_key(h)})))
    asked = {str(h.subject_id) for h in able}
    if named_ids is None:
        if others:
            # Another holder's range is unstated: asked, even beside a roll
            # some holder answers (that answer would assume it out of range).
            raise AdjudicationRefusal(RefusalKind.MISSING_STATE, _ASKED)
        return asked, out
    # Named: in range of the operation's rollers, it may answer any of them.
    out += [(h, frozenset(rolling)) for h in others if str(h.subject_id) in named_ids]
    if covered is not None and any(
        str(h.subject_id) in named_ids and len(rollers) > 1 for h, rollers in out
    ):
        # Two rollers (its own among them, or two others): one naming per
        # operation does not say which it is in range of.
        raise AdjudicationRefusal(
            RefusalKind.INVALID_SELECTION,
            "auras_in_range names a creature whose Reaction could answer "
            "several of this operation's rolls, and one list cannot say which; "
            "name the rollers within its range in reaction_coverage instead",
        )
    return asked, out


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
    only coarsely refuses (unknown); one within :data:`RANGE_FT` refuses. A
    story token one of *records* binds to a holder places it there, and a
    sphinx one of them admits into combat refuses unless out of range.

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
    # #231 M1: a story-placed token a record of the Turn binds to its
    # combatant (``encounters.bind``) is that combatant where it stands; the
    # binding commits after the move and only renames it, so the fall reads
    # it there.
    by_id = {t.token_id: t for t in placed.values()}
    for r in records:
        for b in r.tokens_bound:
            if b.token in by_id:
                placed[f"{b.subject.kind}:{b.subject.subject_id}"] = by_id[b.token]
    me = placed.get(f"character:{mover.sheet_id}")

    def near(token: Token) -> bool | None:
        """Whether *token* is within :data:`RANGE_FT` of the mover; ``None``
        where either is placed only coarsely."""
        if token.square is None or me is None or me.square is None:
            return None
        gaps = (distance_to_token_ft(s, token) for s in token_squares(me))
        return any(d is None or d <= RANGE_FT for d in gaps)

    edges = any(r.turn_edge is not None for r in records)
    moved = any(r.encounter_event is not None for r in records)
    for entering in _entering_holders(records):
        # A Sphinx of Wonder entering combat this Turn has no stored state
        # for the scan to read, and its entry's order against the fall is not
        # recorded: where it could be in range, the save is held.
        token = placed.get(f"creature:{entering}")
        if token is not None and near(token) is not False:
            raise AdjudicationRefusal(RefusalKind.UNSUPPORTED_CAPABILITY, _HELD)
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
        within = near(token)
        if within is False:
            continue  # out of range: the save does not rest on it
        coarse = within is None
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


def _entering_holders(records: Sequence[ResolvedAdjudicationRecord]) -> set[str]:
    """The ids of the Sphinxes of Wonder the Turn's *records* admit into
    combat (an entry's ``admitted`` provenance, ``encounters.prepare_start``)."""
    import json

    out: set[str] = set()
    for r in records:
        try:
            facts = json.loads(r.modifiers_json)
        except ValueError:
            continue  # not an entry's provenance
        admitted = facts.get("admitted") if isinstance(facts, dict) else None
        for new in admitted if isinstance(admitted, list) else ():
            if isinstance(new, dict) and new.get("template") in TEMPLATES:
                out.add(str(new.get("subject_id")))
    return out
