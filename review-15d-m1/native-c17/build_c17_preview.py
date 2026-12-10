"""CRD Issue 15d -- native SIMULATED preview of raw candidate C17.

REVIEW MATERIAL ONLY: not an Owner acceptance, recording, publication or
activation. Run from a checkout of the pinned revision:

    python review-15d-m1/native-c17/build_c17_preview.py --inputs PRIVATE_DIR \
        --classes CLASSES_C15_PROPOSAL

Construction (the accepted C15 single-batch chain, ``../native-c15/``):

* prior: the recorded C16 successor ``srd-5-2-1-corpus-8781d4e0-a3b-c16.json``
  at schema 28, read only;
* one touched batch, ``classes``: nine facts on four Barbarian components
  (Rage's Bonus Action entry and its uses with their rest recovery, two
  Strength Advantage facts, Rage's duration, early end, extension and cap,
  and Primal Knowledge's Strength option). Three Rage components move
  prose_bound -> mixed. The accepted proposal is the one the batch was last
  recorded from (C15, ``--classes``), pinned by rendered digest and
  identity-matched to the successor's schema anchor;
* one contextual provenance claim per fact and bound span holding its printed
  text (the extension is printed across three spans; every other fact sits
  in one), and one ExpectedRule per (component, family, spans): the two
  Strength Advantage facts share one;
* the batch is excised claim-based (``scripts/excise.py``, unchanged) and its
  new proposal accepted natively with SIMULATED evidence. The proposal
  declares schema 29, so native acceptance verifies and records the lift
  ``5d-lift-schema-28-to-29``;
* control: the same chain with nothing added gives back recorded C16, lifted.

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
#: The C5/C8/.../C16 native scripts, used in place and unchanged (pinned).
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
    SKILL_ABILITY,
    AbilityScore,
    ActionCost,
    ActionEconomyFact,
    AdvantageFact,
    AdvantageState,
    ArmorCategory,
    CheckAbilityOptionFact,
    ComponentReference,
    ConditionKind,
    EarlyEnd,
    EffectEndsEarlyFact,
    EffectExtensionFact,
    EffectExtensionMeans,
    EffectLastsFact,
    EffectMaximumDurationFact,
    ElapsedSpan,
    FeatureUsesFact,
    ProgressionEntryFact,
    ProvenanceClaim,
    ProvenanceRole,
    ProvenanceTargetKind,
    RecurrenceBoundary,
    RestKind,
    RollContext,
    Skill,
    SpanEnd,
    TimeUnit,
    TurnBoundary,
    TurnOwner,
    TurnWhich,
    UseRegain,
    fact_from_payload,
    fact_invariant_violations,
    fact_payload,
    fact_target_key,
    post_schema_3_violations,
    representation_schema_hash,
)
from afterworlds.ingestion.mechanical.schema_lift import (  # noqa: E402
    SCHEMA_28_HASH,
    SCHEMA_28_VERSION,
    SCHEMA_29_HASH,
    SCHEMA_29_VERSION,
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
    "5d-representation-schema-29",
    "ed6ff27fe85be0593a3bc4746f47f96846b7dbf499615688d35ec1fcf699abcd",  # pragma: allowlist secret  # noqa: E501
)
#: The recorded schema 28 is the frozen, registered lift source.
BASE_SCHEMA = (
    "5d-representation-schema-28",
    "bc74d62bff5d48f6a5ca3cb6e046a8b83461b5a02ac25887c08154a3d89c432d",  # pragma: allowlist secret  # noqa: E501
)
assert (REPRESENTATION_SCHEMA_VERSION, representation_schema_hash()) == SCHEMA
assert (SCHEMA_29_VERSION, SCHEMA_29_HASH) == SCHEMA
assert (SCHEMA_28_VERSION, SCHEMA_28_HASH) == BASE_SCHEMA
LIFT_ID = "5d-lift-schema-28-to-29"
PRIOR_LIFT_ID = "5d-lift-schema-27-to-28"

CAND = HERE.parent / "candidate-c17"
C17 = CAND / "c17.json"
CANDIDATE = json.loads(C17.read_bytes())
SUCCESSOR = COMMITTED_ORACLE_DIR / CANDIDATE["baseline"]["oracle"]
SRC = REPO / "docs/sources/community/dnd-5e-srd-markdown"
assert CANDIDATE["baseline"]["schema"] == BASE_SCHEMA[0]
assert CANDIDATE["schema_delta"]["to"] == SCHEMA[0]
SCRIPT_PINS = {
    "common.py": "20761dc0f9e13007cbb7270dae6fad7ba6d122899aa2e30ea03e0153369d9b07",  # noqa: E501  # pragma: allowlist secret
    "excise.py": "80a177b3787ba563156bf7994759729c91af8fe699a429ce9ec2fbe29f0162a3",  # noqa: E501  # pragma: allowlist secret
}
#: Pinned: the recorded C16 successor, the raw C17 candidate, the native
#: scripts, and (from the candidate's own pins) the SRD source file.
PINS: dict[Path, str] = {
    SUCCESSOR: "6aa3ac8d43b756c51465db81e53ff9428a6b392c624dc8bcdcf92739f118a0a5",  # noqa: E501  # pragma: allowlist secret
    C17: "0802ad76d421356f1e988ce8cab67d1107c344d2c61f7db2ca18bbcd8f593bfd",  # noqa: E501  # pragma: allowlist secret
    **{SCRIPTS / n: d for n, d in SCRIPT_PINS.items()},
}
for _rel, _digest in CANDIDATE["pins"].items():
    assert PINS.setdefault(REPO / _rel, _digest) == _digest, _rel

#: The accepted proposal the classes batch was last recorded from (C15,
#: ``../recording-c15/codex-approval.json``): rendered SHA-256, proposal
#: identity, declared schema.
ACCEPTED: dict[str, tuple[str, str, str]] = {
    "classes": (
        "52e9acde99a2107edd9956b0cfb13a95a8222fb7939ddccda5113866dfd0dbe7",  # pragma: allowlist secret  # noqa: E501
        "a1da46fa68ce12d89bf4cec2e76b3d5c088a0d12e5a971fed78040878c122581",  # pragma: allowlist secret  # noqa: E501
        "5d-representation-schema-27",
    ),
}
FROM_PACKET = {
    "classes": "classes-C15-PROPOSAL.json (the C15 packet's rendered output)"
}
#: Recorded C16's identities (``../recording-c16/recorded-followup.json``).
BASE_ORACLE_IDENTITY = "7a305841a6e052c950cc08b629d6468ac0fd9838b31a8e872213fa607f31d37a"  # pragma: allowlist secret  # noqa: E501
BASE_PROJECTION = "ef142713-f553-5673-8cc7-8317c0947081"
assert CANDIDATE["baseline"]["projection"] == BASE_PROJECTION
STORE_LEAVES_SHA256 = "700b502bfd8091350677eb2ff8fe9263839829dc73638e0180ec2207c0f542f7"  # pragma: allowlist secret  # noqa: E501
#: Files whose content decides which successor is selected and shipped.
SELECTOR_FILES = (
    "src/afterworlds/ingestion/mechanical/oracle.py",
    "src/afterworlds/pipeline/rpg/capability.py",
    "MANIFEST.in",
    "pyproject.toml",
)

PREVIEW = HERE / "preview/srd-5-2-1-corpus-8781d4e0-a3b-c17-PREVIEW.json"
REPORT = HERE / "reports/c17-preview.json"
ORIGIN = (
    "CRD Issue 15d C17 native preview (review only): the accepted {batch} "
    "proposal {identity} with its raw C17 Rage and Primal Knowledge facts, at "
    "schema 29"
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
SIMULATED_AT = "2026-12-09T00:00:00Z"
SIMULATED_RULE = (
    "SIMULATION ONLY - CRD Issue 15d C17 native preview; not an Owner "
    "acceptance or authorization"
)
#: The schema-29 families; the two reused families are accepted since long.
NEW_TYPES = {
    EffectLastsFact: 1,
    CheckAbilityOptionFact: 1,
    FeatureUsesFact: 1,
    EffectEndsEarlyFact: 1,
    EffectExtensionFact: 1,
    EffectMaximumDurationFact: 1,
}
FAMILIES = {cls.FAMILY.value: n for cls, n in NEW_TYPES.items()}
assert sorted(FAMILIES) == sorted(CANDIDATE["schema_delta"]["new_families"])
assert CANDIDATE["schema_delta"]["new_vocabulary"] == {
    EffectExtensionMeans.__name__: sorted(m.value for m in EffectExtensionMeans)
}
CANDIDATE_TYPES = {ActionEconomyFact, AdvantageFact, *NEW_TYPES}
#: Facts, components, handling moves, expected rules, provenance claims.
FACTS, COMPONENTS, MOVES, RULES, CLAIMS = 9, 4, 3, 8, 11
RAGE_REC, PRIMAL_REC = "classes.barbarian.rage", "classes.barbarian.primal_knowledge"
RAGE = (RAGE_REC, "rage")
STRENGTH_ADV = (RAGE_REC, "strength_advantage")
DURATION = (RAGE_REC, "duration")
PRIMAL = (PRIMAL_REC, "primal_knowledge")
#: The Barbarian Features table's Rages column: its progression_entry rows.
COLUMN = ("classes.barbarian", "progression", "rages")
_ENTRY, _USES = (
    "b95bbb21-8027-5a7f-852b-7117cfb317ab",
    "337b0444-e254-5988-81f4-7188b2523018",
)  # noqa: E501
_LASTS = "349ffdd0-7301-599a-be11-a4dad95b9405"
_MEANS = "a7ea2279-9764-5432-960e-5651a7ff06e7"
_CAP = "345f62af-cdf8-542a-9b35-059b6fddda8b"
#: The bound spans each fact's text sits in, by (component, family), found by
#: search and then held to these ids (read from recorded C16 before the build).
SPANS: dict[tuple[tuple[str, str], str], tuple[str, ...]] = {
    (RAGE, "action_economy"): (_ENTRY,),
    (RAGE, "feature_uses"): (_USES,),
    (STRENGTH_ADV, "advantage"): ("ceaf529d-e224-570d-a568-1aba1a0c6ecd",),
    (DURATION, "effect_lasts"): (_LASTS,),
    (DURATION, "effect_ends_early"): (_LASTS,),
    (DURATION, "effect_extension"): tuple(sorted((_LASTS, _MEANS, _CAP))),
    (DURATION, "effect_maximum_duration"): (_CAP,),
    (PRIMAL, "check_ability_option"): ("343b1755-b6bb-50a7-a59f-a6720c669ab9",),
}
KEYS = {k for k, _ in SPANS}
#: The Rage components that stay prose_bound and fact-free.
UNTOUCHED_RAGE = ("damage_resistance", "rage_damage", "no_concentration_or_spells")
#: The five skills, transcribed here by hand from classes.md:284 (an
#: independent copy: the candidate parses the source, this does not).
FIVE = ("acrobatics", "intimidation", "perception", "stealth", "survival")
#: Accepted families on the Barbarian records that must not move.
UNMOVED_FAMILIES = (
    "skill_proficiency_choice",
    "progression_entry",
    "character_advancement_row",
    "action_economy",
    "advantage",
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
    """The candidate's facts, each decoded, re-encoded and source-checked
    against its quoted line, read again here."""
    text = c.lines("classes.md")
    out = []
    for f in CANDIDATE["facts"]:
        source, payload = f["source"], f["fact"]
        sources = [source, *f.get("more_sources", [])]
        key = (f["record_key"], f["component_key"])
        fact = fact_from_payload(payload)
        assert type(fact) in CANDIDATE_TYPES, payload
        assert fact_payload(fact) == payload and not fact_invariant_violations(fact)
        for s in sources:
            assert s["file"] == "classes.md"
            assert text[s["line"] - 1] == s["quote"]
            assert s["clause"] in s["quote"]
        quote = " ".join(s["quote"] for s in sources)
        family = payload["family"]
        if (key, family) == (RAGE, "action_economy"):
            assert fact == ActionEconomyFact(ActionCost.BONUS_ACTION)
            assert "You can enter it as a Bonus Action" in quote
        elif (key, family) == (RAGE, "feature_uses"):
            assert fact == USES, fact
            assert "in the Rages column of the Barbarian Features table" in quote
            assert "regain one expended use when you finish a Short Rest" in quote
            assert "regain all expended uses when you finish a Long Rest" in quote
        elif key == STRENGTH_ADV:
            assert type(fact) is AdvantageFact
            assert fact.state is AdvantageState.ADVANTAGE
            assert fact.roll.ability is AbilityScore.STRENGTH
            assert quote.endswith("Strength checks and Strength saving throws.")
        elif (key, family) == (DURATION, "effect_lasts"):
            assert fact == EffectLastsFact(duration=NEXT_END)
            assert "The Rage lasts until the end of your next turn" in quote
        elif (key, family) == (DURATION, "effect_ends_early"):
            assert fact == ENDS, fact
            assert (
                "ends early if you don Heavy armor or have the Incapacitated" in quote
            )
        elif (key, family) == (DURATION, "effect_extension"):
            assert fact == EXTENSION, fact
            assert [s["line"] for s in sources] == [250, 252, 253, 254, 256]
            assert "If your Rage is still active on your next turn" in quote
            assert "Each time the Rage is extended, it lasts until the end" in quote
        elif (key, family) == (DURATION, "effect_maximum_duration"):
            assert fact == CAP, fact
            assert quote.endswith("You can maintain a Rage for up to 10 minutes.")
        else:
            assert key == PRIMAL and fact == OPTION, fact
            assert "make it as a Strength check" in quote
            assert "while your Rage is active" in quote
        # The span's text drops the markdown emphasis of a run-in heading.
        needles = [norm(re.sub(r"^_[^_]+\._ ", "", s["clause"])) for s in sources]
        out.append(
            {
                "key": key,
                "fact": fact,
                "payload": payload,
                "source": source,
                "needles": needles,
            }
        )
    assert len(out) == FACTS and len({r["key"] for r in out}) == COMPONENTS
    assert {(r["key"], r["payload"]["family"]) for r in out} == set(SPANS)
    contexts = sorted(
        r["fact"].roll.context.value for r in out if r["key"] == STRENGTH_ADV
    )
    assert contexts == ["ability_check", "saving_throw"], contexts
    found = collections.Counter(
        r["payload"]["family"] for r in out if type(r["fact"]) in NEW_TYPES
    )
    assert found == FAMILIES, found
    return out


def sweep() -> dict[str, Any]:
    """Every non-blank line of Rage and Primal Knowledge, against the
    candidate's typed lines and its left-prose and already-typed lists."""
    text = (SRC / "classes.md").read_text("utf-8").splitlines()

    def feature(title: str) -> set[int]:
        start = text.index(f"#### {title}")
        end = next(i for i in range(start + 1, len(text)) if text[i].startswith("#"))
        return {n + 1 for n in range(start, end) if text[n].strip()}

    def heading(n: int) -> str:
        return next(text[i] for i in range(n - 1, -1, -1) if text[i].startswith("#"))

    lines = feature("Level 1: Rage") | feature("Level 3: Primal Knowledge")
    rows()  # every quoted line is checked against the source first
    typed = {
        s["line"]
        for f in CANDIDATE["facts"]
        for s in [f["source"], *f.get("more_sources", [])]
    }
    left = {n for g in CANDIDATE["left_prose_bound"] for n in g["lines"]}
    outside = {
        n
        for g in CANDIDATE["not_in_this_candidate"]
        if g.get("file") == "classes.md"
        for n in g["lines"]
    }
    clauses = {g["lines"][0] for g in CANDIDATE["left_prose_bound"] if "clause" in g}
    rage_word = {
        n
        for n, line in enumerate(text, start=1)
        if re.search(r"\byour Rage\b|\bthe Rage\b", line)
    }
    return {
        "feature_lines": len(lines),
        "every_feature_line_is_typed_left_prose_or_already_typed": lines
        == typed | left | (outside & lines)
        and not outside & (typed | left),
        "partially_typed_lines_name_their_prose_clause": typed & left == clauses,
        "lines_naming_your_rage_or_the_rage": sorted(rage_word),
        "every_other_line_naming_rage_is_listed_outside": rage_word - lines
        == outside - lines,
        "other_lines_naming_rage_by_feature": {
            str(n): heading(n) for n in sorted(rage_word - lines)
        },
    }


