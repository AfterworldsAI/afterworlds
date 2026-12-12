"""The C19 recording refuses without a genuine approval or on any digest
mismatch, and never overwrites. Synthetic inputs only: no approval, oracle
or store is read or written here.

    python scripts/run_focused_tests.py \
        review-15d-m1/recording-c19/tests/test_guard.py
"""

from __future__ import annotations

import copy
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "recert"))
sys.dont_write_bytecode = True

import behaviour_matrix as bm  # noqa: E402
import governing_components as gc  # noqa: E402
import guard as g  # noqa: E402

PREVIEW, COMMIT = "a" * 64, "c" * 40
SENTENCE = (
    f"Codex ACCEPTS C19 preview SHA-256 {PREVIEW} at {COMMIT} for recording "
    "under schema 31, under the Owner delegation for verified SRD data."
)
SCHEMA = ("5d-representation-schema-31", "5" * 64)
LIFT = "5d-lift-schema-30-to-31"
BASE = ("b" * 64, "d" * 64, "9fd11116-626e-53dc-bd57-3c55374e5cb1")
ACCEPTED = {
    "checks-actions-rests": ("11" * 32, "12" * 32, "5d-representation-schema-19"),
    "character-origins-feats": ("21" * 32, "22" * 32, "5d-representation-schema-25"),
    "classes": ("31" * 32, "32" * 32, "5d-representation-schema-30"),
}
NEW = {b: ("4" + v[0][1:], "6" + v[1][1:]) for b, v in ACCEPTED.items()}


