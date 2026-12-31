"""Active species traits — CRD Issue 15d (#231) M2, hero lane.

Dragonborn Breath Weapon and Draconic Flight, Goliath Giant Ancestry and
Large Form, Orc Adrenaline Rush (``character-origins.md``:152-160, :261-275,
:317-319). Every rule here is a schema 40 / C28 fact read by landed class
(:func:`.recovery.typed_facts`).
On a binding that types none (C27) each reader returns ``None`` and its
caller keeps the refusal it had before any die. There is no product
fallback.

* **Uses** (``uses_by_proficiency_bonus`` / ``uses_until_rest``): one
  ``usage_counters`` entry per trait, id ``record/component``, created at its
  first use as the Orc's Relentless Endurance is (:mod:`.orc`). Its maximum
  is the typed count, recomputed on every read: Proficiency Bonus uses grow
  from 2 to 3 at level 5 and a stored 2 is never a refusal. A finished typed
  rest restores it (:func:`rest_reset`).
* **Activation** (``species_activation``): ``species_trait`` starts Draconic
  Flight or Large Form (from the typed character level, at the typed
  ``action_economy`` cost) as an :class:`ActiveEffect` lasting the typed
  span. The GameMaster attests its elapsed game time as Rage's (``elapsed``:
  total seconds, never derived from rounds); it ends at the span, when the
  player ends it (``end``, no action), or, for Flight, when the character
  has the Incapacitated condition (:func:`ended_by`).
* **Adrenaline Rush** (``bonus_action_grant`` + ``species_activation
  {takes glossary.dash, temporary_hit_points_proficiency_bonus}``): elected
  by ``species_trait adrenaline_rush``: the Bonus Action, one use, the Dash
  action taken this turn (a move's Dash after it costs nothing again,
  :func:`.economy.movement_actions`) and Temporary Hit Points equal to the
  Proficiency Bonus (keep-or-take asked as Dark One's Blessing's).
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, replace
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any, Literal

from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    ActionCost,
    ActionEconomyFact,
    AncestryBenefitFact,
    AreaSaveAttackFact,
    BonusActionGrantFact,
    ConditionKind,
    CreatureSize,
    DamageModificationFact,
    DamageType,
    DurationKind,
    MagicalEffectFact,
    RestKind,
    SpeciesActivationFact,
    TimeUnit,
    TraitChoiceFact,
    UsesByProficiencyBonusFact,
    UsesUntilRestFact,
)
from afterworlds.models.dnd5e_state import (
    ActiveEffect,
    ConditionInstance,
    Dnd5eCharacterState,
    EffectEnd,
    GrantSource,
    SubjectReference,
    TurnCoordination,
    UsageCounter,
    VocabularyChoice,
)
from afterworlds.models.enums import ConditionVisibility, RollVisibility
from afterworlds.models.rpg import RollProposal, SheetEffect
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    Operation,
    RefusalKind,
    certify,
    certify_template,
)
from afterworlds.pipeline.rpg.defense import facts_of
from afterworlds.pipeline.rpg.dice import DecisionOption, DecisionRequest, decide
from afterworlds.pipeline.rpg.ids import new_id
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.turn import (
    TurnCharacter,
    TurnSubject,
    with_effects,
)

if TYPE_CHECKING:  # movement imports this module's importers at load
    from afterworlds.pipeline.rpg.movement import MoverProfile

__all__ = [
    "ADRENALINE_RUSH",
    "BREATH_WEAPON",
    "DRACONIC_FLIGHT",
    "GIANT_ANCESTRY",
    "LARGE_FORM",
    "RECORDS",
    "activation",
    "check_advantage",
    "ended_by",
    "kept_through",
    "rest_reset",
    "size",
    "speed_bonus_ft",
    "spend",
    "standing",
    "take",
    "uses",
]


def typed_facts[F](
    index: AuthorityIndex, record: str, component: str, kind: type[F]
) -> list[F]:
    """:func:`.recovery.typed_facts`, imported at call: recovery imports this
    module's importers (lifecycle, checks) at load."""
    from afterworlds.pipeline.rpg.recovery import typed_facts as read

    return read(index, record, component, kind)


DRAGONBORN = "character_origins.dragonborn"
GOLIATH = "character_origins.goliath"
ORC = "character_origins.orc"
Trait = tuple[str, str]
BREATH_WEAPON: Trait = (DRAGONBORN, "breath_weapon")
DRACONIC_FLIGHT: Trait = (DRAGONBORN, "draconic_flight")
GIANT_ANCESTRY: Trait = (GOLIATH, "giant_ancestry")
LARGE_FORM: Trait = (GOLIATH, "large_form")
ADRENALINE_RUSH: Trait = (ORC, "adrenaline_rush")
DWARF = "character_origins.dwarf"
STONECUNNING: Trait = (DWARF, "stonecunning")
NAMES: dict[Trait, str] = {
    STONECUNNING: "Stonecunning",
    BREATH_WEAPON: "Breath Weapon",
    DRACONIC_FLIGHT: "Draconic Flight",
    GIANT_ANCESTRY: "Giant Ancestry",
    LARGE_FORM: "Large Form",
    ADRENALINE_RUSH: "Adrenaline Rush",
}
#: The species records whose standing effects this module executes (so the
#: check, attack and save contributor holds pass them; :mod:`.mastery`).
#: Stonecunning's Tremorsense changes no executed roll: no sense is modelled,
#: and every attack that turns on sight refuses (:func:`.attacks._conditions`).
RECORDS = frozenset({DRAGONBORN, GOLIATH, DWARF})
#: The traits recorded as a standing :class:`ActiveEffect` of their holder.
STANDING: frozenset[Trait] = frozenset({DRACONIC_FLIGHT, LARGE_FORM, STONECUNNING})
_COUNTERS = {f"{r}/{c}": (r, c) for r, c in NAMES}
#: The traits ``species_trait`` names, by selector.
_SELECTED: dict[str, Trait] = {
    "draconic_flight": DRACONIC_FLIGHT,
    "large_form": LARGE_FORM,
    "adrenaline_rush": ADRENALINE_RUSH,
    "stonecunning": STONECUNNING,
    # Giant Ancestry's Cloud's Jaunt: its use, its own Bonus Action (C28 row).
    "clouds_jaunt": GIANT_ANCESTRY,
}
JAUNT = "clouds_jaunt"
#: Refused on a map scene before anything is spent (:func:`refuse_on_map`).
FLIGHT_UNBOUND = (
    "flying isn't on the map yet: Draconic Flight started on a map scene would "
    "spend its Bonus Action and a use for no flight; nothing was written"
)
JAUNT_ON_MAP = (
    "teleporting isn't on the map yet: Cloud's Jaunt on a map scene would spend "
    "its Bonus Action and a use with no move; nothing was written"
)
LARGE_ON_MAP = (
    "growing isn't on the map yet: Large Form on a map scene would spend its "
    "Bonus Action and its use while your token stays its old size; nothing was "
    "written"
)
_SECONDS = {TimeUnit.MINUTE.value: 60, TimeUnit.HOUR.value: 3600}
_NO_STACKING = "play.damage_and_healing/no_stacking_temporary"
TAKE, KEEP = "adrenaline_rush", "keep_temporary_hit_points"


def _refuse(kind: RefusalKind, detail: str) -> AdjudicationRefusal:
    return AdjudicationRefusal(kind, detail)


def _value(v: object) -> str:
    return str(getattr(v, "value", v))


def _shape(trait: Trait) -> AdjudicationRefusal:
    return _refuse(
        RefusalKind.UNSUPPORTED_CAPABILITY,
        f"{trait[0]}/{trait[1]} is typed in a shape not executed here",
    )


def holds(state: Dnd5eCharacterState, trait: Trait) -> bool:
    """Whether *state*'s species is the trait's."""
    return state.species is not None and state.species.record_key == trait[0]


def character_level(state: Dnd5eCharacterState) -> int:
    return sum(c.level for c in state.classes or ())


def proficiency(index: AuthorityIndex, state: Dnd5eCharacterState) -> int:
    from afterworlds.pipeline.rpg.checks import proficiency_bonus

    return proficiency_bonus(index, max(1, character_level(state)))


def _kind(subject: TurnSubject) -> Literal["character", "creature"]:
    from afterworlds.services.dnd5e_state.turn import TurnCreature

    return "creature" if isinstance(subject, TurnCreature) else "character"


def _ref(character: TurnSubject) -> SubjectReference:
    return SubjectReference(kind="character", subject_id=character.subject_id)


def _effect(
    character: TurnSubject, target: str, operation: str, value: object
) -> SheetEffect:
    return SheetEffect(
        target=target,
        operation=operation,  # type: ignore[arg-type]
        value_json=value if isinstance(value, str) else json.dumps(value),
        subject_kind="character",
        subject_id=character.subject_id,
    )


# ---------------------------------------------------------------------------
# Limited uses
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Uses:
    """A trait's typed limited uses at the holder's level."""

    trait: Trait
    maximum: int
    regained_on: frozenset[str]
    authority: str

    @property
    def counter_id(self) -> str:
        return f"{self.trait[0]}/{self.trait[1]}"