def assert_swept(swept: dict[str, Any]) -> None:
    assert all(v is True for v in swept.values() if isinstance(v, bool)), swept
    assert swept["feature_lines"] == 16, swept["feature_lines"]
    # Frenzy is the one Barbarian 3 feature among them (Berserker).
    assert (
        "#### Level 3: Frenzy" in swept["other_lines_naming_rage_by_feature"].values()
    )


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
        # One rule per (component, family, spans): Strength Advantage's two
        # facts share theirs.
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
    }
    components = []
    for comp in rep.components:
        key = (comp.record_key, comp.semantic_key)
        if key in added:
            have = {type(x) for x in comp.all_facts()}
            assert not have & {type(x) for x in added[key]}, key
            was, now = moves.get(key, (comp.handling, comp.handling))
            assert comp.handling is was and now is ComponentHandling.MIXED, key
            # Only a component with no typed fact moves, and exactly as stated.
            assert (key in moves) == (not comp.all_facts()), key
            comp = dataclasses.replace(
                comp, facts=(*comp.facts, *added[key]), handling=now
            )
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
            "accepted_proposal_legal_under_schema_29": not schema_binding_violations(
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
    base: AcceptedInputs, accepted: dict[str, MechanicalProposal], facts: list[Any]
) -> dict[str, tuple[MechanicalProposal, MechanicalProposal, dict[str, Any]]]:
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
    29 and otherwise unchanged, chained the same way, must give back recorded
    C16 lifted to schema 29."""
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
        "c16_lifted_oracle_identity": oracle_identity(lifted.oracle),
        "oracle_identity_equals_c16_lifted": oracle_identity(replayed.oracle)
        == oracle_identity(lifted.oracle),
        "everything_outside_acceptance_equals_c16_lifted": _outside_acceptance(
            serialize_accepted_inputs(replayed)
        )
        == _outside_acceptance(serialize_accepted_inputs(lifted)),
        "representation_equals_recorded_c16": all(
            set(getattr(replayed.oracle.representation, f))
            == set(getattr(base.oracle.representation, f))
            for f in COLLECTIONS
        ),
        "lifts": [lf.lift_id for lf in replayed.lifts][-2:],
    }


def assert_control(con: dict[str, Any]) -> None:
    assert con["oracle_identity_equals_c16_lifted"], con
    assert con["everything_outside_acceptance_equals_c16_lifted"]
    assert con["representation_equals_recorded_c16"]
    assert con["lifts"] == [PRIOR_LIFT_ID, LIFT_ID], con["lifts"]


def candidate_facts(rep: Any) -> list[tuple[tuple[str, str], Any]]:
    """The facts of the candidate's families on the four candidate components."""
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


