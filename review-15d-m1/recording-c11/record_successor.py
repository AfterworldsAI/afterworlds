"""Record the Owner-accepted CRD Issue 15d M1 C11 successor (schema 24).

Run from the repository root with this checkout's ``src`` first on
``PYTHONPATH``:

    PYTHONIOENCODING=utf-8 PYTHONPATH=src python \
        review-15d-m1/recording-c11/record_successor.py --inputs PRIVATE_DIR

Adapted from the #211 C10 recording
(``.claude/review-notes/issue-211-creature-speed/recording/record_successor.py``).
The Owner accepted the packet at ``e7594a3`` (``owner-acceptance-2026-12-05.md``).
Nothing is rebuilt: the five accepted C11 proposals are the reviewed preview's
rendered files (``../native-c11/preview/``, git-ignored, pinned by rendered
SHA-256 and proposal identity). On the recorded C10 successor (``ebaf532c...``,
never modified), in its anchor order, each touched batch is excised
(claim-based, the unchanged ``scripts/excise.py`` against the proposal it was
last accepted from: the C10 packet's four and the CRD Issue 15c ``classes``
proposal, read from the pinned private copy) and its C11 proposal accepted
natively with ``accept_proposal`` in its place, recording the registered
23 -> 24 lift. This is the packet builder's own ``chain`` with real evidence:
the Owner as reviewer, the recording time and a rule quoting the Owner's
statement and the pinned identities. The preview, its proposals and the
packet are preserved unchanged.

Write-once: if the successor does not exist it is recorded; if it exists it
is rebuilt from the recording time it carries and must match byte for byte.
Either way the proofs below run and ``recorded-followup.json`` is written:

* pins: C10 successor, G1, predecessor, raw C11, receipt, packet report, the
  packet builder (equal to the report's ``builder_sha256``), the preserved
  preview and its five proposals, the five prior proposals and the store copy;
* oracle identity and projection (UUID and payload hash) equal the accepted;
* matched by row identity, the recording differs from the preview only in
  ``reviewer``, ``accepted_at`` and ``rule``, and only on the five batches;
  lifts, anchors and every other acceptance collection are equal;
* the 19 untouched batches' rows equal the C10 successor's, in order;
* no SIMULATION residue; the C10 successor, G1 and predecessor bytes untouched;
* native ``validate_candidate`` has no findings; persist -> reconstruct ->
  re-identify; the read-only publication gate passes against the recording
  in a private copy of the isolated release store. Nothing is published.

Carried, not rerun (the representation and projection payload equal the
accepted packet's, so they do not depend on the acceptance evidence): the
seven malformed-input refusals, the cross-oracle refusals, the preservation
proof and the sequencing proof in ``native-c11/reports/c11-packet.json``. The
sequencing proof asserts that ``main`` still selects C10, so it cannot run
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
NATIVE = HERE.parent / "native-c11"
REPO = HERE.parents[1]
sys.path.insert(0, str(NATIVE))

import build_c11_preview as b  # noqa: E402  (asserts schema 24 and its src)

c = b.c
sha = b.sha
PREVIEW_DIR = NATIVE / "preview"
PREVIEW = b.PREVIEW
PACKET = NATIVE / "reports/c11-packet.json"
BUILDER = NATIVE / "build_c11_preview.py"
RECEIPT = HERE / "owner-acceptance-2026-12-05.md"
RECEIPT_JSON = HERE / "owner-acceptance.json"
TARGET = b.COMMITTED_ORACLE_DIR / "srd-5-2-1-corpus-8781d4e0-a3b-c11.json"
FOLLOWUP = HERE / "recorded-followup.json"

OWNER = "Ravenlok (Owner)"
#: (rendered SHA-256, proposal identity) of each accepted C11 proposal.
PROPOSAL_FILES = {
    "animals": (
        "26416b00fabeab51db1d6efbff20cb316beff81846c53a48e756dfc4b3b8b20c",  # pragma: allowlist secret  # noqa: E501
        "57442df9041428a59e44dfd72c19edde37a6a657b8dd8709cd2ddc82446068e2",  # pragma: allowlist secret  # noqa: E501
    ),
    "classes": (
        "771948ad990807671777c9690d9dcb93b494018e5812cf44b6114507028b6637",  # pragma: allowlist secret  # noqa: E501
        "ad670f974e94dd70432c995972113606a43e6a988587231791a7a8efe6d4cf16",  # pragma: allowlist secret  # noqa: E501
    ),
    "magic-items": (
        "bcb89f27efaf5b1e3e1f80dba544b01c07389e8d4bad603bf78d07ca49a89dd1",  # pragma: allowlist secret  # noqa: E501
        "cde88861804a72672f21f084678150e39b93f0dd53a777a8be1ef2ae1b04aaac",  # pragma: allowlist secret  # noqa: E501
    ),
    "monsters": (
        "0074a60a67a841bb971f757d80794fe1b331121da7332372fdd6519c81e2dffe",  # pragma: allowlist secret  # noqa: E501
        "4ad18d1527ebc1607ae9e623ad3b29f78b2e2298ae9f88eccf3abfe0ca976765",  # pragma: allowlist secret  # noqa: E501
    ),
    "spell-descriptions": (
        "397040778ee010d43892f7a4524a0f82149d7202788251290b6bffd34971b7cb",  # pragma: allowlist secret  # noqa: E501
        "e02aa0f1d7332afc4fd64e65f9d562cdc70e71d7b22cc72435cf13a0b49b8b47",  # pragma: allowlist secret  # noqa: E501
    ),
}
PINS = {
    b.SUCCESSOR: "ebaf532cfe28463779e31de13ebbdec27867ed13842ec0661d34510ed15259d3",  # pragma: allowlist secret  # noqa: E501
    c.G1_PATH: c.G1_SHA256,
    c.PREDECESSOR_PATH: c.PREDECESSOR_SHA256,
    b.C11: "96fc4d7f200282337c7802e066255637d296aafac7780b53e870fa80a819d92f",  # pragma: allowlist secret  # noqa: E501
    RECEIPT: "4681122f0daca4e63fb87472b57b2c75e086fbe855dfb7f1e46884c4649dfb6f",  # pragma: allowlist secret  # noqa: E501
    PACKET: "d29803ae46c87e169bfe5b7f665efc598b6c2552a366a974a2041db0630db4fb",  # pragma: allowlist secret  # noqa: E501
    BUILDER: "534e808e6b9b203d8b498af074c774a46f9da24e5d9149cd6d7fe0a349b5f740",  # pragma: allowlist secret  # noqa: E501
    PREVIEW: "78ff3c6ef9fae804d67d2cfe96e5dfd03e8d7d56654b18103ee865a83c894676",  # pragma: allowlist secret  # noqa: E501
    **{
        PREVIEW_DIR / f"{batch}-C11-PROPOSAL.json": rendered
        for batch, (rendered, _) in PROPOSAL_FILES.items()
    },
}
SCHEMA = (b.SCHEMA_24_VERSION, b.SCHEMA_24_HASH)
assert SCHEMA == (
    "5d-representation-schema-24",
    "59b5eee2cf35058905ed7f8664eb7430795daeba08e36f199b2fe4bab132f4f5",  # pragma: allowlist secret  # noqa: E501
)
LIFT_ID = "5d-lift-schema-23-to-24"
ORACLE_IDENTITY = "9aac2675ce4adbd20a80fdf67aa1aa0c1347a76be5168544ab99f7464d666740"  # pragma: allowlist secret  # noqa: E501
PROJECTION = "b6f63629-5934-50cb-b5fd-169681743dba"
PAYLOAD_HASH = "278ea0c421717ec639c638f8ec2f5a40aa8cf9b3f07b4fb79904e7bfb76f8b44"  # pragma: allowlist secret  # noqa: E501
#: What the Owner accepted: the packet commit.
ACCEPTED_COMMIT = "e7594a3aa5fa8bc5023642bded74cf1d1854e25a"  # pragma: allowlist secret
EVIDENCE = frozenset({"reviewer", "accepted_at", "rule"})
TOUCHED = frozenset(PROPOSAL_FILES)
ROWS = ("batches", "records", "review_unit_records", "schema_anchors")


def statement() -> str:
    """The Owner's message, read from the pinned receipt's quotation."""
    (line,) = re.findall(r"^> (.+)$", RECEIPT.read_text("utf-8"), re.M)
    return line


def rule(at: str) -> str:
    return (
        f"Owner exact acceptance, {OWNER}: {statement()!r} CRD Issue 15d M1 "
        f"(#231) C11 successor, creature Initiative, subclass gain levels and "
        f"created-creature turns (packet review-15d-m1/native-c11 at "
        f"{ACCEPTED_COMMIT} on crd-15d/m1-c11-preview, report sha256 "
        f"{PINS[PACKET]}, builder sha256 {PINS[BUILDER]}; Owner Decision "
        f"2026-12-05 D1 A, D2 a and the Splits ruling; S1 is not recorded "
        f"here). Receipt {RECEIPT.relative_to(REPO).as_posix()} sha256 "
        f"{PINS[RECEIPT]}; raw C11 sha256 {PINS[b.C11]}; reviewed preview "
        f"sha256 {PINS[PREVIEW]}; schema {SCHEMA[0]} {SCHEMA[1]}; oracle "
        f"identity {ORACLE_IDENTITY}; projection {PROJECTION}; recorded {at}"
    )


def construct(at: str, accepted: dict[str, Path]) -> tuple[Any, dict[str, str]]:
    """The packet builder's ``chain``, with the Owner's evidence."""
    base = b.load_accepted_inputs(b.SUCCESSOR)
    anchors = {a.batch_id: a.proposal_identity for a in base.schema_anchors}
    identities = {}
    state = base
    for batch in [a.batch_id for a in base.schema_anchors if a.batch_id in TOUCHED]:
        old_proposal = b.load_proposal(accepted[batch])
        assert b.proposal_identity(old_proposal) == anchors[batch], batch
        new = b.load_proposal(PREVIEW_DIR / f"{batch}-C11-PROPOSAL.json")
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
    """Recorded vs preview: only the three evidence fields, only on the five.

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
    """The untouched batches' acceptance rows equal the C10 successor's, in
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
    for batch, (rendered, identity) in PROPOSAL_FILES.items():
        assert packet["batches"][batch]["proposal_identity"] == identity, batch
        assert packet["batches"][batch]["rendered_proposal_sha256"] == rendered
    receipt_text = RECEIPT.read_text("utf-8")
    for needle in (
        ACCEPTED_COMMIT,
        PINS[b.SUCCESSOR],
        PINS[b.C11],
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
    assert receipt["accepted_packet_report_sha256"] == PINS[PACKET]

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
    assert untouched["untouched_batches"] == len(prior_batches) - len(TOUCHED) == 19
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
        "accepted_commit": ACCEPTED_COMMIT,
        "accepted_packet_report_sha256": PINS[PACKET],
        "accepted_builder_sha256": PINS[BUILDER],
        "proposal_identities": identities,
        "schema": list(SCHEMA),
        "lifts": [lf.lift_id for lf in inputs.lifts],
        "oracle_identity": ORACLE_IDENTITY,
        "projection": PROJECTION,
        "payload_hash": PAYLOAD_HASH,
        "g1_sha256_after": sha(c.G1_PATH.read_bytes()),
        "predecessor_sha256_after": sha(c.PREDECESSOR_PATH.read_bytes()),
        "comparison_with_reviewed_preview": report,
        "untouched_rows_equal_c10_successor": untouched,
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
