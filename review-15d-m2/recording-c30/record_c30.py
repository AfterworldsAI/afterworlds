"""Record the Codex-approved CRD Issue 15d C30 successor (schema 42, #231 M2).

C30 is recorded C29 carried across the registered lift
``5d-lift-schema-41-to-42`` and nothing else: no proposal, fact or acceptance
edit (``codex-approval-2026-12-31.md``; data only, not personal Owner
approval). The lift is the library's own, appended exactly as
``native-c30/build_c30_preview.py`` appends it.

Run from the repository root with schema 42 landed in ``src`` (exactly
``native-c30/schema42.patch``, ``.claude-pr/m2-rec30/land_schema42.py``) and
BEFORE C30 is selected; ``STORE`` is a configured G1 store, only ever copied:

    venv/Scripts/python.exe review-15d-m2/recording-c30/record_c30.py STORE

Refuses unless: HEAD is the base; the three schema files are the patch's pins;
live schema is 42; C29 is the approved bytes, unsuperseded and selected. Then
it lifts, requires the approved C30 bytes, identity, projection and schema,
writes once (a second run is ``verify`` and writes only ``verify-rerun/``), and
on a temporary copy of ``STORE`` runs ``validate_candidate``, the persisted
reconstruction and the publication gate. Nothing is published or selected.
"""

from __future__ import annotations

import dataclasses
import datetime
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
NATIVE = REPO / "review-15d-m2/native-c30"
sys.path.insert(0, str(REPO / "src"))

BASE = "85a4f2f646bc1234a9e1d999aa4bfead6411555d"
RECEIPT = HERE / "codex-approval-2026-12-31.md"
PATCH_SHA = "14020c5eb037d8d4b1463242b819ab05b93bf29cf79afd7afb2f985fd03991b7"  # noqa: E501  # pragma: allowlist secret
C29_NAME = "srd-5-2-1-corpus-8781d4e0-a3b-c29.json"
C30_NAME = "srd-5-2-1-corpus-8781d4e0-a3b-c30.json"
C29_SHA = "c9e8568306df99c6dc792ccdcaf6a16b99a5102a03bd1b172da01b8d345033f1"  # noqa: E501  # pragma: allowlist secret
C30_SHA = "b3f831e140b9fbfb6324bf2d0507313490f7135f147e7a8b89bc12e07817a848"  # noqa: E501  # pragma: allowlist secret
IDENTITY = "a4c018701674b18a748b12d7d93cc8fe9df72a0194b0428f13fbce3a775a01ba"  # noqa: E501  # pragma: allowlist secret
PROJECTION = "47a65e5a-ddde-50d2-9429-46f00ee1d200"
SCHEMA = (
    "5d-representation-schema-42",
    "3bc009ebe28bacb13d452862ca18b984b3e22e308d0a796671fb2cbbc573d177",  # noqa: E501  # pragma: allowlist secret
)
LIFT = "5d-lift-schema-41-to-42"
PREVIEW = NATIVE / "preview/srd-5-2-1-corpus-8781d4e0-a3b-c30-PREVIEW.json"
FOLLOWUP = HERE / "recorded-followup.json"
VERIFY_FOLLOWUP = HERE / "verify-rerun/recorded-followup.verify.json"


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def need(ok: object, why: str) -> None:
    if not ok:
        raise SystemExit(f"REFUSED: {why}")


def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=REPO, capture_output=True, check=True, text=True
    ).stdout.strip()


