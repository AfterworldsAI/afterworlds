"""CRD Issue 15d -- independent delta check of the native C18 preview.

REVIEW MATERIAL ONLY. PREPARED, NOT RUN: it needs recorded C17 and the C18
preview, neither of which exists yet. Standard library only: it imports no
project code and nothing from ``build_c18_preview.py`` or the candidates. It
reads:

* the recorded C17 successor (committed);
* the preview oracle (git-ignored ``preview/``);
* classes.md, whose Rage and Primal Knowledge sentences it parses again for
  itself: C17's nine facts and C18's entry restriction.

    python review-15d-m1/native-c18/delta_check.py

It asserts that recorded C17 holds C17's nine printed facts, and that the
preview is recorded C17 plus exactly the one entry restriction, and what
necessarily moves with it, with every other fact untouched. It writes
``reports/c18-delta.json`` (write-once: an existing report must be reproduced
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
C17 = (
    REPO
    / "src/afterworlds/ingestion/mechanical/oracles"
    / "srd-5-2-1-corpus-8781d4e0-a3b-c17.json"
)
PREVIEW = HERE / "preview/srd-5-2-1-corpus-8781d4e0-a3b-c18-PREVIEW.json"
CLASSES = REPO / "docs/sources/community/dnd-5e-srd-markdown/classes.md"
REPORT = HERE / "reports/c18-delta.json"
BATCH = "classes"
RAGE, PRIMAL = "classes.barbarian.rage", "classes.barbarian.primal_knowledge"
ENTRY = (RAGE, "rage")
DURATION = (RAGE, "duration")
#: C17's Bonus Action entry span (``../native-c17/README.md``).
ENTRY_SPAN = "b95bbb21-8027-5a7f-852b-7117cfb317ab"
OLD = {
    "version": "5d-representation-schema-29",
    "hash": "ed6ff27fe85be0593a3bc4746f47f96846b7dbf499615688d35ec1fcf699abcd",  # pragma: allowlist secret  # noqa: E501
}
NEW = {
    "version": "5d-representation-schema-30",
    "hash": "520db38e578c947e20810fd2cd1d7f0d35aa27d2dd9c7a77c549f6c6291d5f78",  # pragma: allowlist secret  # noqa: E501
}
NEW_FAMILY = "effect_entry_restriction"
C17_FAMILIES = (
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


def printed() -> tuple[
    dict[tuple[str, str], list[dict[str, Any]]],
    dict[tuple[str, str], list[dict[str, Any]]],
]:
    """(record, component) -> the facts classes.md prints for it: C17's nine,
    and C18's entry restriction."""
    text = CLASSES.read_text(encoding="utf-8")
    ((cost, worn),) = re.findall(
        r"You can enter it as an? (\w+ \w+) if you aren't wearing (\w+) armor\.", text
    )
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
    c17 = {
        ENTRY: [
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
        DURATION: [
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
    c18 = {ENTRY: [{"family": NEW_FAMILY, "refused_while_wearing": worn.lower()}]}
    return c17, c18


def fact_key(payload: dict[str, Any]) -> str:
    text = json.dumps(
        payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    )
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def every_fact(comp: dict[str, Any]) -> list[dict[str, Any]]:
    return [*comp["facts"], *(f for o in comp["options"] for f in o["facts"])]


def main() -> None:
    for path in (C17, PREVIEW):
        if not path.exists():
            raise SystemExit(f"not found: {path.name} (C17 recorded? preview built?)")
    old_bytes, new_bytes = C17.read_bytes(), PREVIEW.read_bytes()
    G, P = json.loads(old_bytes), json.loads(new_bytes)
    c17, want = printed()
    assert sum(map(len, c17.values())) == 9
    assert want == {ENTRY: [{"family": NEW_FAMILY, "refused_while_wearing": "heavy"}]}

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
    # Recorded C17 holds C17's nine printed facts, and so does the preview,
    # byte for byte, on the same components.
    for X in (gc, pc):
        for key, facts in c17.items():
            held = Counter(map(canon, X[key]["facts"]))
            assert all(held[canon(f)] == 1 for f in facts), key
    changed = {k for k in gc if gc[k] != pc[k]}
    assert changed == {ENTRY}, sorted(changed)
    before, after = gc[ENTRY], pc[ENTRY]
    assert sorted(map(canon, after["facts"])) == sorted(
        map(canon, [*before["facts"], *want[ENTRY]])
    )
    # Already mixed in C17: nothing but the one fact moves.
    assert before["handling"] == after["handling"] == "mixed"
    assert {**before, "facts": 0} == {**after, "facts": 0}
    assert {"family": "action_economy", "cost": "bonus_action"} in after["facts"]
    # Donning stays C17's early end, on the duration, unchanged.
    assert pc[DURATION] == gc[DURATION]
    assert any(
        f["family"] == "effect_ends_early"
        and {"dons_armor": "heavy", "has_condition": None} in f["when"]
        for f in pc[DURATION]["facts"]
    )
    assert not any(f["family"] == "effect_ends_early" for f in after["facts"])
    # The rest of Rage is unchanged and still fact-free prose.
    for rest in ("damage_resistance", "rage_damage", "no_concentration_or_spells"):
        assert pc[(RAGE, rest)] == gc[(RAGE, rest)]
        assert pc[(RAGE, rest)]["handling"] == "prose_bound"
        assert not pc[(RAGE, rest)]["facts"]

    def family_count(X: dict[tuple[str, str], Any]) -> Counter[str]:
        return Counter(f["family"] for comp in X.values() for f in every_fact(comp))

    gf, pf = family_count(gc), family_count(pc)
    assert gf[NEW_FAMILY] == 0 and pf[NEW_FAMILY] == 1
    assert all(gf[f] == pf[f] == 1 for f in C17_FAMILIES), {
        f: [gf[f], pf[f]] for f in C17_FAMILIES
    }
    assert pf - gf == Counter({NEW_FAMILY: 1}) and not gf - pf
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
    assert len(added) == 1 and len(pr["provenance"]) == len(gr["provenance"]) + 1
    (claim,) = added
    (restriction,) = want[ENTRY]
    assert claim["target_kind"] == "fact" and claim["role"] == "contextual", claim
    # Each claim names its fact by content: the first 16 hex digits of the
    # SHA-256 of the canonical payload (sorted keys, compact, UTF-8).
    assert claim["target_key"] == [*ENTRY, fact_key(restriction)], claim
    # On the span C17's Bonus Action entry is claimed on, read from C17.
    (entry,) = [f for f in c17[ENTRY] if f["family"] == "action_economy"]
    entry_target = [*ENTRY, fact_key(entry)]
    entry_spans = [
        x["span_id"] for x in gr["provenance"] if x["target_key"] == entry_target
    ]
    assert entry_spans == [claim["span_id"]] == [ENTRY_SPAN], entry_spans
    bound = {
        b["span_id"]
        for b in gr["prose_bindings"]
        if (b["record_key"], b["component_key"]) == ENTRY
    }
    assert claim["span_id"] in bound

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
    assert len(units) == 1 and rules == [
        {
            "record_key": ENTRY[0],
            "component_key": ENTRY[1],
            "fact_family": NEW_FAMILY,
            "source_span_ids": [ENTRY_SPAN],
        }
    ], rules

    gob = {o["record_key"]: o for o in G["obligations"]}
    pob = {o["record_key"]: o for o in P["obligations"]}
    assert gob.keys() == pob.keys() and len(gob) == len(G["obligations"])
    moved = sorted(k for k in gob if gob[k] != pob[k])
    assert moved == [RAGE], moved
    assert {**pob[RAGE], "structured_fact_families": 0} == {
        **gob[RAGE],
        "structured_fact_families": 0,
    }
    assert sorted(pob[RAGE]["structured_fact_families"]) == sorted(
        {*gob[RAGE]["structured_fact_families"], NEW_FAMILY}
    )
    assert NEW_FAMILY not in gob[RAGE]["structured_fact_families"]

    ga, pa = G["acceptance"], P["acceptance"]
    assert ga.keys() == pa.keys()
    assert pa["lifts"][:-1] == ga["lifts"]
    lift = pa["lifts"][-1]
    assert (lift["from_version"], lift["from_hash"]) == (OLD["version"], OLD["hash"])
    assert (lift["to_version"], lift["to_hash"]) == (NEW["version"], NEW["hash"])
    assert lift["lift_id"] == "5d-lift-schema-29-to-30"
    assert ga["lifts"][-1]["lift_id"] == "5d-lift-schema-28-to-29", ga["lifts"][-1]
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
        "recorded_c17_sha256": hashlib.sha256(old_bytes).hexdigest(),
        "preview_sha256": hashlib.sha256(new_bytes).hexdigest(),
        "classes_md_sha256": hashlib.sha256(CLASSES.read_bytes()).hexdigest(),
        "top_level_keys_differing": differing,
        "schema": [OLD, NEW],
        "c17_facts_held_by_base_and_preview": {
            "/".join(k): c17[k] for k in sorted(c17)
        },
        "components_changed": sorted("/".join(k) for k in changed),
        "fact_added_equals_the_printed_clause": {
            "/".join(k): want[k] for k in sorted(want)
        },
        "handling_changes": {},
        "every_other_fact_unchanged": True,
        "donning_early_end_unchanged_on": "/".join(DURATION),
        "components_before_after": [len(gr["components"]), len(pr["components"])],
        "provenance_before_after": [len(gr["provenance"]), len(pr["provenance"])],
        "provenance_removed": 0,
        "claim_added": claim,
        "claim_span_is_c17s_entry_span": True,
        "review_units_changed": units,
        "expected_rules_added": rules,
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
