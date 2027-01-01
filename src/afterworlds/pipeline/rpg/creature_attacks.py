"""Creature and animal attacks — CRD Issue 15c.

A continuing creature of the story makes one printed attack entry of its own
template (``creature_attack``) against a character or creature. Every number
comes from typed authority under the attacker's exact binding, the target's
own binding and the GameMaster's approved contextual facts (OD-15c-1):

* the attack: the entry's typed ``creature_attack`` (printed bonus, reach or
  ranges, hit damage terms); the natural 1/20 rule; Advantage/Disadvantage
  from both subjects' conditions (reviewed per component, as for weapon
  attacks), the range band, close combat for a ranged attack, and a standing
  trait whose predicate the GameMaster's facts settle (Pack Tactics: an ally
  within 5 feet of the target that isn't Incapacitated);
* the target's AC and damage consequences, in its own binding;
* the hit effect: a typed condition (a size limit, Grappled's escape DC and
  grappler, a turn-bounded duration), or a typed save against one.

Anything printed that is not executed here refuses before any die: a
formula bonus, automatic hits, conditional advantage, damage by size or by
choice, runtime addends, speed changes, forced movement, conditional damage,
linked conditions, save exclusions by creature type, and usage limits
(Recharge, X/Day), which wait on usage-counter execution.
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field
from itertools import product
from typing import TYPE_CHECKING
from uuid import UUID

from afterworlds.ingestion.mechanical.representation import (
    AdvantageFact,
    ConditionalDamage,
    ConditionEffectKind,
    ConditionKind,
    CreatureAttackFact,
    CreatureAttackRange,
    CreatureEntryUsageFact,
    CreatureMultiattackFact,
    DamageMode,
    DamageTerm,
    DamageType,
    EntrySection,
    LinkEnd,
    MultiattackAlternative,
    MultiattackReplacement,
    NaturalRollOutcomeFact,
    RecurrenceBoundary,
    Rider,
    RiderSubject,
    RollActor,
    RollContext,
    TurnBoundary,
    TurnOwner,
    TurnWhich,
)
from afterworlds.models.dnd5e_state import GraspingPart, TurnCoordination
from afterworlds.models.enums import ConditionVisibility, RollPurpose, RollVisibility
from afterworlds.models.rpg import (
    CreatureAttackSelection,
    RollProposal,
    SheetEffect,
    SubjectRef,
)
from afterworlds.pipeline.rpg import (
    bystanders,
    creature_clauses,
    creature_effects,
    creature_types,
    familiars,
    grasp,
    hit_defense,
    hit_reactions,
    open_maximum,
    orc,
    prose_holds,
    roster,
    vision,
)
from afterworlds.pipeline.rpg.attacks import (
    _SIZES_UP_TO,
    _conditions,
    _Modifiers,
    _sight,
    _size,
    creature_traits,
    subject_key,
)
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    Certificate,
    Operation,
    RefusalKind,
    certify,
    governing_fingerprint,
)
from afterworlds.pipeline.rpg.conditions import EXHAUSTION_D20
from afterworlds.pipeline.rpg.damage import (
    DamageTaken,
    bloodied,
    fixed_part,
    most_damage,
    preflight,
    reaction_gone,
    take_damage,
    undead_fortitude,
    with_relentless_rage,
    with_undead_fortitude,
)
from afterworlds.pipeline.rpg.defense import (
    armor_class,
    condition_immune,
    facts_of,
    template_digests,
)
from afterworlds.pipeline.rpg.defense import template as template_of
from afterworlds.pipeline.rpg.dice import DiceService, RollRequest, request
from afterworlds.pipeline.rpg.ids import new_id
from afterworlds.pipeline.rpg.mastery import other_effects, reference
from afterworlds.pipeline.rpg.reaction_choices import Answering
from afterworlds.pipeline.rpg.saves import PreparedSave, RolledSave
from afterworlds.pipeline.rpg.saves import prepare as prepare_save
from afterworlds.pipeline.rpg.saves import roll as roll_save

if TYPE_CHECKING:
    from afterworlds.pipeline.rpg.species_traits import Benefit
from afterworlds.services.dnd5e_state.turn import (
    TurnCharacter,
    TurnCreature,
    TurnSubject,
    with_effects,
)

__all__ = [
    "PreparedCreatureAttack",
    "RolledCreatureAttack",
    "charge_ft",
    "check_multiattack",
    "multiattack_key",
    "possible_conditions",
    "prepare",
    "roll",
]


def _refuse(kind: RefusalKind, detail: str) -> AdjudicationRefusal:
    return AdjudicationRefusal(kind, detail)


@dataclass(frozen=True)
class PreparedCreatureAttack:
    selection: CreatureAttackSelection
    attacker: TurnCreature
    target: TurnSubject
    fact: CreatureAttackFact
    attack_bonus: int
    target_ac: int
    advantage_sources: tuple[str, ...]
    disadvantage_sources: tuple[str, ...]
    automatic_critical: tuple[str, ...]
    certificate: Certificate
    rider_save: PreparedSave | None = None
    ac_breakdown: dict[str, int] = field(default_factory=dict)
    #: Whether the attacker charged, for a hit effect stated under a charge
    #: (issue #211 M2c3); ``None`` when it prints none.
    rider_charged: bool | None = None
    usage: CreatureEntryUsageFact | None = None
    #: Each creature subject's certified template digest.
    templates: dict[str, str] = field(default_factory=dict)
    clauses: creature_clauses.HitClauses = creature_clauses.HitClauses()
    #: Whether the clauses' predicate holds (size, charge), known pre-dice.
    predicate_holds: bool = False
    #: The rider's exclusion the target meets (``undead``, ``elf``), and the
    #: type it was decided from (C8): known before any die.
    rider_excluded: str | None = None
    rider_target: creature_types.TargetType | None = None
    #: Characters the GameMaster names, for whom the target is an enemy
    #: within 10 feet: they gain at its drop (:mod:`.fiend`, #231 M1); the
    #: acting character, whose player alone can be asked.
    bystanders: tuple[TurnCharacter, ...] = ()
    actor: TurnCharacter | None = None
    #: A hidden operation: the gain keeps what is held, asking nothing.
    hidden: bool = False
    #: The attacker's Exhaustion reduction (0 or negative), apart from the
    #: printed ``attack_bonus``; both are added to the die's face.
    exhaustion: int = 0
    #: The target's Parry, asked after the die (:func:`.hit_reactions.parried`).
    parry: Answering | None = None
    #: A character target's defensive Reaction, asked after the damage dice
    #: (#231 M2, :func:`.hit_defense.answer`).
    defense: hit_defense.Plan | None = None
    #: A Goliath target's Storm's Thunder, offered after the hit (#231 M2).
    storm: Benefit | None = None
    #: The grasping part a grappling entry holds with (#231 M2, :mod:`.grasp`).
    grasping_part: GraspingPart | None = None
    #: #231 M2 everyday: the attack's sight both ways (:mod:`.vision`).
    sight: dict[str, object] | None = None

    @property
    def advantaged(self) -> bool:
        return self.expression == "2d20kh1"

    @property
    def expression(self) -> str:
        adv, dis = bool(self.advantage_sources), bool(self.disadvantage_sources)
        if adv and not dis:
            return "2d20kh1"
        if dis and not adv:
            return "2d20kl1"
        return "1d20"


@dataclass(frozen=True)
class RolledCreatureAttack:
    prepared: PreparedCreatureAttack
    raw_rolls: tuple[int, ...]
    chosen: int
    hit: bool
    critical: bool
    damage_rolls: tuple[int, ...] = ()
    damage: tuple[DamageTaken, ...] = ()
    rider_effects: tuple[SheetEffect, ...] = ()
    rider: dict[str, object] | None = None
    clauses: dict[str, object] | None = None
    #: Bystanders' Dark One's Blessing at the target's drop (#231 M1).
    blessing_effects: tuple[SheetEffect, ...] = ()
    blessings: tuple[dict[str, object], ...] = ()
    #: The target's defensive Reaction answer (#231 M2, :mod:`.hit_defense`).
    defense: hit_defense.Answered | None = None
    #: The target's Storm's Thunder answer: its effects (the use and the
    #: attacker's damage), record, and whether its Reaction was taken.
    storm_effects: tuple[SheetEffect, ...] = ()
    storm: dict[str, object] | None = None
    storm_reacted: bool = False

    @property
    def total(self) -> int:
        return self.chosen + self.prepared.attack_bonus + self.prepared.exhaustion

    @property
    def outcome(self) -> str:
        if self.critical:
            return "critical_success"
        return "success" if self.hit else "failure"

    @property
    def effects(self) -> tuple[SheetEffect, ...]:
        return (
            *(e for d in self.damage for e in d.effects),
            *self.rider_effects,
            *self.blessing_effects,
            *(self.defense.effects if self.defense else ()),
            *self.storm_effects,
        )

    @property
    def reactions_taken(self) -> tuple[SubjectRef, ...]:
        """The defender whose Reaction its answer took (#231 M2)."""
        if self.storm_reacted:
            me = UUID(str(self.prepared.target.subject_id))
            return (SubjectRef(kind="character", subject_id=me),)
        if self.defense is None or self.defense.reacted is None:
            return ()
        kind, sid = self.defense.reacted
        return (SubjectRef(kind=kind, subject_id=UUID(sid)),)  # type: ignore[arg-type]

    def provenance_json(self) -> str:
        p = self.prepared
        return json.dumps(
            {
                "operation": Operation.CREATURE_ATTACK.value,
                "attacker": {
                    "kind": "creature",
                    "subject_id": str(p.attacker.subject_id),
                },
                "entry": p.fact.entry,
                "target": {
                    "kind": p.selection.target.kind,
                    "subject_id": str(p.selection.target.subject_id),
                },
                "visible_total": p.attack_bonus + p.exhaustion,
                # Only an exhausted attacker's attack carries the key.
                **({"exhaustion": p.exhaustion} if p.exhaustion else {}),
                "target_ac": p.target_ac,
                "ac_breakdown": p.ac_breakdown,
                "contextual_facts": p.selection.model_dump(
                    mode="json", exclude={"attacker", "target", "entry"}
                ),
                "advantage_sources": list(p.advantage_sources),
                "disadvantage_sources": list(p.disadvantage_sources),
                "automatic_critical": list(p.automatic_critical),
                **({"sight": p.sight} if p.sight else {}),
                "hit": self.hit,
                "critical": self.critical,
                "damage_rolls": list(self.damage_rolls),
                "damage": [d.provenance() for d in self.damage],
                "rider": self.rider,
                "clauses": self.clauses,
                "certificate": p.certificate.as_json(),
                "templates": p.templates,
                **(
                    {"dark_ones_blessing_bystanders": list(self.blessings)}
                    if self.blessings
                    else {}
                ),
                **(
                    {"hit_defense": self.defense.record}
                    if self.defense is not None and self.defense.record is not None
                    else {}
                ),
                **({"storms_thunder": self.storm} if self.storm is not None else {}),
            },
            sort_keys=True,
        )


def charge_ft(attacker: TurnCreature, entry: str) -> int | None:
    """The distance *entry* needs *attacker* to have moved straight toward
    its target immediately before the hit, if it prints one (issue #211
    M2c3); ``None`` too for an entry this operation refuses anyway."""
    try:
        fact = _attack_fact(attacker, entry)
        printed = creature_clauses.plan(attacker, fact).charge_ft
    except AdjudicationRefusal:
        return None
    return printed if printed is not None else creature_clauses.rider_charge_ft(fact)


def _attack_fact(attacker: TurnCreature, entry: str) -> CreatureAttackFact:
    assert attacker.index is not None
    template = template_of(attacker)
    found = [
        f
        for f in facts_of(attacker.index, template)
        if isinstance(f, CreatureAttackFact) and f.entry == entry
    ]
    if len(found) != 1:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{template} prints no single attack entry {entry!r}",
        )
    fact = found[0]
    if fact.section is EntrySection.LEGENDARY_ACTION:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            "legendary actions are not executable here",
        )
    roster.require(template, entry)
    unexecuted = [
        name
        for name, value in (
            ("a formula attack bonus", fact.attack_bonus_formula),
            ("an automatic hit", fact.automatic_hit),
            ("conditional Advantage", fact.advantage_when),
            ("damage by size", fact.hit_damage_by_size),
            ("a size input", fact.size_input),
        )
        if value is not None
    ]
    if unexecuted or fact.attack_bonus is None:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{template}/{entry} prints {unexecuted[0] if unexecuted else 'no bonus'}, "
            "which is not executable here",
        )
    creature_clauses.plan(attacker, fact)  # every clause executed, or refused
    for term in fact.hit_damage:
        if fixed_part(term) is None:
            raise _refuse(RefusalKind.MISSING_AUTHORITY, f"{entry}: untyped damage")
        if term.addends or term.damage_type is None:
            raise _refuse(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"{template}/{entry}: damage by choice or formula is not executable "
                "here",
            )
    return fact


