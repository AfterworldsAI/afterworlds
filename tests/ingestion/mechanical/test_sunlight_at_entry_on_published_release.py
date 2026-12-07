"""CRD Issue 15d, Owner ruling of 2026-12-06 (sunlight at combat entry),
through ``POST /api/stories/{id}/turns`` on the published release.

A narrated Kobold Warrior (typed Sunlight Sensitivity) enters a fight in
light the GameMaster calls ambiguous. Code flips one hidden coin, before any
Initiative die; a Turn paused for the Sojourner's own die resumes on the same
coin; the finding is logged with the start and reused by a later arrival in
the same circumstances; and neither the coin nor the GameMaster's basis is on
a player or Writer surface.

A proposal that leaves the determination out is not refused: the GameMaster
is asked once more for it (``determine_sunlight``), a decisive answer or an
existing finding is taken, and an answer of ``ambiguous`` is settled by the
same hidden coin, with no further model call, no player prompt and no new die
on resume. An absent, malformed or incomplete answer fails the Turn like any
adjudication failure and is never a coin. On the recorded C12 successor a
Shadow's typed Sunlight Weakness governs its Initiative; its later checks
and saves are determined for themselves
(``test_sunlight_at_roll_sequences.py``, ``test_sunlight_at_roll.py``).
The per-profile cases are ``tests/pipeline/rpg/test_sunlight_at_entry.py``
and ``tests/pipeline/rpg/test_sunlight_determination.py``.
"""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from afterworlds.models.enums import DiceHandling
from afterworlds.services.dnd5e_state import coordination
from tests.ingestion.mechanical.sequence_stack import scripted_dice
from tests.ingestion.mechanical.test_bounded_d20_on_published_release import (
    CLARIFIED,
    REQUESTS,
    _rows,
    _rpg_story,
    _turn,
    client,
    g1_store,
    gm,
)
from tests.ingestion.mechanical.test_combat_entry_correction_on_published_release import (  # noqa: E501
    _audit,
    _public,
    _writer,
)
from tests.ingestion.mechanical.test_combat_entry_on_published_release import (
    GM,
    _coordination,
    _creatures,
    _entry,
    _mapped,
    _new,
    _order,
    _provenance,
    _ref,
    _replays,
)
from tests.ingestion.mechanical.test_rpg_actions_on_published_release import (
    _advanced,
    _pending,
    _resume,
    _roll,
    _sheet,
)

__all__ = ["client", "g1_store", "gm"]  # fixtures used by pytest

KOBOLD = "monsters.kobold.kobold_warrior"  # Initiative +2; Sunlight Sensitivity
SHADOW = "monsters.shadow.shadow"  # Sunlight Weakness, typed since C12
BASIS = "the gate stands half open at dawn and nothing says which side it is on"


def _dice(monkeypatch: pytest.MonkeyPatch, coin: int) -> list[str]:
    """Backend dice: the coin shows *coin* (1 is sunlight), every d20 a 10."""
    return scripted_dice(
        monkeypatch,
        lambda e: (coin,) if e == "1d2" else (10,) * int(e.partition("d")[0]),
    )


def _call(subjects: list[dict[str, str]], exposure: str, **more: Any) -> dict[str, Any]:
    return {"subjects": subjects, "exposure": exposure, "basis": BASIS, **more}


def _gm_scene(since: int) -> str:
    """Everything the GameMaster pass was sent after request *since*."""
    return "\n".join(
        block.text
        for request in REQUESTS[since:]
        if request.pass_id.value == "rpg_adjudication"
        for block in (*request.system_blocks, *request.rendered_blocks)
    )


def _gm_calls(since: int) -> list[str | None]:
    """The forced tool of each GameMaster call after request *since*."""
    return [
        r.forced_tool_name
        for r in REQUESTS[since:]
        if r.pass_id.value == "rpg_adjudication"
    ]


PROPOSAL, CLARIFICATION = "produce_adjudication_proposals", "determine_sunlight"


def _asked(request: Any) -> list[dict[str, str]]:
    """The combatants a clarification request asks about."""
    return [
        a["subject"]
        for a in json.loads(request.rendered_blocks[-1].text.split("\n")[1])
    ]


