"""The accepted completeness oracle — CRD Issue 5d, Decision 5.

Two things are proven here: that a committed oracle file is read strictly
enough to be authority, and that the oracle cannot be produced from the thing
it judges.
"""

from __future__ import annotations

import ast
import hashlib
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from afterworlds.ingestion.mechanical import oracle as oracle_module
from afterworlds.ingestion.mechanical.oracle import (
    COMMITTED_ORACLE_DIR,
    SUPERSEDED_ORACLE_SHA256,
    SUPERSEDED_RELEASE_VERSIONS,
    AcceptedOracle,
    OracleLoadError,
    _resolve_committed_oracle,
    committed_inputs_for,
    committed_oracle_for,
    derive_obligations,
    load_accepted_inputs,
    load_oracle,
    oracle_identity,
    oracle_payload,
    serialize_accepted_inputs,
)
from tests.ingestion.mechanical.conftest import (
    BOUNDED_ORACLE_PATH,
    PACKAGE_UUID,
    RELEASE_VERSION,
    accepted_oracle,
    json_array,
    json_object,
)


def _payload() -> dict[str, object]:
    return json_object(json.loads(BOUNDED_ORACLE_PATH.read_text(encoding="utf-8")))


def _write(tmp_path: Path, payload: object, name: str = "o.json") -> Path:
    path = tmp_path / name
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
# Self-attestation prevention
# ---------------------------------------------------------------------------


def test_oracle_module_cannot_reach_the_state_it_judges() -> None:
    """No import path from the oracle to persistence, the ORM, or the gate.

    The structural half of independence: an oracle that could read a persisted
    projection could be *derived* from one, and a later refactor that adds such
    an import would silently turn the completeness proof into self-attestation.
    This fails on the import, before anyone has to notice the semantics.
    """
    source = Path(oracle_module.__file__).read_text(encoding="utf-8")
    imported = {
        node.module or ""
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.ImportFrom)
    } | {
        alias.name
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Import)
        for alias in node.names
    }
    forbidden = ("sqlalchemy", "persistence", "raw_state", "gate", "publication", "orm")
    offending = sorted(m for m in imported if any(f in m for f in forbidden))
    assert offending == [], f"oracle must not import {offending}"


def test_the_committed_oracle_directory_holds_one_artifact_per_release() -> None:
    """Exactly one committed artifact, and it is reviewed content.

    This asserted an empty directory until the Owner accepted ``conditions-1``.
    What it protects is unchanged: nothing in ``src/`` writes here, so a file
    appearing without a reviewed acceptance action is a defect. The resolver
    refuses two artifacts claiming one release, so "one per release" is the
    invariant, not "one in total".
    """
    committed = sorted(p.name for p in COMMITTED_ORACLE_DIR.glob("*.json"))
    assert committed == [
        "srd-5-2-1-corpus-3fe24ff6-4e3.json",
        "srd-5-2-1-corpus-574662e9-0ef.json",
        "srd-5-2-1-corpus-8781d4e0-a3b-15b-c9.json",
        "srd-5-2-1-corpus-8781d4e0-a3b-15c-c7.json",
        "srd-5-2-1-corpus-8781d4e0-a3b-15c-c8.json",
        "srd-5-2-1-corpus-8781d4e0-a3b-15c.json",
        "srd-5-2-1-corpus-8781d4e0-a3b-c10.json",
        "srd-5-2-1-corpus-8781d4e0-a3b-c11.json",
        "srd-5-2-1-corpus-8781d4e0-a3b-c12.json",
        "srd-5-2-1-corpus-8781d4e0-a3b-c13.json",
        "srd-5-2-1-corpus-8781d4e0-a3b-c14.json",
        "srd-5-2-1-corpus-8781d4e0-a3b-c15.json",
        "srd-5-2-1-corpus-8781d4e0-a3b-c16.json",
        "srd-5-2-1-corpus-8781d4e0-a3b-c17.json",
        "srd-5-2-1-corpus-8781d4e0-a3b-c18.json",
        "srd-5-2-1-corpus-8781d4e0-a3b-c19.json",
        "srd-5-2-1-corpus-8781d4e0-a3b-c20.json",
        "srd-5-2-1-corpus-8781d4e0-a3b-c21.json",
        "srd-5-2-1-corpus-8781d4e0-a3b-c22.json",
        "srd-5-2-1-corpus-8781d4e0-a3b-c23.json",
        "srd-5-2-1-corpus-8781d4e0-a3b-c24.json",
        "srd-5-2-1-corpus-8781d4e0-a3b-c25.json",
        "srd-5-2-1-corpus-8781d4e0-a3b-c26.json",
        "srd-5-2-1-corpus-8781d4e0-a3b-c27.json",
        "srd-5-2-1-corpus-8781d4e0-a3b-c28.json",
        "srd-5-2-1-corpus-8781d4e0-a3b-c29.json",
        "srd-5-2-1-corpus-8781d4e0-a3b-c30.json",
        "srd-5-2-1-corpus-8781d4e0-a3b-c31.json",
        "srd-5-2-1-corpus-8781d4e0-a3b-g1.json",
        "srd-5-2-1-corpus-8781d4e0-a3b.json",
    ]
    releases = [
        (
            load_accepted_inputs(
                COMMITTED_ORACLE_DIR / name
            ).oracle.binding.package_uuid,
            load_accepted_inputs(
                COMMITTED_ORACLE_DIR / name
            ).oracle.binding.release_version,
        )
        for name in committed
        # A predecessor superseded by digest is evidence, not a claimant.
        if hashlib.sha256((COMMITTED_ORACLE_DIR / name).read_bytes()).hexdigest()
        not in SUPERSEDED_ORACLE_SHA256
    ]
    assert len(set(releases)) == len(releases), releases


