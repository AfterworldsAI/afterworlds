"""CRD Issue 15d AC2 (#231) through the product: the GameMaster's award in an
ordinary Turn reaches level 2, and the player gains it from the sheet routes.

``create_app`` on a private copy of the published-release store (the
recorded C14 successor), the fake provider and an entitled Sojourner (the
15c ``client`` fixture). Only the GameMaster's adjudication output is
scripted; the Turn, the award, the sheet read and the level gain are the
production ones, over HTTP, on real persistence.
"""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient

from afterworlds.persistence.crud.session_state import get_rpg_session_state_by_story
from afterworlds.persistence.orm.dnd5e_state import RpgSheetAdvancementORM
from afterworlds.services.dnd5e_state import service
from tests.ingestion.mechanical.test_bounded_d20_on_published_release import (
    NOW,
    _attack,
    _begin_actor,
    _creature_row,
    _rpg_story,
    _turn,
    _wolf_and_club,
    client,
    g1_store,
    gm,
)
from tests.services.dnd5e_state.test_sheet_revision import FIXED, LEVEL_1, fighter

__all__ = ["client", "g1_store", "gm"]  # fixtures used by pytest

#: The recorded C14 successor's projection (``tests/pipeline/rpg/test_certification``).
C14_PROJECTION = UUID("0c04114b-1e10-5eca-807c-176a5e0c124a")
REASON = "Recovered the stolen reliquary and returned it to the shrine"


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


def _award(**award: Any) -> dict[str, Any]:
    award.setdefault("basis", "challenge")
    return {"rolls": [], "experience_award": {"reason": REASON, **award}}


def test_a_defeated_creatures_reward_is_held_and_never_paid_as_a_challenge(
    client: TestClient, gm: list[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """monsters.md "Experience Points": a defeated creature's XP is fixed by
    its stat block, which C14 keeps as prose. A Wolf dies through the real
    attack route; a challenge award is then refused unwritten, the creature
    claim is held (no sheet change), a second claim is refused, and only
    then does a challenge award add to the total."""
    from afterworlds.models.rpg import DiceResult
    from afterworlds.pipeline.rpg.dice import SystemRandomDiceService

    monkeypatch.setattr(
        SystemRandomDiceService,
        "roll",
        lambda self, e: DiceResult(
            expression=e,
            raw_rolls=(15 if "d20" in e else 4,),
            chosen=15 if "d20" in e else 4,
        ),
    )
    story = _rpg_story(client)
    wolf, club = _wolf_and_club(client, story)
    with client.app.state.session_factory() as s:
        rpg = get_rpg_session_state_by_story(s, UUID(story))
        assert rpg is not None
        found = service.read_character(s, rpg.character_sheet_id)
        open("dbg_xp.txt", "w").write(repr(found.state.experience_points))
        # One Hit Point left, so a single club hit kills it.
        hurt = service.read_creature(s, UUID(wolf))
        assert hurt.state.hit_points is not None
        if False:
          service.update_creature(
            s,
            UUID(wolf),
            hurt.state.model_copy(
                update={
                    "hit_points": hurt.state.hit_points.model_copy(
                        update={"current": 1}
                    )
                }
            ),
            expected_revision=hurt.revision,
            now=NOW,
        )
        s.commit()
    gm.append([_begin_actor(client, story), _attack(wolf, club)])
    swing = _turn(client, story, "I swing my club at the wolf.")
    assert swing["disposition"] == "delivered", swing
    from tests.ingestion.mechanical.test_bounded_d20_on_published_release import (
        _audit,
        _rows,
    )

    open("dbg.txt", "w").write(
        repr(
            (
                _audit(client, story),
                _rows(client, "SELECT * FROM rpg_roll_audit"),
                swing,
            )
        )
    )
    document = _creature_row(client, wolf).document
    if isinstance(document, str):
        document = json.loads(document)
    assert document["death_state"]["dead"] is True, (
        document["hit_points"],
        document["death_state"],
    )
    start, _ = _stored(client, story)

    # The kill cannot be paid as the GameMaster's own amount.
    gm.append(_award(amount=50))
    refused = _turn(client, story, "We search the clearing.")
    assert refused["disposition"] != "delivered"
    assert f"unclaimed: {wolf}" in refused["pipeline_error_summary"], refused
    assert _stored(client, story)[0] == start and _events(client, story) == []

    # The creature claim is held: an event, no Experience Points.
    gm.append(_award(basis="creatures", creature_ids=[wolf]))
    held = _turn(client, story, "We stand over the wolf.")
    assert held["disposition"] == "delivered", held
    assert _events(client, story) == [("held", start, str(held["turn_id"]))]
    revision, state = _stored(client, story)
    assert (revision, state.experience_points) == (start, 900)
    assert _sheet(client, story)["experience_points"] == 900

    # The same defeat is never claimed twice.
    gm.append(_award(basis="creatures", creature_ids=[wolf]))
    again = _turn(client, story, "Again, the wolf.")
    assert again["disposition"] != "delivered"
    assert f"not claimable: {wolf}" in again["pipeline_error_summary"], again
    assert len(_events(client, story)) == 1

    # With every defeat claimed, a genuine challenge award is admitted.
    gm.append(_award(amount=50))
    done = _turn(client, story, "I set the reliquary back on the shrine.")
    assert done["disposition"] == "delivered", done
    assert _stored(client, story)[1].experience_points == 950
    assert [e[0] for e in _events(client, story)] == ["held", "awarded"]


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

    gm.append(_award(amount=1))
    body = _turn(client, story, "I set the reliquary back on the shrine.")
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