def approval_data(receipt: str) -> dict[str, Any]:
    return {
        "approver": g.APPROVER,
        "approver_is_owner": False,
        "approval_sentence": SENTENCE,
        "owner_delegation": g.OWNER_DELEGATION,
        "approved_on": "2026-12-12",
        "receipt": receipt,
        "receipt_sha256": "0" * 64,
        "approved_commit": COMMIT,
        "approved_branch": "crd-15d/rage-mechanics",
        "recording_branch": "crd-15d/rage-mechanics",
        "approved_packet_report_sha256": "e1" * 32,
        "approved_delta_report_sha256": "e2" * 32,
        "approved_builder_sha256": "e3" * 32,
        "approved_delta_check_sha256": "e4" * 32,
        "c19_sha256": "e5" * 32,
        "reviewed_preview_sha256": PREVIEW,
        "prior_oracle_sha256": BASE[0],
        "oracle_identity": "f1" * 32,
        "projection": "01234567-89ab-5cde-8f01-23456789abcd",
        "projection_payload_hash": "f2" * 32,
        "schema": list(SCHEMA),
        "lift": LIFT,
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
    lines = ["# Codex approval of C19", *(f"> {q}" for q in quotes)]
    lines += [f"- {k}: {json.dumps(v)}" for k, v in sorted(data.items())]
    receipt = home.parent / data["receipt"]
    receipt.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    data["receipt_sha256"] = g.sha(receipt.read_bytes())
    path = home / "codex-approval.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


@pytest.fixture
def home(tmp_path: Path) -> Path:
    h = tmp_path / "recording-c19"
    h.mkdir()
    return h


def valid(home: Path) -> Path:
    return write(home, approval_data("recording-c19/codex-approval-2026-12-12.md"))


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
    with pytest.raises(g.Refused, match="not in recording-c19"):
        g.load_approval(moved, home, home.parent)


@pytest.mark.parametrize(
    ("field", "value", "why"),
    [
        ("approver", "Owner", "approver"),
        ("approver", "SIMULATION reviewer", "approver"),
        ("approver_is_owner", True, "Codex's"),
        ("owner_delegation", "You can approve anything.", "delegation"),
        ("approved_on", "12/12/2026", "approved_on"),
        ("approved_commit", "c" * 39, "approved commit"),
    ],
)
def test_a_wrong_approver_or_delegation_refuses(
    home: Path, field: str, value: Any, why: str
) -> None:
    data = approval_data("recording-c19/r.md")
    data[field] = value
    with pytest.raises(g.Refused, match=why):
        g.load_approval(write(home, data), home, home.parent)


@pytest.mark.parametrize(
    "sentence",
    [
        SENTENCE.replace("Codex ACCEPTS", "Codex approves"),
        f"Codex approves C19 at {COMMIT} for recording under schema 31, preview "
        f"SHA-256 {PREVIEW}.",
        # The genuine C19 approval's form, in Codex's first person.
        f"I approve C19 at commit {COMMIT} for recording under schema 31 with "
        f"preview SHA-256 {PREVIEW}.",
    ],
)
def test_codexs_wording_may_vary_around_the_required_elements(
    home: Path, sentence: str
) -> None:
    data = approval_data("recording-c19/r.md")
    data["approval_sentence"] = sentence
    assert g.load_approval(write(home, data), home, home.parent)


@pytest.mark.parametrize(
    ("sentence", "why"),
    [
        (SENTENCE.replace("C19", "C18"), "accepting C19"),
        (SENTENCE.replace("Codex ACCEPTS", "Claude ACCEPTS"), "accepting C19"),
        (SENTENCE.replace("Codex ACCEPTS", "Codex reviewed"), "accepting C19"),
        (SENTENCE.replace("schema 31", "schema 30"), "schema 31"),
        (SENTENCE.replace("for recording", "for review"), "schema 31"),
        (SENTENCE + " Not for publication.", "hedged"),
        (SENTENCE.replace("for recording", "unless re-run, for recording"), "hedged"),
        (SENTENCE.replace(PREVIEW, PREVIEW.upper()), "preview digest"),
        (SENTENCE.replace(f" at {COMMIT}", ""), "approved commit"),
        (f"{SENTENCE} Also C19 preview SHA-256 {'b' * 64}.", "preview digest"),
    ],
)
def test_a_sentence_missing_a_required_element_refuses(
    home: Path, sentence: str, why: str
) -> None:
    data = approval_data("recording-c19/r.md")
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
    data = approval_data("recording-c19/r.md")
    data[field] = "9" * len(data[field])
    with pytest.raises(g.Refused, match=why):
        g.load_approval(write(home, data), home, home.parent)


def test_a_receipt_edited_after_its_digest_refuses(home: Path) -> None:
    path = valid(home)
    receipt = home / "codex-approval-2026-12-12.md"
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
    data = approval_data("recording-c19/r.md")
    with pytest.raises(g.Refused, match="quote exactly"):
        g.load_approval(write(home, data, quotes), home, home.parent)


def test_a_missing_receipt_or_one_outside_the_folder_refuses(home: Path) -> None:
    path = write(home, approval_data("recording-c19/r.md"))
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
        "c19_sha256",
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
    data["proposals"]["classes"]["rendered_sha256"] = "7" * 64
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(g.Refused, match="does not state"):
        g.load_approval(path, home, home.parent)


def test_a_missing_field_refuses(home: Path) -> None:
    data = approval_data("recording-c19/r.md")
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
        "lifts": ["5d-lift-schema-29-to-30", LIFT],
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
        "pins": {"review-15d-m1/candidate-c19/c19.json": a["c19_sha256"]},
        "checkout": {"head": COMMIT, "uncommitted_under_src_or_tests": ["src/x.py"]},
        "preservation": {
            f"acceptance.{coll}.{b}": {"rows_before_after": [n, n]}
            for coll, n in rows.items()
            for b in ACCEPTED
        },
    }
    delta = {
        "preview_sha256": PREVIEW,
        "recorded_c18_sha256": BASE[0],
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
        candidate_pin=a["c19_sha256"],
    )


