"""CRD Issue 15d M1 -- native SIMULATED preview of raw candidate C11.

REVIEW MATERIAL ONLY: not an Owner acceptance, recording, publication or
activation. Run from this checkout's root with ``src`` first on
``PYTHONPATH``:

    PYTHONIOENCODING=utf-8 PYTHONPATH=src python \
        review-15d-m1/native-c11/build_c11_preview.py --inputs PRIVATE_DIR [--twice]

Construction (the reviewed C10 method, ``build_c10_preview.py``, under schema
24):

* prior: the recorded C10 successor ``srd-5-2-1-corpus-8781d4e0-a3b-c10.json``
  (``ebaf532c...``);
* the five touched batches' accepted proposals: the C10 packet's four rendered
  proposals and the CRD Issue 15c packet's rendered ``classes`` proposal, read
  from a private copy (``--inputs``) pinned by rendered digest and
  identity-matched to the successor's schema anchors;
* Part A: each of the 336 creature profiles gains one ``creature_initiative``
  fact, typed exactly as ``c11.json`` states it. Part B: each of the 58
  subclass feature components gains one ``progression_entry`` fact as
  ``c11.json`` states it, and moves from prose_bound to mixed (facts, prose,
  retention reason and bindings otherwise unchanged). Part C (Owner Decision
  2026-12-05, D1 A / D2 a): each creating effect that prints a turn placement
  gains one ``created_creature_turn`` fact on the component bound to the
  clause. The clauses are ``TURN_CLAUSES``; a source sweep must find exactly
  those, and the candidate correspondence's typed routes must agree with them;
* one contextual provenance claim per fact on the one span bound to that
  component holding the fact's quote (for the four profiles printing no
  Initiative, the AC line where the entry would appear, as C9 did for an
  empty Skills entry), and one ExpectedRule per (component, family, span) in
  that span's review unit. Re-declared at the schema-24 pair;
* in the successor's anchor order each touched batch is excised claim-based
  (``scripts/excise.py``, the C5/C8/C9/C10 native script, unchanged) and its
  new proposal accepted natively with SIMULATED evidence. The first
  acceptance records the registered 23 -> 24 lift.

The isolated release store is only ever copied privately. Proofs, each
asserted, go to ``reports/``; the preview oracle and proposals go to the
git-ignored ``preview/``.
"""

from __future__ import annotations

import argparse
import collections
import dataclasses
import datetime
import functools
import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any
from uuid import UUID

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
#: The C5/C8/C9/C10 native scripts, used in place and unchanged (pinned below).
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
    CreatedCreatureTurn,
    CreatedCreatureTurnFact,
    CreatureInitiativeFact,
    CreatureSizeFact,
    ProgressionEntryFact,
    ProvenanceClaim,
    ProvenanceRole,
    ProvenanceTargetKind,
    fact_from_payload,
    fact_invariant_violations,
    fact_key,
    fact_payload,
    fact_target_key,
    post_schema_3_violations,
    representation_schema_hash,
)
from afterworlds.ingestion.mechanical.schema_lift import (  # noqa: E402
    SCHEMA_23_HASH,
    SCHEMA_23_VERSION,
    SCHEMA_24_HASH,
    SCHEMA_24_VERSION,
    lift_accepted_inputs,
    lift_for,
    schema_binding_violations,
    verify_lift,
)
from afterworlds.persistence.database import (  # noqa: E402
    create_engine,
    create_session_factory,
)
from afterworlds.persistence.orm.base import Base  # noqa: E402

AFTERWORLDS_FILE = Path(afterworlds.__file__).resolve()
assert AFTERWORLDS_FILE.is_relative_to(REPO / "src"), AFTERWORLDS_FILE
assert REPRESENTATION_SCHEMA_VERSION == SCHEMA_24_VERSION
assert representation_schema_hash() == SCHEMA_24_HASH
assert SCHEMA_24_HASH == (
    "59b5eee2cf35058905ed7f8664eb7430795daeba08e36f199b2fe4bab132f4f5"  # pragma: allowlist secret  # noqa: E501
)
#: The accepted schema 23 is the frozen, registered lift source.
assert SCHEMA_23_HASH == (
    "22c9ba0a9a01ecf8c329158eb1d0a1a31d83935e010a7fe1977e396fb5635461"  # pragma: allowlist secret  # noqa: E501
)
LIFT_ID = "5d-lift-schema-23-to-24"

CAND = HERE.parent / "candidate-c11"
SUCCESSOR = COMMITTED_ORACLE_DIR / "srd-5-2-1-corpus-8781d4e0-a3b-c10.json"
C11 = CAND / "c11.json"
CORRESPONDENCE = CAND / "correspondence.json"
INVENTORY = CAND / "inventory.json"
SRC = REPO / "docs/sources/community/dnd-5e-srd-markdown"
SCRIPT_PINS = {
    "common.py": "20761dc0f9e13007cbb7270dae6fad7ba6d122899aa2e30ea03e0153369d9b07",  # noqa: E501  # pragma: allowlist secret
    "excise.py": "80a177b3787ba563156bf7994759729c91af8fe699a429ce9ec2fbe29f0162a3",  # noqa: E501  # pragma: allowlist secret
}
#: Pinned: the accepted C10 successor, the raw C11 candidate files.
PINS: dict[Path, str] = {
    SUCCESSOR: "ebaf532cfe28463779e31de13ebbdec27867ed13842ec0661d34510ed15259d3",  # noqa: E501  # pragma: allowlist secret
    C11: "96fc4d7f200282337c7802e066255637d296aafac7780b53e870fa80a819d92f",  # noqa: E501  # pragma: allowlist secret
    CORRESPONDENCE: "66469d22d3a026f2f38641da6d1a525adcd49ff4e4225116b745e0fde9a948a7",  # noqa: E501  # pragma: allowlist secret
    INVENTORY: "6d0a07c4fe024812618404b6d4d63dc7d511683c7409949010a8bfc9e957a5a5",  # noqa: E501  # pragma: allowlist secret
    **{SCRIPTS / n: d for n, d in SCRIPT_PINS.items()},
}
for _rel, _digest in json.loads(C11.read_bytes())["pins"].items():
    PINS.setdefault(REPO / _rel, _digest)

#: The accepted proposal each touched batch was last recorded from: (file
#: name in ``--inputs/proposals``, rendered SHA-256). Identity comes from the
#: successor's schema anchor.
ACCEPTED: dict[str, tuple[str, str]] = {
    "classes": (
        "classes-15c-PROPOSAL.json",
        "f072c480f6331d98003de46020f679b3b6ca6b633ee95e9a9aeb1c7ab6957945",  # pragma: allowlist secret  # noqa: E501
    ),
    "spell-descriptions": (
        "spell-descriptions-C10-PROPOSAL.json",
        "bfca393667f054dc30594c7a58a7da919f58295ae09ab575b6e78f1e163d3019",  # pragma: allowlist secret  # noqa: E501
    ),
    "magic-items": (
        "magic-items-C10-PROPOSAL.json",
        "0d1e5df71af2f954556acb20a552b7b0fd3b64299db86a9e1d0aea8c283568c3",  # pragma: allowlist secret  # noqa: E501
    ),
    "monsters": (
        "monsters-C10-PROPOSAL.json",
        "4aa791847cb33d9909d9b558c37c6157199e6ff0c74fdec4814a18eaa3fa04c6",  # pragma: allowlist secret  # noqa: E501
    ),
    "animals": (
        "animals-C10-PROPOSAL.json",
        "c9e9c90b65b50914d1c59706aa06d694bef7484fa32f02440bb9bb4a8ea6b665",  # pragma: allowlist secret  # noqa: E501
    ),
}
STORE_LEAVES_SHA256 = "700b502bfd8091350677eb2ff8fe9263839829dc73638e0180ec2207c0f542f7"  # pragma: allowlist secret  # noqa: E501

