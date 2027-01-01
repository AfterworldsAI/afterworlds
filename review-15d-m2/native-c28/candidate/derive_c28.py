# ruff: noqa: E501  (source sentences are asserted verbatim)
"""CRD Issue 15d -- derive raw candidate C28 (#231 M2, increment 1).

REVIEW MATERIAL ONLY: accepts, records and changes nothing. Standard library
only, so it reads no project code. From the checkout root:

    python -I review-15d-m2/native-c28/candidate/derive_c28.py

Reads the pinned SRD Markdown and the **recorded** C27 oracle and writes
``c28.json``. Each line is found by heading and wording, never by number, and
every value is parsed from the clause it claims (table columns from their
table cells, which are re-read but never claimed). The line numbers Codex cited
are asserted, not used. ``--base`` may name another oracle only with ``--out``
outside this directory.

The concurrent ``review-15d-m2/c28-source`` lane is read only as a cross-check
(``check_source_lane``): each clause typed here must be one that lane extracted
for the same component, on the same line. It is never an input to a value.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
SOURCES = "docs/sources/community/dnd-5e-srd-markdown"
CL, GL, PG, EQ, CO = (
    "classes.md",
    "rules-glossary.md",
    "playing-the-game.md",
    "equipment.md",
    "character-origins.md",
)
FT, CC, SP = "feats.md", "character-creation.md", "spells.md"
ORACLE = (
    "src/afterworlds/ingestion/mechanical/oracles/"
    "srd-5-2-1-corpus-8781d4e0-a3b-c27.json"
)
ORACLE_SHA = "919da727a285b704fd216b4f9b7795d7364a26fb6f370e1c7ab3ca89628f392b"  # noqa: E501  # pragma: allowlist secret
SCHEMA_39 = "5d-representation-schema-39"
SCHEMA_40 = "5d-representation-schema-40"
SOURCE_LANE = "review-15d-m2/c28-source/c28-source.json"
#: Codex's cited lines (the mandatory corrections), asserted after the search.
CODEX_LINES = {
    "bonus_unarmed_strike": (CL, 5064),
    "deflect_attacks": (CL, 5103),
}
NEW_FAMILIES = (
    "ability_substitution",
    "ancestry_benefit",
    "area_hazard",
    "area_save_attack",
    "armor_don_doff",
    "binding",
    "bonus_action_grant",
    "bonus_action_package",
    "bonus_dice_damage",
    "carrying_capacity",
    "carrying_size_bonus",
    "burning_area",
    "character_size",
    "coin_values",
    "coin_weight",
    "creature_detection",
    "damage_die_option",
    "die_cost",
    "die_cost_rule",
    "effect_ends_on",
    "extra_damage_dice",
    "failed_check_bonus",
    "feat_rule",
    "feature_option_selection",
    "feature_save_dc",
    "feature_trigger",
    "feature_use_cost",
    "follow_up_attack",
    "flight_rule",
    "fuel_duration",
    "gear_rule",
    "gear_catalogue",
    "grapple_escape",
    "grapple_rule",
    "half_speed_unprovoked_move",
    "healing_pool",
    "hit_damage_reduction_reaction",
    "hit_point_dice_spend",
    "hit_point_rule",
    "imbued_weapon",
    "improvised_weapon",
    "item_administer",
    "item_check",
    "item_check_bonus",
    "item_possession_requirement",
    "item_stabilization",
    "item_uses",
    "item_weapon_use",
    "kindling",
    "language_grant",
    "light_emission",
    "light_level",
    "light_mode",
    "magical_effect",
    "option_use_cost",
    "pack_contents",
    "over_carry_speed_limit",
    "perception_rule",
    "rest_benefit",
    "save_rider",
    "size_allowance",
    "skill_check_use",
    "sound",
    "species_activation",
    "starting_equipment",
    "thrown_item_save",
    "thrown_restraint",
    "trait_choice",
    "turn_rider",
    "unarmed_strike_option",
    "unmoved_this_turn_requirement",
    "uses_by_proficiency_bonus",
    "weapon_hit_extra_damage",
    "weapon_set_benefit_gate",
)
REUSED_FAMILIES = (
    "ability_check",
    "action_allowance",
    "action_economy",
    "advantage",
    "condition_effect",
    "condition_save_advantage",
    "critical_hit_rule",
    "effect_duration",
    "effect_lasts",
    "effect_option_choice",
    "feature_use_restoration",
    "feature_uses",
    "healing",
    "sensory_capability",
    "speed_modification",
    "uses_until_rest",
)
NEW_VOCABULARY = (
    "AncestryBenefitKind",
    "DetectionReveal",
    "EndingTrigger",
    "FeatRule",
    "CapacityUnit",
    "FeatureEvent",
    "FlightRule",
    "GearRule",
    "GrappleRule",
    "HitPointRule",
    "ImprovisedWeaponRule",
    "ItemCheckUse",
    "LightLevel",
    "PerceptionRelation",
    "PerceptionRule",
    "RestBenefitKind",
    "RiderEffect",
    "ShoveOutcome",
    "SizeAllowanceKind",
    "SkillCheckUse",
    "SubstitutedRoll",
    "TargetRole",
)
NEW_MEMBERS = {
    "AllowanceScope": ["attack_action_on_own_turn"],
    "ApplicabilityKind": [
        "perception",
        "roller_within_feet",
        "target_role",
        "roll_with_helpers_chosen_proficiency",
    ],
    "ObscurementState": ["lightly_obscured"],
    "Sense": ["darkvision", "tremorsense"],
}
NEW_FIELDS = {
    "action_allowance": ["excluding", "instead_of"],
    "healing": ["plus_class_level", "die_from"],
    "critical_hit_rule": ["made_with"],
    "advantage": ["attack_ability", "to_end_condition"],
    "Applicability": ["perception", "target_role"],
}
NEW_VALUE_OBJECTS = (
    "ArmorDonDoffRow",
    "CarryingRow",
    "CoinValue",
    "DeflectRedirect",
    "GearRow",
    "KitItem",
    "KitOption",
    "LevelDie",
    "OilCoating",
    "PackItem",
    "PoolCure",
    "SaveDc",
    "TraitOption",
    "WeaponSetMember",
)
#: Accepted irreducibility reasons a typed target keeps, with why: the
#: component moves to ``mixed`` and the reason still holds for the untyped rest.
KEPT_REASONS: dict[tuple[str, str], tuple[str | None, ...]] = {
    # Whether a sound was louder than a whisper, and whether an enemy found you,
    # are the GameMaster's answers; the four events themselves are typed.
    ("glossary.hide", "stop_hiding"): ("contextual_applicability",),
    # Whether the subject is on or touching stone is the scene's (#211) or the
    # GameMaster's answer.
    ("character_origins.dwarf", "stonecunning"): ("contextual_applicability",),
    # Whether a Book is accurate nonfiction on the check's topic is the
    # GameMaster's answer; the bonus and its checks are typed.
    ("equipment.adventuring_gear.book", "book"): ("contextual_applicability",),
    # Group H10: likewise whether a Map is accurate and the check is to find
    # your way in the place it shows.
    ("equipment.adventuring_gear.map", "map"): ("contextual_applicability",),
    # "exceeds the grapple's range": whether the distance does is the scene's
    # (#211) or the GameMaster's call; the escape, its DC and the other ends
    # are typed.
    ("glossary.grappling", "ending_a_grapple"): ("contextual_applicability",),
    # Group D1: which part a grappler uses and what it holds are the scene's;
    # the three limits are typed.
    ("glossary.grappling", "one_grapple_per_hand"): ("contextual_applicability",),
    # Group C2: "if you're in a big enough space" stays the scene's; the
    # once-per-Long-Rest use is typed.
    ("character_origins.goliath", "large_form"): ("contextual_applicability",),
    # Group F1: whether "the Crowbar's leverage can be applied" is the scene's;
    # the Advantage on Strength checks is typed.
    ("equipment.adventuring_gear.crowbar", "crowbar"): ("contextual_applicability",),
    # Group F2: which light level an area has (twilight, a full moon, an unlit
    # dungeon) is the scene's; what each level obscures is typed.
    ("play.exploration", "light"): ("contextual_applicability",),
    # Group F2: whether a target is within the sense's range, behind Total
    # Cover, airborne or on the same surface is the scene's (#211).
    ("glossary.darkvision", "darkvision"): ("contextual_applicability",),
    ("glossary.blindsight", "blindsight"): ("contextual_applicability",),
    ("glossary.truesight", "truesight"): ("contextual_applicability",),
    ("glossary.tremorsense", "tremorsense"): ("contextual_applicability",),
    # Group A: the rules are typed, while who can see whom, whether an effect
    # "requires its target to be seen" and the attacker's distance are the
    # scene's facts (#211 / the GameMaster), as the qualifier kinds say.
    ("glossary.invisible", "concealed"): ("contextual_applicability",),
    ("glossary.hide", "discern_sight"): ("contextual_applicability", None),
    ("glossary.prone", "attacks_against_affected"): ("contextual_applicability",),
    # Group H7: what a Search or Study discerns, and its DC, are the
    # GameMaster's; the check's ability is typed.
    ("glossary.search", "search_check"): ("subjective_judgment",),
    ("glossary.study", "study_check"): ("open_ended_effect",),
    # Group H7: which object is an improvised weapon, and its damage type, are
    # the GameMaster's; the misuse rule and the 1d4 are typed.
    ("glossary.improvised_weapons", "improvised_weapons"): (
        "contextual_applicability",
    ),
    ("glossary.improvised_weapons", "damage"): ("gamemaster_latitude",),
    # Group H8: whether the ally is near enough to assist, and whether an enemy
    # is within 5 feet, are the scene's (#211); the proficiency limit is typed.
    ("glossary.help", "assistance"): ("contextual_applicability",),
    # Group H11: whether a creature can hover, and when, is its stat block's or
    # effect's; the rule that hover holds it aloft is typed.
    ("glossary.hover", "hovering"): ("contextual_applicability",),
    # Group H12: whether a check impersonates the Costume's subject is the
    # GameMaster's; the Advantage while worn is typed.
    ("equipment.adventuring_gear.costume", "costume"): ("contextual_applicability",),
}
WORDS = {"one": 1, "two": 2, "five": 5}
ABILITY = {
    a.capitalize(): a
    for a in (
        "strength",
        "dexterity",
        "constitution",
        "intelligence",
        "wisdom",
        "charisma",
    )
}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class Source:
    """One pinned Markdown file, searched by heading and wording."""

    def __init__(self, name: str) -> None:
        self.name = name
        self.lines = (REPO / SOURCES / name).read_text(encoding="utf-8").splitlines()

    def section(self, heading: str, within: range | None = None) -> range:
        """0-based indices of *heading*'s section (to the next heading of the
        same or a higher level), the one such heading inside *within*."""
        where = within or range(len(self.lines))
        (begin,) = [i for i in where if self.lines[i] == heading]
        level = len(heading) - len(heading.lstrip("#"))
        end = next(
            (
                i
                for i in range(begin + 1, len(self.lines))
                if self.lines[i].startswith("#")
                and len(self.lines[i]) - len(self.lines[i].lstrip("#")) <= level
            ),
            len(self.lines),
        )
        return range(begin, end)

    def line(self, where: range, needle: str) -> int:
        """The 1-based number of the one line in *where* holding *needle*."""
        found = [i + 1 for i in where if needle in self.lines[i]]
        assert len(found) == 1, (self.name, needle, found)
        return found[0]

    def src(self, n: int, clause: str) -> dict[str, Any]:
        assert clause in self.lines[n - 1], (self.name, n, clause)
        return {
            "file": self.name,
            "line": n,
            "quote": self.lines[n - 1],
            "clause": clause,
        }

    def sentence(self, where: range, start: str) -> tuple[int, str]:
        """The one sentence starting with *start* in *where*, with its line."""
        n = self.line(where, start)
        text = self.lines[n - 1]
        m = re.search(re.escape(start) + r"[^.]*?(?:\([^)]*\)[^.]*?)*\.", text)
        assert m, (n, start)
        return n, m.group(0)

    def table_column(self, after: int, column: str) -> dict[int, tuple[int, str]]:
        """``{level: (line, cell)}`` for *column* of the first table after line
        *after*."""
        i = next(j for j in range(after, len(self.lines)) if "<table>" in self.lines[j])
        heads: list[str] = []
        rows: list[list[tuple[int, str]]] = []
        row: list[tuple[int, str]] | None = None
        while "</table>" not in self.lines[i]:
            t = self.lines[i].strip()
            if m := re.fullmatch(r"<th>(.*)</th>", t):
                heads.append(m.group(1))
            elif t == "<tr>":
                row = []
            elif m := re.fullmatch(r"<td>(.*)</td>", t):
                assert row is not None
                row.append((i + 1, m.group(1)))
            elif t == "</tr>" and row:
                rows.append(row)
                row = None
            i += 1
        k = heads.index(column)
        lv = heads.index("Level")
        return {int(r[lv][1]): r[k] for r in rows}


def fact(
    key: str,
    payload: dict[str, Any],
    sources: list[dict[str, Any]],
    table: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    record, component = key.split("/")
    out: dict[str, Any] = {
        "record_key": record,
        "component_key": component,
        "fact": payload,
        "source": sources[0],
    }
    if sources[1:]:
        out["more_sources"] = sources[1:]
    if table:
        out["table_sources"] = table
    return out


def ref(key: str) -> dict[str, str]:
    record, component = key.split("/")
    return {"record_key": record, "component_key": component}


def dice(text: str) -> dict[str, Any]:
    m = re.fullmatch(r"(\d+)d(\d+)(?: \+ (\d+))?", text)
    assert m, text
    return {
        "count": int(m.group(1)),
        "die": f"d{m.group(2)}",
        "modifier": int(m.group(3) or 0),
    }


# ---------------------------------------------------------------------------
# P1 families
# ---------------------------------------------------------------------------

EXTRA_ATTACK = (
    "You can attack twice instead of once whenever you take the Attack action on "
    "your turn."
)


def extra_attacks(cl: Source) -> list[dict[str, Any]]:
    out = []
    for cls in ("Barbarian", "Fighter", "Monk", "Paladin", "Ranger"):
        block = cl.section(f"## {cls}")
        feat = cl.section("#### Level 5: Extra Attack", block)
        n = cl.line(feat, EXTRA_ATTACK)
        m = re.fullmatch(
            r"You can attack (twice) instead of (once) whenever you take the "
            r"Attack action on your turn\.",
            EXTRA_ATTACK,
        )
        assert m and (m.group(1), m.group(2)) == ("twice", "once")
        out.append(
            fact(
                f"classes.{cls.lower()}.extra_attack/extra_attack",
                {
                    "family": "action_allowance",
                    "count": 2,
                    "per": "attack_action_on_own_turn",
                    "cost": None,
                    "activity": "attack_roll",
                    "instead_of": ref("glossary.attack/attack_roll"),
                },
                [cl.src(n, EXTRA_ATTACK)],
            )
        )
    return out


def sneak_attack(cl: Source) -> list[dict[str, Any]]:
    rogue = cl.section("## Rogue")
    feat = cl.section("#### Level 1: Sneak Attack", rogue)
    n1, s1 = cl.sentence(feat, "Once per turn, you can deal an extra")
    m = re.fullmatch(
        r"(Once per turn), you (can) deal an extra (1)d(6) damage to one creature "
        r"you hit with an attack roll if you have (Advantage) on the roll and the "
        r"attack uses a (Finesse) or a (Ranged) weapon\.",
        s1,
    )
    assert m, s1
    _, s2 = cl.sentence(feat, "The extra damage's type is the same")
    assert s2 == "The extra damage's type is the same as the weapon's type."
    n3, s3 = cl.sentence(feat, "You don't need Advantage")
    m3 = re.fullmatch(
        r"You don't need Advantage on the attack roll if at least one of your "
        r"allies is within (\d+) feet of the target, the ally doesn't have the "
        r"(Incapacitated) condition, and you don't have (Disadvantage) on the "
        r"attack roll\.",
        s3,
    )
    assert m3, s3
    _, s4 = cl.sentence(feat, "The extra damage increases")
    assert "Sneak Attack column of the Rogue Features table" in s4
    column = cl.table_column(cl.line(rogue, "**Rogue Features**"), "Sneak Attack")
    rows, cells = [], []
    for level in sorted(column):
        line, cell = column[level]
        cm = re.fullmatch(r"(\d+)d6", cell)
        assert cm, cell
        rows.append({"level": level, "count": int(cm.group(1))})
        cells.append(cl.src(line, f"<td>{cell}</td>"))
    assert rows[0]["count"] == int(m.group(3)) and len(rows) == 20
    return [
        fact(
            "classes.rogue.sneak_attack/sneak_attack",
            {
                "family": "extra_damage_dice",
                "die": f"d{m.group(4)}",
                "count_by_level": rows,
                "once_per_turn": True,
                "optional": m.group(2) == "can",
                "weapon_properties": [m.group(6).lower()],
                "weapon_range_classes": [m.group(7).lower()],
                "damage_type_of_weapon": True,
                "with_advantage": True,
                "ally_within_ft_of_target": int(m3.group(1)),
                "ally_not": m3.group(2).lower(),
                "ally_arm_requires_no_disadvantage": True,
            },
            [cl.src(n1, s1), cl.src(n1, s2), cl.src(n3, s3), cl.src(n3, s4)],
            cells,
        )
    ]


MA = "classes.monk.martial_arts/martial_arts"


def martial_arts(cl: Source) -> list[dict[str, Any]]:
    monk = cl.section("## Monk")
    feat = cl.section("#### Level 1: Martial Arts", monk)
    n0 = cl.line(feat, "Monk weapons, which are the following:")
    lead = cl.lines[n0 - 1]
    assert lead.endswith("Monk weapons, which are the following:")
    simple = cl.line(feat, "- Simple Melee weapons")
    light = cl.line(feat, "- Martial Melee weapons that have the Light property")
    n_gate, gate = cl.sentence(feat, "You gain the following benefits while")
    assert gate == (
        "You gain the following benefits while you are unarmed or wielding only "
        "Monk weapons and you aren't wearing armor or wielding a Shield."
    ), gate
    bonus_n, bonus = cl.sentence(feat, "You can make an Unarmed Strike as a")
    assert bonus == "You can make an Unarmed Strike as a Bonus Action."
    # Codex correction: the clause states no Attack-action prerequisite.
    assert (CL, bonus_n) == CODEX_LINES["bonus_unarmed_strike"]
    assert "Attack action" not in cl.lines[bonus_n - 1]
    die_n, die_s = cl.sentence(feat, "You can roll 1d6 in place of")
    m = re.fullmatch(
        r"You (can) roll 1d(6) in place of the normal damage of your (Unarmed "
        r"Strike) or Monk (weapons)\.",
        die_s,
    )
    assert m, die_s
    _, die_s2 = cl.sentence(feat, "This die changes as you gain Monk levels")
    column = cl.table_column(cl.line(monk, "**Monk Features**"), "Martial Arts")
    rows, cells = [], []
    for level in sorted(column):
        line, cell = column[level]
        cm = re.fullmatch(r"1d(\d+)", cell)
        assert cm, cell
        rows.append({"level": level, "die": f"d{cm.group(1)}"})
        cells.append(cl.src(line, f"<td>{cell}</td>"))
    assert rows[0]["die"] == f"d{m.group(2)}" and len(rows) == 20
    dex_n, dex1 = cl.sentence(feat, "You can use your Dexterity modifier instead")
    m1 = re.fullmatch(
        r"You (can) use your (Dexterity) modifier instead of your (Strength) "
        r"modifier for the (attack) and (damage) rolls of your Unarmed Strikes and "
        r"Monk weapons\.",
        dex1,
    )
    assert m1, dex1
    _, dex2 = cl.sentence(feat, "In addition, when you use the Grapple or Shove")
    assert dex2.endswith("instead of your Strength modifier to determine the save DC.")
    gate_ref = ref(MA)
    return [
        fact(
            MA,
            {
                "family": "weapon_set_benefit_gate",
                "members": [
                    {
                        "category": "simple",
                        "range_class": "melee",
                        "requires_property": None,
                    },
                    {
                        "category": "martial",
                        "range_class": "melee",
                        "requires_property": "light",
                    },
                ],
                "unarmed_or_only_set_weapons": True,
                "no_armor": True,
                "no_shield": True,
            },
            [
                cl.src(simple, "Simple Melee weapons"),
                cl.src(light, "Martial Melee weapons that have the Light property"),
                cl.src(n_gate, gate),
            ],
        ),
        fact(
            "classes.monk.martial_arts/bonus_unarmed_strike",
            {
                "family": "bonus_action_grant",
                "grants": ["glossary.unarmed_strike"],
                "while_gate": gate_ref,
            },
            [cl.src(bonus_n, bonus)],
        ),
        fact(
            "classes.monk.martial_arts/martial_arts_die",
            {
                "family": "damage_die_option",
                "die_by_level": rows,
                "made_with": ["weapon", "unarmed_strike"],
                "while_gate": gate_ref,
                "optional": m.group(1) == "can",
            },
            [cl.src(die_n, die_s), cl.src(die_n, die_s2)],
            cells,
        ),
        fact(
            "classes.monk.martial_arts/dexterous_attacks",
            {
                "family": "ability_substitution",
                "from_ability": ABILITY[m1.group(3)],
                "to_ability": ABILITY[m1.group(2)],
                "rolls": ["attack_roll", "damage_roll", "unarmed_strike_save_dc"],
                "optional": m1.group(1) == "can",
                "while_gate": gate_ref,
            },
            [cl.src(dex_n, dex1), cl.src(dex_n, dex2)],
        ),
    ]


def grapple_shove(gl: Source) -> list[dict[str, Any]]:
    us = gl.section("#### Unarmed Strike")
    g_n, g1 = gl.sentence(
        us,
        "The target must succeed on a Strength or Dexterity saving throw (it chooses which), or it has the Grappled",
    )
    _, g2 = gl.sentence(
        range(g_n - 1, g_n), "The DC for the saving throw and any escape attempts"
    )
    _, g3 = gl.sentence(range(g_n - 1, g_n), "This grapple is possible only if")
    s_n, s1 = gl.sentence(
        us,
        "The target must succeed on a Strength or Dexterity saving throw (it chooses which), or you either push",
    )
    _, s2 = gl.sentence(range(s_n - 1, s_n), "The DC for the saving throw equals")
    _, s3 = gl.sentence(range(s_n - 1, s_n), "This shove is possible only if")
    assert (g_n, s_n) == (1499, 1501), (g_n, s_n)
    dc_re = r"8 plus your (Strength) modifier and (Proficiency Bonus)\."
    gm = re.search(dc_re, g2)
    sm = re.search(dc_re, s2)
    assert (
        gm
        and sm
        and g3.endswith(
            "no more than one size larger than you and if you have a hand free to grab it."
        )
    )
    assert (
        s3
        == "This shove is possible only if the target is no more than one size larger than you."
    )
    push = re.search(
        r"push it (\d+) feet away or cause it to have the (Prone) condition", s1
    )
    assert push
    dc = {"base": 8, "ability": "strength", "plus_proficiency_bonus": True}
    common = {
        "family": "unarmed_strike_option",
        "save_abilities": ["strength", "dexterity"],
        "target_chooses_ability": True,
        "dc": dc,
        "target_max_sizes_larger": WORDS["one"],
    }
    gr = gl.section("#### Grappling")
    e_n, e1 = gl.sentence(gr, "A Grappled creature can use its action")
    _, e2 = gl.sentence(range(e_n - 1, e_n), "The condition also ends if")
    _, e3 = gl.sentence(range(e_n - 1, e_n), "In addition, the grappler can release")
    assert "Strength (Athletics) or Dexterity (Acrobatics) check" in e1
    return [
        fact(
            "glossary.unarmed_strike/grapple_option",
            {
                **common,
                "requires_free_hand": True,
                "dc_is_escape_dc": True,
                "shove_outcomes": [],
                "push_ft": None,
            },
            [gl.src(g_n, g1), gl.src(g_n, g2), gl.src(g_n, g3)],
        ),
        fact(
            "glossary.unarmed_strike/shove_option",
            {
                **common,
                "requires_free_hand": False,
                "dc_is_escape_dc": False,
                "shove_outcomes": ["push", "prone"],
                "push_ft": int(push.group(1)),
            },
            [gl.src(s_n, s1), gl.src(s_n, s2), gl.src(s_n, s3)],
        ),
        fact(
            "glossary.grappling/ending_a_grapple",
            {
                "family": "grapple_escape",
                "cost": "action",
                "checks": [
                    {
                        "actor": "subject",
                        "context": "ability_check",
                        "ability": "strength",
                        "skill": "athletics",
                    },
                    {
                        "actor": "subject",
                        "context": "ability_check",
                        "ability": "dexterity",
                        "skill": "acrobatics",
                    },
                ],
                "escape_dc_of": ref("glossary.unarmed_strike/grapple_option"),
                "ends_if_grappler_incapacitated": True,
                "ends_beyond_range": True,
                "grappler_can_release_freely": True,
            },
            [gl.src(e_n, e1), gl.src(e_n, e2), gl.src(e_n, e3)],
        ),
    ]


def fighter(cl: Source) -> list[dict[str, Any]]:
    block = cl.section("## Fighter")
    sw = cl.section("#### Level 1: Second Wind", block)
    n1, s1 = cl.sentence(sw, "As a Bonus Action, you can use it to regain")
    m = re.fullmatch(
        r"As a (Bonus Action), you can use it to regain Hit Points equal to "
        r"(1d10) plus your (Fighter) level\.",
        s1,
    )
    assert m, s1
    n2, s2 = cl.sentence(sw, "You regain one expended use when you finish a Short Rest")
    assert s2.endswith("and you regain all expended uses when you finish a Long Rest.")
    regain = [
        {"on": "short_rest", "uses": 1, "all_uses": False},
        {"on": "long_rest", "uses": None, "all_uses": True},
    ]
    tm = cl.section("#### Level 2: Tactical Mind", block)
    t_n, t1 = cl.sentence(tm, "When you fail an ability check, you can expend")
    _, t2 = cl.sentence(tm, "Rather than regaining Hit Points")
    _, t3 = cl.sentence(tm, "If the check still fails")
    tmd = re.search(r"you roll (1d10) and add the number rolled", t2)
    assert (
        tmd
        and t3 == "If the check still fails, this use of Second Wind isn't expended."
    )
    au = cl.section("#### Level 2: Action Surge", block)
    a_n, a1 = cl.sentence(au, "On your turn, you can take one additional action")
    assert (
        a1
        == "On your turn, you can take one additional action, except the Magic action."
    )
    a2n, a2 = cl.sentence(au, "Once you use this feature, you can't do so again")
    assert (
        a2
        == "Once you use this feature, you can't do so again until you finish a Short or Long Rest."
    )
    sw_ref = ref("classes.fighter.second_wind/second_wind")
    return [
        fact(
            "classes.fighter.second_wind/second_wind",
            {"family": "action_economy", "cost": "bonus_action"},
            [cl.src(n1, s1)],
        ),
        fact(
            "classes.fighter.second_wind/second_wind",
            {
                "family": "healing",
                "dice": dice(m.group(2)),
                "flat_amount": None,
                "restores_all_hit_points": False,
                "plus_class_level": "classes.fighter",
            },
            [cl.src(n1, s1)],
        ),
        fact(
            "classes.fighter.second_wind/second_wind",
            {
                "family": "feature_uses",
                "count_from": ref("classes.fighter/progression"),
                "entitlement_key": "second_wind",
                "expended_per_use": 1,
                "regain": regain,
            },
            [cl.src(n2, s2)],
        ),
        fact(
            "classes.fighter.tactical_mind/tactical_mind",
            {
                "family": "failed_check_bonus",
                "dice": dice(tmd.group(1)),
                "optional": True,
                "refunded_if_still_failed": True,
            },
            [cl.src(t_n, t2), cl.src(t_n, t3)],
        ),
        fact(
            "classes.fighter.tactical_mind/tactical_mind",
            {"family": "feature_use_cost", "uses_of": sw_ref, "uses": 1},
            [cl.src(t_n, t1)],
        ),
        fact(
            "classes.fighter.action_surge/action_surge",
            {
                "family": "action_allowance",
                "count": 1,
                "per": "turn",
                "cost": "action",
                "activity": None,
                "excluding": ["glossary.magic"],
            },
            [cl.src(a_n, a1)],
        ),
        fact(
            "classes.fighter.action_surge/action_surge",
            {
                "family": "feature_uses",
                "count_from": ref("classes.fighter/progression"),
                "entitlement_key": "classes.fighter.action_surge",
                "expended_per_use": 1,
                "regain": [
                    {"on": "short_rest", "uses": None, "all_uses": True},
                    {"on": "long_rest", "uses": None, "all_uses": True},
                ],
            },
            [cl.src(a2n, a2)],
        ),
    ]


def rests(gl: Source, pg: Source) -> list[dict[str, Any]]:
    sr = gl.section("#### Short Rest")
    h_n, h1 = gl.sentence(sr, "You can spend one or more of your Hit Point Dice")
    _, h2 = gl.sentence(range(h_n - 1, h_n), "For each Hit Point Die you spend")
    _, h3 = gl.sentence(range(h_n - 1, h_n), "You regain Hit Points equal to the total")
    _, h4 = gl.sentence(range(h_n - 1, h_n), "You can decide to spend an additional")
    assert h_n == 1283 and "add your Constitution modifier" in h2
    floor = re.search(r"\(minimum of (\d+) Hit Point\)", h3)
    assert floor
    lr = gl.section("#### Long Rest")
    l_n, l1 = gl.sentence(
        lr, "You regain all lost Hit Points and all spent Hit Point Dice"
    )
    _, l2 = gl.sentence(range(l_n - 1, l_n), "If your Hit Point maximum was reduced")
    a_n, a1 = gl.sentence(lr, "If any of your ability scores were reduced")
    th = pg.section("### Temporary Hit Points")
    t_n, t1 = pg.sentence(th, "Temporary Hit Points last until")
    assert t1 == (
        "Temporary Hit Points last until they're depleted or you finish a Long Rest "
        '(see "Rules Glossary").'
    ), t1

    def benefit(key: str, on: str, kind: str, s: dict[str, Any]) -> dict[str, Any]:
        return fact(key, {"family": "rest_benefit", "on": on, "kind": kind}, [s])

    return [
        fact(
            "glossary.short_rest/benefits",
            {
                "family": "hit_point_dice_spend",
                "on": "short_rest",
                "adds": "constitution",
                "minimum_per_die": int(floor.group(1)),
                "decide_after_each_roll": True,
            },
            [gl.src(h_n, h1), gl.src(h_n, h2), gl.src(h_n, h3), gl.src(h_n, h4)],
        ),
        benefit(
            "glossary.long_rest/benefits",
            "long_rest",
            "regain_all_spent_hit_point_dice",
            gl.src(l_n, l1),
        ),
        benefit(
            "glossary.long_rest/benefits",
            "long_rest",
            "restore_hit_point_maximum",
            gl.src(l_n, l2),
        ),
        benefit(
            "glossary.long_rest/benefits",
            "long_rest",
            "restore_reduced_ability_scores",
            gl.src(a_n, a1),
        ),
        benefit(
            "play.damage_and_healing/duration",
            "long_rest",
            "end_temporary_hit_points",
            pg.src(t_n, t1),
        ),
    ]


# ---------------------------------------------------------------------------
# P2/P3 items carrying Codex's mandatory corrections, and their dependencies
# ---------------------------------------------------------------------------


def monk_focus(cl: Source) -> list[dict[str, Any]]:
    monk = cl.section("## Monk")
    mf = cl.section("#### Level 2: Monk's Focus", monk)
    r_n, r1 = cl.sentence(mf, "When you expend a Focus Point, it is unavailable")
    assert r1.endswith("at the end of which you regain all your expended points.")
    d_n, d1 = cl.sentence(mf, "The save DC equals 8 plus your")
    m = re.fullmatch(
        r"The save DC equals 8 plus your (Wisdom) modifier and (Proficiency Bonus)\.",
        d1,
    )
    assert m
    return [
        fact(
            "classes.monk.monks_focus/monks_focus",
            {
                "family": "feature_uses",
                "count_from": ref("classes.monk/progression"),
                "entitlement_key": "focus_points",
                "expended_per_use": 1,
                "regain": [
                    {"on": "short_rest", "uses": None, "all_uses": True},
                    {"on": "long_rest", "uses": None, "all_uses": True},
                ],
            },
            [cl.src(r_n, r1)],
        ),
        fact(
            "classes.monk.monks_focus/monks_focus",
            {
                "family": "feature_save_dc",
                "dc": {
                    "base": 8,
                    "ability": ABILITY[m.group(1)],
                    "plus_proficiency_bonus": True,
                },
            },
            [cl.src(d_n, d1)],
        ),
    ]


def deflect_attacks(cl: Source) -> list[dict[str, Any]]:
    monk = cl.section("## Monk")
    da = cl.section("#### Level 3: Deflect Attacks", monk)
    n1, s1 = cl.sentence(da, "When an attack roll hits you and its damage includes")
    assert (CL, n1) == CODEX_LINES["deflect_attacks"]
    m1 = re.fullmatch(
        r"When an attack roll hits you and its damage includes (Bludgeoning), "
        r"(Piercing), or (Slashing) damage, you can take a (Reaction) to reduce the "
        r"attack's (total) damage against you\.",
        s1,
    )
    assert m1, s1
    _, s2 = cl.sentence(range(n1 - 1, n1), "The reduction equals")
    m2 = re.fullmatch(
        r"The reduction equals (1d10) plus your (Dexterity) modifier and (Monk) level\.",
        s2,
    )
    assert m2, s2
    n3, s3 = cl.sentence(da, "If you reduce the damage to 0")
    m3 = re.fullmatch(
        r"If you reduce the damage to (0), you can expend (1) Focus Point to redirect some of the attack's force\.",
        s3,
    )
    assert m3, s3
    _, s4 = cl.sentence(range(n3 - 1, n3), "If you do so, choose a creature")
    m4 = re.fullmatch(
        r"If you do so, choose a creature (you can see) within (5) feet of yourself "
        r"if the attack was a melee attack or a creature you can see within (60) "
        r"feet of yourself that (isn't behind Total Cover) if the attack was a "
        r"ranged attack\.",
        s4,
    )
    assert m4, s4
    _, s5 = cl.sentence(range(n3 - 1, n3), "That creature must succeed")
    m5 = re.fullmatch(
        r"That creature must succeed on a (Dexterity) saving throw or take damage "
        r"equal to (two) rolls of your Martial Arts die plus your (Dexterity) "
        r"modifier\.",
        s5,
    )
    assert m5, s5
    _, s6 = cl.sentence(range(n3 - 1, n3), "The damage is the same type")
    assert s6 == "The damage is the same type dealt by the attack."
    return [
        fact(
            "classes.monk.deflect_attacks/deflect_attacks",
            {"family": "action_economy", "cost": "reaction"},
            [cl.src(n1, s1)],
        ),
        fact(
            "classes.monk.deflect_attacks/deflect_attacks",
            {
                "family": "hit_damage_reduction_reaction",
                "requires_seeing_attacker": False,
                "damage_includes_any_of": sorted(
                    g.lower() for g in (m1.group(1), m1.group(2), m1.group(3))
                ),
                "reduces_total_damage": m1.group(5) == "total",
                "halved_round_down": False,
                "reduction_dice": dice(m2.group(1)),
                "reduction_plus_ability": ABILITY[m2.group(2)],
                "reduction_plus_class_level": "classes.monk",
                "redirect": {
                    "only_when_reduced_to_zero": m3.group(1) == "0",
                    "cost_uses_of": ref("classes.monk.monks_focus/monks_focus"),
                    "cost": int(m3.group(2)),
                    "target_must_be_seen": True,
                    "melee_within_ft": int(m4.group(2)),
                    "ranged_within_ft": int(m4.group(3)),
                    "ranged_target_not_behind_total_cover": True,
                    "save_ability": ABILITY[m5.group(1)],
                    "save_dc_of": ref("classes.monk.monks_focus/monks_focus"),
                    "damage_die_of": ref("classes.monk.martial_arts/martial_arts_die"),
                    "damage_die_rolls": WORDS[m5.group(2)],
                    "damage_plus_ability": ABILITY[m5.group(3)],
                    "damage_type_of_attack": True,
                },
            },
            [
                cl.src(n1, s1),
                cl.src(n1, s2),
                cl.src(n3, s3),
                cl.src(n3, s4),
                cl.src(n3, s5),
                cl.src(n3, s6),
            ],
        ),
    ]


def rogue_options(cl: Source) -> list[dict[str, Any]]:
    rogue = cl.section("## Rogue")
    sa = cl.section("#### Level 3: Steady Aim", rogue)
    n1, s1 = cl.sentence(sa, "As a Bonus Action, you give yourself Advantage")
    assert (
        s1
        == "As a Bonus Action, you give yourself Advantage on your next attack roll on the current turn."
    )
    _, s2 = cl.sentence(range(n1 - 1, n1), "You can use this feature only if")
    assert s2 == (
        "You can use this feature only if you haven't moved during this turn, and "
        "after you use it, your Speed is 0 until the end of the current turn."
    )
    ud = cl.section("#### Level 5: Uncanny Dodge", rogue)
    u_n, u1 = cl.sentence(ud, "When an attacker that you can see hits you")
    assert u1 == (
        "When an attacker that you can see hits you with an attack roll, you can "
        "take a Reaction to halve the attack's damage against you (round down)."
    ), u1
    ca = cl.section("#### Level 2: Cunning Action", rogue)
    c_n = cl.line(ca, "On your turn, you can take one of the following actions")
    m = re.search(
        r"On your turn, you can take one of the following actions as a Bonus "
        r"Action: (Dash), (Disengage), or (Hide)\.",
        cl.lines[c_n - 1],
    )
    assert m, cl.lines[c_n - 1]
    c_clause = m.group(0)
    key = "classes.rogue.steady_aim/steady_aim"
    return [
        fact(
            key, {"family": "action_economy", "cost": "bonus_action"}, [cl.src(n1, s1)]
        ),
        fact(
            key,
            {
                "family": "advantage",
                "state": "advantage",
                "roll": {"actor": "subject", "context": "attack_roll", "ability": None},
                "use_limit": "next_qualifying_roll",
            },
            [cl.src(n1, s1)],
        ),
        fact(
            key,
            {"family": "unmoved_this_turn_requirement", "requires_not_moved": True},
            [cl.src(n1, s2)],
        ),
        fact(
            key,
            {
                "family": "speed_modification",
                "change": "set_to",
                "feet": 0,
                "mode": None,
                "can_increase": True,
            },
            [cl.src(n1, s2)],
        ),
        fact(
            key,
            {"family": "effect_duration", "until": "end_of_turn", "whose": "subject"},
            [cl.src(n1, s1), cl.src(n1, s2)],
        ),
        fact(
            "classes.rogue.uncanny_dodge/uncanny_dodge",
            {"family": "action_economy", "cost": "reaction"},
            [cl.src(u_n, u1)],
        ),
        fact(
            "classes.rogue.uncanny_dodge/uncanny_dodge",
            {
                "family": "hit_damage_reduction_reaction",
                "requires_seeing_attacker": True,
                "damage_includes_any_of": [],
                "reduces_total_damage": False,
                "halved_round_down": True,
                "reduction_dice": None,
                "reduction_plus_ability": None,
                "reduction_plus_class_level": None,
                "redirect": None,
            },
            [cl.src(u_n, u1)],
        ),
        fact(
            "classes.rogue.cunning_action/cunning_action",
            {
                "family": "bonus_action_grant",
                "grants": sorted(f"glossary.{g.lower()}" for g in m.groups()),
                "while_gate": None,
            },
            [cl.src(c_n, c_clause)],
        ),
    ]


def paladin(cl: Source) -> list[dict[str, Any]]:
    block = cl.section("## Paladin")
    cd = cl.section("#### Level 3: Channel Divinity", block)
    # Codex SRD reading (C28): Divine Sense costs one use, because it is the
    # initial Channel Divinity effect (:5588-90); each use creates one effect.
    e_n, e1 = cl.sentence(cd, "You start with one such effect")
    assert (
        e1 == "You start with one such effect: Divine Sense, which is described below."
    )
    _, e2 = cl.sentence(range(e_n - 1, e_n), "Each time you use this class's")
    assert e2.endswith("you choose which effect from this class to create.")
    assert (CL, e_n) == (CL, 5588)
    sw = cl.section("#### Level 3: Sacred Weapon", block)
    w_n, w1 = cl.sentence(sw, "When you take the Attack action, you can expend")
    assert "expend one use of your Channel Divinity" in w1, w1
    u_n, u1 = cl.sentence(
        cd, "You regain one of its expended uses when you finish a Short Rest"
    )
    assert u1.endswith("and you regain all expended uses when you finish a Long Rest.")
    d_n = cl.line(cd, "_Divine Sense._ As a Bonus Action")
    _, d1 = cl.sentence(
        range(d_n - 1, d_n), "As a Bonus Action, you can open your awareness"
    )
    m1 = re.fullmatch(
        r"As a (Bonus Action), you can open your awareness to detect (Celestials), "
        r"(Fiends), and (Undead)\.",
        d1,
    )
    assert m1, d1
    _, d2 = cl.sentence(range(d_n - 1, d_n), "For the next 10 minutes")
    m2 = re.fullmatch(
        r"For the next (10) minutes or until you have the (Incapacitated) condition, "
        r"you know the (location) of any creature of those types within (60) feet of "
        r"yourself, and you know its (creature type)\.",
        d2,
    )
    assert m2, d2
    _, d3 = cl.sentence(range(d_n - 1, d_n), "Within the same radius")
    # The claimed clause stops before the markup-bearing spell reference.
    d3, rest = d3.split(", as with the ", 1)
    assert (
        d3.endswith("has been consecrated or desecrated") and rest == "_Hallow_ spell."
    )
    loh = cl.section("#### Level 1: Lay On Hands", block)
    p_n, p1 = cl.sentence(loh, "You have a pool of healing power")
    _, p2 = cl.sentence(range(p_n - 1, p_n), "With that pool, you can restore")
    mp = re.fullmatch(
        r"With that pool, you can restore a total number of Hit Points equal to "
        r"(five) times your (Paladin) level\.",
        p2,
    )
    assert mp and p1.endswith("replenishes when you finish a Long Rest.")
    b_n, b1 = cl.sentence(loh, "As a Bonus Action, you can touch a creature")
    assert b1.endswith("up to the maximum amount remaining in the pool.")
    c_n, c1 = cl.sentence(loh, "You can also expend 5 Hit Points")
    mc = re.fullmatch(
        r"You can (also) expend (5) Hit Points from the pool of healing power to "
        r"remove the (Poisoned) condition from the creature; those points don't "
        r"also restore Hit Points to the creature\.",
        c1,
    )
    assert mc, c1
    loh_key = "classes.paladin.lay_on_hands/lay_on_hands"
    cd_ref = ref("classes.paladin.channel_divinity/channel_divinity")
    return [
        fact(
            "classes.paladin.channel_divinity/channel_divinity",
            {
                "family": "feature_uses",
                "count_from": ref("classes.paladin/progression"),
                "entitlement_key": "channel_divinity",
                "expended_per_use": 1,
                "regain": [
                    {"on": "short_rest", "uses": 1, "all_uses": False},
                    {"on": "long_rest", "uses": None, "all_uses": True},
                ],
            },
            [cl.src(u_n, u1)],
        ),
        fact(
            "classes.paladin.channel_divinity/divine_sense",
            {"family": "action_economy", "cost": "bonus_action"},
            [cl.src(d_n, d1)],
        ),
        fact(
            "classes.paladin.channel_divinity/divine_sense",
            {
                "family": "creature_detection",
                "creature_types": sorted(
                    t.lower().rstrip("s") for t in (m1.group(2), m1.group(3))
                )
                + [m1.group(4).lower()],
                "within_ft": int(m2.group(4)),
                "reveals": ["location", "creature_type"],
                "lasts_minutes": int(m2.group(1)),
                "ends_if_incapacitated": True,
                "detects_consecrated_or_desecrated": True,
            },
            [cl.src(d_n, d1), cl.src(d_n, d2), cl.src(d_n, d3)],
        ),
        # The cost is Channel Divinity's own text, so it stays on its span and
        # names the option it charges; no span crosses components.
        fact(
            "classes.paladin.channel_divinity/channel_divinity",
            {
                "family": "option_use_cost",
                "option": ref("classes.paladin.channel_divinity/divine_sense"),
                "uses": 1,
            },
            [cl.src(e_n, e1), cl.src(e_n, e2), cl.src(u_n, u1)],
        ),
        fact(
            "classes.paladin.oath_of_devotion.sacred_weapon/sacred_weapon",
            {"family": "feature_use_cost", "uses_of": cd_ref, "uses": 1},
            [cl.src(w_n, "expend one use of your Channel Divinity")],
        ),
        fact(
            loh_key,
            {"family": "action_economy", "cost": "bonus_action"},
            [cl.src(b_n, b1)],
        ),
        fact(
            loh_key,
            {
                "family": "healing_pool",
                "pool": {
                    "class_record_key": "classes.paladin",
                    "times": WORDS[mp.group(1)],
                },
                "replenished_on": "long_rest",
                "touch": True,
                "any_amount_up_to_remaining": True,
                "cure": {
                    "condition": mc.group(3).lower(),
                    "cost": int(mc.group(2)),
                    "restores_hit_points": False,
                },
                "cure_combines_with_amount": mc.group(1) == "also",
            },
            [cl.src(p_n, p1), cl.src(p_n, p2), cl.src(b_n, b1), cl.src(c_n, c1)],
        ),
    ]


def champion(cl: Source) -> list[dict[str, Any]]:
    """Codex SRD reading (C28): Improved Critical covers weapons and Unarmed
    Strikes only (:4793), so the lowered threshold carries ``made_with``."""
    ic = cl.section("#### Level 3: Improved Critical", cl.section("## Fighter"))
    n, s = cl.sentence(ic, "Your attack rolls with")
    m = re.fullmatch(
        r"Your attack rolls with (weapons) and (Unarmed Strikes) can score a "
        r"Critical Hit on a roll of (19) or 20 on the d20\.",
        s,
    )
    assert m and (CL, n) == (CL, 4793), s
    return [
        fact(
            "classes.fighter.champion.improved_critical/improved_critical",
            {
                "family": "critical_hit_rule",
                "change": "threshold_lowered",
                "threshold": int(m.group(3)),
                "made_with": ["weapon", "unarmed_strike"],
            },
            [cl.src(n, s)],
        )
    ]


def monk_b1(cl: Source) -> list[dict[str, Any]]:
    """Group B1: what the accepted families state exactly. Uncanny Metabolism's
    restoration is Persistent Rage's shape (its healing, a Martial Arts die
    plus Monk level, stays open); Flurry of Blows' Focus cost (its two Unarmed
    Strikes stay open); Thief's Jumper."""
    monk = cl.section("## Monk")
    um = cl.section("#### Level 2: Uncanny Metabolism", monk)
    r_n, r1 = cl.sentence(um, "When you roll Initiative, you can regain")
    assert r1 == "When you roll Initiative, you can regain all expended Focus Points."
    o_n, o1 = cl.sentence(um, "Once you use this feature")
    assert o1.endswith("you can't use it again until you finish a Long Rest.")
    mf = cl.section("#### Level 2: Monk's Focus", monk)
    f_n, f1 = cl.sentence(mf, "You can expend 1 Focus Point to make two Unarmed")
    assert (
        f1
        == "You can expend 1 Focus Point to make two Unarmed Strikes as a Bonus Action."
    )
    jp = cl.section("#### Level 3: Second-Story Work", cl.section("## Rogue"))
    j_n, j1 = cl.sentence(jp, "You can determine your jump distance")
    m = re.fullmatch(
        r"You can determine your jump distance using your (Dexterity) rather than "
        r"your (Strength)\.",
        j1,
    )
    assert m, j1
    focus = ref("classes.monk.monks_focus/monks_focus")
    return [
        fact(
            "classes.monk.uncanny_metabolism/uncanny_metabolism",
            {
                "family": "feature_use_restoration",
                "uses_of": focus,
                "on": "rolling_initiative",
                "not_again_until_finishing": "long_rest",
            },
            [cl.src(r_n, r1), cl.src(o_n, o1)],
        ),
        fact(
            "classes.monk.monks_focus/flurry_of_blows",
            {"family": "feature_use_cost", "uses_of": focus, "uses": 1},
            [cl.src(f_n, "You can expend 1 Focus Point")],
        ),
        fact(
            "classes.rogue.thief.second_story_work/jumper",
            {
                "family": "ability_substitution",
                "from_ability": ABILITY[m.group(2)],
                "to_ability": ABILITY[m.group(1)],
                "rolls": ["jump_distance"],
                "optional": True,
                "while_gate": None,
            },
            [cl.src(j_n, j1)],
        ),
    ]


