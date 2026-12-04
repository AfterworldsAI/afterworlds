"""Record the Owner-accepted #211 C10 successor (creature Speeds, schema 23).

Run from the repository root with the venv and this checkout's ``src`` first
on ``PYTHONPATH``:

    PYTHONIOENCODING=utf-8 PYTHONPATH=src venv/Scripts/python.exe \
        .claude/review-notes/issue-211-creature-speed/recording/record_successor.py \
        --inputs PRIVATE_DIR

Adapted from ``issue-15b-c9-recording/record_successor.py``. The Owner
accepted the review copy at ``b35f846`` (``owner-acceptance-2026-12-03.md``).
Nothing is rebuilt: the four accepted C10 proposals are the reviewed preview's
rendered files (``native/preview/``, git-ignored, pinned by rendered SHA-256
and proposal identity). On the recorded C9 successor (``01729b53...``, never
modified), in its anchor order, each touched batch is excised (claim-based,
the unchanged ``scripts/excise.py`` against the C9 proposal it was accepted
from, read from the pinned private copy) and its C10 proposal accepted
natively with ``accept_proposal`` in its place, recording the registered
22 -> 23 lift. The only difference from the reviewed SIMULATED preview is the
acceptance evidence: the real Owner as reviewer, the recording time and a
rule quoting the Owner's statement and the pinned identities. The preview,
its proposals and the packet are preserved unchanged.

Write-once, as the C5, C7, C8 and C9 recordings: if the successor does not
exist it is recorded; if it exists it is rebuilt from the recording time it
carries and must match byte for byte. Either way the proofs below run and
``recorded-followup.json`` is written:

* pins: C9 successor, G1, predecessor, raw C10, receipt, packet report, the
  packet builder (equal to the report's ``builder_sha256``), the preserved
  preview and its four proposals, the four C9 proposals and the store copy;
* oracle identity and projection (UUID and payload hash) equal the accepted;
* matched by row identity, the recording differs from the preview only in
  ``reviewer``, ``accepted_at`` and ``rule``, and only on the four batches;
  lifts, anchors and every other acceptance collection are equal;
* the untouched batches' rows equal the C9 successor's, in order;
* no SIMULATION residue; the C9 successor, G1 and predecessor bytes untouched;
* native ``validate_candidate`` has no findings; persist -> reconstruct ->
  re-identify; the read-only publication gate passes against the recording
  in a private copy of the isolated release store. Nothing is published.

Carried, not rerun (the representation and projection payload equal the
accepted packet's, so they do not depend on the acceptance evidence): the
eight malformed-input refusals, the cross-oracle refusals, the preservation
proof and the sequencing proof in ``native/reports/c10-packet.json``. The
sequencing proof asserts that ``main`` still selects C9, so it cannot run
once this recording is selected.
"""

from __future__ import annotations

import argparse
import datetime
import json
import re
import sys
import tempfile
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
NATIVE = HERE.parent / "native"
REPO = HERE.parents[3]
sys.path.insert(0, str(NATIVE))

import build_c10_preview as b  # noqa: E402  (asserts schema 23 and its src)

c = b.c
sha = b.sha
PREVIEW_DIR = NATIVE / "preview"
PREVIEW = b.PREVIEW
PACKET = NATIVE / "reports/c10-packet.json"
BUILDER = NATIVE / "build_c10_preview.py"
RECEIPT = HERE / "owner-acceptance-2026-12-03.md"
RECEIPT_JSON = HERE / "owner-acceptance.json"
TARGET = b.COMMITTED_ORACLE_DIR / "srd-5-2-1-corpus-8781d4e0-a3b-c10.json"
FOLLOWUP = HERE / "recorded-followup.json"

