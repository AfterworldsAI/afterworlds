"""Move the C19-guarded Rage and rest rows onto the recorded C20 (CRD Issue 15d, #231).

Read ``README.md`` here before running it.

The script takes the 22 rows that ``../../recording-c19/inventory/dispositions.py``
guarded. For each one it keeps ``guarded_refusal`` and leaves the
baseline's transition alone, because no disposition changes. It then does
three things:

- Removes the three C19-only refusal tests. On C20 those features execute.
- Rewrites each note whose claim C20 changes, and adds the C20 evidence.
- Binds each proof to the regenerated header and to the row's own digest.

It also guards the rows in ``NEW``, which C20 newly types, moving them from
the baseline's ``open`` with a recorded transition. Every other row's proof
is left for the C16 rebind, which runs after this script.

The script refuses in any of these cases:

- the header is not the C20 release;
- a reviewer gap in ``PENDING`` is unresolved;
- a linked test comes from a file that still reads the in-memory C20
  fixture or simulates Feral Instinct;
- a moved row is not ``guarded_refusal`` both here and in the baseline, or a
  new row is not ``open`` in the baseline;
- any linked test fails to pass.

Run it from the repository root, after ``scripts/srd_inventory.py generate``
on the selected C20:

    python review-15d-m1/recording-c20/inventory/dispositions.py [BASELINE_REF]
"""

from __future__ import annotations

import importlib.util
import sys
from collections.abc import Iterable, Mapping
from pathlib import Path

sys.path[:0] = ["src", "."]

from afterworlds.pipeline.rpg import srd_inventory as inv  # noqa: E402

GUARDED = "guarded_refusal"
BINDING = (
    "package_uuid",
    "release_version",
    "projection_uuid",
    "override_set_uuid",
    "adapter_version",
    "manifest_version",
)
#: The header C20 must regenerate. The file name follows C11-C19's naming;
#: confirm it against the recording before the first run.
EXPECTED_HEADER = {
    "oracle_file": "srd-5-2-1-corpus-8781d4e0-a3b-c20.json",
    "representation_schema": "5d-representation-schema-32",
}
C19_SCRIPT = (
    Path(__file__).resolve().parents[2] / "recording-c19/inventory/dispositions.py"
)
#: In-memory C20, or simulated Feral Instinct: fixture evidence, not release
#: evidence (``test_relentless_persistent_rage.py``'s own docstring).
FIXTURE_MARKERS = ("c20_fixture", "simulated_feral_instinct")

RC = "tests/pipeline/rpg/test_rage_combat.py::"
T = "tests/pipeline/rpg/test_relentless_persistent_rage.py::"
RAGE = "classes.barbarian.rage/"
RELENTLESS = "classes.barbarian.relentless_rage/relentless_rage"
PERSISTENT = "classes.barbarian.persistent_rage/persistent_rage"
FERAL = "classes.barbarian.feral_instinct/feral_instinct"
P = (
    "tests/ingestion/mechanical/"
    "test_relentless_persistent_rage_on_published_release.py::"
)
TR = "tests/ingestion/mechanical/test_relentless_trample_on_published_release.py::"
F = "tests/pipeline/orchestrator/test_relentless_fall_turn.py::"
CREDITED = (
    T + "test_a_credited_interruption_resets_the_dc_but_a_fresh_10_minutes_does_not"
)
DC_RESET = T + "test_the_dc_rises_by_5_per_use_and_resets_on_either_rest"
REGAIN_ONCE = T + "test_rolling_initiative_offers_the_regain_once_until_a_long_rest"
OUTLASTS = T + "test_the_holders_rage_outlasts_its_turn_ends_with_no_extension"
REST_ORDER = [
    T + "test_initiative_over_a_running_rest_waits_for_its_settlement",
    T + "test_a_credited_interruption_gives_its_use_first_then_offers_the_rest",
    T + "test_an_uncredited_interruption_offers_every_spent_use",
    T + "test_with_nothing_left_after_the_credit_nothing_is_offered_or_spent",
    P + "test_initiative_over_a_running_rest_credits_first_then_offers_the_rest[1]",
    P + "test_initiative_over_a_running_rest_credits_first_then_offers_the_rest[3]",
]

