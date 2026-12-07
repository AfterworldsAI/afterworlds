"""CRD Issue 15d -- checks of raw candidate C13 (character Hit Points).

REVIEW MATERIAL ONLY: accepts, records and changes nothing. Standard library
only. Run from the checkout's root:

    python review-15d-m1/candidate-c13/validate_c13.py

Asserts, and writes ``validation.json``:

* the pinned source files and the accepted C12 successor are the ones read;
* every fact quotes its pinned line, and its number is re-read from that
  quote here, independently of ``derive_c13.py``;
* each fact sits on a component C12 holds; none of the five families exists
  in C12 (they are the schema-25 delta, not accepted authority);
* every accepted class record gets exactly one Hit Point Die, one level 1
  amount and one fixed per-level amount;
* a sweep of every SRD source file for a clause naming a Hit Point maximum
  finds only lines this candidate types or lists as left prose, with no other;
* a component gaining its first typed fact is listed as leaving
  ``prose_bound``.

Two regularities are reported, not relied on: each class's level 1 amount
equals its die's faces, and each fixed amount is half the faces plus one.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
SOURCES = REPO / "docs/sources/community/dnd-5e-srd-markdown"
MAXIMUM = re.compile(r"(?i)hit point maximum|HP maximum")
PER = {"once", "level_gained", "level_attained_per_modifier_point"}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def number_in(clause: str, pattern: str) -> int:
    match = re.search(pattern, clause)
    assert match, (clause, pattern)
    return int(match.group(1))


def main() -> None:
    candidate = json.loads((HERE / "c13.json").read_text(encoding="utf-8"))
    for name, pinned in candidate["pins"].items():
        assert sha(REPO / name) == pinned, f"{name} is not the pinned file"
    oracle_name = next(n for n in candidate["pins"] if n.endswith(".json"))
    assert candidate["anchored_successor_sha256"] == candidate["pins"][oracle_name]
    oracle = json.loads((REPO / oracle_name).read_text(encoding="utf-8"))
    assert oracle["representation_schema"]["version"] == candidate["baseline"]["schema"]
    representation = oracle["representation"]
    components = {
        (c["record_key"], c["semantic_key"]): c for c in representation["components"]
    }
    classes = sorted(
        r["semantic_key"] for r in representation["records"] if r["kind"] == "class"
    )
    families = set(candidate["schema_delta"]["new_families"])
    accepted = {
        f["family"]
        for c in representation["components"]
        for f in [*c["facts"], *(x for o in c["options"] for x in o["facts"])]
    }
    assert not families & accepted, families & accepted

    text = {
        p.name: p.read_text(encoding="utf-8").splitlines() for p in SOURCES.glob("*.md")
    }
    dice: dict[str, int] = {}
    amounts: dict[str, dict[str, int]] = {"level_1": {}, "level_gained_fixed": {}}
    typed_lines: set[tuple[str, int]] = set()
    seen: Counter[str] = Counter()
    for row in candidate["facts"]:
        source, fact = row["source"], row["fact"]
        assert text[source["file"]][source["line"] - 1] == source["quote"]
        assert source["clause"] in source["quote"]
        key = (row["record_key"], row["component_key"])
        assert key in components, key
        assert fact["family"] in families
        encoded = json.dumps([key, fact], sort_keys=True)
        seen[encoded] += 1
        assert seen[encoded] == 1, f"duplicate fact {encoded}"
        typed_lines.add((source["file"], source["line"]))
        clause = source["clause"]
        if fact["family"] == "hit_point_die":
            faces = number_in(clause, r"^D(\d+) per ")
            assert fact == {"family": "hit_point_die", "die": f"d{faces}"}
            assert key == (f"classes.{clause.split()[2].lower()}", "core_traits")
            assert key[0] not in dice
            dice[key[0]] = faces
        elif fact["family"] == "class_hit_points":
            assert fact["base"] == number_in(clause, r"^(\d+) \+ Con\. modifier$")
            assert fact["plus_modifier"] == "constitution"
            names = re.split(
                r", or |, | or ", re.sub(r"</?td>", "", source["row"]["quote"]).strip()
            )
            assert (
                text[source["file"]][source["row"]["line"] - 1]
                == source["row"]["quote"]
            )
            assert source["row"]["line"] == source["line"] - 1
            assert fact["class_key"] in {f"classes.{n.lower()}" for n in names}
            assert fact["class_key"] not in amounts[fact["when"]]
            amounts[fact["when"]][fact["class_key"]] = fact["base"]
        elif fact["family"] == "level_hit_point_gain":
            assert fact["minimum_total"] == number_in(clause, r"minimum of (\d+)")
            assert "Roll that die" in clause and "Instead of rolling" in clause
            assert (
                fact["roll"] == "class_hit_point_die" and fact["or_fixed_value"] is True
            )
            assert fact["plus_modifier"] == "constitution"
        elif fact["family"] == "hit_point_maximum_increase":
            assert fact["per"] in PER
            assert fact["amount"] == number_in(clause, r"increases by (\d+)")
            if fact["class_key"] is not None:
                printed = fact["class_key"].split(".")[1].capitalize()
                assert f"another {printed} level" in clause
                assert fact["class_key"] in classes
            assert (fact["modifier"] == "constitution") == (
                "Constitution modifier" in clause
            )
        else:
            assert fact == {
                "family": "multiclass_hit_points",
                "level_1_hit_points_at_character_level": number_in(
                    clause, r"total character level is (\d+)"
                ),
            }
    assert sorted(dice) == classes
    assert all(sorted(by_class) == classes for by_class in amounts.values())

    swept = {
        (name, number)
        for name, lines in text.items()
        for number, line in enumerate(lines, start=1)
        if MAXIMUM.search(line)
    }
    left = {
        (group["file"], line)
        for group in candidate["left_prose_bound"]
        for line in group["lines"]
    }
    typed = {pair for pair in typed_lines if pair in swept}
    assert not typed & left
    assert swept == typed | left, sorted(swept ^ (typed | left))

    targets = sorted(
        {(r["record_key"], r["component_key"]) for r in candidate["facts"]}
    )
    moves = [(m["record_key"], m["component_key"]) for m in candidate["handling_moves"]]
    assert moves == [k for k in targets if components[k]["handling"] == "prose_bound"]

    report = {
        "candidate_id": candidate["candidate_id"],
        "c13_sha256": sha(HERE / "c13.json"),
        "facts": dict(
            sorted(Counter(r["fact"]["family"] for r in candidate["facts"]).items())
        ),
        "components": len(targets),
        "handling_moves": len(moves),
        "classes": {
            key: {
                "die": f"d{dice[key]}",
                "level_1": amounts["level_1"][key],
                "fixed": amounts["level_gained_fixed"][key],
            }
            for key in classes
        },
        "observed": {
            "level_1_equals_die_faces": all(
                amounts["level_1"][k] == dice[k] for k in classes
            ),
            "fixed_equals_half_faces_plus_one": all(
                amounts["level_gained_fixed"][k] == dice[k] // 2 + 1 for k in classes
            ),
        },
        "sweep": {
            "clauses": len(swept),
            "typed": len(typed),
            "left_prose_bound": len(left),
        },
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
