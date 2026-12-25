"""Fail-closed approval and digest guard for the C27 recording (#231).

This is ``../recording-c26/guard.py`` with the release names moved on: C27,
schema 39, raw ``native-c27/candidate/c27.json`` (the C27 packet keeps its
candidate inside it), and prior recorded C26 (delta key
``recorded_c26_sha256``). Nothing else changes.

**The approval form** is C26's:

    "I, Codex, approve C27 preview SHA256 PREVIEW, oracle identity IDENTITY
    under schema 39 on COMMIT, using Owner standing delegation, not personal
    Owner approval. Record and select this C27 ..."

It names two digests, the preview and then the oracle identity, in that
order. It also names one commit, the base revision the packet ran on. The
disclaimer has a leading comma (", using ... approval.") and is exempt
verbatim and once. Any other "not" still refuses.

**Binding by digest, not by commit.** The C27 packet is not committed
(the run had no Git writes). It is therefore bound by its on-disk SHA-256,
pinned in the approval copy and stated in the receipt, rather than by
``git show``. The commit the sentence names must be this checkout's ``HEAD``
and the packet report's ``checkout.head``. The reports are read from disk,
held to their digests.

Standard library only. It imports no project code, so it can refuse before
the packet builder, any private input or the store is touched. Every refusal
raises :class:`Refused` (a ``SystemExit``: the process exits non-zero and
nothing after it runs). The checks are explicit, not ``assert``, so
``python -O`` cannot turn a refusal into a pass.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path
from typing import Any

RELEASE, SCHEMA_NUMBER = "C27", "39"
CANDIDATE_PIN = "review-15d-m1/native-c27/candidate/c27.json"
APPROVER = "Codex (under Owner delegation)"
#: The Owner's own words of 2026-12-07 (``../recording-c14``).
OWNER_DELEGATION = "You can approve future recordings of verified SRD data."
DELEGATED = "Under standing Owner delegation "
NOT_OWNER = ", not Owner,"
VERB = re.compile(
    rf"(?:{DELEGATED})?(?:Codex(?:{NOT_OWNER})?|I, Codex,|I) "
    rf"(?:ACCEPTS|accepts|approves|APPROVES|approve|APPROVE) {RELEASE}\b"
)
#: The C24 to C27 forms' disclaimer, exempt from the hedge check verbatim
#: and once. C25's, C26's and C27's have a leading comma; C24's did not.
PERSONALS = (
    ", using Owner standing delegation, not personal Owner approval.",
    " using Owner standing delegation, not personal Owner approval.",
)
RECORD = re.compile(rf"\bfor recording\b|\. Record and select this {RELEASE}\b")
HEX64 = re.compile(r"[0-9a-f]{64}")


def check_sentence(sentence: str, digests: list[str], commit: str) -> None:
    """Codex approves C27 for recording under schema 39, naming exactly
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
    head = opening.group(0).replace(NOT_OWNER, "") if opening else ""
    need(
        not re.search(r"(?i)\b(not|reject\w*|refus\w*|unless|except)\b", head + rest),
        "the sentence is hedged or refuses",
    )
    need(
        re.findall(r"(?<![0-9A-Fa-f])[0-9A-Fa-f]{64}(?![0-9A-Fa-f])", sentence)
        == digests,
        "the sentence must name exactly the approved preview and oracle identity",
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
    "c27_sha256",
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
    - the approval sentence does not accept C27 naming exactly the reviewed
      preview, then the oracle identity, and the approved commit;
    - the receipt's digest or quotations differ;
    - any digest or identity of the copy is not stated in the receipt.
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
        [data["reviewed_preview_sha256"], data["oracle_identity"]],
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


def head(repo: Path) -> str:
    return git(repo, "rev-parse", "HEAD").stdout.decode().strip()


def bind_to_digests(repo: Path, commit: str, files: dict[Path, str]) -> None:
    """The approved commit is this checkout's ``HEAD``, and each packet file
    on disk has exactly its approved digest. The packet is uncommitted, so a
    file a peer has edited since refuses by digest."""
    need(head(repo) == commit, f"HEAD is not the approved commit {commit}")
    for path, digest in files.items():
        rel = path.resolve().relative_to(repo.resolve()).as_posix()
        need(path.is_file(), f"{rel} is missing")
        need(
            sha(path.read_bytes()) == digest, f"{rel} differs from its approved digest"
        )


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
    """Check the approved packet report and delta report against the approval
    and the builder's predecessor constants. *base* is recorded C26's digest,
    oracle identity and projection. Returns the acceptance rows the recording
    re-issues, as counted by the packet's preservation proof."""
    a = approval
    need(packet["builder_sha256"] == a["approved_builder_sha256"], "packet builder")
    need(packet["preview_sha256"] == a["reviewed_preview_sha256"], "packet preview")
    need(packet["oracle_identity"] == a["oracle_identity"], "packet oracle identity")
    need(packet["checkout"]["head"] == a["approved_commit"], "packet checkout head")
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
        "packet base is not recorded C26",
    )
    need(a["prior_oracle_sha256"] == base[0], "prior oracle is not recorded C26")
    need(
        packet["pins"].get(CANDIDATE_PIN) == a["c27_sha256"] == candidate_pin,
        "raw C27 differs",
    )
    dirty = packet["checkout"]["uncommitted_under_src_or_tests"]
    need(
        not [p for p in dirty if p.startswith("src/afterworlds/ingestion/")],
        f"the packet ran with uncommitted ingestion code: {dirty}",
    )
    need(delta["preview_sha256"] == a["reviewed_preview_sha256"], "delta preview")
    need(delta["recorded_c26_sha256"] == base[0], "delta base")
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
