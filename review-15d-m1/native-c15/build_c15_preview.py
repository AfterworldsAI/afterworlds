"""CRD Issue 15d -- native SIMULATED preview of raw candidate C15.

REVIEW MATERIAL ONLY: not an Owner acceptance, recording, publication or
activation. Run from a checkout of the pinned revision:

    python review-15d-m1/native-c15/build_c15_preview.py --inputs PRIVATE_DIR \
        --classes CLASSES_C13_PROPOSAL --foundations FOUNDATIONS_C14_PROPOSAL

Construction (the accepted C13 multi-batch chain, ``../native-c13/``, with the
C14 single-lift proofs, ``../native-c14/``):

* prior: the recorded C14 successor ``srd-5-2-1-corpus-8781d4e0-a3b-c14.json``
  at schema 26, read only;
* two touched batches, in the successor's anchor order: ``classes`` (12
  ``class_primary_ability`` facts, one per class ``core_traits``) and
  ``character-creation-foundations`` (the one ``multiclass_prerequisite`` on
  Multiclassing > Prerequisites, which moves prose_bound -> mixed). Each
  batch's accepted proposal is the one it was last recorded from, pinned by
  rendered digest and identity-matched to the successor's schema anchor:
  classes from C13 (``--classes``), Foundations from C14 (``--foundations``);
* one contextual provenance claim per fact on the one bound span holding its
  printed text, and one ExpectedRule per (component, family, span);
* each batch is excised claim-based (``scripts/excise.py``, unchanged) and its
  new proposal accepted natively with SIMULATED evidence. The proposals
  declare schema 27, so native acceptance verifies and records the lift
  ``5d-lift-schema-26-to-27``;
* control: the same chain with nothing added gives back recorded C14, lifted.

Every output is deterministic and write-once. The isolated release store is
only ever copied privately. The preview oracle and the proposals go to the
git-ignored ``preview/``; the asserted proofs go to ``reports/``.
"""

from __future__ import annotations

import argparse
import collections
import dataclasses
import hashlib
import importlib.util
import json
import re
import sys
import time
from pathlib import Path
from typing import Any
from uuid import UUID

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
#: The C5/C8/.../C14 native scripts, used in place and unchanged (pinned).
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
    AbilityScore,
    ClassPrimaryAbilityFact,
    MulticlassPrerequisiteFact,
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
    SCHEMA_26_HASH,
    SCHEMA_26_VERSION,
    SCHEMA_27_HASH,
    SCHEMA_27_VERSION,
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
    "5d-representation-schema-27",
    "66c262b0cb9b9ddcb1135c48c521279e0b00f3a5b0666ab1b920f5210072bf9c",  # pragma: allowlist secret  # noqa: E501
)
#: The recorded schema 26 is the frozen, registered lift source.
BASE_SCHEMA = (
    "5d-representation-schema-26",
    "af15dc5908b8ef2c076f4918112f175c067ccfca0264e3bb4617e1e7a2292948",  # pragma: allowlist secret  # noqa: E501
)
assert (REPRESENTATION_SCHEMA_VERSION, representation_schema_hash()) == SCHEMA
assert (SCHEMA_27_VERSION, SCHEMA_27_HASH) == SCHEMA
assert (SCHEMA_26_VERSION, SCHEMA_26_HASH) == BASE_SCHEMA
LIFT_ID = "5d-lift-schema-26-to-27"

CAND = HERE.parent / "candidate-c15"
C15 = CAND / "c15.json"
CANDIDATE = json.loads(C15.read_bytes())
SUCCESSOR = COMMITTED_ORACLE_DIR / CANDIDATE["baseline"]["oracle"]
SRC = REPO / "docs/sources/community/dnd-5e-srd-markdown"
assert CANDIDATE["baseline"]["schema"] == BASE_SCHEMA[0]
assert CANDIDATE["schema_delta"]["to"] == SCHEMA[0]
SCRIPT_PINS = {
    "common.py": "20761dc0f9e13007cbb7270dae6fad7ba6d122899aa2e30ea03e0153369d9b07",  # noqa: E501  # pragma: allowlist secret
    "excise.py": "80a177b3787ba563156bf7994759729c91af8fe699a429ce9ec2fbe29f0162a3",  # noqa: E501  # pragma: allowlist secret
}
#: The C14 recording's behaviour matrix: its 27 Hit Point cases are reused,
#: unchanged, to run the delivered sheet readers on C14 and on the preview.
C14_MATRIX = REPO / "review-15d-m1/recording-c14/recert/behaviour_matrix.py"
C14_MATRIX_SHA256 = "08bdc06acc8a3c5c9013e5e3e5ed4b2a7eb5e1babfa0e59c4837f8e106cc5022"  # noqa: E501  # pragma: allowlist secret
#: ... which loads the C13 recording's matrix for its sheet builders.
C13_MATRIX = REPO / "review-15d-m1/recording-c13/recert/behaviour_matrix.py"
#: Pinned: the recorded C14 successor, the raw C15 candidate, the native
#: scripts, the reused matrices, and (from the candidate's own pins) the SRD
#: source files.
PINS: dict[Path, str] = {
    SUCCESSOR: "dfbf56ea0e2c9b1f0f0240dae5bf069622f2c0e8bc8bdf9e6589158f082b015e",  # noqa: E501  # pragma: allowlist secret
    C15: "658afc8ef8c88f959a6006246c46b8699aabe8264bd02af549ed4788b265c318",  # noqa: E501  # pragma: allowlist secret
    C14_MATRIX: C14_MATRIX_SHA256,
    C13_MATRIX: "7080dd1d569bbbd5e8b4db6aadf35814eeb1a00ddaab46a9371bcdcbbbd94c68",  # noqa: E501  # pragma: allowlist secret
    **{SCRIPTS / n: d for n, d in SCRIPT_PINS.items()},
}
for _rel, _digest in CANDIDATE["pins"].items():
    assert PINS.setdefault(REPO / _rel, _digest) == _digest, _rel

