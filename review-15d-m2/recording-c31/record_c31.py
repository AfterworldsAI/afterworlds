"""Record the approved CRD Issue 15d C31 successor (schema 43, #231 M2).

PREPARED, NOT RUN. Nothing here has been executed with real inputs, and
nothing may be until Codex has verified the native C31 preview and written the
approval copy this script requires (``--approval``, shape in ``README.md``).

C31 is recorded C30 with one batch, ``combat-damage-breaking``, replaced: its
accepted C28 render (held to C30's anchor) is excised and the reviewed C31
render (``native-c31/preview/combat-damage-breaking-C31-PROPOSAL.json``, held
to the approval's digest and identity) is accepted in its place under the
approval's evidence. This is the C29 method (``recording-c29/
record_successor.py``, whose comparison helpers it imports by digest) in the
single-script form of ``recording-c30/record_c30.py`` (whose native checks it
imports by digest). Schema 43 is Owner Decision 2026-12-31 (option A,
ADR-005d Decision 4); this script records data only.

Run from the repository root with schema 43 landed in ``src`` and BEFORE C31
is selected (``STORE`` is a configured G1 store file, only ever copied):

    venv/Scripts/python.exe review-15d-m2/recording-c31/record_c31.py \
        --approval APPROVAL.json --preview review-15d-m2/native-c31/preview STORE

Each step refuses before the next: the approval and its receipt; HEAD
descends from the base; the landed schema files and live schema 43; C30 as
approved, unsuperseded and selected; the packet candidate, the C28 render and
the C31 render by digest and identity; then construction, comparison with the
reviewed preview (only ``reviewer``/``accepted_at``/``rule`` on the touched
batch may differ), identity and projection, write-once (a second run is
``verify`` and writes only ``verify-rerun/``), and validation, reconstruction
and the publication gate on a temporary copy of ``STORE``. Nothing is
published or selected; selection edits ``oracle.py``, after which a record run
refuses.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
NATIVE = REPO / "review-15d-m2/native-c31"
ORACLES = REPO / "src/afterworlds/ingestion/mechanical/oracles"
SCRIPTS = REPO / ".claude/review-notes/issue-15b-c9-native/scripts"
sys.path.insert(0, str(REPO / "src"))

#: ``main`` 5d59a8f5 (after #268): recorded, selected C30.
BASE = "5d59a8f57d1f8dd0a8a42444cea6bcfc8adb213c"
#: The landed schema-43 files. ``projection.py`` and ``schema_lift.py`` are
#: exactly ``schema43.patch``; ``representation.py`` is the patch plus the
#: prose-only docstrings recording the Owner decision (schema hash unchanged).
LANDED = {
    "afterworlds/ingestion/mechanical/representation.py": "7cfdd32a826d104d60adc53ae0ec414301aa5c629220490f81d10b0f7be29448",  # noqa: E501  # pragma: allowlist secret
    "afterworlds/ingestion/mechanical/projection.py": "78f8535410363a13fdfb44e865be61a3450458800a2ccbcbb8c3d8010812feb4",  # noqa: E501  # pragma: allowlist secret
    "afterworlds/ingestion/mechanical/schema_lift.py": "005b03656f451a4a82c8df57b068926b70c1811deae3b28e3bdc1fc9c69adc95",  # noqa: E501  # pragma: allowlist secret
}
SCHEMA = (
    "5d-representation-schema-43",
    "8c448039678479f9790a9a3170cbc611a6dd44ca9c152c18dd0ff7aaa9d8ba77",  # noqa: E501  # pragma: allowlist secret
)
LIFT = "5d-lift-schema-42-to-43"
BATCH = "combat-damage-breaking"
C30_NAME = "srd-5-2-1-corpus-8781d4e0-a3b-c30.json"
C31_NAME = "srd-5-2-1-corpus-8781d4e0-a3b-c31.json"
C30_SHA = "b3f831e140b9fbfb6324bf2d0507313490f7135f147e7a8b89bc12e07817a848"  # noqa: E501  # pragma: allowlist secret
PINNED = {
    NATIVE
    / "candidate/c31.json": "f77d9e61279436fc7a6efe6fd8f2e3252705e79d7c868db49df36146cf726b88",  # noqa: E501  # pragma: allowlist secret
    NATIVE
    / "schema43.patch": "f2c988c0f11abfa9ecd421082958dcad3a8ea83d93da0d5b04be6a96bc1b3e30",  # noqa: E501  # pragma: allowlist secret
    REPO
    / "review-15d-m2/native-c28/preview/combat-damage-breaking-C28-PROPOSAL.json": "9570cd2a07f4b26a414b56b0bf43c61c6885bc87bfd250bf5f8a424cc7148800",  # noqa: E501  # pragma: allowlist secret
    SCRIPTS
    / "excise.py": "80a177b3787ba563156bf7994759729c91af8fe699a429ce9ec2fbe29f0162a3",  # noqa: E501  # pragma: allowlist secret
    REPO
    / "review-15d-m2/recording-c29/record_successor.py": "e211ff24c9e271b37f2e47a2112a7ba2e7b08fbf70377a6b76d1b490ff122764",  # noqa: E501  # pragma: allowlist secret
    REPO
    / "review-15d-m2/recording-c29/guard.py": "5f7b3a14fa79ab5071d4fb6f8cddb884474ac7f54b8af326ff5d7a63e77c31cc",  # noqa: E501  # pragma: allowlist secret
    REPO
    / "review-15d-m2/recording-c30/record_c30.py": "52489c0b5740a2ce5be972fd1570ad6ff27744ad03c21f432d28525ef7389728",  # noqa: E501  # pragma: allowlist secret
}
OLD_RENDER = (
    REPO / "review-15d-m2/native-c28/preview/combat-damage-breaking-C28-PROPOSAL.json"
)
NEW_RENDER_NAME = "combat-damage-breaking-C31-PROPOSAL.json"
PREVIEW_NAME = "srd-5-2-1-corpus-8781d4e0-a3b-c31-PREVIEW.json"
#: What the approval copy must state; every value non-empty.
APPROVAL_KEYS = (
    "approver",
    "approval_sentence",
    "approved_on",
    "receipt",
    "receipt_sha256",
    "native_report_sha256",
    "reviewed_preview_sha256",
    "proposal_sha256",
    "proposal_identity",
    "oracle_identity",
    "projection",
    "projection_payload_hash",
)
FOLLOWUP = HERE / "recorded-followup.json"
VERIFY_FOLLOWUP = HERE / "verify-rerun/recorded-followup.verify.json"


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def need(ok: object, why: str) -> None:
    if not ok:
        raise SystemExit(f"REFUSED: {why}")


def git(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=REPO, capture_output=True, text=True)


def pinned_module(name: str, path: Path) -> ModuleType:
    """Import *path* only once its digest is the pinned one."""
    need(sha(path.read_bytes()) == PINNED[path], f"{path.name} moved")
    spec = importlib.util.spec_from_file_location(name, path)
    need(spec is not None and spec.loader is not None, f"load {path.name}")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_approval(path: Path) -> dict[str, Any]:
    a = dict(json.loads(path.read_text("utf-8")))
    missing = [k for k in APPROVAL_KEYS if not a.get(k)]
    need(not missing, f"approval lacks {missing}")
    receipt = REPO / a["receipt"]
    need(receipt.is_file(), "no receipt")
    need(sha(receipt.read_bytes()) == a["receipt_sha256"], "receipt digest")
    need(
        a["reviewed_preview_sha256"] in receipt.read_text("utf-8"),
        "receipt names another C31",
    )
    return a


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--approval", type=Path, required=True)
    ap.add_argument("--preview", type=Path, required=True)
    ap.add_argument("store", type=Path)
    args = ap.parse_args()
    store = args.store.resolve()
    need(store.is_file(), f"no store {store.name}")

    # 1: the approval and receipt; HEAD descends from the base.
    a = load_approval(args.approval)
    need(git("merge-base", "--is-ancestor", BASE, "HEAD").returncode == 0, "HEAD")

    # 2: the landed schema and this checkout's library.
    for rel, want in LANDED.items():
        need(sha((REPO / "src" / rel).read_bytes()) == want, f"{rel} is not landed")
    import afterworlds
    from afterworlds.ingestion.mechanical.acceptance import accept_proposal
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
    from afterworlds.ingestion.mechanical.proposal import (
        load_proposal,
        proposal_identity,
    )
    from afterworlds.ingestion.mechanical.representation import (
        REPRESENTATION_SCHEMA_VERSION,
        representation_schema_hash,
    )

    need(
        Path(afterworlds.__file__).resolve().is_relative_to(REPO / "src"),
        "afterworlds is not this checkout's",
    )
    need(COMMITTED_ORACLE_DIR.resolve() == ORACLES.resolve(), "oracle dir")
    live = (REPRESENTATION_SCHEMA_VERSION, representation_schema_hash())
    need(live == SCHEMA, f"live schema {live}")

    # 3: recorded C30 as approved, unsuperseded and (for a record run) selected.
    prior, target = ORACLES / C30_NAME, ORACLES / C31_NAME
    raw30 = prior.read_bytes()
    need(sha(raw30) == C30_SHA, "C30 is not the approved bytes")
    c30 = load_accepted_inputs(prior)
    need(serialize_accepted_inputs(c30) == raw30, "C30 does not round-trip")
    binding = c30.oracle.binding
    selected = committed_inputs_for(binding.package_uuid, binding.release_version)
    selected_raw = None if selected is None else serialize_accepted_inputs(selected)
    if not target.exists():
        need(C30_SHA not in SUPERSEDED_ORACLE_SHA256, "C30 is already superseded")
        need(selected_raw == raw30, "C30 is not the selected release")
    else:
        need(selected_raw in (raw30, target.read_bytes()), "selected release")

    # 4: the packet, both renders and the reviewed preview, by digest.
    for path, want in PINNED.items():
        need(sha(path.read_bytes()) == want, f"{path.name} differs from its pin")
    new_render = args.preview / NEW_RENDER_NAME
    preview = args.preview / PREVIEW_NAME
    need(sha(new_render.read_bytes()) == a["proposal_sha256"], "C31 render digest")
    need(sha(preview.read_bytes()) == a["reviewed_preview_sha256"], "preview digest")
    (anchor,) = [x for x in c30.schema_anchors if x.batch_id == BATCH]
    old = load_proposal(OLD_RENDER, expected_identity=anchor.proposal_identity)
    new = load_proposal(new_render, expected_identity=a["proposal_identity"])
    need(proposal_identity(new) == a["proposal_identity"], "C31 proposal identity")
    need((new.schema_version, new.schema_hash) == SCHEMA, "C31 proposal schema")

    # 5: construction: the library's excise -> accept_proposal chain on C30.
    excise = pinned_module("excise", SCRIPTS / "excise.py").excise

    at = (
        json.loads(FOLLOWUP.read_text("utf-8"))["recorded_at"]
        if target.exists()
        else datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    )
    mode = "verify" if target.exists() else "record"
    need(mode == "verify" or at > a["approved_on"], f"recording time {at}")
    rule = (
        f"{a['approval_sentence']} CRD Issue 15d (#231 M2) C31 successor: "
        f"{BATCH} gains play.combat/ending_in_occupied_space's trigger and size "
        f"exception at schema 43 (Owner Decision 2026-12-31, option A). Approver "
        f"{a['approver']}; receipt {a['receipt']} sha256 {a['receipt_sha256']}; "
        f"native report sha256 {a['native_report_sha256']}; reviewed preview "
        f"sha256 {a['reviewed_preview_sha256']}; recorded {at}"
    )
    (recorded,) = [x for x in c30.batches if x.batch_id == BATCH]
    excised, _ = excise(c30, {BATCH: old.proposed_representation})
    c31 = accept_proposal(
        new,
        batch_id=BATCH,
        resolved_scope=recorded.resolved_scope,
        resolved_review_units=tuple(u.unit_id for u in new.proposed_review_units),
        prior=excised,
        rule=rule,
        reviewer=a["approver"],
        accepted_at=at,
    )
    data = serialize_accepted_inputs(c31)
    need(b"SIMULATION" not in data, "simulated evidence in the recording")

    # 6: against the reviewed preview and recorded C30 (C29's helpers).
    r29 = pinned_module(
        "record_c29", REPO / "review-15d-m2/recording-c29/record_successor.py"
    )
    touched = frozenset({BATCH})
    report = r29.compare(preview.read_bytes(), data, touched)
    print(json.dumps(report, indent=1), flush=True)
    need(not report["outside_acceptance_differences"], "outside acceptance")
    need(report["acceptance_equal_after_blanking_evidence"], "non-evidence")
    need(not report["evidence_changed_outside_touched"], "untouched evidence")
    need(all(report["untouched_rows_in_same_order"].values()), "untouched order")
    untouched = r29.untouched_equal_prior(raw30, data, touched)
    need(all(untouched[coll] for coll in r29.ROWS), f"untouched rows {untouched}")
    need(
        untouched["untouched_batches"] == len({x.batch_id for x in c30.batches}) - 1,
        "untouched batch count",
    )
    need(oracle_identity(c31.oracle) == a["oracle_identity"], "oracle identity")
    need((c31.oracle.schema_version, c31.oracle.schema_hash) == SCHEMA, "schema")
    lifts = [x.lift_id for x in c31.lifts]
    need(lifts == [x.lift_id for x in c30.lifts] + [LIFT], f"lifts {lifts[-3:]}")

    # 7: write once, reload, identify.
    if mode == "verify":
        need(target.read_bytes() == data, "the recorded C31 differs")
    else:
        target.write_bytes(data)
        print("wrote", target.relative_to(REPO).as_posix(), flush=True)
    on_disk = target.read_bytes()
    reloaded = load_accepted_inputs(target)
    need(serialize_accepted_inputs(reloaded) == on_disk, "C31 does not round-trip")
    candidate = candidate_from_accepted_inputs(reloaded)
    identified = identify_projection(candidate)
    need(str(identified.projection_uuid) == a["projection"], "projection")
    need(identified.payload_hash == a["projection_payload_hash"], "payload hash")
    need(list(validate_schema_binding(candidate)) == [], "schema binding")

    # 8: validation, reconstruction and the gate on a store copy (C30's checks).
    r30 = pinned_module(
        "record_c30", REPO / "review-15d-m2/recording-c30/record_c30.py"
    )
    native = r30.native_checks(reloaded, store, at)
    print(json.dumps(native, indent=1), flush=True)
    need(native["validate_candidate_finding_count"] == 0, "validate_candidate")
    need(native["verify_reconstruction"] == [], "reconstruction")
    need(native["reconstructed_payload_identical"], "reconstructed payload")
    need(
        native["projection"] == native["reidentified_projection"] == a["projection"],
        "reconstructed projection",
    )
    need(native["gate_passed"] and not native["gate_failures"], "publication gate")
    need(sha(prior.read_bytes()) == C30_SHA, "C30 changed during the run")
    for path, want in PINNED.items():
        need(sha(path.read_bytes()) == want, f"{path.name} changed during the run")

    followup = {
        "mode": mode,
        "recorded_at": at,
        "approver": a["approver"],
        "approval_copy": args.approval.name,
        "approval_copy_sha256": sha(args.approval.read_bytes()),
        "receipt": a["receipt"],
        "receipt_sha256": a["receipt_sha256"],
        "base_commit": BASE,
        "landed_schema_files": LANDED,
        "prior": f"src/afterworlds/ingestion/mechanical/oracles/{C30_NAME}",
        "prior_sha256_after": sha(prior.read_bytes()),
        "successor": f"src/afterworlds/ingestion/mechanical/oracles/{C31_NAME}",
        "successor_sha256": sha(on_disk),
        "successor_bytes": len(on_disk),
        "reviewed_preview_sha256": a["reviewed_preview_sha256"],
        "native_report_sha256": a["native_report_sha256"],
        "proposal_identity": a["proposal_identity"],
        "schema": list(SCHEMA),
        "lifts_last": lifts[-3:],
        "oracle_identity": a["oracle_identity"],
        "projection": a["projection"],
        "payload_hash": a["projection_payload_hash"],
        "comparison_with_reviewed_preview": report,
        "untouched_rows_equal_c30": untouched,
        "native": {k: v for k, v in native.items() if k != "store_copied_from_sha256"},
    }
    out = FOLLOWUP if mode == "record" else VERIFY_FOLLOWUP
    if mode == "verify":
        was = json.loads(FOLLOWUP.read_text("utf-8"))
        need(
            {k: v for k, v in was.items() if k != "mode"}
            == {k: v for k, v in followup.items() if k != "mode"},
            "verify differs",
        )
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(followup, indent=1) + "\n", "utf-8", newline="\n")
    print("follow-up", out.relative_to(REPO).as_posix())
    print("successor sha256", followup["successor_sha256"])


if __name__ == "__main__":
    main()
