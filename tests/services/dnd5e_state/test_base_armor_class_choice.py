"""CRD Issue 15d -- the player records their character's base Armor Class.

``playing-the-game.md`` "Only One Base AC": with more than one way to
calculate it, the character uses one, and the player chooses it. The sheet's
``base_armor_class`` owns the choice; the player sets and changes it between
rolls through the sheet (the ``base-armor-class`` request, the Primal
Knowledge preference's conventions). Incoming attacks only read it: with none
recorded where the calculations differ they refuse before any die
(``tests/pipeline/orchestrator/test_base_armor_class_turn.py``), and nothing
asks at the attack, so no hidden attack is revealed.

The choice is offered only where the effective authority types Barbarian
Unarmored Defense as ``defense.armor_class`` executes it. The selected C18
does not, so the database-bound sheet here gets C19's proposed fact layered
onto the authority it loads (``typed``); without it (C18 as selected) or with
it disabled, nothing is offered and a request is refused.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable
from typing import Any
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


def _with_unarmored(index: AuthorityIndex, **payload: Any) -> AuthorityIndex:
    """*index* with C19's proposed Unarmored Defense fact (schema 31),
    changed by *payload*."""
    records = dict(index.records)
    records[UNARMORED] = _replaced(
        records[UNARMORED],
        "unarmored_defense",
        [fact_from_payload({**_UNARMORED_DEFENSE, **payload})],
    )
    return dataclasses.replace(index, records=records)


@pytest.fixture()
def typed(monkeypatch: pytest.MonkeyPatch) -> None:
    """The sheet owner's loaded authority, with the fact typed."""
    loaded = rpg_sheet.authority_index
    monkeypatch.setattr(
        rpg_sheet,
        "authority_index",
        lambda *a, **kw: _with_unarmored(loaded(*a, **kw)),
    )


def monk() -> Dnd5eCharacterState:
    """A Monk 1: its own Unarmored Defense is not the Barbarian's, and is not
    offered here."""
    return legal_character(real_index(), "classes.monk", 1)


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
    selected = real_index()
    assert validation.base_armor_class_options(
        _with_unarmored(selected), _legacy()
    ) == tuple(BOTH)
    # Not offered: the selected C18 does not type it; the fact disabled (a
    # Shield ends it, which no attack executes); a Monk.
    assert validation.base_armor_class_options(selected, _legacy()) == ()
    disabled = _with_unarmored(selected, shield_allowed=False)
    assert validation.base_armor_class_options(disabled, _legacy()) == ()
    assert validation.base_armor_class_options(_with_unarmored(selected), monk()) == ()


@pytest.mark.parametrize(
    "authority",
    [
        pytest.param({}, id="selected-c18-untyped"),
        pytest.param({"shield_allowed": False}, id="c19-fact-disabled"),
    ],
)
def test_without_an_executable_fact_nothing_is_offered_or_written(
    table: Table,
    srd_content: Seeder,
    monkeypatch: pytest.MonkeyPatch,
    authority: dict[str, Any],
) -> None:
    """GET offers nothing, and POST is refused with nothing written, for
    either choice: the sheet never promises what an attack would refuse."""
    if authority:
        loaded = rpg_sheet.authority_index
        monkeypatch.setattr(
            rpg_sheet,
            "authority_index",
            lambda *a, **kw: _with_unarmored(loaded(*a, **kw), **authority),
        )
    story, sheet = in_story(table, srd_content, old := _legacy())
    view = seam.read_sheet_view(table.factory, story)
    assert (view.base_armor_class_options, view.base_armor_class) == ([], None)
    for choice in BOTH:
        with pytest.raises(ApiErrorResponse) as caught:
            seam.run_base_armor_class(table.factory, story, _request(choice, 1))
        assert caught.value.status_code == 422, caught.value.error
        assert reloaded(table, sheet) == (1, old)


@pytest.mark.usefixtures("typed")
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


@pytest.mark.usefixtures("typed")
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


@pytest.mark.usefixtures("typed")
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


@pytest.mark.usefixtures("typed")
@pytest.mark.parametrize(
    ("state", "choice"),
    [
        pytest.param(monk, "unarmored_defense", id="monk-unarmored-defense"),
        pytest.param(monk, "default", id="nothing-to-choose"),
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
