"""Version legality covers the whole schema-3 to schema-4 delta — CRD Issue 5d.

``post_schema_3_violations`` originally gated only *fields* registered in
``_POST_SCHEMA_3_FIELDS``. That left two thirds of the delta unguarded:

* a fact **family** schema 3 never had declared no post-schema-3 field, so it
  produced no violation, serialized identically under both requested versions,
  and would let ``verify_lift`` authorize restamped authority no schema-3
  reviewer could have reviewed; and
* an enum **member** added to a field schema 3 already had is invisible to any
  field-keyed rule, because the field is old and only the value is new.

The fix is an explicit auditable manifest — ``introduction_manifest()`` — carried
*inside* the schema payload, so the schema hash covers it. Removing a row to let
something through moves the hash, the destination pin in ``schema_lift`` no
longer matches, and ``lift_for`` refuses the transition. The legality contract
cannot be loosened while the registered lift keeps working.

Nothing here special-cases a family. Every assertion below is driven from the
manifest or from the live declarations, so a schema-5 addition that forgets its
row fails these tests rather than passing them silently.
"""

from __future__ import annotations

import copy
import json
import pathlib
from dataclasses import replace

import pytest
from sqlalchemy import update
from sqlalchemy.orm import Session

from afterworlds.ingestion.corpus.hashing import canonical_bytes
from afterworlds.ingestion.mechanical.acceptance import AcceptanceError, accept_proposal
from afterworlds.ingestion.mechanical.accounting import derive_span_id
from afterworlds.ingestion.mechanical.gate import (
    GateFailureCategory,
    run_publication_gate,
)
from afterworlds.ingestion.mechanical.models import (
    ComponentHandling,
    ReviewState,
    SemanticDisposition,
    SemanticSpan,
)
from afterworlds.ingestion.mechanical.oracle import (
    OracleLoadError,
    accepted_inputs_payload,
    load_accepted_inputs,
    load_oracle,
)
from afterworlds.ingestion.mechanical.persistence import (
    persist_draft,
    record_persisted_state_digest,
)
from afterworlds.ingestion.mechanical.projection import (
    SCHEMA_3_VERSION,
    LegacySchemaPayloadError,
    identify_projection,
    representation_payload,
    validate_schema_binding,
)
from afterworlds.ingestion.mechanical.proposal import MechanicalProposal, ProposedSpan
from afterworlds.ingestion.mechanical.representation import (
    RECORD_OWNED_REFERENCE,
    REPRESENTATION_SCHEMA_VERSION,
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
    AreaOriginInclusion,
    AreaOriginInclusionFact,
    AreaOriginKind,
    AreaOriginMovementFact,
    AreaOriginPlacement,
    AreaWidthRelation,
    AreaWidthRelationFact,
    AttackRelativeTiming,
    Attitude,
    AutomaticOutcome,
    BenefitOriginSide,
    BenefitUseLimit,
    BlockedLineExclusionFact,
    BlockedLineQuantifier,
    Comparison,
    ComponentDraft,
    ConditionKind,
    ConditionLevelFact,
    ConditionRemovalRestrictionFact,
    ConsumptionBand,
    CoverageThreshold,
    CoverBenefitOriginFact,
    CoverDefense,
    CoverDefensiveBonusFact,
    CoverDegree,
    CoverDegreeCombination,
    CoverDegreeSelection,
    CoverDegreeSelectionFact,
    CoveredInteraction,
    CoverOfferor,
    CoverProvisionFact,
    CoverTargetingProhibitionFact,
    CreatureSize,
    DamageFact,
    DamageInterval,
    DamageModDirection,
    DamageModificationFact,
    DamageOutcome,
    DamageType,
    DcKind,
    DefaultAttitudeFact,
    DerivedQuantityFact,
    DiceExpression,
    DieSize,
    DistanceUnit,
    EffectTerminationFact,
    EligibilitySubject,
    EquipmentChange,
    EquipmentChangeFact,
    ExpendableResource,
    FactFamily,
    GrantedActivity,
    InterleavePoint,
    InterveningObstruction,
    LevelDirection,
    MeasureUnit,
    MovementAllowanceBasis,
    MovementAllowanceFact,
    MovementComposition,
    MovementCompositionFact,
    MovementDepletionFact,
    MovementDepletionResolution,
    MovementDepletionTerminator,
    MovementInterleaveFact,
    MovementMode,
    MovementPermissionFact,
    MovementWindow,
    ObscurementState,
    PerceptionRelation,
    Phase,
    ProficiencyApplicationFact,
    ProficiencyBonusOperation,
    ProficiencyBonusOperationLimitFact,
    ProficiencyBonusUse,
    ProficiencyBonusUseFact,
    ProficiencyKind,
    Rational,
    ReactionProvocationFact,
    RecordDraft,
    RecordKind,
    Recurrence,
    RecurrenceBoundary,
    ReferenceDraft,
    ReferenceSituation,
    RelationshipDraft,
    RelationshipKind,
    RelocatedOrigin,
    RepresentationDraft,
    RequiredQuantity,
    ResolutionTiming,
    ResourceExpenditureFact,
    RollActor,
    RollContext,
    RollSpec,
    ScalingBasis,
    ScalingEffect,
    ScalingFact,
    SizeKeyedQuantityFact,
    SizeQuantity,
    Skill,
    SpecialSpeedFact,
    SpecialSpeedListing,
    SpeedChangePropagationFact,
    SpeedDefinitionFact,
    SpeedPropagationDuration,
    SpeedPropagationMagnitude,
    SpeedPropagationScope,
    SpeedSelection,
    SpeedSelectionFact,
    SpeedSwitchAccounting,
    SpeedSwitchLimitFact,
    SpeedSwitchOutcome,
    SustainedState,
    SustainedStateRequirementFact,
    TargetingProhibition,
    TargetRole,
    TerminationScope,
    TimePeriod,
    TimeUnit,
    TrackedQuantity,
    TriggeredReaction,
    TriggeredResolutionFact,
    UnseenOriginRelocationFact,
    UnseenPlacement,
    WeaponCategory,
    WeaponCategoryFact,
    WeaponMastery,
    WeaponMasteryFact,
    fact_from_payload,
    introduction_manifest,
    post_schema_3_violations,
    representation_schema_hash,
    representation_schema_payload,
)
from afterworlds.ingestion.mechanical.schema_lift import (
    SCHEMA_3_HASH,
    SCHEMA_4_HASH,
    SCHEMA_4_VERSION,
    SCHEMA_5_HASH,
    SCHEMA_5_VERSION,
    SCHEMA_6_HASH,
    SCHEMA_6_VERSION,
    SCHEMA_7_HASH,
    SCHEMA_7_VERSION,
    SCHEMA_8_HASH,
    SCHEMA_8_VERSION,
    SCHEMA_9_HASH,
    SCHEMA_9_VERSION,
    SCHEMA_10_HASH,
    SCHEMA_10_VERSION,
    SCHEMA_11_HASH,
    SCHEMA_11_VERSION,
    SCHEMA_12_HASH,
    SCHEMA_12_VERSION,
    SCHEMA_13_HASH,
    SCHEMA_13_VERSION,
    SCHEMA_14_HASH,
    SCHEMA_14_VERSION,
    SCHEMA_15_HASH,
    SCHEMA_15_VERSION,
    SCHEMA_16_HASH,
    SCHEMA_16_VERSION,
    SCHEMA_17_HASH,
    SCHEMA_17_VERSION,
    SCHEMA_18_HASH,
    SCHEMA_18_VERSION,
    SCHEMA_19_HASH,
    SCHEMA_19_VERSION,
    SCHEMA_20_HASH,
    SCHEMA_20_VERSION,
    SCHEMA_21_HASH,
    SCHEMA_21_VERSION,
    SCHEMA_22_HASH,
    SCHEMA_22_VERSION,
    SCHEMA_23_HASH,
    SCHEMA_23_VERSION,
    SCHEMA_24_HASH,
    SCHEMA_24_VERSION,
    SCHEMA_25_HASH,
    SCHEMA_25_VERSION,
    SCHEMA_26_HASH,
    SCHEMA_26_VERSION,
    SCHEMA_27_HASH,
    SCHEMA_27_VERSION,
    SCHEMA_28_HASH,
    SCHEMA_28_VERSION,
    SCHEMA_29_HASH,
    SCHEMA_29_VERSION,
    SCHEMA_30_HASH,
    SCHEMA_30_VERSION,
    SCHEMA_31_HASH,
    SCHEMA_31_VERSION,
    SCHEMA_32_HASH,
    SCHEMA_32_VERSION,
    SCHEMA_33_HASH,
    SCHEMA_33_VERSION,
    SCHEMA_34_HASH,
    SCHEMA_34_VERSION,
    SCHEMA_35_HASH,
    SCHEMA_35_VERSION,
    SCHEMA_36_HASH,
    SCHEMA_36_VERSION,
    SCHEMA_37_HASH,
    SCHEMA_37_VERSION,
    SCHEMA_38_HASH,
    SCHEMA_38_VERSION,
    SCHEMA_39_HASH,
    SCHEMA_39_VERSION,
    SCHEMA_40_HASH,
    SCHEMA_40_VERSION,
    SCHEMA_41_HASH,
    SCHEMA_41_VERSION,
    SCHEMA_42_HASH,
    SCHEMA_42_VERSION,
    SchemaLiftError,
    accepted_schema_contracts,
    lift_accepted_inputs,
    lift_for,
    schema_binding_violations,
    verify_lift,
)
from afterworlds.persistence.orm.mechanical import MechanicalProjectionORM
from tests.ingestion.mechanical.conftest import (
    NOW,
    RELEASE_BINDING,
    build_ledger,
    build_representation,
    candidate_of,
)
from tests.ingestion.mechanical.test_aura_and_award_facts import (
    ALL as C25_PAYLOADS,
)
from tests.ingestion.mechanical.test_c28_schema40_facts import (
    SCHEMA_40_ONLY as C28_SCHEMA_40_PAYLOADS,
)
from tests.ingestion.mechanical.test_c29_schema41_facts import (
    SCHEMA_41_ONLY as C29_SCHEMA_41_PAYLOADS,
)
from tests.ingestion.mechanical.test_combat_contributor_facts import (
    ALL as C24_PAYLOADS,
)
from tests.ingestion.mechanical.test_creature_regeneration_facts import (
    ALL as C21_PAYLOADS,
)
from tests.ingestion.mechanical.test_feature_effect_facts import (
    RAGE_CAP,
    RAGE_ENDS_EARLY,
    RAGE_ENTRY,
    RAGE_EXTENSION,
    RAGE_USES,
)
from tests.ingestion.mechanical.test_fighting_style_and_limb_facts import (
    ALL as C26_PAYLOADS,
)
from tests.ingestion.mechanical.test_rage_benefit_and_rest_facts import (
    ALL as C19_PAYLOADS,
)
from tests.ingestion.mechanical.test_reaction_response_facts import (
    ALL as C27_PAYLOADS,
)
from tests.ingestion.mechanical.test_relentless_persistent_rage_facts import (
    ALL as C20_PAYLOADS,
)
from tests.ingestion.mechanical.test_retaliation_and_reroll_facts import (
    ALL as C23_PAYLOADS,
)
from tests.ingestion.mechanical.test_sheet_grant_facts import (
    ALL as C22_PAYLOADS,
)

#: The **legacy specimen**: the committed accepted artifact exactly as it stood
#: before hazards-1 was accepted into it — one batch, reviewed under schema 3,
#: with no schema anchors and no lift evidence. That is the shape this module's
#: scenarios are about, and the Owner's acceptance of hazards-1 legitimately
#: ended it in production, so the specimen is frozen under ``data/`` rather than
#: read out of the oracle directory. Byte-identical to the file this repository
#: committed (Git blob ``42faeca2…``), so every identity pinned below is
#: unchanged.
#:
#: Deliberately **not** in :data:`COMMITTED_ORACLE_DIR`: a second file there
#: claiming one release is exactly what the resolver refuses, and
#: ``test_the_committed_oracle_directory_holds_one_artifact_per_release`` asserts
#: it stays the only one.
LEGACY_PATH = (
    pathlib.Path(__file__).resolve().parent
    / "data"
    / "legacy_conditions_1_unanchored_schema3.json"
)

# ---------------------------------------------------------------------------
# One live exemplar per axis of the delta
# ---------------------------------------------------------------------------

