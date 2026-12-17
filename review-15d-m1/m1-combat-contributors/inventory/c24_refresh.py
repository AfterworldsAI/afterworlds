"""Reviewed refresh of the written C24 inventory (CRD Issue 15d, #231 M1):
data only. ``refresh.py`` runs it.

The C24 migration wrote the inventory (``.claude-pr/c24-scratch/
codex-migration.log``). Since then three peer changes altered behaviour that
four proved notes document. No disposition changes:

* **Hidden preferences** (``.claude-pr/c24-scratch/ui.md``, Session 2). Orc
  Relentless Endurance and Champion Heroic Warrior each read a preference set
  when the feature is gained, so a hidden operation no longer saves the use
  by default or refuses.
* **Order cantrip evidence** (``.claude-pr/c24-scratch/order-final.md``). The
  role's extra cantrip must be one, cited as the role's, on the owning
  class's own spell list.
* **Roster discovery** (``.claude-pr/c24-scratch/guards.md`` §1). It changes
  no proved claim: its AC1 keys are all ``AC1_OPEN`` and link nothing.
"""

from __future__ import annotations

ORC = "character_origins.orc/relentless_endurance"
WARRIOR = "classes.fighter.champion.heroic_warrior/heroic_warrior"
THAUM = "classes.cleric.divine_order/thaumaturge"
MAGIC = "classes.druid.primal_order/magician"

RE = "tests/pipeline/rpg/test_relentless_endurance_c24.py::"
HAP = "tests/pipeline/rpg/test_hidden_acquisition_preferences.py::"
HWT = "tests/pipeline/orchestrator/test_hidden_heroic_warrior_turn.py::"
SET = "tests/services/dnd5e_state/test_setup_hidden_acquisition_preferences.py::"
OCE = "tests/pipeline/rpg/test_order_cantrip_evidence.py::"

#: (exact text in the written note, replacement, why): each must occur once.
NOTE_EDITS: dict[str, list[tuple[str, str, str]]] = {
    ORC: [
        (
            "A hidden drop never asks: with no standing preference (none can "
            "be set yet), the use is saved and the drop stands.",
            "A hidden drop never asks: it follows the preference set when the "
            "trait is gained (relentless_endurance_hidden_drop, at setup): "
            "absent, the use is saved and the drop stands; set to use, the "
            "use is spent and it drops to 1 Hit Point instead. A shown drop "
            "still asks whatever is stored.",
            "ui.md Session 2: the stored preference replaces 'none can be set "
            "yet'; the default saves the limited use",
        )
    ],
    WARRIOR: [
        (
            "Guarded before any die: a hidden turn start with an offer pending "
            "(asking would reveal it; no standing preference exists yet), and "
            "a dying Champion 10, refused first through Indomitable's save "
            "hold.",
            "A hidden turn start never asks: it follows the preference set "
            "when Heroic Warrior is gained (heroic_warrior_hidden_turn, at "
            "setup; the level that gains it offers it too, dormant until "
            "Fighter 10 is admitted): absent, Heroic Inspiration is gained "
            "and carried in the preview; set to decline, it is not; the "
            "record names the standing preference, and the delivered hidden "
            "Turn's output names neither the feature nor the choice. A shown "
            "turn start still asks. Guarded before any die: a dying Champion "
            "10, refused first through Indomitable's save hold.",
            "ui.md Session 2: the hidden refusal is removed; the default "
            "gains (it is free); the shown-turn Indomitable hold is unchanged",
        )
    ],
    **{
        row: [
            (
                f"with {role} recorded as the role (its extra cantrip in "
                "spell_access)",
                f"with {role} recorded as the role (one extra cantrip in "
                f"spell_access, cited as the role's and on the {cls} spell "
                "list the binding states)",
                "order-final.md: the role's cantrip is validated for class "
                "list membership and count",
            ),
            (
                "an invalid grant, and an override of the order (incompatible "
                "certification).",
                "an invalid grant; a role cantrip that is off the class list, "
                "not a cantrip known, without a typed level, or cited twice "
                "(invalid); a binding stating no list for the class (missing "
                "authority); and an override of the order, the cited cantrip "
                "or the class (incompatible certification). Open: setup does "
                "not yet ask the extra cantrip to be cited as the role's, so a "
                "sheet recording it under the class refuses as missing state "
                "(order-final.md gap 3).",
                "order-final.md: new guards, and its open repair route",
            ),
        ]
        for row, role, cls in (
            (THAUM, "Thaumaturge", "Cleric"),
            (MAGIC, "Magician", "Druid"),
        )
    },
}


def _order(role: str) -> list[str]:
    return [
        OCE + f"{name}[{role}]"
        for name in (
            "test_an_ordinary_setup_sheet_with_the_extra_cantrip_takes_the_bonus",
            "test_a_levelled_spell_on_the_class_list_does_not_prove_the_role",
            "test_an_invalid_entry_refuses_even_beside_a_valid_one",
            "test_an_invalid_cantrip_beside_the_proven_alternative_refuses",
            "test_a_spell_without_a_typed_level_cannot_prove_the_role",
            "test_a_class_cantrip_not_citing_the_role_proves_nothing",
            "test_an_unrelated_skill_ignores_the_role_evidence",
            "test_an_off_list_cantrip_does_not_prove_the_role",
            "test_two_cantrips_citing_the_role_refuse",
            "test_a_binding_without_the_class_list_refuses_as_missing_authority",
            "test_an_override_of_the_cited_cantrip_refuses_as_incompatible",
            "test_an_override_of_the_class_refuses_as_incompatible",
        )
    ] + [
        OCE + f"test_an_entry_citing_the_role_not_as_a_cantrip_known_refuses"
        f"[{how}-{role}]"
        for how in ("prepared", "known", "granted")
    ]


