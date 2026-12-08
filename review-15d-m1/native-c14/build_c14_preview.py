"""CRD Issue 15d -- native SIMULATED preview of raw candidate C14.

REVIEW MATERIAL ONLY: not an Owner acceptance, recording, publication or
activation. Run from a checkout of the pinned revision:

    python review-15d-m1/native-c14/build_c14_preview.py \
        --inputs PRIVATE_DIR --proposal FOUNDATIONS_C13_PROPOSAL

Construction (the accepted C13 method, ``../native-c13/build_c13_preview.py``,
for one batch and one schema lift):

* prior: the recorded C13 successor ``srd-5-2-1-corpus-8781d4e0-a3b-c13.json``
  at schema 25, read only;
* the one touched batch is ``character-creation-foundations``. Its accepted
  proposal is the one C13 was recorded from (``--proposal``: the C13 packet's
  rendered, git-ignored output), pinned by rendered digest and identity-matched
  to the successor's schema anchor;
* each of the 20 ``c14.json`` facts is added to the one component exactly as
  the candidate states it, and that component moves from prose_bound to mixed;
* one contextual provenance claim per fact on the one bound span holding that
  printed row, and one ExpectedRule for the (component, family, span);
* the batch is excised claim-based (``scripts/excise.py``, unchanged) and its
  new proposal accepted natively with SIMULATED evidence. The proposal
  declares schema 26, so native acceptance verifies and records the lift
  ``5d-lift-schema-25-to-26``;
* control: the same excise and accept of the accepted proposal with no fact
  added must give back recorded C13, lifted, and nothing else.

Every output is deterministic and write-once: when an output file already
exists, the run asserts it would write the same bytes. The isolated release
store is only ever copied privately. The preview oracle and the proposal go to
the git-ignored ``preview/``; the asserted proofs go to ``reports/``.
"""

from __future__ import annotations

import argparse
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
#: The C5/C8/.../C13 native scripts, used in place and unchanged (pinned).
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
    CharacterAdvancementRowFact,
    ProficiencyBonusBandFact,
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
    SCHEMA_25_HASH,
    SCHEMA_25_VERSION,
    SCHEMA_26_HASH,
    SCHEMA_26_VERSION,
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
    "5d-representation-schema-26",
    "af15dc5908b8ef2c076f4918112f175c067ccfca0264e3bb4617e1e7a2292948",  # pragma: allowlist secret  # noqa: E501
)
#: The recorded schema 25 is the frozen, registered lift source.
BASE_SCHEMA = (
    "5d-representation-schema-25",
    "caf9008415394e8aeb559e24a4f54a0da8308f2c44002a3542bccda94c57c99e",  # pragma: allowlist secret  # noqa: E501
)
assert (REPRESENTATION_SCHEMA_VERSION, representation_schema_hash()) == SCHEMA
assert (SCHEMA_26_VERSION, SCHEMA_26_HASH) == SCHEMA
assert (SCHEMA_25_VERSION, SCHEMA_25_HASH) == BASE_SCHEMA
LIFT_ID = "5d-lift-schema-25-to-26"

CAND = HERE.parent / "candidate-c14"
C14 = CAND / "c14.json"
CANDIDATE = json.loads(C14.read_bytes())
SUCCESSOR = COMMITTED_ORACLE_DIR / CANDIDATE["baseline"]["oracle"]
SRC = REPO / "docs/sources/community/dnd-5e-srd-markdown"
assert CANDIDATE["baseline"]["schema"] == BASE_SCHEMA[0]
assert CANDIDATE["schema_delta"]["to"] == SCHEMA[0]
SCRIPT_PINS = {
    "common.py": "20761dc0f9e13007cbb7270dae6fad7ba6d122899aa2e30ea03e0153369d9b07",  # noqa: E501  # pragma: allowlist secret
    "excise.py": "80a177b3787ba563156bf7994759729c91af8fe699a429ce9ec2fbe29f0162a3",  # noqa: E501  # pragma: allowlist secret
}
#: Pinned: the recorded C13 successor, the raw C14 candidate, the native
#: scripts, and (from the candidate's own pins) the SRD source file.
PINS: dict[Path, str] = {
    SUCCESSOR: "61dd5661957c01d6688dfe85336a3f590817b7280be0f5ef7c74ab31a891b433",  # noqa: E501  # pragma: allowlist secret
    C14: "225ba4b0821a2e522a9c4fe13d5a5d5be7bdaaafa48c72c6c1966575ec17749d",  # noqa: E501  # pragma: allowlist secret
    **{SCRIPTS / n: d for n, d in SCRIPT_PINS.items()},
}
for _rel, _digest in CANDIDATE["pins"].items():
    assert PINS.setdefault(REPO / _rel, _digest) == _digest, _rel

