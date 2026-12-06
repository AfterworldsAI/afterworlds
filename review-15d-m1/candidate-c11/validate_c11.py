# ruff: noqa: E501  -- source quotes and digests must stay verbatim
"""Independently validate raw candidate C11. Shares no parser with
derive_c11.py: the Initiative entries are re-read token by token, the ability
grid from the stat block's own HTML table, the subclass headings line by line,
and the 332 printed (AC, modifier, score) triples are compared with the
official SRD 5.2.1 PDF. Deliberate breaks must each be caught. Run from the
repository root:

    python -X utf8 review-15d-m1/candidate-c11/validate_c11.py

Writes ``validation.json``.
"""

from __future__ import annotations

import collections
import copy
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

REPO = Path.cwd()
sys.path.insert(0, str(REPO / "src"))

import pdfplumber  # noqa: E402

import afterworlds  # noqa: E402

assert (
    Path(afterworlds.__file__).resolve().is_relative_to(REPO / "src")
), afterworlds.__file__

HERE = REPO / "review-15d-m1/candidate-c11"
SRC = REPO / "docs/sources/community/dnd-5e-srd-markdown"
PDF = REPO / "docs/sources/DnD5_5e_SRD_CC_v5_2_1.pdf"
ORACLE = (
    REPO
    / "src/afterworlds/ingestion/mechanical/oracles/srd-5-2-1-corpus-8781d4e0-a3b-c10.json"
)
ORACLE_SHA = "ebaf532cfe28463779e31de13ebbdec27867ed13842ec0661d34510ed15259d3"  # pragma: allowlist secret
FILES = ("monsters-A-Z.md", "animals.md", "spells.md", "magic-items.md")
MINUS = {"−": -1, "-": -1, "–": -1, "+": 1}


def text(file: str) -> list[str]:
    return (SRC / file).read_text("utf-8").split("\n")


def signed(token: str) -> int:
    return MINUS[token[0]] * int(token[1:])


def printed_initiative() -> dict[tuple[str, int], tuple[int, int, int]]:
    """(file, line) -> (AC, modifier, score), token by token."""
    out = {}
    for f in FILES:
        for n, x in enumerate(text(f), 1):
            if "Initiative" not in x or not x.startswith("**AC**"):
                continue
            t = x.replace("<br>", "").replace("*", "").split()
            i = t.index("Initiative")
            assert (
                t[0] == "AC" and t[i + 2].startswith("(") and t[i + 2].endswith(")")
            ), x
            out[(f, n)] = (int(t[1]), signed(t[i + 1]), int(t[i + 2][1:-1]))
    return out


def pdf_triples() -> collections.Counter[tuple[int, int, int]]:
    pat = re.compile(r"AC (\d+) Initiative ([+\-−–]) ?(\d+) \((\d+)\)")
    got: collections.Counter[tuple[int, int, int]] = collections.Counter()
    with pdfplumber.open(PDF) as pdf:
        for page in pdf.pages:
            for m in pat.finditer(page.extract_text() or ""):
                got[
                    (
                        int(m.group(1)),
                        MINUS[m.group(2)] * int(m.group(3)),
                        int(m.group(4)),
                    )
                ] += 1
    return got


def dex_and_pb(file: str, header: int, last: int) -> tuple[int, int | None]:
    block = text(file)[header - 1 : last]
    cells = [
        re.sub(r"<[^>]+>", "", x).strip() for x in block if x.strip().startswith("<td>")
    ]
    i = cells.index("DEX")
    dmod = signed(cells[i + 2])
    cr = next(x for x in block if x.startswith("**CR**"))
    m = re.search(r"PB \+(\d+)", cr)
    return dmod, int(m.group(1)) if m else None


