"""#231 M1 (CRD Issue 15d): the C22 typed grants a move, a damage roll or a
save reads are certified per subject. An override of a record read refuses
(or holds the move), including where the grant it carries does not apply
this time; an override of a record not read leaves the subject playable."""

from __future__ import annotations

import dataclasses

import pytest

from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    ConditionKind,
    ConditionSaveAdvantageFact,
    DamageResponseFact,
    DamageType,
)
from afterworlds.models.dnd5e_state import GrantSource
from afterworlds.pipeline.rpg import defense, saves, spatial_turn
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    RefusalKind,
    certify_template,
)
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.turn import TurnCharacter
from tests.pipeline.rpg.test_c22_grant_runtime import _sheet, _strength

DWARF = "character_origins.dwarf"
NIGHT_SPIRIT = "feats.boon_of_the_night_spirit"
FAST_MOVEMENT = "classes.barbarian.fast_movement"


def _ruled(character: TurnCharacter, *keys: str) -> TurnCharacter:
    """*character* under a binding whose override touched *keys*."""
    assert character.index is not None
    ruled = dataclasses.replace(character.index, overridden=frozenset(keys))
    return dataclasses.replace(character, index=ruled)


def _held(character: TurnCharacter) -> str | None:
    priced = spatial_turn.price_character(character)
    assert priced is not None
    return priced[0].held


# Speed (``price_character``): every record the priced Speed rests on.


def test_a_move_names_what_its_speed_rests_on() -> None:
    barbarian = _sheet("classes.barbarian", 5, species="human")
    assert barbarian.index is not None
    found = spatial_turn.speed_authorities(barbarian)
    assert found == {
        f"source:{k}": certify_template(barbarian.index, k)
        for k in ("character_origins.human", FAST_MOVEMENT)
    }
    assert _held(barbarian) is None


@pytest.mark.parametrize(
    ("items", "score"),
    [((), None), (("equipment.armor.plate_armor",), 15)],
    ids=["applies", "inert-in-heavy-armor"],
)
def test_an_override_of_a_held_speed_feature_holds_the_move(
    items: tuple[str, ...], score: int | None
) -> None:
    """Fast Movement is read even in Heavy armor, where it adds nothing."""
    barbarian = _sheet("classes.barbarian", 5, species="human", items=items)
    if score is not None:
        barbarian = _strength(barbarian, score)
    assert _held(barbarian) is None
    assert _held(_ruled(barbarian, FAST_MOVEMENT)) == spatial_turn.SPEED_OVERRIDDEN


def test_an_override_of_a_recorded_speeds_source_or_worn_armor_holds_the_move() -> None:
    fighter = _strength(
        _sheet(
            "classes.fighter", 3, species="human", items=("equipment.armor.chain_mail",)
        ),
        13,
    )
    assert _held(fighter) is None
    for key in ("character_origins.human", "equipment.armor.chain_mail"):
        assert _held(_ruled(fighter, key)) == spatial_turn.SPEED_OVERRIDDEN


def test_an_override_of_a_speed_feature_not_held_leaves_the_move_priced() -> None:
    barbarian = _sheet("classes.barbarian", 5, species="human")
    for key in ("classes.monk.unarmored_movement", "classes.ranger.roving"):
        assert _held(_ruled(barbarian, key)) is None


# Damage (``grant_responses``): each record whose grant is read.


