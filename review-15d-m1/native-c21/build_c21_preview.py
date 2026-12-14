"""CRD Issue 15d -- native SIMULATED preview of raw candidate C21.

REVIEW MATERIAL ONLY: not an Owner acceptance, recording, publication or
activation. Run from a checkout of the pinned revision:

    python review-15d-m1/native-c21/build_c21_preview.py --inputs PRIVATE_DIR \
        --monsters MONSTERS_C16_PROPOSAL --classes CLASSES_C20_PROPOSAL [--dry]

Construction (``native-c20/build_c20_preview.py``, adapted to C21):

* prior: the recorded C20 successor ``srd-5-2-1-corpus-8781d4e0-a3b-c20.json``
  at schema 32, read only;
* two touched batches, in the base's anchor order: ``monsters`` (one
  ``creature_regeneration`` fact on each of the Troll, Troll Limb, Oni and
  Shield Guardian ``traits``) and ``classes`` (Danger Sense: the accepted
  ``advantage`` family and a component ``applies_when``). Four components move
  prose_bound -> mixed; the Troll's ``traits``, already mixed, gains its fact
  beside the two it holds. Each batch's accepted proposal is the one it was
  last recorded from, pinned by rendered digest and identity-matched to the
  base's schema anchor;
* one contextual provenance claim per fact and source span, and one
  ExpectedRule per component and family. The applicability takes no claim of
  its own (the ``glossary.magic/long_casting`` precedent);
* each batch is excised claim-based (``scripts/excise.py``, unchanged) and its
  new proposal accepted natively with SIMULATED evidence. The proposals declare
  schema 33, so native acceptance verifies and records ``5d-lift-schema-32-to-33``;
* control: the same chain with nothing added gives back recorded C20, lifted.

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
#: The C5/C8/.../C20 native scripts, used in place and unchanged (pinned).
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
    applicability_payload,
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
    AdvantageFact,
    Applicability,
    ApplicabilityKind,
    ConditionKind,
    CreatureRegenerationFact,
    DamageType,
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
    SCHEMA_32_HASH,
    SCHEMA_32_VERSION,
    SCHEMA_33_HASH,
    SCHEMA_33_VERSION,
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
    "5d-representation-schema-33",
    "e0e41bb70441bcadbe8b634918638bff563a1623809997cd1a81f734bf8a8024",  # pragma: allowlist secret  # noqa: E501
)
#: The recorded schema 32 is the frozen, registered lift source.
BASE_SCHEMA = (
    "5d-representation-schema-32",
    "0019fd65c81f33b98a9519113907d3b7cf6b5175b4d88e8750229101db40ec25",  # pragma: allowlist secret  # noqa: E501
)
assert (REPRESENTATION_SCHEMA_VERSION, representation_schema_hash()) == SCHEMA
assert (SCHEMA_33_VERSION, SCHEMA_33_HASH) == SCHEMA
assert (SCHEMA_32_VERSION, SCHEMA_32_HASH) == BASE_SCHEMA
LIFT_ID = "5d-lift-schema-32-to-33"
PRIOR_LIFT_ID = "5d-lift-schema-31-to-32"

#: SHA-256 of the committed ``oracles/srd-5-2-1-corpus-8781d4e0-a3b-c20.json``
#: (``../recording-c20/README.md``).
BASE_SHA256 = "a2977e16fc83198e264e0535691c2956fce979052628d65a1b266ba1bb00b389"  # noqa: E501  # pragma: allowlist secret
#: ``oracle_identity`` of recorded C20.
BASE_ORACLE_IDENTITY = "67a188267fa6f107ef6d6981760c63301c5b572a878124ba931b9fcca9ede860"  # noqa: E501  # pragma: allowlist secret
#: Recorded C20's projection UUID (``CERTIFIED_RELEASE[2]``).
BASE_PROJECTION = "70905440-dfe9-593e-a927-e3cef67b3df0"

SUCCESSOR = COMMITTED_ORACLE_DIR / "srd-5-2-1-corpus-8781d4e0-a3b-c20.json"
CAND = HERE.parent / "candidate-c21"
C21 = CAND / "c21.json"
C20_CANDIDATE = HERE.parent / "candidate-c20/c20.json"
SCRIPT_PINS = {
    "common.py": "20761dc0f9e13007cbb7270dae6fad7ba6d122899aa2e30ea03e0153369d9b07",  # noqa: E501  # pragma: allowlist secret
    "excise.py": "80a177b3787ba563156bf7994759729c91af8fe699a429ce9ec2fbe29f0162a3",  # noqa: E501  # pragma: allowlist secret
}
#: Pinned: the recorded C20 successor, the C20 candidate, the native scripts,
#: and (from the candidate's own pins, in ``bind_candidate``) the SRD sources
#: and the raw C21 candidate.
PINS: dict[Path, str] = {
    SUCCESSOR: BASE_SHA256,
    C20_CANDIDATE: "4ecaca8de003fe5ddde457da590069c1149c3a6a90db22d594f63bbdef36bd3e",  # noqa: E501  # pragma: allowlist secret
    **{SCRIPTS / n: d for n, d in SCRIPT_PINS.items()},
}
CANDIDATE: dict[str, Any] = {}

#: The accepted proposal each touched batch is recorded from, in the base's
#: anchor order: rendered SHA-256, proposal identity, declared schema.
ACCEPTED: dict[str, tuple[str, str, str]] = {
    "monsters": (
        "a263621947942fa8d1086e8ed48d2ad1be3682084175e863fee1af8702feb7cb",  # pragma: allowlist secret  # noqa: E501
        "fef7951e573265916f2650e3d7942c50ce7b5b03e71f6d420889f58df7ff1b85",  # pragma: allowlist secret  # noqa: E501
        "5d-representation-schema-28",
    ),
    "classes": (
        "26e551c95deefead1def9ae2dbafffe604f7677225fd5b77bbc171bd60b4ba3e",  # pragma: allowlist secret  # noqa: E501
        "423de9a4eea0bd1d1584ee84b2c8ed458cf39680fdf8e31f6a14251bc78263ee",  # pragma: allowlist secret  # noqa: E501
        "5d-representation-schema-32",
    ),
}
FROM_PACKET = {
    "monsters": "monsters-C16-PROPOSAL.json (the C16 packet's rendered output)",
    "classes": "classes-C20-PROPOSAL.json (the C20 packet's rendered output)",
}
STORE_LEAVES_SHA256 = "700b502bfd8091350677eb2ff8fe9263839829dc73638e0180ec2207c0f542f7"  # pragma: allowlist secret  # noqa: E501
#: Files whose content decides which successor is selected and shipped.
SELECTOR_FILES = (
    "src/afterworlds/ingestion/mechanical/oracle.py",
    "src/afterworlds/pipeline/rpg/capability.py",
    "MANIFEST.in",
    "pyproject.toml",
)

PREVIEW = HERE / "preview/srd-5-2-1-corpus-8781d4e0-a3b-c21-PREVIEW.json"
REPORT = HERE / "reports/c21-preview.json"
ORIGIN = (
    "CRD Issue 15d C21 native preview (review only): the accepted {batch} "
    "proposal {identity} with its raw C21 facts ({what}), at schema 33"
)
ORIGIN_WHAT = {
    "monsters": "the Regeneration of the Troll, Troll Limb, Oni and Shield Guardian",
    "classes": "Danger Sense",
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
SIMULATED_AT = "2026-12-13T00:00:00Z"
SIMULATED_RULE = (
    "SIMULATION ONLY - CRD Issue 15d C21 native preview; not an Owner "
    "acceptance or authorization"
)
#: The schema-33 family, and how many facts of it C21 adds.
NEW_TYPES = {CreatureRegenerationFact: 4}
FAMILIES = {cls.FAMILY.value: n for cls, n in NEW_TYPES.items()}
#: Accepted families C21 reuses, and how many facts of each it adds.
REUSED = {AdvantageFact.FAMILY.value: 1}
FACTS, COMPONENTS, MOVES = 5, 5, 4
BARB, HEAL = "classes.barbarian", "play.damage_and_healing"
DANGER = ("classes.barbarian.danger_sense", "danger_sense")
TROLL = ("monsters.troll.troll", "traits")
LIMB = ("monsters.troll.troll_limb", "traits")
ONI = ("monsters.oni.oni", "traits")
GUARDIAN = ("monsters.shield_guardian.shield_guardian", "traits")
REGEN = (TROLL, LIMB, ONI, GUARDIAN)
#: The recorded fact Danger Sense's payload is byte-identical to.
DODGE = ("glossary.dodge", "dodge_benefits")
MONSTER_DEATH = (HEAL, "monster_death")
FALLING_UNCONSCIOUS = (HEAL, "falling_unconscious")
BATCH_OF = {
    DANGER: "classes",
    TROLL: "monsters",
    LIMB: "monsters",
    ONI: "monsters",
    GUARDIAN: "monsters",
}
TOUCHED_RECORDS = sorted({k[0] for k in BATCH_OF})
#: The Troll's ``traits`` is already mixed; the other four move.
ALREADY_MIXED = (TROLL,)
MOVED = sorted(k for k in BATCH_OF if k not in ALREADY_MIXED)
#: Danger Sense's applicability, built here and held to the candidate's payload.
APPLIES = {
    DANGER: Applicability(
        kind=ApplicabilityKind.CONDITION_STATE,
        negated=True,
        condition=ConditionKind.INCAPACITATED,
    )
}
#: The spans each component's fact is claimed on (found by search, then held
#: to these).
SPANS: dict[tuple[tuple[str, str], str], tuple[str, ...]] = {
    (DANGER, "advantage"): ("b2802e05-488a-5e70-8835-153bc81d8def",),
    (TROLL, "creature_regeneration"): ("803a159d-c49b-52df-bd2b-361f0d31c2fc",),
    (LIMB, "creature_regeneration"): ("d18b8f3b-be74-55d5-82ae-5c7b215dd820",),
    (ONI, "creature_regeneration"): ("b3337905-3858-5528-88e9-222919244767",),
    (GUARDIAN, "creature_regeneration"): ("a1f1484f-2cfd-5a76-abf4-4827576d646e",),
}
#: Accepted siblings that must stay byte-identical: the class table, Dodge,
#: the creature usage rules, the general 0-Hit-Point rules the Regeneration
#: reading relies on, and Undead Fortitude.
SIBLINGS = (
    (BARB, "progression"),
    DODGE,
    ("glossary.dodge", "benefits_lost"),
    ("monsters.parts_of_a_stat_block", "limited_usage"),
    MONSTER_DEATH,
    FALLING_UNCONSCIOUS,
    (HEAL, "death_saving_throws"),
    (HEAL, "damage_at_0_hit_points"),
    (HEAL, "hit_point_maximum_of_0"),
    (HEAL, "massive_damage"),
    (HEAL, "receiving_healing"),
    (HEAL, "hit_points"),
    ("monsters.zombies.zombie", "traits"),
    ("monsters.zombies.ogre_zombie", "traits"),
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
    assert path.resolve() == C21.resolve(), path
    CANDIDATE.update(cand)
    assert CANDIDATE["baseline"]["schema"] == BASE_SCHEMA[0]
    assert CANDIDATE["baseline"]["oracle"] == SUCCESSOR.name
    assert CANDIDATE["anchored_successor_sha256"] == BASE_SHA256
    assert CANDIDATE["schema_delta"]["to"] == SCHEMA[0]
    assert CANDIDATE["schema_delta"]["new_families"] == sorted(FAMILIES)
    assert CANDIDATE["schema_delta"]["reused_families"] == sorted(REUSED)
    assert (
        sorted(
            (m["record_key"], m["component_key"]) for m in CANDIDATE["handling_moves"]
        )
        == MOVED
    )
    assert [
        (m["record_key"], m["component_key"]) for m in CANDIDATE["facts_added_to_mixed"]
    ] == list(ALREADY_MIXED)
    applies = {
        (a["record_key"], a["component_key"]): a["applies_when"]
        for a in CANDIDATE["component_applicability"]
    }
    assert applies.keys() == APPLIES.keys()
    for key, want in applies.items():
        built = applicability_payload(APPLIES[key])
        assert built is not None
        # The candidate states the set fields; every other field is unset.
        assert {k: built[k] for k in want} == want, (built, want)
        assert not any(v for k, v in built.items() if k not in want), built
    PINS[C21] = sha(path.read_bytes())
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
    """Every non-blank line of Danger Sense against what C21 types and its
    left-prose list; the four Regeneration lines."""

    def block(file: str, heading: str) -> set[int]:
        text = c.lines(file)
        start = text.index(heading)
        end = next(i for i in range(start + 1, len(text)) if text[i].startswith("#"))
        return {n + 1 for n in range(start, end) if text[n].strip()}

    def typed(file: str) -> set[int]:
        return {
            s["line"]
            for f in CANDIDATE["facts"]
            for s in [f["source"], *f.get("more_sources", [])]
            if s["file"] == file
        }

    def listed(key: str, file: str) -> set[int]:
        return {n for g in CANDIDATE[key] if g.get("file") == file for n in g["lines"]}

    rows()
    c20 = pinned_json(C20_CANDIDATE)
    features = block("classes.md", "#### Level 2: Danger Sense")
    regen = {
        n
        for name in ("monsters-A-Z.md", "animals.md")
        for n, line in enumerate(c.lines(name), 1)
        if line.startswith("**_Regeneration")
    }
    return {
        "feature_lines": len(features),
        "every_feature_line_is_typed_or_left_prose": features
        <= typed("classes.md") | listed("left_prose_bound", "classes.md"),
        "typed_class_lines_are_270": typed("classes.md") == {270},
        "typed_monster_lines_are_the_four_regeneration_lines": typed("monsters-A-Z.md")
        == regen
        == {12637, 15131, 17248, 17329},
        "c20_left_prose_kept_whole": CANDIDATE["left_prose_bound"][
            : len(c20["left_prose_bound"])
        ]
        == c20["left_prose_bound"],
        "troll_zero_reading_is_resolved": CANDIDATE["readings_to_check"][
            "troll_at_zero_hit_points_before_its_turn"
        ].startswith("RESOLVED by Codex"),
    }


def assert_swept(swept: dict[str, Any]) -> None:
    assert all(v is True for v in swept.values() if isinstance(v, bool)), swept
    # Heading :268 and :270, as validate_c21.py counts them.
    assert swept["feature_lines"] == 2, swept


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
            "accepted_proposal_legal_under_schema_33": not schema_binding_violations(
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
    33 and otherwise unchanged, chained the same way, must give back recorded
    C20 lifted to schema 33."""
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
        "c20_lifted_oracle_identity": oracle_identity(lifted.oracle),
        "oracle_identity_equals_c20_lifted": oracle_identity(replayed.oracle)
        == oracle_identity(lifted.oracle),
        "everything_outside_acceptance_equals_c20_lifted": _outside_acceptance(
            serialize_accepted_inputs(replayed)
        )
        == _outside_acceptance(serialize_accepted_inputs(lifted)),
        "representation_equals_recorded_c20": all(
            set(getattr(replayed.oracle.representation, f))
            == set(getattr(base.oracle.representation, f))
            for f in COLLECTIONS
        ),
        "lifts": [lf.lift_id for lf in replayed.lifts][-2:],
    }