SCHEMA_4_ONLY = [
    pytest.param(EffectTerminationFact(), id="family-effect_termination"),
    pytest.param(
        SizeKeyedQuantityFact(
            quantity=RequiredQuantity.WATER,
            period=TimePeriod.DAY,
            values=(
                SizeQuantity(CreatureSize.TINY, Rational(1, 4), MeasureUnit.GALLON),
            ),
        ),
        id="family-size_keyed_quantity",
    ),
    pytest.param(
        ConditionRemovalRestrictionFact(
            condition=ConditionKind.EXHAUSTION,
            until=Applicability(
                kind=ApplicabilityKind.PHASE, negated=False, phase=Phase.ON_END
            ),
        ),
        id="family-condition_removal_restriction",
    ),
    pytest.param(
        DamageModificationFact(
            direction=DamageModDirection.REDUCE, factor=Rational(1, 2)
        ),
        id="family-damage_modification",
    ),
    pytest.param(
        DerivedQuantityFact(
            base=1, modifier=AbilityScore.CONSTITUTION, unit=TimeUnit.MINUTE
        ),
        id="family-derived_quantity",
    ),
    # Members added to vocabularies schema 3 already had, on fields schema 3
    # already had. No field-keyed rule can see any of these.
    pytest.param(
        Applicability(
            kind=ApplicabilityKind.QUANTITY_THRESHOLD,
            negated=False,
            quantity=TrackedQuantity.CONDITION_LEVEL,
            comparison=Comparison.LESS_THAN,
            value=3,
        ),
        id="member-Comparison.LESS_THAN",
    ),
    pytest.param(
        Applicability(
            kind=ApplicabilityKind.ROLL_OUTCOME,
            negated=False,
            outcome=AutomaticOutcome.SUCCESS,
        ),
        id="member-ApplicabilityKind.ROLL_OUTCOME",
    ),
    pytest.param(
        Applicability(
            kind=ApplicabilityKind.DAMAGE_OUTCOME,
            negated=False,
            damage_outcome=DamageOutcome.ANY_DAMAGE,
        ),
        id="member-DamageOutcome",
    ),
    # Schema 5 refuses this basis on ``ScalingFact`` through the *invariant*
    # contract, which is a different question from *version legality* and is
    # asked by a different function. The exemplar stays as it is because what it
    # has to exercise is the schema-4 vocabulary member, and this is the shape
    # schema 4 admitted it in.
    pytest.param(
        ScalingFact(
            basis=ScalingBasis.DISTANCE_FALLEN,
            threshold=10,
            effect=ScalingEffect.DAMAGE,
            dice_amount=DiceExpression(1, DieSize.D6, 0),
        ),
        id="member-ScalingBasis.DISTANCE_FALLEN",
    ),
    pytest.param(
        DerivedQuantityFact(
            base=1, modifier=AbilityScore.CONSTITUTION, unit=TimeUnit.SECOND
        ),
        id="member-TimeUnit.SECOND",
    ),
    # Vocabularies schema 4 introduced whole.
    pytest.param(
        RollSpec(
            actor=RollActor.SUBJECT,
            context=RollContext.ABILITY_CHECK,
            ability=AbilityScore.DEXTERITY,
            skill=Skill.ACROBATICS,
        ),
        id="member-Skill",
    ),
    pytest.param(
        Recurrence(boundary=RecurrenceBoundary.END_OF_DAY),
        id="member-RecurrenceBoundary",
    ),
    pytest.param(
        EffectTerminationFact(scope=TerminationScope.OWNING_EFFECT),
        id="member-TerminationScope",
    ),
    # The H-8 ownership form.
    pytest.param(
        ReferenceDraft("r", RECORD_OWNED_REFERENCE, "text", "scope", "r2"),
        id="reference_ownership-record_owned",
    ),
]

#: Content schema 3 states perfectly well. The over-refusal control: a manifest
#: that classified a pre-existing member as schema-4-only would fail here.
#: Everything schema 5 introduced, one exemplar per axis of the delta. Two of
#: the three are *fields* rather than vocabulary members, so they are seen by the
#: field registries rather than by the manifest; ``DistanceUnit`` is the one new
#: closed vocabulary and is the manifest row this list has to cover.
SCHEMA_5_ONLY = [
    pytest.param(
        AbilityCheckFact(
            ability=AbilityScore.CONSTITUTION,
            dc_kind=DcKind.FIXED,
            dc_value=10,
            context=RollContext.SAVING_THROW,
        ),
        id="required-AbilityCheckFact.context",
    ),
    pytest.param(
        DamageFact(
            damage_type=DamageType.BLUDGEONING,
            dice=DiceExpression(1, DieSize.D6, 0),
            per=DamageInterval(
                basis=ScalingBasis.DISTANCE_FALLEN, amount=10, unit=DistanceUnit.FOOT
            ),
        ),
        id="field-DamageFact.per+member-DistanceUnit",
    ),
    pytest.param(
        Applicability(
            kind=ApplicabilityKind.CONSUMPTION_THRESHOLD,
            negated=False,
            band=ConsumptionBand(
                quantity=RequiredQuantity.FOOD,
                period=TimePeriod.DAY,
                upper=Rational(1, 2),
            ),
        ),
        id="field-Applicability.band",
    ),
]

SCHEMA_3_LEGAL = [
    pytest.param(
        Applicability(kind=ApplicabilityKind.PHASE, negated=False, phase=Phase.ON_END),
        id="phase-applicability",
    ),
    pytest.param(
        Applicability(
            kind=ApplicabilityKind.QUANTITY_THRESHOLD,
            negated=False,
            quantity=TrackedQuantity.CONDITION_LEVEL,
            comparison=Comparison.REACHES,
            value=3,
        ),
        id="pre-existing-Comparison-member",
    ),
    pytest.param(
        DiceExpression(2, DieSize.D6, 3),
        id="pre-existing-value-object",
    ),
    pytest.param(
        ReferenceDraft("r", "component", "text", "scope", "r2"),
        id="component-owned-reference",
    ),
]


#: One live object per *axis* schema 6 added, for the same reason
#: :data:`SCHEMA_4_ONLY` and :data:`SCHEMA_5_ONLY` exist: the coverage guard
#: below reads the manifest and refuses a vocabulary nothing here demonstrates.
#: Families need no separate entry — every schema-6 family row belongs to the
#: ``fact_family`` group that the schema-4 exemplars already exercise — so what
#: is listed is one carrier per *vocabulary*.
SCHEMA_6_ONLY = [
    pytest.param(
        ActionAllowanceFact(count=1, per=AllowanceScope.TURN, cost=ActionCost.ACTION),
        id="vocabulary-allowance_scope",
    ),
    pytest.param(
        ActionAllowanceFact(
            count=1,
            per=AllowanceScope.OWNING_EFFECT,
            activity=GrantedActivity.ATTACK_ROLL,
        ),
        id="vocabulary-granted_activity",
    ),
    pytest.param(
        EquipmentChangeFact(
            change=EquipmentChange.EQUIP, timing=AttackRelativeTiming.BEFORE
        ),
        id="vocabulary-equipment_change-and-attack_relative_timing",
    ),
    pytest.param(
        MovementAllowanceFact(basis=MovementAllowanceBasis.OWN_SPEED),
        id="vocabulary-movement_allowance_basis",
    ),
    pytest.param(
        MovementInterleaveFact(between=InterleavePoint.REPEATED_ATTACKS),
        id="vocabulary-interleave_point",
    ),
    pytest.param(
        TriggeredResolutionFact(
            timing=ResolutionTiming.IMMEDIATELY_AFTER_TRIGGER, optional=True
        ),
        id="vocabulary-resolution_timing",
    ),
    pytest.param(
        ReactionProvocationFact(
            reaction=TriggeredReaction.OPPORTUNITY_ATTACK, provokes=False
        ),
        id="vocabulary-triggered_reaction",
    ),
    pytest.param(
        SustainedStateRequirementFact(state=SustainedState.CONCENTRATION),
        id="vocabulary-sustained_state",
    ),
    pytest.param(
        ResourceExpenditureFact(resource=ExpendableResource.SPELL_SLOT, expended=False),
        id="vocabulary-expendable_resource",
    ),
    pytest.param(
        ActivationCostEligibilityFact(
            subject=EligibilitySubject.SPELL, cost=ActionCost.ACTION
        ),
        id="vocabulary-eligibility_subject",
    ),
    pytest.param(
        AdvantageFact(
            state=AdvantageState.ADVANTAGE,
            roll=RollSpec(actor=RollActor.ALLY, context=RollContext.ABILITY_CHECK),
            use_limit=BenefitUseLimit.NEXT_QUALIFYING_ROLL,
        ),
        id="vocabulary-roll_actor-and-benefit_use_limit",
    ),
    pytest.param(
        AbilityCheckFact(
            ability=AbilityScore.WISDOM,
            dc_kind=DcKind.RECORDED_CHECK_TOTAL,
            skill=Skill.PERCEPTION,
            against_subject=True,
            context=RollContext.ABILITY_CHECK,
        ),
        id="vocabulary-dc_kind",
    ),
    pytest.param(
        Applicability(
            kind=ApplicabilityKind.OBSCUREMENT,
            obscurement=ObscurementState.HEAVILY_OBSCURED,
        ),
        id="vocabulary-obscurement_state",
    ),
    pytest.param(
        Applicability(kind=ApplicabilityKind.COVER, cover=CoverDegree.TOTAL),
        id="vocabulary-cover_degree",
    ),
    # The nullable-field axis. `Influence`'s forced case: *"you must make an
    # ability check"* whose ability the GM chooses, beside a printed DC. The
    # key is emitted under every contract because it is a schema-1 field, so
    # the payload is complete and only the *value* is one no earlier schema
    # admitted - which is why neither the omission registry nor the
    # required-since one can see it.
    pytest.param(
        AbilityCheckFact(
            ability=None,
            dc_kind=DcKind.FIXED,
            dc_value=15,
            context=RollContext.ABILITY_CHECK,
        ),
        id="nullable_field-ability_check-ability",
    ),
]


#: One live object per axis schema 8 added — a single vocabulary, ``Attitude``,
#: carried by the single family that states it. Schema 7 needed no list of its
#: own: its addition was an :class:`ApplicabilityKind` member whose manifest
#: group the schema-4 exemplars already exercise.
SCHEMA_8_ONLY = [
    pytest.param(
        DefaultAttitudeFact(attitude=Attitude.INDIFFERENT),
        id="vocabulary-attitude",
    ),
]


#: One live object per axis schema 9 added — eleven closed vocabularies carried
#: by the seven families that state them, which between them trip every schema-9
#: manifest group. ``AreaOriginFact`` states all three of its vocabularies at
#: once here deliberately: its two nullable fields are how the class's own
#: placement rules are printed, and a specimen that left them ``None`` would
#: leave two vocabularies with no exemplar while still looking like coverage.
SCHEMA_9_ONLY = [
    pytest.param(
        AreaOriginFact(
            origin=AreaOriginKind.POINT,
            extent=AreaExtentPattern.STRAIGHT_LINES,
            placement=AreaOriginPlacement.CENTER_OF_THE_CIRCULAR_TOP_OR_BOTTOM,
        ),
        id="vocabulary-area_origin_kind-extent_pattern-placement",
    ),
    pytest.param(
        AreaDimensionRequirementFact(
            dimensions=(AreaDimension.RADIUS_OF_THE_BASE, AreaDimension.HEIGHT)
        ),
        id="vocabulary-area_dimension",
    ),
    pytest.param(
        AreaOriginInclusionFact(
            inclusion=AreaOriginInclusion.EXCLUDED_UNLESS_ITS_CREATOR_DECIDES_OTHERWISE
        ),
        id="vocabulary-area_origin_inclusion",
    ),
    pytest.param(
        AreaWidthRelationFact(
            relation=(
                AreaWidthRelation.EQUAL_TO_THAT_POINTS_DISTANCE_FROM_THE_POINT_OF_ORIGIN
            )
        ),
        id="vocabulary-area_width_relation",
    ),
    pytest.param(
        AreaOriginMovementFact(
            suspended_by_any_of=(
                AreaMovementSuspension.INSTANTANEOUS_EFFECT,
                AreaMovementSuspension.STATIONARY_EFFECT,
            )
        ),
        id="vocabulary-area_movement_suspension",
    ),
    pytest.param(
        BlockedLineExclusionFact(
            blocked=BlockedLineQuantifier.ALL_STRAIGHT_LINES_FROM_THE_POINT_OF_ORIGIN,
            blocking_cover=CoverDegree.TOTAL,
        ),
        id="vocabulary-blocked_line_quantifier",
    ),
    pytest.param(
        UnseenOriginRelocationFact(
            placement=UnseenPlacement.AT_AN_UNSEEN_POINT,
            obstruction=InterveningObstruction.BETWEEN_THE_CREATOR_AND_THE_POINT,
            relocated_to=RelocatedOrigin.NEAR_SIDE_OF_THE_OBSTRUCTION,
        ),
        id="vocabulary-unseen_placement-obstruction-relocated_origin",
    ),
]