AFTER = CreatedCreatureTurn.AFTER_CREATOR
#: Every printed turn-placement clause for a created creature, by source line:
#: (creating effect's record, placement, quote). Owner Decision 2026-12-05:
#: D1 A types them; D2 a reads Find Steed's shared count as a tie under the
#: printed Ties rule, with its ridden and Incapacitated branches kept. The
#: Owner's decision named 15 clauses; source verification on 2026-12-05 found
#: Simulacrum (5009, on the creator's turn) and True Polymorph's Object into
#: Creature (5674), typed on the same terms and listed for the Owner. Pact of
#: the Chain's forms are Find Familiar familiars (2296): no fact of its own.
TURN_CLAUSES: dict[tuple[str, int], tuple[str, CreatedCreatureTurn, str]] = {
    ("spells.md", 406): (
        "spells.animate_objects",
        AFTER,
        "In combat, it shares your Initiative count and takes its turn "
        "immediately after yours.",
    ),
    ("spells.md", 2296): (
        "spells.find_familiar",
        CreatedCreatureTurn.OWN_ROLL,
        "It rolls its own Initiative and acts on its own turn.",
    ),
    ("spells.md", 2315): (
        "spells.find_steed",
        CreatedCreatureTurn.SHARES_CREATOR_COUNT,
        "In combat, it shares your Initiative count, and it functions as a "
        "controlled mount while you ride it",
    ),
    ("spells.md", 2750): (
        "spells.giant_insect",
        AFTER,
        "In combat, the creature shares your Initiative count, but it takes its "
        "turn immediately after yours.",
    ),
    ("spells.md", 5009): (
        "spells.simulacrum",
        CreatedCreatureTurn.ON_CREATOR_TURN,
        "It obeys your commands and acts on your turn in combat.",
    ),
    ("spells.md", 5275): (
        "spells.summon_dragon",
        AFTER,
        "In combat, the creature shares your Initiative count, but it takes its "
        "turn immediately after yours.",
    ),
    ("spells.md", 5674): (
        "spells.true_polymorph",
        AFTER,
        "In combat, it takes its turns immediately after yours",
    ),
    ("magic-items.md", 970): (
        "magic_items.bag_of_tricks",
        AFTER,
        "it acts immediately after you on your Initiative count",
    ),
    ("magic-items.md", 1225): (
        "magic_items.bowl_of_commanding_water_elementals",
        AFTER,
        "takes its turn immediately after you on your Initiative count",
    ),
    ("magic-items.md", 1245): (
        "magic_items.brazier_of_commanding_fire_elementals",
        AFTER,
        "takes its turn immediately after you on your Initiative count",
    ),
    ("magic-items.md", 1390): (
        "magic_items.censer_of_controlling_air_elementals",
        AFTER,
        "takes its turn immediately after you on your Initiative count",
    ),
    ("magic-items.md", 1939): (
        "magic_items.elemental_gem",
        AFTER,
        "takes its turn immediately after you on your Initiative count",
    ),
    ("magic-items.md", 2094): (
        "magic_items.figurine_of_wondrous_power",
        AFTER,
        "takes its turn immediately after you on your Initiative count",
    ),
    ("magic-items.md", 4526): (
        "magic_items.staff_of_the_python",
        AFTER,
        "shares your Initiative count, taking its turn immediately after yours",
    ),
    ("magic-items.md", 4615): (
        "magic_items.stone_of_controlling_earth_elementals",
        AFTER,
        "takes its turn immediately after you on your Initiative count",
    ),
    ("monsters-A-Z.md", 17176): (
        "monsters.treant.treant",
        AFTER,
        "The tree takes its turn immediately after the treant on the same "
        "Initiative count",
    ),
    ("monsters-A-Z.md", 1936): (
        "monsters.black_pudding.black_pudding",
        CreatedCreatureTurn.INHERITS_CREATOR_COUNT,
        "Each new pudding is one size smaller than the original pudding and acts "
        "on its Initiative.",
    ),
    ("monsters-A-Z.md", 12494): (
        "monsters.ochre_jelly.ochre_jelly",
        CreatedCreatureTurn.INHERITS_CREATOR_COUNT,
        "Each new jelly is one size smaller than the original jelly and acts on "
        "its Initiative.",
    ),
    ("monsters-A-Z.md", 17246): (
        "monsters.troll.troll",
        AFTER,
        "The limb acts immediately after the troll's turn.",
    ),
}
#: The two clauses source verification added to the Owner's 15.
SOURCE_VERIFIED_ADDITIONS = {("spells.md", 5009), ("spells.md", 5674)}
#: The Black Pudding and Ochre Jelly Split print "acts on its Initiative".
#: Owner Decision 2026-12-05: "Use the original creature's Initiative count
#: for both Splits" -- recorded as inherits_creator_count, an executable
#: interpretation of the printed words, labelled as the Owner's.
OWNER_READ_CLAUSES = {("monsters-A-Z.md", 1936), ("monsters-A-Z.md", 12494)}
#: Find Steed's span must hold its whole printed rule, branches included.
FIND_STEED_CLAUSES = (
    "it shares your Initiative count",
    "it functions as a controlled mount while you ride it",
    "If you have the Incapacitated condition, the steed takes its turn "
    "immediately after yours and acts independently",
)
#: The source sweep for turn-placement clauses, over every SRD source file.
SWEEP = re.compile(
    r"acts on your turn|on your turn in combat|turns? immediately after "
    r"(?:yours|you|your)|your initiative count|its own initiative|shares your "
    r"initiative|after (?:the|its) [a-z]+'s turn|same initiative count|acts on "
    r"its initiative",
    re.I,
)
CANDIDATE_PLACEMENT = {
    "after_creator": AFTER,
    "own_roll": CreatedCreatureTurn.OWN_ROLL,
    "shares_creator_count_branched": CreatedCreatureTurn.SHARES_CREATOR_COUNT,
    "on_creator_turn": CreatedCreatureTurn.ON_CREATOR_TURN,
    # Printed "acts on its Initiative": the Owner's reading of 2026-12-05.
    "acts_on_its_initiative": CreatedCreatureTurn.INHERITS_CREATOR_COUNT,
}

PREVIEW = HERE / "preview/srd-5-2-1-corpus-8781d4e0-a3b-c11-PREVIEW.json"
ORIGIN = (
    "CRD Issue 15d M1 C11 native preview (review only): the accepted {batch} "
    "proposal {identity} with its raw C11 creature_initiative, progression_entry "
    "and created_creature_turn facts, declared at schema 24"
)
COLLECTIONS = (
    "records",
    "components",
    "prose_bindings",
    "relationships",
    "references",
    "provenance",
)
SIMULATED_AT = "2026-12-05T00:00:00Z"
SIMULATED_RULE = (
    "SIMULATION ONLY - CRD Issue 15d M1 C11 native preview; not an Owner "
    "acceptance or authorization"
)
INITIATIVE, SUBCLASS, TURNS = 336, 58, len(TURN_CLAUSES)
FAMILIES = {
    CreatureInitiativeFact: "creature_initiative",
    ProgressionEntryFact: "progression_entry",
    CreatedCreatureTurnFact: "created_creature_turn",
}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def norm(text: str) -> str:
    return " ".join(text.replace("&emsp;", " ").split())


def private_inputs(root: Path) -> dict[str, Path]:
    """The private copies, each pinned; the store is pointed at by ``common``."""
    store = root / "rel/afterworlds.db"
    assert sha(store.read_bytes()) == c.STORE_SHA256, store
    leaves = root / "rel/leaves.json"
    assert sha(leaves.read_bytes()) == STORE_LEAVES_SHA256, leaves
    for name, digest in SCRIPT_PINS.items():
        assert sha((root / "scripts" / name).read_bytes()) == digest, name
    c.G1_WORK, c.STORE, c.LEAVES = store.parent, store, leaves
    out = {}
    for batch, (name, rendered) in ACCEPTED.items():
        path = root / "proposals" / name
        assert sha(path.read_bytes()) == rendered, path
        out[batch] = path
    return out