def _standing_traits(
    attacker: TurnCreature,
    target: TurnSubject,
    sel: CreatureAttackSelection,
    out: _Modifiers,
    actor: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
    melee: bool,
) -> None:
    """Standing traits that change this attack roll: the attacker's own, and
    a creature target's on attacks against it (:func:`.attacks.creature_traits`);
    Pack Tactics' allies are the GameMaster's named, read subjects."""

    def allies() -> bool:
        return bool(
            bystanders.allies(
                sel.allies_within_5_feet_of_target, attacker, target, actor, subjects
            )
        )

    creature_traits(attacker, target, melee, out, attacking=True, allies=allies)
    creature_traits(target, attacker, melee, out, attacking=False)


def _rider_turn(duration: TurnBoundary | None) -> str | None:
    if duration is None:
        return None
    if duration.turn_of not in (TurnOwner.SOURCE, TurnOwner.TARGET):
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"a duration bounded by the {duration.turn_of.value}'s turn is not "
            "executable here",
        )
    if duration.turn is not TurnWhich.NEXT or duration.until not in (
        RecurrenceBoundary.START_OF_TURN,
        RecurrenceBoundary.END_OF_TURN,
    ):
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            "a rider lasting other than to an edge of a next turn is not executable",
        )
    return "start" if duration.until is RecurrenceBoundary.START_OF_TURN else "end"


