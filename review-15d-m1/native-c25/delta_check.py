"""CRD Issue 15d -- independent delta check of the native C25 preview.

REVIEW MATERIAL ONLY. Standard library only: it imports no project code and
nothing from ``build_c25_preview.py`` or the candidates. It reads:

* the recorded C24 successor (committed);
* the preview oracle (git-ignored ``preview/``);
* playing-the-game.md and classes.md, whose GameMaster award, Aura of
  Protection, Aura Expansion, Aura of Courage, Aura of Devotion and Mindless
  Rage sentences it parses again itself, by section.

    python review-15d-m1/native-c25/delta_check.py

It asserts that the preview is recorded C24 plus exactly C25's 8 printed facts
(seven schema-37 families), and what necessarily moves with them, with every
other fact untouched -- Rage, Relentless Rage, the Heroic Inspiration limit
and reroll, Smite of Protection, Holy Nimbus and Superior Defense included. It
also resolves every aura reference to the component holding the aura, and
Mindless Rage's ``while_active`` to accepted Relentless Rage's. It writes
``reports/c25-delta.json`` (write-once: an existing report must be reproduced
byte for byte).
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
C24 = (
    REPO
    / "src/afterworlds/ingestion/mechanical/oracles"
    / "srd-5-2-1-corpus-8781d4e0-a3b-c24.json"
)
PREVIEW = HERE / "preview/srd-5-2-1-corpus-8781d4e0-a3b-c25-PREVIEW.json"
SRC = REPO / "docs/sources/community/dnd-5e-srd-markdown"
REPORT = HERE / "reports/c25-delta.json"
BATCHES = {"checks-actions-rests", "classes"}
AWARD = ("play.d20_tests", "gaining_heroic_inspiration")
AOP = ("classes.paladin.aura_of_protection", "aura_of_protection")
EXP = ("classes.paladin.aura_expansion", "aura_expansion")
COURAGE = ("classes.paladin.aura_of_courage", "aura_of_courage")
DEVOTION = ("classes.paladin.oath_of_devotion.aura_of_devotion", "aura_of_devotion")
MINDLESS = ("classes.barbarian.path_of_the_berserker.mindless_rage", "mindless_rage")
RAGE = ("classes.barbarian.rage", "rage")
RELENTLESS = ("classes.barbarian.relentless_rage", "relentless_rage")
#: Already mixed in C24 (their progression entries); they gain their facts.
ALREADY_MIXED = {DEVOTION, MINDLESS}
#: Accepted siblings that must not move.
KEPT = [
    RAGE,
    RELENTLESS,
    ("play.d20_tests", "heroic_inspiration"),
    ("play.d20_tests", "only_one_heroic_inspiration"),
    ("classes.paladin.oath_of_devotion.smite_of_protection", "smite_of_protection"),
    ("classes.paladin.oath_of_devotion.holy_nimbus", "holy_nimbus"),
    ("classes.monk.superior_defense", "superior_defense"),
]
SOURCES = ("classes.md", "playing-the-game.md")
OLD = {
    "version": "5d-representation-schema-36",
    "hash": "4b00310536cf2a3d965e241577764e63f8b59e00457d4e2ba9375d49b4c57952",  # pragma: allowlist secret  # noqa: E501
}
NEW = {
    "version": "5d-representation-schema-37",
    "hash": "10d8d40c70a181687ec4c9b00d59e9b75819c6f3234f5fe3b702489810a793ac",  # pragma: allowlist secret  # noqa: E501
}
NEW_FAMILIES = {
    "aura_benefit_exclusivity",
    "aura_condition_immunity",
    "aura_save_bonus",
    "aura_size_replacement",
    "condition_immunity_while_active",
    "feature_aura",
    "heroic_inspiration_award",
}
#: Fields a re-issued acceptance row of a touched batch may differ in.
EVIDENCE = {
    "batches": {"rule", "proposal_identity"},
    "records": {"reviewer", "accepted_at"},
    "review_unit_records": {"reviewer", "accepted_at"},
    "schema_anchors": {"proposal_identity", "schema_version", "schema_hash"},
}
ONLY = {"only one": 1}


def canon(x: Any) -> str:
    return json.dumps(x, sort_keys=True)


def one(pattern: str, text: str) -> tuple[str, ...]:
    (m,) = re.findall(pattern, text)
    return m if isinstance(m, tuple) else (m,)


def section(text: str, heading: str) -> str:
    start = text.index(heading + "\n")
    end = text.find("\n#", start + len(heading))
    return text[start : end if end > 0 else len(text)]


def ref(key: tuple[str, str]) -> dict[str, str]:
    return {"record_key": key[0], "component_key": key[1]}


def printed() -> dict[tuple[str, str], list[dict[str, Any]]]:
    """(record, component) -> the facts the SRD prints for C25, re-parsed."""
    pg = (SRC / "playing-the-game.md").read_text(encoding="utf-8")
    cl = (SRC / "classes.md").read_text(encoding="utf-8")
    out: dict[tuple[str, str], list[dict[str, Any]]] = {}
    # The permission only; "for a variety of reasons" is the GameMaster's.
    one(
        r"_Gaining Heroic Inspiration\._ Your GM can give you Heroic Inspiration "
        r"for a variety of reasons\.",
        section(pg, "#### Interactions with Rerolls"),
    )
    out[AWARD] = [{"family": "heroic_inspiration_award"}]
    aop = section(cl, "#### Level 6: Aura of Protection")
    feet, condition = one(
        r"aura in a (\d+)-foot Emanation that originates from you\. The aura is "
        r"inactive while you have the (\w+) condition\.",
        aop,
    )
    mod, least = one(
        r"You and your allies in the aura gain a bonus to saving throws equal to "
        r"your (\w+) modifier \(minimum bonus of \+(\d+)\)\.",
        aop,
    )
    (only,) = one(
        r"a creature can benefit from (only one) Aura of Protection at a time; the "
        r"creature chooses which aura while in them\.",
        aop,
    )
    out[AOP] = [
        {
            "family": "feature_aura",
            "emanation_ft": int(feet),
            "inactive_while_holder_has": condition.lower(),
        },
        {"family": "aura_save_bonus", "modifier": mod.lower(), "minimum": int(least)},
        {
            "family": "aura_benefit_exclusivity",
            "at_most": ONLY[only],
            "beneficiary_chooses": True,
        },
    ]
    (feet,) = one(
        r"Your Aura of Protection is now a (\d+)-foot Emanation\.",
        section(cl, "#### Level 18: Aura Expansion"),
    )
    out[EXP] = [
        {"family": "aura_size_replacement", "of": ref(AOP), "emanation_ft": int(feet)}
    ]
    for key, heading in (
        (COURAGE, "#### Level 10: Aura of Courage"),
        (DEVOTION, "#### Level 7: Aura of Devotion"),
    ):
        condition, again = one(
            r"You and your allies have Immunity to the (\w+) condition while in your "
            r"Aura of Protection\. If a (\w+) ally enters the aura, that condition "
            r"has no effect on that ally while there\.",
            section(cl, heading),
        )
        assert condition == again, (condition, again)
        out[key] = [
            {
                "family": "aura_condition_immunity",
                "condition": condition.lower(),
                "aura": ref(AOP),
            }
        ]
    a, b, a2, b2 = one(
        r"You have Immunity to the (\w+) and (\w+) conditions while your Rage is "
        r"active\. If you're (\w+) or (\w+) when you enter your Rage, the condition "
        r"ends on you\.",
        section(cl, "#### Level 6: Mindless Rage"),
    )
    assert (a, b) == (a2, b2)
    out[MINDLESS] = [
        {
            "family": "condition_immunity_while_active",
            "conditions": sorted([a.lower(), b.lower()]),
            "while_active": ref(RAGE),
        }
    ]
    return out


def fact_key(payload: dict[str, Any]) -> str:
    text = json.dumps(
        payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    )
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def every_fact(comp: dict[str, Any]) -> list[dict[str, Any]]:
    return [*comp["facts"], *(f for o in comp["options"] for f in o["facts"])]


def main() -> None:
    for path in (C24, PREVIEW):
        if not path.exists():
            raise SystemExit(f"not found: {path.name} (preview built?)")
    old_bytes, new_bytes = C24.read_bytes(), PREVIEW.read_bytes()
    G, P = json.loads(old_bytes), json.loads(new_bytes)
    want = printed()
    assert sum(map(len, want.values())) == 8
    assert len(want) == 6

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

    handling = {}
    for k in sorted(changed):
        before, after = gc[k], pc[k]
        assert sorted(map(canon, after["facts"])) == sorted(
            map(canon, [*before["facts"], *want[k]])
        ), k
        if k in ALREADY_MIXED:
            assert before["handling"] == after["handling"] == "mixed", k
            assert [f["family"] for f in before["facts"]] == ["progression_entry"], k
        else:
            assert (before["handling"], after["handling"]) == ("prose_bound", "mixed")
            assert not before["facts"] and not before["options"], k
            handling["/".join(k)] = ["prose_bound", "mixed"]
        assert before["applies_when"] is None and after["applies_when"] is None, k
        ignore = {"facts": 0, "handling": 0, "applies_when": 0}
        assert {**before, **ignore} == {**after, **ignore}, k
    # The award keeps its accepted reason: the GameMaster's latitude stays prose.
    assert (
        gc[AWARD]["irreducibility_reason_code"]
        == pc[AWARD]["irreducibility_reason_code"]
        == "gamemaster_latitude"
    )
    for k in KEPT:
        assert pc[k] == gc[k], k
    # Every aura reference names the one component holding the aura, a class
    # feature of another record; Mindless Rage waits on Rage as accepted
    # Relentless Rage does.
    kinds = {r["semantic_key"]: r["kind"] for r in gr["records"]}
    holding = [
        k
        for k, comp in pc.items()
        if any(f["family"] == "feature_aura" for f in comp["facts"])
    ]
    assert holding == [AOP], holding
    for k in (EXP, COURAGE, DEVOTION):
        for f in want[k]:
            target = f.get("of") or f.get("aura")
            assert (target["record_key"], target["component_key"]) == AOP, (k, f)
            assert kinds[target["record_key"]] == "class_feature"
    relentless = [
        f["while_active"]
        for f in gc[RELENTLESS]["facts"]
        if f["family"] == "zero_hit_point_save_option"
    ]
    assert relentless == [want[MINDLESS][0]["while_active"]], relentless
    assert RAGE in gc and kinds[RAGE[0]] == "class_feature"
    assert kinds[AWARD[0]] == "general_rule"

    def family_count(X: dict[tuple[str, str], Any]) -> Counter[str]:
        return Counter(f["family"] for comp in X.values() for f in every_fact(comp))

    gf, pf = family_count(gc), family_count(pc)
    assert all(gf[f] == 0 for f in NEW_FAMILIES), {f: gf[f] for f in NEW_FAMILIES}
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
    # the canonical payload), on a span bound to its own component.
    gp, pp = Counter(map(canon, gr["provenance"])), Counter(
        map(canon, pr["provenance"])
    )
    assert not gp - pp, "a recorded provenance claim was removed"
    added = [json.loads(x) for x in (pp - gp).elements()]
    bound: dict[tuple[str, str], set[str]] = {}
    for b in gr["prose_bindings"]:
        bound.setdefault((b["record_key"], b["component_key"]), set()).add(b["span_id"])
    targets: dict[tuple[str, ...], tuple[tuple[str, str], dict[str, Any]]] = {
        (*k, fact_key(f)): (k, f) for k, fs in want.items() for f in fs
    }
    claimed: dict[tuple[str, ...], list[str]] = {t: [] for t in targets}
    for claim in added:
        assert (claim["target_kind"], claim["role"]) == ("fact", "contextual"), claim
        target = tuple(claim["target_key"])
        assert target in targets, claim
        key, _ = targets[target]
        assert claim["span_id"] in bound[key], claim
        claimed[target].append(claim["span_id"])
    # One span per fact: each printed sentence pair sits in one span.
    assert all(len(s) == 1 for s in claimed.values()), claimed
    assert len(pr["provenance"]) == len(gr["provenance"]) + len(added)
    assert len(targets) == 8 and len(added) == 8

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
    assert lift["lift_id"] == "5d-lift-schema-36-to-37"
    assert ga["lifts"][-1]["lift_id"] == "5d-lift-schema-35-to-36", ga["lifts"][-1]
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
    # C24's own simulated rows were replaced by its recording; none remain.
    assert simulated == BATCHES, simulated
    assert b"SIMULATION" not in old_bytes
    for name in ("spans", "reference_resolutions", "release_binding"):
        assert G[name] == P[name], name

    report = {
        "label": "independent delta check; standard library only; review material",
        "recorded_c24_sha256": hashlib.sha256(old_bytes).hexdigest(),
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
        "handling_changes": handling,
        "facts_added_to_mixed": sorted("/".join(k) for k in ALREADY_MIXED),
        "award_keeps_gamemaster_latitude": True,
        "aura_references_resolve_to_the_aura_of_protection": True,
        "mindless_rage_waits_on_rage_as_relentless_rage_does": True,
        "every_other_fact_unchanged": True,
        "accepted_siblings_unchanged": sorted("/".join(k) for k in KEPT),
        "new_family_facts_after": {f: pf[f] for f in sorted(NEW_FAMILIES)},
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
