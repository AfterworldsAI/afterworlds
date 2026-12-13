"""CRD Issue 15d (#231 Milestone 1): Undead Fortitude's branches on the
selected C20, with the damage seam called directly (``take_damage`` then
``with_undead_fortitude``) and through the adapter where a refusal must come
before any die. Its delivered-turn proofs are in
``tests/ingestion/mechanical/test_undead_fortitude_on_published_release.py``.
"""

from __future__ import annotations

import dataclasses
from typing import Any
from unittest.mock import MagicMock

import pytest

from afterworlds.ingestion.mechanical.representation import (
    CreatureRegenerationFact,
    DamageType,
    ZeroHitPointSaveFact,
)
from afterworlds.pipeline.rpg import damage
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.services.dnd5e_state.turn import TurnCreature
from tests.pipeline.rpg.test_actor_turns import CHARACTER
from tests.pipeline.rpg.test_creature_attacks import _bite, _resolve, _subjects
from tests.pipeline.rpg.test_weapon_attacks import _attacker, _creature, _dice

ZOMBIE = "monsters.zombies.zombie"
OGRE_ZOMBIE = "monsters.zombies.ogre_zombie"
SLASHING, RADIANT = DamageType.SLASHING, DamageType.RADIANT


def _zombie(hp: int = 2, template: str = ZOMBIE, **kw: Any) -> TurnCreature:
    return _creature(template=template, hp=hp, **kw)


def _hit(
    target: TurnCreature,
    parts: tuple[tuple[int, DamageType], ...],
    face: int = 15,
    *,
    critical: bool = False,
    **kw: Any,
) -> tuple[damage.DamageTaken, MagicMock]:
    """One damage of *parts* to *target*, then Undead Fortitude with every
    d20 showing *face*."""
    (first, kind), *rest = parts
    dice = _dice((face,))
    taken = damage.take_damage(
        target, first, kind, critical=critical, more=tuple(rest), **kw
    )
    after = damage.with_undead_fortitude(
        target, taken, dice, critical=critical, parts=parts
    )
    return after, dice


def _targets(taken: damage.DamageTaken) -> dict[str, str]:
    return {e.target: e.value_json for e in taken.effects}


@pytest.mark.parametrize("template", [ZOMBIE, OGRE_ZOMBIE])
def test_both_zombie_profiles_type_the_same_executable_save(template: str) -> None:
    found = damage.undead_fortitude(_zombie(template=template))
    assert found is not None
    source, fact = found
    assert source == f"{template}/Undead Fortitude"
    assert (fact.save.value, fact.dc.base, fact.on_success.set_hit_points) == (
        "constitution",
        5,
        1,
    )


def test_a_creature_without_the_trait_and_a_character_have_none() -> None:
    assert damage.undead_fortitude(_creature()) is None
    assert damage.undead_fortitude(_attacker()) is None


@pytest.mark.parametrize(("face", "survives"), [(15, True), (5, False)])
def test_the_save_is_against_5_plus_the_damage_taken(face: int, survives: bool) -> None:
    """7 Slashing from 2: DC 12. The zombie's printed Constitution save is +3:
    15 + 3 succeeds (1 Hit Point instead, nothing else of the drop kept);
    5 + 3 fails (the generic monster death stands)."""
    taken, dice = _hit(_zombie(), ((7, SLASHING),), face)
    assert dice.calls == ["1d20"]
    record = taken.fortitude
    assert record is not None and record["dc"] == 12
    assert record["save"]["modifier"] == 3  # type: ignore[index]
    if survives:
        assert (taken.outcome, record["result"]) == ("undead_fortitude", "succeeded")
        assert _targets(taken) == {"current_hp": "1"}
    else:
        assert (taken.outcome, record["result"]) == ("died", "failed")
        assert set(_targets(taken)) == {"current_hp", "death_state"}
        assert '"dead": true' in _targets(taken)["death_state"]


def test_a_critical_hit_excludes_the_save() -> None:
    taken, dice = _hit(_zombie(), ((7, SLASHING),), critical=True)
    assert dice.calls == []
    assert taken.outcome == "died"
    assert taken.fortitude == {
        "source": f"{ZOMBIE}/Undead Fortitude",
        "taken": 7,
        "result": "excluded_critical_hit",
    }


@pytest.mark.parametrize(
    "parts",
    [((7, RADIANT),), ((4, SLASHING), (3, RADIANT))],
    ids=["radiant", "radiant_part"],
)
def test_radiant_damage_excludes_the_save(
    parts: tuple[tuple[int, DamageType], ...],
) -> None:
    """Any Radiant part the zombie takes makes the damage Radiant (the
    player-favorable reading of "unless the damage is Radiant")."""
    taken, dice = _hit(_zombie(), parts)
    assert dice.calls == []
    assert taken.outcome == "died"
    assert taken.fortitude is not None
    assert taken.fortitude["result"] == "excluded_radiant"


def test_a_radiant_part_of_0_does_not_exclude_it() -> None:
    taken, dice = _hit(_zombie(), ((7, SLASHING), (0, RADIANT)))
    assert dice.calls == ["1d20"] and taken.outcome == "undead_fortitude"


@pytest.mark.parametrize(
    ("hp", "amount", "outcome"),
    [(20, 7, "damaged"), (2, 2, "died")],
    ids=["not_reduced_to_0", "exactly_to_0"],
)
def test_it_triggers_only_on_a_reduction_to_0(
    hp: int, amount: int, outcome: str
) -> None:
    taken, dice = _hit(_zombie(hp=hp), ((amount, SLASHING),), face=1)
    assert taken.outcome == outcome
    assert dice.calls == ([] if outcome == "damaged" else ["1d20"])


