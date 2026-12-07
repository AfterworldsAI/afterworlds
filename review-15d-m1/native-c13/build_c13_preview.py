"""CRD Issue 15d -- native SIMULATED preview of raw candidate C13.

REVIEW MATERIAL ONLY: not an Owner acceptance, recording, publication or
activation. Run from a checkout of the pinned revision with ``src`` first on
``PYTHONPATH``:

    PYTHONIOENCODING=utf-8 PYTHONPATH=src python \
        review-15d-m1/native-c13/build_c13_preview.py --inputs PRIVATE_DIR

Construction (the accepted C11 method, ``../native-c11/build_c11_preview.py``,
for three batches and one schema lift, with the C12 packet's write-once
outputs):

* prior: the recorded C12 successor ``srd-5-2-1-corpus-8781d4e0-a3b-c12.json``
  at schema 24, read only;
* the touched batches are ``character-creation-foundations``,
  ``character-origins-feats`` and ``classes``. Each one's accepted proposal is
  pinned by rendered digest and identity-matched to the successor's schema
  anchor. Foundations is the committed old-release proposal, rebound to this
  release exactly as the release-order recording did (``scripts/common.py``);
  the other two are private copies (``--inputs``);
* each of the 43 ``c13.json`` facts is added to its component exactly as the
  candidate states it. The five components that gain their first typed fact
  move from prose_bound to mixed;
* as every accepted successor since C10 has: one contextual provenance claim
  per fact on the one bound span holding the quoted line, and one ExpectedRule
  for each (component, family, span) in that span's review unit;
* each batch is excised claim-based (``scripts/excise.py``, unchanged) and its
  new proposal accepted natively with SIMULATED evidence, in the successor's
  anchor order. The proposals declare schema 25, so native acceptance verifies
  and records the lift ``5d-lift-schema-24-to-25``.

Every output is deterministic and write-once: when an output file already
exists, the run asserts it would write the same bytes. A second run is
therefore an independent reconstruction check. The isolated release store is
only ever copied privately. The preview oracle and the proposals go to the
git-ignored ``preview/``; the asserted proofs go to ``reports/``.
"""

from __future__ import annotations

