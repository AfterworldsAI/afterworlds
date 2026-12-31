"""A GameMaster creature's move on the map (issue #211 M2b3c1, ADR-015b
Group 18).

The GameMaster names the creature and the squares its route passes through
(``creature_move``); code does the rest before any die of the Turn:

* the creature is priced from its own template and state: its walking,
  swimming and climbing Speeds and Strength as its stat block prints them,
  its size, and its conditions read through its exact authority (Speed 0,
  Exhaustion, Prone's crawling). A creature whose recorded state changes a
  Speed, or with an effect in force this does not execute, is refused rather
  than guessed;
* the route is filled between the named squares by the same deterministic
  route query a Sojourner's words use, and walked by the same code. The
  creature knows its terrain, hidden pits included, but not where the
  party's members are unless the GameMaster says it has seen, heard or
  scented them (``aware_of``; Owner, 2026-12-01): one it doesn't know of
  stops it where it runs into them. No die is rolled; a route that needs one
  is refused;
* the movement counts against the creature's turn in the encounter (15b-48)
  and Dash or Disengage takes its action (``glossary.dash``,
  ``glossary.disengage``).

A route that leaves the reach of the Sojourner's own character, who could
make an Opportunity Attack, pauses there and asks them (M2b3c2,
:class:`CharacterPause`): the plan's outcome goes as far as the last square
inside that reach, and the rest of the route waits for their answer. A route
that would let any other opposing combatant make one is refused
(:func:`provokers`), unless the creature Disengages. A route that enters the
squares the Sojourner's character readied an action for (M2c) pauses there
the same way, where the creature first enters them. Familiars and summons on
the party's side move with the Sojourner, never as the GameMaster's
creature.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Literal, Protocol
from uuid import UUID

from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    ConditionKind,
    CreatureAbilityScoreFact,
    CreatureSizeFact,
    CreatureSpeedFact,
    MovementMode,
    RangeClass,
    WeaponProperty,
)
from afterworlds.mapper import coords
from afterworlds.mapper.models import Snapshot, Square, Token
from afterworlds.models.dnd5e_state import (
    ReadiedAction,
    SubjectReference,
    TurnCoordination,
)
from afterworlds.models.rpg import CreatureMoveSelection, DiceResult
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.dice import RollRequest
from afterworlds.pipeline.rpg.movement import (
    EFFECT_HELD,
    MovementRules,
    MoveOutcome,
    MoverProfile,
    RulesChanged,
    load_rules,
    lookup_from_index,
    under_conditions,
)
from afterworlds.services.dnd5e_state.coordination import reaction_spent
from afterworlds.services.dnd5e_state.turn import (
    TurnCharacter,
    TurnCreature,
    TurnSubject,
)

if TYPE_CHECKING:
    from afterworlds.pipeline.rpg.reactions import OpportunityTrigger
    from afterworlds.pipeline.rpg.spatial_turn import SceneTurn

__all__ = [
    "CharacterPause",
    "CreatureMovePlan",
    "CreatureMovePlanner",
    "NoDice",
    "price_creature",
    "provokers",
    "reaches_of",
    "readied_fires",
    "readied_range",
    "readied_reach",
    "waypoints",
]

#: Reviewed effects that never change Speed (the Sap and Vex masteries).
#: #231 M2 everyday: Help on its enemy changes no Speed either.
#: #231 M2 martial: nor does Open Hand's Addle (a resisted Stunning Strike's
#: halving is applied in :func:`price_creature`).
_ADDLE = "classes.monk.warrior_of_the_open_hand.open_hand_technique"
_NOT_SPEED = frozenset(
    {
        "equipment.weapons.sap",
        "equipment.weapons.vex",
        "glossary.help",
        _ADDLE,
        # #231 M2 Paladin: a companion's Divine Sense or Sacred Weapon.
        "classes.paladin.channel_divinity",
        "classes.paladin.oath_of_devotion.sacred_weapon",
    }
)
#: The reach of a melee attack that prints none (``glossary.reach``).
_DEFAULT_REACH_FT = 5
#: A melee weapon with the Reach property adds 5 feet (``equipment.weapons.reach``).
_REACH_WEAPON_FT = 10


def _refuse(kind: RefusalKind, detail: str) -> AdjudicationRefusal:
    return AdjudicationRefusal(kind, detail)


@dataclass(frozen=True)
class CharacterPause:
    """Where a creature's route leaves the reach of the Sojourner's own
    character, who could make an Opportunity Attack (issue #211 M2b3c2,
    ADR-015b 15b-40 and 15b-42), or enters the squares their Ready names
    (M2c, 15b-43): checked in code before any die. The move pauses on the
    last square inside that reach, or the first square of the Ready's that
    it enters, and the Sojourner decides."""

    trigger_id: str
    reactor: SubjectReference
    #: The character's token, and the reach whose leaving triggers it: 10
    #: feet when it carries a melee weapon with the Reach property, else 5.
    #: For a readied melee attack, the readied weapon's reach; 0 for any
    #: other readied response.
    token_id: str
    reach_ft: int
    #: The square the move pauses on, and the distance from the character to
    #: the creature there: the attack must reach that far.
    square: Square
    distance_ft: int
    #: The route's squares from the interruption point on (intent, 15b-41).
    ahead: tuple[Square, ...]
    kind: Literal["opportunity_attack", "ready"] = "opportunity_attack"
    #: The Ready the move sets off (``kind`` ``ready``).
    readied: ReadiedAction | None = None
    #: The doors the move opened up to the interruption point.
    doors_opened: int = 0


@dataclass(frozen=True)
class CreatureMovePlan:
    """One ``creature_move`` settled before any die: the scene it walks on
    (the map as the Turn's earlier moves leave it) and its outcome."""

    mover: SubjectReference
    token_id: str
    scene: SceneTurn
    outcome: MoveOutcome
    #: *scene* as the move leaves it: the next creature move walks on it.
    after: SceneTurn
    #: Whether the party sees the creature where it starts, and where it ends.
    seen_from: bool
    seen_to: bool
    #: Set when the route leaves the Sojourner's character's reach (M2b3c2):
    #: *outcome* then goes only as far as the interruption point.
    pause: CharacterPause | None = None
    #: Committed movement (issue #211 M2c3): the entry it moves by, and the
    #: tokens whose spaces *outcome* entered, in order.
    entry: str | None = None
    entered: tuple[Token, ...] = ()
    #: #231 M2 (A-44 and its mirror): the reactors the GameMaster answered
    #: just before this leg whose reach it leaves at its first step: the
    #: companions a creature leaves, or the creatures a companion leaves.
    exits: tuple[SubjectReference, ...] = ()
    #: For a companion's leg, each answered creature's Opportunity Attack
    #: trigger there, against which its ``creature_attack`` is checked.
    triggers: tuple[OpportunityTrigger, ...] = ()


class CreatureMovePlanner(Protocol):
    """Plans one ``creature_move`` (spatial_turn wires it): *creature* read
    for the Turn, *spent_ft* the movement it already spent in its turn,
    *document* the encounter as the Turn's earlier operations leave it and
    *before* the Turn's earlier creature moves. *exempt* are reactors whose
    Opportunity Attack on this move was already decided (the rest of a move
    the Sojourner's answer paused, M2b3c2), and *carried* what that move
    carried at its pause (doors opened, squares on foot). Raises
    :class:`AdjudicationRefusal`; changes nothing."""

    def __call__(
        self,
        selection: CreatureMoveSelection,
        creature: TurnCreature | TurnCharacter,
        spent_ft: int,
        document: TurnCoordination,
        before: tuple[CreatureMovePlan, ...],
        *,
        exempt: frozenset[SubjectReference] = frozenset(),
        carried: tuple[int, int] = (0, 0),
        withdraw: bool = False,
    ) -> CreatureMovePlan: ...


class NoDice:
    """The dice a creature's move walks with: it rolls none. A route whose
    walk asks for a die (a fall) is refused before any die of the Turn."""

    def _refused(self) -> AdjudicationRefusal:
        return _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            "this creature's route needs a die (a fall), and a creature's move "
            "rolls none yet; choose a route that keeps it on its feet",
        )

    def roll(self, expression: str) -> DiceResult:
        raise self._refused()

    def roll_described(self, expression: str, request: RollRequest) -> DiceResult:
        raise self._refused()


