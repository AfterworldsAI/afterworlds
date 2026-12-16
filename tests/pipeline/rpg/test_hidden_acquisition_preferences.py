"""#231 C24 -- the standing hidden preferences set at acquisition (Owner
guidance: set preferences at acquisition; favour the player where there is
no tradeoff).

* Heroic Warrior (``classes.md``:4807) on a hidden ``begin_turn``: never
  asked; absent the free Heroic Inspiration is taken, ``decline`` refuses it.
* Relentless Endurance (``character-origins.md``:323) on a hidden drop: never
  asked; absent the limited use is saved, ``use`` spends it.

A shown edge or drop still asks whatever is stored. Proved on the recorded,
selected C24 (the peer helpers assert its facts) and, for the untyped cases,
on the components as C23 recorded them.
"""

from __future__ import annotations

from typing import Any

import pytest

from afterworlds.models.dnd5e_state import HitPointGain
from afterworlds.pipeline.rpg import advancement, orc, saves
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import RefusalKind
from afterworlds.services.dnd5e_state.turn import with_effects
from afterworlds.services.dnd5e_state.validation import (
    heroic_warrior_preference_offered,
    relentless_endurance_preference_offered,
    validate_character,
)
from tests.pipeline.rpg.test_champion_c24 import (
    INDOMITABLE,
    _begin,
    _champion,
    _Deciding,
    _dying_champion_10,
    _edge,
    _fight,
    _refused_turn,
    _with,
    c23_index,
)
from tests.pipeline.rpg.test_falls_c24 import as_c23
from tests.pipeline.rpg.test_heroic_warrior_preference import (
    FIGHTER,
    HUMAN,
    _fighter,
    _index,
    fighter_10_admitted,
)
from tests.pipeline.rpg.test_relentless_endurance_c24 import (
    PART,
    _Answers,
    _drop,
    _HiddenAnswers,
    _hp,
    _orc,
    _used,
)

__all__ = ["fighter_10_admitted"]  # the imported fixture is used below

TURN = "heroic_warrior_hidden_turn"
DROP = "relentless_endurance_hidden_drop"
GAINED = ("heroic_inspiration", "true")


# -- Heroic Warrior on a hidden begin_turn -----------------------------------


def test_a_hidden_turn_with_decline_stored_starts_without_it() -> None:
    champion10 = _with(_champion(10), **{TURN: "decline"})
    dice = _Deciding("heroic_warrior")
    provenance, effects = _begin(champion10, dice, _fight(champion10), hidden=True)
    assert dice.asked == [] and GAINED not in effects
    assert provenance["heroic_warrior"]["result"] == "declined"
    assert provenance["heroic_warrior"]["chosen_by"] == "standing_preference"


@pytest.mark.parametrize("stored", [None, "decline"])
def test_a_shown_turn_still_asks_whatever_is_stored(stored: str | None) -> None:
    champion10 = _with(_champion(10), **{TURN: stored})
    dice = _Deciding("heroic_warrior")
    provenance, effects = _begin(champion10, dice, _fight(champion10))
    assert len(dice.asked) == 1 and GAINED in effects
    assert "chosen_by" not in provenance["heroic_warrior"]


@pytest.mark.parametrize(
    ("hidden", "stored", "previewed"),
    [(True, None, True), (True, "decline", False), (False, None, False)],
)
def test_the_preview_carries_a_hidden_gain(
    hidden: bool, stored: str | None, previewed: bool
) -> None:
    """Later operations in the Turn are checked on the state after it: a
    hidden gain is certain, a shown one is the player's decision."""
    champion10 = _with(_champion(10), **{TURN: stored})
    effects = D20RulesSystemAdapter().preview_effects(
        _edge(champion10, hidden), champion10, {}, _fight(champion10)
    )
    assert (GAINED in [(e.target, e.value_json) for e in effects]) is previewed


def test_an_untyped_heroic_warrior_still_refuses_a_hidden_turn() -> None:
    champion10 = _champion(10, c23_index())
    refusal = _refused_turn(
        RefusalKind.UNSUPPORTED_CAPABILITY, champion10, _fight(champion10), hidden=True
    )
    assert "heroic_warrior" in refusal.detail


