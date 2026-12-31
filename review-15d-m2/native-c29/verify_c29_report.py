"""CRD Issue 15d (#231 M2) -- companion verifier of the C29 native raw report.

REVIEW MATERIAL ONLY: not an Owner acceptance, recording, publication or
activation, and not the builder's asserted report. It does NOT rerun the
materialization: ``build_c29_preview.py`` (pinned, imported unchanged), its
raw report, preview, proposals and the delta report are only read. It reads
no private store (none of its checks needs one).

Why it exists. The full native run (builder ``fde96363…`` on ``sandbox-c29``
= export(``ec968d34``) + ``schema41.patch``) wrote
``preview/c29-preview.unasserted.json`` and passed every assertion but
``assert_selection``. Its three failing lines are certification lines:
``ec968d34`` (the C28 check-in) commits recorded and selected C28 but still
the C27 adapter (``capability.py`` ``a048694a…``, ``CERTIFIED_RELEASE`` = C27's
projection ``25e1654b…``), so recorded C28 and the preview are both refused
``incompatible_certification`` on all 25 operations. The adapter that
certifies C28 is the M2 working-tree adapter, which is not committed.

What it proves:

A. On the raw report (REV adapter, as run). Integrity: every pin, the
   builder, preview, proposals, sandbox, committed oracles and selector files.
   Every original assertion re-run with the builder's own functions:
   ``assert_control``, ``assert_preserved``, ``assert_older``,
   ``assert_native`` and the final top-level checks. Of ``assert_selection``,
   every line but the three certification lines, as written; in their place the
   raw certification is stated as it is: the REV adapter certifies C27's
   projection, which this process recomputes from the committed C27 oracle,
   and refuses both C28 and the preview. Nothing here says the REV adapter
   certifies C28.
B. The original ``selection()`` and ``assert_selection``, unchanged, in a
   child process whose package is the M2 snapshot: export(``ec968d34``) + the
   uncommitted M2 adapter files as Codex diagnosed them + only the three
   ``schema41.patch`` files, pinned by its tree digest (recipe:
   ``.claude-pr/m2-builder29/selection_snapshot.py``; BUILD.md). The pinned
   preview is loaded, not rebuilt. Also: C28 certifies 45 operations, the
   contest refuses ``missing_authority`` without S1 and certifies with the
   Owner-accepted S1 supplement; the preview is refused on all 46 (with S1
   too): C29 cannot be selected under the adapter certified for C28.

Then it writes the supplement unasserted to scratch, and, after every
assertion, write-once ``reports/c29-supplement-<report12>.json``.

    python -I review-15d-m2/native-c29/verify_c29_report.py \\
        --sandbox .claude-pr/m2-builder29/sandbox-c29 \\
        --snapshot .claude-pr/m2-builder29/snapshot-m2-c28 \\
        --candidate-dir review-15d-m2/native-c29/candidate \\
        --proposal BATCH=PATH ...   (the four pinned renders)
"""

from __future__ import annotations

import argparse
import collections
import hashlib
import importlib.util
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
BUILDER = HERE / "build_c29_preview.py"
SCRATCH = REPO / ".claude-pr/m2-builder29/supplement"
sys.dont_write_bytecode = True

