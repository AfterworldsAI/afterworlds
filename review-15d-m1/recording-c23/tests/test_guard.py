"""The C23 recording refuses without a genuine approval or on any digest
mismatch, and never overwrites; its recertification refuses any change the
reviewed candidate does not make. Synthetic inputs only: no approval, oracle
or store is read or written here.

    python scripts/run_focused_tests.py \
        --check review-15d-m1/recording-c23/guard.py \
        review-15d-m1/recording-c23/tests/test_guard.py
"""

from __future__ import annotations

import copy
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "recert"))
sys.dont_write_bytecode = True

import behaviour_matrix as bm  # noqa: E402
import freeze_variant_input as fv  # noqa: E402
import governing_components as gc  # noqa: E402
import guard as g  # noqa: E402

PREVIEW, COMMIT = "a" * 64, "c" * 40
SENTENCE = (
    f"I approve C23 at {COMMIT} for recording under schema 35 with "
    f"preview SHA-256 {PREVIEW}."
)
SCHEMA = ("5d-representation-schema-35", "5" * 64)
LIFT = "5d-lift-schema-34-to-35"
BASE = ("b" * 64, "d" * 64, bm.C22_PROJECTION)
ACCEPTED = {
    "character-origins-feats": ("11" * 32, "12" * 32, "5d-representation-schema-31"),
    "classes": ("31" * 32, "32" * 32, "5d-representation-schema-33"),
}
SUMMARY = "Speed, Resistance and Armor Class sheet grants with typed authority"
NEW = {b: ("4" + v[0][1:], "6" + v[1][1:]) for b, v in ACCEPTED.items()}


def approval_data(receipt: str) -> dict[str, Any]:
    return {
        "approver": g.APPROVER,
        "approver_is_owner": False,
        "approval_sentence": SENTENCE,
        "owner_delegation": g.OWNER_DELEGATION,
        "approved_on": "2026-12-14",
        "receipt": receipt,
        "receipt_sha256": "0" * 64,
        "approved_commit": COMMIT,
        "approved_branch": "crd-15d/m1-contributors",
        "recording_branch": "crd-15d/m1-contributors",
        "approved_packet_report_sha256": "e1" * 32,
        "approved_delta_report_sha256": "e2" * 32,
        "approved_builder_sha256": "e3" * 32,
        "approved_delta_check_sha256": "e4" * 32,
        "c23_sha256": "e5" * 32,
        "reviewed_preview_sha256": PREVIEW,
        "prior_oracle_sha256": BASE[0],
        "oracle_identity": "f1" * 32,
        "projection": "01234567-89ab-5cde-8f01-23456789abcd",
        "projection_payload_hash": "f2" * 32,
        "schema": list(SCHEMA),
        "lift": LIFT,
        "summary": SUMMARY,
        "proposals": {
            b: {"rendered_sha256": v[0], "proposal_identity": v[1]}
            for b, v in NEW.items()
        },
        "replaced_proposals": {
            b: {"rendered_sha256": v[0], "proposal_identity": v[1]}
            for b, v in ACCEPTED.items()
        },
    }


def write(home: Path, data: dict[str, Any], quotes: list[str] | None = None) -> Path:
    """The receipt states every value of *data*; returns the approval copy."""
    quotes = (
        [g.OWNER_DELEGATION, data["approval_sentence"]] if quotes is None else quotes
    )
    lines = ["# Codex approval of C23", *(f"> {q}" for q in quotes)]
    lines += [f"- {k}: {json.dumps(v)}" for k, v in sorted(data.items())]
    receipt = home.parent / data["receipt"]
    receipt.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    data["receipt_sha256"] = g.sha(receipt.read_bytes())
    path = home / "codex-approval.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


@pytest.fixture
def home(tmp_path: Path) -> Path:
    h = tmp_path / "recording-c23"
    h.mkdir()
    return h


def valid(home: Path) -> Path:
    return write(home, approval_data("recording-c23/codex-approval-2026-12-14.md"))


def test_a_genuine_shaped_approval_loads(home: Path) -> None:
    a = g.load_approval(valid(home), home, home.parent)
    assert a["reviewed_preview_sha256"] == PREVIEW