def sweep() -> dict[str, Any]:
    """Every printed turn-placement clause in the SRD sources, against
    ``TURN_CLAUSES`` and the candidate correspondence's entry routes."""
    found = set()
    for path in sorted(SRC.glob("*.md")):
        for i, line in enumerate(path.read_text("utf-8").split("\n"), 1):
            # A legendary action's "Immediately after another creature's turn"
            # places an action, not a created creature.
            if SWEEP.search(line) and "Legendary Action Uses" not in line:
                found.add((path.name, i))
    corr = json.loads(CORRESPONDENCE.read_bytes())
    typed: set[tuple[str, int]] = set()
    silent: dict[tuple[str, int], str] = {}
    disagreements = []
    for r in corr["entry_routes"]:
        at = (r["source"]["file"], r["source"]["line"])
        if r["placement"] == "silent":
            silent[at] = r["effect"]
            continue
        if r.get("basis") == "inherited":
            continue
        typed.add(at)
        effect, turn, _ = TURN_CLAUSES.get(at, (None, None, None))
        # Pact of the Chain's forms are Find Familiar's: the same clause.
        placement = CANDIDATE_PLACEMENT.get(r["placement"])
        if effect != r["effect"] or placement is not turn:
            disagreements.append(f"{at} {r['effect']} {r['placement']}")
    return {
        "sweep_lines": sorted(f"{f}:{n}" for f, n in found),
        "sweep_equals_turn_clauses": found == set(TURN_CLAUSES),
        "owner_read_clauses": sorted(f"{f}:{n}" for f, n in OWNER_READ_CLAUSES),
        "candidate_typed_routes": len(typed),
        "candidate_typed_equals_turn_clauses": typed == set(TURN_CLAUSES),
        "candidate_disagreements": sorted(disagreements),
        "source_verified_not_typed_in_candidate": sorted(
            f"{f}:{n} {TURN_CLAUSES[(f, n)][0]} (candidate: "
            f"{silent.get((f, n), 'untraced')})"
            for f, n in set(TURN_CLAUSES) - set(typed)
        ),
    }


def rows() -> list[dict[str, Any]]:
    """Every fact to add: component, payload, family, quote and kind."""
    raw = json.loads(C11.read_bytes())
    corr = json.loads(CORRESPONDENCE.read_bytes())
    prof = {(r["record_key"], r["component_key"]): r for r in corr["creature_profiles"]}
    out = []
    for f in raw["part_a"]["facts"]:
        key = (f["record_key"], f["component_key"])
        r = prof[key]
        source = f["source"]
        if f["fact"]["modifier"] is None:
            # Prints none: cite the AC line, where the entry would appear.
            start, end = r["stat_block_lines"]
            lines = c.lines(source["file"])
            (at,) = [
                i for i in range(start, end + 1) if lines[i - 1].startswith("**AC**")
            ]
            source = {"file": source["file"], "line": at, "quote": lines[at - 1]}
        out.append(
            {
                "key": key,
                "payload": f["fact"],
                "source": source,
                "claim_spans": r["claim_spans"],
                "kind": "initiative",
            }
        )
    for f in raw["part_b"]["facts"]:
        out.append(
            {
                "key": (f["record_key"], f["component_key"]),
                "payload": f["fact"],
                "source": f["source"],
                "claim_spans": [f["heading_span"]],
                "handling": f["handling"],
                "kind": "subclass",
            }
        )
    for (file, line), (effect, turn, quote) in TURN_CLAUSES.items():
        branched = turn is CreatedCreatureTurn.SHARES_CREATOR_COUNT
        out.append(
            {
                "effect": effect,
                "payload": {
                    "family": "created_creature_turn",
                    "turn": turn.value,
                    "controlled_while_ridden": branched,
                    "independent_after_incapacitated_creator": branched,
                },
                "source": {"file": file, "line": line, "quote": quote},
                "kind": "turn",
            }
        )
    counts = collections.Counter(r["kind"] for r in out)
    assert counts == {"initiative": INITIATIVE, "subclass": SUBCLASS, "turn": TURNS}
    return out


@functools.cache
def proposal(path: Path) -> MechanicalProposal:
    return load_proposal(path)


def holding(
    candidates: list[str], quote: str, spans: dict[str, Any], leaves: dict[str, str]
) -> list[str]:
    return sorted(
        s
        for s in candidates
        if s in spans
        and norm(quote)
        in norm(leaves[spans[s].leaf_id][spans[s].char_start : spans[s].char_end])
    )


def text_of(sid: str, spans: dict[str, Any], leaves: dict[str, str]) -> str:
    s = spans[sid]
    return norm(leaves[s.leaf_id][s.char_start : s.char_end])


def build_one(
    batch: str,
    path: Path,
    identity: str,
    facts: list[dict[str, Any]],
    leaves: dict[str, str],
) -> tuple[MechanicalProposal, MechanicalProposal, dict[str, Any]]:
    p = proposal(path)
    assert proposal_identity(p) == identity, batch
    rep = p.proposed_representation
    spans = {x.span.span_id: x.span for x in p.proposed_spans}
    bound: dict[tuple[str, str], list[str]] = collections.defaultdict(list)
    for b in rep.prose_bindings:
        bound[(b.record_key, b.component_key)].append(b.span_id)
    unit_of_leaf = {
        leaf: u.unit_id for u in p.proposed_review_units for leaf in u.leaf_ids
    }
    added: dict[tuple[str, str], list[Any]] = collections.defaultdict(list)
    handling: dict[tuple[str, str], ComponentHandling] = {}
    claims = []
    rules: dict[str, list[ExpectedRule]] = collections.defaultdict(list)
    chosen: dict[str, dict[str, str]] = collections.defaultdict(dict)
    for f in facts:
        key, source = f["key"], f["source"]
        assert source["quote"] in c.lines(source["file"])[source["line"] - 1], f
        (sid,) = held = holding(bound[key], source["quote"], spans, leaves)
        assert held == [sid], ("quote on exactly one bound span", key, held)
        assert sid in f.get("claim_spans", [sid]), ("span in correspondence", key)
        if f["kind"] == "turn" and f["effect"] == "spells.find_steed":
            assert all(
                norm(x) in text_of(sid, spans, leaves) for x in FIND_STEED_CLAUSES
            )
        fact = fact_from_payload(f["payload"])
        assert fact_payload(fact) == f["payload"], f["payload"]
        assert FAMILIES[type(fact)] == f["payload"]["family"]
        assert not fact_invariant_violations(fact), (key, f["payload"])
        assert fact not in added[key], (key, f["payload"])
        added[key].append(fact)
        if f["kind"] == "subclass":
            before = ComponentHandling(f["handling"]["before"])
            after = ComponentHandling(f["handling"]["after"])
            assert after is ComponentHandling.MIXED, key
            if before is not after:
                handling[key] = after
            f["handling_before"] = before
        claims.append(
            ProvenanceClaim(
                ProvenanceTargetKind.FACT,
                fact_target_key(*key, fact, ""),
                sid,
                ProvenanceRole.CONTEXTUAL,
            )
        )
        rule = ExpectedRule(
            record_key=key[0],
            component_key=key[1],
            fact_family=f["payload"]["family"],
            source_span_ids=(sid,),
        )
        unit = unit_of_leaf[spans[sid].leaf_id]
        if rule not in rules[unit]:
            rules[unit].append(rule)
        chosen[f"{key[0]}/{key[1]}"][f["payload"]["family"]] = sid
    want_before = {
        f["key"]: f["handling_before"] for f in facts if f["kind"] == "subclass"
    }
    components = []
    for comp in rep.components:
        key = (comp.record_key, comp.semantic_key)
        if key in added:
            have = {type(x) for x in comp.all_facts()}
            assert not have & {CreatureInitiativeFact, CreatedCreatureTurnFact}, key
            if key in want_before:
                assert comp.handling is want_before[key], (key, comp.handling)
                assert not any(
                    type(x) is ProgressionEntryFact for x in comp.all_facts()
                ), key
            elif any(type(x) is CreatureInitiativeFact for x in added[key]):
                assert comp.handling is ComponentHandling.MIXED, key
                assert any(type(x) is CreatureSizeFact for x in comp.facts), key
            else:
                # A creating effect: a prose-bound one becomes mixed, as the
                # subclass features do; its prose and bindings are unchanged.
                assert not any(type(x) is CreatureSizeFact for x in comp.facts), key
                if comp.handling is ComponentHandling.PROSE_BOUND:
                    handling[key] = ComponentHandling.MIXED
            comp = dataclasses.replace(
                comp,
                facts=(*comp.facts, *added[key]),
                handling=handling.get(key, comp.handling),
            )
        components.append(comp)
    changed = [
        (a, b) for a, b in zip(rep.components, components, strict=True) if a != b
    ]
    assert len(changed) == len(added), (batch, len(changed), len(added))
    for was, now in changed:
        n = len(was.facts)
        assert now.facts[:n] == was.facts
        assert dataclasses.replace(now, facts=was.facts, handling=was.handling) == was
    assert len(set(claims)) == len(claims) and not set(claims) & set(rep.provenance)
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
        proposal_origin=ORIGIN.format(batch=batch, identity=identity),
        schema_version=SCHEMA_24_VERSION,
        schema_hash=SCHEMA_24_HASH,
    )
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
    by_family = collections.Counter(
        FAMILIES[type(x)] for v in added.values() for x in v
    )
    return (
        p,
        new,
        {
            "accepted_proposal_identity": identity,
            "accepted_rendered_sha256": ACCEPTED[batch][1],
            "accepted_from_schema": p.schema_version,
            "components_touched": len(added),
            "facts_added": sum(len(v) for v in added.values()),
            "facts_by_family": dict(sorted(by_family.items())),
            "claims_added": len(claims),
            "expected_rules_added": sum(len(v) for v in rules.values()),
            "handling_changed": sorted(f"{k[0]}/{k[1]}" for k in handling),
            "claimed_span": dict(chosen),
        },
    )