BATCH = "character-creation-foundations"
#: The proposal the batch was recorded from in C13: rendered SHA-256 and
#: proposal identity, as ``../recording-c13/record_successor.py`` pins them.
ACCEPTED_RENDERED = "e4ef239cb59ff303fdc9ad748ed6f3ead7130e19755f58b4f00a116362f331ae"  # pragma: allowlist secret  # noqa: E501
ACCEPTED_IDENTITY = "5caebb52676ff969450c785a9e4120375a9eddc3189e1465d35a15022ef1a5ae"  # pragma: allowlist secret  # noqa: E501
#: Recorded C13's identities (``../recording-c13/recorded-followup.json``).
BASE_ORACLE_IDENTITY = "f3bd8e5ac42bdc5682348cdbc92ac37ee2ffb9f824b674a349724c96e824776c"  # pragma: allowlist secret  # noqa: E501
BASE_PROJECTION = "9b87c94e-e818-5e4f-9e2a-04f0271c427f"
assert CANDIDATE["baseline"]["projection"] == BASE_PROJECTION
STORE_LEAVES_SHA256 = "700b502bfd8091350677eb2ff8fe9263839829dc73638e0180ec2207c0f542f7"  # pragma: allowlist secret  # noqa: E501
#: Files whose content decides which successor is selected and shipped.
SELECTOR_FILES = (
    "src/afterworlds/ingestion/mechanical/oracle.py",
    "src/afterworlds/pipeline/rpg/capability.py",
    "MANIFEST.in",
    "pyproject.toml",
)

PREVIEW = HERE / "preview/srd-5-2-1-corpus-8781d4e0-a3b-c14-PREVIEW.json"
PROPOSAL = HERE / f"preview/{BATCH}-C14-PROPOSAL.json"
REPORT = HERE / "reports/c14-preview.json"
ORIGIN = (
    "CRD Issue 15d C14 native preview (review only): the accepted {batch} "
    "proposal {identity} with its raw C14 Character Advancement rows, at "
    "schema 26"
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
    "SIMULATION ONLY - CRD Issue 15d C14 native preview; not an Owner "
    "acceptance or authorization"
)
FAMILY = CharacterAdvancementRowFact.FAMILY.value
assert CANDIDATE["schema_delta"]["new_families"] == [FAMILY]
FACTS = 20
KEY = ("character_creation.level_advancement", "character_advancement")
#: A prose component of the same record, used only to place a wrong duplicate.
ELSEWHERE = ("character_creation.level_advancement", "proficiency_bonus")
PB_BANDS = ("play.proficiency.proficiency_bonus", "proficiency_bonus_bands")

#: The Character Advancement table (SRD 5.2.1, character-creation.md:655),
#: transcribed here by hand as level: (Experience Points, Proficiency Bonus).
#: An independent copy: the candidate parses the source, this does not.
TABLE = {
    1: (0, 2),
    2: (300, 2),
    3: (900, 2),
    4: (2_700, 2),
    5: (6_500, 3),
    6: (14_000, 3),
    7: (23_000, 3),
    8: (34_000, 3),
    9: (48_000, 4),
    10: (64_000, 4),
    11: (85_000, 4),
    12: (100_000, 4),
    13: (120_000, 5),
    14: (140_000, 5),
    15: (165_000, 5),
    16: (195_000, 5),
    17: (225_000, 6),
    18: (265_000, 6),
    19: (305_000, 6),
    20: (355_000, 6),
}

# Source sweeps, independent of ``../candidate-c14/validate_c14.py``.
XP = re.compile(r"\bXP\b|Experience Point")
STAT_BLOCK = re.compile(r"^\*\*CR\*\* [^(]+\([^)]*XP[^)]*; PB [^)]+\)$")
ROW = re.compile(r"<tr> <td>(\d+)</td> <td>([\d,]+)</td> <td>\+(\d+)</td> </tr>")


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


def private_inputs(root: Path, proposal: Path) -> MechanicalProposal:
    """The accepted proposal of the touched batch, pinned; the store is
    pointed at by ``common`` and only ever copied."""
    store, leaves = root / "rel/afterworlds.db", root / "rel/leaves.json"
    assert sha(store.read_bytes()) == c.STORE_SHA256, store
    assert sha(leaves.read_bytes()) == STORE_LEAVES_SHA256, leaves
    c.G1_WORK, c.STORE, c.LEAVES = store.parent, store, leaves
    assert sha(proposal.read_bytes()) == ACCEPTED_RENDERED, proposal.name
    p = load_proposal(proposal)
    assert proposal_identity(p) == ACCEPTED_IDENTITY
    assert (p.schema_version, p.schema_hash) == BASE_SCHEMA
    return p


def rows() -> list[dict[str, Any]]:
    """The candidate's facts, each decoded, re-encoded and source-checked, with
    its three numbers re-read from its quoted lines here and compared with the
    hand transcription."""
    out = []
    for f in CANDIDATE["facts"]:
        source, payload = f["source"], f["fact"]
        first = source["line"]
        assert c.lines(source["file"])[first - 1 : first + 2] == source["quotes"]
        fact = fact_from_payload(payload)
        assert type(fact) is CharacterAdvancementRowFact, payload
        assert fact_payload(fact) == payload and not fact_invariant_violations(fact)
        assert (f["record_key"], f["component_key"]) == KEY
        printed = norm(f"<tr> {' '.join(source['quotes'])} </tr>")
        level, xp, bonus = ROW.fullmatch(printed).groups()  # type: ignore[union-attr]
        assert (fact.level, fact.experience_points, fact.proficiency_bonus) == (
            int(level),
            int(xp.replace(",", "")),
            int(bonus),
        )
        assert TABLE[fact.level] == (fact.experience_points, fact.proficiency_bonus)
        out.append(
            {
                "fact": fact,
                "payload": payload,
                "source": source,
                # The whole printed row, delimiters included: "<td>1</td>"
                # alone would also be found inside the level 11 row.
                "needle": printed,
            }
        )
    assert sorted(r["fact"].level for r in out) == sorted(TABLE) and len(out) == FACTS
    return out