@pytest.mark.parametrize("missing", [None, "absent.json"])
def test_no_approval_refuses(home: Path, missing: str | None) -> None:
    path = None if missing is None else home / missing
    with pytest.raises(g.Refused, match="no Codex approval"):
        g.load_approval(path, home, home.parent)


def test_an_approval_outside_the_recording_folder_refuses(home: Path) -> None:
    path = valid(home)
    moved = home.parent / path.name
    path.rename(moved)
    with pytest.raises(g.Refused, match="not in recording-c23"):
        g.load_approval(moved, home, home.parent)


@pytest.mark.parametrize(
    ("field", "value", "why"),
    [
        ("approver", "Owner", "approver"),
        ("approver", "SIMULATION reviewer", "approver"),
        ("approver_is_owner", True, "Codex's"),
        ("owner_delegation", "You can approve anything.", "delegation"),
        ("approved_on", "13/12/2026", "approved_on"),
        ("approved_commit", "c" * 39, "approved commit"),
    ],
)
def test_a_wrong_approver_or_delegation_refuses(
    home: Path, field: str, value: Any, why: str
) -> None:
    data = approval_data("recording-c23/r.md")
    data[field] = value
    with pytest.raises(g.Refused, match=why):
        g.load_approval(write(home, data), home, home.parent)


@pytest.mark.parametrize(
    "sentence",
    [
        SENTENCE,
        SENTENCE.replace(f"at {COMMIT}", f"at commit {COMMIT}"),
        f"Codex ACCEPTS C23 preview SHA-256 {PREVIEW} at {COMMIT} for recording "
        "under schema 35.",
        f"Codex approves C23 at {COMMIT} for recording under schema 35, preview "
        f"SHA-256 {PREVIEW}.",
        # The 14 Dec form: the opening disclaimer is the one admitted negation.
        f"Under standing Owner delegation Codex, not Owner, approves C23 at "
        f"{COMMIT} for recording under schema 35 with preview SHA-256 "
        f"{PREVIEW} on 14 Dec 2026.",
        f"Codex, not Owner, approves C23 at {COMMIT} for recording under schema "
        f"35 with preview SHA-256 {PREVIEW}.",
    ],
)
def test_codexs_wording_may_vary_around_the_required_elements(
    home: Path, sentence: str
) -> None:
    data = approval_data("recording-c23/r.md")
    data["approval_sentence"] = sentence
    assert g.load_approval(write(home, data), home, home.parent)


@pytest.mark.parametrize(
    ("sentence", "why"),
    [
        (SENTENCE.replace("C23", "C22"), "accepting C23"),
        (SENTENCE.replace("C23", "C220"), "accepting C23"),
        (SENTENCE.replace("I approve", "Claude approves"), "accepting C23"),
        (SENTENCE.replace("I approve", "I reviewed"), "accepting C23"),
        (SENTENCE.replace("schema 35", "schema 33"), "schema 35"),
        (SENTENCE.replace("for recording", "for review"), "schema 35"),
        (SENTENCE + " Not for publication.", "hedged"),
        (SENTENCE.replace("for recording", "unless re-run, for recording"), "hedged"),
        (SENTENCE.replace(PREVIEW, PREVIEW.upper()), "preview digest"),
        (SENTENCE.replace(f" at {COMMIT}", ""), "approved commit"),
        (f"{SENTENCE} Also C23 preview SHA-256 {'b' * 64}.", "preview digest"),
        # Only the exact opening disclaimer is exempt from the hedge check.
        (
            SENTENCE.replace("I approve", "Codex, not Owner, does not approve"),
            "accepting C23",
        ),
        (
            "Under standing Owner delegation Codex, not Owner, approves C23 at "
            f"{COMMIT} for recording under schema 35 with preview SHA-256 "
            f"{PREVIEW}, not for publication.",
            "hedged",
        ),
        (SENTENCE.replace("I approve", "Codex, not the Owner, approves"), "C23"),
    ],
)
def test_a_sentence_missing_a_required_element_refuses(
    home: Path, sentence: str, why: str
) -> None:
    data = approval_data("recording-c23/r.md")
    data["approval_sentence"] = sentence
    with pytest.raises(g.Refused, match=why):
        g.load_approval(write(home, data), home, home.parent)


