"""CRD Issue 15d (#231 M1): the GameMaster's Heroic Inspiration award over
HTTP on the published, selected release (recorded C26, which carries the
award C25 typed unchanged).

``create_app`` on a private copy of the temporary store the 15c ``g1_store``
fixture builds: the real source release finalized and the committed oracle
for the release (recorded C26) persisted and published through the real
gate, nothing injected. The fake provider and an entitled Sojourner; only the
GameMaster's adjudication output is scripted. ``c25_selected`` (named for the
award's release) is the selected C26 as certified: nothing patched.

Proved: before that certification the award is refused and nothing is
written; certified, it is delivered in a Turn with no roll and in a Turn
with a roll, survives reload, a duplicate is lost, and the Sojourner spends
it through the decision routes on a later roll; beside Experience Points both
land; a Turn that pauses for the Sojourner gives it once on the resume. The
GameMaster's reason reaches no player route, no pass but the GameMaster's
own, no log line, and no table but the backend audit row and the sequence's
backend plan.
"""

from __future__ import annotations

import json
import logging
from typing import Any
from uuid import UUID

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient

from afterworlds.persistence.crud.session_state import get_rpg_session_state_by_story
from afterworlds.pipeline.rpg import capability, inspiration, rerolls
from afterworlds.services.dnd5e_state import service
from tests.ingestion.mechanical.test_bounded_d20_on_published_release import (
    REQUESTS,
    _audit,
    _request_text,
    _roll,
    _rpg_story,
    _turn,
    client,
    g1_store,
    gm,
)
from tests.pipeline.rpg.test_inspiration_award import (
    C24_AWARD_PIN,
    C24_PROJECTION,
    C26_PROJECTION,
    _release,
    c25_selected,
)

__all__ = ["c25_selected", "client", "g1_store", "gm"]  # fixtures used by pytest

MARKER = "gm-only-award-marker-9b2d"
GIVEN = "The GameMaster gives the character Heroic Inspiration."


def _sheet(client: TestClient, story: str) -> Any:
    with client.app.state.session_factory() as s:
        rpg = get_rpg_session_state_by_story(s, UUID(story))
        assert rpg is not None
        return service.read_character(s, rpg.character_sheet_id)


def _held(client: TestClient, story: str) -> bool | None:
    held: bool | None = _sheet(client, story).state.heroic_inspiration
    return held


def _xp(client: TestClient, story: str) -> int:
    found = _sheet(client, story).state.experience_points
    assert found is not None
    return int(found)


def _public(client: TestClient, story: str, *bodies: dict[str, Any]) -> str:
    """Every Sojourner route for the story, and the given Turn responses."""
    shown: list[Any] = [*bodies]
    for path in ("rpg/pending-interaction", "rpg/sheet", "visible-state", "turns"):
        resp = client.get(f"/api/stories/{story}/{path}")
        assert resp.status_code == 200, resp.text
        shown.append(resp.json())
    return json.dumps(shown)


def _awards(client: TestClient, story: str) -> list[dict[str, Any]]:
    rows = [json.loads(r.modifiers_json) for r in _audit(client, story)]
    return [
        m
        for m in rows
        if isinstance(m, dict) and m.get("operation") == inspiration.AWARD
    ]


def _award(*rolls: dict[str, Any]) -> dict[str, Any]:
    return {"rolls": list(rolls), "heroic_inspiration_award": {"reason": MARKER}}


def _only_backend_audit_holds_it(client: TestClient) -> None:
    with client.app.state.session_factory() as s:
        metadata = sa.MetaData()
        metadata.reflect(s.get_bind())
        for t in metadata.sorted_tables:
            if t.name in ("rpg_roll_audit", "action_resolution_sequences"):
                continue
            assert MARKER not in repr(s.execute(sa.select(t)).all()), t.name


def _no_other_pass_saw_it() -> None:
    for request in REQUESTS:
        if request.pass_id.value != "rpg_adjudication":
            assert MARKER not in request.model_dump_json(), request.pass_id


