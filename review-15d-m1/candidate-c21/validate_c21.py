"""CRD Issue 15d -- independent checks of raw candidate C21.

REVIEW MATERIAL ONLY. Standard library only, and shares no code with
``derive_c21.py``: it reads the sources at fixed line numbers and writes each
expected payload out by hand rather than parsing it. Run from the checkout's
root:

    python review-15d-m1/candidate-c21/validate_c21.py [--candidate PATH]

Writes ``validation.json`` beside the candidate and exits non-zero on the
first failed check. Then it re-runs every check on seeded mutations of the
candidate (each must be refused) and records which check refused each one. A
candidate derived from a non-recorded base fails
``base_is_the_recorded_c20``, so it can never pass as C21.

It also re-derives, from the printed stat blocks, the creature-usage claim
the candidate makes in ``not_in_this_candidate``: every Recharge and X/Day
entry heading reconciles to a recorded C20 fact with its printed values,
except the two rows the candidate names.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
SRC = REPO / "docs/sources/community/dnd-5e-srd-markdown"
ORACLE = (
    "src/afterworlds/ingestion/mechanical/oracles/"
    "srd-5-2-1-corpus-8781d4e0-a3b-c20.json"
)
DANGER = ("classes.barbarian.danger_sense", "danger_sense")
TROLL = ("monsters.troll.troll", "traits")
LIMB = ("monsters.troll.troll_limb", "traits")
ONI = ("monsters.oni.oni", "traits")
GUARDIAN = ("monsters.shield_guardian.shield_guardian", "traits")
REGEN = (TROLL, LIMB, ONI, GUARDIAN)
BATCHES = {
    "classes": ["/".join(DANGER)],
    "monsters": sorted("/".join(k) for k in REGEN),
}
#: The Regeneration lines, at fixed numbers, exactly as printed.
REGEN_LINES = {
    TROLL: (
        17248,
        "**_Regeneration._** The troll regains 15 Hit Points at the start of each "
        "of its turns. If the troll takes Acid or Fire damage, this trait doesn't "
        "function on the troll's next turn. The troll dies only if it starts its "
        "turn with 0 Hit Points and doesn't regenerate.",
    ),
    LIMB: (
        17329,
        "**_Regeneration._** The limb regains 5 Hit Points at the start of each of "
        "its turns. If the limb takes Acid or Fire damage, this trait doesn't "
        "function on the limb's next turn. The limb dies only if it starts its "
        "turn with 0 Hit Points and doesn't regenerate.",
    ),
    ONI: (
        12637,
        "**_Regeneration._** The oni regains 10 Hit Points at the start of each of "
        "its turns if it has at least 1 Hit Point.",
    ),
    GUARDIAN: (
        15131,
        "**_Regeneration._** The guardian regains 10 Hit Points at the start of "
        "each of its turns if it has at least 1 Hit Point.",
    ),
}
#: The stat-block heading each Regeneration line sits under.
REGEN_HEADINGS = {
    TROLL: "### Troll",
    LIMB: "### Troll Limb",
    ONI: "### Oni",
    GUARDIAN: "### Shield Guardian",
}


def _regen(hp: int, minimum: int | None, troll_like: bool) -> dict[str, Any]:
    return {
        "family": "creature_regeneration",
        "entry": "Regeneration",
        "section": "trait",
        "subject": "self",
        "hit_points": hp,
        "at": "start_of_turn",
        "turn_of": "source",
        "minimum_hit_points": minimum,
        "suppressed_by": ["acid", "fire"] if troll_like else [],
        "suppressed_turn": "next" if troll_like else None,
        "death_only_if_starts_turn_at_zero_without_regenerating": troll_like,
    }


EXPECTED_REGEN = {
    TROLL: _regen(15, None, True),
    LIMB: _regen(5, None, True),
    ONI: _regen(10, 1, False),
    GUARDIAN: _regen(10, 1, False),
}
#: The source line, at its fixed number, exactly as printed.
L270 = (
    "You gain an uncanny sense of when things aren't as they should be, giving you "
    "an edge when you dodge perils. You have Advantage on Dexterity saving throws "
    "unless you have the Incapacitated condition."
)
#: Expected payloads, written by hand.
EXPECTED_FACT = {
    "family": "advantage",
    "roll": {"ability": "dexterity", "actor": "subject", "context": "saving_throw"},
    "state": "advantage",
}
EXPECTED_APPLIES_WHEN = {
    "kind": "condition_state",
    "condition": "incapacitated",
    "negated": True,
}
#: The two usage headings C20 does not type, as (file, line, entry).
UNTYPED_USAGE = {
    ("monsters-A-Z.md", 3897, "Phantasms"),
    ("monsters-A-Z.md", 12241, "Nightmare Haunting"),
}
SECTIONS = {
    "Traits": "trait",
    "Actions": "action",
    "Bonus Actions": "bonus_action",
    "Reactions": "reaction",
    "Legendary Actions": "legendary_action",
}


class Refused(Exception):
    pass


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower().replace("'", "")).strip("_")


def base_families_of(comps: dict[Any, dict[str, Any]]) -> set[str]:
    return {
        f["family"]
        for c in comps.values()
        for f in [*c["facts"], *(g for o in c["options"] for g in o["facts"])]
    }


def printed_usage() -> list[tuple[str, int, str, str, str, dict[str, Any] | None]]:
    """Every stat-block entry heading carrying Recharge or N/Day, read from the
    two creature files: (file, line, record, section, entry, expected usage).
    ``None`` is a parenthetical no recorded usage kind states."""
    out = []
    for name, creature_depth in (("monsters-A-Z.md", 3), ("animals.md", 2)):
        group = record = section = ""
        lines = (SRC / name).read_text(encoding="utf-8").splitlines()
        for n, line in enumerate(lines, 1):
            if h := re.match(r"^(#+) (.+)$", line):
                depth, title = len(h.group(1)), h.group(2).strip()
                if name == "monsters-A-Z.md" and depth == 2:
                    group = slug(title)
                elif depth == creature_depth:
                    record = (
                        f"monsters.{group}.{slug(title)}"
                        if name == "monsters-A-Z.md"
                        else f"animals.{slug(title)}"
                    )
                elif depth == creature_depth + 1:
                    section = SECTIONS[title]
                continue
            e = re.match(r"^\*\*_(.+?) \((.+?)\)\._\*\*", line)
            if not e or not re.search(r"Recharge|\d/Day", e.group(2)):
                continue
            note = e.group(2)
            if r := re.fullmatch(r"Recharge (\d)(?:–\d)?", note):
                want: dict[str, Any] | None = {
                    "kind": "recharge",
                    "minimum_d6": int(r.group(1)),
                    "uses": None,
                    "in_lair": None,
                }
            elif r := re.fullmatch(r"(\d)/Day(?:, or (\d)/Day in Lair)?", note):
                want = {
                    "kind": "per_day",
                    "minimum_d6": None,
                    "uses": int(r.group(1)),
                    "in_lair": int(r.group(2)) if r.group(2) else None,
                }
            else:
                want = None
            out.append((name, n, record, section, e.group(1), want))
    return out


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
        results[f"V{len(results) + 1:02d} base_is_the_recorded_c20"] = "NOT CHECKED"
        (base_rel,) = [
            p for p in cand["pins"] if p.endswith(".json") and "candidate" not in p
        ]
    else:
        ok("base_is_the_recorded_c20", recorded)
        base_rel = ORACLE
    base_path = Path(base_rel) if Path(base_rel).is_absolute() else REPO / base_rel
    base = json.loads(base_path.read_text(encoding="utf-8"))
    comps = {
        (c["record_key"], c["semantic_key"]): c
        for c in base["representation"]["components"]
    }
    kinds = {r["semantic_key"]: r["kind"] for r in base["representation"]["records"]}
    c20 = json.loads((REPO / "review-15d-m1/candidate-c20/c20.json").read_bytes())
    ok(
        "base_is_schema_32_and_holds_every_c20_fact",
        base["representation_schema"]["version"] == "5d-representation-schema-32"
        and all(
            f["fact"] in comps[(f["record_key"], f["component_key"])]["facts"]
            for f in c20["facts"]
        ),
    )
    target = comps[DANGER]
    ok(
        "the_target_is_prose_bound_fact_free_and_unconditioned_in_the_base",
        target["handling"] == "prose_bound"
        and target["facts"] == []
        and target["options"] == []
        and target["applies_when"] is None
        and target["fact_qualifiers"] == []
        and target["irreducibility_reason_code"] is None,
    )
    ok(
        "regeneration_targets_are_in_their_base_handling_and_hold_no_regeneration",
        comps[TROLL]["handling"] == "mixed"
        and sorted(f["family"] for f in comps[TROLL]["facts"])
        == ["created_creature_turn", "creature_entry_usage"]
        and all(
            comps[k]["handling"] == "prose_bound" and comps[k]["facts"] == []
            for k in (LIMB, ONI, GUARDIAN)
        )
        and all(
            comps[k]["applies_when"] is None
            and comps[k]["options"] == []
            and comps[k]["fact_qualifiers"] == []
            for k in REGEN
        )
        and "creature_regeneration" not in base_families_of(comps),
    )
    ok(
        "record_kinds_admit_the_placement",
        kinds[DANGER[0]] == "class_feature"
        and all(kinds[k[0]] == "creature" for k in REGEN),
    )
    cl = (SRC / "classes.md").read_text(encoding="utf-8").splitlines()
    ml = (SRC / "monsters-A-Z.md").read_text(encoding="utf-8").splitlines()
    text = {"classes.md": cl, "monsters-A-Z.md": ml}

    def under(heading: str, n: int) -> bool:
        """Line *n* sits in the stat block printed under *heading*."""
        before = [i for i in range(n - 1) if ml[i].startswith("### ")]
        return bool(before) and ml[before[-1]] == heading

    ok(
        "source_lines_are_as_printed",
        cl[267] == "#### Level 2: Danger Sense"
        and cl[268] == ""
        and cl[269] == L270
        and cl[270] == ""
        and cl[271].startswith("#### Level 2: Reckless Attack")
        and all(ml[n - 1] == line for n, line in REGEN_LINES.values())
        and all(under(REGEN_HEADINGS[k], REGEN_LINES[k][0]) for k in REGEN),
    )
    ok(
        "the_srd_prints_exactly_these_four_regeneration_traits",
        sorted(
            n
            for name in ("monsters-A-Z.md", "animals.md")
            for n, line in enumerate(
                (SRC / name).read_text(encoding="utf-8").splitlines(), 1
            )
            if line.startswith("**_Regeneration")
        )
        == sorted(n for n, _ in REGEN_LINES.values()),
    )
    facts = cand["facts"]
    applic = cand.get("component_applicability", [])

    def sources() -> list[dict[str, Any]]:
        return [x["source"] for x in (*facts, *applic)]

    ok(
        "every_source_quotes_its_line_and_holds_its_clause",
        all(
            s["file"] in text
            and text[s["file"]][s["line"] - 1] == s["quote"]
            and s["clause"] in s["quote"]
            for s in sources()
        ),
    )
    ok(
        "one_fact_on_each_target",
        [(f["record_key"], f["component_key"]) for f in facts] == [DANGER, *REGEN],
    )
    ok("the_payload_is_the_hand_written_one", facts[0]["fact"] == EXPECTED_FACT)
    for f in facts[1:]:
        key = (f["record_key"], f["component_key"])
        ok(
            f"regeneration_on_{key[0].rsplit('.', 1)[1]}_is_the_hand_written_one",
            f["fact"] == EXPECTED_REGEN[key],
        )
    ok(
        "sources_are_270_and_the_four_regeneration_lines",
        [(s["file"], s["line"]) for s in sources()]
        == [
            ("classes.md", 270),
            *(("monsters-A-Z.md", REGEN_LINES[k][0]) for k in REGEN),
            ("classes.md", 270),
        ],
    )
    ok(
        "each_regeneration_fact_claims_its_whole_line",
        all(
            f["source"]["clause"] == REGEN_LINES[k][1].split("._** ", 1)[1]
            for f in facts[1:]
            for k in [(f["record_key"], f["component_key"])]
        ),
    )
    ok(
        "one_applicability_on_exactly_the_target",
        [(a["record_key"], a["component_key"]) for a in applic] == [DANGER],
    )
    ok(
        "the_applicability_is_not_incapacitated",
        applic[0]["applies_when"] == EXPECTED_APPLIES_WHEN
        and applic[0]["source"]["clause"]
        == "unless you have the Incapacitated condition",
    )
    ok("batches_are_classes_only", cand["batches"] == BATCHES)
    ok(
        "handling_moves_are_the_four_prose_bound_to_mixed",
        sorted(
            (m["record_key"], m["component_key"], m["from"], m["to"])
            for m in cand["handling_moves"]
        )
        == sorted((*k, "prose_bound", "mixed") for k in (DANGER, LIMB, ONI, GUARDIAN))
        and [
            (m["record_key"], m["component_key"]) for m in cand["facts_added_to_mixed"]
        ]
        == [TROLL],
    )
    ok(
        "no_c20_component_is_touched",
        not {DANGER, *REGEN}
        & {(f["record_key"], f["component_key"]) for f in c20["facts"]},
    )
    base_families = base_families_of(comps)
    ok(
        "schema_delta_is_schema_33_one_new_family_and_reused_advantage",
        cand["schema_delta"]["to"] == "5d-representation-schema-33"
        and cand["schema_delta"]["new_families"] == ["creature_regeneration"]
        and cand["schema_delta"]["new_vocabulary"] == {}
        and cand["schema_delta"]["new_value_objects"] == []
        and cand["schema_delta"]["reused_families"] == ["advantage"]
        and "advantage" in base_families
        and "creature_regeneration" not in base_families,
    )
    ok(
        "the_payload_is_the_recorded_dodge_dexterity_save_advantage",
        EXPECTED_FACT in comps[("glossary.dodge", "dodge_benefits")]["facts"],
    )
    used = {
        json.dumps(c["applies_when"], sort_keys=True)
        for c in comps.values()
        if c["applies_when"]
    }
    ok(
        "condition_state_incapacitated_is_already_recorded_applicability",
        any(
            '"condition": "incapacitated"' in u and '"kind": "condition_state"' in u
            for u in used
        ),
    )
    left = cand["left_prose_bound"]
    ok(
        "c20_left_prose_is_kept_whole_and_first",
        left[: len(c20["left_prose_bound"])] == c20["left_prose_bound"],
    )
    lp = {(g["file"], n) for g in left for n in g["lines"]}
    typed = {(s["file"], s["line"]) for s in sources()}
    feature_lines = {("classes.md", n) for n in (268, 270)}
    ok("every_line_of_the_feature_is_typed_or_left_prose", feature_lines <= typed | lp)
    ok(
        "the_first_sentence_of_270_is_named_as_prose",
        any(
            g.get("clause")
            == "You gain an uncanny sense of when things aren't as they should be, "
            "giving you an edge when you dodge perils."
            and g["lines"] == [270]
            for g in left
        ),
    )
    srd_danger = {
        (p.name, n)
        for p in SRC.glob("*.md")
        for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1)
        if "Danger Sense" in line
    }
    ok(
        "every_srd_danger_sense_line_is_the_table_row_typed_or_left_prose",
        srd_danger == {("classes.md", 82), ("classes.md", 268)}
        and ("classes.md", 268) in lp
        and ("classes.md", 270) in typed
        and {
            "family": "progression_entry",
            "entitlement_key": DANGER[0],
            "level": 2,
            "quantity": None,
        }
        in comps[("classes.barbarian", "progression")]["facts"],
    )
    readings = cand["readings_to_check"]
    ok(
        "every_surfaced_reading_is_present",
        {
            "advantage_meets_disadvantage",
            "danger_sense_gain_level",
            "danger_sense_payload_reuse",
            "danger_sense_unless_is_applicability_not_termination",
            "incapacitated_includes_conditions_that_impose_it",
            "no_blinded_or_deafened_exception",
            "regeneration_death_override",
            "regeneration_minimum_hit_points",
            "regeneration_new_family",
            "regeneration_suppression",
            "regeneration_turn_of_source",
            "troll_at_zero_hit_points_before_its_turn",
        }
        <= set(readings),
    )
    troll_zero = readings["troll_at_zero_hit_points_before_its_turn"]
    ok(
        "the_troll_at_zero_reading_is_codex_s_and_types_no_condition",
        troll_zero.startswith("RESOLVED by Codex")
        and all(k in troll_zero for k in (":1209", ":1227", "falling_unconscious"))
        and "Death Saving Throw" in readings["regeneration_death_override"]
        and not any(
            k in json.dumps(f["fact"])
            for f in facts
            for k in ("unconscious", "incapacitated", "condition")
        ),
    )
    pg = (SRC / "playing-the-game.md").read_text(encoding="utf-8").splitlines()
    ok(
        "the_general_zero_hit_point_rules_it_relies_on_are_printed_and_recorded",
        pg[1208].startswith("When a creature drops to 0 Hit Points, it either dies")
        and pg[1214].startswith("_Monster Death._ A monster dies the instant")
        and pg[1226].startswith("If you reach 0 Hit Points and don't die instantly, ")
        and "you have the Unconscious condition" in pg[1226]
        and comps[("play.damage_and_healing", "falling_unconscious")]["facts"]
        == [
            {
                "condition": "unconscious",
                "effect": "applies",
                "family": "condition_effect",
            },
            {
                "exception_scope": None,
                "family": "zero_hit_point_outcome",
                "gamemaster_exception": None,
                "outcome": "unconscious_and_dying",
                "subject": "character",
                "trigger": None,
                "until": "regains_hit_points",
            },
        ]
        and {
            "exception_scope": "individual_monster",
            "family": "zero_hit_point_outcome",
            "gamemaster_exception": "treat_as_character",
            "outcome": "dies",
            "subject": "monster",
            "trigger": None,
            "until": None,
        }
        in comps[("play.damage_and_healing", "monster_death")]["facts"],
    )
    named = {
        (g.get("file"), tuple(g.get("lines", [])))
        for g in cand["not_in_this_candidate"]
    }
    ok(
        "the_open_zero_hit_point_siblings_are_named",
        ("monsters-A-Z.md", (17246,)) in named
        and ("monsters-A-Z.md", (17693,)) in named
        and any(
            g.get("what", "").startswith("Undead Fortitude")
            for g in cand["not_in_this_candidate"]
        )
        and {
            "dc": {"base": 5, "plus": "damage_taken"},
            "entry": "Undead Fortitude",
            "family": "zero_hit_point_save",
            "on_success": {"instead_of_zero_hit_points": True, "set_hit_points": 1},
            "save": "constitution",
            "section": "trait",
            "subject": "self",
            "trigger": "damage_reduces_subject_to_zero_hit_points",
            "unless": {"critical_hit": True, "damage_type": "radiant"},
        }
        in comps[("monsters.zombies.zombie", "traits")]["facts"],
    )
    ok(
        "readings_cite_their_glossary_lines",
        all(
            k in readings["incapacitated_includes_conditions_that_impose_it"]
            for k in (":1127", ":1153", ":1423", ":1507", ":1131", ":1513")
        )
        and ":756" in readings["danger_sense_unless_is_applicability_not_termination"]
        and ":1222" in readings["advantage_meets_disadvantage"],
    )
    gl = (SRC / "rules-glossary.md").read_text(encoding="utf-8").splitlines()
    ok(
        "the_cited_glossary_lines_say_what_the_readings_claim",
        all(
            "Incapacitated" in gl[n - 1] and "You have the" in gl[n - 1]
            for n in (1127, 1153, 1423, 1507)
        )
        and all(
            "automatically fail Strength and Dexterity saving throws" in gl[n - 1]
            for n in (1131, 1159, 1425, 1513)
        )
        and "Disadvantage on Dexterity saving throws" in gl[1221]
        and "lose these benefits if you have the Incapacitated condition" in gl[755],
    )
    ok(
        "no_ruling_is_typed_and_the_default_is_relayed",
        cand.get("rulings", {})
        .get("default_for_15d", "")
        .startswith("Owner direction for 15d, as relayed")
        and set(cand.get("rulings", {})) == {"default_for_15d"},
    )
    # The creature-usage claim, re-derived from the printed stat blocks.
    usage = {
        (c["record_key"], f["section"], f["entry"]): f
        for c in comps.values()
        for f in c["facts"]
        if f["family"] == "creature_entry_usage"
    }
    printed = printed_usage()
    mismatched = [
        (file, n, rec, sec, entry)
        for file, n, rec, sec, entry, want in printed
        if (file, n, entry) not in UNTYPED_USAGE
        and (
            want is None
            or (got := usage.get((rec, sec, entry))) is None
            or {k: got[k] for k in want} != want
        )
    ]
    untyped = {
        (file, n, entry)
        for file, n, rec, sec, entry, _ in printed
        if (rec, sec, entry) not in usage
    }
    ok(
        "every_printed_recharge_or_per_day_heading_is_typed_with_its_values",
        not mismatched and untyped == UNTYPED_USAGE,
    )
    kinds_typed = [f["kind"] for f in usage.values()]
    ok(
        "recorded_usage_counts_are_86_recharge_and_59_per_day",
        kinds_typed.count("recharge") == 86
        and kinds_typed.count("per_day") == 59
        and len([p for p in printed if p[5] and p[5]["kind"] == "recharge"]) == 86
        and len([p for p in printed if p[5] and p[5]["kind"] == "per_day"]) == 59,
    )
    rules = [
        f
        for f in comps[("monsters.parts_of_a_stat_block", "limited_usage")]["facts"]
        if f["family"] == "usage_limit_rule"
    ]
    ok(
        "recorded_reset_timing_is_the_printed_one",
        sorted(rules, key=lambda f: f["kind"])
        == [
            {
                "also_regain": [],
                "die": None,
                "family": "usage_limit_rule",
                "kind": "per_day",
                "regain": ["long_rest"],
                "roll_at": None,
                "turn_of": None,
            },
            {
                "also_regain": ["short_rest", "long_rest"],
                "die": "d6",
                "family": "usage_limit_rule",
                "kind": "recharge",
                "regain": [],
                "roll_at": "start_of_turn",
                "turn_of": "subject",
            },
            {
                "also_regain": [],
                "die": None,
                "family": "usage_limit_rule",
                "kind": "recharge_after_rest",
                "regain": ["short_rest", "long_rest"],
                "roll_at": None,
                "turn_of": None,
            },
        ],
    )
    outside = {
        (g["file"], n)
        for g in cand["not_in_this_candidate"]
        if "file" in g
        for n in g.get("lines", [])
    }
    ok(
        "both_untyped_usage_rows_are_named_open",
        {(f, n) for f, n, _ in UNTYPED_USAGE} <= outside,
    )
    results["counts"] = {
        "facts": len(facts),
        "applicability": len(applic),
        "moves": len(cand["handling_moves"]),
        "printed_usage_headings": len(printed),
    }
    return results


def mutations() -> list[tuple[str, Callable[[dict[str, Any]], None]]]:
    def fact(c: dict[str, Any]) -> dict[str, Any]:
        out: dict[str, Any] = c["facts"][0]["fact"]
        return out

    def applies(c: dict[str, Any]) -> dict[str, Any]:
        out: dict[str, Any] = c["component_applicability"][0]["applies_when"]
        return out

    def set_fact(key: str, value: Any) -> Callable[[dict[str, Any]], None]:
        return lambda c: fact(c).__setitem__(key, value)

    def set_applies(key: str, value: Any) -> Callable[[dict[str, Any]], None]:
        return lambda c: applies(c).__setitem__(key, value)

    def drop_fact(c: dict[str, Any]) -> None:
        c["facts"] = []

    def drop_applicability(c: dict[str, Any]) -> None:
        c["component_applicability"] = []

    def structured(c: dict[str, Any]) -> None:
        c["handling_moves"][0]["to"] = "structured"

    def drop_270_prose(c: dict[str, Any]) -> None:
        c["left_prose_bound"] = [
            g for g in c["left_prose_bound"] if g.get("lines") != [270]
        ]

    def drop_268_prose(c: dict[str, Any]) -> None:
        c["left_prose_bound"] = [
            g for g in c["left_prose_bound"] if g.get("lines") != [268]
        ]

    def advantage_as_new_family(c: dict[str, Any]) -> None:
        c["schema_delta"]["new_families"] = ["advantage"]

    def wrong_line(c: dict[str, Any]) -> None:
        c["facts"][0]["source"]["line"] = 269

    def drop_reading(c: dict[str, Any]) -> None:
        del c["readings_to_check"][
            "danger_sense_unless_is_applicability_not_termination"
        ]

    def drop_open_row(c: dict[str, Any]) -> None:
        c["not_in_this_candidate"] = [
            g for g in c["not_in_this_candidate"] if g.get("lines") != [3897]
        ]

    def invent_ruling(c: dict[str, Any]) -> None:
        c["rulings"]["danger_sense_blinded"] = "Blinded suppresses Danger Sense"

    def dry_run_base(c: dict[str, Any]) -> None:
        c["dry_run_base"] = True

    def regen(record: str, key: str, value: Any) -> Callable[[dict[str, Any]], None]:
        def edit(c: dict[str, Any]) -> None:
            (f,) = [f for f in c["facts"] if f["record_key"] == record]
            f["fact"][key] = value

        return edit

    def drop_limb(c: dict[str, Any]) -> None:
        c["facts"] = [f for f in c["facts"] if f["record_key"] != LIMB[0]]

    def troll_moved_too(c: dict[str, Any]) -> None:
        c["handling_moves"].append(
            {
                **dict(zip(("record_key", "component_key"), TROLL, strict=True)),
                "from": "prose_bound",
                "to": "mixed",
            }
        )

    def type_troll_state(c: dict[str, Any]) -> None:
        (f,) = [f for f in c["facts"] if f["record_key"] == TROLL[0]]
        f["fact"]["at_zero"] = "unconscious"

    def reopen_troll_question(c: dict[str, Any]) -> None:
        c["readings_to_check"][
            "troll_at_zero_hit_points_before_its_turn"
        ] = "OPEN: (a) no condition; (b) Unconscious; (c) refuse its actions"

    def drop_misty_escape(c: dict[str, Any]) -> None:
        c["not_in_this_candidate"] = [
            g for g in c["not_in_this_candidate"] if g.get("lines") != [17693]
        ]

    def stay_at_32(c: dict[str, Any]) -> None:
        c["schema_delta"]["to"] = "5d-representation-schema-32"

    return [
        ("disadvantage", set_fact("state", "disadvantage")),
        (
            "strength_saves",
            set_fact(
                "roll",
                {"ability": "strength", "actor": "subject", "context": "saving_throw"},
            ),
        ),
        (
            "dexterity_checks",
            set_fact(
                "roll",
                {
                    "ability": "dexterity",
                    "actor": "subject",
                    "context": "ability_check",
                },
            ),
        ),
        (
            "against_subject",
            set_fact(
                "roll",
                {
                    "ability": "dexterity",
                    "actor": "against_subject",
                    "context": "saving_throw",
                },
            ),
        ),
        ("not_negated", set_applies("negated", False)),
        ("wrong_condition", set_applies("condition", "blinded")),
        ("dropped_fact", drop_fact),
        ("dropped_applicability", drop_applicability),
        ("structured_handling", structured),
        ("dropped_270_prose", drop_270_prose),
        ("dropped_268_prose", drop_268_prose),
        ("advantage_claimed_as_new_family", advantage_as_new_family),
        ("wrong_source_line", wrong_line),
        ("dropped_reading", drop_reading),
        ("dropped_phantasms_open_row", drop_open_row),
        ("invented_ruling", invent_ruling),
        ("dry_run_base", dry_run_base),
        ("troll_regains_10", regen(TROLL[0], "hit_points", 10)),
        ("limb_regains_15", regen(LIMB[0], "hit_points", 15)),
        ("troll_needs_1_hp", regen(TROLL[0], "minimum_hit_points", 1)),
        ("oni_without_minimum", regen(ONI[0], "minimum_hit_points", None)),
        (
            "troll_suppressed_by_cold",
            regen(TROLL[0], "suppressed_by", ["cold", "fire"]),
        ),
        ("guardian_suppressed", regen(GUARDIAN[0], "suppressed_by", ["acid", "fire"])),
        ("troll_suppressed_this_turn", regen(TROLL[0], "suppressed_turn", "this")),
        (
            "oni_death_override",
            regen(
                ONI[0], "death_only_if_starts_turn_at_zero_without_regenerating", True
            ),
        ),
        (
            "limb_without_death_override",
            regen(
                LIMB[0], "death_only_if_starts_turn_at_zero_without_regenerating", False
            ),
        ),
        ("troll_at_end_of_turn", regen(TROLL[0], "at", "end_of_turn")),
        ("dropped_limb", drop_limb),
        ("troll_listed_as_moved", troll_moved_too),
        ("troll_state_typed", type_troll_state),
        ("troll_question_reopened", reopen_troll_question),
        ("dropped_misty_escape_row", drop_misty_escape),
        ("schema_left_at_32", stay_at_32),
    ]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidate", type=Path, default=HERE / "c21.json")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if args.dry_run and args.candidate.resolve().parent == HERE:
        raise SystemExit("a dry run validates a candidate outside the packet only")
    cand = json.loads(args.candidate.read_text(encoding="utf-8"))
    out = args.candidate.parent / "validation.json"
    try:
        results = run(cand, args.dry_run)
    except Refused as failed:
        out.write_text(
            json.dumps({"FAILED": str(failed)}, indent=1) + "\n", "utf-8", newline="\n"
        )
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
    # LF, so the working-tree hash is the committed (eol=lf) one.
    out.write_text(
        json.dumps(results, indent=1, sort_keys=True) + "\n", "utf-8", newline="\n"
    )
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