_ORDER_SHARED = [
    OCE + "test_the_spells_used_here_are_what_the_source_prints",
    OCE + "test_spell_lists_are_the_bound_edges_not_catalogue_membership",
    OCE + "test_removing_the_cantrip_from_the_list_refuses",
    OCE + "test_a_disabled_spell_leaves_the_list_through_the_override_path",
    OCE + "test_bypassing_the_validation_shows_the_exploit_it_prevents",
]

#: IDs added to each refreshed row's proof.
ADDED: dict[str, list[str]] = {
    ORC: [
        RE + "test_a_hidden_drop_with_the_preference_set_uses_it_without_asking",
        HAP + "test_a_shown_drop_still_asks_with_use_stored",
        HAP + "test_a_hidden_drop_with_use_stored_spends_the_use",
        HAP + "test_relentless_endurance_is_offered_to_a_typed_orc_only",
        SET + "test_each_is_offered_only_where_its_feature_is_gained",
        SET + "test_set_on_accept_absent_is_the_default"
        "[orc-relentless_endurance_hidden_drop-None-None]",
        SET + "test_set_on_accept_absent_is_the_default"
        "[orc-relentless_endurance_hidden_drop-use-use]",
        SET + "test_refused_where_not_offered"
        "[relentless_endurance_hidden_drop-use-no Relentless Endurance]",
        SET + "test_an_unknown_value_is_refused_by_the_request"
        "[relentless_endurance_hidden_drop-always]",
    ],
    WARRIOR: [
        HAP + "test_a_hidden_turn_with_decline_stored_starts_without_it",
        HAP + "test_a_shown_turn_still_asks_whatever_is_stored[None]",
        HAP + "test_a_shown_turn_still_asks_whatever_is_stored[decline]",
        HAP + "test_the_preview_carries_a_hidden_gain[True-None-True]",
        HAP + "test_the_preview_carries_a_hidden_gain[True-decline-False]",
        HAP + "test_the_preview_carries_a_hidden_gain[False-None-False]",
        HAP + "test_beneath_indomitable_a_hidden_gain_comes_before_the_death_save",
        HAP + "test_heroic_warrior_is_offered_from_the_level_it_is_gained"
        "[9-classes.fighter.champion-False]",
        HAP + "test_heroic_warrior_is_offered_from_the_level_it_is_gained"
        "[10-classes.fighter.champion-True]",
        HAP + "test_heroic_warrior_is_offered_from_the_level_it_is_gained"
        "[10-None-False]",
        HWT + "test_a_hidden_turn_start_follows_the_standing_preference_unasked[gain]",
        HWT + "test_a_hidden_turn_start_follows_the_standing_preference_unasked"
        "[decline]",
        SET + "test_each_is_offered_only_where_its_feature_is_gained",
        SET + "test_set_on_accept_absent_is_the_default"
        "[champion-heroic_warrior_hidden_turn-None-None]",
        SET + "test_set_on_accept_absent_is_the_default"
        "[champion-heroic_warrior_hidden_turn-decline-decline]",
        SET + "test_refused_where_not_offered"
        "[heroic_warrior_hidden_turn-decline-has not gained Heroic Warrior]",
        SET + "test_an_unknown_value_is_refused_by_the_request"
        "[heroic_warrior_hidden_turn-gain]",
    ],
    THAUM: _order("thaumaturge") + _ORDER_SHARED,
    MAGIC: _order("magician") + _ORDER_SHARED,
}

#: Linked IDs that no longer prove the refreshed claim (id -> why). None: the
#: one renamed-in-spirit ID keeps its node ID and now asserts the new contract.
DROPPED: dict[str, str] = {}

#: Not linked (stated, not silent): the level advancement cases run beneath a
#: monkeypatched ``gain_refusal`` (Fighter 10 is not admitted), and the
#: untyped (C23) Heroic Warrior case runs on C23 components.
UNLINKED = {
    HAP + "test_the_level_gaining_heroic_warrior_asks_its_hidden_turn": "dormant",
    HAP + "test_no_other_level_asks_the_hidden_turn": "dormant",
    HAP + "test_an_untyped_heroic_warrior_still_refuses_a_hidden_turn": "C23",
    HAP + "test_heroic_warrior_untyped_offers_nothing": "C23",
}

#: Injected controls among the added IDs, declared once the tracer names them
#: (each edits the index or a binding and checks the refusal).
NEGATIVES: dict[str, str] = {
    **dict.fromkeys(
        [
            OCE + f"test_a_spell_without_a_typed_level_cannot_prove_the_role[{role}]"
            for role in ("thaumaturge", "magician")
        ],
        "removal: the cantrip's SpellDescriptorFact stripped; MISSING_AUTHORITY",
    ),
    HAP
    + "test_relentless_endurance_is_offered_to_a_typed_orc_only": (
        "removal beside its positive: the typed Orc is offered and validated, "
        "the C23 (untyped) component offers nothing and flags the field"
    ),
}
