"""Creature Reactions answering an attack roll — CRD Issue 15d (#231 M1).

C26 keeps each of these Reactions in prose (one component per stat block), and
no route offers the GameMaster the holder's choice, so where one can answer
an attack roll the attack refuses by name before any die (a guarded refusal,
the row stays open). Where the printed trigger or the holder's state rules it
out, the attack runs. Read from ``monsters-A-Z.md`` (line per entry):

* **Parry** ×7 and **Riposte**: "hit by a melee attack roll while holding a
  weapon"; a ranged attack (a thrown weapon included) cannot trigger them.
  Nothing records what a stat-block creature holds, so holding is never
  ruled out.
* **Whirlwind of Sand**, **Reflexive Antennae**: any attack roll that hits.
* **Redirect Attack**: an attack roll against the goblin by "a creature the
  goblin can see", before the roll; ruled out wherever the attack's own
  sight says the goblin can't see the attacker (#231 M2, PR #268: Darkness
  beyond its Darkvision, magical Darkness, Blinded, an Invisible attacker),
  else when it is recorded Blinded or the attacker Invisible. The ally it
  needs is not recorded, so it is never ruled out on that ground.
* **Deflect Missile (Recharge 5–6)**: a ranged attack roll's hit dealing
  Bludgeoning, Piercing or Slashing damage; ruled out once its typed
  Recharge is spent.
* **Protection** (the Shield Guardian, a bystander): an attack roll hits
  "the wearer of the guardian's amulet while the wearer is within 5 feet of
  the guardian". No state records the wearer; the GameMaster's
  ``auras_in_range`` naming the guardian (Bound: within 60 feet of the
  wearer, ``prose_holds.SHARED_DAMAGE``) is the only evidence, and 5 feet is
  inside it, so an unnamed guardian cannot protect this target. A named one
  stays held wherever a map places it (no typed reach); a map placing it
  beyond Bound's 60 feet contradicts the naming (:mod:`.aura_reach`).

Any holder is ruled out when dead, kept from Reactions by a condition, or its
Reaction is spent in the Turn's encounter, except the **Marilith**, whose
Reactive gives it "one Reaction on every turn of combat" (:11143): it is
ruled out only by a Reaction recorded taken in the active turn
(``ReactionSpent.taken_in_turn``); one from an earlier turn, or a record
naming no turn, may be renewed, so its Parry stays held unless the typed
allowance renews it (:func:`.reactions.renews`, C27).

Protective Magic (the Lich, Mage and Archmage) is the same shape and stays
:func:`.prose_holds.refuse_hit_reaction`'s, called by ``damage.preflight``.

**Parry take, decline or inapplicable** (#231 M1, :mod:`.reaction_choices`).
Where the holder's typed response executes (``executable(holder)``, an
``ac_bonus``: C27 ``creature_hit_armor_class_reaction``; nothing on recorded
C26) and the GameMaster chooses, :func:`refuse` returns the Parry's plan
instead of refusing. After the attack die, before any damage die, rider or
other effect, :func:`parried` asks the GameMaster one typed question, and
only where the bonus can change the result: not on a natural 20 (a hit
regardless of AC), nor when the total beats the raised AC. The same question
carries the weapon test ("while holding a weapon"): the holder's weapon
attack entries as hints, ``held`` unknown (no in-hand record exists for a
stat-block creature), and the GameMaster attests the weapon in hand as a
scene fact or answers ``inapplicable``. A take is a miss; a decline or an
inapplicable answer keeps the hit. Where no question can follow the die
(:func:`.steps.can_decide`: no sequence wired), the hold stands before it.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, replace
from typing import Literal
from uuid import UUID

from afterworlds.ingestion.mechanical.representation import (
    ActionCost,
    ConditionKind,
    DamageType,
    RangeClass,
)
from afterworlds.models.dnd5e_state import SubjectReference, TurnCoordination
from afterworlds.models.rpg import SubjectRef
from afterworlds.pipeline.rpg import reaction_choices
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.conditions import cannot_act, effective
from afterworlds.pipeline.rpg.defense import template as template_of
from afterworlds.pipeline.rpg.dice import DecisionOption, DecisionRequest, DiceService
from afterworlds.pipeline.rpg.reaction_choices import Answering
from afterworlds.services.dnd5e_state.turn import TurnCreature, TurnSubject

__all__ = [
    "BYSTANDER",
    "EVERY_TURN",
    "OWN",
    "PARRY",
    "HitReaction",
    "parried",
    "refuse",
    "weapon_hints",
]

_M = "monsters."
_PHYSICAL = frozenset(
    {DamageType.BLUDGEONING, DamageType.PIERCING, DamageType.SLASHING}
)


@dataclass(frozen=True)
class HitReaction:
    """One holder's Reaction: its entry, what triggers it, and its line."""

    entry: str
    #: ``melee_hit``: hit by a melee attack roll; ``hit``: hit by any attack
    #: roll; ``attack``: any attack roll against it (before the roll);
    #: ``ranged_physical_hit``: hit by a ranged attack roll dealing
    #: Bludgeoning, Piercing or Slashing damage.
    trigger: Literal["melee_hit", "hit", "attack", "ranged_physical_hit"]
    line: int
    #: The trigger names "a creature the holder can see".
    sees_attacker: bool = False