@pytest.mark.parametrize(
    ("light", "responses"), [("dim", 1), ("bright", 0)], ids=["applies", "skipped"]
)
def test_an_override_of_a_conditional_grant_refuses_even_where_it_does_not_apply(
    light: str, responses: int
) -> None:
    """Night Spirit's Resistance holds only out of Bright Light; in Bright
    Light it is still read, so its override refuses there too."""
    target = _night_spirit()
    assert len(defense.damage_responses(target, DamageType.SLASHING, light)) == (
        responses
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        defense.damage_responses(
            _ruled(target, NIGHT_SPIRIT), DamageType.SLASHING, light
        )
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION


def test_an_override_of_a_grant_for_another_damage_type_refuses() -> None:
    """Dwarven Resilience covers Poison; Fire damage still reads it."""
    dwarf = _sheet("classes.wizard", 3, species="dwarf")
    assert defense.damage_responses(dwarf, DamageType.FIRE) == ()
    with pytest.raises(AdjudicationRefusal) as caught:
        defense.damage_responses(_ruled(dwarf, DWARF), DamageType.FIRE)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION


def test_an_override_of_a_record_carrying_no_grant_leaves_damage_playable() -> None:
    """A not-raging Barbarian reads nothing of Rage for damage."""
    barbarian = _sheet("classes.barbarian", 5, species="human")
    ruled = _ruled(barbarian, "classes.barbarian.rage")
    assert defense.damage_responses(ruled, DamageType.FIRE) == ()


# Saves (``_condition_saves``): each executed trait the save reads.


def _retargeted(index: AuthorityIndex, condition: ConditionKind) -> AuthorityIndex:
    """A house rule moving Dwarven Resilience's save Advantage to *condition*."""
    record = index.records[DWARF]
    components = tuple(
        dataclasses.replace(
            c,
            facts=tuple(
                (
                    dataclasses.replace(
                        ef,
                        fact=dataclasses.replace(ef.fact, condition=condition),
                        supplied_by_override_id="house-rule",
                    )
                    if isinstance(ef.fact, ConditionSaveAdvantageFact)
                    else ef
                )
                for ef in c.facts
            ),
        )
        for c in record.components
    )
    records = {
        **index.records,
        DWARF: dataclasses.replace(record, components=components),
    }
    return dataclasses.replace(index, records=records)


def test_a_save_names_the_trait_it_applies() -> None:
    dwarf = _sheet("classes.wizard", 3, species="dwarf")
    assert dwarf.index is not None
    poisoned = frozenset({ConditionKind.POISONED})
    save = saves.prepare(dwarf, AbilityScore.CONSTITUTION, 12, "test", poisoned)
    assert f"{DWARF}/dwarven_resilience" in save.advantage_sources
    assert save.authorities[f"source:{DWARF}"] == certify_template(dwarf.index, DWARF)


def test_an_override_retargeting_a_read_save_advantage_refuses() -> None:
    """Retargeted to Charmed, the trait no longer applies to a save against
    Poisoned, but executing it is what spares that save the hold: it is
    read, so the house rule refuses rather than silently dropping it."""
    dwarf = _sheet("classes.wizard", 3, species="dwarf")
    assert dwarf.index is not None
    ruled = dataclasses.replace(
        dwarf, index=_retargeted(dwarf.index, ConditionKind.CHARMED)
    )
    poisoned = frozenset({ConditionKind.POISONED})
    with pytest.raises(AdjudicationRefusal) as caught:
        saves.prepare(ruled, AbilityScore.CONSTITUTION, 12, "test", poisoned)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION


def test_a_save_that_does_not_read_the_trait_leaves_it_uncertified() -> None:
    """A Dexterity save imposing nothing neither applies Dwarven Resilience
    nor would be held by it: the same house rule leaves it playable."""
    dwarf = _sheet("classes.wizard", 3, species="dwarf")
    assert dwarf.index is not None
    ruled = dataclasses.replace(
        dwarf, index=_retargeted(dwarf.index, ConditionKind.CHARMED)
    )
    save = saves.prepare(ruled, AbilityScore.DEXTERITY, 12, "test")
    assert f"source:{DWARF}" not in save.authorities


# A held grant an override removed (#231 M1, AC5): the baseline comparison.


def _stripped(
    character: TurnCharacter, record: str, family: str, *, marked: bool
) -> TurnCharacter:
    """*character* under a binding whose *record* no longer carries *family*:
    an override that replaced its components (*marked*: the binding records
    the override) or a bare removal leaving no trace."""
    index = character.index
    assert index is not None
    original = index.records[record]
    components = tuple(
        dataclasses.replace(
            c,
            facts=tuple(ef for ef in c.facts if type(ef.fact).FAMILY.value != family),
            **({"supplied_by_override_id": "house-rule"} if marked else {}),
        )
        for c in original.components
    )
    stripped = dataclasses.replace(
        index,
        records={
            **index.records,
            record: dataclasses.replace(original, components=components),
        },
        overridden=frozenset({record}) if marked else index.overridden,
    )
    return dataclasses.replace(character, index=stripped)


_MARKED = pytest.mark.parametrize("marked", [True, False], ids=["override", "bare"])


def _night_spirit() -> TurnCharacter:
    """A Wizard 19 holding the Boon through its Epic Boon, the Boon's own +1
    (feats.md:169) recorded on Charisma (the AC1 ``night_spirit`` probe)."""
    from tests.pipeline.rpg.test_ac1_contributor_comparison import _character

    return _character(
        {
            "cls": "classes.wizard",
            "level": 19,
            "feat": NIGHT_SPIRIT,
            "feat_source": ["classes.wizard.epic_boon", "epic_boon"],
            "increase": "charisma",
        }
    )


@_MARKED
@pytest.mark.parametrize("light", ["dim", "bright"])
def test_a_removed_held_damage_grant_refuses_before_any_damage(
    marked: bool, light: str
) -> None:
    """Night Spirit's Resistance removed: no damage is resolved without it,
    in Dim Light (where it would halve) or Bright (where it would not)."""
    target = _stripped(
        _night_spirit(), NIGHT_SPIRIT, "damage_response_grant", marked=marked
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        defense.damage_responses(target, DamageType.SLASHING, light)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION
    assert NIGHT_SPIRIT in caught.value.detail


@_MARKED
def test_a_removed_species_damage_grant_refuses(marked: bool) -> None:
    dwarf = _stripped(
        _sheet("classes.wizard", 3, species="dwarf"),
        DWARF,
        "damage_response_grant",
        marked=marked,
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        defense.damage_responses(dwarf, DamageType.POISON)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION


@_MARKED
def test_a_removed_grant_the_target_does_not_hold_leaves_damage_playable(
    marked: bool,
) -> None:
    """Night Spirit removed, on a Wizard without the feat; and a house-ruled
    Rage (no grant in the baseline) on a Barbarian who is not raging."""
    wizard = _stripped(
        _sheet("classes.wizard", 3, species="human"),
        NIGHT_SPIRIT,
        "damage_response_grant",
        marked=marked,
    )
    assert defense.damage_responses(wizard, DamageType.SLASHING, "dim") == ()
    barbarian = _stripped(
        _sheet("classes.barbarian", 5, species="human"),
        "classes.barbarian.rage",
        DamageResponseFact.FAMILY.value,  # Rage's own Resistance, removed
        marked=marked,
    )
    assert defense.damage_responses(barbarian, DamageType.SLASHING) == ()


@_MARKED
def test_a_removed_held_speed_increase_holds_the_move(marked: bool) -> None:
    """Fast Movement removed at Barbarian 5 would price the move 10 feet
    short; at Barbarian 4 it is not held, and the move prices as usual."""
    held = _stripped(
        _sheet("classes.barbarian", 5, species="human"),
        FAST_MOVEMENT,
        "speed_increase",
        marked=marked,
    )
    assert _held(held) == spatial_turn.SPEED_OVERRIDDEN
    unheld = _stripped(
        _sheet("classes.barbarian", 4, species="human"),
        FAST_MOVEMENT,
        "speed_increase",
        marked=marked,
    )
    assert _held(unheld) is None


@_MARKED
def test_a_removed_held_speed_grant_holds_the_move(marked: bool) -> None:
    thief = _stripped(
        _sheet("classes.rogue", 3, sub="classes.rogue.thief", species="human"),
        "classes.rogue.thief.second_story_work",
        "speed_grant",
        marked=marked,
    )
    assert _held(thief) == spatial_turn.SPEED_OVERRIDDEN


# Siblings already held by their contributor tables: a removed grant refuses.


@_MARKED
def test_a_removed_armor_class_base_refuses_through_its_contributor_hold(
    marked: bool,
) -> None:
    """A Monk recording its Unarmored Defense base, the base removed: the
    held contributor refuses rather than giving the ordinary base."""
    from afterworlds.models.dnd5e_state import BaseArmorClass

    monk = "classes.monk.unarmored_defense"
    base = BaseArmorClass(
        source=GrantSource(record_key=monk, component_key="unarmored_defense")
    )
    target = _stripped(
        _sheet("classes.monk", 1, base_armor_class=base),
        monk,
        "unarmored_armor_class",
        marked=marked,
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        defense.armor_class(target)
    assert monk in caught.value.detail


@_MARKED
def test_a_removed_save_advantage_refuses_through_its_contributor_hold(
    marked: bool,
) -> None:
    dwarf = _stripped(
        _sheet("classes.wizard", 3, species="dwarf"),
        DWARF,
        "condition_save_advantage",
        marked=marked,
    )
    poisoned = frozenset({ConditionKind.POISONED})
    with pytest.raises(AdjudicationRefusal) as caught:
        saves.prepare(dwarf, AbilityScore.CONSTITUTION, 12, "test", poisoned)
    assert "dwarven_resilience" in caught.value.detail
    saves.prepare(dwarf, AbilityScore.DEXTERITY, 12, "test")  # not read: plays
