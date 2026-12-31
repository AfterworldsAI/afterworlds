"""CRD Issue 15d (#231 M2) -- native SIMULATED preview of raw candidate C29
(printed creature senses).

REVIEW MATERIAL ONLY: not an Owner acceptance, recording, publication or
activation. Run from the checkout root with the schema-41 sandbox (``BUILD.md``):

    python review-15d-m2/native-c29/build_c29_preview.py --sandbox SANDBOX_SRC \
        --inputs PRIVATE_DIR --proposal BATCH=PATH [--proposal ...] [--dry]
    python review-15d-m2/native-c29/build_c29_preview.py --sandbox SANDBOX_SRC \
        --offline [--proposal BATCH=PATH ...]

Ported from ``review-15d-m2/native-c28/build_c28_preview.py`` (``1dfa893e…``,
unchanged there). What changed:

* schema 41 on base 40 (recorded C28), lift ``5d-lift-schema-40-to-41``;
* the four touched batches (monsters, animals, spell-descriptions,
  magic-items), each held to its pinned render and to the base's anchor;
* a component's batch is its **lead span's** accepting batch: every animal
  header binds spans in both ``animals`` and ``monsters`` (C28 required one
  bound batch per component). Each lead span must be bound to its component
  alone, so no claim lands on a shared stat-block format span;
* no qualifiers, handling moves, structured components or kept reasons: the
  candidate must state none (``bind_candidate``); C28's code for them stays,
  inert, so a diff against C28 shows only C29's changes. Source corrections
  are gone (C29 has no ``source_corrections.json``);
* the drop controls assert native validation's exact findings (one grant of
  two, one single grant, a whole family), not C28's ``{family}_dropped``
  needle, which a second fact of the family silently satisfies;
* selection asserts the exact set of changed records and that no qualifier
  or applicability moved on any record, not only ``component_schema_id``.

The base is recorded C28 (``RECORDED_BASE``). The simulated-base mode used to
prepare this builder before C28 was recorded is retired: its candidate
(``frozen-1``) no longer matches the pins.

``--offline`` is a store-free DIAGNOSTIC: no ``--inputs``, no span search. It
runs the pins, the sandbox proof (reported, not asserted), the candidate's
round trip, the batch derivation, the identities of the supplied renders,
schema refusals, the offline-judgeable malformed variants and the untouched
replay. With all four renders it also builds a scratch preview from the pinned
lead spans (not searched), proves preservation on it and writes it under
``.claude-pr/m2-builder29/offline/``. Its output is not evidence of the native
build.

``--dry`` stops after the pins, the sandbox proof, the sweep, the round trip,
the span search and the anchors. The full run (recorded base only) writes
deterministic, write-once outputs: the preview oracle and proposals go to the
git-ignored ``preview/``; the asserted report goes to ``reports/``.
"""

from __future__ import annotations

import argparse
import collections
import copy
import dataclasses
import functools
import hashlib
import json
import operator
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any
from uuid import UUID

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
#: The C5 ... C27 native scripts, used in place and unchanged (pinned).
SCRIPTS = REPO / ".claude/review-notes/issue-15b-c9-native/scripts"
sys.dont_write_bytecode = True


def _sandbox_arg() -> Path:
    """``--sandbox``, read before any project import: the package must load
    from the sandbox, and ``common`` puts the shared ``src`` first on the path."""
    argv = sys.argv[1:]
    for i, a in enumerate(argv):
        if a == "--sandbox" and i + 1 < len(argv):
            return Path(argv[i + 1]).resolve()
        if a.startswith("--sandbox="):
            return Path(a.split("=", 1)[1]).resolve()
    raise SystemExit("--sandbox SANDBOX_SRC is required")


SANDBOX = _sandbox_arg()


def _candidate_dir_arg() -> Path:
    """``--candidate-dir``: a copy of ``candidate/`` (c29.json, span_leads.json,
    reviewed.json), e.g. the senses lane's ``frozen-1``. Its files are held to
    the same pinned digests, so it only relocates the inputs."""
    argv = sys.argv[1:]
    for i, a in enumerate(argv):
        if a == "--candidate-dir" and i + 1 < len(argv):
            return Path(argv[i + 1]).resolve()
    return HERE / "candidate"


# ---------------------------------------------------------------------------
# PIN BLOCK. Refresh by hand, deliberately, when the candidate, its span leads,
# a render, the base or schema41.patch changes. Never copy a value from a
# failing run's output without first reading why the run failed. Everything
# else is read from the pinned files.
# ---------------------------------------------------------------------------
#: The revision the sandbox is a copy of: the C28 check-in (recorded and
#: selected C28 under schema 40).
REV = "ec968d34fd33b95de1664fe73dbec57a35af7216"
#: The three files the sandbox changes: SHA-256 of export(REV) +
#: schema41.patch (``9470c90e…``), as built by ``sandbox.py build``.
SANDBOX_PINS = {
    "afterworlds/ingestion/mechanical/projection.py": "e3b4853d1dca4cc65de613d2b73abc544fd48f0927c12201d50f85cb00ade847",  # noqa: E501  # pragma: allowlist secret
    "afterworlds/ingestion/mechanical/representation.py": "4910082d40d84b4e53a49c87e41bdd866039f7c4cf0ea53d558e6237d98086db",  # noqa: E501  # pragma: allowlist secret
    "afterworlds/ingestion/mechanical/schema_lift.py": "66ea84250f4b86790717fffdc2f4ca6287f31d8bce39c82ad43e9bc2d230aa79",  # noqa: E501  # pragma: allowlist secret
}
SCHEMA = (
    "5d-representation-schema-41",
    "6dd5c8e09ee746ad28869393c2671a42b2c93db4108d6c8a60d579a94448f7b7",  # pragma: allowlist secret  # noqa: E501
)
#: ``c29.json`` and ``span_leads.json`` re-derived on recorded C28 (senses lane
#: ``real-1``; the packet's ``candidate/`` once the lane moves it there).
CANDIDATE_SHA256 = "434f172d25fb272d07a6a0f52fb34cf7b12af1e29a90fc076fbef9541a16b2cf"  # noqa: E501  # pragma: allowlist secret
SPAN_LEADS_SHA256 = "bf6e820ec9b7982540fb349d55c8a08bda4b47ad6b3196baf1608a420b5780f3"  # noqa: E501  # pragma: allowlist secret
#: The rendered SHA-256 of every batch's accepted proposal this builder can
#: read, each identity-checked against the base's anchor. A batch the
#: candidate touches must be here; ``None`` or absent: refused, never read
#: unpinned. A digest the candidate states must equal this.
RENDER_PINS: dict[str, str | None] = {
    # review-15d-m1/native-c27/preview/monsters-C27-PROPOSAL.json
    "monsters": "d26257da94534fbe1a628dde78dcc8c115e2829d84b0b466819cf11568f5a0fb",  # noqa: E501  # pragma: allowlist secret
    # review-15d-m1/native-c24/preview/magic-items-C24-PROPOSAL.json
    "magic-items": "2fb0d9cc42b8f70ddcc97a64df83c991e05cf8ebf018c4079043419968832580",  # noqa: E501  # pragma: allowlist secret
    # C16 native output (review-15d-m1/native-c16/reports/c16-preview.json;
    # recording-c16/codex-approval.json), kept local (BUILD.md, "Renders").
    "animals": "c717d2ef6b1839a723330bc63aa639a53ed2ebac1a08a6bb2dcd7a83fb97dae6",  # noqa: E501  # pragma: allowlist secret
    "spell-descriptions": "3f1876b71e57751e3584a2edcd4ccd92c18ab309635b532f4384f9b09bac1a0d",  # noqa: E501  # pragma: allowlist secret
}
#: What the pinned candidate holds. ``needing_41``: Blindsight 82 + Truesight
#: 17 + the 7 unimpeded Darkvision grants; every other grant is legal under 40.
EXPECT = {
    "facts": 309,
    "components": 257,
    "qualifiers": 0,
    "qualified_components": 0,
    "moves": 0,
    "batches": 4,
}
NEEDING_41 = 106
RULINGS: set[str] = set()
#: Recorded C28 (``review-15d-m2/recording-c28/recorded-followup.json``): the
#: committed oracle's file name and SHA-256, its ``oracle_identity`` and its
#: projection UUID, as committed and selected in ``REV``.
RECORDED_BASE = {
    "file": "srd-5-2-1-corpus-8781d4e0-a3b-c28.json",
    "sha256": "344bb8a83546b4188e4e5997194f46b738f96b30251927c3125a8213ae15aca6",  # noqa: E501  # pragma: allowlist secret
    "oracle_identity": "2b0287d389f3ca24d15be53ac7437c41678ba94fcbd6bab3e173ae8f3a001688",  # noqa: E501  # pragma: allowlist secret
    "projection": "23788f18-67cd-53aa-97e4-139bf47a3a4d",
}
# ---------------------------------------------------------------------------

_HEAD_TREE: dict[str, str] = {}


def _sandbox_tree() -> dict[str, str]:
    """SHA-256 of each file of the sandbox's importable package."""
    return {
        p.relative_to(SANDBOX).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted((SANDBOX / "afterworlds").rglob("*"))
        if p.is_file() and "__pycache__" not in p.parts
    }


def _head_tree() -> dict[str, str]:
    """SHA-256 of each committed ``src/afterworlds`` blob at ``REV``, read only.
    A commit, not the working tree: a shared tree may carry other sessions'
    work."""
    if _HEAD_TREE:
        return _HEAD_TREE
    names = subprocess.run(
        ["git", "ls-tree", "-r", "--name-only", REV, "src/afterworlds"],
        cwd=REPO,
        capture_output=True,
        check=True,
        text=True,
    ).stdout.split()
    request = "".join(f"{REV}:{n}\n" for n in names).encode()
    out = subprocess.run(
        ["git", "cat-file", "--batch"],
        cwd=REPO,
        input=request,
        capture_output=True,
        check=True,
    ).stdout
    at = 0
    for n in names:
        eol = out.index(b"\n", at)
        size = int(out[at:eol].split()[2])
        body = out[eol + 1 : eol + 1 + size]
        _HEAD_TREE[n[len("src/") :]] = hashlib.sha256(body).hexdigest()
        at = eol + 1 + size + 1
    return _HEAD_TREE


def sandbox_proof() -> dict[str, Any]:
    """The sandbox package is ``REV``'s committed ``src/afterworlds`` but for
    the four pinned files."""
    head, sandbox = _head_tree(), _sandbox_tree()
    differing = sorted(
        k for k in head.keys() | sandbox.keys() if head.get(k) != sandbox.get(k)
    )
    return {
        "files": len(sandbox),
        "differing_from_head_src": differing,
        "only_the_pinned_files_differ": differing == sorted(SANDBOX_PINS),
        "pinned_files_match": all(sandbox.get(k) == d for k, d in SANDBOX_PINS.items()),
    }


sys.path.insert(0, str(SANDBOX))
import afterworlds  # noqa: E402

# Bound now, so every ``afterworlds.*`` import below resolves through the
# sandbox package whatever ``common`` does to ``sys.path``.
assert Path(afterworlds.__file__).resolve().is_relative_to(SANDBOX)
sys.path.insert(0, str(SCRIPTS))

import common as c  # noqa: E402
from excise import excise  # noqa: E402

from afterworlds.ingestion.mechanical.acceptance import accept_proposal  # noqa: E402
from afterworlds.ingestion.mechanical.authoring import render  # noqa: E402
from afterworlds.ingestion.mechanical.bound_corpus import (  # noqa: E402
    load_bound_corpus,
)
from afterworlds.ingestion.mechanical.gate import run_publication_gate  # noqa: E402
from afterworlds.ingestion.mechanical.models import (  # noqa: E402
    ComponentHandling,
    ExpectedRule,
)
from afterworlds.ingestion.mechanical.oracle import (  # noqa: E402
    COMMITTED_ORACLE_DIR,
    SUPERSEDED_ORACLE_SHA256,
    AcceptedInputs,
    _representation,
    candidate_from_accepted_inputs,
    committed_inputs_for,
    load_accepted_inputs,
    oracle_identity,
    oracle_payload,
    serialize_accepted_inputs,
)
from afterworlds.ingestion.mechanical.persistence import (  # noqa: E402
    persist_draft,
    reconstruct_candidate,
    record_persisted_state_digest,
    verify_reconstruction,
)
from afterworlds.ingestion.mechanical.projection import (  # noqa: E402
    applicability_payload,
    identify_projection,
    projection_payload,
    validate_candidate,
)
from afterworlds.ingestion.mechanical.proposal import (  # noqa: E402
    MechanicalProposal,
    load_proposal,
    proposal_identity,
)
from afterworlds.ingestion.mechanical.representation import (  # noqa: E402
    REPRESENTATION_SCHEMA_VERSION,
    ComponentReference,
    FactQualifier,
    MalformedFactPayloadError,
    ProvenanceClaim,
    ProvenanceRole,
    ProvenanceTargetKind,
    _build_applicability,
    fact_from_payload,
    fact_invariant_violations,
    fact_key,
    fact_payload,
    fact_qualifier_target_key,
    fact_target_key,
    post_schema_3_violations,
    representation_schema_hash,
)
from afterworlds.ingestion.mechanical.schema_lift import (  # noqa: E402
    SCHEMA_40_HASH,
    SCHEMA_40_VERSION,
    SCHEMA_41_HASH,
    SCHEMA_41_VERSION,
    lift_accepted_inputs,
    lift_for,
    lift_path,
    schema_binding_violations,
    verify_lift,
)
from afterworlds.ingestion.mechanical.validation import (  # noqa: E402
    _validate_components,
    _validate_feature_effects,
)
from afterworlds.persistence.database import (  # noqa: E402
    create_engine,
    create_session_factory,
)
from afterworlds.persistence.orm.base import Base  # noqa: E402

assert Path(afterworlds.__file__).resolve().is_relative_to(SANDBOX)
# The console may not be UTF-8; nothing printed here is evidence.
sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]

#: Schema 40 (C28's) is the frozen, registered lift source.
BASE_SCHEMA = (
    "5d-representation-schema-40",
    "c983d73c93968b987cd21553eb4e258d147e1f56745619f23f9fee658667fdbd",  # pragma: allowlist secret  # noqa: E501
)
assert (REPRESENTATION_SCHEMA_VERSION, representation_schema_hash()) == SCHEMA
assert (SCHEMA_41_VERSION, SCHEMA_41_HASH) == SCHEMA
assert (SCHEMA_40_VERSION, SCHEMA_40_HASH) == BASE_SCHEMA
LIFT_ID = "5d-lift-schema-40-to-41"
PRIOR_LIFT_ID = "5d-lift-schema-39-to-40"

BASE = RECORDED_BASE
SUCCESSOR = COMMITTED_ORACLE_DIR / RECORDED_BASE["file"]
#: The same file in the shared tree, which the sandbox copy must equal.
SHARED_SUCCESSOR = (
    REPO / "src/afterworlds/ingestion/mechanical/oracles" / SUCCESSOR.name
)
BASE_SHA256 = BASE["sha256"]
BASE_ORACLE_IDENTITY = BASE["oracle_identity"]
BASE_PROJECTION = BASE["projection"]
CAND = _candidate_dir_arg()
C29 = CAND / "c29.json"
LEADS = CAND / "span_leads.json"
REVIEWED = CAND / "reviewed.json"
#: Every fact of the C27 and C28 candidates must stay byte-identical (both
#: tracked; the C28 one is the candidate C28 recorded).
PRIOR_CANDIDATES = {
    HERE.parents[1]
    / "review-15d-m1/native-c27/candidate/c27.json": "f5f9b52fd1239b14dced86fb5742165c93b87cf9a4df35f889b880568a9b9d25",  # noqa: E501  # pragma: allowlist secret
    HERE.parents[1]
    / "review-15d-m2/native-c28/candidate/c28.json": "8f67d58055e9d4119354b9978670e032549647ca0159316f2eb0b1fff91872f7",  # noqa: E501  # pragma: allowlist secret
}
SCRIPT_PINS = {
    "common.py": "20761dc0f9e13007cbb7270dae6fad7ba6d122899aa2e30ea03e0153369d9b07",  # noqa: E501  # pragma: allowlist secret
    "excise.py": "80a177b3787ba563156bf7994759729c91af8fe699a429ce9ec2fbe29f0162a3",  # noqa: E501  # pragma: allowlist secret
}
PINS: dict[Path, str] = {
    SUCCESSOR: BASE_SHA256,
    SHARED_SUCCESSOR: BASE_SHA256,
    **PRIOR_CANDIDATES,
    C29: CANDIDATE_SHA256,
    LEADS: SPAN_LEADS_SHA256,
    **{SCRIPTS / n: d for n, d in SCRIPT_PINS.items()},
}
CANDIDATE: dict[str, Any] = {}

