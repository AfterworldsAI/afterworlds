"""CRD Issue 15d C29 -- focused tests of schema 41 and the printed-senses
candidate, run against a sandbox built fresh at import by the builder's
``sandbox.py``: export(ec968d34, git blobs only) + the pinned ``schema41.patch``,
never ``src`` and never a pre-existing scratch directory.

REVIEW MATERIAL ONLY. From the checkout root (a clean checkout is enough):

    venv/Scripts/python.exe -I -m pytest -c review-15d-m2/native-c29/tests/pytest.ini \
        review-15d-m2/native-c29/tests/test_schema41.py

The base is recorded C28 as committed in ec968d34, read from that sandbox.
"""

from __future__ import annotations

import atexit
import dataclasses
import importlib.util
import json
import shutil
import sys
import tempfile
from functools import cache
from pathlib import Path
from typing import Any

import pytest

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
assert "afterworlds" not in sys.modules, "afterworlds was imported before the sandbox"
_spec = importlib.util.spec_from_file_location(
    "c29_sandbox", HERE.parent / "sandbox.py"
)
assert _spec and _spec.loader
_sandbox = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_sandbox)
_TMP = Path(tempfile.mkdtemp(prefix="c29-sandbox-"))
atexit.register(shutil.rmtree, _TMP, True)
SANDBOX = _TMP / "src"
#: build() refuses unless exactly the three patched files differ from REV,
#: each at its pinned digest.
SANDBOX_PROOF = _sandbox.build(SANDBOX)
sys.path.insert(0, str(SANDBOX))

import afterworlds  # noqa: E402
from afterworlds.ingestion.mechanical.models import ComponentHandling  # noqa: E402
from afterworlds.ingestion.mechanical.oracle import load_oracle  # noqa: E402
from afterworlds.ingestion.mechanical.representation import (  # noqa: E402
    REPRESENTATION_SCHEMA_VERSION,
    MalformedFactPayloadError,
    Sense,
    SensoryCapabilityFact,
    fact_from_payload,
    fact_invariant_violations,
    fact_key,
    fact_payload,
    introduction_manifest,
    post_schema_3_violations,
    representation_schema_hash,
)
from afterworlds.ingestion.mechanical.schema_lift import (  # noqa: E402
    SCHEMA_40_HASH,
    SCHEMA_40_VERSION,
    SCHEMA_41_HASH,
    SCHEMA_41_VERSION,
    lift_for,
    verify_lift,
)
from afterworlds.ingestion.mechanical.validation import (  # noqa: E402
    _validate_components,
    _validate_feature_effects,
)

assert Path(afterworlds.__file__).resolve().is_relative_to(SANDBOX)

#: Recorded C28 (344bb8a8..., ec968d34), as exported into the sandbox.
PREVIEW = SANDBOX / (
    "afterworlds/ingestion/mechanical/oracles/srd-5-2-1-corpus-8781d4e0-a3b-c28.json"
)
RECORDED_C28_SHA = "344bb8a83546b4188e4e5997194f46b738f96b30251927c3125a8213ae15aca6"  # noqa: E501  # pragma: allowlist secret
CANDIDATE = json.loads((HERE.parent / "candidate/c29.json").read_text("utf-8"))
LEADS = json.loads((HERE.parent / "candidate/span_leads.json").read_text("utf-8"))
PASSIVE = json.loads(
    (HERE.parent / "candidate/passive_perception.json").read_text("utf-8")
)
#: The tracked copy of frozen inc13's c28.json (same bytes, 8f67d580...).
C28 = json.loads(
    (REPO / "review-15d-m2/native-c28/candidate/c28.json").read_text("utf-8")
)
EXCEPTIONS = {
    f"monsters-A-Z.md:{n}" for n in (1155, 1317, 2414, 3529, 9668, 9922, 10605)
}
#: Pinned so a grant silently lost from the derivation fails here too.
EXPECTED = {"facts": 309, "components": 257, "lines": 336, "passive_only": 79}
BY_SENSE = {"blindsight": 82, "darkvision": 204, "tremorsense": 6, "truesight": 17}


@cache
def base() -> Any:
    return load_oracle(PREVIEW).representation


def grant(sense: str, **more: Any) -> dict[str, Any]:
    return {
        "family": "sensory_capability",
        "sense": sense,
        "can_perceive": True,
        "range_feet": 60,
        **more,
    }