def test_declared_policy_comes_from_the_file_not_current_code(tmp_path: Path) -> None:
    """A file declaring a different policy loads with *that* policy.

    Substituting the current constants here would let a policy change re-bless
    an oracle nobody re-reviewed. The gate is what rejects the mismatch; the
    loader's job is to report honestly what the file says.
    """
    payload = _payload()
    payload["semantic_policy_version"] = "5d-semantic-policy-0"
    loaded = load_oracle(_write(tmp_path, payload))
    assert loaded.policy_version == "5d-semantic-policy-0"


# ---------------------------------------------------------------------------
# Committed-file loading
# ---------------------------------------------------------------------------


def test_committed_file_states_the_accepted_authority() -> None:
    """The committed JSON and the accepted content are the same authority.

    Regenerate ``data/bounded_oracle.json`` when the fixture's accepted content
    or the frozen semantic policy changes — a policy change legitimately
    invalidates a committed oracle until it is re-accepted.
    """
    assert oracle_payload(load_oracle(BOUNDED_ORACLE_PATH)) == oracle_payload(
        accepted_oracle()
    )


def test_loaded_oracle_carries_every_accepted_element() -> None:
    loaded = load_oracle(BOUNDED_ORACLE_PATH)
    assert isinstance(loaded, AcceptedOracle)
    assert loaded.binding.package_uuid == PACKAGE_UUID
    assert len(loaded.spans) == 3
    assert len(loaded.representation.records) == 2
    assert len(loaded.representation.provenance) == 4
    assert {o.record_key for o in loaded.obligations} == {
        "spell:wish",
        "creature:wish-scoped-servant",
    }