def batch_of(
    paths: dict[str, Path],
) -> tuple[dict[tuple[str, str], str], dict[str, set[str]]]:
    """Each component key's one owning batch among the touched proposals, and
    each record key's component keys in that batch."""
    owner: dict[tuple[str, str], str] = {}
    components: dict[str, set[str]] = collections.defaultdict(set)
    for batch, path in paths.items():
        for comp in proposal(path).proposed_representation.components:
            key = (comp.record_key, comp.semantic_key)
            assert key not in owner, key
            owner[key] = batch
            components[comp.record_key].add(comp.semantic_key)
    return owner, components


def place_turns(
    facts: list[dict[str, Any]], paths: dict[str, Path], leaves: dict[str, str]
) -> None:
    """Give each turn clause the one component of its effect bound to it."""
    for f in facts:
        if f["kind"] != "turn":
            continue
        hits = []
        for batch, path in paths.items():
            p = proposal(path)
            spans = {x.span.span_id: x.span for x in p.proposed_spans}
            for b in p.proposed_representation.prose_bindings:
                if b.record_key == f["effect"] and holding(
                    [b.span_id], f["source"]["quote"], spans, leaves
                ):
                    hits.append((batch, b.record_key, b.component_key))
        assert len(set(hits)) == 1, ("clause bound to one component", f["effect"], hits)
        f["key"] = hits[0][1:]


def build(
    base: AcceptedInputs, paths: dict[str, Path]
) -> dict[str, tuple[MechanicalProposal, MechanicalProposal, dict[str, Any]]]:
    facts = rows()
    leaves = c.leaf_texts()
    place_turns(facts, paths, leaves)
    _PLACED[:] = facts
    owner, _ = batch_of(paths)
    by_batch: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    for f in facts:
        by_batch[owner[f["key"]]].append(f)
    out = {}
    for batch, fs in by_batch.items():
        (anchor,) = [a for a in base.schema_anchors if a.batch_id == batch]
        assert anchor.proposal_identity is not None, batch
        out[batch] = build_one(
            batch, paths[batch], anchor.proposal_identity, fs, leaves
        )
    assert set(out) == set(ACCEPTED)
    inventory = json.loads(INVENTORY.read_bytes())
    touched = inventory["part_a_creature_initiative"]["touched_components_by_batch"]
    for batch, n in touched.items():
        assert out[batch][2]["facts_by_family"]["creature_initiative"] == n, batch
    total = collections.Counter()
    for v in out.values():
        total.update(v[2]["facts_by_family"])
    assert total == {
        "creature_initiative": INITIATIVE,
        "progression_entry": SUBCLASS,
        "created_creature_turn": TURNS,
    }, total
    # College of Lore's Bonus Proficiencies is already mixed; the rest move,
    # with every prose-bound creating effect.
    moved = {k for v in out.values() for k in v[2]["handling_changed"]}
    subclass = {"/".join(f["key"]) for f in facts if f["kind"] == "subclass"}
    turns = {"/".join(f["key"]) for f in facts if f["kind"] == "turn"}
    assert len(moved & subclass) == SUBCLASS - 1, len(moved & subclass)
    assert moved - subclass <= turns
    return out


def chain(
    base: AcceptedInputs, built: dict[str, tuple[Any, Any, Any]]
) -> AcceptedInputs:
    state = base
    for batch in [a.batch_id for a in base.schema_anchors if a.batch_id in built]:
        accepted, new, _ = built[batch]
        (old,) = [b for b in state.batches if b.batch_id == batch]
        excised, _ = excise(state, {batch: accepted.proposed_representation})
        state = accept_proposal(
            new,
            batch_id=batch,
            resolved_scope=old.resolved_scope,
            resolved_review_units=tuple(u.unit_id for u in new.proposed_review_units),
            prior=excised,
            rule=SIMULATED_RULE,
            reviewer=c.SIMULATED_REVIEWER,
            accepted_at=SIMULATED_AT,
        )
    return state


def aligned_components(raw: set[Any], assembled: tuple[Any, ...]) -> set[Any]:
    """*raw* components with their facts in the assembled counterpart's order,
    only when the counterpart holds exactly the same facts (by ``fact_key`` as
    a multiset) and every other field is equal (the C10 rule)."""
    by_key = {(x.record_key, x.semantic_key): x for x in assembled}
    out = set()
    for comp in raw:
        twin = by_key.get((comp.record_key, comp.semantic_key))
        if (
            twin is not None
            and sorted(map(fact_key, comp.facts)) == sorted(map(fact_key, twin.facts))
            and dataclasses.replace(comp, facts=twin.facts) == twin
        ):
            comp = twin
        out.add(comp)
    return out


NEW_TYPES = tuple(FAMILIES)


def _added(comp: Any, before: Any) -> list[Any]:
    """*comp*'s facts that *before* does not hold, by fact key."""
    old = collections.Counter(map(fact_key, before.all_facts()))
    out = []
    for f in comp.all_facts():
        if old[fact_key(f)]:
            old[fact_key(f)] -= 1
        else:
            out.append(f)
    return out


