"""What the C23 inventory migration carries, credits and leaves open (CRD
Issue 15d, #231 M1): data only. ``migrate.py`` runs it.

The merged C21 inventory goes straight to the recorded C23. The C22 run
failed on the six published Trample cases, which need C23's Retaliation, so
C22 was never written. Notes saying "C22 types ..." name the release that
first typed a fact, which C23 carries; C23's own additions (Retaliation, the
Unarmed Strike, rerolls, Halfling Luck, Gift of the Depths) are said so.

* **Carried.** Every row the merged C21 inventory (``ada7b45b``) proves: 31
  ``guarded_refusal`` and 7 ``open`` with proof. The C21 label becomes the
  C23 label; ``ADDED`` appends a sentence and IDs.
* **Credited** (``NEW``): ``open`` -> ``guarded_refusal``. A row named in
  ``AC1_CREDIT`` takes a sentence generated from its AC1 cases; ``migrate``
  refuses if those cases name an omission or only a mask.
* **Partial** (``PARTIAL``): stays ``open`` with proof for what executes;
  the note names what is open.
* **Open, named** (``AC1_OPEN``): AC1 rows that credit nothing, with why.

Any proof-bearing row whose digest moved since ``ada7b45b`` needs its exact
``old -> new`` pin in ``DIGEST_REVIEWED`` with the reason its tests cover the
new facts.
"""

from __future__ import annotations

GUARDED = "guarded_refusal"
BASELINE_REF = "ada7b45b"

#: The recorded C23 (``.claude-pr/c23-scratch/recorded.md``), as the
#: generated header must name it. C22 (``294a6e72…``, ``b5bfe933-…``) is
#: superseded by digest and was never written to the inventory.
EXPECTED_HEADER = {
    "oracle_file": "srd-5-2-1-corpus-8781d4e0-a3b-c23.json",
    "oracle_sha256": (
        "sha256:feef6b382e2ba7dfcc47a30b917347517a8907361ab9e7b11fff0ff22e81224c"
    ),
    "projection_uuid": "4e35ede4-abc9-50bb-8e96-cb8a4942b8b1",
    "representation_schema": "5d-representation-schema-35",
    "adapter_version": "15b-d20-18",
}
#: The merged C21 inventory (#250, ``ada7b45b``).
BASELINE_HEADER = {
    "oracle_file": "srd-5-2-1-corpus-8781d4e0-a3b-c21.json",
    "oracle_sha256": (
        "sha256:53e9da063932f0674273df3538e9b0cdb670a449675fbbd354b6a0f63e135832"
    ),
    "projection_uuid": "cb7617d4-474c-57bb-8582-445d6d544202",
    "representation_schema": "5d-representation-schema-33",
    "adapter_version": "15b-d20-17",
    "manifest_version": "15b-manifest-13",
}
BASELINE_GUARDED = 31
BASELINE_PROVED = 38

# -- test files --------------------------------------------------------------

A1 = "tests/pipeline/rpg/test_ac1_contributor_comparison.py::"
T = "tests/pipeline/orchestrator/test_m1_contributor_turns.py::"
RC = "tests/pipeline/rpg/test_rage_combat.py::"
FL = "tests/pipeline/rpg/test_falls.py::"
GR = "tests/pipeline/rpg/test_c22_grant_runtime.py::"
CG = "tests/pipeline/rpg/test_c22_grant_certification.py::"
RET = "tests/pipeline/rpg/test_retaliation.py::"
RETT = "tests/pipeline/orchestrator/test_retaliation_turn.py::"
RER = "tests/pipeline/rpg/test_rerolls.py::"
RERT = "tests/pipeline/orchestrator/test_reroll_turn.py::"
GIFT = "tests/pipeline/rpg/test_gift_of_the_depths.py::"
C23C = "tests/pipeline/rpg/test_c23_certification.py::"
TR = "tests/ingestion/mechanical/test_relentless_trample_on_published_release.py::"
RR = (
    "tests/ingestion/mechanical/"
    "test_relentless_persistent_rage_on_published_release.py::"
)
TL = "tests/services/dnd5e_state/test_trait_legality.py::"
BAC = "tests/services/dnd5e_state/test_base_armor_class_legality.py::"
CERT = "tests/pipeline/rpg/test_certification.py::"
PI = "tests/pipeline/rpg/test_printed_initiative.py::"
CCT = "tests/pipeline/rpg/test_created_creature_turns.py::"
CTT = "tests/pipeline/orchestrator/test_created_creature_turn.py::"

#: AC1's controlled negatives (#231 AC1: "removing or bypassing a known
#: contributor"), each with the rows whose detection it proves. Linked
#: wherever those rows are; the ones that edit a runtime registry are
#: injected and declared in ``NEGATIVES``.
AC1_CONTROLS: dict[str, tuple[str, ...]] = {
    "test_dropping_a_feature_from_the_runtime_list_is_reported_as_an_omission": (
        "rogue_evasion",
    ),
    "test_dropping_a_species_trait_from_the_runtime_list_is_reported": (
        "dwarven_resilience",
    ),
    "test_bypassing_regeneration_is_reported": ("regeneration",),
    "test_bypassing_the_zero_hp_hold_is_reported": ("misty_escape",),
    "test_bypassing_zero_hp_save_discovery_is_reported": (
        "aura_of_protection",
        "undead_fortitude",
    ),
    "test_bypassing_a_typed_damage_grant_is_reported": (
        "dwarven_resilience",
        "night_spirit",
    ),
    "test_dropping_an_attack_contributor_is_reported": ("sneak_attack",),
    "test_dropping_an_initiative_contributor_is_reported": ("thiefs_reflexes",),
    "test_bypassing_the_fall_guard_is_reported": (
        "slow_fall",
        "ring_of_feather_falling",
    ),
    "test_bypassing_the_turn_start_guard_is_reported": ("heroic_rally",),
}
#: The comparison's completeness: every source hit is reviewed, and an
#: unreviewed line is reported (linked on every AC1-credited row).
AC1_COMPLETE = [
    A1 + "test_every_source_hit_has_a_reviewed_disposition",
    A1 + "test_an_unreviewed_source_line_is_reported",
]

_MARKED = ("override", "bare")
#: The C22 grant and placement controls: each edits the authority index (a
#: grant or placement overridden, removed or omitted) and checks the refusal.
_STRIPPED = [
    *(
        CG + f"test_a_removed_held_damage_grant_refuses_before_any_damage[{p}]"
        for p in ("dim-override", "dim-bare", "bright-override", "bright-bare")
    ),
    *(
        CG + f"{name}[{m}]"
        for name in (
            "test_a_removed_grant_the_target_does_not_hold_leaves_damage_playable",
            "test_a_removed_species_damage_grant_refuses",
            "test_a_removed_save_advantage_refuses_through_its_contributor_hold",
            "test_a_removed_armor_class_base_refuses_through_its_contributor_hold",
            "test_a_removed_held_speed_increase_holds_the_move",
            "test_a_removed_held_speed_grant_holds_the_move",
        )
        for m in _MARKED
    ),
    CG + "test_an_override_retargeting_a_read_save_advantage_refuses",
    CG + "test_a_save_that_does_not_read_the_trait_leaves_it_uncertified",
]
_PLACEMENT_SPELLS = ("animate_objects", "find_steed", "giant_insect", "summon_dragon")
_PLACEMENT_OVERRIDE = {
    s: CERT + "test_an_override_of_a_spell_placement_refuses_combat_entry"
    f"[spells.{s}]"
    for s in _PLACEMENT_SPELLS
}
_STEED_CHANGED = [
    *(
        CERT + f"test_a_changed_find_steed_placement_refuses_turn_start_only[{c}]"
        for c in ("override", "placement-omitted")
    ),
    CERT + "test_turn_start_without_find_steeds_effect_is_missing_authority",
    CERT + "test_another_spells_placement_override_leaves_turn_start_certified",
]

#: Injected linked tests, by C21's tracer. Joined with C21's declared
#: negatives (read, never edited).
NEGATIVES: dict[str, str] = {
    **{
        A1 + name: "AC1 controlled negative: a known contributor is removed"
        for name in (
            "test_bypassing_regeneration_is_reported",
            "test_dropping_a_feature_from_the_runtime_list_is_reported_as_an_omission",
            "test_dropping_a_species_trait_from_the_runtime_list_is_reported",
        )
    },
    **{
        t: "C22 grant control: a grant is overridden or removed from the index"
        for t in _STRIPPED
    },
    **{
        t: "C22 placement control: a spell's placement is overridden or removed"
        for t in (*_PLACEMENT_OVERRIDE.values(), *_STEED_CHANGED)
    },
}


