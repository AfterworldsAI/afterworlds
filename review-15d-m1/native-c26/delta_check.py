"""CRD Issue 15d -- independent delta check of the native C26 preview.

REVIEW MATERIAL ONLY. Standard library only: it imports no project code and
nothing from ``build_c26_preview.py`` or the candidate. It reads:

* the recorded C25 successor (committed);
* the preview oracle (git-ignored ``preview/``);
* feats.md, classes.md and monsters-A-Z.md, whose Fighting Style feats,
  Fighting Style features, Blessed Warrior, Druidic Warrior and Loathsome
  Limbs sentences it parses again itself, by section.

    python review-15d-m1/native-c26/delta_check.py

It asserts that the preview is recorded C25 plus exactly C26's 15 printed
facts (eight schema-38 families), and what necessarily moves with them, with
every other fact untouched -- the Light rule, the X/Day rule, the Troll's
Regeneration, 4/Day and limb turn, the Troll Limb and the classes'
progressions included. It also resolves Two-Weapon Fighting's extra attack to
the Light rule's ``light_extra_attack``, each cantrip option to its feature's
choice, each choice to its progression level and the severed limb to the
Troll Limb creature. It writes ``reports/c26-delta.json`` (write-once: an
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
C25 = (
    REPO
    / "src/afterworlds/ingestion/mechanical/oracles"
    / "srd-5-2-1-corpus-8781d4e0-a3b-c25.json"
)
PREVIEW = HERE / "preview/srd-5-2-1-corpus-8781d4e0-a3b-c26-PREVIEW.json"
SRC = REPO / "docs/sources/community/dnd-5e-srd-markdown"
REPORT = HERE / "reports/c26-delta.json"
BATCHES = {"character-origins-feats", "classes", "monsters"}
FEATS = {
    "archery": "#### Archery",
    "defense": "#### Defense",
    "great_weapon_fighting": "#### Great Weapon Fighting",
    "two_weapon_fighting": "#### Two-Weapon Fighting",
}
FIGHTER = ("classes.fighter.fighting_style", "fighting_style")
PALADIN = ("classes.paladin.fighting_style", "fighting_style")
RANGER = ("classes.ranger.fighting_style", "fighting_style")
CHAMPION = (
    "classes.fighter.champion.additional_fighting_style",
    "additional_fighting_style",
)
BLESSED = ("classes.paladin.fighting_style", "blessed_warrior")
DRUIDIC = ("classes.ranger.fighting_style", "druidic_warrior")
TROLL = ("monsters.troll.troll", "traits")
LIGHT = ("equipment.weapons.light", "light")
LIMB = "monsters.troll.troll_limb"
#: Already mixed in C25; they gain their facts.
ALREADY_MIXED = {CHAMPION, TROLL}
#: The one target whose fact cites two printed paragraphs (two spans).
TWO_SPANS = {FIGHTER}
#: Accepted siblings that must not move.
KEPT = [
    LIGHT,
    ("monsters.parts_of_a_stat_block", "limited_usage"),
    (LIMB, "traits"),
    ("classes.fighter", "progression"),
    ("classes.paladin", "progression"),
    ("classes.ranger", "progression"),
    ("classes.barbarian.rage", "rage"),
]
SOURCES = ("feats.md", "classes.md", "monsters-A-Z.md")
OLD = {
    "version": "5d-representation-schema-37",
    "hash": "10d8d40c70a181687ec4c9b00d59e9b75819c6f3234f5fe3b702489810a793ac",  # pragma: allowlist secret  # noqa: E501
}
NEW = {
    "version": "5d-representation-schema-38",
    "hash": "b919a86fb31928555013ec9f93d635041c6ed35b0e5984fedc35809b9f803f29",  # pragma: allowlist secret  # noqa: E501
}
NEW_FAMILIES = {
    "armored_armor_class_bonus",
    "creature_limb_severance",
    "damage_die_floor",
    "extra_attack_ability_damage",
    "fighting_style_cantrip_option",
    "fighting_style_feat",
    "fighting_style_feat_choice",
    "weapon_attack_roll_bonus",
}
#: Fields a re-issued acceptance row of a touched batch may differ in.
EVIDENCE = {
    "batches": {"rule", "proposal_identity"},
    "records": {"reviewer", "accepted_at"},
    "review_unit_records": {"reviewer", "accepted_at"},
    "schema_anchors": {"proposal_identity", "schema_version", "schema_hash"},
}
WORDS = {"one": 1, "two": 2}


def canon(x: Any) -> str:
    return json.dumps(x, sort_keys=True)


def one(pattern: str, text: str) -> tuple[str, ...]:
    (m,) = re.findall(pattern, text)
    return m if isinstance(m, tuple) else (m,)


def section(text: str, heading: str, after: str = "") -> str:
    start = text.index(heading + "\n", text.index(after) if after else 0)
    end = text.find("\n#", start + len(heading))
    return text[start : end if end > 0 else len(text)]


def ref(key: tuple[str, str]) -> dict[str, str]:
    return {"record_key": key[0], "component_key": key[1]}


def choice(key: tuple[str, str], replaceable: bool) -> dict[str, Any]:
    return {
        "family": "fighting_style_feat_choice",
        "count": 1,
        "gain_levels": {"entitlement_key": key[0]},
        "replaceable_on_class_level_gain": replaceable,
    }


def printed() -> dict[tuple[str, str], list[dict[str, Any]]]:
    """(record, component) -> the facts the SRD prints for C26, re-parsed."""
    ft = (SRC / "feats.md").read_text(encoding="utf-8")
    cl = (SRC / "classes.md").read_text(encoding="utf-8")
    mo = (SRC / "monsters-A-Z.md").read_text(encoding="utf-8")
    out: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for feat, heading in FEATS.items():
        one(
            r"_Fighting Style Feat \(Prerequisite: Fighting Style Feature\)_",
            section(ft, heading, "### Fighting Style Feats"),
        )
        out[(f"feats.{feat}", "category")] = [{"family": "fighting_style_feat"}]
    bonus, kind = one(
        r"You gain a \+(\d) bonus to attack rolls you make with (\w+) weapons\.",
        section(ft, "#### Archery"),
    )
    out[("feats.archery", "archery")] = [
        {
            "family": "weapon_attack_roll_bonus",
            "bonus": int(bonus),
            "range_class": kind.lower(),
        }
    ]
    *worn, bonus = one(
        r"While you're wearing (\w+), (\w+), or (\w+) armor, you gain a \+(\d) bonus "
        r"to Armor Class\.",
        section(ft, "#### Defense"),
    )
    out[("feats.defense", "defense")] = [
        {
            "family": "armored_armor_class_bonus",
            "bonus": int(bonus),
            "while_wearing": [w.lower() for w in worn],
        }
    ]
    kind, low, high, p1, p2 = one(
        r"with a (\w+) weapon that you are holding with two hands, you can treat any "
        r"1 or (\d) on a damage die as a (\d)\. The weapon must have the ([\w-]+) or "
        r"(\w+) property to gain this benefit\.",
        section(ft, "#### Great Weapon Fighting"),
    )
    out[("feats.great_weapon_fighting", "great_weapon_fighting")] = [
        {
            "family": "damage_die_floor",
            "faces_at_most": int(low),
            "treated_as": int(high),
            "range_class": kind.lower(),
            "held_with_two_hands": True,
            "weapon_properties_any_of": [p1.lower().replace("-", "_"), p2.lower()],
            "optional": True,
        }
    ]
    one(
        r"When you make an extra attack as a result of using a weapon that has the "
        r"(Light) property, you can add your ability modifier to the damage of that "
        r"attack if you aren't already adding it to the damage\.",
        section(ft, "#### Two-Weapon Fighting"),
    )
    out[("feats.two_weapon_fighting", "two_weapon_fighting")] = [
        {"family": "extra_attack_ability_damage", "of": ref(LIGHT)}
    ]
    fighter = section(cl, "#### Level 1: Fighting Style", "## Fighter")
    one(r"(gain a Fighting Style feat of your choice)", fighter)
    one(
        r"(you can replace the feat you chose with a different Fighting Style feat)",
        fighter,
    )
    out[FIGHTER] = [choice(FIGHTER, True)]
    one(
        r"(You gain another Fighting Style feat of your choice\.)",
        section(cl, "#### Level 7: Additional Fighting Style"),
    )
    out[CHAMPION] = [choice(CHAMPION, False)]
    for key, option, cls, listed in (
        (PALADIN, BLESSED, "Paladin", "Cleric"),
        (RANGER, DRUIDIC, "Ranger", "Druid"),
    ):
        text = section(cl, "#### Level 2: Fighting Style", f"## {cls}")
        one(
            r"(Instead of choosing one of those feats, you can choose the option "
            r"below)",
            text,
        )
        out[key] = [choice(key, False)]
        n, ability = one(
            rf"You learn (\w+) {listed} cantrips of your choice .*? The chosen "
            rf"cantrips count as {cls} spells for you, and (\w+) is your "
            rf"spellcasting ability for them\. Whenever you gain a {cls} level, you "
            rf"can replace one of these cantrips with another {listed} cantrip\.",
            text,
        )
        out[option] = [
            {
                "family": "fighting_style_cantrip_option",
                "instead_of": ref(key),
                "cantrips": WORDS[n],
                "spell_list_of": f"classes.{listed.lower()}",
                "counts_as_spells_of": f"classes.{cls.lower()}",
                "spellcasting_ability": ability.lower(),
                "replace_one_on_class_level_gain": True,
            }
        ]
    troll = section(mo, "#### Traits", "### Troll\n")
    entry, damage, kind, limbs, exhaustion = one(
        r"\*\*_(Loathsome Limbs) \(4/Day\)\._\*\* If the troll ends any turn Bloodied "
        r"and took (\d+)\+ (\w+) damage during that turn, (one) of the troll's limbs "
        r"is severed, falls into the troll's space, and becomes a \*\*Troll Limb\*\*\. "
        r"The limb acts immediately after the troll's turn\. The troll has (\d) "
        r"Exhaustion level for each missing limb, and it grows replacement limbs the "
        r"next time it regains Hit Points\.",
        troll,
    )
    out[TROLL] = [
        {
            "family": "creature_limb_severance",
            "entry": entry,
            "section": "trait",
            "at": "end_of_turn",
            "on_any_turn": True,
            "requires_bloodied": True,
            "damage_type": kind.lower(),
            "minimum_damage_during_turn": int(damage),
            "limbs_per_trigger": WORDS[limbs],
            "becomes": LIMB,
            "placed_in_source_space": True,
            "exhaustion_levels_per_missing_limb": int(exhaustion),
            "regrows_on_next_hit_point_regain": True,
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
    for path in (C25, PREVIEW):
        if not path.exists():
            raise SystemExit(f"not found: {path.name} (preview built?)")
    old_bytes, new_bytes = C25.read_bytes(), PREVIEW.read_bytes()
    G, P = json.loads(old_bytes), json.loads(new_bytes)
    want = printed()
    assert sum(map(len, want.values())) == 15
    assert len(want) == 15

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
            assert before["facts"], k
        else:
            assert (before["handling"], after["handling"]) == ("prose_bound", "mixed")
            assert not before["facts"] and not before["options"], k
            handling["/".join(k)] = ["prose_bound", "mixed"]
        assert before["applies_when"] is None and after["applies_when"] is None, k
        assert before["irreducibility_reason_code"] is None, k
        ignore = {"facts": 0, "handling": 0, "applies_when": 0}
        assert {**before, **ignore} == {**after, **ignore}, k
    for k in KEPT:
        assert pc[k] == gc[k], k
    kinds = {r["semantic_key"]: r["kind"] for r in gr["records"]}
    # Two-Weapon Fighting names the accepted Light rule's extra attack.
    assert [f["family"] for f in gc[LIGHT]["facts"]] == ["light_extra_attack"]
    # Each option is instead of its own record's choice; its classes are classes.
    for option, key in ((BLESSED, PALADIN), (DRUIDIC, RANGER)):
        (f,) = want[option]
        assert (f["instead_of"]["record_key"], f["instead_of"]["component_key"]) == key
        assert option[0] == key[0]
        assert kinds[f["spell_list_of"]] == kinds[f["counts_as_spells_of"]] == "class"
    # Each choice gains at its accepted progression level.
    levels = {
        f["entitlement_key"]: f["level"]
        for comp in gc.values()
        for f in comp["facts"]
        if f["family"] == "progression_entry"
    }
    gained = {
        k: levels[want[k][0]["gain_levels"]["entitlement_key"]]
        for k in (FIGHTER, PALADIN, RANGER, CHAMPION)
    }
    assert gained == {FIGHTER: 1, PALADIN: 2, RANGER: 2, CHAMPION: 7}, gained
    # The Troll's uses and the limb's turn stay accepted; the limb is a creature.
    usage = [f for f in gc[TROLL]["facts"] if f["family"] == "creature_entry_usage"]
    assert [(u["entry"], u["section"], u["kind"], u["uses"]) for u in usage] == [
        ("Loathsome Limbs", "trait", "per_day", 4)
    ], usage
    assert kinds[LIMB] == "creature" and kinds[TROLL[0]] == "creature"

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
    # One span per fact, but the Fighter's two printed paragraphs.
    assert all(
        len(s) == (2 if targets[t][0] in TWO_SPANS else 1) for t, s in claimed.items()
    ), claimed
    assert len(pr["provenance"]) == len(gr["provenance"]) + len(added)
    assert len(targets) == 15 and len(added) == 16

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
    assert lift["lift_id"] == "5d-lift-schema-37-to-38"
    assert ga["lifts"][-1]["lift_id"] == "5d-lift-schema-36-to-37", ga["lifts"][-1]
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
    # C25's own simulated rows were replaced by its recording; none remain.
    assert simulated == BATCHES, simulated
    assert b"SIMULATION" not in old_bytes
    for name in ("spans", "reference_resolutions", "release_binding"):
        assert G[name] == P[name], name

    report = {
        "label": "independent delta check; standard library only; review material",
        "recorded_c25_sha256": hashlib.sha256(old_bytes).hexdigest(),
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
        "twf_names_the_light_rules_extra_attack": True,
        "options_are_instead_of_their_own_features_choice": True,
        "choices_gain_at_progression_levels": {
            "/".join(k): v for k, v in gained.items()
        },
        "troll_uses_stay_the_accepted_4_per_day": True,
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
