"""Damage to one subject and its zero-HP consequences — CRD Issue 15c.

:func:`take_damage` derives, from the target's own exact binding and state,
the subject-addressed effects of *amount* damage of one type. The source
rules it executes, each read from typed authority:

* damage responses: immunity takes none; resistance halves, rounding down
  (``glossary.resistance/halving``); vulnerability doubles
  (``glossary.vulnerability/doubling``). Both on one type refuses: the order
  of application is prose here (``play.damage_and_healing``);
* temporary hit points absorb damage first, the rest carrying over
  (``temporary_hit_point_absorption``);
* hit points: overflow is computed before the 0 bound, then ``current`` is
  written at the typed minimum (``hit_point_bound``); ADR-0003 keeps no
  persistence floor;
* reaching 0 HP, by the subject's treatment: a character (or a monster the
  GameMaster treats as one) falls Unconscious and dying unless the remaining
  damage is at least its HP maximum (massive damage); a monster dies. A
  creature without a recorded treatment refuses;
* damage while at 0 HP: a death-save failure (two for a Critical Hit), or
  death if the damage is at least the HP maximum; it ends Stable.
* a creature's typed zero-HP save (Undead Fortitude, CRD Issue 15d):
  :func:`with_undead_fortitude` after the drop. A typed Regeneration that
  defers death (the Troll's): at 0 it falls Unconscious and only its turn's
  start decides (:func:`regenerate`); Acid or Fire taken marks its next turn
  suppressed. A template whose source replaces death at 0 HP with an untyped
  rule refuses before any die (:data:`ZERO_HP_HELD`).

The knockout alternative, death saves, stabilizing and recovery are their own
operations.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, replace
from typing import Any, Concatenate
from uuid import UUID

from afterworlds.ingestion.mechanical.representation import (
    ActionCost,
    ConditionKind,
    CreatureRegenerationFact,
    DamageAtZeroHitPointsFact,
    DamageModificationFact,
    DamageResponseFact,
    DamageResponseKind,
    DamageTerm,
    DamageType,
    DcAddend,
    EntrySection,
    EntrySubject,
    HitPointBoundFact,
    KnockoutAlternativeFact,
    KnockoutTrigger,
    MassiveDamageFact,
    RecurrenceBoundary,
    StableStateFact,
    TemporaryHitPointAbsorptionFact,
    TurnOwner,
    TurnWhich,
    ZeroHitPointOutcomeFact,
    ZeroHitPointResult,
    ZeroHitPointSaveFact,
    ZeroHitPointTrigger,
)
from afterworlds.models.dnd5e_state import (
    DeathState,
    SubjectReference,
    TurnCoordination,
)
from afterworlds.models.enums import ConditionVisibility
from afterworlds.models.rpg import SheetEffect
from afterworlds.pipeline.rpg import (
    familiars,
    grants,
    lifecycle,
    open_maximum,
    orc,
    prose_holds,
    rest_marks,
    split,
    troll_limbs,
)
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    Operation,
    RefusalKind,
    certify,
)
from afterworlds.pipeline.rpg.conditions import cannot_act, effective
from afterworlds.pipeline.rpg.defense import (
    CREATURE_DAMAGE_REACTIONS,
    MISSILE_ITEMS,
    REACTION_ITEMS,
    _held_features,
    active_items,
    damage_responses,
    facts_of,
    storms_thunder,
)
from afterworlds.pipeline.rpg.defense import template as template_of
from afterworlds.pipeline.rpg.dice import DiceService
from afterworlds.pipeline.rpg.ids import new_id
from afterworlds.pipeline.rpg.mastery import other_effects
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.coordination import reaction_spent
from afterworlds.services.dnd5e_state.turn import (
    TurnCharacter,
    TurnCreature,
    TurnSubject,
)

__all__ = [
    "DAMAGE_PROCEDURE",
    "ZERO_HP_HELD",
    "DamageTaken",
    "knockout_rule",
    "may_wake_at_turn_start",
    "possible_conditions",
    "preflight",
    "regenerate",
    "regeneration",
    "settles_at_turn_start",
    "take_damage",
    "undead_fortitude",
    "with_relentless_rage",
    "with_undead_fortitude",
]

_RULES = "play.damage_and_healing"
#: Orc Relentless Endurance (character-origins.md:323, :mod:`.orc`): typed
#: (C24), offered after Relentless Rage (:func:`with_relentless_rage`);
#: untyped, damage that can drop an Orc to 0 refuses (:func:`preflight` by the
#: damage's maximum, :func:`take_damage` by the drop).
RELENTLESS_ENDURANCE = orc.RELENTLESS_ENDURANCE
#: Retaliation answers damage "from a creature that is within 5 feet"
#: (classes.md:365); it states no sight requirement, so a hidden roll is no
#: reason to rule it out, only a source stated beyond 5 feet.
RETALIATION = "classes.barbarian.path_of_the_berserker.retaliation"


def reaction_gone(coordination: TurnCoordination | None, target: TurnSubject) -> bool:
    """Whether *target*'s Reaction is spent in *coordination*'s encounter."""
    ref = SubjectReference(
        kind="character" if isinstance(target, TurnCharacter) else "creature",
        subject_id=target.subject_id,
    )
    return coordination is not None and reaction_spent(coordination, ref)


def most_damage(terms: Sequence[DamageTerm], *, critical: bool = True) -> int | None:
    """The most *terms* can total, a Critical Hit's doubled dice included when
    *critical*; ``None`` when a term has a runtime addend or no amount."""
    total = 0
    for term in terms:
        dice = term.dice
        if dice is None:
            amount = term.constant if term.constant is not None else term.average
            if term.addends or amount is None:
                return None
            total += amount
            continue
        if term.addends:
            return None
        faces = int(dice.die.value[1:]) * dice.count * (2 if critical else 1)
        total += faces + dice.modifier + (term.constant or 0)
    return total


#: Procedure components this module implements (certified with the operation).
DAMAGE_PROCEDURE: tuple[tuple[str, str], ...] = (
    ("glossary.resistance", "halving"),
    ("glossary.vulnerability", "doubling"),
    ("glossary.immunity", "no_effect"),
    (_RULES, "lost_first"),
    (_RULES, "hit_points"),
    (_RULES, "falling_unconscious"),
    (_RULES, "monster_death"),
    (_RULES, "massive_damage"),
    (_RULES, "damage_at_0_hit_points"),
    (_RULES, "stable"),
    (_RULES, "order_of_application"),
)


def _refuse(kind: RefusalKind, detail: str) -> AdjudicationRefusal:
    return AdjudicationRefusal(kind, detail)


def _one[T](index: AuthorityIndex, component: str, family: type[T]) -> T:
    found = [f for f in facts_of(index, _RULES, component) if isinstance(f, family)]
    if len(found) != 1:
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY,
            f"{_RULES}/{component} states no single {family.__name__}",
        )
    return found[0]


def _modification(
    index: AuthorityIndex, record: str, component: str
) -> DamageModificationFact:
    found = [
        f
        for f in facts_of(index, record, component)
        if isinstance(f, DamageModificationFact)
    ]
    if len(found) != 1:
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY, f"{record}/{component} is not typed"
        )
    return found[0]


def _modified(
    index: AuthorityIndex, amount: int, responses: tuple[DamageResponseKind, ...]
) -> int:
    if DamageResponseKind.IMMUNITY in responses:
        return 0
    resist = DamageResponseKind.RESISTANCE in responses
    vulnerable = DamageResponseKind.VULNERABILITY in responses
    if resist and vulnerable:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            "resistance and vulnerability to one damage type need the prose order "
            "of application",
        )
    if resist:
        f = _modification(index, "glossary.resistance", "halving")
        return amount * f.factor.numerator // f.factor.denominator
    if vulnerable:
        f = _modification(index, "glossary.vulnerability", "doubling")
        return amount * f.factor.numerator // f.factor.denominator
    return amount


@dataclass(frozen=True)
class DamageTaken:
    """What one subject took and what followed."""

    rolled: int
    taken: int
    responses: tuple[str, ...]
    outcome: str
    effects: tuple[SheetEffect, ...]
    #: Relentless Rage's choice and save at this drop to 0 Hit Points, if
    #: offered (:func:`with_relentless_rage`).
    relentless: dict[str, object] | None = None
    #: Undead Fortitude at this drop to 0 Hit Points, if the target holds it
    #: (:func:`with_undead_fortitude`).
    fortitude: dict[str, object] | None = None
    #: Relentless Endurance at this drop to 0 Hit Points, if the target is an
    #: Orc with it typed (:func:`with_relentless_rage`).
    endurance: dict[str, object] | None = None
    #: The player character's current Hit Points as the hit found them, for
    #: the Writer's "before → after" (:func:`_character_before`); None for a
    #: creature, whose Hit Points the player never sees.
    hit_points_before: int | None = None
    #: Which character took the hit (presentation: only the acting
    #: character's hits are "you", :func:`adapter.own_damage`), and its
    #: temporary Hit Points as the hit found them, when it had any.
    character_id: UUID | None = None
    temporary_hit_points_before: int | None = None
    #: The damage as rolled before a save (or Evasion) halved it; ``rolled``
    #: is then the halved amount the responses applied to (#256 review).
    rolled_before_save: int | None = None
    #: #231 M2 gear: Oil's extra Fire damage this Fire damage set off
    #: (:func:`_burning_oil`), already inside ``rolled`` and ``taken``.
    burning_oil: dict[str, object] | None = None

    def provenance(self) -> dict[str, object]:
        out: dict[str, object] = {
            "rolled": self.rolled,
            "taken": self.taken,
            "responses": list(self.responses),
            "outcome": self.outcome,
        }
        if self.rolled_before_save is not None:
            out["rolled_before_save"] = self.rolled_before_save
        if self.hit_points_before is not None:
            out["hit_points_before"] = self.hit_points_before
        if self.character_id is not None:
            out["character_id"] = str(self.character_id)
        if self.temporary_hit_points_before:
            out["temporary_hit_points_before"] = self.temporary_hit_points_before
        if self.relentless is not None:
            out["relentless_rage"] = self.relentless
        if self.fortitude is not None:
            out["undead_fortitude"] = self.fortitude
        if self.endurance is not None:
            out["relentless_endurance"] = self.endurance
        if self.burning_oil is not None:
            out["burning_oil"] = self.burning_oil
        return out


def _as_character(target: TurnSubject) -> bool:
    if not isinstance(target, TurnCreature):
        # #231 M2 (A-33): a classed companion follows the treatment the
        # GameMaster recorded for it at bind (``playing-the-game.md``:1215).
        found = target.zero_hit_point_treatment
        return True if found is None else found.as_character
    treatment = target.stored.state.zero_hit_point_treatment
    if treatment is None:
        raise _refuse(
            RefusalKind.MISSING_STATE,
            f"creature {target.subject_id} has no recorded zero-HP treatment "
            "(character or monster); its template's location does not decide it",
        )
    return treatment.as_character


def bloodied(subject: TurnSubject) -> bool:
    """Whether *subject* is Bloodied: *"half its Hit Points or fewer
    remaining"* (``glossary.bloodied``, ``play.damage_and_healing/bloodied``).
    The universal adapter procedure over its recorded Hit Points, certified
    with those components: current against half the current maximum (less
    any reduction), in integers; temporary Hit Points are not Hit Points
    (``temporary_hit_points``). Read from the turn's advanced state."""
    hp = subject.stored.state.hit_points
    if hp is None:
        raise _refuse(RefusalKind.MISSING_STATE, "the subject records no hit points")
    return 2 * hp.current <= hp.maximum - (hp.maximum_reduction or 0)