# ---------------------------------------------------------------------------
# PIN BLOCK: the unchanged evidence of the native run and the snapshot.
# ---------------------------------------------------------------------------
REV = "ec968d34fd33b95de1664fe73dbec57a35af7216"
BUILDER_SHA256 = "fde96363d0ec848531b98f111aebacf5c76d96e7a4c4733311906bbfd979237d"  # noqa: E501  # pragma: allowlist secret
RAW_REPORT = HERE / "preview/c29-preview.unasserted.json"
RAW_REPORT_SHA256 = "85ba0d75f50e8b6a7478941d431f62ae8520f5c9b8ce6a18b79943b54a5bd967"  # noqa: E501  # pragma: allowlist secret
PREVIEW_SHA256 = "c77e83740c7b8b5351d21a9ec9eda06b52857bb53897a962358e2174155ec6dd"  # noqa: E501  # pragma: allowlist secret
C29_PROPOSALS = {
    "animals": "dfab01591efdf60952795b6293629500e9ddd6feff2e2fba9369968e14ac72be",  # noqa: E501  # pragma: allowlist secret
    "magic-items": "cf74c637ffa3ff759027f1c4ec6483161e925d903b49aca81a7c76a3f985a30f",  # noqa: E501  # pragma: allowlist secret
    "monsters": "513cce9867a74785b76ad087f513e83eeb5691a086da2cf61fc938cbc4c0d9e1",  # noqa: E501  # pragma: allowlist secret
    "spell-descriptions": "73e378b3602813b29423149c3ad5566f6a34f0da1c021c5fe3418bdb31ee47b5",  # noqa: E501  # pragma: allowlist secret
}
DELTA_REPORT = HERE / "reports/c29-delta.json"
DELTA_REPORT_SHA256 = "0988c66a27b1596684b69e1e3ca922bc60b4f0f7c8a334bbb5dd8a47861eaf50"  # noqa: E501  # pragma: allowlist secret
DELTA_CHECK_SHA256 = "c82065da1be57c23db836262fde109e667d58cdd29651be506112b698af50ba8"  # noqa: E501  # pragma: allowlist secret
#: ``sandbox.py``'s tree digest of ``sandbox-c29`` (export(REV) + patch).
SANDBOX_TREE_SHA256 = "95ad3a65186a67480486068ccf708caaf9c674af2e2357451edcdbefff5264cc"  # noqa: E501  # pragma: allowlist secret
#: The M2 snapshot (``selection_snapshot.py build``): tree digest, overlay.
SNAPSHOT_TREE_SHA256 = "d23b7d01764a4004f71df020e270ce611c228d461b3da8f02e979bd29c7b7591"  # noqa: E501  # pragma: allowlist secret
OVERLAY = REPO / ".claude-pr/m2-builder29/adapter-m2-overlay.json"
OVERLAY_SHA256 = "b9952bc3297c172d791825bae1ca50927adbcd51a19576f90156d025a4e95f86"  # noqa: E501  # pragma: allowlist secret
SNAPSHOT_CAPABILITY_SHA256 = "addf274f02e7685adeaca7d7ef3029240410b93f706c89b6041918e9ba06aa9f"  # noqa: E501  # pragma: allowlist secret
#: C27's committed oracle and the projection REV's adapter certifies.
C27_ORACLE = "srd-5-2-1-corpus-8781d4e0-a3b-c27.json"
C27_PROJECTION = "25e1654b-2db5-5d8a-b340-f0a060407f29"
#: Live test helpers ``selection()`` imports (index_for, s1_entry): each must
#: be REV's blob; S1 itself is held to its accepted digest by ``builders.py``.
TEST_HELPERS = (
    "tests/__init__.py",
    "tests/services/__init__.py",
    "tests/services/dnd5e_state/__init__.py",
    "tests/services/dnd5e_state/builders.py",
)
S1_SHA256 = "c232a7863d3a31144ebb7fcdd2f7af6591b68b4f3cb096bf65ad6e6d3372c64a"  # noqa: E501  # pragma: allowlist secret
LABEL = (
    "SUPPLEMENT - companion verification of the C29 native raw report and of "
    "the original selection check on the M2 C28 adapter snapshot; not the "
    "builder's asserted report, not a recording, not an Owner acceptance"
)
# ---------------------------------------------------------------------------


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def args() -> argparse.Namespace:
    p = argparse.ArgumentParser()
    p.add_argument("--sandbox", type=Path, required=True)
    p.add_argument("--candidate-dir", type=Path, required=True)
    p.add_argument("--snapshot", type=Path)
    p.add_argument("--proposal", action="append", default=[])
    p.add_argument("--selection-only", action="store_true")
    return p.parse_args()


ARGS = args()
assert sha(BUILDER.read_bytes()) == BUILDER_SHA256, "builder bytes changed"
# The builder reads --sandbox and --candidate-dir from argv at import.
sys.argv = [
    str(BUILDER),
    "--sandbox",
    str(ARGS.sandbox),
    "--candidate-dir",
    str(ARGS.candidate_dir),
]
_spec = importlib.util.spec_from_file_location("build_c29_preview", BUILDER)
assert _spec and _spec.loader
b: Any = importlib.util.module_from_spec(_spec)
sys.modules["build_c29_preview"] = b
_spec.loader.exec_module(b)


def tree(root: Path) -> dict[str, str]:
    """``sandbox.py``'s tree rule: every file, ``__pycache__`` skipped."""
    return {
        p.relative_to(root).as_posix(): sha(p.read_bytes())
        for p in sorted(root.rglob("*"))
        if p.is_file() and "__pycache__" not in p.parts
    }


def tree_sha(root: Path) -> str:
    return sha(json.dumps(tree(root), sort_keys=True).encode())