#: Each touched batch's accepted proposal, in the base's anchor order:
#: rendered SHA-256, proposal identity, declared schema (``bind_candidate``).
ACCEPTED: dict[str, tuple[str | None, str, str]] = {}
#: The same for each pinned batch the candidate does not touch: read only for
#: the untouched replay, identity from the base's anchor (``anchored``).
CONTROL: dict[str, tuple[str | None, str, str]] = {}
STORE_LEAVES_SHA256 = "700b502bfd8091350677eb2ff8fe9263839829dc73638e0180ec2207c0f542f7"  # pragma: allowlist secret  # noqa: E501
#: Files whose content decides which successor is selected and shipped.
SELECTOR_FILES = (
    "afterworlds/ingestion/mechanical/oracle.py",
    "afterworlds/pipeline/rpg/capability.py",
)

PREVIEW = HERE / "preview/srd-5-2-1-corpus-8781d4e0-a3b-c29-PREVIEW.json"
REPORT = HERE / "reports/c29-preview.json"
#: ``--offline`` writes only here (scratch, never evidence).
SCRATCH = REPO / ".claude-pr/m2-builder29/offline"
SCRATCH_PREVIEW = SCRATCH / "srd-5-2-1-corpus-8781d4e0-a3b-c29-OFFLINE.json"
ORIGIN = (
    "CRD Issue 15d C29 native preview (review only): the accepted {batch} "
    "proposal {identity} with its raw C29 facts, at schema 41"
)
COLLECTIONS = (
    "records",
    "components",
    "prose_bindings",
    "relationships",
    "references",
    "provenance",
)
ACCEPTANCE_ROWS = ("batches", "records", "review_unit_records", "schema_anchors")
SIMULATED_AT = "2026-12-30T00:00:00Z"
SIMULATED_RULE = (
    "SIMULATION ONLY - CRD Issue 15d C29 native preview; not an Owner "
    "acceptance or authorization"
)
#: Payload fields that name a record (strings) rather than a component.
RECORD_FIELDS = {
    "grants",
    "excluding",
    "plus_class_level",
    "class_record_key",
    "reduction_plus_class_level",
    # Increment 8 (a string or a list of strings naming records).
    "takes",
    "extinguish_action",
    "after_using",
    "while_active",
    # Increment 11.
    "shield_action",
}
#: Record-key fields whose name means something else in other families
#: (``action_economy.action`` is a cost, not a record).
FAMILY_RECORD_FIELDS = {
    family: {"action"}
    for family in (
        "item_stabilization",
        "area_hazard",
        "burning_area",
        "item_check",
        "sound",
    )
}
# Increment 12: a gear rule's action, and the glossary rules it is for.
FAMILY_RECORD_FIELDS["gear_rule"] = {"action", "for_rules"}
#: The label native validation prints for a record field, where it is not the
#: field's own name (``gear_rule.for_rules`` is checked as its ``action``).
RECORD_FIELD_LABEL = {("gear_rule", "for_rules"): "action"}
#: A creature component (a C27 Parry, mixed), for placement probes.
CREATURE = ("monsters.knight.knight", "reactions")

NEW: set[str] = set()
REUSED: set[str] = set()
FAMILIES: collections.Counter[str] = collections.Counter()
#: Every candidate component (a fact's or a qualifier's) -> its batch.
BATCH_OF: dict[tuple[str, str], str] = {}
#: The components gaining facts, and those gaining fact qualifiers (they may
#: overlap: Prone gains both).
FACT_COMPONENTS: set[tuple[str, str]] = set()
QUALIFIED: set[tuple[str, str]] = set()
ALREADY_MIXED: list[tuple[str, str]] = []
#: Structured C27 components gaining facts (increment 8: Dodge's benefits_lost):
#: their handling and accepted applicability stay.
STRUCTURED: list[tuple[str, str]] = []
MOVED: list[tuple[str, str]] = []
REASONS: dict[tuple[str, str], str] = {}
TOUCHED_RECORDS: list[str] = []
#: shortcut: no C29 component sets applicability yet; extend ``build_one`` and
#: ``preserved`` (as C21 did) before a candidate with any is accepted here.
APPLIES: dict[tuple[str, str], Any] = {}
#: (component, fact target key) -> the span lead of each source clause, in the
#: fact's source order (``source``, then ``more_sources``): one per clause, so
#: clauses sharing a printed line keep their own spans.
SPANS: dict[tuple[tuple[str, str], tuple[str, ...]], tuple[str, ...]] = {}
#: (component, qualifier target key) -> the same for its entry's clauses.
QSPANS: dict[tuple[tuple[str, str], tuple[str, ...]], tuple[str, ...]] = {}
#: Accepted components a C29 fact names, but not a C29 component: they must
#: stay byte-identical (filled from the candidate).
SIBLINGS: list[tuple[str, str]] = []


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def norm(text: str) -> str:
    return " ".join(text.replace("&emsp;", " ").split())


def canon(x: Any) -> str:
    return json.dumps(x, sort_keys=True)


def emit(path: Path, data: bytes) -> str:
    """Write once; an existing output must already hold exactly *data*."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        assert path.read_bytes() == data, f"{path.name} differs from this run"
        return "identical to existing"
    path.write_bytes(data)
    return "written"


def pinned_json(path: Path) -> dict[str, Any]:
    data = path.read_bytes()
    assert sha(data) == PINS[path], path
    out: dict[str, Any] = json.loads(data)
    return out


def refs(payload: Any, field: str = "") -> list[tuple[str, Any]]:
    """Every component reference (``(record, component)``) and record key a
    payload names, with the field naming it."""
    out: list[tuple[str, Any]] = []
    if isinstance(payload, dict):
        if set(payload) == {"record_key", "component_key"}:
            return [(field, (payload["record_key"], payload["component_key"]))]
        named = FAMILY_RECORD_FIELDS.get(payload.get("family", ""), set())
        for k, v in payload.items():
            sub = f"{field}.{k}" if field else k
            if k in named and isinstance(v, str):
                out.append((sub, v))
            elif k in named and isinstance(v, list):
                out += [(sub, s) for s in v]
            else:
                out += refs(v, sub)
    elif isinstance(payload, list):
        for v in payload:
            out += refs(v, field)
    elif isinstance(payload, str) and field.split(".")[-1] in RECORD_FIELDS:
        out.append((field, payload))
    return out


def bind_candidate(path: Path) -> None:
    """Read the raw candidate, held to the pin block. A candidate derived from
    a non-recorded base never builds."""
    data = path.read_bytes()
    if sha(data) != CANDIDATE_SHA256:
        raise SystemExit(
            f"c29.json is {sha(data)}, not the pinned {CANDIDATE_SHA256}: the "
            "candidate moved; refresh the pin block deliberately"
        )
    cand = json.loads(data)
    # Derived on recorded C28, not on a dry-run (simulated) base.
    assert cand.get("dry_run_base") is False, "candidate/base mismatch"
    assert path.resolve() == C29.resolve(), path
    CANDIDATE.update(cand)
    assert CANDIDATE["baseline"]["schema"] == BASE_SCHEMA[0]
    assert CANDIDATE["baseline"]["oracle"] == SUCCESSOR.name
    assert CANDIDATE["anchored_successor_sha256"] == BASE_SHA256
    delta = CANDIDATE["schema_delta"]
    assert delta["to"] == SCHEMA[0]
    NEW.update(delta["new_families"])
    REUSED.update(delta["reused_families"])
    assert not NEW & REUSED
    FAMILIES.update(f["fact"]["family"] for f in CANDIDATE["facts"])
    # Every family the delta names is used, and only those.
    assert set(FAMILIES) == NEW | REUSED, sorted(set(FAMILIES) ^ (NEW | REUSED))
    assert "recovered_authority" not in CANDIDATE
    assert "missing_authority" not in CANDIDATE
    assert CANDIDATE["determinations"] == {}
    assert set(CANDIDATE["rulings"]) == RULINGS, CANDIDATE["rulings"]
    assert CANDIDATE["component_applicability"] == [] and not APPLIES
    # C29 adds facts to mixed components only.
    for k in (
        "fact_qualifiers",
        "handling_moves",
        "facts_added_to_structured",
        "reasons_kept",
    ):
        assert CANDIDATE[k] == [], k
    # The batch of each component, from the candidate (checked against the
    # base's acceptance records in ``derived_batches``).
    for batch, keys in CANDIDATE["batches"].items():
        for k in keys:
            record, component = k.split("/")
            assert BATCH_OF.setdefault((record, component), batch) == batch, k
    FACT_COMPONENTS.update(
        (f["record_key"], f["component_key"]) for f in CANDIDATE["facts"]
    )
    QUALIFIED.update(
        (q["record_key"], q["component_key"]) for q in CANDIDATE["fact_qualifiers"]
    )
    assert set(BATCH_OF) == FACT_COMPONENTS | QUALIFIED, sorted(
        set(BATCH_OF) ^ (FACT_COMPONENTS | QUALIFIED)
    )
    anchors = CANDIDATE["batch_anchors"]
    rows_ = {r["batch"]: r for r in CANDIDATE["accepted_proposals"]}
    assert set(rows_) == set(anchors) == set(CANDIDATE["batches"]), sorted(
        set(rows_) ^ set(CANDIDATE["batches"])
    )
    unpinned = sorted(b for b in rows_ if RENDER_PINS.get(b) is None)
    if unpinned:
        raise SystemExit(f"touched batches with no pinned render: {unpinned}")
    for batch, row in rows_.items():
        assert row["identity"] == anchors[batch]["proposal_identity"], batch
        assert row["schema"] == anchors[batch]["schema_version"], batch
        stated = row["rendered_sha256"]
        assert stated is None or stated == RENDER_PINS[batch], (batch, stated)
    MOVED[:] = sorted(
        (m["record_key"], m["component_key"]) for m in CANDIDATE["handling_moves"]
    )
    assert all(
        (m["from"], m["to"]) == ("prose_bound", "mixed")
        for m in CANDIDATE["handling_moves"]
    )
    ALREADY_MIXED[:] = sorted(
        (m["record_key"], m["component_key"]) for m in CANDIDATE["facts_added_to_mixed"]
    )
    STRUCTURED[:] = sorted(
        (m["record_key"], m["component_key"])
        for m in CANDIDATE["facts_added_to_structured"]
    )
    kinds = [set(MOVED), set(ALREADY_MIXED), set(STRUCTURED)]
    assert sum(map(len, kinds)) == len(set.union(*kinds)), "a component twice"
    # Handling moves are the fact components'; a qualifier-only component keeps
    # its accepted handling (checked in ``derived_batches``).
    assert set.union(*kinds) == FACT_COMPONENTS
    for r in CANDIDATE["reasons_kept"]:
        key = (r["record_key"], r["component_key"])
        assert key in FACT_COMPONENTS and key not in REASONS, key
        REASONS[key] = r["reason"]
    TOUCHED_RECORDS[:] = sorted({k[0] for k in BATCH_OF})
    found = {
        "facts": len(CANDIDATE["facts"]),
        "components": len(FACT_COMPONENTS),
        "qualifiers": len(CANDIDATE["fact_qualifiers"]),
        "qualified_components": len(QUALIFIED),
        "moves": len(MOVED),
        "batches": len(CANDIDATE["batches"]),
    }
    assert found == EXPECT, (found, EXPECT)
    named = {
        ref
        for f in CANDIDATE["facts"]
        for _, ref in refs(f["fact"])
        if isinstance(ref, tuple) and ref not in BATCH_OF
    }
    SIBLINGS[:] = sorted(named)
    for rel, digest in CANDIDATE["pins"].items():
        assert PINS.setdefault(REPO / rel, digest) == digest, rel


def qualifier_targets(q: dict[str, Any]) -> list[tuple[str, ...]]:
    """The provenance key of each fact one candidate qualifier entry names."""
    return [
        fact_qualifier_target_key(
            q["record_key"],
            q["component_key"],
            fact_key(fact_from_payload(t)),
            q["option_key"],
        )
        for t in q["facts"]
    ]


def bind_spans() -> dict[str, Any]:
    """The span leads: one per candidate fact in order, then one per fact
    qualifier entry in order (applying to each fact it names). Cross-component
    leads are never bound here: a fact's claims sit on its own component."""
    leads = pinned_json(LEADS)
    facts, quals = CANDIDATE["facts"], CANDIDATE["fact_qualifiers"]
    want = [
        *(
            ("/".join((f["record_key"], f["component_key"])), f["fact"]["family"])
            for f in facts
        ),
        *(
            ("/".join((q["record_key"], q["component_key"])), "fact_qualifier")
            for q in quals
        ),
    ]
    got = [(x["component"], x["family"]) for x in leads["leads"]]

    def clauses(row: dict[str, Any]) -> list[tuple[int, str]]:
        return [
            (s["line"], s["clause"])
            for s in [row["source"], *row.get("more_sources", [])]
        ]

    # Every source clause has its own lead, in source order, and nothing else
    # does; a lead's span set is exactly its clauses' spans.
    clause_mismatch = [
        f"{x['component']}:{x['family']}"
        for row, x in zip([*facts, *quals], leads["leads"], strict=False)
        if [(c["line"], c["clause"]) for c in x["clauses"]] != clauses(row)
        or sorted({c["span_id"] for c in x["clauses"]}) != sorted(x["spans"])
        or not all(c["span_id"] for c in x["clauses"])
    ]
    out: dict[str, Any] = {
        "leads_are_for_this_candidate": leads["candidate_sha256"] == CANDIDATE_SHA256,
        "no_lead_missing": leads["missing"] == [],
        "one_lead_per_fact_then_qualifier_in_order": got == want,
        "every_lead_names_a_span": all(x["spans"] for x in leads["leads"]),
        "one_lead_clause_per_source_clause_in_order": got == want
        and not clause_mismatch,
        # The batch a lead states is its component's candidate batch (proved
        # against the base's acceptance records in ``derived_batches``).
        "every_lead_states_its_components_batch": all(
            x.get("batch") == BATCH_OF.get(tuple(x["component"].split("/")))
            for x in leads["leads"]
        ),
    }
    out["leads_without_a_span"] = [
        f"{x['component']}:{x['family']}" for x in leads["leads"] if not x["spans"]
    ]
    out["lead_clauses_not_the_source_clauses"] = clause_mismatch
    out["missing"] = leads["missing"]
    if got != want:
        return out
    for f, lead in zip(facts, leads["leads"], strict=False):
        key = (f["record_key"], f["component_key"])
        target = fact_target_key(*key, fact_from_payload(f["fact"]))
        assert (key, target) not in SPANS, (key, target)
        SPANS[(key, target)] = tuple(c["span_id"] for c in lead["clauses"])
    for q, lead in zip(quals, leads["leads"][len(facts) :], strict=True):
        key = (q["record_key"], q["component_key"])
        for target in qualifier_targets(q):
            assert (key, target) not in QSPANS, (key, target)
            QSPANS[(key, target)] = tuple(c["span_id"] for c in lead["clauses"])
    return out


def anchored(base: AcceptedInputs) -> None:
    """ACCEPTED, in the base's anchor order, each identity equal to its
    anchor's."""
    rows_ = {r["batch"]: r for r in CANDIDATE["accepted_proposals"]}
    for a in base.schema_anchors:
        if a.batch_id in rows_:
            row = rows_[a.batch_id]
            assert a.proposal_identity == row["identity"], a.batch_id
            assert a.schema_version == row["schema"], a.batch_id
            ACCEPTED[a.batch_id] = (
                RENDER_PINS[a.batch_id],
                row["identity"],
                row["schema"],
            )
        elif RENDER_PINS.get(a.batch_id) is not None:
            CONTROL[a.batch_id] = (
                RENDER_PINS[a.batch_id],
                a.proposal_identity,
                a.schema_version,
            )
    assert set(ACCEPTED) == set(rows_), sorted(set(rows_) - set(ACCEPTED))
    assert set(ACCEPTED) | set(CONTROL) == {
        b for b, d in RENDER_PINS.items() if d is not None
    }, "a pinned render names no batch of the base"


