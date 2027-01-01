"""CRD Issue 15d C28 -- per-clause membership ledger (review material only).

Standard library only. From the checkout root:

    python -I review-15d-m2/native-c28/candidate/membership.py [--open]

Every obligation clause -- each source clause of a c28-source lane row and of a
supplement ``new_fact`` row, deduplicated by (record, component, file, line,
clause) -- gets exactly one status:

``typed``
    derived, never declared: a C28 fact or fact qualifier on the same component
    cites the clause (same file, line and clause text).
``existing``
    an accepted C27 fact already states it. ``dispositions.json`` names the
    family; this script checks recorded C27 holds that family on the component.
``runtime_only`` / ``out``
    with the reason in ``dispositions.json``.
``partial``
    C28 cites the clause but states only part of it; declared per clause in
    ``dispositions.json`` with the untyped remainder as the blocker.
``open``
    not typed in this candidate, with a named blocker. Open is not a pass: it is
    the residue a reviewer sees.

A disposition may never claim a clause C28 types, and every disposition must
match an obligation (no stale rows). Writes ``membership.json`` beside it.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
LANE = REPO / "review-15d-m2/c28-source/c28-source.json"
SUPP = REPO / "review-15d-m2/c28-source/supplement/supplement.json"
#: M2 rule clauses the governing instruction names that neither input lists
#: (Dodge's and Hide's endings), in the lane row format; this lane's own file.
ADDED = HERE / "added_obligations.json"
ORACLE = (
    REPO / "src/afterworlds/ingestion/mechanical/oracles/"
    "srd-5-2-1-corpus-8781d4e0-a3b-c27.json"
)
STATUSES = ("typed", "partial", "existing", "runtime_only", "out", "open")
Clause = tuple[str, str, str, int, str]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


#: Each obligation component's table provenance, as its source row prints it.
TABLES: dict[str, list[Any]] = {}


#: Candidate-side re-homings of read-only lane clauses (span_leads.py too).
CORRECTIONS = HERE / "source_corrections.json"


def corrections(
    oracle: dict[str, Any],
    problems: list[str],
    entries: list[dict[str, Any]] | None = None,
) -> dict[Clause, str]:
    """Lane clause -> the component it belongs on. Each entry must be proved by
    the pinned C27 oracle: its span bound to the new component, on the stated
    leaf at the stated offsets, exactly the clause's length; the refused span
    bound to the lane's component and not holding those offsets."""
    spans = {s["span_id"]: s for s in oracle["spans"]}
    bound = {
        b["span_id"]: (b["record_key"], b["component_key"])
        for b in oracle["representation"]["prose_bindings"]
    }
    out: dict[Clause, str] = {}
    if entries is None:
        entries = json.loads(CORRECTIONS.read_text("utf-8"))["corrections"]
    for c in entries:
        rec, where = c["record_key"], f"{c['record_key']}/{c['component']}"
        s, bad = spans.get(c["span_id"], {}), spans.get(c["refused_span_id"], {})
        if bound.get(c["span_id"]) != (rec, c["component"]):
            problems.append(f"{where}: correction span not bound to it")
        if (s.get("leaf_id"), s.get("char_start"), s.get("char_end")) != (
            c["leaf_id"],
            c["char_start"],
            c["char_end"],
        ) or c["char_end"] - c["char_start"] != len(c["clause"]):
            problems.append(f"{where}: correction offsets do not hold the clause")
        if bound.get(c["refused_span_id"]) != (rec, c["lane_component"]) or (
            bad.get("leaf_id") == c["leaf_id"]
            and bad.get("char_start", 0) <= c["char_start"]
            and bad.get("char_end", 0) >= c["char_end"]
        ):
            problems.append(f"{where}: refused span is not the lane's misfit")
        key = (rec, c["lane_component"], c["file"], int(c["line"]), c["clause"])
        out[key] = c["component"]
    return out


