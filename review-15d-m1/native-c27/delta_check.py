"""CRD Issue 15d -- independent delta check of the native C27 preview.

REVIEW MATERIAL ONLY. Standard library only: it imports no project code and
nothing from ``build_c27_preview.py`` or the candidate. It reads:

* the recorded C26 successor (committed);
* the preview oracle (git-ignored ``preview/``);
* monsters-A-Z.md, whose Parry, Burst of Ingenuity and Reactive entries it
  parses again itself, by stat block and section.

    python review-15d-m1/native-c27/delta_check.py

It asserts that the preview is recorded C26 plus exactly C27's 9 printed facts
(three schema-39 families), and what necessarily moves with them, with every
other fact untouched -- the X/Day rule, the Sphinx's accepted 2/Day, the
marilith's Magic Resistance, the general Reaction rule and the Hydra's traits
included. It writes ``reports/c27-delta.json`` (write-once: an existing report
must be reproduced byte for byte).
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
C26 = (
    REPO
    / "src/afterworlds/ingestion/mechanical/oracles"
    / "srd-5-2-1-corpus-8781d4e0-a3b-c26.json"
)
PREVIEW = HERE / "preview/srd-5-2-1-corpus-8781d4e0-a3b-c27-PREVIEW.json"
SRC = REPO / "docs/sources/community/dnd-5e-srd-markdown"
REPORT = HERE / "reports/c27-delta.json"
BATCHES = {"monsters"}
#: Stat block heading -> record key, for the seven pure Parry entries.
PARRY = {
    "### Bandit Captain": "monsters.bandits.bandit_captain",
    "### Erinyes": "monsters.erinyes.erinyes",
    "### Gladiator": "monsters.gladiator.gladiator",
    "### Knight": "monsters.knight.knight",
    "### Marilith": "monsters.marilith.marilith",
    "### Noble": "monsters.noble.noble",
    "### Veteran Warrior": "monsters.warriors.veteran_warrior",
}
SPHINX = ("monsters.sphinxes.sphinx_of_wonder", "reactions")
REACTIVE = ("monsters.marilith.marilith", "traits")
#: Already mixed in C26; they gain their facts.
ALREADY_MIXED = {SPHINX, REACTIVE}
#: Accepted siblings that must not move.
KEPT = [
    ("monsters.parts_of_a_stat_block", "limited_usage"),
    ("glossary.reaction", "reaction"),
    ("monsters.hydra.hydra", "traits"),
    ("classes.barbarian.rage", "rage"),
    ("play.damage_and_healing", "monster_death"),
]
SOURCES = ("monsters-A-Z.md",)
OLD = {
    "version": "5d-representation-schema-38",
    "hash": "b919a86fb31928555013ec9f93d635041c6ed35b0e5984fedc35809b9f803f29",  # pragma: allowlist secret  # noqa: E501
}
NEW = {
    "version": "5d-representation-schema-39",
    "hash": "439ea11180c3d63339a87cb67236e763e1d623749315a20883a1aa5854e70171",  # pragma: allowlist secret  # noqa: E501
}
NEW_FAMILIES = {
    "creature_hit_armor_class_reaction",
    "creature_reaction_allowance",
    "creature_roll_bonus_reaction",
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


def blocks(text: str) -> dict[str, dict[str, str]]:
    """Stat block heading -> its ``#### `` section heading -> section text."""
    out: dict[str, dict[str, str]] = {}
    block = section = ""
    for line in text.splitlines():
        if line.startswith("### "):
            block, section = line, ""
            out.setdefault(block, {})
        elif line.startswith("#### ") and block:
            section = line[5:]
            out[block][section] = ""
        elif line.startswith("#"):
            block = section = ""
        elif block and section:
            out[block][section] += line + "\n"
    return out


def one(pattern: str, text: str) -> tuple[str, ...]:
    (m,) = re.findall(pattern, text, flags=re.M)
    return m if isinstance(m, tuple) else (m,)