PARRY = "Parry"


def _parry(line: int) -> HitReaction:
    return HitReaction(PARRY, "melee_hit", line)


#: The target's own Reaction, by reviewed template.
OWN: dict[str, HitReaction] = {
    _M + "bandits.bandit_captain": _parry(1091),
    _M + "erinyes.erinyes": _parry(5882),
    _M + "gladiator.gladiator": _parry(7171),
    _M + "knight.knight": _parry(10280),
    _M + "marilith.marilith": _parry(11165),
    _M + "noble.noble": _parry(12409),
    _M + "warriors.veteran_warrior": _parry(17976),
    _M + "pirates.pirate_captain": HitReaction("Riposte", "melee_hit", 13122),
    _M + "mummies.mummy_lord": HitReaction("Whirlwind of Sand", "hit", 12046),
    _M
    + "goblins.goblin_boss": HitReaction(
        "Redirect Attack", "attack", 7487, sees_attacker=True
    ),
    _M + "rust_monster.rust_monster": HitReaction("Reflexive Antennae", "hit", 14484),
    _M
    + "stone_giant.stone_giant": HitReaction(
        "Deflect Missile", "ranged_physical_hit", 16563
    ),
}
#: Another creature's Reaction protecting the target (:15147).
BYSTANDER: dict[str, HitReaction] = {
    _M + "shield_guardian.shield_guardian": HitReaction("Protection", "hit", 15147),
}
#: Reactive: "can take one Reaction on every turn of combat" (:11143).
EVERY_TURN = frozenset({_M + "marilith.marilith"})


def _unsupported(detail: str) -> AdjudicationRefusal:
    return AdjudicationRefusal(RefusalKind.UNSUPPORTED_CAPABILITY, detail)


def _settled(subject: TurnSubject) -> TurnSubject:
    """*subject* with only the conditions it actually has: those an earlier
    operation of the Turn only might apply (the preflight's projection,
    ``subject.speculative``) neither rule a Reaction out nor hide an
    attacker, as ``split._reacts`` reads them."""
    state = subject.stored.state
    if not subject.speculative or state.conditions is None:
        return subject
    kept = tuple(
        c for c in state.conditions if c.instance_id not in subject.speculative
    )
    settled = state.model_copy(update={"conditions": kept})
    return replace(
        subject, stored=replace(subject.stored, state=settled)  # type: ignore[arg-type]
    )


def _has(subject: TurnSubject, condition: ConditionKind) -> bool:
    subject = _settled(subject)
    if subject.index is None or subject.stored.state.conditions is None:
        return False
    return any(e.condition is condition for e in effective(subject, subject.index))


