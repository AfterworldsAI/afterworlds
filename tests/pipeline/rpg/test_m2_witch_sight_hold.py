"""#231 M2: Witch Sight is held by name wherever it could decide a sight.

"Witch Sight. Prerequisite: Level 15+ Warlock. You have Truesight with a
range of 30 feet" (``classes.md``:9164-9168). No binding types it (prose;
the Warlock is M3). C29 computes sight from senses, so without this hold a
holder's Truesight would silently be left out: it would attack an Invisible
creature at Disadvantage, and be attacked by one at Advantage.

The holder is a legal Warlock 15 (the prerequisite), its pick recorded under
Eldritch Invocations as the sheet records it; no grant is synthesised. The
hold refuses before any die, through the shared sense reader
(:func:`.vision.sees`), only where a Truesight of 30 feet would change what
is computed: never beyond 30 feet, in fog (Truesight is no Blindsight), in
ordinary light on a visible creature, or for anyone else.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import ConditionKind
from afterworlds.models.dnd5e_state import RecordChoice
from afterworlds.models.rpg import PerceptionSight
from afterworlds.pipeline.rpg import hide, vision
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.services.dnd5e_state.turn import TurnCharacter
from tests.pipeline.rpg.test_ac1_contributor_comparison import _character
from tests.pipeline.rpg.test_creature_attacks import _bite, _resolve
from tests.pipeline.rpg.test_m2_hide import _club, _creature_hide, _try
from tests.pipeline.rpg.test_prose_holds import _cond, _key, _mob, _set, _swing
from tests.pipeline.rpg.test_rage import selected_index
from tests.pipeline.rpg.test_weapon_attacks import _dice
from tests.services.dnd5e_state.builders import choice


def _warlock(witch_sight: bool = True) -> TurnCharacter:
    """A Warlock 15 (the builder's Elf: Darkvision 60) holding a Club, with
    Witch Sight picked under Eldritch Invocations."""
    made = _character(
        {"cls": "classes.warlock", "level": 15, "items": ["equipment.weapons.club"]}
    )
    if not witch_sight:
        return made
    state = made.stored.state
    pick = choice(
        selected_index(),
        "witch-sight",
        "classes.warlock.eldritch_invocations",
        "eldritch_invocations",
        RecordChoice(record_key=vision.WITCH_SIGHT),
    )
    return _set(made, choices=(*(state.choices or ()), pick))  # type: ignore[no-any-return]


def _invisible_wolf() -> Any:
    return _set(_mob("animals.wolf"), conditions=(_cond(ConditionKind.INVISIBLE),))


def _held(call: Any) -> None:
    with pytest.raises(AdjudicationRefusal) as caught:
        call()
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY, caught.value
    assert vision.WITCH_SIGHT in caught.value.detail
    assert "Truesight 30 feet" in caught.value.detail


def test_the_source_prerequisite_and_range() -> None:
    from tests.pipeline.rpg.test_ac1_contributor_comparison import REPO

    lines = (
        (REPO / "docs/sources/community/dnd-5e-srd-markdown/classes.md")
        .read_text(encoding="utf-8")
        .splitlines()
    )
    assert lines[9163] == "#### Witch Sight"
    assert lines[9165] == "_Prerequisite: Level 15+ Warlock_"
    assert lines[9167] == "You have Truesight with a range of 30 feet."
    assert vision.WITCH_SIGHT_FT == 30
    assert selected_index().record(vision.WITCH_SIGHT) is not None


@pytest.mark.parametrize("distance", [5, None])
def test_the_holder_attacking_an_invisible_creature_is_held_before_any_die(
    distance: int | None,
) -> None:
    facts = {} if distance is None else {"distance_ft": distance}
    _held(lambda: _swing(_warlock(), _invisible_wolf(), **facts))


@pytest.mark.parametrize("distance", [5, None])
def test_an_invisible_creature_attacking_the_holder_is_held_before_any_die(
    distance: int | None,
) -> None:
    seer, hidden = _warlock(), _invisible_wolf()
    facts = {} if distance is None else {"distance_ft": distance}
    _held(
        lambda: _resolve(
            _bite(hidden, seer, **facts),
            seer,
            {_key(hidden): hidden},
            _dice((19,), (3,)),
        )
    )


def test_without_witch_sight_the_same_warlock_rolls_at_disadvantage() -> None:
    """The unrelated control: the computed sight is unchanged for a sheet
    that records no Witch Sight."""
    record = _swing(_warlock(witch_sight=False), _invisible_wolf(), distance_ft=5)
    assert (
        "play.combat/unseen_target"
        in json.loads(record.modifiers_json)["disadvantage_sources"]
    )


def test_ordinary_sight_of_a_visible_creature_is_never_held() -> None:
    record = _swing(_warlock(), _mob("animals.wolf"), distance_ft=5)
    assert record.total is not None


@pytest.mark.parametrize(
    ("light", "invisible", "distance", "held"),
    [
        # Truesight sees the Invisible and pierces Darkness within 30 feet.
        ("bright", True, 30, True),
        ("darkness", False, 10, True),  # unobscured, not Darkvision's gray
        ("magical_darkness", False, 10, True),
        # Unstated, its range could reach.
        ("bright", True, None, True),
        # Beyond 30 feet, or in fog (Truesight is not Blindsight): unchanged.
        ("bright", True, 31, False),
        ("magical_darkness", False, 31, False),
        ("heavily_obscured", True, 5, False),
        ("heavily_obscured", False, 5, False),
        # Light Truesight changes nothing in.
        ("bright", False, 5, False),
        ("dim", False, 5, False),
    ],
)
def test_the_shared_reader_holds_only_where_30_feet_of_truesight_changes_it(
    light: str, invisible: bool, distance: int | None, held: bool
) -> None:
    def seen(subject: Any) -> vision.Seen:
        return vision.sees(
            subject,
            light=light,  # type: ignore[arg-type]
            distance_ft=distance,
            invisible=invisible,
        )

    if held:
        _held(lambda: seen(_warlock()))
    elif distance is not None:
        assert seen(_warlock()) == seen(_warlock(witch_sight=False))


def test_perception_relying_on_sight_is_held_where_it_could_change() -> None:
    seer = _warlock()
    _held(
        lambda: vision.perception_sources(
            seer, PerceptionSight(light="darkness", distance_ft=10)
        )
    )
    # Bright Light: nothing to lift; beyond the range: Darkvision's Disadvantage.
    assert (
        vision.perception_sources(seer, PerceptionSight(light="bright", distance_ft=10))
        == ()
    )
    assert vision.perception_sources(
        seer, PerceptionSight(light="darkness", distance_ft=40)
    ) == vision.perception_sources(
        _warlock(witch_sight=False), PerceptionSight(light="darkness", distance_ft=40)
    )


def test_a_creature_hiding_from_the_holder_is_held_before_any_die() -> None:
    """The holder as a hide's observer (Darkness, 30 feet): Darkvision's gray
    sight or Truesight would decide; refused before the hide's die."""
    seer, wolf = _warlock(), _mob("animals.wolf")
    refused = _try(seer, _creature_hide(wolf, seer), wolf)
    assert isinstance(refused, AdjudicationRefusal)
    assert vision.WITCH_SIGHT in refused.detail


def test_after_a_same_turn_hide_the_holder_is_held_before_any_die() -> None:
    """Should the hide succeed, the hidden (Invisible) side's sight would be
    the Truesight's: refused up front, in both directions, unless the stated
    distance is beyond its range."""
    seer, wolf = _warlock(), _mob("animals.wolf")
    its = [_creature_hide(wolf, seer)]
    with pytest.raises(AdjudicationRefusal) as caught:
        hide.same_turn(
            _club(wolf, distance_ft=5, target_at_aimed_location=True), its, seer
        )
    assert vision.WITCH_SIGHT in caught.value.detail
    with pytest.raises(AdjudicationRefusal) as caught:
        hide.same_turn(_bite(wolf, seer, attacker_sees_target=True), its, seer)
    assert vision.WITCH_SIGHT in caught.value.detail
    # Beyond 30 feet the Truesight can't reach: nothing of it is asked.
    hide.same_turn(
        _bite(wolf, seer, attacker_sees_target=True, distance_ft=40), its, seer
    )
    # The same hide facing a Warlock without it: nothing of Witch Sight.
    plain = _warlock(witch_sight=False)
    hide.same_turn(
        _bite(wolf, plain, attacker_sees_target=True),
        [_creature_hide(wolf, plain)],
        plain,
    )
