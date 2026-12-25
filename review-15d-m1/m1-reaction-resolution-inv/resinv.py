"""Reviewed data for the C27 Reaction-resolution refresh (CRD Issue 15d,
#231). Data only; ``refresh.py`` applies it and refuses on drift.

``BASE`` (``87864fde``, the #262 merge) holds the m1-choice-inv batch
(``../m1-choice-inv/choiceinv.py``): every sentence replaced here is taken
from that module by import, not by copy. The release stays C27; only the
adapter and manifest versions, one exclusion line and two unproved rows'
certificate inputs move. Nothing closes and no disposition moves: what
executes is said as executed, what stays held is said as held, and every
row keeps its ``Open`` residual. A pinned test file that changes again
blocks every write until it is re-read and re-pinned.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any


def _load(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader  # noqa: S101 - a fixed, committed path
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


#: m1-choice-inv's data: what ``BASE`` holds.
cd = _load(
    "m1_choice_inv_data_prev",
    Path(__file__).resolve().parents[1] / "m1-choice-inv" / "choiceinv.py",
)
rd = cd.rd  # m1-reactinv's data (its ``prev`` is m1-evidence's)

BASE = "87864fde"
#: The only header moves accepted (``capability.MANIFEST_VERSION`` /
#: ``ADAPTER_VERSION``), verified against the regenerated membership.
HEADER_CHANGE = {
    "adapter_version": ("15b-d20-29", "15b-d20-30"),
    "manifest_version": ("15b-manifest-21", "15b-manifest-22"),
}
#: ``capability.EXCLUSIONS``' Reactions line: ``BASE``'s, then as
#: regenerated.
EXCLUSION_CHANGE = (
    cd.EXCLUSION_CHANGE[1],
    "Reactions other than Opportunity Attacks and the Sojourner's Ready on a "
    "GameMaster creature's move (a GameMaster creature's Ready, readied spells, "
    "movement and other responses, spell Reactions, feature Reactions other "
    "than Berserker Retaliation and Slow Fall, and creature Reactions other "
    "than Parry chosen by the GameMaster against a melee attack roll that "
    "hits, Burst of Ingenuity on a check, a contest, an Initiative roll at a "
    "start or join or a creature's save effect, each holder in range asked in "
    "turn, and a Marilith's Reactive, each where the bound release types it; "
    "Slow Fall where the Turn's other records take the mover's Reaction; "
    "Burst of Ingenuity on the initiative operation's roll, a first-aid "
    "check, a death save or a fall's save; Burst of Ingenuity chosen by the "
    "GameMaster in a Turn whose move triggers a Reaction), and acting after "
    "an interrupted move in the same Turn",
)
#: No digest moves: the release is unchanged.
GENERATED_MOVED: dict[str, tuple[str, str]] = {}
_CONTEST = "contest (requires supplement ffcb9a48-901a-5fe7-9e80-9054b05a9097)"
#: Unproved rows whose certificate inputs gain the three new answering
#: operations (``_REACTION_ANSWER`` governed by ``_ANSWERING_OPERATIONS``).
INPUTS_GAINED: dict[str, tuple[str, ...]] = {
    "play.actions/reaction_timing": (_CONTEST, "join_encounter", "start_encounter"),
    "glossary.ready/readied_reaction": (
        _CONTEST,
        "join_encounter",
        "start_encounter",
    ),
}

ADAPTER = HEADER_CHANGE["adapter_version"][1]
SINCE = f"Since the C27 Reaction resolution, adapter {ADAPTER}: "
PARTIAL = f"Partial on the C27 Reaction resolution, adapter {ADAPTER}: "
_M4 = rd._M4  # noqa: SLF001

BU, GR, RC, DR = rd.BU, cd.GR, cd.RC, cd.DR
EV, OO, CT, QB = cd.EV, cd.OO, cd.CT, cd.QB
BC = "tests/pipeline/rpg/test_burst_contests.py::"
IB = "tests/pipeline/rpg/test_initiative_burst.py::"
IT = "tests/pipeline/orchestrator/test_initiative_burst_turn.py::"
MP = "tests/pipeline/rpg/test_m1_reaction_prompt.py::"
PW = "tests/pipeline/orchestrator/test_parry_window_turns.py::"
RF = "tests/pipeline/orchestrator/test_relentless_fall_turn.py::"
_each = cd._each  # noqa: SLF001

# --- prompt v52 -------------------------------------------------------------
_V51, _V52 = "(decide_reaction, prompt v51", "(decide_reaction, prompt v52"
PROMPT_V52 = (
    *(
        MP + t
        for t in (
            "test_prompt_v52_names_every_operation_with_several_rollers",
            "test_prompt_v52_states_several_answers_on_one_roll",
            "test_the_tool_offers_a_top_level_reaction_coverage",
            "test_a_contest_reads_per_roller_range_and_refuses_one_naming",
            "test_reaction_coverage_on_an_operation_that_does_not_read_it_is_refused",
        )
    ),
    *_each(
        MP,
        "test_an_encounter_entry_reads_range_per_initiative_roller",
        ("start", "join"),
    ),
)

# --- Parry x7: the turn-boundary windows ------------------------------------
_WINDOW = (
    f"{PARTIAL}a holder's Reaction is one per window (SRD 5.2.1: none "
    "again until the start of its next turn): a Parry after a turn start "
    "earlier in the same delivery is asked where a decision can be, no "
    "longer held; a take stays spent across another combatant's turn start, "
    "so a later hit on it lands unasked, while a decline keeps it and it is "
    "asked again; a typed per-turn holder (the Marilith) that parried is "
    "asked again on the next turn of combat, and a take folded in the run "
    "keeps its Ready only under Reactive; a later run (a replay or a "
    "delivery checkpoint's read) keeps the earlier take and the window. "
    "Witnessed for the Knight and the Marilith, delivered and in the run; "
    "the other holders share the seam."
)
_OPEN_PARRY = (
    "Open (#231 M1): where no decision can be asked (no action-resolution "
    "sequence, or a dice source that cannot ask) the Parry keeps its hold, "
    "before any die where that is known and otherwise after the d20 with no "
    "damage die; a Parry in a Turn whose move is interrupted is unreachable "
    "in play (every such attack targets the mover, a character), its hold "
    "before any die kept as the backstop; whether it holds a weapon is the "
    "GameMaster's attestation on the question (no in-hand state is recorded)"
)
PWU = "tests/pipeline/rpg/test_m1_parry_windows.py::"
#: Every Parry holder: the shared seam (the GameMaster preflight binds after
#: a turn start) and the prompt contract (v52 keeps v51's decision).
PARRY_WINDOW_EVERY = (
    GR + "test_a_parry_after_a_turn_start_binds",
    DR + "test_prompt_v52_keeps_the_v51_decision_contract",
)
PARRY_WINDOW_KNIGHT = (
    *_each(
        PW,
        "test_one_parry_per_window_across_another_combatants_turn_start",
        ("take", "decline"),
    ),
    PWU + "test_a_knight_that_declined_is_asked_again",
    PWU + "test_a_knight_that_parried_has_no_reaction_on_another_s_turn",
    *_each(
        PWU,
        "test_a_later_run_keeps_the_club_take_and_the_window",
        ("monsters.knight.knight-replay", "monsters.knight.knight-checkpoint"),
    ),
)
_RENEWS = "test_a_turn_start_renews_in_the_run_exactly_where_the_commit_would"
PARRY_WINDOW_KNIGHT += _each(
    PWU,
    _RENEWS,
    tuple(f"{w}-monsters.knight.knight" for w in ("own-turn", "another-s-turn")),
)
PARRY_WINDOW_MARILITH = (
    PWU + "test_a_marilith_that_parried_is_asked_again_on_the_next_turn_of_combat",
    PW + "test_a_marilith_parries_again_on_the_next_turn_of_combat",
    *_each(
        PWU,
        "test_a_later_run_keeps_the_club_take_and_the_window",
        ("monsters.marilith.marilith-replay", "monsters.marilith.marilith-checkpoint"),
    ),
    *_each(
        PWU,
        "test_a_take_folded_in_the_run_keeps_a_ready_only_under_reactive",
        ("reactive", "ordinary"),
    ),
    *_each(
        PWU,
        _RENEWS,
        tuple(
            f"{w}-monsters.marilith.marilith" for w in ("own-turn", "another-s-turn")
        ),
    ),
)

# --- Burst of Ingenuity: several holders, contests, Initiative ---------------
_BURST = (
    f"{PARTIAL}this stat block's Burst of Ingenuity (+2 to a check or save of "
    "its own or another creature's within 30 feet, its 2/Day, typed by C27 "
    "creature_roll_bonus_reaction beside its creature_entry_usage, certified) "
    "executes where a decision can be asked, each d20 rolled once and then "
    "each holder's controller asked: a check (fixed DC, difficulty or tool), "
    "a contest's check (the resolution read from the answered total, kept on "
    "replay; a historic proposal dump reads with no top-level coverage), an "
    "Initiative roll at a combat start or on joining (a newcomer "
    "too; a player-rolled Initiative is delivered, then the GameMaster's "
    "question; a newcomer's take without its fold into the order fails the "
    "Turn closed), and a creature's save effect. Its own "
    "roll needs no range; another roller's is the GameMaster's statement: "
    "one roller with the sphinx named in auras_in_range, or, where an "
    "operation has several rollers (a save effect's targets, a contest's "
    "sides, an Initiative order), per roller (reaction_coverage: the holder "
    "with exactly the other rollers within 30 feet, never its own roll, never "
    "also in auras_in_range; top-level on a contest or an entry, refused on "
    "an operation that does not read it); a range named once in "
    "auras_in_range for several rollers is refused before any die as "
    "ambiguous (invalid_selection, pointing to reaction_coverage), as is a "
    "malformed coverage, naming no holder; an unstated range beside another "
    "roller is asked before any die (missing_state) and writes nothing, and "
    "a range stated empty asks no holder. "
    "Several holders may answer one roll (SRD 5.2.1 has no same-name rule "
    "for creature traits, so each take adds its own 2): every holder in range "
    "is asked on its own, once per roll it covers, in a fixed replayable "
    "order (the GameMaster's by id, then the Sojourner's; the GameMaster's "
    "question states the total with any earlier take, the Sojourner's only "
    "faces and label); a holder's take spends its use, and its Reaction "
    "where an encounter tracks Reactions (a bystander outside the order "
    "spends only its use), and ends its questions until its own turn "
    "starts again in the same Turn, which renews its Reaction while a use is left "
    "(another creature's turn start does not); a decline leaves it askable "
    "on its next covered roll; two takes on one roll add 4 and are each "
    "stated on the audit row against the same die. If any holder bearing "
    "on an operation cannot be executed precisely (unrecorded uses, an "
    "override), the whole operation keeps its hold before any die, no "
    "holder silently left out and none asked. On Initiative the take "
    "is in the total the order reads (a tie it makes follows the "
    "GameMaster's tie order; a shared roll is answered once for every member "
    "of its group, through any member; a surprised sphinx still answers its "
    "Disadvantaged roll; an arrival is placed by its answered total); a "
    "GameMaster sphinx is asked on a hidden start, a Sojourner's familiar "
    "never on a hidden roll; a take on a start leaves the sphinx beginning "
    "the fight with its Reaction spent until its own turn; on a newcomer's "
    "entry beside a player-rolled Initiative (the newcomer answering the "
    "Fighter's roll, or the stored sphinx the newcomer's backend roll), the "
    "question survives a reload, stays private and is asked by the "
    "delivering Turn, the newcomer created once with its answered use, and "
    "the Writer's Initiative line states the stored totals, the +2 "
    "unexplained, naming no sphinx. Questions are bounded by the rolls drawn times the "
    "most GameMaster holders bound on one operation (two sphinxes on six "
    "savers ask twelve), counting holders of a question already asked; a "
    "question already answered, or more than that bound, fails closed before "
    "the provider. The GameMaster's sphinx is asked in the same adjudication "
    "(decide_reaction, prompt v52; usage summed into the pass), or, after a "
    "Sojourner pause, by the delivery Turn that resumes it (the answer "
    "committed before narration, never asked again on retry; a failed "
    "question commits nothing; a sphinx changed after the die refuses before "
    "the question; a die the answer leads to is delivered as a checkpoint); "
    "a GameMaster's and a familiar's take on one die are delivered together "
    "through a pause. A Sojourner's own familiar in its form (Pact of the "
    "Chain) pauses a shown roll for the player's take or decline, faces and "
    "label only (never the DC, a total, another saver or another holder's "
    "answer), kept across reload, a stale revision refused, resolved on "
    "resume with no second die; a hidden roll never asks and keeps the use. "
    "Roll evidence proves the player's own take publicly and keeps every "
    "GameMaster take hidden and uncounted (beside the player's, only theirs "
    "shows; a decline beside a take counts only the take; several takes, or "
    "a take on Initiative, that the record does not prove prove nothing). "
    "Spent uses, a dead or Incapacitated sphinx, or an attack ask nothing; "
    "eligibility is judged again on the state each die is rolled in, so a "
    "sphinx Stunned until its own turn starts is asked only after that "
    "start, and one whose Stun outlasts the Turn is never asked. "
    "Still held, by name before any die: the initiative operation's roll, a "
    "first-aid check (Stabilize), a death save, a fall's save (Relentless "
    "Rage's, scanned before its question or a reroll's that could reach "
    "it), and a GameMaster sphinx's choice in a Turn whose move triggers a "
    "Reaction; where no decision can be asked (no "
    "action-resolution sequence), the M1 hold stands: a check, save or "
    "Initiative it is named or stated per roller in range of, or its own, "
    "refuses before any die naming it, stated empty it rolls, and a "
    "delivered check is refused, then delivered once restated or once the "
    "sphinx is spent; the GameMaster alone sees its scene marker. Open "
    "(#231 M1): those holds; the stated range is not measured against the "
    "map; no production route gives a Sojourner a familiar (summoning is "
    "under general spell execution, M3), so the familiar's route is "
    f"witnessed from stored state only; {_M4}"
)
BURST_SEVERAL = (
    *_each(
        BU,
        "test_two_sphinxes_answer_one_check_in_turn_and_their_bonuses_add",
        ("script0", "script1", "script2"),
    ),
    BU + "test_two_holders_per_roller_each_answer_their_own_rollers",
    BU + "test_one_holder_that_cannot_execute_keeps_the_hold_for_all",
    QB + "test_two_holders_double_the_budget_per_roll",
    QB + "test_the_budget_counts_every_holder_answered_for",
    GR + "test_a_gamemaster_and_a_sojourner_holder_answer_one_die_through_a_pause",
    CT + "test_a_gamemasters_and_the_familiars_takes_on_one_die_deliver_and_conceal",
    EV + "test_two_gamemaster_takes_on_one_die_are_intended_and_never_counted",
    EV + "test_the_sojourners_take_beside_a_gamemasters_shows_only_their_own",
    *_each(
        EV,
        "test_a_decline_beside_a_take_counts_only_the_take",
        (
            "earlier0-sojourner-public-16-2",
            "earlier1-gamemaster-intended_hidden-14-0",
        ),
    ),
    *_each(
        EV,
        "test_several_takes_the_record_does_not_prove_prove_nothing",
        ("change0", "change1"),
    ),
    OO + "test_the_familiars_take_beside_a_gamemasters_is_hidden_never_counted",
    *_each(
        cd.GT,
        "test_two_gamemaster_sphinxes_are_asked_by_the_delivery_turn",
        ("script0", "script1"),
    ),
)
BURST_CONTESTS = (
    *_each(
        BC,
        "test_a_sphinx_near_the_resister_answers_its_contest_check",
        ("take", "decline"),
    ),
    BC + "test_a_contest_range_named_once_is_ambiguous_and_unstated_is_asked",
    BC + "test_reaction_coverage_on_an_operation_that_does_not_read_it_refuses",
    BC + "test_a_replayed_contest_keeps_the_resolution_on_its_answer",
    BC + "test_a_historic_proposal_dump_reads_with_no_top_level_coverage",
)
BURST_INITIATIVE = (
    BU + "test_initiative_range_is_stated_per_roller_before_any_die",
    *_each(
        IB,
        "test_the_sphinxs_own_initiative_is_decided_and_the_order_reads_it",
        ("take", "decline"),
    ),
    *_each(
        IB, "test_a_tie_the_bonus_makes_follows_the_tie_order", ("sphinx", "fighter")
    ),
    IB + "test_a_surprised_sphinx_still_answers_its_disadvantaged_roll",
    *_each(
        IB,
        "test_each_covered_roll_is_asked_in_turn_until_the_take",
        ("answers0-0", "answers1-1", "answers2-None"),
    ),
    *(
        IB + t
        for t in (
            "test_a_shared_roll_is_answered_for_every_member_through_any_member",
            "test_a_sphinx_sharing_a_roll_answers_it_as_its_own",
            "test_a_gamemaster_sphinx_is_asked_on_a_hidden_start",
            "test_the_sojourners_familiar_asks_on_a_shown_roll_and_never_on_a_hidden_one",
            "test_an_arriving_sphinx_is_ranked_on_its_answered_total",
            "test_a_sphinx_whose_reaction_is_spent_in_the_fight_is_not_able",
        )
    ),
    *_each(
        IT,
        "test_a_delivered_start_reads_the_gamemasters_burst_on_the_sphinxs_initiative",
        ("take-1", "decline-0"),
    ),
    IT + "test_an_unstated_range_beside_another_roller_is_asked_and_writes_nothing",
    *_each(
        IT,
        "test_a_sphinx_joining_at_a_rounds_start_is_ranked_on_its_answered_total",
        ("take-creature", "decline-character"),
    ),
    *_each(
        EV,
        "test_a_take_on_initiative_proves_nothing_from_the_encounter_record",
        ("gamemaster", "sojourner"),
    ),
    *_each(
        IT,
        "test_a_player_rolled_initiative_then_the_gamemasters_burst_is_delivered",
        ("take-1", "decline-0"),
    ),
    IT + "test_without_the_fold_a_newcomers_take_fails_the_turn",
    *_each(
        IB,
        "test_a_bystander_covering_one_member_answers_the_groups_roll_in_play",
        ("take", "decline"),
    ),
    IB + "test_two_sphinxes_sharing_a_roll_each_answer_it_in_play",
    *_each(
        MP,
        "test_an_encounter_start_is_answered_as_the_contract_states",
        ("covered", "excluded", "unstated"),
    ),
)
NEWCOMER = _each(
    IT,
    "test_a_newcomer_sphinx_takes_burst_on_its_own_entry_initiative",
    ("take-1", "decline-0"),
)
NEWCOMER_RESUME = _each(
    "tests/pipeline/orchestrator/test_newcomer_burst_resume.py::",
    "test_a_newcomer_sphinxs_burst_on_player_rolled_initiative_survives_a_reload",
    ("take-newcomer", "take-stored", "decline-newcomer", "decline-stored"),
)
#: Its own later turn start within the Turn renews its Reaction.
BURST_RENEWAL = (
    *_each(
        BU,
        "test_a_holders_own_later_turn_renews_its_reaction_within_the_turn",
        ("take", "decline"),
    ),
    BU + "test_a_renewed_holder_with_no_use_left_is_not_asked_again",
    BU + "test_without_its_own_turn_start_a_spent_holder_is_not_asked_again",
    cd.GT + "test_the_sphinxs_own_turn_start_renews_burst_within_a_delivered_turn",
)
_EL = "tests/pipeline/rpg/test_burst_eligibility.py::"
#: Eligibility re-judged per die (a Stun lapsing, or not, within the Turn).
BURST_ELIGIBILITY = (
    _EL + "test_a_stunned_sphinx_is_asked_only_after_its_stun_really_lapses",
    *_each(
        _EL,
        "test_a_stun_that_survives_an_unrelated_edge_is_never_asked",
        ("answers0", "answers1"),
    ),
)

# --- the sphinx's profile row: its own Initiative ---------------------------
_PROFILE_WAS = rd.APPENDS["monsters.sphinxes.sphinx_of_wonder"]
_PROFILE_NOW = (
    f"{SINCE}in the adjudication service its own Initiative at combat start, "
    "on joining a fight or as a newcomer is rolled once and then its Burst "
    "of Ingenuity is asked (a use and its Reaction left): a take adds 2 to "
    "the total the order reads, a decline leaves it as rolled, and a take "
    "on a start leaves it beginning the fight with its Reaction spent until "
    "its own turn (its Reactions row); where no decision can be asked (no "
    "action-resolution sequence), beside another roller its range is asked "
    "first, and once stated it still refuses before any die while it can answer; the "
    "adapter-level roll above is unchanged."
)
PROFILE_INITIATIVE = (
    *_each(
        IB,
        "test_the_sphinxs_own_initiative_is_decided_and_the_order_reads_it",
        ("take", "decline"),
    ),
    IB + "test_an_arriving_sphinx_is_ranked_on_its_answered_total",
    IB + "test_a_sphinx_whose_reaction_is_spent_in_the_fight_is_not_able",
    *_each(
        IT,
        "test_a_delivered_start_reads_the_gamemasters_burst_on_the_sphinxs_initiative",
        ("take-1", "decline-0"),
    ),
    *NEWCOMER,
)

# --- Relentless Rage: the fall's reroll backstop ----------------------------
_RELENTLESS = (
    f"{SINCE}where the fall's die cannot itself bring the save but a Heroic "
    "Inspiration reroll of it can, the aura and Burst scan runs before the "
    "reroll's question (the resumed save has no scan of its own), and a "
    "holder bearing on the save refuses the fall there; with no reroll, a "
    "die that leaves Hit Points scans nothing. Delivered: a Sphinx of "
    "Wonder able 5 feet away fails the Turn closed before any "
    "reroll die, nothing written and the summary naming no holder; one 35 "
    "feet away lets the reroll, the Relentless question and the save play "
    "once each through the delivered and resumed Turns, scanned once, a "
    "replayed reroll answer refused."
)
FALL_REROLL = (
    RF + "test_a_reroll_that_could_reach_the_save_is_scanned_before_its_question",
    *_each(
        "tests/pipeline/orchestrator/test_fall_reroll_burst_turn.py::",
        "test_a_reroll_that_could_reach_relentless_rage_reads_the_sphinx_first",
        ("able-5ft", "far-35ft"),
    ),
)

# --- assembled ----------------------------------------------------------------
_PARRY_IDS = tuple(f"monsters.{h}/reactions" for h in cd._PARRY_ROWS)  # noqa: SLF001
RESTATE: dict[str, list[tuple[str, str]]] = {
    ident: [(_V51, _V52), (cd._OPEN_PARRY, f"{_WINDOW} {_OPEN_PARRY}")]  # noqa: SLF001
    for ident in _PARRY_IDS
}
RESTATE |= {
    "monsters.sphinxes.sphinx_of_wonder/reactions": [
        (cd._BURST, _BURST)  # noqa: SLF001
    ],
    "monsters.sphinxes.sphinx_of_wonder": [(_PROFILE_WAS, _PROFILE_NOW)],
}
APPENDS: dict[str, str] = {
    "classes.barbarian.relentless_rage/relentless_rage": _RELENTLESS,
}
ADDED: dict[str, tuple[str, ...]] = {
    **{ident: PARRY_WINDOW_EVERY for ident in _PARRY_IDS},
    "monsters.knight.knight/reactions": PARRY_WINDOW_EVERY + PARRY_WINDOW_KNIGHT,
    "monsters.marilith.marilith/reactions": PARRY_WINDOW_EVERY + PARRY_WINDOW_MARILITH,
    "monsters.sphinxes.sphinx_of_wonder/reactions": BURST_SEVERAL
    + BURST_CONTESTS
    + BURST_INITIATIVE
    + NEWCOMER
    + NEWCOMER_RESUME
    + BURST_RENEWAL
    + BURST_ELIGIBILITY
    + PROMPT_V52
    + FALL_REROLL[1:]
    + (DR + "test_prompt_v52_keeps_the_v51_decision_contract",),
    "monsters.sphinxes.sphinx_of_wonder": PROFILE_INITIATIVE,
    "classes.barbarian.relentless_rage/relentless_rage": FALL_REROLL,
}
#: Base-linked IDs that no longer collect, and why (each row keeps a
#: witness; the replacements are in ADDED).
RETIRED: dict[str, str] = {
    BU
    + "test_unsupported_shapes_stay_held_with_per_roller_range": (
        "two holders now execute: test_two_holders_per_roller_..., and the "
        "unrecorded hold is test_one_holder_that_cannot_execute_..."
    ),
    BU
    + "test_initiative_keeps_its_hold_with_sequences": (
        "Initiative now executes: test_initiative_burst.py and "
        "test_initiative_range_is_stated_per_roller_before_any_die"
    ),
    DR
    + "test_prompt_v51_states_the_contract": (
        "renamed test_prompt_v52_keeps_the_v51_decision_contract (prompt v52)"
    ),
    GR
    + "test_a_parry_after_a_renewing_turn_start_holds_before_any_die": (
        "the hold is lifted: test_a_parry_after_a_turn_start_binds"
    ),
}
LINK: dict[str, tuple[str, tuple[str, ...]]] = {}
#: Sentences or witnesses not yet settled by their lane; each blocks every
#: write (``refresh.py`` reports them pending) until removed here.
DRAFTS: tuple[str, ...] = ()

# --- AC1 ------------------------------------------------------------------
AC1_LINK: dict[str, tuple[str, ...]] = {}
AC1_UNLINKED: dict[str, str] = {}
#: ``BASE``'s controls (m1-choice-inv's) plus the comparison's new ones, as
#: collected (each test's body reads only ``burst_of_ingenuity``).
AC1_CONTROLS: dict[str, tuple[str, ...]] = {
    **cd.AC1_CONTROLS,
    **{
        f"test_a_burst_refusal_rolls_no_die[{i}]": ("burst_of_ingenuity",)
        for i in (1, 9, 11, 14, 27, 30, 31)
    },
    "test_a_total_that_ignores_the_take_is_reported": ("burst_of_ingenuity",),
    "test_narrowing_the_answerable_operations_restores_the_holds": (
        "burst_of_ingenuity",
    ),
}
#: The catalogue rows that must move: Burst now executes on contests and
#: Initiative and several holders answer one roll (its finding cites a
#: retired test); Parry's turn-start hold is lifted.
AC1_EXPECT_MOVED = ("burst_of_ingenuity", "creature_attack_reaction")

# --- detection ------------------------------------------------------------
#: Linked test files changed against BASE: sha256 of the reviewed content,
#: and how far each was read. A file absent here is pending.
_O, _R = "tests/pipeline/orchestrator/", "tests/pipeline/rpg/"
_FULL, _DIFF = "read in full", "whole diff against BASE read"
REVIEWED: dict[str, tuple[str, str]] = {
    _O
    + "test_fall_reroll_burst_turn.py": (
        "4c784939d0fd1bd724e73cafb1dc283f5a0c505406cd024f2dfae03dba59ba64",
        _FULL,
    ),
    _O
    + "test_gamemaster_resume_turn.py": (
        "547312e6052aab6aa489abe42d1e1a00523742ff8a6e8bdc3816cb3314e361da",
        _DIFF,
    ),
    _O
    + "test_newcomer_burst_resume.py": (
        "d60b26148688cd1f574e6be3a4b16af7055a4a1034d9749996d36da75657169c",
        _FULL,
    ),
    _R
    + "test_burst_eligibility.py": (
        "917eb7b66d5d081f54d3e9359cae912f090a4f1748d8d41b9abbd9e965de13c8",
        _FULL,
    ),
    _O
    + "test_initiative_burst_turn.py": (
        "95224719a5276f72d6f74d3548b85ab53efacae5c8d10a30c2257c0688cc1580",
        _FULL,
    ),
    _O
    + "test_parry_window_turns.py": (
        "be357dd082757553269681710ed2777109fccd89579ca91ca9f7755648ecd35c",
        _FULL,
    ),
    _O
    + "test_reaction_choice_turns.py": (
        "dfabae14b48a08d36804d36a5f284dc05c8ebcd13617fc4ab1cb9e76649ddb93",
        _DIFF,
    ),
    _O
    + "test_relentless_fall_turn.py": (
        "c92f40268f79cfe72c4d1c03c5d3eec3da8ede83c1f7856d19ca9082ae9d24e6",
        _DIFF,
    ),
    _R
    + "test_ac1_contributor_comparison.py": (
        "8e6061a1b22811253796bf400c336f0bd24550087e61d4849aa2188dc67dc100",
        _DIFF + " (every change is Burst's: its routes and controls)",
    ),
    _R
    + "test_burst_contests.py": (
        "26a409119b336bd9c39c14c572e292af9f146f7e3fbcc50be44c1b77d42d55f2",
        _FULL,
    ),
    _R
    + "test_burst_of_ingenuity.py": (
        "0f1410ecab8e10ebd56689259bbbf379c5dfcab3740e1bdfa4caa80776fe3b04",
        _DIFF,
    ),
    _R
    + "test_decide_reaction.py": (
        "9eb5f5e28da6b9442de48ff30f84c5e41a6b4fa8fc18a7fd00a2585f5f13ed39",
        _DIFF,
    ),
    _R
    + "test_gamemaster_resume.py": (
        "24e5c443fd09f45fef8a99bc8a88a39553c6960672809e5917507ae3c09983d1",
        _DIFF,
    ),
    _R
    + "test_initiative_burst.py": (
        "af3a525d09566ebe3c21892d5958f5d9612ac990eb659f3255217575c8a93c2b",
        _FULL,
    ),
    _R
    + "test_m1_gm_contract.py": (
        "fe2685f2df261af30447da1dbfaf7edabb8ca36fede1441b4fd71051c2935bcb",
        _DIFF,
    ),
    _R
    + "test_m1_parry_windows.py": (
        "520072784b71a2704647cc1120352220cb0abb798fbff6cf4a9f11025652b860",
        _FULL,
    ),
    _R
    + "test_m1_reaction_prompt.py": (
        "d5a7fc04694e9fbb5743a4413556b733bb276ba33af5d43f805bf98f04b1efb1",
        _FULL,
    ),
    _R
    + "test_ooc_outcomes.py": (
        "f0bbe1d6949629dc69e45882a78f1f624fcba0d48b641e3156afd14071e63ede",
        _DIFF,
    ),
    _R
    + "test_reaction_choices.py": (
        "9056a66286ee8f3de095a3988b47c965d33797a3a9f25823a2dc1e0cff1da4df",
        _DIFF,
    ),
    _R
    + "test_reaction_question_budget.py": (
        "b67fe1e6c179a0801a32a3ffc7b76faea321e172c14e44a6022059df3039dc9a",
        _DIFF,
    ),
    _R
    + "test_roll_evidence.py": (
        "ce739af16a3bee03996fc65a90766a9d1668c3b9dd06782d4b01488376783b85",
        _DIFF,
    ),
    "tests/pipeline/orchestrator/test_order_bonus_turn.py": (
        "c8bff97ab43e9faa7a452be1e7818e12222537b7a67b533c0c4802645b398b2a",
        "adapter pin -29 -> -30 only (whole diff read)",
    ),
    "tests/pipeline/rpg/test_bounded_checks.py": (
        "cdc926cf289440d8482d46dbbe12313431264b6f61a328cadae5508910988168",
        "certificate pins -30 / manifest -22 only (whole diff read)",
    ),
}
#: The AC1 catalogue the notes rest on; ``None`` while it is unsettled.
AC1_CATALOGUE_SHA: str | None = (
    "2695024083e9c5647b64b580bb5d2862006c444caced60302e990dce9a8d0f03"
)
#: New test files (untracked, or staged new in the shared index) no row
#: links, and why.
UNLINKED_FILES: dict[str, str] = {}
#: Collected nodes in new files, or new test functions in changed linked
#: files, that no row links, and why.
UNLINKED_NODES: dict[str, str] = {}