def derived_batches() -> dict[str, Any]:
    """Each candidate component's batch, read again from the base: the batch
    accepting its lead spans. (C28 asked for one bound batch per component;
    every animal header binds spans in ``animals`` and ``monsters``.) Each
    lead span is bound to its component alone, so no claim can land on a
    span shared with other stat blocks."""
    G = pinned_json(SUCCESSOR)
    span_batch = {r["span_id"]: r["batch_id"] for r in G["acceptance"]["records"]}
    of: dict[tuple[str, str], set[str]] = collections.defaultdict(set)
    binders: dict[str, set[tuple[str, str]]] = collections.defaultdict(set)
    for b in G["representation"]["prose_bindings"]:
        of[(b["record_key"], b["component_key"])].add(span_batch[b["span_id"]])
        binders[b["span_id"]].add((b["record_key"], b["component_key"]))
    lead_spans = [
        (tuple(x["component"].split("/")), s)
        for x in pinned_json(LEADS)["leads"]
        for s in x["spans"]
    ]
    lead_batch_wrong = sorted(
        f"{'/'.join(k)}:{s}:{span_batch.get(s)}"
        for k, s in lead_spans
        if span_batch.get(s) != BATCH_OF.get(k)
    )
    lead_shared = sorted(
        f"{'/'.join(k)}:{s}:{len(binders.get(s, ()))}"
        for k, s in lead_spans
        if binders.get(s) != {k}
    )
    # A structured component binds no prose: its own span is its primary
    # component claim (Dodge's benefits_lost).
    unbound = {k for k in STRUCTURED if k not in of}
    primary: dict[tuple[str, str], list[str]] = collections.defaultdict(list)
    for x in G["representation"]["provenance"]:
        key = (x["target_key"][0], x["target_key"][-1])
        if (x["target_kind"], x["role"]) == ("component", "primary") and key in unbound:
            assert len(x["target_key"]) == 2, x
            primary[key].append(x["span_id"])
            of[key].add(span_batch[x["span_id"]])
    comps = {
        (x["record_key"], x["semantic_key"]): x
        for x in G["representation"]["components"]
    }
    return {
        "lead_spans_not_accepted_in_their_components_batch": lead_batch_wrong,
        "every_lead_span_in_its_components_batch": not lead_batch_wrong,
        "lead_spans_bound_to_more_or_other_than_their_component": lead_shared,
        "every_lead_span_bound_to_its_component_alone": not lead_shared,
        "every_component_binds_its_candidate_batch": all(
            batch in of.get(k, set()) for k, batch in BATCH_OF.items()
        ),
        # Reported: components binding spans in more than one batch (the 95
        # animal headers bind ``animals`` and ``monsters``).
        "components_binding_several_batches": sum(
            len(of.get(k, set())) > 1 for k in BATCH_OF
        ),
        "moves_are_prose_bound_in_the_base": all(
            comps[k]["handling"] == "prose_bound" for k in MOVED
        ),
        "already_mixed_are_mixed_in_the_base": all(
            comps[k]["handling"] == "mixed" for k in ALREADY_MIXED
        ),
        "structured_are_structured_with_facts_in_the_base": all(
            comps[k]["handling"] == "structured" and comps[k]["facts"]
            for k in STRUCTURED
        ),
        # Exactly one own span: the single primary component claim.
        "unbound_structured_have_exactly_one_primary_claim": all(
            len(primary[k]) == 1 for k in unbound
        ),
        "reasons_kept_are_the_bases": all(
            comps[k]["irreducibility_reason_code"] == REASONS.get(k)
            for k in FACT_COMPONENTS
        ),
        # A component gaining only a qualifier holds the facts it qualifies.
        "qualifier_only_components_are_mixed_in_the_base": all(
            comps[k]["handling"] == "mixed" for k in QUALIFIED - FACT_COMPONENTS
        ),
        "qualified_components_state_no_accepted_qualifier": all(
            comps[k]["fact_qualifiers"] == [] for k in QUALIFIED
        ),
        "siblings_exist": all(k in comps for k in SIBLINGS),
        # A qualifier-only component may hold an accepted applicability (Hide's
        # cover/obscurement); the qualifier conjoins and ``preserved`` keeps it.
        # A structured component's accepted applicability stays (``preserved``).
        "no_applicability_on_any_moved_or_mixed_fact_component": all(
            comps[k]["applies_when"] is None for k in FACT_COMPONENTS - set(STRUCTURED)
        ),
    }


def parse_proposals(values: list[str]) -> dict[str, Path]:
    out: dict[str, Path] = {}
    for v in values:
        batch, sep, path = v.partition("=")
        if not sep or batch not in RENDER_PINS or batch in out:
            raise SystemExit(f"--proposal {v!r}: want BATCH=PATH, once per batch")
        out[batch] = Path(path)
    return out


def proposals(
    paths: dict[str, Path], *, require_all: bool
) -> tuple[dict[str, MechanicalProposal], dict[str, str]]:
    """Each supplied accepted proposal, held to its pinned rendered digest,
    to the base's anchor identity and to its declared schema. ``refused`` names
    each batch not loaded and why."""
    out, refused = {}, {}
    named = {r["batch"]: r["path"] for r in CANDIDATE["accepted_proposals"]}
    for batch, (rendered, identity, declared) in {**ACCEPTED, **CONTROL}.items():
        if batch not in paths:
            if batch in ACCEPTED:  # an untouched batch is optional
                refused[batch] = f"no --proposal given (candidate names {named[batch]})"
        elif rendered is None:
            refused[batch] = "no rendered digest pinned (RENDER_PINS)"
        elif sha(paths[batch].read_bytes()) != rendered:
            refused[batch] = f"rendered digest {sha(paths[batch].read_bytes())}"
        else:
            p = load_proposal(paths[batch], expected_identity=identity)
            assert proposal_identity(p) == identity, batch
            assert p.schema_version == declared, (batch, p.schema_version)
            out[batch] = p
    if require_all and refused:
        raise SystemExit(f"accepted proposals refused: {refused}")
    return out, refused


def private_store(root: Path) -> None:
    """Point ``common`` at the pinned store; it is only ever copied."""
    store, leaves = root / "rel/afterworlds.db", root / "rel/leaves.json"
    assert sha(store.read_bytes()) == c.STORE_SHA256, store
    assert sha(leaves.read_bytes()) == STORE_LEAVES_SHA256, leaves
    c.G1_WORK, c.STORE, c.LEAVES = store.parent, store, leaves


def no_store(nowhere: Path) -> None:
    """Offline: every store path ``common`` holds names nothing."""
    assert not nowhere.exists()
    c.G1_WORK, c.STORE, c.LEAVES = nowhere, nowhere / "db", nowhere / "leaves"


def rows() -> list[dict[str, Any]]:
    """The candidate's facts, decoded, re-encoded and source-checked against
    their quoted lines, read again here."""
    out = []
    for f in CANDIDATE["facts"]:
        key = (f["record_key"], f["component_key"])
        payload = f["fact"]
        fact = fact_from_payload(payload)
        assert fact_payload(fact) == payload, key
        assert not fact_invariant_violations(fact), (
            key,
            fact_invariant_violations(fact),
        )
        srcs = [f["source"], *f.get("more_sources", [])]
        # Table cells are re-read here but never claimed: they sit outside the
        # component's bound spans.
        for s in [*srcs, *f.get("table_sources", [])]:
            text = c.lines(s["file"])
            assert text[s["line"] - 1] == s["quote"] and s["clause"] in s["quote"], s
        out.append(
            {
                "key": key,
                "fact": fact,
                "payload": payload,
                "target": fact_target_key(*key, fact),
                "batch": BATCH_OF[key],
                "needles": [norm(s["clause"]) for s in srcs],
            }
        )
    assert len(out) == EXPECT["facts"]
    assert len({(r["key"], r["target"]) for r in out}) == len(out), "a fact twice"
    assert len({r["key"] for r in out}) == EXPECT["components"]
    return out


def qual_rows() -> list[dict[str, Any]]:
    """One row per fact each candidate qualifier names: the applicability
    decoded (and re-encoded), the named fact decoded, the quoted line read
    again here."""
    out = []
    for q in CANDIDATE["fact_qualifiers"]:
        key = (q["record_key"], q["component_key"])
        applies = _build_applicability(q["applies_when"], "/".join(key))
        assert applicability_payload(applies) == q["applies_when"], key
        srcs = [q["source"], *q.get("more_sources", [])]
        for s in srcs:
            text = c.lines(s["file"])
            assert text[s["line"] - 1] == s["quote"] and s["clause"] in s["quote"], s
        assert q["facts"], key
        for payload, target in zip(q["facts"], qualifier_targets(q), strict=True):
            fact = fact_from_payload(payload)
            assert fact_payload(fact) == payload, key
            out.append(
                {
                    "key": key,
                    "fact": fact,
                    "fact_payload": payload,
                    "applies": applies,
                    "applies_payload": q["applies_when"],
                    "qualifier": FactQualifier(
                        fact_key=fact_key(fact),
                        applies_when=applies,
                        option_key=q["option_key"],
                    ),
                    "target": target,
                    "batch": BATCH_OF[key],
                    "needles": [norm(s["clause"]) for s in srcs],
                }
            )
    assert len({r["key"] for r in out}) == EXPECT["qualified_components"]
    assert len({(r["key"], r["target"]) for r in out}) == len(out), "qualified twice"
    return out


def sweep() -> dict[str, Any]:
    """What the candidate says it does and does not type."""
    reviewed = json.loads(REVIEWED.read_bytes())
    deferred = json.dumps(CANDIDATE["not_in_this_candidate"])
    typed: dict[str, set[int]] = collections.defaultdict(set)
    for f in CANDIDATE["facts"]:
        for s in [f["source"], *f.get("more_sources", [])]:
            typed[s["file"]].add(s["line"])
    return {
        "typed_lines_per_file": {f: len(v) for f, v in sorted(typed.items())},
        "no_left_prose_added": CANDIDATE["left_prose_bound_added"] == [],
        "prior_facts_carried_named": "every C17 to C28 fact" in deferred,
        "reviewed_names_the_same_accepted_proposals": reviewed["accepted_proposals"]
        == CANDIDATE["accepted_proposals"],
        "reviewed_names_the_same_readings": set(reviewed["readings_to_check"])
        == set(CANDIDATE["readings_to_check"]),
        "no_deferral_superseded": CANDIDATE["supersedes_deferrals"] == [],
        # Reported, not asserted: prose a reviewer should reconcile.
        "notes": [
            w["why"]
            for w in CANDIDATE["not_in_this_candidate"]
            if "moves" in w["why"] and f"moves {len(MOVED)} " not in w["why"]
        ],
    }


def assert_swept(swept: dict[str, Any]) -> None:
    assert all(v is True for v in swept.values() if isinstance(v, bool)), swept


def build_one(
    batch: str,
    p: MechanicalProposal,
    facts: list[dict[str, Any]],
    quals: list[dict[str, Any]],
    leaves: Any,
) -> tuple[MechanicalProposal, MechanicalProposal, dict[str, Any]]:
    rep = p.proposed_representation
    spans = {x.span.span_id: x.span for x in p.proposed_spans}
    bound: dict[tuple[str, str], list[str]] = collections.defaultdict(list)
    for b in rep.prose_bindings:
        bound[(b.record_key, b.component_key)].append(b.span_id)
    # A structured component with no binding: its primary component claim.
    unbound = {k for k in STRUCTURED if BATCH_OF[k] == batch and k not in bound}
    for x in rep.provenance:
        key = (x.target_key[0], x.target_key[-1])
        if (
            x.target_kind is ProvenanceTargetKind.COMPONENT
            and x.role is ProvenanceRole.PRIMARY
            and key in unbound
        ):
            assert len(x.target_key) == 2, x
            bound[key].append(x.span_id)
    assert all(len(bound[k]) == 1 for k in unbound), {k: bound[k] for k in unbound}
    unit_of_leaf = {
        leaf: u.unit_id for u in p.proposed_review_units for leaf in u.leaf_ids
    }
    added: dict[tuple[str, str], list[Any]] = collections.defaultdict(list)
    claims: list[ProvenanceClaim] = []
    rules: dict[str, list[ExpectedRule]] = collections.defaultdict(list)
    chosen: dict[str, list[str]] = {}
    problems: list[str] = []

    def text(s: str) -> str:
        return norm(leaves[spans[s].leaf_id][spans[s].char_start : spans[s].char_end])

    def search(where: tuple[str, str], needle: str) -> str | None:
        holding = sorted(s for s in bound[where] if s in spans and needle in text(s))
        if len(holding) != 1 or text(holding[0]).count(needle) != 1:
            problems.append(f"{'/'.join(where)}: {needle[:60]!r} in {holding}")
            return None
        return holding[0]

    for f in facts:
        key, family = f["key"], f["payload"]["family"]
        if leaves is None:
            # Offline scratch build only: the pinned leads, not searched. The
            # store-backed run searches and requires found == lead (``main``).
            found: list[str | None] = list(SPANS[(key, f["target"])])
            assert len(found) == len(f["needles"]), key
        else:
            found = [search(key, n) for n in f["needles"]]
        if None in found:
            continue
        f["clause_spans"] = tuple(found)
        sids = tuple(sorted({s for s in found if s is not None}))
        units = {unit_of_leaf[spans[sid].leaf_id] for sid in sids}
        if len(units) != 1:
            problems.append(f"{'/'.join(key)}:{family}: spans in units {units}")
            continue
        added[key].append(f["fact"])
        claims.extend(
            ProvenanceClaim(
                ProvenanceTargetKind.FACT,
                f["target"],
                sid,
                ProvenanceRole.CONTEXTUAL,
            )
            for sid in sids
        )
        rule = ExpectedRule(
            record_key=key[0],
            component_key=key[1],
            fact_family=family,
            source_span_ids=sids,
        )
        (unit,) = units
        if rule not in rules[unit]:
            rules[unit].append(rule)
        f["spans"] = sids
        chosen[f"{'/'.join(key)}:{family}:{f['target'][-1]}"] = list(sids)
    # A qualifier's claims sit on its own component's spans, found the same way.
    qualifiers: dict[tuple[str, str], list[FactQualifier]] = collections.defaultdict(
        list
    )
    for q in quals:
        key = q["key"]
        found = [search(key, n) for n in q["needles"]]
        if None in found:
            continue
        q["clause_spans"] = tuple(found)
        sids = tuple(sorted({s for s in found if s is not None}))
        qualifiers[key].append(q["qualifier"])
        claims.extend(
            ProvenanceClaim(
                ProvenanceTargetKind.FACT_QUALIFIER,
                q["target"],
                sid,
                ProvenanceRole.CONTEXTUAL,
            )
            for sid in sids
        )
        q["spans"] = sids
        chosen[f"{'/'.join(key)}:fact_qualifier:{q['target'][2]}"] = list(sids)
    moves = {k for k in MOVED if BATCH_OF[k] == batch}
    mixed = {k for k in ALREADY_MIXED if BATCH_OF[k] == batch}
    structured = {k for k in STRUCTURED if BATCH_OF[k] == batch}
    if problems:
        return p, p, {"span_search_problems": problems}
    assert moves | mixed | structured == set(added), batch
    assert set(qualifiers) == {k for k in QUALIFIED if BATCH_OF[k] == batch}, batch
    components = []
    for comp in rep.components:
        key = (comp.record_key, comp.semantic_key)
        assert comp.applies_when is None or key not in added or key in structured, key
        reason = comp.irreducibility_reason_code
        assert key not in added or getattr(reason, "value", reason) == REASONS.get(
            key
        ), (key, reason)
        if key in moves:
            assert comp.handling is ComponentHandling.PROSE_BOUND, key
            assert not comp.facts and not comp.options, key
            comp = dataclasses.replace(
                comp, facts=tuple(added[key]), handling=ComponentHandling.MIXED
            )
        elif key in mixed:
            assert comp.handling is ComponentHandling.MIXED, key
            assert not any(
                fact_payload(f)["family"] in NEW for f in comp.all_facts()
            ), key
            comp = dataclasses.replace(comp, facts=(*comp.facts, *added[key]))
        elif key in structured:
            # Facts beside the accepted ones; handling and applicability stay.
            assert comp.handling is ComponentHandling.STRUCTURED and comp.facts, key
            assert not comp.options, key
            comp = dataclasses.replace(comp, facts=(*comp.facts, *added[key]))
        if key in qualifiers:
            # Each names exactly one fact the component (or the named option)
            # now holds, none already qualified; the accepted fact and its key
            # are unchanged.
            assert not comp.fact_qualifiers, key
            scope = {"": comp.facts, **{o.semantic_key: o.facts for o in comp.options}}
            assert not (comp.facts and comp.options), key
            assert all(
                collections.Counter(fact_key(f) for f in scope[x.option_key])[
                    x.fact_key
                ]
                == 1
                for x in qualifiers[key]
            ), key
            assert comp.handling is ComponentHandling.MIXED, key
            comp = dataclasses.replace(comp, fact_qualifiers=tuple(qualifiers[key]))
        components.append(comp)
    changed = [a for a, b in zip(rep.components, components, strict=True) if a != b]
    assert len(changed) == len(set(added) | set(qualifiers)), batch
    assert len(set(claims)) == len(claims)
    assert not set(claims) & set(rep.provenance)
    units_ = tuple(
        dataclasses.replace(
            u, expected_rules=(*u.expected_rules, *rules.get(u.unit_id, ()))
        )
        for u in p.proposed_review_units
    )
    assert all(len(set(u.expected_rules)) == len(u.expected_rules) for u in units_)
    assert set(rules) <= {u.unit_id for u in units_}
    new = dataclasses.replace(
        p,
        proposed_representation=dataclasses.replace(
            rep, components=tuple(components), provenance=(*rep.provenance, *claims)
        ),
        proposed_review_units=units_,
        proposal_origin=ORIGIN.format(batch=batch, identity=ACCEPTED[batch][1]),
        schema_version=SCHEMA[0],
        schema_hash=SCHEMA[1],
    )
    # Nothing else of the accepted proposal moved.
    assert (
        dataclasses.replace(
            new,
            proposed_representation=rep,
            proposed_review_units=p.proposed_review_units,
            proposal_origin=p.proposal_origin,
            schema_version=p.schema_version,
            schema_hash=p.schema_hash,
        )
        == p
    ), batch
    return (
        p,
        new,
        {
            "accepted_proposal_identity": ACCEPTED[batch][1],
            "accepted_rendered_sha256": ACCEPTED[batch][0],
            "accepted_from_schema": p.schema_version,
            "accepted_proposal_legal_under_schema_41": not schema_binding_violations(
                rep, SCHEMA
            ),
            "components_touched": sorted(
                "/".join(k) for k in set(added) | set(qualifiers)
            ),
            "facts_added": len(facts),
            "fact_qualifiers_added": sum(len(v) for v in qualifiers.values()),
            "claims_added": len(claims),
            "expected_rules_added": sum(len(v) for v in rules.values()),
            "review_units_given_rules": sorted(rules),
            "handling_changed": sorted("/".join(k) for k in moves),
            "facts_added_to_mixed": sorted("/".join(k) for k in mixed),
            "facts_added_to_structured": sorted("/".join(k) for k in structured),
            "claimed_spans": dict(sorted(chosen.items())),
        },
    )


