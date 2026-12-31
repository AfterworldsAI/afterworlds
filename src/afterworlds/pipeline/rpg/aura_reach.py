"""The map against the GameMaster's ``auras_in_range`` for another
creature's ranged trait — CRD Issue 15d (#231 M1).

``auras_in_range`` is the GameMaster's spatial fact (OD-15c-1). Where the
scene's map places the creatures on detailed squares, a list the squares
contradict is refused before any die. The map only ever refuses: it never
lifts a hold nor runs an effect (no typed reach is read here), and a coarse
or missing placement leaves the GameMaster's fact standing. A list is
contradicted when:

* a named holder stands beyond its reach of every creature it is named for
  (a roster trait, :data:`REACH`; Burst of Ingenuity's 30 feet; Bound's 60
  feet for the Shield Guardian, whose naming stands for Protection too); or
* an unnamed holder surely covers a creature: a distance-only trait
  (:data:`DISTANCE_ONLY`) within reach, an "any creature" Emanation
  (:data:`EMANATIONS`) within reach along a line no wall or solid blocks
  (an area excludes a point only where Total Cover blocks every line,
  ``rules-glossary.md``:221), or a Sphinx of Wonder within 30 feet of a
  roller it is not placed in range of. For any other trait ``[]`` within
  reach can be right: an ally, an enemy, sight, a kind or a post-success
  immunity decides it. An omission is judged only where the holder surely
  works (alive, read, not Incapacitated where its text says so, and no
  earlier operation of the Turn that could change it).

Reaches are read from ``monsters-A-Z.md`` (line per entry). Distance is the
map's between the two tokens' spaces, up and down included
(:func:`.mapper.heights.distance_between_ft`).

**Stale map.** The orchestrator passes the map as the Turn's move left it
(:class:`Placement`). A token an earlier operation of the Turn can move, or
a committed move's own effect source, is not read (:meth:`Placement.without`);
a Turn interrupted for Opportunity Attacks, and a resumed sequence, read no
map at all, since their rolls are not made where the map shows.

**Hidden tokens.** Where a contradiction involves a token the map hides from
the party, the refusal says only that the action can't be resolved here yet
(the precise one is its ``__cause__``): the party learns nothing of where an
unseen creature stands.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from afterworlds.models.rpg import SubjectRef
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.services.dnd5e_state.turn import TurnCreature, TurnSubject

if TYPE_CHECKING:
    from afterworlds.mapper.models import Snapshot, Token

__all__ = [
    "BOUND_FT",
    "DISTANCE_ONLY",
    "EMANATIONS",
    "PROTECTION_FT",
    "REACH",
    "Placement",
    "check_bound",
    "check_burst",
    "check_map",
    "feet_between",
    "token_ref",
]

_M = "monsters."
#: A roster holder's trait reach in feet, from its source line.
REACH: dict[str, tuple[str, int]] = {
    _M + "ghast.ghast": ("Stench", 5),  # :6748, "a 5-foot Emanation"
    _M + "gibbering_mouther.gibbering_mouther": ("Gibbering", 20),  # :6991
    _M + "hezrou.hezrou": ("Stench", 10),  # :9207, "a 10-foot Emanation"
    _M + "pit_fiend.pit_fiend": ("Fear Aura", 20),  # :13196, "any enemy"
    _M + "sea_hag.sea_hag": ("Vile Appearance", 30),  # :14880
    _M + "hobgoblins.hobgoblin_captain": ("Aura of Authority", 10),  # :9519
}
#: Traits whose printed target is "any creature" within a distance, with no
#: ally, sight or post-success immunity, and not an area of effect, so the
#: map's distance alone decides who is covered.
DISTANCE_ONLY = frozenset({_M + "gibbering_mouther.gibbering_mouther"})
#: "Any creature" Emanations with no other qualifier (the Hezrou's Stench):
#: covered where within reach and some line from the holder is unblocked.
EMANATIONS = frozenset({_M + "hezrou.hezrou"})
#: Protection: "the wearer is within 5 feet of the guardian" (:15147). Not
#: read to lift its hold: no typed reach exists (C27).
PROTECTION_FT = 5
#: Bound: "within 60 feet of the amulet's wearer" (:15129).
BOUND_FT = 60

_GENERIC = "this action can't be resolved here yet"


@dataclass(frozen=True)
class Placement:
    """The scene's map as the Turn's move left it (the orchestrator's
    landed truth), less the tokens of *stale* refs. *party*: that truth as
    the party is shown it (the Turn's ``player_snapshot``), which alone
    decides whose place a refusal may reveal."""

    snapshot: Snapshot
    party: Snapshot
    stale: frozenset[str] = field(default=frozenset())

    def without(self, keys: Iterable[tuple[str, str]]) -> Placement:
        """This placement with the tokens of *keys* (kind, subject id) unread."""
        refs = {f"{kind}:{subject_id}" for kind, subject_id in keys}
        return Placement(self.snapshot, self.party, self.stale | refs)

    def token(self, subject: TurnSubject) -> Token | None:
        ref = token_ref(subject)
        if ref in self.stale:
            return None
        return next((t for t in self.snapshot.tokens if t.ref == ref), None)

    def feet(self, a: TurnSubject, b: TurnSubject) -> int | None:
        one, other = self.token(a), self.token(b)
        if one is None or other is None:
            return None
        from afterworlds.mapper.heights import distance_between_ft

        return distance_between_ft(self.snapshot, one, other)

    def hidden(self, subjects: Iterable[TurnSubject]) -> bool:
        """Whether any of *subjects* has a token the party's projection
        leaves out: flagged hidden, or simply out of sight (behind a wall)."""
        tokens = [t for s in subjects if (t := self._placed(s)) is not None]
        # As gamemaster_map: a token the projection lacks is unseen.
        return any(self.party.token(t.token_id) is None for t in tokens)

    def _placed(self, subject: TurnSubject) -> Token | None:
        """*subject*'s token on the truth, stale or not."""
        ref = token_ref(subject)
        return next((t for t in self.snapshot.tokens if t.ref == ref), None)

    def open_within(self, a: TurnSubject, b: TurnSubject, feet: int) -> bool:
        """Whether some square of *a* is within *feet* of some square of *b*
        along a line no wall, solid or full cover blocks (corners count as
        blocking): Total Cover is then not on every line."""
        from afterworlds.mapper.geometry import sight_line
        from afterworlds.mapper.heights import span_ft
        from afterworlds.mapper.models import token_squares

        one, other = self.token(a), self.token(b)
        if one is None or other is None:
            return False
        first, second = span_ft(self.snapshot, one), span_ft(self.snapshot, other)
        for s in token_squares(one):
            for t in token_squares(other):
                line = sight_line(
                    self.snapshot, s, t, origin_ft=first, target_ft=second
                )
                if line.distance_ft > feet:
                    continue
                if line.clear and line.obstruction != "full" and not line.corners:
                    return True
        return False


def token_ref(subject: TurnSubject) -> str:
    """The map token ref of *subject* (a character's subject id is its sheet)."""
    kind = "creature" if isinstance(subject, TurnCreature) else "character"
    return f"{kind}:{subject.subject_id}"


def _feet(one: Token, other: Token) -> int | None:
    from afterworlds.mapper.geometry import distance_ft
    from afterworlds.mapper.models import token_squares

    mine, theirs = token_squares(one), token_squares(other)
    if not mine or not theirs:
        return None
    return min(distance_ft(s, t) for s in mine for t in theirs)


def feet_between(a: TurnSubject, b: TurnSubject, tokens: Iterable[Token]) -> int | None:
    """The grid distance between *a* and *b*'s tokens, nearest squares; or
    ``None`` when either has no token or is placed only coarsely."""
    placed = {t.ref: t for t in tokens}
    one, other = placed.get(token_ref(a)), placed.get(token_ref(b))
    if one is None or other is None:
        return None
    return _feet(one, other)


def _contradicted(placement: Placement, involved: Iterable[TurnSubject]) -> None:
    precise = AdjudicationRefusal(
        RefusalKind.INVALID_SELECTION,
        "auras_in_range does not match where the scene's map places the combatants",
    )
    if not placement.hidden(involved):
        raise precise
    raise AdjudicationRefusal(RefusalKind.INVALID_SELECTION, _GENERIC) from precise


def _surely_working(holder: TurnSubject, ends_incapacitated: bool) -> bool:
    """*holder*'s trait surely works now: alive, its conditions read, and,
    where its text says so, not Incapacitated by any condition at all."""
    from afterworlds.ingestion.mechanical.representation import ConditionKind
    from afterworlds.pipeline.rpg import prose_holds
    from afterworlds.pipeline.rpg.conditions import effective

    if prose_holds._dead(holder) or holder.index is None:
        return False
    if not ends_incapacitated:
        return True
    try:
        found = effective(holder, holder.index)
    except AdjudicationRefusal:
        return False  # unread or uncertified: no sure answer
    return not any(e.condition is ConditionKind.INCAPACITATED for e in found)


def check_map(
    holders: Iterable[TurnSubject],
    subjects: Iterable[TurnSubject],
    starting: str | None,
    rollers: set[str],
    in_range: Iterable[SubjectRef] | None,
    placement: Placement,
    *,
    settled: frozenset[str] = frozenset(),
) -> None:
    """Refuse, before any die, an operation whose ``auras_in_range`` the map
    contradicts for a :data:`REACH` holder that bears on it: a start-of-turn
    aura on *starting* (a subject id) beginning its turn, or Aura of
    Authority on *rollers* (subject ids; the hobgoblin's own roll needs no
    range, :func:`.prose_holds.check_covering`). Unstated (*in_range*
    ``None``) is that function's question. A named holder bears as there
    (:func:`.prose_holds._active`); an omission is judged only for a holder
    in *settled* (subject ids no earlier operation of the Turn can change)
    that surely works."""
    from afterworlds.pipeline.rpg import prose_holds

    if in_range is None:
        return
    named = {str(r.subject_id) for r in in_range}
    by_id = {str(s.subject_id): s for s in subjects}
    for holder in holders:
        hid = str(holder.subject_id)
        template = prose_holds._template(holder) or ""
        reach = REACH.get(template)
        if reach is None:
            continue
        aura = prose_holds.START_TURN_AURAS.get(template)
        if aura is not None:
            bearing = {starting} - {hid} if starting is not None else set()
            works = aura[1]
        else:
            bearing = rollers - {hid}
            works = True
        if not bearing:
            continue
        # An unread creature is unmeasured: it never counts as beyond reach.
        feet = {
            i: placement.feet(holder, by_id[i]) if i in by_id else None for i in bearing
        }
        if hid in named:
            if not prose_holds._active(holder, works):
                continue
            # Beyond reach of every creature it is named for, each measured.
            if all(f is not None and f > reach[1] for f in feet.values()):
                _contradicted(placement, [holder, *(by_id[i] for i in bearing)])
            continue
        if hid not in settled or not _surely_working(holder, works):
            continue
        for i, f in feet.items():
            if f is None or f > reach[1]:
                continue
            if template in DISTANCE_ONLY or (
                template in EMANATIONS
                and placement.open_within(holder, by_id[i], reach[1])
            ):
                _contradicted(placement, [holder, by_id[i]])


def check_burst(
    able: Iterable[TurnSubject],
    rolling: set[tuple[str, str]],
    in_range: Iterable[SubjectRef] | None,
    covered: Mapping[str, frozenset[tuple[str, str]]] | None,
    subjects: Mapping[tuple[str, str], TurnSubject],
    placement: Placement,
    refused: Iterable[str] = (),
) -> None:
    """Refuse, before any die, an operation whose Burst of Ingenuity range
    the map contradicts (:mod:`.burst`; 30 feet, :data:`.burst.RANGE_FT`).
    For each *able* holder (one an override changed, *refused*, is left to
    its certification), against each other roller of *rolling*: one the
    GameMaster places in range (named in *in_range*: every roller; or per
    roller in *covered*) that the map measures beyond 30 feet (named: of
    every roller), or one placed out of range the map measures within 30
    feet. The holder's own roll needs no range. Where the holder's range is
    unstated (asked by :func:`.burst.bearing_on`) nothing is judged."""
    from afterworlds.pipeline.rpg.burst import RANGE_FT

    named = (
        None
        if in_range is None
        else {str(r.subject_id) for r in in_range if r.kind == "creature"}
    )
    cover = covered or {}
    skip = set(refused)
    for holder in able:
        hid = str(holder.subject_id)
        others = rolling - {("creature", hid)}
        if hid in skip or not others:
            continue
        if hid in cover:
            claimed = cover[hid]
        elif named is None:
            continue
        elif hid in named:
            claimed = frozenset(others)
        else:
            claimed = frozenset()
        feet = {r: placement.feet(holder, subjects[r]) for r in others if r in subjects}
        if hid not in cover and claimed:
            far = len(feet) == len(others) and all(
                f is not None and f > RANGE_FT for f in feet.values()
            )
            if far:
                _contradicted(placement, [holder, *(subjects[r] for r in others)])
            continue
        for r, f in feet.items():
            if f is None:
                continue
            if (r in claimed) != (f <= RANGE_FT):
                _contradicted(placement, [holder, subjects[r]])


def check_bound(
    subjects: Iterable[TurnSubject],
    victims: Iterable[TurnSubject],
    in_range: Iterable[SubjectRef] | None,
    placement: Placement,
) -> None:
    """Refuse, before any die, a damaging operation whose ``auras_in_range``
    names a living Shield Guardian the map places beyond Bound's 60 feet of
    every creature the operation can damage (its naming says it is within 60
    feet of the wearer; Protection's 5 feet is inside it). A guardian within
    60 feet of a victim but beyond 5 is no contradiction, and its hold
    stands: nothing types Protection's reach."""
    from afterworlds.pipeline.rpg import prose_holds

    if not in_range:
        return
    named = {str(r.subject_id) for r in in_range}
    hurt = list(victims)
    everyone = list(subjects)
    guardians = prose_holds.shared_in_range(everyone)
    for holder in everyone:
        key = ("creature", str(holder.subject_id))
        if key not in guardians or key[1] not in named or prose_holds._dead(holder):
            continue
        others = [v for v in hurt if v.subject_id != holder.subject_id]
        if not others:
            continue
        feet = [placement.feet(holder, v) for v in others]
        if all(f is not None and f > BOUND_FT for f in feet):
            _contradicted(placement, [holder, *others])
