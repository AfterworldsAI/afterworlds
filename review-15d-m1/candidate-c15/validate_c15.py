"""CRD Issue 15d -- independent checks of raw candidate C15.

REVIEW MATERIAL ONLY. Standard library only, and shares no code with
``derive_c15.py``: it parses the sources its own way. Run from the checkout's
root:

    python review-15d-m1/candidate-c15/validate_c15.py

Writes ``validation.json`` and exits non-zero on the first failed check.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
SRC = REPO / "docs/sources/community/dnd-5e-srd-markdown"
CANDIDATE = json.loads((HERE / "c15.json").read_text(encoding="utf-8"))
#: The twelve classes, as the SRD's Classes chapter orders them.
CLASSES = [
    "Barbarian",
    "Bard",
    "Cleric",
    "Druid",
    "Fighter",
    "Monk",
    "Paladin",
    "Ranger",
    "Rogue",
    "Sorcerer",
    "Warlock",
    "Wizard",
]
PRIMARY = re.compile(r"(?i)primary abilit")
#: A least ability score of 13. "13 + Dex modifier" (an armor's AC) is not one.
THIRTEEN = re.compile(r"\b13\+|\b13 or higher|at least 13\b|scores? of 13\b")
CELL = re.compile(r"<t[dh]>([^<]*)</t[dh]>")


def lines(name: str) -> list[str]:
    return (SRC / name).read_text(encoding="utf-8").splitlines()


def check(results: dict[str, object], name: str, ok: bool) -> None:
    results[name] = ok
    if not ok:
        (HERE / "validation.json").write_text(
            json.dumps(results, indent=1, sort_keys=True) + "\n", encoding="utf-8"
        )
        raise SystemExit(f"FAILED: {name}")


def shape(cell: str) -> tuple[str, list[str]]:
    """("any_of" | "all_of", abilities) by splitting on the printed word."""
    words = cell.lower().split()
    if "or" in words:
        return "any_of", [w for w in words if w != "or"]
    return "all_of", [w for w in words if w != "and"]


def core_tables() -> dict[str, tuple[int, str]]:
    """Each class's Core Traits Primary Ability cell: (label line, value)."""
    text = lines("classes.md")
    out: dict[str, tuple[int, str]] = {}
    for i, line in enumerate(text):
        m = re.fullmatch(r"\*\*Core (\w+) Traits\*\*", line.strip())
        if not m:
            continue
        j = i
        while "Primary Ability" not in text[j]:
            j += 1
        assert m.group(1) not in out
        out[m.group(1)] = (j + 1, CELL.findall(text[j + 1])[0])
    return out


def overview() -> dict[str, tuple[int, str]]:
    """The Class Overview table: class -> (line of its Primary Ability cell,
    value), read as runs of four cells."""
    text = lines("character-creation.md")
    start = text.index("**Class Overview**")
    end = text.index("</table>", start)
    cells = [
        (n + 1, c)
        for n in range(start, end)
        for c in CELL.findall(text[n])
        if text[n].strip().startswith("<td>")
    ]
    rows = [cells[k : k + 4] for k in range(0, len(cells), 4)]
    return {r[0][1]: r[2] for r in rows}


