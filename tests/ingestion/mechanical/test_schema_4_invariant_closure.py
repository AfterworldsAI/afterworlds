"""The schema-4 intrinsic invariant contract, closed and identity-bound — CRD Issue 5d.

Five review rounds found the same shape of defect: a schema-4 value whose fields
were present and individually typed, and whose *intrinsic* rule — a range, a
paired field, a reconciliation with the value that carries it — was never
written. ``Rational(1, 0)`` satisfied a fraction, a negative integer satisfied an
elapsed duration, and a closed choice of rolls was checked without ever being
compared to the fact offering it.

Two things close that class rather than its instances.

**One declaration.** ``invariant_manifest()`` states the intrinsic contract in
serialized terms and is emitted by ``representation_schema_payload()``, so the
schema hash covers it: weakening a rule moves the hash, the destination pin in
``schema_lift`` stops matching, and ``lift_for`` refuses the transition. The
Owner's requirement is that schema identity describe the complete serialized
grammar, and which combinations of fields mean anything is part of a grammar.

**One executable matrix.** Every declared row is exercised here by an object the
shared validator refuses and one it admits. A row nothing demonstrates fails
``test_every_declared_invariant_is_executable``, so the manifest cannot become
decorative prose — which is the only way a declaration like this rots.
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from afterworlds.ingestion.mechanical.models import ComponentHandling
from afterworlds.ingestion.mechanical.representation import (
    AbilityCheckFact,
    AbilityScore,
    ActionAllowanceFact,
    ActionCost,
    ActivationCostEligibilityFact,
    AdvantageFact,
    AdvantageState,
    AllowanceScope,
    Applicability,
    ApplicabilityKind,
    AreaDimension,
    AreaDimensionRequirementFact,
    AreaExtentPattern,
    AreaMovementSuspension,
    AreaOriginFact,
    AreaOriginKind,
    AreaOriginMovementFact,
    AreaOriginPlacement,
    AutomaticOutcome,
    CastingTimeThreshold,
    Comparison,
    ComponentDraft,
    ConditionKind,
    ConditionLevelFact,
    ConditionRemovalRestrictionFact,
    ConsumptionBand,
    CoverDegree,
    CreatureChallengeFact,
    CreatureSize,
    DamageFact,
    DamageInterval,
    DamageModDirection,
    DamageModificationFact,
    DamageType,
    DcKind,
    DerivedQuantityFact,
    DiceExpression,
    DieSize,
    DistanceUnit,
    EffectDurationFact,
    EligibilitySubject,
    GrantedActivity,
    LevelDirection,
    MeasureUnit,
    MovementAllowanceBasis,
    MovementDepletionFact,
    MovementDepletionResolution,
    MovementDepletionTerminator,
    ObscurementState,
    Phase,
    Rational,
    Recurrence,
    RecurrenceBoundary,
    RecurringActionRequirementFact,
    RequiredQuantity,
    RetryRestrictionFact,
    RollActor,
    RollContext,
    RollSpec,
    ScalingBasis,
    ScalingDirection,
    ScalingEffect,
    ScalingFact,
    SizeKeyedQuantityFact,
    SizeQuantity,
    Skill,
    TimePeriod,
    TimeUnit,
    TrackedQuantity,
    _dataclass_payload,
    applicability_violations,
    canonical_bytes,
    component_damage_composition_violations,
    component_roll_outcome_violations,
    fact_from_payload,
    fact_invariant_violations,
    fact_payload,
    held_structure_violations,
    invariant_manifest,
    recurrence_violations,
    representation_schema_hash,
    representation_schema_payload,
)
from afterworlds.ingestion.mechanical.schema_lift import (
    SCHEMA_3_HASH,
    SCHEMA_3_VERSION,
    SCHEMA_4_HASH,
    SCHEMA_4_VERSION,
    SCHEMA_8_HASH,
    SCHEMA_8_VERSION,
    SCHEMA_9_HASH,
    SCHEMA_9_VERSION,
    UnknownSchemaLiftError,
    lift_for,
    schema_binding_violations,
)
from afterworlds.services.rules_authority.patches import InvalidPatchError
from afterworlds.services.rules_authority.patches import _build_fact as build_fact_patch
from tests.ingestion.mechanical._schema_pins import CURRENT_SCHEMA_HASH

# ---------------------------------------------------------------------------
# The rolls Falling actually prints, and the shapes around them
# ---------------------------------------------------------------------------

DEX_ACROBATICS = RollSpec(
    actor=RollActor.SUBJECT,
    context=RollContext.ABILITY_CHECK,
    ability=AbilityScore.DEXTERITY,
    skill=Skill.ACROBATICS,
)
STR_ATHLETICS = RollSpec(
    actor=RollActor.SUBJECT,
    context=RollContext.ABILITY_CHECK,
    ability=AbilityScore.STRENGTH,
    skill=Skill.ATHLETICS,
)


def _canonical(*rolls: RollSpec) -> tuple[RollSpec, ...]:
    """Canonical order, derived rather than hand-sorted.

    The invariant requires it, so writing the order out here by hand would let a
    test pass by agreeing with itself about what canonical means.
    """
    return tuple(sorted(rolls, key=lambda r: canonical_bytes(_payload_of(r))))


def _canonical_terms(*terms: Applicability) -> tuple[Applicability, ...]:
    """Canonical order, derived rather than hand-sorted.

    The invariant requires it, so writing the order out here by hand would let
    the exemplar pass by agreeing with itself about what canonical means.
    """
    return tuple(sorted(terms, key=lambda a: canonical_bytes(_dataclass_payload(a))))


def _payload_of(roll: RollSpec) -> dict[str, object]:
    from afterworlds.ingestion.mechanical.representation import _dataclass_payload

    return _dataclass_payload(roll)


def _falling(**overrides: object) -> AbilityCheckFact:
    """*"a DC 15 Strength (Athletics) or Dexterity (Acrobatics) check"* — real."""
    base: dict[str, object] = {
        "ability": AbilityScore.DEXTERITY,
        "dc_kind": DcKind.FIXED,
        "dc_value": 15,
        "skill": Skill.ACROBATICS,
        "alternatives": _canonical(DEX_ACROBATICS, STR_ATHLETICS),
    }
    return AbilityCheckFact(**{**base, **overrides}, context=RollContext.ABILITY_CHECK)  # type: ignore[arg-type]


_FALL_INTERVAL = DamageInterval(
    basis=ScalingBasis.DISTANCE_FALLEN, amount=10, unit=DistanceUnit.FOOT
)
#: Falling's closed choice, in canonical order — the alternatives contract
#: refuses an unordered one, which is a different rule's witness.
_FALLING_ALTERNATIVES = tuple(
    sorted(
        (
            RollSpec(
                actor=RollActor.SUBJECT,
                context=RollContext.ABILITY_CHECK,
                ability=AbilityScore.STRENGTH,
                skill=Skill.ATHLETICS,
            ),
            RollSpec(
                actor=RollActor.SUBJECT,
                context=RollContext.ABILITY_CHECK,
                ability=AbilityScore.DEXTERITY,
                skill=Skill.ACROBATICS,
            ),
        ),
        key=lambda r: canonical_bytes(_dataclass_payload(r)),
    )
)


def _component(**kw: object) -> ComponentDraft:
    """A minimal component carrying whatever the row under test is about."""
    return ComponentDraft(
        record_key="hazard.falling",
        semantic_key="probe",
        handling=ComponentHandling.STRUCTURED,
        **kw,  # type: ignore[arg-type]
    )


def _consumption(fraction: Rational) -> Applicability:
    return Applicability(
        kind=ApplicabilityKind.CONSUMPTION_THRESHOLD,
        negated=False,
        band=ConsumptionBand(
            quantity=RequiredQuantity.WATER,
            period=TimePeriod.DAY,
            lower=fraction,
            lower_inclusive=True,
        ),
    )


def _elapsed(value: int) -> Applicability:
    return Applicability(
        kind=ApplicabilityKind.ELAPSED_DURATION,
        negated=False,
        value=value,
        unit=TimeUnit.MINUTE,
    )


def _findings(obj: object) -> list[str]:
    """The validator that owns *obj*, chosen by what it is.

    Deliberately a dispatch over three shared validators rather than a per-case
    callable: every row below must be enforced by a validator the production
    paths already call, and routing through anything else would prove a rule
    nothing else runs.
    """
    if isinstance(obj, ComponentDraft):
        # Two component-scoped rules, asked exactly as ``_validate_components``
        # asks them.
        return [
            *component_damage_composition_violations(obj.facts, obj.options, "probe"),
            *component_roll_outcome_violations(
                obj.facts, obj.options, obj.applies_when, "probe", obj.fact_qualifiers
            ),
        ]
    if isinstance(obj, Applicability):
        return applicability_violations(obj)
    if isinstance(obj, Recurrence):
        return recurrence_violations(obj)
    return list(fact_invariant_violations(obj))


# ---------------------------------------------------------------------------
# The executable matrix: one refused exemplar and one admitted control per row
# ---------------------------------------------------------------------------

#: Keyed by the manifest's own invariant **id**, not by ``(locus, field)``: two
#: independent rules can constrain the same field — a scaling threshold's range
#: and a scaling increment's exclusivity both live on ``fact:scaling`` — so a
#: field-keyed table would let one rule's witness stand in for the other's.
#: *"while you're Heavily Obscured or behind Three-Quarters Cover or Total
#: Cover"* — Hide, p183: three printed states of two different closed
#: vocabularies, which is the case a homogeneous set cannot reach.
_COVER_TOTAL = Applicability(kind=ApplicabilityKind.COVER, cover=CoverDegree.TOTAL)
_HIDE_TERMS = _canonical_terms(
    Applicability(
        kind=ApplicabilityKind.OBSCUREMENT,
        obscurement=ObscurementState.HEAVILY_OBSCURED,
    ),
    Applicability(kind=ApplicabilityKind.COVER, cover=CoverDegree.THREE_QUARTERS),
    _COVER_TOTAL,
)
#: *"You lose these benefits if you have the Incapacitated condition or if your
#: Speed is 0."* — Dodge, p181: a condition state disjoined with a quantity
#: threshold.
_DODGE_TERMS = _canonical_terms(
    Applicability(
        kind=ApplicabilityKind.CONDITION_STATE,
        condition=ConditionKind.INCAPACITATED,
    ),
    Applicability(
        kind=ApplicabilityKind.QUANTITY_THRESHOLD,
        quantity=TrackedQuantity.SPEED,
        comparison=Comparison.EQUALS,
        value=0,
    ),
)


CASES: dict[str, tuple[object, object]] = {
    # Shared rational rules — exercised through a fact that does nothing but
    # delegate, so a finding here is the delegation and not a second rule.
    "rational.numerator.not-below-zero": (
        CreatureChallengeFact(challenge_rating=Rational(-1, 2)),
        CreatureChallengeFact(challenge_rating=Rational(1, 2)),
    ),
    "rational.denominator.at-least-one": (
        CreatureChallengeFact(challenge_rating=Rational(1, 0)),
        CreatureChallengeFact(challenge_rating=Rational(1, 4)),
    ),
    # The shared roll shape.
    "roll.skill.governing-ability-agrees": (
        _falling(
            alternatives=_canonical(
                DEX_ACROBATICS, replace(STR_ATHLETICS, skill=Skill.ARCANA)
            )
        ),
        _falling(),
    ),
    # H-1.
    "recurrence.whose.turn-boundary-only": (
        Recurrence(boundary=RecurrenceBoundary.START_OF_TURN, whose=None),
        Recurrence(boundary=RecurrenceBoundary.START_OF_TURN, whose=RollActor.SUBJECT),
    ),
    # H-3.
    "size_keyed_quantity.values.one-row-per-size-in-order": (
        SizeKeyedQuantityFact(
            quantity=RequiredQuantity.FOOD,
            period=TimePeriod.DAY,
            values=(
                SizeQuantity(
                    size=CreatureSize.MEDIUM,
                    amount=Rational(1, 1),
                    unit=MeasureUnit.POUND,
                ),
                SizeQuantity(
                    size=CreatureSize.MEDIUM,
                    amount=Rational(2, 1),
                    unit=MeasureUnit.POUND,
                ),
            ),
        ),
        SizeKeyedQuantityFact(
            quantity=RequiredQuantity.FOOD,
            period=TimePeriod.DAY,
            values=(
                SizeQuantity(
                    size=CreatureSize.MEDIUM,
                    amount=Rational(1, 1),
                    unit=MeasureUnit.POUND,
                ),
            ),
        ),
    ),
    # H-4, and the delegation round 5 corrected.
    # Schema 5, the two component-scoped rules. A component is the smallest
    # thing that can state either, because neither is a property of one fact.
    "component.damage.interval-excludes-damage-scaling": (
        _component(
            facts=(
                DamageFact(
                    damage_type=DamageType.BLUDGEONING,
                    dice=DiceExpression(count=1, die=DieSize.D6),
                    per=_FALL_INTERVAL,
                ),
                ScalingFact(
                    basis=ScalingBasis.CHARACTER_LEVEL,
                    threshold=5,
                    effect=ScalingEffect.DAMAGE,
                    dice_amount=DiceExpression(count=1, die=DieSize.D6),
                ),
            )
        ),
        _component(
            facts=(
                DamageFact(
                    damage_type=DamageType.BLUDGEONING,
                    dice=DiceExpression(count=1, die=DieSize.D6),
                    per=_FALL_INTERVAL,
                ),
            )
        ),
    ),
    "component.roll_outcome.one-established-roll-in-scope": (
        _component(
            facts=(
                DamageModificationFact(
                    direction=DamageModDirection.REDUCE, factor=Rational(1, 2)
                ),
            ),
            applies_when=Applicability(
                kind=ApplicabilityKind.ROLL_OUTCOME,
                outcome=AutomaticOutcome.SUCCESS,
            ),
        ),
        _component(
            facts=(
                AbilityCheckFact(
                    ability=AbilityScore.STRENGTH,
                    dc_kind=DcKind.FIXED,
                    dc_value=15,
                    context=RollContext.ABILITY_CHECK,
                ),
                DamageModificationFact(
                    direction=DamageModDirection.REDUCE, factor=Rational(1, 2)
                ),
            ),
            applies_when=Applicability(
                kind=ApplicabilityKind.ROLL_OUTCOME,
                outcome=AutomaticOutcome.SUCCESS,
            ),
        ),
    ),
    # H-14, and the schema-3 kind whose rule it joined.
    "elapsed_duration.value.not-below-zero": (_elapsed(-5), _elapsed(0)),
    "quantity_threshold.value.not-below-zero": (
        Applicability(
            kind=ApplicabilityKind.QUANTITY_THRESHOLD,
            negated=False,
            quantity=TrackedQuantity.CONDITION_LEVEL,
            comparison=Comparison.REACHES,
            value=-1,
        ),
        Applicability(
            kind=ApplicabilityKind.QUANTITY_THRESHOLD,
            negated=False,
            quantity=TrackedQuantity.CONDITION_LEVEL,
            comparison=Comparison.REACHES,
            value=0,
        ),
    ),
    # H-10 and H-12 joined this one rather than adding rules of their own.
    "applicability.kind.closed-field-matrix": (
        Applicability(
            kind=ApplicabilityKind.PHASE, negated=False, phase=Phase.ON_END, value=3
        ),
        Applicability(kind=ApplicabilityKind.PHASE, negated=False, phase=Phase.ON_END),
    ),
    # H-5.
    "condition_level.cumulative.accrual-only": (
        ConditionLevelFact(
            condition=ConditionKind.EXHAUSTION,
            direction=LevelDirection.REMOVE,
            amount=1,
            cumulative=True,
        ),
        ConditionLevelFact(
            condition=ConditionKind.EXHAUSTION,
            direction=LevelDirection.GAIN,
            amount=1,
            cumulative=True,
        ),
    ),
    # H-6.
    "condition_removal_restriction.cause_scoped.always": (
        ConditionRemovalRestrictionFact(
            condition=ConditionKind.EXHAUSTION,
            cause_scoped=False,
            until=_consumption(Rational(1, 2)),
        ),
        ConditionRemovalRestrictionFact(
            condition=ConditionKind.EXHAUSTION,
            cause_scoped=True,
            until=_consumption(Rational(1, 2)),
        ),
    ),
    # Schema 5. The band's own contract, replacing schema 4's single-sided
    # fraction row: each witness names one share set the band must refuse and
    # one it must admit.
    "consumption_band.bounds.names-a-real-share-set": (
        Applicability(
            kind=ApplicabilityKind.CONSUMPTION_THRESHOLD,
            negated=False,
            band=ConsumptionBand(quantity=RequiredQuantity.FOOD, period=TimePeriod.DAY),
        ),
        Applicability(
            kind=ApplicabilityKind.CONSUMPTION_THRESHOLD,
            negated=False,
            band=ConsumptionBand(
                quantity=RequiredQuantity.FOOD,
                period=TimePeriod.DAY,
                upper=Rational(1, 2),
            ),
        ),
    ),
    "consumption_band.bounds.shared-rational-rules": (
        _consumption(Rational(1, 0)),
        _consumption(Rational(1, 2)),
    ),
    "consumption_band.sustained.amount-and-unit-together": (
        Applicability(
            kind=ApplicabilityKind.CONSUMPTION_THRESHOLD,
            negated=False,
            band=ConsumptionBand(
                quantity=RequiredQuantity.FOOD,
                period=TimePeriod.DAY,
                upper=Rational(1, 2),
                sustained_at_least=5,
            ),
        ),
        Applicability(
            kind=ApplicabilityKind.CONSUMPTION_THRESHOLD,
            negated=False,
            band=ConsumptionBand(
                quantity=RequiredQuantity.FOOD,
                period=TimePeriod.DAY,
                upper=Rational(1, 2),
                sustained_at_least=5,
                sustained_unit=TimeUnit.DAY,
            ),
        ),
    ),
    # Schema 5: a skill qualifies an ability check, on both structures that
    # carry one. Each refusing exemplar is *correctly paired* with its ability,
    # so what it demonstrates is the context rule rather than the older pairing
    # rule standing in for it.
    "ability_check.skill.ability-check-only": (
        AbilityCheckFact(
            ability=AbilityScore.STRENGTH,
            dc_kind=DcKind.FIXED,
            dc_value=15,
            context=RollContext.SAVING_THROW,
            skill=Skill.ATHLETICS,
        ),
        AbilityCheckFact(
            ability=AbilityScore.STRENGTH,
            dc_kind=DcKind.FIXED,
            dc_value=15,
            context=RollContext.ABILITY_CHECK,
            skill=Skill.ATHLETICS,
        ),
    ),
    "roll.skill.ability-check-only": (
        AdvantageFact(
            state=AdvantageState.ADVANTAGE,
            roll=RollSpec(
                actor=RollActor.SUBJECT,
                context=RollContext.SAVING_THROW,
                ability=AbilityScore.STRENGTH,
                skill=Skill.ATHLETICS,
            ),
        ),
        AdvantageFact(
            state=AdvantageState.ADVANTAGE,
            roll=RollSpec(
                actor=RollActor.SUBJECT,
                context=RollContext.ABILITY_CHECK,
                ability=AbilityScore.STRENGTH,
                skill=Skill.ATHLETICS,
            ),
        ),
    ),
    # Schema 5, requirement 1.
    "ability_check.context.dc-bearing-roll-only": (
        AbilityCheckFact(
            ability=AbilityScore.CONSTITUTION,
            dc_kind=DcKind.FIXED,
            dc_value=10,
            context=RollContext.INITIATIVE,
        ),
        AbilityCheckFact(
            ability=AbilityScore.CONSTITUTION,
            dc_kind=DcKind.FIXED,
            dc_value=10,
            context=RollContext.SAVING_THROW,
        ),
    ),
    "ability_check.context.alternatives-are-checks": (
        AbilityCheckFact(
            ability=AbilityScore.STRENGTH,
            dc_kind=DcKind.FIXED,
            dc_value=15,
            skill=Skill.ATHLETICS,
            context=RollContext.SAVING_THROW,
            alternatives=_FALLING_ALTERNATIVES,
        ),
        AbilityCheckFact(
            ability=AbilityScore.STRENGTH,
            dc_kind=DcKind.FIXED,
            dc_value=15,
            skill=Skill.ATHLETICS,
            context=RollContext.ABILITY_CHECK,
            alternatives=_FALLING_ALTERNATIVES,
        ),
    ),
    # Schema 5, requirement 3.
    "damage.per.repeats-a-dice-expression": (
        DamageFact(
            damage_type=DamageType.BLUDGEONING, flat_amount=3, per=_FALL_INTERVAL
        ),
        DamageFact(
            damage_type=DamageType.BLUDGEONING,
            dice=DiceExpression(count=1, die=DieSize.D6),
            per=_FALL_INTERVAL,
        ),
    ),
    "damage_interval.basis.distance-only": (
        DamageFact(
            damage_type=DamageType.BLUDGEONING,
            dice=DiceExpression(count=1, die=DieSize.D6),
            per=DamageInterval(
                basis=ScalingBasis.CHARACTER_LEVEL, amount=10, unit=DistanceUnit.FOOT
            ),
        ),
        DamageFact(
            damage_type=DamageType.BLUDGEONING,
            dice=DiceExpression(count=1, die=DieSize.D6),
            per=_FALL_INTERVAL,
        ),
    ),
    "scaling.basis.no-distance-fallen": (
        ScalingFact(
            basis=ScalingBasis.DISTANCE_FALLEN,
            threshold=10,
            effect=ScalingEffect.DAMAGE,
            direction=ScalingDirection.INCREASE,
            dice_amount=DiceExpression(count=1, die=DieSize.D6),
        ),
        ScalingFact(
            basis=ScalingBasis.CHARACTER_LEVEL,
            threshold=10,
            effect=ScalingEffect.DAMAGE,
            direction=ScalingDirection.INCREASE,
            dice_amount=DiceExpression(count=1, die=DieSize.D6),
        ),
    ),
    # H-7.
    "scaling.threshold.not-below-zero": (
        ScalingFact(
            basis=ScalingBasis.CHARACTER_LEVEL,
            threshold=-10,
            effect=ScalingEffect.DAMAGE,
            direction=ScalingDirection.INCREASE,
            dice_amount=DiceExpression(count=1, die=DieSize.D6),
        ),
        ScalingFact(
            basis=ScalingBasis.CHARACTER_LEVEL,
            threshold=10,
            effect=ScalingEffect.DAMAGE,
            direction=ScalingDirection.INCREASE,
            dice_amount=DiceExpression(count=1, die=DieSize.D6),
        ),
    ),
    # H-7 again: the rule that makes Falling's "1d6 for every 10 feet" an
    # increment at all. Its own witness rather than the threshold rule's,
    # because two independent rules live on this family.
    "scaling.increment.exactly-one": (
        ScalingFact(
            basis=ScalingBasis.CHARACTER_LEVEL,
            threshold=10,
            effect=ScalingEffect.DAMAGE,
            direction=ScalingDirection.INCREASE,
            dice_amount=DiceExpression(count=1, die=DieSize.D6),
            amount=2,
        ),
        ScalingFact(
            basis=ScalingBasis.CHARACTER_LEVEL,
            threshold=10,
            effect=ScalingEffect.DAMAGE,
            direction=ScalingDirection.INCREASE,
            dice_amount=DiceExpression(count=1, die=DieSize.D6),
        ),
    ),
    # H-9.
    "damage.maximum_dice.caps-a-stated-expression": (
        DamageFact(
            damage_type=DamageType.BLUDGEONING,
            dice=DiceExpression(count=20, die=DieSize.D6),
            maximum_dice=10,
        ),
        DamageFact(
            damage_type=DamageType.BLUDGEONING,
            dice=DiceExpression(count=1, die=DieSize.D6),
            maximum_dice=20,
        ),
    ),
    # H-11.
    "ability_check.alternatives.complete-closed-choice": (
        _falling(alternatives=_canonical(STR_ATHLETICS, DEX_ACROBATICS)[:1] * 2),
        _falling(),
    ),
    # H-13.
    "damage_modification.factor.positive-and-not-one": (
        DamageModificationFact(
            direction=DamageModDirection.REDUCE, factor=Rational(0, 1)
        ),
        DamageModificationFact(
            direction=DamageModDirection.REDUCE, factor=Rational(1, 2)
        ),
    ),
    # H-15.
    "derived_quantity.floor.amount-and-unit-together": (
        DerivedQuantityFact(
            base=1,
            modifier=AbilityScore.CONSTITUTION,
            unit=TimeUnit.MINUTE,
            floor_amount=30,
        ),
        DerivedQuantityFact(
            base=1,
            modifier=AbilityScore.CONSTITUTION,
            unit=TimeUnit.MINUTE,
            floor_amount=30,
            floor_unit=TimeUnit.SECOND,
        ),
    ),
    # -----------------------------------------------------------------------
    # Schema 6, batch actions-1.
    # -----------------------------------------------------------------------
    "action_allowance.axis.exactly-one": (
        ActionAllowanceFact(
            count=1,
            per=AllowanceScope.TURN,
            cost=ActionCost.ACTION,
            activity=GrantedActivity.ATTACK_ROLL,
        ),
        # *"On your turn, you can take one action."* — Action, p176.
        ActionAllowanceFact(count=1, per=AllowanceScope.TURN, cost=ActionCost.ACTION),
    ),
    "action_allowance.count.at-least-one": (
        ActionAllowanceFact(
            count=0, per=AllowanceScope.OWNING_EFFECT, cost=ActionCost.REACTION
        ),
        # *"a Reaction before the start of your next turn"* — Ready, p186.
        ActionAllowanceFact(
            count=1, per=AllowanceScope.OWNING_EFFECT, cost=ActionCost.REACTION
        ),
    ),
    "effect_duration.whose.turn-boundary-only": (
        EffectDurationFact(until=RecurrenceBoundary.START_OF_TURN, whose=None),
        # *"until the start of your next turn"* — Dodge, p181.
        EffectDurationFact(
            until=RecurrenceBoundary.START_OF_TURN, whose=RollActor.SUBJECT
        ),
    ),
    "effect_duration.whose.subject-polarity-only": (
        EffectDurationFact(
            until=RecurrenceBoundary.START_OF_TURN, whose=RollActor.ALLY
        ),
        EffectDurationFact(
            until=RecurrenceBoundary.END_OF_TURN, whose=RollActor.SUBJECT
        ),
    ),
    "recurrence.whose.subject-polarity-only": (
        Recurrence(boundary=RecurrenceBoundary.END_OF_TURN, whose=RollActor.ALLY),
        Recurrence(
            boundary=RecurrenceBoundary.END_OF_TURN, whose=RollActor.AGAINST_SUBJECT
        ),
    ),
    "retry_restriction.amount.at-least-one": (
        RetryRestrictionFact(
            amount=0, unit=TimeUnit.HOUR, gamemaster_may_set_other=True
        ),
        # *"you must wait 24 hours (or a duration set by the GM)"* —
        # Influence, p184.
        RetryRestrictionFact(
            amount=24, unit=TimeUnit.HOUR, gamemaster_may_set_other=True
        ),
    ),
    "recurring_action_requirement.per.turn-scale-cadence": (
        RecurringActionRequirementFact(cost=ActionCost.ACTION, per=TimeUnit.DAY),
        # *"you must take the Magic action on each turn of that casting"* —
        # Magic, p185.
        RecurringActionRequirementFact(cost=ActionCost.ACTION, per=TimeUnit.TURN),
    ),
    "recurring_action_requirement.cost.names-a-real-slot": (
        RecurringActionRequirementFact(cost=ActionCost.NONE, per=TimeUnit.TURN),
        RecurringActionRequirementFact(cost=ActionCost.ACTION, per=TimeUnit.TURN),
    ),
    "activation_cost_eligibility.cost.names-a-real-threshold": (
        ActivationCostEligibilityFact(
            subject=EligibilitySubject.SPELL, cost=ActionCost.SPECIAL
        ),
        # *"To be readied, a spell must have a casting time of an action"* —
        # Ready, p187.
        ActivationCostEligibilityFact(
            subject=EligibilitySubject.SPELL, cost=ActionCost.ACTION
        ),
    ),
    "ability_check.ability.absence-states-neither-skill-nor-alternatives": (
        AbilityCheckFact(
            ability=None,
            dc_kind=DcKind.FIXED,
            dc_value=15,
            skill=Skill.PERSUASION,
            context=RollContext.ABILITY_CHECK,
        ),
        # *"you must make an ability check ... which has a default DC equal to
        # 15 or the monster's Intelligence score, whichever is higher"* —
        # Influence, p184. The GM chooses the ability; the DC is printed.
        AbilityCheckFact(
            ability=None,
            dc_kind=DcKind.HIGHER_OF_FIXED_OR_TARGET_ABILITY_SCORE,
            dc_value=15,
            dc_ability=AbilityScore.INTELLIGENCE,
            context=RollContext.ABILITY_CHECK,
        ),
    ),
    "ability_check.dc_value.kinds-that-carry-a-number": (
        AbilityCheckFact(
            ability=None,
            dc_kind=DcKind.HIGHER_OF_FIXED_OR_TARGET_ABILITY_SCORE,
            dc_value=None,
            dc_ability=AbilityScore.INTELLIGENCE,
            context=RollContext.ABILITY_CHECK,
        ),
        AbilityCheckFact(
            ability=AbilityScore.WISDOM,
            dc_kind=DcKind.GAMEMASTER_SET,
            context=RollContext.ABILITY_CHECK,
        ),
    ),
    "ability_check.dc_ability.two-sided-dc-only": (
        AbilityCheckFact(
            ability=AbilityScore.WISDOM,
            dc_kind=DcKind.GAMEMASTER_SET,
            dc_ability=AbilityScore.INTELLIGENCE,
            context=RollContext.ABILITY_CHECK,
        ),
        AbilityCheckFact(
            ability=None,
            dc_kind=DcKind.HIGHER_OF_FIXED_OR_TARGET_ABILITY_SCORE,
            dc_value=15,
            dc_ability=AbilityScore.INTELLIGENCE,
            context=RollContext.ABILITY_CHECK,
        ),
    ),
    "ability_check.against_subject.recorded-total-only": (
        AbilityCheckFact(
            ability=AbilityScore.WISDOM,
            dc_kind=DcKind.GAMEMASTER_SET,
            against_subject=True,
            context=RollContext.ABILITY_CHECK,
        ),
        # *"the DC for a creature to find you with a Wisdom (Perception)
        # check"* — Hide, p183.
        AbilityCheckFact(
            ability=AbilityScore.WISDOM,
            dc_kind=DcKind.RECORDED_CHECK_TOTAL,
            skill=Skill.PERCEPTION,
            against_subject=True,
            context=RollContext.ABILITY_CHECK,
        ),
    ),
    # Schema 7. The timed casting-time gate: an amount that states a duration,
    # and a unit the calendar prints on a spell.
    "casting_time_threshold.at_least_amount.states-a-duration": (
        Applicability(
            kind=ApplicabilityKind.SPELL_CASTING_TIME,
            casting_time=CastingTimeThreshold(
                at_least_amount=0, at_least_unit=TimeUnit.MINUTE
            ),
        ),
        Applicability(
            kind=ApplicabilityKind.SPELL_CASTING_TIME,
            casting_time=CastingTimeThreshold(
                at_least_amount=1, at_least_unit=TimeUnit.MINUTE
            ),
        ),
    ),
    "casting_time_threshold.at_least_unit.calendar-units-only": (
        Applicability(
            kind=ApplicabilityKind.SPELL_CASTING_TIME,
            casting_time=CastingTimeThreshold(
                at_least_amount=1, at_least_unit=TimeUnit.ROUND
            ),
        ),
        Applicability(
            kind=ApplicabilityKind.SPELL_CASTING_TIME,
            casting_time=CastingTimeThreshold(
                at_least_amount=1, at_least_unit=TimeUnit.HOUR
            ),
        ),
    ),
    "any_of.terms.flat-and-canonically-ordered": (
        Applicability(
            kind=ApplicabilityKind.ANY_OF,
            any_of_terms=(
                Applicability(kind=ApplicabilityKind.ANY_OF, any_of_terms=_HIDE_TERMS),
                _COVER_TOTAL,
            ),
        ),
        Applicability(kind=ApplicabilityKind.ANY_OF, any_of_terms=_HIDE_TERMS),
    ),
    "any_of.terms.at-least-two": (
        Applicability(kind=ApplicabilityKind.ANY_OF, any_of_terms=(_COVER_TOTAL,)),
        Applicability(kind=ApplicabilityKind.ANY_OF, any_of_terms=_DODGE_TERMS),
    ),
    # Schema 9, batch ``areas-of-effect-1``. Each control is a shape the class
    # really prints: a cube's origin on a face of the cube, a cylinder's two
    # parameters, and the two exceptions that suspend a moving origin.
    "area_origin.placement.requires-a-stated-extent": (
        AreaOriginFact(
            origin=AreaOriginKind.POINT,
            extent=None,
            placement=AreaOriginPlacement.ANYWHERE_ON_A_FACE_OF_THE_CUBE,
        ),
        AreaOriginFact(
            origin=AreaOriginKind.POINT,
            extent=AreaExtentPattern.STRAIGHT_LINES,
            placement=AreaOriginPlacement.ANYWHERE_ON_A_FACE_OF_THE_CUBE,
        ),
    ),
    "area_dimension_requirement.dimensions.at-least-one": (
        AreaDimensionRequirementFact(dimensions=()),
        AreaDimensionRequirementFact(
            dimensions=(AreaDimension.RADIUS_OF_THE_BASE, AreaDimension.HEIGHT)
        ),
    ),
    "area_dimension_requirement.dimensions.no-repeats": (
        AreaDimensionRequirementFact(
            dimensions=(AreaDimension.HEIGHT, AreaDimension.HEIGHT)
        ),
        AreaDimensionRequirementFact(
            dimensions=(AreaDimension.RADIUS_OF_THE_BASE, AreaDimension.HEIGHT)
        ),
    ),
    "area_origin_movement.suspended_by_any_of.at-least-one": (
        AreaOriginMovementFact(suspended_by_any_of=()),
        AreaOriginMovementFact(
            suspended_by_any_of=(AreaMovementSuspension.INSTANTANEOUS_EFFECT,)
        ),
    ),
    "area_origin_movement.suspended_by_any_of.no-repeats": (
        AreaOriginMovementFact(
            suspended_by_any_of=(
                AreaMovementSuspension.STATIONARY_EFFECT,
                AreaMovementSuspension.STATIONARY_EFFECT,
            )
        ),
        AreaOriginMovementFact(
            suspended_by_any_of=(
                AreaMovementSuspension.INSTANTANEOUS_EFFECT,
                AreaMovementSuspension.STATIONARY_EFFECT,
            )
        ),
    ),
    # *"until it is used up or until you are done moving, whichever comes
    # first"* -- Movement and Position, p14. ``resolution`` resolves between
    # terminators, so the control carries the pair the sentence prints.
    "movement_depletion.until.at-least-one": (
        MovementDepletionFact(
            depletes=MovementAllowanceBasis.OWN_SPEED,
            until=(),
            resolution=MovementDepletionResolution.WHICHEVER_COMES_FIRST,
        ),
        MovementDepletionFact(
            depletes=MovementAllowanceBasis.OWN_SPEED,
            until=(
                MovementDepletionTerminator.ALLOWANCE_USED_UP,
                MovementDepletionTerminator.DONE_MOVING,
            ),
            resolution=MovementDepletionResolution.WHICHEVER_COMES_FIRST,
        ),
    ),
    "movement_depletion.until.no-repeats": (
        MovementDepletionFact(
            depletes=MovementAllowanceBasis.OWN_SPEED,
            until=(
                MovementDepletionTerminator.DONE_MOVING,
                MovementDepletionTerminator.DONE_MOVING,
            ),
            resolution=MovementDepletionResolution.WHICHEVER_COMES_FIRST,
        ),
        MovementDepletionFact(
            depletes=MovementAllowanceBasis.OWN_SPEED,
            until=(
                MovementDepletionTerminator.ALLOWANCE_USED_UP,
                MovementDepletionTerminator.DONE_MOVING,
            ),
            resolution=MovementDepletionResolution.WHICHEVER_COMES_FIRST,
        ),
    ),
}

#: The schema-19 rows (CRD Issue 15c): each control is a real accepted fact of
#: the native C5 successor, each refused exemplar that fact with only the
#: governed fields changed. A value no payload can carry (a boolean integer) is
#: applied with ``replace``. Generated by
#: ``.claude/review-notes/issue-15c-recording/schema19_invariant_cases.py``.
_SCHEMA_19_CASES = json.loads(
    (Path(__file__).parent / "data/schema_19_invariant_cases.json").read_text(
        encoding="utf-8"
    )
)


def _schema_19_refused(case: dict[str, object]) -> list[object]:
    good = fact_from_payload(case["good"])
    return [
        *(fact_from_payload(p) for p in case["bad"]),  # type: ignore[attr-defined]
        *(replace(good, **r) for r in case["bad_replace"]),  # type: ignore[attr-defined]
    ]


#: Schema 20 (CRD Issue 15c C7): C7's two firearm weapons, out of order.
CASES["ammunition_supply.for_weapons.non-empty-distinct-sorted"] = (
    fact_from_payload(
        {
            "family": "ammunition_supply",
            "kind": "bullet",
            "for_weapons": [
                {"record_key": "equipment.weapons.pistol", "component_key": "pistol"},
                {"record_key": "equipment.weapons.musket", "component_key": "musket"},
            ],
        }
    ),
    fact_from_payload(
        {
            "family": "ammunition_supply",
            "kind": "bullet",
            "for_weapons": [
                {"record_key": "equipment.weapons.musket", "component_key": "musket"},
                {"record_key": "equipment.weapons.pistol", "component_key": "pistol"},
            ],
        }
    ),
)

#: Schema 21 (CRD Issue 15c C8): Find Steed's printed choice, and the
#: Find Familiar source choice, each made illegal by one field.
CASES["creature_type.type.exactly-one-of-type-or-choice"] = (
    fact_from_payload(
        {"family": "creature_type", "type": "beast", "type_choice": ["fey", "fiend"]}
    ),
    fact_from_payload(
        {
            "family": "creature_type",
            "type": None,
            "type_choice": ["celestial", "fey", "fiend"],
        }
    ),
)
_FAMILIAR_FORMS = [
    {"record_key": "animals.bat", "component_key": "bat"},
    {"record_key": "animals.cat", "component_key": "cat"},
]
CASES["summoned_creature_type.type_choice.at-least-two-distinct-sorted"] = (
    fact_from_payload(
        {
            "family": "summoned_creature_type",
            "type_choice": ["fiend", "celestial"],
            "instead_of": "beast",
            "forms": _FAMILIAR_FORMS,
        }
    ),
    fact_from_payload(
        {
            "family": "summoned_creature_type",
            "type_choice": ["celestial", "fiend"],
            "instead_of": "beast",
            "forms": _FAMILIAR_FORMS,
        }
    ),
)
CASES["summoned_creature_type.forms.non-empty-distinct-sorted"] = (
    fact_from_payload(
        {
            "family": "summoned_creature_type",
            "type_choice": ["celestial", "fiend"],
            "instead_of": "beast",
            "forms": _FAMILIAR_FORMS[::-1],
        }
    ),
    fact_from_payload(
        {
            "family": "summoned_creature_type",
            "type_choice": ["celestial", "fiend"],
            "instead_of": "beast",
            "forms": _FAMILIAR_FORMS,
        }
    ),
)

#: Schema 22 (CRD Issue 15b C9): a Skills entry made illegal by its order.
CASES["creature_skills.skills.distinct-sorted-by-skill"] = (
    fact_from_payload(
        {
            "family": "creature_skills",
            "skills": [
                {"skill": "stealth", "ability": "dexterity", "bonus": 6},
                {"skill": "perception", "ability": "wisdom", "bonus": 2},
            ],
        }
    ),
    fact_from_payload(
        {
            "family": "creature_skills",
            "skills": [
                {"skill": "perception", "ability": "wisdom", "bonus": 2},
                {"skill": "stealth", "ability": "dexterity", "bonus": 6},
            ],
        }
    ),
)

#: Schema 22: a printed total carried for a pairing the stat block does not
#: print (Assassin Acrobatics +7 is Dexterity's, monsters-A-Z.md:532).
CASES["creature_skills.skills.usual-ability"] = (
    fact_from_payload(
        {
            "family": "creature_skills",
            "skills": [{"skill": "acrobatics", "ability": "strength", "bonus": 7}],
        }
    ),
    fact_from_payload(
        {
            "family": "creature_skills",
            "skills": [{"skill": "acrobatics", "ability": "dexterity", "bonus": 7}],
        }
    ),
)


#: Schema 23 (#211 M2b3c, raw candidate C10): hover on a walking Speed, a
#: speed under two conditions, a spell level past 9 and a capitalized form
#: name, each beside the shape the source prints.
def _speed(**fields: object) -> object:
    return fact_from_payload({"family": "creature_speed", **fields})


CASES["creature_speed.hover.fly-only"] = (
    _speed(mode="walk", feet=60, hover=True),
    _speed(mode="fly", feet=60, hover=True),
)
CASES["creature_speed.condition.at-most-one"] = (
    _speed(mode="fly", feet=40, variant="wasp", minimum_spell_level=4),
    _speed(mode="fly", feet=40, variant="wasp"),
)
CASES["creature_speed.minimum_spell_level.spell-level"] = (
    _speed(mode="fly", feet=60, minimum_spell_level=10),
    _speed(mode="fly", feet=60, minimum_spell_level=4),
)
CASES["creature_speed.form+variant.lowercase-name"] = (
    _speed(mode="walk", feet=40, form="Wolf"),
    _speed(mode="walk", feet=40, form="wolf"),
)

#: Schema 24 (CRD Issue 15d C11): a modifier without its score, and Find
#: Steed's Incapacitated branch on a placement that is not a shared count.
CASES["creature_initiative.modifier+score.both-or-neither"] = (
    fact_from_payload({"family": "creature_initiative", "modifier": 1, "score": None}),
    fact_from_payload({"family": "creature_initiative", "modifier": 1, "score": 11}),
)
CASES["created_creature_turn.branches.shared-count-only"] = (
    fact_from_payload(
        {
            "family": "created_creature_turn",
            "turn": "after_creator",
            "controlled_while_ridden": False,
            "independent_after_incapacitated_creator": True,
        }
    ),
    fact_from_payload(
        {
            "family": "created_creature_turn",
            "turn": "shares_creator_count",
            "controlled_while_ridden": True,
            "independent_after_incapacitated_creator": True,
        }
    ),
)

#: Schema 25 (CRD Issue 15d C13): a modifier on a once-only increase, and a
#: class restriction on one.
_INCREASE = {
    "family": "hit_point_maximum_increase",
    "amount": 1,
    "per": "level_gained",
    "class_key": None,
    "modifier": None,
}
CASES["hit_point_maximum_increase.modifier.per-modifier-point-only"] = (
    fact_from_payload({**_INCREASE, "per": "once", "modifier": "constitution"}),
    fact_from_payload(
        {
            **_INCREASE,
            "per": "level_attained_per_modifier_point",
            "modifier": "constitution",
        }
    ),
)
CASES["hit_point_maximum_increase.class_key.level-gained-only"] = (
    fact_from_payload({**_INCREASE, "per": "once", "class_key": "classes.sorcerer"}),
    fact_from_payload({**_INCREASE, "class_key": "classes.sorcerer"}),
)

for _case in _SCHEMA_19_CASES:
    CASES[_case["id"]] = (
        _schema_19_refused(_case)[0],
        fact_from_payload(_case["good"]),
    )


@pytest.mark.parametrize(
    "case", _SCHEMA_19_CASES, ids=[c["id"] for c in _SCHEMA_19_CASES]
)
def test_each_schema_19_row_refuses_every_witness(case: dict[str, object]) -> None:
    """An exactly-one row is witnessed both ways where the source has a donor:
    none of the fields stated, and two of them stated."""
    for bad in _schema_19_refused(case):
        assert _findings(bad), f"{case['id']}: a violating exemplar was admitted"


def test_every_declared_invariant_is_executable() -> None:
    """What this proves, and — precisely — what it does not.

    It proves every declared row is exercised in both directions, and that no
    witness exists for a row nobody declared. That is a real property: a
    declaration nothing demonstrates fails here rather than standing as prose,
    and it is the same guard ``introduction_manifest`` carries.

    It **cannot** prove no declaration was omitted. Nothing inside a set equality
    between a manifest and a table written against it could: both halves are
    written by the same hand, and an invariant left out of both is invisible to
    it. Round 7 is the demonstration — the scaling increment rule was enforced,
    settled, and absent from both, and this test passed.

    Completeness comes from the bounded authority-to-manifest reconciliation
    recorded in ``.claude/review-notes/pr-159-issue-5d-remediation-log.md``:
    every schema-4 addition's settled invariants read off the hazards-1 closure
    authority, and for an addition that joined an existing validator, that
    validator's branches enumerated one at a time and each classified. This test
    holds the result honest; it does not derive it.
    """
    declared = {row["id"] for row in invariant_manifest()}
    assert declared == set(CASES), {
        "declared without coverage": sorted(declared - set(CASES)),
        "covered without declaration": sorted(set(CASES) - declared),
    }


@pytest.mark.parametrize("invariant_id", sorted(CASES))
def test_each_declared_invariant_refuses_and_admits(invariant_id: str) -> None:
    """Both directions, because a rule that refuses everything is not a rule."""
    bad, good = CASES[invariant_id]
    assert _findings(bad), f"{invariant_id}: the violating exemplar was admitted"
    assert _findings(good) == [], f"{invariant_id}: the control was refused"


def test_the_invariant_contract_is_carried_inside_the_schema_identity() -> None:
    """Declared where it can be checked, and where weakening it costs something."""
    assert representation_schema_payload()["invariants"] == invariant_manifest()


def test_no_python_name_reaches_the_invariant_declaration() -> None:
    """Serialized identifiers only.

    A nested value object carries no type tag on the wire, so it is identified
    by its own sorted field set — the same answer this module already gives for
    a vocabulary, which it identifies by its admitted values.

    ``component`` joins the prefixes at schema 5. It is a serialized identifier
    like the others: ``components`` is a collection the payload carries, and the
    two rules declared against it are properties of a whole component rather
    than of any one fact in it. No Python name appears in it either.

    ``fields:`` joins at schema 19 (CRD Issue 15c) the same way: its two loci,
    ``fields:integer`` and ``fields:nested-value-objects``, name the declared
    integer fields and the nested dice/rational fields of the schema-19
    families, each row's ``field`` listing them by serialized ``fact:`` or
    ``shape:`` path.
    """
    for row in invariant_manifest():
        locus = row["locus"]
        assert locus.startswith(
            ("fact:", "applicability", "shape:", "component", "fields:")
        ), locus
        assert locus == locus.lower(), locus
        assert row["id"] == row["id"].lower(), row["id"]


def test_weakening_an_invariant_declaration_breaks_the_registered_lift(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The consequence that makes the declaration load-bearing.

    Dropping a row is what "loosening the contract" looks like from the outside.
    It moves the hash, so the destination pin no longer describes this build, and
    the registered succession refuses to run — the same failure mode that
    protects the introduction manifest.
    """
    from afterworlds.ingestion.mechanical import representation

    kept = representation._INVARIANTS
    monkeypatch.setattr(representation, "_INVARIANTS", kept[1:])
    weakened = representation_schema_hash()

    assert weakened != SCHEMA_4_HASH
    with pytest.raises(UnknownSchemaLiftError):
        lift_for((SCHEMA_3_VERSION, SCHEMA_3_HASH), (SCHEMA_4_VERSION, weakened))


