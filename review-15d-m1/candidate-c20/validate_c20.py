"""CRD Issue 15d -- independent checks of raw candidate C20.

REVIEW MATERIAL ONLY. Standard library only, and shares no code with
``derive_c20.py``: it reads the sources at fixed line numbers and writes each
expected payload out by hand rather than parsing it. Run from the checkout's
root:

    python review-15d-m1/candidate-c20/validate_c20.py [--candidate PATH]

Writes ``validation.json`` beside the candidate and exits non-zero on the
first failed check. Then it re-runs every check on seeded mutations of the
candidate (each must be refused) and records which check refused each one. A
candidate derived from a non-recorded base fails
``base_is_the_recorded_c19``, so it can never pass as C20.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
SRC = REPO / "docs/sources/community/dnd-5e-srd-markdown"
ORACLE = (
    "src/afterworlds/ingestion/mechanical/oracles/"
    "srd-5-2-1-corpus-8781d4e0-a3b-c19.json"
)
RAGE = "classes.barbarian.rage"
RELENTLESS = ("classes.barbarian.relentless_rage", "relentless_rage")
PERSISTENT = ("classes.barbarian.persistent_rage", "persistent_rage")
CEILING = ("play.damage_and_healing", "receiving_healing")
FERAL = ("classes.barbarian.feral_instinct", "feral_instinct")
BATCHES = {
    "classes": sorted("/".join(k) for k in (RELENTLESS, PERSISTENT, FERAL)),
    "combat-damage-breaking": ["/".join(CEILING)],
}
#: The new families; Feral Instinct reuses the accepted ``advantage`` family.
NEW_FAMILIES = sorted(
    {
        "zero_hit_point_save_option",
        "feature_use_restoration",
        "effect_duration_replacement",
        "effect_ends_early_replacement",
        "hit_point_ceiling",
    }
)
#: The source lines, at fixed numbers, exactly as printed.
L300 = "Your instincts are so honed that you have Advantage on Initiative rolls."
L315 = (
    "Your Rage can keep you fighting despite grievous wounds. If you drop to 0 Hit "
    "Points while your Rage is active and don't die outright, you can make a DC 10 "
    "Constitution saving throw. If you succeed, your Hit Points instead change to "
    "a number equal to twice your Barbarian level."
)
L317 = (
    "Each time you use this feature after the first, the DC increases by 5. When "
    "you finish a Short or Long Rest, the DC resets to 10."
)
L329 = (
    "When you roll Initiative, you can regain all expended uses of Rage. After you "
    "regain uses of Rage in this way, you can't do so again until you finish a "
    "Long Rest."
)
L331 = (
    "In addition, your Rage is so fierce that it now lasts for 10 minutes without "
    "you needing to do anything to extend it from round to round. Your Rage ends "
    "early if you have the Unconscious condition (not just the Incapacitated "
    "condition) or don Heavy armor."
)
L1205_CLAUSE = "Your Hit Points can't exceed your Hit Point maximum"
#: Expected payloads, written by hand.
EXPECTED = {
    RELENTLESS: [
        {
            "family": "zero_hit_point_save_option",
            "while_active": {"record_key": RAGE, "component_key": "rage"},
            "save": "constitution",
            "dc": 10,
            "dc_increase_per_later_use": 5,
            "dc_resets_on_finishing": ["short_rest", "long_rest"],
            "hit_points_on_success": {
                "class_record_key": "classes.barbarian",
                "times": 2,
            },
        }
    ],
    PERSISTENT: [
        {
            "family": "feature_use_restoration",
            "uses_of": {"record_key": RAGE, "component_key": "rage"},
            "on": "rolling_initiative",
            "not_again_until_finishing": "long_rest",
        },
        {
            "family": "effect_duration_replacement",
            "of": {"record_key": RAGE, "component_key": "duration"},
            "lasts": {"amount": 10, "unit": "minute", "or_until": None},
        },
        {
            "family": "effect_ends_early_replacement",
            "of": {"record_key": RAGE, "component_key": "duration"},
            "when": [
                {"dons_armor": None, "has_condition": "unconscious"},
                {"dons_armor": "heavy", "has_condition": None},
            ],
        },
    ],
    CEILING: [{"family": "hit_point_ceiling", "at_most": "hit_point_maximum"}],
    FERAL: [
        {
            "family": "advantage",
            "roll": {"ability": None, "actor": "subject", "context": "initiative"},
            "state": "advantage",
        }
    ],
}
EXPECTED_LINES = {
    RELENTLESS: [("classes.md", 315), ("classes.md", 317)],
    PERSISTENT: [("classes.md", 329), ("classes.md", 331), ("classes.md", 331)],
    CEILING: [("playing-the-game.md", 1205)],
    FERAL: [("classes.md", 300)],
}


class Refused(Exception):
    pass


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(cand: dict[str, Any], dry_run: bool) -> dict[str, object]:
    """Every numbered check on *cand*; raises Refused naming the first failure."""
    results: dict[str, object] = {}

    def ok(name: str, cond: bool) -> None:
        name = f"V{len(results) + 1:02d} {name}"
        results[name] = bool(cond)
        if not cond:
            raise Refused(name)

    for rel, digest in cand["pins"].items():
        path = Path(rel) if Path(rel).is_absolute() else REPO / rel
        ok(f"pin:{Path(rel).name}", path.exists() and sha(path) == digest)
    recorded = (
        not cand.get("dry_run_base")
        and ORACLE in cand["pins"]
        and cand["anchored_successor_sha256"] == cand["pins"][ORACLE]
    )
    if dry_run and not recorded:
        results[f"V{len(results) + 1:02d} base_is_the_recorded_c19"] = "NOT CHECKED"
        (base_rel,) = [
            p for p in cand["pins"] if p.endswith(".json") and "candidate" not in p
        ]
    else:
        ok("base_is_the_recorded_c19", recorded)
        base_rel = ORACLE
    base_path = Path(base_rel) if Path(base_rel).is_absolute() else REPO / base_rel
    base = json.loads(base_path.read_text(encoding="utf-8"))
    comps = {
        (c["record_key"], c["semantic_key"]): c
        for c in base["representation"]["components"]
    }
    kinds = {r["semantic_key"]: r["kind"] for r in base["representation"]["records"]}
    c19 = json.loads((REPO / "review-15d-m1/candidate-c19/c19.json").read_bytes())
    ok(
        "base_is_schema_31_and_holds_every_c19_fact",
        base["representation_schema"]["version"] == "5d-representation-schema-31"
        and all(
            f["fact"] in comps[(f["record_key"], f["component_key"])]["facts"]
            for f in c19["facts"]
        ),
    )
    ok(
        "every_target_is_prose_bound_and_fact_free_in_the_base",
        all(
            comps[k]["handling"] == "prose_bound"
            and comps[k]["facts"] == []
            and comps[k]["irreducibility_reason_code"] is None
            for k in EXPECTED
        ),
    )
    ok(
        "record_kinds_admit_the_placement",
        kinds[RELENTLESS[0]] == kinds[PERSISTENT[0]] == kinds[RAGE] == "class_feature"
        and kinds[FERAL[0]] == "class_feature"
        and kinds[CEILING[0]] == "general_rule"
        and kinds["classes.barbarian"] == "class",
    )
    rage = {
        k: [f["family"] for f in comps[(RAGE, k)]["facts"]]
        for k in ("rage", "duration")
    }
    ok(
        "referenced_rage_components_hold_the_replaced_families_once",
        rage["rage"].count("feature_uses") == 1
        and rage["duration"].count("effect_lasts") == 1
        and rage["duration"].count("effect_ends_early") == 1,
    )
    lasts = [
        f for f in comps[(RAGE, "duration")]["facts"] if f["family"] == "effect_lasts"
    ]
    ends = [
        f
        for f in comps[(RAGE, "duration")]["facts"]
        if f["family"] == "effect_ends_early"
    ]
    ok(
        "base_rage_ends_on_incapacitated_or_heavy_and_lasts_turn_to_turn",
        sorted(map(json.dumps, ends[0]["when"]))
        == sorted(
            map(
                json.dumps,
                [
                    {"dons_armor": "heavy", "has_condition": None},
                    {"dons_armor": None, "has_condition": "incapacitated"},
                ],
            )
        )
        and lasts[0]["duration"]
        == {"turn": "next", "turn_of": "subject", "until": "end_of_turn"},
    )

    text = {
        name: (SRC / name).read_text(encoding="utf-8").splitlines()
        for name in ("classes.md", "playing-the-game.md")
    }
    cl, pg = text["classes.md"], text["playing-the-game.md"]
    ok(
        "source_lines_are_as_printed",
        cl[297] == "#### Level 7: Feral Instinct"
        and cl[299] == L300
        and cl[301] == "#### Level 7: Instinctive Pounce"
        and cl[312] == "#### Level 11: Relentless Rage"
        and cl[314] == L315
        and cl[316] == L317
        and cl[318].startswith("#### Level 13")
        and cl[326] == "#### Level 15: Persistent Rage"
        and cl[328] == L329
        and cl[330] == L331
        and pg[1196] == "### Healing"
        and L1205_CLAUSE in pg[1204]
        and pg[1206] == "### Dropping to 0 Hit Points",
    )
    facts = cand["facts"]

    def sources(f: dict[str, Any]) -> list[dict[str, Any]]:
        return [f["source"], *f.get("more_sources", [])]

    ok(
        "every_source_quotes_its_line_and_holds_its_clause",
        all(
            text[s["file"]][s["line"] - 1] == s["quote"] and s["clause"] in s["quote"]
            for f in facts
            for s in sources(f)
        ),
    )
    placed: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for f in facts:
        placed.setdefault((f["record_key"], f["component_key"]), []).append(f)
    ok("facts_sit_on_exactly_the_four_targets", set(placed) == set(EXPECTED))
    for key, expected in EXPECTED.items():
        ok(
            f"payloads_on_{key[1]}_are_the_hand_written_ones",
            [f["fact"] for f in placed[key]] == expected,
        )
        ok(
            f"sources_of_{key[1]}_are_its_lines",
            [(s["file"], s["line"]) for f in placed[key] for s in sources(f)]
            == EXPECTED_LINES[key],
        )
    ok("batches_partition_the_targets", cand["batches"] == BATCHES)
    ok(
        "handling_moves_are_the_four_prose_bound_to_mixed",
        sorted(
            (m["record_key"], m["component_key"], m["from"], m["to"])
            for m in cand["handling_moves"]
        )
        == sorted((*k, "prose_bound", "mixed") for k in EXPECTED),
    )
    ok(
        "no_c19_component_is_touched",
        not {(f["record_key"], f["component_key"]) for f in c19["facts"]} & set(placed),
    )
    families = {f["fact"]["family"] for f in facts}
    base_families = {f["family"] for c in comps.values() for f in c["facts"]}
    ok(
        "schema_delta_is_schema_32_five_new_families_and_reused_advantage",
        cand["schema_delta"]["to"] == "5d-representation-schema-32"
        and cand["schema_delta"]["new_families"] == NEW_FAMILIES
        and cand["schema_delta"]["reused_families"] == ["advantage"]
        and families == {*NEW_FAMILIES, "advantage"}
        and not set(NEW_FAMILIES) & base_families
        and "advantage" in base_families,
    )
    ok(
        "feral_payload_is_the_recorded_invisible_initiative_advantage",
        EXPECTED[FERAL][0] in comps[("glossary.invisible", "surprise")]["facts"],
    )
    left = cand["left_prose_bound"]
    ok(
        "c19_left_prose_is_kept_whole_and_first",
        left[: len(c19["left_prose_bound"])] == c19["left_prose_bound"],
    )
    ok(
        "supersedes_exactly_c19s_persistent_rage_row",
        [g.get("lines") for g in cand["supersedes_c19_not_in_this_candidate"]]
        == [[331]]
        and all(
            g in c19["not_in_this_candidate"]
            for g in cand["supersedes_c19_not_in_this_candidate"]
        )
        and not [g for g in cand["not_in_this_candidate"] if g.get("lines") == [331]],
    )
    typed = {(s["file"], s["line"]) for f in facts for s in sources(f)}
    lp = {(g["file"], n) for g in left for n in g["lines"]}
    feature_lines = {
        ("classes.md", n)
        for n in [*range(298, 301), *range(313, 318), *range(327, 332)]
        if cl[n - 1].strip()
    }
    ok(
        "every_line_of_the_three_features_is_typed_or_left_prose",
        feature_lines <= typed | lp,
    )
    ok(
        "the_first_sentence_of_315_is_named_as_prose",
        any(
            g.get("clause")
            == "Your Rage can keep you fighting despite grievous wounds."
            and g["lines"] == [315]
            for g in left
        ),
    )
    outside = {
        (g["file"], n)
        for g in cand["not_in_this_candidate"]
        if "file" in g
        for n in g["lines"]
    }
    srd_relentless = {
        (p.name, n)
        for p in SRC.glob("*.md")
        for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1)
        if "Relentless" in line or "Persistent Rage" in line
    }
    ok(
        "every_srd_relentless_or_persistent_line_is_typed_left_or_outside",
        srd_relentless
        == {
            ("character-origins.md", 323),
            ("classes.md", 154),
            ("classes.md", 186),
            ("classes.md", 313),
            ("classes.md", 327),
            ("classes.md", 6225),
            ("classes.md", 6394),
        }
        and {("character-origins.md", 323), ("classes.md", 6394)} <= outside
        and {("classes.md", 313), ("classes.md", 327)} <= lp,
    )
    ok(
        "both_other_ceiling_lines_are_named",
        {("rules-glossary.md", 891), ("playing-the-game.md", 1142)} <= outside
        and "1142" in cand["readings_to_check"]["hit_point_ceiling_placement"],
    )
    readings = cand["readings_to_check"]
    ok(
        "every_surfaced_reading_is_present",
        {
            "a_use_is_the_save",
            "class_level_times_two",
            "dc_reset_on_short_rest_benefits",
            "dont_die_outright",
            "feral_instinct_initiative_advantage",
            "hit_point_ceiling_placement",
            "instead_change",
            "persistent_replaces_duration",
            "regain_only_if_expended",
            "vocabulary_collision",
        }
        <= set(readings),
    )
    rulings = cand.get("rulings", {})
    initiative = rulings.get("initiative_regain_vs_rest_interruption", "")
    ok(
        "initiative_ordering_is_codexs_determination_and_in_no_fact",
        "undecided_policy" not in cand
        and initiative.startswith(
            "Determined by Codex under the Owner's 15d direction, as relayed"
        )
        and "not the Owner's own" in initiative
        and "automatic earned interruption credit first" in initiative
        and "no expenditure when full" in initiative
        and "Preserve fresh-hour and 10-minute rules" in initiative
        and "1297" in initiative
        and not any("order" in json.dumps(f["fact"]) for f in facts),
    )
    hidden = rulings.get("relentless_save_timing_after_hidden_damage", "")
    ok(
        "hidden_damage_timing_is_owner_choice_a_and_in_no_fact",
        hidden.startswith("Owner's choice A, as relayed")
        and "ask immediately" in hidden
        and "never hidden source" in hidden
        and rulings.get("default_for_15d", "").startswith("Owner direction for 15d")
        and "SRD first" in rulings.get("default_for_15d", "")
        and not any(
            k in json.dumps(f["fact"])
            for f in facts
            for k in ("timing", "hidden", "visib")
        ),
    )
    # :1205 is typed only in part.
    ok(
        "the_rest_of_1205_is_named_as_prose",
        pg[1204].startswith(
            "When you receive healing, add the restored Hit Points to your current "
            "Hit Points."
        )
        and "regained in excess of the maximum are lost" in pg[1204]
        and any(
            g["file"] == "playing-the-game.md"
            and g["lines"] == [1205]
            and g.get("clause", "") in pg[1204]
            and "regained in excess" in g["why"]
            and "example" in g["why"]
            for g in left
        ),
    )
    srd_feral = {
        (p.name, n)
        for p in SRC.glob("*.md")
        for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1)
        if "Feral Instinct" in line
    }
    ok(
        "every_srd_feral_instinct_line_is_the_table_row_or_left_prose",
        srd_feral == {("classes.md", 122), ("classes.md", 298)}
        and ("classes.md", 298) in lp
        and ("classes.md", 300) in typed
        and {
            "family": "progression_entry",
            "entitlement_key": FERAL[0],
            "level": 7,
            "quantity": None,
        }
        in comps[("classes.barbarian", "progression")]["facts"],
    )
    results["counts"] = {
        "facts": len(facts),
        "components": len(placed),
        "moves": len(cand["handling_moves"]),
        "feature_lines": len(feature_lines),
    }
    return results


def mutations() -> list[tuple[str, Callable[[dict[str, Any]], None]]]:
    def fact(c: dict[str, Any], family: str) -> dict[str, Any]:
        (f,) = [f["fact"] for f in c["facts"] if f["fact"]["family"] == family]
        return f

    def set_(family: str, key: str, value: Any) -> Callable[[dict[str, Any]], None]:
        return lambda c: fact(c, family).__setitem__(key, value)

    def drop_ceiling(c: dict[str, Any]) -> None:
        c["facts"] = [
            f for f in c["facts"] if f["fact"]["family"] != "hit_point_ceiling"
        ]

    def move_ceiling(c: dict[str, Any]) -> None:
        (f,) = [f for f in c["facts"] if f["fact"]["family"] == "hit_point_ceiling"]
        f["component_key"] = "hit_points"

    def drop_feral(c: dict[str, Any]) -> None:
        c["facts"] = [f for f in c["facts"] if f["fact"]["family"] != "advantage"]

    def drop_298_prose(c: dict[str, Any]) -> None:
        c["left_prose_bound"] = [
            g for g in c["left_prose_bound"] if g.get("lines") != [298]
        ]

    def feral_as_new_family(c: dict[str, Any]) -> None:
        c["schema_delta"]["new_families"] = sorted(
            [*c["schema_delta"]["new_families"], "advantage"]
        )

    def wrong_line(c: dict[str, Any]) -> None:
        c["facts"][0]["source"]["line"] = 316

    def drop_reading(c: dict[str, Any]) -> None:
        del c["readings_to_check"]["dont_die_outright"]

    def drop_1205_prose(c: dict[str, Any]) -> None:
        c["left_prose_bound"] = [
            g for g in c["left_prose_bound"] if g.get("lines") != [1205]
        ]

    def reopen_initiative(c: dict[str, Any]) -> None:
        c["rulings"]["initiative_regain_vs_rest_interruption"] = "OWNER DECISION NEEDED"

    def reverse_regain_order(c: dict[str, Any]) -> None:
        r = c["rulings"]
        r["initiative_regain_vs_rest_interruption"] = r[
            "initiative_regain_vs_rest_interruption"
        ].replace("credit first", "credit second")

    def attribute_ordering_to_owner(c: dict[str, Any]) -> None:
        r = c["rulings"]
        r["initiative_regain_vs_rest_interruption"] = "Decided by the Owner. " + r[
            "initiative_regain_vs_rest_interruption"
        ].split(": ", 1)[1].replace("not the Owner's own", "the Owner's")

    def drop_hidden_ruling(c: dict[str, Any]) -> None:
        del c["rulings"]["relentless_save_timing_after_hidden_damage"]

    def dry_run_base(c: dict[str, Any]) -> None:
        c["dry_run_base"] = True

    return [
        ("dc_15", set_("zero_hit_point_save_option", "dc", 15)),
        (
            "step_10",
            set_("zero_hit_point_save_option", "dc_increase_per_later_use", 10),
        ),
        (
            "long_rest_only_reset",
            set_("zero_hit_point_save_option", "dc_resets_on_finishing", ["long_rest"]),
        ),
        (
            "character_level",
            set_(
                "zero_hit_point_save_option",
                "hit_points_on_success",
                {"class_record_key": "classes.fighter", "times": 2},
            ),
        ),
        (
            "short_rest_regain_limit",
            set_("feature_use_restoration", "not_again_until_finishing", "short_rest"),
        ),
        (
            "one_minute",
            set_(
                "effect_duration_replacement",
                "lasts",
                {"amount": 1, "unit": "minute", "or_until": None},
            ),
        ),
        (
            "incapacitated_ends",
            set_(
                "effect_ends_early_replacement",
                "when",
                [
                    {"dons_armor": None, "has_condition": "incapacitated"},
                    {"dons_armor": "heavy", "has_condition": None},
                ],
            ),
        ),
        ("dropped_fact", drop_ceiling),
        ("ceiling_moved", move_ceiling),
        ("wrong_source_line", wrong_line),
        ("dropped_reading", drop_reading),
        ("reopened_owner_ruling", reopen_initiative),
        ("dry_run_base", dry_run_base),
        ("dropped_1205_prose", drop_1205_prose),
        ("feral_disadvantage", set_("advantage", "state", "disadvantage")),
        (
            "feral_against_subject",
            set_(
                "advantage",
                "roll",
                {"ability": None, "actor": "against_subject", "context": "initiative"},
            ),
        ),
        ("feral_dropped", drop_feral),
        ("dropped_298_prose", drop_298_prose),
        ("feral_claimed_as_new_family", feral_as_new_family),
        ("reversed_regain_order", reverse_regain_order),
        ("ordering_attributed_to_the_owner", attribute_ordering_to_owner),
        ("dropped_hidden_damage_ruling", drop_hidden_ruling),
    ]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidate", type=Path, default=HERE / "c20.json")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if args.dry_run and args.candidate.resolve().parent == HERE:
        raise SystemExit("a dry run validates a candidate outside the packet only")
    cand = json.loads(args.candidate.read_text(encoding="utf-8"))
    out = args.candidate.parent / "validation.json"
    try:
        results = run(cand, args.dry_run)
    except Refused as failed:
        out.write_text(json.dumps({"FAILED": str(failed)}, indent=1) + "\n", "utf-8")
        raise SystemExit(f"FAILED: {failed}") from None
    refused: dict[str, str] = {}
    for name, mutate in mutations():
        bad = copy.deepcopy(cand)
        mutate(bad)
        try:
            run(bad, False)
        except Refused as failed:
            refused[name] = str(failed)
        else:
            raise SystemExit(f"FAILED: seeded mutation {name} was not refused")
    results["seeded_mutations_refused"] = refused
    out.write_text(json.dumps(results, indent=1, sort_keys=True) + "\n", "utf-8")
    passed = sum(v is True for v in results.values())
    print(
        "all",
        passed,
        "numbered checks passed;",
        len(refused),
        "seeded mutations refused",
    )


if __name__ == "__main__":
    main()
