# ruff: noqa: E501  (pinned paths are stated whole)
"""CRD Issue 15d C29 -- independent source crosscheck of the candidate (stdlib).

REVIEW MATERIAL ONLY; writes ``reports/crosscheck.json`` and nothing else.

    python -I review-15d-m2/native-c29/crosscheck_c29.py

Shares no code with ``candidate/derive_c29.py``. It re-reads the SRD by
tokens (split the Senses value on its separators) rather than by the
candidate's grammar, and checks:

* **facts**: per Senses line, the multiset of (sense, range, unimpeded) equals
  the candidate's facts sourced to that line, on a component whose record is a
  creature and whose stat block heading names it;
* **leads**: the c28-source lane's own span matcher (read only), where it finds
  a unique span, names the candidate's span; every other case is listed with
  how the candidate resolved it;
* **passive perception**: recomputed from C27 and equal to the printed value;
* **route roster** (``review-15d-m2/preparation/turns/route.json``): each foe's
  grants, and that 11 of the 12 print Darkvision;
* the seven Darkvision exceptions, exactly.
"""

from __future__ import annotations

import collections
import hashlib
import importlib.util
import json
import re
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
SRD = REPO / "docs/sources/community/dnd-5e-srd-markdown"
C27 = (
    REPO
    / "src/afterworlds/ingestion/mechanical/oracles/srd-5-2-1-corpus-8781d4e0-a3b-c27.json"
)
CAND = HERE / "candidate/c29.json"
LEADS = HERE / "candidate/span_leads.json"
LANE = REPO / "review-15d-m2/c28-source/derive_c28_source.py"
ROUTE = REPO / "review-15d-m2/preparation/turns/route.json"
FILES = ("animals.md", "monsters-A-Z.md", "spells.md", "magic-items.md")
EXCEPTIONS = {
    ("monsters-A-Z.md", n) for n in (1155, 1317, 2414, 3529, 9668, 9922, 10605)
}
ROSTER = (
    "monsters.goblins.goblin_warrior",
    "monsters.goblins.goblin_boss",
    "monsters.bugbears.bugbear_warrior",
    "monsters.hobgoblins.hobgoblin_warrior",
    "monsters.hobgoblins.hobgoblin_captain",
    "monsters.ogre.ogre",
    "monsters.owlbear.owlbear",
    "monsters.ettin.ettin",
    "monsters.hill_giant.hill_giant",
    "animals.giant_frog",
    "animals.dire_wolf",
    "animals.wolf",
)


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def tokens(line: str) -> tuple[list[tuple[str, int, bool]], int]:
    value = line.split("**Senses**", 1)[1].replace("<br>", "").strip()
    head, _, pp = value.rpartition("Passive Perception ")
    grants = []
    for part in [p.strip() for p in re.split(r"[;,]", head) if p.strip()]:
        words = part.split(" ", 2)
        assert words[2].startswith("ft."), part
        grants.append((words[0].lower(), int(words[1]), "magical Darkness" in part))
    return grants, int(pp)


