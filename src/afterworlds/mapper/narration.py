"""Narration into typed updates (issue #211 M3, acceptance 16).

The Extractor reports places, rooms, doors, things, ledges and creatures by
the names the story uses (``models/spatial_narration.py``). This module turns
one place's reports into the mapper's typed updates against that place's
latest revision, at the precision the story gave: a room the story only
names is recorded coarse, with its doors, ledges and things held to it by
relations, and gets squares only when an action needs them. A thing named in
a room that already has squares gets a seeded place there, chosen as
refinement chooses (``refine.settle``), and committed geography never moves.

Everything here is deterministic: the same snapshot, seed and reports give
the same updates. A report the map can't take is dropped with a plain reason
and never fails the Turn.
"""

from __future__ import annotations

import contextlib
import hashlib
import re
import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

from afterworlds.mapper import heights
from afterworlds.mapper.models import (
    DOOR_KINDS,
    FEET_PER_SQUARE,
    AddArea,
    AddFeature,
    AddLevel,
    AddPit,
    Area,
    CoarsePlacement,
    Feature,
    Level,
    Pit,
    PlaceCoarse,
    PlaceToken,
    Relate,
    Relation,
    RemoveFeature,
    RemoveToken,
    SetCeiling,
    SetExtent,
    SetFeatureState,
    SetSun,
    SetZone,
    Snapshot,
    SpatialUpdate,
    Token,
    Zone,
    door_lines,
    door_sides,
    door_width_squares,
)
from afterworlds.mapper.refine import (
    RefinementFailed,
    _beside,
    area_seed,
    clear_aloft,
    settle,
)
from afterworlds.mapper.updates import (
    UpdateRefused,
    apply_all,
    raised_to,
)
from afterworlds.mapper.views import STORY_REF
from afterworlds.models.spatial_narration import (
    CreatureReport,
    DoorReport,
    EnterPlace,
    GoneReport,
    HeightReport,
    LedgeReport,
    PitReport,
    PlannedHeights,
    RoomReport,
    SpatialReport,
    StateReport,
    StopReport,
    SunReport,
    ThingReport,
    WallSide,
)

#: A room's squares when the story gives no size (5-foot squares).
ROOM_SIZES: dict[str, tuple[int, int]] = {
    "small": (6, 6),
    "medium": (10, 8),
    "large": (14, 12),
}
_SIDES: tuple[WallSide, ...] = ("north", "east", "south", "west")
_OPPOSITE: dict[WallSide, WallSide] = {
    "north": "south",
    "south": "north",
    "east": "west",
    "west": "east",
}
#: Things a creature can't walk through, and what each screens from sight.
_SOLID_THINGS = {"boulder": "partial", "pillar": "full", "statue": "partial"}
#: Reports apply in this order, so a door can name a room reported after it
#: and the party arrives in the room as the story described it.
_ORDER = (
    RoomReport,
    EnterPlace,
    LedgeReport,
    PitReport,
    DoorReport,
    ThingReport,
    CreatureReport,
    StateReport,
    HeightReport,
    SunReport,
    GoneReport,
)


def slug(name: str) -> str:
    """The id a name becomes: lower case, words joined by hyphens, without a
    leading article. ``"The Old Mill"`` is ``"old-mill"``."""
    # Letters and digits of any script: two names in Japanese or Greek stay
    # two things, not one called "place".
    folded = unicodedata.normalize("NFKC", name).casefold()
    words = re.sub(r"[\W_]+", " ", folded).split()
    if len(words) > 1 and words[0] in ("the", "a", "an"):
        words = words[1:]
    return "-".join(words) or "place"


def place_seed(story_key: str, place_key: str) -> int:
    """A place's map seed: fixed by the story and the place, so the same
    story and Turns give the same squares."""
    digest = hashlib.sha256(f"{story_key}:{place_key}".encode()).digest()
    return int.from_bytes(digest[:4], "big")


@dataclass(frozen=True)
class PartyMember:
    """The Sojourner's character as a map token: its ``ref`` names the
    character (``character:<sheet id>``)."""

    ref: str
    label: str


@dataclass
class Translation:
    """One place's updates, the snapshot they give, and the reports dropped
    with their reasons."""

    snapshot: Snapshot
    updates: list[SpatialUpdate] = field(default_factory=list)
    refused: list[str] = field(default_factory=list)
    #: The reports of ``refused`` that may hold once something moves.
    again: list[SpatialReport] = field(default_factory=list)


def translate(
    snap: Snapshot,
    reports: Sequence[SpatialReport],
    *,
    revision: int,
    seed: int,
    party: PartyMember | None = None,
    planned: Sequence[PlannedHeights] = (),
    judged: bool = False,
) -> Translation:
    """*reports* about one place as typed updates on *snap* (its revision
    *revision*, map seed *seed*). An ``enter`` report places *party* in the
    room it names when the party has no token here yet. Then the Planner's
    *planned* heights fill in what the story has not said of anything here by
    that name. In a story *judged* without rules, narration may raise and
    land the party too."""
    work = _Work(Translation(snapshot=snap), revision, seed, judged)
    work.plan_rooms(reports)
    gone = {slug(r.thing) for r in reports if isinstance(r, GoneReport)}
    order = _in_order(reports)
    dropped: dict[int, tuple[int, str]] = {}
    for i, report in enumerate(order):
        reason = _applied(work, report, reports, party)
        if reason is None:
            continue
        work.out.refused.append(reason)
        # What the same Turn says after it may make it fit: the creature that
        # stood in the way lands or leaves.
        if (
            not isinstance(report, GoneReport | EnterPlace)
            and _subject(report) not in gone
        ):
            dropped[i] = len(work.out.updates), reason
    again: set[int] = set()
    for i, (done, reason) in dropped.items():
        # What the Turn says later of the same thing still has the last word.
        later = [
            j
            for j, r in enumerate(order)
            if j > i
            and j not in dropped
            and _subject(r) is not None
            and _subject(r) == _subject(order[i])
        ]
        if len(work.out.updates) > done and (
            _applied(work, order[i], reports, party) is None
        ):
            work.out.refused.remove(reason)
            for j in later:
                refused = _applied(work, order[j], reports, party)
                if refused is not None:
                    work.out.refused.append(refused)
        else:
            again.update((i, *later))
    work.out.again = [order[i] for i in sorted(again)]
    unsettled = {_subject(r) for r in work.out.again}
    for plan in planned:
        if slug(plan.name) in unsettled:
            continue  # the story said, though the map couldn't take it
        try:
            work.planned(plan)
        except _Dropped as exc:
            work.out.refused.append(exc.reason)
    return work.out


