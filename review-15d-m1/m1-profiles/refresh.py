"""Link Initiative evidence to the 336 creature-profile rows (CRD Issue 15d,
#231 milestone 1). Inventory schema unchanged; nothing closes.

    venv/Scripts/python.exe review-15d-m1/m1-profiles/refresh.py \
        [--collect | --dry | --write]

Input is the working inventory, so the refresh composes with peers' refreshes.
Each profile row (``kind == "creature"``, no component) must be ``open`` with
no ``proof`` and no ``note``, or hold this script's own earlier output (its
note begins with ``PRIOR``), which is replaced; a rerun is idempotent. It
gains:

* ``proof``: the header's binding, the row's own ``digest`` and the linked
  node IDs. The IDs are selected from pytest's own collection of ``FILES``,
  never composed by hand.
* ``note``: what the links show, and an ``Open:`` residual.

The rows stay ``open``, so the proof is reported as ``pending`` and credits no
claim (``srd_inventory.check``). A record row cannot close while its trait and
action components are open (M4). The header and every other row must be byte
identical after serialization.

``--collect`` (the default) collects, plans and prints counts. ``--dry`` also
runs ``srd_inventory.check`` with every linked ID assumed passed, against the
baseline ``HEAD``. Neither writes, and neither is evidence. ``--write`` does
what ``--dry`` does, then writes if the file did not change meanwhile. It is
the integration owner's run, followed by the linked-proof run
(``test_srd_inventory.py``).
"""

from __future__ import annotations

import copy
import json
import os
import subprocess
import sys
from collections import Counter
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from afterworlds.pipeline.rpg import srd_inventory as inv  # noqa: E402
from afterworlds.pipeline.rpg.capability import ADAPTER_VERSION  # noqa: E402

E = "tests/pipeline/rpg/test_profile_initiative_evidence.py::"
P = "tests/pipeline/rpg/test_printed_initiative.py::"
CREATED = "tests/pipeline/rpg/test_created_creature_turns.py::"
SUN = "tests/pipeline/rpg/test_sunlight_at_entry.py::"
HTTP = (
    "tests/ingestion/mechanical/test_combat_entry_correction_on_published_release.py::"
)
HTTP_SUN = "tests/ingestion/mechanical/test_sunlight_at_entry_on_published_release.py::"
STAND = "tests/pipeline/rpg/test_standing_invisible.py::"
HTTP_STAND = (
    "tests/ingestion/mechanical/test_standing_invisible_on_published_release.py::"
)
ITEM = "tests/pipeline/rpg/test_item_created_creature_turns.py::"
ITEM_TURN = "tests/pipeline/orchestrator/test_item_created_creature_turn.py::"
HTTP_MADE = "tests/ingestion/mechanical/test_created_profiles_on_published_release.py::"
BINDING = "tests/pipeline/rpg/test_item_creature_binding.py::"
BINDING_TURN = "tests/pipeline/orchestrator/test_item_creature_binding_turn.py::"
BUILDS = "tests/ingestion/mechanical/test_created_profile_builds.py::"
#: Later batches' witnesses on two profile rows, kept with their clauses.
ATTACKS = "tests/pipeline/rpg/test_m1_standing_attacks.py::"
BURST_TURN = "tests/pipeline/orchestrator/test_initiative_burst_turn.py::"
BURST = "tests/pipeline/rpg/test_burst_of_ingenuity.py::"
BURST_ORDER = "tests/pipeline/rpg/test_initiative_burst.py::"
FILES = tuple(
    t.removesuffix("::")
    for t in (
        E,
        P,
        CREATED,
        SUN,
        HTTP,
        HTTP_SUN,
        STAND,
        HTTP_STAND,
        ITEM,
        ITEM_TURN,
        HTTP_MADE,
        BINDING,
        BINDING_TURN,
        BUILDS,
        ATTACKS,
        BURST_TURN,
        BURST,
        BURST_ORDER,
    )
)

