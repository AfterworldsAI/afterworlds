"""CRD Issue 15d (#231) M2 Owner route, played noninteractively.

Runs ``m2_owner_play.run`` (the runner behind
``review-15d-m2/m2-owner-play/play.py``) with scripted answers on the
selected release. It pins what that release does today: the route's
delivered steps pass. E2 is played with a documented alternate roster (six
Goblin Warriors, the same 300 XP), and the Goblin Boss's Redirect Attack (an
M4 gap) stays refused by name and earns nothing. Browser mode is driven
by the HTTP requests the app itself sends. These are diagnostics, never M2 acceptance.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from uuid import UUID

import httpx
import pytest

from afterworlds.pipeline.rpg import caller
from afterworlds.pipeline.rpg.capability import CERTIFIED_RELEASE
from tests.ingestion.mechanical.m1_owner_play import _free_port
from tests.ingestion.mechanical.m2_owner_play import (
    TITLE,
    Route,
    choice_question,
    run,
)
from tests.ingestion.mechanical.test_bounded_d20_on_published_release import g1_store
from tests.ingestion.mechanical.test_m1_playtest_on_published_release import (
    PACKAGE,
    _op,
    _view,
)

__all__ = ["g1_store"]  # fixture used by pytest

#: The selected C30 (schema 42): C29 under a schema-only lift, no fact moved,
#: so the route's outcome pinned on C29 carries over.
C30 = UUID("47a65e5a-ddde-50d2-9429-46f00ee1d200")
#: The route's totals after E1..E5 (E2 with the documented alternate roster).
TOTALS = (66, 166, 266, 299, 315)


def test_the_scripted_gamemaster_reads_only_the_appended_choice_block() -> None:
    """A C28 run crashed: the choice reader took the first ``{`` line anywhere
    in the request (instructions, earlier examples) instead of the JSON of
    the appended block. The block is rendered by the product's own
    ``choice_question_block``; earlier JSON and an earlier block are ignored."""

    def block(prompt: str, option: str) -> str:
        return caller.choice_question_block(
            caller.ChoiceQuestion(
                kind="choice",
                subject={"kind": "character", "subject_id": "wren"},
                prompt=prompt,
                options=[{"option_id": option, "label": option}],
            )
        )

    texts = [
        'Instructions. Example: {"option_id": "example", "basis": "why"}',
        '{"rolls": []}',
        block("an earlier choice", "earlier"),
        "Make the choice in the [Companion choice] block.\n" + block("Swap?", "keep"),
    ]
    found = choice_question(texts)
    assert (found["prompt"], found["options"][0]["option_id"]) == ("Swap?", "keep")
    with pytest.raises(ValueError, match="no \\[Companion choice\\] block"):
        choice_question(texts[:2])


def _store(request: pytest.FixtureRequest) -> Path:
    cached = os.environ.get("M2_OWNER_STORE") or os.environ.get("CRD21_G1_STORE")
    return Path(cached) if cached else Path(request.getfixturevalue("g1_store"))


def test_the_m2_route_plays_what_the_selected_release_delivers(
    request: pytest.FixtureRequest, tmp_path: Path
) -> None:
    if CERTIFIED_RELEASE[2] != C30:
        pytest.skip("the selected release is not C30: re-pin the route's outcome")
    lines: list[str] = []

    def ask(key: str, question: str, default: str) -> str:
        # Terminal play, every default: the player's dice, keep each roll.
        assert question.startswith("[THIS WINDOW] "), question
        return "t" if key == "mode" else default

    game = run(_store(request), ask, lines.append, tmp_path)
    transcript = "\n".join(lines)
    assert [label for label, ok in game.results if ok is not True] == [], transcript
    assert game.blocked == [], transcript
    assert not game.failed(), transcript
    # The Goblin Boss's Redirect Attack (an M4 gap) is still refused, by its
    # precise cause, and earns nothing; E2 is the alternate roster.
    assert "[PASS] the refusal's cause is the Boss's Redirect Attack" in transcript
    assert "[PASS] no XP for the Boss" in transcript, transcript
    for held in (
        "the refused attack recorded nothing: no Turn, roll, die or state change"
        " (backend read)",
        "an attack on the Goblin Boss is refused before any die",
        "the party is not told the hidden cause",
        "a preview is offered: Fighter 2, maximum 12 -> 20, nothing rolled",
        "the preview changes nothing (backend read)",
    ):
        assert f"[PASS] {held}" in transcript, transcript
    for xp in TOTALS:
        assert transcript.count(f": {xp} XP (backend read)") == 3, transcript
    assert "[PASS] refused naming 300 and 299" in transcript, transcript
    for level in ("maximum 12 -> 20", "Wren: maximum 13", "Oska: maximum 23"):
        assert f"[PASS] {level}" in transcript, transcript
    assert "rolled 16, vs DC 15" in transcript, transcript
    # The class features and the Potion, each played where it is legal.
    for event in EVENTS:
        assert f"[PASS] {event}" in transcript, transcript


#: Each optional event the route plays, by its runner check.
EVENTS = (
    "Oska's Rage spent a use",
    "the strike landed (Hit Points fell)",
    "Hit Point Dice healed Brakka",
    "Oska's Hit Point Die healed him",
    "the Short Rest returned one Rage",
    "Brakka's Second Wind unspent (none used before SR1)",
    "Brakka holds the Potion (backend read)",
    "Wren's Help is held on the foe, for Oska (backend read)",
    "Oska's attack spent Wren's Help",
    "Second Wind healed Brakka",
    "a Second Wind use spent",
    "the Potion healed Brakka",
    "the Potion is used up",
    "Brakka's Second Wind use returned",
)


def test_the_browser_hint_is_the_terminal_default() -> None:
    """The browser spec enters what the prompt's hint names: the terminal's
    own default faces, choice, or narration."""
    term = {"count": 2, "sides": 6}
    roll = {
        "display_label": "Greatsword damage",
        "terms": [term, {"count": 1, "sides": 20}],
    }
    assert Route._hint({"pending_roll": roll}, "15") == "faces 6 6 | 15"
    wind = {"display_label": "Second Wind", "terms": [{"count": 1, "sides": 10}]}
    assert Route._hint({"pending_roll": wind}, "15") == "faces 1"
    knock = {
        "pending_decision": {
            "options": [
                {"player_visible_label": "Knock it out"},
                {"player_visible_label": "No, let the blow land"},
            ]
        }
    }
    assert Route._hint(knock, "15") == "choose No, let the blow land"
    spend = {"pending_decision": {"options": [{"player_visible_label": "Spend a d10"}]}}
    assert Route._hint(spend, "15") == "choose Spend a d10"
    assert Route._hint({"interaction_phase": "ready_for_narration"}, "15") == "narrate"


def test_scripted_browser_mode_verifies_each_entry_in_the_ledger() -> None:
    """e2e_server's scripted browser keeps the defaults' checks only when the
    ledger shows the app entered exactly the default; a different face or
    choice is reported, not trusted."""
    game: Any = Route.__new__(Route)
    lines: list[str] = []
    game.out = lines.append
    game._interaction = lambda story: {}
    roll = {
        "pending_roll_request_id": "r1",
        "display_label": "Greatsword attack",
        "terms": [{"term_id": "t1", "count": 1, "sides": 20}],
    }
    decision = {
        "prompt": "Knock it out instead?",
        "options": [
            {"option_id": "ko", "player_visible_label": "Knock it out"},
            {"option_id": "no", "player_visible_label": "No, let the blow land"},
        ],
    }

    def ledger(*events: dict[str, Any]) -> None:
        game._ledger = lambda story: {str(i): e for i, e in enumerate(events)}

    def rolled(face: int) -> dict[str, Any]:
        values = json.dumps([{"term_id": "t1", "values": [face]}])
        return {"pending_roll_request_id": "r1", "raw_input_json": values}

    def chose(option: str) -> dict[str, Any]:
        snapshot = {"prompt": "Knock it out instead?", "chooser": "sojourner"}
        return {
            "kind": "mechanical_decision",
            "decision_snapshot": snapshot,
            "accepted_decision_option_id": option,
        }

    ledger(rolled(15))
    assert game._entered_default("s", {"pending_roll": roll}, "15", {})
    ledger(rolled(3))
    assert not game._entered_default("s", {"pending_roll": roll}, "15", {})
    ledger()  # the spec answered without entering anything
    assert not game._entered_default("s", {"pending_roll": roll}, "15", {})
    ledger(rolled(15))  # an event seen before the step is not this step's
    assert not game._entered_default("s", {"pending_roll": roll}, "15", {"0": {}})
    ledger(chose("no"))
    assert game._entered_default("s", {"pending_decision": decision}, "15", {})
    ledger(chose("ko"))
    assert not game._entered_default("s", {"pending_decision": decision}, "15", {})
    assert lines and "differs from the default" in lines[-1]


class _App:
    """What the Owner does in the built app, as the app's own requests."""

    def __init__(self, client: httpx.Client) -> None:
        self.client = client  # _view/_op read only ``.client``

    def create(self, title: str) -> str:
        body = {"title": title, "mode": "rpg", "character_name": "Brakka"}
        resp = self.client.post("/api/stories", json=body)
        assert resp.status_code == 201, resp.text
        return str(resp.json()["story_id"])

    def say(self, story: str, text: str) -> None:
        resp = self.client.post(
            f"/api/stories/{story}/turns", json={"user_input": text}
        )
        assert resp.status_code == 200, resp.text

    def world(self, story: str) -> None:
        s: Any = SimpleNamespace(client=self.client)
        revision = _view(s, story)["world_target"]["world_revision"]
        _op(s, story, "confirm-world", {"expected_world_revision": revision})
        _op(s, story, "rules-package", {"package_uuid": str(PACKAGE)})


def test_a_setup_message_sent_to_another_story_halts_by_name(
    request: pytest.FixtureRequest, tmp_path: Path
) -> None:
    """The Owner sends the hero's description in a second story: no crash,
    the runner stops naming the story it plays."""
    port = _free_port()
    lines: list[str] = []
    made: list[str] = []
    setups = 0
    with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=600) as client:
        app = _App(client)

        def ask(key: str, question: str, default: str) -> str:
            nonlocal setups
            where = "[THIS WINDOW] " if key == "mode" else "[BROWSER] "
            assert question.startswith(where), question
            if key == "mode":
                return "b"
            if key == "browser-create":
                made.append(app.create(TITLE))
            elif key == "browser-setup" and setups == 0:
                setups += 1
                app.say(made[0], "A river ford on the old trade road.")
            elif key == "browser-confirm-world":
                app.world(made[0])
            elif key == "browser-setup":
                made.append(app.create("Another story"))
                app.say(made[1], "Brakka: a Human Criminal Fighter.")
            else:
                raise AssertionError(f"unexpected prompt {key!r}: {question}")
            return ""

        game = run(_store(request), ask, lines.append, tmp_path, port=port)
    transcript = "\n".join(lines)
    assert game.bound == made[0] and len(made) == 2, transcript
    assert f'Refused: no character proposed in "{TITLE}"' in transcript, transcript
    assert ("the route ran to the end", False) in game.results, transcript
    assert game.failed(), transcript


def test_a_story_deleted_in_the_app_halts_by_name(
    request: pytest.FixtureRequest, tmp_path: Path
) -> None:
    port = _free_port()
    lines: list[str] = []
    made: list[str] = []
    with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=600) as client:
        app = _App(client)

        def ask(key: str, question: str, default: str) -> str:
            if key == "mode":
                return "b"
            if key == "browser-create":
                made.append(app.create(TITLE))
                return ""
            assert key == "browser-setup" and len(made) == 1, (key, made)
            req = client.post(
                "/api/data-requests",
                json={"kind": "deletion", "scope": "story", "story_id": made[0]},
            ).json()
            path = f"/api/data-requests/{req['request_id']}"
            scope = client.get(f"{path}/deletion-preview").json()["scope_revision"]
            for step, body in (
                ("confirm", {"expected_revision": 1, "scope_revision": scope}),
                ("execute", {"expected_revision": 2}),
            ):
                resp = client.post(f"{path}/{step}", json=body)
                assert resp.status_code == 200, resp.text
            return ""

        game = run(_store(request), ask, lines.append, tmp_path, port=port)
    transcript = "\n".join(lines)
    assert f"Refused: story {made[0]} no longer exists" in transcript, transcript
    assert game.failed(), transcript