def _subject(report: SpatialReport) -> str | None:
    """What *report* is about; ``None`` for one no later word changes."""
    if isinstance(report, HeightReport):
        return slug(report.who)
    if isinstance(report, StateReport):
        return slug(report.thing)
    if isinstance(report, GoneReport | EnterPlace | SunReport | StopReport):
        return None
    return slug(report.name)


def _applied(
    work: _Work,
    report: SpatialReport,
    reports: Sequence[SpatialReport],
    party: PartyMember | None,
) -> str | None:
    """Record *report*, one of a Turn's *reports*; why not, when the map
    can't take it."""
    try:
        if isinstance(report, EnterPlace):
            work.enter(report, party, reports)
        elif isinstance(report, RoomReport):
            work.room(report)
        elif isinstance(report, LedgeReport):
            work.ledge(report)
        elif isinstance(report, PitReport):
            work.pit(report)
        elif isinstance(report, DoorReport):
            work.door(report)
        elif isinstance(report, ThingReport):
            work.thing(report)
        elif isinstance(report, CreatureReport):
            work.creature(report)
        elif isinstance(report, StateReport):
            work.state(report)
        elif isinstance(report, HeightReport):
            work.height(report)
        elif isinstance(report, SunReport):
            work.sun(report)
        elif isinstance(report, GoneReport):
            work.gone(report)
        # A ``stop`` ends the Sojourner's drawn move (Branching Mode); it
        # names no new fact about the place, so it has nothing to record.
    except _Dropped as exc:
        return exc.reason
    return None


def _in_part(area: Area, square: tuple[int, int], part: str) -> bool:
    """Whether *square* lies in the *part* of *area*: the whole of it, or the
    north, south, east or west half (``floor`` of half its size, so an odd
    middle line belongs to neither half)."""
    c0, r0, w, h = area.bounds
    c, r = square
    if part == "north":
        return r < r0 + h // 2
    if part == "south":
        return r >= r0 + h - h // 2
    if part == "west":
        return c < c0 + w // 2
    if part == "east":
        return c >= c0 + w - w // 2
    return True


def _in_order(reports: Sequence[SpatialReport]) -> list[SpatialReport]:
    """*reports* in :data:`_ORDER`, keeping the story's order within a kind,
    except that a thing or creature told of beside another one reported in
    the same Turn comes after it, so the pair is recorded together. Where two
    name each other, one is recorded beside the other, which says the same."""
    ranked = [
        r
        for _, r in sorted(
            (
                (i, r)
                for i, r in enumerate(reports)
                if type(r) in _ORDER  # a drawn move's stop is not translated
            ),
            key=lambda pair: (_ORDER.index(type(pair[1])), pair[0]),
        )
    ]
    placed = [r for r in ranked if isinstance(r, ThingReport | CreatureReport)]
    named = {slug(r.name): r for r in placed}
    order: list[SpatialReport] = []
    seen: set[int] = set()

    def visit(r: ThingReport | CreatureReport, path: set[int]) -> None:
        if id(r) in seen or id(r) in path:
            return
        ref = r.beside if isinstance(r, ThingReport) else r.near
        first = named.get(slug(ref)) if ref else None
        if first is not None and first is not r:
            visit(first, path | {id(r)})
        seen.add(id(r))
        order.append(r)

    for r in placed:
        visit(r, set())
    before = [r for r in ranked if _ORDER.index(type(r)) < _ORDER.index(ThingReport)]
    after = [r for r in ranked if _ORDER.index(type(r)) > _ORDER.index(CreatureReport)]
    return [*before, *order, *after]


