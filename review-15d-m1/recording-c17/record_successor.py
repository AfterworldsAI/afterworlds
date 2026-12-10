"""Record the Codex-approved CRD Issue 15d C17 successor (schema 29).

Run from the repository root (the packet builder puts this checkout's ``src``
first on the path and asserts it):

    python review-15d-m1/recording-c17/record_successor.py \
        --preview PREVIEW_DIR --inputs PRIVATE_DIR --classes C15_CLASSES_PROPOSAL

``PREVIEW_DIR`` is the reviewed packet run's git-ignored ``native-c17/preview``;
it holds the preview and the rendered C17 ``classes`` proposal. ``PRIVATE_DIR``
holds ``rel/afterworlds.db`` and ``rel/leaves.json``. ``C15_CLASSES_PROPOSAL``
is the rendered C15 ``classes`` proposal the batch was last accepted from.
Every input is read in place and only read; each is pinned.

Adapted from the C16 recording (``../recording-c16/record_successor.py``).
Codex accepted the revision-2 packet (code ``1f109196``, receipts
``4b2667ce``) under the Owner's standing delegation
(``codex-approval-2026-12-10.md``); the approver is Codex, not the Owner.
Nothing is rebuilt: the approved C17 proposal is the reviewed preview's
rendered file, pinned by rendered SHA-256 and proposal identity. On the
recorded C16 successor (``6aa3ac8d...``, never modified) the one touched
batch, ``classes``, is excised (claim-based, the unchanged ``scripts/
excise.py``, against the C15 proposal it was last accepted from, pinned) and
its C17 proposal accepted natively with ``accept_proposal`` in its place,
recording the registered 28 -> 29 lift. This is the packet builder's own
``chain`` with real evidence: the approver, the recording time and a rule
quoting the approval sentence and the pinned identities.

Write-once: if the successor does not exist it is recorded; if it exists it
is rebuilt from the recording time it carries and must match byte for byte.
Either way the proofs below run and the follow-up is written
(``recorded-followup.json`` when recording; a verify run never overwrites it
and writes ``verify-rerun/recorded-followup.verify.json``):

* pins: C16 successor, C15, G1, predecessor, raw C17, receipt, addendum,
  packet report, delta report, the packet builder (equal to the report's
  ``builder_sha256``), the delta check, the preserved preview and its
  proposal, the prior proposal and the store. The in-repository pins and the
  receipt are checked first, before any private input is read;
* oracle identity and projection (UUID and payload hash) equal the approved;
* matched by row identity, the recording differs from the preview only in
  ``reviewer``, ``accepted_at`` and ``rule``, and only on ``classes`` (1 batch
  rule, 1,028 record rows, 36 review-unit rows, the counts the packet's
  preservation proof states); lifts, anchors and every other acceptance
  collection are equal;
* the 23 untouched batches' rows equal the C16 successor's, in order;
* the lifts are C16's plus exactly ``5d-lift-schema-28-to-29``;
* no SIMULATION residue; the C16 successor, C15, G1, predecessor and preview
  bytes untouched;
* native ``validate_candidate`` has no findings; persist -> reconstruct ->
  re-identify; the read-only publication gate passes against the recording
  in a private copy of the isolated release store. Nothing is published.

Carried, not rerun (the representation and projection payload equal the
approved packet's, so they do not depend on the acceptance evidence): the
malformed-input refusals, the schema-28 refusals, the feature cases, the
cross-oracle refusals, the replay control, the preservation proof, the
older-schema proofs, the source sweep and the readers in ``native-c17/
reports/c17-preview.json``, and the independent ``c17-delta.json``. Its
selection proof asserts that C16 is still selected, so it cannot run once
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
NATIVE = HERE.parent / "native-c17"
REPO = HERE.parents[1]
sys.path.insert(0, str(NATIVE))

import build_c17_preview as b  # noqa: E402  (asserts schema 29 and its src)

c = b.c
sha = b.sha
PREVIEW_NAME = b.PREVIEW.name
PACKET = b.REPORT
DELTA = NATIVE / "reports/c17-delta.json"
BUILDER = NATIVE / "build_c17_preview.py"
DELTA_CHECK = NATIVE / "delta_check.py"
ADDENDUM = NATIVE / "RAGE-NOTES-ADDENDUM.md"
RECEIPT = HERE / "codex-approval-2026-12-10.md"
RECEIPT_JSON = HERE / "codex-approval.json"
C15 = b.COMMITTED_ORACLE_DIR / "srd-5-2-1-corpus-8781d4e0-a3b-c15.json"
TARGET = b.COMMITTED_ORACLE_DIR / "srd-5-2-1-corpus-8781d4e0-a3b-c17.json"
FOLLOWUP = HERE / "recorded-followup.json"
VERIFY_FOLLOWUP = HERE / "verify-rerun/recorded-followup.verify.json"

#: Codex approved this recording; the Owner delegated, but did not approve it.
APPROVER = "Codex (under Owner delegation)"
#: (rendered SHA-256, proposal identity) of the approved C17 proposal.
PROPOSAL_FILES = {
    "classes": (
        "b9e6a3ff4124cf6db9a9bb53d38c6fc6df3bc00542b13a466897545e36e76ff2",  # pragma: allowlist secret  # noqa: E501
        "8656fa037be57d89493947aa32d54c88b9376f3ae133dadcb2ef1c8569b24b22",  # pragma: allowlist secret  # noqa: E501
    ),
}
#: In the checkout: checked before any private input is read.
REPO_PINS = {
    **b.PINS,  # C16 successor, raw C17, native scripts, SRD sources
    C15: "f7e14a750e78110f67ae6a9eab98c1d679afb13077ee6d64a904bee1b0d53595",  # pragma: allowlist secret  # noqa: E501
    c.G1_PATH: c.G1_SHA256,
    c.PREDECESSOR_PATH: c.PREDECESSOR_SHA256,
    RECEIPT: "525c433446f0c21f461342a5700d0be6ba87642348a04bffef877f46bda67233",  # pragma: allowlist secret  # noqa: E501
    ADDENDUM: "7222aa0d183c9936255fcb9ab516743e511afde313c4064520b028ac6eaf1d03",  # pragma: allowlist secret  # noqa: E501
    PACKET: "2270d199c7f400bf2346304857c51e59e3e80a1e2cd6a49371bd5bb8332d3f2d",  # pragma: allowlist secret  # noqa: E501
    DELTA: "cd47e1ee51df051e49023a74ec8775d6b16341005957d372ddc21511867c0186",  # pragma: allowlist secret  # noqa: E501
    BUILDER: "fd9c9316f2a0b8053a23bee4eaf689010e0216860f9b6e653d2c8cef5378bb70",  # pragma: allowlist secret  # noqa: E501
    DELTA_CHECK: "4008b97d334f63cb9392bcf44c0dfacedd181e6f40e9e64f8a7e760f9e16c94a",  # pragma: allowlist secret  # noqa: E501
}
PREVIEW_SHA256 = "c4a2c82f19800acdefe36f6f2569af60f3290dac1485b80fc16591188960f9a3"  # pragma: allowlist secret  # noqa: E501
assert REPO_PINS[b.SUCCESSOR].startswith("6aa3ac8d")
assert REPO_PINS[b.C17].startswith("0802ad76")
SCHEMA = b.SCHEMA
LIFT_ID = b.LIFT_ID
ORACLE_IDENTITY = "b231e9d1962cdb82390cc3cdb454a7bf2918c0c8aef22f344efa7928dd5a8d1d"  # pragma: allowlist secret  # noqa: E501
PROJECTION = "e43087f2-c27a-5508-83e5-9b1fd6081252"
PAYLOAD_HASH = "f9deee91e415bcd3b8f1841aad9a117069c35a193762dc4bbc2c61d58c836baa"  # pragma: allowlist secret  # noqa: E501
#: What Codex approved: the packet's code and receipts commits.
APPROVED_CODE_COMMIT = (
    "1f10919685cc99da9a9ba2756cafcaf3e962b192"  # pragma: allowlist secret  # noqa: E501
)
APPROVED_RECEIPTS_COMMIT = (
    "4b2667ce937055418895697b577f3e6ead6d3957"  # pragma: allowlist secret  # noqa: E501
)
APPROVED_BRANCH = "crd-15d/primal-rage-play"
RECORDING_BRANCH = "crd-15d/c17-record-and-certify"
#: The two quotations the receipt must hold, exactly.
APPROVAL_SENTENCE = (
    "Codex ACCEPTS C17 revision 2 preview SHA-256 "
    "c4a2c82f19800acdefe36f6f2569af60f3290dac1485b80fc16591188960f9a3 for "
    "recording under schema 29, Owner delegated approval of verified SRD data."
)
OWNER_DELEGATION = "You can approve future recordings of verified SRD data."
EVIDENCE = frozenset({"reviewer", "accepted_at", "rule"})
TOUCHED = frozenset(PROPOSAL_FILES)
ROWS = ("batches", "records", "review_unit_records", "schema_anchors")
UNTOUCHED_BATCHES = 23


def quotations() -> list[str]:
    """The receipt's two quotations: the Owner's delegation, then Codex's
    acceptance sentence."""
    quoted = re.findall(r"^> (.+)$", RECEIPT.read_text("utf-8"), re.M)
    assert quoted == [OWNER_DELEGATION, APPROVAL_SENTENCE], quoted
    return quoted


def rule(at: str) -> str:
    return (
        f"Codex approval under the Owner's standing delegation "
        f"({OWNER_DELEGATION!r}); approver {APPROVER}, not the Owner: "
        f"{quotations()[1]!r} CRD Issue 15d (#231) C17 successor, Rage and "
        f"Primal Knowledge (packet review-15d-m1/native-c17 at "
        f"{APPROVED_CODE_COMMIT}, receipts {APPROVED_RECEIPTS_COMMIT}, on "
        f"{APPROVED_BRANCH}, report sha256 {REPO_PINS[PACKET]}, builder sha256 "
        f"{REPO_PINS[BUILDER]}; addendum sha256 {REPO_PINS[ADDENDUM]}: a "
        f"multiclassed Barbarian casts when not raging). Receipt "
        f"{RECEIPT.relative_to(REPO).as_posix()} sha256 {REPO_PINS[RECEIPT]}; "
        f"raw C17 sha256 {REPO_PINS[b.C17]}; reviewed preview sha256 "
        f"{PREVIEW_SHA256}; schema {SCHEMA[0]} {SCHEMA[1]}; oracle identity "
        f"{ORACLE_IDENTITY}; projection {PROJECTION}; recorded {at}"
    )


def construct(
    at: str, accepted: dict[str, Any], preview_dir: Path
) -> tuple[Any, dict[str, str]]:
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
        new = b.load_proposal(preview_dir / f"{batch}-C17-PROPOSAL.json")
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
    """Recorded vs preview: only the three evidence fields, only on classes.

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
    """The untouched batches' acceptance rows equal the C16 successor's, in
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


def _shown(path: Path) -> str:
    """Repository-relative where possible; private inputs by name only."""
    return path.relative_to(REPO).as_posix() if path.is_relative_to(REPO) else path.name


def check_pins(pins: dict[Path, str]) -> None:
    for path, want in pins.items():
        got = sha(path.read_bytes()) if path.exists() else "missing"
        print(f"pin {got == want} {_shown(path)}")
        assert got == want, path


def preview_pins(preview_dir: Path) -> dict[Path, str]:
    """The reviewed preview and its rendered proposal, read in place."""
    return {
        preview_dir / PREVIEW_NAME: PREVIEW_SHA256,
        **{
            preview_dir / f"{batch}-C17-PROPOSAL.json": rendered
            for batch, (rendered, _) in PROPOSAL_FILES.items()
        },
    }


def check_receipt(packet: dict[str, Any]) -> dict[str, Any]:
    """The approval, from the pinned receipt and packet alone."""
    assert packet["builder_sha256"] == REPO_PINS[BUILDER], "packet builder"
    assert packet["preview_sha256"] == PREVIEW_SHA256
    assert packet["oracle_identity"] == ORACLE_IDENTITY
    assert packet["schema"] == list(SCHEMA)
    assert packet["touched_batches"] == list(PROPOSAL_FILES)
    assert {
        batch: (e["rendered_proposal_sha256"], e["proposal_identity"])
        for batch, e in packet["batches"].items()
    } == PROPOSAL_FILES
    assert packet["native"]["projection"] == PROJECTION
    assert packet["native"]["payload_hash"] == PAYLOAD_HASH
    assert packet["base"]["sha256"] == REPO_PINS[b.SUCCESSOR]
    delta = json.loads(DELTA.read_bytes())
    assert delta["preview_sha256"] == PREVIEW_SHA256, "delta report names the preview"
    receipt_text = RECEIPT.read_text("utf-8")
    quotations()
    for needle in (
        APPROVED_CODE_COMMIT,
        APPROVED_RECEIPTS_COMMIT,
        APPROVED_BRANCH,
        RECORDING_BRANCH,
        REPO_PINS[b.SUCCESSOR],
        REPO_PINS[b.C17],
        PREVIEW_SHA256,
        REPO_PINS[PACKET],
        REPO_PINS[DELTA],
        REPO_PINS[BUILDER],
        REPO_PINS[DELTA_CHECK],
        SCHEMA[1],
        LIFT_ID,
        ORACLE_IDENTITY,
        PROJECTION,
        PAYLOAD_HASH,
        *b.ACCEPTED["classes"][:2],
        *(x for pair in PROPOSAL_FILES.values() for x in pair),
    ):
        assert needle in receipt_text, needle
    receipt = json.loads(RECEIPT_JSON.read_text("utf-8"))
    assert receipt["approver"] == APPROVER and receipt["approver_is_owner"] is False
    assert receipt["approval_sentence"] == APPROVAL_SENTENCE
    assert receipt["owner_delegation"] == OWNER_DELEGATION
    assert receipt["receipt_sha256"] == REPO_PINS[RECEIPT]
    assert receipt["approved_code_commit"] == APPROVED_CODE_COMMIT
    assert receipt["approved_receipts_commit"] == APPROVED_RECEIPTS_COMMIT
    assert receipt["approved_branch"] == APPROVED_BRANCH
    assert receipt["recording_branch"] == RECORDING_BRANCH
    assert receipt["approved_packet_report_sha256"] == REPO_PINS[PACKET]
    assert receipt["approved_delta_report_sha256"] == REPO_PINS[DELTA]
    assert receipt["approved_builder_sha256"] == REPO_PINS[BUILDER]
    assert receipt["approved_delta_check_sha256"] == REPO_PINS[DELTA_CHECK]
    assert receipt["c17_sha256"] == REPO_PINS[b.C17]
    assert receipt["addendum"]["sha256"] == REPO_PINS[ADDENDUM]
    assert receipt["reviewed_preview_sha256"] == PREVIEW_SHA256
    assert receipt["prior_oracle_sha256"] == REPO_PINS[b.SUCCESSOR]
    assert receipt["oracle_identity"] == ORACLE_IDENTITY
    assert receipt["projection"] == PROJECTION
    assert receipt["projection_payload_hash"] == PAYLOAD_HASH
    assert receipt["lift"] == LIFT_ID and receipt["schema"] == list(SCHEMA)
    assert {
        batch: (e["rendered_sha256"], e["proposal_identity"])
        for batch, e in receipt["proposals"].items()
    } == PROPOSAL_FILES
    assert {
        batch: (e["rendered_sha256"], e["proposal_identity"])
        for batch, e in receipt["replaced_proposals"].items()
    } == {k: v[:2] for k, v in b.ACCEPTED.items()}
    return receipt


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--preview", type=Path, required=True)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--classes", type=Path, required=True)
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
    assert evidence_rows == {
        "batches": 1,
        "records": 1028,
        "review_unit_records": 36,
    }, evidence_rows
    print("receipt and in-repository pins verified", flush=True)
    # Points common at the private store (only ever copied) and pins the
    # prior proposal.
    accepted = b.private_inputs(args.inputs, args.classes)
    pins = preview_pins(args.preview)
    check_pins(pins)
    preview = args.preview / PREVIEW_NAME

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
    inputs, identities = construct(at, accepted, args.preview)
    data = b.serialize_accepted_inputs(inputs)
    assert b"SIMULATION" not in data, "simulated evidence in the recording"
    report = compare(preview.read_bytes(), data)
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
    assert (
        untouched["untouched_batches"]
        == len(prior_batches) - len(TOUCHED)
        == UNTOUCHED_BATCHES
    )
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
    for path, want in {**REPO_PINS, **pins}.items():
        assert sha(path.read_bytes()) == want, f"{_shown(path)} changed"

    followup = {
        "mode": mode,
        "recorded_at": at,
        "successor": TARGET.relative_to(REPO).as_posix(),
        "successor_sha256": sha(on_disk),
        "successor_bytes": len(on_disk),
        "prior_successor_sha256_after": sha(b.SUCCESSOR.read_bytes()),
        "reviewed_preview_sha256": PREVIEW_SHA256,
        "approver": APPROVER,
        "approved_code_commit": APPROVED_CODE_COMMIT,
        "approved_receipts_commit": APPROVED_RECEIPTS_COMMIT,
        "approved_branch": APPROVED_BRANCH,
        "recording_branch": RECORDING_BRANCH,
        "receipt_sha256": REPO_PINS[RECEIPT],
        "addendum_sha256": REPO_PINS[ADDENDUM],
        "approved_packet_report_sha256": REPO_PINS[PACKET],
        "approved_delta_report_sha256": REPO_PINS[DELTA],
        "approved_builder_sha256": REPO_PINS[BUILDER],
        "proposal_identities": identities,
        "schema": list(SCHEMA),
        "lifts": lifts,
        "oracle_identity": ORACLE_IDENTITY,
        "projection": PROJECTION,
        "payload_hash": PAYLOAD_HASH,
        "c15_sha256_after": sha(C15.read_bytes()),
        "g1_sha256_after": sha(c.G1_PATH.read_bytes()),
        "predecessor_sha256_after": sha(c.PREDECESSOR_PATH.read_bytes()),
        "comparison_with_reviewed_preview": report,
        "untouched_rows_equal_c16_successor": untouched,
        "native": native,
        "carried_from_packet": [
            "native.malformed_variants",
            "native.schema_28_declaration",
            "native.feature_cases",
            "native.c16_lifted_refused_against_preview",
            "native.preview_refused_against_c16_lifted",
            "replay_control",
            "preservation",
            "older_schemas",
            "sweep",
            "selection.readers",
            "c17-delta.json",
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
