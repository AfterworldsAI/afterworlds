"""Reviewed data for the M1 integrated-review refresh (CRD Issue 15d, #231).
Data only; ``refresh.py`` applies it and refuses on drift.

``BASE`` (``cb0f884b``, the #264 merge) holds the m1-reaction-coverage-inv
batch (``../m1-reaction-coverage-inv/covinv.py``). The release stays C27;
the adapter and manifest move and one exclusion line changes (the Giant
Fly's placement), as regenerated on the working tree on 26 Dec 2026
(``probe_membership.py``: no row's generated fields move). Nothing closes
and no disposition moves.

The 336 profile rows are not this module's: m1-profiles' own ``plan`` (its
``DELIVERED``/``EXTRAS``/``ROW_NOTES``, integration-owned) rewrites them in
``refresh.build``. No draft remains (the README pins the reviewed commit);
no row closes, so every proof stays pending until the linked-proof run.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

_HERE = Path(__file__).resolve().parent


def _load(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader  # noqa: S101 - a fixed, committed path
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


#: m1-reaction-coverage-inv's data: what ``BASE`` holds. The chain's AC1
#: step reads ``BASE``'s controls as ``d.cd.AC1_CONTROLS``.
cv = _load(
    "m1_reaction_coverage_inv_data_prev",
    _HERE.parent / "m1-reaction-coverage-inv" / "covinv.py",
)
cd = rv = cv
#: m1-styles-inventory's data holds BASE's Initiative exclusion line.
_styles = _load(
    "m1_styles_inventory_data_prev",
    _HERE.parent / "m1-styles-inventory" / "styles_refresh.py",
)

BASE = "cb0f884b"


def _once(text: str, part: str) -> str:
    """*part*, which must occur exactly once in *text* (a sentence taken from
    earlier data by import, never retyped)."""
    if text.count(part) != 1:
        raise ValueError(f"not held once: {part[:60]!r}")
    return part


#: The only header moves accepted (``capability.MANIFEST_VERSION`` /
#: ``ADAPTER_VERSION``), as regenerated on the working tree (26 Dec).
HEADER_CHANGE = {
    "adapter_version": ("15b-d20-31", "15b-d20-32"),
    "manifest_version": ("15b-manifest-23", "15b-manifest-24"),
}
_WAS = _styles.EXCLUSION_CHANGE[1]
#: ``capability.EXCLUSIONS``' Initiative line: the Figurine's unridden Giant
#: Fly is placed (fly30); a ridden one and other items' creatures still refuse.
EXCLUSION_CHANGE = (
    _WAS,
    _WAS.replace(
        _once(
            _WAS,
            " and Summon Dragon (Split, other summoned and conjured creatures, "
            "an item's or a creature's creation",
        ),
        " and Summon Dragon and the Figurine of Wondrous Power's unridden Giant "
        "Fly (a ridden one, Split, other summoned and conjured creatures, "
        "another item's or a creature's creation",
    ),
)
GENERATED_MOVED: dict[str, tuple[str, str]] = {}
INPUTS_GAINED: dict[str, tuple[str, ...]] = {}

ADAPTER = HEADER_CHANGE["adapter_version"][1]
SINCE = f"Since the M1 integrated review, adapter {ADAPTER}: "

# --- test files ---------------------------------------------------------------
_O, _R, _S = "tests/pipeline/orchestrator/", "tests/pipeline/rpg/", "tests/services/"
_M = "tests/ingestion/mechanical/"
CT = _O + "test_m1_combat30_turns.py::"
CS = _R + "test_m1_combat30.py::"
TS = _R + "test_m1_turn_state.py::"
ORC = _O + "test_non_acting_orc_turn.py::"
FL = _S + "dnd5e_state/test_m1_feat_legality.py::"
MADE = _M + "test_created_profiles_on_published_release.py::"
_D = _S + "dnd5e_state/"
BG = _D + "test_m1_build_choice_guards.py::"
IDS = _D + "test_m1_feat_choice_ids.py::"
OIS = _D + "test_m1_open_increase_sheet.py::"
SFI = _D + "test_m1_setup_feat_increase.py::"
OIT = _O + "test_m1_open_increase_turn.py::"
HA = _O + "test_m1_heavy_armor_open_increase.py::"
E2E = _M + "test_e2e_gm_led_setup_on_published_release.py::"
REPAIRS = _D + "test_m1_sheet_legality_repairs.py::"


def _each(prefix: str, test: str, params: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(f"{prefix}{test}[{p}]" for p in params)


# --- visible30: the party's refusal text --------------------------------------
#: ``spatial_turn.MOVE_REFUSED`` (test_refresh pins the copy).
MOVE_REFUSED = "this move can't be resolved here yet; choose another route"
#: ``disclosure.GENERIC`` (test_refresh pins the copy).
GENERIC = "this action can't be resolved here yet; choose another action"
_FALL_WAS = _once(
    cv._RELENTLESS,  # noqa: SLF001 - BASE's sentence, as held
    "A fall refused after its die reaches the party as 'the move could not be "
    "resolved', naming neither the fall nor a holder (the pit stays hidden); "
    "the precise reason is logged.",
)
_FALL_NOW = (
    f"{SINCE}a fall refused before or after its die reaches the party as an "
    f"unseen reactor's move refusal does ('{MOVE_REFUSED}'), naming neither "
    "the fall nor a holder (the pit stays hidden); the precise reason is "
    "logged."
)
_SPLIT_SHOWN = (
    f"{SINCE}the party reads such a refusal generically ('{GENERIC}', its "
    "kind kept where typed), naming neither Split, a Reaction nor a Hit Point "
    "band (the published Dagger Turns); the seams above keep the precise "
    "refusal."
)

# --- combat30: the 23 December list, delivered --------------------------------
HELD = "test_a_held_attack_fails_the_turn_closed_before_any_die"
IMPROVED_CRITICAL = (
    f"{CT}{HELD}[improved-critical]",
    CT + "test_a_fighter_2_club_rolls[goblin]",
)
_IMPROVED_CRITICAL = (
    f"{SINCE}through the real adjudication pass, a Champion 3's Club fails "
    "the Turn closed before any die, shown and hidden, with no sheet "
    "revision, audit row or encounter; a Fighter 2's Club on a goblin is "
    "delivered (the control). A 19-20 critical still needs a typed successor."
)
EXHAUSTION = _each(
    CT, "test_exhaustion_reduces_a_delivered_attack_roll", ("0", "1", "2")
)
_EXHAUSTION_WAS = (
    "Open: no delivered Turn witnesses it; a character's Initiative and "
    "contests take it through changed code with no linked witness; a total "
    "level of 6 (death) refuses; passive scores and Grapple or Shove escapes "
    "are unaudited."
)
_EXHAUSTION_NOW = (
    f"{SINCE}a delivered Club attack at Exhaustion 1 and 2 is audited with "
    "exhaustion -2 and -4, and at 0 with no term. By reading only (not "
    "witnessed): no executor reads a passive score (passive comparisons are a "
    "manifest exclusion) and an escape is an ordinary check, which takes the "
    "reduction. Open: a character's Initiative and contests take it through "
    "changed code with no linked witness; a total level of 6 (death) refuses."
)
STALKER = (f"{CT}{HELD}[invisible-stalker]",)
_STALKER = (
    f"{SINCE}delivered, a Club on the Invisible Stalker fails the Turn closed "
    "before any die, shown and hidden, nothing written. Wind Swipe stays off "
    "the executable roster (a capability review), so its own attacks refuse "
    "first."
)
RAKSHASA = (
    f"{CT}{HELD}[rakshasa-piercing]",
    CT + "test_a_fighter_2_club_rolls[rakshasa]",
)
_RAKSHASA = (
    "Held on the M1 integrated review, adapter "
    f"{ADAPTER}: its Piercing Vulnerability is typed with an attacker under "
    "Bless (monsters-A-Z.md:13787), but the damage responses read no attacker, "
    "so a Dagger on it fails the delivered Turn before any die (the party's "
    "summary redacted; the cause names it), while a Club is delivered (the "
    "control). Open: the attacker condition is not read (an over-hold, no "
    "wrong result; no route records Bless); its other entries are M4. Not "
    "playable: M1 closes no row."
)
UNICORN = (
    *_each(
        CT,
        "test_a_delivered_topple_and_legendary_resistance",
        ("legendary-resistance", "non-holder"),
    ),
    CS + "test_a_topple_the_unicorn_can_fail_refuses_before_any_die",
    *_each(CS, "test_a_death_save_under_character_treatment", ("holder", "non-holder")),
)
_UNICORN = (
    f"{SINCE}its own behaviour is witnessed too: a delivered Quarterstaff "
    "Topple on it (Constitution +2, the lowest of the 32 holders) fails the "
    "Turn closed with no die or audit row, its refusal naming Legendary "
    "Resistance (the party's summary is not asserted), while on a goblin it "
    "rolls; at the adapter, a death save under character "
    "treatment refuses for it and is prepared for a goblin warrior."
)
RETALIATION = (
    CT + "test_a_retaliation_with_an_uncovered_weapon_refuses_before_the_bite",
)
_RETALIATION = (
    f"{SINCE}offered a Club attack it has not chosen (only a Greataxe "
    "recorded), a Berserker 10's Turn fails closed before the Bite's die, its "
    "and the wolf's Hit Points and its Reaction unchanged."
)


def _charm(who: str) -> tuple[str, ...]:
    return (
        f"{CS}test_the_bound_qualifier_is_the_one_the_hold_stands_for[{who}]",
        f"{CS}test_a_sprites_enchanting_bow_refuses_on_the_conditional_immunity[{who}]",
        CS + "test_the_same_bow_charms_a_creature_with_no_such_immunity",
    )


_CHARM_WAS = "no executable Charmed entry reaches it, so that is witnessed at the seam;"
_CHARM_NOW = (
    "the Sprite's roster-admitted Enchanting Bow (monsters-A-Z.md:16330) "
    "charms on a hit and, on it, refuses by name before any die (at the "
    f"adapter, since the M1 integrated review, adapter {ADAPTER}; the same "
    "Bow charms a goblin warrior), the qualifier's bound fact pinned;"
)
#: The AC1 catalogue now reads the Archmage's Charmed as a correct hold
#: (conditional_creature_defense case 6), so its own Open sentence follows.
_MIND_BLANK_WAS = (
    "Open: the qualifier is not read, so Charmed refuses even where the "
    "immunity cannot apply (an over-hold, no wrong result);"
)
_MIND_BLANK_NOW = (
    "Open: the qualifier is not read; the Charmed refusal is a correct hold, "
    "since its Mind Blank is cast before combat (monsters-A-Z.md:10900) and "
    "no route records a spell effect on a creature, so its absence cannot be "
    "shown;"
)

# --- turn30: Troll turn stamp; non-acting Orc delivered -----------------------
TROLL = (
    TS + "test_a_slashing_attack_between_turns_of_a_fight_refuses_before_any_die",
    TS + "test_a_slashing_attack_outside_any_turn_or_fight_refuses_before_any_die",
    TS + "test_on_the_attackers_turn_the_same_attack_is_tallied_for_that_turn",
)
_TROLL = (
    f"{SINCE}a Scimitar on a typed Troll between turns of a tracked fight, or "
    "outside any fight or turn, refuses before any die (a weapon attack's "
    "uses need the attacker's active turn), and on the attacker's turn the "
    "hit's Slashing is tallied for that turn; the other routes' turn grounding "
    "is read, not witnessed."
)
ORC_NODES = (
    *_each(
        ORC,
        "test_a_bite_that_could_drop_her_refuses_before_any_die_and_changes_nothing",
        ("can-drop", "exactly-the-bound", "temp-hp-too-few"),
    ),
    *_each(
        ORC,
        "test_a_bite_that_cannot_turn_on_the_trait_delivers_and_persists",
        ("above-the-bound", "temp-hp-absorbs", "use-spent"),
    ),
)
_ORC_WAS = "Open: witnessed at the service seam, not through a delivered Turn."
_ORC_NOW = (
    f"{SINCE}delivered through the real adjudication pass on a stored, "
    "non-acting Orc Wizard (a wolf's Bite, at most 14): at 10 or 14 Hit "
    "Points, or 10 with 3 temporary, the Turn fails before any die with "
    "nothing written; at 15, at 10 with 10 temporary, or with the use spent, "
    "it is delivered and persists. Open: a summed multi-operation bound is "
    "witnessed at the service seam only."
)

# --- profiles30: Heroic Inspiration's one player character -------------------
HEROIC = (MADE + "test_no_story_route_makes_a_second_player_character",)
_HEROIC = (
    f"{SINCE}no story route makes a second player character: the only sheet "
    "creator writes one sheet per story, whose session state is unique; "
    "witnessed by a scan of the creators and a repeated bootstrap, with a "
    "sheet seeded below every route still read by the production loader (the "
    "control). Whether a 'party' is several player characters is the Owner's "
    "reading."
)

# --- sheet30: feats, increases, base scores, starting XP (ac30 pending) -------
_SETUP = FL + "test_setup_refuses_invented_omitted_and_out_of_range_entries"
_XP = FL + "test_setup_requires_the_minimum_xp_of_the_starting_level"
_INCREASE = FL + "test_the_omitted_background_increase_is_chosen_and_raises_the_maximum"
_ASI = FL + "test_an_ability_score_improvement_is_chosen_then_its_increase"
_FEATS = FL + "test_an_invented_feat_is_removed_and_an_omitted_one_added"
_REVISION = FL + "test_a_revision_never_adds_a_wrong_entry_but_keeps_a_stored_one"
_ORDER = FL + "test_a_multiclass_sheet_without_its_order_takes_no_feat_pick"
_ONLY = FL + "test_only_established_refusals_block_setup"
# setup30 (Accept waits for the pick), asi30 (a feat's increase on the setup
# screen), scores30 (play refuses before any die), ac30 (choice ids, faults).
_ASKED = BG + "test_setup_asks_for_the_background_increase_and_accepts_the_stated_pick"
_HIGHER = BG + "test_a_higher_level_start_states_its_feat_then_its_increase_is_asked"
_CLEAN = BG + "test_a_fully_stated_barbarian_15_passes_setup_clean"
_WAITS = BG + "test_a_level_waits_for_the_open_increase_then_is_gained"
_INVENTED = BG + "test_a_level_waits_for_an_invented_feat_to_be_removed"
_DELIVERED_SETUP = E2E + "test_production_setup_asks_then_accepts_the_stated_increase"
_SCREEN = (
    SFI + "test_the_feat_increase_is_picked_at_setup_and_the_maximum_restated",
    SFI + "test_a_species_pick_and_the_increase_go_in_one_request",
    *_each(
        SFI,
        "test_an_increase_pick_not_offered_changes_nothing",
        ("unoffered", "not-the-key", "duplicate", "two-for-one"),
    ),
    SFI + "test_a_stale_increase_pick_and_an_ordinary_start_are_left_alone",
    OIS + "test_setup_judges_an_open_feat_increase_as_before",
)
_REFUSED = "test_an_open_increase_fails_its_abilitys_check_closed_before_any_die"
_PLAYS = "test_a_check_the_open_increase_cannot_raise_plays"
_LIFTS = "test_the_sheets_pick_lifts_the_refusal"
#: A background's open increase at play (the bare Sage).
_PLAY = (
    *(OIT + f"{t}[background]" for t in (_REFUSED, _PLAYS, _LIFTS)),
    OIT + "test_the_guard_names_only_abilities_the_increase_may_raise",
    OIS + "test_the_sheet_offers_and_records_the_increase_play_asks_for",
)
#: armor30 (PR #265): a background's open increase blocks only an Armor Class
#: that reads the ability it may raise (13 cases, seam and delivered Turns).
ARMOR = (
    HA + "test_heavy_armor_reads_no_dexterity_an_open_increase_may_raise",
    *_each(
        HA,
        "test_an_armor_class_adding_dexterity_still_refuses",
        ("medium", "unarmored"),
    ),
    HA + "test_the_adapter_resolves_against_heavy_armor_and_refuses_medium_first",
    *_each(
        HA,
        "test_a_scimitar_against_a_soldier_with_an_open_increase",
        ("heavy-open", "medium-open", "unarmored-open", "medium-recorded"),
    ),
    HA + "test_a_recorded_ordinary_base_reads_no_unchosen_alternative",
    *_each(
        HA,
        "test_a_base_reading_constitution_still_refuses",
        ("chosen-alternative", "unmade-choice"),
    ),
    *_each(
        HA,
        "test_a_scimitar_against_a_barbarian_with_an_open_sage_increase",
        ("ordinary-plays", "alternative-refuses"),
    ),
)
_ARMOR = (
    f"{SINCE}an open background increase blocks only an Armor Class that "
    "reads an ability it may raise: with the Soldier's increase open, Chain "
    "Mail (Heavy, 16, no Dexterity) is read and a Goblin Warrior's Scimitar is "
    "resolved against it on a delivered Turn, while Scale Mail and the "
    "unarmored base fail the Turn closed before any die naming the Soldier, "
    "nothing written (recorded, Scale Mail plays); an unarmored Barbarian 1 "
    "with the Sage's increase open that records the ordinary base plays at "
    "10 + Dex without reading Unarmored Defense's Constitution, while "
    "Unarmored Defense recorded, or no base choice, refuses naming the Sage."
)
#: A held feat's open increase at play (Grappler's), and recorded (control).
_PLAY_FEAT = (
    *(OIT + f"{t}[held-feat]" for t in (_REFUSED, _PLAYS, _LIFTS)),
    OIT + f"{_PLAYS}[recorded]",
)
_FAULTS = (
    IDS + "test_a_stored_fault_may_shrink_but_never_grow",
    IDS + "test_a_stored_fault_changed_is_refused_as_new",
)
_REPEATED = (
    IDS + "test_repeated_feat_increases_cite_distinct_ids_and_go_with_their_selection",
    IDS + "test_removing_an_increase_takes_its_choice_record_and_cited_id",
)
_CC, _CO = "character_creation.", "character_origins."
_SHEET_TAG = f"Partial on the M1 integrated review (feat_legality), adapter {ADAPTER}: "
_NOT = " Not playable: M1 closes no row."
_FEAT_NOTE = (
    f"{_SHEET_TAG}setup refuses a feat the build is not entitled to (Alert "
    "cited to the Sage) and the Sage with its fixed Magic Initiate omitted; "
    "the sheet removes an invented feat and adds the omitted one, and a "
    "revision never adds one while a stored fault is not refused again; a "
    "stored sheet holding an invented feat gains no level (nothing written). "
    "Open: a feat whose prerequisite is met only after increases is not "
    f"offered, and a feat's own choices are not judged (M3).{_NOT}"
)
_BOUND_NOTE = (
    f"{_SHEET_TAG}a base score outside 3-18 (the union of the three methods, "
    "character-creation.md:298-351) refuses setup (30 and 2 witnessed). "
    "Open: a reviewed prose bound, not a typed fact; the method itself is "
    f"not judged.{_NOT}"
)
_XP_NOTE = (
    f"{_SHEET_TAG}setup requires the bound C14 minimum XP of the starting "
    "level (0 at 1 and 900 at 3 pass; 300 at 1, 0 at 3 and 2700 at 3 are "
    f"refused).{_NOT}"
)
#: turn30's preflight ledger: a creature's readied door is its Reaction.
DOORS = (
    *(
        TS + t
        for t in (
            "test_a_shut_door_spends_its_creatures_reaction_in_the_ledger",
            "test_a_declined_door_spends_nothing_and_the_ready_holds",
            "test_a_second_reaction_after_the_door_refuses_before_any_die",
        )
    ),
    *_each(
        TS,
        "test_a_resume_after_the_checkpoint_spends_the_door_once",
        ("keep_going", "stop"),
    ),
)
_DOOR_NOTE = (
    f"Partial on the M1 integrated review, adapter {ADAPTER}: a readied "
    "response is taken as the reactor's Reaction (rules-glossary.md:1206), "
    "witnessed for one route only, at the service seam: a GameMaster "
    "creature's door shut across the Sojourner's move spends its Reaction "
    "in the Turn's preflight ledger and uses up its Ready; a declined door "
    "spends nothing and the Ready holds; a second Reaction by it after the "
    "door refuses before any die (alone, the same Reaction is allowed: the "
    "control); a resume past the paused Turn's checkpoint does not spend the "
    "door again (a re-check refuses) and resolves on, asking nothing more. "
    "Open: no delivered Turn witnesses it, and the manifest still lists a "
    "GameMaster creature's Ready and readied spells among the excluded "
    "Reactions, so this records the ledger's accounting of the door, not "
    "that a creature's Ready is executable; the Sojourner's own Ready is "
    "not witnessed here. Not playable: M1 closes no row."
)
LINK: dict[str, tuple[str, tuple[str, ...]]] = {
    "monsters.rakshasa.rakshasa/rakshasa": (_RAKSHASA, RAKSHASA),
    f"{_CC}create_your_character/background_feat": (
        _FEAT_NOTE,
        (_SETUP, _FEATS, _REVISION, _INVENTED),
    ),
    f"{_CO}backgrounds/feat": (_FEAT_NOTE, (_SETUP, _FEATS, _REVISION, _INVENTED)),
    **{
        f"{_CC}create_your_character/{k}": (_BOUND_NOTE, (_SETUP,))
        for k in ("generate_scores", "assign_scores", "determine_ability_scores")
    },
    f"{_CC}create_your_character/write_xp": (_XP_NOTE, (_XP,)),
    "glossary.ready/readied_reaction": (_DOOR_NOTE, DOORS),
}
_SHEET_RESTATE: dict[str, list[tuple[str, str]]] = {
    f"{_CC}create_your_character/adjust_scores": [
        (
            "Open: untested at setup: an illegal pattern, an unlisted ability, "
            "+1/+1/+1, the cap of 20; a missing increase is never required.",
            f"{SINCE}setup refuses an unlisted ability and a non-pattern "
            "increase; an omitted background increase is a setup problem the "
            "GameMaster's block shows, Accept refused until the proposal "
            "records the Sojourner's pick (also through the published setup "
            "turn route), with no note deferring it. On a stored sheet an "
            "open one is chosen on the sheet (every legal pattern) and raises "
            "the maximum (current Hit Points unchanged, across a reload), no "
            "level is gained while it is open, and play refuses, before any "
            "die, a delivered check of an ability it may raise (one it cannot "
            "raise plays; the sheet's pick lifts it). A revision never adds an "
            "off-list increase, and a stored fault never changes into another "
            "wrong value (a stored +3 cannot become +4, nothing written). "
            "An Armor Class is refused only where it reads an ability the "
            "increase may raise (Heavy armor, which adds no Dexterity, plays). "
            "Open: +1/+1/+1 and the cap of 20 are not "
            "witnessed at setup; at play only checks and Armor Class are "
            "witnessed (saves, attacks and the other readers take the same "
            "guard, unwitnessed); a stored maximum reads low while an open "
            "increase may raise Constitution.",
        )
    ],
    f"{_CO}backgrounds/ability_scores": [
        (
            "Open: no test refuses an illegal pattern, an unlisted ability or "
            "a score over 20 at setup.",
            f"{SINCE}setup refuses an unlisted ability and a non-pattern "
            "increase; an omitted increase is a setup problem until the "
            "proposal records the Sojourner's pick (through the published "
            "setup turn route the scripted GameMaster asks, and Accept stores "
            "the stated pick); on a stored sheet it is chosen on the sheet, "
            "play refusing before any die a check of an ability it may raise, "
            "or an Armor Class reading one (Heavy armor plays), until then. "
            "Open: no test refuses a score over 20 at setup.",
        )
    ],
    f"{_CC}create_your_character/write_level": [
        (
            "Open: setup never compares the level with recorded XP.",
            f"{SINCE}setup compares the level with recorded XP (the bound "
            "C14 minimum).",
        )
    ],
    f"{_CC}starting_at_higher_levels/creating_your_character": [
        (
            "Open: starting XP is never compared with the starting level.",
            f"{SINCE}starting XP must be the starting level's minimum.",
        )
    ],
    f"{_CC}starting_at_higher_levels/higher_starting_level": [
        (
            "Open: no setup test above level 3; later choices are not judged "
            "at setup.",
            f"{SINCE}a Wizard 4 start recording no Ability Score Improvement "
            "is asked for the feat at setup and then for its increase, which "
            "the Sojourner picks on the setup screen: recorded with its schema "
            "id, the stale maximum is a problem until the GameMaster restates "
            "it, and Accept stores both across a reload (a pick not offered, "
            "a duplicate or a stale one changes nothing); a Barbarian 15 with "
            "each feat and increase stated passes setup clean; on a stored "
            "sheet the same feat and increase are chosen there. Open: other "
            "later choices are not witnessed at setup.",
        )
    ],
    f"{_CC}level_advancement/ability_modifiers": [
        (
            "Open: proved for a stored sheet's HP; `advance` gains no ASI "
            "level in M1.",
            f"{SINCE}an Ability Score Improvement is chosen on the sheet, then "
            "its +2 Constitution raises the maximum (22 to 26, current 22); a "
            "multiclass sheet with no level order takes no pick; repeated "
            "improvements cite distinct choice ids and removing one, or an "
            "invalid increase, takes its own increase and choice record; a "
            "stored fault of unearned improvements may shrink but never grow; a "
            "level waits for an open increase; and play refuses, before any "
            "die, a delivered check of an ability a held feat's open increase "
            "may raise (Grappler's; recorded, it plays). Open: an earned "
            "improvement with no feat taken is not guarded at play; `advance` "
            "still refuses a level 4 gain (M2).",
        )
    ],
}
_SHEET_ADDED: dict[str, tuple[str, ...]] = {
    f"{_CC}create_your_character/adjust_scores": (
        *(_SETUP, _INCREASE, _REVISION, _ONLY, _ASKED, _WAITS, _DELIVERED_SETUP),
        *_PLAY,
        _FAULTS[1],
        *ARMOR,
    ),
    f"{_CO}backgrounds/ability_scores": (
        *(_SETUP, _INCREASE, _ONLY, _ASKED, _DELIVERED_SETUP),
        *_PLAY,
        *ARMOR,
    ),
    f"{_CC}create_your_character/armor_class": ARMOR,
    f"{_CC}create_your_character/write_level": (_XP,),
    f"{_CC}starting_at_higher_levels/creating_your_character": (_XP,),
    f"{_CC}starting_at_higher_levels/higher_starting_level": (
        *(_ASI, _HIGHER, _CLEAN),
        *_SCREEN,
    ),
    f"{_CC}level_advancement/ability_modifiers": (
        *(_ASI, _ORDER, _WAITS),
        *_REPEATED,
        _FAULTS[0],
        *_PLAY_FEAT,
    ),
}

# --- assembled ----------------------------------------------------------------
_JELLY = "monsters.ochre_jelly.ochre_jelly/reactions"
_FAMILIAR = "monsters.vampires.vampire_familiar/vampire_familiar"
_ARCHMAGE = "monsters.mages.archmage/archmage"
RESTATE: dict[str, list[tuple[str, str]]] = {
    "classes.barbarian.relentless_rage/relentless_rage": [(_FALL_WAS, _FALL_NOW)],
    "glossary.exhaustion/d20_tests_affected": [(_EXHAUSTION_WAS, _EXHAUSTION_NOW)],
    "character_origins.orc/relentless_endurance": [(_ORC_WAS, _ORC_NOW)],
    _FAMILIAR: [(_CHARM_WAS, _CHARM_NOW)],
    _ARCHMAGE: [(_CHARM_WAS, _CHARM_NOW), (_MIND_BLANK_WAS, _MIND_BLANK_NOW)],
    **_SHEET_RESTATE,
}
APPENDS: dict[str, str] = {
    _JELLY: _SPLIT_SHOWN,
    "classes.fighter.champion.improved_critical/improved_critical": _IMPROVED_CRITICAL,
    "monsters.invisible_stalker.invisible_stalker/traits": _STALKER,
    "monsters.unicorn.unicorn/traits": _UNICORN,
    "classes.barbarian.path_of_the_berserker.retaliation/retaliation": _RETALIATION,
    "monsters.troll.troll/traits": _TROLL,
    "play.d20_tests/only_one_heroic_inspiration": _HEROIC,
    f"{_CC}create_your_character/armor_class": _ARMOR,
}
ADDED: dict[str, tuple[str, ...]] = {
    "classes.fighter.champion.improved_critical/improved_critical": IMPROVED_CRITICAL,
    "glossary.exhaustion/d20_tests_affected": EXHAUSTION,
    "monsters.invisible_stalker.invisible_stalker/traits": STALKER,
    "monsters.unicorn.unicorn/traits": UNICORN,
    "classes.barbarian.path_of_the_berserker.retaliation/retaliation": RETALIATION,
    _FAMILIAR: _charm("familiar"),
    _ARCHMAGE: _charm("archmage"),
    "monsters.troll.troll/traits": TROLL,
    "character_origins.orc/relentless_endurance": ORC_NODES,
    "play.d20_tests/only_one_heroic_inspiration": HEROIC,
    **_SHEET_ADDED,
}
#: Base-linked IDs that no longer collect, and why.
RETIRED: dict[str, str] = {
    _R + "test_created_creature_turns.py::test_every_other_recorded_placement_"
    "still_refuses[magic_items.figurine_of_wondrous_power.giant_fly-magic_items."
    "figurine_of_wondrous_power-after_creator]": (
        "fly30: the Giant Fly is placed now; the parameter became "
        "[animals.wolf-…] (a non-nested item creature that still refuses), and "
        "m1-profiles relinks the Fly row"
    ),
}
#: Sentences or witnesses not yet settled by their lane; each blocks every
#: write (``refresh.py`` reports them pending) until removed here.
#: Settled 26 Dec: cert30 (the version move and the Fly's line, re-probed),
#: ac30 (the catalogue, below), m1-profiles' EXTRAS and 4a, and every new
#: linked file read. Credit still waits on the linked-proof run: every row
#: stays open and an unpassed proof is reported pending, never credited.
#: The reviewed commit is the README's (approved 26 Dec), so none remains.
DRAFTS: tuple[str, ...] = ()

# --- AC1 ----------------------------------------------------------------------
AC1_LINK: dict[str, tuple[str, ...]] = {}
AC1_UNLINKED: dict[str, str] = {}
#: ``BASE``'s controls, plus night_spirit's new open-increase control (its
#: cases [7] and [8], #231 M1 AC2).
AC1_CONTROLS: dict[str, tuple[str, ...]] = {
    **cv.AC1_CONTROLS,
    "test_bypassing_the_open_increase_guard_is_reported": ("night_spirit",),
}
AC1_EXPECT_MOVED: tuple[str, ...] = ()

# --- detection ----------------------------------------------------------------
#: Pinned at the README's "Reviewed commit" (``refresh.reviewed_commit``);
#: no hash here. Changed linked files: each whole diff against BASE read on
#: 26 Dec 2026, on the working tree (re-read at the software commit).
_DIFF = "whole diff against BASE read"
_MOVE = _DIFF + " (fall summaries now MOVE_REFUSED, some exactly the reactor's HELD)"
_OTHER = _DIFF + " (builders.other_choices sets the other open choices aside)"
_AC6 = _DIFF + " (AC6: the party's summary reads generically; precise text logged)"
_FIXTURE = _DIFF + " (build30: builders' Sage increase; with_totals/rebackgrounded)"
_PIN = _DIFF + " (the version pin -31/-23 -> -32/-24 only)"
#: The fixture migration the open-increase guard needs (feats.md:169).
_BOON = (
    "the Night Spirit holder is AC1's night_spirit probe: a Wizard 19 holding "
    "the Boon through its Epic Boon, its +1 recorded on Charisma, unread; "
    "expected values unchanged"
)
#: New files: each test this data links read against its note (26 Dec).
_NEW = "new file, each test this data links read against its note"
#: New files only m1-profiles' plan links: their notes are that tool's.
_PROFILE_NEW = (
    "new file linked by m1-profiles' plan, whose notes are that tool's "
    "(profiles30, fly30, cert30): node names and lane evidence read, not "
    "every body"
)
REVIEWED_FILES: dict[str, str] = {
    _M
    + "test_split_backstop_on_published_release.py": _DIFF
    + " (the party's summary is disclosure.GENERIC; no Split, Reaction or 12)",
    _M
    + "test_split_on_published_release.py": _DIFF
    + " (the party's summary is disclosure.GENERIC)",
    **{
        _O + f: _MOVE
        for f in (
            "test_fall_certification_turn.py",
            "test_falls_c24_turn.py",
            "test_falls_encounter_turn.py",
            "test_m1_contributor_turns.py",
            "test_relentless_fall_turn.py",
            "test_shared_damage_fall_turn.py",
        )
    },
    _O + "test_m1_priority_defenses.py": _MOVE + "; " + _BOON,
    _R + "test_c22_grant_certification.py": _DIFF + " (" + _BOON + ")",
    _R + "test_c22_grant_runtime.py": _DIFF + " (" + _BOON + ")",
    _R
    + "test_created_creature_turns.py": _DIFF
    + " (the figurine row now an animals.wolf creature that still refuses)",
    _R + "test_m1_playability.py": _DIFF + " (one docstring corrected, combat30)",
    _R
    + "test_proficiency_legality.py": _DIFF
    + " (rebackgrounded: a swapped background keeps its own feat and increase;"
    " with_totals)",
    _S + "dnd5e_state/test_expertise_legality.py": _OTHER,
    _S + "dnd5e_state/test_order_role_sheet.py": _OTHER + "; with_totals",
    _S
    + "dnd5e_state/test_origin_setup.py": _DIFF
    + " (the builders record the Sage increase, so none is asked; prompt pin v4)",
    _S
    + "dnd5e_state/test_sheet_derived_legality.py": _DIFF
    + " (a new level 2 character's 300 XP)",
    _S
    + "dnd5e_state/test_sheet_proficiencies.py": _DIFF
    + " (rebackgrounded; feat_legality choices and increase notes set aside)",
    **{
        _M + f: _AC6
        for f in (
            "test_creature_rest_on_published_release.py",
            "test_creature_uses_on_published_release.py",
        )
    },
    **{
        _O + f: _AC6
        for f in (
            "test_creature_rest_turn.py",
            "test_m1_reactive_turn.py",
        )
    },
    _M
    + "test_relentless_persistent_rage_on_published_release.py": _DIFF
    + " (its level-minimum XP; with_feat_picks takes its ASI feats, pref30)",
    _M + "test_xp_advancement_on_published_release.py": _FIXTURE,
    _O + "test_order_bonus_turn.py": _PIN,
    _R
    + "test_ac1_contributor_comparison.py": _DIFF
    + " (cases record their increase; the open-increase control; case 6 omitted)",
    _R + "test_bounded_checks.py": _FIXTURE + " and the version pin",
    _R + "test_capstone_fixed_increases.py": _FIXTURE + " (reads the recorded total)",
    _R + "test_champion_c24.py": _FIXTURE,
    _R + "test_m1_roster_markers.py": _DIFF + " (v53 kept in the prompt's history)",
    _R + "test_proficiency_play_guards.py": _FIXTURE,
    _R
    + "test_sheet_legality.py": _FIXTURE
    + " (a positive control: a sourced increase makes a feat change judged)",
    _S + "dnd5e_state/test_fighting_style.py": _FIXTURE + " (level 1 HP evidence)",
    _S
    + "dnd5e_state/test_m1_sheet_legality_repairs.py": _FIXTURE
    + " (a surfaced limit: a feat removal without HP evidence)",
    _S + "dnd5e_state/test_sheet_advancement.py": _FIXTURE,
    # New, linked by this batch or by m1-profiles' plan.
    _M + "test_created_profiles_on_published_release.py": _NEW,
    _M + "test_created_profile_builds.py": _PROFILE_NEW,
    _M + "test_e2e_gm_led_setup_on_published_release.py": _NEW,
    _O + "test_item_creature_binding_turn.py": _PROFILE_NEW,
    _O + "test_m1_open_increase_turn.py": _NEW,
    _O + "test_m1_heavy_armor_open_increase.py": _NEW + " (armor30, PR #265)",
    _R + "test_item_creature_binding.py": _PROFILE_NEW,
    _S + "dnd5e_state/test_m1_build_choice_guards.py": _NEW,
    _S + "dnd5e_state/test_m1_feat_choice_ids.py": _NEW,
    _S + "dnd5e_state/test_m1_open_increase_sheet.py": _NEW,
    _S + "dnd5e_state/test_m1_setup_feat_increase.py": _NEW,
    _O + "test_item_created_creature_turn.py": _PROFILE_NEW,
    _O + "test_m1_combat30_turns.py": _NEW,
    _O + "test_non_acting_orc_turn.py": _NEW,
    _R + "test_item_created_creature_turns.py": _PROFILE_NEW,
    _R + "test_m1_combat30.py": _NEW,
    _R + "test_m1_turn_state.py": _NEW,
    _S + "dnd5e_state/test_m1_feat_legality.py": _NEW,
}
#: How the AC1 catalogue was reviewed (pinned at the reviewed commit, so a
#: later edit is detected): its whole diff against BASE read on 26 Dec.
AC1_CATALOGUE_REVIEWED: str | None = (
    "three keys moved, carried by the chain's AC1 step (probe_ac1.py): "
    "night_spirit records the Boon's +1 in every case but the two new "
    "open-increase ones; burst_of_ingenuity's finding names "
    "test_burst_first_aid_turns.py; conditional_creature_defense case 6 is "
    "a correct hold (the Archmage's row restated to match)"
)
_DISCLOSURE = (
    "AC6 visibility of a refusal's text (disclosure.public_error), not row "
    "evidence: the seams, certificates and AC1 read the precise refusal, "
    "unchanged; as BASE's move-disclosure files"
)
#: New against BASE only (BASE's own unlinked files are committed there).
UNLINKED_FILES: dict[str, str] = {
    _R + "test_m1_refusal_disclosure.py": _DISCLOSURE,
    _O + "test_m1_refusal_disclosure_turn.py": _DISCLOSURE,
    _M
    + "test_shared_seed.py": (
        "test infrastructure (one shared published-store seed per session), "
        "not row evidence"
    ),
    _M
    + "test_recording_chain_after_animals.py": (
        "historical recording rebuilds moved verbatim from "
        "test_animals_proposal.py for CI sharding (CRD Issue 5d), not row "
        "evidence"
    ),
    _M
    + "test_recording_chain_reference_routes.py": (
        "four historical recording rebuilds moved verbatim from "
        "test_recording_chain_after_animals.py (5 + 4, measured shard "
        "timings) for CI sharding (CRD Issue 5d), not row evidence"
    ),
    _S
    + "dnd5e_state/test_setup_prompt_v4.py": (
        "the setup Writer prompt v4 pin (e2e30, docs/prompts/rpg_setup_writer.md)"
        ": prompt wording, not row evidence; the rows cite the setup judge and "
        "the delivered setup node"
    ),
}
_NO_OA_ROW = (
    "no inventory row claims Opportunity Attacks (those rows are open with no "
    "proof at BASE); the uncovered weapon's hold is recorded in the governing "
    "doc's 23 December list"
)
_COMPOSER = (
    "the scripted e2e composer's own behavior (scripts/e2e_gm_led.compose), "
    "not production; its production setup node is linked"
)
UNLINKED_NODES: dict[str, str] = {
    **{
        E2E + t: _COMPOSER
        for t in (
            "test_the_increase_is_asked_for_never_filled",
            "test_hit_points_are_derived_with_the_stated_increase",
        )
    },
    REPAIRS
    + "test_a_feat_removal_on_a_sheet_without_evidence_needs_its_evidence": (
        "a surfaced repair limit (sheet_legality._inputs, unchanged; build30 "
        "need 1): no row claims it, and narrowing it is an owner question"
    ),
    **{
        n: _NO_OA_ROW
        for n in _each(
            CT,
            "test_an_opportunity_attack_with_an_uncovered_weapon",
            ("club-uncovered", "club-covered"),
        )
    },
}
