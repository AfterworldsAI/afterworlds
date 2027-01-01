"""CRD Issue 15d (#231) M2 -- supplementary C28 source extraction.

REVIEW MATERIAL ONLY: it accepts, records, publishes and changes nothing, and
proposes no schema. It leaves ``../c28-source.json`` and ``../dispositions.json``
untouched (a concurrent native worker reads them) and reuses the original
builder read-only. Standard library and local ``git show``; no network. From
the checkout root:

    python -I review-15d-m2/c28-source/supplement/derive_supplement.py

It writes ``supplement.json``:

* ``rows``: one hand-reviewed row per component, each with exact source
  clauses (C27 candidate shape), parameters with the words fixing them, and a
  disposition -- ``new_fact`` (C28 must add or extend a fact), ``existing``
  (a C27 fact or relationship already holds it), ``runtime_only`` (code or the
  GameMaster owns it, with the code quote or the printed GM clause) or ``out``
  (another milestone, or no mechanical clause) -- and a ``proof`` the check
  executes. ``closes`` says why the row exists: one of the 34 original
  ``open_not_proposed`` cases, a sibling in a requested area, an audit of a
  provenance-only ``typed_mixed`` admission, or a correction of an original
  disposition.
* ``auto``: every other component the M2 triage places in scope outside the
  original denominator, classified only by a named mechanism (C27
  ``structured``; the typed_mixed provenance admission; a governing tuple in
  runtime code at the pinned commit).
* ``unreviewed``: the rest, listed so no gap is silent.
"""

# ruff: noqa: E501 -- long lines are verbatim SRD text and pinned paths.
from __future__ import annotations

import importlib.util
import json
import re
import subprocess
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
REPO = HERE.parents[2]
_spec = importlib.util.spec_from_file_location(
    "derive_c28_source", BASE / "derive_c28_source.py"
)
assert _spec and _spec.loader
D = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(D)

#: Runtime code is quoted at this commit, not the working tree, so concurrent
#: runtime edits cannot move the evidence.
RUNTIME_COMMIT = "55682ce87c1986909361d653f8accda11efb96bc"
CC = "character-creation.md"
MO = "monsters.md"
FILES = (*D.SOURCE_FILES, CC, MO)
TRIAGE = "review-15d-m2/preparation/inventory/triage.json"
COVERAGE = "review-15d-m2/preparation/authority/data/m2-coverage.json"
FINDINGS = "review-15d-m2/preparation/inventory/m2-scope-findings.md"
ISSUE = ".claude-pr/m1-styles-scratch/issue231-m2.md"
ORIGINAL = (
    "review-15d-m2/c28-source/c28-source.json",
    "review-15d-m2/c28-source/dispositions.json",
)
CL, GL, PG, CO, FE, EQ = D.CL, D.GL, D.PG, D.CO, D.FE, D.EQ
P = D.P
HEADING_MAX = 40
#: Prose a fact would need that no family anywhere in C27 holds.
NO_LANGUAGE = "language"
NO_PACKAGE = "package|starting_equipment|loadout"
#: "cost" alone would hit movement_cost and activation_cost_eligibility (not item prices).
NO_ITEM_PRICE = "^(item_)?(cost|weight|price)$|item_(cost|weight|price)"
NO_CREATURE_SENSE = "creature_sense|passive"
NO_ILLUMINATION = "illumination|light_level|obscure"
NO_ITEM_USE = "item_use|gear_use|utilize_item"


def S(
    disposition: str,
    closes: str,
    key: str,
    where: tuple[str, str | None, str | None],
    clauses: list[str],
    proof: dict[str, Any],
    *,
    params: list[dict[str, Any]] | None = None,
    chooser: str = "code",
    shape: str | None = None,
    blocker: str | None = None,
    exceptions: list[dict[str, Any]] | None = None,
    note: str | None = None,
    table: str | None = None,
    supersedes: str | None = None,
) -> dict[str, Any]:
    row = D.R(
        closes,
        key,
        where,
        clauses,
        params or [],
        chooser,
        shape or "",
        exceptions=exceptions,
        m2_need="M2",
        note=note,
    )
    row.update(
        disposition=disposition,
        closes=closes,
        proof=proof,
        blocker=blocker,
        table=table,
        supersedes=supersedes,
    )
    return row


OPEN = "open_not_proposed"
SIB = "sibling"
AUDIT = "audit:typed_mixed"
FIX = "correction"
NB = {"prose_bound": True}