def _preflight_reads(
    fact: CreatureAttackFact,
    hit_clauses: creature_clauses.HitClauses,
    holds: bool,
    attacker: TurnCreature,
    target: TurnSubject,
    excluded: str | None = None,
    rider_charged: bool | None = None,
) -> None:
    """Every refusal-capable read the hit could make, made now, before any
    die (CRD Issue 15c): the target's immunity to each condition the hit can
    apply (where its size limit and predicate let it), and the Hit Points a
    Bloodied predicate reads. Their outcome is evaluated again on the hit,
    from the state the operation actually reads."""
    rider = fact.hit_effect
    kinds: list[ConditionKind] = []
    if hit_clauses.prone and holds:
        kinds.append(ConditionKind.PRONE)
    if rider is not None:
        limit = rider.conditional_damage.when if rider.conditional_damage else None
        fits = (
            rider.maximum_size is None
            or (_size(target) in _SIZES_UP_TO(rider.maximum_size))
        ) and (
            not _charge_rider(rider)
            or (
                bool(rider_charged)
                and limit is not None
                and (
                    limit.target_maximum_size is None
                    or _size(target) in _SIZES_UP_TO(limit.target_maximum_size)
                )
            )
        )
        if fits and rider.condition is not None:
            kinds.append(rider.condition.condition)
            if rider.linked is not None:
                kinds.append(rider.linked.condition.condition)
        if rider.rider_save is not None and excluded is None:
            kinds.append(rider.rider_save.on_failure.condition)
        extra = rider.conditional_damage
        if extra is not None and extra.when.source_bloodied:
            bloodied(attacker)
        if extra is not None and extra.when.target_bloodied:
            bloodied(target)
            open_maximum.refuse_bloodied_read(target)  # #231 M1 AC2
    for kind in kinds:
        condition_immune(target, kind)


def _grapple_link(rider: Rider) -> bool:
    """The one executed linked shape: a condition lasting until the grapple
    this same hit applies ends (Purple Worm, Remorhaz)."""
    linked = rider.linked
    return (
        linked is not None
        and linked.until is LinkEnd.GRAPPLE_ENDS
        and linked.condition.effect is ConditionEffectKind.APPLIES
        and rider.condition is not None
        and rider.condition.condition is ConditionKind.GRAPPLED
        and rider.condition.effect is ConditionEffectKind.APPLIES
        and rider.duration is None
    )


def _rider_damage_applies(prepared: PreparedCreatureAttack) -> bool:
    """Whether the hit effect's conditional damage applies: every stated
    predicate holds -- the roll mode, and Bloodied read from the attacker
    and target as this operation read them."""
    effect = prepared.fact.hit_effect
    extra = effect.conditional_damage if effect is not None else None
    if extra is None:
        return False
    when = extra.when
    return (
        (not when.attack_roll_had_advantage or prepared.advantaged)
        and (not when.source_bloodied or bloodied(prepared.attacker))
        and (not when.target_bloodied or bloodied(prepared.target))
        and (
            when.source_moved_straight_toward_target_ft_min is None
            or bool(prepared.rider_charged)
        )
        and (
            when.target_maximum_size is None
            or _size(prepared.target) in _SIZES_UP_TO(when.target_maximum_size)
        )
    )


def _most_dealt(
    fact: CreatureAttackFact,
    clauses: creature_clauses.HitClauses,
    conditional: ConditionalDamage | None,
) -> int | None:
    """The most the hit can deal, as :func:`roll` composes it: the
    Advantage term and an ``instead`` conditional replace their printed term
    rather than add to it; *conditional* (``None``: it can't apply) adds or
    replaces in either case. ``None`` when a term's bound is unknown."""
    variants = [list(fact.hit_damage)]
    replaced = clauses.advantage_damage
    if replaced is not None:
        alt = list(fact.hit_damage)
        alt[replaced[0]] = replaced[1]
        variants.append(alt)
    if conditional is not None:
        for variant in list(variants):
            more = list(variant)
            if conditional.mode is DamageMode.INSTEAD:
                assert conditional.replaces_hit_damage_index is not None  # noqa: S101
                more[conditional.replaces_hit_damage_index] = conditional.term
            else:
                more.append(conditional.term)
            variants.append(more)
    bounds = [most_damage(v) for v in variants]
    return None if None in bounds else max(b for b in bounds if b is not None)


def _charge_rider(rider: Rider | None) -> bool:
    """Whether *rider*'s conditional damage is stated under a charge (issue
    #211 M2c3). Its condition is then under the same predicate: every such
    entry prints *"If the target is a Large or smaller creature and the
    rhinoceros moved 20+ feet straight toward it immediately before the hit,
    the target takes an extra 9 (2d8) Piercing damage and has the Prone
    condition"*, one sentence."""
    extra = rider.conditional_damage if rider is not None else None
    return (
        extra is not None
        and extra.when.source_moved_straight_toward_target_ft_min is not None
    )


def _check_conditional_damage(rider: Rider, entry: str, terms: int) -> None:
    """Admit damage stated under the attack roll having had Advantage (code
    knows the roll mode), the source or target being Bloodied (the
    certified universal predicate, :func:`.damage.bloodied`), or a charge
    (issue #211 M2c3: settled before any die, from the route travelled on
    the map or stated by the GameMaster), with the target's size limit."""
    extra = rider.conditional_damage
    if extra is None:
        return
    when = extra.when
    read = bool(
        when.attack_roll_had_advantage or when.source_bloodied or when.target_bloodied
    )
    charge = when.source_moved_straight_toward_target_ft_min is not None
    others = (
        when.target_grappled_by_source,
        None if charge else when.target_maximum_size,
    )
    instead = extra.mode is DamageMode.INSTEAD
    if (
        read == charge
        or any(v is not None for v in others)
        or extra.term.damage_type is None
        or extra.term.addends
        or fixed_part(extra.term) is None
        or (
            instead
            and (
                extra.replaces_hit_damage_index is None
                or extra.replaces_hit_damage_index >= terms
            )
        )
        or (not instead and extra.mode is not DamageMode.ADDITIONAL)
    ):
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{entry}'s hit effect includes conditional damage, not executable here",
        )


def _require_rage_kept(rider: Rider | None, target: TurnSubject, where: str) -> None:
    """Refuse, before any die, a hit effect that applies a raging character a
    condition ending its Rage: applying a condition records no end (a rider
    save's failure is guarded by the save itself)."""
    from afterworlds.pipeline.rpg import rage

    if rider is None or not isinstance(target, TurnCharacter):
        return
    imposed = frozenset(
        k
        for k in (
            rider.condition.condition if rider.condition else None,
            rider.linked.condition.condition if rider.linked else None,
        )
        if k is not None
    )
    if imposed and rage.active(target) and not rage.kept_through(target, imposed):
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{where}'s hit effect ends the target's Rage, and that end is not "
            "recorded by applying a condition",
        )
    # #231 M2: a hit effect ending Draconic Flight records the end with the
    # operation (``species_traits.ended_in``, in ``resolve_turn``).
    from afterworlds.pipeline.rpg import channel_divinity

    if imposed and not channel_divinity.kept_through(target, imposed):
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{where}'s hit effect ends the target's Divine Sense, and that end "
            "is not recorded by applying a condition",
        )


