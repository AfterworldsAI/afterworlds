"""CRD Issue 15d -- independent checks of raw candidate C16.

REVIEW MATERIAL ONLY. Standard library only; shares no code with
``derive_c16.py``. Re-reads every source line itself, with its own patterns,
and writes ``validation.json``. Exits non-zero on any failed check.

    python review-15d-m1/candidate-c16/validate_c16.py
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
SRC = REPO / "docs/sources/community/dnd-5e-srd-markdown"
CAND = json.loads((HERE / "c16.json").read_text(encoding="utf-8"))
RESULTS: list[dict[str, object]] = []


def check(name: str, ok: bool, detail: object = None) -> None:
    RESULTS.append({"check": name, "passed": bool(ok), "detail": detail})


def lines(file: str) -> list[str]:
    return (SRC / file).read_text(encoding="utf-8").splitlines()


def num(s: str) -> int:
    return int(s.replace(",", ""))


def cr_value(s: str) -> Fraction:
    return Fraction(s)


def main() -> None:
    for rel, digest in CAND["pins"].items():
        got = hashlib.sha256((REPO / rel).read_bytes()).hexdigest()
        check(f"pin {rel}", got == digest, got)
    facts = CAND["facts"]
    check(
        "336 facts on 336 distinct profiles",
        len(facts) == 336
        and len({(f["record_key"], f["component_key"]) for f in facts}) == 336,
    )

    # The table, read with this script's own pattern: rows of four cells.
    mon = lines("monsters.md")
    head = mon.index("**Experience Points by Challenge Rating**")
    cells = [
        c
        for c in (
            re.sub(r"</?td>", "", s).strip()
            for s in mon[head : mon.index("</table>", head)]
        )
        if c and "<" not in c and not c.startswith("**")
    ]
    table: dict[str, set[int]] = {}
    for i in range(0, len(cells), 2):
        table[cells[i]] = {num(v) for v in cells[i + 1].split(" or ")}
    check(
        "table: 34 CR rows, 0 through 30",
        len(table) == 34 and table["0"] == {0, 10} and table["30"] == {155000},
        sorted(table, key=cr_value),
    )
    check(
        "table agrees with the candidate's copy",
        {k: sorted(v) for k, v in table.items()} == CAND["xp_table"]["rows"],
    )
    order = sorted(table, key=cr_value)

    # Each fact against its own quoted line, re-parsed here.
    pat = re.compile(r"\*\*CR\*\* (\S+) \((.+?)\)$")
    differs, cr0, none, reversed_, lair = [], {0: 0, 10: 0}, [], [], []
    bad = []
    for f in facts:
        src = f["source"]
        text = lines(src["file"])[src["line"] - 1]
        m = pat.fullmatch(text)
        if text != src["quote"] or not m:
            bad.append((src, "quote"))
            continue
        cr, inner = m.groups()
        xp_part, pb_part = inner.split("; PB ")
        values = re.findall(r"[\d,]+", xp_part)
        printed_xp = num(values[0])
        printed_lair = num(values[1]) if len(values) == 2 else None
        if xp_part.endswith(" XP"):
            reversed_.append(f["record_key"])
        fact = f["fact"]
        if (fact["experience_points"], fact["in_lair"]) != (printed_xp, printed_lair):
            bad.append((src, fact))
        if f["printed"] != {"challenge_rating": cr, "proficiency_bonus": pb_part}:
            bad.append((src, "printed"))
        if cr == "None":
            none.append(f["record_key"])
            if printed_xp != 0 or printed_lair is not None:
                bad.append((src, "none"))
            continue
        if printed_xp not in table[cr]:
            differs.append([f["record_key"], cr, printed_xp, sorted(table[cr])])
        if cr == "0":
            cr0[printed_xp] += 1
        if printed_lair is not None:
            lair.append(f["record_key"])
            nxt = order[order.index(cr) + 1]
            if printed_lair not in table[nxt]:
                bad.append((src, "lair not next row"))
    check("every fact equals its own quoted CR line", not bad, bad[:5])
    check(
        "exactly one printed XP differs from the table: the Archmage, 8,000 vs 8,400",
        differs == [["monsters.mages.archmage", "12", 8000, [8400]]],
        differs,
    )
    conflict = CAND["source_conflicts_for_owner"]
    check(
        "the conflict is listed for the Owner, undecided",
        [c["record_key"] for c in conflict] == ["monsters.mages.archmage"]
        and conflict[0]["outcomes"] == {"stat_block": 8000, "table": 8400}
        and conflict[0]["status"].startswith("undecided"),
    )
    check("CR 0: 27 print 10 and 3 print 0", cr0 == {0: 3, 10: 27}, cr0)
    check(
        "CR None: five creatures made by magic, each XP 0",
        sorted(none)
        == [
            "magic_items.mysterious_deck.avatar_of_death",
            "spells.animate_objects.animated_object",
            "spells.find_steed.otherworldly_steed",
            "spells.giant_insect.giant_insect",
            "spells.summon_dragon.draconic_spirit",
        ],
        none,
    )
    check("four lines print the value before 'XP'", len(reversed_) == 4, reversed_)
    check(
        "27 in-lair alternatives, each the next CR row's XP", len(lair) == 27, len(lair)
    )

    # Sweep: every CR line in the sources is typed, and every XP mention is
    # typed or listed by the candidate.
    typed = {(f["source"]["file"], f["source"]["line"]) for f in facts}
    cr_lines, xp_lines, lair_lines = set(), set(), set()
    for path in sorted(SRC.glob("*.md")):
        for n, s in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if s.startswith("**CR**"):
                cr_lines.add((path.name, n))
            if re.search(r"\bXP\b|Experience Point", s):
                xp_lines.add((path.name, n))
            if re.search(r"(?i)\blair\b", s) and not s.startswith("**CR**"):
                lair_lines.add((path.name, n))
    check(
        "every printed CR line is typed",
        cr_lines == typed,
        sorted(cr_lines ^ typed)[:5],
    )
    listed = {
        (g["file"], n)
        for k in ("left_prose_bound", "not_in_this_candidate")
        for g in CAND[k]
        if "file" in g
        for n in g["lines"]
    }
    check(
        "every XP line is a typed CR line or listed",
        xp_lines == typed | listed and not typed & listed,
        sorted(xp_lines ^ (typed | listed))[:5],
    )
    outside = sorted(x for x in lair_lines if x[0] != "monsters-A-Z.md")
    check(
        "no lair rule: outside stat blocks 'lair' appears only in Find the Path",
        outside == [("spells.md", 2405)],
        outside,
    )
    places = sorted(
        x
        for x in lair_lines
        if x[0] == "monsters-A-Z.md"
        and not re.search(r"in Lair\)", lines(x[0])[x[1] - 1])
    )
    check(
        "every other 'lair' is a usage line ('in Lair)') or one of two traits "
        "naming the lair as a place (Lich, Mummy Lord); none defines it",
        places == [("monsters-A-Z.md", 10694), ("monsters-A-Z.md", 12024)],
        places,
    )

    # The Gameplay Toolbox examples' per-creature XP agree with the facts.
    by_name = {f["record_key"].rsplit(".", 1)[1]: f["fact"] for f in facts}
    examples = {
        "bugbear_warrior": 200,
        "giant_wasp": 100,
        "giant_rat": 25,
        "druid": 450,
        "stirge": 25,
        "wight": 700,
        "warhorse_skeleton": 100,
        "skeleton": 50,
        "adult_red_dragon": 18000,
        "fire_giant": 5000,
    }
    got = {k: by_name[k]["experience_points"] for k in examples}
    check("Gameplay Toolbox encounter examples agree", got == examples, got)

    out = {"passed": all(r["passed"] for r in RESULTS), "checks": RESULTS}
    (HERE / "validation.json").write_text(
        json.dumps(out, indent=1, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(sum(r["passed"] for r in RESULTS), "/", len(RESULTS), "passed")
    for r in RESULTS:
        if not r["passed"]:
            print("FAILED", r["check"], r["detail"])
    sys.exit(0 if out["passed"] else 1)


if __name__ == "__main__":
    main()
