"""Record the Owner-accepted CRD Issue 15d C12 successor (schema 24, no lift).

Run from the repository root with this checkout's ``src`` first on
``PYTHONPATH``:

    PYTHONIOENCODING=utf-8 PYTHONPATH=src python \
        review-15d-m1/recording-c12/record_successor.py --inputs PRIVATE_DIR

Adapted from the C11 recording (``../recording-c11/record_successor.py``).
The Owner accepted the packet at ``ea6e5e7`` (``owner-acceptance-2026-12-06.md``).
Nothing is rebuilt: the accepted C12 ``monsters`` proposal is the reviewed
preview's rendered file (``../native-c12/preview/``, git-ignored, pinned by
rendered SHA-256 and proposal identity). On the recorded C11 successor
(``787e3068...``, never modified) the ``monsters`` batch is excised
(claim-based, the unchanged ``scripts/excise.py`` against the C11 proposal it
was last accepted from, read from the pinned private copy) and its C12
proposal accepted natively with ``accept_proposal`` in its place. Schema 24
is kept, so no lift is recorded. This is the packet builder's own ``chain``
with real evidence: the Owner as reviewer, the recording time and a rule
quoting the Owner's statement and the pinned identities. The preview, its
proposal and the packet are preserved unchanged.

Write-once: if the successor does not exist it is recorded; if it exists it
is rebuilt from the recording time it carries and must match byte for byte.
Either way the proofs below run and ``recorded-followup.json`` is written:

* pins: C11 successor, G1, predecessor, raw C12, receipt, packet report, the
  packet builder (equal to the report's ``builder_sha256``), the preserved
  preview and its proposal, the prior proposal and the store copy;
* oracle identity and projection (UUID and payload hash) equal the accepted;
* matched by row identity, the recording differs from the preview only in
  ``reviewer``, ``accepted_at`` and ``rule``, and only on ``monsters`` (1
  batch rule, 3,139 record rows, 414 review-unit rows); lifts, anchors and
  every other acceptance collection are equal;
* the 23 untouched batches' rows equal the C11 successor's, in order;
* no SIMULATION residue; the C11 successor, G1 and predecessor bytes untouched;
* native ``validate_candidate`` has no findings; persist -> reconstruct ->
  re-identify; the read-only publication gate passes against the recording
  in a private copy of the isolated release store. Nothing is published.

Carried, not rerun (the representation and projection payload equal the
accepted packet's, so they do not depend on the acceptance evidence): the
five malformed-input refusals, the cross-oracle refusals, the preservation
proof and the source sweep in ``native-c12/reports/c12-preview.json``. Its
selection proof asserts that C11 is still selected, so it cannot run once
this recording is selected.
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
NATIVE = HERE.parent / "native-c12"
REPO = HERE.parents[1]
sys.path.insert(0, str(NATIVE))

import build_c12_preview as b  # noqa: E402  (asserts schema 24 and its src)

c = b.c
sha = b.sha
PREVIEW = b.PREVIEW
PACKET = b.REPORT
BUILDER = NATIVE / "build_c12_preview.py"
RECEIPT = HERE / "owner-acceptance-2026-12-06.md"
RECEIPT_JSON = HERE / "owner-acceptance.json"
TARGET = b.COMMITTED_ORACLE_DIR / "srd-5-2-1-corpus-8781d4e0-a3b-c12.json"
FOLLOWUP = HERE / "recorded-followup.json"

OWNER = "Ravenlok (Owner)"
BATCH = b.BATCH
#: Rendered SHA-256 and proposal identity of the accepted C12 proposal.
PROPOSAL_RENDERED = "ac402ec0be70b367be85de0d14f671191ce0b35dab192e74e43c4c5b7524c93c"  # pragma: allowlist secret  # noqa: E501
PROPOSAL_IDENTITY = "41e7e0ddbe1c4f9b05e95282a270ab4b075e9b1ff70959de202b05996d7279fe"  # pragma: allowlist secret  # noqa: E501
PINS = {
    b.SUCCESSOR: "787e3068414cee81ef6c768f72f1f33b960de885bc01e850161068327c0228af",  # pragma: allowlist secret  # noqa: E501
    c.G1_PATH: c.G1_SHA256,
    c.PREDECESSOR_PATH: c.PREDECESSOR_SHA256,
    b.C12: "7ee357028e901bcb276be0195afe90995b1d0c6ff052680519c8e5f0f44469b8",  # pragma: allowlist secret  # noqa: E501
    RECEIPT: "1d37d849516878a075b8f48fffa07459fd00cd8322bcd1f84f89bed90653217a",  # pragma: allowlist secret  # noqa: E501
    PACKET: "c2be36d519472a69e3a04603c98c8624814488790a386347f3688f6beda72f24",  # pragma: allowlist secret  # noqa: E501
    BUILDER: "e82514aef1102b87078d84e2db739faa2a69d2efb3059b381dc000c0d4433093",  # pragma: allowlist secret  # noqa: E501
    PREVIEW: "fb7b9a5462d3905e8050a852133e96f33b1c7bc62d2689c1e777fd72c528f39c",  # pragma: allowlist secret  # noqa: E501
    b.PROPOSAL: PROPOSAL_RENDERED,
}
SCHEMA = b.SCHEMA
ORACLE_IDENTITY = "11a613a5e846bcc18ec3f2259986db872123e71363731f1d5d1e949bcc92f444"  # pragma: allowlist secret  # noqa: E501
PROJECTION = "1093cf94-6d8c-5cf5-8573-ef7025bd6fa6"
PAYLOAD_HASH = "6180b7716b9809e7df471d3e4cde1a47e63dcb313dd0d84fdd5aff9f2174601d"  # pragma: allowlist secret  # noqa: E501
#: What the Owner accepted: the packet commit.
ACCEPTED_COMMIT = "ea6e5e7aa79930ce867d9375a55f59da3d021d76"  # pragma: allowlist secret
EVIDENCE = frozenset({"reviewer", "accepted_at", "rule"})
TOUCHED = frozenset({BATCH})
ROWS = ("batches", "records", "review_unit_records", "schema_anchors")
#: Rows of ``monsters`` whose evidence the recording re-issues (the packet's
#: preservation proof counts the same rows against C11).
EVIDENCE_ROWS = {"batches": 1, "records": 3139, "review_unit_records": 414}


def statement() -> str:
    """The Owner's message, read from the pinned receipt's quotation."""
    (line,) = re.findall(r"^> (.+)$", RECEIPT.read_text("utf-8"), re.M)
    return line


def rule(at: str) -> str:
    return (
        f"Owner exact acceptance, {OWNER}: {statement()!r} CRD Issue 15d "
        f"(#231) C12 successor, the three while-in-sunlight Disadvantage facts "
        f"(packet review-15d-m1/native-c12 at {ACCEPTED_COMMIT} on "
        f"crd-15d/combat-entry, report sha256 {PINS[PACKET]}, builder sha256 "
        f"{PINS[BUILDER]}). Receipt {RECEIPT.relative_to(REPO).as_posix()} "
        f"sha256 {PINS[RECEIPT]}; raw C12 sha256 {PINS[b.C12]}; reviewed "
        f"preview sha256 {PINS[PREVIEW]}; schema {SCHEMA[0]} {SCHEMA[1]}; oracle "
        f"identity {ORACLE_IDENTITY}; projection {PROJECTION}; recorded {at}"
    )


def construct(at: str, accepted: Path) -> Any:
    """The packet builder's ``chain``, with the Owner's evidence."""
    base = b.load_accepted_inputs(b.SUCCESSOR)
    (anchor,) = [a for a in base.schema_anchors if a.batch_id == BATCH]
    old_proposal = b.load_proposal(accepted)
    assert b.proposal_identity(old_proposal) == anchor.proposal_identity
    new = b.load_proposal(b.PROPOSAL)
    assert b.proposal_identity(new) == PROPOSAL_IDENTITY
    assert (new.schema_version, new.schema_hash) == SCHEMA
    (old,) = [x for x in base.batches if x.batch_id == BATCH]
    excised, _ = b.excise(base, {BATCH: old_proposal.proposed_representation})
    return b.accept_proposal(
        new,
        batch_id=BATCH,
        resolved_scope=old.resolved_scope,
        resolved_review_units=tuple(u.unit_id for u in new.proposed_review_units),
        prior=excised,
        rule=rule(at),
        reviewer=OWNER,
        accepted_at=at,
    )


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
    """Recorded vs preview: only the three evidence fields, only on ``monsters``.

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
    """The untouched batches' acceptance rows equal the C11 successor's, in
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
    # Points common at the private store copy and pins the prior proposal.
    accepted = b.private_inputs(args.inputs)
    for path, want in PINS.items():
        got = sha(path.read_bytes())
        print(f"pin {got == want} {path.relative_to(REPO).as_posix()}")
        assert got == want, path
    packet = json.loads(PACKET.read_bytes())
    assert packet["builder_sha256"] == PINS[BUILDER], "packet builder"
    assert packet["preview_sha256"] == PINS[PREVIEW]
    assert packet["oracle_identity"] == ORACLE_IDENTITY
    assert packet["touched_batch"] == BATCH
    assert packet["built"]["proposal_identity"] == PROPOSAL_IDENTITY
    assert packet["built"]["rendered_proposal_sha256"] == PROPOSAL_RENDERED
    assert packet["native"]["projection"] == PROJECTION
    assert packet["native"]["payload_hash"] == PAYLOAD_HASH
    receipt_text = RECEIPT.read_text("utf-8")
    for needle in (
        ACCEPTED_COMMIT,
        PINS[b.SUCCESSOR],
        PINS[b.C12],
        PINS[PREVIEW],
        PINS[PACKET],
        PINS[BUILDER],
        SCHEMA[1],
        ORACLE_IDENTITY,
        PROJECTION,
        PAYLOAD_HASH,
        PROPOSAL_IDENTITY,
        PROPOSAL_RENDERED,
    ):
        assert needle in receipt_text, needle
    receipt = json.loads(RECEIPT_JSON.read_text("utf-8"))
    assert receipt["owner"] == OWNER
    assert receipt["exact_user_message"] == statement()
    assert receipt["receipt_sha256"] == PINS[RECEIPT]
    assert receipt["accepted_commit"] == ACCEPTED_COMMIT
    assert receipt["accepted_packet_report_sha256"] == PINS[PACKET]
    assert receipt["reviewed_preview_sha256"] == PINS[PREVIEW]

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
    inputs = construct(at, accepted)
    data = b.serialize_accepted_inputs(inputs)
    assert b"SIMULATION" not in data, "simulated evidence in the recording"
    report = compare(PREVIEW.read_bytes(), data)
    print(json.dumps(report, indent=1))
    assert not report["outside_acceptance_differences"]
    assert report["acceptance_equal_after_blanking_evidence"]
    assert not report["evidence_changed_outside_touched"]
    assert all(report["untouched_rows_in_same_order"].values())
    changed = report["evidence_changed"]
    assert {k.split(".")[0] for k in changed} == set(EVIDENCE_ROWS), changed
    assert all(n == EVIDENCE_ROWS[k.split(".")[0]] for k, n in changed.items()), changed
    untouched = untouched_equal_prior(b.SUCCESSOR.read_bytes(), data)
    print(json.dumps(untouched, indent=1))
    prior_batches = {a.batch_id for a in base.batches}
    assert prior_batches >= TOUCHED
    assert untouched["untouched_batches"] == len(prior_batches) - 1 == 23
    assert all(untouched[coll] for coll in ROWS), untouched
    assert b.oracle_identity(inputs.oracle) == ORACLE_IDENTITY, "oracle identity"
    assert (inputs.oracle.schema_version, inputs.oracle.schema_hash) == SCHEMA
    lifts = [lf.lift_id for lf in inputs.lifts]
    assert lifts == [lf.lift_id for lf in base.lifts], "C12 records no lift"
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
        "proposal_identities": {BATCH: PROPOSAL_IDENTITY},
        "schema": list(SCHEMA),
        "lifts": lifts,
        "oracle_identity": ORACLE_IDENTITY,
        "projection": PROJECTION,
        "payload_hash": PAYLOAD_HASH,
        "g1_sha256_after": sha(c.G1_PATH.read_bytes()),
        "predecessor_sha256_after": sha(c.PREDECESSOR_PATH.read_bytes()),
        "comparison_with_reviewed_preview": report,
        "untouched_rows_equal_c11_successor": untouched,
        "native": native,
        "carried_from_packet": [
            "malformed_variants",
            "c11_refused_against_preview",
            "preview_refused_against_c11",
            "preservation",
            "sweep",
        ],
    }
    FOLLOWUP.write_text(
        json.dumps(followup, indent=1) + "\n", encoding="utf-8", newline="\n"
    )
    print("successor sha256", followup["successor_sha256"])


if __name__ == "__main__":
    main()
