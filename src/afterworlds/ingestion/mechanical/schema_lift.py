"""Authorized representation-schema succession for accepted authority — CRD Issue 5d.

Accepted authority is committed under the representation schema it was reviewed
under. When a later content batch needs a wider schema, the two have to meet:
``accept_proposal`` refuses a proposal whose schema differs from the prior
accepted artifact's, and that refusal is correct — a proposal built under a
union that means something else is not extending the reviewed authority, it is
replacing it.

This module supplies the one authorized way through, and nothing else.

**What a lift is, and what it is deliberately not.**

Owner Decision 2026-08-24 settled that a previously accepted fact key or
provenance coordinate may not move. :mod:`representation` implements that by
omitting a post-schema-3 field from the canonical payload when it carries no
meaning, so a schema-3 element's canonical form *is already* its schema-4
canonical form. A lift therefore never rewrites content. It:

1. **authorizes** the exact ``(version, hash) -> (version, hash)`` transition;
2. **proves** every inherited element is byte-identical under the new schema; and
3. **records** that it happened, as evidence rather than as identity.

That is a stronger guarantee than a transforming lift could give. A transforming
lift has to argue that its mapping preserved meaning; this one demonstrates that
nothing moved.

**The omission rule is not the whole story, and schema 5 is where that shows.**
A succession may also make a field *required* on a family an earlier contract
already had — :attr:`AbilityCheckFact.context` does exactly that — and a
required field is never omitted, so every payload of that family moves. Such a
succession is registrable only where the accepted artifact holds no element of
that family, and :func:`verify_lift` is what establishes it: the proof is byte
identity of what is actually there, element by element, not an argument from the
omission rule. Schema 5's registered row is legal because the accepted content
it was proved against — the ``conditions-1`` artifact as it stood when the lift
was verified — contains no ability-check fact at all, which its own tests assert
against those bytes rather than assume. The frozen specimen of that state is
``tests/ingestion/mechanical/data/legacy_conditions_1_unanchored_schema3.json``.
The production artifact has since been extended by ``hazards-1``, which *does*
carry ability-check facts, and that is not retroactive: a lift's legality is a
statement about the content it carried across, never about every batch a later
acceptance adds to the same file.

**Compatibility is declared, never inferred.** The registry is keyed by the exact
source pair and names its destination pair literally. Version ordering is not
evidence: "schema 4 is newer than schema 3" says nothing about whether schema 4
can carry schema 3's accepted content, and a build that reasoned that way would
authorize every future succession in advance. An unregistered pair fails closed.

The destination hash is written as a literal rather than computed from
``representation_schema_hash()``. Computing it would make the registry agree with
whatever the union currently is — so an unrelated later edit to the type surface
would silently re-authorize a transition nobody reviewed, which is exactly the
restamping this module exists to refuse.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from afterworlds.ingestion.corpus.hashing import canonical_bytes
from afterworlds.ingestion.mechanical.projection import representation_payload
from afterworlds.ingestion.mechanical.representation import (
    REPRESENTATION_COLLECTIONS,
    REPRESENTATION_SCHEMA_VERSION,
    RepresentationDraft,
    declared_meaning_violations,
    representation_schema_hash,
)

if TYPE_CHECKING:  # pragma: no cover - import cycle guard
    from afterworlds.ingestion.mechanical.models import AcceptanceBatch
    from afterworlds.ingestion.mechanical.oracle import AcceptedInputs

__all__ = [
    "SCHEMA_LIFTS",
    "BatchSchemaAnchor",
    "lift_path",
    "verify_lift_path",
    "carried_anchors",
    "succession_evidence_violations",
    "accepted_schema_contracts",
    "schema_binding_violations",
    "lift_accepted_inputs",
    "SchemaLift",
    "SchemaLiftError",
    "SCHEMA_6_HASH",
    "SCHEMA_6_VERSION",
    "SCHEMA_7_HASH",
    "SCHEMA_7_VERSION",
    "SCHEMA_8_HASH",
    "SCHEMA_8_VERSION",
    "SCHEMA_9_HASH",
    "SCHEMA_9_VERSION",
    "SCHEMA_10_HASH",
    "SCHEMA_10_VERSION",
    "SCHEMA_11_HASH",
    "SCHEMA_11_VERSION",
    "SCHEMA_12_HASH",
    "SCHEMA_12_VERSION",
    "SCHEMA_13_HASH",
    "SCHEMA_13_VERSION",
    "SCHEMA_14_HASH",
    "SCHEMA_14_VERSION",
    "SCHEMA_15_HASH",
    "SCHEMA_15_VERSION",
    "SCHEMA_16_HASH",
    "SCHEMA_16_VERSION",
    "SCHEMA_17_HASH",
    "SCHEMA_17_VERSION",
    "SCHEMA_18_HASH",
    "SCHEMA_18_VERSION",
    "SCHEMA_19_HASH",
    "SCHEMA_19_VERSION",
    "SCHEMA_20_HASH",
    "SCHEMA_20_VERSION",
    "SCHEMA_21_HASH",
    "SCHEMA_21_VERSION",
    "SCHEMA_22_HASH",
    "SCHEMA_22_VERSION",
    "SCHEMA_23_HASH",
    "SCHEMA_23_VERSION",
    "SCHEMA_24_HASH",
    "SCHEMA_24_VERSION",
    "SCHEMA_25_HASH",
    "SCHEMA_25_VERSION",
    "SCHEMA_26_HASH",
    "SCHEMA_26_VERSION",
    "SCHEMA_27_HASH",
    "SCHEMA_27_VERSION",
    "SCHEMA_28_HASH",
    "SCHEMA_28_VERSION",
    "SCHEMA_29_HASH",
    "SCHEMA_29_VERSION",
    "SCHEMA_30_HASH",
    "SCHEMA_30_VERSION",
    "SCHEMA_31_HASH",
    "SCHEMA_31_VERSION",
    "SCHEMA_32_HASH",
    "SCHEMA_32_VERSION",
    "SCHEMA_33_HASH",
    "SCHEMA_33_VERSION",
    "SCHEMA_34_HASH",
    "SCHEMA_34_VERSION",
    "SCHEMA_35_HASH",
    "SCHEMA_35_VERSION",
    "SCHEMA_36_HASH",
    "SCHEMA_36_VERSION",
    "SCHEMA_37_HASH",
    "SCHEMA_37_VERSION",
    "SCHEMA_38_HASH",
    "SCHEMA_38_VERSION",
    "SCHEMA_39_HASH",
    "SCHEMA_39_VERSION",
    "SCHEMA_40_HASH",
    "SCHEMA_40_VERSION",
    "SCHEMA_41_HASH",
    "SCHEMA_41_VERSION",
    "SCHEMA_42_HASH",
    "SCHEMA_42_VERSION",
    "SCHEMA_43_HASH",
    "SCHEMA_43_VERSION",
    "SchemaLiftRecord",
    "UnknownSchemaLiftError",
    "lift_for",
    "lift_chain_violations",
    "verify_lift",
]

SCHEMA_3_VERSION = "5d-representation-schema-3"
SCHEMA_3_HASH = "43ed330d3b3630d37ed92122fd87cc2c170863bab4465e53c727f1b8c6b86e05"  # noqa: E501  # pragma: allowlist secret
SCHEMA_4_VERSION = "5d-representation-schema-4"
#: Pinned literally. See the module docstring for why this is not derived.
SCHEMA_4_HASH = "241860418b183f67bcc4d914d1fdaa3bbcea1705f28cdd460eb05716d40ce3e9"  # noqa: E501  # pragma: allowlist secret
SCHEMA_5_VERSION = "5d-representation-schema-5"
#: Pinned literally, for the same reason every predecessor is.
SCHEMA_5_HASH = "2803840899363988cc2f67e0d9f310d9baffe394d52ca0919d11388bcd7f4c40"  # noqa: E501  # pragma: allowlist secret
SCHEMA_6_VERSION = "5d-representation-schema-6"
#: Pinned literally, for the same reason every predecessor is.
SCHEMA_6_HASH = "0e4b4378bf1409ed3ffbbec61a279430689ce4a0d3b70b1b3e9d886f66ae20b7"  # noqa: E501  # pragma: allowlist secret
SCHEMA_7_VERSION = "5d-representation-schema-7"
#: Pinned literally, for the same reason every predecessor is.
SCHEMA_7_HASH = "80e853ef9433ba2e7232c384a7192235692463c9954f5ff766be1fafade6f43d"  # noqa: E501  # pragma: allowlist secret
SCHEMA_8_VERSION = "5d-representation-schema-8"
#: Pinned literally, for the same reason every predecessor is.
SCHEMA_8_HASH = "8a125f6c4c9929109879ad98a8f14a4ec1d0c7f5fe56fe4f894dafbdf707afff"  # noqa: E501  # pragma: allowlist secret
SCHEMA_9_VERSION = "5d-representation-schema-9"
#: Pinned literally, for the same reason every predecessor is.
SCHEMA_9_HASH = "f5a5e30817e64f019e31aa7f4692d72611215e4294e7da36242e492bca6b336e"  # noqa: E501  # pragma: allowlist secret
SCHEMA_10_VERSION = "5d-representation-schema-10"
#: Pinned literally, for the same reason every predecessor is.
SCHEMA_10_HASH = "c39e3a35e197a1d1db5c2c2b3445ff0cbf03395c91e3426353a4bce589be4be0"  # noqa: E501  # pragma: allowlist secret
SCHEMA_11_VERSION = "5d-representation-schema-11"
#: Pinned literally, for the same reason every predecessor is.
SCHEMA_11_HASH = "605e8b4cfdaf0cb6d4f0b65fcf0d23f3e45c4734404c9568f41dc4261eefd037"  # noqa: E501  # pragma: allowlist secret
SCHEMA_12_VERSION = "5d-representation-schema-12"
SCHEMA_12_HASH = "a706d9df46d2232293d40fa5bfd7c2d3e0480cd26041461b21c8eeb5027af0e8"  # noqa: E501  # pragma: allowlist secret
SCHEMA_13_VERSION = "5d-representation-schema-13"
#: Pinned literally, for the same reason every predecessor is.
SCHEMA_13_HASH = "39710a37985977105659000ff17af2913b63c98a141dd4db90ee489817cf55bf"  # noqa: E501  # pragma: allowlist secret
SCHEMA_14_VERSION = "5d-representation-schema-14"
#: Pinned literally, for the same reason every predecessor is.
SCHEMA_14_HASH = "14284d53773df10d8672cfea34b2b47771539a3e43d936577259817011b9498e"  # noqa: E501  # pragma: allowlist secret
SCHEMA_15_VERSION = "5d-representation-schema-15"
SCHEMA_15_HASH = "e87e0bacdc476b0bef092a04cbedd933e0b57b128651b08ef0ffbd0c94d186fd"  # noqa: E501  # pragma: allowlist secret
SCHEMA_16_VERSION = "5d-representation-schema-16"
SCHEMA_16_HASH = "7fb9254b11da1d6772ea6ee72ffde9b5e9d39e8885188777874c65e86ad9a941"
SCHEMA_17_VERSION = "5d-representation-schema-17"
SCHEMA_17_HASH = "4881e51fb2fa73e52f7ff951ad7d00b863188c1a22133fb0e2873c7d32d10ada"
SCHEMA_18_VERSION = "5d-representation-schema-18"
SCHEMA_18_HASH = "276c3d0ca0bf4c2f98aa8e7d2db6cd321d7fb55dee6d8c60fdd4a58e51fa8701"  # noqa: E501  # pragma: allowlist secret
SCHEMA_19_VERSION = "5d-representation-schema-19"
SCHEMA_19_HASH = "3734ccf7d6be7f25e0a0d7c0395121c5525afcb87144f5cf9d6895e03c1cd18f"  # noqa: E501  # pragma: allowlist secret
SCHEMA_20_VERSION = "5d-representation-schema-20"
SCHEMA_20_HASH = "759dcc1f9de2cac9254be108ca8a83433ca30854061276a9c349a370e1c6e77a"  # noqa: E501  # pragma: allowlist secret
SCHEMA_21_VERSION = "5d-representation-schema-21"
SCHEMA_21_HASH = "4499b3964aac338e10c7b6d1f67a5eb37570878600e0c5f04bd4464d58f1df55"  # noqa: E501  # pragma: allowlist secret
SCHEMA_22_VERSION = "5d-representation-schema-22"
SCHEMA_22_HASH = "b073cd4f429631826efd628ed164a5ad680050c7e957e74680777922affb414f"  # noqa: E501  # pragma: allowlist secret
SCHEMA_23_VERSION = "5d-representation-schema-23"
SCHEMA_23_HASH = "22c9ba0a9a01ecf8c329158eb1d0a1a31d83935e010a7fe1977e396fb5635461"  # noqa: E501  # pragma: allowlist secret
SCHEMA_24_VERSION = "5d-representation-schema-24"
SCHEMA_24_HASH = "59b5eee2cf35058905ed7f8664eb7430795daeba08e36f199b2fe4bab132f4f5"  # noqa: E501  # pragma: allowlist secret
SCHEMA_25_VERSION = "5d-representation-schema-25"
SCHEMA_25_HASH = "caf9008415394e8aeb559e24a4f54a0da8308f2c44002a3542bccda94c57c99e"  # noqa: E501  # pragma: allowlist secret
SCHEMA_26_VERSION = "5d-representation-schema-26"
SCHEMA_26_HASH = "af15dc5908b8ef2c076f4918112f175c067ccfca0264e3bb4617e1e7a2292948"  # noqa: E501  # pragma: allowlist secret
SCHEMA_27_VERSION = "5d-representation-schema-27"
SCHEMA_27_HASH = "66c262b0cb9b9ddcb1135c48c521279e0b00f3a5b0666ab1b920f5210072bf9c"  # noqa: E501  # pragma: allowlist secret
SCHEMA_28_VERSION = "5d-representation-schema-28"
SCHEMA_28_HASH = "bc74d62bff5d48f6a5ca3cb6e046a8b83461b5a02ac25887c08154a3d89c432d"  # noqa: E501  # pragma: allowlist secret
SCHEMA_29_VERSION = "5d-representation-schema-29"
SCHEMA_29_HASH = "ed6ff27fe85be0593a3bc4746f47f96846b7dbf499615688d35ec1fcf699abcd"  # noqa: E501  # pragma: allowlist secret
SCHEMA_30_VERSION = "5d-representation-schema-30"
SCHEMA_30_HASH = "520db38e578c947e20810fd2cd1d7f0d35aa27d2dd9c7a77c549f6c6291d5f78"  # noqa: E501  # pragma: allowlist secret
SCHEMA_31_VERSION = "5d-representation-schema-31"
SCHEMA_31_HASH = "a7a29f4e1f8e55453fd4cf2cc365adcfb5d027ffe39f6a392754f5443e33234c"  # noqa: E501  # pragma: allowlist secret
SCHEMA_32_VERSION = "5d-representation-schema-32"
SCHEMA_32_HASH = "0019fd65c81f33b98a9519113907d3b7cf6b5175b4d88e8750229101db40ec25"  # noqa: E501  # pragma: allowlist secret
SCHEMA_33_VERSION = "5d-representation-schema-33"
SCHEMA_33_HASH = "e0e41bb70441bcadbe8b634918638bff563a1623809997cd1a81f734bf8a8024"  # noqa: E501  # pragma: allowlist secret
SCHEMA_34_VERSION = "5d-representation-schema-34"
SCHEMA_34_HASH = "296300d2ac47752448b9dbc38f0da10b26300a1c47f162faf208cae14857aa5d"  # noqa: E501  # pragma: allowlist secret
SCHEMA_35_VERSION = "5d-representation-schema-35"
SCHEMA_35_HASH = "be0a9e577e75b53d0c02d6d632650bac5826975c54aaf83e30b3703e678a5787"  # noqa: E501  # pragma: allowlist secret
SCHEMA_36_VERSION = "5d-representation-schema-36"
SCHEMA_36_HASH = "4b00310536cf2a3d965e241577764e63f8b59e00457d4e2ba9375d49b4c57952"  # noqa: E501  # pragma: allowlist secret
SCHEMA_37_VERSION = "5d-representation-schema-37"
SCHEMA_37_HASH = "10d8d40c70a181687ec4c9b00d59e9b75819c6f3234f5fe3b702489810a793ac"  # noqa: E501  # pragma: allowlist secret
SCHEMA_38_VERSION = "5d-representation-schema-38"
SCHEMA_38_HASH = "b919a86fb31928555013ec9f93d635041c6ed35b0e5984fedc35809b9f803f29"  # noqa: E501  # pragma: allowlist secret
SCHEMA_39_VERSION = "5d-representation-schema-39"
SCHEMA_39_HASH = "439ea11180c3d63339a87cb67236e763e1d623749315a20883a1aa5854e70171"  # noqa: E501  # pragma: allowlist secret
SCHEMA_40_VERSION = "5d-representation-schema-40"
SCHEMA_40_HASH = "c983d73c93968b987cd21553eb4e258d147e1f56745619f23f9fee658667fdbd"  # noqa: E501  # pragma: allowlist secret
SCHEMA_41_VERSION = "5d-representation-schema-41"
SCHEMA_41_HASH = "6dd5c8e09ee746ad28869393c2671a42b2c93db4108d6c8a60d579a94448f7b7"  # noqa: E501  # pragma: allowlist secret
SCHEMA_42_VERSION = "5d-representation-schema-42"
SCHEMA_42_HASH = "3bc009ebe28bacb13d452862ca18b984b3e22e308d0a796671fb2cbbc573d177"  # noqa: E501  # pragma: allowlist secret
SCHEMA_43_VERSION = "5d-representation-schema-43"
SCHEMA_43_HASH = "8c448039678479f9790a9a3170cbc611a6dd44ca9c152c18dd0ff7aaa9d8ba77"  # noqa: E501  # pragma: allowlist secret


class SchemaLiftError(ValueError):
    """An authorized lift did not hold when it was checked."""


class UnknownSchemaLiftError(SchemaLiftError):
    """No lift is registered for this exact transition."""

    def __init__(self, source: tuple[str, str], target: tuple[str, str]) -> None:
        super().__init__(
            f"no authorized representation-schema lift from {source[0]!r} "
            f"({source[1]}) to {target[0]!r} ({target[1]}). A schema succession "
            "must be registered for its exact version and hash pair; a later "
            "version is not evidence that it can carry earlier accepted content"
        )
        self.source = source
        self.target = target


@dataclass(frozen=True)
class SchemaLift:
    """One authorized succession, keyed by the exact source pair.

    ``rationale`` is retained so the registry states *why* a transition was
    authorized, not merely that it was. It is evidence and never participates in
    any identity.
    """

    lift_id: str
    from_version: str
    from_hash: str
    to_version: str
    to_hash: str
    rationale: str


@dataclass(frozen=True)
class SchemaLiftRecord:
    """Evidence that an accepted artifact crossed a schema succession.

    Lives on the evidence half of ``AcceptedInputs``, beside the acceptance
    batches, and never on ``AcceptedOracle``: which schema an artifact was
    carried across is review and migration process, and process is not
    identity-bearing (#137 acceptance criterion 11).
    """

    lift_id: str
    from_version: str
    from_hash: str
    to_version: str
    to_hash: str
    #: The collections proved byte-identical across the succession — every one
    #: of them, or :func:`verify_lift` raised instead of returning, because a
    #: partial proof is not a lift.
    #:
    #: Retained as *names*, and deliberately not as element counts. A count is a
    #: claim about content that no longer exists in isolation: the artifact holds
    #: the inherited elements merged with everything accepted after the crossing,
    #: one committed file supersedes its predecessor, and no record here anchors
    #: the crossing to a point in the batch sequence. A loader can therefore
    #: neither re-derive the historical extent nor bound it to anything better
    #: than "no larger than the collection it is now" — so a fabricated number
    #: would validate exactly as well as a true one. Evidence a reader cannot
    #: check is not evidence, and stating it as though it were made this audit
    #: surface say more than the build could support (#137 round 3).
    verified_collections: tuple[str, ...]


#: Every authorized succession. Explicit rows, never a rule over version order.
SCHEMA_LIFTS: dict[tuple[str, str], SchemaLift] = {
    (SCHEMA_3_VERSION, SCHEMA_3_HASH): SchemaLift(
        lift_id="5d-lift-schema-3-to-4",
        from_version=SCHEMA_3_VERSION,
        from_hash=SCHEMA_3_HASH,
        to_version=SCHEMA_4_VERSION,
        to_hash=SCHEMA_4_HASH,
        rationale=(
            "Schema 4 is strictly additive to schema 3's type surface, and every "
            "field it adds is omitted from the canonical payload when it carries "
            "no meaning. A schema-3 element therefore has the same canonical form "
            "under both, which verify_lift proves element by element rather than "
            "asserting."
        ),
    ),
    (SCHEMA_4_VERSION, SCHEMA_4_HASH): SchemaLift(
        lift_id="5d-lift-schema-4-to-5",
        from_version=SCHEMA_4_VERSION,
        from_hash=SCHEMA_4_HASH,
        to_version=SCHEMA_5_VERSION,
        to_hash=SCHEMA_5_HASH,
        rationale=(
            "Schema 5 adds a required roll-context axis to the DC-source family, "
            "an interval to a damage amount, a consumption band to one "
            "applicability kind, and one closed distance vocabulary. The two "
            "optional additions are omitted from the canonical payload when they "
            "carry no meaning, and the required axis exists on no schema-4 fact "
            "because no accepted authority holds an ability check at all — so "
            "every inherited element has the same canonical form under both, "
            "which verify_lift proves element by element rather than asserting. "
            "A schema-4 consumption threshold is the one shape this succession "
            "cannot carry, because schema 5 redefines what that kind ranges "
            "over; it fails closed rather than being reshaped, and no accepted "
            "authority contains one."
        ),
    ),
    (SCHEMA_5_VERSION, SCHEMA_5_HASH): SchemaLift(
        lift_id="5d-lift-schema-5-to-6",
        from_version=SCHEMA_5_VERSION,
        from_hash=SCHEMA_5_HASH,
        to_version=SCHEMA_6_VERSION,
        to_hash=SCHEMA_6_HASH,
        rationale=(
            "Schema 6 adds twelve fact families for batch actions-1, three "
            "members to vocabularies earlier schemas already had, fourteen new "
            "closed vocabularies, five omit-when-empty fields on structures "
            "earlier schemas already had, and one omit-when-empty key on a "
            "prose binding. It adds no required field: the one field it "
            "changed on an existing family made AbilityCheckFact.ability "
            "*optional*, which is the opposite movement and leaves that key "
            "emitted unconditionally, so every accepted ability check keeps its "
            "exact payload. Every other addition is omitted from the canonical "
            "payload when it carries no meaning, and every inherited element "
            "therefore has the same canonical form under both contracts — which "
            "verify_lift proves element by element rather than asserting. An "
            "option-scoped prose binding is the one shape this succession "
            "cannot carry backwards; it fails closed in the projection rather "
            "than being flattened to its component, because flattening would "
            "widen governing prose to arms the source does not govern."
        ),
    ),
    (SCHEMA_6_VERSION, SCHEMA_6_HASH): SchemaLift(
        lift_id="5d-lift-schema-6-to-7",
        from_version=SCHEMA_6_VERSION,
        from_hash=SCHEMA_6_HASH,
        to_version=SCHEMA_7_VERSION,
        to_hash=SCHEMA_7_HASH,
        rationale=(
            "Schema 7 closes the actions-1 schema stop S-1 and nothing else: one "
            "applicability kind, spell_casting_time, over one closed value "
            "object, CastingTimeThreshold, with the two intrinsic rules that "
            "make a threshold name a real printed casting time. It adds no fact "
            "family, no ownership form, no nullable field, and no required "
            "field. The one key it adds is omitted from the canonical payload "
            "when it carries no meaning, so every accepted applicability, fact "
            "key and provenance coordinate has the same canonical form under "
            "both contracts — which verify_lift proves element by element "
            "rather than asserting. A schema-6 applicability is the only shape "
            "this succession carries, and it carries every one of them."
        ),
    ),
    (SCHEMA_7_VERSION, SCHEMA_7_HASH): SchemaLift(
        lift_id="5d-lift-schema-7-to-8",
        from_version=SCHEMA_7_VERSION,
        from_hash=SCHEMA_7_HASH,
        to_version=SCHEMA_8_VERSION,
        to_hash=SCHEMA_8_HASH,
        rationale=(
            "Schema 8 closes the attitudes-1 schema stop S-2 and nothing else: "
            "one fact family, default_attitude, over one closed vocabulary, "
            "Attitude, so an attitude the source names as the default absent "
            "other specification can be stated rather than left UNRESOLVED. It "
            "adds no field to an accepted family, no ownership form, no "
            "nullable field and no required field, and it changes no accepted "
            "vocabulary — Attitude is introduced whole at its printed closure. "
            "Every accepted fact payload, fact key, component key and "
            "provenance coordinate therefore has the same canonical form under "
            "both contracts, which verify_lift proves element by element "
            "rather than asserting. A schema-7 artifact is the only shape this "
            "succession carries, and it carries every one of them."
        ),
    ),
    (SCHEMA_8_VERSION, SCHEMA_8_HASH): SchemaLift(
        lift_id="5d-lift-schema-8-to-9",
        from_version=SCHEMA_8_VERSION,
        from_hash=SCHEMA_8_HASH,
        to_version=SCHEMA_9_VERSION,
        to_hash=SCHEMA_9_HASH,
        rationale=(
            "Schema 9 closes the areas-of-effect-1 schema stop and nothing "
            "else: seven fact families over eleven closed vocabularies, one "
            "per distinct rule the Area of Effect class prints, so a point of "
            "origin, a shape's extent and placement, the parameters a creating "
            "effect must supply, whether the origin is included, a Cone's "
            "width relation, an Emanation's movement and its two exceptions, "
            "the all-lines-blocked exclusion with its Total Cover threshold, "
            "and the unseen-origin relocation can be stated rather than left "
            "UNRESOLVED. It reuses CoverDegree exactly as schema 6 declared "
            "it and adds no member to it or to any other accepted vocabulary; "
            "it adds no field to an accepted family, no ownership form, no "
            "nullable field and no required field on any family an earlier "
            "schema already had. Every accepted fact payload, fact key, "
            "component key and provenance coordinate therefore has the same "
            "canonical form under both contracts, which verify_lift proves "
            "element by element rather than asserting. A schema-8 artifact is "
            "the only shape this succession carries, and it carries every one "
            "of them."
        ),
    ),
    (SCHEMA_9_VERSION, SCHEMA_9_HASH): SchemaLift(
        lift_id="5d-lift-schema-9-to-10",
        from_version=SCHEMA_9_VERSION,
        from_hash=SCHEMA_9_HASH,
        to_version=SCHEMA_10_VERSION,
        to_hash=SCHEMA_10_HASH,
        rationale=(
            "Schema 10 closes the cover-1 schema stops and nothing else: five "
            "fact families over eight closed vocabularies, one per distinct "
            "rule the Cover class prints across its glossary and combat "
            "printings, so the defensive bonus a degree adds to AC and "
            "Dexterity saving throws, Total Cover's prohibition on direct "
            "targeting, what offers each degree and how much of the target it "
            "covers, the opposite-side origin an attack or other effect must "
            "have for cover to help, and the most-protective selection with "
            "its no-adding restatement can be stated rather than left "
            "UNRESOLVED. Schema 9 could already consume a degree of cover "
            "through Applicability.cover and "
            "BlockedLineExclusionFact.blocking_cover; neither defines what a "
            "degree is or what it gives, which is the gap this closes. "
            "Unlike every succession since schema 6 it does add one member to "
            "an accepted vocabulary: CoverDegree gains half, which schema 6 "
            "named as arriving with the batch that reads the page printing "
            "it. That widening reaches no accepted element. A vocabulary "
            "member's canonical payload is its own value, never its position "
            "in a declaration, so every accepted fact carrying three_quarters "
            "or total renders byte-identically under both contracts; schema "
            "5-to-6 is the precedent, having added three members to "
            "vocabularies earlier schemas already had across the same "
            "registry. Schema 6's own registry row is frozen to the pair it "
            "admitted rather than derived from the live enum, so half is "
            "registered against schema 10 and a schema-6 or schema-9 artifact "
            "stating it is refused. Beyond that member, schema 10 adds no "
            "field to an accepted family, no ownership form, no nullable "
            "field, no required field and no intrinsic invariant on any "
            "family an earlier schema already had. Every accepted fact "
            "payload, fact key, component key and provenance coordinate "
            "therefore has the same canonical form under both contracts, "
            "which verify_lift proves element by element rather than "
            "asserting. A schema-9 artifact is the only shape this succession "
            "carries, and it carries every one of them."
        ),
    ),
    (SCHEMA_10_VERSION, SCHEMA_10_HASH): SchemaLift(
        lift_id="5d-lift-schema-10-to-11",
        from_version=SCHEMA_10_VERSION,
        from_hash=SCHEMA_10_HASH,
        to_version=SCHEMA_11_VERSION,
        to_hash=SCHEMA_11_HASH,
        rationale=(
            "Schema 11 closes the speed-1 schema stops and nothing else: "
            "seven fact families over eleven closed vocabularies, one per "
            "distinct rule the Rules Glossary Speed entry and Playing the "
            "Game > Combat > Movement and Position print between them, so "
            "what a Speed is, how a movement allowance is drawn down and "
            "where the drawing-down stops, the choice of which speed to use "
            "and the switch during a move, what a switch costs and the "
            "nonpositive result that forbids the new speed outright, the "
            "equal-amount same-duration propagation of a Speed change to "
            "every special speed, the four special speeds named inside an "
            "open list, and how a mode of movement may compose a move can be "
            "stated rather than left UNRESOLVED. Schema 3 could already "
            "change a Speed through SpeedModificationFact and state a "
            "creature's own through CreatureSpeedFact, and schema 6 added "
            "MovementAllowanceFact, which measures a granted budget by one; "
            "none of them defines what a Speed is, when it is available or "
            "how it is spent, which is the gap this closes. "
            "It touches an accepted family in exactly one way. "
            "MovementAllowanceFact gains window, which is omitted when unset "
            "and is registered in _POST_SCHEMA_3_FIELDS rather than as a "
            "nullable or required field: the two accepted Dash allowances and "
            "Ready's carry no window, so their canonical payloads have no "
            "such key under either contract and their fact keys, component "
            "keys and provenance coordinates do not move. Schema 4's "
            "RollSpec.skill and schema 5's DamageFact.per are the precedent, "
            "each having added an omit-when-empty field to a structure an "
            "earlier schema already had. The base allowance the speed-1 sites "
            "state is this family rather than a new one: Ready's 'move up to "
            "your Speed' is already a ceiling, so 'a distance equal to your "
            "Speed or less' and 'Or you can decide not to move' state the "
            "same ceiling and claim the same fact, and what the base "
            "allowance adds is the turn window. "
            "Like schema 10 it adds one member to a vocabulary an earlier "
            "schema already had: MovementMode gains jump, the fourth mode of "
            "the list Movement and Position prints, arriving with the batch "
            "that reads that sentence. That widening reaches no accepted "
            "element. A vocabulary member's canonical payload is its own "
            "value, never its position in a declaration, so every accepted "
            "fact carrying walk, burrow, climb, crawl, fly or swim renders "
            "byte-identically under both contracts; schema 9-to-10 is the "
            "precedent. MovementMode is a schema-3 vocabulary with no "
            "registry row of its own, so jump is registered against schema 11 "
            "alone and a schema-3-through-10 artifact stating it is refused "
            "on the member. Beyond that member and that omitted field, schema "
            "11 adds no field, no ownership form, no nullable field and no "
            "required field to a family an earlier schema already had. It "
            "does add two intrinsic invariants, "
            "movement_depletion.until.at-least-one and "
            "movement_depletion.until.no-repeats; both constrain "
            "movement_depletion, a family this schema mints, so neither "
            "reaches an accepted element and no accepted payload becomes "
            "invalid under a rule that did not exist when it was reviewed. "
            "Every accepted fact "
            "payload, fact key, component key and provenance coordinate "
            "therefore has the same canonical form under both contracts, "
            "which verify_lift proves element by element rather than "
            "asserting. A schema-10 artifact is the only shape this "
            "succession carries, and it carries every one of them."
        ),
    ),
    (SCHEMA_11_VERSION, SCHEMA_11_HASH): SchemaLift(
        lift_id="5d-lift-schema-11-to-12",
        from_version=SCHEMA_11_VERSION,
        from_hash=SCHEMA_11_HASH,
        to_version=SCHEMA_12_VERSION,
        to_hash=SCHEMA_12_HASH,
        rationale=(
            "Schema 12 carries the Owner Decision of 2026-09-16 (ADR-005d, "
            "#137 contract 2) into the serialized grammar, and nothing else. "
            "It mints no fact family, no vocabulary, no vocabulary member, no "
            "ownership form, no required field and no intrinsic invariant on "
            "any family an earlier schema already had. "
            "Its whole surface is one distinction the amendment requires and "
            "schema 11 had no shape for: prose retained because judgement is "
            "required, and prose retained because no identified code-owned "
            "use in play, explanation or correction needs a separate "
            "structured field. Schema 11 could state only the first, so "
            "recording the second meant labelling reducible meaning with an "
            "irreducibility code — the relabelling the amendment forbids in "
            "those words. "
            "The distinction is stated in two halves, and both are needed. "
            "ComponentDraft and ProseBindingDraft gain "
            "prose_retention_reason_code, and "
            "ProseBindingDraft.irreducibility_reason_code becomes nullable so "
            "a retained-for-reducibility binding states no irreducibility "
            "reason rather than a false one. The nullable half is registered "
            "in _OPTIONAL_SINCE, which refuses that null under schemas 1 "
            "through 11 — where a binding stating no irreducibility reason is "
            "a binding missing a mandatory one, not a binding retained for a "
            "different reason. "
            "prose_retention_reason_code is the first COMPONENT key any "
            "schema has added since 4's recurs, and every row from schema 5 "
            "to schema 11 in _MERGED_COMPONENT_FIELDS says in terms that it "
            "adds none. That is the one movement here that could reach "
            "accepted authority, and it does not, for a stated reason rather "
            "than by assumption: the key is omitted when unset, exactly as "
            "recurs is, and no component or prose binding among the seven "
            "accepted batches states a retention reason. Every accepted "
            "component payload, prose-binding payload, fact key, component "
            "key and provenance coordinate therefore has the same canonical "
            "form under both contracts, which verify_lift proves element by "
            "element rather than asserting. "
            "A component or binding that does state a retention reason under "
            "an earlier declaration is refused by _POST_SCHEMA_3_FIELDS and "
            "by the projection payload, never flattened, so the omission "
            "cannot become a way to forge an identity an earlier reviewer "
            "signed. "
            "The policy half of the same decision is versioned separately and "
            "deliberately: 5d-semantic-policy-2 mints the retention catalog "
            "this key's values are drawn from, and a schema-12 artifact "
            "declaring 5d-semantic-policy-1 may carry no retention reason at "
            "all. A schema-11 artifact is the only shape this succession "
            "carries, and it carries every one of them."
        ),
    ),
    (SCHEMA_12_VERSION, SCHEMA_12_HASH): SchemaLift(
        lift_id="5d-lift-schema-12-to-13",
        from_version=SCHEMA_12_VERSION,
        from_hash=SCHEMA_12_HASH,
        to_version=SCHEMA_13_VERSION,
        to_hash=SCHEMA_13_HASH,
        rationale=(
            "Schema 13 admits one fact family, proficiency_bonus_band, for "
            "batch proficiency-1, and nothing else. It mints no vocabulary, "
            "no vocabulary member, no ownership form, no component key, no "
            "field on any family an earlier schema already had, and no "
            "required or nullable field on one. Its whole surface is the new "
            "family's row in _SCHEMA_13_FAMILIES and the introduction that "
            "row renders. "
            "The family exists because the Proficiency Bonus table prints "
            "BANDS and no accepted family can hold one. The table's eight "
            "rows are indexed by a single printed column, 'Level or CR', and "
            "the three families that come closest each state something else. "
            "ProgressionEntryFact is indexed by one integer level and names "
            "what is granted with a semantic key its own contract says is "
            "never a place to smuggle a second dimension; expanding 5-8 into "
            "four of those would state four levels the table never prints and "
            "would drop the Challenge Rating reading entirely. "
            "SpellSlotProgressionFact is two exact levels, not a range. "
            "ScalingFact states an increment at a threshold, while each "
            "printed row is the total bonus for its band, so a faithful "
            "reuse would have to author increments the source does not print "
            "and an unbounded final band would grant +9 above CR 30. "
            "minimum is nullable and carries no default because the first row "
            "is printed 'Up to 4' and states no lower bound; writing 1 there "
            "would author a bound the source does not print and would exclude "
            "CR 0, 1/8, 1/4 and 1/2 from the only band that covers them. "
            "Nothing accepted moves. No component of the seven accepted "
            "batches states a fact of this family -- it did not exist when "
            "they were reviewed -- so every accepted fact key, component key, "
            "prose-binding payload and provenance coordinate has the same "
            "canonical form under both contracts, which verify_lift proves "
            "element by element rather than asserting. A schema-12 "
            "declaration carrying a proficiency_bonus_band fact is refused by "
            "the introduction manifest, never flattened, so the addition "
            "cannot become a way to forge an identity an earlier reviewer "
            "signed. "
            "The policy contract does not move with it: 5d-semantic-policy-2 "
            "is what proficiency-1 declares, and it is the same policy "
            "schema 12 arrived with."
        ),
    ),
    (SCHEMA_13_VERSION, SCHEMA_13_HASH): SchemaLift(
        lift_id="5d-lift-schema-13-to-14",
        from_version=SCHEMA_13_VERSION,
        from_hash=SCHEMA_13_HASH,
        to_version=SCHEMA_14_VERSION,
        to_hash=SCHEMA_14_HASH,
        rationale=(
            "Schema 14 admits the typed rule inputs the Owner Decision of "
            "2026-09-18 resolved for the Proficiency section, and nothing "
            "else. Two fact families -- proficiency_application and "
            "proficiency_bonus_operation_limit -- two whole vocabularies, "
            "ProficiencyKind and ProficiencyBonusOperation, and one "
            "omit-when-empty field on a family schema 3 already had, "
            "AdvantageFact.requires_proficiencies. No ownership form, no "
            "component key, no required field and no newly nullable field on "
            "any family an earlier schema had. "
            "The application family exists because the section states four "
            "times, once per proficiency kind, which roll the bonus is added "
            "to, and no accepted family pairs a proficiency with a roll. "
            "Reading the umbrella sentence instead -- applied to a D20 Test "
            "when the creature has proficiency in a skill, in a saving throw, "
            "or with an item -- states a stronger rule than the source does, "
            "because it admits a weapon proficiency on a saving throw. "
            "The operation-limit family exists because the section prints "
            "three arithmetic limits and one ordering -- added no more than "
            "once, multiplied only once, divided only once, and multiplied or "
            "divided before being added -- and no accepted family can state "
            "how many times an operation may touch a number or which "
            "operation precedes which. ScalingFact states an increment at a "
            "threshold and QuantityMultiplierFact states a factor; neither "
            "governs arity or order. "
            "requires_proficiencies exists because the source states one "
            "conjunction: proficiency with the tool AND proficiency in the "
            "skill also used with that check. Applicability is deliberately "
            "not a predicate language -- ANY_OF is a flat disjunction, with "
            "no operator, no nesting and no way to combine two terms into a "
            "third -- so an ALL_OF beside it would open exactly the language "
            "that contract refuses. A closed tuple of kinds local to one "
            "family makes the conjunction explicit without it. The advantage "
            "stays conditional: the field is what states the condition, so "
            "the fact can never read as unconditional. "
            "Nothing accepted moves. No component of the seven accepted "
            "batches states a fact of either new family, and the one accepted "
            "family that gained a field gained an omit-when-empty one, so "
            "every accepted advantage payload -- and its fact key and "
            "provenance coordinate -- is byte-identical under both contracts, "
            "which verify_lift proves element by element rather than "
            "asserting. A schema-13 declaration carrying either new family, "
            "or a non-empty requires_proficiencies, is refused by the "
            "introduction manifest and the omission registry, never "
            "flattened. "
            "The policy contract does not move with it: 5d-semantic-policy-2 "
            "is what proficiency-1 declares, and it is the same policy "
            "schema 12 arrived with."
        ),
    ),
    (SCHEMA_14_VERSION, SCHEMA_14_HASH): SchemaLift(
        lift_id="5d-lift-schema-14-to-15",
        from_version=SCHEMA_14_VERSION,
        from_hash=SCHEMA_14_HASH,
        to_version=SCHEMA_15_VERSION,
        to_hash=SCHEMA_15_HASH,
        rationale=(
            "Schema 15 admits the two remaining uses the Proficiency "
            "section's opening paragraph states, and nothing else. One fact "
            "family -- proficiency_bonus_use -- and the one whole vocabulary "
            "minted with it, ProficiencyBonusUse, whose two members are the "
            "two uses that sentence prints: spell_attack and spell_save_dc. "
            "No field on any family an earlier schema had, no ownership "
            "form, no component key, no required field and no newly nullable "
            "field. "
            "The family exists because schema 14 typed where proficiency "
            "applies as a proficiency kind paired with a roll, and this "
            "sentence -- the bonus is also used for spell attacks and for "
            "calculating the DC of saving throws for spells -- states two "
            "uses that name no proficiency kind at all. Neither fits that "
            "pairing: there is no spellcasting proficiency in the source's "
            "four kinds, and a spell save DC is not a roll. Adding a fifth "
            "ProficiencyKind member, or a spell-attack RollContext, would "
            "author a rule the section does not print in order to reuse a "
            "shape. "
            "The family states the use and stops there. No formula, no "
            "ability, no target DC, no character proficiency and no "
            "consumer: the sentence states that the bonus is used for these "
            "two things, and what else goes into either is stated elsewhere "
            "and not read here. "
            "Nothing accepted moves. No component of the seven accepted "
            "batches states a fact of this family, and no accepted family "
            "gained a field, so every accepted payload -- and its fact key "
            "and provenance coordinate -- is byte-identical under both "
            "contracts, which verify_lift proves element by element rather "
            "than asserting. A schema-14 declaration carrying the new family "
            "or either new vocabulary member is refused by the introduction "
            "manifest, never flattened. "
            "The policy contract does not move with it: 5d-semantic-policy-2 "
            "is what proficiency-1 declares, and it is the same policy "
            "schema 12 arrived with."
        ),
    ),
    (SCHEMA_15_VERSION, SCHEMA_15_HASH): SchemaLift(
        lift_id="5d-lift-schema-15-to-16",
        from_version=SCHEMA_15_VERSION,
        from_hash=SCHEMA_15_HASH,
        to_version=SCHEMA_16_VERSION,
        to_hash=SCHEMA_16_HASH,
        rationale=(
            "Schema 16 admits one relationship kind, catalogue_member, and "
            "nothing else: no fact family, no field on any family, no "
            "ownership form, no component key, no required field and no "
            "newly nullable field. "
            "The kind exists because three source pointers -- to the "
            "backgrounds and species detailed in Character Origins, and to "
            "the feats detailed in Feats -- name a section whose own record "
            "holds only its introduction, while the source means the entries "
            "the section prints (Owner Decision 2026-09-23). An edge of this "
            "kind states that naming the section names that entry, so a "
            "consumer selecting the section reaches it; it grants nothing, "
            "and each entry's own eligibility and prerequisites still govern. "
            "scoped_within was not given this meaning: it already states "
            "containment, no consumer expands it, and reinterpreting it would "
            "change what every existing containment edge says. "
            "Nothing accepted moves. No accepted batch states a relationship "
            "of any kind, so every accepted payload -- and its fact key and "
            "provenance coordinate -- is byte-identical under both "
            "contracts, which verify_lift proves element by element rather "
            "than asserting. A schema-15 declaration carrying the new kind "
            "is refused by the introduction manifest, never flattened. "
            "The policy contract does not move with it."
        ),
    ),
    (SCHEMA_16_VERSION, SCHEMA_16_HASH): SchemaLift(
        lift_id="5d-lift-schema-16-to-17",
        from_version=SCHEMA_16_VERSION,
        from_hash=SCHEMA_16_HASH,
        to_version=SCHEMA_17_VERSION,
        to_hash=SCHEMA_17_HASH,
        rationale=(
            "Schema 17 admits five optional reference keys and one "
            "vocabulary, ReferenceSituation, and nothing else: no fact "
            "family, no field on any family, no relationship kind, no "
            "ownership form, no component key and no required field. "
            "The keys exist because some source pointers name a destination "
            "that differs by class, class level or the reader's situation -- "
            "a Fighting Style Feature granted by three classes, Spellcasting "
            "by seven, hit points at first level versus later levels (Owner "
            "Decisions 2026-10-01). One citation may now carry several "
            "labelled alternatives, each naming a record and optionally one "
            "of its components, a situation, a class and a minimum class "
            "level. Alternatives are a choice, never a conjunction, and an "
            "unknown choice keeps every alternative rather than guessing. "
            "The contract's schema payload also names the reference fields "
            "from this version on; earlier hashes did not, and are not "
            "re-derived. "
            "Nothing accepted moves. Every new key is omitted when empty and "
            "no accepted reference states one, so every accepted payload -- "
            "and its provenance coordinate -- is byte-identical under both "
            "contracts, which verify_lift proves element by element rather "
            "than asserting. A schema-16 declaration carrying any new key or "
            "vocabulary member is refused, never flattened. "
            "The policy contract does not move with it."
        ),
    ),
    (SCHEMA_17_VERSION, SCHEMA_17_HASH): SchemaLift(
        lift_id="5d-lift-schema-17-to-18",
        from_version=SCHEMA_17_VERSION,
        from_hash=SCHEMA_17_HASH,
        to_version=SCHEMA_18_VERSION,
        to_hash=SCHEMA_18_HASH,
        rationale=(
            "Schema 18 admits two fact families -- weapon_category and "
            "weapon_mastery -- and the two whole vocabularies minted with "
            "them, WeaponCategory (simple, martial) and WeaponMastery (the "
            "eight mastery properties the Mastery Properties section "
            "defines), and nothing else: no field on any family an earlier "
            "schema had, no ownership form, no component key, no required "
            "field and no newly nullable field. "
            "The families exist because the approved CRD Issue 2b G1 "
            "correction requires faithful structured category and mastery "
            "authority for every SRD weapon, and the Weapons table states "
            "both as printed columns and group rows that schema 17 could "
            "carry only as prose and citations. Each states what one row "
            "prints and stops there: no proficiency, attack, damage or "
            "mastery effect is computed, and Melee or Ranged, a separate "
            "printed classification, is not a category. "
            "Nothing accepted moves. No accepted component states a fact of "
            "either family and no accepted family gained a field, so every "
            "accepted payload -- and its fact key and provenance coordinate "
            "-- is byte-identical under both contracts, which verify_lift "
            "proves element by element rather than asserting. A schema-17 "
            "declaration carrying either family or vocabulary member is "
            "refused by the introduction manifest, never flattened. "
            "The policy contract does not move with it."
        ),
    ),
    (SCHEMA_18_VERSION, SCHEMA_18_HASH): SchemaLift(
        lift_id="5d-lift-schema-18-to-19",
        from_version=SCHEMA_18_VERSION,
        from_hash=SCHEMA_18_HASH,
        to_version=SCHEMA_19_VERSION,
        to_hash=SCHEMA_19_HASH,
        rationale=(
            "Schema 19 admits the CRD Issue 15c bounded-d20 source contract the "
            "independent raw review cleared (candidate C5): creature attack, "
            "save-effect, Multiattack, usage, contributor and clause-piece "
            "families; rule, weapon, tool and stat-block notation families; "
            "the contributing-grant families; the closed vocabularies minted "
            "with them; and four omit-when-empty WeaponPropertyFact fields "
            "(ammunition, its normal and long range, and the two-handed "
            "exception). Each family states what the source prints and stops "
            "there: applicability, execution and certification are capability, "
            "never this union. "
            "Nothing accepted moves. No accepted component states a fact of "
            "any new family, no accepted field changes meaning, and the four "
            "new fields are omitted when unset, so every accepted payload -- "
            "and its fact key and provenance coordinate -- is byte-identical "
            "under both contracts, which verify_lift proves element by element "
            "rather than asserting. A schema-18 declaration carrying any new "
            "family, vocabulary member or field is refused by the introduction "
            "manifest and the field registry, never flattened. "
            "The policy contract does not move with it."
        ),
    ),
    (SCHEMA_19_VERSION, SCHEMA_19_HASH): SchemaLift(
        lift_id="5d-lift-schema-19-to-20",
        from_version=SCHEMA_19_VERSION,
        from_hash=SCHEMA_19_HASH,
        to_version=SCHEMA_20_VERSION,
        to_hash=SCHEMA_20_HASH,
        rationale=(
            "Schema 20 admits one family, ammunition_supply (CRD Issue 15c "
            "C7): what one Ammunition table row supplies, by the existing "
            "schema-19 AmmunitionKind and, where a row narrows a kind several "
            "weapon rows share, the weapons it names. It mints no vocabulary "
            "and adds no field to any accepted family. "
            "Nothing accepted moves. No accepted component states a fact of "
            "the new family, so every accepted payload -- and its fact key "
            "and provenance coordinate -- is byte-identical under both "
            "contracts, which verify_lift proves element by element rather "
            "than asserting. A schema-19 declaration carrying the new family "
            "is refused by the introduction manifest, never flattened. "
            "The policy contract does not move with it."
        ),
    ),
    (SCHEMA_20_VERSION, SCHEMA_20_HASH): SchemaLift(
        lift_id="5d-lift-schema-20-to-21",
        from_version=SCHEMA_20_VERSION,
        from_hash=SCHEMA_20_HASH,
        to_version=SCHEMA_21_VERSION,
        to_hash=SCHEMA_21_HASH,
        rationale=(
            "Schema 21 admits two families, creature_type and "
            "summoned_creature_type (CRD Issue 15c C8): a creature or "
            "species' printed creature type, and a source's type choice for "
            "the named forms it brings, with the one vocabulary minted with "
            "them, the fourteen creature types. It adds no field to any "
            "accepted family and no component key. "
            "Nothing accepted moves. No accepted component states a fact of "
            "either new family, so every accepted payload -- and its fact key "
            "and provenance coordinate -- is byte-identical under both "
            "contracts, which verify_lift proves element by element rather "
            "than asserting. A schema-20 declaration carrying a new family or "
            "type member is refused by the introduction manifest, never "
            "flattened. The policy contract does not move with it."
        ),
    ),
    (SCHEMA_21_VERSION, SCHEMA_21_HASH): SchemaLift(
        lift_id="5d-lift-schema-21-to-22",
        from_version=SCHEMA_21_VERSION,
        from_hash=SCHEMA_21_HASH,
        to_version=SCHEMA_22_VERSION,
        to_hash=SCHEMA_22_HASH,
        rationale=(
            "Schema 22 admits one family, creature_skills (CRD Issue 15b C9): "
            "a creature profile's complete printed Skills entry, as printed "
            "totals never decomposed, with the one value shape it holds, a "
            "skill and its bonus. It adds no field to any accepted family, no "
            "component key and no vocabulary member. "
            "Nothing accepted moves. No accepted component states a fact of "
            "the new family, so every accepted payload -- and its fact key "
            "and provenance coordinate -- is byte-identical under both "
            "contracts, which verify_lift proves element by element rather "
            "than asserting. A schema-21 declaration carrying the new family "
            "is refused by the introduction manifest, never flattened. The "
            "policy contract does not move with it."
        ),
    ),
    (SCHEMA_22_VERSION, SCHEMA_22_HASH): SchemaLift(
        lift_id="5d-lift-schema-22-to-23",
        from_version=SCHEMA_22_VERSION,
        from_hash=SCHEMA_22_HASH,
        to_version=SCHEMA_23_VERSION,
        to_hash=SCHEMA_23_HASH,
        rationale=(
            "Schema 23 adds five fields to the accepted creature_speed family "
            "(#211 M2b3c, raw candidate C10): hover, on a Fly Speed printed "
            "'(hover)', and at most one condition on when a speed applies -- a "
            "named form, a summoned variant, a least spell level or the "
            "GameMaster's choice. It adds no family, value shape, component key "
            "or vocabulary member. "
            "Nothing accepted moves. Each new field is omitted when unset and no "
            "accepted fact states a creature speed, so every accepted payload -- "
            "and its fact key and provenance coordinate -- is byte-identical "
            "under both contracts, which verify_lift proves element by element "
            "rather than asserting. A schema-22 declaration carrying any of the "
            "new fields is refused by the field registry, never flattened. The "
            "policy contract does not move with it."
        ),
    ),
    (SCHEMA_23_VERSION, SCHEMA_23_HASH): SchemaLift(
        lift_id="5d-lift-schema-23-to-24",
        from_version=SCHEMA_23_VERSION,
        from_hash=SCHEMA_23_HASH,
        to_version=SCHEMA_24_VERSION,
        to_hash=SCHEMA_24_HASH,
        rationale=(
            "Schema 24 admits two families (CRD Issue 15d C11): "
            "creature_initiative, a creature profile's printed Initiative "
            "modifier and score, never decomposed, both absent when the stat "
            "block prints none; and created_creature_turn, the turn placement "
            "a creating effect prints for the creatures it brings into play "
            "(Owner Decision 2026-12-05, D1 A and D2 a), with the one "
            "vocabulary minted with it: after the creator, on the creator's "
            "turn, sharing the creator's count, inheriting the original "
            "creature's count, or its own roll. It adds no "
            "field to any accepted family, no value shape on an accepted family "
            "and no component key. "
            "Nothing accepted moves. No accepted component states a fact of "
            "either new family, so every accepted payload -- and its fact key "
            "and provenance coordinate -- is byte-identical under both "
            "contracts, which verify_lift proves element by element rather "
            "than asserting. A schema-23 declaration carrying either new family "
            "or vocabulary member is refused by the introduction manifest, "
            "never flattened. The policy contract does not move with it."
        ),
    ),
    (SCHEMA_24_VERSION, SCHEMA_24_HASH): SchemaLift(
        lift_id="5d-lift-schema-24-to-25",
        from_version=SCHEMA_24_VERSION,
        from_hash=SCHEMA_24_HASH,
        to_version=SCHEMA_25_VERSION,
        to_hash=SCHEMA_25_HASH,
        rationale=(
            "Schema 25 admits five families for a character's Hit Point "
            "maximum (CRD Issue 15d C13): hit_point_die, a class's Hit Point "
            "Die; class_hit_points, one class's row of the Level 1 or the "
            "Fixed Hit Points by Class table; level_hit_point_gain, what a "
            "gained level adds, whose minimum applies after the modifier to "
            "the rolled and the fixed value alike (Owner Decision "
            "2026-12-07); hit_point_maximum_increase, a stated increase held "
            "through its source or per ability-modifier point; and "
            "multiclass_hit_points, the character level at which a class's "
            "level 1 amount is gained; with the three vocabularies minted "
            "with them. It adds no field to any accepted family, no value "
            "shape on an accepted family and no component key. "
            "Nothing accepted moves. No accepted component states a fact of "
            "any new family, so every accepted payload -- and its fact key "
            "and provenance coordinate -- is byte-identical under both "
            "contracts, which verify_lift proves element by element rather "
            "than asserting. A schema-24 declaration carrying any new family "
            "or vocabulary member is refused by the introduction manifest, "
            "never flattened. The policy contract does not move with it."
        ),
    ),
    (SCHEMA_25_VERSION, SCHEMA_25_HASH): SchemaLift(
        lift_id="5d-lift-schema-25-to-26",
        from_version=SCHEMA_25_VERSION,
        from_hash=SCHEMA_25_HASH,
        to_version=SCHEMA_26_VERSION,
        to_hash=SCHEMA_26_HASH,
        rationale=(
            "Schema 26 admits one family for player-facing advancement (CRD "
            "Issue 15d C14): character_advancement_row, one printed row of "
            "the Character Advancement table -- a level, the Experience Point "
            "total that reaches it and that level's Proficiency Bonus. It "
            "states no award of Experience Points, which the source gives to "
            "the Game Master. It mints no vocabulary and adds no field to any "
            "accepted family, no value shape on an accepted family and no "
            "component key. Nothing accepted moves. No accepted component "
            "states a fact of the new family, so every accepted payload -- "
            "and its fact key and provenance coordinate -- is byte-identical "
            "under both contracts, which verify_lift proves element by "
            "element rather than asserting. A schema-25 declaration carrying "
            "the new family is refused by the introduction manifest, never "
            "flattened. The policy contract does not move with it."
        ),
    ),
    (SCHEMA_26_VERSION, SCHEMA_26_HASH): SchemaLift(
        lift_id="5d-lift-schema-26-to-27",
        from_version=SCHEMA_26_VERSION,
        from_hash=SCHEMA_26_HASH,
        to_version=SCHEMA_27_VERSION,
        to_hash=SCHEMA_27_HASH,
        rationale=(
            "Schema 27 admits two families for multiclass entry (CRD Issue 15d "
            "C15): class_primary_ability, a class's printed Primary Ability "
            "keeping its 'or' (any_of) or 'and' (all_of), and "
            "multiclass_prerequisite, the least score entry requires in the "
            "primary ability of the new class and of the current classes. It "
            "mints no vocabulary and adds no field to any accepted family, no "
            "value shape on an accepted family and no component key. Nothing "
            "accepted moves. No accepted component states a fact of either "
            "new family, so every accepted payload -- and its fact key and "
            "provenance coordinate -- is byte-identical under both contracts, "
            "which verify_lift proves element by element rather than "
            "asserting. A schema-26 declaration carrying either new family is "
            "refused by the introduction manifest, never flattened. The policy "
            "contract does not move with it."
        ),
    ),
    (SCHEMA_27_VERSION, SCHEMA_27_HASH): SchemaLift(
        lift_id="5d-lift-schema-27-to-28",
        from_version=SCHEMA_27_VERSION,
        from_hash=SCHEMA_27_HASH,
        to_version=SCHEMA_28_VERSION,
        to_hash=SCHEMA_28_HASH,
        rationale=(
            "Schema 28 admits one family for creature rewards (CRD Issue 15d "
            "C16): creature_experience_points, the XP a creature's stat block "
            "prints with its printed in-lair alternative. It mints no "
            "vocabulary and adds no field to any accepted family, no value "
            "shape on an accepted family and no component key. Nothing "
            "accepted moves. No accepted component states a fact of the new "
            "family, so every accepted payload -- and its fact key and "
            "provenance coordinate -- is byte-identical under both contracts, "
            "which verify_lift proves element by element rather than "
            "asserting. A schema-27 declaration carrying the new family is "
            "refused by the introduction manifest, never flattened. The policy "
            "contract does not move with it."
        ),
    ),
    (SCHEMA_28_VERSION, SCHEMA_28_HASH): SchemaLift(
        lift_id="5d-lift-schema-28-to-29",
        from_version=SCHEMA_28_VERSION,
        from_hash=SCHEMA_28_HASH,
        to_version=SCHEMA_29_VERSION,
        to_hash=SCHEMA_29_HASH,
        rationale=(
            "Schema 29 admits six families for Rage and Primal Knowledge (CRD "
            "Issue 15d C17): effect_lasts, an effect lasting to an edge of a "
            "named turn; check_ability_option, a check that may be made with "
            "another ability while an effect is active; feature_uses, a "
            "feature's uses from a class table column and their rest recovery; "
            "effect_ends_early, effect_extension and effect_maximum_duration, "
            "how the effect ends early, is extended and is capped. They reuse "
            "accepted value shapes (TurnBoundary, ComponentReference, "
            "ElapsedSpan) and vocabularies (RestKind, ArmorCategory, "
            "ConditionKind), and mint one new vocabulary, EffectExtensionMeans. "
            "They add no field to any accepted family, no value shape on an "
            "accepted family and no component key. Nothing accepted moves. No "
            "accepted component states a fact of any new family, so every "
            "accepted payload -- and its fact key and provenance coordinate -- "
            "is byte-identical under both contracts, which verify_lift proves "
            "element by element rather than asserting. A schema-28 declaration "
            "carrying a new family or member is refused by the introduction "
            "manifest, never flattened. The policy contract does not move with "
            "it."
        ),
    ),
    (SCHEMA_29_VERSION, SCHEMA_29_HASH): SchemaLift(
        lift_id="5d-lift-schema-29-to-30",
        from_version=SCHEMA_29_VERSION,
        from_hash=SCHEMA_29_HASH,
        to_version=SCHEMA_30_VERSION,
        to_hash=SCHEMA_30_HASH,
        rationale=(
            "Schema 30 admits one family for Rage's entry (CRD Issue 15d C18): "
            "effect_entry_restriction, armor the subject cannot be wearing to "
            "enter the effect a class feature is about. It reuses the accepted "
            "ArmorCategory vocabulary, mints no vocabulary and adds no field to "
            "any accepted family, no value shape on an accepted family and no "
            "component key. Nothing accepted moves. No accepted component states "
            "a fact of the new family, so every accepted payload -- and its fact "
            "key and provenance coordinate -- is byte-identical under both "
            "contracts, which verify_lift proves element by element rather than "
            "asserting. A schema-29 declaration carrying the new family is "
            "refused by the introduction manifest, never flattened. The policy "
            "contract does not move with it."
        ),
    ),
    (SCHEMA_30_VERSION, SCHEMA_30_HASH): SchemaLift(
        lift_id="5d-lift-schema-30-to-31",
        from_version=SCHEMA_30_VERSION,
        from_hash=SCHEMA_30_HASH,
        to_version=SCHEMA_31_VERSION,
        to_hash=SCHEMA_31_HASH,
        rationale=(
            "Schema 31 admits eleven families for the rest of Rage, the rests "
            "that give its uses back and what a Barbarian or Human needs to "
            "play them (CRD Issue 15d C19): attack_damage_bonus, "
            "effect_prohibition, rest_start_requirement, rest_minimum_duration, "
            "rest_interruption, rest_resumption, rest_activity, "
            "rest_alternative, heroic_inspiration_gain, heroic_inspiration_limit "
            "and unarmored_armor_class, with six wholly new vocabularies "
            "(AttackMadeWith, EffectProhibition, RestInterruptionEvent, "
            "RestActivityLevel, RestAlternativeActivity, InspirationRecipient) "
            "and two new value "
            "objects (LevelBonus, a printed bonus column's row, and "
            "RestInterrupter). It adds no field to any accepted family, no "
            "member to any accepted vocabulary, no value shape on an accepted "
            "family and no component key. Nothing accepted moves. No accepted "
            "component states a fact of a new family, so every accepted payload "
            "-- and its fact key and provenance coordinate -- is byte-identical "
            "under both contracts, which verify_lift proves element by element "
            "rather than asserting. A schema-30 declaration carrying a new "
            "family or member is refused by the introduction manifest, never "
            "flattened. The policy contract does not move with it."
        ),
    ),
    (SCHEMA_31_VERSION, SCHEMA_31_HASH): SchemaLift(
        lift_id="5d-lift-schema-31-to-32",
        from_version=SCHEMA_31_VERSION,
        from_hash=SCHEMA_31_HASH,
        to_version=SCHEMA_32_VERSION,
        to_hash=SCHEMA_32_HASH,
        rationale=(
            "Schema 32 admits five families for Relentless and Persistent Rage "
            "(CRD Issue 15d C20): zero_hit_point_save_option, "
            "feature_use_restoration, effect_duration_replacement, "
            "effect_ends_early_replacement and hit_point_ceiling, with two "
            "wholly new vocabularies (UseRestorationEvent, HitPointCeiling) and "
            "one new value object "
            "(ClassLevelMultiple). It adds no field to any accepted family, no "
            "member to any accepted vocabulary, no value shape on an accepted "
            "family and no component key. Nothing accepted moves. No accepted "
            "component states a fact of a new family, so every accepted payload "
            "-- and its fact key and provenance coordinate -- is byte-identical "
            "under both contracts, which verify_lift proves element by element "
            "rather than asserting. A schema-31 declaration carrying a new "
            "family or member is refused by the introduction manifest, never "
            "flattened. The policy contract does not move with it."
        ),
    ),
    (SCHEMA_32_VERSION, SCHEMA_32_HASH): SchemaLift(
        lift_id="5d-lift-schema-32-to-33",
        from_version=SCHEMA_32_VERSION,
        from_hash=SCHEMA_32_HASH,
        to_version=SCHEMA_33_VERSION,
        to_hash=SCHEMA_33_HASH,
        rationale=(
            "Schema 33 admits one family for the monster Regeneration trait "
            "(CRD Issue 15d C21): creature_regeneration, built only from "
            "accepted vocabularies. It mints no vocabulary and no value object, "
            "and adds no field to any accepted family, no member to any "
            "accepted vocabulary, no value shape on an accepted family and no "
            "component key. Nothing accepted moves. No accepted component "
            "states a fact of the new family, so every accepted payload -- and "
            "its fact key and provenance coordinate -- is byte-identical under "
            "both contracts, which verify_lift proves element by element rather "
            "than asserting. A schema-32 declaration carrying the new family is "
            "refused by the introduction manifest, never flattened. The policy "
            "contract does not move with it."
        ),
    ),
    (SCHEMA_33_VERSION, SCHEMA_33_HASH): SchemaLift(
        lift_id="5d-lift-schema-33-to-34",
        from_version=SCHEMA_33_VERSION,
        from_hash=SCHEMA_33_HASH,
        to_version=SCHEMA_34_VERSION,
        to_hash=SCHEMA_34_HASH,
        rationale=(
            "Schema 34 admits four families for a character's sheet grants (CRD "
            "Issue 15d C22): speed_grant, speed_increase, damage_response_grant "
            "and condition_save_advantage, with two wholly new vocabularies "
            "(GrantAuthority, Illumination) and one value object (ChosenOption). "
            "It adds no field to any accepted family, no member to any accepted "
            "vocabulary, no value shape on an accepted family and no component "
            "key. Nothing accepted moves. No accepted component states a fact "
            "of a new family, so every accepted payload -- and its fact key and "
            "provenance coordinate -- is byte-identical under both contracts, "
            "which verify_lift proves element by element rather than asserting. "
            "A schema-33 declaration carrying a new family or member is refused "
            "by the introduction manifest, never flattened. The policy contract "
            "does not move with it."
        ),
    ),
    (SCHEMA_34_VERSION, SCHEMA_34_HASH): SchemaLift(
        lift_id="5d-lift-schema-34-to-35",
        from_version=SCHEMA_34_VERSION,
        from_hash=SCHEMA_34_HASH,
        to_version=SCHEMA_35_VERSION,
        to_hash=SCHEMA_35_HASH,
        rationale=(
            "Schema 35 admits six families (CRD Issue 15d C23): "
            "damage_triggered_attack, die_reroll, "
            "advantage_die_alteration_limit, and the Unarmed Strike's "
            "attack_reach, effect_option_choice and formula_attack, and one "
            "member of the accepted "
            "ExpendableResource vocabulary (heroic_inspiration) for the "
            "accepted resource_expenditure family; schema 6's introduction "
            "row for that vocabulary is frozen to the two members it "
            "admitted, as CoverDegree's is. It adds no field to any accepted "
            "family, no value shape on an accepted family and no component "
            "key. No accepted component states a fact of a new family or the "
            "new member, so every accepted payload -- and its fact key and "
            "provenance coordinate -- is byte-identical under both contracts, "
            "which verify_lift proves element by element rather than "
            "asserting. A schema-34 declaration carrying a new family or "
            "member is refused by the introduction manifest, never flattened. "
            "The policy contract does not move with it."
        ),
    ),
    (SCHEMA_35_VERSION, SCHEMA_35_HASH): SchemaLift(
        lift_id="5d-lift-schema-35-to-36",
        from_version=SCHEMA_35_VERSION,
        from_hash=SCHEMA_35_HASH,
        to_version=SCHEMA_36_VERSION,
        to_hash=SCHEMA_36_HASH,
        rationale=(
            "Schema 36 admits eight families (CRD Issue 15d C24): "
            "heroic_inspiration_turn_gain, turn_start_hit_point_regain, "
            "ability_check_bonus, fall_damage_reduction, "
            "zero_hit_point_alternative, uses_until_rest, "
            "kill_temporary_hit_points and slowed_descent. It adds no "
            "vocabulary member, no value "
            "object, no field to any accepted family and no component key. No "
            "accepted component states a fact of a new family, so every "
            "accepted payload -- and its fact key and provenance coordinate -- "
            "is byte-identical under both contracts, which verify_lift proves "
            "element by element rather than asserting. A schema-35 declaration "
            "carrying a new family is refused by the introduction manifest, "
            "never flattened. The policy contract does not move with it."
        ),
    ),
    (SCHEMA_36_VERSION, SCHEMA_36_HASH): SchemaLift(
        lift_id="5d-lift-schema-36-to-37",
        from_version=SCHEMA_36_VERSION,
        from_hash=SCHEMA_36_HASH,
        to_version=SCHEMA_37_VERSION,
        to_hash=SCHEMA_37_HASH,
        rationale=(
            "Schema 37 admits seven families (CRD Issue 15d C25): "
            "heroic_inspiration_award, feature_aura, aura_save_bonus, "
            "aura_benefit_exclusivity, aura_size_replacement, "
            "aura_condition_immunity and condition_immunity_while_active. "
            "It adds no vocabulary member, no value object, no field to any "
            "accepted family and no component key. No accepted component "
            "states a fact of a new family, so every accepted payload -- and "
            "its fact key and provenance coordinate -- is byte-identical "
            "under both contracts, which verify_lift proves element by "
            "element rather than asserting. A schema-36 declaration carrying "
            "a new family is refused by the introduction manifest, never "
            "flattened. The policy contract does not move with it."
        ),
    ),
    (SCHEMA_37_VERSION, SCHEMA_37_HASH): SchemaLift(
        lift_id="5d-lift-schema-37-to-38",
        from_version=SCHEMA_37_VERSION,
        from_hash=SCHEMA_37_HASH,
        to_version=SCHEMA_38_VERSION,
        to_hash=SCHEMA_38_HASH,
        rationale=(
            "Schema 38 admits eight families (CRD Issue 15d C26): "
            "fighting_style_feat, weapon_attack_roll_bonus, "
            "armored_armor_class_bonus, damage_die_floor, "
            "extra_attack_ability_damage, fighting_style_feat_choice, "
            "fighting_style_cantrip_option and creature_limb_severance. "
            "It adds no vocabulary member, no value object, no field to any "
            "accepted family and no component key. No accepted component "
            "states a fact of a new family, so every accepted payload -- and "
            "its fact key and provenance coordinate -- is byte-identical "
            "under both contracts, which verify_lift proves element by "
            "element rather than asserting. A schema-37 declaration carrying "
            "a new family is refused by the introduction manifest, never "
            "flattened. The policy contract does not move with it."
        ),
    ),
    (SCHEMA_38_VERSION, SCHEMA_38_HASH): SchemaLift(
        lift_id="5d-lift-schema-38-to-39",
        from_version=SCHEMA_38_VERSION,
        from_hash=SCHEMA_38_HASH,
        to_version=SCHEMA_39_VERSION,
        to_hash=SCHEMA_39_HASH,
        rationale=(
            "Schema 39 admits three families (CRD Issue 15d C27): "
            "creature_hit_armor_class_reaction, creature_roll_bonus_reaction "
            "and creature_reaction_allowance. It adds no vocabulary member, no "
            "value object, no field to any accepted family and no component "
            "key. No accepted component states a fact of a new family, so "
            "every accepted payload -- and its fact key and provenance "
            "coordinate -- is byte-identical under both contracts, which "
            "verify_lift proves element by element rather than asserting. A "
            "schema-38 declaration carrying a new family is refused by the "
            "introduction manifest, never flattened. The policy contract does "
            "not move with it."
        ),
    ),
    (SCHEMA_39_VERSION, SCHEMA_39_HASH): SchemaLift(
        lift_id="5d-lift-schema-39-to-40",
        from_version=SCHEMA_39_VERSION,
        from_hash=SCHEMA_39_HASH,
        to_version=SCHEMA_40_VERSION,
        to_hash=SCHEMA_40_HASH,
        rationale=(
            "Schema 40 (CRD Issue 15d C28, #231 M2) admits new fact families, the "
            "whole vocabularies minted with them, new members on accepted "
            "vocabularies (AllowanceScope, ApplicabilityKind, Sense) and new "
            "fields on accepted families and on Applicability; the introduction "
            "manifest and the post-schema-3 field registry enumerate each. "
            "Each field is omitted when unset and no "
            "accepted component states a new family, member or field, so every "
            "accepted payload -- and its fact key and provenance coordinate -- "
            "is byte-identical under both contracts, which verify_lift proves "
            "element by element rather than asserting. A schema-39 declaration "
            "carrying any of them is refused by the introduction manifest or "
            "the post-schema-3 field registry, never flattened. The policy "
            "contract does not move with it."
        ),
    ),
    (SCHEMA_40_VERSION, SCHEMA_40_HASH): SchemaLift(
        lift_id="5d-lift-schema-40-to-41",
        from_version=SCHEMA_40_VERSION,
        from_hash=SCHEMA_40_HASH,
        to_version=SCHEMA_41_VERSION,
        to_hash=SCHEMA_41_HASH,
        rationale=(
            "Schema 41 (CRD Issue 15d C29, #231 M2 printed creature senses) "
            "admits two members on the accepted Sense vocabulary (blindsight, "
            "truesight) and one field on the accepted sensory_capability "
            "family (unimpeded_by_magical_darkness); the introduction manifest "
            "and the post-schema-3 field registry enumerate each. The field is "
            "omitted when false and no accepted component states a new member "
            "or the field, so every accepted payload -- and its fact key and "
            "provenance coordinate -- is byte-identical under both contracts, "
            "which verify_lift proves element by element rather than "
            "asserting. A schema-40 declaration carrying either is refused, "
            "never flattened. It adds no family, value object or component "
            "key, and the policy contract does not move with it."
        ),
    ),
    (SCHEMA_41_VERSION, SCHEMA_41_HASH): SchemaLift(
        lift_id="5d-lift-schema-41-to-42",
        from_version=SCHEMA_41_VERSION,
        from_hash=SCHEMA_41_HASH,
        to_version=SCHEMA_42_VERSION,
        to_hash=SCHEMA_42_HASH,
        rationale=(
            "Schema 42 (CRD Issue 15d C30, #231 M2) admits nothing: no "
            "family, vocabulary member, field, value object or component "
            "key. It corrects the introduction manifest, which under "
            "schemas 40 and 41 rendered no value set for the 113 "
            "vocabulary_member rows they registered; each now names its "
            "whole vocabulary, as every earlier row does. Admission (the "
            "member indexes) is unchanged, so every accepted payload -- and "
            "its fact key and provenance coordinate -- is byte-identical "
            "under both contracts, which verify_lift proves element by "
            "element rather than asserting. The policy contract does not "
            "move with it."
        ),
    ),
    (SCHEMA_42_VERSION, SCHEMA_42_HASH): SchemaLift(
        lift_id="5d-lift-schema-42-to-43",
        from_version=SCHEMA_42_VERSION,
        from_hash=SCHEMA_42_HASH,
        to_version=SCHEMA_43_VERSION,
        to_hash=SCHEMA_43_HASH,
        rationale=(
            "Schema 43 (CRD Issue 15d C31, #231 M2, ending a turn in another "
            "creature's space) admits one member on the accepted "
            "ApplicabilityKind vocabulary (ends_turn_in_occupied_space), which "
            "establishes its component's counterpart; the introduction "
            "manifest enumerates it with its whole vocabulary. No accepted "
            "component states the member, so every accepted payload -- and "
            "its fact key and provenance coordinate -- is byte-identical under "
            "both contracts, which verify_lift proves element by element "
            "rather than asserting. A schema-42 declaration carrying it is "
            "refused, never flattened. It adds no family, field, value object "
            "or component key, and the policy contract does not move with it."
        ),
    ),
}


#: The one declaration whose unanchored form is unambiguous: the contract the
#: committed artifact was accepted under, before anchors or any succession into
#: it existed. Under it, "no anchor" can only ever have meant "reviewed under
#: what this file declares". Stated as the exact pair, so an unknown version, an
#: invented hash, or a later contract each fall outside it rather than being
#: compared against a boundary (#137 round 8).
_LEGACY_UNANCHORED_CONTRACT: tuple[str, str] = (SCHEMA_3_VERSION, SCHEMA_3_HASH)


def lift_for(source: tuple[str, str], target: tuple[str, str]) -> SchemaLift:
    """The authorized lift from *source* to *target*, or fail closed.

    Both pairs are matched exactly. A registered lift whose destination is not
    the requested target is refused rather than applied — that case is a
    proposal built under a schema nobody authorized this artifact to reach, and
    it is the reverse/skipped transition the tests exercise.
    """
    lift = SCHEMA_LIFTS.get(source)
    if lift is None or (lift.to_version, lift.to_hash) != target:
        raise UnknownSchemaLiftError(source, target)
    return lift


def lift_path(
    source: tuple[str, str], target: tuple[str, str]
) -> tuple[SchemaLift, ...]:
    """Every authorized step from *source* to *target*, oldest first, or fail closed.

    A succession is registered one step at a time, and accepted authority may
    have to cross more than one to reach the schema a proposal declares: the
    committed ``conditions-1`` artifact was reviewed under schema 3, and a
    schema-5 proposal extending it crosses 3 → 4 → 5. Each step is proved and
    recorded separately, so the artifact's evidence keeps saying which
    successions actually happened rather than collapsing them into a transition
    nobody registered.

    **Walks registered rows only, and never infers one.** There is no ordering
    on versions here any more than there is in :func:`lift_for`: the walk
    follows :data:`SCHEMA_LIFTS` from the exact source pair and stops at the
    exact target pair. An unregistered source, a reversed direction, a skipped
    step, and a hash that does not match all have no path at all, and each
    raises the same refusal rather than being reported differently.

    Bounded by the registry's own size, so a registry that ever contained a
    cycle would exhaust the walk rather than loop in it.
    """
    if source == target:
        # Not a path. "Is this succession authorized?" and "is there anything to
        # do?" are different questions, and the no-op belongs to the caller that
        # knows it is one — the same separation ``lift_for`` keeps.
        raise UnknownSchemaLiftError(source, target)
    steps: list[SchemaLift] = []
    cursor = source
    seen = {source}
    for _ in range(len(SCHEMA_LIFTS)):
        step = SCHEMA_LIFTS.get(cursor)
        if step is None:
            break
        steps.append(step)
        cursor = (step.to_version, step.to_hash)
        if cursor == target:
            return tuple(steps)
        if cursor in seen:
            break
        seen.add(cursor)
    raise UnknownSchemaLiftError(source, target)


def verify_lift_path(
    steps: Sequence[SchemaLift], prior: RepresentationDraft
) -> tuple[SchemaLiftRecord, ...]:
    """Prove *prior* survives every step of a path unchanged, or raise.

    Each step is proved against the *same* representation, because a lift never
    transforms one: proving 3 ≡ 4 and then 4 ≡ 5 over the identical content is
    what establishes 3 ≡ 5, and doing it step by step is what lets the artifact
    record each crossing it actually made.
    """
    return tuple(verify_lift(step, prior) for step in steps)


def accepted_schema_contracts() -> frozenset[tuple[str, str]]:
    """Every ``(version, hash)`` pair this build accepts authority under.

    Two sources, and no rule over either: the contract this build *implements*,
    and the endpoints of the registered succession graph — an artifact may
    legitimately still declare a source pair it has not been carried across yet,
    and one carried across declares the destination.

    Derived from :data:`SCHEMA_LIFTS` rather than restated, so registering a
    succession admits its endpoints and nothing else has to be remembered. A
    version this build can *serialize* is deliberately not enough: schema 1 and
    schema 2 payloads are reproducible for historical reconstruction, and
    reproducing an identity is not the same as admitting new accepted authority
    under it.
    """
    return frozenset(
        {(REPRESENTATION_SCHEMA_VERSION, representation_schema_hash())}
        | {source for source in SCHEMA_LIFTS}
        | {(lift.to_version, lift.to_hash) for lift in SCHEMA_LIFTS.values()}
    )


def schema_binding_violations(
    draft: RepresentationDraft, declared: tuple[str, str]
) -> list[str]:
    """Violations of the one invariant every seam that admits authority checks.

    A representation and the schema identity it declares are admissible together
    only when both halves hold:

    1. **Its meaning is legal under the declared version** —
       :func:`~afterworlds.ingestion.mechanical.representation.declared_meaning_violations`.
       A schema-3 artifact holding a schema-4 fact family was not built under the
       schema it names, whatever else is true of it.
    2. **Its exact pair is a contract this build accepts authority under** —
       :func:`accepted_schema_contracts`. Exact, so an unknown version, an
       invented hash, and a known version paired with the wrong hash are one
       refusal rather than three: in every case the union that decides what
       these facts may mean cannot be established.

    Neither half implies the other, and neither is exempted by the absence of
    lift evidence. An artifact with no lifts has crossed no succession, which
    says nothing about whether it was built under the schema it declares — that
    gap is exactly how a schema-3 file carrying an ``EffectTerminationFact``
    became loadable accepted authority (#137 round 4).

    Returned as findings rather than raised, so each seam can wrap them in the
    error type its own callers already handle: ``OracleLoadError`` when a
    committed file is loaded, ``AcceptanceError`` when authority is created,
    ``SchemaLiftError`` when a succession is proved.
    """
    version, digest = declared
    findings = list(declared_meaning_violations(draft, version))
    if declared not in accepted_schema_contracts():
        findings.append(
            f"representation schema {version!r} ({digest}) is not a contract this "
            "build accepts authority under; recognized: "
            + ", ".join(f"{v!r} ({h})" for v, h in sorted(accepted_schema_contracts()))
        )
    return findings


def verify_lift(lift: SchemaLift, prior: RepresentationDraft) -> SchemaLiftRecord:
    """Prove *prior* survives *lift* unchanged, or raise.

    The proof is byte-identity of the canonical payload under both the source
    and the destination schema, collection by collection. Nothing is normalized,
    reshaped, or defaulted on the way through: a difference is a semantic change
    the reviewer never saw, so it raises rather than being reconciled.

    The legality check runs first and separately. An inherited element already
    carrying post-schema-3 meaning would be an artifact whose declared schema and
    content disagree — a restamp — and it must be refused as such rather than
    reported as a payload difference.
    """
    # The same invariant every other seam checks, through the same function.
    # A prior carrying post-schema-3 meaning is a restamp; one holding a
    # subclassed nested value object would survive the byte-identity proof below
    # for exactly the reason it survives everywhere else — it canonicalizes to
    # its declared base's payload — so proving it "unchanged" would be proving
    # the wrong thing. Both are refused before any payload is rendered.
    if illegal := schema_binding_violations(prior, (lift.from_version, lift.from_hash)):
        raise SchemaLiftError(
            f"the prior representation and its declared schema "
            f"{lift.from_version!r} are not admissible together, so it was not "
            "accepted under the schema it names: " + "; ".join(illegal)
        )

    before = representation_payload(prior, schema_version=lift.from_version)
    after = representation_payload(prior, schema_version=lift.to_version)
    if set(before) != set(after):
        raise SchemaLiftError(
            "the two schemas do not serialize the same collections: "
            f"{sorted(set(before) ^ set(after))}"
        )

    for collection in sorted(before):
        if canonical_bytes(before[collection]) != canonical_bytes(after[collection]):
            raise SchemaLiftError(
                f"{collection}: inherited accepted authority does not survive "
                f"{lift.lift_id} unchanged. A lift may authorize a wider schema; "
                "it may never move a semantic identity the Owner already accepted"
            )
    return SchemaLiftRecord(
        lift_id=lift.lift_id,
        from_version=lift.from_version,
        from_hash=lift.from_hash,
        to_version=lift.to_version,
        to_hash=lift.to_hash,
        # Every collection, because the loop above returns only when all of
        # them held. The extent is therefore a property of the contract rather
        # than a number the record asks to be believed.
        verified_collections=tuple(sorted(before)),
    )


def lift_chain_violations(
    lifts: Sequence[SchemaLiftRecord], declared: tuple[str, str]
) -> list[str]:
    """Violations of a loaded lift chain against the registry and *declared*.

    Loaded evidence is *read from a file*, so nothing about it is self-proving.
    The wire-shape checks in the loader establish that each record is
    well-formed; they say nothing about whether the succession it claims was
    ever authorized, ever happened, or could have happened. Without this, an
    artifact loads clean while asserting a transition no registry contains and a
    proof extent over collections the representation does not have — an audit
    surface that states more than the build ever did.

    Six properties, in the order a reader would check them:

    1. **Registered.** Each record's source pair is a key in :data:`SCHEMA_LIFTS`,
       and the registered lift's ``lift_id``, destination version and
       destination hash all match the record. That single check subsumes
       "invented", "reversed", and "hash-mismatched": none of those has a
       registry row whose destination agrees.
    2. **Continuous, oldest first.** Each record's destination pair is the next
       record's source pair. Reordering or omitting a step breaks the join, so
       neither needs a rule of its own.
    3. **Terminal.** The last record's destination is the schema the artifact
       *declares*. Evidence that ends somewhere else describes a different
       artifact.
    4. **Non-repeating.** No transition appears twice. A succession is crossed
       once; a repeat is either a duplicated record or a cycle, and both are
       impossible histories rather than redundant ones.
    5. **Exactly the representation's collections, each named once.** A proof
       extent is a claim about what was verified, so it must range over the
       collections that exist — no invented name, none missing, none repeated.
       It is a claim about *names* only; :class:`SchemaLiftRecord` records why
       the element counts a lift produces in process are not carried, and a set
       comparison alone let a duplicated row through (#137 round 3).
    6. **Empty is legal.** An artifact that never crossed a succession has no
       evidence to carry, and property 3 does not apply to it. The committed
       ``conditions-1`` artifact is exactly this case.
    """
    findings: list[str] = []
    if not lifts:
        return findings

    seen: set[tuple[str, str, str, str]] = set()
    for index, record in enumerate(lifts):
        at = f"lifts[{index}] ({record.lift_id})"
        source = (record.from_version, record.from_hash)
        registered = SCHEMA_LIFTS.get(source)
        if registered is None:
            findings.append(
                f"{at}: no lift is registered from {record.from_version!r} "
                f"({record.from_hash}); this succession was never authorized"
            )
        elif (registered.lift_id, registered.to_version, registered.to_hash) != (
            record.lift_id,
            record.to_version,
            record.to_hash,
        ):
            findings.append(
                f"{at}: the registered lift from {record.from_version!r} is "
                f"{registered.lift_id!r} to {registered.to_version!r} "
                f"({registered.to_hash}), not {record.lift_id!r} to "
                f"{record.to_version!r} ({record.to_hash})"
            )

        transition = (*source, record.to_version, record.to_hash)
        if transition in seen:
            findings.append(
                f"{at}: this transition is already recorded; a succession is "
                "crossed once"
            )
        seen.add(transition)

        if index:
            previous = lifts[index - 1]
            if (previous.to_version, previous.to_hash) != source:
                findings.append(
                    f"{at}: does not continue the previous record, which ended "
                    f"at {previous.to_version!r} ({previous.to_hash}); lift "
                    "evidence is an ordered chain, oldest first"
                )

        names = record.verified_collections
        # Checked before the set comparison, and separately from it: a set
        # discards the duplicate, so comparing sets alone accepted an extent
        # that names one collection twice.
        if len(names) != len(set(names)):
            findings.append(
                f"{at}: proof extent names a collection more than once "
                f"({sorted(names)}); each collection is proved exactly once"
            )
        if set(names) != REPRESENTATION_COLLECTIONS:
            findings.append(
                f"{at}: proof extent covers {sorted(set(names))}, not the "
                f"representation's collections {sorted(REPRESENTATION_COLLECTIONS)}"
            )

    last = lifts[-1]
    if (last.to_version, last.to_hash) != declared:
        findings.append(
            f"lifts[{len(lifts) - 1}] ({last.lift_id}): the chain ends at "
            f"{last.to_version!r} ({last.to_hash}), but the artifact declares "
            f"{declared[0]!r} ({declared[1]})"
        )
    return findings


@dataclass(frozen=True)
class BatchSchemaAnchor:
    """The representation schema one acceptance batch was *reviewed* under.

    Evidence, beside the batches rather than inside them. An ``AcceptanceBatch``
    records what a human accepted — scope, semantic diff, diff hash, proposal
    identity — and those are preserved exactly as they were written; a batch
    accepted in 2026 does not acquire a field because a later succession needed
    one. This says the one thing the batch never said and the artifact could not
    otherwise reconstruct.

    **Why it has to exist at all.** Without it an empty lift history has two
    meanings that cannot be told apart: authority genuinely first accepted under
    the declared schema, and authority reviewed under an earlier schema whose
    declaration was simply overwritten. The second is a restamp — the exact
    thing :mod:`schema_lift` exists to refuse — and it loaded clean, because
    every other check the artifact carries is satisfied by it (#137 round 7).

    Keyed by ``batch_id`` *and* ``proposal_identity`` so an anchor cannot be
    moved onto a different batch, or left pointing at a batch whose proposal was
    rewritten. Neither field is invented here: both are copied from the batch the
    anchor describes, and a mismatch is refused rather than reconciled.
    """

    batch_id: str
    proposal_identity: str
    schema_version: str
    schema_hash: str


def succession_evidence_violations(
    batches: Sequence[AcceptanceBatch],
    anchors: Sequence[BatchSchemaAnchor],
    lifts: Sequence[SchemaLiftRecord],
    declared: tuple[str, str],
) -> list[str]:
    """Violations of an artifact's complete succession evidence.

    One reader for the three halves that only mean something together: which
    schema each retained batch was reviewed under, which successions the artifact
    crossed, and what it declares now. Each half is satisfiable on its own by a
    restamped artifact, which is why they are checked against each other here
    rather than separately.

    The rules, in the order a reader would ask them:

    1. **Anchored, or legacy.** Every retained batch carries exactly one anchor.
       Absence is admitted for one exact shape only — the recognized legacy
       schema-3 pair with no lift evidence — where it has a single possible
       meaning: these batches were reviewed under the schema this artifact
       declares. The same absence under any later contract, an unknown pair, or
       beside lift evidence is the restamp, and fails.
    2. **Real, and unrewritten.** Each anchor names a retained batch and repeats
       that batch's own ``proposal_identity``. A dangling anchor describes a
       review that is not here; a mismatched one describes a different proposal.
    3. **Recognized.** Each anchored pair is a contract this build accepts
       authority under — the same set :func:`accepted_schema_contracts` gives
       every other seam.
    4. **Declared, or lifted.** A batch anchored at the artifact's own
       declaration needs nothing further. A batch anchored earlier needs a
       registered succession that starts where it was reviewed, which
       :func:`lift_chain_violations` has already proved continuous and terminal
       at the declaration.
    5. **Required.** Every recorded lift is needed by some anchored authority. A
       crossing nothing was carried across is decoration, and decoration in an
       audit surface is a claim that something happened when it did not.
    """
    findings = list(lift_chain_violations(lifts, declared))
    retained = {b.batch_id: b.proposal_identity for b in batches}

    if not anchors and retained:
        # No batches means no review to describe, so absence states nothing and
        # cannot be ambiguous. An artifact with batches is the case this rule is
        # about.
        if lifts or declared != _LEGACY_UNANCHORED_CONTRACT:
            findings.append(
                "no batch states the representation schema it was reviewed "
                f"under, but this artifact declares {declared[0]!r} "
                f"({declared[1]}); an unanchored artifact can only mean its "
                "batches were reviewed under the schema it declares, which a "
                "later declaration is not entitled to assert about an earlier "
                "review"
            )
            return findings
        # The exact legacy form, and its one possible reading.
        anchors = [
            BatchSchemaAnchor(batch_id, identity, *declared)
            for batch_id, identity in retained.items()
        ]

    seen: set[str] = set()
    for index, anchor in enumerate(anchors):
        at = f"schema_anchors[{index}] ({anchor.batch_id})"
        if anchor.batch_id in seen:
            findings.append(f"{at}: this batch is anchored more than once")
        seen.add(anchor.batch_id)
        identity = retained.get(anchor.batch_id)
        if identity is None:
            findings.append(
                f"{at}: no retained batch has this id; an anchor describes a "
                "review this artifact does not carry"
            )
            continue
        if identity != anchor.proposal_identity:
            findings.append(
                f"{at}: anchored to proposal {anchor.proposal_identity}, but "
                f"the retained batch was accepted from {identity}"
            )
        pair = (anchor.schema_version, anchor.schema_hash)
        if pair not in accepted_schema_contracts():
            findings.append(
                f"{at}: reviewed under {anchor.schema_version!r} "
                f"({anchor.schema_hash}), which is not a contract this build "
                "accepts authority under"
            )
        elif pair != declared and pair not in {
            (lift.from_version, lift.from_hash) for lift in lifts
        }:
            findings.append(
                f"{at}: reviewed under {anchor.schema_version!r}, which this "
                f"artifact declares as {declared[0]!r} without a registered "
                "succession carrying it there"
            )

    for batch_id in sorted(retained.keys() - seen):
        findings.append(
            f"batch {batch_id!r}: retained with no schema anchor, so the schema "
            "it was reviewed under is unstated"
        )

    if lifts:
        anchored = {(a.schema_version, a.schema_hash) for a in anchors}
        first = (lifts[0].from_version, lifts[0].from_hash)
        if first not in anchored:
            findings.append(
                f"lifts[0] ({lifts[0].lift_id}): crosses from {first[0]!r}, "
                "which no retained batch was reviewed under; a succession "
                "nothing was carried across was not crossed"
            )
    return findings


def _require_succession_evidence(inputs: AcceptedInputs) -> None:
    """Raise unless *inputs*' own succession evidence holds as a whole.

    One reader for the two places a transformation has to establish that before
    it does anything: :func:`carried_anchors`, which is about to derive anchors
    from it, and :func:`lift_accepted_inputs`' no-op, which is about to certify
    the artifact as already at its target. Neither may accept incoherent
    evidence, and a second spelling of the same check is how the two would come
    to disagree.
    """
    declared = (inputs.oracle.schema_version, inputs.oracle.schema_hash)
    if findings := succession_evidence_violations(
        inputs.batches, inputs.schema_anchors, inputs.lifts, declared
    ):
        raise SchemaLiftError(
            "the accepted authority's own succession evidence does not hold, so "
            "nothing may be carried forward from it or certified about it: "
            + "; ".join(findings)
        )


def carried_anchors(inputs: AcceptedInputs) -> tuple[BatchSchemaAnchor, ...]:
    """The anchors an artifact may carry forward, or refuse to be transformed.

    **Validate before mutating, and validate with the same rule the loader
    uses.** A transformation that reads an artifact's declaration to fill in what
    its evidence does not say is only sound if that evidence was coherent to
    begin with; otherwise the transformation *manufactures* the evidence the
    loader will later check, and the check passes because the transformation
    wrote it. That is how an in-memory prior whose declared pair had simply been
    overwritten became a loadable schema-4 artifact carrying schema-4 anchors for
    a schema-3 review (#137 round 8).

    So the incoherent prior is refused rather than repaired. Nothing here
    deletes, rewrites, or works around malformed evidence: an artifact whose
    anchors are duplicated, dangling, proposal-mismatched, unrecognized,
    incomplete, or inconsistent with its own lift history is not carried
    forward in any form.

    The one default survives, and only in its exact shape: an artifact with no
    anchors and no lifts declaring the recognized legacy pair has its retained
    batches anchored at that pair, because that is the single thing its absence
    can have meant.
    """
    _require_succession_evidence(inputs)
    declared = (inputs.oracle.schema_version, inputs.oracle.schema_hash)
    if inputs.schema_anchors:
        return inputs.schema_anchors
    return tuple(
        BatchSchemaAnchor(batch.batch_id, batch.proposal_identity, *declared)
        for batch in inputs.batches
    )


def lift_accepted_inputs(
    inputs: AcceptedInputs, target: tuple[str, str]
) -> tuple[AcceptedInputs, tuple[SchemaLiftRecord, ...]]:
    """Re-declare *inputs* under *target*, having proved nothing moved.

    The whole-artifact form of :func:`verify_lift`, and the shape
    ``accept_proposal`` uses when a proposal extends accepted authority across a
    schema succession.

    **Records, plural.** A succession is registered one step at a time, so
    reaching the target may cross more than one — schema 3 to schema 5 is two —
    and each crossing is proved and recorded separately. Collapsing them into
    one record would assert a transition the registry does not contain, and
    ``lift_chain_violations`` refuses exactly that.

    **An artifact already at its target is returned unchanged, with no record.**
    Carrying accepted authority to a schema it already declares crosses nothing,
    so there is nothing to authorize, nothing to prove and — the part that
    matters for the audit surface — nothing to record. Recording it would put a
    ``SchemaLiftRecord`` for a crossing that never happened into the evidence,
    which the same evidence rules refuse as decoration; and re-running the real
    registry lookup would refuse the call outright, which is the reported defect
    (#137 round 10, checkpoint T-7).

    The no-op is decided *here* rather than in :func:`lift_for`, which stays
    exact: an equal pair is not a registered transition, and teaching the
    registry to answer for one would make "is this succession authorized?" and
    "is there anything to do?" the same question. They are not.

    Idempotent is not unconditional. The input's schema binding and its complete
    succession evidence are checked on this path exactly as on the crossing one,
    so an unknown pair, an artifact whose declared schema cannot state the
    meaning it holds, and incoherent anchor or lift evidence are each refused
    even when source and target are equal. Nothing is synthesized, re-declared
    or rewritten: the object returned *is* the object passed in, so its
    serialized bytes are identical by construction rather than by comparison.

    Otherwise two things change, and the second only ever *records* the first: the
    oracle's declared ``(schema_version, schema_hash)``, and — for an artifact
    committed before anchors existed — a schema anchor per retained batch at the
    schema it was reviewed under, which is the pair being lifted *from*. Without
    that the lifted artifact would declare the destination while stating nothing
    about where its review happened, which is the restamp shape the loader
    refuses (#137 round 7). Every span, record, component, option,
    fact, qualifier, prose binding, reference, relationship and provenance claim
    is carried through **by identity, not by transformation** — they are the same
    objects, and :func:`verify_lift` has already proved their canonical payloads
    are byte-identical under both contracts before this returns.

    The acceptance evidence is untouched for the same reason it is untouched by
    an ordinary extension: ``batches``, ``acceptances``, each batch's
    ``proposal_identity``, reviewer, timestamp, rule, scope and diff record what
    a human reviewed and when. A schema succession is not a review, so it may not
    edit them.
    """
    source = (inputs.oracle.schema_version, inputs.oracle.schema_hash)
    if source == target:
        # Validated before it is certified, and with the rules every other seam
        # uses. "Already there" is a claim about the artifact, and an artifact
        # whose representation is illegal under the schema it names, or whose
        # evidence does not hold, is not validly anywhere.
        if illegal := schema_binding_violations(inputs.oracle.representation, source):
            raise SchemaLiftError(
                f"this artifact and its declared schema {source[0]!r} are not "
                "admissible together, so it is not already at the target: "
                + "; ".join(illegal)
            )
        _require_succession_evidence(inputs)
        return inputs, ()

    steps = lift_path(source, target)
    records = verify_lift_path(steps, inputs.oracle.representation)
    lifted = replace(
        inputs,
        oracle=replace(
            inputs.oracle,
            schema_version=steps[-1].to_version,
            schema_hash=steps[-1].to_hash,
        ),
        # Validated first, through the shared rule: a lift is a transformation
        # like any other, and one that carried incoherent evidence forward would
        # launder it into the destination artifact.
        schema_anchors=carried_anchors(inputs),
    )
    return lifted, records
