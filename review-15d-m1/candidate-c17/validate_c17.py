"""CRD Issue 15d -- independent checks of raw candidate C17.

REVIEW MATERIAL ONLY. Standard library only, and shares no code with
``derive_c17.py``: it reads the sources its own way. Run from the checkout's
root:

    python review-15d-m1/candidate-c17/validate_c17.py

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
CANDIDATE = json.loads((HERE / "c17.json").read_text(encoding="utf-8"))
CELL = re.compile(r"^\s*<td>([^<]*)</td>$")


def lines(name: str) -> list[str]:
    return (SRC / name).read_text(encoding="utf-8").splitlines()


def check(results: dict[str, object], name: str, ok: bool) -> None:
    results[name] = ok
    if not ok:
        (HERE / "validation.json").write_text(
            json.dumps(results, indent=1, sort_keys=True) + "\n", encoding="utf-8"
        )
        raise SystemExit(f"FAILED: {name}")


def section(text: list[str], title: str) -> range:
    """1-based line numbers of a feature: its heading to the next heading."""
    start = text.index(f"#### {title}") + 1
    end = start
    while end < len(text) and not text[end].startswith("#"):
        end += 1
    return range(start, end + 1)


def skill_table() -> dict[str, str]:
    """Playing the Game's Skills table: skill -> ability, both lower-cased."""
    text = lines("playing-the-game.md")
    start = text.index("**Skills**")
    end = text.index("</table>", start)
    out: dict[str, str] = {}
    for i in range(start, end):
        if text[i].strip() == "<tr>" and CELL.match(text[i + 1]):
            skill = CELL.match(text[i + 1]).group(1)  # type: ignore[union-attr]
            ability = CELL.match(text[i + 2]).group(1)  # type: ignore[union-attr]
            out[skill.lower()] = ability.lower()
    return out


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
        "anchored_successor_is_the_pinned_c16",
        CANDIDATE["anchored_successor_sha256"] == CANDIDATE["pins"][oracle_rel]
        and oracle_rel.endswith("-c16.json"),
    )
    text = lines("classes.md")
    rage, primal = section(text, "Level 1: Rage"), section(
        text, "Level 3: Primal Knowledge"
    )
    facts = CANDIDATE["facts"]
    by = {(f["component_key"], f["fact"]["family"]): f for f in facts}
    check(
        results,
        "nine_facts_on_four_components",
        len(facts) == 9
        and len({(f["record_key"], f["component_key"]) for f in facts}) == 4
        and len(by) == 8,
    )
    for f in facts:
        for src in [f["source"], *f.get("more_sources", [])]:
            check(
                results,
                f"quote:{f['component_key']}:{f['fact']['family']}:{src['line']}",
                src["file"] == "classes.md"
                and text[src["line"] - 1] == src["quote"]
                and src["clause"] in src["quote"]
                and src["line"]
                in (primal if f["record_key"].endswith("primal_knowledge") else rage),
            )

    entry = by[("rage", "action_economy")]
    check(
        results,
        "entry_is_a_bonus_action",
        "as a Bonus Action" in entry["source"]["quote"]
        and entry["fact"] == {"family": "action_economy", "cost": "bonus_action"},
    )

    advantage = [f for f in facts if f["component_key"] == "strength_advantage"]
    words = re.findall(
        r"\b(\w+) (checks|saving throws)\b", advantage[0]["source"]["quote"]
    )
    check(
        results,
        "strength_advantage_is_checks_and_saves",
        words == [("Strength", "checks"), ("Strength", "saving throws")]
        and sorted(f["fact"]["roll"]["context"] for f in advantage)
        == ["ability_check", "saving_throw"]
        and all(
            f["fact"]["state"] == "advantage"
            and f["fact"]["roll"]["actor"] == "subject"
            and f["fact"]["roll"]["ability"] == "strength"
            and set(f["fact"]["roll"]) == {"actor", "context", "ability"}
            for f in advantage
        ),
    )

    lasts = by[("duration", "effect_lasts")]
    check(
        results,
        "duration_is_end_of_the_raging_characters_next_turn",
        "lasts until the end of your next turn" in lasts["source"]["quote"]
        and lasts["fact"]["duration"]
        == {"until": "end_of_turn", "turn": "next", "turn_of": "subject"},
    )

    # Uses: re-read from the line, and the column found in C16 by this script.
    uses = by[("rage", "feature_uses")]
    line = uses["source"]["quote"]
    oracle = json.loads((REPO / oracle_rel).read_text(encoding="utf-8"))
    rows = [
        x
        for c in oracle["representation"]["components"]
        if (c["record_key"], c["semantic_key"]) == ("classes.barbarian", "progression")
        for x in c["facts"]
        if x["family"] == "progression_entry" and x["entitlement_key"] == "rages"
    ]
    check(
        results,
        "uses_count_from_the_rages_column_one_per_entry",
        "in the Rages column of the Barbarian Features table" in line
        and uses["fact"]["count_from"]
        == {"record_key": "classes.barbarian", "component_key": "progression"}
        and uses["fact"]["entitlement_key"] == "rages"
        and uses["fact"]["expended_per_use"] == 1
        and sorted(r["level"] for r in rows) == list(range(1, 21)),
    )
    check(
        results,
        "uses_regain_one_on_short_all_on_long",
        "You regain one expended use when you finish a Short Rest" in line
        and "you regain all expended uses when you finish a Long Rest" in line
        and uses["fact"]["regain"]
        == [
            {"on": "short_rest", "uses": 1, "all_uses": False},
            {"on": "long_rest", "uses": None, "all_uses": True},
        ],
    )

    ends = by[("duration", "effect_ends_early")]
    early = re.search(
        r"ends early if you don (\w+) armor or have the (\w+) condition",
        ends["source"]["quote"],
    )
    check(
        results,
        "early_end_types_both_alternatives",
        early is not None
        and ends["fact"]["when"]
        == [
            {"dons_armor": early.group(1).lower(), "has_condition": None},
            {"dons_armor": None, "has_condition": early.group(2).lower()},
        ]
        and early.groups() == ("Heavy", "Incapacitated"),
    )

    ext = by[("duration", "effect_extension")]
    lead = ext["source"]["line"]
    printed = [
        text[n - 1][2:]
        for n in range(lead + 1, lead + 6)
        if text[n - 1].startswith("- ")
    ]
    more = ext.get("more_sources", [])

    def says(member: str, line: str) -> bool:
        """Every word of the member is a word of its printed line."""
        return set(member.split("_")) <= set(re.findall(r"[a-z]+", line.lower()))

    check(
        results,
        "extension_window_means_and_renewal",
        "If your Rage is still active on your next turn" in ext["source"]["quote"]
        and len(printed) == 3
        and [s["clause"] for s in more[:3]] == printed
        and len(ext["fact"]["by_one_of"]) == 3
        and all(
            says(m, line) == (i == j)
            for i, m in enumerate(ext["fact"]["by_one_of"])
            for j, line in enumerate(printed)
        )
        and more[3]["clause"]
        == "Each time the Rage is extended, it lasts until the end of your next turn."
        and ext["fact"]["on_turn"] == "next"
        and ext["fact"]["turn_of"] == "subject"
        and ext["fact"]["lasts"]
        == {"until": "end_of_turn", "turn": "next", "turn_of": "subject"},
    )

    cap = by[("duration", "effect_maximum_duration")]
    upto = re.search(r"for up to (\d+) (\w+)s\.$", cap["source"]["quote"])
    check(
        results,
        "cap_is_ten_minutes",
        upto is not None
        and cap["fact"]["span"]
        == {"amount": int(upto.group(1)), "unit": upto.group(2), "or_until": None}
        and upto.groups() == ("10", "minute"),
    )

    option = by[("primal_knowledge", "check_ability_option")]
    quote = option["source"]["quote"]
    listed = re.search(r"different ability: (.*?)\. When", quote)
    named = (
        sorted(w.lower() for w in re.findall(r"[A-Z][a-z]+", listed.group(1)))
        if listed
        else []
    )
    table = skill_table()
    check(
        results,
        "the_skills_table_lists_eighteen_skills",
        len(table) == 18 and table["athletics"] == "strength",
    )
    check(
        results,
        "primal_knowledge_names_five_non_strength_skills",
        "make it as a Strength check" in quote
        and "while your Rage is active" in quote
        and option["fact"]["ability"] == "strength"
        and option["fact"]["skills"] == named
        and len(named) == 5
        and all(s in table and table[s] != "strength" for s in named),
    )
    check(
        results,
        "while_active_is_the_typed_rage_component",
        option["fact"]["while_active"]
        == {"record_key": "classes.barbarian.rage", "component_key": "rage"}
        and entry["record_key"] == "classes.barbarian.rage",
    )

    # Every non-blank line of both features is typed, left prose or outside.
    typed = {
        s["line"] for f in facts for s in [f["source"], *f.get("more_sources", [])]
    }
    left = {n for g in CANDIDATE["left_prose_bound"] for n in g["lines"]}
    outside = {
        n
        for g in CANDIDATE["not_in_this_candidate"]
        if g.get("file") == "classes.md"
        for n in g["lines"]
    }
    swept = {n for n in [*rage, *primal] if text[n - 1].strip()}
    check(
        results,
        "every_line_of_both_features_is_accounted_for",
        swept == typed | left | (outside & swept) and not (left - typed) & outside,
    )
    # Every other Class line that names an active Rage is listed as outside.
    named = {
        n
        for n, line in enumerate(text, start=1)
        if re.search(r"\b(?:your|the) Rage\b|\bRage is active\b", line)
    }
    check(
        results,
        "every_other_line_naming_rage_is_listed_outside",
        named - swept == outside - swept and bool(named - swept),
    )
    # A typed line that also leaves prose names the clause it leaves.
    partial = {g["lines"][0] for g in CANDIDATE["left_prose_bound"] if "clause" in g}
    check(
        results,
        "partially_typed_lines_name_their_prose_clause",
        typed & left == partial
        and all(
            g["clause"] in text[g["lines"][0] - 1]
            for g in CANDIDATE["left_prose_bound"]
            if "clause" in g
        ),
    )
    moved = {(m["record_key"], m["component_key"]) for m in CANDIDATE["handling_moves"]}
    check(
        results,
        "three_rage_components_move_primal_knowledge_does_not",
        moved
        == {
            ("classes.barbarian.rage", "rage"),
            ("classes.barbarian.rage", "strength_advantage"),
            ("classes.barbarian.rage", "duration"),
        },
    )
    results["counts"] = {
        "feature_lines": len(swept),
        "typed_lines": sorted(typed),
        "left_prose_lines": sorted(left),
        "outside_lines": sorted(outside),
    }
    (HERE / "validation.json").write_text(
        json.dumps(results, indent=1, sort_keys=True) + "\n", encoding="utf-8"
    )
    print("all", sum(v is True for v in results.values()), "checks passed")


if __name__ == "__main__":
    main()
