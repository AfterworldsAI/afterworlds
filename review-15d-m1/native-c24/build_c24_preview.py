"""CRD Issue 15d -- native SIMULATED preview of raw candidate C24.

REVIEW MATERIAL ONLY: not an Owner acceptance, recording, publication or
activation. Run from a checkout of the pinned revision, with the schema-36
sandbox built beside it (``README.md``, "Sandbox"):

    python review-15d-m1/native-c24/build_c24_preview.py --inputs PRIVATE_DIR \
        --sandbox SANDBOX_SRC --items ITEMS_C16_PROPOSAL \
        --origins ORIGINS_C23_PROPOSAL --classes CLASSES_C23_PROPOSAL [--dry]

Construction (``native-c23/build_c23_preview.py``, adapted to C24):

* code: schema 36 is not in the shared tree (recorded C23 stays selected
  there). The builder imports ``afterworlds`` from SANDBOX_SRC, a copy of the
  checkout's ``src`` that differs from it in exactly the four files pinned in
  ``SANDBOX_PINS`` (``schema36.patch``); every other file is proved
  byte-identical before anything runs;
* prior: the recorded C23 successor ``srd-5-2-1-corpus-8781d4e0-a3b-c23.json``
  at schema 35, read only;
* three touched batches, in the base's anchor order: ``magic-items`` (Ring
  of Feather Falling), ``character-origins-feats`` (Orc Relentless Endurance)
  and ``classes`` (Remarkable Athlete, Heroic Warrior, Heroic Rally,
  Thaumaturge, Magician, Slow Fall, Dark One's Blessing). 12 facts on 9
  components: 6 move prose_bound -> mixed, 3 already mixed gain theirs. Each
  batch's accepted proposal is the rendered proposal of the packet that last
  changed it (C16 for magic-items, C23 for the others), pinned by digest and
  identity-matched to the base's schema anchor;
* one contextual provenance claim per fact and source span, and one
  ExpectedRule per component and family;
* each batch is excised claim-based (``scripts/excise.py``, unchanged) and its
  new proposal accepted natively with SIMULATED evidence. The proposals declare
  schema 36, so native acceptance verifies and records ``5d-lift-schema-35-to-36``;
* control: the same chain with nothing added gives back recorded C23, lifted.

``--dry`` stops after pins, the sandbox proof, the sweep, the candidate's round
trip, the span search and the anchor check. Every output is deterministic and
write-once. The isolated release store is only ever copied privately. The
preview oracle and the proposals go to the git-ignored ``preview/``; the
asserted proofs go to ``reports/``.
"""

from __future__ import annotations

import argparse
import collections
import dataclasses
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any
from uuid import UUID

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
#: The C5/C8/.../C23 native scripts, used in place and unchanged (pinned).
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
#: The four files the sandbox changes, by SHA-256 of the schema-36 file.
SANDBOX_PINS = {
    "afterworlds/ingestion/mechanical/representation.py": "4adcbfa1c63d067410a49b0b619f3f0fa21de46bc4b4cdbf5dc77d3f029abc6b",  # noqa: E501  # pragma: allowlist secret
    "afterworlds/ingestion/mechanical/projection.py": "69cabb23f097849913ba87fa870ab9ac7a4743b0dee86ded9fc4523402e842e8",  # noqa: E501  # pragma: allowlist secret
    "afterworlds/ingestion/mechanical/schema_lift.py": "286d48398fa906607edc5ce492ff5c9114715761c53b20f760b71ad199a6dec3",  # noqa: E501  # pragma: allowlist secret
    "afterworlds/ingestion/mechanical/validation.py": "95c4f964470e515304208bccf06bd5102a741a6632935ecf14181463ee0b0af0",  # noqa: E501  # pragma: allowlist secret
}


def _sandbox_tree() -> dict[str, str]:
    """SHA-256 of each file of the sandbox's importable package."""
    return {
        p.relative_to(SANDBOX).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted((SANDBOX / "afterworlds").rglob("*"))
        if p.is_file() and "__pycache__" not in p.parts
    }


def _head_tree() -> dict[str, str]:
    """SHA-256 of each committed ``src/afterworlds`` blob at HEAD, read only.
    HEAD, not the working tree: a shared tree may carry other sessions' work."""
    names = subprocess.run(
        ["git", "ls-tree", "-r", "--name-only", "HEAD", "src/afterworlds"],
        cwd=REPO,
        capture_output=True,
        check=True,
        text=True,
    ).stdout.split()
    request = "".join(f"HEAD:{n}\n" for n in names).encode()
    out = subprocess.run(
        ["git", "cat-file", "--batch"],
        cwd=REPO,
        input=request,
        capture_output=True,
        check=True,
    ).stdout
    tree, at = {}, 0
    for n in names:
        eol = out.index(b"\n", at)
        size = int(out[at:eol].split()[2])
        body = out[eol + 1 : eol + 1 + size]
        tree[n[len("src/") :]] = hashlib.sha256(body).hexdigest()
        at = eol + 1 + size + 1
    return tree


def sandbox_proof() -> dict[str, Any]:
    """The sandbox package is HEAD's committed ``src/afterworlds`` but for the
    four pinned files."""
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
    candidate_from_accepted_inputs,
    committed_inputs_for,
    load_accepted_inputs,
    oracle_identity,
    serialize_accepted_inputs,
)
from afterworlds.ingestion.mechanical.persistence import (  # noqa: E402
    persist_draft,
    reconstruct_candidate,
    record_persisted_state_digest,
    verify_reconstruction,
)
from afterworlds.ingestion.mechanical.projection import (  # noqa: E402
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
    AbilityCheckBonusFact,
    ActionEconomyFact,
    AdvantageFact,
    ClassLevelMultiple,
    FallDamageReductionFact,
    HeroicInspirationTurnGainFact,
    KillTemporaryHitPointsFact,
    ProvenanceClaim,
    ProvenanceRole,
    ProvenanceTargetKind,
    Skill,
    SlowedDescentFact,
    TurnStartHitPointRegainFact,
    UsesUntilRestFact,
    ZeroHitPointAlternativeFact,
    fact_from_payload,
    fact_invariant_violations,
    fact_payload,
    fact_target_key,
    post_schema_3_violations,
    representation_schema_hash,
)
from afterworlds.ingestion.mechanical.schema_lift import (  # noqa: E402
    SCHEMA_35_HASH,
    SCHEMA_35_VERSION,
    SCHEMA_36_HASH,
    SCHEMA_36_VERSION,
    lift_accepted_inputs,
    lift_for,
    lift_path,
    schema_binding_violations,
    verify_lift,
)
from afterworlds.persistence.database import (  # noqa: E402
    create_engine,
    create_session_factory,
)
from afterworlds.persistence.orm.base import Base  # noqa: E402

assert Path(afterworlds.__file__).resolve().is_relative_to(SANDBOX)
# The console may not be UTF-8; nothing printed here is evidence.
sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]

SCHEMA = (
    "5d-representation-schema-36",
    "4b00310536cf2a3d965e241577764e63f8b59e00457d4e2ba9375d49b4c57952",  # pragma: allowlist secret  # noqa: E501
)
#: The recorded schema 35 is the frozen, registered lift source.
BASE_SCHEMA = (
    "5d-representation-schema-35",
    "be0a9e577e75b53d0c02d6d632650bac5826975c54aaf83e30b3703e678a5787",  # pragma: allowlist secret  # noqa: E501
)
assert (REPRESENTATION_SCHEMA_VERSION, representation_schema_hash()) == SCHEMA
assert (SCHEMA_36_VERSION, SCHEMA_36_HASH) == SCHEMA
assert (SCHEMA_35_VERSION, SCHEMA_35_HASH) == BASE_SCHEMA
LIFT_ID = "5d-lift-schema-35-to-36"
PRIOR_LIFT_ID = "5d-lift-schema-34-to-35"

#: SHA-256 of the committed ``oracles/srd-5-2-1-corpus-8781d4e0-a3b-c23.json``.
BASE_SHA256 = "feef6b382e2ba7dfcc47a30b917347517a8907361ab9e7b11fff0ff22e81224c"  # noqa: E501  # pragma: allowlist secret
#: ``oracle_identity`` of recorded C23.
BASE_ORACLE_IDENTITY = "a289372023ab9c6f2d0fd6d1e6b44dc98426cc62587c61e0693fe3f4453e20c7"  # noqa: E501  # pragma: allowlist secret
#: Recorded C23's projection UUID (``CERTIFIED_RELEASE[2]``).
BASE_PROJECTION = "4e35ede4-abc9-50bb-8e96-cb8a4942b8b1"