def ac1(*keys: str) -> list[str]:
    """Every AC1 ID that proves *keys*: the outcome and source citation per
    row, the controls naming the row, and the comparison's completeness."""
    out = [
        A1 + f"{name}[{k}]"
        for k in keys
        for name in (
            "test_the_code_matches_the_reviewed_outcome",
            "test_each_row_cites_its_source",
        )
    ]
    out += [A1 + c for c, rows in AC1_CONTROLS.items() if set(rows) & set(keys)]
    return out + AC1_COMPLETE


# -- AC1 rows ----------------------------------------------------------------

#: AC1 rows credited (``open`` -> ``guarded_refusal``) on the component the
#: row's cited source line falls in. Every applicable case executes or is
#: refused before any die naming the contributor.
AC1_CREDIT: dict[str, str] = {
    "alert": "feats.alert/initiative_proficiency",
    "archery": "feats.archery/archery",
    "aura_of_courage": "classes.paladin.aura_of_courage/aura_of_courage",
    "blessed_strikes": "classes.cleric.blessed_strikes/divine_strike",
    "boon_of_fate": "feats.boon_of_fate/improve_fate",
    "brave": "character_origins.halfling/brave",
    "combat_prowess": "feats.boon_of_combat_prowess/peerless_aim",
    "countercharm": "classes.bard.countercharm/countercharm",
    "cutting_words": "classes.bard.college_of_lore.cutting_words/cutting_words",
    "dark_ones_blessing": (
        "classes.warlock.fiend_patron.dark_ones_blessing/dark_ones_blessing"
    ),
    "deflect_attacks": "classes.monk.deflect_attacks/deflect_attacks",
    "disciplined_survivor": "classes.monk.disciplined_survivor/disciplined_survivor",
    "dragonborn_resistance": "character_origins.dragonborn/damage_resistance",
    "dwarven_resilience": "character_origins.dwarf/dwarven_resilience",
    "elemental_affinity": (
        "classes.sorcerer.draconic_sorcery.elemental_affinity/elemental_affinity"
    ),
    "elemental_fury": "classes.druid.elemental_fury/primal_strike",
    "elusive": "classes.rogue.elusive/elusive",
    "fey_ancestry": "character_origins.elf/fey_ancestry",
    "fiendish_resilience": (
        "classes.warlock.fiend_patron.fiendish_resilience/fiendish_resilience"
    ),
    "gnomish_cunning": "character_origins.gnome/gnomish_cunning",
    "grappler": "feats.grappler/attack_advantage",
    "halfling_luck": "character_origins.halfling/luck",
    "heroic_rally": "classes.fighter.champion.survivor/heroic_rally",
    "improved_critical": "classes.fighter.champion.improved_critical/improved_critical",
    "indomitable": "classes.fighter.indomitable/indomitable",
    "indomitable_might": "classes.barbarian.indomitable_might/indomitable_might",
    "irresistible_offense": "feats.boon_of_irresistible_offense/overwhelming_strike",
    "jack_of_all_trades": "classes.bard.jack_of_all_trades/jack_of_all_trades",
    "large_form": "character_origins.goliath/large_form",
    "mindless_rage": (
        "classes.barbarian.path_of_the_berserker.mindless_rage/mindless_rage"
    ),
    "monk_evasion": "classes.monk.evasion/evasion",
    "natures_ward": "classes.druid.circle_of_the_land.natures_ward/natures_ward",
    "night_spirit": "feats.boon_of_the_night_spirit/shadowy_form",
    "peerless_skill": "classes.bard.college_of_lore.peerless_skill/peerless_skill",
    "powerful_build": "character_origins.goliath/powerful_build",
    "radiant_strikes": "classes.paladin.radiant_strikes/radiant_strikes",
    "relentless_endurance": "character_origins.orc/relentless_endurance",
    "reliable_talent": "classes.rogue.reliable_talent/reliable_talent",
    "remarkable_athlete": (
        "classes.fighter.champion.remarkable_athlete/remarkable_athlete"
    ),
    "retaliation": "classes.barbarian.path_of_the_berserker.retaliation/retaliation",
    "ring_of_feather_falling": (
        "magic_items.ring_of_feather_falling/ring_of_feather_falling"
    ),
    "rogue_evasion": "classes.rogue.evasion/evasion",
    "slow_fall": "classes.monk.slow_fall/slow_fall",
    "sneak_attack": "classes.rogue.sneak_attack/sneak_attack",
    "stroke_of_luck": "classes.rogue.stroke_of_luck/stroke_of_luck",
    "studied_attacks": "classes.fighter.studied_attacks/studied_attacks",
    "superior_hunters_defense": (
        "classes.ranger.hunter.superior_hunters_defense/superior_hunters_defense"
    ),
    "tactical_mind": "classes.fighter.tactical_mind/tactical_mind",
    "thiefs_reflexes": "classes.rogue.thief.thiefs_reflexes/thiefs_reflexes",
    "uncanny_dodge": "classes.rogue.uncanny_dodge/uncanny_dodge",
    # Three AC1 rows on one component: every ancestry's benefit.
    "stones_endurance": "character_origins.goliath/giant_ancestry",
    "storms_thunder": "character_origins.goliath/giant_ancestry",
    "goliath_attack": "character_origins.goliath/giant_ancestry",
}
#: AC1 rows that add evidence to a carried row (its claim is unchanged).
AC1_ADDED: dict[str, str] = {
    "danger_sense": "classes.barbarian.danger_sense/danger_sense",
    "dark_ones_own_luck": (
        "classes.warlock.fiend_patron.dark_ones_own_luck/dark_ones_own_luck"
    ),
    "defensive_tactics": "classes.ranger.hunter.defensive_tactics/defensive_tactics",
    "feral_instinct": "classes.barbarian.feral_instinct/feral_instinct",
    "rage_resistance": "classes.barbarian.rage/damage_resistance",
    "rage_strength_save": "classes.barbarian.rage/strength_advantage",
    "relentless_rage": "classes.barbarian.relentless_rage/relentless_rage",
    "undead_fortitude": "monsters.zombies.zombie/traits",
    "regeneration": "monsters.troll.troll/traits",
    "aura_of_protection": "classes.paladin.aura_of_protection/aura_of_protection",
    "aura_of_devotion": (
        "classes.paladin.oath_of_devotion.aura_of_devotion/aura_of_devotion"
    ),
    "survivor_defy_death": "classes.fighter.champion.survivor/defy_death",
}
#: AC1 rows whose applicable cases are refused only through another
#: contributor: linked to their component, which stays open.
AC1_PARTIAL: dict[str, str] = {
    # Credit-shaped, but the component also holds spells nobody casts.
    "tiefling_resistance": "character_origins.tiefling/fiendish_legacy",
    "holy_nimbus": "classes.paladin.oath_of_devotion.holy_nimbus/holy_ward",
    "superior_critical": "classes.fighter.champion.superior_critical/superior_critical",
    # Its reroll executes, but gaining it (Heroic Warrior) is an AC1 omission.
    "heroic_inspiration": "glossary.heroic_inspiration/heroic_inspiration",
}
_CREATURE_GROUP = (
    "a creature trait group: each stat block's traits row holds several "
    "traits, so one member's case cannot guard the row"
)
#: AC1 rows that credit nothing, and why. Omissions keep their AC1 finding.
AC1_OPEN: dict[str, str] = {
    **{
        k: "an omission AC1 records (applicable case silent)"
        for k in (
            "aura_of_authority",
            "creature_evasion",
            "creature_start_turn_triggers",
            "damage_side_effects",
            "death_burst",
            "greater_magic_resistance",
            "heroic_warrior",
            "multiple_heads",
            "start_turn_bystander_auras",
            "superior_defense",
        )
    },
    **{
        k: _CREATURE_GROUP
        for k in (
            "absorption",
            "bloodied_frenzy",
            "legendary_resistance",
            "magic_resistance",
            "misty_escape",
        )
    },
    "magic_items": "a group of magic items with no single component",
    **{
        k: "AC1 reviews it with no case (not a contributor on these paths)"
        for k in (
            "bardic_inspiration",
            "engulf_save",
            "gift_of_the_protectors",
            "primal_knowledge",
            "staggering_blow",
            "sunlight",
        )
    },
}

# -- carried rows: added evidence ----------------------------------------------

_BARBARIAN_UD = "classes.barbarian.unarmored_defense/unarmored_defense"

