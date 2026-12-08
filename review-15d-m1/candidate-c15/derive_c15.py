"""CRD Issue 15d -- derive raw candidate C15 (multiclass entry prerequisites).

REVIEW MATERIAL ONLY: accepts, records and changes nothing. Standard library
only, so it reads no project code. Run from the checkout's root:

    python review-15d-m1/candidate-c15/derive_c15.py

Reads the pinned SRD sources and the recorded C14 successor and writes
``c15.json``: every ability, connective and number in it is parsed from the
source lines it quotes, never typed here. ``validate_c15.py`` checks the
result independently.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
SOURCES = "docs/sources/community/dnd-5e-srd-markdown"
CLASSES, CREATION = "classes.md", "character-creation.md"
ORACLE = (
    "src/afterworlds/ingestion/mechanical/oracles/"
    "srd-5-2-1-corpus-8781d4e0-a3b-c14.json"
)
C14_PROJECTION = "0c04114b-1e10-5eca-807c-176a5e0c124a"
PRIMARY, PREREQUISITE = "class_primary_ability", "multiclass_prerequisite"
RULE_KEY = ("character_creation.multiclassing", "prerequisites")
LABEL = "      <td>Primary Ability</td>"
VALUE = re.compile(r"^      <td>([A-Za-z ]+)</td>$")
ABILITIES = (
    "Strength",
    "Dexterity",
    "Constitution",
    "Intelligence",
    "Wisdom",
    "Charisma",
)
RULE = re.compile(
    r"^To qualify for a new class, you must have a score of at least (\d+) in "
    r"the primary ability of (the new class) and (your current classes)\. "
)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def abilities(cell: str) -> dict[str, list[str]]:
    """The printed cell, connective kept: "X or Y" is a choice, "X and Y" is
    both, a single name is itself."""
    if " or " in cell:
        names, field = cell.split(" or "), "any_of"
    else:
        names, field = cell.split(" and "), "all_of"
    assert all(n in ABILITIES for n in names) and len(set(names)) == len(names), cell
    other = "all_of" if field == "any_of" else "any_of"
    return {field: [n.lower() for n in names], other: []}


def primary_abilities(lines: list[str]) -> list[dict[str, object]]:
    facts = []
    heading = title = None
    for number, line in enumerate(lines, start=1):
        if line.startswith("## "):
            heading, title = line[3:].strip(), None
        if m := re.fullmatch(r"\*\*Core (\w+) Traits\*\*", line):
            title = m.group(1)
        if line != LABEL:
            continue
        value = VALUE.match(lines[number])
        assert value and heading and title == heading, (number, heading, title)
        facts.append(
            {
                "record_key": f"classes.{heading.lower()}",
                "component_key": "core_traits",
                "fact": {"family": PRIMARY, **abilities(value.group(1))},
                "source": {
                    "file": CLASSES,
                    # 1-based line of the Primary Ability label cell; the
                    # value cell is the next line.
                    "line": number,
                    "quotes": [line, lines[number]],
                },
            }
        )
    return facts


def prerequisite(lines: list[str]) -> dict[str, object]:
    (number,) = [n for n, s in enumerate(lines, start=1) if RULE.match(s)]
    assert lines[number - 3] == "### Prerequisites", lines[number - 3]
    m = RULE.match(lines[number - 1])
    assert m
    return {
        "record_key": RULE_KEY[0],
        "component_key": RULE_KEY[1],
        "fact": {
            "family": PREREQUISITE,
            "minimum_score": int(m.group(1)),
            "of_new_class": m.group(2) == "the new class",
            "of_current_classes": m.group(3) == "your current classes",
        },
        "source": {
            "file": CREATION,
            "line": number,
            "quote": lines[number - 1],
            # The rule's own sentence; the example after it stays prose.
            "clause": m.group(0).rstrip(),
        },
    }


def overview_cells(lines: list[str]) -> list[int]:
    """The Class Overview table's Primary Ability cells (its third column)."""
    start = lines.index("**Class Overview**")
    end = lines.index("</table>", start)
    out, column = [], 0
    for number in range(start + 1, end + 1):
        line = lines[number - 1].strip()
        if line == "<tr>":
            column = 0
        elif line.startswith("<td>"):
            column += 1
            if column == 3:
                out.append(number)
    return out


def main() -> None:
    classes = (REPO / SOURCES / CLASSES).read_text(encoding="utf-8").splitlines()
    creation = (REPO / SOURCES / CREATION).read_text(encoding="utf-8").splitlines()
    facts = [*primary_abilities(classes), prerequisite(creation)]
    oracle = json.loads((REPO / ORACLE).read_text(encoding="utf-8"))
    comps = {
        (c["record_key"], c["semantic_key"]): c
        for c in oracle["representation"]["components"]
    }
    for f in facts:
        comp = comps[(f["record_key"], f["component_key"])]
        assert not [x for x in comp["facts"] if x["family"] in (PRIMARY, PREREQUISITE)]
    assert comps[RULE_KEY]["handling"] == "prose_bound" and not comps[RULE_KEY]["facts"]
    reviewed = json.loads((HERE / "reviewed.json").read_text(encoding="utf-8"))
    reviewed["left_prose_bound"].insert(
        0,
        {
            "file": CREATION,
            "lines": overview_cells(creation),
            "why": "the Class Overview table's Primary Ability column restates "
            "each class's Core Traits row; it stays prose, and validate_c15.py "
            "asserts all twelve agree with the typed rows",
        },
    )
    candidate = {
        "candidate_id": "15d-C15-multiclass-prerequisites",
        "status": "RAW CANDIDATE: not accepted, minted, recorded or published",
        "anchored_successor_sha256": sha(REPO / ORACLE),
        "baseline": {
            "successor": "C14",
            "oracle": Path(ORACLE).name,
            "release_version": oracle["release_binding"]["release_version"],
            "projection": C14_PROJECTION,
            "schema": oracle["representation_schema"]["version"],
            "code_revision": "88d13cbf",
        },
        "schema_delta": {
            "to": "5d-representation-schema-27",
            "new_families": [PRIMARY, PREREQUISITE],
        },
        "pins": {
            ORACLE: sha(REPO / ORACLE),
            f"{SOURCES}/{CLASSES}": sha(REPO / SOURCES / CLASSES),
            f"{SOURCES}/{CREATION}": sha(REPO / SOURCES / CREATION),
        },
        "facts": facts,
        "handling_moves": [
            {
                "record_key": RULE_KEY[0],
                "component_key": RULE_KEY[1],
                "from": "prose_bound",
                "to": "mixed",
            }
        ],
    }
    candidate.update(reviewed)
    (HERE / "c15.json").write_text(
        json.dumps(candidate, indent=1, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(len(facts), "facts")


if __name__ == "__main__":
    main()
