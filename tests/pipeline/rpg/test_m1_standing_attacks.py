"""CRD Issue 15d (#231 M1): a stat block's standing condition on attacks.

The Invisible Stalker "has the Invisible condition" (``monsters-A-Z.md``:10103),
bound in C26 as a ``CreatureConditionGrantFact``. Recorded or not, its
Invisible reaches the attacks' shared condition reader (``attacks._conditions``,
both directions, both routes) and refuses as a recorded Invisible does: sight
that depends on a sense's range is not executable here. Nothing is stored.
"""

from __future__ import annotations

import dataclasses

import pytest

from afterworlds.ingestion.mechanical.representation import ConditionKind, RollActor
from afterworlds.models.dnd5e_state import ConditionInstance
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
SIGHT = "invisible: sight that depends on a sense's range is not executable here"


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


def test_a_weapon_attack_on_the_stalker_refuses_on_its_standing_invisible() -> None:
    """Its state records no condition; the bound grant still refuses before
    any die, with the recorded-Invisible refusal, not a silent roll."""
    stalker = _creature(STALKER, hp=104)
    assert stalker.stored.state.conditions == ()
    refusal = _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY, _attacker(CLUB), stalker, _proposal(stalker)
    )
    assert refusal.detail == SIGHT


def test_a_creatures_attack_on_the_stalker_refuses_the_same_way() -> None:
    wolf, stalker = _creature(hp=40), _creature(STALKER, hp=104)
    with pytest.raises(AdjudicationRefusal) as caught:
        D20RulesSystemAdapter().require_supported(
            _bite(wolf, stalker), _medium_wizard(), _subjects(wolf, stalker)
        )
    assert caught.value.detail == SIGHT


def test_the_stalker_attacking_is_read_by_the_same_reader() -> None:
    """The other direction, at the shared reader: the Stalker as the attacker
    refuses. Its delivered Wind Swipe refuses earlier on its own unexecuted
    mechanics, which mask this on the route today."""
    stalker, wizard = _creature(STALKER, hp=104), _medium_wizard()
    with pytest.raises(AdjudicationRefusal) as caught:
        attacks._conditions(  # noqa: SLF001
            stalker, RollActor.SUBJECT, wizard, True, attacks._Modifiers()
        )
    assert caught.value.detail == SIGHT
    with pytest.raises(AdjudicationRefusal, match="Wind Swipe prints mechanics"):
        D20RulesSystemAdapter().require_supported(
            _bite(stalker, wizard, entry="Wind Swipe"), wizard, _subjects(stalker)
        )


def test_a_recorded_invisible_on_the_stalker_is_not_doubled() -> None:
    """Narrated and recorded: the same refusal, the grant adding nothing."""
    stalker = _with(_creature(STALKER, hp=104), ConditionKind.INVISIBLE)
    viewed = encounters._with_standing(  # noqa: SLF001
        stalker, stalker.index, STALKER  # type: ignore[arg-type]
    )
    assert viewed is stalker
    refusal = _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY, _attacker(CLUB), stalker, _proposal(stalker)
    )
    assert refusal.detail == SIGHT


def test_without_the_grant_the_stalker_was_silently_hit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The defect: with the standing view removed, the Club rolls against the
    Stalker as if it were seen."""
    monkeypatch.setattr(encounters, "_with_standing", lambda c, *_a: c)
    stalker = _creature(STALKER, hp=104)
    record = _run(_attacker(CLUB), stalker, _proposal(stalker), _dice((15,), (3,)))
    assert record.outcome in ("success", "failure")


def test_creatures_with_no_standing_condition_are_unaffected() -> None:
    """Controls: a Club on a wolf and a wolf's Bite on a character play; a
    wolf with Invisible recorded refuses exactly as before."""
    wolf, wizard = _creature(hp=40), _medium_wizard()
    record = _run(_attacker(CLUB), wolf, _proposal(wolf), _dice((15,), (3,)))
    assert record.outcome == "success"
    D20RulesSystemAdapter().require_supported(
        _bite(wolf, wizard), wizard, _subjects(wolf)
    )
    hidden = _with(_creature(hp=40), ConditionKind.INVISIBLE)
    refusal = _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY, _attacker(CLUB), hidden, _proposal(hidden)
    )
    assert refusal.detail == SIGHT