#: One live object per axis schema 10 added — eight closed vocabularies
#: carried by the five families that state them, plus the one member schema
#: 10 adds to a vocabulary schema 6 already had. ``CoverProvisionFact`` is
#: the specimen that carries ``CoverDegree.HALF``: schema 6 registered
#: ``three_quarters`` and ``total`` and nothing else, so a schema-6 or
#: schema-9 reader must refuse ``half`` even though it recognises the field.
SCHEMA_10_ONLY = [
    pytest.param(
        CoverDefensiveBonusFact(
            degree=CoverDegree.THREE_QUARTERS,
            bonus=5,
            to_defense=CoverDefense.ARMOR_CLASS,
            to_saving_throw=AbilityScore.DEXTERITY,
        ),
        id="vocabulary-cover_defense",
    ),
    pytest.param(
        CoverTargetingProhibitionFact(
            degree=CoverDegree.TOTAL,
            prohibits=TargetingProhibition.DIRECT_TARGETING,
        ),
        id="vocabulary-targeting_prohibition",
    ),
    pytest.param(
        CoverProvisionFact(
            degree=CoverDegree.HALF,
            offered_by=CoverOfferor.ANOTHER_CREATURE_OR_AN_OBJECT,
            coverage=CoverageThreshold.AT_LEAST_HALF,
        ),
        id="vocabulary-cover_offeror-coverage_threshold-cover_degree_half",
    ),
    pytest.param(
        CoverBenefitOriginFact(
            interaction=CoveredInteraction.AN_ATTACK_OR_OTHER_EFFECT,
            requires_origin=BenefitOriginSide.OPPOSITE_SIDE_OF_THE_COVER,
        ),
        id="vocabulary-covered_interaction-benefit_origin_side",
    ),
    pytest.param(
        CoverDegreeSelectionFact(
            selects=CoverDegreeSelection.MOST_PROTECTIVE,
            combination=CoverDegreeCombination.NOT_ADDED_TOGETHER,
        ),
        id="vocabulary-cover_degree_selection-cover_degree_combination",
    ),
]


#: One live object per axis schema 11 added — eleven closed vocabularies
#: carried by the seven families that state them, plus the two shapes that
#: reach structures an earlier schema already had. ``MovementPermissionFact``
#: is the specimen that carries ``MovementMode.JUMP``: ``MovementMode`` is a
#: schema-3 vocabulary and schema 11 registers ``jump`` as its own
#: introduction, so every reader from schema 3 through schema 10 must refuse
#: it on the member alone. ``MovementAllowanceFact`` is the specimen that
#: carries ``window``, an omit-when-empty field registered in
#: ``_POST_SCHEMA_3_FIELDS`` exactly as ``RollSpec.skill`` and ``DamageFact.per``
#: were — no manifest row, and an earlier reader refuses the key.
SCHEMA_11_ONLY = [
    pytest.param(
        SpeedDefinitionFact(
            unit=DistanceUnit.FOOT,
            window=MovementWindow.OWN_TURN,
        ),
        id="vocabulary-movement_window",
    ),
    pytest.param(
        MovementDepletionFact(
            depletes=MovementAllowanceBasis.OWN_SPEED,
            until=(
                MovementDepletionTerminator.ALLOWANCE_USED_UP,
                MovementDepletionTerminator.DONE_MOVING,
            ),
            resolution=MovementDepletionResolution.WHICHEVER_COMES_FIRST,
        ),
        id="vocabulary-movement_depletion_terminator-resolution",
    ),
    pytest.param(
        SpeedSelectionFact(permits=SpeedSelection.SWITCH_DURING_MOVE),
        id="vocabulary-speed_selection",
    ),
    pytest.param(
        SpeedSwitchLimitFact(
            accounting=SpeedSwitchAccounting.SUBTRACT_DISTANCE_ALREADY_MOVED,
            when_nonpositive=SpeedSwitchOutcome.FORBIDS_USING_THE_NEW_SPEED,
        ),
        id="vocabulary-speed_switch_accounting-speed_switch_outcome",
    ),
    pytest.param(
        SpeedChangePropagationFact(
            to=SpeedPropagationScope.EVERY_SPECIAL_SPEED,
            magnitude=SpeedPropagationMagnitude.EQUAL_AMOUNT,
            duration=SpeedPropagationDuration.SAME_DURATION,
        ),
        id="vocabulary-speed_propagation_scope-magnitude-duration",
    ),
    pytest.param(
        SpecialSpeedFact(
            mode=MovementMode.BURROW,
            listing=SpecialSpeedListing.NAMED_IN_A_NON_EXHAUSTIVE_LIST,
        ),
        id="vocabulary-special_speed_listing",
    ),
    pytest.param(
        MovementCompositionFact(composes=MovementComposition.ENTIRE_MOVE),
        id="vocabulary-movement_composition",
    ),
    pytest.param(
        MovementPermissionFact(mode=MovementMode.JUMP),
        id="member-MovementMode.jump",
    ),
    pytest.param(
        MovementAllowanceFact(
            basis=MovementAllowanceBasis.OWN_SPEED,
            window=MovementWindow.OWN_TURN,
        ),
        id="field-MovementAllowanceFact.window",
    ),
]


#: One live object per axis schema 14 added — the two new families carrying the
#: two vocabularies minted with them, plus the shape that reaches a family
#: schema 3 already had. ``AdvantageFact`` is that third specimen: the family is
#: old, ``requires_proficiencies`` is an omit-when-empty field registered in
#: ``_POST_SCHEMA_3_FIELDS``, and the ``ProficiencyKind`` members it carries are
#: registered introductions in their own right, so an earlier reader must refuse
#: it twice over — once on the key and once on each member.
SCHEMA_14_ONLY = [
    pytest.param(
        ProficiencyApplicationFact(
            proficiency=ProficiencyKind.WEAPON,
            roll=RollSpec(actor=RollActor.SUBJECT, context=RollContext.ATTACK_ROLL),
        ),
        id="vocabulary-proficiency_kind",
    ),
    pytest.param(
        ProficiencyBonusOperationLimitFact(
            operation=ProficiencyBonusOperation.MULTIPLY,
            maximum_applications=1,
            precedes=ProficiencyBonusOperation.ADD,
        ),
        id="vocabulary-proficiency_bonus_operation",
    ),
    pytest.param(
        AdvantageFact(
            state=AdvantageState.ADVANTAGE,
            roll=RollSpec(actor=RollActor.SUBJECT, context=RollContext.ABILITY_CHECK),
            requires_proficiencies=(ProficiencyKind.SKILL, ProficiencyKind.TOOL),
        ),
        id="field-AdvantageFact.requires_proficiencies",
    ),
]


#: One live object per axis schema 15 added: the one family, carrying the one
#: vocabulary minted with it. Both members are listed because the family's
#: whole surface *is* the vocabulary -- there is no second field an earlier
#: reader could trip on instead, so if a member went unregistered nothing else
#: in the fact would refuse it.
SCHEMA_15_ONLY = [
    pytest.param(
        ProficiencyBonusUseFact(use=use),
        id=f"vocabulary-proficiency_bonus_use-{use.value}",
    )
    for use in ProficiencyBonusUse
]


#: One live object for the one member schema 16 added. The relationship is the
#: only carrier the kind has, so it is the exemplar: a catalogue member edge an
#: earlier reader could otherwise mistake for containment it never stated.
SCHEMA_16_ONLY = [
    pytest.param(
        RelationshipDraft(
            source_record_key="feat:alert",
            target_record_key="section:feats",
            kind=RelationshipKind.CATALOGUE_MEMBER,
        ),
        id="vocabulary-relationship_kind-catalogue_member",
    )
]

SCHEMA_17_ONLY = [
    pytest.param(
        ReferenceDraft(
            "feat:archery",
            RECORD_OWNED_REFERENCE,
            "Fighting Style feature",
            "scope",
            "class:fighter",
            alternative_label="Fighter",
            situation=ReferenceSituation.ENTERING_CLASS,
            class_record_key="class:fighter",
            minimum_class_level=1,
        ),
        id="vocabulary-reference_situation-entering_class",
    ),
    pytest.param(
        ReferenceDraft(
            "feat:archery",
            RECORD_OWNED_REFERENCE,
            "Fighting Style feature",
            "scope",
            "class:fighter",
            target_component_key="fighting_style",
        ),
        id="field-reference-target_component_key",
    ),
]

#: One live object per value schema 18 added (CRD Issue 2b G1): both families,
#: each carrying every member of the vocabulary minted with it, since the
#: family's whole surface is that vocabulary.
SCHEMA_18_ONLY = [
    *(
        pytest.param(
            WeaponCategoryFact(category=c), id=f"vocabulary-weapon_category-{c.value}"
        )
        for c in WeaponCategory
    ),
    *(
        pytest.param(
            WeaponMasteryFact(mastery=m), id=f"vocabulary-weapon_mastery-{m.value}"
        )
        for m in WeaponMastery
    ),
]

#: Real accepted facts from the recorded CRD Issue 15c successor that together
#: exercise every value schema 19 added: each of its 126 families and each
#: member of the vocabularies minted with them. Three ``EntrySubject`` members
#: C5 states only on unminted prose entries are carried by a real
#: ``check_requirement_removal`` fact with just that field replaced. Generated
#: by ``.claude/review-notes/issue-15c-recording/schema19_exemplars.py``.
SCHEMA_19_ONLY = [
    pytest.param(fact_from_payload(payload), id=f"family-{payload['family']}-{index}")
    for index, payload in enumerate(
        json.loads(
            (pathlib.Path(__file__).parent / "data/schema_19_exemplars.json").read_text(
                encoding="utf-8"
            )
        )
    )
]


#: Schema 20 (CRD Issue 15c C7): one family and no vocabulary. Raw
#: candidate C7's narrowed and unnarrowed rows (equipment.md:1232, :1218).
SCHEMA_20_ONLY = [
    pytest.param(fact_from_payload(p), id=f"ammunition-supply-{i}")
    for i, p in enumerate(
        (
            {
                "family": "ammunition_supply",
                "kind": "bullet",
                "for_weapons": [
                    {
                        "record_key": "equipment.weapons.musket",
                        "component_key": "musket",
                    },
                    {
                        "record_key": "equipment.weapons.pistol",
                        "component_key": "pistol",
                    },
                ],
            },
            {"family": "ammunition_supply", "kind": "arrow", "for_weapons": None},
        )
    )
]


#: Schema 21 (CRD Issue 15c C8): two families and one vocabulary. Raw
#: candidate C8's Allosaurus (animals.md:5), Find Steed's steed
#: (spells.md:2323) and the Find Familiar source choice (spells.md:2290).
SCHEMA_21_ONLY = [
    pytest.param(fact_from_payload(p), id=f"creature-type-{i}")
    for i, p in enumerate(
        (
            {"family": "creature_type", "type": "beast", "type_choice": []},
            {
                "family": "creature_type",
                "type": None,
                "type_choice": ["celestial", "fey", "fiend"],
            },
            {
                "family": "summoned_creature_type",
                "type_choice": ["celestial", "fey", "fiend"],
                "instead_of": "beast",
                "forms": [{"record_key": "animals.bat", "component_key": "bat"}],
            },
        )
    )
]


#: Schema 22 (CRD Issue 15b C9): one family and one value shape. Raw
#: candidate C9's Goblin Warrior Skills entry, and a positively empty one.
SCHEMA_22_ONLY = [
    pytest.param(fact_from_payload(p), id=f"creature-skills-{i}")
    for i, p in enumerate(
        (
            {
                "family": "creature_skills",
                "skills": [{"skill": "stealth", "ability": "dexterity", "bonus": 6}],
            },
            {"family": "creature_skills", "skills": []},
        )
    )
]


#: Schema 23 (#211 M2b3c, raw candidate C10): five fields on the accepted
#: creature_speed family, one exemplar each, as the candidate types them.
SCHEMA_23_ONLY = [
    pytest.param(
        fact_from_payload({"family": "creature_speed", **p}), id=f"creature-speed-{k}"
    )
    for k, p in (
        ("hover", {"mode": "fly", "feet": 90, "hover": True}),
        ("form", {"mode": "walk", "feet": 40, "form": "wolf"}),
        ("variant", {"mode": "fly", "feet": 40, "variant": "wasp"}),
        ("spell-level", {"mode": "fly", "feet": 60, "minimum_spell_level": 4}),
        ("choice", {"mode": "climb", "feet": 20, "gamemaster_choice": True}),
    )
]


#: Schema 24 (CRD Issue 15d C11): the two families, one exemplar of each
#: Initiative shape and each printed turn placement, as the candidate types them.
SCHEMA_24_ONLY = [
    pytest.param(fact_from_payload(p), id=f"schema-24-{i}")
    for i, p in enumerate(
        (
            {"family": "creature_initiative", "modifier": 7, "score": 17},
            {"family": "creature_initiative", "modifier": None, "score": None},
            *(
                {
                    "family": "created_creature_turn",
                    "turn": turn,
                    "controlled_while_ridden": branched,
                    "independent_after_incapacitated_creator": branched,
                }
                for turn, branched in (
                    ("after_creator", False),
                    ("on_creator_turn", False),
                    ("own_roll", False),
                    ("inherits_creator_count", False),
                    ("shares_creator_count", True),
                )
            ),
        )
    )
]