def subclass_headings() -> dict[str, int]:
    """record key -> printed level, by a line scan of classes.md."""
    out: dict[str, int] = {}
    owner: str | None = None
    for x in text("classes.md"):
        if x.startswith("### ") and " Subclass: " in x:
            cls, name = x[4:].split(" Subclass: ")
            owner = f"classes.{cls.lower()}.{_slug(name)}"
        elif x.startswith(("# ", "## ", "### ")):
            owner = None
        elif owner and x.startswith("#### Level "):
            level, name = x[len("#### Level ") :].split(": ", 1)
            out[f"{owner}.{_slug(name)}"] = int(level)
    return out


def _slug(s: str) -> str:
    return "_".join(
        "".join(
            ch if ch.isalnum() else " " for ch in s.lower().replace("'", "")
        ).split()
    )


def check(c11: dict[str, Any], ctx: dict[str, Any]) -> list[str]:
    fails: list[str] = []

    def need(ok: bool, what: str) -> None:
        if not ok:
            fails.append(what)

    need(
        c11["anchored_successor_sha256"] == ORACLE_SHA,
        "anchored to the accepted C10 digest",
    )
    a = c11["part_a"]["facts"]
    keys = [(f["record_key"], f["component_key"]) for f in a]
    need(
        len(keys) == len(set(keys)) == 336,
        "336 distinct creature profiles, one fact each",
    )
    need(
        sorted(keys) == ctx["profiles"],
        "the profiles are exactly C10's sized components",
    )
    need(
        all(f["fact"]["family"] == "creature_initiative" for f in a),
        "every Part A fact is creature_initiative",
    )
    printed = ctx["printed"]
    seen_lines = set()
    for f in a:
        fact, src = f["fact"], f["source"]
        if fact["modifier"] is None:
            need(
                fact["score"] is None, f"{f['record_key']}: prints-none states no score"
            )
            need(
                f["record_key"] in ctx["no_line"],
                f"{f['record_key']}: prints none only where the stat block prints none",
            )
            continue
        at = (src["file"], src.get("line"))
        seen_lines.add(at)
        need(at in printed, f"{f['record_key']}: cites a printed Initiative line")
        if at in printed:
            need(
                printed[at][1:] == (fact["modifier"], fact["score"]),
                f"{f['record_key']}: typed {fact} equals printed {printed[at][1:]}",
            )
    need(
        seen_lines == set(printed),
        "every printed Initiative line is claimed exactly once",
    )
    need(
        ctx["pdf"] == collections.Counter(printed.values()),
        "the 332 (AC, modifier, score) triples equal the official PDF's",
    )

    b = c11["part_b"]["facts"]
    heads = ctx["headings"]
    bkeys = [f["record_key"] for f in b]
    need(
        len(bkeys) == len(set(bkeys)) == 58 and set(bkeys) == set(heads),
        "58 subclass features, one fact each, one-to-one with headings",
    )
    for f in b:
        fact = f["fact"]
        need(
            fact
            == {
                "family": "progression_entry",
                "level": heads.get(f["record_key"]),
                "entitlement_key": f["record_key"],
                "quantity": None,
            },
            f"{f['record_key']}: progression_entry at the printed level keyed by itself",
        )
        cls = f["record_key"].split(".")[1]
        need(
            fact["level"] == 3 or fact["level"] in ctx["subclass_feature_levels"][cls],
            f"{f['record_key']}: level agrees with the class table",
        )
    for cls, levels in ctx["subclass_feature_levels"].items():
        printed_later = sorted(
            {lv for k, lv in heads.items() if k.split(".")[1] == cls and lv != 3}
        )
        need(
            printed_later == levels,
            f"classes.{cls}: later subclass headings equal the class table's subclass_feature levels",
        )
    # Any level an accepted fact already states for one of these features must
    # equal the typed gain level (Bonus Proficiencies' skill-choice eligibility).
    typed = {f["record_key"]: f["fact"]["level"] for f in b}
    for key, minimum in ctx["stated_levels"]:
        need(
            typed.get(key) == minimum,
            f"{key}: accepted minimum_class_level {minimum} equals the typed gain level",
        )
    return fails