def _rests(index: AuthorityIndex, trait: Trait) -> tuple[Any, frozenset[str]] | None:
    """The trait's one typed use fact and its regaining rests, or ``None``."""
    found = [
        *typed_facts(index, *trait, UsesByProficiencyBonusFact),
        *typed_facts(index, *trait, UsesUntilRestFact),
    ]
    if not found:
        return None
    if len(found) != 1:
        raise _shape(trait)
    rests = frozenset(_value(r) for r in getattr(found[0], "regained_on_finishing", ()))
    if not rests:
        raise _shape(trait)
    return found[0], rests


def uses(
    index: AuthorityIndex, state: Dnd5eCharacterState, trait: Trait
) -> Uses | None:
    """*trait*'s typed uses for *state*, or ``None`` while untyped."""
    found = _rests(index, trait)
    if found is None:
        return None
    fact, rests = found
    if isinstance(fact, UsesByProficiencyBonusFact):
        maximum = proficiency(index, state)
    else:
        maximum = getattr(fact, "uses", 0)
    if not isinstance(maximum, int) or maximum < 1:
        raise _shape(trait)
    return Uses(trait, maximum, rests, certify_template(index, trait[0]))


def _blank(found: Uses) -> UsageCounter:
    record, component = found.trait
    return UsageCounter(
        counter_id=found.counter_id,
        source=GrantSource(record_key=record, component_key=component),
        maximum=found.maximum,
        expended=0,
    )


def counter(state: Dnd5eCharacterState, found: Uses) -> UsageCounter:
    """The trait's counter at its current maximum, or a blank one before its
    first use. One stored in another shape refuses."""
    stored = [c for c in state.usage_counters or () if c.counter_id == found.counter_id]
    if not stored:
        return _blank(found)
    if (
        len(stored) != 1
        or stored[0].model_copy(update={"expended": 0, "maximum": found.maximum})
        != _blank(found)
        or stored[0].expended > found.maximum
    ):
        raise _refuse(
            RefusalKind.MISSING_STATE,
            f"the stored counter {found.counter_id!r} is not one this runtime "
            "records",
        )
    return stored[0].model_copy(update={"maximum": found.maximum})


def spend(
    character: TurnCharacter, trait: Trait
) -> tuple[SheetEffect, dict[str, object]]:
    """One use of *trait* expended (an absolute counter write), or a refusal
    before any effect: untyped, unrecorded counters, or none left."""
    index = character.index
    if index is None:
        raise _refuse(RefusalKind.MISSING_AUTHORITY, "the binding was not resolved")
    state = character.stored.state
    found = uses(index, state, trait)
    if found is None:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{trait[0]}/{trait[1]} types no limited uses under this rules release; "
            "nothing was written",
        )
    if state.usage_counters is None:
        raise _refuse(
            RefusalKind.MISSING_STATE,
            f"the character records no usage counters, where a use of "
            f"{NAMES[trait]} is recorded",
        )
    held = counter(state, found)
    if held.expended >= found.maximum:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"no use of {NAMES[trait]} is left ({held.expended} of "
            f"{found.maximum} expended)",
        )
    spent = held.model_copy(update={"expended": held.expended + 1})
    return _effect(character, "usage_counter", "set", spent.model_dump(mode="json")), {
        "uses_before": found.maximum - held.expended,
        "uses_after": found.maximum - spent.expended,
        "authorities": {f"species:{trait[0]}": found.authority},
    }


def rest_reset(
    index: AuthorityIndex, held: UsageCounter, kind: RestKind
) -> tuple[UsageCounter | None, dict[str, str]] | None:
    """What finishing *kind* does to a species trait's counter: restored on
    a typed rest, kept otherwise. ``None`` for another counter, or while the
    trait is untyped (the rest then refuses the expended use as untyped)."""
    trait = _COUNTERS.get(held.counter_id)
    if trait is None:
        return None
    found = _rests(index, trait)
    if found is None:
        return None
    after = held.model_copy(update={"expended": 0}) if kind.value in found[1] else None
    return after, {f"species:{trait[0]}": certify_template(index, trait[0])}


# ---------------------------------------------------------------------------
# Activation: Draconic Flight, Large Form, Adrenaline Rush
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Activation:
    """A trait's typed activation."""

    trait: Trait
    fact: Any
    #: The typed activation cost (``action_economy``); ``None``: untyped.
    cost: ActionCost | None
    #: The typed span in seconds; ``None``: no span (Adrenaline Rush).
    lasts_seconds: int | None


def activation(index: AuthorityIndex, trait: Trait) -> Activation | None:
    """*trait*'s typed ``species_activation``, or ``None`` while untyped."""
    found = typed_facts(index, *trait, SpeciesActivationFact)
    if not found:
        return None
    if len(found) != 1:
        raise _shape(trait)
    fact = found[0]
    costs = [f for f in facts_of(index, *trait) if isinstance(f, ActionEconomyFact)]
    lasts = getattr(fact, "lasts", None)
    seconds = None
    if lasts is not None:
        unit = _SECONDS.get(_value(getattr(lasts, "unit", None)))
        amount = getattr(lasts, "amount", None)
        if unit is None or not isinstance(amount, int) or amount < 1:
            raise _shape(trait)
        if getattr(lasts, "or_until", None) is not None:
            raise _shape(trait)
        seconds = amount * unit
    return Activation(trait, fact, costs[0].cost if len(costs) == 1 else None, seconds)


def held(index: AuthorityIndex, trait: Trait) -> str | None:
    """Why ``species_trait`` cannot start *trait* under *index*, or ``None``
    when it can (the gain message, :func:`.advancement.species_grants`)."""
    if trait not in _SELECTED.values():
        return "no operation uses it yet"
    act = activation(index, trait)
    if act is None or _rests(index, trait) is None:
        return "it is not typed under this rules release"
    if trait != ADRENALINE_RUSH and act.cost is not ActionCost.BONUS_ACTION:
        return (
            "its activation cost (a Bonus Action) is not typed under this rules "
            "release"
        )
    return None


def standing(subject: TurnSubject, trait: Trait) -> ActiveEffect | None:
    """*subject*'s standing *trait* effect, if any (two refuse)."""
    found = [
        e
        for e in subject.stored.state.active_effects or ()
        if (e.source.record_key, e.source.component_key) == trait
    ]
    if len(found) > 1:
        raise _refuse(
            RefusalKind.MISSING_STATE, f"the subject records two {NAMES[trait]}s"
        )
    return found[0] if found else None


def _lasting(trait: Trait, act: Activation, effect: ActiveEffect) -> None:
    """A stored effect not of the shape :func:`take` records refuses: read as
    standing, it would grant its benefits without its span."""
    ends = effect.ends
    if (
        act.lasts_seconds is None
        or ends is None
        or ends.kind is not DurationKind.TIMED
        or ends.unit is None
        or (ends.amount or 0) * _SECONDS.get(ends.unit.value, 0) != act.lasts_seconds
        or effect.elapsed_seconds is None
        or effect.elapsed_seconds >= act.lasts_seconds
    ):
        raise _refuse(
            RefusalKind.MISSING_STATE,
            f"the stored {NAMES[trait]} is not one this runtime records",
        )


def _active(subject: TurnSubject, trait: Trait) -> Activation | None:
    """The typed activation of *subject*'s standing *trait*, or ``None``
    when none stands. A standing one the binding no longer types refuses."""
    effect = standing(subject, trait)
    if effect is None:
        return None
    index = subject.index
    act = None if index is None else activation(index, trait)
    if act is None:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"the character's standing {NAMES[trait]} is not typed under this rules "
            "release",
        )
    _lasting(trait, act, effect)
    return act


def speed_bonus_ft(subject: TurnSubject) -> int:
    """Large Form's typed Speed increase while it stands (else 0)."""
    act = _active(subject, LARGE_FORM)
    bonus = getattr(act.fact, "speed_increase_ft", None) if act else None
    return bonus if isinstance(bonus, int) else 0


def size(subject: TurnSubject) -> CreatureSize | None:
    """Large Form's typed size while it stands, or ``None``."""
    act = _active(subject, LARGE_FORM)
    becomes = getattr(act.fact, "becomes_size", None) if act else None
    return CreatureSize(_value(becomes)) if becomes is not None else None


def flying(subject: TurnSubject) -> bool:
    """Whether Draconic Flight stands: a Fly Speed equal to the Speed."""
    act = _active(subject, DRACONIC_FLIGHT)
    return act is not None and bool(getattr(act.fact, "fly_speed_equal_to_speed", 0))


def check_advantage(
    subject: TurnSubject, ability: str
) -> tuple[str, dict[str, str]] | None:
    """Large Form's Advantage on a Strength check while it stands."""
    act = _active(subject, LARGE_FORM)
    if act is None or ability != "strength":
        return None
    if not getattr(act.fact, "strength_check_advantage", False):
        return None
    index = subject.index
    assert index is not None  # noqa: S101 - _active read it
    return f"{LARGE_FORM[0]}/{LARGE_FORM[1]}", {
        f"species:{GOLIATH}": certify_template(index, GOLIATH)
    }


def _ends_on(act: Activation) -> ConditionKind | None:
    condition = getattr(act.fact, "ends_on_condition", None)
    return None if condition is None else ConditionKind(_value(condition))