def obligations(fix: dict[Clause, str] | None = None) -> dict[Clause, list[str]]:
    """Every obligation clause with its origins. A clause *fix* re-homes is
    keyed to its corrected component, with origin ``lane:corrected``."""
    fix = fix or {}
    out: dict[Clause, list[str]] = {}
    TABLES.clear()
    for origin, path in (("lane", LANE), ("supplement", SUPP), ("added", ADDED)):
        for r in json.loads(path.read_text("utf-8"))["rows"]:
            if origin == "supplement" and r.get("disposition") != "new_fact":
                continue
            if r.get("table"):
                TABLES.setdefault(f"{r['record_key']}/{r['component_key']}", []).append(
                    r["table"]
                )
            for s in [r.get("source") or {}, *r.get("more_sources", [])]:
                if s:
                    key = (
                        r["record_key"],
                        r["component_key"],
                        s["file"],
                        int(s["line"]),
                        s["clause"],
                    )
                    if origin == "lane" and key in fix:
                        key = (key[0], fix.pop(key), *key[2:])
                        origin = "lane:corrected"
                    out.setdefault(key, []).append(origin)
    # A correction whose lane clause is gone is stale, not silently kept.
    assert not fix, f"stale source corrections: {sorted(fix)}"
    return out


def cited(candidate: dict[str, Any]) -> set[Clause]:
    """Clauses a C28 fact or qualifier cites, keyed to its own component. A
    clause cited as a sub-span of the lane's clause (or the reverse) counts."""
    out: set[Clause] = set()
    for row in (*candidate["facts"], *candidate["fact_qualifiers"]):
        for s in [row["source"], *row.get("more_sources", [])]:
            out.add(
                (
                    row["record_key"],
                    row["component_key"],
                    s["file"],
                    int(s["line"]),
                    s["clause"],
                )
            )
    return out


def is_typed(clause: Clause, ours: set[Clause]) -> bool:
    return any(
        o[:4] == clause[:4] and (o[4] in clause[4] or clause[4] in o[4]) for o in ours
    )


def c27_facts(component: dict[str, Any] | None) -> list[dict[str, Any]]:
    c = component or {}
    return [*c.get("facts", []), *(g for o in c.get("options", []) for g in o["facts"])]


def supplement_dispositioned(
    comps: dict[tuple[str, str], dict[str, Any]],
    relationships: list[dict[str, Any]],
    problems: list[str],
) -> list[dict[str, Any]]:
    """The supplement's own ``existing`` / ``runtime_only`` / ``out`` rows,
    carried with the supplement's status. ``existing`` is verified: each proof
    fact's family is on its component in recorded C27, and every proof field
    that is a payload key there holds the stated value."""
    out = []
    for r in json.loads(SUPP.read_text("utf-8"))["rows"]:
        status = r.get("disposition")
        if status == "new_fact":
            continue
        comp = f"{r['record_key']}/{r['component_key']}"
        s = r.get("source") or {}
        row: dict[str, Any] = {
            "component": comp,
            "file": s.get("file"),
            "line": s.get("line"),
            "clause": s.get("clause"),
            "origins": [f"supplement:{status}"],
            "status": status,
            "why": r.get("note") or r.get("m2_need") or r.get("blocker"),
        }
        if r.get("table"):
            row["table"] = [r["table"]]
        if status == "existing":
            checked = 0
            for p in (r.get("proof") or {}).get("facts", []):
                where = tuple(p.get("component", comp).split("/"))
                held = [
                    f for f in c27_facts(comps.get(where)) if f["family"] == p["family"]
                ]
                if not held:
                    problems.append(
                        f"{comp}: existing proof {p['family']} not on {where}"
                    )
                    continue
                fields = {k: v for k, v in p.get("fields", {}).items() if k in held[0]}
                if not any(all(f.get(k) == v for k, v in fields.items()) for f in held):
                    problems.append(
                        f"{comp}: existing proof {p['family']} {fields} differs"
                    )
                checked += 1
            for p in (r.get("proof") or {}).get("relationships", []):
                have = {
                    rel["target_record_key"]
                    for rel in relationships
                    if rel["kind"] == p["kind"]
                    and rel["source_record_key"] == p["source"]
                }
                if not set(p["includes"]) <= have:
                    problems.append(
                        f"{comp}: existing {p['kind']} {p['includes']} absent"
                    )
                checked += 1
            if not checked:
                problems.append(f"{comp}: existing without a verifiable proof")
            row["c27_proofs_verified"] = checked
        elif not row["why"]:
            problems.append(f"{comp}: {status} without a reason")
        out.append(row)
    return out


