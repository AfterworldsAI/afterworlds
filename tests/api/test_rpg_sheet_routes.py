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


def test_a_level_order_is_a_short_list_of_record_keys(client) -> None:  # type: ignore[no-untyped-def]
    """#231 AC2: ``level_order`` is class record keys, one per level, at
    most 20; anything else is refused before the owner is reached (which
    then checks it against the held class levels)."""
    sid = _story(client)
    base = {"expected_sheet_revision": 1, "confirm": False}
    for order in (
        [],
        "classes.fighter",
        [""],
        [1],
        [None],
        [{"class_record_key": "classes.fighter"}],
        ["classes.fighter"] * 21,
        ["x" * 201],
    ):
        resp = client.post(
            f"/api/stories/{sid}/rpg/sheet/repair",
            json={**base, "level_order": order},
        )
        assert resp.status_code == 422, order
        assert resp.json()["error_code"] == "validation_failed"
    # Well formed, it reaches the owner: here, no character to order.
    resp = client.post(
        f"/api/stories/{sid}/rpg/sheet/repair",
        json={**base, "level_order": ["classes.fighter"]},
    )
    assert (resp.status_code, resp.json()["error_code"]) == (409, "setup_required")


def test_other_stories_are_refused(client) -> None:  # type: ignore[no-untyped-def]
    missing = client.get(f"/api/stories/{uuid4()}/rpg/sheet")
    assert (missing.status_code, missing.json()["error_code"]) == (404, "not_found")
    branching = client.get(f"/api/stories/{_story(client, 'branching')}/rpg/sheet")
    assert branching.status_code == 409


def test_the_player_gains_a_level_and_never_awards_experience(client) -> None:  # type: ignore[no-untyped-def]
    """The sheet routes are a read, an evidence-only repair and a level gain.
    Experience Points are the GameMaster's to award, in a delivered Turn: no
    route writes them."""
    paths = client.get("/openapi.json").json()["paths"]
    sheet = {p: sorted(ops) for p, ops in paths.items() if "/rpg/sheet" in p}
    assert sheet == {
        "/api/stories/{story_id}/rpg/sheet": ["get"],
        "/api/stories/{story_id}/rpg/sheet/advance": ["post"],
        "/api/stories/{story_id}/rpg/sheet/base-armor-class": ["post"],
        "/api/stories/{story_id}/rpg/sheet/heroic-inspiration-preference": ["post"],
        "/api/stories/{story_id}/rpg/sheet/primal-preference": ["post"],
        "/api/stories/{story_id}/rpg/sheet/repair": ["post"],
    }
    assert not [p for p in paths if "experience" in p or "award" in p]


def test_the_advance_body_admits_a_class_and_a_method_only(client) -> None:  # type: ignore[no-untyped-def]
    """No level, amount or Experience Points are accepted: the server decides
    them. A die result is a whole number (checked against a stored request by
    the service). A story with no character has nothing to advance."""
    sid = _story(client)
    base = {
        "expected_sheet_revision": 1,
        "class_record_key": "classes.fighter",
        "method": "fixed",
        "confirm": True,
    }
    for extra in (
        {"level": 2},
        {"experience_points": 300},
        {"roll": "10"},
        {"roll": True},
        {"roll": 2.5},
        {"hit_points": {"maximum": 99}},
        {"method": "level_1"},
        {"method": "average"},
        {"confirm": "yes"},
        {"expected_sheet_revision": "1"},
        {"class_record_key": ""},
    ):
        resp = client.post(
            f"/api/stories/{sid}/rpg/sheet/advance", json={**base, **extra}
        )
        assert resp.status_code == 422, extra
        assert resp.json()["error_code"] == "validation_failed"
    resp = client.post(f"/api/stories/{sid}/rpg/sheet/advance", json=base)
    assert (resp.status_code, resp.json()["error_code"]) == (409, "setup_required")


def test_the_heroic_preference_body_never_sets_a_holding(client) -> None:  # type: ignore[no-untyped-def]
    """#231: the player sets only the hidden-roll preference; Heroic
    Inspiration itself is the GameMaster's or a rule's to give."""
    sid = _story(client)
    base = {"expected_sheet_revision": 1}
    for extra in (
        {"heroic_inspiration": True},
        {"heroic_inspiration_hidden_reroll": "always"},
        {"heroic_inspiration_preference_offered": True},
        {"expected_sheet_revision": "1"},
    ):
        resp = client.post(
            f"/api/stories/{sid}/rpg/sheet/heroic-inspiration-preference",
            json={**base, **extra},
        )
        assert resp.status_code == 422, extra
        assert resp.json()["error_code"] == "validation_failed"
    resp = client.post(
        f"/api/stories/{sid}/rpg/sheet/heroic-inspiration-preference", json=base
    )
    assert (resp.status_code, resp.json()["error_code"]) == (409, "setup_required")


def test_the_base_armor_class_body_admits_a_named_calculation_only(client) -> None:  # type: ignore[no-untyped-def]
    """Only One Base AC: the player names one of two calculations; no Armor
    Class value, source or other formula is accepted."""
    sid = _story(client)
    base = {"expected_sheet_revision": 1, "base_armor_class": "default"}
    for extra in (
        {"base_armor_class": "mage_armor"},
        {"base_armor_class": None},
        {"armor_class": 15},
        {"source": "classes.monk.unarmored_defense"},
        {"expected_sheet_revision": "1"},
    ):
        resp = client.post(
            f"/api/stories/{sid}/rpg/sheet/base-armor-class", json={**base, **extra}
        )
        assert resp.status_code == 422, extra
        assert resp.json()["error_code"] == "validation_failed"
    resp = client.post(f"/api/stories/{sid}/rpg/sheet/base-armor-class", json=base)
    assert (resp.status_code, resp.json()["error_code"]) == (409, "setup_required")