#: C19's refusals of the two features. On C20 they execute, so these cannot
#: prove anything.
C19_ONLY = frozenset(
    {
        RC + "test_persistent_rage_refuses_entry_and_a_raging_attack",
        RC + "test_relentless_rage_refuses_a_drop_to_0_before_any_mutation",
        RC + "test_relentless_rage_refuses_damage_to_its_raging_holder_before_any_die",
    }
)
#: Controls that read only a superseded release (its pinned file): kept as
#: regressions, but no evidence of play on C20.
SUPERSEDED_ONLY = frozenset(
    {"tests/pipeline/rpg/test_rest.py::test_the_superseded_c18_types_no_rest_start"}
)
TRAMPLE = [
    T + f"test_a_trample_save_effect_offers_it_too[{p}]"
    for p in ("None-not_asked", "drop_to_0-declined", "relentless_rage-succeeded")
]

#: Notes whose claim C20 changes. ``{release}`` is the recorded C20.
REWRITTEN: dict[str, str] = {
    RAGE
    + "rage": (
        "Executed on {release} by the rage operation: entry as the turn's Bonus "
        "Action, the typed uses spent and regained on typed rests, entry refused "
        "in Heavy armor before any use. A Persistent Rage holder (Barbarian 15) "
        "enters a Rage with no turn edge, extension or election, and rolling "
        "Initiative offers it the regain of all expended uses. Refused before any "
        "use: any equipped magic item or armor whose category is untyped, "
        "Concentration held, an override on the record."
    ),
    RAGE
    + "duration": (
        "Executed on {release}: lasts to the end of the next turn, extended by the "
        "typed means (an attack roll against an enemy at the player's election, "
        "a forced save (Topple), a Bonus Action), ten minutes of GameMaster-"
        "attested time (Owner ruling A) including rest time, ended early when "
        "damage leaves the character Unconscious. For a Persistent Rage holder, "
        "10 minutes with no extension, ended early only by Unconscious or "
        "donning Heavy armor. A Relentless Rage success leaves the Rage "
        "standing; a failure ends it at 0 Hit Points. Refused before any effect: "
        "an early end not recorded by an operation (Heavy armor donned, a "
        "condition a rider or a failed save would impose), a turn-bound Rage "
        "stored for a Persistent Rage holder."
    ),
    RAGE
    + "strength_advantage": (
        "Executed on {release}: Advantage on the raging character's Strength "
        "checks, contests and saving throws, including a Persistent Rage "
        "holder's Rage after the turn it was entered. Refused before any die: a "
        "Rage whose end went unrecorded."
    ),
    RAGE
    + "damage_resistance": (
        "Executed on {release}: Resistance to Bludgeoning, Piercing and Slashing "
        "damage taken while raging from creature attacks, creature save effects "
        "and falls; other types taken whole. For a raging Relentless Rage "
        "holder, the resisted damage is applied before the optional save is "
        "offered. Refused before any die: an override on the record (the holder "
        "only). Damage from routes the runtime does not execute (spells, other "
        "characters' attacks) has no route here."
    ),
    RAGE
    + "rage_damage": (
        "Executed on {release}: the Barbarian Features table's bonus at the "
        "character's Barbarian level, added to a weapon attack made using "
        "Strength while raging (not doubled on a Critical Hit; none with "
        "Dexterity), including a Persistent Rage holder's attack, which asks "
        "nothing. The Unarmed Strike half has no route: the runtime makes no "
        "Unarmed Strike attack, and its own damage (glossary.unarmed_strike/"
        "damage_option, batch actions-pilot) is untyped and deferred (see "
        "review-15d-m1/recording-c19/inventory/"
        "addendum-2026-12-11-unarmed-strike-batch.md)."
    ),
    PERSISTENT: (
        "Executed on {release} (Barbarian 15): the Rage lasts 10 minutes of "
        "attested time with no extension and ends early only on Unconscious or "
        "donning Heavy armor. Rolling Initiative, alone or starting an "
        "encounter, offers the regain of all expended Rage uses, once until a "
        "Long Rest. A shown roll asks. A hidden roll asks nothing: it applies "
        "the preference the player set when the feature was gained, which "
        "defaults to saving the regain for later; regaining the uses is an "
        "opt-in (Owner, 12 December 2026). Over a running rest, the earned "
        "interruption credit is settled first, and the regain is then offered "
        "only for uses still expended (Owner direction). Declining, having no "
        "decision source, or having nothing expended spends nothing. The "
        "counter survives reload. Refused before any die: a turn-bound Rage "
        "stored for a holder, an override on the feature."
    ),
    RELENTLESS: (
        "Executed on {release} (Barbarian 11). When damage drops a raging "
        "holder to 0 Hit Points without killing it outright, the player is "
        "asked after the damage dice: a creature attack, a save effect "
        "(Trample) or a fall. When the source is hidden, the player is still "
        "asked at once, but only about the character's consequence and their "
        "own choice; the source, attack, roll, hidden DC, damage breakdown and "
        "modifiers stay hidden (Owner choice A). The save is a DC 10 "
        "Constitution saving "
        "throw. The DC rises by 5 per later use and is reset by a Short or Long "
        "Rest's benefits, including a credited Long Rest interruption. A "
        "success sets twice the Barbarian level, held under the Hit Point "
        "maximum, and the Rage stands. A failure is a use and drops the holder "
        "to 0. Declining, or having no decision source, spends nothing. Dying "
        "outright offers nothing. The question pauses a sequence, which "
        "resumes on the same rolls. Refused before any die: an override on the "
        "feature, a foreign counter on the record."
    ),
}