def fixed_part(term: DamageTerm) -> int | None:
    """A printed damage term's fixed amount: its constant, or for a flat
    printed amount (*"1 Piercing damage"*: an average and no dice) that
    amount; ``None`` when the term types neither dice nor an amount."""
    if term.constant is not None:
        return term.constant
    if term.dice is None:
        return term.average
    return 0


def extra_most(target: TurnSubject, damage_type: DamageType) -> int:
    """The most :func:`take_damage` adds to damage of *damage_type* on
    *target* before its responses: a Fire part sets off a coating of Oil
    (:func:`_burning_oil`), its typed extra Fire with it. Every pre-roll
    bound adds this (:func:`preflight`, :func:`.fiend.refuse_before`)."""
    if damage_type is not DamageType.FIRE:
        return 0
    from afterworlds.pipeline.rpg import thrown

    oil = thrown.oiled(target)
    return oil[1] if oil is not None else 0


def oil_most(target: TurnSubject, light: str | None = None) -> int:
    """The most a coating of Oil can add to what *target* takes from a hit
    with any Fire part, after Fire's typed response (0 when Immune; the Fire
    part's own rounding counted, so it bounds ``m(fire + oil) - m(fire)`` for
    any Fire part). Every pre-roll bound adds it on top of the hit's own when
    Fire is possible (:func:`preflight`, :func:`.fiend._could_drop`)."""
    oil = extra_most(target, DamageType.FIRE)
    if not oil or target.index is None:
        return 0
    responses = damage_responses(target, DamageType.FIRE, light)
    return max(
        _modified(target.index, oil + k, responses)
        - _modified(target.index, k, responses)
        for k in (0, 1)
    )


