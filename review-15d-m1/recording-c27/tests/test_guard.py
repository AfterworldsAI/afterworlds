"""The C27 recording's guard and recorder tests (derived from
``../recording-c26``'s).

The recording refuses without a genuine approval or on any digest mismatch,
and it never overwrites. As for C26:

- the sentence names two digests, the preview and then the oracle identity;
- the uncommitted packet is bound by on-disk digest, with ``HEAD`` as the
  approved commit.

C27 touches one batch (``monsters``); the synthetic fixtures keep C26's three,
since the guard and recorder are generic in the batch set. Its raw candidate
sits inside the packet (``native-c27/candidate/c27.json``).

Synthetic inputs only: no approval, oracle or store is read or written here.

    python scripts/run_focused_tests.py \
        --check review-15d-m1/recording-c27/guard.py \
        review-15d-m1/recording-c27/tests/test_guard.py
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
sys.dont_write_bytecode = True

import guard as g  # noqa: E402

PREVIEW, IDENTITY, COMMIT = "a" * 64, "f1" * 32, "c" * 40
SENTENCE = (
    f"I approve C27 at {COMMIT} for recording under schema 39 with "
    f"preview SHA-256 {PREVIEW} and oracle identity {IDENTITY}."
)
#: Codex's C27 form, as relayed (``../codex-approval-2026-12-24.md``).
C27_FORM = (
    f"I, Codex, approve C27 preview SHA256 {PREVIEW}, oracle identity {IDENTITY} "
    f"under schema 39 on {COMMIT}, using Owner standing delegation, not personal "
    "Owner approval. Record and select this C27 in our worktree with a scoped "
    "receipt and verified native reproduction following the C26 process. Approval "
    "applies only to this verified preview and its source readings, on 2026-12-24 "
    "Pacific."
)
SCHEMA = ("5d-representation-schema-39", "5" * 64)
LIFT = "5d-lift-schema-38-to-39"
BASE = ("b" * 64, "d" * 64, "bca371d8-c6cb-56de-a846-c5a08bf1e119")
ACCEPTED = {
    "monsters": ("11" * 32, "12" * 32, "5d-representation-schema-33"),
    "character-origins-feats": ("21" * 32, "22" * 32, "5d-representation-schema-36"),
    "classes": ("31" * 32, "32" * 32, "5d-representation-schema-38"),
}
SUMMARY = "types 15 facts on 15 components"
NEW = {b: ("4" + v[0][1:], "6" + v[1][1:]) for b, v in ACCEPTED.items()}


def approval_data(receipt: str) -> dict[str, Any]:
    return {
        "approver": g.APPROVER,
        "approver_is_owner": False,
        "approval_sentence": SENTENCE,
        "owner_delegation": g.OWNER_DELEGATION,
        "approved_on": "2026-12-24",
        "receipt": receipt,
        "receipt_sha256": "0" * 64,
        "approved_commit": COMMIT,
        "approved_branch": "crd-15d/m1-combat-styles",
        "recording_branch": "crd-15d/m1-combat-styles",
        "approved_packet_report_sha256": "e1" * 32,
        "approved_delta_report_sha256": "e2" * 32,
        "approved_builder_sha256": "e3" * 32,
        "approved_delta_check_sha256": "e4" * 32,
        "schema_patch_sha256": "e6" * 32,
        "c27_sha256": "e5" * 32,
        "reviewed_preview_sha256": PREVIEW,
        "prior_oracle_sha256": BASE[0],
        "oracle_identity": IDENTITY,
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
    lines = ["# Codex approval of C27", *(f"> {q}" for q in quotes)]
    lines += [f"- {k}: {json.dumps(v)}" for k, v in sorted(data.items())]
    receipt = home.parent / data["receipt"]
    receipt.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    data["receipt_sha256"] = g.sha(receipt.read_bytes())
    path = home / "codex-approval.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


@pytest.fixture
def home(tmp_path: Path) -> Path:
    h = tmp_path / "recording-c27"
    h.mkdir()
    return h


def valid(home: Path) -> Path:
    return write(home, approval_data("recording-c27/codex-approval-2026-12-24.md"))


def load_sentence(home: Path, sentence: str) -> dict[str, Any]:
    data = approval_data("recording-c27/r.md")
    data["approval_sentence"] = sentence
    return g.load_approval(write(home, data), home, home.parent)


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
    with pytest.raises(g.Refused, match="not in recording-c27"):
        g.load_approval(moved, home, home.parent)


@pytest.mark.parametrize(
    ("field", "value", "why"),
    [
        ("approver", "Owner", "approver"),
        ("approver", "SIMULATION reviewer", "approver"),
        ("approver_is_owner", True, "Codex's"),
        ("owner_delegation", "You can approve anything.", "delegation"),
        ("approved_on", "20/12/2026", "approved_on"),
        ("approved_commit", "c" * 39, "approved commit"),
    ],
)
def test_a_wrong_approver_or_delegation_refuses(
    home: Path, field: str, value: Any, why: str
) -> None:
    data = approval_data("recording-c27/r.md")
    data[field] = value
    with pytest.raises(g.Refused, match=why):
        g.load_approval(write(home, data), home, home.parent)


@pytest.mark.parametrize(
    "sentence",
    [
        SENTENCE,
        C27_FORM,
        f"Codex ACCEPTS C27 preview SHA-256 {PREVIEW}, oracle identity {IDENTITY} "
        f"at {COMMIT} for recording under schema 39.",
        f"Under standing Owner delegation Codex, not Owner, approves C27 at "
        f"{COMMIT} for recording under schema 39 with preview SHA-256 "
        f"{PREVIEW} and oracle identity {IDENTITY}.",
    ],
)
def test_codexs_wording_may_vary_around_the_required_elements(
    home: Path, sentence: str
) -> None:
    assert load_sentence(home, sentence)


@pytest.mark.parametrize(
    ("sentence", "why"),
    [
        (SENTENCE.replace("C27", "C26"), "accepting C27"),
        (SENTENCE.replace("C27", "C270"), "accepting C27"),
        (SENTENCE.replace("I approve", "Claude approves"), "accepting C27"),
        (SENTENCE.replace("schema 39", "schema 38"), "schema 39"),
        (SENTENCE.replace("for recording", "for review"), "schema 39"),
        (SENTENCE + " Not for publication.", "hedged"),
        (SENTENCE.replace("for recording", "unless re-run, for recording"), "hedged"),
        (SENTENCE.replace(PREVIEW, PREVIEW.upper()), "preview and oracle identity"),
        # Both digests are required, in order: preview, then identity.
        (SENTENCE.replace(f" and oracle identity {IDENTITY}", ""), "oracle identity"),
        (
            SENTENCE.replace(PREVIEW, "#")
            .replace(IDENTITY, PREVIEW)
            .replace("#", IDENTITY),
            "oracle identity",
        ),
        (f"{SENTENCE} Also preview SHA-256 {'b' * 64}.", "oracle identity"),
        (SENTENCE.replace(f" at {COMMIT}", ""), "approved commit"),
        (f"{SENTENCE} Also on {'d' * 40}.", "approved commit"),
    ],
)
def test_a_sentence_missing_a_required_element_refuses(
    home: Path, sentence: str, why: str
) -> None:
    with pytest.raises(g.Refused, match=why):
        load_sentence(home, sentence)


@pytest.mark.parametrize(
    ("field", "why"),
    [
        ("reviewed_preview_sha256", "oracle identity"),
        ("oracle_identity", "oracle identity"),
        ("approved_commit", "commit"),
    ],
)
def test_the_sentence_must_name_the_approved_digests_and_commit(
    home: Path, field: str, why: str
) -> None:
    data = approval_data("recording-c27/r.md")
    data[field] = "9" * len(data[field])
    with pytest.raises(g.Refused, match=why):
        g.load_approval(write(home, data), home, home.parent)


def test_a_receipt_edited_after_its_digest_refuses(home: Path) -> None:
    path = valid(home)
    receipt = home / "codex-approval-2026-12-24.md"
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
    data = approval_data("recording-c27/r.md")
    with pytest.raises(g.Refused, match="quote exactly"):
        g.load_approval(write(home, data, quotes), home, home.parent)


def test_a_missing_receipt_or_one_outside_the_folder_refuses(home: Path) -> None:
    path = write(home, approval_data("recording-c27/r.md"))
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
        "schema_patch_sha256",
        "c27_sha256",
        "prior_oracle_sha256",
        "projection_payload_hash",
    ],
)
def test_a_digest_the_receipt_does_not_state_refuses(home: Path, field: str) -> None:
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


def test_a_summary_the_receipt_does_not_state_refuses(home: Path) -> None:
    path = valid(home)
    data = json.loads(path.read_text("utf-8"))
    data["summary"] = "and Divine Smite as well"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(g.Refused, match="does not state summary"):
        g.load_approval(path, home, home.parent)


def test_a_missing_field_refuses(home: Path) -> None:
    data = approval_data("recording-c27/r.md")
    del data["approved_builder_sha256"]
    with pytest.raises(g.Refused, match="lacks"):
        g.load_approval(write(home, data), home, home.parent)


# --------------------------------------------------------------------------
# The uncommitted packet is bound by digest, on HEAD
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
    (r / "base.txt").write_bytes(b"base\n")
    _git(r, "add", "base.txt")
    _git(r, "commit", "-q", "-m", "base")
    f = r / "builder.py"
    f.write_bytes(b"print('packet')\n")  # never committed, as the C27 packet
    return r, _git(r, "rev-parse", "HEAD"), f


def test_uncommitted_files_with_their_digest_on_head_bind(
    repo: tuple[Path, str, Path],
) -> None:
    r, commit, f = repo
    g.bind_to_digests(r, commit, {f: g.sha(f.read_bytes())})


def test_a_file_edited_since_approval_or_missing_refuses(
    repo: tuple[Path, str, Path],
) -> None:
    r, commit, f = repo
    approved = g.sha(f.read_bytes())
    f.write_bytes(b"print('edited')\n")
    with pytest.raises(g.Refused, match="approved digest"):
        g.bind_to_digests(r, commit, {f: approved})
    with pytest.raises(g.Refused, match="missing"):
        g.bind_to_digests(r, commit, {r / "gone.json": "0" * 64})


def test_a_commit_other_than_head_refuses(repo: tuple[Path, str, Path]) -> None:
    r, commit, f = repo
    digest = {f: g.sha(f.read_bytes())}
    with pytest.raises(g.Refused, match="HEAD"):
        g.bind_to_digests(r, "0" * 40, digest)
    _git(r, "add", "base.txt")
    (r / "next.txt").write_bytes(b"n\n")
    _git(r, "add", "next.txt")
    _git(r, "commit", "-q", "-m", "next")
    with pytest.raises(g.Refused, match="HEAD"):
        g.bind_to_digests(r, commit, digest)


def test_a_report_is_read_only_at_its_digest(tmp_path: Path) -> None:
    f = tmp_path / "report.json"
    f.write_bytes(b"{}")
    assert g.pinned_bytes(f, g.sha(b"{}")) == b"{}"
    f.write_bytes(b"rerun")
    with pytest.raises(g.Refused, match="approved digest"):
        g.pinned_bytes(f, g.sha(b"{}"))
    with pytest.raises(g.Refused, match="missing"):
        g.pinned_bytes(tmp_path / "absent.json", "0" * 64)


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
        "lifts": ["5d-lift-schema-37-to-38", LIFT],  # recorded C26's, then 38 -> 39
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
        "pins": {g.CANDIDATE_PIN: a["c27_sha256"]},
        "checkout": {"head": COMMIT, "uncommitted_under_src_or_tests": ["src/x.py"]},
        "preservation": {
            f"acceptance.{coll}.{b}": {"rows_before_after": [n, n]}
            for coll, n in rows.items()
            for b in ACCEPTED
        },
    }
    delta = {
        "preview_sha256": PREVIEW,
        "recorded_c26_sha256": BASE[0],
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
        candidate_pin=a["c27_sha256"],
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
        "packet.checkout.head",
        "packet.schema",
        "packet.lifts",
        "packet.touched_batches",
        "packet.batches.classes.proposal_identity",
        "packet.private_inputs.accepted_proposals.classes.proposal_identity",
        "packet.native.projection",
        "packet.native.payload_hash",
        "packet.base.sha256",
        "packet.base.projection",
        "packet.pins",
        "packet.checkout.uncommitted_under_src_or_tests",
        "packet.preservation.acceptance.batches.classes",
        "delta.preview_sha256",
        "delta.recorded_c26_sha256",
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
    target = tmp_path / "c27.json"
    assert g.write_once(target, b"one", "record") == b"one"
    with pytest.raises(FileExistsError):
        g.write_once(target, b"two", "record")
    assert target.read_bytes() == b"one"


def test_verify_against_different_bytes_refuses_and_writes_nothing(
    tmp_path: Path,
) -> None:
    target = tmp_path / "c27.json"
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
    assert "build_c27_preview" not in sys.modules
    assert state() == before


def test_accepted_paths_must_be_exactly_the_builders_batches() -> None:
    import record_successor as rs

    batches = ["checks-actions-rests", "classes"]
    given = ["classes=/p/c.json", "checks-actions-rests=/p/m=x.json"]
    assert rs.accepted_paths(given, batches) == {
        "classes": Path("/p/c.json"),
        "checks-actions-rests": Path("/p/m=x.json"),
    }
    for bad in (
        None,
        ["classes=/p/c.json"],
        [*given, "classes=/p/again.json"],
        [*given, "animals=/p/a.json"],
        ["classes", "checks-actions-rests=/p/m.json"],
    ):
        with pytest.raises(g.Refused, match="--accepted"):
            rs.accepted_paths(bad, batches)


def test_compare_allows_evidence_only_on_the_touched_batches() -> None:
    import record_successor as rs

    def doc(reviewer: str) -> bytes:
        rows = [
            {"batch_id": b, "unit_id": "u", "reviewer": reviewer if b != "x" else "r0"}
            for b in ("x", "checks-actions-rests", "classes")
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

    touched = frozenset({"checks-actions-rests", "classes"})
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


def test_the_rule_names_the_packet_as_uncommitted_and_bound_by_digest() -> None:
    import record_successor as rs

    a = approval_data("r.md")
    a["receipt"] = "recording-c27/r.md"
    text = rs.rule(a, "2026-12-21T09:00:00Z")
    assert "uncommitted packet review-15d-m1/native-c27" in text
    assert f"run on base {COMMIT}" in text
    assert "on-disk SHA-256" in text
    assert repr(SENTENCE) in text
    assert "not the Owner" in text


# --------------------------------------------------------------------------
# The C27 form and its one disclaimer
# --------------------------------------------------------------------------


def test_codexs_c27_form_loads(home: Path) -> None:
    assert load_sentence(home, C27_FORM)


@pytest.mark.parametrize(
    ("sentence", "why"),
    [
        # The disclaimer is exempt only verbatim, and only once.
        (C27_FORM.replace("not personal Owner", "not Owner"), "hedged"),
        (C27_FORM.replace(g.PERSONALS[0], ", not personal Owner approval."), "hedged"),
        (
            C27_FORM.replace(g.PERSONALS[0], g.PERSONALS[0][:-1] + g.PERSONALS[0]),
            "hedged",
        ),
        (C27_FORM + " Not for publication.", "hedged"),
        (C27_FORM.replace("applies only", "applies, except"), "hedged"),
        # The directive must name this release, and the schema must be 39.
        (C27_FORM.replace("select this C27", "select this C26"), "schema 39"),
        (C27_FORM.replace(". Record and select", ". Review and select"), "schema 39"),
        (C27_FORM.replace("schema 39", "schema 38"), "schema 39"),
        (C27_FORM.replace("I, Codex, approve", "I, Claude, approve"), "accepting C27"),
    ],
)
def test_the_c27_form_refuses_any_other_disclaimer_or_directive(
    home: Path, sentence: str, why: str
) -> None:
    with pytest.raises(g.Refused, match=why):
        load_sentence(home, sentence)


def _builder(tmp_path: Path, n: int) -> Path:
    pins = "".join(f'    "src/f{i}.py": "{i:064x}",\n' for i in range(n))
    path = tmp_path / "build.py"
    path.write_text(f"X = 1\nSANDBOX_PINS = {{\n{pins}}}\n", encoding="utf-8")
    return path


def test_the_builders_sandbox_pins_are_read_from_its_text(tmp_path: Path) -> None:
    assert g.builder_sandbox_pins(_builder(tmp_path, 4)) == {
        f"src/f{i}.py": f"{i:064x}" for i in range(4)
    }
    for n in (3, 5):
        with pytest.raises(g.Refused, match="not 4"):
            g.builder_sandbox_pins(_builder(tmp_path, n))
    (tmp_path / "build.py").write_text("PINS = {}\n", encoding="utf-8")
    with pytest.raises(g.Refused, match="no SANDBOX_PINS"):
        g.builder_sandbox_pins(tmp_path / "build.py")