#: Evidence C20 adds to a row: a sentence for the note (``""`` when the note
#: is rewritten above) and node IDs, as collected (``pytest --collect-only``)
#: on the selected C20.
ADDED: dict[str, tuple[str, list[str]]] = {
    RAGE
    + "rage": (
        "",
        [
            T + "test_entering_records_no_turn_edge_and_no_election",
            REGAIN_ONCE,
            P + "test_initiative_offers_the_regain_once_and_a_replay_spends_nothing",
        ],
    ),
    RAGE
    + "duration": (
        "",
        [
            OUTLASTS,
            T + "test_it_lasts_10_minutes_of_attested_time",
            T + "test_only_unconscious_or_heavy_armor_ends_it_early",
            T + "test_a_turn_bound_rage_stored_for_a_holder_is_not_read_as_standing",
            T + "test_a_success_sets_twice_the_barbarian_level_and_the_rage_stands",
            T + "test_a_failure_drops_to_0_ends_the_rage_and_is_still_a_use",
        ],
    ),
    RAGE
    + "strength_advantage": (
        "",
        [OUTLASTS],
    ),
    RAGE
    + "damage_resistance": (
        "",
        [
            T + "test_a_wolf_bite_offers_the_save_after_its_dice",
            *TRAMPLE,
            F + "test_rage_resistance_decides_whether_the_question_comes",
        ],
    ),
    RAGE
    + "rage_damage": (
        "",
        [T + "test_the_holders_own_attack_adds_rage_damage_and_asks_nothing"],
    ),
    PERSISTENT: (
        "",
        [
            T + "test_entering_records_no_turn_edge_and_no_election",
            T + "test_a_turn_bound_rage_stored_for_a_holder_is_not_read_as_standing",
            T + "test_only_unconscious_or_heavy_armor_ends_it_early",
            T + "test_it_lasts_10_minutes_of_attested_time",
            REGAIN_ONCE,
            T
            + "test_declining_or_no_decision_source_spends_nothing"
            + "[keep_persistent_rage-declined]",
            T + "test_declining_or_no_decision_source_spends_nothing[None-not_asked]",
            T
            + "test_a_hidden_initiative_never_asks_the_standing_preference_decides"
            + "[absent-saves]",
            T
            + "test_a_hidden_initiative_never_asks_the_standing_preference_decides"
            + "[regain]",
            T + "test_a_shown_initiative_still_asks_whatever_is_stored",
            T + "test_the_preference_is_validated_and_survives_a_reload",
            *REST_ORDER,
            T + "test_damage_then_initiative_still_waits_and_a_short_rest_settles_it",
            T + "test_a_hidden_initiative_over_a_rest_keeps_its_choice_and_never_asks",
            T + "test_a_hidden_initiative_saving_it_leaves_nothing_waiting",
            T + "test_the_players_waiting_choice_comes_before_any_later_result",
            T + "test_no_rage_is_spent_before_the_interruption_is_settled[False-1]",
            T + "test_no_rage_is_spent_before_the_interruption_is_settled[True-1]",
            T + "test_no_rage_is_spent_before_the_interruption_is_settled[True-0]",
            T + "test_the_new_counters_survive_a_reload_and_validate",
            T + "test_an_override_on_persistent_rage_is_reported_as_one",
            OUTLASTS,
            T + "test_the_holders_own_attack_adds_rage_damage_and_asks_nothing",
            T
            + "test_an_encounter_start_offers_the_regain_to_the_acting_character"
            + "[False]",
            T
            + "test_an_encounter_start_offers_the_regain_to_the_acting_character"
            + "[True]",
            T + "test_an_encounter_start_over_a_running_rest_waits",
            T + "test_the_initiative_regain_pauses_the_sequenced_turn[False]",
            T + "test_the_initiative_regain_pauses_the_sequenced_turn[True]",
            T + "test_the_settlement_regain_pauses_the_sequenced_rest_step",
            T
            + "test_a_hidden_rolls_waiting_regain_settles_on_the_rail_without_a_pause",
            T + "test_the_turn_preview_of_a_waiting_settlement_asks_nothing",
            P + "test_setup_records_a_real_barbarian_on_the_selected_c20[15]",
            P + "test_initiative_offers_the_regain_once_and_a_replay_spends_nothing",
            P + "test_declined_or_full_spends_nothing[keep_persistent_rage]",
            P + "test_declined_or_full_spends_nothing[None]",
            P
            + "test_hidden_initiative_follows_the_preference_set_on_acquisition"
            + "[set-hidden]",
            P
            + "test_hidden_initiative_follows_the_preference_set_on_acquisition"
            + "[absent-hidden]",
            P
            + "test_hidden_initiative_follows_the_preference_set_on_acquisition"
            + "[set-shown]",
        ],
    ),
    RELENTLESS: (
        "",
        [
            T + "test_a_success_sets_twice_the_barbarian_level_and_the_rage_stands",
            T + "test_a_failure_drops_to_0_ends_the_rage_and_is_still_a_use",
            T
            + "test_declining_or_no_decision_source_drops_and_spends_nothing"
            + "[drop_to_0-declined]",
            T
            + "test_declining_or_no_decision_source_drops_and_spends_nothing"
            + "[None-not_asked]",
            T + "test_the_dc_rises_by_5_per_use_and_resets_on_either_rest",
            CREDITED,
            T + "test_dying_outright_or_a_calm_holder_is_never_offered_it",
            T + "test_the_hit_points_are_held_under_the_effective_maximum",
            T + "test_an_override_on_the_feature_is_reported_as_one",
            T + "test_legacy_state_an_absent_counter_is_unused_a_foreign_one_refuses",
            T + "test_a_wolf_bite_offers_the_save_after_its_dice",
            T + "test_a_hidden_bite_asks_at_once_naming_nothing_hidden",
            T + "test_a_hidden_trample_asks_it_too",
            *TRAMPLE,
            T + "test_a_trample_with_no_decision_source_lets_the_drop_stand",
            T + "test_the_question_pauses_after_the_dice_and_resumes_on_the_same_rolls",
            T
            + "test_a_turn_with_a_sequence_pauses_for_relentless_after_the_bites_dice"
            + "[shown]",
            T
            + "test_a_turn_with_a_sequence_pauses_for_relentless_after_the_bites_dice"
            + "[hidden]",
            T + "test_a_relentless_question_before_a_later_creature_move_"
            "refuses_before_dice",
            T + "test_the_new_counters_survive_a_reload_and_validate",
            F + "test_the_fall_asks_relentless_rage_after_its_die_"
            "and_applies_nothing_yet",
            F + "test_a_fall_that_leaves_hit_points_asks_nothing",
            F + "test_replayed_success_sets_twice_the_level_keeps_the_rage_"
            "and_lands_prone",
            F + "test_replayed_decline_drops_to_0_and_spends_no_use",
            F + "test_a_player_rolled_story_asks_for_the_save_die_next",
            F + "test_the_turn_asks_the_answer_advances_and_the_resume_applies_it",
            F + "test_declining_drops_to_0_ends_the_rage_and_audits_only_the_fall",
            F + "test_a_record_beside_the_fall_is_delivered_first_and_audited_once",
            F + "test_the_turn_without_a_sequence_service_fails_closed",
            P + "test_setup_records_a_real_barbarian_on_the_selected_c20[11]",
            P + "test_a_hidden_hit_asks_relentless_at_once_and_reveals_nothing_hidden"
            "[succeeded]",
            P + "test_a_hidden_hit_asks_relentless_at_once_and_reveals_nothing_hidden"
            "[failed]",
            P + "test_a_hidden_hit_asks_relentless_at_once_and_reveals_nothing_hidden"
            "[declined]",
            *(
                TR + f"test_a_trampling_charge_asks_relentless_after_its_dice[{r}-{v}]"
                for r in ("succeeded", "failed", "declined")
                for v in ("shown", "hidden")
            ),
        ],
    ),
    "glossary.short_rest/benefits": (
        "On C20 it also resets Relentless Rage's DC to 10.",
        [DC_RESET],
    ),
    "glossary.long_rest/benefits": (
        "On C20 it also resets Relentless Rage's DC to 10 and returns Persistent "
        "Rage's Initiative regain.",
        [DC_RESET, REGAIN_ONCE],
    ),
    "glossary.long_rest/interruptions": (
        "On C20 a credited interruption also resets Relentless Rage's DC; 10 "
        "fresh minutes after resuming credit nothing. Initiative over a running "
        "rest settles the earned credit first, then Persistent Rage's regain is "
        "offered only for uses still expended, and nothing when none are "
        "(Owner direction).",
        [CREDITED, *REST_ORDER],
    ),
}