def assert_control(con: dict[str, Any]) -> None:
    assert con["oracle_identity_equals_c20_lifted"], con
    assert con["everything_outside_acceptance_equals_c20_lifted"]
    assert con["representation_equals_recorded_c20"]
    assert con["lifts"] == [PRIOR_LIFT_ID, LIFT_ID], con["lifts"]


def candidate_facts(rep: Any) -> list[tuple[tuple[str, str], Any]]:
    """Every fact on the five candidate components that C21 types."""
    return [
        ((x.record_key, x.semantic_key), f)
        for x in rep.components
        if (x.record_key, x.semantic_key) in BATCH_OF
        for f in x.all_facts()
        if type(f) in NEW_TYPES or (x.record_key, x.semantic_key) == DANGER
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
    """What moved between recorded C20 and the preview, first on the two
    serialized files and then on the loaded representations."""
    G, P = json.loads(SUCCESSOR.read_bytes()), json.loads(data)
    want: dict[tuple[str, str], list[Any]] = collections.defaultdict(list)
    for r in facts:
        want[r["key"]].append(r["payload"])
    applies = {k: applicability_payload(a) for k, a in APPLIES.items()}
    touched = set(ACCEPTED)
    out: dict[str, Any] = {
        "file.top_level_keys_differing": _differing(G, P),
        "file.representation_keys_differing": _differing(
            G["representation"], P["representation"]
        ),
        "file.acceptance_keys_differing": _differing(G["acceptance"], P["acceptance"]),
        "file.representation_schema": P["representation_schema"],
        "file.representation_schema_is_schema_33": P["representation_schema"]
        == {"version": SCHEMA[0], "hash": SCHEMA[1]}
        and G["representation_schema"]
        == {"version": BASE_SCHEMA[0], "hash": BASE_SCHEMA[1]},
        "file.lifts_are_c20s_plus_exactly_32_to_33": P["acceptance"]["lifts"][:-1]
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
    out["acceptance.schema_anchors.order_is_c20s_with_the_touched_moved_last"] = [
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
    # Named siblings, byte for byte; every C20 fact kept.
    out["named.siblings_identical"] = {"/".join(k): gc[k] == pc[k] for k in SIBLINGS}
    c20 = pinned_json(C20_CANDIDATE)
    out["named.c20_facts"] = len(c20["facts"])
    out["named.every_c20_fact_kept_byte_identical"] = all(
        canon(f["fact"])
        in [canon(x) for x in X[(f["record_key"], f["component_key"])]["facts"]]
        for f in c20["facts"]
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
    # Every accepted fact of every family is kept, and exactly C21's are added.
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
    assert pres["file.components.already_mixed_kept_their_facts"] == {
        "/".join(TROLL): ["mixed", 2, 3]
    }
    assert list(pres["file.components.applicability_set"]) == ["/".join(DANGER)]
    assert pres["named.c20_facts"] == 6
    before, after = pres["file.components.facts_before_after"]
    assert after == before + FACTS
    claims = pres["file.provenance.added"]
    assert claims == sum(len(v) for v in SPANS.values())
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
    """Read back from the preview: the five facts, Danger Sense's applicability,
    and the general rules the Regeneration reading relies on."""
    (danger,) = facts_on(rep, DANGER)
    regen = {}
    for key in REGEN:
        (f,) = [x for x in facts_on(rep, key) if type(x) is CreatureRegenerationFact]
        regen[key[0]] = [
            f.entry,
            f.section.value,
            f.subject.value,
            f.hit_points,
            f.at.value,
            f.turn_of.value,
            f.minimum_hit_points,
            [d.value for d in f.suppressed_by],
            f.suppressed_turn.value if f.suppressed_turn else None,
            f.death_only_if_starts_turn_at_zero_without_regenerating,
        ]
    return {
        "danger_sense": fact_payload(danger),
        "danger_sense_is_a_recorded_dodge_fact": danger in facts_on(rep, DODGE),
        "danger_sense_applies_when": applicability_payload(
            component(rep, DANGER).applies_when
        ),
        "danger_sense_handling": component(rep, DANGER).handling.value,
        "regeneration": regen,
        "troll_traits_families": sorted(
            fact_payload(f)["family"] for f in facts_on(rep, TROLL)
        ),
        "monster_death": [fact_payload(f) for f in facts_on(rep, MONSTER_DEATH)],
        "falling_unconscious": sorted(
            canon(fact_payload(f)) for f in facts_on(rep, FALLING_UNCONSCIOUS)
        ),
    }


def assert_cases(found: dict[str, Any]) -> None:
    assert found["danger_sense"] == {
        "family": "advantage",
        "roll": {"ability": "dexterity", "actor": "subject", "context": "saving_throw"},
        "state": "advantage",
    }, found["danger_sense"]
    assert found["danger_sense_is_a_recorded_dodge_fact"]
    aw = found["danger_sense_applies_when"]
    assert (aw["kind"], aw["condition"], aw["negated"]) == (
        "condition_state",
        "incapacitated",
        True,
    ), aw
    assert found["danger_sense_handling"] == "mixed"
    troll_like = ["acid", "fire"], "next", True
    plain = [], None, False
    assert found["regeneration"] == {
        k: ["Regeneration", "trait", "self", hp, "start_of_turn", "source", gate, *rest]
        for k, hp, gate, rest in (
            (TROLL[0], 15, None, troll_like),
            (LIMB[0], 5, None, troll_like),
            (ONI[0], 10, 1, plain),
            (GUARDIAN[0], 10, 1, plain),
        )
    }, found["regeneration"]
    assert found["troll_traits_families"] == [
        "created_creature_turn",
        "creature_entry_usage",
        "creature_regeneration",
    ], found["troll_traits_families"]
    assert found["monster_death"] == [
        {
            "exception_scope": "individual_monster",
            "family": "zero_hit_point_outcome",
            "gamemaster_exception": "treat_as_character",
            "outcome": "dies",
            "subject": "monster",
            "trigger": None,
            "until": None,
        }
    ]
    assert found["falling_unconscious"] == sorted(
        canon(x)
        for x in (
            {
                "condition": "unconscious",
                "effect": "applies",
                "family": "condition_effect",
            },
            {
                "exception_scope": None,
                "family": "zero_hit_point_outcome",
                "gamemaster_exception": None,
                "outcome": "unconscious_and_dying",
                "subject": "character",
                "trigger": None,
                "until": "regains_hit_points",
            },
        )
    )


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


REGEN_FACT = CreatureRegenerationFact


def _drop_needle(family: str) -> str:
    return f"requires fact family '{family}', which the component does not carry"


#: Malformed variants, each of which native validation must refuse with a
#: finding holding the needle ("" is any finding).
MALFORMED: dict[str, tuple[Any, str]] = {
    "regeneration_on_a_general_rule": (
        _move(TROLL, MONSTER_DEATH, REGEN_FACT),
        "creature_regeneration sits only on a creature",
    ),
    "regeneration_on_a_class_feature": (
        _move(ONI, DANGER, REGEN_FACT),
        "creature_regeneration sits only on a creature",
    ),
    "a_second_regeneration": (
        _second(ONI, REGEN_FACT, hit_points=5),
        "a component has at most one",
    ),
    "suppression_out_of_order": (
        _swap(TROLL, _is(REGEN_FACT), suppressed_by=(DamageType.FIRE, DamageType.ACID)),
        "each once, in order",
    ),
    "suppression_without_its_turn": (
        _swap(LIMB, _is(REGEN_FACT), suppressed_turn=None),
        "exactly when",
    ),
    "gated_death_override": (
        _swap(TROLL, _is(REGEN_FACT), minimum_hit_points=1),
        "alive at 0",
    ),
    "regains_zero": (
        _swap(ONI, _is(REGEN_FACT), hit_points=0),
        "is below its least source-valid value",
    ),
    **{
        f"{key[0].rsplit('.', 1)[1]}_regeneration_dropped": (
            _drop(key, _is(REGEN_FACT)),
            _drop_needle("creature_regeneration"),
        )
        for key in REGEN
    },
    "troll_regeneration_without_its_claims": (
        _without_claims(TROLL, _is(REGEN_FACT)),
        "",
    ),
    "danger_advantage_dropped": (
        _drop(DANGER, _is(AdvantageFact)),
        _drop_needle("advantage"),
    ),
    "danger_advantage_without_its_claims": (
        _without_claims(DANGER, _is(AdvantageFact)),
        "",
    ),
}
#: Applicability edits native validation is not expected to see (no rule binds
#: an applicability to its source); reported, not asserted. The independent
#: delta check holds the applicability to the printed clause.
PROBES: dict[str, Any] = {
    "danger_applicability_dropped": _applies(DANGER, None),
    "danger_applicability_not_negated": _applies(
        DANGER, dataclasses.replace(APPLIES[DANGER], negated=False)
    ),
}


def schema_32_refusals(rep: Any) -> dict[str, Any]:
    new = [f for _, f in new_family_facts(rep)]
    # C20's facts on C20's own components: the same payloads recur elsewhere.
    c20 = pinned_json(C20_CANDIDATE)["facts"]
    kept = {(f["record_key"], f["component_key"], canon(f["fact"])) for f in c20}
    old = [
        f
        for x in rep.components
        for f in x.all_facts()
        if (x.record_key, x.semantic_key, canon(fact_payload(f))) in kept
    ]
    whole = schema_binding_violations(rep, BASE_SCHEMA)
    reused = [f for f in facts_on(rep, DANGER) if fact_payload(f)["family"] in REUSED]
    return {
        "reused_family_facts": len(reused),
        "every_reused_family_fact_admitted_under_32_and_33": not any(
            post_schema_3_violations(f, v)
            for f in reused
            for v in (BASE_SCHEMA[0], SCHEMA[0])
        ),
        "schema_33_family_facts": len(new),
        "every_new_family_fact_refused_under_32": all(
            post_schema_3_violations(f, BASE_SCHEMA[0]) for f in new
        ),
        "every_new_family_fact_admitted_under_33": not any(
            post_schema_3_violations(f, SCHEMA[0]) for f in new
        ),
        "c20_facts": len(old),
        "every_c20_fact_admitted_under_32_and_33": not any(
            post_schema_3_violations(f, v)
            for f in old
            for v in (BASE_SCHEMA[0], SCHEMA[0])
        ),
        "preview_declared_at_32_violations": len(whole),
        "preview_declared_at_32_first": whole[:2],
        "preview_declared_at_33_violations": len(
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
                out["schema_32_declaration"] = schema_32_refusals(
                    candidate.representation
                )
                out["feature_cases"] = feature_cases(candidate.representation)
                ids = {}
                for tag, x in (("preview", preview), ("c20_lifted", lifted)):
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
                    s, ids["c20_lifted"].projection_uuid, preview.oracle
                )
                back = run_publication_gate(
                    s, ids["preview"].projection_uuid, lifted.oracle
                )
                still = run_publication_gate(
                    s, ids["c20_lifted"].projection_uuid, lifted.oracle
                )
                out.update(
                    projection=str(ids["preview"].projection_uuid),
                    payload_hash=ids["preview"].payload_hash,
                    c20_lifted_projection=str(ids["c20_lifted"].projection_uuid),
                    c20_lifted_payload_hash=ids["c20_lifted"].payload_hash,
                    own_gate_passed=own.passed and not own.failures,
                    own_gate_failures=[f.detail for f in own.failures][:5],
                    c20_lifted_refused_against_preview=not cross.passed,
                    preview_refused_against_c20_lifted=not back.passed,
                    c20_lifted_own_gate_passes=still.passed and not still.failures,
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
    s32 = nat["schema_32_declaration"]
    assert s32["schema_33_family_facts"] == sum(NEW_TYPES.values())
    assert s32["c20_facts"] == 6
    assert s32["reused_family_facts"] == sum(REUSED.values())
    assert s32["every_reused_family_fact_admitted_under_32_and_33"]
    assert s32["every_new_family_fact_refused_under_32"]
    assert s32["every_new_family_fact_admitted_under_33"]
    assert s32["every_c20_fact_admitted_under_32_and_33"]
    assert s32["preview_declared_at_32_violations"] > 0
    assert s32["preview_declared_at_33_violations"] == 0
    assert_cases(nat["feature_cases"])
    assert (
        nat["preview_reconstruction_clean"] and nat["c20_lifted_reconstruction_clean"]
    )
    assert nat["own_gate_passed"] and nat["c20_lifted_own_gate_passes"]
    assert nat["c20_lifted_refused_against_preview"]
    assert nat["preview_refused_against_c20_lifted"]
    assert len({nat["projection"], nat["c20_lifted_projection"], BASE_PROJECTION}) == 3


def older_schemas(
    base: AcceptedInputs, accepted: dict[str, MechanicalProposal]
) -> tuple[AcceptedInputs, dict[str, Any]]:
    """Everything accepted under an earlier schema reads unchanged under 33."""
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
        "c20_lift_ids": [r.lift_id for r in records],
        "c20_lifted_representation_unchanged": all(
            getattr(lifted.oracle.representation, f)
            == getattr(base.oracle.representation, f)
            for f in COLLECTIONS
        ),
        "c20_as_committed_is_legal_under_32_and_under_33": not (
            schema_binding_violations(base.oracle.representation, BASE_SCHEMA)
            or schema_binding_violations(base.oracle.representation, SCHEMA)
        ),
        "anchored_schemas_and_their_lift_paths_to_33": {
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
    assert older["c20_lift_ids"] == [LIFT_ID]
    assert older["c20_lifted_representation_unchanged"]
    assert older["c20_as_committed_is_legal_under_32_and_under_33"]
    paths = older["anchored_schemas_and_their_lift_paths_to_33"]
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
    """Recorded C20 is still the selected, certified successor under the
    schema-33 build, what the delivered readers see, and what a recording of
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
    c20 = sha(SUCCESSOR.read_bytes())
    out: dict[str, Any] = {
        "selected_is_recorded_c20_byte_for_byte": serialize_accepted_inputs(selected)
        == SUCCESSOR.read_bytes(),
        "selected_declares_schema_32_under_the_schema_33_build": (
            selected.oracle.schema_version,
            selected.oracle.schema_hash,
        )
        == BASE_SCHEMA,
        "selected_oracle_identity": oracle_identity(selected.oracle),
        "c20_not_superseded": c20 not in SUPERSEDED_ORACLE_SHA256,
        "c20_is_the_only_unsuperseded_claimant": [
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
        and not any("c21" in n.lower() for n in oracle_files()),
        "certified_release": [str(x) for x in CERTIFIED_RELEASE],
        "selector_files_sha256": {
            f: sha((REPO / f).read_bytes()) for f in SELECTOR_FILES
        },
    }
    for tag, inputs in (("c20", selected), ("preview", preview)):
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
    assert sel["selected_is_recorded_c20_byte_for_byte"] and sel["c20_not_superseded"]
    assert sel["selected_declares_schema_32_under_the_schema_33_build"]
    assert sel["selected_oracle_identity"] == BASE_ORACLE_IDENTITY
    assert sel["c20_is_the_only_unsuperseded_claimant"]
    assert sel["preview_not_in_committed_oracles"]
    assert sel["certified_release"][2] == BASE_PROJECTION
    assert sel["c20"]["equals_certified_release"]
    assert "incompatible_certification" not in sel["c20"]["certify"].values()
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
    parser.add_argument("--monsters", type=Path, required=True)
    parser.add_argument("--classes", type=Path, required=True)
    parser.add_argument("--dry", action="store_true")
    args = parser.parse_args()
    t0 = time.monotonic()
    where = checkout()
    bind_candidate(C21)
    for p, digest in PINS.items():
        assert sha(p.read_bytes()) == digest, p
    oracles_before = oracle_files()
    selectors_before = {f: sha((REPO / f).read_bytes()) for f in SELECTOR_FILES}
    accepted = private_inputs(
        args.inputs, {"monsters": args.monsters, "classes": args.classes}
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
                    "dry": "pins, sweep, candidate round trip, span search, anchors",
                    "checkout": where,
                    "sweep": swept,
                    "spans_pinned": found_spans == SPANS,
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
        path = HERE / f"preview/{b}-C21-PROPOSAL.json"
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
    for private in (args.inputs, args.monsters, args.classes, REPO):
        if private.resolve().as_posix() in text or str(private.resolve()) in text:
            raise AssertionError("a private or absolute path reached the report")
    # Not evidence: the unasserted report, so a failed proof can be read.
    (PREVIEW.parent / "c21-preview.unasserted.json").write_text(
        text, "utf-8", newline="\n"
    )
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
