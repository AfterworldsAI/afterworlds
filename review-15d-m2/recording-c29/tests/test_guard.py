"""The C29 recording's guard and recorder tests (derived from
``review-15d-m2/recording-c28``'s), and Codex's actual C29 approval form.

The recording refuses without a genuine approval or on any digest mismatch,
and it never overwrites. New for C29:

- three sandbox pins, not six; ``oracle.py`` is bound through the approval;
- the SUPPLEMENT is ``verify_c29_report.py``'s shape: the raw report's
  integrity, exactly the three certification lines replaced, and the original
  ``assert_selection`` passed on the pinned M2 snapshot;
- the raw report alone refuses (its selection names C27's certified release);
- the real raw report on disk (when present) passes every packet-side check,
  so the key names here are the builder's, not guesses.

Synthetic approvals only: no approval, oracle or store is read or written.
Run in its own pytest invocation (``guard``/``record_successor`` module names
collide with recording-c28's):

    python scripts/run_focused_tests.py \
        --check review-15d-m2/recording-c29/guard.py \
        review-15d-m2/recording-c29/tests/test_guard.py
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
#: The raw, supplement and delta report digests of ``approval_data``.
RAWR, SUPP, DELT = "e1" * 32, "e7" * 32, "e2" * 32
SENTENCE = (
    f"I approve C29 at {COMMIT} for recording under schema 41 with "
    f"preview SHA-256 {PREVIEW}, oracle identity {IDENTITY}, raw {RAWR}, "
    f"supplement {SUPP} and delta {DELT}."
)
#: The C28 precedent's shape moved to C29, to show the precedent disclaimer
#: is still exempt verbatim and once.
PRECEDENT_FORM = (
    f"I, Codex, approve C29 preview SHA256 {PREVIEW}, oracle identity {IDENTITY} "
    f"under schema 41 at {COMMIT} using Owner standing delegation to record "
    f"verified SRD data, raw {RAWR}, supplement {SUPP}, delta {DELT}. "
    "Record and select this C29 locally with scoped receipt. "
    "This is not personal Owner approval, publication, activation, acceptance "
    "of gameplay or authority to merge."
)
#: Codex's actual C29 paragraph (``codex-approval-2026-12-31.md``), word for
#: word, with synthetic digests and commit.
CODEX_FORM = (
    "I, Codex, approve local recording and selection of the verified C29 "
    "printed creature senses only, 309 grants in 257 stat blocks, preview "
    f"SHA256 {PREVIEW}, oracle identity {IDENTITY} under schema 41 at {COMMIT} "
    "on 31 December 2026 Pacific using Owner standing delegation to record "
    f"verified SRD data. Combined evidence only: raw {RAWR} on ec968d34 (C27 "
    f"adapter, raw selection alone fails), supplement {SUPP} on exact M2 C28 "
    f"snapshot, independent delta {DELT}. Codex independently matched the "
    "supplement selection and verified all 46 operations with S1 on C28, "
    "46/46 refused on C29, rechecked selection using the current working "
    "adapter too. This approves the data only, not the runtime adapter, "
    "publication, activation, gameplay acceptance or merge. It is not personal "
    "Owner approval."
)
SCHEMA = ("5d-representation-schema-41", "5" * 64)
LIFT = "5d-lift-schema-40-to-41"
BASE = ("b" * 64, "d" * 64, "23788f18-67cd-53aa-97e4-139bf47a3a4d")
ACCEPTED = {
    "spell-descriptions": ("11" * 32, "12" * 32, "5d-representation-schema-28"),
    "animals": ("21" * 32, "22" * 32, "5d-representation-schema-28"),
    "monsters": ("31" * 32, "32" * 32, "5d-representation-schema-39"),
}
FACTS = {"spell-descriptions": 4, "animals": 65, "monsters": 240}
SUMMARY = "types 309 printed senses on 257 stat blocks"
NEW = {b: ("4" + v[0][1:], "6" + v[1][1:]) for b, v in ACCEPTED.items()}
ORACLE_PY, CAPABILITY, SNAPSHOT = "0a" * 32, "0b" * 32, "0c" * 32
ORACLE_KEY = "afterworlds/ingestion/mechanical/oracle.py"
CAPABILITY_KEY = "afterworlds/pipeline/rpg/capability.py"
PROJECTION = "01234567-89ab-5cde-8f01-23456789abcd"


def approval_data(receipt: str) -> dict[str, Any]:
    return {
        "approver": g.APPROVER,
        "approver_is_owner": False,
        "approval_sentence": SENTENCE,
        "owner_delegation": g.OWNER_DELEGATION,
        "approved_on": "2026-12-31",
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
        "approved_sandbox_sha256": "e9" * 32,
        "schema_patch_sha256": "e6" * 32,
        "c29_sha256": "e5" * 32,
        "span_leads_sha256": "ea" * 32,
        "reviewed_preview_sha256": PREVIEW,
        "prior_oracle_sha256": BASE[0],
        "selected_oracle_py_sha256": ORACLE_PY,
        "certified_capability_sha256": CAPABILITY,
        "selection_snapshot_tree_sha256": SNAPSHOT,
        "oracle_identity": IDENTITY,
        "projection": PROJECTION,
        "prior_projection": BASE[2],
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
    lines = ["# Codex approval of C29", *(f"> {q}" for q in quotes)]
    lines += [f"- {k}: {json.dumps(v)}" for k, v in sorted(data.items())]
    receipt = home.parent / data["receipt"]
    receipt.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    data["receipt_sha256"] = g.sha(receipt.read_bytes())
    path = home / "codex-approval.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


@pytest.fixture
def home(tmp_path: Path) -> Path:
    h = tmp_path / "recording-c29"
    h.mkdir()
    return h


def valid(home: Path) -> Path:
    return write(home, approval_data("recording-c29/codex-approval.md"))


def load_sentence(home: Path, sentence: str) -> dict[str, Any]:
    data = approval_data("recording-c29/r.md")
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
    with pytest.raises(g.Refused, match="not in recording-c29"):
        g.load_approval(moved, home, home.parent)


@pytest.mark.parametrize(
    ("field", "value", "why"),
    [
        ("approver", "Owner", "approver"),
        ("approver_is_owner", True, "Codex's"),
        ("owner_delegation", "You can approve anything.", "delegation"),
        ("approved_on", "31/12/2026", "approved_on"),
        ("approved_commit", "c" * 39, "approved commit"),
        ("native_commit", "e" * 39, "native commit"),
        ("selected_oracle_py_sha256", "x" * 64, "not a SHA-256"),
    ],
)
def test_a_wrong_approver_delegation_commit_or_digest_refuses(
    home: Path, field: str, value: Any, why: str
) -> None:
    data = approval_data("recording-c29/r.md")
    data[field] = value
    with pytest.raises(g.Refused, match=why):
        g.load_approval(write(home, data), home, home.parent)


def test_the_precedent_disclaimer_is_still_exempt(home: Path) -> None:
    assert load_sentence(home, PRECEDENT_FORM)


def test_codexs_c29_paragraph_loads(home: Path) -> None:
    assert load_sentence(home, CODEX_FORM)


def test_the_recorded_c29_approval_loads() -> None:
    """The real approval copy and receipt in this folder agree (no store read)."""
    path = HERE / "codex-approval.json"
    if not path.is_file():
        pytest.skip("no C29 approval copy here")
    a = g.load_approval(path, HERE, HERE.parents[1])
    assert a["approved_commit"].startswith("b2bad9b2")


@pytest.mark.parametrize(
    ("sentence", "why"),
    [
        (SENTENCE.replace("C29", "C28"), "accepting C29"),
        (SENTENCE.replace("C29", "C290"), "accepting C29"),
        (SENTENCE.replace("schema 41", "schema 40"), "schema 41"),
        (SENTENCE.replace("for recording", "for review"), "schema 41"),
        (SENTENCE + " Not for publication.", "hedged"),
        (SENTENCE.replace(f" oracle identity {IDENTITY},", ""), "oracle identity"),
        (SENTENCE.replace(f" supplement {SUPP} and", ""), "supplement"),
        (
            SENTENCE.replace(RAWR, "x").replace(DELT, RAWR).replace("x", DELT),
            "delta report",
        ),
        (f"{SENTENCE} Also preview SHA-256 {'b' * 64}.", "oracle identity"),
        (SENTENCE.replace(f" at {COMMIT}", ""), "approved commit"),
        (f"{SENTENCE} Also on {NATIVE}.", "approved commit"),
        # Codex's C29 exemptions are verbatim and once each.
        (CODEX_FORM.replace("the verified C29", "C29"), "accepting C29"),
        (CODEX_FORM.replace("not the runtime adapter", "not the adapter"), "hedged"),
        (CODEX_FORM + g.PERSONALS[3], "hedged"),
        (CODEX_FORM.replace(" C28,", " C28, 46/46 refused on C29,"), "hedged"),
        (CODEX_FORM.replace("46/46 refused", "46/46 refused or rejected"), "hedged"),
        (CODEX_FORM.replace("data only,", "data only unless reviewed,"), "hedged"),
        (CODEX_FORM.replace("schema 41", "schema 40"), "schema 41"),
        (CODEX_FORM.replace(f"raw {RAWR} ", ""), "raw report"),
        # The precedent disclaimer is exempt only verbatim, and only once.
        (PRECEDENT_FORM.replace("not personal Owner", "not Owner"), "hedged"),
        (PRECEDENT_FORM.replace(" or authority to merge.", "."), "hedged"),
        (PRECEDENT_FORM + g.PERSONALS[2], "hedged"),
        (PRECEDENT_FORM.replace("receipt.", "receipt, except Darkvision."), "hedged"),
        (PRECEDENT_FORM.replace("select this C29", "select this C28"), "schema 41"),
        (
            PRECEDENT_FORM.replace("I, Codex, approve", "I, Claude, approve"),
            "accepting C29",
        ),
    ],
)
def test_a_sentence_missing_a_required_element_refuses(
    home: Path, sentence: str, why: str
) -> None:
    with pytest.raises(g.Refused, match=why):
        load_sentence(home, sentence)


def test_a_receipt_edited_after_its_digest_refuses(home: Path) -> None:
    path = valid(home)
    receipt = home / "codex-approval.md"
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
    data = approval_data("recording-c29/r.md")
    with pytest.raises(g.Refused, match="quote exactly"):
        g.load_approval(write(home, data, quotes), home, home.parent)


@pytest.mark.parametrize(
    "field",
    [
        "approved_packet_report_sha256",
        "approved_supplement_report_sha256",
        "approved_delta_report_sha256",
        "approved_verifier_sha256",
        "approved_sandbox_sha256",
        "c29_sha256",
        "span_leads_sha256",
        "selected_oracle_py_sha256",
        "certified_capability_sha256",
        "selection_snapshot_tree_sha256",
        "native_commit",
        "projection_payload_hash",
    ],
)
def test_a_digest_the_receipt_does_not_state_refuses(home: Path, field: str) -> None:
    path = valid(home)
    data = json.loads(path.read_text("utf-8"))
    data[field] = "7" * len(data[field])
    path.write_text(json.dumps(data), encoding="utf-8")
    # Codex's sentence names the three reports, so the sentence refuses first.
    named = field.endswith("_report_sha256")
    with pytest.raises(
        g.Refused, match="sentence must name" if named else "does not state"
    ):
        g.load_approval(path, home, home.parent)


@pytest.mark.parametrize(
    "field", ["approved_supplement_report_sha256", "prior_projection"]
)
def test_a_missing_field_refuses(home: Path, field: str) -> None:
    data = approval_data("recording-c29/r.md")
    del data[field]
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
    approved = _commit(r, g.PACKET_DIR + "reports/c29-supplement.json")
    assert g.native_run_is_this_source(r, native, approved) == [
        g.PACKET_DIR + "reports/c29-supplement.json"
    ]
    f = r / g.PACKET_DIR / "reports/c29-supplement.json"
    g.bind_to_digests(r, approved, {f: g.sha(f.read_bytes())})
    with pytest.raises(g.Refused, match="HEAD"):
        g.bind_to_digests(r, native, {f: g.sha(f.read_bytes())})
    with pytest.raises(g.Refused, match="approved digest"):
        g.bind_to_digests(r, approved, {f: "0" * 64})


@pytest.mark.parametrize(
    "path",
    [
        "src/afterworlds/ingestion/mechanical/oracle.py",
        # Committing the M2 adapter between the run and the packet is a source
        # change too: it needs a new native run, not a quiet pass.
        "src/afterworlds/pipeline/rpg/capability.py",
        "review-15d-m2/native-c28/x.json",
    ],
)
def test_a_change_outside_the_packet_between_the_commits_refuses(
    repo: tuple[Path, str], path: str
) -> None:
    r, native = repo
    approved = _commit(r, path)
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

OPS = ("begin_turn", "contest", "weapon_attack")


def _selection(*, certified: str, base_ok: bool) -> dict[str, Any]:
    """A selection block: *certified* is the certified release's projection."""
    base_cert = (
        {op: "certified" for op in OPS} | {"contest": "missing_authority"}
        if base_ok
        else dict.fromkeys(OPS, "incompatible_certification")
    )
    return {
        "selected_is_recorded_c28_byte_for_byte": True,
        "c28_not_superseded": True,
        "selected_declares_schema_40_under_the_schema_41_build": True,
        "selected_oracle_identity": BASE[1],
        "c28_is_the_only_unsuperseded_claimant": True,
        "preview_not_in_committed_oracles": True,
        "certified_release": ["pkg", "release", certified],
        "base": {
            "projection": BASE[2],
            "equals_certified_release": certified == BASE[2],
            "certify": base_cert,
        },
        "preview": {
            "projection": PROJECTION,
            "equals_certified_release": False,
            "certify": dict.fromkeys(OPS, "incompatible_certification"),
        },
        "readers": {
            "every_other_fact_on_the_touched_records_identical": True,
            "facts_seen_before_after": [5661, 5970],
        },
        "records_with_changed_components": ["animals.bat", "monsters.goblin"],
        "qualifiers_unchanged_on_every_record": True,
        "qualifiers_before_after": [28, 28],
        "applicability_unchanged_on_every_component_and_option": True,
        "selector_files_sha256": {ORACLE_KEY: ORACLE_PY, CAPABILITY_KEY: "0d" * 32},
    }