@pytest.mark.parametrize(
    ("mutate", "fragment"),
    [
        (lambda p: p.pop("obligations"), "missing ['obligations']"),
        (lambda p: p.update(extra=1), "unexpected ['extra']"),
        (
            lambda p: p["spans"][0].update(disposition="mostly_substantive"),
            "not a declared SemanticDisposition",
        ),
        (
            lambda p: p["spans"][0].update(disposition=3),
            "expected a string SemanticDisposition",
        ),
        (
            lambda p: p["representation"]["records"][0].update(kind="artifact"),
            "not a declared RecordKind",
        ),
        (
            lambda p: p["representation"]["components"][0]["facts"][0].update(
                family="vibes"
            ),
            "not a member of the closed typed-fact union",
        ),
        (
            lambda p: p["representation"]["components"][0]["facts"][0].pop("level"),
            "missing ['level']",
        ),
        (
            lambda p: p["obligations"][0].update(
                structured_fact_families=["telepathy"]
            ),
            "not a declared FactFamily",
        ),
    ],
)
def test_a_malformed_oracle_is_rejected_not_defaulted(
    tmp_path: Path, mutate: Callable[[dict[str, object]], None], fragment: str
) -> None:
    """Every rejection is a raise, never a quietly narrower oracle.

    An oracle that silently dropped an unreadable element would be *weaker*
    authority than the one a reviewer accepted, and publication would be judged
    against the difference.
    """
    payload = _payload()
    mutate(payload)
    with pytest.raises(OracleLoadError) as exc:
        load_oracle(_write(tmp_path, payload))
    assert fragment in str(exc.value)


def test_unreadable_file_is_a_load_error(tmp_path: Path) -> None:
    path = tmp_path / "broken.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(OracleLoadError):
        load_oracle(path)


def test_review_state_is_not_a_field_a_file_may_set(tmp_path: Path) -> None:
    """A committed oracle is accepted authority by construction."""
    payload = _payload()
    json_object(json_array(payload["spans"])[0])["review_state"] = "proposed"
    with pytest.raises(OracleLoadError) as exc:
        load_oracle(_write(tmp_path, payload))
    assert "unexpected ['review_state']" in str(exc.value)


# ---------------------------------------------------------------------------
# Release resolution and identity
# ---------------------------------------------------------------------------


def test_release_with_no_committed_oracle_resolves_to_none(tmp_path: Path) -> None:
    assert _resolve_committed_oracle("other-pkg", "rel-9", tmp_path) is None


def test_committed_oracle_resolves_by_exact_release(tmp_path: Path) -> None:
    _write(tmp_path, _payload(), "bounded.json")
    resolved = _resolve_committed_oracle(PACKAGE_UUID, RELEASE_VERSION, tmp_path)
    assert resolved is not None
    assert resolved.binding.release_version == RELEASE_VERSION
    assert _resolve_committed_oracle(PACKAGE_UUID, "rel-other", tmp_path) is None


def test_two_oracles_for_one_release_is_rejected(tmp_path: Path) -> None:
    """Picking one would make publication depend on filesystem ordering."""
    _write(tmp_path, _payload(), "a.json")
    _write(tmp_path, _payload(), "b.json")
    with pytest.raises(OracleLoadError) as exc:
        _resolve_committed_oracle(PACKAGE_UUID, RELEASE_VERSION, tmp_path)
    assert "2 committed oracles" in str(exc.value)


#: The superseded releases, each still matched by its unchanged file.
SUPERSEDED = (
    ("67c81736-15fd-5e82-8523-e84922f0a7c6", "5.2.1-corpus.3fe24ff6-4e3"),
    ("ebdd9333-eeed-5df1-b3e1-8b97c2f65f80", "5.2.1-corpus.574662e9-0ef"),
)


def test_a_superseded_release_is_refused_although_its_file_matches() -> None:
    """A superseded file is historical evidence, never selectable authority.

    Refused rather than ``None`` because the file still matches its binding and
    every caller treats ``None`` as a releasable absence. The current release
    still resolves, to exactly its committed bytes.
    """
    assert {release for _, release in SUPERSEDED} == SUPERSEDED_RELEASE_VERSIONS
    for package_uuid, release_version in SUPERSEDED:
        stem = release_version.removeprefix("5.2.1-corpus.")
        on_disk = load_accepted_inputs(
            COMMITTED_ORACLE_DIR / f"srd-5-2-1-corpus-{stem}.json"
        ).oracle.binding
        assert (on_disk.package_uuid, on_disk.release_version) == (
            package_uuid,
            release_version,
        )
        for resolve in (committed_inputs_for, committed_oracle_for):
            with pytest.raises(OracleLoadError, match="is superseded"):
                resolve(package_uuid, release_version)
    current = committed_inputs_for(
        "1299484e-c72d-509b-bd8d-d0169ee1f8d2", "5.2.1-corpus.8781d4e0-a3b"
    )
    assert current is not None
    assert hashlib.sha256(serialize_accepted_inputs(current)).hexdigest() == (
        "5c662d2366256f7f76edd1243271fe5608e5c881668ceac5c34e349be8d35197"  # noqa: E501  # pragma: allowlist secret
    )