def test_a_coin_flipped_before_a_pause_is_not_flipped_again_and_is_reused(
    client: TestClient, gm: GM, monkeypatch: pytest.MonkeyPatch
) -> None:
    story = _rpg_story(client, dice=DiceHandling.PLAYER_ROLLS)
    hero = _sheet(client, story)
    _mapped(client, story, hero)  # the player's scene and map are open
    rolled = _dice(monkeypatch, coin=1)
    snik = _new("Snik", KOBOLD)
    # The Kobold first, so its coin and die are thrown before the Turn pauses.
    refs = [snik["subject"], _ref(hero, "character")]
    entry = _entry("start_encounter", refs, refs, (snik,))
    entry["encounter"]["sunlight"] = [_call([snik["subject"]], "ambiguous")]
    gm.append([entry])
    before = len(REQUESTS)
    body = _turn(client, story, "I step through the gate as a kobold yelps.")
    assert body["disposition"] == "delivered", body["pipeline_error_summary"]

    # An ordinary entry is one GameMaster call: nothing to clarify.
    assert _gm_calls(before) == [PROPOSAL]
    # Paused for the hero's die: the coin (hidden) and then the Kobold's
    # Initiative with Disadvantage, in the open.
    view = _pending(client, story)
    assert view["interaction_phase"] == "pending_roll"
    assert rolled == ["1d2", "2d20kl1"]
    kinds = [
        r.kind
        for r in _rows(
            client,
            "SELECT kind FROM action_resolution_events WHERE story_id = :s"
            " AND kind LIKE '%roll' ORDER BY event_order",
            s=story,
        )
    ]
    assert kinds == ["hidden_roll", "ai_roll"]
    paused = _public(client, story) + json.dumps(body) + _writer(before)
    assert BASIS not in paused and "unlight" not in paused

    advanced = _advanced(_roll(client, story, view["pending_roll"], 15))
    before = len(REQUESTS)
    resumed = _resume(client, story, advanced["sequence_id"])
    assert resumed.status_code == 200, resumed.text
    assert resumed.json()["disposition"] == "delivered", resumed.text
    # The resume replays the accepted coin and die: nothing is thrown again.
    assert rolled == ["1d2", "2d20kl1"]

    ((kobold, _, _, _),) = _creatures(client, story)
    finding = {
        "subject": _ref(kobold),
        "in_sunlight": True,
        "decided": "coin",
        "basis": BASIS,
    }
    # The finding is in the event log with the start that settled it ...
    with client.app.state.session_factory() as s:
        (start,) = (
            e
            for _, e in coordination.logged(s, UUID(story))
            if e.kind == "start_encounter"
        )
    assert start.payload is not None and start.payload["sunlight"] == [finding]
    # ... and the coin has its own hidden audit row, before the Initiative die.
    dice_rows = _rows(
        client,
        "SELECT expression, raw_rolls_json, visibility FROM rpg_roll_audit"
        " WHERE story_id = :s ORDER BY global_sequence",
        s=story,
    )
    assert [
        (r.expression, json.loads(r.raw_rolls_json), r.visibility) for r in dice_rows
    ][:2] == [
        ("1d2", [1], "hidden"),
        # The Kobold's printed +2 on two dice, lowest kept, in the open.
        ("2d20kl1 + 2", [10, 10], "shown"),
    ]
    encounter = _coordination(client, story).encounter
    assert encounter is not None
    assert [f.model_dump(mode="json") for f in encounter.sunlight] == [finding]
    assert _replays(client, story)
    # One audit row per die; the coin's is hidden, the start stays public.
    assert _audit(client, story) == [
        ("hidden", "hidden"),
        ("shown", "ai"),
        ("player", "player"),
    ]
    shown = _public(client, story) + resumed.text + _writer(before)
    assert BASIS not in shown and "unlight" not in shown

    # A second Kobold arrives beside the first at the start of the round: the
    # GameMaster is shown the finding and names it; no second coin is flipped.
    standing = [
        _ref(s, "character" if s == hero else "creature")
        for s, _ in _order(client, story)
    ]
    yip = _new("Yip", KOBOLD)
    join = _entry(
        "join_encounter", [yip["subject"]], [*standing, yip["subject"]], (yip,)
    )
    join["encounter"]["sunlight"] = [
        {
            "subjects": [yip["subject"]],
            "exposure": "established",
            "basis": "at Snik's shoulder in the same gateway",
            "same_as": _ref(kobold),
        }
    ]
    gm.append([join])
    del rolled[:]
    before = len(REQUESTS)
    body = _turn(client, story, "Another kobold darts up beside the first.")
    assert body["disposition"] == "delivered", body["pipeline_error_summary"]
    assert rolled == ["2d20kl1"] and _gm_calls(before) == [PROPOSAL]
    told = _gm_scene(before)
    assert '"sunlight_stat_blocks"' in told and BASIS in told
    # The contract it was sent is the one that explains the call.
    assert "**Sunlight at combat entry.**" in told
    encounter = _coordination(client, story).encounter
    assert encounter is not None and len(encounter.sunlight) == 2
    reused = encounter.sunlight[1]
    assert (reused.in_sunlight, reused.decided, reused.basis) == (True, "coin", BASIS)
    assert _replays(client, story)
    assert BASIS not in _public(client, story) + json.dumps(body) + _writer(before)