#: The five rows schema 9 added. Named here so the weakening proof runs against
#: each one separately: dropping any single one of them must cost the same thing.
SCHEMA_9_INVARIANT_IDS = (
    "area_origin.placement.requires-a-stated-extent",
    "area_dimension_requirement.dimensions.at-least-one",
    "area_dimension_requirement.dimensions.no-repeats",
    "area_origin_movement.suspended_by_any_of.at-least-one",
    "area_origin_movement.suspended_by_any_of.no-repeats",
)


@pytest.mark.parametrize("invariant_id", SCHEMA_9_INVARIANT_IDS)
def test_weakening_a_schema_9_declaration_breaks_the_registered_crossing(
    monkeypatch: pytest.MonkeyPatch, invariant_id: str
) -> None:
    """Row by row, at the succession these rows were minted for.

    The schema-4 proof above drops the first row and watches the 3-to-4 crossing
    refuse. This is the same consequence stated where the areas-of-effect-1
    contract lives: each of the five rows is load-bearing on its own, so a build
    that quietly drops one cannot present itself as this schema.
    """
    from afterworlds.ingestion.mechanical import representation

    kept = representation._INVARIANTS
    weakened_rows = tuple(row for row in kept if row.id != invariant_id)
    assert len(weakened_rows) == len(kept) - 1, invariant_id
    monkeypatch.setattr(representation, "_INVARIANTS", weakened_rows)
    weakened = representation_schema_hash()

    assert weakened != SCHEMA_9_HASH
    with pytest.raises(UnknownSchemaLiftError):
        lift_for((SCHEMA_8_VERSION, SCHEMA_8_HASH), (SCHEMA_9_VERSION, weakened))


