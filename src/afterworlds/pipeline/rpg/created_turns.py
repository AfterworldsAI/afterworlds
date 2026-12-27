"""Where a created creature takes its turn — CRD Issue 15d, #231 M1.

A creature an effect brought into play takes the turn that effect prints
(C11's ``CreatedCreatureTurnFact`` on the creating component), not an
ordinary Initiative roll: specific beats general. Four stat blocks print no
Initiative entry at all, each the creature of the spell that nests it, and
their spells place them:

* *Animate Objects*, *Giant Insect*, *Summon Dragon* (``spells.md``:406,
  :2750, :5275): it "shares your Initiative count" and "takes its turn
  immediately after yours";
* *Find Steed* (``spells.md``:2315): it "shares your Initiative count", and
  "functions as a controlled mount while you ride it"; "If you have the
  Incapacitated condition, the steed takes its turn immediately after yours
  and acts independently", which governs over riding (C11).

Executed here is the placement of a creature whose creation is established:
its recorded origin is the spell or magic item that prints it (its stat block
nested under that record, as :mod:`.creature_types` reads Find Steed's), the
record types one placement on the recorded component, and its creator is
recorded and not dismissed; where its origin records the creator's active
effect that sustains it, the creator as read still has it. Its count is its
creator's total, never a die. Every other recorded placement refuses as
before (a trait, Simulacrum's turn, a split ooze's count, an item's creature
whose stat block is not the item's own), and so does an origin naming a
component that does not carry its effect's placement.

A magic item's own creature (on C27 only the Figurine of Wondrous Power's
Giant Fly, ``magic-items.md``:2094) "takes its turn immediately after you on
your Initiative count". The Ebony Fly "can be ridden as a mount" (:2100), and
nothing typed says how a ridden one takes its turn (a controlled mount has
none of its own, ``playing-the-game.md``:1112), so every such item creature
takes its placement only on the GameMaster's riding fact that nobody rides
it, as it enters and as each of its turns begins; ridden, or not stated, it
is refused. The item record is certified per read (no override executes),
and the stat block's dependency on it is pinned
(:data:`.capability.ITEM_CREATURES`): with its recorded origin the item and
the item disabled or touched, the creature is refused, never rolled. A fly
with no or another origin is not its item's creation and rolls as before.

*Find Steed* (Owner Decision 2026-12-05 D2 a): while its creator has the
Incapacitated condition, the steed takes its turn immediately after its
creator's, ridden or not. Otherwise its turn turns on whether anyone rides
it, the GameMaster's contextual fact (``SteedRiding``) from the story:
unridden, it shares its creator's count, a tie the tie order settles
(``playing-the-game.md``:897); ridden, it is a controlled mount that moves on
its rider's turn (``playing-the-game.md``:1112), which is not executed, so it
is refused. A missing or conflicting fact is refused too. The same holds as
each of its turns begins (:func:`own_turn`): a steed mounted, or whose
creator recovered, since it entered is not given a turn silently.

Not executed, and reported rather than inferred: reordering a steed already
in the order when its creator gains or loses the Incapacitated condition;
controlled mount movement; and the creation itself (casting the spell),
which nothing here performs.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from afterworlds.ingestion.mechanical.representation import (
    ConditionKind,
    CreatedCreatureTurn,
    CreatedCreatureTurnFact,
    RecordKind,
)
from afterworlds.models.rpg import SteedRiding, SubjectRef
from afterworlds.pipeline.rpg import conditions
from afterworlds.pipeline.rpg.capability import (
    ITEM_CREATURES,
    AdjudicationRefusal,
    RefusalKind,
    certify_template,
)
from afterworlds.pipeline.rpg.defense import template as template_of
from afterworlds.services.dnd5e_state.authority import component_schema_id
from afterworlds.services.dnd5e_state.turn import TurnCreature, TurnSubject

__all__ = [
    "Placement",
    "follows",
    "own_turn",
    "placement",
    "ridable",
    "riding",
    "sustained",
]

#: The placements executed: the count is the creator's, after it or tied.
_EXECUTED = frozenset(
    {CreatedCreatureTurn.AFTER_CREATOR, CreatedCreatureTurn.SHARES_CREATOR_COUNT}
)


@dataclass(frozen=True)
class Placement:
    """A created creature's printed turn placement, and who created it."""

    source: str
    fact: CreatedCreatureTurnFact
    creator: UUID
    #: The creating component's content identity, by ``record/component``:
    #: the authority the placement was read from, kept with the entry.
    authority: dict[str, str]
    #: The creator's active effect its origin records as sustaining it.
    sustained_by: str | None = None
    #: A magic item's own creature: placed only when stated unridden.
    item: bool = False


def _item_creature(creature: TurnSubject) -> bool:
    """Whether *creature*'s recorded origin is the magic item whose own
    nested stat block it is (:data:`.capability.ITEM_CREATURES`, the Giant
    Fly), read from the pin so an override cannot unmark it."""
    summon = getattr(creature.stored.state, "summon", None)
    if not isinstance(creature, TurnCreature) or summon is None:
        return False
    item = ITEM_CREATURES.get(template_of(creature))
    return item is not None and item[0] == summon.source.record_key


