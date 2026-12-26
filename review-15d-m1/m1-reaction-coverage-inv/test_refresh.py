"""Self-test of the commit-pinned detection, the version move and the wiring.

    venv/Scripts/python.exe -m pytest -q --no-cov -p no:cacheprovider \
        review-15d-m1/m1-reaction-coverage-inv/test_refresh.py
"""

from __future__ import annotations

import hashlib
import importlib.util
import re
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("rc_refresh", HERE / "refresh.py")
assert _spec and _spec.loader
rf = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rf)

#: Tracked, linked at BASE, and changed by this batch: at ``fa3aab04`` its
#: blob is not the reviewed one.
CHANGED = "tests/pipeline/rpg/test_bounded_checks.py"
NEW = "tests/pipeline/rpg/test_m1_split_backstop.py"  # absent at fa3aab04
#: The reviewed commit, read from the data's one permalink (never retyped).
REV = rf.reviewed_at()


def _sha(path: str) -> str:
    return hashlib.sha256((rf.REPO / path).read_bytes()).hexdigest()


def _commit(ref: str) -> str:
    return str(rf.ev._git("rev-parse", "--verify", f"{ref}^{{commit}}").strip())


def test_each_pin_is_the_reviewed_commits_blob() -> None:
    """Read independently, one path at a time (``rev-parse <commit>:<path>``)."""
    paths = sorted({*rf.d.REVIEWED_FILES, rf.m.AC1_JSON})
    assert len(paths) == 20
    got = rf.pins(REV, paths)
    for path in paths:
        assert got[path] == rf.ev._git("rev-parse", f"{REV}:{path}").strip()


def test_the_permalink_names_the_exact_commit_here() -> None:
    assert rf.reviewed_commit() == rf.PERMALINK + REV
    assert _commit(REV) == REV  # full, exact, a commit in this repository


def test_the_readme_link_is_the_only_copy() -> None:
    """No Python file in this tool holds the id: README.md is the authority."""
    assert not hasattr(rf.d, "REVIEWED_COMMIT")
    for source in sorted(HERE.glob("*.py")):
        assert REV not in source.read_text(encoding="utf-8"), source.name


_LINE = f"{rf.MARKER} <{rf.PERMALINK}{{}}>"


@pytest.mark.parametrize(
    ("text", "why"),
    [
        ("no marker or link here", "found 0 and 0"),
        (f"{rf.MARKER} (to be decided)", "found 1 and 0"),  # marker, no link
        (f"see <{rf.PERMALINK}{{rev}}>", "found 0 and 1"),  # link, no marker
        (_LINE + "\n" + _LINE, "found 2 and 2"),  # duplicated line
        (_LINE + f"\nalso {rf.PERMALINK}{{rev}}", "found 1 and 2"),  # second link
        (f"{rf.MARKER} {rf.PERMALINK}{{rev}}", "is not"),  # not <link>
        (f"{rf.MARKER} <{rf.PERMALINK}{{rev}}> (old)", "is not"),  # trailing text
    ],
)
def test_a_missing_duplicate_or_malformed_readme_link_fails_closed(
    text: str, why: str
) -> None:
    with pytest.raises(SystemExit, match=re.escape(why)):
        rf.reviewed_commit(text.replace("{}", REV).replace("{rev}", REV))


def test_the_readme_link_is_read_verbatim() -> None:
    other = "0" * len(REV)
    assert rf.reviewed_commit(_LINE.format(other)) == rf.PERMALINK + other


@pytest.mark.parametrize(
    "reference",
    [
        "http://github.com/AfterworldsAI/afterworlds/commit/" + REV,
        "https://github.com/AfterworldsAI/other/commit/" + REV,
        "https://github.com/AfterworldsAI/afterworlds/tree/" + REV,
        REV,  # a bare id is not the evidence reference
    ],
)
def test_only_the_canonical_permalink_is_read(reference: str) -> None:
    with pytest.raises(SystemExit, match="REVIEWED_COMMIT is not a"):
        rf.reviewed_at(reference)


@pytest.mark.parametrize(
    "revision",
    [
        REV[:8],  # this commit, short
        REV.upper(),  # this commit, not its exact id
        REV + "/",  # a trailing path on the permalink
        "HEAD",  # moving
        "crd-15d/m1-reaction-coverage",  # moving
        "0" * len(REV),  # unknown
    ],
)
def test_only_an_exact_known_commit_is_a_reference(revision: str) -> None:
    """Each reaches :func:`pins` through the permalink, as the refresh reads it."""
    with pytest.raises(SystemExit, match="REVIEWED_COMMIT's id"):
        rf.pins(rf.reviewed_at(rf.PERMALINK + revision), [CHANGED])


def test_a_tree_object_is_not_a_commit() -> None:
    tree = rf.ev._git("rev-parse", f"{REV}^{{tree}}").strip()
    with pytest.raises(SystemExit, match="not a commit"):
        rf.pins(tree, [CHANGED])


def test_a_reviewed_file_absent_from_the_commit_is_refused() -> None:
    base = _commit(rf.d.BASE)
    with pytest.raises(SystemExit, match=f"absent from {base}.*{NEW}"):
        rf.pins(base, [CHANGED, NEW])
    with pytest.raises(SystemExit, match="absent from"):
        rf.pins(REV, ["tests/pipeline/rpg/no_such_file.py"])