#: Schema 25 (CRD Issue 15d C13): the five Hit Point maximum families, with
#: every member of the three vocabularies minted with them, as the candidate
#: types them.
SCHEMA_25_ONLY = [
    pytest.param(fact_from_payload(p), id=f"schema-25-{i}")
    for i, p in enumerate(
        (
            {"family": "hit_point_die", "die": "d10"},
            *(
                {
                    "family": "class_hit_points",
                    "when": when,
                    "class_key": "classes.fighter",
                    "base": base,
                    "plus_modifier": "constitution",
                }
                for when, base in (("level_1", 10), ("level_gained_fixed", 6))
            ),
            {
                "family": "level_hit_point_gain",
                "roll": "class_hit_point_die",
                "plus_modifier": "constitution",
                "minimum_total": 1,
                "or_fixed_value": True,
            },
            *(
                {
                    "family": "hit_point_maximum_increase",
                    "amount": 1,
                    "per": per,
                    "class_key": None,
                    "modifier": modifier,
                }
                for per, modifier in (
                    ("once", None),
                    ("level_gained", None),
                    ("level_attained_per_modifier_point", "constitution"),
                )
            ),
            {
                "family": "multiclass_hit_points",
                "level_1_hit_points_at_character_level": 1,
            },
        )
    )
]

#: Schema 26 (CRD Issue 15d C14): the one Character Advancement row family,
#: as the candidate types its level 5 row. It mints no vocabulary.
SCHEMA_26_ONLY = [
    pytest.param(
        fact_from_payload(
            {
                "family": "character_advancement_row",
                "level": 5,
                "experience_points": 6500,
                "proficiency_bonus": 3,
            }
        ),
        id="schema-26-0",
    )
]

#: Schema 27 (CRD Issue 15d C15): the two multiclass entry families, as the
#: candidate types the Fighter's row and the rule. They mint no vocabulary.
SCHEMA_27_ONLY = [
    pytest.param(
        fact_from_payload(
            {
                "family": "class_primary_ability",
                "any_of": ["strength", "dexterity"],
                "all_of": [],
            }
        ),
        id="schema-27-0",
    ),
    pytest.param(
        fact_from_payload(
            {
                "family": "multiclass_prerequisite",
                "minimum_score": 13,
                "of_new_class": True,
                "of_current_classes": True,
            }
        ),
        id="schema-27-1",
    ),
]

#: Schema 28 (CRD Issue 15d C16): creature Experience Points, as the candidate
#: types the Adult Red Dragon's line. No vocabulary.
SCHEMA_28_ONLY = [
    pytest.param(
        fact_from_payload(
            {
                "family": "creature_experience_points",
                "experience_points": 18000,
                "in_lair": 20000,
            }
        ),
        id="schema-28-0",
    ),
]

#: Schema 29 (CRD Issue 15d C17): Rage's uses and duration and Primal
#: Knowledge's Strength option, as the candidate types them, and the one
#: vocabulary minted with them (EffectExtensionMeans, on the extension).
SCHEMA_29_ONLY = [
    *(
        pytest.param(fact_from_payload(p), id=f"schema-29-{p['family']}")
        for p in (RAGE_USES, RAGE_ENDS_EARLY, RAGE_EXTENSION, RAGE_CAP)
    ),
    pytest.param(
        fact_from_payload(
            {
                "family": "effect_lasts",
                "duration": {
                    "until": "end_of_turn",
                    "turn": "next",
                    "turn_of": "subject",
                },
            }
        ),
        id="schema-29-0",
    ),
    pytest.param(
        fact_from_payload(
            {
                "family": "check_ability_option",
                "ability": "strength",
                "skills": [
                    "acrobatics",
                    "intimidation",
                    "perception",
                    "stealth",
                    "survival",
                ],
                "while_active": {
                    "record_key": "classes.barbarian.rage",
                    "component_key": "rage",
                },
            }
        ),
        id="schema-29-1",
    ),
]

#: Schema 30 (CRD Issue 15d C18): Rage's entry restriction. No vocabulary.
SCHEMA_30_ONLY = [pytest.param(fact_from_payload(RAGE_ENTRY), id="schema-30-0")]

#: Schema 31 (CRD Issue 15d C19): the rest of Rage and its rests, with the
#: three vocabularies minted for them.
SCHEMA_31_ONLY = [
    pytest.param(fact_from_payload(p), id=f"schema-31-{i}")
    for i, p in enumerate(C19_PAYLOADS)
]

#: Schema 32 (CRD Issue 15d C20): Relentless and Persistent Rage and the Hit
#: Point ceiling, with the two vocabularies minted for them.
SCHEMA_32_ONLY = [
    pytest.param(fact_from_payload(p), id=f"schema-32-{i}")
    for i, p in enumerate(C20_PAYLOADS)
]

#: Schema 33 (CRD Issue 15d C21): the monster Regeneration trait.
SCHEMA_33_ONLY = [
    pytest.param(fact_from_payload(p), id=f"schema-33-{i}")
    for i, p in enumerate(C21_PAYLOADS)
]

#: Schema 34 (CRD Issue 15d C22): a character's sheet grants.
SCHEMA_34_ONLY = [
    pytest.param(fact_from_payload(p), id=f"schema-34-{i}")
    for i, p in enumerate(C22_PAYLOADS)
]

#: Schema 35 (CRD Issue 15d C23): Retaliation, rerolls and the one-die limit.
SCHEMA_35_ONLY = [
    pytest.param(fact_from_payload(p), id=f"schema-35-{i}")
    for i, p in enumerate(C23_PAYLOADS)
]

#: Schema 36 (CRD Issue 15d C24): nine combat contributors.
SCHEMA_36_ONLY = [
    pytest.param(fact_from_payload(p), id=f"schema-36-{i}")
    for i, p in enumerate(C24_PAYLOADS)
]

#: Schema 37 (CRD Issue 15d C25): the Heroic Inspiration award, the
#: Paladin auras and Mindless Rage.
SCHEMA_37_ONLY = [
    pytest.param(fact_from_payload(p), id=f"schema-37-{i}")
    for i, p in enumerate(C25_PAYLOADS)
]

#: Schema 38 (CRD Issue 15d C26): the Fighting Style feats and features,
#: Blessed and Druidic Warrior, and the Troll's Loathsome Limbs.
SCHEMA_38_ONLY = [
    pytest.param(fact_from_payload(p), id=f"schema-38-{i}")
    for i, p in enumerate(C26_PAYLOADS)
]

#: Schema 39 (CRD Issue 15d C27): the Parry Reactions, Burst of Ingenuity
#: and the Marilith's Reactive.
SCHEMA_39_ONLY = [
    pytest.param(fact_from_payload(p), id=f"schema-39-{i}")
    for i, p in enumerate(C27_PAYLOADS)
]

#: Schema 40 (CRD Issue 15d C28): the C28 payloads schema 39 cannot state.
SCHEMA_40_ONLY = [
    pytest.param(fact_from_payload(p), id=f"schema-40-{i}")
    for i, p in enumerate(C28_SCHEMA_40_PAYLOADS)
] + [
    # C28 states these two vocabularies only in its fact-qualifier entries,
    # never in a fact payload; the null-vocabulary manifest rows (schemas
    # 40-41) hid that neither had an exemplar here until schema 42.
    pytest.param(
        Applicability(
            kind=ApplicabilityKind.PERCEPTION,
            perception=PerceptionRelation.TRYING_TO_SEE_INTO_OBSCURED_SPACE,
        ),
        id="vocabulary-perception_relation",
    ),
    pytest.param(
        Applicability(
            kind=ApplicabilityKind.TARGET_ROLE,
            target_role=TargetRole.CONDITION_SOURCE,
        ),
        id="vocabulary-target_role",
    ),
]

#: Schema 41 (CRD Issue 15d C29): Blindsight, Truesight and Darkvision
#: unimpeded by magical Darkness, which schema 40 cannot state.
SCHEMA_41_ONLY = [
    pytest.param(fact_from_payload(p), id=f"schema-41-{i}")
    for i, p in enumerate(C29_SCHEMA_41_PAYLOADS)
]


# ---------------------------------------------------------------------------
# The contract, driven from the manifest rather than from a hand-written list
# ---------------------------------------------------------------------------


def test_every_manifest_row_has_an_exemplar_here() -> None:
    """Coverage guard: the manifest may not name something nothing exercises.

    Non-circular on purpose. It does not re-derive the delta — it asserts that
    each row a human put in the manifest is *demonstrated* by a live object in
    this module, so a schema-5 addition that lands a row without coverage fails
    here instead of being trusted.
    """
    exercised: set[str] = set()
    for param in (
        *SCHEMA_4_ONLY,
        *SCHEMA_5_ONLY,
        *SCHEMA_6_ONLY,
        *SCHEMA_8_ONLY,
        *SCHEMA_9_ONLY,
        *SCHEMA_10_ONLY,
        *SCHEMA_11_ONLY,
        *SCHEMA_14_ONLY,
        *SCHEMA_15_ONLY,
        *SCHEMA_16_ONLY,
        *SCHEMA_17_ONLY,
        *SCHEMA_18_ONLY,
        *SCHEMA_19_ONLY,
        *SCHEMA_20_ONLY,
        *SCHEMA_21_ONLY,
        *SCHEMA_22_ONLY,
        *SCHEMA_24_ONLY,
        *SCHEMA_25_ONLY,
        *SCHEMA_26_ONLY,
        *SCHEMA_27_ONLY,
        *SCHEMA_28_ONLY,
        *SCHEMA_29_ONLY,
        *SCHEMA_30_ONLY,
        *SCHEMA_31_ONLY,
        *SCHEMA_32_ONLY,
        *SCHEMA_33_ONLY,
        *SCHEMA_34_ONLY,
        *SCHEMA_35_ONLY,
        *SCHEMA_36_ONLY,
        *SCHEMA_37_ONLY,
        *SCHEMA_38_ONLY,
        *SCHEMA_39_ONLY,
        *SCHEMA_40_ONLY,
        *SCHEMA_41_ONLY,
    ):
        (obj,) = param.values
        exercised |= _groups_exercised_by(obj)
    assert _MANIFEST_GROUPS - exercised == set(), sorted(_MANIFEST_GROUPS - exercised)


def _group_of(row: dict[str, object]) -> str:
    """The vocabulary or axis a manifest row belongs to.

    Keyed by the row's own rendered vocabulary — the sorted admitted values —
    because that is how the payload identifies one. No class name appears in the
    manifest, deliberately: the schema payload may not depend on anything the
    wire cannot show, and this test reads the payload rather than going around it.
    """
    vocabulary = row["vocabulary"]
    return str(row["kind"]) if vocabulary is None else repr(vocabulary)


_MANIFEST_GROUPS = {_group_of(row) for row in introduction_manifest()}


def _groups_exercised_by(obj: object) -> set[str]:
    """Which manifest groups *obj* actually trips, read from its own findings.

    Grouped rather than per row. A vocabulary is registered whole — all eighteen
    skills, both damage outcomes — and demanding an exemplar per member would be
    eighteen objects proving one rule. What must not happen silently is a
    *vocabulary or axis* landing with no exemplar at all, which is what this
    catches.
    """
    findings = post_schema_3_violations(obj, SCHEMA_3_VERSION)
    return {
        _group_of(row)
        for row in introduction_manifest()
        if any(repr(row["name"]) in f for f in findings)
    }


@pytest.mark.parametrize("obj", SCHEMA_9_ONLY)
def test_schema_8_refuses_every_schema_9_only_type_or_value(obj: object) -> None:
    """The succession areas-of-effect-1 needed, in the direction that makes it one.

    If schema 8 admitted any of these the lift would be decoration: a version
    that can already state the content crosses nothing. Seven families and
    eleven vocabularies are a large addition, so this is asserted per specimen
    rather than once over the set.
    """
    assert post_schema_3_violations(obj, SCHEMA_8_VERSION), obj


@pytest.mark.parametrize("obj", SCHEMA_9_ONLY)
def test_schema_9_admits_what_it_introduced(obj: object) -> None:
    """And the other direction, so the rule is not "refuse everything newer".

    Pinned to ``SCHEMA_9_VERSION`` rather than to live authority now that
    schema 10 exists. Read against the live pair this would keep passing for
    the wrong reason — a later contract admits its predecessor's content —
    and schema 9's own admission would stop being asserted anywhere.
    """
    assert post_schema_3_violations(obj, SCHEMA_9_VERSION) == []


@pytest.mark.parametrize("obj", SCHEMA_8_ONLY)
def test_schema_9_still_admits_every_schema_8_introduction(obj: object) -> None:
    """Schema 9 widened the union; it narrowed nothing schema 8 could state."""
    assert post_schema_3_violations(obj, SCHEMA_9_VERSION) == []


@pytest.mark.parametrize("obj", SCHEMA_10_ONLY)
def test_schema_9_refuses_every_schema_10_only_type_or_value(
    obj: object,
) -> None:
    """The succession cover-1 needs, in the direction that makes it one.

    Schema 9 can already *consume* a degree of cover — ``Applicability.cover``
    and ``BlockedLineExclusionFact.blocking_cover`` both read one — which is
    exactly why this is asserted per specimen rather than assumed. Consuming
    a degree is not defining it, and the third specimen goes further still:
    it carries ``CoverDegree.HALF``, a member of a vocabulary schema 6
    already declared, and schema 9 must refuse it on the member alone.
    """
    assert post_schema_3_violations(obj, SCHEMA_9_VERSION), obj


