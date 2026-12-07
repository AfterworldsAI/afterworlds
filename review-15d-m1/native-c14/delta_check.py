"""CRD Issue 15d -- independent delta check of the native C14 preview.

REVIEW MATERIAL ONLY. Standard library only: it imports no project code and
nothing from ``build_c14_preview.py`` or the candidate. It reads three files
and nothing else:

* the recorded C13 successor (committed);
* the preview oracle (git-ignored ``preview/``);
* the SRD source ``character-creation.md``, whose Character Advancement table
  it parses again for itself.

    python review-15d-m1/native-c14/delta_check.py

It asserts that the preview is recorded C13 plus exactly the 20 printed rows
and what necessarily moves with them, and writes ``reports/c14-delta.json``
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
C13 = (
    REPO
    / "src/afterworlds/ingestion/mechanical/oracles"
    / "srd-5-2-1-corpus-8781d4e0-a3b-c13.json"
)
PREVIEW = HERE / "preview/srd-5-2-1-corpus-8781d4e0-a3b-c14-PREVIEW.json"
SOURCE = REPO / "docs/sources/community/dnd-5e-srd-markdown/character-creation.md"
REPORT = HERE / "reports/c14-delta.json"
KEY = ("character_creation.level_advancement", "character_advancement")
FAMILY = "character_advancement_row"
BATCH = "character-creation-foundations"
OLD = {
    "version": "5d-representation-schema-25",
    "hash": "caf9008415394e8aeb559e24a4f54a0da8308f2c44002a3542bccda94c57c99e",  # pragma: allowlist secret  # noqa: E501
}
NEW = {
    "version": "5d-representation-schema-26",
    "hash": "af15dc5908b8ef2c076f4918112f175c067ccfca0264e3bb4617e1e7a2292948",  # pragma: allowlist secret  # noqa: E501
}
#: Fields a re-issued acceptance row of the touched batch may differ in.
EVIDENCE = {
    "batches": {"rule", "proposal_identity"},
    "records": {"reviewer", "accepted_at"},
    "review_unit_records": {"reviewer", "accepted_at"},
    "schema_anchors": {"proposal_identity", "schema_version", "schema_hash"},
}


def canon(x: Any) -> str:
    return json.dumps(x, sort_keys=True)


def printed_rows() -> list[dict[str, Any]]:
    """The table's rows as fact payloads, parsed here from the source."""
    lines = SOURCE.read_text(encoding="utf-8").splitlines()
    start = lines.index("**Character Advancement**")
    table = " ".join(lines[start : lines.index("</table>", start)])
    cells = re.findall(r"<td>\s*([^<]*?)\s*</td>", table)
    assert len(cells) == 60, len(cells)
    return [
        {
            "family": FAMILY,
            "level": int(cells[i]),
            "experience_points": int(cells[i + 1].replace(",", "")),
            "proficiency_bonus": int(cells[i + 2].removeprefix("+")),
        }
        for i in range(0, 60, 3)
    ]


