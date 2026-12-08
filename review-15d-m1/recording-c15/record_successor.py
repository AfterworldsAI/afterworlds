"""Record the Codex-approved CRD Issue 15d C15 successor (schema 27).

Run from the repository root (the packet builder puts this checkout's ``src``
first on the path and asserts it):

    python review-15d-m1/recording-c15/record_successor.py --inputs PRIVATE_DIR \
        --classes CLASSES_C13_PROPOSAL --foundations FOUNDATIONS_C14_PROPOSAL

Adapted from the C13 recording (``../recording-c13/record_successor.py``, the
last multi-batch one) with the C14 recording's receipt and delta pins. Codex
approved the packet at ``7fa8d956`` under the Owner's standing delegation
(``codex-approval-2026-12-08.md``); the approver is Codex, not the Owner.
Nothing is rebuilt: the two approved C15 proposals are the reviewed preview's
rendered files (``../native-c15/preview/``, git-ignored, pinned by rendered
SHA-256 and proposal identity). On the recorded C14 successor (``dfbf56ea...``,
never modified), in its anchor order (``classes``, then
``character-creation-foundations``), each touched batch is excised
(claim-based, the unchanged ``scripts/excise.py``, against the proposal it was
last accepted from: classes from C13, Foundations from C14, both pinned) and
its C15 proposal accepted natively with ``accept_proposal`` in its place,
recording the registered 26 -> 27 lift. This is the packet builder's own
``chain`` with real evidence: the approver, the recording time and a rule
quoting the approval sentence and the pinned identities.

Write-once: if the successor does not exist it is recorded; if it exists it
is rebuilt from the recording time it carries and must match byte for byte.
Either way the proofs below run and the follow-up is written
(``recorded-followup.json`` when recording; a verify run never overwrites it
and writes ``verify-rerun/recorded-followup.verify.json``):

* pins: C14 successor, G1, predecessor, raw C15, receipt, packet report, delta
  report, the packet builder (equal to the report's ``builder_sha256``), the
  preserved preview and its two proposals, the two prior proposals and the
  store. The in-repository pins and the receipt are checked first, before any
  private input is read;
* oracle identity and projection (UUID and payload hash) equal the approved;
* matched by row identity, the recording differs from the preview only in
  ``reviewer``, ``accepted_at`` and ``rule``, and only on the two batches (2
  batch rules, 1,180 record rows, 47 review-unit rows, the counts the packet's
  preservation proof states); lifts, anchors and every other acceptance
  collection are equal;
* the 22 untouched batches' rows equal the C14 successor's, in order;
* the lifts are C14's plus exactly ``5d-lift-schema-26-to-27``;
* no SIMULATION residue; the C14 successor, G1 and predecessor bytes untouched;
* native ``validate_candidate`` has no findings; persist -> reconstruct ->
  re-identify; the read-only publication gate passes against the recording
  in a private copy of the isolated release store. Nothing is published.

Carried, not rerun (the representation and projection payload equal the
approved packet's, so they do not depend on the acceptance evidence): the
sixteen malformed-input refusals, the schema-26 refusals, the entry cases,
the cross-oracle refusals, the replay control, the preservation proof, the
older-schema proofs and the source sweep in ``native-c15/reports/
c15-preview.json``, and the independent ``c15-delta.json``. Its selection
proof asserts that C14 is still selected, so it cannot run once this
recording is selected.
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
NATIVE = HERE.parent / "native-c15"
REPO = HERE.parents[1]
sys.path.insert(0, str(NATIVE))

import build_c15_preview as b  # noqa: E402  (asserts schema 27 and its src)

c = b.c
sha = b.sha
PREVIEW_DIR = NATIVE / "preview"
PREVIEW = b.PREVIEW
PACKET = b.REPORT
DELTA = NATIVE / "reports/c15-delta.json"
BUILDER = NATIVE / "build_c15_preview.py"
RECEIPT = HERE / "codex-approval-2026-12-08.md"
RECEIPT_JSON = HERE / "codex-approval.json"
TARGET = b.COMMITTED_ORACLE_DIR / "srd-5-2-1-corpus-8781d4e0-a3b-c15.json"
FOLLOWUP = HERE / "recorded-followup.json"
VERIFY_FOLLOWUP = HERE / "verify-rerun/recorded-followup.verify.json"

#: Codex approved this recording; the Owner delegated, but did not approve it.
APPROVER = "Codex (under Owner delegation)"
#: (rendered SHA-256, proposal identity) of each approved C15 proposal, in
#: the successor's anchor order.
PROPOSAL_FILES = {
    "classes": (
        "52e9acde99a2107edd9956b0cfb13a95a8222fb7939ddccda5113866dfd0dbe7",  # pragma: allowlist secret  # noqa: E501
        "a1da46fa68ce12d89bf4cec2e76b3d5c088a0d12e5a971fed78040878c122581",  # pragma: allowlist secret  # noqa: E501
    ),
    "character-creation-foundations": (
        "4aadfa18124bd4079c4d1b0dd82556c670ced1eaa4b800797a883ec1062611cf",  # pragma: allowlist secret  # noqa: E501
        "af2a47b655c34aca1f916f4626eb5a41dd3a347f42a2a704db89e4f6fd5cfb80",  # pragma: allowlist secret  # noqa: E501
    ),
}
#: In the checkout: checked before any private input is read.
REPO_PINS = {
    **b.PINS,  # C14 successor, raw C15, matrices, native scripts, SRD sources
    c.G1_PATH: c.G1_SHA256,
    c.PREDECESSOR_PATH: c.PREDECESSOR_SHA256,
    RECEIPT: "dda8c07195d4717487dcb7cfa57f7c2e2a65c3538faaae75e22966c2df010c93",  # pragma: allowlist secret  # noqa: E501
    PACKET: "504b3568d1017d6f81972e79681f6f29152e4c1a0bdc75d47ebce7e0854240fa",  # pragma: allowlist secret  # noqa: E501
    DELTA: "3716a37c76ab79df9c893ff4e75bc23569d4121c9dc5457cd6e4aff7a5d1ea79",  # pragma: allowlist secret  # noqa: E501
    BUILDER: "16eb65ce38466d3bcdbd820ce0fd58be62d63e998cfce7f5dd6910c34d41eb35",  # pragma: allowlist secret  # noqa: E501
}
#: The git-ignored preview and its proposals (copied in from the packet run).
PREVIEW_PINS = {
    PREVIEW: "831dd70cc27987657bcfce01f020bf5851d2e360bfeecdf385a50eb0a8abdeb1",  # pragma: allowlist secret  # noqa: E501
    **{
        PREVIEW_DIR / f"{batch}-C15-PROPOSAL.json": rendered
        for batch, (rendered, _) in PROPOSAL_FILES.items()
    },
}
PINS = {**REPO_PINS, **PREVIEW_PINS}
assert PINS[b.SUCCESSOR].startswith("dfbf56ea") and PINS[b.C15].startswith("658afc8e")
SCHEMA = b.SCHEMA
LIFT_ID = b.LIFT_ID
ORACLE_IDENTITY = "817e97bfdb3fef1b5f75e162f5a45bb4a015f6235d16583cc5d225c1e45804d6"  # pragma: allowlist secret  # noqa: E501
PROJECTION = "82d3eacc-a0b8-5110-98eb-d747789e942b"
PAYLOAD_HASH = "c0abb944736bbbd5207babe6e74e108018f13a52190632ed0804694a080dc1d0"  # pragma: allowlist secret  # noqa: E501
#: What Codex approved: the packet commit.
APPROVED_COMMIT = "7fa8d9561ddfe0e76c77f1aa85a2b862de2d9215"  # pragma: allowlist secret
APPROVED_BRANCH = "crd-15d/multiclass-prerequisites"
RECORDING_BRANCH = "crd-15d/c15-recording"
#: The two quotations the receipt must hold, exactly.
APPROVAL_SENTENCE = (
    "Codex approves C15 at 7fa8d9561ddfe0e76c77f1aa85a2b862de2d9215 for "
    "recording under schema 27, preview SHA-256 "
    "831dd70cc27987657bcfce01f020bf5851d2e360bfeecdf385a50eb0a8abdeb1."
)
OWNER_DELEGATION = "You can approve future recordings of verified SRD data."
EVIDENCE = frozenset({"reviewer", "accepted_at", "rule"})
TOUCHED = frozenset(PROPOSAL_FILES)
ROWS = ("batches", "records", "review_unit_records", "schema_anchors")


def quotations() -> list[str]:
    """The receipt's two quotations: the Owner's delegation, then Codex's
    approval sentence."""
    quoted = re.findall(r"^> (.+)$", RECEIPT.read_text("utf-8"), re.M)
    assert quoted == [OWNER_DELEGATION, APPROVAL_SENTENCE], quoted
    return quoted


def rule(at: str) -> str:
    return (
        f"Codex approval under the Owner's standing delegation "
        f"({OWNER_DELEGATION!r}); approver {APPROVER}, not the Owner: "
        f"{quotations()[1]!r} CRD Issue 15d (#231) C15 successor, the "
        f"multiclass entry prerequisites (packet review-15d-m1/native-c15 at "
        f"{APPROVED_COMMIT} on {APPROVED_BRANCH}, report sha256 {PINS[PACKET]}, "
        f"builder sha256 {PINS[BUILDER]}). Receipt "
        f"{RECEIPT.relative_to(REPO).as_posix()} sha256 {PINS[RECEIPT]}; raw "
        f"C15 sha256 {PINS[b.C15]}; reviewed preview sha256 {PINS[PREVIEW]}; "
        f"schema {SCHEMA[0]} {SCHEMA[1]}; oracle identity {ORACLE_IDENTITY}; "
        f"projection {PROJECTION}; recorded {at}"
    )


def construct(at: str, accepted: dict[str, Any]) -> tuple[Any, dict[str, str]]:
    """The packet builder's ``chain``, with the approval evidence."""
    base = b.load_accepted_inputs(b.SUCCESSOR)
    anchors = {a.batch_id: a.proposal_identity for a in base.schema_anchors}
    order = [a.batch_id for a in base.schema_anchors if a.batch_id in TOUCHED]
    assert order == list(b.ACCEPTED) == list(PROPOSAL_FILES), order
    identities = {}
    state = base
    for batch in order:
        old_proposal = accepted[batch]
        assert b.proposal_identity(old_proposal) == anchors[batch], batch
        new = b.load_proposal(PREVIEW_DIR / f"{batch}-C15-PROPOSAL.json")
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
            reviewer=APPROVER,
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
    """Recorded vs preview: only the three evidence fields, only on the two.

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
    """The untouched batches' acceptance rows equal the C14 successor's, in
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


