"""Record the Owner-accepted CRD Issue 15d C14 successor (schema 26).

Run from the repository root (the packet builder puts this checkout's ``src``
first on the path and asserts it):

    python review-15d-m1/recording-c14/record_successor.py \
        --inputs PRIVATE_DIR --proposal FOUNDATIONS_C13_PROPOSAL

Adapted from the C13 recording (``../recording-c13/record_successor.py``).
The Owner accepted the packet at ``ee894b31``, the reviewed head of the preview
branch ``crd-15d/advancement-authority`` (``owner-acceptance-2026-12-07.md``);
this recording runs on ``crd-15d/c14-recording``, branched from that commit.
Nothing is rebuilt: the accepted C14 proposal is the reviewed preview's
rendered file (``../native-c14/preview/``, git-ignored, pinned by rendered
SHA-256 and proposal identity). On the recorded C13 successor (``61dd5661...``,
never modified) the one touched batch, ``character-creation-foundations``, is
excised (claim-based, the unchanged ``scripts/excise.py``, against the
proposal C13 was recorded from: ``--proposal``, pinned) and its C14 proposal
accepted natively with ``accept_proposal`` in its place, recording the
registered 25 -> 26 lift. This is the packet builder's own ``accept`` with
real evidence: the Owner as reviewer, the recording time and a rule quoting
the Owner's statement and the pinned identities. The preview, its proposal
and the packet are preserved unchanged.

Write-once: if the successor does not exist it is recorded; if it exists it
is rebuilt from the recording time it carries and must match byte for byte.
Either way the proofs below run and the follow-up is written
(``recorded-followup.json`` when recording; a verify run never overwrites it
and writes ``verify-rerun/recorded-followup.verify.json``):

* pins: C13 successor, G1, predecessor, raw C14, receipt, packet report, delta
  report, the packet builder (equal to the report's ``builder_sha256``), the
  preserved preview and its proposal, the prior proposal and the store;
* oracle identity and projection (UUID and payload hash) equal the accepted;
* matched by row identity, the recording differs from the preview only in
  ``reviewer``, ``accepted_at`` and ``rule``, and only on the one batch (the
  row counts the packet's preservation proof states: 1 batch, 152 record and
  11 review-unit rows); lifts, anchors and every other acceptance collection
  are equal;
* the 23 untouched batches' rows equal the C13 successor's, in order;
* the lifts are C13's plus exactly ``5d-lift-schema-25-to-26``;
* no SIMULATION residue; the C13 successor, G1 and predecessor bytes untouched;
* native ``validate_candidate`` has no findings; persist -> reconstruct ->
  re-identify; the read-only publication gate passes against the recording
  in a private copy of the isolated release store. Nothing is published.

Carried, not rerun (the representation and projection payload equal the
accepted packet's, so they do not depend on the acceptance evidence): the
eight malformed-input refusals, the cross-oracle refusals, the replay
control, the preservation proof, the older-schema proofs, the source sweep and
the advancement cases in ``native-c14/reports/c14-preview.json``, and the
independent ``c14-delta.json``. Its selection proof asserts that C13 is still
selected, so it cannot run once this recording is selected.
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
NATIVE = HERE.parent / "native-c14"
REPO = HERE.parents[1]
sys.path.insert(0, str(NATIVE))

import build_c14_preview as b  # noqa: E402  (asserts schema 26 and its src)

c = b.c
sha = b.sha
PREVIEW = b.PREVIEW
PACKET = b.REPORT
DELTA = NATIVE / "reports/c14-delta.json"
BUILDER = NATIVE / "build_c14_preview.py"
RECEIPT = HERE / "owner-acceptance-2026-12-07.md"
RECEIPT_JSON = HERE / "owner-acceptance.json"
TARGET = b.COMMITTED_ORACLE_DIR / "srd-5-2-1-corpus-8781d4e0-a3b-c14.json"
FOLLOWUP = HERE / "recorded-followup.json"
VERIFY_FOLLOWUP = HERE / "verify-rerun/recorded-followup.verify.json"

OWNER = "Ravenlok (Owner)"
BATCH = b.BATCH
#: (rendered SHA-256, proposal identity) of the accepted C14 proposal.
PROPOSAL_FILES = {
    BATCH: (
        "57d5c7a396780a8aa5176bf71126f8a9dde3b6af7701946452027f27580a1191",  # pragma: allowlist secret  # noqa: E501
        "019b80189ee7784ab3b4e8f23ba74a55ff4a9c57ca265261911a249849810a9e",  # pragma: allowlist secret  # noqa: E501
    ),
}
PINS = {
    **b.PINS,  # C13 successor, raw C14, native scripts, SRD sources
    c.G1_PATH: c.G1_SHA256,
    c.PREDECESSOR_PATH: c.PREDECESSOR_SHA256,
    RECEIPT: "e6220ee435dab6ca754f22ce81f05010fbe06a32f1959ed2f7b86969f5cf083c",  # pragma: allowlist secret  # noqa: E501
    PACKET: "61c62df0d199534e2f1fd69341b9b83ad9b0cd2363f2b337a43c34d46cea18ae",  # pragma: allowlist secret  # noqa: E501
    DELTA: "bfdc17e48669d3593fbd8b6c009e35f23c4fbf4a91405846229d22507663b3b2",  # pragma: allowlist secret  # noqa: E501
    BUILDER: "7cff82ef5d82a24cf05205519b933bb5271662cb0dac729b0ebe566b35daca7d",  # pragma: allowlist secret  # noqa: E501
    PREVIEW: "94154f5d68e5209ea795897c0cebac303de90adf5d013e1389273f30f71a2f16",  # pragma: allowlist secret  # noqa: E501
    b.PROPOSAL: PROPOSAL_FILES[BATCH][0],
}
assert PINS[b.SUCCESSOR].startswith("61dd5661") and PINS[b.C14].startswith("225ba4b0")
SCHEMA = b.SCHEMA
LIFT_ID = b.LIFT_ID
ORACLE_IDENTITY = "a05cedfb07604c3c728503ffa3dab04a7f555c3f50720e2e92602608df9a3210"  # pragma: allowlist secret  # noqa: E501
PROJECTION = "0c04114b-1e10-5eca-807c-176a5e0c124a"
PAYLOAD_HASH = "a902c8738f06efc6b96be63c7345b1c0d5de0f3f50b03394f2f71f2d7f9fc867"  # pragma: allowlist secret  # noqa: E501
#: What the Owner accepted: the packet commit, the reviewed head of the
#: preview branch (the recording runs on its own branch from this commit).
ACCEPTED_COMMIT = "ee894b31d10fc38fd664576d0a4285e5b62129c1"  # pragma: allowlist secret
ACCEPTED_BRANCH = "crd-15d/advancement-authority"
RECORDING_BRANCH = "crd-15d/c14-recording"
#: The Owner's exact message (the receipt's quotation must equal it).
OWNER_MESSAGE = (
    "Have Claude Code CLI record C14 at ee894b31 under schema 26 and recertify "
    "the affected behavior. You can approve future recordings of verified SRD "
    "data. Keep reviewing 15d and stop only for a genuine Owner Decision or a "
    "merge-ready PR."
)
EVIDENCE = frozenset({"reviewer", "accepted_at", "rule"})
TOUCHED = frozenset(PROPOSAL_FILES)
ROWS = ("batches", "records", "review_unit_records", "schema_anchors")


def statement() -> str:
    """The Owner's message, read from the pinned receipt's quotation."""
    (line,) = re.findall(r"^> (.+)$", RECEIPT.read_text("utf-8"), re.M)
    assert line == OWNER_MESSAGE, line
    return line


def rule(at: str) -> str:
    return (
        f"Owner exact acceptance, {OWNER}: {statement()!r} CRD Issue 15d "
        f"(#231) C14 successor, the Character Advancement table (packet "
        f"review-15d-m1/native-c14 at {ACCEPTED_COMMIT} on {ACCEPTED_BRANCH}, "
        f"report sha256 {PINS[PACKET]}, builder sha256 {PINS[BUILDER]}). "
        f"Receipt {RECEIPT.relative_to(REPO).as_posix()} sha256 "
        f"{PINS[RECEIPT]}; raw C14 sha256 {PINS[b.C14]}; reviewed preview "
        f"sha256 {PINS[PREVIEW]}; schema {SCHEMA[0]} {SCHEMA[1]}; oracle "
        f"identity {ORACLE_IDENTITY}; projection {PROJECTION}; recorded {at}"
    )


def construct(at: str, accepted: Any) -> tuple[Any, dict[str, str]]:
    """The packet builder's ``accept``, with the Owner's evidence."""
    base = b.load_accepted_inputs(b.SUCCESSOR)
    (anchor,) = [a for a in base.schema_anchors if a.batch_id == BATCH]
    assert anchor.proposal_identity == b.proposal_identity(accepted)
    new = b.load_proposal(b.PROPOSAL)
    assert b.proposal_identity(new) == PROPOSAL_FILES[BATCH][1]
    assert (new.schema_version, new.schema_hash) == SCHEMA
    (old,) = [x for x in base.batches if x.batch_id == BATCH]
    excised, _ = b.excise(base, {BATCH: accepted.proposed_representation})
    state = b.accept_proposal(
        new,
        batch_id=BATCH,
        resolved_scope=old.resolved_scope,
        resolved_review_units=tuple(u.unit_id for u in new.proposed_review_units),
        prior=excised,
        rule=rule(at),
        reviewer=OWNER,
        accepted_at=at,
    )
    return state, {BATCH: PROPOSAL_FILES[BATCH][1]}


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
    """Recorded vs preview: only the three evidence fields, only on the batch.

    Evidence rows are serialized in canonical order, which reads the row
    content -- ``accepted_at`` included -- so rows are matched by identity;
    the untouched rows' own order is checked separately. Every other
    acceptance collection (lifts, schema anchors, ...) must be equal as is.
    """
    a, r = json.loads(preview), json.loads(recorded)
    outside = sorted(
        k for k in a.keys() | r.keys() if k != "acceptance" and a.get(k) != r.get(k)
    )
    changed: dict[str, int] = {}
    rows_changed: dict[str, int] = {}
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
            if x != y:
                rows_changed[coll] = rows_changed.get(coll, 0) + 1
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
        "evidence_rows_changed": rows_changed,
        "evidence_changed_outside_touched": sorted(set(foreign)),
    }


def untouched_equal_prior(prior: bytes, recorded: bytes) -> dict[str, Any]:
    """The untouched batches' acceptance rows equal the C13 successor's, in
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
                    "validate_candidate_findings": [str(f) for f in findings[:10]],
                    "validate_candidate_finding_count": len(findings),
                    "verify_reconstruction": [str(x) for x in reconstruction],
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
    parser.add_argument("--proposal", type=Path, required=True)
    args = parser.parse_args()
    # Points common at the private store copy and pins the prior proposal.
    accepted = b.private_inputs(args.inputs, args.proposal)
    for path, want in PINS.items():
        got = sha(path.read_bytes())
        print(f"pin {got == want} {path.relative_to(REPO).as_posix()}")
        assert got == want, path
    packet = json.loads(PACKET.read_bytes())
    assert packet["builder_sha256"] == PINS[BUILDER], "packet builder"
    assert packet["preview_sha256"] == PINS[PREVIEW]
    assert packet["oracle_identity"] == ORACLE_IDENTITY
    assert packet["schema"] == list(SCHEMA)
    assert packet["touched_batch"] == BATCH
    assert packet["batch"]["proposal_identity"] == PROPOSAL_FILES[BATCH][1]
    assert packet["batch"]["rendered_proposal_sha256"] == PROPOSAL_FILES[BATCH][0]
    assert packet["native"]["projection"] == PROJECTION
    assert packet["native"]["payload_hash"] == PAYLOAD_HASH
    pres = packet["preservation"]
    #: Rows whose evidence the recording re-issues, as the packet counted them.
    evidence_rows = {
        coll: pres[f"acceptance.{coll}.{BATCH}"]["rows_before_after"][1]
        for coll in ("batches", "records", "review_unit_records")
    }
    delta = json.loads(DELTA.read_bytes())
    assert PINS[PREVIEW] in json.dumps(delta), "delta report names the preview"
    receipt_text = RECEIPT.read_text("utf-8")
    for needle in (
        ACCEPTED_COMMIT,
        PINS[b.SUCCESSOR],
        PINS[b.C14],
        PINS[PREVIEW],
        PINS[PACKET],
        PINS[DELTA],
        PINS[BUILDER],
        SCHEMA[1],
        LIFT_ID,
        ORACLE_IDENTITY,
        PROJECTION,
        PAYLOAD_HASH,
        *PROPOSAL_FILES[BATCH],
    ):
        assert needle in receipt_text, needle
    receipt = json.loads(RECEIPT_JSON.read_text("utf-8"))
    assert receipt["owner"] == OWNER
    assert receipt["exact_user_message"] == statement()
    assert receipt["receipt_sha256"] == PINS[RECEIPT]
    assert receipt["accepted_commit"] == ACCEPTED_COMMIT
    assert receipt["accepted_branch"] == ACCEPTED_BRANCH
    assert receipt["recording_branch"] == RECORDING_BRANCH
    assert ACCEPTED_BRANCH in receipt_text and RECORDING_BRANCH in receipt_text
    assert receipt["accepted_packet_report_sha256"] == PINS[PACKET]
    assert receipt["accepted_delta_report_sha256"] == PINS[DELTA]
    assert receipt["reviewed_preview_sha256"] == PINS[PREVIEW]
    assert receipt["lift"] == LIFT_ID and receipt["schema"] == list(SCHEMA)
    assert {
        batch: (e["rendered_sha256"], e["proposal_identity"])
        for batch, e in receipt["proposals"].items()
    } == PROPOSAL_FILES

    if TARGET.exists():
        existing = b.load_accepted_inputs(TARGET)
        (at,) = {a.accepted_at for a in existing.acceptances if a.batch_id in TOUCHED}
        mode = "verify"
    else:
        at = datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        assert at > receipt["accepted_on"], at
        mode = "record"
    print("mode", mode, "recording time", at, flush=True)

    base = b.load_accepted_inputs(b.SUCCESSOR)
    inputs, identities = construct(at, accepted)
    data = b.serialize_accepted_inputs(inputs)
    assert b"SIMULATION" not in data, "simulated evidence in the recording"
    report = compare(PREVIEW.read_bytes(), data)
    print(json.dumps(report, indent=1))
    assert not report["outside_acceptance_differences"]
    assert report["acceptance_equal_after_blanking_evidence"]
    assert not report["evidence_changed_outside_touched"]
    assert all(report["untouched_rows_in_same_order"].values())
    assert report["evidence_rows_changed"] == evidence_rows, evidence_rows
    assert evidence_rows == {"batches": 1, "records": 152, "review_unit_records": 11}
    untouched = untouched_equal_prior(b.SUCCESSOR.read_bytes(), data)
    print(json.dumps(untouched, indent=1))
    prior_batches = {a.batch_id for a in base.batches}
    assert prior_batches >= TOUCHED
    assert untouched["untouched_batches"] == len(prior_batches) - len(TOUCHED) == 23
    assert all(untouched[coll] for coll in ROWS), untouched
    assert b.oracle_identity(inputs.oracle) == ORACLE_IDENTITY, "oracle identity"
    assert (inputs.oracle.schema_version, inputs.oracle.schema_hash) == SCHEMA
    lifts = [lf.lift_id for lf in inputs.lifts]
    assert lifts == [lf.lift_id for lf in base.lifts] + [LIFT_ID], lifts
    assert lifts == packet["lifts"]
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
        "accepted_commit": ACCEPTED_COMMIT,
        "accepted_branch": ACCEPTED_BRANCH,
        "recording_branch": RECORDING_BRANCH,
        "receipt_sha256": PINS[RECEIPT],
        "accepted_packet_report_sha256": PINS[PACKET],
        "accepted_delta_report_sha256": PINS[DELTA],
        "accepted_builder_sha256": PINS[BUILDER],
        "proposal_identities": identities,
        "schema": list(SCHEMA),
        "lifts": lifts,
        "oracle_identity": ORACLE_IDENTITY,
        "projection": PROJECTION,
        "payload_hash": PAYLOAD_HASH,
        "g1_sha256_after": sha(c.G1_PATH.read_bytes()),
        "predecessor_sha256_after": sha(c.PREDECESSOR_PATH.read_bytes()),
        "comparison_with_reviewed_preview": report,
        "untouched_rows_equal_c13_successor": untouched,
        "native": native,
        "carried_from_packet": [
            "native.malformed_variants",
            "native.c13_lifted_refused_against_preview",
            "native.preview_refused_against_c13_lifted",
            "native.advancement_cases",
            "replay_control",
            "preservation",
            "older_schemas",
            "sweep",
            "c14-delta.json",
        ],
    }
    out = FOLLOWUP if mode == "record" else VERIFY_FOLLOWUP
    out.parent.mkdir(exist_ok=True)
    out.write_text(
        json.dumps(followup, indent=1) + "\n", encoding="utf-8", newline="\n"
    )
    print("successor sha256", followup["successor_sha256"])


if __name__ == "__main__":
    main()
