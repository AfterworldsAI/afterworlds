"""Reviewed data for the C25 inventory migration (CRD Issue 15d, #231 M1):
what ``migrate.py`` changes, and why. Data only.

The inventory at ``BASE`` (the M1 playtest-readiness refresh, recorded C24)
moves to the recorded C25 (``../recording-c25/``: schema 37, projection
``bca371d8-…``, adapter ``15b-d20-22``, manifest ``15b-manifest-18``). C25
adds no identity and retires none; it types the GameMaster's Heroic
Inspiration award and Aura of Protection, Aura Expansion, Aura of Courage,
Aura of Devotion and Mindless Rage, moving the generated fields of exactly
those six components (``GENERATED_MOVED``). The award's pins
(``capability.AWARD_RULES``) are outside ``MANIFEST``, which alone feeds
``certificate_inputs``; the notes state them instead.

Behaviour sources: ``../m1-c25-award/``, ``../m1-c25-cert/``,
``../m1-c25-sheet/`` and the AC1 catalogue (C25 reconciliation in
``docs/architecture/issue-15d-ac1-contributor-comparison.md``).

Fragments are ASCII and never span the release label. M1 closes no row.
"""

from __future__ import annotations

BASE = "fb8428f3"
#: (rows, linked IDs, guarded rows) of the inventory at ``BASE``.
BASE_COUNTS = (5803, 1279, 89)
#: Every header key that moves, (at BASE, now). Exclusions and the override
#: set do not move.
HEADER_CHANGE = {
    "oracle_file": (
        "srd-5-2-1-corpus-8781d4e0-a3b-c24.json",
        "srd-5-2-1-corpus-8781d4e0-a3b-c25.json",
    ),
    "oracle_sha256": (
        "sha256:b7216657b32f8363c74e52c9a2c9879c0ce6089f299295f923d8f18abb32acdb",
        "sha256:f0bb90a4f05dd71eda554cbcb6174cc8aeced30c239becb13bb3c16a5839d54c",
    ),
    "projection_uuid": (
        "6f4cce5b-dca9-5dca-bdc3-9dc9c64a0d57",
        "bca371d8-c6cb-56de-a846-c5a08bf1e119",
    ),
    "representation_schema": (
        "5d-representation-schema-36",
        "5d-representation-schema-37",
    ),
    "adapter_version": ("15b-d20-21", "15b-d20-22"),
    "manifest_version": ("15b-manifest-17", "15b-manifest-18"),
}

TAG = "recorded C25, adapter 15b-d20-22"

PROTECTION = "classes.paladin.aura_of_protection/aura_of_protection"
EXPANSION = "classes.paladin.aura_expansion/aura_expansion"
COURAGE = "classes.paladin.aura_of_courage/aura_of_courage"
DEVOTION = "classes.paladin.oath_of_devotion.aura_of_devotion/aura_of_devotion"
MINDLESS = "classes.barbarian.path_of_the_berserker.mindless_rage/mindless_rage"
GAINING = "play.d20_tests/gaining_heroic_inspiration"
INSPIRATION = "glossary.heroic_inspiration/heroic_inspiration"
ONLY_ONE = "play.d20_tests/only_one_heroic_inspiration"
RELENTLESS = "classes.barbarian.relentless_rage/relentless_rage"
ZOMBIE = "monsters.zombies.zombie/traits"
OGRE = "monsters.zombies.ogre_zombie/traits"
GUARDIAN = "monsters.shield_guardian.shield_guardian/traits"

_WHY = "C25 types {}; read on the selected C25"
#: Every row whose generated fields C25 moves: (digest at BASE, now, why).
GENERATED_MOVED: dict[str, tuple[str, str, str]] = {
    PROTECTION: (
        "sha256:7667cf0050b0b6b8de91dc22782a8c27daffbdcc50ecc9bdc61da89f332ab57a",
        "sha256:902375a06ec3e7e86e21494f0526879288fe4a11caf46bc3d500b6271f76f36d",
        _WHY.format("feature_aura, aura_save_bonus and aura_benefit_exclusivity"),
    ),
    EXPANSION: (
        "sha256:16134f195ee80ece62e670863c0b36af8fa74d12d61137cc23242b1d7a2b0abe",
        "sha256:6a605a8c924359fbd934a23ffb4ba850a3f3076d412af008aee239ed3c5079f1",
        _WHY.format("aura_size_replacement"),
    ),
    COURAGE: (
        "sha256:3661f3a81e11a1c634c57991324ea5a2430fd5102d68fab30b18277b8009f43f",
        "sha256:2ebcc013c4d4562efcb8ff0821f253c6600cc1f6f35c500a18a9aa63ce97a16b",
        _WHY.format("aura_condition_immunity (Frightened)"),
    ),
    DEVOTION: (
        "sha256:2a8700e9ac412f921bc9ae17ed02c2258decfbdd54e1e234e263f71ca00a233c",
        "sha256:4d6c6b029932033334a76539af5a0cd60accdf200190d392ecffee5ee95df4b5",
        _WHY.format("aura_condition_immunity (Charmed)"),
    ),
    MINDLESS: (
        "sha256:eca985dae303840f949356c12c0bae9c9aa7a75ac775c2d41bf129368a2b2c35",
        "sha256:d0ff763e5e7973427e2ce2542a1d0427f5afd43e50aaa7d134d905cb08b5d526",
        _WHY.format("condition_immunity_while_active"),
    ),
    GAINING: (
        "sha256:a71013dd5b6339fa987705860c5f78f70c43e28f7771e28997e25b378312ad98",
        "sha256:18cc97970e83f880e8ee14e883840f2318b37b8c24fd1ba22c685530f2e8195a",
        _WHY.format("heroic_inspiration_award (no field)"),
    ),
}