def group_b2(cl: Source, gl: Source, co: Source) -> list[dict[str, Any]]:
    """Group B2: clauses an accepted family states exactly. Cunning Strike's
    DC (the Monk Focus DC's shape); Stunning Strike's Focus cost and Fast
    Hands' Utilize (both partial: the rider and the Magic-item limb stay
    open); the glossary's Heavily and Lightly Obscured, as play.exploration's
    accepted facts; Draconic Flight's
    once per Long Rest."""
    rogue = cl.section("## Rogue")
    cs = cl.section("#### Level 5: Cunning Strike", rogue)
    d_n, d1 = cl.sentence(cs, "If a Cunning Strike effect requires a saving throw")
    m = re.fullmatch(
        r"If a Cunning Strike effect requires a saving throw, the DC equals (8) plus "
        r"your (Dexterity) modifier and (Proficiency Bonus)\.",
        d1,
    )
    assert m, d1
    ss = cl.section("#### Level 5: Stunning Strike", cl.section("## Monk"))
    s_n = cl.line(ss, "you can expend 1 Focus Point to attempt a stunning strike")
    fh = cl.section("#### Level 3: Fast Hands", rogue)
    u_n = cl.line(fh, "_Use an Object._")
    u1 = "Take the Utilize action"
    ho_n, ho = glossary_entry(gl, "Heavily Obscured", "You have the Blinded condition")
    ho1 = "You have the Blinded condition while trying to see something in a Heavily Obscured space."
    lo_n, lo = glossary_entry(gl, "Lightly Obscured", "You have Disadvantage")
    lo1 = "You have Disadvantage on Wisdom (Perception) checks to see something in a Lightly Obscured space."
    assert ho1 in ho and lo1 in lo
    df = co.section("#### Dragonborn")
    f_n = co.line(df, "_Draconic Flight._")
    _, f1 = co.sentence(range(f_n - 1, f_n), "Once you use this trait")
    assert (
        f1
        == "Once you use this trait, you can't use it again until you finish a Long Rest."
    )
    return [
        fact(
            "classes.rogue.cunning_strike/cunning_strike",
            {
                "family": "feature_save_dc",
                "dc": {
                    "base": int(m.group(1)),
                    "ability": ABILITY[m.group(2)],
                    "plus_proficiency_bonus": True,
                },
            },
            [cl.src(d_n, d1)],
        ),
        fact(
            "classes.monk.stunning_strike/stunning_strike",
            {
                "family": "feature_use_cost",
                "uses_of": ref("classes.monk.monks_focus/monks_focus"),
                "uses": 1,
            },
            [cl.src(s_n, "you can expend 1 Focus Point to attempt a stunning strike")],
        ),
        fact(
            "classes.rogue.thief.fast_hands/use_an_object",
            {
                "family": "bonus_action_grant",
                "grants": ["glossary.utilize"],
                "while_gate": None,
            },
            [cl.src(u_n, u1)],
        ),
        # The glossary's Heavily/Lightly Obscured restate play.exploration's
        # accepted facts on their own spans (batch rules-glossary-completion).
        fact(
            "glossary.heavily_obscured/heavily_obscured",
            HEAVILY_OBSCURED_BLINDED,
            [gl.src(ho_n, ho1)],
        ),
        fact(
            "glossary.lightly_obscured/lightly_obscured",
            LIGHTLY_OBSCURED_DISADVANTAGE,
            [gl.src(lo_n, lo1)],
        ),
        fact(
            "character_origins.dragonborn/draconic_flight",
            {
                "family": "uses_until_rest",
                "uses": 1,
                "regained_on_finishing": ["long_rest"],
            },
            [co.src(f_n, f1)],
        ),
    ]