def build(
    accepted: dict[str, MechanicalProposal],
    facts: list[Any],
    quals: list[Any],
    *,
    trust_leads: bool = False,
) -> dict[str, tuple[MechanicalProposal, MechanicalProposal, dict[str, Any]]]:
    leaves = None if trust_leads else c.leaf_texts()
    built = {}
    for batch in ACCEPTED:
        p = accepted[batch]
        mine = [f for f in facts if f["batch"] == batch]
        mine_q = [q for q in quals if q["batch"] == batch]
        keys = {
            (x.record_key, x.semantic_key) for x in p.proposed_representation.components
        }
        assert {f["key"] for f in [*mine, *mine_q]} <= keys, batch
        built[batch] = build_one(batch, p, mine, mine_q, leaves)
    return built


def chain(
    base: AcceptedInputs, built: dict[str, tuple[Any, Any, Any]]
) -> AcceptedInputs:
    """Excise each batch (against the proposal it was accepted from) and accept
    its new proposal in its place, with SIMULATED evidence, in anchor order."""
    state = base
    order = [a.batch_id for a in base.schema_anchors if a.batch_id in built]
    assert set(order) == set(built), sorted(set(built) - set(order))
    for batch in order:
        old, new, _ = built[batch]
        (recorded,) = [b for b in state.batches if b.batch_id == batch]
        excised, _ = excise(state, {batch: old.proposed_representation})
        state = accept_proposal(
            new,
            batch_id=batch,
            resolved_scope=recorded.resolved_scope,
            resolved_review_units=tuple(u.unit_id for u in new.proposed_review_units),
            prior=excised,
            rule=SIMULATED_RULE,
            reviewer=c.SIMULATED_REVIEWER,
            accepted_at=SIMULATED_AT,
        )
    return state


def _outside_acceptance(data: bytes) -> dict[str, Any]:
    return {k: v for k, v in json.loads(data).items() if k != "acceptance"}


def control(
    base: AcceptedInputs,
    accepted: dict[str, MechanicalProposal],
    lifted: AcceptedInputs,
) -> dict[str, Any]:
    """Replay with nothing added: each accepted proposal, redeclared at schema
    41 and otherwise unchanged, chained the same way, must give back the base
    lifted to schema 41."""
    same: dict[str, tuple[Any, Any, Any]] = {
        b: (
            p,
            dataclasses.replace(p, schema_version=SCHEMA[0], schema_hash=SCHEMA[1]),
            {},
        )
        for b, p in accepted.items()
    }
    replayed = chain(base, same)
    return {
        "batches_replayed": [
            a.batch_id for a in base.schema_anchors if a.batch_id in accepted
        ],
        # Excise and re-accept carry already-qualified components unchanged.
        "base_qualified_components_replayed": sum(
            bool(x.fact_qualifiers)
            for p in accepted.values()
            for x in p.proposed_representation.components
        ),
        "replayed_oracle_identity": oracle_identity(replayed.oracle),
        "base_lifted_oracle_identity": oracle_identity(lifted.oracle),
        "oracle_identity_equals_base_lifted": oracle_identity(replayed.oracle)
        == oracle_identity(lifted.oracle),
        "everything_outside_acceptance_equals_base_lifted": _outside_acceptance(
            serialize_accepted_inputs(replayed)
        )
        == _outside_acceptance(serialize_accepted_inputs(lifted)),
        "representation_equals_the_base": all(
            set(getattr(replayed.oracle.representation, f))
            == set(getattr(base.oracle.representation, f))
            for f in COLLECTIONS
        ),
        "lifts": [lf.lift_id for lf in replayed.lifts][-2:],
    }


def assert_control(con: dict[str, Any]) -> None:
    assert set(ACCEPTED) <= set(con["batches_replayed"]), con["batches_replayed"]
    assert con["oracle_identity_equals_base_lifted"], con
    assert con["everything_outside_acceptance_equals_base_lifted"]
    assert con["representation_equals_the_base"]
    assert con["lifts"] == [PRIOR_LIFT_ID, LIFT_ID], con["lifts"]


def candidate_facts(rep: Any) -> list[tuple[tuple[str, str], str]]:
    """Every fact of a family C29 adds or reuses, on the candidate components."""
    return [
        ((x.record_key, x.semantic_key), canon(fact_payload(f)))
        for x in rep.components
        if (x.record_key, x.semantic_key) in BATCH_OF
        for f in x.all_facts()
        if fact_payload(f)["family"] in NEW | REUSED
    ]


def new_family_facts(rep: Any) -> list[tuple[tuple[str, str], Any]]:
    return [
        ((x.record_key, x.semantic_key), f)
        for x in rep.components
        for f in x.all_facts()
        if fact_payload(f)["family"] in NEW
    ]


def facts_on(rep: Any, key: tuple[str, str]) -> list[Any]:
    (comp,) = [x for x in rep.components if (x.record_key, x.semantic_key) == key]
    return list(comp.all_facts())


def component(rep: Any, key: tuple[str, str]) -> Any:
    (comp,) = [x for x in rep.components if (x.record_key, x.semantic_key) == key]
    return comp


def _differing(a: dict[str, Any], b: dict[str, Any]) -> list[str]:
    return sorted(k for k in a.keys() | b.keys() if a.get(k) != b.get(k))


def _canon(facts_: list[Any]) -> list[str]:
    # A component's facts are serialized in canonical, not insertion, order.
    return sorted(canon(f) for f in facts_)


def qualifier_payload(r: dict[str, Any]) -> dict[str, Any]:
    """A qualifier row as the oracle serializes it."""
    return {
        "applies_when": r["applies_payload"],
        "fact_key": r["qualifier"].fact_key,
        "option_key": r["qualifier"].option_key,
    }