# -- test files ------------------------------------------------------------------

AU = "tests/pipeline/rpg/test_auras.py::"
AT = "tests/pipeline/orchestrator/test_aura_turns.py::"
AC = "tests/pipeline/rpg/test_award_aura_certification.py::"
IA = "tests/pipeline/rpg/test_inspiration_award.py::"
HT = "tests/pipeline/orchestrator/test_heroic_inspiration_award_turn.py::"
HP = (
    "tests/ingestion/mechanical/test_heroic_inspiration_award_on_published_release.py::"
)
HS = (
    "tests/ingestion/mechanical/test_heroic_inspiration_sheet_on_published_release.py::"
)
PREF = "tests/services/dnd5e_state/test_heroic_inspiration_award_preference.py::"
FACTS = "tests/ingestion/mechanical/test_aura_and_award_facts.py::"
SC = "tests/pipeline/rpg/test_save_contributor_discovery.py::"
CE = "tests/pipeline/rpg/test_creature_effects.py::"
PH = "tests/pipeline/rpg/test_prose_holds.py::"
SD = "tests/pipeline/rpg/test_shared_damage.py::"
USP = "tests/pipeline/rpg/test_unchosen_subclass_play.py::"
CT = "tests/pipeline/orchestrator/test_m1_contributor_turns.py::"
REST = "tests/pipeline/rpg/test_rest.py::"


def _p(prefix: str, name: str, *params: str) -> list[str]:
    return [f"{prefix}{name}[{p}]" for p in params] or [prefix + name]


_SHAPES = _p(
    AU, "test_any_other_shape_refuses_by_name", "minimum-2", "wisdom", "15-feet"
)
_C25 = AC + "test_recorded_c25_is_the_certified_release_and_executes_every_feature"
_UNRELATED = AC + "test_an_unrelated_override_leaves_every_aura_executed"
_NO_SET = AC + "test_no_shared_set_governs_an_aura_or_mindless_rage_record"


_AURA_KEYS = (
    "aura_of_protection",
    "aura_expansion",
    "aura_of_courage",
    "aura_of_devotion",
)


def _overridden(key: str, n: int) -> str:
    return AC + f"test_an_overridden_aura_is_not_executed[{key}-left{n}]"


def _facts(*params: str) -> list[str]:
    return _p(FACTS, "test_each_payload_round_trips_and_is_schema_37_only", *params)


#: The award, delivered and reloaded through the product's own paths.
_AWARD = [
    HT + "test_an_award_is_delivered_reloaded_and_spent_on_a_later_roll",
    HT + "test_beside_a_roll_it_lands_after_it_in_the_same_turn",
    HT + "test_a_hidden_spend_in_the_same_turn_is_followed_by_the_award",
    *_p(
        HT,
        "test_a_paused_turn_gives_it_once_after_its_last_roll",
        "reroll_taken",
        "reroll_declined",
    ),
    HT + "test_a_failed_resume_rolls_back_and_the_retry_awards_once",
    HT + "test_a_failed_delivery_rolls_back_and_the_retry_awards_once",
    HT + "test_a_duplicate_is_lost_not_stacked",
    HT + "test_beside_a_contest_it_is_refused_before_any_die",
    HT + "test_beside_a_fall_it_lands_after_the_fall",
    HT + "test_a_fall_that_asks_the_sojourner_gives_it_on_its_resume",
    *_p(
        HT,
        "test_a_malformed_award_fails_closed_and_shows_nothing",
        "a_recipient",
        "no_reason",
        "too_long",
        "extra_field",
    ),
    HP + "test_the_award_is_delivered_reloaded_and_spent_over_http",
]
#: The earned award's hidden-spend preference, offered on the owner's sheet.
_PREFERENCE = [
    HS + "test_a_gm_award_offers_the_preference_on_the_owners_sheet",
    HS + "test_an_award_beside_a_roll_offers_it_too",
    HS + "test_a_gain_sources_setup_choice_stands_after_a_gm_award",
    PREF + "test_admitted_where_the_award_is_typed",
]
_AWARD_SEAM = [
    IA + "test_recorded_c25_types_the_award_with_no_field",
    IA + "test_a_typed_award_gives_it_once_with_its_provenance",
    IA + "test_a_duplicate_is_lost_never_stacked",
    IA + "test_the_award_lands_after_the_turns_own_spend_or_gain",
    IA + "test_a_sheet_recording_no_holding_is_refused",
    *_p(IA, "test_a_shape_not_executed_refuses", "two_awards", "with_a_field"),
    *_p(IA, "test_the_limit_of_one_must_be_typed", "none", "two"),
    IA + "test_an_override_or_another_release_is_not_the_certified_authority",
    IA + "test_the_authentic_s1_binding_keeps_the_award",
    IA + "test_typing_the_award_moves_no_certified_operation",
    AC + "test_the_award_set_certifies_on_the_certified_release",
    AC + "test_the_award_set_governs_what_the_award_reads",
    *_p(
        AC,
        "test_an_override_of_an_award_rule_refuses_and_the_fall_pins_stand",
        "gaining_heroic_inspiration",
        "only_one_heroic_inspiration",
    ),
    *_p(
        AC,
        "test_a_removed_award_rule_is_missing_authority",
        "gaining_heroic_inspiration",
        "only_one_heroic_inspiration",
    ),
    AC + "test_another_release_refuses_the_award",
    AC + "test_an_override_of_a_rule_the_award_does_not_read_leaves_it_certified",
    AC + "test_the_refactored_fall_certificate_keeps_its_message",
    *_facts("award"),
    FACTS + "test_the_award_is_placed_once_on_a_general_rule",
    FACTS + "test_an_unknown_field_is_refused_at_the_payload_boundary[award-field]",
]
_RESOURCEFUL = [
    REST + "test_human_resourceful_gives_heroic_inspiration_in_the_same_record",
    REST + "test_an_inspired_humans_duplicate_is_lost_unasked",
]

