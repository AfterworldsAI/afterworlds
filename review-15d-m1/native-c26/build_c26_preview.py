"""CRD Issue 15d -- native SIMULATED preview of raw candidate C26.

REVIEW MATERIAL ONLY: not an Owner acceptance, recording, publication or
activation. Run from a checkout of the pinned revision, with the schema-38
sandbox built beside it (``README.md``, "Sandbox"):

    python review-15d-m1/native-c26/build_c26_preview.py --inputs PRIVATE_DIR \
        --sandbox SANDBOX_SRC --monsters MONSTERS_C21_PROPOSAL \
        --feats FEATS_C24_PROPOSAL --classes CLASSES_C25_PROPOSAL [--dry]

Construction (``native-c25/build_c25_preview.py``, adapted to C26):

* code: schema 38 is not in the shared tree (recorded C25 stays selected
  there). The builder imports ``afterworlds`` from SANDBOX_SRC, a copy of
  ``src`` at revision ``REV`` that differs from it in exactly the four files
  pinned in ``SANDBOX_PINS`` (``schema38.patch``); every other file is proved
  byte-identical to ``REV``'s committed blobs before anything runs;
* prior: the recorded C25 successor ``srd-5-2-1-corpus-8781d4e0-a3b-c25.json``
  at schema 37, read only;
* three touched batches, in the base's anchor order: ``monsters`` (Troll
  Loathsome Limbs), ``character-origins-feats`` (the four Fighting Style
  feats) and ``classes`` (the Fighter, Paladin and Ranger Fighting Style,
  Champion Additional Fighting Style, Blessed Warrior, Druidic Warrior). 15
  facts on 15 components: 13 move prose_bound -> mixed, 2 already mixed gain
  theirs. Each batch's accepted proposal is the rendered proposal of the
  packet that last changed it (C21, C24, C25), pinned by digest and
  identity-matched to the base's schema anchor;
* one contextual provenance claim per fact and source span, and one
  ExpectedRule per component and family;
* each batch is excised claim-based (``scripts/excise.py``, unchanged) and its
  new proposal accepted natively with SIMULATED evidence. The proposals declare
  schema 38, so native acceptance verifies and records ``5d-lift-schema-37-to-38``;
* control: the same chain with nothing added gives back recorded C25, lifted.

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
#: The C5/C8/.../C24 native scripts, used in place and unchanged (pinned).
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
#: The revision the sandbox is a copy of (the C26 branch's base, #258).
REV = "ee8e56a7"
#: The four files the sandbox changes, by SHA-256 of the schema-38 file.
SANDBOX_PINS = {
    "afterworlds/ingestion/mechanical/representation.py": "126a8c0ac051850e74f4f902da47dabea0660c68abd9719ec4a36af0182d8971",  # noqa: E501  # pragma: allowlist secret
    "afterworlds/ingestion/mechanical/projection.py": "0e0efa989c02945c93f34b76e7e69153827b16a10c15919d933b05f66d449fbf",  # noqa: E501  # pragma: allowlist secret
    "afterworlds/ingestion/mechanical/schema_lift.py": "dd76113a26332280fe744d4fe5063bbba3e8ded591f0e78bf51578d1f2401727",  # noqa: E501  # pragma: allowlist secret
    "afterworlds/ingestion/mechanical/validation.py": "5c888440687029e4f9e36419d160aaa0da412cbe81d19ed8cc624e69b680f936",  # noqa: E501  # pragma: allowlist secret
}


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
    tree, at = {}, 0
    for n in names:
        eol = out.index(b"\n", at)
        size = int(out[at:eol].split()[2])
        body = out[eol + 1 : eol + 1 + size]
        tree[n[len("src/") :]] = hashlib.sha256(body).hexdigest()
        at = eol + 1 + size + 1
    return tree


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
    ArmorCategory,
    ArmoredArmorClassBonusFact,
    ComponentReference,
    CreatureEntryUsageFact,
    CreatureLimbSeveranceFact,
    DamageDieFloorFact,
    EntrySection,
    ExtraAttackAbilityDamageFact,
    FightingStyleCantripOptionFact,
    FightingStyleFeatChoiceFact,
    FightingStyleFeatFact,
    LightExtraAttackFact,
    ProvenanceClaim,
    ProvenanceRole,
    ProvenanceTargetKind,
    WeaponAttackRollBonusFact,
    WeaponProperty,
    fact_from_payload,
    fact_invariant_violations,
    fact_payload,
    fact_target_key,
    post_schema_3_violations,
    representation_schema_hash,
)
from afterworlds.ingestion.mechanical.schema_lift import (  # noqa: E402
    SCHEMA_37_HASH,
    SCHEMA_37_VERSION,
    SCHEMA_38_HASH,
    SCHEMA_38_VERSION,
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
    "5d-representation-schema-38",
    "b919a86fb31928555013ec9f93d635041c6ed35b0e5984fedc35809b9f803f29",  # pragma: allowlist secret  # noqa: E501
)
#: The recorded schema 37 is the frozen, registered lift source.
BASE_SCHEMA = (
    "5d-representation-schema-37",
    "10d8d40c70a181687ec4c9b00d59e9b75819c6f3234f5fe3b702489810a793ac",  # pragma: allowlist secret  # noqa: E501
)
assert (REPRESENTATION_SCHEMA_VERSION, representation_schema_hash()) == SCHEMA
assert (SCHEMA_38_VERSION, SCHEMA_38_HASH) == SCHEMA
assert (SCHEMA_37_VERSION, SCHEMA_37_HASH) == BASE_SCHEMA
LIFT_ID = "5d-lift-schema-37-to-38"
PRIOR_LIFT_ID = "5d-lift-schema-36-to-37"

#: SHA-256 of the committed ``oracles/srd-5-2-1-corpus-8781d4e0-a3b-c25.json``.
BASE_SHA256 = "f0bb90a4f05dd71eda554cbcb6174cc8aeced30c239becb13bb3c16a5839d54c"  # noqa: E501  # pragma: allowlist secret
#: ``oracle_identity`` of recorded C25.
BASE_ORACLE_IDENTITY = "64c513fe2938d4d81082920d8be920fad0c11b181a6a8094b71780369b1c4482"  # noqa: E501  # pragma: allowlist secret
#: Recorded C25's projection UUID (``CERTIFIED_RELEASE[2]``).
BASE_PROJECTION = "bca371d8-c6cb-56de-a846-c5a08bf1e119"

SUCCESSOR = COMMITTED_ORACLE_DIR / "srd-5-2-1-corpus-8781d4e0-a3b-c25.json"
#: The same file in the shared tree, which the sandbox copy must equal.
SHARED_SUCCESSOR = (
    REPO / "src/afterworlds/ingestion/mechanical/oracles" / SUCCESSOR.name
)
CAND = HERE / "candidate"
C26 = CAND / "c26.json"
C25_CANDIDATE = HERE.parent / "candidate-c25/c25.json"
SCRIPT_PINS = {
    "common.py": "20761dc0f9e13007cbb7270dae6fad7ba6d122899aa2e30ea03e0153369d9b07",  # noqa: E501  # pragma: allowlist secret
    "excise.py": "80a177b3787ba563156bf7994759729c91af8fe699a429ce9ec2fbe29f0162a3",  # noqa: E501  # pragma: allowlist secret
}
#: Pinned: the recorded C25 successor (sandbox and shared copies), the C25
#: candidate, the native scripts, and (from the candidate's own pins, in
#: ``bind_candidate``) the SRD sources and the raw C26 candidate.
PINS: dict[Path, str] = {
    SUCCESSOR: BASE_SHA256,
    SHARED_SUCCESSOR: BASE_SHA256,
    C25_CANDIDATE: "3435a95732131d86d15a0b089c6818bc208d7f7dec780b9391d8bee17fca1974",  # noqa: E501  # pragma: allowlist secret
    **{SCRIPTS / n: d for n, d in SCRIPT_PINS.items()},
}
CANDIDATE: dict[str, Any] = {}

#: The accepted proposal each touched batch is recorded from, in the base's
#: anchor order: rendered SHA-256, proposal identity, declared schema.
ACCEPTED: dict[str, tuple[str, str, str]] = {
    "monsters": (
        "6dc16a561459b1689e9afd141af438b0e3cfacd17db92b3d1a11a2e68329bad1",  # pragma: allowlist secret  # noqa: E501
        "6362b43fced5015afe7724c9d2bf33faad143f5da85067706fba687957d0b1dd",  # pragma: allowlist secret  # noqa: E501
        "5d-representation-schema-33",
    ),
    "character-origins-feats": (
        "f4319619f2cf0b3f45f59ad27c9c4b5ff8ef40d0c5cf3c9d0c8dbcc812780d8a",  # pragma: allowlist secret  # noqa: E501
        "ad3f739ba6a5d36b7ebab1dd245d0e6195b41b7f724730435b5dbbd35ae128b0",  # pragma: allowlist secret  # noqa: E501
        "5d-representation-schema-36",
    ),
    "classes": (
        "2bd1ed584d677b776e2db2c8621dcfd57cb1d6e229a6761c2ae5645b183bc640",  # pragma: allowlist secret  # noqa: E501
        "abc143bbe3b5e5199008ba32d38cfdc3b9bcef1e0cd3ffd18a0e9be8de73fdb4",  # pragma: allowlist secret  # noqa: E501
        "5d-representation-schema-37",
    ),
}
FROM_PACKET = {
    "monsters": "monsters-C21-PROPOSAL.json (the C21 packet's rendered output)",
    "character-origins-feats": (
        "character-origins-feats-C24-PROPOSAL.json (the C24 packet's rendered output)"
    ),
    "classes": "classes-C25-PROPOSAL.json (the C25 packet's rendered output)",
}
#: The record-key prefix each touched batch's candidate components carry.
PREFIX = {
    "monsters": ("monsters.",),
    "character-origins-feats": ("feats.",),
    "classes": ("classes.",),
}
STORE_LEAVES_SHA256 = "700b502bfd8091350677eb2ff8fe9263839829dc73638e0180ec2207c0f542f7"  # pragma: allowlist secret  # noqa: E501
#: Files whose content decides which successor is selected and shipped.
SELECTOR_FILES = (
    "afterworlds/ingestion/mechanical/oracle.py",
    "afterworlds/pipeline/rpg/capability.py",
)

PREVIEW = HERE / "preview/srd-5-2-1-corpus-8781d4e0-a3b-c26-PREVIEW.json"
REPORT = HERE / "reports/c26-preview.json"
ORIGIN = (
    "CRD Issue 15d C26 native preview (review only): the accepted {batch} "
    "proposal {identity} with its raw C26 facts ({what}), at schema 38"
)
ORIGIN_WHAT = {
    "monsters": "Troll Loathsome Limbs",
    "character-origins-feats": "the four Fighting Style feats",
    "classes": "Fighting Style, Additional Fighting Style, Blessed Warrior and "
    "Druidic Warrior",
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
SIMULATED_AT = "2026-12-20T00:00:00Z"
SIMULATED_RULE = (
    "SIMULATION ONLY - CRD Issue 15d C26 native preview; not an Owner "
    "acceptance or authorization"
)
#: The schema-38 families, and how many facts of each C26 adds.
NEW_TYPES = {
    ArmoredArmorClassBonusFact: 1,
    CreatureLimbSeveranceFact: 1,
    DamageDieFloorFact: 1,
    ExtraAttackAbilityDamageFact: 1,
    FightingStyleCantripOptionFact: 2,
    FightingStyleFeatFact: 4,
    FightingStyleFeatChoiceFact: 4,
    WeaponAttackRollBonusFact: 1,
}
FAMILIES = {cls.FAMILY.value: n for cls, n in NEW_TYPES.items()}
#: C26 reuses no accepted family.
REUSED: dict[str, int] = {}
FACTS, COMPONENTS, MOVES = 15, 15, 13
#: The number of C25 facts, each kept byte-identical.
PRIOR_FACTS = 8
STYLE_FEATS = ("archery", "defense", "great_weapon_fighting", "two_weapon_fighting")
CATEGORY = {f: (f"feats.{f}", "category") for f in STYLE_FEATS}
ARCHERY, DEFENSE, GWF, TWF = ((f"feats.{f}", f) for f in STYLE_FEATS)
FIGHTER = ("classes.fighter.fighting_style", "fighting_style")
PALADIN = ("classes.paladin.fighting_style", "fighting_style")
RANGER = ("classes.ranger.fighting_style", "fighting_style")
CHAMPION = (
    "classes.fighter.champion.additional_fighting_style",
    "additional_fighting_style",
)
BLESSED = ("classes.paladin.fighting_style", "blessed_warrior")
DRUIDIC = ("classes.ranger.fighting_style", "druidic_warrior")
TROLL = ("monsters.troll.troll", "traits")
LIMB = "monsters.troll.troll_limb"
#: The accepted (C20) Light property rule, whose extra attack TWF names.
LIGHT = ("equipment.weapons.light", "light")
#: The accepted X/Day rule the Troll's 4/Day regains by.
LIMITED_USAGE = ("monsters.parts_of_a_stat_block", "limited_usage")
#: A general rule, recorded in C21, for placement probes.
MONSTER_DEATH = ("play.damage_and_healing", "monster_death")
#: An accepted class feature with no C26 fact, for placement probes.
RAGE = ("classes.barbarian.rage", "rage")
BATCH_OF: dict[tuple[str, str], str] = {}
ALREADY_MIXED: list[tuple[str, str]] = []
MOVED: list[tuple[str, str]] = []
TOUCHED_RECORDS: list[str] = []
#: No applicability: every C26 condition is typed on its fact.
APPLIES: dict[tuple[str, str], Any] = {}
#: The spans each component's facts are claimed on (found by search, then held
#: to these).
SPANS: dict[tuple[tuple[str, str], str], tuple[str, ...]] = {
    (CATEGORY["archery"], "fighting_style_feat"): (
        "2dd167f5-41d4-5eb9-9a40-67b883f3d71b",
    ),
    (CATEGORY["defense"], "fighting_style_feat"): (
        "ff022822-07a0-5713-b719-b8a44453495e",
    ),
    (CATEGORY["great_weapon_fighting"], "fighting_style_feat"): (
        "78327fd7-28da-5335-abdb-d3474b853644",
    ),
    (CATEGORY["two_weapon_fighting"], "fighting_style_feat"): (
        "19c01b55-2645-558f-aba0-a7ac63b191b0",
    ),
    (ARCHERY, "weapon_attack_roll_bonus"): ("20c0f2e2-3999-5d8d-9d71-b5023685c303",),
    (DEFENSE, "armored_armor_class_bonus"): ("2a059eb3-5786-5254-99b0-fe309002b2f7",),
    (GWF, "damage_die_floor"): ("6c86f7ed-ba3d-5c7e-a376-3b25ca814722",),
    (TWF, "extra_attack_ability_damage"): ("b62effb9-feab-5b33-ae20-0e00a60b2c8a",),
    (FIGHTER, "fighting_style_feat_choice"): (
        "9d43d7aa-3566-5ea1-aa98-66e8df4c3240",
        "eae0ef0c-b3c2-53cb-82a3-3a83bfb4d86b",
    ),
    (PALADIN, "fighting_style_feat_choice"): ("b0e953b6-152c-537a-9da5-387c865752fd",),
    (RANGER, "fighting_style_feat_choice"): ("942ffff1-e538-5c1c-a4c6-86b7dcd63a8f",),
    (CHAMPION, "fighting_style_feat_choice"): ("19a18304-5858-54e0-bc36-2b73c35db4ad",),
    (BLESSED, "fighting_style_cantrip_option"): (
        "544891f4-9ad2-5358-a5d6-09eced909816",
    ),
    (DRUIDIC, "fighting_style_cantrip_option"): (
        "7284363c-7349-5588-a95e-5de8c3bb76b4",
    ),
    (TROLL, "creature_limb_severance"): ("f8ed53ee-0f67-55b5-9b16-3bbc47c046e5",),
}
#: Accepted siblings that must stay byte-identical: the Light rule TWF names,
#: the X/Day rule, the Troll Limb, the three classes' progressions, Rage and
#: the general rule probed.
SIBLINGS = (
    LIGHT,
    LIMITED_USAGE,
    (LIMB, "traits"),
    ("classes.fighter", "progression"),
    ("classes.paladin", "progression"),
    ("classes.ranger", "progression"),
    RAGE,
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
    assert path.resolve() == C26.resolve(), path
    CANDIDATE.update(cand)
    assert CANDIDATE["baseline"]["schema"] == BASE_SCHEMA[0]
    assert CANDIDATE["baseline"]["oracle"] == SUCCESSOR.name
    assert CANDIDATE["anchored_successor_sha256"] == BASE_SHA256
    assert CANDIDATE["schema_delta"]["to"] == SCHEMA[0]
    assert CANDIDATE["schema_delta"]["new_families"] == sorted(FAMILIES)
    assert CANDIDATE["schema_delta"]["reused_families"] == sorted(REUSED)
    assert CANDIDATE["schema_delta"]["new_vocabulary_members"] == {}
    # Each batch's accepted render, named by SHA and identity.
    assert sorted(
        (r["batch"], r["rendered_sha256"], r["identity"], r["schema"])
        for r in CANDIDATE["accepted_proposals"]
    ) == sorted((b, *v) for b, v in ACCEPTED.items())
    assert "recovered_authority" not in CANDIDATE
    # No C26 target carries an irreducibility reason.
    assert CANDIDATE["reasons_kept"] == []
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
    PINS[C26] = sha(path.read_bytes())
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
    """Each typed line against the candidate's left-prose list; C25's left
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
    c25 = pinned_json(C25_CANDIDATE)
    inherited = CANDIDATE["left_prose_bound"][: len(c25["left_prose_bound"])]
    own = CANDIDATE["left_prose_bound"][len(c25["left_prose_bound"]) :]
    files = sorted({f["source"]["file"] for f in CANDIDATE["facts"]})
    deferred = json.dumps(CANDIDATE["not_in_this_candidate"])
    return {
        "typed_lines_per_file": {f: len(typed(f)) for f in files},
        # A line typed in part keeps its other clauses as prose, in C26's own
        # entries; no line an earlier candidate left as prose is typed here.
        "partly_typed_lines": {
            f: sorted(typed(f) & listed(f, own))
            for f in files
            if typed(f) & listed(f, own)
        },
        "no_inherited_left_prose_line_is_typed": all(
            not typed(f) & listed(f, inherited) for f in files
        ),
        "c25_left_prose_kept_whole": inherited == c25["left_prose_bound"],
        "own_left_prose_is_the_cross_references_advice_and_restated_troll_turn": [
            (g["file"], g["lines"]) for g in own
        ]
        == [
            ("classes.md", [4715]),
            ("classes.md", [5578, 6362]),
            ("classes.md", [5580, 6364]),
            ("monsters-A-Z.md", [17246]),
        ],
        "deferrals_named": all(
            x in deferred
            for x in (
                "taken once",
                "Troll Regeneration",
                "Troll Limb stat block",
                "X/Day",
                "Magic Resistance",
                "Troll Spawn",
            )
        ),
        "readings_named": {
            "style_feat_prerequisite_holds_with_the_option",
            "archery_is_the_weapons_range_class",
            "gwf_every_damage_die",
            "twf_through_nick",
            "fighter_replacement_scope",
            "option_instead_of_the_feat",
            "limbs_checked_at_every_turn_end",
            "limbs_bloodied_includes_zero",
            "limbs_exhaustion_per_missing_limb",
            "limbs_regrow_on_next_regain",
            "limb_severed_off_the_trolls_turn",
        }
        <= set(CANDIDATE["readings_to_check"]),
        # No Owner decision and no Codex determination: SRD text and the
        # standing 15d default only.
        "only_the_standing_default_ruling": set(CANDIDATE["rulings"])
        == {"default_for_15d"}
        and CANDIDATE["determinations"] == {},
        "no_missing_authority_left": "missing_authority" not in CANDIDATE,
        "no_recovered_authority": "recovered_authority" not in CANDIDATE,
        "c25_loathsome_limbs_deferral_superseded": [
            (e["file"], e["lines"]) for e in CANDIDATE["supersedes_deferrals"]
        ]
        == [("monsters-A-Z.md", [17246])]
        and "C25" in CANDIDATE["supersedes_deferrals"][0]["deferred_by"]
        and any(
            e.get("file") == "monsters-A-Z.md" and e.get("lines") == [17246]
            for e in c25["not_in_this_candidate"]
        ),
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
            "accepted_proposal_legal_under_schema_38": not schema_binding_violations(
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
    38 and otherwise unchanged, chained the same way, must give back recorded
    C25 lifted to schema 38."""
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
        "c25_lifted_oracle_identity": oracle_identity(lifted.oracle),
        "oracle_identity_equals_c25_lifted": oracle_identity(replayed.oracle)
        == oracle_identity(lifted.oracle),
        "everything_outside_acceptance_equals_c25_lifted": _outside_acceptance(
            serialize_accepted_inputs(replayed)
        )
        == _outside_acceptance(serialize_accepted_inputs(lifted)),
        "representation_equals_recorded_c25": all(
            set(getattr(replayed.oracle.representation, f))
            == set(getattr(base.oracle.representation, f))
            for f in COLLECTIONS
        ),
        "lifts": [lf.lift_id for lf in replayed.lifts][-2:],
    }


def assert_control(con: dict[str, Any]) -> None:
    assert con["oracle_identity_equals_c25_lifted"], con
    assert con["everything_outside_acceptance_equals_c25_lifted"]
    assert con["representation_equals_recorded_c25"]
    assert con["lifts"] == [PRIOR_LIFT_ID, LIFT_ID], con["lifts"]


def candidate_facts(rep: Any) -> list[tuple[tuple[str, str], Any]]:
    """Every fact of a family C26 types, on the 4 candidate components."""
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
    """What moved between recorded C25 and the preview, first on the two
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
        "file.representation_schema_is_schema_38": P["representation_schema"]
        == {"version": SCHEMA[0], "hash": SCHEMA[1]}
        and G["representation_schema"]
        == {"version": BASE_SCHEMA[0], "hash": BASE_SCHEMA[1]},
        "file.lifts_are_c25s_plus_exactly_37_to_38": P["acceptance"]["lifts"][:-1]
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
    out["acceptance.schema_anchors.order_is_c25s_with_the_touched_moved_last"] = [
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
    # Named siblings, byte for byte; every C25 fact kept.
    out["named.siblings_identical"] = {"/".join(k): gc[k] == pc[k] for k in SIBLINGS}
    c25 = pinned_json(C25_CANDIDATE)
    out["named.c25_facts"] = len(c25["facts"])
    out["named.every_c25_fact_kept_byte_identical"] = all(
        canon(f["fact"])
        in [canon(x) for x in X[(f["record_key"], f["component_key"])]["facts"]]
        for f in c25["facts"]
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
    # Every accepted fact of every family is kept, and exactly C26's are added.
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
    assert pres["named.c25_facts"] == PRIOR_FACTS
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
    """Read back from the preview: each typed fact, every reference resolved
    (Two-Weapon Fighting's extra attack to the Light rule's
    ``light_extra_attack``, each option's ``instead_of`` to its feature's
    choice, each choice's ``gain_levels`` to its progression levels, the
    Troll's limb to a creature record and its uses to the entry's accepted
    ``creature_entry_usage``), and each target's families and handling."""

    def of(key: tuple[str, str], cls: type | None = None) -> list[dict[str, Any]]:
        return sorted(
            (
                fact_payload(f)
                for f in facts_on(rep, key)
                if cls is None or type(f) is cls
            ),
            key=canon,
        )

    def families(key: tuple[str, str]) -> list[str]:
        return sorted(fact_payload(f)["family"] for f in facts_on(rep, key))

    def holds(ref: Any, cls: type) -> bool:
        return any(
            type(f) is cls for f in facts_on(rep, (ref.record_key, ref.component_key))
        )

    def levels(entitlement_key: str) -> list[int]:
        return sorted(
            f.level
            for x in rep.components
            for f in x.all_facts()
            if type(f).__name__ == "ProgressionEntryFact"
            and f.entitlement_key == entitlement_key
        )

    kinds = {r.semantic_key: r.kind.value for r in rep.records}
    choices = {
        k: [f for f in facts_on(rep, k) if type(f) is FightingStyleFeatChoiceFact]
        for k in (FIGHTER, PALADIN, RANGER, CHAMPION)
    }
    options = [
        f
        for k in (BLESSED, DRUIDIC)
        for f in facts_on(rep, k)
        if type(f) is FightingStyleCantripOptionFact
    ]
    (twf,) = [f for f in facts_on(rep, TWF) if type(f) is ExtraAttackAbilityDamageFact]
    (limbs,) = [f for f in facts_on(rep, TROLL) if type(f) is CreatureLimbSeveranceFact]
    usage = [
        f
        for f in facts_on(rep, TROLL)
        if type(f) is CreatureEntryUsageFact and f.entry == limbs.entry
    ]
    targets = (*CATEGORY.values(), ARCHERY, DEFENSE, GWF, TWF, FIGHTER, PALADIN)
    targets += (RANGER, CHAMPION, BLESSED, DRUIDIC, TROLL)
    return {
        "categories": {f: of(k) for f, k in CATEGORY.items()},
        "archery": of(ARCHERY),
        "defense": of(DEFENSE),
        "great_weapon_fighting": of(GWF),
        "two_weapon_fighting": of(TWF),
        "choices": {"/".join(k): of(k, FightingStyleFeatChoiceFact) for k in choices},
        "blessed_warrior": of(BLESSED),
        "druidic_warrior": of(DRUIDIC),
        "loathsome_limbs": of(TROLL, CreatureLimbSeveranceFact),
        "twf_names_the_light_extra_attack": holds(twf.of, LightExtraAttackFact)
        and (twf.of.record_key, twf.of.component_key) == LIGHT,
        "each_option_is_instead_of_its_features_choice": [
            (o.instead_of.record_key, o.instead_of.component_key) for o in options
        ]
        == [PALADIN, RANGER]
        and all(holds(o.instead_of, FightingStyleFeatChoiceFact) for o in options),
        "option_lists_and_classes_are_class_records": all(
            kinds.get(k) == "class"
            for o in options
            for k in (o.spell_list_of, o.counts_as_spells_of)
        ),
        "choice_gain_levels": {
            "/".join(k): levels(f.gain_levels.entitlement_key)
            for k, fs in choices.items()
            for f in fs
        },
        "limb_becomes_a_creature": kinds.get(limbs.becomes) == "creature",
        "limb_uses_are_the_entrys_accepted_4_per_day": [
            (u.kind.value, u.uses, u.section is EntrySection.TRAIT) for u in usage
        ]
        == [("per_day", 4, True)],
        "families": {"/".join(k): families(k) for k in (CHAMPION, TROLL, LIGHT)},
        "handling": {"/".join(k): component(rep, k).handling.value for k in targets},
    }


def _ref(key: tuple[str, str]) -> dict[str, str]:
    return {"record_key": key[0], "component_key": key[1]}


def _choice(key: tuple[str, str], replaceable: bool) -> dict[str, Any]:
    return {
        "family": "fighting_style_feat_choice",
        "count": 1,
        "gain_levels": {"entitlement_key": key[0]},
        "replaceable_on_class_level_gain": replaceable,
    }


def _option(
    key: tuple[str, str], listed: str, cls: str, ability: str
) -> list[dict[str, Any]]:
    return [
        {
            "family": "fighting_style_cantrip_option",
            "instead_of": _ref(key),
            "cantrips": 2,
            "spell_list_of": f"classes.{listed}",
            "counts_as_spells_of": f"classes.{cls}",
            "spellcasting_ability": ability,
            "replace_one_on_class_level_gain": True,
        }
    ]


def assert_cases(found: dict[str, Any]) -> None:
    assert found["categories"] == {
        f: [{"family": "fighting_style_feat"}] for f in STYLE_FEATS
    }, found["categories"]
    assert found["archery"] == [
        {"family": "weapon_attack_roll_bonus", "bonus": 2, "range_class": "ranged"}
    ], found["archery"]
    assert found["defense"] == [
        {
            "family": "armored_armor_class_bonus",
            "bonus": 1,
            "while_wearing": ["light", "medium", "heavy"],
        }
    ], found["defense"]
    assert found["great_weapon_fighting"] == [
        {
            "family": "damage_die_floor",
            "faces_at_most": 2,
            "treated_as": 3,
            "range_class": "melee",
            "held_with_two_hands": True,
            "weapon_properties_any_of": ["two_handed", "versatile"],
            "optional": True,
        }
    ], found["great_weapon_fighting"]
    assert found["two_weapon_fighting"] == [
        {"family": "extra_attack_ability_damage", "of": _ref(LIGHT)}
    ], found["two_weapon_fighting"]
    assert found["choices"] == {
        "/".join(FIGHTER): [_choice(FIGHTER, True)],
        "/".join(PALADIN): [_choice(PALADIN, False)],
        "/".join(RANGER): [_choice(RANGER, False)],
        "/".join(CHAMPION): [_choice(CHAMPION, False)],
    }, found["choices"]
    assert found["blessed_warrior"] == _option(PALADIN, "cleric", "paladin", "charisma")
    assert found["druidic_warrior"] == _option(RANGER, "druid", "ranger", "wisdom")
    assert found["loathsome_limbs"] == [
        {
            "family": "creature_limb_severance",
            "entry": "Loathsome Limbs",
            "section": "trait",
            "at": "end_of_turn",
            "on_any_turn": True,
            "requires_bloodied": True,
            "damage_type": "slashing",
            "minimum_damage_during_turn": 15,
            "limbs_per_trigger": 1,
            "becomes": LIMB,
            "placed_in_source_space": True,
            "exhaustion_levels_per_missing_limb": 1,
            "regrows_on_next_hit_point_regain": True,
        }
    ], found["loathsome_limbs"]
    assert found["twf_names_the_light_extra_attack"]
    assert found["each_option_is_instead_of_its_features_choice"]
    assert found["option_lists_and_classes_are_class_records"]
    assert found["choice_gain_levels"] == {
        "/".join(FIGHTER): [1],
        "/".join(PALADIN): [2],
        "/".join(RANGER): [2],
        "/".join(CHAMPION): [7],
    }, found["choice_gain_levels"]
    assert found["limb_becomes_a_creature"]
    assert found["limb_uses_are_the_entrys_accepted_4_per_day"]
    assert found["families"] == {
        "/".join(CHAMPION): ["fighting_style_feat_choice", "progression_entry"],
        "/".join(TROLL): [
            "created_creature_turn",
            "creature_entry_usage",
            "creature_limb_severance",
            "creature_regeneration",
        ],
        "/".join(LIGHT): ["light_extra_attack"],
    }, found["families"]
    assert set(found["handling"].values()) == {"mixed"}, found["handling"]
    assert len(found["handling"]) == COMPONENTS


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


def _cref(record_key: str, component_key: str) -> ComponentReference:
    return ComponentReference(record_key=record_key, component_key=component_key)


STYLE, ROLL, ARMORED, FLOOR, EXTRA, CHOICE, OPTION, LIMBS = (
    FightingStyleFeatFact,
    WeaponAttackRollBonusFact,
    ArmoredArmorClassBonusFact,
    DamageDieFloorFact,
    ExtraAttackAbilityDamageFact,
    FightingStyleFeatChoiceFact,
    FightingStyleCantripOptionFact,
    CreatureLimbSeveranceFact,
)
ARCHERY_CATEGORY = CATEGORY["archery"]
ON_FEAT = "sits only on a feat"
ON_FEATURE = "sits only on a class feature"
LEAST = "is below its least source-valid value"
NOT_A_CHOICE = (
    "which is no other component of this record holding fighting_style_feat_choice"
)
NOT_A_CLASS = "which is no class of this release"
NOT_LIGHT = "which is no component of this release holding light_extra_attack"
BESIDE_USAGE = (
    "creature_limb_severance sits beside the creature_entry_usage of its entry"
)


def _drop_needle(family: str) -> str:
    return f"requires fact family '{family}', which the component does not carry"


#: Malformed variants, each of which native validation must refuse with a
#: finding holding the needle ("" is any finding).
MALFORMED: dict[str, tuple[Any, str]] = {
    "category_on_a_class_feature": (
        _move(ARCHERY_CATEGORY, FIGHTER, STYLE),
        f"fighting_style_feat {ON_FEAT}",
    ),
    "category_twice": (
        _second(ARCHERY_CATEGORY, STYLE),
        "states 2 fighting_style_feat facts",
    ),
    "category_dropped": (
        _drop(ARCHERY_CATEGORY, _is(STYLE)),
        _drop_needle("fighting_style_feat"),
    ),
    "archery_bonus_0": (_swap(ARCHERY, _is(ROLL), bonus=0), LEAST),
    "archery_on_a_general_rule": (
        _move(ARCHERY, MONSTER_DEATH, ROLL),
        f"weapon_attack_roll_bonus {ON_FEAT}",
    ),
    "archery_dropped": (
        _drop(ARCHERY, _is(ROLL)),
        _drop_needle("weapon_attack_roll_bonus"),
    ),
    "defense_bonus_0": (_swap(DEFENSE, _is(ARMORED), bonus=0), LEAST),
    "defense_no_armor": (
        _swap(DEFENSE, _is(ARMORED), while_wearing=()),
        "a bonus while armored names each armor category once, in order",
    ),
    "defense_heavy_first": (
        _swap(
            DEFENSE,
            _is(ARMORED),
            while_wearing=(ArmorCategory.HEAVY, ArmorCategory.LIGHT),
        ),
        "a bonus while armored names each armor category once, in order",
    ),
    "defense_on_a_creature": (
        _move(DEFENSE, TROLL, ARMORED),
        f"armored_armor_class_bonus {ON_FEAT}",
    ),
    "gwf_counts_2_as_2": (
        _swap(GWF, _is(FLOOR), treated_as=2),
        "a die floor counts a low face as a higher one",
    ),
    "gwf_no_face": (_swap(GWF, _is(FLOOR), faces_at_most=0), LEAST),
    "gwf_properties_reversed": (
        _swap(
            GWF,
            _is(FLOOR),
            weapon_properties_any_of=(
                WeaponProperty.VERSATILE,
                WeaponProperty.TWO_HANDED,
            ),
        ),
        "a die floor names each weapon property once, in order",
    ),
    "gwf_dropped": (_drop(GWF, _is(FLOOR)), _drop_needle("damage_die_floor")),
    "twf_of_a_rule_without_the_extra_attack": (
        _swap(TWF, _is(EXTRA), of=_cref(*MONSTER_DEATH)),
        f"extra_attack_ability_damage.of names {'/'.join(MONSTER_DEATH)}, {NOT_LIGHT}",
    ),
    "twf_of_no_component": (
        _swap(TWF, _is(EXTRA), of=_cref(LIGHT[0], "no_such_rule")),
        f"extra_attack_ability_damage.of names {LIGHT[0]}/no_such_rule, {NOT_LIGHT}",
    ),
    "twf_on_a_class_feature": (
        _move(TWF, RAGE, EXTRA),
        f"extra_attack_ability_damage {ON_FEAT}",
    ),
    "choice_count_0": (_swap(FIGHTER, _is(CHOICE), count=0), LEAST),
    "choice_on_a_feat": (
        _move(FIGHTER, ARCHERY, CHOICE),
        f"fighting_style_feat_choice {ON_FEATURE}",
    ),
    "choice_twice": (
        _second(FIGHTER, CHOICE, count=2),
        "states 2 fighting_style_feat_choice facts",
    ),
    "choice_dropped": (
        _drop(RANGER, _is(CHOICE)),
        _drop_needle("fighting_style_feat_choice"),
    ),
    "option_instead_of_another_records_choice": (
        _swap(BLESSED, _is(OPTION), instead_of=_cref(*FIGHTER)),
        "fighting_style_cantrip_option.instead_of names "
        f"{'/'.join(FIGHTER)}, {NOT_A_CHOICE}",
    ),
    "option_instead_of_itself": (
        _swap(BLESSED, _is(OPTION), instead_of=_cref(*BLESSED)),
        "fighting_style_cantrip_option.instead_of names "
        f"{'/'.join(BLESSED)}, {NOT_A_CHOICE}",
    ),
    "option_instead_of_no_component": (
        _swap(DRUIDIC, _is(OPTION), instead_of=_cref(RANGER[0], "no_such_choice")),
        "fighting_style_cantrip_option.instead_of names "
        f"{RANGER[0]}/no_such_choice, {NOT_A_CHOICE}",
    ),
    "option_instead_of_a_dropped_choice": (
        _drop(PALADIN, _is(CHOICE)),
        "fighting_style_cantrip_option.instead_of names "
        f"{'/'.join(PALADIN)}, {NOT_A_CHOICE}",
    ),
    "option_list_is_a_feature": (
        _swap(BLESSED, _is(OPTION), spell_list_of=PALADIN[0]),
        f"fighting_style_cantrip_option.spell_list_of names {PALADIN[0]}, "
        f"{NOT_A_CLASS}",
    ),
    "option_counts_for_a_feat": (
        _swap(DRUIDIC, _is(OPTION), counts_as_spells_of=ARCHERY[0]),
        f"fighting_style_cantrip_option.counts_as_spells_of names {ARCHERY[0]}, "
        f"{NOT_A_CLASS}",
    ),
    "option_no_cantrips": (_swap(BLESSED, _is(OPTION), cantrips=0), LEAST),
    "option_on_a_general_rule": (
        _move(BLESSED, MONSTER_DEATH, OPTION),
        f"fighting_style_cantrip_option {ON_FEATURE}",
    ),
    "option_dropped": (
        _drop(DRUIDIC, _is(OPTION)),
        _drop_needle("fighting_style_cantrip_option"),
    ),
    "limbs_on_a_class_feature": (
        _move(TROLL, RAGE, LIMBS),
        "creature_limb_severance sits only on a creature",
    ),
    "limbs_become_a_feat": (
        _swap(TROLL, _is(LIMBS), becomes=ARCHERY[0]),
        f"creature_limb_severance becomes {ARCHERY[0]}, which is no creature",
    ),
    "limbs_of_another_entry": (
        _swap(TROLL, _is(LIMBS), entry="Regeneration"),
        f"{BESIDE_USAGE} 'Regeneration'",
    ),
    "limbs_as_an_action": (
        _swap(TROLL, _is(LIMBS), section=EntrySection.ACTION),
        f"{BESIDE_USAGE} 'Loathsome Limbs'",
    ),
    "limbs_usage_dropped": (
        _drop(TROLL, _is(CreatureEntryUsageFact)),
        f"{BESIDE_USAGE} 'Loathsome Limbs'",
    ),
    "limbs_no_threshold": (
        _swap(TROLL, _is(LIMBS), minimum_damage_during_turn=0),
        LEAST,
    ),
    "limbs_none_severed": (_swap(TROLL, _is(LIMBS), limbs_per_trigger=0), LEAST),
    "limbs_no_exhaustion": (
        _swap(TROLL, _is(LIMBS), exhaustion_levels_per_missing_limb=0),
        LEAST,
    ),
    "limbs_twice": (
        _second(TROLL, LIMBS, minimum_damage_during_turn=20),
        "states 2 creature_limb_severance facts",
    ),
    "limbs_dropped": (
        _drop(TROLL, _is(LIMBS)),
        _drop_needle("creature_limb_severance"),
    ),
    "category_without_its_claims": (
        _without_claims(ARCHERY_CATEGORY, _is(STYLE)),
        "",
    ),
    "choice_without_its_claims": (_without_claims(FIGHTER, _is(CHOICE)), ""),
    "option_without_its_claims": (_without_claims(BLESSED, _is(OPTION)), ""),
    "limbs_without_its_claims": (_without_claims(TROLL, _is(LIMBS)), ""),
}
#: No applicability probe: C26 sets no component applicability.
PROBES: dict[str, Any] = {}


def schema_37_refusals(rep: Any) -> dict[str, Any]:
    new = [f for _, f in new_family_facts(rep)]
    # C25's facts on C25's own components: the same payloads recur elsewhere.
    c25 = pinned_json(C25_CANDIDATE)["facts"]
    kept = {(f["record_key"], f["component_key"], canon(f["fact"])) for f in c25}
    old = [
        f
        for x in rep.components
        for f in x.all_facts()
        if (x.record_key, x.semantic_key, canon(fact_payload(f))) in kept
    ]
    whole = schema_binding_violations(rep, BASE_SCHEMA)
    return {
        "schema_38_family_facts": len(new),
        "every_new_family_fact_refused_under_37": all(
            post_schema_3_violations(f, BASE_SCHEMA[0]) for f in new
        ),
        "every_new_family_fact_admitted_under_38": not any(
            post_schema_3_violations(f, SCHEMA[0]) for f in new
        ),
        "c25_facts": len(old),
        "every_c25_fact_admitted_under_37_and_38": not any(
            post_schema_3_violations(f, v)
            for f in old
            for v in (BASE_SCHEMA[0], SCHEMA[0])
        ),
        "preview_declared_at_37_violations": len(whole),
        "preview_declared_at_37_first": whole[:2],
        "preview_declared_at_38_violations": len(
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
                out["schema_37_declaration"] = schema_37_refusals(
                    candidate.representation
                )
                out["feature_cases"] = feature_cases(candidate.representation)
                ids = {}
                for tag, x in (("preview", preview), ("c25_lifted", lifted)):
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
                    s, ids["c25_lifted"].projection_uuid, preview.oracle
                )
                back = run_publication_gate(
                    s, ids["preview"].projection_uuid, lifted.oracle
                )
                still = run_publication_gate(
                    s, ids["c25_lifted"].projection_uuid, lifted.oracle
                )
                out.update(
                    projection=str(ids["preview"].projection_uuid),
                    payload_hash=ids["preview"].payload_hash,
                    c25_lifted_projection=str(ids["c25_lifted"].projection_uuid),
                    c25_lifted_payload_hash=ids["c25_lifted"].payload_hash,
                    own_gate_passed=own.passed and not own.failures,
                    own_gate_failures=[f.detail for f in own.failures][:5],
                    c25_lifted_refused_against_preview=not cross.passed,
                    preview_refused_against_c25_lifted=not back.passed,
                    c25_lifted_own_gate_passes=still.passed and not still.failures,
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
    s37 = nat["schema_37_declaration"]
    assert s37["schema_38_family_facts"] == sum(NEW_TYPES.values())
    assert s37["c25_facts"] == PRIOR_FACTS
    assert s37["every_new_family_fact_refused_under_37"]
    assert s37["every_new_family_fact_admitted_under_38"]
    assert s37["every_c25_fact_admitted_under_37_and_38"]
    assert s37["preview_declared_at_37_violations"] > 0
    assert s37["preview_declared_at_38_violations"] == 0
    assert_cases(nat["feature_cases"])
    assert (
        nat["preview_reconstruction_clean"] and nat["c25_lifted_reconstruction_clean"]
    )
    assert nat["own_gate_passed"] and nat["c25_lifted_own_gate_passes"]
    assert nat["c25_lifted_refused_against_preview"]
    assert nat["preview_refused_against_c25_lifted"]
    assert len({nat["projection"], nat["c25_lifted_projection"], BASE_PROJECTION}) == 3


def older_schemas(
    base: AcceptedInputs, accepted: dict[str, MechanicalProposal]
) -> tuple[AcceptedInputs, dict[str, Any]]:
    """Everything accepted under an earlier schema reads unchanged under 38."""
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
        "c25_lift_ids": [r.lift_id for r in records],
        "c25_lifted_representation_unchanged": all(
            getattr(lifted.oracle.representation, f)
            == getattr(base.oracle.representation, f)
            for f in COLLECTIONS
        ),
        "c25_as_committed_is_legal_under_37_and_under_38": not (
            schema_binding_violations(base.oracle.representation, BASE_SCHEMA)
            or schema_binding_violations(base.oracle.representation, SCHEMA)
        ),
        "anchored_schemas_and_their_lift_paths_to_38": {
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
    assert older["c25_lift_ids"] == [LIFT_ID]
    assert older["c25_lifted_representation_unchanged"]
    assert older["c25_as_committed_is_legal_under_37_and_under_38"]
    paths = older["anchored_schemas_and_their_lift_paths_to_38"]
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
    of the touched records and Rage, the candidate's own removed from the
    preview."""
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
    """Recorded C25 is still the selected, certified successor under the
    schema-38 build, what the delivered readers see, and what a recording of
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
    c25 = sha(SUCCESSOR.read_bytes())
    out: dict[str, Any] = {
        "selected_is_recorded_c25_byte_for_byte": serialize_accepted_inputs(selected)
        == SUCCESSOR.read_bytes(),
        "selected_declares_schema_37_under_the_schema_38_build": (
            selected.oracle.schema_version,
            selected.oracle.schema_hash,
        )
        == BASE_SCHEMA,
        "selected_oracle_identity": oracle_identity(selected.oracle),
        "c25_not_superseded": c25 not in SUPERSEDED_ORACLE_SHA256,
        "c25_is_the_only_unsuperseded_claimant": [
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
        and not any("c26" in n.lower() for n in oracle_files()),
        "certified_release": [str(x) for x in CERTIFIED_RELEASE],
        "selector_files_sha256": {
            f: sha((SANDBOX / f).read_bytes()) for f in SELECTOR_FILES
        },
    }
    for tag, inputs in (("c25", selected), ("preview", preview)):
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
    assert sel["selected_is_recorded_c25_byte_for_byte"] and sel["c25_not_superseded"]
    assert sel["selected_declares_schema_37_under_the_schema_38_build"]
    assert sel["selected_oracle_identity"] == BASE_ORACLE_IDENTITY
    assert sel["c25_is_the_only_unsuperseded_claimant"]
    assert sel["preview_not_in_committed_oracles"]
    assert sel["certified_release"][2] == BASE_PROJECTION
    assert sel["c25"]["equals_certified_release"]
    assert "incompatible_certification" not in sel["c25"]["certify"].values()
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
    parser.add_argument("--monsters", type=Path, required=True)
    parser.add_argument("--feats", type=Path, required=True)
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
    bind_candidate(C26)
    for p, digest in PINS.items():
        assert sha(p.read_bytes()) == digest, p
    oracles_before = oracle_files()
    selectors_before = {f: sha((SANDBOX / f).read_bytes()) for f in SELECTOR_FILES}
    accepted = private_inputs(
        args.inputs,
        {
            "monsters": args.monsters,
            "character-origins-feats": args.feats,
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
        path = HERE / f"preview/{b}-C26-PROPOSAL.json"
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
        args.monsters,
        args.feats,
        args.classes,
        REPO,
    ):
        if private.resolve().as_posix() in text or str(private.resolve()) in text:
            raise AssertionError("a private or absolute path reached the report")
    # Not evidence: the unasserted report, so a failed proof can be read.
    (PREVIEW.parent / "c26-preview.unasserted.json").write_text(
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