def check_pins(pins: dict[Path, str]) -> None:
    for path, want in pins.items():
        got = sha(path.read_bytes()) if path.exists() else "missing"
        print(f"pin {got == want} {path.relative_to(REPO).as_posix()}")
        assert got == want, path


def check_receipt(packet: dict[str, Any]) -> dict[str, Any]:
    """The approval, from the pinned receipt and packet alone."""
    assert packet["builder_sha256"] == PINS[BUILDER], "packet builder"
    assert packet["preview_sha256"] == PINS[PREVIEW]
    assert packet["oracle_identity"] == ORACLE_IDENTITY
    assert packet["schema"] == list(SCHEMA)
    assert packet["touched_batches"] == list(PROPOSAL_FILES)
    assert {
        batch: (e["rendered_proposal_sha256"], e["proposal_identity"])
        for batch, e in packet["batches"].items()
    } == PROPOSAL_FILES
    assert packet["native"]["projection"] == PROJECTION
    assert packet["native"]["payload_hash"] == PAYLOAD_HASH
    delta = json.loads(DELTA.read_bytes())
    assert delta["preview_sha256"] == PINS[PREVIEW], "delta report names the preview"
    receipt_text = RECEIPT.read_text("utf-8")
    quotations()
    for needle in (
        APPROVED_COMMIT,
        APPROVED_BRANCH,
        RECORDING_BRANCH,
        PINS[b.SUCCESSOR],
        PINS[b.C15],
        PINS[PREVIEW],
        PINS[PACKET],
        PINS[DELTA],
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
    assert receipt["approver"] == APPROVER and receipt["approver_is_owner"] is False
    assert receipt["approval_sentence"] == APPROVAL_SENTENCE
    assert receipt["owner_delegation"] == OWNER_DELEGATION
    assert receipt["receipt_sha256"] == PINS[RECEIPT]
    assert receipt["approved_commit"] == APPROVED_COMMIT
    assert receipt["approved_branch"] == APPROVED_BRANCH
    assert receipt["recording_branch"] == RECORDING_BRANCH
    assert receipt["approved_packet_report_sha256"] == PINS[PACKET]
    assert receipt["approved_delta_report_sha256"] == PINS[DELTA]
    assert receipt["approved_builder_sha256"] == PINS[BUILDER]
    assert receipt["c15_sha256"] == PINS[b.C15]
    assert receipt["reviewed_preview_sha256"] == PINS[PREVIEW]
    assert receipt["prior_oracle_sha256"] == PINS[b.SUCCESSOR]
    assert receipt["oracle_identity"] == ORACLE_IDENTITY
    assert receipt["projection"] == PROJECTION
    assert receipt["projection_payload_hash"] == PAYLOAD_HASH
    assert receipt["lift"] == LIFT_ID and receipt["schema"] == list(SCHEMA)
    assert {
        batch: (e["rendered_sha256"], e["proposal_identity"])
        for batch, e in receipt["proposals"].items()
    } == PROPOSAL_FILES
    return receipt


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--classes", type=Path, required=True)
    parser.add_argument("--foundations", type=Path, required=True)
    args = parser.parse_args()
    check_pins(REPO_PINS)
    packet = json.loads(PACKET.read_bytes())
    receipt = check_receipt(packet)
    pres = packet["preservation"]
    #: Rows whose evidence the recording re-issues, as the packet counted them.
    evidence_rows = {
        coll: sum(
            pres[f"acceptance.{coll}.{batch}"]["rows_before_after"][1]
            for batch in TOUCHED
        )
        for coll in ("batches", "records", "review_unit_records")
    }
    assert evidence_rows == {"batches": 2, "records": 1180, "review_unit_records": 47}
    print("receipt and in-repository pins verified", flush=True)
    # Points common at the private store copy and pins the prior proposals.
    accepted = b.private_inputs(args.inputs, args.classes, args.foundations)
    check_pins(PREVIEW_PINS)

    if TARGET.exists():
        existing = b.load_accepted_inputs(TARGET)
        (at,) = {a.accepted_at for a in existing.acceptances if a.batch_id in TOUCHED}
        mode = "verify"
    else:
        at = datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        assert at > receipt["approved_on"], at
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
    untouched = untouched_equal_prior(b.SUCCESSOR.read_bytes(), data)
    print(json.dumps(untouched, indent=1))
    prior_batches = {a.batch_id for a in base.batches}
    assert prior_batches >= TOUCHED
    assert untouched["untouched_batches"] == len(prior_batches) - len(TOUCHED) == 22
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
        "approver": APPROVER,
        "approved_commit": APPROVED_COMMIT,
        "approved_branch": APPROVED_BRANCH,
        "recording_branch": RECORDING_BRANCH,
        "receipt_sha256": PINS[RECEIPT],
        "approved_packet_report_sha256": PINS[PACKET],
        "approved_delta_report_sha256": PINS[DELTA],
        "approved_builder_sha256": PINS[BUILDER],
        "proposal_identities": identities,
        "schema": list(SCHEMA),
        "lifts": lifts,
        "oracle_identity": ORACLE_IDENTITY,
        "projection": PROJECTION,
        "payload_hash": PAYLOAD_HASH,
        "g1_sha256_after": sha(c.G1_PATH.read_bytes()),
        "predecessor_sha256_after": sha(c.PREDECESSOR_PATH.read_bytes()),
        "comparison_with_reviewed_preview": report,
        "untouched_rows_equal_c14_successor": untouched,
        "native": native,
        "carried_from_packet": [
            "native.malformed_variants",
            "native.schema_26_declaration",
            "native.entry_cases",
            "native.c14_lifted_refused_against_preview",
            "native.preview_refused_against_c14_lifted",
            "replay_control",
            "preservation",
            "older_schemas",
            "sweep",
            "c15-delta.json",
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