def wm(
    cls: str,
    scope: str,
    clauses: list[str],
    params: list[dict[str, Any]],
    fields: dict[str, Any],
    extra: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    return S(
        "existing",
        OPEN,
        f"classes.{cls}.weapon_mastery/weapon_mastery",
        (CL, scope, "#### Level 1: Weapon Mastery"),
        clauses,
        {
            "facts": [
                {"family": "weapon_mastery_choice", "fields": fields},
                *(extra or []),
            ],
            "runtime_absent": {
                "pattern": "rest_swap",
                "only_in": ["src/afterworlds/ingestion/mechanical/representation.py"],
            },
        },
        params=params,
        chooser="player",
        shape="reuse: weapon_mastery_choice.rest_swap already holds the Long Rest change; C28 needs only provenance on the unclaimed span",
        blocker="runtime: no code reads rest_swap (the Long Rest re-choice has no operation)",
    )


SWAP_ANY = (
    "Whenever you finish a Long Rest, you can change the kinds of weapons you chose."
)
SWAP_ONE = "Whenever you finish a Long Rest, you can practice weapon drills and change one of those weapon choices."
ROWS: list[dict[str, Any]] = [
    # ---- Weapon Mastery Long Rest swaps (Codex-verified reading) -----------
    wm(
        "barbarian",
        "## Barbarian",
        [
            SWAP_ONE,
            "When you reach certain Barbarian levels, you gain the ability to use the mastery properties of more kinds of weapons, as shown in the Weapon Mastery column of the Barbarian Features table.",
        ],
        [
            P(
                "kinds_of_weapons",
                2,
                "two kinds of Simple or Martial Melee weapons",
                "int",
            ),
            P(
                "categories",
                ["Simple", "Martial"],
                "Simple or Martial Melee weapons",
                "list",
            ),
            P("melee_only", True, "Martial Melee weapons", "flag"),
            P("rest_swap_change", "one", "change one of those weapon choices", "text"),
        ],
        {
            "kinds_of_weapons": 2,
            "melee_only": True,
            "categories": ["simple", "martial"],
            "rest_swap": {"after": "long_rest", "change": "one"},
        },
        [
            {
                "component": "classes.barbarian/progression",
                "family": "progression_entry",
                "fields": {
                    "entitlement_key": "weapon_mastery",
                    "level": 4,
                    "quantity": 3,
                },
            }
        ],
    ),
    wm(
        "fighter",
        "## Fighter",
        [
            SWAP_ONE,
            "When you reach certain Fighter levels, you gain the ability to use the mastery properties of more kinds of weapons, as shown in the Weapon Mastery column of the Fighter Features table.",
        ],
        [
            P("kinds_of_weapons", 3, "three kinds of Simple or Martial weapons", "int"),
            P("rest_swap_change", "one", "change one of those weapon choices", "text"),
        ],
        {
            "kinds_of_weapons": 3,
            "melee_only": None,
            "categories": ["simple", "martial"],
            "rest_swap": {"after": "long_rest", "change": "one"},
        },
        [
            {
                "component": "classes.fighter/progression",
                "family": "progression_entry",
                "fields": {
                    "entitlement_key": "weapon_mastery",
                    "level": 4,
                    "quantity": 4,
                },
            }
        ],
    ),
    *(
        wm(
            c,
            f"## {c.title()}",
            [SWAP_ANY, prof],
            [
                P("kinds_of_weapons", 2, "two kinds of weapons", "int"),
                P(
                    "requires_weapon_proficiency",
                    True,
                    "with which you have proficiency",
                    "flag",
                ),
                P(
                    "rest_swap_change",
                    "any",
                    "change the kinds of weapons you chose",
                    "text",
                ),
            ],
            {
                "kinds_of_weapons": 2,
                "requires_weapon_proficiency": True,
                "categories": [],
                "rest_swap": {"after": "long_rest", "change": "any"},
            },
        )
        for c, prof in (
            (
                "paladin",
                "allows you to use the mastery properties of two kinds of weapons of your choice with which you have proficiency, such as Longswords and Javelins.",
            ),
            (
                "rogue",
                "allows you to use the mastery properties of two kinds of weapons of your choice with which you have proficiency, such as Daggers and Shortbows.",
            ),
        )
    ),
    wm(
        "ranger",
        "## Ranger",
        [
            SWAP_ANY,
            "allows you to use the mastery properties of two kinds of weapons of your",
            "choice with which you have proficiency, such as Longbows and Shortswords.",
        ],
        [
            P("kinds_of_weapons", 2, "two kinds of weapons", "int"),
            P(
                "requires_weapon_proficiency",
                True,
                "with which you have proficiency",
                "flag",
            ),
            P(
                "rest_swap_change",
                "any",
                "change the kinds of weapons you chose",
                "text",
            ),
        ],
        {
            "kinds_of_weapons": 2,
            "requires_weapon_proficiency": True,
            "categories": [],
            "rest_swap": {"after": "long_rest", "change": "any"},
        },
    ),
    # ---- Repeatable feats ---------------------------------------------------
    *(
        S(
            "existing",
            OPEN,
            f"feats.{f}/repeatable",
            (FE, None, heading),
            ["You can take this feat more than once."],
            {
                "facts": [
                    {
                        "component": f"feats.{f}/{comp}",
                        "family": family,
                        "fields": {"repeatable": True},
                    }
                ],
                "runtime": [
                    {
                        "file": "src/afterworlds/pipeline/rpg/grants.py",
                        "quote": 'getattr(f.fact, "repeatable", None) is True',
                    }
                ],
            },
            params=[
                P("repeatable", True, "You can take this feat more than once", "flag")
            ],
            chooser="player",
            shape="reuse: the feat's choice fact already carries repeatable=true and grants.py reads it; C28 needs only provenance on the 52-character span",
        )
        for f, heading, comp, family in (
            ("skilled", "#### Skilled", "skilled", "skill_proficiency_choice"),
            (
                "ability_score_improvement",
                "#### Ability Score Improvement",
                "ability_score_improvement",
                "ability_increase_choice",
            ),
        )
    ),
    # ---- Paladin/Ranger prepared-spell sheet half ---------------------------
    *(
        S(
            "existing",
            OPEN,
            f"classes.{c}/spell_list",
            (CL, f"## {c.title()}", f"### {c.title()} Spell List"),
            [f"This section presents the {c.title()} spell list."],
            {
                "relationships": [
                    {
                        "kind": "spell_list_member",
                        "source": f"classes.{c}",
                        "includes": inc,
                    }
                ]
            },
            chooser="player",
            shape="reuse: list membership is the spell_list_member relationship",
        )
        for c, inc in (
            ("paladin", ["spells.heroism", "spells.searing_smite"]),
            ("ranger", ["spells.cure_wounds", "spells.ensnaring_strike"]),
        )
    ),
    *(
        S(
            "new_fact",
            OPEN,
            f"classes.{c}.spellcasting/prepared_spells_of_level_1",
            (CL, f"## {c.title()}", "#### Level 1: Spellcasting"),
            [
                f"To start, choose two level 1 {c.title()} spells.",
                f"Whenever that number increases, choose additional {c.title()} spells until the number of spells on your list matches the number in the {c.title()} Features table.",
                "The chosen spells must be of a level for which you have spell slots.",
                f"If another {c.title()} feature gives you spells that you always have prepared, those spells don't count against the number of spells you can prepare with this feature, but those spells otherwise count as {c.title()} spells for you.",
            ],
            {
                **NB,
                "facts": [
                    {
                        "component": f"classes.{c}/progression",
                        "family": "progression_entry",
                        "fields": {
                            "entitlement_key": "prepared_spells",
                            "level": 1,
                            "quantity": 2,
                        },
                    },
                    {
                        "component": f"classes.{c}/progression",
                        "family": "progression_entry",
                        "fields": {
                            "entitlement_key": "prepared_spells",
                            "level": 5,
                            "quantity": 6,
                        },
                    },
                    {
                        "component": f"classes.{c}/progression",
                        "family": "spell_slot_progression",
                        "fields": {"character_level": 5, "slot_level": 2, "slots": 2},
                    },
                ],
            },
            params=[
                P("starting_count", 2, f"choose two level 1 {c.title()} spells", "int"),
                P(
                    "slot_level_bound",
                    "level_with_slots",
                    "must be of a level for which you have spell slots",
                    "text",
                ),
                P(
                    "always_prepared_counted",
                    False,
                    "don't count against the number",
                    "flag",
                ),
            ],
            chooser="player",
            shape="review: the count (progression prepared_spells) and slots are typed; the slot-level bound and the always-prepared exclusion are constraints with no fact (sheet half of S-pr-spell-entitlement)",
            note="Changing Your Prepared Spells (the Long Rest swap) stays M3 (triage S-pr-spell-entitlement).",
        )
        for c in ("paladin", "ranger")
    ),
    # ---- Language grants -----------------------------------------------------
    S(
        "new_fact",
        OPEN,
        "classes.rogue.thieves_cant/thieves_cant",
        (CL, "## Rogue", "#### Level 1: Thieves' Cant"),
        [
            'You know Thieves\' Cant and one other language of your choice, which you choose from the language tables in "Character Creation."'
        ],
        {
            **NB,
            "no_family_like": NO_LANGUAGE,
            "runtime": [
                {
                    "file": "src/afterworlds/models/dnd5e_vocabulary.py",
                    "quote": 'THIEVES_CANT = "thieves_cant"',
                },
                {
                    "file": "src/afterworlds/services/dnd5e_state/validation.py",
                    "quote": '("languages", state.languages or ()),',
                },
            ],
        },
        params=[
            P("fixed", ["Thieves' Cant"], "You know Thieves' Cant", "list"),
            P("choice_count", 1, "one other language of your choice", "int"),
            P("from", "language_tables", "from the language tables", "text"),
        ],
        chooser="player",
        shape="review: no language family in C27; the runtime has the Language vocabulary and checks a sheet language's source only, not the count or the fixed grant",
    ),
    S(
        "new_fact",
        OPEN,
        "classes.ranger.deft_explorer/languages",
        (CL, "## Ranger", "#### Level 2: Deft Explorer"),
        [
            'You know two languages of your choice from the language tables in "Character Creation."'
        ],
        {
            **NB,
            "no_family_like": NO_LANGUAGE,
            "runtime": [
                {
                    "file": "src/afterworlds/services/dnd5e_state/validation.py",
                    "quote": '("languages", state.languages or ()),',
                }
            ],
        },
        params=[P("choice_count", 2, "two languages of your choice", "int")],
        chooser="player",
        shape="review: as Thieves' Cant (a language choice family)",
    ),
    # ---- Draconic Ancestry: the choice the resistance facts already name ----
    S(
        "new_fact",
        OPEN,
        "character_origins.dragonborn/draconic_ancestry",
        (CO, None, "#### Dragonborn"),
        [
            "Choose the kind of dragon from the Draconic Ancestors table.",
            "Your choice affects your Breath Weapon and Damage Resistance traits as well as your appearance.",
        ],
        {
            **NB,
            "table_matches_facts": {
                "component": "character_origins.dragonborn/damage_resistance",
                "family": "damage_response_grant",
                "option_path": ["chosen", "option"],
                "value_field": "damage_type",
            },
            "referenced_by": {
                "component": "character_origins.dragonborn/damage_resistance",
                "path": ["chosen", "choice"],
            },
        },
        chooser="player",
        shape="review: damage_resistance's facts name options black..white of this component, which has none; C28 adds the ten options (table below), and Breath Weapon's damage type reads the same choice",
        table="**Draconic Ancestors**",
    ),
    # ---- Background and class starting equipment (loadout) -------------------
    *(
        S(
            "new_fact",
            OPEN,
            f"character_origins.{b}/equipment",
            (CO, None, f"#### {b.title()}"),
            [clause],
            {**NB, "no_family_like": NO_PACKAGE},
            params=[
                P("option_b_gp", 50, "(B) 50 GP", "int"),
                P("option_a_gp", gp, f"{gp} GP; or", "int"),
            ],
            chooser="player",
            shape="review: no equipment-package family; the A package is item identities with counts plus coins, B is coins only",
            blocker="loadout: item cost/weight are not typed either (see equipment.adventuring_gear/adventuring_gear_table)",
        )
        for b, clause, gp in (
            (
                "acolyte",
                "(A) Calligrapher's Supplies, Book (prayers), Holy Symbol, Parchment (10 sheets), Robe, 8 GP; or (B) 50 GP",
                8,
            ),
            (
                "criminal",
                "(A) 2 Daggers, Thieves' Tools, Crowbar, 2 Pouches, Traveler's Clothes, 16 GP; or (B) 50 GP",
                16,
            ),
            (
                "sage",
                "(A) Quarterstaff, Calligrapher's Supplies, Book (history), Parchment (8 sheets), Robe, 8 GP; or (B) 50 GP",
                8,
            ),
            (
                "soldier",
                "(A) Spear, Shortbow, 20 Arrows, Gaming Set (same as above), Healer's Kit, Quiver, Traveler's Clothes, 14 GP; or (B) 50 GP",
                14,
            ),
        )
    ),
    *(
        S(
            "new_fact",
            AUDIT,
            f"classes.{c}/core_traits",
            (CL, f"## {c.title()}", None),
            [clause],
            {"admission": True, "no_family_like": NO_PACKAGE},
            params=[P("coins_only_option_gp", gp, f"{gp} GP</td>", "int")],
            chooser="player",
            shape="review: the core-traits table span is claimed by six or seven facts, so the original typed_mixed admission passed, but no fact expresses the Starting Equipment row",
            supersedes="typed_mixed",
        )
        for c, clause, gp in (
            (
                "barbarian",
                "(A) Greataxe, 4 Handaxes, Explorer's Pack, and 15 GP; or (B) 75 GP",
                75,
            ),
            (
                "fighter",
                "(A) Chain Mail, Greatsword, Flail, 8 Javelins, Dungeoneer's Pack, and 4 GP; (B) Studded Leather Armor, Scimitar, Shortsword, Longbow, 20 Arrows, Quiver, Dungeoneer's Pack, and 11 GP; or (C) 155 GP",
                155,
            ),
            (
                "monk",
                "(A) Spear, 5 Daggers, Artisan's Tools or Musical Instrument chosen for the tool proficiency above, Explorer's Pack, and 11 GP; or (B) 50 GP",
                50,
            ),
            (
                "paladin",
                "(A) Chain Mail, Shield, Longsword, 6 Javelins, Holy Symbol, Priest's Pack, and 9 GP; or (B) 150 GP",
                150,
            ),
            (
                "ranger",
                "(A) Studded Leather Armor, Scimitar, Shortsword, Longbow, 20 Arrows, Quiver, Druidic Focus (sprig of mistletoe), Explorer's Pack, and 7 GP; or (B) 150 GP",
                150,
            ),
            (
                "rogue",
                "(A) Leather Armor, 2 Daggers, Shortsword, Shortbow, 20 Arrows, Quiver, Thieves' Tools, Burglar's Pack, and 8 GP; or (B) 100 GP",
                100,
            ),
        )
    ),
    S(
        "new_fact",
        SIB,
        "equipment.adventuring_gear/adventuring_gear_table",
        (EQ, "## Adventuring Gear", None),
        [
            "The Adventuring Gear table in this section includes gear that adventurers often find useful."
        ],
        {**NB, "no_family_like": NO_ITEM_PRICE},
        chooser="code",
        shape="review: no cost or weight fact for any item; every loadout_only disposition, package and creation purchase reads this table",
    ),
    S(
        "new_fact",
        SIB,
        "equipment.coins/coin_values",
        (EQ, "## Coins", None),
        [
            "The Coin Values table lists coins and how much they're worth relative to the Gold Piece, which is the game's main coin.",
            "For example, 100 Copper Pieces are worth 1 Gold Piece.",
        ],
        {**NB, "no_family_like": "coin|currency"},
        shape="review: conversion rates for buying at creation (table below)",
        table="**Coin Values**",
    ),
    S(
        "new_fact",
        SIB,
        "equipment.coins/coin_weight",
        (EQ, "## Coins", None),
        ["A coin weighs about a third of an ounce, so fifty coins weigh a pound."],
        {**NB, "no_family_like": "coin|currency"},
        params=[P("coins_per_pound", 50, "fifty coins weigh a pound", "int")],
    ),
    *(
        S(
            "out",
            SIB,
            f"equipment.adventuring_gear/{g}",
            (EQ, None, heading),
            [clause],
            {
                "authority": [
                    {
                        "file": TRIAGE,
                        "quote": "M4: malnutrition, dehydration and extreme cold (hazards).",
                    }
                ]
            },
            note="M2 share is loadout only (carry; cost and weight from the gear table).",
        )
        for g, heading, clause in (
            (
                "bedroll",
                "#### Bedroll (1 GP)",
                'While in a Bedroll, you automatically succeed on saving throws against extreme cold (see "Gameplay Toolbox").',
            ),
            (
                "blanket",
                "#### Blanket (5 SP)",
                'While wrapped in a blanket, you have Advantage on saving throws against extreme cold (see "Gameplay Toolbox").',
            ),
            (
                "waterskin",
                "#### Waterskin (2 SP)",
                'If you don\'t drink sufficient water, you risk dehydration (see "Rules Glossary").',
            ),
        )
    ),
    *(
        S(
            "out",
            FIX,
            f"equipment.adventuring_gear.{g}/{g}",
            (EQ, None, heading),
            [clause],
            {
                "no_mechanical_clause": True,
                "authority": [
                    {
                        "file": TRIAGE,
                        "quote": "backpack|pouch|robe|parchment|clothes_travelers",
                    }
                ],
            },
            supersedes="m4_or_later",
            note="Correction: the original cites gear-goods ('no M2 package holds it'), but triage rule gear-loadout puts it in an M2 package (Acolyte/Sage A or Criminal/Soldier A). Loadout only; no mechanical clause.",
        )
        for g, heading, clause in (
            (
                "robe",
                "#### Robe (1 GP)",
                "A Robe has vocational or ceremonial significance.",
            ),
            (
                "parchment",
                "#### Parchment (1 SP)",
                "One sheet of Parchment can hold about 250 handwritten words.",
            ),
            (
                "clothes_travelers",
                "#### Clothes, Traveler's (2 GP)",
                "Traveler's Clothes are resilient garments designed for travel in various environments.",
            ),
        )
    ),
    # ---- gear.m2-use ----------------------------------------------------------
    S(
        "new_fact",
        OPEN,
        "equipment.adventuring_gear.ball_bearings/ball_bearings",
        (EQ, None, "#### Ball Bearings (1 GP)"),
        [
            "As a Utilize action, you can spill Ball Bearings from their pouch.",
            "They spread to cover a level, 10-foot-square area within 10 feet of yourself.",
            "A creature that enters this area for the first time on a turn must succeed on a DC 10 Dexterity saving throw or have the Prone condition.",
            "It takes 10 minutes to recover the Ball Bearings.",
        ],
        {**NB, "no_family_like": NO_ITEM_USE},
        params=[
            P("square_feet", 10, "10-foot-square area", "int"),
            P("within_feet", 10, "within 10 feet of yourself", "int"),
            P("save_dc", 10, "DC 10 Dexterity saving throw", "int"),
            P("on_fail", "prone", "have the Prone condition", "text"),
            P("recover_minutes", 10, "10 minutes to recover", "int"),
        ],
        shape="review: a Utilize item that places an area hazard (geometry #211) with a save and condition; no item-use family",
    ),
    S(
        "new_fact",
        OPEN,
        "equipment.adventuring_gear.bell/bell",
        (EQ, None, "#### Bell (1 GP)"),
        [
            "When rung as a Utilize action, a Bell produces a sound that can be heard up to 60 feet away."
        ],
        {**NB, "no_family_like": NO_ITEM_USE},
        params=[P("heard_feet", 60, "heard up to 60 feet away", "int")],
        shape="review: a Utilize item with an audible range; consequences (being found) are the GameMaster's",
    ),
    S(
        "new_fact",
        OPEN,
        "equipment.adventuring_gear.book/book",
        (EQ, None, "#### Book (25 GP)"),
        [
            "If you consult an accurate nonfiction Book about its topic, you gain a +5 bonus to Intelligence (Arcana, History, Nature, or Religion) checks you make about that topic."
        ],
        {**NB},
        params=[
            P("bonus", 5, "+5 bonus", "int"),
            P(
                "skills",
                ["Arcana", "History", "Nature", "Religion"],
                "Intelligence (Arcana, History, Nature, or Religion)",
                "list",
            ),
        ],
        chooser="gamemaster",
        shape="review: fixed +5 on four Intelligence skills; the topic and accuracy are contextual (C27 contextual_applicability)",
    ),
    S(
        "new_fact",
        OPEN,
        "equipment.adventuring_gear.caltrops/caltrops",
        (EQ, None, "#### Caltrops (1 GP)"),
        [
            "As a Utilize action, you can spread Caltrops from their bag to cover a 5-foot-square area within 5 feet of yourself.",
            "A creature that enters this area for the first time on a turn must succeed on a DC 15 Dexterity saving throw or take 1 Piercing damage and have its Speed reduced to 0 until the start of its next turn.",
            "It takes 10 minutes to recover the Caltrops.",
        ],
        {**NB, "no_family_like": NO_ITEM_USE},
        params=[
            P("square_feet", 5, "5-foot-square area", "int"),
            P("save_dc", 15, "DC 15 Dexterity saving throw", "int"),
            P("damage", 1, "take 1 Piercing damage", "int"),
            P("speed", 0, "Speed reduced to 0", "int"),
        ],
        shape="review: as Ball Bearings, with damage and a Speed 0 rider to the start of the creature's next turn",
    ),
    S(
        "new_fact",
        OPEN,
        "equipment.adventuring_gear.crowbar/crowbar",
        (EQ, None, "#### Crowbar (2 GP)"),
        [
            "Using a Crowbar gives you Advantage on Strength checks where the Crowbar's leverage can be applied."
        ],
        {**NB},
        chooser="gamemaster",
        shape="review: Advantage on Strength checks (advantage family); where leverage applies is contextual (C27 contextual_applicability)",
    ),
    S(
        "new_fact",
        OPEN,
        "equipment.adventuring_gear.holy_water/holy_water",
        (EQ, None, "#### Holy Water (25 GP)"),
        [
            "When you take the Attack action, you can replace one of your attacks with throwing a flask of Holy Water.",
            "Target one creature you can see within 20 feet of yourself.",
            "The target must succeed on a Dexterity saving throw (DC 8 plus your Dexterity modifier and Proficiency Bonus) or take 2d8 Radiant damage if it is a Fiend or an Undead.",
        ],
        {**NB, "no_family_like": NO_ITEM_USE},
        params=[
            P("range_feet", 20, "within 20 feet", "int"),
            P(
                "dc_base",
                8,
                "DC 8 plus your Dexterity modifier and Proficiency Bonus",
                "int",
            ),
            P("damage", "2d8", "2d8 Radiant damage", "dice"),
            P("creature_types", ["Fiend", "Undead"], "a Fiend or an Undead", "list"),
        ],
        shape="review: replaces one attack of the Attack action (as Oil); the save DC uses Dexterity, not a spell ability (same open question as Grapple/Focus); 'you can see' is the sight predicate (#211)",
    ),
    S(
        "new_fact",
        OPEN,
        "equipment.adventuring_gear.rope/rope",
        (EQ, None, "#### Rope (1 GP)"),
        [
            "As a Utilize action, you can tie a knot with Rope if you succeed on a DC 10 Dexterity (Sleight of Hand) check.",
            "The Rope can be burst with a successful DC 20 Strength (Athletics) check.",
            "You can bind an unwilling creature with the Rope only if the creature has the Grappled, Incapacitated, or Restrained condition.",
            "If the creature's legs are bound, the creature has the Restrained condition until it escapes.",
            "Escaping the Rope requires the creature to make a successful DC 15 Dexterity (Acrobatics) check as an action.",
        ],
        {**NB, "no_family_like": NO_ITEM_USE},
        params=[
            P("knot_dc", 10, "DC 10 Dexterity (Sleight of Hand)", "int"),
            P("burst_dc", 20, "DC 20 Strength (Athletics)", "int"),
            P(
                "bind_requires",
                ["Grappled", "Incapacitated", "Restrained"],
                "the Grappled, Incapacitated, or Restrained condition",
                "list",
            ),
            P("escape_dc", 15, "DC 15 Dexterity (Acrobatics)", "int"),
        ],
    ),
    S(
        "new_fact",
        OPEN,
        "equipment.adventuring_gear.torch/torch",
        (EQ, None, "#### Torch (1 CP)"),
        [
            "A Torch burns for 1 hour, casting Bright Light in a 20-foot radius and Dim Light for an additional 20 feet.",
            "When you take the Attack action, you can attack with the Torch, using it as a Simple Melee weapon.",
            "On a hit, the target takes 1 Fire damage.",
        ],
        {**NB, "no_family_like": NO_ILLUMINATION},
        params=[
            P("bright_feet", 20, "Bright Light in a 20-foot radius", "int"),
            P("hours", 1, "burns for 1 hour", "int"),
            P("damage", 1, "takes 1 Fire damage", "int"),
        ],
        shape="review: a light source (radii #211; no illumination family) and an improvised-style Simple Melee attack with flat damage",
    ),
    S(
        "new_fact",
        SIB,
        "equipment.adventuring_gear/oil",
        (EQ, None, "#### Oil (1 SP)"),
        [
            "When you take the Attack action, you can replace one of your attacks with throwing an Oil flask.",
            "Target one creature or object within 20 feet of yourself.",
            "The target must succeed on a Dexterity saving throw (DC 8 plus your Dexterity modifier and Proficiency Bonus) or be covered in oil.",
            "If the target takes Fire damage before the oil dries (after 1 minute), the target takes an extra 5 Fire damage from burning oil.",
            "You can take the Utilize action to pour an Oil flask on level ground to cover a 5-foot-square area within 5 feet of yourself.",
            "If lit, the oil burns until the end of the turn 2 rounds from when the oil was lit (or 12 seconds) and deals 5 Fire damage to any creature that enters the area or ends its turn there.",
            "A creature can take this damage only once per turn.",
            "Once lit, a flask of Oil burns for 6 hours in a Lamp or Lantern.",
        ],
        {**NB, "no_family_like": NO_ITEM_USE},
        params=[
            P("range_feet", 20, "within 20 feet", "int"),
            P("extra_fire", 5, "extra 5 Fire damage", "int"),
            P("fuel_hours", 6, "burns for 6 hours", "int"),
        ],
        shape="review: as Holy Water (attack replacement, Dexterity DC) plus an area hazard and lamp fuel",
    ),
    *(
        S(
            "new_fact",
            SIB,
            f"equipment.adventuring_gear/{g}",
            (EQ, None, heading),
            clauses,
            {**NB, "no_family_like": NO_ILLUMINATION},
            params=params,
            shape="review: a light source; radii and the lit area are #211 geometry, the category is the illumination rule (play.exploration/light)",
        )
        for g, heading, clauses, params in (
            (
                "lamp",
                "#### Lamp (5 SP)",
                [
                    "A Lamp burns Oil as fuel to cast Bright Light in a 15-foot radius and Dim Light for an additional 30 feet."
                ],
                [
                    P("bright_feet", 15, "15-foot radius", "int"),
                    P("dim_extra_feet", 30, "additional 30 feet", "int"),
                ],
            ),
            (
                "lantern_hooded",
                "#### Lantern, Hooded (5 GP)",
                [
                    "A Hooded Lantern burns Oil as fuel to cast Bright Light in a 30-foot radius and Dim Light for an additional 30 feet.",
                    "As a Bonus Action, you can lower the hood, reducing the light to Dim Light in a 5-foot radius, or raise it again.",
                ],
                [
                    P("bright_feet", 30, "30-foot radius", "int"),
                    P("hooded_dim_feet", 5, "Dim Light in a 5-foot radius", "int"),
                ],
            ),
            (
                "candle",
                "#### Candle (1 CP)",
                [
                    "For 1 hour, a lit Candle sheds Bright Light in a 5-foot radius and Dim Light for an additional 5 feet."
                ],
                [
                    P("bright_feet", 5, "Bright Light in a 5-foot radius", "int"),
                    P("hours", 1, "For 1 hour", "int"),
                ],
            ),
            (
                "tinderbox",
                "#### Tinderbox (5 SP)",
                [
                    "Using it to light a Candle, Lamp, Lantern, or Torch—or anything else with exposed fuel—takes a Bonus Action.",
                    "Lighting any other fire takes 1 minute.",
                ],
                [P("other_fire_minutes", 1, "takes 1 minute", "int")],
            ),
        )
    ),
    # ---- Sight, Invisible and Hide --------------------------------------------
    S(
        "new_fact",
        OPEN,
        "glossary.hide/discern_sight",
        (GL, None, "#### Hide [Action]"),
        ["if you can see a creature, you can discern whether it can see you."],
        {**NB, "lead_family": "sensory_capability"},
        shape="review: a can-see predicate between two creatures (#211 sight); sensory_capability holds only a subject's own sense",
    ),
    S(
        "new_fact",
        OPEN,
        "glossary.invisible/concealed",
        (GL, None, "#### Invisible [Condition]"),
        [
            "You aren't affected by any effect that requires its target to be seen unless the effect's creator can somehow see you.",
            "Any equipment you are wearing or carrying is also concealed.",
        ],
        {
            **NB,
            "runtime": [
                {
                    "file": "src/afterworlds/pipeline/rpg/attacks.py",
                    "quote": '(_G + "invisible", "concealed"): "none",',
                }
            ],
        },
        shape="review: a targeting exclusion ('requires its target to be seen'), e.g. Holy Water's 'creature you can see'; the attack path marks it as not bearing on attacks",
    ),
    S(
        "new_fact",
        AUDIT,
        "glossary.invisible/attacks_affected",
        (GL, None, "#### Invisible [Condition]"),
        [
            "If a creature can somehow see you, you don't gain this benefit against that creature."
        ],
        {
            "admission": True,
            "facts": [
                {
                    "family": "advantage",
                    "fields": {
                        "state": "advantage",
                        "roll": {"actor": "subject", "context": "attack_roll"},
                    },
                }
            ],
            "runtime": [
                {
                    "file": "src/afterworlds/pipeline/rpg/attacks.py",
                    "quote": '(_G + "invisible", "attacks_affected"): "rolls",',
                }
            ],
        },
        exceptions=[
            D.X(
                "If a creature can somehow see you, you don't gain this benefit against that creature.",
                "the two advantage facts carry no see-you exception",
            )
        ],
        shape="review: the exception needs the can-see predicate (#211)",
        supersedes="typed_mixed",
    ),
    S(
        "new_fact",
        AUDIT,
        "glossary.grappled/attacks_affected",
        (GL, None, "#### Grappled [Condition]"),
        [
            "You have Disadvantage on attack rolls against any target other than the grappler."
        ],
        {
            "admission": True,
            "facts": [
                {
                    "family": "advantage",
                    "fields": {
                        "state": "disadvantage",
                        "roll": {"actor": "subject", "context": "attack_roll"},
                    },
                }
            ],
            "runtime": [
                {
                    "file": "src/afterworlds/pipeline/rpg/attacks.py",
                    "quote": '(_G + "grappled", "attacks_affected"): "rolls",',
                }
            ],
        },
        exceptions=[
            D.X(
                "other than the grappler",
                "the typed Disadvantage has no target exclusion",
            )
        ],
        shape="review: a target exclusion (the condition's source creature); the typed fact and the attack path's 'rolls' handling apply Disadvantage against the grappler too",
        blocker="traced: guarded refusal, not a wrong result (the mixed component refuses in attacks._conditions; tests/pipeline/rpg/test_grapple_frightened_witness.py); needs the target_role qualifier (Owner decision A, review-15d-m2/grapple/decision.md)",
        supersedes="typed_mixed",
    ),
    S(
        "new_fact",
        SIB,
        "glossary.blinded/cant_see",
        (GL, None, "#### Blinded [Condition]"),
        ["You can't see and automatically fail any ability check that requires sight."],
        {
            "admission": True,
            "facts": [
                {
                    "family": "automatic_outcome",
                    "fields": {
                        "outcome": "failure",
                        "roll": {"actor": "subject", "context": "ability_check"},
                    },
                }
            ],
        },
        exceptions=[
            D.X(
                "any ability check that requires sight",
                "the typed automatic failure has no requires-sight qualifier, so it reads as every ability check",
            )
        ],
        shape="review: a requires-sight qualifier on the check (#211)",
    ),
    S(
        "runtime_only",
        AUDIT,
        "glossary.opportunity_attacks/opportunity_attack",
        (GL, None, "#### Opportunity Attacks"),
        [
            "You can make an Opportunity Attack when a creature that you can see leaves your reach using its action, its Bonus Action, its Reaction, or one of its speeds."
        ],
        {
            "admission": True,
            "runtime": [
                {
                    "file": "src/afterworlds/pipeline/rpg/capability.py",
                    "quote": '("glossary.opportunity_attacks", "opportunity_attack"),',
                }
            ],
        },
        shape="none: the trigger and the can-see test are untyped but executed by the #211 M2b Opportunity Attack path, governed by this component",
        supersedes="typed_mixed",
    ),
    S(
        "out",
        AUDIT,
        "character_origins.elf/trance",
        (CO, None, "#### Elf"),
        ["You don't need to sleep, and magic can't put you to sleep."],
        {
            "admission": True,
            "facts": [
                {
                    "family": "rest_alternative",
                    "fields": {"finish_in_hours": 4, "rest": "long_rest"},
                }
            ],
            "authority": [{"file": ISSUE, "quote": "**3. Play a full level 1"}],
        },
        note="The rest alternative is typed; the magical-sleep immunity is unexpressed and matters only against spells (M3).",
        supersedes="typed_mixed",
    ),
    # ---- Light, obscurement and senses ---------------------------------------
    S(
        "new_fact",
        SIB,
        "glossary.darkvision/darkvision",
        (GL, None, "#### Darkvision"),
        [
            "If you have Darkvision, you can see in Dim Light within a specified range as if it were Bright Light and in Darkness within that range as if it were Dim Light.",
            "You discern colors in that Darkness only as shades of gray.",
        ],
        {
            **NB,
            "lead_family": "sensory_capability",
            "runtime": [
                {
                    "file": "src/afterworlds/ingestion/mechanical/representation.py",
                    "quote": "the printed senses are the extension seam",
                }
            ],
        },
        shape="review (schema): sensory_capability with range_feet fits, but Sense declares only SIGHT and HEARING; adding DARKVISION is an enum extension. Species ranges are the SIB darkvision rows of the original",
    ),
    S(
        "new_fact",
        SIB,
        "glossary.tremorsense/tremorsense",
        (GL, None, "#### Tremorsense"),
        [
            "A creature with Tremorsense can pinpoint the location of creatures and moving objects within a specific range, provided that the creature with Tremorsense and anything it is detecting are both in contact with the same surface (such as the ground, a wall, or a ceiling) or the same liquid.",
            "Tremorsense can't detect creatures or objects in the air, and it doesn't count as a form of sight.",
        ],
        {**NB, "lead_family": "sensory_capability"},
        shape="review (schema): as Darkvision; Stonecunning grants it (character-origins.md:176)",
    ),
    S(
        "new_fact",
        SIB,
        "glossary.blindsight/blindsight",
        (GL, None, "#### Blindsight"),
        [
            "Within that range, you can see anything that isn't behind Total Cover even if you have the Blinded condition or are in Darkness.",
            "Moreover, in that range, you can see something that has the Invisible condition.",
        ],
        {**NB, "lead_family": "sensory_capability"},
        shape="review (schema): M2 share of S-creature-senses (attack, Hide, Search outcomes)",
    ),
    S(
        "new_fact",
        SIB,
        "glossary.truesight/truesight",
        (GL, None, "#### Truesight"),
        [
            "You can see in normal and magical Darkness.",
            "You see creatures and objects that have the Invisible condition.",
        ],
        {**NB, "lead_family": "sensory_capability"},
        shape="review (schema): M2 share of S-creature-senses; illusions and transformations are M4",
    ),
    *(
        S(
            "new_fact",
            SIB,
            f"glossary.{g}/{g}",
            (GL, None, heading),
            [clause],
            {**NB, "no_family_like": NO_ILLUMINATION},
            shape="review: an illumination category and its obscurement; no illumination family",
        )
        for g, heading, clause in (
            (
                "bright_light",
                "#### Bright Light",
                "Bright Light is normal illumination.",
            ),
            (
                "dim_light",
                "#### Dim Light",
                "An area with Dim Light is Lightly Obscured.",
            ),
            ("darkness", "#### Darkness", "An area of Darkness is Heavily Obscured."),
        )
    ),
    S(
        "new_fact",
        SIB,
        "play.exploration/light",
        (PG, None, "#### Light"),
        [
            "Bright Light lets most creatures see normally.",
            "Dim Light, also called shadows, creates a Lightly Obscured area.",
            "Darkness creates a Heavily Obscured area.",
        ],
        {**NB, "no_family_like": NO_ILLUMINATION},
        shape="review: as the glossary illumination entries",
    ),
    S(
        "new_fact",
        SIB,
        "glossary.heavily_obscured/heavily_obscured",
        (GL, None, "#### Heavily Obscured"),
        [
            "You have the Blinded condition while trying to see something in a Heavily Obscured space."
        ],
        {
            **NB,
            "facts": [
                {
                    "component": "play.exploration/heavily_obscured",
                    "family": "condition_effect",
                    "fields": {"condition": "blinded", "effect": "applies"},
                }
            ],
        },
        shape="review: reuse play.exploration's condition_effect, which lacks the while-trying-to-see qualifier",
    ),
    S(
        "new_fact",
        SIB,
        "glossary.lightly_obscured/lightly_obscured",
        (GL, None, "#### Lightly Obscured"),
        [
            "You have Disadvantage on Wisdom (Perception) checks to see something in a Lightly Obscured space."
        ],
        {
            **NB,
            "facts": [
                {
                    "component": "play.exploration/lightly_obscured",
                    "family": "advantage",
                    "fields": {"state": "disadvantage"},
                }
            ],
        },
        shape="review: reuse play.exploration's advantage fact, which lacks the to-see qualifier",
    ),
    S(
        "new_fact",
        SIB,
        "play.exploration/heavily_obscured",
        (PG, None, "#### Obscured Areas"),
        [
            'You have the Blinded condition (see "Rules Glossary") when trying to see something there.'
        ],
        {
            "admission": True,
            "facts": [
                {"family": "condition_effect", "fields": {"condition": "blinded"}}
            ],
        },
        exceptions=[
            D.X(
                "when trying to see something there",
                "the typed Blinded applies with no qualifier",
            )
        ],
        shape="review: the sight qualifier (#211); as typed, Blinded reads as applying to anything in the area",
    ),
    S(
        "new_fact",
        SIB,
        "play.exploration/lightly_obscured",
        (PG, None, "#### Obscured Areas"),
        ["you have Disadvantage on Wisdom (Perception) checks that rely on sight."],
        {
            "admission": True,
            "facts": [{"family": "advantage", "fields": {"state": "disadvantage"}}],
        },
        exceptions=[
            D.X(
                "that rely on sight",
                "the typed Disadvantage covers every Perception check",
            )
        ],
        shape="review: the sight qualifier (#211)",
    ),
    S(
        "out",
        SIB,
        "play.exploration/special_senses",
        (PG, None, "#### Special Senses"),
        ['"Rules Glossary" defines the following special senses:'],
        {"no_mechanical_clause": True},
        note="A list of the four glossary senses, each a row above.",
    ),
    S(
        "new_fact",
        SIB,
        "monsters.parts_of_a_stat_block/senses",
        (MO, None, "### Senses"),
        [
            "The Senses entry specifies a monster's Passive Perception score, as well as any special senses the monster possesses."
        ],
        {**NB, "no_family_like": NO_CREATURE_SENSE},
        shape="review: creature profiles type size, speed, skills and attacks but no senses or Passive Perception (checked on the goblin profiles); M2-HID-05 needs them",
    ),
    S(
        "new_fact",
        SIB,
        "glossary.stat_block/senses",
        (GL, None, None),
        [
            "This entry lists the monster's special senses, such as Darkvision, and its Passive Perception."
        ],
        {**NB, "no_family_like": NO_CREATURE_SENSE},
        shape="review: as monsters.parts_of_a_stat_block/senses",
    ),
    # ---- Improvised weapons --------------------------------------------------
    S(
        "new_fact",
        OPEN,
        "glossary.improvised_weapons/improvised_weapons",
        (GL, None, "#### Improvised Weapons"),
        [
            "if you use a Ranged weapon to make a melee attack or throw a Melee weapon that lacks the Thrown property, the weapon counts as an improvised weapon."
        ],
        {**NB},
        chooser="gamemaster",
        shape="review: the fixed misuse cases are code-decidable; which objects count is contextual (C27 contextual_applicability)",
    ),
    S(
        "new_fact",
        OPEN,
        "glossary.improvised_weapons/proficiency",
        (GL, None, "#### Improvised Weapons"),
        ["Don't add your Proficiency Bonus to attack rolls with an improvised weapon."],
        {**NB, "lead_family": "formula_attack"},
        params=[
            P(
                "adds_proficiency_bonus",
                False,
                "Don't add your Proficiency Bonus",
                "flag",
            )
        ],
        shape="reuse lead: formula_attack.adds_proficiency_bonus (Unarmed Strike)",
    ),
    S(
        "new_fact",
        OPEN,
        "glossary.improvised_weapons/range",
        (GL, None, "#### Improvised Weapons"),
        [
            "If you throw the weapon, it has a normal range of 20 feet and a long range of 60 feet."
        ],
        {**NB},
        params=[
            P("normal_feet", 20, "normal range of 20 feet", "int"),
            P("long_feet", 60, "long range of 60 feet", "int"),
        ],
    ),
    S(
        "new_fact",
        SIB,
        "glossary.improvised_weapons/damage",
        (GL, None, "#### Improvised Weapons"),
        [
            "On a hit, the weapon deals 1d4 damage of a type the GM thinks is appropriate for the object."
        ],
        {**NB},
        params=[P("damage", "1d4", "deals 1d4 damage", "dice")],
        chooser="gamemaster",
        shape="review: 1d4 is fixed; the damage type is the GameMaster's",
    ),
    S(
        "runtime_only",
        SIB,
        "glossary.improvised_weapons/weapon_equivalents",
        (GL, None, "#### Improvised Weapons"),
        [
            "If an improvised weapon resembles a Simple or Martial weapon, the GM may say it functions as that weapon and uses that weapon's rules."
        ],
        {"gamemaster": "the GM may say it functions as that weapon"},
        chooser="gamemaster",
    ),
    # ---- Search and Study -----------------------------------------------------
    *(
        S(
            "new_fact",
            SIB,
            f"glossary.{a}/{a}_check",
            (GL, None, heading),
            [clause],
            {**NB, "lead_family": "ability_check"},
            params=[P("ability", ability, word, "text")],
            shape="review: the action's fixed ability (ability_check family); no Search/Study operation (runtime-status actions.no_operation)",
        )
        for a, heading, clause, ability, word in (
            (
                "search",
                "#### Search [Action]",
                "When you take the Search action, you make a Wisdom check to discern something that isn't obvious.",
                "wisdom",
                "a Wisdom check",
            ),
            (
                "study",
                "#### Study [Action]",
                "When you take the Study action, you make an Intelligence check to study your memory, a book, a clue, or another source of knowledge and call to mind an important piece of information about it.",
                "intelligence",
                "an Intelligence check",
            ),
        )
    ),
    *(
        S(
            "runtime_only",
            OPEN,
            f"glossary.{a}/{a}_skills",
            (GL, None, heading),
            [clause],
            {
                "gamemaster": "suggests which skills are applicable",
                "runtime": [
                    {
                        "file": "src/afterworlds/pipeline/rpg/capability.py",
                        "quote": "an ability, optionally a skill it governs, and a GameMaster-selected",
                    }
                ],
            },
            chooser="gamemaster",
            note="The table only suggests skills; difficulty_check takes the ability and optional skill the GameMaster picks.",
        )
        for a, heading, clause in (
            (
                "search",
                "#### Search [Action]",
                "The Search table suggests which skills are applicable when you take this action, depending on what you're trying to detect.",
            ),
            (
                "study",
                "#### Study [Action]",
                "The Areas of Knowledge table suggests which skills are applicable to various areas of knowledge.",
            ),
        )
    ),
    # ---- Starting at higher levels -------------------------------------------
    S(
        "out",
        OPEN,
        "character_creation.starting_at_higher_levels/creating_your_character",
        (CC, None, "### Creating Your Character"),
        [
            "You begin with the minimum amount of XP required to reach your starting level."
        ],
        {
            "json": [
                {
                    "file": COVERAGE,
                    "path": [
                        "shared",
                        "progression",
                        2,
                        "inventory",
                        "character_creation.starting_at_higher_levels/creating_your_character",
                    ],
                    "equals": ["open", "M1", 3, []],
                }
            ]
        },
        blocker="unknown (runtime-status progression.starting_at_higher_levels): whether M2 setup must create a level 2-5 character directly; if so this needs the XP-by-level table and a setup gate",
    ),
    # ---- Tools general (proficiencies) ---------------------------------------
    S(
        "existing",
        SIB,
        "equipment.tools/tool_proficiency",
        (EQ, None, "### Tool Proficiency"),
        [
            "If you have proficiency with a tool, add your Proficiency Bonus to any ability check you make that uses the tool.",
            "If you have proficiency in a skill that's used with that check, you have Advantage on the check too.",
            "Your features might give you proficiency with a tool.",
        ],
        {
            "facts": [
                {
                    "component": "play.proficiency/tool_proficiency",
                    "family": "proficiency_application",
                    "fields": {"proficiency": "tool"},
                },
                {
                    "component": "play.proficiency/tool_proficiency",
                    "family": "advantage",
                    "fields": {"requires_proficiencies": ["skill", "tool"]},
                },
            ]
        },
    ),
    S(
        "existing",
        SIB,
        "equipment.tools/ability",
        (EQ, "## Tools", None),
        [
            "This entry lists the ability to use when making an ability check with the tool."
        ],
        {
            "facts": [
                {
                    "component": "equipment.tools.thieves_tools/thieves_tools",
                    "family": "tool_entry",
                    "fields": {"ability": "dexterity"},
                }
            ]
        },
        note="Every tool option carries tool_entry.ability (thieves' tools shown).",
    ),
    S(
        "existing",
        SIB,
        "equipment.tools/variants",
        (EQ, "## Tools", None),
        ["Each requires a separate proficiency."],
        {
            "facts": [
                {
                    "component": "equipment.tools.gaming_set/gaming_set",
                    "family": "tool_variants",
                    "fields": {"separate_proficiency": True},
                }
            ]
        },
    ),
    S(
        "existing",
        SIB,
        "equipment.tools/utilize",
        (EQ, "## Tools", None),
        ["You can do one of those things each time you take the action."],
        {
            "facts": [
                {
                    "component": "equipment.tools.thieves_tools/thieves_tools",
                    "family": "tool_activity",
                    "fields": {"activity": "pick_a_lock"},
                }
            ]
        },
        note="Each tool's Utilize entries are typed options (one is chosen per action).",
    ),
    S(
        "out",
        SIB,
        "equipment.tools/craft",
        (EQ, "## Tools", None),
        ["This entry lists what, if anything, you can craft with the tool."],
        {
            "authority": [
                {
                    "file": FINDINGS,
                    "quote": "Tool Craft lines that name goods are crafting, which is M4.",
                }
            ]
        },
    ),
    S(
        "out",
        SIB,
        "equipment.tools/tools",
        (EQ, "## Tools", None),
        [
            "A tool helps you make specialized ability checks, craft certain items, or both."
        ],
        {"no_mechanical_clause": True},
    ),
    S(
        "existing",
        SIB,
        "equipment.tools.artisans_tools/artisans_tools",
        (EQ, None, "#### Artisan's Tools"),
        ["Each of these tools requires a separate proficiency."],
        {
            "facts": [
                {
                    "component": "classes.monk/core_traits",
                    "family": "tool_proficiency_choice",
                    "fields": {"count": 1},
                }
            ]
        },
        note="The category is a choice source (Monk, character-origins Tool Proficiency); each member tool is its own typed entry.",
    ),
    # ---- Conditions whose qualifier the typed fact drops ----------------------
    S(
        "new_fact",
        AUDIT,
        "glossary.deafened/cant_hear",
        (GL, None, "#### Deafened [Condition]"),
        [
            "You can't hear and automatically fail any ability check that requires hearing."
        ],
        {
            "admission": True,
            "facts": [
                {
                    "family": "automatic_outcome",
                    "fields": {
                        "outcome": "failure",
                        "roll": {"actor": "subject", "context": "ability_check"},
                    },
                }
            ],
        },
        exceptions=[
            D.X(
                "any ability check that requires hearing",
                "the typed automatic failure has no requires-hearing qualifier",
            )
        ],
        shape="review: as Blinded's requires-sight qualifier",
    ),
    S(
        "new_fact",
        AUDIT,
        "glossary.frightened/ability_checks_and_attacks_affected",
        (GL, None, "#### Frightened [Condition]"),
        [
            "You have Disadvantage on ability checks and attack rolls while the source of fear is within line of sight."
        ],
        {
            "admission": True,
            "facts": [
                {
                    "family": "advantage",
                    "fields": {
                        "state": "disadvantage",
                        "roll": {"context": "attack_roll"},
                    },
                }
            ],
            "runtime": [
                {
                    "file": "src/afterworlds/pipeline/rpg/attacks.py",
                    "quote": '(_G + "frightened", "ability_checks_and_attacks_affected"): "rolls",',
                }
            ],
        },
        exceptions=[
            D.X(
                "while the source of fear is within line of sight",
                "the typed Disadvantage is unconditional",
            )
        ],
        shape="review: a line-of-sight-to-source qualifier (#211)",
        blocker="runtime defect lead: the attack path applies the unconditional Disadvantage ('rolls'); not traced end to end",
    ),
    # ---- Feat description rules ------------------------------------------------
    S(
        "runtime_only",
        SIB,
        "feats.feat_descriptions/repeatable",
        (FE, None, "### Parts of a Feat"),
        [
            'A feat can be taken only once unless its description states otherwise in a "Repeatable" subsection.'
        ],
        {
            "runtime": [
                {
                    "file": "src/afterworlds/pipeline/rpg/grants.py",
                    "quote": "be taken only once unless its description states otherwise in a",
                }
            ]
        },
    ),
    S(
        "runtime_only",
        SIB,
        "feats.feat_descriptions/prerequisite",
        (FE, None, "### Parts of a Feat"),
        [
            "To take a feat, you must meet any prerequisite in its description unless a feature allows you to take the feat without the prerequisite."
        ],
        {
            "runtime": [
                {
                    "file": "src/afterworlds/pipeline/rpg/grants.py",
                    "quote": 'f"{feat_key} requires character level "',
                }
            ]
        },
        note="The prerequisites themselves are typed (feat_prerequisite); grants.py enforces them per selection.",
    ),
    S(
        "existing",
        SIB,
        "feats.feat_descriptions/category",
        (FE, None, "### Parts of a Feat"),
        [
            "If you're instructed to choose a feat from a specific category, such as the Origin category, that category must appear under the feat's name."
        ],
        {
            "facts": [
                {
                    "component": "feats.alert/category",
                    "family": "feat_prerequisite",
                    "fields": {"category": "origin"},
                },
                {
                    "component": "character_origins.human/versatile",
                    "family": "feat_choice",
                    "fields": {"category": "origin"},
                },
            ]
        },
    ),
    *(
        S(
            "out",
            SIB,
            f"feats.feat_descriptions/{c}",
            (FE, None, "## Feat Descriptions"),
            [clause],
            {"no_mechanical_clause": True},
        )
        for c, clause in (
            (
                "categories",
                "The feats that follow are organized by category—Origin, General, Fighting Style, or Epic Boon—and alphabetized in each category.",
            ),
            ("benefit", "If you have a feat, you gain its benefits."),
        )
    ),
    # ---- Ammunition -------------------------------------------------------------
    S(
        "existing",
        SIB,
        "equipment.adventuring_gear/ammunition",
        (EQ, None, "#### Ammunition (Varies)"),
        ["Ammunition is required by a weapon that has the Ammunition property."],
        {
            "facts": [
                {
                    "component": "equipment.adventuring_gear.arrows/arrows",
                    "family": "ammunition_supply",
                    "fields": {},
                }
            ],
            "runtime": [
                {
                    "file": "src/afterworlds/pipeline/rpg/capability.py",
                    "quote": "The typed ammunition supplies a weapon attack fires",
                }
            ],
        },
    ),
    S(
        "out",
        SIB,
        "equipment.adventuring_gear/case_crossbow_bolt",
        (EQ, None, "#### Case, Crossbow Bolt (1 GP)"),
        ["A Crossbow Bolt Case holds up to 20 Bolts."],
        {"no_mechanical_clause": True},
        note="Capacity: loadout only.",
    ),
    # ---- Goods: bought at creation, used in M4 ---------------------------------
    *(
        S(
            "out",
            SIB,
            f"equipment.adventuring_gear/{g}",
            (EQ, None, f"#### {heading}"),
            [heading],
            {
                "authority": [
                    {
                        "file": TRIAGE,
                        "quote": "No M2 class or background A package holds it, and no M2 path uses its effect",
                    }
                ]
            },
            note="M2 share: buying at creation and carrying (S-creation-purchase), which read the gear table.",
        )
        for g, heading in (
            ("bucket", "Bucket (5 CP)"),
            ("case_map_or_scroll", "Case, Map or Scroll (1 GP)"),
            ("chain", "Chain (5 GP)"),
            ("chest", "Chest (5 GP)"),
            ("clothes_fine", "Clothes, Fine (15 GP)"),
            ("diplomats_pack", "Diplomat's Pack (39 GP)"),
            ("flask", "Flask (2 CP)"),
            ("hunting_trap", "Hunting Trap (5 GP)"),
            ("ink_pen", "Ink Pen (2 CP)"),
            ("ladder", "Ladder (1 SP)"),
            ("lock", "Lock (10 GP)"),
            ("magnifying_glass", "Magnifying Glass (100 GP)"),
            ("manacles", "Manacles (2 GP)"),
            ("paper", "Paper (2 SP)"),
            ("perfume", "Perfume (5 GP)"),
            ("pot_iron", "Pot, Iron (2 GP)"),
            ("ram_portable", "Ram, Portable (4 GP)"),
            ("shovel", "Shovel (2 GP)"),
            ("signal_whistle", "Signal Whistle (5 CP)"),
            ("spyglass", "Spyglass (1,000 GP)"),
            ("string", "String (1 SP)"),
            ("tent", "Tent (2 GP)"),
            ("vial", "Vial (1 GP)"),
        )
    ),
]
#: How a shared span's hand row decides a component that only shares it:
#: the weakest disposition wins.
RANK = {"existing": 0, "runtime_only": 1, "out": 2, "new_fact": 3}


def table_rows(lines: list[str], title: str) -> list[list[dict[str, Any]]]:
    """The body rows of the one table under *title*: each a list of
    ``{line, cell}`` with 1-based line numbers."""
    (t,) = [i for i, ln in enumerate(lines) if ln == title]
    end = next(i for i in range(t, len(lines)) if lines[i].strip() == "</table>")
    body = next(i for i in range(t, end) if lines[i].strip() == "<tbody>")
    rows, cur = [], []
    for i in range(body, end):
        s = lines[i].strip()
        m = re.fullmatch(r"<td>(.*)</td>", s)
        if m:
            cur.append({"line": i + 1, "cell": m.group(1)})
        elif s == "</tr>" and cur:
            rows.append(cur)
            cur = []
    return rows


def git_text(path: str) -> str:
    return subprocess.run(
        ["git", "show", f"{RUNTIME_COMMIT}:{path}"],
        cwd=REPO,
        capture_output=True,
        check=True,
        text=True,
        encoding="utf-8",
    ).stdout


def runtime_sources() -> dict[str, str]:
    names = subprocess.run(
        [
            "git",
            "ls-tree",
            "-r",
            "--name-only",
            RUNTIME_COMMIT,
            "src/afterworlds/pipeline/rpg",
        ],
        cwd=REPO,
        capture_output=True,
        check=True,
        text=True,
    ).stdout.split()
    return {n: git_text(n) for n in names if n.endswith(".py")}


def governing_tuple(src: dict[str, str], key: str) -> dict[str, str] | None:
    rec, comp = key.split("/")
    forms = [f'("{rec}", "{comp}")']
    if rec.startswith("glossary."):
        forms.append(f'(_G + "{rec[len("glossary."):]}", "{comp}")')
    for path in sorted(src):
        for f in forms:
            if f in src[path]:
                return {"file": path, "quote": f}
    return None


def first_rule(
    rules: list[dict[str, Any]], kind: dict[str, str], rec: str, comp: str
) -> dict[str, Any] | None:
    for r in rules:
        if "record" in r and not re.fullmatch(r["record"], rec):
            continue
        if "component" in r and not re.fullmatch(r["component"], comp):
            continue
        if "kind" in r and kind.get(rec) not in r["kind"]:
            continue
        # shortcut: tag/level rules need the private inventory row; only class
        # records (already in the original denominator) and tag-only rules use them.
        if "tag" in r or "level" in r:
            return None
        return r
    return None


def admission(idx: dict[str, Any], key: tuple[str, str]) -> list[int]:
    """Lengths of bound spans longer than a heading that no C27 fact claims."""
    return sorted(
        idx["span_len"][s]
        for s in idx["bound"].get(key, [])
        if idx["span_len"][s] > HEADING_MAX and not idx["claimed"].get(s)
    )


def pins() -> dict[str, str]:
    return {
        D.ORACLE: D.sha(REPO / D.ORACLE),
        **{f"{D.SOURCES}/{f}": D.sha(REPO / D.SOURCES / f) for f in FILES},
        **{p: D.sha(REPO / p) for p in (TRIAGE, COVERAGE, FINDINGS, ISSUE, *ORIGINAL)},
    }


def derive() -> dict[str, Any]:
    assert D.sha(REPO / D.ORACLE) == D.ORACLE_SHA
    oracle = json.loads((REPO / D.ORACLE).read_text(encoding="utf-8"))
    idx = D.oracle_index(oracle)
    text = {
        f: (REPO / D.SOURCES / f).read_text(encoding="utf-8").splitlines()
        for f in FILES
    }
    rows, errors = [], []
    for r in ROWS:
        try:
            out = D.build(r, text, idx)
            if r["table"]:
                out["table_sources"] = table_rows(text[r["where"]["file"]], r["table"])
            out["c27"]["unclaimed_over_heading"] = admission(
                idx, (r["record_key"], r["component_key"])
            )
            rows.append(out)
        except (AssertionError, ValueError, KeyError) as e:
            errors.append(f"{r['record_key']}/{r['component_key']}: {e!r}")
    if errors:
        raise SystemExit("\n".join(errors))
    hand = {f"{r['record_key']}/{r['component_key']}" for r in rows}
    assert len(hand) == len(rows), "a component has two rows"
    original = json.loads((REPO / ORIGINAL[0]).read_text(encoding="utf-8"))
    disp = json.loads((REPO / ORIGINAL[1]).read_text(encoding="utf-8"))["components"]
    done = set(disp) | {
        f"{r['record_key']}/{r['component_key']}" for r in original["rows"]
    }
    tri = json.loads((REPO / TRIAGE).read_text(encoding="utf-8"))
    kind = {r["semantic_key"]: r["kind"] for r in oracle["representation"]["records"]}
    src = runtime_sources()
    hand_by_span: dict[str, list[tuple[str, str]]] = {}
    for r in rows:
        for s in idx["bound"].get((r["record_key"], r["component_key"]), []):
            hand_by_span.setdefault(s, []).append(
                (f"{r['record_key']}/{r['component_key']}", r["disposition"])
            )
    auto, unreviewed = [], []
    for c in oracle["representation"]["components"]:
        key = f"{c['record_key']}/{c['semantic_key']}"
        if key in done or key in hand or c["record_key"].startswith("classes."):
            continue
        rule = first_rule(tri["rules"], kind, c["record_key"], c["semantic_key"])
        if rule is None or rule["scope"] not in ("M2", "split"):
            continue
        base = {
            "key": key,
            "area": rule["area"],
            "rule": rule["id"],
            "handling": c["handling"],
        }
        gov = governing_tuple(src, key)
        open_spans = admission(idx, (c["record_key"], c["semantic_key"]))
        open_ids = [
            s
            for s in idx["bound"].get((c["record_key"], c["semantic_key"]), [])
            if idx["span_len"][s] > HEADING_MAX and not idx["claimed"].get(s)
        ]
        if c["handling"] == "structured":
            auto.append({**base, "disposition": "existing", "mechanism": "structured"})
        elif c["handling"] == "mixed" and not open_spans:
            auto.append(
                {
                    **base,
                    "disposition": "existing",
                    "mechanism": "typed_mixed_admission",
                    "families": D.families(c),
                    "governed": gov,
                }
            )
        elif c["handling"] == "mixed" and all(s in hand_by_span for s in open_ids):
            covers = sorted({h for s in open_ids for h in hand_by_span[s]})
            auto.append(
                {
                    **base,
                    "disposition": max((d for _, d in covers), key=RANK.__getitem__),
                    "mechanism": "shared_span_hand_row",
                    "families": D.families(c),
                    "covered_by": [k for k, _ in covers],
                }
            )
        elif gov:
            auto.append(
                {
                    **base,
                    "disposition": "runtime_only",
                    "mechanism": "governing_tuple",
                    "evidence": gov,
                }
            )
        else:
            unreviewed.append({**base, "unclaimed_over_heading": open_spans})
    return {
        "about": (
            "C28 SOURCE SUPPLEMENT, review material only: not a candidate, not accepted, "
            "recorded or published, and no schema. It closes the original's 34 "
            "open_not_proposed cases and adds siblings and typed_mixed audits; "
            "the original c28-source.json and dispositions.json are unchanged."
        ),
        "baseline": {
            "oracle": Path(D.ORACLE).name,
            "schema": "5d-representation-schema-39",
            "runtime_commit": RUNTIME_COMMIT,
        },
        "pins": pins(),
        "rows": rows,
        "auto": auto,
        "unreviewed": unreviewed,
    }


def main() -> None:
    out = derive()
    (HERE / "supplement.json").write_text(
        json.dumps(out, indent=1, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    c: dict[str, int] = {}
    for r in out["rows"]:
        c[r["disposition"]] = c.get(r["disposition"], 0) + 1
    print(
        len(out["rows"]),
        "rows",
        c,
        len(out["auto"]),
        "auto",
        len(out["unreviewed"]),
        "unreviewed",
    )


if __name__ == "__main__":
    main()
