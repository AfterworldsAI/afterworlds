"""CRD Issue 15d -- native SIMULATED preview of raw candidate C18.

REVIEW MATERIAL ONLY: not an Owner acceptance, recording, publication or
activation. PREPARED, NOT RUN: the base constants below are unbound until C17
is recorded, and the builder refuses a full build while any is unbound. Run
from a checkout of the pinned revision:

    python review-15d-m1/native-c18/build_c18_preview.py --inputs PRIVATE_DIR \
        --classes CLASSES_C17_PROPOSAL

    # Before C17 is recorded: candidate parsing and span search only.
    python review-15d-m1/native-c18/build_c18_preview.py --inputs PRIVATE_DIR \
        --classes CLASSES_C17_PROPOSAL --dry --candidate DRY_RUN_C18_JSON

Construction (the accepted C17 single-batch chain, ``../native-c17/``):

* prior: the recorded C17 successor ``srd-5-2-1-corpus-8781d4e0-a3b-c17.json``
  at schema 29, read only;
* one touched batch, ``classes``: one fact, Rage's Heavy armor entry
  restriction (classes.md:236), on ``classes.barbarian.rage/rage`` beside
  C17's Bonus Action entry. No handling moves: rage/rage is already mixed.
  The accepted proposal is the one the batch was last recorded from (C17,
  ``--classes``), pinned by rendered digest and identity-matched to the
  successor's schema anchor;
* one contextual provenance claim on the entry span, and one ExpectedRule;
* the batch is excised claim-based (``scripts/excise.py``, unchanged) and its
  new proposal accepted natively with SIMULATED evidence. The proposal
  declares schema 30, so native acceptance verifies and records the lift
  ``5d-lift-schema-29-to-30``;
* control: the same chain with nothing added gives back recorded C17, lifted.

Every output is deterministic and write-once. The isolated release store is
only ever copied privately. The preview oracle and the proposal go to the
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
#: The C5/C8/.../C17 native scripts, used in place and unchanged (pinned).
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
    ActionCost,
    ActionEconomyFact,
    ArmorCategory,
    EffectEndsEarlyFact,
    EffectEntryRestrictionFact,
    ProvenanceClaim,
    ProvenanceRole,
    ProvenanceTargetKind,
    fact_from_payload,
    fact_invariant_violations,
    fact_payload,
    fact_target_key,
    post_schema_3_violations,
    representation_schema_hash,
)
from afterworlds.ingestion.mechanical.schema_lift import (  # noqa: E402
    SCHEMA_29_HASH,
    SCHEMA_29_VERSION,
    SCHEMA_30_HASH,
    SCHEMA_30_VERSION,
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
    "5d-representation-schema-30",
    "520db38e578c947e20810fd2cd1d7f0d35aa27d2dd9c7a77c549f6c6291d5f78",  # pragma: allowlist secret  # noqa: E501
)
#: The recorded schema 29 is the frozen, registered lift source.
BASE_SCHEMA = (
    "5d-representation-schema-29",
    "ed6ff27fe85be0593a3bc4746f47f96846b7dbf499615688d35ec1fcf699abcd",  # pragma: allowlist secret  # noqa: E501
)
assert (REPRESENTATION_SCHEMA_VERSION, representation_schema_hash()) == SCHEMA
assert (SCHEMA_30_VERSION, SCHEMA_30_HASH) == SCHEMA
assert (SCHEMA_29_VERSION, SCHEMA_29_HASH) == BASE_SCHEMA
LIFT_ID = "5d-lift-schema-29-to-30"
PRIOR_LIFT_ID = "5d-lift-schema-28-to-29"

# ---------------------------------------------------------------------------
# UNBOUND until C17 is recorded. Bind each from the recording's own artifacts
# (see README "Remaining inputs"); never from the C17 preview's values. The
# builder refuses a full build while any is unbound.
# ---------------------------------------------------------------------------
UNBOUND = "TO-BIND-AFTER-C17-RECORDING"
#: SHA-256 of the committed ``oracles/srd-5-2-1-corpus-8781d4e0-a3b-c17.json``.
#: Bound from ``../recording-c17/recorded-followup.json`` (commit b1454de0).
BASE_SHA256 = "cd9c2d58a1fa6f8b8c2094241aa497c0ac984576f22702d3e07285071833cda3"  # noqa: E501  # pragma: allowlist secret
#: ``oracle_identity`` of recorded C17 (the recording's own receipt).
#: Equal to the approved preview's: identity excludes acceptance evidence.
BASE_ORACLE_IDENTITY = "b231e9d1962cdb82390cc3cdb454a7bf2918c0c8aef22f344efa7928dd5a8d1d"  # noqa: E501  # pragma: allowlist secret
#: Recorded C17's projection UUID (``CERTIFIED_RELEASE[2]`` after recording).
BASE_PROJECTION = "e43087f2-c27a-5508-83e5-9b1fd6081252"
#: SHA-256 of ``../candidate-c18/c18.json``, derived from recorded C17.
C18_SHA256 = "0bf62b43f16eaf2dafc30c27c275bf02372ef067f7408e382e4fca32f3d1840e"  # noqa: E501  # pragma: allowlist secret
BOUND_AFTER_RECORDING = (
    "BASE_SHA256",
    "BASE_ORACLE_IDENTITY",
    "BASE_PROJECTION",
    "C18_SHA256",
)

SUCCESSOR = COMMITTED_ORACLE_DIR / "srd-5-2-1-corpus-8781d4e0-a3b-c17.json"
CAND = HERE.parent / "candidate-c18"
C18 = CAND / "c18.json"
#: The approved, frozen C17 raw candidate: its nine facts must survive.
C17_CANDIDATE = HERE.parent / "candidate-c17/c17.json"
SRC = REPO / "docs/sources/community/dnd-5e-srd-markdown"
SCRIPT_PINS = {
    "common.py": "20761dc0f9e13007cbb7270dae6fad7ba6d122899aa2e30ea03e0153369d9b07",  # noqa: E501  # pragma: allowlist secret
    "excise.py": "80a177b3787ba563156bf7994759729c91af8fe699a429ce9ec2fbe29f0162a3",  # noqa: E501  # pragma: allowlist secret
}
#: Pinned: the recorded C17 successor and the raw C18 candidate (both bound
#: in ``bind_candidate``), the C17 candidate, the native scripts, and (from
#: the candidate's own pins) the SRD source file.
PINS: dict[Path, str] = {
    C17_CANDIDATE: "0802ad76d421356f1e988ce8cab67d1107c344d2c61f7db2ca18bbcd8f593bfd",  # noqa: E501  # pragma: allowlist secret
    **{SCRIPTS / n: d for n, d in SCRIPT_PINS.items()},
}
#: The raw candidate, read by ``bind_candidate`` (``c18.json`` does not exist
#: until C17 is recorded).
CANDIDATE: dict[str, Any] = {}

#: The accepted proposal the classes batch is recorded from (C17,
#: ``../native-c17/README.md``): rendered SHA-256, proposal identity,
#: declared schema.
ACCEPTED: dict[str, tuple[str, str, str]] = {
    "classes": (
        "b9e6a3ff4124cf6db9a9bb53d38c6fc6df3bc00542b13a466897545e36e76ff2",  # pragma: allowlist secret  # noqa: E501
        "8656fa037be57d89493947aa32d54c88b9376f3ae133dadcb2ef1c8569b24b22",  # pragma: allowlist secret  # noqa: E501
        "5d-representation-schema-29",
    ),
}
FROM_PACKET = {
    "classes": "classes-C17-PROPOSAL.json (the C17 packet's rendered output)"
}
STORE_LEAVES_SHA256 = "700b502bfd8091350677eb2ff8fe9263839829dc73638e0180ec2207c0f542f7"  # pragma: allowlist secret  # noqa: E501
#: Files whose content decides which successor is selected and shipped.
SELECTOR_FILES = (
    "src/afterworlds/ingestion/mechanical/oracle.py",
    "src/afterworlds/pipeline/rpg/capability.py",
    "MANIFEST.in",
    "pyproject.toml",
)

PREVIEW = HERE / "preview/srd-5-2-1-corpus-8781d4e0-a3b-c18-PREVIEW.json"
REPORT = HERE / "reports/c18-preview.json"
ORIGIN = (
    "CRD Issue 15d C18 native preview (review only): the accepted {batch} "
    "proposal {identity} with its raw C18 Rage entry restriction, at schema 30"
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
SIMULATED_AT = "2026-12-10T00:00:00Z"
SIMULATED_RULE = (
    "SIMULATION ONLY - CRD Issue 15d C18 native preview; not an Owner "
    "acceptance or authorization"
)
#: The one schema-30 family.
NEW_TYPES = {EffectEntryRestrictionFact: 1}
FAMILIES = {cls.FAMILY.value: n for cls, n in NEW_TYPES.items()}
CANDIDATE_TYPES = set(NEW_TYPES)
#: Facts, components, handling moves, expected rules, provenance claims.
FACTS, COMPONENTS, MOVES, RULES, CLAIMS = 1, 1, 0, 1, 1
RAGE_REC, PRIMAL_REC = "classes.barbarian.rage", "classes.barbarian.primal_knowledge"
RAGE = (RAGE_REC, "rage")
STRENGTH_ADV = (RAGE_REC, "strength_advantage")
DURATION = (RAGE_REC, "duration")
PRIMAL = (PRIMAL_REC, "primal_knowledge")
#: C17's four components; every one but rage/rage stays byte-identical.
C17_KEYS = (RAGE, STRENGTH_ADV, DURATION, PRIMAL)
#: The entry span, C17's action_economy span: found by search, then held to it.
_ENTRY = "b95bbb21-8027-5a7f-852b-7117cfb317ab"
SPANS: dict[tuple[tuple[str, str], str], tuple[str, ...]] = {
    (RAGE, "effect_entry_restriction"): (_ENTRY,),
}
KEYS = {k for k, _ in SPANS}
#: The Rage components that stay prose_bound and fact-free.
UNTOUCHED_RAGE = ("damage_resistance", "rage_damage", "no_concentration_or_spells")
#: Accepted families (C16's and C17's) that must not move.
UNMOVED_FAMILIES = (
    "skill_proficiency_choice",
    "progression_entry",
    "character_advancement_row",
    "action_economy",
    "advantage",
    "effect_lasts",
    "check_ability_option",
    "feature_uses",
    "effect_ends_early",
    "effect_extension",
    "effect_maximum_duration",
)
RESTRICTION = EffectEntryRestrictionFact(refused_while_wearing=ArmorCategory.HEAVY)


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


def unbound() -> list[str]:
    return [n for n in BOUND_AFTER_RECORDING if globals()[n] == UNBOUND]


def c17_candidate() -> dict[str, Any]:
    data = C17_CANDIDATE.read_bytes()
    assert sha(data) == PINS[C17_CANDIDATE]
    out: dict[str, Any] = json.loads(data)
    return out


def bind_candidate(path: Path, dry: bool) -> None:
    """Read the raw candidate and add its pins. A candidate derived from a
    non-recorded base (``dry_run_base``) is read only in a dry run, and only
    from outside the candidate packet."""
    cand = json.loads(path.read_bytes())
    if cand.get("dry_run_base"):
        assert dry, "a dry-run-base candidate never builds"
        assert path.resolve().parent != CAND.resolve(), path
    CANDIDATE.update(cand)
    assert CANDIDATE["baseline"]["schema"] == BASE_SCHEMA[0]
    assert CANDIDATE["schema_delta"] == {
        "to": SCHEMA[0],
        "new_families": sorted(FAMILIES),
        "new_vocabulary": {},
    }, CANDIDATE["schema_delta"]
    if not CANDIDATE.get("dry_run_base"):
        assert path.resolve() == C18.resolve(), path
        assert CANDIDATE["baseline"]["oracle"] == SUCCESSOR.name
        if not unbound():
            PINS[C18] = C18_SHA256
            PINS[SUCCESSOR] = BASE_SHA256
    for rel, digest in CANDIDATE["pins"].items():
        assert PINS.setdefault(REPO / rel, digest) == digest, rel


def private_inputs(root: Path, classes: Path) -> dict[str, MechanicalProposal]:
    """The accepted proposal of the touched batch, pinned; the store is
    pointed at by ``common`` and only ever copied."""
    store, leaves = root / "rel/afterworlds.db", root / "rel/leaves.json"
    assert sha(store.read_bytes()) == c.STORE_SHA256, store
    assert sha(leaves.read_bytes()) == STORE_LEAVES_SHA256, leaves
    c.G1_WORK, c.STORE, c.LEAVES = store.parent, store, leaves
    rendered, identity, declared = ACCEPTED["classes"]
    assert sha(classes.read_bytes()) == rendered
    p = load_proposal(classes)
    assert proposal_identity(p) == identity
    assert p.schema_version == declared, p.schema_version
    return {"classes": p}


def rows() -> list[dict[str, Any]]:
    """The candidate's one fact, decoded, re-encoded and source-checked
    against its quoted line, read again here."""
    text = c.lines("classes.md")
    out = []
    for f in CANDIDATE["facts"]:
        source, payload = f["source"], f["fact"]
        assert "more_sources" not in f, f
        key = (f["record_key"], f["component_key"])
        fact = fact_from_payload(payload)
        assert type(fact) in CANDIDATE_TYPES, payload
        assert fact_payload(fact) == payload and not fact_invariant_violations(fact)
        assert source["file"] == "classes.md" and source["line"] == 236, source
        assert text[source["line"] - 1] == source["quote"]
        assert source["clause"] in source["quote"]
        assert key == RAGE and fact == RESTRICTION, (key, fact)
        assert source["clause"] == "if you aren't wearing Heavy armor"
        assert "You can enter it as a Bonus Action" in source["quote"]
        out.append(
            {
                "key": key,
                "fact": fact,
                "payload": payload,
                "source": source,
                "needles": [norm(source["clause"])],
            }
        )
    assert len(out) == FACTS and len({r["key"] for r in out}) == COMPONENTS
    assert {(r["key"], r["payload"]["family"]) for r in out} == set(SPANS)
    found = collections.Counter(r["payload"]["family"] for r in out)
    assert found == FAMILIES, found
    return out


def sweep() -> dict[str, Any]:
    """Every non-blank line of Rage and Primal Knowledge, against the lines
    C18 and C17 type, C18's left-prose list and C17's already-typed list."""
    text = (SRC / "classes.md").read_text("utf-8").splitlines()

    def feature(title: str) -> set[int]:
        start = text.index(f"#### {title}")
        end = next(i for i in range(start + 1, len(text)) if text[i].startswith("#"))
        return {n + 1 for n in range(start, end) if text[n].strip()}

    def typed_by(cand: dict[str, Any]) -> set[int]:
        return {
            s["line"]
            for f in cand["facts"]
            for s in [f["source"], *f.get("more_sources", [])]
        }

    lines = feature("Level 1: Rage") | feature("Level 3: Primal Knowledge")
    rows()  # every quoted line is checked against the source first
    c17 = c17_candidate()
    typed, typed17 = typed_by(CANDIDATE), typed_by(c17)
    left = {n for g in CANDIDATE["left_prose_bound"] for n in g["lines"]}
    already = {
        n
        for g in c17["not_in_this_candidate"]
        if g.get("file") == "classes.md"
        for n in g["lines"]
    }
    outside = {
        n
        for g in CANDIDATE["not_in_this_candidate"]
        if g.get("file") == "classes.md"
        for n in g["lines"]
    }
    clauses = {g["lines"][0] for g in CANDIDATE["left_prose_bound"] if "clause" in g}
    overridden = [
        g for g in c17["left_prose_bound"] if g not in CANDIDATE["left_prose_bound"]
    ]
    heavy = sorted(
        n
        for n, line in enumerate(text, start=1)
        if "Heavy armor" in line and re.search(r"\bRage\b", line)
    )
    return {
        "feature_lines": len(lines),
        "every_feature_line_is_typed_left_prose_or_already_typed": lines
        == typed | typed17 | left | (already & lines),
        "c18_types_exactly_the_one_line_c17_left_partly_prose": len(overridden) == 1
        and typed == set(overridden[0]["lines"]) == {236}
        and overridden[0]["clause"] == CANDIDATE["facts"][0]["source"]["clause"],
        "the_entry_line_is_no_longer_left_prose": not typed & left,
        "partially_typed_lines_name_their_prose_clause": (typed | typed17) & left
        == clauses,
        "lines_pairing_rage_with_heavy_armor": heavy,
        "wearing_typed_here_donning_typed_by_c17_persistent_rage_outside": heavy
        == [236, 250, 331]
        and 236 in typed
        and 250 in typed17
        and outside == {331},
    }


def assert_swept(swept: dict[str, Any]) -> None:
    assert all(v is True for v in swept.values() if isinstance(v, bool)), swept
    assert swept["feature_lines"] == 16, swept["feature_lines"]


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
    chosen: dict[str, str] = {}

    def text(s: str) -> str:
        return norm(leaves[spans[s].leaf_id][spans[s].char_start : spans[s].char_end])

    for f in facts:
        key, family = f["key"], f["payload"]["family"]
        found = set()
        for needle in f["needles"]:
            holding = sorted(s for s in bound[key] if s in spans and needle in text(s))
            assert len(holding) == 1, (key, needle, len(bound[key]), holding)
            assert text(holding[0]).count(needle) == 1, (key, needle)
            found.add(holding[0])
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
    # The restriction's span is the one C17's Bonus Action entry is claimed on.
    entry_claims = [
        x.span_id
        for comp in rep.components
        if (comp.record_key, comp.semantic_key) == RAGE
        for fact in comp.all_facts()
        if type(fact) is ActionEconomyFact
        for x in rep.provenance
        if tuple(x.target_key) == tuple(fact_target_key(*RAGE, fact))
    ]
    assert entry_claims == [_ENTRY], entry_claims
    moves = {
        (m["record_key"], m["component_key"]): (
            ComponentHandling(m["from"]),
            ComponentHandling(m["to"]),
        )
        for m in CANDIDATE["handling_moves"]
    }
    assert not moves, moves
    components = []
    for comp in rep.components:
        key = (comp.record_key, comp.semantic_key)
        if key in added:
            have = {type(x) for x in comp.all_facts()}
            assert not have & {type(x) for x in added[key]}, key
            # Beside the typed entry, already mixed: nothing moves.
            assert ActionEconomyFact in have, key
            assert comp.handling is ComponentHandling.MIXED, key
            comp = dataclasses.replace(comp, facts=(*comp.facts, *added[key]))
        components.append(comp)
    changed = [a for a, b in zip(rep.components, components, strict=True) if a != b]
    assert len(changed) == len(added) == COMPONENTS, batch
    assert len(set(claims)) == len(claims) == CLAIMS
    assert not set(claims) & set(rep.provenance)
    units = tuple(
        dataclasses.replace(
            u, expected_rules=(*u.expected_rules, *rules.get(u.unit_id, ()))
        )
        for u in p.proposed_review_units
    )
    assert all(len(set(u.expected_rules)) == len(u.expected_rules) for u in units)
    assert set(rules) <= {u.unit_id for u in units}
    assert sum(len(v) for v in rules.values()) == RULES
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
            "accepted_proposal_legal_under_schema_30": not schema_binding_violations(
                rep, SCHEMA
            ),
            "components_touched": sorted("/".join(k) for k in added),
            "facts_added": len(facts),
            "claims_added": len(claims),
            "expected_rules_added": sum(len(v) for v in rules.values()),
            "review_units_given_rules": sorted(rules),
            "handling_changed": sorted("/".join(k) for k in moves if k in added),
            "claimed_spans": dict(sorted(chosen.items())),
        },
    )


def build(
    base: AcceptedInputs | None,
    accepted: dict[str, MechanicalProposal],
    facts: list[Any],
) -> dict[str, tuple[MechanicalProposal, MechanicalProposal, dict[str, Any]]]:
    """``base`` is None only in a dry run before C17 is recorded: the anchor
    check waits for the recorded base."""
    if base is not None:
        (anchor,) = [a for a in base.schema_anchors if a.batch_id == "classes"]
        assert anchor.proposal_identity == ACCEPTED["classes"][1]
    keys = {
        (x.record_key, x.semantic_key)
        for x in accepted["classes"].proposed_representation.components
    }
    assert {f["key"] for f in facts} <= keys
    built = {
        "classes": build_one("classes", accepted["classes"], facts, c.leaf_texts())
    }
    assert len(built["classes"][2]["handling_changed"]) == MOVES
    return built


def chain(
    base: AcceptedInputs, built: dict[str, tuple[Any, Any, Any]]
) -> AcceptedInputs:
    """Excise the batch (against the proposal it was accepted from) and accept
    its new proposal in its place, with SIMULATED evidence."""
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
    """Replay with nothing added: the accepted proposal, redeclared at schema
    30 and otherwise unchanged, chained the same way, must give back recorded
    C17 lifted to schema 30."""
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
        "c17_lifted_oracle_identity": oracle_identity(lifted.oracle),
        "oracle_identity_equals_c17_lifted": oracle_identity(replayed.oracle)
        == oracle_identity(lifted.oracle),
        "everything_outside_acceptance_equals_c17_lifted": _outside_acceptance(
            serialize_accepted_inputs(replayed)
        )
        == _outside_acceptance(serialize_accepted_inputs(lifted)),
        "representation_equals_recorded_c17": all(
            set(getattr(replayed.oracle.representation, f))
            == set(getattr(base.oracle.representation, f))
            for f in COLLECTIONS
        ),
        "lifts": [lf.lift_id for lf in replayed.lifts][-2:],
    }


def assert_control(con: dict[str, Any]) -> None:
    assert con["oracle_identity_equals_c17_lifted"], con
    assert con["everything_outside_acceptance_equals_c17_lifted"]
    assert con["representation_equals_recorded_c17"]
    assert con["lifts"] == [PRIOR_LIFT_ID, LIFT_ID], con["lifts"]


def candidate_facts(rep: Any) -> list[tuple[tuple[str, str], Any]]:
    """The facts of the candidate's family on the candidate component."""
    return [
        ((x.record_key, x.semantic_key), f)
        for x in rep.components
        if (x.record_key, x.semantic_key) in KEYS
        for f in x.all_facts()
        if type(f) in CANDIDATE_TYPES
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
    """What moved between recorded C17 and the preview, first on the two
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
        "file.representation_schema_is_schema_30": P["representation_schema"]
        == {"version": SCHEMA[0], "hash": SCHEMA[1]}
        and G["representation_schema"]
        == {"version": BASE_SCHEMA[0], "hash": BASE_SCHEMA[1]},
        "file.lifts_are_c17s_plus_exactly_29_to_30": P["acceptance"]["lifts"][:-1]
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
            out[f"acceptance.{f}.{batch}"] = {
                "rows_before_after": [len(a), len(b)],
                "fields_differing": sorted(
                    {k for x, y in zip(a, b, strict=False) for k in _differing(x, y)}
                ),
            }
    order = [a["batch_id"] for a in G["acceptance"]["schema_anchors"]]
    out["acceptance.schema_anchors.order_is_c17s_with_the_touched_moved_last"] = [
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
    out["file.components.each_changed_only_by_its_candidate_facts"] = all(
        _canon(pc[k]["facts"]) == _canon([*gc[k]["facts"], *want[k]])
        and not [f for f in want[k] if f in gc[k]["facts"]]
        and {**pc[k], "facts": 0} == {**gc[k], "facts": 0}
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
    # Control: the same comparison detects a dropped candidate fact.
    out["file.components.a_dropped_fact_is_detected"] = _canon(
        [x for x in pc[RAGE]["facts"] if x["family"] != "effect_entry_restriction"]
    ) != _canon([*gc[RAGE]["facts"], *want[RAGE]])
    # Named: every C17 fact is kept, byte for byte, on its component.
    c17 = c17_candidate()
    out["named.c17_facts"] = len(c17["facts"])
    out["named.every_c17_fact_kept_byte_identical"] = all(
        canon(f["fact"])
        in [canon(x) for x in X[(f["record_key"], f["component_key"])]["facts"]]
        for f in c17["facts"]
        for X in (gc, pc)
    )
    out["named.other_c17_components_identical"] = all(
        gc[k] == pc[k] for k in C17_KEYS if k != RAGE
    )
    out["named.donning_early_end_still_heavy_on_duration"] = any(
        f["family"] == "effect_ends_early"
        and {"dons_armor": "heavy", "has_condition": None} in f["when"]
        for f in pc[DURATION]["facts"]
    ) and not any(f["family"] == "effect_ends_early" for f in pc[RAGE]["facts"])
    out["named.untouched_rage_components_identical_and_prose_bound"] = all(
        gc[(RAGE_REC, k)] == pc[(RAGE_REC, k)]
        and pc[(RAGE_REC, k)]["handling"] == "prose_bound"
        and not pc[(RAGE_REC, k)]["facts"]
        for k in UNTOUCHED_RAGE
    )

    def by_family(X: dict[str, Any], family: str) -> list[str]:
        return sorted(
            json.dumps([x["record_key"], x["semantic_key"], f], sort_keys=True)
            for x in X["representation"]["components"]
            for f in [*x["facts"], *(g for o in x["options"] for g in o["facts"])]
            if f["family"] == family
        )

    out["named.family_counts_before_after"] = {
        fam: [len(by_family(G, fam)), len(by_family(P, fam))]
        for fam in UNMOVED_FAMILIES
    }
    # Every accepted fact of these families is kept, and none is added.
    out["named.accepted_families_unchanged"] = all(
        by_family(G, fam) == by_family(P, fam) for fam in UNMOVED_FAMILIES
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
    out["file.obligations.each_gains_only_its_new_families"] = all(
        {**pob[k], "structured_fact_families": 0}
        == {**gob[k], "structured_fact_families": 0}
        and set(gob[k]["structured_fact_families"])
        <= set(pob[k]["structured_fact_families"])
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
    out["representation.candidate_facts_equal_the_candidate"] = sorted(
        (k, canon(fact_payload(f))) for k, f in candidate_facts(pr)
    ) == sorted((r["key"], canon(r["payload"])) for r in facts)
    return out


def assert_preserved(pres: dict[str, Any]) -> None:
    assert all(v is True for v in pres.values() if isinstance(v, bool)), {
        k: v for k, v in pres.items() if v is False
    }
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
    assert pres["file.components.changed"] == ["/".join(RAGE)]
    assert pres["file.components.handling_changes"] == []
    assert pres["named.c17_facts"] == 9
    before, after = pres["file.components.facts_before_after"]
    assert after == before + FACTS
    before, after = pres["file.provenance.count_before_after"]
    assert after == before + CLAIMS and pres["file.provenance.removed"] == 0
    assert pres["file.provenance.added"] == CLAIMS
    assert pres["file.review_units.rules_added"] == RULES
    assert pres["file.obligations.changed_records"] == [RAGE_REC]
    assert pres["file.obligations.gained"] == {RAGE_REC: sorted(FAMILIES)}
    for f in COLLECTIONS:
        want = {"components": [COMPONENTS, COMPONENTS], "provenance": [0, CLAIMS]}
        assert pres[f"representation.{f}.removed_added"] == want.get(f, [0, 0]), f
    assert pres["representation.candidate_facts_before"] == 0
    assert pres["representation.new_family_facts_before"] == 0
    assert pres["representation.new_family_facts_after"] == dict(
        sorted(FAMILIES.items())
    )


# ---------------------------------------------------------------------------
# What the recorded facts state, resolved from the preview alone
# ---------------------------------------------------------------------------


def feature_cases(rep: Any) -> dict[str, Any]:
    """Read back from the preview: entry is refused while wearing Heavy armor
    and not Light or Medium; it sits beside the Bonus Action entry; C17's
    donning early end is still there, on another component and family."""
    rage, duration = facts_on(rep, RAGE), facts_on(rep, DURATION)
    (restriction,) = [f for f in rage if type(f) is EffectEntryRestrictionFact]
    (entry,) = [f for f in rage if type(f) is ActionEconomyFact]
    (ends,) = [f for f in duration if type(f) is EffectEndsEarlyFact]
    return {
        "entry_cost": entry.cost.value,
        "entry_refused_while_wearing": {
            a.value: a is restriction.refused_while_wearing for a in ArmorCategory
        },
        "restriction_sits_beside_the_entry_on": "/".join(RAGE),
        "restrictions_in_the_release": len(new_family_facts(rep)),
        "ends_early_on": "/".join(DURATION),
        "ends_early_when_any_of": [
            (
                ["dons_armor", e.dons_armor.value]
                if e.dons_armor
                else ["has_condition", e.has_condition.value]
            )  # type: ignore[union-attr]
            for e in ends.when
        ],
        "donning_and_wearing_are_separate_component_and_family": DURATION != RAGE
        and EffectEndsEarlyFact.FAMILY is not EffectEntryRestrictionFact.FAMILY
        and not any(type(f) is EffectEndsEarlyFact for f in rage)
        and not any(type(f) is EffectEntryRestrictionFact for f in duration),
        "both_name_heavy_armor": restriction.refused_while_wearing
        is ArmorCategory.HEAVY
        and any(e.dons_armor is ArmorCategory.HEAVY for e in ends.when),
    }


def assert_cases(found: dict[str, Any]) -> None:
    assert all(v is True for v in found.values() if isinstance(v, bool)), found
    assert found["entry_cost"] == "bonus_action"
    assert found["entry_refused_while_wearing"] == {
        "light": False,
        "medium": False,
        "heavy": True,
    }
    assert found["restrictions_in_the_release"] == 1
    assert found["ends_early_when_any_of"] == [
        ["dons_armor", "heavy"],
        ["has_condition", "incapacitated"],
    ]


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
        assert len(hit) == 1, key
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


def _without_claim(key: tuple[str, str], match: Any) -> Any:
    """Drop the fact's one claim."""

    def edit(rep: Any) -> Any:
        (fact,) = [f for k, f in candidate_facts(rep) if k == key and match(f)]
        target = tuple(fact_target_key(*key, fact))
        kept = tuple(x for x in rep.provenance if tuple(x.target_key) != target)
        assert len(kept) == len(rep.provenance) - 1
        return dataclasses.replace(rep, provenance=kept)

    return edit


def _is(cls: type) -> Any:
    return lambda f: type(f) is cls


DASH = ("glossary.dash", "extra_movement")
_RESTRICTS = _is(EffectEntryRestrictionFact)
MEDIUM = EffectEntryRestrictionFact(refused_while_wearing=ArmorCategory.MEDIUM)

#: Malformed variants, each of which native validation must refuse with a
#: finding holding the needle ("" is any finding). The refusing findings are
#: written to the report, which is write-once.
MALFORMED: dict[str, tuple[Any, str]] = {
    "restriction_made_medium": (
        _swap(RAGE, _RESTRICTS, refused_while_wearing=ArmorCategory.MEDIUM),
        "",
    ),
    "restriction_moved_to_the_duration": (
        lambda rep: _add(DURATION, RESTRICTION)(_drop(RAGE, _RESTRICTS)(rep)),
        "sits beside the action_economy entry it restricts",
    ),
    "a_second_restriction": (_add(RAGE, MEDIUM), "a component has at most one"),
    "restriction_on_a_glossary_rule": (
        _add(DASH, RESTRICTION),
        "sits only on a class feature",
    ),
    "restriction_without_its_claim": (_without_claim(RAGE, _RESTRICTS), ""),
    # Wearing collapsed into donning: the restriction is gone, C17's early end
    # alone is left, and the expected rule finds no restriction.
    "wearing_collapsed_into_donning": (
        _drop(RAGE, _RESTRICTS),
        "requires fact family 'effect_entry_restriction', which the component "
        "does not carry",
    ),
    "c17_donning_end_dropped": (
        _drop(DURATION, _is(EffectEndsEarlyFact)),
        "requires fact family 'effect_ends_early', which the component does not "
        "carry",
    ),
    # Kept from C17: the entry the restriction sits beside is still checked.
    "entry_made_an_action": (
        _swap(RAGE, _is(ActionEconomyFact), cost=ActionCost.ACTION),
        "",
    ),
}


def schema_29_refusals(rep: Any) -> dict[str, Any]:
    new = [f for _, f in new_family_facts(rep)]
    nine = {canon(f["fact"]) for f in c17_candidate()["facts"]}
    c17_facts = [
        f for k in C17_KEYS for f in facts_on(rep, k) if canon(fact_payload(f)) in nine
    ]
    whole = schema_binding_violations(rep, BASE_SCHEMA)
    return {
        "schema_30_family_facts": len(new),
        "every_new_family_fact_refused_under_29": all(
            post_schema_3_violations(f, BASE_SCHEMA[0]) for f in new
        ),
        "every_new_family_fact_admitted_under_30": not any(
            post_schema_3_violations(f, SCHEMA[0]) for f in new
        ),
        "c17_facts": len(c17_facts),
        "every_c17_fact_admitted_under_29_and_30": not any(
            post_schema_3_violations(f, v)
            for f in c17_facts
            for v in (BASE_SCHEMA[0], SCHEMA[0])
        ),
        "preview_declared_at_29_violations": len(whole),
        "preview_declared_at_29_first": whole[:2],
        "preview_declared_at_30_violations": len(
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
                out["schema_29_declaration"] = schema_29_refusals(
                    candidate.representation
                )
                out["feature_cases"] = feature_cases(candidate.representation)
                ids = {}
                for tag, x in (("preview", preview), ("c17_lifted", lifted)):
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
                    s, ids["c17_lifted"].projection_uuid, preview.oracle
                )
                back = run_publication_gate(
                    s, ids["preview"].projection_uuid, lifted.oracle
                )
                still = run_publication_gate(
                    s, ids["c17_lifted"].projection_uuid, lifted.oracle
                )
                out.update(
                    projection=str(ids["preview"].projection_uuid),
                    payload_hash=ids["preview"].payload_hash,
                    c17_lifted_projection=str(ids["c17_lifted"].projection_uuid),
                    c17_lifted_payload_hash=ids["c17_lifted"].payload_hash,
                    own_gate_passed=own.passed and not own.failures,
                    own_gate_failures=[f.detail for f in own.failures][:5],
                    c17_lifted_refused_against_preview=not cross.passed,
                    preview_refused_against_c17_lifted=not back.passed,
                    c17_lifted_own_gate_passes=still.passed and not still.failures,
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
    s29 = nat["schema_29_declaration"]
    assert s29["schema_30_family_facts"] == sum(NEW_TYPES.values())
    assert s29["c17_facts"] == 9
    assert s29["every_new_family_fact_refused_under_29"]
    assert s29["every_new_family_fact_admitted_under_30"]
    assert s29["every_c17_fact_admitted_under_29_and_30"]
    assert s29["preview_declared_at_29_violations"] > 0
    assert s29["preview_declared_at_30_violations"] == 0
    assert_cases(nat["feature_cases"])
    assert (
        nat["preview_reconstruction_clean"] and nat["c17_lifted_reconstruction_clean"]
    )
    assert nat["own_gate_passed"] and nat["c17_lifted_own_gate_passes"]
    assert nat["c17_lifted_refused_against_preview"]
    assert nat["preview_refused_against_c17_lifted"]
    assert len({nat["projection"], nat["c17_lifted_projection"], BASE_PROJECTION}) == 3


def older_schemas(
    base: AcceptedInputs, accepted: dict[str, MechanicalProposal]
) -> tuple[AcceptedInputs, dict[str, Any]]:
    """Everything accepted under an earlier schema reads unchanged under 30."""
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
        "c17_lift_ids": [r.lift_id for r in records],
        "c17_lifted_representation_unchanged": all(
            getattr(lifted.oracle.representation, f)
            == getattr(base.oracle.representation, f)
            for f in COLLECTIONS
        ),
        "c17_as_committed_is_legal_under_29_and_under_30": not (
            schema_binding_violations(base.oracle.representation, BASE_SCHEMA)
            or schema_binding_violations(base.oracle.representation, SCHEMA)
        ),
        "anchored_schemas_and_their_lift_paths_to_30": {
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
    assert older["c17_lift_ids"] == [LIFT_ID]
    assert older["c17_lifted_representation_unchanged"]
    assert older["c17_as_committed_is_legal_under_29_and_under_30"]
    paths = older["anchored_schemas_and_their_lift_paths_to_30"]
    assert all(p and p[-1] == LIFT_ID for p in paths.values()), paths
    assert older["accepted_proposals_declared_schema"] == {
        b: v[2] for b, v in ACCEPTED.items()
    }


def oracle_files() -> dict[str, str]:
    return {
        p.name: sha(p.read_bytes()) for p in sorted(COMMITTED_ORACLE_DIR.glob("*.json"))
    }


def readers(old: Any, new: Any, facts: list[Any]) -> dict[str, Any]:
    """The delivered readers of the touched record pick facts by type, so the
    inputs they can see are compared directly: every fact on every component
    of the record, the candidate's own removed from the preview."""
    added = collections.Counter(
        (f"{r['key'][0]}/{r['key'][1]}", canon(r["payload"])) for r in facts
    )

    def visible(index: Any) -> collections.Counter[tuple[str, str]]:
        seen: collections.Counter[tuple[str, str]] = collections.Counter()
        for key in (RAGE_REC,):
            record = index.records.get(key)
            assert record is not None, key
            for comp in record.components:
                for f in comp.facts:
                    seen[
                        (f"{key}/{comp.semantic_key}", canon(fact_payload(f.fact)))
                    ] += 1
        return seen

    return {
        "every_other_fact_on_the_touched_record_identical": visible(old)
        == visible(new) - added
        and visible(new) == visible(old) + added,
        "facts_seen_before_after": [
            sum(visible(old).values()),
            sum(visible(new).values()),
        ],
    }


def selection(preview: AcceptedInputs, facts: list[Any]) -> dict[str, Any]:
    """Recorded C17 is still the selected, certified successor under the
    schema-30 build, what the delivered readers see, and what a recording of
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
    c17 = sha(SUCCESSOR.read_bytes())
    out: dict[str, Any] = {
        "selected_is_recorded_c17_byte_for_byte": serialize_accepted_inputs(selected)
        == SUCCESSOR.read_bytes(),
        "selected_declares_schema_29_under_the_schema_30_build": (
            selected.oracle.schema_version,
            selected.oracle.schema_hash,
        )
        == BASE_SCHEMA,
        "selected_oracle_identity": oracle_identity(selected.oracle),
        "c17_not_superseded": c17 not in SUPERSEDED_ORACLE_SHA256,
        "c17_is_the_only_unsuperseded_claimant": [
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
        and not any("c18" in n.lower() for n in oracle_files()),
        "certified_release": [str(x) for x in CERTIFIED_RELEASE],
        "selector_files_sha256": {
            f: sha((REPO / f).read_bytes()) for f in SELECTOR_FILES
        },
    }
    for tag, inputs in (("c17", selected), ("preview", preview)):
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
    assert sel["selected_is_recorded_c17_byte_for_byte"] and sel["c17_not_superseded"]
    assert sel["selected_declares_schema_29_under_the_schema_30_build"]
    assert sel["selected_oracle_identity"] == BASE_ORACLE_IDENTITY
    assert sel["c17_is_the_only_unsuperseded_claimant"]
    assert sel["preview_not_in_committed_oracles"]
    assert sel["certified_release"][2] == BASE_PROJECTION
    assert sel["c17"]["equals_certified_release"]
    assert "incompatible_certification" not in sel["c17"]["certify"].values()
    assert not sel["preview"]["equals_certified_release"]
    assert set(sel["preview"]["certify"].values()) == {"incompatible_certification"}
    r = sel["readers"]
    assert r["every_other_fact_on_the_touched_record_identical"], r
    assert sel["records_with_changed_components"] == [RAGE_REC]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--classes", type=Path, required=True)
    parser.add_argument("--dry", action="store_true")
    parser.add_argument(
        "--candidate", type=Path, help="dry run only: a C18 candidate to parse"
    )
    args = parser.parse_args()
    if args.candidate is not None and not args.dry:
        raise SystemExit("--candidate is for --dry only; a build reads c18.json")
    missing = unbound()
    if missing and not args.dry:
        raise SystemExit(
            f"refusing to build: {', '.join(missing)} still {UNBOUND!r}. Bind "
            "them from recorded C17 and c18.json (README, 'Remaining inputs')"
        )
    if not missing and not SUCCESSOR.exists():
        raise SystemExit(f"recorded C17 not found: {SUCCESSOR.name}")
    path = args.candidate if args.candidate is not None else C18
    if not path.exists():
        raise SystemExit(f"candidate not found: {path} (is C17 recorded yet?)")
    t0 = time.monotonic()
    bind_candidate(path, args.dry)
    for p, digest in PINS.items():
        if digest != UNBOUND:
            assert sha(p.read_bytes()) == digest, p
    oracles_before = oracle_files()
    selectors_before = {f: sha((REPO / f).read_bytes()) for f in SELECTOR_FILES}
    accepted = private_inputs(args.inputs, args.classes)
    swept = sweep()
    assert_swept(swept)
    facts = rows()
    base = None
    if not missing:
        assert sha(SUCCESSOR.read_bytes()) == BASE_SHA256
        base = load_accepted_inputs(SUCCESSOR)
        if not CANDIDATE.get("dry_run_base"):
            assert CANDIDATE["anchored_successor_sha256"] == BASE_SHA256
        assert (base.oracle.schema_version, base.oracle.schema_hash) == BASE_SCHEMA
        assert oracle_identity(base.oracle) == BASE_ORACLE_IDENTITY
    built = build(base, accepted, facts)
    if args.dry:
        print(
            json.dumps(
                {
                    "dry": "candidate parse, sweep and span search only",
                    "candidate": path.name,
                    "dry_run_base": bool(CANDIDATE.get("dry_run_base")),
                    "unbound": missing,
                    "sweep": swept,
                    **{b: v[2] for b, v in built.items()},
                },
                indent=1,
            )
        )
        return
    assert base is not None
    rendered = {b: render(v[1]).encode("utf-8") for b, v in built.items()}
    preview = chain(base, built)
    data = serialize_accepted_inputs(preview)
    print("built", round(time.monotonic() - t0), "s", flush=True)
    print("preview", emit(PREVIEW, data), sha(data), flush=True)
    for b, text in rendered.items():
        path = HERE / f"preview/{b}-C18-PROPOSAL.json"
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
            "sha256": PINS[SUCCESSOR],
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
    for private in (args.inputs, args.classes, REPO):
        if private.resolve().as_posix() in text or str(private.resolve()) in text:
            raise AssertionError("a private or absolute path reached the report")
    # Not evidence: the unasserted report, so a failed proof can be read.
    (PREVIEW.parent / "c18-preview.unasserted.json").write_text(text, "utf-8")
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