def _recorded(subject: TurnSubject, table: dict[str, HitReaction]) -> str | None:
    """*subject*'s template when it is a creature holding a *table* entry.
    Reads the recorded template before certifying it (as
    :func:`.prose_holds.shares_damage`), so any subject can be asked."""
    if not isinstance(subject, TurnCreature):
        return None
    recorded = subject.stored.state.template_record_key
    if recorded not in table or template_of(subject) != recorded:
        return None
    return recorded


def _can_react(
    holder: TurnSubject, template: str, coordination: TurnCoordination | None
) -> bool:
    """Whether *holder* can take a Reaction now: alive, no condition keeps it
    from Reactions, and its Reaction unspent; a Reactive holder's only when
    recorded spent in the active turn (an earlier turn's may be renewed)."""
    death = holder.stored.state.death_state
    if death is not None and death.dead:
        return False
    if _spent(coordination, holder):
        from afterworlds.pipeline.rpg.reactions import per_turn_holder

        if template not in EVERY_TURN and not per_turn_holder(holder):
            return False
        from afterworlds.services.dnd5e_state.coordination import (
            reaction_spent_this_turn,
        )

        assert coordination is not None  # noqa: S101 - spent in it
        # Only creatures hold EVERY_TURN templates (_recorded).
        ref = SubjectReference(kind="creature", subject_id=holder.subject_id)
        if reaction_spent_this_turn(coordination, ref):
            return False
    return cannot_act(_settled(holder), ActionCost.REACTION) is None


def _triggers(
    reaction: HitReaction, ranged: bool, damage_types: Iterable[DamageType | None]
) -> bool:
    if reaction.trigger == "melee_hit":
        return not ranged
    if reaction.trigger == "ranged_physical_hit":
        # An untyped (chosen) damage type could be one of them.
        return ranged and any(t is None or t in _PHYSICAL for t in damage_types)
    return True


def _spent(coordination: TurnCoordination | None, subject: TurnSubject) -> bool:
    from afterworlds.pipeline.rpg.damage import reaction_gone

    return reaction_gone(coordination, subject)


def refuse(
    target: TurnSubject,
    attacker: TurnSubject,
    *,
    ranged: bool,
    damage_types: Iterable[DamageType | None],
    coordination: TurnCoordination | None,
    subjects: Iterable[TurnSubject],
    in_range: Iterable[SubjectRef] | None,
    actor_id: UUID | None = None,
    sees: bool | None = None,
) -> Answering | None:
    """Refuse, before any die, an attack roll by *attacker* on *target* that
    a creature's untyped Reaction can answer (:data:`OWN`, :data:`BYSTANDER`).
    *ranged*: a ranged attack roll (a thrown weapon's included);
    *damage_types*: what its hit deals (``None``: chosen at use); *subjects*:
    every subject read for the Turn; *in_range*: the GameMaster's
    ``auras_in_range``; *actor_id*: the acting character, whose familiar's
    choice would be theirs; *sees*: the attack's own answer whether the
    target sees the attacker (:func:`.vision.target_sees`), which a trigger
    naming "a creature [it] can see" reads where given (else the recorded
    Blinded or Invisible rules it out). A guardian named in *in_range* (Bound's 60 feet)
    is held even where a map places it beyond Protection's 5 feet: only a
    typed reach may lift a hold (the map only refuses a contradiction,
    :mod:`.aura_reach`). The target's
    own Reaction is named; a bystander's is not (the holder may be a
    creature the player has not met). Returns the target's Parry where it
    executes (:func:`parried` asks it after the die), else ``None``."""
    types = tuple(damage_types)
    plan = None
    template = _recorded(target, OWN)
    if template is not None:
        reaction = OWN[template]
        able = _can_react(target, template, coordination)
        if able and reaction.sees_attacker and sees is not None:
            able = sees
        elif able and reaction.sees_attacker:
            able = not (
                _has(target, ConditionKind.BLINDED)
                or _has(attacker, ConditionKind.INVISIBLE)
            )
        if able and reaction.trigger == "ranged_physical_hit":
            from afterworlds.pipeline.rpg import creature_effects

            assert isinstance(target, TurnCreature)  # noqa: S101 - _recorded
            recorded = target.stored.state.usage_counters is not None
            able = not (
                recorded and creature_effects.remaining(target, reaction.entry) == 0
            )
        if able and _triggers(reaction, ranged, types):
            assert isinstance(target, TurnCreature)  # noqa: S101 - _recorded
            plan = _parry_plan(target, reaction, attacker, actor_id, coordination)
        if able and plan is None and _triggers(reaction, ranged, types):
            raise _unsupported(
                f"the target's {reaction.entry} can answer this attack roll with a "
                "Reaction and is not executable here"
            )
    named = None if in_range is None else {str(r.subject_id) for r in in_range}
    for holder in subjects:
        # The guardian attacking its own wearer is still asked, as Bound is:
        # the trigger names no attacker.
        if holder.subject_id == target.subject_id:
            continue
        guardian = _recorded(holder, BYSTANDER)
        if guardian is None:
            continue
        if not _can_react(holder, guardian, coordination):
            continue
        if named is None:
            raise AdjudicationRefusal(
                RefusalKind.MISSING_STATE,
                "another creature's Reaction may answer this attack roll; state "
                "auras_in_range (an empty list if none covers the target)",
            )
        if str(holder.subject_id) in named:
            raise _unsupported(
                "another creature's Reaction can answer this attack roll and is "
                "not executable here"
            )
    return plan