@pytest.mark.parametrize("obj", SCHEMA_10_ONLY)
def test_schema_10_admits_what_it_introduced(obj: object) -> None:
    """And the other direction, so the rule is not "refuse everything newer".

    Pinned to ``SCHEMA_10_VERSION`` rather than to live authority now that
    schema 11 exists, for the reason schema 9's equivalent was pinned when
    schema 10 arrived: read against the live pair this would keep passing
    because a later contract admits its predecessor's content, and schema
    10's own admission would stop being asserted anywhere.
    """
    assert post_schema_3_violations(obj, SCHEMA_10_VERSION) == []


@pytest.mark.parametrize("obj", SCHEMA_9_ONLY)
def test_schema_10_still_admits_every_schema_9_introduction(
    obj: object,
) -> None:
    """Schema 10 widened the union; it narrowed nothing schema 9 could state."""
    assert post_schema_3_violations(obj, SCHEMA_10_VERSION) == []


@pytest.mark.parametrize("obj", SCHEMA_11_ONLY)
def test_schema_10_refuses_every_schema_11_only_type_or_value(
    obj: object,
) -> None:
    """The succession speed-1 needs, in the direction that makes it one.

    Schema 3 could already *change* a Speed and state a creature's own, and
    schema 6 could measure an allowance by one — which is exactly why this
    is asserted per specimen rather than assumed. The last two go further
    still: one carries ``MovementMode.JUMP``, a member of a vocabulary
    schema 3 already declared, and the other a ``window`` key on a family
    schema 6 already had. Schema 10 must refuse each on the member and the
    key alone, not on the type.
    """
    assert post_schema_3_violations(obj, SCHEMA_10_VERSION), obj


@pytest.mark.parametrize("obj", SCHEMA_11_ONLY)
def test_schema_11_admits_what_it_introduced(obj: object) -> None:
    """And the other direction, so the rule is not "refuse everything newer".

    Pinned to ``SCHEMA_11_VERSION`` rather than to live authority now that
    schema 12 exists, for the reason schema 10's equivalent was pinned when
    schema 11 arrived: read against the live pair this would keep passing
    because a later contract admits its predecessor's content, and schema
    11's own admission would stop being asserted anywhere.
    """
    assert post_schema_3_violations(obj, SCHEMA_11_VERSION) == []


@pytest.mark.parametrize("obj", SCHEMA_10_ONLY)
def test_schema_11_still_admits_every_schema_10_introduction(
    obj: object,
) -> None:
    """Schema 11 widened the union; it narrowed nothing schema 10 could state."""
    assert post_schema_3_violations(obj, SCHEMA_11_VERSION) == []


@pytest.mark.parametrize("obj", [*SCHEMA_10_ONLY, *SCHEMA_11_ONLY])
def test_schema_12_still_admits_every_earlier_introduction(
    obj: object,
) -> None:
    """Schema 12 narrowed nothing.

    There is no ``SCHEMA_12_ONLY`` beside this and that is the claim rather
    than an omission: schema 12 mints no fact family, no vocabulary and no
    vocabulary member, so it has no fact-level introduction for
    ``post_schema_3_violations`` to refuse under an earlier contract. What it
    does add is two draft keys and one nullability, whose refusal under every
    earlier contract is asserted in ``test_schema_12_practical_reliability``
    over the owners that actually carry them.
    """
    assert post_schema_3_violations(obj, REPRESENTATION_SCHEMA_VERSION) == []


@pytest.mark.parametrize("obj", SCHEMA_14_ONLY)
def test_schema_13_refuses_every_schema_14_only_type_or_value(
    obj: object,
) -> None:
    """The succession proficiency-1's typed inputs need, in the refusing direction.

    Schema 13 already states the Proficiency Bonus itself, which is exactly why
    this is asserted per specimen rather than assumed: stating the number is not
    stating where it applies or how often it may be applied. The third specimen
    goes further still — its family is schema 3's, and schema 13 must refuse it
    on the added key and its members alone.
    """
    assert post_schema_3_violations(obj, SCHEMA_13_VERSION), obj


@pytest.mark.parametrize("obj", SCHEMA_14_ONLY)
def test_schema_14_admits_what_it_introduced(obj: object) -> None:
    """And the other direction, so the rule is not "refuse everything newer"."""
    assert post_schema_3_violations(obj, SCHEMA_14_VERSION) == []


@pytest.mark.parametrize("obj", SCHEMA_15_ONLY)
def test_schema_14_refuses_every_schema_15_only_type_or_value(
    obj: object,
) -> None:
    """The succession the two spell uses need, in the refusing direction.

    Schema 14 already states where four proficiency kinds add the bonus, which
    is exactly why this is asserted rather than assumed: stating those four
    pairings is not stating the two uses the same paragraph adds without
    naming a kind.
    """
    assert post_schema_3_violations(obj, SCHEMA_14_VERSION), obj


@pytest.mark.parametrize("obj", SCHEMA_15_ONLY)
def test_schema_15_admits_what_it_introduced(obj: object) -> None:
    """And the other direction, so the rule is not "refuse everything newer"."""
    assert post_schema_3_violations(obj, SCHEMA_15_VERSION) == []


@pytest.mark.parametrize("obj", SCHEMA_14_ONLY)
def test_schema_15_still_admits_every_schema_14_introduction(
    obj: object,
) -> None:
    """A mint admits its predecessor's introductions; it does not replace them."""
    assert post_schema_3_violations(obj, SCHEMA_15_VERSION) == []


@pytest.mark.parametrize("obj", SCHEMA_16_ONLY)
def test_schema_15_refuses_every_schema_16_only_type_or_value(
    obj: object,
) -> None:
    """Schema 15 cannot state catalogue membership, so it may not carry it."""
    assert post_schema_3_violations(obj, SCHEMA_15_VERSION), obj


@pytest.mark.parametrize("obj", SCHEMA_16_ONLY)
def test_schema_16_admits_what_it_introduced(obj: object) -> None:
    """And the other direction, so the rule is not "refuse everything newer"."""
    assert post_schema_3_violations(obj, SCHEMA_16_VERSION) == []


@pytest.mark.parametrize("obj", [*SCHEMA_15_ONLY, *SCHEMA_14_ONLY])
def test_schema_16_still_admits_every_earlier_introduction(obj: object) -> None:
    """A mint admits its predecessors' introductions; it does not replace them."""
    assert post_schema_3_violations(obj, SCHEMA_16_VERSION) == []


@pytest.mark.parametrize("obj", SCHEMA_17_ONLY)
def test_schema_16_refuses_every_schema_17_only_type_or_value(
    obj: object,
) -> None:
    """Schema 16 cannot state a labelled alternative, so it may not carry one."""
    assert post_schema_3_violations(obj, SCHEMA_16_VERSION), obj


@pytest.mark.parametrize("obj", SCHEMA_17_ONLY)
def test_schema_17_admits_what_it_introduced(obj: object) -> None:
    """And the other direction, so the rule is not "refuse everything newer"."""
    assert post_schema_3_violations(obj, SCHEMA_17_VERSION) == []


@pytest.mark.parametrize("obj", [*SCHEMA_16_ONLY, *SCHEMA_15_ONLY])
def test_schema_17_still_admits_every_earlier_introduction(obj: object) -> None:
    """A mint admits its predecessors' introductions; it does not replace them."""
    assert post_schema_3_violations(obj, SCHEMA_17_VERSION) == []


@pytest.mark.parametrize("obj", SCHEMA_18_ONLY)
def test_schema_17_refuses_every_schema_18_only_type_or_value(
    obj: object,
) -> None:
    """Schema 17 cannot state a weapon's category or mastery as a fact."""
    assert post_schema_3_violations(obj, SCHEMA_17_VERSION), obj


@pytest.mark.parametrize("obj", SCHEMA_18_ONLY)
def test_schema_18_admits_what_it_introduced(obj: object) -> None:
    """And the other direction, so the rule is not "refuse everything newer"."""
    assert post_schema_3_violations(obj, SCHEMA_18_VERSION) == []


@pytest.mark.parametrize("obj", [*SCHEMA_17_ONLY, *SCHEMA_16_ONLY, *SCHEMA_15_ONLY])
def test_schema_18_still_admits_every_earlier_introduction(obj: object) -> None:
    """A mint admits its predecessors' introductions; it does not replace them."""
    assert post_schema_3_violations(obj, SCHEMA_18_VERSION) == []


@pytest.mark.parametrize("obj", SCHEMA_19_ONLY)
def test_schema_18_refuses_every_schema_19_only_type_or_value(
    obj: object,
) -> None:
    """Schema 18 cannot state the bounded-d20 source contract (CRD Issue 15c)."""
    assert post_schema_3_violations(obj, SCHEMA_18_VERSION), obj


@pytest.mark.parametrize("obj", SCHEMA_19_ONLY)
def test_schema_19_admits_what_it_introduced(obj: object) -> None:
    """And the other direction, so the rule is not "refuse everything newer"."""
    assert post_schema_3_violations(obj, SCHEMA_19_VERSION) == []


@pytest.mark.parametrize(
    "obj", [*SCHEMA_18_ONLY, *SCHEMA_17_ONLY, *SCHEMA_16_ONLY, *SCHEMA_15_ONLY]
)
def test_schema_19_still_admits_every_earlier_introduction(obj: object) -> None:
    """A mint admits its predecessors' introductions; it does not replace them."""
    assert post_schema_3_violations(obj, SCHEMA_19_VERSION) == []


@pytest.mark.parametrize("obj", SCHEMA_20_ONLY)
def test_schema_19_refuses_every_schema_20_only_family(obj: object) -> None:
    """Schema 19 cannot state an ammunition supply (CRD Issue 15c C7)."""
    assert post_schema_3_violations(obj, SCHEMA_19_VERSION), obj


@pytest.mark.parametrize("obj", [*SCHEMA_20_ONLY, *SCHEMA_19_ONLY, *SCHEMA_18_ONLY])
def test_schema_20_admits_what_it_and_its_predecessors_introduced(obj: object) -> None:
    assert post_schema_3_violations(obj, SCHEMA_20_VERSION) == []


@pytest.mark.parametrize("obj", SCHEMA_21_ONLY)
def test_schema_20_refuses_every_schema_21_only_family(obj: object) -> None:
    """Schema 20 cannot state a creature type (CRD Issue 15c C8)."""
    assert post_schema_3_violations(obj, SCHEMA_20_VERSION), obj


@pytest.mark.parametrize("obj", [*SCHEMA_21_ONLY, *SCHEMA_20_ONLY, *SCHEMA_19_ONLY])
def test_schema_21_admits_what_it_and_its_predecessors_introduced(obj: object) -> None:
    assert post_schema_3_violations(obj, SCHEMA_21_VERSION) == []


@pytest.mark.parametrize("obj", SCHEMA_22_ONLY)
def test_schema_21_refuses_every_schema_22_only_family(obj: object) -> None:
    """Schema 21 cannot state a creature's Skills entry (CRD Issue 15b C9)."""
    assert post_schema_3_violations(obj, SCHEMA_21_VERSION), obj


@pytest.mark.parametrize("obj", [*SCHEMA_22_ONLY, *SCHEMA_21_ONLY, *SCHEMA_20_ONLY])
def test_schema_22_admits_what_it_and_its_predecessors_introduced(obj: object) -> None:
    assert post_schema_3_violations(obj, SCHEMA_22_VERSION) == []


@pytest.mark.parametrize("obj", SCHEMA_23_ONLY)
def test_schema_22_refuses_every_schema_23_only_field(obj: object) -> None:
    """Schema 22 cannot state hover or a condition on a creature speed (#211)."""
    assert post_schema_3_violations(obj, SCHEMA_22_VERSION), obj


@pytest.mark.parametrize("obj", [*SCHEMA_23_ONLY, *SCHEMA_22_ONLY, *SCHEMA_21_ONLY])
def test_schema_23_admits_what_it_and_its_predecessors_introduced(obj: object) -> None:
    assert post_schema_3_violations(obj, SCHEMA_23_VERSION) == []


@pytest.mark.parametrize("obj", SCHEMA_24_ONLY)
def test_schema_23_refuses_every_schema_24_only_family(obj: object) -> None:
    """Schema 23 cannot state a creature's Initiative or a created creature's
    turn placement (CRD Issue 15d C11)."""
    assert post_schema_3_violations(obj, SCHEMA_23_VERSION), obj


@pytest.mark.parametrize("obj", [*SCHEMA_24_ONLY, *SCHEMA_23_ONLY, *SCHEMA_22_ONLY])
def test_schema_24_admits_what_it_and_its_predecessors_introduced(obj: object) -> None:
    assert post_schema_3_violations(obj, SCHEMA_24_VERSION) == []


@pytest.mark.parametrize("obj", SCHEMA_25_ONLY)
def test_schema_24_refuses_every_schema_25_only_family(obj: object) -> None:
    """Schema 24 cannot state any rule for a character's Hit Point maximum
    (CRD Issue 15d C13)."""
    assert post_schema_3_violations(obj, SCHEMA_24_VERSION), obj