def _template_facts(creature: TurnCreature) -> list[object]:
    from afterworlds.pipeline.rpg.defense import facts_of, template

    assert creature.index is not None
    return facts_of(creature.index, template(creature))


def _true_form(fact: CreatureSpeedFact) -> bool:
    """A speed with no condition on when it applies: the creature's true form.

    A form's speeds, a summoned variant's, a spell level's and a
    GameMaster's-choice speed are not priced. ``CreatureState`` records no
    current form, chosen variant, casting level or choice, so the creature is
    priced in its true form, as the stat block's unconditioned Speed line
    prints it. ``hover`` is not a condition and changes no walking price.
    """
    return (
        fact.form is None
        and fact.variant is None
        and fact.minimum_spell_level is None
        and not fact.gamemaster_choice
    )


def price_creature(creature: TurnCreature) -> tuple[MoverProfile, MovementRules]:
    """*creature*'s movement profile and rules from its stat block and state,
    limited by its conditions, or a typed refusal. The token id is filled in
    by the caller."""
    who = f"creature {creature.subject_id}"
    if creature.index is None:
        raise _refuse(RefusalKind.MISSING_AUTHORITY, f"{who} has no authority read")
    if not creature.ready:
        raise _refuse(
            RefusalKind.MISSING_STATE,
            f"{who}'s recorded state is not ready for its binding",
        )
    state = creature.stored.state
    if state.speeds is not None:
        # A recorded Speed differs from the template (a Chain Master's
        # familiar): whether it replaces or adds to the printed one is not
        # executed here.
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{who} records its own Speeds, which a creature's move does not "
            "price yet",
        )
    hp = state.hit_points
    if hp is None:
        raise _refuse(RefusalKind.MISSING_STATE, f"{who} records no Hit Points")
    if hp.current <= 0:
        raise _refuse(RefusalKind.INVALID_SELECTION, f"{who} has 0 Hit Points")
    if any(a.ability is AbilityScore.STRENGTH for a in state.ability_adjustments or ()):
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{who}'s Strength is adjusted, which a creature's jump does not "
            "price yet",
        )
    facts = _template_facts(creature)
    speeds: dict[MovementMode, int] = {}
    hover = False
    for f in facts:
        if isinstance(f, CreatureSpeedFact) and _true_form(f):
            if f.mode in speeds:
                raise _refuse(
                    RefusalKind.MISSING_AUTHORITY,
                    f"{who}'s stat block prints two {f.mode.value} Speeds",
                )
            speeds[f.mode] = f.feet
            hover = hover or (f.mode is MovementMode.FLY and f.hover)
    walk = speeds.get(MovementMode.WALK, 0)
    if walk <= 0:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{who} has no walking Speed, and only walking, climbing and "
            "swimming are priced",
        )
    strength = [
        f
        for f in facts
        if isinstance(f, CreatureAbilityScoreFact)
        and f.ability is AbilityScore.STRENGTH
    ]
    if len(strength) != 1:
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY, f"{who} prints no single Strength row"
        )
    sizes = [s for f in facts if isinstance(f, CreatureSizeFact) for s in f.sizes]
    if len(sizes) != 1:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{who}'s stat block prints no single size",
        )
    profile = MoverProfile(
        token_id=str(creature.subject_id),
        walk_ft=walk,
        strength=strength[0].score,
        size=sizes[0].value,
        swim_ft=speeds.get(MovementMode.SWIM, 0),
        climb_ft=speeds.get(MovementMode.CLIMB, 0),
        fly_ft=speeds.get(MovementMode.FLY, 0),
        hover=hover,
    )
    try:
        limited = under_conditions(profile, creature)
    except RulesChanged as exc:
        raise _refuse(RefusalKind.INCOMPATIBLE_CERTIFICATION, str(exc)) from exc
    if limited is None:
        raise _refuse(
            RefusalKind.MISSING_STATE, f"{who}'s conditions could not be read"
        )
    from afterworlds.pipeline.rpg import martial

    # #231 M2 martial: a resisted Stunning Strike's Advantage changes no
    # Speed, and its "Speed halved" halves each Speed until it ends.
    parts = [martial.stun_part(e) for e in state.active_effects or ()]
    from afterworlds.pipeline.rpg import hazards, species_traits
    from afterworlds.pipeline.rpg.mastery import EXECUTED_INSTANCES

    if hazards.speed_zero(creature):
        # #231 M2 gear: Caltrops' typed Speed 0 until its typed turn edge.
        limited = replace(limited, walk_ft=0, swim_ft=0, climb_ft=0, fly_ft=0)
    if martial.SPEED_HALVED in parts:
        # The SRD states no order for halving and flat reductions. Codex's
        # interpretation (not an Owner ruling), the player-favorable default
        # for a foe: halve first (round down), then subtract, so the party's
        # flat reductions keep their full value (30 -> 15 -> 5 with 10 ft off).
        limited = replace(
            limited,
            walk_ft=limited.walk_ft // 2,
            swim_ft=limited.swim_ft // 2,
            climb_ft=limited.climb_ft // 2,
            fly_ft=limited.fly_ft // 2,
        )
    # #231 M2: each typed Frost's Chill, and a typed Slow once, reduce each
    # Speed by their feet.
    cut = species_traits.speed_cut_ft(creature)
    if cut:
        limited = species_traits.chilled(limited, cut)
    if any(
        e.source.record_key not in _NOT_SPEED
        and not (
            cut is not None
            and (e.source.record_key, e.source.component_key)
            in species_traits.SPEED_CUTS
        )
        and part not in (martial.SPEED_HALVED, martial.NEXT_ATTACK_ADVANTAGE)
        # #231 M2 gear: carried light, coatings, Burning, hazards: no Speed.
        and not e.instance_id.startswith(EXECUTED_INSTANCES)
        for e, part in zip(state.active_effects or (), parts, strict=True)
    ):
        # A spell or feature in effect may change Speed and is not executed.
        limited = replace(limited, held=EFFECT_HELD)
    return limited, load_rules(lookup_from_index(creature.index))


