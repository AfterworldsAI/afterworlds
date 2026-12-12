"""CRD Issue 15d -- independent checks of raw candidate C19.

REVIEW MATERIAL ONLY. Standard library only, and shares no code with
``derive_c19.py``: it reads the sources its own way (the Rage Damage column by
fixed row offset rather than header index, the rests and the Trance by their
own patterns). Run from the checkout's root:

    python review-15d-m1/candidate-c19/validate_c19.py [--candidate PATH]

Writes ``validation.json`` beside the candidate and exits non-zero on the
first failed check. A candidate derived from a non-recorded base fails
``base_is_the_recorded_c18``, so it can never pass as C19.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
SRC = REPO / "docs/sources/community/dnd-5e-srd-markdown"
RAGE = "classes.barbarian.rage"
LONG, SHORT = "glossary.long_rest", "glossary.short_rest"
ELF = "character_origins.elf"
HUMAN, D20 = "character_origins.human", "play.d20_tests"
UNARMORED = "classes.barbarian.unarmored_defense"
RULING_AT = "0dbd5ff0"
PLAYABILITY = "docs/architecture/issue-15d-srd-playability.md"
#: (record, component) -> (batch, irreducibility code kept on the move).
TARGETS = {
    (RAGE, "damage_resistance"): ("classes", None),
    (RAGE, "rage_damage"): ("classes", None),
    (RAGE, "no_concentration_or_spells"): ("classes", None),
    (LONG, "long_rest"): ("checks-actions-rests", "contextual_applicability"),
    (LONG, "starting"): ("checks-actions-rests", None),
    (LONG, "interruptions"): ("checks-actions-rests", "contextual_applicability"),
    (LONG, "resuming"): ("checks-actions-rests", None),
    (SHORT, "starting"): ("checks-actions-rests", None),
    (SHORT, "interruptions"): ("checks-actions-rests", "contextual_applicability"),
    (ELF, "trance"): ("character-origins-feats", None),
    (HUMAN, "resourceful"): ("character-origins-feats", None),
    (D20, "only_one_heroic_inspiration"): ("checks-actions-rests", None),
    (UNARMORED, "unarmored_defense"): ("classes", None),
}
#: Already-mixed components C19 adds to: (batch, the facts the base holds).
MIXED = {
    (SHORT, "short_rest"): (
        "checks-actions-rests",
        [{"family": "rest_duration", "hours": 1, "rest": "short_rest"}],
    ),
}
BATCHES = ("character-origins-feats", "checks-actions-rests", "classes")
#: Accepted siblings on the touched records that must stay as they are.
SIBLINGS = {
    (LONG, "benefits"): "healing",
    (LONG, "frequency"): "retry_restriction",
    (LONG, "sleep"): "condition_effect",
    (D20, "base_ac"): "base_armor_class",
    (D20, "only_one_base_ac"): "base_armor_class_exclusivity",
}
#: Every SRD line naming Heroic Inspiration.
HEROIC_INSPIRATION_LINES = {
    ("character-origins.md", 303),
    ("playing-the-game.md", 415),
    ("playing-the-game.md", 417),
    ("playing-the-game.md", 419),
    ("playing-the-game.md", 421),
    ("playing-the-game.md", 423),
    ("playing-the-game.md", 425),
    ("rules-glossary.md", 865),
    ("rules-glossary.md", 867),
    ("rules-glossary.md", 869),
    ("classes.md", 4807),
}


def check(out: Path, results: dict[str, object], name: str, ok: bool) -> None:
    """Records check N (numbered in run order, so a reviewer can cite it)."""
    name = f"V{len(results) + 1:02d} {name}"
    results[name] = ok
    if not ok:
        out.write_text(json.dumps(results, indent=1, sort_keys=True) + "\n", "utf-8")
        raise SystemExit(f"FAILED: {name}")


def heading_block(text: list[str], heading: str) -> range:
    """1-based numbers from a heading to the line before the next heading."""
    first = text.index(heading) + 1
    last = first
    while last < len(text) and not text[last].startswith("#"):
        last += 1
    return range(first, last + 1)


def sources(f: dict[str, Any]) -> list[dict[str, Any]]:
    return [f["source"], *f.get("more_sources", [])]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidate", type=Path, default=HERE / "c19.json")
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
        if "/oracles/" in p or p.endswith("-c18.json") and "candidate" not in p
    ]
    recorded = (
        not cand.get("dry_run_base")
        and base_rel.startswith("src/afterworlds/ingestion/mechanical/oracles/")
        and base_rel.endswith("-c18.json")
        and cand["anchored_successor_sha256"] == cand["pins"][base_rel]
    )
    if args.dry_run and not recorded:
        name = f"V{len(results) + 1:02d} base_is_the_recorded_c18"
        results[name] = "NOT CHECKED: dry-run base"
    else:
        ok("base_is_the_recorded_c18", recorded)
    base_path = Path(base_rel) if Path(base_rel).is_absolute() else REPO / base_rel
    base = json.loads(base_path.read_text(encoding="utf-8"))
    c17 = json.loads((REPO / "review-15d-m1/candidate-c17/c17.json").read_bytes())
    c18 = json.loads((REPO / "review-15d-m1/candidate-c18/c18.json").read_bytes())
    comps = {
        (c["record_key"], c["semantic_key"]): c
        for c in base["representation"]["components"]
    }
    ok(
        "base_is_schema_30_and_holds_every_c17_and_c18_fact",
        base["representation_schema"]["version"] == "5d-representation-schema-30"
        and all(
            f["fact"] in comps[(f["record_key"], f["component_key"])]["facts"]
            for f in [*c17["facts"], *c18["facts"]]
        ),
    )
    ok(
        "every_target_is_prose_bound_and_fact_free_in_the_base",
        all(
            comps[k]["handling"] == "prose_bound"
            and comps[k]["facts"] == []
            and comps[k]["irreducibility_reason_code"] == code
            for k, (_, code) in TARGETS.items()
        ),
    )
    ok(
        "already_mixed_targets_hold_exactly_their_accepted_facts",
        all(
            comps[k]["handling"] == "mixed" and comps[k]["facts"] == held
            for k, (_, held) in MIXED.items()
        ),
    )
    ok(
        "no_rage_damage_progression_rows_in_the_base",
        not [
            f
            for c in base["representation"]["components"]
            for f in c["facts"]
            if f["family"] == "progression_entry" and "damage" in f["entitlement_key"]
        ],
    )

    cl = (SRC / "classes.md").read_text(encoding="utf-8").splitlines()
    gl = (SRC / "rules-glossary.md").read_text(encoding="utf-8").splitlines()
    og = (SRC / "character-origins.md").read_text(encoding="utf-8").splitlines()
    pg = (SRC / "playing-the-game.md").read_text(encoding="utf-8").splitlines()
    files = {
        "classes.md": cl,
        "rules-glossary.md": gl,
        "character-origins.md": og,
        "playing-the-game.md": pg,
    }
    facts = cand["facts"]
    ok(
        "every_source_quotes_its_line_and_holds_its_clause",
        all(
            files[s["file"]][s["line"] - 1] == s["quote"] and s["clause"] in s["quote"]
            for f in facts
            for s in sources(f)
        ),
    )
    placed: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for f in facts:
        placed.setdefault((f["record_key"], f["component_key"]), []).append(f)
    ok(
        "facts_sit_on_exactly_the_thirteen_targets_and_the_one_mixed",
        set(placed) == set(TARGETS) | set(MIXED),
    )
    ok(
        "batches_partition_the_targets",
        cand["batches"]
        == {
            b: sorted(
                "/".join(k)
                for k, (bb, _) in [*TARGETS.items(), *MIXED.items()]
                if bb == b
            )
            for b in BATCHES
        },
    )
    ok(
        "handling_moves_are_the_thirteen_prose_bound_to_mixed",
        sorted(
            (m["record_key"], m["component_key"], m["from"], m["to"])
            for m in cand["handling_moves"]
        )
        == sorted((*k, "prose_bound", "mixed") for k in TARGETS),
    )

    def payloads(key: tuple[str, str], family: str = "") -> list[dict[str, Any]]:
        return [f["fact"] for f in placed[key] if family in ("", f["fact"]["family"])]

    # Damage Resistance, read again from :242.
    line = cl[241]
    types = re.findall(r"(Bludgeoning|Piercing|Slashing)", line)
    ok(
        "resistance_is_the_three_printed_types_in_order",
        line.startswith("_Damage Resistance._ You have Resistance to")
        and types == ["Bludgeoning", "Piercing", "Slashing"]
        and payloads((RAGE, "damage_resistance"))
        == [
            {
                "family": "damage_response",
                "response": "resistance",
                "scope": "specific",
                "damage_type": t.lower(),
                "except_types": [],
            }
            for t in types
        ]
        and {f["source"]["line"] for f in placed[(RAGE, "damage_resistance")]} == {242},
    )
    # Rage Damage: ability and means from :244; the column by row offset.
    line = cl[243]
    (dmg,) = placed[(RAGE, "rage_damage")]
    column = []
    for level in range(1, 21):
        row = 71 + 8 * (level - 1)  # 1-based line of the row's <tr>
        assert cl[row - 1].strip() == "<tr>", row
        assert cl[row].strip() == f"<td>{level}</td>", row
        cell = re.fullmatch(r"\s*<td>\+(\d)</td>", cl[row + 4])
        assert cell, cl[row + 4]
        column.append({"level": level, "bonus": int(cell.group(1)), "line": row + 5})
    ok(
        "column_header_is_rage_damage_fifth",
        [x.strip() for x in cl[61:67]]
        == [
            "<th>Level</th>",
            "<th>Proficiency Bonus</th>",
            "<th>Class Features</th>",
            "<th>Rages</th>",
            "<th>Rage Damage</th>",
            "<th>Weapon Mastery</th>",
        ],
    )
    ok(
        "rage_damage_is_strength_weapon_or_unarmed_with_the_printed_column",
        "attack using Strength—with either a weapon or an Unarmed Strike—and deal "
        "damage to the target" in line
        and "Rage Damage column of the Barbarian Features table" in line
        and dmg["fact"]
        == {
            "family": "attack_damage_bonus",
            "ability": "strength",
            "made_with": ["weapon", "unarmed_strike"],
            "bonus_by_level": [
                {"level": c["level"], "bonus": c["bonus"]} for c in column
            ],
        }
        and [r["bonus_line"] for r in dmg["column_source"]["rows"]]
        == [c["line"] for c in column]
        and dmg["column_source"]["header_line"] == 66,
    )
    ok(
        "column_values_are_2_3_4_by_printed_bands",
        [c["bonus"] for c in column] == [2] * 8 + [3] * 7 + [4] * 5,
    )
    line = cl[247]
    ok(
        "no_concentration_or_spells_is_two_prohibitions",
        line
        == "_No Concentration or Spells._ You can't maintain Concentration, and you "
        "can't cast spells."
        and payloads((RAGE, "no_concentration_or_spells"))
        == [
            {
                "family": "effect_prohibition",
                "cannot": ["maintain_concentration", "cast_spells"],
            }
        ],
    )

    # Rests, read again from the glossary.
    long_ = heading_block(gl, "#### Long Rest")
    short = heading_block(gl, "#### Short Rest")
    ok("rest_sections_are_where_expected", (long_[0], short[0]) == (1027, 1277))
    least = re.search(r"downtime—at least (\d+) hours—", gl[1028])
    ok(
        "long_rest_least_length",
        least is not None
        and payloads((LONG, "long_rest"), "rest_minimum_duration")
        == [
            {
                "family": "rest_minimum_duration",
                "rest": "long_rest",
                "at_least_hours": int(least.group(1)),
            }
        ],
    )
    starts = {
        n
        for n in [*long_, *short]
        if re.search(
            r"To start a (Long|Short) Rest, you must have at least 1 Hit Point",
            gl[n - 1],
        )
    }
    ok(
        "start_requirements_on_their_lines",
        starts == {1033, 1279}
        and payloads((LONG, "starting"))
        == [
            {
                "family": "rest_start_requirement",
                "rest": "long_rest",
                "minimum_hit_points": 1,
            }
        ]
        and payloads((SHORT, "starting"))
        == [
            {
                "family": "rest_start_requirement",
                "rest": "short_rest",
                "minimum_hit_points": 1,
            }
        ]
        and placed[(LONG, "starting")][0]["source"]["line"] == 1033
        and placed[(SHORT, "starting")][0]["source"]["line"] == 1279,
    )

    # Activity, apart from interruptions: Long Rest :1029, Short Rest :1279.
    light = "reading, talking, eating, or standing watch"
    act = re.search(
        r"you sleep for at least (\d+) hours and perform no more than (\d+) hours "
        r"of light activity, such as (.+)\.$",
        gl[1028],
    )
    ok(
        "long_rest_activity_is_6_hours_sleep_and_at_most_2_light",
        act is not None
        and act.groups() == ("6", "2", light)
        and payloads((LONG, "long_rest"), "rest_activity")
        == [
            {
                "family": "rest_activity",
                "rest": "long_rest",
                "sleep_at_least_hours": 6,
                "light_activity_at_most_hours": 2,
                "nothing_more_strenuous_than": None,
            }
        ],
    )
    ok(
        "short_rest_activity_is_nothing_beyond_the_same_light_activities",
        f"does nothing more strenuous than {light}." in gl[1278]
        and payloads((SHORT, "short_rest"), "rest_activity")
        == [
            {
                "family": "rest_activity",
                "rest": "short_rest",
                "sleep_at_least_hours": None,
                "light_activity_at_most_hours": None,
                "nothing_more_strenuous_than": "light_activity",
            }
        ]
        and payloads((SHORT, "short_rest"), "rest_duration") == [],
    )
    ok(
        "activity_and_interruption_are_separate_facts",
        all(
            f["fact"]["family"] != "rest_activity"
            or f["component_key"] in ("long_rest", "short_rest")
            for f in facts
        )
        and all(
            "activity" not in json.dumps(p)
            for k in ((LONG, "interruptions"), (SHORT, "interruptions"))
            for p in payloads(k)
        ),
    )
    ok(
        "no_fact_merges_rest_benefits",
        not [f for f in facts if "benefit" in f["component_key"]]
        and all(
            p["benefits_of"] in (None, "short_rest")
            for k in ((LONG, "interruptions"), (SHORT, "interruptions"))
            for p in payloads(k)
        ),
    )

    # Elf Trance: :233 under '#### Elf', the only species way to finish a rest.
    elf = heading_block(og, "#### Elf")
    species = range(og.index("## Character Species") + 1, len(og) + 1)
    ways = [
        n for n in species if re.search(r"finish an? (Long|Short) Rest in ", og[n - 1])
    ]
    ok(
        "trance_is_the_one_species_way_to_finish_a_rest",
        ways == [233]
        and 233 in elf
        and og[232].startswith("_Trance._ You don't need to sleep")
        and "You can finish a Long Rest in 4 hours if you spend those hours in a "
        "trancelike meditation, during which you retain consciousness." in og[232],
    )
    ok(
        "trance_is_a_rest_alternative_on_the_elf_only",
        payloads((ELF, "trance"))
        == [
            {
                "family": "rest_alternative",
                "rest": "long_rest",
                "finish_in_hours": 4,
                "spent_in": "trancelike_meditation",
                "retains_consciousness": True,
            }
        ]
        and [
            f["record_key"] for f in facts if f["fact"]["family"] == "rest_alternative"
        ]
        == [ELF],
    )

    def only_on(family: str, key: tuple[str, str]) -> bool:
        return [
            (f["record_key"], f["component_key"])
            for f in facts
            if f["fact"]["family"] == family
        ] == [key]

    # Human Resourceful: :303 under '#### Human'.
    ok(
        "resourceful_is_a_long_rest_gain_on_the_human_only",
        og[302]
        == "_Resourceful._ You gain Heroic Inspiration whenever you finish a Long Rest."
        and 303 in heading_block(og, "#### Human")
        and payloads((HUMAN, "resourceful"))
        == [{"family": "heroic_inspiration_gain", "on_finishing": "long_rest"}]
        and only_on("heroic_inspiration_gain", (HUMAN, "resourceful")),
    )
    # Only One at a Time: :421 in the d20 chapter's sidebar.
    ok(
        "only_one_is_at_most_one_and_the_printed_recipient",
        pg[420]
        == "> _Only One at a Time._ You can never have more than one instance of "
        "Heroic Inspiration. If something gives you Heroic Inspiration and you "
        "already have it, you can give it to a player character in your group who "
        "lacks it."
        and 421 in heading_block(pg, "#### Interactions with Rerolls")
        and payloads((D20, "only_one_heroic_inspiration"))
        == [
            {
                "family": "heroic_inspiration_limit",
                "at_most": 1,
                "duplicate_may_go_to": "player_character_in_group_who_lacks_it",
            }
        ]
        and only_on("heroic_inspiration_limit", (D20, "only_one_heroic_inspiration")),
    )
    ok(
        "the_glossary_says_the_duplicate_is_otherwise_lost",
        "it's lost unless you give it to a player character who lacks it" in gl[868]
        and "lost" in cand["readings_to_check"]["only_one_and_its_duplicate"],
    )
    srd = {p.name: p.read_text(encoding="utf-8").splitlines() for p in SRC.glob("*.md")}
    named = {
        (name, n)
        for name, text in srd.items()
        for n, line in enumerate(text, 1)
        if "Heroic Inspiration" in line
    }
    outside_by_file = {
        (g["file"], n)
        for g in cand["not_in_this_candidate"]
        if "file" in g
        for n in g["lines"]
    }
    typed_by_file = {(s["file"], s["line"]) for f in facts for s in sources(f)}
    ok(
        "every_srd_heroic_inspiration_line_is_typed_or_listed_outside",
        named == HEROIC_INSPIRATION_LINES
        and named <= typed_by_file | outside_by_file
        and named & typed_by_file
        == {("character-origins.md", 303), ("playing-the-game.md", 421)},
    )
    # Barbarian Unarmored Defense: :260, the first such heading, in Barbarian.
    ud = heading_block(cl, "#### Level 1: Unarmored Defense")
    ok(
        "unarmored_defense_is_10_dex_con_with_a_shield_on_the_barbarian_only",
        ud[0] == 258
        and ud[-1] < cl.index("## Bard")
        and cl[259]
        == "While you aren't wearing any armor, your base Armor Class equals 10 plus "
        "your Dexterity and Constitution modifiers. You can use a Shield and still "
        "gain this benefit."
        and payloads((UNARMORED, "unarmored_defense"))
        == [
            {
                "family": "unarmored_armor_class",
                "base": 10,
                "adds_modifiers": ["dexterity", "constitution"],
                "shield_allowed": True,
            }
        ]
        and only_on("unarmored_armor_class", (UNARMORED, "unarmored_defense")),
    )
    ok(
        "base_armor_class_equals_is_printed_on_exactly_three_class_lines",
        {n for n, line in enumerate(cl, 1) if "base Armor Class equals" in line}
        == {260, 5072, 8572}
        and {("classes.md", 5072), ("classes.md", 8572)} <= outside_by_file,
    )
    ok(
        "unarmed_strike_damage_is_deferred_by_name",
        "Bludgeoning damage equal to 1 plus your Strength modifier" in gl[1496]
        and ("rules-glossary.md", 1497) in outside_by_file
        and not [f for f in facts if "unarmed_strike" in f["record_key"]],
    )

    def listed(where: range) -> list[str]:
        return [gl[n - 1][2:] for n in where if gl[n - 1].startswith("- ")]

    events = {
        "Rolling Initiative": {"event": "rolling_initiative", "hours": None},
        "Casting a spell other than a cantrip": {
            "event": "casting_spell_other_than_cantrip",
            "hours": None,
        },
        "Taking any damage": {"event": "taking_damage", "hours": None},
        "1 hour of walking or other physical exertion": {
            "event": "physical_exertion",
            "hours": 1,
        },
    }
    ok(
        "interruptions_are_the_printed_lists_in_order",
        listed(long_) == list(events)
        and listed(short) == list(events)[:3]
        and payloads((LONG, "interruptions"))[0]["stopped_by"]
        == [events[x] for x in listed(long_)]
        and payloads((SHORT, "interruptions"))[0]["stopped_by"]
        == [events[x] for x in listed(short)],
    )
    ok(
        "long_interruption_gives_short_rest_benefits_after_one_hour",
        gl[1049].startswith(
            "If you rested at least 1 hour before the interruption, you gain the "
            "benefits of a Short Rest."
        )
        and {
            k: payloads((LONG, "interruptions"))[0][k]
            for k in ("benefits_of", "if_rested_at_least_hours")
        }
        == {"benefits_of": "short_rest", "if_rested_at_least_hours": 1},
    )
    ok(
        "short_interruption_confers_nothing",
        gl[1292] == "An interrupted Short Rest confers no benefits."
        and {
            k: payloads((SHORT, "interruptions"))[0][k]
            for k in ("benefits_of", "if_rested_at_least_hours")
        }
        == {"benefits_of": None, "if_rested_at_least_hours": None},
    )
    ok(
        "resuming_adds_one_hour_per_interruption_long_only",
        "the rest requires 1 additional hour per interruption to finish" in gl[1051]
        and payloads((LONG, "resuming"))
        == [
            {
                "family": "rest_resumption",
                "rest": "long_rest",
                "added_hours_per_interruption": 1,
            }
        ]
        and not [n for n in short if "resume" in gl[n - 1].lower()],
    )
    ok(
        "the_hour_carries_no_counting_basis",
        all(
            set(p)
            == {
                "family",
                "rest",
                "stopped_by",
                "benefits_of",
                "if_rested_at_least_hours",
            }
            for k in ((LONG, "interruptions"), (SHORT, "interruptions"))
            for p in payloads(k)
        ),
    )

    # The Owner's ruling: quoted verbatim from the playability doc at 0dbd5ff0,
    # and in no fact.
    doc = subprocess.run(
        ["git", "show", f"{RULING_AT}:{PLAYABILITY}"],
        cwd=REPO,
        capture_output=True,
        check=True,
        text=True,
        encoding="utf-8",
    ).stdout
    ruling = cand["owner_ruling"]["ruling"]
    ok(
        "owner_ruling_quoted_verbatim_at_0dbd5ff0",
        ruling in doc and "fresh, uninterrupted hour since that resumption" in ruling,
    )
    ok(
        "owner_ruling_is_in_no_fact",
        not any(
            re.search(r"fresh|resumption|since", json.dumps(f["fact"]))
            for f in facts
            if f["fact"]["family"] != "rest_resumption"
        ),
    )
    # The settled elapsed-time ruling is not carried as undecided.
    undecided = " ".join(cand["undecided_policy"])
    ok(
        "settled_elapsed_time_ruling_is_not_listed_as_undecided",
        "needs the Owner" not in undecided
        and "a Known Unknown)" not in undecided
        and "ELAPSED-TIME-ADDENDUM.md" in undecided
        and (REPO / "review-15d-m1/candidate-c18/ELAPSED-TIME-ADDENDUM.md").exists(),
    )

    # Enemy: no new fact; the SRD's own GM determination, and C17's extension.
    ok(
        "enemy_is_the_printed_line_and_unchanged",
        cand["enemy"]["source"]["quote"] == gl[771]
        and gl[771].endswith("or is designated as your enemy by the rules or GM.")
        and ("glossary.enemy", "enemy") not in placed
        and comps[("glossary.enemy", "enemy")]["handling"] == "prose_bound"
        and comps[("glossary.enemy", "enemy")]["irreducibility_reason_code"]
        == "gamemaster_latitude"
        and not comps[("glossary.enemy", "enemy")]["facts"],
    )
    ok(
        "enemy_extension_means_already_typed_by_c17",
        any(
            f["family"] == "effect_extension"
            and {"attack_roll_against_enemy", "force_enemy_saving_throw"}
            <= set(f["by_one_of"])
            for f in comps[(RAGE, "duration")]["facts"]
        ),
    )
    ok(
        "accepted_siblings_present_and_untouched",
        all(
            any(f["family"] == fam for f in comps[k]["facts"]) and k not in placed
            for k, fam in SIBLINGS.items()
        ),
    )

    # Supersession of C18's three Rage prose entries; the rest stands.
    left18, left = c18["left_prose_bound"], cand["left_prose_bound"]
    removed = [g for g in left18 if g not in left]
    ok(
        "supersedes_exactly_c18s_three_rage_benefit_entries",
        [g["lines"] for g in removed] == [[242], [244], [248]]
        and [g for g in left18 if g not in removed] == left[: len(left18) - 3]
        and cand["supersedes_c18_prose"]["lines"] == [242, 244, 248],
    )
    ok(
        "the_false_column_note_is_named",
        any("already typed by the Rage Damage column" in g["why"] for g in removed)
        and "were not" in cand["supersedes_c18_prose"]["false_note_corrected"],
    )

    # Sweeps: every non-blank line is typed (C17/C18/C19), left prose or
    # listed outside; a partly typed line names its prose clause.
    def typed(cands: list[dict[str, Any]], file: str) -> set[int]:
        return {
            s["line"]
            for c in cands
            for f in c["facts"]
            for s in sources(f)
            if s["file"] == file
        }

    def accounted(file: str) -> tuple[set[int], set[int], set[int]]:
        lp = {n for g in left if g["file"] == file for n in g["lines"]}
        outside = {
            n
            for g in cand["not_in_this_candidate"]
            if g.get("file") == file
            for n in g["lines"]
        }
        clauses = {
            n
            for g in [*left, *cand["not_in_this_candidate"]]
            if g.get("file") == file and "clause" in g
            for n in g["lines"][:1]
        }
        return lp, outside, clauses

    t_cl = typed([c17, c18, cand], "classes.md")
    lp, outside, _ = accounted("classes.md")
    rage_lines = {
        n for n in heading_block(cl, "#### Level 1: Rage") if cl[n - 1].strip()
    }
    ok("every_line_of_rage_is_accounted_for", rage_lines <= t_cl | lp)
    ok("rage_benefit_lines_are_wholly_typed_now", not {242, 244, 248} & lp)
    ud_lines = {n for n in ud if cl[n - 1].strip()}
    ok(
        "every_line_of_unarmored_defense_is_accounted_for",
        ud_lines == {258, 260} and 260 in t_cl and 258 in lp and 260 not in lp,
    )
    t_gl = typed([cand], "rules-glossary.md")
    lp, outside, clauses = accounted("rules-glossary.md")
    rest_lines = {n for n in [*long_, *short] if gl[n - 1].strip()}
    ok("every_line_of_both_rests_is_accounted_for", rest_lines <= t_gl | lp | outside)
    ok(
        "partly_typed_rest_lines_name_their_other_clause",
        {1029, 1033, 1050} <= t_gl & clauses,
    )
    t_og = typed([cand], "character-origins.md")
    lp, outside, clauses = accounted("character-origins.md")
    ok(
        "trance_line_names_its_other_clause_and_resourceful_is_whole",
        t_og == {233, 303} and 233 in clauses and 303 not in clauses | lp,
    )
    ok(
        "only_one_line_is_the_one_typed_d20_line",
        typed([cand], "playing-the-game.md") == {421},
    )
    # Appended, so earlier numbers stay stable.
    choice = cand["readings_to_check"]["unarmored_defense_is_one_base_ac_among_several"]
    ok(
        "base_ac_choice_applies_whenever_the_formulas_differ",
        "whenever the Constitution modifier is not 0" in choice
        and "12 or 15" in choice
        and "negative" not in choice
        and "choice" not in json.dumps(payloads((UNARMORED, "unarmored_defense"))),
    )
    results["counts"] = {
        "facts": len(facts),
        "components": len(placed),
        "moves": len(cand["handling_moves"]),
        "rage_lines": len(rage_lines),
        "rest_lines": len(rest_lines),
        "typed_rest_lines": sorted(t_gl),
    }
    out.write_text(json.dumps(results, indent=1, sort_keys=True) + "\n", "utf-8")
    print("all", sum(v is True for v in results.values()), "numbered checks passed")


if __name__ == "__main__":
    main()