def _parry_plan(
    holder: TurnCreature,
    reaction: HitReaction,
    attacker: TurnSubject,
    actor_id: UUID | None,
    coordination: TurnCoordination | None,
) -> Answering | None:
    """*holder*'s Parry, to be asked of the GameMaster after the die, where
    its typed response executes; ``None`` keeps the hold. A Reaction recorded
    spent yet able (the Marilith's, an earlier turn's) executes only where
    its typed allowance renews it; a record naming no turn keeps the hold, as
    does a Ready held by a Reactive holder with no typed allowance (whether
    the take keeps it is unknown, 15b-43). Where no question can follow the
    die (:func:`.steps.can_decide`), the hold stands before any die."""
    from afterworlds.pipeline.rpg import reactions, steps

    if reaction.entry != PARRY or not steps.can_decide():
        return None  # not Parry, or no question can follow the die here
    response = reaction_choices.executable(holder, "ac_bonus")
    if response is None or response.entry != PARRY:
        return None
    if response.range_class is not RangeClass.MELEE:
        return None  # the hold's melee reading is the only one built
    if _spent(coordination, holder):
        assert coordination is not None  # noqa: S101 - spent in it
        ref = SubjectReference(kind="creature", subject_id=holder.subject_id)
        if not reactions.renews(coordination, ref, holder):
            return None
    if (
        template_of(holder) in EVERY_TURN
        and not reactions.per_turn_holder(holder)
        and _readied(coordination, holder)
    ):
        # Reactive by name only: whether the take keeps its Ready is unknown
        # (15b-43); a typed allowance keeps it (renew51).
        return None
    # No Parry holder is a familiar form; a direct call names no actor.
    chooser = (
        None if actor_id is None else reaction_choices.controller(holder, actor_id)
    )
    if chooser is not None:
        return None  # a Sojourner's Parry is not asked yet: the hold stands
    return Answering(
        holder=("creature", str(holder.subject_id)),
        rollers=frozenset(
            {
                (
                    "creature" if isinstance(attacker, TurnCreature) else "character",
                    str(attacker.subject_id),
                )
            }
        ),
        chooser=chooser,
        kind="ac_bonus",
    )


def _readied(coordination: TurnCoordination | None, holder: TurnSubject) -> bool:
    encounter = None if coordination is None else coordination.encounter
    return encounter is not None and any(
        str(r.reactor.subject_id) == str(holder.subject_id) for r in encounter.readied
    )


def weapon_hints(holder: TurnCreature) -> list[str]:
    """The holder's printed attack entries, as hints for the weapon test:
    any weapon held qualifies, listed or not, and none is held by this."""
    from afterworlds.ingestion.mechanical.representation import (
        CreatureAttackFact,
        EntrySection,
    )
    from afterworlds.pipeline.rpg.defense import facts_of

    assert holder.index is not None  # noqa: S101 - certified at preflight
    return sorted(
        {
            f.entry
            for f in facts_of(holder.index, template_of(holder))
            if isinstance(f, CreatureAttackFact) and f.section is EntrySection.ACTION
        }
    )