#: Group D1: each species' size line.
SPECIES = (
    "Dragonborn",
    "Dwarf",
    "Elf",
    "Gnome",
    "Goliath",
    "Halfling",
    "Human",
    "Orc",
    "Tiefling",
)


def group_d1(co: Source, gl: Source, pg: Source, eq: Source) -> list[dict[str, Any]]:
    """Group D1: species size (character_size); One Grapple per Hand
    (grapple_rule); Temporary Hit Points and Dead (hit_point_rule); the
    Healer's Kit (item_uses, item_stabilization)."""
    out = []
    for name in SPECIES:
        n = co.line(co.section(f"#### {name}"), "**Size:**")
        text = co.lines[n - 1].removeprefix("**Size:** ")
        m = re.fullmatch(
            r"(Medium|Small) \(about [^)]+\)"
            r"(?: or (Medium|Small) \(about [^)]+\), (chosen when you select this "
            r"species))?",
            text,
        )
        assert m, text
        sizes = [g.lower() for g in m.groups()[:2] if g]
        srcs = [co.src(n, g) for g in m.groups() if g]
        out.append(
            fact(
                f"character_origins.{name.lower()}/size",
                {
                    "family": "character_size",
                    "sizes": sorted(sizes, key=["small", "medium"].index),
                },
                srcs,
            )
        )
    gn, _ = glossary_entry(gl, "Grappling", "_One Grapple per Hand._")
    for rule, clause in (
        ("requires_free_hand", "A creature must have a hand free to grapple"),
        ("one_creature_per_part", "it can grapple only one creature at a time"),
        (
            "part_cant_target_others",
            "the grappler can't use that part to target another creature unless "
            "it ends the grapple",
        ),
    ):
        out.append(
            fact(
                "glossary.grappling/one_grapple_per_hand",
                {"family": "grapple_rule", "rule": rule},
                [gl.src(gn, clause)],
            )
        )
    temp = pg.section("### Temporary Hit Points")
    stack = pg.section("#### They Don't Stack", temp)
    s_n = pg.line(stack, "can't be added together")
    hp = pg.section("#### They're Not Hit Points or Healing", temp)
    h_n = pg.line(hp, "can't be added to your Hit Points")
    z_n = pg.line(hp, "doesn't restore you to consciousness")
    for key, rule, n, clauses in (
        (
            "no_stacking_temporary",
            "temporary_dont_stack_keep_or_gain",
            s_n,
            (
                "Temporary Hit Points can't be added together.",
                "you decide whether to keep the ones you have or to gain the new "
                "ones",
            ),
        ),
        (
            "not_hit_points_or_healing",
            "temporary_not_added_to_hit_points",
            h_n,
            ("Temporary Hit Points can't be added to your Hit Points",),
        ),
        (
            "not_hit_points_or_healing",
            "temporary_not_restored_by_healing",
            h_n,
            ("healing can't restore them",),
        ),
        (
            "not_hit_points_or_healing",
            "temporary_not_healing",
            h_n,
            ("receiving Temporary Hit Points doesn't count as healing",),
        ),
        (
            "not_hit_points_or_healing",
            "temporary_no_consciousness_at_zero",
            z_n,
            (
                "If you have 0 Hit Points, receiving Temporary Hit Points doesn't "
                "restore you to consciousness.",
            ),
        ),
    ):
        out.append(
            fact(
                f"play.damage_and_healing/{key}",
                {"family": "hit_point_rule", "rule": rule},
                [pg.src(n, c) for c in clauses],
            )
        )
    d_n, _ = glossary_entry(gl, "Dead", "A dead creature has no Hit Points")
    out.append(
        fact(
            "glossary.dead/dead",
            {"family": "hit_point_rule", "rule": "dead_no_hit_points_until_revived"},
            [
                gl.src(
                    d_n,
                    "A dead creature has no Hit Points and can't regain them "
                    "unless it is first revived by magic",
                )
            ],
        )
    )
    k_n = eq.line(eq.section("#### Healer's Kit (5 GP)"), "A Healer's Kit has ten")
    kit = "equipment.adventuring_gear.healers_kit/healers_kit"
    k1 = "A Healer's Kit has ten uses."
    k2 = (
        "As a Utilize action, you can expend one of its uses to stabilize an "
        "Unconscious creature that has 0 Hit Points without needing to make a "
        "Wisdom (Medicine) check."
    )
    out += [
        fact(kit, {"family": "item_uses", "uses": 10}, [eq.src(k_n, k1)]),
        fact(
            kit,
            {
                "family": "item_stabilization",
                "action": "glossary.utilize",
                "expends_uses": 1,
                "outcome": "stable",
                "target_at_hit_points": 0,
            },
            [eq.src(k_n, k2)],
        ),
    ]
    return out


def group_c2(co: Source) -> list[dict[str, Any]]:
    """Group C2: species uses. Breath Weapon, Giant Ancestry and Adrenaline
    Rush use a number of times equal to the Proficiency Bonus
    (uses_by_proficiency_bonus); Large Form once per Long Rest
    (uses_until_rest, Draconic Flight's shape); Adrenaline Rush's Dash as a
    Bonus Action (bonus_action_grant, Cunning Action's shape)."""
    out = []
    for species, label, key, clause, rests in (
        (
            "Dragonborn",
            "You can use this Breath Weapon a number of times",
            "dragonborn/breath_weapon",
            "You can use this Breath Weapon a number of times equal to your "
            "Proficiency Bonus, and you regain all expended uses when you finish "
            "a Long Rest.",
            ["long_rest"],
        ),
        (
            "Goliath",
            "you can use the chosen benefit a number of times",
            "goliath/giant_ancestry",
            "you can use the chosen benefit a number of times equal to your "
            "Proficiency Bonus, and you regain all expended uses when you finish "
            "a Long Rest",
            ["long_rest"],
        ),
        (
            "Orc",
            "You can use this trait a number of times",
            "orc/adrenaline_rush",
            "You can use this trait a number of times equal to your Proficiency "
            "Bonus, and you regain all expended uses when you finish a Short or "
            "Long Rest.",
            ["short_rest", "long_rest"],
        ),
    ):
        n = co.line(co.section(f"#### {species}"), label)
        out.append(
            fact(
                f"character_origins.{key}",
                {"family": "uses_by_proficiency_bonus", "regained_on_finishing": rests},
                [co.src(n, clause)],
            )
        )
    g = co.section("#### Goliath")
    l_n = co.line(g, "_Large Form._")
    once = (
        "Once you use this trait, you can't use it again until you finish a Long Rest."
    )
    o = co.section("#### Orc")
    a_n = co.line(o, "_Adrenaline Rush._")
    dash = "You can take the Dash action as a Bonus Action."
    out += [
        fact(
            "character_origins.goliath/large_form",
            {
                "family": "uses_until_rest",
                "uses": 1,
                "regained_on_finishing": ["long_rest"],
            },
            [co.src(l_n, once)],
        ),
        fact(
            "character_origins.orc/adrenaline_rush",
            {
                "family": "bonus_action_grant",
                "grants": ["glossary.dash"],
                "while_gate": None,
            },
            [co.src(a_n, dash)],
        ),
    ]
    return out


def group_d2(cl: Source) -> list[dict[str, Any]]:
    """Group D2: the half-Speed move that provokes no Opportunity Attacks,
    after the event each feature prints."""
    move = "move up to half your Speed without provoking Opportunity Attacks."
    out = []
    for key, section, opener, event in (
        (
            "classes.fighter.tactical_shift/tactical_shift",
            "#### Level 5: Tactical Shift",
            "Whenever you activate your Second Wind with a Bonus Action, you can ",
            "second_wind_activated_with_bonus_action",
        ),
        (
            "classes.fighter.champion.remarkable_athlete/remarkable_athlete",
            "#### Level 3: Remarkable Athlete",
            "In addition, immediately after you score a Critical Hit, you can ",
            "critical_hit_scored",
        ),
        (
            "classes.rogue.cunning_strike/withdraw_cost_1d6",
            "#### Level 5: Cunning Strike",
            "Immediately after the attack, you ",
            "cunning_strike_attack_made",
        ),
    ):
        n = cl.line(cl.section(section), opener + move)
        out.append(
            fact(
                key,
                {"family": "half_speed_unprovoked_move", "after": event},
                [cl.src(n, opener + move)],
            )
        )
    return out


#: Group F1: light an item sheds, as printed (heading, component, sentence).
LIGHTS = (
    (
        "#### Candle (1 CP)",
        "equipment.adventuring_gear/candle",
        "For 1 hour, a lit Candle sheds Bright Light in a 5-foot radius and Dim "
        "Light for an additional 5 feet.",
    ),
    (
        "#### Lamp (5 SP)",
        "equipment.adventuring_gear/lamp",
        "A Lamp burns Oil as fuel to cast Bright Light in a 15-foot radius and "
        "Dim Light for an additional 30 feet.",
    ),
    (
        "#### Lantern, Hooded (5 GP)",
        "equipment.adventuring_gear/lantern_hooded",
        "A Hooded Lantern burns Oil as fuel to cast Bright Light in a 30-foot "
        "radius and Dim Light for an additional 30 feet.",
    ),
    (
        "#### Torch (1 CP)",
        "equipment.adventuring_gear.torch/torch",
        "A Torch burns for 1 hour, casting Bright Light in a 20-foot radius and "
        "Dim Light for an additional 20 feet.",
    ),
)
LIGHT_RE = re.compile(
    r"(?:For (\d+) hour, .*|A \w+ burns for (\d+) hour, .*|.* burns (Oil) as fuel .*)"
    r"Bright Light in a (\d+)-foot radius and Dim Light (?:for an additional|) ?"
    r"(\d+) feet(?: beyond that)?\."
)


def light(n: int | None, fuel: bool, bright: int, dim: int) -> dict[str, Any]:
    return {
        "family": "light_emission",
        "bright_radius_ft": bright,
        "dim_beyond_ft": dim,
        "lasts": None if n is None else {"amount": n, "unit": "hour", "or_until": None},
        "fuel": ref("equipment.adventuring_gear/oil") if fuel else None,
        "cone": False,
    }


#: Group F1: items spread on the ground (heading, component, sentences).
HAZARDS = (
    (
        "#### Ball Bearings (1 GP)",
        "equipment.adventuring_gear.ball_bearings/ball_bearings",
        (
            "As a Utilize action, you can spill Ball Bearings from their pouch.",
            "They spread to cover a level, 10-foot-square area within 10 feet of "
            "yourself.",
            "A creature that enters this area for the first time on a turn must "
            "succeed on a DC 10 Dexterity saving throw or have the Prone condition.",
            "It takes 10 minutes to recover the Ball Bearings.",
        ),
    ),
    (
        "#### Caltrops (1 GP)",
        "equipment.adventuring_gear.caltrops/caltrops",
        (
            "As a Utilize action, you can spread Caltrops from their bag to cover a "
            "5-foot-square area within 5 feet of yourself.",
            "A creature that enters this area for the first time on a turn must "
            "succeed on a DC 15 Dexterity saving throw or take 1 Piercing damage "
            "and have its Speed reduced to 0 until the start of its next turn.",
            "It takes 10 minutes to recover the Caltrops.",
        ),
    ),
)


