"""Record the Codex-approved CRD Issue 15d C26 successor (schema 38).

This is ``../recording-c25/record_successor.py`` with the release names moved
on: prior recorded C25, ``native-c26``, raw ``native-c26/candidate/c26.json``,
the 37 -> 38 lift, and three touched batches instead of two.

The touched batches are whatever the approved builder's ``ACCEPTED`` names.
There are three, in C25's anchor order: ``monsters``,
``character-origins-feats`` and ``classes``. Each is given as
``--accepted BATCH=PATH``.

The packet was never committed, so it is bound by its on-disk SHA-256 (see
``guard.py``) rather than by a commit. The commit Codex names, ``ee8e56a7``,
is the base revision the packet ran on; it must be this checkout's ``HEAD``.

It records nothing without a genuine Codex approval. The receipt and its
machine copy, written from Codex's actual words, are inputs. Run from the
repository root with schema 38 landed in this checkout's ``src``
(``native-c26/schema38.patch``):

    python review-15d-m1/recording-c26/record_successor.py \
        --approval review-15d-m1/recording-c26/codex-approval.json \
        --preview PREVIEW_DIR --inputs PRIVATE_DIR \
        --accepted monsters=MONSTERS_C21_PROPOSAL \
        --accepted character-origins-feats=FEATS_C24_PROPOSAL \
        --accepted classes=CLASSES_C25_PROPOSAL

The approved builder loads ``afterworlds`` from its ``--sandbox``; here that
is this checkout's own ``src``, given by the recorder (``SANDBOX_ARGV``),
after the four schema-38 files there are held to the approved
``SANDBOX_PINS``. ``PREVIEW_DIR`` is the approved packet run's git-ignored
``native-c26/preview``: the preview and the rendered C26 proposals.
``PRIVATE_DIR`` holds ``rel/afterworlds.db`` and ``rel/leaves.json``.
Each ``--accepted`` path is the accepted proposal that batch was last
recorded from; exactly the builder's ``ACCEPTED`` batches must be given.
Every input is read in place and only read; each is pinned.

Order, each step refusing before the next (``guard.py``):

1. the approval copy and receipt: approver Codex under the Owner's
   delegation, never the Owner; both quotations exact; the approval
   sentence accepting C26 for recording under schema 38 and naming the
   preview, the oracle identity and the approved commit; every digest of
   the copy stated in the receipt;
2. the recording branch, and the approved packet bound by digest: ``HEAD``
   is the approved commit; the builder, the delta check, the schema patch
   and raw C26 equal their approved digests on disk; both reports are read
   from disk, held to their digests;
3. only then is the builder imported, from this checkout's ``src``, whose
   four schema-38 files must equal the approved ``SANDBOX_PINS``. Its
   predecessor constants (recorded C25 ``f0bb90a4...``, its oracle identity
   and projection, the accepted proposals, schema 38,
   ``5d-lift-schema-37-to-38``) are checked against the packet and the
   approval; the in-repository pins against disk;
4. then the private inputs and the preview are pinned.

Construction is the builder's ``chain`` with real evidence: on recorded C25
(never modified) each touched batch, in the base's anchor order, is excised
(claim-based, against the proposal it was last accepted from) and its
approved C26 proposal accepted natively in its place, recording the
registered 37 -> 38 lift. The approver is Codex, not the Owner.

Write-once: if the successor does not exist it is recorded; if it exists it
is rebuilt from the recording time it carries and must match byte for byte.
Then: identity and projection equal the approved; matched by row identity
the recording differs from the preview only in ``reviewer``, ``accepted_at``
and ``rule`` and only on the touched batches (the row counts the packet's
preservation proof states); every untouched batch equals C25's in order; the
lifts are C25's plus exactly the 37 -> 38 lift; no SIMULATION residue;
``validate_candidate`` has no findings; persist -> reconstruct ->
re-identify; the read-only publication gate passes on a private store copy.
Nothing is published or selected here.

Carried from the packet, not rerun: whatever the approved packet's own
checks cover (``CARRIED``), and ``c26-delta.json``.
"""

from __future__ import annotations

import argparse
import datetime
import json
import sys
import tempfile
from pathlib import Path
from typing import Any

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
NATIVE = HERE.parent / "native-c26"
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE))