def ended_by(
    character: TurnCharacter, effects: tuple[SheetEffect, ...]
) -> tuple[SheetEffect, ...]:
    """The end of each standing trait whose typed early-end condition
    *effects* give *character* (Unconscious brings Incapacitated), recorded
    in the same mutation so nothing reads it as standing."""
    from afterworlds.pipeline.rpg.conditions import effective

    index = character.index
    if index is None:
        return ()
    ending = []
    for trait in (DRACONIC_FLIGHT, LARGE_FORM):
        effect = standing(character, trait)
        if effect is None:
            continue
        act = _active(character, trait)
        condition = None if act is None else _ends_on(act)
        if condition is None:
            continue
        after = with_effects(character, list(effects))
        if any(c.condition is condition for c in effective(after, index)):
            ending.append(_end(character, effect))
    return tuple(ending)


def ended_in(
    effects: tuple[SheetEffect, ...],
    actor: TurnSubject,
    subjects: Mapping[tuple[str, str], TurnSubject],
) -> tuple[SheetEffect, ...]:
    """#231 M2: *effects* (one operation's, every path: a hit's rider, a
    failed save, a creature's effect) and the end of each character's
    standing trait they bring its typed early-end condition (:func:`ended_by`),
    on the characters as the operation read them; an end *effects* already
    record (damage's Unconscious) is not doubled. An effect naming no
    subject is the actor's."""
    me = (
        "character" if isinstance(actor, TurnCharacter) else "creature",
        str(actor.subject_id),
    )

    def owner(e: SheetEffect) -> tuple[str, str]:
        return me if e.subject_id is None else (str(e.subject_kind), str(e.subject_id))

    done = {
        json.loads(e.value_json).get("instance_id")
        for e in effects
        if e.operation == "end_effect"
    }
    extra: list[SheetEffect] = []
    for key in sorted({owner(e) for e in effects}):
        subject = actor if key == me else subjects.get(key)
        if not isinstance(subject, TurnCharacter):
            continue
        mine = tuple(e for e in effects if owner(e) == key)
        extra += [
            e
            for e in ended_by(subject, mine)
            if json.loads(e.value_json)["instance_id"] not in done
        ]
    return (*effects, *extra) if extra else effects


def kept_through(character: TurnCharacter, imposes: frozenset[ConditionKind]) -> bool:
    """Whether the conditions *imposes* leave every standing trait standing:
    none is, or brings, its typed early-end condition (as Rage's)."""
    from afterworlds.pipeline.rpg.conditions import effective

    index = character.index
    if index is None or not imposes:
        return True
    probe = tuple(
        ConditionInstance(
            instance_id=f"probe-{kind.value}",
            condition=kind,
            visibility=ConditionVisibility.HIDDEN,
            level=1 if kind is ConditionKind.EXHAUSTION else None,
        )
        for kind in imposes
    )
    state = character.stored.state.model_copy(update={"conditions": probe})
    subject = replace(character, stored=replace(character.stored, state=state))
    held = {c.condition for c in effective(subject, index)}
    for trait in (DRACONIC_FLIGHT, LARGE_FORM):
        act = _active(character, trait)
        if act is not None and _ends_on(act) in held:
            return False
    return True


def _end(character: TurnSubject, effect: ActiveEffect) -> SheetEffect:
    return _effect(
        character, "species_trait", "end_effect", {"instance_id": effect.instance_id}
    )


Step = Literal["start", "end", "elapsed"]


@dataclass(frozen=True)
class Prepared:
    """A validated ``species_trait``: every input fixed, nothing written."""

    trait: Trait
    step: Step
    character: TurnCharacter
    certificate: Any
    act: Activation
    standing: ActiveEffect | None = None
    elapsed: int | None = None
    #: Cloud's Jaunt: the typed benefit taken (no standing effect).
    jaunt: Benefit | None = None
    #: The grapples it ends (clearing effects on each Grappled creature).
    jaunt_ends: tuple[SheetEffect, ...] = ()


def refuse_on_map(proposals: Iterable[RollProposal], map_flight: bool | None) -> None:
    """Before any die or spend (the pass calls it first). On a map scene
    (*map_flight* not ``None``: whether the scene binds flight geometry,
    :func:`.flight.bound`), starting Draconic Flight with none bound, Cloud's
    Jaunt (no map update teleports a token), or Large Form (no map update
    resizes a token; ``review-15d-m2/flight/large-form-interface.md``)
    refuses by name rather than spend a use and a Bonus Action the map can't
    show. Off the map (``None``) each stands as before, as does ending or
    timing one already standing."""
    if map_flight is None:
        return
    for p in proposals:
        if p.operation != Operation.SPECIES_TRAIT.value or (
            (p.species_trait_step or "start") != "start"
        ):
            continue
        if p.species_trait == "draconic_flight" and not map_flight:
            raise _refuse(RefusalKind.UNSUPPORTED_CAPABILITY, FLIGHT_UNBOUND)
        if p.species_trait == JAUNT:
            raise _refuse(RefusalKind.UNSUPPORTED_CAPABILITY, JAUNT_ON_MAP)
        if p.species_trait == "large_form":
            raise _refuse(RefusalKind.UNSUPPORTED_CAPABILITY, LARGE_ON_MAP)


def _selection(proposal: RollProposal) -> tuple[Trait, Step]:
    from afterworlds.pipeline.rpg.rage import _OTHER_SELECTIONS

    own = {
        "species_trait",
        "species_trait_step",
        "space_for_size",
        "jaunt_destination",
        "jaunt_out_of_reach",
    }
    named = [
        n
        for n in (*_OTHER_SELECTIONS, "rage", "help")
        if n not in own and getattr(proposal, n, None) is not None
    ]
    if proposal.species_trait is None:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "species_trait names draconic_flight, large_form, adrenaline_rush, "
            "stonecunning or clouds_jaunt",
        )
    step = proposal.species_trait_step or "start"
    if named:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"species_trait names none of: {', '.join(named)}",
        )
    if (step == "elapsed") != (proposal.attestation is not None):
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "species_trait names an attestation for elapsed, and only then",
        )
    if (proposal.space_for_size is not None) != (
        proposal.species_trait == "large_form" and step == "start"
    ):
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "space_for_size is the GameMaster's statement for starting Large Form, "
            "and only then",
        )
    if (proposal.jaunt_destination is not None) != (proposal.species_trait == JAUNT):
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "jaunt_destination is the GameMaster's statement for Cloud's Jaunt, "
            "and only then",
        )
    if proposal.jaunt_out_of_reach is not None and proposal.species_trait != JAUNT:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "jaunt_out_of_reach is the GameMaster's statement for Cloud's Jaunt, "
            "and only then",
        )
    return _SELECTED[proposal.species_trait], step


def prepare(
    proposal: RollProposal,
    character: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject] | None = None,
) -> Prepared:
    """Validate a ``species_trait`` before any effect, or refuse (typed).
    Whose turn it is and the Bonus Action it spends are the economy's.
    *subjects*: the Turn's read subjects (a grapple Cloud's Jaunt ends)."""
    from afterworlds.pipeline.rpg.conditions import cannot_act

    trait, step = _selection(proposal)
    index = character.index
    if index is None:
        raise _refuse(RefusalKind.MISSING_AUTHORITY, "the binding was not resolved")
    certificate = certify(Operation.SPECIES_TRAIT, index)
    state = character.stored.state
    if not holds(state, trait):
        raise _refuse(
            RefusalKind.INVALID_SELECTION, f"the character has no {NAMES[trait]}"
        )
    if proposal.species_trait == JAUNT:
        return _prepare_jaunt(proposal, step, character, certificate, subjects or {})
    act = activation(index, trait)
    if act is None or uses(index, state, trait) is None:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{trait[0]}/{trait[1]} types no activation and limited uses under this "
            "rules release; nothing was written",
        )
    if state.active_effects is None:
        raise _refuse(RefusalKind.MISSING_STATE, "the character records no effects")
    if trait == ADRENALINE_RUSH:
        if step != "start":
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "Adrenaline Rush is taken, not standing: it has no end or time",
            )
        _rush_terms(index, act)
    elif act.lasts_seconds is None:
        raise _shape(trait)
    current = standing(character, trait)
    if step == "end":
        if current is None:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"the character has no standing {NAMES[trait]} to end",
            )
        if not getattr(act.fact, "ends_when_subject_chooses", False):
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"{NAMES[trait]} is not ended at will; it lasts its typed span",
            )
        return Prepared(trait, step, character, certificate, act, current)
    if step == "elapsed":
        return _timed(proposal, trait, character, certificate, act, current)
    if proposal.visibility is RollVisibility.HIDDEN:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{NAMES[trait]} is the character's own visible choice; it is proposed "
            "shown",
        )
    level = getattr(act.fact, "from_character_level", None)
    if isinstance(level, int) and character_level(state) < level:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{NAMES[trait]} is used from character level {level}",
        )
    if trait != ADRENALINE_RUSH and act.cost is not ActionCost.BONUS_ACTION:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{trait[0]}/{trait[1]} types no activation cost (a Bonus Action) under "
            "this rules release; nothing was written",
        )
    if current is not None:
        raise _refuse(
            RefusalKind.INVALID_SELECTION, f"the character's {NAMES[trait]} stands"
        )
    if (
        getattr(act.fact, "requires_space_for_size", False)
        and proposal.space_for_size is not True
    ):
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{NAMES[trait]} needs the GameMaster's statement that the character is "
            "in a big enough space (space_for_size)",
        )
    blocked = cannot_act(character, ActionCost.BONUS_ACTION)
    if blocked:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"the character cannot take a Bonus Action ({blocked})",
        )
    spend(character, trait)  # refuses an unrecorded counter or none left
    return Prepared(trait, step, character, certificate, act)


