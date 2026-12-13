"""CRD Issue 15d -- native SIMULATED preview of raw candidate C20.

REVIEW MATERIAL ONLY: not an Owner acceptance, recording, publication or
activation. Run from a checkout of the pinned revision:

    python review-15d-m1/native-c20/build_c20_preview.py --inputs PRIVATE_DIR \
        --damage COMBAT_DAMAGE_BREAKING_PROPOSAL --classes CLASSES_C19_PROPOSAL \
        [--dry]

Construction (``native-c19/build_c19_preview.py``, adapted to C20's two
batches):

* prior: the recorded C19 successor ``srd-5-2-1-corpus-8781d4e0-a3b-c19.json``
  at schema 31, read only;
* two touched batches, in the base's anchor order: ``combat-damage-breaking``
  (the Hit Point ceiling on ``play.damage_and_healing/receiving_healing``) and
  ``classes`` (Relentless Rage's save option; Persistent Rage's Initiative
  regain and its duration and early-end replacements; Feral Instinct's
  Initiative Advantage, the accepted ``advantage`` family). Four components move
  prose_bound -> mixed. Each batch's accepted proposal is the one it was last
  recorded from, pinned by rendered digest and identity-matched to the base's
  schema anchor;
* one contextual provenance claim per fact and source span, and one
  ExpectedRule per component and family;
* each batch is excised claim-based (``scripts/excise.py``, unchanged) and its
  new proposal accepted natively with SIMULATED evidence. The proposals declare
  schema 32, so native acceptance verifies and records ``5d-lift-schema-31-to-32``;
* control: the same chain with nothing added gives back recorded C19, lifted.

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
#: The C5/C8/.../C19 native scripts, used in place and unchanged (pinned).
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
    AdvantageFact,
    ClassLevelMultiple,
    ComponentReference,
    EffectDurationReplacementFact,
    EffectEndsEarlyReplacementFact,
    FeatureUseRestorationFact,
    HitPointCeilingFact,
    ProvenanceClaim,
    ProvenanceRole,
    ProvenanceTargetKind,
    RestKind,
    ZeroHitPointSaveOptionFact,
    fact_from_payload,
    fact_invariant_violations,
    fact_payload,
    fact_target_key,
    post_schema_3_violations,
    representation_schema_hash,
)
from afterworlds.ingestion.mechanical.schema_lift import (  # noqa: E402
    SCHEMA_31_HASH,
    SCHEMA_31_VERSION,
    SCHEMA_32_HASH,
    SCHEMA_32_VERSION,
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
    "5d-representation-schema-32",
    "0019fd65c81f33b98a9519113907d3b7cf6b5175b4d88e8750229101db40ec25",  # pragma: allowlist secret  # noqa: E501
)
#: The recorded schema 31 is the frozen, registered lift source.
BASE_SCHEMA = (
    "5d-representation-schema-31",
    "a7a29f4e1f8e55453fd4cf2cc365adcfb5d027ffe39f6a392754f5443e33234c",  # pragma: allowlist secret  # noqa: E501
)
assert (REPRESENTATION_SCHEMA_VERSION, representation_schema_hash()) == SCHEMA
assert (SCHEMA_32_VERSION, SCHEMA_32_HASH) == SCHEMA
assert (SCHEMA_31_VERSION, SCHEMA_31_HASH) == BASE_SCHEMA
LIFT_ID = "5d-lift-schema-31-to-32"
PRIOR_LIFT_ID = "5d-lift-schema-30-to-31"

#: SHA-256 of the committed ``oracles/srd-5-2-1-corpus-8781d4e0-a3b-c19.json``
#: (``../recording-c19/README.md``).
BASE_SHA256 = "bac6df17d9b3e472431b6995ab11b455518f473151a2b70940f16b38b89010e7"  # noqa: E501  # pragma: allowlist secret
#: ``oracle_identity`` of recorded C19 (``../recording-c19/codex-approval.json``).
BASE_ORACLE_IDENTITY = "245a05a432918905a19c3e7a9a646c0591ba8679cefba83390d2f3e9425a0007"  # noqa: E501  # pragma: allowlist secret
#: Recorded C19's projection UUID (``CERTIFIED_RELEASE[2]``).
BASE_PROJECTION = "4b8a3123-4f46-55f8-9692-fa6e31a940ae"

SUCCESSOR = COMMITTED_ORACLE_DIR / "srd-5-2-1-corpus-8781d4e0-a3b-c19.json"
CAND = HERE.parent / "candidate-c20"
C20 = CAND / "c20.json"
C19_CANDIDATE = HERE.parent / "candidate-c19/c19.json"
SCRIPT_PINS = {
    "common.py": "20761dc0f9e13007cbb7270dae6fad7ba6d122899aa2e30ea03e0153369d9b07",  # noqa: E501  # pragma: allowlist secret
    "excise.py": "80a177b3787ba563156bf7994759729c91af8fe699a429ce9ec2fbe29f0162a3",  # noqa: E501  # pragma: allowlist secret
}
#: Pinned: the recorded C19 successor, the C19 candidate, the native scripts,
#: and (from the candidate's own pins, in ``bind_candidate``) the SRD sources
#: and the raw C20 candidate.
PINS: dict[Path, str] = {
    SUCCESSOR: BASE_SHA256,
    C19_CANDIDATE: "14e61d2e5217bc901dbcb812624e352f84dd6a35c2f50b510adf987c9170dc7d",  # noqa: E501  # pragma: allowlist secret
    **{SCRIPTS / n: d for n, d in SCRIPT_PINS.items()},
}
CANDIDATE: dict[str, Any] = {}

#: The accepted proposal each touched batch is recorded from, in the base's
#: anchor order: rendered SHA-256, proposal identity, declared schema.
ACCEPTED: dict[str, tuple[str, str, str]] = {
    "combat-damage-breaking": (
        "b079df28332cb88ec6276a441c39709d5dfa0422ae8810a6aca3c695baee0ebd",  # pragma: allowlist secret  # noqa: E501
        "75ce69ce7e2e5da48743dcb24c066540b90bdf9a116ba84e78959759be5cea7d",  # pragma: allowlist secret  # noqa: E501
        "5d-representation-schema-19",
    ),
    "classes": (
        "88b54e94a58c3bb82b12d70531ac78c3e18a6d6f961186d99830515054dd4af8",  # pragma: allowlist secret  # noqa: E501
        "de3ef5ac0959fc10172b3c284da1bea215c7f6748adbaf7b18bfc9ef17c93e49",  # pragma: allowlist secret  # noqa: E501
        "5d-representation-schema-31",
    ),
}
FROM_PACKET = {
    "combat-damage-breaking": "combat-damage-breaking-PROPOSAL.json (the 15c native packet's rendered output)",  # noqa: E501
    "classes": "classes-C19-PROPOSAL.json (the C19 packet's rendered output)",
}
STORE_LEAVES_SHA256 = "700b502bfd8091350677eb2ff8fe9263839829dc73638e0180ec2207c0f542f7"  # pragma: allowlist secret  # noqa: E501
#: Files whose content decides which successor is selected and shipped.
SELECTOR_FILES = (
    "src/afterworlds/ingestion/mechanical/oracle.py",
    "src/afterworlds/pipeline/rpg/capability.py",
    "MANIFEST.in",
    "pyproject.toml",
)

PREVIEW = HERE / "preview/srd-5-2-1-corpus-8781d4e0-a3b-c20-PREVIEW.json"
REPORT = HERE / "reports/c20-preview.json"
ORIGIN = (
    "CRD Issue 15d C20 native preview (review only): the accepted {batch} "
    "proposal {identity} with its raw C20 facts ({what}), at schema 32"
)
#: Per batch. combat-damage-breaking keeps the reviewed revision's wording, so
#: its rendered proposal stays byte-identical; Feral Instinct is in classes.
ORIGIN_WHAT = {
    "combat-damage-breaking": "Relentless Rage, Persistent Rage and the Hit Point "
    "ceiling",
    "classes": "Feral Instinct, Relentless Rage, Persistent Rage and the Hit Point "
    "ceiling",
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
SIMULATED_AT = "2026-12-12T00:00:00Z"
SIMULATED_RULE = (
    "SIMULATION ONLY - CRD Issue 15d C20 native preview; not an Owner "
    "acceptance or authorization"
)
#: The five schema-32 families, and how many facts of each C20 adds.
NEW_TYPES = {
    ZeroHitPointSaveOptionFact: 1,
    FeatureUseRestorationFact: 1,
    EffectDurationReplacementFact: 1,
    EffectEndsEarlyReplacementFact: 1,
    HitPointCeilingFact: 1,
}
FAMILIES = {cls.FAMILY.value: n for cls, n in NEW_TYPES.items()}
#: Accepted families C20 reuses, and how many facts of each it adds.
REUSED = {AdvantageFact.FAMILY.value: 1}
FACTS, COMPONENTS, MOVES = 6, 4, 4
RAGE_REC, BARB = "classes.barbarian.rage", "classes.barbarian"
HEAL = "play.damage_and_healing"
RELENTLESS = ("classes.barbarian.relentless_rage", "relentless_rage")
PERSISTENT = ("classes.barbarian.persistent_rage", "persistent_rage")
CEILING = (HEAL, "receiving_healing")
FERAL = ("classes.barbarian.feral_instinct", "feral_instinct")
#: The recorded fact Feral Instinct's payload is byte-identical to.
INVISIBLE = ("glossary.invisible", "surprise")
RAGE = (RAGE_REC, "rage")
DURATION = (RAGE_REC, "duration")
PROGRESSION = (BARB, "progression")
FLOOR = (HEAL, "hit_points")
BATCH_OF = {
    RELENTLESS: "classes",
    PERSISTENT: "classes",
    CEILING: "combat-damage-breaking",
    FERAL: "classes",
}
TOUCHED_RECORDS = sorted({k[0] for k in BATCH_OF})
MOVED = sorted(BATCH_OF)
#: The spans each component's facts are claimed on (found by search, then held
#: to these). Relentless Rage's second is :317's.
SPANS: dict[tuple[tuple[str, str], str], tuple[str, ...]] = {
    (RELENTLESS, "zero_hit_point_save_option"): tuple(
        sorted(
            (
                "db67f0d3-cb6a-552b-9d80-9f7ba03edd6a",
                "08d2b7ab-3658-5474-9216-92e9cb7590fc",
            )
        )
    ),
    (PERSISTENT, "feature_use_restoration"): ("e3b3289b-f387-5573-bde5-d7b81eb689f9",),
    (PERSISTENT, "effect_duration_replacement"): (
        "843f1daf-bac7-5ccf-bef9-6d55d2f2a7ef",
    ),
    (PERSISTENT, "effect_ends_early_replacement"): (
        "843f1daf-bac7-5ccf-bef9-6d55d2f2a7ef",
    ),
    (CEILING, "hit_point_ceiling"): ("aae9ae8f-214e-5adc-8c26-a2bf1ce0b0bd",),
    (FERAL, "advantage"): ("4a6cffd0-b0aa-5c55-bf86-109fb1a69e35",),
}
#: Accepted siblings (Rage's components the replacements name, the class table,
#: and the damage-and-healing rules beside the ceiling) that must stay
#: byte-identical.
SIBLINGS = (
    RAGE,
    DURATION,
    (RAGE_REC, "strength_advantage"),
    (RAGE_REC, "damage_resistance"),
    (RAGE_REC, "rage_damage"),
    (RAGE_REC, "no_concentration_or_spells"),
    PROGRESSION,
    FLOOR,
    (HEAL, "falling_unconscious"),
    (HEAL, "massive_damage"),
    (HEAL, "hit_point_maximum_of_0"),
    (HEAL, "death_saving_throws"),
    (HEAL, "damage_at_0_hit_points"),
    (HEAL, "stabilizing"),
    (HEAL, "knocking_out"),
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
    assert path.resolve() == C20.resolve(), path
    CANDIDATE.update(cand)
    assert CANDIDATE["baseline"]["schema"] == BASE_SCHEMA[0]
    assert CANDIDATE["baseline"]["oracle"] == SUCCESSOR.name
    assert CANDIDATE["anchored_successor_sha256"] == BASE_SHA256
    assert CANDIDATE["schema_delta"]["to"] == SCHEMA[0]
    assert CANDIDATE["schema_delta"]["new_families"] == sorted(FAMILIES)
    assert CANDIDATE["schema_delta"]["reused_families"] == sorted(REUSED)
    PINS[C20] = sha(path.read_bytes())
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
    assert {(r["key"], r["payload"]["family"]) for r in out} == set(SPANS)
    found = collections.Counter(r["payload"]["family"] for r in out)
    assert found == collections.Counter({**FAMILIES, **REUSED}), found
    return out


def sweep() -> dict[str, Any]:
    """Every non-blank line of both features, against what C20 types and its
    left-prose list; the ceiling's one line."""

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
    c19 = pinned_json(C19_CANDIDATE)
    features = (
        block("classes.md", "#### Level 7: Feral Instinct")
        | block("classes.md", "#### Level 11: Relentless Rage")
        | block("classes.md", "#### Level 15: Persistent Rage")
    )
    return {
        "feature_lines": len(features),
        "every_feature_line_is_typed_or_left_prose": features
        <= typed("classes.md") | listed("left_prose_bound", "classes.md"),
        "typed_class_lines_are_300_315_317_329_331": typed("classes.md")
        == {300, 315, 317, 329, 331},
        "typed_play_lines_are_1205": typed("playing-the-game.md") == {1205},
        "c19_left_prose_kept_whole": CANDIDATE["left_prose_bound"][
            : len(c19["left_prose_bound"])
        ]
        == c19["left_prose_bound"],
        "c19_persistent_rage_row_superseded": [
            g["lines"] for g in CANDIDATE["supersedes_c19_not_in_this_candidate"]
        ]
        == [[331]],
    }


