"""CRD Issue 15d -- native SIMULATED preview of raw candidate C16.

REVIEW MATERIAL ONLY: not an Owner acceptance, recording, publication or
activation. Run from a checkout of the pinned revision:

    python review-15d-m1/native-c16/build_c16_preview.py --inputs PRIVATE_DIR \
        --proposals DIR [DIR ...]

``PRIVATE_DIR`` holds ``rel/afterworlds.db`` and ``rel/leaves.json``; each of
the four accepted proposals named in ``ACCEPTED`` is in exactly one ``DIR``
(``stage_c11_proposals.py`` stages the three C11 ones).

Construction (the C15 chain, ``../native-c15/``, over the four creature
batches C10 and C11 touched):

* prior: the recorded C15 successor ``srd-5-2-1-corpus-8781d4e0-a3b-c15.json``
  at schema 27, read only;
* four touched batches, in the successor's anchor order: ``spell-descriptions``
  (4), ``magic-items`` (2), ``animals`` (95) and ``monsters`` (235), one
  ``creature_experience_points`` fact on each of the 336 creature profiles.
  Each batch's accepted proposal is the one it was last recorded from, pinned
  by rendered digest and identity-matched to the successor's schema anchor:
  the first three from C11, ``monsters`` from C12;
* one contextual provenance claim per fact on the one bound span of its
  profile holding the printed CR line, and one ExpectedRule per (component,
  family, span);
* each batch is excised claim-based (``scripts/excise.py``, unchanged) and its
  new proposal accepted natively with SIMULATED evidence. The proposals
  declare schema 28, so native acceptance verifies and records the lift
  ``5d-lift-schema-27-to-28``;
* control: the same chain with nothing added gives back recorded C15, lifted.

Every output is deterministic and write-once. The isolated release store is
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
from fractions import Fraction
from pathlib import Path
from typing import Any
from uuid import UUID

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
#: The C5/C8/.../C15 native scripts, used in place and unchanged (pinned).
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
    CreatureChallengeFact,
    CreatureExperiencePointsFact,
    CreatureSizeFact,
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
    SCHEMA_27_HASH,
    SCHEMA_27_VERSION,
    SCHEMA_28_HASH,
    SCHEMA_28_VERSION,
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
    "5d-representation-schema-28",
    "bc74d62bff5d48f6a5ca3cb6e046a8b83461b5a02ac25887c08154a3d89c432d",  # pragma: allowlist secret  # noqa: E501
)
#: The recorded schema 27 is the frozen, registered lift source.
BASE_SCHEMA = (
    "5d-representation-schema-27",
    "66c262b0cb9b9ddcb1135c48c521279e0b00f3a5b0666ab1b920f5210072bf9c",  # pragma: allowlist secret  # noqa: E501
)
assert (REPRESENTATION_SCHEMA_VERSION, representation_schema_hash()) == SCHEMA
assert (SCHEMA_28_VERSION, SCHEMA_28_HASH) == SCHEMA
assert (SCHEMA_27_VERSION, SCHEMA_27_HASH) == BASE_SCHEMA
LIFT_ID = "5d-lift-schema-27-to-28"

CAND = HERE.parent / "candidate-c16"
C16 = CAND / "c16.json"
CANDIDATE = json.loads(C16.read_bytes())
SUCCESSOR = COMMITTED_ORACLE_DIR / CANDIDATE["baseline"]["oracle"]
SRC = REPO / "docs/sources/community/dnd-5e-srd-markdown"
assert CANDIDATE["baseline"]["schema"] == BASE_SCHEMA[0]
assert CANDIDATE["schema_delta"]["to"] == SCHEMA[0]
SCRIPT_PINS = {
    "common.py": "20761dc0f9e13007cbb7270dae6fad7ba6d122899aa2e30ea03e0153369d9b07",  # noqa: E501  # pragma: allowlist secret
    "excise.py": "80a177b3787ba563156bf7994759729c91af8fe699a429ce9ec2fbe29f0162a3",  # noqa: E501  # pragma: allowlist secret
}
#: Pinned: the recorded C15 successor, the raw C16 candidate, the native
#: scripts and (from the candidate's own pins) the SRD sources and the C10
#: correspondence.
PINS: dict[Path, str] = {
    SUCCESSOR: "f7e14a750e78110f67ae6a9eab98c1d679afb13077ee6d64a904bee1b0d53595",  # noqa: E501  # pragma: allowlist secret
    C16: "98a0be63fa5b5cc3714a911e5bac7eff9bb2a3bae498048125e42b64443a2e9e",  # noqa: E501  # pragma: allowlist secret
    **{SCRIPTS / n: d for n, d in SCRIPT_PINS.items()},
}
for _rel, _digest in CANDIDATE["pins"].items():
    assert PINS.setdefault(REPO / _rel, _digest) == _digest, _rel

#: The accepted proposal each touched batch was last recorded from: file name
#: under ``--inputs/proposals``, rendered SHA-256, proposal identity, declared
#: schema. In the successor's anchor order. The first three were last
#: recorded in C11 (``../recording-c11/record_successor.py`` pins them),
#: ``monsters`` in C12 (``../recording-c12/record_successor.py``).
ACCEPTED: dict[str, tuple[str, str, str, str]] = {
    "spell-descriptions": (
        "spell-descriptions-C11-PROPOSAL.json",
        "397040778ee010d43892f7a4524a0f82149d7202788251290b6bffd34971b7cb",  # pragma: allowlist secret  # noqa: E501
        "e02aa0f1d7332afc4fd64e65f9d562cdc70e71d7b22cc72435cf13a0b49b8b47",  # pragma: allowlist secret  # noqa: E501
        "5d-representation-schema-24",
    ),
    "magic-items": (
        "magic-items-C11-PROPOSAL.json",
        "bcb89f27efaf5b1e3e1f80dba544b01c07389e8d4bad603bf78d07ca49a89dd1",  # pragma: allowlist secret  # noqa: E501
        "cde88861804a72672f21f084678150e39b93f0dd53a777a8be1ef2ae1b04aaac",  # pragma: allowlist secret  # noqa: E501
        "5d-representation-schema-24",
    ),
    "animals": (
        "animals-C11-PROPOSAL.json",
        "26416b00fabeab51db1d6efbff20cb316beff81846c53a48e756dfc4b3b8b20c",  # pragma: allowlist secret  # noqa: E501
        "57442df9041428a59e44dfd72c19edde37a6a657b8dd8709cd2ddc82446068e2",  # pragma: allowlist secret  # noqa: E501
        "5d-representation-schema-24",
    ),
    "monsters": (
        "monsters-C12-PROPOSAL.json",
        "ac402ec0be70b367be85de0d14f671191ce0b35dab192e74e43c4c5b7524c93c",  # pragma: allowlist secret  # noqa: E501
        "41e7e0ddbe1c4f9b05e95282a270ab4b075e9b1ff70959de202b05996d7279fe",  # pragma: allowlist secret  # noqa: E501
        "5d-representation-schema-24",
    ),
}
#: Recorded C15's identities (``../recording-c15/recorded-followup.json``).
BASE_ORACLE_IDENTITY = "817e97bfdb3fef1b5f75e162f5a45bb4a015f6235d16583cc5d225c1e45804d6"  # pragma: allowlist secret  # noqa: E501
BASE_PROJECTION = "82d3eacc-a0b8-5110-98eb-d747789e942b"
assert CANDIDATE["baseline"]["projection"] == BASE_PROJECTION
STORE_LEAVES_SHA256 = "700b502bfd8091350677eb2ff8fe9263839829dc73638e0180ec2207c0f542f7"  # pragma: allowlist secret  # noqa: E501
#: Files whose content decides which successor is selected and shipped.
SELECTOR_FILES = (
    "src/afterworlds/ingestion/mechanical/oracle.py",
    "src/afterworlds/pipeline/rpg/capability.py",
    "MANIFEST.in",
    "pyproject.toml",
)

PREVIEW = HERE / "preview/srd-5-2-1-corpus-8781d4e0-a3b-c16-PREVIEW.json"
REPORT = HERE / "reports/c16-preview.json"
ORIGIN = (
    "CRD Issue 15d C16 native preview (review only): the accepted {batch} "
    "proposal {identity} with its raw C16 creature Experience Points, at "
    "schema 28"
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
SIMULATED_AT = "2026-12-08T00:00:00Z"
SIMULATED_RULE = (
    "SIMULATION ONLY - CRD Issue 15d C16 native preview; not an Owner "
    "acceptance or authorization"
)
NEW_TYPES = {CreatureExperiencePointsFact: 336}
FAMILIES = {cls.FAMILY.value: n for cls, n in NEW_TYPES.items()}
assert sorted(FAMILIES) == sorted(CANDIDATE["schema_delta"]["new_families"])
FACTS = COMPONENTS = 336
BY_BATCH = {"spell-descriptions": 4, "magic-items": 2, "animals": 95, "monsters": 235}
#: Monsters > Experience Points by Challenge Rating (``monsters.md``),
#: transcribed here by hand as CR: XP values. An independent copy: the
#: candidate parses the table, this does not.
TABLE: dict[str, tuple[int, ...]] = {
    "0": (0, 10), "1/8": (25,), "1/4": (50,), "1/2": (100,), "1": (200,),
    "2": (450,), "3": (700,), "4": (1100,), "5": (1800,), "6": (2300,),
    "7": (2900,), "8": (3900,), "9": (5000,), "10": (5900,), "11": (7200,),
    "12": (8400,), "13": (10000,), "14": (11500,), "15": (13000,),
    "16": (15000,), "17": (18000,), "18": (20000,), "19": (22000,),
    "20": (25000,), "21": (33000,), "22": (41000,), "23": (50000,),
    "24": (62000,), "25": (75000,), "26": (90000,), "27": (105000,),
    "28": (120000,), "29": (135000,), "30": (155000,),
}  # fmt: skip
ORDER = sorted(TABLE, key=Fraction)
ARCHMAGE = ("monsters.mages.archmage", "archmage")
#: The one printed value that is not the table's, kept as printed and
#: undecided (``../candidate-c16/reviewed.json``).
CONFLICTS = {ARCHMAGE: (8000, 8400)}
#: Accepted creature-profile families that must not move anywhere in the file.
UNMOVED_FAMILIES = (
    "creature_size",
    "creature_type",
    "creature_defense",
    "creature_speed",
    "creature_skills",
    "creature_initiative",
    "creature_ability_score",
    "creature_entry_usage",
    "summoned_creature_type",
    "character_advancement_row",
)
#: Independent of the candidate's own pattern.
CR_LINE = re.compile(r"\*\*CR\*\* (\S+) \(([^;]+); PB ([^)]+)\)")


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


def private_inputs(root: Path, dirs: list[Path]) -> dict[str, MechanicalProposal]:
    """The accepted proposals of the touched batches, each found by name in
    exactly one of *dirs* and pinned; the store is pointed at by ``common``
    and only ever copied."""
    store, leaves = root / "rel/afterworlds.db", root / "rel/leaves.json"
    assert sha(store.read_bytes()) == c.STORE_SHA256, store
    assert sha(leaves.read_bytes()) == STORE_LEAVES_SHA256, leaves
    c.G1_WORK, c.STORE, c.LEAVES = store.parent, store, leaves
    out = {}
    for batch, (name, rendered, identity, declared) in ACCEPTED.items():
        (path,) = [d / name for d in dirs if (d / name).exists()]
        assert sha(path.read_bytes()) == rendered, batch
        p = load_proposal(path)
        assert proposal_identity(p) == identity, batch
        assert p.schema_version == declared, (batch, p.schema_version)
        out[batch] = p
    return out


def printed(quote: str) -> tuple[str, int, int | None]:
    """CR, XP and in-lair XP re-read from a quoted line with this script's
    own pattern."""
    m = CR_LINE.fullmatch(quote)
    assert m, quote
    numbers = [int(x.replace(",", "")) for x in re.findall(r"\d[\d,]*", m.group(2))]
    assert len(numbers) in (1, 2) and ("in lair" in m.group(2)) == (len(numbers) == 2)
    return m.group(1), numbers[0], numbers[1] if len(numbers) == 2 else None


def rows() -> list[dict[str, Any]]:
    """The candidate's facts, each decoded, re-encoded and source-checked,
    its values re-read from its quoted line here and compared with the
    hand-transcribed table."""
    out = []
    for f in CANDIDATE["facts"]:
        source, payload = f["source"], f["fact"]
        key = (f["record_key"], f["component_key"])
        fact = fact_from_payload(payload)
        assert type(fact) in NEW_TYPES, payload
        assert fact_payload(fact) == payload and not fact_invariant_violations(fact)
        assert c.lines(source["file"])[source["line"] - 1] == source["quote"], source
        cr, xp, lair = printed(source["quote"])
        assert (fact.experience_points, fact.in_lair) == (xp, lair), key
        if cr == "None":
            assert xp == 0 and lair is None, key
        elif key in CONFLICTS:
            assert (xp, *TABLE[cr]) == CONFLICTS[key], key
        else:
            assert xp in TABLE[cr], key
        if lair is not None:
            assert lair in TABLE[ORDER[ORDER.index(cr) + 1]], key
        out.append(
            {
                "key": key,
                "batch": f["batch"],
                "fact": fact,
                "payload": payload,
                "source": source,
                "cr": cr,
                "needle": norm(source["quote"]),
            }
        )
    assert len(out) == FACTS and len({r["key"] for r in out}) == COMPONENTS
    assert collections.Counter(r["batch"] for r in out) == BY_BATCH
    return out


def sweep() -> dict[str, Any]:
    """Every printed CR line in the SRD sources against the candidate."""
    found: set[tuple[str, int]] = set()
    for path in sorted(SRC.glob("*.md")):
        for number, line in enumerate(path.read_text("utf-8").splitlines(), start=1):
            if line.startswith("**CR**"):
                found.add((path.name, number))
    typed = {(f["source"]["file"], f["source"]["line"]) for f in CANDIDATE["facts"]}
    facts = rows()
    by_cr = collections.Counter(r["cr"] for r in facts)
    return {
        "cr_lines_printed": len(found),
        "cr_lines_equal_the_candidates": found == typed,
        "table_rows_hand_transcribed": len(TABLE),
        "candidate_table_equals_the_hand_transcription": {
            k: tuple(v) for k, v in CANDIDATE["xp_table"]["rows"].items()
        }
        == TABLE,
        "printed_challenge_ratings": dict(sorted(by_cr.items())),
        "conflicts_with_the_table": sorted(
            "/".join(r["key"])
            for r in facts
            if r["cr"] != "None" and r["fact"].experience_points not in TABLE[r["cr"]]
        ),
        "in_lair_alternatives": sum(r["fact"].in_lair is not None for r in facts),
        "no_challenge_rating": sum(r["cr"] == "None" for r in facts),
    }


def assert_swept(swept: dict[str, Any]) -> None:
    assert swept["cr_lines_printed"] == 336 and swept["cr_lines_equal_the_candidates"]
    assert swept["candidate_table_equals_the_hand_transcription"]
    assert swept["conflicts_with_the_table"] == ["/".join(ARCHMAGE)]
    assert swept["in_lair_alternatives"] == 27 and swept["no_challenge_rating"] == 5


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
    for f in facts:
        key = f["key"]

        def text(s: str) -> str:
            return norm(
                leaves[spans[s].leaf_id][spans[s].char_start : spans[s].char_end]
            )

        holding = sorted(s for s in bound[key] if s in spans and f["needle"] in text(s))
        assert len(holding) == 1, (key, f["needle"], len(bound[key]), holding)
        (sid,) = holding
        assert text(sid).count(f["needle"]) == 1, (key, f["needle"])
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
        rules[unit_of_leaf[spans[sid].leaf_id]].append(rule)
        f["span"] = sid
        chosen["/".join(key)] = sid
    components = []
    for comp in rep.components:
        key = (comp.record_key, comp.semantic_key)
        if key in added:
            assert not {type(x) for x in comp.all_facts()} & NEW_TYPES.keys(), key
            # Every profile is already mixed: no handling moves.
            assert comp.handling is ComponentHandling.MIXED, key
            assert any(type(x) is CreatureSizeFact for x in comp.facts), key
            comp = dataclasses.replace(comp, facts=(*comp.facts, *added[key]))
        components.append(comp)
    changed = [a for a, b in zip(rep.components, components, strict=True) if a != b]
    assert len(changed) == len(added) == len(facts), batch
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
    return (
        p,
        new,
        {
            "accepted_proposal_identity": ACCEPTED[batch][2],
            "accepted_rendered_sha256": ACCEPTED[batch][1],
            "accepted_from_schema": p.schema_version,
            "accepted_proposal_legal_under_schema_28": not schema_binding_violations(
                rep, SCHEMA
            ),
            "components_touched": len(added),
            "facts_added": len(facts),
            "claims_added": len(claims),
            "expected_rules_added": sum(len(v) for v in rules.values()),
            "review_units_given_rules": len(rules),
            "claimed_span": dict(sorted(chosen.items())),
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
            assert (
                owner.setdefault((comp.record_key, comp.semantic_key), batch) == batch
            )
    by_batch: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    for f in facts:
        assert owner[f["key"]] == f["batch"], f["key"]
        by_batch[owner[f["key"]]].append(f)
    assert {b: len(v) for b, v in by_batch.items()} == BY_BATCH
    leaves = c.leaf_texts()
    return {b: build_one(b, accepted[b], by_batch[b], leaves) for b in ACCEPTED}


def chain(
    base: AcceptedInputs, built: dict[str, tuple[Any, Any, Any]]
) -> AcceptedInputs:
    """Excise each batch (against the proposal it was accepted from) and
    accept its new proposal in its place, in the successor's anchor order,
    with SIMULATED evidence."""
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
    28 and otherwise unchanged, chained the same way, must give back recorded
    C15 lifted to schema 28."""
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
        "c15_lifted_oracle_identity": oracle_identity(lifted.oracle),
        "oracle_identity_equals_c15_lifted": oracle_identity(replayed.oracle)
        == oracle_identity(lifted.oracle),
        "everything_outside_acceptance_equals_c15_lifted": _outside_acceptance(
            serialize_accepted_inputs(replayed)
        )
        == _outside_acceptance(serialize_accepted_inputs(lifted)),
        "representation_equals_recorded_c15": all(
            set(getattr(replayed.oracle.representation, f))
            == set(getattr(base.oracle.representation, f))
            for f in COLLECTIONS
        ),
        "lifts": [lf.lift_id for lf in replayed.lifts][-2:],
    }