@pytest.mark.parametrize(
    ("field", "why"),
    [("reviewed_preview_sha256", "preview digest"), ("approved_commit", "commit")],
)
def test_the_sentence_must_name_the_approved_preview_and_commit(
    home: Path, field: str, why: str
) -> None:
    data = approval_data("recording-c23/r.md")
    data[field] = "9" * len(data[field])
    with pytest.raises(g.Refused, match=why):
        g.load_approval(write(home, data), home, home.parent)


def test_a_receipt_edited_after_its_digest_refuses(home: Path) -> None:
    path = valid(home)
    receipt = home / "codex-approval-2026-12-14.md"
    receipt.write_bytes(receipt.read_bytes() + b"\n")
    with pytest.raises(g.Refused, match="receipt digest"):
        g.load_approval(path, home, home.parent)


@pytest.mark.parametrize(
    "quotes",
    [
        [SENTENCE, g.OWNER_DELEGATION],
        [SENTENCE],
        [g.OWNER_DELEGATION, SENTENCE, "Codex also said this."],
    ],
)
def test_the_receipt_must_quote_exactly_delegation_then_sentence(
    home: Path, quotes: list[str]
) -> None:
    data = approval_data("recording-c23/r.md")
    with pytest.raises(g.Refused, match="quote exactly"):
        g.load_approval(write(home, data, quotes), home, home.parent)


def test_a_missing_receipt_or_one_outside_the_folder_refuses(home: Path) -> None:
    path = write(home, approval_data("recording-c23/r.md"))
    (home / "r.md").rename(home.parent / "r.md")
    with pytest.raises(g.Refused, match="missing"):
        g.load_approval(path, home, home.parent)
    path = write(home, approval_data("r.md"))
    with pytest.raises(g.Refused, match="receipt is not in"):
        g.load_approval(path, home, home.parent)


@pytest.mark.parametrize(
    "field",
    [
        "approved_packet_report_sha256",
        "approved_delta_report_sha256",
        "approved_builder_sha256",
        "approved_delta_check_sha256",
        "c23_sha256",
        "prior_oracle_sha256",
        "oracle_identity",
        "projection_payload_hash",
    ],
)
def test_a_digest_the_receipt_does_not_state_refuses(home: Path, field: str) -> None:
    """The copy changed after the receipt was written: its digest is no
    longer in the receipt."""
    path = valid(home)
    data = json.loads(path.read_text("utf-8"))
    data[field] = "7" * 64
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(g.Refused, match="does not state"):
        g.load_approval(path, home, home.parent)


def test_a_proposal_digest_the_receipt_does_not_state_refuses(home: Path) -> None:
    path = valid(home)
    data = json.loads(path.read_text("utf-8"))
    data["proposals"]["character-origins-feats"]["rendered_sha256"] = "7" * 64
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(g.Refused, match="does not state"):
        g.load_approval(path, home, home.parent)


def test_a_summary_the_receipt_does_not_state_refuses(home: Path) -> None:
    """The recording's rule quotes the summary, so the receipt must state it."""
    path = valid(home)
    data = json.loads(path.read_text("utf-8"))
    data["summary"] = "Loathsome Limbs as well"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(g.Refused, match="does not state summary"):
        g.load_approval(path, home, home.parent)


def test_a_missing_field_refuses(home: Path) -> None:
    data = approval_data("recording-c23/r.md")
    del data["approved_builder_sha256"]
    with pytest.raises(g.Refused, match="lacks"):
        g.load_approval(write(home, data), home, home.parent)


# --------------------------------------------------------------------------
# The approved commit binds the packet files
# --------------------------------------------------------------------------


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-c", "core.autocrlf=false", *args],
        cwd=repo,
        capture_output=True,
        check=True,
        text=True,
    ).stdout.strip()


@pytest.fixture
def repo(tmp_path: Path) -> tuple[Path, str, Path]:
    r = tmp_path / "repo"
    r.mkdir()
    _git(r, "init", "-q")
    _git(r, "config", "user.email", "t@example.invalid")
    _git(r, "config", "user.name", "t")
    _git(r, "config", "core.autocrlf", "false")
    f = r / "builder.py"
    f.write_bytes(b"print('packet')\n")
    _git(r, "add", "builder.py")
    _git(r, "commit", "-q", "-m", "packet")
    return r, _git(r, "rev-parse", "HEAD"), f