def _check_rider(
    rider: Rider | None,
    attacker: TurnCreature,
    target: TurnSubject,
    entry: str,
    hit_damage: tuple[DamageTerm, ...] = (),
    excluded: str | None = None,
) -> PreparedSave | None:
    """Validate the hit effect before any die; prepare its save, if any
    (none for a target its exclusion spares)."""
    if rider is None:
        return None
    unexecuted = [
        name
        for name, value in (
            ("a speed change", rider.speed),
            ("forced movement", rider.forced_movement),
            ("a linked condition", rider.linked if not _grapple_link(rider) else None),
        )
        if value is not None
    ]
    if unexecuted:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{entry}'s hit effect includes {unexecuted[0]}, not executable here",
        )
    if rider.applies_to not in (None, RiderSubject.TARGET):
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{entry}'s hit effect is not on the target",
        )
    _check_conditional_damage(rider, entry, len(hit_damage))
    limit = rider.conditional_damage.when if rider.conditional_damage else None
    if (
        rider.maximum_size is not None
        or (limit is not None and limit.target_maximum_size is not None)
    ) and _size(target) is None:
        raise _refuse(
            RefusalKind.MISSING_STATE,
            f"{entry}'s hit effect turns on the target's size",
        )
    _rider_turn(rider.duration)
    if rider.condition is not None and (
        rider.condition.effect is not ConditionEffectKind.APPLIES
    ):
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{entry}'s hit effect is not executable",
        )
    if rider.rider_save is None:
        return None
    save = rider.rider_save
    if save.target_excludes and (
        rider.condition is not None or rider.conditional_damage is not None
    ):
        # The exclusion scopes "the following effect": the save. Nothing
        # admitted prints another part beside it.
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{entry}'s exclusion beside another hit effect is not executable here",
        )
    _rider_turn(save.duration)
    if excluded is not None:
        return None
    template = attacker.stored.state.template_record_key
    return prepare_save(
        target,
        save.save,
        save.dc,
        f"{template}/{entry}",
        frozenset({save.on_failure.condition}),
        magical=f"{template_of(attacker)}:{entry}" in prose_holds.MAGICAL_EFFECTS,
    )


def _agreeing(attacker: TurnSubject, target: TurnSubject) -> None:
    assert attacker.index is not None and target.index is not None
    if attacker.index.binding == target.index.binding:
        return
    mine = governing_fingerprint(attacker.index, Operation.CREATURE_ATTACK)
    theirs = governing_fingerprint(target.index, Operation.CREATURE_ATTACK)
    if mine != theirs:
        raise _refuse(
            RefusalKind.INCOMPATIBLE_CERTIFICATION,
            "the attacker's and target's bindings disagree on the attack procedure",
        )


def _subject(
    subjects: dict[tuple[str, str], TurnSubject], actor: TurnCharacter, ref: object
) -> TurnSubject | None:
    key = (ref.kind, str(ref.subject_id))  # type: ignore[attr-defined]
    if key == ("character", str(actor.subject_id)):
        return actor
    return subjects.get(key)