def at_rev(path: str) -> bytes | None:
    got = subprocess.run(
        ["git", "cat-file", "blob", f"{REV}:{path}"], cwd=REPO, capture_output=True
    )
    return got.stdout if got.returncode == 0 else None


def helpers_are_revs() -> dict[str, bool]:
    out = {}
    for rel in TEST_HELPERS:
        live = REPO / rel
        out[rel] = at_rev(rel) == (live.read_bytes() if live.exists() else None)
    return out


def certify_all(index: Any) -> dict[str, str]:
    from afterworlds.pipeline.rpg.capability import (
        MANIFEST,
        AdjudicationRefusal,
        CapabilityStatus,
        certify,
    )

    out = {}
    for operation, capability in MANIFEST.items():
        if capability.status is not CapabilityStatus.EXECUTABLE:
            continue
        try:
            certify(operation, index)
            out[operation.value] = "certified"
        except AdjudicationRefusal as exc:
            out[operation.value] = exc.kind.value
    return dict(sorted(out.items()))


# ---------------------------------------------------------------------------
# B. The child: the original selection on the M2 snapshot
# ---------------------------------------------------------------------------


def selection_only() -> None:
    assert tree_sha(ARGS.sandbox) == SNAPSHOT_TREE_SHA256, "snapshot moved"
    assert all(helpers_are_revs().values()), helpers_are_revs()
    b.bind_candidate(b.C29)
    for p, digest in b.PINS.items():
        assert sha(p.read_bytes()) == digest, p
    facts = b.rows()
    assert sha(b.PREVIEW.read_bytes()) == PREVIEW_SHA256
    back = b.load_accepted_inputs(b.PREVIEW)
    sel = b.selection(back, facts)
    sys.path.insert(0, str(REPO))
    from afterworlds.pipeline.rpg.capability import CERTIFIED_RELEASE
    from tests.services.dnd5e_state.builders import S1_SHA256 as HELD_S1
    from tests.services.dnd5e_state.builders import index_for, s1_entry

    package, release = str(CERTIFIED_RELEASE[0]), CERTIFIED_RELEASE[1]
    selected = b.committed_inputs_for(package, release)
    s1 = (s1_entry(),)
    out = {
        "snapshot_tree_sha256": SNAPSHOT_TREE_SHA256,
        "test_helpers_are_revs": helpers_are_revs(),
        "s1_sha256": HELD_S1,
        "selection": sel,
        "with_s1": {
            "base": certify_all(index_for(selected, s1)),
            "preview": certify_all(index_for(back, s1)),
        },
    }
    print("SELECTION " + json.dumps(out, sort_keys=True), flush=True)
    b.assert_selection(sel)  # the original, unchanged
    print("ORIGINAL assert_selection PASSED", flush=True)


def assert_snapshot(child: dict[str, Any], report: dict[str, Any]) -> None:
    sel, s1 = child["selection"], child["with_s1"]
    assert child["s1_sha256"] == S1_SHA256
    assert sel["selector_files_sha256"] == {
        "afterworlds/ingestion/mechanical/oracle.py": report["selection"][
            "selector_files_sha256"
        ]["afterworlds/ingestion/mechanical/oracle.py"],
        "afterworlds/pipeline/rpg/capability.py": SNAPSHOT_CAPABILITY_SHA256,
    }
    assert sel["certified_release"][2] == b.BASE_PROJECTION
    base = collections.Counter(sel["base"]["certify"].values())
    assert base == {"certified": 45, "missing_authority": 1}, base
    assert sel["base"]["certify"]["contest"] == "missing_authority"
    assert set(s1["base"].values()) == {"certified"} and len(s1["base"]) == 46
    for cert in (sel["preview"]["certify"], s1["preview"]):
        assert len(cert) == 46 and set(cert.values()) == {"incompatible_certification"}
    assert sel["preview"]["projection"] == report["native"]["projection"]
    assert sel["base"]["projection"] == b.BASE_PROJECTION
    assert sel["governing_sets_moved"] == [] and sel["fingerprints_moved"] == []
    # Everything not certification equals the raw report's.
    same = (
        "readers",
        "records_with_changed_components",
        "qualifiers_before_after",
        "qualifiers_unchanged_on_every_record",
        "applicability_unchanged_on_every_component_and_option",
        "selected_oracle_identity",
        "selected_is_recorded_c28_byte_for_byte",
        "c28_is_the_only_unsuperseded_claimant",
    )
    for k in same:
        assert sel[k] == report["selection"][k], k


