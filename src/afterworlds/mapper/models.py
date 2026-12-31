"""The spatial record: one place's map as immutable revisions (issue #211).

The mapper is RPG-agnostic. It stores space at story precision and holds no
game rule: no range band, no climb check, no movement cost. Sojourn's
adjudication reads these facts and decides what they mean.

Coordinates are zero-based ``(col, row)`` integers, column A row 1 being
``(0, 0)``; :mod:`afterworlds.mapper.coords` converts to and from ``A1``.

Squares are one character each (``terrain``):

====  =================================  ===========  ===========
char  square                             blocks step  blocks sight
====  =================================  ===========  ===========
``.``  floor or open ground              no           no
``,``  rough ground                      no           no
``~``  shallow water                     no           no
``=``  deep water                        no           no
``_``  pit or chasm                      no (a fall)  no
``#``  solid                             yes          yes
space  outside the map, or coarse        yes          yes
====  =================================  ===========  ===========

A coarse area reserves its bounds with spaces until ``refine_area`` fills
them: unspecified space, never terrain.

Walls sit on grid lines. ``hwalls`` holds ``height + 1`` strings of
``width`` characters: ``hwalls[r][c] == "-"`` is a wall on the line above
square ``(c, r)`` (``r == height`` is the bottom edge). ``vwalls`` holds
``height`` strings of ``width + 1`` characters: ``vwalls[r][c] == "|"`` is a
wall on the line left of square ``(c, r)``.

Heights are exact, absolute feet above the map's datum: the floor is 0, a
raised level's top ``+height_ft``, a pit's floor ``-depth_ft``. A height the
story never gave is left out (``None``) and reported as unknown, never
guessed; :mod:`afterworlds.mapper.heights` reads them. Each height field is
left out of the record while unset, so a map without any keeps its exact
content and hash.
"""

from __future__ import annotations

from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

#: The largest map, either way up (data model: "At most 40 by 60 squares").
MAX_SHORT_SIDE = 40
MAX_LONG_SIDE = 60
FEET_PER_SQUARE = 5

TERRAIN_CHARS = frozenset(".,~=_# ")
SunMark = Literal["sunlit", "shade"]
#: One character a square in :attr:`Snapshot.sun`.
SUN_CHARS: dict[str, str] = {"sunlit": "s", "shade": "h"}
SUN_MARKS: dict[str, SunMark] = {"s": "sunlit", "h": "shade"}
SIZES = ("tiny", "small", "medium", "large", "huge", "gargantuan")
Size = Literal["tiny", "small", "medium", "large", "huge", "gargantuan"]

Square = tuple[int, int]
#: The height of something's top: feet, or all the way up.
Top = int | Literal["full"]


def _unset(value: object) -> bool:
    """A height field nothing has set: left out of the record."""
    return value is None


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Edge(_Frozen):
    """A grid line between two squares.

    ``h``: the line above square ``(col, row)``; ``v``: the line left of it.
    """

    orient: Literal["h", "v"]
    col: int = Field(ge=0)
    row: int = Field(ge=0)

    def sides(self) -> tuple[Square, Square]:
        """The two squares the line separates (one may be off the map)."""
        if self.orient == "h":
            return (self.col, self.row - 1), (self.col, self.row)
        return (self.col - 1, self.row), (self.col, self.row)

    def along(self, steps: int) -> Edge:
        """The grid line *steps* further along the same line (east, south)."""
        if self.orient == "h":
            return Edge(orient="h", col=self.col + steps, row=self.row)
        return Edge(orient="v", col=self.col, row=self.row + steps)


FeatureKind = Literal[
    "door",
    "secret_door",
    "portcullis",
    "bush",
    "boulder",
    "pillar",
    "table",
    "chest",
    "statue",
    "stairs",
    "trap",
    "light_source",
    "beam",
    "other",
]
DOOR_KINDS = frozenset({"door", "secret_door", "portcullis"})
#: A door the story gives no size (Owner decision, Dec 30).
DOOR_WIDTH_FT = 5
DOOR_HEIGHT_FT = 7
DOOR_STATES = frozenset({"open", "closed", "locked", "broken"})
TRAP_STATES = frozenset({"armed", "sprung", "disarmed"})


