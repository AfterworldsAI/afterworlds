"""CRD Issue 15d -- the player records their character's base Armor Class.

``playing-the-game.md`` "Only One Base AC": with more than one way to
calculate it, the character uses one, and the player chooses it. The sheet's
``base_armor_class`` owns the choice; the player sets and changes it between
rolls through the sheet (the ``base-armor-class`` request, the Primal
Knowledge preference's conventions). Incoming attacks only read it: with none
recorded where the calculations differ they refuse before any die
(``tests/pipeline/orchestrator/test_base_armor_class_turn.py``), and nothing
asks at the attack, so no hidden attack is revealed.

The choice is offered only where the effective authority types the gained
alternative as one fact, as the recorded, selected release does. The
superseded C18 (its pinned file) did not; an in-memory variant of the
authority the database-bound sheet loads, with the component as C18 recorded
it, offers nothing and refuses a request. Whether a Shield ends it is play's,
turn by turn: such a fact is still offered.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable
from uuid import UUID

import pytest

from afterworlds.api import rpg_sheet as seam
from afterworlds.api.dto import RpgBaseArmorClassRequest
from afterworlds.api.errors import ApiErrorResponse
from afterworlds.ingestion.mechanical.representation import fact_from_payload
from afterworlds.models.dnd5e_state import BaseArmorClass, Dnd5eCharacterState
from afterworlds.services import rpg_sheet
from afterworlds.services.dnd5e_state import validation
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.errors import (
    AffectedEventsPendingError,
    InvalidStateError,
    StaleRevisionError,
)
from afterworlds.services.dnd5e_state.store import StoredCharacter
from tests.pipeline.rpg.test_rage import c18_index, reverted_to_c18, selected_index
from tests.pipeline.rpg.test_rage_combat import (
    _UNARMORED_DEFENSE,
    UNARMORED,
    _replaced,
)
from tests.services.dnd5e_state.builders import legal_character, real_index
from tests.services.dnd5e_state.conftest import (
    NOW,
    Table,
    add_unresolved_sequence,
    complete_sequence,
)
from tests.services.dnd5e_state.test_primal_knowledge_exchange import human_barbarian
from tests.services.dnd5e_state.test_sheet_repair import in_story, reloaded

Seeder = Callable[..., None]
BOTH = ["default", "unarmored_defense"]


def _disabled(index: AuthorityIndex) -> AuthorityIndex:
    """In-memory variant: *index* with C19's Unarmored Defense fact ended by
    a Shield, which no attack executes (no recorded release types it)."""
    records = dict(index.records)
    records[UNARMORED] = _replaced(
        records[UNARMORED],
        "unarmored_defense",
        [fact_from_payload({**_UNARMORED_DEFENSE, "shield_allowed": False})],
    )
    return dataclasses.replace(index, records=records)


def _untyped(index: AuthorityIndex) -> AuthorityIndex:
    """In-memory variant: *index* with the component as C18 recorded it."""
    return reverted_to_c18((UNARMORED, "unarmored_defense"), base=index)


def monk() -> Dnd5eCharacterState:
    """A Monk 1: its own Unarmored Defense is not the Barbarian's, and is
    offered by its own name."""
    return legal_character(real_index(), "classes.monk", 1)


def fighter() -> Dnd5eCharacterState:
    """A Fighter 1: no alternative base at all."""
    return legal_character(real_index(), "classes.fighter", 1)


def _legacy() -> Dnd5eCharacterState:
    """A Barbarian 2 stored before the choice existed: none recorded."""
    return human_barbarian().model_copy(update={"base_armor_class": None})


def _set(table: Table, story: UUID, choice: str, revision: int) -> StoredCharacter:
    with table.factory() as s, s.begin():
        return rpg_sheet.set_base_armor_class(
            s, story, choice, expected_revision=revision, now=NOW
        )


def _request(choice: str, revision: int) -> RpgBaseArmorClassRequest:
    return RpgBaseArmorClassRequest(
        expected_sheet_revision=revision,
        base_armor_class=choice,  # type: ignore[arg-type]
    )


def test_the_choices_follow_the_effective_typed_fact() -> None:
    selected = selected_index()
    assert validation.base_armor_class_options(selected, _legacy()) == tuple(BOTH)
    # Not offered: the superseded C18 (and C19 with its component) types none.
    for untyped in (c18_index(), _untyped(selected)):
        assert validation.base_armor_class_options(untyped, _legacy()) == ()
    # Offered: a fact a Shield ends (inert behind one, in play); the Monk's.
    assert validation.base_armor_class_options(_disabled(selected), _legacy()) == (
        tuple(BOTH)
    )
    assert validation.base_armor_class_options(selected, monk()) == (
        "default",
        "monk_unarmored_defense",
    )
    assert validation.base_armor_class_options(selected, fighter()) == ()


@pytest.mark.parametrize(
    "variant",
    [pytest.param(_untyped, id="c18-component-untyped")],
)
def test_without_an_executable_fact_nothing_is_offered_or_written(
    table: Table,
    srd_content: Seeder,
    monkeypatch: pytest.MonkeyPatch,
    variant: Callable[[AuthorityIndex], AuthorityIndex],
) -> None:
    """GET offers nothing, and POST is refused with nothing written, for
    either choice: the sheet never promises what an attack would refuse."""
    loaded = rpg_sheet.authority_index
    monkeypatch.setattr(
        rpg_sheet, "authority_index", lambda *a, **kw: variant(loaded(*a, **kw))
    )
    story, sheet = in_story(table, srd_content, old := _legacy())
    view = seam.read_sheet_view(table.factory, story)
    assert (view.base_armor_class_options, view.base_armor_class) == ([], None)
    for choice in BOTH:
        with pytest.raises(ApiErrorResponse) as caught:
            seam.run_base_armor_class(table.factory, story, _request(choice, 1))
        assert caught.value.status_code == 422, caught.value.error
        assert reloaded(table, sheet) == (1, old)


def test_a_legacy_sheet_records_and_changes_it_through_the_seam(
    table: Table, srd_content: Seeder
) -> None:
    """Not chosen yet: the view offers both; the player records the default,
    reads it after a reload, then changes it to Unarmored Defense."""
    story, sheet = in_story(table, srd_content, old := _legacy())
    view = seam.read_sheet_view(table.factory, story)
    assert (view.base_armor_class_options, view.base_armor_class) == (BOTH, None)
    done = seam.run_base_armor_class(table.factory, story, _request("default", 1))
    assert (done.sheet_revision, done.base_armor_class) == (2, "default")
    revision, state = reloaded(table, sheet)
    assert (revision, state.base_armor_class) == (2, BaseArmorClass())
    # Nothing else of the sheet moved.
    assert state.model_copy(update={"base_armor_class": None}) == old
    done = seam.run_base_armor_class(
        table.factory, story, _request("unarmored_defense", 2)
    )
    assert (done.sheet_revision, done.base_armor_class) == (3, "unarmored_defense")
    state = reloaded(table, sheet)[1]
    assert state.base_armor_class == validation.base_armor_class_of("unarmored_defense")
    assert validation.validate_character(real_index(), state) == ()
    assert seam.read_sheet_view(table.factory, story).base_armor_class == (
        "unarmored_defense"
    )


def test_a_stale_or_retried_write_changes_nothing(
    table: Table, srd_content: Seeder
) -> None:
    story, sheet = in_story(table, srd_content, _legacy())
    _set(table, story, "unarmored_defense", revision=1)
    after = reloaded(table, sheet)
    for choice in ("unarmored_defense", "default"):
        with pytest.raises(StaleRevisionError):
            _set(table, story, choice, revision=1)
    with pytest.raises(ApiErrorResponse) as caught:
        seam.run_base_armor_class(table.factory, story, _request("default", 1))
    assert (caught.value.status_code, caught.value.error.error_code) == (
        409,
        "sheet_revision_stale",
    )
    # The stored choice again, at the current revision, writes nothing.
    _set(table, story, "unarmored_defense", revision=2)
    assert reloaded(table, sheet) == after


def test_no_change_lands_mid_roll_and_the_refusal_names_no_roll(
    table: Table, srd_content: Seeder
) -> None:
    """While a roll or turn of the story is unresolved (a hidden attack among
    them) the change gets the generic in-flight answer every sheet change
    gets; once it resolves, the change lands."""
    story, sheet = in_story(table, srd_content, old := _legacy())
    with table.factory() as s, s.begin():
        sequence = add_unresolved_sequence(s, story, sheet)
    with pytest.raises(AffectedEventsPendingError) as caught:
        _set(table, story, "default", revision=1)
    assert str(caught.value) == (
        "finish the roll or turn in progress before changing the sheet"
    )
    assert reloaded(table, sheet) == (1, old)
    with table.factory() as s, s.begin():
        complete_sequence(s, sequence)
    _set(table, story, "default", revision=1)
    assert reloaded(table, sheet)[1].base_armor_class == BaseArmorClass()


@pytest.mark.parametrize(
    ("state", "choice"),
    [
        pytest.param(monk, "unarmored_defense", id="the-barbarians-for-a-monk"),
        pytest.param(fighter, "default", id="nothing-to-choose"),
        pytest.param(_legacy, "mage_armor", id="not-an-option"),
    ],
)
def test_a_choice_the_sheet_does_not_offer_writes_nothing(
    table: Table,
    srd_content: Seeder,
    state: Callable[[], Dnd5eCharacterState],
    choice: str,
) -> None:
    story, sheet = in_story(table, srd_content, old := state())
    with pytest.raises(InvalidStateError) as caught:
        _set(table, story, choice, revision=1)
    assert caught.value.failures[0].path == "base_armor_class"
    assert reloaded(table, sheet) == (1, old)
