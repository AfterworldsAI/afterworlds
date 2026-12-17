"""Fail-closed approval and digest guard for the C24 recording (#231).

``../recording-c23/guard.py`` with the release names moved on: C24,
schema 36, raw ``c24.json``, prior recorded C23 (delta key
``recorded_c23_sha256``). The C24 approval, as relayed, reads "I, Codex,
approve C24 preview COMMIT SHA256 PREVIEW under schema 36 using Owner
standing delegation, not personal Owner approval. Record and select this C24
...". That form is admitted: "I, Codex," opens it, "Record and select this
C24" is its recording instruction, and its one disclaimer (", not personal
Owner approval") is not read as a hedge. Any other "not" still refuses.

Standard library only; imports no project code, so it can refuse before the
packet builder, any private input or the store is touched. Every refusal
raises :class:`Refused` (a ``SystemExit``: the process exits non-zero and
nothing after it runs). Explicit checks, not ``assert``: ``python -O`` must
not turn a refusal into a pass.

Nothing here holds an approval. The approval is an input: the receipt
(Markdown, quoting the Owner's delegation and Codex's approval sentence
exactly) and its machine copy (JSON) that Claude Code writes from Codex's
actual words once Codex approves the final native packet. Every digest the
recording depends on is read from that copy and checked against the bytes
on disk and the bytes at the approved commit.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path
from typing import Any

RELEASE, SCHEMA_NUMBER = "C24", "36"
CANDIDATE_PIN = "review-15d-m1/candidate-c24/c24.json"
APPROVER = "Codex (under Owner delegation)"
#: The Owner's own words of 2026-12-07 (``../recording-c14``).
OWNER_DELEGATION = "You can approve future recordings of verified SRD data."
#: Codex's wording has varied by recording (C15-C23 receipts), so the
#: sentence is held to what it must say, not to one form: Codex accepts or
#: approves C24 for recording under schema 36, naming exactly one preview
#: digest and one commit, the approved ones. It may speak in the first person
#: (C22: "I approve C22 at ..."; C24: "I, Codex, approve C24 ..."), and may
#: open by naming the delegation and disclaiming the Owner (C23: "Under
#: standing Owner delegation Codex, not Owner, approves C23 at ...").
DELEGATED = "Under standing Owner delegation "
NOT_OWNER = ", not Owner,"
VERB = re.compile(
    rf"(?:{DELEGATED})?(?:Codex(?:{NOT_OWNER})?|I, Codex,|I) "
    rf"(?:ACCEPTS|accepts|approves|APPROVES|approve|APPROVE) {RELEASE}\b"
)
#: The C24 form's disclaimer, exempt from the hedge check verbatim and once.
PERSONAL = " using Owner standing delegation, not personal Owner approval."
#: The recording instruction: "for recording", or the C24 form's directive.
RECORD = re.compile(rf"\bfor recording\b|\. Record and select this {RELEASE}\b")
HEX64 = re.compile(r"[0-9a-f]{64}")


def check_sentence(sentence: str, preview: str, commit: str) -> None:
    need(VERB.match(sentence), f"the sentence is not Codex accepting {RELEASE}")
    need(
        RECORD.search(sentence) and re.search(rf"\bschema {SCHEMA_NUMBER}\b", sentence),
        f"the sentence does not accept recording under schema {SCHEMA_NUMBER}",
    )
    # Only the opening disclaimer, and the C24 form's one, are exempt; any
    # other negation refuses.
    opening = VERB.match(sentence)
    rest = sentence[opening.end() :] if opening else sentence
    rest = rest.replace(PERSONAL, ".", 1)
    head = opening.group(0).replace(NOT_OWNER, "") if opening else ""
    need(
        not re.search(r"(?i)\b(not|reject\w*|refus\w*|unless|except)\b", head + rest),
        "the sentence is hedged or refuses",
    )
    need(
        re.findall(r"(?<![0-9A-Fa-f])[0-9A-Fa-f]{64}(?![0-9A-Fa-f])", sentence)
        == [preview],
        "the sentence must name exactly the approved preview digest",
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
    "approved_delta_report_sha256",
    "approved_builder_sha256",
    "approved_delta_check_sha256",
    "schema_patch_sha256",
    "c24_sha256",
    "reviewed_preview_sha256",
    "prior_oracle_sha256",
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
    "approved_branch",
    "recording_branch",
    "proposals",
    "replaced_proposals",
    "schema",
    "lift",
    "projection",
    # What C24 types, in the recording's rule (the receipt states it).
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

    Refuses when either is missing or outside *home*, when the approver is
    not Codex under the Owner's delegation, when the approval sentence does
    not accept C24 naming exactly the reviewed preview and the approved
    commit, when the receipt's digest or quotations differ, or when any
    digest or identity of the copy is not stated in the receipt.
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
    need(re.fullmatch(r"[0-9a-f]{40}", data["approved_commit"]), "approved commit")
    need(re.fullmatch(r"\d{4}-\d{2}-\d{2}", data["approved_on"]), "approved_on")
    check_sentence(
        data["approval_sentence"],
        data["reviewed_preview_sha256"],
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
    for k in ("approved_branch", "projection", "lift", "summary"):
        need(data[k] in body, f"receipt does not state {k}")
    return data


def git(
    repo: Path, *args: str, check: bool = True
) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, check=check)


def is_ancestor(repo: Path, older: str, newer: str = "HEAD") -> bool:
    return (
        git(repo, "merge-base", "--is-ancestor", older, newer, check=False).returncode
        == 0
    )


def bind_to_commit(repo: Path, commit: str, files: dict[Path, str]) -> None:
    """The approved commit is in this branch's history, and each file is
    byte-identical on disk, at that commit, and to its approved digest. A
    file a peer has edited since, or never committed, refuses."""
    kind = git(repo, "cat-file", "-t", commit, check=False)
    need(kind.stdout.strip() == b"commit", f"approved commit {commit} not found")
    need(is_ancestor(repo, commit), f"{commit} is not in this branch's history")
    for path, digest in files.items():
        rel = path.resolve().relative_to(repo.resolve()).as_posix()
        need(path.is_file(), f"{rel} is missing")
        disk = path.read_bytes()
        need(sha(disk) == digest, f"{rel} differs from its approved digest")
        blob = git(repo, "show", f"{commit}:{rel}", check=False)
        need(blob.returncode == 0, f"{rel} is not committed at {commit}")
        need(blob.stdout == disk, f"{rel} on disk differs from {commit}")


def committed_bytes(repo: Path, commit: str, path: Path, digest: str) -> bytes:
    """An approved file that is only read (a report), taken from the approved
    commit itself and held to its approved digest, so a peer's working-tree
    rerun of the packet (which deletes and rewrites its reports) neither
    blocks nor feeds the recording."""
    need(is_ancestor(repo, commit), f"{commit} is not in this branch's history")
    rel = path.resolve().relative_to(repo.resolve()).as_posix()
    blob = git(repo, "show", f"{commit}:{rel}", check=False)
    need(blob.returncode == 0, f"{rel} is not committed at {commit}")
    need(sha(blob.stdout) == digest, f"{rel} at {commit} differs from its digest")
    return blob.stdout


def builder_sandbox_pins(builder: Path) -> dict[str, str]:
    """The approved builder's ``SANDBOX_PINS``, read from its text (importing
    it would load ``afterworlds`` before the pins are checked)."""
    text = builder.read_text("utf-8")
    block = re.search(r"^SANDBOX_PINS = \{\n(.*?)^\}", text, re.M | re.S)
    need(block, "the builder has no SANDBOX_PINS")
    assert block is not None
    pins = dict(re.findall(r'^    "([^"]+)": "([0-9a-f]{64})",', block.group(1), re.M))
    need(len(pins) == 4, f"the builder pins {len(pins)} sandbox files, not 4")
    return pins


def current_branch(repo: Path) -> str:
    return git(repo, "rev-parse", "--abbrev-ref", "HEAD").stdout.decode().strip()


def check_packet(
    approval: dict[str, Any],
    packet: dict[str, Any],
    delta: dict[str, Any],
    *,
    base: tuple[str, str, str],
    schema: tuple[str, str],
    lift: str,
    accepted: dict[str, tuple[str, str, str]],
    candidate_pin: str,
) -> dict[str, int]:
    """The approved packet report and delta report against the approval and
    the builder's predecessor constants (*base*: recorded C23's digest,
    oracle identity, projection). Returns the acceptance rows the recording
    re-issues, as the packet's preservation proof counts them."""
    a = approval
    need(packet["builder_sha256"] == a["approved_builder_sha256"], "packet builder")
    need(packet["preview_sha256"] == a["reviewed_preview_sha256"], "packet preview")
    need(packet["oracle_identity"] == a["oracle_identity"], "packet oracle identity")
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
    need(list(approved) == list(accepted), "approved proposals' batches")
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
    need(packet["native"]["projection"] == a["projection"], "projection")
    need(
        packet["native"]["payload_hash"] == a["projection_payload_hash"],
        "payload hash",
    )
    need(
        [packet["base"][k] for k in ("sha256", "oracle_identity", "projection")]
        == list(base),
        "packet base is not recorded C23",
    )
    need(a["prior_oracle_sha256"] == base[0], "prior oracle is not recorded C23")
    need(
        packet["pins"].get(CANDIDATE_PIN) == a["c24_sha256"] == candidate_pin,
        "raw C24 differs",
    )
    dirty = packet["checkout"]["uncommitted_under_src_or_tests"]
    need(
        not [p for p in dirty if p.startswith("src/afterworlds/ingestion/")],
        f"the packet ran with uncommitted ingestion code: {dirty}",
    )
    need(delta["preview_sha256"] == a["reviewed_preview_sha256"], "delta preview")
    need(delta["recorded_c23_sha256"] == base[0], "delta base")
    need(delta["result"] == "all checks passed", "delta result")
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
