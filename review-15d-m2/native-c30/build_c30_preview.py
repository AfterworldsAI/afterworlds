"""CRD Issue 15d C30 -- the identity-only schema-42 preview (store-free).

REVIEW MATERIAL ONLY: not an Owner acceptance, recording, publication or
activation; never writes ``src/``. C30 is recorded C29 carried across the
registered lift ``5d-lift-schema-41-to-42`` and nothing else: no proposal, no
fact, no review. Run from the checkout root with a schema-42 sandbox built by
``sandbox.py`` (``BUILD.md``):

    venv/Scripts/python.exe -I review-15d-m2/native-c30/build_c30_preview.py SANDBOX_DIR

``SANDBOX_DIR`` is first re-proved identical to a fresh ``export(REV) +
schema42.patch``. Writes ``preview/…-c30-PREVIEW.json`` (gitignored; the
committed-form bytes a recording would check in) and ``reports/c30-preview.json``.

The lift is the library's own (``schema_lift.lift_accepted_inputs``), its
records appended exactly as ``acceptance.accept_proposal`` and the resolution
path append them. Adapter selection is read from the sandbox's committed M2
adapter (``REV``): every component's schema identity, every operation's and
pinned set's governing fingerprint on C29 and on C30, and what ``certify``
answers on each.
"""

from __future__ import annotations

import dataclasses
import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any
from uuid import UUID

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
C29_NAME = "srd-5-2-1-corpus-8781d4e0-a3b-c29.json"
C29_SHA = "c9e8568306df99c6dc792ccdcaf6a16b99a5102a03bd1b172da01b8d345033f1"  # noqa: E501  # pragma: allowlist secret
PREVIEW = HERE / "preview/srd-5-2-1-corpus-8781d4e0-a3b-c30-PREVIEW.json"
REPORT = HERE / "reports/c30-preview.json"