STALKER = "monsters.invisible_stalker.invisible_stalker"
ARCHMAGE = "monsters.mages.archmage"
GRAY_OOZE = "monsters.gray_ooze.gray_ooze"
KOBOLD = "monsters.kobold.kobold_warrior"
SHADOW = "monsters.shadow.shadow"
GIANT_INSECT = "spells.giant_insect.giant_insect"
STEED = "spells.find_steed.otherworldly_steed"
SPIRIT = "spells.summon_dragon.draconic_spirit"
ANIMATED = "spells.animate_objects.animated_object"
AVATAR = "magic_items.mysterious_deck.avatar_of_death"
GIANT_FLY = "magic_items.figurine_of_wondrous_power.giant_fly"
SPHINX = "monsters.sphinxes.sphinx_of_wonder"
PROFILES = 336
COUNTS = {"admitted": 324, "sunlight": 8, "unprinted": 4}

#: Every profile row links these: binding, membership, source review, controls.
SHARED = tuple(
    E + t
    for t in (
        "test_the_evidence_runs_on_the_selected_c26",
        "test_every_profile_is_classified_once_from_its_source_block",
        "test_every_scanned_phrase_in_a_profile_has_a_reviewed_disposition",
        "test_an_unreviewed_phrase_a_stale_review_and_a_new_holder_are_reported",
        "test_a_profile_dropped_or_doubled_is_reported",
        "test_a_mistyped_source_line_is_reported_against_the_binding",
    )
)
#: Delivered Turns (POST /api/stories/{id}/turns) and the profiles they enter.
DELIVERED: dict[str, tuple[str, ...]] = {
    ARCHMAGE: (
        HTTP + "test_an_archmage_enters_at_initiative_with_its_printed_modifier",
        HTTP + "test_printed_modifiers_are_used_as_recorded_on_joining",
    ),
    GRAY_OOZE: (HTTP + "test_printed_modifiers_are_used_as_recorded_on_joining",),
    KOBOLD: (
        HTTP_SUN
        + "test_a_coin_flipped_before_a_pause_is_not_flipped_again_and_is_reused",
        HTTP_SUN + "test_an_omitted_determination_is_obtained_from_the_gamemaster",
        HTTP_SUN
        + "test_an_answered_ambiguity_is_settled_by_one_hidden_coin_and_play_continues",
    ),
    SHADOW: tuple(
        HTTP_SUN
        + "test_a_shadows_typed_weakness_follows_its_finding_on_the_recorded_"
        + f"successor[{p}]"
        for p in ("sunlight-2d20kl1", "none-1d20")
    ),
    GIANT_INSECT: tuple(
        HTTP
        + f"test_a_stat_block_with_no_printed_initiative_enters_by_neither_door[{op}]"
        for op in ("start_encounter", "join_encounter")
    ),
    STALKER: (
        HTTP_STAND
        + "test_a_narrated_stalker_rolls_initiative_with_advantage_and_records_"
        + "nothing",
    ),
}


def _made(spell: str) -> tuple[str, ...]:
    """A concentration spell's creature on delivered Turns: it joins behind
    its legal creator across a reload; the creator cannot start a fight."""
    return tuple(
        HTTP_MADE + t + f"[{spell}]"
        for t in (
            "test_a_sustained_creature_joins_behind_its_creator_and_keeps_it_on_"
            "reload",
            "test_a_concentrating_creator_cannot_start_a_fight_yet",
        )
    )