SUCCESSOR = COMMITTED_ORACLE_DIR / "srd-5-2-1-corpus-8781d4e0-a3b-c23.json"
#: The same file in the shared tree, which the sandbox copy must equal.
SHARED_SUCCESSOR = (
    REPO / "src/afterworlds/ingestion/mechanical/oracles" / SUCCESSOR.name
)
CAND = HERE.parent / "candidate-c24"
C24 = CAND / "c24.json"
C23_CANDIDATE = HERE.parent / "candidate-c23/c23.json"
SCRIPT_PINS = {
    "common.py": "20761dc0f9e13007cbb7270dae6fad7ba6d122899aa2e30ea03e0153369d9b07",  # noqa: E501  # pragma: allowlist secret
    "excise.py": "80a177b3787ba563156bf7994759729c91af8fe699a429ce9ec2fbe29f0162a3",  # noqa: E501  # pragma: allowlist secret
}
#: Pinned: the recorded C23 successor (sandbox and shared copies), the C23
#: candidate, the native scripts, and (from the candidate's own pins, in
#: ``bind_candidate``) the SRD sources and the raw C24 candidate.
PINS: dict[Path, str] = {
    SUCCESSOR: BASE_SHA256,
    SHARED_SUCCESSOR: BASE_SHA256,
    C23_CANDIDATE: "885336f1190d057c8ff5dc5a5b00ff3d3e3ea59f29481794e5570a9aa71e0fd3",  # noqa: E501  # pragma: allowlist secret
    **{SCRIPTS / n: d for n, d in SCRIPT_PINS.items()},
}
CANDIDATE: dict[str, Any] = {}

#: The accepted proposal each touched batch is recorded from, in the base's
#: anchor order: rendered SHA-256, proposal identity, declared schema.
ACCEPTED: dict[str, tuple[str, str, str]] = {
    "magic-items": (
        "3ceccf5cbda9a145b38bd4faf97c35bfa40ee0dba77958949eac1c7e9531a4a0",  # pragma: allowlist secret  # noqa: E501
        "9ac01e7d58034bc9a5a36e6a27074e0c728ddf9ac98439a7f3bed8b089f19dde",  # pragma: allowlist secret  # noqa: E501
        "5d-representation-schema-28",
    ),
    "character-origins-feats": (
        "39043135d9bf2a94b1cb344d4bdaa39a0a489970f37bd639ae31bc630b8404d1",  # pragma: allowlist secret  # noqa: E501
        "6f1c977886bc33ef3a3e079694ed9800cae7c730cb8209b7c7dfa8093ea2c211",  # pragma: allowlist secret  # noqa: E501
        "5d-representation-schema-35",
    ),
    "classes": (
        "110359f77c56dc2529c934e79bc1ec6b2552c5f8ee8dfd08aba4c1be7b72bd96",  # pragma: allowlist secret  # noqa: E501
        "8a4242b9242c5f0f2d46d83d0cb521159ccee3cb31ce392ca9ad4bd4bfb3b273",  # pragma: allowlist secret  # noqa: E501
        "5d-representation-schema-35",
    ),
}
FROM_PACKET = {
    "magic-items": "magic-items-C16-PROPOSAL.json (the C16 packet's rendered output)",
    "character-origins-feats": (
        "character-origins-feats-C23-PROPOSAL.json (the C23 packet's rendered output)"
    ),
    "classes": "classes-C23-PROPOSAL.json (the C23 packet's rendered output)",
}
#: The record-key prefix each touched batch's components carry.
PREFIX = {
    "magic-items": ("magic_items.",),
    "character-origins-feats": ("character_origins.", "feats."),
    "classes": ("classes.",),
}
STORE_LEAVES_SHA256 = "700b502bfd8091350677eb2ff8fe9263839829dc73638e0180ec2207c0f542f7"  # pragma: allowlist secret  # noqa: E501
#: Files whose content decides which successor is selected and shipped.
SELECTOR_FILES = (
    "afterworlds/ingestion/mechanical/oracle.py",
    "afterworlds/pipeline/rpg/capability.py",
)

PREVIEW = HERE / "preview/srd-5-2-1-corpus-8781d4e0-a3b-c24-PREVIEW.json"
REPORT = HERE / "reports/c24-preview.json"
ORIGIN = (
    "CRD Issue 15d C24 native preview (review only): the accepted {batch} "
    "proposal {identity} with its raw C24 facts ({what}), at schema 36"
)
ORIGIN_WHAT = {
    "magic-items": "Ring of Feather Falling",
    "character-origins-feats": "Orc Relentless Endurance",
    "classes": "Champion Remarkable Athlete, Heroic Warrior and Heroic Rally; the "
    "Thaumaturge and Magician check bonus; Slow Fall; Dark One's Blessing",
}
COLLECTIONS = (
    "records",
    "components",
    "prose_bindings",
    "relationships",
    "references",
    "provenance",
)
ACCEPTANCE_ROWS = ("batches", "records", "review_unit_records", "schema_anchors")
SIMULATED_AT = "2026-12-15T00:00:00Z"
SIMULATED_RULE = (
    "SIMULATION ONLY - CRD Issue 15d C24 native preview; not an Owner "
    "acceptance or authorization"
)
#: The schema-36 families, and how many facts of each C24 adds.
NEW_TYPES = {
    AbilityCheckBonusFact: 2,
    FallDamageReductionFact: 1,
    HeroicInspirationTurnGainFact: 1,
    KillTemporaryHitPointsFact: 1,
    SlowedDescentFact: 1,
    TurnStartHitPointRegainFact: 1,
    UsesUntilRestFact: 1,
    ZeroHitPointAlternativeFact: 1,
}
FAMILIES = {cls.FAMILY.value: n for cls, n in NEW_TYPES.items()}
#: Accepted families C24 reuses, and how many facts of each it adds.
REUSED = {
    ActionEconomyFact.FAMILY.value: 1,
    AdvantageFact.FAMILY.value: 2,
}
FACTS, COMPONENTS, MOVES = 12, 9, 6
ATH = ("classes.fighter.champion.remarkable_athlete", "remarkable_athlete")
HW = ("classes.fighter.champion.heroic_warrior", "heroic_warrior")
RALLY = ("classes.fighter.champion.survivor", "heroic_rally")
THAUM = ("classes.cleric.divine_order", "thaumaturge")
MAGI = ("classes.druid.primal_order", "magician")
FALL = ("classes.monk.slow_fall", "slow_fall")
DOB = ("classes.warlock.fiend_patron.dark_ones_blessing", "dark_ones_blessing")
ORC = ("character_origins.orc", "relentless_endurance")
RING = ("magic_items.ring_of_feather_falling", "ring_of_feather_falling")
#: The accepted (C20) Feral Instinct, whose Initiative Advantage Athlete reuses.
FERAL = ("classes.barbarian.feral_instinct", "feral_instinct")
#: The accepted (C20) Relentless Rage, whose 0 Hit Point save stays its own.
RAGE_SAVE = ("classes.barbarian.relentless_rage", "relentless_rage")
#: A general rule and a creature, recorded in C21, for placement probes.
MONSTER_DEATH = ("play.damage_and_healing", "monster_death")
BATCH_OF: dict[tuple[str, str], str] = {}
ALREADY_MIXED: list[tuple[str, str]] = []
MOVED: list[tuple[str, str]] = []
TOUCHED_RECORDS: list[str] = []
#: No applicability: every C24 condition is typed on its fact.
APPLIES: dict[tuple[str, str], Any] = {}
#: The spans each component's facts are claimed on (found by search, then held
#: to these).
SPANS: dict[tuple[tuple[str, str], str], tuple[str, ...]] = {
    (ATH, "advantage"): ("a681323c-ed4d-5647-b1eb-b782ba514b26",),
    (HW, "heroic_inspiration_turn_gain"): ("48f24d01-29ff-542c-a779-7b05f585f8ac",),
    (RALLY, "turn_start_hit_point_regain"): ("99651619-75e7-5f22-a097-5d0fec837bab",),
    (THAUM, "ability_check_bonus"): ("f2bb1879-921e-51c2-b36d-63f2b5c43c6a",),
    (MAGI, "ability_check_bonus"): ("118f1b6f-6d5a-5dd1-81f2-5c001bd9970a",),
    (FALL, "action_economy"): ("03ddfc80-1fe7-5f2c-bcb9-ffb48fa6de15",),
    (FALL, "fall_damage_reduction"): ("03ddfc80-1fe7-5f2c-bcb9-ffb48fa6de15",),
    (DOB, "kill_temporary_hit_points"): ("40705d1b-a40f-5dea-a0bb-53c8875400a2",),
    (ORC, "zero_hit_point_alternative"): ("844bd6de-44ce-5dbf-8dd3-d38d022578ab",),
    (ORC, "uses_until_rest"): ("844bd6de-44ce-5dbf-8dd3-d38d022578ab",),
    (RING, "slowed_descent"): ("1f99be4b-8e7f-546c-812d-c0c18c892d4a",),
}
#: Accepted siblings that must stay byte-identical: Feral Instinct, Relentless
#: Rage, the Champion's other features, the other Order options, Orc's other
#: traits and the general rule probed.
SIBLINGS = (
    FERAL,
    RAGE_SAVE,
    ("classes.fighter.champion.improved_critical", "improved_critical"),
    ("classes.fighter.champion.survivor", "defy_death"),
    ("classes.cleric.divine_order", "protector"),
    ("classes.druid.primal_order", "warden"),
    ("character_origins.orc", "adrenaline_rush"),
    MONSTER_DEATH,
)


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


