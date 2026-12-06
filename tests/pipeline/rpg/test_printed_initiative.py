"""CRD Issue 15d review correction: a creature's Initiative is the roll with
the modifier its stat block prints (C11's ``CreatureInitiativeFact``), at
Initiative and when it joins at the start of a round. The modifier is used as
recorded, never rebuilt from Dexterity, and the printed score never stands in
for the roll. The four stat blocks that print no Initiative entry are placed
by the spell that creates them and are never rolled in.
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    CreatureAbilityScoreFact,
    CreatureInitiativeFact,
    RecordKind,
)
from afterworlds.models.dnd5e_state import GrantSource, SummonOrigin
from afterworlds.pipeline.rpg import encounters
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.defense import facts_of
from afterworlds.pipeline.rpg.srd_inventory import INVENTORY_PATH
from tests.pipeline.rpg.test_encounters import (
    _dice,
    _fight,
    _join,
    _order,
    _refused,
    _resolve,
    _start,
    _subjects,
)
from tests.pipeline.rpg.test_weapon_attacks import _attacker, _creature
from tests.services.dnd5e_state.builders import real_index

ARCHMAGE = "monsters.mages.archmage"
ABOLETH = "monsters.aboleth.aboleth"
GRAY_OOZE = "monsters.gray_ooze.gray_ooze"
INVISIBLE_STALKER = "monsters.invisible_stalker.invisible_stalker"

#: The stat blocks that print no Initiative entry, each with the component
#: of the spell that creates it and states when it acts.
UNPRINTED = {
    "spells.animate_objects.animated_object": "spells.animate_objects",
    "spells.find_steed.otherworldly_steed": "spells.find_steed",
    "spells.giant_insect.giant_insect": "spells.giant_insect",
    "spells.summon_dragon.draconic_spirit": "spells.summon_dragon",
}
#: Printed, and rolled once the GameMaster has determined whether the creature
#: is in sunlight (``test_sunlight_at_entry.py``): the five whose Sunlight
#: Sensitivity is a typed Disadvantage, and the three whose sunlight penalty
#: is still prose and so roll only out of sunlight.
SUNLIGHT = {
    "monsters.drider.drider",
    "monsters.kobold.kobold_warrior",
    "monsters.specter.specter",
    "monsters.wight.wight",
    "monsters.wraith.wraith",
}
SUNLIGHT_GUARDED = set(encounters.SUNLIGHT_PROSE_BOUND)


def _printed(template: str) -> CreatureInitiativeFact:
    (fact,) = (
        f
        for f in facts_of(real_index(), template)
        if isinstance(f, CreatureInitiativeFact)
    )
    return fact


def _dexterity(template: str) -> int:
    (row,) = (
        f
        for f in facts_of(real_index(), template)
        if isinstance(f, CreatureAbilityScoreFact)
        and f.ability is AbilityScore.DEXTERITY
    )
    return row.modifier if row.modifier is not None else (row.score - 10) // 2


def _roll(record: Any) -> dict[str, Any]:
    (roll,) = json.loads(record.modifiers_json)["rolls"]
    return dict(roll)


@pytest.mark.parametrize(
    ("template", "modifier", "score"),
    [
        (ARCHMAGE, 7, 17),  # Dexterity +2
        (ABOLETH, 7, 17),  # Dexterity -1
        (GRAY_OOZE, -2, 13),  # printed -2 (13), as recorded
        (INVISIBLE_STALKER, 7, 22),  # printed +7 (22), as recorded
    ],
)
def test_a_creature_rolls_its_printed_modifier_at_initiative_and_on_joining(
    template: str, modifier: int, score: int
) -> None:
    printed = _printed(template)
    assert (printed.modifier, printed.score) == (modifier, score)
    wizard, creature = _attacker(), _creature(template)

    dice = _dice(10)
    started = _resolve(wizard, _start([creature]), dice, creature)
    # One d20 and the printed modifier: never the static score, and no
    # Advantage read into an unusual one.
    assert dice.calls == ["1d20"]
    assert _order(started) == [(str(creature.subject_id), 10 + modifier)]
    assert _roll(started)["breakdown"] == {"initiative_modifier": modifier}

    dice = _dice(10)
    joined = D20RulesSystemAdapter().resolve_roll(
        _join([creature], [wizard, creature]),
        wizard,
        None,
        dice,
        False,
        _subjects(creature),
        _fight((wizard, 30)),
    )
    assert dice.calls == ["1d20"]
    event = joined.encounter_event
    assert event is not None and event.kind == "join"
    assert [(str(p.subject.subject_id), p.total) for p in event.order] == [
        (str(wizard.subject_id), 30),
        (str(creature.subject_id), 10 + modifier),
    ]
    assert _roll(joined)["modifier"] == modifier


def test_the_ordinary_cases_are_not_dexterity_readings() -> None:
    """The modifier used is the printed one where the two differ."""
    assert (_dexterity(ARCHMAGE), _dexterity(ABOLETH)) == (2, -1)
    index = real_index()
    differing = [
        key
        for key in index.records
        if index.kind(key) is RecordKind.CREATURE
        and _printed(key).modifier not in (None, _dexterity(key))
    ]
    assert len(differing) == 110 and {ARCHMAGE, ABOLETH} <= set(differing)


@pytest.mark.parametrize("template", sorted(UNPRINTED))
@pytest.mark.parametrize("operation", ["start_encounter", "join_encounter"])
def test_a_stat_block_with_no_printed_initiative_is_never_rolled_in(
    template: str, operation: str
) -> None:
    """Both entry points refuse before any die, with the reason that is
    this stat block's own: an instance the engine holds on the missing
    entry, and a narrated one (a ``newcomer``) earlier still, since its
    printed Hit Points are not a number either."""
    assert _printed(template) == CreatureInitiativeFact(modifier=None, score=None)
    wizard, creature = _attacker(), _creature(template)
    proposal = (
        _start([wizard, creature])
        if operation == "start_encounter"
        else _join([creature], [wizard, creature])
    )
    detail = _refused(RefusalKind.UNSUPPORTED_CAPABILITY, wizard, proposal, creature)
    assert "prints no Initiative entry" in detail
    assert "does not roll Initiative as an ordinary combatant" in detail
    with pytest.raises(AdjudicationRefusal, match="Hit Points"):
        encounters.newcomer(
            creature.stored.story_id,
            encounters.NewCombatant.model_validate(
                {
                    "subject": {
                        "kind": "creature",
                        "subject_id": str(creature.subject_id),
                    },
                    "name": "Summoned",
                    "template": template,
                }
            ),
            wizard,
        )


@pytest.mark.parametrize(("template", "spell"), sorted(UNPRINTED.items()))
def test_its_creating_effect_places_it_and_that_refusal_comes_first(
    template: str, spell: str
) -> None:
    """With its origin recorded, the creating spell's printed placement is
    what refuses: specific timing is preserved and not replaced by a roll."""
    creature = _creature(template)
    state = creature.stored.state.model_copy(
        update={
            "summon": SummonOrigin(
                source=GrantSource(record_key=spell, component_key="effect")
            )
        }
    )
    summoned = dataclasses.replace(
        creature, stored=dataclasses.replace(creature.stored, state=state)
    )
    wizard = _attacker()
    detail = _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY, wizard, _start([wizard, summoned]), summoned
    )
    assert f"was created by {spell}, which places its turn" in detail


def test_every_stat_block_is_accounted_for_and_the_inventory_agrees() -> None:
    """All 336 profiles through the code path both entry points share: 332
    roll exactly their printed modifier (eight of them once their sunlight
    exposure is determined), the four unprinted ones refuse and nothing else
    does, and the checked-in inventory says the same."""
    index = real_index()
    found: dict[str, set[str]] = {
        "admitted": set(),
        "sunlight": set(),
        "sunlight_guarded": set(),
        "unprinted": set(),
    }
    for key in sorted(index.records):
        if index.kind(key) is not RecordKind.CREATURE:
            continue
        creature = _creature(key)
        ref = encounters.SubjectRef(kind="creature", subject_id=creature.subject_id)
        try:
            group = encounters._creature((ref,), creature, False)  # noqa: SLF001
        except AdjudicationRefusal as refusal:
            assert refusal.kind is RefusalKind.UNSUPPORTED_CAPABILITY, key
            assert "prints no Initiative entry" in refusal.detail, refusal
            found["unprinted"].add(key)
            continue
        assert group.modifier == _printed(key).modifier, key
        assert group.expression == "1d20", key
        assert encounters.sunlight_bearing(index, key) == bool(
            group.in_sunlight or group.sunlight_untyped
        )
        found[
            (
                "sunlight"
                if group.in_sunlight
                else "sunlight_guarded" if group.sunlight_untyped else "admitted"
            )
        ].add(key)
    assert found["unprinted"] == set(UNPRINTED)
    assert found["sunlight"] == SUNLIGHT
    assert found["sunlight_guarded"] == SUNLIGHT_GUARDED
    assert len(found["admitted"]) == 324

    rows = json.loads(INVENTORY_PATH.read_text(encoding="utf-8"))["rows"]
    recorded = {
        r["id"]: r["initiative"]
        for r in rows
        if r["kind"] == "creature" and r["component"] is None
    }
    assert recorded == {key: kind for kind, keys in found.items() for key in keys}