def test_files_equal_at_the_approved_commit_bind(repo: tuple[Path, str, Path]) -> None:
    r, commit, f = repo
    g.bind_to_commit(r, commit, {f: g.sha(f.read_bytes())})


def test_a_file_edited_since_the_approved_commit_refuses(
    repo: tuple[Path, str, Path],
) -> None:
    r, commit, f = repo
    f.write_bytes(b"print('edited')\n")
    with pytest.raises(g.Refused, match="differs from"):
        g.bind_to_commit(r, commit, {f: g.sha(f.read_bytes())})
    with pytest.raises(g.Refused, match="approved digest"):
        g.bind_to_commit(r, commit, {f: g.sha(b"print('packet')\n")})


def test_an_uncommitted_or_missing_file_refuses(repo: tuple[Path, str, Path]) -> None:
    r, commit, _ = repo
    new = r / "delta_check.py"
    new.write_bytes(b"x\n")
    with pytest.raises(g.Refused, match="not committed"):
        g.bind_to_commit(r, commit, {new: g.sha(b"x\n")})
    with pytest.raises(g.Refused, match="missing"):
        g.bind_to_commit(r, commit, {r / "gone.json": "0" * 64})


def test_a_report_is_read_from_the_approved_commit_not_the_disk(
    repo: tuple[Path, str, Path],
) -> None:
    """A peer's rerun deletes or rewrites a report on disk; the approved
    bytes still come from the commit, held to the approved digest."""
    r, commit, f = repo
    approved = f.read_bytes()
    f.unlink()
    assert g.committed_bytes(r, commit, f, g.sha(approved)) == approved
    f.write_bytes(b"rerun\n")
    assert g.committed_bytes(r, commit, f, g.sha(approved)) == approved
    with pytest.raises(g.Refused, match="differs from its digest"):
        g.committed_bytes(r, commit, f, g.sha(b"rerun\n"))
    with pytest.raises(g.Refused, match="not committed"):
        g.committed_bytes(r, commit, r / "absent.json", "0" * 64)


def test_an_unknown_or_foreign_commit_refuses(repo: tuple[Path, str, Path]) -> None:
    r, commit, f = repo
    digest = {f: g.sha(f.read_bytes())}
    with pytest.raises(g.Refused, match="not found"):
        g.bind_to_commit(r, "0" * 40, digest)
    _git(r, "checkout", "-q", "-b", "side")
    (r / "side.txt").write_bytes(b"s\n")
    _git(r, "add", "side.txt")
    _git(r, "commit", "-q", "-m", "side")
    side = _git(r, "rev-parse", "HEAD")
    _git(r, "checkout", "-q", commit)
    with pytest.raises(g.Refused, match="history"):
        g.bind_to_commit(r, side, digest)


# --------------------------------------------------------------------------
# The packet and delta reports agree with the approval and the builder
# --------------------------------------------------------------------------


