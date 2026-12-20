"""Reviewed data for the M1 damage-reporting and award-delivery inventory
refresh (CRD Issue 15d, #231): what ``refresh.py`` changes, and why. Data
only.

Still the recorded C25. Only the adapter moves, to ``15b-d20-24``
(``recert.py``: no fact, operation, governing set, pin or exclusion moved, so
the manifest stays ``15b-manifest-18``). No generated row field moves, no
proof is minted, and no disposition changes.

Behaviour sources (peers' working tree on ``5d2d3a96``):
``../m1-damage/README.md`` (both #256 P2 findings: the damage line's actor
identity and the roll before a save), ``../m1-delivery/award.md`` (the award
across interrupted moves, and a fall sequence's wording after a hidden
spend), ``../m1-owner-play/README.md`` (the scripted hands-on runner).

Everything the previous refresh declared stays declared: its diagnostics,
negatives and unlinked IDs are carried (``../m1-integrated-inventory/``).

Fragments are ASCII and never span the release label.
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


#: The previous refresh's data (carried declarations).
prev = _load(
    "integrated_refresh_data",
    Path(__file__).resolve().parents[1]
    / "m1-integrated-inventory"
    / "integrated_refresh.py",
)

BASE = "5d2d3a96"
#: (rows, linked IDs, guarded rows) of the inventory at ``BASE`` (#256).
BASE_COUNTS = (5803, 1474, 90)
VERSION_CHANGE = {"adapter_version": ("15b-d20-23", "15b-d20-24")}

TAG = "M1 damage reporting, adapter 15b-d20-24"

DWARF = "character_origins.dwarf/dwarven_resilience"
GAINING = "play.d20_tests/gaining_heroic_inspiration"
ONLY_ONE = "play.d20_tests/only_one_heroic_inspiration"

DR = "tests/pipeline/rpg/test_damage_reporting_m1.py::"
WD = "tests/pipeline/orchestrator/test_writer_damage_views_turn.py::"
AI = "tests/pipeline/orchestrator/test_award_interrupted_move_turn.py::"
HT = "tests/pipeline/orchestrator/test_heroic_inspiration_award_turn.py::"
OWNER = "tests/ingestion/mechanical/test_m1_owner_play.py::"


def _p(prefix: str, name: str, *params: str) -> list[str]:
    return [f"{prefix}{name}[{p}]" for p in params] or [prefix + name]


NOTE_EDITS: dict[str, list[tuple[str, str, str]]] = {}

#: Hand-written sentences appended to a row's note.
APPENDS: dict[str, str] = {
    DWARF: (
        f"Since the {TAG} (#256 P2): a Poison Breath on a Dwarf is halved by a "
        "successful save before its Poison Resistance halves it again (10, "
        "then 5, then 2), and a failed save takes the Resistance alone (10, "
        "then 5); the record keeps the roll before the save. The scripted "
        "hands-on runner of the M1 playtest story (review-15d-m1/m1-owner-play/) "
        "plays the same Bite on the served app with the default choices: a "
        "product-path diagnostic, not the Owner's playtest or acceptance."
    ),
    GAINING: (
        f"Since the {TAG}, through delivered interrupted moves (an Opportunity "
        "Attack asking keep going?): the award lands once, on the final "
        "delivery, never on the announce Turn or a later pause; a failed final "
        "delivery rolls back and the retry awards once; a hidden spend inside "
        "the move is followed by a neutral award and a shown one by a gained "
        "one. A fall's own sequence after a hidden spend in its announce Turn "
        "words the award neutrally. Open (fails closed before any die): an "
        "award beside a contest."
    ),
    ONLY_ONE: (
        f"A duplicate from an award delivered after an interrupted move's later "
        f"pause is lost too ({TAG})."
    ),
}

#: IDs added to each refreshed row's proof.
ADDED: dict[str, list[str]] = {
    DWARF: [
        *_p(
            DR,
            "test_a_resisted_breath_names_the_roll_the_save_and_the_resistance",
            "failed-save",
            "successful-save",
        ),
        OWNER + "test_the_owner_playtest_plays_through_with_default_choices",
    ],
    GAINING: [
        AI + "test_a_checkpointed_move_gives_the_award_once_on_its_final_delivery",
        AI + "test_a_failed_final_delivery_rolls_back_and_the_retry_awards_once",
        AI + "test_a_later_pause_gives_nothing_and_the_final_delivery_gives_it_once",
        AI + "test_a_hidden_spend_in_the_move_is_followed_by_a_neutral_award",
        AI + "test_a_shown_spend_in_the_move_is_followed_by_a_gained_award",
        HT + "test_a_fall_sequence_after_a_hidden_spend_tells_the_award_neutrally",
    ],
    ONLY_ONE: [
        AI + "test_a_later_pause_gives_nothing_and_the_final_delivery_gives_it_once",
    ],
}

MINTED: dict[str, str] = {}
AC1_NEW: dict[str, str] = {}
AC1_CONTROLS_NEW: dict[str, tuple[str, ...]] = {}
DROPPED: dict[str, str] = {}
NEGATIVES: dict[str, str] = dict(prev.NEGATIVES)
DIAGNOSTICS: dict[str, str] = dict(prev.DIAGNOSTICS)

_PRESENTATION = (
    "#256 P2 presentation regression (whose damage and Hit Points the Writer "
    "is handed, and the roll before a save): it proves the Writer view, not a "
    "rule; every play.damage_and_healing row it touches is open and unproved, "
    "and this refresh mints none"
)
#: Not linked, stated (the previous refresh's carried).
UNLINKED: dict[str, str] = {
    **prev.UNLINKED,
    **{
        DR + name: _PRESENTATION
        for name in (
            "test_an_area_hit_tells_only_the_actors_damage_and_hit_points",
            "test_an_ally_only_hit_tells_the_writer_no_damage",
            "test_a_hidden_hit_tells_the_writer_nothing",
            "test_no_actor_tells_no_damage",
            "test_a_failed_save_takes_the_roll_in_full",
            "test_repeated_hits_each_tell_their_own_before_and_after",
            "test_temporary_hit_points_that_absorb_a_hit_are_told",
            "test_temporary_hit_points_spent_before_hit_points_are_told",
            "test_a_drop_to_zero_says_unconscious",
            "test_massive_damage_says_the_character_dies",
            "test_damage_at_zero_tells_the_failed_death_save",
        )
    },
    "tests/pipeline/rpg/test_falls.py::"
    "test_a_fall_into_temporary_hit_points_tells_both": _PRESENTATION,
}