OWNER = "Ravenlok (Owner)"
#: (rendered SHA-256, proposal identity) of each accepted C10 proposal.
PROPOSAL_FILES = {
    "spell-descriptions": (
        "bfca393667f054dc30594c7a58a7da919f58295ae09ab575b6e78f1e163d3019",  # pragma: allowlist secret  # noqa: E501
        "7233013a264d3d1588d747ac5e6e2b3ed6a1a82d7d1edc7a4e1b9d13e41a865b",  # pragma: allowlist secret  # noqa: E501
    ),
    "magic-items": (
        "0d1e5df71af2f954556acb20a552b7b0fd3b64299db86a9e1d0aea8c283568c3",  # pragma: allowlist secret  # noqa: E501
        "c1f2309c71fa7ffa3a859d45248bf419bc9c6647b4634400e9ed9387caa2ba50",  # pragma: allowlist secret  # noqa: E501
    ),
    "monsters": (
        "4aa791847cb33d9909d9b558c37c6157199e6ff0c74fdec4814a18eaa3fa04c6",  # pragma: allowlist secret  # noqa: E501
        "6b0a66d7fe85af2365c35491ae8141fa6cd8150c0bfc4d5053339a4a8a01f877",  # pragma: allowlist secret  # noqa: E501
    ),
    "animals": (
        "c9e9c90b65b50914d1c59706aa06d694bef7484fa32f02440bb9bb4a8ea6b665",  # pragma: allowlist secret  # noqa: E501
        "6e2389500d55402f96796230d770e42d5d0646285c551d107adcdc236ec28bc4",  # pragma: allowlist secret  # noqa: E501
    ),
}
PINS = {
    b.SUCCESSOR: "01729b532a0ff46047608d9e46d539851ba2c9a32aaa9e0468ae0babb902ec7b",  # pragma: allowlist secret  # noqa: E501
    c.G1_PATH: c.G1_SHA256,
    c.PREDECESSOR_PATH: c.PREDECESSOR_SHA256,
    b.C10: "91cb481afddeb137b145a857d275882d0b61ed174c8370d7cdfad5187f99dac1",  # pragma: allowlist secret  # noqa: E501
    RECEIPT: "b12839165f9ca8ae7edb6e75a47a7d97a8bb0c4c857bf34621a5ecbd25d2124b",  # pragma: allowlist secret  # noqa: E501
    PACKET: "d1a51f7c67e97a3042266b3e8b4244d86b581382dd5b8f4f03b6cae340222445",  # pragma: allowlist secret  # noqa: E501
    BUILDER: "b171346ce856e0dbcff45b2ac8798eaa79b82809eb225dd393f307b031f05c20",  # pragma: allowlist secret  # noqa: E501
    PREVIEW: "b8dd7a3a51b8e22dcb78da3e1b265f03c87caff3b9a262c190f84ae7fdcf36b7",  # pragma: allowlist secret  # noqa: E501
    **{
        PREVIEW_DIR / f"{batch}-C10-PROPOSAL.json": rendered
        for batch, (rendered, _) in PROPOSAL_FILES.items()
    },
}
SCHEMA = (b.SCHEMA_23_VERSION, b.SCHEMA_23_HASH)
assert SCHEMA == (
    "5d-representation-schema-23",
    "22c9ba0a9a01ecf8c329158eb1d0a1a31d83935e010a7fe1977e396fb5635461",  # pragma: allowlist secret  # noqa: E501
)
LIFT_ID = "5d-lift-schema-22-to-23"
ORACLE_IDENTITY = "ae38e83c8718ee88cd4c2644d1b00f7e9b723cfa84d8e32c04b35fac39b2c0f6"  # pragma: allowlist secret  # noqa: E501
PROJECTION = "7670c4b3-6ec0-51a7-b4c4-481858459af5"
PAYLOAD_HASH = "618a06684cb32bcb6df14998d3f2992bb37d45cd325d8d45b1e55941192c427b"  # pragma: allowlist secret  # noqa: E501
#: What the Owner accepted: the review copy's commit and its packet report.
ACCEPTED_COMMIT = "b35f846050a93a61b47f0339f3e932c15d0b2962"  # pragma: allowlist secret
ACCEPTED_PACKET = "683f3d8b247739e6cbc02b689e0f8c8ec67560794245e58172075743c708739a"  # pragma: allowlist secret  # noqa: E501
EVIDENCE = frozenset({"reviewer", "accepted_at", "rule"})
TOUCHED = frozenset(PROPOSAL_FILES)
ROWS = ("batches", "records", "review_unit_records", "schema_anchors")


def statement() -> str:
    """The Owner's message, read from the pinned receipt's quotation."""
    (line,) = re.findall(r"^> (.+)$", RECEIPT.read_text("utf-8"), re.M)
    return line