#: Rows C20 newly types that its runtime executes, guarded from the
#: baseline's ``open`` (``{release}`` as above).
NEW: dict[str, tuple[str, list[str]]] = {
    FERAL: (
        "Executed on {release} (Barbarian 7): Advantage on the holder's "
        "Initiative rolls, rolled alone or starting an encounter, combined with "
        "other Advantage and Disadvantage by the ordinary rule (surprise "
        "cancels it). Refused before any die: an override on the feature.",
        [
            T + "test_feral_instinct_gives_advantage_on_initiative",
            T + "test_feral_instinct_is_cancelled_by_surprise_in_an_encounter",
            T + "test_feral_instinct_refuses_when_overridden_or_untyped",
            P + "test_feral_instinct_gives_initiative_advantage",
        ],
    ),
}
NEW_REASON = (
    "CRD Issue 15d (#231) C20: typed on the recorded, selected C20 and executed "
    "by the runtime where play reaches it, refused precisely before any die "
    "elsewhere (see note); linked proof runs on that release."
)

#: Reviewer gaps: a real case a note claims, or an Owner decision requires,
#: that no linked test proves. The script refuses while any entry remains.
#: The six gaps of 12 December 2026 (README.md) are each closed by node IDs
#: in ``ADDED``.
PENDING: dict[str, list[str]] = {}