def run_child() -> dict[str, Any]:
    cmd = [
        sys.executable,
        "-I",
        str(Path(__file__).resolve()),
        "--selection-only",
        "--sandbox",
        str(ARGS.snapshot),
        "--candidate-dir",
        str(ARGS.candidate_dir),
    ]
    got = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    lines = got.stdout.splitlines()
    data = [x for x in lines if x.startswith("SELECTION ")]
    passed = "ORIGINAL assert_selection PASSED" in lines
    if got.returncode != 0 or not data or not passed:
        print(got.stdout[-4000:], got.stderr[-4000:])
        raise AssertionError(f"snapshot selection failed ({got.returncode})")
    out: dict[str, Any] = json.loads(data[0].removeprefix("SELECTION "))
    out["original_assert_selection_passed"] = passed
    return out


# ---------------------------------------------------------------------------
# A. The raw report, on the REV adapter it ran on
# ---------------------------------------------------------------------------


def integrity(
    report: dict[str, Any], paths: dict[str, Path], base: Any
) -> dict[str, Any]:
    out: dict[str, Any] = {
        "label_is_the_builders": report["label"]
        == "SIMULATION - review-only native preview; not an Owner acceptance",
        "builder_sha256_is_this_builder": report["builder_sha256"] == BUILDER_SHA256,
        "checkout_is_rev": report["checkout"]["head"] == REV,
        "candidate_id": report["candidate_id"] == b.CANDIDATE["candidate_id"],
        "preview_is_the_reports": report["preview_sha256"] == PREVIEW_SHA256
        and report["preview_bytes"] == b.PREVIEW.stat().st_size
        and report["preview_file"] == b.PREVIEW.name,
        "schema_is_41": report["schema"] == list(b.SCHEMA),
        "base_is_recorded_c28": report["base"]
        == {
            "file": b.SUCCESSOR.name,
            "sha256": b.BASE_SHA256,
            "oracle_identity": b.BASE_ORACLE_IDENTITY,
            "projection": b.BASE_PROJECTION,
            "schema": list(b.BASE_SCHEMA),
        },
        "pins_are_the_builders_and_hold_now": report["pins"]
        == {p.relative_to(b.REPO).as_posix(): d for p, d in sorted(b.PINS.items())}
        and all(sha(p.read_bytes()) == d for p, d in b.PINS.items()),
        "sandbox_tree_is_pinned": tree_sha(ARGS.sandbox) == SANDBOX_TREE_SHA256,
        "sandbox_equals_the_reports": b.sandbox_proof() == report["sandbox"],
        "committed_oracles_equal_the_reports": b.oracle_files()
        == report["committed_oracle_files"],
        "selector_files_equal_the_reports_and_revs": {
            f: sha((b.SANDBOX / f).read_bytes()) for f in b.SELECTOR_FILES
        }
        == report["selection"]["selector_files_sha256"]
        == {f: sha(at_rev(f"src/{f}") or b"") for f in b.SELECTOR_FILES},
        "store_pins_are_the_reports": report["private_inputs"]["store_sha256"]
        == b.c.STORE_SHA256
        and report["private_inputs"]["leaves_sha256"] == b.STORE_LEAVES_SHA256,
        "source_proposals_are_the_reports": report["private_inputs"][
            "accepted_proposals"
        ]
        == {
            batch: {
                "file": paths[batch].name,
                "rendered_sha256": v[0],
                "proposal_identity": v[1],
                "declared_schema": v[2],
            }
            for batch, v in b.ACCEPTED.items()
        },
        "touched_batches": report["touched_batches"] == list(b.ACCEPTED),
        "batch_derivation": b.derived_batches() == report["batch_derivation"],
        "sweep": b.sweep() == report["sweep"],
        "lifts": report["lifts"] == [*(lf.lift_id for lf in base.lifts), b.LIFT_ID],
    }
    delta = DELTA_REPORT.read_bytes()
    out["delta"] = {
        "sha256": sha(delta),
        "pinned": sha(delta) == DELTA_REPORT_SHA256
        and sha((HERE / "delta_check.py").read_bytes()) == DELTA_CHECK_SHA256,
        "names_the_preview_and_base": PREVIEW_SHA256.encode() in delta
        and b.BASE_SHA256.encode() in delta,
    }
    c29 = {}
    for batch, row in report["batches"].items():
        path = b.PREVIEW.parent / f"{batch}-C29-PROPOSAL.json"
        data = path.read_bytes()
        c29[batch] = (
            sha(data) == row["rendered_proposal_sha256"]
            and sha(data) == C29_PROPOSALS[batch]
            and len(data) == row["rendered_proposal_bytes"]
            and b.proposal_identity(b.load_proposal(path)) == row["proposal_identity"]
        )
    out["c29_proposals_match"] = c29
    assert all(v is True for v in out.values() if isinstance(v, bool)), out
    assert all(out["delta"].values()), out["delta"]
    assert set(c29) == set(b.ACCEPTED) == set(C29_PROPOSALS) and all(c29.values())
    return out