def main() -> None:
    results: dict[str, object] = {}
    for rel, digest in CANDIDATE["pins"].items():
        check(
            results,
            f"pin:{rel}",
            hashlib.sha256((REPO / rel).read_bytes()).hexdigest() == digest,
        )
    oracle_rel = next(p for p in CANDIDATE["pins"] if p.endswith(".json"))
    check(
        results,
        "anchored_successor_is_the_pinned_c14",
        CANDIDATE["anchored_successor_sha256"] == CANDIDATE["pins"][oracle_rel],
    )
    facts = CANDIDATE["facts"]
    primary = [f for f in facts if f["fact"]["family"] == "class_primary_ability"]
    rules = [f for f in facts if f["fact"]["family"] == "multiclass_prerequisite"]
    check(
        results,
        "twelve_primary_abilities_and_one_rule",
        (len(primary), len(rules), len(facts)) == (12, 1, 13),
    )

    core = core_tables()
    check(
        results,
        "the_source_prints_twelve_core_traits_tables",
        sorted(core) == sorted(CLASSES),
    )
    typed = {}
    for f in primary:
        name = f["record_key"].removeprefix("classes.").capitalize()
        line, value = core[name]
        src = f["source"]
        quoted = lines(src["file"])[src["line"] - 1 : src["line"] + 1]
        ok = (
            src["file"] == "classes.md"
            and src["line"] == line
            and src["quotes"] == quoted
            and CELL.findall(quoted[1]) == [value]
            and f["component_key"] == "core_traits"
        )
        field, names = shape(value)
        other = "all_of" if field == "any_of" else "any_of"
        ok = ok and f["fact"][field] == names and f["fact"][other] == []
        typed[name] = (field, names)
        check(results, f"primary_ability:{name}", ok)
    check(results, "every_class_typed_once", sorted(typed) == sorted(CLASSES))
    # The connectives the candidate must keep, read straight off the cells.
    check(
        results,
        "fighter_is_a_choice_monk_ranger_paladin_are_conjunctions",
        typed["Fighter"] == ("any_of", ["strength", "dexterity"])
        and typed["Monk"] == typed["Ranger"] == ("all_of", ["dexterity", "wisdom"])
        and typed["Paladin"] == ("all_of", ["strength", "charisma"])
        and sum(len(v[1]) == 1 for v in typed.values()) == 8,
    )
    table = overview()
    check(
        results,
        "class_overview_agrees_with_every_core_traits_row",
        sorted(table) == sorted(CLASSES)
        and all(shape(table[n][1]) == typed[n] for n in CLASSES),
    )
    overview_lines = sorted(line for line, _ in table.values())

    (rule,) = rules
    src = rule["source"]
    text = lines("character-creation.md")
    sentence = re.match(
        r"To qualify for a new class, you must have a score of at least (\d+) in "
        r"the primary ability of the new class and your current classes\.",
        src["clause"],
    )
    check(
        results,
        "rule_quotes_its_line_and_its_numbers_reread",
        text[src["line"] - 1] == src["quote"]
        and src["quote"].startswith(src["clause"])
        and text[src["line"] - 3] == "### Prerequisites"
        and sentence is not None
        and rule["fact"]
        == {
            "family": "multiclass_prerequisite",
            "minimum_score": int(sentence.group(1)),
            "of_new_class": True,
            "of_current_classes": True,
        }
        and (rule["record_key"], rule["component_key"])
        == ("character_creation.multiclassing", "prerequisites"),
    )
    # The source's own example agrees with the typed rule and rows.
    example = re.search(
        r"a Barbarian who decides to multiclass into the Druid class must have "
        r"(\w+) and (\w+) scores of (\d+) or higher",
        src["quote"],
    )
    check(
        results,
        "the_example_agrees",
        example is not None
        and [example.group(1).lower()] == typed["Barbarian"][1]
        and [example.group(2).lower()] == typed["Druid"][1]
        and int(example.group(3)) == rule["fact"]["minimum_score"],
    )

    # Sweeps of every source file.
    left = {(g["file"], n) for g in CANDIDATE["left_prose_bound"] for n in g["lines"]}
    outside = {
        (g["file"], n)
        for g in CANDIDATE["not_in_this_candidate"]
        if "file" in g
        for n in g["lines"]
    }
    typed_lines = {(f["source"]["file"], f["source"]["line"]) for f in facts}
    primary_lines, thirteen_lines = set(), set()
    for path in sorted(SRC.glob("*.md")):
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if PRIMARY.search(line):
                primary_lines.add((path.name, n))
            if THIRTEEN.search(line):
                thirteen_lines.add((path.name, n))
    # A Primary Ability label line is typed; the overview cells name no
    # "primary ability" themselves, so they are added to the swept set.
    swept = primary_lines | {("character-creation.md", n) for n in overview_lines}
    check(
        results,
        "every_primary_ability_line_is_typed_or_left_prose",
        swept == typed_lines | left and not typed_lines & left,
    )
    check(
        results,
        "every_score_13_clause_is_typed_or_already_typed_elsewhere",
        thirteen_lines == {("character-creation.md", src["line"])} | outside,
    )
    results["counts"] = {
        "primary_ability_lines": len(primary_lines),
        "class_overview_cells": len(overview_lines),
        "left_prose_bound_lines": len(left),
        "score_13_clause_lines": sorted(f"{a}:{b}" for a, b in thirteen_lines),
    }
    (HERE / "validation.json").write_text(
        json.dumps(results, indent=1, sort_keys=True) + "\n", encoding="utf-8"
    )
    print("all", sum(v is True for v in results.values()), "checks passed")


if __name__ == "__main__":
    main()