DELIVERED[GIANT_INSECT] += (
    *_made("spells.giant_insect"),
    *(
        HTTP_MADE + "test_a_join_without_an_established_creation_refuses_before_"
        f"any_die[{case}]"
        for case in (
            "another_component",
            "another_spell",
            "concentration_ended",
            "no_creator",
            "no_origin",
        )
    ),
)
DELIVERED |= {
    ANIMATED: _made("spells.animate_objects"),
    SPIRIT: _made("spells.summon_dragon"),
    STEED: (
        HTTP_MADE + "test_a_steed_in_play_shares_its_paladins_count_across_a_reload",
        HTTP_MADE + "test_a_ridden_steed_refuses_before_any_die",
    ),
    AVATAR: (
        HTTP_MADE
        + "test_the_avatar_of_death_rolls_its_printed_initiative_across_a_reload",
    ),
    GIANT_FLY: tuple(
        HTTP_MADE + f"test_a_figurines_giant_fly_{t}_its_creator_only_stated_unridden"
        for t in ("follows", "joins_behind")
    ),
}

#: Witnesses whose IDs do not carry the template key: test function names,
#: every collected parametrization of each linked (``P``/``CREATED``).
EXTRAS: dict[str, tuple[str, ...]] = {
    STEED: tuple(
        CREATED + t
        for t in (
            "test_an_unridden_steed_shares_its_capable_creators_count_by_the_tie_order",
            "test_an_unridden_steed_joins_on_its_creators_standing_count",
            "test_a_steed_ridden_or_unstated_refuses_before_any_die",
            "test_conflicting_or_misplaced_riding_refuses_before_any_die",
            "test_an_incapacitated_creator_governs_over_a_ridden_steed",
            "test_an_incapacitated_creators_steed_takes_its_turn_immediately_after",
            "test_a_steed_whose_standing_creator_was_not_read_refuses",
        )
    ),
    SPIRIT: (CREATED + "test_an_unseen_spirit_is_recorded_unseen_and_rolls_nothing",),
    AVATAR: (P + "test_the_avatar_of_death_is_no_newcomer_for_want_of_hit_points",),
    GIANT_FLY: (
        *(
            ITEM + t
            for t in (
                "test_an_unridden_fly_takes_its_turn_immediately_after_its_creator",
                "test_an_unridden_fly_joins_behind_its_creators_standing_count",
                "test_an_incapacitated_creators_fly_still_needs_its_riding_stated",
                "test_a_fly_ridden_or_unstated_refuses_before_any_die",
                "test_a_fly_whose_creation_is_not_established_refuses",
                "test_an_overridden_figurine_is_not_executed",
                "test_an_unridden_flys_turn_begins_with_its_basis_kept",
                "test_a_fly_mounted_or_unstated_gets_no_turn",
                "test_the_scene_marks_only_a_recorded_mount_as_needing_riding",
                "test_the_prompt_never_leaves_a_giant_fly_out_and_its_figurine_"
                "fly_never_rolls",
                # Not summoned: the printed +1, no placement, no riding.
                "test_a_fly_with_no_origin_or_an_absent_one_rolls_its_printed_"
                "initiative",
            )
        ),
        # The stated figurine origin's binding to its item record.
        *(
            BINDING + t
            for t in (
                "test_the_versions_moved_with_the_item_creature",
                "test_the_figurine_is_certified_per_read_in_no_governing_set",
                "test_the_item_creature_pin_is_exactly_the_certified_releases",
                "test_a_disabled_figurine_refuses_its_fly_before_any_die",
            )
        ),
        # ... and on a production Turn (cert30), with its control.
        BINDING_TURN + "test_a_fly_whose_figurine_is_disabled_fails_the_turn_closed",
        BINDING_TURN + "test_the_same_rig_still_starts_a_fight_without_it",
        *(
            ITEM_TURN + t
            for t in (
                "test_an_unridden_fly_enters_after_its_creator_and_its_turns_"
                "restate_riding",
                "test_a_fly_ridden_or_unstated_fails_the_turn_closed",
                "test_an_unridden_fly_joins_behind_its_creator_with_no_die",
            )
        ),
    ),
    STALKER: (
        E + "test_the_invisible_stalker_rolls_with_advantage_at_both_doors",
        E + "test_reading_no_standing_condition_is_detected",
        P + "test_every_printed_profile_rolls_its_printed_modifier_through_the_adapter",
        *(
            STAND + t
            for t in (
                "test_a_stalker_rolls_with_advantage_and_stores_nothing",
                "test_the_writer_is_told_totals_and_never_the_condition_or_the_dice",
                "test_an_unaware_stalker_joining_rolls_one_d20",
                "test_both_doors_govern_the_invisible_initiative_rule",
                "test_a_recorded_invisible_is_not_counted_twice",
                "test_surprise_cancels_the_advantage_to_one_d20",
                "test_a_stalker_recorded_invisible_and_one_unrecorded_share_one_roll",
                "test_an_unseen_stalker_rolls_hidden_and_apart_from_a_seen_one",
                "test_an_override_of_the_stalkers_traits_refuses_before_any_die",
                "test_an_active_effect_on_the_stalker_refuses_before_any_die",
                "test_a_grant_this_code_cannot_place_refuses",
                "test_only_the_stalker_has_a_standing_condition_in_c26",
            )
        ),
        # Since the M1 playability evidence: attacks read its standing Invisible.
        *(
            ATTACKS + t
            for t in (
                "test_a_creatures_attack_on_the_stalker_refuses_the_same_way",
                "test_a_recorded_invisible_on_the_stalker_is_not_doubled",
                "test_a_weapon_attack_on_the_stalker_refuses_on_its_standing_invisible",
                "test_creatures_with_no_standing_condition_are_unaffected",
                "test_the_stalker_attacking_is_read_by_the_same_reader",
                "test_without_the_grant_the_stalker_was_silently_hit",
            )
        ),
    ),
    # Since the C27 Reaction resolution: Burst of Ingenuity on its Initiative.
    SPHINX: (
        BURST_TURN
        + "test_a_delivered_start_reads_the_gamemasters_burst_on_the_sphinxs_"
        "initiative",
        BURST_TURN + "test_a_newcomer_sphinx_takes_burst_on_its_own_entry_initiative",
        BURST + "test_a_newcomer_sphinx_entering_combat_holds_its_initiative",
        BURST + "test_a_sphinx_entering_combat_holds_its_own_initiative",
        BURST + "test_a_sphinx_joining_a_fight_holds_its_initiative",
        BURST_ORDER + "test_a_sphinx_whose_reaction_is_spent_in_the_fight_is_not_able",
        BURST_ORDER + "test_an_arriving_sphinx_is_ranked_on_its_answered_total",
        BURST_ORDER
        + "test_the_sphinxs_own_initiative_is_decided_and_the_order_reads_it",
    ),
}