class _RehashedStr(str):
    """Equal to its plain value, but hashed differently: misses a frozenset."""

    def __hash__(self) -> int:
        return str.__hash__(self) ^ 1


def test_a_str_subclass_cannot_select_a_superseded_release() -> None:
    for package_uuid, release_version in SUPERSEDED:
        disguised = _RehashedStr(release_version)
        assert disguised not in SUPERSEDED_RELEASE_VERSIONS  # the bypass it tries
        for resolve in (committed_inputs_for, committed_oracle_for):
            with pytest.raises(OracleLoadError, match="is superseded"):
                resolve(_RehashedStr(package_uuid), disguised)
    with pytest.raises(TypeError):
        committed_inputs_for(SUPERSEDED[0][0], None)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# Primitive and container types at the JSON boundary
# ---------------------------------------------------------------------------
#
# Key and enum validation was already strict, but a value of the wrong *type*
# passed straight through: frozen dataclasses do not enforce annotations, so
# ``"char_start": "0"`` loaded fine and surfaced far away as an unclassified
# TypeError when the gate compared a string with an integer. Every malformed
# value must fail here, as OracleLoadError, naming where it was found.
#
# Type closure only. Whether spans partition their leaf gap-free is the semantic
# validator's judgement and is not restated at this boundary — negative offsets
# are rejected because they are outside the declared domain, not because of a
# second opinion about partition validity.


def _at(payload: dict[str, object], path: str, value: object) -> dict[str, object]:
    """Set a dotted/indexed *path* inside a payload, returning it."""
    target: Any = payload
    parts = path.split(".")
    for part in parts[:-1]:
        if part.endswith("]"):
            name, index = part[:-1].split("[")
            target = target[name][int(index)] if name else target[int(index)]
        else:
            target = target[part]
    target[parts[-1]] = value
    return payload