def test_beneath_indomitable_a_hidden_gain_comes_before_the_death_save(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The hidden gain is bound for the death save's reroll, as a shown one."""
    monkeypatch.setattr(
        saves,
        "SAVE_CONTRIBUTORS",
        {k: v for k, v in saves.SAVE_CONTRIBUTORS.items() if k != INDOMITABLE},
    )
    champion10 = _dying_champion_10()
    dice = _Deciding(None, 12)
    dice.spent_effects = {}  # type: ignore[attr-defined]  # a sequence's
    provenance, effects = _begin(champion10, dice, _fight(champion10), hidden=True)
    assert dice.asked == [] and effects[0] == GAINED
    assert provenance["heroic_warrior"]["result"] == "gained"
    holder = dice.holders[("character", str(champion10.subject_id))]  # type: ignore[attr-defined]
    assert holder.heroic is not None


# -- Relentless Endurance on a hidden drop -----------------------------------


def test_a_shown_drop_still_asks_with_use_stored() -> None:
    hero = _orc(4, **{DROP: "use"})
    dice = _Answers(orc.DROP)
    taken = _drop(hero, dice)
    assert len(dice.asked) == 1 and taken.outcome == "unconscious_and_dying"
    assert _used(with_effects(hero, list(taken.effects))) == 0


def test_a_hidden_drop_with_use_stored_spends_the_use() -> None:
    hero = _orc(4, **{DROP: "use"})
    dice = _HiddenAnswers()
    taken = _drop(hero, dice)
    after = with_effects(hero, list(taken.effects))
    assert dice.asked == [] and _hp(after) == 1 and _used(after) == 1
    assert taken.endurance is not None
    assert taken.endurance["chosen_by"] == "standing_preference"


# -- Offered and validated ---------------------------------------------------


def test_relentless_endurance_is_offered_to_a_typed_orc_only() -> None:
    orc4 = _orc(4)
    index = orc4.index
    assert index is not None
    state = orc4.stored.state
    assert relentless_endurance_preference_offered(index, state) is True
    stored = state.model_copy(update={DROP: "use"})
    assert DROP not in [f.path for f in validate_character(index, stored)]
    untyped = as_c23(PART)
    assert relentless_endurance_preference_offered(untyped, state) is False
    assert DROP in [f.path for f in validate_character(untyped, stored)]
    elf = _orc(
        4,
        species=state.species.model_copy(  # type: ignore[union-attr]
            update={"record_key": "character_origins.elf"}
        ),
    ).stored.state
    assert relentless_endurance_preference_offered(index, elf) is False


@pytest.mark.parametrize(
    ("level", "subclass", "offered"),
    [
        (9, "classes.fighter.champion", False),
        (10, "classes.fighter.champion", True),
        (10, None, False),
    ],
)
def test_heroic_warrior_is_offered_from_the_level_it_is_gained(
    level: int, subclass: str | None, offered: bool
) -> None:
    index = _index("c24")
    state = _fighter(index, level, subclass)
    assert heroic_warrior_preference_offered(index, state) is offered
    stored = state.model_copy(update={TURN: "decline"})
    assert (TURN in [f.path for f in validate_character(index, stored)]) is not offered


def test_heroic_warrior_untyped_offers_nothing() -> None:
    index = _index("c23")
    assert heroic_warrior_preference_offered(index, _fighter(index, 10)) is False


# -- Gained by advancement (dormant: Fighter 10 is not yet admitted) ---------


@pytest.mark.parametrize("species", [None, HUMAN])
def test_the_level_gaining_heroic_warrior_asks_its_hidden_turn(
    fighter_10_admitted: Any, species: str | None
) -> None:
    """Asked of a Human too, whose reroll choice Resourceful already made."""
    index = fighter_10_admitted
    nine = _fighter(index, 9, species=species)
    found = advancement.level_choices(index, nine, FIGHTER)
    assert found is not None and found.warrior_preference
    fixed = HitPointGain(method="fixed")
    kept, told = advancement.gained(index, nine, FIGHTER, fixed)
    assert kept.heroic_warrior_hidden_turn is None
    assert not any("Heroic Warrior" in t for t in told)
    picks = advancement.LevelPicks(heroic_warrior_hidden_turn="decline")
    assert advancement.picks_refusal(found, picks) is None
    declined, told = advancement.gained(index, nine, FIGHTER, fixed, picks=picks)
    assert declined.heroic_warrior_hidden_turn == "decline"
    assert any("Heroic Warrior" in t for t in told)
    assert TURN not in [f.path for f in validate_character(index, declined)]
    wrong = advancement.LevelPicks(heroic_warrior_hidden_turn="gain")
    assert advancement.picks_refusal(found, wrong)


@pytest.mark.parametrize(
    ("level", "subclass"), [(10, "classes.fighter.champion"), (9, None)]
)
def test_no_other_level_asks_the_hidden_turn(
    fighter_10_admitted: Any, level: int, subclass: str | None
) -> None:
    index = fighter_10_admitted
    found = advancement.level_choices(index, _fighter(index, level, subclass), FIGHTER)
    assert found is None or not found.warrior_preference
    picks = advancement.LevelPicks(heroic_warrior_hidden_turn="decline")
    assert advancement.picks_refusal(found, picks)