#: Sentence and IDs appended to a carried row (beyond ``AC1_ADDED``).
ADDED: dict[str, tuple[str, list[str]]] = {
    _BARBARIAN_UD: (
        "Since C22 the Monk's base is typed and no longer refused here: a "
        "character holding both is decided as any two typed bases are (the "
        "recorded choice; none recorded with the bases differing refuses "
        "before any die), witnessed for the Monk alone.",
        [BAC + "test_an_unrecorded_choice_between_differing_bases_refuses_in_play"],
    ),
}
#: Carried note text C22 makes untrue: (exact old text, new text, why).
NOTE_EDITS: dict[str, list[tuple[str, str, str]]] = {
    _BARBARIAN_UD: [
        (
            "a Monk Unarmored Defense also held, an equipped",
            "an equipped",
            "C22 types the Monk's base; defense no longer refuses it",
        )
    ],
}
#: Carried linked IDs renamed on this branch (old -> new, why). Collected
#: with ``pytest --collect-only`` on 14 December 2026.
RENAMED: dict[str, tuple[str, str]] = {
    RC
    + "test_a_shield_that_ends_unarmored_defense_is_not_executed": (
        RC + "test_a_shield_that_ends_unarmored_defense_makes_it_inert",
        "the in-memory variant (still a C21 negative) now executes as the Monk's",
    ),
    "tests/services/dnd5e_state/test_base_armor_class_choice.py::"
    "test_a_choice_the_sheet_does_not_offer_writes_nothing[monk-unarmored-defense]": (
        "tests/services/dnd5e_state/test_base_armor_class_choice.py::"
        "test_a_choice_the_sheet_does_not_offer_writes_nothing"
        "[the-barbarians-for-a-monk]",
        "the same case: a Monk choosing the Barbarian's base writes nothing",
    ),
}
#: Carried linked IDs that no longer prove the carried claim (id -> why).
DROPPED: dict[str, str] = {
    RC
    + "test_monk_unarmored_defense_still_refuses": (
        "now test_monk_unarmored_defense_is_executed: C22 executes the Monk's "
        "base, credited on its own row"
    ),
}

# -- credited rows -----------------------------------------------------------

_FALLS = [
    FL + "test_a_fall_is_one_shown_record_of_its_dice",
    FL + "test_the_fall_takes_hit_points_and_leaves_the_mover_prone",
    FL + "test_a_short_fall_deals_no_damage_and_leaves_no_prone",
    FL + "test_a_fall_to_zero_hit_points_leaves_the_mover_dying_and_prone",
]
_HELD = T + "test_a_held_contributor_fails_the_turn_closed_before_any_die"
_UNRELATED = T + "test_an_unrelated_holder_plays_the_same_turns"
_MONK_AC = [
    RC + "test_monk_unarmored_defense_is_executed",
    RC + "test_monk_unarmored_defense_is_inert_behind_a_shield",
    BAC + "test_c22_types_the_monk_and_draconic_bases",
    BAC + "test_play_reads_the_monks_and_the_sorcerers_recorded_base",
    BAC + "test_a_shield_makes_the_monks_base_inert_but_not_the_sorcerers",
    BAC + "test_an_unrecorded_choice_between_differing_bases_refuses_in_play",
    BAC + "test_accept_offers_and_stores_each_typed_alternative[monk]",
    CERT + "test_an_override_of_a_c22_armor_class_base_refuses_the_target"
    "[classes.monk.unarmored_defense]",
]
_STAT_BLOCK_INITIATIVE = [
    *(
        PI + "test_a_creature_rolls_its_printed_modifier_at_initiative_and_on_joining"
        f"[{p}]"
        for p in (
            "monsters.mages.archmage-7-17",
            "monsters.aboleth.aboleth-7-17",
            "monsters.gray_ooze.gray_ooze--2-13",
            "monsters.invisible_stalker.invisible_stalker-7-22",
        )
    ),
    PI + "test_the_ordinary_cases_are_not_dexterity_readings",
    *(
        PI
        + "test_every_printed_profile_rolls_its_printed_modifier_through_the_adapter"
        + f"[{op}]"
        for op in ("start_encounter", "join_encounter")
    ),
    PI + "test_the_avatar_of_death_is_no_newcomer_for_want_of_hit_points",
    *(
        PI
        + f"test_a_stat_block_with_no_printed_initiative_is_never_rolled_in[{op}-{c}]"
        for op in ("start_encounter", "join_encounter")
        for c in (
            "spells.animate_objects.animated_object",
            "spells.find_steed.otherworldly_steed",
            "spells.giant_insect.giant_insect",
            "spells.summon_dragon.draconic_spirit",
        )
    ),
]