def test_the_destination_before_these_rows_were_declared_is_refused() -> None:
    """The stale pin, named rather than described.

    Before the five rows above were declared, this build hashed to the value
    below and the registry pointed at it. Declaring them moved the hash, which
    is the whole point of an identity-bound contract — so the earlier
    destination is now a schema this repository cannot produce, and the
    succession refuses to reach it.
    """
    stale = "0be1696e0d5167f764a25c3faea8d16dc886b751425683468b1e0bad284f83f9"  # noqa: E501  # pragma: allowlist secret
    assert representation_schema_hash() != stale
    with pytest.raises(UnknownSchemaLiftError):
        lift_for((SCHEMA_8_VERSION, SCHEMA_8_HASH), (SCHEMA_9_VERSION, stale))


def test_the_registered_lift_still_reaches_the_finalized_destination() -> None:
    """And the other direction: the real pin resolves, and the source is unmoved."""
    lift = lift_for(
        (SCHEMA_3_VERSION, SCHEMA_3_HASH), (SCHEMA_4_VERSION, SCHEMA_4_HASH)
    )
    assert lift.lift_id == "5d-lift-schema-3-to-4"
    assert SCHEMA_3_HASH == (
        "43ed330d3b3630d37ed92122fd87cc2c170863bab4465e53c727f1b8c6b86e05"  # noqa: E501  # pragma: allowlist secret
    )
    assert representation_schema_hash() == CURRENT_SCHEMA_HASH