def placement(creature: TurnCreature) -> Placement | None:
    """The printed placement *creature* takes instead of rolling, or ``None``
    when nothing recorded places it (it rolls, or refuses, as any creature).
    Refuses (typed) a placement that is not executed here, or a creation
    that is not established."""
    summon = creature.stored.state.summon
    index = creature.index
    if summon is None or index is None:
        return None
    who = f"creature {creature.subject_id}"
    template = template_of(creature)
    source = summon.source
    pinned = ITEM_CREATURES.get(template) if _item_creature(creature) else None
    if pinned is not None:
        # Made by its item: the item record (in no governing set) is
        # certified per read, by the pin rather than by the record, so a
        # disabled item (absent) or a touched one refuses; never a roll.
        certify_template(index, pinned[0])
    record = index.record(source.record_key)
    anywhere = [
        (c, f.fact)
        for c in (record.components if record is not None else ())
        for f in c.facts
        if isinstance(f.fact, CreatedCreatureTurnFact)
    ]
    printed = [
        (c, f) for c, f in anywhere if source.component_key in (None, c.semantic_key)
    ]
    if anywhere and not printed:
        # An origin naming another component of an effect that places its
        # creature never falls back to an ordinary roll.
        raise AdjudicationRefusal(
            RefusalKind.INVALID_SELECTION,
            f"{who}'s recorded origin {source.record_key}/{source.component_key} "
            "states no turn placement, and its effect places its creatures' "
            f"turns on {anywhere[0][0].semantic_key}",
        )
    if all(f.turn is CreatedCreatureTurn.OWN_ROLL for _, f in printed):
        # "It rolls its own Initiative" (Find Familiar), or no placement.
        return None
    if len(printed) != 1:
        raise AdjudicationRefusal(
            RefusalKind.MISSING_AUTHORITY,
            f"{source.record_key} states no single turn placement",
        )
    component, fact = printed[0]
    kind = index.kind(source.record_key)
    item = pinned is not None and fact.turn is CreatedCreatureTurn.AFTER_CREATOR
    if (
        fact.turn not in _EXECUTED
        or not (kind is RecordKind.SPELL or item)
        or not template.startswith(f"{source.record_key}.")
    ):
        raise AdjudicationRefusal(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{who} was created by {source.record_key}, which places its turn "
            f"({fact.turn.value}); that placement is executed only for the "
            "stat block a spell prints for its own creature (or a magic item "
            f"for its own), not for {template}, and it does not roll Initiative "
            "as an ordinary combatant",
        )
    if summon.dismissed_marker is not None:
        raise AdjudicationRefusal(
            RefusalKind.INVALID_SELECTION,
            f"{who} records its dismissal ({summon.dismissed_marker}): it is not "
            "in play to enter a fight",
        )
    if summon.summoner_subject is None:
        raise AdjudicationRefusal(
            RefusalKind.MISSING_STATE,
            f"{who} records no creator: {source.record_key} places its turn by "
            "its creator's",
        )
    return Placement(
        source=source.record_key,
        fact=fact,
        creator=summon.summoner_subject,
        authority={
            f"{source.record_key}/{component.semantic_key}": component_schema_id(
                component
            )
        },
        sustained_by=summon.effect_instance_id,
        item=item,
    )


def sustained(placed: Placement, creator: TurnSubject | None) -> None:
    """Refuses (typed) a creature whose origin records the creator's active
    effect that sustains it, when that effect is not on the creator as read:
    the spell has ended, and its creature with it."""
    if placed.sustained_by is None:
        return
    if creator is None:
        raise AdjudicationRefusal(
            RefusalKind.MISSING_STATE,
            f"{placed.source}'s creature is sustained by effect "
            f"{placed.sustained_by} on creator {placed.creator}, and the creator "
            "was not read",
        )
    effects = getattr(creator.stored.state, "active_effects", None) or ()
    if not any(
        e.instance_id == placed.sustained_by and e.source.record_key == placed.source
        for e in effects
    ):
        raise AdjudicationRefusal(
            RefusalKind.INVALID_SELECTION,
            f"{placed.source}'s creature is sustained by effect "
            f"{placed.sustained_by}, which creator {placed.creator} no longer "
            "has: it is not in play to enter a fight",
        )