def bind_candidate(path: Path) -> None:
    """Read the raw candidate and add its pins. A candidate derived from a
    non-recorded base never builds."""
    cand = json.loads(path.read_bytes())
    assert not cand.get("dry_run_base"), "a dry-run-base candidate never builds"
    assert path.resolve() == C24.resolve(), path
    CANDIDATE.update(cand)
    assert CANDIDATE["baseline"]["schema"] == BASE_SCHEMA[0]
    assert CANDIDATE["baseline"]["oracle"] == SUCCESSOR.name
    assert CANDIDATE["anchored_successor_sha256"] == BASE_SHA256
    assert CANDIDATE["schema_delta"]["to"] == SCHEMA[0]
    assert CANDIDATE["schema_delta"]["new_families"] == sorted(FAMILIES)
    assert CANDIDATE["schema_delta"]["reused_families"] == sorted(REUSED)
    assert CANDIDATE["schema_delta"]["new_vocabulary_members"] == {}
    # magic-items' accepted render is C16's, named by SHA and identity.
    assert [
        (r["batch"], r["rendered_sha256"], r["identity"])
        for r in CANDIDATE["recovered_authority"]
    ] == [("magic-items", *ACCEPTED["magic-items"][:2])]
    assert CANDIDATE["component_applicability"] == [] and not APPLIES
    # The batch of each component, from the candidate, held to its record.
    for batch, keys in CANDIDATE["batches"].items():
        assert batch in ACCEPTED, batch
        for k in keys:
            record, component = k.split("/")
            assert record.startswith(PREFIX[batch]), k
            BATCH_OF[(record, component)] = batch
    assert {(f["record_key"], f["component_key"]) for f in CANDIDATE["facts"]} == set(
        BATCH_OF
    )
    MOVED[:] = sorted(
        (m["record_key"], m["component_key"]) for m in CANDIDATE["handling_moves"]
    )
    ALREADY_MIXED[:] = [
        (m["record_key"], m["component_key"]) for m in CANDIDATE["facts_added_to_mixed"]
    ]
    assert len(MOVED) == MOVES and not set(MOVED) & set(ALREADY_MIXED)
    assert set(MOVED) | set(ALREADY_MIXED) == set(BATCH_OF)
    TOUCHED_RECORDS[:] = sorted({k[0] for k in BATCH_OF})
    PINS[C24] = sha(path.read_bytes())
    for rel, digest in CANDIDATE["pins"].items():
        assert PINS.setdefault(REPO / rel, digest) == digest, rel


def private_inputs(root: Path, paths: dict[str, Path]) -> dict[str, MechanicalProposal]:
    """The accepted proposals of the touched batches, pinned; the store is
    pointed at by ``common`` and only ever copied."""
    store, leaves = root / "rel/afterworlds.db", root / "rel/leaves.json"
    assert sha(store.read_bytes()) == c.STORE_SHA256, store
    assert sha(leaves.read_bytes()) == STORE_LEAVES_SHA256, leaves
    c.G1_WORK, c.STORE, c.LEAVES = store.parent, store, leaves
    out = {}
    for batch, (rendered, identity, declared) in ACCEPTED.items():
        assert sha(paths[batch].read_bytes()) == rendered, batch
        p = load_proposal(paths[batch], expected_identity=identity)
        assert proposal_identity(p) == identity, batch
        assert p.schema_version == declared, (batch, p.schema_version)
        out[batch] = p
    return out


def rows() -> list[dict[str, Any]]:
    """The candidate's facts, decoded, re-encoded and source-checked against
    their quoted lines, read again here."""
    out = []
    for f in CANDIDATE["facts"]:
        key = (f["record_key"], f["component_key"])
        payload = f["fact"]
        fact = fact_from_payload(payload)
        assert fact_payload(fact) == payload and not fact_invariant_violations(fact)
        srcs = [f["source"], *f.get("more_sources", [])]
        # Table cells are re-read here but never claimed: they sit outside the
        # component's bound spans.
        for s in [*srcs, *f.get("table_sources", [])]:
            text = c.lines(s["file"])
            assert text[s["line"] - 1] == s["quote"] and s["clause"] in s["quote"], s
        assert key in BATCH_OF, key
        out.append(
            {
                "key": key,
                "fact": fact,
                "payload": payload,
                "batch": BATCH_OF[key],
                "needles": [norm(s["clause"]) for s in srcs],
            }
        )
    assert len(out) == FACTS and len({r["key"] for r in out}) == COMPONENTS
    found = collections.Counter(r["payload"]["family"] for r in out)
    assert found == collections.Counter({**FAMILIES, **REUSED}), found
    return out


def sweep() -> dict[str, Any]:
    """Each typed line against the candidate's left-prose list; C22's left
    prose kept whole; the deferrals and the readings the candidate names."""

    def typed(file: str) -> set[int]:
        return {
            s["line"]
            for f in CANDIDATE["facts"]
            for s in [f["source"], *f.get("more_sources", [])]
            if s["file"] == file
        }

    def listed(file: str, groups: list[dict[str, Any]]) -> set[int]:
        return {n for g in groups if g.get("file") == file for n in g["lines"]}

    rows()
    c23 = pinned_json(C23_CANDIDATE)
    inherited = CANDIDATE["left_prose_bound"][: len(c23["left_prose_bound"])]
    own = CANDIDATE["left_prose_bound"][len(c23["left_prose_bound"]) :]
    files = sorted({f["source"]["file"] for f in CANDIDATE["facts"]})
    deferred = json.dumps(CANDIDATE["not_in_this_candidate"])
    return {
        "typed_lines_per_file": {f: len(typed(f)) for f in files},
        # A line typed in part keeps its other clauses as prose, in C24's own
        # entries; no line an earlier candidate left as prose is typed here.
        "partly_typed_lines": {
            f: sorted(typed(f) & listed(f, own))
            for f in files
            if typed(f) & listed(f, own)
        },
        "no_inherited_left_prose_line_is_typed": all(
            not typed(f) & listed(f, inherited) for f in files
        ),
        "c23_left_prose_kept_whole": inherited == c23["left_prose_bound"],
        "deferrals_named": all(
            x in deferred
            for x in (
                "Stroke of Luck",
                "Thief's Reflexes",
                "Giant Ancestry",
                "Sneak Attack",
            )
        ),
        "readings_named": {
            "remarkable_athlete_reuses_feral_instinct",
            "slow_fall_reduction_order",
            "dark_ones_blessing_enemy",
            "slowed_descent_no_damage",
        }
        <= set(CANDIDATE["readings_to_check"]),
        # No Owner decision and no Codex determination: SRD text and the
        # standing 15d default only.
        "only_the_standing_default_ruling": set(CANDIDATE["rulings"])
        == {"default_for_15d"}
        and CANDIDATE["determinations"] == {},
        "no_missing_authority_left": "missing_authority" not in CANDIDATE,
        "recovered_authority_is_only_the_c16_magic_items_render": [
            r["batch"] for r in CANDIDATE["recovered_authority"]
        ]
        == ["magic-items"],
        "c19_c23_and_c20_deferrals_superseded": [
            (e["file"], e["lines"]) for e in CANDIDATE["supersedes_deferrals"]
        ]
        == [("classes.md", [4807]), ("character-origins.md", [323])],
    }