def group_f1(eq: Source, cl: Source) -> list[dict[str, Any]]:
    """Group F1: item use. Light (four items and Sacred Weapon), the two
    items spread on the ground, and the Crowbar's Advantage."""
    out = []
    for heading, key, s in LIGHTS:
        m = LIGHT_RE.fullmatch(s)
        assert m, s
        hours = m.group(1) or m.group(2)
        out.append(
            fact(
                key,
                light(
                    None if hours is None else int(hours),
                    m.group(3) == "Oil",
                    int(m.group(4)),
                    int(m.group(5)),
                ),
                [eq.src(eq.line(eq.section(heading), s), s)],
            )
        )
    sw = cl.section("#### Level 3: Sacred Weapon")
    s = "The weapon also emits Bright Light in a 20-foot radius and Dim Light 20 feet beyond that."
    m = re.fullmatch(
        r".*Bright Light in a (\d+)-foot radius and Dim Light (\d+) feet beyond that\.",
        s,
    )
    assert m, s
    out.append(
        fact(
            "classes.paladin.oath_of_devotion.sacred_weapon/sacred_weapon",
            light(None, False, int(m.group(1)), int(m.group(2))),
            [cl.src(cl.line(sw, s), s)],
        )
    )
    for heading, key, sentences in HAZARDS:
        text = " ".join(sentences)
        m = re.search(
            r"(level, )?(\d+)-foot-square area within (\d+) feet.*DC (\d+) "
            r"(Dexterity) saving throw or (?:have the (\w+) condition|take (\d+) "
            r"(\w+) damage and have its Speed reduced to 0 until the start of its "
            r"next turn)\. It takes (\d+) minutes",
            text,
        )
        assert m, text
        n = eq.line(eq.section(heading), sentences[0])
        out.append(
            fact(
                key,
                {
                    "family": "area_hazard",
                    "action": "glossary.utilize",
                    "square_ft": int(m.group(2)),
                    "within_ft": int(m.group(3)),
                    "level": m.group(1) is not None,
                    "save_ability": m.group(5).lower(),
                    "save_dc": int(m.group(4)),
                    "on_failure_condition": m.group(6) and m.group(6).lower(),
                    "on_failure_damage": m.group(7) and int(m.group(7)),
                    "on_failure_damage_type": m.group(8) and m.group(8).lower(),
                    "speed_zero_until": (
                        None
                        if m.group(7) is None
                        else {
                            "until": "start_of_turn",
                            "turn": "next",
                            "turn_of": "target",
                        }
                    ),
                    "recover_minutes": int(m.group(9)),
                },
                [eq.src(n, x) for x in sentences],
            )
        )
    cb = "Using a Crowbar gives you Advantage on Strength checks where the Crowbar's leverage can be applied."
    out.append(
        fact(
            "equipment.adventuring_gear.crowbar/crowbar",
            adv("advantage", "subject", "ability_check", "strength"),
            [eq.src(eq.line(eq.section("#### Crowbar (2 GP)"), cb), cb)],
        )
    )
    return out


#: Group G1: each printed kit item name (singular) and the C27 record it is.
KIT_ITEMS = {
    **{
        n: f"equipment.weapons.{k}"
        for n, k in (
            ("Greataxe", "greataxe"),
            ("Handaxe", "handaxe"),
            ("Greatsword", "greatsword"),
            ("Flail", "flail"),
            ("Javelin", "javelin"),
            ("Scimitar", "scimitar"),
            ("Shortsword", "shortsword"),
            ("Longbow", "longbow"),
            ("Spear", "spear"),
            ("Dagger", "dagger"),
            ("Longsword", "longsword"),
            ("Shortbow", "shortbow"),
            ("Quarterstaff", "quarterstaff"),
        )
    },
    **{
        n: f"equipment.armor.{k}"
        for n, k in (
            ("Chain Mail", "chain_mail"),
            ("Shield", "shield"),
            ("Studded Leather Armor", "studded_leather_armor"),
            ("Leather Armor", "leather_armor"),
        )
    },
    **{
        n: f"equipment.adventuring_gear.{k}"
        for n, k in (
            ("Explorer's Pack", "explorers_pack"),
            ("Dungeoneer's Pack", "dungeoneers_pack"),
            ("Priest's Pack", "priests_pack"),
            ("Burglar's Pack", "burglars_pack"),
            ("Arrows", "arrows"),
            ("Quiver", "quiver"),
            ("Holy Symbol", "holy_symbol"),
            ("Druidic Focus", "druidic_focus"),
            ("Book", "book"),
            ("Parchment", "parchment"),
            ("Robe", "robe"),
            ("Crowbar", "crowbar"),
            ("Pouch", "pouch"),
            ("Traveler's Clothes", "clothes_travelers"),
            ("Healer's Kit", "healers_kit"),
        )
    },
    **{
        n: f"equipment.tools.{k}"
        for n, k in (
            ("Thieves' Tools", "thieves_tools"),
            ("Calligrapher's Supplies", "calligraphers_supplies"),
            ("Gaming Set", "gaming_set"),
            ("Artisan's Tools", "artisans_tools"),
            ("Musical Instrument", "musical_instrument"),
        )
    },
}
PLURAL = {
    "Handaxes": "Handaxe",
    "Javelins": "Javelin",
    "Daggers": "Dagger",
    "Pouches": "Pouch",
}
CHOSEN = " chosen for the tool proficiency above"


def kit_item(text: str) -> dict[str, Any]:
    m = re.fullmatch(r"(?:(\d+) )?(.+?)(?: \((.+)\))?", text)
    assert m, text
    count, name, paren = int(m.group(1) or 1), m.group(2), m.group(3)
    chosen = name.endswith(CHOSEN) or paren == "same as above"
    name = name.removesuffix(CHOSEN)
    names = [PLURAL.get(n, n) for n in name.split(" or ")]
    if paren and (s := re.fullmatch(r"(\d+) sheets", paren)):
        count, paren = int(s.group(1)), None
    if paren == "same as above":
        paren = None
    return {
        "any_of": [
            ref(f"{KIT_ITEMS[n]}/{KIT_ITEMS[n].rsplit('.', 1)[1]}") for n in names
        ],
        "quantity": count,
        "as_chosen_tool_proficiency": chosen,
        "detail": paren,
    }


def kit_options(clause: str) -> list[dict[str, Any]]:
    """*"(A) Greataxe, 4 Handaxes, Explorer's Pack, and 15 GP; or (B) 75 GP"*."""
    out = []
    for label, body in re.findall(r"\(([A-C])\) (.+?)(?:;(?: or)? (?=\()|$)", clause):
        parts = [p.removeprefix("and ") for p in body.split(", ")]
        gp = re.fullmatch(r"(\d+) GP", parts[-1])
        assert gp, body
        out.append(
            {
                "label": label,
                "items": [kit_item(p) for p in parts[:-1]],
                "gold_pieces": int(gp.group(1)),
            }
        )
    return out


def at(s: Source, clause: str, heading: str | None = None) -> dict[str, Any]:
    """The one line holding *clause* -- of the whole file, or of *heading*'s
    section when given -- cited."""
    where = range(len(s.lines)) if heading is None else s.section(heading)
    return s.src(s.line(where, clause), clause)


def group_h1(gl: Source, cl: Source) -> list[dict[str, Any]]:
    """Group H1: endings (Dodge, Hide, Sacred Weapon) and Sacred Weapon's
    imbued weapon."""
    sw = "classes.paladin.oath_of_devotion.sacred_weapon/sacred_weapon"
    hide = (
        "You stop being hidden immediately after any of the following occurs: you "
        "make a sound louder than a whisper, an enemy finds you, you make an "
        "attack roll, or you cast a spell with a Verbal component."
    )
    imbue = (
        "When you take the Attack action, you can expend one use of your Channel "
        "Divinity to imbue one Melee weapon that you are holding with positive "
        "energy.",
        "For 10 minutes or until you use this feature again, you add your Charisma "
        "modifier to attack rolls you make with that weapon (minimum bonus of +1), "
        "and each time you hit with it, you cause it to deal its normal damage "
        "type or Radiant damage.",
    )
    ends = (
        "You can end this effect early (no action required).",
        "This effect also ends if you aren't carrying the weapon.",
    )
    return [
        fact(
            "glossary.dodge/benefits_lost",
            {
                "family": "effect_ends_on",
                "on": ["has_incapacitated_condition", "speed_is_zero"],
            },
            [
                at(
                    gl,
                    "You lose these benefits if you have the Incapacitated "
                    "condition or if your Speed is 0.",
                )
            ],
        ),
        fact(
            "glossary.hide/stop_hiding",
            {
                "family": "effect_ends_on",
                "on": [
                    "makes_sound_louder_than_whisper",
                    "found_by_enemy",
                    "makes_attack_roll",
                    "casts_spell_with_verbal_component",
                ],
            },
            [at(gl, hide)],
        ),
        fact(
            sw,
            {
                "family": "effect_ends_on",
                "on": ["feature_used_again", "subject_ends_it", "weapon_not_carried"],
            },
            [
                at(cl, "For 10 minutes or until you use this feature again"),
                *(at(cl, c) for c in ends),
            ],
        ),
        fact(
            sw,
            {
                "family": "imbued_weapon",
                "attack_bonus_ability": "charisma",
                "minimum_bonus": 1,
                "alternative_damage_type": "radiant",
                "lasts": {"amount": 10, "unit": "minute", "or_until": None},
            },
            [at(cl, c) for c in imbue],
        ),
    ]


#: Giant Ancestry: option, its damage type, kind and fields, the clause.
GIANT = (
    (
        "Cloud's Jaunt",
        None,
        {"kind": "teleport", "distance_ft": 30},
        "As a Bonus Action, you magically teleport up to 30 feet to an unoccupied "
        "space you can see.",
    ),
    (
        "Fire's Burn",
        "fire",
        {"kind": "hit_extra_damage", "dice": "1d10", "damage_type": "fire"},
        "When you hit a target with an attack roll and deal damage to it, you can "
        "also deal 1d10 Fire damage to that target.",
    ),
    (
        "Frost's Chill",
        "cold",
        {
            "kind": "hit_extra_damage",
            "dice": "1d6",
            "damage_type": "cold",
            "speed_reduction_ft": 10,
            "until": {"until": "start_of_turn", "turn": "next", "turn_of": "subject"},
        },
        "When you hit a target with an attack roll and deal damage to it, you can "
        "also deal 1d6 Cold damage to that target and reduce its Speed by 10 feet "
        "until the start of your next turn.",
    ),
    (
        "Hill's Tumble",
        None,
        {"kind": "hit_prone", "target_max_size": "large"},
        "When you hit a Large or smaller creature with an attack roll and deal "
        "damage to it, you can give that target the Prone condition.",
    ),
    (
        "Stone's Endurance",
        None,
        {
            "kind": "damage_reduction_reaction",
            "dice": "1d12",
            "plus_ability": "constitution",
        },
        "When you take damage, you can take a Reaction to roll 1d12. Add your "
        "Constitution modifier to the number rolled and reduce the damage by that "
        "total.",
    ),
    (
        "Storm's Thunder",
        "thunder",
        {
            "kind": "damaged_retaliation_reaction",
            "distance_ft": 60,
            "dice": "1d8",
            "damage_type": "thunder",
        },
        "When you take damage from a creature within 60 feet of you, you can take "
        "a Reaction to deal 1d8 Thunder damage to that creature.",
    ),
)


def snake(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower().replace("'", "")).strip("_")


def group_h2(co: Source) -> list[dict[str, Any]]:
    """Group H2: Giant Ancestry's choice and its six option-scoped benefits."""
    ga = "character_origins.goliath/giant_ancestry"
    pick = "Choose one of the following benefits"
    out = [
        fact(
            ga,
            {
                "family": "trait_choice",
                "options": [
                    {"option": snake(n), "damage_type": t} for n, t, _, _ in GIANT
                ],
            },
            [at(co, pick)],
            [at(co, f"**{n} (") for n, _, _, _ in GIANT],
        )
    ]
    empty = dict.fromkeys(
        (
            "distance_ft",
            "dice",
            "damage_type",
            "plus_ability",
            "speed_reduction_ft",
            "until",
            "target_max_size",
        )
    )
    for name, _, fields_, clause in GIANT:
        payload = {**empty, **fields_}
        # The cost as printed in the benefit's own clause.
        payload["cost"] = (
            "bonus_action"
            if clause.startswith("As a Bonus Action")
            else "reaction" if "take a Reaction" in clause else None
        )
        if payload["dice"] is not None:
            payload["dice"] = dice(str(payload["dice"]))
        n = co.line(range(len(co.lines)), f"**{name} (")
        assert clause in co.lines[n - 1], name
        out.append(
            fact(
                ga,
                {
                    "family": "ancestry_benefit",
                    "chosen": {"choice": ref(ga), "option": snake(name)},
                    **payload,
                },
                [co.src(n, clause)],
            )
        )
    return out


def group_h3(co: Source) -> list[dict[str, Any]]:
    """Group H3: species activations, Powerful Build's advantage and the
    Halfling's size allowances."""
    ten = {"amount": 10, "unit": "minute", "or_until": None}
    base: dict[str, Any] = {
        "family": "species_activation",
        "from_character_level": None,
        "takes": None,
        "lasts": None,
        "ends_when_subject_chooses": False,
        "ends_on_condition": None,
        "becomes_size": None,
        "requires_space_for_size": False,
        "fly_speed_equal_to_speed": False,
        "strength_check_advantage": False,
        "speed_increase_ft": None,
        "sense": None,
        "sense_range_ft": None,
        "sense_requires_stone": False,
        "temporary_hit_points_proficiency_bonus": False,
    }
    flight = (
        "When you reach character level 5, you can channel draconic magic to give "
        "yourself temporary flight.",
        "As a Bonus Action, you sprout spectral wings on your back that last for 10 "
        "minutes or until you retract the wings (no action required) or have the "
        "Incapacitated condition.",
        "During that time, you have a Fly Speed equal to your Speed.",
    )
    stone = (
        "As a Bonus Action, you gain Tremorsense with a range of 60 feet for 10 "
        "minutes.",
        "You must be on a stone surface or touching a stone surface to use this "
        "Tremorsense.",
        "The stone can be natural or worked.",
    )
    large = (
        "Starting at character level 5, you can change your size to Large as a "
        "Bonus Action if you're in a big enough space.",
        "This transformation lasts for 10 minutes or until you end it (no action "
        "required).",
        "For that duration, you have Advantage on Strength checks, and your Speed "
        "increases by 10 feet.",
    )
    rush = (
        "When you do so, you gain a number of Temporary Hit Points equal to your "
        "Proficiency Bonus."
    )
    return [
        fact(
            "character_origins.dragonborn/draconic_flight",
            {
                **base,
                "from_character_level": 5,
                "lasts": ten,
                "ends_when_subject_chooses": True,
                "ends_on_condition": "incapacitated",
                "fly_speed_equal_to_speed": True,
            },
            [at(co, c) for c in flight],
        ),
        fact(
            "character_origins.dwarf/stonecunning",
            {
                **base,
                "lasts": ten,
                "sense": "tremorsense",
                "sense_range_ft": 60,
                "sense_requires_stone": True,
            },
            [at(co, c) for c in stone],
        ),
        fact(
            "character_origins.goliath/large_form",
            {
                **base,
                "from_character_level": 5,
                "lasts": ten,
                "ends_when_subject_chooses": True,
                "becomes_size": "large",
                "requires_space_for_size": True,
                "strength_check_advantage": True,
                "speed_increase_ft": 10,
            },
            [at(co, c) for c in large],
        ),
        fact(
            "character_origins.orc/adrenaline_rush",
            {
                **base,
                "takes": "glossary.dash",
                "temporary_hit_points_proficiency_bonus": True,
            },
            [at(co, rush)],
        ),
        fact(
            "character_origins.goliath/powerful_build",
            {
                "family": "advantage",
                "roll": {
                    "ability": None,
                    "actor": "subject",
                    "context": "ability_check",
                },
                "state": "advantage",
                "to_end_condition": "grappled",
            },
            [
                at(
                    co,
                    "You have Advantage on any ability check you make to end the "
                    "Grappled condition.",
                )
            ],
        ),
        fact(
            "character_origins.halfling/halfling_nimbleness",
            {
                "family": "size_allowance",
                "allowance": "move_through_space_without_stopping",
                "larger_by_at_least": 1,
            },
            [
                at(
                    co,
                    "You can move through the space of any creature that is a size "
                    "larger than you, but you can't stop in the same space.",
                )
            ],
        ),
        fact(
            "character_origins.halfling/naturally_stealthy",
            {
                "family": "size_allowance",
                "allowance": "hide_obscured_by_creature",
                "larger_by_at_least": 1,
            },
            [
                at(
                    co,
                    "You can take the Hide action even when you are obscured only by "
                    "a creature that is at least one size larger than you.",
                )
            ],
        ),
    ]


def group_h4(cl: Source) -> list[dict[str, Any]]:
    """Group H4: the Monk's Focus options as Bonus Action packages, their free
    modes, and Uncanny Metabolism's healing."""
    mf = "classes.monk.monks_focus"
    focus = ref(f"{mf}/monks_focus")

    def package(takes: list[str], times: int, paid: bool, jump: bool) -> dict[str, Any]:
        return {
            "family": "bonus_action_package",
            "takes": takes,
            "times": times,
            "uses_of": focus if paid else None,
            "uses": 1 if paid else None,
            "jump_distance_doubled": jump,
        }

    def grant(record: str) -> dict[str, Any]:
        return {"family": "bonus_action_grant", "grants": [record], "while_gate": None}

    pd_free = "You can take the Disengage action as a Bonus Action."
    sw_free = "You can take the Dash action as a Bonus Action."
    sw_paid = (
        "Alternatively, you can expend 1 Focus Point to take both the Disengage and "
        "Dash actions as a Bonus Action, and your jump distance is doubled for the "
        "turn."
    )
    sw_n = cl.line(range(len(cl.lines)), sw_paid)
    um = (
        "When you do so, roll your Martial Arts die, and regain a number of Hit "
        "Points equal to your Monk level plus the number rolled."
    )
    return [
        fact(
            f"{mf}/flurry_of_blows",
            package(["glossary.unarmed_strike"], 2, False, False),
            [at(cl, "to make two Unarmed Strikes as a Bonus Action")],
        ),
        fact(f"{mf}/patient_defense", grant("glossary.disengage"), [at(cl, pd_free)]),
        fact(
            f"{mf}/patient_defense",
            package(["glossary.disengage", "glossary.dodge"], 1, True, False),
            [
                at(
                    cl,
                    "expend 1 Focus Point to take both the Disengage and the Dodge "
                    "actions as a Bonus Action.",
                )
            ],
        ),
        fact(f"{mf}/step_of_the_wind", grant("glossary.dash"), [cl.src(sw_n, sw_free)]),
        fact(
            f"{mf}/step_of_the_wind",
            package(["glossary.dash", "glossary.disengage"], 1, True, True),
            [cl.src(sw_n, sw_paid)],
        ),
        fact(
            "classes.monk.uncanny_metabolism/uncanny_metabolism",
            {
                "family": "healing",
                "dice": None,
                "flat_amount": None,
                "restores_all_hit_points": False,
                "plus_class_level": "classes.monk",
                "die_from": ref("classes.monk.martial_arts/martial_arts_die"),
            },
            [at(cl, um)],
        ),
    ]


#: Group H5: each feat component's rule and the clauses it cites.
FEAT_RULES = (
    (
        "feats.alert/initiative_proficiency",
        "initiative_add_proficiency_bonus",
        ("When you roll Initiative, you can add your Proficiency Bonus to the roll.",),
    ),
    (
        "feats.alert/initiative_swap",
        "initiative_swap_with_willing_ally",
        (
            "Immediately after you roll Initiative, you can swap your Initiative "
            "with the Initiative of one willing ally in the same combat.",
            "You can't make this swap if you or the ally has the Incapacitated "
            "condition.",
        ),
    ),
    (
        "feats.savage_attacker/savage_attacker",
        "weapon_damage_dice_twice_once_per_turn",
        (
            "Once per turn when you hit a target with a weapon, you can roll the "
            "weapon's damage dice twice and use either roll against the target.",
        ),
    ),
    (
        "feats.grappler/punch_and_grab",
        "unarmed_strike_damage_and_grapple_once_per_turn",
        (
            "When you hit a creature with an Unarmed Strike as part of the Attack "
            "action on your turn, you can use both the Damage and the Grapple "
            "option.",
            "You can use this benefit only once per turn.",
        ),
    ),
    (
        "feats.grappler/attack_advantage",
        "advantage_against_creature_grappled_by_you",
        ("You have Advantage on attack rolls against a creature Grappled by you.",),
    ),
    (
        "feats.grappler/fast_wrestler",
        "no_extra_movement_moving_grappled_size_or_smaller",
        (
            "You don't have to spend extra movement to move a creature Grappled by "
            "you if the creature is your size or smaller.",
        ),
    ),
)


def group_h5(ft: Source) -> list[dict[str, Any]]:
    """Group H5: Alert, Savage Attacker and Grappler as feat rules."""
    return [
        fact(key, {"family": "feat_rule", "rule": rule}, [at(ft, c) for c in clauses])
        for key, rule, clauses in FEAT_RULES
    ]


def weight(cell: str) -> tuple[dict[str, int] | None, bool, bool]:
    """A Weight cell: (pounds, varies, when full). "—" is no stated weight."""
    if cell == "Varies":
        return None, True, False
    if cell == "—":
        return None, False, False
    m = re.fullmatch(r"(\d+)(?:/(\d+)|(½))? lb\.( \(full\))?", cell)
    assert m, cell
    whole, den = int(m.group(1)), int(m.group(2) or (2 if m.group(3) else 1))
    # "58½" is 117/2; "1/2" is 1/2.
    num = whole * 2 + 1 if m.group(3) else whole
    return {"numerator": num, "denominator": den}, False, bool(m.group(4))


def cost(cell: str) -> dict[str, Any] | None:
    if cell == "Varies":
        return None
    m = re.fullmatch(r"([\d,]+) (GP|SP|CP|PP|EP)", cell)
    assert m, cell
    return {"amount": int(m.group(1).replace(",", "")), "currency": m.group(2).lower()}


def table_cells(s: Source, caption: str) -> list[tuple[int, str]]:
    """Every ``<td>`` cell of the one table under *caption*, (line, text)."""
    i = s.line(range(len(s.lines)), caption)
    cells = []
    while "</table>" not in s.lines[i]:
        if m := re.fullmatch(r"\s*<td>(.*)</td>", s.lines[i]):
            cells.append((i + 1, m.group(1)))
        i += 1
    return cells


