"""CRD Issue 15d -- checks of raw candidate C14 (the Character Advancement table).

REVIEW MATERIAL ONLY: accepts, records and changes nothing. Standard library
only, and independent of ``derive_c14.py``. Run from the checkout's root:

    python review-15d-m1/candidate-c14/validate_c14.py

Asserts, and writes ``validation.json``:

* the pinned source file and the recorded C13 successor are the ones read;
* every fact quotes its three pinned lines, and each number is re-read here
  from its own line;
* the rows are levels 1 to 20, each once, in the one table of the SRD sources
  headed Level / Experience Points / Proficiency Bonus; thresholds rise
  strictly and the bonus never falls;
* the source's own restatements agree (level 1 has 0 XP and +2, level 10 has
  64,000 XP, level 20 has 355,000 XP, level 5 has +3), as do the Proficiency
  Bonus column of all twelve class tables and C13's accepted bands;
* the one component is held by C13, is ``prose_bound`` with no fact, and the
  family does not exist in C13;
* a sweep of every SRD source file for "XP" or "Experience Point" finds only
  creature stat-block lines and the lines listed as left prose, with no
  other; "milestone" does not occur.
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
XP = re.compile(r"\bXP\b|Experience Point")
HEADER = ["<th>Level</th>", "<th>Experience Points</th>", "<th>Proficiency Bonus</th>"]
PB_BANDS = ("play.proficiency.proficiency_bonus", "proficiency_bonus_bands")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def cell(line: str, pattern: str) -> int:
    match = re.fullmatch(rf"\s*<td>{pattern}</td>", line)
    assert match, (line, pattern)
    return int(match.group(1).replace(",", ""))


def said(lines: list[str], number: int, pattern: str) -> int:
    match = re.search(pattern, lines[number - 1])
    assert match, (number, pattern)
    return int(match.group(1).replace(",", ""))


def class_tables(lines: list[str]) -> list[dict[int, int]]:
    """Level -> Proficiency Bonus, from each class features table."""
    tables = []
    for i, line in enumerate(lines):
        if line.strip() != HEADER[0] or lines[i + 1].strip() != HEADER[2]:
            continue
        rows: dict[int, int] = {}
        j = i
        while lines[j].strip() != "</table>":
            if lines[j].strip() == "<tr>" and "<td>" in lines[j + 1]:
                level = cell(lines[j + 1], r"(\d+)")
                assert level not in rows
                rows[level] = cell(lines[j + 2], r"\+(\d+)")
            j += 1
        tables.append(rows)
    return tables


def main() -> None:
    candidate = json.loads((HERE / "c14.json").read_text(encoding="utf-8"))
    for name, pinned in candidate["pins"].items():
        assert sha(REPO / name) == pinned, f"{name} is not the pinned file"
    oracle_name = next(n for n in candidate["pins"] if n.endswith(".json"))
    assert candidate["anchored_successor_sha256"] == candidate["pins"][oracle_name]
    oracle = json.loads((REPO / oracle_name).read_text(encoding="utf-8"))
    assert oracle["representation_schema"]["version"] == candidate["baseline"]["schema"]
    components = {
        (c["record_key"], c["semantic_key"]): c
        for c in oracle["representation"]["components"]
    }
    (family,) = candidate["schema_delta"]["new_families"]
    assert family not in {
        f["family"]
        for c in components.values()
        for f in [*c["facts"], *(x for o in c["options"] for x in o["facts"])]
    }

    text = {
        p.name: p.read_text(encoding="utf-8").splitlines() for p in SOURCES.glob("*.md")
    }
    rows: dict[int, tuple[int, int]] = {}
    keys = set()
    for row in candidate["facts"]:
        source, fact = row["source"], row["fact"]
        lines = text[source["file"]]
        first = source["line"]
        assert lines[first - 1 : first + 2] == source["quotes"], first
        assert (
            lines[first - 2].strip() == "<tr>" and lines[first + 2].strip() == "</tr>"
        )
        assert fact == {
            "family": family,
            "level": cell(source["quotes"][0], r"(\d+)"),
            "experience_points": cell(source["quotes"][1], r"([\d,]+)"),
            "proficiency_bonus": cell(source["quotes"][2], r"\+(\d+)"),
        }, fact
        assert fact["level"] not in rows
        rows[fact["level"]] = (fact["experience_points"], fact["proficiency_bonus"])
        keys.add((row["record_key"], row["component_key"]))
    assert sorted(rows) == list(range(1, 21))
    thresholds = [rows[n][0] for n in range(1, 21)]
    bonuses = [rows[n][1] for n in range(1, 21)]
    assert all(a < b for a, b in zip(thresholds, thresholds[1:], strict=False))
    assert all(a <= b for a, b in zip(bonuses, bonuses[1:], strict=False))

    # The one table with this header, and every body row of it is typed.
    headed = [
        (name, i + 1)
        for name, lines in text.items()
        for i in range(len(lines) - 2)
        if [x.strip() for x in lines[i : i + 3]] == HEADER
    ]
    assert headed == [("character-creation.md", 660)], headed
    creation = text["character-creation.md"]
    title = creation.index("**Character Advancement**")
    end = creation.index("</table>", title)
    body = sum(
        creation[i].strip() == "<tr>" and "<td>" in creation[i + 1]
        for i in range(title, end)
    )
    assert body == len(candidate["facts"]) == 20
    assert all(title < r["source"]["line"] < end for r in candidate["facts"])

    # The source's own restatements.
    restated = {
        "level_1_has_0_xp": said(creation, 112, r"level 1 character has (\d+) XP")
        == rows[1][0],
        "level_1_bonus_is_2": said(creation, 175, r"\+(\d+) for a level 1 character")
        == rows[1][1],
        "level_10_has_64000_xp": said(creation, 839, r"level (\d+), you have") == 10
        and said(creation, 839, r"you have ([\d,]+) XP") == rows[10][0],
        "level_20_threshold_is_355000": said(creation, 843, r"above ([\d,]+) XP")
        == rows[20][0],
        "level_5_bonus_is_3": said(creation, 905, r"of a level (\d+) character") == 5
        and said(creation, 905, r"which is \+(\d+)") == rows[5][1],
    }
    assert all(restated.values()), restated
    tables = class_tables(text["classes.md"])
    assert len(tables) == 12
    by_level = {n: rows[n][1] for n in rows}
    assert all(t == by_level for t in tables)
    bands = [f for f in components[PB_BANDS]["facts"]]
    assert {f["family"] for f in bands} == {"proficiency_bonus_band"}

    def banded(level: int) -> int:
        (bonus,) = (
            f["bonus"]
            for f in bands
            if (f["minimum"] is None or f["minimum"] <= level) and level <= f["maximum"]
        )
        return int(bonus)

    assert all(banded(n) == by_level[n] for n in by_level)

    # The component.
    (key,) = keys
    assert components[key]["handling"] == "prose_bound" and not components[key]["facts"]
    assert candidate["handling_moves"] == [
        {
            "record_key": key[0],
            "component_key": key[1],
            "from": "prose_bound",
            "to": "mixed",
        }
    ]

    # Every XP clause is a creature stat-block line or is listed as left prose.
    stat_block = re.compile(candidate["stat_block_lines"]["pattern"])
    swept = {
        (name, number)
        for name, lines in text.items()
        for number, line in enumerate(lines, start=1)
        if XP.search(line)
    }
    blocks = {(n, i) for n, i in swept if stat_block.match(text[n][i - 1])}
    left = {
        (group["file"], line)
        for group in candidate["left_prose_bound"]
        for line in group["lines"]
    }
    assert not blocks & left
    assert swept == blocks | left, sorted(swept ^ (blocks | left))
    milestone = sum(
        "milestone" in line.lower() for lines in text.values() for line in lines
    )
    assert milestone == 0

    report = {
        "candidate_id": candidate["candidate_id"],
        "c14_sha256": sha(HERE / "c14.json"),
        "facts": len(candidate["facts"]),
        "component": "/".join(key),
        "rows": {
            str(n): {"experience_points": rows[n][0], "proficiency_bonus": rows[n][1]}
            for n in sorted(rows)
        },
        "restated_by_the_source": restated,
        "class_tables_agreeing": len(tables),
        "accepted_proficiency_bonus_bands_agree_for_levels_1_to_20": True,
        "sweep": {
            "xp_clauses": len(swept),
            "creature_stat_block_lines": dict(
                sorted(Counter(n for n, _ in blocks).items())
            ),
            "left_prose_bound": len(left),
            "typed_rows_hold_no_xp_wording": True,
            "milestone_occurrences": milestone,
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
