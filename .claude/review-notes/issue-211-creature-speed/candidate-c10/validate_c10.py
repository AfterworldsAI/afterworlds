"""Independent checks on raw candidate C10 (#211 M2b3c). REVIEW MATERIAL ONLY.

Re-reads the sources without the deriver's parser and checks what
``derive_c10.py`` wrote, on a checkout carrying schema 23. Run from the
repository root after the deriver:

    PYTHONIOENCODING=utf-8 python \
        .claude/review-notes/issue-211-creature-speed/candidate-c10/validate_c10.py

Writes ``validation.json``. Each check is named; any failure exits non-zero.
Three negative controls run the same checks on a deliberately broken copy and
must fail: a changed figure, a dropped hover mark and a duplicated speed.
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

from afterworlds.ingestion.mechanical.representation import (
    REPRESENTATION_SCHEMA_VERSION,
    ComponentDraft,
    ComponentHandling,
    CreatureSize,
    CreatureSizeFact,
    CreatureSpeedFact,
    RecordDraft,
    RecordKind,
    RepresentationDraft,
    fact_from_payload,
    fact_invariant_violations,
    fact_key,
    post_schema_3_violations,
    representation_schema_hash,
)
from afterworlds.ingestion.mechanical.validation import _validate_creature_speeds

REPO = Path.cwd()
HERE = REPO / ".claude/review-notes/issue-211-creature-speed/candidate-c10"
SRC = REPO / "docs/sources/community/dnd-5e-srd-markdown"
FILES = ("monsters-A-Z.md", "animals.md", "spells.md", "magic-items.md")
PREVIOUS_SCHEMA = "5d-representation-schema-22"
#: A second reading of a Speed entry: every "<Label >N ft." with what follows
#: it up to the next comma, found anywhere in the line.
TOKEN = re.compile(
    r"(?:^|, )((?:[A-Z][a-z]+ (?:or [A-Z][a-z]+ )?)?\d+ ft\.(?: \([^)]*\))?)"
)
#: A second reading of a Shape-Shift trait: each parenthesized group of speeds.
GROUP = re.compile(r"\(((?:Speed )?\d+ ft\.[^)]*)\)")
FEET = re.compile(r"(\d+) ft\.")
SIZE = CreatureSizeFact(sizes=(CreatureSize.MEDIUM,))


def load(name: str) -> Any:
    return json.loads((HERE / name).read_bytes())


def expected_from_token(token: str) -> list[tuple[Any, ...]]:
    """What one printed token should be typed as, read independently:
    (mode, feet, hover, form, variant, level, choice)."""
    qualifier = token.split(" (", 1)[1].rstrip(")") if " (" in token else ""
    head = token.split(" (", 1)[0]
    words = head.split(" ")
    feet = int(words[-2])
    modes = [w.lower() for w in words[:-2] if w != "or"] or ["walk"]
    hover = qualifier == "hover"
    form = qualifier.split(" ")[0] if qualifier.endswith(" form only") else None
    level = (
        int(qualifier.split(" ")[2].rstrip("+"))
        if qualifier.startswith("requires level ")
        else None
    )
    variant = (
        qualifier.split(" ")[0].lower()
        if qualifier.endswith(" only") and form is None
        else None
    )
    choice = qualifier == "GM's choice"
    known = hover or form or level or variant or choice or qualifier == ""
    assert known, token
    return [(m, feet, hover, form, variant, level, choice) for m in modes]


def as_tuple(f: dict[str, Any]) -> tuple[Any, ...]:
    return (
        f["mode"],
        f["feet"],
        f.get("hover", False),
        f.get("form"),
        f.get("variant"),
        f.get("minimum_spell_level"),
        f.get("gamemaster_choice", False),
    )


def run_checks(
    candidate: dict[str, Any], corr: list[dict[str, Any]], inventory: dict[str, Any]
) -> dict[str, Any]:
    oracle_path = next(p for p in candidate["pins"] if p.endswith("-15b-c9.json"))
    oracle = json.loads((REPO / oracle_path).read_bytes())
    components = {
        (c["record_key"], c["semantic_key"]): c
        for c in oracle["representation"]["components"]
    }
    sized = {
        k
        for k, c in components.items()
        if any(f["family"] == "creature_size" for f in c["facts"])
    }
    src = {f: (SRC / f).read_text("utf-8").split("\n") for f in FILES}
    results: dict[str, Any] = {}

    def check(name: str, ok: bool, detail: Any = None) -> None:
        results[name] = {"ok": bool(ok), **({"detail": detail} if detail else {})}

    check(
        "pins_hold",
        all(
            hashlib.sha256((REPO / p).read_bytes()).hexdigest() == h
            for p, h in candidate["pins"].items()
        ),
    )
    check(
        "schema_is_23",
        candidate["schema"]["version"] == REPRESENTATION_SCHEMA_VERSION
        and candidate["schema"]["hash"] == representation_schema_hash(),
        REPRESENTATION_SCHEMA_VERSION,
    )
    keys = {(r["record_key"], r["component_key"]) for r in candidate["facts"]}
    check("extent_is_exactly_the_sized_profiles", keys == sized, len(keys ^ sized))
    every = {
        (f, n + 1) for f in FILES for n, x in enumerate(src[f]) if x.startswith("**Speed**")
    }
    claimed = [(r["file"], r["speed_line"]) for r in corr]
    check("every_speed_line_claimed_once", sorted(claimed) == sorted(every), len(every))
    check(
        "speed_line_inside_its_stat_block",
        all(
            r["stat_block_lines"][0] <= r["speed_line"] <= r["stat_block_lines"][1]
            for r in corr
        ),
    )
    traits = {
        (f, n + 1)
        for f in FILES
        for n, x in enumerate(src[f])
        if x.startswith("**_Shape-Shift._**") and "Speed" in x
    }
    shapes = [r["shape_shift"] for r in candidate["facts"] if r["shape_shift"]]
    check(
        "every_shape_shift_speed_trait_claimed_once",
        sorted((s["source"]["file"], s["source"]["line"]) for s in shapes)
        == sorted(traits),
        len(traits),
    )
    check(
        "quotes_match_source",
        all(src[r["file"]][r["speed_line"] - 1] == r["quote"] for r in corr)
        and all(
            src[r["source"]["file"]][r["source"]["line"] - 1] == r["source"]["quote"]
            for r in candidate["facts"]
        )
        and all(
            src[s["source"]["file"]][s["source"]["line"] - 1] == s["source"]["quote"]
            for s in shapes
        ),
    )

    bad_tokens, bad_walk, bad_typed, bad_hover = [], [], [], []
    for row in candidate["facts"]:
        quote = row["source"]["quote"]
        body = quote.removeprefix("**Speed** ").removesuffix("<br>").rstrip()
        tokens = TOKEN.findall(body)
        if ", ".join(tokens) != body:
            bad_tokens.append(row["record_key"])
        plain_walk = [
            f for f in row["facts"] if as_tuple(f)[0] == "walk" and len(f) == 3
        ]
        if len(plain_walk) != 1 or f"{plain_walk[0]['feet']} ft." != tokens[0]:
            bad_walk.append(row["record_key"])
        expected = sorted(t for token in tokens for t in expected_from_token(token))
        if expected != sorted(as_tuple(f) for f in row["facts"]):
            bad_typed.append(row["record_key"])
        hover_printed = sum(t.endswith("(hover)") for t in tokens)
        if sum(f.get("hover", False) for f in row["facts"]) != hover_printed:
            bad_hover.append(row["record_key"])
    check("every_entry_read", not bad_tokens, bad_tokens)
    check("one_true_form_walk_speed_equal_to_the_first_figure", not bad_walk, bad_walk)
    check("every_printed_entry_typed_exactly_as_printed", not bad_typed, bad_typed)
    check("hover_exactly_where_printed", not bad_hover, bad_hover)

    bad_shapes = []
    for s in shapes:
        quote = s["source"]["quote"]
        groups = GROUP.findall(quote)
        if groups:
            want = sorted(int(x) for g in groups for x in FEET.findall(g))
            got = sorted(f["feet"] for f in s["facts"])
            hover = sum(g.count("[hover]") for g in groups)
            if want != got or hover != sum(f.get("hover", False) for f in s["facts"]):
                bad_shapes.append(s["source"]["line"])
            if len({f["form"] for f in s["facts"]}) != len(groups):
                bad_shapes.append(s["source"]["line"])
        elif "Fly Speed is available only in its true form" not in quote or [
            f["mode"] for f in s["facts"]
        ] != ["walk"]:
            bad_shapes.append(s["source"]["line"])
        if any("form" not in f for f in s["facts"]):
            bad_shapes.append(s["source"]["line"])
    check("shape_shift_form_speeds_typed_with_their_form", not bad_shapes, bad_shapes)
    check(
        "nothing_held",
        inventory["held"] == 0 and all("held" not in r for r in candidate["facts"]),
    )

    invalid, dup_keys, relational, illegal_22 = [], [], [], []
    for row in candidate["facts"]:
        payloads = [*row["facts"], *(row["shape_shift"] or {"facts": []})["facts"]]
        built = [fact_from_payload(f, declared_family="creature_speed") for f in payloads]
        for fact, payload in zip(built, payloads, strict=True):
            assert isinstance(fact, CreatureSpeedFact)
            if fact_invariant_violations(fact) or post_schema_3_violations(
                fact, REPRESENTATION_SCHEMA_VERSION
            ):
                invalid.append(row["record_key"])
            conditioned = len(payload) > 3
            if bool(post_schema_3_violations(fact, PREVIOUS_SCHEMA)) != conditioned:
                illegal_22.append(row["record_key"])
        existing = {
            fact_key(fact_from_payload(f))
            for f in components[(row["record_key"], row["component_key"])]["facts"]
        }
        new = [fact_key(f) for f in built]
        if len(set(new)) != len(new) or existing & set(new):
            dup_keys.append(row["record_key"])
        component = ComponentDraft(
            record_key=row["record_key"],
            semantic_key=row["component_key"],
            handling=ComponentHandling.STRUCTURED,
            facts=(SIZE, *built),
        )
        draft = RepresentationDraft(
            records=(RecordDraft(semantic_key=row["record_key"], kind=RecordKind.CREATURE),),
            components=(component,),
            prose_bindings=(),
            relationships=(),
            references=(),
            provenance=(),
        )
        if _validate_creature_speeds(draft):
            relational.append(row["record_key"])
    check("facts_rebuild_and_hold_invariants_under_23", not invalid, invalid)
    check(
        "only_conditioned_facts_need_schema_23",
        not illegal_22,
        illegal_22,
    )
    check("relational_rule_holds_per_profile", not relational, relational)
    check("fact_keys_distinct_within_component", not dup_keys, dup_keys)
    check(
        "no_accepted_creature_speed",
        not any(
            f["family"] == "creature_speed"
            for c in components.values()
            for f in (*c["facts"], *(g for o in c.get("options", []) for g in o["facts"]))
        ),
    )
    total = sum(
        len(r["facts"]) + len((r["shape_shift"] or {"facts": []})["facts"])
        for r in candidate["facts"]
    )
    check(
        "inventory_counts",
        inventory["typed_facts"] == total
        and inventory["profiles"] == len(candidate["facts"])
        and sum(len(r["typed"]) for r in corr) == total,
        total,
    )
    return results


def negative_controls(
    candidate: dict[str, Any], corr: list[dict[str, Any]], inventory: dict[str, Any]
) -> dict[str, Any]:
    """Break one thing on a copy; the named check must then fail."""
    out: dict[str, Any] = {}

    def broken(mutate: Any, must_fail: str) -> None:
        c = copy.deepcopy(candidate)
        name = mutate(c)
        failed = not run_checks(c, corr, inventory)[must_fail]["ok"]
        out[name] = {"ok": failed, "must_fail": must_fail}

    def changed_figure(c: dict[str, Any]) -> str:
        c["facts"][0]["facts"][0]["feet"] += 5
        return "control_changed_figure_refused"

    def dropped_hover(c: dict[str, Any]) -> str:
        row = next(r for r in c["facts"] if any(f.get("hover") for f in r["facts"]))
        next(f for f in row["facts"] if f.get("hover")).pop("hover")
        return "control_dropped_hover_refused"

    def duplicated_speed(c: dict[str, Any]) -> str:
        row = c["facts"][0]
        row["facts"].append(dict(row["facts"][0], feet=row["facts"][0]["feet"] + 5))
        return "control_duplicated_speed_refused"

    broken(changed_figure, "every_printed_entry_typed_exactly_as_printed")
    broken(dropped_hover, "hover_exactly_where_printed")
    broken(duplicated_speed, "relational_rule_holds_per_profile")
    return out


def main() -> int:
    candidate, corr, inventory = (
        load("c10.json"),
        load("correspondence.json"),
        load("inventory.json"),
    )
    results = run_checks(candidate, corr, inventory)
    results.update(negative_controls(candidate, corr, inventory))
    text = json.dumps(results, indent=1, sort_keys=True) + "\n"
    (HERE / "validation.json").write_text(text, "utf-8")
    failed = [k for k, v in results.items() if not v["ok"]]
    print(f"{len(results) - len(failed)}/{len(results)} checks pass", failed or "")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
