"""CRD Issue 15d C28 -- offline span leads for each candidate fact (stdlib).

REVIEW MATERIAL ONLY. From the checkout root:

    python -I review-15d-m2/native-c28/candidate/span_leads.py

For each fact, the bound span (C27 prose binding) each claimed clause would sit
in, joined from the concurrent c28-source lane's ``span_lead`` (matched by the
recorded span length against the clause's paragraph or sentence), then held to
the recorded C27 oracle: the span must be one of the component's own bound
spans. A clause the lane has no row for is led from the pinned SRD paragraph
itself (``srd_lead``: exact quote, unique match, exact length). This is a
**lead**, not proof: the span text lives in the private
release store, and the native builder's ``--dry`` span search is what proves
each needle sits in its span. Writes ``span_leads.json``; exits 1 if any clause
has no lead or a lead outside its component. No clause is ever looked up on
another component: each fact cites only its own component's spans.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
LANE = REPO / "review-15d-m2/c28-source/c28-source.json"
SUPP = REPO / "review-15d-m2/c28-source/supplement/supplement.json"
ORACLE = REPO / (
    "src/afterworlds/ingestion/mechanical/oracles/"
    "srd-5-2-1-corpus-8781d4e0-a3b-c27.json"
)
SRD = REPO / "docs/sources/community/dnd-5e-srd-markdown"
CORRECTIONS = HERE / "source_corrections.json"
# The lane's own derivation helpers, so a fallback lead is matched the same way.
_spec = importlib.util.spec_from_file_location(
    "derive_c28_source", REPO / "review-15d-m2/c28-source/derive_c28_source.py"
)
assert _spec and _spec.loader
DERIVE = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(DERIVE)


def srd_lead(
    idx: dict[str, Any], key: tuple[str, str], s: dict[str, Any]
) -> dict[str, Any]:
    """Lead for a clause the lane has no row for: the cited line must equal the
    quote exactly, the quote must occur once in its file and the clause once in
    the quote; the paragraph (or sentence run) length must then match exactly
    one of the component's own bound spans. Ambiguous, sole-span or no match
    returns ``span_id: None``; the builder's ``--dry`` still proves the span."""
    lines = (SRD / s["file"]).read_text(encoding="utf-8").splitlines()
    n = s["line"] - 1
    if not (0 <= n < len(lines)) or lines[n] != s["quote"]:
        return {"span_id": None, "refused": "quote is not the cited line"}
    if sum(line.count(s["quote"]) for line in lines) != 1:
        return {"span_id": None, "refused": "quote not unique in file"}
    if s["quote"].count(s["clause"]) != 1:
        return {"span_id": None, "refused": "clause not once in quote"}
    para = DERIVE.paragraph(lines, n)
    lead: dict[str, Any] = DERIVE.span_lead(
        idx, key, DERIVE.candidates(lines, para, s["clause"])
    )
    if lead.get("matched") == "sole_bound_span":
        return {**lead, "span_id": None, "refused": "only a sole-bound-span fit"}
    return {**lead, "paragraph_lines": [para[0] + 1, para[-1] + 1]}


def table_block_lead(
    idx: dict[str, Any], key: tuple[str, str], s: dict[str, Any]
) -> dict[str, Any]:
    """Lead for a clause in an HTML table cell (a class's Core Traits row):
    the raw block from the table's bold caption line through ``</table>``,
    lines joined by newlines, must match exactly one of the component's own
    bound spans by length. Exact and unique only; never a sole-span fit."""
    lines = (SRD / s["file"]).read_text(encoding="utf-8").splitlines()
    n = s["line"] - 1
    if not (0 <= n < len(lines)) or s["clause"] not in lines[n]:
        return {"span_id": None, "refused": "clause is not on the cited line"}
    opens = [i for i in range(n, -1, -1) if lines[i].strip() == "<table>"]
    closes = [i for i in range(n, len(lines)) if lines[i].strip() == "</table>"]
    if not opens or not closes or "</table>" in "".join(lines[opens[0] : n]):
        return {"span_id": None, "refused": "not inside a table"}
    a = opens[0] - 1
    while a >= 0 and not lines[a].strip():
        a -= 1
    if a < 0 or not re.fullmatch(r"\*\*[^*]+\*\*", lines[a]):
        return {"span_id": None, "refused": "table has no bold caption"}
    block = "\n".join(lines[a : closes[0] + 1])
    lead: dict[str, Any] = DERIVE.span_lead(idx, key, [("table_block_raw", block)])
    if lead.get("matched") != "table_block_raw":
        return {"span_id": None, "refused": "table block matches no bound span"}
    return {**lead, "block_lines": [a + 1, closes[0] + 1]}


LeadKey = tuple[str, str, str, int, str]


def lead_key(record: str, component: str, s: dict[str, Any]) -> LeadKey:
    """One lead per claimed clause. Several clauses on one line (a glossary
    entry's sentences) sit in different spans, so the line alone is not a key."""
    return (record, component, s["file"], s["line"], s["clause"])