def test_before_c25_is_certified_the_award_is_refused_and_writes_nothing(
    client: TestClient, gm: list[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The published release (C26 now) under C24's certification: strict,
    refused."""
    monkeypatch.setattr(capability, "CERTIFIED_RELEASE", _release(C24_PROJECTION))
    monkeypatch.setattr(capability, "AWARD_FINGERPRINT", C24_AWARD_PIN)
    story = _rpg_story(client)
    assert _held(client, story) is False
    gm.append(_award())
    body = _turn(client, story, "I hold the bridge until the last one crosses.")
    assert body["disposition"] != "delivered", body
    assert "[incompatible_certification]" in (body.get("pipeline_error_summary") or "")
    assert _held(client, story) is False and _audit(client, story) == []
    assert MARKER not in _public(client, story, body)


def test_the_award_is_delivered_reloaded_and_spent_over_http(
    client: TestClient,
    gm: list[Any],
    c25_selected: Any,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    story = _rpg_story(client)
    # The story is bound to the published, recorded C26: nothing injected.
    binding = _sheet(client, story).binding
    assert binding.mechanical_projection_uuid == C26_PROJECTION
    gm.append(_award())
    body = _turn(client, story, "I hold the bridge until the last one crosses.")
    assert body["disposition"] == "delivered", body
    [award] = _awards(client, story)
    assert (award["outcome"], award["reason"]) == ("gained", MARKER)
    assert UUID(award["binding"]["projection_uuid"]) == C26_PROJECTION
    assert _held(client, story) is True  # reloaded from the store
    assert MARKER not in _public(client, story, body)
    # The narration is told the award in code's words; no pass but the
    # GameMaster's own ever sees the reason.
    assert GIVEN in _request_text("writer")
    _no_other_pass_saw_it()
    # No player route sets the holding (anti-forgery): extra fields refused.
    for route in ("advance", "repair"):
        forged = client.post(
            f"/api/stories/{story}/rpg/sheet/{route}",
            json={"heroic_inspiration": True, "confirm": True},
        )
        assert forged.status_code == 422, (route, forged.text)
    # The same award again is lost, never stacked.
    gm.append(_award())
    again = _turn(client, story, "And I hold it again.")
    assert again["disposition"] == "delivered", again
    assert [a["outcome"] for a in _awards(client, story)] == ["gained", "lost"]
    assert _held(client, story) is True
    # A later shown check offers the reroll; spending it clears the flag.
    gm.append([_roll()])
    paused = _turn(client, story, "I climb the rain-slick wall.")
    assert paused["disposition"] == "delivered", paused
    pending = client.get(f"/api/stories/{story}/rpg/pending-interaction").json()
    decision = pending["interaction"]["pending_decision"]
    spend = f"{rerolls.HEROIC}:0"
    assert spend in [o["option_id"] for o in decision["options"]], decision
    resp = client.post(
        f"/api/stories/{story}/rpg/decisions",
        json={
            "decision_request_id": decision["decision_request_id"],
            "expected_decision_revision": decision["decision_revision"],
            "option_id": spend,
        },
    )
    assert resp.status_code == 200, resp.text
    ready = resp.json()
    resumed = client.post(
        f"/api/stories/{story}/rpg/sequences/{ready['sequence_id']}/resume"
    )
    assert resumed.status_code == 200, resumed.text
    assert resumed.json()["disposition"] == "delivered", resumed.json()
    assert _held(client, story) is False
    assert len(_awards(client, story)) == 2
    # Earned on a roll, given in the same Turn, after it: not held at the
    # roll, so no reroll is offered and nothing pauses.
    gm.append(_award(_roll()))
    rolled = _turn(client, story, "I climb the wall with the child on my back.")
    assert rolled["disposition"] == "delivered", rolled
    pending = client.get(f"/api/stories/{story}/rpg/pending-interaction").json()
    assert pending["interaction"] is None, pending
    rows = [json.loads(r.modifiers_json) for r in _audit(client, story)]
    assert rows[-1]["operation"] == inspiration.AWARD
    assert rows[-1]["outcome"] == "gained"
    assert _held(client, story) is True
    # Beside an Experience Point award, in one Turn with no roll: both land.
    before = _xp(client, story)
    gm.append(
        {
            **_award(),
            "experience_award": {"basis": "challenge", "amount": 50, "reason": "x"},
        }
    )
    both = _turn(client, story, "I carry the child out of the fire.")
    assert both["disposition"] == "delivered", both
    assert (_held(client, story), _xp(client, story)) == (True, before + 50)
    assert [a["outcome"] for a in _awards(client, story)] == [
        "gained",
        "lost",
        "gained",
        "lost",
    ]
    # Held, a roll that offers the reroll pauses the Turn: the award waits
    # with the sequence, shown nowhere, and lands once on the resume, after
    # the roll (kept, so the new one is lost).
    gm.append(_award(_roll()))
    paused = _turn(client, story, "I leap the chasm for the lantern.")
    assert paused["disposition"] == "delivered", paused
    assert len(_awards(client, story)) == 4
    assert MARKER not in _public(client, story, paused)
    pending = client.get(f"/api/stories/{story}/rpg/pending-interaction").json()
    decision = pending["interaction"]["pending_decision"]
    resp = client.post(
        f"/api/stories/{story}/rpg/decisions",
        json={
            "decision_request_id": decision["decision_request_id"],
            "expected_decision_revision": decision["decision_revision"],
            "option_id": rerolls.KEEP,
        },
    )
    assert resp.status_code == 200, resp.text
    resumed = client.post(
        f"/api/stories/{story}/rpg/sequences/{resp.json()['sequence_id']}/resume"
    )
    assert resumed.status_code == 200, resumed.text
    assert resumed.json()["disposition"] == "delivered", resumed.json()
    assert [a["outcome"] for a in _awards(client, story)][4:] == ["lost"]
    assert _held(client, story) is True
    assert MARKER not in _public(client, story, resumed.json())
    # Across every Turn: no other pass, no player route, no log, no table
    # but the backend audit row and the sequence's backend plan.
    _no_other_pass_saw_it()
    assert MARKER not in _public(client, story)
    assert MARKER not in caplog.text
    _only_backend_audit_holds_it(client)
