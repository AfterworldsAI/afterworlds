"""CRD Issue 15d (#231 M1): a stat block's standing condition on attacks.

The Invisible Stalker "has the Invisible condition" (``monsters-A-Z.md``:10103),
bound in C26 as a ``CreatureConditionGrantFact``. Recorded or not, its
Invisible reaches the attacks' shared condition reader (``attacks._conditions``,
both directions, both routes) and is read as a recorded Invisible is.

Under C29 (#231 M2) the senses are typed, so that Invisible is no longer
refused as untyped sight: Invisible's attack rolls apply wherever the other
creature can't see it (``glossary.invisible/attacks_affected``, with
``play.combat/unseen_target``), and a creature whose Blindsight reaches it
sees it and attacks plainly. The test names are M1's proof IDs and stay.
Nothing is stored.
"""

from __future__ import annotations

import dataclasses
import json

import pytest

from afterworlds.ingestion.mechanical.representation import ConditionKind, RollActor
from afterworlds.models.dnd5e_state import ConditionInstance, GrantSource, SenseGrant
from afterworlds.pipeline.rpg import attacks, encounters
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.services.dnd5e_state.turn import TurnCreature
from tests.pipeline.rpg.test_creature_attacks import _bite, _medium_wizard
from tests.pipeline.rpg.test_weapon_attacks import (
    CLUB,
    _attacker,
    _creature,
    _dice,
    _proposal,
    _refused,
    _run,
)

STALKER = "monsters.invisible_stalker.invisible_stalker"
INVISIBLE = "glossary.invisible/attacks_affected"
UNSEEN = "play.combat/unseen_target"
#: What an attack on an Invisible creature its attacker can't see records.
UNSEEN_INVISIBLE = [INVISIBLE, UNSEEN]


def _subjects(*creatures: TurnCreature) -> dict[tuple[str, str], TurnCreature]:
    return {("creature", str(c.subject_id)): c for c in creatures}


def _with(creature: TurnCreature, condition: ConditionKind) -> TurnCreature:
    instance = ConditionInstance(
        instance_id=f"m1-standing-{condition.value}",
        condition=condition,
        visibility="visible",  # type: ignore[arg-type]
    )
    state = creature.stored.state.model_copy(update={"conditions": (instance,)})
    return dataclasses.replace(
        creature, stored=dataclasses.replace(creature.stored, state=state)
    )


def _sources(record: object) -> tuple[list[str], list[str]]:
    m = json.loads(record.modifiers_json)  # type: ignore[attr-defined]
    return m["advantage_sources"], m["disadvantage_sources"]


def _club_on(
    target: TurnCreature, attack: tuple[int, ...] = (15, 3), **facts: object
) -> tuple[object, list[str]]:
    """A Club attack on *target*, by a character with *facts*' senses."""
    senses = facts.pop("senses", ())
    dice = _dice(attack, (3,))
    record = _run(
        _attacker(CLUB, senses=senses), target, _proposal(target, **facts), dice
    )
    return record, dice.calls


def _blindsight(range_feet: int) -> tuple[SenseGrant, ...]:
    key = "glossary.blindsight"
    return (
        SenseGrant(
            sense_record_key=key,
            range_feet=range_feet,
            source=GrantSource(record_key=key),
        ),
    )


def test_a_weapon_attack_on_the_stalker_refuses_on_its_standing_invisible() -> None:
    """Its state records no condition; the bound grant still reaches the
    roll: an attacker without Blindsight or Truesight can't see it, so the
    Club rolls with Disadvantage (two d20s, the lower), not a plain roll.
    Within 10 feet of a Blindsight that reaches it, the same attack sees it
    and rolls plainly; a Blindsight that doesn't reach it doesn't."""
    stalker = _creature(STALKER, hp=104)
    assert stalker.stored.state.conditions == ()
    record, calls = _club_on(stalker)
    assert calls[0] == "2d20kl1"
    assert _sources(record) == ([], UNSEEN_INVISIBLE)
    seen, calls = _club_on(stalker, senses=_blindsight(10), distance_ft=5)
    assert calls[0] == "1d20" and _sources(seen) == ([], [])
    beyond, calls = _club_on(stalker, senses=_blindsight(10), distance_ft=15)
    assert calls[0] == "2d20kl1" and _sources(beyond) == ([], UNSEEN_INVISIBLE)
    # A sense's range needs the distance: unstated, it refuses before any die.
    refusal = _refused(
        RefusalKind.MISSING_STATE,
        _attacker(CLUB, senses=_blindsight(10)),
        stalker,
        _proposal(stalker),
    )
    assert "the distance between them decides a sense's range" in refusal.detail


