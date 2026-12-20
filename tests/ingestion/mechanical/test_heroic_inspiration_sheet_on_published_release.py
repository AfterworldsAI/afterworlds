"""CRD Issue 15d (#231 M1): the GameMaster's Heroic Inspiration on the
player's own sheet, over HTTP on the published-release store.

The sheet view shows the character's actual holding (``heroic_inspiration``)
and stored hidden-roll preference, never who gave it or why. A character that
first got Heroic Inspiration from the GameMaster, and that no gain source
(Resourceful, Heroic Warrior) offered the preference to at setup or
advancement, is offered that same preference on the sheet: set it, unset it,
or leave it (saved on hidden rolls, the default). Same app, store and
scripted GameMaster as the award's own witness
(``test_heroic_inspiration_award_on_published_release.py``): the published,
recorded C25 under its certification (``c25_selected``), nothing injected.
The untyped case removes the award fact where each reader builds authority.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from afterworlds.models.dnd5e_state import Dnd5eCharacterState
from afterworlds.models.enums import DiceHandling, RpgPlayStatus
from afterworlds.persistence.crud.session_state import (
    get_rpg_session_state_by_story,
    update_rpg_session_state,
)
from afterworlds.pipeline.rpg import inspiration, rerolls
from afterworlds.services import rpg_sheet
from afterworlds.services.dnd5e_state import service
from afterworlds.services.dnd5e_state import turn as turn_reader
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from tests.ingestion.mechanical.test_bounded_d20_on_published_release import (
    NOW,
    PACKAGE,
    _roll,
    _rpg_story,
    _turn,
    client,
    g1_store,
    gm,
)
from tests.ingestion.mechanical.test_heroic_inspiration_award_on_published_release import (  # noqa: E501
    MARKER,
    _award,
)
from tests.pipeline.rpg.test_inspiration_award import c25_selected
from tests.pipeline.rpg.test_rage import _with_facts
from tests.services.dnd5e_state.test_primal_knowledge_exchange import (
    human_barbarian,
)

__all__ = ["c25_selected", "client", "g1_store", "gm"]  # fixtures used by pytest

PREF = "heroic-inspiration-preference"
HIDDEN = rerolls.HIDDEN_NATURAL_1


def _readers(
    monkeypatch: pytest.MonkeyPatch,
    transform: Callable[[AuthorityIndex], AuthorityIndex],
) -> None:
    """*transform* applied for every reader the award and the sheet use: the
    turn's and the sheet owner's authority, and the index the character
    store validates a write against (only there: its other readers stay)."""
    for module in (turn_reader, rpg_sheet):
        real = module.authority_index
        monkeypatch.setattr(
            module,
            "authority_index",
            lambda *a, _real=real, **k: transform(_real(*a, **k)),
        )
    validate = service.validate_character
    monkeypatch.setattr(
        service,
        "validate_character",
        lambda index, state: validate(transform(index), state),
    )


@pytest.fixture()
def untyped(monkeypatch: pytest.MonkeyPatch) -> None:
    """The award untyped, as on the published C24, whatever is selected."""
    _readers(monkeypatch, lambda i: _with_facts({inspiration._GAINING: ()}, i))


def _sheet(client: TestClient, story: str) -> dict[str, Any]:
    resp = client.get(f"/api/stories/{story}/rpg/sheet")
    assert resp.status_code == 200, resp.text
    body: dict[str, Any] = resp.json()
    return body


def _stored(client: TestClient, story: str) -> Dnd5eCharacterState:
    with client.app.state.session_factory() as s:
        rpg = get_rpg_session_state_by_story(s, UUID(story))
        assert rpg is not None
        return service.read_character(s, rpg.character_sheet_id).state


def _set(client: TestClient, story: str, revision: int, value: str | None) -> Any:
    return client.post(
        f"/api/stories/{story}/rpg/sheet/{PREF}",
        json={
            "expected_sheet_revision": revision,
            "heroic_inspiration_hidden_reroll": value,
        },
    )


def _story_with(client: TestClient, state: Dnd5eCharacterState) -> str:
    """An in-play story whose character is *state* (as ``_rpg_story``)."""
    story = _rpg_story(client, in_play=False)
    with client.app.state.session_factory() as s:
        rpg = get_rpg_session_state_by_story(s, UUID(story))
        assert rpg is not None
        service.create_character(s, rpg.character_sheet_id, PACKAGE, state, now=NOW)
        update_rpg_session_state(
            s,
            rpg.model_copy(
                update={
                    "play_status": RpgPlayStatus.IN_PLAY,
                    "dice_handling": DiceHandling.AI_ROLLS,
                    "gm_cheating": False,
                }
            ),
        )
        s.commit()
    return story


def _spend(client: TestClient, gm: list[Any], story: str) -> None:
    """A shown check whose reroll the Sojourner takes, expending it."""
    gm.append([_roll()])
    paused = _turn(client, story, "I climb the rain-slick wall.")
    assert paused["disposition"] == "delivered", paused
    pending = client.get(f"/api/stories/{story}/rpg/pending-interaction").json()
    decision = pending["interaction"]["pending_decision"]
    # A sheet change waits for the roll in progress, refused as every other.
    view = _sheet(client, story)
    busy = _set(client, story, view["sheet_revision"], None)
    assert (busy.status_code, busy.json()["error_code"]) == (409, "turn_in_flight")
    resp = client.post(
        f"/api/stories/{story}/rpg/decisions",
        json={
            "decision_request_id": decision["decision_request_id"],
            "expected_decision_revision": decision["decision_revision"],
            "option_id": f"{rerolls.HEROIC}:0",
        },
    )
    assert resp.status_code == 200, resp.text
    resumed = client.post(
        f"/api/stories/{story}/rpg/sequences/{resp.json()['sequence_id']}/resume"
    )
    assert resumed.status_code == 200, resumed.text
    assert resumed.json()["disposition"] == "delivered", resumed.json()


def test_with_the_award_untyped_the_sheet_shows_the_holding_and_offers_nothing(
    client: TestClient, untyped: None
) -> None:
    """As on the published C24: the stored preference is not admitted either."""
    story = _rpg_story(client)
    view = _sheet(client, story)
    assert view["heroic_inspiration"] is False
    assert view["heroic_inspiration_hidden_reroll"] is None
    assert view["heroic_inspiration_preference_offered"] is False
    refused = _set(client, story, view["sheet_revision"], HIDDEN)
    assert refused.status_code == 422, refused.text
    assert _sheet(client, story)["sheet_revision"] == view["sheet_revision"]
    assert _stored(client, story).heroic_inspiration_hidden_reroll is None


def test_a_gm_award_offers_the_preference_on_the_owners_sheet(
    client: TestClient, gm: list[Any], c25_selected: Any
) -> None:
    story = _rpg_story(client)  # an Elf Wizard: no gain source of its own
    other = _rpg_story(client)
    before = _sheet(client, story)
    assert (
        before["heroic_inspiration"],
        before["heroic_inspiration_preference_offered"],
    ) == (False, False)
    # Not offered before any award: nothing written.
    early = _set(client, story, before["sheet_revision"], HIDDEN)
    assert early.status_code == 422, early.text

    gm.append(_award())
    body = _turn(client, story, "I hold the bridge until the last one crosses.")
    assert body["disposition"] == "delivered", body.get("pipeline_error_summary")
    view = _sheet(client, story)
    assert view["heroic_inspiration"] is True
    assert view["heroic_inspiration_preference_offered"] is True
    # Left unchanged, it stays the default: saved on hidden rolls.
    assert view["heroic_inspiration_hidden_reroll"] is None
    assert view["sheet_revision"] == before["sheet_revision"] + 1  # the award
    assert MARKER not in str(view)
    # Another story's character is its own subject: no holding, no offer.
    elsewhere = _sheet(client, other)
    assert (
        elsewhere["heroic_inspiration"],
        elsewhere["heroic_inspiration_preference_offered"],
    ) == (False, False)
    refused = _set(client, other, elsewhere["sheet_revision"], HIDDEN)
    assert refused.status_code == 422, refused.text

    # A stale revision writes nothing.
    stale = _set(client, story, view["sheet_revision"] - 1, HIDDEN)
    assert (stale.status_code, stale.json()["error_code"]) == (
        409,
        "sheet_revision_stale",
    )
    assert _stored(client, story).heroic_inspiration_hidden_reroll is None

    revision = view["sheet_revision"]
    resp = _set(client, story, revision, HIDDEN)
    assert resp.status_code == 200, resp.text
    assert resp.json()["heroic_inspiration_hidden_reroll"] == HIDDEN
    assert resp.json()["sheet_revision"] == revision + 1
    # Reloaded: the view and the store agree.
    assert _sheet(client, story)["heroic_inspiration_hidden_reroll"] == HIDDEN
    assert _stored(client, story).heroic_inspiration_hidden_reroll == HIDDEN
    # The same value again writes nothing; unsetting restores the default.
    same = _set(client, story, revision + 1, HIDDEN)
    assert same.json()["sheet_revision"] == revision + 1
    cleared = _set(client, story, revision + 1, None)
    assert cleared.json()["heroic_inspiration_hidden_reroll"] is None
    again = _set(client, story, revision + 2, HIDDEN)
    assert again.status_code == 200, again.text

    # Spent on a shown roll: the sheet shows it spent, the choice kept.
    _spend(client, gm, story)
    spent = _sheet(client, story)
    assert spent["heroic_inspiration"] is False
    assert spent["heroic_inspiration_hidden_reroll"] == HIDDEN
    assert spent["heroic_inspiration_preference_offered"] is True
    assert _stored(client, story).heroic_inspiration is False

    # Awarded again: held again, the choice still kept.
    gm.append(_award())
    assert _turn(client, story, "And again.")["disposition"] == "delivered"
    held = _sheet(client, story)
    assert (held["heroic_inspiration"], held["heroic_inspiration_hidden_reroll"]) == (
        True,
        HIDDEN,
    )
    assert MARKER not in str(held)


def test_an_award_beside_a_roll_offers_it_too(
    client: TestClient, gm: list[Any], c25_selected: Any
) -> None:
    story = _rpg_story(client)
    gm.append(_award(_roll()))
    rolled = _turn(client, story, "I climb the wall with the child on my back.")
    assert rolled["disposition"] == "delivered", rolled
    view = _sheet(client, story)
    assert (
        view["heroic_inspiration"],
        view["heroic_inspiration_preference_offered"],
    ) == (True, True)
    resp = _set(client, story, view["sheet_revision"], HIDDEN)
    assert resp.status_code == 200, resp.text
    assert _stored(client, story).heroic_inspiration_hidden_reroll == HIDDEN


def test_a_gain_sources_setup_choice_stands_after_a_gm_award(
    client: TestClient, gm: list[Any], c25_selected: Any
) -> None:
    """A Human's preference is Resourceful's, set at setup: the award offers
    nothing over it and cannot change it."""
    story = _story_with(
        client,
        human_barbarian().model_copy(
            update={"heroic_inspiration_hidden_reroll": HIDDEN}
        ),
    )
    gm.append(_award())
    assert _turn(client, story, "I hold the bridge.")["disposition"] == "delivered"
    view = _sheet(client, story)
    assert view["heroic_inspiration"] is True
    assert view["heroic_inspiration_hidden_reroll"] == HIDDEN
    assert view["heroic_inspiration_preference_offered"] is False
    refused = _set(client, story, view["sheet_revision"], None)
    assert refused.status_code == 422, refused.text
    assert _stored(client, story).heroic_inspiration_hidden_reroll == HIDDEN