def _differing(a: dict[str, Any], b: dict[str, Any]) -> list[str]:
    return sorted(k for k in a.keys() | b.keys() if a.get(k) != b.get(k))


def _canon(facts_: list[Any]) -> list[str]:
    # A component's facts are serialized in canonical, not insertion, order.
    return sorted(json.dumps(f, sort_keys=True) for f in facts_)


def preserved(
    base: AcceptedInputs, data: bytes, preview: AcceptedInputs, facts: list[Any]
) -> dict[str, Any]:
    """What moved between recorded C16 and the preview, first on the two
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
        "file.representation_schema_is_schema_29": P["representation_schema"]
        == {"version": SCHEMA[0], "hash": SCHEMA[1]}
        and G["representation_schema"]
        == {"version": BASE_SCHEMA[0], "hash": BASE_SCHEMA[1]},
        "file.lifts_are_c16s_plus_exactly_28_to_29": P["acceptance"]["lifts"][:-1]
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
    out["acceptance.schema_anchors.order_is_c16s_with_the_touched_moved_last"] = [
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
    out["file.components.a_dropped_fact_is_detected"] = _canon(
        [x for x in pc[STRENGTH_ADV]["facts"] if x["roll"]["context"] != "saving_throw"]
    ) != _canon([*gc[STRENGTH_ADV]["facts"], *want[STRENGTH_ADV]])
    # Named: the rest of Rage is unchanged and still prose.
    out["named.untouched_rage_components_identical_and_prose_bound"] = all(
        gc[(RAGE_REC, k)] == pc[(RAGE_REC, k)]
        and pc[(RAGE_REC, k)]["handling"] == "prose_bound"
        and not pc[(RAGE_REC, k)]["facts"]
        for k in UNTOUCHED_RAGE
    )
    out["named.primal_knowledge_skill_choice_kept"] = [
        f for f in pc[PRIMAL]["facts"] if f["family"] == "skill_proficiency_choice"
    ] == [f for f in gc[PRIMAL]["facts"] if f["family"] == "skill_proficiency_choice"]

    def by_family(X: dict[str, Any], family: str) -> list[str]:
        return sorted(
            json.dumps([x["record_key"], x["semantic_key"], f], sort_keys=True)
            for x in X["representation"]["components"]
            for f in [*x["facts"], *(g for o in x["options"] for g in o["facts"])]
            if f["family"] == family
        )

    added_by_family = collections.Counter(r["payload"]["family"] for r in facts)
    out["named.family_counts_before_after"] = {
        fam: [len(by_family(G, fam)), len(by_family(P, fam))]
        for fam in UNMOVED_FAMILIES
    }
    # Every accepted fact of these families is kept; only the candidate's are
    # added (one action_economy, two advantage).
    out["named.accepted_families_only_gain_the_candidates"] = all(
        set(by_family(G, fam)) <= set(by_family(P, fam))
        and len(by_family(P, fam)) == len(by_family(G, fam)) + added_by_family[fam]
        for fam in UNMOVED_FAMILIES
    )
    gp = [json.dumps(x, sort_keys=True) for x in G["representation"]["provenance"]]
    pp = [json.dumps(x, sort_keys=True) for x in P["representation"]["provenance"]]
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
    out["file.obligations.each_gains_only_its_new_families"] = all(
        {**pob[k], "structured_fact_families": 0}
        == {**gob[k], "structured_fact_families": 0}
        and sorted(
            set(pob[k]["structured_fact_families"])
            - set(gob[k]["structured_fact_families"])
        )
        == sorted(
            {r["payload"]["family"] for r in facts if r["key"][0] == k}
            - set(gob[k]["structured_fact_families"])
        )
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
        (k, json.dumps(fact_payload(f), sort_keys=True)) for k, f in candidate_facts(pr)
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
    assert pres["file.components.handling_changes"] == sorted(
        ["/".join(k), "prose_bound", "mixed"] for k in (RAGE, STRENGTH_ADV, DURATION)
    )
    before, after = pres["file.components.facts_before_after"]
    assert after == before + FACTS
    before, after = pres["file.provenance.count_before_after"]
    assert after == before + CLAIMS and pres["file.provenance.removed"] == 0
    assert pres["file.provenance.added"] == CLAIMS
    assert pres["file.review_units.rules_added"] == RULES
    assert pres["file.obligations.changed_records"] == [PRIMAL_REC, RAGE_REC]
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
    """Read back from the preview: the entry cost, the uses and their rest
    recovery, the advantaged rolls, the duration, its early ends, extension
    and cap, and for every skill whether Primal Knowledge offers Strength."""
    on = collections.defaultdict(list)
    for k, f in candidate_facts(rep):
        on[(k, type(f))].append(f)
    (entry,) = on[(RAGE, ActionEconomyFact)]
    (uses,) = on[(RAGE, FeatureUsesFact)]
    (lasts,) = on[(DURATION, EffectLastsFact)]
    (ends,) = on[(DURATION, EffectEndsEarlyFact)]
    (ext,) = on[(DURATION, EffectExtensionFact)]
    (cap,) = on[(DURATION, EffectMaximumDurationFact)]
    (option,) = on[(PRIMAL, CheckAbilityOptionFact)]
    advantage = on[(STRENGTH_ADV, AdvantageFact)]
    pool = uses.count_from
    (column,) = [
        x
        for x in rep.components
        if (x.record_key, x.semantic_key) == (pool.record_key, pool.component_key)
    ]
    per_level = {
        f.level: f.quantity
        for f in column.all_facts()
        if type(f) is ProgressionEntryFact and f.entitlement_key == uses.entitlement_key
    }
    offered = {s.value: s in option.skills for s in Skill}
    return {
        "entry_cost": entry.cost.value,
        "uses_count_from": [pool.record_key, pool.component_key, uses.entitlement_key],
        "uses_by_barbarian_level": {str(k): per_level[k] for k in sorted(per_level)},
        "uses_expended_per_entry": uses.expended_per_use,
        "uses_regained": {
            r.on.value: "all" if r.all_uses else r.uses for r in uses.regain
        },
        "ends_early_when_any_of": [
            (
                ["dons_armor", e.dons_armor.value]
                if e.dons_armor
                else ["has_condition", e.has_condition.value]
            )  # type: ignore[union-attr]
            for e in ends.when
        ],
        "extension": {
            "while_active_on": [ext.on_turn.value, ext.turn_of.value],
            "by_one_of": [m.value for m in ext.by_one_of],
            "then_lasts": {
                "until": ext.lasts.until.value,
                "turn": ext.lasts.turn.value,
                "turn_of": ext.lasts.turn_of.value,
            },
        },
        "an_extension_renews_the_typed_duration": ext.lasts == lasts.duration,
        "maintained_at_most": [cap.span.amount, cap.span.unit.value],
        "strength_advantage_rolls": sorted(
            [
                f.roll.actor.value,
                f.roll.context.value,
                f.roll.ability.value,
                f.state.value,
            ]
            for f in advantage
        ),
        "duration": {
            "until": lasts.duration.until.value,
            "turn": lasts.duration.turn.value,
            "turn_of": lasts.duration.turn_of.value,
        },
        "option_waits_on": [
            option.while_active.record_key,
            option.while_active.component_key,
        ],
        "option_waits_on_the_typed_entry": (
            option.while_active.record_key,
            option.while_active.component_key,
        )
        == RAGE,
        "strength_offered_by_skill": offered,
        "strength_offered_for_exactly_the_five": sorted(
            k for k, v in offered.items() if v
        )
        == list(FIVE),
        "athletics_already_strength_and_not_offered": SKILL_ABILITY[Skill.ATHLETICS]
        is AbilityScore.STRENGTH
        and not offered["athletics"],
        "the_five_normally_use": {s: SKILL_ABILITY[Skill(s)].value for s in FIVE},
        "a_primal_strength_check_is_a_strength_check_with_advantage": option.ability
        is AbilityScore.STRENGTH
        and any(
            f.roll.context is RollContext.ABILITY_CHECK
            and f.roll.ability is option.ability
            and f.state is AdvantageState.ADVANTAGE
            for f in advantage
        ),
    }


def assert_cases(found: dict[str, Any]) -> None:
    assert all(v is True for v in found.values() if isinstance(v, bool)), found
    assert found["entry_cost"] == "bonus_action"
    assert found["uses_count_from"] == list(COLUMN)
    # The Rages column as printed: 2, 3, 4, 5, 6 uses at 1, 3, 6, 12, 17.
    by_level = found["uses_by_barbarian_level"]
    assert sorted(map(int, by_level)) == list(range(1, 21)), by_level
    assert [by_level[str(n)] for n in (1, 2, 3, 6, 12, 17, 20)] == [2, 2, 3, 4, 5, 6, 6]
    assert found["uses_expended_per_entry"] == 1
    assert found["uses_regained"] == {"short_rest": 1, "long_rest": "all"}
    assert found["ends_early_when_any_of"] == [
        ["dons_armor", "heavy"],
        ["has_condition", "incapacitated"],
    ]
    assert found["extension"] == {
        "while_active_on": ["next", "subject"],
        "by_one_of": [
            "attack_roll_against_enemy",
            "force_enemy_saving_throw",
            "bonus_action",
        ],
        "then_lasts": {"until": "end_of_turn", "turn": "next", "turn_of": "subject"},
    }
    assert found["maintained_at_most"] == [10, "minute"]
    assert found["strength_advantage_rolls"] == [
        ["subject", "ability_check", "strength", "advantage"],
        ["subject", "saving_throw", "strength", "advantage"],
    ]
    assert found["duration"] == {
        "until": "end_of_turn",
        "turn": "next",
        "turn_of": "subject",
    }
    assert found["the_five_normally_use"] == {
        "acrobatics": "dexterity",
        "intimidation": "charisma",
        "perception": "wisdom",
        "stealth": "dexterity",
        "survival": "wisdom",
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


def _add(key: tuple[str, str], fact: Any) -> Any:
    return lambda rep: _edit(
        rep,
        key,
        lambda x: dataclasses.replace(
            x, facts=(*x.facts, fact), handling=ComponentHandling.MIXED
        ),
    )


def _without_claim(key: tuple[str, str], match: Any, span: str | None = None) -> Any:
    """Drop the fact's one claim, or its claim on ``span``."""

    def edit(rep: Any) -> Any:
        (fact,) = [f for k, f in candidate_facts(rep) if k == key and match(f)]
        target = tuple(fact_target_key(*key, fact))
        kept = tuple(
            x
            for x in rep.provenance
            if tuple(x.target_key) != target or span not in (None, x.span_id)
        )
        assert len(kept) == len(rep.provenance) - 1
        return dataclasses.replace(rep, provenance=kept)

    return edit