def group_h6(eq: Source, present: set[tuple[str, str]]) -> list[dict[str, Any]]:
    """Group H6: item use (Holy Water, Oil, Rope, Torch, Tinderbox, the Hooded
    Lantern's hood, Bell, Book) and the coin and gear catalogues."""
    ag = "equipment.adventuring_gear"
    dex_dc = {"base": 8, "ability": "dexterity", "plus_proficiency_bonus": True}
    replace = "When you take the Attack action, you can replace one of your attacks"
    dex_save = (
        "The target must succeed on a Dexterity saving throw (DC 8 plus your "
        "Dexterity modifier and Proficiency Bonus)"
    )
    hw = (
        "When you take the Attack action, you can replace one of your attacks "
        "with throwing a flask of Holy Water.",
        "Target one creature you can see within 20 feet of yourself.",
        f"{dex_save} or take 2d8 Radiant damage if it is a Fiend or an Undead.",
    )
    see_20 = "Target one creature or object you can see within 20 feet of yourself."
    acid = (
        f"{replace} with throwing a vial of Acid.",
        see_20,
        f"{dex_save} or take 2d6 Acid damage.",
    )
    # "and start burning": starts_burning names the C27 Burning hazard damage.
    alch = (
        f"{replace} with throwing a flask of Alchemist's Fire.",
        see_20,
        f"{dex_save} or take 1d4 Fire damage and start burning "
        '(see "Rules Glossary").',
    )
    oil_n = eq.line(range(len(eq.lines)), "_Dousing a Creature or an Object._")
    oil_1 = (
        "When you take the Attack action, you can replace one of your attacks with "
        "throwing an Oil flask.",
        "Target one creature or object within 20 feet of yourself.",
        f"{dex_save} or be covered in oil.",
        "If the target takes Fire damage before the oil dries (after 1 minute), the "
        "target takes an extra 5 Fire damage from burning oil.",
    )
    space = (
        "You can take the Utilize action to pour an Oil flask on level ground to "
        "cover a 5-foot-square area within 5 feet of yourself.",
        "If lit, the oil burns until the end of the turn 2 rounds from when the oil "
        "was lit (or 12 seconds) and deals 5 Fire damage to any creature that "
        "enters the area or ends its turn there.",
        "A creature can take this damage only once per turn.",
    )
    rope_1 = (
        "As a Utilize action, you can tie a knot with Rope if you succeed on a DC "
        "10 Dexterity (Sleight of Hand) check."
    )
    rope_2 = "The Rope can be burst with a successful DC 20 Strength (Athletics) check."
    bind = (
        "You can bind an unwilling creature with the Rope only if the creature has "
        "the Grappled, Incapacitated, or Restrained condition.",
        "If the creature's legs are bound, the creature has the Restrained "
        "condition until it escapes.",
        "Escaping the Rope requires the creature to make a successful DC 15 "
        "Dexterity (Acrobatics) check as an action.",
    )
    torch = (
        "When you take the Attack action, you can attack with the Torch, using it "
        "as a Simple Melee weapon.",
        "On a hit, the target takes 1 Fire damage.",
    )
    tinder = (
        "Using it to light a Candle, Lamp, Lantern, or Torch—or anything else with "
        "exposed fuel—takes a Bonus Action.",
        "Lighting any other fire takes 1 minute.",
    )
    assert replace in hw[0] and replace in oil_1[0]

    def check(ability: str, skill: str) -> dict[str, Any]:
        return {
            "ability": ability,
            "actor": "subject",
            "context": "ability_check",
            "skill": skill,
        }

    out = [
        fact(
            f"{ag}.holy_water/holy_water",
            {
                "family": "thrown_item_save",
                "objects_too": False,
                "must_see_target": True,
                "range_ft": 20,
                "save_ability": "dexterity",
                "dc": dex_dc,
                "damage": dice("2d8"),
                "damage_type": "radiant",
                "only_creature_types": ["fiend", "undead"],
                "coating": None,
                "starts_burning": None,
            },
            [at(eq, c, "#### Holy Water (25 GP)") for c in hw],
        ),
        *(
            fact(
                f"{ag}.{key}/{key}",
                {
                    "family": "thrown_item_save",
                    "objects_too": True,
                    "must_see_target": True,
                    "range_ft": 20,
                    "save_ability": "dexterity",
                    "dc": dex_dc,
                    "damage": dice(die),
                    "damage_type": kind,
                    "only_creature_types": [],
                    "coating": None,
                    "starts_burning": burns,
                },
                [at(eq, c, heading) for c in clauses],
            )
            for key, die, kind, heading, clauses, burns in (
                ("acid", "2d6", "acid", "#### Acid (25 GP)", acid, None),
                (
                    "alchemists_fire",
                    "1d4",
                    "fire",
                    "#### Alchemist's Fire (50 GP)",
                    alch,
                    ref("glossary.burning/burning_damage"),
                ),
            )
        ),
        fact(
            f"{ag}/oil",
            {
                "family": "thrown_item_save",
                "objects_too": True,
                "must_see_target": False,
                "range_ft": 20,
                "save_ability": "dexterity",
                "dc": dex_dc,
                "damage": None,
                "damage_type": None,
                "only_creature_types": [],
                "coating": {"extra_fire_damage": 5, "dries_after_minutes": 1},
                "starts_burning": None,
            },
            [eq.src(oil_n, c) for c in oil_1],
        ),
        fact(
            f"{ag}/oil",
            {
                "family": "burning_area",
                "action": "glossary.utilize",
                "square_ft": 5,
                "within_ft": 5,
                "burns_rounds": 2,
                "damage": 5,
                "damage_type": "fire",
                "once_per_turn": True,
            },
            [at(eq, c) for c in space],
        ),
        fact(
            f"{ag}/oil",
            {
                "family": "fuel_duration",
                "burns_hours": 6,
                "in_any_of": [
                    ref(f"{ag}/lamp"),
                    ref(f"{ag}.lantern_bullseye/lantern_bullseye"),
                    ref(f"{ag}/lantern_hooded"),
                ],
                "cumulative": True,
                "extinguish_action": "glossary.utilize",
            },
            [
                at(
                    eq,
                    "Once lit, a flask of Oil burns for 6 hours in a Lamp or Lantern.",
                ),
                at(
                    eq,
                    "That duration doesn't need to be consecutive; you can extinguish "
                    "the burning Oil (as a Utilize action) and rekindle it again until "
                    "it has burned for a total of 6 hours.",
                ),
            ],
        ),
        fact(
            f"{ag}.rope/rope",
            {
                "family": "item_check",
                "use": "tie_knot",
                "action": "glossary.utilize",
                "check": check("dexterity", "sleight_of_hand"),
                "dc": 10,
            },
            [at(eq, rope_1)],
        ),
        fact(
            f"{ag}.rope/rope",
            {
                "family": "item_check",
                "use": "burst",
                "action": None,
                "check": check("strength", "athletics"),
                "dc": 20,
            },
            [at(eq, rope_2)],
        ),
        fact(
            f"{ag}.rope/rope",
            {
                "family": "binding",
                "target_must_have_any_of": ["grappled", "incapacitated", "restrained"],
                "legs_bound_condition": "restrained",
                "escape_cost": "action",
                "escape_check": check("dexterity", "acrobatics"),
                "escape_dc": 15,
            },
            [at(eq, c, "#### Rope (1 GP)") for c in bind],
        ),
        fact(
            f"{ag}.torch/torch",
            {
                "family": "item_weapon_use",
                "category": "simple",
                "range_class": "melee",
                "on_hit_damage": 1,
                "damage_type": "fire",
            },
            [at(eq, c) for c in torch],
        ),
        fact(
            f"{ag}/tinderbox",
            {
                "family": "kindling",
                "exposed_fuel_cost": "bonus_action",
                "other_fire_minutes": 1,
            },
            [at(eq, c) for c in tinder],
        ),
        fact(
            f"{ag}/lantern_hooded",
            {"family": "light_mode", "cost": "bonus_action", "dim_radius_ft": 5},
            [
                at(
                    eq,
                    "As a Bonus Action, you can lower the hood, reducing the light to "
                    "Dim Light in a 5-foot radius, or raise it again.",
                )
            ],
        ),
        fact(
            f"{ag}.bell/bell",
            {"family": "sound", "action": "glossary.utilize", "heard_within_ft": 60},
            [
                at(
                    eq,
                    "When rung as a Utilize action, a Bell produces a sound that can be "
                    "heard up to 60 feet away.",
                )
            ],
        ),
        fact(
            f"{ag}.book/book",
            {
                "family": "item_check_bonus",
                "ability": "intelligence",
                "skills": ["arcana", "history", "nature", "religion"],
                "bonus": 5,
            },
            [
                at(
                    eq,
                    "If you consult an accurate nonfiction Book about its topic, you "
                    "gain a +5 bonus to Intelligence (Arcana, History, Nature, or "
                    "Religion) checks you make about that topic.",
                )
            ],
        ),
    ]
    # Coins.
    coin_cells = table_cells(eq, "**Coin Values**")
    pairs = [(coin_cells[k], coin_cells[k + 1]) for k in range(0, len(coin_cells), 2)]
    rows = []
    for (_, name), (_, value) in pairs:
        m = re.fullmatch(r".* \((CP|SP|EP|GP|PP)\)", name)
        num, _, den = value.partition("/")
        assert m, name
        rows.append(
            {
                "coin": m.group(1).lower(),
                "value_gp": {"numerator": int(num), "denominator": int(den or 1)},
            }
        )
    out.append(
        fact(
            "equipment.coins/coin_values",
            {"family": "coin_values", "rows": rows},
            [
                at(
                    eq,
                    "The Coin Values table lists coins and how much they're worth "
                    "relative to the Gold Piece, which is the game's main coin.",
                ),
                at(eq, "For example, 100 Copper Pieces are worth 1 Gold Piece."),
            ],
            [eq.src(n, c) for n, c in coin_cells],
        )
    )
    out.append(
        fact(
            "equipment.coins/coin_weight",
            {"family": "coin_weight", "coins_per_pound": 50},
            [
                at(
                    eq,
                    "A coin weighs about a third of an ounce, so fifty coins weigh a "
                    "pound.",
                )
            ],
        )
    )
    # The Adventuring Gear table: Item, Weight, Cost.
    gear = table_cells(eq, "**Adventuring Gear**")
    assert len(gear) % 3 == 0
    catalogue = []
    for k in range(0, len(gear), 3):
        item, w, c = (gear[k + j][1] for j in range(3))
        key = snake(item)
        component = next(
            (
                {"record_key": r, "component_key": key}
                for r in (f"{ag}.{key}", ag)
                if (r, key) in present
            ),
            None,
        )
        lb, varies, full = weight(w)
        price = cost(c)
        catalogue.append(
            {
                "item": item,
                "variant": None,
                "amount": None,
                "component": component,
                "weight_lb": lb,
                "weight_varies": varies,
                "weight_when_full": full,
                "cost": price,
                "cost_varies": price is None,
            }
        )
    out.append(
        fact(
            f"{ag}/adventuring_gear_table",
            {"family": "gear_catalogue", "rows": catalogue},
            [
                at(
                    eq,
                    "The Adventuring Gear table in this section includes gear that "
                    "adventurers often find useful.",
                )
            ],
            [eq.src(n, c) for n, c in gear],
        )
    )
    return out


IMPROVISED: tuple[tuple[str, str, str, dict[str, object]], ...] = (
    (
        "improvised_weapons",
        "misused_weapon_counts_as_improvised",
        "if you use a Ranged weapon to make a melee attack or throw a Melee weapon "
        "that lacks the Thrown property, the weapon counts as an improvised weapon.",
        {},
    ),
    (
        "proficiency",
        "no_proficiency_bonus",
        "Don't add your Proficiency Bonus to attack rolls with an improvised weapon.",
        {},
    ),
    (
        "damage",
        "damage_of_gm_chosen_type",
        "On a hit, the weapon deals 1d4 damage of a type the GM thinks is "
        "appropriate for the object.",
        {"damage": dice("1d4")},
    ),
    (
        "range",
        "thrown_range",
        "If you throw the weapon, it has a normal range of 20 feet and a long range "
        "of 60 feet.",
        {"normal_range_ft": 20, "long_range_ft": 60},
    ),
)
LANGUAGE_TABLES = [
    ref("character_creation.create_your_character/standard_languages"),
    ref("character_creation.create_your_character/rare_languages"),
]


def group_h7(
    cl: Source, gl: Source, cc: Source, sp: Source, base: Path
) -> list[dict[str, Any]]:
    """Group H7: Frenzy, the Paladin's Channel Divinity DC, the Search and Study
    checks, improvised weapons and the two class language grants."""
    frenzy = (
        "If you use Reckless Attack while your Rage is active, you deal extra damage "
        "to the first target you hit on your turn with a Strength-based attack.",
        "To determine the extra damage, roll a number of d6s equal to your Rage "
        "Damage bonus, and add them together.",
        "The damage has the same type as the weapon or Unarmed Strike used for the "
        "attack.",
    )
    oath = (
        "If a Channel Divinity effect requires a saving throw, the DC equals the "
        "spell save DC from this class's Spellcasting feature."
    )
    # The spell save DC is the printed formula with the Paladin's accepted
    # spellcasting ability (C27: classes.paladin.spellcasting, Charisma).
    sp.line(
        range(len(sp.lines)),
        "**Spell save DC** = 8 + your spellcasting ability modifier + your "
        "Proficiency Bonus",
    )
    comps = json.loads(base.read_text(encoding="utf-8"))["representation"]["components"]
    (ability,) = [
        f["ability"]
        for c in comps
        if (c["record_key"], c["semantic_key"])
        == ("classes.paladin.spellcasting", "spellcasting_ability")
        for f in c["facts"]
    ]
    cant = (
        "You know Thieves' Cant and one other language of your choice, which you "
        'choose from the language tables in "Character Creation."'
    )
    # Each fixed language is a cell of the Rare Languages table.
    assert any(ln.strip() == "<td>Thieves' Cant</td>" for ln in cc.lines)
    checks = (
        (
            "glossary.search/search_check",
            "wisdom",
            "#### Search [Action]",
            "When you take the Search action, you make a Wisdom check to discern "
            "something that isn't obvious.",
        ),
        (
            "glossary.study/study_check",
            "intelligence",
            "#### Study [Action]",
            "When you take the Study action, you make an Intelligence check to study "
            "your memory, a book, a clue, or another source of knowledge and call to "
            "mind an important piece of information about it.",
        ),
    )
    return [
        fact(
            "classes.barbarian.path_of_the_berserker.frenzy/frenzy",
            {
                "family": "bonus_dice_damage",
                "die": "d6",
                "count_of": ref("classes.barbarian.rage/rage_damage"),
                "while_active": "classes.barbarian.rage",
                "after_using": "classes.barbarian.reckless_attack",
                "first_target_hit_on_turn": True,
                "attack_ability": "strength",
                "damage_type_of_attack": True,
            },
            [at(cl, c, "#### Level 3: Frenzy") for c in frenzy],
        ),
        # :5599 sits in the Breaking Your Oath blockquote, but C27 binds its
        # sentence (span 1fa2affa, [554,679)) to channel_divinity; see
        # source_corrections.json.
        fact(
            "classes.paladin.channel_divinity/channel_divinity",
            {
                "family": "feature_save_dc",
                "dc": {
                    "base": 8,
                    "ability": ability,
                    "plus_proficiency_bonus": True,
                },
            },
            [at(cl, oath, "#### Level 3: Channel Divinity")],
        ),
        *(
            fact(
                key,
                {
                    "family": "ability_check",
                    "ability": ab,
                    "context": "ability_check",
                    "dc_kind": "gamemaster_set",
                    "dc_value": None,
                },
                [at(gl, clause, heading)],
            )
            for key, ab, heading, clause in checks
        ),
        *(
            fact(
                f"glossary.improvised_weapons/{comp}",
                {
                    "family": "improvised_weapon",
                    "rule": rule,
                    "damage": None,
                    "normal_range_ft": None,
                    "long_range_ft": None,
                    **extra,
                },
                [at(gl, clause, "#### Improvised Weapons")],
            )
            for comp, rule, clause, extra in IMPROVISED
        ),
        fact(
            "classes.ranger.deft_explorer/languages",
            {
                "family": "language_grant",
                "known": [],
                "choose": 2,
                "from_tables": LANGUAGE_TABLES,
            },
            [
                at(
                    cl,
                    "You know two languages of your choice from the language tables "
                    'in "Character Creation."',
                    "#### Level 2: Deft Explorer",
                )
            ],
        ),
        fact(
            "classes.rogue.thieves_cant/thieves_cant",
            {
                "family": "language_grant",
                "known": ["Thieves' Cant"],
                "choose": 1,
                "from_tables": LANGUAGE_TABLES,
            },
            [at(cl, cant, "#### Level 1: Thieves' Cant")],
        ),
    ]


def group_h8(cl: Source, gl: Source, co: Source, eq: Source) -> list[dict[str, Any]]:
    """Group H8: the active species' Bonus Action costs, Hunter's Prey and its
    options, Cunning Strike's die-cost rule and Poisoner's Kit, Fast Hands,
    Help's chosen proficiency and the Potion's reach."""
    hp = "classes.ranger.hunter.hunters_prey"
    cs = "classes.rogue.cunning_strike"
    fh = "classes.rogue.thief.fast_hands"
    prey = "#### Level 3: Hunter's Prey"
    strike = "#### Level 5: Cunning Strike"
    hands = "#### Level 3: Fast Hands"
    bonus = {"family": "action_economy", "cost": "bonus_action"}
    costs = (
        (
            "character_origins.dragonborn/draconic_flight",
            "As a Bonus Action, you sprout spectral wings on your back that last for "
            "10 minutes or until you retract the wings (no action required) or have "
            "the Incapacitated condition.",
        ),
        (
            "character_origins.dwarf/stonecunning",
            "As a Bonus Action, you gain Tremorsense with a range of 60 feet for 10 "
            "minutes.",
        ),
        (
            "character_origins.goliath/large_form",
            "Starting at character level 5, you can change your size to Large as a "
            "Bonus Action if you're in a big enough space.",
        ),
    )
    return [
        *(fact(key, dict(bonus), [at(co, clause)]) for key, clause in costs),
        fact(
            f"{hp}/hunters_prey",
            {
                "family": "feature_option_selection",
                "options": ["colossus_slayer", "horde_breaker"],
                "replace_on_finishing": ["short_rest", "long_rest"],
            },
            [
                at(
                    cl,
                    "You gain one of the following feature options of your choice.",
                    prey,
                ),
                at(
                    cl,
                    "Whenever you finish a Short or Long Rest, you can replace the "
                    "chosen option with the other one.",
                    prey,
                ),
            ],
        ),
        fact(
            f"{hp}/colossus_slayer",
            {
                "family": "weapon_hit_extra_damage",
                "dice": dice("1d8"),
                "target_missing_hit_points": True,
                "once_per_turn": True,
            },
            [
                at(
                    cl,
                    "When you hit a creature with a weapon, the weapon deals an extra "
                    "1d8 damage to the target if it's missing any of its Hit Points.",
                    prey,
                ),
                at(cl, "You can deal this extra damage only once per turn.", prey),
            ],
        ),
        fact(
            f"{hp}/horde_breaker",
            {
                "family": "follow_up_attack",
                "within_ft_of_original_target": 5,
                "once_on_each_own_turn": True,
                "same_weapon": True,
                "within_weapon_range": True,
                "target_not_attacked_this_turn": True,
            },
            [
                at(
                    cl,
                    "Once on each of your turns when you make an attack with a "
                    "weapon, you can make another attack with the same weapon "
                    "against a different creature that is within 5 feet of the "
                    "original target, that is within the weapon's range, and that "
                    "you haven't attacked this turn.",
                    prey,
                )
            ],
        ),
        fact(
            f"{cs}/cunning_strike",
            {
                "family": "die_cost_rule",
                "forgone_from": ref("classes.rogue.sneak_attack/sneak_attack"),
                "removed_before_rolling": True,
                "effect_after_damage_dealt": True,
            },
            [
                at(
                    cl,
                    "Each effect has a die cost, which is the number of Sneak Attack "
                    "damage dice you must forgo to add the effect.",
                    strike,
                ),
                at(
                    cl,
                    "You remove the die before rolling, and the effect occurs "
                    "immediately after the attack's damage is dealt.",
                    strike,
                ),
            ],
        ),
        fact(
            f"{cs}/poison_cost_1d6",
            {
                "family": "item_possession_requirement",
                "item": ref("equipment.tools.poisoners_kit/poisoners_kit"),
            },
            [
                at(
                    cl,
                    "To use this effect, you must have a Poisoner's Kit on your "
                    "person.",
                    strike,
                )
            ],
        ),
        fact(
            f"{fh}/fast_hands",
            dict(bonus),
            [at(cl, "As a Bonus Action, you can do one of the following.", hands)],
        ),
        fact(
            f"{fh}/fast_hands",
            {
                "family": "effect_option_choice",
                "options": ["sleight_of_hand", "use_an_object"],
            },
            [at(cl, "As a Bonus Action, you can do one of the following.", hands)],
        ),
        fact(
            f"{fh}/sleight_of_hand",
            {
                "family": "skill_check_use",
                "ability": "dexterity",
                "skill": "sleight_of_hand",
                "uses": ["pick_a_lock", "disarm_a_trap", "pick_a_pocket"],
                "tool": ref("equipment.tools.thieves_tools/thieves_tools"),
            },
            [
                at(
                    cl,
                    "Make a Dexterity (Sleight of Hand) check to pick a lock or "
                    "disarm a trap with Thieves' Tools or to pick a pocket.",
                    hands,
                )
            ],
        ),
        fact(
            "equipment.adventuring_gear.potion_of_healing/potion_of_healing",
            {"family": "item_administer", "within_ft": 5},
            [
                at(
                    eq,
                    "As a Bonus Action, you can drink it or administer it to another "
                    "creature within 5 feet of yourself.",
                    "#### Potion of Healing (50 GP)",
                )
            ],
        ),
    ]