#: IDs added to each row's proof (a new proof for ``MINTED`` rows).
ADDED: dict[str, list[str]] = {
    PROTECTION: [
        *_p(
            AU,
            "test_a_paladin_6_adds_its_charisma_modifier_minimum_1",
            "16-3",
            "12-1",
            "8-1",
            "20-5",
        ),
        AU + "test_a_paladin_5_has_no_aura",
        AU + "test_an_incapacitated_holder_gets_nothing_from_its_own_aura",
        AU + "test_a_covered_ally_takes_the_highest_bonus_never_the_sum",
        AU + "test_a_holder_covered_by_a_stronger_paladin_takes_that_one",
        AU + "test_an_incapacitated_covering_holder_gives_nothing",
        AU + "test_a_covered_creature_ally_saves_with_the_bonus",
        AU + "test_a_named_typed_aura_no_longer_refuses_one_saver",
        AU + "test_the_question_states_each_holders_reach",
        AU + "test_one_list_cannot_cover_two_savers",
        AU + "test_one_list_asked_about_two_subjects_across_questions_refuses",
        AU + "test_cover_reaches_only_the_asked_subjects",
        AU + "test_a_holder_the_turn_could_change_still_refuses",
        AU + "test_a_holder_incapacitated_by_a_timed_condition_still_refuses",
        *_p(
            AU,
            "test_an_allys_death_save_covered_by_an_aura",
            "True-8-success",
            "False-8-failure",
            "True-1-failure",
            "True-6-failure",
        ),
        AU + "test_a_dying_paladins_own_death_save_has_no_bonus",
        AU + "test_relentless_rages_save_takes_a_covering_aura",
        AU + "test_relentless_rages_save_with_a_named_c25_holder_plays",
        *_SHAPES[:2],
        AU + "test_a_missing_fact_of_the_three_refuses",
        AT + "test_a_paladin_6_saves_against_a_breath_with_its_aura",
        _overridden("aura_of_protection", 0),
        AC + "test_an_overridden_protection_refuses_the_save_before_any_die",
        AC + "test_a_named_holders_overridden_aura_refuses_the_ally_check",
        AC + "test_relentless_rages_save_takes_no_overridden_covering_aura",
        _UNRELATED,
        _C25,
        _NO_SET,
        *_facts("aura", "save-bonus", "exclusivity"),
        FACTS + "test_aura_of_protection_is_placed_once_on_a_class_feature",
        *_p(
            FACTS, "test_an_aura_benefit_sits_beside_its_feature_aura", "bonus", "only"
        ),
        FACTS + "test_an_unknown_field_is_refused_at_the_payload_boundary[aura-field]",
    ],
    EXPANSION: [
        AU + "test_paladin_18_needs_aura_expansion_typed_too",
        AU + "test_the_question_states_each_holders_reach",
        _SHAPES[2],
        _overridden("aura_expansion", 1),
        _C25,
        *_facts("expansion"),
        FACTS + "test_the_referring_families_are_placed_once_on_a_class_feature"
        "[expansion]",
    ],
    COURAGE: [
        AU + "test_a_paladin_10_is_immune_to_frightened_and_c24_still_refuses",
        AU + "test_a_covered_allys_immunity_and_existing_condition",
        AU + "test_a_frightened_allys_disadvantage_goes_while_courage_covers_it",
        AU + "test_an_ally_already_frightened_is_asked_about",
        _overridden("aura_of_courage", 2),
        AC + "test_an_overridden_immunity_aura_refuses_its_no_save_condition[courage]",
        AC + "test_an_overridden_courage_never_suppresses_an_allys_frightened",
        AC + "test_an_overridden_courage_leaves_a_save_it_cannot_change",
        _UNRELATED,
        _C25,
        _NO_SET,
        *_facts("courage"),
        FACTS + "test_the_referring_families_are_placed_once_on_a_class_feature"
        "[courage]",
    ],
    DEVOTION: [
        AU + "test_a_devotion_paladin_7_saves_against_charmed_and_is_immune",
        AU + "test_devotion_without_protection_typed_is_not_executed",
        AT + "test_an_immune_holder_is_hit_and_not_charmed[aura-of-devotion]",
        _overridden("aura_of_devotion", 3),
        AC + "test_an_overridden_immunity_aura_refuses_its_no_save_condition[devotion]",
        _UNRELATED,
        _C25,
        *_facts("devotion"),
    ],
    MINDLESS: [
        AU + "test_a_raging_berserker_is_immune_and_a_calm_one_is_not",
        AU + "test_entering_rage_ends_charmed_and_frightened",
        AU + "test_rage_entry_resolves_with_the_end",
        AT + "test_an_immune_holder_is_hit_and_not_charmed[mindless-rage]",
        AC + "test_an_overridden_mindless_rage_refuses_immunity_and_entry",
        _C25,
        _NO_SET,
        *_facts("mindless-rage"),
        FACTS + "test_the_referring_families_are_placed_once_on_a_class_feature"
        "[mindless-rage]",
    ],
    GAINING: [*_AWARD, *_PREFERENCE, *_AWARD_SEAM, *_RESOURCEFUL],
    INSPIRATION: [*_AWARD, *_PREFERENCE],
    ONLY_ONE: [
        HT + "test_a_duplicate_is_lost_not_stacked",
        IA + "test_a_duplicate_is_lost_never_stacked",
        *_p(IA, "test_the_limit_of_one_must_be_typed", "none", "two"),
    ],
    RELENTLESS: [
        AU + "test_relentless_rages_save_takes_a_covering_aura",
        AU + "test_relentless_rages_save_with_a_named_c25_holder_plays",
        AC + "test_relentless_rages_save_takes_no_overridden_covering_aura",
    ],
}