def _is(cls: type) -> Any:
    return lambda f: type(f) is cls


def _saves(f: Any) -> bool:
    return type(f) is AdvantageFact and f.roll.context is RollContext.SAVING_THROW


SK = Skill
NEXT_END = TurnBoundary(
    until=RecurrenceBoundary.END_OF_TURN, turn=TurnWhich.NEXT, turn_of=TurnOwner.SUBJECT
)
OPTION = CheckAbilityOptionFact(
    ability=AbilityScore.STRENGTH,
    skills=tuple(Skill(s) for s in FIVE),
    while_active=ComponentReference(record_key=RAGE[0], component_key=RAGE[1]),
)
#: The other four facts, transcribed here by hand from classes.md:238-256 (an
#: independent copy: the candidate parses the source, this does not).
SHORT_ONE = UseRegain(on=RestKind.SHORT_REST, uses=1, all_uses=False)
LONG_ALL = UseRegain(on=RestKind.LONG_REST, uses=None, all_uses=True)
USES = FeatureUsesFact(
    count_from=ComponentReference(record_key=COLUMN[0], component_key=COLUMN[1]),
    entitlement_key=COLUMN[2],
    expended_per_use=1,
    regain=(SHORT_ONE, LONG_ALL),
)
HEAVY = EarlyEnd(dons_armor=ArmorCategory.HEAVY, has_condition=None)
INCAPACITATED = EarlyEnd(dons_armor=None, has_condition=ConditionKind.INCAPACITATED)
ENDS = EffectEndsEarlyFact(when=(HEAVY, INCAPACITATED))
EXTENSION = EffectExtensionFact(
    on_turn=TurnWhich.NEXT,
    turn_of=TurnOwner.SUBJECT,
    by_one_of=tuple(EffectExtensionMeans),
    lasts=NEXT_END,
)
CAP = EffectMaximumDurationFact(
    span=ElapsedSpan(amount=10, unit=TimeUnit.MINUTE, or_until=None)
)
DASH = ("glossary.dash", "extra_movement")