#: The accepted proposal each touched batch was last recorded from: rendered
#: SHA-256, proposal identity, declared schema. In the successor's anchor
#: order. Classes was last recorded in C13 (``../recording-c13/
#: record_successor.py`` pins it), Foundations in C14 (``../recording-c14/
#: owner-acceptance.json``).
ACCEPTED: dict[str, tuple[str, str, str]] = {
    "classes": (
        "99c619833937c0d871bead3668ee2c6646785945147099477e3bcc0b702baff8",  # pragma: allowlist secret  # noqa: E501
        "8755d637d7cd3faae5c6e09d642b4b3e22f0e70c07c73fc4026b500a3ea3225b",  # pragma: allowlist secret  # noqa: E501
        "5d-representation-schema-25",
    ),
    "character-creation-foundations": (
        "57d5c7a396780a8aa5176bf71126f8a9dde3b6af7701946452027f27580a1191",  # pragma: allowlist secret  # noqa: E501
        "019b80189ee7784ab3b4e8f23ba74a55ff4a9c57ca265261911a249849810a9e",  # pragma: allowlist secret  # noqa: E501
        SCHEMA_26_VERSION,
    ),
}
FROM_PACKET = {
    "classes": "classes-C13-PROPOSAL.json (the C13 packet's rendered output)",
    "character-creation-foundations": (
        "character-creation-foundations-C14-PROPOSAL.json (the C14 packet's "
        "rendered output)"
    ),
}
#: Recorded C14's identities (``../recording-c14/recorded-followup.json``).
BASE_ORACLE_IDENTITY = "a05cedfb07604c3c728503ffa3dab04a7f555c3f50720e2e92602608df9a3210"  # pragma: allowlist secret  # noqa: E501
BASE_PROJECTION = "0c04114b-1e10-5eca-807c-176a5e0c124a"
assert CANDIDATE["baseline"]["projection"] == BASE_PROJECTION
STORE_LEAVES_SHA256 = "700b502bfd8091350677eb2ff8fe9263839829dc73638e0180ec2207c0f542f7"  # pragma: allowlist secret  # noqa: E501
#: Files whose content decides which successor is selected and shipped.
SELECTOR_FILES = (
    "src/afterworlds/ingestion/mechanical/oracle.py",
    "src/afterworlds/pipeline/rpg/capability.py",
    "MANIFEST.in",
    "pyproject.toml",
)

PREVIEW = HERE / "preview/srd-5-2-1-corpus-8781d4e0-a3b-c15-PREVIEW.json"
REPORT = HERE / "reports/c15-preview.json"
ORIGIN = (
    "CRD Issue 15d C15 native preview (review only): the accepted {batch} "
    "proposal {identity} with its raw C15 multiclass entry facts, at schema 27"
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
    "SIMULATION ONLY - CRD Issue 15d C15 native preview; not an Owner "
    "acceptance or authorization"
)
NEW_TYPES = {ClassPrimaryAbilityFact: 12, MulticlassPrerequisiteFact: 1}
FAMILIES = {cls.FAMILY.value: n for cls, n in NEW_TYPES.items()}
assert sorted(FAMILIES) == sorted(CANDIDATE["schema_delta"]["new_families"])
FACTS, COMPONENTS, MOVES = 13, 13, 1
RULE_KEY = ("character_creation.multiclassing", "prerequisites")
#: The Primary Ability rows (SRD 5.2.1, classes.md), transcribed here by hand
#: as class: (connective, abilities). An independent copy: the candidate
#: parses the source, this does not.
S, D, In, W, Ch = "strength", "dexterity", "intelligence", "wisdom", "charisma"
TABLE: dict[str, tuple[str, tuple[str, ...]]] = {
    "classes.barbarian": ("all_of", (S,)),
    "classes.bard": ("all_of", (Ch,)),
    "classes.cleric": ("all_of", (W,)),
    "classes.druid": ("all_of", (W,)),
    "classes.fighter": ("any_of", (S, D)),
    "classes.monk": ("all_of", (D, W)),
    "classes.paladin": ("all_of", (S, Ch)),
    "classes.ranger": ("all_of", (D, W)),
    "classes.rogue": ("all_of", (D,)),
    "classes.sorcerer": ("all_of", (Ch,)),
    "classes.warlock": ("all_of", (Ch,)),
    "classes.wizard": ("all_of", (In,)),
}
CLASS_KEYS = list(TABLE)
#: The already-typed multiclass entry grants, which must not move.
ENTRY_GRANTS = [
    (k + ".as_a_multiclass_character", "as_a_multiclass_character") for k in CLASS_KEYS
]
#: Accepted families near this rule that must not move anywhere in the file:
#: the entry grants, multiclass Hit Points, Heavy's score and feat
#: prerequisites (Grappler's "Strength or Dexterity 13+").
UNMOVED_FAMILIES = (
    "multiclass_proficiency_grant",
    "multiclass_skill_proficiency_choice",
    "multiclass_hit_points",
    "ability_score_requirement",
    "feat_prerequisite",
    "saving_throw_proficiency_grant",
    "hit_point_die",
)

