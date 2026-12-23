"""CRD Issue 15d review correction: a creature's Initiative is the roll with
the modifier its stat block prints (C11's ``CreatureInitiativeFact``), at
Initiative and when it joins at the start of a round. The modifier is used as
recorded, never rebuilt from Dexterity, and the printed score never stands in
for the roll. The four stat blocks that print no Initiative entry are placed
by the spell that creates them and are never rolled in
(``test_created_creature_turns.py``).
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any
from uuid import uuid4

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
#: Sensitivity C11 typed, and the three the recorded C12 typed.
SUNLIGHT = {
    "monsters.drider.drider",
    "monsters.kobold.kobold_warrior",
    "monsters.shadow.shadow",
    "monsters.specter.specter",
    "monsters.vampires.vampire",
    "monsters.vampires.vampire_spawn",
    "monsters.wight.wight",
    "monsters.wraith.wraith",
}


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
        # printed -2 (13): no trait grants Advantage, and the score is unused
        (GRAY_OOZE, -2, 13),
        # printed +7 (22 = 10 + 7 + 5): "The stalker has the Invisible
        # condition" (monsters-A-Z.md:10103), so Advantage on Initiative
        # (rules-glossary.md:992), read from the typed trait, not the score
        (INVISIBLE_STALKER, 7, 22),
    ],
)
def test_a_creature_rolls_its_printed_modifier_at_initiative_and_on_joining(
    template: str, modifier: int, score: int
) -> None:
    die = "2d20kh1" if template == INVISIBLE_STALKER else "1d20"
    printed = _printed(template)
    assert (printed.modifier, printed.score) == (modifier, score)
    wizard, creature = _attacker(), _creature(template)

    dice = _dice(10)
    started = _resolve(wizard, _start([creature]), dice, creature)
    # The printed modifier, never the static score.
    assert dice.calls == [die]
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
    assert dice.calls == [die]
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
def test_its_creating_spell_places_it_on_its_creators_count(
    template: str, spell: str
) -> None:
    """With its origin and creator recorded, the creating spell's printed
    placement is executed: the creator's count, and no die of its own
    (``test_created_creature_turns.py`` holds each placement's order). The
    steed enters only while its creator has the Incapacitated condition:
    whether it is ridden is not recorded."""
    from tests.pipeline.rpg.test_created_creature_turns import _incapacitated

    steed = spell == "spells.find_steed"
    wizard = _incapacitated() if steed else _attacker()
    creature = _creature(template)
    state = creature.stored.state.model_copy(
        update={
            "summon": SummonOrigin(
                source=GrantSource(record_key=spell, component_key="effect"),
                summoner_subject=wizard.subject_id,
            )
        }
    )
    summoned = dataclasses.replace(
        creature, stored=dataclasses.replace(creature.stored, state=state)
    )
    dice = _dice(10)
    record = _resolve(wizard, _start([wizard, summoned]), dice, summoned)
    # The wizard's alone (with Disadvantage while Incapacitated).
    assert dice.calls == ["2d20kl1" if steed else "1d20"]
    totals = dict(_order(record))
    assert totals[str(summoned.subject_id)] == totals[str(wizard.subject_id)]


#: The eight sunlight profiles enter in the shade: the GameMaster's call.
_SHADE = {"exposure": "none", "basis": "Under the forest canopy at dusk."}


#: Printed, and no newcomer: "HP Half the HP maximum of its summoner"
#: (``magic-items.md``:2954), a creation by the Mysterious Deck's card that
#: is not executed. It enters as a continuing creature with recorded Hit
#: Points.
AVATAR = "magic_items.mysterious_deck.avatar_of_death"


def _entry(operation: str, wizard: Any, new: Any) -> Any:
    """*new* entering as a newcomer, read from its stat block at entry; the
    Avatar of Death as the continuing creature it alone can be."""
    if new.template == AVATAR:
        creature, newcomers = _creature(AVATAR), []
    else:
        creature = encounters.newcomer(uuid4(), new, wizard)
        newcomers = [new.model_dump(mode="json")]
    proposal = (
        _start([wizard, creature])
        if operation == "start_encounter"
        else _join([creature], [wizard, creature])
    )
    assert proposal.encounter is not None
    ref = {"kind": "creature", "subject_id": str(creature.subject_id)}
    lit = new.template in SUNLIGHT
    return creature, proposal.model_copy(
        update={
            "encounter": type(proposal.encounter).model_validate(
                {
                    **proposal.encounter.model_dump(mode="json"),
                    "newcomers": newcomers,
                    "sunlight": [{"subjects": [ref], **_SHADE}] if lit else [],
                }
            )
        }
    )


@pytest.mark.parametrize("operation", ["start_encounter", "join_encounter"])
def test_every_printed_profile_rolls_its_printed_modifier_through_the_adapter(
    operation: str,
) -> None:
    """All 332 printed profiles enter a legal encounter with the Sojourner's
    wizard through the production adapter (``resolve_roll``), each instance
    made as production makes a newcomer's (its printed Hit Points, nothing
    spent): one d20 each (the Invisible Stalker two, keeping the higher, for
    its standing Invisible), the recorded total its face plus exactly its
    printed modifier, and nothing refused. The eight whose roll turns on
    sunlight enter with the GameMaster's determination."""
    index = real_index()
    printed = [
        key
        for key in sorted(index.records)
        if index.kind(key) is RecordKind.CREATURE and key not in UNPRINTED
    ]
    assert len(printed) == 332
    adapter = D20RulesSystemAdapter()
    wrong: dict[str, object] = {}
    wizard = _attacker()
    for key in printed:
        modifier = _printed(key).modifier
        assert modifier is not None
        joining = operation == "join_encounter"
        dice = _dice(*([7] if joining else [12, 7]))
        new = encounters.NewCombatant.model_validate(
            {
                "subject": {"kind": "creature", "subject_id": str(uuid4())},
                "name": key,
                "template": key,
            }
        )
        try:
            creature, proposal = _entry(operation, wizard, new)
            record = adapter.resolve_roll(
                proposal,
                wizard,
                None,
                dice,
                False,
                _subjects(creature),
                _fight((wizard, 30)) if joining else None,
            )
        except AdjudicationRefusal as refusal:
            wrong[key] = refusal
            continue
        event = record.encounter_event
        totals = {str(p.subject.subject_id): p.total for p in event.order}
        mine = [r for r in json.loads(record.modifiers_json)["rolls"] if r["templates"]]
        got = (
            dice.calls[-1],
            totals[str(creature.subject_id)],
            [r["modifier"] for r in mine],
        )
        die = "2d20kh1" if key == INVISIBLE_STALKER else "1d20"
        if got != (die, 7 + modifier, [modifier]):
            wrong[key] = got
    assert wrong == {}