#: Malformed variants, each of which native validation must refuse with a
#: finding holding the needle ("" is any finding). The refusing findings are
#: written to the report, which is write-once.
MALFORMED: dict[str, tuple[Any, str]] = {
    "entry_made_an_action": (
        _swap(RAGE, _is(ActionEconomyFact), cost=ActionCost.ACTION),
        "",
    ),
    "strength_saves_made_disadvantage": (
        _swap(STRENGTH_ADV, _saves, state=AdvantageState.DISADVANTAGE),
        "",
    ),
    "duration_made_this_turn": (
        _swap(
            DURATION,
            _is(EffectLastsFact),
            duration=dataclasses.replace(NEXT_END, turn=TurnWhich.THIS),
        ),
        "",
    ),
    "duration_made_the_start_of_next_turn": (
        _swap(
            DURATION,
            _is(EffectLastsFact),
            duration=dataclasses.replace(
                NEXT_END, until=RecurrenceBoundary.START_OF_TURN
            ),
        ),
        "",
    ),
    "duration_to_the_end_of_a_day": (
        _swap(
            DURATION,
            _is(EffectLastsFact),
            duration=dataclasses.replace(NEXT_END, until=RecurrenceBoundary.END_OF_DAY),
        ),
        "not of a day",
    ),
    "a_second_duration": (
        _add(
            DURATION,
            EffectLastsFact(
                duration=dataclasses.replace(NEXT_END, turn=TurnWhich.THIS)
            ),
        ),
        "a component has at most one",
    ),
    "duration_on_a_glossary_rule": (
        _add(DASH, EffectLastsFact(duration=NEXT_END)),
        "sits only on a class feature",
    ),
    "stealth_dropped": (
        _swap(
            PRIMAL,
            _is(CheckAbilityOptionFact),
            skills=tuple(Skill(s) for s in FIVE if s != "stealth"),
        ),
        "",
    ),
    "athletics_added": (
        _swap(
            PRIMAL,
            _is(CheckAbilityOptionFact),
            skills=(SK.ACROBATICS, SK.ATHLETICS, *OPTION.skills[1:]),
        ),
        "names no skill its ability already governs",
    ),
    "skills_out_of_order": (
        _swap(
            PRIMAL,
            _is(CheckAbilityOptionFact),
            skills=(SK.SURVIVAL, *OPTION.skills[:-1]),
        ),
        "in alphabetical order",
    ),
    "no_skills": (
        _swap(PRIMAL, _is(CheckAbilityOptionFact), skills=()),
        "at least one skill",
    ),
    "dexterity_option_names_acrobatics": (
        _swap(PRIMAL, _is(CheckAbilityOptionFact), ability=AbilityScore.DEXTERITY),
        "names no skill its ability already governs",
    ),
    "option_waits_on_a_missing_component": (
        _swap(
            PRIMAL,
            _is(CheckAbilityOptionFact),
            while_active=ComponentReference(
                record_key=RAGE_REC, component_key="frenzy"
            ),
        ),
        "no class feature component of this release",
    ),
    "option_waits_on_a_glossary_rule": (
        _swap(
            PRIMAL,
            _is(CheckAbilityOptionFact),
            while_active=ComponentReference(record_key=DASH[0], component_key=DASH[1]),
        ),
        "no class feature component of this release",
    ),
    "a_second_option": (
        _add(
            PRIMAL,
            dataclasses.replace(OPTION, skills=(SK.PERCEPTION,)),
        ),
        "a component has at most one",
    ),
    "option_on_a_glossary_rule": (
        _add(DASH, OPTION),
        "sits only on a class feature",
    ),
    "duration_left_prose_bound_while_holding_its_fact": (
        lambda rep: _edit(
            rep,
            DURATION,
            lambda x: dataclasses.replace(x, handling=ComponentHandling.PROSE_BOUND),
        ),
        "prose_bound",
    ),
    "option_without_its_claim": (
        _without_claim(PRIMAL, _is(CheckAbilityOptionFact)),
        "",
    ),
    "strength_saves_without_their_claim": (_without_claim(STRENGTH_ADV, _saves), ""),
    # Uses and their rest recovery (classes.md:238).
    "entry_spends_two_uses": (
        _swap(RAGE, _is(FeatureUsesFact), expended_per_use=2),
        "",
    ),
    "short_rest_regains_all": (
        _swap(
            RAGE,
            _is(FeatureUsesFact),
            regain=(dataclasses.replace(SHORT_ONE, uses=None, all_uses=True), LONG_ALL),
        ),
        "",
    ),
    "long_rest_regains_only_one": (
        _swap(
            RAGE,
            _is(FeatureUsesFact),
            regain=(SHORT_ONE, dataclasses.replace(LONG_ALL, uses=1, all_uses=False)),
        ),
        "",
    ),
    "long_rest_recovery_dropped": (
        _swap(RAGE, _is(FeatureUsesFact), regain=(SHORT_ONE,)),
        "",
    ),
    "a_regain_of_one_and_all": (
        _swap(
            RAGE,
            _is(FeatureUsesFact),
            regain=(dataclasses.replace(SHORT_ONE, all_uses=True), LONG_ALL),
        ),
        "exactly one of",
    ),
    "long_rest_before_short_rest": (
        _swap(RAGE, _is(FeatureUsesFact), regain=(LONG_ALL, SHORT_ONE)),
        "once per rest, in rest order",
    ),
    "uses_counted_from_a_missing_column": (
        _swap(RAGE, _is(FeatureUsesFact), entitlement_key="ki_points"),
        "holds no progression_entry of that key",
    ),
    "uses_counted_from_the_rage_component": (
        _swap(
            RAGE,
            _is(FeatureUsesFact),
            count_from=ComponentReference(record_key=RAGE_REC, component_key="rage"),
        ),
        "holds no progression_entry of that key",
    ),
    "uses_on_a_glossary_rule": (
        _add(DASH, USES),
        "sits only on a class feature",
    ),
    "uses_without_its_claim": (
        _without_claim(RAGE, _is(FeatureUsesFact)),
        "",
    ),
    # Early end (classes.md:250).
    "incapacitated_end_dropped": (
        _swap(DURATION, _is(EffectEndsEarlyFact), when=(HEAVY,)),
        "",
    ),
    "heavy_armor_end_dropped": (
        _swap(DURATION, _is(EffectEndsEarlyFact), when=(INCAPACITATED,)),
        "",
    ),
    "early_end_on_medium_armor": (
        _swap(
            DURATION,
            _is(EffectEndsEarlyFact),
            when=(
                dataclasses.replace(HEAVY, dons_armor=ArmorCategory.MEDIUM),
                INCAPACITATED,
            ),
        ),
        "",
    ),
    "early_end_naming_armor_and_condition_at_once": (
        _swap(
            DURATION,
            _is(EffectEndsEarlyFact),
            when=(
                dataclasses.replace(HEAVY, has_condition=ConditionKind.INCAPACITATED),
            ),
        ),
        "exactly one of",
    ),
    "early_end_without_its_duration": (
        _add(RAGE, ENDS),
        "sits beside the effect_lasts it qualifies",
    ),
    # Extension (classes.md:250-256).
    "bonus_action_means_dropped": (
        _swap(DURATION, _is(EffectExtensionFact), by_one_of=EXTENSION.by_one_of[:2]),
        "",
    ),
    "means_out_of_printed_order": (
        _swap(
            DURATION,
            _is(EffectExtensionFact),
            by_one_of=tuple(reversed(EXTENSION.by_one_of)),
        ),
        "printed order",
    ),
    "extension_renews_only_to_this_turn": (
        _swap(
            DURATION,
            _is(EffectExtensionFact),
            lasts=dataclasses.replace(NEXT_END, turn=TurnWhich.THIS),
        ),
        "",
    ),
    "extension_window_on_this_turn": (
        _swap(DURATION, _is(EffectExtensionFact), on_turn=TurnWhich.THIS),
        "",
    ),
    "extension_without_its_duration": (
        _add(RAGE, EXTENSION),
        "sits beside the effect_lasts it qualifies",
    ),
    "extension_without_its_means_claim": (
        _without_claim(DURATION, _is(EffectExtensionFact), _MEANS),
        "carries no fact of that family read from there",
    ),
    "extension_without_its_renewal_claim": (
        _without_claim(DURATION, _is(EffectExtensionFact), _CAP),
        "carries no fact of that family read from there",
    ),
    # The cap (classes.md:256).
    "cap_made_ten_rounds": (
        _swap(
            DURATION,
            _is(EffectMaximumDurationFact),
            span=dataclasses.replace(CAP.span, unit=TimeUnit.ROUND),
        ),
        "",
    ),
    "cap_with_an_alternative_end": (
        _swap(
            DURATION,
            _is(EffectMaximumDurationFact),
            span=dataclasses.replace(CAP.span, or_until=SpanEnd.SOURCE_DIES),
        ),
        "no alternative end",
    ),
    "a_second_cap": (
        _add(
            DURATION,
            EffectMaximumDurationFact(span=dataclasses.replace(CAP.span, amount=1)),
        ),
        "a component has at most one",
    ),
}