def prepare(
    proposal: RollProposal,
    actor: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
    coordination: TurnCoordination | None = None,
) -> PreparedCreatureAttack:
    """Validate a ``creature_attack`` and derive every input, or refuse.
    *coordination*: the Turn's, read for whether the target's Reaction is
    spent (none given: it is not)."""
    sel = proposal.creature_attack
    if sel is None:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "a creature attack names no attacker or entry",
        )
    attacker = _subject(subjects, actor, sel.attacker)
    target = _subject(subjects, actor, sel.target)
    if not isinstance(attacker, TurnCreature) or attacker.index is None:
        raise _refuse(
            RefusalKind.MISSING_STATE, "the attacker was not read for this turn"
        )
    if target is None or target.index is None:
        raise _refuse(
            RefusalKind.MISSING_STATE, "the target was not read for this turn"
        )
    if subject_key(attacker) == subject_key(target):
        raise _refuse(RefusalKind.INVALID_SELECTION, "a creature cannot attack itself")
    familiars.no_attack(attacker)
    familiars.require_present(target)
    certificate = certify(Operation.CREATURE_ATTACK, attacker.index)
    certify(Operation.CREATURE_ATTACK, target.index)
    _agreeing(attacker, target)
    if (
        attacker.stored.state.death_state is not None
        and attacker.stored.state.death_state.dead
    ):
        raise _refuse(RefusalKind.INVALID_SELECTION, "a dead creature cannot attack")
    unexecuted = other_effects(attacker)
    if unexecuted:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"active effect {unexecuted[0].source.record_key} can change this attack "
            "and is not executable here",
        )
    if sel.cover == "total":
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "a target behind Total Cover can't be targeted",
        )
    sight = _sight(attacker, target, sel)  # #231 M2 everyday: both ways
    fact = _attack_fact(attacker, sel.entry)
    index = attacker.index

    # Range: melee within reach, or a ranged band.
    melee = sel.range == "within_reach"
    if fact.kind is CreatureAttackRange.MELEE and not melee:
        raise _refuse(RefusalKind.INVALID_SELECTION, f"{fact.entry} is a melee attack")
    if fact.kind is CreatureAttackRange.RANGED and melee:
        raise _refuse(
            RefusalKind.INVALID_SELECTION, f"{fact.entry} is made at a range band"
        )
    within_5_feet = sel.target_within_5_feet
    mods = _Modifiers()
    if melee:
        if fact.reach_ft is None:
            raise _refuse(
                RefusalKind.MISSING_AUTHORITY, f"{fact.entry} prints no reach"
            )
        if fact.reach_ft == 5:
            if within_5_feet is False:
                raise _refuse(
                    RefusalKind.INVALID_SELECTION,
                    "a 5-foot reach attack is made from within 5 feet",
                )
            within_5_feet = True
    else:
        if fact.normal_range_ft is None:
            raise _refuse(
                RefusalKind.MISSING_AUTHORITY, f"{fact.entry} prints no range"
            )
        if sel.range == "beyond_long_range" or (
            sel.range == "beyond_normal_within_long_range"
            and fact.long_range_ft is None
        ):
            raise _refuse(RefusalKind.INVALID_SELECTION, "the target is out of range")
        if sel.range == "beyond_normal_within_long_range":
            if not any(
                isinstance(f, AdvantageFact)
                for f in facts_of(index, "play.combat", "long_range")
            ):
                raise _refuse(RefusalKind.MISSING_AUTHORITY, "no typed long-range rule")
            mods.disadvantage.append("play.combat/long_range")
        close = bystanders.enemies(
            sel.hostiles_within_5_feet, attacker, actor, subjects
        )
        if close:
            mods.disadvantage.append("play.combat/close_combat")

    _conditions(
        attacker,
        RollActor.SUBJECT,
        target,
        within_5_feet,
        mods,
        source_sight=proposal.source_sight,
        # #231 M2 everyday: a hidden attacker
        target_sees=sight.target_sees if sight else sel.target_sees_attacker,
    )
    _conditions(
        target,
        RollActor.AGAINST_SUBJECT,
        attacker,
        within_5_feet,
        mods,
        # #231 M2 everyday: a hidden target
        target_sees=sight.attacker_sees if sight else sel.attacker_sees_target,
    )
    if sight is not None:
        mods.advantage += sight.advantage
        mods.disadvantage += sight.disadvantage
    _standing_traits(attacker, target, sel, mods, actor, subjects, melee)
    from afterworlds.pipeline.rpg import riders

    if riders.holds(target.stored.state, riders.RECKLESS) is not None:
        # #231 M2: attack rolls against a reckless Barbarian have Advantage
        # until the start of its next turn (the effect's end).
        mods.advantage.append(f"{riders.RECKLESS}/reckless_attack")
    from afterworlds.pipeline.rpg import dodge

    # #231 M2 everyday: a Dodging target that sees the attacker.
    # PR #268: one sight governs the roll's modifiers, Dodge and the Reactions.
    seen_by_target = vision.target_sees(sight, attacker, target)
    dodged = dodge.against(target, attacker, proposal.hit_defense, seen_by_target)
    if dodged is not None:
        mods.disadvantage.append(dodged)
    # Prose holds (#231 M1, WS-D); another holder's is the Turn's question.
    prose_holds.refuse_authority(attacker)
    prose_holds.refuse_contact(target, melee)

    ac = armor_class(target)
    ac_breakdown = dict(ac.breakdown)
    if sel.cover != "none":
        from afterworlds.ingestion.mechanical.representation import (
            CoverDefensiveBonusFact,
        )

        bonuses = [
            f
            for f in facts_of(index, "play.combat", "cover_degrees")
            if isinstance(f, CoverDefensiveBonusFact) and f.degree.value == sel.cover
        ]
        if len(bonuses) != 1:
            raise _refuse(RefusalKind.MISSING_AUTHORITY, f"no typed {sel.cover} cover")
        ac_breakdown["cover"] = bonuses[0].bonus
    hit_clauses = creature_clauses.plan(attacker, fact)
    where = f"{template_of(attacker)}/{sel.entry}"
    rider_ft = creature_clauses.rider_charge_ft(fact)
    if rider_ft is not None and hit_clauses.charge_ft is not None:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{where} prints a charge twice, which is not executable here",
        )
    fortitude = undead_fortitude(target)
    if hit_clauses.dies_at_zero and fortitude is not None:
        # Both trigger on the same reduction to 0; their order is the GM's.
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{where} kills at 0 Hit Points and the target has {fortitude[0]}",
        )
    holds = _predicate(sel, hit_clauses, target, where, rider_ft)
    rider_charged = (
        None
        if rider_ft is None
        else creature_clauses.charged(sel, hit_clauses, where, rider_ft)
    )
    excluded, typed = None, None
    rider = fact.hit_effect
    if rider is not None and rider.rider_save and rider.rider_save.target_excludes:
        excluded, typed = creature_types.excluded_by(
            rider.rider_save.target_excludes, target
        )
    _preflight_reads(
        fact, hit_clauses, holds, attacker, target, excluded, rider_charged
    )
    terms = [*fact.hit_damage]
    if hit_clauses.advantage_damage is not None:
        terms.append(hit_clauses.advantage_damage[1])
    # Relentless Rage's save is the acting character's choice, asked even
    # after hidden damage (#231 Owner ruling A): the question names only the
    # drop and the character's own save, never the hidden attack.
    relentless = target is actor
    conditional = (
        fact.hit_effect.conditional_damage if fact.hit_effect is not None else None
    )
    dealt = [*terms, *([conditional.term] if conditional is not None else [])]
    # Its conditional damage, where a fact fixed before any die (a charge, the
    # target's size) already rules it out, can't be dealt (#231 M1).
    reachable = conditional is not None and (
        (
            conditional.when.source_moved_straight_toward_target_ft_min is None
            or bool(rider_charged)
        )
        and (
            conditional.when.target_maximum_size is None
            or _size(target) in _SIZES_UP_TO(conditional.when.target_maximum_size)
        )
    )
    most = _most_dealt(fact, hit_clauses, conditional if reachable else None)
    gone = reaction_gone(coordination, target)
    from afterworlds.pipeline.rpg import fiend, retaliation

    # A bystander's Dark One's Blessing (#231 M1, C24), before any die.
    fiend.check_near(sel.enemies_within_10_feet, (sel.target,))

    # Typed, the Sojourner's Retaliation is offered after the damage (#231
    # Owner choice A; the Turn's check requires the offer), like Relentless.
    offered = relentless and retaliation.typed(target.index)

    def check(damage_type: DamageType) -> None:
        preflight(
            target,
            damage_type,
            relentless=relentless,
            light=sel.target_light,
            attack="melee" if melee else "ranged",
            most=most,
            reaction_spent=gone,
            within_5_feet=within_5_feet,
            retaliation=offered,
            kills_at_zero=hit_clauses.dies_at_zero,
            hit_types=[t.damage_type for t in terms],
            # #231 M2: a classed companion's is the GameMaster's (K-06).
            endurance=relentless or orc.gm_asks(target),
        )

    for term in terms:
        assert term.damage_type is not None
        check(term.damage_type)
    # After the target's own preflight, which names an untyped Rage first:
    # these read the target's damage responses.
    named_near = fiend.refuse_before(
        target,
        most,
        attacker,
        actor,
        subjects,
        operation=Operation.CREATURE_ATTACK,
        types=[t.damage_type for t in dealt],
        light=sel.target_light,
        near=sel.enemies_within_10_feet,
    )
    # Another creature's Bound or Confer Fire Resistance (#231 M1).
    prose_holds.check_shared_damage(
        target,
        [t.damage_type for t in dealt],
        (attacker, *subjects.values()),
        sel.auras_in_range,
    )
    # A creature's Reaction to this attack roll, the target's or a
    # bystander's (#231 M1): Parry, Deflect Missile, Protection and kin.
    parry = hit_reactions.refuse(
        target,
        attacker,
        ranged=not melee,
        damage_types=[t.damage_type for t in dealt],
        coordination=coordination,
        subjects=subjects.values(),
        in_range=sel.auras_in_range,
        actor_id=actor.subject_id,
        sees=seen_by_target,
    )
    # A character target's Uncanny Dodge or Deflect Attacks (#231 M2), asked
    # after the damage dice; settled now, before any die.
    defense = hit_defense.plan(
        proposal,
        target,
        subjects,
        melee=melee,
        reaction_spent=gone,
        damage_types=[t.damage_type for t in dealt if t.damage_type is not None],
        attacker=attacker,
        actor=actor,
        sees=seen_by_target,
    )
    from afterworlds.pipeline.rpg import species_traits

    # A Goliath target's Storm's Thunder, asked after the hit (#231 M2);
    # one Reaction: a planned defensive Reaction takes precedence at roll.
    storm = species_traits.storm_plan(
        target, attacker, fact, sel, subjects, actor, reaction_spent=gone
    )
    rider_save = _check_rider(
        fact.hit_effect, attacker, target, fact.entry, fact.hit_damage, excluded
    )
    if rider_save is not None:
        prose_holds.refuse_magic_resistance(
            target, f"{template_of(attacker)}:{fact.entry}"
        )
        prose_holds.refuse_authority(target)
    _require_rage_kept(fact.hit_effect, target, where)
    if conditional is not None and reachable:
        damage_type = conditional.term.damage_type
        assert damage_type is not None
        check(damage_type)
    everyone = {subject_key(s): s for s in (actor, *subjects.values())}
    grasping = grasp.check(attacker, target, fact, sel, everyone.values())
    assert fact.attack_bonus is not None
    return PreparedCreatureAttack(
        selection=sel,
        attacker=attacker,
        target=target,
        fact=fact,
        attack_bonus=fact.attack_bonus,
        target_ac=sum(ac_breakdown.values()),
        advantage_sources=tuple(mods.advantage),
        disadvantage_sources=tuple(mods.disadvantage),
        automatic_critical=tuple(mods.automatic_critical),
        certificate=certificate,
        templates={
            **template_digests(attacker, target),
            # A character target's Shield training the AC rests on.
            **{f"target_{k}": v for k, v in ac.authorities.items()},
        },
        rider_save=rider_save,
        ac_breakdown=ac_breakdown,
        usage=creature_effects.usable(attacker, fact.entry),
        clauses=hit_clauses,
        predicate_holds=holds,
        rider_excluded=excluded,
        rider_target=typed,
        rider_charged=rider_charged,
        bystanders=named_near,
        actor=actor,
        hidden=proposal.visibility is RollVisibility.HIDDEN,
        exhaustion=mods.exhaustion,
        parry=parry,
        defense=defense,
        storm=storm,
        grasping_part=grasping,
        sight=sight.record if sight else None,
    )


