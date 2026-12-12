"""CRD Issue 15d -- native SIMULATED preview of raw candidate C19.

REVIEW MATERIAL ONLY: not an Owner acceptance, recording, publication or
activation. Run from a checkout of the pinned revision:

    python review-15d-m1/native-c19/build_c19_preview.py --inputs PRIVATE_DIR \
        --rests CHECKS_ACTIONS_RESTS_PROPOSAL --origins ORIGINS_C13_PROPOSAL \
        --classes CLASSES_C18_PROPOSAL [--dry]

Construction (the accepted multi-batch chains C13/C15/C16, with C17's
handling moves and C18's single-batch base):

* prior: the recorded C18 successor ``srd-5-2-1-corpus-8781d4e0-a3b-c18.json``
  at schema 30, read only;
* three touched batches, in the base's anchor order: ``checks-actions-rests``
  (eight rest facts on seven glossary components, and the Heroic Inspiration
  limit on ``play.d20_tests``), ``character-origins-feats`` (the Elf Trance and
  the Human's Resourceful) and ``classes`` (five facts on three Rage components,
  and the Barbarian's Unarmored Defense). Thirteen components move
  prose_bound -> mixed and keep their irreducibility code; the
  already-mixed ``glossary.short_rest/short_rest`` gains its rest_activity
  beside its unchanged rest_duration. Each batch's accepted proposal is the
  one it was last recorded from, pinned by rendered digest and
  identity-matched to the base's schema anchor;
* one contextual provenance claim per fact and source span, and one
  ExpectedRule per component and family. Rage Damage also claims the class
  table's span, bound to ``classes.barbarian/progression``, which stays
  byte-identical;
* each batch is excised claim-based (``scripts/excise.py``, unchanged) and its
  new proposal accepted natively with SIMULATED evidence. The proposals declare
  schema 31, so native acceptance verifies and records ``5d-lift-schema-30-to-31``;
* control: the same chain with nothing added gives back recorded C18, lifted.

``--dry`` stops after pins, the sweep, the candidate's round trip, the span
search and the anchor check. Every output is deterministic and write-once. The
isolated release store is only ever copied privately. The preview oracle and
the proposals go to the git-ignored ``preview/``; the asserted proofs go to
``reports/``.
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
#: The C5/C8/.../C18 native scripts, used in place and unchanged (pinned).
SCRIPTS = REPO / ".claude/review-notes/issue-15b-c9-native/scripts"
sys.dont_write_bytecode = True
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(SCRIPTS))

import common as c  # noqa: E402
from excise import excise  # noqa: E402

import afterworlds  # noqa: E402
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
    AttackDamageBonusFact,
    DamageResponseFact,
    EffectProhibitionFact,
    HeroicInspirationGainFact,
    HeroicInspirationLimitFact,
    ProvenanceClaim,
    ProvenanceRole,
    ProvenanceTargetKind,
    RestActivityFact,
    RestAlternativeFact,
    RestInterruptionFact,
    RestKind,
    RestMinimumDurationFact,
    RestResumptionFact,
    RestStartRequirementFact,
    UnarmoredArmorClassFact,
    fact_from_payload,
    fact_invariant_violations,
    fact_payload,
    fact_target_key,
    post_schema_3_violations,
    representation_schema_hash,
)
from afterworlds.ingestion.mechanical.schema_lift import (  # noqa: E402
    SCHEMA_30_HASH,
    SCHEMA_30_VERSION,
    SCHEMA_31_HASH,
    SCHEMA_31_VERSION,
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

assert Path(afterworlds.__file__).resolve().is_relative_to(REPO / "src")
# The console may not be UTF-8; nothing printed here is evidence.
sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]

SCHEMA = (
    "5d-representation-schema-31",
    "a7a29f4e1f8e55453fd4cf2cc365adcfb5d027ffe39f6a392754f5443e33234c",  # pragma: allowlist secret  # noqa: E501
)
#: The recorded schema 30 is the frozen, registered lift source.
BASE_SCHEMA = (
    "5d-representation-schema-30",
    "520db38e578c947e20810fd2cd1d7f0d35aa27d2dd9c7a77c549f6c6291d5f78",  # pragma: allowlist secret  # noqa: E501
)
assert (REPRESENTATION_SCHEMA_VERSION, representation_schema_hash()) == SCHEMA
assert (SCHEMA_31_VERSION, SCHEMA_31_HASH) == SCHEMA
assert (SCHEMA_30_VERSION, SCHEMA_30_HASH) == BASE_SCHEMA
LIFT_ID = "5d-lift-schema-30-to-31"
PRIOR_LIFT_ID = "5d-lift-schema-29-to-30"

#: SHA-256 of the committed ``oracles/srd-5-2-1-corpus-8781d4e0-a3b-c18.json``
#: (``../recording-c18/recorded-followup.json``).
BASE_SHA256 = "970426d2217a2cc05f3ff9e454700bdb426a9c11d2e39adeca1bee2b92d8a80f"  # noqa: E501  # pragma: allowlist secret
#: ``oracle_identity`` of recorded C18 (the recording's own receipt).
BASE_ORACLE_IDENTITY = "f7dc123e8b817769aa0f28706464afdc4b58569cc3254eed2f4817e02d9d94c6"  # noqa: E501  # pragma: allowlist secret
#: Recorded C18's projection UUID (``CERTIFIED_RELEASE[2]``).
BASE_PROJECTION = "9fd11116-626e-53dc-bd57-3c55374e5cb1"

SUCCESSOR = COMMITTED_ORACLE_DIR / "srd-5-2-1-corpus-8781d4e0-a3b-c18.json"
CAND = HERE.parent / "candidate-c19"
C19 = CAND / "c19.json"
C17_CANDIDATE = HERE.parent / "candidate-c17/c17.json"
C18_CANDIDATE = HERE.parent / "candidate-c18/c18.json"
SRC = REPO / "docs/sources/community/dnd-5e-srd-markdown"
SCRIPT_PINS = {
    "common.py": "20761dc0f9e13007cbb7270dae6fad7ba6d122899aa2e30ea03e0153369d9b07",  # noqa: E501  # pragma: allowlist secret
    "excise.py": "80a177b3787ba563156bf7994759729c91af8fe699a429ce9ec2fbe29f0162a3",  # noqa: E501  # pragma: allowlist secret
}
#: Pinned: the recorded C18 successor, the C17 and C18 candidates, the native
#: scripts, and (from the candidate's own pins, in ``bind_candidate``) the
#: SRD sources and the raw C19 candidate.
PINS: dict[Path, str] = {
    SUCCESSOR: BASE_SHA256,
    C17_CANDIDATE: "0802ad76d421356f1e988ce8cab67d1107c344d2c61f7db2ca18bbcd8f593bfd",  # noqa: E501  # pragma: allowlist secret
    C18_CANDIDATE: "0bf62b43f16eaf2dafc30c27c275bf02372ef067f7408e382e4fca32f3d1840e",  # noqa: E501  # pragma: allowlist secret
    **{SCRIPTS / n: d for n, d in SCRIPT_PINS.items()},
}
CANDIDATE: dict[str, Any] = {}

#: The accepted proposal each touched batch is recorded from, in the base's
#: anchor order: rendered SHA-256, proposal identity, declared schema.
ACCEPTED: dict[str, tuple[str, str, str]] = {
    "checks-actions-rests": (
        "b9be25d90ee4fb998b298059eed9158808660a90775451e82548ace8a4ba7fe6",  # pragma: allowlist secret  # noqa: E501
        "f459a65ded7f0f5eab59c6e57a357e8015efff973976aa17a89fb42c9422096d",  # pragma: allowlist secret  # noqa: E501
        "5d-representation-schema-19",
    ),
    "character-origins-feats": (
        "2aa58b5ddc5d85c0640b08d823165ef2383bd8bb73ceb3685994f16228a578b1",  # pragma: allowlist secret  # noqa: E501
        "236f1cb75e2a44f8075718586425cf60bc380903d0ffc5b8f8feabc5aba14150",  # pragma: allowlist secret  # noqa: E501
        "5d-representation-schema-25",
    ),
    "classes": (
        "2ee172fc66397faba90e82ae306bc67d13bd5bedc87e8bea3ecdb900128bc728",  # pragma: allowlist secret  # noqa: E501
        "0c1b0b18591f865d11a782dca9c5946cd191eef8e3ad3b154ca8df65097fff8a",  # pragma: allowlist secret  # noqa: E501
        "5d-representation-schema-30",
    ),
}
FROM_PACKET = {
    "checks-actions-rests": "checks-actions-rests-PROPOSAL.json (the 15c native packet's rendered output)",  # noqa: E501
    "character-origins-feats": "character-origins-feats-C13-PROPOSAL.json (the C13 packet's rendered output)",  # noqa: E501
    "classes": "classes-C18-PROPOSAL.json (the C18 packet's rendered output)",
}
STORE_LEAVES_SHA256 = "700b502bfd8091350677eb2ff8fe9263839829dc73638e0180ec2207c0f542f7"  # pragma: allowlist secret  # noqa: E501
#: Files whose content decides which successor is selected and shipped.
SELECTOR_FILES = (
    "src/afterworlds/ingestion/mechanical/oracle.py",
    "src/afterworlds/pipeline/rpg/capability.py",
    "MANIFEST.in",
    "pyproject.toml",
)

PREVIEW = HERE / "preview/srd-5-2-1-corpus-8781d4e0-a3b-c19-PREVIEW.json"
REPORT = HERE / "reports/c19-preview.json"
ORIGIN = (
    "CRD Issue 15d C19 native preview (review only): the accepted {batch} "
    "proposal {identity} with its raw C19 facts (Rage's benefits and the rest "
    "rules), at schema 31"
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
SIMULATED_AT = "2026-12-11T00:00:00Z"
SIMULATED_RULE = (
    "SIMULATION ONLY - CRD Issue 15d C19 native preview; not an Owner "
    "acceptance or authorization"
)
#: The eleven schema-31 families, and how many facts of each C19 adds.
NEW_TYPES = {
    HeroicInspirationGainFact: 1,
    HeroicInspirationLimitFact: 1,
    UnarmoredArmorClassFact: 1,
    AttackDamageBonusFact: 1,
    EffectProhibitionFact: 1,
    RestStartRequirementFact: 2,
    RestMinimumDurationFact: 1,
    RestInterruptionFact: 2,
    RestResumptionFact: 1,
    RestActivityFact: 2,
    RestAlternativeFact: 1,
}
FAMILIES = {cls.FAMILY.value: n for cls, n in NEW_TYPES.items()}
#: The one reused family, and how many facts of it C19 adds.
REUSED = {"damage_response": 3}
FACTS, COMPONENTS, MOVES = 17, 14, 13
RAGE_REC, BARB = "classes.barbarian.rage", "classes.barbarian"
LONG, SHORT = "glossary.long_rest", "glossary.short_rest"
ELF, HUMAN, D20 = "character_origins.elf", "character_origins.human", "play.d20_tests"
SHORT_LEN, TRANCE = (SHORT, "short_rest"), (ELF, "trance")
RESOURCEFUL, ONLY_ONE = (HUMAN, "resourceful"), (D20, "only_one_heroic_inspiration")
UD = ("classes.barbarian.unarmored_defense", "unarmored_defense")
#: Already-mixed components C19 adds to, with the facts the base holds there.
ALREADY_MIXED = {
    SHORT_LEN: [{"family": "rest_duration", "hours": 1, "rest": "short_rest"}],
}
RAGE = (RAGE_REC, "rage")
DURATION = (RAGE_REC, "duration")
PROGRESSION = (BARB, "progression")
ENEMY = ("glossary.enemy", "enemy")
RESIST = (RAGE_REC, "damage_resistance")
DAMAGE = (RAGE_REC, "rage_damage")
NO_CONC = (RAGE_REC, "no_concentration_or_spells")
LONG_LEN, LONG_START, LONG_INT, LONG_RES = (
    (LONG, "long_rest"),
    (LONG, "starting"),
    (LONG, "interruptions"),
    (LONG, "resuming"),
)
SHORT_START, SHORT_INT = (SHORT, "starting"), (SHORT, "interruptions")
BATCH_OF = {
    RESIST: "classes",
    DAMAGE: "classes",
    NO_CONC: "classes",
    LONG_LEN: "checks-actions-rests",
    LONG_START: "checks-actions-rests",
    LONG_INT: "checks-actions-rests",
    LONG_RES: "checks-actions-rests",
    SHORT_START: "checks-actions-rests",
    SHORT_INT: "checks-actions-rests",
    SHORT_LEN: "checks-actions-rests",
    TRANCE: "character-origins-feats",
    RESOURCEFUL: "character-origins-feats",
    ONLY_ONE: "checks-actions-rests",
    UD: "classes",
}
TOUCHED_RECORDS = sorted({k[0] for k in BATCH_OF})
MOVED = sorted(k for k in BATCH_OF if k not in ALREADY_MIXED)
#: The spans each component's facts are claimed on (found by search, then held
#: to these). Rage Damage's second is the class table's.
_TABLE = "e1bc9d0c-393b-5c2a-a5ba-f916abbcdd22"
SPANS: dict[tuple[tuple[str, str], str], tuple[str, ...]] = {
    (RESIST, "damage_response"): ("a543fb88-ad7b-535c-b24c-dbdb660b6ea5",),
    (DAMAGE, "attack_damage_bonus"): tuple(
        sorted(("a3cd5985-90bf-5db6-b8ac-55c3f6cb45c3", _TABLE))
    ),
    (NO_CONC, "effect_prohibition"): ("575fb6d0-b2d4-568c-9284-016bc4e982e4",),
    (LONG_LEN, "rest_minimum_duration"): ("8db9b71a-1954-506f-bce0-45b2dd1a5128",),
    (LONG_START, "rest_start_requirement"): ("518151c6-1ff0-55ae-aac5-c42ca3487c70",),
    (SHORT_START, "rest_start_requirement"): ("b0e8f4c1-e596-5b31-8ead-e421bd0d6dc5",),
    (LONG_INT, "rest_interruption"): tuple(
        sorted(
            (
                "613357a5-c6d5-563e-894f-7d58b9c78b4e",
                "5ae70fd9-00e5-5ce4-a849-b6bd1a21d179",
                "8a6b5ae1-8ee3-58bd-b86c-f9483734d7f0",
            )
        )
    ),
    (SHORT_INT, "rest_interruption"): tuple(
        sorted(
            (
                "c26c2a75-6d0c-5ed0-9189-f151bb949dde",
                "8f3d6963-d279-5930-b539-800453c5a064",
                "098d637e-1a37-579d-87ee-4e74776160ba",
            )
        )
    ),
    (LONG_RES, "rest_resumption"): ("9b12b098-ecc6-5a63-aa91-ed4274f140ec",),
    (LONG_LEN, "rest_activity"): ("8db9b71a-1954-506f-bce0-45b2dd1a5128",),
    (SHORT_LEN, "rest_activity"): ("2e5bb938-b405-59b8-9697-72bcf36d6c77",),
    (TRANCE, "rest_alternative"): ("08517472-90f1-5dd9-bde1-7b75e5a808ac",),
    (RESOURCEFUL, "heroic_inspiration_gain"): ("9c2a9217-378b-5979-ad91-48336f791a32",),
    (ONLY_ONE, "heroic_inspiration_limit"): ("edfbbf15-35e3-5ed0-bbb4-ae7c1bc471a6",),
    (UD, "unarmored_armor_class"): ("5af12213-0de1-53ac-8c8a-b4ac2222d198",),
}
#: Accepted siblings on the touched records (and C17's other Rage components,
#: the class table and the enemy rule) that must stay byte-identical.
SIBLINGS = (
    RAGE,
    DURATION,
    (RAGE_REC, "strength_advantage"),
    (LONG, "benefits"),
    (LONG, "frequency"),
    (LONG, "sleep"),
    (SHORT, "benefits"),
    (ELF, "keen_senses"),
    (ELF, "creature_type"),
    (ELF, "elven_lineage"),
    (HUMAN, "creature_type"),
    (HUMAN, "size"),
    (HUMAN, "speed"),
    (HUMAN, "skillful"),
    (HUMAN, "versatile"),
    (D20, "base_ac"),
    (D20, "only_one_base_ac"),
    (D20, "heroic_inspiration"),
    (D20, "gaining_heroic_inspiration"),
    (D20, "rerolls"),
    PROGRESSION,
    ENEMY,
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
    assert path.resolve() == C19.resolve(), path
    CANDIDATE.update(cand)
    assert CANDIDATE["baseline"]["schema"] == BASE_SCHEMA[0]
    assert CANDIDATE["baseline"]["oracle"] == SUCCESSOR.name
    assert CANDIDATE["anchored_successor_sha256"] == BASE_SHA256
    assert CANDIDATE["schema_delta"]["to"] == SCHEMA[0]
    assert CANDIDATE["schema_delta"]["new_families"] == sorted(FAMILIES)
    assert CANDIDATE["schema_delta"]["reused_families"] == sorted(REUSED)
    PINS[C19] = sha(path.read_bytes())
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
        p = load_proposal(paths[batch])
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
        for s in srcs:
            text = c.lines(s["file"])
            assert text[s["line"] - 1] == s["quote"] and s["clause"] in s["quote"], s
        needles = [norm(s["clause"]) for s in srcs]
        table: list[str] = []
        if "column_source" in f:
            col = f["column_source"]
            text = c.lines(col["file"])
            assert text[col["header_line"] - 1].strip() == "<th>Rage Damage</th>"
            assert [r["bonus"] for r in col["rows"]] == [
                x["bonus"] for x in payload["bonus_by_level"]
            ]
            for r in col["rows"]:
                assert text[r["bonus_line"] - 1].strip() == f"<td>{r['cell']}</td>"
                assert text[r["level_line"] - 1].strip() == f"<td>{r['level']}</td>"
            table = ["Rage Damage"]
        assert key in BATCH_OF, key
        out.append(
            {
                "key": key,
                "fact": fact,
                "payload": payload,
                "batch": BATCH_OF[key],
                "needles": needles,
                "table_needles": table,
            }
        )
    assert len(out) == FACTS and len({r["key"] for r in out}) == COMPONENTS
    assert {(r["key"], r["payload"]["family"]) for r in out} == set(SPANS)
    found = collections.Counter(r["payload"]["family"] for r in out)
    assert found == collections.Counter({**FAMILIES, **REUSED}), found
    return out


def sweep() -> dict[str, Any]:
    """Every non-blank line of Rage and of both rests, against what C17, C18
    and C19 type, C19's left-prose list and its outside list."""

    def block(file: str, heading: str) -> set[int]:
        text = c.lines(file)
        start = text.index(heading)
        end = next(i for i in range(start + 1, len(text)) if text[i].startswith("#"))
        return {n + 1 for n in range(start, end) if text[n].strip()}

    def typed(cands: list[dict[str, Any]], file: str) -> set[int]:
        return {
            s["line"]
            for cand in cands
            for f in cand["facts"]
            for s in [f["source"], *f.get("more_sources", [])]
            if s["file"] == file
        }

    def listed(key: str, file: str) -> set[int]:
        return {n for g in CANDIDATE[key] if g.get("file") == file for n in g["lines"]}

    rows()
    c17, c18 = pinned_json(C17_CANDIDATE), pinned_json(C18_CANDIDATE)
    rage = block("classes.md", "#### Level 1: Rage")
    rests = block("rules-glossary.md", "#### Long Rest") | block(
        "rules-glossary.md", "#### Short Rest"
    )
    t_cl = typed([c17, c18, CANDIDATE], "classes.md")
    t_gl = typed([CANDIDATE], "rules-glossary.md")
    superseded = [
        g for g in c18["left_prose_bound"] if g not in CANDIDATE["left_prose_bound"]
    ]
    return {
        "rage_lines": len(rage),
        "rest_lines": len(rests),
        "every_rage_line_is_typed_or_left_prose": rage
        <= t_cl | listed("left_prose_bound", "classes.md"),
        "every_rest_line_is_typed_left_prose_or_outside": rests
        <= t_gl
        | listed("left_prose_bound", "rules-glossary.md")
        | listed("not_in_this_candidate", "rules-glossary.md"),
        "c19_supersedes_exactly_c18s_three_rage_benefit_lines": [
            g["lines"] for g in superseded
        ]
        == [[242], [244], [248]]
        and typed([CANDIDATE], "classes.md") == {242, 244, 248, 260},
        "the_trance_line_names_its_prose_clause_and_resourceful_is_whole": typed(
            [CANDIDATE], "character-origins.md"
        )
        == {233, 303}
        and 233 in listed("left_prose_bound", "character-origins.md")
        and 303 not in listed("left_prose_bound", "character-origins.md"),
        "every_unarmored_defense_line_is_typed_or_left_prose": block(
            "classes.md", "#### Level 1: Unarmored Defense"
        )
        == {258, 260}
        and 258 in listed("left_prose_bound", "classes.md"),
        "the_only_one_line_is_the_one_typed_d20_line": typed(
            [CANDIDATE], "playing-the-game.md"
        )
        == {421},
        "typed_rest_lines": sorted(t_gl),
    }