def test_an_omitted_determination_is_obtained_from_the_gamemaster(
    client: TestClient, gm: GM, monkeypatch: pytest.MonkeyPatch
) -> None:
    story = _rpg_story(client)
    hero = _sheet(client, story)
    _mapped(client, story, hero)
    rolled = _dice(monkeypatch, coin=1)
    snik = _new("Snik", KOBOLD)
    refs = [_ref(hero, "character"), snik["subject"]]
    gm.append([_entry("start_encounter", refs, refs, (snik,))])  # no call
    seen: list[Any] = []

    def sunlit(request: Any) -> list[dict[str, Any]]:
        seen.append(request)
        return [_call(_asked(request), "sunlight") | {"request": 0}]

    CLARIFIED.append(sunlit)
    before = len(REQUESTS)
    body = _turn(client, story, "A kobold squints at me across the noon yard.")
    assert body["disposition"] == "delivered", body["pipeline_error_summary"]
    # Asked once, about the Kobold alone, on the context it had just read.
    assert _gm_calls(before) == [PROPOSAL, CLARIFICATION]
    (request,) = seen
    assert len(_asked(request)) == 1 and "Snik" in request.rendered_blocks[-1].text
    proposal, _ = (
        r for r in REQUESTS[before:] if r.pass_id.value == "rpg_adjudication"
    )
    assert request.system_blocks == proposal.system_blocks
    assert request.rendered_blocks[:-1] == proposal.rendered_blocks
    # Decisive: no coin; the hero's die, then the Kobold's with Disadvantage.
    assert rolled == ["1d20", "2d20kl1"]
    ((kobold, _, _, _),) = _creatures(client, story)
    assert _provenance(client, story, "start_encounter")["sunlight"] == [
        {
            "subject": _ref(kobold),
            "in_sunlight": True,
            "decided": "gamemaster",
            "basis": BASIS,
        }
    ]
    assert _replays(client, story)
    assert BASIS not in _public(client, story) + json.dumps(body) + _writer(before)

    # A second Kobold joins with the call left out again; asked, the GameMaster
    # points at the recorded finding, which is reused with no coin.
    standing = [
        _ref(s, "character" if s == hero else "creature")
        for s, _ in _order(client, story)
    ]
    yip = _new("Yip", KOBOLD)
    gm.append(
        [
            _entry(
                "join_encounter", [yip["subject"]], [*standing, yip["subject"]], (yip,)
            )
        ]
    )
    CLARIFIED.append(
        lambda request: [
            {
                "subjects": _asked(request),
                "exposure": "established",
                "basis": "beside Snik in the same yard",
                "same_as": _ref(kobold),
                "request": 0,
            }
        ]
    )
    del rolled[:]
    before = len(REQUESTS)
    body = _turn(client, story, "Another kobold scurries out beside it.")
    assert body["disposition"] == "delivered", body["pipeline_error_summary"]
    assert _gm_calls(before) == [PROPOSAL, CLARIFICATION]
    assert rolled == ["2d20kl1"]
    encounter = _coordination(client, story).encounter
    assert encounter is not None
    assert [(f.in_sunlight, f.decided, f.basis) for f in encounter.sunlight] == [
        (True, "gamemaster", BASIS)
    ] * 2
    assert _replays(client, story)


@pytest.mark.parametrize(
    "answer",
    [
        None,  # nothing usable
        "it is hard to say",  # not calls at all
        [{"subjects": "everyone", "exposure": "bright"}],  # ill-formed
        [],  # well-formed, and leaves the Kobold out
        lambda request: [  # an 'established' with no finding to reuse
            {
                "subjects": _asked(request),
                "exposure": "established",
                "basis": "as before",
                "same_as": _asked(request)[0],
                "request": 0,
            }
        ],
    ],
    ids=["nothing", "prose", "ill-formed", "left-out", "nothing-established"],
)
def test_a_failed_clarification_fails_the_turn_and_is_not_settled_by_a_coin(
    client: TestClient, gm: GM, monkeypatch: pytest.MonkeyPatch, answer: Any
) -> None:
    """A technical failure of the clarification is the adjudication pass's
    ordinary failure: nothing is rolled, flipped, tracked or logged, and no
    ambiguity of the scene is inferred from a bad answer."""
    story = _rpg_story(client, dice=DiceHandling.PLAYER_ROLLS)
    hero = _sheet(client, story)
    _mapped(client, story, hero)
    rolled = _dice(monkeypatch, coin=2)
    snik = _new("Snik", KOBOLD)
    refs = [snik["subject"], _ref(hero, "character")]
    gm.append([_entry("start_encounter", refs, refs, (snik,))])  # no call
    CLARIFIED.append(answer)
    before = len(REQUESTS)
    body = _turn(client, story, "I step through the gate as a kobold yelps.")
    assert body["disposition"] != "delivered", body
    # Asked once, never a loop.
    assert _gm_calls(before) == [PROPOSAL, CLARIFICATION]
    assert rolled == [] and _creatures(client, story) == []
    assert _coordination(client, story).encounter is None
    with client.app.state.session_factory() as s:
        assert coordination.logged(s, UUID(story)) == []


