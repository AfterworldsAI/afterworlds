"""CRD Issue 15d (#231 M1, combat30): conditional Charmed Immunities and
Legendary Resistance stay precise holds on C27.

* The Archmage's "Charmed (with _Mind Blank_)" (``monsters-A-Z.md``:10877;
  Mind Blank "cast before combat", :10900) and the Vampire Familiar's
  "Charmed (except from its vampire master)" (:17503) are typed
  (``CreatureConditionalDefenseFact``: ``while_active_effect``,
  ``unless_source_is``), but no production route records a spell effect on
  a creature or a familiar's master, so an empty record cannot mean "not in
  effect". The Sprite's roster-admitted Enchanting Bow (:16330, "the target
  has the Charmed condition") reaches them: it refuses by name before any
  die, and charms a creature with no such Immunity.
* Legendary Resistance (its post-die GameMaster choice has no route): a
  Topple a die can fail, and a death save under character treatment, refuse
  before any die by name; non-holders play.
"""

from __future__ import annotations

import json

import pytest

from afterworlds.ingestion.mechanical.representation import (
    ConditionalDefenseKind,
    ConditionKind,
    CreatureConditionalDefenseFact,
)
from afterworlds.pipeline.rpg import defense
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.services.dnd5e_state.turn import TurnCreature
from tests.pipeline.rpg.test_creature_attacks import (
    _bite,
    _medium_wizard,
    _resolve,
    _subjects,
)
from tests.pipeline.rpg.test_m1_playability import ARCHMAGE, FAMILIAR, _uses_spent
from tests.pipeline.rpg.test_weapon_attacks import _creature, _dice

SPRITE = "monsters.sprite.sprite"


@pytest.mark.parametrize(
    ("template", "qualifier"),
    [
        pytest.param(ARCHMAGE, "while_active_effect", id="archmage"),
        pytest.param(FAMILIAR, "unless_source_is", id="familiar"),
    ],
)
def test_the_bound_qualifier_is_the_one_the_hold_stands_for(
    template: str, qualifier: str
) -> None:
    """The real C27 fact: Charmed, qualified by state no route records."""
    holder = _creature(template, hp=99)
    assert holder.index is not None
    [fact] = [
        f
        for f in defense.facts_of(holder.index, template)
        if isinstance(f, CreatureConditionalDefenseFact)
    ]
    assert fact.kind is ConditionalDefenseKind.CONDITION_IMMUNITY
    assert fact.condition is ConditionKind.CHARMED
    assert getattr(fact, qualifier) is not None


def _bow(sprite: TurnCreature, target: TurnCreature) -> object:
    return _bite(
        sprite,
        target,
        entry="Enchanting Bow",
        range="within_normal_range",
        hostiles_within_5_feet=(),
    )


def _shot(target: TurnCreature) -> tuple[object, object]:
    sprite = _creature(SPRITE, hp=10)
    dice = _dice((15,), (1,))
    call = (
        _bow(sprite, target),
        _medium_wizard(),
        _subjects(sprite, target),
        dice,
    )
    return call, dice


@pytest.mark.parametrize(
    "target",
    [
        # Protective Magic spent, so no Reaction answers the hit first.
        pytest.param(lambda: _uses_spent(ARCHMAGE), id="archmage"),
        pytest.param(lambda: _creature(FAMILIAR, hp=65), id="familiar"),
    ],
)
def test_a_sprites_enchanting_bow_refuses_on_the_conditional_immunity(
    target: object,
) -> None:
    holder = target()  # type: ignore[operator]
    call, dice = _shot(holder)
    with pytest.raises(AdjudicationRefusal) as caught:
        _resolve(*call)  # type: ignore[arg-type]
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert "conditional Immunity to the charmed condition" in caught.value.detail
    assert dice.calls == []


def test_the_same_bow_charms_a_creature_with_no_such_immunity() -> None:
    """Negative control: a goblin warrior hit by the Bow is Charmed."""
    call, _ = _shot(_creature("monsters.goblins.goblin_warrior", hp=40))
    record = _resolve(*call)  # type: ignore[arg-type]
    assert record.outcome in ("success", "critical_success")
    applied = [
        json.loads(e.value_json)
        for e in record.sheet_effects
        if e.operation == "apply_condition"
    ]
    assert [a["condition"] for a in applied] == ["charmed"], applied


# ---------------------------------------------------------------------------
# Legendary Resistance: held where a die can fail the save
# ---------------------------------------------------------------------------

UNICORN = "monsters.unicorn.unicorn"  # Con save +2, the lowest of the 32


def test_a_topple_the_unicorn_can_fail_refuses_before_any_die() -> None:
    """Str 8 Fighter 1's Topple, DC 9: the Unicorn's +2 can fail it, so its
    Legendary Resistance could answer, refused before any die. (The
    Tarrasque's save no die can fail plays:
    ``test_m1_playability.test_a_topple_the_tarrasque_cannot_fail_plays``;
    the delivered Turn is ``test_m1_combat30_turns``.)"""
    from tests.pipeline.rpg.test_m1_playability import STAFF, _partial_fighter
    from tests.pipeline.rpg.test_weapon_attacks import _proposal, _refused

    unicorn = _creature(UNICORN, hp=67)
    fighter = _partial_fighter("quarterstaff", items=(STAFF,))
    refusal = _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY,
        fighter,
        unicorn,
        _proposal(unicorn, STAFF, mastery=True),
    )
    assert "Legendary Resistance (a save override)" in refusal.detail


@pytest.mark.parametrize(
    ("template", "held"),
    [
        pytest.param(UNICORN, True, id="holder"),
        pytest.param("monsters.goblins.goblin_warrior", False, id="non-holder"),
    ],
)
def test_a_death_save_under_character_treatment(template: str, held: bool) -> None:
    """A death save is a saving throw a die can always fail (a natural 1):
    a holder treated as a character refuses before its die; a non-holder
    prepares it."""
    from afterworlds.pipeline.rpg import lifecycle
    from tests.pipeline.rpg.test_ac1_contributor_comparison import (
        _creature as _down_creature,
    )

    down = _down_creature(
        {"creature": template, "hp": 10, "down": True, "treatment": "character"}
    )
    if not held:
        assert lifecycle.prepare(down).subject is down
        return
    with pytest.raises(AdjudicationRefusal) as caught:
        lifecycle.prepare(down)
    assert "Legendary Resistance (a save override)" in caught.value.detail