def follows(
    placed: Placement, creator: TurnSubject | None, ridden: bool | None = None
) -> bool:
    """Whether *placed* takes its turn immediately after its *creator*'s
    (otherwise it shares the count, ordered by the tie order). Refuses
    (typed) when that turns on a creator not read, or on a condition an
    earlier operation of this Turn might give it; and a steed whose creator
    is capable unless *ridden* (the GameMaster's fact) says nobody rides
    it."""
    fact = placed.fact
    if fact.turn is CreatedCreatureTurn.AFTER_CREATOR:
        if placed.item:
            _unridden(placed, ridden)
        return True
    if not fact.independent_after_incapacitated_creator:
        return False
    if creator is None or creator.index is None:
        raise AdjudicationRefusal(
            RefusalKind.MISSING_STATE,
            f"{placed.source} places its creature by whether creator "
            f"{placed.creator} has the Incapacitated condition, and the creator "
            "was not read",
        )
    now = any(
        e.condition is ConditionKind.INCAPACITATED
        for e in conditions.established(creator)
    )
    could = any(
        e.condition is ConditionKind.INCAPACITATED
        for e in conditions.effective(creator, creator.index)
    )
    if now != could:
        raise AdjudicationRefusal(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"an earlier operation of this Turn may give creator {placed.creator} "
            f"the Incapacitated condition, on which {placed.source} places its "
            "creature's turn",
        )
    if now or not fact.controlled_while_ridden:
        # Incapacitated, the creator's branch governs over riding (C11).
        return now
    if ridden is None:
        raise AdjudicationRefusal(
            RefusalKind.INVALID_SELECTION,
            f"whether anyone rides the {placed.source} creature is not stated, "
            f"and its creator {placed.creator} is not Incapacitated: name it in "
            "riding, ridden or not, as the story has established",
        )
    if ridden:
        # A controlled mount moves on its rider's turn and has no turn of its
        # own (``playing-the-game.md``:1112): never a free one here.
        raise AdjudicationRefusal(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"the {placed.source} creature is ridden: a controlled mount moves "
            "on its rider's turn and takes no turn of its own, and controlled "
            "mount movement is not executed",
        )
    # Unridden: its own turn on its creator's count, the tie the tie order
    # settles (D2 a).
    return False


def _unridden(placed: Placement, ridden: bool | None) -> None:
    """Refuses (typed) a magic item's creature unless *ridden* (the
    GameMaster's fact) says nobody rides it: how a ridden one takes its turn
    is not typed."""
    if ridden is None:
        raise AdjudicationRefusal(
            RefusalKind.INVALID_SELECTION,
            f"whether anyone rides the {placed.source} creature is not stated: "
            "name it in riding, ridden or not, as the story has established",
        )
    if ridden:
        raise AdjudicationRefusal(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"the {placed.source} creature is ridden: how a mount an item makes "
            "takes its turn while ridden is not typed, and mount movement is "
            "not executed",
        )


def ridable(creature: TurnSubject) -> bool:
    """Whether *creature*'s recorded origin makes it a mount whose riding the
    GameMaster states (Find Steed's steed, or a magic item's own creature)."""
    if _item_creature(creature):
        return True
    summon = getattr(creature.stored.state, "summon", None)
    index = creature.index
    if summon is None or index is None:
        return False
    record = index.record(summon.source.record_key)
    return any(
        isinstance(f.fact, CreatedCreatureTurnFact) and f.fact.controlled_while_ridden
        for c in (record.components if record is not None else ())
        for f in c.facts
    )


def riding(ref: SubjectRef, calls: Sequence[SteedRiding]) -> bool | None:
    """Whether the GameMaster's *calls* say *ref* is ridden, or ``None`` when
    they do not name it; refuses (typed) a steed named more than once."""
    named = [
        c.ridden
        for c in calls
        if (c.steed.kind, c.steed.subject_id) == (ref.kind, ref.subject_id)
    ]
    if len(named) > 1:
        raise AdjudicationRefusal(
            RefusalKind.INVALID_SELECTION,
            f"riding names {ref.kind} {ref.subject_id} more than once",
        )
    return named[0] if named else None


def own_turn(
    ref: SubjectRef,
    creature: TurnSubject,
    creators: Sequence[TurnSubject],
    calls: Sequence[SteedRiding],
) -> dict[str, object] | None:
    """As *creature*'s turn begins: for a steed its spell made, whether that
    turn is its own (its creator Incapacitated, or nobody riding it), the
    basis kept with the edge's provenance; refuses (typed) otherwise, so a
    steed mounted or whose creator recovered since it entered is never
    given a turn silently. ``None`` for any other creature, which *calls*
    must not name."""
    if not isinstance(creature, TurnCreature) or not ridable(creature):
        if calls:
            raise AdjudicationRefusal(
                RefusalKind.INVALID_SELECTION,
                f"riding is named for a turn of {ref.kind} {ref.subject_id}, "
                "which is no steed a spell made",
            )
        return None
    for call in calls:
        riding(call.steed, calls)
        if (call.steed.kind, call.steed.subject_id) != (ref.kind, ref.subject_id):
            raise AdjudicationRefusal(
                RefusalKind.INVALID_SELECTION,
                f"riding names {call.steed.kind} {call.steed.subject_id}, not "
                f"the steed whose turn begins ({ref.subject_id})",
            )
    placed = placement(creature)
    assert placed is not None  # a steed's spell places it
    creator = next((s for s in creators if s.subject_id == placed.creator), None)
    ridden = riding(ref, calls)
    after = follows(placed, creator, ridden)
    return {
        "source": placed.source,
        "creator": str(placed.creator),
        # An item's creature follows its creator whatever its condition.
        **(
            {"immediately_after_creator": after}
            if placed.item
            else {"creator_incapacitated": after}
        ),
        "ridden": ridden,
    }