def waypoints(selection: CreatureMoveSelection, start: Square) -> tuple[Square, ...]:
    """The squares the GameMaster names, parsed; the creature's own square
    may lead them."""
    try:
        named = tuple(coords.parse(label) for label in selection.route)
    except ValueError as exc:
        raise _refuse(RefusalKind.INVALID_SELECTION, str(exc)) from exc
    if named and named[0] == start:
        named = named[1:]
    if not named:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "the route names no square beyond where the creature stands",
        )
    return named


def _has(subject: TurnSubject, kind: ConditionKind) -> bool:
    from afterworlds.pipeline.rpg.conditions import effective

    assert subject.index is not None
    return any(e.condition is kind for e in effective(subject, subject.index))


def reaches_of(subject: TurnSubject) -> tuple[int, ...]:
    """Every distinct reach an Opportunity Attack of *subject* could have,
    shortest first, or none (a familiar, a creature with no executable melee
    attack). A creature's are its eligible attacks' reaches (15b-42: leaving
    any of them provokes). A character always has an Unarmed Strike's 5 feet,
    and 10 when it carries a melee weapon with the Reach property, since which
    weapon it holds is stated per attack."""
    if isinstance(subject, TurnCreature):
        from afterworlds.pipeline.rpg.reactions import eligible_reaches

        return tuple(sorted(set(eligible_reaches(subject))))
    from afterworlds.pipeline.rpg.attacks import _weapon

    assert subject.index is not None
    reaches = {_DEFAULT_REACH_FT}
    for item in subject.items:
        if not item.record_key.startswith("equipment.weapons."):
            continue
        try:
            weapon = _weapon(subject.index, item)
        except AdjudicationRefusal:
            continue
        if (
            weapon.range_class is RangeClass.MELEE
            and WeaponProperty.REACH in weapon.properties
        ):
            reaches.add(_REACH_WEAPON_FT)
    return tuple(sorted(reaches))