#: The Giant Insect's controls: riding is the item's rail, not every
#: after-creator placement's; a disabled figurine leaves the spell path alone.
EXTRAS[GIANT_INSECT] = (
    ITEM + "test_a_spell_creature_after_its_creator_still_needs_no_riding",
    BINDING + "test_the_spell_path_is_unaffected_and_still_governed",
)
#: The legal creators the delivered Turns seed, judged by setup's own
#: validation: each created profile links its creator's build (the Avatar's
#: and the Fly's creator is the Wizard 9 of Summon Dragon) and the controls.
_BUILT = {
    ANIMATED: "spells.animate_objects",
    GIANT_INSECT: "spells.giant_insect",
    SPIRIT: "spells.summon_dragon",
    STEED: "spells.find_steed",
    AVATAR: "spells.summon_dragon",
    GIANT_FLY: "spells.summon_dragon",
}
for _key, _spell in _BUILT.items():
    EXTRAS[_key] = (
        *EXTRAS.get(_key, ()),
        BUILDS + "test_each_creator_passes_setup_with_its_spell_and_nothing_to_"
        f"choose[{_spell}]",
        BUILDS + "test_a_wrong_maximum_and_a_new_characters_missing_xp_are_problems",
        BUILDS + "test_an_unmade_background_increase_is_a_setup_problem",
    )

