"""CRD Issue 15d C28 -- validate the raw candidate against its sources (stdlib).

REVIEW MATERIAL ONLY. From the checkout root:

    python -I review-15d-m2/native-c28/candidate/validate_c28.py

Checks ``c28.json`` independently of ``derive_c28.py``'s own assertions:

* every pin (oracle, Markdown) holds;
* every quote is its file's line, every clause sits in its quote once and is
  markup-free (so it can be found in the bound span's text);
* every fact's component is in exactly one batch, and the handling moves and
  facts-added lists are the base's own handling, read again here;
* re-deriving from the pinned files gives back the candidate byte for byte.

Then seeds mutations (a shifted line, an edited quote or clause, a value
changed, a fact dropped, a pin broken) and requires each to be refused.
Writes ``validation.json``.
"""

from __future__ import annotations

import copy
import hashlib
import json
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
SOURCES = REPO / "docs/sources/community/dnd-5e-srd-markdown"
MARKUP = ("_", "*", "<", ">", "[", "]", "`", "&emsp;")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def problems(cand: dict[str, Any], rederived: dict[str, Any] | None) -> list[str]:
    out: list[str] = []
    for rel, digest in cand["pins"].items():
        if sha(REPO / rel) != digest:
            out.append(f"pin {rel}")
    lines: dict[str, list[str]] = {}
    for f in [*cand["facts"], *cand["fact_qualifiers"]]:
        for s in [f["source"], *f.get("more_sources", []), *f.get("table_sources", [])]:
            text = lines.setdefault(
                s["file"],
                (SOURCES / s["file"]).read_text(encoding="utf-8").splitlines(),
            )
            if text[s["line"] - 1] != s["quote"]:
                out.append(f"quote {s['file']}:{s['line']}")
            if s["quote"].count(s["clause"]) != 1:
                out.append(f"clause once {s['file']}:{s['line']}")
        for s in [f["source"], *f.get("more_sources", [])]:
            if any(m in s["clause"] for m in MARKUP):
                out.append(f"markup in claimed clause {s['file']}:{s['line']}")
    keys = {(f["record_key"], f["component_key"]) for f in cand["facts"]}
    qualified = {(q["record_key"], q["component_key"]) for q in cand["fact_qualifiers"]}
    listed = [tuple(k.split("/")) for ks in cand["batches"].values() for k in ks]
    if sorted(listed) != sorted(keys | qualified):
        out.append("batches != fact and qualifier components")
    moved = {(m["record_key"], m["component_key"]) for m in cand["handling_moves"]}
    mixed = {
        (m["record_key"], m["component_key"]) for m in cand["facts_added_to_mixed"]
    }
    structured = {
        (m["record_key"], m["component_key"])
        for m in cand.get("facts_added_to_structured", [])
    }
    if (
        moved & mixed
        or moved & structured
        or mixed & structured
        or moved | mixed | structured != keys
    ):
        out.append("handling partition")
    oracle_rel = next(k for k in cand["pins"] if k.endswith(".json"))
    oracle = json.loads((REPO / oracle_rel).read_text(encoding="utf-8"))
    comps = {
        (c["record_key"], c["semantic_key"]): c["handling"]
        for c in oracle["representation"]["components"]
    }
    # Facts by (record, component, option); "" is the component's own facts.
    held: dict[tuple[str, str, str], list[Any]] = {}
    for c in oracle["representation"]["components"]:
        key3 = (c["record_key"], c["semantic_key"])
        held[(*key3, "")] = c["facts"]
        for o in c["options"]:
            held[(*key3, o["semantic_key"])] = o["facts"]
    for q in cand["fact_qualifiers"]:
        key = (q["record_key"], q["component_key"])
        # C28 adds no option facts; a C28 target is a component-level fact.
        added = (
            []
            if q["option_key"]
            else [
                f["fact"]
                for f in cand["facts"]
                if (f["record_key"], f["component_key"]) == key
            ]
        )
        for target in q["facts"]:
            if (
                target not in held.get((*key, q["option_key"]), [])
                and target not in added
            ):
                out.append(f"qualifier target absent on {'/'.join(key)}")
    span_batch = {r["span_id"]: r["batch_id"] for r in oracle["acceptance"]["records"]}
    of: dict[tuple[str, str], set[str]] = {}
    for b in oracle["representation"]["prose_bindings"]:
        key = (b["record_key"], b["component_key"])
        of.setdefault(key, set()).add(span_batch[b["span_id"]])
    for p in oracle["representation"]["provenance"]:
        key = (p["target_key"][0], p["target_key"][1])
        if p["target_kind"] == "fact" and comps.get(key) == "structured":
            of.setdefault(key, set()).add(span_batch[p["span_id"]])
    for batch, ks in cand["batches"].items():
        for k in ks:
            if of.get(tuple(k.split("/"))) != {batch}:
                out.append(f"batch of {k} is not {batch}")
    if (
        any(comps[k] != "prose_bound" for k in moved)
        or any(comps[k] != "mixed" for k in mixed)
        or any(comps[k] != "structured" for k in structured)
    ):
        out.append("handling read from the base")
    if rederived is not None and rederived != cand:
        out.append("re-derivation differs")
    return out