_spec = importlib.util.spec_from_file_location("c30_sandbox", HERE / "sandbox.py")
assert _spec and _spec.loader
sb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sb)


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def main(sandbox: Path) -> None:
    assert "afterworlds" not in sys.modules
    sandbox_proof = sb.check(sandbox)
    sys.path.insert(0, str(sandbox))
    import afterworlds
    from afterworlds.ingestion.mechanical.oracle import (
        COMMITTED_ORACLE_DIR,
        SUPERSEDED_ORACLE_SHA256,
        candidate_from_accepted_inputs,
        committed_inputs_for,
        load_accepted_inputs,
        oracle_identity,
        serialize_accepted_inputs,
    )
    from afterworlds.ingestion.mechanical.projection import (
        identify_projection,
        validate_schema_binding,
    )
    from afterworlds.ingestion.mechanical.representation import (
        REPRESENTATION_SCHEMA_VERSION,
        representation_schema_hash,
    )
    from afterworlds.ingestion.mechanical.schema_lift import (
        SCHEMA_41_HASH,
        SCHEMA_41_VERSION,
        SCHEMA_42_HASH,
        SCHEMA_42_VERSION,
        accepted_schema_contracts,
        lift_accepted_inputs,
        lift_for,
        verify_lift,
    )

    assert Path(afterworlds.__file__).resolve().is_relative_to(sandbox.resolve())
    live = (REPRESENTATION_SCHEMA_VERSION, representation_schema_hash())
    assert live == (SCHEMA_42_VERSION, SCHEMA_42_HASH), live

    path = COMMITTED_ORACLE_DIR / C29_NAME
    raw29 = path.read_bytes()
    assert sha(raw29) == C29_SHA and C29_SHA not in SUPERSEDED_ORACLE_SHA256
    c29 = load_accepted_inputs(path)
    assert serialize_accepted_inputs(c29) == raw29, "C29 does not round-trip"
    package = c29.oracle.binding.package_uuid
    release = c29.oracle.binding.release_version
    selected = committed_inputs_for(package, release)
    assert selected is not None and serialize_accepted_inputs(selected) == raw29

    lift = lift_for((SCHEMA_41_VERSION, SCHEMA_41_HASH), live)
    proof = verify_lift(lift, c29.oracle.representation)
    lifted, records = lift_accepted_inputs(c29, live)
    c30 = dataclasses.replace(lifted, lifts=tuple(lifted.lifts) + records)
    raw30 = serialize_accepted_inputs(c30)
    PREVIEW.parent.mkdir(exist_ok=True)
    PREVIEW.write_bytes(raw30)
    reloaded = load_accepted_inputs(PREVIEW)
    assert serialize_accepted_inputs(reloaded) == raw30, "C30 does not round-trip"
    # The preview is outside the committed directory, so nothing selects it.
    assert not PREVIEW.resolve().is_relative_to(COMMITTED_ORACLE_DIR.resolve())

    ids: dict[str, Any] = {}
    candidates = {}
    identified = {}
    for tag, inputs in (("c29", c29), ("c30", reloaded)):
        cand = candidate_from_accepted_inputs(inputs)
        candidates[tag] = cand
        ident = identified[tag] = identify_projection(cand)
        ids[tag] = {
            "schema": [inputs.oracle.schema_version, inputs.oracle.schema_hash],
            "oracle_identity": oracle_identity(inputs.oracle),
            "projection_uuid": str(ident.projection_uuid),
            "payload_hash": ident.payload_hash,
            "validate_schema_binding": list(validate_schema_binding(cand)),
        }
    assert ids["c30"]["validate_schema_binding"] == [], ids["c30"]
    assert ids["c30"]["schema"] == list(live)
    # Every stable subidentity derives from the projection uuid: same keys on
    # both sides, every value re-derived (the size of the landing rebind).
    sub: dict[str, Any] = {}
    for name in ("record_ids", "component_ids", "fact_ids"):
        a, b = getattr(identified["c29"], name), getattr(identified["c30"], name)
        assert a.keys() == b.keys(), name
        sub[name] = {
            "count": len(a),
            "same_keys": True,
            "values_changed": sum(a[k] != b[k] for k in a),
        }
    ids["subidentities"] = sub

    report = {
        "review_only": "not an acceptance, recording, publication or activation",
        "sandbox": sandbox_proof,
        "live_schema": list(live),
        "accepted_schema_contracts_include": {
            "41": (SCHEMA_41_VERSION, SCHEMA_41_HASH) in accepted_schema_contracts(),
            "42": live in accepted_schema_contracts(),
        },
        "c29": {"file": C29_NAME, "sha256": C29_SHA, "round_trips": True},
        "lift": {
            "lift_id": lift.lift_id,
            "verify_lift": {
                "lift_id": proof.lift_id,
                "verified_collections": list(proof.verified_collections),
            },
            "records_appended": [
                {
                    "lift_id": r.lift_id,
                    "from": [r.from_version, r.from_hash],
                    "to": [r.to_version, r.to_hash],
                    "verified_collections": list(r.verified_collections),
                }
                for r in records
            ],
        },
        "c30_preview": {
            "file": PREVIEW.relative_to(REPO).as_posix(),
            "sha256": sha(raw30),
            "bytes": len(raw30),
            "round_trips": True,
        },
        "identities": ids,
        "selection": selection(candidates, package, release),
    }
    REPORT.parent.mkdir(exist_ok=True)
    REPORT.write_text(json.dumps(report, indent=1, sort_keys=True) + "\n", "utf-8")
    print(json.dumps({k: report[k] for k in ("identities", "c30_preview")}, indent=1))
    sel = report["selection"]
    print("selection:", {k: v for k, v in sel.items() if not isinstance(v, dict)})