def carry_cell(cell: str) -> dict[str, int]:
    """'Str. × 7.5 lb.' as pounds per Strength point, exact."""
    m = re.fullmatch(r"Str\. × (\d+)(?:\.(5))? lb\.", cell)
    assert m, cell
    whole = int(m.group(1))
    if m.group(2):
        return {"numerator": whole * 2 + 1, "denominator": 2}
    return {"numerator": whole, "denominator": 1}


def group_h9(co: Source, gl: Source) -> list[dict[str, Any]]:
    """Group H9 (paragraph sweep after H8): Stonecunning's uses, the Carrying
    Capacity table and Powerful Build's size for it."""
    cells = table_cells(gl, "**Carrying Capacity**")
    assert len(cells) == 15, cells
    size_of = {
        "Tiny": ["tiny"],
        "Small/Medium": ["small", "medium"],
        "Large": ["large"],
        "Huge": ["huge"],
        "Gargantuan": ["gargantuan"],
    }
    rows = [
        {
            "sizes": size_of[cells[i][1]],
            "carry_lb_per_strength": carry_cell(cells[i + 1][1]),
            "drag_lb_per_strength": carry_cell(cells[i + 2][1]),
        }
        for i in range(0, 15, 3)
    ]
    cap = "#### Carrying Capacity"
    return [
        fact(
            "character_origins.dwarf/stonecunning",
            {
                "family": "uses_by_proficiency_bonus",
                "regained_on_finishing": ["long_rest"],
            },
            [
                at(
                    co,
                    "You can use this Bonus Action a number of times equal to your "
                    "Proficiency Bonus, and you regain all expended uses when you "
                    "finish a Long Rest.",
                )
            ],
        ),
        fact(
            "glossary.carrying_capacity/carrying_capacity",
            {"family": "carrying_capacity", "rows": rows},
            [
                at(
                    gl,
                    "Your size and Strength score determine the maximum weight in "
                    "pounds that you can carry, as shown in the Carrying Capacity "
                    "table.",
                    cap,
                ),
                at(
                    gl,
                    "The table also shows the maximum weight you can drag, lift, or "
                    "push.",
                    cap,
                ),
            ],
            [gl.src(n, c) for n, c in cells],
        ),
        fact(
            "glossary.carrying_capacity/dragging_lifting_pushing",
            {"family": "over_carry_speed_limit", "speed_max_ft": 5},
            [
                at(
                    gl,
                    "While dragging, lifting, or pushing weight in excess of "
                    "the maximum weight you can carry, your Speed can be no "
                    "more than 5 feet.",
                    cap,
                )
            ],
        ),
        fact(
            "character_origins.goliath/powerful_build",
            {"family": "carrying_size_bonus", "sizes_larger": 1},
            [
                at(
                    co,
                    "You also count as one size larger when determining your carrying "
                    "capacity.",
                )
            ],
        ),
    ]


#: Pack contents as printed -> the Adventuring Gear table item each names.
PACK_ITEMS = {
    "Ball Bearings": "Ball Bearings",
    "Candles": "Candle",
    "Hooded Lantern": "Lantern, Hooded",
    "Bullseye Lantern": "Lantern, Bullseye",
    "flasks of Oil": "Oil",
    "days of Rations": "Rations",
    "Torches": "Torch",
    "Fine Clothes": "Clothes, Fine",
    "Ink Pens": "Ink Pen",
    "Map or Scroll Cases": "Case, Map or Scroll",
    "sheets of Paper": "Paper",
    "sheets of Parchment": "Parchment",
    "Costumes": "Costume",
}
PACKS = (
    "Burglar",
    "Diplomat",
    "Dungeoneer",
    "Entertainer",
    "Explorer",
    "Priest",
    "Scholar",
)


def group_h10(
    eq: Source, co: Source, present: set[tuple[str, str]]
) -> list[dict[str, Any]]:
    """Group H10 (Codex 30 Dec and the gear lane): the Weapons, Armor and
    Tools prices, pack contents, armor don/doff times, the Net, and Breath
    Weapon's printed magical label."""
    out: list[dict[str, Any]] = []

    def component(record: str, name: str) -> dict[str, str] | None:
        key = snake(name)
        return next(
            (
                {"record_key": r, "component_key": key}
                for r in (f"{record}.{key}", record)
                if (r, key) in present
            ),
            None,
        )

    def row(
        item: str,
        comp: dict[str, str] | None,
        w: str,
        c: str,
        variant: str | None,
        amount: int | None = None,
    ) -> dict[str, Any]:
        lb, varies, full = weight(w)
        price = cost(c)
        return {
            "item": item,
            "variant": variant,
            "amount": amount,
            "component": comp,
            "weight_lb": lb,
            "weight_varies": varies,
            "weight_when_full": full,
            "cost": price,
            "cost_varies": price is None,
        }

    # Weapons and Armor tables: six cells a row, weight and cost last.
    for caption, record, clause in (
        (
            "**Weapons**",
            "equipment.weapons",
            "The table lists the cost and weight of each weapon, as well as the "
            "following details:",
        ),
        (
            "**Armor**",
            "equipment.armor",
            "The table includes the cost and weight of armor, as well as the "
            "following details:",
        ),
    ):
        cells = table_cells(eq, caption)
        assert len(cells) % 6 == 0, caption
        rows = []
        for k in range(0, len(cells), 6):
            item, w, c = cells[k][1], cells[k + 4][1], cells[k + 5][1]
            comp = component(record, item)
            assert comp is not None, item
            rows.append(row(item, comp, w, c, None))
        key = "weapons_table" if record.endswith("weapons") else "armor_table"
        out.append(
            fact(
                f"{record}/{key}",
                {"family": "gear_catalogue", "rows": rows},
                [at(eq, clause)],
                [eq.src(n, c) for n, c in cells],
            )
        )
    # Tools: each entry's bold "Name (Cost)" line and its Weight; variants.
    tools = eq.section("## Tools")
    rows = []
    table: list[dict[str, Any]] = []
    for n in tools:
        m = re.fullmatch(r"\*\*(.+) \((.+)\)\*\*", eq.lines[n])
        if not m:
            continue
        name, c = m.groups()
        wl = next(i for i in range(n + 1, n + 4) if "**Weight:**" in eq.lines[i])
        w = eq.lines[wl].split("**Weight:** ")[1]
        comp = component("equipment.tools", name)
        assert comp is not None, name
        rows.append(row(name, comp, w, c, None))
        table += [eq.src(n + 1, eq.lines[n]), eq.src(wl + 1, eq.lines[wl])]
        vl = next(
            (i for i in range(wl, wl + 3) if "**Variants:**" in eq.lines[i]), None
        )
        if vl is None:
            continue
        table.append(eq.src(vl + 1, eq.lines[vl]))
        for v, vc, vw in re.findall(
            r"([\w -]+?) \(([\d,]+ [GSC]P)(?:, ([^)]+))?\)",
            eq.lines[vl].split("**Variants:** ")[1],
        ):
            variant = snake(v)
            rows.append(row(name, comp, vw or "—", vc, variant))
    assert len([r for r in rows if r["variant"]]) == 14, rows
    out.append(
        fact(
            "equipment.tools/tools",
            {"family": "gear_catalogue", "rows": rows},
            [
                at(
                    eq,
                    "A tool's description includes the tool's cost and weight, as "
                    "well as the following entries:",
                )
            ],
            table,
        )
    )
    ag = "equipment.adventuring_gear"
    # The Ammunition table: Type, Amount, Storage, Weight, Cost. Storage is
    # the container usually used; it is bought separately and not typed.
    cells = table_cells(eq, "**Ammunition**")
    assert len(cells) % 5 == 0
    ammo = []
    for k in range(0, len(cells), 5):
        item, amount, _, w, c = (cells[k + j][1] for j in range(5))
        comp = component(ag, item)
        assert comp is not None, item
        ammo.append(row(item, comp, w, c, None, int(amount)))
    out.append(
        fact(
            f"{ag}/ammunition",
            {"family": "gear_catalogue", "rows": ammo},
            [
                at(
                    eq,
                    "The Ammunition table lists the different types and the amount "
                    "you get when you buy them.",
                )
            ],
            [eq.src(n, c) for n, c in cells],
        )
    )
    # Map: the Book's shape (an accurate Map is the GameMaster's answer).
    out.append(
        fact(
            f"{ag}.map/map",
            {
                "family": "item_check_bonus",
                "ability": "wisdom",
                "skills": ["survival"],
                "bonus": 5,
            },
            [
                at(
                    eq,
                    "If you consult an accurate Map, you gain a +5 bonus to Wisdom "
                    "(Survival) checks you make to find your way in the place "
                    "represented on it.",
                )
            ],
        )
    )
    # Pack contents.
    for pack in PACKS:
        n = eq.line(range(len(eq.lines)), f"{pack}'s Pack contains the following")
        text = eq.lines[n - 1]
        listed = text.split("the following items: ")[1].rstrip(".")
        contents = []
        for part in re.split(r", (?:and )?", listed):
            m = re.fullmatch(r"(\d+ )?(.+)", part)
            assert m, part
            name = PACK_ITEMS.get(m.group(2), m.group(2))
            comp = component(ag, name)
            assert comp is not None, (pack, part)
            contents.append({"component": comp, "quantity": int(m.group(1) or 1)})
        own = component(ag, f"{pack}'s Pack")
        assert own is not None, pack
        out.append(
            fact(
                f"{own['record_key']}/{own['component_key']}",
                {"family": "pack_contents", "contents": contents},
                [eq.src(n, text)],
            )
        )
    # Armor don and doff (the Armor table's category rows).
    times = (
        ("light", "Light Armor (1 Minute to Don or Doff)", 1, 1),
        ("medium", "Medium Armor (5 Minutes to Don and 1 Minute to Doff)", 5, 1),
        ("heavy", "Heavy Armor (10 Minutes to Don and 5 Minutes to Doff)", 10, 5),
    )
    shield = "Shield (Utilize Action to Don or Doff)"
    out.append(
        fact(
            "equipment.armor.category/category",
            {
                "family": "armor_don_doff",
                "rows": [
                    {"category": c, "don_minutes": d, "doff_minutes": f}
                    for c, _, d, f in times
                ],
                "shield_action": "glossary.utilize",
            },
            [
                at(
                    eq,
                    "The category determines how long it takes to don or doff the "
                    "armor (as shown in the table).",
                )
            ],
            [at(eq, t) for _, t, _, _ in times] + [at(eq, shield)],
        )
    )
    # Net.
    net = (
        "When you take the Attack action, you can replace one of your attacks with "
        "throwing a Net.",
        "Target a creature you can see within 15 feet of yourself.",
        "The target must succeed on a Dexterity saving throw (DC 8 plus your "
        "Dexterity modifier and Proficiency Bonus) or have the Restrained condition "
        "until it escapes.",
        "The target succeeds automatically if it is Huge or larger.",
        "To escape, the target or a creature within 5 feet of it must take an action "
        "to make a DC 10 Strength (Athletics) check, freeing the Restrained creature "
        "on a success.",
        "Destroying the Net (AC 10; 5 HP; Immunity to Bludgeoning, Poison, and "
        "Psychic damage) also frees the target, ending the effect.",
    )
    out.append(
        fact(
            f"{ag}.net/net",
            {
                "family": "thrown_restraint",
                "must_see_target": True,
                "range_ft": 15,
                "save_ability": "dexterity",
                "dc": {
                    "base": 8,
                    "ability": "dexterity",
                    "plus_proficiency_bonus": True,
                },
                "condition": "restrained",
                "auto_success_min_size": "huge",
                "escape_cost": "action",
                "escape_helper_within_ft": 5,
                "escape_check": {
                    "ability": "strength",
                    "actor": "subject",
                    "context": "ability_check",
                    "skill": "athletics",
                },
                "escape_dc": 10,
                "object_ac": 10,
                "object_hit_points": 5,
                "object_immunities": ["bludgeoning", "poison", "psychic"],
            },
            [at(eq, c, "#### Net (1 GP)") for c in net],
        )
    )
    # Breath Weapon: "an exhalation of magical energy" (rules-glossary.md:1062:
    # a phenomenon a rule labels magical is magical). Not inferred elsewhere.
    breath = (
        "When you take the Attack action on your turn, you can replace one of your "
        "attacks with an exhalation of magical energy in either a 15-foot Cone or a "
        "30-foot Line that is 5 feet wide (choose the shape each time)."
    )
    out.append(
        fact(
            "character_origins.dragonborn/breath_weapon",
            {"family": "magical_effect", "of_family": "area_save_attack"},
            [at(co, breath, "#### Dragonborn")],
        )
    )
    return out


def group_h12(eq: Source) -> list[dict[str, Any]]:
    """Group H12: the reachable adventuring-gear rules left open at inc11
    (gear_rule), and the Bullseye Lantern's Cone (light_emission)."""
    ag = "equipment.adventuring_gear"
    utilize = {"cost": "action", "action": "glossary.utilize"}
    # Every field is printed; a rule states only its own (the schema checks).
    unset: dict[str, Any] = {
        **dict.fromkeys(
            [
                "cost",
                "action",
                "condition",
                "lasts",
                "weapons",
                "ammunition",
                "dice",
                "damage_type",
                "holds_item",
                "count",
                "within_ft",
                "max_fall_ft",
                "max_move_ft",
                "undo_cost",
                "check",
                "dc",
                "requires_item",
                "lift_multiplier",
            ]
        ),
        "ends_when_damage_dealt": False,
        "capacity_alternatives": False,
        "on_damage_types": [],
        "capacity": [],
        "for_rules": [],
    }

    def rule(item: str, name: str, clause: str, **more: Any) -> dict[str, Any]:
        return fact(
            f"{ag}.{item}/{item}",
            {"family": "gear_rule", "rule": name, **unset, **more},
            [at(eq, clause)],
        )

    def cap(*parts: tuple[int, int, str]) -> list[dict[str, Any]]:
        return [{"amount": a, "per": p, "unit": u} for a, p, u in parts]

    def check(ability: str, skill: str) -> dict[str, Any]:
        return {
            "actor": "subject",
            "context": "ability_check",
            "ability": ability,
            "skill": skill,
        }

    def hours(n: int, unit: str) -> dict[str, Any]:
        return {"amount": n, "unit": unit, "or_until": None}

    containers = (
        (
            "backpack",
            "A Backpack holds up to 30 pounds within 1 cubic foot.",
            cap((30, 1, "pound"), (1, 1, "cubic_foot")),
            False,
        ),
        (
            "barrel",
            "A Barrel holds up to 40 gallons of liquid or up to 4 cubic feet of dry goods.",
            cap((4, 1, "cubic_foot"), (40, 1, "gallon")),
            True,
        ),
        (
            "basket",
            "A Basket holds up to 40 pounds within 2 cubic feet.",
            cap((40, 1, "pound"), (2, 1, "cubic_foot")),
            False,
        ),
        (
            "bottle_glass",
            "A Glass Bottle holds up to 1½ pints.",
            cap((3, 2, "pint")),
            False,
        ),
        ("jug", "A Jug holds up to 1 gallon.", cap((1, 1, "gallon")), False),
        (
            "pouch",
            "A Pouch holds up to 6 pounds within one-fifth of a cubic foot.",
            cap((6, 1, "pound"), (1, 5, "cubic_foot")),
            False,
        ),
        (
            "sack",
            "A Sack holds up to 30 pounds within 1 cubic foot.",
            cap((30, 1, "pound"), (1, 1, "cubic_foot")),
            False,
        ),
    )
    out = [
        rule(
            item,
            "container_capacity",
            clause,
            capacity=c,
            **({"capacity_alternatives": True} if alt else {}),
        )
        for item, clause, c, alt in containers
    ]
    out += [
        rule(
            "antitoxin",
            "drink_for_condition_save_advantage",
            "As a Bonus Action, you can drink a vial of Antitoxin to gain Advantage on "
            "saving throws to avoid or end the Poisoned condition for 1 hour.",
            cost="bonus_action",
            condition="poisoned",
            lasts=hours(1, "hour"),
        ),
        rule(
            "poison_basic",
            "coat_weapon_or_ammunition",
            "As a Bonus Action, you can use a vial of Basic Poison to coat one weapon or "
            "up to three pieces of ammunition.",
            cost="bonus_action",
            weapons=1,
            ammunition=3,
        ),
        rule(
            "poison_basic",
            "coated_hit_extra_damage",
            "A creature that takes Piercing or Slashing damage from the poisoned weapon "
            "or ammunition takes an extra 1d4 Poison damage.",
            dice=dice("1d4"),
            damage_type="poison",
            on_damage_types=["piercing", "slashing"],
        ),
        rule(
            "poison_basic",
            "coating_potency",
            "Once applied, the poison retains potency for 1 minute or until its damage "
            "is dealt, whichever comes first.",
            lasts=hours(1, "minute"),
            ends_when_damage_dealt=True,
        ),
        rule(
            "costume",
            "worn_impersonation_advantage",
            "While wearing a Costume, you have Advantage on any ability check you make "
            "to impersonate the person or type of person it represents.",
        ),
        rule(
            "quiver",
            "holds_items",
            "A Quiver holds up to 20 Arrows.",
            holds_item=ref(f"{ag}.arrows/arrows"),
            count=20,
        ),
        rule(
            "climbers_kit",
            "anchor",
            "As a Utilize action, you can use the Climber's Kit to anchor yourself; when "
            "you do, you can't fall more than 25 feet from the anchor point, and you "
            "can't move more than 25 feet from there without undoing the anchor as a "
            "Bonus Action.",
            **utilize,
            max_fall_ft=25,
            max_move_ft=25,
            undo_cost="bonus_action",
        ),
        rule(
            "grappling_hook",
            "throw_hook_to_catch",
            "As a Utilize action, you can throw the Grappling Hook at a railing, a ledge, "
            "or another catch within 50 feet of yourself, and the hook catches on if you "
            "succeed on a DC 13 Dexterity (Acrobatics) check.",
            **utilize,
            within_ft=50,
            check=check("dexterity", "acrobatics"),
            dc=13,
        ),
        rule(
            "grappling_hook",
            "climb_tied_rope",
            "If you tied a Rope to the hook, you can then climb it.",
            requires_item=ref(f"{ag}.rope/rope"),
        ),
        rule(
            "pole",
            "touch_at_reach",
            "You can use it to touch something up to 10 feet away.",
            within_ft=10,
        ),
        rule(
            "pole",
            "vault_jump_advantage",
            "If you must make a Strength (Athletics) check as part of a High or Long "
            "Jump, you can use the Pole to vault, giving yourself Advantage on the check.",
            check=check("strength", "athletics"),
            for_rules=["glossary.high_jump", "glossary.long_jump"],
        ),
        rule(
            "spikes_iron",
            "sold_in_bundles",
            "Iron Spikes come in bundles of ten.",
            count=10,
        ),
        rule(
            "spikes_iron",
            "hammer_spike",
            "As a Utilize action, you can use a blunt object, such as a Light Hammer, to "
            "hammer a spike into wood, earth, or a similar material.",
            **utilize,
        ),
        rule(
            "block_and_tackle",
            "hoist_multiple_of_lift",
            "A Block and Tackle allows you to hoist up to four times the weight you can "
            "normally lift.",
            lift_multiplier=4,
        ),
    ]
    bullseye = (
        "A Bullseye Lantern burns Oil as fuel to cast Bright Light in a 60-foot Cone "
        "and Dim Light for an additional 60 feet."
    )
    out.append(
        fact(
            f"{ag}.lantern_bullseye/lantern_bullseye",
            {**light(None, True, 60, 60), "cone": True},
            [at(eq, bullseye)],
        )
    )
    return out


def group_h11(gl: Source) -> list[dict[str, Any]]:
    """Group H11: the flight rules (Owner decision B: the map's heights are
    Claude Duet's; 15d types and consumes every flight rule). Flying's first
    sentence is C27 supporting authority, bound to no component: not typed."""
    falls = (
        "While flying, you fall if you have the Incapacitated or Prone condition or "
        "your Fly Speed is reduced to 0."
    )
    hover_flying = "You can stay aloft in those circumstances if you can hover."
    hover_holds = (
        "Hovering while flying prevents you from falling in certain circumstances."
    )
    hover_from = (
        "Some creatures can hover, as noted in their stat blocks, and some spells "
        "and other effects grant the ability to hover."
    )
    fly = "glossary.flying/falling"

    def rule(key: str, name: str, clause: str, heading: str, **more: Any) -> Any:
        return fact(
            key,
            {
                "family": "flight_rule",
                "rule": name,
                "fall_conditions": [],
                "fall_on_fly_speed_zero": False,
                "hover_holds_against": None,
                **more,
            },
            [at(gl, clause, heading)],
        )

    return [
        rule(
            "glossary.fly_speed/fly_speed_use",
            "fly_speed_travels_through_air",
            "A Fly Speed can be used to travel through the air.",
            "#### Fly Speed",
        ),
        rule(
            "glossary.fly_speed/fly_speed_use",
            "aloft_until_land_fall_or_die",
            "While you have a Fly Speed, you can stay aloft until you land, fall, or "
            "die.",
            "#### Fly Speed",
        ),
        rule(
            fly,
            "falls_on_trigger",
            falls,
            "#### Flying",
            fall_conditions=["incapacitated", "prone"],
            fall_on_fly_speed_zero=True,
        ),
        rule(
            fly,
            "hover_holds_aloft",
            hover_flying,
            "#### Flying",
            hover_holds_against=ref(fly),
        ),
        rule(
            "glossary.hover/hovering",
            "hover_holds_aloft",
            hover_holds,
            "#### Hover",
            hover_holds_against=ref(fly),
        ),
        rule(
            "glossary.hover/hovering",
            "hover_from_stat_block_or_effect",
            hover_from,
            "#### Hover",
        ),
    ]


