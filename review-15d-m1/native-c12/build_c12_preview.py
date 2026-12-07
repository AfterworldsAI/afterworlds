"""CRD Issue 15d -- native SIMULATED preview of raw candidate C12.

REVIEW MATERIAL ONLY: not an Owner acceptance, recording, publication or
activation. Run from a checkout of the pinned revision with ``src`` first on
``PYTHONPATH``:

    PYTHONIOENCODING=utf-8 PYTHONPATH=src python \
        review-15d-m1/native-c12/build_c12_preview.py --inputs PRIVATE_DIR

Construction (the accepted C11 method, ``../native-c11/build_c11_preview.py``,
for one batch and with no schema change):

* prior: the recorded C11 successor ``srd-5-2-1-corpus-8781d4e0-a3b-c11.json``;
* the one touched batch is ``monsters``. Its accepted proposal is the C11
  packet's rendered ``monsters-C11-PROPOSAL.json``, read from a private copy
  (``--inputs``), pinned by rendered digest and identity-matched to the
  successor's schema anchor;
* each of the three ``c12.json`` facts is added to its stat block's ``traits``
  component exactly as the candidate states it. The Shadow's ``traits`` gains
  its first typed fact and moves from prose_bound to mixed;
* as the five accepted Sunlight Sensitivity facts have: one contextual
  provenance claim per fact on the one bound span holding the quoted line, and
  one ExpectedRule for (component, family, span) in that span's review unit;
* ``monsters`` is excised claim-based (``scripts/excise.py``, unchanged) and
  the new proposal accepted natively with SIMULATED evidence. Schema 24 is
  kept, so no lift is recorded.

Every output is deterministic and write-once: when an output file already
exists, the run asserts it would write the same bytes. A second run is
therefore an independent reconstruction check. The isolated release store is
only ever copied privately. The preview oracle and proposal go to the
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
#: The C5/C8/C9/C10/C11 native scripts, used in place and unchanged (pinned).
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
    CreatureRollModifierFact,
    ProvenanceClaim,
    ProvenanceRole,
    ProvenanceTargetKind,
    RollContext,
    fact_from_payload,
    fact_invariant_violations,
    fact_key,
    fact_payload,
    fact_target_key,
    representation_schema_hash,
)
from afterworlds.persistence.database import (  # noqa: E402
    create_engine,
    create_session_factory,
)
from afterworlds.persistence.orm.base import Base  # noqa: E402

assert Path(afterworlds.__file__).resolve().is_relative_to(REPO / "src")

CAND = HERE.parent / "candidate-c12"
C12 = CAND / "c12.json"
CANDIDATE = json.loads(C12.read_bytes())
SUCCESSOR = COMMITTED_ORACLE_DIR / CANDIDATE["baseline"]["oracle"]
SRC = REPO / "docs/sources/community/dnd-5e-srd-markdown"
SCHEMA = (
    "5d-representation-schema-24",
    "59b5eee2cf35058905ed7f8664eb7430795daeba08e36f199b2fe4bab132f4f5",  # pragma: allowlist secret  # noqa: E501
)
assert (REPRESENTATION_SCHEMA_VERSION, representation_schema_hash()) == SCHEMA
assert (CANDIDATE["baseline"]["schema"], CANDIDATE["baseline"]["schema_hash"]) == SCHEMA
SCRIPT_PINS = {
    "common.py": "20761dc0f9e13007cbb7270dae6fad7ba6d122899aa2e30ea03e0153369d9b07",  # noqa: E501  # pragma: allowlist secret
    "excise.py": "80a177b3787ba563156bf7994759729c91af8fe699a429ce9ec2fbe29f0162a3",  # noqa: E501  # pragma: allowlist secret
}
#: Pinned: the accepted C11 successor, the raw C12 candidate, the native
#: scripts, and (from the candidate's own pins) the SRD source file.
PINS: dict[Path, str] = {
    SUCCESSOR: "787e3068414cee81ef6c768f72f1f33b960de885bc01e850161068327c0228af",  # noqa: E501  # pragma: allowlist secret
    C12: "7ee357028e901bcb276be0195afe90995b1d0c6ff052680519c8e5f0f44469b8",  # noqa: E501  # pragma: allowlist secret
    **{SCRIPTS / n: d for n, d in SCRIPT_PINS.items()},
}
for _rel, _digest in CANDIDATE["pins"].items():
    assert PINS.setdefault(REPO / _rel, _digest) == _digest, _rel

BATCH = "monsters"
#: The accepted proposal ``monsters`` was last recorded from (C11): file name
#: in ``--inputs/proposals``, rendered SHA-256, proposal identity.
ACCEPTED = (
    "monsters-C11-PROPOSAL.json",
    "0074a60a67a841bb971f757d80794fe1b331121da7332372fdd6519c81e2dffe",  # pragma: allowlist secret  # noqa: E501
    "4ad18d1527ebc1607ae9e623ad3b29f78b2e2298ae9f88eccf3abfe0ca976765",  # pragma: allowlist secret  # noqa: E501
)
STORE_LEAVES_SHA256 = "700b502bfd8091350677eb2ff8fe9263839829dc73638e0180ec2207c0f542f7"  # pragma: allowlist secret  # noqa: E501
#: Files whose content decides which successor is selected and shipped.
SELECTOR_FILES = (
    "src/afterworlds/ingestion/mechanical/oracle.py",
    "src/afterworlds/pipeline/rpg/capability.py",
    "MANIFEST.in",
    "pyproject.toml",
)

PREVIEW = HERE / "preview/srd-5-2-1-corpus-8781d4e0-a3b-c12-PREVIEW.json"
PROPOSAL = HERE / "preview/monsters-C12-PROPOSAL.json"
REPORT = HERE / "reports/c12-preview.json"
ORIGIN = (
    "CRD Issue 15d C12 native preview (review only): the accepted monsters "
    "proposal {identity} with its three raw C12 creature_roll_modifier "
    "sunlight facts, at schema 24"
)
COLLECTIONS = (
    "records",
    "components",
    "prose_bindings",
    "relationships",
    "references",
    "provenance",
)
SIMULATED_AT = "2026-12-06T00:00:00Z"
SIMULATED_RULE = (
    "SIMULATION ONLY - CRD Issue 15d C12 native preview; not an Owner "
    "acceptance or authorization"
)
FAMILY = "creature_roll_modifier"
CLAUSE = re.compile(r"While in sunlight, .* Disadvantage on [^.]*\.")
SHADOW = ("monsters.shadow.shadow", "traits")
SPAWN = ("monsters.vampires.vampire_spawn", "traits")
VAMPIRE = ("monsters.vampires.vampire", "traits")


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


def private_inputs(root: Path) -> Path:
    """The private copies, each pinned; the store is pointed at by ``common``."""
    store, leaves = root / "rel/afterworlds.db", root / "rel/leaves.json"
    assert sha(store.read_bytes()) == c.STORE_SHA256, store
    assert sha(leaves.read_bytes()) == STORE_LEAVES_SHA256, leaves
    c.G1_WORK, c.STORE, c.LEAVES = store.parent, store, leaves
    path = root / "proposals" / ACCEPTED[0]
    assert sha(path.read_bytes()) == ACCEPTED[1], path
    return path


def in_sunlight(fact: Any) -> bool:
    when = getattr(fact, "applies_when", None)
    return (
        type(fact) is CreatureRollModifierFact
        and when is not None
        and fact_payload(fact)["applies_when"].get("stated") == "subject_in_sunlight"
    )


def sunlight_records(rep: Any) -> list[str]:
    return sorted(
        x.record_key for x in rep.components for f in x.all_facts() if in_sunlight(f)
    )


def sweep(base: AcceptedInputs) -> dict[str, Any]:
    """Every "While in sunlight ... Disadvantage" clause in the SRD sources:
    the candidate's three plus the ones C11 already types, and no other."""
    swept = sorted(
        (path.name, number)
        for path in sorted(SRC.glob("*.md"))
        for number, line in enumerate(path.read_text("utf-8").splitlines(), start=1)
        if CLAUSE.search(line)
    )
    added = sorted((f["source"]["file"], f["source"]["line"]) for f in rows())
    typed = sunlight_records(base.oracle.representation)
    return {
        "clauses": [f"{name}:{line}" for name, line in swept],
        "candidate_clauses": [f"{name}:{line}" for name, line in added],
        "typed_in_c11": typed,
        "every_clause_is_typed_in_c11_or_added_here": set(added) <= set(swept)
        and len(swept) == len(typed) + len(added)
        and not {f["key"][0] for f in rows()} & set(typed),
    }


