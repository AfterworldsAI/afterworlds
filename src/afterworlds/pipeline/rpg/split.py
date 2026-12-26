"""Split (Black Pudding, Ochre Jelly) — CRD Issue 15d, #231 M1 protection.

*"Trigger: While the pudding is Large or Medium and has 10+ Hit Points, it
becomes Bloodied or is subjected to Lightning or Slashing damage. Response:
The pudding splits into two new Black Puddings. Each new pudding is one size
smaller than the original pudding and acts on its Initiative. The original
pudding's Hit Points are divided evenly between the new puddings (round
down)."* (``monsters-A-Z.md``:1936; the jelly's, :12494, reads the same.)

Not executed. The bound release (C26) types only the new creatures' turn
placement (``inherits_creator_count``, Owner Decision 2026-12-05: the
original's existing Initiative count, which :mod:`.created_turns` keeps
refusing until a split is created); the trigger, its thresholds and the
division are prose, and no proposal field carries the GameMaster's choice to
take the Reaction. So damage the Reaction could answer refuses before any
die (:func:`before_damage`), and damage it cannot answer plays as before:

* held only while the holder is alive, its size may be Large or Medium, it
  has 10+ Hit Points as the damage finds it, and its Reaction is available
  (not spent, no established condition forbids Reactions);
* then any Lightning or Slashing damage holds, whatever its amount (both
  are Immunities: "subjected to" holds at 0 taken);
* other damage holds only where it could make the holder Bloodied: not
  Bloodied now, and this type's bound after its response (plus what a
  Turn's earlier operations can already have dealt, :func:`judging`) could
  bring it to half its maximum or below. An unknown bound holds.

*"While ... has 10+ Hit Points, it becomes Bloodied"* is read on the Hit
Points the damage finds (stored, at 10 or more), not those it leaves. A
Reaction follows its trigger, so a hit leaving fewer than 10 (or 0, where it
dies) arguably does not split; but the bound is only a maximum, and an
ooze above half its maximum is above 10 for any printed one, so a hit that
can Bloody it can almost always leave 10+. Holding on the stored Hit Points
is the superset of both readings: the conservative M1 trigger, never an
answer to which reading governs. Lightning and Slashing are Immunities, so
those hits leave the Hit Points they found and the readings agree.

**Backstop** (:func:`after_damage`, #231 M1). The preflight judges a bound;
each creature-damage route (a weapon hit and its Graze, a creature attack, a
save effect) also checks the damage it actually rolled against the same
trigger, on the holder as the hit found it, before anything is written. A
damage addend the bound misses therefore refuses instead of Bloodying the
ooze silently. Execution stays out of reach on C27: the trigger, thresholds,
division and size step are prose, and nothing carries the GameMaster's
choice. The copies' Initiative is typed (each acts on the original's count,
Owner Decision 2026-12-05), but :mod:`.created_turns` keeps it refused.

The 10 Hit Points and the two damage types are the reviewed prose
(:data:`TERMS`), pinned to the source by the tests. The refusal names the
Reaction only, never the Hit Points, the bound or which clause held.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, replace

from afterworlds.ingestion.mechanical.representation import (
    ActionCost,
    CreatedCreatureTurn,
    CreatedCreatureTurnFact,
    CreatureSize,
    CreatureSizeFact,
    DamageType,
)
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.conditions import cannot_act
from afterworlds.pipeline.rpg.defense import facts_of
from afterworlds.pipeline.rpg.defense import template as template_of
from afterworlds.services.dnd5e_state.turn import TurnCreature, TurnSubject

__all__ = ["TERMS", "Terms", "after_damage", "before_damage", "holds", "judging"]

ENTRY = "Split"


@dataclass(frozen=True)
class Terms:
    """A holder's reviewed prose trigger."""

    sizes: frozenset[CreatureSize]
    minimum_hit_points: int
    damage_types: frozenset[DamageType]


_OOZE = Terms(
    sizes=frozenset({CreatureSize.LARGE, CreatureSize.MEDIUM}),
    minimum_hit_points=10,
    damage_types=frozenset({DamageType.LIGHTNING, DamageType.SLASHING}),
)
#: The reviewed holders' prose terms, by template (source lines in the tests).
TERMS: dict[str, Terms] = {
    "monsters.black_pudding.black_pudding": _OOZE,  # monsters-A-Z.md:1936
    "monsters.ochre_jelly.ochre_jelly": _OOZE,  # :12494
}

#: A Turn's earlier operations' summed bounds on each holder, by subject id
#: (``None``: one was unknown), and the bound each preflight judged.
_EARLIER: ContextVar[Mapping[str, int | None] | None] = ContextVar(
    "split_earlier", default=None
)
_JUDGED: ContextVar[dict[str, int | None] | None] = ContextVar(
    "split_judged", default=None
)


def holds(target: TurnSubject) -> bool:
    """Whether *target*'s bound template types Split's placement: a creature
    whose Reaction creates copies acting on its Initiative count."""
    if not isinstance(target, TurnCreature) or target.index is None:
        return False
    record = target.index.record(target.stored.state.template_record_key)
    return any(
        isinstance(f.fact, CreatedCreatureTurnFact)
        and f.fact.turn is CreatedCreatureTurn.INHERITS_CREATOR_COUNT
        for c in (record.components if record is not None else ())
        for f in c.facts
    )


