"""#231 C24 -- the hidden-drop and hidden-turn preferences are set on Accept
(Owner guidance: set preferences at acquisition; favour the player where
there is no tradeoff), through the accept route on a real database with the
bound release's records.

* Relentless Endurance (an Orc): absent saves the limited use on a hidden
  drop; ``use`` spends it.
* Heroic Warrior (Champion 10): absent takes the free Heroic Inspiration as a
  hidden turn begins; ``decline`` does not.

The GM cannot author either (``test_setup_acquisition_preferences``).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from pydantic import ValidationError

from afterworlds.api.dto import RpgAcceptCharacterRequest
from tests.services.dnd5e_state.builders import legal_character, real_index
from tests.services.dnd5e_state.conftest import Table
from tests.services.dnd5e_state.test_setup_acquisition_preferences import (
    _accept,
    _candidate,
    _refused,
    _stored,
)
from tests.services.dnd5e_state.test_setup_heroic_warrior_preference import (
    _champion,
)
from tests.services.dnd5e_state.test_sheet_advancement import as_orc

Seeder = Callable[..., None]
DROP = "relentless_endurance_hidden_drop"
TURN = "heroic_warrior_hidden_turn"


def _orc() -> Any:
    """A legal Wizard 1 as an Orc: the Elf's Keen Senses skill dropped."""
    state = as_orc(legal_character(real_index(), "classes.wizard", 1))
    skills = tuple(
        g
        for g in state.skill_proficiencies or ()
        if g.source.record_key != "character_origins.elf"
    )
    return state.model_copy(update={"skill_proficiencies": skills})


def test_each_is_offered_only_where_its_feature_is_gained(
    table: Table, srd_content: Seeder
) -> None:
    _, orc = _candidate(table, srd_content, _orc())
    _, elf = _candidate(table, srd_content, legal_character(real_index()))
    _, ninth = _candidate(table, srd_content, _champion(9))
    _, tenth = _candidate(table, srd_content, _champion(10))
    for shown in (orc, elf, ninth, tenth):
        assert shown.problems == [], shown.problems
    assert [s.relentless_endurance_preference_offered for s in (orc, elf)] == [
        True,
        False,
    ]
    assert [s.heroic_warrior_preference_offered for s in (ninth, tenth)] == [
        False,
        True,
    ]
    assert orc.heroic_warrior_preference_offered is False
    assert tenth.relentless_endurance_preference_offered is False


@pytest.mark.parametrize(
    ("build", "field", "sent", "kept"),
    [
        ("orc", DROP, None, None),
        ("orc", DROP, "use", "use"),
        ("champion", TURN, None, None),
        ("champion", TURN, "decline", "decline"),
    ],
)
def test_set_on_accept_absent_is_the_default(
    table: Table,
    srd_content: Seeder,
    build: str,
    field: str,
    sent: str | None,
    kept: str | None,
) -> None:
    character = _orc() if build == "orc" else _champion(10)
    story, shown = _candidate(table, srd_content, character)
    body: dict[str, Any] = {"expected_candidate_revision": shown.revision}
    if sent is not None:
        body[field] = sent
    _accept(table, story, body)
    state = _stored(table, story)
    assert state is not None and getattr(state, field) == kept


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        (DROP, "use", "no Relentless Endurance"),
        (TURN, "decline", "has not gained Heroic Warrior"),
    ],
)
def test_refused_where_not_offered(
    table: Table, srd_content: Seeder, field: str, value: str, message: str
) -> None:
    story, shown = _candidate(table, srd_content, _champion(9))
    refused = _refused(
        table, story, {"expected_candidate_revision": shown.revision, field: value}
    )
    assert refused.status_code == 422 and message in refused.error.message
    assert _stored(table, story) is None


@pytest.mark.parametrize(("field", "value"), [(DROP, "always"), (TURN, "gain")])
def test_an_unknown_value_is_refused_by_the_request(field: str, value: str) -> None:
    with pytest.raises(ValidationError):
        RpgAcceptCharacterRequest.model_validate(
            {"expected_candidate_revision": 1, field: value}
        )
