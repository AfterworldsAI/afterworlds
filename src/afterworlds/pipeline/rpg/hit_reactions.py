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
  goblin can see", before the roll; ruled out when the goblin is Blinded or
  the attacker Invisible (the Goblin Boss has Darkvision only). The ally it
  needs is not recorded, so it is never ruled out on that ground.
* **Deflect Missile (Recharge 5–6)**: a ranged attack roll's hit dealing
  Bludgeoning, Piercing or Slashing damage; ruled out once its typed
  Recharge is spent.
* **Protection** (the Shield Guardian, a bystander): an attack roll hits
  "the wearer of the guardian's amulet while the wearer is within 5 feet of
  the guardian". No state records the wearer; the GameMaster's
  ``auras_in_range`` naming the guardian (Bound: within 60 feet of the
  wearer, ``prose_holds.SHARED_DAMAGE``) is the only evidence, and 5 feet is
  inside it, so an unnamed guardian cannot protect this target.

Any holder is ruled out when dead, kept from Reactions by a condition, or its
Reaction is spent in the Turn's encounter, except the **Marilith**, whose
Reactive gives it "one Reaction on every turn of combat" (:11143): it is
ruled out only by a Reaction recorded taken in the active turn
(``ReactionSpent.taken_in_turn``); one from an earlier turn, or a record
naming no turn, may be renewed, so its Parry stays held.

Protective Magic (the Lich, Mage and Archmage) is the same shape and stays
:func:`.prose_holds.refuse_hit_reaction`'s, called by ``damage.preflight``.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, replace
from typing import Literal

from afterworlds.ingestion.mechanical.representation import (
    ActionCost,
    ConditionKind,
    DamageType,
)
from afterworlds.models.dnd5e_state import SubjectReference, TurnCoordination
from afterworlds.models.rpg import SubjectRef
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.conditions import cannot_act, effective
from afterworlds.pipeline.rpg.defense import template as template_of
from afterworlds.services.dnd5e_state.turn import TurnCreature, TurnSubject

__all__ = ["BYSTANDER", "EVERY_TURN", "OWN", "HitReaction", "refuse"]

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


def _parry(line: int) -> HitReaction:
    return HitReaction("Parry", "melee_hit", line)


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
        if template not in EVERY_TURN:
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
) -> None:
    """Refuse, before any die, an attack roll by *attacker* on *target* that
    a creature's untyped Reaction can answer (:data:`OWN`, :data:`BYSTANDER`).
    *ranged*: a ranged attack roll (a thrown weapon's included);
    *damage_types*: what its hit deals (``None``: chosen at use); *subjects*:
    every subject read for the Turn; *in_range*: the GameMaster's
    ``auras_in_range``. The target's own Reaction is named; a bystander's is
    not (the holder may be a creature the player has not met)."""
    types = tuple(damage_types)
    template = _recorded(target, OWN)
    if template is not None:
        reaction = OWN[template]
        able = _can_react(target, template, coordination)
        if able and reaction.sees_attacker:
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
