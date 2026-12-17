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

from collections.abc import Iterable

from afterworlds.ingestion.mechanical.representation import (
    ClauseTriggerFact,
    ConditionKind,
    DamageType,
    TriggerOn,
)
from afterworlds.models.dnd5e_state import Dnd5eCharacterState, RecordChoice
from afterworlds.models.rpg import SubjectRef
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.conditions import effective
from afterworlds.pipeline.rpg.defense import facts_of
from afterworlds.pipeline.rpg.defense import template as template_of
from afterworlds.pipeline.rpg.familiars import is_familiar
from afterworlds.services.dnd5e_state.turn import (
    TurnCharacter,
    TurnCreature,
    TurnSubject,
)

__all__ = [
    "ABSORPTION",
    "AURA_OF_AUTHORITY",
    "CONTACT_DAMAGE",
    "DAMAGE_TRIGGERED",
    "GIFT_OF_THE_PROTECTORS",
    "INVESTMENT",
    "MULTIPLE_HEADS",
    "START_TURN_AURAS",
    "START_TURN_SELF",
    "barbed",
    "check_covering",
    "dies_trigger",
    "drop_sensitive",
    "grappled_by",
    "picked_invocations",
    "refuse_authority",
    "refuse_contact",
    "refuse_damage",
    "refuse_drop",
    "refuse_familiar_effect",
    "refuse_magic_resistance",
    "refuse_turn_start",
    "roster_holder",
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
#: Another creature's aura that forces a save on a creature starting its turn
#: near it: (entry, whether its text ends it while Incapacitated).
START_TURN_AURAS: dict[str, tuple[str, bool]] = {
    _M + "ghast.ghast": ("Stench", False),  # :6748
    _M + "gibbering_mouther.gibbering_mouther": ("Gibbering", True),  # :6991
    _M + "hezrou.hezrou": ("Stench", False),  # :9207
    _M + "pit_fiend.pit_fiend": ("Fear Aura", True),  # :13196
    _M + "sea_hag.sea_hag": ("Vile Appearance", False),  # :14880
}
#: The creature's own turn-start roll or damage: Berserk "whenever the golem
#: starts its turn Bloodied" (:3789, :6280); Barbed Hide on "any creature it
#: is grappling or any creature grappling it" (:1163).
START_TURN_SELF: dict[str, str] = {
    _M + "clay_golem.clay_golem": "Berserk",
    _M + "flesh_golem.flesh_golem": "Berserk",
    _M + "barbed_devil.barbed_devil": "Barbed Hide",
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
    """Whether a held trait of *target* turns on how much damage it takes."""
    return (
        dies_trigger(target) is not None
        or (_template(target) or "") in MULTIPLE_HEADS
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


def refuse_drop(target: TurnSubject, most: int | None, factor: int = 1) -> None:
    """Refuse, before any die, damage that could reach a held trait's
    threshold: one that can kill a Death Burst holder or drop a Gift of the
    Protectors holder to 0 (*most* × *factor*, its vulnerability, at least
    its Hit Points; unknown counts as able), and any damage to a Hydra but
    less than 25 at its maximum. A knockout spares the burst at resolution
    (:func:`.damage.take_damage`)."""
    hp = target.stored.state.hit_points
    if hp is None or _dead(target):
        return
    reach = None if most is None else most * factor
    lethal = reach is None or reach >= hp.current + (hp.temporary or 0)
    template = _template(target)
    burst = dies_trigger(target)
    if burst is not None and lethal:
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
    start or roll (:func:`check_covering`)."""
    template = _template(subject) or ""
    return template in START_TURN_AURAS or template in AURA_OF_AUTHORITY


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


def refuse_magic_resistance(target: TurnSubject) -> None:
    """Refuse another creature's effect forcing a Greater Magic Resistance
    holder's save: the effect may be magical, which no route records."""
    entry = _GREATER_MAGIC_RESISTANCE.get(_template(target) or "")
    if entry is not None:
        raise _unsupported(
            f"{_template(target)}/{entry} wins saves against magical effects, and "
            "whether this one is magical is not recorded"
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
