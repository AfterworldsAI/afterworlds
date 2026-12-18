"""Reviewed data for the M1 protections inventory refresh (CRD Issue 15d,
#231): what ``refresh.py`` changes, and why. Data only.

Still the recorded C24; no disposition changes. The adapter moves to
``15b-d20-20`` and the manifest to ``15b-manifest-16``
(``../recert/``): every proof is rebound, and the no-stacking row gains
``creature_attack`` and ``creature_save_effect`` as certificate inputs.
Behaviour changed in ``../../m1-fall-drop/README.md``:

* Dark One's Blessing's bystander clause executes on the three damaging
  routes, from the GameMaster's ``enemies_within_10_feet``, each named
  holder certified for the operation under its own binding
  (``fiend.refuse_before``);
* a fall's damage runs the creature-damage preflight before its die;
* Slow Fall in a tracked encounter still refuses, now before the fall's die.
"""

from __future__ import annotations

BASE = "fdf3e992"
EXPECTED_HEADER_CHANGE = {
    "adapter_version": ("15b-d20-19", "15b-d20-20"),
    "manifest_version": ("15b-manifest-15", "15b-manifest-16"),
}
NO_STACKING = "play.damage_and_healing/no_stacking_temporary"
#: The one generated-field change the code makes on C24.
EXPECTED_GENERATED = {
    NO_STACKING: {
        "certificate_inputs": (
            ["weapon_attack"],
            ["creature_attack", "creature_save_effect", "weapon_attack"],
        )
    }
}

DOB = "classes.warlock.fiend_patron.dark_ones_blessing/dark_ones_blessing"
SLOW = "classes.monk.slow_fall/slow_fall"
FALL = "glossary.falling/fall_damage"
GIFT = (
    "classes.warlock.eldritch_invocation_options.gift_of_the_protectors/"
    "gift_of_the_protectors"
)

FC = "tests/pipeline/rpg/test_fiend_c24.py::"
FT = "tests/pipeline/orchestrator/test_fiend_turn.py::"
CC = "tests/pipeline/rpg/test_c24_certification.py::"
FALLS = "tests/pipeline/orchestrator/test_falls_c24_turn.py::"
RFT = "tests/pipeline/orchestrator/test_relentless_fall_turn.py::"
ADAPTER = "adapter 15b-d20-20"