#: Placement phrases with a creature subject, mapped to the kind each prints.
#: First match wins (Find Steed's line also prints "immediately after yours").
#: Kept separate from derive_c11.py on purpose.
CLAUSE_KIND = [
    (re.compile(r"functions as a controlled mount"), "shares_creator_count_branched"),
    (re.compile(r"acts on your turn"), "on_creator_turn"),
    (re.compile(r"rolls its own Initiative"), "own_roll"),
    (re.compile(r"acts on its Initiative"), "acts_on_its_initiative"),
    (re.compile(r"(acts|turns?) immediately after"), "after_creator"),
]
#: Any line matching this in a creature file must be a traced route row.
SWEEP = re.compile(
    r"Initiative count|own Initiative|acts on your turn|acts on its Initiative"
    r"|acts immediately after the|turns? immediately after (the|you)"
)
STEED_BRANCHES = {
    "ridden_by_creator": "controlled_mount",
    "creator_incapacitated": "after_creator",
    "otherwise": "shares_creator_count_tie",
}


def printed_kind(line: str) -> str | None:
    return next((k for p, k in CLAUSE_KIND if p.search(line)), None)


def entry(file: str, line: int) -> list[str]:
    """The lines of the ``####`` section holding ``line``."""
    src = text(file)
    start = max(n for n in range(line) if src[n].startswith("#### "))
    end = next(
        (n for n in range(line, len(src)) if src[n].startswith("#### ")), len(src)
    )
    return src[start:end]


def check_routes(corr: dict[str, Any]) -> list[str]:
    fails: list[str] = []

    def need(ok: bool, what: str) -> None:
        if not ok:
            fails.append(what)

    rows = corr["entry_routes"]
    traced = {(r["source"]["file"], r["source"]["line"]): r for r in rows}
    for f in FILES:
        for n, x in enumerate(text(f), 1):
            if SWEEP.search(x):
                need((f, n) in traced, f"{f}:{n}: placement clause is traced")
    by_effect = collections.defaultdict(list)
    for r in rows:
        by_effect[r["effect"]].append(r)
    for r in rows:
        f, n = r["source"]["file"], r["source"]["line"]
        at = f"{r['effect']} {f}:{n}"
        line = text(f)[n - 1]
        need(r["source"]["quote"] in line, f"{at}: quote is on the cited line")
        kind = printed_kind(line)
        if r["basis"] == "explicit":
            need(kind == r["placement"], f"{at}: {r['placement']} is printed {kind}")
        elif r["basis"] == "inherited":
            parent = by_effect.get(r["inherits_from"] or "", [])
            need(
                kind is None
                and any(
                    p["basis"] == "explicit" and p["placement"] == r["placement"]
                    for p in parent
                ),
                f"{at}: inherits {r['placement']} from an explicit row",
            )
        else:
            need(
                r["placement"] == "silent"
                and not any(SWEEP.search(x) or printed_kind(x) for x in entry(f, n)),
                f"{at}: silent, and its whole entry prints no placement",
            )
        need(
            r["record_under_d1a"] == (r["basis"] == "explicit"),
            f"{at}: recorded under D1 A exactly when explicit",
        )
    steed = by_effect.get("spells.find_steed", [])
    need(
        len(steed) == 1
        and {b["when"]: b["placement"] for b in steed[0]["branches"] or []}
        == STEED_BRANCHES,
        "Find Steed carries the three approved branches",
    )
    pact = by_effect.get(
        "classes.warlock.eldritch_invocation_options.pact_of_the_chain", []
    )
    need(
        [(p["basis"], p["inherits_from"]) for p in pact]
        == [("inherited", "spells.find_familiar")],
        "Pact of the Chain inherits Find Familiar's rule",
    )
    return fails