#: The ``executed`` cases the aura worker added beside the in-place updated
#: C24 refusal witnesses (negatives too: the same functions run an override).
ADDED[PROTECTION] += [
    CE + "test_a_save_another_creatures_aura_could_change[executed-None]",
    SC + "test_a_death_save_an_aura_covers_refuses_before_any_die[executed-None]",
]
ADDED[GUARDIAN] = _p(
    SD,
    "test_one_list_names_save_auras_and_damage_covers_without_collision",
    "executed-None",
    "executed_both-unsupported_capability",
)

#: The four #254 regressions fixed on C25 (../m1-c25-regressions/README.md):
#: each fix's failing-before witness and its control, on the rows they concern.
RG = "tests/pipeline/rpg/test_m1_c25_regressions.py::"
RAGE = "classes.barbarian.rage/rage"
EXPEND = "play.d20_tests/heroic_inspiration"
RESOURCEFUL = "character_origins.human/resourceful"
RALLY = "classes.fighter.champion.survivor/heroic_rally"
THAUM = "classes.cleric.divine_order/thaumaturge"
MAGIC = "classes.druid.primal_order/magician"
_SURVIVING = [
    RG + "test_two_cantrips_on_one_role_may_keep_either",
    RG + "test_a_cantrip_known_from_a_surviving_source_is_still_excluded",
]
ADDED |= {
    RAGE: [
        *_p(
            RG,
            "test_a_rage_override_never_blocks_a_wizards_save",
            "no-condition",
            "paralyzed",
        ),
        RG + "test_a_rage_override_still_refuses_the_raging_barbarians_save",
    ],
    EXPEND: [
        RG + "test_a_long_rest_lets_a_later_operation_spend_heroic_inspiration_again",
        RG + "test_a_short_rest_gives_no_heroic_inspiration_back",
        RG + "test_one_operation_still_spends_heroic_inspiration_once",
    ],
    RESOURCEFUL: [
        RG + "test_a_long_rest_lets_a_later_operation_spend_heroic_inspiration_again",
    ],
    RALLY: [
        RG + "test_heroic_rally_stops_at_the_reduced_maximum",
        RG + "test_heroic_rally_without_a_reduction_heals_in_full",
    ],
    THAUM: [
        RG + "test_both_roles_recorded_may_keep_the_role_cantrip[thaumaturge]",
        *_SURVIVING,
        RG + "test_guidance_also_cited_to_the_class_stays_excluded",
        "tests/services/dnd5e_state/test_order_role_retained_cantrip.py::"
        "test_both_roles_recorded_keeps_guidance_through_the_sheet",
    ],
    MAGIC: [
        RG + "test_both_roles_recorded_may_keep_the_role_cantrip[magician]",
        *_SURVIVING,
    ],
}
#: One sentence per regression row; its fix is runtime, its claim unchanged.
_FIXED = "Since the {tag} (review-15d-m1/m1-c25-regressions/): {what}"
APPENDS_REGRESSIONS: dict[str, str] = {
    RAGE: "a Rage override no longer blocks a save of a creature not raging "
    "(a Wizard's), while a raging Barbarian's save under it is still refused, "
    "naming Rage.",
    EXPEND: "Heroic Inspiration regained (Resourceful's Long Rest) is offered "
    "again to a later operation of the same sequence; a Short Rest gives none "
    "back, and one operation still spends it once. Open: a delivered Turn "
    "with a Long Rest between two rolls is not witnessed.",
    RESOURCEFUL: "the Inspiration it gives on a finished Long Rest can be spent "
    "by a later operation of the same sequence.",
    RALLY: "the regain stops at the maximum less any Hit Point maximum "
    "reduction; without one it heals in full.",
    THAUM: "the role repair offers the role's own cantrip when both roles are "
    "recorded, and still excludes a cantrip known from a source that "
    "survives the replacement (the class).",
    MAGIC: "the role repair offers the role's own cantrip when both roles are "
    "recorded, and still excludes a cantrip known from a source that "
    "survives the replacement.",
}