def fire_possible(types: Iterable[DamageType | None]) -> bool:
    """Whether a hit of *types* can deal Fire (``None``: chosen at use)."""
    return any(t is None or t is DamageType.FIRE for t in types)


def preflight(
    target: TurnSubject,
    damage_type: DamageType,
    *,
    relentless: bool = False,
    light: str | None = None,
    attack: str | None = None,
    most: int | None = None,
    reaction_spent: bool = False,
    within_5_feet: bool | None = None,
    retaliation: bool = False,
    creature: bool = True,
    kills_at_zero: bool = False,
    hit_types: Iterable[DamageType | None] | None = None,
    endurance: bool | None = None,
) -> None:
    """Every refusal :func:`take_damage` could raise for *target* and
    *damage_type*, raised now, before any die is rolled: the recorded state the
    lifecycle needs, the zero-HP treatment and the damage responses.
    *relentless*: the route offers Relentless Rage's save at a drop to 0
    (:func:`with_relentless_rage`, shown, with a decision source). *light*:
    the target's light, where the route carries it (``damage_responses``).
    *attack*: ``"melee"`` or ``"ranged"`` for an attack's damage, ``None``
    otherwise. *most*: the most the whole damage can total, where the route
    knows it. *reaction_spent*: the target's Reaction is spent, so no
    Reaction of its can answer (#231 M1), as when a condition keeps it from
    taking Reactions. *within_5_feet*: whether the source is within 5 feet of
    the target, as the selection states (``None``: not stated); ``False``
    rules out Retaliation (:data:`RETALIATION`). A hidden roll rules out no
    Reaction: an eligible one is held here, before any die. *retaliation*:
    the route offers Retaliation to the damaged character's player after the
    damage (:mod:`.retaliation`, typed under the binding), so it is not held.
    *creature*: the damage is a creature's roll; ``False`` for a fall (#231
    M1), which no Reaction to a creature's damage roll can answer.
    *kills_at_zero*: the attack's own clause kills the target at 0 Hit
    Points, whatever its zero-HP treatment. *hit_types*: every type the whole
    hit can deal, where it has several (``None`` in it: chosen at use); by
    default only *damage_type*. *endurance*: the route offers an Orc's
    Relentless Endurance at a drop to 0 (default *relentless*); a classed
    companion's is the GameMaster's (:func:`.orc.gm_asks`, #231 M2)."""
    familiars.no_zero_hp_path(target, "damage")
    index = target.index
    if index is None:
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY, "the target's authority is not resolved"
        )
    state = target.stored.state
    missing = [
        name
        for name, value in (
            ("hit_points", state.hit_points),
            ("conditions", state.conditions),
            ("death_state", state.death_state),
        )
        if value is None
    ]
    if missing:
        raise _refuse(
            RefusalKind.MISSING_STATE, f"the target records no {', '.join(missing)}"
        )
    _as_character(target)
    if isinstance(target, TurnCreature):
        if attack is not None:  # an attack roll's hit, before its damage
            prose_holds.refuse_hit_reaction(target, reaction_spent)
        held = ZERO_HP_HELD.get(template_of(target))
        regenerates = regeneration(target)
        if regenerates is not None and _death_deferred(regenerates[1]):
            _falling_rule(index)  # it falls Unconscious at 0 instead of dying
        elif held is not None:
            raise _refuse(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"{template_of(target)}'s {held} replaces death at 0 Hit Points "
                "and is not typed under this binding",
            )
        fortitude = undead_fortitude(target)
        if fortitude is not None:
            from afterworlds.pipeline.rpg import saves

            # Its save's contributors refuse now, before any die (any DC).
            saves.prepare(target, fortitude[1].save, fortitude[1].dc.base, fortitude[0])
    from afterworlds.pipeline.rpg import rage

    done = rage.executed(target)  # its Resistance is a damage response
    if isinstance(target, TurnCharacter):
        rage.before_damage(target, relentless)
        # A creature's damage roll; a fall (creature=False) is none.
        reacting = (
            sorted(_held_features(target, index) & CREATURE_DAMAGE_REACTIONS)
            if creature
            else []
        )
        if within_5_feet is False or retaliation:
            reacting = [r for r in reacting if r != RETALIATION]
        if (
            creature
            and not reaction_spent
            and cannot_act(target, ActionCost.REACTION) is None
        ):
            # A subclass the sheet leaves unchosen could hold one (#231 AC2).
            grants.refuse_unchosen_subclass(
                index,
                target.stored.state,
                lambda k: k in CREATURE_DAMAGE_REACTIONS
                and not (k == RETALIATION and (within_5_feet is False or retaliation)),
            )
        # #231 M2: on a creature attack's hit its own offer answers it
        # (:func:`.species_traits.storm_plan`); every other route keeps this.
        from afterworlds.pipeline.rpg import species_traits

        if (
            creature
            and storms_thunder(target.stored.state)
            and not species_traits.storm_answered(target)
        ):
            reacting.append("character_origins.goliath/giant_ancestry")
        if attack == "ranged":
            reacting += active_items(target, REACTION_ITEMS)
        if (
            reacting
            and not reaction_spent
            and cannot_act(target, ActionCost.REACTION) is None
        ):
            raise _refuse(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"the target's {reacting[0]} can answer a creature's damage roll "
                "with a Reaction and is not executable here",
            )
        missiles = MISSILE_ITEMS - REACTION_ITEMS if attack == "ranged" else ()
        for item in active_items(target, missiles):
            raise _refuse(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"the target's magic item {item} can change the damage of a "
                "Ranged weapon's attack and is not executable here",
            )
    from afterworlds.pipeline.rpg import dodge

    # #231 M2: Dodge changes no damage; a drop it can't survive ends it below.
    unexecuted = [
        e
        for e in other_effects(target)
        if e.instance_id not in done and e.instance_id not in dodge.ids(target)
    ]
    if unexecuted:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"the target's active effect {unexecuted[0].source.record_key} can "
            "change the damage it takes and is not executable here",
        )
    responses = damage_responses(target, damage_type, light)
    _modified(index, 1, responses)
    # This type's bound after its response. Each type the damage can deal is
    # preflighted with the whole *most*, so the largest of these bounds every
    # mix of types (each part's response at most the largest factor); a
    # coating of Oil adds its Fire after Fire's own response on every pass of
    # a hit that can deal Fire, whichever type's response is the larger.
    oil = oil_most(target, light) if fire_possible(hit_types or (damage_type,)) else 0
    taken_most = None if most is None else _modified(index, most, responses) + oil
    # Split's Reaction (#231 M1): an Immunity still "subjects" it to the damage.
    split.before_damage(target, damage_type, taken_most, reaction_spent)
    if isinstance(target, TurnCharacter):
        # After the responses: a Vulnerable Orc's bound doubles, a Resistant
        # one's halves, before any die (its Turn sums these, ``orc.judging``).
        orc.before_damage(
            target, taken_most, relentless if endurance is None else endurance
        )
        if DamageResponseKind.IMMUNITY not in responses:
            # #231 M1 AC2: no death read from a maximum an open increase may raise.
            open_maximum.before_damage(target, taken_most, kills_at_zero)
    # Prose traits this damage can reach (#231 M1, WS-D): by type, and by
    # what the hit can total after this type's response.
    prose_holds.refuse_damage(target, damage_type)
    if DamageResponseKind.IMMUNITY not in responses:
        prose_holds.refuse_drop(target, taken_most, kills_at_zero=kills_at_zero)
        if (
            damage_type is DamageType.SLASHING  # each type is checked in turn
            and troll_limbs.severance(target) is None
        ):
            prose_holds.refuse_limbs(target, taken_most)
    for eff in effective(target, index):
        for fact in facts_of(index, f"glossary.{eff.condition.value}"):
            if isinstance(fact, DamageResponseFact):
                raise _refuse(
                    RefusalKind.UNSUPPORTED_CAPABILITY,
                    f"the target's {eff.condition.value} condition changes the "
                    "damage it takes and is not executable here",
                )
    for component, family in (
        ("lost_first", TemporaryHitPointAbsorptionFact),
        ("hit_points", HitPointBoundFact),
        ("massive_damage", MassiveDamageFact),
        ("damage_at_0_hit_points", DamageAtZeroHitPointsFact),
        ("stable", StableStateFact),
    ):
        _one(index, component, family)