@pytest.mark.parametrize(
    ("path", "value"),
    [
        # Top-level containers supplied as the wrong shape.
        pytest.param("spans", "three", id="spans-as-string"),
        pytest.param("spans", {}, id="spans-as-object"),
        pytest.param("spans", None, id="spans-as-null"),
        pytest.param("obligations", "none", id="obligations-as-string"),
        pytest.param("representation.records", None, id="records-as-null"),
        pytest.param("representation.components", "c", id="components-as-string"),
        pytest.param("representation.prose_bindings", 0, id="bindings-as-number"),
        pytest.param("representation.relationships", {}, id="relationships-as-object"),
        pytest.param("representation.references", "r", id="references-as-string"),
        pytest.param("representation.provenance", None, id="provenance-as-null"),
        # A collection of the right shape holding the wrong element type.
        pytest.param("spans[0]", "span", id="span-element-as-string"),
        pytest.param("representation.records[0]", None, id="record-element-as-null"),
        pytest.param("obligations[0]", 5, id="obligation-element-as-number"),
        # Release binding and policy strings.
        pytest.param("release_binding.package_uuid", 5, id="package-uuid-as-number"),
        pytest.param("release_binding.release_version", None, id="release-as-null"),
        pytest.param(
            "release_binding.bundle_root_hash", ["c"], id="bundle-hash-as-array"
        ),
        pytest.param("semantic_policy_version", 1, id="policy-version-as-number"),
        pytest.param("semantic_policy_hash", None, id="policy-hash-as-null"),
        # Span scalars, including the reported case.
        pytest.param("spans[0].span_id", 7, id="span-id-as-number"),
        pytest.param("spans[0].leaf_id", None, id="leaf-id-as-null"),
        pytest.param("spans[0].char_start", "0", id="char-start-as-string"),
        pytest.param("spans[0].char_start", True, id="char-start-as-boolean"),
        pytest.param("spans[0].char_start", 0.0, id="char-start-as-float"),
        pytest.param("spans[0].char_end", None, id="char-end-as-null"),
        pytest.param("spans[0].char_start", -1, id="char-start-negative"),
        pytest.param(
            "spans[0].non_mechanical_reason_code", 3, id="reason-code-as-number"
        ),
        # Record, component, prose-binding, relationship, reference scalars.
        pytest.param("representation.records[0].semantic_key", 1, id="record-key-num"),
        pytest.param(
            "representation.records[0].parent_key", 2, id="parent-key-as-number"
        ),
        pytest.param(
            "representation.components[0].record_key", None, id="component-key-null"
        ),
        pytest.param(
            "representation.components[0].irreducibility_reason_code",
            4,
            id="component-reason-as-number",
        ),
        pytest.param("representation.components[0].facts", "f", id="facts-as-string"),
        pytest.param(
            "representation.components[0].facts[0]", "f", id="fact-element-as-string"
        ),
        pytest.param(
            "representation.prose_bindings[0].chunk_id", 9, id="chunk-id-as-number"
        ),
        # ``null`` moved out of this list at schema 12, where it became the
        # legal way to say a binding is retained for a reducibility reason
        # rather than an irreducible one. The *key* is still mandatory and its
        # type still closed, which is what these two assert.
        pytest.param(
            "representation.prose_bindings[0].irreducibility_reason_code",
            4,
            id="binding-reason-as-number",
        ),
        pytest.param(
            "representation.prose_bindings[0].prose_retention_reason_code",
            4,
            id="binding-retention-as-number",
        ),
        pytest.param(
            "representation.relationships[0].source_record_key",
            [],
            id="relationship-source-as-array",
        ),
        # Provenance target keys.
        pytest.param(
            "representation.provenance[0].target_key",
            "spell:wish",
            id="target-key-as-string",
        ),
        pytest.param(
            "representation.provenance[0].target_key", [1], id="target-key-of-numbers"
        ),
        pytest.param(
            "representation.provenance[0].span_id", None, id="provenance-span-null"
        ),
        # Obligation collections.
        pytest.param(
            "obligations[0].record_key", 1, id="obligation-record-key-as-number"
        ),
        pytest.param(
            "obligations[0].structured_fact_families",
            "spell_descriptor",
            id="families-as-string",
        ),
        pytest.param(
            "obligations[0].prose_bound_components",
            "open-ended-clause",
            id="prose-components-as-string",
        ),
        pytest.param(
            "obligations[0].prose_bound_components", [7], id="prose-components-numbers"
        ),
    ],
)
def test_a_wrongly_typed_oracle_value_fails_to_load(
    tmp_path: Path, path: str, value: object
) -> None:
    """Malformed committed authority is an OracleLoadError, never a late crash.

    ``tuple("abc")`` and ``frozenset("abc")`` both succeed on a bare string and
    invent three elements, so a string supplied where an array is declared would
    otherwise manufacture accepted authority out of a typo.
    """
    with pytest.raises(OracleLoadError) as exc:
        load_oracle(_write(tmp_path, _at(_payload(), path, value)))
    assert path.split(".")[0].split("[")[0] in str(exc.value)


def test_a_malformed_fact_payload_is_an_oracle_load_error(tmp_path: Path) -> None:
    """The closed-union parser's own rejections are wrapped, not duplicated."""
    payload = _payload()
    representation = json_object(payload["representation"])
    facts = json_array(
        json_object(json_array(representation["components"])[0])["facts"]
    )
    facts[0] = {**json_object(facts[0]), "family": "not_a_declared_family"}
    with pytest.raises(OracleLoadError):
        load_oracle(_write(tmp_path, payload))


