"""CRD Issue 15d -- derive raw candidate C14 (the Character Advancement table).

REVIEW MATERIAL ONLY: accepts, records and changes nothing. Standard library
only, so it reads no project code. Run from the checkout's root:

    python review-15d-m1/candidate-c14/derive_c14.py

Reads the pinned SRD source and the recorded C13 successor and writes
``c14.json``: every number in it is parsed from the source lines it quotes,
never typed here. ``validate_c14.py`` checks the result independently.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
SOURCES = "docs/sources/community/dnd-5e-srd-markdown"
NAME = "character-creation.md"
ORACLE = (
    "src/afterworlds/ingestion/mechanical/oracles/"
    "srd-5-2-1-corpus-8781d4e0-a3b-c13.json"
)
RECORD, COMPONENT = "character_creation.level_advancement", "character_advancement"
FAMILY = "character_advancement_row"
CELL = re.compile(r"^\s*<td>([^<]+)</td>$")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    lines = (REPO / SOURCES / NAME).read_text(encoding="utf-8").splitlines()
    start = lines.index("**Character Advancement**")
    end = lines.index("</table>", start)
    facts = []
    for number in range(start, end):
        if lines[number].strip() != "<tr>" or not CELL.match(lines[number + 1]):
            continue  # the header row holds <th> cells
        cells = [CELL.match(lines[number + i]) for i in (1, 2, 3)]
        assert all(cells) and lines[number + 4].strip() == "</tr>", number
        level, xp, bonus = (c.group(1) for c in cells if c)
        assert bonus.startswith("+"), bonus
        facts.append(
            {
                "record_key": RECORD,
                "component_key": COMPONENT,
                "fact": {
                    "family": FAMILY,
                    "level": int(level),
                    "experience_points": int(xp.replace(",", "")),
                    "proficiency_bonus": int(bonus[1:]),
                },
                "source": {
                    "file": NAME,
                    # 1-based line of the row's Level cell; the Experience
                    # Points and Proficiency Bonus cells are the next two.
                    "line": number + 2,
                    "quotes": [lines[number + i] for i in (1, 2, 3)],
                },
            }
        )
    oracle = json.loads((REPO / ORACLE).read_text(encoding="utf-8"))
    (component,) = (
        c
        for c in oracle["representation"]["components"]
        if (c["record_key"], c["semantic_key"]) == (RECORD, COMPONENT)
    )
    assert component["handling"] == "prose_bound" and not component["facts"]
    candidate = {
        "candidate_id": "15d-C14-character-advancement",
        "status": "RAW CANDIDATE: not accepted, minted, recorded or published",
        "anchored_successor_sha256": sha(REPO / ORACLE),
        "baseline": {
            "successor": "C13",
            "oracle": Path(ORACLE).name,
            "release_version": oracle["release_binding"]["release_version"],
            "projection": "9b87c94e-e818-5e4f-9e2a-04f0271c427f",
            "schema": oracle["representation_schema"]["version"],
            "code_revision": "1378b1dd",
        },
        "schema_delta": {
            "to": "5d-representation-schema-26",
            "new_families": [FAMILY],
        },
        "pins": {
            ORACLE: sha(REPO / ORACLE),
            f"{SOURCES}/{NAME}": sha(REPO / SOURCES / NAME),
        },
        "facts": facts,
        "handling_moves": [
            {
                "record_key": RECORD,
                "component_key": COMPONENT,
                "from": "prose_bound",
                "to": "mixed",
            }
        ],
    }
    candidate.update(json.loads((HERE / "reviewed.json").read_text(encoding="utf-8")))
    (HERE / "c14.json").write_text(
        json.dumps(candidate, indent=1, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(len(facts), "facts on", RECORD, COMPONENT)


if __name__ == "__main__":
    main()