def possible_conditions(target: TurnSubject) -> frozenset[ConditionKind]:
    """Every condition damage could apply to *target*: Unconscious on falling
    to 0 Hit Points, unless it is treated as a monster (which dies) whose
    death its Regeneration does not defer."""
    if isinstance(target, TurnCreature):
        treatment = target.stored.state.zero_hit_point_treatment
        regenerates = regeneration(target)
        deferred = regenerates is not None and _death_deferred(regenerates[1])
        if treatment is not None and not treatment.as_character and not deferred:
            return frozenset()
    return frozenset({ConditionKind.UNCONSCIOUS})


def knockout_rule(target: TurnSubject) -> KnockoutAlternativeFact:
    """The typed knockout alternative (``knocking_out``), or a refusal."""
    assert target.index is not None
    rule = _one(target.index, "knocking_out", KnockoutAlternativeFact)
    if (
        rule.trigger is not KnockoutTrigger.WOULD_REDUCE_TO_ZERO_HIT_POINTS
        or rule.condition is not ConditionKind.UNCONSCIOUS
    ):
        raise _refuse(RefusalKind.MISSING_AUTHORITY, "the knockout is not typed")
    return rule


def _stops_rest[**P](
    resolve: Callable[Concatenate[TurnSubject, P], DamageTaken],
) -> Callable[Concatenate[TurnSubject, P], DamageTaken]:
    """Taking any damage stops the target's running rest (CRD Issue 15d,
    ``rules-glossary.md``:1047, :1291): recorded with the damage itself."""

    def stopping(
        target: TurnSubject, /, *args: P.args, **kwargs: P.kwargs
    ) -> DamageTaken:
        done = resolve(target, *args, **kwargs)
        if done.taken <= 0:
            return done
        marked = rest_marks.stopped(target, "taking_damage")
        return replace(done, effects=(*done.effects, *marked)) if marked else done

    return stopping


def _ends_rage[**P](
    resolve: Callable[Concatenate[TurnSubject, P], DamageTaken],
) -> Callable[Concatenate[TurnSubject, P], DamageTaken]:
    """Damage that leaves a raging character with a condition Rage's typed
    early end names (Unconscious brings Incapacitated) ends the Rage in the
    same mutation (CRD Issue 15d, ``classes.md``:250)."""

    def ending(
        target: TurnSubject, /, *args: P.args, **kwargs: P.kwargs
    ) -> DamageTaken:
        from afterworlds.pipeline.rpg import rage, species_traits

        done = resolve(target, *args, **kwargs)
        if not isinstance(target, TurnCharacter):
            return done
        offered = bool(kwargs.get("relentless", False))
        ended = rage.ended_by(target, done.effects, offered)
        if ended:
            done = replace(done, effects=(*done.effects, ended))
        # #231 M2: Draconic Flight ends when its holder is Incapacitated.
        flown = species_traits.ended_by(target, done.effects)
        if flown:
            done = replace(done, effects=(*done.effects, *flown))
        from afterworlds.pipeline.rpg import channel_divinity, dodge

        # #231 M2 Paladin: Divine Sense ends when its holder is Incapacitated.
        sensed = channel_divinity.ended_by(target, done.effects)
        if sensed:
            done = replace(done, effects=(*done.effects, *sensed))

        # #231 M2 everyday: Dodge's benefits are lost when Incapacitated.
        dodged = dodge.ended_by(target, done.effects)
        return replace(done, effects=(*done.effects, *dodged)) if dodged else done

    return ending


#: Outcomes in which the damage killed the subject.
_DIED = frozenset({"died", "died_by_attack", "died_massive_damage"})


def _held_traits[**P](
    resolve: Callable[Concatenate[TurnSubject, P], DamageTaken],
) -> Callable[Concatenate[TurnSubject, P], DamageTaken]:
    """Fail closed where the preflight's bound could not see the outcome (a
    Turn's earlier hit, a bound below the dice): a death that fires a Death
    Burst, a Hydra's damage it cannot keep under 25 a turn, a Gift of the
    Protectors holder's drop to 0 (#231 M1, :mod:`.prose_holds`)."""

    def holding(
        target: TurnSubject, /, *args: P.args, **kwargs: P.kwargs
    ) -> DamageTaken:
        hp = target.stored.state.hit_points
        done = resolve(target, *args, **kwargs)
        if done.taken <= 0 or hp is None:
            return done
        if done.outcome in _DIED and prose_holds.dies_trigger(target) is not None:
            prose_holds.refuse_drop(target, None)
        template = template_of(target) if isinstance(target, TurnCreature) else ""
        limit = prose_holds.MULTIPLE_HEADS.get(template)
        if limit is not None and (done.taken >= limit or hp.current < hp.maximum):
            prose_holds.refuse_drop(target, None)
        if done.outcome == "unconscious_and_dying":
            prose_holds.refuse_drop(target, None, survived=True)
        return done

    return holding