import argparse
import collections
import dataclasses
import hashlib
import json
import re
import sys
import time
from pathlib import Path
from typing import Any
from uuid import UUID

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
#: The C5/C8/C9/C10/C11/C12 native scripts, used in place and unchanged (pinned).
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
    ClassHitPointsFact,
    ClassHitPointsWhen,
    DieSize,
    HitPointDieFact,
    HitPointIncreasePer,
    HitPointMaximumIncreaseFact,
    LevelHitPointGainFact,
    MulticlassHitPointsFact,
    ProgressionEntryFact,
    ProvenanceClaim,
    ProvenanceRole,
    ProvenanceTargetKind,
    RecordKind,
    fact_from_payload,
    fact_invariant_violations,
    fact_payload,
    fact_target_key,
    post_schema_3_violations,
    representation_schema_hash,
)
from afterworlds.ingestion.mechanical.schema_lift import (  # noqa: E402
    SCHEMA_24_HASH,
    SCHEMA_24_VERSION,
    SCHEMA_25_HASH,
    SCHEMA_25_VERSION,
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

SCHEMA = (
    "5d-representation-schema-25",
    "caf9008415394e8aeb559e24a4f54a0da8308f2c44002a3542bccda94c57c99e",  # pragma: allowlist secret  # noqa: E501
)
#: The accepted schema 24 is the frozen, registered lift source.
BASE_SCHEMA = (
    "5d-representation-schema-24",
    "59b5eee2cf35058905ed7f8664eb7430795daeba08e36f199b2fe4bab132f4f5",  # pragma: allowlist secret  # noqa: E501
)
assert (REPRESENTATION_SCHEMA_VERSION, representation_schema_hash()) == SCHEMA
assert (SCHEMA_25_VERSION, SCHEMA_25_HASH) == SCHEMA
assert (SCHEMA_24_VERSION, SCHEMA_24_HASH) == BASE_SCHEMA
LIFT_ID = "5d-lift-schema-24-to-25"

CAND = HERE.parent / "candidate-c13"
C13 = CAND / "c13.json"
CANDIDATE = json.loads(C13.read_bytes())
SUCCESSOR = COMMITTED_ORACLE_DIR / CANDIDATE["baseline"]["oracle"]
SRC = REPO / "docs/sources/community/dnd-5e-srd-markdown"
assert CANDIDATE["baseline"]["schema"] == BASE_SCHEMA[0]
assert CANDIDATE["schema_delta"]["to"] == SCHEMA[0]
#: The committed old-release Foundations proposal the release-order recording
#: rebound (binding and chunk ids only) to accept this release's batch.
FOUNDATIONS = REPO / (
    ".claude/review-notes/"
    "issue-5d-character-creation-foundations-remaining-references-PROPOSAL.json"
)
SCRIPT_PINS = {
    "common.py": "20761dc0f9e13007cbb7270dae6fad7ba6d122899aa2e30ea03e0153369d9b07",  # noqa: E501  # pragma: allowlist secret
    "excise.py": "80a177b3787ba563156bf7994759729c91af8fe699a429ce9ec2fbe29f0162a3",  # noqa: E501  # pragma: allowlist secret
}
#: Pinned: the accepted C12 successor, the raw C13 candidate, the native
#: scripts, the committed Foundations proposal, and (from the candidate's own
#: pins) the SRD source files.
PINS: dict[Path, str] = {
    SUCCESSOR: "9feca7350006653deb6c022c5badacbf528e836c7709c7a432a553bd2fda44c8",  # noqa: E501  # pragma: allowlist secret
    C13: "d0b0bb4c92f4a20b3b2af350c2b729b75dd95cdefec666cdde5fda2479710221",  # noqa: E501  # pragma: allowlist secret
    FOUNDATIONS: "10d06eacf97d498a56f80f93d6c1627fcd8d4b350a353743c6c64410c381b189",  # noqa: E501  # pragma: allowlist secret
    **{SCRIPTS / n: d for n, d in SCRIPT_PINS.items()},
}
for _rel, _digest in CANDIDATE["pins"].items():
    assert PINS.setdefault(REPO / _rel, _digest) == _digest, _rel

#: The accepted proposal each touched batch was last recorded from: file name
#: (in ``--inputs/proposals``, or None for the committed Foundations file),
#: rendered SHA-256, proposal identity. In the successor's anchor order.
ACCEPTED: dict[str, tuple[str | None, str, str]] = {
    "character-creation-foundations": (
        None,
        PINS[FOUNDATIONS],
        "0d7648019d7d51d72fc50ea7a98709bd81561e8d68a4297dfeadf44358e5c2c9",  # pragma: allowlist secret  # noqa: E501
    ),
    "character-origins-feats": (
        "character-origins-feats-C8-PROPOSAL.json",
        "9705cf1d223db4395311f23215bd12e451a1115a65b1ee6b3aa8bcd88674f1fe",  # pragma: allowlist secret  # noqa: E501
        "301572d46bc655125bc45ad8d08b53d044c0d28014c2ea0340bedd08d2a20f5f",  # pragma: allowlist secret  # noqa: E501
    ),
    "classes": (
        "classes-C11-PROPOSAL.json",
        "771948ad990807671777c9690d9dcb93b494018e5812cf44b6114507028b6637",  # pragma: allowlist secret  # noqa: E501
        "ad670f974e94dd70432c995972113606a43e6a988587231791a7a8efe6d4cf16",  # pragma: allowlist secret  # noqa: E501
    ),
}
STORE_LEAVES_SHA256 = "700b502bfd8091350677eb2ff8fe9263839829dc73638e0180ec2207c0f542f7"  # pragma: allowlist secret  # noqa: E501
#: Files whose content decides which successor is selected and shipped.
SELECTOR_FILES = (
    "src/afterworlds/ingestion/mechanical/oracle.py",
    "src/afterworlds/pipeline/rpg/capability.py",
    "MANIFEST.in",
    "pyproject.toml",
)

PREVIEW = HERE / "preview/srd-5-2-1-corpus-8781d4e0-a3b-c13-PREVIEW.json"
REPORT = HERE / "reports/c13-preview.json"
ORIGIN = (
    "CRD Issue 15d C13 native preview (review only): the accepted {batch} "
    "proposal {identity} with its raw C13 Hit Point maximum facts, at schema 25"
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
SIMULATED_AT = "2026-12-07T00:00:00Z"
SIMULATED_RULE = (
    "SIMULATION ONLY - CRD Issue 15d C13 native preview; not an Owner "
    "acceptance or authorization"
)
#: The five schema-25 families, and how many facts of each the candidate types.
NEW_TYPES = {
    HitPointDieFact: 12,
    ClassHitPointsFact: 24,
    LevelHitPointGainFact: 1,
    HitPointMaximumIncreaseFact: 5,
    MulticlassHitPointsFact: 1,
}
FAMILIES = {cls.FAMILY.value: n for cls, n in NEW_TYPES.items()}
assert sorted(FAMILIES) == sorted(CANDIDATE["schema_delta"]["new_families"])
FACTS, COMPONENTS, MOVES = 43, 18, 5

# Source sweeps, independent of ``../candidate-c13/validate_c13.py``.
MAXIMUM = re.compile(r"(?i)hit point maximum|HP maximum")
DIE_ROW = re.compile(r"<td>D(\d+) per (\w+) level</td>")
AMOUNT_ROW = re.compile(r"<td>(\d+) \+ Con\. modifier</td>")
GAIN_RULE = re.compile(r"Roll that die, add your Constitution modifier")
MULTICLASS_RULE = re.compile(r"level 1 Hit Points for a class only when")

BARBARIAN = ("classes.barbarian", "core_traits")
FIGHTER = ("classes.fighter", "core_traits")
LEVEL_1_TABLE = ("character_creation.create_your_character", "hit_points")
GAIN = ("character_creation.level_advancement", "hit_points_and_hit_point_dice")
MULTICLASS = ("character_creation.multiclassing", "hit_points")
DWARF = ("character_origins.dwarf", "dwarven_toughness")
DRACONIC = (
    "classes.sorcerer.draconic_sorcery.draconic_resilience",
    "draconic_resilience",
)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def norm(text: str) -> str:
    return " ".join(text.replace("&emsp;", " ").split())


def emit(path: Path, data: bytes) -> str:
    """Write once; an existing output must already hold exactly *data*."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        assert path.read_bytes() == data, f"{path.name} differs from this run"
        return "identical to existing"
    path.write_bytes(data)
    return "written"


def private_inputs(root: Path) -> dict[str, MechanicalProposal]:
    """The accepted proposals of the touched batches, each pinned; the store
    is pointed at by ``common`` and only ever copied."""
    store, leaves = root / "rel/afterworlds.db", root / "rel/leaves.json"
    assert sha(store.read_bytes()) == c.STORE_SHA256, store
    assert sha(leaves.read_bytes()) == STORE_LEAVES_SHA256, leaves
    c.G1_WORK, c.STORE, c.LEAVES = store.parent, store, leaves
    out = {}
    for batch, (name, rendered, identity) in ACCEPTED.items():
        if name is None:
            assert sha(FOUNDATIONS.read_bytes()) == rendered
            seen: dict[str, int] = {}
            p = c.rebind(load_proposal(FOUNDATIONS), *c.bindings(), c.chunk_map(), seen)
            assert seen["binding"] == 1 and seen["chunk_id"] > 0, seen
        else:
            path = root / "proposals" / name
            assert sha(path.read_bytes()) == rendered, path
            p = load_proposal(path)
        assert proposal_identity(p) == identity, batch
        out[batch] = p
    return out


def rows() -> list[dict[str, Any]]:
    """The candidate's facts, each decoded, re-encoded and source-checked, with
    its number and class re-read from the quoted line here."""
    out = []
    for f in CANDIDATE["facts"]:
        source, payload = f["source"], f["fact"]
        assert c.lines(source["file"])[source["line"] - 1] == source["quote"], source
        assert source["clause"] in source["quote"]
        fact = fact_from_payload(payload)
        assert type(fact) in NEW_TYPES, payload
        assert fact_payload(fact) == payload and not fact_invariant_violations(fact)
        key, clause, needle = (
            (f["record_key"], f["component_key"]),
            source["clause"],
            "",
        )
        if type(fact) is HitPointDieFact:
            faces, name = DIE_ROW.fullmatch(source["quote"].strip()).groups()  # type: ignore[union-attr]
            assert fact.die is DieSize(f"d{faces}")
            assert key == (f"classes.{name.lower()}", "core_traits")
        elif type(fact) is ClassHitPointsFact:
            row = source["row"]
            assert c.lines(source["file"])[row["line"] - 1] == row["quote"]
            assert row["line"] == source["line"] - 1
            names = re.split(r", or |, | or ", re.sub(r"</?td>", "", row["quote"]))
            assert fact.class_key in {f"classes.{n.strip().lower()}" for n in names}
            (base,) = AMOUNT_ROW.fullmatch(source["quote"].strip()).groups()  # type: ignore[union-attr]
            assert fact.base == int(base)
            # The class's row: its name cell, then its amount cell.
            needle = f"{row['quote']} {source['quote']}"
        elif type(fact) is LevelHitPointGainFact:
            assert fact.minimum_total == int(
                re.search(r"\(minimum of (\d+)\)", clause).group(1)  # type: ignore[union-attr]
            )
            assert fact.or_fixed_value and "Instead of rolling" in clause
        elif type(fact) is HitPointMaximumIncreaseFact:
            assert fact.amount == int(
                re.search(r"increases by (\d+)", clause).group(1)  # type: ignore[union-attr]
            )
            if fact.class_key is not None:
                printed = fact.class_key.split(".")[1].capitalize()
                assert f"another {printed} level" in clause
        else:
            assert type(fact) is MulticlassHitPointsFact
            assert fact.level_1_hit_points_at_character_level == int(
                re.search(r"total character level is (\d+)", clause).group(1)  # type: ignore[union-attr]
            )
        out.append(
            {
                "key": key,
                "fact": fact,
                "payload": payload,
                "source": source,
                # A bound span may end at the rule, before the line's example.
                "needle": norm(needle or clause),
            }
        )
    assert len(out) == FACTS and len({r["key"] for r in out}) == COMPONENTS
    assert (
        collections.Counter(r["payload"]["family"] for r in out) == FAMILIES
    ), "the candidate's facts by family"
    return out


def sweep() -> dict[str, Any]:
    """Every clause in the SRD sources that states a rule of these five
    families, against the candidate's typed lines and its left-prose list."""
    found: dict[str, set[tuple[str, int]]] = collections.defaultdict(set)
    for path in sorted(SRC.glob("*.md")):
        for number, line in enumerate(path.read_text("utf-8").splitlines(), start=1):
            for name, pattern in (
                ("maximum", MAXIMUM),
                ("hit_point_die", DIE_ROW),
                ("class_hit_points", AMOUNT_ROW),
                ("level_hit_point_gain", GAIN_RULE),
                ("multiclass_hit_points", MULTICLASS_RULE),
            ):
                if pattern.search(line):
                    found[name].add((path.name, number))
    typed: dict[str, set[tuple[str, int]]] = collections.defaultdict(set)
    for r in rows():
        typed[r["payload"]["family"]].add((r["source"]["file"], r["source"]["line"]))
    left = {
        (g["file"], line) for g in CANDIDATE["left_prose_bound"] for line in g["lines"]
    }
    every = set().union(*typed.values())
    out: dict[str, Any] = {
        "maximum_clauses": len(found["maximum"]),
        "maximum_clauses_typed": sorted(
            f"{n}:{i}" for n, i in found["maximum"] & every
        ),
        "maximum_clauses_left_prose": len(found["maximum"] & left),
        "every_maximum_clause_is_typed_or_listed_as_left_prose": (
            found["maximum"] == (found["maximum"] & every) | left and not every & left
        ),
    }
    for name in ("hit_point_die", "class_hit_points", "level_hit_point_gain"):
        out[f"{name}_lines"] = sorted(f"{n}:{i}" for n, i in found[name])
        out[f"{name}_lines_equal_the_candidates"] = found[name] == typed[name]
    out["multiclass_hit_points_lines"] = sorted(
        f"{n}:{i}" for n, i in found["multiclass_hit_points"]
    )
    out["multiclass_hit_points_lines_equal_the_candidates"] = (
        found["multiclass_hit_points"] == typed["multiclass_hit_points"]
    )
    # The four increases are the typed "Hit Point maximum" clauses, less the
    # gain rule that also names the maximum.
    out["increase_lines_are_the_typed_maximum_clauses"] = (
        typed["hit_point_maximum_increase"]
        == (found["maximum"] & every) - typed["level_hit_point_gain"]
    )
    return out


def assert_swept(swept: dict[str, Any]) -> None:
    assert all(v is True for v in swept.values() if isinstance(v, bool)), swept
    assert swept["maximum_clauses"] == 37 and swept["maximum_clauses_left_prose"] == 33
    assert len(swept["maximum_clauses_typed"]) == 4
    assert len(swept["hit_point_die_lines"]) == 12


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
    chosen: dict[str, dict[str, str]] = collections.defaultdict(dict)
    for f in facts:
        key = f["key"]
        holding = sorted(
            s
            for s in bound[key]
            if s in spans
            and f["needle"]
            in norm(leaves[spans[s].leaf_id][spans[s].char_start : spans[s].char_end])
        )
        assert len(holding) == 1, (key, f["needle"], len(bound[key]), holding)
        (sid,) = holding
        assert f["fact"] not in added[key], (key, f["payload"])
        added[key].append(f["fact"])
        claims.append(
            ProvenanceClaim(
                ProvenanceTargetKind.FACT,
                fact_target_key(*key, f["fact"]),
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
        f["span"] = sid
        assert chosen["/".join(key)].setdefault(f["payload"]["family"], sid) == sid
    moves = {
        (m["record_key"], m["component_key"]): (
            ComponentHandling(m["from"]),
            ComponentHandling(m["to"]),
        )
        for m in CANDIDATE["handling_moves"]
    }
    components = []
    for comp in rep.components:
        key = (comp.record_key, comp.semantic_key)
        if key in added:
            assert not {type(x) for x in comp.all_facts()} & NEW_TYPES.keys(), key
            was, now = moves.get(key, (comp.handling, comp.handling))
            assert comp.handling is was and now is ComponentHandling.MIXED, key
            # A component with no typed fact is prose_bound, and only that one
            # moves: the candidate's stated handling moves, exactly.
            assert (key in moves) == (not comp.all_facts()), key
            comp = dataclasses.replace(
                comp, facts=(*comp.facts, *added[key]), handling=now
            )
        components.append(comp)
    changed = [
        (a, b) for a, b in zip(rep.components, components, strict=True) if a != b
    ]
    assert len(changed) == len(added), (batch, len(changed), len(added))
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
        proposal_origin=ORIGIN.format(batch=batch, identity=ACCEPTED[batch][2]),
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
    by_family = collections.Counter(f["payload"]["family"] for f in facts)
    return (
        p,
        new,
        {
            "accepted_proposal_identity": ACCEPTED[batch][2],
            "accepted_rendered_sha256": ACCEPTED[batch][1],
            "accepted_from_schema": p.schema_version,
            "accepted_proposal_legal_under_schema_25": not schema_binding_violations(
                rep, SCHEMA
            ),
            "components_touched": sorted("/".join(k) for k in added),
            "facts_added": len(facts),
            "facts_by_family": dict(sorted(by_family.items())),
            "claims_added": len(claims),
            "expected_rules_added": sum(len(v) for v in rules.values()),
            "handling_changed": sorted("/".join(k) for k in moves if k in added),
            "claimed_span": {k: dict(sorted(v.items())) for k, v in chosen.items()},
        },
    )


def build(
    base: AcceptedInputs, accepted: dict[str, MechanicalProposal], facts: list[Any]
) -> dict[str, tuple[MechanicalProposal, MechanicalProposal, dict[str, Any]]]:
    owner: dict[tuple[str, str], str] = {}
    for batch, p in accepted.items():
        (anchor,) = [a for a in base.schema_anchors if a.batch_id == batch]
        assert anchor.proposal_identity == ACCEPTED[batch][2], batch
        for comp in p.proposed_representation.components:
            assert owner.setdefault((comp.record_key, comp.semantic_key), batch) == (
                batch
            )
    by_batch: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    for f in facts:
        by_batch[owner[f["key"]]].append(f)
    assert set(by_batch) == set(ACCEPTED), sorted(by_batch)
    leaves = c.leaf_texts()
    out = {b: build_one(b, accepted[b], by_batch[b], leaves) for b in ACCEPTED}
    assert sum(len(v[2]["handling_changed"]) for v in out.values()) == MOVES
    return out


def chain(
    base: AcceptedInputs, built: dict[str, tuple[Any, Any, Any]]
) -> AcceptedInputs:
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


def new_facts(rep: Any) -> list[tuple[tuple[str, str], Any]]:
    return [
        ((x.record_key, x.semantic_key), f)
        for x in rep.components
        for f in x.all_facts()
        if type(f) in NEW_TYPES
    ]


def _differing(a: dict[str, Any], b: dict[str, Any]) -> list[str]:
    return sorted(k for k in a.keys() | b.keys() if a.get(k) != b.get(k))


def preserved(
    base: AcceptedInputs, data: bytes, preview: AcceptedInputs, facts: list[Any]
) -> dict[str, Any]:
    """What moved between accepted C12 and the preview, first on the two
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
        "file.representation_schema_is_schema_25": P["representation_schema"]
        == {"version": SCHEMA[0], "hash": SCHEMA[1]}
        and G["representation_schema"]
        == {"version": BASE_SCHEMA[0], "hash": BASE_SCHEMA[1]},
        "file.lifts_are_c12s_plus_exactly_24_to_25": P["acceptance"]["lifts"][:-1]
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
            # Re-issued rows keep their order and move only in evidence.
            fields = sorted(
                {k for x, y in zip(a, b, strict=False) for k in _differing(x, y)}
            )
            out[f"acceptance.{f}.{batch}"] = {
                "rows_before_after": [len(a), len(b)],
                "fields_differing": fields,
            }
    order = [a["batch_id"] for a in G["acceptance"]["schema_anchors"]]
    out["acceptance.schema_anchors.order_is_c12s_with_the_touched_moved_last"] = [
        a["batch_id"] for a in P["acceptance"]["schema_anchors"]
    ] == [b for b in order if b not in touched] + [b for b in order if b in touched]
    out["acceptance.touched_anchors"] = [
        a for a in P["acceptance"]["schema_anchors"] if a["batch_id"] in touched
    ]
    # The serialized components: exactly the candidate's differ, each only by
    # its appended candidate facts and, for the five, its handling.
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

    def canon(facts_: list[Any]) -> list[str]:
        # A component's facts are serialized in canonical, not insertion, order.
        return sorted(json.dumps(f, sort_keys=True) for f in facts_)

    out["file.components.each_changed_only_by_its_candidate_facts"] = all(
        canon(pc[k]["facts"]) == canon([*gc[k]["facts"], *want[k]])
        and not [f for f in want[k] if f in gc[k]["facts"]]
        and {**pc[k], "facts": 0, "handling": 0} == {**gc[k], "facts": 0, "handling": 0}
        for k in moved
    )
    out["file.components.handling_changes"] = sorted(
        ["/".join(k), gc[k]["handling"], pc[k]["handling"]]
        for k in moved
        if gc[k]["handling"] != pc[k]["handling"]
    )
    out["file.components.handling_changes_are_the_candidates"] = out[
        "file.components.handling_changes"
    ] == sorted(
        [f"{m['record_key']}/{m['component_key']}", m["from"], m["to"]]
        for m in CANDIDATE["handling_moves"]
    )
    out["file.components.facts_before_after"] = [
        sum(len(x["facts"]) for x in X["representation"]["components"]) for X in (G, P)
    ]
    # Control: the same comparison detects a dropped candidate fact.
    out["file.components.a_dropped_fact_is_detected"] = canon(
        pc[DWARF]["facts"][:-1]
    ) != canon([*gc[DWARF]["facts"], *want[DWARF]])
    gp = [json.dumps(x, sort_keys=True) for x in G["representation"]["provenance"]]
    pp = [json.dumps(x, sort_keys=True) for x in P["representation"]["provenance"]]
    came = [json.loads(x) for x in sorted(set(pp) - set(gp))]
    out["file.provenance.count_before_after"] = [len(gp), len(pp)]
    out["file.provenance.removed"] = len(set(gp) - set(pp))
    out["file.provenance.added"] = len(came)
    out["file.provenance.added_is_one_contextual_claim_per_candidate_fact"] = sorted(
        (tuple(x["target_key"]), x["span_id"], x["target_kind"], x["role"])
        for x in came
    ) == sorted(
        (tuple(fact_target_key(*r["key"], r["fact"])), r["span"], "fact", "contextual")
        for r in facts
    )
    # Review units: only added rules for the new families on the claimed spans.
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
    out["file.review_units.rules_added_are_one_per_component_family_and_span"] = sorted(
        (r["record_key"], r["component_key"], r["fact_family"], *r["source_span_ids"])
        for r in new_rules
    ) == sorted({(*r["key"], r["payload"]["family"], r["span"]) for r in facts})
    gob = {o["record_key"]: o for o in G["obligations"]}
    pob = {o["record_key"]: o for o in P["obligations"]}
    out["file.obligations.changed_records"] = _differing(gob, pob)
    out["file.obligations.changed_only_on_candidate_records"] = set(
        out["file.obligations.changed_records"]
    ) <= {k[0] for k in want}
    # The loaded representations.
    gr, pr = base.oracle.representation, preview.oracle.representation
    for f in COLLECTIONS:
        before, after = set(getattr(gr, f)), set(getattr(pr, f))
        out[f"representation.{f}.removed_added"] = [
            len(before - after),
            len(after - before),
        ]
    out["representation.new_family_facts_before"] = len(new_facts(gr))
    out["representation.new_family_facts_after"] = dict(
        sorted(
            collections.Counter(type(f).FAMILY.value for _, f in new_facts(pr)).items()
        )
    )
    out["representation.new_family_facts_equal_the_candidate"] = sorted(
        (k, json.dumps(fact_payload(f), sort_keys=True)) for k, f in new_facts(pr)
    ) == sorted((r["key"], json.dumps(r["payload"], sort_keys=True)) for r in facts)
    return out


def assert_preserved(pres: dict[str, Any]) -> None:
    assert all(v is True for v in pres.values() if isinstance(v, bool)), {
        k: v for k, v in pres.items() if v is False
    }
    assert set(pres["file.top_level_keys_differing"]) - {"obligations"} == {
        "acceptance",
        "representation",
        "representation_schema",
        "review_units",
    }, pres["file.top_level_keys_differing"]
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
    assert len(pres["file.components.changed"]) == COMPONENTS
    assert len(pres["file.components.handling_changes"]) == MOVES
    before, after = pres["file.components.facts_before_after"]
    assert after == before + FACTS
    before, after = pres["file.provenance.count_before_after"]
    assert after == before + FACTS and pres["file.provenance.removed"] == 0
    assert pres["file.provenance.added"] == FACTS
    for f in COLLECTIONS:
        want = {"components": [COMPONENTS, COMPONENTS], "provenance": [0, FACTS]}
        assert pres[f"representation.{f}.removed_added"] == want.get(f, [0, 0]), f
    assert pres["representation.new_family_facts_before"] == 0
    assert pres["representation.new_family_facts_after"] == dict(
        sorted(FAMILIES.items())
    )


# ---------------------------------------------------------------------------
# What the recorded facts state, resolved from the preview alone
# ---------------------------------------------------------------------------


def stated_rules(rep: Any) -> dict[str, Any]:
    """The Hit Point rules the preview's typed facts state. An increase's
    source is held from character level 1 (a species) or from the class level
    its own accepted ``progression_entry`` states (a class feature)."""
    kinds = {r.semantic_key: r.kind for r in rep.records}
    classes = sorted(k for k, v in kinds.items() if v is RecordKind.CLASS)
    out: dict[str, Any] = {
        "dice": {},
        "level_1": {},
        "fixed": {},
        "increases": [],
        "classes": classes,
    }
    for x in rep.components:
        for f in x.all_facts():
            if type(f) is HitPointDieFact:
                assert out["dice"].setdefault(x.record_key, f.die) is f.die
            elif type(f) is ClassHitPointsFact:
                table = "level_1" if f.when is ClassHitPointsWhen.LEVEL_1 else "fixed"
                assert out[table].setdefault(f.class_key, f.base) == f.base
            elif type(f) is LevelHitPointGainFact:
                assert out.setdefault("minimum", f.minimum_total) == f.minimum_total
                out["or_fixed_value"] = f.or_fixed_value
            elif type(f) is MulticlassHitPointsFact:
                out["level_1_at"] = f.level_1_hit_points_at_character_level
            elif type(f) is HitPointMaximumIncreaseFact:
                if f.per is HitPointIncreasePer.LEVEL_ATTAINED_PER_MODIFIER_POINT:
                    out["per_modifier_point"] = [f.amount, f.modifier.value]  # type: ignore[union-attr]
                    continue
                gained = [
                    y.level for y in x.all_facts() if type(y) is ProgressionEntryFact
                ]
                (of,) = [k for k in classes if x.record_key.startswith(f"{k}.")] or [
                    None
                ]
                assert (kinds[x.record_key] is RecordKind.SPECIES) == (not gained)
                out["increases"].append(
                    {
                        "record_key": x.record_key,
                        "component_key": x.semantic_key,
                        "amount": f.amount,
                        "per": f.per.value,
                        "class_key": f.class_key,
                        "source_class": of,
                        "gained_at_class_level": gained[0] if gained else None,
                    }
                )
    out["increases"].sort(key=lambda i: (i["record_key"], i["per"]))
    return out


def maximum(
    r: dict[str, Any],
    history: list[str],
    gains: list[int | None],
    modifier: int,
    held: tuple[str, ...] = (),
) -> int:
    """The maximum of a character who gained *history*'s levels in order,
    rolling each ``gains`` result (None: the level 1 amount, or the fixed
    value), with a constant *modifier*, holding the *held* source records."""
    total = 0
    for number, (key, roll) in enumerate(zip(history, gains, strict=True), start=1):
        if number == r["level_1_at"]:
            assert roll is None
            total += r["level_1"][key] + modifier  # no minimum is stated here
        else:
            assert roll is None or 1 <= roll <= int(r["dice"][key].value[1:])
            assert roll is not None or r["or_fixed_value"]
            value = r["fixed"][key] if roll is None else roll
            total += max(r["minimum"], value + modifier)
    for inc in r["increases"]:
        if inc["record_key"] not in held:
            continue
        # The character level at which the source is first held.
        if inc["source_class"] is None:
            since = 1
        else:
            levels = [
                n for n, k in enumerate(history, start=1) if k == inc["source_class"]
            ]
            if len(levels) < inc["gained_at_class_level"]:
                continue
            since = levels[inc["gained_at_class_level"] - 1]
        if inc["per"] == "once":
            total += inc["amount"]
        else:
            total += inc["amount"] * sum(
                n > since and inc["class_key"] in (None, k)
                for n, k in enumerate(history, start=1)
            )
    return total


def hit_point_cases(rep: Any) -> dict[str, Any]:
    """Floors, multiclassing and acquired-grant timing, from the preview."""
    r = stated_rules(rep)
    F, W, S = "classes.fighter", "classes.wizard", "classes.sorcerer"
    dwarf, draconic = DWARF[0], DRACONIC[0]

    def at(n: int, key: str = S) -> list[str]:
        return [key] * n

    fixed = [None] * 9
    cases = {
        # Owner Decision 2026-12-07: both later-level gains floor at 1.
        "floor.rolled_1_with_modifier_-5_adds": maximum(r, [F, F], [None, 1], -5)
        - maximum(r, [F], [None], -5),
        "floor.fixed_4_with_modifier_-5_adds": maximum(r, [W, W], [None, None], -5)
        - maximum(r, [W], [None], -5),
        "level_1.wizard_6_with_modifier_-5": maximum(r, [W], [None], -5),
        "no_floor.fighter_10_rolled_7_fixed_6_modifier_+1": maximum(
            r, [F, F, F], [None, 7, None], 1
        ),
        # A second class gives its fixed or rolled amount, never its level 1.
        "multiclass.fighter_1_wizard_1_modifier_+1": maximum(
            r, [F, W], [None, None], 1
        ),
        "multiclass.wizard_1_fighter_1_modifier_+1": maximum(
            r, [W, F], [None, None], 1
        ),
        # Dwarven Toughness: N at character level N, in any classes.
        "dwarven_toughness.adds_at_levels_1_2_5": [
            maximum(r, [F, W, F, W, F][:n], fixed[:n], 0, (dwarf,))
            - maximum(r, [F, W, F, W, F][:n], fixed[:n], 0)
            for n in (1, 2, 5)
        ],
        # Draconic Resilience: nothing before the feature's level, then 3 and
        # 1 for each Sorcerer level gained after it.
        "draconic_resilience.adds_at_sorcerer_levels_1_to_6": [
            maximum(r, at(n), fixed[:n], 0, (draconic,))
            - maximum(r, at(n), fixed[:n], 0)
            for n in range(1, 7)
        ],
        "draconic_resilience.other_class_levels_do_not_count": maximum(
            r, [S, S, S, F, F, S], fixed[:6], 0, (draconic,)
        )
        - maximum(r, [S, S, S, F, F, S], fixed[:6], 0),
        "draconic_resilience.not_yet_gained_at_sorcerer_2_fighter_3": maximum(
            r, [S, S, F, F, F], fixed[:5], 0, (draconic,)
        )
        - maximum(r, [S, S, F, F, F], fixed[:5], 0),
        # A Constitution modifier increase of 1 adds 1 per level attained.
        "modifier_increase.one_point_at_level_3_adds": maximum(
            r, [F, F, F], [None, 7, None], 2
        )
        - maximum(r, [F, F, F], [None, 7, None], 1),
    }
    return {
        "stated": {
            **{k: v for k, v in r.items() if k not in ("dice", "classes")},
            "dice": {k: v.value for k, v in sorted(r["dice"].items())},
            "level_1": dict(sorted(r["level_1"].items())),
            "fixed": dict(sorted(r["fixed"].items())),
        },
        "every_class_states_a_die_and_both_amounts": sorted(r["dice"])
        == sorted(r["level_1"])
        == sorted(r["fixed"])
        == r["classes"]
        and len(r["classes"]) == 12,
        "cases": cases,
    }


def assert_cases(found: dict[str, Any]) -> None:
    assert found["every_class_states_a_die_and_both_amounts"]
    stated = found["stated"]
    assert (stated["minimum"], stated["or_fixed_value"], stated["level_1_at"]) == (
        1,
        True,
        1,
    )
    assert stated["per_modifier_point"] == [1, "constitution"]
    assert [
        (i["record_key"], i["per"], i["amount"], i["gained_at_class_level"])
        for i in stated["increases"]
    ] == [
        (DWARF[0], "level_gained", 1, None),
        (DWARF[0], "once", 1, None),
        (DRACONIC[0], "level_gained", 1, 3),
        (DRACONIC[0], "once", 3, 3),
    ], stated[
        "increases"
    ]
    assert found["cases"] == {
        "floor.rolled_1_with_modifier_-5_adds": 1,
        "floor.fixed_4_with_modifier_-5_adds": 1,
        "level_1.wizard_6_with_modifier_-5": 1,
        "no_floor.fighter_10_rolled_7_fixed_6_modifier_+1": 26,
        "multiclass.fighter_1_wizard_1_modifier_+1": 16,
        "multiclass.wizard_1_fighter_1_modifier_+1": 14,
        "dwarven_toughness.adds_at_levels_1_2_5": [1, 2, 5],
        "draconic_resilience.adds_at_sorcerer_levels_1_to_6": [0, 0, 3, 4, 5, 6],
        "draconic_resilience.other_class_levels_do_not_count": 4,
        "draconic_resilience.not_yet_gained_at_sorcerer_2_fighter_3": 0,
        "modifier_increase.one_point_at_level_3_adds": 3,
    }, found["cases"]


def consumer(preview: AcceptedInputs) -> dict[str, Any]:
    """The delivered check (``sheet_legality``, unchanged) on the rules the
    preview states: the same rules its tests read from the raw candidate, and
    both floor cases judged by it on real character state."""
    sys.path.insert(0, str(REPO))
    from afterworlds.models.dnd5e_state import HitPointGain, HitPoints
    from afterworlds.pipeline.rpg import sheet_legality
    from afterworlds.pipeline.rpg.sheet_legality import HitPointIncrease, HitPointRules
    from tests.pipeline.rpg.c13_rules import candidate_rules
    from tests.services.dnd5e_state.builders import complete_character, real_index

    r = stated_rules(preview.oracle.representation)
    rules = HitPointRules(
        dice=r["dice"],
        level_1=r["level_1"],
        fixed=r["fixed"],
        minimum_gain=r["minimum"],
        level_1_at_character_level=r["level_1_at"],
        increases=tuple(
            HitPointIncrease(
                record_key=i["record_key"],
                component_key=i["component_key"],
                amount=i["amount"],
                per=i["per"],
                class_key=i["class_key"],
            )
            for i in r["increases"]
        ),
    )
    theirs = candidate_rules()
    index = real_index()
    base = complete_character(index, "classes.wizard", 2, hit_die=DieSize.D6)
    assert base.ability_scores is not None

    def judged(gain: HitPointGain, stored: int) -> list[str]:
        """A level 2 Wizard with Constitution 3 (modifier -4): 6 - 4 at level
        1, then *gain*."""
        state = base.model_copy(
            update={
                "ability_scores": base.ability_scores.model_copy(  # type: ignore[union-attr]
                    update={"constitution": 3}
                ),
                "hit_point_gains": (HitPointGain(method="level_1"), gain),
                "hit_points": HitPoints(current=1, maximum=stored, temporary=0),
            }
        )
        return [f.code.value for f in sheet_legality._legal(index, rules, state)]

    rolled, fixed = HitPointGain(method="rolled", roll=1), HitPointGain(method="fixed")
    return {
        "rules_equal_the_candidates_except_increase_order": dataclasses.replace(
            rules, increases=()
        )
        == dataclasses.replace(theirs, increases=())
        and sorted(map(dataclasses.astuple, rules.increases))
        == sorted(map(dataclasses.astuple, theirs.increases)),
        "judged_on_the_selected_c12_index": True,
        "rolled_1_floored_maximum_3": judged(rolled, 3),
        "rolled_1_unfloored_maximum_2": judged(rolled, 2),
        "fixed_4_floored_maximum_3": judged(fixed, 3),
        "fixed_4_unfloored_maximum_2": judged(fixed, 2),
    }


def assert_consumer(con: dict[str, Any]) -> None:
    assert con["rules_equal_the_candidates_except_increase_order"]
    assert con["rolled_1_floored_maximum_3"] == con["fixed_4_floored_maximum_3"] == []
    assert con["rolled_1_unfloored_maximum_2"] == ["inconsistent"], con
    assert con["fixed_4_unfloored_maximum_2"] == ["inconsistent"], con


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


def _facts(cls: type, fn: Any, where: Any = lambda f: True) -> Any:
    """Replace each *cls* fact *where* holds by ``fn(fact)`` (a tuple)."""

    def edit(comp: Any) -> Any:
        hit = [f for f in comp.facts if type(f) is cls and where(f)]
        assert hit, (comp.record_key, cls.__name__)
        return dataclasses.replace(
            comp,
            facts=tuple(y for f in comp.facts for y in (fn(f) if f in hit else (f,))),
        )

    return edit


def _swap(**changes: Any) -> Any:
    return lambda f: (dataclasses.replace(f, **changes),)


def _gain_stated_again(rep: Any) -> Any:
    (gain,) = [f for _, f in new_facts(rep) if type(f) is LevelHitPointGainFact]
    return _edit(
        rep, MULTICLASS, lambda x: dataclasses.replace(x, facts=(*x.facts, gain))
    )


def _without_claim(rep: Any) -> Any:
    (fact,) = [f for k, f in new_facts(rep) if k == MULTICLASS]
    target = fact_target_key(*MULTICLASS, fact)
    kept = tuple(x for x in rep.provenance if tuple(x.target_key) != tuple(target))
    assert len(kept) == len(rep.provenance) - 1
    return dataclasses.replace(rep, provenance=kept)


def _fighter_row(f: Any) -> bool:
    return f.when is ClassHitPointsWhen.LEVEL_1 and f.class_key == "classes.fighter"


#: Malformed variants, each of which native validation must refuse with a
#: finding holding the needle ("" is any finding). The refusing findings are
#: written to the report, which is write-once.
MALFORMED: dict[str, tuple[Any, str]] = {
    "barbarian_die_changed_to_d10": (
        lambda rep: _edit(
            rep, BARBARIAN, _facts(HitPointDieFact, _swap(die=DieSize.D10))
        ),
        "",
    ),
    "fighter_states_a_second_die": (
        lambda rep: _edit(
            rep,
            FIGHTER,
            _facts(HitPointDieFact, lambda f: (f, HitPointDieFact(die=DieSize.D8))),
        ),
        "states 2 hit_point_die facts",
    ),
    "fighter_level_1_row_names_a_species": (
        lambda rep: _edit(
            rep,
            LEVEL_1_TABLE,
            _facts(
                ClassHitPointsFact,
                _swap(class_key="character_origins.dwarf"),
                _fighter_row,
            ),
        ),
        "not a class record of this draft",
    ),
    "fighter_level_1_row_names_the_wizard_a_second_time": (
        lambda rep: _edit(
            rep,
            LEVEL_1_TABLE,
            _facts(ClassHitPointsFact, _swap(class_key="classes.wizard"), _fighter_row),
        ),
        "state the level_1 amount of classes.wizard",
    ),
    "gain_rule_stated_a_second_time": (
        _gain_stated_again,
        "a release states it at most once",
    ),
    "gain_minimum_of_zero": (
        lambda rep: _edit(
            rep, GAIN, _facts(LevelHitPointGainFact, _swap(minimum_total=0))
        ),
        "below its least source-valid value",
    ),
    "draconic_per_level_increase_made_once_with_its_class_kept": (
        lambda rep: _edit(
            rep,
            DRACONIC,
            _facts(
                HitPointMaximumIncreaseFact,
                _swap(per=HitPointIncreasePer.ONCE),
                lambda f: f.class_key is not None,
            ),
        ),
        "class_key is stated only with level_gained",
    ),
    "dwarven_toughness_left_prose_bound_while_holding_its_facts": (
        lambda rep: _edit(
            rep,
            DWARF,
            lambda x: dataclasses.replace(x, handling=ComponentHandling.PROSE_BOUND),
        ),
        "prose_bound",
    ),
    "multiclass_fact_without_its_claim": (_without_claim, ""),
}


def schema_24_refusals(rep: Any) -> dict[str, Any]:
    new = [f for _, f in new_facts(rep)]
    whole = schema_binding_violations(rep, BASE_SCHEMA)
    return {
        "schema_25_family_facts": len(new),
        "every_new_fact_refused_under_24": all(
            post_schema_3_violations(f, BASE_SCHEMA[0]) for f in new
        ),
        "every_new_fact_admitted_under_25": not any(
            post_schema_3_violations(f, SCHEMA[0]) for f in new
        ),
        "preview_declared_at_24_violations": len(whole),
        "preview_declared_at_24_first": whole[:2],
        "preview_declared_at_25_violations": len(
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
                out["schema_24_declaration"] = schema_24_refusals(
                    candidate.representation
                )
                out["hit_point_cases"] = hit_point_cases(candidate.representation)
                ids = {}
                for tag, x in (("preview", preview), ("c12_lifted", lifted)):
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
                    s, ids["c12_lifted"].projection_uuid, preview.oracle
                )
                back = run_publication_gate(
                    s, ids["preview"].projection_uuid, lifted.oracle
                )
                still = run_publication_gate(
                    s, ids["c12_lifted"].projection_uuid, lifted.oracle
                )
                out.update(
                    projection=str(ids["preview"].projection_uuid),
                    payload_hash=ids["preview"].payload_hash,
                    c12_lifted_projection=str(ids["c12_lifted"].projection_uuid),
                    c12_lifted_payload_hash=ids["c12_lifted"].payload_hash,
                    own_gate_passed=own.passed and not own.failures,
                    own_gate_failures=[f.detail for f in own.failures][:5],
                    c12_lifted_refused_against_preview=not cross.passed,
                    preview_refused_against_c12_lifted=not back.passed,
                    c12_lifted_own_gate_passes=still.passed and not still.failures,
                )
        finally:
            engine.dispose()
    return out


def assert_native(nat: dict[str, Any]) -> None:
    assert not nat["validate_candidate_findings"], nat["validate_candidate_findings"][
        :5
    ]
    assert set(nat["malformed_variants"]) == set(MALFORMED)
    assert all(v["refused_for"] for v in nat["malformed_variants"].values()), nat[
        "malformed_variants"
    ]
    s24 = nat["schema_24_declaration"]
    assert s24["schema_25_family_facts"] == FACTS
    assert s24["every_new_fact_refused_under_24"]
    assert s24["every_new_fact_admitted_under_25"]
    assert s24["preview_declared_at_24_violations"] > 0
    assert s24["preview_declared_at_25_violations"] == 0
    assert_cases(nat["hit_point_cases"])
    assert (
        nat["preview_reconstruction_clean"] and nat["c12_lifted_reconstruction_clean"]
    )
    assert nat["own_gate_passed"] and nat["c12_lifted_own_gate_passes"]
    assert nat["c12_lifted_refused_against_preview"]
    assert nat["preview_refused_against_c12_lifted"]
    assert len({nat["projection"], nat["c12_lifted_projection"]}) == 2
    assert CANDIDATE["baseline"]["projection"] not in (
        nat["projection"],
        nat["c12_lifted_projection"],
    )


def older_schemas(
    base: AcceptedInputs, accepted: dict[str, MechanicalProposal]
) -> tuple[AcceptedInputs, dict[str, Any]]:
    """Everything accepted under an earlier schema reads unchanged under 25."""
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
        "c12_lift_ids": [r.lift_id for r in records],
        "c12_lifted_representation_unchanged": all(
            getattr(lifted.oracle.representation, f)
            == getattr(base.oracle.representation, f)
            for f in COLLECTIONS
        ),
        "c12_as_committed_is_legal_under_24_and_under_25": not (
            schema_binding_violations(base.oracle.representation, BASE_SCHEMA)
            or schema_binding_violations(base.oracle.representation, SCHEMA)
        ),
        # Each schema a C12 batch is anchored at still has a registered path
        # of verified lifts to schema 25.
        "anchored_schemas_and_their_lift_paths_to_25": {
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
    assert older["c12_lift_ids"] == [LIFT_ID]
    assert older["c12_lifted_representation_unchanged"]
    assert older["c12_as_committed_is_legal_under_24_and_under_25"]
    paths = older["anchored_schemas_and_their_lift_paths_to_25"]
    assert all(p and p[-1] == LIFT_ID for p in paths.values()), paths
    assert sorted(older["accepted_proposals_declared_schema"].values()) == [
        "5d-representation-schema-16",
        "5d-representation-schema-21",
        "5d-representation-schema-24",
    ]


def oracle_files() -> dict[str, str]:
    return {
        p.name: sha(p.read_bytes()) for p in sorted(COMMITTED_ORACLE_DIR.glob("*.json"))
    }


def selection(preview: AcceptedInputs) -> dict[str, Any]:
    """Accepted C12 is still the selected, certified successor under the
    schema-25 build, and what a recording of this preview would recertify."""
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
    c12 = sha(SUCCESSOR.read_bytes())
    out: dict[str, Any] = {
        "selected_is_accepted_c12_byte_for_byte": serialize_accepted_inputs(selected)
        == SUCCESSOR.read_bytes(),
        "selected_declares_schema_24_under_the_schema_25_build": (
            selected.oracle.schema_version,
            selected.oracle.schema_hash,
        )
        == BASE_SCHEMA,
        "selected_oracle_identity": oracle_identity(selected.oracle),
        "c12_not_superseded": c12 not in SUPERSEDED_ORACLE_SHA256,
        "c12_is_the_only_unsuperseded_claimant": [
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
        and not any("c13" in n.lower() for n in oracle_files()),
        "certified_release": [str(x) for x in CERTIFIED_RELEASE],
        "selector_files_sha256": {
            f: sha((REPO / f).read_bytes()) for f in SELECTOR_FILES
        },
    }
    for tag, inputs in (("c12", selected), ("preview", preview)):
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
    # Governing components, the C12 recording's recert method, C12 vs preview.
    old, new = index_for(selected), index_for(preview)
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


def assert_selection(sel: dict[str, Any]) -> None:
    assert sel["selected_is_accepted_c12_byte_for_byte"] and sel["c12_not_superseded"]
    assert sel["selected_declares_schema_24_under_the_schema_25_build"]
    assert sel["c12_is_the_only_unsuperseded_claimant"]
    assert sel["preview_not_in_committed_oracles"]
    assert sel["certified_release"][2] == CANDIDATE["baseline"]["projection"]
    assert sel["c12"]["equals_certified_release"]
    assert {k: v for k, v in sel["c12"]["certify"].items() if v != "certified"} == {
        "contest": "missing_authority"
    }, sel["c12"]["certify"]
    assert not sel["preview"]["equals_certified_release"]
    assert set(sel["preview"]["certify"].values()) == {"incompatible_certification"}
    assert sel["records_with_changed_components"] == sorted(
        {f["record_key"] for f in CANDIDATE["facts"]}
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--dry", action="store_true")
    args = parser.parse_args()
    t0 = time.monotonic()
    for path, digest in PINS.items():
        assert sha(path.read_bytes()) == digest, path
    oracles_before = oracle_files()
    selectors_before = {f: sha((REPO / f).read_bytes()) for f in SELECTOR_FILES}
    accepted = private_inputs(args.inputs)
    base = load_accepted_inputs(SUCCESSOR)
    assert CANDIDATE["anchored_successor_sha256"] == PINS[SUCCESSOR]
    assert (base.oracle.schema_version, base.oracle.schema_hash) == BASE_SCHEMA
    swept = sweep()
    assert_swept(swept)
    facts = rows()
    built = build(base, accepted, facts)
    if args.dry:
        print(
            json.dumps(
                {"sweep": swept, **{b: v[2] for b, v in built.items()}}, indent=1
            )
        )
        return
    rendered = {b: render(v[1]).encode("utf-8") for b, v in built.items()}
    preview = chain(base, built)
    data = serialize_accepted_inputs(preview)
    print("built", round(time.monotonic() - t0), "s", flush=True)
    print("preview", emit(PREVIEW, data), sha(data), flush=True)
    for batch, text in rendered.items():
        path = PREVIEW.parent / f"{batch}-C13-PROPOSAL.json"
        print(batch, emit(path, text), sha(text), flush=True)
        assert proposal_identity(load_proposal(path)) == proposal_identity(
            built[batch][1]
        )
    back = load_accepted_inputs(PREVIEW)
    assert serialize_accepted_inputs(back) == data
    pres = preserved(base, data, back, facts)
    lifted, older = older_schemas(base, accepted)
    print("preserved", round(time.monotonic() - t0), "s", flush=True)
    sel = selection(back)
    con = consumer(back)
    print("selection", round(time.monotonic() - t0), "s", flush=True)
    nat = native(back, lifted)
    print("native", round(time.monotonic() - t0), "s", flush=True)
    report = {
        "label": "SIMULATION - review-only native preview; not an Owner acceptance",
        "candidate_id": CANDIDATE["candidate_id"],
        "base_code_revision": CANDIDATE["baseline"]["code_revision"],
        "builder_sha256": sha(Path(__file__).read_bytes()),
        "pins": {p.relative_to(REPO).as_posix(): d for p, d in sorted(PINS.items())},
        "private_inputs": {
            "accepted_proposals": {
                b: {
                    "file": name
                    or FOUNDATIONS.relative_to(REPO).as_posix()
                    + " (committed; rebound)",
                    "rendered_sha256": digest,
                    "proposal_identity": identity,
                }
                for b, (name, digest, identity) in ACCEPTED.items()
            },
            "store_sha256": c.STORE_SHA256,
            "leaves_sha256": STORE_LEAVES_SHA256,
        },
        "base": {
            "file": SUCCESSOR.name,
            "sha256": PINS[SUCCESSOR],
            "oracle_identity": oracle_identity(base.oracle),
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
        "owner_decision_2026_12_07": (
            "apply the minimum of 1, after the Constitution modifier, to both "
            "rolled and fixed later-level Hit Point gains"
        ),
        "preservation": pres,
        "older_schemas": older,
        "native": nat,
        "consumer": con,
        "selection": sel,
        "committed_oracle_files_unchanged_by_run": oracle_files() == oracles_before,
        "committed_oracle_files": oracles_before,
        "selector_files_unchanged_by_run": selectors_before
        == {f: sha((REPO / f).read_bytes()) for f in SELECTOR_FILES},
        "pins_after": all(sha(p.read_bytes()) == d for p, d in PINS.items()),
    }
    text = json.dumps(report, indent=1, sort_keys=True) + "\n"
    if args.inputs.resolve().as_posix() in text or str(REPO) in text:
        raise AssertionError("a private or absolute path reached the report")
    assert_preserved(pres)
    assert_older(older)
    assert_native(nat)
    assert_consumer(con)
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