def ledger(
    candidate: dict[str, Any], dispositions: dict[str, Any], oracle: dict[str, Any]
) -> tuple[dict[str, Any], list[str]]:
    comps = {
        (c["record_key"], c["semantic_key"]): c
        for c in oracle["representation"]["components"]
    }
    problems: list[str] = []
    obl = obligations(dict(corrections(oracle, problems)))
    ours = cited(candidate)
    by_component: dict[str, dict[str, Any]] = dispositions["components"]
    by_clause: dict[str, dict[str, Any]] = dispositions.get("clauses", {})
    rows = []
    used_c: set[str] = set()
    used_k: set[str] = set()
    for clause, origins in sorted(obl.items()):
        comp = f"{clause[0]}/{clause[1]}"
        ckey = f"{comp} {clause[2]}:{clause[3]} {clause[4]}"
        decl = by_clause.get(ckey) or by_component.get(comp)
        if ckey in by_clause:
            used_k.add(ckey)
        elif comp in by_component:
            used_c.add(comp)
        typed = is_typed(clause, ours)
        partial = typed and ckey in by_clause and by_clause[ckey]["status"] == "partial"
        if typed and ckey in by_clause and not partial:
            problems.append(f"{ckey}: typed by C28 and also dispositioned")
        if not typed and (decl or {}).get("status") == "partial":
            problems.append(f"{ckey}: partial, but C28 cites nothing of it")
        if typed and not partial:
            decl = None
        status = (
            "partial" if partial else "typed" if typed else (decl or {}).get("status")
        )
        if status not in STATUSES:
            problems.append(f"{ckey}: no status")
            continue
        row: dict[str, Any] = {
            "component": comp,
            "file": clause[2],
            "line": clause[3],
            "clause": clause[4],
            "origins": sorted(set(origins)),
            "status": status,
        }
        if comp in TABLES:
            row["table"] = TABLES[comp]
        if typed and not partial:
            exact = any(o[:4] == clause[:4] and o[4] == clause[4] for o in ours)
            if not exact:
                row["cited_as_sub_span"] = True
        if decl is not None:
            row["why"] = decl.get("why")
            if not row["why"]:
                problems.append(f"{ckey}: {status} without a reason")
            if status == "existing":
                c27 = comps.get((clause[0], clause[1]))
                fams = {
                    f["family"]
                    for f in (
                        *(c27 or {}).get("facts", []),
                        *(
                            g
                            for x in (c27 or {}).get("options", [])
                            for g in x["facts"]
                        ),
                    )
                }
                want = set(decl.get("families", []))
                row["c27_families"] = sorted(want)
                if not want or not want <= fams:
                    problems.append(
                        f"{ckey}: existing names {sorted(want)}; C27 has {sorted(fams)}"
                    )
            if status in ("open", "partial") and not decl.get("blocker"):
                problems.append(f"{ckey}: open without a named blocker")
            if decl.get("blocker"):
                row["blocker"] = decl["blocker"]
        rows.append(row)
    rows += supplement_dispositioned(
        comps, oracle["representation"]["relationships"], problems
    )
    stale = sorted(
        set(by_component)
        - used_c
        - {r["component"] for r in rows if r["status"] == "typed"}
    )
    stale += sorted(set(by_clause) - used_k)
    problems += [f"{s}: disposition matches no untyped obligation" for s in stale]
    counts = {s: sum(r["status"] == s for r in rows) for s in STATUSES}
    return {
        "inputs": {
            "c28-source.json": sha(LANE),
            "supplement.json": sha(SUPP),
            "added_obligations.json": sha(ADDED),
            "source_corrections.json": sha(CORRECTIONS),
            ORACLE.name: sha(ORACLE),
            "c28.json": sha(HERE / "c28.json"),
            "dispositions.json": sha(HERE / "dispositions.json"),
        },
        "clauses": len(rows),
        "components": len({r["component"] for r in rows}),
        "counts": counts,
        "rows": rows,
    }, problems


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--open", action="store_true", help="print open rows")
    args = parser.parse_args()
    import io
    import sys

    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    candidate = json.loads((HERE / "c28.json").read_text("utf-8"))
    dispositions = json.loads((HERE / "dispositions.json").read_text("utf-8"))
    oracle = json.loads(ORACLE.read_text("utf-8"))
    out, problems = ledger(candidate, dispositions, oracle)
    for p in problems:
        print("PROBLEM", p)
    for r in out["rows"]:
        if r.get("cited_as_sub_span") or (args.open and r["status"] == "open"):
            tag = "sub-span" if r.get("cited_as_sub_span") else "open"
            print(f"{tag} {r['component']} :{r['line']} {r['clause'][:100]}")
    (HERE / "membership.json").write_text(
        json.dumps(out, indent=1, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(out["clauses"], "clauses on", out["components"], "components", out["counts"])
    raise SystemExit(1 if problems else 0)


if __name__ == "__main__":
    main()