def main() -> None:
    assert hashlib.sha256(ORACLE.read_bytes()).hexdigest() == ORACLE_SHA
    c11 = json.loads((HERE / "c11.json").read_bytes())
    corr = json.loads((HERE / "correspondence.json").read_bytes())
    oracle = json.loads(ORACLE.read_bytes())
    rep = oracle["representation"]
    profiles = sorted(
        (c["record_key"], c["semantic_key"])
        for c in rep["components"]
        if any(f["family"] == "creature_size" for f in c["facts"])
    )
    later: dict[str, list[int]] = collections.defaultdict(list)
    for c in rep["components"]:
        for f in c["facts"]:
            if (
                f["family"] == "progression_entry"
                and f["entitlement_key"] == "subclass_feature"
            ):
                later[c["record_key"].split(".")[1]].append(f["level"])
    printed = printed_initiative()
    rows = {r["record_key"]: r for r in corr["creature_profiles"]}
    no_line = {
        k
        for k, r in rows.items()
        if not any(
            "Initiative" in x
            for x in text(r["file"])[r["header_line"] - 1 : r["stat_block_lines"][1]]
        )
    }
    ctx = {
        "profiles": [list(p) for p in profiles],
        "printed": printed,
        "pdf": pdf_triples(),
        "no_line": no_line,
        "headings": subclass_headings(),
        "subclass_feature_levels": {k: sorted(v) for k, v in later.items()},
        "stated_levels": sorted(
            (c["record_key"], int(m.group(1)))
            for c in rep["components"]
            if c["record_key"].count(".") == 3
            for m in re.finditer(r'"minimum_class_level": (\d+)', json.dumps(c))
        ),
    }
    ctx["profiles"] = sorted(tuple(p) for p in ctx["profiles"])
    results: dict[str, Any] = {"checks": check(c11, ctx)}

    # Explanation recomputed from the printed ability grid, not the oracle.
    explain: collections.Counter[str] = collections.Counter()
    mismatched = []
    for f in c11["part_a"]["facts"]:
        r = rows[f["record_key"]]
        if f["fact"]["modifier"] is None:
            cat = "prints_none"
        else:
            dmod, pb = dex_and_pb(r["file"], r["header_line"], r["stat_block_lines"][1])
            extra = f["fact"]["modifier"] - dmod
            cat = (
                "dexterity"
                if extra == 0
                else (
                    "dexterity_plus_pb"
                    if pb and extra == pb
                    else (
                        "dexterity_plus_twice_pb"
                        if pb and extra == 2 * pb
                        else "unexplained_additional"
                    )
                )
            )
        explain[cat] += 1
        if cat != r["explanation"]:
            mismatched.append(f["record_key"])
    results["explanation_recomputed"] = dict(sorted(explain.items()))
    results["explanation_mismatches"] = mismatched

    # Every placement clause in the creature files is traced, and each row's kind
    # and basis match its own words (route breaks below).
    route_fails = check_routes(corr)
    results["route_checks"] = route_fails
    excluded = {r["record_key"] for r in corr["excluded_option_records"]}
    depth3 = {
        r["semantic_key"]
        for r in rep["records"]
        if r["kind"] == "class_feature" and r["semantic_key"].count(".") == 3
    }
    results["excluded_option_records_ok"] = (
        excluded == depth3 - set(ctx["headings"]) and len(excluded) == 38
    )
    results["accepted_level_statements_checked"] = [
        f"{k} minimum_class_level {lv}" for k, lv in ctx["stated_levels"]
    ]

    # Deliberate breaks: each must be caught.
    def broken(edit: Any) -> int:
        c = copy.deepcopy(c11)
        edit(c)
        return len(check(c, ctx))

    def bump_modifier(c: dict[str, Any]) -> None:
        next(f for f in c["part_a"]["facts"] if f["fact"]["modifier"] is not None)[
            "fact"
        ]["modifier"] += 1

    def swap_score(c: dict[str, Any]) -> None:
        f = next(
            f
            for f in c["part_a"]["facts"]
            if f["record_key"] == "monsters.gray_ooze.gray_ooze"
        )
        f["fact"]["score"] = 8

    def drop_profile(c: dict[str, Any]) -> None:
        c["part_a"]["facts"].pop()

    def invent_initiative(c: dict[str, Any]) -> None:
        f = next(f for f in c["part_a"]["facts"] if f["fact"]["modifier"] is None)
        f["fact"].update(modifier=0, score=10)

    def wrong_level(c: dict[str, Any]) -> None:
        f = next(f for f in c["part_b"]["facts"] if f["fact"]["level"] == 14)
        f["fact"]["level"] = 3

    def duplicate_feature(c: dict[str, Any]) -> None:
        c["part_b"]["facts"].append(copy.deepcopy(c["part_b"]["facts"][0]))

    results["breaks"] = {
        name: broken(edit)
        for name, edit in (
            ("bumped modifier", bump_modifier),
            ("gray ooze score 'corrected' to 8", swap_score),
            ("dropped profile", drop_profile),
            ("invented Initiative for a summon", invent_initiative),
            ("level-14 feature typed at 3", wrong_level),
            ("duplicated subclass fact", duplicate_feature),
        )
    }

    def broken_routes(edit: Any) -> int:
        c = copy.deepcopy(corr)
        edit(c["entry_routes"])
        return len(check_routes(c))

    def row(rows: list[dict[str, Any]], effect: str) -> dict[str, Any]:
        return next(r for r in rows if r["effect"] == effect)

    def simulacrum_silent(rows: list[dict[str, Any]]) -> None:
        r = row(rows, "spells.simulacrum")
        r["source"] = {
            "file": "spells.md",
            "line": 5007,
            "quote": "You create a simulacrum of one Beast or Humanoid",
        }
        r.update(placement="silent", basis="general_rule", record_under_d1a=False)

    def on_turn_as_after(rows: list[dict[str, Any]]) -> None:
        row(rows, "spells.simulacrum")["placement"] = "after_creator"

    def drop_line(line: int) -> Any:
        return lambda rows: rows.remove(
            next(r for r in rows if r["source"]["line"] == line)
        )

    def pact_explicit(rows: list[dict[str, Any]]) -> None:
        row(
            rows, "classes.warlock.eldritch_invocation_options.pact_of_the_chain"
        ).update(basis="explicit", inherits_from=None, record_under_d1a=True)

    def steed_unbranched(rows: list[dict[str, Any]]) -> None:
        row(rows, "spells.find_steed")["branches"].pop()

    results["route_breaks"] = {
        name: broken_routes(edit)
        for name, edit in (
            ("Simulacrum back to silent at 5007", simulacrum_silent),
            ("on_creator_turn typed as after_creator", on_turn_as_after),
            ("True Polymorph 5674 dropped", drop_line(5674)),
            ("Black Pudding Split 1936 dropped", drop_line(1936)),
            ("Ochre Jelly Split 12494 dropped", drop_line(12494)),
            ("Pact of the Chain flipped to explicit", pact_explicit),
            ("Find Steed 'otherwise' branch dropped", steed_unbranched),
        )
    }
    passed = (
        not results["checks"]
        and not mismatched
        and not route_fails
        and all(v > 0 for v in results["route_breaks"].values())
        and results["excluded_option_records_ok"]
        and all(v > 0 for v in results["breaks"].values())
    )
    results["result"] = "PASS" if passed else "FAIL"
    results["inputs"] = {
        "c11.json": hashlib.sha256((HERE / "c11.json").read_bytes()).hexdigest(),
        "correspondence.json": hashlib.sha256(
            (HERE / "correspondence.json").read_bytes()
        ).hexdigest(),
        "official_pdf": hashlib.sha256(PDF.read_bytes()).hexdigest(),
        "pdf_triples": sum(ctx["pdf"].values()),
        "markdown_triples": len(printed),
    }
    out = json.dumps(results, indent=1, ensure_ascii=False, sort_keys=True) + "\n"
    (HERE / "validation.json").write_bytes(out.encode("utf-8"))
    print(out)
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
