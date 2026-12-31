"""CRD Issue 15d (#231) M2 -- check the C28 source extraction.

REVIEW MATERIAL ONLY. Standard library, no project imports, no network,
writes only ``check.json`` beside itself. From the checkout root:

    python -I review-15d-m2/c28-source/check_c28_source.py

Exits 0 only when all of these hold:

* the pins (C27 oracle, the six SRD files, the authority packet) are current,
  and ``derive_c28_source.py`` regenerates ``c28-source.json`` exactly;
* every source line still reads as quoted, each clause is markup-free, on
  one line and once in its section, and each parameter's evidence is in a
  quoted line and fixes its value;
* each span lead is bound to its own component in C27 with the stated length,
  and any span C27 facts already claim is acknowledged in ``reuse``;
* no C27 fact outside the row already points at the row's component unless
  ``reuse`` cites it, no component or clause is extracted twice, and no row
  targets a fully structured component;
* the table columns and the counts the rows cite agree with C27 and the
  source;
* every component of every in-scope record has exactly one disposition: an
  extraction row, ``structured`` in C27, a judgment code, or a reviewed entry
  in ``dispositions.json``; every P1, P2, P3-02 and P3-03 target is covered;
* each seeded mutation below is refused.
"""

# ruff: noqa: E501 -- long lines are verbatim SRD text and pinned paths.
from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import re
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
SOURCES = REPO / "docs/sources/community/dnd-5e-srd-markdown"
ORACLE = (
    REPO
    / "src/afterworlds/ingestion/mechanical/oracles/srd-5-2-1-corpus-8781d4e0-a3b-c27.json"
)
ORACLE_SHA = "919da727a285b704fd216b4f9b7795d7364a26fb6f370e1c7ab3ca89628f392b"  # pragma: allowlist secret  # noqa: E501
PACKET = REPO / "review-15d-m2/preparation/authority/data"
JUDGMENT = {
    "gamemaster_latitude",
    "subjective_judgment",
    "open_ended_effect",
    "fiction_dependent_consequence",
}
#: A bound span this short is a heading (C27 headings are 11-40 characters).
HEADING_MAX = 40
DISPOSITIONS = {
    "typed_mixed",
    "loadout_only",
    "typed_elsewhere",
    "executes_today",
    "m3_casting",
    "m4_or_later",
    "no_mechanical_clause",
    "runtime_only",
    "reference_only",
    "open_not_proposed",
}
WORDS = {"one": 1, "two": 2, "twice": 2, "five": 5, "ten": 10, "doubled": 2, "once": 1}
NEGATION = ("can't", "don't", "doesn't", "not", "no ")
#: Counts a row's prose states that a typed C27 column already holds:
#: (row component, the words, progression record, entitlement key, level, value).
COUNTS = (
    (
        "classes.fighter.second_wind/second_wind",
        "You can use this feature twice",
        "classes.fighter",
        "second_wind",
        1,
        2,
    ),
    (
        "classes.paladin.channel_divinity/channel_divinity",
        "Channel Divinity twice",
        "classes.paladin",
        "channel_divinity",
        3,
        2,
    ),
    (
        "classes.fighter.action_surge/action_surge",
        "one additional action",
        "classes.fighter",
        "classes.fighter.action_surge",
        2,
        1,
    ),
)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def lines_of(name: str, cache: dict[str, list[str]] = {}) -> list[str]:  # noqa: B006
    if name not in cache:
        cache[name] = (SOURCES / name).read_text(encoding="utf-8").splitlines()
    return cache[name]


def heading_range(lines: list[str], heading: str, within: range) -> range:
    found = [i for i in within if lines[i] == heading]
    if len(found) != 1:
        raise ValueError(f"heading {heading!r} found {len(found)} times")
    level = heading.index(" ")
    end = next(
        (
            i
            for i in range(found[0] + 1, len(lines))
            if re.match(rf"#{{1,{level}}} ", lines[i])
        ),
        len(lines),
    )
    return range(found[0], end)


def section_of(row: dict[str, Any]) -> tuple[list[str], range]:
    w = row["where"]
    lines = lines_of(w["file"])
    where = range(len(lines))
    for h in (w["scope"], w["heading"]):
        if h:
            where = heading_range(lines, h, where)
    return lines, where


def sources(row: dict[str, Any]) -> list[dict[str, Any]]:
    return [s for s in [row.get("source"), *row.get("more_sources", [])] if s]


def key(row: dict[str, Any]) -> str:
    return f"{row['record_key']}/{row['component_key']}"


