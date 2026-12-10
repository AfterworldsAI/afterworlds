"""CRD Issue 15d -- independent checks of raw candidate C18.

REVIEW MATERIAL ONLY. Standard library only, and shares no code with
``derive_c18.py``: it reads the sources its own way. Run from the checkout's
root:

    python review-15d-m1/candidate-c18/validate_c18.py [--candidate PATH]

Writes ``validation.json`` beside the candidate and exits non-zero on the
first failed check. A candidate derived from a non-recorded base (a dry run)
fails ``base_is_the_recorded_c17``, so it can never pass as C18.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
SRC = REPO / "docs/sources/community/dnd-5e-srd-markdown"
RAGE = "classes.barbarian.rage"


def check(out: Path, results: dict[str, object], name: str, ok: bool) -> None:
    results[name] = ok
    if not ok:
        out.write_text(json.dumps(results, indent=1, sort_keys=True) + "\n", "utf-8")
        raise SystemExit(f"FAILED: {name}")


def section(text: list[str], title: str) -> range:
    """1-based line numbers of a feature: its heading to the next heading."""
    start = text.index(f"#### {title}") + 1
    end = start
    while end < len(text) and not text[end].startswith("#"):
        end += 1
    return range(start, end + 1)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidate", type=Path, default=HERE / "c18.json")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if args.dry_run and args.candidate.resolve().parent == HERE:
        raise SystemExit("a dry run validates a candidate outside the packet only")
    cand = json.loads(args.candidate.read_text(encoding="utf-8"))
    out = args.candidate.parent / "validation.json"
    results: dict[str, object] = {}
    ok = lambda name, cond: check(out, results, name, cond)  # noqa: E731

    for rel, digest in cand["pins"].items():
        path = Path(rel) if Path(rel).is_absolute() else REPO / rel
        ok(
            f"pin:{Path(rel).name}",
            hashlib.sha256(path.read_bytes()).hexdigest() == digest,
        )
    (base_rel,) = [
        p
        for p in cand["pins"]
        if p.endswith(".json") and not p.endswith("candidate-c17/c17.json")
    ]
    recorded = (
        not cand.get("dry_run_base")
        and base_rel.startswith("src/afterworlds/ingestion/mechanical/oracles/")
        and base_rel.endswith("-c17.json")
        and cand["anchored_successor_sha256"] == cand["pins"][base_rel]
    )
    if args.dry_run and not recorded:
        # A dry run proves the other checks only; it never passes as C18.
        results["base_is_the_recorded_c17"] = "NOT CHECKED: dry-run base"
    else:
        ok("base_is_the_recorded_c17", recorded)
    base_path = Path(base_rel) if Path(base_rel).is_absolute() else REPO / base_rel
    base = json.loads(base_path.read_text(encoding="utf-8"))
    c17_rel = next(p for p in cand["pins"] if p.endswith("candidate-c17/c17.json"))
    c17 = json.loads((REPO / c17_rel).read_text(encoding="utf-8"))
    comps = {
        (c["record_key"], c["semantic_key"]): c
        for c in base["representation"]["components"]
    }
    ok(
        "base_is_schema_29_and_holds_every_c17_fact",
        base["representation_schema"]["version"] == "5d-representation-schema-29"
        and all(
            f["fact"] in comps[(f["record_key"], f["component_key"])]["facts"]
            for f in c17["facts"]
        ),
    )

    text = (SRC / "classes.md").read_text(encoding="utf-8").splitlines()
    rage = section(text, "Level 1: Rage")
    (fact,) = cand["facts"]
    src = fact["source"]
    ok(
        "one_fact_on_rage_quoting_its_line",
        (fact["record_key"], fact["component_key"]) == (RAGE, "rage")
        and src["file"] == "classes.md"
        and text[src["line"] - 1] == src["quote"]
        and src["clause"] in src["quote"]
        and src["line"] in rage,
    )
    worn = re.search(r"if you aren't wearing (\w+) armor", src["quote"])
    ok(
        "entry_is_refused_while_wearing_heavy",
        worn is not None
        and worn.group(1) == "Heavy"
        and "enter it as a Bonus Action" in src["quote"]
        and fact["fact"]
        == {"family": "effect_entry_restriction", "refused_while_wearing": "heavy"},
    )
    rage_rage = comps[(RAGE, "rage")]
    ok(
        "beside_the_typed_bonus_action_entry_already_mixed",
        {"family": "action_economy", "cost": "bonus_action"} in rage_rage["facts"]
        and rage_rage["handling"] == "mixed"
        and cand["handling_moves"] == []
        and all(x["family"] != "effect_entry_restriction" for x in rage_rage["facts"]),
    )

    # Wearing versus donning, read from the chapter itself.
    pairs = {
        n
        for n, line in enumerate(text, start=1)
        if "Heavy armor" in line and re.search(r"\bRage\b", line)
    }
    ok("rage_and_heavy_armor_meet_on_three_lines", pairs == {236, 250, 331})
    ok(
        "only_the_entry_line_is_wearing_the_others_are_donning",
        src["line"] == 236
        and "wearing Heavy armor" in text[235]
        and "don Heavy armor" not in text[235]
        and all(
            "don Heavy armor" in text[n - 1] and "wearing" not in text[n - 1]
            for n in (250, 331)
        ),
    )
    duration = comps[(RAGE, "duration")]
    ok(
        "donning_stays_c17s_early_end_on_duration",
        any(
            x["family"] == "effect_ends_early"
            and {"dons_armor": "heavy", "has_condition": None} in x["when"]
            for x in duration["facts"]
        ),
    )
    # Effective source: :331 (Persistent Rage) is outside, and nothing else
    # states or lifts the entry restriction.
    outside = {n for g in cand["not_in_this_candidate"] for n in g.get("lines", [])}
    ok("persistent_rage_is_listed_outside", 331 in outside and 331 not in rage)
    entering = {
        n
        for n, line in enumerate(text, start=1)
        if re.search(r"\benter (it|your Rage|a Rage)\b", line)
    }
    ok(
        "only_one_line_states_how_rage_is_entered_with_armor",
        {n for n in entering if "armor" in text[n - 1]} == {236},
    )

    # Supersession: exactly C17's :236 prose entry becomes typed; the rest
    # stands. (Not a Rules Package override.)
    left17 = c17["left_prose_bound"]
    removed = [g for g in left17 if g not in cand["left_prose_bound"]]
    ok(
        "supersedes_exactly_c17s_entry_clause",
        len(removed) == 1
        and removed[0]["lines"] == [src["line"]]
        and removed[0]["clause"] == src["clause"]
        and [g for g in left17 if g is not removed[0]] == cand["left_prose_bound"]
        and cand["supersedes_c17_prose"]["line"] == src["line"]
        and cand["supersedes_c17_prose"]["clause"] == src["clause"],
    )
    # Every non-blank line of Rage is typed (C17 or C18), left prose or outside.
    typed = {
        s["line"]
        for f in [*c17["facts"], fact]
        for s in [f["source"], *f.get("more_sources", [])]
        if f["record_key"] == RAGE
    }
    left = {n for g in cand["left_prose_bound"] for n in g["lines"]}
    swept = {n for n in rage if text[n - 1].strip()}
    ok("every_line_of_rage_is_accounted_for", swept <= typed | left)
    ok(
        "line_236_is_wholly_typed_now",
        236 in typed and 236 not in left,
    )
    results["counts"] = {"rage_lines": len(swept), "typed_lines": sorted(typed)}
    out.write_text(json.dumps(results, indent=1, sort_keys=True) + "\n", "utf-8")
    print("all", sum(v is True for v in results.values()), "checks passed")


if __name__ == "__main__":
    main()
