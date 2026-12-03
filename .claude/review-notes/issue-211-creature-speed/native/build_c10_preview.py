"""#211 M2b3c -- native SIMULATED preview of raw candidate C10 (creature Speeds).

REVIEW MATERIAL ONLY: not an Owner acceptance, recording, publication or
activation. Run from this preview checkout's root with the venv and this
checkout's ``src`` first on ``PYTHONPATH``:

    PYTHONIOENCODING=utf-8 PYTHONPATH=src venv/Scripts/python.exe \
        .claude/review-notes/issue-211-creature-speed/native/build_c10_preview.py \
        --inputs PRIVATE_DIR [--twice]

Construction (the reviewed C9 method, cloned from
``issue-15b-c9-native/build_c9_preview.py``, under schema 23):

* prior: the recorded C9 successor ``srd-5-2-1-corpus-8781d4e0-a3b-15b-c9.json``
  (``01729b53...``), whose real receipts are preserved;
* the four touched batches' accepted proposals are the C9 packet's rendered
  proposals, read from a private copy (``--inputs``) whose files are pinned to
  the C9 packet's rendered digests and identity-matched to the successor's
  schema anchors;
* each profile component (kept mixed: facts, options, prose, retention reason
  and bindings unchanged) gains its ``creature_speed`` facts, typed exactly as
  ``c10.json`` states them: the row's ``facts`` and, for the imp, quasit,
  succubus and vampire, its ``shape_shift.facts``. One contextual provenance
  claim per fact. Speed-line facts cite the one span bound to the profile
  that holds the printed Speed line. Shape-Shift facts cite the one span
  holding the Shape-Shift trait line, which is bound to a sibling component
  of the same record (``actions`` or ``bonus_actions``): admitted as
  CONTEXTUAL by Owner direction (1 Dec 2026); no binding, span or sibling
  component changes. One ExpectedRule per (profile, cited span) in that
  span's review unit -- a rule names a component, a family and source text,
  never a fact, so the facts read from one line share one rule. Re-declared
  at the schema-23 pair; nothing else moves;
* in the successor's anchor order each touched batch is excised claim-based
  (``scripts/excise.py``, the C5/C8/C9 native script, unchanged) and its new
  proposal accepted natively with SIMULATED evidence. The first acceptance
  records the registered 22 -> 23 lift.

The isolated release store is only ever copied privately. ``--dry`` stops
after the mapping; ``--twice`` rebuilds and compares bytes. Proofs, each
asserted, go to ``reports/``; the preview oracle and proposals go to the
git-ignored ``preview/``.
"""

from __future__ import annotations

import argparse
import collections
import dataclasses
import datetime
import hashlib
import json
import os
import sys
import time
from pathlib import Path
from typing import Any
from uuid import UUID

HERE = Path(__file__).resolve().parent
NOTES = HERE.parent.parent
REPO = NOTES.parent.parent
#: The C5/C8/C9 native scripts, used in place and unchanged (pinned below).
SCRIPTS = NOTES / "issue-15b-c9-native" / "scripts"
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
    SemanticDisposition,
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
    CreatureSize,
    CreatureSizeFact,
    CreatureSpeedFact,
    MovementMode,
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
    SCHEMA_22_HASH,
    SCHEMA_22_VERSION,
    SCHEMA_23_HASH,
    SCHEMA_23_VERSION,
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
assert REPRESENTATION_SCHEMA_VERSION == SCHEMA_23_VERSION
assert representation_schema_hash() == SCHEMA_23_HASH
assert SCHEMA_23_HASH == (
    "22c9ba0a9a01ecf8c329158eb1d0a1a31d83935e010a7fe1977e396fb5635461"  # pragma: allowlist secret  # noqa: E501
)
#: The accepted schema 22 is the frozen, registered lift source.
assert SCHEMA_22_HASH == (
    "b073cd4f429631826efd628ed164a5ad680050c7e957e74680777922affb414f"  # pragma: allowlist secret  # noqa: E501
)
LIFT_ID = "5d-lift-schema-22-to-23"

CAND = HERE.parent / "candidate-c10"
SUCCESSOR = COMMITTED_ORACLE_DIR / "srd-5-2-1-corpus-8781d4e0-a3b-15b-c9.json"
C10 = CAND / "c10.json"
CORRESPONDENCE = CAND / "correspondence.json"
INVENTORY = CAND / "inventory.json"
SCRIPT_PINS = {
    "common.py": "20761dc0f9e13007cbb7270dae6fad7ba6d122899aa2e30ea03e0153369d9b07",  # noqa: E501  # pragma: allowlist secret
    "excise.py": "80a177b3787ba563156bf7994759729c91af8fe699a429ce9ec2fbe29f0162a3",  # noqa: E501  # pragma: allowlist secret
}
#: Pinned: the accepted C9 successor, the raw C10 candidate files, the patch.
PINS: dict[Path, str] = {
    SUCCESSOR: "01729b532a0ff46047608d9e46d539851ba2c9a32aaa9e0468ae0babb902ec7b",  # noqa: E501  # pragma: allowlist secret
    C10: "91cb481afddeb137b145a857d275882d0b61ed174c8370d7cdfad5187f99dac1",  # noqa: E501  # pragma: allowlist secret
    CORRESPONDENCE: "5a238253a09e32849a2398bc1e23bce126e2caebbcdedf83cbcb88092d98210c",  # noqa: E501  # pragma: allowlist secret
    INVENTORY: "f51cf5bb0cb4506dd644e73e214efbea8b0fc3701de84880042dcb8b050383d0",  # noqa: E501  # pragma: allowlist secret
    **{SCRIPTS / n: d for n, d in SCRIPT_PINS.items()},
}
for _rel, _digest in json.loads(C10.read_bytes())["pins"].items():
    PINS.setdefault(REPO / _rel, _digest)