def _prepare_jaunt(
    proposal: RollProposal,
    step: Step,
    character: TurnCharacter,
    certificate: Any,
    subjects: dict[tuple[str, str], TurnSubject],
) -> Prepared:
    """Cloud's Jaunt off the map: "As a Bonus Action, you magically teleport
    up to 30 feet to an unoccupied space you can see" (C28 ``ancestry_benefit``
    kind ``teleport``). Where the character stands is narrated, so the
    destination is the GameMaster's statement (``jaunt_destination``); on a
    map scene it refuses first (:func:`refuse_on_map`)."""
    from afterworlds.pipeline.rpg.conditions import cannot_act

    index = character.index
    assert index is not None  # noqa: S101 - prepare read it
    state = character.stored.state
    if step != "start":
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "Cloud's Jaunt is taken, not standing: it has no end or time",
        )
    if _rests(index, GIANT_ANCESTRY) is None:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{GOLIATH}/giant_ancestry types no limited uses under this rules "
            "release; nothing was written",
        )
    if len(chosen(state, "giant_ancestry")) != 1:
        raise _refuse(
            RefusalKind.MISSING_STATE, "the character records no single Giant Ancestry"
        )
    found = benefit(character)
    if found is None:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{GOLIATH}/giant_ancestry types no Cloud's Jaunt under this rules "
            "release; nothing was written",
        )
    if found.option != JAUNT:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"the character's Giant Ancestry is {found.name}, not Cloud's Jaunt",
        )
    distance = getattr(found.fact, "distance_ft", None)
    if (
        found.kind != "teleport"
        or _value(getattr(found.fact, "cost", "")) != ActionCost.BONUS_ACTION.value
        or not isinstance(distance, int)
        or distance < 1
    ):
        raise _shape(GIANT_ANCESTRY)
    if proposal.visibility is RollVisibility.HIDDEN:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "Cloud's Jaunt is the character's own visible choice; it is proposed "
            "shown",
        )
    if proposal.jaunt_destination is not True:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "Cloud's Jaunt needs the GameMaster's statement that the destination is "
            f"an unoccupied space the character can see within {distance} feet "
            "(jaunt_destination)",
        )
    ends = _jaunt_grapples(proposal, character, subjects)
    blocked = cannot_act(character, ActionCost.BONUS_ACTION)
    if blocked:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"the character cannot take a Bonus Action ({blocked})",
        )
    spend(character, GIANT_ANCESTRY)  # refuses an unrecorded counter or none left
    act = Activation(GIANT_ANCESTRY, found.fact, ActionCost.BONUS_ACTION, None)
    return Prepared(
        GIANT_ANCESTRY, step, character, certificate, act, jaunt=found, jaunt_ends=ends
    )


def _jaunt_grapples(
    proposal: RollProposal,
    character: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
) -> tuple[SheetEffect, ...]:
    """The grapples Cloud's Jaunt ends: "the distance between the Grappled
    target and the grappler exceeds the grapple's range" (SRD Grappled). A
    teleport has no route, so each grapple on the character, or held by it
    on a creature this Turn read, is ended or kept by the GameMaster's
    statement (``jaunt_out_of_reach``); none stated where one exists
    refuses. Returns the clearing effects, on each Grappled creature."""
    from afterworlds.pipeline.rpg.grapple import _clear
    from afterworlds.pipeline.rpg.mastery import reference

    me = reference(character)
    links: list[tuple[TurnSubject, ConditionInstance, tuple[str, str] | None]] = [
        (
            character,
            c,
            (
                None
                if c.referent is None
                else (c.referent.kind, str(c.referent.subject_id))
            ),
        )
        for c in character.stored.state.conditions or ()
        if c.condition is ConditionKind.GRAPPLED
    ]
    # shortcut: a grapple the character holds is read only on a creature
    # this Turn read (it isn't on the character's sheet), as Grapple's own
    # count (:func:`.grapple.grapples_held`); upgrade with a story index.
    links += [
        (s, c, key)
        for key, s in subjects.items()
        for c in s.stored.state.conditions or ()
        if c.condition is ConditionKind.GRAPPLED and c.referent == me
    ]
    stated = proposal.jaunt_out_of_reach
    if not links:
        if stated:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "jaunt_out_of_reach names a creature in no grapple with the character",
            )
        return ()
    if stated is None or any(other is None for _, _, other in links):
        raise _refuse(
            RefusalKind.MISSING_STATE,
            "Cloud's Jaunt touches a grapple: name in jaunt_out_of_reach each "
            "creature grappling or grappled by the character that the destination "
            "leaves beyond the grapple's range (empty: none)",
        )
    named = [(r.kind, str(r.subject_id)) for r in stated]
    if len(set(named)) != len(named) or set(named) - {o for _, _, o in links}:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "jaunt_out_of_reach names only creatures in a grapple with the "
            "character, each once",
        )
    return tuple(_clear(held, c) for held, c, other in links if other in named)


def _rush_terms(index: AuthorityIndex, act: Activation) -> None:
    """Adrenaline Rush typed whole: a Bonus Action Dash grant with no gate,
    and an activation taking that Dash with PB Temporary Hit Points."""
    grants = typed_facts(index, *ADRENALINE_RUSH, BonusActionGrantFact)
    if (
        len(grants) != 1
        or getattr(grants[0], "while_gate", None) is not None
        or tuple(map(str, getattr(grants[0], "grants", ()))) != ("glossary.dash",)
        or str(getattr(act.fact, "takes", "")) != "glossary.dash"
        or not getattr(act.fact, "temporary_hit_points_proficiency_bonus", False)
    ):
        raise _shape(ADRENALINE_RUSH)


def _timed(
    proposal: RollProposal,
    trait: Trait,
    character: TurnCharacter,
    certificate: Any,
    act: Activation,
    current: ActiveEffect | None,
) -> Prepared:
    attestation = proposal.attestation
    assert attestation is not None  # noqa: S101 - _selection checked
    if attestation.elapsed_seconds is None or attestation.elapsed_hours is not None:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{NAMES[trait]}'s elapsed time is attested in total seconds",
        )
    if current is None or current.instance_id != attestation.instance_id:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{attestation.instance_id!r} is not the character's standing "
            f"{NAMES[trait]}",
        )
    _lasting(trait, act, current)
    recorded = current.elapsed_seconds or 0
    if attestation.elapsed_seconds < recorded:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{attestation.elapsed_seconds} seconds contradicts the {recorded} "
            f"already attested for this {NAMES[trait]}: its time only moves forward",
        )
    return Prepared(
        trait,
        "elapsed",
        character,
        certificate,
        act,
        current,
        attestation.elapsed_seconds,
    )


def _hidden(dice: object) -> bool:
    return getattr(dice, "operation_hidden", False) is True


def _temporary(
    character: TurnCharacter, amount: int, dice: object | None
) -> tuple[tuple[SheetEffect, ...], dict[str, object]]:
    """Adrenaline Rush's Temporary Hit Points: gained when none are held;
    keep-or-take asked of the player otherwise (they don't stack); without a
    decision source the ones held are kept."""
    hp = character.stored.state.hit_points
    if hp is None:
        raise _refuse(RefusalKind.MISSING_STATE, "the character records no hit points")
    held = hp.temporary or 0
    gain = _effect(
        character,
        "temporary_hp",
        "set",
        {
            "amount": amount,
            "source": {
                "record_key": ADRENALINE_RUSH[0],
                "component_key": ADRENALINE_RUSH[1],
            },
        },
    )
    record: dict[str, object] = {"amount": amount, "held_before": held}
    if held == 0 or (held < amount and _ours(hp.temporary_source)):
        return (gain,), {**record, "result": "gained", "held_after": amount}
    chosen = (
        None
        if dice is None or _hidden(dice)
        else decide(
            dice,
            DecisionRequest(
                decider=("character", str(character.subject_id)),
                prompt=(
                    f"Adrenaline Rush gives you {amount} Temporary Hit Points. "
                    "Temporary Hit Points don't stack: take them, or keep the "
                    f"{held} you have?"
                ),
                options=(
                    DecisionOption(
                        TAKE, f"Take {amount} Temporary Hit Points", (gain,)
                    ),
                    DecisionOption(KEEP, f"Keep your {held} Temporary Hit Points", ()),
                ),
                source_refs=(f"{ORC}/adrenaline_rush", _NO_STACKING),
            ),
        )
    )
    if chosen == TAKE:
        return (gain,), {**record, "result": "replaced", "held_after": amount}
    if chosen not in (KEEP, None):
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{chosen!r} is not an Adrenaline Rush option",
        )
    return (), {
        **record,
        "result": "kept" if chosen == KEEP else "not_asked",
        "held_after": held,
    }