def test_a_consistent_packet_gives_the_rows_to_reissue() -> None:
    a = approval_data("r.md")
    assert check(a, *packet_and_delta(a)) == {
        "batches": 3,
        "records": 30,
        "review_unit_records": 6,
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
        "packet.batches.classes.proposal_identity",
        "packet.private_inputs.accepted_proposals.classes.proposal_identity",
        "packet.native.projection",
        "packet.native.payload_hash",
        "packet.base.sha256",
        "packet.base.projection",
        "packet.pins.review-15d-m1/candidate-c19/c19.json",
        "packet.checkout.uncommitted_under_src_or_tests",
        "packet.preservation.acceptance.batches.classes",
        "delta.preview_sha256",
        "delta.recorded_c18_sha256",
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
    if rest == "pins.review-15d-m1/candidate-c19/c19.json":
        packet["pins"][rest[5:]] = "7" * 64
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
    target = tmp_path / "c19.json"
    assert g.write_once(target, b"one", "record") == b"one"
    with pytest.raises(FileExistsError):
        g.write_once(target, b"two", "record")
    assert target.read_bytes() == b"one"


def test_verify_against_different_bytes_refuses_and_writes_nothing(
    tmp_path: Path,
) -> None:
    target = tmp_path / "c19.json"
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
        for name in ("preview", "inputs", "rests", "origins", "classes"):
            argv += [f"--{name}", str(tmp_path / name)]
        monkeypatch.setattr(sys, "argv", argv)
        with pytest.raises(g.Refused, match="no Codex approval"):
            rs.main()
    assert "build_c19_preview" not in sys.modules
    assert state() == before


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
        "operations_whose_governing_set_moved": ["rage", "rest"],
        "components_changed_from_c18": {"components": ["a/b"]},
        "record_templates": {
            "digest_moved_templates": {"a": {"c18_digest_stored_in": []}}
        },
        "pins_differing_from_evidence": [],
    }
    packet = {
        "native": {"projection": proj},
        "selection": {
            "governing_sets_moved": ["rage", "rest"],
            "records_with_changed_components": ["a"],
        },
        "preservation": {"file.components.changed": ["a/b"]},
    }
    return evidence, packet, {"projection": proj}


def test_recertification_passes_only_when_it_agrees_with_the_packet() -> None:
    evidence, packet, followup = _governing()
    proj = followup["projection"]
    assert gc.problems(evidence, packet, followup, proj) == []
    for edit, why in [
        (lambda e: e.update(pins_differing_from_evidence=["rage"]), "re-pin"),
        (
            lambda e: e.update(operations_whose_governing_set_moved=["rage"]),
            "governing sets",
        ),
        (
            lambda e: e["record_templates"]["digest_moved_templates"]["a"].update(
                c18_digest_stored_in=["tests/x.py"]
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


def test_behaviour_matrix_refuses_any_unexpected_change() -> None:
    followup = {"projection": "p"}
    evidence = {
        "bindings": {"c18": bm.C18_PROJECTION, "c19": "p"},
        "added_equal_the_reviewed_candidate": True,
        "removed": {},
        "candidate_new_family_facts": 14,
        "new_family_facts_in_the_release": {"c18": 0, "c19": 14},
        "readers": bm.READERS,
        "diagnostic_variant_equals_recorded": True,
    }
    assert bm.problems(evidence, followup) == []
    for key, value in [
        ("added_equal_the_reviewed_candidate", False),
        ("removed", {"x/y": ["{}"]}),
        ("new_family_facts_in_the_release", {"c18": 0, "c19": 13}),
        ("readers", {**bm.READERS, "services/x.py": ["RestActivityFact"]}),
        ("diagnostic_variant_equals_recorded", False),
    ]:
        assert bm.problems({**evidence, key: value}, followup), key


def test_fact_diff_is_per_component() -> None:
    before = {"r/a": ["1"], "r/b": ["2"]}
    after = {"r/a": ["1", "3"], "r/b": ["2"], "r/c": ["4"]}
    assert bm.diff(before, after) == {"r/a": ["3"], "r/c": ["4"]}
    assert bm.diff(after, before) == {}


def test_readers_skip_ingestion_and_name_types(tmp_path: Path) -> None:
    (tmp_path / "ingestion/mechanical").mkdir(parents=True)
    (tmp_path / "ingestion/mechanical/rep.py").write_text("RestActivityFact")
    (tmp_path / "pipeline").mkdir()
    (tmp_path / "pipeline/rest.py").write_text("RestActivityFact, RestKind")
    assert bm.readers(tmp_path, ["RestActivityFact", "RestAlternativeFact"]) == {
        "pipeline/rest.py": ["RestActivityFact"]
    }