def test_only_a_matching_blob_is_handed_on_as_reviewed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ac1 = rf.m.AC1_JSON
    now = {NEW: "b1", CHANGED: "b2", ac1: "cat"}
    at = {NEW: "b1", CHANGED: "old", ac1: "cat"}
    monkeypatch.setattr(rf, "blobs", lambda paths: {p: now[p] for p in paths})
    monkeypatch.setattr(rf, "pins", lambda rev, paths: {p: at[p] for p in paths})
    monkeypatch.setattr(rf.d, "REVIEWED_FILES", {NEW: "read", CHANGED: "read"})
    for how, blob, want in (
        (None, "cat", None),
        ("r", "cat", _sha(ac1)),
        ("r", "x", ""),
    ):
        monkeypatch.setattr(rf.d, "AC1_CATALOGUE_REVIEWED", how)
        at[ac1] = blob
        rf.translate()
        assert want == rf.d.AC1_CATALOGUE_SHA
    assert {NEW: (_sha(NEW), "read"), CHANGED: ("unreviewed", "read")} == rf.d.REVIEWED


@pytest.mark.parametrize("reviewed_at", ["reviewed", "base"])
def test_a_changed_file_and_catalogue_are_rejected_at_another_commit(
    monkeypatch: pytest.MonkeyPatch, reviewed_at: str
) -> None:
    """Negative control through the chain's own detection, real git only: the
    same working tree is accepted against the reviewed commit and rejected,
    file and catalogue, against ``BASE`` where both differ."""
    revision = REV if reviewed_at == "reviewed" else _commit(rf.d.BASE)
    reference = rf.PERMALINK + revision
    monkeypatch.setattr(rf, "reviewed_commit", lambda text=None: reference)
    monkeypatch.setattr(rf.d, "REVIEWED_FILES", {CHANGED: "read"})
    monkeypatch.setattr(rf.d, "DRAFTS", ())
    blob = rf.blobs([CHANGED])[CHANGED]
    assert (rf.pins(revision, [CHANGED])[CHANGED] == blob) is (
        reviewed_at == "reviewed"
    )
    pending = rf.detect({f"{CHANGED}::test_x"}, set())
    said = f"{rf.SAID}{CHANGED} (now blob {blob})"
    catalogue = f"the AC1 catalogue is not the one reviewed at {reference} (now blob "
    rejected = reviewed_at == "base"
    assert (said in pending) is rejected
    assert any(p.startswith(catalogue) for p in pending) is rejected
    assert not any(p.startswith(rf.SAID) and p != said for p in pending)


def test_every_draft_is_pending(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rf.rr, "_detect", lambda linked, collected: [])
    monkeypatch.setattr(rf, "translate", lambda: {rf.m.AC1_JSON: "x"})
    monkeypatch.setattr(rf.d, "DRAFTS", ("a",))
    assert rf.detect(set(), set()) == ["draft: a"]


def test_the_batch_is_bound_at_the_reviewed_content() -> None:
    """No draft is left, and every reviewed file (and the catalogue) on disk
    is its blob at the README's reviewed commit: a file edited after review fails here
    (and in detection) until it is re-read at a new commit."""
    assert rf.d.DRAFTS == ()
    assert rf.d.AC1_CATALOGUE_REVIEWED is not None
    paths = sorted({*rf.d.REVIEWED_FILES, rf.m.AC1_JSON})
    assert rf.blobs(paths) == rf.pins(REV, paths)


def test_the_version_move_gains_the_four_answering_operations() -> None:
    (a0, a1), (m0, m1) = (
        rf.d.HEADER_CHANGE["adapter_version"],
        rf.d.HEADER_CHANGE["manifest_version"],
    )
    was, now = rf.d.EXCLUSION_CHANGE
    common = {
        "oracle_file": "srd-x-c27.json",
        "oracle_sha256": "sha256:" + "a" * 64,
        "projection_uuid": "p" * 36,
        "representation_schema": "5d-representation-schema-39",
        "package_uuid": "pkg",
        "release_version": "rel",
        "override_set_uuid": "ovr",
    }
    bh: dict[str, Any] = {
        "adapter_version": a0,
        "manifest_version": m0,
        "exclusions": [was],
        "retired": [],
        **common,
    }
    gen = {"adapter_version": a1, "manifest_version": m1, "exclusions": [now]}
    proof = {k: bh[k] for k in rf.inv._PROOF_BINDING} | {"digest": "d1"}
    base = {
        "header": bh,
        "rows": [{"id": "proved", "digest": "d1", "proof": proof}]
        + [
            {"id": i, "digest": "d", "certificate_inputs": ["x"]}
            for i in rf.d.INPUTS_GAINED
        ],
    }
    want = sorted({"x", *rf.d._ANSWERING})
    membership = SimpleNamespace(
        header={**common, **gen},
        rows={"proved": {"digest": "d1"}}
        | {i: {"digest": "d", "certificate_inputs": want} for i in rf.d.INPUTS_GAINED},
    )
    result, moved = rf.rr.record(base, membership)
    assert moved == set()
    assert result["rows"][0]["proof"]["adapter_version"] == a1
    assert all(r["certificate_inputs"] == want for r in result["rows"][1:])
    membership.rows["play.actions/reaction_timing"]["certificate_inputs"] = ["x"]
    with pytest.raises(SystemExit, match="moved unpinned|did not move"):
        rf.rr.record(base, membership)


def test_every_module_reads_this_batchs_data() -> None:
    assert rf.rr.d is rf.ci.d is rf.ri.d is rf.ev.d is rf.d
    assert rf.ri.detect is rf.detect and rf.ci.record is rf.rr.record
    assert rf.ci.CANDIDATE == HERE / "CANDIDATE-UNVERIFIED.txt"
    assert rf.d.BASE == "fa3aab04" and rf.d.cd is rf.d.rv
    assert rf.README == HERE / "README.md"
    assert rf.d.EXCLUSION_CHANGE[0] == rf.d.rv.EXCLUSION_CHANGE[1]
