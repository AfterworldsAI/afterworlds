"""CRD Issue 15d -- independent delta check of the native C17 preview.

REVIEW MATERIAL ONLY. Standard library only: it imports no project code and
nothing from ``build_c17_preview.py`` or the candidate. It reads:

* the recorded C16 successor (committed);
* the preview oracle (git-ignored ``preview/``);
* classes.md, whose Rage and Primal Knowledge sentences it parses again for
  itself.

    python review-15d-m1/native-c17/delta_check.py

It asserts that the preview is recorded C16 plus exactly the nine Rage and
Primal Knowledge facts, and what necessarily moves with them, and that every
other fact is untouched. It writes ``reports/c17-delta.json`` (write-once: an
existing report must be reproduced byte for byte).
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
C16 = (
    REPO
    / "src/afterworlds/ingestion/mechanical/oracles"
    / "srd-5-2-1-corpus-8781d4e0-a3b-c16.json"
)
PREVIEW = HERE / "preview/srd-5-2-1-corpus-8781d4e0-a3b-c17-PREVIEW.json"
CLASSES = REPO / "docs/sources/community/dnd-5e-srd-markdown/classes.md"
REPORT = HERE / "reports/c17-delta.json"
BATCH = "classes"
RAGE, PRIMAL = "classes.barbarian.rage", "classes.barbarian.primal_knowledge"
OLD = {
    "version": "5d-representation-schema-28",
    "hash": "bc74d62bff5d48f6a5ca3cb6e046a8b83461b5a02ac25887c08154a3d89c432d",  # pragma: allowlist secret  # noqa: E501
}
NEW = {
    "version": "5d-representation-schema-29",
    "hash": "ed6ff27fe85be0593a3bc4746f47f96846b7dbf499615688d35ec1fcf699abcd",  # pragma: allowlist secret  # noqa: E501
}
NEW_FAMILIES = (
    "effect_lasts",
    "check_ability_option",
    "feature_uses",
    "effect_ends_early",
    "effect_extension",
    "effect_maximum_duration",
)
#: Rage's three printed extension means, to their members (a hand copy).
MEANS = {
    "Make an attack roll against an enemy.": "attack_roll_against_enemy",
    "Force an enemy to make a saving throw.": "force_enemy_saving_throw",
    "Take a Bonus Action to extend your Rage.": "bonus_action",
}
NUMBER = {"one": 1}
#: Fields a re-issued acceptance row of the touched batch may differ in.
EVIDENCE = {
    "batches": {"rule", "proposal_identity"},
    "records": {"reviewer", "accepted_at"},
    "review_unit_records": {"reviewer", "accepted_at"},
    "schema_anchors": {"proposal_identity", "schema_version", "schema_hash"},
}


def canon(x: Any) -> str:
    return json.dumps(x, sort_keys=True)


def snake(words: str) -> str:
    return "_".join(words.lower().split())


def printed() -> dict[tuple[str, str], list[dict[str, Any]]]:
    """(record, component) -> the facts classes.md prints for it."""
    text = CLASSES.read_text(encoding="utf-8")
    (cost,) = re.findall(r"You can enter it as an? (\w+ \w+) if you aren't", text)
    (adv,) = re.findall(
        r"_Strength Advantage\._ You have (\w+) on (\w+) checks and (\w+) saving", text
    )
    edge, which = re.findall(
        r"The Rage lasts until the (\w+) of your (\w+) turn", text
    )[0]
    ability, listed = re.findall(
        r"while your Rage is active, [^.]*?make it as an? (\w+) check even if it "
        r"normally uses a different ability: ([^.]+)\.",
        text,
    )[0]
    assert adv[1] == adv[2]
    skills = sorted(
        s.strip().removeprefix("or ").strip().lower() for s in listed.split(",")
    )
    ((column, one, short, every, long_),) = re.findall(
        r"in the (\w+) column of the Barbarian Features table\. You regain (\w+) "
        r"expended use when you finish a (\w+) Rest, and you regain (\w+) expended "
        r"uses when you finish a (\w+) Rest\.",
        text,
    )
    assert every == "all"
    ((armor, condition),) = re.findall(
        r"ends early if you don (\w+) armor or have the (\w+) condition", text
    )
    ((window, bullets),) = re.findall(
        r"still active on your (\w+) turn, you can extend the Rage for another "
        r"round by doing one of the following:\n\n((?:- [^\n]+\n)+)",
        text,
    )
    means = [MEANS[b.removeprefix("- ")] for b in bullets.splitlines()]
    ((renew_edge, renew_which),) = re.findall(
        r"Each time the Rage is extended, it lasts until the (\w+) of your (\w+) turn",
        text,
    )
    ((amount, unit),) = re.findall(r"maintain a Rage for up to (\d+) (\w+?)s\.", text)
    return {
        (RAGE, "rage"): [
            {"family": "action_economy", "cost": snake(cost)},
            {
                "family": "feature_uses",
                "count_from": {
                    "record_key": "classes.barbarian",
                    "component_key": "progression",
                },
                "entitlement_key": column.lower(),
                "expended_per_use": 1,
                "regain": [
                    {
                        "on": f"{short.lower()}_rest",
                        "uses": NUMBER[one],
                        "all_uses": False,
                    },
                    {"on": f"{long_.lower()}_rest", "uses": None, "all_uses": True},
                ],
            },
        ],
        (RAGE, "strength_advantage"): [
            {
                "family": "advantage",
                "state": adv[0].lower(),
                "roll": {
                    "actor": "subject",
                    "context": context,
                    "ability": adv[1].lower(),
                },
            }
            for context in ("ability_check", "saving_throw")
        ],
        (RAGE, "duration"): [
            {
                "family": "effect_lasts",
                "duration": {
                    "until": f"{edge}_of_turn",
                    "turn": which,
                    "turn_of": "subject",
                },
            },
            {
                "family": "effect_ends_early",
                "when": [
                    {"dons_armor": armor.lower(), "has_condition": None},
                    {"dons_armor": None, "has_condition": condition.lower()},
                ],
            },
            {
                "family": "effect_extension",
                "on_turn": window,
                "turn_of": "subject",
                "by_one_of": means,
                "lasts": {
                    "until": f"{renew_edge}_of_turn",
                    "turn": renew_which,
                    "turn_of": "subject",
                },
            },
            {
                "family": "effect_maximum_duration",
                "span": {"amount": int(amount), "unit": unit, "or_until": None},
            },
        ],
        (PRIMAL, "primal_knowledge"): [
            {
                "family": "check_ability_option",
                "ability": ability.lower(),
                "skills": skills,
                "while_active": {"record_key": RAGE, "component_key": "rage"},
            }
        ],
    }


def fact_key(payload: dict[str, Any]) -> str:
    text = json.dumps(
        payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    )
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def every_fact(comp: dict[str, Any]) -> list[dict[str, Any]]:
    return [*comp["facts"], *(f for o in comp["options"] for f in o["facts"])]


def main() -> None:
    old_bytes, new_bytes = C16.read_bytes(), PREVIEW.read_bytes()
    G, P = json.loads(old_bytes), json.loads(new_bytes)
    want = printed()
    assert sum(map(len, want.values())) == 9
    assert want[(PRIMAL, "primal_knowledge")][0]["skills"] == [
        "acrobatics",
        "intimidation",
        "perception",
        "stealth",
        "survival",
    ]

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
    assert changed == want.keys(), sorted(changed)
    handling = {}
    for key in changed:
        before, after = gc[key], pc[key]
        assert sorted(map(canon, after["facts"])) == sorted(
            map(canon, [*before["facts"], *want[key]])
        ), key
        assert {**before, "facts": 0, "handling": 0} == {
            **after,
            "facts": 0,
            "handling": 0,
        }, key
        # A component with no fact moves prose_bound -> mixed; one with a
        # fact keeps its handling.
        expect = "mixed" if not before["facts"] else before["handling"]
        assert before["handling"] == ("prose_bound" if not before["facts"] else expect)
        assert after["handling"] == expect, key
        if before["handling"] != after["handling"]:
            handling["/".join(key)] = [before["handling"], after["handling"]]
    assert len(handling) == 3, handling
    # The rest of Rage is unchanged and still fact-free prose.
    for rest in ("damage_resistance", "rage_damage", "no_concentration_or_spells"):
        assert pc[(RAGE, rest)] == gc[(RAGE, rest)]
        assert pc[(RAGE, rest)]["handling"] == "prose_bound"
        assert not pc[(RAGE, rest)]["facts"]
    new_families = Counter(
        f["family"]
        for comp in pr["components"]
        for f in every_fact(comp)
        if f["family"] in NEW_FAMILIES
    )
    assert new_families == dict.fromkeys(NEW_FAMILIES, 1), new_families
    # The column the uses count from holds the Rages rows, unchanged.
    (uses,) = [f for f in want[(RAGE, "rage")] if f["family"] == "feature_uses"]
    column = pc[tuple(uses["count_from"].values())]  # type: ignore[index]
    assert column == gc[tuple(uses["count_from"].values())]  # type: ignore[index]
    rages = {
        f["level"]: f["quantity"]
        for f in column["facts"]
        if f["family"] == "progression_entry"
        and f["entitlement_key"] == uses["entitlement_key"]
    }
    assert sorted(rages) == list(range(1, 21)) and rages[1] == 2, rages
    # Every other fact on every component is unchanged, count by count.
    added_facts = Counter(canon([list(k), f]) for k, fs in want.items() for f in fs)
    facts = [
        Counter(canon([list(k), f]) for k, comp in X.items() for f in every_fact(comp))
        for X in (gc, pc)
    ]
    assert facts[1] - facts[0] == added_facts and not facts[0] - facts[1]

    gp, pp = Counter(map(canon, gr["provenance"])), Counter(
        map(canon, pr["provenance"])
    )
    assert not gp - pp, "a recorded provenance claim was removed"
    added = [json.loads(x) for x in (pp - gp).elements()]
    assert len(added) == 11 and len(pr["provenance"]) == len(gr["provenance"]) + 11
    bound: dict[tuple[str, str], set[str]] = {}
    for b in gr["prose_bindings"]:
        bound.setdefault((b["record_key"], b["component_key"]), set()).add(b["span_id"])
    # Each claim names its fact by content: the first 16 hex digits of the
    # SHA-256 of the canonical payload (sorted keys, compact, UTF-8).
    keyed = {(*k, fact_key(f)): (k, f) for k, fs in want.items() for f in fs}
    assert len(keyed) == 9
    spans: dict[tuple[str, ...], list[str]] = {}
    for x in added:
        target = tuple(x["target_key"])
        assert x["target_kind"] == "fact" and x["role"] == "contextual", x
        assert target in keyed, x
        assert x["span_id"] in bound[keyed[target][0]], x
        spans.setdefault(target, []).append(x["span_id"])
    assert spans.keys() == keyed.keys(), "a candidate fact has no claim"
    # One span per fact, but the extension's three (its lead-in, means and
    # renewal sentences); Strength Advantage's two facts share theirs.
    claims_by_fact = {
        f"{'/'.join(keyed[t][0])}:{keyed[t][1]['family']}"
        + (
            f":{keyed[t][1]['roll']['context']}" if "roll" in keyed[t][1] else ""
        ): sorted(v)
        for t, v in spans.items()
    }
    assert sorted(len(v) for v in claims_by_fact.values()) == [1] * 8 + [3]
    assert len(claims_by_fact[f"{RAGE}/duration:effect_extension"]) == 3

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
    assert sorted(map(canon, rules)) == sorted(
        {
            canon(
                {
                    "record_key": k[0],
                    "component_key": k[1],
                    "fact_family": f["family"],
                    "source_span_ids": sorted(spans[t]),
                }
            )
            for t, (k, f) in keyed.items()
        }
    )
    assert len(rules) == 8

    gob = {o["record_key"]: o for o in G["obligations"]}
    pob = {o["record_key"]: o for o in P["obligations"]}
    assert gob.keys() == pob.keys() and len(gob) == len(G["obligations"])
    moved = sorted(k for k in gob if gob[k] != pob[k])
    assert moved == [PRIMAL, RAGE], moved
    for k in moved:
        assert {**pob[k], "structured_fact_families": 0} == {
            **gob[k],
            "structured_fact_families": 0,
        }
        gained = {f["family"] for (r, _), fs in want.items() if r == k for f in fs}
        assert sorted(pob[k]["structured_fact_families"]) == sorted(
            set(gob[k]["structured_fact_families"]) | gained
        ), k

    ga, pa = G["acceptance"], P["acceptance"]
    assert ga.keys() == pa.keys()
    assert pa["lifts"][:-1] == ga["lifts"]
    lift = pa["lifts"][-1]
    assert (lift["from_version"], lift["from_hash"]) == (OLD["version"], OLD["hash"])
    assert (lift["to_version"], lift["to_hash"]) == (NEW["version"], NEW["hash"])
    assert lift["lift_id"] == "5d-lift-schema-28-to-29"
    assert ga["reference_resolution_records"] == pa["reference_resolution_records"]
    touched: dict[str, Any] = {}
    for coll, allowed in EVIDENCE.items():
        g = [r for r in ga[coll] if r["batch_id"] != BATCH]
        p = [r for r in pa[coll] if r["batch_id"] != BATCH]
        assert g == p, coll
        a = [r for r in ga[coll] if r["batch_id"] == BATCH]
        b = [r for r in pa[coll] if r["batch_id"] == BATCH]
        assert len(a) == len(b) > 0, coll
        fields = {
            k
            for x, y in zip(a, b, strict=True)
            for k in x.keys() | y.keys()
            if x.get(k) != y.get(k)
        }
        assert fields <= allowed, (coll, sorted(fields))
        touched[coll] = {"rows": len(b), "fields_differing": sorted(fields)}
    assert len({r["batch_id"] for r in ga["batches"]}) == 24
    (anchor,) = [a for a in pa["schema_anchors"] if a["batch_id"] == BATCH]
    assert (anchor["schema_version"], anchor["schema_hash"]) == (
        NEW["version"],
        NEW["hash"],
    )
    simulated = {
        r["batch_id"]
        for coll in ("records", "review_unit_records")
        for r in pa[coll]
        if "SIMULATION" in r["reviewer"]
    }
    assert simulated == {BATCH}, simulated
    assert b"SIMULATION" not in old_bytes
    for name in ("spans", "reference_resolutions", "release_binding"):
        assert G[name] == P[name], name

    report = {
        "label": "independent delta check; standard library only; review material",
        "recorded_c16_sha256": hashlib.sha256(old_bytes).hexdigest(),
        "preview_sha256": hashlib.sha256(new_bytes).hexdigest(),
        "classes_md_sha256": hashlib.sha256(CLASSES.read_bytes()).hexdigest(),
        "top_level_keys_differing": differing,
        "schema": [OLD, NEW],
        "components_changed": sorted("/".join(k) for k in changed),
        "facts_added_equal_the_printed_sentences": {
            "/".join(k): want[k] for k in sorted(want)
        },
        "handling_changes": handling,
        "every_other_fact_unchanged": True,
        "components_before_after": [len(gr["components"]), len(pr["components"])],
        "provenance_before_after": [len(gr["provenance"]), len(pr["provenance"])],
        "provenance_removed": 0,
        "claims_added_on_spans": dict(sorted(claims_by_fact.items())),
        "rages_column_by_level": {str(k): rages[k] for k in sorted(rages)},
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
        "other_batches_identical_in_order": 23,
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