#: The accepted proposal each touched batch was last recorded from (the C9
#: packet's proposals): (file name, rendered SHA-256). Identity comes from the
#: successor's schema anchor.
ACCEPTED: dict[str, tuple[str, str]] = {
    "spell-descriptions": (
        "spell-descriptions-C9-PROPOSAL.json",
        "48f1ba1291c2cba7aacc99e80a5552e49249467f9c6bf85c65cf2f64d4650848",  # pragma: allowlist secret  # noqa: E501
    ),
    "magic-items": (
        "magic-items-C9-PROPOSAL.json",
        "5255c82699780573c27905898720666d930abaf7d98f41e3524ea011a0e44168",  # pragma: allowlist secret  # noqa: E501
    ),
    "monsters": (
        "monsters-C9-PROPOSAL.json",
        "5b726871e6aa5b64120a1c01d33cd20764b6937e4ecce99102bac7a6456000a0",  # pragma: allowlist secret  # noqa: E501
    ),
    "animals": (
        "animals-C9-PROPOSAL.json",
        "c3dbcc7184f9167b356ec39bee9afbdb0c8bf22822f54d7951878f311275bc37",  # pragma: allowlist secret  # noqa: E501
    ),
}
STORE_LEAVES_SHA256 = "700b502bfd8091350677eb2ff8fe9263839829dc73638e0180ec2207c0f542f7"  # pragma: allowlist secret  # noqa: E501
#: Owner direction, 1 Dec 2026: the Shape-Shift speeds cite the trait line's
#: span, bound to a sibling component of the same record, as CONTEXTUAL.
#: profile -> (sibling component key, span id).
SIBLING_SPANS: dict[tuple[str, str], tuple[str, str]] = {
    ("monsters.imp.imp", "imp"): (
        "actions",
        "d5961109-1252-5ed4-bb1c-65f73811b17e",
    ),
    ("monsters.quasit.quasit", "quasit"): (
        "actions",
        "f7f7dccd-fd82-5bca-b33f-307b9a57e097",
    ),
    ("monsters.succubus.succubus", "succubus"): (
        "bonus_actions",
        "b8877892-098b-538b-b6f3-3c93426672ec",
    ),
    ("monsters.vampires.vampire", "vampire"): (
        "bonus_actions",
        "b2ee3487-f692-559f-bfbb-2f7794ff9724",
    ),
}
PREVIEW = HERE / "preview/srd-5-2-1-corpus-8781d4e0-a3b-c10-PREVIEW.json"
ORIGIN = (
    "#211 M2b3c C10 native preview (review only): the accepted {batch} proposal "
    "{identity} with its raw C10 creature_speed facts on their profile "
    "components, declared at schema 23"
)
COLLECTIONS = (
    "records",
    "components",
    "prose_bindings",
    "relationships",
    "references",
    "provenance",
)
SIMULATED_AT = "2026-12-01T00:00:00Z"
SIMULATED_RULE = (
    "SIMULATION ONLY - #211 M2b3c C10 native preview; not an Owner acceptance "
    "or authorization"
)
FACTS, PROFILES, RULES = 606, 336, 340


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


def rows() -> list[dict[str, Any]]:
    """The 336 candidate rows, each joined to its correspondence row, with its
    facts flattened to (payload, source) pairs: Speed-line facts first, then
    any Shape-Shift facts, in the candidate's order."""
    raw = json.loads(C10.read_bytes())
    corr = {
        (r["record_key"], r["component_key"]): r
        for r in json.loads(CORRESPONDENCE.read_bytes())
    }
    assert len(raw["facts"]) == len(corr) == PROFILES
    out = []
    for f in raw["facts"]:
        r = corr[(f["record_key"], f["component_key"])]
        assert r["file"] == f["source"]["file"], r
        assert r["speed_line"] == f["source"]["line"], r
        typed = [(p, "speed_line") for p in f["facts"]]
        shift = f["shape_shift"]
        if shift is not None:
            assert r["shape_shift_line"] == shift["source"]["line"], r
            assert shift["source"]["file"] == f["source"]["file"], r
            typed += [(p, "shape_shift") for p in shift["facts"]]
        else:
            assert r["shape_shift_line"] is None, r
        assert len(typed) == len(r["typed"]), r
        out.append(
            {
                "record_key": f["record_key"],
                "component_key": f["component_key"],
                "typed": typed,
                "sources": {
                    "speed_line": f["source"],
                    "shape_shift": shift["source"] if shift else None,
                },
                "batch": r["batch"],
                "claim_spans": r["claim_spans"],
            }
        )
    assert sum(len(r["typed"]) for r in out) == FACTS
    return out