#: This script's own earlier notes begin so, and are replaced, not refused.
PRIOR = "Evidence for the M1 profile Initiative on the selected C"
TAG = f"M1 profile Initiative on the selected C27 (adapter {ADAPTER_VERSION})"
_DELIVERY = (
    "Delivered Turns witness the shape only for the Archmage, Gray Ooze, "
    "Kobold Warrior, Shadow, Invisible Stalker and the six created profiles"
)
#: What the created profiles' delivered Turns stand on.
_SEEDED = (
    "on the published C27 store, the creator a legal sheet the setup's own "
    "validation passes and the creature already in play (its stored origin "
    "stands in for the cast or activation, which is not executed)"
)
#: Later batches' clauses on two profile rows, verbatim with their own
#: adapter stamps (``m1-integrated-review-inv``'s ``kept`` refuses a drop).
_STALKER_SINCE = (
    "Since the M1 playability evidence, adapter 15b-d20-27: attacks by and "
    "against it read its standing Invisible through the attacks' shared "
    "condition reader: a character's weapon attack or a creature's attack on "
    "it refuses before any die exactly as a recorded Invisible does (sight "
    "that depends on a sense's range is not executable here), recorded "
    "Invisible is not doubled, nothing is stored, and with the standing view "
    "removed the Club rolls as if it were seen (the control); its own attacks "
    "are refused by the same reader, witnessed at the reader only, since its "
    "Wind Swipe refuses earlier on its own unexecuted mechanics."
)
_SPHINX_SINCE = (
    "Since the C27 Reaction resolution, adapter 15b-d20-30: in the "
    "adjudication service its own Initiative at combat start, on joining a "
    "fight or as a newcomer is rolled once and then its Burst of Ingenuity is "
    "asked (a use and its Reaction left): a take adds 2 to the total the "
    "order reads, a decline leaves it as rolled, and a take on a start leaves "
    "it beginning the fight with its Reaction spent until its own turn (its "
    "Reactions row); where no decision can be asked (no action-resolution "
    "sequence), beside another roller its range is asked first, and once "
    "stated it still refuses before any die while it can answer; the "
    "adapter-level roll above is unchanged."
)
NOTES: dict[str, str] = {
    "ordinary": (
        f"Evidence for the {TAG}: the printed Initiative parsed from this "
        "stat block in the pinned SRD 5.2.1 text equals C27's fact, and the "
        "production adapter rolls one d20 plus exactly that modifier at "
        "Initiative and on joining (a newcomer made as production makes one); "
        "a scan of the block for prose that could change its own roll is "
        "reviewed, with controls. Open: adapter-level membership, not "
        f"delivery ({_DELIVERY}); the stat block's other traits and entries "
        "are M4. Not playable: M1 closes no row."
    ),
    "sunlight": (
        f"Evidence for the {TAG}: the source-printed modifier rolls in the "
        "shade and, in sunlight, with Disadvantage from the stat block's typed "
        "trait, at both doors, by the GameMaster's call; an undetermined "
        "exposure refuses before any die. Open: adapter-level membership, not "
        f"delivery ({_DELIVERY}); the stat block's other traits and entries "
        "are M4. Not playable: M1 closes no row."
    ),
    "always_invisible": (
        f"Evidence for the {TAG}: the trait says the stalker has the Invisible "
        "condition (monsters-A-Z.md:10103), which gives Advantage on "
        "Initiative (rules-glossary.md:992; printed 22 = 10 + 7 + 5). Combat "
        "entry reads that typed grant for the roll only, so a narrated, "
        "stored or recorded-Invisible stalker rolls two d20s keeping the "
        "higher plus the printed +7 at both doors, Advantage named once; "
        "surprise cancels it to one d20; an override or an active effect "
        "refuses before any die; nothing is recorded (a delivered Turn "
        "witnesses this). Supersedes issue-15d-srd-playability.md:396's "
        f"one-d20 reading. {_STALKER_SINCE} Open: no attack by or on it plays "
        "(Invisible's sight is not executable here); the stat block's other "
        "traits and entries are M4. Not playable: M1 closes no row."
    ),
    "unprinted": (
        f"Evidence for the {TAG}: the stat block prints no Initiative entry "
        "and its creating spell states its turn on the creator's count "
        "(source and C27's null pair); as an ordinary combatant it is refused "
        "at both doors before any die; with its origin and creator recorded "
        "it is placed on the creator's count with no die. Delivered Turns "
        f"{_SEEDED}: it joins behind its concentrating creator with no die and "
        "keeps that place across a reload; a join whose creation is not "
        "established refuses before any die. Open: a creator concentrating on "
        "the spell cannot start a fight (the active effect is refused, an "
        "over-hold; it can only join); no cast route creates it (M4); the stat "
        "block's other traits and entries are M4. Not playable: M1 closes no "
        "row."
    ),
}
_ITEM_OPEN = (
    "Open: the item that creates it is not executed; the stat block's other "
    "traits and entries are M4. Not playable: M1 closes no row."
)
#: Rows whose class note would say something untrue of them.
ROW_NOTES: dict[str, str] = {
    GIANT_FLY: (
        f"Evidence for the {TAG}, in two cases kept apart. Not summoned (no "
        "origin recorded, as narrated, or one naming a record the binding "
        "lacks, which the store refuses): the source-printed +1 equals C27's "
        "fact and it rolls one d20 plus it at both doors, places nothing and "
        "takes no riding fact (adapter level). Stated as the Ebony Fly "
        "figurine's creature, whose creature 'takes its turn immediately "
        "after you on your Initiative count' (magic-items.md:2094): it never "
        "rolls its +1; with its creator recorded and riding stated unridden it "
        "takes its turn right after its creator with no die at both doors, "
        "and ridden (not typed) or riding unstated it refuses before any die; "
        "the figurine record, its placing component or fact disabled by an "
        "override refuses it before any die (its binding is pinned and "
        f"checked against C27). Delivered Turns {_SEEDED} witness the stated "
        f"origin only, at both doors and across a reload. {_ITEM_OPEN}"
    ),
    AVATAR: (
        f"Evidence for the {TAG}: the source-printed +3 equals C27's fact and a "
        "continuing Avatar with recorded Hit Points rolls one d20 plus it at "
        "both doors; a narrated one refuses before any die, since its Hit "
        "Points are half its summoner's maximum (magic-items.md:2954). Its "
        "only printed route is the Mysterious Deck's Skull card, which states "
        "no turn placement: a delivered Turn "
        f"{_SEEDED} rolls its printed +3 and keeps the order across a reload. "
        f"{_ITEM_OPEN}"
    ),
    STEED: (
        f"Evidence for the {TAG}: the stat block prints no Initiative entry and "
        "Find Steed states its turn (source and C27's null pair); as an "
        "ordinary combatant it is refused at both doors before any die; with "
        "its origin and creator recorded, an unridden steed shares its "
        "creator's count and one with an Incapacitated creator acts right "
        "after it, with no die; a ridden or unstated steed refuses before any "
        f"die. Delivered Turns {_SEEDED}: unridden, it shares its Paladin's "
        "count across a reload; ridden, it refuses before any die. Open: no "
        "cast route creates it (Find Steed M3); the stat block's other traits "
        "and entries are M4. Not playable: M1 closes no row."
    ),
    SPHINX: f"{NOTES['ordinary']} {_SPHINX_SINCE}",
}


