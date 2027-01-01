"""#231 M2 (owner playtest, run3): the Writer's Initiative line tells only the
hero as "you"; each GameMaster-run companion by its public name, on the
selected C28 release. No internal id reaches the line, an unseen combatant
stays out of it, and a record from before companions were named still reads
safely."""

from __future__ import annotations

import json
from dataclasses import replace
from typing import Any
from uuid import uuid4

from afterworlds.models.enums import RollVisibility
from afterworlds.models.rpg import ResolvedAdjudicationRecord
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter, initiative_line
from afterworlds.services.companions import treatment_of
from afterworlds.services.dnd5e_state.turn import TurnCharacter
from tests.pipeline.rpg.test_encounters import _start
from tests.pipeline.rpg.test_m2_alert import _hero, _Script
from tests.pipeline.rpg.test_relentless_persistent_rage import _wolf


def _named(name: str) -> TurnCharacter:
    base = _hero(held=False)
    return replace(
        base,
        stored=replace(base.stored, sheet_id=uuid4(), character_name=name),
        zero_hit_point_treatment=treatment_of("character"),
    )


def _party() -> tuple[TurnCharacter, TurnCharacter, TurnCharacter, Any]:
    return _hero(held=False), _named("Wren"), _named("Oska"), _wolf()


def _record(combatants: list[Any], unseen: bool = False) -> ResolvedAdjudicationRecord:
    """*unseen*: the last combatant (a creature) is unseen by the party."""
    hero = combatants[0]
    subjects = {
        (
            "character" if isinstance(c, TurnCharacter) else "creature",
            str(c.subject_id),
        ): c
        for c in combatants[1:]
    }
    proposal = _start(combatants)
    assert proposal.encounter is not None
    if unseen:
        selection = proposal.encounter.model_copy(
            update={"unseen": proposal.encounter.combatants[-1:]}
        )
        proposal = proposal.model_copy(update={"encounter": selection})
    adapter = D20RulesSystemAdapter()
    adapter.require_supported(proposal, hero, subjects)
    # Distinct faces, so no tie and no swap question.
    dice = _Script([15, 12, 9, 6], [])
    return adapter.resolve_roll(proposal, hero, None, dice, False, subjects)


def _ids(*characters: Any) -> list[str]:
    return [str(c.subject_id) for c in characters]


def test_only_the_hero_is_you_and_companions_go_by_their_names() -> None:
    hero, wren, oska, wolf = _party()
    record = _record([hero, wren, oska, wolf])
    line = D20RulesSystemAdapter().to_writer_view(record, hero.subject_id)
    told = line.player_facing_summary
    initiative, acting = told.split(" Acting order: ")
    assert initiative.count("you ") == 1
    assert "Wren " in initiative and "Oska " in initiative
    assert acting.count("you (") == 1
    assert "Wren (" in acting and "Oska (" in acting
    assert not any(i in told for i in _ids(hero, wren, oska, wolf))
    # The audit row names each companion by its sheet, never the hero.
    named = json.loads(record.modifiers_json)["companions"]
    assert named == [
        {"subject_id": str(wren.subject_id), "name": "Wren"},
        {"subject_id": str(oska.subject_id), "name": "Oska"},
    ]


def test_an_unseen_combatant_stays_out_of_the_named_line() -> None:
    hero, wren, oska, wolf = _party()
    record = _record([hero, wren, oska, wolf], unseen=True)
    told = initiative_line(record, hero.subject_id)
    assert told is not None
    initiative, acting = told.split(" Acting order: ")
    assert "another creature" not in told
    assert len(initiative.split(", ")) == 3 and len(acting.split(", ")) == 3
    assert initiative.endswith("Initiative: you 17, Wren 14, Oska 11.")
    assert acting == "you (17), Wren (14), Oska (11)."


def test_a_hero_alone_logs_as_before() -> None:
    hero, wolf = _hero(held=False), _wolf()
    record = _record([hero, wolf])
    assert "companions" not in json.loads(record.modifiers_json)
    told = initiative_line(record, hero.subject_id)
    assert told == (
        "Combat begins. Initiative: you 17, another creature 14. "
        "Acting order: you (17), another creature (14)."
    )


def test_a_record_from_before_names_no_companion_but_never_calls_it_you() -> None:
    hero, wren, oska, wolf = _party()
    record = _record([hero, wren, oska, wolf])
    facts = json.loads(record.modifiers_json)
    del facts["companions"]
    old = record.model_copy(update={"modifiers_json": json.dumps(facts)})
    told = initiative_line(old, hero.subject_id)
    assert told is not None
    initiative, acting = told.split(" Acting order: ")
    assert initiative.count("you ") == 1 and initiative.count("a companion ") == 2
    assert acting.count("you (") == 1 and acting.count("a companion (") == 2
    assert not any(i in told for i in _ids(hero, wren, oska, wolf))


def test_a_hidden_start_still_tells_nothing() -> None:
    hero, wren, oska, wolf = _party()
    record = _record([hero, wren, oska, wolf]).model_copy(
        update={"visibility": RollVisibility.HIDDEN}
    )
    view = D20RulesSystemAdapter().to_writer_view(record, hero.subject_id)
    assert view.player_facing_summary == "The scene continues."