def group_g2(co: Source) -> list[dict[str, Any]]:
    """Group G2: Draconic Ancestry's choice, with the Draconic Ancestors
    table's rows as table provenance, and the Breath Weapon it types."""
    db = co.section("#### Dragonborn")
    da = "character_origins.dragonborn/draconic_ancestry"
    a_n = co.line(db, "_Draconic Ancestry._")
    a_clauses = (
        "Choose the kind of dragon from the Draconic Ancestors table.",
        # Not "as well as your appearance": narration, as Darkvision's gray.
        "Your choice affects your Breath Weapon and Damage Resistance traits",
    )
    t0 = co.line(db, "**Draconic Ancestors**")
    cells: list[tuple[int, str]] = []
    i = t0
    while "</table>" not in co.lines[i]:
        if m := re.fullmatch(r"\s*<td>(.*)</td>", co.lines[i]):
            cells.append((i + 1, m.group(1)))
        i += 1
    # Rows print two dragons each (Dragon, Damage Type, Dragon, Damage Type);
    # options read down the first column pair, then the second.
    assert len(cells) == 20, cells
    pairs = [(cells[k], cells[k + 1]) for k in range(0, len(cells), 2)]
    options = [
        {"option": d.lower(), "damage_type": t.lower()}
        for (_, d), (_, t) in pairs[0::2] + pairs[1::2]
    ]
    table = [co.src(n, c) for n, c in cells]
    bw = "character_origins.dragonborn/breath_weapon"
    b_n = co.line(db, "_Breath Weapon._")
    b = co.lines[b_n - 1]
    b_clauses = (
        "When you take the Attack action on your turn, you can replace one of your "
        "attacks with an exhalation of magical energy in either a 15-foot Cone or a "
        "30-foot Line that is 5 feet wide (choose the shape each time).",
        "Each creature in that area must make a Dexterity saving throw (DC 8 plus "
        "your Constitution modifier and Proficiency Bonus).",
        "On a failed save, a creature takes 1d10 damage of the type determined by "
        "your Draconic Ancestry trait. On a successful save, a creature takes half "
        "as much damage.",
        "This damage increases by 1d10 when you reach character levels 5 (2d10), "
        "11 (3d10), and 17 (4d10).",
    )
    assert all(c in b for c in b_clauses), b
    cone = re.search(r"(\d+)-foot Cone", b_clauses[0])
    line = re.search(r"(\d+)-foot Line that is (\d+) feet wide", b_clauses[0])
    dc = re.search(
        r"DC (\d+) plus your (\w+) modifier and Proficiency Bonus", b_clauses[1]
    )
    first = re.search(r"takes (\d+)d(\d+) damage", b_clauses[2])
    rises = re.findall(r"(\d+) \((\d+)d\d+\)", b_clauses[3])
    assert cone and line and dc and first and len(rises) == 3
    return [
        fact(
            da,
            {"family": "trait_choice", "options": options},
            [co.src(a_n, c) for c in a_clauses],
            table,
        ),
        fact(
            bw,
            {
                "family": "area_save_attack",
                "areas": [
                    {
                        "shape": "cone",
                        "size_ft": int(cone.group(1)),
                        "radius": False,
                        "width_ft": None,
                        "height_ft": None,
                    },
                    {
                        "shape": "line",
                        "size_ft": int(line.group(1)),
                        "radius": False,
                        "width_ft": int(line.group(2)),
                        "height_ft": None,
                    },
                ],
                "save_ability": "dexterity",
                "dc": {
                    "base": int(dc.group(1)),
                    "ability": ABILITY[dc.group(2)],
                    "plus_proficiency_bonus": True,
                },
                "damage_die": f"d{first.group(2)}",
                "dice_by_character_level": [
                    {"level": 1, "count": int(first.group(1))},
                    *({"level": int(lv), "count": int(c)} for lv, c in rises),
                ],
                "damage_type_from": ref(da),
                "half_on_success": "half as much damage" in b_clauses[2],
            },
            [co.src(b_n, c) for c in b_clauses],
        ),
    ]


def group_g1(cl: Source, co: Source) -> list[dict[str, Any]]:
    """Group G1: starting kits, from each class's Core Traits table row
    (table provenance: the row's own cell) and each background's Equipment
    line."""
    out = []
    for c in ("barbarian", "fighter", "monk", "paladin", "ranger", "rogue"):
        block = cl.section(f"## {c.capitalize()}")
        n = cl.line(block, "<td>Choose A")
        m = re.fullmatch(
            r"\s*<td>Choose (?:A or B|A, B, or C): (.+)</td>", cl.lines[n - 1]
        )
        assert m, cl.lines[n - 1]
        out.append(
            fact(
                f"classes.{c}/core_traits",
                {"family": "starting_equipment", "options": kit_options(m.group(1))},
                [cl.src(n, m.group(1))],
            )
        )
    for b in ("acolyte", "criminal", "sage", "soldier"):
        block = co.section(f"#### {b.capitalize()}")
        n = co.line(block, "**Equipment:**")
        m = re.fullmatch(r"\*\*Equipment:\*\* _Choose A or B:_ (.+)", co.lines[n - 1])
        assert m, co.lines[n - 1]
        out.append(
            fact(
                f"character_origins.{b}/equipment",
                {"family": "starting_equipment", "options": kit_options(m.group(1))},
                [co.src(n, m.group(1))],
            )
        )
    return out


#: Group F2: (source, heading, component, sentence, level, obscurement).
LIGHT_LEVELS = (
    (
        "gl",
        "#### Bright Light",
        "glossary.bright_light/bright_light",
        "Bright Light is normal illumination.",
        "bright_light",
        None,
    ),
    (
        "gl",
        "#### Dim Light",
        "glossary.dim_light/dim_light",
        "An area with Dim Light is Lightly Obscured.",
        "dim_light",
        "lightly_obscured",
    ),
    (
        "gl",
        "#### Darkness",
        "glossary.darkness/darkness",
        "An area of Darkness is Heavily Obscured.",
        "darkness",
        "heavily_obscured",
    ),
    (
        "pg",
        "#### Light",
        "play.exploration/light",
        "Bright Light lets most creatures see normally.",
        "bright_light",
        None,
    ),
    (
        "pg",
        "#### Light",
        "play.exploration/light",
        "Dim Light, also called shadows, creates a Lightly Obscured area.",
        "dim_light",
        "lightly_obscured",
    ),
    (
        "pg",
        "#### Light",
        "play.exploration/light",
        "Darkness creates a Heavily Obscured area.",
        "darkness",
        "heavily_obscured",
    ),
)
#: Group F2: (heading, component, sentence, perception rules it states).
SENSE_RULES = (
    (
        "#### Darkvision",
        "glossary.darkvision/darkvision",
        "If you have Darkvision, you can see in Dim Light within a specified range "
        "as if it were Bright Light and in Darkness within that range as if it were "
        "Dim Light.",
        ("sees_dim_light_as_bright_in_range", "sees_darkness_as_dim_in_range"),
    ),
    (
        "#### Blindsight",
        "glossary.blindsight/blindsight",
        "Within that range, you can see anything that isn't behind Total Cover even "
        "if you have the Blinded condition or are in Darkness.",
        ("sees_in_range_unless_total_cover",),
    ),
    (
        "#### Blindsight",
        "glossary.blindsight/blindsight",
        "Moreover, in that range, you can see something that has the Invisible "
        "condition.",
        ("sees_invisible_in_range",),
    ),
    (
        "#### Truesight",
        "glossary.truesight/truesight",
        "You can see in normal and magical Darkness.",
        ("sees_in_normal_and_magical_darkness_in_range",),
    ),
    (
        "#### Truesight",
        "glossary.truesight/truesight",
        "You see creatures and objects that have the Invisible condition.",
        ("sees_invisible_in_range",),
    ),
    (
        "#### Tremorsense",
        "glossary.tremorsense/tremorsense",
        "A creature with Tremorsense can pinpoint the location of creatures and "
        "moving objects within a specific range, provided that the creature with "
        "Tremorsense and anything it is detecting are both in contact with the same "
        "surface (such as the ground, a wall, or a ceiling) or the same liquid.",
        ("pinpoints_on_shared_surface_in_range",),
    ),
    (
        "#### Tremorsense",
        "glossary.tremorsense/tremorsense",
        "Tremorsense can't detect creatures or objects in the air, and it doesn't "
        "count as a form of sight.",
        ("cant_detect_in_air", "not_a_form_of_sight"),
    ),
)


def group_f2(gl: Source, pg: Source) -> list[dict[str, Any]]:
    """Group F2: what each light level obscures (glossary and Playing the
    Game, each on its own component) and what each special sense perceives.
    Darkvision's gray colors are narration only and stay open."""
    out = []
    by = {"gl": gl, "pg": pg}
    for src_name, heading, key, s, level, obscured in LIGHT_LEVELS:
        src = by[src_name]
        out.append(
            fact(
                key,
                {"family": "light_level", "level": level, "obscurement": obscured},
                [src.src(src.line(src.section(heading), s), s)],
            )
        )
    for heading, key, s, rules in SENSE_RULES:
        n = gl.line(gl.section(heading), s)
        out.extend(
            fact(key, {"family": "perception_rule", "rule": r}, [gl.src(n, s)])
            for r in rules
        )
    return out


def group_e1(cl: Source) -> list[dict[str, Any]]:
    """Group E1: the event each feature is used on (feature_trigger), Reckless
    Attack's effect, and the per-use options of Open Hand Technique and
    Cunning Strike (effect_option_choice, now also on class features) with
    Cunning Strike's die costs."""
    oh = "classes.monk.warrior_of_the_open_hand.open_hand_technique"
    cs = "classes.rogue.cunning_strike"

    def trigger(on: str, once: bool = False) -> dict[str, Any]:
        return {"family": "feature_trigger", "on": on, "once_per_turn": once}

    ra = cl.section("#### Level 2: Reckless Attack")
    ra_n = cl.line(ra, "you can decide to attack recklessly")
    ra_1 = "When you make your first attack roll on your turn, you can decide to attack recklessly."
    ra_2 = (
        "Doing so gives you Advantage on attack rolls using Strength until the "
        "start of your next turn, but attack rolls against you have Advantage "
        "during that time."
    )
    ss = cl.section("#### Level 5: Stunning Strike", cl.section("## Monk"))
    ss_1 = (
        "Once per turn when you hit a creature with a Monk weapon or an Unarmed "
        "Strike, you can expend 1 Focus Point to attempt a stunning strike."
    )
    ss_n = cl.line(ss, ss_1)
    oht = cl.section("#### Level 3: Open Hand Technique")
    oh_1 = (
        "Whenever you hit a creature with an attack granted by your Flurry of "
        "Blows, you can impose one of the following effects on that target."
    )
    oh_n = cl.line(oht, oh_1)
    sw = cl.section("#### Level 3: Sacred Weapon")
    sw_1 = (
        "When you take the Attack action, you can expend one use of your Channel "
        "Divinity to imbue one Melee weapon that you are holding with positive "
        "energy."
    )
    sw_n = cl.line(sw, sw_1)
    cst = cl.section("#### Level 5: Cunning Strike")
    cs_1 = (
        "When you deal Sneak Attack damage, you can add one of the following "
        "Cunning Strike effects."
    )
    cs_n = cl.line(cst, cs_1)
    # Each option's cost is printed in its own heading, on its own component.
    costs = []
    for name in ("Poison", "Trip", "Withdraw"):
        head = f"{name} (Cost: 1d6)"
        costs.append(
            fact(
                f"{cs}/{name.lower()}_cost_1d6",
                {
                    "family": "die_cost",
                    "dice": 1,
                    "forgone_from": ref("classes.rogue.sneak_attack/sneak_attack"),
                },
                [cl.src(cl.line(cst, head), head)],
            )
        )
    options = [c["component_key"] for c in costs]
    return [
        fact(
            "classes.barbarian.reckless_attack/reckless_attack",
            trigger("first_attack_roll_on_own_turn"),
            [cl.src(ra_n, ra_1)],
        ),
        *(
            fact(
                "classes.barbarian.reckless_attack/reckless_attack",
                payload,
                [cl.src(ra_n, ra_2)],
            )
            for payload in (
                {
                    **adv("advantage", "subject", "attack_roll"),
                    "attack_ability": "strength",
                },
                adv("advantage", "against_subject", "attack_roll"),
                {
                    "family": "effect_lasts",
                    "duration": {
                        "until": "start_of_turn",
                        "turn": "next",
                        "turn_of": "subject",
                    },
                },
            )
        ),
        fact(
            "classes.monk.stunning_strike/stunning_strike",
            trigger("hit_with_monk_weapon_or_unarmed_strike", once=True),
            [cl.src(ss_n, ss_1)],
        ),
        fact(
            f"{oh}/open_hand_technique",
            trigger("flurry_of_blows_hit"),
            [cl.src(oh_n, oh_1)],
        ),
        fact(
            f"{oh}/open_hand_technique",
            {"family": "effect_option_choice", "options": ["addle", "push", "topple"]},
            [cl.src(oh_n, oh_1)],
        ),
        fact(
            "classes.paladin.oath_of_devotion.sacred_weapon/sacred_weapon",
            trigger("attack_action_taken"),
            [cl.src(sw_n, sw_1)],
        ),
        fact(
            f"{cs}/cunning_strike",
            trigger("sneak_attack_damage_dealt"),
            [cl.src(cs_n, cs_1)],
        ),
        fact(
            f"{cs}/cunning_strike",
            {"family": "effect_option_choice", "options": options},
            [cl.src(cs_n, cs_1)],
        ),
        *costs,
    ]


def group_d3(cl: Source) -> list[dict[str, Any]]:
    """Group D3: riders. Save riders whose success has no effect: Open Hand's
    Push and Topple (DC: Monk's Focus, :5082, *"Some features that use Focus
    Points require your target to make a saving throw"*); Cunning Strike's
    Poison and Trip (DC: Cunning Strike, :7000). Turn riders, every outcome
    ending at a turn edge: Stunning Strike (both outcomes, Focus DC) and
    Addle (no save)."""
    focus = ref("classes.monk.monks_focus/monks_focus")
    cunning = ref("classes.rogue.cunning_strike/cunning_strike")
    oh = "classes.monk.warrior_of_the_open_hand.open_hand_technique"
    cs = "classes.rogue.cunning_strike"

    def rider(
        ability: str,
        dc_of: dict[str, str],
        condition: str | None = None,
        push: int | None = None,
        max_size: str | None = None,
        minutes: int | None = None,
        repeat: bool = False,
    ) -> dict[str, Any]:
        return {
            "family": "save_rider",
            "save_ability": ability,
            "dc_of": dc_of,
            "target_max_size": max_size,
            "on_failure_condition": condition,
            "on_failure_push_ft": push,
            "lasts": (
                None
                if minutes is None
                else {"amount": minutes, "unit": "minute", "or_until": None}
            ),
            "repeat_save_at_end_of_target_turns": repeat,
        }

    oht = cl.section("#### Level 3: Open Hand Technique")
    p_n = cl.line(oht, "**Push.**")
    t_n = cl.line(oht, "**Topple.**")
    cst = cl.section("#### Level 5: Cunning Strike")
    po_n = cl.line(cst, "_Poison (Cost: 1d6)._")
    tr_n = cl.line(cst, "_Trip (Cost: 1d6)._")
    push = "The target must succeed on a Strength saving throw or be pushed up to 15 feet away from you."
    topple = "The target must succeed on a Dexterity saving throw or have the Prone condition."
    trip = "If the target is Large or smaller, it must succeed on a Dexterity saving throw or have the Prone condition."
    assert re.search(r"pushed up to (15) feet", push)
    ss = cl.section("#### Level 5: Stunning Strike", cl.section("## Monk"))
    s_n = cl.line(ss, "The target must make a Constitution saving throw.")
    a_n = cl.line(oht, "**Addle.**")
    stun = (
        "The target must make a Constitution saving throw.",
        "On a failed save, the target has the Stunned condition until the start "
        "of your next turn.",
        "On a successful save, the target's Speed is halved until the start of "
        "your next turn, and the next attack roll made against the target before "
        "then has Advantage.",
    )
    addle = (
        "The target can't make Opportunity Attacks until the start of its next turn."
    )

    def edge(turn_of: str) -> dict[str, str]:
        return {"until": "start_of_turn", "turn": "next", "turn_of": turn_of}

    return [
        # Both outcomes end at the start of your next turn (turn_rider); the
        # Focus DC is monks_focus's (Codex SRD reading, confirmed as relayed).
        fact(
            "classes.monk.stunning_strike/stunning_strike",
            {
                "family": "turn_rider",
                "save_ability": "constitution",
                "dc_of": focus,
                "on_failure_condition": "stunned",
                "effects": [
                    "speed_halved",
                    "next_attack_roll_against_has_advantage",
                ],
                "until": edge("subject"),
            },
            [cl.src(s_n, s) for s in stun],
        ),
        fact(
            f"{oh}/addle",
            {
                "family": "turn_rider",
                "save_ability": None,
                "dc_of": None,
                "on_failure_condition": None,
                "effects": ["no_opportunity_attacks"],
                "until": edge("target"),
            },
            [cl.src(a_n, addle)],
        ),
        fact(f"{oh}/push", rider("strength", focus, push=15), [cl.src(p_n, push)]),
        fact(
            f"{oh}/topple",
            rider("dexterity", focus, "prone"),
            [cl.src(t_n, topple)],
        ),
        fact(
            f"{cs}/poison_cost_1d6",
            rider("constitution", cunning, "poisoned", minutes=1, repeat=True),
            [
                cl.src(
                    po_n,
                    "You add a toxin to your strike, forcing the target to make a "
                    "Constitution saving throw.",
                ),
                cl.src(
                    po_n,
                    "On a failed save, the target has the Poisoned condition for 1 "
                    "minute.",
                ),
                cl.src(
                    po_n,
                    "At the end of each of its turns, the Poisoned target repeats "
                    "the save, ending the effect on itself on a success.",
                ),
            ],
        ),
        fact(
            f"{cs}/trip_cost_1d6",
            rider("dexterity", cunning, "prone", max_size="large"),
            [cl.src(tr_n, trip)],
        ),
    ]


#: Group C1: species senses and saves the accepted families state exactly.
DARKVISION = (
    ("Dragonborn", "dragonborn"),
    ("Dwarf", "dwarf"),
    ("Elf", "elf"),
    ("Gnome", "gnome"),
    ("Orc", "orc"),
    ("Tiefling", "tiefling"),
)


def species_c1(co: Source) -> list[dict[str, Any]]:
    out = []
    for species, key in DARKVISION:
        block = co.section(f"#### {species}")
        n = co.line(block, "_Darkvision._")
        _, s = co.sentence(range(n - 1, n), "You have Darkvision with a range of")
        m = re.fullmatch(r"You have Darkvision with a range of (\d+) feet\.", s)
        assert m, s
        out.append(
            fact(
                f"character_origins.{key}/darkvision",
                {
                    "family": "sensory_capability",
                    "sense": "darkvision",
                    "can_perceive": True,
                    "range_feet": int(m.group(1)),
                },
                [co.src(n, s)],
            )
        )
    block = co.section("#### Gnome")
    n = co.line(block, "_Gnomish Cunning._")
    _, s = co.sentence(range(n - 1, n), "You have Advantage on")
    m = re.fullmatch(
        r"You have Advantage on (Intelligence), (Wisdom), and (Charisma) saving "
        r"throws\.",
        s,
    )
    assert m, s
    for g in m.groups():
        out.append(
            fact(
                "character_origins.gnome/gnomish_cunning",
                adv("advantage", "subject", "saving_throw", ABILITY[g]),
                [co.src(n, s)],
            )
        )
    return out


def lightly_obscured(pg: Source) -> list[dict[str, Any]]:
    """Group A sibling: the accepted Lightly Obscured disadvantage holds only
    for Perception checks *"that rely on sight"*, the qualifier Blinded's
    automatic failure already carries."""
    oa = pg.section("#### Obscured Areas")
    n = pg.line(oa, "that rely on sight")
    clause = "you have Disadvantage on Wisdom (Perception) checks that rely on sight."
    return [
        qualify(
            "play.exploration/lightly_obscured",
            [LIGHTLY_OBSCURED_DISADVANTAGE],
            ap("perception", perception="check_requires_sight"),
            [pg.src(n, clause)],
        )
    ]


#: play.exploration's accepted Heavily Obscured fact, restated by the glossary.
HEAVILY_OBSCURED_BLINDED: dict[str, Any] = {
    "family": "condition_effect",
    "condition": "blinded",
    "effect": "applies",
}


def heavily_obscured(gl: Source, pg: Source) -> list[dict[str, Any]]:
    """Codex review 06:06: Blinded holds only while the subject is trying to
    see into the Heavily Obscured space, never on being in it. Both printings
    carry the qualifier (the accepted play.exploration fact and the glossary
    restatement)."""
    n, text = glossary_entry(gl, "Heavily Obscured", "You have the Blinded")
    g_clause = "while trying to see something in a Heavily Obscured space"
    assert g_clause in text, text
    oa = pg.section("#### Obscured Areas")
    p_clause = 'You have the Blinded condition (see "Rules Glossary") when trying to see something there.'
    p_n = pg.line(oa, p_clause)
    applies = ap("perception", perception="trying_to_see_into_obscured_space")
    return [
        qualify(
            "glossary.heavily_obscured/heavily_obscured",
            [HEAVILY_OBSCURED_BLINDED],
            applies,
            [gl.src(n, g_clause)],
        ),
        qualify(
            "play.exploration/heavily_obscured",
            [HEAVILY_OBSCURED_BLINDED],
            applies,
            [pg.src(p_n, p_clause)],
        ),
    ]


#: C27's accepted Help ability-check advantage, held in its option.
HELP_ASSIST = {
    "family": "advantage",
    "roll": {"ability": None, "actor": "ally", "context": "ability_check"},
    "state": "advantage",
    "use_limit": "next_qualifying_roll",
}