def load_c19_rows() -> tuple[dict[str, tuple[str, list[str]]], str]:
    """C19's rows and the release label its notes name, read from the
    committed C19 script without running it."""
    spec = importlib.util.spec_from_file_location("c19_dispositions", C19_SCRIPT)
    assert spec and spec.loader  # noqa: S101 — a fixed, committed path
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.ROWS, module.C19


def release_label(header: Mapping[str, str]) -> str:
    """The recorded C20, in the form the C19 notes used."""
    sha = header["oracle_sha256"].removeprefix("sha256:")
    return (
        f"the recorded C20 (sha256 {sha[:8]}…, projection "
        f"{header['projection_uuid'][:8]}-…, schema 32; review-15d-m1/recording-c20/)"
    )


def release_problems(header: Mapping[str, object]) -> list[str]:
    return [
        f"header {k} is {header.get(k)!r}, expected {v!r}"
        for k, v in EXPECTED_HEADER.items()
        if header.get(k) != v
    ]


def fixture_files(tests: Iterable[str], root: Path = Path(".")) -> list[str]:
    """Linked test files that still read the in-memory fixture or simulate
    Feral Instinct. A missing file is left for the evidence run to report as
    absent."""
    files = {t.partition("::")[0] for t in tests}
    return sorted(
        f
        for f in files
        if (root / f).is_file()
        and any(m in (root / f).read_text(encoding="utf-8") for m in FIXTURE_MARKERS)
    )