#: Credited rows beyond AC1's generated sentence: their own note (AC1's
#: sentence, where the row is in ``AC1_CREDIT``, follows it) and IDs.
NEW: dict[str, tuple[str, list[str]]] = {
    "character_origins.dwarf/dwarven_resilience": (
        "Executed on {release} (C22 types its Poison Resistance and its "
        "Advantage on saves against Poisoned): a hit's Poison part against a "
        "Dwarf plays through a delivered Turn; a recorded Poison Resistance is "
        "explained by the typed grant and plays, while the same entry on a "
        "Human refuses. Damage of any type reads the grant, so an override of "
        "the Dwarf refuses Fire damage too; a save against Poisoned names the "
        "trait, a house rule retargeting its Advantage refuses, and a "
        "Dexterity save imposing nothing does not read it. A removed "
        "Resistance or save Advantage refuses rather than playing without it.",
        [
            T + "test_a_bites_poison_part_against_a_dwarf_plays",
            GR + "test_a_recorded_response_its_typed_grant_explains_plays",
            TL + "test_an_omission_only_sheet_offers_and_applies_its_repair",
            CG + "test_an_override_of_a_grant_for_another_damage_type_refuses",
            CG + "test_a_save_names_the_trait_it_applies",
            CG + "test_an_override_retargeting_a_read_save_advantage_refuses",
            CG + "test_a_save_that_does_not_read_the_trait_leaves_it_uncertified",
            *(
                CG + f"{name}[{m}]"
                for name in (
                    "test_a_removed_species_damage_grant_refuses",
                    "test_a_removed_save_advantage_refuses_through_its_contributor_hold",
                )
                for m in _MARKED
            ),
        ],
    ),
    "feats.boon_of_the_night_spirit/shadowy_form": (
        "On {release}: a character's weapon attack reads the target's light, "
        "halving the damage in Dim Light and not in Bright Light. The grant is "
        "read in both, so an override of the feat refuses even in Bright "
        "Light, and a removed grant refuses before any damage in either; on a "
        "target without the feat, the same removal leaves damage playable.",
        [
            *(
                GR + f"test_a_weapon_attack_reads_a_night_spirit_targets_light[{p}]"
                for p in ("dim-1", "bright-3")
            ),
            *(
                CG + "test_an_override_of_a_conditional_grant_refuses_even_where_"
                f"it_does_not_apply[{p}]"
                for p in ("applies", "skipped")
            ),
            *(
                CG + f"test_a_removed_held_damage_grant_refuses_before_any_damage[{p}]"
                for p in ("dim-override", "dim-bare", "bright-override", "bright-bare")
            ),
            *(
                CG + "test_a_removed_grant_the_target_does_not_hold_leaves_damage_"
                f"playable[{m}]"
                for m in _MARKED
            ),
        ],
    ),
    "classes.monk.unarmored_defense/unarmored_defense": (
        "Executed on {release} (C22 types the Monk's base): an unarmored, "
        "unshielded Monk's Armor Class is 10 + Dexterity + Wisdom, and worn "
        "armor or a Shield makes it inert. A legacy sheet with no recorded "
        "choice between differing bases refuses in play, and an override of "
        "the typed base refuses the target. A recorded base the binding "
        "removed refuses through the held contributor rather than giving the "
        "ordinary base.",
        [
            *_MONK_AC,
            *(
                CG + "test_a_removed_armor_class_base_refuses_through_its_"
                f"contributor_hold[{m}]"
                for m in _MARKED
            ),
        ],
    ),
    "magic_items.ring_of_feather_falling/ring_of_feather_falling": (
        "Refused on {release}: a fall onto a wearer refuses before any effect.",
        [],
    ),
    "classes.monk.slow_fall/slow_fall": (
        "Refused on {release}: a fall onto a Monk 4+ fails the delivered Turn "
        "closed, with no map, sheet or audit write; a Monk 3 falls as usual.",
        [T + "test_a_fall_onto_a_slow_fall_monk_fails_the_turn_closed"],
    ),
    "glossary.falling/fall_damage": (
        "On {release}: ordinary falls execute (damage, Prone, dying); protected "
        "falls (Slow Fall, a worn Ring of Feather Falling) refuse before any "
        "effect.",
        [
            *ac1("slow_fall", "ring_of_feather_falling"),
            T + "test_a_fall_onto_a_slow_fall_monk_fails_the_turn_closed",
            *_FALLS,
        ],
    ),
    "classes.rogue.sneak_attack/sneak_attack": (
        "Refused on {release}: a Rogue's weapon attack refuses before any die "
        "through a delivered Turn; an unrelated holder plays the same Turn.",
        [_HELD + "[attack-sneak-attack]", _UNRELATED],
    ),
    "classes.fighter.champion.survivor/heroic_rally": (
        "Refused on {release}: a Bloodied Champion 18's turn start fails the "
        "delivered Turn closed before any die.",
        [_HELD + "[begin-turn-heroic-rally]", _UNRELATED],
    ),
    "classes.rogue.thief.thiefs_reflexes/thiefs_reflexes": (
        "Refused on {release}: a Thief 17's Initiative refuses before any die, "
        "so the delivered encounter does not start.",
        [_HELD + "[initiative-thiefs-reflexes]", _UNRELATED],
    ),
    "classes.warlock.fiend_patron.fiendish_resilience/fiendish_resilience": (
        "Refused on {release} through a delivered Turn (damage to the holder).",
        [_HELD + "[damage-fiendish-resilience]", _UNRELATED],
    ),
    "character_origins.dragonborn/damage_resistance": (
        "Executed on {release} (C22 types the ancestry's Resistance): a "
        "recorded ancestry plays; a breath on a Dragonborn recording none "
        "refuses before any die through a delivered Turn.",
        [T + "test_a_breath_on_an_unrecorded_dragonborn_refuses_before_any_die"],
    ),
    "character_origins.orc/relentless_endurance": (
        "On {release}: damage refuses before any die only where its most could "
        "drop the Orc to 0 (or the route does not know its most); a second hit "
        "in one Turn is measured from the Turn's starting Hit Points; an Orc "
        "already at 0 is not guarded.",
        [
            *(
                GR + "test_relentless_endurance_refuses_only_damage_that_could_"
                "drop_the_orc" + f"[{p}]"
                for p in (
                    "5-0-4-False",
                    "5-0-5-True",
                    "5-2-6-False",
                    "5-0-None-True",
                    "0-0-None-False",
                )
            ),
            GR + "test_an_actual_drop_to_zero_still_refuses_at_the_seam",
            GR + "test_a_second_hit_on_an_orc_in_one_turn_needs_a_later_turn",
            GR + "test_only_damage_to_an_orc_above_zero_counts_toward_the_turn_guard",
        ],
    ),
    "classes.barbarian.path_of_the_berserker.retaliation/retaliation": (
        "Executed on {release} (C23 types Retaliation; Owner choice A): on the "
        "published release, a Trampling Charge's failed-save damage on a "
        "raging Barbarian 11, shown or hidden, asks Retaliation after "
        "Relentless Rage while the Barbarian stands (struck back with the "
        "Handaxe, the Unarmed Strike offered beside it) and asks nothing once "
        "they are down. Guarded before any die: damage from within 5 feet or "
        "at an unstated distance while the Reaction is unspent and no offer "
        "follows it, the published hidden Scimitar within 5 feet among them, "
        "naming nothing hidden. A spent Reaction, a source stated beyond 5 "
        "feet, or an Incapacitated or Unconscious holder lets the damage "
        "play.",
        [
            # Not linked: GR's encounter-guard and hidden-hit tests, which
            # fail on C23 (their match predates C23's sequence refusal).
            GR + "test_a_spent_reaction_answers_nothing",
            GR + "test_retaliation_needs_its_source_within_5_feet",
            *(
                GR + f"test_a_target_that_cannot_take_reactions_is_not_held[{c}]"
                for c in ("incapacitated", "unconscious")
            ),
            RR + "test_a_hidden_hit_within_5_feet_holds_an_eligible_retaliation",
            *(
                TR + f"test_a_trampling_charge_asks_relentless_after_its_dice[{o}-{v}]"
                for o in ("succeeded", "failed", "declined")
                for v in ("shown", "hidden")
            ),
            *(
                RET + name
                for name in (
                    "test_the_selected_c23_types_retaliation_and_the_historical_"
                    "c22_does_not",
                    "test_on_the_historical_c22_an_offer_is_refused_before_any_die",
                    "test_a_hit_asks_and_striking_back_spends_the_reaction",
                    "test_damage_temporary_hit_points_absorb_still_asks",
                    "test_letting_it_go_spends_nothing_so_the_next_hit_asks_again",
                    "test_after_striking_back_a_second_hit_asks_nothing",
                    "test_the_player_chooses_the_weapon_among_the_offers",
                    "test_a_miss_asks_nothing_and_leaves_a_hidden_record",
                    "test_a_source_beyond_5_feet_needs_no_offer",
                    "test_a_reach_attack_must_state_the_distance",
                    "test_a_spent_reaction_needs_no_offer_and_refuses_one",
                    "test_an_eligible_hit_without_a_legal_offer_is_refused",
                    "test_without_a_sequence_the_player_cannot_be_asked",
                    "test_a_hidden_hit_is_offered_naming_nothing_of_it",
                    "test_a_source_judged_hidden_gives_the_typed_disadvantage",
                    "test_a_creature_s_save_effect_damage_offers_it_too",
                    "test_a_save_effect_must_state_the_distance",
                    "test_a_retaliation_that_drops_the_creature_lapses_its_other_"
                    "attack",
                    "test_the_question_pauses_and_resumes_on_the_same_dice",
                    "test_with_no_weapon_in_hand_the_unarmed_strike_is_their_one_way",
                    "test_a_raging_unarmed_strike_adds_rage_damage",
                    "test_the_prone_character_s_unarmed_strike_keeps_the_"
                    "disadvantage",
                    "test_the_gamemaster_can_neither_narrow_nor_split_the_choice",
                    "test_grapple_and_shove_are_held_before_any_die",
                    "test_the_unseen_rules_follow_the_judgment_never_the_visibility",
                )
            ),
            RETT + "test_the_bite_pauses_for_the_player_and_the_resume_delivers_"
            "their_choice",
            C23C + "test_the_weapon_attack_governs_what_a_retaliation_reads",
            C23C + "test_a_changed_reaction_rule_refuses_what_answers_damage",
            C23C + "test_a_removed_retaliation_holds_the_damage_it_could_answer",
        ],
    ),
    "character_origins.halfling/luck": (
        "Executed on {release} (C23 types Luck): a shown 1 on a D20 Test's d20 "
        "(either die under Advantage or Disadvantage, then the kept die is "
        "selected again) asks the holder and replays the reroll in place; a "
        "hidden roll never asks and Luck is taken. Guarded before any die: an "
        "untyped or unexecutable Luck shape, an override of the reroll, a "
        "holder with no sequence, and a character's die before binding; "
        "AC1's sequence-free cases below refuse naming it.",
        [
            RER + name
            for name in (
                "test_luck_rerolls_a_1_on_either_die_before_selection",
                "test_luck_is_a_d20_tests_d20_only",
                "test_typed_luck_executes_and_lifts_the_halfling_guard",
                "test_an_unexecutable_luck_shape_refuses_before_any_die",
                "test_a_shown_1_asks_the_holder_and_replays_the_reroll_in_place",
                "test_luck_on_either_advantage_die_then_the_kept_die_is_selected_"
                "again",
                "test_a_hidden_roll_never_asks_luck_is_taken",
                "test_an_override_of_a_reroll_refuses",
                "test_a_characters_die_before_binding_fails_closed",
                "test_preflight_and_bind_refuse_a_holder_without_a_sequence",
            )
        ]
        + [
            RERT + name
            for name in (
                "test_luck_rerolls_a_death_save",
                "test_luck_rerolls_the_one_under_disadvantage_and_keeps_the_lower_"
                "again",
                "test_luck_rerolls_a_save_forced_on_the_creatures_turn",
                "test_a_halflings_check_and_attack_refuse_stripped_luck_and_play_"
                "recorded",
                "test_a_contest_resolves_on_the_lucky_reroll",
            )
        ]
        + [C23C + "test_a_removed_luck_refuses_through_its_contributor_hold"],
    ),
    "monsters.parts_of_a_stat_block/initiative": (
        "Executed on {release} for all 336 creature profiles: the 324 printed "
        "ones roll d20 plus the printed modifier at Initiative and on joining "
        "(through the adapter, and never a Dexterity reading); the 8 "
        "sunlight-bearing ones roll it once the GameMaster determines their "
        "sunlight; the 4 that print none (the spells' own creatures) are never "
        "rolled in, and take their creating spell's placement on the creator's "
        "count. A ridden or unstated Otherworldly Steed refuses before any die.",
        [
            *_STAT_BLOCK_INITIATIVE,
            *(
                PI + f"test_its_creating_spell_places_it_on_its_creators_count[{c}-{s}]"
                for c, s in (
                    (
                        "spells.animate_objects.animated_object",
                        "spells.animate_objects",
                    ),
                    ("spells.find_steed.otherworldly_steed", "spells.find_steed"),
                    ("spells.giant_insect.giant_insect", "spells.giant_insect"),
                    ("spells.summon_dragon.draconic_spirit", "spells.summon_dragon"),
                )
            ),
            CTT + "test_a_stored_spell_creature_enters_on_its_creators_count",
            CTT + "test_a_stored_spell_creature_joins_behind_its_creator_with_no_die",
            CTT + "test_a_reinforcement_tied_with_the_creator_joins_after_its_creature",
            CTT + "test_a_steed_ridden_or_unstated_fails_the_turn_closed[None]",
            CTT + "test_a_steed_ridden_or_unstated_fails_the_turn_closed[True]",
            CTT + "test_an_unridden_steed_enters_and_its_turns_need_riding_restated",
            CTT + "test_a_creature_creators_steed_is_read_with_its_turn",
        ],
    ),
}
NEW_REASON = (
    "CRD Issue 15d (#231) M1 on the recorded C23: executed where play reaches "
    "it and refused before any die or mutation elsewhere (see note); linked "
    "proof runs on that release. Not playable: M1 closes no row."
)