def preserved(
    base: AcceptedInputs,
    data: bytes,
    preview: AcceptedInputs,
    facts: list[Any],
    quals: list[Any],
) -> dict[str, Any]:
    """What moved between the base and the preview, first on the two
    serialized files and then on the loaded representations."""
    G, P = json.loads(SUCCESSOR.read_bytes()), json.loads(data)
    want: dict[tuple[str, str], list[Any]] = collections.defaultdict(list)
    for r in facts:
        want[r["key"]].append(r["payload"])
    qwant: dict[tuple[str, str], list[Any]] = collections.defaultdict(list)
    for r in quals:
        qwant[r["key"]].append(qualifier_payload(r))
    touched = set(ACCEPTED)
    out: dict[str, Any] = {
        "file.top_level_keys_differing": _differing(G, P),
        "file.representation_keys_differing": _differing(
            G["representation"], P["representation"]
        ),
        "file.acceptance_keys_differing": _differing(G["acceptance"], P["acceptance"]),
        "file.representation_schema": P["representation_schema"],
        "file.representation_schema_is_schema_41": P["representation_schema"]
        == {"version": SCHEMA[0], "hash": SCHEMA[1]}
        and G["representation_schema"]
        == {"version": BASE_SCHEMA[0], "hash": BASE_SCHEMA[1]},
        "file.lifts_are_the_bases_plus_exactly_40_to_41": P["acceptance"]["lifts"][:-1]
        == G["acceptance"]["lifts"]
        and [
            P["acceptance"]["lifts"][-1][k]
            for k in ("lift_id", "from_version", "from_hash", "to_version", "to_hash")
        ]
        == [LIFT_ID, *BASE_SCHEMA, *SCHEMA],
        "file.lift_verified_collections": P["acceptance"]["lifts"][-1][
            "verified_collections"
        ],
        "batches_in_base": len({r["batch_id"] for r in G["acceptance"]["batches"]}),
    }

    def keep(rows_: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [r for r in rows_ if r["batch_id"] not in touched]

    for f in ACCEPTANCE_ROWS:
        g, p = G["acceptance"][f], P["acceptance"][f]
        out[f"acceptance.{f}.other_batches_identical_in_order"] = keep(g) == keep(p)
        out[f"acceptance.{f}.other_batches"] = len({r["batch_id"] for r in keep(g)})
        for batch in ACCEPTED:
            a = [r for r in g if r["batch_id"] == batch]
            b = [r for r in p if r["batch_id"] == batch]
            out[f"acceptance.{f}.{batch}"] = {
                "rows_before_after": [len(a), len(b)],
                "fields_differing": sorted(
                    {k for x, y in zip(a, b, strict=False) for k in _differing(x, y)}
                ),
            }
    order = [a["batch_id"] for a in G["acceptance"]["schema_anchors"]]
    out["acceptance.schema_anchors.order_is_the_bases_with_the_touched_moved_last"] = [
        a["batch_id"] for a in P["acceptance"]["schema_anchors"]
    ] == [b for b in order if b not in touched] + [b for b in order if b in touched]
    out["acceptance.touched_anchors"] = [
        a for a in P["acceptance"]["schema_anchors"] if a["batch_id"] in touched
    ]
    gc = {
        (x["record_key"], x["semantic_key"]): x
        for x in G["representation"]["components"]
    }
    pc = {
        (x["record_key"], x["semantic_key"]): x
        for x in P["representation"]["components"]
    }
    moved = {k for k in gc.keys() | pc.keys() if gc.get(k) != pc.get(k)}
    out["file.components.count_before_after"] = [len(gc), len(pc)]
    out["file.components.changed"] = sorted("/".join(k) for k in moved)
    out["file.components.changed_are_exactly_the_candidate_components"] = (
        moved == want.keys() | qwant.keys() and gc.keys() == pc.keys()
    )
    ignore = {"facts": 0, "handling": 0, "fact_qualifiers": 0}
    # The irreducibility reason and applicability are not ignored: they stay.
    out["file.components.each_changed_only_by_its_facts_qualifiers_and_handling"] = all(
        _canon(pc[k]["facts"]) == _canon([*gc[k]["facts"], *want[k]])
        and _canon(pc[k]["fact_qualifiers"])
        == _canon([*gc[k]["fact_qualifiers"], *qwant[k]])
        and {**pc[k], **ignore} == {**gc[k], **ignore}
        and (
            pc[k]["irreducibility_reason_code"] == REASONS.get(k)
            if k in FACT_COMPONENTS
            else pc[k]["handling"] == gc[k]["handling"]
        )
        and (k not in STRUCTURED or pc[k]["handling"] == gc[k]["handling"])
        for k in moved
    )
    out["file.components.structured_kept_handling_and_applicability"] = {
        "/".join(k): [gc[k]["handling"], pc[k]["handling"]]
        + [gc[k]["applies_when"] == pc[k]["applies_when"]]
        for k in STRUCTURED
    }
    out["file.components.qualifiers_before_after"] = [
        sum(len(x["fact_qualifiers"]) for x in X["representation"]["components"])
        for X in (G, P)
    ]
    out["file.components.already_mixed_kept_their_facts"] = {
        "/".join(k): [gc[k]["handling"], len(gc[k]["facts"]), len(pc[k]["facts"])]
        for k in ALREADY_MIXED
    }
    out["file.components.handling_changes"] = sorted(
        ["/".join(k), gc[k]["handling"], pc[k]["handling"]]
        for k in moved
        if gc[k]["handling"] != pc[k]["handling"]
    )
    out["file.components.reasons_kept"] = {
        "/".join(k): pc[k]["irreducibility_reason_code"] for k in REASONS
    }
    out["file.components.facts_before_after"] = [
        sum(len(x["facts"]) for x in X["representation"]["components"]) for X in (G, P)
    ]
    out["named.siblings_identical"] = {"/".join(k): gc[k] == pc[k] for k in SIBLINGS}
    prior = [f for p in PRIOR_CANDIDATES for f in pinned_json(p)["facts"]]
    out["named.prior_candidate_facts"] = len(prior)
    out["named.every_c27_and_c28_fact_kept_byte_identical"] = all(
        canon(f["fact"])
        in [canon(x) for x in X[(f["record_key"], f["component_key"])]["facts"]]
        for f in prior
        for X in (gc, pc)
    )

    def every(X: dict[str, Any]) -> collections.Counter[str]:
        return collections.Counter(
            json.dumps([x["record_key"], x["semantic_key"], f], sort_keys=True)
            for x in X["representation"]["components"]
            for f in [*x["facts"], *(g for o in x["options"] for g in o["facts"])]
        )

    added_facts = collections.Counter(
        json.dumps([*r["key"], r["payload"]], sort_keys=True) for r in facts
    )
    gf, pf = every(G), every(P)
    # Every accepted fact of every family is kept, and exactly C29's are added.
    out["named.every_other_fact_in_the_release_unchanged"] = (
        pf - gf == added_facts and not gf - pf
    )
    gp = [canon(x) for x in G["representation"]["provenance"]]
    pp = [canon(x) for x in P["representation"]["provenance"]]
    came = [json.loads(x) for x in sorted(set(pp) - set(gp))]
    out["file.provenance.count_before_after"] = [len(gp), len(pp)]
    out["file.provenance.removed"] = len(set(gp) - set(pp))
    out["file.provenance.added"] = len(came)
    out[
        "file.provenance.added_is_one_contextual_claim_per_fact_qualifier_and_span"
    ] = sorted(
        (tuple(x["target_key"]), x["span_id"], x["target_kind"], x["role"])
        for x in came
    ) == sorted(
        [
            *(
                (tuple(r["target"]), sid, "fact", "contextual")
                for r in facts
                for sid in r["spans"]
            ),
            *(
                (tuple(r["target"]), sid, "fact_qualifier", "contextual")
                for r in quals
                for sid in r["spans"]
            ),
        ]
    )
    gu = {u["unit_id"]: u for u in G["review_units"]}
    pu = {u["unit_id"]: u for u in P["review_units"]}
    units = sorted(u for u in gu.keys() | pu.keys() if gu.get(u) != pu.get(u))
    new_rules = [
        r
        for u in units
        for r in pu[u]["expected_rules"]
        if r not in gu[u]["expected_rules"]
    ]
    out["file.review_units.changed"] = units
    out[
        "file.review_units.changed_only_by_added_rules"
    ] = gu.keys() == pu.keys() and all(
        {**gu[u], "expected_rules": 0} == {**pu[u], "expected_rules": 0}
        and [r for r in pu[u]["expected_rules"] if r in gu[u]["expected_rules"]]
        == gu[u]["expected_rules"]
        for u in units
    )
    out["file.review_units.rules_added"] = len(new_rules)
    out["file.review_units.rules_added_are_one_per_component_family_and_spans"] = (
        sorted(
            (
                r["record_key"],
                r["component_key"],
                r["fact_family"],
                *r["source_span_ids"],
            )
            for r in new_rules
        )
        == sorted({(*r["key"], r["payload"]["family"], *r["spans"]) for r in facts})
    )
    gob = {o["record_key"]: o for o in G["obligations"]}
    pob = {o["record_key"]: o for o in P["obligations"]}
    out["file.obligations.changed_records"] = _differing(gob, pob)
    # A record's obligation moves only when it gains a family it lacked; a
    # qualifier adds none.
    gains: dict[str, set[str]] = collections.defaultdict(set)
    for r in facts:
        gains[r["key"][0]].add(r["payload"]["family"])
    out["file.obligations.expected_changed_records"] = sorted(
        k
        for k, fams in gains.items()
        if fams - set(gob.get(k, {}).get("structured_fact_families", []))
    )
    out["file.obligations.each_gains_exactly_its_candidate_families"] = all(
        {**pob[k], "structured_fact_families": 0}
        == {**gob[k], "structured_fact_families": 0}
        and set(pob[k]["structured_fact_families"])
        == set(gob[k]["structured_fact_families"])
        | {r["payload"]["family"] for r in facts if r["key"][0] == k}
        for k in out["file.obligations.changed_records"]
    )
    for f in ("spans", "reference_resolutions"):
        out[f"file.{f}.identical"] = G[f] == P[f]
    gr, pr = base.oracle.representation, preview.oracle.representation
    for f in COLLECTIONS:
        before, after = set(getattr(gr, f)), set(getattr(pr, f))
        out[f"representation.{f}.removed_added"] = [
            len(before - after),
            len(after - before),
        ]
    out["representation.new_family_facts_before"] = len(new_family_facts(gr))
    out["representation.new_family_facts_after"] = dict(
        sorted(
            collections.Counter(
                fact_payload(f)["family"] for _, f in new_family_facts(pr)
            ).items()
        )
    )
    out["representation.reused_family_facts_before_after"] = {
        family: [
            sum(
                fact_payload(f)["family"] == family
                for x in r.components
                for f in x.all_facts()
            )
            for r in (gr, pr)
        ]
        for family in sorted(REUSED)
    }
    out[
        "representation.candidate_facts_are_the_bases_plus_the_candidate"
    ] = collections.Counter(candidate_facts(pr)) == collections.Counter(
        candidate_facts(gr)
    ) + collections.Counter(
        (r["key"], canon(r["payload"])) for r in facts
    )
    return out


def assert_preserved(pres: dict[str, Any]) -> None:
    assert all(v is True for v in pres.values() if isinstance(v, bool)), {
        k: v for k, v in pres.items() if v is False
    }
    assert all(pres["named.siblings_identical"].values()), pres[
        "named.siblings_identical"
    ]
    assert pres["file.top_level_keys_differing"] == [
        "acceptance",
        "obligations",
        "representation",
        "representation_schema",
        "review_units",
    ], pres["file.top_level_keys_differing"]
    assert pres["file.representation_keys_differing"] == ["components", "provenance"]
    assert set(pres["file.acceptance_keys_differing"]) <= {*ACCEPTANCE_ROWS, "lifts"}
    assert pres["file.lift_verified_collections"] == sorted(COLLECTIONS)
    allowed = {
        "batches": {"rule", "proposal_identity"},
        "records": {"reviewer", "accepted_at"},
        "review_unit_records": {"reviewer", "accepted_at"},
        "schema_anchors": {"proposal_identity", "schema_version", "schema_hash"},
    }
    for f in ACCEPTANCE_ROWS:
        assert pres[f"acceptance.{f}.other_batches"] == pres["batches_in_base"] - len(
            ACCEPTED
        ), f
        for batch in ACCEPTED:
            row = pres[f"acceptance.{f}.{batch}"]
            before, after = row["rows_before_after"]
            assert before == after > 0, (f, batch)
            assert set(row["fields_differing"]) <= allowed[f], (f, batch, row)
    for anchor in pres["acceptance.touched_anchors"]:
        assert (anchor["schema_version"], anchor["schema_hash"]) == SCHEMA, anchor
    assert pres["file.components.changed"] == sorted("/".join(k) for k in BATCH_OF)
    assert pres["file.components.handling_changes"] == sorted(
        ["/".join(k), "prose_bound", "mixed"] for k in MOVED
    )
    adds: collections.Counter[tuple[str, str]] = collections.Counter()
    for f in CANDIDATE["facts"]:
        adds[(f["record_key"], f["component_key"])] += 1
    kept = pres["file.components.already_mixed_kept_their_facts"]
    assert kept.keys() == {"/".join(k) for k in ALREADY_MIXED}, kept
    for k in ALREADY_MIXED:
        handling, before, after = kept["/".join(k)]
        assert handling == "mixed" and after == before + adds[k] > adds[k], (k, kept)
    assert pres["file.components.structured_kept_handling_and_applicability"] == {
        "/".join(k): ["structured", "structured", True] for k in STRUCTURED
    }
    assert pres["file.components.reasons_kept"] == {
        "/".join(k): v for k, v in REASONS.items()
    }
    before, after = pres["file.components.facts_before_after"]
    assert after == before + EXPECT["facts"]
    qualified = sum(len(q["facts"]) for q in CANDIDATE["fact_qualifiers"])
    before, after = pres["file.components.qualifiers_before_after"]
    assert after == before + qualified, (before, after, qualified)
    claims = pres["file.provenance.added"]
    assert claims >= EXPECT["facts"] + qualified
    before, after = pres["file.provenance.count_before_after"]
    assert after == before + claims and pres["file.provenance.removed"] == 0
    assert (
        pres["file.obligations.changed_records"]
        == pres["file.obligations.expected_changed_records"]
    )
    for f in COLLECTIONS:
        want = {
            "components": [len(BATCH_OF), len(BATCH_OF)],
            "provenance": [0, claims],
        }
        assert pres[f"representation.{f}.removed_added"] == want.get(f, [0, 0]), f
    assert pres["representation.new_family_facts_before"] == 0
    assert pres["representation.new_family_facts_after"] == {
        f: n for f, n in sorted(FAMILIES.items()) if f in NEW
    }
    for family in REUSED:
        before, after = pres["representation.reused_family_facts_before_after"][family]
        assert before > 0 and after == before + FAMILIES[family], (
            family,
            before,
            after,
        )


# ---------------------------------------------------------------------------
# What the recorded facts state, resolved from the preview alone
# ---------------------------------------------------------------------------


def cases(rep: Any) -> dict[str, Any]:
    """Read back from a representation: every component and record a C29 fact
    names exists; each candidate component's handling, families and kept
    reason."""
    comps = {(x.record_key, x.semantic_key) for x in rep.components}
    records = {r.semantic_key for r in rep.records}
    unresolved = []
    for key in BATCH_OF:
        for f in facts_on(rep, key):
            for field, ref in refs(fact_payload(f)):
                if (ref not in comps) if isinstance(ref, tuple) else ref not in records:
                    unresolved.append(["/".join(key), field, ref])
    kinds = {r.semantic_key: r.kind.value for r in rep.records}
    return {
        "unresolved_references": unresolved,
        "handling": sorted({component(rep, k).handling.value for k in BATCH_OF}),
        "not_mixed": {
            "/".join(k): h
            for k in sorted(BATCH_OF)
            if (h := component(rep, k).handling.value) != "mixed"
        },
        "families": {
            "/".join(k): sorted(fact_payload(f)["family"] for f in facts_on(rep, k))
            for k in sorted(BATCH_OF)
        },
        "reasons": {
            "/".join(k): getattr(
                r := component(rep, k).irreducibility_reason_code, "value", r
            )
            for k in sorted(FACT_COMPONENTS)
            if component(rep, k).irreducibility_reason_code is not None
        },
        # Read back through the representation's own scoped lookup.
        "qualifiers_not_resolving_as_stated": [
            ["/".join(k), q["applies_when"]["kind"]]
            for q in CANDIDATE["fact_qualifiers"]
            for k in [(q["record_key"], q["component_key"])]
            for t in q["facts"]
            if component(rep, k).qualifier_for(fact_from_payload(t), q["option_key"])
            != _build_applicability(q["applies_when"], "cases")
        ],
        # ...and in no other scope of its component (direct or another option).
        "qualifiers_resolving_outside_their_scope": [
            ["/".join(k), q["applies_when"]["kind"], scope]
            for q in CANDIDATE["fact_qualifiers"]
            for k in [(q["record_key"], q["component_key"])]
            for t in q["facts"]
            for scope in ["", *(o.semantic_key for o in component(rep, k).options)]
            if scope != q["option_key"]
            and component(rep, k).qualifier_for(fact_from_payload(t), scope) is not None
        ],
        "record_kinds": dict(
            sorted(collections.Counter(kinds[k] for k in TOUCHED_RECORDS).items())
        ),
    }


def assert_cases(found: dict[str, Any]) -> None:
    assert found["unresolved_references"] == [], found["unresolved_references"]
    # Only the structured C27 components gaining facts stay structured.
    assert found["not_mixed"] == {
        "/".join(k): "structured" for k in sorted(STRUCTURED)
    }, found["not_mixed"]
    assert found["qualifiers_not_resolving_as_stated"] == [], found[
        "qualifiers_not_resolving_as_stated"
    ]
    assert found["qualifiers_resolving_outside_their_scope"] == [], found[
        "qualifiers_resolving_outside_their_scope"
    ]
    assert found["reasons"] == {"/".join(k): v for k, v in REASONS.items()}
    want: dict[str, list[str]] = collections.defaultdict(list)
    for f in CANDIDATE["facts"]:
        want[f"{f['record_key']}/{f['component_key']}"].append(f["fact"]["family"])
    for k, fams in want.items():
        assert collections.Counter(fams) <= collections.Counter(found["families"][k])


# ---------------------------------------------------------------------------
# Malformed variants
# ---------------------------------------------------------------------------


def _edit(rep: Any, key: tuple[str, str], fn: Any) -> Any:
    hit = [x for x in rep.components if (x.record_key, x.semantic_key) == key]
    assert len(hit) == 1, key
    return dataclasses.replace(
        rep,
        components=tuple(
            fn(x) if (x.record_key, x.semantic_key) == key else x
            for x in rep.components
        ),
    )


def _swap(key: tuple[str, str], match: Any, fn: Any) -> Any:
    def comp(x: Any) -> Any:
        hit = [f for f in x.facts if match(f)]
        assert len(hit) == 1, key
        return dataclasses.replace(
            x, facts=tuple(fn(f) if f in hit else f for f in x.facts)
        )

    return lambda rep: _edit(rep, key, comp)


def _drop(key: tuple[str, str], match: Any) -> Any:
    def comp(x: Any) -> Any:
        hit = [f for f in x.facts if match(f)]
        assert hit, key
        return dataclasses.replace(x, facts=tuple(f for f in x.facts if f not in hit))

    return lambda rep: _edit(rep, key, comp)


def _add(key: tuple[str, str], fact: Any) -> Any:
    return lambda rep: _edit(
        rep,
        key,
        lambda x: dataclasses.replace(
            x, facts=(*x.facts, fact), handling=ComponentHandling.MIXED
        ),
    )


def _move(src: tuple[str, str], dst: tuple[str, str], fact: Any) -> Any:
    return lambda rep: _add(dst, fact)(_drop(src, lambda f: f == fact)(rep))


def _without_claims(key: tuple[str, str], fact: Any) -> Any:
    """Drop every claim of the one matching fact."""

    def edit(rep: Any) -> Any:
        target = tuple(fact_target_key(*key, fact))
        kept = tuple(x for x in rep.provenance if tuple(x.target_key) != target)
        assert len(kept) < len(rep.provenance)
        return dataclasses.replace(rep, provenance=kept)

    return edit


def _qualifiers(key: tuple[str, str], fn: Any) -> Any:
    """Replace one component's fact qualifiers with ``fn(qualifiers)``."""
    return lambda rep: _edit(
        rep,
        key,
        lambda x: dataclasses.replace(x, fact_qualifiers=tuple(fn(x.fact_qualifiers))),
    )


def _without_qualifier_claims(key: tuple[str, str], target: tuple[str, ...]) -> Any:
    def edit(rep: Any) -> Any:
        kept = tuple(
            x
            for x in rep.provenance
            if not (
                x.target_kind is ProvenanceTargetKind.FACT_QUALIFIER
                and tuple(x.target_key) == target
            )
        )
        assert len(kept) < len(rep.provenance), target
        return dataclasses.replace(rep, provenance=kept)

    return edit


def dropped_qualifier(q: dict[str, Any]) -> Any:
    """A control, not a malformed variant: the qualifier and its claims both
    removed. The component is then C27's again, which native validation
    accepts; ``cases`` (and ``delta_check``) must see it is gone."""
    key = (q["record_key"], q["component_key"])
    targets = set(qualifier_targets(q))
    keys = {t[2] for t in targets}

    def edit(rep: Any) -> Any:
        # The offline draft carries no claims; the preview carries them.
        rep = dataclasses.replace(
            rep,
            provenance=tuple(
                x
                for x in rep.provenance
                if not (
                    x.target_kind is ProvenanceTargetKind.FACT_QUALIFIER
                    and tuple(x.target_key) in targets
                )
            ),
        )
        return _qualifiers(key, lambda qs: [x for x in qs if x.fact_key not in keys])(
            rep
        )

    return edit


def _drop_needle(family: str) -> str:
    return f"requires fact family '{family}', which the component does not carry"


def _first_grant(match: Any) -> tuple[tuple[str, str], Any]:
    row = next(f for f in CANDIDATE["facts"] if match(f["fact"]))
    return (row["record_key"], row["component_key"]), fact_from_payload(row["fact"])


def _grant_swap(match: Any, **edit: Any) -> Any:
    key, fact = _first_grant(match)
    return _swap(
        key, lambda g, fact=fact: g == fact, lambda g: dataclasses.replace(g, **edit)
    )


def sense_variants() -> dict[str, tuple[Any, str, bool]]:
    """Schema 41's sense rules, each on a real grant of the preview (the senses
    lane's malformed set, ``tests/test_schema41.py``), plus a printed exception
    lost and a grant moved to another stat block. A non-bool flag and an
    unprinted sense cannot be decoded at all: ``payload_refusals``."""
    only_dv = "only a Darkvision grant is unimpeded by magical Darkness"
    out: dict[str, tuple[Any, str, bool]] = {}
    for sense in ("blindsight", "truesight", "tremorsense"):
        out[f"unimpeded_on_{sense}"] = (
            _grant_swap(
                lambda p, s=sense: p["sense"] == s,
                unimpeded_by_magical_darkness=True,
            ),
            only_dv,
            True,
        )
    plain_dv = lambda p: p["sense"] == "darkvision"  # noqa: E731
    out["unimpeded_on_a_removal"] = (
        _grant_swap(
            plain_dv,
            can_perceive=False,
            range_feet=None,
            unimpeded_by_magical_darkness=True,
        ),
        only_dv,
        True,
    )
    out["removal_carrying_a_range"] = (
        _grant_swap(plain_dv, can_perceive=False),
        "a removed capability carries a range",
        True,
    )
    out["zero_range"] = (
        _grant_swap(plain_dv, range_feet=0),
        "sense range 0 is not a distance",
        True,
    )
    # The flag is in the fact key: losing it leaves the printed fact's claim
    # pointing at nothing.
    out["printed_exception_lost"] = (
        _grant_swap(
            lambda p: bool(p.get("unimpeded_by_magical_darkness")),
            unimpeded_by_magical_darkness=False,
        ),
        "claim for an undeclared element",
        False,
    )
    src, fact = _first_grant(plain_dv)
    dst = next(
        (f["record_key"], f["component_key"])
        for f in CANDIDATE["facts"]
        if (f["record_key"], f["component_key"]) != src
        and f["fact"]["sense"] != "darkvision"
    )
    out["grant_moved_to_another_stat_block"] = (
        _move(src, dst, fact),
        f"fact {list(fact_target_key(*dst, fact))}: no provenance",
        False,
    )
    return out


def payload_refusals() -> dict[str, bool]:
    """Payloads schema 41 refuses at decode (never a fact to validate)."""
    row = next(f["fact"] for f in CANDIDATE["facts"])
    bad = {
        "unimpeded_not_a_bool": {**row, "unimpeded_by_magical_darkness": "yes"},
        "unprinted_sense": {**row, "sense": "telepathy"},
        "sense_in_another_case": {**row, "sense": row["sense"].title()},
        "passive_perception_typed": {**row, "passive_perception": 12},
        "range_missing": {k: v for k, v in row.items() if k != "range_feet"},
    }
    out = {}
    for name, payload in bad.items():
        try:
            fact_from_payload(payload)
        except MalformedFactPayloadError:
            out[name] = True
        else:
            out[name] = False
    return out


def family_targets(rep: Any, key: tuple[str, str], family: str) -> set[tuple[str, ...]]:
    x = component(rep, key)
    owned = [("", f) for f in x.facts] + [
        (o.semantic_key, f) for o in x.options for f in o.facts
    ]
    return {
        tuple(fact_target_key(*key, f, opt))
        for opt, f in owned
        if fact_payload(f)["family"] == family
    }


def drop_controls() -> dict[str, tuple[tuple[str, str], str, Any]]:
    """Name -> (component, family, which facts to drop). Per touched batch: a
    single-grant stat block's grant, each grant of a two-grant stat block in
    turn, and both of them. A bounded set (C28 spent ~35 s per native variant): every
    grant is checked exactly by ``delta_check.py`` instead."""
    grants: dict[tuple[str, str], list[Any]] = collections.defaultdict(list)
    for f in CANDIDATE["facts"]:
        grants[(f["record_key"], f["component_key"])].append(f["fact"])
    out: dict[str, tuple[tuple[str, str], str, Any]] = {}
    for batch in sorted(set(BATCH_OF.values())):
        mine = [k for k in sorted(BATCH_OF) if BATCH_OF[k] == batch]
        one = next((k for k in mine if len(grants[k]) == 1), None)
        two = next((k for k in mine if len(grants[k]) == 2), None)
        if one:
            gone = fact_from_payload(grants[one][0])
            out[f"{batch}:single_grant_dropped"] = (
                one,
                "sensory_capability",
                lambda f, g=gone: f == g,
            )
        if two:
            # Each grant of the pair in turn: either alone is the exact list.
            for kind, i in (("one_of_two", 0), ("other_of_two", 1)):
                gone = fact_from_payload(grants[two][i])
                out[f"{batch}:{kind}_grants_dropped"] = (
                    two,
                    "sensory_capability",
                    lambda f, g=gone: f == g,
                )
            out[f"{batch}:both_grants_dropped"] = (
                two,
                "sensory_capability",
                lambda f: fact_payload(f)["family"] == "sensory_capability",
            )
    return out


def expected_findings(
    candidate: Any, bad: Any, key: tuple[str, str], family: str, dropped: list[Any]
) -> list[str]:
    """What native validation must state for *bad*, exactly (ported from
    ``native-c28/verify_c28_report.py``): one dangling claim per dropped fact,
    then each expected rule of the family on the component, in validation's
    own two wordings."""
    found = [
        f"provenance {ProvenanceTargetKind.FACT.value}"
        f"{list(fact_target_key(*key, f))}: claim for an undeclared element"
        for f in dropped
    ]
    keys = family_targets(bad, key, family)
    claimed = {
        x.span_id
        for x in bad.provenance
        if x.target_kind is ProvenanceTargetKind.FACT and tuple(x.target_key) in keys
    }
    for unit in candidate.review_units:
        for rule in unit.expected_rules:
            if (rule.record_key, rule.component_key, rule.fact_family) != (
                *key,
                family,
            ):
                continue
            tag = f"review unit {unit.unit_id}: expected rule {key[0]}/{key[1]}"
            if not keys:
                found.append(f"{tag} {_drop_needle(family)}")
            elif unread := sorted(set(rule.source_span_ids) - claimed):
                found.append(
                    f"{tag} requires fact family {family!r} read from {unread}, and "
                    "the component carries no fact of that family read from there"
                )
    return sorted(found)


def _ref_paths(x: Any, path: tuple[str | int, ...] = ()) -> list[tuple[str | int, ...]]:
    """Paths (keys and list indexes) to every component reference in a
    payload nested below its top-level field."""
    if isinstance(x, dict):
        if set(x) == {"record_key", "component_key"}:
            return [path] if len(path) > 1 else []
        return [p for k, v in x.items() for p in _ref_paths(v, (*path, k))]
    if isinstance(x, list):
        return [p for i, v in enumerate(x) for p in _ref_paths(v, (*path, i))]
    return []


#: Separates a needle's parts; each must appear in one finding, in order.
PART = " … "


def _holds(finding: str, needle: str) -> bool:
    at = 0
    for part in needle.split(PART):
        at = finding.find(part, at)
        if at < 0:
            return False
        at += len(part)
    return True


def _broken(ref: Any) -> Any:
    return dataclasses.replace(ref, component_key=ref.component_key + "_absent")


def malformed() -> dict[str, tuple[Any, str, bool]]:
    """Name -> (editor, needle, offline). Native validation must refuse each
    with a finding holding the needle ("" is any finding). ``offline``: the
    feature-effect validation alone (no corpus) is expected to refuse it."""
    out: dict[str, tuple[Any, str, bool]] = {}
    first: dict[str, dict[str, Any]] = {}
    for f in CANDIDATE["facts"]:
        first.setdefault(f["fact"]["family"], f)
    for family, row in sorted(first.items()):
        key = (row["record_key"], row["component_key"])
        fact = fact_from_payload(row["fact"])
        if family in NEW:
            label = (
                "rest_benefit sits only on"
                if family == "rest_benefit"
                else (f"{family} sits only on")
            )
            out[f"{family}_on_a_creature"] = (_move(key, CREATURE, fact), label, True)
        # C29: no ``{family}_dropped`` needle here. A component holding two
        # grants still carries the family when one is dropped, so the needle
        # cannot hold; the drops are ``drop_controls``, judged on their exact
        # findings.
        claimed = list(fact_target_key(*key, fact))
        out[f"{family}_without_claims"] = (
            _without_claims(key, fact),
            f"fact {claimed}: no provenance to a 5c leaf subspan",
            False,
        )
    out.update(sense_variants())
    # Every component a schema-41 field names, broken one at a time (an
    # accepted field such as feature_uses.count_from keeps its accepted check).
    widened = CANDIDATE["schema_delta"]["new_fields_on_accepted_families"]
    for f in CANDIDATE["facts"]:
        key = (f["record_key"], f["component_key"])
        fact = fact_from_payload(f["fact"])
        family = f["fact"]["family"]
        for name in [x.name for x in dataclasses.fields(fact)]:
            if family not in NEW and name not in widened.get(family, []):
                continue
            value = getattr(fact, name)
            needle = ""
            edit: dict[str, object]
            named_ = name in RECORD_FIELDS | FAMILY_RECORD_FIELDS.get(family, set())
            label = RECORD_FIELD_LABEL.get((family, name), name)
            if named_ and isinstance(value, str):
                edit = {name: value + "_absent"}
                field = name
                needle = f"{family}.{label} names {value}_absent"
            elif named_ and isinstance(value, tuple) and value:
                edit = {name: (value[0] + "_absent", *value[1:])}
                field = name
                needle = f"{family}.{label} names {value[0]}_absent"
            elif named_:
                continue  # None/empty: no record named here (Rope's burst check)
            elif isinstance(value, ComponentReference):
                edit = {name: _broken(value)}
                field = name
                # Named as "family.field names …" or, for an equipment
                # reference (gear_rule.holds_item), "family names …".
                broken = _broken(value)
                needle = (
                    f"{family}{PART}names {broken.record_key}/{broken.component_key}"
                )
            elif dataclasses.is_dataclass(value) and not isinstance(value, type):
                inner = [
                    x.name
                    for x in dataclasses.fields(value)
                    if isinstance(getattr(value, x.name), ComponentReference)
                ]
                if not inner:
                    continue
                edit = {
                    name: dataclasses.replace(
                        value, **{inner[0]: _broken(getattr(value, inner[0]))}
                    )
                }
                field = f"{name}.{inner[0]}"
                # The finding names the field (ancestry_benefit.chosen, or the
                # inner one: hit_damage_reduction_reaction.redirect.cost_uses_of),
                # then the broken reference itself.
                broken = _broken(getattr(value, inner[0]))
                needle = (
                    f"{family}.{name}{PART}names "
                    f"{broken.record_key}/{broken.component_key}"
                )
            else:
                continue
            tag = f"{'/'.join(key)}:{family}.{field}_broken"
            if tag in out:
                continue
            out[tag] = (
                _swap(
                    key,
                    lambda g, fact=fact: g == fact,
                    lambda g, e=edit: dataclasses.replace(g, **e),
                ),
                needle or f"{family}.{field} names",
                True,
            )
    # References nested in lists or deeper (starting_equipment
    # options[].items[].any_of[], each redirect.*_of): the first at each path.
    for f in CANDIDATE["facts"]:
        key = (f["record_key"], f["component_key"])
        family = f["fact"]["family"]
        for path in _ref_paths(f["fact"]):
            label = ".".join("[]" if isinstance(p, int) else p for p in path)
            label = label.replace(".[]", "[]")
            tag = f"{'/'.join(key)}:{family}.{label}_broken"
            if tag in out:
                continue
            payload = copy.deepcopy(f["fact"])
            ref = functools.reduce(operator.getitem, path, payload)
            ref["component_key"] += "_absent"
            old, new = fact_from_payload(f["fact"]), fact_from_payload(payload)
            out[tag] = (
                _swap(key, lambda g, old=old: g == old, lambda g, new=new: new),
                f"names {ref['record_key']}/{ref['component_key']}",
                True,
            )
    # Increment 11 relations: a pack item that is no equipment, and a magical
    # label for a family its component does not hold.
    for f in CANDIDATE["facts"]:
        key = (f["record_key"], f["component_key"])
        family = f["fact"]["family"]
        payload = copy.deepcopy(f["fact"])
        if family == "pack_contents":
            tag = f"{'/'.join(key)}:pack_contents.contents[].component_not_equipment"
            payload["contents"][0]["component"] = dict(
                zip(("record_key", "component_key"), CREATURE, strict=True)
            )
            needle = f"names {'/'.join(CREATURE)}, no equipment component"
        elif family == "magical_effect":
            tag = f"{'/'.join(key)}:magical_effect.of_family_not_beside"
            payload["of_family"] = "pack_contents"
            needle = "labels pack_contents magical, which this component does not hold"
        else:
            continue
        if tag in out:
            continue
        old, new = fact_from_payload(f["fact"]), fact_from_payload(payload)
        out[tag] = (
            _swap(key, lambda g, old=old: g == old, lambda g, new=new: new),
            needle,
            True,
        )
    # Each qualifier entry, on its first named fact: each way it can be
    # dishonest. Missing or dangling provenance needs the corpus; a dangling or
    # duplicated qualifier is judged by the component validator alone.
    for q in CANDIDATE["fact_qualifiers"]:
        key = (q["record_key"], q["component_key"])
        target = qualifier_targets(q)[0]
        fk = target[2]
        tag = f"{'/'.join(key)}:{q['applies_when']['kind']}"
        if tag + ".qualifier_without_claims" in out:
            tag += f":{fk}"
        out[tag + ".qualifier_without_claims"] = (
            _without_qualifier_claims(key, target),
            f"fact_qualifier {list(target)}: no provenance",
            False,
        )
        out[tag + ".claims_without_qualifier"] = (
            _qualifiers(key, lambda qs, fk=fk: [x for x in qs if x.fact_key != fk]),
            "claim for an undeclared element",
            False,
        )
        out[tag + ".qualifier_names_an_absent_fact"] = (
            _qualifiers(
                key,
                lambda qs, fk=fk: [
                    dataclasses.replace(x, fact_key="0" * 16) if x.fact_key == fk else x
                    for x in qs
                ],
            ),
            "names a fact this scope does not hold",
            True,
        )
        if q["option_key"]:  # moved out of its option, to the direct scope
            out[tag + ".qualifier_rescoped"] = (
                _qualifiers(
                    key,
                    lambda qs, fk=fk: [
                        dataclasses.replace(x, option_key="") if x.fact_key == fk else x
                        for x in qs
                    ],
                ),
                "names a fact this scope does not hold",
                True,
            )
        out[tag + ".qualifier_duplicated"] = (
            _qualifiers(
                key, lambda qs, fk=fk: [*qs, *(x for x in qs if x.fact_key == fk)]
            ),
            "duplicate qualifier for one scoped fact",
            True,
        )
    return out


def with_candidate(rep: Any, quals: list[dict[str, Any]]) -> Any:
    """Offline: base + candidate facts and fact qualifiers on their components
    (no claims)."""
    add: dict[tuple[str, str], list[Any]] = collections.defaultdict(list)
    for f in CANDIDATE["facts"]:
        add[(f["record_key"], f["component_key"])].append(fact_from_payload(f["fact"]))
    qadd: dict[tuple[str, str], list[Any]] = collections.defaultdict(list)
    for q in quals:
        qadd[q["key"]].append(q["qualifier"])
    comps = []
    for x in rep.components:
        key = (x.record_key, x.semantic_key)
        if key in add:
            handling = x.handling if key in STRUCTURED else ComponentHandling.MIXED
            x = dataclasses.replace(x, facts=(*x.facts, *add[key]), handling=handling)
        if key in qadd:
            x = dataclasses.replace(x, fact_qualifiers=(*x.fact_qualifiers, *qadd[key]))
        comps.append(x)
    return dataclasses.replace(rep, components=tuple(comps))


def offline_findings(rep: Any) -> list[str]:
    """What validation can judge without the corpus."""
    return [*_validate_feature_effects(rep), *_validate_components(rep)]


def schema_refusals(rep: Any) -> dict[str, Any]:
    """Under schema 40, exactly the facts needing 41 are refused: the new
    families, and reused facts using a widened field or a new member. Every
    fact the base holds is admitted under 40 and 41."""
    delta = CANDIDATE["schema_delta"]
    widened = delta["new_fields_on_accepted_families"]
    # Applicability kinds sit only in qualifiers (checked below); matched
    # against facts they collide with other vocabularies (skill "perception").
    members = {
        m
        for vocab, ms in delta["new_vocabulary_members"].items()
        if vocab != "ApplicabilityKind"
        for m in ms
    }

    def strings(x: Any) -> list[str]:
        if isinstance(x, dict):
            return [s for v in x.values() for s in strings(v)]
        if isinstance(x, list):
            return [s for v in x for s in strings(v)]
        return [x] if isinstance(x, str) else []

    def needs_41(p: dict[str, Any]) -> bool:
        return (
            p["family"] in NEW
            or any(p.get(x) not in (None, [], {}) for x in widened.get(p["family"], []))
            or any(s in members for s in strings(p))
        )

    mismatch = []
    for f in CANDIDATE["facts"]:
        fact = fact_from_payload(f["fact"])
        refused = bool(post_schema_3_violations(fact, BASE_SCHEMA[0]))
        if refused != needs_41(f["fact"]) or post_schema_3_violations(fact, SCHEMA[0]):
            mismatch.append([f["record_key"], f["component_key"], f["fact"]["family"]])
    base_facts = [f for x in rep.components for f in x.all_facts()]
    # C29 states no qualifier (bind_candidate); kept for the base check.
    q_mismatch = [
        [q["record_key"], q["component_key"], q["applies_when"]["kind"]]
        for q in CANDIDATE["fact_qualifiers"]
        for a in [_build_applicability(q["applies_when"], "schema")]
        if not post_schema_3_violations(a, BASE_SCHEMA[0])
        or post_schema_3_violations(a, SCHEMA[0])
    ]
    base_qualifiers = [
        q.applies_when for x in rep.components for q in x.fact_qualifiers
    ]
    return {
        "candidate_facts_needing_41": sum(
            needs_41(f["fact"]) for f in CANDIDATE["facts"]
        ),
        "facts_refused_under_40_iff_they_need_41_and_admitted_under_41": mismatch,
        "qualifiers_refused_under_40_and_admitted_under_41": q_mismatch == [],
        "qualifiers_not_so": q_mismatch,
        "every_base_qualifier_admitted_under_40_and_41": not any(
            post_schema_3_violations(a, v)
            for a in base_qualifiers
            for v in (BASE_SCHEMA[0], SCHEMA[0])
        ),
        "base_facts": len(base_facts),
        "every_base_fact_admitted_under_40_and_41": not any(
            post_schema_3_violations(f, v)
            for f in base_facts
            for v in (BASE_SCHEMA[0], SCHEMA[0])
        ),
        "base_legal_under_40_and_41": not (
            schema_binding_violations(rep, BASE_SCHEMA)
            or schema_binding_violations(rep, SCHEMA)
        ),
    }


def assert_refusals(s: dict[str, Any]) -> None:
    assert s["facts_refused_under_40_iff_they_need_41_and_admitted_under_41"] == []
    assert s["qualifiers_refused_under_40_and_admitted_under_41"], s[
        "qualifiers_not_so"
    ]
    assert s["every_base_qualifier_admitted_under_40_and_41"]
    assert s["every_base_fact_admitted_under_40_and_41"]
    assert s["base_legal_under_40_and_41"]
    assert s["candidate_facts_needing_41"] == NEEDING_41, s[
        "candidate_facts_needing_41"
    ]


def dropped_controls(rep: Any) -> dict[str, Any]:
    """Each qualifier dropped with its claims: ``cases`` must name it."""
    out = {}
    for q in CANDIDATE["fact_qualifiers"]:
        found = cases(dropped_qualifier(q)(rep))["qualifiers_not_resolving_as_stated"]
        out[f"{q['record_key']}/{q['component_key']}:{q['applies_when']['kind']}"] = (
            len(found) == len(q["facts"])
        )
    return out


def offline_validation(rep: Any, quals: list[dict[str, Any]]) -> dict[str, Any]:
    """Feature-effect and component validation (no corpus) of base +
    candidate, and of each malformed variant they alone can judge."""
    draft = with_candidate(rep, quals)
    refused = {}
    for name, (editor, needle, offline) in malformed().items():
        if offline:
            found = offline_findings(editor(draft))
            refused[name] = [x for x in found if _holds(x, needle)][:2]
    # The patched oracle serializer and loader carry every new fact and
    # qualifier field (schema-40 applicability included) unchanged.
    lifted = load_accepted_inputs(SUCCESSOR)
    payload = oracle_payload(dataclasses.replace(lifted.oracle, representation=draft))
    back = _representation(json.loads(json.dumps(payload["representation"])))
    again = oracle_payload(dataclasses.replace(lifted.oracle, representation=back))
    serialized = {
        (x["record_key"], x["semantic_key"]): x
        for x in payload["representation"]["components"]  # type: ignore[index]
    }
    return {
        "oracle_round_trip_of_base_plus_candidate": again == payload,
        "every_qualifier_serialized_as_stated": all(
            qualifier_payload(q) in serialized[q["key"]]["fact_qualifiers"]
            for q in quals
        ),
        "every_fact_serialized_as_stated": all(
            f["fact"] in serialized[(f["record_key"], f["component_key"])]["facts"]
            for f in CANDIDATE["facts"]
        ),
        "base_findings": offline_findings(rep)[:5],
        "base_plus_candidate_findings": offline_findings(draft)[:5],
        "variants_refused_for_their_reason": refused,
        "variants_not_refused": sorted(k for k, v in refused.items() if not v),
        "dropped_qualifier_controls_seen": dropped_controls(draft),
        "cases": cases(draft),
    }


# ---------------------------------------------------------------------------
# Native proofs
# ---------------------------------------------------------------------------


def native(preview: AcceptedInputs, lifted: AcceptedInputs) -> dict[str, Any]:
    """Validate, stage (persist), reconstruct and gate, in a private store."""
    out: dict[str, Any] = {}
    with c.private_store() as db:
        engine = create_engine(f"sqlite:///{db}")
        try:
            Base.metadata.create_all(engine)
            with create_session_factory(engine)() as s:
                b = preview.oracle.binding
                corpus = load_bound_corpus(s, b.package_uuid, b.release_version)
                candidate = candidate_from_accepted_inputs(preview)
                out["validate_candidate_findings"] = list(
                    validate_candidate(candidate, corpus)
                )
                refused = {}
                for name, (editor, needle, _) in malformed().items():
                    bad = dataclasses.replace(
                        candidate, representation=editor(candidate.representation)
                    )
                    found = list(validate_candidate(bad, corpus))
                    refused[name] = {
                        "findings": len(found),
                        "refused_for": [x for x in found if _holds(x, needle)][:3],
                    }
                    print("control", name, len(found), flush=True)
                out["malformed_variants"] = refused
                # Native validation cannot see a dropped qualifier (the
                # component is C27's again); the read-back must.
                dropped = {}
                for i, q in enumerate(CANDIDATE["fact_qualifiers"]):
                    rep = dropped_qualifier(q)(candidate.representation)
                    bad = dataclasses.replace(candidate, representation=rep)
                    gone = cases(rep)["qualifiers_not_resolving_as_stated"]
                    dropped[f"{i}:{q['record_key']}/{q['component_key']}"] = {
                        "native_findings": len(list(validate_candidate(bad, corpus))),
                        "seen_by_cases": len(gone) == len(q["facts"]),
                    }
                out["dropped_qualifier_controls"] = dropped
                # C29: each drop judged on native validation's exact findings.
                drops = {}
                for name, (key, family, match) in drop_controls().items():
                    rep = candidate.representation
                    gone = [f for f in component(rep, key).all_facts() if match(f)]
                    bad = dataclasses.replace(
                        candidate, representation=_drop(key, match)(rep)
                    )
                    found = sorted(validate_candidate(bad, corpus))
                    drops[name] = {
                        "component": "/".join(key),
                        "facts_dropped": len(gone),
                        "family_facts_left": len(
                            family_targets(bad.representation, key, family)
                        ),
                        "findings": found,
                        "expected": expected_findings(
                            candidate, bad.representation, key, family, gone
                        ),
                        "family_missing_needle_held": any(
                            _holds(x, _drop_needle(family)) for x in found
                        ),
                    }
                    print("drop", name, len(found), flush=True)
                out["drop_controls"] = drops
                out["payload_refusals"] = payload_refusals()
                out["schema_refusals"] = schema_refusals(lifted.oracle.representation)
                out["cases"] = cases(candidate.representation)
                ids = {}
                for tag, x in (("preview", preview), ("base_lifted", lifted)):
                    identified = identify_projection(candidate_from_accepted_inputs(x))
                    persist_draft(s, identified, now=SIMULATED_AT)
                    s.commit()
                    rebuilt = reconstruct_candidate(s, identified.projection_uuid)
                    out[f"{tag}_reconstruction_clean"] = (
                        verify_reconstruction(s, identified) == ()
                        and projection_payload(rebuilt)
                        == projection_payload(identified.candidate)
                        and identify_projection(rebuilt).projection_uuid
                        == identified.projection_uuid
                    )
                    record_persisted_state_digest(s, identified.projection_uuid)
                    s.commit()
                    ids[tag] = identified
                own = run_publication_gate(
                    s, ids["preview"].projection_uuid, preview.oracle
                )
                cross = run_publication_gate(
                    s, ids["base_lifted"].projection_uuid, preview.oracle
                )
                back = run_publication_gate(
                    s, ids["preview"].projection_uuid, lifted.oracle
                )
                still = run_publication_gate(
                    s, ids["base_lifted"].projection_uuid, lifted.oracle
                )
                out.update(
                    projection=str(ids["preview"].projection_uuid),
                    payload_hash=ids["preview"].payload_hash,
                    base_lifted_projection=str(ids["base_lifted"].projection_uuid),
                    base_lifted_payload_hash=ids["base_lifted"].payload_hash,
                    own_gate_passed=own.passed and not own.failures,
                    own_gate_failures=[f.detail for f in own.failures][:5],
                    base_lifted_refused_against_preview=not cross.passed,
                    preview_refused_against_base_lifted=not back.passed,
                    base_lifted_own_gate_passes=still.passed and not still.failures,
                )
        finally:
            engine.dispose()
    return out


def assert_native(nat: dict[str, Any]) -> None:
    assert not nat["validate_candidate_findings"], nat["validate_candidate_findings"][
        :5
    ]
    assert set(nat["malformed_variants"]) == set(malformed())
    assert all(v["refused_for"] for v in nat["malformed_variants"].values()), {
        k: v for k, v in nat["malformed_variants"].items() if not v["refused_for"]
    }
    assert all(v["seen_by_cases"] for v in nat["dropped_qualifier_controls"].values())
    for name, d in nat["drop_controls"].items():
        # Exactly the dangling claims and the rule findings it must cause; the
        # family-missing wording only when no grant of the family is left. With
        # the family gone, validation may repeat a finding (C28's supplement:
        # whole-family drops repeated rule findings), so compare as sets there;
        # one of two grants dropped is compared as an exact list.
        if d["family_facts_left"]:
            assert d["findings"] == d["expected"], (name, d)
        else:
            assert set(d["findings"]) == set(d["expected"]), (name, d)
        assert d["family_missing_needle_held"] == (d["family_facts_left"] == 0), name
    kinds = {n.split(":")[1] for n in nat["drop_controls"]}
    assert kinds == {
        "single_grant_dropped",
        "one_of_two_grants_dropped",
        "other_of_two_grants_dropped",
        "both_grants_dropped",
    }, kinds
    assert all(nat["payload_refusals"].values()), nat["payload_refusals"]
    assert_refusals(nat["schema_refusals"])
    assert_cases(nat["cases"])
    assert (
        nat["preview_reconstruction_clean"] and nat["base_lifted_reconstruction_clean"]
    )
    assert nat["own_gate_passed"] and nat["base_lifted_own_gate_passes"]
    assert nat["base_lifted_refused_against_preview"]
    assert nat["preview_refused_against_base_lifted"]
    assert len({nat["projection"], nat["base_lifted_projection"], BASE_PROJECTION}) == 3


def older_schemas(
    base: AcceptedInputs, accepted: dict[str, MechanicalProposal]
) -> tuple[AcceptedInputs, dict[str, Any]]:
    """Everything accepted under an earlier schema reads unchanged under 41."""
    proof = verify_lift(lift_for(BASE_SCHEMA, SCHEMA), base.oracle.representation)
    lifted, records = lift_accepted_inputs(base, SCHEMA)
    anchors = sorted({(a.schema_version, a.schema_hash) for a in base.schema_anchors})
    return lifted, {
        "verify_lift": {
            "lift_id": proof.lift_id,
            "from": [proof.from_version, proof.from_hash],
            "to": [proof.to_version, proof.to_hash],
            "verified_collections": list(proof.verified_collections),
        },
        "base_lift_ids": [r.lift_id for r in records],
        "base_lifted_representation_unchanged": all(
            getattr(lifted.oracle.representation, f)
            == getattr(base.oracle.representation, f)
            for f in COLLECTIONS
        ),
        "base_as_committed_is_legal_under_40_and_under_41": not (
            schema_binding_violations(base.oracle.representation, BASE_SCHEMA)
            or schema_binding_violations(base.oracle.representation, SCHEMA)
        ),
        "anchored_schemas_and_their_lift_paths_to_41": {
            version: [step.lift_id for step in lift_path((version, digest), SCHEMA)]
            for version, digest in anchors
        },
        "accepted_proposals_declared_schema": {
            b: p.schema_version for b, p in accepted.items()
        },
    }


def assert_older(older: dict[str, Any], accepted: dict[str, Any]) -> None:
    assert older["verify_lift"]["lift_id"] == LIFT_ID
    assert older["verify_lift"]["verified_collections"] == sorted(COLLECTIONS)
    assert older["base_lift_ids"] == [LIFT_ID]
    assert older["base_lifted_representation_unchanged"]
    assert older["base_as_committed_is_legal_under_40_and_under_41"]
    paths = older["anchored_schemas_and_their_lift_paths_to_41"]
    assert all(p and p[-1] == LIFT_ID for p in paths.values()), paths
    declared = {**ACCEPTED, **CONTROL}
    assert older["accepted_proposals_declared_schema"] == {
        b: declared[b][2] for b in accepted
    }


def oracle_files() -> dict[str, str]:
    return {
        p.name: sha(p.read_bytes()) for p in sorted(COMMITTED_ORACLE_DIR.glob("*.json"))
    }


def readers(old: Any, new: Any, facts: list[Any]) -> dict[str, Any]:
    """The delivered readers of the touched records pick facts by type, so the
    inputs they can see are compared directly: every fact on every component
    of the touched records and the named siblings' records, the candidate's
    own removed from the preview."""
    added = collections.Counter(
        (f"{r['key'][0]}/{r['key'][1]}", canon(r["payload"])) for r in facts
    )

    def visible(index: Any) -> collections.Counter[tuple[str, str]]:
        seen: collections.Counter[tuple[str, str]] = collections.Counter()
        for key in sorted({*TOUCHED_RECORDS, *(k[0] for k in SIBLINGS)}):
            record = index.records.get(key)
            assert record is not None, key
            for comp in record.components:
                for f in comp.facts:
                    seen[
                        (f"{key}/{comp.semantic_key}", canon(fact_payload(f.fact)))
                    ] += 1
        return seen

    return {
        "every_other_fact_on_the_touched_records_identical": visible(old)
        == visible(new) - added
        and visible(new) == visible(old) + added,
        "facts_seen_before_after": [
            sum(visible(old).values()),
            sum(visible(new).values()),
        ],
    }


def selection(preview: AcceptedInputs, facts: list[Any]) -> dict[str, Any]:
    """Recorded C28 is still the selected, certified successor under the
    schema-41 build, what the delivered readers see, and what a recording of
    this preview would recertify."""
    sys.path.insert(0, str(REPO))
    from afterworlds.models.rules_package import RulesPackageBinding
    from afterworlds.pipeline.rpg.capability import (
        CERTIFIED_RELEASE,
        MANIFEST,
        AdjudicationRefusal,
        CapabilityStatus,
        Operation,
        _governing,
        certify,
    )
    from afterworlds.services.dnd5e_state.authority import (
        AuthorityIndex,
        component_schema_id,
    )
    from afterworlds.services.rules_authority.application import apply_override_set
    from afterworlds.services.rules_authority.override_set import (
        EMPTY_OVERRIDE_SET_UUID,
        EffectiveOverrideSet,
    )
    from tests.services.dnd5e_state.builders import index_for, s1_entry

    package, release = str(CERTIFIED_RELEASE[0]), CERTIFIED_RELEASE[1]
    selected = committed_inputs_for(package, release)
    assert selected is not None
    base_sha = sha(SUCCESSOR.read_bytes())
    out: dict[str, Any] = {
        "selected_is_recorded_c28_byte_for_byte": serialize_accepted_inputs(selected)
        == SUCCESSOR.read_bytes(),
        "selected_declares_schema_40_under_the_schema_41_build": (
            selected.oracle.schema_version,
            selected.oracle.schema_hash,
        )
        == BASE_SCHEMA,
        "selected_oracle_identity": oracle_identity(selected.oracle),
        "c28_not_superseded": base_sha not in SUPERSEDED_ORACLE_SHA256,
        "c28_is_the_only_unsuperseded_claimant": [
            n
            for n, d in oracle_files().items()
            if d not in SUPERSEDED_ORACLE_SHA256
            and json.loads((COMMITTED_ORACLE_DIR / n).read_bytes())["release_binding"][
                "release_version"
            ]
            == release
        ]
        == [SUCCESSOR.name],
        "preview_not_in_committed_oracles": not PREVIEW.resolve().is_relative_to(
            COMMITTED_ORACLE_DIR.resolve()
        )
        and not any("c29" in n.lower() for n in oracle_files()),
        "certified_release": [str(x) for x in CERTIFIED_RELEASE],
        "selector_files_sha256": {
            f: sha((SANDBOX / f).read_bytes()) for f in SELECTOR_FILES
        },
    }
    for tag, inputs in (("base", selected), ("preview", preview)):
        cand = candidate_from_accepted_inputs(inputs)
        projection = identify_projection(cand).projection_uuid
        binding = RulesPackageBinding(
            package_uuid=UUID(package),
            release_version=release,
            mechanical_projection_uuid=UUID(projection),
            override_set_uuid=UUID(EMPTY_OVERRIDE_SET_UUID),
        )
        leaves = {sp.leaf_id: i for i, sp in enumerate(cand.classification.spans)}
        index = AuthorityIndex.from_authority(
            apply_override_set(
                cand,
                EffectiveOverrideSet(package, release, ()),
                binding,
                leaf_order=leaves,
            )
        )
        results = {}
        for operation, capability in MANIFEST.items():
            if capability.status is not CapabilityStatus.EXECUTABLE:
                continue
            try:
                certify(operation, index)
                results[operation.value] = "certified"
            except AdjudicationRefusal as exc:
                results[operation.value] = exc.kind.value
        out[tag] = {
            "projection": str(projection),
            "equals_certified_release": UUID(projection) == CERTIFIED_RELEASE[2],
            "certify": dict(sorted(results.items())),
        }
    old, new = index_for(selected), index_for(preview)
    out["readers"] = readers(old, new, facts)
    old_s1 = index_for(selected, (s1_entry(),))
    new_s1 = index_for(preview, (s1_entry(),))

    def entries(index: Any, operation: Any) -> list[list[str]]:
        found = []
        for rk, ck in _governing(index, operation):
            comp = index.component(rk, ck)
            assert comp is not None, (rk, ck)
            found.append([rk, ck, component_schema_id(comp)])
        return sorted(found)

    gov: dict[str, Any] = {}
    for operation, capability in MANIFEST.items():
        if capability.status is not CapabilityStatus.EXECUTABLE:
            continue
        s1 = operation is Operation.CONTEST
        a = entries(old_s1 if s1 else old, operation)
        b = entries(new_s1 if s1 else new, operation)
        fp = hashlib.sha256(json.dumps(b, separators=(",", ":")).encode()).hexdigest()
        gov[operation.value] = {
            "governing_set_unchanged": a == b,
            "preview_fingerprint_equals_manifest": fp == capability.fingerprint,
            "changed": sorted("/".join(r[:2]) for r in b if r not in a),
        }
    # Reported, not asserted: a recording must recompute this on its own head.
    out["governing_components"] = dict(sorted(gov.items()))
    out["governing_sets_moved"] = sorted(
        k for k, v in gov.items() if not v["governing_set_unchanged"]
    )
    out["fingerprints_moved"] = sorted(
        k for k, v in gov.items() if not v["preview_fingerprint_equals_manifest"]
    )
    out["records_with_changed_components"] = sorted(
        k
        for k, r in new.records.items()
        if any(
            (x := old.component(k, comp.semantic_key)) is None
            or component_schema_id(x) != component_schema_id(comp)
            for comp in r.components
        )
    )
    out["qualifiers_unchanged_on_every_record"] = qualifier_set(old) == (
        qualifier_set(new)
    )
    out["qualifiers_before_after"] = [len(qualifier_set(x)) for x in (old, new)]
    out["applicability_unchanged_on_every_component_and_option"] = applicability_map(
        old
    ) == applicability_map(new)
    return out


def qualifier_set(index: Any) -> set[tuple[str, ...]]:
    """Every (record, component, fact key, option, applicability) a release's
    effective records qualify (ported from ``verify_c28_report.py``)."""
    out: set[tuple[str, ...]] = set()
    for rk, r in index.records.items():
        for comp in r.components:
            scoped = [("", f) for f in comp.facts] + [
                (o.semantic_key, f) for o in comp.options for f in o.facts
            ]
            for opt, f in scoped:
                if f.qualifier is not None:
                    aw = canon(applicability_payload(f.qualifier.applies_when))
                    out.add((rk, comp.semantic_key, f.fact_key, opt, aw))
    return out


def applicability_map(index: Any) -> dict[str, str | None]:
    out: dict[str, str | None] = {}
    for rk, r in index.records.items():
        for comp in r.components:
            for opt, aw in [("", comp.applies_when)] + [
                (o.semantic_key, o.applies_when) for o in comp.options
            ]:
                out[f"{rk}/{comp.semantic_key}:{opt}"] = (
                    None if aw is None else canon(applicability_payload(aw))
                )
    return out


def assert_selection(sel: dict[str, Any]) -> None:
    assert sel["selected_is_recorded_c28_byte_for_byte"] and sel["c28_not_superseded"]
    assert sel["selected_declares_schema_40_under_the_schema_41_build"]
    assert sel["selected_oracle_identity"] == BASE_ORACLE_IDENTITY
    assert sel["c28_is_the_only_unsuperseded_claimant"]
    assert sel["preview_not_in_committed_oracles"]
    assert sel["certified_release"][2] == BASE_PROJECTION
    assert sel["base"]["equals_certified_release"]
    assert "incompatible_certification" not in sel["base"]["certify"].values()
    assert not sel["preview"]["equals_certified_release"]
    assert set(sel["preview"]["certify"].values()) == {"incompatible_certification"}
    r = sel["readers"]
    assert r["every_other_fact_on_the_touched_records_identical"], r
    assert sel["records_with_changed_components"] == TOUCHED_RECORDS
    assert sel["qualifiers_unchanged_on_every_record"]
    assert sel["applicability_unchanged_on_every_component_and_option"]


def checkout() -> dict[str, Any]:
    """The revision this ran on and any uncommitted source under it. Recorded,
    not asserted: a shared tree may carry other sessions' work."""

    def git(*args: str) -> str:
        return subprocess.run(
            ["git", *args], cwd=REPO, capture_output=True, check=True, text=True
        ).stdout.rstrip()  # keep porcelain's leading status column

    dirty = [
        line[3:]
        for line in git("status", "--porcelain", "--", "src", "tests").splitlines()
    ]
    return {"head": git("rev-parse", "HEAD"), "uncommitted_under_src_or_tests": dirty}


def scratch_build(
    base: AcceptedInputs,
    accepted: dict[str, MechanicalProposal],
    facts: list[Any],
    quals: list[Any],
) -> dict[str, Any]:
    """With every touched render supplied: build on the pinned lead spans (no
    search, no store), chain, write the result to ``SCRATCH`` (never
    ``preview/``) and prove preservation on it. Not evidence; the store-backed
    run searches the spans and must agree with the leads."""
    if set(accepted) < set(ACCEPTED):
        return {}
    built = build({b: accepted[b] for b in ACCEPTED}, facts, quals, trust_leads=True)
    preview = chain(base, built)
    data = serialize_accepted_inputs(preview)
    path = SCRATCH_PREVIEW
    written = emit(path, data)
    back = load_accepted_inputs(path)
    assert serialize_accepted_inputs(back) == data
    return {
        "file": path.relative_to(REPO).as_posix(),
        "written": written,
        "sha256": sha(data),
        "oracle_identity": oracle_identity(back.oracle),
        "schema": [back.oracle.schema_version, back.oracle.schema_hash],
        "lifts": [lf.lift_id for lf in back.lifts][-2:],
        "batches": {
            b: {k: v for k, v in x[2].items() if k != "claimed_spans"}
            for b, x in built.items()
        },
        "preservation": preserved(base, data, back, facts, quals),
        "cases": cases(back.oracle.representation),
    }


def offline(paths: dict[str, Path]) -> None:
    """The store-free DIAGNOSTIC (see the module docstring). Writes nothing."""
    with tempfile.TemporaryDirectory() as tmp:
        no_store(Path(tmp) / "no-store-offline")
        sandboxed = sandbox_proof()
        bind_candidate(C29)
        for p, digest in PINS.items():
            assert sha(p.read_bytes()) == digest, p
        leads = bind_spans()
        facts = rows()
        quals = qual_rows()
        base = load_accepted_inputs(SUCCESSOR)
        assert (base.oracle.schema_version, base.oracle.schema_hash) == BASE_SCHEMA
        assert oracle_identity(base.oracle) == BASE_ORACLE_IDENTITY
        anchored(base)
        batches = derived_batches()  # refused offline too, as in the full run
        assert all(v is True for v in batches.values() if isinstance(v, bool)), batches
        accepted, refused = proposals(paths, require_all=False)
        lifted, older = older_schemas(base, accepted)
        replay = control(base, accepted, lifted) if accepted else {}
        rep = base.oracle.representation
        scratch = scratch_build(base, accepted, facts, quals)
        out = {
            "label": "OFFLINE DIAGNOSTIC ONLY - no store, no span search; at most a "
            "scratch preview written; not evidence of the native build",
            "base_mode": "recorded C28",
            "scratch_build_from_pinned_leads": scratch,
            "payload_refusals": payload_refusals(),
            "checkout": checkout(),
            "sandbox": sandboxed,
            "candidate_sha256": CANDIDATE_SHA256,
            "facts_components_moves_batches": EXPECT,
            "span_leads": leads,
            "sweep": sweep(),
            "batches": batches,
            "anchor_order": list(ACCEPTED),
            "untouched_batches_pinned": sorted(CONTROL),
            "proposals_loaded": sorted(accepted),
            "proposals_refused": refused,
            "older_schemas": older,
            "untouched_replay_of_the_loaded_batches": replay,
            "schema_refusals": schema_refusals(rep),
            "feature_effect_validation": offline_validation(rep, quals),
            "facts_rows": len(facts),
            "qualifier_rows": len(quals),
            "store_never_read": not (Path(tmp) / "no-store-offline").exists(),
        }
        print(json.dumps(out, indent=1, sort_keys=True, default=str))
        assert_offline(out)


def assert_offline(out: dict[str, Any]) -> None:
    """Offline fails closed on everything it can judge (after printing). A
    render merely not supplied is reported, not refused; any other refusal
    is."""
    assert all(
        v.startswith("no --proposal given") for v in out["proposals_refused"].values()
    ), out["proposals_refused"]
    lead_flags = {k: v for k, v in out["span_leads"].items() if isinstance(v, bool)}
    assert all(lead_flags.values()), out["span_leads"]
    assert all(out["payload_refusals"].values()), out["payload_refusals"]
    if out["scratch_build_from_pinned_leads"]:
        assert_preserved(out["scratch_build_from_pinned_leads"]["preservation"])
        assert_cases(out["scratch_build_from_pinned_leads"]["cases"])
    con = out["untouched_replay_of_the_loaded_batches"]
    if con:  # whatever was supplied replays to the base lifted
        assert con["oracle_identity_equals_base_lifted"], con
        assert con["everything_outside_acceptance_equals_base_lifted"]
        assert con["representation_equals_the_base"]
        assert con["lifts"] == [PRIOR_LIFT_ID, LIFT_ID], con["lifts"]
    assert_refusals(out["schema_refusals"])
    v = out["feature_effect_validation"]
    assert v["base_findings"] == [] and v["base_plus_candidate_findings"] == [], v
    assert v["variants_not_refused"] == [], v["variants_not_refused"]
    assert all(v["dropped_qualifier_controls_seen"].values())
    assert v["oracle_round_trip_of_base_plus_candidate"]
    assert v["every_qualifier_serialized_as_stated"]
    assert v["every_fact_serialized_as_stated"]
    assert_cases(v["cases"])
    assert out["store_never_read"]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--inputs", type=Path)
    parser.add_argument("--sandbox", type=Path, required=True)
    parser.add_argument("--candidate-dir", type=Path)  # read early (pinned)
    parser.add_argument("--proposal", action="append", default=[])
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry", action="store_true")
    mode.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    assert args.sandbox.resolve() == SANDBOX
    paths = parse_proposals(args.proposal)
    t0 = time.monotonic()
    loaded = sorted(
        n
        for n, m in sys.modules.items()
        if n.startswith("afterworlds")
        and getattr(m, "__file__", None)
        and not Path(str(m.__file__)).resolve().is_relative_to(SANDBOX)
    )
    assert not loaded, loaded
    if args.offline:
        if args.inputs is not None:
            raise SystemExit("--offline reads no private inputs; drop --inputs")
        offline(paths)
        return
    if args.inputs is None:
        raise SystemExit("--inputs PRIVATE_DIR is required (or use --offline)")
    where = checkout()
    sandboxed = sandbox_proof()
    assert sandboxed["only_the_pinned_files_differ"], sandboxed
    assert sandboxed["pinned_files_match"], sandboxed
    bind_candidate(C29)
    for p, digest in PINS.items():
        assert sha(p.read_bytes()) == digest, p
    leads = bind_spans()
    lead_flags = {k: v for k, v in leads.items() if isinstance(v, bool)}
    if not args.dry and not all(lead_flags.values()):
        raise SystemExit(f"span leads refused (run --dry to see the search): {leads}")
    oracles_before = oracle_files()
    selectors_before = {f: sha((SANDBOX / f).read_bytes()) for f in SELECTOR_FILES}
    base = load_accepted_inputs(SUCCESSOR)
    assert (base.oracle.schema_version, base.oracle.schema_hash) == BASE_SCHEMA
    assert oracle_identity(base.oracle) == BASE_ORACLE_IDENTITY
    anchored(base)
    batches = derived_batches()
    assert all(v is True for v in batches.values() if isinstance(v, bool)), batches
    private_store(args.inputs)
    accepted, _ = proposals(paths, require_all=True)
    swept = sweep()
    assert_swept(swept)
    facts = rows()
    quals = qual_rows()
    built = build(accepted, facts, quals)
    problems = {
        b: v[2]["span_search_problems"]
        for b, v in built.items()
        if "span_search_problems" in v[2]
    }
    differ = {}
    for kind, rows_, pinned in (("fact", facts, SPANS), ("qualifier", quals, QSPANS)):
        for r in rows_:
            k = (r["key"], r["target"])
            # Clause by clause: a clause found in another span than its own
            # lead differs even when the span sets agree.
            if r.get("clause_spans") != pinned.get(k):
                differ[f"{kind} {'/'.join(k[0])}:{k[1][-1] or k[1][2]}"] = {
                    "found": r.get("clause_spans"),
                    "lead": pinned.get(k),
                }
    if args.dry:
        print(
            json.dumps(
                {
                    "dry": "pins, sandbox, sweep, candidate round trip, span search, "
                    "anchors",
                    "checkout": where,
                    "sandbox": sandboxed,
                    "sweep": swept,
                    "batches": batches,
                    "span_leads": leads,
                    "span_search_problems": problems,
                    "spans_pinned": not differ and not problems,
                    "spans_differing_from_leads": differ,
                    **{b: v[2] for b, v in built.items()},
                },
                indent=1,
            )
        )
        return
    assert not problems, problems
    assert not differ, differ
    rendered = {b: render(v[1]).encode("utf-8") for b, v in built.items()}
    preview = chain(base, built)
    data = serialize_accepted_inputs(preview)
    print("built", round(time.monotonic() - t0), "s", flush=True)
    print("preview", emit(PREVIEW, data), sha(data), flush=True)
    for b, body in rendered.items():
        path = HERE / f"preview/{b}-C29-PROPOSAL.json"
        print("proposal", b, emit(path, body), sha(body), flush=True)
        assert proposal_identity(load_proposal(path)) == proposal_identity(built[b][1])
    back = load_accepted_inputs(PREVIEW)
    assert serialize_accepted_inputs(back) == data
    pres = preserved(base, data, back, facts, quals)
    lifted, older = older_schemas(base, accepted)
    replay = control(base, accepted, lifted)
    print("preserved", round(time.monotonic() - t0), "s", flush=True)
    # Before ``selection``: its imports register ORM tables whose foreign keys
    # point at tables this script never loads, which ``create_all`` refuses.
    nat = native(back, lifted)
    print("native", round(time.monotonic() - t0), "s", flush=True)
    sel = selection(back, facts)
    print("selection", round(time.monotonic() - t0), "s", flush=True)
    report = {
        "label": "SIMULATION - review-only native preview; not an Owner acceptance",
        "candidate_id": CANDIDATE["candidate_id"],
        "builder_sha256": sha(Path(__file__).read_bytes()),
        "checkout": where,
        "pins": {p.relative_to(REPO).as_posix(): d for p, d in sorted(PINS.items())},
        "private_inputs": {
            "accepted_proposals": {
                b: {
                    "file": paths[b].name,
                    "rendered_sha256": v[0],
                    "proposal_identity": v[1],
                    "declared_schema": v[2],
                }
                for b, v in ACCEPTED.items()
            },
            "untouched_replay_proposals": {
                b: {
                    "file": paths[b].name,
                    "rendered_sha256": v[0],
                    "proposal_identity": v[1],
                    "declared_schema": v[2],
                }
                for b, v in CONTROL.items()
                if b in paths
            },
            "store_sha256": c.STORE_SHA256,
            "leaves_sha256": STORE_LEAVES_SHA256,
        },
        "base": {
            "file": SUCCESSOR.name,
            "sha256": BASE_SHA256,
            "oracle_identity": oracle_identity(base.oracle),
            "projection": BASE_PROJECTION,
            "schema": list(BASE_SCHEMA),
        },
        "touched_batches": list(ACCEPTED),
        "batch_derivation": batches,
        "batches": {
            b: {
                **v[2],
                "proposal_identity": proposal_identity(v[1]),
                "rendered_proposal_sha256": sha(rendered[b]),
                "rendered_proposal_bytes": len(rendered[b]),
            }
            for b, v in built.items()
        },
        "sweep": swept,
        "preview_file": PREVIEW.name,
        "preview_sha256": sha(data),
        "preview_bytes": len(data),
        "oracle_identity": oracle_identity(back.oracle),
        "schema": [back.oracle.schema_version, back.oracle.schema_hash],
        "lifts": [lf.lift_id for lf in back.lifts],
        "simulated_evidence": {
            "reviewer": c.SIMULATED_REVIEWER,
            "accepted_at": SIMULATED_AT,
            "rule": SIMULATED_RULE,
        },
        "replay_control": replay,
        "preservation": pres,
        "older_schemas": older,
        "native": nat,
        "sandbox": sandboxed,
        "sandbox_unchanged_by_run": sandbox_proof() == sandboxed,
        "selection": sel,
        "committed_oracle_files_unchanged_by_run": oracle_files() == oracles_before,
        "committed_oracle_files": oracles_before,
        "selector_files_unchanged_by_run": selectors_before
        == {f: sha((SANDBOX / f).read_bytes()) for f in SELECTOR_FILES},
        "pins_after": all(sha(p.read_bytes()) == d for p, d in PINS.items()),
    }
    text = json.dumps(report, indent=1, sort_keys=True) + "\n"
    for private in (args.inputs, args.sandbox, REPO, *paths.values()):
        if private.resolve().as_posix() in text or str(private.resolve()) in text:
            raise AssertionError("a private or absolute path reached the report")
    # Not evidence: the unasserted report, so a failed proof can be read.
    (PREVIEW.parent / "c29-preview.unasserted.json").write_text(
        text, "utf-8", newline="\n"
    )
    assert_control(replay)
    assert_preserved(pres)
    assert_older(older, accepted)
    assert_native(nat)
    assert_selection(sel)
    assert report["sandbox_unchanged_by_run"]
    assert report["pins_after"] and report["committed_oracle_files_unchanged_by_run"]
    assert report["selector_files_unchanged_by_run"]
    assert (back.oracle.schema_version, back.oracle.schema_hash) == SCHEMA
    assert [lf.lift_id for lf in back.lifts] == [
        *(lf.lift_id for lf in base.lifts),
        LIFT_ID,
    ]
    print("report", emit(REPORT, text.encode("utf-8")), sha(text.encode("utf-8")))
    print("ALL PROOFS PASSED", round(time.monotonic() - t0), "s")


if __name__ == "__main__":
    main()
