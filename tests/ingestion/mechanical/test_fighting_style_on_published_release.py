"""CRD Issue 15d (#231) M1: a Fighting Style chosen by the player through the
product, on the published, selected release (C26 types the choice).

``create_app`` on a private copy of the published-release store (the 15c
``g1_store``), an entitled Sojourner and a Fighter 1 at 300 XP wearing Chain
Mail with no style chosen yet (a legacy sheet: test-only seeding). Every
step after is a player route over HTTP on real persistence:

1. the unchosen style is offered on the sheet and on the level offer, never
   blocks the level, and grants nothing (no Defense in the Armor Class);
2. Defense is chosen through the sheet repair (preview writes nothing;
   confirm; reload), and the play reader's Armor Class gains +1;
3. a feat not offered, or Defense again, is refused with nothing written;
4. Fighter 2 offers replacing Defense; Archery is previewed, confirmed and
   reloaded, and Defense's +1 is gone.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi.testclient import TestClient

from afterworlds.pipeline.rpg import defense
from afterworlds.services.dnd5e_state.turn import load_turn_character
from tests.ingestion.mechanical.test_bounded_d20_on_published_release import (
    NOW,
    client,
    g1_store,
    gm,
)
from tests.ingestion.mechanical.test_rage_on_published_release import _story
from tests.ingestion.mechanical.test_xp_advancement_on_published_release import (
    _sheet,
    _stored,
)
from tests.services.dnd5e_state.test_sheet_revision import LEVEL_1, fighter

__all__ = ["client", "g1_store", "gm"]  # fixtures used by pytest

FEATURE = "classes.fighter.fighting_style"
PICK = f"fighting_style:{FEATURE}:fighting_style:feat:"
DEFENSE, ARCHERY = "feats.defense", "feats.archery"
STYLES = {ARCHERY, DEFENSE, "feats.great_weapon_fighting", "feats.two_weapon_fighting"}
CHAIN_MAIL = "equipment.armor.chain_mail"


def _post(client: TestClient, story: str, route: str, body: dict[str, Any]) -> Any:
    return client.post(f"/api/stories/{story}/rpg/sheet/{route}", json=body)


def _style_choice(view: dict[str, Any]) -> dict[str, Any] | None:
    found = [
        c
        for c in view["grant_choices"]
        if any(o["key"].startswith(PICK) for o in c["options"])
    ]
    assert len(found) <= 1, found
    return found[0] if found else None


def _offer(view: dict[str, Any]) -> dict[str, Any]:
    (offer,) = [o for o in view["offers"] if o["class_level"] == 2]
    return offer


def _armor_class(client: TestClient, sheet: str) -> Any:
    """The Armor Class the play reader computes from the reloaded sheet."""
    with client.app.state.session_factory() as s:
        return defense.armor_class(load_turn_character(s, UUID(sheet), now=NOW))


def _styles(client: TestClient, story: str) -> list[str]:
    state = _stored(client, story)[1]
    return [
        f.feat_record_key for f in state.feats or () if f.source.record_key == FEATURE
    ]


def test_a_fighting_style_is_chosen_played_and_replaced_over_http(
    client: TestClient,
) -> None:
    unchosen = fighter((LEVEL_1,), 11).model_copy(update={"experience_points": 300})
    story, sheet = _story(client, CHAIN_MAIL, character=unchosen)

    # 1. Pending: offered on the sheet and the level, blocking nothing.
    view = _sheet(client, story)
    choice = _style_choice(view)
    assert choice is not None and choice["remaining"] == 1
    assert {o["key"].removeprefix(PICK) for o in choice["options"]} == STYLES
    assert view["problems"] == [] and view["advancement_available"] is True
    assert view["grant_problems"] == []  # a choice to make, not a fault
    offer = _offer(view)
    assert offer["refusal"] is None
    assert set(offer["fighting_style_options"]) == STYLES
    assert offer["fighting_style_replacing"] is None
    plain = _armor_class(client, sheet)
    assert "defense" not in plain.breakdown  # nothing unearned

    # 2. Defense through the sheet: preview, confirm, reload.
    at = view["sheet_revision"]
    body = {"expected_sheet_revision": at, "choose": [PICK + DEFENSE]}
    preview = _post(client, story, "repair", {**body, "confirm": False})
    assert preview.status_code == 200, preview.text
    assert any("defense" in g for g in preview.json()["proposal"]["grants"])
    assert _stored(client, story)[0] == at and _styles(client, story) == []
    done = _post(client, story, "repair", {**body, "confirm": True})
    assert done.status_code == 200, done.text
    reread = _sheet(client, story)
    assert reread["sheet_revision"] == at + 1 and _style_choice(reread) is None
    assert reread["grant_problems"] == []
    assert _styles(client, story) == [DEFENSE]
    held = _armor_class(client, sheet)
    assert held.breakdown["defense"] == 1 and held.value == plain.value + 1

    # 3. Not offered (an invented style, or Defense again): nothing written.
    for key in (PICK + "feats.alert", PICK + DEFENSE):
        refused = _post(
            client,
            story,
            "repair",
            {"expected_sheet_revision": at + 1, "choose": [key], "confirm": True},
        )
        assert refused.status_code == 422, refused.text
    assert _stored(client, story)[0] == at + 1
    assert _styles(client, story) == [DEFENSE]

    # 4. Fighter 2 replaces Defense with Archery: preview, confirm, reload.
    offer = _offer(reread)
    assert offer["fighting_style_replacing"] == DEFENSE
    assert set(offer["fighting_style_options"]) == STYLES - {DEFENSE}
    advance = {
        "expected_sheet_revision": at + 1,
        "class_record_key": "classes.fighter",
        "method": "fixed",
    }
    unoffered = _post(
        client,
        story,
        "advance",
        {**advance, "fighting_style": DEFENSE, "confirm": True},
    )
    assert unoffered.status_code == 422, unoffered.text
    preview = _post(
        client,
        story,
        "advance",
        {**advance, "fighting_style": ARCHERY, "confirm": False},
    )
    assert preview.status_code == 200, preview.text
    assert preview.json()["level_gain"]["fighting_style"] == ARCHERY
    assert _stored(client, story)[0] == at + 1 and _styles(client, story) == [DEFENSE]
    gained = _post(
        client,
        story,
        "advance",
        {**advance, "fighting_style": ARCHERY, "confirm": True},
    )
    assert gained.status_code == 200, gained.text
    final = _sheet(client, story)
    assert (final["level"], final["sheet_revision"]) == (2, at + 2)
    assert _style_choice(final) is None
    assert _styles(client, story) == [ARCHERY]
    after = _armor_class(client, sheet)
    assert "defense" not in after.breakdown and after.value == plain.value