def classify(row: Mapping[str, Any]) -> str:
    if row["id"] == STALKER:
        return "always_invisible"
    return {"admitted": "ordinary"}.get(row["initiative"], row["initiative"])


def _matching(collected: Iterable[str], prefix: str, key: str) -> list[str]:
    """Collected nodes of *prefix* whose parameter ID names *key* exactly."""
    return sorted(
        t
        for t in collected
        if t.startswith(prefix)
        and "[" in t
        and key in t[t.index("[") + 1 : -1].split("-")
    )


def links(row: Mapping[str, Any], collected: set[str]) -> list[str]:
    """The node IDs a profile row links, selected from *collected*."""
    key, kind = row["id"], classify(row)
    own = [E + f"test_the_source_and_the_binding_print_the_same_initiative[{key}]"]
    if kind == "ordinary":
        own.append(
            E + "test_an_ordinary_profile_rolls_its_source_printed_modifier_at_both_"
            f"doors[{key}]"
        )
        own.append(
            E + "test_reading_dexterity_instead_of_the_printed_modifier_is_detected"
        )
    elif kind == "sunlight":
        own.append(
            E + "test_a_sunlight_profile_rolls_its_printed_modifier_by_the_"
            f"gamemasters_call[{key}]"
        )
        own.append(E + "test_dropping_the_sunlight_reading_is_detected")
        own += _matching(collected, SUN, key)
    elif kind == "always_invisible":
        own += _matching(collected, P, key)
    else:
        own.append(
            E + "test_an_unprinted_profile_prints_none_and_its_spell_states_its_"
            f"turn[{key}]"
        )
        own += _matching(collected, P, key) + _matching(collected, CREATED, key)
    if key in (STALKER, GRAY_OOZE):
        own.append(
            E + "test_only_the_stalker_prints_a_score_its_traits_explain_as_advantage"
        )
    for name in EXTRAS.get(key, ()):
        found = [t for t in collected if t == name or t.startswith(name + "[")]
        own += found or [name]  # an uncollected extra is refused by plan()
    return sorted({*own, *SHARED, *DELIVERED.get(key, ())})