def native_checks(inputs: Any, store: Path, at: str) -> dict[str, Any]:
    """On a temporary copy of *store*: validation against the bound corpus, a
    persisted draft's reconstruction and the publication gate. The original
    is never opened; its digest must be unchanged afterwards."""
    from afterworlds.ingestion.mechanical.bound_corpus import load_bound_corpus
    from afterworlds.ingestion.mechanical.gate import run_publication_gate
    from afterworlds.ingestion.mechanical.oracle import candidate_from_accepted_inputs
    from afterworlds.ingestion.mechanical.persistence import (
        persist_draft,
        reconstruct_candidate,
        record_persisted_state_digest,
        verify_reconstruction,
    )
    from afterworlds.ingestion.mechanical.projection import (
        identify_projection,
        projection_payload,
        validate_candidate,
    )
    from afterworlds.persistence.database import create_engine, create_session_factory

    before = sha(store.read_bytes())
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "store.db"
        shutil.copyfile(store, copy)
        engine = create_engine(f"sqlite:///{copy}")
        try:
            with create_session_factory(engine)() as s:
                binding = inputs.oracle.binding
                corpus = load_bound_corpus(
                    s, binding.package_uuid, binding.release_version
                )
                candidate = candidate_from_accepted_inputs(inputs)
                findings = list(validate_candidate(candidate, corpus))
                identified = identify_projection(candidate)
                persist_draft(s, identified, now=at)
                s.commit()
                reconstruction = verify_reconstruction(s, identified)
                rebuilt = reconstruct_candidate(s, identified.projection_uuid)
                record_persisted_state_digest(s, identified.projection_uuid)
                s.commit()
                gate = run_publication_gate(
                    s, identified.projection_uuid, inputs.oracle
                )
                out = {
                    "store_copied_from_sha256": before,
                    "validate_candidate_finding_count": len(findings),
                    "validate_candidate_findings": [str(f) for f in findings[:10]],
                    "verify_reconstruction": [str(x) for x in reconstruction],
                    "reconstructed_payload_identical": projection_payload(rebuilt)
                    == projection_payload(identified.candidate),
                    "reidentified_projection": str(
                        identify_projection(rebuilt).projection_uuid
                    ),
                    "projection": str(identified.projection_uuid),
                    "payload_hash": identified.payload_hash,
                    "gate_passed": gate.passed,
                    "gate_failures": [f.detail for f in gate.failures][:10],
                }
        finally:
            engine.dispose()
    need(sha(store.read_bytes()) == before, "the configured store changed")
    return out


