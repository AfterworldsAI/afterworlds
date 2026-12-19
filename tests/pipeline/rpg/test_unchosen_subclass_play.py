"""CRD Issue 15d (#231) AC2 -- play on a stored sheet whose class has passed
its subclass level with no subclass recorded, or a recorded one that is not
among the binding's subclasses for it.

Whether the character has the subclass's features is then unknown, so an
operation one of them could change refuses, pointing at the sheet's repair
(:func:`.grants.unchosen_subclass_features`). Operations none bears on, a
class below the feature's gain level, a binding that states no subclass for
the class, and a recorded subclass of the class all play as before."""

from __future__ import annotations

import dataclasses
from typing import Any

import pytest

from afterworlds.models.dnd5e_state import Dnd5eCharacterState
from afterworlds.models.rpg import SubjectRef
from afterworlds.pipeline.rpg import attacks, bystanders, checks, defense, grants
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.turn import TurnCharacter
from tests.pipeline.rpg.test_champion_c24 import (
    ATHLETE,
    CHAMPION,
    RALLY,
    WARRIOR,
    _begin,
    _check,
    _Deciding,
    _fight,
    _initiative,
    _refused_turn,
    c24_index,
)
from tests.rpg_characters import srd_character
from tests.services.dnd5e_state.builders import CLASSES, legal_character

FIGHTER = "classes.fighter"
IMPROVED = "classes.fighter.champion.improved_critical"
TACTICAL_MIND = "classes.fighter.tactical_mind"


def _fighter(
    level: int,
    index: AuthorityIndex | None = None,
    subclass: str | None = None,
    **update: Any,
) -> TurnCharacter:
    index = index or c24_index()
    state = legal_character(index, FIGHTER, level)
    (cl,) = state.classes or ()
    state = state.model_copy(
        update={
            "classes": (cl.model_copy(update={"subclass_record_key": subclass}),),
            "heroic_inspiration": False,
            **update,
        }
    )
    return srd_character(state, index=index)


def _refused(character: TurnCharacter) -> AdjudicationRefusal:
    with pytest.raises(AdjudicationRefusal) as caught:
        _initiative(character)
    return caught.value


def test_the_gain_levels_are_the_progressions() -> None:
    """The levels the guard reads are the C24 records' own progression
    entries (classes.md): what is unsettled at a level is exactly what the
    stated subclass gains by it."""
    index = c24_index()
    levels = {
        k: grants.gain_level(index, k)
        for k in (
            ATHLETE[0],
            IMPROVED,
            WARRIOR[0],
            RALLY[0],
            "classes.paladin.oath_of_devotion.aura_of_devotion",
            "classes.warlock.fiend_patron.dark_ones_blessing",
            "classes.sorcerer.draconic_sorcery.draconic_resilience",
        )
    }
    assert levels == {
        ATHLETE[0]: 3,
        IMPROVED: 3,
        WARRIOR[0]: 10,
        RALLY[0]: 18,
        "classes.paladin.oath_of_devotion.aura_of_devotion": 7,
        "classes.warlock.fiend_patron.dark_ones_blessing": 3,
        "classes.sorcerer.draconic_sorcery.draconic_resilience": 3,
    }
    for level in (1, 2, 3, 10, 18):
        state = _fighter(level).stored.state
        assert set(grants.unchosen_subclass_features(index, state)) == {
            k
            for k in index.members[CHAMPION]
            if (grants.gain_level(index, k) or 0) <= level
        }


def test_a_fighter_3_without_a_subclass_refuses_initiative_pointing_to_repair() -> None:
    refusal = _refused(_fighter(3))
    assert refusal.kind is RefusalKind.MISSING_STATE
    assert "records no subclass" in refusal.detail
    assert ATHLETE[0] in refusal.detail and "repair" in refusal.detail


@pytest.mark.parametrize("level", [1, 2])
def test_below_the_gain_level_initiative_plays(level: int) -> None:
    prepared = _initiative(_fighter(level))
    assert prepared.expression == "1d20" and prepared.advantage_sources == ()


def test_the_champion_recorded_plays_with_its_advantage() -> None:
    prepared = _initiative(_fighter(3, subclass=CHAMPION))
    assert prepared.expression == "2d20kh1"


def test_a_class_feature_recorded_as_the_subclass_refuses() -> None:
    refusal = _refused(_fighter(3, subclass="classes.fighter.action_surge"))
    assert refusal.kind is RefusalKind.INVALID_SELECTION
    assert "action_surge" in refusal.detail and ATHLETE[0] in refusal.detail


def test_a_binding_stating_no_subclass_plays_as_before() -> None:
    index = c24_index()
    old = dataclasses.replace(
        index, members={**index.members, FIGHTER: index.members[FIGHTER] - {CHAMPION}}
    )
    prepared = _initiative(_fighter(3, old))
    assert prepared.expression == "1d20"


