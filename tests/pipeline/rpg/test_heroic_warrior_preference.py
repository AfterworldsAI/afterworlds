"""#231 C24 -- Heroic Inspiration's standing hidden-roll preference, offered
as a Champion gains Heroic Warrior (Fighter 10), as Resourceful's is.

``classes.md``:4807: *"During combat, you can give yourself Heroic Inspiration
whenever you start your turn without it."* A hidden D20 Test never asks
(Owner, 12 December 2026): the stored preference decides, absent saves it.

Proved here on the C24 oracle's own records and on C23, which does not type
Heroic Warrior (each loaded by path, so the untyped case does not depend on
which release the tree currently resolves): the offer follows the
Fighter class level and the typed gain, a Human's Resourceful choice is not
asked again, and the advancement pick is offered only by the level that gains
it, refused elsewhere and stored only when the player sends it. Fighter 10 is
not yet an admitted advancement level (``REVIEWED_LEVELS``), so the level
offer is exercised beneath that guard.
"""

from __future__ import annotations

from functools import lru_cache

import pytest

from afterworlds.ingestion.mechanical.oracle import (
    COMMITTED_ORACLE_DIR,
    load_accepted_inputs,
)
from afterworlds.ingestion.mechanical.representation import DieSize
from afterworlds.models.dnd5e_state import (
    ClassLevel,
    Dnd5eCharacterState,
    HitPointGain,
    OriginSelection,
)
from afterworlds.pipeline.rpg import advancement
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.validation import (
    heroic_inspiration_preference_offered,
    validate_character,
)
from tests.services.dnd5e_state.builders import index_for, legal_character

FIGHTER = "classes.fighter"
CHAMPION = "classes.fighter.champion"
HUMAN = "character_origins.human"
PREFERENCE = "heroic_inspiration_hidden_reroll"
_ORACLE = "srd-5-2-1-corpus-8781d4e0-a3b-{}.json"


@lru_cache(maxsize=2)
def _index(candidate: str) -> AuthorityIndex:
    return index_for(
        load_accepted_inputs(COMMITTED_ORACLE_DIR / _ORACLE.format(candidate))
    )


def _fighter(
    index: AuthorityIndex,
    level: int,
    subclass: str | None = CHAMPION,
    species: str | None = None,
) -> Dnd5eCharacterState:
    state = legal_character(
        index, FIGHTER, level, hit_die=DieSize.D10, subclass=subclass
    )
    gains = (HitPointGain(method="level_1"),) + (HitPointGain(method="fixed"),) * (
        level - 1
    )
    update: dict[str, object] = {"hit_point_gains": gains}
    if species is not None:
        update["species"] = OriginSelection(record_key=species)
    return state.model_copy(update=update)


@pytest.fixture
def fighter_10_admitted(monkeypatch: pytest.MonkeyPatch) -> AuthorityIndex:
    """C24, beneath the admission guard: Fighter 10 is refused today (its
    fourth Weapon Mastery and unreviewed level), and admitting it is not this
    change. Every other part of the level offer runs as it does."""
    monkeypatch.setattr(advancement, "gain_refusal", lambda *_: None)
    return _index("c24")


def test_fighter_10_is_not_yet_an_advancement_level() -> None:
    """Why the advancement offer is unreachable today: setup is the only
    route by which a Champion 10 gains Heroic Warrior."""
    index = _index("c24")
    assert advancement.gain_refusal(index, _fighter(index, 9), FIGHTER)
    assert advancement.level_choices(index, _fighter(index, 9), FIGHTER) is None


@pytest.mark.parametrize(
    ("level", "subclass", "offered"),
    [
        (9, CHAMPION, False),
        (10, CHAMPION, True),
        (20, CHAMPION, True),
        (10, None, False),
    ],
)
def test_offered_from_the_fighter_level_heroic_warrior_is_gained(
    level: int, subclass: str | None, offered: bool
) -> None:
    index = _index("c24")
    state = _fighter(index, level, subclass)
    assert heroic_inspiration_preference_offered(index, state) is offered