def rows() -> list[dict[str, Any]]:
    """The candidate's facts, each decoded, re-encoded and source-checked."""
    out = []
    for f in CANDIDATE["facts"]:
        source = f["source"]
        assert c.lines(source["file"])[source["line"] - 1] == source["quote"], source
        assert source["clause"] in source["quote"]
        fact = fact_from_payload(f["fact"])
        assert type(fact) is CreatureRollModifierFact and in_sunlight(fact)
        assert fact_payload(fact) == f["fact"] and f["fact"]["family"] == FAMILY
        assert not fact_invariant_violations(fact), f
        out.append(
            {
                "key": (f["record_key"], f["component_key"]),
                "fact": fact,
                "payload": f["fact"],
                "source": source,
            }
        )
    assert sorted(r["key"] for r in out) == sorted([SHADOW, SPAWN, VAMPIRE])
    return out


def build(
    base: AcceptedInputs, path: Path
) -> tuple[MechanicalProposal, MechanicalProposal, dict[str, Any]]:
    (anchor,) = [a for a in base.schema_anchors if a.batch_id == BATCH]
    p = load_proposal(path)
    assert proposal_identity(p) == anchor.proposal_identity == ACCEPTED[2]
    assert (p.schema_version, p.schema_hash) == SCHEMA
    leaves = c.leaf_texts()
    rep = p.proposed_representation
    spans = {x.span.span_id: x.span for x in p.proposed_spans}
    bound: dict[tuple[str, str], list[str]] = collections.defaultdict(list)
    for b in rep.prose_bindings:
        bound[(b.record_key, b.component_key)].append(b.span_id)
    unit_of_leaf = {
        leaf: u.unit_id for u in p.proposed_review_units for leaf in u.leaf_ids
    }
    added, claims, rules, chosen = {}, [], collections.defaultdict(list), {}
    for f in rows():
        key, quote = f["key"], norm(f["source"]["quote"])
        (sid,) = sorted(
            s
            for s in bound[key]
            if s in spans
            and quote
            in norm(leaves[spans[s].leaf_id][spans[s].char_start : spans[s].char_end])
        )
        added[key] = f["fact"]
        claims.append(
            ProvenanceClaim(
                ProvenanceTargetKind.FACT,
                fact_target_key(*key, f["fact"]),
                sid,
                ProvenanceRole.CONTEXTUAL,
            )
        )
        rules[unit_of_leaf[spans[sid].leaf_id]].append(
            ExpectedRule(
                record_key=key[0],
                component_key=key[1],
                fact_family=FAMILY,
                source_span_ids=(sid,),
            )
        )
        chosen["/".join(key)] = sid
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
            assert added[key] not in comp.all_facts(), key
            assert not any(in_sunlight(x) for x in comp.all_facts()), key
            was, now = moves.get(key, (comp.handling, comp.handling))
            assert comp.handling is was and now is ComponentHandling.MIXED, key
            # A component with no typed fact is prose_bound, and only that one
            # moves: the candidate's stated handling moves, exactly.
            assert (key in moves) == (not comp.facts), key
            comp = dataclasses.replace(
                comp, facts=(*comp.facts, added[key]), handling=now
            )
        components.append(comp)
    assert len(set(claims)) == 3 and not set(claims) & set(rep.provenance)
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
        proposal_origin=ORIGIN.format(identity=ACCEPTED[2]),
    )
    return (
        p,
        new,
        {
            "accepted_proposal_identity": ACCEPTED[2],
            "accepted_rendered_sha256": ACCEPTED[1],
            "components_touched": sorted("/".join(k) for k in added),
            "facts_added": len(added),
            "claims_added": len(claims),
            "expected_rules_added": {u: len(v) for u, v in sorted(rules.items())},
            "handling_changed": sorted("/".join(k) for k in moves),
            "claimed_span": dict(sorted(chosen.items())),
        },
    )