def test_only_a_check_the_feature_reaches_refuses(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Beneath Tactical Mind (every Fighter 2+ check), Strength (Athletics)
    refuses and Dexterity (Acrobatics) plays."""
    monkeypatch.setattr(
        checks,
        "CHECK_CONTRIBUTING_FEATURES",
        checks.CHECK_CONTRIBUTING_FEATURES - {TACTICAL_MIND},
    )
    fighter = _fighter(3)
    with pytest.raises(AdjudicationRefusal) as caught:
        checks.prepare(_check("strength", "athletics"), fighter)
    assert ATHLETE[0] in caught.value.detail
    assert checks.prepare(_check("dexterity", "acrobatics"), fighter).expression == (
        "1d20"
    )


def test_an_attack_refuses_and_armor_class_does_not() -> None:
    """Improved Critical (Champion 3) changes every attack; nothing the
    Champion gains changes the Fighter's Armor Class."""
    index = c24_index()
    state = _fighter(3).stored.state
    with pytest.raises(AdjudicationRefusal) as caught:
        grants.refuse_unchosen_subclass(
            index, state, attacks.ATTACK_CONTRIBUTORS.__contains__
        )
    assert IMPROVED in caught.value.detail
    grants.refuse_unchosen_subclass(
        index, state, defense.ARMOR_CLASS_CONTRIBUTORS.__contains__
    )


def test_a_fighter_10_turn_start_in_combat_refuses_and_otherwise_plays() -> None:
    fighter = _fighter(10)
    refusal = _refused_turn(RefusalKind.MISSING_STATE, fighter, _fight(fighter))
    assert WARRIOR[0] in refusal.detail
    # Out of combat, or already inspired, Heroic Warrior offers nothing.
    for record, effects in (
        _begin(fighter, _Deciding(None)),
        _begin(inspired := _fighter(10, heroic_inspiration=True), _Deciding(None)),
        _begin(inspired, _Deciding(None), _fight(inspired)),
    ):
        assert "heroic_warrior" not in record and effects == []


def test_a_bloodied_fighter_18_turn_start_refuses_on_heroic_rally() -> None:
    fighter = _fighter(18, heroic_inspiration=True)
    hp = fighter.stored.state.hit_points
    assert hp is not None
    bloodied = _fighter(
        18,
        heroic_inspiration=True,
        hit_points=hp.model_copy(update={"current": hp.maximum // 2}),
    )
    refusal = _refused_turn(RefusalKind.MISSING_STATE, bloodied)
    assert RALLY[0] in refusal.detail
    # Not Bloodied, Heroic Rally could not apply: the turn starts.
    record, effects = _begin(fighter, _Deciding(None))
    assert "heroic_rally" not in record and effects == []


def _state(cls: str, level: int) -> Dnd5eCharacterState:
    die = {c: d for c, _, d in CLASSES}[cls]
    return legal_character(c24_index(), cls, level, hit_die=die)


def test_a_paladin_7_in_range_without_a_subclass_refuses_a_charmed_save() -> None:
    """A bystander Paladin 7 whose sheet records no subclass could hold Aura
    of Devotion: a Charmed save it covers refuses, pointing at its repair,
    on superseded C24 and on recorded C25 alike. With the Oath of Devotion
    recorded, the aura is held: unexecuted on C24, it refuses as before;
    executed on C25 (#231 M1), the save is no question."""
    from tests.pipeline.rpg.test_certification import _superseded_c24_index

    devotion = "classes.paladin.oath_of_devotion.aura_of_devotion"
    for index, subclass, kind in (
        (_superseded_c24_index(), None, RefusalKind.MISSING_STATE),
        (
            _superseded_c24_index(),
            "classes.paladin.oath_of_devotion",
            RefusalKind.UNSUPPORTED_CAPABILITY,
        ),
        # ``c24_index`` reads the selected release, now recorded C25.
        (c24_index(), None, RefusalKind.MISSING_STATE),
        (c24_index(), "classes.paladin.oath_of_devotion", None),
    ):
        state = legal_character(
            index,
            "classes.paladin",
            7,
            hit_die={c: d for c, _, d in CLASSES}["classes.paladin"],
        )
        (cl,) = state.classes or ()
        holder = srd_character(
            state.model_copy(
                update={
                    "classes": (
                        cl.model_copy(update={"subclass_record_key": subclass}),
                    )
                }
            ),
            index=index,
        )

        def ask(holder: Any = holder) -> None:
            bystanders.check_auras(
                [holder],
                [("character", "saver")],
                (SubjectRef(kind="character", subject_id=holder.subject_id),),
                frozenset({devotion}),
            )

        if kind is None:
            ask()
            continue
        with pytest.raises(AdjudicationRefusal) as caught:
            ask()
        assert caught.value.kind is kind and devotion in caught.value.detail


def test_an_aura_and_a_drop_gain_are_unsettled_from_their_levels() -> None:
    """Aura of Devotion (Paladin 7) reaches a bystander's Charmed save;
    Dark One's Blessing (Warlock 3) a drop to 0 Hit Points."""
    index = c24_index()
    devotion = "classes.paladin.oath_of_devotion.aura_of_devotion"
    blessing = "classes.warlock.fiend_patron.dark_ones_blessing"
    assert devotion not in grants.unchosen_subclass_features(
        index, _state("classes.paladin", 6)
    )
    assert devotion in grants.unchosen_subclass_features(
        index, _state("classes.paladin", 7)
    )
    assert blessing in grants.unchosen_subclass_features(
        index, _state("classes.warlock", 3)
    )