def _predicate(
    sel: CreatureAttackSelection,
    hit_clauses: creature_clauses.HitClauses,
    target: TurnSubject,
    where: str,
    rider_ft: int | None = None,
) -> bool:
    """Whether the clauses' leading predicate holds: the target's size in
    its own binding, and the charge (settled before any die)."""
    charged = creature_clauses.charged(sel, hit_clauses, where, rider_ft)
    if not hit_clauses.predicated:
        return False
    if hit_clauses.maximum_size is not None:
        size = _size(target)
        if size is None:
            raise _refuse(RefusalKind.MISSING_AUTHORITY, "the target has no size")
        if size not in _SIZES_UP_TO(hit_clauses.maximum_size):
            return False
    return charged


def check_follow_up(
    proposals: list[RollProposal],
    index: int,
    actor: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
) -> None:
    """Refuse, before any die, a follow-up attack that does not directly
    follow an attack by the same creature against the same target whose
    entry allows it, with that entry's predicate holding."""
    sel = proposals[index].creature_attack
    before = proposals[index - 1].creature_attack if index else None
    allowed = None
    if sel is not None and before is not None and not before.follows_up:
        attacker = _subject(subjects, actor, before.attacker)
        target = _subject(subjects, actor, before.target)
        if isinstance(attacker, TurnCreature) and target is not None:
            fact = _attack_fact(attacker, before.entry)
            plan = creature_clauses.plan(attacker, fact)
            rider_ft = creature_clauses.rider_charge_ft(fact)
            if _predicate(before, plan, target, before.entry, rider_ft):
                allowed = plan.follow_up
    if (
        sel is None
        or before is None
        or sel.multiattack
        or before.attacker != sel.attacker
        or before.target != sel.target
        or allowed != sel.entry
    ):
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "a follow-up attack directly follows an attack by the same creature "
            "against the same target whose printed hit allows it",
        )


def follow_up_of(prepared: PreparedCreatureAttack) -> str | None:
    """The follow-up attack this attack's hit allows, if its predicate
    holds."""
    if prepared.predicate_holds:
        return prepared.clauses.follow_up
    return None


def _clause_effects(
    prepared: PreparedCreatureAttack,
    target: TurnSubject,
    taken: DamageTaken,
    coordination: TurnCoordination | None,
) -> tuple[list[SheetEffect], dict[str, object] | None]:
    """The executed clauses on a hit, on the target as the damage left it."""
    plan = prepared.clauses
    if plan == creature_clauses.HitClauses():
        return [], None
    out: dict[str, object] = {"no_effect": list(plan.no_effect)}
    if plan.advantage_damage is not None:
        out["advantage_damage"] = prepared.advantaged
    if plan.dies_at_zero:
        out["dies_at_zero"] = taken.outcome == "died_by_attack"
    if not plan.predicated:
        return [], out
    out["predicate"] = prepared.predicate_holds
    if plan.follow_up is not None:
        out["follow_up"] = "may_follow_up" if prepared.predicate_holds else None
    effects: list[SheetEffect] = []
    if plan.prone and prepared.predicate_holds:
        death = target.stored.state.death_state
        if death is not None and death.dead:
            out["prone"] = "target_died"
        elif condition_immune(target, ConditionKind.PRONE):
            out["prone"] = "immune"
        else:
            effects.append(
                _condition_effect(prepared, ConditionKind.PRONE, None, coordination)
            )
            out["prone"] = "applied"
    return effects, out


def _condition_value(
    attacker: TurnCreature,
    target: TurnSubject,
    condition: ConditionKind,
    duration: TurnBoundary | None,
    coordination: TurnCoordination | None,
    escape_dc: int | None = None,
) -> dict[str, object]:
    """An applied condition's typed value: sourced to the creature's
    template, about the creature, with Grappled's escape DC and any
    turn-bounded end (contract G2)."""
    boundary = _rider_turn(duration)
    value: dict[str, object] = {
        "instance_id": new_id(),
        "condition": condition.value,
        "visibility": ConditionVisibility.VISIBLE.value,
        "source": {
            "record_key": attacker.stored.state.template_record_key,
            "component_key": None,
        },
        "referent": reference(attacker).model_dump(mode="json"),
    }
    if condition is ConditionKind.GRAPPLED:
        value["escape_dc"] = escape_dc
    if boundary is not None and duration is not None:
        of = attacker if duration.turn_of is TurnOwner.SOURCE else target
        ref = reference(of)
        active = coordination.active if coordination is not None else None
        value["ends"] = {
            "kind": "special",
            "turn": {
                "boundary": boundary,
                "of": ref.model_dump(mode="json"),
                "created_in_turn": (
                    active.instance
                    if active is not None and active.subject == ref
                    else None
                ),
            },
        }
    return value


def _condition_effect(
    prepared: PreparedCreatureAttack,
    condition: ConditionKind,
    duration: TurnBoundary | None,
    coordination: TurnCoordination | None,
) -> SheetEffect:
    target = prepared.target
    rider = prepared.fact.hit_effect
    value = _condition_value(
        prepared.attacker,
        target,
        condition,
        duration,
        coordination,
        rider.escape_dc if rider is not None else None,
    )
    if condition is ConditionKind.GRAPPLED and prepared.grasping_part is not None:
        value["grasping_part"] = prepared.grasping_part.model_dump(mode="json")
    return SheetEffect(
        target=condition.value,
        operation="apply_condition",
        value_json=json.dumps(value),
        subject_kind=subject_key(target)[0],  # type: ignore[arg-type]
        subject_id=target.subject_id,
    )


