"""CRD Issue 15d -- independent delta check of the native C16 preview.

REVIEW MATERIAL ONLY. Standard library only: it imports no project code and
nothing from ``build_c16_preview.py`` or the candidate (not even the C10
correspondence the candidate uses for placement). It reads:

* the recorded C15 successor (committed);
* the preview oracle (git-ignored ``preview/``);
* the four SRD sources that print creature stat blocks, whose CR lines it
  parses again for itself, placing each by the stat block's own heading.

    python review-15d-m1/native-c16/delta_check.py

It asserts that the preview is recorded C15 plus exactly one printed XP fact
on each of the 336 creature profiles, and what necessarily moves with them,
and that every other creature-profile fact is untouched. It writes
``reports/c16-delta.json`` (write-once: an existing report must be reproduced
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
C15 = (
    REPO
    / "src/afterworlds/ingestion/mechanical/oracles"
    / "srd-5-2-1-corpus-8781d4e0-a3b-c15.json"
)
PREVIEW = HERE / "preview/srd-5-2-1-corpus-8781d4e0-a3b-c16-PREVIEW.json"
SOURCES = REPO / "docs/sources/community/dnd-5e-srd-markdown"
FILES = ("animals.md", "magic-items.md", "monsters-A-Z.md", "spells.md")
REPORT = HERE / "reports/c16-delta.json"
FAMILY = "creature_experience_points"
BATCHES = ("spell-descriptions", "magic-items", "animals", "monsters")
OLD = {
    "version": "5d-representation-schema-27",
    "hash": "66c262b0cb9b9ddcb1135c48c521279e0b00f3a5b0666ab1b920f5210072bf9c",  # pragma: allowlist secret  # noqa: E501
}
NEW = {
    "version": "5d-representation-schema-28",
    "hash": "bc74d62bff5d48f6a5ca3cb6e046a8b83461b5a02ac25887c08154a3d89c432d",  # pragma: allowlist secret  # noqa: E501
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


def slug(heading: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", heading.lower()).strip("_")


def printed() -> dict[str, dict[str, Any]]:
    """Stat block heading slug -> the XP fact its CR line prints."""
    out: dict[str, dict[str, Any]] = {}
    for name in FILES:
        heading = None
        for line in (SOURCES / name).read_text(encoding="utf-8").splitlines():
            if m := re.match(r"#+ (.+)$", line):
                heading = m.group(1)
            if not line.startswith("**CR**"):
                continue
            body = re.fullmatch(r"\*\*CR\*\* \S+ \((.*); PB [^)]+\)", line)
            assert body and heading, line
            values = [int(v.replace(",", "")) for v in re.findall(r"\d[\d,]*", body[1])]
            assert len(values) == (2 if " in lair" in body[1] else 1), line
            key = slug(heading)
            assert key not in out, key
            out[key] = {
                "family": FAMILY,
                "experience_points": values[0],
                "in_lair": values[1] if len(values) == 2 else None,
            }
    assert len(out) == 336, len(out)
    return out


def every_fact(comp: dict[str, Any]) -> list[dict[str, Any]]:
    return [*comp["facts"], *(f for o in comp["options"] for f in o["facts"])]


def main() -> None:
    old_bytes, new_bytes = C15.read_bytes(), PREVIEW.read_bytes()
    G, P = json.loads(old_bytes), json.loads(new_bytes)
    by_heading = printed()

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
    kinds = {r["semantic_key"]: r["kind"] for r in gr["records"]}
    gc = {(x["record_key"], x["semantic_key"]): x for x in gr["components"]}
    pc = {(x["record_key"], x["semantic_key"]): x for x in pr["components"]}
    assert len(gc) == len(gr["components"]) == len(pr["components"]) == len(pc)
    assert gc.keys() == pc.keys()
    changed = {k for k in gc if gc[k] != pc[k]}
    assert len(changed) == 336
    assert {k[0] for k in changed} == {
        r for r, kind in kinds.items() if kind == "creature"
    }
    # Each changed component is its record's profile (the component holding
    # creature_size), placed by heading: its key is the stat block's slug.
    want: dict[tuple[str, str], dict[str, Any]] = {}
    for key in changed:
        before, after = gc[key], pc[key]
        assert "creature_size" in {f["family"] for f in before["facts"]}, key
        want[key] = by_heading[key[1]]
        assert sorted(map(canon, after["facts"])) == sorted(
            map(canon, [*before["facts"], want[key]])
        ), key
        assert {**before, "facts": 0} == {**after, "facts": 0}, key
    assert len({k[1] for k in changed}) == 336
    families = Counter(
        f["family"]
        for comp in pr["components"]
        for f in every_fact(comp)
        if f["family"] == FAMILY
    )
    assert families == {FAMILY: 336}, families
    # Every other fact family on every component is unchanged, count by count.
    other = [
        Counter(
            canon([k, f])
            for k, comp in X.items()
            for f in every_fact(comp)
            if f["family"] != FAMILY
        )
        for X in (gc, pc)
    ]
    assert other[0] == other[1]

    gp, pp = Counter(map(canon, gr["provenance"])), Counter(
        map(canon, pr["provenance"])
    )
    assert not gp - pp, "a recorded provenance claim was removed"
    added = [json.loads(x) for x in (pp - gp).elements()]
    assert len(added) == 336 and len(pr["provenance"]) == len(gr["provenance"]) + 336
    bound: dict[tuple[str, str], set[str]] = {}
    for b in gr["prose_bindings"]:
        bound.setdefault((b["record_key"], b["component_key"]), set()).add(b["span_id"])
    spans = {}
    for x in added:
        key = tuple(x["target_key"][:2])
        assert x["target_kind"] == "fact" and x["role"] == "contextual", x
        assert key in want and x["span_id"] in bound[key], x  # type: ignore[index]
        spans["/".join(key)] = x["span_id"]
    assert len(spans) == 336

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
                "fact_family": FAMILY,
                "source_span_ids": [spans["/".join(k)]],
            }
        )
        for k in want
    )

    gob = {o["record_key"]: o for o in G["obligations"]}
    pob = {o["record_key"]: o for o in P["obligations"]}
    assert gob.keys() == pob.keys() and len(gob) == len(G["obligations"])
    moved = sorted(k for k in gob if gob[k] != pob[k])
    assert moved == sorted({k[0] for k in want}), moved
    for k in moved:
        assert {**pob[k], "structured_fact_families": 0} == {
            **gob[k],
            "structured_fact_families": 0,
        }
        assert sorted(pob[k]["structured_fact_families"]) == sorted(
            [*gob[k]["structured_fact_families"], FAMILY]
        ), k

    ga, pa = G["acceptance"], P["acceptance"]
    assert ga.keys() == pa.keys()
    assert pa["lifts"][:-1] == ga["lifts"]
    lift = pa["lifts"][-1]
    assert (lift["from_version"], lift["from_hash"]) == (OLD["version"], OLD["hash"])
    assert (lift["to_version"], lift["to_hash"]) == (NEW["version"], NEW["hash"])
    assert lift["lift_id"] == "5d-lift-schema-27-to-28"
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
    for name in ("spans", "reference_resolutions", "release_binding"):
        assert G[name] == P[name], name

    report = {
        "label": "independent delta check; standard library only; review material",
        "recorded_c15_sha256": hashlib.sha256(old_bytes).hexdigest(),
        "preview_sha256": hashlib.sha256(new_bytes).hexdigest(),
        "sources_sha256": {
            n: hashlib.sha256((SOURCES / n).read_bytes()).hexdigest() for n in FILES
        },
        "top_level_keys_differing": differing,
        "schema": [OLD, NEW],
        "components_changed": len(changed),
        "components_changed_by_batch_records": dict(
            sorted(Counter(k[0].split(".")[0] for k in changed).items())
        ),
        "facts_added_equal_the_printed_cr_lines": {
            "/".join(k): want[k] for k in sorted(want)
        },
        "every_other_fact_unchanged": True,
        "components_before_after": [len(gr["components"]), len(pr["components"])],
        "provenance_before_after": [len(gr["provenance"]), len(pr["provenance"])],
        "provenance_removed": 0,
        "claims_added_on_span": dict(sorted(spans.items())),
        "review_units_changed": len(units),
        "expected_rules_added": len(rules),
        "obligations_changed": len(moved),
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
        "other_batches_identical_in_order": 20,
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
