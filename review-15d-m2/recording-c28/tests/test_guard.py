"""The C28 recording's guard and recorder tests (derived from
``review-15d-m1/recording-c27``'s).

The recording refuses without a genuine approval or on any digest mismatch,
and it never overwrites. New for C28:

- Codex's C28 paragraph loads, its closing disclaimer exempt verbatim and once;
- the native run's commit is separate from the approved commit, and the two
  may differ only inside the packet;
- the raw report, the SUPPLEMENT and the delta are checked together.

Synthetic inputs only: no approval, oracle or store is read or written here.

    python scripts/run_focused_tests.py \
        --check review-15d-m2/recording-c28/guard.py \
        review-15d-m2/recording-c28/tests/test_guard.py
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
sys.dont_write_bytecode = True

import guard as g  # noqa: E402

PREVIEW, IDENTITY, COMMIT, NATIVE = "a" * 64, "f1" * 32, "c" * 40, "e" * 40
SENTENCE = (
    f"I approve C28 at {COMMIT} for recording under schema 40 with "
    f"preview SHA-256 {PREVIEW} and oracle identity {IDENTITY}."
)
#: Codex's C28 form (``../codex-approval-2026-12-30.md``), digests replaced.
C28_FORM = (
    f"I, Codex, approve C28 preview SHA256 {PREVIEW}, oracle identity {IDENTITY} "
    f"under schema 40 at {COMMIT} on 30 December 2026 Pacific using Owner "
    "standing delegation to record verified SRD data. Record and select this C28 "
    "locally with scoped receipt and native reproduction per C27. Approval "
    "applies to the verified 270 facts and 14 groups of qualifiers only. The "
    "mistaken statement that creature senses were already typed in C27 is "
    "excluded and corrected in C29. This is not personal Owner approval, "
    "publication, activation, acceptance of gameplay or authority to merge."
)
SCHEMA = ("5d-representation-schema-40", "5" * 64)
LIFT = "5d-lift-schema-39-to-40"
BASE = ("b" * 64, "d" * 64, "25e1654b-2db5-5d8a-b340-f0a060407f29")
ACCEPTED = {
    "conditions-pilot": ("11" * 32, "12" * 32, "5d-representation-schema-15"),
    "equipment": ("21" * 32, "22" * 32, "5d-representation-schema-20"),
    "classes": ("31" * 32, "32" * 32, "5d-representation-schema-38"),
}
SUMMARY = "types 270 facts on 180 components"
NEW = {b: ("4" + v[0][1:], "6" + v[1][1:]) for b, v in ACCEPTED.items()}


def approval_data(receipt: str) -> dict[str, Any]:
    return {
        "approver": g.APPROVER,
        "approver_is_owner": False,
        "approval_sentence": SENTENCE,
        "owner_delegation": g.OWNER_DELEGATION,
        "approved_on": "2026-12-30",
        "receipt": receipt,
        "receipt_sha256": "0" * 64,
        "approved_commit": COMMIT,
        "native_commit": NATIVE,
        "approved_branch": "crd-15d/m2-martial-party",
        "recording_branch": "crd-15d/m2-martial-party",
        "approved_packet_report_sha256": "e1" * 32,
        "approved_supplement_report_sha256": "e7" * 32,
        "approved_delta_report_sha256": "e2" * 32,
        "approved_builder_sha256": "e3" * 32,
        "approved_verifier_sha256": "e8" * 32,
        "approved_delta_check_sha256": "e4" * 32,
        "schema_patch_sha256": "e6" * 32,
        "c28_sha256": "e5" * 32,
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
    lines = ["# Codex approval of C28", *(f"> {q}" for q in quotes)]
    lines += [f"- {k}: {json.dumps(v)}" for k, v in sorted(data.items())]
    receipt = home.parent / data["receipt"]
    receipt.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    data["receipt_sha256"] = g.sha(receipt.read_bytes())
    path = home / "codex-approval.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


@pytest.fixture
def home(tmp_path: Path) -> Path:
    h = tmp_path / "recording-c28"
    h.mkdir()
    return h


def valid(home: Path) -> Path:
    return write(home, approval_data("recording-c28/codex-approval-2026-12-30.md"))


def load_sentence(home: Path, sentence: str) -> dict[str, Any]:
    data = approval_data("recording-c28/r.md")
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
    with pytest.raises(g.Refused, match="not in recording-c28"):
        g.load_approval(moved, home, home.parent)


@pytest.mark.parametrize(
    ("field", "value", "why"),
    [
        ("approver", "Owner", "approver"),
        ("approver_is_owner", True, "Codex's"),
        ("owner_delegation", "You can approve anything.", "delegation"),
        ("approved_on", "30/12/2026", "approved_on"),
        ("approved_commit", "c" * 39, "approved commit"),
        ("native_commit", "e" * 39, "native commit"),
    ],
)
def test_a_wrong_approver_delegation_or_commit_refuses(
    home: Path, field: str, value: Any, why: str
) -> None:
    data = approval_data("recording-c28/r.md")
    data[field] = value
    with pytest.raises(g.Refused, match=why):
        g.load_approval(write(home, data), home, home.parent)


def test_codexs_c28_form_loads(home: Path) -> None:
    assert load_sentence(home, C28_FORM)


@pytest.mark.parametrize(
    ("sentence", "why"),
    [
        (SENTENCE.replace("C28", "C27"), "accepting C28"),
        (SENTENCE.replace("C28", "C280"), "accepting C28"),
        (SENTENCE.replace("schema 40", "schema 39"), "schema 40"),
        (SENTENCE.replace("for recording", "for review"), "schema 40"),
        (SENTENCE + " Not for publication.", "hedged"),
        (SENTENCE.replace(f" and oracle identity {IDENTITY}", ""), "oracle identity"),
        (f"{SENTENCE} Also preview SHA-256 {'b' * 64}.", "oracle identity"),
        (SENTENCE.replace(f" at {COMMIT}", ""), "approved commit"),
        (f"{SENTENCE} Also on {NATIVE}.", "approved commit"),
        # The C28 disclaimer is exempt only verbatim, and only once.
        (C28_FORM.replace("not personal Owner", "not Owner"), "hedged"),
        (C28_FORM.replace(" or authority to merge.", "."), "hedged"),
        (C28_FORM + g.PERSONALS[2], "hedged"),
        (C28_FORM.replace("is excluded", "is not excluded"), "hedged"),
        (C28_FORM.replace("only.", "except Divine Sense."), "hedged"),
        (C28_FORM.replace("select this C28", "select this C27"), "schema 40"),
        (C28_FORM.replace("I, Codex, approve", "I, Claude, approve"), "accepting C28"),
    ],
)
def test_a_sentence_missing_a_required_element_refuses(
    home: Path, sentence: str, why: str
) -> None:
    with pytest.raises(g.Refused, match=why):
        load_sentence(home, sentence)


def test_a_receipt_edited_after_its_digest_refuses(home: Path) -> None:
    path = valid(home)
    receipt = home / "codex-approval-2026-12-30.md"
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
    data = approval_data("recording-c28/r.md")
    with pytest.raises(g.Refused, match="quote exactly"):
        g.load_approval(write(home, data, quotes), home, home.parent)


@pytest.mark.parametrize(
    "field",
    [
        "approved_packet_report_sha256",
        "approved_supplement_report_sha256",
        "approved_delta_report_sha256",
        "approved_verifier_sha256",
        "c28_sha256",
        "native_commit",
        "projection_payload_hash",
    ],
)
def test_a_digest_the_receipt_does_not_state_refuses(home: Path, field: str) -> None:
    path = valid(home)
    data = json.loads(path.read_text("utf-8"))
    data[field] = "7" * len(data[field])
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(g.Refused, match="does not state"):
        g.load_approval(path, home, home.parent)


def test_a_missing_field_refuses(home: Path) -> None:
    data = approval_data("recording-c28/r.md")
    del data["approved_supplement_report_sha256"]
    with pytest.raises(g.Refused, match="lacks"):
        g.load_approval(write(home, data), home, home.parent)


# --------------------------------------------------------------------------
# The packet is bound by digest on HEAD; the native run's commit differs
# from HEAD only inside the packet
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
def repo(tmp_path: Path) -> tuple[Path, str]:
    r = tmp_path / "repo"
    r.mkdir()
    _git(r, "init", "-q")
    _git(r, "config", "user.email", "t@example.invalid")
    _git(r, "config", "user.name", "t")
    (r / "src").mkdir()
    (r / "src/x.py").write_bytes(b"x\n")
    _git(r, "add", "src/x.py")
    _git(r, "commit", "-q", "-m", "native run")
    return r, _git(r, "rev-parse", "HEAD")


def _commit(r: Path, rel: str) -> str:
    p = r / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"new\n")
    _git(r, "add", rel)
    _git(r, "commit", "-q", "-m", rel)
    return _git(r, "rev-parse", "HEAD")


def test_a_packet_only_commit_after_the_run_binds(repo: tuple[Path, str]) -> None:
    r, native = repo
    approved = _commit(r, g.PACKET_DIR + "build.py")
    assert g.native_run_is_this_source(r, native, approved) == [
        g.PACKET_DIR + "build.py"
    ]
    f = r / g.PACKET_DIR / "build.py"
    g.bind_to_digests(r, approved, {f: g.sha(f.read_bytes())})
    with pytest.raises(g.Refused, match="HEAD"):
        g.bind_to_digests(r, native, {f: g.sha(f.read_bytes())})
    with pytest.raises(g.Refused, match="approved digest"):
        g.bind_to_digests(r, approved, {f: "0" * 64})


def test_a_source_change_between_the_commits_refuses(repo: tuple[Path, str]) -> None:
    r, native = repo
    approved = _commit(r, "src/afterworlds/ingestion/mechanical/oracle.py")
    with pytest.raises(g.Refused, match="more than the packet"):
        g.native_run_is_this_source(r, native, approved)


def test_a_native_commit_that_is_not_an_ancestor_refuses(
    repo: tuple[Path, str],
) -> None:
    r, native = repo
    approved = _commit(r, g.PACKET_DIR + "build.py")
    with pytest.raises(g.Refused, match="not an ancestor"):
        g.native_run_is_this_source(r, approved, native)


# --------------------------------------------------------------------------
# The three reports, together
# --------------------------------------------------------------------------


def reports(a: dict[str, Any]) -> tuple[dict[str, Any], ...]:
    rows = {"batches": 1, "records": 10, "review_unit_records": 2}
    store = {"leaves_sha256": "a1" * 32, "store_sha256": "a2" * 32}
    packet = {
        "label": "SIMULATION - review-only native preview; not an Owner acceptance",
        "builder_sha256": a["approved_builder_sha256"],
        "preview_sha256": PREVIEW,
        "oracle_identity": a["oracle_identity"],
        "schema": list(SCHEMA),
        "lifts": ["5d-lift-schema-38-to-39", LIFT],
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
            },
            **store,
        },
        "native": {
            "projection": a["projection"],
            "payload_hash": a["projection_payload_hash"],
        },
        "base": {"sha256": BASE[0], "oracle_identity": BASE[1], "projection": BASE[2]},
        "pins": {g.CANDIDATE_PIN: a["c28_sha256"]},
        "checkout": {"head": NATIVE, "uncommitted_under_src_or_tests": ["src/x.py"]},
        "sandbox": {"only_the_pinned_files_differ": True, "pinned_files_match": True},
        "sandbox_unchanged_by_run": True,
        "committed_oracle_files_unchanged_by_run": True,
        "selector_files_unchanged_by_run": True,
        "pins_after": True,
        "preservation": {
            f"acceptance.{coll}.{b}": {"rows_before_after": [n, n]}
            for coll, n in rows.items()
            for b in ACCEPTED
        },
    }
    supplement = {
        "label": "SUPPLEMENT - companion verification",
        "raw_report": {"sha256": a["approved_packet_report_sha256"]},
        "builder_sha256": a["approved_builder_sha256"],
        "verifier_sha256": a["approved_verifier_sha256"],
        "preview": {"sha256": PREVIEW},
        "checkout_of_the_raw_report": NATIVE,
        "private_inputs": dict(store),
        "integrity": {
            "c28_proposals_match": dict.fromkeys(ACCEPTED, True),
            "schema_is_40": True,
            "report_sha256": a["approved_packet_report_sha256"],
            "preview_sha256": PREVIEW,
        },
        "raw_failed_variants": list(g.SIX),
        "six_recomputed": {
            "preview_findings": [],
            **{v: {"whole_family": {"original_needle_held": True}} for v in g.SIX},
        },
        "variants_kept_from_the_raw_report": g.VARIANTS_KEPT,
        "selection_sets": {"old_qualifiers_all_kept": True, "union": ["r"]},
    }
    delta = {
        "preview_sha256": PREVIEW,
        "base_sha256": BASE[0],
        "result": "all checks passed",
        "lift_added": LIFT,
        "schema": [{}, {"version": SCHEMA[0], "hash": SCHEMA[1]}],
        "touched_batches": sorted(ACCEPTED),
    }
    return packet, supplement, delta


def check(a: dict[str, Any], *docs: dict[str, Any]) -> Any:
    return g.check_packet(
        a,
        *docs,
        base=BASE,
        schema=SCHEMA,
        lift=LIFT,
        accepted=ACCEPTED,
        candidate_pin=a["c28_sha256"],
    )


def test_three_consistent_reports_give_the_rows_to_reissue() -> None:
    a = approval_data("r.md")
    assert check(a, *reports(a)) == {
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
    ("path", "value"),
    [
        ("packet.builder_sha256", "7" * 64),
        ("packet.preview_sha256", "7" * 64),
        ("packet.checkout.head", COMMIT),
        ("packet.lifts", [LIFT, "x"]),
        ("packet.touched_batches", sorted(ACCEPTED)),
        ("packet.batches.classes.proposal_identity", "7" * 64),
        ("packet.native.payload_hash", "7" * 64),
        ("packet.base.sha256", "7" * 64),
        ("packet.pins", {g.CANDIDATE_PIN: "7" * 64}),
        (
            "packet.checkout.uncommitted_under_src_or_tests",
            ["src/afterworlds/ingestion/mechanical/x.py"],
        ),
        ("packet.sandbox.only_the_pinned_files_differ", False),
        ("packet.pins_after", False),
        ("packet.preservation", {}),
        ("supplement.label", "SIMULATION"),
        ("supplement.raw_report.sha256", "7" * 64),
        ("supplement.verifier_sha256", "7" * 64),
        ("supplement.checkout_of_the_raw_report", COMMIT),
        ("supplement.private_inputs.store_sha256", "7" * 64),
        ("supplement.integrity.schema_is_40", False),
        ("supplement.integrity.c28_proposals_match.classes", False),
        ("supplement.raw_failed_variants", list(g.SIX[:5])),
        ("supplement.six_recomputed.preview_findings", ["a finding"]),
        ("supplement.six_recomputed.item_check_dropped.whole_family", {}),
        ("supplement.variants_kept_from_the_raw_report", 407),
        ("supplement.selection_sets.old_qualifiers_all_kept", False),
        ("delta.preview_sha256", "7" * 64),
        ("delta.base_sha256", "7" * 64),
        ("delta.result", "failed"),
        ("delta.lift_added", "5d-lift-schema-38-to-39"),
        ("delta.touched_batches", list(ACCEPTED)),
        ("approval.prior_oracle_sha256", "7" * 64),
        ("approval.replaced_proposals.classes.rendered_sha256", "7" * 64),
    ],
)
def test_any_mismatched_report_value_refuses(path: str, value: Any) -> None:
    a = approval_data("r.md")
    packet, supplement, delta = reports(a)
    docs = {"packet": packet, "supplement": supplement, "delta": delta, "approval": a}
    where, rest = path.split(".", 1)
    if rest == "six_recomputed.item_check_dropped.whole_family":
        supplement["six_recomputed"]["item_check_dropped"]["whole_family"] = {
            "original_needle_held": False
        }
    else:
        _set(docs[where], rest, copy.deepcopy(value))
    with pytest.raises((g.Refused, KeyError)):
        check(a, packet, supplement, delta)


# --------------------------------------------------------------------------
# Write-once, the sandbox pins and the recorder's early refusal
# --------------------------------------------------------------------------


def test_record_creates_and_never_replaces(tmp_path: Path) -> None:
    target = tmp_path / "c28.json"
    assert g.write_once(target, b"one", "record") == b"one"
    with pytest.raises(FileExistsError):
        g.write_once(target, b"two", "record")
    with pytest.raises(g.Refused, match="differs"):
        g.write_once(target, b"rebuilt", "verify")
    assert target.read_bytes() == b"one"


def test_verify_never_overwrites_the_record_followup(tmp_path: Path) -> None:
    record = tmp_path / "recorded-followup.json"
    verify = tmp_path / "verify-rerun/recorded-followup.verify.json"
    assert g.write_followup(record, verify, "record", {"mode": "record"}) == record
    with pytest.raises(FileExistsError):
        g.write_followup(record, verify, "record", {"mode": "again"})
    assert g.write_followup(record, verify, "verify", {"mode": "verify"}) == verify
    assert json.loads(record.read_text("utf-8")) == {"mode": "record"}


def _builder(tmp_path: Path, n: int) -> Path:
    pins = "".join(f'    "src/f{i}.py": "{i:064x}",  # noqa\n' for i in range(n))
    path = tmp_path / "build.py"
    path.write_text(f"X = 1\nSANDBOX_PINS = {{\n{pins}}}\n", encoding="utf-8")
    return path


def test_the_builders_six_sandbox_pins_are_read_from_its_text(tmp_path: Path) -> None:
    assert len(g.builder_sandbox_pins(_builder(tmp_path, 6))) == 6
    for n in (4, 7):
        with pytest.raises(g.Refused, match="not 6"):
            g.builder_sandbox_pins(_builder(tmp_path, n))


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
        monkeypatch.setattr(sys, "argv", argv)
        with pytest.raises(g.Refused, match="no Codex approval"):
            rs.main()
    assert "build_c28_preview" not in sys.modules
    assert state() == before


def test_the_rule_names_both_commits_and_all_three_reports() -> None:
    import record_successor as rs

    a = approval_data("r.md")
    a["receipt"] = "recording-c28/r.md"
    text = rs.rule(a, "2026-12-31T09:00:00Z")
    assert f"committed at {COMMIT}" in text
    assert f"native run on {NATIVE}" in text
    for k in (
        "approved_packet_report_sha256",
        "approved_supplement_report_sha256",
        "approved_delta_report_sha256",
    ):
        assert a[k] in text
    assert "SUPPLEMENT" in text and repr(SENTENCE) in text and "not the Owner" in text


def test_compare_allows_evidence_only_on_the_touched_batches() -> None:
    import record_successor as rs

    def doc(reviewer: str) -> bytes:
        rows = [
            {"batch_id": b, "unit_id": "u", "reviewer": reviewer if b != "x" else "r0"}
            for b in ("x", "equipment", "classes")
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

    touched = frozenset({"equipment", "classes"})
    ok = rs.compare(doc("SIM"), doc("Codex"), touched)
    assert ok["acceptance_equal_after_blanking_evidence"]
    assert not ok["evidence_changed_outside_touched"]
    assert rs.compare(doc("SIM"), doc("Codex"), frozenset({"classes"}))[
        "evidence_changed_outside_touched"
    ]