def _ours(source: GrantSource | None) -> bool:
    return source is not None and (source.record_key, source.component_key) == (
        ADRENALINE_RUSH
    )


def take(
    prepared: Prepared, coordination: object | None, dice: object | None = None
) -> tuple[tuple[SheetEffect, ...], str]:
    """The effects of a prepared ``species_trait`` and its provenance."""
    character, trait, act = prepared.character, prepared.trait, prepared.act
    provenance: dict[str, object] = {
        "operation": Operation.SPECIES_TRAIT.value,
        "certificate": prepared.certificate.as_json(),
        "trait": f"{trait[0]}/{trait[1]}",
        "step": prepared.step,
    }
    if prepared.step == "end":
        assert prepared.standing is not None  # noqa: S101 - prepare checked
        provenance |= {"effect": prepared.standing.instance_id, "result": "ended"}
        return (_end(character, prepared.standing),), json.dumps(
            provenance, sort_keys=True
        )
    if prepared.step == "elapsed":
        current, total = prepared.standing, prepared.elapsed
        assert current is not None and total is not None  # noqa: S101
        cap = act.lasts_seconds or 0
        recorded = current.elapsed_seconds or 0
        effects: tuple[SheetEffect, ...] = ()
        if total >= cap:
            result, effects = "ended", (_end(character, current),)
        elif total == recorded:
            result = "unchanged"
        else:
            result = "recorded"
            timed = current.model_copy(update={"elapsed_seconds": total})
            effects = (
                _end(character, current),
                _effect(
                    character, "species_trait", "apply_effect", timed.model_dump_json()
                ),
            )
        provenance |= {
            "effect": current.instance_id,
            "elapsed_seconds_before": recorded,
            "elapsed_seconds": total,
            "longest_seconds": cap,
            "result": result,
        }
        return effects, json.dumps(provenance, sort_keys=True)
    used, spent = spend(character, trait)
    provenance |= spent
    if prepared.jaunt is not None:
        provenance |= {
            "benefit": JAUNT,
            "distance_ft": getattr(prepared.jaunt.fact, "distance_ft", None),
            "destination": "stated by the GameMaster: an unoccupied space the "
            "character can see, within the distance (off the map)",
            "result": "teleported",
            "grapples_ended": [
                {"grappled": str(e.subject_id), **json.loads(e.value_json)}
                for e in prepared.jaunt_ends
            ],
        }
        return (used, *prepared.jaunt_ends), json.dumps(provenance, sort_keys=True)
    if trait == ADRENALINE_RUSH:
        index = character.index
        assert index is not None  # noqa: S101 - prepare read it
        amount = proficiency(index, character.stored.state)
        gained, record = _temporary(character, amount, dice)
        provenance |= {"temporary_hit_points": record, "takes": "glossary.dash"}
        return (used, *gained), json.dumps(provenance, sort_keys=True)
    assert act.lasts_seconds is not None and act.lasts_seconds % 60 == 0  # noqa: S101
    me = _ref(character)
    effect = ActiveEffect(
        instance_id=new_id(),
        source=GrantSource(record_key=trait[0], component_key=trait[1]),
        concentration=False,
        caster=me,
        targets=(me,),
        ends=EffectEnd(
            kind=DurationKind.TIMED,
            amount=act.lasts_seconds // 60,
            unit=TimeUnit.MINUTE,
        ),
        elapsed_seconds=0,
    )
    provenance |= {"effect": effect.instance_id, "result": "started"}
    sense = getattr(act.fact, "sense", None)
    if sense is not None:  # Stonecunning: recorded, read by no executed roll
        provenance |= {
            "sense": _value(sense),
            "sense_range_ft": getattr(act.fact, "sense_range_ft", None),
            "sense_requires_stone": getattr(act.fact, "sense_requires_stone", False),
        }
    return (
        used,
        _effect(character, "species_trait", "apply_effect", effect.model_dump_json()),
    ), json.dumps(provenance, sort_keys=True)


# ---------------------------------------------------------------------------
# Breath Weapon
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PreparedBreath:
    """A validated ``breath_weapon``: every input fixed, nothing written."""

    character: TurnCharacter
    certificate: Any
    targets: tuple[TurnSubject, ...]
    saves: tuple[Any, ...]
    count: int
    die: str
    damage_type: DamageType
    dc: int
    shape: str
    half: Any


def _breath_terms(index: AuthorityIndex) -> Any:
    found = typed_facts(index, *BREATH_WEAPON, AreaSaveAttackFact)
    if not found or _rests(index, BREATH_WEAPON) is None:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{BREATH_WEAPON[0]}/{BREATH_WEAPON[1]} types no area save and limited "
            "uses under this rules release; nothing was written",
        )
    if len(found) != 1:
        raise _shape(BREATH_WEAPON)
    return found[0]


def _ancestry_type(
    index: AuthorityIndex, state: Dnd5eCharacterState, fact: Any
) -> DamageType:
    """The damage type of the character's recorded Draconic Ancestry."""
    source = getattr(fact, "damage_type_from", None)
    trait = (
        str(getattr(source, "record_key", "")),
        str(getattr(source, "component_key", "")),
    )
    options = typed_facts(index, *trait, TraitChoiceFact)
    if trait != (DRAGONBORN, "draconic_ancestry") or len(options) != 1:
        raise _shape(BREATH_WEAPON)
    picked = chosen(state, "draconic_ancestor")
    if len(picked) != 1:
        raise _refuse(
            RefusalKind.MISSING_STATE,
            "the character records no single Draconic Ancestry, which sets Breath "
            "Weapon's damage type",
        )
    (name,) = picked
    types = [
        getattr(o, "damage_type", None)
        for o in getattr(options[0], "options", ())
        if str(getattr(o, "option", "")) == name
    ]
    if len(types) != 1 or types[0] is None:
        raise _refuse(
            RefusalKind.MISSING_STATE,
            f"the recorded Draconic Ancestry {name!r} is not one this binding types",
        )
    return DamageType(_value(types[0]))


def _breath_selection(proposal: RollProposal) -> Any:
    from afterworlds.pipeline.rpg.rage import _OTHER_SELECTIONS

    named = [
        n
        for n in (*_OTHER_SELECTIONS, "rage", "help", "attestation")
        if n != "breath_weapon" and getattr(proposal, n, None) is not None
    ]
    if proposal.breath_weapon is None or named:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "breath_weapon names its shape and targets, and nothing else"
            + (f" (not: {', '.join(named)})" if named else ""),
        )
    return proposal.breath_weapon


def _breath_magical(index: AuthorityIndex) -> bool | None:
    """Breath Weapon's "exhalation of magical energy" (``character-origins.md``
    :152 with ``rules-glossary.md``:1062): ``True`` where C28 labels the trait's
    area save attack a magical effect, ``None`` (unknown) while untyped."""
    found = typed_facts(index, *BREATH_WEAPON, MagicalEffectFact)
    if not found:
        return None
    if len(found) != 1 or _value(getattr(found[0], "of_family", "")) != (
        "area_save_attack"
    ):
        raise _shape(BREATH_WEAPON)
    return True