def selection(candidates: dict[str, Any], package: str, release: str) -> dict[str, Any]:
    from afterworlds.ingestion.mechanical.projection import identify_projection
    from afterworlds.models.rules_package import RulesPackageBinding
    from afterworlds.pipeline.rpg import capability as cap
    from afterworlds.pipeline.rpg.capability import AdjudicationRefusal
    from afterworlds.services.dnd5e_state.authority import (
        AuthorityIndex,
        component_schema_id,
    )
    from afterworlds.services.rules_authority.application import apply_override_set
    from afterworlds.services.rules_authority.override_set import (
        EMPTY_OVERRIDE_SET_UUID,
        EffectiveOverrideSet,
    )

    def index_of(cand: Any) -> Any:
        projection = identify_projection(cand).projection_uuid
        binding = RulesPackageBinding(
            package_uuid=UUID(package),
            release_version=release,
            mechanical_projection_uuid=UUID(str(projection)),
            override_set_uuid=UUID(EMPTY_OVERRIDE_SET_UUID),
        )
        order = {s.leaf_id: i for i, s in enumerate(cand.classification.spans)}
        return AuthorityIndex.from_authority(
            apply_override_set(
                cand,
                EffectiveOverrideSet(package, release, ()),
                binding,
                leaf_order=order,
            ),
        )

    def attempt(fn: Any) -> str:
        try:
            out = fn()
        except AdjudicationRefusal as exc:
            return f"refused:{exc.kind.value}"
        return out if isinstance(out, str) else "certified"

    def view(index: Any) -> dict[str, Any]:
        comps = {
            key: sorted(
                [c.semantic_key, component_schema_id(c)] for c in rec.components
            )
            for key, rec in index.records.items()
        }
        sets: dict[str, Any] = {
            f"operation:{op.value}": lambda op=op: cap.governing_fingerprint(index, op)
            for op, c in cap.MANIFEST.items()
            if c.status is cap.CapabilityStatus.EXECUTABLE
        }
        sets.update(
            {
                f"fall:{rules}": lambda rules=rules: cap._fingerprint(
                    index, cap.fall_governing(index, rules)
                )
                for rules in cap.FALL_FINGERPRINTS
            }
        )
        sets["award"] = lambda: cap._fingerprint(index, cap.AWARD_RULES)
        sets["grapple"] = lambda: cap._fingerprint(index, cap.GRAPPLE_RULES)
        sets["flight"] = lambda: cap._fingerprint(index, cap.flight_governing(index))
        certs: dict[str, Any] = {
            f"operation:{op.value}": lambda op=op: cap.certify(op, index)
            for op, c in cap.MANIFEST.items()
            if c.status is cap.CapabilityStatus.EXECUTABLE
        }
        certs.update(
            {
                f"fall:{rules}": lambda rules=rules: cap.certify_fall(index, rules)
                for rules in cap.FALL_FINGERPRINTS
            }
        )
        certs["award"] = lambda: cap.certify_award(index)
        certs["grapple"] = lambda: cap.certify_grapple(index)
        certs["flight"] = lambda: cap.certify_flight(index)
        return {
            "projection": str(index.binding.mechanical_projection_uuid),
            "records": len(comps),
            "components_sha256": sha(json.dumps(comps, sort_keys=True).encode()),
            "members_sha256": sha(
                json.dumps(
                    {k: sorted(v) for k, v in index.members.items()}, sort_keys=True
                ).encode()
            ),
            "spell_lists_sha256": sha(
                json.dumps(
                    {k: sorted(v) for k, v in index.spell_lists.items()}, sort_keys=True
                ).encode()
            ),
            "overridden": sorted(index.overridden),
            "kinds_sha256": sha(
                json.dumps(
                    {k: str(index.kind(k)) for k in index.records}, sort_keys=True
                ).encode()
            ),
            "fingerprints": {k: attempt(fn) for k, fn in sorted(sets.items())},
            "certify": {k: attempt(fn) for k, fn in sorted(certs.items())},
        }

    views = {tag: view(index_of(cand)) for tag, cand in candidates.items()}
    a, b = views["c29"], views["c30"]
    same = [
        k
        for k in (
            "records",
            "components_sha256",
            "members_sha256",
            "spell_lists_sha256",
            "overridden",
            "kinds_sha256",
            "fingerprints",
        )
        if a[k] == b[k]
    ]
    certified = str(cap.CERTIFIED_RELEASE[2])
    return {
        "capability_py_sha256": sha(Path(cap.__file__).read_bytes()),
        "certified_release_projection": certified,
        "c29_is_certified_release": a["projection"] == certified,
        "equal_between_c29_and_c30": same,
        "all_equal": len(same) == 7,
        "c29_all_certified": all(v == "certified" for v in a["certify"].values()),
        "c30_refusals": sorted(set(b["certify"].values())),
        "c29": a,
        "c30": b,
    }


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(Path(sys.argv[1]).resolve())