#: (exact text in the written note, replacement, why): each must occur once.
NOTE_EDITS: dict[str, list[tuple[str, str, str]]] = {
    DOB: [
        (
            "Guarded before any die: an attack that could drop its target "
            "without the enemy fact (missing state), and damage by anyone else "
            "that could drop a creature while a typed holder is read. Open: the "
            "10-foot bystander clause has no route (no fact states who stands "
            "within 10 feet of the victim).",
            "Guarded before any die: an attack that could drop its target "
            "without the enemy fact (missing state). Someone else's reduction "
            f"executes on the M1 protections ({ADAPTER}): on a weapon attack "
            "(a Retaliation included), a creature attack or a creature save "
            "effect, the GameMaster states which characters each damaged "
            "creature is an enemy of and within 10 feet of "
            "(enemies_within_10_feet); a named holder gains as the reducer "
            "would, after the damage's final outcome, recorded on the "
            "operation (dark_ones_blessing_bystanders) and persisted once "
            "through the Turn (a failed or stale delivery rolls the whole Turn "
            "back, a retry grants once). The acting holder is asked keep or "
            "take on a shown operation; a hidden one keeps what is held; a "
            "save effect dropping several creatures applies the gains in "
            "order, the larger kept, never stacked; a reducer named beside its "
            "own kill gains once. Guarded before any die: such a drop possible "
            "with the field unstated while an eligible holder is read (missing "
            "state, naming no character or creature), malformed pairs "
            "(invalid selection), a non-acting holder already holding "
            "another source's Temporary Hit Points, and a named holder whose "
            "own binding does not certify the operation (its gain executes "
            "the no-stacking rule under that binding: a changed rule is "
            "incompatible certification on the weapon, creature attack, "
            "creature save effect and Retaliation routes; a holder stated "
            "out of range is not read). Open: that non-acting "
            "holder's keep or take (no route asks that player), and the "
            "10-foot statement is the GameMaster's, not cross-checked against "
            "the map (#211).",
            "m1-fall-drop README section 2: the bystander clause executes",
        )
    ],
    SLOW: [
        (
            "Guarded before any effect: in a tracked encounter, or where no "
            "coordination reader is wired, the fall refuses naming Slow Fall.",
            "Guarded before the fall's die (M1 protections, "
            f"{ADAPTER}: the move's dice are guarded, "
            "orchestrator._fall_guarded): in a tracked encounter, or where no "
            "coordination reader is wired, the fall refuses; the precise "
            "refusal names Slow Fall and is logged as the cause, while the "
            "Turn's summary names nothing (the pit is hidden).",
            "m1-fall-drop README sections 1 and 3: refused before the die",
        )
    ],
    FALL: [
        (
            "and refuse before any effect elsewhere (Slow Fall in a tracked "
            "encounter or with no coordination reader, a Ring fall deeper than "
            "60 feet).",
            "and refuse before the fall's die elsewhere (Slow Fall in a "
            "tracked encounter or with no coordination reader, a Ring fall "
            f"deeper than 60 feet). Since the M1 protections ({ADAPTER}) a "
            "fall's damage runs the creature-damage preflight before its die "
            "(damage.preflight with creature=False: no Reaction to a "
            "creature's roll applies): a Petrified mover, a Gift of the "
            "Protectors holder the fall could drop, an unexecuted active "
            "effect, and Relentless Rage and Orc readiness refuse before any "
            "die, the Turn's summary naming nothing (the pit is hidden) and "
            "the cause logged; fall_record keeps the same checks after the "
            "die as a backstop. Open: the guard reads the sheet before "
            "adjudication, so a same-Turn record lowering Hit Points first "
            "can still refuse after the die (closed); the opportunity-trigger "
            "move has no delivered-Turn witness of the guard; a Sojourner's "
            "fall is certified by no manifest operation.",
            "m1-fall-drop README section 1: the fall preflight closure",
        )
    ],
    GIFT: [
        (
            "the holder's own drop is guarded: above 0 Hit Points, damage "
            "whose most could drop it to 0, or whose most is unknown, refuses "
            "before any die; damage that cannot drop it rolls.",
            "the holder's own drop is guarded: above 0 Hit Points, damage "
            "whose most could drop it to 0, or whose most is unknown, refuses "
            "before any die; damage that cannot drop it rolls. A fall's "
            f"damage is included since the M1 protections ({ADAPTER}): "
            "refused before the fall's die, a fall that cannot drop it "
            "lands.",
            "m1-fall-drop README section 1: falls run the damage preflight",
        )
    ],
}

