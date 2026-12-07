"""Record the Owner-accepted CRD Issue 15d C13 successor (schema 25).

Run from the repository root with this checkout's ``src`` first on
``PYTHONPATH``:

    PYTHONIOENCODING=utf-8 PYTHONPATH=src python \
        review-15d-m1/recording-c13/record_successor.py --inputs PRIVATE_DIR

Adapted from the C11 recording (``../recording-c11/record_successor.py``),
the last one that recorded a lift. The Owner accepted the packet at
``822b6540`` (``owner-acceptance-2026-12-07.md``). Nothing is rebuilt: the
three accepted C13 proposals are the reviewed preview's rendered files
(``../native-c13/preview/``, git-ignored, pinned by rendered SHA-256 and
proposal identity). On the recorded C12 successor (``9feca735...``, never
modified), in its anchor order, each touched batch is excised (claim-based,
the unchanged ``scripts/excise.py`` against the proposal it was last accepted
from: the committed Foundations proposal, rebound, and the pinned private
``character-origins-feats`` and ``classes`` proposals) and its C13 proposal
accepted natively with ``accept_proposal`` in its place, recording the
registered 24 -> 25 lift. This is the packet builder's own ``chain`` with
real evidence: the Owner as reviewer, the recording time and a rule quoting
the Owner's statement and the pinned identities. The preview, its proposals
and the packet are preserved unchanged.

Write-once: if the successor does not exist it is recorded; if it exists it
is rebuilt from the recording time it carries and must match byte for byte.
Either way the proofs below run and the follow-up is written
(``recorded-followup.json`` when recording; a verify run never overwrites it
and writes ``verify-rerun/recorded-followup.verify.json``):

* pins: C12 successor, G1, predecessor, raw C13, receipt, packet report, the
  packet builder (equal to the report's ``builder_sha256``), the preserved
  preview and its three proposals, the three prior proposals and the store;
* oracle identity and projection (UUID and payload hash) equal the accepted;
* matched by row identity, the recording differs from the preview only in
  ``reviewer``, ``accepted_at`` and ``rule``, and only on the three batches
  (3 batch rules, 1,352 record rows, 80 review-unit rows, the counts the
  packet's preservation proof states); lifts, anchors and every other
  acceptance collection are equal;
* the 21 untouched batches' rows equal the C12 successor's, in order;
* the lifts are C12's plus exactly ``5d-lift-schema-24-to-25``;
* no SIMULATION residue; the C12 successor, G1 and predecessor bytes untouched;
* native ``validate_candidate`` has no findings; persist -> reconstruct ->
  re-identify; the read-only publication gate passes against the recording
  in a private copy of the isolated release store. Nothing is published.

Carried, not rerun (the representation and projection payload equal the
accepted packet's, so they do not depend on the acceptance evidence): the
nine malformed-input refusals, the cross-oracle refusals, the preservation
proof, the older-schema proofs and the source sweep in
``native-c13/reports/c13-preview.json``. Its selection proof asserts that C12
is still selected, so it cannot run once this recording is selected.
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
NATIVE = HERE.parent / "native-c13"
REPO = HERE.parents[1]
sys.path.insert(0, str(NATIVE))

import build_c13_preview as b  # noqa: E402  (asserts schema 25 and its src)

c = b.c
sha = b.sha
PREVIEW_DIR = NATIVE / "preview"
PREVIEW = b.PREVIEW
PACKET = b.REPORT
BUILDER = NATIVE / "build_c13_preview.py"
RECEIPT = HERE / "owner-acceptance-2026-12-07.md"
RECEIPT_JSON = HERE / "owner-acceptance.json"
TARGET = b.COMMITTED_ORACLE_DIR / "srd-5-2-1-corpus-8781d4e0-a3b-c13.json"
FOLLOWUP = HERE / "recorded-followup.json"
VERIFY_FOLLOWUP = HERE / "verify-rerun/recorded-followup.verify.json"

OWNER = "Ravenlok (Owner)"
#: (rendered SHA-256, proposal identity) of each accepted C13 proposal.
PROPOSAL_FILES = {
    "character-creation-foundations": (
        "e4ef239cb59ff303fdc9ad748ed6f3ead7130e19755f58b4f00a116362f331ae",  # pragma: allowlist secret  # noqa: E501
        "5caebb52676ff969450c785a9e4120375a9eddc3189e1465d35a15022ef1a5ae",  # pragma: allowlist secret  # noqa: E501
    ),
    "character-origins-feats": (
        "2aa58b5ddc5d85c0640b08d823165ef2383bd8bb73ceb3685994f16228a578b1",  # pragma: allowlist secret  # noqa: E501
        "236f1cb75e2a44f8075718586425cf60bc380903d0ffc5b8f8feabc5aba14150",  # pragma: allowlist secret  # noqa: E501
    ),
    "classes": (
        "99c619833937c0d871bead3668ee2c6646785945147099477e3bcc0b702baff8",  # pragma: allowlist secret  # noqa: E501
        "8755d637d7cd3faae5c6e09d642b4b3e22f0e70c07c73fc4026b500a3ea3225b",  # pragma: allowlist secret  # noqa: E501
    ),
}
PINS = {
    **b.PINS,  # C12 successor, raw C13, Foundations, native scripts, SRD sources
    c.G1_PATH: c.G1_SHA256,
    c.PREDECESSOR_PATH: c.PREDECESSOR_SHA256,
    RECEIPT: "ae8007fdc12812583dbb032984b82b59090a448688989544e26540bfa1b6bf75",  # pragma: allowlist secret  # noqa: E501
    PACKET: "3ae3bc1e6d480c14285554aa425f99a9d8335a7b52312c3e92d083ff22679ee9",  # pragma: allowlist secret  # noqa: E501
    BUILDER: "8ea7ec8ea5cfbc138d36360ac09e31b5fee719722255b5ad8fc8fc667e8843b8",  # pragma: allowlist secret  # noqa: E501
    PREVIEW: "ceea2a2cddaad69fd4a2ecc1db249694885d65b24714a2f2cc3b8e699f9acd7e",  # pragma: allowlist secret  # noqa: E501
    **{
        PREVIEW_DIR / f"{batch}-C13-PROPOSAL.json": rendered
        for batch, (rendered, _) in PROPOSAL_FILES.items()
    },
}
assert PINS[b.SUCCESSOR].startswith("9feca735") and PINS[b.C13].startswith("d0b0bb4c")
SCHEMA = b.SCHEMA
LIFT_ID = b.LIFT_ID
ORACLE_IDENTITY = "f3bd8e5ac42bdc5682348cdbc92ac37ee2ffb9f824b674a349724c96e824776c"  # pragma: allowlist secret  # noqa: E501
PROJECTION = "9b87c94e-e818-5e4f-9e2a-04f0271c427f"
PAYLOAD_HASH = "bfa9f2082b2d99ed4781f0c8942f4dd15aa787f9ad3761ec29515af0b6e51d8e"  # pragma: allowlist secret  # noqa: E501
#: What the Owner accepted: the packet commit.
ACCEPTED_COMMIT = "822b6540b9efc03d73c7c7bdf851bb7090041c6f"  # pragma: allowlist secret
EVIDENCE = frozenset({"reviewer", "accepted_at", "rule"})
TOUCHED = frozenset(PROPOSAL_FILES)
ROWS = ("batches", "records", "review_unit_records", "schema_anchors")


def statement() -> str:
    """The Owner's message, read from the pinned receipt's quotation."""
    (line,) = re.findall(r"^> (.+)$", RECEIPT.read_text("utf-8"), re.M)
    return line


def rule(at: str) -> str:
    return (
        f"Owner exact acceptance, {OWNER}: {statement()!r} CRD Issue 15d "
        f"(#231) C13 successor, the Hit Point maximum facts (packet "
        f"review-15d-m1/native-c13 at {ACCEPTED_COMMIT} on crd-15d/c13-native, "
        f"report sha256 {PINS[PACKET]}, builder sha256 {PINS[BUILDER]}; Owner "
        f"Decision 2026-12-07, the minimum of 1 on both later-level gains). "
        f"Receipt {RECEIPT.relative_to(REPO).as_posix()} sha256 "
        f"{PINS[RECEIPT]}; raw C13 sha256 {PINS[b.C13]}; reviewed preview "
        f"sha256 {PINS[PREVIEW]}; schema {SCHEMA[0]} {SCHEMA[1]}; oracle "
        f"identity {ORACLE_IDENTITY}; projection {PROJECTION}; recorded {at}"
    )


def construct(at: str, accepted: dict[str, Any]) -> tuple[Any, dict[str, str]]:
    """The packet builder's ``chain``, with the Owner's evidence."""
    base = b.load_accepted_inputs(b.SUCCESSOR)
    anchors = {a.batch_id: a.proposal_identity for a in base.schema_anchors}
    order = [a.batch_id for a in base.schema_anchors if a.batch_id in TOUCHED]
    assert order == list(b.ACCEPTED), order
    identities = {}
    state = base
    for batch in order:
        old_proposal = accepted[batch]
        assert b.proposal_identity(old_proposal) == anchors[batch], batch
        new = b.load_proposal(PREVIEW_DIR / f"{batch}-C13-PROPOSAL.json")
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
    """Recorded vs preview: only the three evidence fields, only on the three.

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
    """The untouched batches' acceptance rows equal the C12 successor's, in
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
    # Points common at the private store copy and pins the prior proposals.
    accepted = b.private_inputs(args.inputs)
    for path, want in PINS.items():
        got = sha(path.read_bytes())
        print(f"pin {got == want} {path.relative_to(REPO).as_posix()}")
        assert got == want, path
    packet = json.loads(PACKET.read_bytes())
    assert packet["builder_sha256"] == PINS[BUILDER], "packet builder"
    assert packet["preview_sha256"] == PINS[PREVIEW]
    assert packet["oracle_identity"] == ORACLE_IDENTITY
    assert packet["schema"] == list(SCHEMA)
    assert packet["touched_batches"] == sorted(TOUCHED)
    assert packet["native"]["projection"] == PROJECTION
    assert packet["native"]["payload_hash"] == PAYLOAD_HASH
    pres = packet["preservation"]
    #: Rows whose evidence the recording re-issues, as the packet counted them.
    evidence_rows = {
        coll: sum(
            pres[f"acceptance.{coll}.{batch}"]["rows_before_after"][1]
            for batch in TOUCHED
        )
        for coll in ("batches", "records", "review_unit_records")
    }
    receipt_text = RECEIPT.read_text("utf-8")
    for needle in (
        ACCEPTED_COMMIT,
        PINS[b.SUCCESSOR],
        PINS[b.C13],
        PINS[PREVIEW],
        PINS[PACKET],
        PINS[BUILDER],
        SCHEMA[1],
        LIFT_ID,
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
    assert receipt["accepted_packet_report_sha256"] == PINS[PACKET]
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
    assert evidence_rows == {"batches": 3, "records": 1352, "review_unit_records": 80}
    untouched = untouched_equal_prior(b.SUCCESSOR.read_bytes(), data)
    print(json.dumps(untouched, indent=1))
    prior_batches = {a.batch_id for a in base.batches}
    assert prior_batches >= TOUCHED
    assert untouched["untouched_batches"] == len(prior_batches) - len(TOUCHED) == 21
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
        "accepted_packet_report_sha256": PINS[PACKET],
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
        "untouched_rows_equal_c12_successor": untouched,
        "native": native,
        "carried_from_packet": [
            "native.malformed_variants",
            "native.c12_lifted_refused_against_preview",
            "native.preview_refused_against_c12_lifted",
            "preservation",
            "older_schemas",
            "sweep",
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