def test_the_avatar_of_death_is_no_newcomer_for_want_of_hit_points() -> None:
    """Its Hit Points are its summoner's, halved: a newcomer read from the
    stat block alone refuses before any die, with that reason."""
    new = encounters.NewCombatant.model_validate(
        {
            "subject": {"kind": "creature", "subject_id": str(uuid4())},
            "name": "Avatar",
            "template": AVATAR,
        }
    )
    with pytest.raises(AdjudicationRefusal, match="Hit Points") as caught:
        encounters.newcomer(uuid4(), new, _attacker())
    assert caught.value.kind is RefusalKind.MISSING_AUTHORITY


def test_every_stat_block_is_accounted_for_and_the_inventory_agrees() -> None:
    """All 336 profiles: 332 print an Initiative entry (eight of them roll it
    once their sunlight exposure is determined), the four unprinted ones are
    the spells' own creatures, and the checked-in inventory says the same."""
    index = real_index()
    found: dict[str, set[str]] = {
        "admitted": set(),
        "sunlight": set(),
        "unprinted": set(),
    }
    for key in sorted(index.records):
        if index.kind(key) is not RecordKind.CREATURE:
            continue
        if _printed(key).modifier is None:
            found["unprinted"].add(key)
        elif encounters.sunlight_bearing(index, key):
            found["sunlight"].add(key)
        else:
            found["admitted"].add(key)
    assert found["unprinted"] == set(UNPRINTED)
    assert found["sunlight"] == SUNLIGHT
    assert len(found["admitted"]) == 324

    rows = json.loads(INVENTORY_PATH.read_text(encoding="utf-8"))["rows"]
    recorded = {
        r["id"]: r["initiative"]
        for r in rows
        if r["kind"] == "creature" and r["component"] is None
    }
    assert recorded == {key: kind for kind, keys in found.items() for key in keys}
