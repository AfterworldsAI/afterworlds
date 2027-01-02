"""Spatial coherence inside the Sojourn Turn (issue #211, milestone M1).

Sojourn consults the story's active scene on every RPG Turn, whether or not
the Sojourner has the map open: the consult reads the record and changes
nothing, so opening, closing or auto-opening the view can't change a Turn.

Order inside a Turn:

1. Turn preparation (:meth:`SpatialTurnService.prepare`): one read of the
   active scene, the party-visible scene as words, and the intended move (a
   drawn route, or a destination named in words), with no outcome.
2. Planner: sees the scene and the intended move only.
3. Adjudication (:meth:`SpatialTurnService.resolve`): code walks the route
   over the true scene; a fall rolls on the dice rails. No model call per
   square, and none at all here.
4. Writer: gets distance travelled, any interruption point, consequences and
   final position.
5. The record's next revision is staged in the Turn's transaction
   (:meth:`SpatialTurnService.stage`), so it commits or rolls back with the
   Turn.

A drawn route wins over a destination in words, with a warning when they
disagree (data model doc). Words become a route through a deterministic
route query over what the mover knows (movement doc, "my design").
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, Literal
from uuid import UUID

from sqlalchemy.orm import Session

if TYPE_CHECKING:
    from afterworlds.services.dnd5e_state.authority import AuthorityIndex

from afterworlds.mapper import coords, heights, store
from afterworlds.mapper.flight import MapFlight
from afterworlds.mapper.flight import surface_ft as map_surface_ft
from afterworlds.mapper.models import (
    MapRecord,
    RefineArea,
    Revision,
    SetFeatureState,
    Snapshot,
    SpatialUpdate,
    Square,
    Token,
    token_squares,
)
from afterworlds.mapper.updates import (
    MAP_MOVED_ON,
    UpdateRefused,
    apply_all,
    content_hash,
    footprint_free,
)
from afterworlds.mapper.views import player_snapshot, player_view, text_view
from afterworlds.models.dnd5e_state import (
    ReadiedAction,
    SubjectReference,
    TurnCoordination,
)
from afterworlds.models.rpg import (
    CreatureMoveSelection,
    DiceResult,
    ReadySelection,
    SubjectRef,
)
from afterworlds.pipeline.rpg import committed
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.charges import straight_toward_ft
from afterworlds.pipeline.rpg.coarse_fallback import NO_WAY, NOT_PLACED, _place
from afterworlds.pipeline.rpg.creature_moves import (
    CharacterPause,
    CreatureMovePlan,
    CreatureMovePlanner,
    NoDice,
    _can_react,
    price_creature,
    provokers,
    reach_left,
    reaches_of,
    readied_fires,
    readied_range,
    readied_reach,
    waypoints,
)
from afterworlds.pipeline.rpg.dice import DiceService
from afterworlds.pipeline.rpg.economy import (
    BONUS_ACTION,
    STEPPED,
    _used,
    move_benefits,
    movement_actions,
    movement_grants,
    step_for_focus,
)
from afterworlds.pipeline.rpg.flight import (
    FLIGHT_CHOICE,
    FLIGHT_WAITS,
    FLIGHT_WHERE,
    NO_FLY_SPEED,
    Cause,
    bound,
    canonical_path,
    flight_rules,
    height_from_words,
    says_flight,
)
from afterworlds.pipeline.rpg.movement import (
    DOOR_SHUT_PREFIX,
    EFFECT_HELD,
    HOUSE_RULE_SQUEEZING,
    IN_THE_AIR,
    NOT_AT_START,
    NOT_YOURS,
    OUT_OF_MOVEMENT,
    OVER_BUDGET,
    STALE,
    CoarseHop,
    Consequence,
    MoveIntent,
    MovementRules,
    MoveOutcome,
    MoverProfile,
    Preview,
    RulesChanged,
    WordsRoute,
    _line,
    allowance,
    can_cross,
    crossing_ft,
    crossing_stop,
    explored_after,
    focus_spend,
    left_from,
    load_rules,
    lookup_from_index,
    opened_doors,
    planned,
    preview,
    profile_from_state,
    resolve,
    route_from_words,
    route_through,
    says_bonus_action,
    says_focus_step,
    squeezes_through,
    steps_through,
    under_conditions,
    walk,
    way_fits,
)
from afterworlds.pipeline.rpg.reactions import (
    READY_PREFIX,
    OpportunityTrigger,
    ReactorRefusal,
    along,
    can_shut,
    creature_tokens,
    eligible_reaches,
    entries_into,
    in_order,
    offer_for,
    opportunity_triggers,
    ready_trigger_id,
    ready_triggers,
    sees_at,
    trigger_id,
)
from afterworlds.pipeline.rpg.route_choice import (
    Refiner,
    RouteChoice,
    coarse_ways,
    known_ways,
    named_ways,
)
from afterworlds.pipeline.rpg.route_choice import refine as _refine_twice
from afterworlds.pipeline.rpg.steps import MoveContinuation
from afterworlds.services.dnd5e_state.coordination import (
    EdgeRefused,
    spent_ft,
    take_use,
)
from afterworlds.services.dnd5e_state.coordination import (
    reaction_spent as coordination_spent,
)
from afterworlds.services.dnd5e_state.errors import StateServiceError
from afterworlds.services.dnd5e_state.turn import (
    TurnCharacter,
    TurnCreature,
    TurnSubject,
)

#: Words that ask to move. A place named without one of these (``"I shoot
#: the goblin by the barrels"``) is not a move.
_MOVE_VERBS = re.compile(
    r"\b(?:walk|move|go|goes|went|head|run|ran|step|dash|sprint|cross|"
    r"make (?:my|his|her|their) way|sneak|creep|hurry|rush|approach|"
    r"jog|stride|edge|retreat|back away|charge)(?:s|es|ed|ing)?\b",
    re.IGNORECASE,
)
_CLIMB_VERBS = re.compile(
    r"\b(?:climb|clamber|duck|crawl)(?:s|ed|ing)?\b.*"
    r"\b(?:onto|on to|up to|atop|on top of|under|underneath|beneath|below)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class DrawnRoute:
    """A route the Sojourner drew on the view, as square labels."""

    squares: tuple[str, ...]
    dash: bool = False
    disengage: bool = False
    #: How high the character is at each square, in feet, where the view gave
    #: a choice: on top of a balcony or beneath it, or through the air.
    z_ft: tuple[int, ...] | None = None
    #: The ``view_hash`` of the view the route was drawn on.
    view_hash: str | None = None
    #: #231 M2 (grapple lane): the token of a creature the Sojourner's
    #: character grapples and drags along, their explicit choice.
    drag: str | None = None


@dataclass(frozen=True)
class Mover:
    """The Sojourner's token on this map, and what prices its moves."""

    profile: MoverProfile
    rules: MovementRules
    #: The subject key whose dice a fall rolls (``("character", id)``).
    roller: tuple[str, str]


#: ``(story_id, truth) -> Mover`` for the Sojourner's own token, or ``None``
#: when the story has no priced token on the map.
MoverResolver = Callable[[UUID, Snapshot], "Mover | None"]

#: ``story_id -> TurnCoordination``: the story's encounter state (ADR-015b
#: 15b-48), read to price a move against the movement left in its turn.
CoordinationReader = Callable[[UUID], TurnCoordination]

#: ``(story_id, ref) -> subject``: a character or creature read with its own
#: binding, for the Opportunity Attack check (issue #211 M2b).
SubjectLoader = Callable[[UUID, SubjectRef], TurnSubject]

#: A move refused because the Initiative order says another combatant acts.
NOT_YOUR_TURN = "it isn't your turn in the Initiative order"
#: #231 M1 (AC6): the party's one refusal for a move held on what it can't
#: see (an unseen reactor, a hidden pit's fall), so no wording marks which.
MOVE_REFUSED = "this move can't be resolved here yet; choose another route"
#: #231 M2: the Sojourner's token on the map isn't its character's size (a
#: Large Form taken off the map); player-safe, it names only their own size.
WRONG_SIZE = (
    "your token on the map isn't your character's size, and the map can't "
    "resize it yet; end the change of size to move here"
)
#: The sizes one token footprint (in squares) holds (play.combat ›
#: creature_size): one square for Tiny to Medium.
_FOOTPRINT_SIZES = {
    1: frozenset({"tiny", "small", "medium"}),
    2: frozenset({"large"}),
    3: frozenset({"huge"}),
    4: frozenset({"gargantuan"}),
}


def fits_footprint(size: str, footprint: int) -> bool:
    """Whether a token *footprint* squares wide is a creature of *size*."""
    return size in _FOOTPRINT_SIZES.get(footprint, frozenset())


#: Player-safe reasons a move from a sketched area is held (issue #211).
UNDRAWN_HERE = "the area you're in won't draw yet, so a move from it can't be priced"
#: #231 M2-DSH-01: player-safe reasons a move's Dash or Disengage can't be
#: paid in the encounter turn, found before any die.
ACTION_TAKEN = (
    "your action this turn is already taken, so the move can't take the Dash "
    "or Disengage action"
)
BONUS_TAKEN = "your Bonus Action this turn is already taken"
#: #231 M2: Step of the Wind for Focus on a route into a sketched area, or by
#: a mover placed only in one: not threaded through refinement and route
#: choice, so refused by name before anything moves or is spent.
#: A drawn route giving one square two heights on foot.
ONE_HEIGHT = "a move crosses each square at one height"
#: #231 M2 R7: a flier this Turn would leave aloft without flight, where its
#: fall can't be staged with the Turn. Nothing is delivered: never aloft
#: without flight.
FLIGHT_LOSS_UNREAD = (
    "whether the flier stays aloft can't be read from its rules, so the Turn "
    "is not delivered"
)
#: #231 M2: playing-the-game.md:1015 (``play.combat › ending_in_occupied_space``)
#: is judged at the end of the character's own turn (:mod:`.shared_space`,
#: typed from C31). A landing that would owe it is held only where that can't
#: happen: the release doesn't type the rule, or the character's own end in
#: the same records follows what brought the fall, so it was judged without
#: the landing (``orchestrator._shared_landing_held``). Logged only: it names
#: a creature the party may not see, so the party reads :data:`MOVE_REFUSED`
#: (15b-55).
SHARED_LANDING = (
    "the fall lands in another creature's space, and the rule for ending a turn "
    "there (Prone, unless Tiny or larger than the other creature) can't judge "
    "it: the release doesn't type it, or this Turn's own turn end came before "
    "the landing; so the Turn is not delivered"
)
STEP_HERE = (
    "Step of the Wind for Focus is taken on a route over the map's squares; "
    "not into or within a sketched area yet"
)
STEP_ASK = (
    "Step of the Wind: say whether to spend a Focus Point (Disengage and Dash "
    "as one Bonus Action, jump distance doubled) or take only its free Dash"
)
BONUS_NOT_GRANTED = (
    "no feature of your character's lets this move take its Dash or "
    "Disengage as a Bonus Action yet"
)
#: #231 M2 (grapple lane): player-safe reasons a drawn route's drag is held.
DRAG_WHOM = "the drag names no creature you can see on this map"
DRAG_REFUSED = "the drag can't be made"
ONE_SKETCH_AT_A_TIME = (
    "the area you're in was only just drawn; step into the next sketched "
    "area as a move of its own"
)


class RouteRefused(Exception):
    """A drawn route the server won't accept: player-safe ``reason``."""

    def __init__(self, reason: str, at: str | None = None) -> None:
        super().__init__(reason)
        self.reason = reason
        self.at = at


@dataclass(frozen=True)
class SceneTurn:
    """What Turn preparation read, for the rest of the Turn."""

    record: MapRecord
    revision: Revision
    player: Snapshot
    scene_text: str
    mover: Mover | None
    intent: MoveIntent | None
    warnings: tuple[str, ...] = ()
    #: The movement the mover had spent in its active encounter turn when
    #: the Turn read it, or ``None`` outside an encounter (15b-48).
    spent_ft: int | None = None
    #: A move into a sketched area the coarse facts leave open: the
    #: Sojourner chooses the way before anything resolves (15b-47).
    route_choice: RouteChoice | None = None
    #: Updates staged on *before* ahead of the move (an area refined on
    #: demand), so *revision* is the revision after them, in memory.
    staged_first: tuple[SpatialUpdate, ...] = ()
    before: Revision | None = None
    #: #231 M2: the mover's encounter turn had taken Step of the Wind for
    #: Focus (:data:`.economy.STEPPED`) when the Turn priced the move, so
    #: this leg spends no Focus Point again.
    stepped: bool = False

    @property
    def mover_subject(self) -> SubjectReference | None:
        if self.mover is None:
            return None
        kind, subject_id = self.mover.roller
        return SubjectReference(kind=kind, subject_id=UUID(subject_id))  # type: ignore[arg-type]

    @property
    def truth(self) -> Snapshot:
        return self.revision.snapshot

    def planner_text(self) -> str:
        """The scene and the intended move, with nothing about how it ends
        (acceptance 7)."""
        lines = [self.scene_text]
        if self.intent is not None and self.mover is not None:
            route = " ".join(coords.label(s) for s in self.intent.route)
            how = [
                word
                for word, on in (
                    ("Dash", self.intent.dash),
                    ("Disengage", self.intent.disengage),
                )
                if on
            ]
            extra = f", with {' and '.join(how)}" if how else ""
            hop = self.intent.coarse_hop
            into = (
                f", then through {hop.via} into {hop.area}" if hop is not None else ""
            )
            lines.append(
                f"Intended move ({self.intent.source}): {self.mover.profile.token_id}"
                f" along {route}{into}{extra}"
            )
        if self.route_choice is not None:
            lines.append(f"Route note: {self.route_choice.text()}")
        lines.extend(f"Route note: {w}" for w in self.warnings)
        return "\n".join(lines)


def outcome_text(outcome: MoveOutcome) -> str:
    """The Writer's spatial facts as the ledger entry (acceptance 7)."""
    return json.dumps(outcome.writer_facts(), sort_keys=True)