def note(row: Mapping[str, Any]) -> str:
    return ROW_NOTES.get(row["id"]) or NOTES[classify(row)]


def plan(
    inventory: Mapping[str, Any], collected: set[str]
) -> dict[str, dict[str, Any]]:
    """Each profile row's ``proof`` and ``note``; refuses on anything else."""
    header = inventory["header"]
    rows = [
        r
        for r in inventory["rows"]
        if r["kind"] == "creature" and r["component"] is None
    ]
    if len(rows) != PROFILES:
        raise SystemExit(f"{len(rows)} profile rows, expected {PROFILES}")
    if (got := dict(Counter(r["initiative"] for r in rows))) != COUNTS:
        raise SystemExit(f"Initiative readings {got}, expected {COUNTS}")
    planned: dict[str, dict[str, Any]] = {}
    for row in rows:
        tests = links(row, collected)
        if missing := [t for t in tests if t not in collected]:
            raise SystemExit(
                f"{row['id']}: {len(missing)} links do not collect: {missing}"
            )
        proof = {k: header[k] for k in inv._PROOF_BINDING}  # noqa: SLF001
        proof |= {
            "override_set_uuid": header["override_set_uuid"],
            "digest": row["digest"],
            "tests": tests,
        }
        new = {"proof": proof, "note": note(row)}
        if row["disposition"] != "open":
            raise SystemExit(f"{row['id']} is {row['disposition']}, not open")
        ours = str(row.get("note", "")).startswith(PRIOR)
        held = {k: row.get(k) for k in new}
        if any(k in row for k in new) and held != new and not ours:
            raise SystemExit(f"{row['id']} already holds another proof or note")
        planned[row["id"]] = new
    return planned


def apply(inventory: Mapping[str, Any], planned: Mapping[str, Any]) -> dict[str, Any]:
    result = copy.deepcopy(dict(inventory))
    for row in result["rows"]:
        if row["id"] in planned:
            row.update(copy.deepcopy(planned[row["id"]]))
    before = {r["id"]: r for r in inventory["rows"] if r["id"] not in planned}
    after = {r["id"]: r for r in result["rows"] if r["id"] not in planned}
    if before != after or result["header"] != inventory["header"]:
        raise SystemExit("a row or header outside the profile rows changed")
    return result