def readied_reach(subject: TurnSubject, weapon_item_id: UUID) -> int | None:
    """The reach of a readied attack's weapon (issue #211 M2c): 5 feet, or 10
    for a melee weapon with the Reach property; ``None`` for a ranged weapon,
    which reaches as far as its range band says. Raises :class:`LookupError`
    when *subject* no longer carries it as a weapon."""
    from afterworlds.pipeline.rpg.attacks import _weapon

    item = next((i for i in subject.items if i.item_id == weapon_item_id), None)
    if item is None or subject.index is None:
        raise LookupError("the readied weapon is not carried")
    try:
        weapon = _weapon(subject.index, item)
    except AdjudicationRefusal as exc:
        raise LookupError("the readied item is not a weapon") from exc
    if weapon.range_class is not RangeClass.MELEE:
        return None
    if WeaponProperty.REACH in weapon.properties:
        return _REACH_WEAPON_FT
    return _DEFAULT_REACH_FT


def readied_fires(subject: TurnSubject, weapon_item_id: UUID) -> bool:
    """Whether a readied attack with the weapon can be made now (issue #211
    M2c): a character holding ammunition it fires, with one left, for a
    weapon that needs it. Raises :class:`LookupError` as
    :func:`readied_reach` does."""
    from afterworlds.pipeline.rpg.attacks import ammunition_held

    item = next((i for i in subject.items if i.item_id == weapon_item_id), None)
    if item is None or subject.index is None:
        raise LookupError("the readied weapon is not carried")
    if not isinstance(subject, TurnCharacter):
        return True
    try:
        return ammunition_held(subject, item)
    except AdjudicationRefusal as exc:
        raise LookupError("the readied item is not a weapon") from exc