def rule(at: str) -> str:
    return (
        f"Owner exact acceptance, {OWNER}: {statement()!r} #211 C10 successor, "
        f"creature Speeds (review copy review/c10-creature-speed-preview at "
        f"{ACCEPTED_COMMIT} and its native packet, report sha256 "
        f"{ACCEPTED_PACKET}; S1 is not recorded here). Receipt "
        f"{RECEIPT.relative_to(REPO).as_posix()} sha256 {PINS[RECEIPT]}; "
        f"post-acceptance rerun packet report sha256 {PINS[PACKET]}; raw C10 "
        f"sha256 {PINS[b.C10]}; reviewed preview sha256 {PINS[PREVIEW]}; schema "
        f"{SCHEMA[0]} {SCHEMA[1]}; oracle identity {ORACLE_IDENTITY}; "
        f"projection {PROJECTION}; recorded {at}"
    )


def construct(at: str, accepted: dict[str, Path]) -> tuple[Any, dict[str, str]]:
    base = b.load_accepted_inputs(b.SUCCESSOR)
    anchors = {a.batch_id: a.proposal_identity for a in base.schema_anchors}
    identities = {}
    state = base
    for batch in [a.batch_id for a in base.schema_anchors if a.batch_id in TOUCHED]:
        old_proposal = b.load_proposal(accepted[batch])
        assert b.proposal_identity(old_proposal) == anchors[batch], batch
        new = b.load_proposal(PREVIEW_DIR / f"{batch}-C10-PROPOSAL.json")
        assert b.proposal_identity(new) == PROPOSAL_FILES[batch][1], batch
        assert (new.schema_version, new.schema_hash) == SCHEMA, batch
        identities[batch] = PROPOSAL_FILES[batch][1]
        (old,) = [x for x in state.batches if x.batch_id == batch]
        excised, _ = b.excise(state, {batch: old_proposal.proposed_representation})
        state = b.accept_proposal(
            new,
            batch_id=batch,
            resolved_scope=old.resolved_scope,
            resolved_review_units=tuple(u.unit_id for u in new.proposed_review_units),
            prior=excised,
            rule=rule(at),
            reviewer=OWNER,
            accepted_at=at,
        )
    assert set(identities) == TOUCHED, sorted(identities)
    return state, identities


def _blank(x: Any) -> Any:
    if isinstance(x, dict):
        return {k: ("<evidence>" if k in EVIDENCE else _blank(v)) for k, v in x.items()}
    if isinstance(x, list):
        return [_blank(v) for v in x]
    return x


def _row_key(coll: str, row: dict[str, Any]) -> tuple[str, ...]:
    if coll in ("batches", "schema_anchors"):
        return (row["batch_id"],)
    unit = row.get("span_id") or row.get("unit_id")
    return (row["batch_id"], str(unit))


def compare(preview: bytes, recorded: bytes) -> dict[str, Any]:
    """Recorded vs preview: only the three evidence fields, only on the four.

    Evidence rows are serialized in canonical order, which reads the row
    content -- ``accepted_at`` included -- so a real recording time can move
    the touched batches' rows relative to the preview's simulated time. Rows
    are therefore matched by identity; the untouched rows' own order is
    checked separately. Every other acceptance collection (lifts, schema
    anchors, ...) must be equal as is.
    """
    a, r = json.loads(preview), json.loads(recorded)
    outside = sorted(
        k for k in a.keys() | r.keys() if k != "acceptance" and a.get(k) != r.get(k)
    )
    changed: dict[str, int] = {}
    foreign: list[str] = []
    non_evidence: list[str] = []
    untouched_order: dict[str, bool] = {}
    for coll in ("batches", "records", "review_unit_records"):
        rows_a = {_row_key(coll, x): x for x in a["acceptance"][coll]}
        rows_r = {_row_key(coll, y): y for y in r["acceptance"][coll]}
        assert len(rows_a) == len(a["acceptance"][coll]), coll
        assert rows_a.keys() == rows_r.keys(), coll
        for key, x in rows_a.items():
            y = rows_r[key]
            if _blank(x) != _blank(y):
                non_evidence.append(f"{coll}:{key}")
            for k in EVIDENCE & x.keys():
                if x[k] != y[k]:
                    changed[f"{coll}.{k}"] = changed.get(f"{coll}.{k}", 0) + 1
                    if x.get("batch_id") not in TOUCHED:
                        foreign.append(f"{coll}:{x.get('batch_id')}")
        untouched_order[coll] = [
            _row_key(coll, x)
            for x in a["acceptance"][coll]
            if x["batch_id"] not in TOUCHED
        ] == [
            _row_key(coll, y)
            for y in r["acceptance"][coll]
            if y["batch_id"] not in TOUCHED
        ]
    others = {k: v for k, v in a["acceptance"].items() if k not in untouched_order}
    return {
        "outside_acceptance_differences": outside,
        "acceptance_equal_after_blanking_evidence": not non_evidence
        and others == {k: r["acceptance"][k] for k in others}
        and a["acceptance"].keys() == r["acceptance"].keys(),
        "other_acceptance_collections_equal": sorted(others),
        "non_evidence_differences": non_evidence[:10],
        "untouched_rows_in_same_order": untouched_order,
        "evidence_changed": changed,
        "evidence_changed_outside_touched": sorted(set(foreign)),
    }


