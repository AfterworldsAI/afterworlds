"""CRD Issue 15d, AC2 -- the sheet routes over HTTP: what the contract
admits and how a story with nothing to revise answers. The repair itself is
proved on a real binding in ``tests/services/dnd5e_state/test_sheet_repair.py``
through the same seam these routes call.
"""

from __future__ import annotations

from uuid import uuid4


def _story(client, mode: str = "rpg") -> str:  # type: ignore[no-untyped-def]
    resp = client.post("/api/stories", json={"title": "T", "mode": mode})
    assert resp.status_code == 201, resp.text
    return str(resp.json()["story_id"])


def test_a_story_without_an_accepted_character_has_no_sheet_to_revise(client) -> None:  # type: ignore[no-untyped-def]
    sid = _story(client)
    read = client.get(f"/api/stories/{sid}/rpg/sheet")
    assert (read.status_code, read.json()["error_code"]) == (409, "setup_required")
    repair = client.post(
        f"/api/stories/{sid}/rpg/sheet/repair",
        json={"expected_sheet_revision": 1, "confirm": True},
    )
    assert (repair.status_code, repair.json()["error_code"]) == (409, "setup_required")


def test_the_repair_body_admits_evidence_only(client) -> None:  # type: ignore[no-untyped-def]
    """A sheet, a maximum, a level or any other field is not part of the
    contract: the request is refused before the owner is reached."""
    sid = _story(client)
    base = {"expected_sheet_revision": 1, "confirm": True}
    for extra in (
        {"state": {"feats": []}},
        {"maximum": 99},
        {"hit_points": {"maximum": 99}},
        {"level": 2},
        {"experience_points": 300},
        {"hit_point_evidence": [{"method": "fixed", "amount": 9}]},
        {"hit_point_evidence": [{"method": "invented"}]},
        {"hit_point_evidence": [{"method": "rolled", "roll": "7"}]},
        {"confirm": "yes"},
    ):
        resp = client.post(
            f"/api/stories/{sid}/rpg/sheet/repair", json={**base, **extra}
        )
        assert resp.status_code == 422, extra
        assert resp.json()["error_code"] == "validation_failed"


def test_other_stories_are_refused(client) -> None:  # type: ignore[no-untyped-def]
    missing = client.get(f"/api/stories/{uuid4()}/rpg/sheet")
    assert (missing.status_code, missing.json()["error_code"]) == (404, "not_found")
    branching = client.get(f"/api/stories/{_story(client, 'branching')}/rpg/sheet")
    assert branching.status_code == 409


def test_the_product_has_no_advancement_write(client) -> None:  # type: ignore[no-untyped-def]
    """No level can be gained yet (``rpg_sheet.advancement_blockers``), so the
    API offers a sheet read and an evidence-only repair and nothing else."""
    paths = client.get("/openapi.json").json()["paths"]
    sheet = {p: sorted(ops) for p, ops in paths.items() if "/rpg/sheet" in p}
    assert sheet == {
        "/api/stories/{story_id}/rpg/sheet": ["get"],
        "/api/stories/{story_id}/rpg/sheet/repair": ["post"],
    }
    assert not [p for p in paths if "advanc" in p or "level" in p]