def _rider(
    prepared: PreparedCreatureAttack,
    target: TurnSubject,
    dice: DiceService,
    coordination: TurnCoordination | None,
) -> tuple[list[SheetEffect], dict[str, object] | None]:
    rider = prepared.fact.hit_effect
    if rider is None:
        return [], None
    state = target.stored.state
    if state.death_state is not None and state.death_state.dead:
        return [], {"result": "target_died"}
    if rider.maximum_size is not None:
        size = _size(target)
        if size not in _SIZES_UP_TO(rider.maximum_size):
            return [], {"result": "too_large"}
    if prepared.rider_excluded is not None:
        return [], {"result": "excluded", "by": prepared.rider_excluded}
    if _charge_rider(rider) and not _rider_damage_applies(prepared):
        # Issue #211 M2c3: the extra damage and its condition both need the
        # charge, and the target within its size limit.
        return [], {"result": "too_large" if prepared.rider_charged else "not_charged"}
    effects: list[SheetEffect] = []
    out: dict[str, object] = {}
    if prepared.rider_target is not None:
        out["target_type"] = prepared.rider_target.type.value
        out["basis"] = prepared.rider_target.basis
    if rider.conditional_damage is not None:
        out["conditional_damage"] = _rider_damage_applies(prepared)
    if rider.condition is not None:
        kind = rider.condition.condition
        if condition_immune(target, kind):
            out["condition"] = "immune"
        else:
            applied = _condition_effect(prepared, kind, rider.duration, coordination)
            effects.append(applied)
            out["condition"] = kind.value
            if rider.linked is not None:
                # Lasts while this grapple: its instance, generated here.
                held = json.loads(applied.value_json)["instance_id"]
                linked = rider.linked.condition.condition
                if condition_immune(target, linked):
                    out["linked"] = "immune"
                else:
                    value = _condition_value(
                        prepared.attacker, target, linked, None, coordination
                    )
                    value["lasts_while_instance"] = held
                    effects.append(
                        SheetEffect(
                            target=linked.value,
                            operation="apply_condition",
                            value_json=json.dumps(value),
                            subject_kind=subject_key(target)[0],  # type: ignore[arg-type]
                            subject_id=target.subject_id,
                        )
                    )
                    out["linked"] = linked.value
    if rider.rider_save is not None and prepared.rider_save is not None:
        saved: RolledSave = roll_save(prepared.rider_save, dice)
        out["save"] = saved.provenance()
        kind = rider.rider_save.on_failure.condition
        if not saved.succeeded and not condition_immune(target, kind):
            effects.append(
                _condition_effect(
                    prepared, kind, rider.rider_save.duration, coordination
                )
            )
            out["on_failure"] = kind.value
    return effects, {"result": "applied", **out}


def roll(
    prepared: PreparedCreatureAttack,
    dice: DiceService,
    coordination: TurnCoordination | None = None,
) -> RolledCreatureAttack:
    """Roll the attack; on a hit, its damage terms in order, then its hit
    effect on the target as the damage left it."""
    index = prepared.attacker.index
    assert index is not None
    natural = {
        f.face: f
        for f in facts_of(index, "play.d20_tests")
        if isinstance(f, NaturalRollOutcomeFact)
        and f.context is RollContext.ATTACK_ROLL
    }
    roller = ("creature", str(prepared.attacker.subject_id))
    entry = prepared.fact.entry
    attack = request(
        dice,
        prepared.expression,
        RollRequest(
            purpose=RollPurpose.ATTACK,
            roller=roller,
            label=f"{entry} attack",
            modifiers=(
                ("Attack bonus", prepared.attack_bonus, entry),
                *(
                    (("Exhaustion", prepared.exhaustion, EXHAUSTION_D20),)
                    if prepared.exhaustion
                    else ()
                ),
            ),
            dc=prepared.target_ac,
            naturals=tuple(
                (
                    face,
                    (
                        "critical_success"
                        if f.outcome.value == "hit" and f.critical_hit
                        else "success" if f.outcome.value == "hit" else "failure"
                    ),
                )
                for face, f in sorted(natural.items())
            ),
            critical_on_success=bool(prepared.automatic_critical),
            source_refs=(Operation.CREATURE_ATTACK.value, entry),
        ),
    )
    face = natural.get(attack.chosen)
    total = attack.chosen + prepared.attack_bonus + prepared.exhaustion
    if face is not None:
        hit = face.outcome.value == "hit"
        critical = hit and face.critical_hit
    else:
        hit, critical = total >= prepared.target_ac, False
    # The target's Parry, on the die that stands and before any damage die
    # or hit effect (#231 M1): a take is a miss.
    if hit and hit_reactions.parried(
        prepared.parry,
        prepared.target,
        dice,
        label=f"{entry} attack",
        roller=roller,
        faces=attack.raw_rolls or (attack.chosen,),
        total=total,
        ac=prepared.target_ac,
        natural=face is not None,
    ):
        hit = critical = False
    if hit and prepared.automatic_critical:
        critical = True
    spent = creature_effects.spend(
        prepared.attacker, prepared.fact.entry, prepared.usage
    )
    if not hit:
        # A used limited entry is spent whether or not it hits.
        missed = prepared.clauses.no_effect
        return RolledCreatureAttack(
            prepared,
            attack.raw_rolls,
            attack.chosen,
            False,
            False,
            rider_effects=spent,
            clauses={"no_effect": list(missed)} if missed else None,
        )
    from afterworlds.ingestion.mechanical.representation import CriticalDamageFact

    multiplier = next(
        (
            f.damage_dice_multiplier
            for f in facts_of(index, "play.damage_and_healing", "critical_hits")
            if isinstance(f, CriticalDamageFact)
        ),
        None,
    )
    if multiplier is None:
        raise _refuse(RefusalKind.MISSING_AUTHORITY, "no typed critical damage rule")
    target = prepared.target
    rolls: list[int] = []
    parts: list[tuple[int, DamageType]] = []
    terms = list(prepared.fact.hit_damage)
    replaced = prepared.clauses.advantage_damage
    if replaced is not None and prepared.advantaged:
        terms[replaced[0]] = replaced[1]
    effect = prepared.fact.hit_effect
    rider_damage = effect.conditional_damage if effect is not None else None
    if rider_damage is not None and _rider_damage_applies(prepared):
        # Admitted only under Advantage, Bloodied or a charge (_check_rider).
        if rider_damage.mode is DamageMode.INSTEAD:
            assert rider_damage.replaces_hit_damage_index is not None
            terms[rider_damage.replaces_hit_damage_index] = rider_damage.term
        else:
            terms.append(rider_damage.term)
    for term in terms:
        amount = fixed_part(term) or 0
        if term.dice is not None:
            count = term.dice.count * (multiplier if critical else 1)
            drawn = request(
                dice,
                f"{count}{term.dice.die.value}",
                RollRequest(
                    purpose=RollPurpose.DAMAGE,
                    roller=roller,
                    label=f"{entry} damage",
                    modifiers=(
                        (
                            (
                                "Damage",
                                term.dice.modifier + (fixed_part(term) or 0),
                                entry,
                            ),
                        )
                        if term.dice.modifier or fixed_part(term)
                        else ()
                    ),
                    source_refs=(entry,),
                ),
            )
            rolls.extend(drawn.raw_rolls)
            amount += drawn.chosen + term.dice.modifier
        assert term.damage_type is not None
        parts.append((max(0, amount), term.damage_type))
    # The target's Uncanny Dodge or Deflect Attacks, on the damage as rolled
    # (#231 M2): its reduction comes before each part's responses.
    answered = hit_defense.answer(
        prepared.defense,
        target,
        dice,
        parts,
        label=f"{entry} attack",
        light=prepared.selection.target_light,
    )
    parts = list(answered.parts)
    # One hit, one damage: every term together (responses per type).
    (first, first_type), *rest = parts
    result = take_damage(
        target,
        first,
        first_type,
        critical=critical,
        more=tuple(rest),
        dies_at_zero=prepared.clauses.dies_at_zero,
        relentless=True,
        light=prepared.selection.target_light,
    )
    from afterworlds.pipeline.rpg import split

    # Split's resolution backstop on the damage as rolled (#231 M1).
    split.after_damage(
        target,
        [t for _, t in parts],
        result.taken,
        reaction_gone(coordination, target),
    )
    # At a drop to 0, Relentless Rage's save first: the hit effect sees what
    # it left (the preflight refused a route that cannot offer it).
    result = with_relentless_rage(target, result, dice)
    result = with_undead_fortitude(
        target, result, dice, critical=critical, parts=tuple(parts)
    )
    taken = [result]
    from afterworlds.pipeline.rpg import fiend

    # On the final outcome, after every survival effect (#231 M1).
    blessing = fiend.bystander_gains(
        prepared.bystanders,
        target,
        result.outcome,
        prepared.actor,
        dice,
        hidden=prepared.hidden,
    )
    # The hit effect sees what the damage left.
    target = with_effects(target, list(result.effects))
    effects, rider = _rider(prepared, target, dice, coordination)
    more, clauses = _clause_effects(prepared, target, result, coordination)
    effects += more
    storm: tuple[tuple[SheetEffect, ...], dict[str, object] | None, bool] = (
        (),
        None,
        False,
    )
    if prepared.storm is not None and isinstance(target, TurnCharacter):
        from afterworlds.pipeline.rpg import species_traits

        # After the hit's damage and its effect; not when its defensive
        # Reaction was already taken on this hit (one Reaction).
        storm = (
            species_traits.storm_answer(
                prepared.storm,
                # As the hit effect left it (a rider can end its Reaction).
                with_effects(
                    target, [e for e in effects if e.subject_id == target.subject_id]
                ),
                prepared.attacker,
                result,
                dice,
                reacted=hit_defense._taken_in_run(
                    dice, ("character", str(target.subject_id))
                ),
            )
            if answered.reacted is None
            else ((), {"benefit": "storms_thunder", "result": "reaction_used"}, False)
        )
    return RolledCreatureAttack(
        prepared,
        attack.raw_rolls,
        attack.chosen,
        True,
        critical,
        tuple(rolls),
        tuple(taken),
        (*spent, *effects),
        rider,
        clauses,
        *blessing,
        defense=answered,
        storm_effects=storm[0],
        storm=storm[1],
        storm_reacted=storm[2],
    )