def untouched_equal_prior(prior: bytes, recorded: bytes) -> dict[str, Any]:
    """The untouched batches' acceptance rows equal the C9 successor's, in
    order: their receipts are preserved directly, not via the preview."""
    g, r = json.loads(prior), json.loads(recorded)

    def keep(coll: str, x: dict[str, Any]) -> list[Any]:
        return [row for row in x["acceptance"][coll] if row["batch_id"] not in TOUCHED]

    batches = {row["batch_id"] for row in g["acceptance"]["batches"]}
    return {
        "untouched_batches": len(batches - TOUCHED),
        **{coll: keep(coll, g) == keep(coll, r) for coll in ROWS},
    }


def native_checks(inputs: Any, at: str) -> dict[str, Any]:
    with c.private_store() as db:
        engine = b.create_engine(f"sqlite:///{db}")
        try:
            b.Base.metadata.create_all(engine)
            with b.create_session_factory(engine)() as s:
                binding = inputs.oracle.binding
                corpus = b.load_bound_corpus(
                    s, binding.package_uuid, binding.release_version
                )
                findings = list(
                    b.validate_candidate(
                        b.candidate_from_accepted_inputs(inputs), corpus
                    )
                )
                identified = b.identify_projection(
                    b.candidate_from_accepted_inputs(inputs)
                )
                b.persist_draft(s, identified, now=at)
                s.commit()
                reconstruction = b.verify_reconstruction(s, identified)
                rebuilt = b.reconstruct_candidate(s, identified.projection_uuid)
                b.record_persisted_state_digest(s, identified.projection_uuid)
                s.commit()
                gate = b.run_publication_gate(
                    s, identified.projection_uuid, inputs.oracle
                )
                return {
                    "validate_candidate_findings": findings[:10],
                    "validate_candidate_finding_count": len(findings),
                    "verify_reconstruction": list(reconstruction),
                    "reconstructed_payload_identical": b.projection_payload(rebuilt)
                    == b.projection_payload(identified.candidate),
                    "reidentified_projection": str(
                        b.identify_projection(rebuilt).projection_uuid
                    ),
                    "projection": str(identified.projection_uuid),
                    "payload_hash": identified.payload_hash,
                    "gate_passed": gate.passed,
                    "gate_failures": [f.detail for f in gate.failures][:10],
                }
        finally:
            engine.dispose()