def rev_certification() -> dict[str, Any]:
    """What REV's adapter certifies, recomputed here; the raw selection's
    certification is then held to it."""
    from afterworlds.pipeline.rpg.capability import CERTIFIED_RELEASE

    c27 = b.load_accepted_inputs(b.COMMITTED_ORACLE_DIR / C27_ORACLE)
    cand = b.candidate_from_accepted_inputs(c27)
    projection = str(b.identify_projection(cand).projection_uuid)
    sys.path.insert(0, str(REPO))
    from tests.services.dnd5e_state.builders import index_for, s1_entry

    return {
        "certified_release": [str(x) for x in CERTIFIED_RELEASE],
        "c27_oracle_projection": projection,
        "c27_certify": certify_all(index_for(c27)),
        "c27_certify_with_s1": certify_all(index_for(c27, (s1_entry(),))),
    }


def assert_raw_selection(sel: dict[str, Any], rev: dict[str, Any], nat: Any) -> None:
    # The original assert_selection, line by line, but its three certification
    # lines (certified_release[2] == C28's, base equals it, base not refused).
    assert sel["selected_is_recorded_c28_byte_for_byte"] and sel["c28_not_superseded"]
    assert sel["selected_declares_schema_40_under_the_schema_41_build"]
    assert sel["selected_oracle_identity"] == b.BASE_ORACLE_IDENTITY
    assert sel["c28_is_the_only_unsuperseded_claimant"]
    assert sel["preview_not_in_committed_oracles"]
    assert not sel["preview"]["equals_certified_release"]
    assert set(sel["preview"]["certify"].values()) == {"incompatible_certification"}
    r = sel["readers"]
    assert r["every_other_fact_on_the_touched_records_identical"], r
    assert sel["records_with_changed_components"] == b.TOUCHED_RECORDS
    assert sel["qualifiers_unchanged_on_every_record"]
    assert sel["applicability_unchanged_on_every_component_and_option"]
    # In their place, the raw certification as it is: REV's adapter certifies
    # C27's projection (recomputed from C27's oracle), so it refuses C28 too.
    assert sel["certified_release"] == rev["certified_release"]
    assert rev["certified_release"][2] == rev["c27_oracle_projection"] == C27_PROJECTION
    assert "incompatible_certification" not in rev["c27_certify_with_s1"].values()
    assert sel["base"]["projection"] == b.BASE_PROJECTION != C27_PROJECTION
    assert not sel["base"]["equals_certified_release"]
    assert set(sel["base"]["certify"].values()) == {"incompatible_certification"}
    assert len(sel["base"]["certify"]) == len(sel["preview"]["certify"]) == 25
    assert sel["preview"]["projection"] == nat["projection"]


# ---------------------------------------------------------------------------
# Run
# ---------------------------------------------------------------------------


