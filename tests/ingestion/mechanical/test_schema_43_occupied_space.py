"""Schema 43: ``ApplicabilityKind.ends_turn_in_occupied_space`` (CRD Issue 15d C31).

Owner Decision 2026-12-31 (option A; ADR-005d Decision 4, Known Unknowns
"Counterpart establishment outside transport"): the un-negated trigger
establishes ``COUNTERPART`` for its own scope, the component or one option,
and nothing wider. Attack/target and third-party relations stay unresolved.

SRD ``playing-the-game.md``:1015: *"If you somehow end a turn in a space with
another creature, you have the Prone condition ... unless you are Tiny or are
of a larger size than the other creature."* Read as the subject's own turn.

Regression controls keep recorded C30 (schema 42) exactly as accepted: the
lift is byte-identical and no accepted component's participant verdict moves.
"""

from __future__ import annotations

import dataclasses
import hashlib
from functools import cache
from typing import Any

import pytest

from afterworlds.ingestion.mechanical import representation as rep
from afterworlds.ingestion.mechanical.oracle import (
    COMMITTED_ORACLE_DIR,
    AcceptedInputs,
    load_accepted_inputs,
)
from afterworlds.ingestion.mechanical.schema_lift import (
    SCHEMA_42_HASH,
    SCHEMA_42_VERSION,
    SCHEMA_43_HASH,
    SCHEMA_43_VERSION,
    SchemaLiftError,
    accepted_schema_contracts,
    lift_accepted_inputs,
    lift_for,
    schema_binding_violations,
    verify_lift,
)

C30 = COMMITTED_ORACLE_DIR / "srd-5-2-1-corpus-8781d4e0-a3b-c30.json"
C30_SHA = "b3f831e140b9fbfb6324bf2d0507313490f7135f147e7a8b89bc12e07817a848"  # noqa: E501  # pragma: allowlist secret
KIND = rep.ApplicabilityKind.ENDS_TURN_IN_OCCUPIED_SPACE
KEY = ("play.combat", "ending_in_occupied_space")
A, S, P = rep.Applicability, rep.SizeComparison, rep.ParticipantRole
SIZES = tuple(rep.CreatureSize)


@cache
def c30() -> AcceptedInputs:
    assert hashlib.sha256(C30.read_bytes()).hexdigest() == C30_SHA
    return load_accepted_inputs(C30)


def trigger(**edit: Any) -> rep.Applicability:
    return A(kind=KIND, **edit)


def exception(**arm: Any) -> rep.Applicability:
    """The reviewed C31 exception: *"unless you are Tiny or are of a larger
    size than the other creature"*."""
    larger = {
        "measured": P.SUBJECT,
        "relation": rep.SizeRelation.LARGER,
        "at_least": 1,
        "reference": P.COUNTERPART,
        **arm,
    }
    return A(
        kind=rep.ApplicabilityKind.SIZE_COMPARISON,
        negated=True,
        any_of=(S(measured=P.SUBJECT, category=rep.CreatureSize.TINY), S(**larger)),
    )


def prone() -> rep.ComponentDraft:
    (x,) = [
        x
        for x in c30().oracle.representation.components
        if (x.record_key, x.semantic_key) == KEY
    ]
    return x


def c31_component() -> rep.ComponentDraft:
    comp = prone()
    (fact,) = comp.facts
    return dataclasses.replace(
        comp,
        applies_when=trigger(),
        fact_qualifiers=(rep.FactQualifier(rep.fact_key(fact), exception()),),
    )


def participants(
    applies: rep.Applicability | None,
    qualifier_aw: rep.Applicability,
    option: bool = False,
) -> list[str]:
    (fact,) = prone().facts
    q = rep.FactQualifier(
        fact_key=rep.fact_key(fact),
        applies_when=qualifier_aw,
        option_key="arm" if option else "",
    )
    if option:
        opts = (
            rep.ComponentOption("arm", facts=(fact,), applies_when=applies),
            rep.ComponentOption("other", facts=(fact,)),
        )
        return rep.component_participant_violations((), opts, None, "t", (q,))
    return rep.component_participant_violations((fact,), (), applies, "t", (q,))


