"""#231 M2: the other prose sight sources a sheet can already hold are held
by name wherever they could change a computed sight (the Witch Sight family,
``test_m2_witch_sight_hold.py``).

* Devil's Sight (Prerequisite: Level 2+ Warlock): "see normally in Dim Light
  and Darkness—both magical and nonmagical—within 120 feet" (``classes.md``
  :8991-8995). Not a sense that sees the Invisible.
* Feral Senses (Ranger level 18): "Blindsight with a range of 30 feet"
  (``classes.md``:6406-6408).
* Boon of Truesight (Epic Boon, Prerequisite: Level 19+): "Truesight with a
  range of 60 feet" (``feats.md``:175-183).

No binding types their grants, so each refuses before any die only where it
would change what is computed; beyond its range, where it changes nothing,
and for anyone without it, play is as before. A sheet that records the grant
as a typed sense (Blindsight, Truesight) is computed from it instead.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    ConditionKind,
    SensoryCapabilityFact,
)
from afterworlds.models.dnd5e_state import (
    AbilityAdjustment,
    FeatSelection,
    GrantSource,
    RecordChoice,
    SenseGrant,
)
from afterworlds.models.rpg import PerceptionSight
from afterworlds.pipeline.rpg import hide, vision
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.services.dnd5e_state.turn import TurnCharacter
from tests.pipeline.rpg.test_ac1_contributor_comparison import REPO, _character
from tests.pipeline.rpg.test_creature_attacks import _bite, _resolve
from tests.pipeline.rpg.test_m2_hide import _creature_hide, _try
from tests.pipeline.rpg.test_prose_holds import _cond, _key, _mob, _set, _swing
from tests.pipeline.rpg.test_rage import selected_index
from tests.pipeline.rpg.test_weapon_attacks import _dice
from tests.services.dnd5e_state.builders import choice

CLUB = ["equipment.weapons.club"]
UNSEEN = "play.combat/unseen_target"


def _devils(picked: bool = True) -> TurnCharacter:
    """A Warlock 2 (the prerequisite; the builder's Elf: Darkvision 60)."""
    made = _character({"cls": "classes.warlock", "level": 2, "items": CLUB})
    if not picked:
        return made
    pick = choice(
        selected_index(),
        "devils-sight",
        "classes.warlock.eldritch_invocations",
        "eldritch_invocations",
        RecordChoice(record_key=vision.DEVILS_SIGHT),
    )
    state = made.stored.state
    return _set(made, choices=(*(state.choices or ()), pick))  # type: ignore[no-any-return]


def _ranger(level: int = 18) -> TurnCharacter:
    # A legal sheet records its subclass from level 3 (the SRD's Hunter).
    return _character(
        {
            "cls": "classes.ranger",
            "level": level,
            "sub": "classes.ranger.hunter",
            "items": CLUB,
        }
    )


def _boon(held: bool = True) -> TurnCharacter:
    """A Fighter 19 (Champion), the Epic Boon taken through its level-19
    Epic Boon feature."""
    made = _character(
        {
            "cls": "classes.fighter",
            "level": 19,
            "sub": "classes.fighter.champion",
            "items": CLUB,
        }
    )
    if not held:
        return made
    state = made.stored.state
    feat = FeatSelection(
        feat_record_key=vision.BOON_OF_TRUESIGHT,
        source=GrantSource(
            record_key="classes.fighter.epic_boon", component_key="epic_boon"
        ),
    )
    # Its Ability Score Increase, recorded as the sheet must (+1 Strength).
    increase = AbilityAdjustment(
        ability=AbilityScore.STRENGTH,
        amount=1,
        source=GrantSource(
            record_key=vision.BOON_OF_TRUESIGHT, component_key="ability_score_increase"
        ),
    )
    return _set(  # type: ignore[no-any-return]
        made,
        feats=(*(state.feats or ()), feat),
        ability_adjustments=(*(state.ability_adjustments or ()), increase),
    )


def _recorded(subject: TurnCharacter, sense: str, ft: int, source: str) -> Any:
    grant = SenseGrant(
        sense_record_key=sense, range_feet=ft, source=GrantSource(record_key=source)
    )
    return _set(subject, senses=(*(subject.stored.state.senses or ()), grant))


def _invisible_wolf() -> Any:
    return _set(_mob("animals.wolf"), conditions=(_cond(ConditionKind.INVISIBLE),))


def _held(record: str, call: Any) -> None:
    with pytest.raises(AdjudicationRefusal) as caught:
        call()
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY, caught.value
    assert record in caught.value.detail, caught.value.detail


def _disadvantage(record: Any) -> list[str]:
    return json.loads(record.modifiers_json)["disadvantage_sources"]  # type: ignore[no-any-return]


def test_the_sources_prerequisites_and_ranges_and_no_typed_grant() -> None:
    md = REPO / "docs/sources/community/dnd-5e-srd-markdown"
    classes = (md / "classes.md").read_text(encoding="utf-8").splitlines()
    feats = (md / "feats.md").read_text(encoding="utf-8").splitlines()
    assert classes[8990] == "#### Devil's Sight"
    assert classes[8992] == "_Prerequisite: Level 2+ Warlock_"
    assert classes[8994] == (
        "You can see normally in Dim Light and Darkness—both magical and "
        "nonmagical—within 120 feet of yourself."
    )
    assert classes[6405] == "#### Level 18: Feral Senses"
    assert classes[6407] == (
        "Your connection to the forces of nature grants you Blindsight with a "
        "range of 30 feet."
    )
    assert feats[174] == "#### Boon of Truesight"
    assert feats[176] == "_Epic Boon Feat (Prerequisite: Level 19+)_"
    assert feats[182] == "_Truesight._ You have Truesight with a range of 60 feet."
    ranges = {s.record: (s.range_ft, s.sense) for s in vision.PROSE_SIGHTS}
    assert ranges == {
        vision.WITCH_SIGHT: (30, vision.TRUESIGHT),
        vision.DEVILS_SIGHT: (120, None),
        vision.FERAL_SENSES: (30, vision.BLINDSIGHT),
        vision.BOON_OF_TRUESIGHT: (60, vision.TRUESIGHT),
    }
    index = selected_index()
    for record in ranges:
        found = index.record(record)
        assert found is not None, record
        # Prose: the binding types no sense grant, so it is held, not computed.
        assert not any(
            isinstance(ef.fact, SensoryCapabilityFact)
            for c in found.components
            for ef in c.facts
        ), record


# --- attacks ---------------------------------------------------------------


def test_devils_sight_attacking_into_magical_darkness_is_held_within_120_feet() -> None:
    wolf = _mob("animals.wolf")
    dark = {"target_light": "magical_darkness", "target_at_aimed_location": True}
    _held(vision.DEVILS_SIGHT, lambda: _swing(_devils(), wolf, distance_ft=10, **dark))
    _held(vision.DEVILS_SIGHT, lambda: _swing(_devils(), wolf, **dark))
    # Beyond 120 feet, and without the pick: Darkvision can't pierce it.
    far = _swing(_devils(), wolf, distance_ft=125, **dark)
    assert UNSEEN in _disadvantage(far)
    assert UNSEEN in _disadvantage(_swing(_devils(False), wolf, distance_ft=10, **dark))


def test_devils_sight_is_no_sense_of_the_invisible_and_is_not_held_there() -> None:
    record = _swing(_devils(), _invisible_wolf(), distance_ft=5)
    assert UNSEEN in _disadvantage(record)


def test_devils_sight_defending_against_a_creature_in_magical_darkness_is_held() -> (
    None
):
    seer, wolf = _devils(), _mob("animals.wolf")
    _held(
        vision.DEVILS_SIGHT,
        lambda: _resolve(
            _bite(wolf, seer, distance_ft=10, attacker_light="magical_darkness"),
            seer,
            {_key(wolf): wolf},
            _dice((19,), (3,)),
        ),
    )


def test_boon_of_truesight_defending_against_an_invisible_creature_is_held() -> None:
    """An Invisible creature attacking the holder, at 5 feet or unstated;
    beyond 60 feet nothing of it is read (the reader matrix)."""
    seer, hidden = _boon(), _invisible_wolf()
    for facts in ({"distance_ft": 5}, {}):
        _held(
            vision.BOON_OF_TRUESIGHT,
            lambda f=facts: _bite_at(hidden, seer, **f),  # type: ignore[misc]
        )
    assert vision.prose_sight(seer, 61, sees_invisible=True) == ()


def test_attacks_existing_holds_already_answer_are_not_reheld() -> None:
    """At these levels existing holds refuse before any sight is read: the
    Ranger 18's Superior Hunter's Prey (attacking) and Defensive Tactics
    (attacked), the Fighter 19's Superior Critical (attacking). Nothing is
    computed, so Feral Senses and the Boon add no hold there."""
    ranger, boon = _ranger(), _boon()
    # Beyond the sources' ranges (sight unchanged): the existing holds answer.
    far = {"distance_ft": 65, "target_at_aimed_location": True}
    for call, held in (
        (lambda: _swing(ranger, _invisible_wolf(), **far), "superior_hunters"),
        (lambda: _swing(boon, _invisible_wolf(), **far), "superior_critical"),
    ):
        detail = _refused_any(call)
        assert held in detail, detail
        assert "feral_senses" not in detail and "boon_of_truesight" not in detail
    # Within 30 feet the Ranger's sight is read first, and Feral Senses holds.
    _held(vision.FERAL_SENSES, lambda: _swing(ranger, _invisible_wolf(), distance_ft=5))
    detail = _refused_any(lambda: _bite_at(_invisible_wolf(), ranger, distance_ft=5))
    assert "feral_senses" in detail or "defensive_tactics" in detail, detail


def _bite_at(wolf: Any, seer: TurnCharacter, **facts: Any) -> Any:
    return _resolve(
        _bite(wolf, seer, **facts), seer, {_key(wolf): wolf}, _dice((19,), (3,))
    )


def _refused_any(call: Any) -> str:
    with pytest.raises(AdjudicationRefusal) as caught:
        call()
    return caught.value.detail


def _advantage(record: Any) -> list[str]:
    return json.loads(record.modifiers_json)["advantage_sources"]  # type: ignore[no-any-return]


UNSEEN_ATTACKER = "play.combat/unseen_attacker"


def test_without_the_source_the_same_characters_play_as_before() -> None:
    for plain in (_boon(held=False), _devils(False)):
        record = _bite_at(_invisible_wolf(), plain, distance_ft=5)
        assert UNSEEN_ATTACKER in _advantage(record)


def test_ordinary_sight_of_a_visible_creature_is_never_held() -> None:
    for seer in (_devils(), _boon()):
        record = _bite_at(_mob("animals.wolf"), seer, distance_ft=5)
        assert UNSEEN_ATTACKER not in _advantage(record)
    assert _swing(_devils(), _mob("animals.wolf"), distance_ft=5).total is not None


@pytest.mark.parametrize(
    ("who", "sense", "ft", "source"),
    [
        (_ranger, vision.BLINDSIGHT, 30, vision.FERAL_SENSES),
        (_boon, vision.TRUESIGHT, 60, vision.BOON_OF_TRUESIGHT),
    ],
)
def test_a_grant_recorded_as_a_typed_sense_is_computed_not_held(
    who: Any, sense: str, ft: int, source: str
) -> None:
    seer = _recorded(who(), sense, ft, source)
    assert vision.prose_sight(seer, None) == ()
    seen = vision.sees(seer, light="bright", distance_ft=5, invisible=True)
    assert seen == vision.Seen(True, sense)
    if who is _boon:  # the Ranger's attacks stay held by Defensive Tactics
        record = _bite_at(_invisible_wolf(), seer, distance_ft=5)
        assert UNSEEN_ATTACKER not in _advantage(record)


# --- the shared reader and checks ------------------------------------------


@pytest.mark.parametrize(
    ("who", "record", "light", "invisible", "distance", "held"),
    [
        # Seen either way: only a Perception check reads the obscurement.
        (_devils, vision.DEVILS_SIGHT, "dim", False, 100, False),
        (_devils, vision.DEVILS_SIGHT, "darkness", False, 50, True),  # no gray
        (_devils, vision.DEVILS_SIGHT, "magical_darkness", False, 120, True),
        (_devils, vision.DEVILS_SIGHT, "magical_darkness", False, 121, False),
        (_devils, vision.DEVILS_SIGHT, "dim", False, 50, False),  # Darkvision
        (_devils, vision.DEVILS_SIGHT, "heavily_obscured", False, 5, False),
        (_devils, vision.DEVILS_SIGHT, "bright", True, 5, False),
        (_ranger, vision.FERAL_SENSES, "heavily_obscured", True, 30, True),
        (_ranger, vision.FERAL_SENSES, "heavily_obscured", True, 31, False),
        (_ranger, vision.FERAL_SENSES, "bright", False, 5, False),
        (_boon, vision.BOON_OF_TRUESIGHT, "magical_darkness", False, 60, True),
        (_boon, vision.BOON_OF_TRUESIGHT, "magical_darkness", False, 61, False),
        (_boon, vision.BOON_OF_TRUESIGHT, "heavily_obscured", True, 5, False),
        (_boon, vision.BOON_OF_TRUESIGHT, "dim", False, 5, False),
    ],
)
def test_the_shared_reader_holds_only_where_the_source_changes_it(
    who: Any, record: str, light: str, invisible: bool, distance: int, held: bool
) -> None:
    seer = who()

    def seen(subject: Any) -> vision.Seen:
        return vision.sees(
            subject,
            light=light,  # type: ignore[arg-type]
            distance_ft=distance,
            invisible=invisible,
        )

    plain = {
        vision.DEVILS_SIGHT: lambda: _devils(False),
        vision.FERAL_SENSES: lambda: _ranger(17),
        vision.BOON_OF_TRUESIGHT: lambda: _boon(held=False),
    }[record]
    if held:
        _held(record, lambda: seen(seer))
    else:
        assert seen(seer) == seen(plain())


def test_perception_relying_on_sight_is_held_where_it_could_change() -> None:
    # In range each lifts Darkvision's Darkness Disadvantage (Blindsight
    # sees without physical sight); Devil's Sight lifts Dim Light's too.
    for seer, record, light, ft in (
        (_devils(), vision.DEVILS_SIGHT, "darkness", 20),
        (_devils(), vision.DEVILS_SIGHT, "dim", 100),  # beyond Darkvision's 60
        (_ranger(), vision.FERAL_SENSES, "darkness", 30),
        (_ranger(), vision.FERAL_SENSES, "magical_darkness", 20),
        (_boon(), vision.BOON_OF_TRUESIGHT, "darkness", 20),
    ):
        dark = PerceptionSight(light=light, distance_ft=ft)  # type: ignore[arg-type]
        _held(record, lambda s=seer, d=dark: vision.perception_sources(s, d))  # type: ignore[misc]
        bright = PerceptionSight(light="bright", distance_ft=20)
        assert vision.perception_sources(seer, bright) == ()
    # Beyond Feral Senses' 30 feet: Darkvision's Disadvantage, as without it.
    far = PerceptionSight(light="darkness", distance_ft=40)
    assert vision.perception_sources(_ranger(), far) == vision.perception_sources(
        _ranger(17), far
    )


@pytest.mark.parametrize(
    ("who", "record"),
    [
        (_devils, vision.DEVILS_SIGHT),
        (_boon, vision.BOON_OF_TRUESIGHT),
    ],
)
def test_a_creature_hiding_from_the_holder_is_held_before_any_die(
    who: Any, record: str
) -> None:
    seer, wolf = who(), _mob("animals.wolf")
    refused = _try(seer, _creature_hide(wolf, seer), wolf)
    assert isinstance(refused, AdjudicationRefusal)
    assert record in refused.detail


def test_where_existing_sight_already_answers_feral_senses_is_not_held() -> None:
    """The hide (Darkness, 30 feet): the Ranger's Elf Darkvision already sees
    the hider, in gray either way, so whether Blindsight sees it changes
    nothing a hide reads and it refuses as for any Darkvision observer."""
    for seer in (_ranger(), _ranger(17)):
        wolf = _mob("animals.wolf")
        refused = _try(seer, _creature_hide(wolf, seer), wolf)
        assert isinstance(refused, AdjudicationRefusal)
        assert "an enemy can see the hider" in refused.detail
        assert vision.FERAL_SENSES not in refused.detail


def test_after_a_same_turn_hide_only_senses_of_the_invisible_are_held() -> None:
    wolf = _mob("animals.wolf")
    for seer, record in (
        (_ranger(), vision.FERAL_SENSES),
        (_boon(), vision.BOON_OF_TRUESIGHT),
    ):
        with pytest.raises(AdjudicationRefusal) as caught:
            hide.same_turn(
                _bite(wolf, seer, attacker_sees_target=True),
                [_creature_hide(wolf, seer)],
                seer,
            )
        assert record in caught.value.detail
    # Boon's 60 feet reach 40; Feral Senses' 30 don't.
    boon = _boon()
    with pytest.raises(AdjudicationRefusal):
        hide.same_turn(
            _bite(wolf, boon, attacker_sees_target=True, distance_ft=40),
            [_creature_hide(wolf, boon)],
            boon,
        )
    ranger = _ranger()
    hide.same_turn(
        _bite(wolf, ranger, attacker_sees_target=True, distance_ft=40),
        [_creature_hide(wolf, ranger)],
        ranger,
    )
    # Devil's Sight sees no Invisible subject: nothing of it is asked.
    devils = _devils()
    hide.same_turn(
        _bite(wolf, devils, attacker_sees_target=True),
        [_creature_hide(wolf, devils)],
        devils,
    )