def readied_range(subject: TurnSubject, weapon_item_id: UUID) -> int | None:
    """How far a readied ranged weapon's attack can land (issue #211 M2c):
    its long range, where the range rule allows no attack beyond long range;
    ``None`` for a melee weapon, or when either isn't typed (the attack's own
    checks then judge it). Raises :class:`LookupError` as
    :func:`readied_reach` does."""
    from afterworlds.ingestion.mechanical.representation import RangeBandRuleFact
    from afterworlds.pipeline.rpg.attacks import _weapon
    from afterworlds.pipeline.rpg.defense import facts_of

    item = next((i for i in subject.items if i.item_id == weapon_item_id), None)
    if item is None or subject.index is None:
        raise LookupError("the readied weapon is not carried")
    try:
        weapon = _weapon(subject.index, item)
    except AdjudicationRefusal as exc:
        raise LookupError("the readied item is not a weapon") from exc
    if weapon.range_class is RangeClass.MELEE:
        return None
    bands = [
        f
        for f in facts_of(subject.index, "equipment.weapons.range", "range")
        if isinstance(f, RangeBandRuleFact)
    ]
    if len(bands) != 1 or bands[0].beyond_long.value != "cannot_attack":
        return None
    longs = [
        feet
        for fact in weapon.properties.values()
        for feet in (fact.ammunition_range_long_feet, fact.thrown_range_long_feet)
        if feet is not None
    ]
    return max(longs) if longs else None


