"""Projection identity and candidate assembly — CRD Issue 5d, Decisions 6 and 8.

Identity derivation is acyclic, and the order matters:

1. the **payload** is assembled from the exact 5c release binding, the accepted
   classification, the declared semantic policy, and the keyed representation —
   semantic keys only, no derived identity anywhere inside it;
2. the **projection UUID** is content-derived from that payload; then
3. stable record, component, and fact IDs are derived from the projection UUID
   plus their committed semantic keys.

Doing it the other way — putting derived IDs into the payload the UUID is
computed from — would be circular, and deriving IDs from list positions would
churn every identity whenever an unrelated sibling was inserted.

**A computed identity is not a publishable projection.** This module can
identify any candidate, including a dishonest one; that is what makes the
identity useful for comparing candidates at all. Before a projection may be
published or activated, every one of these must succeed: the declared policy
binding, the span partition, explicit acceptance, representation validation,
persistence reconstruction, and the later exact completeness gate.
:func:`validate_candidate` covers the first four; the rest belong to the
persistence and gate layers. Nothing here activates anything.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from afterworlds.ingestion.corpus.hashing import canonical_bytes, content_id, hash_obj
from afterworlds.ingestion.mechanical.accounting import (
    classification_payload,
    validate_acceptance,
    validate_partition,
    validate_policy_binding,
    validate_reason_codes,
)
from afterworlds.ingestion.mechanical.bound_corpus import BoundCorpusSnapshot
from afterworlds.ingestion.mechanical.canonical import canonical_order
from afterworlds.ingestion.mechanical.models import (
    ClassificationLedger,
    ComponentHandling,
    ExpectedRule,
    ReleaseBinding,
    ReviewUnit,
    SemanticSpan,
)
from afterworlds.ingestion.mechanical.policy import (
    policy_meaning_violations,
    review_unit_kind_codes,
)
from afterworlds.ingestion.mechanical.representation import (
    COMPONENT_WIDE_PROSE,
    RECORD_OWNED_REFERENCE,
    REPRESENTATION_SCHEMA_VERSION,
    Applicability,
    ComponentDraft,
    FactFamily,
    ProseBindingDraft,
    ProvenanceTargetKind,
    Recurrence,
    ReferenceDraft,
    RelationshipDraft,
    RelationshipKind,
    RepresentationDraft,
    _dataclass_payload,
    declared_meaning_violations,
    fact_key,
    fact_payload,
    fact_target_key,
    relationship_target_key,
    representation_schema_hash,
)
from afterworlds.ingestion.mechanical.validation import validate_representation

__all__ = [
    "applicability_payload",
    "recurrence_payload",
    "IdentifiedProjection",
    "ProjectionCandidate",
    "ReleaseBinding",
    "derive_component_id",
    "derive_fact_id",
    "derive_record_id",
    "identify_projection",
    "projection_payload",
    "projection_uuid",
    "release_binding_payload",
    "representation_payload",
    "validate_candidate",
    "LegacySchemaPayloadError",
    "SCHEMA_1_VERSION",
    "SCHEMA_2_VERSION",
    "SCHEMA_3_VERSION",
    "SCHEMA_4_VERSION",
    "SCHEMA_5_VERSION",
    "SCHEMA_6_VERSION",
    "SCHEMA_7_VERSION",
    "SCHEMA_8_VERSION",
    "SCHEMA_9_VERSION",
    "SCHEMA_10_VERSION",
    "SCHEMA_11_VERSION",
    "SCHEMA_12_VERSION",
    "SCHEMA_13_VERSION",
    "SCHEMA_14_VERSION",
    "SCHEMA_15_VERSION",
    "SCHEMA_16_VERSION",
    "SCHEMA_17_VERSION",
    "SCHEMA_18_VERSION",
    "SCHEMA_19_VERSION",
    "SCHEMA_20_VERSION",
    "SCHEMA_21_VERSION",
    "SCHEMA_22_VERSION",
    "SCHEMA_23_VERSION",
    "SCHEMA_24_VERSION",
    "SCHEMA_25_VERSION",
    "SCHEMA_26_VERSION",
    "SCHEMA_27_VERSION",
    "SCHEMA_28_VERSION",
    "SCHEMA_29_VERSION",
    "SCHEMA_30_VERSION",
    "SCHEMA_31_VERSION",
    "SCHEMA_32_VERSION",
    "SCHEMA_33_VERSION",
    "SCHEMA_34_VERSION",
    "SCHEMA_35_VERSION",
    "SCHEMA_36_VERSION",
    "SCHEMA_37_VERSION",
    "SCHEMA_38_VERSION",
    "SCHEMA_39_VERSION",
    "SCHEMA_40_VERSION",
    "SCHEMA_41_VERSION",
    "SCHEMA_42_VERSION",
    "SCHEMA_43_VERSION",
    "UnsupportedSchemaVersionError",
    "validate_schema_binding",
]


@dataclass(frozen=True)
class ProjectionCandidate:
    """A built-but-unproven projection: identifiable, not yet publishable.

    ``schema_version``/``schema_hash`` are the candidate's own declaration of
    the closed representation contract it was built under, exactly as
    :class:`~.models.ClassificationLedger` declares the semantic policy it was
    accepted under. Declared rather than read from current constants, so a
    projection reconstructed in a year states the union it was built against
    instead of being silently re-identified under whatever the union has since
    become.
    """

    binding: ReleaseBinding
    classification: ClassificationLedger
    representation: RepresentationDraft
    schema_version: str
    schema_hash: str
    #: The accepted review inventory, which ADR-005d Decision 6 names a
    #: meaning-bearing input that "participates in the projection identity".
    #:
    #: A sibling of the classification rather than a member of it: the ledger's
    #: contract is spans accepted under a policy, and a unit classifies no
    #: interval. Empty is the honest default — it is what every projection built
    #: before the Owner Decision of 2026-09-16 states, and because
    #: :func:`projection_payload` omits the key when it is empty, those
    #: projections keep the exact UUID they were identified under.
    review_units: tuple[ReviewUnit, ...] = ()


def review_unit_payload(units: tuple[ReviewUnit, ...]) -> list[dict[str, object]]:
    """Canonical payload of an accepted review inventory.

    Ordered by ``unit_id`` and with each unit's leaves and expected rules
    ordered by their own content, because the inventory is a set of decisions
    rather than a sequence: two reviewers who recorded the same units in a
    different order reviewed the same scope, and a payload that disagreed would
    mint two identities for one act of review.

    Contrast :func:`~.accounting.acceptance_evidence_payload`, which preserves
    the recorded scope order exactly — that order *is* retained evidence of how
    one batch was reviewed. This is the opposite case, and the difference is
    deliberate at both sites.
    """
    return [
        {
            "unit_id": unit.unit_id,
            "kind": unit.kind.value,
            "leaf_ids": sorted(unit.leaf_ids),
            "expected_rules": sorted(
                (
                    {
                        "record_key": rule.record_key,
                        "component_key": rule.component_key,
                        # Omitted, not null, when the reviewer accepted prose as
                        # the rule's home: an absent key is how every other
                        # payload in this module states "this version says
                        # nothing here", and a null would have to be told apart
                        # from a family literally named null.
                        **(
                            {"fact_family": rule.fact_family}
                            if rule.fact_family is not None
                            else {}
                        ),
                        "source_span_ids": sorted(rule.source_span_ids),
                    }
                    for rule in unit.expected_rules
                ),
                key=lambda r: (
                    str(r["record_key"]),
                    str(r["component_key"]),
                    str(r.get("fact_family", "")),
                    _joined(r["source_span_ids"]),
                ),
            ),
            "supporting_groups": sorted(
                (
                    {
                        "leaf_ids": sorted(group.leaf_ids),
                        "supports_record_key": group.supports_record_key,
                        "supports_component_key": group.supports_component_key,
                    }
                    for group in unit.supporting_groups
                ),
                key=lambda g: (
                    str(g["supports_record_key"]),
                    str(g["supports_component_key"]),
                    _joined(g["leaf_ids"]),
                ),
            ),
            "excluded_groups": sorted(
                (
                    {"leaf_ids": sorted(group.leaf_ids), "reason": group.reason}
                    for group in unit.excluded_groups
                ),
                key=lambda g: (str(g["reason"]), _joined(g["leaf_ids"])),
            ),
        }
        for unit in sorted(units, key=lambda u: u.unit_id)
    ]


def _joined(value: object) -> str:
    """Sort key for an already-sorted id list nested in a payload dict.

    Only a tiebreak: two decisions that agree on every other field are ordered
    by their membership so the payload is a function of the inventory and not
    of the order somebody listed it in.
    """
    return "\x00".join(str(v) for v in value) if isinstance(value, list) else ""


#: Handlings that actually carry governing prose. Named separately from
#: ``oracle._PROSE_BOUND_HANDLINGS`` only because this module may not import
#: that one; the membership is the same claim and is asserted equal in tests.
_PROSE_CARRYING_HANDLINGS = frozenset(
    {ComponentHandling.PROSE_BOUND, ComponentHandling.MIXED}
)


def review_unit_violations(
    units: tuple[ReviewUnit, ...],
    draft: RepresentationDraft,
    policy_version: str,
    spans: tuple[SemanticSpan, ...],
) -> list[str]:
    """Return every way an accepted review inventory fails to be coverage.

    Pure: no session, no corpus, no I/O. Leaf *membership* — whether these leaf
    ids are the bound release's — is deliberately not checked here, because the
    release is not an argument; that comparison belongs at the gate, which holds
    the verified 5c snapshot and already owns ``POPULATION_MISMATCH``.

    What is checked is the part that can be answered from the inventory and the
    representation alone:

    * the declared policy admits this unit's kind at all;
    * ids are unique, and membership is non-empty — a unit covering no leaf is
      a review nobody could have performed;
    * **every expected rule has a home, and the home was built from the source
      text the rule was read from.** This is the coverage obligation itself,
      and the direction matters: expectations are checked *into* the
      representation, never read out of it. A rule the reviewer found in the
      source and the representation does not carry is the omission this
      inventory exists to catch. Checking the provenance link as well as the
      family is what makes two rules of one family in one component tell
      apart — drop one exception and the surviving one no longer answers for
      it. The converse — representation content no unit expected — is not a
      violation, because a unit states what review found, not an exhaustive
      census of what may legitimately be there; and
    * **every leaf the unit names is accounted for by some decision.** A unit
      is what relaxes the complete-partition rule for its leaves, so a unit
      that decides nothing about a leaf relaxes the rule in exchange for
      nothing. Group granularity throughout: one rule, one supporting group or
      one excluded group may answer for a whole coherent stretch, and one leaf
      may legitimately be reached by several.

    ``spans`` is the accepted classification the inventory is read against —
    needed because a rule's source is an exact span and a unit's membership is
    leaves, and only the ledger joins the two.
    """
    if not units:
        # An unrecognised policy version is a finding ``policy_meaning_violations``
        # already reports, and consulting its catalog here would turn that
        # finding into a crash out of an API whose contract is to report.
        return []
    findings: list[str] = []
    try:
        admitted = review_unit_kind_codes(policy_version)
    except ValueError:
        return [
            f"review units are declared under semantic policy "
            f"{policy_version!r}, which states no review-unit kinds"
        ]

    span_leaves = {span.span_id: span.leaf_id for span in spans}
    seen: set[str] = set()
    for unit in sorted(units, key=lambda u: u.unit_id):
        if unit.unit_id in seen:
            findings.append(f"review unit {unit.unit_id}: declared more than once")
        seen.add(unit.unit_id)

        if unit.kind.value not in admitted:
            findings.append(
                f"review unit {unit.unit_id}: kind {unit.kind.value!r} is not "
                f"admitted by semantic policy {policy_version!r}"
            )
        if not unit.leaf_ids:
            findings.append(f"review unit {unit.unit_id}: names no source leaves")
        if len(set(unit.leaf_ids)) != len(unit.leaf_ids):
            findings.append(f"review unit {unit.unit_id}: names a leaf twice")

        findings.extend(_unit_decision_violations(unit, draft, span_leaves))

    findings.extend(_catalogue_placement_violations(units, draft, span_leaves))
    return findings


def _catalogue_placement_violations(
    units: tuple[ReviewUnit, ...],
    draft: RepresentationDraft,
    span_leaves: dict[str, str],
) -> list[str]:
    """Return each catalogue a shared member is placed in that review did not
    find printing it.

    A member of more than one catalogue (Owner Decision 2026-09-27) is read in
    each for the components the span its edge cites belongs to
    (:func:`~afterworlds.ingestion.mechanical.validation.catalogue_parts`).
    That check is internal to the member; it cannot say the cited text is
    printed where the edge claims. The review inventory can: an edge is placed
    only where every span it cites lies in a leaf a review unit reviews while
    expecting a rule of the edge's catalogue -- the reviewer found that
    catalogue printing that text. An edge moved to an unrelated section or a
    class feature, keeping its cited span, is refused. A member of one
    catalogue is placed by that catalogue's own review and is not re-checked
    here; an edge citing nothing is ``catalogue_parts``' finding.
    """
    parents: dict[str, set[str]] = {}
    for rel in draft.relationships:
        if (
            rel.kind is RelationshipKind.CATALOGUE_MEMBER
            and rel.source_record_key != rel.target_record_key
        ):
            parents.setdefault(rel.source_record_key, set()).add(rel.target_record_key)
    shared = {m: s for m, s in parents.items() if len(s) > 1}
    if not shared:
        return []
    expecting: dict[str, set[str]] = {}
    for unit in units:
        for leaf_id in unit.leaf_ids:
            expecting.setdefault(leaf_id, set()).update(
                rule.record_key for rule in unit.expected_rules
            )
    cited: dict[tuple[str, ...], list[str]] = {}
    for claim in draft.provenance:
        if claim.target_kind is ProvenanceTargetKind.RELATIONSHIP:
            cited.setdefault(claim.target_key, []).append(claim.span_id)
    findings: list[str] = []
    for member, sections in sorted(shared.items()):
        for section in sorted(sections):
            edge = relationship_target_key(
                RelationshipDraft(member, section, RelationshipKind.CATALOGUE_MEMBER)
            )
            spans = cited.get(edge, [])
            if any(
                section not in expecting.get(span_leaves.get(s, ""), ()) for s in spans
            ):
                findings.append(
                    f"record {member}: its catalogue edge to {section} cites a "
                    f"span no review unit found {section} printing"
                )
    return findings


def _unit_decision_violations(
    unit: ReviewUnit, draft: RepresentationDraft, span_leaves: dict[str, str]
) -> list[str]:
    """Return every way *unit* fails to account for the source it claims.

    One pass, because the three decision kinds answer one question between
    them: which of this unit's leaves a human actually decided something about.
    """
    findings: list[str] = []
    components = {(c.record_key, c.semantic_key): c for c in draft.components}
    record_keys = {record.semantic_key for record in draft.records}
    members = set(unit.leaf_ids)

    for rule in unit.expected_rules:
        findings.extend(
            _expected_rule_violations(
                unit, rule, components, draft, span_leaves, members
            )
        )

    for supporting in unit.supporting_groups:
        tag = (
            f"review unit {unit.unit_id}: supporting group "
            f"{sorted(supporting.leaf_ids)}"
        )
        findings.extend(_group_membership_violations(tag, supporting.leaf_ids, members))
        # Supporting text that names no authority is the failure this group
        # exists to prevent: material kept in the record as "useful" with
        # nothing saying what it is useful *for* explains nothing and can be
        # dropped without anything noticing.
        if not supporting.supports_record_key.strip():
            findings.append(f"{tag} names no authority it supports")
        elif supporting.supports_component_key:
            key = (supporting.supports_record_key, supporting.supports_component_key)
            if key not in components:
                findings.append(
                    f"{tag} supports {supporting.supports_record_key}/"
                    f"{supporting.supports_component_key}, which the "
                    "representation does not carry"
                )
        elif supporting.supports_record_key not in record_keys:
            findings.append(
                f"{tag} supports record {supporting.supports_record_key}, which "
                "the representation does not carry"
            )

    for excluded in unit.excluded_groups:
        tag = f"review unit {unit.unit_id}: excluded group {sorted(excluded.leaf_ids)}"
        findings.extend(_group_membership_violations(tag, excluded.leaf_ids, members))
        if not excluded.reason.strip():
            findings.append(f"{tag} states an empty reason")

    for leaf_id in sorted(members - _accounted_leaves(unit, span_leaves)):
        findings.append(
            f"review unit {unit.unit_id}: leaf {leaf_id} is reviewed by this "
            "unit but named by no expected rule, supporting group or excluded "
            "group"
        )
    return findings


def _accounted_leaves(unit: ReviewUnit, span_leaves: dict[str, str]) -> set[str]:
    """Which of *unit*'s leaves some decision of *unit* actually reaches.

    The single definition of "accounted for", used both to report an
    unaccounted leaf and to decide whether the unit earns the partition
    relaxation there. Two definitions of this would eventually disagree, and
    the disagreement would be a leaf that is covered by one rule and
    uncovered by the other.

    A rule reaches the leaves of the spans it was read from; a group reaches
    the leaves it names. Membership and linkage errors are reported by the
    violation checks — a decision that names a leaf outside the unit accounts
    for nothing here.
    """
    members = set(unit.leaf_ids)
    reached = {
        leaf_id
        for rule in unit.expected_rules
        for span_id in rule.source_span_ids
        if (leaf_id := span_leaves.get(span_id)) is not None
    }
    for supporting in unit.supporting_groups:
        reached.update(supporting.leaf_ids)
    for excluded in unit.excluded_groups:
        reached.update(excluded.leaf_ids)
    return reached & members


def _group_membership_violations(
    tag: str, leaf_ids: tuple[str, ...], members: set[str]
) -> list[str]:
    """Check that one group names source this unit actually reviewed."""
    if not leaf_ids:
        return [f"{tag} names no source leaves"]
    if outside := sorted(set(leaf_ids) - members):
        return [f"{tag} names {outside}, which this unit does not review"]
    return []


def _expected_rule_violations(
    unit: ReviewUnit,
    rule: ExpectedRule,
    components: dict[tuple[str, str], ComponentDraft],
    draft: RepresentationDraft,
    span_leaves: dict[str, str],
    members: set[str],
) -> list[str]:
    """Return every way the representation fails to carry one expected rule."""
    findings: list[str] = []
    tag = (
        f"review unit {unit.unit_id}: expected rule "
        f"{rule.record_key}/{rule.component_key}"
    )

    if not rule.source_span_ids:
        findings.append(f"{tag} names no source span it was read from")
    for span_id in sorted(set(rule.source_span_ids)):
        leaf_id = span_leaves.get(span_id)
        if leaf_id is None:
            findings.append(
                f"{tag} was read from span {span_id}, which the classification "
                "does not state"
            )
        elif leaf_id not in members:
            findings.append(
                f"{tag} was read from span {span_id} of leaf {leaf_id}, which "
                "this unit does not review"
            )

    component = components.get((rule.record_key, rule.component_key))
    if component is None:
        findings.append(f"{tag} has no component")
        return findings

    sources = set(rule.source_span_ids)
    if rule.fact_family is None:
        # The reviewer accepted exact governing prose as this rule's home, so
        # the component must actually be one that carries prose, and the prose
        # it binds must be the passage the rule was read from. A component
        # silently resolved to STRUCTURED, or rebound to a different passage,
        # has dropped the text the expectation names.
        if component.handling not in _PROSE_CARRYING_HANDLINGS:
            findings.append(
                f"{tag} was accepted as governing prose, but the component is "
                f"{component.handling.value}"
            )
        else:
            bound = {
                binding.span_id
                for binding in draft.prose_bindings
                if binding.record_key == rule.record_key
                and binding.component_key == rule.component_key
            }
            # Every named passage, not any one of them. The reviewer listed the
            # passages this rule is stated across; a component that kept one and
            # dropped the other has dropped governing text, and a check reading
            # the list as alternatives would certify the missing passage on the
            # surviving one's evidence.
            if unbound := sorted(sources - bound):
                findings.append(
                    f"{tag} was accepted as governing prose, but the component "
                    f"binds no prose from {unbound}"
                )
        return findings

    # ``FAMILY`` is the class attribute every typed fact declares and the one
    # ``derive_obligations`` reads; nothing else on a fact names its family, so
    # reading it any other way would be a second definition.
    families = {
        family.value
        for f in component.all_facts()
        if isinstance(family := getattr(f, "FAMILY", None), FactFamily)
    }
    if rule.fact_family not in families:
        findings.append(
            f"{tag} requires fact family {rule.fact_family!r}, which the "
            "component does not carry"
        )
    elif unread := _family_sources_without_authority(component, rule, draft, sources):
        findings.append(
            f"{tag} requires fact family {rule.fact_family!r} read from "
            f"{unread}, and the component carries no fact of that family read "
            "from there"
        )
    return findings


def _family_sources_without_authority(
    component: ComponentDraft,
    rule: ExpectedRule,
    draft: RepresentationDraft,
    sources: set[str],
) -> list[str]:
    """Which of the rule's spans no fact of the expected family was read from.

    Each named span is a required constituent of the rule, so this answers
    per span rather than for the list as a whole: a rule stated across two
    sentences needs a home for both, and a check satisfied by any one of them
    would certify the sentence it never looked at.

    It does not require a fact *per* span. One shared structure legitimately
    stated by several passages satisfies all of them, because it carries a
    provenance claim to each — which is exactly what the source repetition
    means, and why nothing here counts facts.

    Option facts are addressed by their own four-element key, so a fact under
    one option can never answer for an expectation the source stated under
    another. Reuses the one ``fact_target_key`` definition rather than matching
    on anything a caller could spell differently.
    """
    owned = (
        *(("", fact) for fact in component.facts),
        *(
            (option.semantic_key, fact)
            for option in component.options
            for fact in option.facts
        ),
    )
    keys = {
        fact_target_key(rule.record_key, rule.component_key, fact, option_key)
        for option_key, fact in owned
        if isinstance(family := getattr(fact, "FAMILY", None), FactFamily)
        and family.value == rule.fact_family
    }
    claimed = {
        claim.span_id
        for claim in draft.provenance
        if claim.target_kind is ProvenanceTargetKind.FACT and claim.target_key in keys
    }
    return sorted(sources - claimed)


def release_binding_payload(binding: ReleaseBinding) -> dict[str, object]:
    """Canonical payload of the 5c release binding."""
    return {
        "package_uuid": binding.package_uuid,
        "release_version": binding.release_version,
        "authoritative_source_hash": binding.authoritative_source_hash,
        "transform_config_hash": binding.transform_config_hash,
        "bundle_root_hash": binding.bundle_root_hash,
        "persisted_corpus_digest": binding.persisted_corpus_digest,
    }


#: The representation schema version whose canonical component payload had no
#: ``applies_when`` and no ``options`` keys at all. Schema 2 added both, so a
#: projection persisted under schema 1 must still serialize without them or it
#: re-identifies as a different projection.
SCHEMA_1_VERSION = "5d-representation-schema-1"
#: Schema 2 added ``applies_when`` and ``options``; schema 3 added
#: ``fact_qualifiers`` beside them. Each merged version is named here because
#: each one is a contract something may already be persisted under.
SCHEMA_2_VERSION = "5d-representation-schema-2"
SCHEMA_3_VERSION = "5d-representation-schema-3"
SCHEMA_4_VERSION = "5d-representation-schema-4"
SCHEMA_5_VERSION = "5d-representation-schema-5"
SCHEMA_6_VERSION = "5d-representation-schema-6"
SCHEMA_7_VERSION = "5d-representation-schema-7"
SCHEMA_8_VERSION = "5d-representation-schema-8"
SCHEMA_9_VERSION = "5d-representation-schema-9"
SCHEMA_10_VERSION = "5d-representation-schema-10"
SCHEMA_11_VERSION = "5d-representation-schema-11"
SCHEMA_12_VERSION = "5d-representation-schema-12"
SCHEMA_13_VERSION = "5d-representation-schema-13"
SCHEMA_14_VERSION = "5d-representation-schema-14"
SCHEMA_15_VERSION = "5d-representation-schema-15"
SCHEMA_16_VERSION = "5d-representation-schema-16"
SCHEMA_17_VERSION = "5d-representation-schema-17"
SCHEMA_18_VERSION = "5d-representation-schema-18"
SCHEMA_19_VERSION = "5d-representation-schema-19"
SCHEMA_20_VERSION = "5d-representation-schema-20"
SCHEMA_21_VERSION = "5d-representation-schema-21"
SCHEMA_22_VERSION = "5d-representation-schema-22"
SCHEMA_23_VERSION = "5d-representation-schema-23"
SCHEMA_24_VERSION = "5d-representation-schema-24"
SCHEMA_25_VERSION = "5d-representation-schema-25"
SCHEMA_26_VERSION = "5d-representation-schema-26"
SCHEMA_27_VERSION = "5d-representation-schema-27"
SCHEMA_28_VERSION = "5d-representation-schema-28"
SCHEMA_29_VERSION = "5d-representation-schema-29"
SCHEMA_30_VERSION = "5d-representation-schema-30"
SCHEMA_31_VERSION = "5d-representation-schema-31"
SCHEMA_32_VERSION = "5d-representation-schema-32"
SCHEMA_33_VERSION = "5d-representation-schema-33"
SCHEMA_34_VERSION = "5d-representation-schema-34"
SCHEMA_35_VERSION = "5d-representation-schema-35"
SCHEMA_36_VERSION = "5d-representation-schema-36"
SCHEMA_37_VERSION = "5d-representation-schema-37"
SCHEMA_38_VERSION = "5d-representation-schema-38"
SCHEMA_39_VERSION = "5d-representation-schema-39"
SCHEMA_40_VERSION = "5d-representation-schema-40"
SCHEMA_41_VERSION = "5d-representation-schema-41"
SCHEMA_42_VERSION = "5d-representation-schema-42"
SCHEMA_43_VERSION = "5d-representation-schema-43"


class LegacySchemaPayloadError(ValueError):
    """Raised when a candidate carries meaning its declared schema cannot hold.

    Omitting a *default* field to reproduce an old identity is compatibility;
    omitting a field that carries meaning would be forging one. A schema-1
    declaration holding a real qualifier or a real option set, or a schema-2
    one holding a real fact qualifier, is a state that cannot honestly be
    serialized under either contract, so it fails closed.
    """


class UnsupportedSchemaVersionError(ValueError):
    """Raised when a payload is requested under a version this build cannot serialize.

    Distinct from :class:`LegacySchemaPayloadError` on purpose. That one means
    *this draft* says more than the named contract can hold; this one means the
    contract itself is unknown, so nothing can be said about what it holds. A
    caller reconstructing historical state must not have an unrecognised
    version quietly fall through to current-schema behaviour and derive an
    identity under a contract that was never asked for.
    """

    def __init__(self, schema_version: str) -> None:
        super().__init__(
            f"representation schema {schema_version!r} is not a version this "
            f"build can serialize; known versions are "
            f"{sorted(_MERGED_COMPONENT_FIELDS)}"
        )
        self.schema_version = schema_version


@dataclass(frozen=True)
class _VersionedComponentField:
    """One component payload key, and the version that introduced it.

    ``holds_meaning`` is what makes omission honest. The rule the schema-1
    branch established and this generalises: *the code that decides to drop a
    field is the code that must prove the field is empty*, or the two drift
    into silently discarding meaning. Keeping the emitter and the proof on the
    same object is what stops the next added field from acquiring one without
    the other.
    """

    key: str
    #: Named in the refusal so the message says which contract introduced the
    #: field, not merely that some field was too new.
    introduced_in: str
    payload: Callable[[ComponentDraft], object]
    holds_meaning: Callable[[ComponentDraft], bool]
    #: Post-schema-3 keys are omitted when they carry no meaning, so an
    #: inherited schema-3 component is byte-identical under a later schema —
    #: Owner Decision 2026-08-24. Schema 1-3 keys keep unconditional emission:
    #: the committed conditions-1 artifact contains "applies_when": null, so
    #: omitting it would move the identity this rule exists to hold still.
    omit_when_empty: bool = False


_COMPONENT_FIELDS: tuple[_VersionedComponentField, ...] = (
    _VersionedComponentField(
        key="applies_when",
        introduced_in="schema-2",
        payload=lambda c: applicability_payload(c.applies_when),
        holds_meaning=lambda c: c.applies_when is not None,
    ),
    _VersionedComponentField(
        key="options",
        introduced_in="schema-2",
        # Options are canonically ordered by their key, so the source's order
        # of "crawl or ... right yourself" does not reach the payload hash:
        # the source states no precedence between them.
        payload=lambda c: canonical_order(
            {
                "semantic_key": o.semantic_key,
                "facts": canonical_order(fact_payload(f) for f in o.facts),
                "applies_when": applicability_payload(o.applies_when),
            }
            for o in c.options
        ),
        holds_meaning=lambda c: bool(c.options),
    ),
    _VersionedComponentField(
        key="fact_qualifiers",
        introduced_in="schema-3",
        # Keyed by the fact they qualify and its scope, so canonical ordering
        # is over meaning rather than authoring order — the same rule every
        # other collection in this payload follows.
        payload=lambda c: canonical_order(
            {
                "fact_key": q.fact_key,
                "option_key": q.option_key,
                "applies_when": applicability_payload(q.applies_when),
            }
            for q in c.fact_qualifiers
        ),
        holds_meaning=lambda c: bool(c.fact_qualifiers),
    ),
    _VersionedComponentField(
        key="recurs",
        introduced_in="schema-4",
        payload=lambda c: recurrence_payload(c.recurs),
        holds_meaning=lambda c: c.recurs is not None,
        omit_when_empty=True,
    ),
    # Schema 12, and the first component key added since ``recurs``. Omitted
    # when unset for exactly ``recurs``' reason: every component accepted under
    # schemas 1-11 states no retention reason, so its canonical payload has no
    # such key under either contract and its component key, provenance
    # coordinate and enclosing projection identity do not move. A component
    # that *does* state one under a schema that has no such key is refused by
    # ``_component_versioned_payload`` rather than quietly flattened, which is
    # what stops the omission from becoming a way to forge an old identity.
    _VersionedComponentField(
        key="prose_retention_reason_code",
        introduced_in="schema-12",
        payload=lambda c: c.prose_retention_reason_code,
        holds_meaning=lambda c: c.prose_retention_reason_code is not None,
        omit_when_empty=True,
    ),
)

#: Every merged representation schema version, and the component payload keys
#: *that* version emits beyond the five schema 1 already had.
#:
#: A registry rather than a chain of version comparisons. Each merged contract
#: is a thing state may already be persisted under, so each states its own key
#: set explicitly and a later succession cannot silently redefine an earlier
#: one. Written as literals for the same reason: keying the current row by
#: ``REPRESENTATION_SCHEMA_VERSION`` would make schema 4 quietly inherit schema
#: 3's row and delete schema 3's, which is the exact failure this table exists
#: to prevent.
_MERGED_COMPONENT_FIELDS: dict[str, frozenset[str]] = {
    SCHEMA_1_VERSION: frozenset(),
    SCHEMA_2_VERSION: frozenset({"applies_when", "options"}),
    SCHEMA_3_VERSION: frozenset({"applies_when", "options", "fact_qualifiers"}),
    # Its own row, written out rather than inherited. Schema 4's post-schema-3
    # additions are all *fact and value-object* fields, which the representation
    # walker omits when empty; no component key joins the set here. A component
    # key that does join it later must be added to this row explicitly.
    SCHEMA_4_VERSION: frozenset(
        {"applies_when", "options", "fact_qualifiers", "recurs"}
    ),
    # Its own row, written out rather than inherited. Schema 5's additions are
    # a required fact field, a fact field, an applicability field and two value
    # objects; none of them is a *component* key, so the set is schema 4's
    # repeated deliberately rather than derived from it.
    SCHEMA_5_VERSION: frozenset(
        {"applies_when", "options", "fact_qualifiers", "recurs"}
    ),
    # Its own row, written out rather than inherited. Schema 6's additions are
    # twelve fact families, several omit-when-empty fact and applicability
    # fields, and one omit-when-empty *prose-binding* key. None of them is a
    # component key, so this is schema 5's set repeated deliberately.
    SCHEMA_6_VERSION: frozenset(
        {"applies_when", "options", "fact_qualifiers", "recurs"}
    ),
    # Its own row, written out rather than inherited. Schema 7's whole addition
    # is one applicability kind and the closed value object it ranges over, and
    # an applicability is not a component key, so this is schema 6's set
    # repeated deliberately.
    SCHEMA_7_VERSION: frozenset(
        {"applies_when", "options", "fact_qualifiers", "recurs"}
    ),
    # Its own row, written out rather than inherited. Schema 8's whole addition
    # is one fact family and the closed vocabulary it ranges over, and a fact is
    # not a component key, so this is schema 7's set repeated deliberately.
    SCHEMA_8_VERSION: frozenset(
        {"applies_when", "options", "fact_qualifiers", "recurs"}
    ),
    # The same again for schema 9: seven fact families and eleven vocabularies,
    # none of which is a component key. Written out for the reason above — a
    # succession must not silently inherit a row nobody reviewed.
    SCHEMA_9_VERSION: frozenset(
        {"applies_when", "options", "fact_qualifiers", "recurs"}
    ),
    # The same again for schema 10: five fact families, eight vocabularies and
    # one member added to a ninth, none of which is a component key. Written out
    # for the reason above — a succession must not silently inherit a row nobody
    # reviewed.
    SCHEMA_10_VERSION: frozenset(
        {"applies_when", "options", "fact_qualifiers", "recurs"}
    ),
    # The same again for schema 11: seven fact families, eleven vocabularies,
    # one member added to a twelfth and one omit-when-empty field on a fact,
    # none of which is a component key. Written out for the reason above.
    SCHEMA_11_VERSION: frozenset(
        {"applies_when", "options", "fact_qualifiers", "recurs"}
    ),
    # **The first row since schema 4 that differs from its predecessor.** Every
    # row from 5 to 11 above repeats schema 4's set and says so, because each of
    # those successions added families, vocabularies and fact-level fields, none
    # of which is a component key. Schema 12 adds one:
    # ``prose_retention_reason_code``, carrying the Owner Decision of
    # 2026-09-16.
    #
    # Adding a component key is the movement this whole table exists to make
    # safe, and it is safe here for one stated reason rather than by assumption:
    # the key is ``omit_when_empty``, and no component accepted under schemas
    # 1-11 states a retention reason, so every one of them renders the exact
    # bytes it rendered under its own contract. ``verify_lift`` proves that
    # element by element over the real accepted representation; nothing here
    # asserts it.
    SCHEMA_12_VERSION: frozenset(
        {
            "applies_when",
            "options",
            "fact_qualifiers",
            "recurs",
            "prose_retention_reason_code",
        }
    ),
    # Schema 13 adds one fact family and no component key, so its row repeats
    # schema 12's -- written out rather than aliased for the reason every row
    # above is: a succession must not silently inherit a set nobody reviewed.
    SCHEMA_13_VERSION: frozenset(
        {
            "applies_when",
            "options",
            "fact_qualifiers",
            "recurs",
            "prose_retention_reason_code",
        }
    ),
    # Schema 14 adds two fact families, two vocabularies and one
    # omit-when-empty *fact* field, and no component key, so its row repeats
    # schema 13's -- written out rather than aliased for the reason every row
    # above is.
    SCHEMA_14_VERSION: frozenset(
        {
            "applies_when",
            "options",
            "fact_qualifiers",
            "recurs",
            "prose_retention_reason_code",
        }
    ),
    # Schema 15 adds one fact family and one vocabulary and no component key,
    # so its row repeats schema 14's -- written out rather than aliased for
    # the reason every row above is.
    SCHEMA_15_VERSION: frozenset(
        {
            "applies_when",
            "options",
            "fact_qualifiers",
            "recurs",
            "prose_retention_reason_code",
        }
    ),
    # Schema 16 adds one relationship kind and no component key, so its row
    # repeats schema 15's -- written out rather than aliased for the reason
    # every row above is.
    SCHEMA_16_VERSION: frozenset(
        {
            "applies_when",
            "options",
            "fact_qualifiers",
            "recurs",
            "prose_retention_reason_code",
        }
    ),
    # Schema 17 adds reference fields and no component key, so its row
    # repeats schema 16's -- written out rather than aliased for the reason
    # every row above is.
    SCHEMA_17_VERSION: frozenset(
        {
            "applies_when",
            "options",
            "fact_qualifiers",
            "recurs",
            "prose_retention_reason_code",
        }
    ),
    # Schema 18 adds two fact families and no component key, so its row
    # repeats schema 17's -- written out rather than aliased for the reason
    # every row above is.
    SCHEMA_18_VERSION: frozenset(
        {
            "applies_when",
            "options",
            "fact_qualifiers",
            "recurs",
            "prose_retention_reason_code",
        }
    ),
    # Schema 19 adds fact families and four omit-when-empty fact fields and
    # no component key, so its row repeats schema 18's.
    SCHEMA_19_VERSION: frozenset(
        {
            "applies_when",
            "options",
            "fact_qualifiers",
            "recurs",
            "prose_retention_reason_code",
        }
    ),
    # Schema 20 adds one fact family and no component key, so its row
    # repeats schema 19's.
    SCHEMA_20_VERSION: frozenset(
        {
            "applies_when",
            "options",
            "fact_qualifiers",
            "recurs",
            "prose_retention_reason_code",
        }
    ),
    # Schema 21 adds two fact families and no component key, so its row
    # repeats schema 20's.
    SCHEMA_21_VERSION: frozenset(
        {
            "applies_when",
            "options",
            "fact_qualifiers",
            "recurs",
            "prose_retention_reason_code",
        }
    ),
    # Schema 22 adds one fact family and no component key, so its row
    # repeats schema 21's.
    SCHEMA_22_VERSION: frozenset(
        {
            "applies_when",
            "options",
            "fact_qualifiers",
            "recurs",
            "prose_retention_reason_code",
        }
    ),
    # Schema 23 adds fields to one fact family and no component key, so its
    # row repeats schema 22's.
    SCHEMA_23_VERSION: frozenset(
        {
            "applies_when",
            "options",
            "fact_qualifiers",
            "recurs",
            "prose_retention_reason_code",
        }
    ),
    # Schema 24 adds two fact families and no component key, so its row
    # repeats schema 23's.
    SCHEMA_24_VERSION: frozenset(
        {
            "applies_when",
            "options",
            "fact_qualifiers",
            "recurs",
            "prose_retention_reason_code",
        }
    ),
    # Schema 25 adds five fact families and no component key, likewise.
    SCHEMA_25_VERSION: frozenset(
        {
            "applies_when",
            "options",
            "fact_qualifiers",
            "recurs",
            "prose_retention_reason_code",
        }
    ),
    # Schema 26 adds one fact family and no component key, likewise.
    SCHEMA_26_VERSION: frozenset(
        {
            "applies_when",
            "options",
            "fact_qualifiers",
            "recurs",
            "prose_retention_reason_code",
        }
    ),
    # Schema 27 adds two fact families and no component key, likewise.
    SCHEMA_27_VERSION: frozenset(
        {
            "applies_when",
            "options",
            "fact_qualifiers",
            "recurs",
            "prose_retention_reason_code",
        }
    ),
    # Schema 28 adds one fact family and no component key, likewise.
    SCHEMA_28_VERSION: frozenset(
        {
            "applies_when",
            "options",
            "fact_qualifiers",
            "recurs",
            "prose_retention_reason_code",
        }
    ),
    # Schema 29 adds six fact families and no component key, likewise.
    SCHEMA_29_VERSION: frozenset(
        {
            "applies_when",
            "options",
            "fact_qualifiers",
            "recurs",
            "prose_retention_reason_code",
        }
    ),
    # Schema 30 adds one fact family and no component key, likewise.
    SCHEMA_30_VERSION: frozenset(
        {
            "applies_when",
            "options",
            "fact_qualifiers",
            "recurs",
            "prose_retention_reason_code",
        }
    ),
    # Schema 31 adds six fact families and no component key, likewise.
    SCHEMA_31_VERSION: frozenset(
        {
            "applies_when",
            "options",
            "fact_qualifiers",
            "recurs",
            "prose_retention_reason_code",
        }
    ),
    # Schema 32 adds four fact families and no component key, likewise.
    SCHEMA_32_VERSION: frozenset(
        {
            "applies_when",
            "options",
            "fact_qualifiers",
            "recurs",
            "prose_retention_reason_code",
        }
    ),
    # Schema 33 adds one fact family and no component key, likewise.
    SCHEMA_33_VERSION: frozenset(
        {
            "applies_when",
            "options",
            "fact_qualifiers",
            "recurs",
            "prose_retention_reason_code",
        }
    ),
    # Schema 34 adds four fact families and no component key, likewise.
    SCHEMA_34_VERSION: frozenset(
        {
            "applies_when",
            "options",
            "fact_qualifiers",
            "recurs",
            "prose_retention_reason_code",
        }
    ),
    # Schema 35 adds six fact families, one vocabulary member and no
    # component key, likewise.
    SCHEMA_35_VERSION: frozenset(
        {
            "applies_when",
            "options",
            "fact_qualifiers",
            "recurs",
            "prose_retention_reason_code",
        }
    ),
    # Schema 36 adds seven fact families and no component key, likewise.
    SCHEMA_36_VERSION: frozenset(
        {
            "applies_when",
            "options",
            "fact_qualifiers",
            "recurs",
            "prose_retention_reason_code",
        }
    ),
    # Schema 37 adds seven fact families and no component key, likewise.
    SCHEMA_37_VERSION: frozenset(
        {
            "applies_when",
            "options",
            "fact_qualifiers",
            "recurs",
            "prose_retention_reason_code",
        }
    ),
    # Schema 38 adds eight fact families and no component key, likewise.
    SCHEMA_38_VERSION: frozenset(
        {
            "applies_when",
            "options",
            "fact_qualifiers",
            "recurs",
            "prose_retention_reason_code",
        }
    ),
    # Schema 39 adds three fact families and no component key, likewise.
    SCHEMA_39_VERSION: frozenset(
        {
            "applies_when",
            "options",
            "fact_qualifiers",
            "recurs",
            "prose_retention_reason_code",
        }
    ),
    # Schema 40 adds sixteen fact families and no component key, likewise.
    SCHEMA_40_VERSION: frozenset(
        {
            "applies_when",
            "options",
            "fact_qualifiers",
            "recurs",
            "prose_retention_reason_code",
        }
    ),
    # Schema 41 adds two Sense members, one fact field and no component key.
    SCHEMA_41_VERSION: frozenset(
        {
            "applies_when",
            "options",
            "fact_qualifiers",
            "recurs",
            "prose_retention_reason_code",
        }
    ),
    # Schema 42 corrects the manifest rendering and adds no component key.
    SCHEMA_42_VERSION: frozenset(
        {
            "applies_when",
            "options",
            "fact_qualifiers",
            "recurs",
            "prose_retention_reason_code",
        }
    ),
    # Schema 43 adds one ApplicabilityKind member and no component key.
    SCHEMA_43_VERSION: frozenset(
        {
            "applies_when",
            "options",
            "fact_qualifiers",
            "recurs",
            "prose_retention_reason_code",
        }
    ),
}

# Minting a new schema without giving it a row here would leave the current
# contract unserializable rather than silently wrong, which is the direction
# this whole module fails in.
assert REPRESENTATION_SCHEMA_VERSION in _MERGED_COMPONENT_FIELDS, (
    f"representation schema {REPRESENTATION_SCHEMA_VERSION!r} declares no "
    "component key set; add its row to _MERGED_COMPONENT_FIELDS"
)


def _emitted_component_fields(schema_version: str) -> frozenset[str]:
    """The component keys *schema_version* emits, or fail closed.

    Resolved once per payload rather than per component, so a draft with no
    components still refuses an unknown version instead of serializing an empty
    component list under a contract nobody recognises.
    """
    try:
        return _MERGED_COMPONENT_FIELDS[schema_version]
    except KeyError:
        raise UnsupportedSchemaVersionError(schema_version) from None


#: Merged versions whose reference contract admits a record-owned reference
#: (:data:`RECORD_OWNED_REFERENCE`). Its own registry rather than a row in
#: ``_MERGED_COMPONENT_FIELDS``: that table answers "which component keys does
#: this version emit", and record ownership adds no key — it widens an existing
#: field's domain. Folding the two would make one table answer two questions,
#: and the next reader would have to know which.
#:
#: Explicit membership, never ordering, for the same reason ``_VERSION_STATES``
#: is: an unrecognised declaration states nothing and fails closed.
_RECORD_OWNED_REFERENCE_VERSIONS: frozenset[str] = frozenset(
    {
        SCHEMA_4_VERSION,
        SCHEMA_5_VERSION,
        SCHEMA_6_VERSION,
        SCHEMA_7_VERSION,
        SCHEMA_8_VERSION,
        SCHEMA_9_VERSION,
        SCHEMA_10_VERSION,
        SCHEMA_11_VERSION,
        SCHEMA_12_VERSION,
        SCHEMA_13_VERSION,
        SCHEMA_14_VERSION,
        SCHEMA_15_VERSION,
        SCHEMA_16_VERSION,
        SCHEMA_17_VERSION,
        SCHEMA_18_VERSION,
        SCHEMA_19_VERSION,
        SCHEMA_20_VERSION,
        SCHEMA_21_VERSION,
        SCHEMA_22_VERSION,
        SCHEMA_23_VERSION,
        SCHEMA_24_VERSION,
        SCHEMA_25_VERSION,
        SCHEMA_26_VERSION,
        SCHEMA_27_VERSION,
        SCHEMA_28_VERSION,
        SCHEMA_29_VERSION,
        SCHEMA_30_VERSION,
        SCHEMA_31_VERSION,
        SCHEMA_32_VERSION,
        SCHEMA_33_VERSION,
        SCHEMA_34_VERSION,
        SCHEMA_35_VERSION,
        SCHEMA_36_VERSION,
        SCHEMA_37_VERSION,
        SCHEMA_38_VERSION,
        SCHEMA_39_VERSION,
        SCHEMA_40_VERSION,
        SCHEMA_41_VERSION,
        SCHEMA_42_VERSION,
        SCHEMA_43_VERSION,
    }
)

#: The versions whose prose bindings may be scoped to one option of a choice.
#: Schema 6 and later; stated as a set rather than a comparison for the same
#: reason ``_MERGED_COMPONENT_FIELDS`` is a registry.
_OPTION_SCOPED_PROSE_VERSIONS: frozenset[str] = frozenset(
    {
        SCHEMA_6_VERSION,
        SCHEMA_7_VERSION,
        SCHEMA_8_VERSION,
        SCHEMA_9_VERSION,
        SCHEMA_10_VERSION,
        SCHEMA_11_VERSION,
        SCHEMA_12_VERSION,
        SCHEMA_13_VERSION,
        SCHEMA_14_VERSION,
        SCHEMA_15_VERSION,
        SCHEMA_16_VERSION,
        SCHEMA_17_VERSION,
        SCHEMA_18_VERSION,
        SCHEMA_19_VERSION,
        SCHEMA_20_VERSION,
        SCHEMA_21_VERSION,
        SCHEMA_22_VERSION,
        SCHEMA_23_VERSION,
        SCHEMA_24_VERSION,
        SCHEMA_25_VERSION,
        SCHEMA_26_VERSION,
        SCHEMA_27_VERSION,
        SCHEMA_28_VERSION,
        SCHEMA_29_VERSION,
        SCHEMA_30_VERSION,
        SCHEMA_31_VERSION,
        SCHEMA_32_VERSION,
        SCHEMA_33_VERSION,
        SCHEMA_34_VERSION,
        SCHEMA_35_VERSION,
        SCHEMA_36_VERSION,
        SCHEMA_37_VERSION,
        SCHEMA_38_VERSION,
        SCHEMA_39_VERSION,
        SCHEMA_40_VERSION,
        SCHEMA_41_VERSION,
        SCHEMA_42_VERSION,
        SCHEMA_43_VERSION,
    }
)

#: The versions whose prose bindings may state a *retention* reason instead of
#: an irreducibility one. Schema 12 and later; its own registry rather than a
#: row in ``_MERGED_COMPONENT_FIELDS`` for the reason the two registries above
#: are their own — that table answers which *component* keys a version emits,
#: and this is a prose-binding key.
_RETENTION_REASON_PROSE_VERSIONS: frozenset[str] = frozenset(
    {
        SCHEMA_12_VERSION,
        SCHEMA_13_VERSION,
        SCHEMA_14_VERSION,
        SCHEMA_15_VERSION,
        SCHEMA_16_VERSION,
        SCHEMA_17_VERSION,
        SCHEMA_18_VERSION,
        SCHEMA_19_VERSION,
        SCHEMA_20_VERSION,
        SCHEMA_21_VERSION,
        SCHEMA_22_VERSION,
        SCHEMA_23_VERSION,
        SCHEMA_24_VERSION,
        SCHEMA_25_VERSION,
        SCHEMA_26_VERSION,
        SCHEMA_27_VERSION,
        SCHEMA_28_VERSION,
        SCHEMA_29_VERSION,
        SCHEMA_30_VERSION,
        SCHEMA_31_VERSION,
        SCHEMA_32_VERSION,
        SCHEMA_33_VERSION,
        SCHEMA_34_VERSION,
        SCHEMA_35_VERSION,
        SCHEMA_36_VERSION,
        SCHEMA_37_VERSION,
        SCHEMA_38_VERSION,
        SCHEMA_39_VERSION,
        SCHEMA_40_VERSION,
        SCHEMA_41_VERSION,
        SCHEMA_42_VERSION,
        SCHEMA_43_VERSION,
    }
)


#: The versions whose references may name alternative destinations: a
#: component grain, a label, a situation and a class route. Schema 17 on.
_REFERENCE_ALTERNATIVE_VERSIONS: frozenset[str] = frozenset(
    {
        SCHEMA_17_VERSION,
        SCHEMA_18_VERSION,
        SCHEMA_19_VERSION,
        SCHEMA_20_VERSION,
        SCHEMA_21_VERSION,
        SCHEMA_22_VERSION,
        SCHEMA_23_VERSION,
        SCHEMA_24_VERSION,
        SCHEMA_25_VERSION,
        SCHEMA_26_VERSION,
        SCHEMA_27_VERSION,
        SCHEMA_28_VERSION,
        SCHEMA_29_VERSION,
        SCHEMA_30_VERSION,
        SCHEMA_31_VERSION,
        SCHEMA_32_VERSION,
        SCHEMA_33_VERSION,
        SCHEMA_34_VERSION,
        SCHEMA_35_VERSION,
        SCHEMA_36_VERSION,
        SCHEMA_37_VERSION,
        SCHEMA_38_VERSION,
        SCHEMA_39_VERSION,
        SCHEMA_40_VERSION,
        SCHEMA_41_VERSION,
        SCHEMA_42_VERSION,
        SCHEMA_43_VERSION,
    }
)


def _prose_binding_payload(
    binding: ProseBindingDraft, schema_version: str
) -> dict[str, object]:
    """One prose binding's canonical payload under *schema_version*.

    ``option_key`` is emitted **only when it carries meaning**, which is the
    same omit-when-empty rule the representation walker applies to a
    post-schema-3 fact field and for the same purpose: every binding accepted
    before schema 6 has the exact payload — and therefore the exact provenance
    coordinate — it already had.

    ``prose_retention_reason_code`` follows the same rule, minted by schema 12:
    omitted when unset, so every binding accepted under schemas 1-11 keeps its
    exact payload and provenance coordinate, and refused rather than dropped
    when a binding that states one declares a contract that has no such key.

    A binding that *is* option-scoped under a contract with no such scope is
    refused rather than flattened to the component, because flattening it would
    silently widen governing prose to arms the source does not govern.
    """
    if (
        binding.option_key != COMPONENT_WIDE_PROSE
        and schema_version not in _OPTION_SCOPED_PROSE_VERSIONS
    ):
        raise LegacySchemaPayloadError(
            f"prose binding {binding.record_key}/{binding.component_key} is "
            f"scoped to option {binding.option_key!r}, but declares schema "
            f"{schema_version!r}, which has no option-scoped prose — that "
            f"arrived with {SCHEMA_6_VERSION}; refusing to omit meaning-bearing "
            "data to reproduce a legacy identity"
        )
    payload: dict[str, object] = {
        "record_key": binding.record_key,
        "component_key": binding.component_key,
        "chunk_id": binding.chunk_id,
        # The accepted span and its extent are meaning-bearing. A binding moved
        # to a different clause of the same chunk governs different text, so it
        # is a different projection — the same reason the chunk itself has
        # always been in this payload.
        "span_id": binding.span_id,
        "chunk_char_start": binding.chunk_char_start,
        "chunk_char_end": binding.chunk_char_end,
        # Unconditional since schema 1, and stays unconditional: a binding
        # retained under schema 12 for a reducibility reason emits ``null``
        # here, which is the distinction schema 12 mints. Omitting the key
        # instead would make "retained for a different reason" and "written
        # before this key existed" the same bytes.
        "irreducibility_reason_code": binding.irreducibility_reason_code,
    }
    if binding.option_key != COMPONENT_WIDE_PROSE:
        payload["option_key"] = binding.option_key
    if binding.prose_retention_reason_code is not None:
        if schema_version not in _RETENTION_REASON_PROSE_VERSIONS:
            raise LegacySchemaPayloadError(
                f"prose binding {binding.record_key}/{binding.component_key} "
                f"states retention reason "
                f"{binding.prose_retention_reason_code!r}, but declares schema "
                f"{schema_version!r}, which has no prose retention reason — "
                f"that arrived with {SCHEMA_12_VERSION}; refusing to omit "
                "meaning-bearing data to reproduce a legacy identity"
            )
        payload["prose_retention_reason_code"] = binding.prose_retention_reason_code
    return payload


def _reference_payload(
    reference: ReferenceDraft, schema_version: str
) -> dict[str, object]:
    """One reference's canonical payload under *schema_version*.

    The payload itself is version-independent — schema 4 widened
    ``from_component_key``'s domain rather than adding a key — so an inherited
    component-owned reference is byte-identical under both contracts and the
    fifteen accepted conditions-1 references do not move.

    What *is* version-dependent is legality. A record-owned reference states
    something a schema-3 contract cannot: that a record cites another record in
    its own right. Serializing it under schema 3 would produce a payload whose
    bytes an earlier reviewer would read as a component-owned reference to a
    component named ``""``, which is a restamp. It is refused in the same words
    and the same direction ``_component_versioned_payload`` refuses a too-new
    component key.
    """
    if (
        reference.from_component_key == RECORD_OWNED_REFERENCE
        and schema_version not in _RECORD_OWNED_REFERENCE_VERSIONS
    ):
        raise LegacySchemaPayloadError(
            f"reference {reference.scope_key}:{reference.source_text!r} is owned "
            f"by record {reference.from_record_key} directly, but declares schema "
            f"{schema_version!r}, which has no record-owned reference form — that "
            f"arrived with {SCHEMA_4_VERSION}; refusing to omit meaning-bearing "
            "data to reproduce a legacy identity"
        )
    payload: dict[str, object] = {
        "from_record_key": reference.from_record_key,
        "from_component_key": reference.from_component_key,
        "source_text": reference.source_text,
        "scope_key": reference.scope_key,
        "target_record_key": reference.target_record_key,
    }
    # Schema 17's alternative-destination keys follow the omit-when-empty rule,
    # so every reference accepted before it keeps its exact payload, and one
    # that states any of them under an earlier contract is refused, not dropped.
    alternative: dict[str, object] = {
        key: value
        for key, value in (
            ("target_component_key", reference.target_component_key),
            ("alternative_label", reference.alternative_label),
            (
                "situation",
                None if reference.situation is None else reference.situation.value,
            ),
            ("class_record_key", reference.class_record_key),
            ("minimum_class_level", reference.minimum_class_level),
        )
        if value not in ("", None, 0)
    }
    if alternative and schema_version not in _REFERENCE_ALTERNATIVE_VERSIONS:
        raise LegacySchemaPayloadError(
            f"reference {reference.scope_key}:{reference.source_text!r} states "
            f"{sorted(alternative)}, but declares schema {schema_version!r}, which "
            f"has no alternative-destination keys — those arrived with "
            f"{SCHEMA_17_VERSION}; refusing to omit meaning-bearing data to "
            "reproduce a legacy identity"
        )
    payload.update(alternative)
    return payload


def _references_payload(
    references: tuple[ReferenceDraft, ...], schema_version: str
) -> list[dict[str, object]]:
    """The references' canonical payload, keeping the order routes carry.

    Independent references are a set and stay canonically ordered. A labelled
    citation is not (ADR-005d Decision 7, 2026-10-01): its routes are read in
    stated order, each route's landing before its support, so its members are
    emitted as one run in stated order and only the runs are sorted, by
    citation. With no labelled reference this is exactly the plain canonical
    order, so every unrouted payload keeps its bytes.
    """
    unrouted: list[dict[str, object]] = []
    routed: dict[tuple[str, str, str, str], list[dict[str, object]]] = {}
    for ref in references:
        payload = _reference_payload(ref, schema_version)
        if not ref.alternative_label:
            unrouted.append(payload)
            continue
        citation = (
            ref.from_record_key,
            ref.from_component_key,
            ref.source_text,
            ref.scope_key,
        )
        routed.setdefault(citation, []).append(payload)
    return [
        *canonical_order(unrouted),
        *(
            payload
            for citation in sorted(routed, key=canonical_bytes)
            for payload in routed[citation]
        ),
    ]


def _component_versioned_payload(
    component: ComponentDraft, schema_version: str, emitted: frozenset[str]
) -> dict[str, object]:
    """The post-schema-1 component keys *this* schema version emits.

    Owner Decision 2026-08-20 (Option A) established the rule at the
    ``0027 -> 0028`` boundary: a projection persisted under schema 1 must still
    reconstruct with its original UUID, payload hash, derived IDs, and recorded
    digest after the upgrade. Its canonical wire payload never had those keys,
    so emitting them — even as ``null`` and ``[]`` — re-identifies unchanged
    historical state as a different projection and makes
    ``verify_persisted_state`` reject it.

    The rule is general, not a schema-1 exception: **every** merged version
    serializes exactly its own key set. Schema 3 proved why. It added
    ``fact_qualifiers`` with only a schema-1 branch in place, so schema-2
    payloads silently gained a key their merged contract never had and
    re-identified the same way schema 1 once did.

    This preserves historical *reconstruction* only. It does not revoke #137's
    clean-baseline policy, does not establish general legacy compatibility, and
    does not make a superseded projection activatable —
    ``validate_schema_binding`` still refuses one as current authority,
    unchanged.

    The omission and the fail-closed check are the same loop on purpose: the
    code that decides to drop a field is the code that must prove the field is
    empty, or the two could drift into silently discarding meaning.
    """
    payload: dict[str, object] = {}
    for field in _COMPONENT_FIELDS:
        if field.omit_when_empty and not field.holds_meaning(component):
            # Absent and default say the same thing for a post-schema-3 key, so
            # one canonical form serves both and an inherited component keeps
            # the exact payload it was accepted with.
            continue
        if field.key in emitted:
            payload[field.key] = field.payload(component)
        elif field.holds_meaning(component):
            raise LegacySchemaPayloadError(
                f"component {component.record_key}/{component.semantic_key} "
                f"declares schema {schema_version!r}, which has no "
                f"{field.key!r} key — that arrived with {field.introduced_in}; "
                "refusing to omit meaning-bearing data to reproduce a legacy "
                "identity"
            )
    return payload


def representation_payload(
    draft: RepresentationDraft,
    *,
    schema_version: str = REPRESENTATION_SCHEMA_VERSION,
) -> dict[str, object]:
    """Canonical, identity-bearing payload of the keyed representation.

    Every collection here is unordered by meaning except a labelled
    citation's routes (see :func:`_references_payload`), so each is ordered by
    its elements' complete canonical payload rather than by a chosen subset of
    fields — see :mod:`canonical` for why a partial sort key is a defect
    waiting for the next field. Keyed throughout, so nothing derived from the
    identity is inside the thing the identity is computed from.

    Resolving the version's key set here — once, before any component — is what
    makes an unrecognised version fail closed even for a draft with no
    components at all.
    """
    emitted = _emitted_component_fields(schema_version)
    return {
        "records": canonical_order(
            {
                "semantic_key": r.semantic_key,
                "kind": r.kind.value,
                "parent_key": r.parent_key,
            }
            for r in draft.records
        ),
        "components": canonical_order(
            {
                "record_key": c.record_key,
                "semantic_key": c.semantic_key,
                "handling": c.handling.value,
                "irreducibility_reason_code": c.irreducibility_reason_code,
                "facts": canonical_order(fact_payload(f) for f in c.facts),
                **_component_versioned_payload(c, schema_version, emitted),
            }
            for c in draft.components
        ),
        "prose_bindings": canonical_order(
            _prose_binding_payload(b, schema_version) for b in draft.prose_bindings
        ),
        "relationships": canonical_order(
            {
                "source_record_key": r.source_record_key,
                "target_record_key": r.target_record_key,
                "kind": r.kind.value,
            }
            for r in draft.relationships
        ),
        "references": _references_payload(draft.references, schema_version),
        "provenance": canonical_order(
            {
                "target_kind": p.target_kind.value,
                "target_key": list(p.target_key),
                "span_id": p.span_id,
                "role": p.role.value,
            }
            for p in draft.provenance
        ),
    }


def projection_payload(candidate: ProjectionCandidate) -> dict[str, object]:
    """The complete meaning-bearing payload a projection identity covers.

    ``representation_schema`` is here because the representation payload alone
    does not say what its contents are *allowed to mean*. A candidate whose
    facts all belong to families a schema change did not touch produces byte-
    identical content before and after that change, and without this block it
    would keep the same UUID across two different union contracts — so a stored
    binding could not identify which contract governs it (ADR-005d Decisions 4
    and 6).

    Taken from the candidate's declaration rather than from the module
    constants, for the same reason ``classification_payload`` takes the policy
    from the ledger: substituting current code here would re-identify history.

    ``review_units`` is emitted only when the candidate states one. ADR-005d
    Decision 6 requires an accepted review inventory to participate in this
    identity, and the same decision requires that "existing recorded identities
    are not reinterpreted under the new policy" — an always-present empty list
    would satisfy the first and break the second, re-identifying every
    projection built before the Owner Decision of 2026-09-16. Same
    omit-when-empty discipline as ``lifts`` and ``policy_transitions`` in the
    accepted-inputs payload, and for the same reason.
    """
    payload: dict[str, object] = {
        "release_binding": release_binding_payload(candidate.binding),
        "classification": classification_payload(candidate.classification),
        "representation_schema": {
            "version": candidate.schema_version,
            "hash": candidate.schema_hash,
        },
        # Serialized under the candidate's *own* declared schema, for the same
        # reason the schema block above is taken from the declaration rather
        # than the module constants: substituting current code here would
        # re-identify history.
        "representation": representation_payload(
            candidate.representation, schema_version=candidate.schema_version
        ),
    }
    if candidate.review_units:
        payload["review_units"] = review_unit_payload(candidate.review_units)
    return payload


def validate_schema_binding(candidate: ProjectionCandidate) -> tuple[str, ...]:
    """Return violations of the candidate's declared representation schema.

    The mirror of :func:`~.accounting.validate_policy_binding`: a candidate
    declaring a schema this build does not implement must fail rather than be
    built under a union it never agreed to. Unsupported and mismatched are the
    same refusal here — both mean the declaration and the code disagree about
    what a fact may say.

    Publication is the strict end of one invariant, not a second one. Accepted
    authority may declare any contract this build accepts authority under —
    ``schema_lift.schema_binding_violations``, which admits a registered
    succession's endpoints; a projection about to become *current* authority
    must declare the live pair exactly, because that is the union whose meaning
    this build can still validate. The meaning half is identical, and it is
    checked here too: a candidate can be constructed directly or reconstructed
    from persisted rows, so neither the loader nor ``accept_proposal`` stands
    between it and publication (#137 round 4).
    """
    findings: list[str] = []
    if candidate.schema_version != REPRESENTATION_SCHEMA_VERSION:
        findings.append(
            f"candidate declares representation schema {candidate.schema_version!r}, "
            f"build implements {REPRESENTATION_SCHEMA_VERSION!r}"
        )
    expected = representation_schema_hash()
    if candidate.schema_hash != expected:
        findings.append(
            f"candidate declares representation schema hash "
            f"{candidate.schema_hash!r}, committed union hashes to {expected!r}"
        )
    # Reported rather than raised, so an illegal candidate reaches the
    # publication gate as a SCHEMA_MISMATCH verdict instead of an exception out
    # of the payload renderer.
    findings.extend(
        declared_meaning_violations(candidate.representation, candidate.schema_version)
    )
    return tuple(findings)


def projection_uuid(candidate: ProjectionCandidate) -> str:
    """Content-derived projection identity.

    Any change to the bound release, the accepted classification, the declared
    semantic policy, record assembly, components, facts, prose bindings,
    relationships, references, or provenance mints a different projection.
    """
    return content_id("mechanical_projection", projection_payload(candidate))


def derive_record_id(projection_uuid_: str, record_key: str) -> str:
    """Stable record ID — projection identity plus the committed semantic key."""
    return content_id("mechanical_record", projection_uuid_, record_key)


def derive_component_id(
    projection_uuid_: str, record_key: str, component_key: str
) -> str:
    """Stable component ID."""
    return content_id(
        "mechanical_component", projection_uuid_, record_key, component_key
    )


def recurrence_payload(recurrence: Recurrence | None) -> dict[str, object] | None:
    """Canonical payload of one recurrence, or ``None``.

    Delegates to the representation walker for the same reason
    :func:`applicability_payload` does: one serialization of one structure.
    """
    if recurrence is None:
        return None
    return _dataclass_payload(recurrence)


def applicability_payload(
    applicability: Applicability | None,
) -> dict[str, object] | None:
    """Canonical payload of one applicability, or ``None``.

    Delegates to the representation walker rather than restating the field list
    here. Two hand-written serializations of one structure is exactly the drift
    this module refuses elsewhere, and the walker already owns the rule that
    matters: a post-schema-3 field is omitted when it carries no meaning, which
    is what keeps a schema-3 applicability byte-identical after schema 4 exists.

    Every schema-1..3 field is still emitted unconditionally, including the
    unset ones, so a payload's key set remains the shape for those and the
    loader can still reject on it.
    """
    if applicability is None:
        return None
    return _dataclass_payload(applicability)


#: The exact key set :func:`applicability_payload` emits, and therefore the
#: exact key set a stored or committed applicability payload must carry. It is
#: closed in both directions: a missing key is lost content, and an extra key
#: is a claim about a field the shape does not have — most often a misspelling
#: that would otherwise enter as silently ignored.
_APPLICABILITY_PAYLOAD_KEYS = frozenset(
    {
        "kind",
        "negated",
        "quantity",
        "comparison",
        "value",
        "any_of",
        "trigger",
        "phase",
    }
)

#: Post-schema-3 applicability keys. Admissible when present and admissible when
#: absent — the canonical payload omits them when they carry no meaning, so
#: absence reads as the declared default and nothing is lost. They are kept out
#: of the required set above so a schema-3 payload still validates unchanged.
#: Schema 6 added five more on the same terms, and schema 7 one.
_APPLICABILITY_OPTIONAL_KEYS = frozenset(
    {
        "outcome",
        "damage_outcome",
        "unit",
        "band",
        "condition",
        "effect_state",
        "obscurement",
        "cover",
        "any_of_terms",
        "casting_time",
        # Schema 40 (CRD Issue 15d C28).
        "perception",
        "target_role",
    }
)
_SIZE_COMPARISON_PAYLOAD_KEYS = frozenset(
    {"category", "relation", "at_least", "at_most", "measured", "reference"}
)


def applicability_payload_violations(raw: object) -> list[str]:
    """Violations of one applicability *payload*'s key set and array shape.

    The typed invariant checker owns the field contract, but it can only see
    what was already constructed: a payload with a misspelled or missing key
    never reaches it as the field it was meant to be. This is the half of the
    contract that lives in the JSON, and both the accepted-input loader and the
    persisted-state loader run it before constructing anything.

    Primitive *types* are deliberately not re-checked here — the typed
    invariants own that, so there is one statement of the rule rather than two
    that can drift.
    """
    if not isinstance(raw, dict):
        return [f"applicability is {type(raw).__name__}, not an object"]
    findings: list[str] = []
    supplied = set(raw)
    if missing := sorted(_APPLICABILITY_PAYLOAD_KEYS - supplied):
        findings.append(f"applicability payload is missing {missing}")
    if extra := sorted(
        supplied - _APPLICABILITY_PAYLOAD_KEYS - _APPLICABILITY_OPTIONAL_KEYS
    ):
        findings.append(f"applicability payload carries unexpected {extra}")
    any_of = raw.get("any_of")
    if "any_of" in supplied:
        if not isinstance(any_of, list):
            findings.append(f"any_of is {type(any_of).__name__}, not an array")
        else:
            for index, member in enumerate(any_of):
                if not isinstance(member, dict):
                    findings.append(
                        f"any_of[{index}] is {type(member).__name__}, not an object"
                    )
                    continue
                held = set(member)
                if lost := sorted(_SIZE_COMPARISON_PAYLOAD_KEYS - held):
                    findings.append(f"any_of[{index}] is missing {lost}")
                if odd := sorted(held - _SIZE_COMPARISON_PAYLOAD_KEYS):
                    findings.append(f"any_of[{index}] carries unexpected {odd}")
    terms = raw.get("any_of_terms")
    if terms is not None:
        if not isinstance(terms, list):
            findings.append(f"any_of_terms is {type(terms).__name__}, not an array")
        else:
            # Each term is a whole applicability, so it is checked by this same
            # function rather than by a second statement of the key set - but
            # exactly one level down. Depth 1 is the typed contract, and a
            # payload nested arbitrarily deep would otherwise exhaust the stack
            # here rather than failing as the malformed payload it is.
            for index, term in enumerate(terms):
                at = f"any_of_terms[{index}]"
                if isinstance(term, dict) and term.get("any_of_terms"):
                    findings.append(f"{at} states terms of its own")
                    continue
                findings.extend(
                    f"{at}: {finding}"
                    for finding in applicability_payload_violations(term)
                )
    return findings


def derive_fact_id(
    projection_uuid_: str,
    record_key: str,
    component_key: str,
    fact: object,
    option_key: str = "",
) -> str:
    """Stable fact ID, keyed by the fact's content rather than its position.

    A fact held directly on the component derives from the same four parts it
    always has, so **every pre-schema-2 fact id is unchanged**; an option fact
    adds its option key, which is what keeps one fact appearing in two options
    of a component from collapsing to a single id.
    """
    parts: tuple[str, ...] = (
        projection_uuid_,
        record_key,
        component_key,
        fact_key(fact),
    )
    if option_key:
        parts = (*parts, option_key)
    return content_id("mechanical_fact", *parts)


@dataclass(frozen=True)
class IdentifiedProjection:
    """A candidate plus the identities derived from it, in that order."""

    candidate: ProjectionCandidate
    projection_uuid: str
    payload_hash: str
    record_ids: dict[str, str]
    component_ids: dict[tuple[str, str], str]
    #: Keyed ``(record_key, component_key, option_key, fact_key)`` — the
    #: option key is ``""`` for a fact held directly on the component.
    fact_ids: dict[tuple[str, str, str, str], str]


def identify_projection(candidate: ProjectionCandidate) -> IdentifiedProjection:
    """Compute the projection identity, then every stable subidentity from it.

    Identification is not proof: the result may still be unpublishable. See
    :func:`validate_candidate` and the persistence/gate layers.
    """
    payload = projection_payload(candidate)
    uuid_ = content_id("mechanical_projection", payload)
    draft = candidate.representation

    record_ids = {
        r.semantic_key: derive_record_id(uuid_, r.semantic_key) for r in draft.records
    }
    component_ids = {
        (c.record_key, c.semantic_key): derive_component_id(
            uuid_, c.record_key, c.semantic_key
        )
        for c in draft.components
    }
    # Keyed by option as well as component: the same fact in two options of
    # one component is two distinct pieces of authority, and a shared id would
    # make one of them unaddressable in persistence and provenance alike.
    fact_ids = {
        (c.record_key, c.semantic_key, option_key, fact_key(f)): derive_fact_id(
            uuid_, c.record_key, c.semantic_key, f, option_key
        )
        for c in draft.components
        for option_key, scoped in (
            ("", c.facts),
            *((o.semantic_key, o.facts) for o in c.options),
        )
        for f in scoped
    }

    return IdentifiedProjection(
        candidate=candidate,
        projection_uuid=uuid_,
        payload_hash=hash_obj(payload),
        record_ids=record_ids,
        component_ids=component_ids,
        fact_ids=fact_ids,
    )


def validate_candidate(
    candidate: ProjectionCandidate, corpus: BoundCorpusSnapshot
) -> tuple[str, ...]:
    """Return every violation that blocks this candidate from being published.

    Covers the bound release's agreement with the candidate, the declared
    policy binding, the span partition over each represented leaf, closed
    reason codes, explicit acceptance, and the keyed representation. An empty
    result means the candidate is internally honest — it does *not* mean the
    projection is complete, persisted, reconstructable, or publishable. Those
    are proven by the persistence layer and the exact completeness gate,
    against reconstructed state.

    *corpus* is the single resolved view of the bound 5c release, so every
    release-scoped check reads the same source rather than querying its own.
    """
    findings: list[str] = []
    ledger = candidate.classification
    binding = candidate.binding

    # The candidate, its classification, and the snapshot must all name one
    # release. Two of the three agreeing is not agreement.
    if binding.package_uuid != corpus.package_uuid:
        findings.append(
            f"binding names package {binding.package_uuid}, corpus snapshot is "
            f"{corpus.package_uuid}"
        )
    if binding.release_version != corpus.release_version:
        findings.append(
            f"binding names release {binding.release_version}, corpus snapshot is "
            f"{corpus.release_version}"
        )
    if ledger.package_uuid != binding.package_uuid:
        findings.append(
            f"classification names package {ledger.package_uuid}, binding is "
            f"{binding.package_uuid}"
        )
    if ledger.release_version != binding.release_version:
        findings.append(
            f"classification names release {ledger.release_version}, binding is "
            f"{binding.release_version}"
        )

    findings.extend(validate_policy_binding(ledger))
    # The meaning half of the same declaration. ``validate_policy_binding``
    # compares the ledger's declared pair against the build's; this asks whether
    # the representation states anything that pair has no catalog for — the
    # exact split ``validate_schema_binding`` already makes between the declared
    # schema pair and ``declared_meaning_violations``.
    findings.extend(
        policy_meaning_violations(candidate.representation, ledger.policy_version)
    )
    findings.extend(validate_schema_binding(candidate))

    leaf_lengths = corpus.leaf_lengths
    claimed_leaves = {s.leaf_id for s in ledger.spans}
    # The two accepted ways a leaf can be covered, unioned rather than counted.
    # A leaf an accepted review unit names has been read by a human at a
    # coherent boundary, which is what the Owner Decision of 2026-09-16 made
    # sufficient; a leaf with a complete span partition was covered the older
    # way and stays valid. Deliberately not a second coverage metric and
    # deliberately not a percentage: a leaf is covered or it is not.
    # Only a unit that accounts for itself buys the relaxation. A unit whose
    # decisions do not reach a leaf has reviewed nothing there, so that leaf is
    # held to the complete partition exactly as an unreviewed one is — and
    # ``review_unit_violations`` below reports why, rather than leaving a bare
    # partition gap to explain an accounting one.
    span_leaves = {span.span_id: span.leaf_id for span in ledger.spans}
    named_leaves = {
        leaf_id for unit in candidate.review_units for leaf_id in unit.leaf_ids
    }
    reviewed_leaves = {
        leaf_id
        for unit in candidate.review_units
        for leaf_id in _accounted_leaves(unit, span_leaves)
    }
    for leaf_id in sorted(claimed_leaves | named_leaves | set(leaf_lengths)):
        if leaf_id not in leaf_lengths:
            # Named honestly for whichever side claimed it: a unit that resolves
            # to a leaf the release does not have is a membership error, not a
            # classification error, and reporting it as the latter would send a
            # reviewer to look at spans that do not exist.
            how = (
                "classified" if leaf_id in claimed_leaves else "named by a review unit"
            )
            findings.append(f"leaf {leaf_id}: {how} but not in the bound release")
            continue
        findings.extend(
            validate_partition(
                leaf_id,
                leaf_lengths[leaf_id],
                ledger.spans,
                require_complete=leaf_id not in reviewed_leaves,
            )
        )

    findings.extend(
        review_unit_violations(
            candidate.review_units,
            candidate.representation,
            ledger.policy_version,
            ledger.spans,
        )
    )
    findings.extend(validate_reason_codes(ledger.spans))
    findings.extend(validate_acceptance(ledger))
    findings.extend(validate_representation(candidate.representation, ledger, corpus))
    return tuple(findings)