class Oracle:
    def __init__(self) -> None:
        o = load_json(ORACLE)
        rep = o["representation"]
        self.schema = o["representation_schema"]["version"]
        self.span_len = {
            s["span_id"]: s["char_end"] - s["char_start"] for s in o["spans"]
        }
        self.bound: dict[str, set[str]] = {}
        for b in rep["prose_bindings"]:
            self.bound.setdefault(f"{b['record_key']}/{b['component_key']}", set()).add(
                b["span_id"]
            )
        self.claimed: dict[str, list[list[str]]] = {}
        for p in rep["provenance"]:
            if p["target_kind"] == "fact":
                self.claimed.setdefault(p["span_id"], []).append(p["target_key"])
        self.comps = {
            f"{c['record_key']}/{c['semantic_key']}": c for c in rep["components"]
        }
        self.by_record: dict[str, list[str]] = {}
        for k, c in self.comps.items():
            self.by_record.setdefault(c["record_key"], []).append(k)

    def facts(self, k: str) -> list[dict[str, Any]]:
        c = self.comps[k]
        return [*c["facts"], *(f for o in c["options"] for f in o["facts"])]

    def families(self, k: str) -> list[str]:
        return sorted({f["family"] for f in self.facts(k)})

    def references(self) -> dict[str, list[str]]:
        """Each component that some C27 fact names by record and component,
        with the citing component and family."""
        out: dict[str, list[str]] = {}

        def walk(v: Any, at: str, family: str) -> None:
            if isinstance(v, dict):
                if "record_key" in v and "component_key" in v:
                    out.setdefault(
                        f"{v['record_key']}/{v['component_key']}", []
                    ).append(f"{family}@{at}")
                for x in v.values():
                    walk(x, at, family)
            elif isinstance(v, list):
                for x in v:
                    walk(x, at, family)

        for k in self.comps:
            for f in self.facts(k):
                walk(f, k, f["family"])
        return out


def value_fixed_by(p: dict[str, Any]) -> bool:
    """Whether the evidence words fix the parameter's value, by kind."""
    v, e, kind = p["value"], p["evidence"], p["kind"]
    if kind == "dice":
        return isinstance(v, str) and re.fullmatch(r"\d+d\d+", v) is not None and v in e
    if kind == "int":
        if not isinstance(v, int) or isinstance(v, bool):
            return False
        nums = [int(n) for n in re.findall(r"\d+", e)] + [
            n for w, n in WORDS.items() if re.search(rf"\b{w}\b", e, re.I)
        ]
        return v in nums
    if kind == "list":
        return isinstance(v, list) and bool(v) and all(str(x) in e for x in v)
    if kind == "flag":
        return isinstance(v, bool) and (v or any(n in e for n in NEGATION))
    if kind == "text":
        return isinstance(v, str) and bool(v) and bool(e)
    return False