def plan(
    c19_rows: Mapping[str, tuple[str, list[str]]], c19_label: str, label: str
) -> dict[str, tuple[str, list[str]]]:
    """Each C19 row's C20 note and linked tests."""
    unknown = (REWRITTEN.keys() | ADDED.keys() | PENDING.keys()) - c19_rows.keys()
    if unknown:
        raise SystemExit(f"refused: not a C19-guarded row: {sorted(unknown)}")
    out: dict[str, tuple[str, list[str]]] = {}
    for ident, (note, tests) in c19_rows.items():
        sentence, added = ADDED.get(ident, ("", []))
        if ident in REWRITTEN:
            note = REWRITTEN[ident].format(release=label)
        else:
            note = note.replace(c19_label, label)
        note = f"{note} {sentence}" if sentence else note
        if c19_label in note:
            raise SystemExit(f"refused: {ident}'s note still names C19")
        kept = set(tests) - C19_ONLY - SUPERSEDED_ONLY
        out[ident] = (note, sorted(kept | set(added)))
    return out


def main(baseline_ref: str = "origin/main") -> None:
    inventory = inv.load_inventory()
    header = inventory["header"]
    problems = release_problems(header)
    if problems:
        raise SystemExit(f"refused: {problems}")
    if any(PENDING.values()):
        raise SystemExit(f"refused: reviewer gaps open: {PENDING}")
    c19_rows, c19_label = load_c19_rows()
    label = release_label(header)
    rows_plan = plan(c19_rows, c19_label, label)
    new_plan = {i: (n.format(release=label), sorted(ts)) for i, (n, ts) in NEW.items()}
    tests = sorted(
        {t for _, ts in (*rows_plan.values(), *new_plan.values()) for t in ts}
    )
    fixtures = fixture_files(tests)
    if fixtures:
        raise SystemExit(f"refused: fixture evidence linked from {fixtures}")
    baseline = {r["id"]: r for r in inv.load_baseline(baseline_ref)["rows"]}
    rows = {r["id"]: r for r in inventory["rows"]}
    for ident in rows_plan:
        for where, row in (("baseline", baseline.get(ident)), ("here", rows[ident])):
            if (row or {}).get("disposition") != GUARDED:
                raise SystemExit(f"refused: {ident} is not {GUARDED} in the {where}")
    for ident in new_plan:
        if ident in c19_rows or baseline[ident]["disposition"] != "open":
            raise SystemExit(f"refused: {ident} is not open in the baseline")
        if rows[ident]["disposition"] not in ("open", GUARDED):
            raise SystemExit(f"refused: {ident} is {rows[ident]['disposition']}")
    evidence = inv.run_evidence(tests)
    failed = {t: o.value for t, o in evidence.items() if o is not inv.Evidence.PASSED}
    print("linked tests", len(tests), "not passed", failed)
    if failed:
        raise SystemExit("refused: a linked test did not pass")
    for ident in new_plan:
        rows[ident]["disposition"] = GUARDED
        rows[ident]["transition"] = {
            "from": "open",
            "to": GUARDED,
            "reason": NEW_REASON,
        }
    for ident, (note, linked) in sorted((rows_plan | new_plan).items()):
        row = rows[ident]
        row["note"] = note
        row["proof"] = {
            **{k: header[k] for k in BINDING},
            "digest": row["digest"],
            "tests": linked,
        }
        print("moved", ident, len(linked))
    inv.INVENTORY_PATH.write_text(
        inv.serialize_inventory(inventory), encoding="utf-8", newline="\n"
    )


if __name__ == "__main__":
    main(*sys.argv[1:2])