# -- partial rows (stay open) ------------------------------------------------

#: A move names every record its priced Speed rests on, so an override of
#: one holds the move (``spatial_turn.SPEED_OVERRIDDEN``).
_SPEED_HELD = (
    "A move names the records its Speed rests on, and an override of one "
    "holds the move."
)
#: For rows whose every clause is now witnessed: still open, not credited
#: here, because crediting changes the reviewed guarded set.
_NO_CLAUSE_OPEN = (
    "Open: no clause is unwitnessed on the linked evidence; the row stays "
    "open pending the disposition review, which alone may credit it."
)
_SPEED_NOT_HELD = (
    CG + "test_an_override_of_a_speed_feature_not_held_leaves_the_move_priced"
)
_SPEED_TESTS = [
    CG + "test_a_move_names_what_its_speed_rests_on",
    CG + "test_an_override_of_a_recorded_speeds_source_or_worn_armor_holds_the_move",
    TL + "test_an_omitted_standing_grant_is_named_and_the_repair_adds_it",
    TL + "test_an_invented_value_is_named_for_removal",
    TL + "test_a_grant_cited_to_the_wrong_component_is_named",
    TL + "test_a_conditional_increase_is_never_standing",
    TL + "test_the_sheet_repair_applies_removals_and_determined_additions",
    GR + "test_a_valid_sheet_moves_and_an_omitted_walk_cannot_be_priced",
    *(
        GR + f"test_a_recorded_speed_its_sources_dont_grant_holds_every_move[{p}]"
        for p in ("increase-folded-in", "ordinary-inflated")
    ),
]
_SPECIES_SPEED = (
    "Partial on {release} (AC2): C22 types the species' walk Speed; setup and "
    "level-up name an omitted or invented Speed and its repair, and a sheet "
    "recording a Speed its sources don't grant is held before any move is "
    "priced. " + _SPEED_HELD + " Open: that override is witnessed on a Human "
    "only, and no removal of a species' Speed grant is witnessed."
)
_CREATED = (
    "Partial on {release}: the created creature's turn placement executes "
    "(Initiative, on its creator's count), and an override of the placement "
    "refuses starting and joining an encounter.{steed} Open: the spell "
    "itself is not cast (general spell execution is excluded)."
)
_STEED = (
    " A steed's own turn start reads Find Steed's placement (no other spell's "
    "does): an override or omission of that placement refuses begin_turn "
    "before any die, with end_turn still certified, and a missing effect "
    "refuses as missing authority."
)
PARTIAL: dict[str, tuple[str, list[str]]] = {
    **{
        f"character_origins.{s}/speed": (_SPECIES_SPEED, _SPEED_TESTS)
        for s in (
            "dragonborn",
            "dwarf",
            "elf",
            "gnome",
            "goliath",
            "halfling",
            "human",
            "orc",
            "tiefling",
        )
    },
    "character_origins.elf/elven_lineage": (
        "Partial on {release} (AC2): the Wood Elf walks 35 feet only, and a "
        "legacy Wood Elf is repaired to 35 feet in one request. Open: no "
        "override or removal of the Wood Elf's Speed grant is witnessed, and "
        "the lineages' spells are not cast.",
        [
            TL + "test_a_wood_elf_walks_35_feet_only",
            TL + "test_a_legacy_wood_elf_is_repaired_to_35_feet_in_one_request",
            TL + "test_a_choice_keyed_grant_follows_the_sheets_choice",
        ],
    ),
    "character_origins.tiefling/fiendish_legacy": (
        "Partial on {release}: the legacy's Resistance (C22). Open: the "
        "legacy's cantrip and spells are not cast.",
        [],
    ),
    "classes.barbarian.fast_movement/fast_movement": (
        "Partial on {release} (AC2): 10 feet more Speed unless in Heavy armor. "
        + _SPEED_HELD
        + " An override of Fast Movement holds the move even in Heavy armor, "
        "where it adds nothing, and a removed increase holds a Barbarian 5's "
        "move while a Barbarian 4's prices as usual. " + _NO_CLAUSE_OPEN,
        [
            GR + "test_fast_movement_adds_ten_feet_unless_in_heavy_armor",
            CG + "test_a_move_names_what_its_speed_rests_on",
            *(
                CG + f"test_an_override_of_a_held_speed_feature_holds_the_move[{p}]"
                for p in ("applies", "inert-in-heavy-armor")
            ),
            *(
                CG + f"test_a_removed_held_speed_increase_holds_the_move[{m}]"
                for m in _MARKED
            ),
        ],
    ),
    "classes.monk.unarmored_movement/unarmored_movement": (
        "Partial on {release} (AC2): the Speed increase follows Monk level and "
        "lapses with a Shield; an override of it on a character not holding "
        "it leaves the move priced. Open: the level 9 movement along vertical "
        "surfaces and across liquids, and no override or removal of a held "
        "Unarmored Movement is witnessed.",
        [
            GR + "test_unarmored_movement_follows_monk_level_and_lapses_with_a_shield",
            _SPEED_NOT_HELD,
        ],
    ),
    "classes.ranger.roving/roving": (
        "Partial on {release} (AC2): Climb and Swim equal to Speed, and the "
        "Speed increase; an override of it on a character not holding it "
        "leaves the move priced. Open: no override or removal of a held "
        "Roving is witnessed.",
        [
            GR + "test_climber_and_roving_give_climb_and_swim_equal_to_speed",
            _SPEED_NOT_HELD,
        ],
    ),
    "classes.rogue.thief.second_story_work/climber": (
        "Partial on {release} (AC2): a Climb Speed equal to Speed. A Climb "
        "grant removed from the index, by an override or bare, holds the "
        "move. " + _NO_CLAUSE_OPEN,
        [
            GR + "test_climber_and_roving_give_climb_and_swim_equal_to_speed",
            *(
                CG + f"test_a_removed_held_speed_grant_holds_the_move[{m}]"
                for m in _MARKED
            ),
        ],
    ),
    "classes.sorcerer.draconic_sorcery.draconic_resilience/draconic_resilience": (
        "Partial on {release} (AC2): C22 types its base Armor Class (10 + "
        "Dexterity + Charisma), which play reads and a Shield does not end; an "
        "override of it refuses the target. Open: its Hit Point maximum "
        "increase has no linked witness here.",
        [
            BAC + "test_c22_types_the_monk_and_draconic_bases",
            BAC + "test_play_reads_the_monks_and_the_sorcerers_recorded_base",
            BAC + "test_a_shield_makes_the_monks_base_inert_but_not_the_sorcerers",
            BAC
            + "test_a_draconic_sorcerer_chooses_on_the_sheet_where_setup_had_no_choice",
            CERT + "test_an_override_of_a_c22_armor_class_base_refuses_the_target"
            "[classes.sorcerer.draconic_sorcery.draconic_resilience]",
        ],
    ),
    **{
        f"spells.{s}/effect": (
            _CREATED.format(release="{release}", steed=_STEED * (s == "find_steed")),
            [
                PI
                + "test_its_creating_spell_places_it_on_its_creators_count"
                + f"[{c}-spells.{s}]",
                _PLACEMENT_OVERRIDE[s],
                *(
                    [
                        CERT
                        + "test_a_steeds_turn_start_governs_find_steeds_placement_only",
                        *_STEED_CHANGED,
                    ]
                    if s == "find_steed"
                    else []
                ),
            ],
        )
        for s, c in (
            ("animate_objects", "spells.animate_objects.animated_object"),
            ("find_steed", "spells.find_steed.otherworldly_steed"),
            ("giant_insect", "spells.giant_insect.giant_insect"),
            ("summon_dragon", "spells.summon_dragon.draconic_spirit"),
        )
    },
    "play.d20_tests/rerolls": (
        "Partial on {release} (C23 types the reroll rule): Heroic Inspiration "
        "and Halfling Luck reroll in the shared dice and the new roll is used; "
        "only the rerolled die may be rerolled again, and under Advantage or "
        "Disadvantage the kept die is selected again; player-rolled dice "
        "pause for the die, the question and the reroll, and a kept die "
        "completing a contest lends its row the resolution. Guarded: a reroll "
        "without the one-die limit, and an aggregate report of a pool holding "
        "a rerollable die. Open: rerolls from any other feature are not "
        "executed here (each is its own row).",
        [
            RER + "test_compose_reselects_the_kept_die_under_advantage_and_"
            "disadvantage",
            RER + "test_after_a_reroll_only_that_die_may_be_rerolled_again",
            RER + "test_a_reroll_without_the_one_die_limit_refuses",
            RER + "test_an_aggregate_report_of_a_rerollable_pool_is_refused",
            RER + "test_player_rolled_dice_pause_for_the_die_the_question_and_the_"
            "reroll",
            RER + "test_a_later_question_of_the_operation_follows_its_reroll_question",
            RER + "test_a_kept_die_completing_a_contest_lends_its_row_the_resolution",
            RERT + "test_a_shown_attack_pauses_after_the_die_and_the_resume_"
            "delivers_the_reroll",
            RERT + "test_a_stale_answer_and_a_failed_delivery_neither_reroll_nor_"
            "spend_twice",
            RERT + "test_a_reloaded_service_replays_the_pause_and_delivers_once",
            RERT + "test_a_physical_pool_reports_each_face_and_its_reroll",
            RERT + "test_an_end_turn_edge_draws_no_die_even_for_a_dying_holder",
            RERT + "test_the_authentic_s1_binding_keeps_luck_and_heroic_inspiration",
            RERT + "test_a_changed_s1_or_a_changed_governing_component_refuses",
            C23C + "test_every_operation_governs_the_reroll_rules",
            C23C + "test_a_changed_reroll_rule_refuses_every_operation",
            C23C + "test_without_a_reroll_rule_every_operation_is_missing_authority",
            C23C + "test_another_d20_tests_rule_leaves_the_operations_that_do_not_"
            "read_it",
        ],
    ),
    "play.d20_tests/heroic_inspiration": (
        "Partial on {release} (C23 types its expenditure): a holder may expend "
        "it to reroll any one of the roll's dice and must use the new roll; "
        "never both dice after Luck took one; it is "
        "spent once for the operation's record, and keeping the roll spends "
        "nothing. A hidden roll saves it unless the stored preference spends "
        "it on a natural 1, offered at setup only where play would execute "
        "it. Guarded: a reroll shape without its expenditure refuses. Open: "
        "gaining it is the glossary row's, still open.",
        [
            RER + name
            for name in (
                "test_heroic_inspiration_rerolls_any_of_its_dice_but_not_lucks",
                "test_hidden_rolls_take_luck_and_save_heroic_inspiration_by_default",
                "test_announce_offers_heroic_inspiration_on_a_hidden_roll_only_by_"
                "preference",
                "test_heroic_inspiration_without_its_expenditure_refuses",
                "test_setup_offers_no_preference_where_play_would_refuse_the_reroll",
                "test_the_hidden_preference_is_offered_with_resourceful_and_typed_"
                "heroic",
                "test_keep_leaves_the_roll_and_asks_nothing_more",
                "test_never_both_dice_heroic_after_luck_takes_the_same_die_only",
                "test_heroic_inspiration_is_spent_once_for_the_operations_record",
                "test_a_paused_operation_keeps_its_expenditure_for_its_record",
                "test_a_hidden_natural_1_spends_heroic_inspiration_only_by_"
                "preference",
                "test_without_a_holder_nothing_is_offered",
            )
        ]
        + [
            RERT + name
            for name in (
                "test_heroic_inspiration_rerolls_a_damage_die",
                "test_keeping_the_roll_spends_nothing_and_misses",
                "test_heroic_inspiration_rerolls_the_die_the_player_chooses_under_"
                "disadvantage",
                "test_a_hidden_save_never_asks_and_follows_the_standing_choice",
            )
        ],
    ),
    "glossary.heroic_inspiration/heroic_inspiration": (
        "Partial on {release} (C23 types its expenditure on play.d20_tests): "
        "a holder's die is rerolled through the shared dice and it is spent; "
        "a hidden roll follows the stored preference. Open: gaining it, as "
        "AC1 heroic_warrior records a Champion 10's turn start silent.",
        [RERT + "test_a_hidden_save_never_asks_and_follows_the_standing_choice"],
    ),
    **{
        f"glossary.unarmed_strike/{c}": (
            "Partial on {release} (C23 types the Unarmed Strike's attack): as "
            "a Berserker's Retaliation with no weapon in hand, it hits with "
            "Strength plus Proficiency Bonus for 1 plus Strength Bludgeoning "
            "with no die, Rage Damage added and Prone's Disadvantage kept; a "
            "changed Unarmed Strike refuses the weapon attack only, and "
            "untyped facts refuse the offer. Open: an Unarmed Strike outside "
            "Retaliation is held before any die, and Grapple and Shove are "
            "held.",
            [
                RET + "test_with_no_weapon_in_hand_the_unarmed_strike_is_their_one_way",
                RET + "test_a_raging_unarmed_strike_adds_rage_damage",
                RET + "test_the_prone_character_s_unarmed_strike_keeps_the_"
                "disadvantage",
                RET + "test_without_typed_unarmed_strike_facts_the_offer_is_refused",
                RET + "test_an_unarmed_strike_outside_retaliation_is_held",
                RET + "test_grapple_and_shove_are_held_before_any_die",
                C23C + "test_a_changed_unarmed_strike_refuses_the_weapon_attack_only",
                C23C + "test_the_unexecuted_grapple_option_governs_nothing",
            ],
        )
        for c in ("definition", "effect_choice", "damage_option")
    },
    "classes.warlock.eldritch_invocation_options.gift_of_the_depths/"
    "gift_of_the_depths": (
        "Partial on {release} (AC2; C23 types its Swim Speed): a chosen Gift "
        "swims at the character's Speed and follows an increase; below "
        "Warlock 5 (the Warlock level deciding) the pick is refused at setup "
        "and revision and grants nothing, while a stored low pick is never "
        "newly refused. Guarded: a stale schema choice holds nothing, a static "
        "duplicate is named for removal and holds the move, an override, a "
        "removed grant or a drifted source fails the guard closed. Open: the "
        "invocation's water breathing and its Water Breathing casting.",
        [
            GIFT + name
            for name in (
                "test_the_chosen_gift_swims_at_the_characters_speed",
                "test_the_swim_speed_follows_an_increase",
                "test_below_warlock_5_the_gift_is_refused_and_grants_nothing",
                "test_a_multiclass_character_below_warlock_5_is_refused",
                "test_no_validated_pick_no_swim_speed",
                "test_a_stale_schema_choice_holds_nothing",
                "test_recorded_c22_types_no_gift_swim_and_its_pick_holds_the_move",
                "test_a_static_duplicate_is_named_for_removal_and_holds_the_move",
                "test_a_swim_speed_citing_the_gift_without_the_pick_is_not_held",
                "test_an_override_of_the_gift_fails_the_guard_closed",
                "test_the_reviewed_text_resolved_on_the_span_keeps_the_guard_bound",
                "test_a_drifted_source_fails_the_guard_closed",
                "test_setup_and_revision_refuse_a_pick_below_warlock_5",
                "test_a_legal_pick_and_unrelated_revisions_are_not_refused",
                "test_a_stored_low_level_pick_is_never_newly_refused_and_level_5_"
                "holds_it",
            )
        ]
        + [C23C + "test_a_removed_gift_swim_holds_the_move_of_its_holder_only"],
    ),
}

