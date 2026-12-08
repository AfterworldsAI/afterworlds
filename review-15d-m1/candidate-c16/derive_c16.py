"""CRD Issue 15d -- derive raw candidate C16 (fixed creature Experience Points).

REVIEW MATERIAL ONLY: accepts, records and changes nothing. Standard library
only, so it reads no project code. Run from the checkout's root:

    python review-15d-m1/candidate-c16/derive_c16.py

Reads the pinned SRD sources, the C10 stat-block correspondence (which places
each of the 336 creature stat blocks on its record and profile component) and
the recorded C15 successor, and writes ``c16.json``. Every number in it is
parsed from the CR line it quotes, never typed here. ``validate_c16.py`` checks
the result independently.
"""

from __future__ import annotations

import collections
import hashlib
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
SOURCES = "docs/sources/community/dnd-5e-srd-markdown"
ORACLE = (
    "src/afterworlds/ingestion/mechanical/oracles/"
    "srd-5-2-1-corpus-8781d4e0-a3b-c15.json"
)
C15_PROJECTION = "82d3eacc-a0b8-5110-98eb-d747789e942b"
#: The C10 correspondence: one row per creature stat block, with its record,
#: profile component, batch and stat-block line range.
CORRESPONDENCE = (
    ".claude/review-notes/issue-211-creature-speed/candidate-c10/correspondence.json"
)
FAMILY = "creature_experience_points"
#: Both printed orders: "(XP 450; PB +2)" and, on four official lines,
#: "(450 XP; PB +2)". The in-lair alternative follows the XP.
CR_LINE = re.compile(
    r"^\*\*CR\*\* (?P<cr>\d+(?:/\d+)?|None) "
    r"\((?:XP (?P<xp>[\d,]+)|(?P<xp_after>[\d,]+) XP)"
    r"(?:, or (?P<lair>[\d,]+) in lair)?; PB (?P<pb>[^)]+)\)$"
)
#: Monsters > Experience Points by Challenge Rating (``monsters.md``), read
#: from the table's cells below, never typed.
TABLE_FILE = "monsters.md"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def number(text: str) -> int:
    assert re.fullmatch(r"\d{1,3}(?:,\d{3})*", text), text
    return int(text.replace(",", ""))


def xp_table(lines: list[str]) -> dict[str, list[int]]:
    """CR -> the XP values its cell prints ("0 or 10" prints two)."""
    start = lines.index("**Experience Points by Challenge Rating**")
    end = lines.index("</table>", start)
    cells = [
        m.group(1)
        for line in lines[start:end]
        if (m := re.fullmatch(r"\s*<td>([^<]+)</td>", line))
    ]
    assert len(cells) % 2 == 0
    out: dict[str, list[int]] = {}
    for cr, xp in zip(cells[::2], cells[1::2], strict=True):
        assert cr not in out, cr
        out[cr] = [number(v) for v in xp.split(" or ")]
    return out


def ordered(table: dict[str, list[int]]) -> list[str]:
    def value(cr: str) -> float:
        a, _, b = cr.partition("/")
        return int(a) / int(b or 1)

    return sorted(table, key=value)


def facts(
    rows: list[dict[str, object]], table: dict[str, list[int]]
) -> list[dict[str, object]]:
    crs = ordered(table)
    out = []
    for row in rows:
        file = str(row["file"])
        first, last = row["stat_block_lines"]  # type: ignore[misc]
        lines = (REPO / SOURCES / file).read_text(encoding="utf-8").splitlines()
        hits = [n for n in range(first, last + 1) if lines[n - 1].startswith("**CR**")]
        assert len(hits) == 1, (row["record_key"], hits)
        (line,) = hits
        quote = lines[line - 1]
        m = CR_LINE.match(quote)
        assert m, (file, line, quote)
        xp = number(m["xp"] or m["xp_after"])
        lair = number(m["lair"]) if m["lair"] else None
        cr = m["cr"]
        readings = []
        if m["xp_after"]:
            readings.append("printed_value_before_xp")
        if cr == "None":
            readings.append("no_challenge_rating")
        elif xp not in table[cr]:
            readings.append("printed_xp_differs_from_the_cr_table")
        elif len(table[cr]) > 1:
            readings.append(f"cr_{cr}_table_offers_{'_or_'.join(map(str, table[cr]))}")
        if lair is not None:
            readings.append("in_lair_alternative")
            nxt = crs[crs.index(cr) + 1]
            if lair not in table[nxt]:
                readings.append("in_lair_xp_not_the_next_cr_row")
        out.append(
            {
                "record_key": row["record_key"],
                "component_key": row["component_key"],
                "batch": row["batch"],
                "fact": {"family": FAMILY, "experience_points": xp, "in_lair": lair},
                "printed": {"challenge_rating": cr, "proficiency_bonus": m["pb"]},
                "readings": readings,
                "source": {"file": file, "line": line, "quote": quote},
            }
        )
    return out


def main() -> None:
    rows = json.loads((REPO / CORRESPONDENCE).read_text(encoding="utf-8"))
    assert len(rows) == 336
    monsters = (REPO / SOURCES / TABLE_FILE).read_text(encoding="utf-8").splitlines()
    table = xp_table(monsters)
    assert len(table) == 34, len(table)
    typed = facts(rows, table)
    oracle = json.loads((REPO / ORACLE).read_text(encoding="utf-8"))
    kinds = {r["semantic_key"]: r["kind"] for r in oracle["representation"]["records"]}
    comps = {
        (c["record_key"], c["semantic_key"]): c
        for c in oracle["representation"]["components"]
    }
    for f in typed:
        comp = comps[(f["record_key"], f["component_key"])]
        assert kinds[f["record_key"]] == "creature", f["record_key"]
        families = {x["family"] for x in comp["facts"]}
        assert "creature_size" in families and FAMILY not in families, f
        assert comp["handling"] == "mixed", f
    assert len({(f["record_key"], f["component_key"]) for f in typed}) == 336
    reviewed = json.loads((HERE / "reviewed.json").read_text(encoding="utf-8"))
    files = sorted({str(r["file"]) for r in rows} | {TABLE_FILE})
    candidate = {
        "candidate_id": "15d-C16-creature-experience-points",
        "status": "RAW CANDIDATE: not accepted, minted, recorded or published",
        "anchored_successor_sha256": sha(REPO / ORACLE),
        "baseline": {
            "successor": "C15",
            "oracle": Path(ORACLE).name,
            "release_version": oracle["release_binding"]["release_version"],
            "projection": C15_PROJECTION,
            "schema": oracle["representation_schema"]["version"],
            "code_revision": "b26fd11d",
        },
        "schema_delta": {
            "to": "5d-representation-schema-28",
            "new_families": [FAMILY],
        },
        "pins": {
            ORACLE: sha(REPO / ORACLE),
            CORRESPONDENCE: sha(REPO / CORRESPONDENCE),
            **{f"{SOURCES}/{f}": sha(REPO / SOURCES / f) for f in files},
        },
        "xp_table": {"file": TABLE_FILE, "rows": table},
        "facts": typed,
        "counts": {
            "facts": len(typed),
            "by_batch": dict(
                sorted(collections.Counter(f["batch"] for f in typed).items())
            ),
            "readings": dict(
                sorted(
                    collections.Counter(r for f in typed for r in f["readings"]).items()
                )
            ),
        },
        "handling_moves": [],
    }
    candidate.update(reviewed)
    (HERE / "c16.json").write_text(
        json.dumps(candidate, indent=1, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(len(typed), "facts", candidate["counts"])


if __name__ == "__main__":
    main()