def parried(
    plan: Answering | None,
    holder: TurnSubject,
    dice: DiceService,
    *,
    label: str,
    roller: tuple[str, str],
    faces: tuple[int, ...],
    total: int,
    ac: int,
    natural: bool,
) -> bool:
    """Whether *holder*'s Parry turns this hit into a miss (#231 M1). Called
    once the attack die stands and hits, before any damage die or effect.
    *roller*: the attacker; *total*: the attack's total; *ac*: the AC it
    hit; *natural*: the face's outcome is fixed (a natural 20 hits
    regardless of AC). Nothing is asked where the bonus cannot change the
    result. One typed GameMaster question decides both the choice and the
    weapon test: ``take`` (a miss), a decline or ``inapplicable`` (the hit
    stands, nothing spent)."""
    if plan is None or natural or total < ac:
        return False
    assert isinstance(holder, TurnCreature)  # noqa: S101 - _parry_plan's
    responder = reaction_choices.responder(holder, plan)
    amount = responder.response.amount
    if total >= ac + amount:
        return False  # it hits even against the raised AC
    from afterworlds.pipeline.rpg.rerolls import _source_of
    from afterworlds.pipeline.rpg.steps import INAPPLICABLE

    source = _source_of(dice)
    # Looked up on the type, as dice.decide: SequenceDice.react's contract.
    react = getattr(type(source), "react", None)
    if react is None:
        raise _unsupported(
            "the target's Parry can turn this hit into a miss, and no decision can "
            "be asked here"
        )
    take = reaction_choices.option_id(responder)
    shown = ", ".join(str(f) for f in faces)
    decline = DecisionOption(reaction_choices.DECLINE, "Decline: the attack hits", ())
    # The weapon test rides on this question only where the typed trigger
    # names one ("while holding a weapon"); then inapplicable is an answer.
    tested = bool(responder.response.requires_holding_weapon)
    weapons = weapon_hints(holder) if tested else None
    answers = (
        DecisionOption(take, f"Take {PARRY}: the attack misses", ()),
        decline,
        *(
            (DecisionOption(INAPPLICABLE, "Holds no weapon: the attack hits", ()),)
            if tested
            else ()
        ),
    )
    # Never asked: a Sojourner-chosen Parry keeps its hold (_parry_plan).
    player = DecisionRequest(
        decider=plan.chooser or ("gamemaster", ""),
        prompt=f"{label}: the d20 shows {shown}. {responder.name} can use {PARRY}.",
        options=(DecisionOption(take, f"Use {PARRY}", ()), decline),
        source_refs=(responder.response.source_ref,),
    )
    described = DecisionRequest(
        decider=("gamemaster", ""),
        prompt=(
            f"{label} by {roller[0]} {roller[1]}: d20 {shown}, total {total}, hits "
            f"AC {ac}. {responder.name} ({plan.holder[0]} {plan.holder[1]}) can "
            f"take its Reaction, {PARRY}"
            f"{', if it is holding a weapon,' if tested else ''} to add {amount} "
            f"to its AC against this attack (AC {ac + amount}), so it misses."
        ),
        options=answers,
        source_refs=(responder.response.source_ref,),
        question={
            "holder": {"kind": plan.holder[0], "id": plan.holder[1]},
            "reaction": PARRY,
            "response": "ac_bonus",
            "amount": amount,
            "roll": {
                "label": label,
                "roller": {"kind": roller[0], "id": roller[1]},
                "kind": "attack",
                "d20": list(faces),
                "total": total,
                "against": ac,
                "against_if_taken": ac + amount,
            },
            "weapons": weapons,
            "held": None,  # no in-hand record for a stat-block creature
        },
    )
    # react checks the answer is one offered and records it (inapplicable as
    # itself); True only for a take, whose effect (the miss) is the caller's.
    return bool(react(source, responder, gamemaster=described, player=player))