class Feature(_Frozen):
    feature_id: str = Field(min_length=1)
    kind: FeatureKind
    label: str = ""
    squares: tuple[Square, ...] = ()
    #: A door's grid line; for a door wider than one square, the first of
    #: its lines (west or north end; :func:`door_lines` gives them all).
    edge: Edge | None = None
    #: A door's opening, as the story sized it: how wide, and how high above
    #: its sill (``bottom_ft``, or the floor it opens on). Whether a creature
    #: squeezes through is Sojourn's. Left out, it is :data:`DOOR_WIDTH_FT`
    #: by :data:`DOOR_HEIGHT_FT`.
    width_ft: int | None = Field(default=None, ge=1, le=200, exclude_if=_unset)
    height_ft: int | None = Field(default=None, ge=1, le=500, exclude_if=_unset)
    #: The underside of something held up off the floor (a beam, a hanging
    #: cage), or a door's raised sill. Not set for a thing on the floor.
    bottom_ft: int | None = Field(default=None, exclude_if=_unset)
    #: The top of something a creature can't step through; not set while the
    #: story hasn't said.
    top_ft: Top | None = Field(default=None, exclude_if=_unset)
    blocks_step: bool = False
    blocks_sight: Literal["none", "partial", "full"] = "none"
    #: How much of a creature-sized square it screens, as geometry; not a
    #: Cover degree (Sojourn decides those).
    cover_geometry: Literal["none", "half", "three_quarters", "full"] = "none"
    #: For a gap or tunnel, the largest creature size it was built for.
    fits: Size | None = None
    state: str | None = None
    emits_light: bool = False
    hidden: bool = False

    @model_validator(mode="after")
    def _heights_fit(self) -> Feature:
        if self.kind not in DOOR_KINDS and (self.width_ft or self.height_ft):
            raise ValueError("only a door has an opening's width and height")
        if (
            self.bottom_ft is not None
            and isinstance(self.top_ft, int)
            and self.top_ft <= self.bottom_ft
        ):
            raise ValueError("a thing's top is above its underside")
        return self