def with_c29(draft: Any) -> Any:
    adds: dict[tuple[str, str], list[Any]] = {}
    for f in CANDIDATE["facts"]:
        adds.setdefault((f["record_key"], f["component_key"]), []).append(
            fact_from_payload(f["fact"])
        )

    def change(c: Any) -> Any:
        key = (c.record_key, c.semantic_key)
        if key not in adds:
            return c
        assert c.handling is ComponentHandling.MIXED, key
        return dataclasses.replace(c, facts=(*c.facts, *adds[key]))

    return dataclasses.replace(
        draft, components=tuple(change(c) for c in draft.components)
    )


# -- identity, lift and key preservation ------------------------------------


def test_schema_41_identity_and_lift() -> None:
    assert REPRESENTATION_SCHEMA_VERSION == SCHEMA_41_VERSION
    assert representation_schema_hash() == SCHEMA_41_HASH
    lift = lift_for(
        (SCHEMA_40_VERSION, SCHEMA_40_HASH), (SCHEMA_41_VERSION, SCHEMA_41_HASH)
    )
    assert lift.lift_id == "5d-lift-schema-40-to-41"


def test_sandbox_is_ec968d34_plus_schema41_only() -> None:
    import hashlib

    assert SANDBOX_PROOF["rev"] == "ec968d34fd33b95de1664fe73dbec57a35af7216"
    assert SANDBOX_PROOF["patch_sha256"] == (
        "9470c90e5c3420bf7dd2d5bcb2bd0772d8162855784827fa0d4dfe726ca7272b"
    )
    assert SANDBOX_PROOF["differing_from_rev"] == sorted(_sandbox.FILES)
    assert hashlib.sha256(PREVIEW.read_bytes()).hexdigest() == RECORDED_C28_SHA


def test_c28_preview_lifts_with_every_key_unchanged() -> None:
    """verify_lift proves every payload, fact key and provenance coordinate
    of the recorded C28 release byte-identical under 40 and 41."""
    lift = lift_for(
        (SCHEMA_40_VERSION, SCHEMA_40_HASH), (SCHEMA_41_VERSION, SCHEMA_41_HASH)
    )
    assert verify_lift(lift, base()).lift_id == "5d-lift-schema-40-to-41"


def test_manifest_introduces_exactly_two_members_in_41() -> None:
    rows = [
        r for r in introduction_manifest() if r["introduced_in"] == SCHEMA_41_VERSION
    ]
    assert sorted((r["kind"], r["name"]) for r in rows) == [
        ("vocabulary_member", "blindsight"),
        ("vocabulary_member", "truesight"),
    ]


def test_accepted_sense_grants_keep_their_bytes_and_keys() -> None:
    """C28's six species Darkvision grants and every C27 Blinded/Deafened
    removal serialize without the new key and keep their fact key."""
    raw = json.loads(PREVIEW.read_text("utf-8"))["representation"]["components"]
    seen = 0
    for c in raw:
        for f in c["facts"]:
            if f["family"] == "sensory_capability":
                fact = fact_from_payload(f)
                assert fact_payload(fact) == f
                assert "unimpeded_by_magical_darkness" not in fact_payload(fact)
                assert not post_schema_3_violations(fact, SCHEMA_40_VERSION)
                seen += 1
    assert seen >= 8
    old = SensoryCapabilityFact(
        sense=Sense.DARKVISION, can_perceive=True, range_feet=60
    )
    assert fact_key(old) == fact_key(
        dataclasses.replace(old, unimpeded_by_magical_darkness=False)
    )
    assert fact_key(old) != fact_key(
        dataclasses.replace(old, unimpeded_by_magical_darkness=True)
    )


# -- the candidate ----------------------------------------------------------


def test_candidate_counts_are_pinned() -> None:
    comps = {(f["record_key"], f["component_key"]) for f in CANDIDATE["facts"]}
    assert len(CANDIDATE["facts"]) == EXPECTED["facts"]
    assert len(comps) == EXPECTED["components"]
    assert CANDIDATE["counts"]["by_sense"] == BY_SENSE
    assert CANDIDATE["counts"]["senses_lines"] == EXPECTED["lines"]
    assert CANDIDATE["counts"]["passive_only_lines"] == EXPECTED["passive_only"]
    assert CANDIDATE["schema_delta"]["new_families"] == []


def test_candidate_round_trips_and_needs_41_only_where_new() -> None:
    for row in CANDIDATE["facts"]:
        fact = fact_from_payload(row["fact"])
        assert fact_payload(fact) == row["fact"], row
        assert not fact_invariant_violations(fact), row
        assert not post_schema_3_violations(fact, SCHEMA_41_VERSION), row
        new = row["fact"]["sense"] in ("blindsight", "truesight") or bool(
            row["fact"].get("unimpeded_by_magical_darkness")
        )
        assert bool(post_schema_3_violations(fact, SCHEMA_40_VERSION)) == new, row


