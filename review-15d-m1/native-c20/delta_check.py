"""CRD Issue 15d -- independent delta check of the native C20 preview.

REVIEW MATERIAL ONLY. Standard library only: it imports no project code and
nothing from ``build_c20_preview.py`` or the candidates. It reads:

* the recorded C19 successor (committed);
* the preview oracle (git-ignored ``preview/``);
* classes.md and playing-the-game.md, whose Feral Instinct, Relentless Rage,
  Persistent Rage and Healing sentences it parses again for itself.

    python review-15d-m1/native-c20/delta_check.py

It asserts that the preview is recorded C19 plus exactly C20's six printed
facts (five of new families, Feral Instinct's of the accepted ``advantage``),
and what necessarily moves with them, with every other fact untouched.
It writes ``reports/c20-delta.json`` (write-once: an existing report must be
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
C19 = (
    REPO
    / "src/afterworlds/ingestion/mechanical/oracles"
    / "srd-5-2-1-corpus-8781d4e0-a3b-c19.json"
)
PREVIEW = HERE / "preview/srd-5-2-1-corpus-8781d4e0-a3b-c20-PREVIEW.json"
SRC = REPO / "docs/sources/community/dnd-5e-srd-markdown"
REPORT = HERE / "reports/c20-delta.json"
BATCHES = {"combat-damage-breaking", "classes"}
RAGE = "classes.barbarian.rage"
RELENTLESS = ("classes.barbarian.relentless_rage", "relentless_rage")
PERSISTENT = ("classes.barbarian.persistent_rage", "persistent_rage")
CEILING = ("play.damage_and_healing", "receiving_healing")
FERAL = ("classes.barbarian.feral_instinct", "feral_instinct")
SOURCES = ("classes.md", "playing-the-game.md")
OLD = {
    "version": "5d-representation-schema-31",
    "hash": "a7a29f4e1f8e55453fd4cf2cc365adcfb5d027ffe39f6a392754f5443e33234c",  # pragma: allowlist secret  # noqa: E501
}
NEW = {
    "version": "5d-representation-schema-32",
    "hash": "0019fd65c81f33b98a9519113907d3b7cf6b5175b4d88e8750229101db40ec25",  # pragma: allowlist secret  # noqa: E501
}
NEW_FAMILIES = {
    "zero_hit_point_save_option",
    "feature_use_restoration",
    "effect_duration_replacement",
    "effect_ends_early_replacement",
    "hit_point_ceiling",
}
#: Printed number words (a hand copy).
WORDS = {"twice": 2}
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


def printed() -> dict[tuple[str, str], list[dict[str, Any]]]:
    """(record, component) -> the facts the SRD prints for C20."""
    cl = (SRC / "classes.md").read_text(encoding="utf-8")
    pg = (SRC / "playing-the-game.md").read_text(encoding="utf-8")
    relentless = section(cl, "#### Level 11: Relentless Rage")
    dc, ability, times, cls = one(
        r"you can make a DC (\d+) (\w+) saving throw\. If you succeed, your Hit "
        r"Points instead change to a number equal to (\w+) your (\w+) level\.",
        relentless,
    )
    step, first, second, reset = one(
        r"the DC increases by (\d+)\. When you finish a (\w+) or (\w+) Rest, the DC "
        r"resets to (\d+)\.",
        relentless,
    )
    assert reset == dc
    persistent = section(cl, "#### Level 15: Persistent Rage")
    (until,) = one(
        r"When you roll Initiative, you can regain all expended uses of Rage\. After "
        r"you regain uses of Rage in this way, you can't do so again until you "
        r"finish a (\w+) Rest\.",
        persistent,
    )
    amount, unit = one(
        r"it now lasts for (\d+) (\w+?)s? without you needing", persistent
    )
    condition, armor = one(
        r"ends early if you have the (\w+) condition \(not just the Incapacitated "
        r"condition\) or don (\w+) armor\.",
        persistent,
    )
    one(
        r"(Your Hit Points can't exceed your Hit Point maximum)",
        section(pg, "### Healing"),
    )
    state, context = one(
        r"^Your instincts are so honed that you have (\w+) on (\w+) rolls\.$",
        section(cl, "#### Level 7: Feral Instinct").split("\n", 1)[1].strip(),
    )
    rage = {"record_key": RAGE, "component_key": "rage"}
    duration = {"record_key": RAGE, "component_key": "duration"}
    return {
        RELENTLESS: [
            {
                "family": "zero_hit_point_save_option",
                "while_active": rage,
                "save": ability.lower(),
                "dc": int(dc),
                "dc_increase_per_later_use": int(step),
                "dc_resets_on_finishing": [
                    f"{first.lower()}_rest",
                    f"{second.lower()}_rest",
                ],
                "hit_points_on_success": {
                    "class_record_key": f"classes.{cls.lower()}",
                    "times": WORDS[times],
                },
            }
        ],
        PERSISTENT: [
            {
                "family": "feature_use_restoration",
                "uses_of": rage,
                "on": "rolling_initiative",
                "not_again_until_finishing": f"{until.lower()}_rest",
            },
            {
                "family": "effect_duration_replacement",
                "of": duration,
                "lasts": {"amount": int(amount), "unit": unit, "or_until": None},
            },
            {
                "family": "effect_ends_early_replacement",
                "of": duration,
                "when": [
                    {"dons_armor": None, "has_condition": condition.lower()},
                    {"dons_armor": armor.lower(), "has_condition": None},
                ],
            },
        ],
        CEILING: [{"family": "hit_point_ceiling", "at_most": "hit_point_maximum"}],
        FERAL: [
            {
                "family": "advantage",
                "roll": {
                    "ability": None,
                    "actor": "subject",
                    "context": context.lower(),
                },
                "state": state.lower(),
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
    for path in (C19, PREVIEW):
        if not path.exists():
            raise SystemExit(f"not found: {path.name} (preview built?)")
    old_bytes, new_bytes = C19.read_bytes(), PREVIEW.read_bytes()
    G, P = json.loads(old_bytes), json.loads(new_bytes)
    want = printed()
    assert sum(map(len, want.values())) == 6 and len(want) == 4
    assert want[PERSISTENT][1]["lasts"] == {
        "amount": 10,
        "unit": "minute",
        "or_until": None,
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
    handling = {}
    for k in sorted(changed):
        before, after = gc[k], pc[k]
        assert sorted(map(canon, after["facts"])) == sorted(map(canon, want[k])), k
        assert (before["handling"], after["handling"]) == ("prose_bound", "mixed")
        assert not before["facts"] and not before["options"], k
        handling["/".join(k)] = ["prose_bound", "mixed"]
        assert {**before, "facts": 0, "handling": 0} == {
            **after,
            "facts": 0,
            "handling": 0,
        }, k
    # The Rage facts the replacements name, and the floor beside the ceiling.
    kept = [
        (RAGE, "rage"),
        (RAGE, "duration"),
        ("play.damage_and_healing", "hit_points"),
    ]
    for k in kept:
        assert pc[k] == gc[k], k
    families = {k: {f["family"] for f in gc[k]["facts"]} for k in kept}
    assert "feature_uses" in families[(RAGE, "rage")]
    assert {"effect_lasts", "effect_ends_early"} <= families[(RAGE, "duration")]

    def family_count(X: dict[tuple[str, str], Any]) -> Counter[str]:
        return Counter(f["family"] for comp in X.values() for f in every_fact(comp))

    gf, pf = family_count(gc), family_count(pc)
    assert all(gf[f] == 0 for f in NEW_FAMILIES), {f: gf[f] for f in NEW_FAMILIES}
    # Feral Instinct reuses an accepted family, already recorded for the same roll.
    (feral,) = want[FERAL]
    assert gf["advantage"] > 0
    invisible = gc[("glossary.invisible", "surprise")]
    assert feral in invisible["facts"] and pc[("glossary.invisible", "surprise")] == (
        invisible
    )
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
    targets = {(*k, fact_key(f)): (k, f) for k, fs in want.items() for f in fs}
    claimed: dict[tuple[str, ...], list[str]] = {t: [] for t in targets}
    for claim in added:
        assert (claim["target_kind"], claim["role"]) == ("fact", "contextual"), claim
        target = tuple(claim["target_key"])
        assert target in targets, claim
        key, _ = targets[target]
        assert claim["span_id"] in bound[key], claim
        claimed[target].append(claim["span_id"])
    assert all(claimed.values()), [t for t, s in claimed.items() if not s]
    (save,) = [t for t in targets if t[1] == "relentless_rage"]
    assert len(claimed[save]) == 2  # :315 and :317
    assert len(pr["provenance"]) == len(gr["provenance"]) + len(added)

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
    assert lift["lift_id"] == "5d-lift-schema-31-to-32"
    assert ga["lifts"][-1]["lift_id"] == "5d-lift-schema-30-to-31", ga["lifts"][-1]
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
    # C19's own simulated rows were replaced by its recording; none remain.
    assert simulated == BATCHES, simulated
    assert b"SIMULATION" not in old_bytes
    for name in ("spans", "reference_resolutions", "release_binding"):
        assert G[name] == P[name], name

    report = {
        "label": "independent delta check; standard library only; review material",
        "recorded_c19_sha256": hashlib.sha256(old_bytes).hexdigest(),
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
        "every_other_fact_unchanged": True,
        "feral_instinct_reuses_the_recorded_invisible_initiative_advantage": True,
        "advantage_facts_before_after": [gf["advantage"], pf["advantage"]],
        "rage_rage_rage_duration_and_hit_points_unchanged": True,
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