@pytest.mark.parametrize("obj", [*SCHEMA_25_ONLY, *SCHEMA_24_ONLY, *SCHEMA_23_ONLY])
def test_schema_25_admits_what_it_and_its_predecessors_introduced(obj: object) -> None:
    assert post_schema_3_violations(obj, SCHEMA_25_VERSION) == []


@pytest.mark.parametrize("obj", SCHEMA_26_ONLY)
def test_schema_25_refuses_the_schema_26_only_family(obj: object) -> None:
    """Schema 25 cannot state a Character Advancement row (CRD Issue 15d C14)."""
    assert post_schema_3_violations(obj, SCHEMA_25_VERSION), obj


@pytest.mark.parametrize("obj", [*SCHEMA_26_ONLY, *SCHEMA_25_ONLY, *SCHEMA_24_ONLY])
def test_schema_26_admits_what_it_and_its_predecessors_introduced(obj: object) -> None:
    assert post_schema_3_violations(obj, SCHEMA_26_VERSION) == []


@pytest.mark.parametrize("obj", SCHEMA_27_ONLY)
def test_schema_26_refuses_the_schema_27_only_families(obj: object) -> None:
    """Schema 26 cannot state a primary ability or the multiclass rule (CRD
    Issue 15d C15)."""
    assert post_schema_3_violations(obj, SCHEMA_26_VERSION), obj


@pytest.mark.parametrize("obj", [*SCHEMA_27_ONLY, *SCHEMA_26_ONLY, *SCHEMA_25_ONLY])
def test_schema_27_admits_what_it_and_its_predecessors_introduced(obj: object) -> None:
    assert post_schema_3_violations(obj, SCHEMA_27_VERSION) == []


@pytest.mark.parametrize("obj", SCHEMA_28_ONLY)
def test_schema_27_refuses_the_schema_28_only_family(obj: object) -> None:
    """Schema 27 cannot state a creature's printed XP (CRD Issue 15d C16)."""
    assert post_schema_3_violations(obj, SCHEMA_27_VERSION), obj


@pytest.mark.parametrize("obj", [*SCHEMA_28_ONLY, *SCHEMA_27_ONLY, *SCHEMA_26_ONLY])
def test_schema_28_admits_what_it_and_its_predecessors_introduced(obj: object) -> None:
    assert post_schema_3_violations(obj, SCHEMA_28_VERSION) == []


@pytest.mark.parametrize("obj", SCHEMA_29_ONLY)
def test_schema_28_refuses_the_schema_29_only_families(obj: object) -> None:
    """Schema 28 cannot state Rage's uses or duration or Primal Knowledge's
    option (CRD Issue 15d C17)."""
    assert post_schema_3_violations(obj, SCHEMA_28_VERSION), obj


@pytest.mark.parametrize("obj", [*SCHEMA_29_ONLY, *SCHEMA_28_ONLY, *SCHEMA_27_ONLY])
def test_schema_29_admits_what_it_and_its_predecessors_introduced(obj: object) -> None:
    assert post_schema_3_violations(obj, SCHEMA_29_VERSION) == []


@pytest.mark.parametrize("obj", SCHEMA_30_ONLY)
def test_schema_29_refuses_the_schema_30_only_family(obj: object) -> None:
    """Schema 29, the approved C17 contract, cannot state Rage's entry
    restriction (CRD Issue 15d C18)."""
    assert post_schema_3_violations(obj, SCHEMA_29_VERSION), obj


@pytest.mark.parametrize("obj", SCHEMA_31_ONLY)
def test_schema_30_refuses_the_schema_31_only_families(obj: object) -> None:
    """Schema 30, the recorded C18 contract, cannot state the rest of Rage
    or its rests (CRD Issue 15d C19)."""
    assert post_schema_3_violations(obj, SCHEMA_30_VERSION), obj


@pytest.mark.parametrize("obj", [*SCHEMA_31_ONLY, *SCHEMA_30_ONLY, *SCHEMA_29_ONLY])
def test_schema_31_admits_what_it_and_its_predecessors_introduced(obj: object) -> None:
    assert post_schema_3_violations(obj, SCHEMA_31_VERSION) == []


@pytest.mark.parametrize("obj", SCHEMA_32_ONLY)
def test_schema_31_refuses_the_schema_32_only_families(obj: object) -> None:
    """Schema 31, the recorded C19 contract, cannot state Relentless or
    Persistent Rage or the Hit Point ceiling (CRD Issue 15d C20)."""
    assert post_schema_3_violations(obj, SCHEMA_31_VERSION), obj


@pytest.mark.parametrize("obj", [*SCHEMA_32_ONLY, *SCHEMA_31_ONLY, *SCHEMA_30_ONLY])
def test_schema_32_admits_what_it_and_its_predecessors_introduced(obj: object) -> None:
    assert post_schema_3_violations(obj, SCHEMA_32_VERSION) == []


@pytest.mark.parametrize("obj", SCHEMA_33_ONLY)
def test_schema_32_refuses_the_schema_33_only_family(obj: object) -> None:
    """Schema 32, the recorded C20 contract, cannot state Regeneration (CRD
    Issue 15d C21)."""
    assert post_schema_3_violations(obj, SCHEMA_32_VERSION), obj


@pytest.mark.parametrize("obj", [*SCHEMA_33_ONLY, *SCHEMA_32_ONLY, *SCHEMA_31_ONLY])
def test_schema_33_admits_what_it_and_its_predecessors_introduced(obj: object) -> None:
    assert post_schema_3_violations(obj, SCHEMA_33_VERSION) == []


@pytest.mark.parametrize("obj", SCHEMA_34_ONLY)
def test_schema_33_refuses_the_schema_34_only_families(obj: object) -> None:
    """Schema 33, the recorded C21 contract, cannot state a sheet grant (CRD
    Issue 15d C22)."""
    assert post_schema_3_violations(obj, SCHEMA_33_VERSION), obj


@pytest.mark.parametrize("obj", [*SCHEMA_34_ONLY, *SCHEMA_33_ONLY, *SCHEMA_32_ONLY])
def test_schema_34_admits_what_it_and_its_predecessors_introduced(obj: object) -> None:
    assert post_schema_3_violations(obj, SCHEMA_34_VERSION) == []


@pytest.mark.parametrize("obj", SCHEMA_35_ONLY)
def test_schema_34_refuses_the_schema_35_only_families(obj: object) -> None:
    """Schema 34, the recorded C22 contract, cannot state Retaliation's trigger,
    a reroll, the one-die limit or spending Heroic Inspiration (CRD Issue 15d
    C23)."""
    assert post_schema_3_violations(obj, SCHEMA_34_VERSION), obj


@pytest.mark.parametrize("obj", [*SCHEMA_35_ONLY, *SCHEMA_34_ONLY, *SCHEMA_33_ONLY])
def test_schema_35_admits_what_it_and_its_predecessors_introduced(obj: object) -> None:
    assert post_schema_3_violations(obj, SCHEMA_35_VERSION) == []


@pytest.mark.parametrize("obj", SCHEMA_36_ONLY)
def test_schema_35_refuses_the_schema_36_only_families(obj: object) -> None:
    """Schema 35, the recorded C23 contract, cannot state the nine combat
    contributors' new families (CRD Issue 15d C24)."""
    assert post_schema_3_violations(obj, SCHEMA_35_VERSION), obj


@pytest.mark.parametrize("obj", [*SCHEMA_36_ONLY, *SCHEMA_35_ONLY, *SCHEMA_34_ONLY])
def test_schema_36_admits_what_it_and_its_predecessors_introduced(obj: object) -> None:
    assert post_schema_3_violations(obj, SCHEMA_36_VERSION) == []


@pytest.mark.parametrize("obj", SCHEMA_37_ONLY)
def test_schema_36_refuses_the_schema_37_only_families(obj: object) -> None:
    """Schema 36, the recorded C24 contract, cannot state the award, the
    auras or Mindless Rage's immunity (CRD Issue 15d C25)."""
    assert post_schema_3_violations(obj, SCHEMA_36_VERSION), obj


@pytest.mark.parametrize("obj", [*SCHEMA_37_ONLY, *SCHEMA_36_ONLY, *SCHEMA_35_ONLY])
def test_schema_37_admits_what_it_and_its_predecessors_introduced(obj: object) -> None:
    assert post_schema_3_violations(obj, SCHEMA_37_VERSION) == []


@pytest.mark.parametrize("obj", SCHEMA_38_ONLY)
def test_schema_37_refuses_the_schema_38_only_families(obj: object) -> None:
    """Schema 37, the recorded C25 contract, cannot state the Fighting Style
    families or Loathsome Limbs (CRD Issue 15d C26)."""
    assert post_schema_3_violations(obj, SCHEMA_37_VERSION), obj


@pytest.mark.parametrize("obj", [*SCHEMA_38_ONLY, *SCHEMA_37_ONLY, *SCHEMA_36_ONLY])
def test_schema_38_admits_what_it_and_its_predecessors_introduced(obj: object) -> None:
    assert post_schema_3_violations(obj, SCHEMA_38_VERSION) == []


@pytest.mark.parametrize("obj", SCHEMA_39_ONLY)
def test_schema_38_refuses_the_schema_39_only_families(obj: object) -> None:
    """Schema 38, the recorded C26 contract, cannot state the Parry, Burst
    of Ingenuity or Reactive families (CRD Issue 15d C27)."""
    assert post_schema_3_violations(obj, SCHEMA_38_VERSION), obj


@pytest.mark.parametrize("obj", [*SCHEMA_39_ONLY, *SCHEMA_38_ONLY, *SCHEMA_37_ONLY])
def test_schema_39_admits_what_it_and_its_predecessors_introduced(obj: object) -> None:
    assert post_schema_3_violations(obj, SCHEMA_39_VERSION) == []


@pytest.mark.parametrize("obj", SCHEMA_40_ONLY)
def test_schema_39_refuses_the_schema_40_only_families(obj: object) -> None:
    """Schema 39, the recorded C27 contract, cannot state what C28 types
    under schema 40 (CRD Issue 15d C28)."""
    assert post_schema_3_violations(obj, SCHEMA_39_VERSION), obj


@pytest.mark.parametrize("obj", [*SCHEMA_40_ONLY, *SCHEMA_39_ONLY, *SCHEMA_38_ONLY])
def test_schema_40_admits_what_it_and_its_predecessors_introduced(obj: object) -> None:
    assert post_schema_3_violations(obj, SCHEMA_40_VERSION) == []


@pytest.mark.parametrize("obj", SCHEMA_41_ONLY)
def test_schema_40_refuses_the_schema_41_only_senses(obj: object) -> None:
    """Schema 40, the recorded C28 contract, cannot state what C29 types
    under schema 41 (CRD Issue 15d C29)."""
    assert post_schema_3_violations(obj, SCHEMA_40_VERSION), obj


@pytest.mark.parametrize("obj", [*SCHEMA_41_ONLY, *SCHEMA_40_ONLY, *SCHEMA_39_ONLY])
def test_schema_41_admits_what_it_and_its_predecessors_introduced(obj: object) -> None:
    assert post_schema_3_violations(obj, SCHEMA_41_VERSION) == []


@pytest.mark.parametrize("obj", [*SCHEMA_41_ONLY, *SCHEMA_40_ONLY, *SCHEMA_39_ONLY])
def test_schema_42_admits_what_schema_41_admits(obj: object) -> None:
    """Schema 42 (CRD Issue 15d C30) admits nothing new and refuses nothing
    schema 41 admitted: it corrects only the introduction manifest."""
    assert post_schema_3_violations(obj, SCHEMA_42_VERSION) == []


@pytest.mark.parametrize("obj", [*SCHEMA_30_ONLY, *SCHEMA_29_ONLY, *SCHEMA_28_ONLY])
def test_schema_30_admits_what_it_and_its_predecessors_introduced(obj: object) -> None:
    assert post_schema_3_violations(obj, SCHEMA_30_VERSION) == []


def test_schema_16_leaves_every_pre_existing_relationship_kind_readable() -> None:
    """The mint adds one kind; ``scoped_within`` and the rest keep their contract."""
    for kind in RelationshipKind:
        if kind is RelationshipKind.CATALOGUE_MEMBER:
            continue
        edge = RelationshipDraft("a", "b", kind)
        assert post_schema_3_violations(edge, SCHEMA_15_VERSION) == [], kind


@pytest.mark.parametrize("obj", SCHEMA_8_ONLY)
def test_schema_7_refuses_every_schema_8_only_type_or_value(obj: object) -> None:
    """The succession attitudes-1 needed, in the direction that makes it one.

    If schema 7 admitted this the lift would be decoration: a version that can
    already state the content crosses nothing.
    """
    assert post_schema_3_violations(obj, SCHEMA_7_VERSION), obj


@pytest.mark.parametrize("obj", SCHEMA_8_ONLY)
def test_schema_8_admits_what_it_introduced(obj: object) -> None:
    """And the other direction, so the rule is not "refuse everything newer"."""
    assert post_schema_3_violations(obj, SCHEMA_8_VERSION) == []