def preserved(
    base: AcceptedInputs, data: bytes, built: dict[str, Any], preview: AcceptedInputs
) -> dict[str, Any]:
    """The C10 builder's preservation proofs, at 23 -> 24."""
    touched = set(built)
    G, P = json.loads(serialize_accepted_inputs(base)), json.loads(data)

    def keep(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [r for r in rows if r["batch_id"] not in touched]

    out: dict[str, Any] = {
        f"acceptance.{f}.untouched_rows_identical_in_order": keep(G["acceptance"][f])
        == keep(P["acceptance"][f])
        for f in ("batches", "records", "review_unit_records", "schema_anchors")
    }
    g_anchor = [a["batch_id"] for a in G["acceptance"]["schema_anchors"]]
    p_anchor = [a["batch_id"] for a in P["acceptance"]["schema_anchors"]]
    out["acceptance.schema_anchors.order_is_untouched_then_touched_in_c10_order"] = (
        p_anchor
        == [b for b in g_anchor if b not in touched]
        + [b for b in g_anchor if b in touched]
    )
    out["acceptance.batch_set_unchanged"] = sorted(g_anchor) == sorted(p_anchor)
    (lift,) = P["acceptance"]["lifts"][len(G["acceptance"]["lifts"]) :]
    out["lifts.prefix_unchanged"] = (
        P["acceptance"]["lifts"][:-1] == G["acceptance"]["lifts"]
    )
    out["lifts.added_exactly_23_to_24"] = (
        lift["lift_id"] == LIFT_ID
        and (lift["from_version"], lift["from_hash"])
        == (SCHEMA_23_VERSION, SCHEMA_23_HASH)
        and (lift["to_version"], lift["to_hash"]) == (SCHEMA_24_VERSION, SCHEMA_24_HASH)
    )
    out["representation_schema.was_23_now_24"] = G["representation_schema"] == {
        "version": SCHEMA_23_VERSION,
        "hash": SCHEMA_23_HASH,
    } and P["representation_schema"] == {
        "version": SCHEMA_24_VERSION,
        "hash": SCHEMA_24_HASH,
    }
    for k in (
        "reference_resolutions",
        "spans",
        "release_binding",
        "semantic_policy_hash",
        "semantic_policy_version",
        "artifact_kind",
    ):
        out[k] = G[k] == P[k]
    out["resolution_records"] = G["acceptance"].get(
        "reference_resolution_records"
    ) == P["acceptance"].get("reference_resolution_records")
    out["policy_transitions"] = G["acceptance"].get("policy_transitions") == P[
        "acceptance"
    ].get("policy_transitions")
    touched_units = {
        r["unit_id"]
        for r in G["acceptance"]["review_unit_records"]
        if r["batch_id"] in touched
    }
    g_units, p_units = (
        [u for u in X["review_units"] if u["unit_id"] not in touched_units]
        for X in (G, P)
    )
    out["review_units.other_batches"] = g_units == p_units
    gu = {u["unit_id"]: u for u in G["review_units"] if u["unit_id"] in touched_units}
    pu = {u["unit_id"]: u for u in P["review_units"] if u["unit_id"] in touched_units}
    added_rules: collections.Counter[str] = collections.Counter()
    only_rules = gu.keys() == pu.keys()
    for uid in gu:
        a, b = dict(gu[uid]), dict(pu.get(uid, {}))
        ra, rb = a.pop("expected_rules", []), b.pop("expected_rules", [])
        only_rules &= a == b and all(r in rb for r in ra)
        new_rules = [r for r in rb if r not in ra]
        only_rules &= all(r["fact_family"] in FAMILIES.values() for r in new_rules)
        added_rules.update(r["fact_family"] for r in new_rules)
    out["review_units.touched_changed_only_by_added_c11_rules"] = only_rules
    out["review_units.expected_rules_added"] = dict(sorted(added_rules.items()))
    expected = {
        tuple(k.split("/")) for v in built.values() for k in v[2]["claimed_span"]
    }
    gob = {o["record_key"]: o for o in G["obligations"]}
    pob = {o["record_key"]: o for o in P["obligations"]}
    out["obligations.changed_only_on_fact_records"] = gob.keys() == pob.keys() and {
        k for k in gob if gob[k] != pob[k]
    } <= {k[0] for k in expected}
    gr, pr = base.oracle.representation, preview.oracle.representation
    for f in COLLECTIONS:
        before, after = set(getattr(gr, f)), set(getattr(pr, f))
        old = set().union(
            *(getattr(v[0].proposed_representation, f) for v in built.values())
        )
        new = set().union(
            *(getattr(v[1].proposed_representation, f) for v in built.values())
        )
        if f == "components":
            old = aligned_components(old, gr.components)
            new = aligned_components(new, pr.components)
        out[f"representation.{f}.delta_is_the_proposal_delta"] = (
            before - after == old - new
        ) and (after - before == new - old)
        out[f"representation.{f}.count_before_after"] = [len(before), len(after)]
    gc = {(x.record_key, x.semantic_key): x for x in gr.components}
    pc = {(x.record_key, x.semantic_key): x for x in pr.components}
    moved = {k for k in gc if gc[k] != pc.get(k)}
    out["components.same_keys"] = gc.keys() == pc.keys()
    out["components.changed"] = len(moved)
    out["components.changed_are_exactly_the_candidate_components"] = moved == expected
    # Each changed component: its old facts kept in canonical order, only C11
    # families added, and nothing else moved but the stated handling change.
    handled = {
        tuple(k.split("/")) for v in built.values() for k in v[2]["handling_changed"]
    }
    out["components.changed_only_by_added_c11_facts"] = all(
        [f for f in pc[k].facts if f in gc[k].facts or type(f) not in NEW_TYPES]
        == list(gc[k].facts)
        and all(type(f) in NEW_TYPES for f in _added(pc[k], gc[k]))
        and dataclasses.replace(pc[k], facts=gc[k].facts, handling=gc[k].handling)
        == gc[k]
        for k in moved
    )
    out["components.handling_changes"] = sorted(
        f"{k[0]}/{k[1]}" for k in moved if gc[k].handling != pc[k].handling
    )
    out["components.handling_changes_are_exactly_the_stated_moves"] = {
        k for k in moved if gc[k].handling != pc[k].handling
    } == handled and all(
        pc[k].handling is ComponentHandling.MIXED
        and gc[k].handling is ComponentHandling.PROSE_BOUND
        for k in handled
    )
    # Exactly the candidate's facts per component, compared as payloads.
    want: dict[tuple[str, str], list[str]] = collections.defaultdict(list)
    for r in rows_placed():
        want[r["key"]].append(json.dumps(r["payload"], sort_keys=True))

    def got(comp: Any, before: Any) -> list[str]:
        return sorted(
            json.dumps(fact_payload(f), sort_keys=True) for f in _added(comp, before)
        )

    out["components.added_facts_equal_candidate_per_component"] = (
        want.keys() == moved and all(got(pc[k], gc[k]) == sorted(want[k]) for k in want)
    )
    out["components.added_facts_by_family"] = dict(
        sorted(
            collections.Counter(
                FAMILIES[type(f)] for k in moved for f in _added(pc[k], gc[k])
            ).items()
        )
    )
    out["components.c11_family_facts_before"] = sum(
        type(f) in (CreatureInitiativeFact, CreatedCreatureTurnFact)
        for x in gr.components
        for f in x.all_facts()
    )
    # Control: a dropped Initiative fact is detected.
    goblin = pc[GOBLIN]
    out["components.one_dropped_initiative_fact_is_detected"] = got(
        dataclasses.replace(
            goblin,
            facts=tuple(
                f for f in goblin.facts if type(f) is not CreatureInitiativeFact
            ),
        ),
        gc[GOBLIN],
    ) != sorted(want[GOBLIN])
    gone = set(gr.provenance) - set(pr.provenance)
    came = set(pr.provenance) - set(gr.provenance)
    out["provenance.removed"] = len(gone)
    out["provenance.added"] = len(came)
    new_keys = {fact_target_key(*k, f, "") for k in moved for f in _added(pc[k], gc[k])}
    out["provenance.added_are_one_contextual_fact_claim_per_added_fact"] = all(
        cl.target_kind is ProvenanceTargetKind.FACT
        and cl.role is ProvenanceRole.CONTEXTUAL
        for cl in came
    ) and sorted(cl.target_key for cl in came) == sorted(new_keys)
    for f in ("records", "prose_bindings", "relationships", "references"):
        out[f"representation.{f}.identical_set"] = set(getattr(gr, f)) == set(
            getattr(pr, f)
        )
    return out


_PLACED: list[dict[str, Any]] = []


def rows_placed() -> list[dict[str, Any]]:
    """``rows()`` with each turn clause's component, as ``build`` placed it."""
    assert _PLACED, "build() first"
    return _PLACED


GOBLIN = ("monsters.goblins.goblin_warrior", "goblin_warrior")
ARCHMAGE = ("monsters.mages.archmage", "archmage")
FIND_STEED = "spells.find_steed"


def _edit_facts(rep: Any, key: tuple[str, str], fn: Any) -> Any:
    comps, hit = [], 0
    for comp in rep.components:
        if (comp.record_key, comp.semantic_key) == key:
            facts = tuple(fn(comp.facts))
            assert facts != comp.facts, key
            comp = dataclasses.replace(comp, facts=facts)
            hit += 1
        comps.append(comp)
    assert hit == 1, (key, hit)
    return dataclasses.replace(rep, components=tuple(comps))


def _swap(cls: type, change: Any) -> Any:
    def fn(facts: tuple[Any, ...]) -> tuple[Any, ...]:
        i = next(i for i, f in enumerate(facts) if type(f) is cls)
        return (*facts[:i], *change(facts[i]), *facts[i + 1 :])

    return fn


def _first(rep: Any, pred: Any) -> tuple[str, str]:
    return min(
        (x.record_key, x.semantic_key)
        for x in rep.components
        if any(pred(f) for f in x.facts)
    )


def _initiative_onto_non_creature(rep: Any) -> Any:
    target = next(
        x
        for x in rep.components
        if x.record_key.startswith("equipment.weapons.")
        and x.handling is ComponentHandling.MIXED
    )
    fact = CreatureInitiativeFact(modifier=1, score=11)
    return _edit_facts(
        rep, (target.record_key, target.semantic_key), lambda f: (*f, fact)
    )


def _turn_onto_profile(rep: Any) -> Any:
    fact = CreatedCreatureTurnFact(
        turn=AFTER,
        controlled_while_ridden=False,
        independent_after_incapacitated_creator=False,
    )
    return _edit_facts(rep, GOBLIN, lambda f: (*f, fact))


def _is_steed(rep: Any) -> tuple[str, str]:
    return _first(
        rep,
        lambda f: type(f) is CreatedCreatureTurnFact
        and f.turn is CreatedCreatureTurn.SHARES_CREATOR_COUNT,
    )


def _subclass_level(rep: Any) -> Any:
    key = min(
        r["key"]
        for r in rows_placed()
        if r["kind"] == "subclass" and r["payload"]["level"] == 14
    )
    return _edit_facts(
        rep,
        key,
        _swap(
            ProgressionEntryFact,
            lambda f: (dataclasses.replace(f, level=3),) if f.level == 14 else (f,),
        ),
    )


#: Malformed variants: name -> (editor, substring of the refusing finding).
MALFORMED: dict[str, tuple[Any, str]] = {
    "changed_initiative_modifier": (
        lambda rep: _edit_facts(
            rep,
            ARCHMAGE,
            _swap(
                CreatureInitiativeFact,
                lambda f: (dataclasses.replace(f, modifier=f.modifier + 1),),
            ),
        ),
        "claim for an undeclared element",
    ),
    "modifier_without_score": (
        lambda rep: _edit_facts(
            rep,
            GOBLIN,
            _swap(
                CreatureInitiativeFact, lambda f: (dataclasses.replace(f, score=None),)
            ),
        ),
        "both modifier and score",
    ),
    "initiative_on_a_non_creature_component": (
        _initiative_onto_non_creature,
        "only on a creature profile",
    ),
    "two_initiative_facts_on_one_profile": (
        lambda rep: _edit_facts(
            rep,
            GOBLIN,
            _swap(
                CreatureInitiativeFact,
                lambda f: (f, dataclasses.replace(f, modifier=9, score=19)),
            ),
        ),
        "at most one",
    ),
    "turn_placement_on_a_creature_profile": (
        _turn_onto_profile,
        "never on a creature profile",
    ),
    "steed_branch_on_an_after_creator_placement": (
        lambda rep: _edit_facts(
            rep,
            _is_steed(rep),
            _swap(
                CreatedCreatureTurnFact,
                lambda f: (dataclasses.replace(f, turn=AFTER),),
            ),
        ),
        "shared Initiative count",
    ),
    "level_14_subclass_feature_typed_at_3": (
        _subclass_level,
        "claim for an undeclared element",
    ),
}


def resolve_turn(
    fact: CreatedCreatureTurnFact, *, ridden: bool, incapacitated: bool
) -> str:
    """The placement the fact states for one situation; the contract's branch
    precedence (Incapacitated over ridden), shown on data, not executed by
    any production path."""
    if fact.independent_after_incapacitated_creator and incapacitated:
        return "after_creator_acting_independently"
    if fact.controlled_while_ridden and ridden:
        return "controlled_mount_rule"
    if fact.turn is CreatedCreatureTurn.SHARES_CREATOR_COUNT:
        return "tie_on_creator_count_by_ties_rule"
    return fact.turn.value


def branch_cases(rep: Any) -> dict[str, Any]:
    """Every typed turn fact across the four (ridden, Incapacitated) cases."""
    out = {}
    for comp in rep.components:
        for f in comp.facts:
            if type(f) is CreatedCreatureTurnFact:
                out[comp.record_key] = {
                    f"ridden={r},incapacitated={i}": resolve_turn(
                        f, ridden=r, incapacitated=i
                    )
                    for r in (False, True)
                    for i in (False, True)
                }
    return dict(sorted(out.items()))


def schema_23_refusals(rep: Any) -> dict[str, Any]:
    new = [
        f
        for x in rep.components
        for f in x.facts
        if type(f) in (CreatureInitiativeFact, CreatedCreatureTurnFact)
    ]
    whole = schema_binding_violations(rep, (SCHEMA_23_VERSION, SCHEMA_23_HASH))
    return {
        "schema_24_family_facts": len(new),
        "every_new_fact_refused_under_23": all(
            post_schema_3_violations(f, SCHEMA_23_VERSION) for f in new
        ),
        "every_new_fact_admitted_under_24": not any(
            post_schema_3_violations(f, SCHEMA_24_VERSION) for f in new
        ),
        "preview_declared_at_23_violations": len(whole),
        "preview_declared_at_23_first": whole[:2],
        "preview_declared_at_24_violations": len(
            schema_binding_violations(rep, (SCHEMA_24_VERSION, SCHEMA_24_HASH))
        ),
    }


def native(inputs: AcceptedInputs, other: AcceptedInputs) -> dict[str, Any]:
    out: dict[str, Any] = {}
    with c.private_store() as db:
        engine = create_engine(f"sqlite:///{db}")
        try:
            Base.metadata.create_all(engine)
            with create_session_factory(engine)() as s:
                b = inputs.oracle.binding
                corpus = load_bound_corpus(s, b.package_uuid, b.release_version)
                candidate = candidate_from_accepted_inputs(inputs)
                t0 = time.monotonic()
                out["validate_candidate_findings"] = list(
                    validate_candidate(candidate, corpus)
                )
                out["validate_candidate_seconds"] = round(time.monotonic() - t0)
                malformed, first = {}, {}
                for name, (editor, needle) in MALFORMED.items():
                    bad = dataclasses.replace(
                        candidate, representation=editor(candidate.representation)
                    )
                    found = list(validate_candidate(bad, corpus))
                    malformed[name] = [x for x in found if needle in x][:3]
                    first[name] = {"findings": len(found), "first": found[:3]}
                    print(
                        "control", name, len(found), bool(malformed[name]), flush=True
                    )
                out["malformed_variants_refused"] = malformed
                out["malformed_variants_all_findings"] = first
                out["schema_23_declaration"] = schema_23_refusals(
                    candidate.representation
                )
                out["turn_branch_cases"] = branch_cases(candidate.representation)
                ids = {}
                for tag, x in (("preview", inputs), ("successor_lifted", other)):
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
                    s, ids["preview"].projection_uuid, inputs.oracle
                )
                cross = run_publication_gate(
                    s, ids["successor_lifted"].projection_uuid, inputs.oracle
                )
                back = run_publication_gate(
                    s, ids["preview"].projection_uuid, other.oracle
                )
                out.update(
                    projection=str(ids["preview"].projection_uuid),
                    payload_hash=ids["preview"].payload_hash,
                    successor_lifted_projection=str(
                        ids["successor_lifted"].projection_uuid
                    ),
                    successor_lifted_payload_hash=ids["successor_lifted"].payload_hash,
                    own_gate_passed=own.passed and not own.failures,
                    own_gate_failures=[f.detail for f in own.failures][:5],
                    successor_refused_against_preview=not cross.passed,
                    preview_refused_against_successor=not back.passed,
                )
        finally:
            engine.dispose()
    return out