def test_whole_release_holds_with_every_grant() -> None:
    """Recorded C28 plus all 309 grants passes the component and
    feature-effect validators: each header component stays mixed."""
    draft = with_c29(base())
    assert _validate_components(draft) == []
    assert _validate_feature_effects(draft) == []


def test_replay_keeps_every_grant_and_the_exception() -> None:
    """Projection's canonical payload, the oracle loader and persistence's row
    path (``fact_payload`` out, ``fact_from_payload`` with the stored family
    back) keep all 309 grants; the 7 exceptions keep their key and the other
    302 omit it."""
    from afterworlds.ingestion.mechanical.oracle import _representation
    from afterworlds.ingestion.mechanical.projection import representation_payload

    draft = with_c29(base())
    payload = json.loads(json.dumps(representation_payload(draft)))
    rebuilt = _representation(payload)
    assert representation_payload(rebuilt) == representation_payload(draft)
    by = {(c["record_key"], c["semantic_key"]): c for c in payload["components"]}
    with_key = without_key = 0
    for row in CANDIDATE["facts"]:
        emitted = [
            f
            for f in by[(row["record_key"], row["component_key"])]["facts"]
            if f == row["fact"]
        ]
        assert len(emitted) == 1, row
        if "unimpeded_by_magical_darkness" in emitted[0]:
            with_key += 1
        else:
            without_key += 1
        stored = json.loads(json.dumps(fact_payload(fact_from_payload(row["fact"]))))
        again = fact_from_payload(stored, declared_family="sensory_capability")
        assert fact_payload(again) == row["fact"]
    assert (with_key, without_key) == (7, 302)


def test_every_lead_is_its_own_span_and_clause() -> None:
    assert LEADS["candidate_sha256"]
    assert len(LEADS["leads"]) == len(CANDIDATE["facts"]) and not LEADS["missing"]
    for fact, lead in zip(CANDIDATE["facts"], LEADS["leads"], strict=True):
        assert lead["component"] == f"{fact['record_key']}/{fact['component_key']}"
        (clause,) = lead["clauses"]
        assert (clause["clause"], clause["line"]) == (
            fact["source"]["clause"],
            fact["source"]["line"],
        )
        assert lead["spans"] == [clause["span_id"]]
    # Every Senses line is led, passive-only ones too, each to one span.
    lines = PASSIVE["lines"]
    assert len(lines) == EXPECTED["lines"] and all(p["senses_span"] for p in lines)


def test_passive_perception_is_derived_with_no_discrepancy() -> None:
    lines = PASSIVE["lines"]
    assert not PASSIVE["mismatches"]
    assert all(p["printed"] == p["derived"] for p in lines)
    assert {p["from"] for p in lines} == {
        "creature_skills.perception",
        "creature_ability_score.wisdom",
    }
    assert not any("passive" in json.dumps(f["fact"]) for f in CANDIDATE["facts"])


def test_the_c27_reading_is_corrected() -> None:
    text = CANDIDATE["readings_to_check"]["c27_reading_stat_block_senses_corrected"]
    assert "stat_block_senses_format_only" in text and "Passive Perception only" in text
    reviewed = json.loads((HERE.parent / "candidate/reviewed.json").read_text("utf-8"))
    assert reviewed["readings_to_check"] == CANDIDATE["readings_to_check"]
    assert reviewed["accepted_proposals"] == CANDIDATE["accepted_proposals"]
    # C28's builder reads these keys directly; each is present and empty.
    for key in ("determinations", "rulings"):
        assert CANDIDATE[key] == {}
    for key in (
        "facts_added_to_structured",
        "handling_moves",
        "left_prose_bound_added",
    ):
        assert CANDIDATE[key] == []


# -- negatives: every sense ---------------------------------------------------


@pytest.mark.parametrize(
    "sense", ["blindsight", "darkvision", "tremorsense", "truesight"]
)
def test_each_sense_refuses_a_bad_grant(sense: str) -> None:
    ok = fact_from_payload(grant(sense))
    assert not fact_invariant_violations(ok)
    # A removal states no range; a range is a distance.
    assert fact_invariant_violations(
        SensoryCapabilityFact(sense=Sense(sense), can_perceive=False, range_feet=60)
    )
    assert fact_invariant_violations(
        SensoryCapabilityFact(sense=Sense(sense), can_perceive=True, range_feet=0)
    )
    # A missing or extra key is refused, never defaulted or dropped.
    for bad in (
        {k: v for k, v in grant(sense).items() if k != "range_feet"},
        {**grant(sense), "passive_perception": 12},
    ):
        with pytest.raises(MalformedFactPayloadError):
            fact_from_payload(bad)


