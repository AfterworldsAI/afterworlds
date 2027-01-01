"""CRD Issue 15d (#231) M1 Owner playtest, played noninteractively.

Runs ``m1_owner_play.run`` (the runner behind
``review-15d-m1/m1-owner-play/play.py``) with scripted answers: the same
uvicorn-served app, the same HTTP requests, the same checks. Every prompt
must be answered here and every answer used.
"""

from __future__ import annotations

import os
from pathlib import Path

import httpx
import pytest

from tests.ingestion.mechanical.m1_owner_play import _free_port, run
from tests.ingestion.mechanical.test_bounded_d20_on_published_release import g1_store

__all__ = ["g1_store"]  # fixture used by pytest

#: The Owner's answers at the defaults: terminal play, the faulty, invented
#: and legal proposals in turn, #256's dice, both legacy seeds, fixed HP;
#: Tactical Mind used at Fighter 2 with a d10 of 4 (C28+, #231 M2); then the
#: Sage's off-list increase and a Constitution increase (#265).
ANSWERS = {
    "mode": "t",
    "proposal#1": "1",
    "proposal#2": "2",
    "proposal#3": "3",
    "athletics-1-d20": "12",
    "seed-resistance": "y",
    "initiative-1-d20": "2 20 1",
    "bite-d20": "15",
    "hp-method": "fixed",
    "tactical-d10": "4",
    "tactical-mind": "use",
    "initiative-2-d20": "11 9",
    "seed-maximum": "y",
    "sage-bad-increase": "+2 strength and +1 wisdom",
    "sage-increase": "+2 constitution and +1 intelligence",
    "seed-increase": "y",
    "repair-increase": "+2 Constitution and +1 Intelligence",
}


def test_the_owner_playtest_plays_through_with_default_choices(
    request: pytest.FixtureRequest, tmp_path: Path
) -> None:
    cached = os.environ.get("CRD21_G1_STORE")
    store = Path(cached) if cached else request.getfixturevalue("g1_store")
    asked: list[str] = []
    lines: list[str] = []

    def ask(key: str, question: str, default: str) -> str:
        asked.append(key)
        assert key in ANSWERS, f"unanswered prompt {key!r}: {question}"
        assert ANSWERS[key] == default, (key, default)  # defaults are #256's run
        return ANSWERS[key]

    game = run(store, ask, lines.append, tmp_path)
    transcript = "\n".join(lines)
    assert sorted(asked) == sorted(ANSWERS), transcript
    failed = [label for label, ok in game.results if ok is not True]
    assert failed == [], transcript
    assert len(game.results) >= 40, transcript
    # What the Owner reads: the player's surfaces and the Writer's lines.
    assert "Sidebar: Brom, Fighter 2, HP 7/20" in transcript, transcript
    assert "Hit Points: 12 -> 7" in transcript, transcript
    # Tactical Mind plays at Fighter 2 (once M1's refusal): offered after the
    # d20, used, 11 + 4 = 15 meets DC 15, its own certified source recorded.
    assert "Asked: The check fails. Expend a use of Second Wind" in transcript
    assert "'total_after': 15" in transcript, transcript
    assert "source:classes.fighter.tactical_mind" in transcript, transcript
    # The second character: the Owner's increase, derived HP after a restart.
    restarted = transcript.split("== 14.", 1)[1]
    assert "Sidebar: Ilse, Wizard 1, HP 8/8" in restarted, transcript
    assert "C25" not in transcript, transcript
    # The open increase: refused by name before any die, then picked.
    assert "make the choice on the sheet first" in transcript, transcript


def test_a_story_deleted_in_the_app_halts_the_runner_by_name(
    request: pytest.FixtureRequest, tmp_path: Path
) -> None:
    """An Owner browser run: Deep deleted in the app (local story
    deletion request) and recreated while the runner waited, which then hit a
    bare 404 on the deleted id. The runner now stops by name, cleanly."""
    cached = os.environ.get("CRD21_G1_STORE")
    store = Path(cached) if cached else request.getfixturevalue("g1_store")
    port = _free_port()
    lines: list[str] = []
    made: list[str] = []
    with httpx.Client(base_url=f"http://127.0.0.1:{port}") as browser:

        def create() -> str:
            body = {"title": "Deep", "mode": "rpg", "character_name": "Brom"}
            resp = browser.post("/api/stories", json=body)
            assert resp.status_code == 201, resp.text
            return str(resp.json()["story_id"])

        def ask(key: str, question: str, default: str) -> str:
            if key == "mode":
                return "b"
            if key == "browser-create":
                made.append(create())
                return ""
            assert key == "browser-setup" and len(made) == 1, (key, made)
            req = browser.post(
                "/api/data-requests",
                json={"kind": "deletion", "scope": "story", "story_id": made[0]},
            ).json()
            path = f"/api/data-requests/{req['request_id']}"
            scope = browser.get(f"{path}/deletion-preview").json()["scope_revision"]
            for step, body in (
                ("confirm", {"expected_revision": 1, "scope_revision": scope}),
                ("execute", {"expected_revision": 2}),
            ):
                resp = browser.post(f"{path}/{step}", json=body)
                assert resp.status_code == 200, resp.text
            made.append(create())  # the replacement Deep
            return ""

        game = run(store, ask, lines.append, tmp_path, port=port)
    transcript = "\n".join(lines)
    assert f"Refused: story {made[0]} no longer exists" in transcript, transcript
    assert game.bound == made[0] and len(made) == 2, transcript
    # Interrupted is never success: play.py exits 1 on any False result.
    assert ("the story ran to the end", False) in game.results, transcript
    assert "0 failed" not in transcript, transcript
    assert "FAILED: the story ran to the end" in transcript, transcript