# ---------------------------------------------------------------------------
# R6-1 and R6-2, stated directly rather than only through the matrix
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("value", [-1, -5, -1000])
def test_a_negative_elapsed_duration_is_refused(value: int) -> None:
    """No time has elapsed is a state; negative time is not one."""
    findings = applicability_violations(_elapsed(value))
    assert any("not a count" in f for f in findings), findings


@pytest.mark.parametrize("value", [0, 1, 6, 3600])
def test_zero_and_positive_durations_are_admitted(value: int) -> None:
    """Zero is preserved deliberately.

    Nothing in the governing contract asks for a positive bound, and silently
    turning "not below zero" into "above zero" would refuse a real state — the
    boundary the rule is written on is exactly the one the source states.
    """
    assert applicability_violations(_elapsed(value)) == []


def test_the_real_falling_shape_is_admitted() -> None:
    """The over-refusal control that matters most: the rule this family exists for."""
    assert fact_invariant_violations(_falling()) == ()


def test_empty_alternatives_stay_an_ordinary_ability_check() -> None:
    """No choice offered, so the fact's own pair is the whole claim."""
    plain = AbilityCheckFact(
        ability=AbilityScore.DEXTERITY,
        dc_kind=DcKind.FIXED,
        dc_value=15,
        skill=Skill.ACROBATICS,
        context=RollContext.ABILITY_CHECK,
    )
    assert plain.alternatives == ()
    assert fact_invariant_violations(plain) == ()