def assert_swept(swept: dict[str, Any]) -> None:
    assert all(v is True for v in swept.values() if isinstance(v, bool)), swept


def build_one(
    batch: str, p: MechanicalProposal, facts: list[dict[str, Any]], leaves: Any
) -> tuple[MechanicalProposal, MechanicalProposal, dict[str, Any]]:
    rep = p.proposed_representation
    spans = {x.span.span_id: x.span for x in p.proposed_spans}
    bound: dict[tuple[str, str], list[str]] = collections.defaultdict(list)
    for b in rep.prose_bindings:
        bound[(b.record_key, b.component_key)].append(b.span_id)
    unit_of_leaf = {
        leaf: u.unit_id for u in p.proposed_review_units for leaf in u.leaf_ids
    }
    added: dict[tuple[str, str], list[Any]] = collections.defaultdict(list)
    claims: list[ProvenanceClaim] = []
    rules: dict[str, list[ExpectedRule]] = collections.defaultdict(list)
    chosen: dict[str, list[str]] = {}

    def text(s: str) -> str:
        return norm(leaves[spans[s].leaf_id][spans[s].char_start : spans[s].char_end])

    def search(where: tuple[str, str], needle: str) -> str:
        holding = sorted(s for s in bound[where] if s in spans and needle in text(s))
        assert len(holding) == 1, (where, needle, len(bound[where]), holding)
        assert text(holding[0]).count(needle) == 1, (where, needle)
        return holding[0]

    for f in facts:
        key, family = f["key"], f["payload"]["family"]
        sids = tuple(sorted({search(key, n) for n in f["needles"]}))
        assert SPANS.get((key, family), sids) == sids, (key, family, sids)
        added[key].append(f["fact"])
        claims.extend(
            ProvenanceClaim(
                ProvenanceTargetKind.FACT,
                fact_target_key(*key, f["fact"]),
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
        (unit,) = {unit_of_leaf[spans[sid].leaf_id] for sid in sids}
        if rule not in rules[unit]:
            rules[unit].append(rule)
        f["spans"] = sids
        chosen[f"{'/'.join(key)}:{family}"] = list(sids)
    moves = {
        (m["record_key"], m["component_key"]): (
            ComponentHandling(m["from"]),
            ComponentHandling(m["to"]),
        )
        for m in CANDIDATE["handling_moves"]
        if BATCH_OF[(m["record_key"], m["component_key"])] == batch
    }
    mixed = {k for k in ALREADY_MIXED if BATCH_OF[k] == batch}
    assert set(moves) | mixed == set(added) and not set(moves) & mixed, batch
    components = []
    for comp in rep.components:
        key = (comp.record_key, comp.semantic_key)
        assert comp.applies_when is None or key not in added, key
        if key in moves:
            before, after = moves[key]
            assert comp.handling is before is ComponentHandling.PROSE_BOUND, key
            assert not comp.facts and not comp.options, key
            comp = dataclasses.replace(
                comp,
                facts=tuple(added[key]),
                handling=after,
                applies_when=APPLIES.get(key),
            )
        elif key in mixed:
            assert comp.handling is ComponentHandling.MIXED, key
            assert not any(type(f) in NEW_TYPES for f in comp.all_facts()), key
            assert key not in APPLIES, key
            comp = dataclasses.replace(comp, facts=(*comp.facts, *added[key]))
        components.append(comp)
    changed = [a for a, b in zip(rep.components, components, strict=True) if a != b]
    assert len(changed) == len(added), batch
    assert len(set(claims)) == len(claims)
    assert not set(claims) & set(rep.provenance)
    units = tuple(
        dataclasses.replace(
            u, expected_rules=(*u.expected_rules, *rules.get(u.unit_id, ()))
        )
        for u in p.proposed_review_units
    )
    assert all(len(set(u.expected_rules)) == len(u.expected_rules) for u in units)
    assert set(rules) <= {u.unit_id for u in units}
    new = dataclasses.replace(
        p,
        proposed_representation=dataclasses.replace(
            rep, components=tuple(components), provenance=(*rep.provenance, *claims)
        ),
        proposed_review_units=units,
        proposal_origin=ORIGIN.format(
            batch=batch, identity=ACCEPTED[batch][1], what=ORIGIN_WHAT[batch]
        ),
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
            "accepted_proposal_legal_under_schema_36": not schema_binding_violations(
                rep, SCHEMA
            ),
            "components_touched": sorted("/".join(k) for k in added),
            "facts_added": len(facts),
            "claims_added": len(claims),
            "expected_rules_added": sum(len(v) for v in rules.values()),
            "review_units_given_rules": sorted(rules),
            "handling_changed": sorted("/".join(k) for k in moves),
            "facts_added_to_mixed": sorted("/".join(k) for k in mixed),
            "applicability_set": sorted("/".join(k) for k in APPLIES if k in added),
            "claimed_spans": dict(sorted(chosen.items())),
        },
    )


def build(
    base: AcceptedInputs,
    accepted: dict[str, MechanicalProposal],
    facts: list[Any],
) -> dict[str, tuple[MechanicalProposal, MechanicalProposal, dict[str, Any]]]:
    anchors = {a.batch_id: a for a in base.schema_anchors}
    for batch, (_, identity, _) in ACCEPTED.items():
        assert anchors[batch].proposal_identity == identity, batch
    leaves = c.leaf_texts()
    built = {}
    for batch, p in accepted.items():
        mine = [f for f in facts if f["batch"] == batch]
        keys = {
            (x.record_key, x.semantic_key) for x in p.proposed_representation.components
        }
        assert {f["key"] for f in mine} <= keys, batch
        built[batch] = build_one(batch, p, mine, leaves)
    assert sum(len(v[2]["handling_changed"]) for v in built.values()) == MOVES
    return built


def chain(
    base: AcceptedInputs, built: dict[str, tuple[Any, Any, Any]]
) -> AcceptedInputs:
    """Excise each batch (against the proposal it was accepted from) and accept
    its new proposal in its place, with SIMULATED evidence, in anchor order."""
    state = base
    order = [a.batch_id for a in base.schema_anchors if a.batch_id in built]
    assert order == list(ACCEPTED), order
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
    36 and otherwise unchanged, chained the same way, must give back recorded
    C23 lifted to schema 36."""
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
        "replayed_oracle_identity": oracle_identity(replayed.oracle),
        "c23_lifted_oracle_identity": oracle_identity(lifted.oracle),
        "oracle_identity_equals_c23_lifted": oracle_identity(replayed.oracle)
        == oracle_identity(lifted.oracle),
        "everything_outside_acceptance_equals_c23_lifted": _outside_acceptance(
            serialize_accepted_inputs(replayed)
        )
        == _outside_acceptance(serialize_accepted_inputs(lifted)),
        "representation_equals_recorded_c23": all(
            set(getattr(replayed.oracle.representation, f))
            == set(getattr(base.oracle.representation, f))
            for f in COLLECTIONS
        ),
        "lifts": [lf.lift_id for lf in replayed.lifts][-2:],
    }


def assert_control(con: dict[str, Any]) -> None:
    assert con["oracle_identity_equals_c23_lifted"], con
    assert con["everything_outside_acceptance_equals_c23_lifted"]
    assert con["representation_equals_recorded_c23"]
    assert con["lifts"] == [PRIOR_LIFT_ID, LIFT_ID], con["lifts"]


def candidate_facts(rep: Any) -> list[tuple[tuple[str, str], Any]]:
    """Every fact of a family C24 types, on the 4 candidate components."""
    return [
        ((x.record_key, x.semantic_key), f)
        for x in rep.components
        if (x.record_key, x.semantic_key) in BATCH_OF
        for f in x.all_facts()
        if type(f) in NEW_TYPES or fact_payload(f)["family"] in REUSED
    ]


def new_family_facts(rep: Any) -> list[tuple[tuple[str, str], Any]]:
    return [
        ((x.record_key, x.semantic_key), f)
        for x in rep.components
        for f in x.all_facts()
        if type(f) in NEW_TYPES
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


def preserved(
    base: AcceptedInputs, data: bytes, preview: AcceptedInputs, facts: list[Any]
) -> dict[str, Any]:
    """What moved between recorded C23 and the preview, first on the two
    serialized files and then on the loaded representations."""
    G, P = json.loads(SUCCESSOR.read_bytes()), json.loads(data)
    want: dict[tuple[str, str], list[Any]] = collections.defaultdict(list)
    for r in facts:
        want[r["key"]].append(r["payload"])
    applies: dict[tuple[str, str], Any] = {}
    touched = set(ACCEPTED)
    out: dict[str, Any] = {
        "file.top_level_keys_differing": _differing(G, P),
        "file.representation_keys_differing": _differing(
            G["representation"], P["representation"]
        ),
        "file.acceptance_keys_differing": _differing(G["acceptance"], P["acceptance"]),
        "file.representation_schema": P["representation_schema"],
        "file.representation_schema_is_schema_36": P["representation_schema"]
        == {"version": SCHEMA[0], "hash": SCHEMA[1]}
        and G["representation_schema"]
        == {"version": BASE_SCHEMA[0], "hash": BASE_SCHEMA[1]},
        "file.lifts_are_c23s_plus_exactly_35_to_36": P["acceptance"]["lifts"][:-1]
        == G["acceptance"]["lifts"]
        and [
            P["acceptance"]["lifts"][-1][k]
            for k in ("lift_id", "from_version", "from_hash", "to_version", "to_hash")
        ]
        == [LIFT_ID, *BASE_SCHEMA, *SCHEMA],
        "file.lift_verified_collections": P["acceptance"]["lifts"][-1][
            "verified_collections"
        ],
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
    out["acceptance.schema_anchors.order_is_c23s_with_the_touched_moved_last"] = [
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
        moved == want.keys() and gc.keys() == pc.keys()
    )
    ignore = {"facts": 0, "handling": 0, "applies_when": 0}
    out["file.components.each_changed_only_by_its_facts_handling_and_applicability"] = (
        all(
            _canon(pc[k]["facts"]) == _canon([*gc[k]["facts"], *want[k]])
            and {**pc[k], **ignore} == {**gc[k], **ignore}
            and gc[k]["applies_when"] is None
            and pc[k]["applies_when"] == applies.get(k)
            for k in moved
        )
    )
    out["file.components.applicability_set"] = {
        "/".join(k): pc[k]["applies_when"] for k in moved if pc[k]["applies_when"]
    }
    out["file.components.already_mixed_kept_their_facts"] = {
        "/".join(k): [gc[k]["handling"], len(gc[k]["facts"]), len(pc[k]["facts"])]
        for k in ALREADY_MIXED
    }
    out["file.components.handling_changes"] = sorted(
        ["/".join(k), gc[k]["handling"], pc[k]["handling"]]
        for k in moved
        if gc[k]["handling"] != pc[k]["handling"]
    )
    out["file.components.facts_before_after"] = [
        sum(len(x["facts"]) for x in X["representation"]["components"]) for X in (G, P)
    ]
    # Named siblings, byte for byte; every C23 fact kept.
    out["named.siblings_identical"] = {"/".join(k): gc[k] == pc[k] for k in SIBLINGS}
    c23 = pinned_json(C23_CANDIDATE)
    out["named.c23_facts"] = len(c23["facts"])
    out["named.every_c23_fact_kept_byte_identical"] = all(
        canon(f["fact"])
        in [canon(x) for x in X[(f["record_key"], f["component_key"])]["facts"]]
        for f in c23["facts"]
        for X in (gc, pc)
    )

    def by_family(X: dict[str, Any]) -> collections.Counter[str]:
        return collections.Counter(
            json.dumps([x["record_key"], x["semantic_key"], f], sort_keys=True)
            for x in X["representation"]["components"]
            for f in [*x["facts"], *(g for o in x["options"] for g in o["facts"])]
        )

    added_facts = collections.Counter(
        json.dumps([*r["key"], r["payload"]], sort_keys=True) for r in facts
    )
    gf, pf = by_family(G), by_family(P)
    # Every accepted fact of every family is kept, and exactly C24's are added.
    out["named.every_other_fact_in_the_release_unchanged"] = (
        pf - gf == added_facts and not gf - pf
    )
    gp = [canon(x) for x in G["representation"]["provenance"]]
    pp = [canon(x) for x in P["representation"]["provenance"]]
    came = [json.loads(x) for x in sorted(set(pp) - set(gp))]
    out["file.provenance.count_before_after"] = [len(gp), len(pp)]
    out["file.provenance.removed"] = len(set(gp) - set(pp))
    out["file.provenance.added"] = len(came)
    out["file.provenance.added_is_one_contextual_claim_per_fact_and_span"] = sorted(
        (tuple(x["target_key"]), x["span_id"], x["target_kind"], x["role"])
        for x in came
    ) == sorted(
        (tuple(fact_target_key(*r["key"], r["fact"])), sid, "fact", "contextual")
        for r in facts
        for sid in r["spans"]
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
    out["file.obligations.gained"] = {
        k: sorted(
            set(pob[k]["structured_fact_families"])
            - set(gob[k]["structured_fact_families"])
        )
        for k in out["file.obligations.changed_records"]
    }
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
    out["representation.candidate_facts_before"] = len(candidate_facts(gr))
    out["representation.new_family_facts_before"] = len(new_family_facts(gr))
    out["representation.new_family_facts_after"] = dict(
        sorted(
            collections.Counter(
                type(f).FAMILY.value for _, f in new_family_facts(pr)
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
        for family in REUSED
    }
    out["representation.candidate_facts_equal_the_candidate"] = sorted(
        (k, canon(fact_payload(f))) for k, f in candidate_facts(pr)
    ) == sorted((r["key"], canon(r["payload"])) for r in facts)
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
        assert pres[f"acceptance.{f}.other_batches"] == 24 - len(ACCEPTED), f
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
    assert len(MOVED) == MOVES
    adds: collections.Counter[tuple[str, str]] = collections.Counter()
    for f in CANDIDATE["facts"]:
        adds[(f["record_key"], f["component_key"])] += 1
    kept = pres["file.components.already_mixed_kept_their_facts"]
    assert kept.keys() == {"/".join(k) for k in ALREADY_MIXED}, kept
    for k in ALREADY_MIXED:
        handling, before, after = kept["/".join(k)]
        assert handling == "mixed" and after == before + adds[k] > adds[k], (k, kept)
    assert pres["file.components.applicability_set"] == {}
    assert pres["named.c23_facts"] == 11
    before, after = pres["file.components.facts_before_after"]
    assert after == before + FACTS
    claims = pres["file.provenance.added"]
    assert claims >= FACTS
    before, after = pres["file.provenance.count_before_after"]
    assert after == before + claims and pres["file.provenance.removed"] == 0
    assert pres["file.review_units.rules_added"] == len(SPANS)
    assert pres["file.obligations.changed_records"] == TOUCHED_RECORDS
    for f in COLLECTIONS:
        want = {"components": [COMPONENTS, COMPONENTS], "provenance": [0, claims]}
        assert pres[f"representation.{f}.removed_added"] == want.get(f, [0, 0]), f
    assert pres["representation.candidate_facts_before"] == 0
    assert pres["representation.new_family_facts_before"] == 0
    assert pres["representation.new_family_facts_after"] == dict(
        sorted(FAMILIES.items())
    )
    for family, n in REUSED.items():
        before, after = pres["representation.reused_family_facts_before_after"][family]
        assert before > 0 and after == before + n, (family, before, after)


# ---------------------------------------------------------------------------
# What the recorded facts state, resolved from the preview alone
# ---------------------------------------------------------------------------


def feature_cases(rep: Any) -> dict[str, Any]:
    """Read back from the preview: each typed feature, Remarkable Athlete's
    reuse of Feral Instinct's accepted Initiative fact, and the untouched
    siblings (Relentless Rage's save, the other Order and Survivor options)."""

    def of(key: tuple[str, str], cls: type) -> list[dict[str, Any]]:
        return [fact_payload(f) for f in facts_on(rep, key) if type(f) is cls]

    def families(key: tuple[str, str]) -> list[str]:
        return sorted(fact_payload(f)["family"] for f in facts_on(rep, key))

    athlete = sorted(
        of(ATH, AdvantageFact), key=lambda p: p["roll"]["context"] != "initiative"
    )
    return {
        "athlete": athlete,
        "athlete_initiative_equals_feral_instinct": [
            p for p in athlete if p["roll"]["context"] == "initiative"
        ]
        == of(FERAL, AdvantageFact),
        "warrior": of(HW, HeroicInspirationTurnGainFact),
        "rally": of(RALLY, TurnStartHitPointRegainFact),
        "thaumaturge": of(THAUM, AbilityCheckBonusFact),
        "magician": of(MAGI, AbilityCheckBonusFact),
        "slow_fall": of(FALL, ActionEconomyFact) + of(FALL, FallDamageReductionFact),
        "blessing": of(DOB, KillTemporaryHitPointsFact),
        "endurance": of(ORC, ZeroHitPointAlternativeFact) + of(ORC, UsesUntilRestFact),
        "ring": of(RING, SlowedDescentFact),
        "families": {"/".join(k): families(k) for k in (ATH, HW, DOB, RAGE_SAVE)},
        "handling": {
            "/".join(k): component(rep, k).handling.value
            for k in (ATH, HW, RALLY, THAUM, MAGI, FALL, DOB, ORC, RING, *SIBLINGS[2:7])
        },
    }


def assert_cases(found: dict[str, Any]) -> None:
    assert found["athlete"] == [
        {
            "family": "advantage",
            "roll": {"ability": None, "actor": "subject", "context": "initiative"},
            "state": "advantage",
        },
        {
            "family": "advantage",
            "roll": {
                "ability": "strength",
                "actor": "subject",
                "context": "ability_check",
                "skill": "athletics",
            },
            "state": "advantage",
        },
    ], found["athlete"]
    assert found["athlete_initiative_equals_feral_instinct"]
    assert found["warrior"] == [
        {"family": "heroic_inspiration_turn_gain", "during_combat": True}
    ], found["warrior"]
    assert found["rally"] == [
        {
            "family": "turn_start_hit_point_regain",
            "base": 5,
            "adds_modifier": "constitution",
            "while_bloodied": True,
            "minimum_hit_points": 1,
        }
    ], found["rally"]
    for key, skills in (("thaumaturge", "religion"), ("magician", "nature")):
        assert found[key] == [
            {
                "family": "ability_check_bonus",
                "ability": "intelligence",
                "skills": ["arcana", skills],
                "modifier": "wisdom",
                "minimum": 1,
            }
        ], found[key]
    assert found["slow_fall"] == [
        {"family": "action_economy", "cost": "reaction"},
        {
            "family": "fall_damage_reduction",
            "reduced_by": {"class_record_key": "classes.monk", "times": 5},
        },
    ], found["slow_fall"]
    assert found["blessing"] == [
        {
            "family": "kill_temporary_hit_points",
            "modifier": "charisma",
            "plus_level": {"class_record_key": "classes.warlock", "times": 1},
            "minimum": 1,
            "also_others_within_ft": 10,
        }
    ], found["blessing"]
    assert found["endurance"] == [
        {"family": "zero_hit_point_alternative", "hit_points": 1},
        {
            "family": "uses_until_rest",
            "uses": 1,
            "regained_on_finishing": ["long_rest"],
        },
    ], found["endurance"]
    assert found["ring"] == [{"family": "slowed_descent", "feet_per_round": 60}], found[
        "ring"
    ]
    assert found["families"] == {
        "/".join(ATH): ["advantage", "advantage", "progression_entry"],
        "/".join(HW): ["heroic_inspiration_turn_gain", "progression_entry"],
        "/".join(DOB): ["kill_temporary_hit_points", "progression_entry"],
        "/".join(RAGE_SAVE): ["zero_hit_point_save_option"],
    }, found["families"]
    assert found["handling"] == {
        **{
            "/".join(k): "mixed"
            for k in (ATH, HW, RALLY, THAUM, MAGI, FALL, DOB, ORC, RING)
        },
        "classes.fighter.champion.improved_critical/improved_critical": "mixed",
        "classes.fighter.champion.survivor/defy_death": "prose_bound",
        "classes.cleric.divine_order/protector": "mixed",
        "classes.druid.primal_order/warden": "mixed",
        "character_origins.orc/adrenaline_rush": "prose_bound",
    }, found["handling"]


# ---------------------------------------------------------------------------
# Native proofs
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


def _swap(key: tuple[str, str], match: Any, **changes: Any) -> Any:
    def comp(x: Any) -> Any:
        hit = [f for f in x.facts if match(f)]
        assert len(hit) == 1, key
        return dataclasses.replace(
            x,
            facts=tuple(
                dataclasses.replace(f, **changes) if f in hit else f for f in x.facts
            ),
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


def _without_claims(key: tuple[str, str], match: Any) -> Any:
    """Drop every claim of the one matching fact."""

    def edit(rep: Any) -> Any:
        (fact,) = [f for f in facts_on(rep, key) if match(f)]
        target = tuple(fact_target_key(*key, fact))
        kept = tuple(x for x in rep.provenance if tuple(x.target_key) != target)
        assert len(kept) < len(rep.provenance)
        return dataclasses.replace(rep, provenance=kept)

    return edit


def _applies(key: tuple[str, str], value: Any) -> Any:
    return lambda rep: _edit(
        rep, key, lambda x: dataclasses.replace(x, applies_when=value)
    )


def _is(cls: type) -> Any:
    return lambda f: type(f) is cls


def _fact(key: tuple[str, str], cls: type) -> Any:
    return lambda rep: [f for f in facts_on(rep, key) if type(f) is cls][0]


def _move(src: tuple[str, str], dst: tuple[str, str], cls: type) -> Any:
    def edit(rep: Any) -> Any:
        fact = _fact(src, cls)(rep)
        return _add(dst, fact)(_drop(src, _is(cls))(rep))

    return edit


def _second(key: tuple[str, str], cls: type, **changes: Any) -> Any:
    return lambda rep: _add(key, dataclasses.replace(_fact(key, cls)(rep), **changes))(
        rep
    )


GAIN, REGAIN, BONUS, FALLS, KILL, ALT, USES, ECONOMY, DESCENT = (
    HeroicInspirationTurnGainFact,
    TurnStartHitPointRegainFact,
    AbilityCheckBonusFact,
    FallDamageReductionFact,
    KillTemporaryHitPointsFact,
    ZeroHitPointAlternativeFact,
    UsesUntilRestFact,
    ActionEconomyFact,
    SlowedDescentFact,
)
ON_FEATURE = "sits only on a class feature"
PLACED = "sits only on a species, class feature or feat"
LEAST = "is below its least source-valid value"
NO_CLASS = "which is no class of this release"


def _drop_needle(family: str) -> str:
    return f"requires fact family '{family}', which the component does not carry"


#: Malformed variants, each of which native validation must refuse with a
#: finding holding the needle ("" is any finding).
MALFORMED: dict[str, tuple[Any, str]] = {
    "warrior_gain_on_a_species": (
        _move(HW, ORC, GAIN),
        f"heroic_inspiration_turn_gain {ON_FEATURE}",
    ),
    "warrior_gain_twice": (
        _second(HW, GAIN, during_combat=False),
        "states 2 heroic_inspiration_turn_gain facts",
    ),
    "rally_on_a_general_rule": (
        _move(RALLY, MONSTER_DEATH, REGAIN),
        f"turn_start_hit_point_regain {ON_FEATURE}",
    ),
    "rally_base_0": (_swap(RALLY, _is(REGAIN), base=0), LEAST),
    "rally_from_0_hit_points": (
        _swap(RALLY, _is(REGAIN), minimum_hit_points=0),
        LEAST,
    ),
    "thaumaturge_skill_of_another_ability": (
        _swap(THAUM, _is(BONUS), skills=(Skill.ARCANA, Skill.INSIGHT)),
        "a check bonus names each skill of its ability once, in skill order",
    ),
    "magician_skills_reversed": (
        _swap(MAGI, _is(BONUS), skills=(Skill.NATURE, Skill.ARCANA)),
        "a check bonus names each skill of its ability once, in skill order",
    ),
    "magician_minimum_0": (_swap(MAGI, _is(BONUS), minimum=0), LEAST),
    "thaumaturge_bonus_on_a_species": (
        _move(THAUM, ORC, BONUS),
        f"ability_check_bonus {ON_FEATURE}",
    ),
    "slow_fall_counts_no_class": (
        _swap(
            FALL,
            _is(FALLS),
            reduced_by=ClassLevelMultiple(
                class_record_key="classes.monk.slow_fall", times=5
            ),
        ),
        NO_CLASS,
    ),
    "slow_fall_times_0": (
        _swap(
            FALL,
            _is(FALLS),
            reduced_by=ClassLevelMultiple(class_record_key="classes.monk", times=0),
        ),
        LEAST,
    ),
    "slow_fall_on_a_general_rule": (
        _move(FALL, MONSTER_DEATH, FALLS),
        f"fall_damage_reduction {ON_FEATURE}",
    ),
    "blessing_counts_no_class": (
        _swap(
            DOB,
            _is(KILL),
            plus_level=ClassLevelMultiple(
                class_record_key="character_origins.orc", times=1
            ),
        ),
        NO_CLASS,
    ),
    "blessing_within_0_feet": (_swap(DOB, _is(KILL), also_others_within_ft=0), LEAST),
    "blessing_twice": (
        _second(DOB, KILL, also_others_within_ft=None),
        "states 2 kill_temporary_hit_points facts",
    ),
    "endurance_on_a_general_rule": (
        _move(ORC, MONSTER_DEATH, ALT),
        f"zero_hit_point_alternative {PLACED}",
    ),
    "endurance_uses_on_a_general_rule": (
        _move(ORC, MONSTER_DEATH, USES),
        f"uses_until_rest {PLACED}",
    ),
    "endurance_0_hit_points": (_swap(ORC, _is(ALT), hit_points=0), LEAST),
    "endurance_regained_on_no_rest": (
        _swap(ORC, _is(USES), regained_on_finishing=()),
        "uses come back on finishing each named rest once, in rest order",
    ),
    "warrior_gain_dropped": (
        _drop(HW, _is(GAIN)),
        _drop_needle("heroic_inspiration_turn_gain"),
    ),
    "rally_dropped": (
        _drop(RALLY, _is(REGAIN)),
        _drop_needle("turn_start_hit_point_regain"),
    ),
    "magician_bonus_dropped": (
        _drop(MAGI, _is(BONUS)),
        _drop_needle("ability_check_bonus"),
    ),
    "slow_fall_reaction_dropped": (
        _drop(FALL, _is(ECONOMY)),
        _drop_needle("action_economy"),
    ),
    "blessing_dropped": (
        _drop(DOB, _is(KILL)),
        _drop_needle("kill_temporary_hit_points"),
    ),
    "endurance_uses_dropped": (
        _drop(ORC, _is(USES)),
        _drop_needle("uses_until_rest"),
    ),
    "ring_on_a_class_feature": (
        _move(RING, FALL, DESCENT),
        "slowed_descent sits only on a magic item",
    ),
    "ring_twice": (
        _second(RING, DESCENT, feet_per_round=30),
        "states 2 slowed_descent facts",
    ),
    "ring_0_feet": (_swap(RING, _is(DESCENT), feet_per_round=0), LEAST),
    "ring_dropped": (_drop(RING, _is(DESCENT)), _drop_needle("slowed_descent")),
    "athlete_athletics_without_its_claims": (
        _without_claims(
            ATH,
            lambda f: type(f) is AdvantageFact
            and fact_payload(f)["roll"]["context"] == "ability_check",
        ),
        "",
    ),
    "rally_without_its_claims": (_without_claims(RALLY, _is(REGAIN)), ""),
    "endurance_without_its_claims": (_without_claims(ORC, _is(ALT)), ""),
}
#: No applicability probe: C24 sets no component applicability.
PROBES: dict[str, Any] = {}


def schema_35_refusals(rep: Any) -> dict[str, Any]:
    new = [f for _, f in new_family_facts(rep)]
    # C23's facts on C23's own components: the same payloads recur elsewhere.
    c23 = pinned_json(C23_CANDIDATE)["facts"]
    kept = {(f["record_key"], f["component_key"], canon(f["fact"])) for f in c23}
    old = [
        f
        for x in rep.components
        for f in x.all_facts()
        if (x.record_key, x.semantic_key, canon(fact_payload(f))) in kept
    ]
    whole = schema_binding_violations(rep, BASE_SCHEMA)
    reused = [f for f in facts_on(rep, ATH) if type(f) is AdvantageFact] + [
        f for f in facts_on(rep, FALL) if type(f) is ECONOMY
    ]
    return {
        "reused_family_facts": len(reused),
        "every_reused_family_fact_admitted_under_35_and_36": not any(
            post_schema_3_violations(f, v)
            for f in reused
            for v in (BASE_SCHEMA[0], SCHEMA[0])
        ),
        "schema_36_family_facts": len(new),
        "every_new_family_fact_refused_under_35": all(
            post_schema_3_violations(f, BASE_SCHEMA[0]) for f in new
        ),
        "every_new_family_fact_admitted_under_36": not any(
            post_schema_3_violations(f, SCHEMA[0]) for f in new
        ),
        "c23_facts": len(old),
        "every_c23_fact_admitted_under_35_and_36": not any(
            post_schema_3_violations(f, v)
            for f in old
            for v in (BASE_SCHEMA[0], SCHEMA[0])
        ),
        "preview_declared_at_35_violations": len(whole),
        "preview_declared_at_35_first": whole[:2],
        "preview_declared_at_36_violations": len(
            schema_binding_violations(rep, SCHEMA)
        ),
    }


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
                for name, (editor, needle) in MALFORMED.items():
                    bad = dataclasses.replace(
                        candidate, representation=editor(candidate.representation)
                    )
                    found = list(validate_candidate(bad, corpus))
                    refused[name] = {
                        "findings": len(found),
                        "refused_for": [x for x in found if needle in x][:3],
                    }
                    print("control", name, len(found), flush=True)
                out["malformed_variants"] = refused
                probes = {}
                for name, editor in PROBES.items():
                    bad = dataclasses.replace(
                        candidate, representation=editor(candidate.representation)
                    )
                    probes[name] = list(validate_candidate(bad, corpus))[:3]
                out["applicability_probes_findings"] = probes
                out["schema_35_declaration"] = schema_35_refusals(
                    candidate.representation
                )
                out["feature_cases"] = feature_cases(candidate.representation)
                ids = {}
                for tag, x in (("preview", preview), ("c23_lifted", lifted)):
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
                    s, ids["c23_lifted"].projection_uuid, preview.oracle
                )
                back = run_publication_gate(
                    s, ids["preview"].projection_uuid, lifted.oracle
                )
                still = run_publication_gate(
                    s, ids["c23_lifted"].projection_uuid, lifted.oracle
                )
                out.update(
                    projection=str(ids["preview"].projection_uuid),
                    payload_hash=ids["preview"].payload_hash,
                    c23_lifted_projection=str(ids["c23_lifted"].projection_uuid),
                    c23_lifted_payload_hash=ids["c23_lifted"].payload_hash,
                    own_gate_passed=own.passed and not own.failures,
                    own_gate_failures=[f.detail for f in own.failures][:5],
                    c23_lifted_refused_against_preview=not cross.passed,
                    preview_refused_against_c23_lifted=not back.passed,
                    c23_lifted_own_gate_passes=still.passed and not still.failures,
                )
        finally:
            engine.dispose()
    return out


def assert_native(nat: dict[str, Any]) -> None:
    assert not nat["validate_candidate_findings"], nat["validate_candidate_findings"][
        :5
    ]
    assert set(nat["malformed_variants"]) == set(MALFORMED)
    assert all(v["refused_for"] for v in nat["malformed_variants"].values()), {
        k: v for k, v in nat["malformed_variants"].items() if not v["refused_for"]
    }
    s35 = nat["schema_35_declaration"]
    assert s35["schema_36_family_facts"] == sum(NEW_TYPES.values())
    assert s35["c23_facts"] == 11
    # Remarkable Athlete's two Advantages and Slow Fall's Reaction.
    assert s35["reused_family_facts"] == 3
    assert s35["every_reused_family_fact_admitted_under_35_and_36"]
    assert s35["every_new_family_fact_refused_under_35"]
    assert s35["every_new_family_fact_admitted_under_36"]
    assert s35["every_c23_fact_admitted_under_35_and_36"]
    assert s35["preview_declared_at_35_violations"] > 0
    assert s35["preview_declared_at_36_violations"] == 0
    assert_cases(nat["feature_cases"])
    assert (
        nat["preview_reconstruction_clean"] and nat["c23_lifted_reconstruction_clean"]
    )
    assert nat["own_gate_passed"] and nat["c23_lifted_own_gate_passes"]
    assert nat["c23_lifted_refused_against_preview"]
    assert nat["preview_refused_against_c23_lifted"]
    assert len({nat["projection"], nat["c23_lifted_projection"], BASE_PROJECTION}) == 3


def older_schemas(
    base: AcceptedInputs, accepted: dict[str, MechanicalProposal]
) -> tuple[AcceptedInputs, dict[str, Any]]:
    """Everything accepted under an earlier schema reads unchanged under 36."""
    proof = verify_lift(lift_for(BASE_SCHEMA, SCHEMA), base.oracle.representation)
    lifted, records = lift_accepted_inputs(base, SCHEMA)
    anchored = sorted({(a.schema_version, a.schema_hash) for a in base.schema_anchors})
    return lifted, {
        "verify_lift": {
            "lift_id": proof.lift_id,
            "from": [proof.from_version, proof.from_hash],
            "to": [proof.to_version, proof.to_hash],
            "verified_collections": list(proof.verified_collections),
        },
        "c23_lift_ids": [r.lift_id for r in records],
        "c23_lifted_representation_unchanged": all(
            getattr(lifted.oracle.representation, f)
            == getattr(base.oracle.representation, f)
            for f in COLLECTIONS
        ),
        "c23_as_committed_is_legal_under_35_and_under_36": not (
            schema_binding_violations(base.oracle.representation, BASE_SCHEMA)
            or schema_binding_violations(base.oracle.representation, SCHEMA)
        ),
        "anchored_schemas_and_their_lift_paths_to_36": {
            version: [step.lift_id for step in lift_path((version, digest), SCHEMA)]
            for version, digest in anchored
        },
        "accepted_proposals_declared_schema": {
            b: p.schema_version for b, p in accepted.items()
        },
    }


def assert_older(older: dict[str, Any]) -> None:
    assert older["verify_lift"]["lift_id"] == LIFT_ID
    assert older["verify_lift"]["verified_collections"] == sorted(COLLECTIONS)
    assert older["c23_lift_ids"] == [LIFT_ID]
    assert older["c23_lifted_representation_unchanged"]
    assert older["c23_as_committed_is_legal_under_35_and_under_36"]
    paths = older["anchored_schemas_and_their_lift_paths_to_36"]
    assert all(p and p[-1] == LIFT_ID for p in paths.values()), paths
    assert older["accepted_proposals_declared_schema"] == {
        b: v[2] for b, v in ACCEPTED.items()
    }


def oracle_files() -> dict[str, str]:
    return {
        p.name: sha(p.read_bytes()) for p in sorted(COMMITTED_ORACLE_DIR.glob("*.json"))
    }


def readers(old: Any, new: Any, facts: list[Any]) -> dict[str, Any]:
    """The delivered readers of the touched records pick facts by type, so the
    inputs they can see are compared directly: every fact on every component
    of the touched records and the Barbarian, the candidate's own removed from
    the preview."""
    added = collections.Counter(
        (f"{r['key'][0]}/{r['key'][1]}", canon(r["payload"])) for r in facts
    )

    def visible(index: Any) -> collections.Counter[tuple[str, str]]:
        seen: collections.Counter[tuple[str, str]] = collections.Counter()
        for key in (*TOUCHED_RECORDS, SIBLINGS[0][0]):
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
    """Recorded C23 is still the selected, certified successor under the
    schema-36 build, what the delivered readers see, and what a recording of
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
    c23 = sha(SUCCESSOR.read_bytes())
    out: dict[str, Any] = {
        "selected_is_recorded_c23_byte_for_byte": serialize_accepted_inputs(selected)
        == SUCCESSOR.read_bytes(),
        "selected_declares_schema_35_under_the_schema_36_build": (
            selected.oracle.schema_version,
            selected.oracle.schema_hash,
        )
        == BASE_SCHEMA,
        "selected_oracle_identity": oracle_identity(selected.oracle),
        "c23_not_superseded": c23 not in SUPERSEDED_ORACLE_SHA256,
        "c23_is_the_only_unsuperseded_claimant": [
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
        and not any("c24" in n.lower() for n in oracle_files()),
        "certified_release": [str(x) for x in CERTIFIED_RELEASE],
        "selector_files_sha256": {
            f: sha((SANDBOX / f).read_bytes()) for f in SELECTOR_FILES
        },
    }
    for tag, inputs in (("c23", selected), ("preview", preview)):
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
    return out


def assert_selection(sel: dict[str, Any]) -> None:
    assert sel["selected_is_recorded_c23_byte_for_byte"] and sel["c23_not_superseded"]
    assert sel["selected_declares_schema_35_under_the_schema_36_build"]
    assert sel["selected_oracle_identity"] == BASE_ORACLE_IDENTITY
    assert sel["c23_is_the_only_unsuperseded_claimant"]
    assert sel["preview_not_in_committed_oracles"]
    assert sel["certified_release"][2] == BASE_PROJECTION
    assert sel["c23"]["equals_certified_release"]
    assert "incompatible_certification" not in sel["c23"]["certify"].values()
    assert not sel["preview"]["equals_certified_release"]
    assert set(sel["preview"]["certify"].values()) == {"incompatible_certification"}
    r = sel["readers"]
    assert r["every_other_fact_on_the_touched_records_identical"], r
    assert sel["records_with_changed_components"] == TOUCHED_RECORDS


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


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--sandbox", type=Path, required=True)
    parser.add_argument("--items", type=Path, required=True)
    parser.add_argument("--origins", type=Path, required=True)
    parser.add_argument("--classes", type=Path, required=True)
    parser.add_argument("--dry", action="store_true")
    args = parser.parse_args()
    assert args.sandbox.resolve() == SANDBOX
    t0 = time.monotonic()
    where = checkout()
    sandboxed = sandbox_proof()
    assert sandboxed["only_the_pinned_files_differ"], sandboxed
    assert sandboxed["pinned_files_match"], sandboxed
    loaded = sorted(
        n
        for n, m in sys.modules.items()
        if n.startswith("afterworlds")
        and getattr(m, "__file__", None)
        and not Path(m.__file__).resolve().is_relative_to(SANDBOX)
    )
    assert not loaded, loaded
    bind_candidate(C24)
    for p, digest in PINS.items():
        assert sha(p.read_bytes()) == digest, p
    oracles_before = oracle_files()
    selectors_before = {f: sha((SANDBOX / f).read_bytes()) for f in SELECTOR_FILES}
    accepted = private_inputs(
        args.inputs,
        {
            "magic-items": args.items,
            "character-origins-feats": args.origins,
            "classes": args.classes,
        },
    )
    swept = sweep()
    assert_swept(swept)
    facts = rows()
    base = load_accepted_inputs(SUCCESSOR)
    assert (base.oracle.schema_version, base.oracle.schema_hash) == BASE_SCHEMA
    assert oracle_identity(base.oracle) == BASE_ORACLE_IDENTITY
    built = build(base, accepted, facts)
    found_spans = {(r["key"], r["payload"]["family"]): r["spans"] for r in facts}
    if args.dry:
        print(
            json.dumps(
                {
                    "dry": "pins, sandbox, sweep, candidate round trip, span search, "
                    "anchors",
                    "checkout": where,
                    "sandbox": sandboxed,
                    "sweep": swept,
                    "spans_pinned": found_spans == SPANS,
                    "spans_found": {
                        f"{'/'.join(k[0])}:{k[1]}": list(v)
                        for k, v in sorted(found_spans.items())
                    },
                    **{b: v[2] for b, v in built.items()},
                },
                indent=1,
            )
        )
        return
    assert found_spans == SPANS, found_spans
    rendered = {b: render(v[1]).encode("utf-8") for b, v in built.items()}
    preview = chain(base, built)
    data = serialize_accepted_inputs(preview)
    print("built", round(time.monotonic() - t0), "s", flush=True)
    print("preview", emit(PREVIEW, data), sha(data), flush=True)
    for b, text in rendered.items():
        path = HERE / f"preview/{b}-C24-PROPOSAL.json"
        print("proposal", b, emit(path, text), sha(text), flush=True)
        assert proposal_identity(load_proposal(path)) == proposal_identity(built[b][1])
    back = load_accepted_inputs(PREVIEW)
    assert serialize_accepted_inputs(back) == data
    pres = preserved(base, data, back, facts)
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
                    "file": FROM_PACKET[b],
                    "rendered_sha256": v[0],
                    "proposal_identity": v[1],
                    "declared_schema": v[2],
                }
                for b, v in ACCEPTED.items()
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
    for private in (
        args.inputs,
        args.sandbox,
        args.items,
        args.origins,
        args.classes,
        REPO,
    ):
        if private.resolve().as_posix() in text or str(private.resolve()) in text:
            raise AssertionError("a private or absolute path reached the report")
    # Not evidence: the unasserted report, so a failed proof can be read.
    (PREVIEW.parent / "c24-preview.unasserted.json").write_text(
        text, "utf-8", newline="\n"
    )
    assert_control(replay)
    assert_preserved(pres)
    assert_older(older)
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