def roundtrip(data: bytes) -> bool:
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "roundtrip.json"
        p.write_bytes(data)
        return b.serialize_accepted_inputs(b.load_accepted_inputs(p)) == data


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--inputs", type=Path, required=True)
    args = parser.parse_args()
    # Points common at the private store copy and pins the C9 proposals.
    accepted = b.private_inputs(args.inputs)
    for path, want in PINS.items():
        got = sha(path.read_bytes())
        print(f"pin {got == want} {path.relative_to(REPO).as_posix()}")
        assert got == want, path
    packet = json.loads(PACKET.read_bytes())
    assert packet["builder_sha256"] == PINS[BUILDER], "packet builder"
    assert packet["preview_sha256"] == PINS[PREVIEW]
    assert packet["oracle_identity"] == ORACLE_IDENTITY
    for batch, (rendered, identity) in PROPOSAL_FILES.items():
        assert packet["batches"][batch]["proposal_identity"] == identity, batch
        assert packet["batches"][batch]["rendered_proposal_sha256"] == rendered
    receipt_text = RECEIPT.read_text("utf-8")
    for needle in (
        ACCEPTED_COMMIT,
        ACCEPTED_PACKET,
        PINS[b.SUCCESSOR],
        PINS[b.C10],
        PINS[PREVIEW],
        PINS[PACKET],
        PINS[BUILDER],
        SCHEMA[1],
        ORACLE_IDENTITY,
        PROJECTION,
        PAYLOAD_HASH,
        *(x for pair in PROPOSAL_FILES.values() for x in pair),
    ):
        assert needle in receipt_text, needle
    receipt = json.loads(RECEIPT_JSON.read_text("utf-8"))
    assert receipt["owner"] == OWNER
    assert receipt["exact_user_message"] == statement()
    assert receipt["receipt_sha256"] == PINS[RECEIPT]
    assert receipt["accepted_commit"] == ACCEPTED_COMMIT

    if TARGET.exists():
        existing = b.load_accepted_inputs(TARGET)
        (at,) = {a.accepted_at for a in existing.acceptances if a.batch_id in TOUCHED}
        mode = "verify"
    else:
        at = datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        assert at > receipt["accepted_on"], at
        mode = "record"
    print("mode", mode, "recording time", at, flush=True)

    inputs, identities = construct(at, accepted)
    data = b.serialize_accepted_inputs(inputs)
    assert b"SIMULATION" not in data, "simulated evidence in the recording"
    report = compare(PREVIEW.read_bytes(), data)
    print(json.dumps(report, indent=1))
    assert not report["outside_acceptance_differences"]
    assert report["acceptance_equal_after_blanking_evidence"]
    assert not report["evidence_changed_outside_touched"]
    assert all(report["untouched_rows_in_same_order"].values())
    untouched = untouched_equal_prior(b.SUCCESSOR.read_bytes(), data)
    print(json.dumps(untouched, indent=1))
    prior_batches = {a.batch_id for a in b.load_accepted_inputs(b.SUCCESSOR).batches}
    assert prior_batches >= TOUCHED
    assert untouched["untouched_batches"] == len(prior_batches) - len(TOUCHED) == 20
    assert all(untouched[coll] for coll in ROWS), untouched
    assert b.oracle_identity(inputs.oracle) == ORACLE_IDENTITY, "oracle identity"
    assert (inputs.oracle.schema_version, inputs.oracle.schema_hash) == SCHEMA
    assert [lf.lift_id for lf in inputs.lifts][-1] == LIFT_ID
    assert roundtrip(data)

    if mode == "record":
        with TARGET.open("xb") as f:
            f.write(data)
        print("wrote", TARGET.relative_to(REPO).as_posix(), flush=True)
    on_disk = TARGET.read_bytes()
    assert on_disk == data, "on-disk successor differs from the reconstruction"

    native = native_checks(b.load_accepted_inputs(TARGET), at)
    print(json.dumps(native, indent=1))
    assert native["validate_candidate_finding_count"] == 0
    assert native["verify_reconstruction"] == []
    assert native["reconstructed_payload_identical"]
    assert native["projection"] == native["reidentified_projection"] == PROJECTION
    assert native["payload_hash"] == PAYLOAD_HASH
    assert native["gate_passed"] and not native["gate_failures"]
    for path in (b.SUCCESSOR, c.G1_PATH, c.PREDECESSOR_PATH, PREVIEW):
        assert sha(path.read_bytes()) == PINS[path], f"{path} changed"

    followup = {
        "mode": mode,
        "recorded_at": at,
        "successor": TARGET.relative_to(REPO).as_posix(),
        "successor_sha256": sha(on_disk),
        "successor_bytes": len(on_disk),
        "prior_successor_sha256_after": sha(b.SUCCESSOR.read_bytes()),
        "reviewed_preview_sha256": PINS[PREVIEW],
        "packet_report_sha256": PINS[PACKET],
        "accepted_commit": ACCEPTED_COMMIT,
        "accepted_packet_report_sha256": ACCEPTED_PACKET,
        "proposal_identities": identities,
        "schema": list(SCHEMA),
        "lifts": [lf.lift_id for lf in inputs.lifts],
        "oracle_identity": ORACLE_IDENTITY,
        "projection": PROJECTION,
        "payload_hash": PAYLOAD_HASH,
        "g1_sha256_after": sha(c.G1_PATH.read_bytes()),
        "predecessor_sha256_after": sha(c.PREDECESSOR_PATH.read_bytes()),
        "comparison_with_reviewed_preview": report,
        "untouched_rows_equal_c9_successor": untouched,
        "native": native,
        "carried_from_packet": [
            "malformed_variants_refused",
            "successor_refused_against_preview",
            "preview_refused_against_successor",
            "preservation",
            "sequencing",
        ],
    }
    FOLLOWUP.write_text(
        json.dumps(followup, indent=1) + "\n", encoding="utf-8", newline="\n"
    )
    print("successor sha256", followup["successor_sha256"])


if __name__ == "__main__":
    main()