def possible_conditions(
    proposal: RollProposal,
    actor: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
) -> dict[tuple[str, str], frozenset[ConditionKind]]:
    """Every condition this attack could apply to its target, whatever the
    dice: falling Unconscious, and its hit effect's conditions."""
    from afterworlds.pipeline.rpg.damage import possible_conditions as damage_kinds

    sel = proposal.creature_attack
    if sel is None:
        return {}
    key = (sel.target.kind, str(sel.target.subject_id))
    # The target may be the acting character, which is not among *subjects*.
    target = _subject(subjects, actor, sel.target)
    attacker = _subject(subjects, actor, sel.attacker)
    if target is None or not isinstance(attacker, TurnCreature):
        return {}
    kinds = set(damage_kinds(target))
    try:
        fact = _attack_fact(attacker, sel.entry)
        plan = creature_clauses.plan(attacker, fact)
        rider_ft = creature_clauses.rider_charge_ft(fact)
        if plan.prone and _predicate(sel, plan, target, sel.entry, rider_ft):
            kinds.add(ConditionKind.PRONE)
    except AdjudicationRefusal:
        return {key: frozenset(kinds)}
    rider = fact.hit_effect
    charge_holds = not _charge_rider(rider) or sel.moved_straight_toward_target
    if rider is not None and rider.condition is not None and charge_holds:
        kinds.add(rider.condition.condition)
    if rider is not None and rider.linked is not None:
        kinds.add(rider.linked.condition.condition)
    if rider is not None and rider.rider_save is not None:
        kinds.add(rider.rider_save.on_failure.condition)
    return {key: frozenset(kinds)}


def multiattack_key(attacker: TurnCreature) -> str:
    """The once-per-turn use a Multiattack takes."""
    return f"{attacker.stored.state.template_record_key}/Multiattack"


def _fits(
    alternative: MultiattackAlternative,
    entries: Counter[str],
    cuts: tuple[int, ...] = (),
) -> bool:
    """Whether *entries* make *alternative* exactly, with ``cuts[i]`` of
    part *i*'s required attacks replaced (not made)."""
    remaining = Counter(entries)
    order = sorted(
        range(len(alternative.parts)), key=lambda i: alternative.parts[i].attack is None
    )
    for i in order:
        part = alternative.parts[i]
        names = {part.attack} if part.attack else set(part.any_of)
        want = (part.count or 0) - (cuts[i] if cuts else 0)
        took = 0
        for name in sorted(names):
            step = min(want - took, remaining[name])
            remaining[name] -= step
            took += step
        if took < want and not part.optional:
            return False
    return not +remaining


def _replaced(
    alternative: MultiattackAlternative,
    replacement: MultiattackReplacement,
    entries: Counter[str],
    attack_entries: set[str],
) -> bool:
    """Whether *entries* make *alternative* with *replacement* used: each
    use of an attack option stands in for ``replaces`` (one if unprinted) of
    the alternative's required attacks (only ``replaces_attack``'s if
    printed); once, or any number of times for "any of these attacks". A
    spell or a non-attack option is not executable here."""
    options = {
        o.entry
        for o in replacement.with_one_of
        if o.spell is None and o.entry in attack_entries
    }
    used = sum(entries[o] for o in options)
    if not used or (used > 1 and not replacement.replaces_any):
        return False
    base = Counter({k: v for k, v in entries.items() if k not in options})
    need = used * (replacement.replaces or 1)
    eligible = [
        (
            0
            if part.optional
            or (
                replacement.replaces_attack is not None
                and replacement.replaces_attack != part.attack
            )
            else part.count or 0
        )
        for part in alternative.parts
    ]
    return any(
        sum(cuts) == need and _fits(alternative, base, cuts)
        for cuts in product(*(range(n + 1) for n in eligible))
    )


def check_multiattack(attacker: TurnCreature, entries: list[str]) -> None:
    """Refuse unless *entries* (one Multiattack's attacks, in order) are one
    printed alternative of the attacker's Multiattack: every required part's
    count, optional parts up to theirs, and nothing else, or that with a
    printed replacement by another attack entry. Alternatives with a
    condition, a count formula, a required use of another entry or an "if
    available" part, optional uses of another entry, and replacements by a
    spell or a non-attack entry, are not executable here."""
    assert attacker.index is not None
    template = template_of(attacker)
    facts = [
        f
        for f in facts_of(attacker.index, template)
        if isinstance(f, CreatureMultiattackFact)
    ]
    if len(facts) != 1:
        raise _refuse(
            RefusalKind.INVALID_SELECTION, f"{template} prints no single Multiattack"
        )
    attack_entries = {
        f.entry
        for f in facts_of(attacker.index, template)
        if isinstance(f, CreatureAttackFact)
    }
    made = Counter(entries)
    for alternative in facts[0].alternatives:
        # An optional use of another entry (a spell, Entangling Rope) is not
        # executed here: the alternative is made without it.
        if alternative.condition is not None or any(
            p.count_formula is not None
            or p.if_available
            or (p.uses_one_of and not p.optional)
            for p in alternative.parts
        ):
            continue
        if _fits(alternative, made) or any(
            _replaced(alternative, r, made, attack_entries)
            for r in facts[0].replacements
        ):
            return
    raise _refuse(
        RefusalKind.INVALID_SELECTION,
        f"{entries} is not an executable alternative of {template}'s Multiattack",
    )