def main() -> None:
    need(len(sys.argv) == 2, __doc__ or "STORE")
    store = Path(sys.argv[1]).resolve()
    need(store.is_file(), f"no store {store.name}")

    # 1: the base, the receipt, the patch and the landed schema-42 files.
    need(git("rev-parse", "HEAD") == BASE, "HEAD is not the approved base")
    need(RECEIPT.is_file(), "no receipt")
    need(C30_SHA in RECEIPT.read_text("utf-8"), "receipt names another C30")
    sys.path.insert(0, str(NATIVE))
    import sandbox  # noqa: E402  (the packet's pins)

    need(sandbox.REV == BASE and sandbox.PATCH_SHA == PATCH_SHA, "packet pins")
    need(sha(sandbox.PATCH.read_bytes()) == PATCH_SHA, "schema42.patch moved")
    for rel, want in sandbox.FILES.items():
        need(sha((REPO / "src" / rel).read_bytes()) == want, f"{rel} is not landed")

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
        lift_accepted_inputs,
        lift_for,
        verify_lift,
    )

    need(
        Path(afterworlds.__file__).resolve().is_relative_to(REPO / "src"),
        "afterworlds is not this checkout's",
    )
    live = (REPRESENTATION_SCHEMA_VERSION, representation_schema_hash())
    need(live == SCHEMA, f"live schema {live}")

    # 2: recorded C29, as approved and still the selected release.
    prior = COMMITTED_ORACLE_DIR / C29_NAME
    target = COMMITTED_ORACLE_DIR / C30_NAME
    raw29 = prior.read_bytes()
    need(sha(raw29) == C29_SHA, "C29 is not the approved bytes")
    c29 = load_accepted_inputs(prior)
    need(serialize_accepted_inputs(c29) == raw29, "C29 does not round-trip")
    binding = c29.oracle.binding
    selected = committed_inputs_for(binding.package_uuid, binding.release_version)
    selected_raw = None if selected is None else serialize_accepted_inputs(selected)
    if not target.exists():  # recording: C29 is still the selected release
        need(C29_SHA not in SUPERSEDED_ORACLE_SHA256, "C29 is already superseded")
        need(selected_raw == raw29, "C29 is not the selected release")
    else:  # a verify rerun, before or after selection: C29 or C30 selected
        need(selected_raw in (raw29, target.read_bytes()), "selected release")

    # 3: the lift, verified element by element, and nothing else.
    lift = lift_for((SCHEMA_41_VERSION, SCHEMA_41_HASH), live)
    need(lift.lift_id == LIFT, f"lift {lift.lift_id}")
    proof = verify_lift(lift, c29.oracle.representation)
    lifted, records = lift_accepted_inputs(c29, live)
    c30 = dataclasses.replace(lifted, lifts=tuple(lifted.lifts) + records)
    raw30 = serialize_accepted_inputs(c30)
    need(sha(raw30) == C30_SHA, f"built C30 is {sha(raw30)}, not the approved bytes")
    preview_equal = PREVIEW.read_bytes() == raw30 if PREVIEW.is_file() else None
    need(preview_equal is not False, "built C30 differs from the reviewed preview")
    lifts = [lf.lift_id for lf in c30.lifts]
    need(lifts == [lf.lift_id for lf in c29.lifts] + [LIFT], f"lifts {lifts}")
    need(oracle_identity(c30.oracle) == IDENTITY, "oracle identity")
    need((c30.oracle.schema_version, c30.oracle.schema_hash) == SCHEMA, "schema")
    # Only the schema pair and the one lift differ from C29 (Codex's comparison).
    a, b = json.loads(raw29), json.loads(raw30)
    differing = sorted(k for k in a.keys() | b.keys() if a.get(k) != b.get(k))
    need(differing == ["acceptance", "representation_schema"], f"differ {differing}")
    x, y = a["acceptance"], b["acceptance"]
    inner = sorted(k for k in x.keys() | y.keys() if x.get(k) != y.get(k))
    need(inner == ["lifts"], f"acceptance differs in {inner}")
    need(y["lifts"][:-1] == x["lifts"], "earlier lifts moved")
    differing = [*differing[1:], "acceptance.lifts (one appended)"]

    if target.exists():
        mode = "verify"
        need(target.read_bytes() == raw30, "the recorded C30 differs")
        at = json.loads(FOLLOWUP.read_text("utf-8"))["recorded_at"]
    else:
        mode = "record"
        at = datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        target.write_bytes(raw30)
        print("wrote", target.relative_to(REPO).as_posix(), flush=True)
    on_disk = target.read_bytes()
    need(sha(on_disk) == C30_SHA, "written C30 is not the approved bytes")
    reloaded = load_accepted_inputs(target)
    need(serialize_accepted_inputs(reloaded) == on_disk, "C30 does not round-trip")
    candidate = candidate_from_accepted_inputs(reloaded)
    need(str(identify_projection(candidate).projection_uuid) == PROJECTION, "uuid")
    need(list(validate_schema_binding(candidate)) == [], "schema binding")
    print(
        "mode", mode, "at", at, "- C30 bytes, identity, projection verified", flush=True
    )

    # 4: validation, reconstruction and the publication gate on a store copy.
    native = native_checks(reloaded, store, at)
    print(json.dumps(native, indent=1), flush=True)
    need(native["validate_candidate_finding_count"] == 0, "validate_candidate")
    need(native["verify_reconstruction"] == [], "reconstruction")
    need(native["reconstructed_payload_identical"], "reconstructed payload")
    need(
        native["projection"] == native["reidentified_projection"] == PROJECTION,
        "reconstructed projection",
    )
    need(native["gate_passed"] and not native["gate_failures"], "publication gate")
    need(sha(prior.read_bytes()) == C29_SHA, "C29 changed during the run")

    followup = {
        "mode": mode,
        "recorded_at": at,
        "approver": "Codex, under the Owner's standing delegation (not the Owner)",
        "receipt": RECEIPT.relative_to(REPO).as_posix(),
        "receipt_sha256": sha(RECEIPT.read_bytes()),
        "base_commit": BASE,
        "schema_patch_sha256": PATCH_SHA,
        "prior": f"src/afterworlds/ingestion/mechanical/oracles/{C29_NAME}",
        "prior_sha256_after": sha(prior.read_bytes()),
        "successor": f"src/afterworlds/ingestion/mechanical/oracles/{C30_NAME}",
        "successor_sha256": sha(on_disk),
        "successor_bytes": len(on_disk),
        "equal_to_reviewed_preview": preview_equal,
        "differs_from_prior_only_in": differing,
        "schema": list(SCHEMA),
        "lifts_last": lifts[-3:],
        "verify_lift": {
            "lift_id": proof.lift_id,
            "verified_collections": list(proof.verified_collections),
        },
        "oracle_identity": IDENTITY,
        "projection": PROJECTION,
        "native": {k: v for k, v in native.items() if k != "store_copied_from_sha256"},
    }
    out = FOLLOWUP if mode == "record" else VERIFY_FOLLOWUP
    if mode == "verify":
        recorded = json.loads(FOLLOWUP.read_text("utf-8"))
        same = {k: v for k, v in recorded.items() if k != "mode"}
        need(
            same == {k: v for k, v in followup.items() if k != "mode"}, "verify differs"
        )
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(followup, indent=1) + "\n", "utf-8", newline="\n")
    print("follow-up", out.relative_to(REPO).as_posix())
    print("successor sha256", followup["successor_sha256"])


if __name__ == "__main__":
    main()