class _Dropped(Exception):  # noqa: N818 — a signal, not an error
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class _Work:
    def __init__(
        self, out: Translation, revision: int, seed: int, judged: bool
    ) -> None:
        self.out = out
        self.judged = judged
        self.revision = revision
        self.seed = seed
        #: This Turn's room reports, by the id their name becomes.
        self.rooms: dict[str, RoomReport] = {}
        #: For each room, the rooms a door this Turn joins it to: the other
        #: room's name, the side of it this room lies on (``None`` when the
        #: story named no wall) and the door's name.
        self.joins: dict[str, list[tuple[str, WallSide | None, str]]] = {}
        self._placing: set[str] = set()

    def plan_rooms(self, reports: Sequence[SpatialReport]) -> None:
        """Note this Turn's rooms and the doors joining them, so two rooms
        the story joined by a door are laid out against that door's wall
        even when neither report says where the room lies."""
        for r in reports:
            if isinstance(r, RoomReport):
                self.rooms.setdefault(slug(r.name), r)
            elif isinstance(r, DoorReport) and r.leads_to:
                here, there = slug(r.room), slug(r.leads_to)
                if here == there:
                    continue
                self.joins.setdefault(there, []).append((r.room, r.wall, r.name))
                back = _OPPOSITE[r.wall] if r.wall is not None else None
                self.joins.setdefault(here, []).append((r.leads_to, back, r.name))

    @property
    def snap(self) -> Snapshot:
        return self.out.snapshot

    # -- applying --------------------------------------------------------------

    def _take(self, updates: Iterable[SpatialUpdate], what: str) -> None:
        """Apply *updates* together or drop them all, naming *what*."""
        batch = list(updates)
        try:
            after = apply_all(
                self.snap, batch, current_revision=self.revision, seed=self.seed
            )
        except (UpdateRefused, RefinementFailed) as exc:
            raise _Dropped(f"{what}: {exc}") from exc
        self.out.snapshot = after
        self.out.updates.extend(batch)

    # -- names -------------------------------------------------------------------

    def find(self, name: str) -> str | None:
        """The id of the thing *name* means: its id or its label, ignoring
        case and a leading article."""
        if not name:
            return None
        key = slug(name)
        snap = self.snap
        labelled: list[tuple[str, str]] = [
            *((a.area_id, a.label) for a in snap.areas),
            *((f.feature_id, f.label) for f in snap.features),
            *((lv.level_id, lv.label) for lv in snap.levels),
            *((p.pit_id, p.label) for p in snap.pits),
            *((t.token_id, t.label) for t in snap.tokens),
        ]
        for thing_id, label in labelled:
            if thing_id == key or (label and slug(label) == key):
                return thing_id
        return None

    def near_in(self, room: Area, name: str) -> str | None:
        """What a thing in *room* can stand beside when the story says it is
        near *name*. Near another room means near the door into it, when
        the story named one; otherwise only the words are kept, since no
        square in *room* is beside a whole other room."""
        found = self.find(name)
        if found is None or self.snap.area(found) is None:
            return found
        for rel in self.snap.coarse.relations:
            ends = {rel.subject, rel.object}
            if (
                rel.relation == "joined_by"
                and rel.via
                and ends == {room.area_id, found}
            ):
                return rel.via
        return None

    def area_of(self, name: str) -> Area | None:
        thing = self.find(name)
        return self.snap.area(thing) if thing is not None else None

    def fresh_id(self, name: str) -> str:
        base = slug(name)
        taken = _ids(self.snap)
        if base not in taken:
            return base
        n = 2
        while f"{base}-{n}" in taken:
            n += 1
        return f"{base}-{n}"

    def zone_of(self, area: Area) -> str:
        zone = next(
            (z.zone_id for z in self.snap.coarse.zones if z.area_id == area.area_id),
            None,
        )
        return zone if zone is not None else f"{area.area_id}-floor"

    def seeded_side(self, thing_id: str) -> WallSide:
        """A wall for a thing the story put in no particular wall: seeded
        fill of what nothing specified."""
        return _SIDES[area_seed(self.seed, thing_id) % len(_SIDES)]

    # -- reports -------------------------------------------------------------

    def ensure_room(
        self, name: str, *, beside: str = "", side: WallSide | None = None
    ) -> Area:
        """The room *name* means, recorded coarse at a medium size when the
        story hasn't described it yet."""
        found = self.area_of(name)
        if found is not None:
            return found
        self.room(RoomReport(name=name, beside=beside, side=side))
        found = self.area_of(name)
        assert found is not None  # noqa: S101 — just recorded
        return found

    def enter(
        self,
        r: EnterPlace,
        party: PartyMember | None,
        reports: Sequence[SpatialReport],
    ) -> None:
        if party is not None and self.snap.token_by_ref(party.ref) is not None:
            return  # back where it already is
        first_room = next((x.name for x in reports if isinstance(x, RoomReport)), "")
        named = r.room or first_room
        if party is None:
            # No character to place: the room the party stands in still
            # exists in the story.
            if named:
                self.ensure_room(named)
            return
        room = self.ensure_room(named or r.place)
        token_id = self.fresh_id(party.label or "party")
        token = Token(
            token_id=token_id,
            glyph=_glyph(party.label or "@", upper=True),
            ref=party.ref,
            side="party",
            label=party.label,
        )
        self.place(token, room, near="", what=f"{party.label or 'the party'}")

    def room(self, r: RoomReport) -> None:
        known = self.area_of(r.name)
        if known is not None:
            self.ceiling(known, r)
            # Already recorded: a room is never reshaped, but a neighbour the
            # story names now is kept where the two already meet.
            other = self.area_of(r.beside) if r.beside else None
            # The side of the neighbour this room lies on, as when laid out.
            side = _facing(other, known) if other is not None else None
            if (
                other is not None
                and side is not None
                and (r.side is None or r.side == side)
                and not any(
                    rel.relation == "adjacent"
                    and {rel.subject, rel.object} == {known.area_id, other.area_id}
                    for rel in self.snap.coarse.relations
                )
            ):
                self._take(
                    [
                        Relate(
                            base_revision=self.revision,
                            relation=Relation(
                                subject=known.area_id,
                                relation="adjacent",
                                object=other.area_id,
                                side=side,
                            ),
                        )
                    ],
                    r.name,
                )
            return
        key = slug(r.name)
        if r.beside:
            # Beside a room this Turn also reports: that room first, so the
            # side the story gave is kept.
            pending = self.rooms.get(slug(r.beside))
            if (
                pending is not None
                and slug(r.beside) not in self._placing
                and self.area_of(r.beside) is None
            ):
                self._placing.add(key)
                try:
                    self.room(pending)
                finally:
                    self._placing.discard(key)
            self._add_room(r)
            return
        if key not in self.joins or key in self._placing:
            self._add_room(r)
            return
        # A door this Turn joins it to another room: lay it out against that
        # door's wall, the other room first if it is reported too.
        self._placing.add(key)
        try:
            for other_name, side, door_name in self.joins[key]:
                if slug(other_name) in self._placing:
                    continue
                pending = self.rooms.get(slug(other_name))
                if self.area_of(other_name) is None and pending is not None:
                    self.room(pending)
                if self.area_of(other_name) is None:
                    continue
                drawn, across = self.door_wall(door_name, other_name)
                hinted = r.model_copy(
                    update={
                        "beside": other_name,
                        "side": drawn or side or self.seeded_side(slug(door_name)),
                    }
                )
                try:
                    self._add_room(hinted, across=across)
                    return
                except _Dropped:
                    continue  # no room on that side: laid out apart instead
            self._add_room(r)
        finally:
            self._placing.discard(key)

    def door_wall(
        self, door_name: str, room_name: str
    ) -> tuple[WallSide | None, int | None]:
        """The wall of *room_name* a door recorded before stands in, and the
        middle of its lines along it once it is drawn."""
        door_id, room = self.find(door_name), self.area_of(room_name)
        door = self.snap.feature(door_id) if door_id is not None else None
        if door is None or room is None:
            return None, None
        wall = next(
            (
                rel.side
                for rel in self.snap.coarse.relations
                if rel.relation == "in_wall"
                and rel.subject == door_id
                and rel.object == room.area_id
            ),
            None,
        )
        return wall, _across(door) if wall is not None else None

    def _add_room(self, r: RoomReport, *, across: int | None = None) -> None:
        width, height = ROOM_SIZES[r.size or "medium"]
        if r.width_ft is not None:
            width = max(2, min(40, r.width_ft // 5))
        if r.length_ft is not None:
            height = max(2, min(40, r.length_ft // 5))
        beside = self.area_of(r.beside) if r.beside else None
        if beside is not None and r.side is None:
            # Beside it, on a side the story didn't give: the seeded side
            # first, then the others, so the neighbour is kept.
            first = _SIDES.index(self.seeded_side(slug(r.name)))
            for turn in range(len(_SIDES)):
                side_now = _SIDES[(first + turn) % len(_SIDES)]
                try:
                    self._add_room(r.model_copy(update={"side": side_now}))
                    return
                except _Dropped:
                    continue
            beside = None  # no side has room: laid out apart instead
        side = r.side if beside is not None else None
        area_id = self.fresh_id(r.name)
        updates: list[SpatialUpdate] = [
            AddArea(
                base_revision=self.revision,
                area_id=area_id,
                label=r.name,
                setting="natural" if r.natural else "worked",
                indoors=not r.outdoors,
                description=r.description,
                width=width,
                height=height,
                beside=beside.area_id if beside is not None and side else None,
                side=side,
                across=across if beside is not None and side else None,
                ceiling_ft=r.ceiling_ft,
                open_above=r.open_above and r.ceiling_ft is None,
            ),
            SetZone(
                base_revision=self.revision,
                zone=Zone(zone_id=f"{area_id}-floor", label=r.name, area_id=area_id),
            ),
        ]
        if beside is not None and side is not None:
            updates.append(
                Relate(
                    base_revision=self.revision,
                    relation=Relation(
                        subject=area_id,
                        relation="adjacent",
                        object=beside.area_id,
                        side=side,
                    ),
                )
            )
        self._take(updates, r.name)

    # -- heights -----------------------------------------------------------------

    def ceiling(self, area: Area, r: RoomReport | PlannedHeights) -> None:
        """The ceiling the story gives a room it told of before."""
        if r.ceiling_ft is None and not r.open_above:
            return
        open_above = r.open_above and r.ceiling_ft is None
        if (area.ceiling_ft, area.open_above) == (r.ceiling_ft, open_above):
            return
        self._take(
            [
                SetCeiling(
                    base_revision=self.revision,
                    area_id=area.area_id,
                    ceiling_ft=r.ceiling_ft,
                    open_above=open_above,
                )
            ],
            r.name,
        )

    def sizes(self, thing_id: str, what: str, **told: int | None) -> None:
        """The sizes the story gives a thing it told of before, where they
        differ from what the map holds. One end told past where the map has
        the other takes the other with it: the thing is as thick as it was, or
        where that was never known, the other end no longer is."""
        thing = self.snap.feature(thing_id)
        level = self.snap.level(thing_id)
        if level is not None:
            held: dict[str, object] = {"bottom_ft": level.underside_ft}
        elif thing is not None:
            held = {k: getattr(thing, k) for k in told}
            low, high = thing.bottom_ft, thing.top_ft
            if low is not None and isinstance(high, int):
                bottom, top = told.get("bottom_ft"), told.get("top_ft")
                if bottom is not None and top is None and bottom >= high:
                    told["top_ft"] = bottom + high - low
                elif top is not None and bottom is None and 1 <= top <= low:
                    told["bottom_ft"] = max(1, top - (high - low))
        else:
            return
        new = {k: v for k, v in told.items() if v is not None and v != held.get(k)}
        if new:
            self._take(
                [
                    SetExtent(
                        base_revision=self.revision,
                        thing_id=thing_id,
                        **new,  # type: ignore[arg-type]
                    )
                ],
                what,
            )

    def height(self, r: HeightReport) -> None:
        """A creature is now so far above the surface below it, or down."""
        found = self.find(r.who)
        token = self.snap.token(found) if found is not None else None
        if token is None:
            raise _Dropped(f"{r.who}: no creature by that name here")
        ours = token.ref.startswith(STORY_REF) or (
            self.judged and token.side == "party"
        )
        if not ours:
            raise _Dropped(f"{r.who}: moves by the rules, not by narration")
        self.raise_to(token, r.height_ft, r.who)

    def raise_to(self, token: Token, up_ft: int, what: str) -> None:
        if token.square is not None:
            update = raised_to(self.snap, token, up_ft, base_revision=self.revision)
            if update is not None:
                self._take([update], what)
            return
        coarse = self.snap.coarse
        placement = next(
            (p for p in coarse.placements if p.token_id == token.token_id), None
        )
        if placement is None or (placement.height_ft or 0) == up_ft:
            return
        # Placed again only to change how high it is: what it is beside stays.
        kept = [r for r in coarse.relations if token.token_id in (r.subject, r.object)]
        self._take(
            [
                RemoveToken(base_revision=self.revision, token_id=token.token_id),
                PlaceCoarse(
                    base_revision=self.revision,
                    token=token,
                    placement=placement.model_copy(update={"height_ft": up_ft or None}),
                ),
                *(Relate(base_revision=self.revision, relation=rel) for rel in kept),
            ],
            what,
        )

    def up_ft(self, token: Token) -> int:
        """How far above the surface *token* is, wherever it is placed."""
        if token.square is None:
            return next(
                (
                    p.height_ft or 0
                    for p in self.snap.coarse.placements
                    if p.token_id == token.token_id
                ),
                0,
            )
        z, under = (
            heights.z_of(self.snap, token),
            heights.surface_under(heights.as_told(self.snap), token),
        )
        return (z or 0) - (under or 0)

    def planned(self, plan: PlannedHeights) -> None:
        """The Planner's heights for a thing by that name, where the story
        hasn't settled them; a name nothing here has is no matter."""
        found = self.find(plan.name)
        if found is None:
            return
        area = self.snap.area(found)
        if area is not None:
            if area.indoors and area.ceiling_ft is None and not area.open_above:
                self.ceiling(area, plan)
            return
        level, thing = self.snap.level(found), self.snap.feature(found)
        if level is not None and level.underside_ft is None:
            self.sizes(found, plan.name, bottom_ft=plan.underside_ft)
        elif thing is not None and thing.kind in DOOR_KINDS:
            self.sizes(
                found,
                plan.name,
                width_ft=plan.width_ft if thing.width_ft is None else None,
                height_ft=plan.height_ft if thing.height_ft is None else None,
            )
        elif thing is not None:
            low = plan.underside_ft if thing.bottom_ft is None else thing.bottom_ft
            high = plan.top_ft if thing.top_ft is None else thing.top_ft
            if low is not None and isinstance(high, int) and high <= low:
                raise _Dropped(f"{plan.name}: the planned height doesn't fit it")
            self.sizes(
                found,
                plan.name,
                bottom_ft=plan.underside_ft if thing.bottom_ft is None else None,
                top_ft=plan.top_ft if thing.top_ft is None else None,
            )

    def ledge(self, r: LedgeReport) -> None:
        known = self.find(r.name)
        if known is not None:
            if self.snap.level(known) is not None:
                self.sizes(known, r.name, bottom_ft=r.underside_ft)
            return
        room = self.ensure_room(r.room)
        level = Level(
            level_id=self.fresh_id(r.name),
            height_ft=r.height_ft,
            kind=r.shape,
            label=r.name,
            area_id=room.area_id,
            along=r.wall,
            # An underside above its own top is no height at all.
            underside_ft=(
                r.underside_ft
                if r.underside_ft is not None and r.underside_ft < r.height_ft
                else None
            ),
        )
        if room.level == "gridded":
            level = self.settled_level(level, room)
        self._take([AddLevel(base_revision=self.revision, level=level)], r.name)

    def pit(self, r: PitReport) -> None:
        if self.find(r.name) is not None:
            return
        room = self.ensure_room(r.room)
        pit = Pit(
            pit_id=self.fresh_id(r.name),
            depth_ft=r.depth_ft,
            label=r.name,
            area_id=room.area_id,
            width_ft=r.width_ft,
        )
        if room.level == "gridded":
            probe = self.snap.model_copy(update={"pits": (*self.snap.pits, pit)})
            pit = next(
                p
                for p in self.settled(probe, room, pit.pit_id).pits
                if p.pit_id == pit.pit_id
            )
        self._take([AddPit(base_revision=self.revision, pit=pit)], r.name)

    def door(self, r: DoorReport) -> None:
        existing = self.find(r.name)
        if existing is not None:
            if self.snap.feature(existing) is not None:
                if r.leads_to:
                    self.door_leads(existing, r)
                if r.state is not None:
                    self.state(StateReport(thing=r.name, state=r.state))
                self.sizes(existing, r.name, height_ft=r.height_ft)
                self.widened(existing, r)
            return
        room = self.ensure_room(r.room)
        door_id = self.fresh_id(r.name)
        other = self.area_of(r.leads_to) if r.leads_to else None
        wall: WallSide | None = r.wall
        if wall is None and other is not None:
            wall = _facing(room, other)
        if wall is None:
            wall = self.seeded_side(door_id)
        if r.leads_to and other is None:
            other = self.ensure_room(r.leads_to, beside=r.room, side=wall)
        feature = Feature(
            feature_id=door_id,
            kind="secret_door" if r.secret else "door",
            label=r.name,
            state=r.state or "closed",
            width_ft=r.width_ft,
            height_ft=r.height_ft,
        )
        relations = [
            Relation(
                subject=door_id, relation="in_wall", object=room.area_id, side=wall
            )
        ]
        if other is not None and _facing(room, other) == wall:
            # Joined only where the two rooms meet at that wall; a door to a
            # room that lies elsewhere keeps just its wall.
            relations.append(
                Relation(
                    subject=room.area_id,
                    relation="joined_by",
                    object=other.area_id,
                    via=door_id,
                )
            )
        self.add_feature(feature, room, relations, r.name)

    def widened(self, door_id: str, r: DoorReport) -> None:
        """A door told of before made as wide as the story says, or as much of
        that as its wall holds, as when it is first drawn."""
        door = self.snap.feature(door_id)
        if r.width_ft is None or door is None:
            return
        width = r.width_ft
        while True:
            try:
                self.sizes(door_id, r.name, width_ft=width)
                return
            except _Dropped:
                fewer = door_width_squares(width) - 1
                if fewer < door_width_squares(door.width_ft):
                    raise
                width = fewer * FEET_PER_SQUARE

    def thing(self, r: ThingReport) -> None:
        found = self.find(r.name)
        if found is not None and self.snap.level(found) is not None:
            self.sizes(found, r.name, bottom_ft=r.underside_ft)
            return
        if found is not None:
            self.thing_moved(found, r)
            if r.what not in DOOR_KINDS:
                self.sizes(found, r.name, bottom_ft=r.underside_ft, top_ft=r.top_ft)
            return
        room = self.ensure_room(r.room)
        thing_id = self.fresh_id(r.name)
        sight = _SOLID_THINGS.get(r.what)
        bottom, top = r.underside_ft, r.top_ft
        if bottom is not None and top is not None and top <= bottom:
            bottom = top = None  # no height at all
        feature = Feature(
            feature_id=thing_id,
            kind=r.what,
            label=r.name,
            # Something overhead is in a flier's way; no one walks into it.
            blocks_step=sight is not None or bottom is not None or r.what == "beam",
            blocks_sight=sight or "none",  # type: ignore[arg-type]
            emits_light=r.what == "light_source",
            bottom_ft=bottom,
            top_ft=top,
        )
        relations = [Relation(subject=thing_id, relation="inside", object=room.area_id)]
        near = self.near_in(room, r.beside) if r.beside else None
        if near is not None:
            relations.append(Relation(subject=thing_id, relation="beside", object=near))
        self.add_feature(feature, room, relations, r.name)

    def door_leads(self, door_id: str, r: DoorReport) -> None:
        """A door told of before, now with the room beyond it: the far room
        is recorded against the door's wall, where it is still free, and
        the two rooms are joined through the door. The door stays where it
        is."""
        rels = self.snap.coarse.relations
        if any(rel.relation == "joined_by" and rel.via == door_id for rel in rels):
            return  # already leads somewhere: a door is never moved
        wall = next(
            (
                rel
                for rel in rels
                if rel.relation == "in_wall" and rel.subject == door_id and rel.side
            ),
            None,
        )
        if wall is None:
            return
        room = self.snap.area(wall.object)
        if room is None:
            return
        door = self.snap.feature(door_id)
        edge = door.edge if door is not None else None
        other = self.area_of(r.leads_to)
        if other is None:
            # Against the door's wall; across its lines where it is drawn.
            across = _across(door) if door is not None else None
            report = RoomReport(name=r.leads_to, beside=room.label, side=wall.side)
            # Where that has no room, recorded as any room told of.
            with contextlib.suppress(_Dropped):
                self._add_room(report, across=across)
            other = self.ensure_room(r.leads_to, beside=room.label, side=wall.side)
        if other.area_id == room.area_id or _facing(room, other) != wall.side:
            return  # the far room lies elsewhere: the door keeps just its wall
        opens = door is None or any(
            (room.contains(a) and other.contains(b))
            or (room.contains(b) and other.contains(a))
            for a, b in door_sides(door)
        )
        if edge is not None and not opens:
            return  # none of its lines opens into the far room
        self._take(
            [
                Relate(
                    base_revision=self.revision,
                    relation=Relation(
                        subject=room.area_id,
                        relation="joined_by",
                        object=other.area_id,
                        via=door_id,
                    ),
                )
            ],
            r.name,
        )

    def thing_moved(self, thing_id: str, r: ThingReport) -> None:
        """A thing the story already placed, told of again: where the story
        now puts it, when that differs from where the map has it. A door or
        anything set in a wall stays where it is."""
        f = self.snap.feature(thing_id)
        if f is None or f.edge is not None or f.kind in DOOR_KINDS:
            return  # the name is a room's, a door's or a creature's
        if self.thing_is_at(f, r):
            return
        room = self.ensure_room(r.room)
        relations = [Relation(subject=thing_id, relation="inside", object=room.area_id)]
        near = self.near_in(room, r.beside) if r.beside else None
        if near is not None and near != thing_id:
            relations.append(Relation(subject=thing_id, relation="beside", object=near))
        before, done = self.out.snapshot, len(self.out.updates)
        try:
            self._take(
                [RemoveFeature(base_revision=self.revision, feature_id=thing_id)],
                r.name,
            )
            self.add_feature(
                f.model_copy(update={"squares": ()}), room, relations, r.name
            )
        except _Dropped:
            # Kept where it was: the move and its removal go together.
            self.out.snapshot = before
            del self.out.updates[done:]
            raise

    def thing_is_at(self, f: Feature, r: ThingReport) -> bool:
        """Whether the map already has *f* where *r* puts it: in its room,
        and beside what the report names, if anything."""
        room = self.area_of(r.room)
        if room is None:
            return False
        near = self.near_in(room, r.beside) if r.beside else None
        if f.squares:
            if not all(room.contains(sq) for sq in f.squares):
                return False
            return near is None or any(_beside(self.snap, sq, near) for sq in f.squares)
        rels = self.snap.coarse.relations
        inside = any(
            rel.relation == "inside"
            and rel.subject == f.feature_id
            and rel.object == room.area_id
            for rel in rels
        )
        return inside and (
            near is None
            or any(
                rel.relation == "beside"
                and rel.subject == f.feature_id
                and rel.object == near
                for rel in rels
            )
        )

    def creature(self, r: CreatureReport) -> None:
        found = self.find(r.name)
        if found is not None:
            self.moved(found, r)
            return
        room = self.ensure_room(r.room)
        token_id = self.fresh_id(r.name)
        token = Token(
            token_id=token_id,
            glyph=_glyph(r.name, upper=r.hostile),
            ref=f"{STORY_REF}{token_id}",
            side="hostile" if r.hostile else "neutral",
            label=r.name,
        )
        self.place(token, room, near=r.near, what=r.name, up_ft=r.height_ft or 0)

    def moved(self, token_id: str, r: CreatureReport) -> None:
        """A creature the story already placed, told of again: where the
        story now puts it, when that differs from where the map has it. Only
        a creature the story itself placed moves this way; the party's and
        the game's own creatures move by the rules."""
        token = self.snap.token(token_id)
        if token is None:
            return  # the name is a room's or a thing's: not this creature
        if not token.ref.startswith(STORY_REF):
            if self.is_at(token, r):
                if self.judged and token.side == "party" and r.height_ft is not None:
                    self.raise_to(token, r.height_ft, r.name)
                return
            raise _Dropped(f"{r.name}: moves by the rules, not by narration")
        if self.is_at(token, r):
            if r.height_ft is not None:
                self.raise_to(token, r.height_ft, r.name)
            return
        up = r.height_ft if r.height_ft is not None else self.up_ft(token)
        room = self.ensure_room(r.room)
        before, done = self.out.snapshot, len(self.out.updates)
        try:
            self._take(
                [RemoveToken(base_revision=self.revision, token_id=token_id)], r.name
            )
            self.place(
                token.model_copy(update={"square": None, "z_ft": None}),
                room,
                near=r.near,
                what=r.name,
                up_ft=up,
            )
        except _Dropped:
            # Kept where it was: the move and its removal go together.
            self.out.snapshot = before
            del self.out.updates[done:]
            raise

    def is_at(self, token: Token, r: CreatureReport) -> bool:
        """Whether the map already has *token* where *r* puts it: in its
        room, and beside what it is near when the report names something."""
        room = self.area_of(r.room)
        if room is None:
            return False
        near = self.near_in(room, r.near) if r.near else None
        if token.square is not None:
            if not room.contains(token.square):
                return False
            return near is None or _beside(self.snap, token.square, near)
        coarse = self.snap.coarse
        zones = {z.zone_id: z.area_id for z in coarse.zones}
        placement = next(
            (p for p in coarse.placements if p.token_id == token.token_id), None
        )
        if placement is None or zones.get(placement.zone_id) != room.area_id:
            return False
        return (
            near is None
            or placement.at == near
            or any(
                rel.relation == "beside"
                and rel.subject == token.token_id
                and rel.object == near
                for rel in coarse.relations
            )
        )

    def state(self, r: StateReport) -> None:
        thing = self.find(r.thing)
        if thing is None or self.snap.feature(thing) is None:
            raise _Dropped(f"{r.thing}: no door or thing by that name here")
        self._take(
            [
                SetFeatureState(
                    base_revision=self.revision, feature_id=thing, state=r.state
                )
            ],
            r.thing,
        )

    def sun(self, r: SunReport) -> None:
        """Sun or shade over the room, or the half of it the story names. A
        half of an odd-sized room leaves the middle line unmarked rather than
        claim more than the prose said."""
        area = self.area_of(r.room)
        if area is None:
            raise _Dropped(f"{r.room}: no room or space by that name here")
        squares = [s for s in area.squares() if _in_part(area, s, r.part)]
        if not squares:
            raise _Dropped(f"{r.room}: too small to have a {r.part} half")
        self._take(
            [
                SetSun(
                    base_revision=self.revision,
                    squares=tuple(squares),
                    exposure=r.exposure,
                )
            ],
            r.room,
        )

    def gone(self, r: GoneReport) -> None:
        thing = self.find(r.thing)
        if thing is None:
            raise _Dropped(f"{r.thing}: nothing by that name here")
        token = self.snap.token(thing)
        if token is not None:
            if token.side == "party":
                raise _Dropped(f"{r.thing}: the party's own token stays")
            self._take(
                [RemoveToken(base_revision=self.revision, token_id=thing)], r.thing
            )
            return
        if self.snap.feature(thing) is None:
            raise _Dropped(f"{r.thing}: only a thing or creature can go")
        self._take(
            [RemoveFeature(base_revision=self.revision, feature_id=thing)], r.thing
        )

    # -- placing -------------------------------------------------------------

    def add_feature(
        self, feature: Feature, room: Area, relations: list[Relation], what: str
    ) -> None:
        """Add *feature* with its *relations*: coarse in a coarse room; in a
        room with squares, at the place refinement would give it."""
        if room.level == "gridded":
            probe = self.snap.model_copy(
                update={
                    "features": (*self.snap.features, feature),
                    "coarse": self.snap.coarse.model_copy(
                        update={"relations": (*self.snap.coarse.relations, *relations)}
                    ),
                }
            )
            placed = self.settled(probe, room, feature.feature_id).feature(
                feature.feature_id
            )
            assert placed is not None  # noqa: S101 — kept by settle
            if not placed.squares and placed.edge is None:
                raise _Dropped(f"{what}: no room for it in {room.label}")
            feature = placed
        self._take(
            [
                AddFeature(base_revision=self.revision, feature=feature),
                *(
                    Relate(base_revision=self.revision, relation=rel)
                    for rel in relations
                ),
            ],
            what,
        )

    def place(
        self, token: Token, room: Area, *, near: str, what: str, up_ft: int = 0
    ) -> None:
        """Place *token* in *room*: coarsely while the room is coarse; on a
        free square, beside *near* where it can, once the room has squares;
        and *up_ft* above it, where there is the space, or above the nearest
        square where there is."""
        near_id = self.near_in(room, near) if near else None
        if room.level == "coarse":
            updates: list[SpatialUpdate] = []
            if not any(z.area_id == room.area_id for z in self.snap.coarse.zones):
                updates.append(
                    SetZone(
                        base_revision=self.revision,
                        zone=Zone(
                            zone_id=self.zone_of(room),
                            label=room.label,
                            area_id=room.area_id,
                        ),
                    )
                )
            updates.append(
                PlaceCoarse(
                    base_revision=self.revision,
                    token=token,
                    placement=CoarsePlacement(
                        token_id=token.token_id,
                        zone_id=self.zone_of(room),
                        text=near,
                        height_ft=up_ft or None,
                    ),
                )
            )
            if near_id is not None:
                updates.append(
                    Relate(
                        base_revision=self.revision,
                        relation=Relation(
                            subject=token.token_id, relation="beside", object=near_id
                        ),
                    )
                )
            self._take(updates, what)
            return
        # A stand-in thing finds the square refinement would choose.
        probe_id = f"{token.token_id}~"
        stand_in = Feature(feature_id=probe_id, kind="other")
        rels = [Relation(subject=probe_id, relation="inside", object=room.area_id)]
        if near_id is not None:
            rels.append(Relation(subject=probe_id, relation="beside", object=near_id))
        probe = self.snap.model_copy(
            update={
                "features": (*self.snap.features, stand_in),
                "coarse": self.snap.coarse.model_copy(
                    update={"relations": (*self.snap.coarse.relations, *rels)}
                ),
            }
        )
        try:
            spot = self.settled(probe, room, token.token_id).feature(probe_id)
            square = spot.squares[0] if spot is not None else room.bounds[:2]
        except _Dropped:
            # Every square on the ground is taken: above one of them, or on
            # what is raised there.
            square = room.bounds[:2]
        given = token.model_copy(update={"square": square})
        placed = clear_aloft(self.snap, room, given, up_ft, near_id)
        if placed is None and up_ft:
            self.out.refused.append(f"{what}: no space {up_ft} ft up in {room.label}")
            placed = clear_aloft(self.snap, room, given, 0, near_id)
        if placed is None:
            raise _Dropped(f"{what}: no free square in {room.label}")
        self._take([PlaceToken(base_revision=self.revision, token=placed)], what)

    def settled(self, probe: Snapshot, room: Area, thing_id: str) -> Snapshot:
        try:
            return settle(
                probe, room.area_id, area_seed(self.seed, f"{room.area_id}/{thing_id}")
            )
        except RefinementFailed as exc:
            raise _Dropped(f"{thing_id}: {exc.reason}") from exc

    def settled_level(self, level: Level, room: Area) -> Level:
        probe = self.snap.model_copy(update={"levels": (*self.snap.levels, level)})
        placed = next(
            lv
            for lv in self.settled(probe, room, level.level_id).levels
            if lv.level_id == level.level_id
        )
        return placed


def _ids(snap: Snapshot) -> set[str]:
    return (
        {f.feature_id for f in snap.features}
        | {p.pit_id for p in snap.pits}
        | {t.token_id for t in snap.tokens}
        | {z.zone_id for z in snap.coarse.zones}
        | {a.area_id for a in snap.areas}
        | {lv.level_id for lv in snap.levels}
    )


def _glyph(name: str, *, upper: bool) -> str:
    letter = next((ch for ch in name if ch.isalpha()), "x")
    return letter.upper() if upper else letter.lower()


def _across(door: Feature) -> int | None:
    """Where along its wall the middle of a drawn *door* is."""
    lines = door_lines(door)
    if not lines:
        return None
    mid = lines[len(lines) // 2]
    return mid.col if mid.orient == "h" else mid.row


def _facing(room: Area, other: Area) -> WallSide | None:
    """The wall of *room* that *other* lies against, if they touch."""
    c0, r0, w, h = room.bounds
    oc, orow, ow, oh = other.bounds
    overlaps_cols = oc < c0 + w and c0 < oc + ow
    overlaps_rows = orow < r0 + h and r0 < orow + oh
    if overlaps_cols and orow + oh == r0:
        return "north"
    if overlaps_cols and orow == r0 + h:
        return "south"
    if overlaps_rows and oc + ow == c0:
        return "west"
    if overlaps_rows and oc == c0 + w:
        return "east"
    return None


__all__ = [
    "ROOM_SIZES",
    "PartyMember",
    "Translation",
    "place_seed",
    "slug",
    "translate",
]