def check(
    data: dict[str, Any],
    disp: dict[str, Any],
    ora: Oracle,
    derived: dict[str, Any] | None,
) -> dict[str, list[str]]:
    """Every failing check, by name; an empty result means all hold."""
    bad: dict[str, list[str]] = {}

    def fail(name: str, what: str) -> None:
        bad.setdefault(name, []).append(what)

    # -- pins and regeneration
    if sha(ORACLE) != ORACLE_SHA or ora.schema != "5d-representation-schema-39":
        fail("pins", "C27 oracle or schema")
    for rel, digest in data["pins"].items():
        if sha(REPO / rel) != digest:
            fail("pins", rel)
    if derived is not None and derived != data:
        fail("regenerates", "derive_c28_source.py output differs from c28-source.json")
    rows = data["rows"]
    seen_keys: set[str] = set()
    seen_clauses: set[str] = set()
    refs = ora.references()
    # Self-test: the walker must find a known reference, or "no row component
    # is referenced elsewhere" would pass vacuously.
    if (
        "feature_use_restoration@classes.barbarian.persistent_rage/persistent_rage"
        not in refs.get("classes.barbarian.rage/rage", [])
    ):
        fail("reference_walker", "Persistent Rage -> Rage not found")
    for row in rows:
        k = key(row)
        if k in seen_keys:
            fail("unique_component", k)
        seen_keys.add(k)
        if k not in ora.comps:
            fail("component_in_c27", k)
            continue
        c = ora.comps[k]
        if c["handling"] == "structured":
            fail("not_structured", k)
        if row["c27"]["handling"] != c["handling"] or row["c27"][
            "families"
        ] != ora.families(k):
            fail("c27_state", k)
        try:
            lines, where = section_of(row)
        except ValueError as e:
            fail("section", f"{k}: {e}")
            continue
        quotes = []
        for s in sources(row):
            cl, n = s["clause"], s["line"]
            if (
                not (1 <= n <= len(lines))
                or lines[n - 1] != s["quote"]
                or cl not in s["quote"]
            ):
                fail("quote", f"{k}:{n}")
                continue
            if re.search(r"[*_\[\]�]", cl) or "\n" in cl:
                fail("clause_plain", f"{k}:{n}")
            if sum(lines[i].count(cl) for i in where) != 1 or n - 1 not in where:
                fail("clause_once_in_section", f"{k}:{n}")
            # The same words in two components are two identities (shared
            # shape); the same words at the same source line extracted twice
            # are a duplicate.
            at = f"{s['file']}:{n}:{cl}"
            if at in seen_clauses:
                fail("clause_twice", f"{k}:{n}")
            seen_clauses.add(at)
            a, b = s["paragraph_lines"]
            if not a <= n <= b:
                fail("paragraph", f"{k}:{n}")
            quotes.append(s["quote"])
            lead = s["span_lead"]
            sid = lead.get("span_id")
            if (
                not sid
                or sid not in ora.bound.get(k, set())
                or ora.span_len[sid] != lead["length"]
            ):
                fail("span_lead", f"{k}:{n}")
            elif sorted(lead.get("claimed_by_facts", [])) != sorted(
                ora.claimed.get(sid, [])
            ):
                fail("span_claims", f"{k}:{n}")
            elif ora.claimed.get(sid) and not any(
                f in r for f in ora.families(k) for r in row["reuse"]
            ):
                fail("claimed_span_acknowledged", f"{k}:{n}")
        cells = row.get("table_sources", [])
        for t in cells:
            if (
                lines[t["line"] - 1] != t["quote"]
                or f"<td>{t['clause']}</td>" not in t["quote"]
            ):
                fail("table_quote", f"{k}:{t['line']}")
        quotes += [t["quote"] for t in cells]
        if not sources(row) and not cells:
            fail("has_sources", k)
        for p in row["parameters"]:
            if not any(p["evidence"] in q for q in quotes) or not value_fixed_by(p):
                fail("parameter", f"{k}:{p['name']}")
        section_text = "\n".join(lines[i] for i in where)
        for x in row["exceptions"]:
            if x["evidence"] not in section_text:
                fail("exception", f"{k}: {x['evidence'][:40]}")
        for cite in refs.get(k, []):
            family, _, at = cite.partition("@")
            if at != k and not any(family in r and at in r for r in row["reuse"]):
                fail("referenced_elsewhere_unacknowledged", f"{k} <- {cite}")
    # -- table columns against the source rule and the rows' own level-1 values
    tables = {key(r): r.get("table_sources", []) for r in rows}
    sneak = [t["clause"] for t in tables.get("classes.rogue/progression", [])]
    if sneak != [f"{(lv + 1) // 2}d6" for lv in range(1, 21)]:
        fail("column", "Sneak Attack is not 1d6 + 1d6 per odd Rogue level")
    arts = [t["clause"] for t in tables.get("classes.monk/progression", [])]
    want = ["1d6"] * 4 + ["1d8"] * 6 + ["1d10"] * 6 + ["1d12"] * 4
    if arts != want:
        fail("column", "Martial Arts is not 1d6/1d8/1d10/1d12 at 1/5/11/17")
    # -- counts the prose states and C27's progression already types
    for comp, words, record, entitlement, level, value in COUNTS:
        row = next((r for r in rows if key(r) == comp), None)
        typed = [
            f["quantity"]
            for f in ora.facts(f"{record}/progression")
            if f["family"] == "progression_entry"
            and f["entitlement_key"] == entitlement
            and f["level"] == level
        ]
        _, where = section_of(row) if row else (None, range(0))
        text = " ".join(lines_of(row["where"]["file"])[i] for i in where) if row else ""
        if typed != [value] or words not in text:
            fail(
                "typed_count",
                f"{comp}: {words!r} vs {record} {entitlement}@{level} {typed}",
            )
    # -- sibling denominator
    cov = load_json(PACKET / "m2-coverage.json")
    records = {r["record"] for r in cov["classes"]}
    records |= {r["record"] for g in cov["shared"].values() for r in g}
    records |= {r["record_key"] for r in rows}
    targets: set[str] = set()
    for p in load_json(PACKET / "proposed-facts.json")["proposals"]:
        if p["id"].startswith(("P1", "P2")) or p["id"] in ("P3-02", "P3-03"):
            for t in p["components"]:
                targets |= {t} if t in ora.comps else set(ora.by_record.get(t, []))
                if t not in ora.comps and t not in ora.by_record:
                    fail("proposal_target", t)
                records.add(t.partition("/")[0])
    status = {e for e in load_json(PACKET / "runtime-status.json")["entries"]}
    entries = disp["components"]
    for k, d in entries.items():
        if d["disposition"] not in DISPOSITIONS or not d.get("why"):
            fail("disposition_shape", k)
        ev = d.get("runtime_status")
        if d["disposition"] == "executes_today" and ev not in status:
            fail("disposition_evidence", k)
        if k not in ora.comps or ora.comps[k]["record_key"] not in records:
            fail("disposition_unknown", k)
        if k in seen_keys:
            fail("disposition_and_row", k)
        elif k in ora.comps and ora.comps[k]["handling"] == "structured":
            fail("disposition_redundant", k)
        # Admission, not a label: "typed" holds only when C27 facts claim every
        # bound span longer than a heading.
        if d["disposition"] == "typed_mixed" and k in ora.comps:
            open_spans = [
                s
                for s in ora.bound.get(k, ())
                if ora.span_len[s] > HEADING_MAX and s not in ora.claimed
            ]
            if ora.comps[k]["handling"] != "mixed" or open_spans:
                fail(
                    "typed_mixed_admission",
                    f"{k}: {sorted(ora.span_len[s] for s in open_spans)}",
                )
    denominator = sorted(k for r in records for k in ora.by_record.get(r, []))
    counts: dict[str, int] = {}
    for k in denominator:
        c = ora.comps[k]
        if k in seen_keys:
            d = "extracted"
        elif c["handling"] == "structured":
            d = "structured"
        elif c.get("irreducibility_reason_code") in JUDGMENT and k not in entries:
            d = "judgment"
        elif k in entries:
            d = entries[k]["disposition"]
        else:
            fail("undispositioned", k)
            continue
        counts[d] = counts.get(d, 0) + 1
    for t in sorted(targets):
        if (
            t not in seen_keys
            and t not in entries
            and ora.comps[t]["handling"] != "structured"
        ):
            fail("proposal_target_covered", t)
    bad["_counts"] = [json.dumps(dict(sorted(counts.items())))]
    bad["_denominator"] = [str(len(denominator)), str(len(records))]
    return bad