# Source sweeps, independent of ``../candidate-c15/validate_c15.py``.
PRIMARY = re.compile(r"(?i)primary abilit")
THIRTEEN = re.compile(r"\b13\+|\b13 or higher|at least 13\b|scores? of 13\b")
LABEL = re.compile(r"^\s*<td>Primary Ability</td>$")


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


def private_inputs(
    root: Path, classes: Path, foundations: Path
) -> dict[str, MechanicalProposal]:
    """The accepted proposals of the touched batches, each pinned; the store
    is pointed at by ``common`` and only ever copied."""
    store, leaves = root / "rel/afterworlds.db", root / "rel/leaves.json"
    assert sha(store.read_bytes()) == c.STORE_SHA256, store
    assert sha(leaves.read_bytes()) == STORE_LEAVES_SHA256, leaves
    c.G1_WORK, c.STORE, c.LEAVES = store.parent, store, leaves
    out = {}
    for batch, path in (
        ("classes", classes),
        ("character-creation-foundations", foundations),
    ):
        rendered, identity, declared = ACCEPTED[batch]
        assert sha(path.read_bytes()) == rendered, batch
        p = load_proposal(path)
        assert proposal_identity(p) == identity, batch
        assert p.schema_version == declared, (batch, p.schema_version)
        out[batch] = p
    return out


def rows() -> list[dict[str, Any]]:
    """The candidate's facts, each decoded, re-encoded and source-checked, its
    abilities re-read from its quoted lines here and compared with the hand
    transcription."""
    out = []
    for f in CANDIDATE["facts"]:
        source, payload = f["source"], f["fact"]
        key = (f["record_key"], f["component_key"])
        fact = fact_from_payload(payload)
        assert type(fact) in NEW_TYPES, payload
        assert fact_payload(fact) == payload and not fact_invariant_violations(fact)
        if type(fact) is ClassPrimaryAbilityFact:
            first = source["line"]
            quoted = c.lines(source["file"])[first - 1 : first + 1]
            assert quoted == source["quotes"] and LABEL.match(quoted[0]), source
            cell = re.fullmatch(r"\s*<td>([A-Za-z ]+)</td>", quoted[1]).group(1)  # type: ignore[union-attr]
            connective = "any_of" if " or " in cell else "all_of"
            printed = tuple(w.lower() for w in re.split(r" or | and ", cell))
            want = TABLE[key[0]]
            assert (connective, printed) == want, (key, cell)
            stated = fact.any_of or fact.all_of
            assert (
                "any_of" if fact.any_of else "all_of",
                tuple(a.value for a in stated),
            ) == want, key
            assert key[1] == "core_traits"
            # Label and value cell together: a bare ability name also sits in
            # the Saving Throw row, and three payloads repeat across classes.
            needle = norm(" ".join(quoted))
        else:
            assert key == RULE_KEY
            assert c.lines(source["file"])[source["line"] - 1] == source["quote"]
            assert source["quote"].startswith(source["clause"])
            m = re.search(
                r"a score of at least (\d+) in the primary ability", source["clause"]
            )
            assert m and fact.minimum_score == int(m.group(1)) == 13
            assert fact.of_new_class and fact.of_current_classes
            assert "of the new class and your current classes" in source["clause"]
            needle = norm(source["clause"])
        out.append(
            {
                "key": key,
                "fact": fact,
                "payload": payload,
                "source": source,
                "needle": needle,
            }
        )
    assert len(out) == FACTS and len({r["key"] for r in out}) == COMPONENTS
    assert {r["key"][0] for r in out if r["key"] != RULE_KEY} == set(TABLE)
    assert collections.Counter(r["payload"]["family"] for r in out) == FAMILIES
    return out


def sweep() -> dict[str, Any]:
    """Every Primary Ability row, every "primary ability" line and every least
    score of 13 in the SRD sources, against the candidate's typed lines and
    its left-prose and already-typed lists."""
    labels: set[tuple[str, int]] = set()
    primary: set[tuple[str, int]] = set()
    thirteen: set[tuple[str, int]] = set()
    for path in sorted(SRC.glob("*.md")):
        for number, line in enumerate(path.read_text("utf-8").splitlines(), start=1):
            if LABEL.match(line):
                labels.add((path.name, number))
            if PRIMARY.search(line):
                primary.add((path.name, number))
            if THIRTEEN.search(line):
                thirteen.add((path.name, number))
    facts = rows()
    typed = {(r["source"]["file"], r["source"]["line"]) for r in facts}
    typed_rows = {t for t in typed if t[0] == "classes.md"}
    left = {(g["file"], n) for g in CANDIDATE["left_prose_bound"] for n in g["lines"]}
    elsewhere = {
        (g["file"], n)
        for g in CANDIDATE["not_in_this_candidate"]
        if "file" in g
        for n in g["lines"]
    }
    # The Class Overview cells print an ability, not the words "primary
    # ability", so they are not in ``primary``: found here by their content,
    # each must be listed as left prose and must agree with its class's row.
    text = (SRC / "character-creation.md").read_text("utf-8").splitlines()
    start = text.index("**Class Overview**")
    names = "|".join(a.value.capitalize() for a in AbilityScore)
    cell = re.compile(rf"^\s*<td>((?:{names})(?: (?:or|and) (?:{names}))*)</td>$")
    overview: dict[tuple[str, int], str] = {}
    for number in range(start + 1, text.index("</table>", start) + 1):
        if m := cell.match(text[number - 1]):
            klass = re.fullmatch(r"\s*<td>(\w+)</td>", text[number - 3]).group(1)  # type: ignore[union-attr]
            overview[("character-creation.md", number)] = (
                f"classes.{klass.lower()}:{m.group(1)}"
            )
    agrees = all(
        TABLE[k]
        == (
            "any_of" if " or " in v else "all_of",
            tuple(w.lower() for w in re.split(r" or | and ", v)),
        )
        for k, v in (x.split(":") for x in overview.values())
    )
    (rule_line,) = typed - typed_rows
    return {
        "primary_ability_rows_printed": len(labels),
        "primary_ability_rows_equal_the_candidates": labels == typed_rows,
        "class_overview_cells": len(overview),
        "class_overview_agrees_with_the_hand_transcribed_rows": agrees
        and len({v.split(":")[0] for v in overview.values()}) == 12,
        "primary_ability_lines": len(primary),
        "every_primary_ability_line_is_typed_or_left_prose": primary | overview.keys()
        == typed | left
        and not typed & left,
        "score_13_clauses": sorted(f"{a}:{b}" for a, b in thirteen),
        "every_score_13_clause_is_the_rule_or_already_typed_elsewhere": thirteen
        == {rule_line} | elsewhere,
    }