def prepare_breath(
    proposal: RollProposal,
    character: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
) -> PreparedBreath:
    """Validate a ``breath_weapon`` before any die, or refuse (typed). The
    Attack action's attack it replaces is the economy's; the targets in the
    area are the GameMaster's."""
    from afterworlds.pipeline.rpg import fiend, prose_holds
    from afterworlds.pipeline.rpg.conditions import cannot_act
    from afterworlds.pipeline.rpg.damage import preflight
    from afterworlds.pipeline.rpg.open_increases import ability_score
    from afterworlds.pipeline.rpg.saves import prepare as prepare_save

    selection = _breath_selection(proposal)
    index = character.index
    if index is None:
        raise _refuse(RefusalKind.MISSING_AUTHORITY, "the binding was not resolved")
    certificate = certify(Operation.BREATH_WEAPON, index)
    state = character.stored.state
    if not holds(state, BREATH_WEAPON):
        raise _refuse(
            RefusalKind.INVALID_SELECTION, "the character has no Breath Weapon"
        )
    fact = _breath_terms(index)
    if proposal.visibility is RollVisibility.HIDDEN:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "Breath Weapon is the character's own visible choice; it is proposed shown",
        )
    shapes = {str(_value(getattr(a, "shape", ""))) for a in getattr(fact, "areas", ())}
    if selection.shape not in shapes:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"Breath Weapon is typed as {', '.join(sorted(shapes))}, "
            f"not {selection.shape}",
        )
    dc_terms = getattr(fact, "dc", None)
    ability = AbilityScore(_value(getattr(dc_terms, "ability", "")))
    base = getattr(dc_terms, "base", None)
    die = str(_value(getattr(fact, "damage_die", "")))
    level = character_level(state)
    rows: list[tuple[int, int]] = []
    for r in getattr(fact, "dice_by_character_level", ()):
        at, count = getattr(r, "level", None), getattr(r, "count", None)
        if not isinstance(at, int) or not isinstance(count, int):
            raise _shape(BREATH_WEAPON)
        rows.append((at, count))
    counts = [c for at, c in sorted(rows) if at <= level]
    if (
        not isinstance(base, int)
        or not getattr(dc_terms, "plus_proficiency_bonus", False)
        or not getattr(fact, "half_on_success", False)
        or die not in {"d4", "d6", "d8", "d10", "d12"}
        or not counts
    ):
        raise _shape(BREATH_WEAPON)
    damage_type = _ancestry_type(index, state, fact)
    dc = base + (ability_score(index, state, ability)[0] - 10) // 2
    dc += proficiency(index, state)
    save_ability = AbilityScore(_value(getattr(fact, "save_ability", "")))
    blocked = cannot_act(character, ActionCost.ACTION)
    if blocked:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"the character cannot take the Attack action ({blocked})",
        )
    spend(character, BREATH_WEAPON)  # refuses an unrecorded counter or none left
    half = [
        f
        for f in facts_of(index, "play.damage_and_healing", "half_damage")
        if isinstance(f, DamageModificationFact)
    ]
    if len(half) != 1:
        raise _refuse(RefusalKind.MISSING_AUTHORITY, "no typed half damage rule")
    most = counts[-1] * int(die[1:])
    magical = _breath_magical(index)
    seen: set[tuple[str, str]] = set()
    targets: list[TurnSubject] = []
    saves = []
    for ref in selection.targets:
        key = (ref.kind, str(ref.subject_id))
        target = subjects.get(key)
        if target is None or key in seen or target.subject_id == character.subject_id:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "each Breath Weapon target is another creature read for this Turn, "
                "named once",
            )
        seen.add(key)
        preflight(target, damage_type, relentless=True, most=most)
        # shortcut: Dark One's Blessing at a drop is refused (no target_is_enemy
        # / enemies_within_10_feet on this selection); add them when asked for.
        fiend.refuse_before(
            target,
            most,
            character,
            character,
            subjects,
            operation=Operation.BREATH_WEAPON,
            types=[damage_type],
        )
        prose_holds.check_shared_damage(target, [damage_type], subjects.values(), None)
        prose_holds.refuse_authority(target)
        # Magic Resistance reads the typed label (C28 ``magical_effect``);
        # untyped (C27) it stays unknown, and such a saver refuses.
        saves.append(
            prepare_save(
                target,
                save_ability,
                dc,
                f"{BREATH_WEAPON[0]}/{BREATH_WEAPON[1]}",
                frozenset(),
                magical=magical,
            )
        )
        targets.append(target)
    return PreparedBreath(
        character,
        certificate,
        tuple(targets),
        tuple(saves),
        counts[-1],
        die,
        damage_type,
        dc,
        selection.shape,
        half[0],
    )


def breathe(prepared: PreparedBreath, dice: Any) -> tuple[tuple[SheetEffect, ...], str]:
    """Roll the damage once and each target's save; a success halves it."""
    from afterworlds.models.enums import RollPurpose
    from afterworlds.pipeline.rpg.damage import (
        take_damage,
        with_relentless_rage,
        with_undead_fortitude,
    )
    from afterworlds.pipeline.rpg.dice import RollRequest, request
    from afterworlds.pipeline.rpg.mastery import reference
    from afterworlds.pipeline.rpg.saves import roll as roll_save

    character = prepared.character
    used, spent = spend(character, BREATH_WEAPON)
    drawn = request(
        dice,
        f"{prepared.count}{prepared.die}",
        RollRequest(
            purpose=RollPurpose.DAMAGE,
            roller=("character", str(character.subject_id)),
            label="Breath Weapon damage",
            modifiers=(),
            source_refs=(f"{BREATH_WEAPON[0]}/{BREATH_WEAPON[1]}",),
        ),
    )
    rolled = max(0, drawn.chosen)
    factor = prepared.half.factor
    effects: list[SheetEffect] = [used]
    results: list[dict[str, object]] = []
    for target, save in zip(prepared.targets, prepared.saves, strict=True):
        made = roll_save(save, dice)
        amount = (
            rolled * factor.numerator // factor.denominator
            if made.succeeded
            else rolled
        )
        part = ((amount, prepared.damage_type),)
        hit = take_damage(
            target, amount, prepared.damage_type, critical=False, relentless=True
        )
        hit = with_relentless_rage(target, hit, dice)
        hit = with_undead_fortitude(target, hit, dice, critical=False, parts=part)
        effects.extend(hit.effects)
        results.append(
            {
                "subject": reference(target).model_dump(mode="json"),
                "save": made.provenance(),
                "damage": hit.provenance(),
            }
        )
    provenance = {
        "operation": Operation.BREATH_WEAPON.value,
        "certificate": prepared.certificate.as_json(),
        "shape": prepared.shape,
        "dc": prepared.dc,
        "damage_type": prepared.damage_type.value,
        "damage_rolled": rolled,
        "raw_rolls": list(drawn.raw_rolls),
        "targets": results,
        **spent,
    }
    return tuple(effects), json.dumps(provenance, sort_keys=True)


# ---------------------------------------------------------------------------
# Giant Ancestry
# ---------------------------------------------------------------------------

#: The sheet's ``giant_ancestry`` vocabulary (giant names) to the candidate's
#: benefit options (``character-origins.md``:263-273, "Fire's Burn (Fire
#: Giant)"). shortcut: a printed-name table, as the vocabulary and the C28
#: option keys differ; drop it once the native lane types the giant name.
_GIANT_BENEFITS = {
    "cloud_giant": "clouds_jaunt",
    "fire_giant": "fires_burn",
    "frost_giant": "frosts_chill",
    "hill_giant": "hills_tumble",
    "stone_giant": "stones_endurance",
    "storm_giant": "storms_thunder",
}
HIT_KINDS = frozenset({"hit_extra_damage", "hit_prone"})
_BENEFIT_NAMES = {
    "clouds_jaunt": "Cloud's Jaunt",
    "fires_burn": "Fire's Burn",
    "frosts_chill": "Frost's Chill",
    "hills_tumble": "Hill's Tumble",
    "stones_endurance": "Stone's Endurance",
    "storms_thunder": "Storm's Thunder",
}
_SIZES = ("tiny", "small", "medium", "large", "huge", "gargantuan")


@dataclass(frozen=True)
class Benefit:
    """The character's typed Giant Ancestry benefit."""

    option: str
    kind: str
    fact: Any
    dice: str | None
    damage_type: DamageType | None

    @property
    def name(self) -> str:
        return _BENEFIT_NAMES[self.option]

    @property
    def most(self) -> int:
        if self.dice is None:
            return 0
        count, die = self.dice.split("d")
        return int(count) * int(die)


def benefit(subject: TurnSubject) -> Benefit | None:
    """*subject*'s typed Giant Ancestry benefit, or ``None``: not a Goliath
    character, its uses or benefit untyped (C27), or no single recorded
    choice (each caller keeps the hold it had then)."""
    index = subject.index
    if not isinstance(subject, TurnCharacter) or index is None:
        return None
    state = subject.stored.state
    if not holds(state, GIANT_ANCESTRY) or _rests(index, GIANT_ANCESTRY) is None:
        return None
    picked = chosen(state, "giant_ancestry")
    option = _GIANT_BENEFITS.get(next(iter(picked))) if len(picked) == 1 else None
    if option is None:
        return None
    rows = [
        f
        for f in typed_facts(index, *GIANT_ANCESTRY, AncestryBenefitFact)
        if str(getattr(getattr(f, "chosen", None), "option", "")) == option
    ]
    if not rows:
        return None
    choice = getattr(rows[0].chosen, "choice", None)
    if len(rows) != 1 or (
        str(getattr(choice, "record_key", "")),
        str(getattr(choice, "component_key", "")),
    ) != (GIANT_ANCESTRY):
        raise _shape(GIANT_ANCESTRY)
    fact = rows[0]
    dice = getattr(fact, "dice", None)
    expression = None
    if dice is not None:
        count, die = getattr(dice, "count", None), _value(getattr(dice, "die", ""))
        if not isinstance(count, int) or getattr(dice, "modifier", 0) != 0:
            raise _shape(GIANT_ANCESTRY)
        expression = f"{count}{die}"
    kind = getattr(fact, "damage_type", None)
    return Benefit(
        option,
        str(getattr(fact, "kind", "")),
        fact,
        expression,
        None if kind is None else DamageType(_value(kind)),
    )


#: Characters whose damage on this operation is a creature attack's hit,
#: answered by :mod:`.hit_defense` (set by the adapter, :func:`hit_route`).
_ON_HIT: ContextVar[frozenset[str]] = ContextVar("species_on_hit", default=frozenset())
STONE = "damage_reduction_reaction"


@contextmanager
def hit_route(proposal: RollProposal) -> Iterator[None]:
    """While a creature attack is prepared and rolled: its target's Stone's
    Endurance is offered with the hit's damage (:func:`.hit_defense.plan`),
    so the damage hold (:func:`.defense.refuse_damage_contributors`) is
    lifted for it. Every other route keeps the hold."""
    sel = proposal.creature_attack
    named = {str(sel.target.subject_id)} if sel is not None else set()
    token = _ON_HIT.set(_ON_HIT.get() | named)
    try:
        yield
    finally:
        _ON_HIT.reset(token)