import guard as g  # noqa: E402

need = g.need
BUILDER = NATIVE / "build_c26_preview.py"
DELTA_CHECK = NATIVE / "delta_check.py"
PACKET = NATIVE / "reports/c26-preview.json"
DELTA = NATIVE / "reports/c26-delta.json"
C26 = REPO / g.CANDIDATE_PIN
ORACLES = REPO / "src/afterworlds/ingestion/mechanical/oracles"
PRIOR = ORACLES / "srd-5-2-1-corpus-8781d4e0-a3b-c25.json"
TARGET = ORACLES / "srd-5-2-1-corpus-8781d4e0-a3b-c26.json"
#: The approved builder imports ``afterworlds`` from ``--sandbox``: here, this
#: checkout's own ``src`` (schema 38 landed), held to ``SANDBOX_PINS`` first.
SANDBOX_ARGV = ("--sandbox", str(REPO / "src"))
FOLLOWUP = HERE / "recorded-followup.json"
VERIFY_FOLLOWUP = HERE / "verify-rerun/recorded-followup.verify.json"
EVIDENCE = frozenset({"reviewer", "accepted_at", "rule"})
ROWS = ("batches", "records", "review_unit_records", "schema_anchors")
#: Recorded C25's batch count: touched plus untouched must make it up.
PRIOR_BATCHES = 24
#: The packet's own checks, carried rather than rerun (names as in the packet
#: report; the follow-up lists them so a reader sees what was not repeated).
CARRIED = (
    "native.malformed_variants",
    "native.schema_37_declaration",
    "native.feature_cases",
    "native.applicability_probes_findings",
    "native.c25_lifted_refused_against_preview",
    "native.preview_refused_against_c25_lifted",
    "replay_control",
    "preservation",
    "older_schemas",
    "sweep",
    "selection.readers",
    "c26-delta.json",
)


def rel(path: Path) -> str:
    """Repository-relative where possible; private inputs by name only."""
    p = path.resolve()
    return p.relative_to(REPO).as_posix() if p.is_relative_to(REPO) else p.name


def packet_files(approval: dict[str, Any]) -> dict[Path, str]:
    """What Codex approved and the run executes or reads from disk, by the
    approval's digests. The reports are bound separately, in ``reports``."""
    return {
        BUILDER: approval["approved_builder_sha256"],
        DELTA_CHECK: approval["approved_delta_check_sha256"],
        C26: approval["c26_sha256"],
        NATIVE / "schema38.patch": approval["schema_patch_sha256"],
    }


