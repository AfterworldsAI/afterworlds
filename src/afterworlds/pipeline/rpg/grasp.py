"""One Grapple per Hand for a creature grappler (#231 M2).

rules-glossary.md:840: *"Whatever part a grappler uses, it can grapple only
one creature at a time with that part, and the grappler can't use that part
to target another creature unless it ends the grapple."* A stat block prints
the part (*"from one of two claws"*, *"from both talons"*, *"from all eight
tentacles"*); where it doesn't, the GameMaster states how many parts the
entry grapples with. No count is assumed: neither two hands nor one maw.

The GameMaster names which part an attack uses (``grasp_part``); the part is
recorded on the Grappled instance it applies, and checked before any die.
"""

from __future__ import annotations

from collections.abc import Iterable

from afterworlds.ingestion.mechanical.representation import (
    AppendageUse,
    ClauseGrappleFact,
    ConditionKind,
    CreatureAttackFact,
)
from afterworlds.models.dnd5e_state import GraspingPart
from afterworlds.models.rpg import CreatureAttackSelection
from afterworlds.pipeline.rpg import creature_clauses
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.mastery import reference
from afterworlds.services.dnd5e_state.turn import TurnCreature, TurnSubject

RULE = "rules-glossary.md:840 One Grapple per Hand"


def _refuse(kind: RefusalKind, detail: str) -> AdjudicationRefusal:
    return AdjudicationRefusal(kind, detail)


def grapples(attacker: TurnCreature, fact: CreatureAttackFact) -> bool:
    """Whether *fact* grapples on a hit: its rider, or a typed grapple clause."""
    rider = fact.hit_effect
    if (
        rider is not None
        and rider.condition is not None
        and rider.condition.condition is ConditionKind.GRAPPLED
    ):
        return True
    return bool(_clauses(attacker, fact.entry))


def _clauses(attacker: TurnCreature, entry: str) -> list[ClauseGrappleFact]:
    return [
        f
        for f in creature_clauses.clauses(attacker, entry)
        if isinstance(f, ClauseGrappleFact)
    ]


def parts(attacker: TurnCreature, sel: CreatureAttackSelection) -> int:
    """How many creatures *sel*'s entry can hold at once, one per part: the
    printed count (*one of N*: N; *both*, *all*: one), else the GameMaster's."""
    printed = {f.appendages for f in _clauses(attacker, sel.entry) if f.appendages}
    if len(printed) > 1:
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY,
            f"{sel.entry} prints its grasping parts twice, differently",
        )
    if printed:
        (shape,) = printed
        count = shape.of if shape.use is AppendageUse.ONE else 1
        if count is not None:
            if sel.grasp_parts is not None and sel.grasp_parts != count:
                raise _refuse(
                    RefusalKind.INVALID_SELECTION,
                    f"{sel.entry}'s stat block prints {count} grasping part(s) "
                    "for its grapple; don't state another count",
                )
            return count
    if sel.grasp_parts is None:
        raise _refuse(
            RefusalKind.MISSING_STATE,
            f"how many parts {sel.entry} grapples with isn't printed: the "
            "GameMaster states it (grasp_parts) and which one this attack uses "
            "(grasp_part)",
        )
    return sel.grasp_parts


def check(
    attacker: TurnCreature,
    target: TurnSubject,
    fact: CreatureAttackFact,
    sel: CreatureAttackSelection,
    subjects: Iterable[TurnSubject],
) -> GraspingPart | None:
    """The part *sel* grapples with, or a refusal before any die: a part
    holds one creature, and can't target another until that grapple ends
    (:840). ``None`` for an entry that doesn't grapple."""
    if not grapples(attacker, fact):
        if sel.grasp_part is not None or sel.grasp_parts is not None:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"{sel.entry} doesn't grapple: it names no grasping part",
            )
        # shortcut: which part a non-grappling entry uses isn't typed, so a
        # Bite while the Claws hold isn't checked; upgrade with a typed part.
        return None
    count = parts(attacker, sel)
    part = sel.grasp_part if sel.grasp_part is not None else (1 if count == 1 else None)
    if part is None:
        raise _refuse(
            RefusalKind.MISSING_STATE,
            f"which of {sel.entry}'s {count} grasping parts this attack uses "
            "isn't stated (grasp_part)",
        )
    if part > count:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{sel.entry} grapples with {count} part(s); part {part} isn't one",
        )
    me, aimed = reference(attacker), reference(target)
    for held in subjects:
        whom = reference(held)
        for c in held.stored.state.conditions or ():
            if c.condition is not ConditionKind.GRAPPLED or c.referent != me:
                continue
            was = c.grasping_part
            if was is not None and was.entry == sel.entry and was.of != count:
                raise _refuse(
                    RefusalKind.INVALID_SELECTION,
                    f"{sel.entry} was stated to grapple with {was.of} part(s) "
                    f"while a grapple it holds stands, not {count}",
                )
            if whom == aimed:
                continue  # attacking the creature it holds is allowed
            if was is None:
                raise _refuse(
                    RefusalKind.MISSING_STATE,
                    f"which part holds the creature the attacker grapples isn't "
                    f"recorded, so {RULE} can't be checked",
                )
            if (was.entry, was.part) == (sel.entry, part):
                raise _refuse(
                    RefusalKind.INVALID_SELECTION,
                    f"{sel.entry} part {part} already grapples another creature; "
                    f"under {RULE} it can't target another until that grapple "
                    "ends",
                )
    # shortcut: two grappling attacks in one Turn are each checked against the
    # Turn's starting state, not each other; upgrade with a Turn-level check.
    return GraspingPart(entry=sel.entry, part=part, of=count)