@pytest.mark.parametrize("obj", SCHEMA_5_ONLY)
def test_schema_4_refuses_every_schema_5_only_type_or_value(obj: object) -> None:
    """The same delta one succession later: schema 4 cannot state schema 5."""
    assert post_schema_3_violations(obj, SCHEMA_4_VERSION), obj


@pytest.mark.parametrize("obj", SCHEMA_5_ONLY)
def test_schema_5_admits_what_it_introduced(obj: object) -> None:
    """And the other direction, so the rule is not "refuse everything newer"."""
    assert post_schema_3_violations(obj, SCHEMA_5_VERSION) == []


@pytest.mark.parametrize("obj", SCHEMA_4_ONLY)
def test_schema_5_still_admits_every_schema_4_introduction(obj: object) -> None:
    """A later contract states its predecessor's admissions as well as its own."""
    assert post_schema_3_violations(obj, SCHEMA_5_VERSION) == []


@pytest.mark.parametrize("obj", SCHEMA_4_ONLY)
def test_schema_3_refuses_every_schema_4_only_type_or_value(obj: object) -> None:
    """Every axis of the delta: families, widened vocabularies, ownership."""
    assert post_schema_3_violations(obj, SCHEMA_3_VERSION), obj


@pytest.mark.parametrize("obj", SCHEMA_4_ONLY)
def test_schema_4_admits_what_it_introduced(obj: object) -> None:
    """The other direction, so the rule is not simply "refuse everything"."""
    assert post_schema_3_violations(obj, SCHEMA_4_VERSION) == []


@pytest.mark.parametrize("obj", SCHEMA_3_LEGAL)
def test_legal_schema_3_content_is_not_over_refused(obj: object) -> None:
    """The over-refusal control.

    A member of a pre-existing vocabulary misclassified as schema-4-only would
    refuse content the earlier reviewer genuinely accepted.
    """
    assert post_schema_3_violations(obj, SCHEMA_3_VERSION) == []


def test_the_committed_oracle_is_legal_under_the_schema_it_declares() -> None:
    """The discriminating test.

    The committed artifact *is* accepted schema-3 content. Any finding here
    means the manifest over-classifies something, and the artifact — which no
    longer moves and cannot be edited — would be the thing it accused.
    """
    oracle = load_oracle(LEGACY_PATH)
    assert post_schema_3_violations(oracle.representation, SCHEMA_3_VERSION) == []


# ---------------------------------------------------------------------------
# The seams
# ---------------------------------------------------------------------------


def test_verify_lift_refuses_a_restamped_prior(bounded_prior=None) -> None:  # type: ignore[no-untyped-def]
    """The seam the defect actually reached.

    A schema-3 prior carrying a schema-4-only family serializes identically
    under both requested versions, so byte-identity would "prove" it survived
    unchanged. The legality step runs first and refuses it as the restamp it is.
    """
    oracle = load_oracle(LEGACY_PATH)
    tampered = replace(
        oracle.representation,
        components=(
            replace(
                oracle.representation.components[0],
                facts=(EffectTerminationFact(),),
            ),
            *oracle.representation.components[1:],
        ),
    )
    lift = lift_for(
        (SCHEMA_3_VERSION, SCHEMA_3_HASH), (SCHEMA_4_VERSION, SCHEMA_4_HASH)
    )
    with pytest.raises(SchemaLiftError) as raised:
        verify_lift(lift, tampered)
    assert "not accepted under the schema it names" in str(raised.value)


#: A leaf the committed artifact never touched, so every probe scope is disjoint.
_PROBE_LEAF = "leaf-acceptance-legality"
_PROBE_SPAN = derive_span_id(_PROBE_LEAF, 0, 28)
_PROBE_RECORD = "hazard.acceptance-legality"

#: Content schema 3 states, and content only schema 4 can state.
_CLEAN = ConditionLevelFact(
    condition=ConditionKind.EXHAUSTION, direction=LevelDirection.GAIN, amount=1
)
_SCHEMA_4_ONLY = EffectTerminationFact()


def _probe_proposal(fact: object, version: str, schema_hash: str, prior):  # type: ignore[no-untyped-def]
    """A minimal well-formed proposal over a span the prior never saw."""
    span = SemanticSpan(
        span_id=_PROBE_SPAN,
        leaf_id=_PROBE_LEAF,
        char_start=0,
        char_end=28,
        disposition=SemanticDisposition.SUBSTANTIVE,
        review_state=ReviewState.PROPOSED,
    )
    representation = RepresentationDraft(
        records=(
            RecordDraft(semantic_key=_PROBE_RECORD, kind=RecordKind.GLOSSARY_RULE),
        ),
        components=(
            ComponentDraft(
                record_key=_PROBE_RECORD,
                semantic_key="accrual",
                handling=ComponentHandling.STRUCTURED,
                facts=(fact,),  # type: ignore[arg-type]
            ),
        ),
        prose_bindings=(),
        relationships=(),
        references=(),
        provenance=(),
    )
    return MechanicalProposal(
        binding=prior.oracle.binding,
        policy_version=prior.oracle.policy_version,
        policy_hash=prior.oracle.policy_hash,
        schema_version=version,
        schema_hash=schema_hash,
        proposed_spans=(
            ProposedSpan(span=span, origin="legality-probe", rationale="probe"),
        ),
        proposed_representation=representation,
        proposal_origin="test_schema_version_legality",
    )


def _accept(fact: object, version: str, schema_hash: str, *, with_prior: bool):  # type: ignore[no-untyped-def]
    prior = load_accepted_inputs(LEGACY_PATH)
    return accept_proposal(
        _probe_proposal(fact, version, schema_hash, prior),
        batch_id="legality-probe-1",
        rule="the probe span",
        resolved_scope=(_PROBE_SPAN,),
        reviewer="Test",
        accepted_at="2026-08-28T00:00:00Z",
        prior=prior if with_prior else None,
    )


#: The three acceptance branches, named by which path through ``accept_proposal``
#: they take. Legality was previously checked only inside ``verify_lift`` — on
#: the *prior* — so the first two had no check at all and the third checked the
#: wrong half.
_BRANCHES = [
    pytest.param(SCHEMA_3_VERSION, SCHEMA_3_HASH, False, id="no-prior"),
    pytest.param(SCHEMA_3_VERSION, SCHEMA_3_HASH, True, id="equal-schema-prior"),
    pytest.param(SCHEMA_4_VERSION, SCHEMA_4_HASH, True, id="registered-lift-prior"),
]


@pytest.mark.parametrize(("version", "schema_hash", "with_prior"), _BRANCHES)
def test_every_acceptance_branch_accepts_content_its_schema_can_state(
    version: str, schema_hash: str, with_prior: bool
) -> None:
    """The over-refusal control, and the one the new guard could plausibly break.

    A guard that refused here would block honest acceptance outright, which is a
    worse failure than the one it was added to fix.
    """
    fact = _CLEAN if version == SCHEMA_3_VERSION else _SCHEMA_4_ONLY
    result = _accept(fact, version, schema_hash, with_prior=with_prior)
    assert any(b.batch_id == "legality-probe-1" for b in result.batches)


@pytest.mark.parametrize(("version", "schema_hash", "with_prior"), _BRANCHES)
def test_no_acceptance_branch_admits_meaning_its_schema_cannot_state(
    version: str, schema_hash: str, with_prior: bool
) -> None:
    """The defect, closed on every branch rather than only where a lift runs.

    A schema-3 proposal carrying a schema-4-only family was previously accepted
    with ``lifts == ()`` on two of these three paths, producing accepted
    authority its own declaration cannot state — and that a later lift would
    then refuse, stranding it.

    The schema-4 branch is included deliberately even though it cannot fail this
    way today: it is the branch a future succession would extend, and a guard
    that ran only on the older paths would rot the moment schema 5 exists.
    """
    if version == SCHEMA_4_VERSION:
        # Nothing is schema-5-only yet, so this branch's negative case is that
        # the *prior* half is checked too — the half ``verify_lift`` owns.
        assert _accept(
            _SCHEMA_4_ONLY, version, schema_hash, with_prior=with_prior
        ).lifts
        return
    with pytest.raises(AcceptanceError) as raised:
        _accept(_SCHEMA_4_ONLY, version, schema_hash, with_prior=with_prior)
    assert "was not built under the schema it names" in str(raised.value)


def test_the_refusal_names_the_family_rather_than_the_field() -> None:
    """The message has to say what is wrong, not merely that something is."""
    with pytest.raises(AcceptanceError) as raised:
        _accept(_SCHEMA_4_ONLY, SCHEMA_3_VERSION, SCHEMA_3_HASH, with_prior=True)
    message = str(raised.value)
    assert FactFamily.EFFECT_TERMINATION.value in message
    assert SCHEMA_4_VERSION in message


def test_serialization_refuses_the_h8_ownership_under_schema_3() -> None:
    """The serialization seam, for the one axis that has one of its own."""
    from tests.ingestion.mechanical.conftest import build_representation

    base = build_representation()
    draft = replace(
        base,
        references=(
            ReferenceDraft(
                "spell:wish", RECORD_OWNED_REFERENCE, "t", "s", "spell:wish"
            ),
        ),
    )
    with pytest.raises(LegacySchemaPayloadError):
        representation_payload(draft, schema_version=SCHEMA_3_VERSION)


# ---------------------------------------------------------------------------
# Identity binding
# ---------------------------------------------------------------------------


def test_the_manifest_is_carried_inside_the_schema_identity() -> None:
    """What makes the contract unloosenable without invalidating the lift.

    Asserted against the *registry* rather than against a version literal, so
    the property survives a succession: whatever schema this build declares,
    its hash is the destination of a registered lift, and dropping a manifest
    row would move that hash and strand the transition.
    """
    payload = representation_schema_payload()
    assert payload["introductions"] == introduction_manifest()
    from afterworlds.ingestion.mechanical.schema_lift import SCHEMA_LIFTS

    live = (REPRESENTATION_SCHEMA_VERSION, representation_schema_hash())
    assert live in {(li.to_version, li.to_hash) for li in SCHEMA_LIFTS.values()}


def test_dropping_a_manifest_row_moves_the_hash_and_breaks_the_pin() -> None:
    """Loosening the contract invalidates the registered lift, by construction.

    Simulated on the payload rather than by mutating module state: the property
    under test is that the hash *covers* the manifest, and a payload missing a
    row hashes differently — so the destination pin no longer matches and
    ``lift_for`` refuses the transition.
    """
    from afterworlds.ingestion.corpus.hashing import sha256_hex

    full = representation_schema_payload()
    loosened = {
        **full,
        "introductions": [
            row
            for row in introduction_manifest()
            if row["name"] != FactFamily.EFFECT_TERMINATION.value
        ],
    }
    assert canonical_bytes(full) != canonical_bytes(loosened)
    assert sha256_hex(canonical_bytes(loosened)) != SCHEMA_4_HASH


def test_the_schema_3_source_pin_is_unmoved() -> None:
    """Re-pinning the destination may never touch the source.

    The source pin names the contract a reviewer actually accepted. Rewriting it
    would silently re-authorize a transition nobody reviewed, which is the exact
    restamp this module exists to refuse.
    """
    assert (
        SCHEMA_3_HASH
        == "43ed330d3b3630d37ed92122fd87cc2c170863bab4465e53c727f1b8c6b86e05"  # noqa: E501  # pragma: allowlist secret
    )


# ---------------------------------------------------------------------------
# Round 4 — the invariant at every ingress, not only where the schema changes
# ---------------------------------------------------------------------------
#
# ``load_accepted_inputs`` reconstructed accepted authority from committed bytes
# and never asked whether that content was legal under the schema the file
# declares. With no lift evidence ``lift_chain_violations`` had nothing to
# object to, so a schema-3 artifact carrying an ``EffectTerminationFact`` — with
# its obligations reconciled, because obligations are derived from the same
# content — became committed accepted authority.
#
# Every case below runs through the real loader on the real committed artifact,
# tampered one field at a time. Each of them loaded clean before this round.


def _tampered(mutate) -> dict:  # type: ignore[no-untyped-def, type-arg]
    """The committed artifact payload with exactly one thing changed."""
    raw = copy.deepcopy(json.loads(LEGACY_PATH.read_text(encoding="utf-8")))
    mutate(raw)
    return raw


def _smuggle_a_schema_4_family(raw: dict) -> None:  # type: ignore[type-arg]
    """A family schema 3 never had, *and* the obligation that reconciles it.

    The obligation edit is the point: obligations are derived from the accepted
    representation, so an artifact that adds a family and updates its record
    obligation to match is internally consistent everywhere except in what its
    declared schema is allowed to state.
    """
    component = next(
        c
        for c in raw["representation"]["components"]
        if c["semantic_key"] == "exhaustion_levels"
    )
    component["facts"].append(
        {
            "family": FactFamily.EFFECT_TERMINATION.value,
            "scope": TerminationScope.OWNING_EFFECT.value,
        }
    )
    obligation = next(
        o for o in raw["obligations"] if o["record_key"] == "condition.exhaustion"
    )
    obligation["structured_fact_families"] = sorted(
        set(obligation["structured_fact_families"])
        | {FactFamily.EFFECT_TERMINATION.value}
    )