def assert_swept(swept: dict[str, Any]) -> None:
    assert all(v is True for v in swept.values() if isinstance(v, bool)), swept
    assert swept["primary_ability_rows_printed"] == 12
    assert swept["class_overview_cells"] == 12
    assert swept["score_13_clauses"] == [
        "character-creation.md:891",
        "equipment.md:74",
        "feats.md:71",
    ]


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
            # Only a component with no typed fact moves, and exactly as stated.
            assert (key in moves) == (not comp.all_facts()), key
            comp = dataclasses.replace(
                comp, facts=(*comp.facts, *added[key]), handling=now
            )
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
            "accepted_proposal_legal_under_schema_27": not schema_binding_violations(
                rep, SCHEMA
            ),
            "components_touched": sorted("/".join(k) for k in added),
            "facts_added": len(facts),
            "claims_added": len(claims),
            "expected_rules_added": sum(len(v) for v in rules.values()),
            "review_units_given_rules": sorted(rules),
            "handling_changed": sorted("/".join(k) for k in moves if k in added),
            "claimed_span": dict(sorted(chosen.items())),
        },
    )


def build(
    base: AcceptedInputs, accepted: dict[str, MechanicalProposal], facts: list[Any]
) -> dict[str, tuple[MechanicalProposal, MechanicalProposal, dict[str, Any]]]:
    owner: dict[tuple[str, str], str] = {}
    for batch, p in accepted.items():
        (anchor,) = [a for a in base.schema_anchors if a.batch_id == batch]
        assert anchor.proposal_identity == ACCEPTED[batch][1], batch
        for comp in p.proposed_representation.components:
            assert (
                owner.setdefault((comp.record_key, comp.semantic_key), batch) == batch
            )
    by_batch: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    for f in facts:
        by_batch[owner[f["key"]]].append(f)
    assert {b: len(v) for b, v in by_batch.items()} == {
        "classes": 12,
        "character-creation-foundations": 1,
    }
    leaves = c.leaf_texts()
    out = {b: build_one(b, accepted[b], by_batch[b], leaves) for b in ACCEPTED}
    assert sum(len(v[2]["handling_changed"]) for v in out.values()) == MOVES
    return out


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
    27 and otherwise unchanged, chained the same way, must give back recorded
    C14 lifted to schema 27."""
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
        "c14_lifted_oracle_identity": oracle_identity(lifted.oracle),
        "oracle_identity_equals_c14_lifted": oracle_identity(replayed.oracle)
        == oracle_identity(lifted.oracle),
        "everything_outside_acceptance_equals_c14_lifted": _outside_acceptance(
            serialize_accepted_inputs(replayed)
        )
        == _outside_acceptance(serialize_accepted_inputs(lifted)),
        "representation_equals_recorded_c14": all(
            set(getattr(replayed.oracle.representation, f))
            == set(getattr(base.oracle.representation, f))
            for f in COLLECTIONS
        ),
        "lifts": [lf.lift_id for lf in replayed.lifts][-2:],
    }


def assert_control(con: dict[str, Any]) -> None:
    assert con["oracle_identity_equals_c14_lifted"], con
    assert con["everything_outside_acceptance_equals_c14_lifted"]
    assert con["representation_equals_recorded_c14"]
    assert con["lifts"] == ["5d-lift-schema-25-to-26", LIFT_ID], con["lifts"]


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
    """What moved between recorded C14 and the preview, first on the two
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
        "file.representation_schema_is_schema_27": P["representation_schema"]
        == {"version": SCHEMA[0], "hash": SCHEMA[1]}
        and G["representation_schema"]
        == {"version": BASE_SCHEMA[0], "hash": BASE_SCHEMA[1]},
        "file.lifts_are_c14s_plus_exactly_26_to_27": P["acceptance"]["lifts"][:-1]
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
    out["acceptance.schema_anchors.order_is_c14s_with_the_touched_moved_last"] = [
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
    # Control: the same comparison detects a dropped candidate fact.
    fighter = ("classes.fighter", "core_traits")
    out["file.components.a_dropped_fact_is_detected"] = _canon(
        [x for x in pc[fighter]["facts"] if x["family"] != "class_primary_ability"]
    ) != _canon([*gc[fighter]["facts"], *want[fighter]])
    # Named: the twelve multiclass entry grants are byte-identical, and so are
    # their claims; every fact of the nearby accepted families is unchanged.
    out["named.entry_grant_components_identical"] = all(
        gc[k] == pc[k] for k in ENTRY_GRANTS
    )
    out["named.entry_grant_facts"] = sorted(
        f["family"] for k in ENTRY_GRANTS for f in pc[k]["facts"]
    ) == sorted(
        ["multiclass_proficiency_grant", "multiclass_skill_proficiency_choice"] * 12
    )

    def claims_on(X: dict[str, Any], keys: set[tuple[str, str]]) -> list[str]:
        return sorted(
            json.dumps(x, sort_keys=True)
            for x in X["representation"]["provenance"]
            if tuple(x["target_key"][:2]) in keys
        )

    out["named.entry_grant_claims_identical"] = claims_on(
        G, set(ENTRY_GRANTS)
    ) == claims_on(P, set(ENTRY_GRANTS)) and bool(claims_on(G, set(ENTRY_GRANTS)))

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
    ) == sorted((*r["key"], r["payload"]["family"], r["span"]) for r in facts)
    gob = {o["record_key"]: o for o in G["obligations"]}
    pob = {o["record_key"]: o for o in P["obligations"]}
    out["file.obligations.changed_records"] = _differing(gob, pob)
    out["file.obligations.each_gains_only_its_new_family"] = all(
        {**pob[k], "structured_fact_families": 0}
        == {**gob[k], "structured_fact_families": 0}
        and sorted(
            set(pob[k]["structured_fact_families"])
            - set(gob[k]["structured_fact_families"])
        )
        == sorted({r["payload"]["family"] for r in facts if r["key"][0] == k})
        and set(gob[k]["structured_fact_families"])
        <= set(pob[k]["structured_fact_families"])
        for k in out["file.obligations.changed_records"]
    )
    out["file.obligations.prerequisites_still_listed_with_the_prose"] = (
        RULE_KEY[1] in pob[RULE_KEY[0]]["prose_bound_components"]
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
    assert len(pres["file.components.changed"]) == COMPONENTS
    assert pres["file.components.handling_changes"] == [
        ["/".join(RULE_KEY), "prose_bound", "mixed"]
    ]
    before, after = pres["file.components.facts_before_after"]
    assert after == before + FACTS
    before, after = pres["file.provenance.count_before_after"]
    assert after == before + FACTS and pres["file.provenance.removed"] == 0
    assert pres["file.provenance.added"] == FACTS
    assert pres["file.review_units.rules_added"] == FACTS
    assert sorted(pres["file.obligations.changed_records"]) == sorted(
        [*CLASS_KEYS, RULE_KEY[0]]
    )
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


def entry_rules(rep: Any) -> tuple[dict[str, Any], MulticlassPrerequisiteFact]:
    primary = {k[0]: f for k, f in new_facts(rep) if type(f) is ClassPrimaryAbilityFact}
    (rule,) = [f for _, f in new_facts(rep) if type(f) is MulticlassPrerequisiteFact]
    assert len(primary) == 12
    return primary, rule


def qualifies(
    rep: Any, scores: dict[str, int], new: str, current: tuple[str, ...]
) -> bool:
    """The rule as typed: each named class's primary ability at the minimum,
    an any_of row by any one of its abilities, an all_of row by all."""
    primary, rule = entry_rules(rep)

    def met(key: str) -> bool:
        f = primary[key]
        ok = [
            scores.get(a.value, 10) >= rule.minimum_score for a in f.any_of or f.all_of
        ]
        return any(ok) if f.any_of else all(ok)

    named = ((new,) if rule.of_new_class else ()) + (
        current if rule.of_current_classes else ()
    )
    return all(met(k) for k in named)


#: (scores, new class, current classes, expected, depends on the "or"
#: reading). Classes are written without the ``classes.`` prefix.
CASES: dict[str, tuple[dict[str, int], str, tuple[str, ...], bool, bool]] = {
    "source_example.barbarian_str13_into_druid_wis13": (
        {S: 13, W: 13},
        "druid",
        ("barbarian",),
        True,
        False,
    ),
    "source_example.barbarian_str13_into_druid_wis12": (
        {S: 13, W: 12},
        "druid",
        ("barbarian",),
        False,
        False,
    ),
    "barbarian_str12_into_druid_wis13": (
        {S: 12, W: 13},
        "druid",
        ("barbarian",),
        False,
        False,
    ),
    "exactly_13_passes.rogue_into_wizard": (
        {D: 13, In: 13},
        "wizard",
        ("rogue",),
        True,
        False,
    ),
    "wizard_int12_into_rogue": ({D: 15, In: 12}, "rogue", ("wizard",), False, False),
    "into_monk.dex13_wis12": ({D: 13, W: 12}, "monk", ("rogue",), False, False),
    "into_monk.dex13_wis13": ({D: 13, W: 13}, "monk", ("rogue",), True, False),
    "into_paladin.str13_cha12": (
        {S: 13, Ch: 12},
        "paladin",
        ("fighter",),
        False,
        False,
    ),
    "paladin_str13_cha15_into_bard": (
        {S: 13, Ch: 15},
        "bard",
        ("paladin",),
        True,
        False,
    ),
    "paladin_str12_cha15_into_bard": (
        {S: 12, Ch: 15},
        "bard",
        ("paladin",),
        False,
        False,
    ),
    "ranger_dex13_wis13_into_cleric": (
        {D: 13, W: 13},
        "cleric",
        ("ranger",),
        True,
        False,
    ),
    "two_current.wizard_cleric_into_warlock_all_13": (
        {In: 13, W: 13, Ch: 13},
        "warlock",
        ("wizard", "cleric"),
        True,
        False,
    ),
    "two_current.cleric_wis12": (
        {In: 13, W: 12, Ch: 13},
        "warlock",
        ("wizard", "cleric"),
        False,
        False,
    ),
    "or_reading.fighter_dex13_str8_into_rogue": (
        {S: 8, D: 13},
        "rogue",
        ("fighter",),
        True,
        True,
    ),
    "or_reading.fighter_str13_dex8_into_barbarian": (
        {S: 13, D: 8},
        "barbarian",
        ("fighter",),
        True,
        True,
    ),
    "or_reading.into_fighter_with_dex13_only": (
        {S: 8, D: 13, In: 13},
        "fighter",
        ("wizard",),
        True,
        True,
    ),
    # Refused under either reading of "or".
    "fighter_str12_dex12_into_rogue": (
        {S: 12, D: 12},
        "rogue",
        ("fighter",),
        False,
        False,
    ),
}


def entry_cases(rep: Any) -> dict[str, Any]:
    primary, rule = entry_rules(rep)
    found = {
        name: qualifies(rep, scores, f"classes.{n}", tuple(f"classes.{x}" for x in cur))
        for name, (scores, n, cur, _, _) in CASES.items()
    }
    return {
        "stated": {
            k: {
                "any_of": [a.value for a in f.any_of],
                "all_of": [a.value for a in f.all_of],
            }
            for k, f in sorted(primary.items())
        },
        "stated_equals_the_hand_transcribed_rows": {
            k: (
                "any_of" if f.any_of else "all_of",
                tuple(a.value for a in f.any_of or f.all_of),
            )
            for k, f in primary.items()
        }
        == TABLE,
        "rule": fact_payload(rule),
        "qualifies": found,
        "expected": {n: v[3] for n, v in CASES.items()},
        "every_case_as_expected": all(found[n] == v[3] for n, v in CASES.items()),
        "cases_depending_on_the_or_reading": sorted(
            n for n, v in CASES.items() if v[4]
        ),
        "abilities_named": sorted(
            {a.value for f in primary.values() for a in f.any_of or f.all_of}
        ),
        "constitution_is_no_class_primary_ability": AbilityScore.CONSTITUTION
        not in {a for f in primary.values() for a in f.any_of or f.all_of},
    }


def assert_cases(found: dict[str, Any]) -> None:
    assert all(v is True for v in found.values() if isinstance(v, bool)), found
    assert found["rule"] == {
        "family": "multiclass_prerequisite",
        "minimum_score": 13,
        "of_new_class": True,
        "of_current_classes": True,
    }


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


def _swap(key: tuple[str, str], cls: type, **changes: Any) -> Any:
    def comp(x: Any) -> Any:
        hit = [f for f in x.facts if type(f) is cls]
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


A = AbilityScore
P_ = ClassPrimaryAbilityFact
FIGHTER = ("classes.fighter", "core_traits")
MONK = ("classes.monk", "core_traits")
PALADIN = ("classes.paladin", "core_traits")
RANGER = ("classes.ranger", "core_traits")
WIZARD = ("classes.wizard", "core_traits")
PREREQ = MulticlassPrerequisiteFact

#: Malformed variants, each of which native validation must refuse with a
#: finding holding the needle ("" is any finding). The refusing findings are
#: written to the report, which is write-once.
MALFORMED: dict[str, tuple[Any, str]] = {
    "fighter_or_made_and": (
        _swap(FIGHTER, P_, any_of=(), all_of=(A.STRENGTH, A.DEXTERITY)),
        "",
    ),
    "monk_and_made_or": (
        _swap(MONK, P_, any_of=(A.DEXTERITY, A.WISDOM), all_of=()),
        "",
    ),
    "paladin_charisma_dropped": (_swap(PALADIN, P_, all_of=(A.STRENGTH,)), ""),
    "fighter_states_both_fields": (
        _swap(FIGHTER, P_, all_of=(A.CONSTITUTION,)),
        "states exactly one of",
    ),
    "wizard_states_neither_field": (
        _swap(WIZARD, P_, all_of=()),
        "states exactly one of",
    ),
    "fighter_choice_of_one": (_swap(FIGHTER, P_, any_of=(A.STRENGTH,)), "at least two"),
    "ranger_wisdom_twice": (
        _swap(RANGER, P_, all_of=(A.DEXTERITY, A.WISDOM, A.WISDOM)),
        "names each ability at most once",
    ),
    "monk_states_a_second_primary_ability": (
        _add(MONK, P_(any_of=(), all_of=(A.WISDOM,))),
        "a class has at most one",
    ),
    "primary_ability_on_the_multiclassing_record": (
        _add(RULE_KEY, P_(any_of=(), all_of=(A.STRENGTH,))),
        "sits only on a class record's core_traits",
    ),
    "prerequisite_stated_a_second_time": (
        _add(
            ("character_creation.multiclassing", "proficiencies"),
            PREREQ(minimum_score=13, of_new_class=True, of_current_classes=True),
        ),
        "a release states it at most once",
    ),
    "prerequisite_score_12": (_swap(RULE_KEY, PREREQ, minimum_score=12), ""),
    "prerequisite_score_0": (
        _swap(RULE_KEY, PREREQ, minimum_score=0),
        "below its least source-valid value",
    ),
    "prerequisite_for_no_class": (
        _swap(RULE_KEY, PREREQ, of_new_class=False, of_current_classes=False),
        "new or the current",
    ),
    "prerequisites_left_prose_bound_while_holding_the_rule": (
        lambda rep: _edit(
            rep,
            RULE_KEY,
            lambda x: dataclasses.replace(x, handling=ComponentHandling.PROSE_BOUND),
        ),
        "prose_bound",
    ),
    "prerequisite_without_its_claim": (_without_claim(RULE_KEY), ""),
    "monk_primary_ability_without_its_claim": (_without_claim(MONK), ""),
}


def schema_26_refusals(rep: Any) -> dict[str, Any]:
    new = [f for _, f in new_facts(rep)]
    whole = schema_binding_violations(rep, BASE_SCHEMA)
    return {
        "schema_27_family_facts": len(new),
        "every_new_fact_refused_under_26": all(
            post_schema_3_violations(f, BASE_SCHEMA[0]) for f in new
        ),
        "every_new_fact_admitted_under_27": not any(
            post_schema_3_violations(f, SCHEMA[0]) for f in new
        ),
        "preview_declared_at_26_violations": len(whole),
        "preview_declared_at_26_first": whole[:2],
        "preview_declared_at_27_violations": len(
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
                out["schema_26_declaration"] = schema_26_refusals(
                    candidate.representation
                )
                out["entry_cases"] = entry_cases(candidate.representation)
                ids = {}
                for tag, x in (("preview", preview), ("c14_lifted", lifted)):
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
                    s, ids["c14_lifted"].projection_uuid, preview.oracle
                )
                back = run_publication_gate(
                    s, ids["preview"].projection_uuid, lifted.oracle
                )
                still = run_publication_gate(
                    s, ids["c14_lifted"].projection_uuid, lifted.oracle
                )
                out.update(
                    projection=str(ids["preview"].projection_uuid),
                    payload_hash=ids["preview"].payload_hash,
                    c14_lifted_projection=str(ids["c14_lifted"].projection_uuid),
                    c14_lifted_payload_hash=ids["c14_lifted"].payload_hash,
                    own_gate_passed=own.passed and not own.failures,
                    own_gate_failures=[f.detail for f in own.failures][:5],
                    c14_lifted_refused_against_preview=not cross.passed,
                    preview_refused_against_c14_lifted=not back.passed,
                    c14_lifted_own_gate_passes=still.passed and not still.failures,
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
    s26 = nat["schema_26_declaration"]
    assert s26["schema_27_family_facts"] == FACTS
    assert (
        s26["every_new_fact_refused_under_26"]
        and s26["every_new_fact_admitted_under_27"]
    )
    assert s26["preview_declared_at_26_violations"] > 0
    assert s26["preview_declared_at_27_violations"] == 0
    assert_cases(nat["entry_cases"])
    assert (
        nat["preview_reconstruction_clean"] and nat["c14_lifted_reconstruction_clean"]
    )
    assert nat["own_gate_passed"] and nat["c14_lifted_own_gate_passes"]
    assert nat["c14_lifted_refused_against_preview"]
    assert nat["preview_refused_against_c14_lifted"]
    assert len({nat["projection"], nat["c14_lifted_projection"], BASE_PROJECTION}) == 3


def older_schemas(
    base: AcceptedInputs, accepted: dict[str, MechanicalProposal]
) -> tuple[AcceptedInputs, dict[str, Any]]:
    """Everything accepted under an earlier schema reads unchanged under 27."""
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
        "c14_lift_ids": [r.lift_id for r in records],
        "c14_lifted_representation_unchanged": all(
            getattr(lifted.oracle.representation, f)
            == getattr(base.oracle.representation, f)
            for f in COLLECTIONS
        ),
        "c14_as_committed_is_legal_under_26_and_under_27": not (
            schema_binding_violations(base.oracle.representation, BASE_SCHEMA)
            or schema_binding_violations(base.oracle.representation, SCHEMA)
        ),
        "anchored_schemas_and_their_lift_paths_to_27": {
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
    assert older["c14_lift_ids"] == [LIFT_ID]
    assert older["c14_lifted_representation_unchanged"]
    assert older["c14_as_committed_is_legal_under_26_and_under_27"]
    paths = older["anchored_schemas_and_their_lift_paths_to_27"]
    assert all(p and p[-1] == LIFT_ID for p in paths.values()), paths
    assert older["accepted_proposals_declared_schema"] == {
        b: v[2] for b, v in ACCEPTED.items()
    }


def oracle_files() -> dict[str, str]:
    return {
        p.name: sha(p.read_bytes()) for p in sorted(COMMITTED_ORACLE_DIR.glob("*.json"))
    }


def readers(old: Any, new: Any) -> dict[str, Any]:
    """The delivered readers of the touched records, on C14 and the preview.

    ``grants`` and ``sheet_legality`` pick facts by type from these
    components, so the inputs they can see are compared directly; the sheet
    readers are also run on the C14 recording's 27 Hit Point cases."""
    from afterworlds.pipeline.rpg.sheet_legality import (
        hit_point_failures,
        hit_point_rules,
        revision_failures,
    )

    spec = importlib.util.spec_from_file_location("c14_matrix", C14_MATRIX)
    assert spec and spec.loader
    matrix = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(matrix)
    sheets, revisions, level_1 = matrix.cases()
    outcome = matrix.c13.outcome

    def visible(index: Any) -> dict[str, list[str]]:
        seen = {}
        for key in CLASS_KEYS + [k for k, _ in ENTRY_GRANTS] + [RULE_KEY[0]]:
            record = index.records.get(key)
            assert record is not None, key
            for comp in record.components:
                seen[f"{key}/{comp.semantic_key}"] = sorted(
                    json.dumps(fact_payload(f.fact), sort_keys=True)
                    for f in comp.facts
                    if type(f.fact) not in NEW_TYPES
                )
        return seen

    sheet = {
        name: [outcome(hit_point_failures(i, s)) for i in (old, new)]
        for name, s in sheets.items()
    }
    revision = {
        name: [outcome(revision_failures(i, level_1, p)) for i in (old, new)]
        for name, p in revisions.items()
    }
    return {
        "every_other_fact_on_the_touched_records_identical": visible(old)
        == visible(new),
        "components_compared": len(visible(new)),
        "hit_point_rules_equal": hit_point_rules(old) == hit_point_rules(new),
        "hit_point_cases": len(sheet) + len(revision),
        "hit_point_cases_identical": all(
            a == b for a, b in [*sheet.values(), *revision.values()]
        ),
    }


def selection(preview: AcceptedInputs) -> dict[str, Any]:
    """Recorded C14 is still the selected, certified successor under the
    schema-27 build, what the delivered readers see, and what a recording of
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
    c14 = sha(SUCCESSOR.read_bytes())
    out: dict[str, Any] = {
        "selected_is_recorded_c14_byte_for_byte": serialize_accepted_inputs(selected)
        == SUCCESSOR.read_bytes(),
        "selected_declares_schema_26_under_the_schema_27_build": (
            selected.oracle.schema_version,
            selected.oracle.schema_hash,
        )
        == BASE_SCHEMA,
        "selected_oracle_identity": oracle_identity(selected.oracle),
        "c14_not_superseded": c14 not in SUPERSEDED_ORACLE_SHA256,
        "c14_is_the_only_unsuperseded_claimant": [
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
        and not any("c15" in n.lower() for n in oracle_files()),
        "certified_release": [str(x) for x in CERTIFIED_RELEASE],
        "selector_files_sha256": {
            f: sha((REPO / f).read_bytes()) for f in SELECTOR_FILES
        },
    }
    for tag, inputs in (("c14", selected), ("preview", preview)):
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


def assert_selection(sel: dict[str, Any]) -> None:
    assert sel["selected_is_recorded_c14_byte_for_byte"] and sel["c14_not_superseded"]
    assert sel["selected_declares_schema_26_under_the_schema_27_build"]
    assert sel["selected_oracle_identity"] == BASE_ORACLE_IDENTITY
    assert sel["c14_is_the_only_unsuperseded_claimant"]
    assert sel["preview_not_in_committed_oracles"]
    assert sel["certified_release"][2] == BASE_PROJECTION
    assert sel["c14"]["equals_certified_release"]
    assert {k: v for k, v in sel["c14"]["certify"].items() if v != "certified"} == {
        "contest": "missing_authority"
    }, sel["c14"]["certify"]
    assert not sel["preview"]["equals_certified_release"]
    assert set(sel["preview"]["certify"].values()) == {"incompatible_certification"}
    r = sel["readers"]
    assert r["every_other_fact_on_the_touched_records_identical"], r
    assert r["hit_point_rules_equal"] and r["hit_point_cases_identical"], r
    assert r["hit_point_cases"] == 27
    assert sel["records_with_changed_components"] == sorted([*CLASS_KEYS, RULE_KEY[0]])


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--classes", type=Path, required=True)
    parser.add_argument("--foundations", type=Path, required=True)
    parser.add_argument("--dry", action="store_true")
    args = parser.parse_args()
    t0 = time.monotonic()
    for path, digest in PINS.items():
        assert sha(path.read_bytes()) == digest, path
    oracles_before = oracle_files()
    selectors_before = {f: sha((REPO / f).read_bytes()) for f in SELECTOR_FILES}
    accepted = private_inputs(args.inputs, args.classes, args.foundations)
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
                {"sweep": swept, **{b: v[2] for b, v in built.items()}}, indent=1
            )
        )
        return
    rendered = {b: render(v[1]).encode("utf-8") for b, v in built.items()}
    preview = chain(base, built)
    data = serialize_accepted_inputs(preview)
    print("built", round(time.monotonic() - t0), "s", flush=True)
    print("preview", emit(PREVIEW, data), sha(data), flush=True)
    for b, text in rendered.items():
        path = HERE / f"preview/{b}-C15-PROPOSAL.json"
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
        "reused_c14_matrix_sha256": C14_MATRIX_SHA256,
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
    for private in (args.inputs, args.classes, args.foundations, REPO):
        if private.resolve().as_posix() in text or str(private.resolve()) in text:
            raise AssertionError("a private or absolute path reached the report")
    # Not evidence: the unasserted report, so a failed proof can be read.
    (PREVIEW.parent / "c15-preview.unasserted.json").write_text(text, "utf-8")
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