def main() -> None:
    old_bytes, new_bytes = C13.read_bytes(), PREVIEW.read_bytes()
    G, P = json.loads(old_bytes), json.loads(new_bytes)
    rows = printed_rows()
    assert [r["level"] for r in rows] == list(range(1, 21))

    # Top level: only these five keys differ.
    differing = sorted(k for k in G.keys() | P.keys() if G.get(k) != P.get(k))
    assert differing == [
        "acceptance",
        "obligations",
        "representation",
        "representation_schema",
        "review_units",
    ], differing
    assert (G["representation_schema"], P["representation_schema"]) == (OLD, NEW)

    # Representation: four collections identical; one component; 20 claims.
    gr, pr = G["representation"], P["representation"]
    for name in ("records", "prose_bindings", "relationships", "references"):
        assert gr[name] == pr[name], name
    # Matched by key: the file keeps components in a canonical order that
    # reads their content, so the changed one is not at its old position.
    gc = {(x["record_key"], x["semantic_key"]): x for x in gr["components"]}
    pc = {(x["record_key"], x["semantic_key"]): x for x in pr["components"]}
    assert len(gc) == len(gr["components"]) == len(pr["components"]) == len(pc)
    assert gc.keys() == pc.keys()
    assert [k for k in gc if gc[k] != pc[k]] == [KEY]
    before, after = gc[KEY], pc[KEY]
    others_in_order = [x for x in gr["components"] if x is not before] == [
        x for x in pr["components"] if x is not after
    ]
    assert others_in_order
    assert before["facts"] == [] and before["handling"] == "prose_bound"
    assert after["handling"] == "mixed"
    assert sorted(map(canon, after["facts"])) == sorted(map(canon, rows))
    assert {**before, "facts": 0, "handling": 0} == {**after, "facts": 0, "handling": 0}
    facts_anywhere = [
        f
        for comp in pr["components"]
        for f in [*comp["facts"], *(x for o in comp["options"] for x in o["facts"])]
        if f["family"] == FAMILY
    ]
    assert len(facts_anywhere) == 20

    gp, pp = Counter(map(canon, gr["provenance"])), Counter(
        map(canon, pr["provenance"])
    )
    assert not gp - pp, "a recorded provenance claim was removed"
    added = [json.loads(x) for x in (pp - gp).elements()]
    assert len(added) == 20 and len(pr["provenance"]) == len(gr["provenance"]) + 20
    bound = {
        b["span_id"]
        for b in gr["prose_bindings"]
        if (b["record_key"], b["component_key"]) == KEY
    }
    (span,) = {x["span_id"] for x in added}
    assert span in bound
    assert all(
        x["target_kind"] == "fact"
        and x["role"] == "contextual"
        and tuple(x["target_key"][:2]) == KEY
        for x in added
    )
    assert len({tuple(x["target_key"]) for x in added}) == 20

    # Review units: one unit, one added rule.
    gu = {u["unit_id"]: u for u in G["review_units"]}
    pu = {u["unit_id"]: u for u in P["review_units"]}
    assert gu.keys() == pu.keys() and len(gu) == len(G["review_units"])
    (unit,) = [u for u in gu if gu[u] != pu[u]]
    assert {**gu[unit], "expected_rules": 0} == {**pu[unit], "expected_rules": 0}
    rules_before = gu[unit]["expected_rules"]
    (rule,) = [r for r in pu[unit]["expected_rules"] if r not in rules_before]
    assert sorted(map(canon, pu[unit]["expected_rules"])) == sorted(
        map(canon, [*rules_before, rule])
    )
    assert rule == {
        "record_key": KEY[0],
        "component_key": KEY[1],
        "fact_family": FAMILY,
        "source_span_ids": [span],
    }, rule

    # Obligations: the one record, and only what the move implies.
    gob = {o["record_key"]: o for o in G["obligations"]}
    pob = {o["record_key"]: o for o in P["obligations"]}
    assert gob.keys() == pob.keys() and len(gob) == len(G["obligations"])
    assert [k for k in gob if gob[k] != pob[k]] == [KEY[0]]
    ob_before, ob_after = gob[KEY[0]], pob[KEY[0]]
    # A mixed component keeps its prose, so it stays in the prose list (as
    # ability_modifiers did in C13); only the family list gains an entry.
    assert {**ob_after, "structured_fact_families": 0} == {
        **ob_before,
        "structured_fact_families": 0,
    }
    assert KEY[1] in ob_after["prose_bound_components"]
    assert sorted(ob_after["structured_fact_families"]) == sorted(
        [*ob_before["structured_fact_families"], FAMILY]
    )

    # Acceptance: one more lift; the other 23 batches untouched; the touched
    # batch re-issued row for row, differing only in evidence.
    ga, pa = G["acceptance"], P["acceptance"]
    assert ga.keys() == pa.keys()
    assert pa["lifts"][:-1] == ga["lifts"]
    lift = pa["lifts"][-1]
    assert (lift["from_version"], lift["from_hash"]) == (OLD["version"], OLD["hash"])
    assert (lift["to_version"], lift["to_hash"]) == (NEW["version"], NEW["hash"])
    assert lift["lift_id"] == "5d-lift-schema-25-to-26"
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

    report = {
        "label": "independent delta check; standard library only; review material",
        "recorded_c13_sha256": hashlib.sha256(old_bytes).hexdigest(),
        "preview_sha256": hashlib.sha256(new_bytes).hexdigest(),
        "source_sha256": hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
        "top_level_keys_differing": differing,
        "schema": [OLD, NEW],
        "component_changed": "/".join(KEY),
        "handling": [before["handling"], after["handling"]],
        "facts_added_equal_the_printed_table": True,
        "rows": {
            str(r["level"]): [r["experience_points"], r["proficiency_bonus"]]
            for r in rows
        },
        "components_before_after": [len(gr["components"]), len(pr["components"])],
        "provenance_before_after": [len(gr["provenance"]), len(pr["provenance"])],
        "provenance_removed": 0,
        "claims_added_on_span": span,
        "review_unit_changed": unit,
        "expected_rule_added": rule,
        "obligation_changed": ob_after,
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
