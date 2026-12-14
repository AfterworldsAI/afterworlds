"""CRD Issue 15d -- independent checks of raw candidate C22.

REVIEW MATERIAL ONLY. Standard library only, and shares no code with
``derive_c22.py``: it reads the sources at fixed line numbers and writes each
expected payload out by hand rather than parsing it. Run from the checkout's
root:

    python review-15d-m1/candidate-c22/validate_c22.py [--candidate PATH]

Writes ``validation.json`` beside the candidate and exits non-zero on the
first failed check. Then it re-runs every check on seeded mutations of the
candidate (each must be refused) and records which check refused each one. A
candidate derived from a non-recorded base fails ``base_is_the_recorded_c21``,
so it can never pass as C22.

It also re-derives two claims the candidate makes in prose: that every
``**Speed:**`` line in character-origins.md is typed, and that the four spells
whose creatures print no Initiative already carry their recorded placement.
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
    "srd-5-2-1-corpus-8781d4e0-a3b-c21.json"
)
CO = "character_origins"
OB, CL = "character-origins-feats", "classes"
DAMAGE_TYPES = [
    "acid",
    "bludgeoning",
    "cold",
    "fire",
    "force",
    "lightning",
    "necrotic",
    "piercing",
    "poison",
    "psychic",
    "radiant",
    "slashing",
    "thunder",
]
#: Species, with the line printing its Speed and the value printed there.
SPEED_LINES = {
    "dragonborn": (101, 30),
    "dwarf": (166, 30),
    "elf": (184, 30),
    "gnome": (239, 30),
    "goliath": (257, 35),
    "halfling": (283, 30),
    "human": (299, 30),
    "orc": (313, 30),
    "tiefling": (329, 30),
}
ANCESTRY = {"record_key": f"{CO}.dragonborn", "component_key": "draconic_ancestry"}
#: The Draconic Ancestors table, row by row as printed (:119-148).
DRAGONS = {
    "black": "acid",
    "gold": "fire",
    "blue": "lightning",
    "green": "poison",
    "brass": "fire",
    "red": "fire",
    "bronze": "lightning",
    "silver": "cold",
    "copper": "acid",
    "white": "cold",
}
LEGACIES = {"abyssal": "poison", "chthonic": "necrotic", "infernal": "fire"}
AFFINITY_TYPES = ["acid", "cold", "fire", "lightning", "poison"]
LANDS = {
    "arid": "fire",
    "polar": "cold",
    "temperate": "lightning",
    "tropical": "poison",
}
MONK_COLUMN = [
    (2, 10),
    (3, 10),
    (4, 10),
    (5, 10),
    (6, 15),
    (7, 15),
    (8, 15),
    (9, 15),
    (10, 20),
    (11, 20),
    (12, 20),
    (13, 20),
    (14, 25),
    (15, 25),
    (16, 25),
    (17, 25),
    (18, 30),
    (19, 30),
    (20, 30),
]
#: Lines read at fixed numbers, exactly as printed: (file, line) -> text.
PRINTED = {
    ("character-origins.md", 156): "_Damage Resistance._ You have Resistance to "
    "the damage type determined by your Draconic Ancestry trait.",
    ("character-origins.md", 172): "_Dwarven Resilience._ You have Resistance to "
    "Poison damage. You also have Advantage on saving throws you make to avoid or "
    "end the Poisoned condition.",
    ("character-origins.md", 221): "      <td>Wood Elf</td>",
    ("character-origins.md", 222): "      <td>Your Speed increases to 35 feet. You "
    "also know the Druidcraft cantrip.</td>",
    ("feats.md", 173): "_Shadowy Form._ While within Dim Light or Darkness, you have "
    "Resistance to all damage except Psychic and Radiant.",
    ("classes.md", 296): "Your speed increases by 10 feet while you aren't wearing "
    "Heavy armor.",
    ("classes.md", 4337): "Whenever you finish a Long Rest, choose one type of "
    "land: arid, polar, temperate, or tropical. Consult the table below that "
    "corresponds to the chosen type; you have the spells listed for your Druid level "
    "and lower prepared.",
    ("classes.md", 4469): "You are immune to the Poisoned condition, and you have "
    "Resistance to a damage type associated with your current land choice in the "
    "Circle Spells feature, as shown in the Nature's Ward table.",
    ("classes.md", 5072): "While you aren't wearing armor or wielding a Shield, your "
    "base Armor Class equals 10 plus your Dexterity and Wisdom modifiers.",
    ("classes.md", 5093): "Your speed increases by 10 feet while you aren't wearing "
    "armor or wielding a Shield. This bonus increases when you reach certain Monk "
    "levels, as shown on the Monk Features table.",
    ("classes.md", 6380): "Your Speed increases by 10 feet while you aren't wearing "
    "Heavy armor. You also have a Climb Speed and a Swim Speed equal to your Speed.",
    ("classes.md", 7072): "_Climber._ You gain a Climb Speed equal to your Speed.",
    ("classes.md", 8572): "Parts of you are also covered by dragon-like scales. While "
    "you aren't wearing armor, your base Armor Class equals 10 plus your Dexterity "
    "and Charisma modifiers.",
    ("classes.md", 8609): "Your draconic magic has an affinity with a damage type "
    "associated with dragons. Choose one of those types: Acid, Cold, Fire, "
    "Lightning, or Poison.",
    ("classes.md", 8611): "You have Resistance to that damage type, and when you cast "
    "a spell that deals damage of that type, you can add your Charisma modifier to "
    "one damage roll of that spell.",
    ("classes.md", 9725): "Choose one damage type, other than Force, whenever you "
    "finish a Short or Long Rest. You have Resistance to that damage type until you "
    "choose a different one with this feature.",
}
#: The heading each fixed line sits under (nearest heading above it).
HEADINGS = {
    ("character-origins.md", 156): "#### Dragonborn",
    ("character-origins.md", 172): "#### Dwarf",
    ("character-origins.md", 222): "#### Elf",
    ("character-origins.md", 355): "#### Tiefling",
    ("feats.md", 173): "#### Boon of the Night Spirit",
    ("classes.md", 296): "#### Level 5: Fast Movement",
    ("classes.md", 4337): "#### Level 3: Circle of the Land Spells",
    ("classes.md", 4469): "#### Level 10: Nature's Ward",
    ("classes.md", 5072): "#### Level 1: Unarmored Defense",
    ("classes.md", 5093): "#### Level 2: Unarmored Movement",
    ("classes.md", 6380): "#### Level 6: Roving",
    ("classes.md", 7072): "#### Level 3: Second-Story Work",
    ("classes.md", 8572): "#### Level 3: Draconic Resilience",
    ("classes.md", 8609): "#### Level 6: Elemental Affinity",
    ("classes.md", 9725): "#### Level 10: Fiendish Resilience",
}


def _ref(record: str, component: str) -> dict[str, str]:
    return {"record_key": record, "component_key": component}


def _resist(
    damage_type: str | None,
    authority: str = "standing",
    chosen: dict[str, Any] | None = None,
    scope: str = "specific",
    except_types: list[str] | None = None,
    while_in: list[str] | None = None,
    selected_after: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "family": "damage_response_grant",
        "response": "resistance",
        "scope": scope,
        "damage_type": damage_type,
        "except_types": except_types or [],
        "authority": authority,
        "while_in": while_in or [],
        "chosen": chosen,
        "selected_after": selected_after or [],
    }


def _speed(
    mode: str, feet: int | None, chosen: dict[str, Any] | None = None
) -> dict[str, Any]:
    return {
        "family": "speed_grant",
        "mode": mode,
        "feet": feet,
        "equal_to_speed": feet is None,
        "chosen": chosen,
    }


def _increase(
    feet: int | None, by_level: list[tuple[int, int]], wearing: list[str], shield: bool
) -> dict[str, Any]:
    return {
        "family": "speed_increase",
        "feet": feet,
        "feet_by_level": [{"bonus": b, "level": lv} for lv, b in by_level],
        "not_wearing": wearing,
        "not_wielding_shield": shield,
    }


def expected() -> dict[tuple[str, str], list[dict[str, Any]]]:
    """Every C22 fact, written out by hand, per (record, component)."""
    out: dict[tuple[str, str], list[dict[str, Any]]] = {
        (f"{CO}.{s}", "speed"): [_speed("walk", feet)]
        for s, (_, feet) in SPEED_LINES.items()
    }
    elf = _ref(f"{CO}.elf", "elven_lineage")
    out[(f"{CO}.elf", "elven_lineage")] = [
        _speed("walk", 35, {"choice": elf, "option": "wood_elf"})
    ]
    out[(f"{CO}.dwarf", "dwarven_resilience")] = [
        _resist("poison"),
        {
            "family": "condition_save_advantage",
            "state": "advantage",
            "condition": "poisoned",
        },
    ]
    out[(f"{CO}.dragonborn", "damage_resistance")] = [
        _resist(t, chosen={"choice": ANCESTRY, "option": d}) for d, t in DRAGONS.items()
    ]
    tief = _ref(f"{CO}.tiefling", "fiendish_legacy")
    out[(f"{CO}.tiefling", "fiendish_legacy")] = [
        _resist(t, chosen={"choice": tief, "option": lg}) for lg, t in LEGACIES.items()
    ]
    out[("feats.boon_of_the_night_spirit", "shadowy_form")] = [
        _resist(
            None,
            authority="conditional",
            scope="all",
            except_types=["psychic", "radiant"],
            while_in=["dim_light", "darkness"],
        )
    ]
    out[("classes.barbarian.fast_movement", "fast_movement")] = [
        _increase(10, [], ["heavy"], False)
    ]
    out[("classes.monk.unarmored_movement", "unarmored_movement")] = [
        _increase(None, MONK_COLUMN, ["light", "medium", "heavy"], True)
    ]
    out[("classes.ranger.roving", "roving")] = [
        _increase(10, [], ["heavy"], False),
        _speed("climb", None),
        _speed("swim", None),
    ]
    out[("classes.rogue.thief.second_story_work", "climber")] = [_speed("climb", None)]
    out[("classes.monk.unarmored_defense", "unarmored_defense")] = [
        {
            "family": "unarmored_armor_class",
            "base": 10,
            "adds_modifiers": ["dexterity", "wisdom"],
            "shield_allowed": False,
        }
    ]
    dsor = "classes.sorcerer.draconic_sorcery"
    out[(f"{dsor}.draconic_resilience", "draconic_resilience")] = [
        {
            "family": "unarmored_armor_class",
            "base": 10,
            "adds_modifiers": ["dexterity", "charisma"],
            "shield_allowed": True,
        }
    ]
    aff = _ref(f"{dsor}.elemental_affinity", "elemental_affinity")
    out[(f"{dsor}.elemental_affinity", "elemental_affinity")] = [
        _resist(t, chosen={"choice": aff, "option": t}) for t in AFFINITY_TYPES
    ]
    fr = _ref("classes.warlock.fiend_patron.fiendish_resilience", "fiendish_resilience")
    out[(fr["record_key"], fr["component_key"])] = [
        _resist(
            t,
            authority="rest_selected",
            chosen={"choice": fr, "option": t},
            selected_after=["short_rest", "long_rest"],
        )
        for t in DAMAGE_TYPES
        if t != "force"
    ]
    land = _ref(
        "classes.druid.circle_of_the_land.circle_of_the_land_spells",
        "circle_of_the_land_spells",
    )
    out[("classes.druid.circle_of_the_land.natures_ward", "natures_ward")] = [
        _resist(
            t,
            authority="rest_selected",
            chosen={"choice": land, "option": lnd},
            selected_after=["long_rest"],
        )
        for lnd, t in LANDS.items()
    ]
    return out


#: Base handling of each touched component (all others prose_bound).
ALREADY_MIXED = {
    ("classes.sorcerer.draconic_sorcery.draconic_resilience", "draconic_resilience"),
    ("classes.sorcerer.draconic_sorcery.elemental_affinity", "elemental_affinity"),
    ("classes.warlock.fiend_patron.fiendish_resilience", "fiendish_resilience"),
    ("classes.druid.circle_of_the_land.natures_ward", "natures_ward"),
}
NEW_FAMILIES = [
    "condition_save_advantage",
    "damage_response_grant",
    "speed_grant",
    "speed_increase",
]
#: The four spells whose creature prints no Initiative, and the recorded
#: placement each must still carry (C11, Owner Decision 2026-12-05).
PLACEMENTS = {
    "spells.animate_objects": ("after_creator", False, False, 406),
    "spells.giant_insect": ("after_creator", False, False, 2750),
    "spells.summon_dragon": ("after_creator", False, False, 5275),
    "spells.find_steed": ("shares_creator_count", True, True, 2315),
}
CREATED = {
    "spells.animate_objects.animated_object": "animated_object",
    "spells.giant_insect.giant_insect": "giant_insect",
    "spells.summon_dragon.draconic_spirit": "draconic_spirit",
    "spells.find_steed.otherworldly_steed": "otherworldly_steed",
}


class Refused(Exception):
    pass


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def canon(x: Any) -> str:
    return json.dumps(x, sort_keys=True)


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
        results[f"V{len(results) + 1:02d} base_is_the_recorded_c21"] = "NOT CHECKED"
        (base_rel,) = [
            p for p in cand["pins"] if p.endswith(".json") and "candidate" not in p
        ]
    else:
        ok("base_is_the_recorded_c21", recorded)
        base_rel = ORACLE
    base_path = Path(base_rel) if Path(base_rel).is_absolute() else REPO / base_rel
    base = json.loads(base_path.read_text(encoding="utf-8"))
    comps = {
        (c["record_key"], c["semantic_key"]): c
        for c in base["representation"]["components"]
    }
    kinds = {r["semantic_key"]: r["kind"] for r in base["representation"]["records"]}
    c21 = json.loads((REPO / "review-15d-m1/candidate-c21/c21.json").read_bytes())
    ok(
        "base_is_schema_33_and_holds_every_c21_fact",
        base["representation_schema"]["version"] == "5d-representation-schema-33"
        and all(
            f["fact"] in comps[(f["record_key"], f["component_key"])]["facts"]
            for f in c21["facts"]
        ),
    )
    want = expected()
    ok(
        "targets_are_in_their_base_handling_unconditioned_optionless_and_free_of_c22_families",
        all(
            comps[k]["handling"] == ("mixed" if k in ALREADY_MIXED else "prose_bound")
            and (k in ALREADY_MIXED or comps[k]["facts"] == [])
            and comps[k]["options"] == []
            and comps[k]["applies_when"] is None
            and comps[k]["fact_qualifiers"] == []
            and not {f["family"] for f in comps[k]["facts"]}
            & {*NEW_FAMILIES, "damage_response", "unarmored_armor_class"}
            for k in want
        ),
    )
    ok(
        "no_base_component_holds_a_c22_family",
        not {f["family"] for c in comps.values() for f in c["facts"]}
        & set(NEW_FAMILIES),
    )
    ok(
        "record_kinds_admit_the_placement",
        all(
            kinds[r]
            == (
                "species"
                if r.startswith(CO)
                else "feat" if r.startswith("feats.") else "class_feature"
            )
            for r, _ in want
        ),
    )
    ok(
        "choices_name_base_components_on_their_kinds",
        all(
            (
                f["chosen"]["choice"]["record_key"],
                f["chosen"]["choice"]["component_key"],
            )
            in comps
            for facts in want.values()
            for f in facts
            if f.get("chosen")
        ),
    )
    text = {
        n: (SRC / n).read_text(encoding="utf-8").splitlines()
        for n in ("character-origins.md", "classes.md", "feats.md", "spells.md")
    }

    def heading_of(file: str, n: int) -> str:
        lines = text[file]
        return next(lines[i] for i in range(n - 2, -1, -1) if lines[i].startswith("#"))

    ok(
        "source_lines_are_as_printed",
        all(text[f][n - 1] == t for (f, n), t in PRINTED.items()),
    )
    ok(
        "source_lines_sit_under_their_headings",
        all(heading_of(f, n) == h for (f, n), h in HEADINGS.items()),
    )
    co = text["character-origins.md"]
    ok(
        "every_species_speed_line_is_typed_and_printed_as_expected",
        [i + 1 for i, line in enumerate(co) if line.startswith("**Speed:**")]
        == sorted(n for n, _ in SPEED_LINES.values())
        and all(
            co[n - 1] == f"**Speed:** {feet} feet"
            and heading_of("character-origins.md", n) == f"#### {s.capitalize()}"
            for s, (n, feet) in SPEED_LINES.items()
        ),
    )
    ok(
        "draconic_ancestors_table_is_as_printed",
        [co[i].strip() for i in range(118, 149) if co[i].strip().startswith("<td>")]
        == [
            f"<td>{w}</td>"
            for w in (
                "Black",
                "Acid",
                "Gold",
                "Fire",
                "Blue",
                "Lightning",
                "Green",
                "Poison",
                "Brass",
                "Fire",
                "Red",
                "Fire",
                "Bronze",
                "Lightning",
                "Silver",
                "Cold",
                "Copper",
                "Acid",
                "White",
                "Cold",
            )
        ],
    )
    ok(
        "fiendish_legacies_level_1_cells_are_as_printed",
        all(
            co[n - 2].strip() == f"<td>{lg.capitalize()}</td>"
            and co[n - 1]
            .strip()
            .startswith(f"<td>You have Resistance to {t.capitalize()} damage.")
            for lg, t, n in (
                ("abyssal", "poison", 355),
                ("chthonic", "necrotic", 361),
                ("infernal", "fire", 367),
            )
        ),
    )
    cl = text["classes.md"]
    ok(
        "natures_ward_table_is_as_printed",
        [cl[i].strip() for i in range(4483, 4494) if cl[i].strip().startswith("<td>")]
        == [
            f"<td>{w}</td>"
            for w in (
                "Arid",
                "Fire",
                "Temperate",
                "Lightning",
                "Polar",
                "Cold",
                "Tropical",
                "Poison",
            )
        ],
    )
    monk_rows = [
        cl[i].strip() for i in range(4891, 5060) if cl[i].strip().startswith("<td>")
    ]
    ok(
        "monk_features_unarmored_movement_column_is_as_printed",
        cl[4887].strip() == "<th>Unarmored Movement</th>"
        and [
            (int(monk_rows[i][4:-5]), monk_rows[i + 5])
            for i in range(0, len(monk_rows), 6)
        ]
        == [(1, "<td>—</td>")] + [(lv, f"<td>+{b} ft.</td>") for lv, b in MONK_COLUMN],
    )
    facts = cand["facts"]
    held: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for f in facts:
        held.setdefault((f["record_key"], f["component_key"]), []).append(f["fact"])
    ok(
        "touches_exactly_the_23_target_components",
        set(held) == set(want) and len(want) == 23,
    )
    ok(
        "every_fact_is_the_hand_written_payload_and_no_other",
        all(sorted(map(canon, held[k])) == sorted(map(canon, want[k])) for k in want),
    )
    ok("fact_count_is_55", len(facts) == 55)
    ok(
        "no_fact_is_stated_twice_on_a_component",
        all(len(set(map(canon, v))) == len(v) for v in held.values()),
    )
    ok(
        "every_fact_cites_its_fixed_line",
        all(
            (f["source"]["file"], f["source"]["line"]) in PRINTED
            or f["source"]["line"] in {n for n, _ in SPEED_LINES.values()}
            or (f["source"]["file"], f["source"]["line"])
            in {("character-origins.md", n) for n in (355, 361, 367)}
            for f in facts
        )
        and all(
            text[s["file"]][s["line"] - 1] == s["quote"] and s["clause"] in s["quote"]
            for f in facts
            for s in [
                f["source"],
                *f.get("more_sources", []),
                *f.get("table_sources", []),
            ]
        ),
    )
    ok(
        "authority_is_standing_conditional_or_rest_selected_as_printed",
        all(
            f["fact"]["authority"]
            == (
                "conditional"
                if f["record_key"].startswith("feats.")
                else (
                    "rest_selected"
                    if f["component_key"] in ("fiendish_resilience", "natures_ward")
                    else "standing"
                )
            )
            for f in facts
            if f["fact"]["family"] == "damage_response_grant"
        ),
    )
    ok(
        "every_choice_keyed_grant_names_its_choice_and_a_printed_option",
        all(
            f["fact"]["chosen"]["option"].replace("_", "").isalpha()
            and f["fact"]["chosen"]["option"] == f["fact"]["chosen"]["option"].lower()
            for f in facts
            if f["fact"].get("chosen")
        ),
    )
    ok(
        "batches_partition_the_components",
        sorted(cand["batches"]) == [OB, CL]
        and sorted(cand["batches"][OB] + cand["batches"][CL])
        == sorted("/".join(k) for k in want)
        and all(
            ("/".join(k) in cand["batches"][CL]) == k[0].startswith("classes.")
            for k in want
        ),
    )
    ok(
        "handling_moves_are_the_19_prose_bound_targets",
        sorted(
            (m["record_key"], m["component_key"], m["from"], m["to"])
            for m in cand["handling_moves"]
        )
        == sorted((*k, "prose_bound", "mixed") for k in want if k not in ALREADY_MIXED)
        and sorted(
            (m["record_key"], m["component_key"]) for m in cand["facts_added_to_mixed"]
        )
        == sorted(ALREADY_MIXED),
    )
    ok("no_component_applicability", cand["component_applicability"] == [])
    ok(
        "schema_delta_is_34_with_the_four_families",
        cand["schema_delta"]["to"] == "5d-representation-schema-34"
        and cand["schema_delta"]["new_families"] == NEW_FAMILIES
        and cand["schema_delta"]["reused_families"] == ["unarmored_armor_class"]
        and cand["schema_delta"]["new_vocabulary"]
        == {
            "GrantAuthority": ["standing", "conditional", "rest_selected"],
            "Illumination": ["dim_light", "darkness"],
        }
        and cand["schema_delta"]["new_value_objects"] == ["ChosenOption"],
    )
    ok(
        "c21_left_prose_kept_whole",
        cand["left_prose_bound"][: len(c21["left_prose_bound"])]
        == c21["left_prose_bound"],
    )
    # The four no-Initiative spells: placement already typed, nothing added.
    placed = {
        c["record_key"]: [
            f for f in c["facts"] if f["family"] == "created_creature_turn"
        ]
        for c in base["representation"]["components"]
        if c["record_key"] in PLACEMENTS and c["semantic_key"] == "effect"
    }
    sl = text["spells.md"]
    ok(
        "no_initiative_spells_already_carry_their_printed_placement",
        all(
            placed.get(r)
            == [
                {
                    "family": "created_creature_turn",
                    "turn": turn,
                    "controlled_while_ridden": ridden,
                    "independent_after_incapacitated_creator": inc,
                }
            ]
            and (
                "immediately after yours" in sl[n - 1]
                or "shares your Initiative" in sl[n - 1]
            )
            for r, (turn, ridden, inc, n) in PLACEMENTS.items()
        )
        and all(
            {"family": "creature_initiative", "modifier": None, "score": None}
            in comps[(r, c)]["facts"]
            for r, c in CREATED.items()
        )
        and not any(r.startswith("spells.") for r, _ in held),
    )
    readings = cand["readings_to_check"]
    ok(
        "readings_name_every_open_semantic_question",
        {
            "standing_conditional_rest_selected",
            "wood_elf_speed_replaces_species_speed",
            "equal_to_speed_is_relational",
            "draconic_resilience_shield_is_silent",
            "monk_column_is_the_monk_level",
            "night_spirit_illumination_is_material",
            "fiendish_resilience_enumerates_twelve_types",
            "natures_ward_names_circle_spells",
            "dragonborn_choice_lives_on_draconic_ancestry",
            "no_initiative_spells_already_placed",
        }
        <= set(readings),
    )
    open_rows = {r.get("what", "") for r in cand["not_in_this_candidate"]}
    ok(
        "left_open_rows_are_named",
        all(
            any(needle in w for w in open_rows)
            for needle in (
                "Gift of the Depths",
                "Nature's Ward Poisoned immunity",
                "Fey Ancestry",
                "Brave",
                "Rage",
                "magic items",
                "Draconic Flight",
            )
        ),
    )
    return results


def mutations() -> list[tuple[str, Callable[[dict[str, Any]], None]]]:
    def fact(
        c: dict[str, Any], record: str, component: str, i: int = 0
    ) -> dict[str, Any]:
        return [
            f["fact"]
            for f in c["facts"]
            if (f["record_key"], f["component_key"]) == (record, component)
        ][i]

    def goliath_30(c: dict[str, Any]) -> None:
        fact(c, f"{CO}.goliath", "speed")["feet"] = 30

    def drop_human_speed(c: dict[str, Any]) -> None:
        c["facts"] = [f for f in c["facts"] if f["record_key"] != f"{CO}.human"]

    def wood_elf_unkeyed(c: dict[str, Any]) -> None:
        fact(c, f"{CO}.elf", "elven_lineage")["chosen"] = None

    def dwarf_conditional(c: dict[str, Any]) -> None:
        fact(c, f"{CO}.dwarf", "dwarven_resilience")["authority"] = "conditional"

    def poisoned_to_charmed(c: dict[str, Any]) -> None:
        fact(c, f"{CO}.dwarf", "dwarven_resilience", 1)["condition"] = "charmed"

    def swap_dragon(c: dict[str, Any]) -> None:
        fact(c, f"{CO}.dragonborn", "damage_resistance", 0)["damage_type"] = "cold"

    def dragon_choice_on_self(c: dict[str, Any]) -> None:
        f = fact(c, f"{CO}.dragonborn", "damage_resistance", 0)
        f["chosen"]["choice"]["component_key"] = "damage_resistance"

    def night_standing(c: dict[str, Any]) -> None:
        f = fact(c, "feats.boon_of_the_night_spirit", "shadowy_form")
        f["authority"], f["while_in"] = "standing", []

    def night_bright(c: dict[str, Any]) -> None:
        fact(c, "feats.boon_of_the_night_spirit", "shadowy_form")["while_in"] = [
            "darkness"
        ]

    def night_no_exception(c: dict[str, Any]) -> None:
        fact(c, "feats.boon_of_the_night_spirit", "shadowy_form")["except_types"] = [
            "psychic"
        ]

    def fast_any_armor(c: dict[str, Any]) -> None:
        fact(c, "classes.barbarian.fast_movement", "fast_movement")["not_wearing"] = [
            "light",
            "medium",
            "heavy",
        ]

    def monk_shield_ok(c: dict[str, Any]) -> None:
        fact(c, "classes.monk.unarmored_movement", "unarmored_movement")[
            "not_wielding_shield"
        ] = False

    def monk_column_off(c: dict[str, Any]) -> None:
        fact(c, "classes.monk.unarmored_movement", "unarmored_movement")[
            "feet_by_level"
        ][4]["bonus"] = 10

    def roving_climb_fixed(c: dict[str, Any]) -> None:
        f = fact(c, "classes.ranger.roving", "roving", 1)
        f["feet"], f["equal_to_speed"] = 30, False

    def monk_ac_shield(c: dict[str, Any]) -> None:
        fact(c, "classes.monk.unarmored_defense", "unarmored_defense")[
            "shield_allowed"
        ] = True

    def fiend_force(c: dict[str, Any]) -> None:
        f = fact(
            c,
            "classes.warlock.fiend_patron.fiendish_resilience",
            "fiendish_resilience",
            0,
        )
        f["damage_type"], f["chosen"]["option"] = "force", "force"

    def fiend_standing(c: dict[str, Any]) -> None:
        for f in c["facts"]:
            if f["component_key"] == "fiendish_resilience":
                f["fact"]["authority"], f["fact"]["selected_after"] = "standing", []

    def ward_land_swapped(c: dict[str, Any]) -> None:
        fact(c, "classes.druid.circle_of_the_land.natures_ward", "natures_ward", 0)[
            "chosen"
        ]["option"] = "polar"

    def spell_placement_added(c: dict[str, Any]) -> None:
        c["facts"].append(
            {
                "record_key": "spells.giant_insect",
                "component_key": "effect",
                "fact": {"family": "created_creature_turn", "turn": "after_creator"},
                "source": c["facts"][0]["source"],
            }
        )

    def unarmored_reused_as_damage_response(c: dict[str, Any]) -> None:
        fact(c, f"{CO}.dwarf", "dwarven_resilience")["family"] = "damage_response"

    def move_dropped(c: dict[str, Any]) -> None:
        c["handling_moves"] = c["handling_moves"][1:]

    def schema_left_at_33(c: dict[str, Any]) -> None:
        c["schema_delta"]["to"] = "5d-representation-schema-33"

    def reading_dropped(c: dict[str, Any]) -> None:
        c["readings_to_check"].pop("draconic_resilience_shield_is_silent")

    def gift_row_dropped(c: dict[str, Any]) -> None:
        c["not_in_this_candidate"] = [
            r
            for r in c["not_in_this_candidate"]
            if "Gift of the Depths" not in r.get("what", "")
        ]

    def dry_run_base(c: dict[str, Any]) -> None:
        c["dry_run_base"] = True

    def c21_prose_trimmed(c: dict[str, Any]) -> None:
        c["left_prose_bound"] = c["left_prose_bound"][1:]

    return [
        ("goliath_speed_30", goliath_30),
        ("human_speed_dropped", drop_human_speed),
        ("wood_elf_grant_not_choice_keyed", wood_elf_unkeyed),
        ("dwarf_resistance_conditional", dwarf_conditional),
        ("dwarven_resilience_condition_swapped", poisoned_to_charmed),
        ("dragon_row_type_swapped", swap_dragon),
        ("dragon_choice_named_on_the_wrong_component", dragon_choice_on_self),
        ("night_spirit_made_standing", night_standing),
        ("night_spirit_dim_light_dropped", night_bright),
        ("night_spirit_radiant_exception_dropped", night_no_exception),
        ("fast_movement_any_armor", fast_any_armor),
        ("monk_movement_shield_allowed", monk_shield_ok),
        ("monk_column_row_off", monk_column_off),
        ("roving_climb_fixed_number", roving_climb_fixed),
        ("monk_unarmored_defense_shield_allowed", monk_ac_shield),
        ("fiendish_resilience_force_offered", fiend_force),
        ("fiendish_resilience_made_standing", fiend_standing),
        ("natures_ward_land_swapped", ward_land_swapped),
        ("spell_placement_added", spell_placement_added),
        (
            "dwarf_resistance_as_bare_damage_response",
            unarmored_reused_as_damage_response,
        ),
        ("handling_move_dropped", move_dropped),
        ("schema_left_at_33", schema_left_at_33),
        ("shield_reading_dropped", reading_dropped),
        ("gift_of_the_depths_row_dropped", gift_row_dropped),
        ("dry_run_base", dry_run_base),
        ("c21_left_prose_trimmed", c21_prose_trimmed),
    ]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidate", type=Path, default=HERE / "c22.json")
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
