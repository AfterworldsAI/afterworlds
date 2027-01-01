"""CRD Issue 15d C30 -- focused tests of schema 42 (the manifest closure
correction) and the identity-only C29 -> C30 lift, run against a sandbox built
fresh at import by ``sandbox.py``: export(85a4f2f6, git blobs only) + the
pinned ``schema42.patch``, never ``src`` and never a pre-existing directory.

REVIEW MATERIAL ONLY. From the checkout root:

    venv/Scripts/python.exe -I -m pytest -c review-15d-m2/native-c30/tests/pytest.ini \
        review-15d-m2/native-c30/tests/test_schema42.py
"""

from __future__ import annotations

import atexit
import dataclasses
import hashlib
import importlib.util
import shutil
import sys
import tempfile
from enum import Enum
from functools import cache
from pathlib import Path
from typing import Any

import pytest

HERE = Path(__file__).resolve().parent
assert "afterworlds" not in sys.modules, "afterworlds was imported before the sandbox"
_spec = importlib.util.spec_from_file_location(
    "c30_sandbox", HERE.parent / "sandbox.py"
)
assert _spec and _spec.loader
_sandbox = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_sandbox)
_TMP = Path(tempfile.mkdtemp(prefix="c30-sandbox-"))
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
    candidate_from_accepted_inputs,
    load_accepted_inputs,
    oracle_identity,
    serialize_accepted_inputs,
)
from afterworlds.ingestion.mechanical.projection import (  # noqa: E402
    identify_projection,
    validate_schema_binding,
)
from afterworlds.ingestion.mechanical.schema_lift import (  # noqa: E402
    SCHEMA_40_HASH,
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

assert Path(afterworlds.__file__).resolve().is_relative_to(SANDBOX)

C29 = COMMITTED_ORACLE_DIR / "srd-5-2-1-corpus-8781d4e0-a3b-c29.json"
C29_SHA = "c9e8568306df99c6dc792ccdcaf6a16b99a5102a03bd1b172da01b8d345033f1"  # noqa: E501  # pragma: allowlist secret
#: Derived by build_c30_preview.py; a test failure here means C30 moved.
C30_SHA = "b3f831e140b9fbfb6324bf2d0507313490f7135f147e7a8b89bc12e07817a848"  # noqa: E501  # pragma: allowlist secret
C30_ORACLE_IDENTITY = "a4c018701674b18a748b12d7d93cc8fe9df72a0194b0428f13fbce3a775a01ba"  # noqa: E501  # pragma: allowlist secret
C30_PROJECTION = "47a65e5a-ddde-50d2-9429-46f00ee1d200"
C29_ORACLE_IDENTITY = "45dd60b7435451ac28a0b497bc5f7e581b6631937f55f1905aead1a454e82e3e"  # noqa: E501  # pragma: allowlist secret
C29_PROJECTION = "a79a4d5d-4490-53f1-8bd1-ae890ea198fa"
SCHEMA_42 = "3bc009ebe28bacb13d452862ca18b984b3e22e308d0a796671fb2cbbc573d177"  # noqa: E501  # pragma: allowlist secret


@cache
def c29() -> Any:
    assert hashlib.sha256(C29.read_bytes()).hexdigest() == C29_SHA
    return load_accepted_inputs(C29)


@cache
def c30() -> Any:
    lifted, records = lift_accepted_inputs(c29(), (SCHEMA_42_VERSION, SCHEMA_42_HASH))
    return dataclasses.replace(lifted, lifts=tuple(lifted.lifts) + records)


def test_the_build_implements_schema_42_at_its_pin() -> None:
    assert rep.REPRESENTATION_SCHEMA_VERSION == SCHEMA_42_VERSION
    assert rep.representation_schema_hash() == SCHEMA_42_HASH == SCHEMA_42


def test_earlier_pins_are_untouched() -> None:
    assert SCHEMA_41_HASH == (
        "6dd5c8e09ee746ad28869393c2671a42b2c93db4108d6c8a60d579a94448f7b7"  # pragma: allowlist secret  # noqa: E501
    )
    assert SCHEMA_40_HASH == (
        "c983d73c93968b987cd21553eb4e258d147e1f56745619f23f9fee658667fdbd"  # pragma: allowlist secret  # noqa: E501
    )
    assert (SCHEMA_41_VERSION, SCHEMA_41_HASH) in accepted_schema_contracts()


def test_no_vocabulary_member_row_is_rendered_without_its_closure() -> None:
    """The CI shard-5 detector, verbatim, against schema 42."""
    members = [
        row for row in rep.introduction_manifest() if row["kind"] == "vocabulary_member"
    ]
    assert members
    assert all(row["vocabulary"] for row in members), [
        row["name"] for row in members if not row["vocabulary"]
    ]


def test_every_schema_40_and_41_row_names_its_whole_live_vocabulary() -> None:
    rows = [
        (r, m)
        for r, m in zip(rep._introductions(), rep.introduction_manifest(), strict=True)
        if r.kind == "vocabulary_member"
        and r.introduced_in in (rep.SCHEMA_40, rep.SCHEMA_41)
    ]
    counts = {
        v: sum(r.introduced_in == v for r, _ in rows)
        for v in (rep.SCHEMA_40, rep.SCHEMA_41)
    }
    # 117 schema-40 rows: 111 were null under 40/41; the six on ObscurementState,
    # AllowanceScope and ApplicabilityKind already rendered (delta_check.py
    # proves those six unchanged).
    assert counts == {rep.SCHEMA_40: 117, rep.SCHEMA_41: 2}
    for r, m in rows:
        cls = getattr(rep, r.owner)
        assert issubclass(cls, Enum)
        assert m["vocabulary"] == sorted(x.value for x in cls), r
        assert r.name in m["vocabulary"]


def test_admission_is_unchanged() -> None:
    """The rendering table admits nothing: the member indexes are the mint's."""
    assert (
        frozenset(
            (v, m) for v, ms in rep._SCHEMA_40_VOCABULARY_MEMBERS.items() for m in ms
        )
        == rep._SCHEMA_40_MEMBER_INDEX
    )
    assert ("Sense", "blindsight") not in rep._SCHEMA_40_MEMBER_INDEX
    assert (
        frozenset({("Sense", "blindsight"), ("Sense", "truesight")})
        == rep._SCHEMA_41_MEMBER_INDEX
    )
    # The rendering names whole vocabularies; the index still admits only the
    # members each schema minted (Sense's pre-manifest sight is in neither).
    assert ("Sense", "sight") not in rep._SCHEMA_40_MEMBER_INDEX
    assert set(rep._SCHEMA_40_VOCABULARY_ALL["Sense"]) > {
        m for v, m in rep._SCHEMA_40_MEMBER_INDEX if v == "Sense"
    }


def test_the_lift_is_registered_and_proves_c29_byte_identical() -> None:
    lift = lift_for(
        (SCHEMA_41_VERSION, SCHEMA_41_HASH), (SCHEMA_42_VERSION, SCHEMA_42_HASH)
    )
    assert lift.lift_id == "5d-lift-schema-41-to-42"
    record = verify_lift(lift, c29().oracle.representation)
    assert record.to_hash == SCHEMA_42_HASH
    rep_41 = c29().oracle.representation
    assert schema_binding_violations(rep_41, (SCHEMA_41_VERSION, SCHEMA_41_HASH)) == []
    assert schema_binding_violations(rep_41, (SCHEMA_42_VERSION, SCHEMA_42_HASH)) == []


def test_c30_is_c29_redeclared_and_nothing_else() -> None:
    old, new = c29(), c30()
    assert new.oracle.representation is old.oracle.representation
    assert new.oracle.binding == old.oracle.binding
    assert new.schema_anchors == old.schema_anchors
    assert new.lifts[: len(old.lifts)] == old.lifts
    assert [x.lift_id for x in new.lifts[len(old.lifts) :]] == [
        "5d-lift-schema-41-to-42"
    ]
    assert (new.oracle.schema_version, new.oracle.schema_hash) == (
        SCHEMA_42_VERSION,
        SCHEMA_42_HASH,
    )
    assert new.classification() == old.classification()


def test_c30_identities_are_pinned_and_publishable() -> None:
    raw = serialize_accepted_inputs(c30())
    assert hashlib.sha256(raw).hexdigest() == C30_SHA
    assert oracle_identity(c30().oracle) == C30_ORACLE_IDENTITY
    assert oracle_identity(c29().oracle) == C29_ORACLE_IDENTITY
    cand = candidate_from_accepted_inputs(c30())
    assert str(identify_projection(cand).projection_uuid) == C30_PROJECTION
    assert validate_schema_binding(cand) == ()
    old = candidate_from_accepted_inputs(c29())
    assert str(identify_projection(old).projection_uuid) == C29_PROJECTION


def test_c30_cannot_be_relifted_or_lifted_backwards() -> None:
    same, records = lift_accepted_inputs(c30(), (SCHEMA_42_VERSION, SCHEMA_42_HASH))
    assert same is c30() and records == ()
    with pytest.raises(SchemaLiftError):
        lift_for(
            (SCHEMA_42_VERSION, SCHEMA_42_HASH), (SCHEMA_41_VERSION, SCHEMA_41_HASH)
        )