# ---------------------------------------------------------------------------
# The obligation relation must be total and exact
# ---------------------------------------------------------------------------
#
# Shape validation cannot see any of this. Every payload below parses perfectly
# and describes a real accepted representation; what is wrong is the *relation*
# between the declared obligations and that representation, which is where a
# per-record completeness control silently loses its teeth.

SPELL_OBLIGATION = {
    "record_key": "spell:wish",
    "kind": "spell",
    "structured_fact_families": ["spell_descriptor"],
    "prose_bound_components": ["open-ended-clause"],
}


def _with_obligations(obligations: list[dict[str, object]]) -> dict[str, object]:
    payload = _payload()
    payload["obligations"] = obligations
    return payload


def test_the_bounded_oracle_declares_exactly_what_it_represents() -> None:
    """The committed file's obligations are the derived ones, not a subset."""
    oracle = load_oracle(BOUNDED_ORACLE_PATH)
    assert set(oracle.obligations) == set(derive_obligations(oracle.representation))


@pytest.mark.parametrize(
    ("obligations", "expected"),
    [
        pytest.param([], "carry no obligation", id="none-at-all"),
        pytest.param(
            [SPELL_OBLIGATION],
            "carry no obligation",
            id="one-record-uncovered",
        ),
        pytest.param(
            [SPELL_OBLIGATION, SPELL_OBLIGATION],
            "duplicate obligation",
            id="duplicate",
        ),
        pytest.param(
            [
                SPELL_OBLIGATION,
                {
                    "record_key": "spell:invented",
                    "kind": "spell",
                    "structured_fact_families": [],
                    "prose_bound_components": [],
                },
            ],
            "does not declare",
            id="targets-a-nonexistent-record",
        ),
        pytest.param(
            [{**SPELL_OBLIGATION, "kind": "creature"}],
            "does not reconcile",
            id="wrong-record-kind",
        ),
        pytest.param(
            [{**SPELL_OBLIGATION, "structured_fact_families": []}],
            "does not reconcile",
            id="understated-fact-family",
        ),
        pytest.param(
            [
                {
                    **SPELL_OBLIGATION,
                    "structured_fact_families": ["spell_descriptor", "ability_check"],
                }
            ],
            "does not reconcile",
            id="overstated-fact-family",
        ),
        pytest.param(
            [{**SPELL_OBLIGATION, "prose_bound_components": []}],
            "does not reconcile",
            id="understated-prose-bound-set",
        ),
        pytest.param(
            [{**SPELL_OBLIGATION, "prose_bound_components": ["descriptor"]}],
            "does not reconcile",
            id="prose-bound-names-a-structured-component",
        ),
        pytest.param(
            [{**SPELL_OBLIGATION, "prose_bound_components": ["no-such-component"]}],
            "does not reconcile",
            id="prose-bound-names-a-nonexistent-component",
        ),
    ],
)
def test_an_unclosed_obligation_relation_fails_to_load(
    tmp_path: Path, obligations: list[dict[str, object]], expected: str
) -> None:
    """Malformed accepted authority is no oracle, never a weaker one."""
    with pytest.raises(OracleLoadError) as exc:
        load_oracle(_write(tmp_path, _with_obligations(obligations)))
    assert expected in str(exc.value)


def test_identity_changes_with_accepted_meaning(tmp_path: Path) -> None:
    base = load_oracle(BOUNDED_ORACLE_PATH)
    payload = _payload()
    representation = json_object(payload["representation"])
    facts = json_array(
        json_object(json_array(representation["components"])[0])["facts"]
    )
    json_object(facts[0])["level"] = 8
    assert oracle_identity(load_oracle(_write(tmp_path, payload))) != oracle_identity(
        base
    )


def test_identity_is_stable_across_authoring_order(tmp_path: Path) -> None:
    """Two files stating the same authority in different orders are one oracle."""
    payload = _payload()
    json_array(payload["spans"]).reverse()
    json_array(json_object(payload["representation"])["records"]).reverse()
    json_array(payload["obligations"]).reverse()
    assert oracle_identity(load_oracle(_write(tmp_path, payload))) == oracle_identity(
        load_oracle(BOUNDED_ORACLE_PATH)
    )