def test_an_answered_ambiguity_is_settled_by_one_hidden_coin_and_play_continues(
    client: TestClient, gm: GM, monkeypatch: pytest.MonkeyPatch
) -> None:
    story = _rpg_story(client, dice=DiceHandling.PLAYER_ROLLS)
    hero = _sheet(client, story)
    _mapped(client, story, hero)
    rolled = _dice(monkeypatch, coin=2)
    snik = _new("Snik", KOBOLD)
    refs = [snik["subject"], _ref(hero, "character")]
    gm.append([_entry("start_encounter", refs, refs, (snik,))])  # no call
    CLARIFIED.append(
        lambda request: [_call(_asked(request), "ambiguous") | {"request": 0}]
    )
    before = len(REQUESTS)
    body = _turn(client, story, "I step through the gate as a kobold yelps.")
    assert body["disposition"] == "delivered", body["pipeline_error_summary"]
    # One clarification, never a loop; then the coin, and the Kobold's plain
    # die (the coin said shade). Only the hero's own Initiative is asked for.
    assert _gm_calls(before) == [PROPOSAL, CLARIFICATION]
    assert rolled == ["1d2", "1d20"]
    view = _pending(client, story)
    assert view["interaction_phase"] == "pending_roll"
    paused = _public(client, story) + json.dumps(body) + _writer(before)
    assert "unlight" not in paused

    advanced = _advanced(_roll(client, story, view["pending_roll"], 15))
    before = len(REQUESTS)
    resumed = _resume(client, story, advanced["sequence_id"])
    assert resumed.status_code == 200, resumed.text
    assert resumed.json()["disposition"] == "delivered", resumed.text
    # The resume asks the GameMaster nothing and throws nothing again.
    assert _gm_calls(before) == [] and rolled == ["1d2", "1d20"]

    ((kobold, _, _, _),) = _creatures(client, story)
    with client.app.state.session_factory() as s:
        (start,) = (
            e
            for _, e in coordination.logged(s, UUID(story))
            if e.kind == "start_encounter"
        )
    assert start.payload is not None
    (finding,) = start.payload["sunlight"]
    assert (finding["subject"], finding["in_sunlight"], finding["decided"]) == (
        _ref(kobold),
        False,
        "coin",
    )
    encounter = _coordination(client, story).encounter
    assert encounter is not None
    assert [f.model_dump(mode="json") for f in encounter.sunlight] == [finding]
    assert _replays(client, story)
    assert _audit(client, story)[0] == ("hidden", "hidden")
    shown = _public(client, story) + resumed.text + _writer(before)
    assert finding["basis"] not in shown and "unlight" not in shown


@pytest.mark.parametrize(
    ("exposure", "die"), [("sunlight", "2d20kl1"), ("none", "1d20")]
)
def test_a_shadows_typed_weakness_follows_its_finding_on_the_recorded_successor(
    client: TestClient,
    gm: GM,
    monkeypatch: pytest.MonkeyPatch,
    exposure: str,
    die: str,
) -> None:
    story = _rpg_story(client)
    hero = _sheet(client, story)
    rolled = _dice(monkeypatch, coin=1)
    shade = _new("The Shade", SHADOW)
    refs = [_ref(hero, "character"), shade["subject"]]
    entry = _entry("start_encounter", refs, refs, (shade,))
    entry["encounter"]["sunlight"] = [_call([shade["subject"]], exposure)]
    gm.append([entry])
    body = _turn(client, story, "A shadow peels off the crypt wall.")
    assert body["disposition"] == "delivered", body["pipeline_error_summary"]
    assert rolled == ["1d20", die]
    ((shadow, _, _, _),) = _creatures(client, story)
    (finding,) = _provenance(client, story, "start_encounter")["sunlight"]
    assert finding == {
        "subject": _ref(shadow),
        "in_sunlight": exposure == "sunlight",
        "decided": "gamemaster",
        "basis": BASIS,
    }
    assert _replays(client, story)
