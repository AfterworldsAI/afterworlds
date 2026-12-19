"""CRD Issue 15d (#231 M1): the stored Heroic Inspiration hidden-roll
preference of a character with no gain source of its own (an Elf Wizard: no
Resourceful, no Heroic Warrior) is admitted only where the binding types the
GameMaster's award and the reroll (recorded C25), and refused where it does
not (recorded C24, lifted). The sheet offers it only after an award is on
the record (``test_heroic_inspiration_sheet_on_published_release.py``)."""

from __future__ import annotations

from afterworlds.services.dnd5e_state import validation
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from tests.pipeline.rpg.test_inspiration_award import GAINING, c24_lifted, c25
from tests.pipeline.rpg.test_rage import _with_facts
from tests.services.dnd5e_state.builders import complete_character

FIELD = "heroic_inspiration_hidden_reroll"


def _named(index: AuthorityIndex, preference: str | None) -> bool:
    state = complete_character(index, "classes.wizard", 3).model_copy(
        update={FIELD: preference}
    )
    assert not validation.heroic_inspiration_preference_offered(index, state)
    return any(f.path == FIELD for f in validation.validate_character(index, state))


def test_admitted_where_the_award_is_typed() -> None:
    assert validation.heroic_inspiration_award_allows_preference(c25())
    assert not _named(c25(), "reroll_natural_1")


def test_refused_where_the_award_is_untyped() -> None:
    assert not validation.heroic_inspiration_award_allows_preference(c24_lifted())
    assert _named(c24_lifted(), "reroll_natural_1")
    # The same C25 with the award fact removed: refused again.
    stripped = _with_facts({GAINING: ()}, c25())
    assert _named(stripped, "reroll_natural_1")
    # Unset is never a fault.
    assert not _named(c24_lifted(), None)
