"""Narrow holds for rules no binding types, checked before any die — CRD
Issue 15d AC1 (#231 Milestone 1, WS-D).

Each entry is a creature trait or Eldritch Invocation that C23 keeps in
prose but that changes a route the adapter executes. Where it can apply, the
route refuses naming it; where its own text rules it out (a holder that is
dead or Incapacitated, damage of another type, a Hydra at full Hit Points
taking less than 25), the route runs. These are holds, not coverage.

Creature traits are keyed by reviewed template (``monsters-A-Z.md`` line in
each comment), as :data:`.damage.ZERO_HP_HELD` is: C23 records a stat block
as one component, so a prose trait has no key of its own. A typed shape is
read instead where one exists (Death Burst's ``clause_trigger``).
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import TYPE_CHECKING

from afterworlds.ingestion.mechanical.representation import (
    ActionCost,
    ClauseTriggerFact,
    ConditionKind,
    DamageAtZeroHitPointsFact,
    DamageType,
    TriggerOn,
)
from afterworlds.models.dnd5e_state import Dnd5eCharacterState, RecordChoice
from afterworlds.models.rpg import SubjectRef
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.conditions import cannot_act, effective
from afterworlds.pipeline.rpg.defense import facts_of
from afterworlds.pipeline.rpg.defense import template as template_of
from afterworlds.pipeline.rpg.familiars import is_familiar
from afterworlds.services.dnd5e_state.turn import (
    TurnCharacter,
    TurnCreature,
    TurnSubject,
)

if TYPE_CHECKING:
    from afterworlds.mapper.models import Square, Token

__all__ = [
    "ABSORPTION",
    "AURA_OF_AUTHORITY",
    "CONTACT_DAMAGE",
    "DAMAGE_TRIGGERED",
    "GIFT_OF_THE_PROTECTORS",
    "HIT_REACTIONS",
    "INVESTMENT",
    "LOATHSOME_LIMBS",
    "MAGICAL_EFFECTS",
    "MULTIPLE_HEADS",
    "SHARED_DAMAGE",
    "SHARED_IN_RANGE",
    "START_TURN_AURAS",
    "START_TURN_SELF",
    "barbed",
    "check_covering",
    "check_shared_damage",
    "fall_shared",
    "dies_trigger",
    "drop_sensitive",
    "grappled_by",
    "picked_invocations",
    "refuse_authority",
    "refuse_contact",
    "refuse_damage",
    "refuse_drop",
    "refuse_familiar_effect",
    "refuse_hit_reaction",
    "refuse_limbs",
    "refuse_magic_resistance",
    "refuse_turn_start",
    "roster_holder",
    "shared_in_range",
    "shares_damage",
    "state_held",
]

_M = "monsters."
_INVOCATION = "classes.warlock.eldritch_invocation_options."
#: "reduced to 0 Hit Points but not killed outright, the creature magically
#: drops to 1 Hit Point instead" (classes.md:9050), for a name on the page.
GIFT_OF_THE_PROTECTORS = _INVOCATION + "gift_of_the_protectors"
#: The familiar's save DC is the Warlock's, and its Bludgeoning, Piercing or
#: Slashing damage may be Necrotic or Radiant (classes.md:9064-9066).
INVESTMENT = _INVOCATION + "investment_of_the_chain_master"

#: "Whenever the hydra takes 25 damage or more on a single turn, one of its
#: heads dies" (:9763). No state records a turn's damage or the heads.
MULTIPLE_HEADS = {_M + "hydra.hydra": 25}
#: "If the troll ends any turn Bloodied and took 15+ Slashing damage during
#: that turn, one of the troll's limbs is severed" (:17246). No state records
#: a turn's Slashing damage, a limb or the 4/Day uses.
LOATHSOME_LIMBS = {_M + "troll.troll": 15}
#: Damage of one type that changes the creature beyond its Hit Points.
DAMAGE_TRIGGERED: dict[str, tuple[str, DamageType]] = {
    _M + "flesh_golem.flesh_golem": ("Aversion to Fire", DamageType.FIRE),  # :6278
    _M + "water_elemental.water_elemental": ("Freeze", DamageType.COLD),  # :18047
}
#: "it regains a number of Hit Points equal to the ... damage dealt": C23
#: types the Immunity, not the regain, so only a creature below its maximum
#: is held.
ABSORPTION: dict[str, tuple[str, DamageType]] = {
    _M + "clay_golem.clay_golem": ("Acid Absorption", DamageType.ACID),  # :3787
    _M
    + "flesh_golem.flesh_golem": (
        "Lightning Absorption",
        DamageType.LIGHTNING,
    ),  # :6285
    _M + "iron_golem.iron_golem": ("Fire Absorption", DamageType.FIRE),  # :10183
    _M
    + "shambling_mound.shambling_mound": (
        "Lightning Absorption",
        DamageType.LIGHTNING,
    ),  # :15049
}
#: Corrosive Form: a melee hit on it costs the attacker Acid damage (the
#: Pudding) and a nonmagical weapon touching it loses accuracy (:1921, :8002).
#: Nonmagical ammunition is destroyed, which an expended piece already is.
CONTACT_DAMAGE = {
    _M + "black_pudding.black_pudding": "Corrosive Form",
    _M + "gray_ooze.gray_ooze": "Corrosive Form",
}
#: "the hobgoblin and its allies have Advantage on attack rolls and saving
#: throws, provided the hobgoblin doesn't have the Incapacitated condition"
#: (:9519).
AURA_OF_AUTHORITY = {_M + "hobgoblins.hobgoblin_captain": "Aura of Authority"}
#: "automatically succeeds on saving throws against spells and other magical
#: effects" (:13797); no route types whether another creature's effect is
#: magical.
_GREATER_MAGIC_RESISTANCE = {_M + "rakshasa.rakshasa": "Greater Magic Resistance"}
#: Creature entries (``"<template>:<entry>"``, as ``roster.EXECUTABLE``)
#: forcing a save that the source labels magical: "An effect is magical if
#: it is created by a spell, a magic item, or a phenomenon that a rule labels
#: as magical" (``rules-glossary.md``:1062). No roster entry is a spell or a
#: magic item. Reviewed against the stat block of every creature with a
#: save-forcing roster entry (``ac1_contributors.json``, ``magic_scan``).
MAGICAL_EFFECTS = frozenset(
    {
        # "The sphinx emits a magical roar" (:16154): each of its roars.
        _M + "sphinxes.sphinx_of_valor:First Roar",
        _M + "sphinxes.sphinx_of_valor:Second Roar",
        _M + "sphinxes.sphinx_of_valor:Third Roar",
        # Named magic (:4370, :4467); not an executable roster entry today.
        _M + "copper_dragons.adult_copper_dragon:Giggling Magic",
        _M + "copper_dragons.ancient_copper_dragon:Giggling Magic",
    }
)
#: Another creature's aura that forces a save on a creature starting its turn
#: near it: (entry, whether its text ends it while Incapacitated).
START_TURN_AURAS: dict[str, tuple[str, bool]] = {
    _M + "ghast.ghast": ("Stench", False),  # :6748
    _M + "gibbering_mouther.gibbering_mouther": ("Gibbering", True),  # :6991
    _M + "hezrou.hezrou": ("Stench", False),  # :9207
    _M + "pit_fiend.pit_fiend": ("Fear Aura", True),  # :13196
    _M + "sea_hag.sea_hag": ("Vile Appearance", False),  # :14880
}
#: Another creature's trait changing the damage a creature it covers takes
#: (#231 M1): (entry, the one damage type it changes, ``None``: any). No state
#: records an amulet's wearer, a rider or the grant, so the GameMaster names
#: the holder in ``auras_in_range`` when it covers the damaged creature
#: (:func:`check_shared_damage`).
SHARED_DAMAGE: dict[str, tuple[str, DamageType | None]] = {
    # "If the guardian is within 60 feet of the amulet's wearer, half of any
    # damage the wearer takes (round up) is transferred to the guardian" (:15129).
    _M + "shield_guardian.shield_guardian": ("Bound", None),
    # "can grant Resistance to Fire damage to a rider while it is on the
    # nightmare" (:12322).
    _M + "nightmare.nightmare": ("Confer Fire Resistance", DamageType.FIRE),
}
#: The holders whose cover is a spatial fact a move can falsify (Bound's 60
#: feet); a rider stays on its mount.
SHARED_IN_RANGE = frozenset({_M + "shield_guardian.shield_guardian"})
#: The creature's own turn-start roll or damage: Berserk "whenever the golem
#: starts its turn Bloodied" (:3789, :6280); Barbed Hide on "any creature it
#: is grappling or any creature grappling it" (:1163).
START_TURN_SELF: dict[str, str] = {
    _M + "clay_golem.clay_golem": "Berserk",
    _M + "flesh_golem.flesh_golem": "Berserk",
    _M + "barbed_devil.barbed_devil": "Barbed Hide",
}
#: A Reaction answering a hit by an attack roll on the creature (#231 M1):
#: Protective Magic "casts Counterspell or Shield in response to the spell's
#: trigger" (:10715 Lich, :10817 Mage, :10912 Archmage), Shield's being "hit
#: by an attack roll" (``spells.md``:4913), +5 AC against it. C26 types only
#: the Mage's and Archmage's 3/Day (``CreatureEntryUsageFact``), read here.
HIT_REACTIONS: dict[str, str] = {
    _M + "lich.lich": "Protective Magic",
    _M + "mages.mage": "Protective Magic",
    _M + "mages.archmage": "Protective Magic",
}


def _unsupported(detail: str) -> AdjudicationRefusal:
    return AdjudicationRefusal(RefusalKind.UNSUPPORTED_CAPABILITY, detail)


def _template(subject: TurnSubject | None) -> str | None:
    return template_of(subject) if isinstance(subject, TurnCreature) else None


def _has(subject: TurnSubject, condition: ConditionKind) -> bool:
    assert subject.index is not None
    return any(e.condition is condition for e in effective(subject, subject.index))


def _dead(subject: TurnSubject) -> bool:
    death = subject.stored.state.death_state
    return death is not None and death.dead


def _active(subject: TurnSubject, ends_incapacitated: bool) -> bool:
    """A holder's trait works: it is alive and, where its text says so, not
    Incapacitated by a condition this Turn cannot end."""
    from afterworlds.pipeline.rpg.bystanders import settled_incapacitated

    return not _dead(subject) and not (
        ends_incapacitated and settled_incapacitated(subject)
    )


def picked_invocations(state: Dnd5eCharacterState) -> set[str]:
    """Every invocation record the sheet records picking, validated or not:
    a hold reads the claim, so an invalid sheet cannot fail it open."""
    return {
        s.record_key
        for c in state.choices or ()
        for s in c.selected
        if isinstance(s, RecordChoice) and s.record_key.startswith(_INVOCATION)
    }


def _picked(subject: TurnSubject | None, record: str) -> bool:
    return isinstance(subject, TurnCharacter) and record in picked_invocations(
        subject.stored.state
    )


def dies_trigger(target: TurnSubject) -> str | None:
    """The typed entry *target* fires when it dies (Death Burst, Death
    Throes: ``clause_trigger`` on ``source_dies``)."""
    if not isinstance(target, TurnCreature) or target.index is None:
        return None
    return next(
        (
            f.entry
            for f in facts_of(target.index, template_of(target))
            if isinstance(f, ClauseTriggerFact) and f.on is TriggerOn.SOURCE_DIES
        ),
        None,
    )


def drop_sensitive(target: TurnSubject) -> bool:
    """Whether a held trait of *target* turns on how much damage it takes.
    Typed Loathsome Limbs is executed, not held (:mod:`.troll_limbs`: each
    hit's Slashing is tallied on the state it read), so it adds no hold."""
    from afterworlds.pipeline.rpg import troll_limbs

    template = _template(target) or ""
    return (
        dies_trigger(target) is not None
        or template in MULTIPLE_HEADS
        or (template in LOATHSOME_LIMBS and troll_limbs.severance(target) is None)
        or _picked(target, GIFT_OF_THE_PROTECTORS)
    )


def state_held(subject: TurnSubject, turn_start: bool) -> bool:
    """Whether a hold on *subject* reads state an earlier operation of the
    Turn can change: its Hit Points as damage reaches it, or (*turn_start*)
    its Hit Points or grapples as its turn begins."""
    template = _template(subject) or ""
    if turn_start:
        return template in START_TURN_SELF
    return drop_sensitive(subject) or template in ABSORPTION


def refuse_hit_reaction(target: TurnSubject, reaction_spent: bool) -> None:
    """Refuse, before any die, an attack roll whose hit *target*'s held
    Reaction (:data:`HIT_REACTIONS`) can answer. Silent where none can: its
    Reaction is spent (*reaction_spent*), a condition keeps it from taking
    Reactions, it is dead, or its printed uses are spent. The detail names
    neither the template nor what is left. Only a recorded condition rules
    it out: one an earlier operation of the Turn only might apply (the
    preflight's projection) may never land (#231 M1, as
    :func:`.hit_reactions.refuse` reads it)."""
    from afterworlds.pipeline.rpg.hit_reactions import _settled

    template = _template(target)
    entry = HIT_REACTIONS.get(template or "")
    if entry is None or reaction_spent or _dead(target):
        return
    if cannot_act(_settled(target), ActionCost.REACTION) is not None:
        return
    from afterworlds.pipeline.rpg import creature_effects

    assert isinstance(target, TurnCreature)
    # No counters recorded: whether a use is left is unknown, so it is held.
    recorded = target.stored.state.usage_counters is not None
    if recorded and creature_effects.remaining(target, entry) == 0:
        return
    raise _unsupported(
        f"the target's {entry} can answer a hit by this attack roll with a "
        "Reaction and is not executable here"
    )


def refuse_damage(target: TurnSubject, damage_type: DamageType) -> None:
    """Refuse damage of *damage_type* to *target* that a held trait changes
    whatever its amount: Aversion to Fire, Freeze, and an Absorption while
    the creature is below its maximum (at it, the typed Immunity is the
    whole answer)."""
    template = _template(target)
    if template is None:
        return
    for table, below_maximum in ((DAMAGE_TRIGGERED, False), (ABSORPTION, True)):
        entry, kind = table.get(template, ("", None))
        if kind is not damage_type:
            continue
        hp = target.stored.state.hit_points
        if below_maximum and hp is not None and hp.current >= hp.maximum:
            continue
        raise _unsupported(
            f"{template}/{entry} changes the {damage_type.value} damage it takes "
            "and is not executable here"
        )


def _can_kill(
    target: TurnSubject, reach: int | None, kills_at_zero: bool, lethal: bool
) -> bool:
    """Whether damage of at most *reach* (``None``: unknown) can kill
    *target*. A monster dies at 0 (*lethal*: the damage can drop it there),
    as does any target of an attack that kills at 0 (*kills_at_zero*). Under
    character treatment it falls Unconscious instead and dies only of
    massive damage, the remainder past 0 at least its Hit Point maximum, or,
    already at 0, of the death-save failures one hit adds (a Critical Hit's
    counted) or damage at least that maximum (``play.damage_and_healing``)."""
    treatment = getattr(target.stored.state, "zero_hit_point_treatment", None)
    if kills_at_zero or treatment is None or not treatment.as_character:
        return lethal
    if reach is None:
        return True
    hp = target.stored.state.hit_points
    assert hp is not None  # noqa: S101 - the caller read it
    maximum = hp.maximum - (hp.maximum_reduction or 0)
    if hp.current > 0:
        return reach - hp.current - (hp.temporary or 0) >= maximum
    death = target.stored.state.death_state
    assert target.index is not None  # noqa: S101 - a creature's authority
    rule = [
        f
        for f in facts_of(
            target.index, "play.damage_and_healing", "damage_at_0_hit_points"
        )
        if isinstance(f, DamageAtZeroHitPointsFact)
    ]
    if death is None or len(rule) != 1:
        return True
    worst = max(rule[0].failures, rule[0].critical_hit_failures)
    return reach >= maximum or death.failures + worst >= 3


def refuse_drop(
    target: TurnSubject,
    most: int | None,
    factor: int = 1,
    *,
    kills_at_zero: bool = False,
    survived: bool = False,
) -> None:
    """Refuse, before any die, damage that could reach a held trait's
    threshold: one that can kill a Death Burst holder (:func:`_can_kill`,
    by its zero-HP treatment) or drop a Gift of the Protectors holder to 0
    (*most* × *factor*, its vulnerability, at least its Hit Points; unknown
    counts as able), and any damage to a Hydra but less than 25 at its
    maximum. *kills_at_zero*: the attack's own clause kills at 0.
    *survived*: after the dice, the outcome is known not to be a death, so
    no burst fires. A knockout spares the burst at resolution
    (:func:`.damage.take_damage`)."""
    hp = target.stored.state.hit_points
    if hp is None or _dead(target):
        return
    reach = None if most is None else most * factor
    lethal = reach is None or reach >= hp.current + (hp.temporary or 0)
    template = _template(target)
    burst = dies_trigger(target)
    if (
        burst is not None
        and not survived
        and _can_kill(target, reach, kills_at_zero, lethal)
    ):
        raise _unsupported(
            f"{template}/{burst} resolves when it dies, which this damage can "
            "cause, and is not executable here"
        )
    heads = MULTIPLE_HEADS.get(template or "")
    if heads is not None and (
        reach is None or reach >= heads or hp.current < hp.maximum
    ):
        raise _unsupported(
            f"{template}/Multiple Heads turns on the damage it takes in a turn, "
            "which is not recorded, and is not executable here"
        )
    if _picked(target, GIFT_OF_THE_PROTECTORS) and hp.current > 0 and lethal:
        raise _unsupported(
            f"the target's {GIFT_OF_THE_PROTECTORS} can answer this drop to 0 Hit "
            "Points and is not executable here"
        )


def refuse_dying_burst(
    subject: TurnSubject, natural_one_failures: int, failures_to_die: int
) -> None:
    """Refuse, before its die, the death save of a dying Death Burst holder
    (character treatment) that can kill it: its recorded failures plus a
    natural 1's (*natural_one_failures*) reach *failures_to_die*."""
    burst = dies_trigger(subject)
    death = subject.stored.state.death_state
    if burst is None or death is None:
        return
    if death.failures + natural_one_failures >= failures_to_die:
        raise _unsupported(
            f"{_template(subject)}/{burst} resolves when it dies, which this death "
            "save can cause, and is not executable here"
        )


def refuse_limbs(target: TurnSubject, slashing: int | None) -> None:
    """Refuse Slashing damage that could set up Loathsome Limbs: 15+ Slashing
    in a turn the troll ends Bloodied (*slashing*: the hit's Slashing bound,
    ``0`` none, ``None`` unknown). Slashing runs only on a troll at its
    maximum (no damage yet this turn) and under the threshold, so the Slashing
    a turn executes stays under 15 and the Bloodied clause is never reached;
    other damage is never held (it cannot add Slashing).

    shortcut: "at its maximum" stands for "no damage yet this turn"; healing
    a troll mid-turn would break that. Upgrade with a per-turn Slashing record,
    which would also lift the over-hold on a damaged troll."""
    template = _template(target) or ""
    threshold = LOATHSOME_LIMBS.get(template)
    hp = target.stored.state.hit_points
    if threshold is None or hp is None or _dead(target) or slashing == 0:
        return
    if hp.current < hp.maximum or slashing is None or slashing >= threshold:
        raise _unsupported(
            f"{template}/Loathsome Limbs turns on the Slashing damage it takes in "
            "a turn, which is not recorded, and is not executable here"
        )


def refuse_contact(target: TurnSubject, contact: bool) -> None:
    """Refuse an attack whose hit touches a Corrosive Form holder (*contact*:
    any attack but fired ammunition)."""
    entry = CONTACT_DAMAGE.get(_template(target) or "")
    if entry is not None and contact:
        raise _unsupported(
            f"{_template(target)}/{entry} answers a hit that touches it and is not "
            "executable here"
        )


def _captains(subjects: Iterable[TurnSubject]) -> list[str]:
    return [
        f"{_template(s)}/{AURA_OF_AUTHORITY[t]}"
        for s in subjects
        if (t := _template(s) or "") in AURA_OF_AUTHORITY and _active(s, True)
    ]


def refuse_authority(roller: TurnSubject) -> None:
    """Refuse an active Aura of Authority holder's own attack roll or save.
    Another roller beside a holder is :func:`check_covering`'s question."""
    found = _captains([roller])
    if found:
        raise _unsupported(
            f"{found[0]} can give this roll Advantage and is not executable here"
        )


def roster_holder(subject: TurnSubject) -> bool:
    """Whether *subject* holds a trait that changes another combatant's turn
    start or roll (:func:`check_covering`), or the damage another takes
    (:func:`check_shared_damage`), or answers a hit on another with its
    Reaction (Protection, :data:`.hit_reactions.BYSTANDER`, whatever Bound's
    table holds)."""
    from afterworlds.pipeline.rpg.hit_reactions import BYSTANDER

    template = _template(subject) or ""
    return (
        template in START_TURN_AURAS
        or template in AURA_OF_AUTHORITY
        or template in SHARED_DAMAGE
        or template in BYSTANDER
    )


def shares_damage(subject: TurnSubject) -> bool:
    """Whether *subject* holds a :data:`SHARED_DAMAGE` trait. Reads the
    recorded template before certifying it, so any subject can be asked."""
    state = subject.stored.state
    recorded = getattr(state, "template_record_key", None)
    return recorded in SHARED_DAMAGE and _template(subject) == recorded


def _ref_key(ref: SubjectRef) -> tuple[str, str]:
    return ref.kind, str(ref.subject_id)


def check_shared_damage(
    victim: TurnSubject,
    types: Iterable[DamageType | None],
    subjects: Iterable[TurnSubject],
    in_range: Iterable[SubjectRef] | None,
) -> None:
    """Refuse, before any die, damage of *types* to *victim* another
    creature's :data:`SHARED_DAMAGE` trait can change: Bound for any damage,
    Confer Fire Resistance for Fire (``None`` in *types*: chosen at use).
    The GameMaster's *in_range* names each holder that covers *victim* (the
    guardian within 60 feet of the amulet's wearer; the nightmare that
    granted its rider the Resistance); unnamed, it does not. Damage to the
    holder itself is no question. Details name neither holder, trait nor
    effect: they reach the player (the Turn's error summary), and the holder
    may be a creature the player has not met; the GameMaster's scene marks
    each holder (``damage_cover``)."""
    kinds = set(types)
    asked: set[tuple[str, str]] = set()
    for holder in subjects:
        if not isinstance(holder, TurnCreature):
            continue
        if holder.subject_id == victim.subject_id or not shares_damage(holder):
            continue
        if _dead(holder):  # as every held trait here: a dead holder's is off
            continue
        _, kind = SHARED_DAMAGE[template_of(holder)]
        if kind is None or kind in kinds or None in kinds:
            asked.add(("creature", str(holder.subject_id)))
    if not asked:
        return
    if in_range is None:
        raise AdjudicationRefusal(
            RefusalKind.MISSING_STATE,
            "another creature's trait may change this damage; state "
            "auras_in_range (an empty list if none covers it)",
        )
    if asked & {_ref_key(r) for r in in_range}:
        raise _unsupported(
            "a covering creature's trait changes this damage and is not "
            "executable here"
        )


#: Bound's printed distance (:15129), for a fall, where no GameMaster states
#: the range: only a guardian farther than this from every square the fall
#: can land on is out of it.
BOUND_RANGE_FT = 60


def fall_shared(
    holders: Iterable[TurnSubject],
    route: Sequence[Square] | None,
    tokens: Iterable[Token],
) -> None:
    """Refuse, before the die of a fall that can damage the mover, a fall a
    :data:`SHARED_DAMAGE` trait could change: no GameMaster names a wearer
    for a fall, so the map decides, as :func:`.bystanders.fall_auras` does.
    A living holder of a trait that changes Bludgeoning damage (Bound; not
    Confer Fire Resistance), with no token on the mover's map, or placed
    farther than :data:`BOUND_RANGE_FT` from every square of *route* (where
    the fall lands), is out of range; placed only coarsely, or within it, or
    with no detailed *route* to measure, it refuses. Details name nothing."""
    from afterworlds.mapper.geometry import distance_to_token_ft

    placed = {t.ref: t for t in tokens}
    for holder in holders:
        if not isinstance(holder, TurnCreature) or not shares_damage(holder):
            continue
        _, kind = SHARED_DAMAGE[template_of(holder)]
        if _dead(holder) or kind not in (None, DamageType.BLUDGEONING):
            continue
        token = placed.get(f"creature:{holder.subject_id}")
        if token is None:
            continue
        if token.square is None or not route:
            raise AdjudicationRefusal(
                RefusalKind.MISSING_STATE,
                "where another creature stands is known only coarsely, so whether "
                "its trait changes this fall's damage is unknown",
            )
        near = (distance_to_token_ft(s, token) for s in route)
        if any(d is None or d <= BOUND_RANGE_FT for d in near):
            raise _unsupported(
                "another creature's trait can change this fall's damage and is "
                "not executable here"
            )


def shared_in_range(subjects: Iterable[TurnSubject]) -> set[tuple[str, str]]:
    """The :data:`SHARED_IN_RANGE` holders among *subjects*, and the
    Protection holders (:data:`.hit_reactions.BYSTANDER`, its 5 feet,
    whatever Bound's table holds): a damaging operation's ``auras_in_range``
    states their range, so an earlier operation moving one makes it stale."""
    from afterworlds.pipeline.rpg.hit_reactions import BYSTANDER, _recorded

    return {
        ("creature", str(s.subject_id))
        for s in subjects
        if isinstance(s, TurnCreature)
        and (
            (shares_damage(s) and s.stored.state.template_record_key in SHARED_IN_RANGE)
            or _recorded(s, BYSTANDER) is not None
        )
    }


def check_covering(
    holders: Iterable[TurnSubject],
    starting: str | None,
    rollers: set[str],
    in_range: Iterable[SubjectRef] | None,
) -> set[str]:
    """Refuse, before any die, an operation another combatant's held trait
    can change: a start-of-turn aura when *starting* (a subject id) begins
    its turn, or an Aura of Authority on an attack roll or save by one of
    *rollers* (subject ids). The GameMaster's *in_range* is the range and
    ally evidence: a holder named there covers the operation; unnamed, it
    is out of range or (Authority) no ally within 10 feet. Unstated while an
    active holder could apply asks the GameMaster. Details name no holder:
    the encounter's roster may hold combatants the player has not met.
    Returns the ids of the holders asked about (their range is consumed)."""
    asked: set[str] = set()
    for holder in holders:
        hid = str(holder.subject_id)
        template = _template(holder) or ""
        aura = START_TURN_AURAS.get(template)
        reaches_start = aura is not None and starting not in (None, hid)
        authority = template in AURA_OF_AUTHORITY and bool(rollers - {hid})
        # A start aura or Authority alone; a holder is never both (tables).
        works = aura[1] if aura is not None else True
        if (reaches_start or authority) and _active(holder, works):
            asked.add(hid)
    if not asked:
        return asked
    if in_range is None:
        raise AdjudicationRefusal(
            RefusalKind.MISSING_STATE,
            "another combatant's trait may change this operation; state "
            "auras_in_range (an empty list if none covers it)",
        )
    if asked & {str(r.subject_id) for r in in_range}:
        raise _unsupported(
            "a covering combatant's trait changes this operation and is not "
            "executable here"
        )
    return asked


def refuse_magic_resistance(target: TurnSubject, effect: str) -> None:
    """Refuse a save that *effect* (``"<template>:<entry>"``, an executable
    roster entry) forces on a Greater Magic Resistance holder, where the
    source labels it magical (:data:`MAGICAL_EFFECTS`): the holder succeeds
    automatically, which is not executed. Any other entry's save is ordinary
    for it."""
    entry = _GREATER_MAGIC_RESISTANCE.get(_template(target) or "")
    if entry is not None and effect in MAGICAL_EFFECTS:
        raise _unsupported(
            f"{_template(target)}/{entry} wins saves against magical effects, "
            "such as this one, and is not executable here"
        )


def refuse_familiar_effect(
    source: TurnSubject, subjects: dict[tuple[str, str], TurnSubject]
) -> None:
    """Refuse a familiar's save effect whose summoner may hold Investment of
    the Chain Master (its DC and damage type are the Warlock's): a summoner
    not read for this Turn, or one recording the pick."""
    summon = source.stored.state.summon if isinstance(source, TurnCreature) else None
    if summon is None or not is_familiar(source):
        return
    who = summon.summoner_subject
    summoner = next((s for s in subjects.values() if s.subject_id == who), None)
    if summoner is None or _picked(summoner, INVESTMENT):
        raise _unsupported(
            f"{INVESTMENT} can set this familiar's save DC and damage type and is "
            "not executable here"
        )


def barbed(subject: TurnSubject) -> bool:
    """Whether *subject* holds Barbed Hide (:data:`START_TURN_SELF`)."""
    return START_TURN_SELF.get(_template(subject) or "") == "Barbed Hide"


def grappled_by(other: TurnSubject, holder: TurnSubject) -> bool:
    """Whether *other* records the Grappled condition *holder* imposes."""
    from afterworlds.pipeline.rpg.mastery import reference

    me = reference(holder)
    return any(
        c.condition is ConditionKind.GRAPPLED and c.referent == me
        for c in other.stored.state.conditions or ()
    )


def refuse_turn_start(
    subject: TurnSubject, subjects: Iterable[TurnSubject] = ()
) -> None:
    """Refuse, before any die, a turn start the subject's own held trait
    changes: Berserk (Bloodied) or Barbed Hide (grappling or grappled, among
    the subjects read). Another combatant's start-of-turn aura is
    :func:`check_covering`'s question."""
    from afterworlds.pipeline.rpg.damage import bloodied

    others = [s for s in subjects if s.subject_id != subject.subject_id]
    template = _template(subject)
    own = START_TURN_SELF.get(template or "")
    if own == "Berserk" and bloodied(subject):
        raise _unsupported(
            f"{template}/Berserk rolls as its turn begins Bloodied and is not "
            "executable here"
        )
    if barbed(subject):
        grappling = any(grappled_by(s, subject) for s in others)
        if grappling or _has(subject, ConditionKind.GRAPPLED):
            raise _unsupported(
                f"{template}/Barbed Hide deals damage as its turn begins to a "
                "creature in a grapple with it and is not executable here"
            )
