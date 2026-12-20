"""#231 M1 playtest visibility (gaps.md 3 and 4): what the Writer is handed
of a shown Initiative entry and of the player character's own damage, and
what stays private (hidden rolls, unseen combatants, a creature's damage and
Hit Points)."""

from __future__ import annotations

import json
from uuid import UUID, uuid4

from afterworlds.models.rpg import (
    ResolvedAdjudicationRecord,
    RollVisibility,
    SheetEffect,
)
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter, own_damage
from tests.pipeline.rpg.test_encounters import (
    GOBLIN,
    WOLF,
    _attacker,
    _creature,
    _dice,
    _resolve,
    _start,
)

ADAPTER = D20RulesSystemAdapter()


def _started() -> ResolvedAdjudicationRecord:
    wizard, goblin, wolf = _attacker(), _creature(GOBLIN), _creature(WOLF)
    return _resolve(
        wizard, _start([wizard, goblin, wolf]), _dice(7, 15, 12), goblin, wolf
    )


def test_an_unseen_combatant_is_left_out_of_the_rolls_and_the_order() -> None:
    record = _started()
    facts = json.loads(record.modifiers_json)
    facts["rolls"][1]["unseen"] = True  # the goblin's 15 + 2
    unseen = record.model_copy(update={"modifiers_json": json.dumps(facts)})
    summary = ADAPTER.to_writer_view(unseen).player_facing_summary
    assert "17" not in summary
    assert summary == (
        "Combat begins. Initiative: you 9, another creature 14. Acting order: "
        "another creature (14), you (9)."
    )


def test_a_hidden_entry_tells_the_writer_nothing() -> None:
    hidden = _started().model_copy(update={"visibility": RollVisibility.HIDDEN})
    view = ADAPTER.to_writer_view(hidden)
    assert (view.check_label, view.player_facing_summary) == (
        "",
        "The scene continues.",
    )


def _hit(
    damage: dict[str, object], *effects: SheetEffect
) -> ResolvedAdjudicationRecord:
    return ResolvedAdjudicationRecord(
        check_label="Bite",
        visibility=RollVisibility.SHOWN,
        expression="1d20+4",
        raw_rolls=(15,),
        modifiers_json=json.dumps(
            {"operation": "creature_attack", "entry": "Bite", "damage": [damage]}
        ),
        total=19,
        outcome="success",
        sheet_effects=effects,
        source="ai",
        gm_cheating_at_roll=False,
    )


ME = uuid4()


def _hp(value: int, kind: str, subject: UUID = ME) -> SheetEffect:
    return SheetEffect(
        target="current_hp",
        operation="set",
        value_json=json.dumps(value),
        subject_kind=kind,  # type: ignore[arg-type]
        subject_id=subject,
    )


def test_the_characters_resisted_hit_names_the_resistance_and_hit_points() -> None:
    record = _hit(
        {
            "rolled": 6,
            "taken": 5,
            "responses": ["resistance"],
            "outcome": "damaged",
            "hit_points_before": 12,
            "character_id": str(ME),
        },
        _hp(7, "character"),
    )
    summary = ADAPTER.to_writer_view(record, ME).player_facing_summary
    assert summary == (
        "Bite: rolled 19, — success. You took 5 damage (rolled 6; Resistance "
        "applied). Your Hit Points: 12 → 7."
    )
    # A paused Turn's delivery rebuilds the record from its stored JSON.
    rebuilt = ResolvedAdjudicationRecord.model_validate(record.model_dump(mode="json"))
    assert ADAPTER.to_writer_view(rebuilt, ME).player_facing_summary == summary
    # Another character's view of the same record has no "you" in it.
    assert ADAPTER.to_writer_view(record, uuid4()).player_facing_summary == (
        "Bite: rolled 19, — success"
    )


def test_a_creatures_damage_and_hit_points_never_reach_the_writer() -> None:
    creature = uuid4()
    record = _hit(
        {"rolled": 9, "taken": 9, "responses": [], "outcome": "damaged"},
        _hp(3, "creature", creature),
    )
    assert own_damage(record, ME) == own_damage(record, creature) == []
    assert ADAPTER.to_writer_view(record, ME).player_facing_summary == (
        "Bite: rolled 19, — success"
    )