@pytest.mark.parametrize(
    "context",
    [RollContext.SAVING_THROW, RollContext.ATTACK_ROLL, RollContext.D20_TEST],
    ids=lambda c: c.value,
)
def test_a_member_rolled_in_another_context_is_refused(context: RollContext) -> None:
    """One DC does not govern two kinds of roll."""
    other = RollSpec(
        actor=RollActor.SUBJECT,
        context=context,
        ability=AbilityScore.STRENGTH,
    )
    findings = fact_invariant_violations(
        _falling(alternatives=_canonical(DEX_ACROBATICS, other))
    )
    assert any(context.value in f for f in findings), findings


def test_a_closed_choice_omitting_the_facts_own_pair_is_refused() -> None:
    """The set is the complete choice, so the fact's own roll has to be in it."""
    elsewhere = RollSpec(
        actor=RollActor.SUBJECT,
        context=RollContext.ABILITY_CHECK,
        ability=AbilityScore.WISDOM,
        skill=Skill.PERCEPTION,
    )
    findings = fact_invariant_violations(
        _falling(alternatives=_canonical(STR_ATHLETICS, elsewhere))
    )
    assert any("no member states" in f for f in findings), findings


def test_the_declared_pair_named_twice_is_refused() -> None:
    """Two distinct RollSpecs, one repeated claim.

    Payload uniqueness cannot see this: the two members differ in ``actor``, so
    they are distinct rolls that name the same ability and skill. Only comparing
    the set against the fact catches it.
    """
    same_pair_other_actor = replace(DEX_ACROBATICS, actor=RollActor.AGAINST_SUBJECT)
    findings = fact_invariant_violations(
        _falling(alternatives=_canonical(DEX_ACROBATICS, same_pair_other_actor))
    )
    assert any("2 members state" in f for f in findings), findings


