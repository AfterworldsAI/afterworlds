"""Record the Codex-approved CRD Issue 15d C29 successor (schema 41, #231 M2).

Codex approved C29 for local recording and selection on 2026-12-31
(``codex-approval-2026-12-31.md``; data only). Codex runs this on an isolated
copy of the private inputs; the preparing session has not run it with real
inputs. It refuses at step 1 without that approval copy and receipt.

This is ``review-15d-m2/recording-c28/record_successor.py`` moved on: prior
recorded C28, the packet ``review-15d-m2/native-c29``, the 40 -> 41 lift, and
four touched batches (spell-descriptions, animals, magic-items, monsters, in
the base's anchor order). The differences:

* **Three reports, used together** (``guard.check_packet``): the raw report
  ``c29-preview.unasserted.json``, its SUPPLEMENT from ``verify_c29_report.py``
  and the delta report. The builder's asserted report was never written.
* **Selection binding.** The sandbox pins three files, not six, so
  ``oracle.py`` is not among them. This checkout's ``oracle.py`` is held to the
  approval's ``selected_oracle_py_sha256`` (the digest the supplement's
  selection ran on) before anything is built.
* **The construction evidence is a parameter** of :func:`construct`, so the
  same function, given the builder's SIMULATED evidence, can be checked
  store-free to rebuild the reviewed preview byte for byte
  (``.claude-pr/m2-rec29/construct_proof.py``).

Run from the repository root with schema 41 landed in this checkout's ``src``
(exactly ``native-c29/schema41.patch``) and BEFORE C29 is selected:

    python review-15d-m2/recording-c29/record_successor.py \
        --approval review-15d-m2/recording-c29/codex-approval.json \
        --preview review-15d-m2/native-c29/preview --inputs PRIVATE_DIR \
        --accepted BATCH=PATH [--accepted BATCH=PATH ...]   # all four

``PRIVATE_DIR`` holds ``rel/afterworlds.db`` and ``rel/leaves.json``; it is
read in place, never written, and the store is only ever copied. Each
``--accepted`` path is the render that batch was last recorded from
(``BUILD.md``'s four ``--proposal`` paths).

Order, each step refusing before the next (``guard.py``): the approval and
receipt; the branch, both commits and the packet files by digest; this
checkout's schema-41 files and ``oracle.py``; only then the builder, its
predecessor constants, the in-repository pins and the three reports; then the
private inputs and the preview. Write-once, then the native checks and the
read-only publication gate on a private store copy. Nothing is published or
selected here; selection edits ``oracle.py``, after which this refuses.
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
NATIVE = HERE.parent / "native-c29"
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE))

import guard as g  # noqa: E402

need = g.need
BUILDER = NATIVE / "build_c29_preview.py"
VERIFIER = NATIVE / "verify_c29_report.py"
DELTA_CHECK = NATIVE / "delta_check.py"
SANDBOX_SCRIPT = NATIVE / "sandbox.py"
#: shortcut: the raw report where the native run wrote it (git-ignored
#: ``preview/``, where the verifier reads it); move both constants if the
#: builder lane tracks it elsewhere for the packet commit.
PACKET = NATIVE / "preview/c29-preview.unasserted.json"
SUPPLEMENT = NATIVE / "reports/c29-supplement-85ba0d75f50e.json"
DELTA = NATIVE / "reports/c29-delta.json"
C29 = NATIVE / "candidate/c29.json"
SPAN_LEADS = NATIVE / "candidate/span_leads.json"
SELECTOR_ORACLE = REPO / "src/afterworlds/ingestion/mechanical/oracle.py"
ORACLES = REPO / "src/afterworlds/ingestion/mechanical/oracles"
PRIOR = ORACLES / "srd-5-2-1-corpus-8781d4e0-a3b-c28.json"
TARGET = ORACLES / "srd-5-2-1-corpus-8781d4e0-a3b-c29.json"
#: The approved builder imports ``afterworlds`` from ``--sandbox``: here, this
#: checkout's own ``src`` (schema 41 landed), held to ``SANDBOX_PINS`` first.
SANDBOX_ARGV = ("--sandbox", str(REPO / "src"))
FOLLOWUP = HERE / "recorded-followup.json"
VERIFY_FOLLOWUP = HERE / "verify-rerun/recorded-followup.verify.json"
EVIDENCE = frozenset({"reviewer", "accepted_at", "rule"})
ROWS = ("batches", "records", "review_unit_records", "schema_anchors")
#: Recorded C28's batch count: touched plus untouched must make it up (the raw
#: report's preservation: four touched, ``other_batches`` 20).
PRIOR_BATCHES = 24
#: Carried from the native evidence, not rerun here. Each names its source.
CARRIED = (
    "raw: batch_derivation, sweep, preservation, older_schemas, replay_control",
    "raw: 13 exact drop controls, 9 malformed variants, 5 payload refusals, "
    "8 schema refusals, 8 cases (native)",
    "raw: sandbox proof; committed oracles, selector files and pins unchanged",
    "supplement: every original builder assertion on the raw report as run "
    "but selection's three certification lines; the original assert_selection "
    "passed unchanged on the pinned M2 snapshot whose adapter certifies C28",
    "delta: c29-delta.json, independent re-parse of the 309 senses from the "
    "SRD ('all checks passed')",
)


def rel(path: Path) -> str:
    """Repository-relative where possible; private inputs by name only."""
    p = path.resolve()
    return p.relative_to(REPO).as_posix() if p.is_relative_to(REPO) else p.name


def packet_files(approval: dict[str, Any]) -> dict[Path, str]:
    """What Codex approved and the run executes or reads, by the approval's
    digests. The reports are bound separately, in ``report_files``."""
    return {
        BUILDER: approval["approved_builder_sha256"],
        VERIFIER: approval["approved_verifier_sha256"],
        DELTA_CHECK: approval["approved_delta_check_sha256"],
        SANDBOX_SCRIPT: approval["approved_sandbox_sha256"],
        C29: approval["c29_sha256"],
        SPAN_LEADS: approval["span_leads_sha256"],
        NATIVE / "schema41.patch": approval["schema_patch_sha256"],
    }


def report_files(approval: dict[str, Any]) -> dict[Path, str]:
    return {
        PACKET: approval["approved_packet_report_sha256"],
        SUPPLEMENT: approval["approved_supplement_report_sha256"],
        DELTA: approval["approved_delta_report_sha256"],
    }


def reports(approval: dict[str, Any]) -> tuple[dict[str, Any], ...]:
    """The raw report, the supplement and the delta report, from disk, each
    held to its digest."""
    return tuple(
        dict(json.loads(g.pinned_bytes(path, digest)))
        for path, digest in report_files(approval).items()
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
        f"{a['approval_sentence']!r} CRD Issue 15d (#231 M2) C29 successor, "
        f"{a['summary']} (packet review-15d-m2/native-c29 committed at "
        f"{a['approved_commit']} on {a['approved_branch']}; native run on "
        f"{a['native_commit']}; raw report sha256 "
        f"{a['approved_packet_report_sha256']} with SUPPLEMENT sha256 "
        f"{a['approved_supplement_report_sha256']} and delta sha256 "
        f"{a['approved_delta_report_sha256']}; builder sha256 "
        f"{a['approved_builder_sha256']}). Receipt {a['receipt']} sha256 "
        f"{a['receipt_sha256']}; raw C29 sha256 {a['c29_sha256']}; reviewed "
        f"preview sha256 {a['reviewed_preview_sha256']}; schema {a['schema'][0]} "
        f"{a['schema'][1]}; oracle identity {a['oracle_identity']}; projection "
        f"{a['projection']}; recorded {at}"
    )


def construct(
    b: Any,
    identities: dict[str, str],
    accepted: dict[str, Any],
    preview_dir: Path,
    *,
    rule_text: str,
    reviewer: str,
    at: str,
) -> Any:
    """The packet builder's ``chain`` with the given evidence: on recorded C28
    (never modified) each touched batch, in the base's anchor order, is excised
    against the proposal it was last accepted from and its C29 proposal
    (*identities*: batch -> expected identity) accepted in its place."""
    base = b.load_accepted_inputs(b.SUCCESSOR)
    anchors = {x.batch_id: x.proposal_identity for x in base.schema_anchors}
    order = [x.batch_id for x in base.schema_anchors if x.batch_id in identities]
    need(order == list(b.ACCEPTED) == list(identities), f"batch order {order}")
    state = base
    for batch in order:
        old_proposal = accepted[batch]
        need(b.proposal_identity(old_proposal) == anchors[batch], batch)
        new = b.load_proposal(preview_dir / f"{batch}-C29-PROPOSAL.json")
        need(b.proposal_identity(new) == identities[batch], f"{batch} identity")
        need((new.schema_version, new.schema_hash) == b.SCHEMA, f"{batch} schema")
        (old,) = [x for x in state.batches if x.batch_id == batch]
        excised, _ = b.excise(state, {batch: old_proposal.proposed_representation})
        state = b.accept_proposal(
            new,
            batch_id=batch,
            resolved_scope=old.resolved_scope,
            resolved_review_units=tuple(u.unit_id for u in new.proposed_review_units),
            prior=excised,
            rule=rule_text,
            reviewer=reviewer,
            accepted_at=at,
        )
    return state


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
    """The untouched batches' acceptance rows equal recorded C28's, in order."""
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

    # 1-2: the approval, the branch, both commits and the packet, before
    # anything else.
    a = g.load_approval(args.approval, HERE, REPO)
    branch = g.current_branch(REPO)
    need(branch == a["recording_branch"], f"on {branch}, not the recording branch")
    need(a.get("prior_oracle") == rel(PRIOR), "approval's prior oracle")
    need(a.get("successor_oracle") == rel(TARGET), "approval's successor oracle")
    files = {**packet_files(a), **report_files(a)}
    g.bind_to_digests(REPO, a["approved_commit"], files)
    packet_changes = g.native_run_is_this_source(
        REPO, a["native_commit"], a["approved_commit"]
    )
    print("approval, receipt, both commits and the packet bound", flush=True)

    # 3: this checkout's schema-41 files and its unselected oracle.py, then the
    # builder (loading ``afterworlds`` from this ``src``), its predecessor
    # constants, the in-repository pins and the three reports together.
    sys.path.insert(0, str(NATIVE))
    sandbox_pins = g.builder_sandbox_pins(BUILDER)
    check_pins({REPO / "src" / k: v for k, v in sandbox_pins.items()})
    check_pins({SELECTOR_ORACLE: a["selected_oracle_py_sha256"]})
    sys.argv = [sys.argv[0], *SANDBOX_ARGV]
    import build_c29_preview as b  # noqa: E402  (asserts schema 41 and its src)

    need(sandbox_pins == b.SANDBOX_PINS, "builder sandbox pins")
    need((REPO / "src").resolve() == b.SANDBOX, "builder sandbox is not this src")
    need(b.C29.resolve() == C29.resolve(), "builder candidate is not the packet's")
    b.bind_candidate(b.C29)
    c = b.c
    need(b.SUCCESSOR.resolve() == PRIOR.resolve(), "builder base")
    need(b.PINS[b.SUCCESSOR] == b.BASE_SHA256 == a["prior_oracle_sha256"], "C28")
    need(TARGET.parent.resolve() == b.COMMITTED_ORACLE_DIR.resolve(), "oracle dir")
    base = b.load_accepted_inputs(b.SUCCESSOR)
    need(b.oracle_identity(base.oracle) == b.BASE_ORACLE_IDENTITY, "C28 identity")
    b.anchored(base)
    need(not b.CONTROL, f"untouched pinned renders {sorted(b.CONTROL)}")
    receipt = REPO / a["receipt"]
    repo_pins = {
        **b.PINS,  # recorded C28, raw C27/C28/C29, span leads, scripts
        c.G1_PATH: c.G1_SHA256,
        c.PREDECESSOR_PATH: c.PREDECESSOR_SHA256,
        SELECTOR_ORACLE: a["selected_oracle_py_sha256"],
        receipt: a["receipt_sha256"],
        **files,
    }
    check_pins(repo_pins)
    packet, supplement, delta = reports(a)
    evidence_rows = g.check_packet(
        a,
        packet,
        supplement,
        delta,
        base=(b.BASE_SHA256, b.BASE_ORACLE_IDENTITY, b.BASE_PROJECTION),
        schema=b.SCHEMA,
        lift=b.LIFT_ID,
        accepted=b.ACCEPTED,
        candidate_pin=b.CANDIDATE_SHA256,
        span_leads_pin=b.SPAN_LEADS_SHA256,
    )
    touched = frozenset(a["proposals"])
    print("raw report, supplement, delta and in-repository pins verified", flush=True)

    # 4: private inputs (the store is pointed at, only ever copied) and the
    # reviewed preview with its rendered proposals, read in place.
    paths = accepted_paths(args.accepted, list(b.ACCEPTED))
    b.private_store(args.inputs)
    accepted, _ = b.proposals(paths, require_all=True)
    preview = args.preview / b.PREVIEW.name
    pins = {
        preview: a["reviewed_preview_sha256"],
        **{
            args.preview / f"{batch}-C29-PROPOSAL.json": v["rendered_sha256"]
            for batch, v in a["proposals"].items()
        },
        **{path: b.ACCEPTED[batch][0] for batch, path in paths.items()},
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

    identities = {k: v["proposal_identity"] for k, v in a["proposals"].items()}
    inputs = construct(
        b,
        identities,
        accepted,
        args.preview,
        rule_text=rule(a, at),
        reviewer=g.APPROVER,
        at=at,
    )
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
    need(prior_batches >= touched, "touched batches in C28")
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
    need(lifts == packet["lifts"], "lifts differ from the raw report's")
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
        "native_commit": a["native_commit"],
        "packet_changes_between_the_commits": len(packet_changes),
        "approved_branch": a["approved_branch"],
        "recording_branch": branch,
        "receipt_sha256": a["receipt_sha256"],
        "native_evidence": {
            "raw_report_sha256": a["approved_packet_report_sha256"],
            "raw_report_label": packet["label"],
            "supplement_sha256": a["approved_supplement_report_sha256"],
            "supplement_label": supplement["label"],
            "delta_report_sha256": a["approved_delta_report_sha256"],
            "delta_result": delta["result"],
            "builders_asserted_report": "never written; not claimed",
        },
        "approved_builder_sha256": a["approved_builder_sha256"],
        "approved_verifier_sha256": a["approved_verifier_sha256"],
        "approved_delta_check_sha256": a["approved_delta_check_sha256"],
        "selected_oracle_py_sha256": a["selected_oracle_py_sha256"],
        "certified_capability_sha256": a["certified_capability_sha256"],
        "proposal_identities": identities,
        "schema": a["schema"],
        "lifts": lifts,
        "oracle_identity": a["oracle_identity"],
        "projection": a["projection"],
        "payload_hash": a["projection_payload_hash"],
        "g1_sha256_after": g.sha(c.G1_PATH.read_bytes()),
        "predecessor_sha256_after": g.sha(c.PREDECESSOR_PATH.read_bytes()),
        "comparison_with_reviewed_preview": report,
        "untouched_rows_equal_c28_successor": untouched,
        "native": native,
        "carried_from_native_evidence": list(CARRIED),
    }
    out = g.write_followup(FOLLOWUP, VERIFY_FOLLOWUP, mode, followup)
    print("follow-up", rel(out))
    print("successor sha256", followup["successor_sha256"])


if __name__ == "__main__":
    main()
