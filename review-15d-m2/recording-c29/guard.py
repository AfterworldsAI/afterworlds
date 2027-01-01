"""Fail-closed approval and digest guard for the C29 recording (#231 M2).

Codex approved C29 for local recording and selection on 2026-12-31 (the
receipt ``codex-approval-2026-12-31.md``). This is
``review-15d-m2/recording-c28/guard.py`` moved on to C29 and schema 41. The
differences:

**The approval form.** Codex's C29 paragraph approves "local recording and
selection of the verified C29" and names five digests, in this order: the
preview, the oracle identity, the raw report, the supplement and the delta
report. It names one commit, ``C29`` and ``schema 41``, and nothing hedges it.
Two verbatim phrases of that paragraph are exempt from the hedge check, each
once: its scope disclaimer (``PERSONALS[3]``) and its statement of fact
``46/46 refused on C29`` (``FACTS``). The precedent disclaimers stay exempt.

**Two commits.** As C28: the packet is committed at ``approved_commit``
(``HEAD``); the native run was on ``native_commit`` (the raw report's
``checkout.head``, ``ec968d34``). The two may differ only inside the packet.

**Three reports, used together.** The builder's asserted report was never
written: the full run wrote its raw report, then its selection assertion
failed, because ``ec968d34``'s ``capability.CERTIFIED_RELEASE`` was still
C27's (``25e1654b-…``) while recorded C28 (``23788f18-…``) was selected. The
native evidence is therefore:

* the raw report ``c29-preview.unasserted.json`` (``85ba0d75…`` as run);
* its SUPPLEMENT ``reports/c29-supplement-<raw12>.json``, written by
  ``verify_c29_report.py`` only after every original assertion held on the
  raw report as run except selection's three certification lines, and the
  original ``assert_selection`` passed unchanged on the pinned M2 snapshot
  whose adapter certifies recorded C28 (:func:`check_supplement`);
* the independent delta report.

The raw report alone refuses (its selection names C27's certified release).

**Selection binding.** The sandbox is three files now, not six, so
``oracle.py`` is not a sandbox pin. The approval names the selected
``oracle.py`` digest the supplement ran on, and the recorder binds this
checkout's ``oracle.py`` to it before anything is recorded.

Standard library only. It imports no project code, so it can refuse before
the packet builder, any private input or the store is touched. Every refusal
raises :class:`Refused` (a ``SystemExit``). The checks are explicit, not
``assert``, so ``python -O`` cannot turn a refusal into a pass.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path
from typing import Any

RELEASE, SCHEMA_NUMBER = "C29", "41"
#: The raw candidate as the native run pinned it: the packet's own copy.
CANDIDATE_PIN = "review-15d-m2/native-c29/candidate/c29.json"
SPAN_LEADS_PIN = "review-15d-m2/native-c29/candidate/span_leads.json"
#: The packet directory: the only path allowed to differ between the native
#: run's commit and the approved commit.
PACKET_DIR = "review-15d-m2/native-c29/"
APPROVER = "Codex (under Owner delegation)"
#: The Owner's own words of 2026-12-07 (``review-15d-m1/recording-c14``).
OWNER_DELEGATION = "You can approve future recordings of verified SRD data."
DELEGATED = "Under standing Owner delegation "
NOT_OWNER = ", not Owner,"
#: Codex's C29 wording of what it approves.
LOCAL = "local recording and selection of the verified "
VERB = re.compile(
    rf"(?:{DELEGATED})?(?:Codex(?:{NOT_OWNER})?|I, Codex,|I) "
    rf"(?:ACCEPTS|accepts|approves|APPROVES|approve|APPROVE) (?:{LOCAL})?{RELEASE}\b"
)
#: The disclaimers exempt from the hedge check, verbatim and once:
#: C24 to C27 used the first two, C28 the third, C29 the fourth.
PERSONALS = (
    ", using Owner standing delegation, not personal Owner approval.",
    " using Owner standing delegation, not personal Owner approval.",
    " This is not personal Owner approval, publication, activation, acceptance"
    " of gameplay or authority to merge.",
    " This approves the data only, not the runtime adapter, publication,"
    " activation, gameplay acceptance or merge. It is not personal Owner"
    " approval.",
)
#: Statements of fact in Codex's C29 paragraph that contain a hedge word,
#: verbatim and once each: the preview is refused, which is the evidence.
FACTS = (" 46/46 refused on C29,",)
RECORD = re.compile(
    rf"\bfor recording\b|\. Record and select this {RELEASE}\b|\b{LOCAL}{RELEASE}\b"
)
HEX64 = re.compile(r"[0-9a-f]{64}")
#: Recorded C27's projection: the certified release at ``ec968d34``, which the
#: raw report's selection ran against (why the supplement exists).
STALE_CERTIFIED_PROJECTION = "25e1654b-2db5-5d8a-b340-f0a060407f29"
#: The builder's ``EXPECT``: 309 printed senses; one exact drop control per
#: family case (C28's ``SIX``/``VARIANTS_KEPT`` have no C29 counterpart).
FACTS_ADDED, DROP_CONTROLS = 309, 13
#: The three ``assert_selection`` lines the raw run failed, as the verifier
#: (``verify_c29_report.py``) names them: all certification lines.
RAW_SELECTION_FAILED_LINES = [
    "certified_release[2] == BASE_PROJECTION",
    "base.equals_certified_release",
    "incompatible_certification not in base.certify",
]
#: Selection flags the raw report and the supplement's re-run must share:
#: none depends on the certified release.
SELECTION_INVARIANT = (
    "selected_is_recorded_c28_byte_for_byte",
    "selected_declares_schema_40_under_the_schema_41_build",
    "selected_oracle_identity",
    "c28_not_superseded",
    "c28_is_the_only_unsuperseded_claimant",
    "preview_not_in_committed_oracles",
    "records_with_changed_components",
    "qualifiers_unchanged_on_every_record",
    "qualifiers_before_after",
    "applicability_unchanged_on_every_component_and_option",
    "readers",
)


def check_sentence(sentence: str, digests: list[str], commit: str) -> None:
    """Codex approves C29 for recording under schema 41, naming exactly
    *digests* (in order) and *commit*, and nothing hedges it."""
    need(VERB.match(sentence), f"the sentence is not Codex accepting {RELEASE}")
    need(
        RECORD.search(sentence) and re.search(rf"\bschema {SCHEMA_NUMBER}\b", sentence),
        f"the sentence does not accept recording under schema {SCHEMA_NUMBER}",
    )
    opening = VERB.match(sentence)
    rest = sentence[opening.end() :] if opening else sentence
    for personal in PERSONALS:
        if personal in rest:
            rest = rest.replace(personal, ".", 1)
            break
    for fact in FACTS:
        rest = rest.replace(fact, "", 1)
    head = opening.group(0).replace(NOT_OWNER, "") if opening else ""
    need(
        not re.search(r"(?i)\b(not|reject\w*|refus\w*|unless|except)\b", head + rest),
        "the sentence is hedged or refuses",
    )
    need(
        re.findall(r"(?<![0-9A-Fa-f])[0-9A-Fa-f]{64}(?![0-9A-Fa-f])", sentence)
        == digests,
        "the sentence must name exactly the approved preview, oracle identity,"
        " raw report, supplement and delta report",
    )
    need(
        re.findall(r"(?<![0-9A-Fa-f])[0-9A-Fa-f]{40}(?![0-9A-Fa-f])", sentence)
        == [commit],
        "the sentence must name exactly the approved commit",
    )


#: Digest fields of the approval copy, each a lower-case SHA-256.
DIGESTS = (
    "receipt_sha256",
    "approved_packet_report_sha256",
    "approved_supplement_report_sha256",
    "approved_delta_report_sha256",
    "approved_builder_sha256",
    "approved_verifier_sha256",
    "approved_delta_check_sha256",
    "approved_sandbox_sha256",
    "schema_patch_sha256",
    "c29_sha256",
    "span_leads_sha256",
    "reviewed_preview_sha256",
    "prior_oracle_sha256",
    "selected_oracle_py_sha256",
    "certified_capability_sha256",
    "selection_snapshot_tree_sha256",
    "oracle_identity",
    "projection_payload_hash",
)
REQUIRED = (
    *DIGESTS,
    "approver",
    "approver_is_owner",
    "approval_sentence",
    "owner_delegation",
    "approved_on",
    "receipt",
    "approved_commit",
    "native_commit",
    "approved_branch",
    "recording_branch",
    "proposals",
    "replaced_proposals",
    "schema",
    "lift",
    "projection",
    "prior_projection",
    "summary",
)


class Refused(SystemExit):
    """The recording refuses; nothing after this runs."""

    def __init__(self, why: str) -> None:
        super().__init__(f"REFUSED: {why}")
        self.why = why


def need(ok: object, why: str) -> None:
    if not ok:
        raise Refused(why)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _inside(path: Path, home: Path) -> bool:
    return path.resolve().parent == home.resolve()


def _strings(x: Any) -> list[str]:
    if isinstance(x, dict):
        return [s for v in x.values() for s in _strings(v)]
    if isinstance(x, list):
        return [s for v in x for s in _strings(v)]
    return [x] if isinstance(x, str) else []


def quotations(text: str) -> list[str]:
    return re.findall(r"^> (.+)$", text, re.M)


def load_approval(path: Path | None, home: Path, repo: Path) -> dict[str, Any]:
    """The approval copy and its receipt, checked against each other.

    Refuses when:

    - either is missing or outside *home*;
    - the approver is not Codex under the Owner's delegation;
    - the approval sentence does not accept C29 naming exactly the reviewed
      preview, the oracle identity, the raw report, the supplement and the
      delta report, in that order, and the approved commit;
    - the receipt's digest or quotations differ;
    - any digest, identity or commit of the copy is not stated in the receipt.
    """
    need(path is not None and path.is_file(), "no Codex approval supplied")
    assert path is not None
    need(_inside(path, home), f"approval {path.name} is not in {home.name}/")
    data: dict[str, Any] = json.loads(path.read_text("utf-8"))
    missing = [k for k in REQUIRED if k not in data]
    need(not missing, f"approval lacks {missing}")
    need(data["approver"] == APPROVER, f"approver is {data['approver']!r}")
    need(data["approver_is_owner"] is False, "the approval must be Codex's")
    need(data["owner_delegation"] == OWNER_DELEGATION, "owner delegation differs")
    for k in DIGESTS:
        need(HEX64.fullmatch(str(data[k])), f"{k} is not a SHA-256")
    for k in ("approved_commit", "native_commit"):
        need(re.fullmatch(r"[0-9a-f]{40}", data[k]), k.replace("_", " "))
    need(re.fullmatch(r"\d{4}-\d{2}-\d{2}", data["approved_on"]), "approved_on")
    check_sentence(
        data["approval_sentence"],
        [
            data[k]
            for k in (
                "reviewed_preview_sha256",
                "oracle_identity",
                "approved_packet_report_sha256",
                "approved_supplement_report_sha256",
                "approved_delta_report_sha256",
            )
        ],
        data["approved_commit"],
    )
    receipt = repo / data["receipt"]
    need(receipt.is_file(), f"receipt {data['receipt']} is missing")
    need(_inside(receipt, home), f"receipt is not in {home.name}/")
    raw = receipt.read_bytes()
    need(sha(raw) == data["receipt_sha256"], "receipt digest differs")
    body = raw.decode("utf-8")
    need(
        quotations(body) == [OWNER_DELEGATION, data["approval_sentence"]],
        "the receipt must quote exactly the delegation, then the sentence",
    )
    stated = [
        s
        for k, v in data.items()
        if k not in ("receipt_sha256", "receipt")
        for s in _strings(v)
        if HEX64.fullmatch(s) or re.fullmatch(r"[0-9a-f]{40}", s)
    ]
    absent = sorted({s for s in stated if s not in body})
    need(not absent, f"receipt does not state {absent}")
    for k in ("approved_branch", "projection", "prior_projection", "lift", "summary"):
        need(data[k] in body, f"receipt does not state {k}")
    return data


def git(
    repo: Path, *args: str, check: bool = True
) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, check=check)


def head(repo: Path) -> str:
    return git(repo, "rev-parse", "HEAD").stdout.decode().strip()


def bind_to_digests(repo: Path, commit: str, files: dict[Path, str]) -> None:
    """The approved commit is this checkout's ``HEAD``, and each packet file
    on disk has exactly its approved digest (an edit since refuses)."""
    need(head(repo) == commit, f"HEAD is not the approved commit {commit}")
    for path, digest in files.items():
        rel = path.resolve().relative_to(repo.resolve()).as_posix()
        need(path.is_file(), f"{rel} is missing")
        need(
            sha(path.read_bytes()) == digest, f"{rel} differs from its approved digest"
        )


def native_run_is_this_source(repo: Path, native: str, approved: str) -> list[str]:
    """The native run's commit is an ancestor of the approved commit, and the
    two differ only inside :data:`PACKET_DIR`. Returns the differing paths."""
    need(
        git(
            repo, "merge-base", "--is-ancestor", native, approved, check=False
        ).returncode
        == 0,
        f"the native run's commit {native} is not an ancestor of {approved}",
    )
    changed = git(repo, "diff", "--name-only", native, approved).stdout.decode().split()
    outside = [p for p in changed if not p.startswith(PACKET_DIR)]
    need(not outside, f"the approved commit changes more than the packet: {outside}")
    return changed


def pinned_bytes(path: Path, digest: str) -> bytes:
    """An approved file that is only read (a report), held to its digest."""
    need(path.is_file(), f"{path.name} is missing")
    data = path.read_bytes()
    need(sha(data) == digest, f"{path.name} differs from its approved digest")
    return data


def builder_sandbox_pins(builder: Path) -> dict[str, str]:
    """The approved builder's ``SANDBOX_PINS``, read from its text (importing
    it would load ``afterworlds`` before the pins are checked)."""
    text = builder.read_text("utf-8")
    block = re.search(r"^SANDBOX_PINS = \{\n(.*?)^\}", text, re.M | re.S)
    need(block, "the builder has no SANDBOX_PINS")
    assert block is not None
    pins = dict(re.findall(r'^    "([^"]+)": "([0-9a-f]{64})",', block.group(1), re.M))
    need(len(pins) == 3, f"the builder pins {len(pins)} sandbox files, not 3")
    return pins


def current_branch(repo: Path) -> str:
    return git(repo, "rev-parse", "--abbrev-ref", "HEAD").stdout.decode().strip()


def _all_true(x: Any) -> bool:
    if isinstance(x, dict):
        return bool(x) and all(_all_true(v) for v in x.values())
    return x is True


def check_selection(
    sel: dict[str, Any], *, base: tuple[str, str, str], projection: str
) -> None:
    """The builder's ``assert_selection``, restated: recorded C28 (*base*:
    digest, identity, projection) is the selected and certified release; the
    preview (*projection*) is neither certified nor selected."""
    for flag in (
        "selected_is_recorded_c28_byte_for_byte",
        "c28_not_superseded",
        "selected_declares_schema_40_under_the_schema_41_build",
        "c28_is_the_only_unsuperseded_claimant",
        "preview_not_in_committed_oracles",
        "qualifiers_unchanged_on_every_record",
        "applicability_unchanged_on_every_component_and_option",
    ):
        need(sel[flag] is True, f"selection {flag}")
    need(sel["selected_oracle_identity"] == base[1], "selected oracle identity")
    need(sel["certified_release"][2] == base[2], "certified release is not C28")
    need(sel["base"]["projection"] == base[2], "selection base projection")
    need(sel["base"]["equals_certified_release"] is True, "base is not certified")
    certify = sel["base"]["certify"]
    need(
        certify and "incompatible_certification" not in certify.values(),
        f"base does not certify: {sorted(set(certify.values()))}",
    )
    need(sel["preview"]["projection"] == projection, "selection preview projection")
    need(sel["preview"]["equals_certified_release"] is False, "preview certified")
    need(
        set(sel["preview"]["certify"]) == set(certify)
        and set(sel["preview"]["certify"].values()) == {"incompatible_certification"},
        "the preview must be refused by every operation the base certifies",
    )
    need(
        sel["readers"]["every_other_fact_on_the_touched_records_identical"] is True,
        "selection readers",
    )
    need(sel["records_with_changed_components"], "no changed records")


def check_supplement(
    approval: dict[str, Any], packet: dict[str, Any], supplement: dict[str, Any]
) -> None:
    """The SUPPLEMENT is the companion verification of exactly this raw
    report, preview, builder and store: every builder assertion but selection
    held on the raw report unchanged, and selection was re-run on the current
    C28 adapter and passed the builder's own ``assert_selection``. It is not
    the builder's report and is never called so."""
    a, s = approval, supplement
    need(str(s.get("label", "")).startswith("SUPPLEMENT"), "supplement label")
    need(
        s["raw_report"]["sha256"] == a["approved_packet_report_sha256"],
        "the supplement is not of the approved raw report",
    )
    need(s["builder_sha256"] == a["approved_builder_sha256"], "supplement builder")
    need(s["verifier_sha256"] == a["approved_verifier_sha256"], "supplement verifier")
    need(s["preview"]["sha256"] == a["reviewed_preview_sha256"], "supplement preview")
    need(
        s["checkout_of_the_raw_report"]
        == a["native_commit"]
        == packet["checkout"]["head"],
        "supplement checkout",
    )
    # A. The raw report as run: integrity (every pin, the store pins, sandbox,
    # committed oracles, selector files, renders, delta) all held, and only
    # the three certification lines of selection failed, against C27's cert.
    integrity = s["integrity"]
    need(
        _all_true({k: v for k, v in integrity.items() if isinstance(v, bool)}),
        "supplement integrity",
    )
    need(
        integrity["delta"]["sha256"] == a["approved_delta_report_sha256"]
        and integrity["delta"]["pinned"] is True
        and integrity["delta"]["names_the_preview_and_base"] is True,
        "supplement delta",
    )
    need(
        sorted(integrity["c29_proposals_match"]) == sorted(a["proposals"])
        and _all_true(integrity["c29_proposals_match"]),
        "supplement C29 proposals",
    )
    need(
        s["raw_selection_failed_lines"] == RAW_SELECTION_FAILED_LINES,
        "the supplement must replace exactly the three certification lines",
    )
    need(
        s["rev_certification"]["certified_release"]
        == packet["selection"]["certified_release"]
        and s["rev_certification"]["c27_oracle_projection"]
        == STALE_CERTIFIED_PROJECTION,
        "supplement REV certification",
    )
    # B. The original ``assert_selection``, unchanged, passed on the snapshot
    # whose adapter certifies recorded C28.
    snap, child = s["snapshot"], s["snapshot_selection"]
    need(
        snap["tree_sha256"]
        == child["snapshot_tree_sha256"]
        == a["selection_snapshot_tree_sha256"],
        "supplement snapshot tree",
    )
    need(
        snap["differs_from_rev_in_overlay_plus_schema41_only"] is True
        and snap["schema41_files_equal_the_sandboxes"] is True,
        "supplement snapshot contents",
    )
    need(child["original_assert_selection_passed"] is True, "assert_selection")
    sel = child["selection"]
    selector = sel["selector_files_sha256"]
    need(
        selector["afterworlds/pipeline/rpg/capability.py"]
        == snap["capability_sha256"]
        == a["certified_capability_sha256"],
        "supplement capability.py",
    )
    need(
        selector["afterworlds/ingestion/mechanical/oracle.py"]
        == a["selected_oracle_py_sha256"]
        == packet["selection"]["selector_files_sha256"][
            "afterworlds/ingestion/mechanical/oracle.py"
        ],
        "supplement oracle.py",
    )
    base = (a["prior_oracle_sha256"], packet["base"]["oracle_identity"])
    check_selection(
        sel, base=(*base, a["prior_projection"]), projection=a["projection"]
    )
    for flag in SELECTION_INVARIANT:
        need(
            sel[flag] == packet["selection"][flag],
            f"supplement selection {flag} differs from the raw report's",
        )
    with_s1 = child["with_s1"]
    need(
        set(with_s1["base"].values()) == {"certified"}
        and set(with_s1["preview"]) == set(with_s1["base"])
        and set(with_s1["preview"].values()) == {"incompatible_certification"},
        "supplement certification with S1",
    )