@pytest.mark.parametrize(
    ("sense", "needs_41"),
    [
        ("blindsight", True),
        ("truesight", True),
        ("darkvision", False),
        ("tremorsense", False),
    ],
)
def test_each_sense_is_admitted_from_its_own_schema(sense: str, needs_41: bool) -> None:
    fact = fact_from_payload(grant(sense))
    assert not post_schema_3_violations(fact, SCHEMA_41_VERSION)
    found = post_schema_3_violations(fact, SCHEMA_40_VERSION)
    assert bool(found) == needs_41
    if needs_41:
        assert sense in found[0] and SCHEMA_41_VERSION in found[0]


def test_an_unprinted_sense_is_refused() -> None:
    for sense in ("telepathy", "Blindsight", "sight-plus"):
        with pytest.raises(MalformedFactPayloadError):
            fact_from_payload(grant(sense))


# -- negatives: the seven magical-Darkness exceptions -------------------------


def test_exactly_the_seven_printed_exceptions_carry_it() -> None:
    marked = {
        f"{f['source']['file']}:{f['source']['line']}"
        for f in CANDIDATE["facts"]
        if f["fact"].get("unimpeded_by_magical_darkness")
    }
    assert marked == EXCEPTIONS
    for f in CANDIDATE["facts"]:
        printed = "unimpeded by magical Darkness" in f["source"]["clause"]
        assert printed == bool(f["fact"].get("unimpeded_by_magical_darkness")), f
        if printed:
            assert f["fact"]["sense"] == "darkvision"


@pytest.mark.parametrize("sense", ["blindsight", "tremorsense", "truesight"])
def test_the_exception_is_refused_on_any_other_sense(sense: str) -> None:
    fact = fact_from_payload(grant(sense, unimpeded_by_magical_darkness=True))
    assert any("only a Darkvision grant" in v for v in fact_invariant_violations(fact))


def test_the_exception_is_refused_on_a_removal_and_under_40() -> None:
    removal = SensoryCapabilityFact(
        sense=Sense.DARKVISION,
        can_perceive=False,
        range_feet=None,
        unimpeded_by_magical_darkness=True,
    )
    assert fact_invariant_violations(removal)
    fact = fact_from_payload(grant("darkvision", unimpeded_by_magical_darkness=True))
    assert not fact_invariant_violations(fact)
    assert not post_schema_3_violations(fact, SCHEMA_41_VERSION)
    assert any(
        "unimpeded_by_magical_darkness" in v
        for v in post_schema_3_violations(fact, SCHEMA_40_VERSION)
    )
    with pytest.raises(MalformedFactPayloadError):
        fact_from_payload(grant("darkvision", unimpeded_by_magical_darkness="yes"))
    # False is the absence of the exception: omitted, same key.
    plain = fact_from_payload(grant("darkvision"))
    explicit_false = fact_from_payload(
        grant("darkvision", unimpeded_by_magical_darkness=False)
    )
    assert fact_payload(explicit_false) == grant("darkvision")
    assert fact_key(explicit_false) == fact_key(plain)


# -- negatives: Tremorsense is not sight ------------------------------------


def test_tremorsense_is_not_sight() -> None:
    rules = {
        f["fact"]["rule"]
        for f in C28["facts"]
        if f["record_key"] == "glossary.tremorsense"
    }
    assert {"not_a_form_of_sight", "cant_detect_in_air"} <= rules
    sight_rules = {
        f["fact"]["rule"]
        for f in C28["facts"]
        if f["record_key"]
        in ("glossary.darkvision", "glossary.blindsight", "glossary.truesight")
    }
    assert not any(r.startswith("sees") for r in rules) and all(
        r.startswith("sees") for r in sight_rules
    )
    tremor = [f for f in CANDIDATE["facts"] if f["fact"]["sense"] == "tremorsense"]
    assert len(tremor) == BY_SENSE["tremorsense"]
    for f in tremor:
        assert f["fact"]["sense"] != Sense.SIGHT.value
        assert "unimpeded_by_magical_darkness" not in f["fact"]
        assert f["source"]["clause"].startswith("Tremorsense ")
    reading = CANDIDATE["readings_to_check"]["tremorsense_is_not_sight"]
    assert "not_a_form_of_sight" in reading