def _refuse(detail: str) -> AdjudicationRefusal:
    return AdjudicationRefusal(RefusalKind.UNSUPPORTED_CAPABILITY, detail)


def _reacts(target: TurnCreature, reaction_spent: bool) -> bool:
    """Whether its Reaction is available: not spent, and no condition it
    actually has (not one an earlier operation only might apply) forbids it."""
    if reaction_spent:
        return False
    state = target.stored.state
    if target.speculative and state.conditions is not None:
        kept = tuple(
            c for c in state.conditions if c.instance_id not in target.speculative
        )
        stored = replace(
            target.stored, state=state.model_copy(update={"conditions": kept})
        )
        target = replace(target, stored=stored)
    return cannot_act(target, ActionCost.REACTION) is None


_HELD = (
    f"the target's {ENTRY} can answer this damage with a Reaction and is not "
    "executable here"
)


def _armed(target: TurnCreature, reaction_spent: bool) -> Terms | None:
    """*target*'s reviewed terms where its Split could answer damage as the
    damage finds it (alive, 10+ Hit Points, a size it may split from, its
    Reaction available), else ``None``. An unreviewed holder refuses."""
    template = template_of(target)
    terms = TERMS.get(template)
    if terms is None:
        raise _refuse(
            f"the target's {ENTRY} can answer this damage with a Reaction and its "
            "trigger is not reviewed here"
        )
    state = target.stored.state
    hp, death = state.hit_points, state.death_state
    assert hp is not None  # noqa: S101 - the damage preflight checked
    if (death is not None and death.dead) or hp.current < terms.minimum_hit_points:
        return None
    sizes = {
        s
        for f in facts_of(target.index, template)  # type: ignore[arg-type]
        if isinstance(f, CreatureSizeFact)
        for s in f.sizes
    }
    if sizes and not sizes & terms.sizes:
        return None
    return terms if _reacts(target, reaction_spent) else None


def before_damage(
    target: TurnSubject,
    damage_type: DamageType,
    bound: int | None,
    reaction_spent: bool,
) -> None:
    """Before any die of *damage_type* damage to *target*: refuse where its
    Split could answer. *bound*: the most this damage can deal it after this
    type's response (``None``: unknown)."""
    if not holds(target):
        return
    assert isinstance(target, TurnCreature)  # noqa: S101 - holds checked
    key = str(target.subject_id)
    judged = _JUDGED.get()
    if judged is not None:
        before = judged.get(key, 0)
        judged[key] = None if before is None or bound is None else max(before, bound)
    terms = _armed(target, reaction_spent)
    if terms is None:
        return
    if damage_type not in terms.damage_types and not _may_bloody(target, bound):
        return
    raise _refuse(_HELD)


def after_damage(
    target: TurnSubject,
    damage_types: Iterable[DamageType],
    taken: int,
    reaction_spent: bool,
) -> None:
    """The resolution backstop (#231 M1): once one hit's damage is known, and
    before anything is written, refuse where it meets Split's trigger on
    *target* as the hit found it. *damage_types*: the hit's types; *taken*:
    its damage after the target's responses (``DamageTaken.taken``);
    *reaction_spent*: read as :func:`before_damage` reads it. Silent wherever
    :func:`before_damage` was rightly silent (not armed, or the damage does
    not Bloody it); it fires only where the preflight's bound was beaten or
    its state changed within the run (a Reaction a turn start renewed)."""
    if not holds(target):
        return
    assert isinstance(target, TurnCreature)  # noqa: S101 - holds checked
    terms = _armed(target, reaction_spent)
    if terms is None:
        return
    if set(damage_types) & terms.damage_types or _bloodies(target, taken):
        raise _refuse(_HELD)


def _bloodies(target: TurnCreature, amount: int) -> bool:
    """Whether *amount* damage, Temporary Hit Points first, leaves *target*
    at half its maximum or below from above it."""
    from afterworlds.pipeline.rpg.damage import bloodied

    if bloodied(target):
        return False  # it cannot become what it is
    hp = target.stored.state.hit_points
    assert hp is not None  # noqa: S101
    left = hp.current - max(0, amount - (hp.temporary or 0))
    return 2 * left <= hp.maximum - (hp.maximum_reduction or 0)


def _may_bloody(target: TurnCreature, bound: int | None) -> bool:
    earlier = (_EARLIER.get() or {}).get(str(target.subject_id), 0)
    if bound is None or earlier is None:
        from afterworlds.pipeline.rpg.damage import bloodied

        return not bloodied(target)
    return _bloodies(target, earlier + bound)


@contextmanager
def judging(earlier: Mapping[str, int | None]) -> Iterator[dict[str, int | None]]:
    """Judge the preflights run inside on the *earlier* operations' summed
    bounds, and collect the bound each judged, by subject id: a Turn adds
    them up (``None`` stays unknown) for its later operations."""
    found: dict[str, int | None] = {}
    tokens = (_EARLIER.set(earlier), _JUDGED.set(found))
    try:
        yield found
    finally:
        _JUDGED.reset(tokens[1])
        _EARLIER.reset(tokens[0])