def _character_before[**P](
    resolve: Callable[Concatenate[TurnSubject, P], DamageTaken],
) -> Callable[Concatenate[TurnSubject, P], DamageTaken]:
    """Record the player character's Hit Points before the hit (presentation
    only: the Writer's damage line, :func:`adapter.own_damage`)."""

    def recording(
        target: TurnSubject, /, *args: P.args, **kwargs: P.kwargs
    ) -> DamageTaken:
        hp = target.stored.state.hit_points
        done = resolve(target, *args, **kwargs)
        if not isinstance(target, TurnCharacter) or hp is None:
            return done
        return replace(
            done,
            hit_points_before=hp.current,
            character_id=target.subject_id,
            temporary_hit_points_before=hp.temporary,
        )

    return recording


def with_relentless_rage(
    target: TurnSubject, taken: DamageTaken, dice: DiceService
) -> DamageTaken:
    """*taken* after Relentless Rage's choice and save, where *taken* drops
    *target* (as it stood before the damage) to 0 Hit Points without killing
    it outright and it was raging with the feature (:func:`.rage.relentless_rage`);
    then, still at 0, an Orc's Relentless Endurance (:func:`.orc.relentless_endurance`,
    #231 M1): on Rage's failure or decline it can still drop to 1 Hit Point.
    *taken* unchanged otherwise. Called once per hit, after
    ``take_damage(..., relentless=True)``, by routes that checked
    ``preflight(..., relentless=True)``."""
    from afterworlds.pipeline.rpg import rage

    if not isinstance(target, TurnCharacter) or taken.outcome != (
        "unconscious_and_dying"
    ):
        return taken
    found = rage.relentless_rage(target, taken.effects, dice)
    if found is not None:
        effects, record = found
        if record["result"] == "succeeded":
            return replace(
                taken, effects=effects, outcome="relentless_rage", relentless=record
            )
        taken = replace(taken, effects=effects, relentless=record)
    endured = orc.relentless_endurance(target, taken.effects, dice)
    if endured is None:
        return taken
    effects, record = endured
    outcome = "relentless_endurance" if record["result"] == "used" else taken.outcome
    return replace(taken, effects=effects, outcome=outcome, endurance=record)


#: Templates whose source replaces death at 0 Hit Points with a rule no
#: binding types yet: damage to them refuses before any die rather than
#: recording a generic monster death (CRD Issue 15d, #231 Milestone 1).
#: A Regeneration row holds only under a binding that doesn't type it (C20);
#: typed (C21) it executes (:func:`regenerate`).
#: shortcut: keyed by reviewed template; Misty Escape stays held until typed.
ZERO_HP_HELD: dict[str, str] = {
    "monsters.troll.troll": "Regeneration",  # monsters-A-Z.md:17248
    "monsters.troll.troll_limb": "Regeneration",  # :17329
    "monsters.vampires.vampire": "Misty Escape",  # :17693
}

#: Outcomes in which damage reduced the subject to 0 Hit Points.
_REDUCED_TO_ZERO = frozenset({"died", "died_massive_damage", "unconscious_and_dying"})
#: The effects a drop to 0 writes, which "drops to 1 Hit Point instead" undoes.
_DROP_TARGETS = frozenset({"current_hp", "death_state", "unconscious"})


def undead_fortitude(
    target: TurnSubject,
) -> tuple[str, ZeroHitPointSaveFact] | None:
    """The typed zero-HP save *target*'s template prints (Undead Fortitude,
    monsters-A-Z.md:19481, :19555) and its source reference; ``None`` for a
    character or a template typing none. A shape not executed here refuses."""
    if not isinstance(target, TurnCreature) or target.index is None:
        return None
    template = template_of(target)
    found = [
        f
        for f in facts_of(target.index, template)
        if isinstance(f, ZeroHitPointSaveFact)
    ]
    if not found:
        return None
    fact = found[0]
    if (
        len(found) != 1
        or fact.section is not EntrySection.TRAIT
        or fact.subject is not EntrySubject.SELF
        or fact.trigger
        is not ZeroHitPointTrigger.DAMAGE_REDUCES_SUBJECT_TO_ZERO_HIT_POINTS
        or fact.dc.plus is not DcAddend.DAMAGE_TAKEN
        or not fact.on_success.instead_of_zero_hit_points
    ):
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{template}'s zero-HP save is typed in a shape not executed here",
        )
    return f"{template}/{fact.entry}", fact


def with_undead_fortitude(
    target: TurnSubject,
    taken: DamageTaken,
    dice: DiceService,
    *,
    critical: bool,
    parts: tuple[tuple[int, DamageType], ...],
) -> DamageTaken:
    """*taken* after Undead Fortitude, where it reduced *target* (a creature
    holding it) to 0 Hit Points: *"it makes a Constitution saving throw (DC 5
    plus the damage taken) unless the damage is Radiant or from a Critical
    Hit. On a successful save, the zombie drops to 1 Hit Point instead."*
    *parts*: the damage's ``(amount, type)`` terms as rolled. *taken*
    unchanged otherwise. Called once per damage, after ``take_damage``, by
    routes that checked :func:`preflight`."""
    found = undead_fortitude(target)
    if found is None:
        return taken
    source, fact = found
    if taken.outcome == "died_by_attack":
        # Both rules trigger on the same reduction; their order is the GM's.
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"an attack's own death at 0 Hit Points against {source}",
        )
    if taken.outcome not in _REDUCED_TO_ZERO:
        return taken
    assert target.index is not None
    record: dict[str, object] = {"source": source, "taken": taken.taken}
    # Player-favorable reading (Owner direction for 15d): any Radiant part
    # the zombie actually takes makes "the damage" Radiant.
    radiant = any(
        kind is fact.unless.damage_type
        and _modified(target.index, max(0, amount), damage_responses(target, kind)) > 0
        for amount, kind in parts
    )
    if critical and fact.unless.critical_hit:
        record["result"] = "excluded_critical_hit"
        return replace(taken, fortitude=record)
    if radiant:
        record["result"] = f"excluded_{fact.unless.damage_type.value}"
        return replace(taken, fortitude=record)
    from afterworlds.pipeline.rpg import saves

    dc = fact.dc.base + taken.taken
    rolled = saves.roll(saves.prepare(target, fact.save, dc, source), dice)
    record |= {"dc": dc, "save": rolled.provenance()}
    if not rolled.succeeded:
        record["result"] = "failed"
        return replace(taken, fortitude=record)
    kept = tuple(e for e in taken.effects if e.target not in _DROP_TARGETS)
    hit_points = SheetEffect(
        target="current_hp",
        operation="set",
        value_json=json.dumps(fact.on_success.set_hit_points),
        subject_kind="creature",
        subject_id=target.subject_id,
    )
    record |= {"result": "succeeded", "hit_points": fact.on_success.set_hit_points}
    return replace(
        taken,
        effects=(*kept, hit_points),
        outcome="undead_fortitude",
        fortitude=record,
    )


