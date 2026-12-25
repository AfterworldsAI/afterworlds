"""Reviewed data for the C27 Reaction-choices refresh (CRD Issue 15d, #231).
Data only; ``refresh.py`` applies it and refuses on drift.

``BASE`` (``08ffd5e7``, #261) holds the m1-reactinv batch
(``../m1-reactinv/reactinv.py``): the restatements below replace its
sentences by import, not by copy. Claims were written on 24-25 December 2026
against the test files pinned in ``REVIEWED`` (each states how far it was
read) and ADR-015b 15b-52 (proposed, awaiting Owner acceptance); a pinned
file that changes again blocks every write until re-read and re-pinned.
Nothing closes and no disposition moves: what executes is said as executed,
what stays held is said as held, and every row keeps its ``Open`` residual.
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


rd = _load(
    "m1_reactinv_data_prev",
    Path(__file__).resolve().parents[1] / "m1-reactinv" / "reactinv.py",
)

BASE = "08ffd5e7"
#: The recorded C27 oracle and the certificate versions in the working tree:
#: the only header moves accepted, verified against the regenerated
#: membership on 25 Dec 2026.
HEADER_CHANGE = {
    "adapter_version": ("15b-d20-28", "15b-d20-29"),
    "manifest_version": ("15b-manifest-20", "15b-manifest-21"),
    "oracle_file": (
        "srd-5-2-1-corpus-8781d4e0-a3b-c26.json",
        "srd-5-2-1-corpus-8781d4e0-a3b-c27.json",
    ),
    "oracle_sha256": (
        "sha256:66910f563dbc423b900bdddcb0f24eb53d38daca5bb94d9b7f8d59ed61829440",
        "sha256:919da727a285b704fd216b4f9b7795d7364a26fb6f370e1c7ab3ca89628f392b",
    ),
    "projection_uuid": (
        "e2a302e9-ace9-542f-93cb-ba29ed6a16ca",
        "25e1654b-2db5-5d8a-b340-f0a060407f29",
    ),
    "representation_schema": (
        "5d-representation-schema-38",
        "5d-representation-schema-39",
    ),
}
#: ``capability.EXCLUSIONS``' Reactions line, as regenerated.
EXCLUSION_CHANGE = (
    "Reactions other than Opportunity Attacks and the Sojourner's Ready on a "
    "GameMaster creature's move (a GameMaster creature's Ready, readied spells, "
    "movement and other responses, spell Reactions and feature Reactions other "
    "than Berserker Retaliation and Slow Fall; Slow Fall where the Turn's other "
    "records take the mover's Reaction), and acting after an interrupted move "
    "in the same Turn",
    "Reactions other than Opportunity Attacks and the Sojourner's Ready on a "
    "GameMaster creature's move (a GameMaster creature's Ready, readied spells, "
    "movement and other responses, spell Reactions, feature Reactions other "
    "than Berserker Retaliation and Slow Fall, and creature Reactions other "
    "than Parry chosen by the GameMaster against a melee attack roll that "
    "hits, Burst of Ingenuity on a check or a creature's save effect only it "
    "can answer, and a Marilith's Reactive, each where the bound release types "
    "it; Slow Fall where the Turn's other records take the mover's Reaction; "
    "Burst of Ingenuity on Initiative, a contest or a fall's save; a "
    "GameMaster creature's choice in a Turn whose move triggers a Reaction), "
    "and acting after an interrupted move in the same Turn",
)
#: Rows whose generated fields moved (C27 typed nine facts on eight
#: templates; the ninth, the sphinx's, joins its usage): (BASE, C27) digest.
GENERATED_MOVED: dict[str, tuple[str, str]] = {
    "monsters.bandits.bandit_captain/reactions": (
        "sha256:880759d32504d516f7757d6e9a261448a0cf7ae047e0959c23d9c59202d47d7c",
        "sha256:ce0558e79a2d3a5f3047ee6f0c4be0d966684ac50dd9e091d5d624fe0ea13a80",
    ),
    "monsters.erinyes.erinyes/reactions": (
        "sha256:5f727f87e400623212963e975f195fcb131c8fbdb328845dfcefae300627d4ab",
        "sha256:cc5abd51c369713ae14cbe531faec3c2acf1a6ef51c28b1945fcf1033a4c0d61",
    ),
    "monsters.gladiator.gladiator/reactions": (
        "sha256:9355ff2c2c172436661b2e8ea85dbf1a3d00d8af3f9989812251be657cb88c93",
        "sha256:4c2a992ed88c7eaae07f65cb3a05621ae8486cd6b2d8b2b5e09e7ed2f1a98f22",
    ),
    "monsters.knight.knight/reactions": (
        "sha256:9aa286ffbf9f58da7e5946575f0aa0446f7e3d04eebfa11856790453bc4e00ec",
        "sha256:cb30ab1fc145eed69b773cbf2d7de11067d698179ea9d6e2634fecc20b00fd92",
    ),
    "monsters.marilith.marilith/reactions": (
        "sha256:e187e85c54beb9b470bb4ca6c103b7a7ab04f92d36ad819220f8b853b471e617",
        "sha256:568e88e05ae0bfba5b16d0642eb8b83938f7d487d04cb7dd3ea388d6c626a05d",
    ),
    "monsters.marilith.marilith/traits": (
        "sha256:3c8e99d911b3ad2f488885dcf042d1b1f70af468c3ea8b883edaae6525889a91",
        "sha256:f536c76336c91af7c52504e3cc5a4bfc30ff94b3629add128e88d8243ffbb7fb",
    ),
    "monsters.noble.noble/reactions": (
        "sha256:099769749f54e0c1491cf6c52f61f289fe4e4b586d9e355b0b704ef89918b564",
        "sha256:10c9f65a971b7bdc24eecaa5f43d0a3773a55694de80433c135e24d321b4ebc5",
    ),
    "monsters.sphinxes.sphinx_of_wonder/reactions": (
        "sha256:79512f4b6e4f3e47258f04ec2cea2d5cbefb7403b1ed51c15ba7303ab7b7e8cb",
        "sha256:ad7e0f85df8d1d414775b7aef9c72caea7f88e5241b336517e03a2ce02a885b0",
    ),
    "monsters.warriors.veteran_warrior/reactions": (
        "sha256:6dba6eb88b52f5431aca95210f1b5f41055b8b54f0ef35f472787546bbf60261",
        "sha256:b3f364b9e252fa439984e4ca3e3644b075b1ba3c59d92325e3c037ab9e4b3bd7",
    ),
}
#: Unproved rows whose certificate inputs gain the six answering operations
#: (``_REACTION_ANSWER`` governed by ``_ANSWERING_OPERATIONS``).
_ANSWERING = (
    "creature_attack",
    "creature_save_effect",
    "difficulty_check",
    "fixed_dc_check",
    "tool_check",
    "weapon_attack",
)
INPUTS_GAINED: dict[str, tuple[str, ...]] = {
    "play.actions/reaction_timing": _ANSWERING,
    "glossary.ready/readied_reaction": _ANSWERING,
}

ADAPTER = HEADER_CHANGE["adapter_version"][1]
SINCE = f"Since the C27 Reaction choices, adapter {ADAPTER}: "
PARTIAL = f"Partial on the C27 Reaction choices, adapter {ADAPTER}: "
_M4 = rd._M4  # noqa: SLF001

HR, RE, RET, BU = rd.HR, rd.RE, rd.RET, rd.BU
PT = "tests/pipeline/orchestrator/test_parry_turns.py::"
CT = "tests/pipeline/orchestrator/test_reaction_choice_turns.py::"
GT = "tests/pipeline/orchestrator/test_gamemaster_resume_turn.py::"
GR = "tests/pipeline/rpg/test_gamemaster_resume.py::"
RC = "tests/pipeline/rpg/test_reaction_choices.py::"
DR = "tests/pipeline/rpg/test_decide_reaction.py::"
RF = "tests/ingestion/mechanical/test_reaction_response_facts.py::"
CO = "tests/services/dnd5e_state/test_coordination.py::"
EV = "tests/pipeline/rpg/test_roll_evidence.py::"
OO = "tests/pipeline/rpg/test_ooc_outcomes.py::"

_ANSWERS = ("take", "decline", "inapplicable")


def _each(prefix: str, name: str, ids: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(f"{prefix}{name}[{i}]" for i in ids)


RF_SHAPES = _each(
    RF,
    "test_a_wrong_shape_is_refused",
    (
        "burst-as-an-action",
        "burst-no-rolls",
        "burst-roll-twice",
        "burst-rolls-reversed",
        "burst-zero-range",
        "burst-zero",
        "parry-as-a-trait",
        "parry-zero",
        "reactive-as-a-reaction",
        "reactive-zero",
    ),
)
RF_ALL = (
    *_each(
        RF,
        "test_each_payload_round_trips_and_is_schema_39_only",
        ("burst", "parry-2", "parry-3", "parry-4", "parry-5", "reactive"),
    ),
    *RF_SHAPES,
    *_each(
        RF,
        "test_an_unknown_field_is_refused_at_the_payload_boundary",
        ("parry-field", "reactive-field"),
    ),
    *_each(
        RF,
        "test_each_family_is_placed_once_on_a_creature",
        ("burst", "parry", "reactive"),
    ),
    *_each(RF, "test_parry_and_reactive_need_no_usage", ("parry", "reactive")),
    RF + "test_a_self_only_roll_bonus_is_admitted",
    RF + "test_burst_sits_beside_its_own_entrys_usage",
)
DR_ANSWERS = (
    *_each(
        DR,
        "test_an_answer_code_cannot_take_fails",
        tuple(f"decisions{i}-asked{i}" for i in range(14)),
    ),
    *_each(
        DR,
        "test_any_held_weapon_qualifies_the_list_is_a_hint",
        ("decline-weapons0", "decline-weapons1", "take-weapons0", "take-weapons1"),
    ),
)
#: The ``take`` case has a fixed id (formerly a fresh ``take:<uuid4>``).
GR_ANSWERS = _each(
    GR,
    "test_each_answer_resolves_once_and_is_recorded_as_itself",
    ("decline-False-decline", "inapplicable-False-inapplicable", "take"),
)
GR_LEDGER = _each(
    GR,
    "test_the_ledger_audit_reads_the_take",
    (
        "takes0-14-success",
        "takes1-14-failure",
        "takes2-20-success",
        "takes3-11-success",
    ),
)
_PARRY_BINDS = _each(
    RC,
    "test_the_selected_release_binds_each_parry",
    (
        "monsters.bandits.bandit_captain-2",
        "monsters.erinyes.erinyes-4",
        "monsters.gladiator.gladiator-3",
        "monsters.knight.knight-2",
        "monsters.marilith.marilith-5",
        "monsters.noble.noble-2",
        "monsters.warriors.veteran_warrior-2",
    ),
)
RC_PARRY_MALFORMED = _each(
    RC,
    "test_a_malformed_parry_fact_refuses",
    (
        "{'armor_class_bonus': 0}",
        "{'range_class': 'melee'}",
        "{'requires_holding_weapon': None}",
        "{'section': <EntrySection.ACTION: 'action'>}",
    ),
)
RC_BURST_MALFORMED = _each(
    RC,
    "test_a_malformed_or_misplaced_burst_fact_refuses",
    (
        "{'duplicate': True}",
        "{'fact': {'also_others_within_ft': 0}}",
        "{'fact': {'bonus': 0}}",
        "{'fact': {'bonus': True}}",
        "{'fact': {'entry': ''}}",
        "{'fact': {'rolls': ('ability_check',)}}",
        "{'fact': {'rolls': ()}}",
        "{'fact': {'section': <EntrySection.TRAIT: 'trait'>}}",
        "{'held': {'option_key': 'some-option'}}",
        "{'held': {'span_ids': ()}}",
        "{'move_to': 'traits'}",
    ),
)

# --- witness groups --------------------------------------------------------
#: What every Parry holder shares: the typed fact, the shared seam and the
#: GameMaster's answer contract (caller, prompt v51).
PARRY_COMMON = (
    HR + "test_recorded_c27_types_each_printed_parry",
    HR + "test_a_natural_20_or_a_hit_beyond_the_raised_ac_asks_nothing",
    HR + "test_a_miss_or_a_ranged_attack_asks_nothing",
    HR + "test_no_pre_roll_weapon_fact_and_the_other_reactions_stay_held",
    HR + "test_dice_that_cannot_ask_refuse_before_any_damage",
    HR + "test_where_no_question_can_follow_the_die_parry_holds_before_it",
    HR + "test_a_typed_parry_without_the_weapon_test_offers_no_inapplicable",
    *(
        HR + f"test_the_real_sequence_dice_asks_after_the_hit_and_records_the_answer"
        f"[{a}-{o}]"
        for a, o in (("take", "failure"), ("decline", "success"))
    ),
    HR + "test_the_real_sequence_dice_asks_after_the_hit_and_records_the_answer"
    "[inapplicable-success]",
    RC + "test_the_bound_families_sit_on_exactly_the_sourced_templates",
    *RC_PARRY_MALFORMED,
    RC + "test_an_override_on_the_template_refuses",
    RC + "test_a_release_without_the_family_executes_nothing",
    GR + "test_parry_asks_the_gamemaster_a_typed_held_weapon_question",
    GR + "test_the_preflight_says_whether_a_decision_can_be_asked",
    GR + "test_a_parry_binds_where_it_can_be_asked",
    GR + "test_a_parry_in_a_moves_interrupted_turn_holds_before_any_die",
    GR + "test_a_parry_after_a_renewing_turn_start_holds_before_any_die",
    GR + "test_one_reaction_per_holder_in_the_run",
    GR + "test_two_gamemaster_asks_in_one_run_replay_every_step_once",
    *GR_ANSWERS,
    DR + "test_take_decline_and_inapplicable_parse",
    DR + "test_the_held_record_governs_when_given",
    DR + "test_prompt_v51_states_the_contract",
    *DR_ANSWERS,
    *_each(
        RF,
        "test_each_payload_round_trips_and_is_schema_39_only",
        ("parry-2", "parry-3", "parry-4", "parry-5"),
    ),
    *(t for t in RF_SHAPES if "[parry-" in t),
    RF + "test_an_unknown_field_is_refused_at_the_payload_boundary[parry-field]",
    RF + "test_each_family_is_placed_once_on_a_creature[parry]",
    RF + "test_parry_and_reactive_need_no_usage[parry]",
    EV + "test_a_parry_that_turned_a_hit_into_a_miss_is_intended_never_a_hit",
    OO + "test_a_parried_hit_is_never_called_a_hit",
)


def _parry_each(template: str) -> tuple[str, ...]:
    binds = tuple(t for t in _PARRY_BINDS if f"[monsters.{template}-" in t)
    assert len(binds) == 1, template  # noqa: S101 - reviewed data
    return binds + tuple(
        HR + f"test_parry_after_a_melee_hit_is_one_typed_gamemaster_question"
        f"[{a}-monsters.{template}]"
        for a in _ANSWERS
    )


#: A Berserker's Retaliation at the Knight, answered by its Parry.
RETALIATION_PARRY = _each(
    "tests/pipeline/orchestrator/test_retaliation_parry_turn.py::",
    "test_retaliation_against_a_knight_is_answered_by_the_gamemasters_parry",
    (
        "shown-take_retaliation:0-take",
        "shown-take_retaliation:0-decline",
        "hidden-take_retaliation:0-take",
        "shown-let_it_go-None",
    ),
)
#: The Knight alone: the creature route, Graze, a Ready and the delivered Turn.
KNIGHT_DELIVERED = (
    *(
        HR + f"test_a_creatures_melee_hit_on_the_knight_is_parried_or_lands[{a}]"
        for a in _ANSWERS
    ),
    HR + "test_a_parried_greatsword_grazes_as_any_miss",
    HR + "test_a_spent_reaction_lets_the_hit_land_unasked",
    HR + "test_a_ready_holder_parries_unless_reactive_is_known_by_name_only",
    *(
        PT + f"test_the_gamemaster_answers_parry_after_a_melee_hit[{a}-{w}-{h}]"
        for a, w, h in (
            ("take", "Longsword", "False"),
            ("decline", "Longsword", "True"),
            ("inapplicable", "None", "True"),
        )
    ),
    *(
        PT + f"test_parry_is_not_asked_where_it_cannot_change_the_result[{e}]"
        for e in ("miss", "unchangeable-hit")
    ),
    PT + "test_where_no_decision_can_be_asked_parry_keeps_its_hold_before_the_die",
    *RETALIATION_PARRY,
    "tests/pipeline/orchestrator/test_reaction_spend_replay_turn.py::"
    "test_a_reaction_taken_before_a_durable_replay_stays_spent",
)
#: The GameMaster's questions bounded by the rolls drawn (#262).
QB = "tests/pipeline/rpg/test_reaction_question_budget.py::"
QUESTION_BUDGET = (
    *_each(
        QB,
        "test_six_covered_savers_are_each_asked_and_the_turn_resolves",
        ("decline", "take"),
    ),
    QB + "test_a_first_take_ends_the_questions",
    QB + "test_a_question_without_progress_fails_before_the_provider",
    QB + "test_a_repeated_question_is_never_asked_twice",
)
MARILITH_PARRY = tuple(
    HR + f"test_the_mariliths_parry_by_where_its_reaction_stands[{w}-{a}-{e}]"
    for w, a, e in (
        ("unspent", "False", "asked"),
        ("this_turn", "True", "lands"),
        ("earlier_turn", "True", "asked"),
        ("earlier_turn", "False", "held"),
        ("unrecorded_turn", "True", "held"),
    )
) + (HR + "test_a_ready_holder_parries_unless_reactive_is_known_by_name_only",)

# --- Parry x7: the m1-reactinv "held" sentence, now the GameMaster's choice --
_OPEN_PARRY = (
    "Open (#231 M1): where no decision can be asked (no action-resolution "
    "sequence, or a dice source that cannot ask) the Parry keeps its hold, "
    "before any die where that is known and otherwise after the d20 with no "
    "damage die; a Parry in a Turn whose move is interrupted, or one its "
    "holder's turn start could renew within the same delivery, keeps its "
    "hold before any die; whether it holds a weapon is the GameMaster's "
    "attestation on the question (no in-hand state is recorded)"
)


def _parry(name_amount: str, seen: str) -> str:
    return (
        f"{PARTIAL}this stat block's Parry ({name_amount} AC against a melee "
        "attack roll that hits, typed by C27 creature_hit_armor_class_reaction "
        "on the holder's own bound template, certified) is the GameMaster's "
        "choice: where a decision can be asked, a melee hit it could turn (by "
        "a character's weapon or a creature's attack, a total below the raised "
        "AC and not a natural 20) asks the GameMaster one typed question "
        "(decide_reaction, prompt v51) after the d20 and before any damage "
        "die, carrying the weapon test (its printed attacks as hints; "
        "inapplicable where it is not established as holding a weapon); a "
        "take is the attack's ordinary miss (only the d20 drawn, its Reaction "
        "spent) and a decline or inapplicable is the hit as rolled, each "
        "recorded as itself on the record's reaction_decisions; a miss, a "
        "natural 20, a hit the raised AC does not turn, a ranged or thrown "
        "attack, or a spent Reaction asks nothing; roll evidence never names "
        f"the take or the raised AC. {seen} {_OPEN_PARRY}; {_M4}"
    )


_ADAPTER_SEEN = (
    "Witnessed at the adapter, a Club hit by exactly its AC, for take, "
    "decline and inapplicable."
)
_PARRY_ROWS: dict[str, tuple[str, str, tuple[str, ...]]] = {
    "knight.knight": (
        "+2",
        f"{_ADAPTER_SEEN} Through a delivered Turn a Wizard's Club at the "
        "Knight asks the GameMaster once after the hit: a take misses with "
        "the Knight's Hit Points unchanged, a decline or inapplicable deals "
        "the damage, a miss or a hit by AC + 2 asks nothing, and with no "
        "decision path the Turn refuses before any die and writes nothing; a "
        "Scout's Shortsword is answered alike and its Longbow asks nothing; a "
        "parried Greatsword grazes as any miss; a Knight holding a Ready may "
        "parry, the take ending the Ready; a Berserker's Retaliation Club, "
        "after the player's pause, has its Parry question held privately by "
        "the advancement and asked by the resume Turn (shown and hidden). "
        "A take stays spent across a durable replay that does not re-run its "
        "operation: a Heroic Inspiration Fighter's two Daggers in one Turn on "
        "backend dice, the first hit by exactly the AC and parried, the "
        "second paused for Inspiration and rerolled to the same hit, is not "
        "asked again and lands (one question, one take; witnessed for one "
        "Knight and two attacks of one Turn).",
        KNIGHT_DELIVERED,
    ),
    **{
        h: (amount, _ADAPTER_SEEN, ())
        for h, amount in (
            ("bandits.bandit_captain", "+2"),
            ("erinyes.erinyes", "+4"),
            ("gladiator.gladiator", "+3"),
            ("noble.noble", "+2"),
            ("warriors.veteran_warrior", "+2"),
        )
    },
    "marilith.marilith": (
        "+5",
        f"{_ADAPTER_SEEN} By its Reactive trait (its traits row), a Reaction "
        "spent in the active turn lets the hit land unasked, one spent on an "
        "earlier turn is renewed by C27's typed allowance and asked, and one "
        "from a record naming no turn, or with the allowance known by name "
        "only, keeps the hold before any die; holding a Ready it may parry "
        "and keeps the Ready.",
        MARILITH_PARRY,
    ),
}


def _held_own(h: str) -> str:
    """m1-reactinv's sentence on *h*'s Reactions row, rebuilt from its data."""
    name, rolls, seen, _, extra = rd._OWN_HOLDERS[h]  # noqa: SLF001
    dead = {
        "knight.knight": rd._DEAD,
        "marilith.marilith": rd._DEAD_MARILITH,
    }  # noqa: SLF001
    return rd._own(
        name, rolls, seen, extra, dead.get(h, rd._DEAD_ELSEWHERE)
    )  # noqa: SLF001


# --- Burst of Ingenuity -------------------------------------------------------
_BURST = (
    f"{PARTIAL}this stat block's Burst of Ingenuity (+2 to a check or save of "
    "its own or another creature's within 30 feet, its 2/Day, typed by C27 "
    "creature_roll_bonus_reaction beside its creature_entry_usage, certified) "
    "executes where a decision can be asked, each d20 rolled once and then "
    "the sphinx's controller asked: a check (fixed DC, difficulty or tool) "
    "or a single roller's save with the sphinx named in auras_in_range, and "
    "its own save alone whatever is named; on a creature's save effect with "
    "several targets the range is stated per roller (reaction_coverage: the "
    "holder with exactly the other targets within 30 feet, never its own "
    "save, never also in auras_in_range), and the one able holder is asked "
    "about each covered save in turn, its own included, a decline asking "
    "the next and its first take ending the questions, a target outside its "
    "range never asked, the take adding 2 to that save alone; a range named "
    "once in auras_in_range for several savers is refused before any die as "
    "ambiguous (invalid_selection, pointing to reaction_coverage), as is "
    "a malformed coverage (a roller that is no target, its own save, a "
    "roller repeated, a holder twice or in both lists, a creature without "
    "the Reaction), naming no holder; a second able holder whose range is "
    "unstated, or a sphinx caught beside a saver with no range stated, is "
    "asked before any die (missing_state), never widened to another save; a "
    "coverage field is optional, so a historic save effect reads as "
    "unstated. Its questions are bounded by the rolls drawn, not the "
    "five-proposal limit: six covered savers in one breath are each asked "
    "in roll order, one die each, and the adjudication resolves after the "
    "sixth answer; a question already answered, or more questions than "
    "rolls drawn, fails closed before the provider (a shared guard, also on "
    "the resume Turn's loop, where a several-saver delivery is not "
    "witnessed). The GameMaster's sphinx is asked "
    "in the same adjudication (decide_reaction, prompt v51; usage summed "
    "into the pass), or, after a Sojourner pause, by the delivery Turn that "
    "resumes it (the answer committed before narration, never asked again "
    "on retry; a failed question commits nothing; a sphinx changed after the "
    "die refuses before the question; a die the answer leads to is delivered "
    "as a checkpoint). A Sojourner's own familiar in its form (Pact of the "
    "Chain) pauses a shown roll for the player's take or decline, faces and "
    "label only (on a covered save too: the die and the bonus, never the DC, "
    "a total or another saver), kept across reload, a stale revision "
    "refused, resolved on resume with no second die; a hidden roll never "
    "asks and keeps the use. "
    "A take adds 2 to the total, spends one of its uses (and its Reaction "
    "where an encounter tracks Reactions; the delivered witnesses are "
    "climbs outside one, so only the use is witnessed spent), and is stated "
    "on the audit row; a decline spends nothing; roll evidence proves the "
    "player's own take publicly and keeps the GameMaster's hidden. One "
    "Reaction per holder in a run; spent uses, a dead or Incapacitated "
    "sphinx, or an attack ask nothing. Still held, by name before any die: "
    "Initiative (its own, at combat start or on joining), a contest, a "
    "fall's Relentless Rage save, two able responders on one roll or two "
    "holders covering one save effect (no order between them is built), "
    "unrecorded counters (stated per roller too), and a GameMaster "
    "sphinx in a sequence that carries a paused move; unstated, "
    "auras_in_range is asked (missing_state); where no decision can be asked "
    "(no action-resolution sequence), the M1 hold stands: a check or save it "
    "is named or stated per roller in range of, or its own save, refuses "
    "before any die naming "
    "it, stated empty it rolls, and a delivered check is refused, then "
    "delivered once restated or once the sphinx is spent; the GameMaster "
    "alone sees its scene marker. Open (#231 M1): those holds; the "
    "stated range is not measured against the map; no production route gives "
    "a Sojourner a familiar (summoning is under general spell execution, M3), "
    f"so the familiar's route is witnessed from stored state only; {_M4}"
)
BURST_CHOICES = (
    *(
        CT + f"test_the_gamemaster_answers_burst_after_the_die[{a}-{s}]"
        for a, s in (("take", "1"), ("decline", "0"))
    ),
    *(
        CT + f"test_the_sojourner_answers_their_familiars_burst_after_the_die[{a}-{s}]"
        for a, s in (("take", "1"), ("decline", "0"))
    ),
    CT + "test_a_player_rolled_check_then_the_familiars_choice_is_delivered",
    CT + "test_a_hidden_check_beside_the_familiar_keeps_the_use_unasked",
    CT + "test_a_blocked_resume_rolls_back_then_delivers_once",
    CT + "test_a_familiar_with_no_uses_left_asks_nothing",
    *(
        GT
        + f"test_the_delivery_turn_asks_the_gamemaster_after_the_players_die[{a}-{s}]"
        for a, s in (("take", "1"), ("decline", "0"))
    ),
    GT + "test_a_failed_narration_keeps_the_answer_and_never_asks_again",
    GT + "test_a_failure_after_the_answer_keeps_its_usage_on_the_result",
    GT + "test_stale_state_refuses_before_the_question",
    *_each(
        GT,
        "test_a_failed_question_commits_nothing_and_is_asked_again",
        ("malformed-answer", "provider-failure"),
    ),
    *_each(
        rd.GC,
        "test_a_sphinx_saving_beside_another_saver_by_what_is_named",
        ("named", "empty"),
    ),
    *_each(
        rd.GC,
        "test_an_unseen_or_unseeing_sphinx_can_still_answer",
        ("invisible", "blinded"),
    ),
    rd.GC + "test_reaction_coverage_is_the_save_effects_per_roller_range",
    GT + "test_the_answer_leading_to_another_die_is_delivered_before_it",
    *(
        BU + t
        for t in (
            "test_a_forced_save_by_one_roller_in_range_is_decided",
            "test_a_range_named_once_for_several_savers_is_refused_as_ambiguous",
            "test_two_savers_with_only_one_in_range_asks_for_that_one_alone",
            "test_a_second_holder_with_its_range_unstated_is_asked_before_any_die",
            "test_the_sojourners_familiar_is_asked_with_no_hidden_number",
            "test_unsupported_shapes_stay_held_with_per_roller_range",
            "test_a_historic_save_effect_dump_reads_with_no_coverage",
            *(
                "test_a_holder_answers_each_roller_it_covers_until_it_takes"
                f"[{s}-answers{n}-asked{n}-{t}]"
                for n, (s, t) in enumerate(
                    (
                        ("both_in_range", "1"),
                        ("both_in_range", "0"),
                        ("both_in_range", "None"),
                        ("self_plus_one", "2"),
                        ("self_plus_one", "0"),
                    )
                )
            ),
            *(
                f"test_reaction_coverage_claims_are_checked_before_any_die[{c}]"
                for c in (
                    "non_target",
                    "own_save",
                    "repeated_roller",
                    "twice",
                    "both_lists",
                    "no_holder",
                )
            ),
            "test_a_spent_or_out_of_range_sphinx_is_never_asked",
            "test_initiative_keeps_its_hold_with_sequences",
            "test_the_gamemaster_decides_a_stored_sphinxs_burst_after_the_check[take]",
            "test_the_gamemaster_decides_a_stored_sphinxs_burst_after_the_check[decline]",
            "test_the_sphinxs_own_save_is_decided_whatever_the_range",
            "test_unrecorded_uses_keep_the_hold_with_sequences",
        )
    ),
    GR + "test_burst_is_asked_with_no_weapon_test",
    *GR_ANSWERS,
    GR + "test_an_answer_to_another_question_is_refused",
    GR + "test_one_reaction_per_holder_in_the_run",
    GR + "test_the_sojourners_familiar_is_asked_on_a_shown_roll_only",
    GR + "test_a_reaction_before_any_die_is_a_defect",
    GR + "test_a_take_after_a_reroll_is_stated_once_on_the_standing_die",
    *GR_LEDGER,
    *_each(
        RC,
        "test_a_take_adds_to_the_total_and_a_decline_spends_nothing",
        ("decline-0", "take"),
    ),
    *_each(
        RC,
        "test_the_gamemaster_is_asked_then_the_run_resolves_again",
        ("decline-0", "take-2"),
    ),
    *RC_BURST_MALFORMED,
    *_each(
        RC,
        "test_a_summon_controlled_by_another_is_not_guessed",
        ("owners0", "owners1", "owners2"),
    ),
    *_each(
        RC,
        "test_the_acting_characters_summon_is_theirs",
        ("spells.find_familiar", "spells.summon_fey"),
    ),
    *(
        RC + t
        for t in (
            "test_the_sojourner_is_asked_with_faces_and_label_only",
            "test_an_unclaimed_take_fails_the_run",
            "test_a_hidden_roll_never_asks_the_sojourner",
            "test_an_attack_roll_is_not_answered",
            "test_another_rollers_die_is_not_answered",
            "test_a_gamemaster_question_where_none_can_be_asked_fails_closed",
            "test_one_reaction_per_holder_across_the_run",
            "test_the_sojourners_familiar_pauses_the_turn_for_their_choice",
            "test_a_hidden_check_beside_the_familiar_keeps_the_use_unasked",
            "test_without_the_family_the_familiar_still_holds_the_check",
            "test_the_selected_release_binds_burst_from_its_typed_fact",
            "test_the_bound_families_sit_on_exactly_the_sourced_templates",
            "test_a_release_without_the_family_executes_nothing",
            "test_a_holder_with_no_bound_authority_executes_nothing",
            "test_saves_only_answer_no_check",
            "test_an_override_on_the_template_refuses",
            "test_a_holder_stating_both_kinds_must_name_one",
            "test_the_responder_reads_uses_and_spend_now",
            "test_spent_uses_refuse",
            "test_a_range_stated_once_for_several_other_rollers_refuses",
            "test_a_stale_plan_refuses",
            "test_an_unsummoned_creature_is_the_gamemasters",
            "test_a_summoners_control_is_assumed_for_a_familiar_only",
        )
    ),
    DR + "test_take_decline_and_inapplicable_parse",
    DR + "test_not_a_list_and_repeated_questions_fail",
    DR + "test_the_block_carries_the_questions_and_the_tool_takes_no_number",
    DR + "test_prompt_v51_states_the_contract",
    *DR_ANSWERS,
    *(t for t in RF_ALL if "[parry" not in t and "[reactive" not in t),
    *_each(
        EV,
        "test_a_declined_reaction_or_another_question_leaves_the_die_final",
        ("decline-options0", "heroic_warrior-options2", "inapplicable-options1"),
    ),
    *_each(
        EV,
        "test_a_gamemasters_reaction_is_intended_and_never_explained",
        ("ai_roll-saving_throw-None", "player_roll-skill_check-14"),
    ),
    *_each(
        EV,
        "test_a_take_its_record_does_not_prove_proves_nothing",
        tuple(f"change{i}" for i in range(7)),
    ),
    *(
        EV + t
        for t in (
            "test_a_delivered_take_the_decision_lookup_misses_still_withholds_the_die",
            "test_a_take_after_a_later_roll_answers_that_roll_not_this_one",
            "test_a_take_on_a_self_reported_aggregate_proves_nothing",
            "test_a_tampered_die_a_reaction_answered_is_still_an_inconsistency",
            "test_the_sojourners_own_reaction_explains_the_final_result",
            "test_an_in_pass_gamemaster_reaction_reads_exactly_like_a_plain_roll",
        )
    ),
    *_each(
        EV,
        "test_an_audit_row_edited_after_a_take_is_a_mismatch",
        (
            "attack-ac_bonus-edit2",
            "skill_check-roll_bonus-edit0",
            "skill_check-roll_bonus-edit1",
        ),
    ),
    *(
        OO + t
        for t in (
            "test_a_declined_reaction_leaves_the_roll_explained",
            "test_a_gamemasters_reaction_gets_the_fixed_reply_and_never_the_die",
            "test_a_take_its_record_cannot_prove_is_unverified_never_an_error",
            "test_the_sojourners_own_reaction_is_explained_as_the_final_result",
        )
    ),
)

# --- Marilith Reactive ------------------------------------------------------
_REACTIVE = (
    f"{PARTIAL}its Reactive trait (one Reaction on every turn of combat) is "
    "typed by C27 creature_reaction_allowance (one per turn) on its bound "
    "traits, certified, and read only from that fact, never the name: a "
    "Reaction recorded taken on an earlier turn of the encounter (taken_in_turn) "
    "is renewed on this turn, so the Sojourner's move past it is offered its "
    "Opportunity Attack and a hit on it asks its Parry (the Reactions row); "
    "spent in the active turn it gives no second Reaction, the Opportunity "
    "Attack passed over and the hit landing; taking a different Reaction "
    "while it holds a Ready keeps the Ready (logged as its own ready event "
    "after the reaction, payload-free reaction edges unchanged), which cannot "
    "fire that turn, fires once on a later turn, and expires at its holder's "
    "turn; replay infers the renewal from the log, and a stale renewal "
    "refuses rather than spending twice; an ordinary creature's spent "
    "Reaction, and a take between turns, stay ordinary. Under an overridden "
    "Reaction rule, a renewed or Ready-keeping Opportunity Attack, and a "
    "renewed Ready firing, refuse by certification before they are offered, "
    "the hidden case naming nothing, while an ordinary move is unchanged "
    "(the renewal replaces that rule, so it certifies it). Still held, before "
    "any die or commit where the attack would be offered: a record stored "
    "with no turn (whether Reactive renewed it cannot be told), and an "
    "untyped Marilith (Reactive in prose, as C26) on an earlier or unrecorded "
    "turn or holding a Ready; a Blinded or Incapacitated Marilith, or a move "
    "leaving no reach, offers nothing; hidden from the party, the delivered "
    "refusal's summary names neither its token, the creature, its trait nor "
    "a Reaction. Open (#231 M1): the renewal's amendment of ADR-015b 15b-42, "
    "15b-43 and 15b-48 (15b-52) is proposed and awaits Owner acceptance; a "
    "GameMaster creature's move past a Marilith spent on an earlier or "
    "unrecorded turn counts it a provoker, so that route refuses as for any "
    "provoker; the Sojourner's move runs under no operation certificate (a "
    "pre-existing #211 gap), so only the Reaction rule is certified there; "
    f"{_M4}"
)
REACTIVE_RENEWAL = (
    tuple(
        RE + t
        for t in (
            "test_the_selected_authority_types_reactive_on_the_marilith_s_traits",
            "test_an_every_turn_reaction_renews_one_from_an_earlier_turn",
            "test_an_every_turn_reaction_does_not_renew_one_of_no_recorded_turn",
            "test_a_typed_marilith_is_offered_its_renewed_opportunity_attack",
            "test_a_typed_marilith_keeps_its_guards_and_this_turn_s_spend",
            "test_a_typed_marilith_needs_no_name_table",
            "test_an_allowance_the_record_cannot_keep_stays_guarded[fact0]",
            "test_an_allowance_the_record_cannot_keep_stays_guarded[fact1]",
            "test_the_adjudication_stamps_a_renewed_opportunity_attack_for_its_commit",
            "test_a_per_turn_reaction_keeps_a_ready_unless_it_fires_it",
            "test_a_kept_ready_can_t_fire_in_the_turn_its_reaction_was_spent",
            "test_a_kept_ready_fires_on_a_later_turn_once",
            "test_an_unfired_kept_ready_expires_at_its_holder_s_turn",
            "test_a_per_turn_reaction_between_turns_is_an_ordinary_one",
            "test_a_ready_after_a_reaction_on_its_own_turn",
            "test_a_stale_renewal_does_not_replay",
            "test_an_untyped_marilith_holding_a_ready_stays_guarded",
            "test_the_marilith_s_reaction_of_no_recorded_turn_refuses_where_offered",
        )
    )
    + _each(
        RE,
        "test_an_untyped_marilith_s_reaction_from_another_turn_refuses_where_offered",
        ("earlier_turn", "unrecorded_turn"),
    )
    + (
        CO + "test_a_delivered_per_turn_reaction_keeps_the_ready",
        CO + "test_a_delivered_renewal_fires_a_kept_ready_once_and_replays",
        CO + "test_a_record_without_the_allowance_delivers_as_it_always_did",
        *(t for t in RF_ALL if "[reactive" in t),
        RET + "test_a_reaction_from_an_earlier_turn_is_renewed_through_the_turn",
        RET + "test_a_reaction_of_no_recorded_turn_refuses_the_move_before_any_commit",
        RET + "test_a_ready_the_marilith_holds_is_kept_past_its_opportunity_attack",
        *_each(
            RET,
            "test_an_unseen_reactor_s_guard_is_not_named_to_the_player",
            ("legacy", "house_ruled_reaction"),
        ),
        # R4: the renewal under an overridden Reaction rule.
        *_each(
            RE,
            "test_a_per_turn_opportunity_attack_refuses_under_a_changed_reaction_rule",
            ("renewed", "kept"),
        ),
        RE + "test_a_renewed_ready_refuses_under_a_changed_reaction_rule",
        RE + "test_an_ordinary_move_under_a_changed_reaction_rule_is_unchanged",
    )
)

# --- the 13 proved attack rows: m1-reactinv's residual ----------------------
REACTION_RESTATED = (
    f"{SINCE}a creature's Reaction that can answer an attack roll on it (AC1 "
    "creature_attack_reaction and split): a typed Parry (seven holders, C27) "
    "is asked of the GameMaster after a melee hit it could turn and before "
    "any damage die, a take being the ordinary miss (delivered: a Wizard's "
    "Club at the Knight), and where no decision can be asked it still "
    "refuses before any die (the ordinary Turn linked here); Riposte, Whirlwind of "
    "Sand, Redirect Attack, Reflexive Antennae and Deflect Missile still "
    "refuse the attack before any die naming it, Protection refuses a hit on "
    "a wearer it is named beside without naming it, and damage Split could "
    "answer refuses the same way; where the trigger or the holder's state "
    "rules it out, the attack rolls (each holder's Reactions row). Open: "
    "those other Reactions are not "
    "executed, so a hit one could not turn is refused too."
)
_DELIVERED_PARRY = (
    PT + "test_the_gamemaster_answers_parry_after_a_melee_hit[take-Longsword-False]",
)

# --- assembled ----------------------------------------------------------------
RESTATE: dict[str, list[tuple[str, str]]] = {
    f"monsters.{h}/reactions": [(_held_own(h), _parry(amount, seen))]
    for h, (amount, seen, _) in _PARRY_ROWS.items()
}
RESTATE |= {
    "monsters.sphinxes.sphinx_of_wonder/reactions": [
        (rd._BURST, _BURST)  # noqa: SLF001
    ],
    "monsters.marilith.marilith/traits": [
        (rd.LINK["monsters.marilith.marilith/traits"][0], _REACTIVE)
    ],
}
for _ident in rd.prev.REACTION_AFFECTED:
    RESTATE.setdefault(_ident, []).append((rd.REACTION_RESTATED, REACTION_RESTATED))

APPENDS: dict[str, str] = {
    "classes.barbarian.path_of_the_berserker.retaliation/retaliation": (
        f"{SINCE}taken against a Knight (C27's typed Parry), the Retaliation "
        "Club's hit by exactly the Knight's AC has the GameMaster's Parry "
        "question held privately by the advancement and asked by the resume "
        "Turn (decide_reaction), which applies the answer and narrates (shown "
        "and hidden): a take raises the AC the Club is judged against and "
        "records the Knight's Reaction spent, a decline deals the Club's "
        "damage, a replayed resume asks and changes nothing, and nothing of "
        "the Parry reaches the player; let go, nothing more is drawn or asked."
    ),
}
ADDED: dict[str, tuple[str, ...]] = {
    **{
        f"monsters.{h}/reactions": PARRY_COMMON + _parry_each(h) + extra
        for h, (_, _, extra) in _PARRY_ROWS.items()
    },
    "monsters.sphinxes.sphinx_of_wonder/reactions": BURST_CHOICES + QUESTION_BUDGET,
    "monsters.marilith.marilith/traits": REACTIVE_RENEWAL + MARILITH_PARRY[2:3],
    **{ident: _DELIVERED_PARRY for ident in rd.prev.REACTION_AFFECTED},
    # Unchanged claims; their renamed witnesses only.
    "monsters.hydra.hydra/traits": (
        RET + "test_an_unseen_reactor_s_guard_is_not_named_to_the_player[hydra]",
    ),
    # Its Retaliation answered by the Knight's Parry (an attack it makes).
    "classes.barbarian.path_of_the_berserker.retaliation/retaliation": (
        RETALIATION_PARRY
    ),
}
_C26_RENEWAL_HOLD = (
    "the C26 hold this asserted (a renewal refused) is now executed on C27; "
    "its untyped control and the renewal replace it"
)
#: Base-linked IDs that no longer collect, and why (each row keeps a
#: witness; the replacements are in ADDED or the AC1 controls).
RETIRED: dict[str, str] = {
    **dict.fromkeys(
        _each(
            RET,
            "test_a_reaction_from_an_earlier_turn_refuses_the_move_before_any_commit",
            ("False", "True"),
        ),
        _C26_RENEWAL_HOLD,
    ),
    RE
    + "test_a_ready_the_marilith_holds_refuses_the_attack_that_would_end_it": (
        _C26_RENEWAL_HOLD + " (the kept Ready)"
    ),
    **dict.fromkeys(
        _each(
            RE,
            "test_the_marilith_s_reaction_from_another_turn_refuses_where_offered",
            ("earlier_turn", "unrecorded_turn"),
        ),
        _C26_RENEWAL_HOLD + " (test_an_untyped_marilith_s_... keeps both turns)",
    ),
    RET + "test_an_unseen_reactor_s_guard_is_not_named_to_the_player"
    "[monsters.marilith.marilith-True]": "parameters renamed: [legacy]",
    RET + "test_an_unseen_reactor_s_guard_is_not_named_to_the_player"
    "[monsters.hydra.hydra-False]": "parameters renamed: [hydra]",
    **{
        rd.GC
        + f"test_a_sphinx_saving_beside_another_saver_is_held_whatever_is_named[{p}]": (
            "renamed ..._by_what_is_named: on C27 a named sphinx can answer"
        )
        for p in ("named", "empty")
    },
    **{
        rd.GC
        + f"test_an_unseen_or_unseeing_sphinx_is_still_asked_and_held[{p}]": (
            "renamed ..._can_still_answer: on C27 it is asked, not held"
        )
        for p in ("invisible", "blinded")
    },
}
LINK: dict[str, tuple[str, tuple[str, ...]]] = {}

# --- AC1 ------------------------------------------------------------------
AC1_LINK: dict[str, tuple[str, ...]] = {}
AC1_UNLINKED: dict[str, str] = {}
#: The complete current AC1 controls for the Reaction keys (m1-reactinv's,
#: less those the comparison dropped, plus the new, as collected). BASE's
#: set is m1-reactinv's ``AC1_CONTROLS``.
_DROPPED = {
    "test_a_precision_refusal_rolls_no_die[creature_attack_reaction-0]",
    "test_a_precision_refusal_rolls_no_die[creature_attack_reaction-1]",
    "test_a_precision_refusal_rolls_no_die[reactive-6]",
}
AC1_CONTROLS: dict[str, tuple[str, ...]] = {
    **{t: k for t, k in rd.AC1_CONTROLS.items() if t not in _DROPPED},
    "test_a_precision_refusal_rolls_no_die[creature_attack_reaction-8]": (
        "creature_attack_reaction",
    ),
    "test_a_precision_refusal_rolls_no_die[reactive-7]": ("reactive",),
    "test_untyping_reactive_restores_the_holds": ("reactive",),
    "test_untyping_the_reaction_responses_restores_the_holds": (
        "creature_attack_reaction",
        "burst_of_ingenuity",
    ),
}
#: The catalogue rows that must have moved (their code now executes).
AC1_EXPECT_MOVED = ("creature_attack_reaction", "reactive", "burst_of_ingenuity")

# --- detection ------------------------------------------------------------
#: Linked test files changed against BASE: sha256 of the reviewed content.
#: Pinned at the content read; how far each was read is stated.
_P = "tests/pipeline/"
_I = "tests/ingestion/mechanical/"
REVIEWED: dict[str, tuple[str, str]] = {
    _I
    + "test_heroic_inspiration_award_on_published_release.py": (
        "d7e5c261f03b84046de7acfdc9ad05abf3a6f7f613706d7d2a5b65bcea53e9ab",
        "C26 -> C27 projection and docstrings only (whole diff read)",
    ),
    "tests/ingestion/mechanical/test_xp_advancement_on_published_release.py": (
        "7375247359833c3cc562d11115f8802e796c46129993d4de0dc4ec4875383328",
        "C26 -> C27 projection and docstrings only (whole diff read)",
    ),
    "tests/ingestion/mechanical/test_reaction_response_facts.py": (
        "bd981c303612c506f7c12f95a76e0922e9457a24873665baaf3e1d4c33226829",
        "schema-39 payload and placement facts (names, docstrings, parameters)",
    ),
    _P
    + "orchestrator/test_order_bonus_turn.py": (
        "4a5c659815e14478cee1cc0c956cff1d0e8db985096bdda44b0559fe7196546a",
        "adapter pin -28 -> -29 only (whole diff read)",
    ),
    _P
    + "rpg/test_bounded_checks.py": (
        "179484c9813cba577a101fa2342b102bd895d2a59f69c00e3b9236150066261b",
        "certificate pins -29 / manifest -21 only (whole diff read)",
    ),
    _P
    + "rpg/test_inspiration_award.py": (
        "663d6ba19270456351f3a5ccd7f4309dd1683599c9b963b89756851fb51af96c",
        "C26 -> C27 selected projection only (whole diff read)",
    ),
    _P
    + "rpg/test_m1_c25_regressions.py": (
        "9ddebe89d9366836301cd8faa0666f0b628cf2c0dfb550123bda38d51a57c49e",
        "selected projection C27; the selected-release test renamed (diff read)",
    ),
    "tests/services/dnd5e_state/test_m1_sheet_legality_repairs.py": (
        "9f2df46b97589d2f088196ac2754bd68d568183b74be3030589e30d4519bcc20",
        "the committed oracle file name -c27 only (whole diff read)",
    ),
    _P
    + "rpg/test_profile_initiative_evidence.py": (
        "2a0efc699356d44a8b27c4b1a431b657c46da75e0cab0f33d7b96f06e6d5eb28",
        "the selected C27 binding; node IDs kept (whole diff read)",
    ),
    _P
    + "rpg/test_m1_creature_provokers.py": (
        "e630784753416ccc27d09089bd37aa0f37796feeba2a3a2dcc1201cfadc30204",
        "the controlled negative removes C27's typed allowance too (diff read)",
    ),
    _P
    + "rpg/test_certification.py": (
        "28fbc7b07a66ffd2e98bc24d04654a4a4081f66e9e8f8b19467fb8594eb1aa5c",
        "C27 selected, C26 superseded (new test names and docstrings)",
    ),
    _P
    + "rpg/test_m1_hit_reactions.py": (
        "7f9f8e6a991b23c8fd58ed65630f8c2e63e2cd10387dfebd1b41fb79da7d74ce",
        "the C27 Parry tests read in full (:780-1335); the held "
        "Reactions' tests by name and docstring",
    ),
    _P
    + "orchestrator/test_parry_turns.py": (
        "8d83e4c10f5278837d23cfc097951f194bff811deca4a106acf29f3828bb77df",
        "the delivered GameMaster Parry (read in full)",
    ),
    _P
    + "orchestrator/test_retaliation_parry_turn.py": (
        "bc6340ce07ff31d6b9ab12a4baa07837a937b6a6c6644feb62904d2cfe37ead1",
        "Retaliation answered by Parry after a pause (read in full)",
    ),
    _P
    + "orchestrator/test_reaction_choice_turns.py": (
        "d31f79aa7622626e55b4bf980013784d409ead946f2c8ed1aab9962f8b4e27ba",
        "delivered Burst choices (module, rig and docstrings read)",
    ),
    _P
    + "orchestrator/test_gamemaster_resume_turn.py": (
        "14f5dd6b918fa2db5ebd2623afb30b446d204cdbd1a2b0767ac6da4f4d3eda52",
        "the resume Turn's GameMaster ask (names and docstrings)",
    ),
    _P
    + "rpg/test_decide_reaction.py": (
        "8875a09e24153173db3c7c6060a9b8e1dfdb6ec1f59f361f73261c067fd79ddf",
        "decide_reaction parser and prompt v51 (names and docstrings)",
    ),
    _P
    + "rpg/test_m1_reactive.py": (
        "8a3adb54da5e27632c9a2a7bf6192f6dfd69fa61c4b9ef6cb20e10ae53eeee5d",
        "Reactive renewal, kept Ready, R4 overrides (names and docstrings)",
    ),
    _P
    + "orchestrator/test_m1_reactive_turn.py": (
        "6524f5a3d1890a19c002815da04c54d385a5319ff099576ebb90cd1c80b5fd04",
        "Reactive through the Turn; unseen ids legacy/hydra/house_ruled_reaction "
        "(docstrings and the parametrize read)",
    ),
    "tests/services/dnd5e_state/test_coordination.py": (
        "aa5b602bd85e61733d6e6fb955e5f5c6552d77070a2f3def8b2e00ec076d2661",
        "the three delivered renewal tests (names and docstrings)",
    ),
    _P
    + "rpg/test_roll_evidence.py": (
        "5a79f7f98fa798174dc290acfa84f5b22a66a0684a667f96c5344d2ec34c9977",
        "proofs after a take (names and docstrings)",
    ),
    _P
    + "rpg/test_ooc_outcomes.py": (
        "940868b6dfa7e469e6d603866dfc4e65e63e03d8c35b7812e7ee0383546e6c44",
        "replies after a take (names and docstrings)",
    ),
    _P
    + "rpg/test_ac1_contributor_comparison.py": (
        "dcf062cf07220b0634cc33075d91a37889fa8c97e8428ff4e1924d601a41a041",
        "the AC1 comparison; its new controls by name and docstring, not the "
        "probe code",
    ),
    _P
    + "rpg/test_burst_of_ingenuity.py": (
        "0e714da71841e511963ad344ae3de3455b9e563eb10512301ca172beb043a512",
        "Burst with sequences on and per-roller range (whole diff read)",
    ),
    _P
    + "rpg/test_m1_gm_contract.py": (
        "3529bf3252a04d7daac8f2d5791753d931bd59293716c7b4d34e42b50c887d45",
        "the v51 reaction_coverage contract and renamed sphinx tests "
        "(whole diff read)",
    ),
    _P
    + "rpg/test_gamemaster_resume.py": (
        "e67bd5c47f77d7cbe4b64a1c396a4030d1effd390d3ed8369f7997c5d6221e1a",
        "SequenceDice GameMaster asks, the two-ask replay read in full; the "
        "rest by name and docstring",
    ),
    _P
    + "rpg/test_reaction_choices.py": (
        "5b8dd24993dd31874cef32a38668bea43211fc77904603a290b8ffd9bfd3a2f4",
        "the responder and bound families; the range test read in full, the "
        "rest by name and docstring",
    ),
}
REVIEWED |= {
    _P
    + "orchestrator/test_reaction_spend_replay_turn.py": (
        "5153fc412fbd2d1bb003e96f7783989b20ad59792397e8d2ed5e0699754d4005",
        "new (#262): a Parry take kept across a durable replay (read in full)",
    ),
    _P
    + "rpg/test_reaction_question_budget.py": (
        "53bd260671d14dc55e192085bf744e090e881389653bd90538d211c4e4508516",
        "new (#262): questions bounded by rolls drawn (read in full)",
    ),
}
#: The AC1 catalogue the notes rest on, in the working tree: the #262 head's
#: with the ``reactive`` and ``burst_of_ingenuity`` findings restated (only
#: those two ``finding`` fields differ); its three Reaction rows read.
AC1_CATALOGUE_SHA: str | None = (
    "ea8033f8aaeb9a6b5f0f96bbb5ac25bb5087688abbd1c5d3a4ca979a765c08ea"
)
#: New test files (untracked, or staged new in the shared index) no row
#: links, and why.
UNLINKED_FILES: dict[str, str] = {
    "tests/pipeline/rpg/test_c27_certification.py": (
        "the certification tests; gate evidence, not row evidence"
    ),
    "tests/pipeline/rpg/test_c27_release.py": (
        "the release carrier and stale templates; gate evidence"
    ),
}
#: Collected nodes in new files, or new test functions in changed linked
#: files, that no row links, and why.
_CERT = "tests/pipeline/rpg/test_certification.py::"
_CERT_WHY = "the C27 succession gate evidence, not row evidence"
UNLINKED_NODES: dict[str, str] = {
    _CERT
    + "test_every_executable_operation_certifies_on_the_selected_c27_successor": (
        _CERT_WHY
    ),
    _CERT + "test_only_the_eight_c27_records_are_stale_from_c26": _CERT_WHY,
    **{
        _CERT + f"test_the_superseded_c26_successor_is_refused[{op}]": _CERT_WHY
        for op in (
            "begin_turn",
            "close_door",
            "creature_attack",
            "creature_move",
            "creature_save_effect",
            "creature_species",
            "death_saving_throw",
            "decline_reaction",
            "difficulty_check",
            "end_encounter",
            "end_turn",
            "fixed_dc_check",
            "initiative",
            "join_encounter",
            "knockout_recovery",
            "leave_encounter",
            "rage",
            "ready",
            "rest",
            "stabilize",
            "stable_recovery",
            "start_encounter",
            "tool_check",
            "weapon_attack",
        )
    },
    "tests/pipeline/rpg/test_m1_c25_regressions.py::test_the_selected_release_is_c27": (
        "the selected-release pin; its C26 predecessor was unlinked"
    ),
}