def index_leads(rows: list[dict[str, Any]]) -> dict[LeadKey, dict[str, Any]]:
    """The lane's span leads by clause. Two rows leading the same clause to
    different spans are a conflict, refused rather than one silently kept."""
    out: dict[LeadKey, dict[str, Any]] = {}
    for r in rows:
        for s in [
            *([r["source"]] if "source" in r else []),
            *r.get("more_sources", []),
        ]:
            if not s.get("span_lead"):
                continue
            k = lead_key(r["record_key"], r["component_key"], s)
            lead = s["span_lead"]
            if lead.get("matched") == "sole_bound_span":
                # A length-free fit, refused as srd_lead refuses it: the
                # :5599 lead sat in a span that does not hold the clause.
                lead = {**lead, "span_id": None, "refused": "sole-bound-span fit"}
            prior = out.setdefault(k, lead)
            if prior["span_id"] != lead["span_id"]:
                out[k] = {**prior, "span_id": None, "refused": "conflicting leads"}
    return out


def main() -> None:
    cand = json.loads((HERE / "c28.json").read_text(encoding="utf-8"))
    lane = json.loads(LANE.read_text(encoding="utf-8"))["rows"]
    # The supplement's new_fact rows carry span leads of the same shape.
    lane += [
        r
        for r in json.loads(SUPP.read_text(encoding="utf-8"))["rows"]
        if r.get("disposition") == "new_fact"
    ]
    full_oracle = json.loads(ORACLE.read_text(encoding="utf-8"))
    oracle = full_oracle["representation"]
    idx = DERIVE.oracle_index(full_oracle)
    own: dict[tuple[str, str], set[str]] = {}
    for b in oracle.get("prose_bindings", []):
        own.setdefault((b["record_key"], b["component_key"]), set()).add(
            str(b["span_id"])
        )
    # A structured component binds no prose: its own spans are those its
    # accepted facts' provenance names, matched by exact length like any other.
    structured = {
        (c["record_key"], c["semantic_key"])
        for c in oracle["components"]
        if c["handling"] == "structured"
    }
    by_provenance: dict[tuple[str, str], set[str]] = {}
    for p in oracle["provenance"]:
        key = (p["target_key"][0], p["target_key"][1])
        if p["target_kind"] == "fact" and key in structured:
            by_provenance.setdefault(key, set()).add(str(p["span_id"]))
    own.update(by_provenance)
    idx = {
        **idx,
        "bound": {
            **idx["bound"],
            **{k: sorted(v) for k, v in by_provenance.items()},
        },
    }
    by_clause = index_leads(lane)
    out: list[dict[str, Any]] = []
    missing: list[str] = []
    derived: list[dict[str, Any]] = []
    for f in [*cand["facts"], *cand["fact_qualifiers"]]:
        key = (f["record_key"], f["component_key"])
        clauses = []
        for s in [f["source"], *f.get("more_sources", [])]:
            lead = by_clause.get(lead_key(*key, s))
            if lead is None or lead.get("span_id") is None:
                # The lane has no row, or a row it could not lead: derive from
                # the pinned SRD, paragraph forms first, then the table block.
                lead = srd_lead(idx, key, s)
                if lead.get("span_id") is None:
                    lead = table_block_lead(idx, key, s)
                if lead.get("span_id"):
                    derived.append({"component": "/".join(key), **s, "lead": lead})
            where = f"{'/'.join(key)}:{s['line']} {s['clause'][:40]!r}"
            if lead.get("span_id") is None:
                missing.append(f"{where} no lead ({lead.get('refused', 'none')})")
                continue
            if own and lead["span_id"] not in own.get(key, set()):
                missing.append(f"{where} lead outside component")
            clauses.append(
                {"line": s["line"], "clause": s["clause"], "span_id": lead["span_id"]}
            )
        out.append(
            {
                "component": "/".join(key),
                "family": f["fact"]["family"] if "fact" in f else "fact_qualifier",
                "clauses": clauses,
                "spans": sorted({c["span_id"] for c in clauses}),
            }
        )
    # Each source correction must be led to the span it names, on its new
    # component, and nothing may still cite the clause on the lane's component.
    for c in json.loads(CORRECTIONS.read_text(encoding="utf-8"))["corrections"]:
        rec, line, clause = c["record_key"], c["line"], c["clause"]
        got = {
            (r["component"], x["span_id"])
            for r in out
            for x in r["clauses"]
            if x["line"] == line and x["clause"] == clause
        }
        if got != {(f"{rec}/{c['component']}", c["span_id"])}:
            missing.append(f"{rec}/{c['component']}:{line} correction led {got}")
    report = {
        "lane_sha256": hashlib.sha256(LANE.read_bytes()).hexdigest(),
        "supplement_sha256": hashlib.sha256(SUPP.read_bytes()).hexdigest(),
        "source_corrections_sha256": hashlib.sha256(
            CORRECTIONS.read_bytes()
        ).hexdigest(),
        "candidate_sha256": hashlib.sha256(
            (HERE / "c28.json").read_bytes()
        ).hexdigest(),
        "bindings_read": bool(own),
        "leads": out,
        # Clauses the lane has no row for, led from the pinned SRD paragraph.
        "srd_derived_leads": derived,
        "srd_sha256": {
            f: hashlib.sha256((SRD / f).read_bytes()).hexdigest()
            for f in sorted({d["file"] for d in derived})
        },
        "missing": missing,
    }
    (HERE / "span_leads.json").write_text(
        json.dumps(report, indent=1, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(len(out), "facts;", len(missing), "clauses without a component lead")
    for m in missing:
        print("  ", m)
    sys.exit(1 if missing else 0)


if __name__ == "__main__":
    main()