def test_a_multiclass_counts_the_fighter_level_only() -> None:
    index = _index("c24")
    nine = _fighter(index, 9)
    assert nine.classes is not None
    wizard = ClassLevel(class_record_key="classes.wizard", level=1, hit_die=DieSize.D6)
    state = nine.model_copy(update={"classes": (*nine.classes, wizard)})
    assert heroic_inspiration_preference_offered(index, state) is False


def test_not_offered_where_heroic_warrior_is_untyped() -> None:
    """Recorded C23: Heroic Warrior refuses in play, so nothing is offered,
    and a stored choice is refused by the validator."""
    index = _index("c23")
    state = _fighter(index, 10)
    assert heroic_inspiration_preference_offered(index, state) is False
    stored = state.model_copy(update={PREFERENCE: "reroll_natural_1"})
    assert PREFERENCE in [f.path for f in validate_character(index, stored)]


def test_a_champion_10_may_store_the_preference() -> None:
    index = _index("c24")
    stored = _fighter(index, 10).model_copy(update={PREFERENCE: "reroll_natural_1"})
    assert PREFERENCE not in [f.path for f in validate_character(index, stored)]
    early = _fighter(index, 9).model_copy(update={PREFERENCE: "reroll_natural_1"})
    assert PREFERENCE in [f.path for f in validate_character(index, early)]


def test_the_level_that_gains_heroic_warrior_offers_it(
    fighter_10_admitted: AuthorityIndex,
) -> None:
    index = fighter_10_admitted
    nine = _fighter(index, 9)
    found = advancement.level_choices(index, nine, FIGHTER)
    assert found is not None and found.heroic_preference
    # Nothing else is asked at that level.
    assert (found.subclasses, found.primal_knowledge) == ((), False)


@pytest.mark.parametrize(
    ("level", "subclass", "species"),
    [
        (10, CHAMPION, None),  # gained already: no second ask
        (9, None, None),  # not a Champion
        (9, CHAMPION, HUMAN),  # Resourceful's choice already offered
    ],
)
def test_no_other_level_asks(
    fighter_10_admitted: AuthorityIndex,
    level: int,
    subclass: str | None,
    species: str | None,
) -> None:
    index = fighter_10_admitted
    state = _fighter(index, level, subclass, species)
    found = advancement.level_choices(index, state, FIGHTER)
    assert found is None or not found.heroic_preference
    assert advancement.picks_refusal(
        found,
        advancement.LevelPicks(heroic_inspiration_hidden_reroll="reroll_natural_1"),
    )


def test_absent_saves_it_and_a_pick_is_stored(
    fighter_10_admitted: AuthorityIndex,
) -> None:
    index = fighter_10_admitted
    nine = _fighter(index, 9)
    found = advancement.level_choices(index, nine, FIGHTER)
    fixed = HitPointGain(method="fixed")
    saved, told = advancement.gained(index, nine, FIGHTER, fixed)
    assert saved.heroic_inspiration_hidden_reroll is None
    assert not any("Heroic Inspiration" in t for t in told)
    picks = advancement.LevelPicks(heroic_inspiration_hidden_reroll="reroll_natural_1")
    assert advancement.picks_refusal(found, picks) is None
    spent, told = advancement.gained(index, nine, FIGHTER, fixed, picks=picks)
    assert spent.heroic_inspiration_hidden_reroll == "reroll_natural_1"
    assert any("Heroic Warrior" in t for t in told)
    assert PREFERENCE not in [f.path for f in validate_character(index, spent)]
    wrong = advancement.LevelPicks(heroic_inspiration_hidden_reroll="always")
    assert advancement.picks_refusal(found, wrong)


def test_a_humans_choice_is_kept_through_the_level(
    fighter_10_admitted: AuthorityIndex,
) -> None:
    index = fighter_10_admitted
    for kept in (None, "reroll_natural_1"):
        human = _fighter(index, 9, species=HUMAN).model_copy(update={PREFERENCE: kept})
        found = advancement.level_choices(index, human, FIGHTER)
        assert advancement.picks_refusal(found, advancement.LevelPicks()) is None
        after = advancement.gained_state(
            index, human, FIGHTER, HitPointGain(method="fixed")
        )
        assert after.heroic_inspiration_hidden_reroll == kept