def chain(base: AcceptedInputs, old: Any, new: Any) -> AcceptedInputs:
    (batch,) = [b for b in base.batches if b.batch_id == BATCH]
    excised, _ = excise(base, {BATCH: old.proposed_representation})
    return accept_proposal(
        new,
        batch_id=BATCH,
        resolved_scope=batch.resolved_scope,
        resolved_review_units=tuple(u.unit_id for u in new.proposed_review_units),
        prior=excised,
        rule=SIMULATED_RULE,
        reviewer=c.SIMULATED_REVIEWER,
        accepted_at=SIMULATED_AT,
    )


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


def _differing(a: dict[str, Any], b: dict[str, Any]) -> list[str]:
    return sorted(k for k in a.keys() | b.keys() if a.get(k) != b.get(k))


def preserved(
    base: AcceptedInputs, data: bytes, preview: AcceptedInputs, built: dict[str, Any]
) -> dict[str, Any]:
    """What moved between accepted C11 and the preview, first on the two
    serialized files and then on the loaded representations."""
    G, P = json.loads(SUCCESSOR.read_bytes()), json.loads(data)
    facts = rows()
    want = {r["key"]: r["payload"] for r in facts}
    out: dict[str, Any] = {
        "file.top_level_keys_differing": _differing(G, P),
        "file.representation_keys_differing": _differing(
            G["representation"], P["representation"]
        ),
        "file.acceptance_keys_differing": _differing(G["acceptance"], P["acceptance"]),
        "file.representation_schema_identical": G["representation_schema"]
        == P["representation_schema"]
        == {"version": SCHEMA[0], "hash": SCHEMA[1]},
        "file.lifts_identical": G["acceptance"]["lifts"] == P["acceptance"]["lifts"],
    }

    def keep(rows_: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [r for r in rows_ if r["batch_id"] != BATCH]

    for f in ("batches", "records", "review_unit_records", "schema_anchors"):
        g, p = G["acceptance"][f], P["acceptance"][f]
        out[f"acceptance.{f}.other_batches_identical_in_order"] = keep(g) == keep(p)
        out[f"acceptance.{f}.monsters_rows_before_after"] = [
            len(g) - len(keep(g)),
            len(p) - len(keep(p)),
        ]
    order = [a["batch_id"] for a in G["acceptance"]["schema_anchors"]]
    out["acceptance.schema_anchors.order_is_c11_with_monsters_moved_last"] = [
        a["batch_id"] for a in P["acceptance"]["schema_anchors"]
    ] == [b for b in order if b != BATCH] + [BATCH]
    (anchor,) = [a for a in P["acceptance"]["schema_anchors"] if a["batch_id"] == BATCH]
    out["acceptance.monsters_anchor"] = anchor
    # The serialized components: exactly three differ, each only by one added
    # fact equal to the candidate's JSON and, for the Shadow, its handling.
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
    out["file.components.each_changed_only_by_its_candidate_fact"] = all(
        [f for f in pc[k]["facts"] if f not in gc[k]["facts"]] == [want[k]]
        and [f for f in pc[k]["facts"] if f != want[k]] == gc[k]["facts"]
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
    dropped = [f for f in pc[SPAWN]["facts"] if f != want[SPAWN]]
    out["file.components.a_dropped_fact_is_detected"] = [
        f for f in dropped if f not in gc[SPAWN]["facts"]
    ] != [want[SPAWN]]
    gp = [json.dumps(x, sort_keys=True) for x in G["representation"]["provenance"]]
    pp = [json.dumps(x, sort_keys=True) for x in P["representation"]["provenance"]]
    came = sorted(set(pp) - set(gp))
    out["file.provenance.count_before_after"] = [len(gp), len(pp)]
    out["file.provenance.removed"] = len(set(gp) - set(pp))
    out["file.provenance.added"] = [json.loads(x) for x in came]
    keys = {
        tuple(fact_target_key(*r["key"], r["fact"])): built["claimed_span"][
            "/".join(r["key"])
        ]
        for r in facts
    }
    out["file.provenance.added_is_one_contextual_claim_per_candidate_fact"] = sorted(
        (tuple(x["target_key"]), x["span_id"], x["target_kind"], x["role"])
        for x in out["file.provenance.added"]
    ) == sorted((k, s, "fact", "contextual") for k, s in keys.items())
    # Review units: only added creature_roll_modifier rules on the three.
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
    out["file.review_units.rules_added"] = new_rules
    out["file.review_units.rules_added_are_one_per_candidate_fact"] = sorted(
        (r["record_key"], r["component_key"], r["fact_family"], *r["source_span_ids"])
        for r in new_rules
    ) == sorted(
        (*r["key"], FAMILY, built["claimed_span"]["/".join(r["key"])]) for r in facts
    )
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
    out["representation.sunlight_facts_before"] = sunlight_records(gr)
    out["representation.sunlight_facts_after"] = sunlight_records(pr)
    lgc = {(x.record_key, x.semantic_key): x for x in gr.components}
    lpc = {(x.record_key, x.semantic_key): x for x in pr.components}
    out["representation.added_facts_equal_candidate_per_component"] = {
        k for k in lgc if lgc[k] != lpc[k]
    } == want.keys() and all(
        [fact_payload(f) for f in _added(lpc[k], lgc[k])] == [want[k]]
        and not _added(lgc[k], lpc[k])
        for k in want
    )
    return out


def assert_preserved(pres: dict[str, Any]) -> None:
    assert all(v is True for v in pres.values() if isinstance(v, bool)), {
        k: v for k, v in pres.items() if v is False
    }
    assert pres["file.top_level_keys_differing"] == [
        "acceptance",
        "obligations",
        "representation",
        "review_units",
    ] or pres["file.top_level_keys_differing"] == [
        "acceptance",
        "representation",
        "review_units",
    ], pres[
        "file.top_level_keys_differing"
    ]
    assert pres["file.representation_keys_differing"] == ["components", "provenance"]
    assert set(pres["file.acceptance_keys_differing"]) <= {
        "batches",
        "records",
        "review_unit_records",
        "schema_anchors",
    }, pres["file.acceptance_keys_differing"]
    for f in ("batches", "records", "review_unit_records", "schema_anchors"):
        before, after = pres[f"acceptance.{f}.monsters_rows_before_after"]
        assert before == after, f
    assert len(pres["file.components.changed"]) == 3
    before, after = pres["file.components.facts_before_after"]
    assert after == before + 3
    before, after = pres["file.provenance.count_before_after"]
    assert after == before + 3 and pres["file.provenance.removed"] == 0
    assert len(pres["file.review_units.rules_added"]) == 3
    for f in COLLECTIONS:
        want = {"components": [3, 3], "provenance": [0, 3]}.get(f, [0, 0])
        assert pres[f"representation.{f}.removed_added"] == want, f
    assert len(pres["representation.sunlight_facts_before"]) == 5
    assert pres["representation.sunlight_facts_after"] == sorted(
        [*pres["representation.sunlight_facts_before"], SHADOW[0], SPAWN[0], VAMPIRE[0]]
    )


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


def _facts(fn: Any) -> Any:
    def edit(comp: Any) -> Any:
        assert any(in_sunlight(f) for f in comp.facts)
        return dataclasses.replace(
            comp,
            facts=tuple(
                y for f in comp.facts for y in (fn(f) if in_sunlight(f) else (f,))
            ),
        )

    return edit


def _saving_throw(fact: Any) -> tuple[Any, ...]:
    first, *rest = fact.effects
    roll = dataclasses.replace(first.roll, context=RollContext.SAVING_THROW)
    return (
        dataclasses.replace(
            fact, effects=(dataclasses.replace(first, roll=roll), *rest)
        ),
    )


def _without_claim(rep: Any) -> Any:
    (fact,) = [r["fact"] for r in rows() if r["key"] == VAMPIRE]
    target = fact_target_key(*VAMPIRE, fact)
    kept = tuple(x for x in rep.provenance if tuple(x.target_key) != tuple(target))
    assert len(kept) == len(rep.provenance) - 1
    return dataclasses.replace(rep, provenance=kept)


#: Malformed variants, each of which native validation must refuse. The
#: refusing findings are written to the report, which is write-once.
MALFORMED: dict[str, Any] = {
    "shadow_left_prose_bound_while_holding_the_fact": lambda rep: _edit(
        rep,
        SHADOW,
        lambda x: dataclasses.replace(x, handling=ComponentHandling.PROSE_BOUND),
    ),
    "shadow_d20_tests_changed_to_saving_throws": lambda rep: _edit(
        rep, SHADOW, _facts(_saving_throw)
    ),
    "vampire_spawn_fact_dropped_with_its_claim_kept": lambda rep: _edit(
        rep, SPAWN, _facts(lambda f: ())
    ),
    "vampire_fact_stated_twice": lambda rep: _edit(
        rep, VAMPIRE, _facts(lambda f: (f, f))
    ),
    "vampire_fact_without_its_claim": _without_claim,
}


def native(preview: AcceptedInputs, base: AcceptedInputs) -> dict[str, Any]:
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
                for name, editor in MALFORMED.items():
                    bad = dataclasses.replace(
                        candidate, representation=editor(candidate.representation)
                    )
                    found = list(validate_candidate(bad, corpus))
                    refused[name] = {
                        "findings": len(found),
                        "refused_for": found[:3],
                    }
                    print("control", name, len(found), flush=True)
                out["malformed_variants"] = refused
                ids = {}
                for tag, x in (("preview", preview), ("c11", base)):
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
                    s, ids["c11"].projection_uuid, preview.oracle
                )
                back = run_publication_gate(
                    s, ids["preview"].projection_uuid, base.oracle
                )
                still = run_publication_gate(s, ids["c11"].projection_uuid, base.oracle)
                out.update(
                    projection=str(ids["preview"].projection_uuid),
                    payload_hash=ids["preview"].payload_hash,
                    c11_projection=str(ids["c11"].projection_uuid),
                    c11_payload_hash=ids["c11"].payload_hash,
                    own_gate_passed=own.passed and not own.failures,
                    own_gate_failures=[f.detail for f in own.failures][:5],
                    c11_refused_against_preview=not cross.passed,
                    preview_refused_against_c11=not back.passed,
                    c11_own_gate_still_passes=still.passed and not still.failures,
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
    assert nat["preview_reconstruction_clean"] and nat["c11_reconstruction_clean"]
    assert nat["own_gate_passed"] and nat["c11_own_gate_still_passes"]
    assert nat["c11_refused_against_preview"] and nat["preview_refused_against_c11"]
    assert nat["c11_projection"] == CANDIDATE["baseline"]["projection"]
    assert nat["projection"] != nat["c11_projection"]


def oracle_files() -> dict[str, str]:
    return {
        p.name: sha(p.read_bytes()) for p in sorted(COMMITTED_ORACLE_DIR.glob("*.json"))
    }


def selection(preview: AcceptedInputs) -> dict[str, Any]:
    """Accepted C11 is still the selected, certified successor, and what a
    recording of this preview would have to recertify."""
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
    c11 = sha(SUCCESSOR.read_bytes())
    out: dict[str, Any] = {
        "selected_is_accepted_c11": serialize_accepted_inputs(selected)
        == serialize_accepted_inputs(load_accepted_inputs(SUCCESSOR))
        and oracle_identity(selected.oracle)
        == oracle_identity(load_accepted_inputs(SUCCESSOR).oracle),
        "selected_oracle_identity": oracle_identity(selected.oracle),
        "c11_not_superseded": c11 not in SUPERSEDED_ORACLE_SHA256,
        "c11_is_the_only_unsuperseded_claimant": [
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
        and not any("c12" in n.lower() for n in oracle_files()),
        "certified_release": [str(x) for x in CERTIFIED_RELEASE],
        "selector_files_sha256": {
            f: sha((REPO / f).read_bytes()) for f in SELECTOR_FILES
        },
    }
    for tag, inputs in (("c11", selected), ("preview", preview)):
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
    # Governing components, the C11 recording's recert method, C11 vs preview.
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
    assert sel["selected_is_accepted_c11"] and sel["c11_not_superseded"]
    assert sel["c11_is_the_only_unsuperseded_claimant"]
    assert sel["preview_not_in_committed_oracles"]
    assert sel["certified_release"][2] == CANDIDATE["baseline"]["projection"]
    assert sel["c11"]["equals_certified_release"]
    assert "incompatible_certification" not in sel["c11"]["certify"].values()
    assert not sel["preview"]["equals_certified_release"]
    assert set(sel["preview"]["certify"].values()) == {"incompatible_certification"}
    assert sel["records_with_changed_components"] == sorted(
        [SHADOW[0], SPAWN[0], VAMPIRE[0]]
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
    path = private_inputs(args.inputs)
    base = load_accepted_inputs(SUCCESSOR)
    assert CANDIDATE["anchored_successor_sha256"] == PINS[SUCCESSOR]
    swept = sweep(base)
    assert swept["every_clause_is_typed_in_c11_or_added_here"], swept
    old, new, built = build(base, path)
    if args.dry:
        print(json.dumps({"sweep": swept, "built": built}, indent=1))
        return
    rendered = render(new).encode("utf-8")
    preview = chain(base, old, new)
    data = serialize_accepted_inputs(preview)
    print("built", round(time.monotonic() - t0), "s", flush=True)
    print("preview", emit(PREVIEW, data), sha(data), flush=True)
    print("proposal", emit(PROPOSAL, rendered), sha(rendered), flush=True)
    back = load_accepted_inputs(PREVIEW)
    assert serialize_accepted_inputs(back) == data
    assert proposal_identity(load_proposal(PROPOSAL)) == proposal_identity(new)
    pres = preserved(base, data, back, built)
    print("preserved", round(time.monotonic() - t0), "s", flush=True)
    sel = selection(back)
    print("selection", round(time.monotonic() - t0), "s", flush=True)
    nat = native(back, base)
    print("native", round(time.monotonic() - t0), "s", flush=True)
    report = {
        "label": "SIMULATION - review-only native preview; not an Owner acceptance",
        "candidate_id": CANDIDATE["candidate_id"],
        "code_revision": CANDIDATE["baseline"]["code_revision"],
        "builder_sha256": sha(Path(__file__).read_bytes()),
        "pins": {p.relative_to(REPO).as_posix(): d for p, d in sorted(PINS.items())},
        "private_inputs": {
            "accepted_monsters_proposal": {
                "file": ACCEPTED[0],
                "rendered_sha256": ACCEPTED[1],
                "proposal_identity": ACCEPTED[2],
            },
            "store_sha256": c.STORE_SHA256,
            "leaves_sha256": STORE_LEAVES_SHA256,
        },
        "base": {
            "file": SUCCESSOR.name,
            "sha256": PINS[SUCCESSOR],
            "oracle_identity": oracle_identity(base.oracle),
        },
        "touched_batch": BATCH,
        "built": {
            **built,
            "proposal_identity": proposal_identity(new),
            "rendered_proposal_sha256": sha(rendered),
            "rendered_proposal_bytes": len(rendered),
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
        "preservation": pres,
        "native": nat,
        "selection": sel,
        "committed_oracle_files_unchanged_by_run": oracle_files() == oracles_before,
        "committed_oracle_files": oracles_before,
        "pins_after": all(sha(p.read_bytes()) == d for p, d in PINS.items()),
    }
    text = json.dumps(report, indent=1, sort_keys=True) + "\n"
    if args.inputs.resolve().as_posix() in text or str(REPO) in text:
        raise AssertionError("a private or absolute path reached the report")
    assert_preserved(pres)
    assert_native(nat)
    assert_selection(sel)
    assert report["pins_after"] and report["committed_oracle_files_unchanged_by_run"]
    assert (back.oracle.schema_version, back.oracle.schema_hash) == SCHEMA
    assert [lf.lift_id for lf in back.lifts] == [lf.lift_id for lf in base.lifts]
    print("report", emit(REPORT, text.encode("utf-8")), sha(text.encode("utf-8")))
    print("ALL PROOFS PASSED", round(time.monotonic() - t0), "s")


if __name__ == "__main__":
    main()
