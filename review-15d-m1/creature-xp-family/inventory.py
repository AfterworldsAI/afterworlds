"""CRD Issue 15d: inventory of every C16 creature template's printed
Experience Points against its source stat block, flagging any wording about
0 Hit Points, death, revival or destruction for manual lifecycle review.

Usage: python inventory.py <repo root>   (stdlib only; writes inventory.json
and prints the flagged rows)."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
ORACLE = (
    ROOT / "src/afterworlds/ingestion/mechanical/oracles"
    / "srd-5-2-1-corpus-8781d4e0-a3b-c16.json"
)
SNAPSHOT = ROOT / "docs/sources/community/dnd-5e-srd-markdown"
HEADING = re.compile(r"#{2,4} (.+?)\s*$")
ENTRY = re.compile(r"\*\*_(.+?)\._\*\*")
#: A stat block's own sub-headings, part of the block above them.
SECTIONS = {"Traits", "Actions", "Bonus Actions", "Reactions", "Legendary Actions"}
#: ``monsters.md`` "Experience Points by Challenge Rating" (lines 209-).
TABLE: dict[str, tuple[int, ...]] = {
    "0": (0, 10), "1/8": (25,), "1/4": (50,), "1/2": (100,), "1": (200,),
    "2": (450,), "3": (700,), "4": (1100,), "5": (1800,), "6": (2300,),
    "7": (2900,), "8": (3900,), "9": (5000,), "10": (5900,), "11": (7200,),
    "12": (8400,), "13": (10000,), "14": (11500,), "15": (13000,),
    "16": (15000,), "17": (18000,), "18": (20000,), "19": (22000,),
    "20": (25000,), "21": (33000,), "22": (41000,), "23": (50000,),
    "24": (62000,), "25": (75000,), "26": (90000,), "27": (105000,),
    "28": (120000,), "29": (135000,), "30": (155000,),
}
CR_LINE = re.compile(r"\*\*CR\*\* ([^\n]+)")
# Wording that can revive, delay, replace or condition death at 0 HP.
LIFECYCLE = re.compile(
    r"0 Hit Points|\bdies\b|\bdie\b|\bdeath\b|destroyed|revive|regain|"
    r"Regeneration|Rejuvenation|Fortitude|Relentless|reverts?|instead|"
    r"re-?form|resurrect|Hit Points? (?:to|of) 1\b",
    re.IGNORECASE,
)


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def blocks() -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for name in ("animals.md", "monsters-A-Z.md"):
        current: list[str] | None = None
        for line in (SNAPSHOT / name).read_text(encoding="utf-8").splitlines():
            found = HEADING.match(line)
            if found and found.group(1) not in SECTIONS:
                current = out.setdefault(slug(found.group(1)), [])
                continue
            if current is not None:
                current.append(line)
    return out


def main() -> None:
    oracle = json.loads(ORACLE.read_text(encoding="utf-8"))
    text = blocks()
    rows = []
    for c in oracle["representation"]["components"]:
        xp = [
            f for f in c["facts"] if f.get("family") == "creature_experience_points"
        ]
        if not xp:
            continue
        body = "\n".join(text.get(c["semantic_key"], []))
        cr = CR_LINE.search(body)
        hits = sorted({m.group(0) for m in LIFECYCLE.finditer(body)})
        lines = [
            ln.strip()
            for ln in body.splitlines()
            if LIFECYCLE.search(ln)
        ]
        rows.append(
            {
                "record_key": c["record_key"],
                "stem": c["semantic_key"],
                "facts": [(f["experience_points"], f["in_lair"]) for f in xp],
                "cr_line": cr.group(1) if cr else None,
                "source_found": bool(body),
                "lifecycle_hits": hits,
                "lifecycle_lines": lines,
            }
        )
    out = Path(__file__).with_name("inventory.json")
    out.write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
    print(len(rows), "templates with a printed XP fact")
    print("no source block:", [r["record_key"] for r in rows if not r["source_found"]])
    print("multiple facts:", [r["record_key"] for r in rows if len(r["facts"]) != 1])
    print("lair:", [r["record_key"] for r in rows if any(f[1] for f in r["facts"])])
    print("zero:", [r["record_key"] for r in rows if any(f[0] < 1 for f in r["facts"])])
    for r in rows:
        # Four dragon blocks print "(450 XP; ...)" rather than "(XP 450; ...)".
        m = re.match(
            r"(\S+) \((?:XP )?([\d,]+)(?: XP)?(?:, or ([\d,]+) in lair)?;",
            r["cr_line"] or "",
        )
        if m is None:
            r["check"] = "no CR line"
            continue
        cr, xp, lair = m.group(1), int(m.group(2).replace(",", "")), m.group(3)
        lair_xp = int(lair.replace(",", "")) if lair else None
        r["cr"] = cr
        fact = r["facts"][0]
        r["check"] = (
            "oracle!=source"
            if (fact[0], fact[1]) != (xp, lair_xp)
            else "table!=printed"
            if xp not in TABLE.get(cr, ())
            else "ok"
        )
    print("checks:", {c: sum(r.get("check") == c for r in rows) for c in
                      {r.get("check") for r in rows}})
    print("mismatch:", [(r["record_key"], r["cr_line"]) for r in rows
                        if r.get("check") not in ("ok", None, "no CR line")])
    out.write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
    flagged = [r for r in rows if r["lifecycle_hits"]]
    print(len(flagged), "flagged for lifecycle review")
    # Corpus-side pass: every named entry outside Actions/Legendary Actions
    # (traits, reactions, bonus actions), reviewed once by name in FAMILY.md.
    names: dict[str, list[str]] = {}
    for c in oracle["representation"]["components"]:
        if not any(
            f.get("family") == "creature_experience_points" for f in c["facts"]
        ):
            continue
        section = None
        for ln in text.get(c["semantic_key"], []):
            if found := HEADING.match(ln):
                section = found.group(1)
            if section in ("Actions", "Legendary Actions"):
                continue
            for entry in ENTRY.findall(ln):
                names.setdefault(entry, []).append(c["record_key"])
    Path(__file__).with_name("entry-names.md").write_text(
        "\n".join(
            ["# Trait, reaction and bonus-action names (generated)", ""]
            + [f"- {n} ({len(k)}): {', '.join(k)}" for n, k in sorted(names.items())]
        ),
        encoding="utf-8",
    )
    print(len(names), "distinct trait/reaction/bonus-action names")
    review = ["# Flagged lines (generated; reviewed in FAMILY.md)", ""]
    for r in flagged:
        review.append(f"## {r['record_key']} — {r['cr_line']}")
        review += [f"- {ln[:400]}" for ln in r["lifecycle_lines"]]
        review.append("")
    Path(__file__).with_name("flagged.md").write_text(
        "\n".join(review), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
