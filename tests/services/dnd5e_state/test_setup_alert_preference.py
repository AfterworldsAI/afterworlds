"""#231 M2 -- a Criminal's origin feat is Alert, gained at setup, so the
candidate offers its hidden-Initiative swap preference (a hidden roll never
asks; absent the hero neither swaps nor agrees). Through the accept route on
a real database with the bound release's records.

The bound release (C28) types both Alert rules, so the preference is
offered. The negative control stands an untyped binding in by patching
:func:`.alert.typed` to ``False`` (the reader's own refusals are proven in
``tests/pipeline/rpg/test_m2_alert.py``): nothing is offered and Accept
refuses it. Every other step is the route's own, validation included.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

from afterworlds.models.dnd5e_state import Dnd5eCharacterState
from afterworlds.pipeline.rpg import alert
from tests.services.dnd5e_state.builders import (
    complete_character,
    real_index,
    rebackgrounded,
    with_legal_grants,
)
from tests.services.dnd5e_state.conftest import Table
from tests.services.dnd5e_state.test_setup_acquisition_preferences import (
    _accept,
    _candidate,
    _refused,
    _stored,
)

Seeder = Callable[..., None]
TAKE = {"alert_hidden_initiative": "take_higher"}


def _fighter(background: str = "character_origins.criminal") -> Dnd5eCharacterState:
    index = real_index()
    base = complete_character(index, "classes.fighter", 1)
    return with_legal_grants(index, rebackgrounded(index, base, background))


def test_untyped_nothing_is_offered_and_accept_refuses_it(
    table: Table, srd_content: Seeder, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(alert, "typed", lambda _index: False)
    story, shown = _candidate(table, srd_content, _fighter())
    assert any(f.feat_record_key == alert.ALERT for f in _fighter().feats or ())
    assert shown.alert_preference_offered is False
    refused = _refused(
        table, story, {"expected_candidate_revision": shown.revision, **TAKE}
    )
    assert refused.status_code == 422
    assert "Alert" in refused.error.message
    assert _stored(table, story) is None


@pytest.mark.parametrize(("sent", "kept"), [({}, None), (TAKE, "take_higher")])
def test_on_the_bound_release_an_alert_hero_sets_it_on_accept(
    table: Table,
    srd_content: Seeder,
    sent: dict[str, Any],
    kept: Any,
) -> None:
    """Not swapping is the default and is stored as absent."""
    _, other = _candidate(table, srd_content, _fighter("character_origins.soldier"))
    assert other.alert_preference_offered is False
    story, shown = _candidate(table, srd_content, _fighter())
    assert shown.alert_preference_offered is True
    _accept(table, story, {"expected_candidate_revision": shown.revision, **sent})
    state = _stored(table, story)
    assert state is not None
    assert state.alert_hidden_initiative == kept