def test_a_knockout_is_not_a_reduction_to_0() -> None:
    taken, dice = _hit(_zombie(), ((7, SLASHING),), knock_out=True)
    assert taken.outcome == "knocked_out" and dice.calls == []
    assert taken.fortitude is None


def test_a_zombie_treated_as_a_character_saves_before_falling_unconscious() -> None:
    """Treated as a character it would fall Unconscious and dying; the save
    succeeds, so it drops to 1 Hit Point instead: no Unconscious, no death
    state reset. 12 damage from 10 (DC 17): 15 + 3."""
    zombie = _zombie(hp=10, treatment=CHARACTER)
    plain = damage.take_damage(zombie, 12, SLASHING, critical=False)
    assert plain.outcome == "unconscious_and_dying"
    taken, _ = _hit(zombie, ((12, SLASHING),))
    assert taken.outcome == "undead_fortitude"
    assert _targets(taken) == {"current_hp": "1"}


def test_massive_damage_to_a_character_treated_zombie_is_saved_against() -> None:
    """2 Hit Points, maximum 2, 7 damage: 5 left over is at least the
    maximum. Damage still reduced it to 0, so it saves (DC 12): 15 + 3."""
    zombie = _zombie(treatment=CHARACTER)
    plain = damage.take_damage(zombie, 7, SLASHING, critical=False)
    assert plain.outcome == "died_massive_damage"
    taken, _ = _hit(zombie, ((7, SLASHING),))
    assert taken.fortitude is not None and taken.fortitude["dc"] == 12
    assert taken.outcome == "undead_fortitude"
    assert _targets(taken) == {"current_hp": "1"}


def test_damage_at_0_hit_points_does_not_reduce_it_to_0() -> None:
    zombie = _zombie(treatment=CHARACTER)
    hp = zombie.stored.state.hit_points
    assert hp is not None
    state = zombie.stored.state.model_copy(
        update={"hit_points": hp.model_copy(update={"current": 0, "maximum": 22})}
    )
    dying = dataclasses.replace(
        zombie, stored=dataclasses.replace(zombie.stored, state=state)
    )
    taken, dice = _hit(dying, ((3, SLASHING),))
    assert taken.outcome == "death_save_failure" and dice.calls == []


def test_an_attacks_own_death_at_0_refuses_at_the_seam() -> None:
    with pytest.raises(AdjudicationRefusal) as caught:
        _hit(_zombie(), ((7, SLASHING),), dies_at_zero=True)
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY


def test_an_attacks_own_death_at_0_against_a_zombie_refuses_before_any_die() -> None:
    """The Gibbering Mouther's Bite: "The target dies if it is reduced to 0
    Hit Points by this attack." Both it and Undead Fortitude trigger on the
    same reduction; their order is not executed, so the attack refuses."""
    mouther = _creature(template="monsters.gibbering_mouther.gibbering_mouther")
    zombie, wizard = _zombie(), _attacker()
    dice = _dice((15,), (3,))
    with pytest.raises(AdjudicationRefusal) as caught:
        _resolve(_bite(mouther, zombie), wizard, _subjects(mouther, zombie), dice)
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert "Undead Fortitude" in str(caught.value)
    assert dice.calls == []


def test_a_shape_not_executed_here_refuses(monkeypatch: pytest.MonkeyPatch) -> None:
    zombie = _zombie()
    found = damage.undead_fortitude(zombie)
    assert found is not None
    changed = dataclasses.replace(
        found[1],
        on_success=dataclasses.replace(
            found[1].on_success, instead_of_zero_hit_points=False
        ),
    )
    real = damage.facts_of

    def facts(index: Any, record: str, *rest: Any) -> Any:
        return [
            changed if isinstance(f, ZeroHitPointSaveFact) else f
            for f in real(index, record, *rest)
        ]

    monkeypatch.setattr(damage, "facts_of", facts)
    with pytest.raises(AdjudicationRefusal) as caught:
        damage.preflight(zombie, SLASHING)
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY


@pytest.mark.parametrize(
    "template",
    [
        "monsters.troll.troll",
        "monsters.troll.troll_limb",
        "monsters.vampires.vampire",
    ],
)
def test_a_held_zero_hp_replacement_refuses_in_preflight(
    template: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Under a binding that types no Regeneration (C20, as selected today;
    stripped here should the selected release type it)."""
    real = damage.facts_of

    def facts(index: Any, record: str, *rest: Any) -> Any:
        return [
            f
            for f in real(index, record, *rest)
            if not isinstance(f, CreatureRegenerationFact)
        ]

    monkeypatch.setattr(damage, "facts_of", facts)
    with pytest.raises(AdjudicationRefusal) as caught:
        damage.preflight(_creature(template=template), SLASHING)
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert template in str(caught.value)


def test_the_held_entries_are_printed_in_the_source() -> None:
    """Each held row names an entry its stat block prints."""
    from pathlib import Path

    text = Path("docs/sources/community/dnd-5e-srd-markdown/monsters-A-Z.md").read_text(
        encoding="utf-8"
    )
    for entry in set(damage.ZERO_HP_HELD.values()):
        assert f"**_{entry}._**" in text, entry
