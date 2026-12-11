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
NEW_FAMILIES = [
    "effect_lasts",
    "check_ability_option",
    "feature_uses",
    "effect_ends_early",
    "effect_extension",
    "effect_maximum_duration",
]
NEW_VOCABULARY = {
    "EffectExtensionMeans": [
        "attack_roll_against_enemy",
        "bonus_action",
        "force_enemy_saving_throw",
    ]
}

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
USES = re.compile(
    r"^You can enter your Rage the number of times shown for your (\w+) level in "
    r"the (\w+) column of the \1 Features table\. You regain (one) expended use "
    r"when you finish a (Short) Rest, and you regain (all) expended uses when you "
    r"finish a (Long) Rest\.$"
)
ENDS = re.compile(r"it ends early if you don (\w+) armor or have the (\w+) condition")
EXTEND = re.compile(
    r"If your Rage is still active on your (next) turn, you can extend the Rage "
    r"for another round by doing one of the following:"
)
#: The three printed means, read as written, to their closed members. The
#: member names restate each line; nothing else maps to them.
MEANS = {
    "Make an attack roll against an enemy.": "attack_roll_against_enemy",
    "Force an enemy to make a saving throw.": "force_enemy_saving_throw",
    "Take a Bonus Action to extend your Rage.": "bonus_action",
}
RENEW = re.compile(
    r"^Each time the Rage is extended, it lasts until the (end|start) of your "
    r"(next) turn\."
)
CAP = re.compile(r"You can maintain a Rage for up to (\d+) (minute)s\.$")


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


def source(line: int, lines: list[str], clause: str) -> dict:
    quote = lines[line - 1]
    assert clause in quote, (clause, quote)
    return {"file": CLASSES, "line": line, "quote": quote, "clause": clause}


def fact(
    record: str,
    comp: str,
    payload: dict,
    line: int,
    lines: list[str],
    clause: str,
    more: tuple[tuple[int, str], ...] = (),
):
    """One typed fact. ``more`` names the further lines a fact printed across
    several sentences is read from (Rage's extension), each with its clause."""
    out = {
        "record_key": record,
        "component_key": comp,
        "fact": payload,
        "source": source(line, lines, clause),
    }
    if more:
        out["more_sources"] = [source(n, lines, c) for n, c in more]
    return out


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

    n = find(lines, USES, rage_h)
    m = USES.match(lines[n - 1])
    assert m and m.group(1) == "Barbarian"
    payload = {
        "family": "feature_uses",
        # The Rages column is the Barbarian table's progression_entry rows.
        "count_from": {
            "record_key": "classes.barbarian",
            "component_key": "progression",
        },
        "entitlement_key": m.group(2).lower(),
        # "the number of times": each entry is one time, so it spends one use.
        "expended_per_use": 1,
        "regain": [
            {"on": f"{m.group(4).lower()}_rest", "uses": 1, "all_uses": False},
            {"on": f"{m.group(6).lower()}_rest", "uses": None, "all_uses": True},
        ],
    }
    assert (m.group(3), m.group(5)) == ("one", "all")
    facts.append(fact(RAGE, "rage", payload, n, lines, m.group(0)))

    n = find(lines, ENDS, rage_h)
    m = ENDS.search(lines[n - 1])
    assert m
    payload = {
        "family": "effect_ends_early",
        "when": [
            {"dons_armor": m.group(1).lower(), "has_condition": None},
            {"dons_armor": None, "has_condition": m.group(2).lower()},
        ],
    }
    facts.append(fact(RAGE, "duration", payload, n, lines, m.group(0)))

    n = find(lines, EXTEND, rage_h)
    m = EXTEND.search(lines[n - 1])
    assert m
    bullets = [(i, lines[i - 1].removeprefix("- ")) for i in range(n + 1, n + 6)]
    means = [(i, text) for i, text in bullets if text in MEANS]
    assert [t for _, t in means] == list(MEANS), means
    r = find(lines, RENEW, rage_h)
    renew = RENEW.match(lines[r - 1])
    assert renew and r == means[-1][0] + 2
    payload = {
        "family": "effect_extension",
        "on_turn": m.group(1),
        "turn_of": "subject",
        "by_one_of": [MEANS[t] for _, t in means],
        "lasts": {
            "until": f"{renew.group(1)}_of_turn",
            "turn": renew.group(2),
            "turn_of": "subject",
        },
    }
    more = (*means, (r, renew.group(0)))
    facts.append(fact(RAGE, "duration", payload, n, lines, m.group(0), more))

    n = find(lines, CAP, rage_h)
    m = CAP.search(lines[n - 1])
    assert m
    payload = {
        "family": "effect_maximum_duration",
        "span": {"amount": int(m.group(1)), "unit": m.group(2), "or_until": None},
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
    # The column the uses count from holds rows of that key in C16.
    (uses,) = [f["fact"] for f in facts if f["fact"]["family"] == "feature_uses"]
    column = comps[tuple(uses["count_from"].values())]
    assert any(
        x["family"] == "progression_entry"
        and x["entitlement_key"] == uses["entitlement_key"]
        for x in column["facts"]
    )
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
            "new_vocabulary": NEW_VOCABULARY,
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