def collect(files: Iterable[str] = FILES) -> set[str]:
    done = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "--collect-only",
            "-q",
            "--no-cov",
            "-p",
            "no:cacheprovider",
            *files,
        ],
        cwd=REPO,
        env={
            **os.environ,
            "PYTHONPATH": os.pathsep.join([str(REPO / "src"), str(REPO)]),
        },
        capture_output=True,
        text=True,
    )
    nodes = {line.strip() for line in done.stdout.splitlines() if "::" in line}
    if done.returncode != 0 or not nodes:
        raise SystemExit(
            f"collection failed:\n{done.stdout[-2000:]}{done.stderr[-2000:]}"
        )
    return nodes


def require_bound(header: Mapping[str, Any]) -> None:
    """Proofs copy the header binding: a header behind the code's adapter
    version would bind every new proof stale, so rebind the header first."""
    if header["adapter_version"] != ADAPTER_VERSION:
        raise SystemExit(
            f"header adapter_version {header['adapter_version']} is not "
            f"{ADAPTER_VERSION}; regenerate the header before --write"
        )


def main(mode: str) -> None:
    path = inv.INVENTORY_PATH
    read = path.read_bytes()
    inventory = json.loads(read)
    # Otherwise --write would rewrite unrelated bytes (CRLF, spacing).
    if inv.serialize_inventory(inventory).encode() != read:
        raise SystemExit(f"{path} is not in serialize_inventory's form")
    collected = collect()
    planned = plan(inventory, collected)
    result = apply(inventory, planned)
    text = inv.serialize_inventory(result)
    tests = sorted({t for p in planned.values() for t in p["proof"]["tests"]})
    kinds = Counter(classify(r) for r in result["rows"] if r["id"] in planned)
    print("profile rows", len(planned), dict(sorted(kinds.items())))
    print("distinct linked IDs", len(tests), "of", len(collected), "collected")
    print(
        "already linked",
        sum(1 for r in inventory["rows"] if r["id"] in planned and r.get("proof")),
    )
    if mode == "--collect":
        print("all linked IDs collect; wrote nothing")
        return
    checked = json.loads(text)
    evidence = dict.fromkeys(inv.proof_tests(checked), inv.Evidence.PASSED)
    report = inv.check(
        checked,
        inv.generate_membership(),
        inv.load_approvals(),
        evidence=evidence,
        baseline=inv.load_baseline("HEAD"),
    )
    mine = [e for e in report.errors if e.split(":")[0] in planned]
    print(
        "check errors on profile rows",
        len(mine),
        "elsewhere",
        len(report.errors) - len(mine),
    )
    by_message = Counter(e.split(": ", 1)[-1] for e in report.errors if e not in mine)
    for message, count in sorted(by_message.items()):
        print(f"  {count} x {message}")
    for line in mine:
        print("ERROR", line)
    pending = sorted(planned.keys() & report.pending.keys())
    print("pending (linked, not credited)", len(pending))
    print("dispositions", dict(Counter(r["disposition"] for r in checked["rows"])))
    if mode == "--write":
        require_bound(inventory["header"])
    if not report.ok:
        raise SystemExit("srd_inventory.check is not ok")
    if len(pending) != len(planned):
        raise SystemExit("a profile row's proof is not reported pending")
    if mode == "--dry":
        print("structure only (every linked ID assumed passed); wrote nothing")
        return
    if path.read_bytes() != read:
        raise SystemExit(f"{path} changed during the run")
    path.write_text(text, encoding="utf-8", newline="\n")
    print("wrote", path)


if __name__ == "__main__":
    args = sys.argv[1:] or ["--collect"]
    if args not in (["--collect"], ["--dry"], ["--write"]):
        raise SystemExit("usage: refresh.py [--collect | --dry | --write]")
    main(args[0])
