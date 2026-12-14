"""CRD Issue 15d -- native SIMULATED preview of raw candidate C23.

REVIEW MATERIAL ONLY: not an Owner acceptance, recording, publication or
activation. Run from a checkout of the pinned revision:

    python review-15d-m1/native-c23/build_c23_preview.py --inputs PRIVATE_DIR \
        --checks CHECKS_C19_PROPOSAL --origins ORIGINS_C22_PROPOSAL \
        --classes CLASSES_C22_PROPOSAL [--dry]

Construction (``native-c22/build_c22_preview.py``, adapted to C23):

* prior: the recorded C22 successor ``srd-5-2-1-corpus-8781d4e0-a3b-c22.json``
  at schema 34, read only;
* five touched batches, in the base's anchor order: ``actions-pilot`` (the
  Unarmed Strike's reach, effect choice and damage attack),
  ``class-option-catalogues`` (Gift of the Depths' Swim Speed),
  ``checks-actions-rests`` (Heroic Inspiration's reroll and cost, the one-die
  rule under Advantage or Disadvantage), ``character-origins-feats`` (Halfling
  Luck) and ``classes`` (Berserker Retaliation). 11 facts on 8 components: 7
  move prose_bound -> mixed, Retaliation (already mixed) gains its 3. Each
  batch's accepted proposal is pinned by rendered digest and identity-matched
  to the base's schema anchor. The two recovered proposals (paths named by the
  candidate's ``recovered_authority``) are loaded from JSON with
  ``expected_identity`` set to that anchor: no pickle is read;
* one contextual provenance claim per fact and source span, and one
  ExpectedRule per component and family;
* each batch is excised claim-based (``scripts/excise.py``, unchanged) and its
  new proposal accepted natively with SIMULATED evidence. The proposals declare
  schema 35, so native acceptance verifies and records ``5d-lift-schema-34-to-35``;
* control: the same chain with nothing added gives back recorded C22, lifted.

``--dry`` stops after pins, the sweep, the recovered-authority proof, the
candidate's round trip, the span search and the anchor check. Every output is
deterministic and write-once. The isolated release store is only ever copied
privately. The preview oracle and the proposals go to the git-ignored
``preview/``; the asserted proofs go to ``reports/``.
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
#: The C5/C8/.../C21 native scripts, used in place and unchanged (pinned).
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
    ActionAllowanceFact,
    ActionEconomyFact,
    AdvantageDieAlterationLimitFact,
    AttackMadeWith,
    AttackReachFact,
    DamageTriggeredAttackFact,
    DieRerollFact,
    EffectOptionChoiceFact,
    ExpendableResource,
    FormulaAttackFact,
    ProvenanceClaim,
    ProvenanceRole,
    ProvenanceTargetKind,
    ResourceExpenditureFact,
    SpeedGrantFact,
    fact_from_payload,
    fact_invariant_violations,
    fact_payload,
    fact_target_key,
    post_schema_3_violations,
    representation_schema_hash,
)
from afterworlds.ingestion.mechanical.schema_lift import (  # noqa: E402
    SCHEMA_34_HASH,
    SCHEMA_34_VERSION,
    SCHEMA_35_HASH,
    SCHEMA_35_VERSION,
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
    "5d-representation-schema-35",
    "be0a9e577e75b53d0c02d6d632650bac5826975c54aaf83e30b3703e678a5787",  # pragma: allowlist secret  # noqa: E501
)
#: The recorded schema 34 is the frozen, registered lift source.
BASE_SCHEMA = (
    "5d-representation-schema-34",
    "296300d2ac47752448b9dbc38f0da10b26300a1c47f162faf208cae14857aa5d",  # pragma: allowlist secret  # noqa: E501
)
assert (REPRESENTATION_SCHEMA_VERSION, representation_schema_hash()) == SCHEMA
assert (SCHEMA_35_VERSION, SCHEMA_35_HASH) == SCHEMA
assert (SCHEMA_34_VERSION, SCHEMA_34_HASH) == BASE_SCHEMA
LIFT_ID = "5d-lift-schema-34-to-35"
PRIOR_LIFT_ID = "5d-lift-schema-33-to-34"

#: SHA-256 of the committed ``oracles/srd-5-2-1-corpus-8781d4e0-a3b-c22.json``.
BASE_SHA256 = "294a6e728631a32ef9ca57aceabde921120887604195b8c0e626b84ef6d89f26"  # noqa: E501  # pragma: allowlist secret
#: ``oracle_identity`` of recorded C22.
BASE_ORACLE_IDENTITY = "1488245319fca0bf34ac5330798d2146e7251902f3315706bb8745ee066ab572"  # noqa: E501  # pragma: allowlist secret
#: Recorded C22's projection UUID (``CERTIFIED_RELEASE[2]``).
BASE_PROJECTION = "b5bfe933-af4c-502d-aa38-b0f195b356df"

SUCCESSOR = COMMITTED_ORACLE_DIR / "srd-5-2-1-corpus-8781d4e0-a3b-c22.json"
CAND = HERE.parent / "candidate-c23"
C23 = CAND / "c23.json"
C22_CANDIDATE = HERE.parent / "candidate-c22/c22.json"
SCRIPT_PINS = {
    "common.py": "20761dc0f9e13007cbb7270dae6fad7ba6d122899aa2e30ea03e0153369d9b07",  # noqa: E501  # pragma: allowlist secret
    "excise.py": "80a177b3787ba563156bf7994759729c91af8fe699a429ce9ec2fbe29f0162a3",  # noqa: E501  # pragma: allowlist secret
}
#: Pinned: the recorded C22 successor, the C22 candidate, the native scripts,
#: and (from the candidate's own pins, in ``bind_candidate``) the SRD sources
#: and the raw C23 candidate.
PINS: dict[Path, str] = {
    SUCCESSOR: BASE_SHA256,
    C22_CANDIDATE: "b88a11edab9bb76e6ce9bf90bd54e8c6da661c6b03eb8cf4e75e97ea1ad53c84",  # noqa: E501  # pragma: allowlist secret
    **{SCRIPTS / n: d for n, d in SCRIPT_PINS.items()},
}
CANDIDATE: dict[str, Any] = {}

#: The accepted proposal each touched batch is recorded from, in the base's
#: anchor order: rendered SHA-256, proposal identity, declared schema.
ACCEPTED: dict[str, tuple[str, str, str]] = {
    "actions-pilot": (
        "be243936b025d7dda8ef60c13e6e8c1f9940dda03963adb31f1ff15139291ff6",  # pragma: allowlist secret  # noqa: E501
        "51d72a0e059958dd33b2912e14c628aad6c2a9c02f1af8f070b7d3dcd33cf014",  # pragma: allowlist secret  # noqa: E501
        "5d-representation-schema-15",
    ),
    "class-option-catalogues": (
        "b4f6f226b013c9271d59afa4247bc021ba5a591cce88353185a58c0ffcb6884d",  # pragma: allowlist secret  # noqa: E501
        "6d11f46a95c5a03d519be29ccaea43895ede4930d678116c7b0615e9a24236c2",  # pragma: allowlist secret  # noqa: E501
        "5d-representation-schema-16",
    ),
    "checks-actions-rests": (
        "0d505a283611c9dd79ac8494730bf51aab6f050785c307ee93418f29f13a35f6",  # pragma: allowlist secret  # noqa: E501
        "850774468a6b36efd48186656e2f685c1024ccd622660ae14f5181b8471549e5",  # pragma: allowlist secret  # noqa: E501
        "5d-representation-schema-31",
    ),
    "character-origins-feats": (
        "2bd43df59ecab64abb90e2f10769fb3595bd80ffb491f70f873673ff33e695ec",  # pragma: allowlist secret  # noqa: E501
        "0fc722d1be358db83dcc7a71d448194ec7348bd02ad43628b249732ed8b943f2",  # pragma: allowlist secret  # noqa: E501
        "5d-representation-schema-34",
    ),
    "classes": (
        "961940a15ba5683b59b73114cfb1ac0bbb63269eb99a3ccbbc162482452be52b",  # pragma: allowlist secret  # noqa: E501
        "561a7651ce5e0f60a299c2bf49d70e35a40a12f1467ddcb6e88c50cafbf17996",  # pragma: allowlist secret  # noqa: E501
        "5d-representation-schema-34",
    ),
}
#: Recovered, identity-matched to the base's anchors; not typed here, only
#: proved (rules-glossary-completion: the glossary twin is not needed).
RECOVERED_UNTYPED = {
    "rules-glossary-completion": (
        "d184f15cfbe9e2d30fdc611f5030527d9e8c31261273842babd5f71a9ce9b2ec",  # pragma: allowlist secret  # noqa: E501
        "38dc2df713e64a8da6a7713f19b4ecb4ce58fbd47303de2c68d2b9195b2db34f",  # pragma: allowlist secret  # noqa: E501
        "5d-representation-schema-16",
    ),
}
AP, COC = "actions-pilot", "class-option-catalogues"
FROM_PACKET = {
    AP: "actions-pilot-RECOVERED-8781d4e0-a3b-PROPOSAL.json (recovered; content "
    "identity equals recorded C22's anchor)",
    COC: "class-option-catalogues-RECOVERED-8781d4e0-a3b-PROPOSAL.json (recovered; "
    "content identity equals recorded C22's anchor)",
    "checks-actions-rests": (
        "checks-actions-rests-C19-PROPOSAL.json (the C19 packet's rendered output)"
    ),
    "character-origins-feats": (
        "character-origins-feats-C22-PROPOSAL.json (the C22 packet's rendered output)"
    ),
    "classes": "classes-C22-PROPOSAL.json (the C22 packet's rendered output)",
}
#: The record-key prefix each touched batch's components carry.
PREFIX = {
    AP: ("glossary.",),
    COC: ("classes.",),
    "checks-actions-rests": ("play.",),
    "character-origins-feats": ("character_origins.", "feats."),
    "classes": ("classes.",),
}
STORE_LEAVES_SHA256 = "700b502bfd8091350677eb2ff8fe9263839829dc73638e0180ec2207c0f542f7"  # pragma: allowlist secret  # noqa: E501
#: Files whose content decides which successor is selected and shipped.
SELECTOR_FILES = (
    "src/afterworlds/ingestion/mechanical/oracle.py",
    "src/afterworlds/pipeline/rpg/capability.py",
    "MANIFEST.in",
    "pyproject.toml",
)

PREVIEW = HERE / "preview/srd-5-2-1-corpus-8781d4e0-a3b-c23-PREVIEW.json"
REPORT = HERE / "reports/c23-preview.json"
ORIGIN = (
    "CRD Issue 15d C23 native preview (review only): the accepted {batch} "
    "proposal {identity} with its raw C23 facts ({what}), at schema 35"
)
ORIGIN_WHAT = {
    AP: "the Unarmed Strike's reach, effect choice and damage attack",
    COC: "Gift of the Depths' Swim Speed",
    "checks-actions-rests": "Heroic Inspiration's reroll and cost, and the one-die "
    "rule under Advantage or Disadvantage",
    "character-origins-feats": "Halfling Luck's reroll",
    "classes": "Berserker Retaliation's trigger and attack",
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
SIMULATED_AT = "2026-12-14T00:00:00Z"
SIMULATED_RULE = (
    "SIMULATION ONLY - CRD Issue 15d C23 native preview; not an Owner "
    "acceptance or authorization"
)
#: The schema-35 families, and how many facts of each C23 adds.
NEW_TYPES = {
    DamageTriggeredAttackFact: 1,
    DieRerollFact: 2,
    AdvantageDieAlterationLimitFact: 1,
    AttackReachFact: 1,
    EffectOptionChoiceFact: 1,
    FormulaAttackFact: 1,
}
FAMILIES = {cls.FAMILY.value: n for cls, n in NEW_TYPES.items()}
#: Accepted families C23 reuses, and how many facts of each it adds.
REUSED = {
    ActionAllowanceFact.FAMILY.value: 1,
    ActionEconomyFact.FAMILY.value: 1,
    ResourceExpenditureFact.FAMILY.value: 1,
    SpeedGrantFact.FAMILY.value: 1,
}
FACTS, COMPONENTS, MOVES = 11, 8, 7
RET = ("classes.barbarian.path_of_the_berserker.retaliation", "retaliation")
LUCK = ("character_origins.halfling", "luck")
HI = ("play.d20_tests", "heroic_inspiration")
RR = ("play.d20_tests", "rerolls")
#: The accepted Opportunity Attack, whose shape Retaliation reuses.
OA = ("glossary.opportunity_attacks", "opportunity_attack")
#: The accepted Heroic Inspiration limit (C19), untouched.
HI_LIMIT = ("play.d20_tests", "only_one_heroic_inspiration")
#: A general rule and a creature, recorded in C21, for placement probes.
MONSTER_DEATH = ("play.damage_and_healing", "monster_death")
UNARMED = "glossary.unarmed_strike"
U_DEF, U_CHOICE, U_DAMAGE = (
    (UNARMED, "definition"),
    (UNARMED, "effect_choice"),
    (UNARMED, "damage_option"),
)
GIFT = (
    "classes.warlock.eldritch_invocation_options.gift_of_the_depths",
    "gift_of_the_depths",
)
#: The accepted (C22) Roving, whose Swim Speed shape Gift of the Depths reuses.
ROVING = ("classes.ranger.roving", "roving")
BATCH_OF: dict[tuple[str, str], str] = {}
ALREADY_MIXED: list[tuple[str, str]] = []
MOVED: list[tuple[str, str]] = []
TOUCHED_RECORDS: list[str] = []
#: Codex SRD/engineering determinations: never Owner decisions.
DETERMINATIONS = (
    "retaliation_damage_source",
    "luck_on_either_die",
    "heroic_inspiration_cost",
)
#: No applicability: every C23 condition is typed on its fact.
APPLIES: dict[tuple[str, str], Any] = {}
#: The spans each component's facts are claimed on (found by search, then held
#: to these).
SPANS: dict[tuple[tuple[str, str], str], tuple[str, ...]] = {
    (HI, "die_reroll"): ("79cf638a-18ea-538f-9596-fce9648bc5c8",),
    (HI, "resource_expenditure"): ("79cf638a-18ea-538f-9596-fce9648bc5c8",),
    (RR, "advantage_die_alteration_limit"): ("ed92b944-c402-5ff6-a571-d6c0550e9e28",),
    (LUCK, "die_reroll"): ("f6e52bc1-96dc-566a-8554-a23443e63f4a",),
    (RET, "action_economy"): ("03006973-3bdc-552c-9878-91bf5b865468",),
    (RET, "action_allowance"): ("03006973-3bdc-552c-9878-91bf5b865468",),
    (RET, "damage_triggered_attack"): ("03006973-3bdc-552c-9878-91bf5b865468",),
    (U_DEF, "attack_reach"): ("e0ad23dd-7127-5e8c-9934-abde41e845b7",),
    (U_CHOICE, "effect_option_choice"): ("e039c9cd-5fe2-59a7-b100-38ffd13f9840",),
    (U_DAMAGE, "formula_attack"): (
        "7c1fcf4b-9a8b-57f7-a012-b76bc417c895",
        "7d7788ac-394f-50dd-8116-a4186cd36e39",
        "8b133bd5-1e84-51c5-b020-1b79846e928d",
    ),
    (GIFT, "speed_grant"): ("0fbe6494-a501-5970-897f-2c635f9e3378",),
}
#: Accepted siblings that must stay byte-identical: the Opportunity Attack,
#: the Heroic Inspiration limit, the glossary's Heroic Inspiration (no twin),
#: the untyped Unarmed Strike options, Roving, Rage Damage and the general
#: rule probed.
SIBLINGS = (
    OA,
    HI_LIMIT,
    ("glossary.heroic_inspiration", "heroic_inspiration"),
    ROVING,
    (UNARMED, "grapple_option"),
    (UNARMED, "shove_option"),
    ("classes.barbarian.rage", "rage_damage"),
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
    assert path.resolve() == C23.resolve(), path
    CANDIDATE.update(cand)
    assert CANDIDATE["baseline"]["schema"] == BASE_SCHEMA[0]
    assert CANDIDATE["baseline"]["oracle"] == SUCCESSOR.name
    assert CANDIDATE["anchored_successor_sha256"] == BASE_SHA256
    assert CANDIDATE["schema_delta"]["to"] == SCHEMA[0]
    assert CANDIDATE["schema_delta"]["new_families"] == sorted(FAMILIES)
    assert CANDIDATE["schema_delta"]["reused_families"] == sorted(REUSED)
    assert CANDIDATE["schema_delta"]["new_vocabulary_members"] == {
        "ExpendableResource": [ExpendableResource.HEROIC_INSPIRATION.value]
    }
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
    PINS[C23] = sha(path.read_bytes())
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
    c22 = pinned_json(C22_CANDIDATE)
    inherited = CANDIDATE["left_prose_bound"][: len(c22["left_prose_bound"])]
    own = CANDIDATE["left_prose_bound"][len(c22["left_prose_bound"]) :]
    files = sorted({f["source"]["file"] for f in CANDIDATE["facts"]})
    deferred = json.dumps(CANDIDATE["not_in_this_candidate"])
    return {
        "typed_lines_per_file": {f: len(typed(f)) for f in files},
        # A line typed in part keeps its other clauses as prose, in C23's own
        # entries; no line an earlier candidate left as prose is typed here.
        "partly_typed_lines": {
            f: sorted(typed(f) & listed(f, own))
            for f in files
            if typed(f) & listed(f, own)
        },
        "no_inherited_left_prose_line_is_typed": all(
            not typed(f) & listed(f, inherited) for f in files
        ),
        "c22_left_prose_kept_whole": CANDIDATE["left_prose_bound"][
            : len(c22["left_prose_bound"])
        ]
        == c22["left_prose_bound"],
        "deferrals_named": all(
            x in deferred
            for x in (
                "Stroke of Luck",
                "Reliable Talent",
                "Indomitable Might",
                "Glibness",
                "Heroic Warrior",
            )
        ),
        "one_die_reading_named": "one_die_under_advantage_or_disadvantage"
        in CANDIDATE["readings_to_check"],
        # The one Owner decision is relayed; the three readings are Codex's.
        "owner_decision_named": "retaliation_when_hidden" in CANDIDATE["rulings"],
        "codex_determinations_named_and_not_as_rulings": set(
            CANDIDATE["determinations"]
        )
        == {*DETERMINATIONS, "who"}
        and not set(DETERMINATIONS) & set(CANDIDATE["rulings"])
        and "NOT Owner decisions" in CANDIDATE["determinations"]["who"],
        "no_missing_authority_left": "missing_authority" not in CANDIDATE,
        "recovered_authority_named": sorted(
            (r["batch"], r["anchored_proposal_identity"], r["typed_here"])
            for r in CANDIDATE["recovered_authority"]
        )
        == sorted(
            [(b, ACCEPTED[b][1], True) for b in (AP, COC)]
            + [(b, v[1], False) for b, v in RECOVERED_UNTYPED.items()]
        ),
        "c19_and_c22_deferrals_superseded": [
            (e["file"], e["lines"]) for e in CANDIDATE["supersedes_deferrals"]
        ]
        == [("playing-the-game.md", [413, 419]), ("classes.md", [9040])],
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
            "accepted_proposal_legal_under_schema_35": not schema_binding_violations(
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
    35 and otherwise unchanged, chained the same way, must give back recorded
    C22 lifted to schema 35."""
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
        "c22_lifted_oracle_identity": oracle_identity(lifted.oracle),
        "oracle_identity_equals_c22_lifted": oracle_identity(replayed.oracle)
        == oracle_identity(lifted.oracle),
        "everything_outside_acceptance_equals_c22_lifted": _outside_acceptance(
            serialize_accepted_inputs(replayed)
        )
        == _outside_acceptance(serialize_accepted_inputs(lifted)),
        "representation_equals_recorded_c22": all(
            set(getattr(replayed.oracle.representation, f))
            == set(getattr(base.oracle.representation, f))
            for f in COLLECTIONS
        ),
        "lifts": [lf.lift_id for lf in replayed.lifts][-2:],
    }


