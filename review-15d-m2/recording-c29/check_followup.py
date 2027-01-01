"""CRD Issue 15d C29: store-free check of the recording's follow-ups.

Until the approved C29 recording runs there is nothing to check, and this
fails on the missing follow-ups. After a record run and a verify rerun, from
the repository root:

    python -I -B review-15d-m2/recording-c29/check_followup.py

It checks that the record and verify follow-ups are equal except ``mode``, and
that the successor bytes, receipt, approval copy, commits, identity,
projection, payload, schema, last lift and selection pins match the approval.
It also checks the native results (validate 0, reconstruction ``[]``, gate
passed) and that C28 is unchanged. Exits 1 on any failure.
"""

import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
rec = json.loads((HERE / "recorded-followup.json").read_text(encoding="utf-8"))
ver = json.loads(
    (HERE / "verify-rerun/recorded-followup.verify.json").read_text(encoding="utf-8")
)
a = json.loads((HERE / "codex-approval.json").read_text(encoding="utf-8"))


def sha(p: str | Path) -> str:
    return hashlib.sha256((REPO / p).read_bytes()).hexdigest()


checks = {
    "modes": (rec["mode"], ver["mode"]) == ("record", "verify"),
    "record_equals_verify_except_mode": {k: v for k, v in rec.items() if k != "mode"}
    == {k: v for k, v in ver.items() if k != "mode"},
    "successor_on_disk": sha(rec["successor"]) == rec["successor_sha256"],
    "approval_copy": sha(rec["approval_copy"]) == rec["approval_copy_sha256"],
    "receipt": sha(a["receipt"]) == rec["receipt_sha256"] == a["receipt_sha256"],
    "prior_c28_unchanged": rec["prior_successor_sha256_after"]
    == a["prior_oracle_sha256"]
    == sha(a["prior_oracle"]),
    "identity": rec["oracle_identity"] == a["oracle_identity"],
    "projection": rec["projection"] == a["projection"] == rec["native"]["projection"],
    "payload": rec["payload_hash"]
    == a["projection_payload_hash"]
    == rec["native"]["payload_hash"],
    "schema": rec["schema"] == a["schema"],
    "lift_last": rec["lifts"][-1] == "5d-lift-schema-40-to-41",
    "commits": (rec["approved_commit"], rec["native_commit"])
    == (a["approved_commit"], a["native_commit"]),
    "selection_pins": (
        rec["selected_oracle_py_sha256"],
        rec["certified_capability_sha256"],
    )
    == (a["selected_oracle_py_sha256"], a["certified_capability_sha256"]),
    "validate_0": rec["native"]["validate_candidate_finding_count"] == 0,
    "reconstruction": rec["native"]["verify_reconstruction"] == [],
    "gate": bool(rec["native"]["gate_passed"]) and not rec["native"]["gate_failures"],
    "no_outside_acceptance_differences": not rec["comparison_with_reviewed_preview"][
        "outside_acceptance_differences"
    ],
    "untouched_equal_c28": all(
        v
        for k, v in rec["untouched_rows_equal_c28_successor"].items()
        if k != "untouched_batches"
    ),
}
print(json.dumps(checks, indent=1))
print("successor", rec["successor_sha256"], "recorded", rec["recorded_at"])
bad = [k for k, v in checks.items() if not v]
print("FAILED" if bad else "ALL CHECKS TRUE", bad)
sys.exit(1 if bad else 0)