def assert_swept(swept: dict[str, Any]) -> None:
    assert all(v is True for v in swept.values() if isinstance(v, bool)), swept
    # Headings included, as validate_c19.py counts them.
    assert (swept["rage_lines"], swept["rest_lines"]) == (13, 25), swept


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
        found = {search(key, n) for n in f["needles"]}
        found |= {search(PROGRESSION, n) for n in f["table_needles"]}
        sids = tuple(sorted(found))
        assert sids == SPANS[(key, family)], (key, family, sids)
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
    assert set(moves) == set(added) - set(ALREADY_MIXED), (batch, sorted(moves))
    components = []
    for comp in rep.components:
        key = (comp.record_key, comp.semantic_key)
        if key in moves:
            before, after = moves[key]
            assert comp.handling is before is ComponentHandling.PROSE_BOUND, key
            assert not comp.facts and not comp.options, key
            comp = dataclasses.replace(comp, facts=tuple(added[key]), handling=after)
        elif key in added:
            # Already mixed: its accepted facts stay, the new one joins them.
            assert comp.handling is ComponentHandling.MIXED and not comp.options
            assert [fact_payload(f) for f in comp.facts] == ALREADY_MIXED[key], key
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
            "accepted_proposal_legal_under_schema_31": not schema_binding_violations(
                rep, SCHEMA
            ),
            "components_touched": sorted("/".join(k) for k in added),
            "facts_added": len(facts),
            "claims_added": len(claims),
            "expected_rules_added": sum(len(v) for v in rules.values()),
            "review_units_given_rules": sorted(rules),
            "handling_changed": sorted("/".join(k) for k in moves),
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
    31 and otherwise unchanged, chained the same way, must give back recorded
    C18 lifted to schema 31."""
    same = {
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
        "c18_lifted_oracle_identity": oracle_identity(lifted.oracle),
        "oracle_identity_equals_c18_lifted": oracle_identity(replayed.oracle)
        == oracle_identity(lifted.oracle),
        "everything_outside_acceptance_equals_c18_lifted": _outside_acceptance(
            serialize_accepted_inputs(replayed)
        )
        == _outside_acceptance(serialize_accepted_inputs(lifted)),
        "representation_equals_recorded_c18": all(
            set(getattr(replayed.oracle.representation, f))
            == set(getattr(base.oracle.representation, f))
            for f in COLLECTIONS
        ),
        "lifts": [lf.lift_id for lf in replayed.lifts][-2:],
    }


def assert_control(con: dict[str, Any]) -> None:
    assert con["oracle_identity_equals_c18_lifted"], con
    assert con["everything_outside_acceptance_equals_c18_lifted"]
    assert con["representation_equals_recorded_c18"]
    assert con["lifts"] == [PRIOR_LIFT_ID, LIFT_ID], con["lifts"]


def candidate_facts(rep: Any) -> list[tuple[tuple[str, str], Any]]:
    """Every fact on the eleven candidate components (in the base, only the
    already-mixed Short Rest's duration)."""
    return [
        ((x.record_key, x.semantic_key), f)
        for x in rep.components
        if (x.record_key, x.semantic_key) in BATCH_OF
        for f in x.all_facts()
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


def _differing(a: dict[str, Any], b: dict[str, Any]) -> list[str]:
    return sorted(k for k in a.keys() | b.keys() if a.get(k) != b.get(k))


def _canon(facts_: list[Any]) -> list[str]:
    # A component's facts are serialized in canonical, not insertion, order.
    return sorted(canon(f) for f in facts_)


def preserved(
    base: AcceptedInputs, data: bytes, preview: AcceptedInputs, facts: list[Any]
) -> dict[str, Any]:
    """What moved between recorded C18 and the preview, first on the two
    serialized files and then on the loaded representations."""
    G, P = json.loads(SUCCESSOR.read_bytes()), json.loads(data)
    want: dict[tuple[str, str], list[Any]] = collections.defaultdict(list)
    for r in facts:
        want[r["key"]].append(r["payload"])
    touched = set(ACCEPTED)
    out: dict[str, Any] = {
        "file.top_level_keys_differing": _differing(G, P),
        "file.representation_keys_differing": _differing(
            G["representation"], P["representation"]
        ),
        "file.acceptance_keys_differing": _differing(G["acceptance"], P["acceptance"]),
        "file.representation_schema": P["representation_schema"],
        "file.representation_schema_is_schema_31": P["representation_schema"]
        == {"version": SCHEMA[0], "hash": SCHEMA[1]}
        and G["representation_schema"]
        == {"version": BASE_SCHEMA[0], "hash": BASE_SCHEMA[1]},
        "file.lifts_are_c18s_plus_exactly_30_to_31": P["acceptance"]["lifts"][:-1]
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
    out["acceptance.schema_anchors.order_is_c18s_with_the_touched_moved_last"] = [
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
    out["file.components.each_changed_only_by_its_facts_and_handling"] = all(
        gc[k]["facts"] == ALREADY_MIXED.get(k, [])
        and _canon(pc[k]["facts"]) == _canon([*gc[k]["facts"], *want[k]])
        and {**pc[k], "facts": 0, "handling": 0} == {**gc[k], "facts": 0, "handling": 0}
        for k in moved
    )
    out["file.components.handling_changes"] = sorted(
        ["/".join(k), gc[k]["handling"], pc[k]["handling"]]
        for k in moved
        if gc[k]["handling"] != pc[k]["handling"]
    )
    out["file.components.facts_before_after"] = [
        sum(len(x["facts"]) for x in X["representation"]["components"]) for X in (G, P)
    ]
    out["file.components.a_dropped_fact_is_detected"] = _canon(
        pc[DAMAGE]["facts"][:0]
    ) != _canon(want[DAMAGE])
    # Named siblings, byte for byte; every C17 and C18 fact kept.
    out["named.siblings_identical"] = {"/".join(k): gc[k] == pc[k] for k in SIBLINGS}
    c17, c18 = pinned_json(C17_CANDIDATE), pinned_json(C18_CANDIDATE)
    out["named.c17_c18_facts"] = len(c17["facts"]) + len(c18["facts"])
    out["named.every_c17_c18_fact_kept_byte_identical"] = all(
        canon(f["fact"])
        in [canon(x) for x in X[(f["record_key"], f["component_key"])]["facts"]]
        for f in [*c17["facts"], *c18["facts"]]
        for X in (gc, pc)
    )
    out["named.no_progression_entry_added"] = not any(
        f["family"] == "progression_entry" for fs in want.values() for f in fs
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
    # Every accepted fact of every family is kept, and exactly C19's are added.
    out["named.every_other_fact_in_the_release_unchanged"] = (
        pf - gf == added_facts and not gf - pf
    )
    out["named.reused_family_counts_before_after"] = {
        fam: [
            sum(n for k, n in X.items() if json.loads(k)[2]["family"] == fam)
            for X in (gf, pf)
        ]
        for fam in REUSED
    }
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
    before_facts = candidate_facts(gr)
    out["representation.candidate_facts_before"] = len(before_facts)
    out["representation.candidate_facts_before_are_the_already_mixed"] = sorted(
        (k, canon(fact_payload(f))) for k, f in before_facts
    ) == sorted((k, canon(p)) for k, ps in ALREADY_MIXED.items() for p in ps)
    out["representation.new_family_facts_before"] = len(new_family_facts(gr))
    out["representation.new_family_facts_after"] = dict(
        sorted(
            collections.Counter(
                type(f).FAMILY.value for _, f in new_family_facts(pr)
            ).items()
        )
    )
    out[
        "representation.candidate_facts_equal_the_already_mixed_and_the_candidate"
    ] = sorted((k, canon(fact_payload(f))) for k, f in candidate_facts(pr)) == sorted(
        [
            *((k, canon(fact_payload(f))) for k, f in before_facts),
            *((r["key"], canon(r["payload"])) for r in facts),
        ]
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
    assert pres["named.c17_c18_facts"] == 10
    before, after = pres["file.components.facts_before_after"]
    assert after == before + FACTS
    claims = pres["file.provenance.added"]
    assert claims == sum(len(v) for v in SPANS.values()) + REUSED["damage_response"] - 1
    before, after = pres["file.provenance.count_before_after"]
    assert after == before + claims and pres["file.provenance.removed"] == 0
    assert pres["file.review_units.rules_added"] == len(SPANS)
    assert pres["file.obligations.changed_records"] == TOUCHED_RECORDS
    for f in COLLECTIONS:
        want = {"components": [COMPONENTS, COMPONENTS], "provenance": [0, claims]}
        assert pres[f"representation.{f}.removed_added"] == want.get(f, [0, 0]), f
    assert pres["representation.candidate_facts_before"] == sum(
        len(v) for v in ALREADY_MIXED.values()
    )
    assert pres["representation.new_family_facts_before"] == 0
    assert pres["representation.new_family_facts_after"] == dict(
        sorted(FAMILIES.items())
    )
    for fam, n in REUSED.items():
        before, after = pres["named.reused_family_counts_before_after"][fam]
        assert after == before + n, (fam, before, after)


# ---------------------------------------------------------------------------
# What the recorded facts state, resolved from the preview alone
# ---------------------------------------------------------------------------


def feature_cases(rep: Any) -> dict[str, Any]:
    """Read back from the preview: Rage's three benefits and the two rests."""
    resist = facts_on(rep, RESIST)
    (bonus,) = facts_on(rep, DAMAGE)
    (prohibition,) = facts_on(rep, NO_CONC)
    (length,) = [
        f for f in facts_on(rep, LONG_LEN) if type(f) is RestMinimumDurationFact
    ]
    activity = {
        k[0]: f
        for k in (LONG_LEN, SHORT_LEN)
        for f in facts_on(rep, k)
        if type(f) is RestActivityFact
    }
    (trance,) = facts_on(rep, TRANCE)
    starts = {
        k[0]: f.minimum_hit_points
        for k in (LONG_START, SHORT_START)
        for f in facts_on(rep, k)
    }
    interrupts = {k[0]: facts_on(rep, k)[0] for k in (LONG_INT, SHORT_INT)}
    (resume,) = facts_on(rep, LONG_RES)
    by_level = {r.level: r.bonus for r in bonus.bonus_by_level}
    return {
        "resistances": [
            [f.response.value, f.damage_type.value]
            for f in resist
            if type(f) is DamageResponseFact
        ],
        "rage_damage_ability": bonus.ability.value,
        "rage_damage_made_with": [m.value for m in bonus.made_with],
        "rage_damage_at_levels_1_3_8_9_15_16_20": [
            by_level[n] for n in (1, 3, 8, 9, 15, 16, 20)
        ],
        "rage_damage_levels": sorted(by_level),
        "prohibited": [x.value for x in prohibition.cannot],
        "long_rest_at_least_hours": length.at_least_hours,
        "start_minimum_hit_points": starts,
        "interruptions": {
            k: {
                "stopped_by": [[s.event.value, s.hours] for s in f.stopped_by],
                "benefits_of": f.benefits_of.value if f.benefits_of else None,
                "if_rested_at_least_hours": f.if_rested_at_least_hours,
            }
            for k, f in interrupts.items()
        },
        "long_rest_added_hours_per_interruption": resume.added_hours_per_interruption,
        "long_rest_exact_length_not_stated": not any(
            type(f).FAMILY.value == "rest_duration"
            for x in rep.components
            if x.record_key == LONG
            for f in x.all_facts()
        ),
        "short_rest_exact_length_still_one_hour": [
            f.hours
            for f in facts_on(rep, SHORT_LEN)
            if type(f).FAMILY.value == "rest_duration"
        ]
        == [1],
        "activity": {
            k: [
                f.sleep_at_least_hours,
                f.light_activity_at_most_hours,
                (
                    f.nothing_more_strenuous_than.value
                    if f.nothing_more_strenuous_than
                    else None
                ),
            ]
            for k, f in activity.items()
        },
        "trance": [
            type(trance).FAMILY.value,
            trance.rest.value,
            trance.finish_in_hours,
            trance.spent_in.value,
            trance.retains_consciousness,
        ],
        "rest_alternative_only_on_the_elf": [
            x.record_key
            for x in rep.components
            for f in x.all_facts()
            if type(f) is RestAlternativeFact
        ]
        == [ELF],
        "resourceful": [gain.on_finishing.value for gain in facts_on(rep, RESOURCEFUL)],
        "heroic_inspiration_limit": [
            [x.at_most, x.duplicate_may_go_to.value if x.duplicate_may_go_to else None]
            for x in facts_on(rep, ONLY_ONE)
        ],
        "unarmored_defense": [
            [x.base, [m.value for m in x.adds_modifiers], x.shield_allowed]
            for x in facts_on(rep, UD)
        ],
        "playability_families_each_on_their_one_component": {
            cls.FAMILY.value: sorted(
                "/".join(k) for k, f in new_family_facts(rep) if type(f) is cls
            )
            for cls in (
                HeroicInspirationGainFact,
                HeroicInspirationLimitFact,
                UnarmoredArmorClassFact,
            )
        },
    }


def assert_cases(found: dict[str, Any]) -> None:
    assert all(v is True for v in found.values() if isinstance(v, bool)), found
    assert found["resistances"] == [
        ["resistance", "bludgeoning"],
        ["resistance", "piercing"],
        ["resistance", "slashing"],
    ] or sorted(found["resistances"]) == [
        ["resistance", "bludgeoning"],
        ["resistance", "piercing"],
        ["resistance", "slashing"],
    ]
    assert found["rage_damage_ability"] == "strength"
    assert found["rage_damage_made_with"] == ["weapon", "unarmed_strike"]
    assert found["rage_damage_at_levels_1_3_8_9_15_16_20"] == [2, 2, 2, 3, 3, 4, 4]
    assert found["rage_damage_levels"] == list(range(1, 21))
    assert found["prohibited"] == ["maintain_concentration", "cast_spells"]
    assert found["long_rest_at_least_hours"] == 8
    assert found["start_minimum_hit_points"] == {LONG: 1, SHORT: 1}
    events = [
        ["rolling_initiative", None],
        ["casting_spell_other_than_cantrip", None],
        ["taking_damage", None],
    ]
    assert found["interruptions"] == {
        LONG: {
            "stopped_by": [*events, ["physical_exertion", 1]],
            "benefits_of": "short_rest",
            "if_rested_at_least_hours": 1,
        },
        SHORT: {
            "stopped_by": events,
            "benefits_of": None,
            "if_rested_at_least_hours": None,
        },
    }
    assert found["long_rest_added_hours_per_interruption"] == 1
    assert found["activity"] == {
        LONG: [6, 2, None],
        SHORT: [None, None, "light_activity"],
    }
    assert found["trance"] == [
        "rest_alternative",
        "long_rest",
        4,
        "trancelike_meditation",
        True,
    ]
    assert found["resourceful"] == ["long_rest"]
    assert found["heroic_inspiration_limit"] == [
        [1, "player_character_in_group_who_lacks_it"]
    ]
    assert found["unarmored_defense"] == [[10, ["dexterity", "constitution"], True]]
    assert found["playability_families_each_on_their_one_component"] == {
        "heroic_inspiration_gain": ["/".join(RESOURCEFUL)],
        "heroic_inspiration_limit": ["/".join(ONLY_ONE)],
        "unarmored_armor_class": ["/".join(UD)],
    }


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


DASH = ("glossary.dash", "extra_movement")


def _move(src: tuple[str, str], dst: tuple[str, str], cls: type) -> Any:
    def edit(rep: Any) -> Any:
        fact = _fact(src, cls)(rep)
        return _add(dst, fact)(_drop(src, _is(cls))(rep))

    return edit


def _second(key: tuple[str, str], cls: type, **changes: Any) -> Any:
    return lambda rep: _add(key, dataclasses.replace(_fact(key, cls)(rep), **changes))(
        rep
    )


def _reversed(key: tuple[str, str], cls: type, field: str) -> Any:
    def edit(rep: Any) -> Any:
        values = getattr(_fact(key, cls)(rep), field)
        return _swap(key, _is(cls), **{field: tuple(reversed(values))})(rep)

    return edit


#: Malformed variants, each of which native validation must refuse with a
#: finding holding the needle ("" is any finding).
MALFORMED: dict[str, tuple[Any, str]] = {
    "rage_damage_on_a_glossary_rule": (
        _move(DAMAGE, DASH, AttackDamageBonusFact),
        "attack_damage_bonus sits only on a class feature",
    ),
    "prohibition_on_a_glossary_rule": (
        _move(NO_CONC, DASH, EffectProhibitionFact),
        "effect_prohibition sits only on a class feature",
    ),
    "rest_start_on_a_class_feature": (
        _move(LONG_START, RAGE, RestStartRequirementFact),
        "rest_start_requirement sits only on a glossary rule",
    ),
    "a_second_start_requirement": (
        _second(LONG_START, RestStartRequirementFact, minimum_hit_points=2),
        "a component has at most one",
    ),
    "a_short_rest_rule_on_the_long_rest": (
        _second(LONG_RES, RestResumptionFact, rest=RestKind.SHORT_REST),
        "a rest's record names one rest",
    ),
    "resumption_without_its_interruption": (
        _drop(LONG_INT, _is(RestInterruptionFact)),
        "after an interruption its record does not state",
    ),
    "bonus_levels_descending": (
        _reversed(DAMAGE, AttackDamageBonusFact, "bonus_by_level"),
        "each level once, ascending",
    ),
    "means_reversed": (
        _reversed(DAMAGE, AttackDamageBonusFact, "made_with"),
        "printed order",
    ),
    "interruptions_reversed": (
        _reversed(LONG_INT, RestInterruptionFact, "stopped_by"),
        "printed order",
    ),
    "long_rest_gives_its_own_benefits": (
        _swap(LONG_INT, _is(RestInterruptionFact), benefits_of=RestKind.LONG_REST),
        "its own benefits",
    ),
    "resistance_dropped": (
        _drop(RESIST, _is(DamageResponseFact)),
        "requires fact family 'damage_response', which the component does not carry",
    ),
    "prohibition_dropped": (
        _drop(NO_CONC, _is(EffectProhibitionFact)),
        "requires fact family 'effect_prohibition', which the component does not "
        "carry",
    ),
    "rage_damage_without_its_claims": (
        _without_claims(DAMAGE, _is(AttackDamageBonusFact)),
        "",
    ),
    "activity_on_a_class_feature": (
        _move(LONG_LEN, RAGE, RestActivityFact),
        "rest_activity sits only on a glossary rule",
    ),
    "activity_on_a_species": (
        _move(SHORT_LEN, TRANCE, RestActivityFact),
        "rest_activity sits only on a glossary rule",
    ),
    "a_short_activity_on_the_long_rest": (
        _second(LONG_LEN, RestActivityFact, rest=RestKind.SHORT_REST),
        "a rest's record names one rest",
    ),
    "activity_with_no_bound": (
        _swap(SHORT_LEN, _is(RestActivityFact), nothing_more_strenuous_than=None),
        "a rest's activity states at least one bound",
    ),
    "activity_dropped": (
        _drop(LONG_LEN, _is(RestActivityFact)),
        "requires fact family 'rest_activity', which the component does not carry",
    ),
    "trance_on_the_glossary_long_rest": (
        _move(TRANCE, LONG_LEN, RestAlternativeFact),
        "rest_alternative sits only on a species",
    ),
    "trance_on_a_class_feature": (
        _move(TRANCE, RAGE, RestAlternativeFact),
        "rest_alternative sits only on a species",
    ),
    "trance_dropped": (
        _drop(TRANCE, _is(RestAlternativeFact)),
        "requires fact family 'rest_alternative', which the component does not "
        "carry",
    ),
    "resourceful_on_a_glossary_rule": (
        _move(RESOURCEFUL, LONG_START, HeroicInspirationGainFact),
        "heroic_inspiration_gain sits only on a species",
    ),
    "resourceful_on_a_class_feature": (
        _move(RESOURCEFUL, RAGE, HeroicInspirationGainFact),
        "heroic_inspiration_gain sits only on a species",
    ),
    "resourceful_dropped": (
        _drop(RESOURCEFUL, _is(HeroicInspirationGainFact)),
        "requires fact family 'heroic_inspiration_gain', which the component does "
        "not carry",
    ),
    "limit_on_a_species": (
        _move(ONLY_ONE, TRANCE, HeroicInspirationLimitFact),
        "heroic_inspiration_limit sits only on a general rule",
    ),
    "limit_on_a_glossary_rule": (
        _move(ONLY_ONE, LONG_START, HeroicInspirationLimitFact),
        "heroic_inspiration_limit sits only on a general rule",
    ),
    "limit_of_zero": (
        _swap(ONLY_ONE, _is(HeroicInspirationLimitFact), at_most=0),
        "is below its least source-valid value",
    ),
    "limit_dropped": (
        _drop(ONLY_ONE, _is(HeroicInspirationLimitFact)),
        "requires fact family 'heroic_inspiration_limit', which the component does "
        "not carry",
    ),
    "unarmored_defense_on_a_species": (
        _move(UD, TRANCE, UnarmoredArmorClassFact),
        "unarmored_armor_class sits only on a class feature",
    ),
    "a_second_unarmored_defense": (
        _second(UD, UnarmoredArmorClassFact, base=11),
        "a component has at most one",
    ),
    "unarmored_defense_repeats_a_modifier": (
        lambda rep: _swap(
            UD,
            _is(UnarmoredArmorClassFact),
            adds_modifiers=(_fact(UD, UnarmoredArmorClassFact)(rep).adds_modifiers[0],)
            * 2,
        )(rep),
        "adds at least one modifier, each once",
    ),
    "unarmored_defense_dropped": (
        _drop(UD, _is(UnarmoredArmorClassFact)),
        "requires fact family 'unarmored_armor_class', which the component does "
        "not carry",
    ),
}


def schema_30_refusals(rep: Any) -> dict[str, Any]:
    new = [f for _, f in new_family_facts(rep)]
    kept = {
        canon(f["fact"])
        for f in [
            *pinned_json(C17_CANDIDATE)["facts"],
            *pinned_json(C18_CANDIDATE)["facts"],
        ]
    }
    old = [
        f
        for x in rep.components
        if x.record_key == RAGE_REC
        for f in x.all_facts()
        if canon(fact_payload(f)) in kept
    ]
    reused = [f for _, f in candidate_facts(rep) if type(f) is DamageResponseFact]
    whole = schema_binding_violations(rep, BASE_SCHEMA)
    return {
        "schema_31_family_facts": len(new),
        "every_new_family_fact_refused_under_30": all(
            post_schema_3_violations(f, BASE_SCHEMA[0]) for f in new
        ),
        "every_new_family_fact_admitted_under_31": not any(
            post_schema_3_violations(f, SCHEMA[0]) for f in new
        ),
        "c17_c18_facts": len(old),
        "reused_damage_response_facts": len(reused),
        "every_c17_c18_and_reused_fact_admitted_under_30_and_31": not any(
            post_schema_3_violations(f, v)
            for f in [*old, *reused]
            for v in (BASE_SCHEMA[0], SCHEMA[0])
        ),
        "preview_declared_at_30_violations": len(whole),
        "preview_declared_at_30_first": whole[:2],
        "preview_declared_at_31_violations": len(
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
                out["schema_30_declaration"] = schema_30_refusals(
                    candidate.representation
                )
                out["feature_cases"] = feature_cases(candidate.representation)
                ids = {}
                for tag, x in (("preview", preview), ("c18_lifted", lifted)):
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
                    s, ids["c18_lifted"].projection_uuid, preview.oracle
                )
                back = run_publication_gate(
                    s, ids["preview"].projection_uuid, lifted.oracle
                )
                still = run_publication_gate(
                    s, ids["c18_lifted"].projection_uuid, lifted.oracle
                )
                out.update(
                    projection=str(ids["preview"].projection_uuid),
                    payload_hash=ids["preview"].payload_hash,
                    c18_lifted_projection=str(ids["c18_lifted"].projection_uuid),
                    c18_lifted_payload_hash=ids["c18_lifted"].payload_hash,
                    own_gate_passed=own.passed and not own.failures,
                    own_gate_failures=[f.detail for f in own.failures][:5],
                    c18_lifted_refused_against_preview=not cross.passed,
                    preview_refused_against_c18_lifted=not back.passed,
                    c18_lifted_own_gate_passes=still.passed and not still.failures,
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
    s30 = nat["schema_30_declaration"]
    assert s30["schema_31_family_facts"] == sum(NEW_TYPES.values())
    # On Rage's own record; Primal Knowledge's tenth sits on its own record.
    assert s30["c17_c18_facts"] == 9
    assert s30["reused_damage_response_facts"] == REUSED["damage_response"]
    assert s30["every_new_family_fact_refused_under_30"]
    assert s30["every_new_family_fact_admitted_under_31"]
    assert s30["every_c17_c18_and_reused_fact_admitted_under_30_and_31"]
    assert s30["preview_declared_at_30_violations"] > 0
    assert s30["preview_declared_at_31_violations"] == 0
    assert_cases(nat["feature_cases"])
    assert (
        nat["preview_reconstruction_clean"] and nat["c18_lifted_reconstruction_clean"]
    )
    assert nat["own_gate_passed"] and nat["c18_lifted_own_gate_passes"]
    assert nat["c18_lifted_refused_against_preview"]
    assert nat["preview_refused_against_c18_lifted"]
    assert len({nat["projection"], nat["c18_lifted_projection"], BASE_PROJECTION}) == 3


def older_schemas(
    base: AcceptedInputs, accepted: dict[str, MechanicalProposal]
) -> tuple[AcceptedInputs, dict[str, Any]]:
    """Everything accepted under an earlier schema reads unchanged under 31."""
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
        "c18_lift_ids": [r.lift_id for r in records],
        "c18_lifted_representation_unchanged": all(
            getattr(lifted.oracle.representation, f)
            == getattr(base.oracle.representation, f)
            for f in COLLECTIONS
        ),
        "c18_as_committed_is_legal_under_30_and_under_31": not (
            schema_binding_violations(base.oracle.representation, BASE_SCHEMA)
            or schema_binding_violations(base.oracle.representation, SCHEMA)
        ),
        "anchored_schemas_and_their_lift_paths_to_31": {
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
    assert older["c18_lift_ids"] == [LIFT_ID]
    assert older["c18_lifted_representation_unchanged"]
    assert older["c18_as_committed_is_legal_under_30_and_under_31"]
    paths = older["anchored_schemas_and_their_lift_paths_to_31"]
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
    of the touched records and the class table, the candidate's own removed
    from the preview."""
    added = collections.Counter(
        (f"{r['key'][0]}/{r['key'][1]}", canon(r["payload"])) for r in facts
    )

    def visible(index: Any) -> collections.Counter[tuple[str, str]]:
        seen: collections.Counter[tuple[str, str]] = collections.Counter()
        for key in (*TOUCHED_RECORDS, BARB):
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
    """Recorded C18 is still the selected, certified successor under the
    schema-31 build, what the delivered readers see, and what a recording of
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
    c18 = sha(SUCCESSOR.read_bytes())
    out: dict[str, Any] = {
        "selected_is_recorded_c18_byte_for_byte": serialize_accepted_inputs(selected)
        == SUCCESSOR.read_bytes(),
        "selected_declares_schema_30_under_the_schema_31_build": (
            selected.oracle.schema_version,
            selected.oracle.schema_hash,
        )
        == BASE_SCHEMA,
        "selected_oracle_identity": oracle_identity(selected.oracle),
        "c18_not_superseded": c18 not in SUPERSEDED_ORACLE_SHA256,
        "c18_is_the_only_unsuperseded_claimant": [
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
        and not any("c19" in n.lower() for n in oracle_files()),
        "certified_release": [str(x) for x in CERTIFIED_RELEASE],
        "selector_files_sha256": {
            f: sha((REPO / f).read_bytes()) for f in SELECTOR_FILES
        },
    }
    for tag, inputs in (("c18", selected), ("preview", preview)):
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
    assert sel["selected_is_recorded_c18_byte_for_byte"] and sel["c18_not_superseded"]
    assert sel["selected_declares_schema_30_under_the_schema_31_build"]
    assert sel["selected_oracle_identity"] == BASE_ORACLE_IDENTITY
    assert sel["c18_is_the_only_unsuperseded_claimant"]
    assert sel["preview_not_in_committed_oracles"]
    assert sel["certified_release"][2] == BASE_PROJECTION
    assert sel["c18"]["equals_certified_release"]
    assert "incompatible_certification" not in sel["c18"]["certify"].values()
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
    parser.add_argument("--rests", type=Path, required=True)
    parser.add_argument("--origins", type=Path, required=True)
    parser.add_argument("--classes", type=Path, required=True)
    parser.add_argument("--dry", action="store_true")
    args = parser.parse_args()
    t0 = time.monotonic()
    where = checkout()
    bind_candidate(C19)
    for p, digest in PINS.items():
        assert sha(p.read_bytes()) == digest, p
    oracles_before = oracle_files()
    selectors_before = {f: sha((REPO / f).read_bytes()) for f in SELECTOR_FILES}
    accepted = private_inputs(
        args.inputs,
        {
            "checks-actions-rests": args.rests,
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
    if args.dry:
        print(
            json.dumps(
                {
                    "dry": "pins, sweep, candidate round trip, span search, anchors",
                    "checkout": where,
                    "sweep": swept,
                    **{b: v[2] for b, v in built.items()},
                },
                indent=1,
            )
        )
        return
    rendered = {b: render(v[1]).encode("utf-8") for b, v in built.items()}
    preview = chain(base, built)
    data = serialize_accepted_inputs(preview)
    print("built", round(time.monotonic() - t0), "s", flush=True)
    print("preview", emit(PREVIEW, data), sha(data), flush=True)
    for b, text in rendered.items():
        path = HERE / f"preview/{b}-C19-PROPOSAL.json"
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
        "selection": sel,
        "committed_oracle_files_unchanged_by_run": oracle_files() == oracles_before,
        "committed_oracle_files": oracles_before,
        "selector_files_unchanged_by_run": selectors_before
        == {f: sha((REPO / f).read_bytes()) for f in SELECTOR_FILES},
        "pins_after": all(sha(p.read_bytes()) == d for p, d in PINS.items()),
    }
    text = json.dumps(report, indent=1, sort_keys=True) + "\n"
    for private in (args.inputs, args.rests, args.origins, args.classes, REPO):
        if private.resolve().as_posix() in text or str(private.resolve()) in text:
            raise AssertionError("a private or absolute path reached the report")
    # Not evidence: the unasserted report, so a failed proof can be read.
    (PREVIEW.parent / "c19-preview.unasserted.json").write_text(text, "utf-8")
    assert_control(replay)
    assert_preserved(pres)
    assert_older(older)
    assert_native(nat)
    assert_selection(sel)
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