def stone_answered(subject: TurnSubject) -> bool:
    """Whether *subject*'s typed Stone's Endurance is offered where it now
    takes damage (a creature attack's hit, :func:`hit_route`)."""
    if str(subject.subject_id) not in _ON_HIT.get():
        return False
    found = benefit(subject)
    return found is not None and found.kind == STONE


def stone_reduction(found: Benefit) -> SimpleNamespace:
    """Stone's Endurance as :mod:`.hit_defense` reads a reduction: a Reaction,
    its dice plus the typed ability's modifier, never seeing-dependent."""
    fact = found.fact
    dice = getattr(fact, "dice", None)
    if (
        found.kind != STONE
        or _value(getattr(fact, "cost", "")) != ActionCost.REACTION.value
        or dice is None
        or getattr(fact, "plus_ability", None) is None
    ):
        raise _shape(GIANT_ANCESTRY)
    return SimpleNamespace(
        halved_round_down=False,
        reduction_dice=SimpleNamespace(
            count=dice.count, die=_value(dice.die), modifier=dice.modifier
        ),
        reduction_plus_ability=_value(fact.plus_ability),
        reduction_plus_class_level=None,
        redirect=None,
        requires_seeing_attacker=False,
        damage_includes_any_of=(),
    )


STORM = "damaged_retaliation_reaction"


def storm_holder(subject: TurnSubject | None) -> bool:
    """Whether *subject* holds a typed Storm's Thunder (any route): a creature
    attack on it may change its attacker's Hit Points and conditions."""
    if subject is None:
        return False
    found = benefit(subject)
    return found is not None and found.kind == STORM


def storm_answered(subject: TurnSubject) -> bool:
    """Whether *subject*'s typed Storm's Thunder is offered where it now takes
    damage (a creature attack's hit, :func:`hit_route`): the damage hold
    (:func:`.damage.preflight`) is lifted there; every other route keeps it."""
    return str(subject.subject_id) in _ON_HIT.get() and storm_holder(subject)


def _within(found: Benefit, sel: Any, fact: Any) -> bool | None:
    """Whether the attacker is within the benefit's distance as its damage
    lands: stated within 5 feet, or the printed reach or range of the band the
    GameMaster selected reaches no farther. ``None``: not established."""
    distance = getattr(found.fact, "distance_ft", None)
    assert isinstance(distance, int)  # noqa: S101 - storm_plan checked
    if getattr(sel, "target_within_5_feet", None) is True:
        return True
    printed = {
        "within_reach": getattr(fact, "reach_ft", None),
        "within_normal_range": getattr(fact, "normal_range_ft", None),
        "beyond_normal_within_long_range": getattr(fact, "long_range_ft", None),
    }.get(str(getattr(sel, "range", "")))
    return True if isinstance(printed, int) and printed <= distance else None


def storm_plan(
    target: TurnSubject,
    attacker: TurnSubject,
    fact: Any,
    sel: Any,
    subjects: dict[tuple[str, str], TurnSubject],
    actor: TurnCharacter,
    *,
    reaction_spent: bool,
) -> Benefit | None:
    """Storm's Thunder on a creature attack's hit, settled before any die:
    "When you take damage from a creature within 60 feet of you, you can take
    a Reaction to deal 1d8 Thunder damage to that creature" (C28 row). ``None``
    when it can't be offered (no such benefit, no use or Reaction left);
    refused where the distance or the attacker's damage can't be settled."""
    from afterworlds.pipeline.rpg import fiend, prose_holds, steps
    from afterworlds.pipeline.rpg.conditions import cannot_act
    from afterworlds.pipeline.rpg.damage import preflight

    if not isinstance(target, TurnCharacter) or not storm_answered(target):
        return None
    found = benefit(target)
    assert found is not None  # noqa: S101 - storm_answered read it
    if (
        _value(getattr(found.fact, "cost", "")) != ActionCost.REACTION.value
        or found.dice is None
        or found.damage_type is None
        or not isinstance(getattr(found.fact, "distance_ft", None), int)
    ):
        raise _shape(GIANT_ANCESTRY)
    dead = target.stored.state.death_state
    if (
        reaction_spent
        or cannot_act(target, ActionCost.REACTION) is not None
        or uses_left(target) <= 0
        or (dead is not None and dead.dead)
    ):
        return None
    where = "the target's Storm's Thunder can answer this attack's damage"
    if _within(found, sel, fact) is None:
        raise _refuse(
            RefusalKind.MISSING_STATE,
            f"{where} from a creature within "
            f"{getattr(found.fact, 'distance_ft', None)} feet: state "
            "target_within_5_feet, or select the reach or range band it attacks "
            "from",
        )
    if not steps.can_decide():
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{where}; it is asked after the damage, and no question can follow "
            "the die here",
        )
    preflight(attacker, found.damage_type, most=found.most)
    fiend.refuse_before(
        attacker,
        found.most,
        target,
        actor,
        subjects,
        operation=Operation.CREATURE_ATTACK,
        types=[found.damage_type],
    )
    prose_holds.check_shared_damage(
        attacker, [found.damage_type], subjects.values(), None
    )
    return found


def storm_answer(
    found: Benefit,
    goliath: TurnCharacter,
    attacker: TurnSubject,
    taken: Any,
    dice: Any,
    *,
    reacted: set[tuple[str, str]] | None,
) -> tuple[tuple[SheetEffect, ...], dict[str, object], bool]:
    """After the hit (*goliath* as its damage and hit effect left it): asked,
    never assumed; on a yes the Reaction, one use, and the benefit's damage to
    the attacker, rolled once. Not offered when no damage was taken, the
    Goliath can no longer react, or the attacker is dead. *reacted*: the
    run's own record of Reactions taken, as :mod:`.hit_defense` keeps it.
    Returns the effects, the record and whether the Reaction was taken."""
    from afterworlds.models.enums import RollPurpose
    from afterworlds.pipeline.rpg.conditions import cannot_act
    from afterworlds.pipeline.rpg.damage import take_damage, with_undead_fortitude
    from afterworlds.pipeline.rpg.dice import RollRequest, request

    record: dict[str, object] = {"benefit": "storms_thunder", "offered": False}
    me = ("character", str(goliath.subject_id))
    state, foe = goliath.stored.state, attacker.stored.state.death_state
    hp, death = state.hit_points, state.death_state
    if taken is None or taken.taken <= 0:
        return (), {**record, "result": "no_damage"}, False
    if (
        (death is not None and death.dead)
        or hp is None
        or hp.current <= 0
        or cannot_act(goliath, ActionCost.REACTION) is not None
        or (reacted is not None and me in reacted)
    ):
        return (), {**record, "result": "cannot_react"}, False
    if foe is not None and foe.dead:
        return (), {**record, "result": "source_dead"}, False
    record["offered"] = True
    assert found.dice is not None and found.damage_type is not None  # noqa: S101
    take = "use:storms_thunder"
    chosen = decide(
        dice,
        DecisionRequest(
            decider=me,
            prompt=(
                "You take damage from a creature within "
                f"{getattr(found.fact, 'distance_ft', None)} feet of you. Use your "
                f"Reaction for Storm's Thunder ({found.dice} "
                f"{found.damage_type.value} damage to it; {uses_left(goliath)} "
                "uses left)?"
            ),
            options=(
                DecisionOption(take, "Use Storm's Thunder", ()),
                DecisionOption("keep", "Don't react", ()),
            ),
            source_refs=(f"{GOLIATH}/giant_ancestry",),
        ),
    )
    if chosen != take:
        return (), {**record, "result": "declined" if chosen else "not_asked"}, False
    if reacted is not None:
        reacted.add(me)
    used, spent = spend(goliath, GIANT_ANCESTRY)
    drawn = request(
        dice,
        found.dice,
        RollRequest(
            purpose=RollPurpose.DAMAGE,
            roller=me,
            label="Storm's Thunder damage",
            source_refs=(f"{GOLIATH}/giant_ancestry",),
        ),
    )
    amount = max(0, drawn.chosen)
    hit = take_damage(attacker, amount, found.damage_type, critical=False)
    hit = with_undead_fortitude(
        attacker, hit, dice, critical=False, parts=((amount, found.damage_type),)
    )
    record |= {
        "result": "used",
        **spent,
        "rolled": list(drawn.raw_rolls),
        "damage": hit.provenance(),
    }
    return (used, *hit.effects), record, True


def uses_left(subject: TurnCharacter) -> int:
    """Giant Ancestry's uses left (0 with no counters recorded)."""
    index = subject.index
    assert index is not None  # noqa: S101 - benefit() read it
    state = subject.stored.state
    found = uses(index, state, GIANT_ANCESTRY)
    if found is None or state.usage_counters is None:
        return 0
    return found.maximum - counter(state, found).expended


def hit_rider(actor: TurnSubject, target: TurnSubject) -> Benefit | None:
    """The Goliath attacker's Fire's Burn, Frost's Chill or Hill's Tumble
    this hit can offer, checked before any die; ``None`` when nothing is
    offered (no such benefit, no use left, a target too large)."""
    from afterworlds.pipeline.rpg.attacks import _size

    found = benefit(actor)
    if found is None or found.kind not in HIT_KINDS:
        return None
    assert isinstance(actor, TurnCharacter)  # noqa: S101 - benefit() checked
    if uses_left(actor) <= 0:
        return None
    if found.kind == "hit_prone":
        largest = _value(getattr(found.fact, "target_max_size", "")) or ""
        size = _size(target)
        if size is None:
            raise _refuse(RefusalKind.MISSING_STATE, "the target's size is unknown")
        if largest not in _SIZES or _SIZES.index(size.value) > _SIZES.index(largest):
            return None
    elif found.damage_type is None or found.dice is None:
        raise _shape(GIANT_ANCESTRY)
    return found