#: Rows with no proof at BASE that this migration proves: the new proof binds
#: the C25 header and the row's C25 digest. Their note is replaced.
MINTED: dict[str, str] = {
    GAINING: (
        "Executed on {release} (C25 types heroic_inspiration_award, no field; "
        "the award's rules are pinned outside MANIFEST by "
        "capability.AWARD_RULES, so certificate_inputs do not show them): the "
        "GameMaster's award (playing-the-game.md:423) gives the acting "
        "character Heroic Inspiration through a delivered Turn, after the "
        "Turn's own rolls and spends, with its reason and provenance; it is "
        "reloaded and spent on a later roll, over HTTP on the published C25 "
        "store too; a failed delivery rolls back and the retry awards once; "
        "a paused Turn gives it once after its last roll (a reroll taken or "
        "declined, or a fall that asks the Sojourner, on its resume), and a "
        "failed resume rolls back and the retry awards once; beside a fall it "
        "lands after the fall; a duplicate while already inspired "
        "is lost, never stacked. The earned award offers its hidden-spend "
        "preference on the owner's sheet, and a gain source's setup choice "
        "stands after it. Other rules' gains (playing-the-game.md:425) "
        "execute on their own rows (Resourceful on a finished Long Rest; "
        "Heroic Warrior at its turn start). Refused before any die or write: "
        "an award beside a contest, a malformed award (a recipient, "
        "no reason, too long, an extra field), a sheet recording no holding, "
        "an award shape the release does not type, an override or removal of "
        "a pinned award rule (incompatible certification, missing authority) "
        "and another release. Open: giving a duplicate to another player "
        "character (the glossary row's)."
    ),
    EXPANSION: (
        "Partial on {release} (C25 types aura_size_replacement, 30 feet): a "
        "Paladin 18's aura executes only with Aura Expansion typed beside "
        "Aura of Protection (an untyped or overridden Expansion leaves the "
        "aura unexecuted and refused before any die), and the aura question "
        "states each holder's reach. Open: the reach is the GameMaster's "
        "range statement, not cross-checked against the map (#211), so no "
        "witness shows a creature between 10 and 30 feet covered by the map."
    ),
}

_OLD_PROTECTION_OPEN = (
    "Open (legal uses not executed): the bonus itself (C24 types nothing for "
    "the aura; a reviewed successor must type it), so every applicable save is "
    "refused, not played; the holder's own save has no delivered-Turn node; "
    "the GameMaster's range statement is not cross-checked against the map "
    "(#211)."
)
_OLD_DEVOTION_OPEN = (
    "Open (legal uses not executed): the Immunity itself (C24 types none; a "
    "reviewed successor must), so each applicable case is refused, not "
    "played; the ally refusal has no delivered-Turn witness; an ally's forced "
    "save is checked against every aura in range, so once Aura of Protection "
    "executes a non-Charmed save beside a Devotion Paladin would over-refuse; "
    "clause-borne Charmed save effects (Lamia Corrupting Touch and others) "
    "refuse first through their own unexecuted clause; the GameMaster's range "
    "statement is not cross-checked against the map (#211)."
)
_ALLY_AURA_REFUSED = (
    "Refused before any die: an ally's aura that could change the save (named "
    "in range, or holders unread),"
)
_ALLY_AURA_NOW = (
    "Since the {tag} a named Paladin 6+ ally in range adds its Aura of "
    "Protection bonus to the save; refused before any die: holders unread or "
    "a range not named (missing state),"
)
_PROVENANCE_GAP = (
    "the delivered record of a no-save hit says the condition met an Immunity "
    "but not whose (runtime provenance gap, reported to the runtime owner)"
)

