"""CRD Issue 15d C31 -- focused tests of schema 43 (``ends_turn_in_occupied_space``)
and the C30 -> 43 lift, against a sandbox built fresh at import by
``sandbox.py``: export(5d59a8f5, git blobs only) + the pinned
``schema43.patch``, never ``src`` and never a pre-existing directory.

REVIEW MATERIAL ONLY. From the checkout root:

    venv/Scripts/python.exe -I -m pytest -c review-15d-m2/native-c31/tests/pytest.ini \
        review-15d-m2/native-c31/tests/test_schema43.py
"""

from __future__ import annotations

import atexit
import dataclasses
import hashlib
import importlib.util
import shutil
import sys
import tempfile
from functools import cache
from pathlib import Path
from typing import Any

import pytest

HERE = Path(__file__).resolve().parent
assert "afterworlds" not in sys.modules, "afterworlds was imported before the sandbox"
_spec = importlib.util.spec_from_file_location(
    "c31_sandbox", HERE.parent / "sandbox.py"
)
assert _spec and _spec.loader
_sandbox = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_sandbox)
_TMP = Path(tempfile.mkdtemp(prefix="c31-sandbox-"))
atexit.register(shutil.rmtree, _TMP, True)
SANDBOX = _TMP / "src"
#: build() refuses unless exactly the three patched files differ from REV,
#: each at its pinned digest.
SANDBOX_PROOF = _sandbox.build(SANDBOX)
sys.path.insert(0, str(SANDBOX))

