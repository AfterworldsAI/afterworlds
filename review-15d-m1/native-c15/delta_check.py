"""CRD Issue 15d -- independent delta check of the native C15 preview.

REVIEW MATERIAL ONLY. Standard library only: it imports no project code and
nothing from ``build_c15_preview.py`` or the candidate. It reads four files
and nothing else:

* the recorded C14 successor (committed);
* the preview oracle (git-ignored ``preview/``);
* the SRD sources ``classes.md`` and ``character-creation.md``, whose Primary
  Ability rows and Multiclassing > Prerequisites rule it parses again for
  itself.

    python review-15d-m1/native-c15/delta_check.py

It asserts that the preview is recorded C14 plus exactly the 12 printed
Primary Ability rows and the one rule, and what necessarily moves with them,
and that the twelve multiclass entry grants are untouched. It writes
``reports/c15-delta.json`` (write-once: an existing report must be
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
C14 = (
    REPO
    / "src/afterworlds/ingestion/mechanical/oracles"
    / "srd-5-2-1-corpus-8781d4e0-a3b-c14.json"
)
PREVIEW = HERE / "preview/srd-5-2-1-corpus-8781d4e0-a3b-c15-PREVIEW.json"
SOURCES = REPO / "docs/sources/community/dnd-5e-srd-markdown"
REPORT = HERE / "reports/c15-delta.json"
RULE_KEY = ("character_creation.multiclassing", "prerequisites")
PRIMARY, RULE = "class_primary_ability", "multiclass_prerequisite"
BATCHES = ("classes", "character-creation-foundations")
OLD = {
    "version": "5d-representation-schema-26",
    "hash": "af15dc5908b8ef2c076f4918112f175c067ccfca0264e3bb4617e1e7a2292948",  # pragma: allowlist secret  # noqa: E501
}
NEW = {
    "version": "5d-representation-schema-27",
    "hash": "66c262b0cb9b9ddcb1135c48c521279e0b00f3a5b0666ab1b920f5210072bf9c",  # pragma: allowlist secret  # noqa: E501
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


def printed() -> dict[tuple[str, str], dict[str, Any]]:
    """The 13 expected facts, parsed here from the sources."""
    text = (SOURCES / "classes.md").read_text(encoding="utf-8")
    out: dict[tuple[str, str], dict[str, Any]] = {}
    pattern = re.compile(
        r"^## (\w+)\n\n\*\*Core \1 Traits\*\*\n\n<table>\s*<tbody>\s*<tr>\s*"
        r"<td>Primary Ability</td>\s*<td>([^<]+)</td>",
        re.M,
    )
    for name, cell in pattern.findall(text):
        words = cell.lower().split()
        choice = "or" in words
        abilities = [w for w in words if w not in ("or", "and")]
        out[(f"classes.{name.lower()}", "core_traits")] = {
            "family": PRIMARY,
            "any_of": abilities if choice else [],
            "all_of": [] if choice else abilities,
        }
    assert len(out) == 12, sorted(out)
    rule = re.search(
        r"^### Prerequisites\n\nTo qualify for a new class, you must have a score "
        r"of at least (\d+) in the primary ability of the new class and your "
        r"current classes\.",
        (SOURCES / "character-creation.md").read_text(encoding="utf-8"),
        re.M,
    )
    assert rule
    out[RULE_KEY] = {
        "family": RULE,
        "minimum_score": int(rule.group(1)),
        "of_new_class": True,
        "of_current_classes": True,
    }
    return out


def every_fact(comp: dict[str, Any]) -> list[dict[str, Any]]:
    return [*comp["facts"], *(f for o in comp["options"] for f in o["facts"])]


def main() -> None:
    old_bytes, new_bytes = C14.read_bytes(), PREVIEW.read_bytes()
    G, P = json.loads(old_bytes), json.loads(new_bytes)
    want = printed()
    assert want[("classes.fighter", "core_traits")]["any_of"] == [
        "strength",
        "dexterity",
    ]
    assert want[("classes.monk", "core_traits")]["all_of"] == ["dexterity", "wisdom"]

    differing = sorted(k for k in G.keys() | P.keys() if G.get(k) != P.get(k))
    assert differing == [
        "acceptance",
        "obligations",
        "representation",
        "representation_schema",
        "review_units",
    ], differing
    assert (G["representation_schema"], P["representation_schema"]) == (OLD, NEW)

    # Representation: four collections identical; 13 components; 13 claims.
    gr, pr = G["representation"], P["representation"]
    for name in ("records", "prose_bindings", "relationships", "references"):
        assert gr[name] == pr[name], name
    gc = {(x["record_key"], x["semantic_key"]): x for x in gr["components"]}
    pc = {(x["record_key"], x["semantic_key"]): x for x in pr["components"]}
    assert len(gc) == len(gr["components"]) == len(pr["components"]) == len(pc)
    assert gc.keys() == pc.keys()
    changed = {k for k in gc if gc[k] != pc[k]}
    assert changed == want.keys(), sorted(changed ^ want.keys())
    for key, fact in want.items():
        before, after = gc[key], pc[key]
        assert sorted(map(canon, after["facts"])) == sorted(
            map(canon, [*before["facts"], fact])
        ), key
        assert {**before, "facts": 0, "handling": 0} == {
            **after,
            "facts": 0,
            "handling": 0,
        }
    handling = {
        "/".join(k): [gc[k]["handling"], pc[k]["handling"]]
        for k in changed
        if gc[k]["handling"] != pc[k]["handling"]
    }
    assert handling == {"/".join(RULE_KEY): ["prose_bound", "mixed"]}, handling
    assert all(pc[k]["handling"] == "mixed" for k in changed)
    families = Counter(
        f["family"]
        for comp in pr["components"]
        for f in every_fact(comp)
        if f["family"] in (PRIMARY, RULE)
    )
    assert families == {PRIMARY: 12, RULE: 1}, families

    # Named: the multiclass entry grants did not move, nor their claims.
    grants = {k for k in gc if k[0].endswith(".as_a_multiclass_character")}
    assert len(grants) == 12 and all(gc[k] == pc[k] for k in grants)
    entry_families = sorted(f["family"] for k in grants for f in pc[k]["facts"])
    assert entry_families == sorted(
        ["multiclass_proficiency_grant", "multiclass_skill_proficiency_choice"] * 12
    )
    grant_claims = [
        [canon(x) for x in X["provenance"] if tuple(x["target_key"][:2]) in grants]
        for X in (gr, pr)
    ]
    assert grant_claims[0] == grant_claims[1] and grant_claims[0]

    gp, pp = Counter(map(canon, gr["provenance"])), Counter(
        map(canon, pr["provenance"])
    )
    assert not gp - pp, "a recorded provenance claim was removed"
    added = [json.loads(x) for x in (pp - gp).elements()]
    assert len(added) == 13 and len(pr["provenance"]) == len(gr["provenance"]) + 13
    bound: dict[tuple[str, str], set[str]] = {}
    for b in gr["prose_bindings"]:
        bound.setdefault((b["record_key"], b["component_key"]), set()).add(b["span_id"])
    spans = {}
    for x in added:
        key = tuple(x["target_key"][:2])
        assert x["target_kind"] == "fact" and x["role"] == "contextual", x
        assert key in want and x["span_id"] in bound[key], x  # type: ignore[index]
        spans["/".join(key)] = x["span_id"]
    assert len(spans) == 13

    # Review units: only added rules, one per fact, on its claimed span.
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
        canon(
            {
                "record_key": k[0],
                "component_key": k[1],
                "fact_family": f["family"],
                "source_span_ids": [spans["/".join(k)]],
            }
        )
        for k, f in want.items()
    )

    # Obligations: each touched record gains only its new family.
    gob = {o["record_key"]: o for o in G["obligations"]}
    pob = {o["record_key"]: o for o in P["obligations"]}
    assert gob.keys() == pob.keys() and len(gob) == len(G["obligations"])
    moved = sorted(k for k in gob if gob[k] != pob[k])
    assert moved == sorted(k[0] for k in want), moved
    for k in moved:
        fam = PRIMARY if k.startswith("classes.") else RULE
        assert {**pob[k], "structured_fact_families": 0} == {
            **gob[k],
            "structured_fact_families": 0,
        }
        assert sorted(pob[k]["structured_fact_families"]) == sorted(
            [*gob[k]["structured_fact_families"], fam]
        ), k
    assert RULE_KEY[1] in pob[RULE_KEY[0]]["prose_bound_components"]

    # Acceptance: one more lift; the other 22 batches untouched; the two
    # touched batches re-issued row for row, differing only in evidence.
    ga, pa = G["acceptance"], P["acceptance"]
    assert ga.keys() == pa.keys()
    assert pa["lifts"][:-1] == ga["lifts"]
    lift = pa["lifts"][-1]
    assert (lift["from_version"], lift["from_hash"]) == (OLD["version"], OLD["hash"])
    assert (lift["to_version"], lift["to_hash"]) == (NEW["version"], NEW["hash"])
    assert lift["lift_id"] == "5d-lift-schema-26-to-27"
    assert ga["reference_resolution_records"] == pa["reference_resolution_records"]
    touched: dict[str, Any] = {}
    for coll, allowed in EVIDENCE.items():
        g = [r for r in ga[coll] if r["batch_id"] not in BATCHES]
        p = [r for r in pa[coll] if r["batch_id"] not in BATCHES]
        assert g == p, coll
        for batch in BATCHES:
            a = [r for r in ga[coll] if r["batch_id"] == batch]
            b = [r for r in pa[coll] if r["batch_id"] == batch]
            assert len(a) == len(b) > 0, (coll, batch)
            fields = {
                k
                for x, y in zip(a, b, strict=True)
                for k in x.keys() | y.keys()
                if x.get(k) != y.get(k)
            }
            assert fields <= allowed, (coll, batch, sorted(fields))
            touched[f"{coll}.{batch}"] = {
                "rows": len(b),
                "fields_differing": sorted(fields),
            }
    assert len({r["batch_id"] for r in ga["batches"]}) == 24
    for batch in BATCHES:
        (anchor,) = [a for a in pa["schema_anchors"] if a["batch_id"] == batch]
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
    assert simulated == set(BATCHES), simulated
    assert b"SIMULATION" not in old_bytes

    report = {
        "label": "independent delta check; standard library only; review material",
        "recorded_c14_sha256": hashlib.sha256(old_bytes).hexdigest(),
        "preview_sha256": hashlib.sha256(new_bytes).hexdigest(),
        "sources_sha256": {
            n: hashlib.sha256((SOURCES / n).read_bytes()).hexdigest()
            for n in ("character-creation.md", "classes.md")
        },
        "top_level_keys_differing": differing,
        "schema": [OLD, NEW],
        "components_changed": sorted("/".join(k) for k in changed),
        "handling_changed": handling,
        "facts_added_equal_the_printed_sources": {
            "/".join(k): f for k, f in sorted(want.items())
        },
        "entry_grants_unchanged": 12,
        "components_before_after": [len(gr["components"]), len(pr["components"])],
        "provenance_before_after": [len(gr["provenance"]), len(pr["provenance"])],
        "provenance_removed": 0,
        "claims_added_on_span": dict(sorted(spans.items())),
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
        "other_batches_identical_in_order": 22,
        "touched_batch_rows": touched,
        "simulated_evidence_only_on": sorted(simulated),
        "result": "all checks passed",
    }
    for name in ("spans", "reference_resolutions", "release_binding"):
        assert G[name] == P[name], name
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