def _smuggle_a_schema_4_vocabulary_member(raw: dict) -> None:  # type: ignore[type-arg]
    """A value schema 3 Comparison does not admit, on a field schema 3 had."""
    component = next(
        c for c in raw["representation"]["components"] if c["applies_when"]
    )
    component["applies_when"]["comparison"] = Comparison.LESS_THAN.value


def _smuggle_a_schema_4_field(raw: dict) -> None:  # type: ignore[type-arg]
    """A post-schema-3 field holding meaning on a family schema 3 did have."""
    for component in raw["representation"]["components"]:
        for fact in component["facts"]:
            if fact["family"] == FactFamily.CONDITION_LEVEL.value:
                fact["cause_scoped"] = True
                return
    raise AssertionError("no condition_level fact to carry the field")


def _smuggle_a_record_owned_reference(raw: dict) -> None:  # type: ignore[type-arg]
    """H-8 ownership, which the schema-3 reference contract cannot express."""
    raw["representation"]["references"][0][
        "from_component_key"
    ] = RECORD_OWNED_REFERENCE


def _declare_an_unknown_version(raw: dict) -> None:  # type: ignore[type-arg]
    raw["representation_schema"]["version"] = "5d-representation-schema-99"


def _declare_an_invented_hash(raw: dict) -> None:  # type: ignore[type-arg]
    raw["representation_schema"]["hash"] = "f" * 64


def _declare_a_mismatched_known_pair(raw: dict) -> None:  # type: ignore[type-arg]
    """Schema 3 version with the schema 4 hash: two real halves, no contract."""
    raw["representation_schema"]["hash"] = SCHEMA_4_HASH


_ILLEGAL_ARTIFACTS = [
    pytest.param(_smuggle_a_schema_4_family, "effect_termination", id="family"),
    pytest.param(_smuggle_a_schema_4_vocabulary_member, "less_than", id="vocabulary"),
    pytest.param(_smuggle_a_schema_4_field, "cause_scoped", id="meaning-bearing-field"),
    pytest.param(
        _smuggle_a_record_owned_reference, "owned", id="record-owned-reference"
    ),
    pytest.param(_declare_an_unknown_version, "not a contract", id="unknown-version"),
    pytest.param(_declare_an_invented_hash, "not a contract", id="invented-hash"),
    pytest.param(
        _declare_a_mismatched_known_pair, "not a contract", id="mismatched-known-pair"
    ),
]


@pytest.mark.parametrize(("mutate", "expected"), _ILLEGAL_ARTIFACTS)
def test_committed_bytes_are_refused_when_they_are_not_admissible(  # type: ignore[no-untyped-def]
    tmp_path, mutate, expected: str
) -> None:
    """Every axis of the delta, and every way the declaration can be wrong."""
    path = pathlib.Path(tmp_path) / "tampered.json"
    path.write_text(json.dumps(_tampered(mutate)), encoding="utf-8")

    with pytest.raises(OracleLoadError) as raised:
        load_accepted_inputs(path)
    message = str(raised.value)
    assert "is not admissible under it" in message
    assert expected in message


def test_the_committed_artifact_still_loads_and_is_byte_identical() -> None:
    """The over-refusal control, and the one that cannot be allowed to move.

    Written back out through the same writer and compared against the committed
    bytes: this guard sits on the ingress path the committed file itself takes,
    so "still loads" is not enough — it has to still be the same artifact.
    """
    inputs = load_accepted_inputs(LEGACY_PATH)
    committed = json.loads(LEGACY_PATH.read_text(encoding="utf-8"))

    assert (inputs.oracle.schema_version, inputs.oracle.schema_hash) == (
        SCHEMA_3_VERSION,
        SCHEMA_3_HASH,
    )
    assert inputs.lifts == ()
    assert accepted_inputs_payload(inputs) == committed


def test_lifted_schema_4_authority_loads(tmp_path) -> None:  # type: ignore[no-untyped-def]
    """The other half of the recognition set: a destination pair, really reached."""
    inputs = load_accepted_inputs(LEGACY_PATH)
    # Stopping at schema 4 deliberately: this is about a *destination* pair
    # being recognized on the ingress path, and schema 4 is one this build no
    # longer implements — which is exactly the case worth proving.
    lifted, records = lift_accepted_inputs(inputs, (SCHEMA_4_VERSION, SCHEMA_4_HASH))
    path = pathlib.Path(tmp_path) / "lifted.json"
    path.write_text(
        json.dumps(accepted_inputs_payload(replace(lifted, lifts=records))),
        encoding="utf-8",
    )

    loaded = load_accepted_inputs(path)
    assert (loaded.oracle.schema_version, loaded.oracle.schema_hash) == (
        SCHEMA_4_VERSION,
        SCHEMA_4_HASH,
    )
    assert (
        schema_binding_violations(
            loaded.oracle.representation, (SCHEMA_4_VERSION, SCHEMA_4_HASH)
        )
        == []
    )


def test_the_recognized_contracts_are_exactly_the_live_pair_and_the_registry() -> None:
    """Stated once, so the seams cannot disagree about what supported means.

    Serializable is deliberately not the same as admissible: schema 1 and
    schema 2 payloads are still reproducible for historical reconstruction, and
    reproducing an identity is not admitting new accepted authority under it.
    """
    assert accepted_schema_contracts() == {
        (REPRESENTATION_SCHEMA_VERSION, representation_schema_hash()),
        (SCHEMA_3_VERSION, SCHEMA_3_HASH),
        (SCHEMA_4_VERSION, SCHEMA_4_HASH),
        # Schema 5 joins the set by becoming the *source* of a registered lift,
        # which is exactly how schema 3 and schema 4 are here. Schema 6 joins it
        # the same way at schema 7, schema 7 at schema 8, schema 8 at schema 9,
        # schema 9 at schema 10, schema 10 at schema 11 and schema 11 at schema
        # 12, schema 12 at schema 13, schema 13 at schema 14, schema 14 at
        # schema 15, schema 15 at schema 16, schema 16 at schema 17 and schema
        # 17 at schema 18, schema 18 at schema 19, schema 19 at schema 20,
        # schema 20 at schema 21, schema 21 at schema 22, schema 22 at
        # schema 23, and schema 23 at schema 24.
        # The
        # rule is the registry, not a list of versions somebody kept up to date.
        (SCHEMA_5_VERSION, SCHEMA_5_HASH),
        (SCHEMA_6_VERSION, SCHEMA_6_HASH),
        (SCHEMA_7_VERSION, SCHEMA_7_HASH),
        (SCHEMA_8_VERSION, SCHEMA_8_HASH),
        (SCHEMA_9_VERSION, SCHEMA_9_HASH),
        (SCHEMA_10_VERSION, SCHEMA_10_HASH),
        (SCHEMA_11_VERSION, SCHEMA_11_HASH),
        (SCHEMA_12_VERSION, SCHEMA_12_HASH),
        (SCHEMA_13_VERSION, SCHEMA_13_HASH),
        (SCHEMA_14_VERSION, SCHEMA_14_HASH),
        (SCHEMA_15_VERSION, SCHEMA_15_HASH),
        (SCHEMA_16_VERSION, SCHEMA_16_HASH),
        (SCHEMA_17_VERSION, SCHEMA_17_HASH),
        (SCHEMA_18_VERSION, SCHEMA_18_HASH),
        (SCHEMA_19_VERSION, SCHEMA_19_HASH),
        (SCHEMA_20_VERSION, SCHEMA_20_HASH),
        (SCHEMA_21_VERSION, SCHEMA_21_HASH),
        (SCHEMA_22_VERSION, SCHEMA_22_HASH),
        (SCHEMA_23_VERSION, SCHEMA_23_HASH),
        # ... and schema 24 at schema 25.
        (SCHEMA_24_VERSION, SCHEMA_24_HASH),
        # ... and schema 25 at schema 26.
        (SCHEMA_25_VERSION, SCHEMA_25_HASH),
        # ... and schema 26 at schema 27.
        (SCHEMA_26_VERSION, SCHEMA_26_HASH),
        # ... and schema 27 at schema 28.
        (SCHEMA_27_VERSION, SCHEMA_27_HASH),
        # ... and schema 28 at schema 29.
        (SCHEMA_28_VERSION, SCHEMA_28_HASH),
        # ... and schema 29 at schema 30.
        (SCHEMA_29_VERSION, SCHEMA_29_HASH),
        # ... and schema 30 at schema 31.
        (SCHEMA_30_VERSION, SCHEMA_30_HASH),
        # ... and schema 31 at schema 32.
        (SCHEMA_31_VERSION, SCHEMA_31_HASH),
        # ... and schema 32 at schema 33.
        (SCHEMA_32_VERSION, SCHEMA_32_HASH),
        # ... and schema 33 at schema 34.
        (SCHEMA_33_VERSION, SCHEMA_33_HASH),
        # ... and schema 34 at schema 35.
        (SCHEMA_34_VERSION, SCHEMA_34_HASH),
        # ... and schema 35 at schema 36.
        (SCHEMA_35_VERSION, SCHEMA_35_HASH),
        # ... and schema 36 at schema 37.
        (SCHEMA_36_VERSION, SCHEMA_36_HASH),
        # ... and schema 37 at schema 38.
        (SCHEMA_37_VERSION, SCHEMA_37_HASH),
        # ... and schema 38 at schema 39.
        (SCHEMA_38_VERSION, SCHEMA_38_HASH),
        # ... and schema 39 at schema 40.
        (SCHEMA_39_VERSION, SCHEMA_39_HASH),
        # ... and schema 40 at schema 41.
        (SCHEMA_40_VERSION, SCHEMA_40_HASH),
        # ... and schema 41 at schema 42.
        (SCHEMA_41_VERSION, SCHEMA_41_HASH),
        # ... and schema 42 at schema 43.
        (SCHEMA_42_VERSION, SCHEMA_42_HASH),
    }


_UNRECOGNIZED_PAIRS = [
    pytest.param("5d-representation-schema-99", SCHEMA_3_HASH, id="unknown-version"),
    pytest.param(SCHEMA_3_VERSION, "f" * 64, id="invented-hash"),
    pytest.param(SCHEMA_3_VERSION, SCHEMA_4_HASH, id="mismatched-known-pair"),
]


@pytest.mark.parametrize(("version", "schema_hash"), _UNRECOGNIZED_PAIRS)
@pytest.mark.parametrize("with_prior", [False, True], ids=["no-prior", "equal-schema"])
def test_acceptance_refuses_a_pair_that_names_no_contract(
    version: str, schema_hash: str, with_prior: bool
) -> None:
    """The sibling of the legality defect, on the paths that have no lift.

    The content here is clean schema-3 content — only the declared pair is
    wrong. Without the recognition half a proposal could be accepted, and its
    artifact committed, under a union nothing in this build implements.
    """
    with pytest.raises(AcceptanceError) as raised:
        _accept(_CLEAN, version, schema_hash, with_prior=with_prior)
    assert "not admissible under it" in str(raised.value)


def test_the_publication_gate_returns_a_typed_schema_refusal(  # type: ignore[no-untyped-def]
    session: Session, committed_oracle
) -> None:
    """A reconstructed candidate whose rows outrun its declaration.

    Persisted legally under the live contract, then downgraded in place — the
    shape a hand-edited row or a rolled-back deployment produces. Canonicalizing
    it raises, and the gate contract is that a caller receives a verdict, so the
    assertion is on the *category* rather than on a validator called directly.
    """
    identified = identify_projection(
        candidate_of(RELEASE_BINDING, build_ledger(), build_representation())
    )
    persist_draft(session, identified, now=NOW)
    record_persisted_state_digest(session, identified.projection_uuid)
    session.flush()
    session.execute(
        update(MechanicalProjectionORM)
        .where(MechanicalProjectionORM.projection_uuid == identified.projection_uuid)
        .values(representation_schema_version="5d-representation-schema-99")
    )
    session.flush()

    result = run_publication_gate(
        session, identified.projection_uuid, oracle=committed_oracle
    )
    assert not result.passed
    assert GateFailureCategory.SCHEMA_MISMATCH in {f.category for f in result.failures}


def test_publication_reports_a_structure_outside_the_closed_declaration() -> None:
    """The half of the invariant no version check can see.

    A subclassed nested value object canonicalizes to its declared base payload,
    so it is legal under *every* version and still misrepresents what the
    candidate carries. A candidate can be constructed directly, so neither the
    loader nor ``accept_proposal`` stands between it and publication.
    """
    from tests.ingestion.mechanical.test_subclass_refusal_at_authority_seams import (
        _with_nested_subclass,
    )

    candidate = candidate_of(RELEASE_BINDING, build_ledger(), _with_nested_subclass())
    findings = validate_schema_binding(candidate)
    assert any("must be DiceExpression" in f for f in findings), findings