def reports(approval: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """The approved packet and delta reports, from disk, held to their digests."""

    def load(path: Path, key: str) -> dict[str, Any]:
        return dict(json.loads(g.pinned_bytes(path, approval[key])))

    return (
        load(PACKET, "approved_packet_report_sha256"),
        load(DELTA, "approved_delta_report_sha256"),
    )


def check_pins(pins: dict[Path, str]) -> None:
    for path, want in pins.items():
        got = g.sha(path.read_bytes()) if path.exists() else "missing"
        print(f"pin {got == want} {rel(path)}")
        need(got == want, f"{rel(path)} differs from its pin")


def rule(a: dict[str, Any], at: str) -> str:
    return (
        f"Codex approval under the Owner's standing delegation "
        f"({g.OWNER_DELEGATION!r}); approver {g.APPROVER}, not the Owner: "
        f"{a['approval_sentence']!r} CRD Issue 15d (#231) C26 successor, "
        f"{a['summary']} (uncommitted packet review-15d-m1/native-c26, run on "
        f"base {a['approved_commit']} of {a['approved_branch']} and bound by "
        f"on-disk SHA-256, report sha256 "
        f"{a['approved_packet_report_sha256']}, builder sha256 "
        f"{a['approved_builder_sha256']}). Receipt {a['receipt']} sha256 "
        f"{a['receipt_sha256']}; raw C26 sha256 {a['c26_sha256']}; reviewed "
        f"preview sha256 {a['reviewed_preview_sha256']}; schema {a['schema'][0]} "
        f"{a['schema'][1]}; oracle identity {a['oracle_identity']}; projection "
        f"{a['projection']}; recorded {at}"
    )


def construct(
    b: Any, a: dict[str, Any], at: str, accepted: dict[str, Any], preview_dir: Path
) -> tuple[Any, dict[str, str]]:
    """The packet builder's ``chain``, with the approval evidence."""
    base = b.load_accepted_inputs(b.SUCCESSOR)
    anchors = {x.batch_id: x.proposal_identity for x in base.schema_anchors}
    touched = list(a["proposals"])
    order = [x.batch_id for x in base.schema_anchors if x.batch_id in touched]
    need(order == list(b.ACCEPTED) == touched, f"batch order {order}")
    identities = {}
    state = base
    for batch in order:
        old_proposal = accepted[batch]
        need(b.proposal_identity(old_proposal) == anchors[batch], batch)
        new = b.load_proposal(preview_dir / f"{batch}-C26-PROPOSAL.json")
        want = a["proposals"][batch]["proposal_identity"]
        need(b.proposal_identity(new) == want, f"{batch} proposal identity")
        need((new.schema_version, new.schema_hash) == b.SCHEMA, f"{batch} schema")
        identities[batch] = want
        (old,) = [x for x in state.batches if x.batch_id == batch]
        excised, _ = b.excise(state, {batch: old_proposal.proposed_representation})
        state = b.accept_proposal(
            new,
            batch_id=batch,
            resolved_scope=old.resolved_scope,
            resolved_review_units=tuple(u.unit_id for u in new.proposed_review_units),
            prior=excised,
            rule=rule(a, at),
            reviewer=g.APPROVER,
            accepted_at=at,
        )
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


def compare(preview: bytes, recorded: bytes, touched: frozenset[str]) -> dict[str, Any]:
    """Recorded vs preview: only the three evidence fields, only on the
    touched batches. Rows are matched by identity (canonical order reads
    ``accepted_at``); the untouched rows' own order is checked separately."""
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
        need(len(rows_a) == len(a["acceptance"][coll]), f"{coll} row keys")
        need(rows_a.keys() == rows_r.keys(), f"{coll} rows differ")
        for key, x in rows_a.items():
            y = rows_r[key]
            if _blank(x) != _blank(y):
                non_evidence.append(f"{coll}:{key}")
            if x != y:
                rows_changed[coll] = rows_changed.get(coll, 0) + 1
            for k in EVIDENCE & x.keys():
                if x[k] != y[k]:
                    changed[f"{coll}.{k}"] = changed.get(f"{coll}.{k}", 0) + 1
                    if x.get("batch_id") not in touched:
                        foreign.append(f"{coll}:{x.get('batch_id')}")
        untouched_order[coll] = [
            _row_key(coll, x)
            for x in a["acceptance"][coll]
            if x["batch_id"] not in touched
        ] == [
            _row_key(coll, y)
            for y in r["acceptance"][coll]
            if y["batch_id"] not in touched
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


def untouched_equal_prior(
    prior: bytes, recorded: bytes, touched: frozenset[str]
) -> dict[str, Any]:
    """The untouched batches' acceptance rows equal recorded C25's, in order."""
    p, r = json.loads(prior), json.loads(recorded)

    def keep(coll: str, x: dict[str, Any]) -> list[Any]:
        return [row for row in x["acceptance"][coll] if row["batch_id"] not in touched]

    batches = {row["batch_id"] for row in p["acceptance"]["batches"]}
    return {
        "untouched_batches": len(batches - touched),
        **{coll: keep(coll, p) == keep(coll, r) for coll in ROWS},
    }


def native_checks(b: Any, inputs: Any, at: str) -> dict[str, Any]:
    with b.c.private_store() as db:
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


def roundtrip(b: Any, data: bytes) -> bool:
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "roundtrip.json"
        p.write_bytes(data)
        return bool(b.serialize_accepted_inputs(b.load_accepted_inputs(p)) == data)


def accepted_paths(given: list[str] | None, batches: list[str]) -> dict[str, Path]:
    """``BATCH=PATH`` per touched batch: exactly the builder's, each once."""
    pairs = [x.split("=", 1) for x in given or ()]
    need(all(len(p) == 2 for p in pairs), "--accepted takes BATCH=PATH")
    names = [p[0] for p in pairs]
    need(sorted(names) == sorted(batches), f"--accepted {names}, need {batches}")
    return {name: Path(path) for name, path in pairs}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--approval", type=Path)
    for name in ("preview", "inputs"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--accepted", action="append", metavar="BATCH=PATH")
    args = parser.parse_args()

    # 1-2: the approval, the branch and the approved packet, before anything.
    a = g.load_approval(args.approval, HERE, REPO)
    branch = g.current_branch(REPO)
    need(branch == a["recording_branch"], f"on {branch}, not the recording branch")
    need(a.get("prior_oracle") == rel(PRIOR), "approval's prior oracle")
    need(a.get("successor_oracle") == rel(TARGET), "approval's successor oracle")
    files = packet_files(a)
    files[PACKET] = a["approved_packet_report_sha256"]
    files[DELTA] = a["approved_delta_report_sha256"]
    g.bind_to_digests(REPO, a["approved_commit"], files)
    print("approval, receipt and approved packet bound", flush=True)

    # 3: this checkout's schema-38 files, then the builder (loading
    # ``afterworlds`` from this ``src``), its predecessor constants and the
    # in-repository pins.
    sys.path.insert(0, str(NATIVE))
    sandbox_pins = g.builder_sandbox_pins(BUILDER)
    check_pins({REPO / "src" / k: v for k, v in sandbox_pins.items()})
    sys.argv = [sys.argv[0], *SANDBOX_ARGV]
    import build_c26_preview as b  # noqa: E402  (asserts schema 38 and its src)

    need(sandbox_pins == b.SANDBOX_PINS, "builder sandbox pins")
    need((REPO / "src").resolve() == b.SANDBOX, "builder sandbox is not this src")
    b.bind_candidate(b.C26)
    c = b.c
    need(b.SUCCESSOR.resolve() == PRIOR.resolve(), "builder base")
    need(b.PINS[b.SUCCESSOR] == b.BASE_SHA256 == a["prior_oracle_sha256"], "C25")
    need(TARGET.parent.resolve() == b.COMMITTED_ORACLE_DIR.resolve(), "oracle dir")
    receipt = REPO / a["receipt"]
    repo_pins = {
        **b.PINS,  # recorded C25, the C25 candidate, scripts, SRD, raw C26
        c.G1_PATH: c.G1_SHA256,
        c.PREDECESSOR_PATH: c.PREDECESSOR_SHA256,
        receipt: a["receipt_sha256"],
        **files,
    }
    check_pins(repo_pins)
    packet, delta = reports(a)
    evidence_rows = g.check_packet(
        a,
        packet,
        delta,
        base=(b.BASE_SHA256, b.BASE_ORACLE_IDENTITY, b.BASE_PROJECTION),
        schema=b.SCHEMA,
        lift=b.LIFT_ID,
        accepted=b.ACCEPTED,
        candidate_pin=b.PINS[b.C26],
    )
    touched = frozenset(a["proposals"])
    print("packet, delta report and in-repository pins verified", flush=True)

    # 4: private inputs (the store is pointed at, only ever copied) and the
    # reviewed preview with its rendered proposals, read in place.
    accepted = b.private_inputs(
        args.inputs, accepted_paths(args.accepted, list(b.ACCEPTED))
    )
    preview = args.preview / b.PREVIEW.name
    pins = {
        preview: a["reviewed_preview_sha256"],
        **{
            args.preview / f"{batch}-C26-PROPOSAL.json": v["rendered_sha256"]
            for batch, v in a["proposals"].items()
        },
    }
    check_pins(pins)

    if TARGET.exists():
        existing = b.load_accepted_inputs(TARGET)
        (at,) = {x.accepted_at for x in existing.acceptances if x.batch_id in touched}
        mode = "verify"
    else:
        at = datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        need(at > a["approved_on"], at)
        mode = "record"
    print("mode", mode, "recording time", at, flush=True)

    base = b.load_accepted_inputs(b.SUCCESSOR)
    inputs, identities = construct(b, a, at, accepted, args.preview)
    data = b.serialize_accepted_inputs(inputs)
    need(b"SIMULATION" not in data, "simulated evidence in the recording")
    report = compare(preview.read_bytes(), data, touched)
    print(json.dumps(report, indent=1))
    need(not report["outside_acceptance_differences"], "outside acceptance")
    need(report["acceptance_equal_after_blanking_evidence"], "non-evidence")
    need(not report["evidence_changed_outside_touched"], "untouched evidence")
    need(all(report["untouched_rows_in_same_order"].values()), "untouched order")
    need(report["evidence_rows_changed"] == evidence_rows, f"rows {evidence_rows}")
    untouched = untouched_equal_prior(b.SUCCESSOR.read_bytes(), data, touched)
    print(json.dumps(untouched, indent=1))
    prior_batches = {x.batch_id for x in base.batches}
    need(prior_batches >= touched, "touched batches in C25")
    need(
        untouched["untouched_batches"]
        == len(prior_batches) - len(touched)
        == PRIOR_BATCHES - len(touched),
        f"untouched batches {untouched['untouched_batches']}",
    )
    need(all(untouched[coll] for coll in ROWS), f"untouched rows {untouched}")
    need(b.oracle_identity(inputs.oracle) == a["oracle_identity"], "oracle identity")
    need(
        [inputs.oracle.schema_version, inputs.oracle.schema_hash] == a["schema"],
        "schema",
    )
    lifts = [lf.lift_id for lf in inputs.lifts]
    need(lifts == [lf.lift_id for lf in base.lifts] + [b.LIFT_ID], f"lifts {lifts}")
    need(lifts == packet["lifts"], "lifts differ from the packet's")
    need(roundtrip(b, data), "round trip")

    on_disk = g.write_once(TARGET, data, mode)
    if mode == "record":
        print("wrote", rel(TARGET), flush=True)

    native = native_checks(b, b.load_accepted_inputs(TARGET), at)
    print(json.dumps(native, indent=1))
    need(native["validate_candidate_finding_count"] == 0, "validate_candidate")
    need(native["verify_reconstruction"] == [], "reconstruction")
    need(native["reconstructed_payload_identical"], "reconstructed payload")
    need(
        native["projection"] == native["reidentified_projection"] == a["projection"],
        "projection",
    )
    need(native["payload_hash"] == a["projection_payload_hash"], "payload hash")
    need(native["gate_passed"] and not native["gate_failures"], "publication gate")
    for path, want in {**repo_pins, **pins}.items():
        need(g.sha(path.read_bytes()) == want, f"{rel(path)} changed during the run")

    followup = {
        "mode": mode,
        "recorded_at": at,
        "successor": rel(TARGET),
        "successor_sha256": g.sha(on_disk),
        "successor_bytes": len(on_disk),
        "prior_successor_sha256_after": g.sha(b.SUCCESSOR.read_bytes()),
        "reviewed_preview_sha256": a["reviewed_preview_sha256"],
        "approver": g.APPROVER,
        "approval_copy": rel(args.approval),
        "approval_copy_sha256": g.sha(args.approval.read_bytes()),
        "approved_commit": a["approved_commit"],
        "approved_branch": a["approved_branch"],
        "recording_branch": branch,
        "receipt_sha256": a["receipt_sha256"],
        "approved_packet_report_sha256": a["approved_packet_report_sha256"],
        "approved_delta_report_sha256": a["approved_delta_report_sha256"],
        "approved_builder_sha256": a["approved_builder_sha256"],
        "approved_delta_check_sha256": a["approved_delta_check_sha256"],
        "packet_checkout": packet["checkout"],
        "proposal_identities": identities,
        "schema": a["schema"],
        "lifts": lifts,
        "oracle_identity": a["oracle_identity"],
        "projection": a["projection"],
        "payload_hash": a["projection_payload_hash"],
        "g1_sha256_after": g.sha(c.G1_PATH.read_bytes()),
        "predecessor_sha256_after": g.sha(c.PREDECESSOR_PATH.read_bytes()),
        "comparison_with_reviewed_preview": report,
        "untouched_rows_equal_c25_successor": untouched,
        "native": native,
        "carried_from_packet": list(CARRIED),
    }
    out = g.write_followup(FOLLOWUP, VERIFY_FOLLOWUP, mode, followup)
    print("follow-up", rel(out))
    print("successor sha256", followup["successor_sha256"])


if __name__ == "__main__":
    main()