Mutation = Callable[[dict[str, Any], dict[str, Any]], None]


def mutations() -> dict[str, tuple[str, Mutation]]:
    """name -> (the check that must refuse it, the edit)."""

    def row(d: dict[str, Any], k: str) -> dict[str, Any]:
        return next(r for r in d["rows"] if key(r) == k)

    def param(d: dict[str, Any], k: str, name: str) -> dict[str, Any]:
        return next(p for p in row(d, k)["parameters"] if p["name"] == name)

    sa = "classes.rogue.sneak_attack/sneak_attack"
    sw = "classes.fighter.second_wind/second_wind"
    lay = "classes.paladin.lay_on_hands/lay_on_hands"
    wm = "classes.fighter.weapon_mastery/weapon_mastery"
    return {
        "quote_edited": ("quote", lambda d, _: row(d, sa)["source"].update(quote="x")),
        "line_moved": (
            "quote",
            lambda d, _: row(d, sa)["source"].update(
                line=row(d, sa)["source"]["line"] + 1
            ),
        ),
        "clause_with_markup": (
            "clause_plain",
            lambda d, _: row(d, "classes.monk.monks_focus/flurry_of_blows")[
                "source"
            ].update(clause="Blows._** You"),
        ),
        "parameter_value": (
            "parameter",
            lambda d, _: param(d, sa, "ally_within_feet").update(value=10),
        ),
        "parameter_evidence": (
            "parameter",
            lambda d, _: param(d, sa, "level_1_dice").update(
                evidence="an extra 2d6 damage"
            ),
        ),
        "lay_on_hands_cure_cost": (
            "parameter",
            lambda d, _: param(d, lay, "cure_cost").update(value=10),
        ),
        "flag_negation_dropped": (
            "parameter",
            lambda d, _: param(d, "glossary.dead/dead", "can_regain").update(
                evidence="Hit Points and"
            ),
        ),
        "row_dropped": (
            "proposal_target_covered",
            lambda d, _: d["rows"].remove(row(d, lay)),
        ),
        "row_duplicated": (
            "unique_component",
            lambda d, _: d["rows"].append(copy.deepcopy(row(d, sa))),
        ),
        "span_swapped": (
            "span_lead",
            lambda d, _: row(d, sa)["source"]["span_lead"].update(
                span_id=row(d, sw)["source"]["span_lead"]["span_id"]
            ),
        ),
        "span_claims_hidden": (
            "span_claims",
            lambda d, _: row(d, "glossary.long_rest/benefits")["source"][
                "span_lead"
            ].update(claimed_by_facts=[]),
        ),
        "claimed_span_unacknowledged": (
            "claimed_span_acknowledged",
            lambda d, _: row(d, "glossary.long_rest/benefits").update(reuse=[]),
        ),
        "column_cell": (
            "column",
            lambda d, _: row(d, "classes.rogue/progression")["table_sources"][2].update(
                clause="1d6",
                quote=row(d, "classes.rogue/progression")["table_sources"][0]["quote"],
                line=row(d, "classes.rogue/progression")["table_sources"][0]["line"],
            ),
        ),
        "c27_state": (
            "c27_state",
            lambda d, _: row(d, sa)["c27"].update(handling="mixed"),
        ),
        "pin": (
            "pins",
            lambda d, _: d["pins"].update({next(iter(d["pins"])): "0" * 64}),
        ),
        "typed_count_contradicted": (
            "typed_count",
            lambda d, _: row(d, sw).update(
                where={
                    **row(d, sw)["where"],
                    "heading": "#### Level 1: Weapon Mastery",
                },
                source=None,
                more_sources=[],
            ),
        ),
        "disposition_on_extracted": (
            "disposition_and_row",
            lambda _, x: x["components"].update(
                {sa: {"disposition": "m4_or_later", "why": "x"}}
            ),
        ),
        "disposition_removed": (
            "undispositioned",
            lambda _, x: x["components"].pop(wm),
        ),
        "disposition_bad_evidence": (
            "disposition_evidence",
            lambda _, x: x["components"]["classes.monk.slow_fall/slow_fall"].update(
                runtime_status="nope"
            ),
        ),
        "typed_mixed_over_open_span": (
            "typed_mixed_admission",
            lambda _, x: x["components"][wm].update(disposition="typed_mixed"),
        ),
        "disposition_unknown_kind": (
            "disposition_shape",
            lambda _, x: x["components"][wm].update(disposition="fine"),
        ),
    }


