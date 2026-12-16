"""CRD Issue 15d -- independent delta check of the native C24 preview.

REVIEW MATERIAL ONLY. Standard library only: it imports no project code and
nothing from ``build_c24_preview.py`` or the candidates. It reads:

* the recorded C23 successor (committed);
* the preview oracle (git-ignored ``preview/``);
* classes.md, character-origins.md and magic-items.md, whose Remarkable
  Athlete, Heroic Warrior, Heroic Rally, Thaumaturge, Magician, Slow Fall,
  Dark One's Blessing, Relentless Endurance and Ring of Feather Falling
  sentences it parses again itself.

    python review-15d-m1/native-c24/delta_check.py

It asserts that the preview is recorded C23 plus exactly C24's 12 printed
facts (eight schema-36 families, Feral Instinct's accepted Initiative
Advantage and an Athletics Advantage on the same roll vocabulary, and the
accepted Reaction cost), and what necessarily moves with them, with every
other fact untouched -- Feral Instinct, Relentless Rage and the Survivor, Order
and Orc siblings included. It writes ``reports/c24-delta.json`` (write-once:
an existing report must be reproduced byte for byte).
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
C23 = (
    REPO
    / "src/afterworlds/ingestion/mechanical/oracles"
    / "srd-5-2-1-corpus-8781d4e0-a3b-c23.json"
)
PREVIEW = HERE / "preview/srd-5-2-1-corpus-8781d4e0-a3b-c24-PREVIEW.json"
SRC = REPO / "docs/sources/community/dnd-5e-srd-markdown"
REPORT = HERE / "reports/c24-delta.json"
BATCHES = {"character-origins-feats", "classes", "magic-items"}
ATH = ("classes.fighter.champion.remarkable_athlete", "remarkable_athlete")
HW = ("classes.fighter.champion.heroic_warrior", "heroic_warrior")
RALLY = ("classes.fighter.champion.survivor", "heroic_rally")
THAUM = ("classes.cleric.divine_order", "thaumaturge")
MAGI = ("classes.druid.primal_order", "magician")
FALL = ("classes.monk.slow_fall", "slow_fall")
DOB = ("classes.warlock.fiend_patron.dark_ones_blessing", "dark_ones_blessing")
ORC = ("character_origins.orc", "relentless_endurance")
RING = ("magic_items.ring_of_feather_falling", "ring_of_feather_falling")
FERAL = ("classes.barbarian.feral_instinct", "feral_instinct")
#: Already mixed in C23 (their progression entries); they gain their facts.
ALREADY_MIXED = {ATH, HW, DOB}
#: Accepted siblings that must not move.
KEPT = [
    FERAL,
    ("classes.barbarian.relentless_rage", "relentless_rage"),
    ("classes.fighter.champion.improved_critical", "improved_critical"),
    ("classes.fighter.champion.survivor", "defy_death"),
    ("classes.fighter.champion.survivor", "survivor"),
    ("classes.cleric.divine_order", "protector"),
    ("classes.druid.primal_order", "warden"),
    ("character_origins.orc", "adrenaline_rush"),
    ("character_origins.orc", "speed"),
]
SOURCES = ("character-origins.md", "classes.md", "magic-items.md")
OLD = {
    "version": "5d-representation-schema-35",
    "hash": "be0a9e577e75b53d0c02d6d632650bac5826975c54aaf83e30b3703e678a5787",  # pragma: allowlist secret  # noqa: E501
}
NEW = {
    "version": "5d-representation-schema-36",
    "hash": "4b00310536cf2a3d965e241577764e63f8b59e00457d4e2ba9375d49b4c57952",  # pragma: allowlist secret  # noqa: E501
}
NEW_FAMILIES = {
    "ability_check_bonus",
    "fall_damage_reduction",
    "heroic_inspiration_turn_gain",
    "kill_temporary_hit_points",
    "slowed_descent",
    "turn_start_hit_point_regain",
    "uses_until_rest",
    "zero_hit_point_alternative",
}
REUSED = ("action_economy", "advantage")
#: Fields a re-issued acceptance row of a touched batch may differ in.
EVIDENCE = {
    "batches": {"rule", "proposal_identity"},
    "records": {"reviewer", "accepted_at"},
    "review_unit_records": {"reviewer", "accepted_at"},
    "schema_anchors": {"proposal_identity", "schema_version", "schema_hash"},
}
TIMES = {"five": 5}
ONCE = {"Once": 1}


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
    """(record, component) -> the facts the SRD prints for C24, re-parsed."""
    co = (SRC / "character-origins.md").read_text(encoding="utf-8")
    cl = (SRC / "classes.md").read_text(encoding="utf-8")
    out: dict[tuple[str, str], list[dict[str, Any]]] = {}
    ability, skill = one(
        r"you have Advantage on Initiative rolls and (\w+) \((\w+)\) checks\.",
        section(cl, "#### Level 3: Remarkable Athlete"),
    )
    out[ATH] = [
        {
            "family": "advantage",
            "roll": {"ability": None, "actor": "subject", "context": "initiative"},
            "state": "advantage",
        },
        {
            "family": "advantage",
            "roll": {
                "ability": snake(ability),
                "actor": "subject",
                "context": "ability_check",
                "skill": snake(skill),
            },
            "state": "advantage",
        },
    ]
    (during,) = one(
        r"(During combat), you can give yourself Heroic Inspiration whenever you "
        r"start your turn without it\.",
        section(cl, "#### Level 10: Heroic Warrior"),
    )
    out[HW] = [
        {"family": "heroic_inspiration_turn_gain", "during_combat": bool(during)}
    ]
    base, mod, least = one(
        r"_Heroic Rally\._ At the start of each of your turns, you regain Hit Points "
        r"equal to (\d+) plus your (\w+) modifier if you are Bloodied and have at "
        r"least (\d+) Hit Point\.",
        section(cl, "#### Level 18: Survivor"),
    )
    out[RALLY] = [
        {
            "family": "turn_start_hit_point_regain",
            "base": int(base),
            "adds_modifier": snake(mod),
            "while_bloodied": True,
            "minimum_hit_points": int(least),
        }
    ]
    for key, option, heading in (
        (THAUM, "Thaumaturge", "#### Level 1: Divine Order"),
        (MAGI, "Magician", "#### Level 1: Primal Order"),
    ):
        ability, a, b, mod, least = one(
            rf"_{option}\._ You know one extra cantrip from the \w+ spell list\. In "
            r"addition, your mystical connection to [\w ]+ gives you a bonus to your "
            r"(\w+) \((\w+) or (\w+)\) checks\. The bonus equals your (\w+) modifier "
            r"\(minimum (?:bonus )?of \+(\d+)\)\.",
            section(cl, heading),
        )
        out[key] = [
            {
                "family": "ability_check_bonus",
                "ability": snake(ability),
                "skills": [snake(a), snake(b)],
                "modifier": snake(mod),
                "minimum": int(least),
            }
        ]
    cost, times, klass = one(
        r"You can take a (Reaction) when you fall to reduce any damage you take from "
        r"the fall by an amount equal to (\w+) times your (\w+) level\.",
        section(cl, "#### Level 4: Slow Fall"),
    )
    out[FALL] = [
        {"family": "action_economy", "cost": snake(cost)},
        {
            "family": "fall_damage_reduction",
            "reduced_by": {
                "class_record_key": f"classes.{snake(klass)}",
                "times": TIMES[times],
            },
        },
    ]
    mod, klass, least, feet = one(
        r"When you reduce an enemy to 0 Hit Points, you gain Temporary Hit Points "
        r"equal to your (\w+) modifier plus your (\w+) level \(minimum of (\d+) "
        r"Temporary Hit Point\)\. You also gain this benefit if someone else reduces "
        r"an enemy within (\d+) feet of you to 0 Hit Points\.",
        section(cl, "#### Level 3: Dark One's Blessing"),
    )
    out[DOB] = [
        {
            "family": "kill_temporary_hit_points",
            "modifier": snake(mod),
            "plus_level": {"class_record_key": f"classes.{snake(klass)}", "times": 1},
            "minimum": int(least),
            "also_others_within_ft": int(feet),
        }
    ]
    hp, once, rest = one(
        r"_Relentless Endurance\._ When you are reduced to 0 Hit Points but not "
        r"killed outright, you can drop to (\d+) Hit Point instead\. (Once) you use "
        r"this trait, you can't do so again until you finish a (Long Rest)\.",
        section(co, "### Orc"),
    )
    out[ORC] = [
        {"family": "zero_hit_point_alternative", "hit_points": int(hp)},
        {
            "family": "uses_until_rest",
            "uses": ONCE[once],
            "regained_on_finishing": [snake(rest)],
        },
    ]
    mi = (SRC / "magic-items.md").read_text(encoding="utf-8")
    (feet,) = one(
        r"When you fall while wearing this ring, you descend (\d+) feet per round "
        r"and take no damage from falling\.",
        section(mi, "#### Ring of Feather Falling"),
    )
    out[RING] = [{"family": "slowed_descent", "feet_per_round": int(feet)}]
    return out


def fact_key(payload: dict[str, Any]) -> str:
    text = json.dumps(
        payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    )
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def every_fact(comp: dict[str, Any]) -> list[dict[str, Any]]:
    return [*comp["facts"], *(f for o in comp["options"] for f in o["facts"])]


def main() -> None:
    for path in (C23, PREVIEW):
        if not path.exists():
            raise SystemExit(f"not found: {path.name} (preview built?)")
    old_bytes, new_bytes = C23.read_bytes(), PREVIEW.read_bytes()
    G, P = json.loads(old_bytes), json.loads(new_bytes)
    want = printed()
    assert sum(map(len, want.values())) == 12
    assert len(want) == 9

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
    # Remarkable Athlete's Initiative Advantage is Feral Instinct's accepted
    # one, fact for fact.
    feral = [f for f in gc[FERAL]["facts"] if f["family"] == "advantage"]
    assert feral == want[ATH][:1], feral
    # Each level multiple names a class record of this release, the feature's own.
    kinds = {r["semantic_key"]: r["kind"] for r in gr["records"]}
    for k in (FALL, DOB):
        for f in want[k]:
            for v in f.values():
                if isinstance(v, dict) and "class_record_key" in v:
                    assert kinds[v["class_record_key"]] == "class", v
                    assert k[0].startswith(v["class_record_key"] + "."), (k, v)

    def family_count(X: dict[tuple[str, str], Any]) -> Counter[str]:
        return Counter(f["family"] for comp in X.values() for f in every_fact(comp))

    gf, pf = family_count(gc), family_count(pc)
    assert all(gf[f] == 0 for f in NEW_FAMILIES), {f: gf[f] for f in NEW_FAMILIES}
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
    # One span per fact: each printed sentence pair sits in one span.
    assert all(len(s) == 1 for s in claimed.values()), claimed
    assert len(pr["provenance"]) == len(gr["provenance"]) + len(added)
    assert len(targets) == 12 and len(added) == 12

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
    assert lift["lift_id"] == "5d-lift-schema-35-to-36"
    assert ga["lifts"][-1]["lift_id"] == "5d-lift-schema-34-to-35", ga["lifts"][-1]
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
    # C23's own simulated rows were replaced by its recording; none remain.
    assert simulated == BATCHES, simulated
    assert b"SIMULATION" not in old_bytes
    for name in ("spans", "reference_resolutions", "release_binding"):
        assert G[name] == P[name], name

    report = {
        "label": "independent delta check; standard library only; review material",
        "recorded_c23_sha256": hashlib.sha256(old_bytes).hexdigest(),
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
        "remarkable_athlete_initiative_equals_feral_instinct": True,
        "level_multiples_name_their_own_class": True,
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