def help_proficiency(gl: Source) -> list[dict[str, Any]]:
    """Group H8: Help's ability-check Advantage applies only to the ally's check
    with the skill or tool the helper chose from its own proficiencies. A
    qualifier on the accepted option fact, whose key is unchanged."""
    clause = "Choose one of your skill or tool proficiencies and one ally who is near"
    return [
        qualify(
            "glossary.help/assistance",
            [HELP_ASSIST],
            ap("roll_with_helpers_chosen_proficiency"),
            [
                at(gl, clause, "#### Help [Action]"),
                at(
                    gl,
                    "That ally has Advantage on the next ability check they make "
                    "with the chosen skill or tool.",
                    "#### Help [Action]",
                ),
            ],
            option="assist_ability_check",
        )
    ]


def glossary_lightly_obscured(gl: Source) -> list[dict[str, Any]]:
    """The glossary's restatement carries the same qualifier: *"checks to see
    something"*."""
    n, text = glossary_entry(gl, "Lightly Obscured", "You have Disadvantage")
    clause = "checks to see something"
    assert clause in text, text
    return [
        qualify(
            "glossary.lightly_obscured/lightly_obscured",
            [LIGHTLY_OBSCURED_DISADVANTAGE],
            ap("perception", perception="check_requires_sight"),
            [gl.src(n, clause)],
        )
    ]


#: play.exploration's accepted Lightly Obscured fact, restated by the glossary.
LIGHTLY_OBSCURED_DISADVANTAGE: dict[str, Any] = {
    "family": "advantage",
    "roll": {
        "ability": "wisdom",
        "actor": "subject",
        "context": "ability_check",
        "skill": "perception",
    },
    "state": "disadvantage",
}


def potion(eq: Source) -> list[dict[str, Any]]:
    block = eq.section("#### Potion of Healing (50 GP)")
    n, s1 = eq.sentence(block, "As a Bonus Action, you can drink it")
    _, s2 = eq.sentence(
        range(n - 1, n), "The creature that drinks the magical red fluid"
    )
    m = re.search(r"regains (2d4 \+ 2) Hit Points\.", s2)
    assert m
    key = "equipment.adventuring_gear.potion_of_healing/potion_of_healing"
    return [
        fact(
            key, {"family": "action_economy", "cost": "bonus_action"}, [eq.src(n, s1)]
        ),
        fact(
            key,
            {
                "family": "healing",
                "dice": dice(m.group(1)),
                "flat_amount": None,
                "restores_all_hit_points": False,
            },
            [eq.src(n, s2)],
        ),
    ]


#: P2-06 / SIB-species: species saves against one condition, typed as the
#: accepted Dwarven Resilience (condition_save_advantage).
SPECIES_SAVES = (
    ("Halfling", "brave", "_Brave._", "Frightened"),
    ("Elf", "fey_ancestry", "_Fey Ancestry._", "Charmed"),
)


def species_saves(co: Source) -> list[dict[str, Any]]:
    out = []
    for species, key, label, condition in SPECIES_SAVES:
        block = co.section(f"#### {species}")
        n = co.line(block, label)
        start = "You have Advantage on saving throws you make to avoid or end the"
        _, s = co.sentence(range(n - 1, n), start)
        m = re.fullmatch(re.escape(start) + r" (\w+) condition\.", s)
        assert m and m.group(1) == condition, (species, s)
        out.append(
            fact(
                f"character_origins.{species.lower()}/{key}",
                {
                    "family": "condition_save_advantage",
                    "state": "advantage",
                    "condition": condition.lower(),
                },
                [co.src(n, s)],
            )
        )
    return out


# ---------------------------------------------------------------------------
# Group A: sight, hearing, target and distance qualifiers (schema-40
# applicability kinds on accepted C27 facts, which keep their keys) and the
# perception rules.
# ---------------------------------------------------------------------------


def ap(kind: str, negated: bool = False, **extra: Any) -> dict[str, Any]:
    """A canonical applicability payload: the schema-1..3 keys always, the
    later ones only when set."""
    out: dict[str, Any] = {
        "kind": kind,
        "negated": negated,
        "quantity": None,
        "comparison": None,
        "value": extra.pop("value", None),
        "any_of": [],
        "trigger": None,
        "phase": None,
    }
    out.update(extra)
    return out


def roll(actor: str, context: str, ability: str | None = None) -> dict[str, Any]:
    return {"ability": ability, "actor": actor, "context": context}


def adv(
    state: str, actor: str, context: str, ability: str | None = None
) -> dict[str, Any]:
    return {
        "family": "advantage",
        "roll": roll(actor, context, ability),
        "state": state,
    }


def qualify(
    key: str,
    targets: list[dict[str, Any]],
    applies: dict[str, Any],
    sources: list[dict[str, Any]],
    option: str = "",
) -> dict[str, Any]:
    """A fact qualifier for each accepted (or C28) fact in *targets* on *key*,
    held in *option* when given."""
    record, component = key.split("/")
    out: dict[str, Any] = {
        "record_key": record,
        "component_key": component,
        "option_key": option,
        "facts": targets,
        "applies_when": applies,
        "source": sources[0],
    }
    if sources[1:]:
        out["more_sources"] = sources[1:]
    return out


def glossary_entry(gl: Source, name: str, label: str) -> tuple[int, str]:
    """The line and text of the *label* paragraph of glossary entry *name*."""
    entry = gl.section(f"#### {name}")
    n = gl.line(entry, label)
    return n, gl.lines[n - 1]


def conditions(gl: Source) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    facts: list[dict[str, Any]] = []
    quals: list[dict[str, Any]] = []
    check = {
        "family": "automatic_outcome",
        "outcome": "failure",
        "roll": roll("subject", "ability_check"),
    }
    for name, key, sense in (
        ("Blinded [Condition]", "glossary.blinded/cant_see", "sight"),
        ("Deafened [Condition]", "glossary.deafened/cant_hear", "hearing"),
    ):
        clause = f"automatically fail any ability check that requires {sense}"
        n, _ = glossary_entry(gl, name, "_Can't ")
        quals.append(
            qualify(
                key,
                [check],
                ap("perception", perception=f"check_requires_{sense}"),
                [gl.src(n, clause)],
            )
        )
    n, _ = glossary_entry(gl, "Dodge [Action]", "If you take the Dodge action")
    quals.append(
        qualify(
            "glossary.dodge/dodge_benefits",
            [adv("disadvantage", "against_subject", "attack_roll")],
            ap("perception", perception="subject_sees_counterpart"),
            [
                gl.src(
                    n,
                    "any attack roll made against you has Disadvantage if you can see the attacker",
                )
            ],
        )
    )
    n, _ = glossary_entry(gl, "Frightened [Condition]", "_Ability Checks and Attacks")
    quals.append(
        qualify(
            "glossary.frightened/ability_checks_and_attacks_affected",
            [
                adv("disadvantage", "subject", "ability_check"),
                adv("disadvantage", "subject", "attack_roll"),
            ],
            ap("perception", perception="condition_source_in_line_of_sight"),
            [gl.src(n, "while the source of fear is within line of sight")],
        )
    )
    n, _ = glossary_entry(gl, "Grappled [Condition]", "_Attacks Affected._")
    quals.append(
        qualify(
            "glossary.grappled/attacks_affected",
            [adv("disadvantage", "subject", "attack_roll")],
            ap("target_role", negated=True, target_role="condition_source"),
            [gl.src(n, "against any target other than the grappler")],
        )
    )
    n, _ = glossary_entry(gl, "Invisible [Condition]", "_Attacks Affected._")
    quals.append(
        qualify(
            "glossary.invisible/attacks_affected",
            [
                adv("disadvantage", "against_subject", "attack_roll"),
                adv("advantage", "subject", "attack_roll"),
            ],
            ap("perception", negated=True, perception="counterpart_sees_subject"),
            [
                gl.src(
                    n,
                    "If a creature can somehow see you, you don't gain this benefit "
                    "against that creature.",
                )
            ],
        )
    )
    n, _ = glossary_entry(gl, "Hide [Action]", "With the Hide action")
    quals.append(
        qualify(
            "glossary.hide/hide_check",
            [
                {
                    "ability": "dexterity",
                    "context": "ability_check",
                    "dc_kind": "fixed",
                    "dc_value": 15,
                    "family": "ability_check",
                    "skill": "stealth",
                }
            ],
            ap(
                "perception",
                negated=True,
                perception="subject_in_enemy_line_of_sight",
            ),
            [gl.src(n, "you must be out of any enemy's line of sight")],
        )
    )
    facts.append(
        fact(
            "glossary.hide/discern_sight",
            {"family": "perception_rule", "rule": "discern_whether_seen"},
            [
                gl.src(
                    n,
                    "if you can see a creature, you can discern whether it can see you.",
                )
            ],
        )
    )
    n, _ = glossary_entry(gl, "Invisible [Condition]", "_Concealed._")
    for rule, clause in (
        (
            "unaffected_by_seen_target_effects",
            "You aren't affected by any effect that requires its target to be seen "
            "unless the effect's creator can somehow see you.",
        ),
        (
            "worn_and_carried_concealed",
            "Any equipment you are wearing or carrying is also concealed.",
        ),
    ):
        facts.append(
            fact(
                "glossary.invisible/concealed",
                {"family": "perception_rule", "rule": rule},
                [gl.src(n, clause)],
            )
        )
    n, line = glossary_entry(gl, "Prone [Condition]", "_Attacks Affected._")
    m = re.search(r"if the attacker is within (\d+) feet of you", line)
    assert m
    feet = int(m.group(1))
    near = adv("advantage", "against_subject", "attack_roll")
    far = adv("disadvantage", "against_subject", "attack_roll")
    key = "glossary.prone/attacks_against_affected"
    facts.append(
        fact(key, near, [gl.src(n, "An attack roll against you has Advantage")])
    )
    facts.append(fact(key, far, [gl.src(n, "that attack roll has Disadvantage.")]))
    quals.append(
        qualify(
            key,
            [near],
            ap("roller_within_feet", value=feet),
            [gl.src(n, m.group(0))],
        )
    )
    quals.append(
        qualify(
            key,
            [far],
            ap("roller_within_feet", negated=True, value=feet),
            [gl.src(n, "Otherwise")],
        )
    )
    return facts, quals


# ---------------------------------------------------------------------------


def check_qualifiers(
    oracle: dict[str, Any],
    quals: list[dict[str, Any]],
    facts: list[dict[str, Any]],
) -> dict[tuple[str, str], str]:
    """Each qualifier names facts its component holds in C27 or gains in C28,
    and the component states no accepted qualifier for them; returns each
    qualified component's handling."""
    comps = {
        (c["record_key"], c["semantic_key"]): c
        for c in oracle["representation"]["components"]
    }
    out: dict[tuple[str, str], str] = {}
    for q in quals:
        key = (q["record_key"], q["component_key"])
        c = comps[key]
        added = [
            f["fact"] for f in facts if (f["record_key"], f["component_key"]) == key
        ]
        held = (
            c["facts"]
            if not q["option_key"]
            else next(
                o["facts"] for o in c["options"] if o["semantic_key"] == q["option_key"]
            )
        )
        for target in q["facts"]:
            assert target in held or (not q["option_key"] and target in added), (
                key,
                target,
            )
        assert not c["fact_qualifiers"], ("already qualified", key)
        out[key] = c["handling"]
    return out


def check_base(
    oracle: dict[str, Any], facts: list[dict[str, Any]]
) -> dict[tuple[str, str], dict[str, Any]]:
    """Recorded C27 at schema 39; every target component present; no C28
    family, member or field anywhere; and each target's handling, so the
    handling moves are derived rather than declared."""
    schema = oracle["representation_schema"]
    assert schema["version"] == SCHEMA_39, schema
    comps = {
        (c["record_key"], c["semantic_key"]): c
        for c in oracle["representation"]["components"]
    }
    kinds = {r["semantic_key"]: r["kind"] for r in oracle["representation"]["records"]}
    every = [
        f
        for c in comps.values()
        for f in (*c["facts"], *(g for o in c["options"] for g in o["facts"]))
    ]
    assert not {f["family"] for f in every} & set(NEW_FAMILIES)
    assert not any(
        f["family"] == "action_allowance"
        and ("instead_of" in f or "excluding" in f)
        or f["family"] == "healing"
        and "plus_class_level" in f
        or f.get("per") == "attack_action_on_own_turn"
        or f["family"] == "critical_hit_rule"
        and "made_with" in f
        or f.get("sense") == "darkvision"
        for f in every
    )
    handling: dict[tuple[str, str], dict[str, Any]] = {}
    for f in facts:
        key = (f["record_key"], f["component_key"])
        c = comps[key]
        assert c["irreducibility_reason_code"] in KEPT_REASONS.get(key, (None,)), (
            key,
            c["irreducibility_reason_code"],
        )
        assert f["fact"] not in c["facts"], ("already typed", key, f["fact"])
        handling[key] = {
            "handling": c["handling"],
            "kind": kinds[key[0]],
            "reason": c["irreducibility_reason_code"],
        }
    return handling


def check_source_lane(facts: list[dict[str, Any]]) -> dict[str, Any]:
    """Cross-check against the concurrent c28-source lane (read only): which of
    our clauses that lane also extracted for the same component and line."""
    path = REPO / SOURCE_LANE
    if not path.exists():
        return {"lane": "absent"}
    rows = json.loads(path.read_text(encoding="utf-8"))["rows"]
    # A lane clause source_corrections.json re-homes counts on its new component.
    fixes = {
        (c["record_key"], c["lane_component"], c["line"], c["clause"]): c["component"]
        for c in json.loads((HERE / "source_corrections.json").read_text("utf-8"))[
            "corrections"
        ]
    }
    lane = {
        (k[0], fixes.get(k, k[1]), k[2], k[3])
        for k in (
            (r["record_key"], r["component_key"], s["line"], s["clause"])
            for r in rows
            for s in [
                *([r["source"]] if "source" in r else []),
                *r.get("more_sources", []),
            ]
        )
    }
    ours = {
        (f["record_key"], f["component_key"], s["line"], s["clause"])
        for f in facts
        for s in [f["source"], *f.get("more_sources", [])]
    }
    return {
        "lane_sha256": sha(path),
        "clauses_typed_here": len(ours),
        "also_in_lane": len(ours & lane),
        "not_in_lane": sorted(
            "/".join(map(str, k[:2])) + f":{k[2]}: {k[3]}" for k in ours - lane
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", type=Path, default=REPO / ORACLE)
    parser.add_argument("--out", type=Path, default=HERE / "c28.json")
    args = parser.parse_args()
    recorded = args.base.resolve() == (REPO / ORACLE).resolve()
    if not recorded and args.out.resolve().parent == HERE:
        raise SystemExit("a non-recorded base may only be written outside the packet")
    if recorded:
        assert sha(args.base) == ORACLE_SHA, "the recorded C27 oracle has changed"
    files = {name: Source(name) for name in (CL, GL, PG, EQ, CO, FT, CC, SP)}
    cl, gl, pg, eq, co, ft, cc, sp = (
        files[n] for n in (CL, GL, PG, EQ, CO, FT, CC, SP)
    )
    present = {
        (c["record_key"], c["semantic_key"])
        for c in json.loads(args.base.read_text(encoding="utf-8"))["representation"][
            "components"
        ]
    }
    facts = [
        *extra_attacks(cl),
        *sneak_attack(cl),
        *martial_arts(cl),
        *grapple_shove(gl),
        *fighter(cl),
        *rests(gl, pg),
        *monk_focus(cl),
        *deflect_attacks(cl),
        *rogue_options(cl),
        *paladin(cl),
        *champion(cl),
        *monk_b1(cl),
        *potion(eq),
        *species_saves(co),
        *species_c1(co),
        *group_b2(cl, gl, co),
        *group_d1(co, gl, pg, eq),
        *group_c2(co),
        *group_d2(cl),
        *group_d3(cl),
        *group_e1(cl),
        *group_f1(eq, cl),
        *group_f2(gl, pg),
        *group_g1(cl, co),
        *group_g2(co),
        *group_h1(gl, cl),
        *group_h2(co),
        *group_h3(co),
        *group_h4(cl),
        *group_h5(ft),
        *group_h6(eq, present),
        *group_h7(cl, gl, cc, sp, args.base),
        *group_h8(cl, gl, co, eq),
        *group_h9(co, gl),
        *group_h10(eq, co, present),
        *group_h11(gl),
        *group_h12(eq),
    ]
    quals: list[dict[str, Any]] = [
        *lightly_obscured(pg),
        *glossary_lightly_obscured(gl),
        *heavily_obscured(gl, pg),
        *help_proficiency(gl),
    ]
    for group in (conditions(gl),):
        facts += group[0]
        quals += group[1]
    oracle = json.loads(args.base.read_text(encoding="utf-8"))
    handling = check_base(oracle, facts)
    qualified = check_qualifiers(oracle, quals, facts)
    reviewed = json.loads((HERE / "reviewed.json").read_text(encoding="utf-8"))
    # Each component's batch is the accepted batch of its bound spans, one.
    span_batch = {r["span_id"]: r["batch_id"] for r in oracle["acceptance"]["records"]}
    spans: dict[tuple[str, str], set[str]] = {}
    for b in oracle["representation"]["prose_bindings"]:
        spans.setdefault((b["record_key"], b["component_key"]), set()).add(b["span_id"])
    # A structured component (Dodge's benefits_lost) binds no prose; its spans
    # are its facts' provenance.
    structured = {
        (c["record_key"], c["semantic_key"])
        for c in oracle["representation"]["components"]
        if c["handling"] == "structured"
    }
    for p in oracle["representation"]["provenance"]:
        key = (p["target_key"][0], p["target_key"][1])
        if p["target_kind"] == "fact" and key in structured:
            spans.setdefault(key, set()).add(p["span_id"])
    batches: dict[str, list[str]] = {}
    for key in sorted(set(handling) | set(qualified)):
        (batch,) = {span_batch[s] for s in spans[key]}
        batches.setdefault(batch, []).append("/".join(key))
    anchors = {a["batch_id"]: a for a in oracle["acceptance"]["schema_anchors"]}
    batch_anchors = {
        b: {k: anchors[b][k] for k in ("proposal_identity", "schema_version")}
        for b in sorted(batches)
    }
    candidate: dict[str, Any] = {
        "candidate_id": "15d-C28-m2-martial-increment-1",
        "status": "RAW CANDIDATE: not accepted, recorded or published",
        "dry_run_base": not recorded,
        "anchored_successor_sha256": sha(args.base),
        "baseline": {
            "successor": "C27",
            "oracle": args.base.name,
            "release_version": oracle["release_binding"]["release_version"],
            "schema": oracle["representation_schema"]["version"],
        },
        "schema_delta": {
            "to": SCHEMA_40,
            "new_families": list(NEW_FAMILIES),
            "new_vocabulary": list(NEW_VOCABULARY),
            "new_vocabulary_members": NEW_MEMBERS,
            "new_fields_on_accepted_families": NEW_FIELDS,
            "new_value_objects": list(NEW_VALUE_OBJECTS),
            "reused_families": list(REUSED_FAMILIES),
        },
        "pins": {
            (ORACLE if recorded else str(args.base)): sha(args.base),
            **{f"{SOURCES}/{n}": sha(REPO / SOURCES / n) for n in sorted(files)},
        },
        "batches": batches,
        "batch_anchors": batch_anchors,
        "facts": facts,
        "fact_qualifiers": quals,
        "component_applicability": [],
        "handling_moves": [
            {
                "record_key": k[0],
                "component_key": k[1],
                "from": "prose_bound",
                "to": "mixed",
            }
            for k, v in sorted(handling.items())
            if v["handling"] == "prose_bound"
        ],
        "facts_added_to_mixed": [
            {"record_key": k[0], "component_key": k[1]}
            for k, v in sorted(handling.items())
            if v["handling"] == "mixed"
        ],
        # A structured component stays structured; its new fact's span is the
        # one its accepted facts' provenance already names (Dodge's
        # benefits_lost). Emitted only when non-empty, so earlier candidates
        # keep their shape.
        **(
            {
                "facts_added_to_structured": [
                    {"record_key": k[0], "component_key": k[1]}
                    for k, v in sorted(handling.items())
                    if v["handling"] == "structured"
                ]
            }
            if any(v["handling"] == "structured" for v in handling.values())
            else {}
        ),
        "reasons_kept": [
            {"record_key": k[0], "component_key": k[1], "reason": v["reason"]}
            for k, v in sorted(handling.items())
            if v["reason"] is not None
        ],
        "source_lane_crosscheck": check_source_lane(facts),
    }
    candidate.update(reviewed)
    # Every touched batch has exactly one accepted render, bound to its anchor.
    accepted = {a["batch"]: a for a in reviewed["accepted_proposals"]}
    assert set(accepted) == set(batches), sorted(set(accepted) ^ set(batches))
    for b, a in accepted.items():
        assert (a["identity"], a["schema"]) == (
            batch_anchors[b]["proposal_identity"],
            batch_anchors[b]["schema_version"],
        ), b
        if a["path"] is not None:
            assert sha(REPO / a["path"]) == a["rendered_sha256"], b
    found = {f["fact"]["family"] for f in facts}
    assert found == set(NEW_FAMILIES) | set(REUSED_FAMILIES), sorted(found)
    args.out.write_text(
        json.dumps(candidate, indent=1, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    count: dict[str, int] = {}
    for f in facts:
        count[f["fact"]["family"]] = count.get(f["fact"]["family"], 0) + 1
    print(
        len(facts),
        "facts on",
        len(handling),
        "components",
        dict(sorted(count.items())),
        len(candidate["handling_moves"]),
        "handling moves;",
        "DRY RUN base" if not recorded else "recorded base",
    )


if __name__ == "__main__":
    main()