#: (exact text after the label moves, replacement, why): each must occur once.
NOTE_EDITS: dict[str, list[tuple[str, str, str]]] = {
    PROTECTION: [
        (
            "Guarded on {release}: the aura's bonus is not executed.",
            "Executed on {release} (C25 types feature_aura, aura_save_bonus and "
            "aura_benefit_exclusivity): the holder's Charisma modifier, minimum "
            "+1, is added to its own saves and to a covered ally's (character "
            "or creature), the highest one bonus at a time, never summed, and "
            "none from an Incapacitated holder.",
            "C25 types the bonus; the saves execute it",
        ),
        (
            "Refused before any die wherever a Paladin 6+ ally's aura could "
            "change a save the runtime rolls:",
            "Through the aura question wherever a Paladin 6+ ally's aura could "
            "change a save the runtime rolls (the bonus executed when the "
            "GameMaster names the holder in range):",
            "the question now executes rather than refuses",
        ),
        (
            "The holder's own save refuses before any die, naming it:",
            "The holder's own save carries the bonus (before C25 it refused "
            "before any die, naming it):",
            "C25 executes the holder's own save",
        ),
        (
            _OLD_PROTECTION_OPEN,
            "Through a delivered Turn a Paladin 6 saves against a breath with "
            f"its bonus ({TAG}). Refused before any die: holders unread or a "
            "range not named (missing state), a holder the Turn could change or "
            "one Incapacitated by a timed condition, one list naming holders for "
            "two savers, an aura shape the release does not type, and an "
            "overridden aura (it is not executed). Open: the GameMaster's range "
            "statement is not cross-checked against the map (#211); "
            "auras_in_range is one list per operation, so an operation whose "
            "savers the list cannot separate refuses; not playable (M1 closes no "
            "row).",
            "C25 executes the bonus; what stays open",
        ),
    ],
    DEVOTION: [
        (
            "Guarded on {release}: a level-3 Devotion Paladin saves, against "
            "Charmed too; from Paladin 7 its own save against Charmed refuses "
            "before any die, naming Aura of Devotion beside Aura of Protection",
            "Executed on {release} (C25 types aura_condition_immunity, "
            "Charmed): a level-3 Devotion Paladin saves, against Charmed too; "
            "from Paladin 7 the holder and an ally the GameMaster names in its "
            "aura are immune to Charmed (a failed save and a no-save hit leave "
            "no Charmed), and before C25 its own save against Charmed refused "
            "before any die, naming Aura of Devotion beside Aura of Protection",
            "C25 types the Immunity",
        ),
        (
            "Its Immunity to Charmed is isolated by a hit that charms with no "
            "save (a Sprite's Enchanting Bow): on a Paladin 7 holder the "
            "delivered Turn fails closed before any die, naming it, with no "
            "sheet revision or audit row,",
            "Its Immunity to Charmed is isolated by a hit that charms with no "
            "save (a Sprite's Enchanting Bow): on a Paladin 7 holder the "
            f"delivered Turn is hit and not charmed ({TAG}; before C25 it failed "
            "closed before any die),",
            "C25 executes the no-save Immunity on the holder",
        ),
        (
            "on an ally the GameMaster names in the aura it refuses before any "
            "die, naming it,",
            "on an ally the GameMaster names in the aura the charm does not land "
            "(AC1 case 5),",
            "C25 executes the ally's Immunity",
        ),
        (
            _OLD_DEVOTION_OPEN,
            "An ally's non-Charmed save beside a Devotion Paladin 7 takes the "
            "bonus with no refusal (AC1 case 8, the feared over-refusal does not "
            "occur). Refused before any die: an overridden aura, and Devotion "
            f"typed without Aura of Protection. Open: {_PROVENANCE_GAP}; "
            "clause-borne Charmed save effects (Lamia Corrupting Touch and "
            "others) refuse first through their own unexecuted clause; the "
            "GameMaster's range statement is not cross-checked against the map "
            "(#211); not playable (M1 closes no row).",
            "C25 executes the Immunity; what stays open",
        ),
    ],
    MINDLESS: [
        (
            "A no-save Charmed hit (a Sprite's Enchanting Bow) on a raging "
            "Berserker 6 fails the delivered Turn closed before any die, naming "
            "it, with nothing written (M1 playtest readiness, adapter "
            "15b-d20-21; it was charmed before).",
            "A no-save Charmed hit (a Sprite's Enchanting Bow) on a raging "
            f"Berserker 6 is delivered with no Charmed ({TAG}; under C24 the "
            "Turn failed closed before any die, and before that it was "
            "charmed).",
            "C25 executes the Immunity",
        ),
    ],
    INSPIRATION: [
        (
            "Open: the GameMaster's award (playing-the-game.md:423) has no "
            "route: no proposal, prompt field or operation awards it, and no "
            "refusal is witnessed, so it is an unreachable legal use (needs a "
            "prompt-contract and manifest change; orchestrator and "
            "certification owners).",
            f"Since the {TAG} the GameMaster's award (playing-the-game.md:423) "
            "executes through a delivered Turn and over HTTP on the published "
            "C25 store (its own row, play.d20_tests/gaining_heroic_inspiration), "
            "reloaded and spent on a later roll, a duplicate lost. Open: giving "
            "a duplicate to a player character who lacks it (no route).",
            "C25 types the award; its row is proved",
        ),
    ],
    ONLY_ONE: [
        (
            "Heroic Inspiration gained any other way, and giving it to another "
            "player character, have no route here.",
            "A duplicate from the GameMaster's award is lost too, never stacked "
            f"({TAG}). Giving it to another player character has no route.",
            "C25 types the award",
        ),
    ],
    RELENTLESS: [
        (
            "Since C21, also refused before any die when an ally's aura could "
            "change the save (a holder named in range, on the mover's map, or "
            "holders unread);",
            f"Since the {TAG} a named Paladin 6+ ally in range adds its Aura of "
            "Protection bonus to the offered save (never made for the player); "
            "refused before any die when the holders are unread or a holder is "
            "on the mover's map without a stated range, or its aura is "
            "overridden;",
            "C25 executes the bonus",
        ),
    ],
    ZOMBIE: [(_ALLY_AURA_REFUSED, _ALLY_AURA_NOW.format(tag=TAG), "C25 executes")],
    OGRE: [(_ALLY_AURA_REFUSED, _ALLY_AURA_NOW.format(tag=TAG), "C25 executes")],
}