def main() -> None:
    cand = json.loads(CAND.read_text("utf-8"))
    leads = json.loads(LEADS.read_text("utf-8"))
    assert leads["candidate_sha256"] == sha(CAND), "leads are for another candidate"
    o = json.loads(C27.read_text("utf-8"))
    rep = o["representation"]
    kind = {r["semantic_key"]: r["kind"] for r in rep["records"]}
    comps = {(c["record_key"], c["semantic_key"]): c for c in rep["components"]}
    by_line: dict[tuple[str, int], list[dict[str, Any]]] = collections.defaultdict(list)
    for f in cand["facts"]:
        by_line[(f["source"]["file"], f["source"]["line"])].append(f)
    lead_of = {
        (
            lead["component"],
            lead["clauses"][0]["line"],
            lead["clauses"][0]["clause"],
        ): lead
        for lead in leads["leads"]
    }
    assert len(lead_of) == len(cand["facts"]) == len(leads["leads"])

    sys.dont_write_bytecode = True  # read the lane; write nothing beside it
    spec = importlib.util.spec_from_file_location("lane", LANE)
    assert spec and spec.loader
    lane = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(lane)
    idx = lane.oracle_index(o)
    users: dict[str, int] = collections.Counter(
        b["span_id"] for b in rep["prose_bindings"]
    )

    lines_seen = 0
    passive_ok = 0
    lane_agree, lane_other = 0, []
    exceptions = set()
    roster: dict[str, Any] = {}
    passive = {
        (p["file"], p["line"]): p
        for p in json.loads(
            (HERE / "candidate/passive_perception.json").read_text("utf-8")
        )["lines"]
    }
    for name in FILES:
        text = (SRD / name).read_text("utf-8").splitlines()
        heading = ""
        for i, line in enumerate(text, 1):
            if m := re.match(r"#{2,6}\s+(.*)", line):
                heading = re.sub(r"[^a-z0-9]+", "_", m.group(1).lower()).strip("_")
            if "**Senses**" not in line:
                continue
            lines_seen += 1
            grants, pp = tokens(line)
            facts = by_line.pop((name, i), [])
            got = sorted(
                (
                    f["fact"]["sense"],
                    f["fact"]["range_feet"],
                    f["fact"].get("unimpeded_by_magical_darkness", False),
                )
                for f in facts
            )
            assert got == sorted(grants), (name, i, got, grants)
            for f in facts:
                assert (
                    f["fact"]["can_perceive"] is True
                    and f["fact"]["family"] == "sensory_capability"
                )
                assert kind[f["record_key"]] == "creature", f["record_key"]
                assert f["source"]["clause"] in line and f["source"]["quote"] == line
                if f["fact"].get("unimpeded_by_magical_darkness"):
                    exceptions.add((name, i))
            led = passive[(name, i)]
            key = tuple(led["component"].split("/"))
            if facts:
                assert {(f["record_key"], f["component_key"]) for f in facts} == {key}
            assert key[0].split(".")[-1] == heading, (name, i, key, heading)
            assert "creature_skills" in {f["family"] for f in comps[key]["facts"]}
            # Passive Perception, recomputed here.
            c = comps[key]
            skills = {
                s["skill"]: s["bonus"]
                for f in c["facts"]
                if f["family"] == "creature_skills"
                for s in f["skills"]
            }
            wis = next(
                f
                for f in c["facts"]
                if f["family"] == "creature_ability_score" and f["ability"] == "wisdom"
            )
            mod = (
                wis["modifier"]
                if wis["modifier"] is not None
                else (wis["score"] - 10) // 2
            )
            assert 10 + skills.get("perception", mod) == pp, (name, i)
            passive_ok += 1
            # The lane's matcher, unchanged.
            clause = lane.unquote(line).strip()
            texts = [("line_raw", clause), ("line_plain", lane.plain(clause))]
            found = lane.span_lead(
                idx,
                key,
                texts + lane.candidates(text, lane.paragraph(text, i - 1), clause),
            )
            spans = {
                lead_of[("/".join(key), i, f["source"]["clause"])]["spans"][0]
                for f in facts
            }
            assert spans <= {led["senses_span"]}, (name, i)
            ours = led["senses_span"]
            # The lane tries a line before its paragraph, so a shorter leaf of
            # equal length can win; only a paragraph-level unique match is
            # held to equality, and every other outcome is reported.
            if found.get("span_id") and found.get("matched") in (
                "paragraph_raw",
                "paragraph_plain",
            ):
                assert found["span_id"] == ours, (name, i, found, ours)
                lane_agree += 1
            else:
                lane_other.append(
                    {
                        "line": f"{name}:{i}",
                        "component": "/".join(key),
                        "lane": {
                            k: found.get(k)
                            for k in ("matched", "ambiguous", "tried", "span_id")
                        },
                        # A span bound to many stat blocks is generic stat-block
                        # text, never one creature's Senses line: a length
                        # coincidence, refused here.
                        "lane_span_bound_to_components": (
                            users[found["span_id"]] if found.get("span_id") else None
                        ),
                        "lane_span_claimed_by_facts": len(
                            found.get("claimed_by_facts") or []
                        ),
                        "agrees": found.get("span_id") == ours,
                        "candidate_span": ours,
                        "grants": len(facts),
                        "candidate_how": led["senses_span_how"],
                        "candidate_span_among_lane_ties": (
                            ours in found["ambiguous"]
                            if found.get("ambiguous")
                            else None
                        ),
                    }
                )
            if key[0] in ROSTER:
                roster[key[0]] = sorted(grants)
    assert not by_line, by_line
    assert exceptions == EXCEPTIONS, sorted(exceptions ^ EXCEPTIONS)
    # Passive-only lines carry no fact; the roster's Hill Giant is one.
    for rk in ROSTER:
        roster.setdefault(rk, [])
    assert set(ROSTER) <= set(
        json.dumps(json.loads(ROUTE.read_text("utf-8"))).replace('"', " ").split()
    ) or all(rk in ROUTE.read_text("utf-8") for rk in ROSTER)
    darkvision = sorted(
        rk for rk, g in roster.items() if any(s == "darkvision" for s, _, _ in g)
    )
    assert (
        len(darkvision) == 11 and "monsters.hill_giant.hill_giant" not in darkvision
    ), darkvision
    report = {
        "candidate_sha256": sha(CAND),
        "span_leads_sha256": sha(LEADS),
        "lane_sha256": sha(LANE),
        "senses_lines": lines_seen,
        "facts_matched": len(cand["facts"]),
        "passive_perception_recomputed_equal": passive_ok,
        "lane_unique_and_equal": lane_agree,
        "lane_not_unique": lane_other,
        "exceptions": sorted(f"{n}:{i}" for n, i in exceptions),
        "route_roster": roster,
        "route_roster_with_darkvision": len(darkvision),
    }
    out = HERE / "reports"
    out.mkdir(exist_ok=True)
    (out / "crosscheck.json").write_text(
        json.dumps(report, indent=1, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(
        "lines",
        lines_seen,
        "facts",
        len(cand["facts"]),
        "passive",
        passive_ok,
        "lane equal",
        lane_agree,
        "lane not unique",
        len(lane_other),
        "roster darkvision",
        len(darkvision),
        "exceptions",
        len(exceptions),
    )
    for row in lane_other:
        print(
            " ",
            row["line"],
            row["component"],
            "grants",
            row["grants"],
            "lane",
            row["lane"]["matched"],
            (row["lane"]["span_id"] or "-")[:8],
            "bound_to",
            row["lane_span_bound_to_components"],
            "agrees",
            row["agrees"],
            "ours",
            row["candidate_span"][:8],
            "in_ties",
            row["candidate_span_among_lane_ties"],
            row["candidate_how"][:12],
        )


if __name__ == "__main__":
    main()