def _burning_oil[**P](
    resolve: Callable[Concatenate[TurnSubject, P], DamageTaken],
) -> Callable[Concatenate[TurnSubject, P], DamageTaken]:
    """#231 M2 gear: a target covered in Oil that takes Fire damage (a Fire
    part it takes after its responses) takes the coating's typed extra Fire
    damage with it, as one more part of the same damage (``equipment.md``
    Oil, :func:`.thrown.oiled`). Every fire source passes here; the extra
    part is added once and never sets itself off again. Callers pass the
    amount and type positionally."""

    def burning(
        target: TurnSubject, /, *args: P.args, **kwargs: P.kwargs
    ) -> DamageTaken:
        from afterworlds.pipeline.rpg import thrown

        found = thrown.oiled(target)
        index = target.index
        if found is None or index is None:
            return resolve(target, *args, **kwargs)
        amount, kind = args[0], args[1]
        more: Any = kwargs.get("more", ())
        light: Any = kwargs.get("light")
        fire = damage_responses(target, DamageType.FIRE, light)
        for p, t in ((amount, kind), *more):
            # take_damage's amounts are ints; P.args erases that type.
            if not isinstance(p, int):
                raise TypeError(f"a damage amount is an int, not {p!r}")
            if t is DamageType.FIRE and _modified(index, max(0, p), fire) > 0:
                break
        else:
            return resolve(target, *args, **kwargs)
        effect, extra = found
        widened: Any = {**kwargs, "more": (*more, (extra, DamageType.FIRE))}
        done = resolve(target, *args, **widened)
        record: dict[str, object] = {
            "source": f"{effect.source.record_key}/{effect.source.component_key}",
            "instance_id": effect.instance_id,
            "extra": extra,
            "taken": _modified(index, extra, fire),
        }
        return replace(done, burning_oil=record)

    return burning