#: The facts each moved, proof-bearing row's tests read, with the exact
#: digests (C21 at ``ada7b45b`` -> generated on the selected C23). A row C23
#: did not touch moves as C22 moved it; C23's own rows are said so.
_SPEED_WHY = "C22 adds its speed_grant; the AC2 sheet and move tests read it"
DIGEST_REVIEWED: dict[str, tuple[str, str, str]] = {
    "character_origins.dragonborn/damage_resistance": (
        "sha256:42dd42f77722840a4631b86a779e20ecd29967e5398678d976858f436d59d25e",
        "sha256:a2719cccce5acaacc95e88525d845dd8e127d5ea9560042c575d30dccae5d979",
        "C22 adds its damage_response_grant; AC1 dragonborn_resistance and the "
        "delivered breath Turn read it",
    ),
    "character_origins.dragonborn/speed": (
        "sha256:396b95f7239ace920e8c5fae1b5b895ea2174778ea37a949bea803da34bc506f",
        "sha256:7184cd6773a5d97b4e3143c92dec799a5270ccbdb39ea8b7473ed9f59150ca32",
        _SPEED_WHY,
    ),
    "character_origins.dwarf/dwarven_resilience": (
        "sha256:8aabcf3e670bbcd769f7d7b086fafe3419d67a27847bcb9368fe7505d301a7ef",
        "sha256:33226f6edadad476f5636d2094e1abb7b611f0afbb62c0e525d360224e7bfe31",
        "C22 adds its damage_response_grant and condition_save_advantage; AC1 "
        "dwarven_resilience executes both, and the delivered Turn plays the "
        "Poison part",
    ),
    "character_origins.dwarf/speed": (
        "sha256:56a3f4d50ba6288a5103ec987fc1fe36945f681396636d5686715c405980b58b",
        "sha256:f0223632a1a9ea792e8d8caf81d0f5e23aa88e85e6c7015d057db599321ee1b0",
        _SPEED_WHY,
    ),
    "character_origins.elf/elven_lineage": (
        "sha256:f4517a1c32e56ccf480186dda0b2aed75120ff3481762d3cdd3cb4ce7ad6ab18",
        "sha256:b3cfef8a43dcc153be12aebd5ab6d8d9d937541ceb547679740eba76e1e7efcf",
        "C22 adds the Wood Elf's speed_grant; the Wood Elf tests read it",
    ),
    "character_origins.elf/speed": (
        "sha256:89f3c343569080759cad3a2c875543d9e562a84f09ab8b787c7206ffe4292447",
        "sha256:be38d729c8e4f39644e590b47aff1fb5f013bae6d88542d90ad6084686c5fb5d",
        _SPEED_WHY,
    ),
    "character_origins.gnome/speed": (
        "sha256:51f457f3bab1f44ac3f9d43ff6a9107b16514d07367bdac1b006453d3bf3b6b6",
        "sha256:eaf985441fd5da1bb0a1b60463f7c386c933e1b1c81babb5c6d522b75e7729f7",
        _SPEED_WHY,
    ),
    "character_origins.goliath/speed": (
        "sha256:94f34a37f36993ca7af961c2ba1aa7a467ccb431f18d2fb2fb16f5cbf0437639",
        "sha256:3b9021421625e54ab1abc70fcadbe70aa39f28cf306d272fdce565a928f37161",
        _SPEED_WHY,
    ),
    "character_origins.halfling/speed": (
        "sha256:cf154caf78b7c67b49e0d60ff03bd77f53355317da5ccb4f517ea93e8de78371",
        "sha256:e65494588b34467658ea49ca131851c445e56507409999327e4da76629140977",
        _SPEED_WHY,
    ),
    "character_origins.human/speed": (
        "sha256:611e7d5ee7999b1f1213f3838432e144045759e5c9f87967e78b8cdeefd07301",
        "sha256:aff23bc1fdc75786c87792e58594226b094030dc270cf2fcbdd2df3e69a5fbf2",
        _SPEED_WHY,
    ),
    "character_origins.orc/speed": (
        "sha256:3e080e5505b0d34b5af5ac3acb35155a361cb3b17d5ef3de7b6006bc692f4573",
        "sha256:d849da788479ce88a196f3f3ac6aac5c708636dc4fb0048627f777a9d6ea21f1",
        _SPEED_WHY,
    ),
    "character_origins.tiefling/fiendish_legacy": (
        "sha256:92395368b93f4a4c96a8e16360828a6c2a853c554644c431d4d8fe65dd9d563b",
        "sha256:a8e29b38492432b667bca30c622a336086709910d6b1604b7572ebec39fdadf6",
        "C22 adds the legacies' damage_response_grant; AC1 tiefling_resistance "
        "reads it",
    ),
    "character_origins.tiefling/speed": (
        "sha256:97c840cdb46d1bba8973078d0c7e38ee9a5001f2ada56ad93b85fa4b93537c7c",
        "sha256:87b55712591dd085a26bc8e1eb08bacde250583af56506ae4008a89cb4969a5c",
        _SPEED_WHY,
    ),
    "classes.barbarian.fast_movement/fast_movement": (
        "sha256:b2959b743aa0e65d5be4903dadb928f764e17556d5ea36047d048ac67f6f7334",
        "sha256:1d49b23dbaf8d41926bf7931f66e834fd8cbd2904b1ae39f289f181db0a1de3d",
        "C22 adds its speed_increase; the Fast Movement test reads it",
    ),
    "classes.druid.circle_of_the_land.natures_ward/natures_ward": (
        "sha256:c35878bf68a48d2cead653162fe8e37393c9e229a3465e4c5365db175caf58db",
        "sha256:35831dce8e06eb107052ac36d116c1f2e08a12790a4f6fdbb3acca95cad5931c",
        "C22 adds its damage_response_grant; AC1 natures_ward still refuses "
        "before any die naming it (the grant is not read in play)",
    ),
    "classes.monk.unarmored_defense/unarmored_defense": (
        "sha256:3abe36bb3cb0ea361f54e3b4173e384b04ede7447c780386458147f578492820",
        "sha256:e27591039683eead94d704388c74a84c9cf8e0aa46b6e6517b1f21058365f3e6",
        "C22 adds its unarmored_armor_class; the Monk Armor Class tests read it",
    ),
    "classes.monk.unarmored_movement/unarmored_movement": (
        "sha256:e561ad886ba5dd57c7277ae39c6a9ce6fc9bb132030f46ff92613d09d4903418",
        "sha256:6ee48f1bbd3cac35c5cdd5ad7ff0a292c44b6420ca8945865e84e58873a8704a",
        "C22 adds its speed_increase; the Unarmored Movement test reads it",
    ),
    "classes.ranger.roving/roving": (
        "sha256:d61c47a5a81b79e502539cf23c04406ed7f0482a5a78a009d15a5563dfbedbb4",
        "sha256:f60ec5556bbb5e2ce7c7bc2209687f6cb488b45431655a2a9ea99b0e7e091b1d",
        "C22 adds its speed_grant and speed_increase; the Roving test reads them",
    ),
    "classes.rogue.thief.second_story_work/climber": (
        "sha256:411ea6553f46fd27a906fd34d59313e5064c2ea84f4f27c707136ff52ad66375",
        "sha256:acebd66b2b41c601904aec2e966ef72064bd965da810ddbabc4dafdb85409723",
        "C22 adds its speed_grant; the Climber test reads it",
    ),
    "classes.sorcerer.draconic_sorcery.draconic_resilience/draconic_resilience": (
        "sha256:41df687807fa616d3cf6512b9f608dd98e02ecf743a79a85ee97445923af7afc",
        "sha256:d9af9acbc00e9d1fdb1cbff99d3fe5b5a1ff32b073baee924a367542c736684f",
        "C22 adds its unarmored_armor_class; the Draconic base tests read it",
    ),
    "classes.sorcerer.draconic_sorcery.elemental_affinity/elemental_affinity": (
        "sha256:8f574544bb58f0e148e6ee1c9ddd1eb145380365c85e5129df1c81efe04c62d7",
        "sha256:96de5697b075df8a3f122762c871892e36aaf0c18f54a66f3b8db8caeadfdd2a",
        "C22 adds its damage_response_grant; AC1 elemental_affinity still "
        "refuses before any die naming it",
    ),
    "classes.warlock.fiend_patron.fiendish_resilience/fiendish_resilience": (
        "sha256:e37ad8a43715be7670612942175360b461e85d015a5b9dee3ddf49a57bc0b306",
        "sha256:a894598e922d981776f912ce6d764c02a147634dcd2836bf94362bb91428b59c",
        "C22 adds its rest-selected damage_response_grant; AC1 "
        "fiendish_resilience and the delivered Turn still refuse before any die",
    ),
    "feats.boon_of_the_night_spirit/shadowy_form": (
        "sha256:98357a53ff1c4779d7e64d2ce9d52dd78ba4a6104b9802a072747ff69678e32e",
        "sha256:d114550710c7fc7a200f76b88b337808b9572206d133df0bba75cc50e67a06bf",
        "C22 adds its conditional damage_response_grant; AC1 night_spirit and "
        "the light-reading attack tests read it",
    ),
    # C23's own (``.claude-pr/c23-scratch/recorded.md``).
    "character_origins.halfling/luck": (
        "sha256:04fd5bf529394e20b1f576c1bdaef6426c4772ea82343099cd764989fc765527",
        "sha256:8b29da196f84b39bfb1f46190428377d30f2b03350a2eabc3a9d7c5b9700252c",
        "C23 adds its die_reroll; the Luck reroll tests and AC1 halfling_luck "
        "read it",
    ),
    "classes.barbarian.path_of_the_berserker.retaliation/retaliation": (
        "sha256:bd3435844851f7fbc9b0a3c8ba87cffa3d73159b335bae6dae8099dbe609e9b2",
        "sha256:9585f0c8f0d4c6fc88874c7c58e444946effadae0485b6256cef5d249c03ab10",
        "C23 adds its action_allowance, action_economy and "
        "damage_triggered_attack; the published Trample cases ask it, and the "
        "damage guard tests and AC1 retaliation hold it",
    ),
    "play.d20_tests/heroic_inspiration": (
        "sha256:ca397ef7f523b3a48b7266420b7283b9d4f630f15cb62efa25d183d8ba7dc616",
        "sha256:0dc306e1355c82f4bd218fd80ed627cf649c88ee5d031ac286b222fd9bb291ee",
        "C23 adds its die_reroll and resource_expenditure; the Heroic "
        "Inspiration reroll tests read them",
    ),
    "play.d20_tests/rerolls": (
        "sha256:2e44388b948a99389914c65668b60a881d53539cccfcbd260ee72057a77cde2f",
        "sha256:36699a4cdd2027a67f290d65a403eb823e3c480227147ad2ffc90ae54e6e982a",
        "C23 adds its advantage_die_alteration_limit; the reselection and "
        "one-die tests read it",
    ),
    "glossary.unarmed_strike/definition": (
        "sha256:08caf9a2c657d1d0308326612987b1890293a5e0bb0f5053ff6709175aec81cd",
        "sha256:87aef376092274e6e5d44bb4b683766bd7f1189a5e14e7d509a6efaed0d418ac",
        "C23 adds its attack_reach; the Retaliation Unarmed Strike tests read it",
    ),
    "glossary.unarmed_strike/effect_choice": (
        "sha256:9ea9b2dba96ccbfca65cf7853a42a43222b9578d725e419843b282eb52916792",
        "sha256:35f2a6790b0d5c40cee5227a779c6f545b3d9c48b0381ddccfdc7140c7405759",
        "C23 adds its effect_option_choice; the Grapple and Shove holds read it",
    ),
    "glossary.unarmed_strike/damage_option": (
        "sha256:d762f5ae400dd542b62591f14aeac0d5bdcd6aaeb74d406a561eacf6bd5cbc4b",
        "sha256:8ab83617dad164839435907c7973fe921124f0912b7bd70d58520f9cc9d48711",
        "C23 adds its formula_attack; the Retaliation Unarmed Strike tests " "read it",
    ),
    "classes.warlock.eldritch_invocation_options.gift_of_the_depths/"
    "gift_of_the_depths": (
        "sha256:0a53c97ef5a65b0cd7b62f114f43acc1aebb8e981a5ff333fa9e824fb4699655",
        "sha256:ffa8334ee3e7ec2b6d7a54a8d33467e721b6344d8992a2eef3d38e6079820a72",
        "C23 adds its speed_grant (Swim); the Gift of the Depths tests read it",
    ),
}


