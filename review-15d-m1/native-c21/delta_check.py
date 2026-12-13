"""CRD Issue 15d -- independent delta check of the native C21 preview.

REVIEW MATERIAL ONLY. Standard library only: it imports no project code and
nothing from ``build_c21_preview.py`` or the candidates. It reads:

* the recorded C20 successor (committed);
* the preview oracle (git-ignored ``preview/``);
* classes.md and monsters-A-Z.md, whose Danger Sense sentence and four
  Regeneration traits it parses again for itself.

    python review-15d-m1/native-c21/delta_check.py

It asserts that the preview is recorded C20 plus exactly C21's five printed
facts (four ``creature_regeneration``, Danger Sense's of the accepted
``advantage``) and Danger Sense's ``applies_when``, and what necessarily moves
with them, with every other fact untouched. It writes ``reports/c21-delta.json``
(write-once: an existing report must be reproduced byte for byte).
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
C20 = (
    REPO
    / "src/afterworlds/ingestion/mechanical/oracles"
    / "srd-5-2-1-corpus-8781d4e0-a3b-c20.json"
)
PREVIEW = HERE / "preview/srd-5-2-1-corpus-8781d4e0-a3b-c21-PREVIEW.json"
SRC = REPO / "docs/sources/community/dnd-5e-srd-markdown"
REPORT = HERE / "reports/c21-delta.json"
BATCHES = {"monsters", "classes"}
DANGER = ("classes.barbarian.danger_sense", "danger_sense")
#: The stat block each Regeneration line prints under (a hand copy).
CREATURES = {
    "### Troll": ("monsters.troll.troll", "traits"),
    "### Troll Limb": ("monsters.troll.troll_limb", "traits"),
    "### Oni": ("monsters.oni.oni", "traits"),
    "### Shield Guardian": ("monsters.shield_guardian.shield_guardian", "traits"),
}
#: Already mixed in C20, holding these families; it gains its fact beside them.
ALREADY_MIXED = {
    ("monsters.troll.troll", "traits"): [
        "created_creature_turn",
        "creature_entry_usage",
    ]
}
SOURCES = ("classes.md", "monsters-A-Z.md")
OLD = {
    "version": "5d-representation-schema-32",
    "hash": "0019fd65c81f33b98a9519113907d3b7cf6b5175b4d88e8750229101db40ec25",  # pragma: allowlist secret  # noqa: E501
}
NEW = {
    "version": "5d-representation-schema-33",
    "hash": "e0e41bb70441bcadbe8b634918638bff563a1623809997cd1a81f734bf8a8024",  # pragma: allowlist secret  # noqa: E501
}
NEW_FAMILIES = {"creature_regeneration"}
#: Fields a re-issued acceptance row of a touched batch may differ in.
EVIDENCE = {
    "batches": {"rule", "proposal_identity"},
    "records": {"reviewer", "accepted_at"},
    "review_unit_records": {"reviewer", "accepted_at"},
    "schema_anchors": {"proposal_identity", "schema_version", "schema_hash"},
}


def canon(x: Any) -> str:
    return json.dumps(x, sort_keys=True)


def one(pattern: str, text: str) -> tuple[str, ...]:
    (m,) = re.findall(pattern, text)
    return m if isinstance(m, tuple) else (m,)


def section(text: str, heading: str) -> str:
    start = text.index(heading + "\n")
    end = text.find("\n#", start + len(heading))
    return text[start : end if end > 0 else len(text)]


def regeneration(line: str) -> dict[str, Any]:
    who, hp, gate, rest = one(
        r"^\*\*_Regeneration\._\*\* The (\w+) regains (\d+) Hit Points at the start "
        r"of each of its turns(?: if it has at least (\d+) Hit Points?)?\.(.*)$",
        line,
    )
    suppressed: list[str] = []
    turn = None
    dies_only = False
    if rest.strip():
        a, b, turn = one(
            rf"^ If the {who} takes (\w+) or (\w+) damage, this trait doesn't function "
            rf"on the {who}'s (\w+) turn\. The {who} dies only if it starts its turn "
            r"with 0 Hit Points and doesn't regenerate\.$",
            rest,
        )
        suppressed = sorted([a.lower(), b.lower()])
        dies_only = True
    return {
        "family": "creature_regeneration",
        "entry": "Regeneration",
        "section": "trait",
        "subject": "self",
        "hit_points": int(hp),
        "at": "start_of_turn",
        "turn_of": "source",
        "minimum_hit_points": int(gate) if gate else None,
        "suppressed_by": suppressed,
        "suppressed_turn": turn,
        "death_only_if_starts_turn_at_zero_without_regenerating": dies_only,
    }


def printed() -> tuple[dict[tuple[str, str], list[dict[str, Any]]], dict[str, int]]:
    """(record, component) -> the facts the SRD prints for C21, and the line
    number of each Regeneration trait."""
    cl = (SRC / "classes.md").read_text(encoding="utf-8")
    state, ability, roll, condition = one(
        r"You have (\w+) on (\w+) (saving throw)s unless you have the (\w+) "
        r"condition\.",
        section(cl, "#### Level 2: Danger Sense"),
    )
    assert condition == "Incapacitated"
    out: dict[tuple[str, str], list[dict[str, Any]]] = {
        DANGER: [
            {
                "family": "advantage",
                "roll": {
                    "ability": ability.lower(),
                    "actor": "subject",
                    "context": roll.replace(" ", "_"),
                },
                "state": state.lower(),
            }
        ]
    }
    lines: dict[str, int] = {}
    heading = None
    ml = (SRC / "monsters-A-Z.md").read_text(encoding="utf-8").splitlines()
    for n, line in enumerate(ml, 1):
        if line.startswith("### "):
            heading = line
        if line.startswith("**_Regeneration"):
            assert heading in CREATURES, (n, heading)
            key = CREATURES[heading]
            assert key not in out, key
            out[key] = [regeneration(line)]
            lines[heading[4:]] = n
    assert len(out) == 5, sorted(out)
    animals = (SRC / "animals.md").read_text(encoding="utf-8")
    assert "**_Regeneration" not in animals
    return out, lines


def fact_key(payload: dict[str, Any]) -> str:
    text = json.dumps(
        payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    )
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def every_fact(comp: dict[str, Any]) -> list[dict[str, Any]]:
    return [*comp["facts"], *(f for o in comp["options"] for f in o["facts"])]


def main() -> None:
    for path in (C20, PREVIEW):
        if not path.exists():
            raise SystemExit(f"not found: {path.name} (preview built?)")
    old_bytes, new_bytes = C20.read_bytes(), PREVIEW.read_bytes()
    G, P = json.loads(old_bytes), json.loads(new_bytes)
    want, lines = printed()
    assert sum(map(len, want.values())) == 5
    assert lines == {
        "Oni": 12637,
        "Shield Guardian": 15131,
        "Troll": 17248,
        "Troll Limb": 17329,
    }

    differing = sorted(k for k in G.keys() | P.keys() if G.get(k) != P.get(k))
    assert differing == [
        "acceptance",
        "obligations",
        "representation",
        "representation_schema",
        "review_units",
    ], differing
    assert (G["representation_schema"], P["representation_schema"]) == (OLD, NEW)

    gr, pr = G["representation"], P["representation"]
    for name in ("records", "prose_bindings", "relationships", "references"):
        assert gr[name] == pr[name], name
    gc = {(x["record_key"], x["semantic_key"]): x for x in gr["components"]}
    pc = {(x["record_key"], x["semantic_key"]): x for x in pr["components"]}
    assert len(gc) == len(gr["components"]) == len(pr["components"]) == len(pc)
    assert gc.keys() == pc.keys()
    changed = {k for k in gc if gc[k] != pc[k]}
    assert changed == set(want), sorted(changed)

    # Danger Sense's "unless you have the Incapacitated condition": the recorded
    # condition_state Incapacitated term (a member of Dodge's benefits-lost
    # disjunction), negated, as the component's applicability.
    (term,) = [
        t
        for t in gc[("glossary.dodge", "benefits_lost")]["applies_when"]["any_of_terms"]
        if t["kind"] == "condition_state"
    ]
    assert term["condition"] == "incapacitated" and term["negated"] is False
    applies = {DANGER: {**term, "negated": True}}

    handling = {}
    for k in sorted(changed):
        before, after = gc[k], pc[k]
        assert sorted(map(canon, after["facts"])) == sorted(
            map(canon, [*before["facts"], *want[k]])
        ), k
        if k in ALREADY_MIXED:
            assert before["handling"] == after["handling"] == "mixed", k
            assert sorted(f["family"] for f in before["facts"]) == ALREADY_MIXED[k]
        else:
            assert (before["handling"], after["handling"]) == ("prose_bound", "mixed")
            assert not before["facts"] and not before["options"], k
            handling["/".join(k)] = ["prose_bound", "mixed"]
        assert before["applies_when"] is None, k
        assert after["applies_when"] == applies.get(k), (k, after["applies_when"])
        ignore = {"facts": 0, "handling": 0, "applies_when": 0}
        assert {**before, **ignore} == {**after, **ignore}, k
    # The general rules the Regeneration reading relies on, Dodge and the
    # creature usage rules stay byte-identical.
    heal = "play.damage_and_healing"
    kept = [
        (heal, "monster_death"),
        (heal, "falling_unconscious"),
        (heal, "death_saving_throws"),
        (heal, "damage_at_0_hit_points"),
        (heal, "receiving_healing"),
        ("glossary.dodge", "dodge_benefits"),
        ("glossary.dodge", "benefits_lost"),
        ("monsters.parts_of_a_stat_block", "limited_usage"),
    ]
    for k in kept:
        assert pc[k] == gc[k], k
    assert {
        "exception_scope": "individual_monster",
        "family": "zero_hit_point_outcome",
        "gamemaster_exception": "treat_as_character",
        "outcome": "dies",
        "subject": "monster",
        "trigger": None,
        "until": None,
    } in gc[(heal, "monster_death")]["facts"]
    assert {
        "condition": "unconscious",
        "effect": "applies",
        "family": "condition_effect",
    } in gc[(heal, "falling_unconscious")]["facts"]

    def family_count(X: dict[tuple[str, str], Any]) -> Counter[str]:
        return Counter(f["family"] for comp in X.values() for f in every_fact(comp))

    gf, pf = family_count(gc), family_count(pc)
    assert all(gf[f] == 0 for f in NEW_FAMILIES), {f: gf[f] for f in NEW_FAMILIES}
    # Danger Sense reuses an accepted family, already recorded for the same roll.
    (danger,) = want[DANGER]
    assert gf["advantage"] > 0
    dodge = gc[("glossary.dodge", "dodge_benefits")]
    assert danger in dodge["facts"]
    assert pf - gf == Counter(f["family"] for fs in want.values() for f in fs) and not (
        gf - pf
    )
    added_facts = Counter(canon([list(k), f]) for k, fs in want.items() for f in fs)
    facts = [
        Counter(canon([list(k), f]) for k, comp in X.items() for f in every_fact(comp))
        for X in (gc, pc)
    ]
    assert facts[1] - facts[0] == added_facts and not facts[0] - facts[1]

    # Provenance: nothing removed; each added claim is a contextual fact claim,
    # naming its fact by content (the first 16 hex digits of the SHA-256 of
    # the canonical payload), on a span bound to its own component. The
    # applicability takes no claim of its own.
    gp, pp = Counter(map(canon, gr["provenance"])), Counter(
        map(canon, pr["provenance"])
    )
    assert not gp - pp, "a recorded provenance claim was removed"
    added = [json.loads(x) for x in (pp - gp).elements()]
    bound: dict[tuple[str, str], set[str]] = {}
    for b in gr["prose_bindings"]:
        bound.setdefault((b["record_key"], b["component_key"]), set()).add(b["span_id"])
    targets = {(*k, fact_key(f)): (k, f) for k, fs in want.items() for f in fs}
    claimed: dict[tuple[str, ...], list[str]] = {t: [] for t in targets}
    for claim in added:
        assert (claim["target_kind"], claim["role"]) == ("fact", "contextual"), claim
        target = tuple(claim["target_key"])
        assert target in targets, claim
        key, _ = targets[target]
        assert claim["span_id"] in bound[key], claim
        claimed[target].append(claim["span_id"])
    assert all(len(s) == 1 for s in claimed.values()), claimed
    assert (
        len(pr["provenance"])
        == len(gr["provenance"]) + len(added)
        == len(gr["provenance"]) + len(targets)
    )

    gu = {u["unit_id"]: u for u in G["review_units"]}
    pu = {u["unit_id"]: u for u in P["review_units"]}
    assert gu.keys() == pu.keys() and len(gu) == len(G["review_units"])
    units = sorted(u for u in gu if gu[u] != pu[u])
    rules = []
    for u in units:
        assert {**gu[u], "expected_rules": 0} == {**pu[u], "expected_rules": 0}
        assert [r for r in pu[u]["expected_rules"] if r in gu[u]["expected_rules"]] == (
            gu[u]["expected_rules"]
        )
        rules += [
            r for r in pu[u]["expected_rules"] if r not in gu[u]["expected_rules"]
        ]
    # One expected rule per component and family, on exactly its claims' spans.
    expect: dict[tuple[str, str, str], set[str]] = {}
    for target, spans in claimed.items():
        key, fact = targets[target]
        expect.setdefault((*key, fact["family"]), set()).update(spans)
    assert sorted(
        (r["record_key"], r["component_key"], r["fact_family"], *r["source_span_ids"])
        for r in rules
    ) == sorted((*k, *sorted(v)) for k, v in expect.items()), rules

    gob = {o["record_key"]: o for o in G["obligations"]}
    pob = {o["record_key"]: o for o in P["obligations"]}
    assert gob.keys() == pob.keys() and len(gob) == len(G["obligations"])
    moved = sorted(k for k in gob if gob[k] != pob[k])
    assert moved == sorted({k[0] for k in want}), moved
    for r in moved:
        assert {**pob[r], "structured_fact_families": 0} == {
            **gob[r],
            "structured_fact_families": 0,
        }
        assert sorted(pob[r]["structured_fact_families"]) == sorted(
            {
                *gob[r]["structured_fact_families"],
                *(f["family"] for k, fs in want.items() if k[0] == r for f in fs),
            }
        ), r

    ga, pa = G["acceptance"], P["acceptance"]
    assert ga.keys() == pa.keys()
    assert pa["lifts"][:-1] == ga["lifts"]
    lift = pa["lifts"][-1]
    assert (lift["from_version"], lift["from_hash"]) == (OLD["version"], OLD["hash"])
    assert (lift["to_version"], lift["to_hash"]) == (NEW["version"], NEW["hash"])
    assert lift["lift_id"] == "5d-lift-schema-32-to-33"
    assert ga["lifts"][-1]["lift_id"] == "5d-lift-schema-31-to-32", ga["lifts"][-1]
    assert ga["reference_resolution_records"] == pa["reference_resolution_records"]
    touched: dict[str, Any] = {}
    for coll, allowed_fields in EVIDENCE.items():
        g = [r for r in ga[coll] if r["batch_id"] not in BATCHES]
        p = [r for r in pa[coll] if r["batch_id"] not in BATCHES]
        assert g == p, coll
        for batch in sorted(BATCHES):
            a = [r for r in ga[coll] if r["batch_id"] == batch]
            b = [r for r in pa[coll] if r["batch_id"] == batch]
            assert len(a) == len(b) > 0, (coll, batch)
            fields = {
                k
                for x, y in zip(a, b, strict=True)
                for k in x.keys() | y.keys()
                if x.get(k) != y.get(k)
            }
            assert fields <= allowed_fields, (coll, batch, sorted(fields))
            touched[f"{coll}.{batch}"] = {
                "rows": len(b),
                "fields_differing": sorted(fields),
            }
    assert len({r["batch_id"] for r in ga["batches"]}) == 24
    for anchor in pa["schema_anchors"]:
        if anchor["batch_id"] in BATCHES:
            assert (anchor["schema_version"], anchor["schema_hash"]) == (
                NEW["version"],
                NEW["hash"],
            ), anchor
    simulated = {
        r["batch_id"]
        for coll in ("records", "review_unit_records")
        for r in pa[coll]
        if "SIMULATION" in r["reviewer"]
    }
    # C20's own simulated rows were replaced by its recording; none remain.
    assert simulated == BATCHES, simulated
    assert b"SIMULATION" not in old_bytes
    for name in ("spans", "reference_resolutions", "release_binding"):
        assert G[name] == P[name], name

    report = {
        "label": "independent delta check; standard library only; review material",
        "recorded_c20_sha256": hashlib.sha256(old_bytes).hexdigest(),
        "preview_sha256": hashlib.sha256(new_bytes).hexdigest(),
        "sources_sha256": {
            n: hashlib.sha256((SRC / n).read_bytes()).hexdigest() for n in SOURCES
        },
        "top_level_keys_differing": differing,
        "schema": [OLD, NEW],
        "components_changed": sorted("/".join(k) for k in changed),
        "facts_added_equal_the_printed_clauses": {
            "/".join(k): want[k] for k in sorted(want)
        },
        "regeneration_lines": lines,
        "applicability_set": {"/".join(k): v for k, v in applies.items()},
        "applicability_is_the_recorded_incapacitated_term_negated": True,
        "handling_changes": handling,
        "facts_added_to_mixed": {"/".join(k): v for k, v in ALREADY_MIXED.items()},
        "every_other_fact_unchanged": True,
        "danger_sense_reuses_the_recorded_dodge_dexterity_save_advantage": True,
        "advantage_facts_before_after": [gf["advantage"], pf["advantage"]],
        "zero_hit_point_rules_dodge_and_usage_rules_unchanged": True,
        "components_before_after": [len(gr["components"]), len(pr["components"])],
        "provenance_before_after": [len(gr["provenance"]), len(pr["provenance"])],
        "provenance_removed": 0,
        "claims_added": len(added),
        "claimed_spans": {
            "/".join(t[:2]) + ":" + targets[t][1]["family"]: sorted(s)
            for t, s in sorted(claimed.items())
        },
        "review_units_changed": units,
        "expected_rules_added": len(rules),
        "obligations_changed": moved,
        "collections_identical": [
            "records",
            "prose_bindings",
            "relationships",
            "references",
            "spans",
            "reference_resolutions",
            "release_binding",
            "acceptance.reference_resolution_records",
        ],
        "lift_added": lift["lift_id"],
        "other_batches_identical_in_order": 24 - len(BATCHES),
        "touched_batch_rows": touched,
        "simulated_evidence_only_on": sorted(simulated),
        "result": "all checks passed",
    }
    text = (json.dumps(report, indent=1, sort_keys=True) + "\n").encode("utf-8")
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    if REPORT.exists():
        assert REPORT.read_bytes() == text, "delta report differs from this run"
        print("delta report identical to existing")
    else:
        REPORT.write_bytes(text)
        print("delta report written")
    print(report["preview_sha256"], report["result"])


if __name__ == "__main__":
    main()