# --- the contract -----------------------------------------------------------


def test_the_build_implements_schema_43_and_still_recognizes_42() -> None:
    assert rep.REPRESENTATION_SCHEMA_VERSION == SCHEMA_43_VERSION
    assert rep.representation_schema_hash() == SCHEMA_43_HASH
    assert (SCHEMA_42_VERSION, SCHEMA_42_HASH) in accepted_schema_contracts()


def test_admission_is_the_one_member_and_it_carries_no_field() -> None:
    assert frozenset({("ApplicabilityKind", KIND.value)}) == rep._SCHEMA_43_MEMBER_INDEX
    assert rep.post_schema_3_violations(trigger(), SCHEMA_42_VERSION)
    assert rep.post_schema_3_violations(trigger(), SCHEMA_43_VERSION) == []
    assert rep.applicability_violations(trigger()) == []
    assert rep.applicability_violations(trigger(value=1))


def test_the_new_manifest_row_names_its_whole_vocabulary() -> None:
    (row,) = [r for r in rep.introduction_manifest() if r["name"] == KIND.value]
    assert row["introduced_in"] == SCHEMA_43_VERSION
    assert row["vocabulary"] == sorted(m.value for m in rep.ApplicabilityKind)


# --- counterpart establishment: exactly the approved widening ----------------


def test_the_kind_establishes_the_counterpart_at_component_scope() -> None:
    assert participants(trigger(), exception()) == []


@pytest.mark.parametrize(
    "applies",
    [
        None,
        trigger(negated=True),
        A(kind=rep.ApplicabilityKind.PHASE, phase=rep.Phase.WHILE_ACTIVE),
        # Establishment reads the scope's own top level only: a disjunction
        # holding the trigger establishes nothing (fail closed).
        A(
            kind=rep.ApplicabilityKind.ANY_OF,
            any_of_terms=(
                trigger(),
                A(kind=rep.ApplicabilityKind.PHASE, phase=rep.Phase.WHILE_ACTIVE),
            ),
        ),
    ],
    ids=["absent", "negated", "another_kind", "inside_any_of"],
)
def test_without_the_trigger_a_counterpart_comparison_is_refused(
    applies: rep.Applicability | None,
) -> None:
    # Each scope condition is itself well-formed: only establishment refuses.
    assert applies is None or rep.applicability_violations(applies) == []
    found = participants(applies, exception())
    assert found and all("names the counterpart, but nothing" in x for x in found)


def test_an_options_trigger_establishes_for_that_option_only() -> None:
    assert participants(trigger(), exception(), option=True) == []
    (fact,) = prone().facts
    q = rep.FactQualifier(rep.fact_key(fact), exception(), "other")
    opts = (
        rep.ComponentOption("arm", facts=(fact,), applies_when=trigger()),
        rep.ComponentOption("other", facts=(fact,)),
    )
    found = rep.component_participant_violations((), opts, None, "t", (q,))
    assert found and "option other" in found[0]


def test_the_fact_set_is_not_widened() -> None:
    """The decision widens establishment through this one applicability kind;
    the establishing fact set (attack/target would join it) is unchanged."""
    assert (rep.MovementTransportFact,) == rep._COUNTERPART_ESTABLISHING_FACTS


# --- C30 preserved -----------------------------------------------------------


def test_no_accepted_c30_component_changes_its_participant_verdict() -> None:
    comps = c30().oracle.representation.components
    assert all(
        rep.component_participant_violations(
            x.facts, x.options, x.applies_when, "t", x.fact_qualifiers
        )
        == []
        for x in comps
    )
    assert not any(
        rep._applicability_establishes_counterpart(aw)
        for x in comps
        for aw in (x.applies_when, *(o.applies_when for o in x.options))
    )