def packet_and_delta(a: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    rows = {"batches": 1, "records": 10, "review_unit_records": 2}
    packet = {
        "builder_sha256": a["approved_builder_sha256"],
        "preview_sha256": PREVIEW,
        "oracle_identity": a["oracle_identity"],
        "schema": list(SCHEMA),
        "lifts": ["5d-lift-schema-32-to-33", LIFT],
        "touched_batches": list(ACCEPTED),
        "batches": {
            b: {"rendered_proposal_sha256": v[0], "proposal_identity": v[1]}
            for b, v in NEW.items()
        },
        "private_inputs": {
            "accepted_proposals": {
                b: {
                    "rendered_sha256": v[0],
                    "proposal_identity": v[1],
                    "declared_schema": v[2],
                }
                for b, v in ACCEPTED.items()
            }
        },
        "native": {
            "projection": a["projection"],
            "payload_hash": a["projection_payload_hash"],
        },
        "base": {"sha256": BASE[0], "oracle_identity": BASE[1], "projection": BASE[2]},
        "pins": {g.CANDIDATE_PIN: a["c23_sha256"]},
        "checkout": {"head": COMMIT, "uncommitted_under_src_or_tests": ["src/x.py"]},
        "preservation": {
            f"acceptance.{coll}.{b}": {"rows_before_after": [n, n]}
            for coll, n in rows.items()
            for b in ACCEPTED
        },
    }
    delta = {
        "preview_sha256": PREVIEW,
        "recorded_c22_sha256": BASE[0],
        "result": "all checks passed",
    }
    return packet, delta


def check(a: dict[str, Any], packet: dict[str, Any], delta: dict[str, Any]) -> Any:
    return g.check_packet(
        a,
        packet,
        delta,
        base=BASE,
        schema=SCHEMA,
        lift=LIFT,
        accepted=ACCEPTED,
        candidate_pin=a["c23_sha256"],
    )


def test_a_consistent_packet_gives_the_rows_to_reissue() -> None:
    a = approval_data("r.md")
    assert check(a, *packet_and_delta(a)) == {
        "batches": 2,
        "records": 20,
        "review_unit_records": 4,
    }


def _set(d: dict[str, Any], path: str, value: Any) -> None:
    *head, last = path.split(".")
    for k in head:
        d = d[k]
    d[last] = value


@pytest.mark.parametrize(
    "path",
    [
        "packet.builder_sha256",
        "packet.preview_sha256",
        "packet.oracle_identity",
        "packet.schema",
        "packet.lifts",
        "packet.touched_batches",
        "packet.batches.character-origins-feats.proposal_identity",
        "packet.private_inputs.accepted_proposals.character-origins-feats.proposal_identity",
        "packet.native.projection",
        "packet.native.payload_hash",
        "packet.base.sha256",
        "packet.base.projection",
        "packet.pins",
        "packet.checkout.uncommitted_under_src_or_tests",
        "packet.preservation.acceptance.batches.classes",
        "delta.preview_sha256",
        "delta.recorded_c22_sha256",
        "delta.result",
        "approval.prior_oracle_sha256",
        "approval.replaced_proposals.classes.rendered_sha256",
        "approval.proposals.classes.proposal_identity",
    ],
)
def test_any_mismatched_packet_value_refuses(path: str) -> None:
    a = approval_data("r.md")
    packet, delta = packet_and_delta(a)
    docs = {"packet": packet, "delta": delta, "approval": a}
    where, rest = path.split(".", 1)
    if rest == "pins":
        packet["pins"][g.CANDIDATE_PIN] = "7" * 64
    elif rest == "checkout.uncommitted_under_src_or_tests":
        packet["checkout"][rest[9:]] = ["src/afterworlds/ingestion/mechanical/x.py"]
    elif rest.startswith("preservation."):
        packet["preservation"]["acceptance.batches.classes"] = {
            "rows_before_after": [1, 2]
        }
    elif rest in ("schema", "lifts", "touched_batches"):
        _set(docs[where], rest, list(reversed(docs[where][rest])))
    else:
        _set(docs[where], rest, "7" * 64)
    with pytest.raises(g.Refused):
        check(a, packet, delta)


# --------------------------------------------------------------------------
# Write-once
# --------------------------------------------------------------------------


def test_record_creates_and_never_replaces(tmp_path: Path) -> None:
    target = tmp_path / "c23.json"
    assert g.write_once(target, b"one", "record") == b"one"
    with pytest.raises(FileExistsError):
        g.write_once(target, b"two", "record")
    assert target.read_bytes() == b"one"


def test_verify_against_different_bytes_refuses_and_writes_nothing(
    tmp_path: Path,
) -> None:
    target = tmp_path / "c23.json"
    target.write_bytes(b"recorded")
    with pytest.raises(g.Refused, match="differs"):
        g.write_once(target, b"rebuilt", "verify")
    assert target.read_bytes() == b"recorded"
    with pytest.raises(g.Refused):
        g.write_once(target, b"recorded", "overwrite")


def test_verify_never_overwrites_the_record_followup(tmp_path: Path) -> None:
    record = tmp_path / "recorded-followup.json"
    verify = tmp_path / "verify-rerun/recorded-followup.verify.json"
    assert g.write_followup(record, verify, "record", {"mode": "record"}) == record
    with pytest.raises(FileExistsError):
        g.write_followup(record, verify, "record", {"mode": "again"})
    assert g.write_followup(record, verify, "verify", {"mode": "verify"}) == verify
    assert json.loads(record.read_text("utf-8")) == {"mode": "record"}
    assert json.loads(verify.read_text("utf-8")) == {"mode": "verify"}


# --------------------------------------------------------------------------
# The recorder itself refuses before importing the builder
# --------------------------------------------------------------------------


def test_the_recorder_without_an_approval_refuses_before_anything(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import record_successor as rs

    def state() -> tuple[str | None, list[str]]:
        target = g.sha(rs.TARGET.read_bytes()) if rs.TARGET.exists() else None
        return target, sorted(p.name for p in rs.HERE.iterdir())

    before = state()
    for flag in ([], ["--approval", str(tmp_path / "none.json")]):
        argv = ["record_successor.py", *flag]
        for name in ("preview", "inputs"):
            argv += [f"--{name}", str(tmp_path / name)]
        argv += ["--accepted", f"classes={tmp_path / 'classes'}"]
        monkeypatch.setattr(sys, "argv", argv)
        with pytest.raises(g.Refused, match="no Codex approval"):
            rs.main()
    assert "build_c23_preview" not in sys.modules
    assert state() == before


def test_accepted_paths_must_be_exactly_the_builders_batches() -> None:
    import record_successor as rs

    batches = ["character-origins-feats", "classes"]
    given = ["classes=/p/c.json", "character-origins-feats=/p/m=x.json"]
    assert rs.accepted_paths(given, batches) == {
        "classes": Path("/p/c.json"),
        "character-origins-feats": Path("/p/m=x.json"),
    }
    for bad in (
        None,
        ["classes=/p/c.json"],
        [*given, "classes=/p/again.json"],
        [*given, "animals=/p/a.json"],
        ["classes", "character-origins-feats=/p/m.json"],
    ):
        with pytest.raises(g.Refused, match="--accepted"):
            rs.accepted_paths(bad, batches)


def test_compare_allows_evidence_only_on_the_touched_batches() -> None:
    import record_successor as rs

    def doc(reviewer: str) -> bytes:
        rows = [
            {"batch_id": b, "unit_id": "u", "reviewer": reviewer if b != "x" else "r0"}
            for b in ("x", "classes", "character-origins-feats")
        ]
        batches = [{"batch_id": r["batch_id"], "rule": r["reviewer"]} for r in rows]
        return json.dumps(
            {
                "representation": {"a": 1},
                "acceptance": {
                    "batches": batches,
                    "records": rows,
                    "review_unit_records": rows,
                    "lifts": [1],
                },
            }
        ).encode()

    touched = frozenset({"classes", "character-origins-feats"})
    ok = rs.compare(doc("SIM"), doc("Codex"), touched)
    assert ok["acceptance_equal_after_blanking_evidence"]
    assert ok["evidence_rows_changed"] == {
        "batches": 2,
        "records": 2,
        "review_unit_records": 2,
    }
    assert not ok["evidence_changed_outside_touched"]
    assert rs.compare(doc("SIM"), doc("Codex"), frozenset({"classes"}))[
        "evidence_changed_outside_touched"
    ]
    prior, recorded = json.loads(doc("SIM")), json.loads(doc("Codex"))
    prior["acceptance"]["schema_anchors"] = recorded["acceptance"]["schema_anchors"] = (
        []
    )
    same = rs.untouched_equal_prior(
        json.dumps(prior).encode(), json.dumps(recorded).encode(), touched
    )
    assert same == {
        "untouched_batches": 1,
        "batches": True,
        "records": True,
        "review_unit_records": True,
        "schema_anchors": True,
    }


# --------------------------------------------------------------------------
# Recertification checks
# --------------------------------------------------------------------------


def _governing() -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    proj = "01234567-89ab-5cde-8f01-23456789abcd"
    evidence = {
        "binding": {"projection_uuid": proj},
        "operations_whose_governing_set_moved": ["saving_throw"],
        "operations": {
            "saving_throw": {"components_changed_from_c22": [["a", "b"]]},
            "dash": {"components_changed_from_c22": []},
        },
        "components_changed_from_c22": {"components": ["a/b"]},
        "record_templates": {
            "digest_moved_templates": {"a": {"c22_digest_stored_in": []}}
        },
        "pins_differing_from_evidence": [],
    }
    packet = {
        "native": {"projection": proj},
        "selection": {
            "governing_sets_moved": [],
            "records_with_changed_components": ["a"],
        },
        "preservation": {"file.components.changed": ["a/b"]},
    }
    return evidence, packet, {"projection": proj}


def test_recertification_passes_only_when_it_agrees_with_the_packet() -> None:
    """Moved governing sets need not equal the packet's (they depend on the
    recording head's capability.py), but may change only the packet's
    changed components."""
    evidence, packet, followup = _governing()
    proj = followup["projection"]
    assert gc.problems(evidence, packet, followup, proj) == []
    for edit, why in [
        (lambda e: e.update(pins_differing_from_evidence=["saving_throw"]), "re-pin"),
        (
            lambda e: e["operations"]["dash"].update(
                components_changed_from_c22=[["glossary.dash", "extra_movement"]]
            ),
            "outside the packet's components",
        ),
        (
            lambda e: e["components_changed_from_c22"].update(components=["a/c"]),
            "changed components",
        ),
        (
            lambda e: e["record_templates"]["digest_moved_templates"]["a"].update(
                c22_digest_stored_in=["tests/x.py"]
            ),
            "stale",
        ),
        (lambda e: e["binding"].update(projection_uuid="other"), "projection"),
    ]:
        bad = copy.deepcopy(evidence)
        edit(bad)
        found = gc.problems(bad, packet, followup, proj)
        assert any(why in p for p in found), found
    assert gc.problems(evidence, packet, followup, "other") == [
        "CERTIFIED_RELEASE does not name the recording"
    ]


def _matrix_evidence() -> dict[str, Any]:
    return {
        "bindings": {"c22": bm.C22_PROJECTION, "c23": "p"},
        "added_equal_the_reviewed_candidate": True,
        "removed": {},
        "applicability_changed": {},
        "applicability_equal_the_reviewed_candidate": True,
        "handling_changed": {},
        "handling_equal_the_reviewed_candidate": True,
        "candidate_new_family_facts": 4,
        "new_family_facts_in_the_release": {"c22": 0, "c23": 4},
        "readers": bm.READERS,
        "diagnostic_variant_equals_recorded": True,
    }


def test_behaviour_matrix_refuses_any_unexpected_change() -> None:
    followup = {"projection": "p"}
    evidence = _matrix_evidence()
    assert bm.problems(evidence, followup) == []
    for key, value in [
        ("bindings", {"c22": "other", "c23": "p"}),
        ("added_equal_the_reviewed_candidate", False),
        ("removed", {"x/y": ["{}"]}),
        ("applicability_equal_the_reviewed_candidate", False),
        ("handling_equal_the_reviewed_candidate", False),
        ("new_family_facts_in_the_release", {"c22": 0, "c23": 3}),
        ("new_family_facts_in_the_release", {"c22": 1, "c23": 4}),
        ("readers", {**bm.READERS, "pipeline/rpg/x.py": ["CreatureRegenerationFact"]}),
        ("diagnostic_variant_equals_recorded", False),
    ]:
        assert bm.problems({**evidence, key: value}, followup), key


def test_fact_and_component_diffs_are_per_component() -> None:
    before = {"r/a": ["1"], "r/b": ["2"]}
    after = {"r/a": ["1", "3"], "r/b": ["2"], "r/c": ["4"]}
    assert bm.diff(before, after) == {"r/a": ["3"], "r/c": ["4"]}
    assert bm.diff(after, before) == {}
    assert bm.changed({"r/a": "null", "r/b": "x"}, {"r/a": "y", "r/b": "x"}) == {
        "r/a": ["null", "y"]
    }


def test_compact_applicability_drops_only_unset_fields() -> None:
    full = {"kind": "condition_state", "condition": "incapacitated", "negated": True}
    stored = {**full, "feature": None, "options": [], "extra": {}}
    assert bm.compact(stored) == full
    assert bm.compact(None) is None


def test_candidate_component_changes_are_keyed_like_the_release() -> None:
    applies = {"kind": "condition_state", "condition": "incapacitated", "negated": True}
    candidate = {
        "component_applicability": [
            {"record_key": "r", "component_key": "c", "applies_when": applies}
        ],
        "handling_moves": [
            {
                "record_key": "r",
                "component_key": "c",
                "from": "prose_bound",
                "to": "mixed",
            }
        ],
    }
    assert bm.candidate_component_changes(candidate) == (
        {"r/c": bm.canon(applies)},
        {"r/c": ["prose_bound", "mixed"]},
    )


def test_the_variant_is_rebuilt_from_c22_and_frozen_input() -> None:
    c22 = {"r/c": {"facts": ["f1"], "applies_when": "null", "handling": "prose_bound"}}
    frozen = {
        "components": [
            {
                "record_key": "r",
                "component_key": "c",
                "added_facts": ["f2"],
                "applies_when": "{}",
                "handling": "mixed",
            }
        ]
    }
    assert bm.rebuild_variant(c22, frozen) == {
        "r/c": {"facts": ["f1", "f2"], "applies_when": "{}", "handling": "mixed"}
    }


def test_a_facts_only_variant_is_compared_on_its_facts_alone() -> None:
    c22 = {"r/c": {"facts": ["f1"], "applies_when": "null", "handling": "x"}}
    frozen = {
        "components": [{"record_key": "r", "component_key": "c", "added_facts": ["f2"]}]
    }
    variant = bm.rebuild_variant(c22, frozen)
    assert variant == {"r/c": {"facts": ["f1", "f2"]}}
    recorded = {"r/c": {"facts": ["f1", "f2"], "applies_when": "{}", "handling": "y"}}
    assert bm.variant_equals(variant, recorded)
    assert not bm.variant_equals(variant, {"r/c": {"facts": ["f1"]}})
    assert not bm.variant_equals(variant, {})
    assert not bm.variant_equals({}, recorded)


# --------------------------------------------------------------------------
# Freezing the runtime variant
# --------------------------------------------------------------------------


def _component(key: str, facts: list[dict[str, Any]], handling: str) -> Any:
    return SimpleNamespace(
        semantic_key=key,
        facts=[SimpleNamespace(fact=f) for f in facts],
        applies_when=None,
        handling=SimpleNamespace(value=handling),
    )


def _index(components: dict[str, Any]) -> Any:
    return SimpleNamespace(
        records={"r": SimpleNamespace(components=list(components.values()))},
        component=lambda record, key: components[key],
    )


@pytest.fixture
def plain_views(monkeypatch: pytest.MonkeyPatch) -> None:
    """The project serializers replaced by identity: facts are plain dicts."""

    def view(comp: Any) -> dict[str, Any]:
        return {
            "facts": sorted(bm.canon(f.fact) for f in comp.facts),
            "applies_when": bm.canon(comp.applies_when),
            "handling": comp.handling.value,
        }

    monkeypatch.setattr(fv, "component_view", view)


@pytest.mark.usefixtures("plain_views")
def test_freeze_records_only_what_the_variant_adds() -> None:
    selected = _index(
        {"a": _component("a", [{"x": 1}], "prose_bound"), "b": _component("b", [], "x")}
    )
    variant = _index(
        {
            "a": _component("a", [{"x": 1}, {"y": 2}], "mixed"),
            "b": _component("b", [], "x"),
        }
    )
    assert fv.differences(selected, variant) == {
        "r/a": {
            "record_key": "r",
            "component_key": "a",
            "added_facts": [bm.canon({"y": 2})],
            "applies_when": "null",
            "handling": "mixed",
        }
    }


@pytest.mark.usefixtures("plain_views")
def test_freeze_refuses_a_variant_that_removes_a_fact() -> None:
    selected = _index({"a": _component("a", [{"x": 1}], "mixed")})
    variant = _index({"a": _component("a", [], "prose_bound")})
    with pytest.raises(SystemExit, match="removes"):
        fv.differences(selected, variant)


@pytest.mark.usefixtures("plain_views")
def test_an_injection_freezes_only_its_facts_and_refuses_a_replacement(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "afterworlds.ingestion.mechanical.representation.fact_payload", lambda f: f
    )
    selected = _index({"a": _component("a", [{"family": "other"}], "x")})
    fact = {"family": "regen", "hp": 10}
    assert fv.injected(selected, {"r": fact}, "a") == {
        "r/a": {
            "record_key": "r",
            "component_key": "a",
            "added_facts": [bm.canon(fact)],
        }
    }
    taken = _index({"a": _component("a", [{"family": "regen"}], "x")})
    with pytest.raises(SystemExit, match="replaces"):
        fv.injected(taken, {"r": fact}, "a")