def _bounded_effect(
    holder: TurnSubject,
    wielder: TurnCharacter,
    coordination: TurnCoordination | None,
    found: Benefit,
) -> SheetEffect:
    """Frost's Chill's Speed reduction on *holder*, until the start of the
    Goliath's next turn (the Slow mastery's shape, :func:`.mastery.new_effect`)."""
    from afterworlds.models.dnd5e_state import TurnBoundEnd
    from afterworlds.pipeline.rpg.mastery import reference

    until = getattr(found.fact, "until", None)
    if (
        str(getattr(until, "until", "")) != "start_of_turn"
        or str(getattr(until, "turn", "")) != "next"
        or str(getattr(until, "turn_of", "")) != "subject"
    ):
        raise _shape(GIANT_ANCESTRY)
    of = reference(wielder)
    active = coordination.active if coordination is not None else None
    effect = ActiveEffect(
        instance_id=new_id(),
        source=GrantSource(record_key=GOLIATH, component_key="giant_ancestry"),
        concentration=False,
        caster=of,
        targets=(reference(holder),),
        ends=EffectEnd(
            kind="special",  # type: ignore[arg-type]
            turn=TurnBoundEnd(
                boundary="start",
                of=of,
                created_in_turn=(
                    active.instance
                    if active is not None and active.subject == of
                    else None
                ),
            ),
        ),
    )
    return SheetEffect(
        target="frosts_chill",
        operation="apply_effect",
        value_json=effect.model_dump_json(),
        subject_kind=_kind(holder),
        subject_id=holder.subject_id,
    )


def on_hit(
    found: Benefit,
    actor: TurnCharacter,
    target: TurnSubject,
    taken: Any,
    dice: Any,
    coordination: TurnCoordination | None,
    *,
    hidden: bool,
) -> tuple[tuple[SheetEffect, ...], dict[str, object]]:
    """The offered hit rider after the hit's damage (*taken*): the player's
    choice (the GameMaster's for a companion), then one use, its damage as a
    separate amount of its own type (not doubled on a Critical Hit: it is
    the benefit's, not the attack's damage dice), and Frost's Speed
    reduction or Hill's Prone. A hidden hero's hit asks nothing and applies
    nothing; nor does a hit that dealt no damage or killed."""
    from afterworlds.models.enums import RollPurpose
    from afterworlds.pipeline.rpg.damage import take_damage, with_undead_fortitude
    from afterworlds.pipeline.rpg.defense import condition_immune
    from afterworlds.pipeline.rpg.dice import RollRequest, request

    record: dict[str, object] = {"benefit": found.option, "offered": False}
    after = with_effects(target, list(taken.effects)) if taken is not None else target
    death = after.stored.state.death_state
    if taken is None or taken.taken <= 0 or (death is not None and death.dead):
        return (), {**record, "result": "no_damage_or_died"}
    record["offered"] = True
    if hidden and actor.zero_hit_point_treatment is None:
        return (), {**record, "result": "hidden_not_asked"}
    what = (
        f"{found.dice} {found.damage_type.value} damage"
        if found.damage_type is not None
        else "the Prone condition"
    )
    take = f"use:{found.option}"
    chosen = decide(
        dice,
        DecisionRequest(
            decider=("character", str(actor.subject_id)),
            prompt=(
                f"Your hit can use Giant Ancestry ({found.name}: {what}; "
                f"{uses_left(actor)} uses left). Use it?"
            ),
            options=(
                DecisionOption(take, f"Use {found.name}", ()),
                DecisionOption("keep", "Not on this hit", ()),
            ),
            source_refs=(f"{GOLIATH}/giant_ancestry",),
        ),
    )
    if chosen != take:
        return (), {**record, "result": "declined" if chosen else "not_asked"}
    used, spent = spend(actor, GIANT_ANCESTRY)
    effects: list[SheetEffect] = [used]
    record |= {"result": "used", **spent}
    if found.kind == "hit_prone":
        if condition_immune(after, ConditionKind.PRONE):
            return tuple(effects), {**record, "prone": "immune"}
        if any(
            c.condition is ConditionKind.PRONE
            for c in after.stored.state.conditions or ()
        ):
            return tuple(effects), {**record, "prone": "already_prone"}

        effects.append(
            SheetEffect(
                target="prone",
                operation="apply_condition",
                value_json=json.dumps(
                    {
                        "instance_id": new_id(),
                        "condition": ConditionKind.PRONE.value,
                        "visibility": ConditionVisibility.VISIBLE.value,
                        "source": {
                            "record_key": GOLIATH,
                            "component_key": "giant_ancestry",
                        },
                    }
                ),
                subject_kind=_kind(after),
                subject_id=after.subject_id,
            )
        )
        return tuple(effects), {**record, "prone": "applied"}
    assert found.dice is not None and found.damage_type is not None  # noqa: S101
    drawn = request(
        dice,
        found.dice,
        RollRequest(
            purpose=RollPurpose.DAMAGE,
            roller=("character", str(actor.subject_id)),
            label=f"{found.name} damage",
            source_refs=(f"{GOLIATH}/giant_ancestry",),
        ),
    )
    amount = max(0, drawn.chosen)
    hit = take_damage(after, amount, found.damage_type, critical=False)
    hit = with_undead_fortitude(
        after, hit, dice, critical=False, parts=((amount, found.damage_type),)
    )
    effects.extend(hit.effects)
    record |= {"rolled": list(drawn.raw_rolls), "damage": hit.provenance()}
    reduce_ft = getattr(found.fact, "speed_reduction_ft", None)
    struck = with_effects(after, list(hit.effects)).stored.state.death_state
    if isinstance(reduce_ft, int) and not (struck is not None and struck.dead):
        effects.append(_bounded_effect(after, actor, coordination, found))
        record["speed_reduction_ft"] = reduce_ft
    return tuple(effects), record


def chill_ft(subject: TurnSubject) -> int | None:
    """Frost's Chill's Speed reduction on *subject* (:func:`_bounded_effect`),
    read from its binding's typed row: 0 when none stands, the reduction once
    per standing chill, ``None`` when one stands but the binding types no
    reduction (the move stays held). The caller floors each Speed at 0.
    Stacking is Codex's SRD interpretation under standing guidance, not an
    Owner ruling: Frost's Chill prints no limit on repeats, unlike the Slow
    mastery (equipment.md), and the no-combining rule is the spells'."""
    standing = sum(
        (e.source.record_key, e.source.component_key) == GIANT_ANCESTRY
        for e in subject.stored.state.active_effects or ()
    )
    if not standing:
        return 0
    index = subject.index
    if index is None:
        return None
    rows = [
        f
        for f in typed_facts(index, *GIANT_ANCESTRY, AncestryBenefitFact)
        if str(getattr(getattr(f, "chosen", None), "option", "")) == "frosts_chill"
    ]
    reduce_ft = getattr(rows[0], "speed_reduction_ft", None) if len(rows) == 1 else None
    if not isinstance(reduce_ft, int) or reduce_ft <= 0:
        return None
    return reduce_ft * standing


#: The standing effects :func:`speed_cut_ft` prices: Frost's Chill and Slow.
SPEED_CUTS: frozenset[tuple[str, str | None]] = frozenset(
    {GIANT_ANCESTRY, ("equipment.weapons.slow", "slow")}
)


def speed_cut_ft(subject: TurnSubject) -> int | None:
    """Every typed Speed reduction standing on *subject*, added: each Frost's
    Chill (:func:`chill_ft`) and, independently, the Slow mastery once
    (:func:`.mastery.slow_ft`). ``None`` when either is untyped (held)."""
    from afterworlds.pipeline.rpg.mastery import slow_ft

    chill, slow = chill_ft(subject), slow_ft(subject)
    return None if chill is None or slow is None else chill + slow


def chilled(profile: MoverProfile, reduce_ft: int) -> MoverProfile:
    """*profile* with every Speed reduced by *reduce_ft*, not below 0: a
    change to the Speed changes each special Speed equally
    (``rules-glossary.md`` "Changes to Your Speeds")."""
    return replace(
        profile,
        walk_ft=max(0, profile.walk_ft - reduce_ft),
        swim_ft=max(0, profile.swim_ft - reduce_ft),
        climb_ft=max(0, profile.climb_ft - reduce_ft),
        fly_ft=max(0, profile.fly_ft - reduce_ft),
    )


def chosen(state: Dnd5eCharacterState, vocabulary: str) -> set[str]:
    """The sheet's recorded *vocabulary* picks (``draconic_ancestor``,
    ``giant_ancestry``)."""
    return {
        s.value
        for c in state.choices or ()
        for s in c.selected
        if isinstance(s, VocabularyChoice) and s.vocabulary == vocabulary
    }