@_character_before
@_stops_rest
@_ends_rage
@_held_traits
@_burning_oil
def take_damage(
    target: TurnSubject,
    amount: int,
    damage_type: DamageType,
    *,
    critical: bool,
    knock_out: bool = False,
    more: tuple[tuple[int, DamageType], ...] = (),
    dies_at_zero: bool = False,
    relentless: bool = False,
    light: str | None = None,
) -> DamageTaken:
    """The effects on *target* of *amount* damage of *damage_type* (and of
    each further ``(amount, type)`` in *more*: one hit's other damage terms),
    or a typed refusal. Pure: nothing is written. *relentless*: the caller
    applies :func:`with_relentless_rage` to the result.

    Responses apply per type; the hit's damage is then one amount, so
    temporary hit points, the bound, massive damage and every zero-HP
    consequence are judged once per hit (``play.damage_and_healing``).
    *dies_at_zero*: the attack's own clause, *"The target dies if it is
    reduced to 0 Hit Points by this attack"*, replaces falling Unconscious."""
    familiars.no_zero_hp_path(target, "damage")
    index = target.index
    if index is None:
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY, "the target's authority is not resolved"
        )
    state = target.stored.state
    hp = state.hit_points
    if hp is None:
        raise _refuse(RefusalKind.MISSING_STATE, "the target records no hit points")
    regenerates = regeneration(target)
    # "dies only if it starts its turn with 0 Hit Points and doesn't
    # regenerate": every other death at 0 is set aside (Codex, C21).
    deferred = regenerates is not None and _death_deferred(regenerates[1])
    found: list[DamageResponseKind] = []
    taken = 0
    slashing = 0
    suppressing = False
    parts: list[tuple[int, DamageType]] = []
    for part, part_type in ((amount, damage_type), *more):
        # As the Turn left it: an earlier hit may have put it below its maximum.
        prose_holds.refuse_damage(target, part_type)
        part_responses = damage_responses(target, part_type, light)
        found += part_responses
        part_taken = _modified(index, max(0, part), part_responses)
        taken += part_taken
        parts.append((part_taken, part_type))
        slashing += part_taken if part_type is DamageType.SLASHING else 0
        suppressing |= (
            regenerates is not None
            and part_taken > 0
            and part_type in regenerates[1].suppressed_by
        )
    responses = tuple(found)
    # Typed, Loathsome Limbs counts the turn's Slashing (troll_limbs); untyped,
    # the hit as rolled, on the troll as the Turn left it, is held.
    tally = troll_limbs.slashing_effect(target, parts)
    if troll_limbs.severance(target) is None:
        prose_holds.refuse_limbs(target, slashing)
    amount += sum(part for part, _ in more)
    kind: str = "character" if not isinstance(target, TurnCreature) else "creature"
    subject = {"subject_kind": kind, "subject_id": target.subject_id}

    def effect(target_field: str, operation: str, value: object) -> SheetEffect:
        return SheetEffect(
            target=target_field,
            operation=operation,  # type: ignore[arg-type]
            value_json=json.dumps(value),
            **subject,  # type: ignore[arg-type]
        )

    effects: list[SheetEffect] = []
    if suppressing:
        # Its Regeneration "doesn't function on the troll's next turn".
        effects.append(effect("regeneration_suppressed", "set", True))
    if tally is not None:
        effects.append(tally)
    absorb = _one(index, "lost_first", TemporaryHitPointAbsorptionFact)
    remaining = taken
    if absorb.absorbed_first and hp.temporary and remaining:
        absorbed = min(hp.temporary, remaining)
        remaining -= absorbed
        effects.append(effect("temporary_hp", "set", hp.temporary - absorbed))
        if not absorb.overflow_to_hit_points:
            remaining = 0
    floor = _one(index, "hit_points", HitPointBoundFact).minimum_current
    at_zero = hp.current <= floor
    # At 0 Hit Points any damage taken is judged below, whatever temporary
    # Hit Points absorbed of it (the temporary loss stays spent).
    if remaining == 0 and not (at_zero and taken > 0):
        return DamageTaken(
            amount, taken, tuple(r.value for r in responses), "absorbed", tuple(effects)
        )

    maximum = hp.maximum - (hp.maximum_reduction or 0)
    death = state.death_state

    if at_zero:
        # Already at 0 Hit Points.
        rule = _one(index, "damage_at_0_hit_points", DamageAtZeroHitPointsFact)
        if deferred:
            # No death-save failure and no death: only its turn's start decides.
            dead = death is not None and death.dead
            return DamageTaken(
                amount,
                taken,
                tuple(r.value for r in responses),
                "already_dead" if dead else "damaged_at_0_regenerating",
                () if dead else tuple(effects),
            )
        if not _as_character(target):
            return DamageTaken(
                amount, taken, tuple(r.value for r in responses), "already_dead", ()
            )
        if death is None:
            raise _refuse(
                RefusalKind.MISSING_STATE, "the target records no death state"
            )
        if death.dead:
            return DamageTaken(
                amount, taken, tuple(r.value for r in responses), "already_dead", ()
            )
        stable = _one(index, "stable", StableStateFact)
        failures = death.failures + (
            rule.critical_hit_failures if critical else rule.failures
        )
        # "damage that equals or exceeds your Hit Point maximum": the damage
        # taken, after its responses, not what temporary Hit Points left.
        dead = taken >= maximum or failures >= 3
        if failures < 3 and dead:
            open_maximum.unanswered_death(target)  # its preflight ruled it out
        new = DeathState(
            successes=death.successes,
            failures=min(failures, 3),
            stable=death.stable and not stable.damage_ends_stable,
            dead=dead,
        )
        effects.append(effect("death_state", "set", new.model_dump()))
        outcome = "died" if dead else "death_save_failure"
        return DamageTaken(
            amount, taken, tuple(r.value for r in responses), outcome, tuple(effects)
        )

    new_current = hp.current - remaining
    if new_current > floor:
        effects.append(effect("current_hp", "set", new_current))
        return DamageTaken(
            amount, taken, tuple(r.value for r in responses), "damaged", tuple(effects)
        )

    if knock_out:
        # The attacker reduces it to the typed Hit Points instead, Unconscious;
        # it starts a Short Rest (its recovery instance is this condition).
        knockout = knockout_rule(target)
        effects.append(effect("current_hp", "set", knockout.set_hit_points))
        effects.append(
            effect(
                "unconscious",
                "apply_condition",
                {
                    "instance_id": new_id(),
                    "condition": ConditionKind.UNCONSCIOUS.value,
                    "visibility": ConditionVisibility.VISIBLE.value,
                    "source": {"record_key": _RULES, "component_key": "knocking_out"},
                },
            )
        )
        return DamageTaken(
            amount,
            taken,
            tuple(r.value for r in responses),
            "knocked_out",
            tuple(effects),
        )

    if orc.unanswered(target, relentless):
        # Its preflight allowed only damage that could not drop it this far.
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"the target's species trait {RELENTLESS_ENDURANCE} can answer this "
            "drop to 0 Hit Points and is not executable here",
        )
    # Reaching 0 Hit Points: overflow before the bound.
    overflow = floor - new_current
    effects.append(effect("current_hp", "set", floor))
    if dies_at_zero and not deferred:
        died = DeathState(successes=0, failures=0, stable=False, dead=True)
        effects.append(effect("death_state", "set", died.model_dump()))
        return DamageTaken(
            amount,
            taken,
            tuple(r.value for r in responses),
            "died_by_attack",
            tuple(effects),
        )
    as_character = _as_character(target)
    outcomes = {
        f.subject.value: f
        for f in facts_of(index, _RULES)
        if isinstance(f, ZeroHitPointOutcomeFact) and f.trigger is None
    }
    if not as_character and not deferred:
        if (
            outcomes.get("monster") is None
            or outcomes["monster"].outcome is not ZeroHitPointResult.DIES
        ):
            raise _refuse(RefusalKind.MISSING_AUTHORITY, "no typed monster death rule")
        effects.append(
            effect(
                "death_state",
                "set",
                DeathState(
                    successes=0, failures=0, stable=False, dead=True
                ).model_dump(),
            )
        )
        return DamageTaken(
            amount, taken, tuple(r.value for r in responses), "died", tuple(effects)
        )
    massive = _one(index, "massive_damage", MassiveDamageFact)
    if (
        not deferred
        and overflow >= maximum
        and massive.dies_when_remainder_at_least.value == "hit_point_maximum"
    ):
        open_maximum.unanswered_death(target)  # its preflight ruled it out
        effects.append(
            effect(
                "death_state",
                "set",
                DeathState(
                    successes=0, failures=0, stable=False, dead=True
                ).model_dump(),
            )
        )
        return DamageTaken(
            amount,
            taken,
            tuple(r.value for r in responses),
            "died_massive_damage",
            tuple(effects),
        )
    _falling_rule(index)
    if state.conditions is None:
        raise _refuse(RefusalKind.MISSING_STATE, "the target records no conditions")
    effects.append(
        effect(
            "unconscious",
            "apply_condition",
            {
                "condition": "unconscious",
                "visibility": ConditionVisibility.VISIBLE.value,
                "source": {
                    "record_key": _RULES,
                    "component_key": "falling_unconscious",
                },
            },
        )
    )
    effects.append(
        effect(
            "death_state",
            "set",
            DeathState(successes=0, failures=0, stable=False, dead=False).model_dump(),
        )
    )
    return DamageTaken(
        amount,
        taken,
        tuple(r.value for r in responses),
        "unconscious_regenerating" if deferred else "unconscious_and_dying",
        tuple(effects),
    )


def _falling_rule(index: AuthorityIndex) -> ZeroHitPointOutcomeFact:
    """The typed general rule a subject not killed at 0 follows: it falls
    Unconscious (``falling_unconscious``)."""
    falling = [
        f
        for f in facts_of(index, _RULES)
        if isinstance(f, ZeroHitPointOutcomeFact)
        and f.trigger is None
        and f.subject.value == "character"
    ]
    if (
        len(falling) != 1
        or falling[0].outcome is not ZeroHitPointResult.UNCONSCIOUS_AND_DYING
    ):
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY, "no typed falling-unconscious rule"
        )
    return falling[0]


def _death_deferred(fact: CreatureRegenerationFact) -> bool:
    return fact.death_only_if_starts_turn_at_zero_without_regenerating