def assert_control(con: dict[str, Any]) -> None:
    assert con["oracle_identity_equals_c22_lifted"], con
    assert con["everything_outside_acceptance_equals_c22_lifted"]
    assert con["representation_equals_recorded_c22"]
    assert con["lifts"] == [PRIOR_LIFT_ID, LIFT_ID], con["lifts"]


def candidate_facts(rep: Any) -> list[tuple[tuple[str, str], Any]]:
    """Every fact of a family C23 types, on the 4 candidate components."""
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
    """What moved between recorded C22 and the preview, first on the two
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
        "file.representation_schema_is_schema_35": P["representation_schema"]
        == {"version": SCHEMA[0], "hash": SCHEMA[1]}
        and G["representation_schema"]
        == {"version": BASE_SCHEMA[0], "hash": BASE_SCHEMA[1]},
        "file.lifts_are_c22s_plus_exactly_34_to_35": P["acceptance"]["lifts"][:-1]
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
    out["acceptance.schema_anchors.order_is_c22s_with_the_touched_moved_last"] = [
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
    # Named siblings, byte for byte; every C22 fact kept.
    out["named.siblings_identical"] = {"/".join(k): gc[k] == pc[k] for k in SIBLINGS}
    c22 = pinned_json(C22_CANDIDATE)
    out["named.c22_facts"] = len(c22["facts"])
    out["named.every_c22_fact_kept_byte_identical"] = all(
        canon(f["fact"])
        in [canon(x) for x in X[(f["record_key"], f["component_key"])]["facts"]]
        for f in c22["facts"]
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
    # Every accepted fact of every family is kept, and exactly C23's are added.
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
    assert pres["named.c22_facts"] == 55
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
    """Read back from the preview: Retaliation's trigger and attack, its reuse
    of the accepted Opportunity Attack's shape, the two rerolls, what Heroic
    Inspiration costs, the one-die limit, and the untouched siblings."""

    def of(key: tuple[str, str], cls: type) -> list[dict[str, Any]]:
        return [fact_payload(f) for f in facts_on(rep, key) if type(f) is cls]

    def shape(key: tuple[str, str]) -> list[dict[str, Any]]:
        return sorted(
            (
                fact_payload(f)
                for f in facts_on(rep, key)
                if type(f) in (ActionEconomyFact, ActionAllowanceFact)
            ),
            key=canon,
        )

    unarmed = [x for x in rep.components if x.record_key == UNARMED and x.semantic_key]
    return {
        "retaliation_attack": of(RET, DamageTriggeredAttackFact),
        "retaliation_shape_equals_the_opportunity_attack": shape(RET) == shape(OA)
        and len(shape(RET)) == 2,
        "retaliation_other_families": sorted(
            fact_payload(f)["family"] for f in facts_on(rep, RET)
        ),
        "luck": of(LUCK, DieRerollFact),
        "heroic_inspiration": of(HI, DieRerollFact) + of(HI, ResourceExpenditureFact),
        "one_die": of(RR, AdvantageDieAlterationLimitFact),
        "heroic_inspiration_limit_unchanged_families": sorted(
            fact_payload(f)["family"] for f in facts_on(rep, HI_LIMIT)
        ),
        "unarmed_strike_handling": {x.semantic_key: x.handling.value for x in unarmed},
        "unarmed_reach": of(U_DEF, AttackReachFact),
        "unarmed_choice": of(U_CHOICE, EffectOptionChoiceFact),
        "unarmed_choice_names_its_record_components": all(
            o in {x.semantic_key for x in unarmed}
            for f in of(U_CHOICE, EffectOptionChoiceFact)
            for o in f["options"]
        ),
        "unarmed_damage": of(U_DAMAGE, FormulaAttackFact),
        "gift": of(GIFT, SpeedGrantFact),
        "gift_equals_rovings_swim_speed": of(GIFT, SpeedGrantFact)
        == [f for f in of(ROVING, SpeedGrantFact) if f["mode"] == "swim"],
    }


def assert_cases(found: dict[str, Any]) -> None:
    assert found["retaliation_attack"] == [
        {
            "family": "damage_triggered_attack",
            "from_creature_within_ft": 5,
            "range_class": "melee",
            "made_with": [
                AttackMadeWith.WEAPON.value,
                AttackMadeWith.UNARMED_STRIKE.value,
            ],
        }
    ], found["retaliation_attack"]
    assert found["retaliation_shape_equals_the_opportunity_attack"]
    assert found["retaliation_other_families"] == sorted(
        [
            "action_allowance",
            "action_economy",
            "damage_triggered_attack",
            "progression_entry",
        ]
    ), found["retaliation_other_families"]
    assert found["luck"] == [
        {
            "family": "die_reroll",
            "context": "d20_test",
            "on_face": 1,
            "must_use_new_roll": True,
        }
    ], found["luck"]
    assert found["heroic_inspiration"] == [
        {
            "family": "die_reroll",
            "context": None,
            "on_face": None,
            "must_use_new_roll": True,
        },
        {
            "family": "resource_expenditure",
            "resource": ExpendableResource.HEROIC_INSPIRATION.value,
            "expended": True,
        },
    ], found["heroic_inspiration"]
    assert found["one_die"] == [
        {
            "family": "advantage_die_alteration_limit",
            "at_most_dice": 1,
            "roller_chooses": True,
        }
    ], found["one_die"]
    assert found["heroic_inspiration_limit_unchanged_families"] == [
        "heroic_inspiration_limit"
    ], found["heroic_inspiration_limit_unchanged_families"]
    assert found["unarmed_strike_handling"] == {
        "damage_option": "mixed",
        "definition": "mixed",
        "effect_choice": "mixed",
        "grapple_option": "mixed",
        "shove_option": "prose_bound",
    }, found["unarmed_strike_handling"]
    assert found["unarmed_reach"] == [
        {"family": "attack_reach", "range_class": "melee", "reach_feet": 5}
    ], found["unarmed_reach"]
    assert found["unarmed_choice"] == [
        {
            "family": "effect_option_choice",
            "options": ["damage_option", "grapple_option", "shove_option"],
        }
    ], found["unarmed_choice"]
    assert found["unarmed_choice_names_its_record_components"]
    assert found["unarmed_damage"] == [
        {
            "family": "formula_attack",
            "attack_ability": "strength",
            "adds_proficiency_bonus": True,
            "damage_type": "bludgeoning",
            "damage_base": 1,
            "damage_ability": "strength",
        }
    ], found["unarmed_damage"]
    assert found["gift"] == [
        {
            "family": "speed_grant",
            "mode": "swim",
            "feet": None,
            "equal_to_speed": True,
            "chosen": None,
        }
    ], found["gift"]
    assert found["gift_equals_rovings_swim_speed"]


def recovered_authority(base: AcceptedInputs) -> dict[str, Any]:
    """Each recovered proposal the candidate names: the file is pinned by
    digest, loads from JSON with ``expected_identity`` set to recorded C22's
    anchor, and declares the anchored schema; the typed components' spans are
    all accepted in the batch they are typed from. No pickle is read."""
    anchors = {a.batch_id: a for a in base.schema_anchors}
    batch_of_span = {r.span_id: r.batch_id for r in base.acceptances}
    pins = {**{b: ACCEPTED[b] for b in (AP, COC)}, **RECOVERED_UNTYPED}
    out: dict[str, Any] = {}
    for r in CANDIDATE["recovered_authority"]:
        batch, path = r["batch"], REPO / r["rendered_file"]
        rendered, identity, declared = pins[batch]
        p = load_proposal(path, expected_identity=anchors[batch].proposal_identity)
        out[batch] = {
            "file_pinned": sha(path.read_bytes()) == rendered == r["rendered_sha256"],
            "identity_equals_c22_anchor": proposal_identity(p)
            == identity
            == anchors[batch].proposal_identity
            == r["anchored_proposal_identity"],
            "declared_schema_is_anchored": p.schema_version
            == declared
            == anchors[batch].schema_version
            == r["schema"],
            "typed_here": r["typed_here"],
        }
    for tag, record in (("unarmed_strike", UNARMED), ("gift_of_the_depths", GIFT[0])):
        spans = {
            b.span_id
            for b in base.oracle.representation.prose_bindings
            if b.record_key == record
        }
        out[f"{tag}_spans_accepted_in"] = sorted({batch_of_span[s] for s in spans})
    return out


def assert_recovered(found: dict[str, Any]) -> None:
    assert set(found) >= {AP, COC, *RECOVERED_UNTYPED}, found
    for batch in (AP, COC, *RECOVERED_UNTYPED):
        row = found[batch]
        assert row["file_pinned"] and row["identity_equals_c22_anchor"], row
        assert row["declared_schema_is_anchored"], row
        assert row["typed_here"] is (batch in ACCEPTED), row
    assert found["unarmed_strike_spans_accepted_in"] == [AP], found
    assert found["gift_of_the_depths_spans_accepted_in"] == [COC], found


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


ATTACK, REROLL, LIMIT = (
    DamageTriggeredAttackFact,
    DieRerollFact,
    AdvantageDieAlterationLimitFact,
)
ECONOMY, ALLOWANCE, SPEND = (
    ActionEconomyFact,
    ActionAllowanceFact,
    ResourceExpenditureFact,
)
REACH, CHOICE, FORMULA, SWIM = (
    AttackReachFact,
    EffectOptionChoiceFact,
    FormulaAttackFact,
    SpeedGrantFact,
)
PLACED = "sits only on a species, class feature or feat"
ON_GLOSSARY = "sits only on a glossary rule"
PAIRED = "sits beside the Reaction and the one attack roll it is taken with"


def _drop_needle(family: str) -> str:
    return f"requires fact family '{family}', which the component does not carry"


#: Malformed variants, each of which native validation must refuse with a
#: finding holding the needle ("" is any finding).
MALFORMED: dict[str, tuple[Any, str]] = {
    "retaliation_attack_on_a_general_rule": (
        _move(RET, MONSTER_DEATH, ATTACK),
        f"damage_triggered_attack {PLACED}",
    ),
    "retaliation_without_its_reaction": (
        _drop(RET, _is(ECONOMY)),
        f"damage_triggered_attack {PAIRED}",
    ),
    "retaliation_without_its_one_attack": (
        _drop(RET, _is(ALLOWANCE)),
        f"damage_triggered_attack {PAIRED}",
    ),
    "retaliation_within_0_feet": (
        _swap(RET, _is(ATTACK), from_creature_within_ft=0),
        "is below its least source-valid value",
    ),
    "retaliation_means_reversed": (
        _swap(
            RET,
            _is(ATTACK),
            made_with=(AttackMadeWith.UNARMED_STRIKE, AttackMadeWith.WEAPON),
        ),
        "each means once, in printed order",
    ),
    "luck_on_face_21": (
        _swap(LUCK, _is(REROLL), on_face=21),
        "a face only of the d20 it names",
    ),
    "luck_face_without_its_d20": (
        _swap(LUCK, _is(REROLL), context=None),
        "a face only of the d20 it names",
    ),
    "inspiration_spent_without_its_reroll": (
        _drop(HI, _is(REROLL)),
        "spending heroic_inspiration sits beside the die_reroll it pays for",
    ),
    "one_die_limit_on_a_species": (
        _move(RR, LUCK, LIMIT),
        "advantage_die_alteration_limit sits only on a general rule",
    ),
    "one_die_limit_twice": (
        _second(RR, LIMIT, roller_chooses=False),
        "states 2 advantage_die_alteration_limit facts",
    ),
    "one_die_limit_zero": (
        _swap(RR, _is(LIMIT), at_most_dice=0),
        "is below its least source-valid value",
    ),
    "retaliation_attack_dropped": (
        _drop(RET, _is(ATTACK)),
        _drop_needle("damage_triggered_attack"),
    ),
    "luck_reroll_dropped": (_drop(LUCK, _is(REROLL)), _drop_needle("die_reroll")),
    "inspiration_cost_dropped": (
        _drop(HI, _is(SPEND)),
        _drop_needle("resource_expenditure"),
    ),
    "one_die_limit_dropped": (
        _drop(RR, _is(LIMIT)),
        _drop_needle("advantage_die_alteration_limit"),
    ),
    "luck_without_its_claims": (_without_claims(LUCK, _is(REROLL)), ""),
    "retaliation_attack_without_its_claims": (
        _without_claims(RET, _is(ATTACK)),
        "",
    ),
    "unarmed_reach_on_a_class_feature": (
        _move(U_DEF, RET, REACH),
        f"attack_reach {ON_GLOSSARY}",
    ),
    "unarmed_damage_attack_on_a_class_feature": (
        _move(U_DAMAGE, RET, FORMULA),
        f"formula_attack {ON_GLOSSARY}",
    ),
    "unarmed_reach_0_feet": (
        _swap(U_DEF, _is(REACH), reach_feet=0),
        "is below its least source-valid value",
    ),
    "unarmed_damage_base_negative": (
        _swap(U_DAMAGE, _is(FORMULA), damage_base=-1),
        "is below its least source-valid value",
    ),
    "unarmed_damage_attack_twice": (
        _second(U_DAMAGE, FORMULA, damage_base=0),
        "states 2 formula_attack facts",
    ),
    "unarmed_choice_of_one_option": (
        _swap(U_CHOICE, _is(CHOICE), options=("damage_option",)),
        "an effect choice names at least two distinct option components",
    ),
    "unarmed_choice_names_a_stray_option": (
        _swap(U_CHOICE, _is(CHOICE), options=("damage_option", "trip_option")),
        "which are no other component of this record",
    ),
    "unarmed_damage_attack_dropped": (
        _drop(U_DAMAGE, _is(FORMULA)),
        _drop_needle("formula_attack"),
    ),
    "unarmed_choice_dropped": (
        _drop(U_CHOICE, _is(CHOICE)),
        _drop_needle("effect_option_choice"),
    ),
    "gift_swim_speed_on_a_general_rule": (
        _move(GIFT, MONSTER_DEATH, SWIM),
        f"speed_grant {PLACED}",
    ),
    "gift_swim_speed_dropped": (_drop(GIFT, _is(SWIM)), _drop_needle("speed_grant")),
    "unarmed_reach_without_its_claims": (_without_claims(U_DEF, _is(REACH)), ""),
}
#: No applicability probe: C23 sets no component applicability.
PROBES: dict[str, Any] = {}


def _spends_heroic_inspiration(f: Any) -> bool:
    return type(f) is SPEND and f.resource is ExpendableResource.HEROIC_INSPIRATION


def schema_34_refusals(rep: Any) -> dict[str, Any]:
    new = [f for _, f in new_family_facts(rep)]
    member = [
        f
        for x in rep.components
        for f in x.all_facts()
        if _spends_heroic_inspiration(f)
    ]
    # C22's facts on C22's own components: the same payloads recur elsewhere.
    c22 = pinned_json(C22_CANDIDATE)["facts"]
    kept = {(f["record_key"], f["component_key"], canon(f["fact"])) for f in c22}
    old = [
        f
        for x in rep.components
        for f in x.all_facts()
        if (x.record_key, x.semantic_key, canon(fact_payload(f))) in kept
    ]
    whole = schema_binding_violations(rep, BASE_SCHEMA)
    reused = [f for f in facts_on(rep, RET) if type(f) in (ECONOMY, ALLOWANCE)] + [
        f for f in facts_on(rep, GIFT) if type(f) is SWIM
    ]
    return {
        "reused_family_facts": len(reused),
        "every_reused_family_fact_admitted_under_34_and_35": not any(
            post_schema_3_violations(f, v)
            for f in reused
            for v in (BASE_SCHEMA[0], SCHEMA[0])
        ),
        "schema_35_family_facts": len(new),
        "every_new_family_fact_refused_under_34": all(
            post_schema_3_violations(f, BASE_SCHEMA[0]) for f in new
        ),
        "every_new_family_fact_admitted_under_35": not any(
            post_schema_3_violations(f, SCHEMA[0]) for f in new
        ),
        "heroic_inspiration_spends": len(member),
        "heroic_inspiration_member_refused_under_34_admitted_under_35": all(
            post_schema_3_violations(f, BASE_SCHEMA[0])
            and not post_schema_3_violations(f, SCHEMA[0])
            for f in member
        ),
        "c22_facts": len(old),
        "every_c22_fact_admitted_under_34_and_35": not any(
            post_schema_3_violations(f, v)
            for f in old
            for v in (BASE_SCHEMA[0], SCHEMA[0])
        ),
        "preview_declared_at_34_violations": len(whole),
        "preview_declared_at_34_first": whole[:2],
        "preview_declared_at_35_violations": len(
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
                out["schema_34_declaration"] = schema_34_refusals(
                    candidate.representation
                )
                out["feature_cases"] = feature_cases(candidate.representation)
                ids = {}
                for tag, x in (("preview", preview), ("c22_lifted", lifted)):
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
                    s, ids["c22_lifted"].projection_uuid, preview.oracle
                )
                back = run_publication_gate(
                    s, ids["preview"].projection_uuid, lifted.oracle
                )
                still = run_publication_gate(
                    s, ids["c22_lifted"].projection_uuid, lifted.oracle
                )
                out.update(
                    projection=str(ids["preview"].projection_uuid),
                    payload_hash=ids["preview"].payload_hash,
                    c22_lifted_projection=str(ids["c22_lifted"].projection_uuid),
                    c22_lifted_payload_hash=ids["c22_lifted"].payload_hash,
                    own_gate_passed=own.passed and not own.failures,
                    own_gate_failures=[f.detail for f in own.failures][:5],
                    c22_lifted_refused_against_preview=not cross.passed,
                    preview_refused_against_c22_lifted=not back.passed,
                    c22_lifted_own_gate_passes=still.passed and not still.failures,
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
    s34 = nat["schema_34_declaration"]
    assert s34["schema_35_family_facts"] == sum(NEW_TYPES.values())
    assert s34["c22_facts"] == 55
    # Retaliation's reaction and one attack, and Gift's Swim Speed; the spend
    # is schema-35-only.
    assert s34["reused_family_facts"] == 3
    assert s34["every_reused_family_fact_admitted_under_34_and_35"]
    assert s34["every_new_family_fact_refused_under_34"]
    assert s34["every_new_family_fact_admitted_under_35"]
    assert s34["heroic_inspiration_spends"] == 1
    assert s34["heroic_inspiration_member_refused_under_34_admitted_under_35"]
    assert s34["every_c22_fact_admitted_under_34_and_35"]
    assert s34["preview_declared_at_34_violations"] > 0
    assert s34["preview_declared_at_35_violations"] == 0
    assert_cases(nat["feature_cases"])
    assert (
        nat["preview_reconstruction_clean"] and nat["c22_lifted_reconstruction_clean"]
    )
    assert nat["own_gate_passed"] and nat["c22_lifted_own_gate_passes"]
    assert nat["c22_lifted_refused_against_preview"]
    assert nat["preview_refused_against_c22_lifted"]
    assert len({nat["projection"], nat["c22_lifted_projection"], BASE_PROJECTION}) == 3


def older_schemas(
    base: AcceptedInputs, accepted: dict[str, MechanicalProposal]
) -> tuple[AcceptedInputs, dict[str, Any]]:
    """Everything accepted under an earlier schema reads unchanged under 35."""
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
        "c22_lift_ids": [r.lift_id for r in records],
        "c22_lifted_representation_unchanged": all(
            getattr(lifted.oracle.representation, f)
            == getattr(base.oracle.representation, f)
            for f in COLLECTIONS
        ),
        "c22_as_committed_is_legal_under_34_and_under_35": not (
            schema_binding_violations(base.oracle.representation, BASE_SCHEMA)
            or schema_binding_violations(base.oracle.representation, SCHEMA)
        ),
        "anchored_schemas_and_their_lift_paths_to_35": {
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
    assert older["c22_lift_ids"] == [LIFT_ID]
    assert older["c22_lifted_representation_unchanged"]
    assert older["c22_as_committed_is_legal_under_34_and_under_35"]
    paths = older["anchored_schemas_and_their_lift_paths_to_35"]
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
    """Recorded C22 is still the selected, certified successor under the
    schema-35 build, what the delivered readers see, and what a recording of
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
    c22 = sha(SUCCESSOR.read_bytes())
    out: dict[str, Any] = {
        "selected_is_recorded_c22_byte_for_byte": serialize_accepted_inputs(selected)
        == SUCCESSOR.read_bytes(),
        "selected_declares_schema_34_under_the_schema_35_build": (
            selected.oracle.schema_version,
            selected.oracle.schema_hash,
        )
        == BASE_SCHEMA,
        "selected_oracle_identity": oracle_identity(selected.oracle),
        "c22_not_superseded": c22 not in SUPERSEDED_ORACLE_SHA256,
        "c22_is_the_only_unsuperseded_claimant": [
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
        and not any("c23" in n.lower() for n in oracle_files()),
        "certified_release": [str(x) for x in CERTIFIED_RELEASE],
        "selector_files_sha256": {
            f: sha((REPO / f).read_bytes()) for f in SELECTOR_FILES
        },
    }
    for tag, inputs in (("c22", selected), ("preview", preview)):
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
    assert sel["selected_is_recorded_c22_byte_for_byte"] and sel["c22_not_superseded"]
    assert sel["selected_declares_schema_34_under_the_schema_35_build"]
    assert sel["selected_oracle_identity"] == BASE_ORACLE_IDENTITY
    assert sel["c22_is_the_only_unsuperseded_claimant"]
    assert sel["preview_not_in_committed_oracles"]
    assert sel["certified_release"][2] == BASE_PROJECTION
    assert sel["c22"]["equals_certified_release"]
    assert "incompatible_certification" not in sel["c22"]["certify"].values()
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
    parser.add_argument("--checks", type=Path, required=True)
    parser.add_argument("--origins", type=Path, required=True)
    parser.add_argument("--classes", type=Path, required=True)
    parser.add_argument("--dry", action="store_true")
    args = parser.parse_args()
    t0 = time.monotonic()
    where = checkout()
    bind_candidate(C23)
    for p, digest in PINS.items():
        assert sha(p.read_bytes()) == digest, p
    oracles_before = oracle_files()
    selectors_before = {f: sha((REPO / f).read_bytes()) for f in SELECTOR_FILES}
    recovered_files = {
        r["batch"]: REPO / r["rendered_file"]
        for r in CANDIDATE["recovered_authority"]
        if r["typed_here"]
    }
    accepted = private_inputs(
        args.inputs,
        {
            **recovered_files,
            "checks-actions-rests": args.checks,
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
    recovered = recovered_authority(base)
    assert_recovered(recovered)
    found_spans = {(r["key"], r["payload"]["family"]): r["spans"] for r in facts}
    if args.dry:
        print(
            json.dumps(
                {
                    "dry": "pins, sweep, candidate round trip, span search, anchors",
                    "checkout": where,
                    "sweep": swept,
                    "recovered_authority": recovered,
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
        path = HERE / f"preview/{b}-C23-PROPOSAL.json"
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
        "recovered_authority": recovered,
        "selection": sel,
        "committed_oracle_files_unchanged_by_run": oracle_files() == oracles_before,
        "committed_oracle_files": oracles_before,
        "selector_files_unchanged_by_run": selectors_before
        == {f: sha((REPO / f).read_bytes()) for f in SELECTOR_FILES},
        "pins_after": all(sha(p.read_bytes()) == d for p, d in PINS.items()),
    }
    text = json.dumps(report, indent=1, sort_keys=True) + "\n"
    for private in (args.inputs, args.checks, args.origins, args.classes, REPO):
        if private.resolve().as_posix() in text or str(private.resolve()) in text:
            raise AssertionError("a private or absolute path reached the report")
    # Not evidence: the unasserted report, so a failed proof can be read.
    (PREVIEW.parent / "c23-preview.unasserted.json").write_text(
        text, "utf-8", newline="\n"
    )
    assert_control(replay)
    assert_preserved(pres)
    assert_older(older)
    assert_native(nat)
    assert_recovered(recovered)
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
