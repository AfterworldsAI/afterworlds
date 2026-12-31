"""Representation validation — CRD Issue 5d, Decisions 3, 4, and 7.

Checks the keyed representation against the accepted classification it claims
to represent. Like the accounting layer, every check returns violation strings
so one pass reports everything wrong rather than stopping at the first problem.

What this layer is responsible for catching:

* dangling keys — a component on a record that does not exist, a relationship
  or reference to a missing record, provenance for an element nobody declared;
* duplicate semantic keys, which would make an identity ambiguous;
* record assembly errors — a parent cycle, a nested record pointing at itself;
* handling honesty — ``STRUCTURED`` with no facts, ``PROSE_BOUND`` with facts
  and no bound prose, a prose binding without a closed irreducibility reason;
* facts outside the closed typed union;
* provenance errors — an unknown span, a substantive span nothing claims, a
  supporting span nothing links, and two elements both claiming to be what one
  span primarily says; and
* reference resolution errors — an unresolved or ambiguous reference, where the
  same source wording inside one committed scope resolves two ways.

It is *not* responsible for completeness across the corpus. That is the later
publication gate, which runs against reconstructed persisted state. Passing
here means the representation is internally honest, not that it is finished.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, cast

from afterworlds.ingestion.mechanical.bound_corpus import BoundCorpusSnapshot
from afterworlds.ingestion.mechanical.models import (
    ClassificationLedger,
    ComponentHandling,
    SemanticDisposition,
    SemanticSpan,
)
from afterworlds.ingestion.mechanical.policy import (
    irreducibility_reason_for,
    prose_retention_reason_for,
)
from afterworlds.ingestion.mechanical.representation import (
    PROVENANCE_REQUIRED_KINDS,
    RECORD_OWNED_REFERENCE,
    AbilityCheckBonusFact,
    AbilitySubstitutionFact,
    ActionAllowanceFact,
    ActionCost,
    ActionEconomyFact,
    AdvantageDieAlterationLimitFact,
    AllowanceScope,
    AmmunitionKind,
    AmmunitionSupplyFact,
    AncestryBenefitFact,
    AreaHazardFact,
    AreaSaveAttackFact,
    ArmorDonDoffFact,
    ArmoredArmorClassBonusFact,
    AttackDamageBonusFact,
    AttackReachFact,
    AuraBenefitExclusivityFact,
    AuraConditionImmunityFact,
    AuraSaveBonusFact,
    AuraSizeReplacementFact,
    BindingFact,
    BonusActionGrantFact,
    BonusActionPackageFact,
    BonusDiceDamageFact,
    BurningAreaFact,
    CarryingCapacityFact,
    CarryingSizeBonusFact,
    CharacterAdvancementRowFact,
    CharacterSizeFact,
    CheckAbilityOptionFact,
    ClassHitPointsFact,
    ClassPrimaryAbilityFact,
    CoinValuesFact,
    CoinWeightFact,
    ComponentDraft,
    ConditionEffectFact,
    ConditionImmunityWhileActiveFact,
    ConditionKind,
    ConditionSaveAdvantageFact,
    CreatedCreatureTurnFact,
    CreatureDetectionFact,
    CreatureEntryUsageFact,
    CreatureExperiencePointsFact,
    CreatureHitArmorClassReactionFact,
    CreatureInitiativeFact,
    CreatureLimbSeveranceFact,
    CreatureReactionAllowanceFact,
    CreatureRegenerationFact,
    CreatureRollBonusReactionFact,
    CreatureSizeFact,
    CreatureSkillsFact,
    CreatureSpeedFact,
    CreatureTypeFact,
    DamageDieFloorFact,
    DamageDieOptionFact,
    DamageFact,
    DamageResponseGrantFact,
    DamageTriggeredAttackFact,
    DieCostFact,
    DieCostRuleFact,
    DieRerollFact,
    EffectDurationReplacementFact,
    EffectEndsEarlyFact,
    EffectEndsEarlyReplacementFact,
    EffectEndsOnFact,
    EffectEntryRestrictionFact,
    EffectExtensionFact,
    EffectLastsFact,
    EffectMaximumDurationFact,
    EffectOptionChoiceFact,
    EffectProhibitionFact,
    ExpendableResource,
    ExtraAttackAbilityDamageFact,
    ExtraDamageDiceFact,
    FactFamily,
    FailedCheckBonusFact,
    FallDamageReductionFact,
    FeatRuleFact,
    FeatureAuraFact,
    FeatureOptionSelectionFact,
    FeatureSaveDcFact,
    FeatureTriggerFact,
    FeatureUseCostFact,
    FeatureUseRestorationFact,
    FeatureUsesFact,
    FightingStyleCantripOptionFact,
    FightingStyleFeatChoiceFact,
    FightingStyleFeatFact,
    FlightRuleFact,
    FollowUpAttackFact,
    FormulaAttackFact,
    FuelDurationFact,
    GearCatalogueFact,
    GearRuleFact,
    GrantedActivity,
    GrappleEscapeFact,
    GrappleRuleFact,
    HalfSpeedUnprovokedMoveFact,
    HealingFact,
    HealingPoolFact,
    HeroicInspirationAwardFact,
    HeroicInspirationGainFact,
    HeroicInspirationLimitFact,
    HeroicInspirationTurnGainFact,
    HitDamageReductionReactionFact,
    HitPointCeilingFact,
    HitPointDiceSpendFact,
    HitPointDieFact,
    HitPointMaximumIncreaseFact,
    HitPointRuleFact,
    ImbuedWeaponFact,
    ImprovisedWeaponFact,
    ItemAdministerFact,
    ItemCheckBonusFact,
    ItemCheckFact,
    ItemPossessionRequirementFact,
    ItemStabilizationFact,
    ItemUsesFact,
    ItemWeaponUseFact,
    KillTemporaryHitPointsFact,
    KindlingFact,
    LanguageGrantFact,
    LevelHitPointGainFact,
    LightEmissionFact,
    LightExtraAttackFact,
    LightLevelFact,
    LightModeFact,
    MagicalEffectFact,
    MulticlassHitPointsFact,
    MulticlassPrerequisiteFact,
    OptionUseCostFact,
    OverCarrySpeedLimitFact,
    PackContentsFact,
    PerceptionRuleFact,
    ProgressionEntryFact,
    ProseBindingDraft,
    ProvenanceRole,
    ProvenanceTargetKind,
    RecordKind,
    ReferenceDraft,
    RelationshipDraft,
    RelationshipKind,
    RepresentationDraft,
    ResourceExpenditureFact,
    RestActivityFact,
    RestAlternativeFact,
    RestBenefitFact,
    RestDurationFact,
    RestInterruptionFact,
    RestKind,
    RestMinimumDurationFact,
    RestResumptionFact,
    RestStartRequirementFact,
    SaveRiderFact,
    SizeAllowanceFact,
    SkillCheckUseFact,
    SlowedDescentFact,
    SoundFact,
    SpeciesActivationFact,
    SpeedGrantFact,
    SpeedIncreaseFact,
    StartingEquipmentFact,
    SummonedCreatureTypeFact,
    ThrownItemSaveFact,
    ThrownRestraintFact,
    ToolEntryFact,
    TraitChoiceFact,
    TurnRiderFact,
    TurnStartHitPointRegainFact,
    UnarmedStrikeOptionFact,
    UnarmoredArmorClassFact,
    UnknownFactFamilyError,
    UnmovedThisTurnRequirementFact,
    UsesByProficiencyBonusFact,
    UsesUntilRestFact,
    WeaponAttackRollBonusFact,
    WeaponHitExtraDamageFact,
    WeaponProperty,
    WeaponPropertyFact,
    WeaponSetBenefitGateFact,
    ZeroHitPointAlternativeFact,
    ZeroHitPointSaveOptionFact,
    applicability_violations,
    component_damage_composition_violations,
    component_participant_violations,
    component_roll_outcome_violations,
    declared_provenance_targets,
    fact_invariant_violations,
    fact_key,
    fact_qualifier_violations,
    fact_target_key,
    option_set_violations,
    prose_bindings_by_target_key,
    reference_target_key,
    relationship_target_key,
    representation_draft_violations,
)

__all__ = [
    "catalogue_parts",
    "feature_effect_placement_violations",
    "relationship_and_reference_violations",
    "validate_representation",
]

#: Dispositions whose text may serve as a component's governing prose. A
#: non-mechanical or unresolved span states no mechanic, so binding authority to
#: it would reintroduce as authority exactly what the accounting set aside.
_PROSE_BEARING_DISPOSITIONS = frozenset(
    {SemanticDisposition.SUBSTANTIVE, SemanticDisposition.SUPPORTING_AUTHORITY}
)


def _validate_records(draft: RepresentationDraft) -> list[str]:
    findings: list[str] = []
    seen: set[str] = set()
    for record in draft.records:
        if record.semantic_key in seen:
            findings.append(f"record {record.semantic_key}: duplicate semantic key")
        seen.add(record.semantic_key)

    keys = {r.semantic_key for r in draft.records}
    parents = {r.semantic_key: r.parent_key for r in draft.records}
    for record in draft.records:
        parent = record.parent_key
        if parent is None:
            continue
        if parent not in keys:
            findings.append(f"record {record.semantic_key}: unknown parent {parent}")
            continue
        # Walk up; a nested record must terminate at a root, not loop.
        seen_path = {record.semantic_key}
        cursor: str | None = parent
        while cursor is not None:
            if cursor in seen_path:
                findings.append(
                    f"record {record.semantic_key}: parent cycle through {cursor}"
                )
                break
            seen_path.add(cursor)
            cursor = parents.get(cursor)
    return findings


def _validate_options(component: ComponentDraft, tag: str) -> list[str]:
    """The component-draft spelling of the shared option-set contract.

    The rule itself lives in :func:`.representation.option_set_violations` so
    the override patch path enforces the same one rather than a second copy.
    """
    return option_set_violations(component.facts, component.options, tag)


def _validate_components(draft: RepresentationDraft) -> list[str]:
    findings: list[str] = []
    record_keys = {r.semantic_key for r in draft.records}
    bound_prose = {(b.record_key, b.component_key) for b in draft.prose_bindings}
    seen: set[tuple[str, str]] = set()

    for component in draft.components:
        key = (component.record_key, component.semantic_key)
        tag = f"component {component.record_key}/{component.semantic_key}"
        if key in seen:
            findings.append(f"{tag}: duplicate semantic key")
        seen.add(key)

        # A component addresses itself by this key everywhere: provenance
        # coordinates, override targets, prose bindings, and a reference's
        # ownership position. A blank one is unaddressable, and since schema 4
        # spells record ownership as the *absence* of a component key, a
        # blank-keyed component would also collide with every record-owned
        # reference coordinate of the same record.
        if not component.semantic_key.strip():
            findings.append(f"{tag}: blank semantic key")

        if component.record_key not in record_keys:
            findings.append(f"{tag}: unknown record {component.record_key}")

        # Facts are checked per *scope*: the component's own list, and each
        # option's list. Duplicates are a defect within a scope, because a
        # repeat is the same claim counted twice — but the same fact appearing
        # in two mutually exclusive options is not a repeat, it is one claim
        # each, and collapsing the two scopes would report a defect that is not
        # there.
        scopes: list[tuple[str, tuple[object, ...]]] = [("", component.facts)]
        scopes.extend((o.semantic_key, o.facts) for o in component.options)
        for option_key, scoped in scopes:
            scope_tag = tag if not option_key else f"{tag} option {option_key}"
            fact_keys: set[str] = set()
            for fact in scoped:
                # Family membership *and* the family's own contract: a fact can
                # belong to the closed union and still contradict itself, and
                # such a fact would persist as mechanically unusable authority.
                violations = fact_invariant_violations(fact)
                if violations:
                    findings.extend(f"{scope_tag}: {v}" for v in violations)
                    continue
                key_ = fact_key(fact)
                if key_ in fact_keys:
                    findings.append(f"{scope_tag}: duplicate typed fact {key_}")
                fact_keys.add(key_)

        findings.extend(_validate_options(component, tag))
        if component.applies_when is not None:
            findings.extend(
                f"{tag}: {v}" for v in applicability_violations(component.applies_when)
            )

        # The counterpart rule is component-scoped and cannot live on a fact:
        # no fact can see whether a neighbour establishes the relation it
        # depends on. Establishment flows from the component into its options
        # but never across two mutually exclusive arms. The same function is
        # asked again of the final effective view after overrides resolve.
        findings.extend(
            component_damage_composition_violations(
                component.facts, component.options, tag
            )
        )

        findings.extend(
            component_roll_outcome_violations(
                component.facts,
                component.options,
                component.applies_when,
                tag,
                component.fact_qualifiers,
            )
        )

        findings.extend(
            component_participant_violations(
                component.facts,
                component.options,
                component.applies_when,
                tag,
                component.fact_qualifiers,
            )
        )

        # A qualifier must name exactly one fact in its exact scope. Checked
        # here rather than per fact because resolving a qualifier means looking
        # at the component's whole fact population, direct and per-option.
        findings.extend(
            fact_qualifier_violations(
                component.facts, component.options, component.fact_qualifiers, tag
            )
        )

        has_prose = key in bound_prose
        code = component.irreducibility_reason_code
        retention = component.prose_retention_reason_code
        # Option facts are structured authority exactly as direct facts are: a
        # component whose whole meaning is an actor choice publishes typed
        # facts, they simply live one level down.
        published = component.all_facts()
        if component.handling is ComponentHandling.STRUCTURED:
            if not published:
                findings.append(f"{tag}: structured handling with no typed facts")
            if has_prose:
                findings.append(f"{tag}: structured handling with a prose binding")
            if code is not None:
                findings.append(
                    f"{tag}: structured handling with an irreducibility reason"
                )
            if retention is not None:
                findings.append(
                    f"{tag}: structured handling with a prose retention reason"
                )
        else:
            handling = component.handling.value
            if component.handling is ComponentHandling.PROSE_BOUND:
                if published:
                    findings.append(f"{tag}: {handling} handling with typed facts")
            elif not published:
                findings.append(f"{tag}: mixed handling with no typed facts")
            if not has_prose:
                findings.append(f"{tag}: {handling} handling with no bound prose")
            # A component whose meaning is carried as exact governing prose
            # must say *why*, under a closed catalog, and **exactly one of the
            # two catalogs applies**. Silence is the backlog state PROSE_BOUND
            # must never become; stating both is a component that claims its
            # meaning is irreducible *and* that it is reducible but has no
            # identified structured use, which are contradictory claims about
            # the same passage. Neither may be reported as the other: labelling
            # reducible meaning with an irreducibility code is the relabelling
            # ADR-005d forbids in those words (Owner Decision 2026-09-16).
            stated = [c for c in (code, retention) if c is not None and c.strip()]
            if not stated:
                findings.append(
                    f"{tag}: {handling} handling with no irreducibility reason "
                    "and no prose retention reason"
                )
            elif len(stated) == 2:
                findings.append(
                    f"{tag}: {handling} handling states both an irreducibility "
                    "reason and a prose retention reason; exactly one says why "
                    "this meaning is carried as prose"
                )

        if (
            code is not None
            and code.strip()
            and irreducibility_reason_for(code) is None
        ):
            findings.append(f"{tag}: irreducibility reason {code!r} is not closed")
        if (
            retention is not None
            and retention.strip()
            and prose_retention_reason_for(retention) is None
        ):
            findings.append(
                f"{tag}: prose retention reason {retention!r} is not closed"
            )

    return findings


def _validate_prose_extent(
    binding: ProseBindingDraft,
    spans_by_id: dict[str, SemanticSpan],
    corpus: BoundCorpusSnapshot,
    tag: str,
) -> list[str]:
    """Check that a binding governs exactly the accepted span it names.

    Governing prose is *accepted* authority, so it resolves through the
    classification rather than around it, and the chunk-relative offsets the
    binding carries for runtime resolution are recomputed here from the bound
    release. A binding whose declared extent disagrees with the span it names is
    rejected: the whole point of carrying offsets is that runtime need not
    re-derive them, which is only safe if the build proved them.
    """
    findings: list[str] = []
    span = spans_by_id.get(binding.span_id)
    if span is None:
        return [f"{tag}: unknown accepted span {binding.span_id!r}"]

    # Governing prose must be text the accounting accepted as saying something.
    # Binding a component's authority to licensing, navigation, or flavour text
    # would let material the classification excluded back in as authority.
    if span.disposition not in _PROSE_BEARING_DISPOSITIONS:
        findings.append(
            f"{tag}: span {binding.span_id} is {span.disposition.value}; governing "
            "prose resolves only to substantive or supporting authority"
        )

    extent = corpus.chunk_relative_range(
        binding.chunk_id, span.leaf_id, span.char_start, span.char_end
    )
    if extent is None:
        findings.append(
            f"{tag}: chunk {binding.chunk_id} does not unambiguously contain span "
            f"{binding.span_id} [{span.char_start},{span.char_end}) of leaf "
            f"{span.leaf_id}"
        )
    elif (binding.chunk_char_start, binding.chunk_char_end) != extent:
        findings.append(
            f"{tag}: declared chunk extent "
            f"[{binding.chunk_char_start},{binding.chunk_char_end}) is not the "
            f"bound span's extent {list(extent)}"
        )
    return findings


def _validate_prose_bindings(
    draft: RepresentationDraft,
    ledger: ClassificationLedger,
    corpus: BoundCorpusSnapshot,
) -> list[str]:
    findings: list[str] = []
    components = {(c.record_key, c.semantic_key): c for c in draft.components}
    spans_by_id = {s.span_id: s for s in ledger.spans}
    for binding in draft.prose_bindings:
        tag = f"prose binding {binding.record_key}/{binding.component_key}"
        component = components.get((binding.record_key, binding.component_key))
        if component is None:
            findings.append(f"{tag}: unknown component")
        elif binding.option_key:
            # Schema 6. An option key that names nothing would make the binding
            # unresolvable at runtime while still reading as scoped, which is
            # worse than an unscoped binding: the prose would silently govern
            # no arm at all rather than every arm.
            tag = f"{tag} option {binding.option_key}"
            if binding.option_key not in {o.semantic_key for o in component.options}:
                findings.append(f"{tag}: names no option of its component")

        # Exact governing prose resolves through the bound release's own
        # authoritative chunk population. A non-empty string is not resolution:
        # a fabricated id, another package's chunk, and a chunk that exists but
        # was never projected into this release all fail here.
        if binding.chunk_id not in corpus.authoritative_chunk_ids:
            findings.append(
                f"{tag}: chunk {binding.chunk_id!r} is not authoritative prose of "
                f"release {corpus.package_uuid}/{corpus.release_version}"
            )
        else:
            findings.extend(_validate_prose_extent(binding, spans_by_id, corpus, tag))

        code = binding.irreducibility_reason_code
        retention = binding.prose_retention_reason_code
        # The binding half of the component's exactly-one rule, and it is a
        # separate check rather than an inference from the component: a binding
        # may name a component this draft does not carry, and the loop above has
        # already reported that without giving this one anything to compare
        # against.
        stated = [c for c in (code, retention) if c is not None and c.strip()]
        if not stated:
            findings.append(
                f"{tag}: no irreducibility reason and no prose retention reason"
            )
        elif len(stated) == 2:
            findings.append(
                f"{tag}: states both an irreducibility reason and a prose "
                "retention reason; exactly one says why this passage is prose"
            )
        if code is not None and code.strip():
            if irreducibility_reason_for(code) is None:
                findings.append(f"{tag}: irreducibility reason {code!r} is not closed")
            elif component is not None and code != component.irreducibility_reason_code:
                # Two independently valid reasons that disagree are a
                # contradiction about *why* this authority is prose-bound.
                # Neither copy wins.
                findings.append(
                    f"{tag}: reason {code!r} disagrees with its component's "
                    f"{component.irreducibility_reason_code!r}"
                )
        if retention is not None and retention.strip():
            # Compared against the component's *same-kind* code, never across
            # kinds. A binding retained for a reducibility reason under a
            # component that states an irreducibility one is already caught by
            # the exactly-one rules on each side; matching it against the other
            # catalog here would report the same contradiction a second time in
            # terms that name the wrong field.
            if prose_retention_reason_for(retention) is None:
                findings.append(
                    f"{tag}: prose retention reason {retention!r} is not closed"
                )
            elif (
                component is not None
                and retention != component.prose_retention_reason_code
            ):
                findings.append(
                    f"{tag}: retention reason {retention!r} disagrees with its "
                    f"component's {component.prose_retention_reason_code!r}"
                )
    return findings


def catalogue_parts(
    draft: RepresentationDraft,
) -> tuple[dict[tuple[str, str], frozenset[str]], list[str]]:
    """(member, section) -> the member's components that section prints, for
    each member of more than one catalogue; and every finding its edges state.

    One item may be printed in two catalogues under one identity (Owner
    Decision 2026-09-27): the basic Potion of Healing is an *Equipment* gear
    row and the first row of the *Magic Items* family table. Each catalogue
    reads the member's passages it prints, and only those. Which those are is
    declared, never inferred from keys or positions: each edge's
    ``RELATIONSHIP`` provenance cites the span the member's component owns
    (PRIMARY) where that section prints it, so each edge names exactly the
    components owning a span it cites. Every such component is named by
    exactly one edge; one owning no source span is the member's in every
    catalogue. Anything else, and any membership cycle, is refused rather
    than chosen.
    """
    findings: list[str] = []
    sections: dict[str, list[str]] = {}
    for rel in draft.relationships:
        # A self-edge is already refused as a record related to itself.
        if (
            rel.kind is RelationshipKind.CATALOGUE_MEMBER
            and rel.source_record_key != rel.target_record_key
        ):
            sections.setdefault(rel.source_record_key, []).append(rel.target_record_key)

    # A catalogue reaches its members one hop; a cycle would make a record a
    # member of its own member.
    for start in sorted(sections):
        stack, seen = list(sections[start]), set()
        while stack:
            key = stack.pop()
            if key == start:
                findings.append(f"record {start}: a catalogue member of itself")
                break
            if key not in seen:
                seen.add(key)
                stack.extend(sections.get(key, ()))

    shared = {m: s for m, s in sections.items() if len(set(s)) > 1}
    if not shared:
        return {}, findings
    bindings = prose_bindings_by_target_key(draft)
    owner = {
        claim.span_id: (
            bindings[claim.target_key].record_key,
            bindings[claim.target_key].component_key,
        )
        for claim in draft.provenance
        if claim.target_kind is ProvenanceTargetKind.PROSE_BINDING
        and claim.role is ProvenanceRole.PRIMARY
        and claim.target_key in bindings
    }
    cited: dict[tuple[str, ...], list[str]] = {}
    for claim in draft.provenance:
        if claim.target_kind is ProvenanceTargetKind.RELATIONSHIP:
            cited.setdefault(claim.target_key, []).append(claim.span_id)
    owning = {(r, c) for r, c in owner.values()}
    parts: dict[tuple[str, str], frozenset[str]] = {}
    for member, parents in sorted(shared.items()):
        claimed: dict[str, str] = {}
        for section in sorted(set(parents)):
            edge = relationship_target_key(
                RelationshipDraft(member, section, RelationshipKind.CATALOGUE_MEMBER)
            )
            spans = cited.get(edge, [])
            if not spans or any(owner.get(s, ("",))[0] != member for s in spans):
                findings.append(
                    f"record {member}: its catalogue edge to {section} cites no "
                    "span of its own components"
                )
                continue
            keys = {owner[s][1] for s in spans}
            for key in sorted(keys):
                if key in claimed:
                    findings.append(
                        f"record {member}: component {key} is printed by both "
                        f"{claimed[key]} and {section}"
                    )
                claimed.setdefault(key, section)
            parts[(member, section)] = frozenset(keys)
        for key in sorted({c for r, c in owning if r == member} - set(claimed)):
            findings.append(
                f"record {member}: component {key} is printed by none of its "
                f"catalogues {sorted(set(parents))}"
            )
    return parts, findings


def relationship_and_reference_violations(draft: RepresentationDraft) -> list[str]:
    """Every finding one representation's relationships and references state.

    Public because a second seam depends on it. A reference resolution is only
    applicable where the resolved view introduces no finding this function does
    not already report of the accepted view — ambiguity above all — and deciding
    that with a second hand-written scan over the citation coordinates would be
    two definitions of ambiguity that eventually disagree. Named like the other
    cross-module checks (``schema_binding_violations``,
    ``policy_meaning_violations``) rather than like the private validators it
    sits among.
    """
    findings: list[str] = []
    record_keys = {r.semantic_key for r in draft.records}
    component_keys = {(c.record_key, c.semantic_key) for c in draft.components}

    for rel in draft.relationships:
        tag = f"relationship {rel.source_record_key}->{rel.target_record_key}"
        for key in (rel.source_record_key, rel.target_record_key):
            if key not in record_keys:
                findings.append(f"{tag}: unknown record {key}")
        if rel.source_record_key == rel.target_record_key:
            findings.append(f"{tag}: record related to itself")

    findings.extend(catalogue_parts(draft)[1])

    # A reference is ambiguous when one citation resolves to more than one
    # target. A citation is identified by where it occurs as well as what it
    # says — source record, owning component, printed wording and committed
    # scope, the first four coordinates of ``reference_target_key`` — so two
    # citations of identical wording in one scope are two claims and may
    # resolve differently, or one may stay unresolved (ADR-005d Decision 7 as
    # amended by the Owner's citation-identity decision). Unique destination
    # names alone still never establish intent.
    resolutions: dict[tuple[str, ...], list[ReferenceDraft]] = {}
    class_keys = {r.semantic_key for r in draft.records if r.kind is RecordKind.CLASS}
    # Which citations each record publishes in its own right, and which it
    # publishes through a component. A record may legitimately do either; doing
    # both for one citation is the same source statement published twice —
    # whatever each form's destination, so the target is not part of this key.
    citations: dict[tuple[str, str, str], tuple[set[str], set[str]]] = {}
    for ref in draft.references:
        tag = f"reference {ref.scope_key}:{ref.source_text!r}"
        if ref.from_record_key not in record_keys:
            findings.append(f"{tag}: unknown source record {ref.from_record_key}")
        # Exactly one ownership form, and each is checked against what it
        # claims. A component-owned reference must name a component that really
        # exists in this record — unchanged. A record-owned one names no
        # component at all, so there is nothing to dangle; its owner is the
        # source record, already checked immediately above.
        if (
            ref.from_component_key != RECORD_OWNED_REFERENCE
            and (
                ref.from_record_key,
                ref.from_component_key,
            )
            not in component_keys
        ):
            findings.append(f"{tag}: unknown source component {ref.from_component_key}")
        owners, targets = citations.setdefault(
            (ref.from_record_key, ref.source_text, ref.scope_key), (set(), set())
        )
        owners.add(ref.from_component_key)
        targets.add(ref.target_record_key)
        if not ref.target_record_key:
            findings.append(f"{tag}: unresolved reference")
        elif ref.target_record_key not in record_keys:
            findings.append(f"{tag}: unknown target record {ref.target_record_key}")
        if not ref.scope_key.strip():
            findings.append(f"{tag}: no committed resolution scope")
        findings.extend(_alternative_violations(ref, tag, component_keys, class_keys))
        resolutions.setdefault(reference_target_key(ref)[:4], []).append(ref)

    # Record ownership means *no legitimate component states it*. When a
    # component of the same record does state it, the record-owned form
    # contradicts its own justification and the pair publishes one citation
    # twice — the reference-shaped case of the duplicated-projection defect
    # ADR-005d Decision 5 forbids. Two *components* citing the same wording stay
    # legal: each is its own claim, and each carries its own provenance.
    # The destinations stay in the wording: a resolution that moves either form
    # changes the finding, so the resolution seam's delta still sees it.
    for (record, text, scope), (owners, targets) in sorted(citations.items()):
        if RECORD_OWNED_REFERENCE in owners and len(owners) > 1:
            findings.append(
                f"reference {scope}:{text!r} -> {', '.join(sorted(targets))}: "
                f"record {record} states "
                "it both directly and through "
                f"{sorted(o for o in owners if o != RECORD_OWNED_REFERENCE)}; a "
                "record owns a reference only where no component states it"
            )

    # One citation with several destinations is legal only when every member is
    # labelled (Owner Decisions 2026-10-01). A label names one *route*: its
    # members are read together, in order — the first is where the reader
    # lands, the rest is the text that route needs — so a route's conditions
    # belong to the route, not to one member. Routes are not exclusive; several
    # may apply to one character. An unlabelled pair is still one citation
    # resolving two ways — ambiguous — and a lone labelled destination is a
    # route with nothing to route between.
    for (_, _, text, scope), members in sorted(resolutions.items()):
        targets = {ref.target_record_key for ref in members}
        labels = [ref.alternative_label for ref in members]
        if len(members) == 1:
            if labels[0]:
                findings.append(
                    f"reference {scope}:{text!r}: labelled as an alternative "
                    "but the citation states no other"
                )
            continue
        if not all(labels):
            findings.append(
                f"reference {scope}:{text!r}: ambiguous — resolves to "
                f"{sorted(targets)}"
            )
            continue
        routes: dict[str, set[tuple[object, ...]]] = {}
        for ref in members:
            routes.setdefault(ref.alternative_label, set()).add(
                (ref.situation, ref.class_record_key, ref.minimum_class_level)
            )
        for label, conditions in sorted(routes.items()):
            if len(conditions) > 1:
                findings.append(
                    f"reference {scope}:{text!r}: route {label!r} states "
                    "different conditions for its members"
                )

    findings.extend(_validate_spell_list_membership(draft, record_keys))
    return findings


#: The highest level a class has in the bound release.
_MAX_CLASS_LEVEL = 20


def _alternative_violations(
    ref: ReferenceDraft,
    tag: str,
    component_keys: set[tuple[str, str]],
    class_keys: set[str],
) -> list[str]:
    """What one reference's schema-17 alternative keys fail to state exactly.

    A component destination must exist on the target record — naming one on
    another record is the wrong grain, not a near miss. A class route names a
    class record and a level in that class, never a total character level.
    """
    findings: list[str] = []
    stated = (
        ref.target_component_key
        or ref.alternative_label
        or ref.situation is not None
        or ref.class_record_key
        or ref.minimum_class_level
    )
    if stated and not ref.target_record_key:
        findings.append(f"{tag}: states an alternative destination but no target")
        return findings
    if ref.alternative_label != ref.alternative_label.strip():
        findings.append(f"{tag}: alternative label is not trimmed")
    if (
        ref.target_component_key
        and (ref.target_record_key, ref.target_component_key) not in component_keys
    ):
        findings.append(
            f"{tag}: target component {ref.target_record_key}/"
            f"{ref.target_component_key} does not exist"
        )
    if ref.class_record_key and ref.class_record_key not in class_keys:
        findings.append(f"{tag}: {ref.class_record_key} is not a class record")
    if not 0 <= ref.minimum_class_level <= _MAX_CLASS_LEVEL:
        findings.append(
            f"{tag}: minimum class level {ref.minimum_class_level} is outside "
            f"0-{_MAX_CLASS_LEVEL}"
        )
    elif ref.minimum_class_level and not ref.class_record_key:
        findings.append(f"{tag}: a minimum class level names no class")
    return findings


def _validate_spell_list_membership(
    draft: RepresentationDraft, record_keys: set[str]
) -> list[str]:
    """A spell-list qualifier and its membership edge are one claim.

    The ``Special`` column of a class spell-list table qualifies a membership
    the same table states. Splitting that across a fact and a relationship is
    the right typing — the edge is the classification, the fact is what the
    source says about it — but only if neither half can exist alone. A
    qualifier without its edge would be a claim about a membership the
    projection never declares, and it would silently vanish from any consumer
    that reads the relationship graph.

    ``SPELL_LIST_MEMBER`` also carries a domain claim the other relationship
    kinds do not, so its endpoints are constrained: it means *this class's spell
    list includes this spell*, and a consumer reading it as eligibility to
    prepare or know would be misled by any other pair. A creature or an item on
    either end is not a weaker version of that statement; it is a different one.

    ``SCOPED_WITHIN``, ``GRANTS``, and ``PREREQUISITE`` stay deliberately
    polymorphic — a spell scopes a creature, a level grants a feature, a feat
    requires a species — so nothing here invents endpoint rules for them.

    A membership edge with no qualifier is normal and stays valid: most rows of
    a ``Spell | School | Special`` table say nothing in the ``Special`` column,
    and requiring a qualifier would force one to be invented.
    """
    findings: list[str] = []
    kinds = {r.semantic_key: r.kind for r in draft.records}
    members: set[tuple[str, str]] = set()

    for rel in draft.relationships:
        if rel.kind is not RelationshipKind.SPELL_LIST_MEMBER:
            continue
        members.add((rel.source_record_key, rel.target_record_key))
        tag = (
            f"spell-list membership {rel.source_record_key} -> {rel.target_record_key}"
        )
        source_kind = kinds.get(rel.source_record_key)
        target_kind = kinds.get(rel.target_record_key)
        # A missing endpoint is already reported as an unknown record by the
        # relationship checks above; repeating it here would say it twice.
        if source_kind is not None and source_kind is not RecordKind.CLASS:
            findings.append(
                f"{tag}: source is a {source_kind.value} record; a spell list "
                "belongs to a class"
            )
        if target_kind is not None and target_kind is not RecordKind.SPELL:
            findings.append(
                f"{tag}: target is a {target_kind.value} record; only a spell "
                "can be on a spell list"
            )

    for component in draft.components:
        for fact in component.all_facts():
            if getattr(fact, "FAMILY", None) is not FactFamily.SPELL_LIST_QUALIFIER:
                continue
            target = getattr(fact, "spell_record_key", "")
            tag = (
                f"spell-list qualifier {component.record_key}/"
                f"{component.semantic_key} -> {target}"
            )
            owner_kind = kinds.get(component.record_key)
            if owner_kind is not None and owner_kind is not RecordKind.CLASS:
                # The Special column is a column of the *class's* table, so the
                # qualifier belongs to the class component that states the list.
                findings.append(
                    f"{tag}: qualifier sits on a {owner_kind.value} record; the "
                    "Special column belongs to the class stating the list"
                )
            if target not in record_keys:
                findings.append(f"{tag}: unknown spell record")
                continue
            if kinds.get(target) is not RecordKind.SPELL:
                findings.append(
                    f"{tag}: qualifies a {kinds[target].value} record; a "
                    "spell-list qualifier names a spell"
                )
            if (component.record_key, target) not in members:
                findings.append(
                    f"{tag}: qualifies a membership the projection does not "
                    "declare as a spell_list_member relationship"
                )
    return findings


#: Which provenance roles a span of each disposition may carry.
#:
#: NON_MECHANICAL and UNRESOLVED admit nothing: the accepted classification says
#: this text states no mechanic, so citing it as governing provenance would let
#: licensing, navigation, or flavour text back in as authority through a side
#: door. SUPPORTING_AUTHORITY admits contextual links only — it explains or
#: bounds a mechanic and must never be counted as the primary statement of one.
_ADMISSIBLE_ROLES: dict[SemanticDisposition, frozenset[ProvenanceRole]] = {
    SemanticDisposition.SUBSTANTIVE: frozenset(
        {ProvenanceRole.PRIMARY, ProvenanceRole.CONTEXTUAL}
    ),
    SemanticDisposition.SUPPORTING_AUTHORITY: frozenset({ProvenanceRole.CONTEXTUAL}),
    SemanticDisposition.NON_MECHANICAL: frozenset(),
    SemanticDisposition.UNRESOLVED: frozenset(),
}


def _validate_provenance(
    draft: RepresentationDraft,
    ledger: ClassificationLedger,
    corpus: BoundCorpusSnapshot,
) -> list[str]:
    """Validate provenance as a closed relation, not a one-way check.

    Three obligations, and an edge must satisfy all of them before it counts
    for anything:

    * **forward** — the claim names a declared element and an existing span;
    * **admissible** — the span's accepted disposition permits that role, and a
      prose binding's claim cites text its own chunk actually covers; and
    * **reverse** — every authoritative element carries at least one edge.

    The chunk-locality half is what closes the relation over the 5c projection.
    A prose binding names an exact chunk and a provenance edge names an exact
    span; without joining them, a binding to chunk A could cite a span that
    only ever projected into chunk B, and the candidate would persist governing
    prose that does not contain the text it claims to govern.

    Admissibility is decided *before* an edge joins any coverage set, so an
    inadmissible claim cannot satisfy substantive coverage, supporting linkage,
    or an element's own traceability. An exact duplicate edge is one claim
    recorded twice, not two, and is rejected rather than counted twice.
    """
    findings: list[str] = []
    spans_by_id = {s.span_id: s for s in ledger.spans}
    declared = declared_provenance_targets(draft)
    bindings_by_key = prose_bindings_by_target_key(draft)

    primary_by_span: dict[str, list[tuple[str, ...]]] = {}
    claimed: set[str] = set()
    linked: set[str] = set()
    covered: dict[ProvenanceTargetKind, set[tuple[str, ...]]] = {
        kind: set() for kind in ProvenanceTargetKind
    }
    seen_edges: set[tuple[str, tuple[str, ...], str, str]] = set()

    for claim in draft.provenance:
        tag = f"provenance {claim.target_kind.value}{list(claim.target_key)}"
        edge = (
            claim.target_kind.value,
            claim.target_key,
            claim.span_id,
            claim.role.value,
        )
        if edge in seen_edges:
            findings.append(
                f"{tag}: duplicate provenance edge for span {claim.span_id}"
            )
            continue
        seen_edges.add(edge)

        admissible = True
        if claim.target_key not in declared[claim.target_kind]:
            findings.append(f"{tag}: claim for an undeclared element")
            admissible = False

        span = spans_by_id.get(claim.span_id)
        if span is None:
            findings.append(f"{tag}: unknown span {claim.span_id}")
            continue
        if claim.role not in _ADMISSIBLE_ROLES[span.disposition]:
            findings.append(
                f"{tag}: {claim.role.value} claim on a "
                f"{span.disposition.value} span {claim.span_id}"
            )
            admissible = False

        binding = bindings_by_key.get(claim.target_key)
        if binding is not None and not corpus.covers_span(
            binding.chunk_id, span.leaf_id, span.char_start, span.char_end
        ):
            findings.append(
                f"{tag}: span {claim.span_id} "
                f"[{span.char_start},{span.char_end}) of leaf {span.leaf_id} is not "
                f"covered by bound chunk {binding.chunk_id}"
            )
            admissible = False

        if not admissible:
            continue

        covered[claim.target_kind].add(claim.target_key)
        if claim.role is ProvenanceRole.PRIMARY:
            primary_by_span.setdefault(claim.span_id, []).append(claim.target_key)
            claimed.add(claim.span_id)
        else:
            linked.add(claim.span_id)

    for span_id, owners in sorted(primary_by_span.items()):
        if len(owners) > 1:
            findings.append(
                f"span {span_id}: conflicting primary claims by "
                f"{sorted(str(list(o)) for o in owners)}"
            )

    # Reverse obligation. A component claiming the span a fact came from does
    # not make that fact traceable; the element carries its own evidence.
    for kind in PROVENANCE_REQUIRED_KINDS:
        for target in sorted(declared[kind] - covered[kind]):
            findings.append(
                f"{kind.value} {list(target)}: no provenance to a 5c leaf subspan"
            )

    for span in ledger.spans:
        if (
            span.disposition is SemanticDisposition.SUBSTANTIVE
            and span.span_id not in claimed
        ):
            findings.append(f"span {span.span_id}: substantive but unclaimed")
        elif (
            span.disposition is SemanticDisposition.SUPPORTING_AUTHORITY
            and span.span_id not in claimed | linked
        ):
            findings.append(f"span {span.span_id}: supporting authority but unlinked")

    return findings


def _validate_duplicated_fact_authority(
    draft: RepresentationDraft, ledger: ClassificationLedger
) -> list[str]:
    """One source statement may not become two copies of the same authority.

    ADR-005d Decision 5 requires a duplicated-fact projection to fail. The
    per-scope duplicate check above cannot see this case: it compares facts
    *within* one component's scope, so two sibling components each holding an
    equivalent fact are two separate scopes and each looks clean.

    That gap is real and was found by building it. A disjunctive trigger —
    Suffocation's *"When a creature runs out of breath **or** is choking, it
    gains 1 Exhaustion level"* — invites an authoring shape with one component
    per arm, each carrying its own copy of the single stated consequence. The
    whole representation validated, while publishing two accrual claims where
    the source made one. Labelling one provenance edge ``PRIMARY`` and the other
    ``CONTEXTUAL`` is what let it through, and that labelling is itself the
    defect: the consequence clause *states* both facts, so calling it merely
    contextual for one of them is false about where the authority came from.

    **The rule, kept as narrow as the defect.** Two *different* components of one
    record may not hold facts with the same content-derived key when both draw
    that fact from the **same substantive span**. All three conditions are
    required, and each one is load-bearing:

    * **Different components.** Two options of one component are mutually
      exclusive alternatives, not a repeat — the per-scope check already says so,
      and this must not contradict it. Option facts resolve to their owning
      component here, so a choice is never reported.
    * **Equivalent fact, not merely equal family.** Keyed by ``fact_key``, the
      same content-derived key persistence and override targeting use.
    * **Shared substantive span.** The same mechanic stated by two genuinely
      different rules is normal authority, so two components holding an
      equivalent fact from *different* spans is left alone. Cross-record
      duplication is likewise not this rule's business.

    Deliberately **not** global cross-component fact uniqueness, and deliberately
    not derived by reading positions out of a provenance target key: the sites
    are built by walking the declared components, so a key's shape can change
    without silently changing what this rule means. The role on the edge is not
    consulted at all — the duplication is the same defect whichever label it
    wears.
    """
    # Built from the declared components, never parsed back out of target keys.
    sites: dict[tuple[str, ...], tuple[str, str, str]] = {}
    for component in draft.components:
        owner = (component.record_key, component.semantic_key)
        for fact in component.facts:
            try:
                key = fact_key(fact)
            except UnknownFactFamilyError:
                continue
            sites[fact_target_key(*owner, fact)] = (*owner, key)
        for option in component.options:
            for fact in option.facts:
                try:
                    key = fact_key(fact)
                except UnknownFactFamilyError:
                    continue
                sites[fact_target_key(*owner, fact, option.semantic_key)] = (
                    *owner,
                    key,
                )

    substantive = {
        span.span_id
        for span in ledger.spans
        if span.disposition is SemanticDisposition.SUBSTANTIVE
    }
    by_span: dict[str, set[tuple[str, str, str]]] = {}
    for claim in draft.provenance:
        if claim.target_kind is not ProvenanceTargetKind.FACT:
            continue
        if claim.span_id not in substantive:
            continue
        site = sites.get(claim.target_key)
        if site is not None:
            by_span.setdefault(claim.span_id, set()).add(site)

    findings: list[str] = []
    for span_id in sorted(by_span):
        holders: dict[tuple[str, str], set[str]] = {}
        for record_key, component_key, key in by_span[span_id]:
            holders.setdefault((record_key, key), set()).add(component_key)
        for (record_key, key), components in sorted(holders.items()):
            if len(components) > 1:
                findings.append(
                    f"record {record_key}: fact {key} is stated once by span "
                    f"{span_id} but held by sibling components "
                    f"{sorted(components)}; one source statement may not become "
                    "two copies of the same authority"
                )
    return findings


def _validate_ammunition_supplies(draft: RepresentationDraft) -> list[str]:
    """Each narrowed ``ammunition_supply`` names accepted Ammunition weapons of
    its own kind, and no weapon is claimed by two narrowed rows of one kind.

    Schema 20 (CRD Issue 15c C7). Relational, so it lives here rather than in
    the intrinsic invariant manifest: whether a reference resolves, and to
    which weapon-side ammunition, is a property of the rest of the draft.
    """
    weapon_kinds: dict[tuple[str, str], set[AmmunitionKind]] = {}
    supplies: list[tuple[str, AmmunitionSupplyFact]] = []
    refused: set[tuple[str, str]] = set()
    components = {(c.record_key, c.semantic_key) for c in draft.components}
    for component in draft.components:
        key = (component.record_key, component.semantic_key)
        facts = (*component.facts, *(f for o in component.options for f in o.facts))
        for fact in facts:
            # Only structure the fact's own invariants admitted: a refused
            # fact is reported by _validate_components and never read here.
            if type(fact) in (WeaponPropertyFact, AmmunitionSupplyFact) and (
                fact_invariant_violations(fact)
            ):
                refused.add(key)
                continue
            if (
                type(fact) is WeaponPropertyFact
                and fact.weapon_property is WeaponProperty.AMMUNITION
                and fact.ammunition is not None
            ):
                weapon_kinds.setdefault(key, set()).add(fact.ammunition)
            elif type(fact) is AmmunitionSupplyFact:
                supplies.append((f"component {key[0]}/{key[1]}", fact))

    findings: list[str] = []
    claimed: dict[tuple[AmmunitionKind, tuple[str, str]], str] = {}
    for tag, supply in supplies:
        for ref in supply.for_weapons or ():
            target = (ref.record_key, ref.component_key)
            where = f"{tag}: ammunition_supply names {target[0]}/{target[1]}"
            kinds = weapon_kinds.get(target)
            if target in refused:
                continue  # its own refusal is the finding
            if target not in components:
                findings.append(f"{where}, which is not a component of this draft")
            elif kinds is None:
                findings.append(f"{where}, which has no Ammunition weapon property")
            elif supply.kind not in kinds:
                findings.append(
                    f"{where}, whose ammunition is {sorted(k.value for k in kinds)}, "
                    f"not {supply.kind.value}"
                )
            other = claimed.setdefault((supply.kind, target), tag)
            if other != tag:
                findings.append(
                    f"{where}, already narrowed to by {other}; two {supply.kind.value} "
                    "rows may not both claim one weapon"
                )
    return findings


def _validate_summoned_creature_types(draft: RepresentationDraft) -> list[str]:
    """Each ``summoned_creature_type`` form is a creature profile of this
    draft whose own ``creature_type`` is the fact's ``instead_of``.

    Schema 21 (CRD Issue 15c C8). A creature profile is a component of a
    ``creature`` record carrying ``creature_size``. Relational, on the
    ``ammunition_supply`` terms: only structurally admitted facts are read,
    and a form whose own facts are refused is not judged against them (its
    refusal stays the finding).

    The reference names a component, not an option or a condition, so only
    the component's unconditional profile can satisfy it: a size or type
    held in an option arm, under the component's ``applies_when`` or under
    the fact's own qualifier is conditional authority, and the form refuses
    rather than being read as fixed.
    """
    kinds = {r.semantic_key: r.kind for r in draft.records}
    sized: set[tuple[str, str]] = set()
    types: dict[tuple[str, str], list[CreatureTypeFact]] = {}
    sources: list[tuple[str, SummonedCreatureTypeFact]] = []
    refused: set[tuple[str, str]] = set()
    conditional: set[tuple[str, str]] = set()
    components = {(c.record_key, c.semantic_key) for c in draft.components}
    for component in draft.components:
        key = (component.record_key, component.semantic_key)
        scoped = (
            *((f, "") for f in component.facts),
            *((f, o.semantic_key) for o in component.options for f in o.facts),
        )
        for fact, option_key in scoped:
            if type(fact) in (
                CreatureSizeFact,
                CreatureTypeFact,
                SummonedCreatureTypeFact,
            ) and (fact_invariant_violations(fact)):
                refused.add(key)
                continue
            if type(fact) is SummonedCreatureTypeFact:
                sources.append((f"component {key[0]}/{key[1]}", fact))
            elif type(fact) in (CreatureSizeFact, CreatureTypeFact) and (
                option_key
                or component.applies_when is not None
                or component.qualifier_for(fact, option_key) is not None
            ):
                conditional.add(key)
            elif type(fact) is CreatureSizeFact:
                sized.add(key)
            elif type(fact) is CreatureTypeFact:
                types.setdefault(key, []).append(fact)

    findings: list[str] = []
    for tag, source in sources:
        for ref in source.forms:
            target = (ref.record_key, ref.component_key)
            where = f"{tag}: summoned_creature_type names {target[0]}/{target[1]}"
            if target in refused:
                continue  # its own refusal is the finding
            if target not in components:
                findings.append(f"{where}, which is not a component of this draft")
            elif target in conditional:
                findings.append(
                    f"{where}, whose creature_size or creature_type is held in an "
                    "option or under a condition, so the component states no fixed "
                    "profile"
                )
            elif kinds.get(target[0]) is not RecordKind.CREATURE or (
                target not in sized
            ):
                findings.append(f"{where}, which is not a creature profile")
            elif [t.type for t in types.get(target, [])] != [source.instead_of]:
                stated = sorted(
                    (
                        t.type.value
                        if t.type
                        else f"choice {[c.value for c in t.type_choice]}"
                    )
                    for t in types.get(target, [])
                )
                findings.append(
                    f"{where}, whose creature_type is {stated}, not exactly "
                    f"{source.instead_of.value}"
                )
    return findings


def _validate_creature_speeds(draft: RepresentationDraft) -> list[str]:
    """``creature_speed`` facts sit only on a creature profile, one per mode in
    each scope, and a GameMaster's choice offers at least two speeds.

    Schema 23 (#211 M2b3c). A creature profile is a component of a
    ``creature`` record carrying ``creature_size``, on the ``creature_skills``
    terms. A scope is the speeds that apply together: the true form (no
    condition), each named form, each variant, each least spell level, and the
    GameMaster's choice set. Within one scope a mode is stated at most once.
    Only structurally admitted facts are read; a refused fact, or a component
    whose ``creature_size`` is refused, is not judged (each refusal stays the
    finding).
    """
    kinds = {r.semantic_key: r.kind for r in draft.records}
    findings: list[str] = []
    for component in draft.components:
        facts = (*component.facts, *(f for o in component.options for f in o.facts))
        sizes = [f for f in facts if type(f) is CreatureSizeFact]
        if any(fact_invariant_violations(f) for f in sizes):
            continue  # its own refusal is the finding
        speeds = [
            f
            for f in facts
            if type(f) is CreatureSpeedFact and not fact_invariant_violations(f)
        ]
        if not speeds:
            continue
        where = f"component {component.record_key}/{component.semantic_key}"
        if kinds.get(component.record_key) is not RecordKind.CREATURE or not sizes:
            findings.append(
                f"{where}: creature_speed sits only on a creature profile (a "
                "creature record's component carrying creature_size)"
            )
        scopes: dict[tuple[object, ...], list[str]] = {}
        for f in speeds:
            key = (f.form, f.variant, f.minimum_spell_level, f.gamemaster_choice)
            scopes.setdefault(key, []).append(f.mode.value)
        for scope, modes in sorted(scopes.items(), key=lambda kv: repr(kv[0])):
            if len(modes) != len(set(modes)):
                findings.append(
                    f"{where}: states a speed mode twice in one scope "
                    f"{scope!r}: {sorted(modes)}"
                )
        choices = [f for f in speeds if f.gamemaster_choice]
        if len(choices) == 1:
            findings.append(
                f"{where}: a GameMaster's choice of speed offers at least two " "speeds"
            )
    return findings


def _validate_creature_skills(
    draft: RepresentationDraft, cls: type[Any] = CreatureSkillsFact
) -> list[str]:
    """A ``creature_skills`` fact sits only on a creature profile, at most once.

    Schema 22 (CRD Issue 15b C9). A creature profile is a component of a
    ``creature`` record carrying ``creature_size``, on the
    ``summoned_creature_type`` terms. Only structurally admitted facts are
    read: a refused ``creature_skills`` fact is not counted, and a component
    whose ``creature_size`` is refused is not judged (each refusal stays the
    finding). Schema 24 (CRD Issue 15d C11) holds ``creature_initiative``
    (*cls*) to the same terms, and schema 28 (C16) ``creature_experience_points``.
    """
    family = cls.FAMILY.value
    kinds = {r.semantic_key: r.kind for r in draft.records}
    findings: list[str] = []
    for component in draft.components:
        facts = (*component.facts, *(f for o in component.options for f in o.facts))
        sizes = [f for f in facts if type(f) is CreatureSizeFact]
        if any(fact_invariant_violations(f) for f in sizes):
            continue  # its own refusal is the finding
        skills = [
            f for f in facts if type(f) is cls and not fact_invariant_violations(f)
        ]
        if not skills:
            continue
        where = f"component {component.record_key}/{component.semantic_key}"
        if kinds.get(component.record_key) is not RecordKind.CREATURE or not sizes:
            findings.append(
                f"{where}: {family} sits only on a creature profile (a "
                "creature record's component carrying creature_size)"
            )
        if len(skills) > 1:
            findings.append(
                f"{where}: states {len(skills)} {family} facts; a profile "
                "has at most one"
            )
    return findings


_FEATURE_EFFECT_TYPES: tuple[type, ...] = (
    EffectLastsFact,
    CheckAbilityOptionFact,
    FeatureUsesFact,
    EffectEndsEarlyFact,
    EffectExtensionFact,
    EffectMaximumDurationFact,
    EffectEntryRestrictionFact,
    AttackDamageBonusFact,
    EffectProhibitionFact,
    UnarmoredArmorClassFact,
    ZeroHitPointSaveOptionFact,
    FeatureUseRestorationFact,
    EffectDurationReplacementFact,
    EffectEndsEarlyReplacementFact,
    # Schema 36 (C24): a class feature's own effects, at most once each.
    HeroicInspirationTurnGainFact,
    TurnStartHitPointRegainFact,
    AbilityCheckBonusFact,
    FallDamageReductionFact,
    KillTemporaryHitPointsFact,
    # Schema 37 (C25): auras and conditional immunities, at most once each.
    FeatureAuraFact,
    AuraSaveBonusFact,
    AuraBenefitExclusivityFact,
    AuraSizeReplacementFact,
    AuraConditionImmunityFact,
    ConditionImmunityWhileActiveFact,
    # Schema 38 (C26): a Fighting Style feature's feat choice, and its
    # cantrip option, at most once each.
    FightingStyleFeatChoiceFact,
    FightingStyleCantripOptionFact,
)
#: Schema 32 (CRD Issue 15d C20): each names another class feature's component
#: by its typed reference, holding the named family where one is required.
_FEATURE_REFERENCE_HOLDS: dict[type, tuple[str, type | None]] = {
    ZeroHitPointSaveOptionFact: ("while_active", None),
    FeatureUseRestorationFact: ("uses_of", FeatureUsesFact),
    EffectDurationReplacementFact: ("of", EffectLastsFact),
    EffectEndsEarlyReplacementFact: ("of", EffectEndsEarlyFact),
    # Schema 37 (C25): another feature's aura, or the effect it waits on.
    AuraSizeReplacementFact: ("of", FeatureAuraFact),
    AuraConditionImmunityFact: ("aura", FeatureAuraFact),
    ConditionImmunityWhileActiveFact: ("while_active", None),
}
#: Schema 31 (CRD Issue 15d C19): rest rules, each only on a glossary rule.
_REST_RULE_TYPES: tuple[type, ...] = (
    RestStartRequirementFact,
    RestMinimumDurationFact,
    RestInterruptionFact,
    RestResumptionFact,
    RestActivityFact,
)
#: Where each rest family sits: the glossary rule of its rest, or (a rest
#: alternative such as Elf Trance, a gain on finishing one such as Human
#: Resourceful) the species trait that grants it; and the Heroic Inspiration
#: limit, the general rule that states it.
#: Schema 40 (C28): a placed family a second record kind also prints. A
#: species' Bonus Action grant is Adrenaline Rush's Dash.
_ALSO_PLACED: dict[type, tuple[RecordKind, str]] = {
    BonusActionGrantFact: (RecordKind.SPECIES, "a class feature or species"),
    # Schema 40 (C28): a class feature's per-use options (Cunning Strike).
    EffectOptionChoiceFact: (
        RecordKind.CLASS_FEATURE,
        "a glossary rule or class feature",
    ),
    # Schema 40 (C28): Sacred Weapon's light, beside the items'.
    LightEmissionFact: (RecordKind.CLASS_FEATURE, "equipment or a class feature"),
    # Schema 40 (C28): a background's Equipment line, beside a class's kit.
    StartingEquipmentFact: (RecordKind.BACKGROUND, "a class or background"),
    # Schema 40 (C28): Sacred Weapon's endings, beside Dodge's and Hide's.
    EffectEndsOnFact: (RecordKind.CLASS_FEATURE, "a glossary rule or class feature"),
}
_REST_PLACEMENT: dict[type, tuple[RecordKind, str]] = {
    **{cls: (RecordKind.GLOSSARY_RULE, "a glossary rule") for cls in _REST_RULE_TYPES},
    RestAlternativeFact: (RecordKind.SPECIES, "a species"),
    HeroicInspirationGainFact: (RecordKind.SPECIES, "a species"),
    HeroicInspirationLimitFact: (RecordKind.GENERAL_RULE, "a general rule"),
    # Schema 32 (C20): the Hit Point ceiling, on the general rule printing it.
    HitPointCeilingFact: (RecordKind.GENERAL_RULE, "a general rule"),
    # Schema 33 (C21): a Regeneration trait, on the creature printing it.
    CreatureRegenerationFact: (RecordKind.CREATURE, "a creature"),
    # Schema 35 (C23): the one-die limit binds every roll, so it sits on the
    # general rule printing it.
    AdvantageDieAlterationLimitFact: (RecordKind.GENERAL_RULE, "a general rule"),
    # Schema 35 (C23): the Unarmed Strike's own attack, on the glossary rule
    # printing it.
    AttackReachFact: (RecordKind.GLOSSARY_RULE, "a glossary rule"),
    # Schema 36 (C24): the Ring of Feather Falling's slowed fall, on the magic
    # item printing it.
    SlowedDescentFact: (RecordKind.MAGIC_ITEM, "a magic item"),
    EffectOptionChoiceFact: (RecordKind.GLOSSARY_RULE, "a glossary rule"),
    FormulaAttackFact: (RecordKind.GLOSSARY_RULE, "a glossary rule"),
    # Schema 37 (C25): the GameMaster's award, on the general rule printing it.
    HeroicInspirationAwardFact: (RecordKind.GENERAL_RULE, "a general rule"),
    # Schema 38 (C26): the Fighting Style feats' category and effects, each on
    # the feat printing it; Loathsome Limbs, on the creature printing it.
    FightingStyleFeatFact: (RecordKind.FEAT, "a feat"),
    WeaponAttackRollBonusFact: (RecordKind.FEAT, "a feat"),
    ArmoredArmorClassBonusFact: (RecordKind.FEAT, "a feat"),
    DamageDieFloorFact: (RecordKind.FEAT, "a feat"),
    ExtraAttackAbilityDamageFact: (RecordKind.FEAT, "a feat"),
    CreatureLimbSeveranceFact: (RecordKind.CREATURE, "a creature"),
    # Schema 39 (C27): Parry, Burst of Ingenuity and Reactive, each on the
    # creature printing it.
    CreatureHitArmorClassReactionFact: (RecordKind.CREATURE, "a creature"),
    CreatureRollBonusReactionFact: (RecordKind.CREATURE, "a creature"),
    CreatureReactionAllowanceFact: (RecordKind.CREATURE, "a creature"),
    # Schema 40 (C28): each on the class feature or glossary rule printing it.
    **{
        cls: (RecordKind.CLASS_FEATURE, "a class feature")
        for cls in (
            ExtraDamageDiceFact,
            WeaponSetBenefitGateFact,
            BonusActionGrantFact,
            DamageDieOptionFact,
            AbilitySubstitutionFact,
            FailedCheckBonusFact,
            FeatureUseCostFact,
            OptionUseCostFact,
            UnmovedThisTurnRequirementFact,
            HitDamageReductionReactionFact,
            FeatureSaveDcFact,
            CreatureDetectionFact,
            HealingPoolFact,
            HalfSpeedUnprovokedMoveFact,
            SaveRiderFact,
            TurnRiderFact,
            FeatureTriggerFact,
            DieCostFact,
            ImbuedWeaponFact,
            BonusActionPackageFact,
            BonusDiceDamageFact,
            LanguageGrantFact,
            FeatureOptionSelectionFact,
            WeaponHitExtraDamageFact,
            FollowUpAttackFact,
            DieCostRuleFact,
            ItemPossessionRequirementFact,
            SkillCheckUseFact,
        )
    },
    ItemAdministerFact: (RecordKind.EQUIPMENT, "equipment"),
    MagicalEffectFact: (RecordKind.SPECIES, "a species"),
    CarryingCapacityFact: (RecordKind.GLOSSARY_RULE, "a glossary rule"),
    CarryingSizeBonusFact: (RecordKind.SPECIES, "a species"),
    OverCarrySpeedLimitFact: (RecordKind.GLOSSARY_RULE, "a glossary rule"),
    EffectEndsOnFact: (RecordKind.GLOSSARY_RULE, "a glossary rule or class feature"),
    SpeciesActivationFact: (RecordKind.SPECIES, "a species"),
    SizeAllowanceFact: (RecordKind.SPECIES, "a species"),
    CharacterSizeFact: (RecordKind.SPECIES, "a species"),
    TraitChoiceFact: (RecordKind.SPECIES, "a species"),
    AreaSaveAttackFact: (RecordKind.SPECIES, "a species"),
    ItemUsesFact: (RecordKind.EQUIPMENT, "equipment"),
    ItemStabilizationFact: (RecordKind.EQUIPMENT, "equipment"),
    LightEmissionFact: (RecordKind.EQUIPMENT, "equipment"),
    AreaHazardFact: (RecordKind.EQUIPMENT, "equipment"),
    **{
        cls: (RecordKind.EQUIPMENT, "equipment")
        for cls in (
            ThrownItemSaveFact,
            BurningAreaFact,
            FuelDurationFact,
            BindingFact,
            ItemWeaponUseFact,
            KindlingFact,
            LightModeFact,
            SoundFact,
            ItemCheckBonusFact,
            CoinValuesFact,
            CoinWeightFact,
            GearCatalogueFact,
            ThrownRestraintFact,
            PackContentsFact,
        )
    },
    ArmorDonDoffFact: (RecordKind.GENERAL_RULE, "a general rule"),
    StartingEquipmentFact: (RecordKind.CLASS, "a class or background"),
    UnarmedStrikeOptionFact: (RecordKind.GLOSSARY_RULE, "a glossary rule"),
    GrappleEscapeFact: (RecordKind.GLOSSARY_RULE, "a glossary rule"),
    HitPointDiceSpendFact: (RecordKind.GLOSSARY_RULE, "a glossary rule"),
}
#: Schema 40 (C28): a rest benefit sits on the glossary rule of its rest or the
#: general rule printing it (Temporary Hit Points), each kind once.
_REST_BENEFIT_KINDS: frozenset[RecordKind] = frozenset(
    {RecordKind.GLOSSARY_RULE, RecordKind.GENERAL_RULE}
)
#: Schema 34 (CRD Issue 15d C22): a character's sheet grants, each only on the
#: species trait, class feature or feat granting it; any number per component
#: (Dragonborn Damage Resistance states one per ancestry).
_SHEET_GRANT_TYPES: tuple[type, ...] = (
    SpeedGrantFact,
    SpeedIncreaseFact,
    DamageResponseGrantFact,
    ConditionSaveAdvantageFact,
    # Schema 35 (C23): an attack a character's feature grants on being damaged.
    DamageTriggeredAttackFact,
    # Schema 36 (C24): a trait's zero-HP alternative and its rest-bound uses.
    ZeroHitPointAlternativeFact,
    UsesUntilRestFact,
    UsesByProficiencyBonusFact,
    # Schema 40 (C28): Giant Ancestry's six option-scoped benefits.
    AncestryBenefitFact,
)
_SHEET_GRANT_KINDS: frozenset[RecordKind] = frozenset(
    {RecordKind.SPECIES, RecordKind.CLASS_FEATURE, RecordKind.FEAT}
)
#: Families that qualify a duration, so sit beside an ``effect_lasts``.
_DURATION_QUALIFIERS: tuple[type, ...] = (
    EffectEndsEarlyFact,
    EffectExtensionFact,
    EffectMaximumDurationFact,
)
#: Schema 37 (C25): an aura's own benefits, beside the ``feature_aura``.
_AURA_QUALIFIERS: tuple[type, ...] = (
    AuraSaveBonusFact,
    AuraBenefitExclusivityFact,
)


def _validate_feature_effects(draft: RepresentationDraft) -> list[str]:
    """Schema 29 (CRD Issue 15d C17) and 30 (C18): their seven families sit
    only on a class feature's component, each at most once there. A
    ``check_ability_option`` names a component of this release on a class
    feature record as the effect it waits on; a ``feature_uses`` names a
    component of this release holding its column's ``progression_entry`` rows;
    an early end, extension or longest duration sits beside the
    ``effect_lasts`` it qualifies; an entry restriction sits beside the
    ``action_economy`` entry it restricts. Only structurally admitted facts
    are read.

    Schema 31 (C19) adds two class-feature families on the same terms (an
    ``attack_damage_bonus`` carries its own column, so names no other
    component) and four rest families, each only on a glossary rule. The rest facts of
    one record name one rest, and a ``rest_resumption``'s record states a
    ``rest_interruption`` of that rest."""
    kinds = {r.semantic_key: r.kind for r in draft.records}
    present = {(c.record_key, c.semantic_key) for c in draft.components}
    holds = {
        (c.record_key, c.semantic_key, type(f))
        for c in draft.components
        for f in c.all_facts()
    }
    choices = {
        (c.record_key, c.semantic_key): {o.option: o.damage_type for o in f.options}
        for c in draft.components
        for f in c.all_facts()
        if isinstance(f, TraitChoiceFact)
    }
    columns = {
        (c.record_key, c.semantic_key, f.entitlement_key)
        for c in draft.components
        for f in c.all_facts()
        if type(f) is ProgressionEntryFact
    }
    rests: dict[str, set[RestKind]] = {}
    interrupted: set[tuple[str, RestKind]] = set()
    resumed: list[tuple[str, RestKind, str]] = []
    findings: list[str] = []
    for component in draft.components:
        facts = (*component.facts, *(f for o in component.options for f in o.facts))
        where = f"component {component.record_key}/{component.semantic_key}"
        findings += feature_effect_placement_violations(
            facts, kinds.get(component.record_key), where
        )
        for fact in facts:
            if fact_invariant_violations(fact):
                continue
            if isinstance(fact, (*_REST_RULE_TYPES, RestDurationFact)):
                rest = cast(Any, fact).rest
                rests.setdefault(component.record_key, set()).add(rest)
                if isinstance(fact, RestInterruptionFact):
                    interrupted.add((component.record_key, rest))
                if isinstance(fact, RestResumptionFact):
                    resumed.append((component.record_key, rest, where))
            if isinstance(fact, FeatureUsesFact):
                pool = fact.count_from
                if (
                    pool.record_key,
                    pool.component_key,
                    fact.entitlement_key,
                ) not in columns:
                    findings.append(
                        f"{where}: feature_uses counts from "
                        f"{pool.record_key}/{pool.component_key} "
                        f"{fact.entitlement_key!r}, which holds no progression_entry "
                        "of that key in this release"
                    )
            if type(fact) in _FEATURE_REFERENCE_HOLDS:
                name, required = _FEATURE_REFERENCE_HOLDS[type(fact)]
                ref = getattr(fact, name)
                target = (ref.record_key, ref.component_key)
                if (
                    target not in present
                    or kinds.get(ref.record_key) is not RecordKind.CLASS_FEATURE
                    or ref.record_key == component.record_key
                    or (required and (*target, required) not in holds)
                ):
                    findings.append(
                        f"{where}: {cast(Any, fact).FAMILY.value}.{name} names "
                        f"{ref.record_key}/{ref.component_key}, which is no other "
                        "class feature's component of this release"
                        + (
                            f" holding {cast(Any, required).FAMILY.value}"
                            if required
                            else ""
                        )
                    )
            multiple = (
                fact.hit_points_on_success
                if isinstance(fact, ZeroHitPointSaveOptionFact)
                else (
                    fact.reduced_by
                    if isinstance(fact, FallDamageReductionFact)
                    else (
                        fact.plus_level
                        if isinstance(fact, KillTemporaryHitPointsFact)
                        else None
                    )
                )
            )
            if multiple is not None:
                cls_key = multiple.class_record_key
                if kinds.get(cls_key) is not RecordKind.CLASS:
                    findings.append(
                        f"{where}: {cast(Any, fact).FAMILY.value} counts the level "
                        f"of {cls_key}, which is no class of this release"
                    )
            chosen = getattr(fact, "chosen", None)
            if type(fact) in _SHEET_GRANT_TYPES and chosen is not None:
                ref = chosen.choice
                if (ref.record_key, ref.component_key) not in present:
                    findings.append(
                        f"{where}: {cast(Any, fact).FAMILY.value}.chosen names "
                        f"{ref.record_key}/{ref.component_key}, which is no "
                        "component of this release"
                    )
            if isinstance(fact, EffectOptionChoiceFact):
                stray = [
                    o
                    for o in fact.options
                    if o == component.semantic_key
                    or (component.record_key, o) not in present
                ]
                if stray:
                    findings.append(
                        f"{where}: effect_option_choice names {stray}, which are "
                        "no other component of this record"
                    )
            if isinstance(fact, CheckAbilityOptionFact):
                ref = fact.while_active
                if (ref.record_key, ref.component_key) not in present or kinds.get(
                    ref.record_key
                ) is not RecordKind.CLASS_FEATURE:
                    findings.append(
                        f"{where}: check_ability_option waits on "
                        f"{ref.record_key}/{ref.component_key}, which is no class "
                        "feature component of this release"
                    )
            findings += _schema_38_references(fact, component, kinds, holds, where)
            findings += _schema_39_references(fact, component, where)
            findings += _schema_40_references(
                fact, component, kinds, present, holds, where, choices
            )
    for record_key, named in sorted(rests.items()):
        if len(named) > 1:
            findings.append(
                f"record {record_key}: its rest facts name "
                f"{sorted(r.value for r in named)}; a rest's record names one rest"
            )
    for record_key, rest, where in resumed:
        if (record_key, rest) not in interrupted:
            findings.append(
                f"{where}: rest_resumption resumes {rest.value} after an "
                "interruption its record does not state"
            )
    return findings


def _schema_38_references(
    fact: object,
    component: ComponentDraft,
    kinds: dict[str, RecordKind],
    holds: set[tuple[str, str, type]],
    where: str,
) -> list[str]:
    """Schema 38 (CRD Issue 15d C26), relational: a cantrip option is instead
    of its own record's Fighting Style feat choice and names two class
    records; Two-Weapon Fighting's extra attack is a component holding
    ``light_extra_attack``; a limb severance becomes a creature and sits beside
    the usage of its own entry. Only structurally admitted facts reach here."""
    findings: list[str] = []
    if isinstance(fact, FightingStyleCantripOptionFact):
        ref = fact.instead_of
        if (
            ref.record_key != component.record_key
            or ref.component_key == component.semantic_key
            or (ref.record_key, ref.component_key, FightingStyleFeatChoiceFact)
            not in holds
        ):
            findings.append(
                f"{where}: fighting_style_cantrip_option.instead_of names "
                f"{ref.record_key}/{ref.component_key}, which is no other "
                "component of this record holding fighting_style_feat_choice"
            )
        for name in ("spell_list_of", "counts_as_spells_of"):
            key = getattr(fact, name)
            if kinds.get(key) is not RecordKind.CLASS:
                findings.append(
                    f"{where}: fighting_style_cantrip_option.{name} names {key}, "
                    "which is no class of this release"
                )
    if isinstance(fact, ExtraAttackAbilityDamageFact):
        ref = fact.of
        if (ref.record_key, ref.component_key, LightExtraAttackFact) not in holds:
            findings.append(
                f"{where}: extra_attack_ability_damage.of names "
                f"{ref.record_key}/{ref.component_key}, which is no component of "
                "this release holding light_extra_attack"
            )
    if isinstance(fact, CreatureLimbSeveranceFact):
        if kinds.get(fact.becomes) is not RecordKind.CREATURE:
            findings.append(
                f"{where}: creature_limb_severance becomes {fact.becomes}, which "
                "is no creature of this release"
            )
        if not any(
            type(f) is CreatureEntryUsageFact
            and f.entry == fact.entry
            and f.section is fact.section
            for f in component.all_facts()
        ):
            findings.append(
                f"{where}: creature_limb_severance sits beside the "
                f"creature_entry_usage of its entry {fact.entry!r}"
            )
    return findings


def _schema_40_references(
    fact: object,
    component: ComponentDraft,
    kinds: dict[str, RecordKind],
    present: set[tuple[str, str]],
    holds: set[tuple[str, str, type]],
    where: str,
    choices: dict[tuple[str, str], dict[str, Any]] | None = None,
) -> list[str]:
    """Schema 40 (CRD Issue 15d C28), relational. Every component a C28 fact
    names exists and holds the family its meaning needs; every record and class
    it names is one of this release; and each fact sits beside the accepted
    facts it relies on (a grapple's Grappled, a Reaction's ``action_economy``,
    a failed-check bonus's cost). Only structurally admitted facts reach here.

    Typed choices are coherent: any fact's ``chosen`` naming a component that
    holds a ``trait_choice`` names one of its options (accepted facts too: C27's
    Damage Resistance grants), and a ``damage_type_from`` choice gives a type
    on every option."""
    findings: list[str] = []
    family = getattr(fact, "FAMILY", None)
    name = family.value if family is not None else type(fact).__name__
    beside = {type(f) for f in component.all_facts()}
    choices = choices or {}
    chosen = getattr(fact, "chosen", None)
    if chosen is not None and hasattr(chosen, "choice"):
        options = choices.get((chosen.choice.record_key, chosen.choice.component_key))
        if options is not None and chosen.option not in options:
            findings.append(
                f"{where}: {name}.chosen names option {chosen.option!r}, not one "
                f"of {chosen.choice.record_key}/{chosen.choice.component_key}'s "
                "trait_choice options"
            )

    def holding(ref: Any, field: str, required: type) -> None:
        if (ref.record_key, ref.component_key, required) not in holds:
            findings.append(
                f"{where}: {name}.{field} names {ref.record_key}/"
                f"{ref.component_key}, which is no component of this release "
                f"holding {cast(Any, required).FAMILY.value}"
            )

    def a_class(key: str | None, field: str) -> None:
        if key is not None and kinds.get(key) is not RecordKind.CLASS:
            findings.append(f"{where}: {name}.{field} names {key}, no class")

    def records(keys: tuple[str, ...], field: str) -> None:
        for key in keys:
            if key not in kinds:
                findings.append(f"{where}: {name}.{field} names {key}, no record")

    if isinstance(fact, ActionAllowanceFact):
        if fact.instead_of is not None:
            holding(fact.instead_of, "instead_of", ActionAllowanceFact)
        records(fact.excluding, "excluding")
    if isinstance(fact, HealingFact):
        a_class(fact.plus_class_level, "plus_class_level")
    if isinstance(fact, BonusActionGrantFact):
        records(fact.grants, "grants")
    if (
        isinstance(
            fact, (BonusActionGrantFact, DamageDieOptionFact, AbilitySubstitutionFact)
        )
        and fact.while_gate is not None
    ):
        holding(fact.while_gate, "while_gate", WeaponSetBenefitGateFact)
    if isinstance(fact, GrappleEscapeFact):
        holding(fact.escape_dc_of, "escape_dc_of", UnarmedStrikeOptionFact)
    if isinstance(fact, FeatureUseCostFact):
        holding(fact.uses_of, "uses_of", FeatureUsesFact)
    if isinstance(fact, OptionUseCostFact):
        ref = fact.option
        if (ref.record_key, ref.component_key) not in present or kinds.get(
            ref.record_key
        ) is not RecordKind.CLASS_FEATURE:
            findings.append(
                f"{where}: {name}.option names {ref.record_key}/"
                f"{ref.component_key}, no class feature component of this release"
            )
        if FeatureUsesFact not in beside:
            findings.append(f"{where}: {name} sits beside the feature_uses it spends")
    if isinstance(fact, SaveRiderFact):
        holding(fact.dc_of, "dc_of", FeatureSaveDcFact)
    if isinstance(fact, TurnRiderFact) and fact.dc_of is not None:
        holding(fact.dc_of, "dc_of", FeatureSaveDcFact)
    if isinstance(fact, DieCostFact):
        holding(fact.forgone_from, "forgone_from", ExtraDamageDiceFact)
    if isinstance(fact, BonusDiceDamageFact):
        holding(fact.count_of, "count_of", AttackDamageBonusFact)
        records((fact.while_active,), "while_active")
        records((fact.after_using,), "after_using")
    if isinstance(fact, FeatureOptionSelectionFact):
        for option in fact.options:
            if (component.record_key, option) not in present or option == (
                component.semantic_key
            ):
                findings.append(
                    f"{where}: {name}.options names {option!r}, no sibling "
                    "component of this record"
                )
    if isinstance(fact, DieCostRuleFact):
        holding(fact.forgone_from, "forgone_from", ExtraDamageDiceFact)
    if isinstance(fact, SkillCheckUseFact) and fact.tool is not None:
        holding(fact.tool, "tool", ToolEntryFact)
    if isinstance(fact, ItemPossessionRequirementFact):
        ref = fact.item
        if (ref.record_key, ref.component_key) not in present or kinds.get(
            ref.record_key
        ) is not RecordKind.EQUIPMENT:
            findings.append(
                f"{where}: {name}.item names {ref.record_key}/{ref.component_key}, "
                "no equipment component of this release"
            )
    if isinstance(fact, FuelDurationFact) and fact.extinguish_action is not None:
        records((fact.extinguish_action,), "extinguish_action")
    if isinstance(fact, LanguageGrantFact):
        for ref in fact.from_tables:
            if (ref.record_key, ref.component_key) not in present:
                findings.append(
                    f"{where}: {name}.from_tables names {ref.record_key}/"
                    f"{ref.component_key}, no component of this release"
                )
    if isinstance(fact, AreaHazardFact):
        records((fact.action,), "action")
    if isinstance(fact, AncestryBenefitFact):
        options = choices.get(
            (fact.chosen.choice.record_key, fact.chosen.choice.component_key)
        )
        if options is None:
            findings.append(f"{where}: {name}.chosen names no trait_choice")
        elif (
            fact.chosen.option in options
            and options[fact.chosen.option] != fact.damage_type
        ):
            # Both ways: a typed option's benefit names that type; an untyped
            # option's names none.
            findings.append(
                f"{where}: {name}.damage_type is not option "
                f"{fact.chosen.option}'s damage type"
            )
    if isinstance(fact, SpeciesActivationFact) and fact.takes is not None:
        records((fact.takes,), "takes")
    if isinstance(fact, BonusActionPackageFact):
        records(fact.takes, "takes")
        if fact.uses_of is not None:
            holding(fact.uses_of, "uses_of", FeatureUsesFact)
        if (fact.uses_of is None) == (FeatureUseCostFact not in beside):
            findings.append(
                f"{where}: {name} is charged by its own cost or by the "
                "feature_use_cost beside, exactly one"
            )
    if isinstance(fact, (BurningAreaFact, SoundFact)):
        records((fact.action,), "action")
    if isinstance(fact, ItemCheckFact) and fact.action is not None:
        records((fact.action,), "action")
    if isinstance(fact, LightModeFact) and LightEmissionFact not in beside:
        findings.append(f"{where}: {name} sits beside the light_emission it dims")
    equipment = [
        *(fact.in_any_of if isinstance(fact, FuelDurationFact) else ()),
        *(
            r.component
            for r in (fact.rows if isinstance(fact, GearCatalogueFact) else ())
            if r.component is not None
        ),
        *(
            c.component
            for c in (fact.contents if isinstance(fact, PackContentsFact) else ())
        ),
        *(
            r
            for r in (
                (fact.holds_item, fact.requires_item)
                if isinstance(fact, GearRuleFact)
                else ()
            )
            if r is not None
        ),
    ]
    if isinstance(fact, ThrownItemSaveFact) and fact.starts_burning is not None:
        holding(fact.starts_burning, "starts_burning", DamageFact)
    if isinstance(fact, GearRuleFact):
        records((*((fact.action,) if fact.action else ()), *fact.for_rules), "action")
    if isinstance(fact, FlightRuleFact) and fact.hover_holds_against is not None:
        holding(fact.hover_holds_against, "hover_holds_against", FlightRuleFact)
    if isinstance(fact, ArmorDonDoffFact):
        records((fact.shield_action,), "shield_action")
    if isinstance(fact, MagicalEffectFact) and not any(
        getattr(b, "FAMILY", None) == fact.of_family for b in beside
    ):
        findings.append(
            f"{where}: {name} labels {fact.of_family.value} magical, which this "
            "component does not hold"
        )
    for ref in equipment:
        if (ref.record_key, ref.component_key) not in present or kinds.get(
            ref.record_key
        ) is not RecordKind.EQUIPMENT:
            findings.append(
                f"{where}: {name} names {ref.record_key}/{ref.component_key}, no "
                "equipment component of this release"
            )
    if isinstance(fact, HealingFact) and fact.die_from is not None:
        holding(fact.die_from, "die_from", DamageDieOptionFact)
    if isinstance(fact, AreaSaveAttackFact):
        holding(fact.damage_type_from, "damage_type_from", TraitChoiceFact)
        ref = fact.damage_type_from
        typed = choices.get((ref.record_key, ref.component_key), {})
        if any(t is None for t in typed.values()):
            findings.append(
                f"{where}: {name}.damage_type_from names {ref.record_key}/"
                f"{ref.component_key}, whose options do not each give a damage type"
            )
    if isinstance(fact, StartingEquipmentFact):
        for kit in fact.options:
            for item in kit.items:
                for ref in item.any_of:
                    if (
                        ref.record_key,
                        ref.component_key,
                    ) not in present or not ref.record_key.startswith("equipment."):
                        findings.append(
                            f"{where}: {name} option {kit.label} names "
                            f"{ref.record_key}/{ref.component_key}, no equipment "
                            "component of this release"
                        )
    if isinstance(fact, LightEmissionFact) and fact.fuel is not None:
        ref = fact.fuel
        if (ref.record_key, ref.component_key) not in present or kinds.get(
            ref.record_key
        ) is not RecordKind.EQUIPMENT:
            findings.append(
                f"{where}: {name}.fuel names {ref.record_key}/{ref.component_key}, "
                "no equipment component of this release"
            )
    if isinstance(fact, ItemStabilizationFact):
        records((fact.action,), "action")
        if ItemUsesFact not in beside:
            findings.append(f"{where}: {name} sits beside the item_uses it spends")
    if isinstance(fact, FailedCheckBonusFact) and FeatureUseCostFact not in beside:
        findings.append(f"{where}: {name} sits beside the feature_use_cost it spends")
    if isinstance(fact, HitDamageReductionReactionFact):
        a_class(fact.reduction_plus_class_level, "reduction_plus_class_level")
        if not any(
            type(f) is ActionEconomyFact and f.cost is ActionCost.REACTION
            for f in component.all_facts()
        ):
            findings.append(f"{where}: {name} sits beside its Reaction action_economy")
        if fact.redirect is not None:
            holding(
                fact.redirect.cost_uses_of, "redirect.cost_uses_of", FeatureUsesFact
            )
            holding(fact.redirect.save_dc_of, "redirect.save_dc_of", FeatureSaveDcFact)
            holding(
                fact.redirect.damage_die_of,
                "redirect.damage_die_of",
                DamageDieOptionFact,
            )
    if isinstance(fact, HealingPoolFact):
        a_class(fact.pool.class_record_key, "pool")
    if (
        isinstance(fact, UnarmedStrikeOptionFact)
        and fact.requires_free_hand
        and not any(
            type(f) is ConditionEffectFact and f.condition is ConditionKind.GRAPPLED
            for f in component.all_facts()
        )
    ):
        findings.append(f"{where}: a grapple option sits beside its Grappled")
    return findings


def _schema_39_references(
    fact: object, component: ComponentDraft, where: str
) -> list[str]:
    """Schema 39 (CRD Issue 15d C27), relational: a roll bonus Reaction's uses
    are the ``creature_entry_usage`` of its own entry, which sits on the same
    component (Burst of Ingenuity's printed 2/Day), so the family never
    restates them. Parry prints no uses and needs none. Only structurally
    admitted facts reach here."""
    if isinstance(fact, CreatureRollBonusReactionFact) and not any(
        type(f) is CreatureEntryUsageFact
        and f.entry == fact.entry
        and f.section is fact.section
        for f in component.all_facts()
    ):
        return [
            f"{where}: creature_roll_bonus_reaction sits beside the "
            f"creature_entry_usage of its entry {fact.entry!r}"
        ]
    return []


def _reaction_attack_and_reroll_cost_violations(
    facts: Sequence[object], where: str
) -> list[str]:
    """Schema 35 (CRD Issue 15d C23), component-local: a
    ``damage_triggered_attack`` sits beside the Reaction and the one attack it
    is taken with (``action_economy`` reaction, ``action_allowance`` one
    ``attack_roll`` per owning effect), as the Opportunity Attack's are; and
    spending Heroic Inspiration sits beside the ``die_reroll`` it pays for.
    Only structurally admitted facts are read."""
    admitted = [f for f in facts if not fact_invariant_violations(f)]
    findings: list[str] = []
    if any(type(f) is DamageTriggeredAttackFact for f in admitted) and not (
        any(
            type(f) is ActionEconomyFact and f.cost is ActionCost.REACTION
            for f in admitted
        )
        and any(
            type(f) is ActionAllowanceFact
            and f.activity is GrantedActivity.ATTACK_ROLL
            and f.count == 1
            and f.per is AllowanceScope.OWNING_EFFECT
            for f in admitted
        )
    ):
        findings.append(
            f"{where}: damage_triggered_attack sits beside the Reaction and the "
            "one attack roll it is taken with"
        )
    if any(
        type(f) is ResourceExpenditureFact
        and f.resource is ExpendableResource.HEROIC_INSPIRATION
        for f in admitted
    ) and not any(type(f) is DieRerollFact for f in admitted):
        findings.append(
            f"{where}: spending heroic_inspiration sits beside the die_reroll "
            "it pays for"
        )
    return findings


def feature_effect_placement_violations(
    facts: Sequence[object], record_kind: RecordKind | None, where: str
) -> list[str]:
    """The component-local half of the schema 29-31 feature-effect rules: each
    family only on a class feature, at most once per component, a duration
    qualifier beside its ``effect_lasts`` and an entry restriction beside its
    ``action_economy``; and (schema 31) each rest family only on a glossary
    rule (a rest alternative only on a species), at most once per component;
    and (schema 33) a regeneration only on a creature, at most once; and
    (schema 34) a sheet grant only on a species, class feature or feat.
    Single-sourced: the corpus validator and
    the Rules Package override path (``rules_authority.application``) both ask
    it, so an override cannot leave a state the corpus would refuse. Only
    structurally admitted facts are read."""
    admitted = [
        f
        for f in facts
        if type(f) in (*_FEATURE_EFFECT_TYPES, *_REST_PLACEMENT)
        and not fact_invariant_violations(f)
    ]
    lasts = any(type(f) is EffectLastsFact for f in admitted)
    findings: list[str] = []
    if record_kind not in _SHEET_GRANT_KINDS:
        findings += [
            f"{where}: {family} sits only on a species, class feature or feat"
            for family in sorted(
                {
                    cast(Any, f).FAMILY.value
                    for f in facts
                    if type(f) in _SHEET_GRANT_TYPES
                    and not fact_invariant_violations(f)
                }
            )
        ]
    findings += _reaction_attack_and_reroll_cost_violations(facts, where)
    benefits = [
        f
        for f in facts
        if type(f) is RestBenefitFact and not fact_invariant_violations(f)
    ]
    if benefits and record_kind not in _REST_BENEFIT_KINDS:
        findings.append(
            f"{where}: rest_benefit sits only on a glossary or general rule"
        )
    if len({cast(Any, f).kind for f in benefits}) != len(benefits):
        findings.append(f"{where}: states one rest_benefit kind twice")
    # Schema 40 (C28): perception, grapple, Hit Point and light rules, on the
    # rule printing them, each rule (or light level) once.
    for rule_cls, kinds, label, attr in (
        # Hide and the senses are glossary rules; Invisible, a condition.
        (
            PerceptionRuleFact,
            {RecordKind.GLOSSARY_RULE, RecordKind.CONDITION},
            "a glossary rule or condition",
            "rule",
        ),
        (GrappleRuleFact, {RecordKind.GLOSSARY_RULE}, "a glossary rule", "rule"),
        (HitPointRuleFact, _REST_BENEFIT_KINDS, "a glossary or general rule", "rule"),
        (LightLevelFact, _REST_BENEFIT_KINDS, "a glossary or general rule", "level"),
        (FeatRuleFact, {RecordKind.FEAT}, "a feat", "rule"),
        (ItemCheckFact, {RecordKind.EQUIPMENT}, "equipment", "use"),
        (ImprovisedWeaponFact, {RecordKind.GLOSSARY_RULE}, "a glossary rule", "rule"),
        (FlightRuleFact, {RecordKind.GLOSSARY_RULE}, "a glossary rule", "rule"),
        (GearRuleFact, {RecordKind.EQUIPMENT}, "equipment", "rule"),
    ):
        family = rule_cls.FAMILY.value
        # Not ``admitted``: that holds only the feature-effect and placed types.
        rules = [
            f for f in facts if type(f) is rule_cls and not fact_invariant_violations(f)
        ]
        if rules and record_kind not in kinds:
            findings.append(f"{where}: {family} sits only on {label}")
        if len({getattr(f, attr) for f in rules}) != len(rules):
            findings.append(f"{where}: states one {family} twice")
    for cls, (kind, label) in _REST_PLACEMENT.items():
        family = cls.FAMILY.value  # type: ignore[attr-defined]
        stated = [f for f in admitted if type(f) is cls]
        also, also_label = _ALSO_PLACED.get(cls, (kind, label))
        if stated and record_kind is not kind and record_kind is not also:
            findings.append(f"{where}: {family} sits only on {also_label}")
        if len(stated) > 1:
            findings.append(
                f"{where}: states {len(stated)} {family} facts; a component "
                "has at most one"
            )
    for cls in _FEATURE_EFFECT_TYPES:
        family = cls.FAMILY.value  # type: ignore[attr-defined]
        stated = [f for f in admitted if type(f) is cls]
        if not stated:
            continue
        if cls in _AURA_QUALIFIERS and not any(
            type(f) is FeatureAuraFact for f in admitted
        ):
            findings.append(f"{where}: {family} sits beside the feature_aura it is of")
        if cls in _DURATION_QUALIFIERS and not lasts:
            findings.append(
                f"{where}: {family} sits beside the effect_lasts it qualifies"
            )
        if cls is EffectEntryRestrictionFact and not any(
            type(f) is ActionEconomyFact for f in facts
        ):
            findings.append(
                f"{where}: {family} sits beside the action_economy entry it restricts"
            )
        if record_kind is not RecordKind.CLASS_FEATURE:
            findings.append(f"{where}: {family} sits only on a class feature")
        if len(stated) > 1:
            findings.append(
                f"{where}: states {len(stated)} {family} facts; a component "
                "has at most one"
            )
    return findings


def _validate_created_creature_turns(draft: RepresentationDraft) -> list[str]:
    """A ``created_creature_turn`` fact sits on a creating effect's component,
    at most once, and never on a creature profile (a component carrying
    ``creature_size``): the effect, not the stat block, places the creature.

    Schema 24 (CRD Issue 15d C11). Only structurally admitted facts are read.
    """
    findings: list[str] = []
    for component in draft.components:
        facts = (*component.facts, *(f for o in component.options for f in o.facts))
        turns = [
            f
            for f in facts
            if type(f) is CreatedCreatureTurnFact and not fact_invariant_violations(f)
        ]
        if not turns:
            continue
        where = f"component {component.record_key}/{component.semantic_key}"
        if any(type(f) is CreatureSizeFact for f in facts):
            findings.append(
                f"{where}: created_creature_turn sits on the creating effect, "
                "never on a creature profile"
            )
        if len(turns) > 1:
            findings.append(
                f"{where}: states {len(turns)} created_creature_turn facts; an "
                "effect has at most one"
            )
    return findings


#: The component a class's Hit Point Die is printed in (its Core Traits table).
_CORE_TRAITS = "core_traits"


def _validate_hit_point_rules(draft: RepresentationDraft) -> list[str]:
    """The Hit Point maximum families, relationally.

    Schema 25 (CRD Issue 15d C13). ``hit_point_die`` sits on a ``class``
    record's ``core_traits``, at most once per class. ``class_hit_points``
    names a ``class`` record of this draft, at most once per table and class.
    ``hit_point_maximum_increase`` names a ``class`` record when it names
    one. ``level_hit_point_gain`` and ``multiclass_hit_points`` are each
    stated at most once in a release. Only structurally admitted facts are
    read. That every class carries a die and both amounts is content, proven
    per release, not required here.
    """
    kinds = {r.semantic_key: r.kind for r in draft.records}
    findings: list[str] = []
    dice: dict[str, int] = {}
    rows: dict[tuple[str, str], int] = {}
    singles: dict[type[Any], list[str]] = {
        LevelHitPointGainFact: [],
        MulticlassHitPointsFact: [],
    }
    for component in draft.components:
        where = f"component {component.record_key}/{component.semantic_key}"
        for fact in (
            *component.facts,
            *(f for o in component.options for f in o.facts),
        ):
            if fact_invariant_violations(fact):
                continue  # its own refusal is the finding
            if type(fact) is HitPointDieFact:
                dice[component.record_key] = dice.get(component.record_key, 0) + 1
                if (
                    kinds.get(component.record_key) is not RecordKind.CLASS
                    or component.semantic_key != _CORE_TRAITS
                ):
                    findings.append(
                        f"{where}: hit_point_die sits only on a class record's "
                        f"{_CORE_TRAITS}"
                    )
            elif type(fact) in singles:
                singles[type(fact)].append(where)
            named: str | None = None
            if type(fact) is ClassHitPointsFact:
                named = fact.class_key
                rows[(fact.when.value, named)] = (
                    rows.get((fact.when.value, named), 0) + 1
                )
            elif type(fact) is HitPointMaximumIncreaseFact:
                named = fact.class_key
            if named is not None and kinds.get(named) is not RecordKind.CLASS:
                findings.append(
                    f"{where}: {fact.FAMILY.value} names {named}, which is not a "
                    "class record of this draft"
                )
    findings.extend(
        f"record {key}: states {n} hit_point_die facts; a class has at most one"
        for key, n in sorted(dice.items())
        if n > 1
    )
    findings.extend(
        f"class_hit_points: {n} facts state the {when} amount of {key}; a class "
        "has at most one"
        for (when, key), n in sorted(rows.items())
        if n > 1
    )
    for cls, places in singles.items():
        if len(places) > 1:
            findings.append(
                f"{cls.FAMILY.value}: stated {len(places)} times ({sorted(places)}); "
                "a release states it at most once"
            )
    return findings


def _validate_character_advancement_rows(draft: RepresentationDraft) -> list[str]:
    """Schema 26 (CRD Issue 15d C14): a release states each level's Character
    Advancement row at most once. Which levels are stated is content."""
    places: dict[int, list[str]] = {}
    for component in draft.components:
        for fact in (
            *component.facts,
            *(f for o in component.options for f in o.facts),
        ):
            if type(fact) is CharacterAdvancementRowFact and not (
                fact_invariant_violations(fact)
            ):
                places.setdefault(fact.level, []).append(
                    f"{component.record_key}/{component.semantic_key}"
                )
    return [
        f"character_advancement_row: level {level} is stated {len(where)} times "
        f"({sorted(where)}); a release states a level at most once"
        for level, where in sorted(places.items())
        if len(where) > 1
    ]


def _validate_multiclass_entry(draft: RepresentationDraft) -> list[str]:
    """Schema 27 (CRD Issue 15d C15). ``class_primary_ability`` sits on a
    ``class`` record's ``core_traits``, at most once per class;
    ``multiclass_prerequisite`` is stated at most once in a release. Only
    structurally admitted facts are read. That every class states its primary
    ability is content, proven per release."""
    kinds = {r.semantic_key: r.kind for r in draft.records}
    findings: list[str] = []
    abilities: dict[str, int] = {}
    rules: list[str] = []
    for component in draft.components:
        where = f"component {component.record_key}/{component.semantic_key}"
        for fact in (
            *component.facts,
            *(f for o in component.options for f in o.facts),
        ):
            if fact_invariant_violations(fact):
                continue  # its own refusal is the finding
            if type(fact) is ClassPrimaryAbilityFact:
                key = component.record_key
                abilities[key] = abilities.get(key, 0) + 1
                if (
                    kinds.get(key) is not RecordKind.CLASS
                    or component.semantic_key != _CORE_TRAITS
                ):
                    findings.append(
                        f"{where}: class_primary_ability sits only on a class "
                        f"record's {_CORE_TRAITS}"
                    )
            elif type(fact) is MulticlassPrerequisiteFact:
                rules.append(where)
    findings.extend(
        f"record {key}: states {n} class_primary_ability facts; a class has at "
        "most one"
        for key, n in sorted(abilities.items())
        if n > 1
    )
    if len(rules) > 1:
        findings.append(
            f"multiclass_prerequisite: stated {len(rules)} times ({sorted(rules)}); "
            "a release states it at most once"
        )
    return findings


def validate_representation(
    draft: RepresentationDraft,
    ledger: ClassificationLedger,
    corpus: BoundCorpusSnapshot,
) -> tuple[str, ...]:
    """Return every violation of the keyed representation's internal honesty.

    *corpus* is the resolved snapshot of the bound 5c release — the one source
    of release-scoped truth these validators read, so no validator needs a
    database of its own.
    """
    # The exact-type boundary first, and nothing else if it fails. Every
    # validator below reads fields, builds keys, and dedups through sets and
    # dicts; a subclass with a hostile ``__eq__`` only has to be consulted once
    # to collapse two distinct elements into one, and the finding it should
    # have produced is gone by then. Returning early also keeps the report
    # about the actual defect rather than burying it under downstream noise
    # produced by reading a type we have just refused.
    if drift := representation_draft_violations(draft):
        return tuple(drift)

    findings: list[str] = []
    findings.extend(_validate_records(draft))
    findings.extend(_validate_components(draft))
    findings.extend(_validate_prose_bindings(draft, ledger, corpus))
    findings.extend(relationship_and_reference_violations(draft))
    findings.extend(_validate_provenance(draft, ledger, corpus))
    findings.extend(_validate_duplicated_fact_authority(draft, ledger))
    findings.extend(_validate_ammunition_supplies(draft))
    findings.extend(_validate_summoned_creature_types(draft))
    findings.extend(_validate_creature_skills(draft))
    findings.extend(_validate_creature_speeds(draft))
    findings.extend(_validate_creature_skills(draft, CreatureInitiativeFact))
    # Schema 28 (CRD Issue 15d C16): printed XP, on the same profile terms.
    findings.extend(_validate_creature_skills(draft, CreatureExperiencePointsFact))
    # Schema 29 (CRD Issue 15d C17): Rage's uses, duration, and Primal Knowledge.
    findings.extend(_validate_feature_effects(draft))
    findings.extend(_validate_created_creature_turns(draft))
    findings.extend(_validate_hit_point_rules(draft))
    findings.extend(_validate_character_advancement_rows(draft))
    findings.extend(_validate_multiclass_entry(draft))
    return tuple(findings)