def test_a_single_alternative_and_a_repeated_roll_are_still_refused() -> None:
    """The rules that were already there, kept while the new ones landed."""
    assert fact_invariant_violations(_falling(alternatives=(DEX_ACROBATICS,)))
    assert fact_invariant_violations(
        _falling(alternatives=(DEX_ACROBATICS, DEX_ACROBATICS))
    )


def test_authoring_order_still_cannot_reach_the_fact_key() -> None:
    """Canonical order, unchanged by the reconciliation rules added beside it."""
    reversed_order = tuple(reversed(_canonical(DEX_ACROBATICS, STR_ATHLETICS)))
    assert fact_invariant_violations(_falling(alternatives=reversed_order))


# ---------------------------------------------------------------------------
# The paths a bad fact travels, each returning what its own callers handle
# ---------------------------------------------------------------------------


def _bad_alternatives() -> AbilityCheckFact:
    """A closed choice that omits the pair the fact itself declares."""
    elsewhere = RollSpec(
        actor=RollActor.SUBJECT,
        context=RollContext.ABILITY_CHECK,
        ability=AbilityScore.WISDOM,
        skill=Skill.PERCEPTION,
    )
    return _falling(alternatives=_canonical(STR_ATHLETICS, elsewhere))


def test_the_shared_draft_validator_carries_it_to_every_authority_seam() -> None:
    """Loader, acceptance, verified lift and publication share one reader.

    ``held_structure_violations`` walks every fact and applicability a draft
    holds and reports what each family's own validator says. Round 4 wired it
    into ``schema_binding_violations``, so a fact whose intrinsic invariant fails
    is refused at committed-artifact loading, at acceptance for both halves,
    inside ``verify_lift``, and at publication — from this one call.
    """
    from tests.ingestion.mechanical.conftest import build_representation

    draft = build_representation()
    tampered = replace(
        draft,
        components=(
            replace(draft.components[0], facts=(_bad_alternatives(),)),
            *draft.components[1:],
        ),
    )
    assert held_structure_violations(draft) == []
    findings = held_structure_violations(tampered)
    assert any("alternatives is the complete choice" in f for f in findings), findings
    assert schema_binding_violations(
        tampered, (SCHEMA_4_VERSION, SCHEMA_4_HASH)
    ), "the binding invariant must carry the family finding"


def test_the_override_patch_builder_refuses_it_in_its_own_words() -> None:
    """The fifth path, which has its own typed failure and its own caller."""
    with pytest.raises(InvalidPatchError):
        build_fact_patch(fact_payload(_bad_alternatives()), "what")


def test_the_override_patch_builder_still_admits_the_real_shape() -> None:
    """The over-refusal control on that path."""
    assert build_fact_patch(fact_payload(_falling()), "what") == _falling()