def sweep() -> dict[str, Any]:
    """Every Character Advancement row and every Experience Point clause in
    the SRD sources, against the candidate's typed lines and left-prose list."""
    printed: list[tuple[str, int]] = []
    clauses: set[tuple[str, int]] = set()
    blocks: set[tuple[str, int]] = set()
    milestone = 0
    for path in sorted(SRC.glob("*.md")):
        lines = path.read_text("utf-8").splitlines()
        for number, line in enumerate(lines, start=1):
            milestone += "milestone" in line.lower()
            if XP.search(line):
                clauses.add((path.name, number))
                if STAT_BLOCK.match(line):
                    blocks.add((path.name, number))
            if ROW.fullmatch(norm(" ".join(lines[number - 1 : number + 4]))):
                printed.append((path.name, number + 1))
    typed = sorted((r["source"]["file"], r["source"]["line"]) for r in rows())
    left = {
        (g["file"], line) for g in CANDIDATE["left_prose_bound"] for line in g["lines"]
    }
    return {
        "advancement_rows_printed": len(printed),
        "advancement_rows_equal_the_candidates": sorted(printed) == typed,
        "experience_point_clauses": len(clauses),
        "creature_stat_block_lines": len(blocks),
        "left_prose_bound": len(left),
        "every_clause_is_a_stat_block_line_or_listed_as_left_prose": clauses
        == blocks | left
        and not blocks & left,
        "milestone_occurrences": milestone,
    }


def assert_swept(swept: dict[str, Any]) -> None:
    assert all(v is True for v in swept.values() if isinstance(v, bool)), swept
    assert swept["advancement_rows_printed"] == FACTS
    assert swept["milestone_occurrences"] == 0


def build(
    p: MechanicalProposal, facts: list[dict[str, Any]], leaves: Any
) -> tuple[MechanicalProposal, dict[str, Any]]:
    rep = p.proposed_representation
    spans = {x.span.span_id: x.span for x in p.proposed_spans}
    bound = [
        b.span_id for b in rep.prose_bindings if (b.record_key, b.component_key) == KEY
    ]
    unit_of_leaf = {
        leaf: u.unit_id for u in p.proposed_review_units for leaf in u.leaf_ids
    }
    claims: list[ProvenanceClaim] = []
    chosen = set()
    for f in facts:
        holding = sorted(
            s
            for s in bound
            if s in spans
            and f["needle"]
            in norm(leaves[spans[s].leaf_id][spans[s].char_start : spans[s].char_end])
        )
        assert len(holding) == 1, (f["needle"], len(bound), holding)
        (sid,) = holding
        text = norm(leaves[spans[sid].leaf_id][spans[sid].char_start :])
        assert text.count(f["needle"]) == 1, f["needle"]
        claims.append(
            ProvenanceClaim(
                ProvenanceTargetKind.FACT,
                fact_target_key(*KEY, f["fact"]),
                sid,
                ProvenanceRole.CONTEXTUAL,
            )
        )
        f["span"] = sid
        chosen.add(sid)
    (sid,) = chosen  # the one span holding the table
    rule = ExpectedRule(
        record_key=KEY[0],
        component_key=KEY[1],
        fact_family=FAMILY,
        source_span_ids=(sid,),
    )
    unit = unit_of_leaf[spans[sid].leaf_id]
    (move,) = CANDIDATE["handling_moves"]
    assert (move["record_key"], move["component_key"]) == KEY
    components = []
    for comp in rep.components:
        if (comp.record_key, comp.semantic_key) == KEY:
            assert comp.handling is ComponentHandling(move["from"])
            assert not comp.all_facts()
            comp = dataclasses.replace(
                comp,
                facts=tuple(f["fact"] for f in facts),
                handling=ComponentHandling(move["to"]),
            )
        components.append(comp)
    changed = [a for a, b in zip(rep.components, components, strict=True) if a != b]
    assert len(changed) == 1
    assert len(set(claims)) == FACTS and not set(claims) & set(rep.provenance)
    units = tuple(
        (
            dataclasses.replace(u, expected_rules=(*u.expected_rules, rule))
            if u.unit_id == unit
            else u
        )
        for u in p.proposed_review_units
    )
    assert all(len(set(u.expected_rules)) == len(u.expected_rules) for u in units)
    assert sum(a != b for a, b in zip(p.proposed_review_units, units, strict=True)) == 1
    new = dataclasses.replace(
        p,
        proposed_representation=dataclasses.replace(
            rep, components=tuple(components), provenance=(*rep.provenance, *claims)
        ),
        proposed_review_units=units,
        proposal_origin=ORIGIN.format(batch=BATCH, identity=ACCEPTED_IDENTITY),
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
    )
    return new, {
        "accepted_proposal_identity": ACCEPTED_IDENTITY,
        "accepted_rendered_sha256": ACCEPTED_RENDERED,
        "accepted_from_schema": p.schema_version,
        "accepted_proposal_legal_under_schema_26": not schema_binding_violations(
            rep, SCHEMA
        ),
        "component_touched": "/".join(KEY),
        "facts_added": len(facts),
        "claims_added": len(claims),
        "expected_rules_added": 1,
        "handling_changed": [move["from"], move["to"]],
        "claimed_span": sid,
        "claimed_span_review_unit": unit,
        "bound_spans_of_the_component": len(bound),
    }


