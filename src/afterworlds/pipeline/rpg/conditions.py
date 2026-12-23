"""The conditions a subject has, recorded or implied — CRD Issue 15c.

A recorded condition can give its subject others: Unconscious *"has the
Incapacitated and Prone conditions"*; Paralyzed, Petrified and Stunned
Incapacitated. Those are typed ``condition_effect`` facts (``applies``) on
structured components with no circumstance, and their rules bind while the
recorded condition lasts. :func:`effective` returns each condition once,
recorded first, with where it came from.
"""

from __future__ import annotations

from dataclasses import dataclass

from afterworlds.ingestion.mechanical.models import ComponentHandling
from afterworlds.ingestion.mechanical.representation import (
    ActionCost,
    ActionRestrictionFact,
    ConditionEffectFact,
    ConditionEffectKind,
    ConditionKind,
)
from afterworlds.models.dnd5e_state import ConditionInstance
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.turn import TurnSubject

__all__ = [
    "EXHAUSTION_D20",
    "Effective",
    "cannot_act",
    "d20_reduction",
    "effective",
    "established",
]


@dataclass(frozen=True)
class Effective:
    condition: ConditionKind
    #: The recorded instance, or ``None`` for an implied condition.
    instance: ConditionInstance | None
    #: ``recorded`` or the ``record/component`` that implies it.
    origin: str


#: Conditions an executed aura or Mindless Rage can give Immunity to.
_AURA_IMMUNE = frozenset({ConditionKind.CHARMED, ConditionKind.FRIGHTENED})


def effective(
    subject: TurnSubject, index: AuthorityIndex, *, raw: bool = False
) -> tuple[Effective, ...]:
    """Every condition *subject* has, or a typed refusal when it records
    none. A Charmed or Frightened an executed Immunity covers now has no
    effect (``rules-glossary.md``:909, :func:`.auras.immune`): it stays
    recorded and is left out here. *raw*: without that (what an aura's own
    Incapacitated reading needs)."""
    found = _effective(subject, index)
    if raw or not any(e.condition in _AURA_IMMUNE for e in found):
        return found
    from afterworlds.pipeline.rpg.auras import immune

    return tuple(
        e
        for e in found
        if e.condition not in _AURA_IMMUNE or not immune(subject, e.condition)
    )


def _effective(subject: TurnSubject, index: AuthorityIndex) -> tuple[Effective, ...]:
    recorded = subject.stored.state.conditions
    if recorded is None:
        raise AdjudicationRefusal(
            RefusalKind.MISSING_STATE, "the subject records no conditions"
        )
    out = [Effective(c.condition, c, "recorded") for c in recorded]
    seen = {c.condition for c in recorded}
    queue = list(seen)
    while queue:
        kind = queue.pop(0)
        record = index.record(f"glossary.{kind.value}")
        if record is None:
            raise AdjudicationRefusal(
                RefusalKind.MISSING_AUTHORITY,
                f"condition {kind.value} has no governing record",
            )
        for component in record.components:
            if (
                component.handling is not ComponentHandling.STRUCTURED
                or component.applies_when is not None
            ):
                continue
            for ef in component.facts:
                fact = ef.fact
                if (
                    isinstance(fact, ConditionEffectFact)
                    and fact.effect is ConditionEffectKind.APPLIES
                    and ef.qualifier is None
                    and fact.condition not in seen
                ):
                    seen.add(fact.condition)
                    queue.append(fact.condition)
                    out.append(
                        Effective(
                            fact.condition,
                            None,
                            f"{record.semantic_key}/{component.semantic_key}",
                        )
                    )
    return tuple(out)


def established(subject: TurnSubject) -> tuple[Effective, ...]:
    """The conditions *subject* actually has: :func:`effective` without the
    instances the preflight projected (``subject.speculative``, carried with
    the subject, never read from an id's text) or what they would imply. A
    rule that needs a condition as a positive prerequisite reads this, so a
    condition an earlier operation might apply never establishes it."""
    from dataclasses import replace

    assert subject.index is not None
    state = subject.stored.state
    recorded = state.conditions
    if recorded is not None and subject.speculative:
        kept = tuple(c for c in recorded if c.instance_id not in subject.speculative)
        new = state.model_copy(update={"conditions": kept})
        stored = replace(subject.stored, state=new)  # type: ignore[arg-type]
        subject = replace(subject, stored=stored)  # type: ignore[arg-type]
    assert subject.index is not None
    return effective(subject, subject.index)


#: Exhaustion's D20 Test reduction (``rules-glossary.md``:780).
EXHAUSTION_D20 = "glossary.exhaustion/d20_tests_affected"


def d20_reduction(found: tuple[Effective, ...], index: AuthorityIndex) -> int:
    """What Exhaustion takes off a D20 Test's roll among *found* (``0``
    unexhausted, else negative): its typed ``scaling`` of ``d20_test`` times
    the subject's Exhaustion level, every instance's level counted (the
    condition is cumulative, ``rules-glossary.md``:778). Added to the total;
    the die's natural face is unchanged. Refuses an untyped reduction or a
    level of 6, at which the source says the subject dies."""
    from afterworlds.ingestion.mechanical.representation import (
        ScalingBasis,
        ScalingDirection,
        ScalingEffect,
        ScalingFact,
    )

    levels = [
        e.instance.level
        for e in found
        if e.condition is ConditionKind.EXHAUSTION and e.instance is not None
    ]
    if not levels:
        return 0
    level = sum(lv or 0 for lv in levels)
    if level >= 6:
        raise AdjudicationRefusal(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"Exhaustion level {level}: death by Exhaustion is not executable here",
        )
    component = index.component(*EXHAUSTION_D20.split("/"))
    facts = [
        ef
        for ef in (component.facts if component is not None else ())
        if isinstance(ef.fact, ScalingFact) and ef.fact.effect is ScalingEffect.D20_TEST
    ]
    fact = facts[0].fact if len(facts) == 1 else None
    if (
        component is None
        or component.applies_when is not None
        or not isinstance(fact, ScalingFact)
        or facts[0].qualifier is not None
        or fact.basis is not ScalingBasis.CONDITION_LEVEL
        or fact.direction is not ScalingDirection.DECREASE
        or fact.amount is None
    ):
        raise AdjudicationRefusal(
            RefusalKind.MISSING_AUTHORITY,
            f"{EXHAUSTION_D20} states no typed per-level D20 Test reduction",
        )
    return -fact.amount * max(0, level - fact.threshold)


def cannot_act(
    subject: TurnSubject, cost: ActionCost = ActionCost.ACTION
) -> str | None:
    """The condition component that keeps *subject* from taking actions (or
    the action-economy slot *cost* names)."""
    assert subject.index is not None
    for eff in effective(subject, subject.index):
        record = subject.index.record(f"glossary.{eff.condition.value}")
        if record is None:
            continue
        for component in record.components:
            if (
                component.handling is ComponentHandling.STRUCTURED
                and component.applies_when is None
                and any(
                    isinstance(f.fact, ActionRestrictionFact) and f.fact.cost is cost
                    for f in component.facts
                )
            ):
                return f"{record.semantic_key}/{component.semantic_key}"
    return None