def printed() -> dict[tuple[str, str], list[dict[str, Any]]]:
    """(record, component) -> the facts the SRD prints for C27, re-parsed."""
    mo = (SRC / "monsters-A-Z.md").read_text(encoding="utf-8")
    assert mo.count("Parry") == 7
    by = blocks(mo)
    out: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for heading, record in PARRY.items():
        entry, who, kind, holding, bonus = one(
            r"^\*\*_(Parry)\._\*\* _Trigger:_ The (\w+) is hit by a (\w+) attack roll "
            r"while (holding a weapon)\. _Response:_ The \w+ adds (\d+) to its AC "
            r"against that attack, possibly causing it to miss\.$",
            by[heading]["Reactions"],
        )
        out[(record, "reactions")] = [
            {
                "family": "creature_hit_armor_class_reaction",
                "entry": entry,
                "section": "reaction",
                "range_class": kind,
                "requires_holding_weapon": bool(holding),
                "armor_class_bonus": int(bonus),
            }
        ]
    entry, feet, r1, r2, bonus = one(
        r"^\*\*_(Burst of Ingenuity) \(2/Day\)\._\*\* _Trigger:_ The sphinx or "
        r"another creature within (\d+) feet makes an (\w+ \w+) or a (\w+ \w+)\. "
        r"_Response:_ The sphinx adds (\d+) to the roll\.$",
        by["### Sphinx of Wonder"]["Reactions"],
    )
    out[SPHINX] = [
        {
            "family": "creature_roll_bonus_reaction",
            "entry": entry,
            "section": "reaction",
            "rolls": [r1.replace(" ", "_"), r2.replace(" ", "_")],
            "also_others_within_ft": int(feet),
            "bonus": int(bonus),
        }
    ]
    entry, count = one(
        r"^\*\*_(Reactive)\._\*\* The marilith can take (one) Reaction on every turn "
        r"of combat\.$",
        by["### Marilith"]["Traits"],
    )
    out[REACTIVE] = [
        {
            "family": "creature_reaction_allowance",
            "entry": entry,
            "section": "trait",
            "reactions_per_turn": {"one": 1}[count],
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
    for path in (C26, PREVIEW):
        if not path.exists():
            raise SystemExit(f"not found: {path.name} (preview built?)")
    old_bytes, new_bytes = C26.read_bytes(), PREVIEW.read_bytes()
    G, P = json.loads(old_bytes), json.loads(new_bytes)
    want = printed()
    assert sum(map(len, want.values())) == 9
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
            assert before["facts"], k
        else:
            assert (before["handling"], after["handling"]) == ("prose_bound", "mixed")
            assert not before["facts"] and not before["options"], k
            handling["/".join(k)] = ["prose_bound", "mixed"]
        assert before["applies_when"] is None and after["applies_when"] is None, k
        assert before["irreducibility_reason_code"] is None, k
        ignore = {"facts": 0, "handling": 0, "applies_when": 0}
        assert {**before, **ignore} == {**after, **ignore}, k
    assert len(handling) == 7
    for k in KEPT:
        assert pc[k] == gc[k], k
    kinds = {r["semantic_key"]: r["kind"] for r in gr["records"]}
    assert all(kinds[k[0]] == "creature" for k in want)
    # The Sphinx's uses stay the accepted 2/Day; no C27 fact restates them.
    usage = [f for f in gc[SPHINX]["facts"] if f["family"] == "creature_entry_usage"]
    assert [(u["entry"], u["section"], u["kind"], u["uses"]) for u in usage] == [
        ("Burst of Ingenuity", "reaction", "per_day", 2)
    ], usage
    assert pc[SPHINX]["facts"].count(usage[0]) == 1
    # The marilith's traits keep Magic Resistance beside Reactive.
    assert [f["family"] for f in gc[REACTIVE]["facts"]] == ["creature_roll_modifier"]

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
    # One span per fact: each entry is one printed paragraph.
    assert all(len(s) == 1 for s in claimed.values()), claimed
    assert len(pr["provenance"]) == len(gr["provenance"]) + len(added)
    assert len(targets) == 9 and len(added) == 9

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
    assert lift["lift_id"] == "5d-lift-schema-38-to-39"
    assert ga["lifts"][-1]["lift_id"] == "5d-lift-schema-37-to-38", ga["lifts"][-1]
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
    # C26's own simulated rows were replaced by its recording; none remain.
    assert simulated == BATCHES, simulated
    assert b"SIMULATION" not in old_bytes
    for name in ("spans", "reference_resolutions", "release_binding"):
        assert G[name] == P[name], name

    report = {
        "label": "independent delta check; standard library only; review material",
        "recorded_c26_sha256": hashlib.sha256(old_bytes).hexdigest(),
        "preview_sha256": hashlib.sha256(new_bytes).hexdigest(),
        "sources_sha256": {
            n: hashlib.sha256((SRC / n).read_bytes()).hexdigest() for n in SOURCES
        },
        "top_level_keys_differing": differing,
        "schema": [OLD, NEW],
        "components_changed": sorted("/".join(k) for k in changed),
        "facts_added_equal_the_printed_entries": {
            "/".join(k): want[k] for k in sorted(want)
        },
        "handling_changes": handling,
        "facts_added_to_mixed": sorted("/".join(k) for k in ALREADY_MIXED),
        "sphinx_uses_stay_the_accepted_2_per_day": True,
        "marilith_magic_resistance_unchanged": True,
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