import afterworlds  # noqa: E402
from afterworlds.ingestion.mechanical import representation as rep  # noqa: E402
from afterworlds.ingestion.mechanical.oracle import (  # noqa: E402
    COMMITTED_ORACLE_DIR,
    load_accepted_inputs,
)
from afterworlds.ingestion.mechanical.schema_lift import (  # noqa: E402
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

assert Path(afterworlds.__file__).resolve().is_relative_to(SANDBOX)

C30 = COMMITTED_ORACLE_DIR / "srd-5-2-1-corpus-8781d4e0-a3b-c30.json"
C30_SHA = "b3f831e140b9fbfb6324bf2d0507313490f7135f147e7a8b89bc12e07817a848"  # noqa: E501  # pragma: allowlist secret
SCHEMA_42 = "3bc009ebe28bacb13d452862ca18b984b3e22e308d0a796671fb2cbbc573d177"  # noqa: E501  # pragma: allowlist secret
SCHEMA_43 = "8c448039678479f9790a9a3170cbc611a6dd44ca9c152c18dd0ff7aaa9d8ba77"  # noqa: E501  # pragma: allowlist secret
KIND = rep.ApplicabilityKind.ENDS_TURN_IN_OCCUPIED_SPACE
KEY = ("play.combat", "ending_in_occupied_space")
A, S, P = rep.Applicability, rep.SizeComparison, rep.ParticipantRole


@cache
def c30() -> Any:
    assert hashlib.sha256(C30.read_bytes()).hexdigest() == C30_SHA
    return load_accepted_inputs(C30)


def trigger(**edit: Any) -> Any:
    return A(kind=KIND, **edit)


def exception(**arm: Any) -> Any:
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


def prone() -> Any:
    (x,) = [
        x
        for x in c30().oracle.representation.components
        if (x.record_key, x.semantic_key) == KEY
    ]
    return x


def participants(applies: Any, qualifier_aw: Any, option: bool = False) -> list[str]:
    comp = prone()
    (fact,) = comp.facts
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


def test_the_build_implements_schema_43_at_its_pin() -> None:
    assert rep.REPRESENTATION_SCHEMA_VERSION == SCHEMA_43_VERSION
    assert rep.representation_schema_hash() == SCHEMA_43_HASH == SCHEMA_43
    assert SCHEMA_42_HASH == SCHEMA_42
    assert (SCHEMA_42_VERSION, SCHEMA_42_HASH) in accepted_schema_contracts()


def test_no_vocabulary_member_row_is_rendered_without_its_closure() -> None:
    """The CI shard-5 detector, verbatim, against schema 43."""
    members = [
        row for row in rep.introduction_manifest() if row["kind"] == "vocabulary_member"
    ]
    assert members
    assert all(row["vocabulary"] for row in members), [
        row["name"] for row in members if not row["vocabulary"]
    ]


def test_the_new_row_names_the_whole_live_vocabulary() -> None:
    (row,) = [r for r in rep.introduction_manifest() if r["name"] == KIND.value]
    assert row["introduced_in"] == rep.SCHEMA_43 == SCHEMA_43_VERSION
    assert row["vocabulary"] == sorted(m.value for m in rep.ApplicabilityKind)
    rows = [
        r
        for r in rep._introductions()
        if r.kind == "vocabulary_member" and r.introduced_in == rep.SCHEMA_43
    ]
    assert [(r.owner, r.name) for r in rows] == [("ApplicabilityKind", KIND.value)]


def test_admission_is_the_one_member() -> None:
    assert frozenset({("ApplicabilityKind", KIND.value)}) == rep._SCHEMA_43_MEMBER_INDEX
    assert ("ApplicabilityKind", KIND.value) not in rep._SCHEMA_40_MEMBER_INDEX
    assert rep.post_schema_3_violations(trigger(), SCHEMA_42_VERSION)
    assert rep.post_schema_3_violations(trigger(), SCHEMA_43_VERSION) == []
    assert rep._APPLICABILITY_FIELDS[KIND] == frozenset()


def test_the_kind_carries_no_field() -> None:
    assert rep.applicability_violations(trigger()) == []
    assert rep.applicability_violations(trigger(value=1))


def test_the_kind_establishes_the_counterpart() -> None:
    assert participants(trigger(), exception()) == []


@pytest.mark.parametrize(
    "applies",
    [
        None,
        trigger(negated=True),
        A(kind=rep.ApplicabilityKind.PHASE, phase=rep.Phase.WHILE_ACTIVE),
    ],
    ids=["absent", "negated", "another_kind"],
)
def test_without_the_kind_a_counterpart_comparison_is_refused(applies: Any) -> None:
    found = participants(applies, exception())
    assert found and all("names the counterpart, but nothing" in x for x in found)


def test_an_option_arms_kind_establishes_for_that_arm_only() -> None:
    assert participants(trigger(), exception(), option=True) == []
    comp = prone()
    (fact,) = comp.facts
    q = rep.FactQualifier(rep.fact_key(fact), exception(), "other")
    opts = (
        rep.ComponentOption("arm", facts=(fact,), applies_when=trigger()),
        rep.ComponentOption("other", facts=(fact,)),
    )
    found = rep.component_participant_violations((), opts, None, "t", (q,))
    assert found and "option other" in found[0]


def test_no_accepted_component_changes_its_participant_verdict() -> None:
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


def test_the_lift_is_registered_and_proves_c30_byte_identical() -> None:
    lift = lift_for(
        (SCHEMA_42_VERSION, SCHEMA_42_HASH), (SCHEMA_43_VERSION, SCHEMA_43_HASH)
    )
    assert lift.lift_id == "5d-lift-schema-42-to-43"
    record = verify_lift(lift, c30().oracle.representation)
    assert record.to_hash == SCHEMA_43_HASH
    r30 = c30().oracle.representation
    assert schema_binding_violations(r30, (SCHEMA_42_VERSION, SCHEMA_42_HASH)) == []
    assert schema_binding_violations(r30, (SCHEMA_43_VERSION, SCHEMA_43_HASH)) == []
    lifted, records = lift_accepted_inputs(c30(), (SCHEMA_43_VERSION, SCHEMA_43_HASH))
    assert lifted.oracle.representation is r30
    assert [x.lift_id for x in records] == ["5d-lift-schema-42-to-43"]
    with pytest.raises(SchemaLiftError):
        lift_for(
            (SCHEMA_43_VERSION, SCHEMA_43_HASH), (SCHEMA_42_VERSION, SCHEMA_42_HASH)
        )


def test_the_c31_component_is_legal_under_43_only() -> None:
    comp = prone()
    (fact,) = comp.facts
    new = dataclasses.replace(
        comp,
        applies_when=trigger(),
        fact_qualifiers=(rep.FactQualifier(rep.fact_key(fact), exception()),),
    )
    r30 = c30().oracle.representation
    draft = dataclasses.replace(
        r30,
        components=tuple(new if x == comp else x for x in r30.components),
    )
    assert schema_binding_violations(draft, (SCHEMA_43_VERSION, SCHEMA_43_HASH)) == []
    under_42 = schema_binding_violations(draft, (SCHEMA_42_VERSION, SCHEMA_42_HASH))
    assert under_42 and all(KIND.value in x for x in under_42)
    assert new.qualifier_for(fact) == exception()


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