def test_a_creatures_attack_on_the_stalker_refuses_the_same_way() -> None:
    """A wolf's Bite reads the same grant: its Darkvision doesn't see the
    Invisible, so the Bite rolls with the same Disadvantage."""
    wolf, stalker = _creature(hp=40), _creature(STALKER, hp=104)
    wizard, subjects = _medium_wizard(), _subjects(wolf, stalker)
    adapter = D20RulesSystemAdapter()
    adapter.require_supported(_bite(wolf, stalker), wizard, subjects)
    dice = _dice((15, 3), (1,))
    record = adapter.resolve_roll(
        _bite(wolf, stalker), wizard, None, dice, False, subjects
    )
    assert dice.calls[0] == "2d20kl1"
    assert _sources(record) == ([], UNSEEN_INVISIBLE)


def test_the_stalker_attacking_is_read_by_the_same_reader() -> None:
    """The other direction, at the shared reader: the Stalker as the attacker
    has Advantage exactly where its target can't see it, and its target's
    sight is required, not assumed. Its delivered Wind Swipe refuses earlier
    on its own unexecuted mechanics, which mask this on the route today."""
    stalker, wizard = _creature(STALKER, hp=104), _medium_wizard()

    def read(target_sees: bool | None) -> attacks._Modifiers:
        mods = attacks._Modifiers()
        attacks._conditions(  # noqa: SLF001
            stalker, RollActor.SUBJECT, wizard, True, mods, target_sees=target_sees
        )
        return mods

    with pytest.raises(AdjudicationRefusal) as caught:
        read(None)
    assert caught.value.kind is RefusalKind.MISSING_STATE
    assert caught.value.detail.endswith("state target_sees_attacker")
    unseen, seen = read(False), read(True)
    assert (unseen.advantage, unseen.disadvantage) == ([INVISIBLE], [])
    assert (seen.advantage, seen.disadvantage) == ([], [])
    with pytest.raises(AdjudicationRefusal, match="Wind Swipe prints mechanics"):
        D20RulesSystemAdapter().require_supported(
            _bite(stalker, wizard, entry="Wind Swipe"), wizard, _subjects(stalker)
        )


def test_a_recorded_invisible_on_the_stalker_is_not_doubled() -> None:
    """Narrated and recorded: the same roll, the grant adding nothing (one
    Invisible source, not two)."""
    stalker = _with(_creature(STALKER, hp=104), ConditionKind.INVISIBLE)
    viewed = encounters._with_standing(  # noqa: SLF001
        stalker, stalker.index, STALKER  # type: ignore[arg-type]
    )
    assert viewed is stalker
    record, calls = _club_on(stalker)
    assert calls[0] == "2d20kl1"
    assert _sources(record) == ([], UNSEEN_INVISIBLE)


def test_without_the_grant_the_stalker_was_silently_hit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The defect: with the standing view removed, the Club rolls against the
    Stalker as if it were seen, with no Disadvantage at all."""
    monkeypatch.setattr(encounters, "_with_standing", lambda c, *_a: c)
    stalker = _creature(STALKER, hp=104)
    dice = _dice((15,), (3,))
    record = _run(_attacker(CLUB), stalker, _proposal(stalker), dice)
    assert record.outcome in ("success", "failure")
    assert dice.calls[0] == "1d20" and _sources(record) == ([], [])


def test_creatures_with_no_standing_condition_are_unaffected() -> None:
    """Controls: a Club on a wolf and a wolf's Bite on a character play
    plainly; a wolf with Invisible recorded rolls exactly as the Stalker."""
    wolf, wizard = _creature(hp=40), _medium_wizard()
    record, calls = _club_on(wolf, (15,))
    assert record.outcome == "success"  # type: ignore[attr-defined]
    assert calls[0] == "1d20" and _sources(record) == ([], [])
    D20RulesSystemAdapter().require_supported(
        _bite(wolf, wizard), wizard, _subjects(wolf)
    )
    hidden = _with(_creature(hp=40), ConditionKind.INVISIBLE)
    record, calls = _club_on(hidden)
    assert calls[0] == "2d20kl1"
    assert _sources(record) == ([], UNSEEN_INVISIBLE)