def failures(result: dict[str, list[str]]) -> dict[str, list[str]]:
    return {k: v for k, v in result.items() if not k.startswith("_")}


def main() -> None:
    data = load_json(HERE / "c28-source.json")
    disp = load_json(HERE / "dispositions.json")
    ora = Oracle()
    spec = importlib.util.spec_from_file_location(
        "derive_c28_source", HERE / "derive_c28_source.py"
    )
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    derived = json.loads(json.dumps(mod.derive(), sort_keys=True, ensure_ascii=False))
    result = check(data, disp, ora, derived)
    refused: dict[str, bool] = {}
    # Mutations only mean something against a base that passes.
    for name, (expected, edit) in mutations().items() if not failures(result) else ():
        d, x = copy.deepcopy(data), copy.deepcopy(disp)
        edit(d, x)
        # Refused only by the named check, so an incidental failure elsewhere
        # cannot stand in for the rule under test.
        refused[name] = expected in failures(check(d, x, ora, None))
    ok = not failures(result) and bool(refused) and all(refused.values())
    report = {
        "status": "pass" if ok else "FAIL",
        "failures": failures(result),
        "dispositions": json.loads(result["_counts"][0]),
        "denominator": {
            "components": int(result["_denominator"][0]),
            "records": int(result["_denominator"][1]),
        },
        "rows": len(data["rows"]),
        "clauses": sum(len(sources(r)) for r in data["rows"]),
        "shape_review_rows": sum(
            1 for r in data["rows"] if r["shape"].startswith("review")
        ),
        "span_leads": {
            m: sum(
                1
                for r in data["rows"]
                for s in sources(r)
                if (s["span_lead"]["matched"] or "none").split(":")[0] == m
            )
            for m in ("paragraph_raw", "sentences_raw", "sole_bound_span", "none")
        },
        "mutations_refused": refused,
    }
    (HERE / "check.json").write_text(
        json.dumps(report, indent=1, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(
        json.dumps(
            {
                k: report[k]
                for k in (
                    "status",
                    "rows",
                    "clauses",
                    "denominator",
                    "dispositions",
                    "span_leads",
                )
            }
        )
    )
    for name, items in report["failures"].items():
        print(f"FAIL {name}: {len(items)}")
        for i in items[:400]:
            print("   ", i)
    print(
        sum(refused.values()),
        "of",
        len(refused),
        "mutations refused;",
        [n for n, r in refused.items() if not r] or "none unrefused",
    )
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