# -- parametrized C23 tests ----------------------------------------------------

#: The exact collected parameter IDs of the parametrized C23 tests linked
#: above by bare name (``pytest --collect-only``, 14 December 2026). A bare
#: linked name in this table stands for every one of its IDs.
_PARAMS: dict[str, tuple[str, ...]] = {
    "test_a_changed_reroll_rule_refuses_every_operation": (
        "heroic_inspiration-override",
        "heroic_inspiration-facts-removed",
        "rerolls-override",
        "rerolls-facts-removed",
    ),
    "test_a_changed_unarmed_strike_refuses_the_weapon_attack_only": (
        "definition-override",
        "definition-facts-removed",
        "effect_choice-override",
        "effect_choice-facts-removed",
        "damage_option-override",
        "damage_option-facts-removed",
    ),
    "test_a_drifted_source_fails_the_guard_closed": (
        "prerequisite-span-gone",
        "prerequisite-span-moved",
        "same-ids-other-text",
        "authored-prose-attached",
        "component-supplied-by-an-override",
    ),
    "test_a_halflings_check_and_attack_refuse_stripped_luck_and_play_recorded": (
        "attack",
        "initiative",
    ),
    "test_a_hidden_save_never_asks_and_follows_the_standing_choice": (
        "luck",
        "heroic-saved",
        "heroic-preference",
    ),
    "test_a_removed_gift_swim_holds_the_move_of_its_holder_only": (
        "override",
        "bare",
    ),
    "test_a_removed_luck_refuses_through_its_contributor_hold": (
        "override",
        "bare",
    ),
    "test_a_removed_retaliation_holds_the_damage_it_could_answer": (
        "override",
        "bare",
    ),
    "test_a_shown_attack_pauses_after_the_die_and_the_resume_delivers_the_reroll": (
        "luck",
        "heroic-inspiration",
    ),
    "test_an_eligible_hit_without_a_legal_offer_is_refused": (
        "<lambda>-offer it right after it",
        "<lambda>-source remains hidden",
        "<lambda>-the creature that dealt",
        "<lambda>-one melee attack",
    ),
    "test_an_unexecutable_luck_shape_refuses_before_any_die": (
        "shape0",
        "shape1",
        "shape2",
        "shape3",
    ),
    "test_below_warlock_5_the_gift_is_refused_and_grants_nothing": (
        "1",
        "2",
        "3",
        "4",
    ),
    "test_grapple_and_shove_are_held_before_any_die": (
        "grapple_option",
        "shove_option",
    ),
    "test_no_validated_pick_no_swim_speed": (
        "warlock-without-the-pick",
        "not-a-warlock",
        "more-picks-than-the-level-allows",
        "the-same-pick-twice",
        "a-pick-outside-the-catalogue",
        "recorded-under-another-component",
    ),
    "test_the_bite_pauses_for_the_player_and_the_resume_delivers_their_choice": (
        "take_retaliation:0-shown",
        "take_retaliation:0-hidden",
        "take_retaliation:1-shown",
        "take_retaliation:1-hidden",
        "let_it_go-shown",
        "let_it_go-hidden",
    ),
    "test_the_gamemaster_can_neither_narrow_nor_split_the_choice": (
        "<lambda>-also glossary.unarmed_strike (damage_option)",
        "<lambda>-also equipment.weapons.handaxe",
        "<lambda>-in their hands",
        "<lambda>-each way to strike back once",
        "<lambda>-one judgment",
        "<lambda>-one judgment and visibility",
        "<lambda>-same scene",
        "<lambda>-leaves mastery to the player",
    ),
    "test_the_question_pauses_and_resumes_on_the_same_dice": (
        "take_retaliation:0",
        "let_it_go",
    ),
    "test_the_unseen_rules_follow_the_judgment_never_the_visibility": (
        "shown-False-False-advantage0-disadvantage0",
        "shown-True-False-advantage1-disadvantage1",
        "shown-False-True-advantage2-disadvantage2",
        "shown-True-True-advantage3-disadvantage3",
        "hidden-False-False-advantage0-disadvantage0",
        "hidden-True-False-advantage1-disadvantage1",
        "hidden-False-True-advantage2-disadvantage2",
        "hidden-True-True-advantage3-disadvantage3",
    ),
    "test_without_a_reroll_rule_every_operation_is_missing_authority": (
        "heroic_inspiration",
        "rerolls",
    ),
}