def door_width_squares(width_ft: int | None) -> int:
    """How many squares wide a door of *width_ft* is drawn: the nearest
    whole number, at least one (an 8-ft gate takes two, a 3-ft door one)."""
    return 1 if width_ft is None else max(1, (2 * width_ft + 5) // 10)


def door_size(feature: Feature) -> tuple[int, int]:
    """``(width, height)`` of a door's opening in feet."""
    return feature.width_ft or DOOR_WIDTH_FT, feature.height_ft or DOOR_HEIGHT_FT


def door_lines(feature: Feature) -> tuple[Edge, ...]:
    """Every grid line *feature*'s opening takes, in order; empty for a thing
    set in no wall."""
    if feature.edge is None:
        return ()
    return tuple(
        feature.edge.along(i) for i in range(door_width_squares(feature.width_ft))
    )


def door_sides(feature: Feature) -> tuple[tuple[Square, Square], ...]:
    """The two squares each of a door's lines separates."""
    return tuple(e.sides() for e in door_lines(feature))


class Pit(_Frozen):
    """A pit. One the story has named but nothing has laid out yet has no
    squares: it is coarse, held to ``area_id``, and refining that area digs
    it ``width_ft`` across (issue #211 M4)."""

    pit_id: str = Field(min_length=1)
    squares: tuple[Square, ...] = ()
    #: Required (Owner decision, Nov 25).
    depth_ft: int = Field(gt=0)
    hidden: bool = False
    #: What a hidden pit's squares look like from above.
    disguise: Literal[".", ","] = "."
    trap_id: str | None = None
    label: str = ""
    area_id: str | None = None
    #: Across, for a pit not yet laid out: 10 ft by default, as the Owner
    #: set for a pit of unstated size (Nov 24).
    width_ft: int = Field(default=10, ge=5, le=60)

    @model_validator(mode="after")
    def _placed_somewhere(self) -> Pit:
        if not self.squares and self.area_id is None:
            raise ValueError("a pit without squares names the area it is in")
        return self


Side = Literal["north", "south", "east", "west"]


class Level(_Frozen):
    """A raised area: its squares stand ``height_ft`` above the floor.

    A level the story has named but nothing has laid out yet has no squares:
    it is coarse, held to ``area_id`` (and to the wall named by ``along``),
    and refining that area gives it squares (issue #211 M3)."""

    level_id: str = Field(min_length=1)
    squares: tuple[Square, ...] = ()
    height_ft: int = Field(ge=0)
    kind: Literal["dais", "stage", "ledge", "balcony", "platform"] = "ledge"
    label: str = ""
    surface: str = ""
    area_id: str | None = None
    along: Side | None = None
    #: The underside of a level with open space beneath it (a balcony, a
    #: bridge). A dais, stage or ledge without one is solid to the floor; a
    #: balcony or platform without one leaves the space beneath unknown.
    underside_ft: int | None = Field(default=None, ge=1, exclude_if=_unset)

    @model_validator(mode="after")
    def _placed_somewhere(self) -> Level:
        if not self.squares and self.area_id is None:
            raise ValueError("a level without squares names the area it is in")
        if self.underside_ft is not None and self.underside_ft >= self.height_ft:
            raise ValueError("a level's top is above its underside")
        return self


class Token(_Frozen):
    """A creature's place on the map and nothing more (no HP, conditions or
    movement spent)."""

    token_id: str = Field(min_length=1)
    glyph: str = Field(min_length=1, max_length=2)
    ref: str = Field(min_length=1)
    side: Literal["party", "hostile", "neutral"]
    label: str = ""
    #: Top-left square; ``None`` while the token is placed only coarsely.
    square: Square | None = None
    footprint: int = Field(default=1, ge=1, le=4)
    carries_light: bool = False
    hidden: bool = False
    #: The bottom of its space, in feet, when it isn't standing on the top of
    #: its square: in the air, or on the floor beneath a balcony. ``None``
    #: for every creature that stands on its square's surface.
    z_ft: int | None = Field(default=None, exclude_if=_unset)


class Area(_Frozen):
    area_id: str = Field(min_length=1)
    label: str
    level: Literal["coarse", "gridded"]
    #: Worked stone or natural rock: drawn differently, read by no rule.
    setting: Literal["worked", "natural"] = "worked"
    indoors: bool = True
    #: ``(col, row, width, height)`` reserved on the grid.
    bounds: tuple[int, int, int, int]
    description: str = ""
    #: How high the ceiling is. Indoors without one is unknown, never open;
    #: outdoors without one is open sky.
    ceiling_ft: int | None = Field(default=None, ge=1, exclude_if=_unset)
    #: An indoor space the story left open to the sky (a roofless hall).
    open_above: bool = Field(default=False, exclude_if=lambda v: not v)

    @model_validator(mode="after")
    def _one_ceiling(self) -> Area:
        if self.open_above and self.ceiling_ft is not None:
            raise ValueError("a space open above has no ceiling height")
        return self

    def squares(self) -> list[Square]:
        c0, r0, w, h = self.bounds
        return [(c, r) for r in range(r0, r0 + h) for c in range(c0, c0 + w)]

    def contains(self, square: Square) -> bool:
        c0, r0, w, h = self.bounds
        return c0 <= square[0] < c0 + w and r0 <= square[1] < r0 + h


class WallTop(_Frozen):
    """How high the wall on one grid line reaches, where the story said."""

    edge: Edge
    top_ft: Top


class Zone(_Frozen):
    zone_id: str = Field(min_length=1)
    label: str
    area_id: str
    size_hint: str = ""


class Relation(_Frozen):
    """A coarse fact between two things (zones, features or tokens), with a
    distance kept at the precision the story gave, never a rules band."""

    subject: str
    relation: Literal[
        "inside", "adjacent", "joined_by", "in_wall", "across", "beside", "near"
    ]
    object: str
    #: ``joined_by``: the door; ``across``: what lies between.
    via: str | None = None
    #: ``in_wall``: ``north``/``south``/``east``/``west``.
    side: Side | None = None
    distance_text: str = ""


class CoarsePlacement(_Frozen):
    token_id: str
    zone_id: str
    at: str | None = None
    text: str = ""
    #: How far above the surface it is, for a creature told of in the air.
    height_ft: int | None = Field(default=None, ge=1, exclude_if=_unset)


class CoarseLayer(_Frozen):
    zones: tuple[Zone, ...] = ()
    relations: tuple[Relation, ...] = ()
    placements: tuple[CoarsePlacement, ...] = ()


class Snapshot(_Frozen):
    """One revision's full state. Small: a 40 by 60 map is a few KB."""

    width: int = Field(ge=1)
    height: int = Field(ge=1)
    terrain: tuple[str, ...]
    hwalls: tuple[str, ...]
    vwalls: tuple[str, ...]
    areas: tuple[Area, ...] = ()
    features: tuple[Feature, ...] = ()
    pits: tuple[Pit, ...] = ()
    levels: tuple[Level, ...] = ()
    tokens: tuple[Token, ...] = ()
    coarse: CoarseLayer = CoarseLayer()
    #: ``"1"`` where the party has seen the square.
    explored: tuple[str, ...]
    #: Sun and shade the story established, one character a square:
    #: ``"s"`` sunlit, ``"h"`` shade, space unmarked. Empty when the story
    #: marked none, and then left out of the record, so a map without sun or
    #: shade keeps its exact content and hash. A record of what the prose
    #: said, never a light level: whether shade is Dim Light, and who stands
    #: in sunlight, stay the GameMaster's calls (CRD Issue 15d).
    sun: tuple[str, ...] = Field(default=(), exclude_if=lambda v: not v)
    #: Walls whose height the story gave. A wall of an indoor space without
    #: one reaches its ceiling; an outdoor one's height is unknown.
    wall_tops: tuple[WallTop, ...] = Field(default=(), exclude_if=lambda v: not v)

    @model_validator(mode="after")
    def _sun_fits(self) -> Snapshot:
        if self.sun and (
            len(self.sun) != self.height
            or any(len(row) != self.width or set(row) - set(" sh") for row in self.sun)
        ):
            raise ValueError("sun must be one row a square row of ' ', 's' or 'h'")
        return self

    # -- lookups -----------------------------------------------------------

    def on_map(self, square: Square) -> bool:
        return 0 <= square[0] < self.width and 0 <= square[1] < self.height

    def char(self, square: Square) -> str:
        return self.terrain[square[1]][square[0]] if self.on_map(square) else " "

    def wall(self, edge: Edge) -> bool:
        if edge.orient == "h":
            return self.hwalls[edge.row][edge.col] == "-"
        return self.vwalls[edge.row][edge.col] == "|"

    def feature(self, feature_id: str) -> Feature | None:
        return next((f for f in self.features if f.feature_id == feature_id), None)

    def token(self, token_id: str) -> Token | None:
        return next((t for t in self.tokens if t.token_id == token_id), None)

    def token_by_ref(self, ref: str) -> Token | None:
        return next((t for t in self.tokens if t.ref == ref), None)

    def area(self, area_id: str) -> Area | None:
        return next((a for a in self.areas if a.area_id == area_id), None)

    def area_at(self, square: Square) -> Area | None:
        return next((a for a in self.areas if a.contains(square)), None)

    def door_at(self, edge: Edge) -> Feature | None:
        return next(
            (
                f
                for f in self.features
                if f.kind in DOOR_KINDS and edge in door_lines(f)
            ),
            None,
        )

    def wall_top(self, edge: Edge) -> Top | None:
        """The height the story gave the wall on *edge*, if it gave one."""
        return next((w.top_ft for w in self.wall_tops if w.edge == edge), None)

    def level(self, level_id: str) -> Level | None:
        return next((lv for lv in self.levels if lv.level_id == level_id), None)

    def pit_at(self, square: Square) -> Pit | None:
        return next((p for p in self.pits if square in p.squares), None)

    def height_at(self, square: Square) -> int:
        return max(
            (lv.height_ft for lv in self.levels if square in lv.squares), default=0
        )

    def is_explored(self, square: Square) -> bool:
        return self.on_map(square) and self.explored[square[1]][square[0]] == "1"

    def sun_at(self, square: Square) -> SunMark | None:
        """``"sunlit"``, ``"shade"``, or ``None`` where the story marked
        neither."""
        if not self.sun or not self.on_map(square):
            return None
        return SUN_MARKS.get(self.sun[square[1]][square[0]])


def token_squares(token: Token) -> list[Square]:
    if token.square is None:
        return []
    c, r = token.square
    n = token.footprint
    return [(c + dc, r + dr) for dr in range(n) for dc in range(n)]


def blank_snapshot(width: int, height: int) -> Snapshot:
    """An empty map of *width* by *height* squares, all unspecified."""
    return Snapshot(
        width=width,
        height=height,
        terrain=tuple(" " * width for _ in range(height)),
        hwalls=tuple(" " * width for _ in range(height + 1)),
        vwalls=tuple(" " * (width + 1) for _ in range(height)),
        explored=tuple("0" * width for _ in range(height)),
    )


class MapRecord(_Frozen):
    map_id: UUID
    story_id: UUID
    place_key: str = Field(min_length=1)
    label: str
    status: Literal["active", "archived"] = "active"
    grid_type: Literal["square"] = "square"
    seed: int
    generator_version: str
    style: dict[str, str] = Field(default_factory=dict)
    revision: int = Field(ge=0)
    created_turn_id: UUID | None = None


class Revision(_Frozen):
    map_id: UUID
    revision: int = Field(ge=0)
    parent_revision: int | None
    turn_id: UUID | None
    node_id: UUID | None = None
    sequence_id: UUID | None = None
    updates: tuple[SpatialUpdate, ...] = ()
    snapshot: Snapshot
    content_hash: str


# -- typed spatial updates ------------------------------------------------


class _Update(_Frozen):
    base_revision: int = Field(ge=0)


class AddArea(_Update):
    """A coarse area the story established (issue #211 M3). The mapper allots
    its place on the grid: flush against ``beside`` on that area's ``side``
    when given (so a door between them has a wall line to sit on), else clear
    of everything already there. Sizes are in squares."""

    op: Literal["add_area"] = "add_area"
    area_id: str = Field(min_length=1)
    label: str = Field(min_length=1)
    setting: Literal["worked", "natural"] = "worked"
    indoors: bool = True
    description: str = ""
    width: int = Field(ge=2, le=40)
    height: int = Field(ge=2, le=40)
    beside: str | None = None
    side: Side | None = None
    #: Along the shared side, the column (north or south) or row (east or
    #: west) the new area must span, as for a door already drawn there;
    #: centred on ``beside`` when not given.
    across: int | None = Field(default=None, ge=0)
    ceiling_ft: int | None = Field(default=None, ge=1)
    open_above: bool = False

    @model_validator(mode="after")
    def _side_with_beside(self) -> AddArea:
        if (self.beside is None) != (self.side is None):
            raise ValueError("beside and side come together")
        if self.across is not None and self.beside is None:
            raise ValueError("across needs beside")
        return self


class AddLevel(_Update):
    op: Literal["add_level"] = "add_level"
    level: Level


class AddPit(_Update):
    op: Literal["add_pit"] = "add_pit"
    pit: Pit


class SetZone(_Update):
    op: Literal["set_zone"] = "set_zone"
    zone: Zone


class Relate(_Update):
    op: Literal["relate"] = "relate"
    relation: Relation


class PlaceCoarse(_Update):
    op: Literal["place_coarse"] = "place_coarse"
    token: Token
    placement: CoarsePlacement


class RefineArea(_Update):
    """Turn a coarse area into squares (map generation doc). Fixed facts go
    down first; seeded fill supplies only what nothing specified."""

    op: Literal["refine_area"] = "refine_area"
    area: str
    setting: Literal["worked", "natural"] | None = None
    #: Terrain rows for the area's bounds; spaces are left to seeded fill.
    terrain: tuple[str, ...] | None = None
    walls: tuple[Edge, ...] = ()
    pits: tuple[Pit, ...] = ()
    levels: tuple[Level, ...] = ()
    features: tuple[Feature, ...] = ()
    #: ``token_id -> square`` for tokens placed coarsely in the area.
    placements: tuple[tuple[str, Square], ...] = ()
    light: bool | None = None
    #: Which try this is (map generation doc: two, each with a fresh derived
    #: seed). Recorded so the revision replays to the same squares.
    attempt: int = Field(default=0, ge=0)
    #: Give each coarsely placed token in the area that ``placements`` leaves
    #: out a seeded square that keeps its coarse facts (a refinement Sojourn
    #: makes on demand, where no story fact places them).
    seed_placements: bool = False


class PlaceToken(_Update):
    op: Literal["place_token"] = "place_token"
    token: Token


class RemoveToken(_Update):
    op: Literal["remove_token"] = "remove_token"
    token_id: str


class MoveToken(_Update):
    """Geometry check only: each step adjacent, nothing solid entered, end
    square free. Legality and cost were Sojourn's.

    With ``z_ft``, one height a square, the token passes through the air (or
    onto and under raised levels) at those heights, and a square may repeat
    for a step straight up or down. Without it the token walks the surfaces
    it stands on; a token in the air can't be moved that way, so no move
    lands one by leaving its height out."""

    op: Literal["move_token"] = "move_token"
    token_id: str
    route: tuple[Square, ...] = Field(min_length=1)
    #: Tokens the end square may share, as Sojourn judged: a dead creature's
    #: body holds no space (issue #211). The mapper only checks the rest.
    sharing: tuple[str, ...] = ()
    z_ft: tuple[int, ...] | None = Field(default=None, exclude_if=_unset)
    #: The story already said the creature goes this way, so a height the map
    #: doesn't hold doesn't refuse it; what the map does hold still does.
    judged: bool = Field(default=False, exclude_if=lambda v: not v)

    @model_validator(mode="after")
    def _a_height_a_square(self) -> MoveToken:
        if self.z_ft is not None and len(self.z_ft) != len(self.route):
            raise ValueError("a flying move gives one height for each square")
        return self


class SetElevation(_Update):
    """The token goes straight up or down in its square (take-off, landing,
    a fall's end). ``None`` puts it on the surface beneath it."""

    op: Literal["set_elevation"] = "set_elevation"
    token_id: str
    z_ft: int | None = None
    #: As :attr:`MoveToken.sharing`.
    sharing: tuple[str, ...] = ()
    #: As :attr:`MoveToken.judged`.
    judged: bool = Field(default=False, exclude_if=lambda v: not v)


class SetCeiling(_Update):
    """How high a space's ceiling is, or that it has none (the Planner's
    height for a new space, or the GameMaster's answer)."""

    op: Literal["set_ceiling"] = "set_ceiling"
    area_id: str
    ceiling_ft: int | None = Field(default=None, ge=1)
    open_above: bool = False

    @model_validator(mode="after")
    def _one_answer(self) -> SetCeiling:
        if self.open_above == (self.ceiling_ft is not None):
            raise ValueError("give a ceiling's height or say it is open above")
        return self


class SetExtent(_Update):
    """The sizes of a thing, a door or a raised level the story has settled:
    only the ones given change. A door takes ``width_ft`` and ``height_ft``
    (and ``bottom_ft`` for a raised sill); a thing ``top_ft`` and
    ``bottom_ft``; a level ``bottom_ft``, its underside."""

    op: Literal["set_extent"] = "set_extent"
    thing_id: str
    width_ft: int | None = Field(default=None, ge=1, le=200)
    height_ft: int | None = Field(default=None, ge=1, le=500)
    bottom_ft: int | None = None
    top_ft: Top | None = None


class SetWallTop(_Update):
    """How high the wall on these grid lines reaches."""

    op: Literal["set_wall_top"] = "set_wall_top"
    edges: tuple[Edge, ...] = Field(min_length=1)
    top_ft: Top


class SetFeatureState(_Update):
    op: Literal["set_feature_state"] = "set_feature_state"
    feature_id: str
    state: str


class AddFeature(_Update):
    op: Literal["add_feature"] = "add_feature"
    feature: Feature


class RemoveFeature(_Update):
    op: Literal["remove_feature"] = "remove_feature"
    feature_id: str


class SetTerrain(_Update):
    op: Literal["set_terrain"] = "set_terrain"
    squares: tuple[Square, ...] = Field(min_length=1)
    char: str = Field(min_length=1, max_length=1)


class SetHidden(_Update):
    """Only after adjudication decides; the Writer narrates no more than the
    reveal."""

    op: Literal["set_hidden"] = "set_hidden"
    thing_id: str
    hidden: bool


class SetLight(_Update):
    op: Literal["set_light"] = "set_light"
    thing_id: str
    lit: bool


class SetSun(_Update):
    """The story established sun or shade on these squares, or cleared it
    (``"none"``). Later marks replace earlier ones square by square."""

    op: Literal["set_sun"] = "set_sun"
    squares: tuple[Square, ...] = Field(min_length=1)
    exposure: Literal["sunlit", "shade", "none"]


class MarkExplored(_Update):
    op: Literal["mark_explored"] = "mark_explored"
    squares: tuple[Square, ...]


class RebindToken(_Update):
    """Whom a token stands for changes and nothing else does: its place, side
    and hidden flag stay (CRD Issue 15d). A compare-and-swap: refused unless
    the token's ref is ``was`` and no other token already has ``ref``."""

    op: Literal["rebind_token"] = "rebind_token"
    token_id: str
    was: str = Field(min_length=1)
    ref: str = Field(min_length=1)


SpatialUpdate = Annotated[
    AddArea
    | AddLevel
    | AddPit
    | SetZone
    | Relate
    | PlaceCoarse
    | RefineArea
    | PlaceToken
    | RemoveToken
    | MoveToken
    | SetElevation
    | SetCeiling
    | SetExtent
    | SetWallTop
    | SetFeatureState
    | AddFeature
    | RemoveFeature
    | SetTerrain
    | SetHidden
    | SetLight
    | SetSun
    | MarkExplored
    | RebindToken,
    Field(discriminator="op"),
]

Revision.model_rebuild()