def test_c30_crosses_the_one_lift_byte_identical() -> None:
    lift = lift_for(
        (SCHEMA_42_VERSION, SCHEMA_42_HASH), (SCHEMA_43_VERSION, SCHEMA_43_HASH)
    )
    assert lift.lift_id == "5d-lift-schema-42-to-43"
    r30 = c30().oracle.representation
    assert verify_lift(lift, r30).to_hash == SCHEMA_43_HASH
    assert schema_binding_violations(r30, (SCHEMA_42_VERSION, SCHEMA_42_HASH)) == []
    lifted, records = lift_accepted_inputs(c30(), (SCHEMA_43_VERSION, SCHEMA_43_HASH))
    assert lifted.oracle.representation is r30
    assert [x.lift_id for x in records] == ["5d-lift-schema-42-to-43"]
    with pytest.raises(SchemaLiftError):
        lift_for(
            (SCHEMA_43_VERSION, SCHEMA_43_HASH), (SCHEMA_42_VERSION, SCHEMA_42_HASH)
        )


def test_c30_states_neither_the_trigger_nor_the_exception() -> None:
    comp = prone()
    assert comp.applies_when is None and comp.fact_qualifiers == ()
    (fact,) = comp.facts
    assert isinstance(fact, rep.ConditionEffectFact)
    assert fact.condition is rep.ConditionKind.PRONE


# --- the C31 component -------------------------------------------------------


def test_the_c31_component_is_legal_under_43_only() -> None:
    comp, new = prone(), c31_component()
    r30 = c30().oracle.representation
    draft = dataclasses.replace(
        r30, components=tuple(new if x == comp else x for x in r30.components)
    )
    assert schema_binding_violations(draft, (SCHEMA_43_VERSION, SCHEMA_43_HASH)) == []
    under_42 = schema_binding_violations(draft, (SCHEMA_42_VERSION, SCHEMA_42_HASH))
    assert under_42 and all(KIND.value in x for x in under_42)


def test_the_c31_edit_moves_no_fact_key() -> None:
    """Fingerprints hash fact keys, not applicability: the edit leaves every
    one the component has (and the component's handling and reasons) as C30."""
    comp, new = prone(), c31_component()
    assert [rep.fact_key(f) for f in new.facts] == [rep.fact_key(f) for f in comp.facts]
    assert (new.handling, new.prose_retention_reason_code) == (
        comp.handling,
        comp.prose_retention_reason_code,
    )


def _arm_holds(
    arm: rep.SizeComparison, mine: rep.CreatureSize, theirs: rep.CreatureSize
) -> bool:
    """Only the two arm shapes the exception states; anything else fails."""
    assert arm.measured is P.SUBJECT
    if arm.relation is None:
        assert arm.reference is None and arm.category is not None
        return mine is arm.category
    assert arm.reference is P.COUNTERPART and arm.relation is rep.SizeRelation.LARGER
    assert arm.at_least is not None and arm.at_most is None
    return SIZES.index(mine) - SIZES.index(theirs) >= arm.at_least


@pytest.mark.parametrize("theirs", SIZES)
@pytest.mark.parametrize("mine", SIZES)
def test_the_qualifier_means_the_sentence(
    mine: rep.CreatureSize, theirs: rep.CreatureSize
) -> None:
    """Prone unless the subject is Tiny or of a larger size than the other
    creature, over every pair: read off the stored qualifier, not a copy."""
    new = c31_component()
    (fact,) = new.facts
    q = new.qualifier_for(fact)
    assert q is not None and q.kind is rep.ApplicabilityKind.SIZE_COMPARISON
    applies = any(_arm_holds(a, mine, theirs) for a in q.any_of) != q.negated
    srd = not (mine is rep.CreatureSize.TINY or SIZES.index(mine) > SIZES.index(theirs))
    assert applies is srd


def test_the_size_order_is_tiny_to_gargantuan() -> None:
    assert [s.value for s in SIZES] == [
        "tiny",
        "small",
        "medium",
        "large",
        "huge",
        "gargantuan",
    ]


@pytest.mark.parametrize(
    ("arm", "needle"),
    [
        ({"at_least": 0}, "compares nothing"),
        ({"reference": None}, "names no reference participant"),
    ],
)
def test_a_malformed_larger_arm_is_refused(arm: dict[str, Any], needle: str) -> None:
    found = rep.applicability_violations(exception(**arm))
    assert any(needle in x for x in found), found