def regeneration(
    target: TurnSubject,
) -> tuple[str, CreatureRegenerationFact] | None:
    """The typed Regeneration *target*'s template prints (C21:
    ``monsters-A-Z.md``:17248, :17329, :12637, :15131) and its source
    reference; ``None`` for a character or a template typing none. A shape
    not executed here refuses."""
    if not isinstance(target, TurnCreature) or target.index is None:
        return None
    template = template_of(target)
    found = [
        f
        for f in facts_of(target.index, template)
        if isinstance(f, CreatureRegenerationFact)
    ]
    if not found:
        return None
    fact = found[0]
    if (
        len(found) != 1
        or fact.section is not EntrySection.TRAIT
        or fact.subject is not EntrySubject.SELF
        or fact.at is not RecurrenceBoundary.START_OF_TURN
        or fact.turn_of is not TurnOwner.SOURCE
        or fact.hit_points < 1
        or fact.suppressed_turn not in (None, TurnWhich.NEXT)
        or bool(fact.suppressed_by) != (fact.suppressed_turn is not None)
        or (_death_deferred(fact) and fact.minimum_hit_points is not None)
    ):
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{template}'s Regeneration is typed in a shape not executed here",
        )
    return f"{template}/{fact.entry}", fact


def _regains_at_zero(subject: TurnSubject) -> None:
    """Check what regaining Hit Points at 0 reads (lifecycle's own
    procedure: the counters reset, the falling Unconscious ends, Prone
    stays), under the certificate governing it, or refuse."""
    state = subject.stored.state
    if state.hit_points is None or state.conditions is None:
        raise _refuse(
            RefusalKind.MISSING_STATE,
            "the creature records no hit points or conditions",
        )
    assert subject.index is not None  # regeneration() read it
    # begin_turn's set governs death_saving_throws and falling_unconscious,
    # which regaining at 0 reads (remains_prone: every set, as a condition).
    certify(Operation.BEGIN_TURN, subject.index)
    lifecycle._regain(subject, 0)  # refuses an untyped rule; effects unused


def settles_at_turn_start(subject: TurnSubject) -> bool:
    """Whether *subject*'s typed Regeneration, not a death save, settles its
    0 Hit Points when its turn begins (it regenerates or dies, and makes no
    death save). For a living one that can regain at 0, checks now
    everything :func:`regenerate` reads there, whatever Hit Points the
    Turn's earlier operations leave it with: the preflight refuses whatever
    the edge would."""
    found = regeneration(subject)
    if found is None:
        return False
    death = subject.stored.state.death_state
    if found[1].minimum_hit_points is None and not (death is not None and death.dead):
        _regains_at_zero(subject)
    return _death_deferred(found[1])


def may_wake_at_turn_start(subject: TurnSubject) -> bool:
    """Whether its Regeneration could end its fall's Unconscious, leaving it
    Prone, when its turn begins: it can regain at 0, lives, and is at 0 or
    Unconscious (an earlier operation in the Turn may have dropped it)."""
    found = regeneration(subject)
    state = subject.stored.state
    hp, death = state.hit_points, state.death_state
    return (
        found is not None
        and found[1].minimum_hit_points is None
        and not (death is not None and death.dead)
        and (
            (hp is not None and hp.current == 0)
            or any(
                c.condition is ConditionKind.UNCONSCIOUS for c in state.conditions or ()
            )
        )
    )


def regenerate(
    creature: TurnSubject,
) -> tuple[tuple[SheetEffect, ...], dict[str, object] | None]:
    """Its Regeneration as *creature*'s turn begins, before any death save:
    the effects and the record; ``()``/``None`` without the trait (or dead).

    Suppressed (it took a damage type the trait names since its last turn
    began; the mark clears now), below its minimum, or with no Hit Point to
    regain under its effective maximum, it doesn't regenerate; then a
    creature whose death the trait defers dies if it is at 0 Hit Points.
    Otherwise it regains the typed Hit Points (up to that maximum); at 0
    that is lifecycle's regaining: the Unconscious its fall applied ends
    (any other stays) and it is Prone (``glossary.unconscious/
    remains_prone``; an existing Prone stays, and it doesn't stand)."""
    found = regeneration(creature)
    state = creature.stored.state
    hp, death = state.hit_points, state.death_state
    if found is None or (death is not None and death.dead):
        return (), None
    if hp is None or death is None:
        raise _refuse(
            RefusalKind.MISSING_STATE, "the creature records no hit points or death"
        )
    source, fact = found
    subject = {"subject_kind": "creature", "subject_id": creature.subject_id}
    effects: list[SheetEffect] = []
    suppressed = bool(getattr(state, "regeneration_suppressed", None))
    if suppressed:
        effects.append(
            SheetEffect(
                target="regeneration_suppressed",
                operation="set",
                value_json="false",
                **subject,  # type: ignore[arg-type]
            )
        )
    record: dict[str, object] = {"source": source, "hit_points_before": hp.current}
    # A Loathsome Limbs holder's regaining regrows its limbs: certified with it.
    limbs = troll_limbs.authorities(creature)
    if limbs:
        record["authorities"] = limbs
    below = fact.minimum_hit_points is not None and hp.current < fact.minimum_hit_points
    maximum = hp.maximum - (hp.maximum_reduction or 0)
    regained = max(0, min(fact.hit_points, maximum - hp.current))
    # At 0 with no Hit Point to regain it doesn't regenerate (or wake).
    stays_at_zero = hp.current == 0 and regained == 0
    if suppressed or below or stays_at_zero:
        record["result"] = (
            "suppressed"
            if suppressed
            else "below_minimum" if below else "no_hit_points_to_regain"
        )
        if _death_deferred(fact) and hp.current == 0:
            record |= {"result": "died", "because": record["result"]}
            effects.append(
                SheetEffect(
                    target="death_state",
                    operation="set",
                    value_json=json.dumps(
                        DeathState(
                            successes=0, failures=0, stable=False, dead=True
                        ).model_dump()
                    ),
                    **subject,  # type: ignore[arg-type]
                )
            )
        return tuple(effects), record
    if hp.current == 0:
        _regains_at_zero(creature)  # within what the preflight checked
        effects += lifecycle._regain(creature, regained)
    elif regained:
        effects.append(
            SheetEffect(
                target="current_hp",
                operation="set",
                value_json=json.dumps(hp.current + regained),
                **subject,  # type: ignore[arg-type]
            )
        )
    record |= {"result": "regenerated", "regained": regained}
    # Loathsome Limbs: "it grows replacement limbs the next time it regains
    # Hit Points".
    grown = troll_limbs.regrown(creature, regained)
    if grown:
        effects += grown
        record["limbs_regrown"] = True
    return tuple(effects), record