def _can_react(
    document: TurnCoordination, ref: SubjectReference, subject: TurnSubject
) -> bool:
    """Whether *subject* could take an Opportunity Attack now (15b-42): its
    Reaction unspent, not dead, at 0 Hit Points, Incapacitated or Blinded.
    A spent Reaction the record can't keep (#231 M1: a Hydra's extra ones, a
    Marilith's renewed on a later turn) still counts, so a route it might
    provoke on is refused, not silently passed."""
    if reaction_spent(document, ref):
        from afterworlds.pipeline.rpg.reactions import may_still_react

        if not (
            isinstance(subject, TurnCreature)
            and may_still_react(document, ref, subject)
        ):
            return False
    death = subject.stored.state.death_state
    if death is not None and death.dead:
        return False
    hp = subject.stored.state.hit_points
    if hp is not None and hp.current <= 0:
        return False  # unconscious or dying: Incapacitated
    # #231 M2 martial: Open Hand's Addle, until the start of its next turn.
    if any(
        e.source.record_key == _ADDLE for e in subject.stored.state.active_effects or ()
    ):
        return False
    return not (
        _has(subject, ConditionKind.INCAPACITATED)
        or _has(subject, ConditionKind.BLINDED)
    )


def reach_left(
    snap: Snapshot,
    *,
    mover: Token,
    travelled: tuple[Square, ...],
    document: TurnCoordination,
    reactor: tuple[Token, SubjectReference, TurnSubject],
) -> tuple[int, tuple[int, ...]] | None:
    """For the Sojourner's own character (issue #211 M2b3c2): its longest
    reach and every step of *travelled* that leaves it, or ``None`` when it
    can't react now or the move never leaves it. A gap that can't be
    measured refuses."""
    from afterworlds.mapper.heights import distance_between_ft
    from afterworlds.pipeline.rpg.reactions import along

    token, ref, subject = reactor
    encounter = document.encounter
    if encounter is None or len(travelled) < 2 or token.square is None:
        return None
    if ref not in {e.subject for e in encounter.order}:
        return None
    if not _can_react(document, ref, subject):
        return None
    reach = max(reaches_of(subject))
    steps: list[int] = []
    gaps = [distance_between_ft(snap, m, token) for m in along(snap, mover, travelled)]
    for i, (da, db) in enumerate(zip(gaps, gaps[1:], strict=False)):
        if da is None or db is None:
            raise _refuse(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"how far {mover.token_id} is from {token.token_id} on its "
                "route can't be measured, so whether it leaves their reach "
                "is not judged",
            )
        if da <= reach < db:
            steps.append(i)
    return (reach, tuple(steps)) if steps else None


def provokers(
    snap: Snapshot,
    *,
    mover: Token,
    travelled: tuple[Square, ...],
    document: TurnCoordination,
    reactors: Iterable[tuple[Token, SubjectReference, TurnSubject]],
) -> list[str]:
    """The tokens among *reactors* whose reach the move along *travelled*
    leaves (any one of its reaches, 15b-42): each is in the encounter's
    Initiative order, on another side,
    with its Reaction unspent, not dead, Incapacitated or Blinded, and has a
    melee reach. Sight is not judged: a route that might provoke is refused,
    never guessed through."""
    from afterworlds.pipeline.rpg.reactions import along, leaves_reach

    encounter = document.encounter
    if encounter is None or len(travelled) < 2:
        return []
    order = {e.subject for e in encounter.order}
    out: list[str] = []
    path = along(snap, mover, travelled)
    for token, ref, subject in reactors:
        if token.token_id == mover.token_id or token.side == mover.side:
            continue
        if token.square is None or ref not in order:
            continue
        if not _can_react(document, ref, subject):
            continue
        if any(leaves_reach(snap, path, token, reach) for reach in reaches_of(subject)):
            out.append(token.token_id)
    return out
