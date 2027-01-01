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
from tests.ingestion.mechanical import m2_owner_sheets as cast
from tests.ingestion.mechanical.m1_owner_play import _free_port
from tests.ingestion.mechanical.m2_owner_play import (
    TITLE,
    Route,
    choice_question,
    gm_level_fields,
    next_level,
    prefer,
    run,
)
from tests.ingestion.mechanical.test_bounded_d20_on_published_release import g1_store
from tests.ingestion.mechanical.test_m1_playtest_on_published_release import (
    PACKAGE,
    _op,
    _view,
)

__all__ = ["g1_store"]  # fixture used by pytest

#: The selected C31 (schema 43): C30 plus the turn-end shared-space clause; the
#: route shares no space at a turn's end, so its outcome carries over (rerun it).
C31 = UUID("89a0913e-2c1d-5c0c-a9ad-f3fdb9884120")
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
    if CERTIFIED_RELEASE[2] != C31:
        pytest.skip("the selected release is not C31: re-pin the route's outcome")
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


#: The extended route's totals after E6..E23 (owner-route.md's ledger, each
#: Goblin Boss a Dire Wolf of the same 200 XP; E23 after it).
LATER_TOTALS = (465, 665, 848, 914, 1297, 1697, 2080, 2446, 2812)
LATER_TOTALS += (3262, 3762, 4245, 4745, 5245, 5728, 6228, 6728, 6911)


def test_the_extended_route_reaches_level_5_and_survives_two_restarts(
    request: pytest.FixtureRequest, tmp_path: Path
) -> None:
    """The quick route, then owner-route.md on to level 5 in the same story:
    every encounter settled, the party's levels 3-5 by the player's and the
    GameMaster's choices, the hero's level-5 die answered after a restart,
    the level-5 features in play, and RS2."""
    if CERTIFIED_RELEASE[2] != C31:
        pytest.skip("the selected release is not C31: re-pin the route's outcome")
    # shortcut: about 35 minutes of play (27 encounters), so opt-in; move it to
    # a scheduled or milestone CI job if it must guard every change.
    if os.environ.get("M2_EXTENDED_ROUTE") != "1":
        pytest.skip("set M2_EXTENDED_ROUTE=1 to play the route to level 5")
    lines: list[str] = []

    def ask(key: str, question: str, default: str) -> str:
        assert question.startswith("[THIS WINDOW] "), question
        return "t" if key == "mode" else default

    game = run(_store(request), ask, lines.append, tmp_path, extended=True)
    transcript = "\n".join(lines)
    assert [label for label, ok in game.results if ok is not True] == [], transcript
    assert game.blocked == [], transcript
    for xp in (*TOTALS, *LATER_TOTALS):
        assert transcript.count(f": {xp} XP (backend read)") == 3, (xp, transcript)
    for held in (
        "Brakka is level 3",
        "Brakka is a Champion",
        "Wren takes thief",
        "Oska takes path_of_the_berserker",
        "Oska's Primal Knowledge: animal_handling (the build's)",
        "the Ogre's attack on Oska at full Hit Points is resolved, not refused"
        " before any die (G1)",
        "the GameMaster keeps Oska up at 1 Hit Point",
        "Relentless Endurance's use is spent",
        "the Long Rest restores Relentless Endurance's use",
        "Brakka took feats.grappler",
        "level 5 waits on the player's die, nothing gained yet",
        "the die request survived the restart",
        "the level used the player's 7 (the gain's record)",
        "a 19 is a critical success (Champion's Improved Critical)",
        "Remarkable Athlete's move was offered and answered (ledger read)",
        "Frenzy: Oska's reckless raging hit rolled its dice (stored records)",
        "Action Surge spent its use",
        "two Greatsword attacks in the surged Turn (Writer's lines)",
        "Brakka's Extra Attack: two Greatsword attacks in one Attack action"
        " (Writer's lines)",
        "Oska's Extra Attack: two Greataxe attacks in one Attack action"
        " (Writer's lines)",
        "the GameMaster took Wren's Uncanny Dodge (roll audit)",
        "the hit's damage was halved, rounded down (roll audit)",
        "Brakka is level 5 after the restart",
        "Wren is level 5 after the restart",
        "Oska is level 5 after the restart",
        "each member has 6911 XP after the restart",
        "play continues at level 5: the climb is delivered",
    ):
        assert f"[PASS] {held}" in transcript, (held, transcript)
    for name, member in (("Brakka", "F"), ("Wren", "R"), ("Oska", "B")):
        for level in (3, 4, 5):
            top = cast.vector(member)["levels"][level - 1]["expect"]["hp_max"]
            assert f"[PASS] {name}: maximum {top} (the build's)" in transcript


