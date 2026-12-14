"""CRD Issue 15d -- independent delta check of the native C22 preview.

REVIEW MATERIAL ONLY. Standard library only: it imports no project code and
nothing from ``build_c22_preview.py`` or the candidates. It reads:

* the recorded C21 successor (committed);
* the preview oracle (git-ignored ``preview/``);
* character-origins.md, classes.md and feats.md, whose Speed, Resistance,
  Armor Class and Poisoned-save sentences and tables it parses again itself.

    python review-15d-m1/native-c22/delta_check.py

It asserts that the preview is recorded C21 plus exactly C22's 55 printed facts
(four schema-34 families and two of the accepted ``unarmored_armor_class``),
and what necessarily moves with them, with every other fact untouched. It
writes ``reports/c22-delta.json`` (write-once: an existing report must be
reproduced byte for byte).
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
C21 = (
    REPO
    / "src/afterworlds/ingestion/mechanical/oracles"
    / "srd-5-2-1-corpus-8781d4e0-a3b-c21.json"
)
PREVIEW = HERE / "preview/srd-5-2-1-corpus-8781d4e0-a3b-c22-PREVIEW.json"
SRC = REPO / "docs/sources/community/dnd-5e-srd-markdown"
REPORT = HERE / "reports/c22-delta.json"
BATCHES = {"character-origins-feats", "classes"}
ORIGINS, CLASSES = "character_origins", "classes"
#: Already mixed in C21; each gains its facts beside what it holds.
ALREADY_MIXED = {
    (f"{CLASSES}.druid.circle_of_the_land.natures_ward", "natures_ward"),
    (f"{CLASSES}.sorcerer.draconic_sorcery.draconic_resilience", "draconic_resilience"),
    (f"{CLASSES}.sorcerer.draconic_sorcery.elemental_affinity", "elemental_affinity"),
    (f"{CLASSES}.warlock.fiend_patron.fiendish_resilience", "fiendish_resilience"),
}
SOURCES = ("character-origins.md", "classes.md", "feats.md")
OLD = {
    "version": "5d-representation-schema-33",
    "hash": "e0e41bb70441bcadbe8b634918638bff563a1623809997cd1a81f734bf8a8024",  # pragma: allowlist secret  # noqa: E501
}
NEW = {
    "version": "5d-representation-schema-34",
    "hash": "296300d2ac47752448b9dbc38f0da10b26300a1c47f162faf208cae14857aa5d",  # pragma: allowlist secret  # noqa: E501
}
NEW_FAMILIES = {
    "speed_grant",
    "speed_increase",
    "damage_response_grant",
    "condition_save_advantage",
}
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


#: Every SRD damage type, in the order the representation lists them (a hand
#: copy; Fiendish Resilience grants each but Force).
DAMAGE_TYPES = (
    "acid",
    "bludgeoning",
    "cold",
    "fire",
    "force",
    "lightning",
    "necrotic",
    "piercing",
    "poison",
    "psychic",
    "radiant",
    "slashing",
    "thunder",
)


def cells(html: str) -> list[list[str]]:
    """The rows of every table in *html*, as lists of cell text."""
    return [
        [c.strip() for c in re.findall(r"<t[dh]>(.*?)</t[dh]>", row, re.S)]
        for row in re.findall(r"<tr>(.*?)</tr>", html, re.S)
    ]


def block(text: str, start: str, end: str) -> str:
    a = text.index(start)
    return text[a : text.index(end, a)]


def chosen(record: str, component: str, option: str) -> dict[str, Any]:
    return {
        "choice": {"record_key": record, "component_key": component},
        "option": option,
    }


def speed(mode: str, feet: int | None, by: dict[str, Any] | None = None) -> Any:
    return {
        "family": "speed_grant",
        "mode": mode,
        "feet": feet,
        "equal_to_speed": feet is None,
        "chosen": by,
    }


def increase(feet: Any, column: list[Any], armor: list[str], shield: bool) -> Any:
    return {
        "family": "speed_increase",
        "feet": feet,
        "feet_by_level": column,
        "not_wearing": armor,
        "not_wielding_shield": shield,
    }


def grant(damage: str | None, **over: Any) -> dict[str, Any]:
    return {
        "family": "damage_response_grant",
        "response": "resistance",
        "scope": "specific" if damage else "all",
        "damage_type": damage,
        "except_types": [],
        "authority": "standing",
        "while_in": [],
        "chosen": None,
        "selected_after": [],
        **over,
    }


def unarmored(mods: list[str], shield: bool) -> dict[str, Any]:
    return {
        "family": "unarmored_armor_class",
        "base": 10,
        "adds_modifiers": mods,
        "shield_allowed": shield,
    }


def printed() -> dict[tuple[str, str], list[dict[str, Any]]]:
    """(record, component) -> the facts the SRD prints for C22, re-parsed."""
    co = (SRC / "character-origins.md").read_text(encoding="utf-8")
    cl = (SRC / "classes.md").read_text(encoding="utf-8")
    ft = (SRC / "feats.md").read_text(encoding="utf-8")
    out: dict[tuple[str, str], list[dict[str, Any]]] = {}
    heading = None
    for line in co.splitlines():
        if line.startswith("#### "):
            heading = line[5:].strip().lower()
        m = re.fullmatch(r"\*\*Speed:\*\* (\d+) feet", line)
        if m:
            out[(f"{ORIGINS}.{heading}", "speed")] = [speed("walk", int(m[1]))]
    assert len(out) == 9, sorted(out)
    elf = f"{ORIGINS}.elf"
    (wood,) = [r for r in cells(co) if r[:1] == ["Wood Elf"]]
    feet = int(one(r"^Your Speed increases to (\d+) feet\.", wood[1])[0])
    out[(elf, "elven_lineage")] = [
        speed("walk", feet, chosen(elf, "elven_lineage", "wood_elf"))
    ]
    damage, condition = one(
        r"_Dwarven Resilience\._ You have Resistance to (\w+) damage\. You also have "
        r"Advantage on saving throws you make to avoid or end the (\w+) condition\.",
        co,
    )
    out[(f"{ORIGINS}.dwarf", "dwarven_resilience")] = [
        grant(damage.lower()),
        {
            "family": "condition_save_advantage",
            "state": "advantage",
            "condition": condition.lower(),
        },
    ]
    db = f"{ORIGINS}.dragonborn"
    assert "You have Resistance to the damage type determined by your Draconic " in co
    ancestors = block(co, "Draconic Ancestors", "</table>")
    pairs = [
        (r[i].lower(), r[i + 1].lower())
        for r in cells(ancestors)
        if len(r) == 4 and r[1].lower() in DAMAGE_TYPES
        for i in (0, 2)
    ]
    assert len(pairs) == 10, pairs
    out[(db, "damage_resistance")] = [
        grant(t, chosen=chosen(db, "draconic_ancestry", c)) for c, t in pairs
    ]
    tf = f"{ORIGINS}.tiefling"
    legacies = [
        (r[0].lower(), one(r"^You have Resistance to (\w+) damage\.", r[1])[0])
        for r in cells(block(co, "Fiendish Legacies", "</table>"))
        if r and r[0] in ("Abyssal", "Chthonic", "Infernal")
    ]
    assert len(legacies) == 3, legacies
    out[(tf, "fiendish_legacy")] = [
        grant(t.lower(), chosen=chosen(tf, "fiendish_legacy", lg)) for lg, t in legacies
    ]
    a, b, x, y = one(
        r"_Shadowy Form\._ While within (Dim Light) or (Darkness), you have "
        r"Resistance to all damage except (\w+) and (\w+)\.",
        ft,
    )
    out[("feats.boon_of_the_night_spirit", "shadowy_form")] = [
        grant(
            None,
            except_types=sorted([x.lower(), y.lower()]),
            authority="conditional",
            while_in=[a.lower().replace(" ", "_"), b.lower()],
        )
    ]
    fast = section(cl, "#### Level 5: Fast Movement")
    (feet,) = one(
        r"Your speed increases by (\d+) feet while you aren't wearing Heavy armor\.",
        fast,
    )
    out[("classes.barbarian.fast_movement", "fast_movement")] = [
        increase(int(feet), [], ["heavy"], False)
    ]
    monk = block(cl, "**Monk Features**", "</table>")
    table = cells(monk)
    col = table[0].index("Unarmored Movement")
    column = [
        {"level": int(r[0]), "bonus": int(one(r"^\+(\d+) ft\.$", r[col])[0])}
        for r in table[1:]
        if r[col] not in ("—", "-")
    ]
    assert "Your speed increases by 10 feet while you aren't wearing armor or " in cl
    out[("classes.monk.unarmored_movement", "unarmored_movement")] = [
        increase(None, column, ["light", "medium", "heavy"], True)
    ]
    assert (
        "While you aren't wearing armor or wielding a Shield, your base Armor Class "
        "equals 10 plus your Dexterity and Wisdom modifiers." in cl
    )
    out[("classes.monk.unarmored_defense", "unarmored_defense")] = [
        unarmored(["dexterity", "wisdom"], False)
    ]
    (feet,) = one(
        r"Your Speed increases by (\d+) feet while you aren't wearing Heavy armor\. "
        r"You also have a Climb Speed and a Swim Speed equal to your Speed\.",
        cl,
    )
    out[("classes.ranger.roving", "roving")] = [
        increase(int(feet), [], ["heavy"], False),
        speed("climb", None),
        speed("swim", None),
    ]
    assert "_Climber._ You gain a Climb Speed equal to your Speed." in cl
    out[("classes.rogue.thief.second_story_work", "climber")] = [speed("climb", None)]
    sorc = f"{CLASSES}.sorcerer.draconic_sorcery"
    assert (
        "While you aren't wearing armor, your base Armor Class equals 10 plus your "
        "Dexterity and Charisma modifiers." in cl
    )
    out[(f"{sorc}.draconic_resilience", "draconic_resilience")] = [
        unarmored(["dexterity", "charisma"], True)
    ]
    types = one(
        r"Choose one of those types: (\w+), (\w+), (\w+), (\w+), or (\w+)\.", cl
    )
    assert "You have Resistance to that damage type, and when you cast a spell" in cl
    ea = (f"{sorc}.elemental_affinity", "elemental_affinity")
    out[ea] = [grant(t.lower(), chosen=chosen(*ea, t.lower())) for t in types]
    fr = ("classes.warlock.fiend_patron.fiendish_resilience", "fiendish_resilience")
    (excluded,) = one(
        r"Choose one damage type, other than (\w+), whenever you finish a Short or "
        r"Long Rest\. You have Resistance to that damage type",
        cl,
    )
    out[fr] = [
        grant(
            t,
            authority="rest_selected",
            chosen=chosen(*fr, t),
            selected_after=["short_rest", "long_rest"],
        )
        for t in DAMAGE_TYPES
        if t != excluded.lower()
    ]
    land = f"{CLASSES}.druid.circle_of_the_land"
    assert (
        "you have Resistance to a damage type associated with your current land" in cl
    )
    ward = [
        (r[i].lower(), r[i + 1].lower())
        for r in cells(block(cl, "**Nature's Ward**", "</table>"))
        if len(r) == 4 and r[1].lower() in DAMAGE_TYPES
        for i in (0, 2)
    ]
    assert len(ward) == 4, ward
    spells = (f"{land}.circle_of_the_land_spells", "circle_of_the_land_spells")
    out[(f"{land}.natures_ward", "natures_ward")] = [
        grant(
            t,
            authority="rest_selected",
            chosen=chosen(*spells, terrain),
            selected_after=["long_rest"],
        )
        for terrain, t in ward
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
    for path in (C21, PREVIEW):
        if not path.exists():
            raise SystemExit(f"not found: {path.name} (preview built?)")
    old_bytes, new_bytes = C21.read_bytes(), PREVIEW.read_bytes()
    G, P = json.loads(old_bytes), json.loads(new_bytes)
    want = printed()
    assert sum(map(len, want.values())) == 55
    assert len(want) == 23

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

    applies: dict[tuple[str, str], Any] = {}

    handling = {}
    for k in sorted(changed):
        before, after = gc[k], pc[k]
        assert sorted(map(canon, after["facts"])) == sorted(
            map(canon, [*before["facts"], *want[k]])
        ), k
        if k in ALREADY_MIXED:
            assert before["handling"] == after["handling"] == "mixed", k
            assert before["facts"] and not {f["family"] for f in before["facts"]} & {
                f["family"] for f in want[k]
            }, k
        else:
            assert (before["handling"], after["handling"]) == ("prose_bound", "mixed")
            assert not before["facts"] and not before["options"], k
            handling["/".join(k)] = ["prose_bound", "mixed"]
        assert before["applies_when"] is None, k
        assert after["applies_when"] == applies.get(k), (k, after["applies_when"])
        ignore = {"facts": 0, "handling": 0, "applies_when": 0}
        assert {**before, **ignore} == {**after, **ignore}, k
    # Rage's held Resistance stays damage_response, untouched; the accepted
    # Barbarian Unarmored Defense and the Draconic Ancestry choice likewise.
    kept = [
        ("classes.barbarian.rage", "damage_resistance"),
        ("classes.barbarian.unarmored_defense", "unarmored_defense"),
        (f"{ORIGINS}.dragonborn", "draconic_ancestry"),
    ]
    for k in kept:
        assert pc[k] == gc[k], k
    assert {f["family"] for f in gc[kept[0]]["facts"]} == {"damage_response"}

    def family_count(X: dict[tuple[str, str], Any]) -> Counter[str]:
        return Counter(f["family"] for comp in X.values() for f in every_fact(comp))

    gf, pf = family_count(gc), family_count(pc)
    assert all(gf[f] == 0 for f in NEW_FAMILIES), {f: gf[f] for f in NEW_FAMILIES}
    assert gf["unarmored_armor_class"] > 0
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
    assert all(1 <= len(s) <= 2 for s in claimed.values()), claimed
    assert len(pr["provenance"]) == len(gr["provenance"]) + len(added)
    assert len(added) == sum(map(len, claimed.values())) > len(targets)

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
    assert lift["lift_id"] == "5d-lift-schema-33-to-34"
    assert ga["lifts"][-1]["lift_id"] == "5d-lift-schema-32-to-33", ga["lifts"][-1]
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
    # C21's own simulated rows were replaced by its recording; none remain.
    assert simulated == BATCHES, simulated
    assert b"SIMULATION" not in old_bytes
    for name in ("spans", "reference_resolutions", "release_binding"):
        assert G[name] == P[name], name

    report = {
        "label": "independent delta check; standard library only; review material",
        "recorded_c21_sha256": hashlib.sha256(old_bytes).hexdigest(),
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
        "every_other_fact_unchanged": True,
        "unarmored_armor_class_before_after": [
            gf["unarmored_armor_class"],
            pf["unarmored_armor_class"],
        ],
        "new_family_facts_after": {f: pf[f] for f in sorted(NEW_FAMILIES)},
        "rage_resistance_and_accepted_siblings_unchanged": True,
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
