"""CRD Issue 15d -- derive raw candidate C18 (Rage's Heavy armor entry restriction).

REVIEW MATERIAL ONLY: accepts, records and changes nothing. Standard library
only, so it reads no project code. Run from the checkout's root once C17 is
recorded:

    python review-15d-m1/candidate-c18/derive_c18.py

Reads the pinned classes.md, the C17 raw candidate and the **recorded** C17
successor, and writes ``c18.json``: one fact, parsed from classes.md:236.

No fabricated base. The default base is the recorded
``oracles/...-c17.json``; it must exist, be at schema 29 and hold every one of
C17's nine facts as ``candidate-c17/c17.json`` types them. ``--base`` may name
another file (the approved SIMULATED preview, say) only together with
``--out`` outside this directory, so a dry run can never become ``c18.json``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
SOURCES = "docs/sources/community/dnd-5e-srd-markdown"
CLASSES = "classes.md"
ORACLE = (
    "src/afterworlds/ingestion/mechanical/oracles/"
    "srd-5-2-1-corpus-8781d4e0-a3b-c17.json"
)
C17_CANDIDATE = "review-15d-m1/candidate-c17/c17.json"
C17_CANDIDATE_SHA = "0802ad76d421356f1e988ce8cab67d1107c344d2c61f7db2ca18bbcd8f593bfd"  # noqa: E501  # pragma: allowlist secret
SCHEMA_29 = (
    "5d-representation-schema-29",
    "ed6ff27fe85be0593a3bc4746f47f96846b7dbf499615688d35ec1fcf699abcd",  # pragma: allowlist secret  # noqa: E501
)
RAGE = "classes.barbarian.rage"
ENTRY = re.compile(
    r"You can enter it as an? ([A-Z][a-z]+ [A-Z][a-z]+) if you aren't wearing "
    r"([A-Z][a-z]+) armor\."
)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def entry_line(lines: list[str]) -> int:
    """The 1-based line under Rage's heading stating its entry, exactly once."""
    start = lines.index("#### Level 1: Rage")
    end = next(i for i in range(start + 1, len(lines)) if lines[i].startswith("#"))
    (n,) = [i + 1 for i in range(start, end) if ENTRY.search(lines[i])]
    return n


def check_base(oracle: dict, c17: dict) -> dict:
    """The base is recorded C17: schema 29, every C17 fact in place, and no
    entry restriction yet. Returns rage / rage."""
    schema = oracle["representation_schema"]
    assert (schema["version"], schema["hash"]) == SCHEMA_29, schema
    comps = {
        (c["record_key"], c["semantic_key"]): c
        for c in oracle["representation"]["components"]
    }
    for f in c17["facts"]:
        held = comps[(f["record_key"], f["component_key"])]["facts"]
        assert f["fact"] in held, ("C17 fact missing from the base", f["fact"])
    rage = comps[(RAGE, "rage")]
    assert rage["handling"] == "mixed", rage["handling"]
    assert {"family": "action_economy", "cost": "bonus_action"} in rage["facts"]
    assert all(x["family"] != "effect_entry_restriction" for x in rage["facts"])
    return rage


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", type=Path, default=REPO / ORACLE)
    parser.add_argument("--out", type=Path, default=HERE / "c18.json")
    args = parser.parse_args()
    recorded = args.base.resolve() == (REPO / ORACLE).resolve()
    if not recorded and args.out.resolve().parent == HERE:
        raise SystemExit("a non-recorded base may only be written outside the packet")
    if not args.base.exists():
        raise SystemExit(f"base not found: {args.base} (is C17 recorded yet?)")

    c17_path = REPO / C17_CANDIDATE
    assert sha(c17_path) == C17_CANDIDATE_SHA, "C17 candidate is not the approved one"
    c17 = json.loads(c17_path.read_text(encoding="utf-8"))
    oracle = json.loads(args.base.read_text(encoding="utf-8"))
    check_base(oracle, c17)

    lines = (REPO / SOURCES / CLASSES).read_text(encoding="utf-8").splitlines()
    n = entry_line(lines)
    m = ENTRY.search(lines[n - 1])
    assert m and m.group(1) == "Bonus Action"
    clause = f"if you aren't wearing {m.group(2)} armor"
    assert clause in lines[n - 1]
    # The line C17 left as prose for exactly this clause.
    (left,) = [g for g in c17["left_prose_bound"] if g.get("clause") == clause]
    assert left["lines"] == [n], left
    fact = {
        "record_key": RAGE,
        "component_key": "rage",
        "fact": {
            "family": "effect_entry_restriction",
            "refused_while_wearing": m.group(2).lower(),
        },
        "source": {"file": CLASSES, "line": n, "quote": lines[n - 1], "clause": clause},
    }
    reviewed = json.loads((HERE / "reviewed.json").read_text(encoding="utf-8"))
    base_rel = ORACLE if recorded else str(args.base)
    candidate = {
        "candidate_id": "15d-C18-rage-entry-restriction",
        "status": "RAW CANDIDATE: not accepted, minted, recorded or published",
        "dry_run_base": not recorded,
        "anchored_successor_sha256": sha(args.base),
        "baseline": {
            "successor": "C17",
            "oracle": args.base.name,
            "release_version": oracle["release_binding"]["release_version"],
            "schema": oracle["representation_schema"]["version"],
        },
        "schema_delta": {
            "to": "5d-representation-schema-30",
            "new_families": ["effect_entry_restriction"],
            "new_vocabulary": {},
        },
        "pins": {
            base_rel: sha(args.base),
            f"{SOURCES}/{CLASSES}": sha(REPO / SOURCES / CLASSES),
            C17_CANDIDATE: C17_CANDIDATE_SHA,
        },
        "facts": [fact],
        # rage / rage is already mixed in C17.
        "handling_moves": [],
        # C17's prose list, less the one clause typed here.
        "left_prose_bound": [g for g in c17["left_prose_bound"] if g is not left],
    }
    candidate.update(reviewed)
    args.out.write_text(
        json.dumps(candidate, indent=1, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(
        "1 fact, 0 handling moves,", "DRY RUN base" if not recorded else "recorded base"
    )


if __name__ == "__main__":
    main()