def main() -> None:
    t0 = time.monotonic()
    assert ARGS.sandbox.resolve() == b.SANDBOX and ARGS.snapshot is not None
    raw = RAW_REPORT.read_bytes()
    assert sha(raw) == RAW_REPORT_SHA256, f"raw report is {sha(raw)}"
    report = json.loads(raw)
    assert sha(b.PREVIEW.read_bytes()) == PREVIEW_SHA256
    # The builder's own binding, in its own order.
    b.bind_candidate(b.C29)
    leads = b.bind_spans()
    assert all(v for v in leads.values() if isinstance(v, bool)), leads
    base = b.load_accepted_inputs(b.SUCCESSOR)
    assert b.oracle_identity(base.oracle) == b.BASE_ORACLE_IDENTITY
    b.anchored(base)
    paths = b.parse_proposals(ARGS.proposal)
    accepted, _ = b.proposals(paths, require_all=True)
    checks = integrity(report, paths, base)
    print("integrity", round(time.monotonic() - t0), "s", flush=True)
    rev = rev_certification()
    print("rev certification", round(time.monotonic() - t0), "s", flush=True)
    # The snapshot: its tree pinned, and it differs from REV in exactly the
    # overlay's files plus the three schema-41 files.
    snap = tree(ARGS.snapshot)
    head = b._head_tree()  # REV's committed src/afterworlds blobs
    overlay_bytes = OVERLAY.read_bytes()
    overlay = json.loads(overlay_bytes)
    snapshot = {
        "tree_sha256": sha(json.dumps(snap, sort_keys=True).encode()),
        "overlay_sha256": sha(overlay_bytes),
        "overlay_files": len(overlay["files"]),
        "differs_from_rev_in_overlay_plus_schema41_only": sorted(
            k for k in snap.keys() | head.keys() if snap.get(k) != head.get(k)
        )
        == sorted({*overlay["files"], *b.SANDBOX_PINS}),
        "schema41_files_equal_the_sandboxes": all(
            snap[k] == d for k, d in b.SANDBOX_PINS.items()
        ),
        "capability_sha256": snap["afterworlds/pipeline/rpg/capability.py"],
    }
    assert snapshot["tree_sha256"] == SNAPSHOT_TREE_SHA256, snapshot
    assert snapshot["overlay_sha256"] == OVERLAY_SHA256, snapshot
    assert snapshot["differs_from_rev_in_overlay_plus_schema41_only"], snapshot
    assert snapshot["schema41_files_equal_the_sandboxes"], snapshot
    assert snapshot["capability_sha256"] == SNAPSHOT_CAPABILITY_SHA256
    child = run_child()
    print("snapshot selection", round(time.monotonic() - t0), "s", flush=True)

    nat = report["native"]
    out = {
        "label": LABEL,
        "verifier_sha256": sha(Path(__file__).read_bytes()),
        "builder_sha256": BUILDER_SHA256,
        "raw_report": {"file": RAW_REPORT.name, "sha256": sha(raw)},
        "preview": {"file": b.PREVIEW.name, "sha256": PREVIEW_SHA256},
        "checkout_of_the_raw_report": report["checkout"]["head"],
        "integrity": checks,
        "authority": {
            "raw_report": "ran on sandbox-c29 = export(REV) + schema41.patch; "
            "REV's adapter certifies C27's projection, not C28's",
            "snapshot": "export(REV) + the uncommitted M2 adapter (as in Codex's "
            "selection diagnostic copy) + the same three schema-41 files; "
            "uncommitted code, review evidence only",
        },
        "rev_certification": rev,
        "raw_selection_failed_lines": [
            "certified_release[2] == BASE_PROJECTION",
            "base.equals_certified_release",
            "incompatible_certification not in base.certify",
        ],
        "snapshot": snapshot,
        "snapshot_selection": child,
    }
    text = json.dumps(out, indent=1, sort_keys=True, default=str) + "\n"
    for p in (ARGS.sandbox, ARGS.snapshot, ARGS.candidate_dir, REPO, *paths.values()):
        if p.resolve().as_posix() in text or str(p.resolve()) in text:
            raise AssertionError("an absolute path reached the supplement")
    tag = sha(raw)[:12]
    SCRATCH.mkdir(parents=True, exist_ok=True)
    (SCRATCH / f"c29-supplement-{tag}.unasserted.json").write_text(
        text, "utf-8", newline="\n"
    )

    # A. Every original assertion on the raw report, by the builder's functions.
    b.assert_control(report["replay_control"])
    b.assert_preserved(report["preservation"])
    b.assert_older(report["older_schemas"], accepted)
    b.assert_native(nat)
    assert_raw_selection(report["selection"], rev, nat)
    assert report["sandbox_unchanged_by_run"]
    assert report["pins_after"] and report["committed_oracle_files_unchanged_by_run"]
    assert report["selector_files_unchanged_by_run"]
    assert report["schema"] == list(b.SCHEMA)
    # B. The original selection, passed in the child; its facts held here.
    assert child["original_assert_selection_passed"]
    assert_snapshot(child, report)
    final = HERE / f"reports/c29-supplement-{tag}.json"
    print("supplement", b.emit(final, text.encode("utf-8")), sha(text.encode("utf-8")))
    print("ALL SUPPLEMENT PROOFS PASSED", round(time.monotonic() - t0), "s")


if __name__ == "__main__":
    if ARGS.selection_only:
        selection_only()
    else:
        main()