def build_one(
    batch: str,
    path: Path,
    identity: str,
    facts: list[dict[str, Any]],
    leaves: dict[str, str],
) -> tuple[MechanicalProposal, MechanicalProposal, dict[str, Any]]:
    p = load_proposal(path)
    assert proposal_identity(p) == identity, batch
    rep = p.proposed_representation
    spans = {x.span.span_id: x.span for x in p.proposed_spans}
    bound: dict[tuple[str, str], list[str]] = collections.defaultdict(list)
    for b in rep.prose_bindings:
        bound[(b.record_key, b.component_key)].append(b.span_id)
    primaries: dict[str, list[tuple[str, ...]]] = collections.defaultdict(list)
    for cl in rep.provenance:
        if cl.role is ProvenanceRole.PRIMARY:
            primaries[cl.span_id].append(tuple(cl.target_key))
    unit_of_leaf = {
        leaf: u.unit_id for u in p.proposed_review_units for leaf in u.leaf_ids
    }

    def holding(candidates: list[str], source: dict[str, Any]) -> list[str]:
        quote = source["quote"]
        assert quote in c.lines(source["file"])[source["line"] - 1], source
        return sorted(
            s
            for s in candidates
            if s in spans
            and norm(quote)
            in norm(leaves[spans[s].leaf_id][spans[s].char_start : spans[s].char_end])
        )

    added: dict[tuple[str, str], list[Any]] = {}
    claims, rules = [], collections.defaultdict(list)
    chosen_by_row: dict[str, dict[str, Any]] = {}
    siblings: dict[str, dict[str, Any]] = {}
    for f in facts:
        key = (f["record_key"], f["component_key"])
        assert key not in added, key
        chosen = holding(bound[key], f["sources"]["speed_line"])
        assert len(chosen) == 1, ("Speed line on exactly one bound span", key, chosen)
        assert chosen[0] in f["claim_spans"], ("claim span in correspondence", key)
        span_of = {"speed_line": chosen[0]}
        if f["sources"]["shape_shift"] is not None:
            sibling, pinned = SIBLING_SPANS[key]
            assert not holding(bound[key], f["sources"]["shape_shift"]), key
            (sid,) = holding(
                sorted({s for k, v in bound.items() if k[0] == key[0] for s in v}),
                f["sources"]["shape_shift"],
            )
            # The trait line's one span: pinned, bound to the named sibling of
            # the same record, substantive (admits CONTEXTUAL), and its one
            # PRIMARY claim is the sibling's own.
            assert sid == pinned and sid in bound[(key[0], sibling)], (key, sid)
            assert spans[sid].disposition is SemanticDisposition.SUBSTANTIVE, sid
            (primary,) = primaries[sid]
            assert primary[:2] == (key[0], sibling), (key, primary)
            span_of["shape_shift"] = sid
            siblings[f"{key[0]}/{key[1]}"] = {
                "sibling_component": f"{key[0]}/{sibling}",
                "span": sid,
                "facts": sum(1 for _, kind in f["typed"] if kind == "shape_shift"),
            }
        else:
            assert key not in SIBLING_SPANS, key
        added[key] = []
        for payload, kind in f["typed"]:
            fact = fact_from_payload(payload)
            assert type(fact) is CreatureSpeedFact and fact_payload(fact) == payload
            assert not fact_invariant_violations(fact), (key, payload)
            assert fact not in added[key], (key, payload)
            added[key].append(fact)
            claims.append(
                ProvenanceClaim(
                    ProvenanceTargetKind.FACT,
                    fact_target_key(*key, fact, ""),
                    span_of[kind],
                    ProvenanceRole.CONTEXTUAL,
                )
            )
        for sid in span_of.values():
            rules[unit_of_leaf[spans[sid].leaf_id]].append(
                ExpectedRule(
                    record_key=key[0],
                    component_key=key[1],
                    fact_family=CreatureSpeedFact.FAMILY.value,
                    source_span_ids=(sid,),
                )
            )
        chosen_by_row[f"{key[0]}/{key[1]}"] = span_of
    components = []
    for comp in rep.components:
        key = (comp.record_key, comp.semantic_key)
        if key in added:
            # A creature profile: everything kept, its speed facts appended.
            assert comp.handling is ComponentHandling.MIXED, key
            assert any(type(x) is CreatureSizeFact for x in comp.facts), key
            assert not any(type(x) is CreatureSpeedFact for x in comp.all_facts()), key
            comp = dataclasses.replace(comp, facts=(*comp.facts, *added[key]))
        components.append(comp)
    changed = [
        (a, b) for a, b in zip(rep.components, components, strict=True) if a != b
    ]
    assert len(changed) == len(facts) == len(added), (batch, len(changed))
    for was, now in changed:
        n = len(was.facts)
        assert now.facts[:n] == was.facts
        assert dataclasses.replace(now, facts=was.facts) == was
        assert all(type(x) is CreatureSpeedFact for x in now.facts[n:])
    assert len(set(claims)) == len(claims) and not set(claims) & set(rep.provenance)
    units = tuple(
        dataclasses.replace(
            u, expected_rules=(*u.expected_rules, *rules.get(u.unit_id, ()))
        )
        for u in p.proposed_review_units
    )
    assert all(len(set(u.expected_rules)) == len(u.expected_rules) for u in units)
    new = dataclasses.replace(
        p,
        proposed_representation=dataclasses.replace(
            rep, components=tuple(components), provenance=(*rep.provenance, *claims)
        ),
        proposed_review_units=units,
        proposal_origin=ORIGIN.format(batch=batch, identity=identity),
        schema_version=SCHEMA_23_VERSION,
        schema_hash=SCHEMA_23_HASH,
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
    return (
        p,
        new,
        {
            "accepted_proposal_identity": identity,
            "accepted_rendered_sha256": ACCEPTED[batch][1],
            "accepted_from_schema": p.schema_version,
            "components_touched": len(added),
            "facts_added": sum(len(v) for v in added.values()),
            "claims_added": len(claims),
            "expected_rules_added": sum(len(v) for v in rules.values()),
            "claimed_span": chosen_by_row,
            "sibling_spans": siblings,
        },
    )


def build(
    base: AcceptedInputs, paths: dict[str, Path]
) -> dict[str, tuple[MechanicalProposal, MechanicalProposal, dict[str, Any]]]:
    facts = rows()
    leaves = c.leaf_texts()
    inventory = json.loads(INVENTORY.read_bytes())
    assert inventory["typed_facts"] == FACTS and inventory["held"] == 0
    touched = inventory["touched_batches"]
    by_batch: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    span_batch = {r.span_id: r.batch_id for r in base.acceptances}
    claimed: dict[tuple[str, str], set[str]] = collections.defaultdict(set)
    for cl in base.oracle.representation.provenance:
        if cl.target_kind is ProvenanceTargetKind.FACT:
            claimed[(cl.target_key[0], cl.target_key[1])].add(cl.span_id)
    for f in facts:
        (batch,) = {
            span_batch[s] for s in claimed[(f["record_key"], f["component_key"])]
        }
        assert batch == f["batch"], f["record_key"]
        by_batch[f["batch"]].append(f)
    out = {}
    for batch, fs in by_batch.items():
        (anchor,) = [a for a in base.schema_anchors if a.batch_id == batch]
        assert anchor.proposal_identity is not None, batch
        out[batch] = build_one(
            batch, paths[batch], anchor.proposal_identity, fs, leaves
        )
        assert out[batch][2]["facts_added"] == touched[batch]["facts"], batch
        assert out[batch][2]["components_touched"] == touched[batch]["components"]
    assert set(out) == set(touched) == set(ACCEPTED)
    assert sum(v[2]["facts_added"] for v in out.values()) == FACTS
    assert sum(v[2]["components_touched"] for v in out.values()) == PROFILES
    assert sum(v[2]["expected_rules_added"] for v in out.values()) == RULES
    shifted = {k: v for x in out.values() for k, v in x[2]["sibling_spans"].items()}
    assert set(shifted) == {"/".join(k) for k in SIBLING_SPANS}
    assert sum(v["facts"] for v in shifted.values()) == 16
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
    """*raw* components with their facts in the assembled counterpart's order.

    Only fact order moves, and only when the counterpart holds exactly the same
    facts (compared by ``fact_key`` as a multiset) and every other field is
    equal; a component that differs in any content keeps its raw form, so the
    delta comparison still fails on it. Options and every nested order stay
    exactly as stated.
    """
    by_key = {(c.record_key, c.semantic_key): c for c in assembled}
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


def preserved(
    base: AcceptedInputs, data: bytes, built: dict[str, Any], preview: AcceptedInputs
) -> dict[str, Any]:
    """The C9 builder's preservation proofs, at 22 -> 23."""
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
    out["acceptance.schema_anchors.order_is_untouched_then_touched_in_c9_order"] = (
        p_anchor
        == [b for b in g_anchor if b not in touched]
        + [b for b in g_anchor if b in touched]
    )
    out["acceptance.batch_set_unchanged"] = sorted(g_anchor) == sorted(p_anchor)
    (lift,) = P["acceptance"]["lifts"][len(G["acceptance"]["lifts"]) :]
    out["lifts.prefix_unchanged"] = (
        P["acceptance"]["lifts"][:-1] == G["acceptance"]["lifts"]
    )
    out["lifts.added_exactly_22_to_23"] = (
        lift["lift_id"] == LIFT_ID
        and (lift["from_version"], lift["from_hash"])
        == (SCHEMA_22_VERSION, SCHEMA_22_HASH)
        and (lift["to_version"], lift["to_hash"]) == (SCHEMA_23_VERSION, SCHEMA_23_HASH)
    )
    out["representation_schema.was_22_now_23"] = G["representation_schema"] == {
        "version": SCHEMA_22_VERSION,
        "hash": SCHEMA_22_HASH,
    } and P["representation_schema"] == {
        "version": SCHEMA_23_VERSION,
        "hash": SCHEMA_23_HASH,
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
    added_rules = 0
    only_rules = gu.keys() == pu.keys()
    for uid in gu:
        a, b = dict(gu[uid]), dict(pu.get(uid, {}))
        ra, rb = a.pop("expected_rules", []), b.pop("expected_rules", [])
        only_rules &= a == b and all(r in rb for r in ra)
        only_rules &= all(
            r["fact_family"] == "creature_speed" for r in rb if r not in ra
        )
        added_rules += len(rb) - len(ra)
    out["review_units.touched_changed_only_by_added_speed_rules"] = only_rules
    out["review_units.expected_rules_added"] = added_rules
    fact_records = {
        k.split("/")[0] for v in built.values() for k in v[2]["claimed_span"]
    }
    gob = {o["record_key"]: o for o in G["obligations"]}
    pob = {o["record_key"]: o for o in P["obligations"]}
    out["obligations.changed_only_on_fact_records"] = (
        gob.keys() == pob.keys()
        and {k for k in gob if gob[k] != pob[k]} <= fact_records
    )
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
            # Raw proposal components carry construction order; the oracle's
            # carry the assembly's canonical fact order. Compare like with like.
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
    out["components.changed_are_exactly_the_candidate_profiles"] = moved == {
        tuple(k.split("/")) for v in built.values() for k in v[2]["claimed_span"]
    }
    # Assembled components are canonical, so the added facts need not be last:
    # select them semantically and compare the rest in their canonical order.
    out["components.changed_only_by_added_speed_facts"] = all(
        CreatureSpeedFact not in [type(f) for f in gc[k].all_facts()]
        and [f for f in pc[k].facts if type(f) is not CreatureSpeedFact]
        == list(gc[k].facts)
        and dataclasses.replace(pc[k], facts=gc[k].facts) == gc[k]
        for k in moved
    )
    out["components.speed_facts_added"] = sum(
        [type(f) for f in pc[k].facts].count(CreatureSpeedFact) for k in moved
    )
    # One expected rule covers every speed read from a line, so it cannot see
    # one fact dropped from a shared line. This does: each touched component's
    # speed facts are exactly its c10.json facts (row facts + shape_shift facts).
    want = {
        (r["record_key"], r["component_key"]): sorted(
            json.dumps(p, sort_keys=True) for p, _ in r["typed"]
        )
        for r in rows()
    }

    def got(comp: Any) -> list[str]:
        return sorted(
            json.dumps(fact_payload(f), sort_keys=True)
            for f in comp.all_facts()
            if type(f) is CreatureSpeedFact
        )

    out["components.speed_facts_equal_c10_json_per_component"] = (
        want.keys() == moved and all(got(pc[k]) == want[k] for k in want)
    )
    out["components.speed_facts_compared_to_c10_json"] = sum(map(len, want.values()))
    # Control: the Goblin Warrior less one speed no longer equals its row.
    goblin = pc[GOBLIN]
    lost = next(f for f in goblin.facts if type(f) is CreatureSpeedFact)
    out["components.one_dropped_speed_fact_is_detected"] = (
        got(
            dataclasses.replace(
                goblin, facts=tuple(f for f in goblin.facts if f is not lost)
            )
        )
        != want[GOBLIN]
    )
    out["components.speed_facts_before"] = sum(
        type(f) is CreatureSpeedFact for x in gr.components for f in x.all_facts()
    )
    out["components.handling_changes"] = sorted(
        f"{k[0]}/{k[1]}" for k in moved if gc[k].handling != pc[k].handling
    )
    gone = set(gr.provenance) - set(pr.provenance)
    came = set(pr.provenance) - set(gr.provenance)
    out["provenance.removed"] = len(gone)
    out["provenance.added"] = len(came)
    speed_keys = {
        fact_target_key(*k, f, "")
        for k in moved
        for f in pc[k].facts
        if type(f) is CreatureSpeedFact
    }
    out["provenance.added_are_one_contextual_fact_claim_per_speed_fact"] = (
        all(
            cl.target_kind is ProvenanceTargetKind.FACT
            and cl.role is ProvenanceRole.CONTEXTUAL
            for cl in came
        )
        and sorted(cl.target_key for cl in came) == sorted(speed_keys)
        and len(speed_keys) == out["components.speed_facts_added"]
    )
    for f in ("records", "prose_bindings", "relationships", "references"):
        out[f"representation.{f}.identical_set"] = set(getattr(gr, f)) == set(
            getattr(pr, f)
        )
    # The four sibling components whose span the Shape-Shift speeds cite:
    # facts, bindings and claims unchanged; the span gains only those claims.
    shifted = {k: v for x in built.values() for k, v in x[2]["sibling_spans"].items()}
    sib: dict[str, Any] = {}
    for profile, info in sorted(shifted.items()):
        key = tuple(info["sibling_component"].split("/"))
        sid = info["span"]

        def of(rep: Any, key: tuple[str, ...] = key) -> tuple[Any, ...]:
            return (
                [x for x in rep.components if (x.record_key, x.semantic_key) == key],
                {
                    x
                    for x in rep.prose_bindings
                    if (x.record_key, x.component_key) == key
                },
                {x for x in rep.provenance if tuple(x.target_key[:2]) == key},
            )

        (gcomp, gbind, gclaim), (pcomp, pbind, pclaim) = of(gr), of(pr)
        on_before = {x for x in gr.provenance if x.span_id == sid}
        on_after = {x for x in pr.provenance if x.span_id == sid}
        new_on = on_after - on_before
        sib[profile] = {
            "sibling_component": info["sibling_component"],
            "span": sid,
            "component_and_facts_identical": len(gcomp) == 1 and gcomp == pcomp,
            "bindings_identical": bool(gbind) and gbind == pbind,
            "claims_identical": bool(gclaim) and gclaim == pclaim,
            "span_keeps_every_prior_claim": on_before <= on_after,
            "span_gains_only_the_profile_speed_claims": len(new_on) == info["facts"]
            and all(
                cl.role is ProvenanceRole.CONTEXTUAL
                and "/".join(cl.target_key[:2]) == profile
                and cl.target_key in speed_keys
                for cl in new_on
            ),
            "span_primary_claims": sorted(
                "/".join(x.target_key[:2])
                for x in on_after
                if x.role is ProvenanceRole.PRIMARY
            ),
        }
    out["sibling_components"] = sib
    out["sibling_components.unchanged"] = len(sib) == 4 and all(
        all(v for v in s.values() if isinstance(v, bool))
        and s["span_primary_claims"] == [s["sibling_component"]]
        for s in sib.values()
    )
    return out


GOBLIN = ("monsters.goblins.goblin_warrior", "goblin_warrior")
IMP = ("monsters.imp.imp", "imp")


def _is_speed(f: Any) -> bool:
    return type(f) is CreatureSpeedFact


def _profile_with(rep: Any, pred: Any) -> tuple[str, str]:
    """The first profile (by key) holding a speed fact satisfying *pred*."""
    return min(
        (x.record_key, x.semantic_key)
        for x in rep.components
        if any(_is_speed(f) and pred(f) for f in x.facts)
    )


def _edit_facts(rep: Any, key: tuple[str, str], fn: Any) -> Any:
    """*rep* with component *key*'s facts replaced by ``fn(facts)``."""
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


def _swap_first(pred: Any, change: Any) -> Any:
    """A facts editor: the first speed fact satisfying *pred* becomes
    ``change(fact)``'s facts, in its place."""

    def fn(facts: tuple[Any, ...]) -> tuple[Any, ...]:
        i = next(i for i, f in enumerate(facts) if _is_speed(f) and pred(f))
        return (*facts[:i], *change(facts[i]), *facts[i + 1 :])

    return fn


def _onto_non_creature(rep: Any) -> Any:
    """Copy the Goblin's walking Speed onto a weapon component."""
    profile = next(
        x for x in rep.components if (x.record_key, x.semantic_key) == GOBLIN
    )
    speed = next(f for f in profile.facts if _is_speed(f))
    target = next(
        x
        for x in rep.components
        if x.record_key.startswith("equipment.weapons.")
        and x.handling is ComponentHandling.MIXED
    )
    return _edit_facts(
        rep, (target.record_key, target.semantic_key), lambda facts: (*facts, speed)
    )


def _shape_shift_primary(rep: Any) -> Any:
    """Claim one of the imp's Shape-Shift speeds PRIMARY on the sibling's span."""
    sid = SIBLING_SPANS[IMP][1]
    at = min(
        i
        for i, cl in enumerate(rep.provenance)
        if cl.span_id == sid
        and cl.target_kind is ProvenanceTargetKind.FACT
        and tuple(cl.target_key[:2]) == IMP
    )
    claims = list(rep.provenance)
    assert claims[at].role is ProvenanceRole.CONTEXTUAL
    claims[at] = dataclasses.replace(claims[at], role=ProvenanceRole.PRIMARY)
    return dataclasses.replace(rep, provenance=tuple(claims))


def _plain(f: Any) -> bool:
    return (
        f.form is None
        and f.variant is None
        and f.minimum_spell_level is None
        and not f.gamemaster_choice
    )


def _walk(f: Any) -> bool:
    return bool(f.mode is MovementMode.WALK and _plain(f))


#: Malformed variants of the preview: name -> (editor of the representation,
#: substring of the finding that refuses it).
MALFORMED: dict[str, tuple[Any, str]] = {
    # The claim made for the printed figure no longer names a declared fact.
    "changed_speed_figure": (
        lambda rep: _edit_facts(
            rep,
            GOBLIN,
            _swap_first(_walk, lambda f: (dataclasses.replace(f, feet=f.feet + 5),)),
        ),
        "claim for an undeclared element",
    ),
    "hover_on_a_walking_speed": (
        lambda rep: _edit_facts(
            rep,
            GOBLIN,
            _swap_first(_walk, lambda f: (dataclasses.replace(f, hover=True),)),
        ),
        "carries hover",
    ),
    "two_conditions_variant_and_spell_level": (
        lambda rep: _edit_facts(
            rep,
            _profile_with(rep, lambda f: f.variant is not None),
            _swap_first(
                lambda f: f.variant is not None,
                lambda f: (dataclasses.replace(f, minimum_spell_level=4),),
            ),
        ),
        "at most one of",
    ),
    "same_mode_twice_in_one_form": (
        lambda rep: _edit_facts(
            rep,
            _profile_with(rep, lambda f: f.form is not None),
            _swap_first(
                lambda f: f.form is not None,
                lambda f: (f, dataclasses.replace(f, feet=f.feet + 5)),
            ),
        ),
        "twice in one scope",
    ),
    "gamemaster_choice_of_one_speed": (
        lambda rep: _edit_facts(
            rep,
            _profile_with(rep, lambda f: f.gamemaster_choice),
            _swap_first(lambda f: f.gamemaster_choice, lambda f: ()),
        ),
        "offers at least two",
    ),
    "speed_on_a_non_creature_component": (
        _onto_non_creature,
        "only on a creature profile",
    ),
    "shape_shift_speed_claimed_primary_on_the_sibling_span": (
        _shape_shift_primary,
        "conflicting primary claims",
    ),
}


def schema_22_refusals(rep: Any) -> dict[str, Any]:
    """A schema-22 declaration carrying a schema-23 field is refused: by the
    field registry for every special speed in the preview, and for the whole
    preview representation declared at the schema-22 pair."""
    special = [
        f
        for x in rep.components
        for f in x.facts
        if _is_speed(f) and (f.hover or not _plain(f))
    ]
    hover = next(f for f in special if f.hover)
    whole = schema_binding_violations(rep, (SCHEMA_22_VERSION, SCHEMA_22_HASH))
    return {
        "special_speed_facts": len(special),
        "hover_facts": sum(f.hover for f in special),
        "hover_fact_refused_under_22": list(
            post_schema_3_violations(hover, SCHEMA_22_VERSION)
        )[:3],
        "every_special_fact_refused_under_22": all(
            post_schema_3_violations(f, SCHEMA_22_VERSION) for f in special
        ),
        "every_special_fact_admitted_under_23": not any(
            post_schema_3_violations(f, SCHEMA_23_VERSION) for f in special
        ),
        "preview_declared_at_22_violations": len(whole),
        "preview_declared_at_22_first": whole[:2],
        "preview_declared_at_23_violations": len(
            schema_binding_violations(rep, (SCHEMA_23_VERSION, SCHEMA_23_HASH))
        ),
    }


def native(
    inputs: AcceptedInputs, other: AcceptedInputs, paths: dict[str, Path]
) -> dict[str, Any]:
    del paths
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
                out["schema_22_declaration"] = schema_22_refusals(
                    candidate.representation
                )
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
    """Why schema 23 cannot land before a recorded C10 successor: evidence."""
    from afterworlds.models.rules_package import RulesPackageBinding
    from afterworlds.pipeline.rpg.capability import (
        CERTIFIED_RELEASE,
        MANIFEST,
        AdjudicationRefusal,
        CapabilityStatus,
        certify,
    )
    from afterworlds.services.dnd5e_state.authority import AuthorityIndex
    from afterworlds.services.rules_authority.application import apply_override_set
    from afterworlds.services.rules_authority.override_set import (
        EMPTY_OVERRIDE_SET_UUID,
        EffectiveOverrideSet,
    )

    package, release = str(CERTIFIED_RELEASE[0]), CERTIFIED_RELEASE[1]
    selected = committed_inputs_for(package, release)
    assert selected is not None
    out: dict[str, Any] = {
        "production_selection_is_still_c9_at_schema_22": selected.oracle.schema_version
        == SCHEMA_22_VERSION
        and selected.oracle.schema_hash == SCHEMA_22_HASH
        and oracle_identity(selected.oracle)
        == oracle_identity(load_accepted_inputs(SUCCESSOR).oracle),
        "preview_not_in_committed_oracles": not PREVIEW.resolve().is_relative_to(
            COMMITTED_ORACLE_DIR.resolve()
        ),
    }
    candidate = candidate_from_accepted_inputs(selected)
    out["c9_declares_schema_22_under_a_schema_23_build"] = (
        candidate.schema_version == SCHEMA_22_VERSION
    )
    for tag, cand in (
        ("c9_as_committed", candidate),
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
    return out


#: The 14 executable operations the C9 packet certified
#: (``issue-15b-c9-native/reports/c9-packet.json``, carried_sequencing).
C9_OPERATIONS = (
    "begin_turn",
    "creature_attack",
    "creature_save_effect",
    "creature_species",
    "death_saving_throw",
    "difficulty_check",
    "end_turn",
    "fixed_dc_check",
    "initiative",
    "knockout_recovery",
    "stabilize",
    "stable_recovery",
    "tool_check",
    "weapon_attack",
)
assert len(C9_OPERATIONS) == 14

#: The bytes the construction (--twice) wrote, pinned for --verify-existing.
CONSTRUCTED: dict[str, str] = {
    "srd-5-2-1-corpus-8781d4e0-a3b-c10-PREVIEW.json": "b8dd7a3a51b8e22dcb78da3e1b265f03c87caff3b9a262c190f84ae7fdcf36b7",  # noqa: E501  # pragma: allowlist secret
    "animals-C10-PROPOSAL.json": "c9e9c90b65b50914d1c59706aa06d694bef7484fa32f02440bb9bb4a8ea6b665",  # noqa: E501  # pragma: allowlist secret
    "magic-items-C10-PROPOSAL.json": "0d1e5df71af2f954556acb20a552b7b0fd3b64299db86a9e1d0aea8c283568c3",  # noqa: E501  # pragma: allowlist secret
    "monsters-C10-PROPOSAL.json": "4aa791847cb33d9909d9b558c37c6157199e6ff0c74fdec4814a18eaa3fa04c6",  # noqa: E501  # pragma: allowlist secret
    "spell-descriptions-C10-PROPOSAL.json": "bfca393667f054dc30594c7a58a7da919f58295ae09ab575b6e78f1e163d3019",  # noqa: E501  # pragma: allowlist secret
}


#: The --verify-existing run whose native and sequencing results
#: --finish-report carries, and its report.
VERIFIED: dict[str, str] = {
    "report": "reports/c10-verification.json",
    "report_sha256": "dfc7bca088fff67cf92bc7ad8bbd2192f815f2547dcf2ba294eb662856e3bbb1",  # noqa: E501  # pragma: allowlist secret
    "builder_sha256": "e3e36b904297828045019a6f90920218f448b8cbcc15ba7952e1d748ec57e2b8",  # noqa: E501  # pragma: allowlist secret
}
#: Source-segment digests of everything the carried results depend on, taken
#: from the builder that ran --verify-existing: producer, pins, malformed
#: variants, native and sequencing proofs. --finish-report refuses if any moved.
CARRIED_CODE: dict[str, str] = {
    "SCRIPT_PINS": "974ae8f99c9dfc1476f5b5349b78cfeb881746e8047ea51354afff8752151165",  # noqa: E501  # pragma: allowlist secret
    "PINS": "08d943d5ecbcc7f46289aab7d212cd405177f27a0ada6ad567ad9fc353cf2b43",  # noqa: E501  # pragma: allowlist secret
    "ACCEPTED": "32bb89b701d01bd60c84949ab0eea813140cdf3d576d102cc0ee91535f13c192",  # noqa: E501  # pragma: allowlist secret
    "SIBLING_SPANS": "df5943abb872c9493fe6cc8e5c7f720f46eace59abcfb5f19b26ea2fcd519902",  # noqa: E501  # pragma: allowlist secret
    "private_inputs": "10b4ae51d82334e502bbf38235c1e4522754688aae72a5c7b30b5937f9546b04",  # noqa: E501  # pragma: allowlist secret
    "rows": "9b31f3280c2cb0bdbde08a2562ae08c63289be65c063659b97b0c4b65230efa0",  # noqa: E501  # pragma: allowlist secret
    "build_one": "fad103bb070886d25d488d6334b46d9321c97972937fb3a498d1d58dd4efff84",  # noqa: E501  # pragma: allowlist secret
    "build": "a4154ef286fa6982bdcee2b19c26b87feedf67ab4dc638eae0f44120d492c3a2",  # noqa: E501  # pragma: allowlist secret
    "chain": "d1a7077d51af0ce6fd4bb5960344385a1ad84af164d929ecee1983ec3ac1c79b",  # noqa: E501  # pragma: allowlist secret
    "_is_speed": "1fee95aa700ddeabd343b376ca349506017fa661bbf6a6c1858defa777152ba8",  # noqa: E501  # pragma: allowlist secret
    "_profile_with": "6c916097f81fa94de011683423f027918e3a003ade3a06795694d09140ae87ed",  # noqa: E501  # pragma: allowlist secret
    "_edit_facts": "48e189acd32764bdcb35d932b433cecf6baf88d0d34962bd79dbefed4e50d474",  # noqa: E501  # pragma: allowlist secret
    "_swap_first": "9734241a71782c148d4f3ec827036f34c02d10cda9bafa1e9bf74b808cc9d08a",  # noqa: E501  # pragma: allowlist secret
    "_onto_non_creature": "50dece78823c6bcbcb3674cfdd215d2df280a6aa050f047e1e323a5bd1d5e521",  # noqa: E501  # pragma: allowlist secret
    "_shape_shift_primary": "3b08cfe4eb420e669d0c55fb91a73cbde4ac0eca2c0a99c8ea1181da18f4125a",  # noqa: E501  # pragma: allowlist secret
    "_plain": "0e3b775958ef88f8d825b9b5d1cdf80e938dcd49b0aad2cbe6dcafcea811af77",  # noqa: E501  # pragma: allowlist secret
    "_walk": "a4b51e777ba4f48f087bb213cb22f93bdc8c8d4b066d8f1ae6ae235d2958193e",  # noqa: E501  # pragma: allowlist secret
    "MALFORMED": "c9a34ad78f59ad652ea63cb37ccf80c5354143ffe602816658c837cc137b450f",  # noqa: E501  # pragma: allowlist secret
    "schema_22_refusals": "3d3fd6bc8ba4381e06503c85bbe508c9fc3e2065380bc92bfbf22937e0ebf952",  # noqa: E501  # pragma: allowlist secret
    "native": "1cb2eda7f43569ce03d943725c68ae5a01c289de33f49c17aa9367c606c5ec3d",  # noqa: E501  # pragma: allowlist secret
    "sequencing": "be8fb13e017f1278822c71eb0f4efdab6a820817e48c01fbeb5b82440cb0007b",  # noqa: E501  # pragma: allowlist secret
    "CONSTRUCTED": "44d5e143108570df15e048d8e162b3ba0418d2982826e4272efd4018e5c50453",  # noqa: E501  # pragma: allowlist secret
}
CARRIED_NAMES = [
    "PINS",
    "SCRIPT_PINS",
    "ACCEPTED",
    "SIBLING_SPANS",
    "CONSTRUCTED",
    "private_inputs",
    "rows",
    "build_one",
    "build",
    "chain",
    "_is_speed",
    "_profile_with",
    "_edit_facts",
    "_swap_first",
    "_onto_non_creature",
    "_shape_shift_primary",
    "_plain",
    "_walk",
    "MALFORMED",
    "schema_22_refusals",
    "native",
    "sequencing",
]


def segment_digests(names: list[str]) -> dict[str, str]:
    """SHA-256 of each named top-level definition's source in this file."""
    import ast

    src = Path(__file__).read_text("utf-8").replace("\r\n", "\n")
    out = {}
    for node in ast.parse(src).body:
        target = node.targets[0] if isinstance(node, ast.Assign) else None
        name = getattr(node, "name", None) or (
            target.id if isinstance(target, ast.Name) else None
        )
        if name is None and isinstance(node, ast.AnnAssign):
            name = getattr(node.target, "id", None)
        if name in names:
            seg = ast.get_source_segment(src, node) or ""
            out[name] = sha(seg.encode("utf-8"))
    return out


def alignment_controls(
    built: dict[str, Any], preview: AcceptedInputs
) -> tuple[dict[str, Any], dict[str, Any]]:
    """The counterexample and negative controls for ``aligned_components``."""
    raw = next(
        c
        for c in built["monsters"][1].proposed_representation.components
        if (c.record_key, c.semantic_key) == GOBLIN
    )
    pr = preview.oracle.representation.components
    (asm,) = [c for c in pr if (c.record_key, c.semantic_key) == GOBLIN]
    out: dict[str, Any] = {
        "goblin_raw_fact_order": [type(f).__name__ for f in raw.facts],
        "goblin_assembled_fact_order": [type(f).__name__ for f in asm.facts],
        "goblin_raw_equals_assembled": raw == asm,
        "goblin_same_fact_multiset": sorted(map(fact_key, raw.facts))
        == sorted(map(fact_key, asm.facts)),
        "goblin_aligned_equals_assembled": aligned_components({raw}, pr) == {asm},
    }
    size_at = next(i for i, f in enumerate(raw.facts) if type(f) is CreatureSizeFact)
    other = next(x for x in CreatureSize if x not in raw.facts[size_at].sizes)
    changed_fact = dataclasses.replace(
        raw,
        facts=(
            *raw.facts[:size_at],
            CreatureSizeFact(sizes=(other,)),
            *raw.facts[size_at + 1 :],
        ),
    )
    changed_field = dataclasses.replace(raw, handling=ComponentHandling.STRUCTURED)
    out["negative_non_speed_fact_change_not_aligned"] = aligned_components(
        {changed_fact}, pr
    ) == {changed_fact}
    out["negative_field_change_not_aligned"] = aligned_components(
        {changed_field}, pr
    ) == {changed_field}
    # The delta proof itself fails when one built component carries a real
    # change: swap the perturbed Goblin into the built monsters proposal.
    p = built["monsters"][1]
    bad_rep = dataclasses.replace(
        p.proposed_representation,
        components=tuple(
            changed_fact if c is raw else c
            for c in p.proposed_representation.components
        ),
    )
    bad = dict(built)
    bad["monsters"] = (
        built["monsters"][0],
        dataclasses.replace(p, proposed_representation=bad_rep),
        built["monsters"][2],
    )
    return out, bad


def invariant_findings(candidate_rep: Any) -> dict[str, list[str]]:
    """Each fact-invariant variant's own invariant finding, read directly from
    the edited fact rather than through the candidate validator."""
    out = {}
    for name in ("hover_on_a_walking_speed", "two_conditions_variant_and_spell_level"):
        edited = MALFORMED[name][0](candidate_rep)
        before = {(x.record_key, x.semantic_key): x for x in candidate_rep.components}
        (comp,) = [
            x for x in edited.components if x != before[(x.record_key, x.semantic_key)]
        ]
        out[name] = [
            v for f in comp.facts if _is_speed(f) for v in fact_invariant_violations(f)
        ]
    return out


def counts(rep: Any) -> dict[str, Any]:
    """Speeds in the preview by mode and by schema-23 field."""
    speeds = [f for x in rep.components for f in x.all_facts() if _is_speed(f)]
    return {
        "speed_facts": len(speeds),
        "profiles": sum(any(_is_speed(f) for f in x.facts) for x in rep.components),
        "by_mode": dict(
            sorted(collections.Counter(f.mode.value for f in speeds).items())
        ),
        "by_schema_23_field": {
            "hover": sum(f.hover for f in speeds),
            "form": sum(f.form is not None for f in speeds),
            "variant": sum(f.variant is not None for f in speeds),
            "minimum_spell_level": sum(
                f.minimum_spell_level is not None for f in speeds
            ),
            "gamemaster_choice": sum(f.gamemaster_choice for f in speeds),
        },
        "special_speeds": sum(f.hover or not _plain(f) for f in speeds),
    }


def assert_preserved(pres: dict[str, Any]) -> None:
    assert all(v is True for v in pres.values() if isinstance(v, bool)), {
        k: v for k, v in pres.items() if v is not True and isinstance(v, bool)
    }
    assert pres["components.changed"] == PROFILES
    assert pres["components.speed_facts_added"] == FACTS
    assert pres["components.speed_facts_compared_to_c10_json"] == FACTS
    assert pres["components.speed_facts_before"] == 0
    assert pres["provenance.added"] == FACTS and pres["provenance.removed"] == 0
    assert not pres["components.handling_changes"]
    assert pres["review_units.expected_rules_added"] == RULES


def assert_native(nat: dict[str, Any], seq: dict[str, Any]) -> None:
    assert not nat["validate_candidate_findings"], nat["validate_candidate_findings"][
        :5
    ]
    assert set(nat["malformed_variants_refused"]) == set(MALFORMED)
    assert all(nat["malformed_variants_refused"].values()), nat[
        "malformed_variants_all_findings"
    ]
    s22 = nat["schema_22_declaration"]
    assert s22["hover_fact_refused_under_22"] and s22["hover_facts"] == 18
    assert s22["every_special_fact_refused_under_22"]
    assert s22["every_special_fact_admitted_under_23"]
    assert s22["preview_declared_at_22_violations"] > 0
    assert s22["preview_declared_at_23_violations"] == 0
    assert nat["own_gate_passed"] and nat["successor_refused_against_preview"]
    assert nat["preview_refused_against_successor"]
    assert nat["preview_reconstruction_clean"]
    assert nat["successor_lifted_reconstruction_clean"]
    assert seq["production_selection_is_still_c9_at_schema_22"]
    assert seq["preview_not_in_committed_oracles"]
    assert seq["c9_declares_schema_22_under_a_schema_23_build"]
    on_c9 = seq["c9_as_committed"]
    assert on_c9["equals_certified_release"]
    # The 14 operations the C9 packet certified still certify on C9.
    assert all(on_c9["certify"][op] == "certified" for op in C9_OPERATIONS), on_c9
    # So does every operation added since. The one exception is not a schema
    # effect: the generic contest needs the Owner-adopted S1 component
    # (capability.CONTEST_COMPONENT), which this empty-override check omits.
    assert {k: v for k, v in on_c9["certify"].items() if v != "certified"} == {
        "contest": "missing_authority"
    }, on_c9["certify"]
    on_preview = seq["preview"]
    assert not on_preview["equals_certified_release"]
    assert set(on_preview["certify"]) == set(on_c9["certify"])
    assert set(on_preview["certify"].values()) == {"incompatible_certification"}


def finish_report(args: Any) -> None:
    """Carry the --verify-existing native and sequencing results under
    code-identity guards, recompute the preservation proof and its controls,
    and complete the packet report."""
    t0 = time.monotonic()
    current = segment_digests(CARRIED_NAMES)
    assert current == CARRIED_CODE, {
        k: (CARRIED_CODE.get(k), v)
        for k, v in current.items()
        if CARRIED_CODE.get(k) != v
    }
    old_bytes = (HERE / VERIFIED["report"]).read_bytes()
    assert sha(old_bytes) == VERIFIED["report_sha256"], "carried report changed"
    old = json.loads(old_bytes)
    assert old["builder_sha256"] == VERIFIED["builder_sha256"]
    for path, digest in PINS.items():
        assert sha(path.read_bytes()) == digest, path
    assert {p.relative_to(REPO).as_posix(): d for p, d in PINS.items()} == old["pins"]
    paths = private_inputs(args.inputs)
    base = load_accepted_inputs(SUCCESSOR)
    built = build(base, paths)
    rendered = {b: render(v[1]).encode("utf-8") for b, v in built.items()}
    on_disk = {n: (PREVIEW.parent / n).read_bytes() for n in CONSTRUCTED}
    assert {n: sha(b) for n, b in on_disk.items()} == CONSTRUCTED, "constructed"
    assert all(on_disk[f"{b}-C10-PROPOSAL.json"] == t for b, t in rendered.items())
    data = on_disk[PREVIEW.name]
    back = load_accepted_inputs(PREVIEW)
    assert serialize_accepted_inputs(back) == data
    assert old["preview_sha256"] == sha(data)
    pres = preserved(base, data, built, back)
    controls, bad = alignment_controls(built, back)
    controls["negative_delta_with_real_change_fails"] = (
        preserved(base, data, bad, back)[
            "representation.components.delta_is_the_proposal_delta"
        ]
        is False
    )
    rep = candidate_from_accepted_inputs(back).representation
    direct = invariant_findings(rep)
    report = {
        "label": "SIMULATION - review-only native preview; not an Owner acceptance",
        "builder_sha256": sha(Path(__file__).read_bytes()),
        "mode": "finish-report: preservation recomputed; native and sequencing carried",
        "constructed_sha256": CONSTRUCTED,
        "carried_from": {**VERIFIED, "code_segments_unchanged": CARRIED_CODE},
        "carried_native": old["native"],
        "carried_sequencing": old["sequencing"],
        "carried_successor_lift": old["successor_lift"],
        "carried_run": old["run"],
        "carried_preservation_equals_recomputed": old["preservation"] == pres,
        "preservation": pres,
        "alignment_controls": controls,
        "invariant_findings_direct": direct,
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
    (HERE / "reports/c10-packet.json").write_text(
        json.dumps(report, indent=1, sort_keys=True) + "\n", "utf-8", newline="\n"
    )
    print(json.dumps({"controls": controls, "direct": direct}, indent=1))
    assert_preserved(pres)
    assert report["carried_preservation_equals_recomputed"]
    assert controls["goblin_raw_equals_assembled"] is False
    assert all(
        controls[k]
        for k in (
            "goblin_same_fact_multiset",
            "goblin_aligned_equals_assembled",
            "negative_non_speed_fact_change_not_aligned",
            "negative_field_change_not_aligned",
            "negative_delta_with_real_change_fails",
        )
    ), controls
    assert all(direct.values()), direct
    inventory = json.loads(INVENTORY.read_bytes())
    assert report["counts"]["by_mode"] == inventory["typed_by_mode"]
    assert (
        report["counts"]["by_schema_23_field"]
        == inventory["typed_with_schema_23_field"]
    )
    assert report["counts"]["speed_facts"] == FACTS
    assert_native(old["native"], old["sequencing"])
    lift = old["successor_lift"]
    assert lift["representation_unchanged"] and lift["lift_ids"] == [LIFT_ID]
    assert lift["verify_lift"]["lift_id"] == LIFT_ID
    print("PACKET PROOFS PASSED", report["seconds"], "s")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--twice", action="store_true")
    parser.add_argument("--dry", action="store_true")
    parser.add_argument(
        "--verify-existing",
        action="store_true",
        help="do not chain or write the preview: read the pinned constructed "
        "bytes, re-derive the proposals (no acceptance chain) and prove they "
        "render identically, then run the preservation, native and sequencing "
        "proofs",
    )
    parser.add_argument(
        "--finish-report",
        action="store_true",
        help="carry the --verify-existing native/sequencing results under "
        "code-identity guards, recompute the preservation proof and write the "
        "packet report",
    )
    args = parser.parse_args()
    if args.finish_report:
        finish_report(args)
        return
    started = datetime.datetime.now(datetime.UTC)
    t0 = time.monotonic()
    for path, digest in PINS.items():
        assert sha(path.read_bytes()) == digest, path
    paths = private_inputs(args.inputs)
    base = load_accepted_inputs(SUCCESSOR)
    built = build(base, paths)
    if args.dry:
        print(
            json.dumps(
                {
                    b: {k: v for k, v in x[2].items() if k != "claimed_span"}
                    for b, x in built.items()
                },
                indent=1,
            )
        )
        return
    rendered = {b: render(v[1]).encode("utf-8") for b, v in built.items()}
    reused: dict[str, Any] | None = None
    if args.verify_existing:
        on_disk = {n: (PREVIEW.parent / n).read_bytes() for n in CONSTRUCTED}
        assert on_disk and {n: sha(b) for n, b in on_disk.items()} == CONSTRUCTED
        assert all(
            on_disk[f"{b}-C10-PROPOSAL.json"] == text for b, text in rendered.items()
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
    if args.twice and not args.verify_existing:
        again = build(base, paths)
        assert serialize_accepted_inputs(chain(base, again)) == data, "determinism"
        assert {b: render(v[1]).encode("utf-8") for b, v in again.items()} == rendered
        print("twice identical", round(time.monotonic() - t0), "s", flush=True)
    if not args.verify_existing:
        PREVIEW.parent.mkdir(parents=True, exist_ok=True)
        PREVIEW.write_bytes(data)
        for batch, text in rendered.items():
            (PREVIEW.parent / f"{batch}-C10-PROPOSAL.json").write_bytes(text)
        print(
            json.dumps(
                {
                    PREVIEW.name: sha(data),
                    **{f"{b}-C10-PROPOSAL.json": sha(t) for b, t in rendered.items()},
                },
                indent=1,
            ),
            flush=True,
        )
    back = load_accepted_inputs(PREVIEW)
    assert serialize_accepted_inputs(back) == data
    for batch in rendered:
        reread = load_proposal(PREVIEW.parent / f"{batch}-C10-PROPOSAL.json")
        assert proposal_identity(reread) == proposal_identity(built[batch][1]), batch
    pres = preserved(base, data, built, back)
    # The lift proof, stated directly: every accepted payload -- and so every
    # fact key and provenance coordinate -- is byte-identical under 22 and 23.
    proof = verify_lift(
        lift_for(
            (SCHEMA_22_VERSION, SCHEMA_22_HASH), (SCHEMA_23_VERSION, SCHEMA_23_HASH)
        ),
        base.oracle.representation,
    )
    lifted, lift_records = lift_accepted_inputs(
        base, (SCHEMA_23_VERSION, SCHEMA_23_HASH)
    )
    lifted_unchanged = all(
        getattr(lifted.oracle.representation, f)
        == getattr(base.oracle.representation, f)
        for f in COLLECTIONS
    )
    print("preserved", round(time.monotonic() - t0), "s", flush=True)
    nat = native(back, lifted, paths)
    seq = sequencing(back)
    print("native", round(time.monotonic() - t0), "s", flush=True)
    report = {
        "label": "SIMULATION - review-only native preview; not an Owner acceptance",
        "afterworlds_file": str(AFTERWORLDS_FILE),
        "builder_sha256": sha(Path(__file__).read_bytes()),
        "pins": {p.relative_to(REPO).as_posix(): d for p, d in PINS.items()},
        "private_inputs": {
            "root": str(args.inputs),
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
            "argv": sys.argv[1:],
        },
    }
    (HERE / "reports").mkdir(exist_ok=True)
    (
        HERE / "reports" / ("c10-verification.json" if reused else "c10-preview.json")
    ).write_text(
        json.dumps(report, indent=1, sort_keys=True) + "\n", "utf-8", newline="\n"
    )
    print(
        json.dumps(
            {
                k: v
                for k, v in report.items()
                if k not in ("preservation", "batches", "claimed_spans", "pins")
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