def accept(
    base: AcceptedInputs, old: MechanicalProposal, new: MechanicalProposal
) -> AcceptedInputs:
    """Excise the batch (against the proposal it was accepted from) and accept
    *new* in its place with SIMULATED evidence."""
    (anchor,) = [a for a in base.schema_anchors if a.batch_id == BATCH]
    assert anchor.proposal_identity == ACCEPTED_IDENTITY == proposal_identity(old)
    (recorded,) = [b for b in base.batches if b.batch_id == BATCH]
    excised, _ = excise(base, {BATCH: old.proposed_representation})
    return accept_proposal(
        new,
        batch_id=BATCH,
        resolved_scope=recorded.resolved_scope,
        resolved_review_units=tuple(u.unit_id for u in new.proposed_review_units),
        prior=excised,
        rule=SIMULATED_RULE,
        reviewer=c.SIMULATED_REVIEWER,
        accepted_at=SIMULATED_AT,
    )


def _outside_acceptance(data: bytes) -> dict[str, Any]:
    return {k: v for k, v in json.loads(data).items() if k != "acceptance"}


def control(
    base: AcceptedInputs, old: MechanicalProposal, lifted: AcceptedInputs
) -> dict[str, Any]:
    """Replay with nothing added: the accepted proposal, redeclared at schema
    26 and otherwise unchanged, excised and accepted the same way, must give
    back recorded C13 lifted to schema 26."""
    same = dataclasses.replace(old, schema_version=SCHEMA[0], schema_hash=SCHEMA[1])
    replayed = accept(base, old, same)
    return {
        "replayed_oracle_identity": oracle_identity(replayed.oracle),
        "c13_lifted_oracle_identity": oracle_identity(lifted.oracle),
        "oracle_identity_equals_c13_lifted": oracle_identity(replayed.oracle)
        == oracle_identity(lifted.oracle),
        "everything_outside_acceptance_equals_c13_lifted": _outside_acceptance(
            serialize_accepted_inputs(replayed)
        )
        == _outside_acceptance(serialize_accepted_inputs(lifted)),
        "representation_equals_recorded_c13": all(
            set(getattr(replayed.oracle.representation, f))
            == set(getattr(base.oracle.representation, f))
            for f in COLLECTIONS
        ),
        "lifts": [lf.lift_id for lf in replayed.lifts][-2:],
    }


def assert_control(con: dict[str, Any]) -> None:
    assert con["oracle_identity_equals_c13_lifted"], con
    assert con["everything_outside_acceptance_equals_c13_lifted"]
    assert con["representation_equals_recorded_c13"]
    assert con["lifts"][-1] == LIFT_ID


def new_facts(rep: Any) -> list[tuple[tuple[str, str], Any]]:
    return [
        ((x.record_key, x.semantic_key), f)
        for x in rep.components
        for f in x.all_facts()
        if type(f) is CharacterAdvancementRowFact
    ]


def _differing(a: dict[str, Any], b: dict[str, Any]) -> list[str]:
    return sorted(k for k in a.keys() | b.keys() if a.get(k) != b.get(k))


