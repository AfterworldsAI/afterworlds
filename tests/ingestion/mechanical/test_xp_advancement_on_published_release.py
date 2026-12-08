"""CRD Issue 15d AC2 (#231) through the product: the GameMaster's award in an
ordinary Turn reaches level 2, and the player gains it from the sheet routes.

``create_app`` on a private copy of the published-release store (the
recorded C14 successor), the fake provider and an entitled Sojourner (the
15c ``client`` fixture). Only the GameMaster's adjudication output is
scripted; the Turn, the award, the sheet read and the level gain are the
production ones, over HTTP, on real persistence.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

import sqlalchemy as sa
from fastapi.testclient import TestClient

from afterworlds.persistence.crud.session_state import get_rpg_session_state_by_story
from afterworlds.persistence.orm.dnd5e_state import RpgSheetAdvancementORM
from afterworlds.services.dnd5e_state import service
from tests.ingestion.mechanical.test_bounded_d20_on_published_release import (
    NOW,
    _rpg_story,
    _turn,
    client,
    g1_store,
    gm,
)
from tests.services.dnd5e_state.test_sheet_revision import FIXED, LEVEL_1, fighter

__all__ = ["client", "g1_store", "gm"]  # fixtures used by pytest

#: The recorded C14 successor's projection (``tests/pipeline/rpg/test_certification``).
C14_PROJECTION = UUID("0c04114b-1e10-5eca-807c-176a5e0c124a")
REASON = "Drove the three ghouls from the crypt"


def _stored(client: TestClient, story: str) -> tuple[int, Any]:
    with client.app.state.session_factory() as s:
        rpg = get_rpg_session_state_by_story(s, UUID(story))
        assert rpg is not None
        found = service.read_character(s, rpg.character_sheet_id)
        return found.revision, found.state


def _events(client: TestClient, story: str) -> list[tuple[str, int, str | None]]:
    with client.app.state.session_factory() as s:
        rows = s.scalars(
            sa.select(RpgSheetAdvancementORM)
            .where(RpgSheetAdvancementORM.story_id == story)
            .order_by(RpgSheetAdvancementORM.sequence)
        ).all()
        return [(r.kind, r.sheet_revision, r.turn_id) for r in rows]


def _sheet(client: TestClient, story: str) -> dict[str, Any]:
    resp = client.get(f"/api/stories/{story}/rpg/sheet")
    assert resp.status_code == 200, resp.text
    body: dict[str, Any] = resp.json()
    return body


def test_an_award_to_300_is_gained_as_level_2_once_over_http(
    client: TestClient, gm: list[Any]
) -> None:
    story = _rpg_story(client)
    # The seeded wizard becomes a level 1 Fighter one point short of level 2.
    with client.app.state.session_factory() as s:
        rpg = get_rpg_session_state_by_story(s, UUID(story))
        assert rpg is not None
        found = service.read_character(s, rpg.character_sheet_id)
        assert found.binding.mechanical_projection_uuid == C14_PROJECTION
        service.update_character(
            s,
            rpg.character_sheet_id,
            fighter((LEVEL_1,), 11).model_copy(update={"experience_points": 299}),
            expected_revision=found.revision,
            now=NOW,
        )
        s.commit()
    start, _ = _stored(client, story)
    before = _sheet(client, story)
    assert (before["level"], before["experience_points"]) == (1, 299)
    assert (before["advancement_available"], before["next_level_at"]) == (False, 300)

    gm.append({"rolls": [], "experience_award": {"amount": 1, "reason": REASON}})
    body = _turn(client, story, "We stand over the last ghoul.")
    assert body["disposition"] == "delivered", body
    awarded = start + 1
    assert _events(client, story) == [("awarded", start, str(body["turn_id"]))]

    view = _sheet(client, story)
    assert view["sheet_revision"] == awarded
    assert (view["level"], view["experience_points"]) == (1, 300)
    assert (view["advancement_available"], view["reached_level"]) == (True, 2)
    assert (view["maximum_hp"], view["problems"], view["asks"]) == (11, [], [])
    [offer] = view["offers"]
    assert (offer["class_record_key"], offer["class_level"], offer["refusal"]) == (
        "classes.fighter",
        2,
        None,
    )

    advance = {
        "expected_sheet_revision": awarded,
        "class_record_key": "classes.fighter",
        "method": "fixed",
    }
    preview = client.post(
        f"/api/stories/{story}/rpg/sheet/advance", json={**advance, "confirm": False}
    )
    assert preview.status_code == 200, preview.text
    assert preview.json()["level_gain"]["level"] == 2
    assert _stored(client, story)[0] == awarded  # a preview writes nothing

    done = client.post(
        f"/api/stories/{story}/rpg/sheet/advance", json={**advance, "confirm": True}
    )
    assert done.status_code == 200, done.text
    # Fighter fixed value 6, Constitution +1: 11 + 7.
    assert (done.json()["level"], done.json()["maximum_hp"]) == (2, 18)

    reread = _sheet(client, story)
    assert (reread["sheet_revision"], reread["level"]) == (awarded + 1, 2)
    assert (reread["maximum_hp"], reread["problems"], reread["asks"]) == (18, [], [])
    assert reread["advancement_available"] is False
    revision, state = _stored(client, story)
    assert state.hit_point_gains == (LEVEL_1, FIXED)
    assert (state.hit_points.maximum, state.experience_points) == (18, 300)

    # Repeating the confirmed request gains nothing more.
    again = client.post(
        f"/api/stories/{story}/rpg/sheet/advance", json={**advance, "confirm": True}
    )
    assert (again.status_code, again.json()["error_code"]) == (
        409,
        "sheet_revision_stale",
    )
    fresh = client.post(
        f"/api/stories/{story}/rpg/sheet/advance",
        json={**advance, "expected_sheet_revision": revision, "confirm": True},
    )
    # 300 Experience Points do not reach level 3: refused as an illegal change.
    assert reread["advancement_blockers"]
    assert (fresh.status_code, fresh.json()["error_code"]) == (422, "validation_failed")
    assert fresh.json()["detail"]["problems"] == "; ".join(
        reread["advancement_blockers"]
    )
    assert _stored(client, story) == (revision, state)
    assert [e[0] for e in _events(client, story)] == ["awarded", "advanced"]
