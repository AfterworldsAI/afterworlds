"""Rules Package overrides keep the schema 29/30 feature-effect placement rules
(CRD Issue 15d C17-C18).

The corpus validator refuses Rage's entry restriction without its
``action_economy`` entry, and an early end without its ``effect_lasts``. The
override path's final-state check asks the same single-sourced rule
(``feature_effect_placement_violations``), so disabling the entry cannot leave
the restriction standing alone, and disabling the duration cannot orphan the
donning early end. Removing the restriction itself, or the early end, is a
legal house rule.
"""

from __future__ import annotations

from uuid import UUID, uuid5

import pytest

from afterworlds.ingestion.mechanical.models import ClassificationLedger
from afterworlds.ingestion.mechanical.policy import (
    SEMANTIC_POLICY_VERSION,
    semantic_policy_hash,
)
from afterworlds.ingestion.mechanical.projection import (
    ProjectionCandidate,
    ReleaseBinding,
)
from afterworlds.ingestion.mechanical.representation import (
    REPRESENTATION_SCHEMA_VERSION,
    ComponentDraft,
    ComponentHandling,
    RecordDraft,
    RecordKind,
    RepresentationDraft,
    fact_from_payload,
    fact_key,
    fact_payload,
    representation_schema_hash,
)
from afterworlds.models.enums import OverrideOperationEnum, OverrideOriginEnum
from afterworlds.models.rules_package import RulesPackageBinding
from afterworlds.services.rules_authority.application import (
    OverrideApplicationError,
    apply_override_set,
)
from afterworlds.services.rules_authority.override_set import (
    EMPTY_OVERRIDE_SET_UUID,
    EffectiveOverrideEntry,
    EffectiveOverrideSet,
)
from afterworlds.services.rules_authority.targets import (
    MechanicalTarget,
    MechanicalTargetKind,
)
from tests.ingestion.mechanical.test_feature_effect_facts import (
    RAGE_BONUS_ACTION,
    RAGE_ENDS_EARLY,
    RAGE_ENTRY,
    RAGE_LASTS,
)
from tests.services.rules_authority.conftest import DISABLE_PAYLOAD

_SCOPE = uuid5(UUID("2f2b6d9c-0e2a-5f31-9a44-6b0c1d2e3f40"), "feature-effect-placement")
RAGE = "classes.barbarian.rage"
ENTRY = fact_from_payload(RAGE_BONUS_ACTION)
RESTRICTION = fact_from_payload(RAGE_ENTRY)
LASTS = fact_from_payload(RAGE_LASTS)
ENDS = fact_from_payload(RAGE_ENDS_EARLY)

_BINDING = ReleaseBinding(
    package_uuid=str(_SCOPE),
    release_version="5.2.1-feature-effect-placement.fixture",
    authoritative_source_hash="a" * 64,
    transform_config_hash="b" * 64,
    bundle_root_hash="c" * 64,
    persisted_corpus_digest="d" * 64,
)
_PACKAGE_BINDING = RulesPackageBinding(
    package_uuid=_SCOPE,
    release_version=_BINDING.release_version,
    mechanical_projection_uuid=_SCOPE,
    override_set_uuid=UUID(EMPTY_OVERRIDE_SET_UUID),
)


def candidate() -> ProjectionCandidate:
    """Rage as C17 and C18 type it: the entry and its restriction on ``rage``,
    the duration and the donning early end on ``duration``."""
    draft = RepresentationDraft(
        records=(RecordDraft(semantic_key=RAGE, kind=RecordKind.CLASS_FEATURE),),
        components=(
            ComponentDraft(
                record_key=RAGE,
                semantic_key="rage",
                handling=ComponentHandling.MIXED,
                facts=(ENTRY, RESTRICTION),
            ),
            ComponentDraft(
                record_key=RAGE,
                semantic_key="duration",
                handling=ComponentHandling.MIXED,
                facts=(LASTS, ENDS),
            ),
        ),
        prose_bindings=(),
        relationships=(),
        references=(),
        provenance=(),
    )
    return ProjectionCandidate(
        schema_version=REPRESENTATION_SCHEMA_VERSION,
        schema_hash=representation_schema_hash(),
        binding=_BINDING,
        classification=ClassificationLedger(
            package_uuid=_BINDING.package_uuid,
            release_version=_BINDING.release_version,
            policy_version=SEMANTIC_POLICY_VERSION,
            policy_hash=semantic_policy_hash(),
            spans=(),
            batches=(),
            acceptances=(),
        ),
        representation=draft,
    )


def fact_target(component: str, fact: object) -> MechanicalTarget:
    return MechanicalTarget(
        kind=MechanicalTargetKind.FACT,
        record_key=RAGE,
        component_key=component,
        fact_key=fact_key(fact),
    )


def apply(*entries: tuple[MechanicalTarget, OverrideOperationEnum, dict]):  # type: ignore[no-untyped-def,type-arg]
    state = EffectiveOverrideSet(
        package_uuid=_BINDING.package_uuid,
        release_version=_BINDING.release_version,
        entries=tuple(
            EffectiveOverrideEntry(
                override_id=f"ov-{i}",
                origin=OverrideOriginEnum.HOUSE_RULE,
                target=target,
                operation=operation,
                precedence=100,
                apply_order=i,
                is_enabled=True,
                payload=payload,
            )
            for i, (target, operation, payload) in enumerate(entries)
        ),
    )
    return apply_override_set(candidate(), state, _PACKAGE_BINDING, leaf_order={})


def facts_of(view, component: str) -> set[str]:  # type: ignore[no-untyped-def]
    (record,) = view.records
    (comp,) = [c for c in record.components if c.semantic_key == component]
    return {f.fact_key for f in comp.facts}


def test_the_typed_rage_applies_unchanged() -> None:
    view = apply()
    assert facts_of(view, "rage") == {fact_key(ENTRY), fact_key(RESTRICTION)}
    assert facts_of(view, "duration") == {fact_key(LASTS), fact_key(ENDS)}


def test_disabling_the_entry_cannot_leave_its_restriction_alone() -> None:
    with pytest.raises(OverrideApplicationError, match="action_economy entry it"):
        apply(
            (fact_target("rage", ENTRY), OverrideOperationEnum.DISABLE, DISABLE_PAYLOAD)
        )


def test_disabling_the_duration_cannot_orphan_the_donning_end() -> None:
    """The sibling C17 rule, on the same path."""
    with pytest.raises(OverrideApplicationError, match="effect_lasts it qualifies"):
        apply(
            (
                fact_target("duration", LASTS),
                OverrideOperationEnum.DISABLE,
                DISABLE_PAYLOAD,
            )
        )


def test_appending_the_restriction_to_the_duration_is_refused() -> None:
    """Wearing at entry cannot be moved onto the donning component."""
    target = MechanicalTarget(
        kind=MechanicalTargetKind.COMPONENT, record_key=RAGE, component_key="duration"
    )
    with pytest.raises(OverrideApplicationError, match="misplaced feature effect"):
        apply(
            (
                target,
                OverrideOperationEnum.APPEND,
                {"patch": "append_fact", "fact": fact_payload(RESTRICTION)},
            )
        )


@pytest.mark.parametrize(
    ("component", "fact"),
    [("rage", RESTRICTION), ("duration", ENDS)],
    ids=["restriction-removed", "donning-end-removed"],
)
def test_removing_either_armor_rule_alone_is_a_legal_house_rule(
    component: str, fact: object
) -> None:
    view = apply(
        (fact_target(component, fact), OverrideOperationEnum.DISABLE, DISABLE_PAYLOAD)
    )
    assert fact_key(fact) not in facts_of(view, component)
