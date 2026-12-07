"""CRD Issue 15d -- checks of raw candidate C12 (sunlight Disadvantage).

REVIEW MATERIAL ONLY: accepts, records and changes nothing. Run from the
checkout's root with ``src`` first on ``PYTHONPATH``:

    PYTHONPATH=src python review-15d-m1/candidate-c12/validate_c12.py

Asserts, and writes ``validation.json``:

* the pinned source file and accepted C11 successor are the ones read;
* a sweep of every SRD source file for a "While in sunlight ... Disadvantage"
  clause finds exactly eight stat blocks: the five whose clause C11 already
  types and the three this candidate adds, with no other;
* each candidate fact is quoted from its pinned line, decodes as an accepted
  ``creature_roll_modifier`` fact under schema 24 (no schema change), sits on
  a component C11 holds, and duplicates nothing there;
* the two vampire facts state exactly what the five accepted Sunlight
  Sensitivity facts state, entry name apart, and the Shadow's differs only in
  naming the D20 Test umbrella.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(REPO / "src"))

from afterworlds.ingestion.mechanical.representation import (  # noqa: E402
    CreatureRollModifierFact,
    RollContext,
    fact_from_payload,
)

SOURCES = REPO / "docs/sources/community/dnd-5e-srd-markdown"
CLAUSE = re.compile(r"While in sunlight, .* Disadvantage on [^.]*\.")
#: The source line of each clause C11 already types, by stat block.
TYPED = {
    "monsters.drider.drider": 5429,
    "monsters.kobold.kobold_warrior": 10352,
    "monsters.specter.specter": 15887,
    "monsters.wight.wight": 18901,
    "monsters.wraith.wraith": 19240,
}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    candidate = json.loads((HERE / "c12.json").read_text(encoding="utf-8"))
    for name, pinned in candidate["pins"].items():
        assert sha(REPO / name) == pinned, f"{name} is not the pinned file"
    oracle = json.loads(
        (REPO / next(n for n in candidate["pins"] if n.endswith(".json"))).read_text(
            encoding="utf-8"
        )
    )
    assert oracle["representation_schema"]["version"] == candidate["baseline"]["schema"]
    components = {
        (c["record_key"], c["semantic_key"]): c
        for c in oracle["representation"]["components"]
    }

    swept = sorted(
        (path.name, number)
        for path in sorted(SOURCES.glob("*.md"))
        for number, line in enumerate(
            path.read_text(encoding="utf-8").splitlines(), start=1
        )
        if CLAUSE.search(line)
    )
    added = sorted(
        (f["source"]["file"], f["source"]["line"]) for f in candidate["facts"]
    )
    typed = sorted(("monsters-A-Z.md", line) for line in TYPED.values())
    assert swept == sorted(typed + added), swept

    accepted = set()
    for record in TYPED:
        (fact,) = (
            f
            for f in components[(record, "traits")]["facts"]
            if f["family"] == "creature_roll_modifier"
            and f["entry"] == "Sunlight Sensitivity"
        )
        accepted.add(json.dumps({**fact, "entry": ""}, sort_keys=True))
    assert len(accepted) == 1  # the five state one thing

    lines = (SOURCES / "monsters-A-Z.md").read_text(encoding="utf-8").splitlines()
    checked = []
    for row in candidate["facts"]:
        source, payload = row["source"], row["fact"]
        assert lines[source["line"] - 1] == source["quote"]
        assert source["clause"] in source["quote"]
        fact = fact_from_payload(payload)
        assert isinstance(fact, CreatureRollModifierFact)
        component = components[(row["record_key"], row["component_key"])]
        assert not any(
            f["family"] == "creature_roll_modifier" and f["entry"] == fact.entry
            for f in component["facts"]
        )
        contexts = [e.roll.context for e in fact.effects]
        same = json.dumps({**payload, "entry": ""}, sort_keys=True) in accepted
        if row["record_key"] == "monsters.shadow.shadow":
            assert contexts == [RollContext.D20_TEST] and not same
        else:
            assert same
        checked.append(
            {
                "record_key": row["record_key"],
                "entry": fact.entry,
                "contexts": [c.value for c in contexts],
                "line": source["line"],
                "handling_before": component["handling"],
                "equals_accepted_sunlight_sensitivity": same,
            }
        )
    # A component gaining its first typed fact can't stay prose_bound.
    assert [
        r["record_key"] for r in checked if r["handling_before"] == "prose_bound"
    ] == [m["record_key"] for m in candidate["handling_moves"]]
    report = {
        "candidate_id": candidate["candidate_id"],
        "c12_sha256": sha(HERE / "c12.json"),
        "sweep": {
            "clauses": len(swept),
            "already_typed": len(typed),
            "added": len(added),
        },
        "facts": checked,
        "result": "all checks passed",
    }
    (HERE / "validation.json").write_text(
        json.dumps(report, indent=1, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(json.dumps(report["sweep"]), report["result"])


if __name__ == "__main__":
    main()