class SpatialTurnService:
    """The per-Turn consult, movement resolution and staging."""

    #: #231 M2: the flight geometry this service's scenes answer
    #: (``afterworlds.flight/1``, Duet's): bound, a Sojourner with a Fly
    #: Speed flies on the map (:func:`.flight.flown` reads Duet's typed steps
    #: of each scene's own snapshots) and Draconic Flight starts there.
    flight_geometry: object | None = MapFlight

    def __init__(
        self,
        session_factory: Callable[[], Session],
        mover_resolver: MoverResolver,
        *,
        clock: Callable[[], datetime] | None = None,
        coordination_reader: CoordinationReader | None = None,
        subject_loader: SubjectLoader | None = None,
        refiner: Refiner | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._mover_resolver = mover_resolver
        self._refiner: Refiner = refiner or _refine_twice
        self._clock = clock or (lambda: datetime.now(UTC))
        self._coordination_reader = coordination_reader
        self._subject_loader = subject_loader

    def _priced(
        self, story_id: UUID, truth: Snapshot
    ) -> tuple[Mover | None, int | None, bool]:
        """The Sojourner's mover on *truth*, knowing which other creatures
        are down or dead, priced against what it has left in its encounter
        turn: ``(mover, spent, its_turn)``. Outside an encounter (or with no
        reader wired) nothing is spent and every move is its own."""
        mover = self._mover_resolver(story_id, truth)
        if mover is not None:
            down, dead = self._bodies(story_id, truth, mover.profile.token_id)
            mover = replace(
                mover,
                profile=replace(mover.profile, incapacitated=down, dead=dead),
            )
            token = truth.token(mover.profile.token_id)
            if (
                token is not None
                and mover.profile.held is None
                and not fits_footprint(mover.profile.size, token.footprint)
            ):
                # #231 M2: never moved on the wrong size (a standing Large
                # Form on a 1-square token): no map update resizes a token.
                mover = replace(mover, profile=replace(mover.profile, held=WRONG_SIZE))
        if mover is None or self._coordination_reader is None:
            return mover, None, True
        kind, subject_id = mover.roller
        subject = SubjectReference(kind=kind, subject_id=UUID(subject_id))  # type: ignore[arg-type]
        document = self._coordination_reader(story_id)
        try:
            spent = spent_ft(document, subject)
        except EdgeRefused:
            return mover, None, False
        if spent is None:
            # Read, and no encounter: a fall knows it (CRD Issue 15d).
            profile = replace(mover.profile, encounter=False)
            return replace(mover, profile=profile), None, True
        profile = replace(
            mover.profile,
            spent_ft=spent,
            encounter=True,
            # #231 M2: Step of the Wind for Focus this turn: jump doubled.
            jump_doubled=STEPPED in _used(document, subject),
        )
        return replace(mover, profile=profile), spent, True

    def _bodies(
        self, story_id: UUID, truth: Snapshot, mover_token: str
    ) -> tuple[frozenset[str], frozenset[str]]:
        """``(incapacitated, dead)``: the tokens, other than *mover_token*,
        of the characters and creatures on *truth* that are down or dead, as
        :func:`body_state` reads them. A subject that can't be read is left
        out, and so holds its space as any creature does; with no reader
        wired, none is read."""
        if self._subject_loader is None:
            return frozenset(), frozenset()
        down: set[str] = set()
        dead: set[str] = set()
        for t in truth.tokens:
            kind, _, raw = t.ref.partition(":")
            if t.token_id == mover_token or kind not in ("character", "creature"):
                continue
            try:
                subject = self._subject_loader(
                    story_id, SubjectRef(kind=kind, subject_id=UUID(raw))  # type: ignore[arg-type]
                )
            except (AdjudicationRefusal, StateServiceError, LookupError, ValueError):
                continue
            state = body_state(subject)
            if state == "dead":
                dead.add(t.token_id)
            elif state == "incapacitated":
                down.add(t.token_id)
        return frozenset(down), frozenset(dead)

    # -- reads ---------------------------------------------------------------

    def _scene(self, story_id: UUID) -> tuple[MapRecord, Revision] | None:
        session = self._session_factory()
        try:
            return store.active_scene(session, story_id)
        finally:
            session.close()

    def view(self, story_id: UUID) -> dict[str, object] | None:
        """The player view the browser gets (read-only)."""
        scene = self._scene(story_id)
        if scene is None:
            return None
        record, revision = scene
        player = player_snapshot(revision.snapshot)
        mover, _, its_turn = self._priced(story_id, revision.snapshot)
        if not its_turn and mover is not None:
            # Another combatant acts: nothing is reachable for this one.
            mover = replace(mover, profile=replace(mover.profile, held=NOT_YOUR_TURN))
        return self._view(record, revision, player, mover)

    @staticmethod
    def _view(
        record: MapRecord,
        revision: Revision,
        player: Snapshot,
        mover: Mover | None,
    ) -> dict[str, object]:
        return player_view(
            player,
            viewer=mover.profile.token_id if mover is not None else "party",
            map_id=str(record.map_id),
            revision=revision.revision,
            label=record.label,
            allowance=(
                allowance(player, mover.profile, mover.rules)
                if mover is not None
                else None
            ),
        )

    # -- Turn preparation ------------------------------------------------------

    def prepare(
        self, story_id: UUID, user_input: str, drawn: DrawnRoute | None = None
    ) -> SceneTurn | None:
        """Read the active scene and the intended move. ``None`` when the
        story has no active scene. Raises :class:`RouteRefused` for a drawn
        route the server can't accept (stale view, wrong start, off map)."""
        scene = self._scene(story_id)
        if scene is None:
            if drawn is not None:
                raise RouteRefused(STALE)
            return None
        record, revision = scene
        truth = revision.snapshot
        player = player_snapshot(truth)
        mover, spent, its_turn = self._priced(story_id, truth)
        text = text_view(player, label=record.label)
        if mover is None:
            if drawn is not None:
                raise RouteRefused(NOT_YOURS)
            return SceneTurn(record, revision, player, text, None, None)
        if not its_turn:
            if drawn is not None:
                raise RouteRefused(NOT_YOUR_TURN)
            # Words that ask to move are not a move out of turn: the Planner
            # is told, and nothing moves.
            note = (NOT_YOUR_TURN,) if _MOVE_VERBS.search(user_input) else ()
            return SceneTurn(record, revision, player, text, mover, None, note)
        flies = says_flight(user_input)
        if flies and (mover.profile.fly_ft <= 0 or not bound(self.flight_geometry)):
            # #231 M2 (Owner decision B, 30 Dec): the map's heights are Claude
            # Duet's (afterworlds.flight/1): a flight is never walked as if on
            # flat ground. The Planner is told; nothing moves.
            why = FLIGHT_WAITS if mover.profile.fly_ft > 0 else NO_FLY_SPEED
            if drawn is not None:
                raise RouteRefused(why)
            return SceneTurn(record, revision, player, text, mover, None, (why,), spent)
        if flies and drawn is None:
            return self._spoken_flight(
                record, revision, player, text, mover, spent, user_input
            )
        if focus_spend(user_input) == "ask" and (
            drawn is not None or _MOVE_VERBS.search(user_input)
        ):
            # #231 M2 (Codex 17:06): Focus named but not spent in words that
            # say so: asked, never guessed. Nothing moves.
            if drawn is not None:
                raise RouteRefused(STEP_ASK)
            return SceneTurn(
                record, revision, player, text, mover, None, (STEP_ASK,), spent
            )
        token = player.token(mover.profile.token_id)
        if token is not None and token.square is None and drawn is None:
            if not _MOVE_VERBS.search(user_input):
                return SceneTurn(record, revision, player, text, mover, None)
            return self._from_sketch(record, revision, user_input, mover, spent)
        stepped = mover.profile.jump_doubled  # STEPPED as priced (``_priced``)
        if says_focus_step(user_input):
            # #231 M2: Step of the Wind for Focus doubles the jump distance
            # for the turn, so the route is planned with it; its payment is
            # checked before anything moves (:meth:`_unpaid`).
            mover = replace(mover, profile=replace(mover.profile, jump_doubled=True))
        words = _route_named(user_input, player, mover)
        if (
            drawn is None
            and words is not None
            and words.focus_step
            and words.area is not None
        ):
            return SceneTurn(
                record, revision, player, text, mover, None, (STEP_HERE,), spent
            )
        if drawn is None and words is not None and words.area is not None:
            return self._into_area(record, revision, player, text, mover, spent, words)
        warnings: list[str] = []
        intent: MoveIntent | None = None
        if drawn is not None:
            intent = self._drawn_intent(
                record,
                revision,
                player,
                mover,
                drawn,
                landing=(height_from_words(user_input) or 0) if flies else None,
            )
            if drawn.drag is not None:  # priced after the view's own check
                mover = self._hero_drags(story_id, truth, mover, drawn.drag)
            # #231 M2-DSH-01: the drawn route's Dash or Disengage is taken as
            # a Bonus Action when the words say so.
            focus_step = says_focus_step(user_input)
            intent = replace(
                intent,
                dash=intent.dash or focus_step,
                disengage=intent.disengage or focus_step,
                bonus_action=focus_step
                or (
                    (intent.dash or intent.disengage) and says_bonus_action(user_input)
                ),
                focus_step=focus_step,
            )
            if words is not None and words.route[-1] != intent.route[-1]:
                warnings.append(
                    "the drawn route ends at"
                    f" {coords.label(intent.route[-1])}, not where the words"
                    f" say ({words.destination}); the drawn route is used"
                )
        elif words is not None and len(words.route) > 1:
            intent = MoveIntent(
                route=words.route,
                dash=words.dash,
                disengage=words.disengage,
                source="words",
                bonus_action=words.bonus_action,
                focus_step=words.focus_step,
                surfaces=words.surfaces,
            )
        return SceneTurn(
            record,
            revision,
            player,
            text,
            mover,
            intent,
            tuple(warnings),
            spent,
            stepped=stepped,
        )

    def _from_sketch(
        self,
        record: MapRecord,
        revision: Revision,
        user_input: str,
        mover: Mover,
        spent: int | None,
    ) -> SceneTurn:
        """A move by a mover placed only in a sketched area (after a coarse
        step into it, issue #211 acceptance 15): its area is refined on
        demand first, twice at most, which gives it a square, and the
        refinement stages ahead of the move. A move that names another
        sketched area, or an area that won't refine, is held with a note."""
        truth = revision.snapshot
        placement = next(
            (
                p
                for p in truth.coarse.placements
                if p.token_id == mover.profile.token_id
            ),
            None,
        )
        zones = {z.zone_id: z.area_id for z in truth.coarse.zones}
        area = (
            truth.area(zones[placement.zone_id])
            if placement is not None and placement.zone_id in zones
            else None
        )
        player = player_snapshot(truth)
        text = text_view(player, label=record.label)
        if area is None:
            return SceneTurn(
                record, revision, player, text, mover, None, (NOT_PLACED,), spent
            )
        base = revision.revision
        update = RefineArea(base_revision=base, area=area.area_id, seed_placements=True)
        refined, used, _ = self._refiner(truth, update, record.seed)
        if refined is None or used is None:
            return SceneTurn(
                record, revision, player, text, mover, None, (UNDRAWN_HERE,), spent
            )
        after = revision.model_copy(
            update={"revision": base + 1, "parent_revision": base, "snapshot": refined}
        )
        known = player_snapshot(refined)
        words = route_from_words(user_input, known, mover.profile, mover.rules)
        notes: tuple[str, ...] = ()
        intent: MoveIntent | None = None
        if words is not None and words.area is not None:
            notes = (ONE_SKETCH_AT_A_TIME,)
        elif words is not None and words.focus_step:
            notes = (STEP_HERE,)
        elif words is not None and len(words.route) > 1:
            intent = MoveIntent(
                route=words.route,
                dash=words.dash,
                disengage=words.disengage,
                source="words",
                bonus_action=words.bonus_action,
                surfaces=words.surfaces,
            )
        return SceneTurn(
            record,
            after,
            known,
            text_view(known, label=record.label),
            mover,
            intent,
            notes,
            spent,
            staged_first=(used,),
            before=revision,
        )

    def _into_area(
        self,
        record: MapRecord,
        revision: Revision,
        player: Snapshot,
        text: str,
        mover: Mover,
        spent: int | None,
        words: WordsRoute,
    ) -> SceneTurn:
        """A move named into a sketched area (issue #211, acceptance 8 and
        15): refine it on demand, twice at most; the refinement stages ahead
        of the move. After two refusals, the coarse facts settle the move,
        hold it, or leave the way to the Sojourner (15b-47)."""
        truth = revision.snapshot
        assert words.area is not None  # noqa: S101 — the caller checked
        area = truth.area(words.area)
        assert area is not None  # noqa: S101 — named from the player view
        base = revision.revision
        update = RefineArea(base_revision=base, area=area.area_id, seed_placements=True)
        refined, used, _ = self._refiner(truth, update, record.seed)
        if refined is not None and used is not None:
            after = revision.model_copy(
                update={
                    "revision": base + 1,
                    "parent_revision": base,
                    "snapshot": refined,
                }
            )
            known = player_snapshot(refined)
            here = known.area_at(words.route[-1])
            ways = (
                named_ways(known_ways(known, here.area_id, area.area_id), words.ways)
                if here is not None
                else []
            )
            # The square across a way is seen as the mover steps through it.
            known = _seeing(known, refined, [far for _, _, far in ways])
            best: tuple[int, tuple[Square, ...]] | None = None
            for _, near, far in ways:
                leg = route_through(
                    known, mover.profile, mover.rules, words.route, near
                )
                route = (*words.route, *leg, far)
                w = walk(
                    known,
                    known,
                    mover.profile,
                    mover.rules,
                    MoveIntent(route=route, dash=words.dash),
                )
                cost = w.cost_ft if w.refused is None else 1 << 30
                if best is None or cost < best[0]:
                    best = (cost, route)
            intent = (
                MoveIntent(
                    route=best[1],
                    dash=words.dash,
                    disengage=words.disengage,
                    source="words",
                    bonus_action=words.bonus_action,
                )
                if best is not None
                else None
            )
            notes = () if intent is not None else (NO_WAY,)
            return SceneTurn(
                record,
                after,
                known,
                text_view(known, label=record.label),
                mover,
                intent,
                notes,
                spent,
                staged_first=(used,),
                before=revision,
            )
        settled = coarse_ways(
            player,
            mover.profile,
            mover.rules,
            words.route,
            area,
            dash=words.dash,
            disengage=words.disengage,
            source="words",
            revision=base,
            map_id=str(record.map_id),
            reaches=self._reaches(record.story_id, player),
            named=words.ways,
            bonus_action=words.bonus_action,
        )
        return SceneTurn(
            record,
            revision,
            player,
            text,
            mover,
            settled.intent,
            (settled.held,) if settled.held is not None else (),
            spent,
            route_choice=settled.choice,
        )

    def prepare_chosen(
        self, story_id: UUID, choice: RouteChoice, option_id: str
    ) -> SceneTurn:
        """The Turn that resolves a route the Sojourner chose (15b-47): the
        chosen candidate as the intended move, on the map it was asked on.
        Raises :class:`RouteRefused` when the map moved on since, or the
        option is not one offered."""
        scene = self._scene(story_id)
        if scene is None:
            raise RouteRefused(STALE)
        record, revision = scene
        # Revisions count within one map: the choice holds for the map it
        # was asked on, at the revision it was asked at, and no other.
        if choice.map_id != str(record.map_id) or revision.revision != choice.revision:
            raise RouteRefused(STALE)
        candidate = choice.candidate(option_id)
        if candidate is None:
            raise RouteRefused("that route was not one offered")
        truth = revision.snapshot
        player = player_snapshot(truth)
        mover, spent, its_turn = self._priced(story_id, truth)
        if mover is None:
            raise RouteRefused(NOT_YOURS)
        if not its_turn:
            raise RouteRefused(NOT_YOUR_TURN)
        intent = replace(
            candidate.intent(
                dash=choice.dash, disengage=choice.disengage, source="chosen"
            ),
            bonus_action=choice.bonus_action,
        )
        return SceneTurn(
            record,
            revision,
            player,
            text_view(player, label=record.label),
            mover,
            intent,
            (),
            spent,
        )

    def check(self, story_id: UUID, drawn: DrawnRoute) -> tuple[MoveIntent, Preview]:
        """The route pre-check before a Turn exists: ownership, shape,
        staleness and what the mover could know. Raises
        :class:`RouteRefused` with a player-safe reason."""
        scene = self._scene(story_id)
        if scene is None:
            raise RouteRefused(STALE)
        record, revision = scene
        player = player_snapshot(revision.snapshot)
        mover, _, its_turn = self._priced(story_id, revision.snapshot)
        if mover is None:
            raise RouteRefused(NOT_YOURS)
        if not its_turn:
            raise RouteRefused(NOT_YOUR_TURN)
        intent = self._drawn_intent(record, revision, player, mover, drawn)
        if drawn.drag is not None:  # priced after the view's own check
            mover = self._hero_drags(story_id, revision.snapshot, mover, drawn.drag)
        result = preview(player, mover.profile, mover.rules, intent)
        if result.refused is not None:
            raise RouteRefused(result.refused, result.refused_at)
        return intent, result

    def _drawn_intent(
        self,
        record: MapRecord,
        revision: Revision,
        player: Snapshot,
        mover: Mover,
        drawn: DrawnRoute,
        landing: int | None = None,
    ) -> MoveIntent:
        """*landing*: the words ask to fly the drawn squares (feet above the
        last one's surface), at the canonical heights."""
        if drawn.view_hash is not None:
            current = self._view(record, revision, player, mover)["view_hash"]
            if drawn.view_hash != current:
                raise RouteRefused(STALE)
        try:
            route = tuple(coords.parse(s) for s in drawn.squares)
        except ValueError as exc:
            raise RouteRefused("not a square on this map") from exc
        token = player.token(mover.profile.token_id)
        if len(route) < 2:
            raise RouteRefused("a route needs at least two squares")
        if token is None or token.square != route[0]:
            raise RouteRefused(NOT_AT_START, coords.label(route[0]))
        plain = MoveIntent(
            route=route, dash=drawn.dash, disengage=drawn.disengage, source="drawn"
        )
        if landing is not None and drawn.z_ft is None:
            found = self._flight_intent(player, mover, plain, landing)
            if isinstance(found, str):
                raise RouteRefused(found)
            return found
        try:
            return replace(plain, surfaces=_surfaces(player, token, route, drawn.z_ft))
        except RouteRefused as exc:
            # #231 M2: heights that leave the surfaces are a flight, for a
            # mover with a Fly Speed where the map binds it.
            if (
                exc.reason not in (IN_THE_AIR, ONE_HEIGHT)
                or drawn.z_ft is None
                or mover.profile.fly_ft <= 0
                or not bound(self.flight_geometry)
            ):
                raise
            return replace(plain, z_ft=drawn.z_ft)

    def _flight_intent(
        self, player: Snapshot, mover: Mover, plain: MoveIntent, above: int
    ) -> MoveIntent | str:
        """#231 M2: *plain*'s squares flown (handoff §4), from where the mover
        is to *above* feet over the last square's surface: the canonical
        heights (:func:`.flight.canonical_path`), or, where climbing early or
        late differs in anything the Sojourner can see, the question (never
        the fallback silently). Priced on the player's map only."""
        token = player.token(mover.profile.token_id)
        assert token is not None  # noqa: S101 — the caller found it
        start_z = heights.z_of(player, token) or 0
        under = map_surface_ft(player, plain.route[-1])
        end_z = (start_z if under is None else under) + above
        paths = [
            canonical_path(plain.route, start_z, end_z, late=late)
            for late in (False, True)
        ]
        flights = [
            replace(
                plain,
                route=tuple(p.square for p in path),
                z_ft=tuple(p.z_ft for p in path),
            )
            for path in paths
        ]
        if paths[0] != paths[1]:
            early, late = (
                walk(player, player, mover.profile, mover.rules, f) for f in flights
            )
            seen = [
                (w.refused, w.cost_ft, w.steps[-1].z_ft if w.steps else None)
                for w in (early, late)
            ]
            if seen[0] != seen[1]:
                return FLIGHT_CHOICE
        return flights[0]

    def _spoken_flight(
        self,
        record: MapRecord,
        revision: Revision,
        player: Snapshot,
        text: str,
        mover: Mover,
        spent: int | None,
        user_input: str,
    ) -> SceneTurn:
        """#231 M2: a flight in words: straight to the square the words name,
        landing there unless they name a height (``height_from_words``). A
        question the flight raises is told to the Planner; nothing moves."""
        # The words already tell of a move (``says_flight``): only where to.
        # shortcut: a waypoint the words name is not flown through; the flight
        # goes straight to the destination (draw the route to fly another).
        words = route_from_words(user_input, player, mover.profile, mover.rules)
        token = player.token(mover.profile.token_id)
        above = height_from_words(user_input)
        note: str | None = None
        intent: MoveIntent | None = None
        if token is None or token.square is None or (words is None and above is None):
            note = FLIGHT_WHERE
        elif words is not None and words.area is not None:
            note = FLIGHT_WAITS  # into a sketched area: no heights there yet
        else:
            # No square named but a height: straight up or down where it is.
            dest = token.square if words is None else words.route[-1]
            found = self._flight_intent(
                player,
                mover,
                MoveIntent(
                    route=(token.square, *_line(token.square, dest)),
                    dash=words is not None and words.dash,
                    disengage=words is not None and words.disengage,
                    source="words",
                    bonus_action=words is not None and words.bonus_action,
                ),
                above or 0,
            )
            if isinstance(found, str):
                note = found
            elif len(found.route) > 1:
                intent = found
        return SceneTurn(
            record,
            revision,
            player,
            text,
            mover,
            intent,
            () if note is None else (note,),
            spent,
        )

    # -- adjudication and staging ----------------------------------------------

    def _reaches(
        self, story_id: UUID, player: Snapshot
    ) -> dict[str, tuple[int, ...]] | None:
        """The Opportunity Attack reaches, in feet, of each creature in the
        encounter that the Sojourner sees, by token, for comparing ways into
        a sketched area; ``None`` outside an encounter or with no reader."""
        if self._coordination_reader is None or self._subject_loader is None:
            return None
        document = self._coordination_reader(story_id)
        if document.encounter is None:
            return None
        order = {e.subject for e in document.encounter.order}
        out: dict[str, tuple[int, ...]] = {}
        for token_id, ref in creature_tokens(player).items():
            if ref not in order:
                continue
            read = self._subject_loader(
                story_id, SubjectRef(kind="creature", subject_id=ref.subject_id)
            )
            if isinstance(read, TurnCreature):
                out[token_id] = tuple(sorted(set(eligible_reaches(read))))
        return out

    def opportunities(self, scene: SceneTurn) -> tuple[OpportunityTrigger, ...]:
        """The Opportunity Attacks the intended move triggers (issue #211
        M2b, ADR-015b 15b-42), checked in code before any die: the move's
        squares are fixed until a fall at its end. Empty outside an encounter
        or with no reader wired; a combatant that cannot be read refuses
        (``AdjudicationRefusal``)."""
        if (
            scene.intent is None
            or scene.mover is None
            or scene.spent_ft is None
            or self._coordination_reader is None
        ):
            return ()
        w, travelled = planned(
            scene.truth,
            scene.player,
            scene.mover.profile,
            scene.mover.rules,
            scene.intent,
        )
        hop = scene.intent.coarse_hop
        # A move on into a sketched area leaves the last square's reach as it
        # steps through the way (issue #211, acceptance 15), even from a
        # square beside the way, where no square is walked first.
        leaving = (
            (*travelled, hop.crossing)
            if hop is not None
            and hop.passable
            and w.refused is None
            and w.stopped_by is None
            and travelled[-1] == scene.intent.route[-1]
            and can_cross(
                scene.mover.profile,
                scene.mover.rules,
                w.cost_ft,
                dash=scene.intent.dash,
                fits=way_fits(scene.truth, hop.via),
            )
            else travelled
        )
        if w.refused is not None or len(leaving) < 2:
            return ()
        story_id = scene.record.story_id
        document = self._coordination_reader(story_id)
        tokens = creature_tokens(scene.truth)
        order = (
            {e.subject for e in document.encounter.order}
            if document.encounter is not None
            else set()
        )
        if not order & set(tokens.values()):
            return ()
        if self._subject_loader is None:
            raise AdjudicationRefusal(
                RefusalKind.MISSING_STATE,
                "no subject reader is wired, so an Opportunity Attack on the "
                "move cannot be checked",
            )
        load = self._subject_loader
        kind, subject_id = scene.mover.roller
        mover = load(story_id, SubjectRef(kind=kind, subject_id=UUID(subject_id)))  # type: ignore[arg-type]
        opened = opened_doors(w)
        try:
            creatures: dict[str, TurnCreature] = {}
            for token_id, ref in tokens.items():
                if ref not in order:
                    continue
                try:
                    read = load(
                        story_id, SubjectRef(kind="creature", subject_id=ref.subject_id)
                    )
                except (
                    AdjudicationRefusal,
                    StateServiceError,
                    LookupError,
                    ValueError,
                ) as exc:
                    # AC6: the loader's text can name the creature; kept on __cause__.
                    raise ReactorRefusal(
                        token_id,
                        f"combatant {token_id} could not be read for its "
                        "Opportunity Attack",
                        (
                            exc.kind
                            if isinstance(exc, AdjudicationRefusal)
                            else RefusalKind.MISSING_STATE
                        ),
                    ) from exc
                if not isinstance(read, TurnCreature):
                    raise ReactorRefusal(
                        token_id,
                        f"combatant {token_id} was not read as a creature",
                        RefusalKind.MISSING_STATE,
                    )
                creatures[token_id] = read
            attacks = opportunity_triggers(
                scene.truth,
                mover_token=scene.mover.profile.token_id,
                mover=mover,
                travelled=leaving,
                disengage=scene.intent.disengage,
                document=document,
                creatures=creatures,
                opened=opened,
                surfaces=scene.intent.surfaces,
                z_ft=scene.intent.z_ft,
            )
            # Issue #211 M2c: a creature's Ready the move sets off as it
            # enters the squares readied for, which Disengage doesn't stop.
            readied = ready_triggers(
                scene.truth,
                mover_token=scene.mover.profile.token_id,
                mover_ref=SubjectReference(kind=kind, subject_id=UUID(subject_id)),  # type: ignore[arg-type]
                mover=mover,
                travelled=travelled,
                document=document,
                creatures=creatures,
                opened=opened,
                surfaces=scene.intent.surfaces,
                z_ft=scene.intent.z_ft,
            )
        except ReactorRefusal as exc:
            # #231 M1 (AC6): the refusal reaches the player, so a reactor the
            # party doesn't see (gamemaster_map's test) isn't named, nor where
            # it is dark, unmeasurable or unread; detail is on __cause__ for
            # internal evidence. A seen reactor's refusal is unchanged.
            # A seen reactor's Reactive (its Reaction state) is withheld too.
            from afterworlds.pipeline.rpg.disclosure import protected

            seen = scene.player.token(exc.token_id) is not None
            if seen and not protected(exc.detail):
                raise
            # One kind, so the tag marks neither cause (nor a fall's pit).
            raise AdjudicationRefusal(
                RefusalKind.UNSUPPORTED_CAPABILITY, MOVE_REFUSED
            ) from exc
        if leaving is not travelled:
            # A step through an open way follows the route's last square, so
            # a Ready there can still stop the move (Codex round 3).
            readied = tuple(replace(t, last=False) for t in readied)
        triggers = in_order(attacks + readied, document)
        doors = {t.reactor for t in triggers if t.door_id is not None}
        if doors and any(t.door_id is None or t.reactor not in doors for t in triggers):
            # Interim (issue #211 M2c): a creature's readied door is decided
            # alone on a move, so the door is known to stand across the
            # route, or not, as the decision resolves.
            raise AdjudicationRefusal(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                "this move sets off a creature's readied door and another "
                "Reaction; a readied door on a move with any other Reaction "
                "is not executed yet",
            )
        if len(doors) > 1:
            raise AdjudicationRefusal(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                "this move sets off more than one creature's readied door, "
                "which is not executed yet",
            )
        if triggers and scene.mover.profile.dragging is not None:
            # #231 M2: a drag isn't carried past a Reaction (grapple_moves);
            # an unseen reactor isn't told apart (AC6).
            from afterworlds.pipeline.rpg.grapple_moves import DRAG_INTERRUPTED

            seen = all(scene.player.token(t.token_id) for t in triggers)
            raise AdjudicationRefusal(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                DRAG_INTERRUPTED if seen else MOVE_REFUSED,
            )
        if triggers and scene.intent.z_ft:
            triggers = _marked_aloft(scene, travelled, triggers)
        return triggers

    @staticmethod
    def route_text(scene: SceneTurn, triggers: tuple[OpportunityTrigger, ...]) -> str:
        """The GameMaster's ledger entry for a move that triggers
        Opportunity Attacks: the move and each trigger to decide."""
        assert scene.intent is not None and scene.mover is not None
        return json.dumps(
            {
                "mover": scene.mover.profile.token_id,
                "route": [coords.label(s) for s in scene.intent.route],
                "note": (
                    "This move triggers the Opportunity Attacks and readied "
                    "attacks below, in the order they come. Decide each: its "
                    "reactor's creature_attack with reaction_to (a readied "
                    "attack with its readied entry, at one of its range "
                    "bands; a readied door with close_door naming the "
                    "creature as subject), or decline_reaction (a declined "
                    "Ready still holds). After one that hits, or a door "
                    "shut across the route, the Sojourner chooses "
                    "whether to keep going; if they stop, the move ends at "
                    "its interruption_point. A creature takes at most one of "
                    "its triggers; once it takes one, its later ones need no "
                    "decision."
                ),
                "opportunity_attacks": [t.ledger() for t in triggers],
            },
            sort_keys=True,
        )

    def resolve(
        self,
        scene: SceneTurn,
        *,
        dice: DiceService,
        stop: OpportunityTrigger | tuple[int, str] | None = None,
    ) -> MoveOutcome | None:
        """Resolve the intended move against the true scene; ``None`` when
        the Turn has no move. *stop* is the trigger whose attack changed the
        mover: the move ends at its interruption point (or a travelled index
        and the reason it ends there). A Ready's stop comes as the mover
        enters the square, before any door it opens from there; one on the
        move's last square stops nothing, as the move ends there anyway."""
        if scene.intent is None or scene.mover is None:
            return None
        unpaid = self._unpaid(scene)
        if unpaid is not None:
            start = scene.intent.route[0]
            return MoveOutcome(
                token_id=scene.mover.profile.token_id,
                status="refused",
                route=scene.intent.route,
                travelled=(start,),
                distance_ft=0,
                movement_spent_ft=0,
                final_square=start,
                stopped_by=None,
                refused=unpaid,
                dash=False,
                disengage=False,
                source=scene.intent.source,
            )
        on_entry = False
        if isinstance(stop, OpportunityTrigger):
            on_entry = stop.on_entry
            # A creature's readied door stops the move as a door shut in its
            # way (issue #211 M2c), not as an attack.
            why = (
                stop.trigger_id
                if stop.door_id is None
                else f"{DOOR_SHUT_PREFIX}{stop.trigger_id}"
            )
            stop = None if stop.last else (stop.step, why)
        hop = scene.intent.coarse_hop
        ends_at: str | None = None
        if hop is not None:
            w, travelled = planned(
                scene.truth,
                scene.player,
                scene.mover.profile,
                scene.mover.rules,
                scene.intent,
            )
            last = len(travelled) - 1
            if stop is not None and stop[0] >= last:
                # Stopped as it would step through the way: it stays on the
                # route's last square.
                ends_at = stop[1]
                stop = None
            if stop is None and w.refused is None and w.stopped_by is None:
                kept_by = ends_at or crossing_stop(
                    scene.truth,
                    scene.mover.profile,
                    scene.mover.rules,
                    hop,
                    w.cost_ft,
                    dash=scene.intent.dash,
                    leaving=left_from(
                        scene.truth, scene.mover.profile.token_id, w, travelled[-1]
                    ),
                )
                if kept_by and last > 0 and not _holds(scene, travelled):
                    # Its last square was only passed on the way through (an
                    # ally's): kept from the way, the mover stops on the last
                    # square before it where it fits, as on the grid.
                    stop, ends_at, on_entry = (last - 1, kept_by), None, False
        outcome = resolve(
            scene.truth,
            scene.player,
            scene.mover.profile,
            scene.mover.rules,
            scene.intent,
            dice=dice,
            roller=scene.mover.roller,
            revision=scene.revision.revision,
            stop=stop,
            on_entry=on_entry,
        )
        if hop is None or outcome.status != "completed":
            return outcome
        if ends_at is not None:
            return replace(outcome, status="stopped", stopped_by=ends_at)
        return self._through(scene, outcome)

    def _unpaid(self, scene: SceneTurn) -> str | None:
        """Why the move's Dash or Disengage can't be paid in the mover's
        encounter turn (#231 M2-DSH-01), found before any die: the action it
        takes (Action Surge's included) already taken, or a Bonus Action no
        lawful grant allows or already taken. ``None`` when it can, or
        outside an encounter, where nothing is spent."""
        intent = scene.intent
        by = scene.mover_subject
        if intent is None or by is None or not (intent.dash or intent.disengage):
            return None
        in_encounter = (
            scene.spent_ft is not None and self._coordination_reader is not None
        )
        # #231 M2: a paid Step's Focus Point is checked in or out of an
        # encounter (Codex 17:06), so its doubled jump is never free.
        if not in_encounter and not intent.focus_step:
            return None
        story_id = scene.record.story_id
        grants: frozenset[str] = frozenset()
        held: dict[str, str] = {}
        if intent.bonus_action and self._subject_loader is not None:
            try:
                hero: TurnSubject | None = self._subject_loader(
                    story_id, SubjectRef(kind="character", subject_id=by.subject_id)
                )
            except (AdjudicationRefusal, StateServiceError, LookupError, ValueError):
                hero = None  # unread: no grant is found, so it is refused
            if isinstance(hero, TurnCharacter):
                grants, held = movement_grants(hero)
                if intent.focus_step and not scene.stepped:
                    try:
                        step_for_focus(hero)
                    except AdjudicationRefusal as exc:
                        return str(exc.detail)
            elif intent.focus_step:
                return BONUS_NOT_GRANTED
        elif intent.focus_step:
            return BONUS_NOT_GRANTED  # no sheet read: Focus can't be checked
        if not in_encounter or self._coordination_reader is None:
            return None  # outside an encounter nothing else is spent
        document = self._coordination_reader(story_id)
        try:
            uses = movement_actions(
                by,
                _used(document, by),
                intent.dash,
                intent.disengage,
                bonus=intent.bonus_action,
                grants=grants,
                held=held,
                package=intent.focus_step,
            )
        except AdjudicationRefusal:
            return BONUS_NOT_GRANTED
        for use in uses:
            try:
                document = take_use(document, use.by, use.key)
            except EdgeRefused:
                return BONUS_TAKEN if use.key == BONUS_ACTION else ACTION_TAKEN
        return None

    def waits_before(
        self,
        scene: SceneTurn,
        walked: tuple[SceneTurn, MoveOutcome],
        stop: int,
        trigger_id: str,
        hop: CoarseHop | None,
    ) -> int | None:
        """Where a rest's walk to a later pause at *stop* (an index on
        *scene*'s route) waits for the decision when the mover can't end on
        that square, another creature's space it only passes: the index of
        the square *walked* left it on, the last before it where it fits, as
        a pause on the grid ends there. ``None`` unless the mover, as it
        stands there, could still reach the trigger: enter the square for a
        Ready, and for an Opportunity Attack leave it, through *hop*'s way
        when it is the route's last square (issue #211)."""
        leg, outcome = walked
        assert scene.intent is not None and leg.mover is not None  # noqa: S101
        route = scene.intent.route
        k = _steps_along(route, outcome.travelled)
        if k >= stop or route[k] != outcome.final_square:
            return None
        here = self.scene_after(leg, outcome)
        if _holds(here, route[k : stop + 1]):
            return None  # it could have waited there: something else kept it
        mover = leg.mover
        profile = replace(
            mover.profile,
            spent_ft=mover.profile.spent_ft + outcome.movement_spent_ft,
        )
        ready = trigger_id.startswith(READY_PREFIX)
        through = not ready and stop == len(route) - 1
        if through and hop is None:
            return None
        intent = replace(
            scene.intent.leg(k, stop + 1 if ready else stop + 2),
            coarse_hop=hop if through else None,
        )
        w = walk(
            here.truth, here.player, profile, mover.rules, intent, check_end=through
        )
        if w.refused is not None or w.stopped_by is not None:
            return None
        if through:
            assert hop is not None  # noqa: S101 — checked above
            if crossing_stop(
                here.truth,
                profile,
                mover.rules,
                hop,
                w.cost_ft,
                dash=intent.dash,
                leaving=left_from(here.truth, profile.token_id, w, intent.route[-1]),
            ):
                return None
        return k

    @classmethod
    def could_step_through(
        cls, scene: SceneTurn, outcome: MoveOutcome, hop: CoarseHop
    ) -> bool:
        """Whether the mover, as *outcome* leaves it on a route's last
        square, could go on through *hop*'s way: the way open and the
        movement left for the step. Nothing is crossed (issue #211)."""
        assert scene.intent is not None  # noqa: S101 — a move's scene
        ahead = replace(scene, intent=replace(scene.intent, coarse_hop=hop))
        return cls._through(ahead, outcome).status == "completed"

    @staticmethod
    def _through(scene: SceneTurn, outcome: MoveOutcome) -> MoveOutcome:
        """A completed route's coarse hop (issue #211): through the way into
        the area's zone, or stopped at a way that is shut."""
        assert scene.intent is not None and scene.intent.coarse_hop is not None
        hop = scene.intent.coarse_hop
        truth = scene.truth
        way = truth.feature(hop.via)
        label = way.label if way is not None and way.label else hop.via
        assert scene.mover is not None  # noqa: S101 — the move was just walked
        profile, rules = scene.mover.profile, scene.mover.rules
        # The step through the way is a step like any other: it costs
        # movement (more to squeeze through a way built for a smaller
        # creature), and with too little left the mover stays beside the way.
        token = truth.token(outcome.token_id)
        assert token is not None  # noqa: S101 — the move just walked it
        there = along(truth, token, outcome.travelled, scene.intent.surfaces)[-1]
        why = crossing_stop(
            truth,
            profile,
            rules,
            hop,
            outcome.movement_spent_ft,
            dash=outcome.dash,
            leaving=(outcome.final_square, heights.z_of(truth, there) or 0),
        )
        if why is not None:
            return replace(outcome, status="stopped", stopped_by=why)
        fits = way.fits if way is not None else None
        step_ft = crossing_ft(profile, rules, fits)
        assert step_ft is not None  # noqa: S101 — crossing_stop checked it
        squeezing = squeezes_through(profile, fits)
        area = truth.area(hop.area)
        bare = token.model_copy(update={"square": None})
        return replace(
            outcome,
            movement_spent_ft=outcome.movement_spent_ft + step_ft,
            distance_ft=outcome.distance_ft + rules.square_ft,
            updates=(
                *outcome.updates,
                *_place(
                    bare,
                    hop.zone,
                    # Just inside the way: a later refinement keeps the
                    # mover beside it, so it gains no movement unpriced.
                    hop.via,
                    f"just inside, by the {label}",
                    scene.revision.revision,
                ),
            ),
            entered=area.label if area is not None else hop.area,
            # Squeezed through the way as its last step, as on the grid.
            squeezing=squeezing,
            consequences=(
                (
                    *outcome.consequences,
                    Consequence(kind="squeezing", detail=HOUSE_RULE_SQUEEZING),
                )
                if squeezing and not outcome.squeezing
                else outcome.consequences
            ),
        )

    @staticmethod
    def continuation(
        scene: SceneTurn,
        triggers: tuple[OpportunityTrigger, ...],
        outcome: MoveOutcome,
        paused: OpportunityTrigger,
    ) -> MoveContinuation:
        """The rest of a move a sequence paused at *paused* (issue #211
        M2b2, ADR-015b 15b-41): its planned squares, where *outcome* left
        the mover (the interruption point, or the square it stepped back
        to), and every trigger's step."""
        assert scene.intent is not None and scene.mover is not None
        w, travelled = planned(
            scene.truth,
            scene.player,
            scene.mover.profile,
            scene.mover.rules,
            scene.intent,
        )
        at = [
            i
            for i, square in enumerate(travelled[: paused.step + 1])
            if square == outcome.final_square
        ]
        if scene.intent.z_ft:
            # A flight names a square again to climb in it: where it stopped
            # is how far it went along its route, never a square's label.
            at = [len(outcome.travelled) - 1]
        if not at:
            raise ValueError("the paused move ended off its own route")
        # What the move carried there (doors opened, squares on foot toward a
        # run-up): the walk to the last step that ends at or before it (the
        # travelled squares are the route's, jumped ones included).
        ended = 0
        for step in w.steps[: steps_through(w, at[-1])]:
            ended += len(step.through) + 1
        carried = walk(
            scene.truth,
            scene.player,
            scene.mover.profile,
            scene.mover.rules,
            # A flight's travelled squares are its route's (no jumps).
            (
                replace(scene.intent, route=travelled[: ended + 1])
                if not scene.intent.z_ft
                else scene.intent.leg(0, ended + 1)
            ),
            check_end=False,
        ).carry
        return MoveContinuation(
            mover_token=scene.mover.profile.token_id,
            travelled=tuple(coords.label(s) for s in travelled),
            paused_at=at[-1],
            triggers=tuple((t.trigger_id, t.step) for t in triggers),
            dash=scene.intent.dash,
            disengage=scene.intent.disengage,
            paused_by=paused.trigger_id,
            carried=_pair(carried),
            hop=hop_data(scene.intent.coarse_hop),
            bonus_action=scene.intent.bonus_action,
            surfaces=tuple((coords.label(s), z) for s, z in scene.intent.surfaces),
            z_ft=scene.intent.z_ft,
            aloft=tuple(t.trigger_id for t in triggers if t.aloft),
        )

    def walk_on(
        self,
        scene: SceneTurn,
        legs: tuple[tuple[Mover, int | None, str], ...],
        carried: tuple[int, int] = (0, 0),
    ) -> tuple[tuple[tuple[SceneTurn, MoveOutcome], ...], int, tuple[int, int], int]:
        """The rest of a paused move (issue #211 M2b2), walked leg by leg,
        how many of its squares the mover left, what the move carried at
        the last interruption point it reached, and the index on the rest of
        the square it ended on.

        *scene* holds the rest as its intent. Each leg is the mover as it
        stands for that leg, the index on the rest's route where the leg
        ends (``None``: the route's end) and what ends it there. A leg ends
        at a later attack's interruption point: the mover is priced as it
        stood before that attack. An Opportunity Attack happens only if the
        mover could then take the step that leaves the reach; a readied
        attack (issue #211 M2c), named by its trigger id, happens as the
        mover enters the square. Either way the next leg is priced with its
        effects (a hit that left them Prone crawls on from there, not
        before). A leg that ends short (out of movement, a fall
        ahead, a square it can't end on), or an attack whose step the mover
        can't take, ends the walk. Each leg's scene is the map after the
        legs before it, so each stages on the last.

        The count is of the rest's squares the mover stepped off, so a
        later Opportunity Attack at index *i* on the rest happened if ``i``
        is below it; a later Ready at *i* happened if ``i`` is at most the
        square it ended on. *carried* is what the move carried at the pause
        (doors opened, squares on foot toward a run-up); each leg carries it
        on, and the
        carry at the last interruption point reached is returned (*carried*
        itself when none was)."""
        assert scene.intent is not None  # noqa: S101 — the caller prepared it
        intent = scene.intent
        route = intent.route
        # A move on into a sketched area that runs to its end steps through
        # the way last (issue #211), even when only the last square is left.
        hop_last = intent.coarse_hop is not None and bool(legs) and legs[-1][1] is None
        spent = 0
        offset = 0
        left = 0
        reached = 0
        out: list[tuple[SceneTurn, MoveOutcome]] = []
        current = scene
        for mover, end, why in legs:
            leg_route = route[offset:]
            if len(leg_route) < 2 and not (hop_last and leg_route):
                break
            stop = None if end is None else end - offset
            if stop is not None and stop >= len(leg_route) - 1:
                stop = None
            profile = replace(mover.profile, spent_ft=mover.profile.spent_ft + spent)
            leg = replace(
                current,
                mover=replace(mover, profile=profile),
                intent=replace(intent.leg(offset), carried=carried),
            )
            outcome = rest_of_move(leg, None if stop is None else (stop, why))
            if (
                not hop_last
                and outcome is not None
                and outcome.status == "completed"
                and not _holds(leg, outcome.travelled)
            ):
                # A leg to the route's last square, passed only on the way
                # through the way (an ally's), ends on the last square before
                # it where the mover fits, as a stop on the grid does.
                outcome = rest_of_move(leg, (len(outcome.travelled) - 2, why))
            if outcome is not None and outcome.status == "refused" and not out:
                # The Sojourner chose to keep going and the mover can't take
                # even the first step (issue #211 M2c: a door shut across the
                # route that its one free door can't open again). It stays
                # where it paused, and the Writer is told why.
                out.append(
                    (
                        leg,
                        replace(
                            outcome,
                            status="stopped",
                            stopped_by=outcome.refused,
                            refused=None,
                        ),
                    )
                )
                break
            if outcome is None or outcome.status == "refused":
                break
            spent += outcome.movement_spent_ft
            left = reached = offset + _steps_along(leg_route, outcome.travelled)
            if stop is None or outcome.final_square != leg_route[stop]:
                out.append((leg, outcome))
                break
            current = self.scene_after(leg, outcome)
            carried = _pair(
                walk(
                    leg.truth,
                    leg.player,
                    profile,
                    mover.rules,
                    replace(intent.leg(offset, offset + stop + 1), carried=carried),
                    check_end=False,
                ).carry
            )
            # A readied attack here came as the mover entered the square
            # (issue #211 M2c). An Opportunity Attack comes only as it
            # leaves the reach, so only if, as it stood before the attack, it
            # can go on past this square along the rest (a jump with its
            # landing, a step through an ally's space, its run-up kept).
            cannot = (
                None
                if why.startswith(READY_PREFIX)
                else _cannot_step(
                    replace(
                        current,
                        mover=replace(
                            mover,
                            profile=replace(
                                mover.profile, spent_ft=mover.profile.spent_ft + spent
                            ),
                        ),
                        intent=replace(intent.leg(offset + stop), carried=carried),
                    )
                )
            )
            if cannot is not None:
                out.append((leg, replace(outcome, status="stopped", stopped_by=cannot)))
                break
            out.append((leg, outcome))
            # An Opportunity Attack came as the mover left the square; a
            # Ready as it entered, so the next leg says whether it leaves.
            left = offset + stop + (0 if why.startswith(READY_PREFIX) else 1)
            reached = offset + stop
            offset += stop
        if hop_last and out:
            leg, outcome = out[-1]
            if outcome.status == "completed" and outcome.final_square == route[-1]:
                # The step through is priced on the mover as the last leg
                # has it: a hit on the route's last square (a leg ending
                # there) changes the mover before it steps through.
                before = spent - outcome.movement_spent_ft

                def at_the_way(mover: Mover) -> SceneTurn:
                    profile = mover.profile
                    return replace(
                        leg,
                        mover=replace(
                            mover,
                            profile=replace(
                                profile, spent_ft=profile.spent_ft + before
                            ),
                        ),
                    )

                last = legs[-1][0]
                out[-1] = (leg, self._through(at_the_way(last), outcome))
                kept = out[-1][1]
                if kept.status != "completed" and not _holds(leg, kept.travelled):
                    # Kept from the way on a square it only passed (an
                    # ally's): it ends on the last square before it where it
                    # fits. It entered that square, so what came there came.
                    back = rest_of_move(
                        leg, (len(outcome.travelled) - 2, str(kept.stopped_by))
                    )
                    assert back is not None  # noqa: S101 — the leg just walked
                    spent += back.movement_spent_ft - outcome.movement_spent_ft
                    out[-1] = (leg, back)
                # An Opportunity Attack on the last square is made against
                # the step through the way, so it comes if the mover, as it
                # stood before the first such attack, could take that step,
                # even when the attack's hit (Prone) leaves it unable to.
                end = len(route) - 1
                before_hit = next(
                    (
                        m
                        for m, at, why in legs
                        if at == end and not why.startswith(READY_PREFIX)
                    ),
                    last,
                )
                if out[-1][1].status == "completed" or (
                    before_hit is not last
                    and self._through(at_the_way(before_hit), outcome).status
                    == "completed"
                ):
                    # Through the way, or attacked trying: the mover left the
                    # route's last square too, so an attack as it leaves
                    # comes.
                    left += 1
        return tuple(out), left, carried, reached

    def aloft(self, scene: SceneTurn, outcome: MoveOutcome | None) -> bool:
        """Whether the Sojourner's token is aloft on the true map as
        *outcome* (its move this Turn, if any) leaves it."""
        if scene.mover is None:
            return False
        here = scene if outcome is None else self.scene_after(scene, outcome)
        token = here.truth.token(scene.mover.profile.token_id)
        return (
            token is not None
            and token.square is not None
            and heights.is_aloft(here.truth, token)
        )

    def aloft_fall(
        self,
        scene: SceneTurn,
        outcome: MoveOutcome | None,
        character: TurnCharacter,
        mover: Mover,
        dice: DiceService,
        *,
        own_die: bool = False,
    ) -> MoveOutcome | str | None:
        """#231 M2 R7: the Sojourner's character as this Turn's records leave
        it (*character*, priced as *mover*), where *outcome* (its move, if
        any) leaves it on the map. Aloft and no longer held up there
        (Incapacitated, Prone, Speed 0 or no Fly Speed left, unless what
        remains hovers: :func:`.flight.flight_loss`), it falls straight down
        now, as an outcome the Turn stages and records like a move's fall
        (its die rolled on *dice*): after *outcome*'s move, kept, when it
        moved. ``None`` when it is not aloft or stays up; a refusal (never
        left aloft without flight) where the fall can't be decided: on
        untyped or uncertified flight rules.

        *own_die*: the fall's die is left undrawn (``raw_rolls`` empty) for
        the sequence that resolves the fall to request, so the Sojourner
        rolls it in a player-rolled story (``SequenceDice.player_owned``,
        ADR-015b: the fall names the mover as its roller); a
        :class:`.falls.FallGuard` *dice* still checks it before then."""
        from afterworlds.pipeline.rpg.dice import request
        from afterworlds.pipeline.rpg.falls import FallGuard
        from afterworlds.pipeline.rpg.flight import fall_on, flight_rules, staged
        from afterworlds.pipeline.rpg.movement import RulesChanged, fall_request

        if outcome is not None and outcome.status == "refused":
            outcome = None  # a refused move moved nothing: the fall is this Turn's
        if scene.mover is None or not self.aloft(scene, outcome):
            return None
        here = scene if outcome is None else self.scene_after(scene, outcome)
        token = here.truth.token(scene.mover.profile.token_id)
        assert token is not None and token.square is not None  # noqa: S101
        index = character.index
        if index is None:
            return FLIGHT_LOSS_UNREAD
        try:
            # #231 M2 (#267): staying up, like falling, rests on the flight
            # rules; neither is decided on uncertified ones.
            authorities = flight_authorities(character)
        except (AdjudicationRefusal, RulesChanged):
            return FLIGHT_LOSS_UNREAD
        profile = mover.profile
        cause = loss_cause(character, profile)
        if cause is None:
            return None
        try:
            rules = flight_rules(lookup_from_index(index))
        except RulesChanged:
            return FLIGHT_LOSS_UNREAD
        fall, updates = fall_on(
            MapFlight(here.player),
            MapFlight(here.truth),
            token.token_id,
            token.footprint,
            cause=cause,
            fly_after=profile.fly_ft,
            hover_after=profile.hover,
            rules=mover.rules,
            flight=rules,
        )
        if fall is None:
            return None
        if _dead(character):
            # The corpse lands; no damage die, no Prone, no death save.
            fall = replace(fall, expression="", prone=False)
        if fall.expression:
            described = fall_request(fall.depth_ft, mover.roller)
            if own_die:
                if isinstance(dice, FallGuard):
                    dice.check(fall.expression, described)
            else:
                rolled = request(dice, fall.expression, described)
                fall = replace(
                    fall, raw_rolls=tuple(rolled.raw_rolls), total=rolled.chosen
                )
        fall = replace(
            fall, encounter=profile.encounter, flight=tuple(sorted(authorities.items()))
        )
        if outcome is not None:
            # The move came first (the Turn resolves it before the records
            # that brought the flier down): it falls where the move left it,
            # the move kept, both staged on the revision the Turn read.
            return replace(
                outcome,
                updates=(
                    *outcome.updates,
                    *staged(updates, scene.revision.revision),
                ),
                fall=fall,
            )
        square = token.square
        return MoveOutcome(
            token_id=token.token_id,
            status="completed",
            route=(square,),
            travelled=(square,),
            distance_ft=0,
            movement_spent_ft=0,
            final_square=square,
            stopped_by=None,
            refused=None,
            dash=False,
            disengage=False,
            source="flight_lost",
            updates=tuple(staged(updates, here.revision.revision)),
            fall=fall,
        )

    def scene_after(self, scene: SceneTurn, outcome: MoveOutcome) -> SceneTurn:
        """*scene* as *outcome* leaves the map: its updates applied, in
        memory, as the next revision. An outcome that changes nothing leaves
        *scene* as it is, since :meth:`stage` stages no revision for it."""
        updates = self.updates_for(scene, outcome)
        if not updates:
            return scene
        base = scene.revision.revision
        after = apply_all(
            scene.truth, updates, current_revision=base, seed=scene.record.seed
        )
        return replace(
            scene,
            revision=scene.revision.model_copy(
                update={
                    "revision": base + 1,
                    "parent_revision": base,
                    "snapshot": after,
                }
            ),
            player=player_snapshot(after),
            staged_first=(),
            before=None,
        )

    def unreached(
        self, scene: SceneTurn, continuation: MoveContinuation, mover: Mover
    ) -> tuple[str, ...]:
        """The later triggers of a paused move (issue #211 M2b3) the mover
        can't reach from its pause, as it now stands: the Opportunity
        Attacks whose step it could not leave walking on along the rest, and
        the Readies whose square it could not enter (M2c). Their attacks
        never come, so they lapse before any die is drawn.

        *scene* is the map with the mover at the pause; *mover* is priced
        after the attacks so far, with the movement it has spent. This holds
        for every trigger up to the next hit that changes the mover, which
        pauses again and asks this anew."""
        assert scene.intent is not None  # noqa: S101 — a move's scene
        paused = continuation.step_of(continuation.paused_by)
        if paused is None:
            raise ValueError("the paused move names no trigger it paused at")
        rest = tuple(
            coords.parse(t) for t in continuation.travelled[continuation.paused_at :]
        )
        left = reached = 0
        # A move on into a sketched area still steps through the way from
        # its last square, so a pause there leaves that step to walk.
        if len(rest) >= 2 or (rest and scene.intent.coarse_hop is not None):
            _, left, _, reached = self.walk_on(
                replace(
                    scene,
                    intent=replace(
                        scene.intent,
                        route=rest,
                        z_ft=continuation.rest_z() or (),
                    ),
                ),
                ((mover, None, ""),),
                continuation.carried,
            )
        return tuple(
            trigger
            for trigger, step in continuation.triggers
            if trigger != continuation.paused_by
            and step >= paused
            and not happened(trigger, step - continuation.paused_at, left, reached)
        )

    @staticmethod
    def updates_for(scene: SceneTurn, outcome: MoveOutcome) -> list[SpatialUpdate]:
        """The outcome's typed updates plus the squares the party now sees."""
        updates: list[SpatialUpdate] = list(outcome.updates)
        if not updates:
            return updates
        base = scene.revision.revision
        after = apply_all(
            scene.truth, updates, current_revision=base, seed=scene.record.seed
        )
        explored = explored_after(after, base)
        if explored is not None:
            updates.append(explored)
        return updates

    def stage(
        self,
        session: Session,
        scene: SceneTurn,
        outcome: MoveOutcome,
        *,
        turn_id: UUID,
        node_id: UUID | None = None,
        sequence_id: UUID | None = None,
    ) -> Revision | None:
        """Stage the next revision in the Turn's transaction. Raises
        ``UpdateRefused`` when the record moved on since preparation.
        *sequence_id* names the sequence that holds a paused move (ADR-015b
        15b-40)."""
        self.stage_first(
            session, scene, turn_id=turn_id, node_id=node_id, sequence_id=sequence_id
        )
        updates = self.updates_for(scene, outcome)
        if not updates:
            return None
        return store.stage_revision(
            session,
            map_id=scene.record.map_id,
            updates=updates,
            base_revision=scene.revision.revision,
            now=self._clock(),
            turn_id=turn_id,
            node_id=node_id,
            sequence_id=sequence_id,
        )

    def stage_first(
        self,
        session: Session,
        scene: SceneTurn,
        *,
        turn_id: UUID,
        node_id: UUID | None = None,
        sequence_id: UUID | None = None,
    ) -> None:
        """Stage what the Turn's preparation applied in memory ahead of the
        move (an area refined on demand, issue #211 acceptance 15), once: a
        later call on the same scene finds it staged and leaves it. A
        revision of that number holding anything else is an outside edit:
        ``UpdateRefused``, so the stale scene is not used."""
        if not scene.staged_first or scene.before is None:
            return
        if store.current_revision(session, scene.record.map_id) == (
            scene.revision.revision
        ):
            staged = store.revision_hash(
                session, scene.record.map_id, scene.revision.revision
            )
            if staged != content_hash(scene.revision.snapshot):
                raise UpdateRefused(MAP_MOVED_ON)
            return
        store.stage_revision(
            session,
            map_id=scene.record.map_id,
            updates=scene.staged_first,
            base_revision=scene.before.revision,
            now=self._clock(),
            turn_id=turn_id,
            node_id=node_id,
            sequence_id=sequence_id,
        )

    @staticmethod
    def shut(scene: SceneTurn, door_id: str) -> tuple[SceneTurn, SetFeatureState]:
        """*scene* with *door_id* shut, in memory, as the next revision, and
        the update that shuts it (issue #211 M2c: a readied door response).
        Raises ``UpdateRefused`` when the map can't take it."""
        base = scene.revision.revision
        update = SetFeatureState(base_revision=base, feature_id=door_id, state="closed")
        after = apply_all(
            scene.truth, [update], current_revision=base, seed=scene.record.seed
        )
        shut = replace(
            scene,
            revision=scene.revision.model_copy(
                update={
                    "revision": base + 1,
                    "parent_revision": base,
                    "snapshot": after,
                }
            ),
            player=player_snapshot(after),
        )
        return shut, update

    def stage_update(
        self,
        session: Session,
        scene: SceneTurn,
        update: SpatialUpdate,
        *,
        turn_id: UUID,
        node_id: UUID | None = None,
        sequence_id: UUID | None = None,
    ) -> Revision:
        """Stage one typed update on *scene*'s revision in the Turn's
        transaction (issue #211 M2c: a door a readied response shut)."""
        return store.stage_revision(
            session,
            map_id=scene.record.map_id,
            updates=[update],
            base_revision=scene.revision.revision,
            now=self._clock(),
            turn_id=turn_id,
            node_id=node_id,
            sequence_id=sequence_id,
        )

    # -- GameMaster creatures (issue #211 M2b3c1) ------------------------------

    @staticmethod
    def gamemaster_map(scene: SceneTurn) -> str:
        """The map as it truly is, for the GameMaster alone: hidden tokens and
        pits included, and which creature or character each token stands
        for, so a ``creature_move`` can name its mover and squares. Never in
        the ledger the Writer shares."""
        truth = scene.truth
        lines = [
            "[GameMaster map: the scene as it truly is. The party does not know "
            "what it doesn't see; never narrate from this]",
            text_view(truth, label=scene.record.label),
        ]
        for t in truth.tokens:
            hidden = scene.player.token(t.token_id) is None
            lines.append(
                f"token {t.token_id} is {t.ref}, {t.side}"
                + (", unseen by the party" if hidden else "")
            )
        return "\n".join(lines)

    def _reactors(
        self, story_id: UUID, truth: Snapshot, document: TurnCoordination
    ) -> list[tuple[Token, SubjectReference, TurnSubject]]:
        """Every placed token in the encounter's Initiative order, with the
        character or creature it stands for, read for the Turn."""
        encounter = document.encounter
        if encounter is None:
            return []
        order = {e.subject for e in encounter.order}
        placed: list[tuple[Token, SubjectReference]] = []
        for t in truth.tokens:
            kind, _, raw = t.ref.partition(":")
            if kind not in ("character", "creature") or t.square is None:
                continue
            try:
                ref = SubjectReference(kind=kind, subject_id=UUID(raw))  # type: ignore[arg-type]
            except ValueError:
                continue
            if ref in order:
                placed.append((t, ref))
        if not placed:
            return []
        if self._subject_loader is None:
            raise AdjudicationRefusal(
                RefusalKind.MISSING_STATE,
                "no subject reader is wired, so whether a creature's move "
                "provokes an Opportunity Attack cannot be checked",
            )
        load = self._subject_loader
        return [
            (
                t,
                ref,
                load(story_id, SubjectRef(kind=ref.kind, subject_id=ref.subject_id)),  # type: ignore[arg-type]
            )
            for t, ref in placed
        ]

    def creature_planner(self, base: SceneTurn) -> CreatureMovePlanner:
        """Plans the Turn's ``creature_move`` operations on *base*, the map
        after the Sojourner's own move, each on the map the one before it
        leaves. Dice-free; changes nothing (see :mod:`.creature_moves`)."""
        story_id = base.record.story_id

        def plan(
            selection: CreatureMoveSelection,
            creature: TurnCreature | TurnCharacter,
            spent_ft: int,
            document: TurnCoordination,
            before: tuple[CreatureMovePlan, ...],
            *,
            exempt: frozenset[SubjectReference] = frozenset(),
            carried: tuple[int, int] = (0, 0),
            withdraw: bool = False,
        ) -> CreatureMovePlan:
            scene = before[-1].after if before else base
            truth = scene.truth
            # #231 M2 (K-08, A-15): a classed companion moves as the
            # GameMaster's creature does, priced on its own sheet.
            companion = isinstance(creature, TurnCharacter)
            kind: Literal["character", "creature"] = (
                "character" if companion else "creature"
            )
            moving = SubjectReference(kind=kind, subject_id=creature.subject_id)
            token = truth.token_by_ref(f"{kind}:{creature.subject_id}")
            if token is None or token.square is None:
                raise AdjudicationRefusal(
                    RefusalKind.MISSING_STATE,
                    f"{kind} {creature.subject_id} has no token placed on the map",
                )
            if companion and token.side != "party":
                raise AdjudicationRefusal(
                    RefusalKind.INVALID_SELECTION,
                    f"{token.token_id} is not on the party's side, so it is no "
                    "companion's token",
                )
            if not companion and token.side == "party":
                raise AdjudicationRefusal(
                    RefusalKind.INVALID_SELECTION,
                    f"{token.token_id} is on the party's side, so it moves with "
                    "the Sojourner, not as the GameMaster's creature",
                )
            if companion and (selection.entry is not None or selection.aware_of):
                raise AdjudicationRefusal(
                    RefusalKind.INVALID_SELECTION,
                    f"{token.token_id} is a companion: it moves by its own "
                    "Speed and knows what the party sees, so its move names no "
                    "entry and no aware_of",
                )
            if isinstance(creature, TurnCharacter):
                priced = price_character(creature)
                if priced is None:
                    raise AdjudicationRefusal(
                        RefusalKind.MISSING_STATE,
                        f"{token.token_id}'s move can't be priced from its sheet",
                    )
                profile, rules = priced
            else:
                profile, rules = price_creature(creature)
            down, dead = self._bodies(story_id, truth, token.token_id)
            profile = replace(
                profile,
                token_id=token.token_id,
                spent_ft=spent_ft,
                incapacitated=down,
                dead=dead,
            )
            if companion and (
                selection.focus_step or STEPPED in _used(document, moving)
            ):
                # #231 M2 party lane: a companion's paid Step of the Wind
                # doubles its jump for the turn, as the hero's (:meth:`_priced`).
                profile = replace(profile, jump_doubled=True)
            if withdraw:
                # #231 M2 party lane (:mod:`.withdraw`): Cunning Strike's
                # Withdraw, "up to half your Speed", spends none of the turn's
                # movement; a Dash taken for the turn is no part of it.
                profile = replace(
                    profile,
                    walk_ft=profile.walk_ft // 2,
                    swim_ft=profile.swim_ft // 2,
                    climb_ft=profile.climb_ft // 2,
                    fly_ft=profile.fly_ft // 2,
                    spent_ft=0,
                )
            if selection.drag is not None:
                # #231 M2 (grapple lane): the GameMaster's drag, priced and
                # staged in the move (movement.MoverProfile.dragging).
                profile = self._dragging(story_id, scene, profile, creature, selection)
            terms = (
                None
                if selection.entry is None or isinstance(creature, TurnCharacter)
                else committed.terms(creature, selection.entry)
            )
            if terms is not None:
                # Issue #211 M2c3: the entry's own movement, through the
                # spaces its terms allow; *spent_ft* is what it already moved.
                profile = replace(profile, through_footprint=terms.through_footprint)
            known = (
                player_snapshot(truth)
                if companion
                else _creature_knows(truth, selection.aware_of)
            )
            # Dash and Disengage last the rest of the creature's turn, over
            # every leg of its movement; *document* holds this leg's own.
            dashed, disengaged = (
                # Withdraw provokes no Opportunity Attacks, as a Disengage.
                (False, True)
                if withdraw
                else (
                    (False, False)
                    if terms is not None
                    # The entry's own movement is "up to its Speed": a Dash or
                    # Disengage taken for the turn's movement is no part of it.
                    else move_benefits(document, moving)
                )
            )
            route: tuple[Square, ...] = (token.square,)
            for goal in waypoints(selection, token.square):
                route = (*route, *route_through(known, profile, rules, route, goal))
            intent = MoveIntent(
                route=route,
                dash=(selection.dash or dashed) and not withdraw,
                disengage=selection.disengage or disengaged,
                source="withdraw" if withdraw else "gamemaster",
                carried=carried,
            )
            outcome = resolve(
                truth,
                known,
                profile,
                rules,
                intent,
                dice=NoDice(),
                roller=(kind, str(creature.subject_id)),
                revision=scene.revision.revision,
            )
            bumped = outcome.status == "stopped" and (
                outcome.stopped_by or ""
            ).startswith("creature:")
            if not (outcome.status == "completed" or bumped) or (
                not bumped and len(outcome.travelled) < 2
            ):
                why = outcome.refused or outcome.stopped_by or "it goes nowhere"
                raise AdjudicationRefusal(
                    RefusalKind.INVALID_SELECTION,
                    f"{token.token_id}'s route along "
                    f"{' '.join(coords.label(s) for s in route)} is refused: {why}",
                )
            pause: CharacterPause | None = None
            full = outcome
            encounter = document.encounter
            # Disengage, or the entry's terms, spare the move Opportunity
            # Attacks, not a Ready.
            spared = intent.disengage or (
                terms is not None and terms.exempt_from_opportunity_attacks
            )
            holds_ready = encounter is not None and bool(encounter.readied)
            exits: tuple[SubjectReference, ...] = ()
            foe_triggers: tuple[OpportunityTrigger, ...] = ()
            if not spared or holds_ready:
                everyone = self._reactors(story_id, truth, document)
                # #231 M2 (A-17, A-44): a classed companion is the
                # GameMaster's reactor, never offered to the Sojourner. Its
                # Opportunity Attack splits the move at the exit (Owner, 30
                # December 2026): the leg to the edge, the GameMaster's answer,
                # then the rest, which *exempt* names it on.
                party = [
                    r
                    for r in everyone
                    if isinstance(r[2], TurnCharacter)
                    and r[2].zero_hit_point_treatment is not None
                ]
                reactors = [r for r in everyone if r[1] not in exempt]
                characters = [
                    r
                    for r in reactors
                    if isinstance(r[2], TurnCharacter) and r not in party
                ]
                reactors = [r for r in reactors if r not in party]
                if companion:
                    # The same-side skip (K-08): the hero's Reaction and Ready
                    # are on a foe's move, never a companion's.
                    characters = []
                found_pause: tuple[CharacterPause, int] | None = None
                if not spared and party and not companion:
                    exits = self._companion_exits(
                        truth,
                        known,
                        profile,
                        rules,
                        intent,
                        token,
                        full,
                        document,
                        party,
                        exempt,
                        creature,
                    )
                if not spared and isinstance(creature, TurnCharacter):
                    # A-44's mirror: a foe's Opportunity Attack on the
                    # companion splits its move at the exit the same way.
                    exits, foe_triggers = self._foe_exits(
                        truth,
                        known,
                        profile,
                        rules,
                        intent,
                        token,
                        full,
                        document,
                        [r for r in everyone if r not in party],
                        exempt,
                        creature,
                    )
                elif not spared:
                    found = provokers(
                        truth,
                        mover=token,
                        travelled=outcome.travelled,
                        document=document,
                        reactors=[r for r in reactors if r not in characters],
                    )
                    if found:
                        raise AdjudicationRefusal(
                            RefusalKind.UNSUPPORTED_CAPABILITY,
                            f"{token.token_id}'s route leaves the reach of "
                            f"{', '.join(found)}, which could make an "
                            "Opportunity Attack, and that Reaction is not "
                            "executed yet; Disengage, or choose a route that "
                            "stays in reach or never enters it",
                        )
                if not spared:
                    found_pause = (
                        None
                        if isinstance(creature, TurnCharacter)
                        else self._character_pause(
                            truth,
                            known,
                            profile,
                            rules,
                            intent,
                            token,
                            outcome,
                            document,
                            characters,
                            creature,
                        )
                    )
                _creature_readies_met(
                    token,
                    moving,
                    outcome.travelled,
                    document,
                    [r for r in reactors if r not in characters],
                )
                readied = (
                    None
                    if isinstance(creature, TurnCharacter)
                    else self._ready_pause(
                        truth,
                        known,
                        profile,
                        rules,
                        intent,
                        token,
                        outcome,
                        document,
                        characters,
                        creature,
                    )
                )
                if found_pause is not None and readied is not None:
                    raise AdjudicationRefusal(
                        RefusalKind.UNSUPPORTED_CAPABILITY,
                        f"{token.token_id}'s route both leaves "
                        f"{found_pause[0].token_id}'s reach and enters the "
                        "squares of their Ready, and one Reaction offer a "
                        "move is executed yet; choose a route that does one",
                    )
                found_pause = found_pause or readied
                if (
                    found_pause is not None
                    and found_pause[1] < len(outcome.travelled) - 1
                ):
                    # A Ready set off on the route's last square stops
                    # nothing: the move ends there anyway.
                    outcome = resolve(
                        truth,
                        known,
                        profile,
                        rules,
                        intent,
                        dice=NoDice(),
                        roller=(kind, str(creature.subject_id)),
                        revision=scene.revision.revision,
                        stop=(found_pause[1], found_pause[0].trigger_id),
                        on_entry=found_pause[0].kind == "ready",
                    )
                    held_at = found_pause[0].square
                    if outcome.travelled[-1] != held_at:
                        # The interruption point is a square the creature
                        # can't stop in (another creature's space), so the
                        # move would stand back short of the trigger.
                        raise AdjudicationRefusal(
                            RefusalKind.UNSUPPORTED_CAPABILITY,
                            f"{token.token_id}'s move would be interrupted at "
                            f"{coords.label(held_at)}, a space it can't stop "
                            "in, and a Reaction offer there isn't executed "
                            "yet; choose a route that doesn't",
                        )
                if found_pause is not None:
                    # The rest is the declared route, not where this
                    # resolution stopped: an unperceived party member
                    # further on is met when the rest is walked.
                    pause = self._paused_at(
                        truth, found_pause[0], token, outcome, intent.route
                    )
            entered: tuple[Token, ...] = ()
            if terms is not None:
                entered = committed.entered(truth, token, outcome.travelled)
                if pause is not None and len(
                    committed.entered(truth, token, full.travelled)
                ) > len(entered):
                    # Interim (issue #211 M2c3): the effect on a creature
                    # entered after the interruption would be rolled when the
                    # rest of the move is walked, which rolls no die yet.
                    raise AdjudicationRefusal(
                        RefusalKind.UNSUPPORTED_CAPABILITY,
                        f"{token.token_id}'s {terms.entry} would enter a "
                        "creature's space after the Sojourner's Ready "
                        "interrupts it, and that isn't executed yet; choose "
                        "a route that enters every creature before the Ready",
                    )
            if selection.drag is not None and (
                pause is not None or exits or foe_triggers or terms is not None
            ):
                # shortcut: a leg resumed after a Reaction is planned again
                # without the drag; carry it on the rest when that is staged.
                raise AdjudicationRefusal(
                    RefusalKind.UNSUPPORTED_CAPABILITY,
                    f"{token.token_id}'s drag is not carried past a Reaction on "
                    "its route or through a committed entry yet; choose a route "
                    "that triggers none",
                )
            after = self.scene_after(scene, outcome)
            return CreatureMovePlan(
                mover=moving,
                token_id=token.token_id,
                scene=scene,
                outcome=outcome,
                after=after,
                seen_from=scene.player.token(token.token_id) is not None,
                seen_to=after.player.token(token.token_id) is not None,
                pause=pause,
                entry=selection.entry,
                entered=entered,
                exits=exits,
                triggers=foe_triggers,
            )

        def seen_plan(
            selection: CreatureMoveSelection,
            creature: TurnCreature | TurnCharacter,
            spent_ft: int,
            document: TurnCoordination,
            before: tuple[CreatureMovePlan, ...],
            *,
            exempt: frozenset[SubjectReference] = frozenset(),
            carried: tuple[int, int] = (0, 0),
            withdraw: bool = False,
        ) -> CreatureMovePlan:
            try:
                return plan(
                    selection,
                    creature,
                    spent_ft,
                    document,
                    before,
                    exempt=exempt,
                    carried=carried,
                    withdraw=withdraw,
                )
            except AdjudicationRefusal as exc:
                # #231 M1 (AC6): a shown move's refusal reaches the player, so
                # a creature the party doesn't see isn't named, nor its route;
                # detail is on __cause__. A seen creature's is unchanged.
                scene = before[-1].after if before else base
                kind = (
                    "character" if isinstance(creature, TurnCharacter) else "creature"
                )
                token = scene.truth.token_by_ref(f"{kind}:{creature.subject_id}")
                if token is not None and scene.player.token(token.token_id) is not None:
                    raise
                raise AdjudicationRefusal(
                    exc.kind, "the GameMaster's creature move can't be resolved here"
                ) from exc

        # #231 M2 P1-04: forced moves (grapple_moves) plan on the same base.
        seen_plan.base = base  # type: ignore[attr-defined]
        return seen_plan

    def _dragging(
        self,
        story_id: UUID,
        scene: SceneTurn,
        profile: MoverProfile,
        grappler: TurnSubject,
        selection: CreatureMoveSelection,
    ) -> MoverProfile:
        """#231 M2 (grapple lane): *profile* dragging the creature
        *selection* names (:func:`.grapple_moves.dragging`)."""
        from afterworlds.pipeline.rpg import grapple_moves

        assert selection.drag is not None  # noqa: S101 — the caller checked
        if self._subject_loader is None:
            raise AdjudicationRefusal(
                RefusalKind.MISSING_STATE, "the dragged creature can't be read here"
            )
        held = self._subject_loader(story_id, selection.drag)
        return grapple_moves.dragging(  # type: ignore[no-any-return]
            profile, grappler, held, scene.truth
        )

    def _hero_drags(
        self, story_id: UUID, truth: Snapshot, mover: Mover, token_id: str
    ) -> Mover:
        """#231 M2 (grapple lane): the Sojourner's mover dragging the
        creature on *token_id*, their explicit choice on the drawn route.
        Raises :class:`RouteRefused` with a player-safe reason."""
        from afterworlds.pipeline.rpg import grapple_moves

        # Only a token the party sees: a hidden one is never told apart.
        held_token = player_snapshot(truth).token(token_id)
        kind, _, raw = (held_token.ref if held_token is not None else "").partition(":")
        if self._subject_loader is None or kind not in ("character", "creature"):
            raise RouteRefused(DRAG_WHOM)
        rk, rid = mover.roller
        try:
            grappler = self._subject_loader(
                story_id, SubjectRef(kind=rk, subject_id=UUID(rid))  # type: ignore[arg-type]
            )
            held = self._subject_loader(
                story_id, SubjectRef(kind=kind, subject_id=UUID(raw))  # type: ignore[arg-type]
            )
            profile = grapple_moves.dragging(mover.profile, grappler, held, truth)
        except AdjudicationRefusal as exc:
            raise RouteRefused(f"{DRAG_REFUSED}: {exc.detail}") from exc
        except (StateServiceError, LookupError, ValueError) as exc:
            raise RouteRefused(DRAG_WHOM) from exc
        return replace(mover, profile=profile)

    @staticmethod
    def _foe_exits(
        truth: Snapshot,
        known: Snapshot,
        profile: MoverProfile,
        rules: MovementRules,
        intent: MoveIntent,
        mover: Token,
        full: MoveOutcome,
        document: TurnCoordination,
        foes: list[tuple[Token, SubjectReference, TurnSubject]],
        answered: frozenset[SubjectReference],
        companion: TurnCharacter,
    ) -> tuple[tuple[SubjectReference, ...], tuple[OpportunityTrigger, ...]]:
        """#231 M2 (A-44's mirror; split at the exit, Owner 30 December
        2026): the GameMaster's creatures whose reach a companion's whole
        declared route *full* leaves, found as on the Sojourner's own move
        (each reach, sight and light as the route opens doors, Initiative,
        an unspent Reaction). One the GameMaster answered just before this
        leg (*answered*) may be left only at its first step, judged on its
        Reaction as it stood before that answer; any other leaving is refused
        by name, so the GameMaster ends the leg at the edge, answers with the
        creature's ``creature_attack`` on the companion or its
        ``decline_reaction``, and moves on in the next. Returns the answered
        creatures and their triggers at the first step."""
        encounter = document.encounter
        if encounter is None:
            return (), ()
        before = document.model_copy(
            update={
                "encounter": encounter.model_copy(
                    update={
                        "reactions_spent": tuple(
                            r
                            for r in encounter.reactions_spent
                            if r.subject not in answered
                        )
                    }
                )
            }
        )
        walked, _ = planned(truth, known, profile, rules, intent)
        found = opportunity_triggers(
            truth,
            mover_token=mover.token_id,
            mover=companion,
            travelled=full.travelled,
            disengage=False,
            document=before,
            creatures={
                t.token_id: s for t, _, s in foes if isinstance(s, TurnCreature)
            },
            opened=opened_doors(walked),
            surfaces=intent.surfaces,
        )
        exits: list[SubjectReference] = []
        kept: list[OpportunityTrigger] = []
        for trigger in found:
            if trigger.reactor in answered:
                if trigger.step == 0 and trigger.reactor not in exits:
                    exits.append(trigger.reactor)
                    kept.append(trigger)
                    continue
                if trigger.reactor in exits and coordination_spent(
                    document, trigger.reactor
                ):
                    continue  # its answer took its Reaction: nothing more
            edge = coords.label(trigger.square)
            again = " again" if trigger.reactor in exits else ""
            raise AdjudicationRefusal(
                RefusalKind.INVALID_SELECTION,
                f"{mover.token_id}'s route leaves the reach of "
                f"{trigger.token_id}, which could make an Opportunity Attack, at "
                f"{edge}{again}: end this creature_move at {edge}, answer with "
                f"{trigger.token_id}'s creature_attack on the companion "
                f"(reaction_to {offer_for(mover.token_id)!r}) or its "
                "decline_reaction, then move on in the next creature_move; or "
                "Disengage",
            )
        return tuple(exits), tuple(kept)

    @staticmethod
    def _companion_exits(
        truth: Snapshot,
        known: Snapshot,
        profile: MoverProfile,
        rules: MovementRules,
        intent: MoveIntent,
        mover: Token,
        full: MoveOutcome,
        document: TurnCoordination,
        party: list[tuple[Token, SubjectReference, TurnSubject]],
        answered: frozenset[SubjectReference],
        creature: TurnCreature | TurnCharacter,
    ) -> tuple[SubjectReference, ...]:
        """#231 M2 (A-44; split at the exit, Owner 30 December 2026): each
        classed companion whose reach the whole declared route *full* leaves
        where it sees the mover, judged at its longest reach as the
        Sojourner's is. One the GameMaster answered just before this leg
        (*answered*) may be left only as the leg begins, at its first step;
        any other leaving is refused by name, so the GameMaster ends the leg
        at the edge, answers, and moves on in the next. Returns the answered
        companions this leg leaves at its first step. A dark exit refuses, as
        for the Sojourner's; an invisible mover is seen by none. The rest of
        a move the Sojourner's answer paused is in *full*, so it is judged
        here, before any die, never skipped on resume."""
        from afterworlds.ingestion.mechanical.representation import ConditionKind
        from afterworlds.pipeline.rpg.conditions import effective

        assert creature.index is not None  # noqa: S101 — priced above
        if any(
            e.condition is ConditionKind.INVISIBLE
            for e in effective(creature, creature.index)
        ):
            return ()  # 15b-42: the reactor must see the mover
        encounter = document.encounter
        travelled = full.travelled
        if encounter is None or len(travelled) < 2:
            return ()
        order = {e.subject for e in encounter.order}
        walked, _ = planned(truth, known, profile, rules, intent)
        opened = opened_doors(walked)
        # The mover at each square, as high as the move has it (#267).
        path = along(truth, mover, travelled, intent.surfaces)
        out: list[SubjectReference] = []
        for token, ref, subject in party:
            reaches = reaches_of(subject)
            if token.square is None or ref not in order or not reaches:
                continue
            is_answered = ref in answered
            # An answered companion's Reaction is already spent for its answer.
            if not is_answered and not _can_react(document, ref, subject):
                continue
            reach = max(reaches)
            steps: list[int] = []
            gaps = [heights.distance_between_ft(truth, m, token) for m in path]
            for i, (da, db) in enumerate(zip(gaps, gaps[1:], strict=False)):
                if da is None or db is None:
                    raise AdjudicationRefusal(
                        RefusalKind.UNSUPPORTED_CAPABILITY,
                        f"how far {mover.token_id} is from {token.token_id} on "
                        "its route can't be measured, so whether it leaves "
                        "their reach is not judged",
                    )
                if not da <= reach < db:
                    continue
                sees = sees_at(
                    truth,
                    reactor=token,
                    mover=path[i],
                    doors={d for at, d in opened if at <= i},
                )
                if sees is None:
                    raise AdjudicationRefusal(
                        RefusalKind.UNSUPPORTED_CAPABILITY,
                        f"{mover.token_id} leaves {token.token_id}'s reach at "
                        f"{coords.label(travelled[i])}, which is dark: whether "
                        "they see it there turns on senses the accepted "
                        "authority leaves untyped",
                    )
                if sees:
                    steps.append(i)
            if is_answered and steps[:1] == [0]:
                out.append(ref)
                steps = steps[1:]
            if steps:
                edge = coords.label(travelled[steps[0]])
                raise AdjudicationRefusal(
                    RefusalKind.INVALID_SELECTION,
                    f"{mover.token_id}'s route leaves the reach of "
                    f"{token.token_id}, a companion the GameMaster runs, at "
                    f"{edge}{' again' if is_answered else ''}, where it could "
                    f"make an Opportunity Attack: end this creature_move at "
                    f"{edge}, answer with the companion's weapon_attack (the "
                    "companion its actor, reaction_to "
                    f"{offer_for(mover.token_id)!r}) or its decline_reaction, "
                    "then move on in the next creature_move; or Disengage",
                )
        return tuple(out)

    @staticmethod
    def _character_pause(
        truth: Snapshot,
        known: Snapshot,
        profile: MoverProfile,
        rules: MovementRules,
        intent: MoveIntent,
        mover: Token,
        outcome: MoveOutcome,
        document: TurnCoordination,
        characters: list[tuple[Token, SubjectReference, TurnSubject]],
        creature: TurnCreature,
    ) -> tuple[CharacterPause, int] | None:
        """Where the route leaves the reach of the Sojourner's own character,
        who could take an Opportunity Attack (issue #211 M2b3c2, ADR-015b
        15b-42), and the step it leaves from; ``None`` when no such leaving
        is one they could react to. Interim: one character, leaving its
        reach once, judged at its longest reach; a dark interruption point
        refuses, as for a creature reactor."""
        from afterworlds.ingestion.mechanical.representation import ConditionKind
        from afterworlds.pipeline.rpg.conditions import effective

        assert creature.index is not None  # noqa: S101 — priced above
        if any(
            e.condition is ConditionKind.INVISIBLE
            for e in effective(creature, creature.index)
        ):
            return None  # 15b-42: the reactor must see the mover
        left = [
            (r, found)
            for r in characters
            if (
                found := reach_left(
                    truth,
                    mover=mover,
                    travelled=outcome.travelled,
                    document=document,
                    reactor=r,
                )
            )
            is not None
        ]
        if not left:
            return None
        if len(left) > 1 or len(left[0][1][1]) > 1:
            raise AdjudicationRefusal(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"{mover.token_id}'s route leaves a character's reach more than "
                "once, and only one such Opportunity Attack a move is executed "
                "yet; Disengage, or choose a route that leaves it once",
            )
        (reactor, ref, _), (reach, (step,)) = left[0]
        walked, _ = planned(truth, known, profile, rules, intent)
        doors = {d for i, d in opened_doors(walked) if i <= step}
        square = outcome.travelled[step]
        sees = sees_at(
            truth,
            reactor=reactor,
            mover=along(truth, mover, outcome.travelled, intent.surfaces)[step],
            doors=doors,
        )
        if sees is False:
            return None
        if sees is None:
            raise AdjudicationRefusal(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"{mover.token_id} leaves {reactor.token_id}'s reach at "
                f"{coords.label(square)}, which is dark: whether they see it "
                "there turns on senses the accepted authority leaves untyped",
            )
        return (
            CharacterPause(
                trigger_id=trigger_id(reactor.token_id, step, square),
                reactor=ref,
                token_id=reactor.token_id,
                reach_ft=reach,
                square=square,
                distance_ft=0,
                ahead=(),
                doors_opened=len(doors),
            ),
            step,
        )

    @classmethod
    def _ready_pause(
        cls,
        truth: Snapshot,
        known: Snapshot,
        profile: MoverProfile,
        rules: MovementRules,
        intent: MoveIntent,
        mover: Token,
        outcome: MoveOutcome,
        document: TurnCoordination,
        characters: list[tuple[Token, SubjectReference, TurnSubject]],
        creature: TurnCreature,
    ) -> tuple[CharacterPause, int] | None:
        """Where the route first enters the squares the Sojourner's own
        character readied an action for where they can react (issue #211
        M2c, ADR-015b 15b-40 and 15b-43), and the step it enters them at;
        ``None`` when it never does. An entry where they can't react is
        passed over for the next one: their Reaction spent, unable to see
        the creature there, or unable to make the response from where they
        stand (the readied weapon out of reach, the door no longer open or
        out of their reach). A dark entry refuses, as for an Opportunity
        Attack."""
        from afterworlds.ingestion.mechanical.representation import ConditionKind
        from afterworlds.pipeline.rpg.conditions import effective

        encounter = document.encounter
        if encounter is None or not encounter.readied or len(outcome.travelled) < 2:
            return None
        assert creature.index is not None  # noqa: S101 — priced above
        if any(
            e.condition is ConditionKind.INVISIBLE
            for e in effective(creature, creature.index)
        ):
            return None  # the trigger is a circumstance they perceive
        moving = SubjectReference(kind="creature", subject_id=creature.subject_id)
        order = {e.subject for e in encounter.order}
        candidates: list[
            tuple[Token, SubjectReference, TurnSubject, ReadiedAction, list[int]]
        ] = []
        for reactor, ref, subject in characters:
            held = encounter.readied_by(ref)
            if held is None or reactor.square is None or ref not in order:
                continue
            if held.trigger.by is not None and held.trigger.by != moving:
                continue
            if not _can_react(document, ref, subject):
                continue
            entries = entries_into(mover, outcome.travelled, held.trigger.squares)
            if entries:
                candidates.append((reactor, ref, subject, held, entries))
        if not candidates:
            return None
        walked, _ = planned(truth, known, profile, rules, intent)
        opened = opened_doors(walked)
        path = along(truth, mover, outcome.travelled, intent.surfaces)
        hits: list[tuple[CharacterPause, int]] = []
        for reactor, ref, subject, held, entries in candidates:
            for step in entries:
                pause = cls._ready_lands(
                    truth,
                    path[step],
                    outcome.travelled[step],
                    step,
                    # A Ready comes as the creature enters the square,
                    # before any door it opens from there (ADR-015b
                    # 15b-40/43); an Opportunity Attack comes as it leaves.
                    {d for i, d in opened if i < step},
                    reactor,
                    ref,
                    subject,
                    held,
                )
                if pause is not None:
                    hits.append((pause, step))
                    break
        if not hits:
            return None
        if len(hits) > 1:
            raise AdjudicationRefusal(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"{mover.token_id}'s route sets off more than one Ready, and "
                "one Reaction offer a move is executed yet",
            )
        return hits[0]

    @classmethod
    def _ready_lands(
        cls,
        truth: Snapshot,
        mover: Token,
        square: Square,
        step: int,
        doors: set[str],
        reactor: Token,
        ref: SubjectReference,
        subject: TurnSubject,
        held: ReadiedAction,
    ) -> CharacterPause | None:
        """The Ready's pause where *mover*, placed there, enters its squares
        on *square*,
        or ``None`` when the character can't make the response there: they
        don't see the creature, the readied weapon has no ammunition left to
        fire, the creature is beyond the readied melee weapon's reach or the
        ranged weapon's long range, or the door is out of their reach. A dark
        square refuses, once the response could land there (a response that
        can't never turns on senses left untyped)."""
        reach = 0
        response = held.response
        if response.kind == "attack":
            assert response.weapon_item_id is not None  # noqa: S101 — validated
            try:
                if not readied_fires(subject, response.weapon_item_id):
                    return None
                weapon_reach = readied_reach(subject, response.weapon_item_id)
                farthest = (
                    weapon_reach
                    if weapon_reach is not None
                    else readied_range(subject, response.weapon_item_id)
                )
            except LookupError:
                return None
            if farthest is not None:
                gap = heights.distance_between_ft(truth, mover, reactor)
                if gap is None or gap > farthest:
                    return None
            reach = weapon_reach or 0
        else:
            assert response.door_id is not None  # noqa: S101 — validated
            if not cls._can_shut(
                truth, response.door_id, reactor, mover, square, doors
            ):
                return None
        sees = sees_at(
            truth,
            reactor=reactor,
            mover=mover,
            doors=doors,
        )
        if sees is False:
            return None
        if sees is None:
            raise AdjudicationRefusal(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"{mover.token_id} enters the squares {reactor.token_id} "
                f"readied an action for at {coords.label(square)}, which is "
                "dark: whether they see it there turns on senses the accepted "
                "authority leaves untyped",
            )
        return CharacterPause(
            trigger_id=ready_trigger_id(reactor.token_id, step, square),
            reactor=ref,
            token_id=reactor.token_id,
            reach_ft=reach,
            square=square,
            distance_ft=0,
            ahead=(),
            kind="ready",
            readied=held,
            doors_opened=len(doors),
        )

    @staticmethod
    def _can_shut(
        truth: Snapshot,
        door_id: str,
        reactor: Token,
        mover: Token,
        square: Square,
        opened: set[str],
    ) -> bool:
        """Whether *reactor* can shut *door_id* as the mover stands on
        *square* (:func:`~.reactions.can_shut`)."""
        return can_shut(truth, door_id, reactor, mover, square, opened)

    def ready_checker(self, base: SceneTurn) -> Callable[[ReadySelection], None]:
        """Checks a ``ready``'s squares and door on *base*'s map (issue #211
        M2c) before any die: each square is on the map, and the door is a
        door on a grid line. Whether the door is open and in reach is judged
        when the trigger comes."""
        truth = base.truth

        def check(selection: ReadySelection) -> None:
            for label in selection.squares:
                try:
                    square = coords.parse(label)
                except ValueError:
                    square = None
                if square is None or not truth.on_map(square):
                    raise AdjudicationRefusal(
                        RefusalKind.INVALID_SELECTION,
                        f"the Ready names {label!r}, which is not a square of "
                        "the scene's map",
                    )
            if selection.door_id is not None:
                door = truth.feature(selection.door_id)
                if (
                    door is None
                    or door.kind not in ("door", "secret_door")
                    or door.edge is None
                ):
                    raise AdjudicationRefusal(
                        RefusalKind.INVALID_SELECTION,
                        f"the Ready shuts {selection.door_id!r}, which is not a "
                        "door on the scene's map",
                    )

        return check

    def charge_reader(self, base: SceneTurn) -> Callable[
        [
            SubjectReference,
            SubjectReference,
            tuple[str, ...],
            tuple[CreatureMovePlan, ...],
        ],
        int,
    ]:
        """Reads how far an attacker charged its target (issue #211 M2c3,
        ADR-015b 15b-46): the feet of the last straight stretch toward the
        target's token of the route it travelled (see :mod:`.charges`), on
        the map the Turn's creature moves so far leave (*base*'s with none),
        as the planner plans each move. Dice-free; refuses a target with no
        token placed."""

        def read(
            attacker: SubjectReference,
            target: SubjectReference,
            travelled: tuple[str, ...],
            before: tuple[CreatureMovePlan, ...],
        ) -> int:
            truth = (before[-1].after if before else base).truth
            aim = truth.token_by_ref(f"{target.kind}:{target.subject_id}")
            if aim is None or aim.square is None:
                raise AdjudicationRefusal(
                    RefusalKind.MISSING_STATE,
                    f"{target.kind} {target.subject_id} has no token placed on the "
                    "map, so whether the attacker charged it can't be read",
                )
            mover = truth.token_by_ref(f"{attacker.kind}:{attacker.subject_id}")
            footprint = mover.footprint if mover is not None else 1
            try:
                route = tuple(coords.parse(label) for label in travelled)
            except ValueError as exc:
                # #231 M1 (AC6): the squares stay on the cause; they can be an
                # unseen attacker's route.
                raise AdjudicationRefusal(
                    RefusalKind.MISSING_STATE, "the travelled route is unreadable"
                ) from exc
            return straight_toward_ft(route, footprint, tuple(token_squares(aim)))

        return read

    @staticmethod
    def _paused_at(
        truth: Snapshot,
        pause: CharacterPause,
        mover: Token,
        leg: MoveOutcome,
        route: tuple[Square, ...],
    ) -> CharacterPause:
        """*pause* as the move's first leg (*leg*) ends it: on the last square
        inside the reach where the creature fits, with the distance from the
        character to it there and the rest of the route (*route*, every
        square the creature meant to pass) from that square on. The rest is
        intent, walked again on resume (ADR-015b 15b-41), so it runs past
        anything that would have stopped the move further on."""
        reactor = truth.token(pause.token_id)
        assert reactor is not None  # noqa: S101 — found among the reactors
        end = leg.final_square
        at = len(leg.travelled) - 1
        if at >= len(route) or route[at] != end:
            raise AdjudicationRefusal(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"where {mover.token_id} stops at the edge of "
                f"{pause.token_id}'s reach can't be placed on its route",
            )
        there = along(truth, mover, leg.travelled)[-1]
        distance = heights.distance_between_ft(truth, there, reactor)
        if distance is None:
            raise AdjudicationRefusal(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"how far {mover.token_id} stands from {pause.token_id} where "
                "it leaves their reach can't be measured",
            )
        return replace(
            pause,
            square=end,
            distance_ft=distance,
            ahead=route[at:],
        )

    @staticmethod
    def creature_moves_text(plans: tuple[CreatureMovePlan, ...]) -> str | None:
        """The party-safe facts of the Turn's creature moves, for the Writer:
        where each was seen to come from and go, by its label. A move the
        party sees at neither end is left out; ``None`` when none is left."""
        facts: list[dict[str, object]] = []
        for p in plans:
            if not (p.seen_from or p.seen_to):
                continue
            token = p.scene.truth.token(p.token_id)
            assert token is not None  # noqa: S101 — the plan found it
            out = p.outcome
            facts.append(
                {
                    "creature": token.label or token.token_id,
                    "from": coords.label(out.travelled[0]) if p.seen_from else None,
                    "to": coords.label(out.final_square) if p.seen_to else None,
                    "distance_travelled_ft": (
                        out.distance_ft if p.seen_from and p.seen_to else None
                    ),
                    "dash": out.dash,
                    "disengage": out.disengage,
                    # It ran into one of the party it didn't know was there.
                    "stopped_short": out.status == "stopped" and p.pause is None,
                }
            )
            if out.source == "withdraw":
                # #231 M2: Cunning Strike's Withdraw, no Disengage taken.
                facts[-1] |= {"disengage": False, "by": "cunning_strike_withdraw"}
            elif out.source in ("remarkable_athlete", "tactical_shift"):
                # #231 M2 AC3: a Fighter's half-Speed move (.athlete, .withdraw).
                facts[-1] |= {"disengage": False, "by": out.source}
            if p.entry is not None:
                # Issue #211 M2c3: the entry it moved by, and the creatures
                # it went through that the party can see; the effect on
                # them is narrated from its own record.
                facts[-1]["by"] = p.entry
                facts[-1]["went_through"] = [
                    t.label or t.token_id for t in p.entered if not t.hidden
                ]
            if p.pause is not None and p.pause.kind == "ready":
                # Issue #211 M2c: it has come into the squares the
                # Sojourner's character readied an action for, and they
                # decide on it before it goes on: the rest is not narrated
                # yet.
                facts[-1]["entered_your_readied_squares"] = True
            elif p.pause is not None:
                # Issue #211 M2b3c2: it is about to leave the Sojourner's
                # character's reach, and they decide on an Opportunity
                # Attack before it goes on: the rest is not narrated yet.
                facts[-1]["about_to_leave_your_reach"] = True
        if not facts:
            return None
        return json.dumps({"creature_moves": facts}, sort_keys=True)


def _seeing(known: Snapshot, truth: Snapshot, squares: list[Square]) -> Snapshot:
    """*known* with *squares* as the party would see them: a hidden pit's
    square shows its disguise."""
    rows = [list(r) for r in known.terrain]
    for c, r in squares:
        if not truth.on_map((c, r)):
            continue
        pit = truth.pit_at((c, r))
        rows[r][c] = (
            pit.disguise if pit is not None and pit.hidden else truth.char((c, r))
        )
    return known.model_copy(update={"terrain": tuple("".join(r) for r in rows)})


def _creature_knows(truth: Snapshot, aware_of: tuple[str, ...]) -> Snapshot:
    """What a GameMaster creature knows of the scene (Owner, 2026-12-01): its
    own terrain fully, hidden pits included (a hidden door stays a wall, as
    the route query never crosses one), and the party's tokens only where
    the GameMaster says it perceives them (*aware_of*)."""
    party = {t.token_id for t in truth.tokens if t.side == "party"}
    stray = sorted(set(aware_of) - party)
    if stray:
        raise AdjudicationRefusal(
            RefusalKind.INVALID_SELECTION,
            f"aware_of names {', '.join(stray)}, which is no party token on the map",
        )
    tokens = tuple(
        t for t in truth.tokens if t.side != "party" or t.token_id in aware_of
    )
    return truth.model_copy(update={"tokens": tokens})


class _FallAhead(Exception):  # noqa: N818 — a signal, not an error
    """The rest of a paused move reached a fall (issue #211 M2b2)."""


def _route_named(text: str, player: Snapshot, mover: Mover) -> WordsRoute | None:
    """The route *text* names, when it tells of a move. Climbing onto or
    ducking under something is one only for what has a top and an underside:
    climbing onto a table moves no one on the map."""
    if _MOVE_VERBS.search(text):
        return route_from_words(text, player, mover.profile, mover.rules)
    if _CLIMB_VERBS.search(text):
        found = route_from_words(text, player, mover.profile, mover.rules)
        return found if found is not None and found.surfaces else None
    return None


def _surfaces(
    player: Snapshot,
    token: Token,
    route: tuple[Square, ...],
    z_ft: tuple[int, ...] | None,
) -> tuple[tuple[Square, int], ...]:
    """The surfaces a drawn route with heights walks on. One that leaves them
    is a flight, which no rule plays yet, so it is refused, never begun."""
    if z_ft is None:
        return ()
    if len(z_ft) != len(route):
        raise RouteRefused("a route gives a height for each of its squares")
    if z_ft[0] != heights.z_of(player, token):
        raise RouteRefused(NOT_AT_START, coords.label(route[0]))
    chosen: dict[Square, int] = {}
    for i, (s, z) in enumerate(zip(route, z_ft, strict=True)):
        if not i:
            continue
        # From where the choices so far have it: the surface nearest a
        # balcony just left isn't the one nearest the floor.
        level = heights.crossing_heights(player, token, route[: i + 1], chosen)[-1]
        placed = heights.at_height(player, token, s, z)
        if z == level and not heights.is_aloft(player, placed):
            continue
        if player.pit_at(s) is not None and z == level:
            continue  # over a pit it jumps
        on = heights.footholds(player, token_squares(placed))
        if heights.is_aloft(player, placed) or z not in on:
            raise RouteRefused(IN_THE_AIR, coords.label(s))
        chosen[s] = z
    if heights.crossing_heights(player, token, route, chosen) != z_ft:
        raise RouteRefused(ONE_HEIGHT)
    return tuple(chosen.items())


class _NoFallDice:
    """The dice the rest of a paused move walks with: its only roll would be
    a fall's, which stops it short instead (the die is not yet on the
    sequence's ledger, and a retried narration must not roll it again)."""

    def roll(self, expression: str) -> DiceResult:
        raise _FallAhead(expression)


def _holds(scene: SceneTurn, way: tuple[Square, ...]) -> bool:
    """Whether the mover's whole footprint can end where walking *way* leaves
    it in the true scene, on the surfaces the move takes, with no other
    creature there (an ally's space is only passed)."""
    assert scene.mover is not None  # noqa: S101 — a move's scene
    token = scene.truth.token(scene.mover.profile.token_id)
    if token is None:
        return True
    intent = scene.intent
    if intent is not None and intent.z_ft and intent.route[: len(way)] == way:
        z_ft: int | None = intent.z_ft[len(way) - 1]  # #231 M2: the flight's height
    else:
        chosen = dict(intent.surfaces) if intent is not None else {}
        z_ft = heights.crossing_heights(scene.player, token, way, chosen)[-1]
    return (
        footprint_free(
            scene.truth,
            token,
            way[-1],
            sharing=scene.mover.profile.dead,
            z_ft=z_ft,
        )
        is None
    )


FALL_DEFERRED = "deferred:fall"


def _creature_readies_met(
    mover: Token,
    moving: SubjectReference,
    travelled: tuple[Square, ...],
    document: TurnCoordination,
    reactors: list[tuple[Token, SubjectReference, TurnSubject]],
) -> None:
    """Refuse a GameMaster creature's route (or a companion's, #231 M2) that
    enters the squares another creature, on another side, readied an attack
    for (issue #211 M2c): one creature the GameMaster controls reacting to
    another's move is not executed yet, so it is refused rather than passed
    over."""
    encounter = document.encounter
    if encounter is None or not encounter.readied:
        return
    for token, ref, _ in reactors:
        held = encounter.readied_by(ref)
        if held is None or token.side == mover.side:
            continue
        if held.trigger.by is not None and held.trigger.by != moving:
            continue
        if entries_into(mover, travelled, held.trigger.squares):
            raise AdjudicationRefusal(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"{mover.token_id}'s route enters the squares {token.token_id} "
                "readied an attack for, and one creature's Ready set off by "
                "another's move is not executed yet; choose a route that "
                "stays out of them",
            )


def happened(trigger_id: str, at: int, left: int, reached: int) -> bool:
    """Whether the trigger *trigger_id* at index *at* on a paused move's rest
    came, given :meth:`SpatialTurnService.walk_on`'s count of the squares
    the mover left and the square it ended on: an Opportunity Attack as the
    mover leaves its square, a Ready (issue #211 M2c) as it enters it."""
    if trigger_id.startswith(READY_PREFIX):
        return at <= reached
    return at < left


def _steps_along(route: tuple[Square, ...], travelled: tuple[Square, ...]) -> int:
    """How many of *route*'s steps *travelled* took, from its start."""
    same = 0
    for planned_square, square in zip(route, travelled, strict=False):
        if planned_square != square:
            break
        same += 1
    return max(same - 1, 0)


def _cannot_step(scene: SceneTurn) -> str | None:
    """Why the mover can't go on past the first square of *scene*'s route,
    or ``None`` when it can: some part of the route from there is one it
    can walk and leaves that square."""
    outcome = rest_of_move(scene, None)
    if outcome is None:
        return FALL_DEFERRED
    if outcome.refused is not None:
        return OUT_OF_MOVEMENT if outcome.refused == OVER_BUDGET else outcome.refused
    assert scene.intent is not None  # noqa: S101 — rest_of_move needs it
    if _steps_along(scene.intent.route, outcome.travelled) == 0:
        return OUT_OF_MOVEMENT if outcome.stopped_by is None else outcome.stopped_by
    return None


def _pair(carry: tuple[int, ...]) -> tuple[int, int]:
    """``Walk.carry`` as ``MoveIntent.carried``."""
    doors, on_foot = carry if carry else (0, 0)
    return (doors, on_foot)


def hop_data(hop: CoarseHop | None) -> dict[str, Any] | None:
    """*hop* as plain data, for a paused move's continuation (issue #211)."""
    if hop is None:
        return None
    return {
        "via": hop.via,
        "area": hop.area,
        "zone": hop.zone,
        "crossing": coords.label(hop.crossing),
        "passable": hop.passable,
    }


def hop_from(data: dict[str, Any] | None) -> CoarseHop | None:
    """The coarse hop a continuation recorded, or ``None``."""
    if data is None:
        return None
    return CoarseHop(
        via=str(data["via"]),
        area=str(data["area"]),
        zone=str(data["zone"]),
        crossing=coords.parse(str(data["crossing"])),
        passable=bool(data.get("passable", True)),
    )


def rest_of_move(scene: SceneTurn, stop: tuple[int, str] | None) -> MoveOutcome | None:
    """One leg of a paused move's rest, from the mover's square, stopped at
    *stop* (an index on its route, and why) when one is given.

    Interim (issue #211 M2b2): a leg that would fall stops on the square
    before the fall. A leg the mover can no longer walk whole (a hit made
    them crawl, so it costs more than they have left or holds a jump a
    crawl can't make) goes as far as they can: the Sojourner chose to keep
    going, so they go on until the route or their movement stops them."""
    if scene.intent is None or scene.mover is None:
        return None
    mover, intent = scene.mover, scene.intent

    def walk(route: tuple[Square, ...], at: tuple[int, str] | None) -> MoveOutcome:
        return resolve(
            scene.truth,
            scene.player,
            mover.profile,
            mover.rules,
            # Always a prefix of the route: a flight's heights cut with it.
            replace(intent, route=route, z_ft=intent.z_ft[: len(route)]),
            dice=_NoFallDice(),
            roller=mover.roller,
            revision=scene.revision.revision,
            stop=at,
            # A Ready stops the mover as it enters the square (issue #211
            # M2c), before any door it would open from there.
            on_entry=at is not None and at[1].startswith(READY_PREFIX),
        )

    route, at = intent.route, stop
    try:
        outcome = walk(route, at)
    except _FallAhead:
        _, travelled = planned(
            scene.truth, scene.player, mover.profile, mover.rules, intent
        )
        if len(travelled) < 3:
            return None
        return walk(route, (len(travelled) - 2, FALL_DEFERRED))
    if outcome.refused is None:
        return outcome
    # The route was drawn for the mover as it stood before the hit; what the
    # hit changed (more cost, or a step a crawl can't make) cuts it to the
    # longest part they can still walk. A refusal at the start (the mover
    # held in place) leaves no part to walk, and stands.
    why = OUT_OF_MOVEMENT if outcome.refused == OVER_BUDGET else outcome.refused
    for cut in range(len(route) - 1, 1, -1):
        shorter = route[:cut]
        try:
            trimmed = walk(shorter, None if at is None or at[0] >= cut - 1 else at)
        except _FallAhead:
            continue
        if trimmed.refused is None:
            return replace(
                trimmed,
                route=route,
                status="stopped",
                stopped_by=trimmed.stopped_by or why,
            )
    return outcome


def body_state(subject: TurnSubject) -> Literal["dead", "incapacitated"] | None:
    """What *subject*'s space is to another creature's move: ``"dead"``
    when it has died (three failed death saves, or a monster at 0 Hit Points
    that dies), a body the mover may pass and end on, Difficult Terrain;
    ``"incapacitated"`` when it has the Incapacitated condition, recorded or
    implied (Unconscious implies it), or is at 0 Hit Points, a creature the
    mover may pass but not end on (``play.combat › moving_around``). ``None``
    otherwise, or when its conditions can't be read."""
    from afterworlds.ingestion.mechanical.representation import ConditionKind
    from afterworlds.pipeline.rpg.conditions import effective

    state = subject.stored.state
    death, hp = state.death_state, state.hit_points
    if death is not None and death.dead:
        return "dead"
    if hp is not None and hp.current <= 0:
        if isinstance(subject, TurnCreature):
            from afterworlds.pipeline.rpg.damage import possible_conditions

            # A monster dies at 0 Hit Points, unless its Regeneration defers
            # that death to its turn's start (it lies Unconscious until then).
            if not possible_conditions(subject):
                return "dead"
        return "incapacitated"  # Unconscious, or not yet known to be dead
    if subject.index is None:
        return None
    try:
        found = effective(subject, subject.index)
    except AdjudicationRefusal:
        return None
    if any(e.condition is ConditionKind.INCAPACITATED for e in found):
        return "incapacitated"
    return None


#: Reviewed effects that never change Speed (the Sap and Vex masteries;
#: #231 M2: Reckless Attack, which changes attack rolls only).
_NOT_SPEED = frozenset(
    {
        "equipment.weapons.sap",
        "equipment.weapons.vex",
        "classes.barbarian.reckless_attack",
        # #231 M2 everyday: Dodge and Help change no Speed.
        "glossary.dodge",
        "glossary.help",
        # #231 M2 Paladin: Divine Sense and Sacred Weapon change no Speed.
        "classes.paladin.channel_divinity",
        "classes.paladin.oath_of_devotion.sacred_weapon",
    }
)
#: A held grant typed in a shape not executed here (#231 M1): every route of
#: the mover is refused with this player-safe reason.
GRANT_HELD = "a feature that can change this character's Speed is not executable here"
SPEED_UNVALIDATED = (
    "the sheet's recorded Speeds don't match what its sources grant (review the "
    "sheet), so this character's moves can't be priced here"
)
SPEED_OVERRIDDEN = (
    "a house rule changed what this character's Speed comes from, so its moves "
    "can't be priced here"
)
ARMOR_STRENGTH_HELD = (
    "worn armor's Strength requirement is above this character's Strength, and "
    "how it changes Speed is not executable here"
)


def speed_hold(character: TurnCharacter) -> str | None:
    """Why *character*'s moves can't be priced from its sheet (#231 M1):
    a recorded Speed its sources don't grant, or a standing one they grant
    that it omits (AC2 legality), or worn armor whose Strength requirement
    is above its Strength (equipment.md: that rule is prose-bound, untyped)."""
    from afterworlds.ingestion.mechanical.representation import AbilityScore
    from afterworlds.pipeline.rpg import trait_legality
    from afterworlds.pipeline.rpg.capability import AdjudicationRefusal
    from afterworlds.pipeline.rpg.defense import _worn_armor
    from afterworlds.pipeline.rpg.open_increases import ability_score

    index = character.index
    assert index is not None
    state = character.stored.state
    if any(f.path == "speeds" for f in trait_legality.failures(index, state)):
        return SPEED_UNVALIDATED
    minimum = max(
        (f.strength_minimum or 0 for _, f in _worn_armor(character, index)), default=0
    )
    if minimum:
        try:
            strength, _ = ability_score(index, state, AbilityScore.STRENGTH)
        except AdjudicationRefusal as refusal:
            return refusal.detail
        if strength < minimum:
            return ARMOR_STRENGTH_HELD
    return None


def _chosen(character: TurnCharacter) -> frozenset[str]:
    """The invocations *character*'s sheet validly records choosing (Gift of
    the Depths' Swim Speed): never assumed from Warlock levels alone."""
    from afterworlds.pipeline.rpg.invocations import held_invocations

    assert character.index is not None
    return held_invocations(character.index, character.stored.state)


def speed_authorities(character: TurnCharacter) -> dict[str, str]:
    """The certified digests of every record *character*'s priced Speed rests
    on (#231 M1), keyed ``source:<record>``: each recorded Speed's source, each
    held feature or feat typing a ``speed_increase`` or ``speed_grant`` (read
    even where its armor or Shield condition makes it inert), and the worn
    armor whose category and Strength requirement are read. An override of
    one refuses (:func:`.capability.certify_template`)."""
    from afterworlds.ingestion.mechanical.representation import (
        SpeedGrantFact,
        SpeedIncreaseFact,
    )
    from afterworlds.pipeline.rpg.capability import (
        AdjudicationRefusal,
        RefusalKind,
        certify_template,
        require_grant_baseline,
    )
    from afterworlds.pipeline.rpg.defense import _held_features, _worn_armor
    from afterworlds.pipeline.rpg.invocations import (
        _recorded,
        prerequisite_failures,
    )
    from afterworlds.services.dnd5e_state.errors import FailureCode

    index = character.index
    assert index is not None
    # A recorded pick whose reviewed prerequisite can't be judged (stripped,
    # overridden or drifted) fails its guard, which would price the move
    # without its grant: refused, as an override of the grant is.
    for _, failure in prerequisite_failures(index, character.stored.state):
        if failure.code is FailureCode.MISSING_AUTHORITY:
            raise AdjudicationRefusal(
                RefusalKind.INCOMPATIBLE_CERTIFICATION, failure.detail
            )
    # Every invocation the sheet records choosing, validated or not: a house
    # rule on one fails its guard, which would price the move without it.
    picked = {record for _, record in _recorded(character.stored.state)}
    held = _held_features(character, index) | _chosen(character) | picked
    # A held grant an override removed is folded in nowhere and certified by
    # nothing below; the recorded Speeds' own sources are held by legality.
    require_grant_baseline(index, held, ("speed_increase", "speed_grant"))
    keys = {s.source.record_key for s in character.stored.state.speeds or ()}
    keys |= {record for record, _ in _worn_armor(character, index)}
    for key in held:
        record = index.record(key)
        if record is not None and any(
            isinstance(ef.fact, SpeedIncreaseFact | SpeedGrantFact)
            for c in record.components
            for ef in c.facts
        ):
            keys.add(key)
    return {f"source:{k}": certify_template(index, k) for k in sorted(keys)}


#: #231 M2 (#267): player-safe; a flight's rules or its Fly Speed's source
#: is not the certified authority (:func:`flight_authorities`).
FLIGHT_UNCERTIFIED = (
    "flying isn't certified under this rules release, so this flight is not priced"
)


def _dead(character: TurnCharacter) -> bool:
    death = character.stored.state.death_state
    return death is not None and death.dead


#: Size order, and the largest size a token's footprint allows (one square
#: holds a Tiny, Small or Medium creature alike: ``movement._FOOTPRINT_SIZE``).
_SIZE_RANK = {
    "tiny": 0,
    "small": 1,
    "medium": 2,
    "large": 3,
    "huge": 4,
    "gargantuan": 5,
}
_FOOTPRINT_MOST = {1: 2, 2: 3, 3: 4, 4: 5}


def shared_landing_owed(
    scene: SceneTurn, outcome: MoveOutcome, character: TurnCharacter, prone: bool
) -> bool:
    """#231 M2: whether the fall *outcome* stages lands the Sojourner in a
    living creature's space where ``playing-the-game.md:1015`` ("If you
    somehow end a turn in a space with another creature, you have the Prone
    condition ... unless you are Tiny or are of a larger size than the other
    creature") would leave it Prone at its turn's end, which nothing typed
    applies: not dead, not Prone after the fall (*prone*), not Tiny, and not
    provably larger than each creature there. A body is no creature here."""
    mover = scene.mover
    if mover is None or prone or _dead(character):
        return False
    profile = mover.profile
    shared = {
        t
        for u in outcome.updates
        if getattr(u, "token_id", None) == profile.token_id
        for t in getattr(u, "sharing", ())
    } - set(profile.dead)
    mine = _SIZE_RANK.get(str(profile.size))
    if not shared or mine == 0:
        return False
    for token_id in shared:
        token = scene.truth.token(token_id)
        most = 5 if token is None else _FOOTPRINT_MOST.get(token.footprint, 5)
        if mine is None or mine <= most:
            return True
    return False


def loss_cause(character: TurnCharacter, profile: MoverProfile) -> Cause | None:
    """#231 M2 R7: why *character* (priced as *profile*) is no longer held
    up aloft (``glossary.flying``: Incapacitated, Prone, or its Fly Speed 0
    or gone), as :data:`.flight.Cause`; ``None`` while it is."""
    from afterworlds.ingestion.mechanical.representation import ConditionKind
    from afterworlds.pipeline.rpg import species_traits
    from afterworlds.pipeline.rpg.conditions import effective

    if _dead(character):
        # glossary.fly_speed (aloft_until_land_fall_or_die): a dead creature
        # stays aloft no longer, whatever still gives it a Fly Speed or Hover.
        return "flight_ended"
    index = character.index
    held = (
        set() if index is None else {c.condition for c in effective(character, index)}
    )
    if ConditionKind.INCAPACITATED in held:
        return "incapacitated"
    if ConditionKind.PRONE in held:
        return "prone"
    if profile.fly_ft > 0:
        return None
    # A Fly Speed still had but reduced to 0, or none left at all.
    states = character.stored.state.speeds or ()
    had = species_traits.flying(character) or any(
        str(getattr(s.mode, "value", s.mode)) == "fly" for s in states
    )
    return "speed_0" if had else "flight_ended"


def grounds(character: TurnCharacter) -> bool:
    """#231 M2 (ADR-015b 15b-45): whether *character*, aloft, is held up no
    longer (:func:`loss_cause` under the typed rules, as :meth:`aloft_fall`
    decides it: :func:`.flight.flight_loss`), so it falls and the rest of
    its flight lapses. ``False`` where that can't be read: the move asks as
    before, and the fall then refuses where it can't be decided."""
    from afterworlds.pipeline.rpg.flight import flight_loss, flight_rules
    from afterworlds.pipeline.rpg.movement import RulesChanged

    index = character.index
    priced = price_character(character)
    if index is None or priced is None:
        return False
    profile, rules = priced
    cause = loss_cause(character, profile)
    if cause is None:
        return False
    try:
        flight = flight_rules(lookup_from_index(index))
    except RulesChanged:
        return False
    # Any depth: only whether it falls is asked here, not how far.
    return (
        flight_loss(
            z_ft=rules.fall_dice_per_ft,
            surface_ft=0,
            cause=cause,
            fly_after=profile.fly_ft,
            hover_after=profile.hover,
            rules=rules,
            flight=flight,
        )
        is not None
    )


def _marked_aloft(
    scene: SceneTurn,
    travelled: tuple[Square, ...],
    triggers: tuple[OpportunityTrigger, ...],
) -> tuple[OpportunityTrigger, ...]:
    """*triggers*, each marked with whether the flight is aloft at its
    interruption point on the true map (``OpportunityTrigger.aloft``)."""
    assert scene.intent is not None and scene.mover is not None  # noqa: S101
    token = scene.truth.token(scene.mover.profile.token_id)
    if token is None or len(scene.intent.z_ft) < len(travelled):
        return triggers
    path = along(
        scene.truth, token, travelled, scene.intent.surfaces, scene.intent.z_ft
    )
    return tuple(
        replace(
            t,
            aloft=t.step < len(path) and heights.is_aloft(scene.truth, path[t.step]),
        )
        for t in triggers
    )


def flight_authorities(character: TurnCharacter) -> dict[str, str]:
    """#231 M2 (#267): what a Sojourner's flight rests on, certified, keyed as
    a fall's authorities are: the flight rules with the walking procedure
    they ride on (:func:`.capability.certify_flight`), and a standing
    Draconic Flight's species record (:func:`.capability.certify_template`).
    A Fly Speed recorded on the sheet is its source's (:func:`speed_authorities`).
    The typed rules are read too (:func:`.flight.flight_rules`), so a shape
    the runtime doesn't execute refuses here as at a loss. Raises
    ``AdjudicationRefusal`` (a typed-rule change as ``RulesChanged``)."""
    from afterworlds.pipeline.rpg import species_traits
    from afterworlds.pipeline.rpg.capability import certify_flight, certify_template

    index = character.index
    assert index is not None  # noqa: S101 — priced or read above
    out = {"rules:flight": certify_flight(index)["fingerprint"]}
    flight_rules(lookup_from_index(index))
    if species_traits.flying(character):
        record = species_traits.DRACONIC_FLIGHT[0]
        out[f"species:{record}"] = certify_template(index, record)
    return out


def granted_speeds(character: TurnCharacter, profile: MoverProfile) -> MoverProfile:
    """*profile* (the sheet's recorded Speeds) with the C22 typed grants of
    the features and feats *character* holds (#231 M1): each
    ``speed_increase`` whose armor and Shield condition holds now adds to its
    Speed (Fast Movement, Unarmored Movement by Monk level, Roving), then each
    ``speed_grant`` equal to its Speed gives that mode at least that Speed
    (Roving's Climb and Swim, the Thief's Climber). A standing number is the
    sheet's, validated where it is recorded (AC2). A grant with a qualifier
    or condition holds the profile."""
    from afterworlds.ingestion.mechanical.representation import (
        MovementMode,
        SpeedGrantFact,
        SpeedIncreaseFact,
    )
    from afterworlds.models.dnd5e_vocabulary import ArmorCategory
    from afterworlds.pipeline.rpg.defense import _held_features, _worn_armor

    index = character.index
    assert index is not None
    state = character.stored.state
    worn = {ArmorCategory(f.category.value) for _, f in _worn_armor(character, index)}
    shielded = any(
        i.equipped and i.record_key == "equipment.armor.shield" for i in character.items
    )
    levels = {c.class_record_key: c.level for c in state.classes or ()}
    walk, relational = profile.walk_ft, set()
    for key in sorted(_held_features(character, index) | _chosen(character)):
        record = index.record(key)
        for component in record.components if record is not None else ():
            for ef in component.facts:
                fact = ef.fact
                if not isinstance(fact, SpeedIncreaseFact | SpeedGrantFact):
                    continue
                if ef.qualifier is not None or component.applies_when is not None:
                    return replace(profile, held=GRANT_HELD)
                if isinstance(fact, SpeedGrantFact):
                    if fact.equal_to_speed:
                        relational.add(fact.mode)
                    continue
                if worn & set(fact.not_wearing) or (
                    fact.not_wielding_shield and shielded
                ):
                    continue  # "while you aren't wearing ... or wielding a Shield"
                if fact.feet is not None:
                    walk += fact.feet
                    continue
                level = levels.get(".".join(key.split(".")[:2]), 0)
                walk += max(
                    (b.bonus for b in fact.feet_by_level if b.level <= level), default=0
                )
    return replace(
        profile,
        walk_ft=walk,
        climb_ft=max(profile.climb_ft, walk if MovementMode.CLIMB in relational else 0),
        swim_ft=max(profile.swim_ft, walk if MovementMode.SWIM in relational else 0),
    )


#: Second-Story Work's Jumper (#231 M2; ``classes.md``:7074), typed by C28's
#: ``ability_substitution`` (schema 40).
JUMPER = ("classes.rogue.thief.second_story_work", "jumper")


def jumper_typed(index: AuthorityIndex) -> bool:
    """Whether *index* types Jumper exactly once as play applies it: Strength
    to Dexterity for jump distance, ungated. The one gate movement and the
    Thief's level gain (``advancement.HOLD_LIFTED_BY``) both read."""
    from afterworlds.ingestion.mechanical.representation import (
        AbilitySubstitutionFact,
    )
    from afterworlds.pipeline.rpg.recovery import typed_facts

    def plain(value: object) -> str:
        return str(getattr(value, "value", value))

    found = [
        f
        for f in typed_facts(index, *JUMPER, AbilitySubstitutionFact)
        if plain(getattr(f, "from_ability", None)) == "strength"
        and plain(getattr(f, "to_ability", None)) == "dexterity"
        and "jump_distance" in {plain(r) for r in getattr(f, "rolls", ())}
        and getattr(f, "while_gate", None) is None
    ]
    return len(found) == 1


def _jumper(character: TurnCharacter, profile: MoverProfile) -> MoverProfile:
    """*profile* with Jumper applied: ``MoverProfile.strength`` prices only
    jump distances, so with the typed substitution (optional, and a shorter
    jump is always open) the holder jumps on the better of Strength and
    Dexterity. Held by name when the feature is held but not typed under
    this binding: never priced silently from Strength."""
    from afterworlds.pipeline.rpg.saves import _held_keys

    assert character.index is not None  # noqa: S101 - priced above
    if JUMPER[0] not in _held_keys(character, character.index, frozenset({JUMPER[0]})):
        return profile
    scores = character.stored.state.ability_scores
    if not jumper_typed(character.index) or scores is None:
        return replace(
            profile,
            held=(
                "Second-Story Work's Jumper (jump distance from Dexterity) is "
                "not typed under this rules release, so this move is not priced"
            ),
        )
    return replace(profile, strength=max(profile.strength, int(scores.dexterity)))


def price_character(
    character: TurnCharacter,
) -> tuple[MoverProfile, MovementRules] | None:
    """The Sojourner's movement profile and rules from its recorded state and
    exact authority: its Speeds and Strength, limited by its conditions
    (Speed 0, Exhaustion, Prone's crawling). ``None`` when the move can't be
    priced."""
    if character.index is None:
        return None
    profile = profile_from_state(str(character.sheet_id), character.stored.state)
    if profile is None:
        return None
    profile = granted_speeds(character, profile)
    from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind

    try:
        speed_authorities(character)
    except AdjudicationRefusal as refusal:
        overridden = refusal.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION
        profile = replace(
            profile, held=SPEED_OVERRIDDEN if overridden else SPEED_UNVALIDATED
        )
    hold = speed_hold(character) if profile.held is None else None
    if hold is not None:
        profile = replace(profile, held=hold)
    profile = _jumper(character, profile)
    from afterworlds.pipeline.rpg import species_traits

    # #231 M2: a standing Large Form makes the Goliath Large and its Speed
    # 10 feet more, before conditions set or reduce it. A standing Draconic
    # Flight gives a Fly Speed equal to the Speed; only :mod:`.flight` reads
    # it (a walk never flies; a route with heights does, :func:`.flight.flown`).
    if species_traits.flying(character):
        profile = replace(profile, fly_ft=max(profile.fly_ft, profile.walk_ft))
    if _dead(character):
        # aloft_until_land_fall_or_die: a corpse flies with nothing; the
        # standing trait's effect is left to its own end.
        profile = replace(profile, fly_ft=0, hover=False)
    if profile.fly_ft > 0:
        # #231 M2 (#267): a Fly Speed flies only on certified flight rules
        # and source; a walk is unaffected.
        try:
            flight_authorities(character)
        except (AdjudicationRefusal, RulesChanged):
            profile = replace(profile, flight_held=FLIGHT_UNCERTIFIED)
    large = species_traits.size(character)
    if large is not None:
        profile = replace(
            profile,
            size=large.value,
            walk_ft=profile.walk_ft + species_traits.speed_bonus_ft(character),
        )
    limited = under_conditions(profile, character)
    if limited is None:
        return None
    from afterworlds.pipeline.rpg import riders

    if riders.holds(character.stored.state, riders.STEADY_AIM) is not None:
        # #231 M2 martial: Steady Aim's typed Speed 0 to the end of the turn
        # (read with the rule it came from, :func:`.riders.steady_aim`).
        limited = replace(limited, walk_ft=0, swim_ft=0, climb_ft=0, fly_ft=0)
    from afterworlds.pipeline.rpg import hazards
    from afterworlds.pipeline.rpg.mastery import EXECUTED_INSTANCES

    if hazards.speed_zero(character):
        # #231 M2 gear: Caltrops' typed Speed 0 until its typed turn edge.
        limited = replace(limited, walk_ft=0, swim_ft=0, climb_ft=0, fly_ft=0)
    # #231 M2: each typed Frost's Chill, and a typed Slow once.
    cut = species_traits.speed_cut_ft(character)
    if cut:
        limited = species_traits.chilled(limited, cut)
    if any(
        e.source.record_key not in {*_NOT_SPEED, riders.STEADY_AIM}
        # The standing traits read above, and the typed reductions.
        and (e.source.record_key, e.source.component_key) not in species_traits.STANDING
        and not (
            cut is not None
            and (e.source.record_key, e.source.component_key)
            in species_traits.SPEED_CUTS
        )
        # #231 M2 gear: carried light, coatings, Burning, hazards: no Speed.
        and not e.instance_id.startswith(EXECUTED_INSTANCES)
        for e in character.stored.state.active_effects or ()
    ):
        # A spell, feature or item in effect may change Speed (Longstrider,
        # Haste, an untyped Slow), and none is executed here or stated as a
        # typed fact: held, as checks hold an unexecuted effect.
        limited = replace(limited, held=EFFECT_HELD)
    return limited, load_rules(lookup_from_index(character.index))


def mover_from_token_ref(
    ref_prefix: str,
    profile_for: Callable[[UUID], tuple[MoverProfile, MovementRules] | None],
) -> MoverResolver:
    """A resolver that finds the party token whose ``ref`` names the story's
    character (``"character:<sheet id>"``) and prices it from the sheet."""

    def resolve_mover(story_id: UUID, truth: Snapshot) -> Mover | None:
        priced = profile_for(story_id)
        if priced is None:
            return None
        profile, rules = priced
        for t in truth.tokens:
            if t.side == "party" and t.ref == f"{ref_prefix}:{profile.token_id}":
                return Mover(
                    profile=replace(profile, token_id=t.token_id),
                    rules=rules,
                    roller=(ref_prefix, profile.token_id),
                )
        return None

    return resolve_mover


__all__ = [
    "MOVE_REFUSED",
    "NOT_YOUR_TURN",
    "CoordinationReader",
    "DrawnRoute",
    "Mover",
    "MoverResolver",
    "RouteRefused",
    "SceneTurn",
    "SpatialTurnService",
    "body_state",
    "happened",
    "mover_from_token_ref",
    "outcome_text",
    "price_character",
    "rest_of_move",
]