#: Hand-written sentences appended to a row's note.
APPENDS: dict[str, str] = {
    COURAGE: (
        f"Executed on the {TAG} (C25 types aura_condition_immunity, "
        "Frightened): a Paladin 10 and an ally the GameMaster names in its aura "
        "are immune to Frightened (a failed save and a no-save hit leave none), "
        "and a Frightened ally's Disadvantage goes while covered. Refused before "
        "any die: an overridden aura (it never suppresses an ally's Frightened); "
        "an ally already Frightened is asked about. Open: "
        f"{_PROVENANCE_GAP}; the range statement is not cross-checked against "
        "the map (#211)."
    ),
    MINDLESS: (
        "Entering Rage ends a recorded Charmed or Frightened in the same "
        "record; an overridden Mindless Rage refuses both its Immunity and its "
        f"entry clause. Open: {_PROVENANCE_GAP}."
    ),
}

#: Linked IDs removed (id -> why). The other eleven C24-refusal witnesses
#: that failed on C25 (.claude-pr/m1-award-scratch/pipeline.log) were
#: updated in place by the aura worker, names kept: an override now makes the
#: aura unexecuted where C24 left it untyped, and an ``executed`` case is
#: added. They stay linked (as negatives where the tracer sees the override).
DROPPED: dict[str, str] = dict.fromkeys(
    _p(
        CT,
        "test_a_no_save_charm_on_an_immune_holder_fails_closed_before_any_die",
        "aura-of-devotion",
        "mindless-rage",
    ),
    "asserted the C24 refusal C25 executes; replaced by test_aura_turns.py's "
    "test_an_immune_holder_is_hit_and_not_charmed (linked in ADDED)",
)