def _expand(tests: list[str]) -> list[str]:
    out = []
    for t in tests:
        name = t.partition("::")[2]
        params = _PARAMS.get(name) if "[" not in name else None
        out += [f"{t}[{p}]" for p in params] if params else [t]
    return out


#: The C23 mutation controls C21's tracer finds injected (each edits the
#: selected index or its S1 binding and checks the refusal or the operations
#: left certified), linked beside positive evidence for the same row.
NEGATIVES.update(
    dict.fromkeys(
        _expand(
            [
                RERT + "test_a_changed_s1_or_a_changed_governing_component_refuses",
                RERT + "test_a_halflings_check_and_attack_refuse_stripped_luck_and_"
                "play_recorded",
                *(
                    C23C + name
                    for name in (
                        "test_a_changed_reaction_rule_refuses_what_answers_damage",
                        "test_a_changed_reroll_rule_refuses_every_operation",
                        "test_a_changed_unarmed_strike_refuses_the_weapon_attack_only",
                        "test_the_unexecuted_grapple_option_governs_nothing",
                        "test_a_removed_gift_swim_holds_the_move_of_its_holder_only",
                        "test_a_removed_luck_refuses_through_its_contributor_hold",
                        "test_a_removed_retaliation_holds_the_damage_it_could_answer",
                        "test_another_d20_tests_rule_leaves_the_operations_that_do_"
                        "not_read_it",
                        "test_without_a_reroll_rule_every_operation_is_missing_"
                        "authority",
                    )
                ),
                RET + "test_without_typed_unarmed_strike_facts_the_offer_is_refused",
                GIFT + "test_a_drifted_source_fails_the_guard_closed",
                GIFT + "test_the_reviewed_text_resolved_on_the_span_keeps_the_guard_"
                "bound",
            ]
        ),
        "C23 control: a typed fact, its component or its binding is changed",
    )
)
for _table in (NEW, PARTIAL):
    for _key, (_note, _tests) in _table.items():
        _table[_key] = (_note, _expand(_tests))
