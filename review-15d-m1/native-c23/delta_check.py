"""CRD Issue 15d -- independent delta check of the native C23 preview.

REVIEW MATERIAL ONLY. Standard library only: it imports no project code and
nothing from ``build_c23_preview.py`` or the candidates. It reads:

* the recorded C22 successor (committed);
* the preview oracle (git-ignored ``preview/``);
* classes.md, character-origins.md, playing-the-game.md and rules-glossary.md,
  whose Retaliation, Gift of the Depths, Luck, Heroic Inspiration, one-die and
  Unarmed Strike sentences it parses again itself.

    python review-15d-m1/native-c23/delta_check.py

It asserts that the preview is recorded C22 plus exactly C23's 11 printed
facts (six schema-35 families, the accepted Opportunity Attack's reaction and
one attack, the accepted ``resource_expenditure`` with its new member, and
Roving's accepted Swim Speed shape), and what necessarily moves with them,
with every other fact untouched -- the Opportunity Attack, the Heroic
Inspiration limit, the glossary's Heroic Inspiration, Roving and the Unarmed
Strike's Grapple and Shove included. It writes ``reports/c23-delta.json``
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
C22 = (
    REPO
    / "src/afterworlds/ingestion/mechanical/oracles"
    / "srd-5-2-1-corpus-8781d4e0-a3b-c22.json"
)
PREVIEW = HERE / "preview/srd-5-2-1-corpus-8781d4e0-a3b-c23-PREVIEW.json"
SRC = REPO / "docs/sources/community/dnd-5e-srd-markdown"
REPORT = HERE / "reports/c23-delta.json"
BATCHES = {
    "actions-pilot",
    "class-option-catalogues",
    "checks-actions-rests",
    "character-origins-feats",
    "classes",
}
#: Recorded C22's anchored proposal identity of the two recovered batches.
RECOVERED = {
    "actions-pilot": "51d72a0e059958dd33b2912e14c628aad6c2a9c02f1af8f070b7d3dcd33cf014",  # pragma: allowlist secret  # noqa: E501
    "class-option-catalogues": "6d11f46a95c5a03d519be29ccaea43895ede4930d678116c7b0615e9a24236c2",  # pragma: allowlist secret  # noqa: E501
}
RET = ("classes.barbarian.path_of_the_berserker.retaliation", "retaliation")
LUCK = ("character_origins.halfling", "luck")
HI = ("play.d20_tests", "heroic_inspiration")
RR = ("play.d20_tests", "rerolls")
OA = ("glossary.opportunity_attacks", "opportunity_attack")
UNARMED = "glossary.unarmed_strike"
U_DEF, U_CHOICE, U_DAMAGE = (
    (UNARMED, "definition"),
    (UNARMED, "effect_choice"),
    (UNARMED, "damage_option"),
)
GIFT = (
    "classes.warlock.eldritch_invocation_options.gift_of_the_depths",
    "gift_of_the_depths",
)
ROVING = ("classes.ranger.roving", "roving")
#: Already mixed in C22 (its level-10 progression entry); gains its facts.
ALREADY_MIXED = {RET}
#: Accepted siblings that must not move.
KEPT = [
    OA,
    ("play.d20_tests", "only_one_heroic_inspiration"),
    ("glossary.heroic_inspiration", "heroic_inspiration"),
    ROVING,
    (UNARMED, "grapple_option"),
    (UNARMED, "shove_option"),
    ("classes.barbarian.rage", "rage_damage"),
]
SOURCES = (
    "character-origins.md",
    "classes.md",
    "playing-the-game.md",
    "rules-glossary.md",
)
OLD = {
    "version": "5d-representation-schema-34",
    "hash": "296300d2ac47752448b9dbc38f0da10b26300a1c47f162faf208cae14857aa5d",  # pragma: allowlist secret  # noqa: E501
}
NEW = {
    "version": "5d-representation-schema-35",
    "hash": "be0a9e577e75b53d0c02d6d632650bac5826975c54aaf83e30b3703e678a5787",  # pragma: allowlist secret  # noqa: E501
}
NEW_FAMILIES = {
    "damage_triggered_attack",
    "die_reroll",
    "advantage_die_alteration_limit",
    "attack_reach",
    "effect_option_choice",
    "formula_attack",
}
REUSED = ("action_economy", "action_allowance", "resource_expenditure", "speed_grant")
#: Fields a re-issued acceptance row of a touched batch may differ in.
EVIDENCE = {
    "batches": {"rule", "proposal_identity"},
    "records": {"reviewer", "accepted_at"},
    "review_unit_records": {"reviewer", "accepted_at"},
    "schema_anchors": {"proposal_identity", "schema_version", "schema_hash"},
}
NUMBER = {"one": 1, "two": 2}


def canon(x: Any) -> str:
    return json.dumps(x, sort_keys=True)


def one(pattern: str, text: str) -> tuple[str, ...]:
    (m,) = re.findall(pattern, text)
    return m if isinstance(m, tuple) else (m,)


def section(text: str, heading: str) -> str:
    start = text.index(heading + "\n")
    end = text.find("\n#", start + len(heading))
    return text[start : end if end > 0 else len(text)]


def snake(text: str) -> str:
    return text.lower().replace(" ", "_")


def printed() -> dict[tuple[str, str], list[dict[str, Any]]]:
    """(record, component) -> the facts the SRD prints for C23, re-parsed."""
    co = (SRC / "character-origins.md").read_text(encoding="utf-8")
    cl = (SRC / "classes.md").read_text(encoding="utf-8")
    pg = (SRC / "playing-the-game.md").read_text(encoding="utf-8")
    out: dict[tuple[str, str], list[dict[str, Any]]] = {}
    retaliation = section(cl, "#### Level 10: Retaliation")
    feet, count, melee, means_a, means_b = one(
        r"When you take damage from a creature that is within (\d+) feet of you, you "
        r"can take a Reaction to make (\w+) (melee) attack against that creature, "
        r"using a (weapon) or an (Unarmed Strike)\.",
        retaliation,
    )
    out[RET] = [
        {"family": "action_economy", "cost": "reaction"},
        {
            "family": "action_allowance",
            "activity": "attack_roll",
            "cost": None,
            "count": NUMBER[count],
            "per": "owning_effect",
        },
        {
            "family": "damage_triggered_attack",
            "from_creature_within_ft": int(feet),
            "range_class": melee,
            "made_with": [snake(means_a), snake(means_b)],
        },
    ]
    halfling = section(co, "### Halfling")
    face, test = one(
        r"_Luck\._ When you roll a (\d+) on the d20 of a (D20 Test), you can reroll "
        r"the die, and you must use the new roll\.",
        halfling,
    )
    out[LUCK] = [
        {
            "family": "die_reroll",
            "context": snake(test),
            "on_face": int(face),
            "must_use_new_roll": True,
        }
    ]
    (spend,) = one(
        r"If you have Heroic Inspiration, you can (expend) it to reroll any die "
        r"immediately after rolling it, and you must use the new roll\.",
        pg,
    )
    out[HI] = [
        {
            "family": "die_reroll",
            "context": None,
            "on_face": None,
            "must_use_new_roll": True,
        },
        {
            "family": "resource_expenditure",
            "resource": "heroic_inspiration",
            "expended": spend == "expend",
        },
    ]
    (dice,) = one(
        r"When you have Advantage or Disadvantage and something in the game lets you "
        r"reroll or replace the d20, you can reroll or replace only (\w+) die, not "
        r"both\. You choose which one\.",
        pg,
    )
    out[RR] = [
        {
            "family": "advantage_die_alteration_limit",
            "at_most_dice": NUMBER[dice],
            "roller_chooses": True,
        }
    ]
    gl = (SRC / "rules-glossary.md").read_text(encoding="utf-8")
    unarmed = section(gl, "#### Unarmed Strike")
    melee, reach = one(
        r"this is an Unarmed Strike\W(?:a|an) (melee) attack that involves you using "
        r"your body to damage, grapple, or shove a target within (\d+) feet of you\.",
        unarmed,
    )
    out[U_DEF] = [
        {"family": "attack_reach", "range_class": melee, "reach_feet": int(reach)}
    ]
    one(r"(choose one of the following options for its effect)\.", unarmed)
    out[U_CHOICE] = [
        {
            "family": "effect_option_choice",
            "options": [
                f"{snake(name)}_option"
                for name in re.findall(r"^_(\w+)\._ ", unarmed, re.MULTILINE)
            ],
        }
    ]
    attack, proficiency, kind, base, damage = one(
        r"_Damage\._ You make an attack roll against the target\. Your bonus to the "
        r"roll equals your (\w+) modifier plus (your Proficiency Bonus)\. On a hit, "
        r"the target takes (\w+) damage equal to (\d+) plus your (\w+) modifier\.",
        unarmed,
    )
    out[U_DAMAGE] = [
        {
            "family": "formula_attack",
            "attack_ability": snake(attack),
            "adds_proficiency_bonus": bool(proficiency),
            "damage_type": snake(kind),
            "damage_base": int(base),
            "damage_ability": snake(damage),
        }
    ]
    (mode,) = one(
        r"You can breathe underwater, and you gain a (\w+) Speed equal to your "
        r"Speed\.",
        section(cl, "#### Gift of the Depths"),
    )
    out[GIFT] = [
        {
            "family": "speed_grant",
            "mode": snake(mode),
            "feet": None,
            "equal_to_speed": True,
            "chosen": None,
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


def spends_inspiration(f: dict[str, Any]) -> bool:
    return bool(
        f["family"] == "resource_expenditure" and f["resource"] == "heroic_inspiration"
    )


def main() -> None:
    for path in (C22, PREVIEW):
        if not path.exists():
            raise SystemExit(f"not found: {path.name} (preview built?)")
    old_bytes, new_bytes = C22.read_bytes(), PREVIEW.read_bytes()
    G, P = json.loads(old_bytes), json.loads(new_bytes)
    want = printed()
    assert sum(map(len, want.values())) == 11
    assert len(want) == 8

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
    for k in KEPT:
        assert pc[k] == gc[k], k
    # Retaliation's reaction and one attack are the accepted Opportunity
    # Attack's, fact for fact.
    oa_shape = sorted(
        canon(f)
        for f in gc[OA]["facts"]
        if f["family"] in ("action_economy", "action_allowance")
    )
    assert oa_shape == sorted(canon(f) for f in want[RET][:2]), oa_shape
    # Gift of the Depths' Swim Speed is Roving's accepted one, fact for fact.
    assert want[GIFT] == [
        f
        for f in gc[ROVING]["facts"]
        if f["family"] == "speed_grant" and f["mode"] == "swim"
    ], gc[ROVING]["facts"]
    unarmed = {
        k[1]: [gc[k]["handling"], pc[k]["handling"]] for k in pc if k[0] == UNARMED
    }
    assert unarmed == {
        "definition": ["prose_bound", "mixed"],
        "effect_choice": ["prose_bound", "mixed"],
        "damage_option": ["prose_bound", "mixed"],
        "grapple_option": ["mixed", "mixed"],
        "shove_option": ["prose_bound", "prose_bound"],
    }, unarmed
    # The effect choice names other components of its own record.
    assert set(want[U_CHOICE][0]["options"]) <= set(unarmed) - {"effect_choice"}

    def family_count(X: dict[tuple[str, str], Any]) -> Counter[str]:
        return Counter(f["family"] for comp in X.values() for f in every_fact(comp))

    gf, pf = family_count(gc), family_count(pc)
    assert all(gf[f] == 0 for f in NEW_FAMILIES), {f: gf[f] for f in NEW_FAMILIES}
    spends = [
        sum(spends_inspiration(f) for comp in X.values() for f in every_fact(comp))
        for X in (gc, pc)
    ]
    assert spends == [0, 1], spends
    for reused in REUSED:
        assert gf[reused] > 0, reused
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
    # One span per fact, except the Unarmed Strike's damage attack: its three
    # sentences are three spans.
    assert {targets[t][0]: len(s) for t, s in claimed.items() if len(s) != 1} == {
        U_DAMAGE: 3
    }, claimed
    assert all(len(set(s)) == len(s) for s in claimed.values()), claimed
    assert len(pr["provenance"]) == len(gr["provenance"]) + len(added)
    assert len(targets) == 11 and len(added) == 13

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
    assert lift["lift_id"] == "5d-lift-schema-34-to-35"
    assert ga["lifts"][-1]["lift_id"] == "5d-lift-schema-33-to-34", ga["lifts"][-1]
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
    # The recovered proposals are the ones recorded C22 anchors these batches at.
    assert {
        a["batch_id"]: a["proposal_identity"]
        for a in ga["schema_anchors"]
        if a["batch_id"] in RECOVERED
    } == RECOVERED
    simulated = {
        r["batch_id"]
        for coll in ("records", "review_unit_records")
        for r in pa[coll]
        if "SIMULATION" in r["reviewer"]
    }
    # C22's own simulated rows were replaced by its recording; none remain.
    assert simulated == BATCHES, simulated
    assert b"SIMULATION" not in old_bytes
    for name in ("spans", "reference_resolutions", "release_binding"):
        assert G[name] == P[name], name

    report = {
        "label": "independent delta check; standard library only; review material",
        "recorded_c22_sha256": hashlib.sha256(old_bytes).hexdigest(),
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
        "retaliation_shape_equals_the_opportunity_attack": True,
        "gift_of_the_depths_equals_rovings_swim_speed": True,
        "recovered_batches_anchored_in_recorded_c22": RECOVERED,
        "every_other_fact_unchanged": True,
        "accepted_siblings_unchanged": sorted("/".join(k) for k in KEPT),
        "unarmed_strike_handling": unarmed,
        "heroic_inspiration_spends_before_after": spends,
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