def assert_control(con: dict[str, Any]) -> None:
    assert con["oracle_identity_equals_c15_lifted"], con
    assert con["everything_outside_acceptance_equals_c15_lifted"]
    assert con["representation_equals_recorded_c15"]
    assert con["lifts"] == ["5d-lift-schema-26-to-27", LIFT_ID], con["lifts"]


def new_facts(rep: Any) -> list[tuple[tuple[str, str], Any]]:
    return [
        ((x.record_key, x.semantic_key), f)
        for x in rep.components
        for f in x.all_facts()
        if type(f) in NEW_TYPES
    ]


def _differing(a: dict[str, Any], b: dict[str, Any]) -> list[str]:
    return sorted(k for k in a.keys() | b.keys() if a.get(k) != b.get(k))


def _canon(facts_: list[Any]) -> list[str]:
    # A component's facts are serialized in canonical, not insertion, order.
    return sorted(json.dumps(f, sort_keys=True) for f in facts_)


def preserved(
    base: AcceptedInputs, data: bytes, preview: AcceptedInputs, facts: list[Any]
) -> dict[str, Any]:
    """What moved between recorded C15 and the preview, first on the two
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
        "file.representation_schema_is_schema_28": P["representation_schema"]
        == {"version": SCHEMA[0], "hash": SCHEMA[1]}
        and G["representation_schema"]
        == {"version": BASE_SCHEMA[0], "hash": BASE_SCHEMA[1]},
        "file.lifts_are_c15s_plus_exactly_27_to_28": P["acceptance"]["lifts"][:-1]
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
    out["acceptance.schema_anchors.order_is_c15s_with_the_touched_moved_last"] = [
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
    out["file.components.changed"] = len(moved)
    out["file.components.changed_are_exactly_the_candidate_components"] = (
        moved == want.keys() and gc.keys() == pc.keys()
    )
    out["file.components.each_changed_only_by_its_candidate_fact"] = all(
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
    lich = ("monsters.lich.lich", "lich")
    out["file.components.a_dropped_fact_is_detected"] = _canon(
        [x for x in pc[lich]["facts"] if x["family"] != "creature_experience_points"]
    ) != _canon([*gc[lich]["facts"], *want[lich]])

    def by_family(X: dict[str, Any], family: str) -> list[str]:
        return sorted(
            json.dumps([x["record_key"], x["semantic_key"], f], sort_keys=True)
            for x in X["representation"]["components"]
            for f in [*x["facts"], *(g for o in x["options"] for g in o["facts"])]
            if f["family"] == family
        )

    out["named.unmoved_family_counts"] = {
        fam: len(by_family(P, fam)) for fam in UNMOVED_FAMILIES
    }
    out["named.unmoved_families_identical"] = all(
        by_family(G, fam) == by_family(P, fam) and by_family(G, fam)
        for fam in UNMOVED_FAMILIES
    )
    out["named.creature_challenge_still_unstated"] = (
        by_family(G, "creature_challenge") == by_family(P, "creature_challenge") == []
    )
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
    gu = {u["unit_id"]: u for u in G["review_units"]}
    pu = {u["unit_id"]: u for u in P["review_units"]}
    units = sorted(u for u in gu.keys() | pu.keys() if gu.get(u) != pu.get(u))
    new_rules = [
        r
        for u in units
        for r in pu[u]["expected_rules"]
        if r not in gu[u]["expected_rules"]
    ]
    out["file.review_units.changed"] = len(units)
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
    ) == sorted((*r["key"], r["payload"]["family"], r["span"]) for r in facts)
    gob = {o["record_key"]: o for o in G["obligations"]}
    pob = {o["record_key"]: o for o in P["obligations"]}
    changed_records = _differing(gob, pob)
    out["file.obligations.changed_records"] = len(changed_records)
    out["file.obligations.changed_are_exactly_the_creature_records"] = sorted(
        changed_records
    ) == sorted({r["key"][0] for r in facts})
    out["file.obligations.each_gains_only_its_new_family"] = all(
        {**pob[k], "structured_fact_families": 0}
        == {**gob[k], "structured_fact_families": 0}
        and sorted(
            set(pob[k]["structured_fact_families"])
            - set(gob[k]["structured_fact_families"])
        )
        == ["creature_experience_points"]
        and set(gob[k]["structured_fact_families"])
        <= set(pob[k]["structured_fact_families"])
        for k in changed_records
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
    out["representation.new_family_facts_before"] = len(new_facts(gr))
    out["representation.new_family_facts_after"] = len(new_facts(pr))
    out["representation.new_family_facts_equal_the_candidate"] = sorted(
        (k, json.dumps(fact_payload(f), sort_keys=True)) for k, f in new_facts(pr)
    ) == sorted((r["key"], json.dumps(r["payload"], sort_keys=True)) for r in facts)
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
    assert pres["file.components.changed"] == COMPONENTS
    assert pres["file.components.handling_changes"] == []
    before, after = pres["file.components.facts_before_after"]
    assert after == before + FACTS
    before, after = pres["file.provenance.count_before_after"]
    assert after == before + FACTS and pres["file.provenance.removed"] == 0
    assert pres["file.provenance.added"] == FACTS
    assert pres["file.review_units.rules_added"] == FACTS
    assert pres["file.obligations.changed_records"] == FACTS
    for f in COLLECTIONS:
        want = {"components": [COMPONENTS, COMPONENTS], "provenance": [0, FACTS]}
        assert pres[f"representation.{f}.removed_added"] == want.get(f, [0, 0]), f
    assert pres["representation.new_family_facts_before"] == 0
    assert pres["representation.new_family_facts_after"] == FACTS


# ---------------------------------------------------------------------------
# What the recorded facts state, read from the preview alone
# ---------------------------------------------------------------------------

#: (record, expected printed XP, expected in-lair XP, label). Labels name the
#: case's source reading; ``conflict`` and ``lair`` are not decided here.
CASES: dict[str, tuple[str, int, int | None, str]] = {
    "goblin_warrior": ("monsters.goblins.goblin_warrior", 50, None, "table"),
    "bugbear_warrior": ("monsters.bugbears.bugbear_warrior", 200, None, "table"),
    "fire_giant": ("monsters.fire_giant.fire_giant", 5000, None, "table"),
    "cat_cr0_xp10": ("animals.cat", 10, None, "cr_0_prints_10"),
    "seahorse_cr0_xp0": ("animals.seahorse", 0, None, "cr_0_prints_0"),
    "shrieker_cr0_xp0": ("monsters.fungi.shrieker_fungus", 0, None, "cr_0_prints_0"),
    "giant_fly_cr0_xp0": (
        "magic_items.figurine_of_wondrous_power.giant_fly",
        0,
        None,
        "cr_0_prints_0",
    ),
    "draconic_spirit_no_cr": (
        "spells.summon_dragon.draconic_spirit",
        0,
        None,
        "no_challenge_rating",
    ),
    "avatar_of_death_no_cr": (
        "magic_items.mysterious_deck.avatar_of_death",
        0,
        None,
        "no_challenge_rating",
    ),
    "adult_red_dragon_lair": (
        "monsters.red_dragons.adult_red_dragon",
        18000,
        20000,
        "lair",
    ),
    "lich_lair": ("monsters.lich.lich", 33000, 41000, "lair"),
    "archmage_conflict": ("monsters.mages.archmage", 8000, None, "conflict"),
    "gold_wyrmling_value_before_xp": (
        "monsters.gold_dragons.gold_dragon_wyrmling",
        700,
        None,
        "table",
    ),
}


def reward_cases(rep: Any) -> dict[str, Any]:
    xp = {k[0]: f for k, f in new_facts(rep)}
    found = {
        name: [xp[record].experience_points, xp[record].in_lair]
        for name, (record, _, _, _) in CASES.items()
    }
    return {
        "stated": found,
        "every_case_as_expected": all(
            found[n] == [v[1], v[2]] for n, v in CASES.items()
        ),
        "labels": {n: v[3] for n, v in CASES.items()},
        "one_fact_per_creature_record": len(xp) == FACTS,
        "in_lair_states_an_alternative_never_a_choice_of_value": all(
            f.in_lair is None or f.in_lair != f.experience_points for f in xp.values()
        ),
    }


def assert_cases(found: dict[str, Any]) -> None:
    assert all(v is True for v in found.values() if isinstance(v, bool)), found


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


def _swap(key: tuple[str, str], **changes: Any) -> Any:
    def comp(x: Any) -> Any:
        hit = [f for f in x.facts if type(f) is CreatureExperiencePointsFact]
        assert len(hit) == 1, key
        return dataclasses.replace(
            x,
            facts=tuple(
                dataclasses.replace(f, **changes) if f in hit else f for f in x.facts
            ),
        )

    return lambda rep: _edit(rep, key, comp)


def _add(key: tuple[str, str], fact: Any) -> Any:
    return lambda rep: _edit(
        rep,
        key,
        lambda x: dataclasses.replace(
            x, facts=(*x.facts, fact), handling=ComponentHandling.MIXED
        ),
    )


def _without_claim(key: tuple[str, str]) -> Any:
    def edit(rep: Any) -> Any:
        (fact,) = [f for k, f in new_facts(rep) if k == key]
        target = fact_target_key(*key, fact)
        kept = tuple(x for x in rep.provenance if tuple(x.target_key) != tuple(target))
        assert len(kept) == len(rep.provenance) - 1
        return dataclasses.replace(rep, provenance=kept)

    return edit


XP = CreatureExperiencePointsFact
GOBLIN = ("monsters.goblins.goblin_warrior", "goblin_warrior")
RED = ("monsters.red_dragons.adult_red_dragon", "adult_red_dragon")
LICH = ("monsters.lich.lich", "lich")

#: Malformed variants, each of which native validation must refuse with a
#: finding holding the needle ("" is any finding).
MALFORMED: dict[str, tuple[Any, str]] = {
    "archmage_table_value_instead_of_printed": (
        _swap(ARCHMAGE, experience_points=8400),
        "",
    ),
    "red_dragon_lair_value_dropped": (_swap(RED, in_lair=None), ""),
    "lich_lair_and_base_swapped": (
        _swap(LICH, experience_points=41000, in_lair=33000),
        "",
    ),
    "negative_xp": (_swap(GOBLIN, experience_points=-50), "below"),
    "in_lair_zero": (_swap(GOBLIN, in_lair=0), "below"),
    "in_lair_equal_to_xp": (
        _swap(GOBLIN, in_lair=50),
        "states no alternative",
    ),
    "second_xp_on_a_profile": (
        _add(GOBLIN, XP(experience_points=100, in_lair=None)),
        "a profile has at most one",
    ),
    "xp_on_a_rule_record": (
        _add(
            ("monsters.parts_of_a_stat_block.challenge_rating", "experience_points"),
            XP(experience_points=50, in_lair=None),
        ),
        "sits only on a creature profile",
    ),
    "xp_on_a_creatures_actions": (
        _add(
            ("monsters.goblins.goblin_warrior", "actions"),
            XP(experience_points=50, in_lair=None),
        ),
        "sits only on a creature profile",
    ),
    "goblin_xp_without_its_claim": (_without_claim(GOBLIN), ""),
}


def schema_27_refusals(rep: Any) -> dict[str, Any]:
    new = [f for _, f in new_facts(rep)]
    whole = schema_binding_violations(rep, BASE_SCHEMA)
    return {
        "schema_28_family_facts": len(new),
        "every_new_fact_refused_under_27": all(
            post_schema_3_violations(f, BASE_SCHEMA[0]) for f in new
        ),
        "every_new_fact_admitted_under_28": not any(
            post_schema_3_violations(f, SCHEMA[0]) for f in new
        ),
        "preview_declared_at_27_violations": len(whole),
        "preview_declared_at_27_first": whole[:2],
        "preview_declared_at_28_violations": len(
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
                out["schema_27_declaration"] = schema_27_refusals(
                    candidate.representation
                )
                out["reward_cases"] = reward_cases(candidate.representation)
                ids = {}
                for tag, x in (("preview", preview), ("c15_lifted", lifted)):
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
                    s, ids["c15_lifted"].projection_uuid, preview.oracle
                )
                back = run_publication_gate(
                    s, ids["preview"].projection_uuid, lifted.oracle
                )
                still = run_publication_gate(
                    s, ids["c15_lifted"].projection_uuid, lifted.oracle
                )
                out.update(
                    projection=str(ids["preview"].projection_uuid),
                    payload_hash=ids["preview"].payload_hash,
                    c15_lifted_projection=str(ids["c15_lifted"].projection_uuid),
                    c15_lifted_payload_hash=ids["c15_lifted"].payload_hash,
                    own_gate_passed=own.passed and not own.failures,
                    own_gate_failures=[f.detail for f in own.failures][:5],
                    c15_lifted_refused_against_preview=not cross.passed,
                    preview_refused_against_c15_lifted=not back.passed,
                    c15_lifted_own_gate_passes=still.passed and not still.failures,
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
    s27 = nat["schema_27_declaration"]
    assert s27["schema_28_family_facts"] == FACTS
    assert (
        s27["every_new_fact_refused_under_27"]
        and s27["every_new_fact_admitted_under_28"]
    )
    assert s27["preview_declared_at_27_violations"] > 0
    assert s27["preview_declared_at_28_violations"] == 0
    assert_cases(nat["reward_cases"])
    assert (
        nat["preview_reconstruction_clean"] and nat["c15_lifted_reconstruction_clean"]
    )
    assert nat["own_gate_passed"] and nat["c15_lifted_own_gate_passes"]
    assert nat["c15_lifted_refused_against_preview"]
    assert nat["preview_refused_against_c15_lifted"]
    assert len({nat["projection"], nat["c15_lifted_projection"], BASE_PROJECTION}) == 3


def older_schemas(
    base: AcceptedInputs, accepted: dict[str, MechanicalProposal]
) -> tuple[AcceptedInputs, dict[str, Any]]:
    """Everything accepted under an earlier schema reads unchanged under 28."""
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
        "c15_lift_ids": [r.lift_id for r in records],
        "c15_lifted_representation_unchanged": all(
            getattr(lifted.oracle.representation, f)
            == getattr(base.oracle.representation, f)
            for f in COLLECTIONS
        ),
        "c15_as_committed_is_legal_under_27_and_under_28": not (
            schema_binding_violations(base.oracle.representation, BASE_SCHEMA)
            or schema_binding_violations(base.oracle.representation, SCHEMA)
        ),
        "anchored_schemas_and_their_lift_paths_to_28": {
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
    assert older["c15_lift_ids"] == [LIFT_ID]
    assert older["c15_lifted_representation_unchanged"]
    assert older["c15_as_committed_is_legal_under_27_and_under_28"]
    paths = older["anchored_schemas_and_their_lift_paths_to_28"]
    assert all(p and p[-1] == LIFT_ID for p in paths.values()), paths
    assert older["accepted_proposals_declared_schema"] == {
        b: v[3] for b, v in ACCEPTED.items()
    }


def oracle_files() -> dict[str, str]:
    return {
        p.name: sha(p.read_bytes()) for p in sorted(COMMITTED_ORACLE_DIR.glob("*.json"))
    }


def readers(old: Any, new: Any) -> dict[str, Any]:
    """The delivered readers of creature records pick facts by type, so the
    inputs they can see are compared directly: every fact other than the new
    family, on every component of the 336 touched records."""
    keys = sorted({k[0] for k, _ in new_facts_index(new)})

    def visible(index: Any) -> dict[str, list[str]]:
        seen = {}
        for key in keys:
            record = index.records.get(key)
            assert record is not None, key
            for comp in record.components:
                seen[f"{key}/{comp.semantic_key}"] = sorted(
                    json.dumps(fact_payload(f.fact), sort_keys=True)
                    for f in comp.facts
                    if type(f.fact) not in NEW_TYPES
                )
        return seen

    return {
        "records_compared": len(keys),
        "every_other_fact_on_the_touched_records_identical": visible(old)
        == visible(new),
        "components_compared": len(visible(new)),
        "no_creature_challenge_fact_on_either": not any(
            type(f.fact) is CreatureChallengeFact
            for index in (old, new)
            for r in index.records.values()
            for comp in r.components
            for f in comp.facts
        ),
    }


def new_facts_index(index: Any) -> list[tuple[tuple[str, str], Any]]:
    return [
        ((k, comp.semantic_key), f.fact)
        for k, r in index.records.items()
        for comp in r.components
        for f in comp.facts
        if type(f.fact) in NEW_TYPES
    ]


def selection(preview: AcceptedInputs) -> dict[str, Any]:
    """Recorded C15 is still the selected, certified successor under the
    schema-28 build, what the delivered readers see, and what a recording of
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
    c15 = sha(SUCCESSOR.read_bytes())
    out: dict[str, Any] = {
        "selected_is_recorded_c15_byte_for_byte": serialize_accepted_inputs(selected)
        == SUCCESSOR.read_bytes(),
        "selected_declares_schema_27_under_the_schema_28_build": (
            selected.oracle.schema_version,
            selected.oracle.schema_hash,
        )
        == BASE_SCHEMA,
        "selected_oracle_identity": oracle_identity(selected.oracle),
        "c15_not_superseded": c15 not in SUPERSEDED_ORACLE_SHA256,
        "c15_is_the_only_unsuperseded_claimant": [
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
        and not any("c16" in n.lower() for n in oracle_files()),
        "certified_release": [str(x) for x in CERTIFIED_RELEASE],
        "selector_files_sha256": {
            f: sha((REPO / f).read_bytes()) for f in SELECTOR_FILES
        },
    }
    for tag, inputs in (("c15", selected), ("preview", preview)):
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
    out["readers"] = readers(old, new)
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


def assert_selection(sel: dict[str, Any], facts: list[Any]) -> None:
    assert sel["selected_is_recorded_c15_byte_for_byte"] and sel["c15_not_superseded"]
    assert sel["selected_declares_schema_27_under_the_schema_28_build"]
    assert sel["selected_oracle_identity"] == BASE_ORACLE_IDENTITY
    assert sel["c15_is_the_only_unsuperseded_claimant"]
    assert sel["preview_not_in_committed_oracles"]
    assert sel["certified_release"][2] == BASE_PROJECTION
    assert sel["c15"]["equals_certified_release"]
    assert {k: v for k, v in sel["c15"]["certify"].items() if v != "certified"} == {
        "contest": "missing_authority"
    }, sel["c15"]["certify"]
    assert not sel["preview"]["equals_certified_release"]
    assert set(sel["preview"]["certify"].values()) == {"incompatible_certification"}
    r = sel["readers"]
    assert r["every_other_fact_on_the_touched_records_identical"], r
    assert r["records_compared"] == FACTS and r["no_creature_challenge_fact_on_either"]
    assert sel["records_with_changed_components"] == sorted(
        {f["key"][0] for f in facts}
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--proposals", type=Path, nargs="+", required=True)
    parser.add_argument("--dry", action="store_true")
    args = parser.parse_args()
    t0 = time.monotonic()
    for path, digest in PINS.items():
        assert sha(path.read_bytes()) == digest, path
    oracles_before = oracle_files()
    selectors_before = {f: sha((REPO / f).read_bytes()) for f in SELECTOR_FILES}
    accepted = private_inputs(args.inputs, args.proposals)
    base = load_accepted_inputs(SUCCESSOR)
    assert CANDIDATE["anchored_successor_sha256"] == PINS[SUCCESSOR]
    assert (base.oracle.schema_version, base.oracle.schema_hash) == BASE_SCHEMA
    assert oracle_identity(base.oracle) == BASE_ORACLE_IDENTITY
    swept = sweep()
    assert_swept(swept)
    facts = rows()
    built = build(base, accepted, facts)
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
    preview = chain(base, built)
    data = serialize_accepted_inputs(preview)
    print("built", round(time.monotonic() - t0), "s", flush=True)
    print("preview", emit(PREVIEW, data), sha(data), flush=True)
    for b, text in rendered.items():
        path = HERE / f"preview/{b}-C16-PROPOSAL.json"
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
    sel = selection(back)
    print("selection", round(time.monotonic() - t0), "s", flush=True)
    report = {
        "label": "SIMULATION - review-only native preview; not an Owner acceptance",
        "candidate_id": CANDIDATE["candidate_id"],
        "base_code_revision": CANDIDATE["baseline"]["code_revision"],
        "builder_sha256": sha(Path(__file__).read_bytes()),
        "pins": {p.relative_to(REPO).as_posix(): d for p, d in sorted(PINS.items())},
        "private_inputs": {
            "accepted_proposals": {
                b: {
                    "file": v[0],
                    "rendered_sha256": v[1],
                    "proposal_identity": v[2],
                    "declared_schema": v[3],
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
    for private in (args.inputs, *args.proposals, REPO):
        if private.resolve().as_posix() in text or str(private.resolve()) in text:
            raise AssertionError("a private or absolute path reached the report")
    # Not evidence: the unasserted report, so a failed proof can be read.
    (PREVIEW.parent / "c16-preview.unasserted.json").write_text(text, "utf-8")
    assert_control(replay)
    assert_preserved(pres)
    assert_older(older)
    assert_native(nat)
    assert_selection(sel, facts)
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