def rederive() -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "c28.json"
        # The default base is the recorded oracle; --out outside the packet is
        # allowed for it, so this is the same derivation.
        subprocess.run(
            [sys.executable, "-I", str(HERE / "derive_c28.py"), "--out", str(out)],
            check=True,
            capture_output=True,
        )
        return cast(dict[str, Any], json.loads(out.read_text(encoding="utf-8")))


def mutations(cand: dict[str, Any]) -> dict[str, dict[str, Any]]:
    def m(fn: Any) -> dict[str, Any]:
        c = copy.deepcopy(cand)
        fn(c)
        return c

    def of(family: str) -> Callable[[dict[str, Any]], dict[str, Any]]:
        return lambda c: next(f for f in c["facts"] if f["fact"]["family"] == family)

    def first(c: dict[str, Any]) -> dict[str, Any]:
        return cast(dict[str, Any], c["facts"][0])

    sneak = of("extra_damage_dice")
    deflect = of("hit_damage_reduction_reaction")
    return {
        "line_shifted": m(
            lambda c: first(c)["source"].update(line=first(c)["source"]["line"] + 1)
        ),
        "quote_edited": m(
            lambda c: first(c)["source"].update(quote=first(c)["source"]["quote"] + " ")
        ),
        "clause_not_in_quote": m(
            lambda c: first(c)["source"].update(clause="attack thrice")
        ),
        "clause_with_markup": m(lambda c: sneak(c)["source"].update(clause="_Sneak_")),
        "table_cell_edited": m(
            lambda c: sneak(c)["table_sources"][0].update(quote="<td>2d6</td>")
        ),
        "sneak_column_value": m(
            lambda c: sneak(c)["fact"]["count_by_level"][2].update(count=3)
        ),
        "deflect_range": m(
            lambda c: deflect(c)["fact"]["redirect"].update(ranged_within_ft=30)
        ),
        "fact_dropped": m(lambda c: c["facts"].pop()),
        "batch_dropped": m(lambda c: c["batches"]["classes"].pop()),
        "batch_moved": m(
            lambda c: c["batches"]["equipment"].append(c["batches"]["classes"].pop())
        ),
        "handling_swapped": m(
            lambda c: c["facts_added_to_mixed"].append(c["handling_moves"].pop())
        ),
        "pin_broken": m(lambda c: c["pins"].update({next(iter(c["pins"])): "0" * 64})),
        "qualifier_target_absent": m(
            lambda c: c["fact_qualifiers"][0]["facts"][0].update(outcome="success")
        ),
        "qualifier_quote_edited": m(
            lambda c: c["fact_qualifiers"][0]["source"].update(clause="requires smell")
        ),
        "qualifier_dropped": m(lambda c: c["fact_qualifiers"].pop()),
    }


#: Mutations only the byte-for-byte re-derivation can see: a value read from
#: the source, or a whole entry dropped from it. Every other mutation must be
#: refused by the structural checks alone.
VALUE_MUTATIONS = frozenset(
    {"sneak_column_value", "deflect_range", "fact_dropped", "qualifier_dropped"}
)


def membership_problems(
    cand: dict[str, Any], dispositions: dict[str, Any]
) -> tuple[dict[str, int], list[str]]:
    """The per-clause ledger: every obligation clause has exactly one status."""
    sys.path.insert(0, str(HERE))
    import membership

    oracle = json.loads(membership.ORACLE.read_text(encoding="utf-8"))
    out, found = membership.ledger(cand, dispositions, oracle)
    return out["counts"], found


def main() -> None:
    cand = json.loads((HERE / "c28.json").read_text(encoding="utf-8"))
    again = rederive()
    found = problems(cand, again)
    dispositions = json.loads((HERE / "dispositions.json").read_text("utf-8"))
    counts, ledger_found = membership_problems(cand, dispositions)
    found += [f"membership: {p}" for p in ledger_found]
    # The ledger must refuse a dropped disposition and a stale one.
    first = next(iter(dispositions["components"]))
    dropped = copy.deepcopy(dispositions)
    del dropped["components"][first]
    stale = copy.deepcopy(dispositions)
    stale["components"]["glossary.no_such/component"] = {
        "status": "out",
        "why": "seeded",
    }
    ledger_refused = {
        "disposition_dropped": bool(membership_problems(cand, dropped)[1]),
        "disposition_stale": bool(membership_problems(cand, stale)[1]),
    }
    refused = {
        name: bool(problems(bad, again if name in VALUE_MUTATIONS else None))
        for name, bad in mutations(cand).items()
    }
    report = {
        "candidate_sha256": sha(HERE / "c28.json"),
        "facts": len(cand["facts"]),
        "fact_qualifiers": len(cand["fact_qualifiers"]),
        "refused_structurally": sorted(set(refused) - VALUE_MUTATIONS),
        "refused_by_rederivation_only": sorted(VALUE_MUTATIONS),
        "problems": found,
        "mutations_refused": refused,
        "membership_counts": counts,
        "membership_mutations_refused": ledger_refused,
    }
    (HERE / "validation.json").write_text(
        json.dumps(report, indent=1, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    assert not found, found
    assert all(refused.values()), refused
    assert all(ledger_refused.values()), ledger_refused
    print(
        "c28.json valid;",
        len(refused) + len(ledger_refused),
        "seeded mutations each refused; membership",
        counts,
    )


if __name__ == "__main__":
    main()