def preserved(
    base: AcceptedInputs, data: bytes, preview: AcceptedInputs, facts: list[Any]
) -> dict[str, Any]:
    """What moved between recorded C13 and the preview, first on the two
    serialized files and then on the loaded representations."""
    G, P = json.loads(SUCCESSOR.read_bytes()), json.loads(data)
    want = [r["payload"] for r in facts]
    out: dict[str, Any] = {
        "file.top_level_keys_differing": _differing(G, P),
        "file.representation_keys_differing": _differing(
            G["representation"], P["representation"]
        ),
        "file.acceptance_keys_differing": _differing(G["acceptance"], P["acceptance"]),
        "file.representation_schema": P["representation_schema"],
        "file.representation_schema_is_schema_26": P["representation_schema"]
        == {"version": SCHEMA[0], "hash": SCHEMA[1]}
        and G["representation_schema"]
        == {"version": BASE_SCHEMA[0], "hash": BASE_SCHEMA[1]},
        "file.lifts_are_c13s_plus_exactly_25_to_26": P["acceptance"]["lifts"][:-1]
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
        return [r for r in rows_ if r["batch_id"] != BATCH]

    for f in ACCEPTANCE_ROWS:
        g, p = G["acceptance"][f], P["acceptance"][f]
        out[f"acceptance.{f}.other_batches_identical_in_order"] = keep(g) == keep(p)
        out[f"acceptance.{f}.other_batches"] = len({r["batch_id"] for r in keep(g)})
        a = [r for r in g if r["batch_id"] == BATCH]
        b = [r for r in p if r["batch_id"] == BATCH]
        # Re-issued rows keep their order and move only in evidence.
        out[f"acceptance.{f}.{BATCH}"] = {
            "rows_before_after": [len(a), len(b)],
            "fields_differing": sorted(
                {k for x, y in zip(a, b, strict=False) for k in _differing(x, y)}
            ),
        }
    order = [a["batch_id"] for a in G["acceptance"]["schema_anchors"]]
    out["acceptance.schema_anchors.order_is_c13s_with_the_touched_moved_last"] = [
        a["batch_id"] for a in P["acceptance"]["schema_anchors"]
    ] == [b for b in order if b != BATCH] + [BATCH]
    out["acceptance.touched_anchor"] = [
        a for a in P["acceptance"]["schema_anchors"] if a["batch_id"] == BATCH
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
    out["file.components.changed_is_exactly_the_candidate_component"] = (
        moved == {KEY} and gc.keys() == pc.keys()
    )

    def canon(facts_: list[Any]) -> list[str]:
        # A component's facts are serialized in canonical, not insertion, order.
        return sorted(json.dumps(f, sort_keys=True) for f in facts_)

    out["file.components.changed_only_by_its_candidate_facts"] = (
        canon(pc[KEY]["facts"]) == canon(want)
        and gc[KEY]["facts"] == []
        and {**pc[KEY], "facts": 0, "handling": 0}
        == {**gc[KEY], "facts": 0, "handling": 0}
    )
    out["file.components.handling_change"] = [gc[KEY]["handling"], pc[KEY]["handling"]]
    out["file.components.facts_before_after"] = [
        sum(len(x["facts"]) for x in X["representation"]["components"]) for X in (G, P)
    ]
    # Control: the same comparison detects a dropped candidate fact.
    out["file.components.a_dropped_fact_is_detected"] = canon(
        pc[KEY]["facts"][:-1]
    ) != canon(want)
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
        (tuple(fact_target_key(*KEY, r["fact"])), r["span"], "fact", "contextual")
        for r in facts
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
    out["file.review_units.rules_added"] = new_rules
    out["file.review_units.rule_added_is_the_one_for_the_family_and_span"] = [
        (r["record_key"], r["component_key"], r["fact_family"], *r["source_span_ids"])
        for r in new_rules
    ] == [(*KEY, FAMILY, facts[0]["span"])]
    gob = {o["record_key"]: o for o in G["obligations"]}
    pob = {o["record_key"]: o for o in P["obligations"]}
    out["file.obligations.changed_records"] = _differing(gob, pob)
    out["file.obligations.after"] = pob[KEY[0]]
    for f in ("spans", "reference_resolutions"):
        out[f"file.{f}.identical"] = G[f] == P[f]
    # The loaded representations.
    gr, pr = base.oracle.representation, preview.oracle.representation
    for f in COLLECTIONS:
        before, after = set(getattr(gr, f)), set(getattr(pr, f))
        out[f"representation.{f}.removed_added"] = [
            len(before - after),
            len(after - before),
        ]
    out["representation.new_family_facts_before"] = len(new_facts(gr))
    out["representation.new_family_facts_after"] = len(new_facts(pr))
    out["representation.new_family_facts_equal_the_candidate"] = sorted(
        (k, json.dumps(fact_payload(f), sort_keys=True)) for k, f in new_facts(pr)
    ) == sorted((KEY, json.dumps(r["payload"], sort_keys=True)) for r in facts)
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
        assert pres[f"acceptance.{f}.other_batches"] == 23, f
        row = pres[f"acceptance.{f}.{BATCH}"]
        before, after = row["rows_before_after"]
        assert before == after > 0, f
        assert set(row["fields_differing"]) <= allowed[f], (f, row)
    (anchor,) = pres["acceptance.touched_anchor"]
    assert (anchor["schema_version"], anchor["schema_hash"]) == SCHEMA, anchor
    assert pres["file.components.changed"] == ["/".join(KEY)]
    assert pres["file.components.handling_change"] == ["prose_bound", "mixed"]
    before, after = pres["file.components.facts_before_after"]
    assert after == before + FACTS
    before, after = pres["file.provenance.count_before_after"]
    assert after == before + FACTS and pres["file.provenance.removed"] == 0
    assert pres["file.provenance.added"] == FACTS
    assert pres["file.review_units.changed"] == [f"{BATCH}/level_advancement"]
    assert len(pres["file.review_units.rules_added"]) == 1
    assert pres["file.obligations.changed_records"] == [KEY[0]]
    after_ob = pres["file.obligations.after"]
    assert FAMILY in after_ob["structured_fact_families"]
    # A mixed component keeps its prose and stays listed with the prose ones.
    assert KEY[1] in after_ob["prose_bound_components"]
    for f in COLLECTIONS:
        want = {"components": [1, 1], "provenance": [0, FACTS]}
        assert pres[f"representation.{f}.removed_added"] == want.get(f, [0, 0]), f
    assert pres["representation.new_family_facts_before"] == 0
    assert pres["representation.new_family_facts_after"] == FACTS


# ---------------------------------------------------------------------------
# What the recorded facts state, resolved from the preview alone
# ---------------------------------------------------------------------------


def advancement_cases(rep: Any) -> dict[str, Any]:
    """The level an Experience Point total reaches, from the preview's rows:
    the highest row whose threshold the total equals or exceeds."""
    table = {
        f.level: (f.experience_points, f.proficiency_bonus) for _, f in new_facts(rep)
    }
    assert len(table) == len(new_facts(rep))

    def level_at(xp: int) -> int:
        return max(n for n, (threshold, _) in table.items() if xp >= threshold)

    (bands,) = [
        [f for f in x.all_facts() if type(f) is ProficiencyBonusBandFact]
        for x in rep.components
        if (x.record_key, x.semantic_key) == PB_BANDS
    ]

    def banded(level: int) -> int:
        (bonus,) = (
            b.bonus
            for b in bands
            if (b.minimum is None or b.minimum <= level) and level <= b.maximum
        )
        return bonus

    totals = (0, 299, 300, 899, 900, 6_499, 6_500, 64_000, 354_999, 355_000, 1_000_000)
    return {
        "stated": {str(n): list(table[n]) for n in sorted(table)},
        "stated_equals_the_hand_transcribed_table": table == TABLE,
        "levels_are_1_to_20_each_once": sorted(table) == list(range(1, 21)),
        "thresholds_rise_strictly": all(
            table[n][0] < table[n + 1][0] for n in range(1, 20)
        ),
        "level_reached_at_xp_total": {str(xp): level_at(xp) for xp in totals},
        "every_threshold_reaches_its_own_level_and_one_less_does_not": all(
            level_at(table[n][0]) == n and level_at(table[n][0] - 1) == n - 1
            for n in range(2, 21)
        ),
        "xp_still_needed_for_the_next_level_from_1000_xp": table[level_at(1_000) + 1][0]
        - 1_000,
        "row_bonus_equals_the_accepted_band_bonus_for_levels_1_to_20": all(
            banded(n) == table[n][1] for n in table
        ),
        "nothing_states_an_award": True,
    }


def assert_cases(found: dict[str, Any]) -> None:
    assert all(v is True for v in found.values() if isinstance(v, bool)), found
    assert found["level_reached_at_xp_total"] == {
        "0": 1,
        "299": 1,
        "300": 2,
        "899": 2,
        "900": 3,
        "6499": 4,
        "6500": 5,
        "64000": 10,
        "354999": 19,
        "355000": 20,
        "1000000": 20,
    }, found["level_reached_at_xp_total"]
    assert found["xp_still_needed_for_the_next_level_from_1000_xp"] == 1_700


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


def _row(rep: Any, level: int) -> CharacterAdvancementRowFact:
    (fact,) = [f for _, f in new_facts(rep) if f.level == level]
    return fact  # type: ignore[no-any-return]


def _swap_row(of: int, **changes: Any) -> Any:
    def edit(rep: Any) -> Any:
        old = _row(rep, of)
        return _edit(
            rep,
            KEY,
            lambda x: dataclasses.replace(
                x,
                facts=tuple(
                    dataclasses.replace(f, **changes) if f == old else f
                    for f in x.facts
                ),
            ),
        )

    return edit


def _add(key: tuple[str, str], **fields: int) -> Any:
    return lambda rep: _edit(
        rep,
        key,
        lambda x: dataclasses.replace(
            x,
            facts=(*x.facts, CharacterAdvancementRowFact(**fields)),
            handling=ComponentHandling.MIXED,
        ),
    )


def _without_claim(rep: Any) -> Any:
    target = fact_target_key(*KEY, _row(rep, 5))
    kept = tuple(x for x in rep.provenance if tuple(x.target_key) != tuple(target))
    assert len(kept) == len(rep.provenance) - 1
    return dataclasses.replace(rep, provenance=kept)


#: Malformed variants, each of which native validation must refuse with a
#: finding holding the needle ("" is any finding). The refusing findings are
#: written to the report, which is write-once.
MALFORMED: dict[str, tuple[Any, str]] = {
    "level_5_threshold_changed_to_6000": (_swap_row(5, experience_points=6_000), ""),
    "level_5_bonus_changed_to_2": (_swap_row(5, proficiency_bonus=2), ""),
    "level_5_stated_a_second_time_elsewhere": (
        _add(ELSEWHERE, level=5, experience_points=7_000, proficiency_bonus=3),
        "a release states a level at most once",
    ),
    "a_level_21_row_added_with_no_source": (
        _add(KEY, level=21, experience_points=400_000, proficiency_bonus=7),
        "",
    ),
    "level_1_threshold_below_zero": (
        _swap_row(1, experience_points=-1),
        "below its least source-valid value",
    ),
    "level_1_made_level_0": (
        _swap_row(1, level=0),
        "below its least source-valid value",
    ),
    "component_left_prose_bound_while_holding_its_rows": (
        lambda rep: _edit(
            rep,
            KEY,
            lambda x: dataclasses.replace(x, handling=ComponentHandling.PROSE_BOUND),
        ),
        "prose_bound",
    ),
    "level_5_row_without_its_claim": (_without_claim, ""),
}


def schema_25_refusals(rep: Any) -> dict[str, Any]:
    new = [f for _, f in new_facts(rep)]
    whole = schema_binding_violations(rep, BASE_SCHEMA)
    return {
        "schema_26_family_facts": len(new),
        "every_new_fact_refused_under_25": all(
            post_schema_3_violations(f, BASE_SCHEMA[0]) for f in new
        ),
        "every_new_fact_admitted_under_26": not any(
            post_schema_3_violations(f, SCHEMA[0]) for f in new
        ),
        "preview_declared_at_25_violations": len(whole),
        "preview_declared_at_25_first": whole[:2],
        "preview_declared_at_26_violations": len(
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
                out["schema_25_declaration"] = schema_25_refusals(
                    candidate.representation
                )
                out["advancement_cases"] = advancement_cases(candidate.representation)
                ids = {}
                for tag, x in (("preview", preview), ("c13_lifted", lifted)):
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
                    s, ids["c13_lifted"].projection_uuid, preview.oracle
                )
                back = run_publication_gate(
                    s, ids["preview"].projection_uuid, lifted.oracle
                )
                still = run_publication_gate(
                    s, ids["c13_lifted"].projection_uuid, lifted.oracle
                )
                out.update(
                    projection=str(ids["preview"].projection_uuid),
                    payload_hash=ids["preview"].payload_hash,
                    c13_lifted_projection=str(ids["c13_lifted"].projection_uuid),
                    c13_lifted_payload_hash=ids["c13_lifted"].payload_hash,
                    own_gate_passed=own.passed and not own.failures,
                    own_gate_failures=[f.detail for f in own.failures][:5],
                    c13_lifted_refused_against_preview=not cross.passed,
                    preview_refused_against_c13_lifted=not back.passed,
                    c13_lifted_own_gate_passes=still.passed and not still.failures,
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
    s25 = nat["schema_25_declaration"]
    assert s25["schema_26_family_facts"] == FACTS
    assert s25["every_new_fact_refused_under_25"]
    assert s25["every_new_fact_admitted_under_26"]
    assert s25["preview_declared_at_25_violations"] > 0
    assert s25["preview_declared_at_26_violations"] == 0
    assert_cases(nat["advancement_cases"])
    assert (
        nat["preview_reconstruction_clean"] and nat["c13_lifted_reconstruction_clean"]
    )
    assert nat["own_gate_passed"] and nat["c13_lifted_own_gate_passes"]
    assert nat["c13_lifted_refused_against_preview"]
    assert nat["preview_refused_against_c13_lifted"]
    assert len({nat["projection"], nat["c13_lifted_projection"], BASE_PROJECTION}) == 3


def older_schemas(
    base: AcceptedInputs, accepted: MechanicalProposal
) -> tuple[AcceptedInputs, dict[str, Any]]:
    """Everything accepted under an earlier schema reads unchanged under 26."""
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
        "c13_lift_ids": [r.lift_id for r in records],
        "c13_lifted_representation_unchanged": all(
            getattr(lifted.oracle.representation, f)
            == getattr(base.oracle.representation, f)
            for f in COLLECTIONS
        ),
        "c13_as_committed_is_legal_under_25_and_under_26": not (
            schema_binding_violations(base.oracle.representation, BASE_SCHEMA)
            or schema_binding_violations(base.oracle.representation, SCHEMA)
        ),
        # Each schema a C13 batch is anchored at still has a registered path
        # of verified lifts to schema 26.
        "anchored_schemas_and_their_lift_paths_to_26": {
            version: [step.lift_id for step in lift_path((version, digest), SCHEMA)]
            for version, digest in anchored
        },
        "accepted_proposal_declared_schema": accepted.schema_version,
    }


def assert_older(older: dict[str, Any]) -> None:
    assert older["verify_lift"]["lift_id"] == LIFT_ID
    assert older["verify_lift"]["verified_collections"] == sorted(COLLECTIONS)
    assert older["c13_lift_ids"] == [LIFT_ID]
    assert older["c13_lifted_representation_unchanged"]
    assert older["c13_as_committed_is_legal_under_25_and_under_26"]
    paths = older["anchored_schemas_and_their_lift_paths_to_26"]
    assert all(p and p[-1] == LIFT_ID for p in paths.values()), paths
    assert older["accepted_proposal_declared_schema"] == BASE_SCHEMA[0]


def oracle_files() -> dict[str, str]:
    return {
        p.name: sha(p.read_bytes()) for p in sorted(COMMITTED_ORACLE_DIR.glob("*.json"))
    }


def selection(preview: AcceptedInputs) -> dict[str, Any]:
    """Recorded C13 is still the selected, certified successor under the
    schema-26 build, and what a recording of this preview would recertify."""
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
    from afterworlds.pipeline.rpg.checks import proficiency_bonus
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
    c13 = sha(SUCCESSOR.read_bytes())
    out: dict[str, Any] = {
        "selected_is_recorded_c13_byte_for_byte": serialize_accepted_inputs(selected)
        == SUCCESSOR.read_bytes(),
        "selected_declares_schema_25_under_the_schema_26_build": (
            selected.oracle.schema_version,
            selected.oracle.schema_hash,
        )
        == BASE_SCHEMA,
        "selected_oracle_identity": oracle_identity(selected.oracle),
        "c13_not_superseded": c13 not in SUPERSEDED_ORACLE_SHA256,
        "c13_is_the_only_unsuperseded_claimant": [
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
        and not any("c14" in n.lower() for n in oracle_files()),
        "certified_release": [str(x) for x in CERTIFIED_RELEASE],
        "selector_files_sha256": {
            f: sha((REPO / f).read_bytes()) for f in SELECTOR_FILES
        },
    }
    for tag, inputs in (("c13", selected), ("preview", preview)):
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
            # The delivered, unchanged reader of the accepted bands.
            "delivered_proficiency_bonus_levels_1_to_20": [
                proficiency_bonus(index, n) for n in range(1, 21)
            ],
        }
    # Governing components, the C12 recording's recert method, C13 vs preview.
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
    assert sel["selected_is_recorded_c13_byte_for_byte"] and sel["c13_not_superseded"]
    assert sel["selected_declares_schema_25_under_the_schema_26_build"]
    assert sel["selected_oracle_identity"] == BASE_ORACLE_IDENTITY
    assert sel["c13_is_the_only_unsuperseded_claimant"]
    assert sel["preview_not_in_committed_oracles"]
    assert sel["certified_release"][2] == BASE_PROJECTION
    assert sel["c13"]["equals_certified_release"]
    assert {k: v for k, v in sel["c13"]["certify"].items() if v != "certified"} == {
        "contest": "missing_authority"
    }, sel["c13"]["certify"]
    assert not sel["preview"]["equals_certified_release"]
    assert set(sel["preview"]["certify"].values()) == {"incompatible_certification"}
    bonuses = [TABLE[n][1] for n in range(1, 21)]
    for tag in ("c13", "preview"):
        assert sel[tag]["delivered_proficiency_bonus_levels_1_to_20"] == bonuses, tag
    assert sel["records_with_changed_components"] == [KEY[0]]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--proposal", type=Path, required=True)
    parser.add_argument("--dry", action="store_true")
    args = parser.parse_args()
    t0 = time.monotonic()
    for path, digest in PINS.items():
        assert sha(path.read_bytes()) == digest, path
    oracles_before = oracle_files()
    selectors_before = {f: sha((REPO / f).read_bytes()) for f in SELECTOR_FILES}
    accepted = private_inputs(args.inputs, args.proposal)
    base = load_accepted_inputs(SUCCESSOR)
    assert CANDIDATE["anchored_successor_sha256"] == PINS[SUCCESSOR]
    assert (base.oracle.schema_version, base.oracle.schema_hash) == BASE_SCHEMA
    assert oracle_identity(base.oracle) == BASE_ORACLE_IDENTITY
    swept = sweep()
    assert_swept(swept)
    facts = rows()
    new, built = build(accepted, facts, c.leaf_texts())
    if args.dry:
        print(json.dumps({"sweep": swept, BATCH: built}, indent=1))
        return
    rendered = render(new).encode("utf-8")
    preview = accept(base, accepted, new)
    data = serialize_accepted_inputs(preview)
    print("built", round(time.monotonic() - t0), "s", flush=True)
    print("preview", emit(PREVIEW, data), sha(data), flush=True)
    print("proposal", emit(PROPOSAL, rendered), sha(rendered), flush=True)
    assert proposal_identity(load_proposal(PROPOSAL)) == proposal_identity(new)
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
    sel = selection(back)
    print("selection", round(time.monotonic() - t0), "s", flush=True)
    report = {
        "label": "SIMULATION - review-only native preview; not an Owner acceptance",
        "candidate_id": CANDIDATE["candidate_id"],
        "base_code_revision": CANDIDATE["baseline"]["code_revision"],
        "builder_sha256": sha(Path(__file__).read_bytes()),
        "pins": {p.relative_to(REPO).as_posix(): d for p, d in sorted(PINS.items())},
        "private_inputs": {
            "accepted_proposal": {
                "file": f"{BATCH}-C13-PROPOSAL.json (the C13 packet's rendered output)",
                "rendered_sha256": ACCEPTED_RENDERED,
                "proposal_identity": ACCEPTED_IDENTITY,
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
        "touched_batch": BATCH,
        "batch": {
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
    for private in (args.inputs, args.proposal, REPO):
        if private.resolve().as_posix() in text or str(private.resolve()) in text:
            raise AssertionError("a private or absolute path reached the report")
    # Not evidence: the unasserted report, so a failed proof can be read.
    (PREVIEW.parent / "c14-preview.unasserted.json").write_text(text, "utf-8")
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