def check_packet(
    approval: dict[str, Any],
    packet: dict[str, Any],
    supplement: dict[str, Any],
    delta: dict[str, Any],
    *,
    base: tuple[str, str, str],
    schema: tuple[str, str],
    lift: str,
    accepted: dict[str, tuple[str, str, str]],
    candidate_pin: str,
    span_leads_pin: str,
) -> dict[str, int]:
    """Check the raw report, the supplement and the delta report together,
    against the approval and the builder's predecessor constants. *base* is
    recorded C28's digest, oracle identity and projection. Returns the
    acceptance rows the recording re-issues, as counted by the raw report's
    preservation proof."""
    a = approval
    need(str(packet["label"]).startswith("SIMULATION"), "packet label")
    need(packet["builder_sha256"] == a["approved_builder_sha256"], "packet builder")
    need(packet["preview_sha256"] == a["reviewed_preview_sha256"], "packet preview")
    need(packet["oracle_identity"] == a["oracle_identity"], "packet oracle identity")
    need(packet["checkout"]["head"] == a["native_commit"], "packet checkout head")
    need(packet["schema"] == list(schema) == a["schema"], "schema")
    need(packet["lifts"][-1] == lift == a["lift"], "lift")
    need(packet["touched_batches"] == list(accepted), "touched batches / order")
    approved = {
        k: (v["rendered_sha256"], v["proposal_identity"])
        for k, v in a["proposals"].items()
    }
    need(
        {
            k: (v["rendered_proposal_sha256"], v["proposal_identity"])
            for k, v in packet["batches"].items()
        }
        == approved,
        "packet proposals differ from the approved",
    )
    need(list(approved) == list(accepted), "approved proposals' batches / order")
    replaced = {k: v[:2] for k, v in accepted.items()}
    need(
        {
            k: (v["rendered_sha256"], v["proposal_identity"])
            for k, v in a["replaced_proposals"].items()
        }
        == replaced,
        "replaced proposals differ from the builder's",
    )
    need(
        {
            k: (v["rendered_sha256"], v["proposal_identity"], v["declared_schema"])
            for k, v in packet["private_inputs"]["accepted_proposals"].items()
        }
        == accepted,
        "packet's accepted proposals differ from the builder's",
    )
    need(
        not packet["private_inputs"]["untouched_replay_proposals"],
        "the raw report replayed untouched batches",
    )
    native = packet["native"]
    need(native["projection"] == a["projection"], "projection")
    need(native["payload_hash"] == a["projection_payload_hash"], "payload hash")
    need(native["validate_candidate_findings"] == [], "native findings")
    need(native["own_gate_passed"] is True, "native own gate")
    need(native["preview_reconstruction_clean"] is True, "native reconstruction")
    need(
        [packet["base"][k] for k in ("sha256", "oracle_identity", "projection")]
        == list(base),
        "packet base is not recorded C28",
    )
    need(a["prior_oracle_sha256"] == base[0], "prior oracle is not recorded C28")
    need(a["prior_projection"] == base[2], "prior projection is not recorded C28")
    need(
        packet["pins"].get(CANDIDATE_PIN) == a["c29_sha256"] == candidate_pin,
        "raw C29 differs",
    )
    need(
        packet["pins"].get(SPAN_LEADS_PIN) == a["span_leads_sha256"] == span_leads_pin,
        "span leads differ",
    )
    dirty = packet["checkout"]["uncommitted_under_src_or_tests"]
    need(
        not [p for p in dirty if p.startswith("src/afterworlds/ingestion/")],
        f"the packet ran with uncommitted ingestion code: {dirty}",
    )
    need(packet["sandbox"]["only_the_pinned_files_differ"], "packet sandbox proof")
    need(packet["sandbox"]["pinned_files_match"], "packet sandbox pins")
    for flag in (
        "sandbox_unchanged_by_run",
        "committed_oracle_files_unchanged_by_run",
        "selector_files_unchanged_by_run",
        "pins_after",
    ):
        need(packet[flag] is True, f"packet {flag}")
    derivation = packet["batch_derivation"]
    need(
        _all_true({k: v for k, v in derivation.items() if isinstance(v, bool)})
        and not derivation["lead_spans_bound_to_more_or_other_than_their_component"]
        and not derivation["lead_spans_not_accepted_in_their_components_batch"],
        "packet batch derivation",
    )
    replay = packet["replay_control"]
    need(
        _all_true({k: v for k, v in replay.items() if isinstance(v, bool)})
        and set(accepted) <= set(replay["batches_replayed"])
        and replay["lifts"][-1] == lift,
        "packet replay control",
    )
    need(
        sum(v["facts_added"] for v in packet["batches"].values()) == FACTS_ADDED,
        "packet facts added",
    )
    need(len(native["drop_controls"]) == DROP_CONTROLS, "native drop controls")
    # The raw report's own selection ran on a stale certified release: it
    # alone never records (``STALE_CERTIFIED_PROJECTION``).
    need(
        packet["selection"]["certified_release"][2] == STALE_CERTIFIED_PROJECTION
        and packet["selection"]["base"]["equals_certified_release"] is False,
        "the raw report's selection is not the one the supplement replaces",
    )
    check_supplement(a, packet, supplement)
    need(delta["preview_sha256"] == a["reviewed_preview_sha256"], "delta preview")
    need(delta["base_sha256"] == base[0], "delta base")
    need(delta["result"] == "all checks passed", "delta result")
    need(delta["lift_added"] == lift, "delta lift")
    need(
        delta["schema"][-1] == {"version": schema[0], "hash": schema[1]},
        "delta schema",
    )
    need(delta["touched_batches"] == sorted(accepted), "delta touched batches")
    pres = packet["preservation"]
    rows = {
        coll: sum(
            pres[f"acceptance.{coll}.{batch}"]["rows_before_after"][1]
            for batch in accepted
        )
        for coll in ("batches", "records", "review_unit_records")
    }
    need(rows["batches"] == len(accepted), f"batch rows {rows}")
    need(rows["records"] > 0 and rows["review_unit_records"] > 0, f"rows {rows}")
    for coll in ("batches", "records", "review_unit_records", "schema_anchors"):
        need(
            pres[f"acceptance.{coll}.other_batches_identical_in_order"] is True,
            f"preservation of the other batches' {coll}",
        )
    return rows


def write_once(target: Path, data: bytes, mode: str) -> bytes:
    """Record mode creates *target* (never replaces it); verify mode writes
    nothing. Either way the bytes on disk must equal *data*."""
    need(mode in ("record", "verify"), mode)
    if mode == "record":
        with target.open("xb") as f:
            f.write(data)
    on_disk = target.read_bytes()
    need(on_disk == data, f"{target.name} on disk differs from the reconstruction")
    return on_disk


def write_followup(record: Path, verify: Path, mode: str, payload: Any) -> Path:
    """The record run's follow-up is created once; a verify run writes only
    its own file and never the record run's."""
    text = json.dumps(payload, indent=1) + "\n"
    if mode == "record":
        with record.open("x", encoding="utf-8", newline="\n") as f:
            f.write(text)
        return record
    need(mode == "verify", mode)
    verify.parent.mkdir(exist_ok=True)
    verify.write_text(text, encoding="utf-8", newline="\n")
    return verify
