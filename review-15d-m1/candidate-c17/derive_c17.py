"""CRD Issue 15d -- derive raw candidate C17 (Rage and Primal Knowledge).

REVIEW MATERIAL ONLY: accepts, records and changes nothing. Standard library
only, so it reads no project code. Run from the checkout's root:

    python review-15d-m1/candidate-c17/derive_c17.py

Reads the pinned classes.md and the recorded C16 successor and writes
``c17.json``: every ability, cost, boundary and skill in it is parsed from the
source line it quotes, never typed here. ``validate_c17.py`` checks the result
independently.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
SOURCES = "docs/sources/community/dnd-5e-srd-markdown"
CLASSES = "classes.md"
ORACLE = (
    "src/afterworlds/ingestion/mechanical/oracles/"
    "srd-5-2-1-corpus-8781d4e0-a3b-c16.json"
)
C16_PROJECTION = "ef142713-f553-5673-8cc7-8317c0947081"
RAGE = "classes.barbarian.rage"
PRIMAL = "classes.barbarian.primal_knowledge"
NEW_FAMILIES = ["effect_lasts", "check_ability_option"]

ENTRY = re.compile(r"You can enter it as an? ([A-Z][a-z]+ [A-Z][a-z]+) if you aren't")
ADVANTAGE = re.compile(
    r"^_Strength Advantage\._ You have (Advantage) on (\w+) checks and (\w+) "
    r"saving throws\.$"
)
LASTS = re.compile(
    r"^_Duration\._ The Rage lasts until the (end|start) of your (next) turn"
)
OPTION = re.compile(
    r"(while your Rage is active), .*?you can make it as an? (\w+) check even if it "
    r"normally uses a different ability: ([A-Za-z, ]+)\."
)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def find(lines: list[str], pattern: re.Pattern[str], heading: str) -> int:
    """The 1-based line under ``heading`` that ``pattern`` matches, exactly once."""
    start = lines.index(heading)
    end = next(
        (i for i in range(start + 1, len(lines)) if lines[i].startswith("#")),
        len(lines),
    )
    (n,) = [i + 1 for i in range(start, end) if pattern.search(lines[i])]
    return n


def skills(listing: str) -> list[str]:
    """``A, B, C, or D`` -> [a, b, c, d], alphabetical as the family requires."""
    names = [s.strip().removeprefix("or ") for s in listing.split(",")]
    assert all(re.fullmatch(r"[A-Z][a-z]+", s) for s in names), names
    return sorted(s.lower() for s in names)


def fact(
    record: str, comp: str, payload: dict, line: int, lines: list[str], clause: str
):
    quote = lines[line - 1]
    assert clause in quote, (clause, quote)
    return {
        "record_key": record,
        "component_key": comp,
        "fact": payload,
        "source": {"file": CLASSES, "line": line, "quote": quote, "clause": clause},
    }


def main() -> None:
    lines = (REPO / SOURCES / CLASSES).read_text(encoding="utf-8").splitlines()
    rage_h, primal_h = "#### Level 1: Rage", "#### Level 3: Primal Knowledge"
    facts = []

    n = find(lines, ENTRY, rage_h)
    m = ENTRY.search(lines[n - 1])
    assert m
    cost = m.group(1).lower().replace(" ", "_")
    facts.append(
        fact(
            RAGE,
            "rage",
            {"family": "action_economy", "cost": cost},
            n,
            lines,
            f"You can enter it as a {m.group(1)}",
        )
    )

    n = find(lines, ADVANTAGE, rage_h)
    m = ADVANTAGE.match(lines[n - 1])
    assert m and m.group(2) == m.group(3)
    for context in ("ability_check", "saving_throw"):
        payload = {
            "family": "advantage",
            "state": m.group(1).lower(),
            "roll": {
                "actor": "subject",
                "context": context,
                "ability": m.group(2).lower(),
            },
        }
        facts.append(fact(RAGE, "strength_advantage", payload, n, lines, m.group(0)))

    n = find(lines, LASTS, rage_h)
    m = LASTS.match(lines[n - 1])
    assert m
    payload = {
        "family": "effect_lasts",
        # "your" next turn: the raging character's own.
        "duration": {
            "until": f"{m.group(1)}_of_turn",
            "turn": m.group(2),
            "turn_of": "subject",
        },
    }
    facts.append(fact(RAGE, "duration", payload, n, lines, m.group(0)))

    n = find(lines, OPTION, primal_h)
    m = OPTION.search(lines[n - 1])
    assert m and m.group(1) == "while your Rage is active"
    payload = {
        "family": "check_ability_option",
        "ability": m.group(2).lower(),
        "skills": skills(m.group(3)),
        "while_active": {"record_key": RAGE, "component_key": "rage"},
    }
    facts.append(fact(PRIMAL, "primal_knowledge", payload, n, lines, m.group(0)))

    oracle = json.loads((REPO / ORACLE).read_text(encoding="utf-8"))
    comps = {
        (c["record_key"], c["semantic_key"]): c
        for c in oracle["representation"]["components"]
    }
    for f in facts:
        comp = comps[(f["record_key"], f["component_key"])]
        assert f["fact"]["family"] not in [x["family"] for x in comp["facts"]], f
    # A prose_bound component that gains a fact becomes mixed; primal_knowledge
    # is already mixed (its skill choice).
    keys = dict.fromkeys((f["record_key"], f["component_key"]) for f in facts)
    moves = [
        {"record_key": r, "component_key": c, "from": "prose_bound", "to": "mixed"}
        for r, c in keys
        if comps[(r, c)]["handling"] == "prose_bound"
    ]
    assert all(not comps[(m["record_key"], m["component_key"])]["facts"] for m in moves)
    reviewed = json.loads((HERE / "reviewed.json").read_text(encoding="utf-8"))
    candidate = {
        "candidate_id": "15d-C17-rage-primal-knowledge",
        "status": "RAW CANDIDATE: not accepted, minted, recorded or published",
        "anchored_successor_sha256": sha(REPO / ORACLE),
        "baseline": {
            "successor": "C16",
            "oracle": Path(ORACLE).name,
            "release_version": oracle["release_binding"]["release_version"],
            "projection": C16_PROJECTION,
            "schema": oracle["representation_schema"]["version"],
            "code_revision": "8842d01f",
        },
        "schema_delta": {
            "to": "5d-representation-schema-29",
            "new_families": NEW_FAMILIES,
        },
        "pins": {
            ORACLE: sha(REPO / ORACLE),
            f"{SOURCES}/{CLASSES}": sha(REPO / SOURCES / CLASSES),
        },
        "facts": facts,
        "handling_moves": moves,
    }
    candidate.update(reviewed)
    (HERE / "c17.json").write_text(
        json.dumps(candidate, indent=1, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(len(facts), "facts,", len(moves), "handling moves")


if __name__ == "__main__":
    main()