def assert_swept(swept: dict[str, Any]) -> None:
    assert all(v is True for v in swept.values() if isinstance(v, bool)), swept
    # Headings included, as validate_c20.py counts them.
    assert swept["feature_lines"] == 8, swept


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
    assert set(moves) == set(added), (batch, sorted(moves))
    components = []
    for comp in rep.components:
        key = (comp.record_key, comp.semantic_key)
        if key in moves:
            before, after = moves[key]
            assert comp.handling is before is ComponentHandling.PROSE_BOUND, key
            assert not comp.facts and not comp.options, key
            comp = dataclasses.replace(comp, facts=tuple(added[key]), handling=after)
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
            "accepted_proposal_legal_under_schema_32": not schema_binding_violations(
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
    32 and otherwise unchanged, chained the same way, must give back recorded
    C19 lifted to schema 32."""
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
        "c19_lifted_oracle_identity": oracle_identity(lifted.oracle),
        "oracle_identity_equals_c19_lifted": oracle_identity(replayed.oracle)
        == oracle_identity(lifted.oracle),
        "everything_outside_acceptance_equals_c19_lifted": _outside_acceptance(
            serialize_accepted_inputs(replayed)
        )
        == _outside_acceptance(serialize_accepted_inputs(lifted)),
        "representation_equals_recorded_c19": all(
            set(getattr(replayed.oracle.representation, f))
            == set(getattr(base.oracle.representation, f))
            for f in COLLECTIONS
        ),
        "lifts": [lf.lift_id for lf in replayed.lifts][-2:],
    }


def assert_control(con: dict[str, Any]) -> None:
    assert con["oracle_identity_equals_c19_lifted"], con
    assert con["everything_outside_acceptance_equals_c19_lifted"]
    assert con["representation_equals_recorded_c19"]
    assert con["lifts"] == [PRIOR_LIFT_ID, LIFT_ID], con["lifts"]


def candidate_facts(rep: Any) -> list[tuple[tuple[str, str], Any]]:
    """Every fact on the four candidate components."""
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
    """What moved between recorded C19 and the preview, first on the two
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
        "file.representation_schema_is_schema_32": P["representation_schema"]
        == {"version": SCHEMA[0], "hash": SCHEMA[1]}
        and G["representation_schema"]
        == {"version": BASE_SCHEMA[0], "hash": BASE_SCHEMA[1]},
        "file.lifts_are_c19s_plus_exactly_31_to_32": P["acceptance"]["lifts"][:-1]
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
    out["acceptance.schema_anchors.order_is_c19s_with_the_touched_moved_last"] = [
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
        gc[k]["facts"] == []
        and _canon(pc[k]["facts"]) == _canon(want[k])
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
    # Named siblings, byte for byte; every C19 fact kept.
    out["named.siblings_identical"] = {"/".join(k): gc[k] == pc[k] for k in SIBLINGS}
    c19 = pinned_json(C19_CANDIDATE)
    out["named.c19_facts"] = len(c19["facts"])
    out["named.every_c19_fact_kept_byte_identical"] = all(
        canon(f["fact"])
        in [canon(x) for x in X[(f["record_key"], f["component_key"])]["facts"]]
        for f in c19["facts"]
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
    # Every accepted fact of every family is kept, and exactly C20's are added.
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
    assert pres["named.c19_facts"] == 17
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
    """Read back from the preview: the six facts, and what they name."""
    (save,) = facts_on(rep, RELENTLESS)
    regain, duration, ends = (
        next(f for f in facts_on(rep, PERSISTENT) if type(f) is cls)
        for cls in (
            FeatureUseRestorationFact,
            EffectDurationReplacementFact,
            EffectEndsEarlyReplacementFact,
        )
    )
    (ceiling,) = facts_on(rep, CEILING)
    names = {type(f).__name__ for f in facts_on(rep, RAGE)} | {
        type(f).__name__ for f in facts_on(rep, DURATION)
    }
    (feral,) = facts_on(rep, FERAL)
    return {
        "feral_instinct": fact_payload(feral),
        "feral_instinct_is_a_recorded_invisible_fact": feral
        in facts_on(rep, INVISIBLE),
        "relentless": [
            save.while_active.record_key,
            save.while_active.component_key,
            save.save.value,
            save.dc,
            save.dc_increase_per_later_use,
            [r.value for r in save.dc_resets_on_finishing],
            save.hit_points_on_success.class_record_key,
            save.hit_points_on_success.times,
        ],
        "initiative_regain": [
            regain.uses_of.record_key,
            regain.uses_of.component_key,
            regain.on.value,
            regain.not_again_until_finishing.value,
        ],
        "persistent_duration": [
            duration.of.component_key,
            duration.lasts.amount,
            duration.lasts.unit.value,
            duration.lasts.or_until,
        ],
        "persistent_ends_early": [
            [
                w.has_condition.value if w.has_condition else None,
                w.dons_armor.value if w.dons_armor else None,
            ]
            for w in ends.when
        ],
        "ceiling": ceiling.at_most.value,
        "replaced_rage_facts_still_recorded": sorted(names),
        "the_floor_beside_the_ceiling_is_unchanged": [
            fact_payload(f) for f in facts_on(rep, FLOOR)
        ],
    }


def assert_cases(found: dict[str, Any]) -> None:
    assert found["feral_instinct"] == {
        "family": "advantage",
        "roll": {"ability": None, "actor": "subject", "context": "initiative"},
        "state": "advantage",
    }, found["feral_instinct"]
    assert found["feral_instinct_is_a_recorded_invisible_fact"]
    assert found["relentless"] == [
        RAGE_REC,
        "rage",
        "constitution",
        10,
        5,
        ["short_rest", "long_rest"],
        BARB,
        2,
    ], found["relentless"]
    assert found["initiative_regain"] == [
        RAGE_REC,
        "rage",
        "rolling_initiative",
        "long_rest",
    ]
    assert found["persistent_duration"] == ["duration", 10, "minute", None]
    assert found["persistent_ends_early"] == [["unconscious", None], [None, "heavy"]]
    assert found["ceiling"] == "hit_point_maximum"
    assert {
        "FeatureUsesFact",
        "EffectLastsFact",
        "EffectEndsEarlyFact",
        "EffectExtensionFact",
    } <= set(found["replaced_rage_facts_still_recorded"]), found[
        "replaced_rage_facts_still_recorded"
    ]
    assert found["the_floor_beside_the_ceiling_is_unchanged"] == [
        {"family": "hit_point_bound", "minimum_current": 0}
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


def _move(src: tuple[str, str], dst: tuple[str, str], cls: type) -> Any:
    def edit(rep: Any) -> Any:
        fact = _fact(src, cls)(rep)
        return _add(dst, fact)(_drop(src, _is(cls))(rep))

    return edit


def _second(key: tuple[str, str], cls: type, **changes: Any) -> Any:
    return lambda rep: _add(key, dataclasses.replace(_fact(key, cls)(rep), **changes))(
        rep
    )


def _ref(key: tuple[str, str]) -> ComponentReference:
    return ComponentReference(record_key=key[0], component_key=key[1])


SAVE, REGAIN = ZeroHitPointSaveOptionFact, FeatureUseRestorationFact
LASTS, ENDS = EffectDurationReplacementFact, EffectEndsEarlyReplacementFact


def _drop_needle(family: str) -> str:
    return f"requires fact family '{family}', which the component does not carry"


#: Malformed variants, each of which native validation must refuse with a
#: finding holding the needle ("" is any finding).
MALFORMED: dict[str, tuple[Any, str]] = {
    "save_option_on_a_general_rule": (
        _move(RELENTLESS, CEILING, SAVE),
        "zero_hit_point_save_option sits only on a class feature",
    ),
    "regain_on_a_general_rule": (
        _move(PERSISTENT, CEILING, REGAIN),
        "feature_use_restoration sits only on a class feature",
    ),
    "ceiling_on_a_class_feature": (
        _move(CEILING, PERSISTENT, HitPointCeilingFact),
        "hit_point_ceiling sits only on a general rule",
    ),
    "ceiling_on_a_class_record": (
        _move(CEILING, PROGRESSION, HitPointCeilingFact),
        "hit_point_ceiling sits only on a general rule",
    ),
    "a_second_regain": (
        _second(PERSISTENT, REGAIN, not_again_until_finishing=RestKind.SHORT_REST),
        "a component has at most one",
    ),
    "regain_names_its_own_record": (
        _swap(PERSISTENT, _is(REGAIN), uses_of=_ref(PERSISTENT)),
        "feature_use_restoration.uses_of names",
    ),
    "regain_names_a_component_without_uses": (
        _swap(PERSISTENT, _is(REGAIN), uses_of=_ref(DURATION)),
        "holding feature_uses",
    ),
    "duration_replaces_a_component_without_lasts": (
        _swap(PERSISTENT, _is(LASTS), of=_ref(RAGE)),
        "holding effect_lasts",
    ),
    "end_replaces_a_component_without_an_end": (
        _swap(PERSISTENT, _is(ENDS), of=_ref(RAGE)),
        "holding effect_ends_early",
    ),
    "save_while_a_general_rule": (
        _swap(RELENTLESS, _is(SAVE), while_active=_ref(FLOOR)),
        "zero_hit_point_save_option.while_active names",
    ),
    "save_while_a_missing_component": (
        _swap(RELENTLESS, _is(SAVE), while_active=_ref((RAGE_REC, "no_such"))),
        "zero_hit_point_save_option.while_active names",
    ),
    "hit_points_by_a_non_class": (
        _swap(
            RELENTLESS,
            _is(SAVE),
            hit_points_on_success=ClassLevelMultiple(
                class_record_key=RAGE_REC, times=2
            ),
        ),
        "counts the level of",
    ),
    "resets_out_of_rest_order": (
        _swap(
            RELENTLESS,
            _is(SAVE),
            dc_resets_on_finishing=(RestKind.LONG_REST, RestKind.SHORT_REST),
        ),
        "",
    ),
    "dc_of_zero": (
        _swap(RELENTLESS, _is(SAVE), dc=0),
        "is below its least source-valid value",
    ),
    "save_option_dropped": (
        _drop(RELENTLESS, _is(SAVE)),
        _drop_needle("zero_hit_point_save_option"),
    ),
    "regain_dropped": (
        _drop(PERSISTENT, _is(REGAIN)),
        _drop_needle("feature_use_restoration"),
    ),
    "duration_dropped": (
        _drop(PERSISTENT, _is(LASTS)),
        _drop_needle("effect_duration_replacement"),
    ),
    "end_dropped": (
        _drop(PERSISTENT, _is(ENDS)),
        _drop_needle("effect_ends_early_replacement"),
    ),
    "ceiling_dropped": (
        _drop(CEILING, _is(HitPointCeilingFact)),
        _drop_needle("hit_point_ceiling"),
    ),
    "save_option_without_its_claims": (_without_claims(RELENTLESS, _is(SAVE)), ""),
    "feral_advantage_dropped": (
        _drop(FERAL, _is(AdvantageFact)),
        _drop_needle("advantage"),
    ),
    "feral_advantage_without_its_claims": (
        _without_claims(FERAL, _is(AdvantageFact)),
        "",
    ),
}


def schema_31_refusals(rep: Any) -> dict[str, Any]:
    new = [f for _, f in new_family_facts(rep)]
    # C19's facts on C19's own components: the same payloads recur elsewhere
    # (Resistance on other records), which are not C19's.
    c19 = pinned_json(C19_CANDIDATE)["facts"]
    kept = {(f["record_key"], f["component_key"], canon(f["fact"])) for f in c19}
    old = [
        f
        for x in rep.components
        for f in x.all_facts()
        if (x.record_key, x.semantic_key, canon(fact_payload(f))) in kept
    ]
    whole = schema_binding_violations(rep, BASE_SCHEMA)
    reused = [f for f in facts_on(rep, FERAL) if fact_payload(f)["family"] in REUSED]
    return {
        "reused_family_facts": len(reused),
        "every_reused_family_fact_admitted_under_31_and_32": not any(
            post_schema_3_violations(f, v)
            for f in reused
            for v in (BASE_SCHEMA[0], SCHEMA[0])
        ),
        "schema_32_family_facts": len(new),
        "every_new_family_fact_refused_under_31": all(
            post_schema_3_violations(f, BASE_SCHEMA[0]) for f in new
        ),
        "every_new_family_fact_admitted_under_32": not any(
            post_schema_3_violations(f, SCHEMA[0]) for f in new
        ),
        "c19_facts": len(old),
        "every_c19_fact_admitted_under_31_and_32": not any(
            post_schema_3_violations(f, v)
            for f in old
            for v in (BASE_SCHEMA[0], SCHEMA[0])
        ),
        "preview_declared_at_31_violations": len(whole),
        "preview_declared_at_31_first": whole[:2],
        "preview_declared_at_32_violations": len(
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
                out["schema_31_declaration"] = schema_31_refusals(
                    candidate.representation
                )
                out["feature_cases"] = feature_cases(candidate.representation)
                ids = {}
                for tag, x in (("preview", preview), ("c19_lifted", lifted)):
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
                    s, ids["c19_lifted"].projection_uuid, preview.oracle
                )
                back = run_publication_gate(
                    s, ids["preview"].projection_uuid, lifted.oracle
                )
                still = run_publication_gate(
                    s, ids["c19_lifted"].projection_uuid, lifted.oracle
                )
                out.update(
                    projection=str(ids["preview"].projection_uuid),
                    payload_hash=ids["preview"].payload_hash,
                    c19_lifted_projection=str(ids["c19_lifted"].projection_uuid),
                    c19_lifted_payload_hash=ids["c19_lifted"].payload_hash,
                    own_gate_passed=own.passed and not own.failures,
                    own_gate_failures=[f.detail for f in own.failures][:5],
                    c19_lifted_refused_against_preview=not cross.passed,
                    preview_refused_against_c19_lifted=not back.passed,
                    c19_lifted_own_gate_passes=still.passed and not still.failures,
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
    s31 = nat["schema_31_declaration"]
    assert s31["schema_32_family_facts"] == sum(NEW_TYPES.values())
    assert s31["c19_facts"] == 17
    assert s31["reused_family_facts"] == sum(REUSED.values())
    assert s31["every_reused_family_fact_admitted_under_31_and_32"]
    assert s31["every_new_family_fact_refused_under_31"]
    assert s31["every_new_family_fact_admitted_under_32"]
    assert s31["every_c19_fact_admitted_under_31_and_32"]
    assert s31["preview_declared_at_31_violations"] > 0
    assert s31["preview_declared_at_32_violations"] == 0
    assert_cases(nat["feature_cases"])
    assert (
        nat["preview_reconstruction_clean"] and nat["c19_lifted_reconstruction_clean"]
    )
    assert nat["own_gate_passed"] and nat["c19_lifted_own_gate_passes"]
    assert nat["c19_lifted_refused_against_preview"]
    assert nat["preview_refused_against_c19_lifted"]
    assert len({nat["projection"], nat["c19_lifted_projection"], BASE_PROJECTION}) == 3


def older_schemas(
    base: AcceptedInputs, accepted: dict[str, MechanicalProposal]
) -> tuple[AcceptedInputs, dict[str, Any]]:
    """Everything accepted under an earlier schema reads unchanged under 32."""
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
        "c19_lift_ids": [r.lift_id for r in records],
        "c19_lifted_representation_unchanged": all(
            getattr(lifted.oracle.representation, f)
            == getattr(base.oracle.representation, f)
            for f in COLLECTIONS
        ),
        "c19_as_committed_is_legal_under_31_and_under_32": not (
            schema_binding_violations(base.oracle.representation, BASE_SCHEMA)
            or schema_binding_violations(base.oracle.representation, SCHEMA)
        ),
        "anchored_schemas_and_their_lift_paths_to_32": {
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
    assert older["c19_lift_ids"] == [LIFT_ID]
    assert older["c19_lifted_representation_unchanged"]
    assert older["c19_as_committed_is_legal_under_31_and_under_32"]
    paths = older["anchored_schemas_and_their_lift_paths_to_32"]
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
    of the touched records, Rage and the class table, the candidate's own
    removed from the preview."""
    added = collections.Counter(
        (f"{r['key'][0]}/{r['key'][1]}", canon(r["payload"])) for r in facts
    )

    def visible(index: Any) -> collections.Counter[tuple[str, str]]:
        seen: collections.Counter[tuple[str, str]] = collections.Counter()
        for key in (*TOUCHED_RECORDS, RAGE_REC, BARB):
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
    """Recorded C19 is still the selected, certified successor under the
    schema-32 build, what the delivered readers see, and what a recording of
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
    c19 = sha(SUCCESSOR.read_bytes())
    out: dict[str, Any] = {
        "selected_is_recorded_c19_byte_for_byte": serialize_accepted_inputs(selected)
        == SUCCESSOR.read_bytes(),
        "selected_declares_schema_31_under_the_schema_32_build": (
            selected.oracle.schema_version,
            selected.oracle.schema_hash,
        )
        == BASE_SCHEMA,
        "selected_oracle_identity": oracle_identity(selected.oracle),
        "c19_not_superseded": c19 not in SUPERSEDED_ORACLE_SHA256,
        "c19_is_the_only_unsuperseded_claimant": [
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
        and not any("c20" in n.lower() for n in oracle_files()),
        "certified_release": [str(x) for x in CERTIFIED_RELEASE],
        "selector_files_sha256": {
            f: sha((REPO / f).read_bytes()) for f in SELECTOR_FILES
        },
    }
    for tag, inputs in (("c19", selected), ("preview", preview)):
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
    assert sel["selected_is_recorded_c19_byte_for_byte"] and sel["c19_not_superseded"]
    assert sel["selected_declares_schema_31_under_the_schema_32_build"]
    assert sel["selected_oracle_identity"] == BASE_ORACLE_IDENTITY
    assert sel["c19_is_the_only_unsuperseded_claimant"]
    assert sel["preview_not_in_committed_oracles"]
    assert sel["certified_release"][2] == BASE_PROJECTION
    assert sel["c19"]["equals_certified_release"]
    assert "incompatible_certification" not in sel["c19"]["certify"].values()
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
    parser.add_argument("--damage", type=Path, required=True)
    parser.add_argument("--classes", type=Path, required=True)
    parser.add_argument("--dry", action="store_true")
    args = parser.parse_args()
    t0 = time.monotonic()
    where = checkout()
    bind_candidate(C20)
    for p, digest in PINS.items():
        assert sha(p.read_bytes()) == digest, p
    oracles_before = oracle_files()
    selectors_before = {f: sha((REPO / f).read_bytes()) for f in SELECTOR_FILES}
    accepted = private_inputs(
        args.inputs,
        {"combat-damage-breaking": args.damage, "classes": args.classes},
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
        path = HERE / f"preview/{b}-C20-PROPOSAL.json"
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
    for private in (args.inputs, args.damage, args.classes, REPO):
        if private.resolve().as_posix() in text or str(private.resolve()) in text:
            raise AssertionError("a private or absolute path reached the report")
    # Not evidence: the unasserted report, so a failed proof can be read.
    (PREVIEW.parent / "c20-preview.unasserted.json").write_text(text, "utf-8")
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