_OVERRIDE = (
    "the function runs an Aura of Protection overridden in the index "
    "(_feature_overridden), so the tracer taints every case: "
)
#: Injected controls among the linked IDs (C21's tracer): each edits the
#: index (an override, a removed fact or another shape) and checks a refusal
#: or that an unread edit is not refused. Linked beside the positives.
NEGATIVES: dict[str, str] = {
    **dict.fromkeys(
        [
            *_p(
                CE,
                "test_a_save_another_creatures_aura_could_change",
                "None-missing_state",
                "paladin-unsupported_capability",
                "named2-None",
                "executed-None",
            ),
            *_p(
                SC,
                "test_a_death_save_an_aura_covers_refuses_before_any_die",
                "None-missing_state",
                "holder-unsupported_capability",
                "executed-None",
            ),
            *_p(
                SC,
                "test_relentless_rages_save_an_aura_covers_refuses_before_any_die",
                "None-missing_state",
                "holder-unsupported_capability",
            ),
            *_p(
                SC,
                "test_undead_fortitudes_save_an_aura_covers_refuses_before_any_die",
                "None-missing_state-monsters.zombies.zombie",
                "None-missing_state-monsters.zombies.ogre_zombie",
                "holder-unsupported_capability-monsters.zombies.zombie",
                "holder-unsupported_capability-monsters.zombies.ogre_zombie",
                "none-None-monsters.zombies.zombie",
                "none-None-monsters.zombies.ogre_zombie",
            ),
            *_p(
                SD,
                "test_one_list_names_save_auras_and_damage_covers_without_collision",
                "guardian-unsupported_capability",
                "paladin-unsupported_capability",
                "both-unsupported_capability",
                "none-None",
                "executed-None",
                "executed_both-unsupported_capability",
            ),
            SC + "test_a_dying_paladins_own_aura_is_inactive_at_its_death_save",
        ],
        _OVERRIDE + "an unexecuted aura refuses, and the rest of the cases",
    ),
    **dict.fromkeys(
        [
            *_SHAPES,
            AU + "test_a_missing_fact_of_the_three_refuses",
            AU + "test_paladin_18_needs_aura_expansion_typed_too",
            AU + "test_devotion_without_protection_typed_is_not_executed",
        ],
        "an aura fact reshaped, removed or left untyped in the index: not executed",
    ),
    **dict.fromkeys(
        [
            *(_overridden(k, n) for n, k in enumerate(_AURA_KEYS)),
            AC + "test_an_overridden_protection_refuses_the_save_before_any_die",
            AC + "test_a_named_holders_overridden_aura_refuses_the_ally_check",
            AC + "test_relentless_rages_save_takes_no_overridden_covering_aura",
            *_p(
                AC,
                "test_an_overridden_immunity_aura_refuses_its_no_save_condition",
                "courage",
                "devotion",
            ),
            AC + "test_an_overridden_courage_never_suppresses_an_allys_frightened",
            AC + "test_an_overridden_courage_leaves_a_save_it_cannot_change",
            AC + "test_an_overridden_mindless_rage_refuses_immunity_and_entry",
            AC + "test_an_unrelated_override_leaves_every_aura_executed",
        ],
        "an aura overridden in the index: it is not executed and its holds "
        "refuse (or, unrelated, every aura still executes)",
    ),
    **dict.fromkeys(
        [
            *_p(
                AC,
                "test_an_override_of_an_award_rule_refuses_and_the_fall_pins_stand",
                "gaining_heroic_inspiration",
                "only_one_heroic_inspiration",
            ),
            *_p(
                AC,
                "test_a_removed_award_rule_is_missing_authority",
                "gaining_heroic_inspiration",
                "only_one_heroic_inspiration",
            ),
            AC
            + "test_an_override_of_a_rule_the_award_does_not_read_leaves_it_certified",
            AC + "test_the_refactored_fall_certificate_keeps_its_message",
            *_p(IA, "test_a_shape_not_executed_refuses", "two_awards", "with_a_field"),
            *_p(IA, "test_the_limit_of_one_must_be_typed", "none", "two"),
            IA + "test_an_override_or_another_release_is_not_the_certified_authority",
        ],
        "an award rule overridden, removed or reshaped in the index: refused "
        "(incompatible certification, missing authority), or unread and certified",
    ),
}

_REASON = (
    "CRD Issue 15d (#231) M1 on the recorded C25 (adapter 15b-d20-22, manifest "
    "15b-manifest-18): {what}; no applicable case is silent (see note). Not "
    "playable: M1 closes no row."
)
#: ``open`` -> ``guarded_refusal``, each with its recorded reason.
TRANSITIONS: dict[str, str] = {
    GAINING: _REASON.format(
        what="the GameMaster's award executes through a delivered Turn and over "
        "HTTP, other rules' gains on their own rows, and every award the "
        "release does not certify or the Turn cannot deliver is refused before "
        "any die or write"
    ),
}
#: Rows minted that stay ``open`` with proof.
PARTIAL = {EXPANSION}

#: AC1 controls new since BASE and the keys each proves.
AC1_CONTROLS_NEW: dict[str, tuple[str, ...]] = {
    "test_bypassing_the_aura_bonus_is_reported": (
        "aura_of_protection",
        "relentless_rage",
        "undead_fortitude",
    ),
    "test_bypassing_the_typed_immunities_is_reported": (
        "aura_of_courage",
        "aura_of_devotion",
        "mindless_rage",
    ),
    "test_untyping_the_auras_restores_the_refusals_by_name": (
        "aura_of_protection",
        "aura_of_courage",
        "aura_of_devotion",
        "mindless_rage",
        "relentless_rage",
        "undead_fortitude",
    ),
}

#: Not linked, stated.
UNLINKED: dict[str, str] = {
    AU
    + "test_superseded_c24_is_untyped_and_recorded_c25_is_read_exactly": (
        "reads the superseded C24 beside C25"
    ),
    AU + "test_c24_control_the_same_paladin_still_refuses": "superseded C24",
    AU
    + "test_an_allys_death_save_c24_control_refuses_before_any_die": ("superseded C24"),
    HT + "test_on_c24_the_award_refuses_by_name_and_writes_nothing": "superseded C24",
    IA + "test_c24_types_no_award_so_it_refuses_by_name": "superseded C24",
    IA + "test_a_story_still_bound_to_c24_is_another_release": "superseded C24",
    IA
    + "test_c25_before_its_certification_is_refused": (
        "C25 uncertified (a pre-certification state, not the selected release)"
    ),
    HP
    + "test_before_c25_is_certified_the_award_is_refused_and_writes_nothing": (
        "C25 uncertified (a pre-certification state, not the selected release)"
    ),
    HS
    + "test_with_the_award_untyped_the_sheet_shows_the_holding_and_offers_nothing": (
        "an untyped (C24) binding"
    ),
    PREF + "test_refused_where_the_award_is_untyped": "an untyped (C24) binding",
}

APPENDS |= {k: _FIXED.format(tag=TAG, what=v) for k, v in APPENDS_REGRESSIONS.items()}