def sequencing(preview: AcceptedInputs) -> dict[str, Any]:
    """Why schema 24 cannot land before a recorded C11 successor, and whether
    any operation's governing components move (C10 against the preview)."""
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
    out: dict[str, Any] = {
        "production_selection_is_still_c10_at_schema_23": selected.oracle.schema_version
        == SCHEMA_23_VERSION
        and selected.oracle.schema_hash == SCHEMA_23_HASH
        and oracle_identity(selected.oracle)
        == oracle_identity(load_accepted_inputs(SUCCESSOR).oracle),
        "preview_not_in_committed_oracles": not PREVIEW.resolve().is_relative_to(
            COMMITTED_ORACLE_DIR.resolve()
        ),
    }
    candidate = candidate_from_accepted_inputs(selected)
    out["c10_declares_schema_23_under_a_schema_24_build"] = (
        candidate.schema_version == SCHEMA_23_VERSION
    )
    for tag, cand in (
        ("c10_as_committed", candidate),
        ("preview", candidate_from_accepted_inputs(preview)),
    ):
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
    # Governing components, the recording's recert method, C10 vs preview.
    old, new = index_for(selected), index_for(preview)
    old_s1, new_s1 = index_for(selected, (s1_entry(),)), index_for(
        preview, (s1_entry(),)
    )

    def entries(index: Any, operation: Any) -> list[list[str]]:
        rows = []
        for rk, ck in _governing(index, operation):
            comp = index.component(rk, ck)
            assert comp is not None, (rk, ck)
            rows.append([rk, ck, component_schema_id(comp)])
        return sorted(rows)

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
            "changed": sorted(
                {tuple(r[:2]) for r in a} ^ {tuple(r[:2]) for r in b}
                | {tuple(r[:2]) for r in b if r not in a}
            ),
        }
    out["governing_components"] = dict(sorted(gov.items()))
    out["governing_sets_moved"] = sorted(
        k for k, v in gov.items() if not v["governing_set_unchanged"]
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


C10_OPERATIONS = (
    "begin_turn",
    "close_door",
    "creature_attack",
    "creature_move",
    "creature_save_effect",
    "creature_species",
    "death_saving_throw",
    "decline_reaction",
    "difficulty_check",
    "end_encounter",
    "end_turn",
    "fixed_dc_check",
    "initiative",
    "knockout_recovery",
    "leave_encounter",
    "ready",
    "stabilize",
    "stable_recovery",
    "start_encounter",
    "tool_check",
    "weapon_attack",
)

#: The reviewed preview's bytes, pinned after the first construction: a
#: construction must then reproduce them, and --verify-existing and
#: --finish-report read only them. Empty means bootstrap (write, then pin).
CONSTRUCTED: dict[str, str] = {
    "animals-C11-PROPOSAL.json": "26416b00fabeab51db1d6efbff20cb316beff81846c53a48e756dfc4b3b8b20c",  # noqa: E501  # pragma: allowlist secret
    "classes-C11-PROPOSAL.json": "771948ad990807671777c9690d9dcb93b494018e5812cf44b6114507028b6637",  # noqa: E501  # pragma: allowlist secret
    "magic-items-C11-PROPOSAL.json": "bcb89f27efaf5b1e3e1f80dba544b01c07389e8d4bad603bf78d07ca49a89dd1",  # noqa: E501  # pragma: allowlist secret
    "monsters-C11-PROPOSAL.json": "0074a60a67a841bb971f757d80794fe1b331121da7332372fdd6519c81e2dffe",  # noqa: E501  # pragma: allowlist secret
    "spell-descriptions-C11-PROPOSAL.json": "397040778ee010d43892f7a4524a0f82149d7202788251290b6bffd34971b7cb",  # noqa: E501  # pragma: allowlist secret
    "srd-5-2-1-corpus-8781d4e0-a3b-c11-PREVIEW.json": "78ff3c6ef9fae804d67d2cfe96e5dfd03e8d7d56654b18103ee865a83c894676",  # noqa: E501  # pragma: allowlist secret
}

VERIFICATION_REPORT = "reports/c11-verification.json"
CONSTRUCTION_REPORT = "reports/c11-preview.json"


def executable_operations() -> set[str]:
    from afterworlds.pipeline.rpg.capability import MANIFEST, CapabilityStatus

    return {
        operation.value
        for operation, capability in MANIFEST.items()
        if capability.status is CapabilityStatus.EXECUTABLE
    }


def counts(rep: Any) -> dict[str, Any]:
    init = [
        f for x in rep.components for f in x.facts if type(f) is CreatureInitiativeFact
    ]
    turns = [
        f for x in rep.components for f in x.facts if type(f) is CreatedCreatureTurnFact
    ]
    return {
        "creature_initiative": len(init),
        "creature_initiative_prints_none": sum(f.modifier is None for f in init),
        "created_creature_turn": len(turns),
        "created_creature_turn_by_turn": dict(
            sorted(collections.Counter(f.turn.value for f in turns).items())
        ),
        "created_creature_turn_branched": sum(f.controlled_while_ridden for f in turns),
    }


def assert_preserved(pres: dict[str, Any]) -> None:
    assert all(v is True for v in pres.values() if isinstance(v, bool)), {
        k: v for k, v in pres.items() if v is not True and isinstance(v, bool)
    }
    assert pres["components.changed"] == INITIATIVE + SUBCLASS + TURNS
    assert pres["components.added_facts_by_family"] == {
        "created_creature_turn": TURNS,
        "creature_initiative": INITIATIVE,
        "progression_entry": SUBCLASS,
    }
    assert pres["components.c11_family_facts_before"] == 0
    assert pres["provenance.added"] == INITIATIVE + SUBCLASS + TURNS
    assert pres["provenance.removed"] == 0
    assert len(pres["components.handling_changes"]) >= SUBCLASS - 1


def assert_native(nat: dict[str, Any], seq: dict[str, Any]) -> None:
    assert not nat["validate_candidate_findings"], nat["validate_candidate_findings"][
        :5
    ]
    assert set(nat["malformed_variants_refused"]) == set(MALFORMED)
    assert all(nat["malformed_variants_refused"].values()), nat[
        "malformed_variants_all_findings"
    ]
    s23 = nat["schema_23_declaration"]
    assert s23["schema_24_family_facts"] == INITIATIVE + TURNS
    assert s23["every_new_fact_refused_under_23"]
    assert s23["every_new_fact_admitted_under_24"]
    assert s23["preview_declared_at_23_violations"] > 0
    assert s23["preview_declared_at_24_violations"] == 0
    steed = nat["turn_branch_cases"][FIND_STEED]
    assert steed == {
        "ridden=False,incapacitated=False": "tie_on_creator_count_by_ties_rule",
        "ridden=False,incapacitated=True": "after_creator_acting_independently",
        "ridden=True,incapacitated=False": "controlled_mount_rule",
        "ridden=True,incapacitated=True": "after_creator_acting_independently",
    }, steed
    assert len(nat["turn_branch_cases"]) == TURNS
    assert nat["own_gate_passed"] and nat["successor_refused_against_preview"]
    assert nat["preview_refused_against_successor"]
    assert nat["preview_reconstruction_clean"]
    assert nat["successor_lifted_reconstruction_clean"]
    assert seq["production_selection_is_still_c10_at_schema_23"]
    assert seq["preview_not_in_committed_oracles"]
    assert seq["c10_declares_schema_23_under_a_schema_24_build"]
    on_c10 = seq["c10_as_committed"]
    assert on_c10["equals_certified_release"]
    assert set(on_c10["certify"]) == executable_operations(), sorted(on_c10["certify"])
    assert all(on_c10["certify"][op] == "certified" for op in C10_OPERATIONS), on_c10
    assert {k: v for k, v in on_c10["certify"].items() if v != "certified"} == {
        "contest": "missing_authority"
    }, on_c10["certify"]
    on_preview = seq["preview"]
    assert not on_preview["equals_certified_release"]
    assert set(on_preview["certify"].values()) == {"incompatible_certification"}


def finish_report(args: Any) -> None:
    """Carry this same builder's --verify-existing native and sequencing
    results, recompute the preservation proof and complete the packet report."""
    t0 = time.monotonic()
    me = sha(Path(__file__).read_bytes())
    old_bytes = (HERE / VERIFICATION_REPORT).read_bytes()
    old = json.loads(old_bytes)
    assert old["builder_sha256"] == me, "verification report is another builder's"
    first_bytes = (HERE / CONSTRUCTION_REPORT).read_bytes()
    first = json.loads(first_bytes)
    assert first["builder_sha256"] == me, "construction report is another builder's"
    assert first["deterministic_twice"] and first["verified_existing"] is None
    for key in ("preview_sha256", "oracle_identity", "schema", "lifts", "batches"):
        assert first[key] == old[key], key
    assert first["sequencing"] == old["sequencing"]
    for path, digest in PINS.items():
        assert sha(path.read_bytes()) == digest, path
    paths = private_inputs(args.inputs)
    base = load_accepted_inputs(SUCCESSOR)
    built = build(base, paths)
    rendered = {b: render(v[1]).encode("utf-8") for b, v in built.items()}
    on_disk = {n: (PREVIEW.parent / n).read_bytes() for n in CONSTRUCTED}
    assert CONSTRUCTED and {n: sha(b) for n, b in on_disk.items()} == CONSTRUCTED
    assert all(on_disk[f"{b}-C11-PROPOSAL.json"] == t for b, t in rendered.items())
    data = on_disk[PREVIEW.name]
    back = load_accepted_inputs(PREVIEW)
    assert serialize_accepted_inputs(back) == data
    pres = preserved(base, data, built, back)
    rep = candidate_from_accepted_inputs(back).representation
    report = {
        "label": "SIMULATION - review-only native preview; not an Owner acceptance",
        "builder_sha256": me,
        "mode": "finish-report: preservation recomputed; native and sequencing carried",
        "constructed_sha256": CONSTRUCTED,
        "carried_from": {
            "report": VERIFICATION_REPORT,
            "report_sha256": sha(old_bytes),
            "construction_report": CONSTRUCTION_REPORT,
            "construction_report_sha256": sha(first_bytes),
            "all_three_reports_from_this_builder": True,
        },
        "executable_operations": sorted(executable_operations()),
        "carried_native": old["native"],
        "carried_sequencing": old["sequencing"],
        "carried_successor_lift": old["successor_lift"],
        "carried_run": old["run"],
        "carried_preservation_equals_recomputed": old["preservation"] == pres,
        "preservation": pres,
        "sweep": sweep(),
        "counts": counts(rep),
        "preview_sha256": sha(data),
        "preview_bytes": len(data),
        "oracle_identity": old["oracle_identity"],
        "schema": old["schema"],
        "lifts": old["lifts"],
        "batches": old["batches"],
        "pins": old["pins"],
        "private_inputs": old["private_inputs"],
        "seconds": round(time.monotonic() - t0),
    }
    (HERE / "reports/c11-packet.json").write_text(
        json.dumps(report, indent=1, sort_keys=True) + "\n", "utf-8", newline="\n"
    )
    assert_preserved(pres)
    assert report["carried_preservation_equals_recomputed"]
    assert report["sweep"]["sweep_equals_turn_clauses"]
    assert_native(old["native"], old["sequencing"])
    lift = old["successor_lift"]
    assert lift["representation_unchanged"] and lift["lift_ids"] == [LIFT_ID]
    print("PACKET PROOFS PASSED", report["seconds"], "s")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--twice", action="store_true")
    parser.add_argument("--dry", action="store_true")
    parser.add_argument("--verify-existing", action="store_true")
    parser.add_argument("--finish-report", action="store_true")
    args = parser.parse_args()
    if args.finish_report:
        finish_report(args)
        return
    started = datetime.datetime.now(datetime.UTC)
    t0 = time.monotonic()
    for path, digest in PINS.items():
        assert sha(path.read_bytes()) == digest, path
    swept = sweep()
    assert swept["sweep_equals_turn_clauses"], swept
    assert swept["candidate_typed_equals_turn_clauses"], swept
    assert not swept["candidate_disagreements"], swept
    paths = private_inputs(args.inputs)
    base = load_accepted_inputs(SUCCESSOR)
    built = build(base, paths)
    if args.dry:
        print(
            json.dumps(
                {
                    "sweep": swept,
                    **{
                        b: {k: v for k, v in x[2].items() if k != "claimed_span"}
                        for b, x in built.items()
                    },
                },
                indent=1,
            )
        )
        return
    rendered = {b: render(v[1]).encode("utf-8") for b, v in built.items()}
    reused: dict[str, Any] | None = None
    if args.verify_existing:
        on_disk = {n: (PREVIEW.parent / n).read_bytes() for n in CONSTRUCTED}
        assert CONSTRUCTED and {n: sha(b) for n, b in on_disk.items()} == CONSTRUCTED
        assert all(
            on_disk[f"{b}-C11-PROPOSAL.json"] == text for b, text in rendered.items()
        ), "re-derived proposals differ from the constructed ones"
        data = on_disk[PREVIEW.name]
        reused = {
            "constructed_sha256": CONSTRUCTED,
            "proposals_rederived_identical": True,
            "acceptance_chain_rerun": False,
        }
        print("verified existing construction", round(time.monotonic() - t0), "s")
    else:
        preview = chain(base, built)
        data = serialize_accepted_inputs(preview)
        print("built", round(time.monotonic() - t0), "s", flush=True)
        made = {
            PREVIEW.name: sha(data),
            **{f"{b}-C11-PROPOSAL.json": sha(t) for b, t in rendered.items()},
        }
        assert not CONSTRUCTED or made == CONSTRUCTED, ("constructed bytes moved", made)
    if args.twice and not args.verify_existing:
        again = build(base, paths)
        assert serialize_accepted_inputs(chain(base, again)) == data, "determinism"
        assert {b: render(v[1]).encode("utf-8") for b, v in again.items()} == rendered
        print("twice identical", round(time.monotonic() - t0), "s", flush=True)
    if not args.verify_existing:
        PREVIEW.parent.mkdir(parents=True, exist_ok=True)
        PREVIEW.write_bytes(data)
        for batch, text in rendered.items():
            (PREVIEW.parent / f"{batch}-C11-PROPOSAL.json").write_bytes(text)
        print(json.dumps(made, indent=1), flush=True)
    back = load_accepted_inputs(PREVIEW)
    assert serialize_accepted_inputs(back) == data
    for batch in rendered:
        reread = load_proposal(PREVIEW.parent / f"{batch}-C11-PROPOSAL.json")
        assert proposal_identity(reread) == proposal_identity(built[batch][1]), batch
    pres = preserved(base, data, built, back)
    proof = verify_lift(
        lift_for(
            (SCHEMA_23_VERSION, SCHEMA_23_HASH), (SCHEMA_24_VERSION, SCHEMA_24_HASH)
        ),
        base.oracle.representation,
    )
    lifted, lift_records = lift_accepted_inputs(
        base, (SCHEMA_24_VERSION, SCHEMA_24_HASH)
    )
    lifted_unchanged = all(
        getattr(lifted.oracle.representation, f)
        == getattr(base.oracle.representation, f)
        for f in COLLECTIONS
    )
    print("preserved", round(time.monotonic() - t0), "s", flush=True)
    nat = native(back, lifted)
    seq = sequencing(back)
    print("native", round(time.monotonic() - t0), "s", flush=True)
    report = {
        "label": "SIMULATION - review-only native preview; not an Owner acceptance",
        "afterworlds_file": str(AFTERWORLDS_FILE),
        "builder_sha256": sha(Path(__file__).read_bytes()),
        "pins": {p.relative_to(REPO).as_posix(): d for p, d in PINS.items()},
        "private_inputs": {
            "proposals": {b: ACCEPTED[b] for b in built},
            "store_sha256": c.STORE_SHA256,
            "leaves_sha256": STORE_LEAVES_SHA256,
            "scripts": SCRIPT_PINS,
        },
        "touched_batches": sorted(built),
        "batches": {
            b: {
                **{k: v for k, v in x[2].items() if k != "claimed_span"},
                "proposal_identity": proposal_identity(x[1]),
                "rendered_proposal_sha256": sha(rendered[b]),
            }
            for b, x in built.items()
        },
        "claimed_spans": {
            k: v for x in built.values() for k, v in x[2]["claimed_span"].items()
        },
        "sweep": swept,
        "counts": counts(back.oracle.representation),
        "preview_sha256": sha(data),
        "preview_bytes": len(data),
        "oracle_identity": oracle_identity(back.oracle),
        "schema": [back.oracle.schema_version, back.oracle.schema_hash],
        "lifts": [lf.lift_id for lf in back.lifts],
        "successor_lift": {
            "lift_ids": [r.lift_id for r in lift_records],
            "representation_unchanged": lifted_unchanged,
            "verify_lift": {
                "lift_id": proof.lift_id,
                "from": [proof.from_version, proof.from_hash],
                "to": [proof.to_version, proof.to_hash],
                "verified_collections": list(proof.verified_collections),
            },
        },
        "preservation": pres,
        "native": nat,
        "sequencing": seq,
        "deterministic_twice": args.twice or bool(reused),
        "verified_existing": reused,
        "pins_after": all(sha(p.read_bytes()) == d for p, d in PINS.items()),
        "run": {
            "pid": os.getpid(),
            "started_utc": started.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "seconds": round(time.monotonic() - t0),
            "argv": [a for a in sys.argv[1:] if not a.startswith(("/", "C:", "D:"))],
        },
    }
    (HERE / "reports").mkdir(exist_ok=True)
    (HERE / (VERIFICATION_REPORT if reused else CONSTRUCTION_REPORT)).write_text(
        json.dumps(report, indent=1, sort_keys=True) + "\n", "utf-8", newline="\n"
    )
    print(
        json.dumps(
            {
                k: report[k]
                for k in (
                    "counts",
                    "oracle_identity",
                    "schema",
                    "lifts",
                    "preview_sha256",
                )
            },
            indent=1,
        )
    )
    assert_preserved(pres)
    assert lifted_unchanged and [r.lift_id for r in lift_records] == [LIFT_ID]
    assert proof.lift_id == LIFT_ID
    assert_native(nat, seq)
    assert report["pins_after"]
    print("ALL PROOFS PASSED", round(time.monotonic() - t0), "s")


if __name__ == "__main__":
    main()
