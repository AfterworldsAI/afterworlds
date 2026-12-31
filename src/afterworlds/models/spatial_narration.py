"""What the Extractor reports about places from ordinary narration (issue
#211 M3, acceptance 16; Branching Mode and pits, M4).

The Extractor names things the way the story does ("the Old Mill", "the
storeroom", "a rope"); it never draws squares or picks ids. Sojourn turns
each report into the mapper's typed updates (``mapper/narration.py``),
coarse wherever the story was coarse, and stages them with the Turn. A
report the map can't take (a door to nowhere, a room that would overlap
another) is dropped with its reason; it never fails the Turn.

Each report may name the ``place`` it is about. With no place it is about
where the party is, after any ``enter`` report of the same Turn. A report
about a place the party has left is recorded on that place's record, so a
return finds what the story established while they were away.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

WallSide = Literal["north", "south", "east", "west"]
RoomSize = Literal["small", "medium", "large"]


class _Report(BaseModel):
    model_config = ConfigDict(extra="forbid")

    #: The place this is about; empty for where the party is.
    place: str = ""


class EnterPlace(_Report):
    """The party is now at a place (a building, a cave, a clearing), in one
    of its rooms or spaces when the story says which."""

    kind: Literal["enter"] = "enter"
    place: str = Field(min_length=1)
    room: str = ""


class RoomReport(_Report):
    """A room or open space the story describes."""

    kind: Literal["room"] = "room"
    name: str = Field(min_length=1)
    size: RoomSize | None = None
    width_ft: int | None = Field(default=None, ge=10, le=200)
    length_ft: int | None = Field(default=None, ge=10, le=200)
    outdoors: bool = False
    natural: bool = False
    #: Another room it lies beside, and on which side of that room.
    beside: str = ""
    side: WallSide | None = None
    description: str = ""
    #: How high its ceiling is, or that it stands open to the sky.
    ceiling_ft: int | None = Field(default=None, ge=1, le=1000)
    open_above: bool = False


class DoorReport(_Report):
    """A door (or gate, or secret door) in a room's wall."""

    kind: Literal["door"] = "door"
    name: str = Field(min_length=1)
    room: str = Field(min_length=1)
    wall: WallSide | None = None
    #: The room on the other side, when the story says.
    leads_to: str = ""
    state: Literal["open", "closed", "locked", "broken"] | None = None
    secret: bool = False
    #: The opening's size, when the story gives it.
    width_ft: int | None = Field(default=None, ge=1, le=200)
    height_ft: int | None = Field(default=None, ge=1, le=500)


class ThingReport(_Report):
    """A thing in a room: furniture, a pillar, a rope, a statue, a beam
    overhead."""

    kind: Literal["thing"] = "thing"
    name: str = Field(min_length=1)
    room: str = Field(min_length=1)
    what: Literal[
        "boulder",
        "pillar",
        "table",
        "chest",
        "statue",
        "stairs",
        "bush",
        "light_source",
        "beam",
        "other",
    ] = "other"
    #: Something it stands next to (a ledge, a door, another thing).
    beside: str = ""
    #: How high its top is above the floor, when the story gives it.
    top_ft: int | None = Field(default=None, ge=1, le=1000)
    #: How high its underside is, for something held up off the floor.
    underside_ft: int | None = Field(default=None, ge=1, le=1000)


class LedgeReport(_Report):
    """A raised part of a room: a ledge, a dais, a balcony."""

    kind: Literal["ledge"] = "ledge"
    name: str = Field(min_length=1)
    room: str = Field(min_length=1)
    wall: WallSide | None = None
    height_ft: int = Field(ge=1, le=200)
    shape: Literal["ledge", "dais", "stage", "balcony", "platform"] = "ledge"
    #: How high the open space beneath it is, for a balcony or a bridge.
    underside_ft: int | None = Field(default=None, ge=1, le=200)


class PitReport(_Report):
    """A pit, shaft or hole in a room's floor.

    The story's size, or 10 ft across and 10 ft deep when it gives none
    (Owner rule, Nov 24; issue #211 M4)."""

    kind: Literal["pit"] = "pit"
    name: str = Field(min_length=1)
    room: str = Field(min_length=1)
    width_ft: int = Field(default=10, ge=5, le=60)
    depth_ft: int = Field(default=10, ge=1, le=500)


class CreatureReport(_Report):
    """A creature the story puts in a room. Its place only: Sojourn's game
    creatures are made elsewhere."""

    kind: Literal["creature"] = "creature"
    name: str = Field(min_length=1)
    room: str = Field(min_length=1)
    near: str = ""
    hostile: bool = True
    #: How far above the surface below it is, when it is in the air.
    height_ft: int | None = Field(default=None, ge=0, le=1000)


class StateReport(_Report):
    """A door opened, shut, locked or broken."""

    kind: Literal["state"] = "state"
    thing: str = Field(min_length=1)
    state: Literal["open", "closed", "locked", "broken"]


class HeightReport(_Report):
    """Someone rises, sinks, lands or falls: how far above the surface below
    them they now are, 0 when they are down."""

    kind: Literal["height"] = "height"
    who: str = Field(min_length=1)
    height_ft: int = Field(ge=0, le=1000)


class SunReport(_Report):
    """Sun or shade the story established in a room or open space, or cleared
    (``none``: clouds came over, the sun set). The whole room or one half of
    it. A record of what the prose said, never a light level: whether shade
    is Dim Light stays the GameMaster's call."""

    kind: Literal["sun"] = "sun"
    room: str = Field(min_length=1)
    exposure: Literal["sunlit", "shade", "none"]
    part: Literal["whole", "north", "south", "east", "west"] = "whole"


class GoneReport(_Report):
    """A thing or creature that is no longer there (taken, destroyed, left)."""

    kind: Literal["gone"] = "gone"
    thing: str = Field(min_length=1)


class StopReport(_Report):
    """The Sojourner's drawn move ends short (Branching Mode only): beside
    the thing, ledge, pit or creature the prose stops them at, or, with
    nothing named, where they started."""

    kind: Literal["stop"] = "stop"
    beside: str = ""


SpatialReport = Annotated[
    EnterPlace
    | RoomReport
    | DoorReport
    | ThingReport
    | LedgeReport
    | PitReport
    | CreatureReport
    | StateReport
    | HeightReport
    | SunReport
    | GoneReport
    | StopReport,
    Field(discriminator="kind"),
]


class PlannedHeights(BaseModel):
    """The heights the Planner gives something new on the scene map (issue
    #211, flight), by the name the story uses: only what nothing has said
    yet, and never over what the narration says."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1)
    #: A room's ceiling, or that it stands open to the sky.
    ceiling_ft: int | None = Field(default=None, ge=1, le=1000)
    open_above: bool = False
    #: A door's opening.
    width_ft: int | None = Field(default=None, ge=1, le=200)
    height_ft: int | None = Field(default=None, ge=1, le=500)
    #: The underside of a balcony, a bridge or a beam, and a thing's top.
    underside_ft: int | None = Field(default=None, ge=1, le=1000)
    top_ft: int | None = Field(default=None, ge=1, le=1000)


__all__ = [
    "CreatureReport",
    "DoorReport",
    "EnterPlace",
    "GoneReport",
    "HeightReport",
    "LedgeReport",
    "PlannedHeights",
    "RoomReport",
    "RoomSize",
    "SpatialReport",
    "StateReport",
    "StopReport",
    "SunReport",
    "ThingReport",
    "WallSide",
]