def reports(a: dict[str, Any]) -> tuple[dict[str, Any], ...]:
    rows = {"batches": 1, "records": 10, "review_unit_records": 2, "schema_anchors": 1}
    store = {"leaves_sha256": "a1" * 32, "store_sha256": "a2" * 32}
    stale = _selection(certified=g.STALE_CERTIFIED_PROJECTION, base_ok=False)
    packet = {
        "label": "SIMULATION - review-only native preview; not an Owner acceptance",
        "builder_sha256": a["approved_builder_sha256"],
        "preview_sha256": PREVIEW,
        "oracle_identity": a["oracle_identity"],
        "schema": list(SCHEMA),
        "lifts": ["5d-lift-schema-39-to-40", LIFT],
        "touched_batches": list(ACCEPTED),
        "batches": {
            b: {
                "rendered_proposal_sha256": v[0],
                "proposal_identity": v[1],
                "facts_added": FACTS[b],
            }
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
            "untouched_replay_proposals": {},
            **store,
        },
        "native": {
            "projection": a["projection"],
            "payload_hash": a["projection_payload_hash"],
            "validate_candidate_findings": [],
            "own_gate_passed": True,
            "preview_reconstruction_clean": True,
            "drop_controls": {f"c{i}": {} for i in range(g.DROP_CONTROLS)},
        },
        "base": {"sha256": BASE[0], "oracle_identity": BASE[1], "projection": BASE[2]},
        "pins": {
            g.CANDIDATE_PIN: a["c29_sha256"],
            g.SPAN_LEADS_PIN: a["span_leads_sha256"],
        },
        "checkout": {"head": NATIVE, "uncommitted_under_src_or_tests": ["src/x.py"]},
        "sandbox": {"only_the_pinned_files_differ": True, "pinned_files_match": True},
        "sandbox_unchanged_by_run": True,
        "committed_oracle_files_unchanged_by_run": True,
        "selector_files_unchanged_by_run": True,
        "pins_after": True,
        "batch_derivation": {
            "siblings_exist": True,
            "components_binding_several_batches": 62,
            "lead_spans_bound_to_more_or_other_than_their_component": [],
            "lead_spans_not_accepted_in_their_components_batch": [],
        },
        "replay_control": {
            "representation_equals_the_base": True,
            "batches_replayed": [*ACCEPTED, "rules-glossary"],
            "lifts": ["5d-lift-schema-39-to-40", LIFT],
        },
        "selection": stale,
        "preservation": {
            **{
                f"acceptance.{coll}.{b}": {"rows_before_after": [n, n]}
                for coll, n in rows.items()
                for b in ACCEPTED
            },
            **{
                f"acceptance.{coll}.other_batches_identical_in_order": True
                for coll in rows
            },
        },
    }
    fixed = _selection(certified=BASE[2], base_ok=True)
    fixed["selector_files_sha256"][CAPABILITY_KEY] = CAPABILITY
    supplement = {
        "label": "SUPPLEMENT - companion verification",
        "raw_report": {"sha256": a["approved_packet_report_sha256"]},
        "builder_sha256": a["approved_builder_sha256"],
        "verifier_sha256": a["approved_verifier_sha256"],
        "preview": {"sha256": PREVIEW},
        "checkout_of_the_raw_report": NATIVE,
        "integrity": {
            "schema_is_41": True,
            "store_pins_are_the_reports": True,
            "delta": {
                "sha256": a["approved_delta_report_sha256"],
                "pinned": True,
                "names_the_preview_and_base": True,
            },
            "c29_proposals_match": dict.fromkeys(ACCEPTED, True),
        },
        "raw_selection_failed_lines": list(g.RAW_SELECTION_FAILED_LINES),
        "rev_certification": {
            "certified_release": list(stale["certified_release"]),
            "c27_oracle_projection": g.STALE_CERTIFIED_PROJECTION,
        },
        "snapshot": {
            "tree_sha256": SNAPSHOT,
            "differs_from_rev_in_overlay_plus_schema41_only": True,
            "schema41_files_equal_the_sandboxes": True,
            "capability_sha256": CAPABILITY,
        },
        "snapshot_selection": {
            "snapshot_tree_sha256": SNAPSHOT,
            "original_assert_selection_passed": True,
            "selection": fixed,
            "with_s1": {
                "base": dict.fromkeys(OPS, "certified"),
                "preview": dict.fromkeys(OPS, "incompatible_certification"),
            },
        },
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


def check(a: dict[str, Any], *docs: dict[str, Any], **kw: Any) -> Any:
    return g.check_packet(
        a,
        *docs,
        base=kw.get("base", BASE),
        schema=kw.get("schema", SCHEMA),
        lift=kw.get("lift", LIFT),
        accepted=kw.get("accepted", ACCEPTED),
        candidate_pin=a["c29_sha256"],
        span_leads_pin=a["span_leads_sha256"],
    )


def test_three_consistent_reports_give_the_rows_to_reissue() -> None:
    a = approval_data("r.md")
    assert check(a, *reports(a)) == {
        "batches": 3,
        "records": 30,
        "review_unit_records": 6,
    }


def test_the_raw_report_alone_refuses() -> None:
    """Without a supplement, or with one that just repeats the raw selection
    (C27's certified release, base not certified), nothing records."""
    a = approval_data("r.md")
    packet, supplement, delta = reports(a)
    with pytest.raises((g.Refused, KeyError)):
        check(a, packet, {}, delta)
    supplement["snapshot_selection"]["selection"] = copy.deepcopy(packet["selection"])
    supplement["snapshot_selection"]["selection"]["selector_files_sha256"][
        CAPABILITY_KEY
    ] = CAPABILITY
    with pytest.raises(g.Refused, match="certified release is not C28"):
        check(a, packet, supplement, delta)


def _set(d: dict[str, Any], path: str, value: Any) -> None:
    *head, last = path.split(".")
    for k in head:
        d = d[k]
    d[last] = value


SNAP_SEL = "supplement.snapshot_selection.selection"


@pytest.mark.parametrize(
    ("path", "value"),
    [
        ("packet.builder_sha256", "7" * 64),
        ("packet.preview_sha256", "7" * 64),
        ("packet.checkout.head", COMMIT),
        ("packet.lifts", [LIFT, "x"]),
        ("packet.touched_batches", sorted(ACCEPTED)),
        ("packet.batches.animals.proposal_identity", "7" * 64),
        ("packet.batches.animals.facts_added", 64),
        ("packet.native.payload_hash", "7" * 64),
        ("packet.native.validate_candidate_findings", ["a finding"]),
        ("packet.native.own_gate_passed", False),
        ("packet.native.drop_controls", {"c0": {}}),
        ("packet.base.sha256", "7" * 64),
        ("packet.pins", {g.CANDIDATE_PIN: "7" * 64}),
        ("packet.private_inputs.untouched_replay_proposals", {"x": {}}),
        (
            "packet.checkout.uncommitted_under_src_or_tests",
            ["src/afterworlds/ingestion/mechanical/x.py"],
        ),
        ("packet.sandbox.only_the_pinned_files_differ", False),
        ("packet.pins_after", False),
        ("packet.batch_derivation.siblings_exist", False),
        (
            "packet.batch_derivation.lead_spans_not_accepted_in_their_components_batch",
            ["s"],
        ),
        ("packet.replay_control.batches_replayed", ["animals", "monsters"]),
        ("packet.replay_control.lifts", ["5d-lift-schema-39-to-40"]),
        ("packet.selection.certified_release", ["pkg", "release", BASE[2]]),
        ("packet.preservation", {}),
        (
            "packet.preservation.acceptance.records.other_batches_identical_in_order",
            False,
        ),
        ("supplement.label", "SIMULATION"),
        ("supplement.raw_report.sha256", "7" * 64),
        ("supplement.verifier_sha256", "7" * 64),
        ("supplement.builder_sha256", "7" * 64),
        ("supplement.preview.sha256", "7" * 64),
        ("supplement.checkout_of_the_raw_report", COMMIT),
        ("supplement.integrity.store_pins_are_the_reports", False),
        ("supplement.integrity.delta.sha256", "7" * 64),
        ("supplement.integrity.c29_proposals_match.animals", False),
        ("supplement.integrity.c29_proposals_match", {"animals": True}),
        ("supplement.raw_selection_failed_lines", ["base.equals_certified_release"]),
        ("supplement.rev_certification.c27_oracle_projection", BASE[2]),
        ("supplement.snapshot.tree_sha256", "7" * 64),
        ("supplement.snapshot.capability_sha256", "7" * 64),
        ("supplement.snapshot.differs_from_rev_in_overlay_plus_schema41_only", False),
        ("supplement.snapshot_selection.original_assert_selection_passed", False),
        (f"{SNAP_SEL}.selector_files_sha256.{ORACLE_KEY}", "7" * 64),
        (f"{SNAP_SEL}.base.equals_certified_release", False),
        (f"{SNAP_SEL}.base.certify.begin_turn", "incompatible_certification"),
        (f"{SNAP_SEL}.preview.certify.contest", "certified"),
        (f"{SNAP_SEL}.preview.equals_certified_release", True),
        (f"{SNAP_SEL}.records_with_changed_components", ["animals.bat"]),
        (f"{SNAP_SEL}.qualifiers_before_after", [28, 27]),
        (f"{SNAP_SEL}.readers.facts_seen_before_after", [5661, 5969]),
        (f"{SNAP_SEL}.selected_oracle_identity", "7" * 64),
        ("supplement.snapshot_selection.with_s1.base.contest", "missing_authority"),
        ("delta.preview_sha256", "7" * 64),
        ("delta.base_sha256", "7" * 64),
        ("delta.result", "failed"),
        ("delta.lift_added", "5d-lift-schema-39-to-40"),
        ("delta.touched_batches", list(ACCEPTED)),
        ("approval.prior_oracle_sha256", "7" * 64),
        ("approval.prior_projection", "7" * 36),
        ("approval.selected_oracle_py_sha256", "7" * 64),
        ("approval.certified_capability_sha256", "7" * 64),
        ("approval.selection_snapshot_tree_sha256", "7" * 64),
        ("approval.span_leads_sha256", "7" * 64),
        ("approval.replaced_proposals.animals.rendered_sha256", "7" * 64),
    ],
)
def test_any_mismatched_report_value_refuses(path: str, value: Any) -> None:
    a = approval_data("r.md")
    packet, supplement, delta = reports(a)
    docs = {"packet": packet, "supplement": supplement, "delta": delta, "approval": a}
    where, rest = path.split(".", 1)
    if where == "packet" and rest.startswith("preservation.acceptance."):
        packet["preservation"][rest.removeprefix("preservation.")] = value
    elif rest.endswith(f".{ORACLE_KEY}") or rest.endswith(f".{CAPABILITY_KEY}"):
        key = ORACLE_KEY if rest.endswith(ORACLE_KEY) else CAPABILITY_KEY
        _set(
            docs[where],
            rest[: -len(key) - 1],
            {
                **_get(docs[where], rest[: -len(key) - 1]),
                key: value,
            },
        )
    else:
        _set(docs[where], rest, copy.deepcopy(value))
    with pytest.raises((g.Refused, KeyError)):
        check(a, packet, supplement, delta)


def _get(d: dict[str, Any], path: str) -> Any:
    for k in path.split("."):
        d = d[k]
    return d


# --------------------------------------------------------------------------
# The real raw report on disk passes every packet-side check
# --------------------------------------------------------------------------

RAW = HERE.parent / "native-c29/preview/c29-preview.unasserted.json"
RAW_SHA256 = "85ba0d75f50e8b6a7478941d431f62ae8520f5c9b8ce6a18b79943b54a5bd967"  # noqa: E501  # pragma: allowlist secret


@pytest.fixture
def raw() -> dict[str, Any]:
    if not RAW.is_file():
        pytest.skip("the native run's git-ignored raw report is not here")
    data = RAW.read_bytes()
    assert g.sha(data) == RAW_SHA256
    return dict(json.loads(data))


def _from_raw(r: dict[str, Any]) -> tuple[dict[str, Any], ...]:
    """An approval, supplement and delta consistent with the real raw report:
    only the supplement and approval digests are synthetic."""
    a = approval_data("r.md")
    a.update(
        approved_packet_report_sha256=RAW_SHA256,
        approved_builder_sha256=r["builder_sha256"],
        reviewed_preview_sha256=r["preview_sha256"],
        oracle_identity=r["oracle_identity"],
        native_commit=r["checkout"]["head"],
        schema=r["schema"],
        lift=r["lifts"][-1],
        projection=r["native"]["projection"],
        projection_payload_hash=r["native"]["payload_hash"],
        prior_oracle_sha256=r["base"]["sha256"],
        prior_projection=r["base"]["projection"],
        c29_sha256=r["pins"][g.CANDIDATE_PIN],
        span_leads_sha256=r["pins"][g.SPAN_LEADS_PIN],
        selected_oracle_py_sha256=r["selection"]["selector_files_sha256"][ORACLE_KEY],
        proposals={
            b: {
                "rendered_sha256": v["rendered_proposal_sha256"],
                "proposal_identity": v["proposal_identity"],
            }
            for b, v in r["batches"].items()
        },
        replaced_proposals={
            b: {
                "rendered_sha256": v["rendered_sha256"],
                "proposal_identity": v["proposal_identity"],
            }
            for b, v in r["private_inputs"]["accepted_proposals"].items()
        },
    )
    a["proposals"] = {b: a["proposals"][b] for b in r["touched_batches"]}
    a["replaced_proposals"] = {
        b: a["replaced_proposals"][b] for b in r["touched_batches"]
    }
    accepted = {
        b: (v["rendered_sha256"], v["proposal_identity"], v["declared_schema"])
        for b in r["touched_batches"]
        for v in [r["private_inputs"]["accepted_proposals"][b]]
    }
    _, supplement, delta = reports(a)
    fixed = copy.deepcopy(r["selection"])
    fixed["certified_release"][2] = r["base"]["projection"]
    fixed["base"]["equals_certified_release"] = True
    fixed["base"]["certify"] = {
        op: "missing_authority" if op == "contest" else "certified"
        for op in fixed["base"]["certify"]
    }
    fixed["selector_files_sha256"][CAPABILITY_KEY] = CAPABILITY
    supplement["snapshot_selection"]["selection"] = fixed
    supplement["rev_certification"]["certified_release"] = r["selection"][
        "certified_release"
    ]
    supplement["integrity"]["c29_proposals_match"] = dict.fromkeys(accepted, True)
    supplement["checkout_of_the_raw_report"] = r["checkout"]["head"]
    supplement["preview"]["sha256"] = r["preview_sha256"]
    supplement["builder_sha256"] = r["builder_sha256"]
    delta.update(
        preview_sha256=r["preview_sha256"],
        base_sha256=r["base"]["sha256"],
        lift_added=r["lifts"][-1],
        schema=[{"version": r["schema"][0], "hash": r["schema"][1]}],
        touched_batches=sorted(accepted),
    )
    return a, supplement, delta, accepted


def test_the_real_raw_report_passes_the_packet_checks(raw: dict[str, Any]) -> None:
    a, supplement, delta, accepted = _from_raw(raw)
    b = raw["base"]
    rows = check(
        a,
        raw,
        supplement,
        delta,
        base=(b["sha256"], b["oracle_identity"], b["projection"]),
        schema=tuple(raw["schema"]),
        lift=raw["lifts"][-1],
        accepted=accepted,
    )
    assert rows["batches"] == 4
    assert list(accepted) == [
        "spell-descriptions",
        "animals",
        "magic-items",
        "monsters",
    ]
    pres = raw["preservation"]
    # Four touched + 20 others = PRIOR_BATCHES (record_successor's 24).
    assert pres["acceptance.batches.other_batches"] == 20


def test_the_real_raw_report_alone_refuses(raw: dict[str, Any]) -> None:
    a, supplement, delta, accepted = _from_raw(raw)
    supplement["snapshot_selection"]["selection"] = copy.deepcopy(raw["selection"])
    supplement["snapshot_selection"]["selection"]["selector_files_sha256"][
        CAPABILITY_KEY
    ] = CAPABILITY
    b = raw["base"]
    with pytest.raises(g.Refused, match="certified release is not C28"):
        check(
            a,
            raw,
            supplement,
            delta,
            base=(b["sha256"], b["oracle_identity"], b["projection"]),
            schema=tuple(raw["schema"]),
            lift=raw["lifts"][-1],
            accepted=accepted,
        )


# --------------------------------------------------------------------------
# Write-once, the sandbox pins and the recorder's early refusal
# --------------------------------------------------------------------------


def test_record_creates_and_never_replaces(tmp_path: Path) -> None:
    target = tmp_path / "c29.json"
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


def test_the_builders_three_sandbox_pins_are_read_from_its_text(
    tmp_path: Path,
) -> None:
    assert len(g.builder_sandbox_pins(_builder(tmp_path, 3))) == 3
    for n in (2, 6):
        with pytest.raises(g.Refused, match="not 3"):
            g.builder_sandbox_pins(_builder(tmp_path, n))


def test_the_real_builders_sandbox_pins_are_three() -> None:
    builder = HERE.parent / "native-c29/build_c29_preview.py"
    assert sorted(g.builder_sandbox_pins(builder)) == [
        "afterworlds/ingestion/mechanical/projection.py",
        "afterworlds/ingestion/mechanical/representation.py",
        "afterworlds/ingestion/mechanical/schema_lift.py",
    ]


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
    assert "build_c29_preview" not in sys.modules
    assert state() == before


def test_the_rule_names_both_commits_and_all_three_reports() -> None:
    import record_successor as rs

    a = approval_data("r.md")
    a["receipt"] = "recording-c29/r.md"
    text = rs.rule(a, "2026-12-31T09:00:00Z")
    assert f"committed at {COMMIT}" in text
    assert f"native run on {NATIVE}" in text
    for k in (
        "approved_packet_report_sha256",
        "approved_supplement_report_sha256",
        "approved_delta_report_sha256",
    ):
        assert a[k] in text
    assert "C29 successor" in text and "C28" not in text
    assert "SUPPLEMENT" in text and repr(SENTENCE) in text and "not the Owner" in text


def test_compare_allows_evidence_only_on_the_touched_batches() -> None:
    import record_successor as rs

    def doc(reviewer: str) -> bytes:
        rows = [
            {"batch_id": b, "unit_id": "u", "reviewer": reviewer if b != "x" else "r0"}
            for b in ("x", "animals", "monsters")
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

    touched = frozenset({"animals", "monsters"})
    ok = rs.compare(doc("SIM"), doc("Codex"), touched)
    assert ok["acceptance_equal_after_blanking_evidence"]
    assert not ok["evidence_changed_outside_touched"]
    assert rs.compare(doc("SIM"), doc("Codex"), frozenset({"monsters"}))[
        "evidence_changed_outside_touched"
    ]