#: IDs added to each refreshed row's proof.
ADDED: dict[str, list[str]] = {
    DOB: [
        FC + "test_a_creatures_drop_stated_within_10_feet_grants_the_holder",
        FC + "test_stated_none_within_10_feet_grants_nothing",
        FC + "test_a_stated_holder_whose_neighbour_survives_gains_nothing",
        *(
            FC + f"test_malformed_enemy_pairs_refuse_before_any_die[{bad}]"
            for bad in ("creature_as_character", "not_damaged", "twice")
        ),
        FC + "test_the_acting_holder_is_asked_keep_or_take_when_shown"
        "[dark_ones_blessing-replaced-True]",
        FC + "test_the_acting_holder_is_asked_keep_or_take_when_shown"
        "[keep_temporary_hit_points-kept-False]",
        FC + "test_a_hidden_bystander_gain_keeps_what_is_held",
        FC + "test_a_non_acting_holder_with_others_held_refuses_before_any_die",
        FC + "test_a_breath_that_drops_a_creature_beside_the_holder_grants_once",
        FC + "test_a_story_holder_beside_anothers_drop_refuses_before_any_die",
        FC + "test_a_judged_bystander_drop_waits_unless_its_facts_are_stated",
        FC + "test_the_reducer_named_beside_its_own_kill_gains_once",
        FC + "test_a_hidden_creature_drop_beside_the_holder_never_asks",
        FC + "test_a_holder_caught_by_the_breath_after_its_gain_spends_it_first",
        FC + "test_a_retaliation_that_drops_the_biter_beside_a_story_holder",
        *(
            FC + f"{name}[{route}]"
            for name in (
                "test_a_named_holder_on_a_changed_no_stacking_rule_refuses_"
                "before_any_die",
                "test_a_holder_on_a_changed_rule_stated_out_of_range_is_not_refused",
            )
            for route in ("weapon", "bite", "breath")
        ),
        FC + "test_a_retaliation_beside_a_holder_on_a_changed_rule_refuses_first",
        FT + "test_a_story_holders_bystander_gain_persists_once",
        FT + "test_a_holder_changed_before_delivery_rolls_the_whole_turn_back",
        FT + "test_another_characters_drop_unstated_is_refused_before_any_die",
        CC + "test_every_route_granting_the_blessing_governs_the_no_stacking_rule",
        CC + "test_a_changed_no_stacking_rule_refuses_every_granting_route",
        CC + "test_a_granting_route_without_the_no_stacking_rule_is_missing_authority",
    ],
    SLOW: [
        FALLS + "test_the_pre_die_checks_pass_falls_they_do_not_concern",
    ],
    FALL: [
        FALLS + "test_a_petrified_movers_fall_refuses_before_its_die",
        FALLS + "test_a_fall_that_could_drop_a_gift_holder_refuses_before_its_die"
        "[guarded]",
        FALLS + "test_a_fall_that_cannot_drop_the_gift_holder_lands",
        FALLS + "test_the_pre_die_checks_pass_falls_they_do_not_concern",
        RFT + "test_the_turn_refuses_the_fall_and_leaves_nothing_pending",
    ],
    GIFT: [
        FALLS + "test_a_fall_that_could_drop_a_gift_holder_refuses_before_its_die"
        "[guarded]",
        FALLS + "test_a_fall_that_cannot_drop_the_gift_holder_lands",
    ],
}

#: Linked IDs removed (id -> why): renamed to say what they now assert.
DROPPED: dict[str, str] = {
    CC
    + "test_the_weapon_attack_governs_the_no_stacking_rule": (
        "renamed: every granting route governs it "
        "(test_every_route_granting_the_blessing_governs_the_no_stacking_rule)"
    ),
    CC
    + "test_a_changed_no_stacking_rule_refuses_the_weapon_attack_only": (
        "renamed: it refuses every granting route "
        "(test_a_changed_no_stacking_rule_refuses_every_granting_route)"
    ),
}

#: Injected controls among the added IDs (each edits the index and checks
#: the refusal), linked beside the delivered positives.
NEGATIVES: dict[str, str] = {
    CC
    + "test_a_changed_no_stacking_rule_refuses_every_granting_route": (
        "override of the no-stacking rule: INCOMPATIBLE_CERTIFICATION on the "
        "three granting routes, the others certified"
    ),
    CC
    + "test_a_granting_route_without_the_no_stacking_rule_is_missing_authority": (
        "removal of the no-stacking rule: MISSING_AUTHORITY on the three "
        "granting routes, begin_turn certified"
    ),
    **{
        FC + f"{name}[{route}]": f"{why} ({route})"
        for name, why in (
            (
                "test_a_named_holder_on_a_changed_no_stacking_rule_refuses_"
                "before_any_die",
                "override of the no-stacking rule on the named holder's "
                "binding: INCOMPATIBLE_CERTIFICATION before any die",
            ),
            (
                "test_a_holder_on_a_changed_rule_stated_out_of_range_is_not_refused",
                "the same override on a holder stated out of range: not read, "
                "the damage resolves and grants nothing",
            ),
        )
        for route in ("weapon", "bite", "breath")
    },
    FC
    + "test_a_retaliation_beside_a_holder_on_a_changed_rule_refuses_first": (
        "override of the no-stacking rule on a story holder named on a "
        "Retaliation offer: INCOMPATIBLE_CERTIFICATION at preparation"
    ),
}

#: Not linked, stated: the bypassed fall control draws the die by
#: construction (it shows what the guard prevents; the backstop refuses).
UNLINKED = {
    FALLS + "test_a_fall_that_could_drop_a_gift_holder_refuses_before_its_die"
    "[bypassed]": "a bypass control",
}