def test_no_member_repeats_a_skill_and_oska_takes_the_planned_pair() -> None:
    """Oska's cohort class picks repeated the Soldier's Athletics, which the
    SRD allows but which gains nothing. He takes the builds' Perception and
    Survival instead. Brakka and Wren keep their cohort picks, which repeat
    nothing."""
    for member in "FRB":
        grants = [g for g in cast.sheet(member).skill_proficiencies or ()]
        plain = [g.skill.value for g in grants if not g.expertise]
        assert len(plain) == len(set(plain)), (member, plain)
    oska = cast.sheet("B").skill_proficiencies or ()
    assert sorted(
        g.skill.value for g in oska if g.source.record_key == "classes.barbarian"
    ) == ["perception", "survival"]


def test_the_gamemaster_levels_a_companion_from_its_own_offer() -> None:
    """The scripted GameMaster reads the ``next_level`` offer its own request
    shows (by class) and picks only offered keys, as the builds' vector
    plans: the subclass, Primal Knowledge's skill, the feat, then the
    increase it opens, a further mastery kind; the first key otherwise."""
    rogue = {"class_record_key": "classes.rogue", "class_level": 4, "picks": []}
    barbarian = {
        "class_record_key": "classes.barbarian",
        "class_level": 3,
        "subclass": {"classes.barbarian.path_of_the_berserker": {"picks": []}},
        "primal_knowledge": ["skill:arcana", "skill:animal_handling"],
    }
    scene = json.dumps(
        {"subjects": [{"next_level": [rogue]}, {"next_level": [barbarian]}]}
    )
    texts = ["Instructions.", f"Scene: {scene}"]
    offer = next_level(texts, "classes.barbarian")
    assert offer == barbarian
    plan = cast.vector("B")["levels"][2]
    assert gm_level_fields(offer, plan) == {
        "subclass": "classes.barbarian.path_of_the_berserker",
        "primal_knowledge": "skill:animal_handling",
    }
    with pytest.raises(ValueError, match="no next_level offer"):
        next_level(texts, "classes.fighter")
    asi = "feat_legality:take:x:asi:feats.ability_score_improvement"
    four = {
        "class_record_key": "classes.barbarian",
        "picks": [
            {
                "options": ["feat_legality:take:x:asi:feats.grappler", asi],
                "remaining": 1,
                "then": {
                    asi: [
                        {
                            "options": [
                                "inc:strength+2",
                                "inc:strength+1,constitution+1",
                                "inc:dexterity+1,constitution+1",
                            ],
                            "remaining": 1,
                        }
                    ]
                },
            },
            {
                "options": [
                    "mastery:equipment.weapons.club",
                    "mastery:equipment.weapons.spear",
                ],
                "remaining": 1,
            },
        ],
    }
    assert gm_level_fields(four, cast.vector("B")["levels"][3])["picks"] == [
        asi,
        "inc:strength+1,constitution+1",
        "mastery:equipment.weapons.spear",
    ]
    # Nothing planned: the first key of each choice, never an unoffered one.
    assert prefer(["a", "b"], [], 1) == ["a"]


def test_a_further_attack_never_names_a_foe_that_may_be_down() -> None:
    """Extra Attack's later attacks move on once the earlier ones could have
    felled the foe, and stop past the last one."""
    game: Any = Route.__new__(Route)
    hp = {"ogre": 20, "wolf": 10}
    game._hp = hp.__getitem__
    assert game._aim(["ogre", "wolf"], 2, 16) == ["ogre", "ogre"]
    assert game._aim(["wolf", "ogre"], 2, 16) == ["wolf", "ogre"]
    assert game._aim(["wolf"], 2, 16) == ["wolf"]
    assert game._aim(["ogre", "wolf"], 1, 16) == ["ogre"]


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