def schema_28_refusals(rep: Any) -> dict[str, Any]:
    new = [f for _, f in new_family_facts(rep)]
    reused = [f for _, f in candidate_facts(rep) if type(f) not in NEW_TYPES]
    whole = schema_binding_violations(rep, BASE_SCHEMA)
    return {
        "schema_29_family_facts": len(new),
        "every_new_family_fact_refused_under_28": all(
            post_schema_3_violations(f, BASE_SCHEMA[0]) for f in new
        ),
        "every_new_family_fact_admitted_under_29": not any(
            post_schema_3_violations(f, SCHEMA[0]) for f in new
        ),
        "reused_family_facts": len(reused),
        "every_reused_family_fact_admitted_under_28_and_29": not any(
            post_schema_3_violations(f, v)
            for f in reused
            for v in (BASE_SCHEMA[0], SCHEMA[0])
        ),
        "preview_declared_at_28_violations": len(whole),
        "preview_declared_at_28_first": whole[:2],
        "preview_declared_at_29_violations": len(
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
                out["schema_28_declaration"] = schema_28_refusals(
                    candidate.representation
                )
                out["feature_cases"] = feature_cases(candidate.representation)
                ids = {}
                for tag, x in (("preview", preview), ("c16_lifted", lifted)):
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
                    s, ids["c16_lifted"].projection_uuid, preview.oracle
                )
                back = run_publication_gate(
                    s, ids["preview"].projection_uuid, lifted.oracle
                )
                still = run_publication_gate(
                    s, ids["c16_lifted"].projection_uuid, lifted.oracle
                )
                out.update(
                    projection=str(ids["preview"].projection_uuid),
                    payload_hash=ids["preview"].payload_hash,
                    c16_lifted_projection=str(ids["c16_lifted"].projection_uuid),
                    c16_lifted_payload_hash=ids["c16_lifted"].payload_hash,
                    own_gate_passed=own.passed and not own.failures,
                    own_gate_failures=[f.detail for f in own.failures][:5],
                    c16_lifted_refused_against_preview=not cross.passed,
                    preview_refused_against_c16_lifted=not back.passed,
                    c16_lifted_own_gate_passes=still.passed and not still.failures,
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
    s28 = nat["schema_28_declaration"]
    assert s28["schema_29_family_facts"] == sum(NEW_TYPES.values())
    assert s28["reused_family_facts"] == FACTS - sum(NEW_TYPES.values())
    assert s28["every_new_family_fact_refused_under_28"]
    assert s28["every_new_family_fact_admitted_under_29"]
    assert s28["every_reused_family_fact_admitted_under_28_and_29"]
    assert s28["preview_declared_at_28_violations"] > 0
    assert s28["preview_declared_at_29_violations"] == 0
    assert_cases(nat["feature_cases"])
    assert (
        nat["preview_reconstruction_clean"] and nat["c16_lifted_reconstruction_clean"]
    )
    assert nat["own_gate_passed"] and nat["c16_lifted_own_gate_passes"]
    assert nat["c16_lifted_refused_against_preview"]
    assert nat["preview_refused_against_c16_lifted"]
    assert len({nat["projection"], nat["c16_lifted_projection"], BASE_PROJECTION}) == 3


def older_schemas(
    base: AcceptedInputs, accepted: dict[str, MechanicalProposal]
) -> tuple[AcceptedInputs, dict[str, Any]]:
    """Everything accepted under an earlier schema reads unchanged under 29."""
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
        "c16_lift_ids": [r.lift_id for r in records],
        "c16_lifted_representation_unchanged": all(
            getattr(lifted.oracle.representation, f)
            == getattr(base.oracle.representation, f)
            for f in COLLECTIONS
        ),
        "c16_as_committed_is_legal_under_28_and_under_29": not (
            schema_binding_violations(base.oracle.representation, BASE_SCHEMA)
            or schema_binding_violations(base.oracle.representation, SCHEMA)
        ),
        "anchored_schemas_and_their_lift_paths_to_29": {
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
    assert older["c16_lift_ids"] == [LIFT_ID]
    assert older["c16_lifted_representation_unchanged"]
    assert older["c16_as_committed_is_legal_under_28_and_under_29"]
    paths = older["anchored_schemas_and_their_lift_paths_to_29"]
    assert all(p and p[-1] == LIFT_ID for p in paths.values()), paths
    assert older["accepted_proposals_declared_schema"] == {
        b: v[2] for b, v in ACCEPTED.items()
    }


def oracle_files() -> dict[str, str]:
    return {
        p.name: sha(p.read_bytes()) for p in sorted(COMMITTED_ORACLE_DIR.glob("*.json"))
    }


def readers(old: Any, new: Any, facts: list[Any]) -> dict[str, Any]:
    """The delivered readers of the two touched records pick facts by type, so
    the inputs they can see are compared directly: every fact on every
    component of both records, the candidate's own removed from the preview."""
    added = collections.Counter(
        (f"{r['key'][0]}/{r['key'][1]}", json.dumps(r["payload"], sort_keys=True))
        for r in facts
    )

    def visible(index: Any) -> collections.Counter[tuple[str, str]]:
        seen: collections.Counter[tuple[str, str]] = collections.Counter()
        for key in (RAGE_REC, PRIMAL_REC):
            record = index.records.get(key)
            assert record is not None, key
            for comp in record.components:
                for f in comp.facts:
                    seen[
                        (
                            f"{key}/{comp.semantic_key}",
                            json.dumps(fact_payload(f.fact), sort_keys=True),
                        )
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
    """Recorded C16 is still the selected, certified successor under the
    schema-29 build, what the delivered readers see, and what a recording of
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
    c16 = sha(SUCCESSOR.read_bytes())
    out: dict[str, Any] = {
        "selected_is_recorded_c16_byte_for_byte": serialize_accepted_inputs(selected)
        == SUCCESSOR.read_bytes(),
        "selected_declares_schema_28_under_the_schema_29_build": (
            selected.oracle.schema_version,
            selected.oracle.schema_hash,
        )
        == BASE_SCHEMA,
        "selected_oracle_identity": oracle_identity(selected.oracle),
        "c16_not_superseded": c16 not in SUPERSEDED_ORACLE_SHA256,
        "c16_is_the_only_unsuperseded_claimant": [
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
        and not any("c17" in n.lower() for n in oracle_files()),
        "certified_release": [str(x) for x in CERTIFIED_RELEASE],
        "selector_files_sha256": {
            f: sha((REPO / f).read_bytes()) for f in SELECTOR_FILES
        },
    }
    for tag, inputs in (("c16", selected), ("preview", preview)):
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
    assert sel["selected_is_recorded_c16_byte_for_byte"] and sel["c16_not_superseded"]
    assert sel["selected_declares_schema_28_under_the_schema_29_build"]
    assert sel["selected_oracle_identity"] == BASE_ORACLE_IDENTITY
    assert sel["c16_is_the_only_unsuperseded_claimant"]
    assert sel["preview_not_in_committed_oracles"]
    assert sel["certified_release"][2] == BASE_PROJECTION
    assert sel["c16"]["equals_certified_release"]
    assert "incompatible_certification" not in sel["c16"]["certify"].values()
    assert not sel["preview"]["equals_certified_release"]
    assert set(sel["preview"]["certify"].values()) == {"incompatible_certification"}
    r = sel["readers"]
    assert r["every_other_fact_on_the_touched_records_identical"], r
    assert sel["records_with_changed_components"] == [PRIMAL_REC, RAGE_REC]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--classes", type=Path, required=True)
    parser.add_argument("--dry", action="store_true")
    args = parser.parse_args()
    t0 = time.monotonic()
    for path, digest in PINS.items():
        assert sha(path.read_bytes()) == digest, path
    oracles_before = oracle_files()
    selectors_before = {f: sha((REPO / f).read_bytes()) for f in SELECTOR_FILES}
    accepted = private_inputs(args.inputs, args.classes)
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
        path = HERE / f"preview/{b}-C17-PROPOSAL.json"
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
        "base_code_revision": CANDIDATE["baseline"]["code_revision"],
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
    (PREVIEW.parent / "c17-preview.unasserted.json").write_text(text, "utf-8")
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
