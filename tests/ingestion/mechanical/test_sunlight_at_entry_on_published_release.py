"""CRD Issue 15d, Owner ruling of 2026-12-06 (sunlight at combat entry),
through ``POST /api/stories/{id}/turns`` on the published release.

A narrated Kobold Warrior (typed Sunlight Sensitivity) enters a fight in
light the GameMaster calls ambiguous. Code flips one hidden coin, before any
Initiative die; a Turn paused for the Sojourner's own die resumes on the same
coin; the finding is logged with the start and reused by a later arrival in
the same circumstances; and neither the coin nor the GameMaster's basis is on
a player or Writer surface. An entry with no determination, and a Shadow in
sunlight on the accepted successor, are refused with nothing rolled or made.
The per-profile cases are ``tests/pipeline/rpg/test_sunlight_at_entry.py``.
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
SHADOW = "monsters.shadow.shadow"  # Sunlight Weakness, prose in C11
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
    assert rolled == ["2d20kl1"]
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


@pytest.mark.parametrize(
    ("template", "sunlight", "reason"),
    [
        (KOBOLD, None, "encounter.sunlight states whether it is in sunlight"),
        (SHADOW, "sunlight", "sunlight penalty is not typed"),
        (SHADOW, "ambiguous", "sunlight penalty is not typed"),
    ],
)
def test_an_entry_that_cannot_be_adjudicated_rolls_and_creates_nothing(
    client: TestClient,
    gm: GM,
    monkeypatch: pytest.MonkeyPatch,
    template: str,
    sunlight: str | None,
    reason: str,
) -> None:
    story = _rpg_story(client)
    hero = _sheet(client, story)
    rolled = _dice(monkeypatch, coin=1)
    new = _new("The Lurker", template)
    refs = [_ref(hero, "character"), new["subject"]]
    entry = _entry("start_encounter", refs, refs, (new,))
    if sunlight is not None:
        entry["encounter"]["sunlight"] = [_call([new["subject"]], sunlight)]
    gm.append([entry])
    body = _turn(client, story, "Something moves in the doorway.")
    assert body["disposition"] == "pipeline_error", body
    assert reason in body["pipeline_error_summary"]
    assert rolled == [] and _creatures(client, story) == []
    assert _coordination(client, story).encounter is None


def test_a_shadow_out_of_sunlight_enters_on_the_accepted_successor(
    client: TestClient, gm: GM, monkeypatch: pytest.MonkeyPatch
) -> None:
    story = _rpg_story(client)
    hero = _sheet(client, story)
    rolled = _dice(monkeypatch, coin=1)
    shade = _new("The Shade", SHADOW)
    refs = [_ref(hero, "character"), shade["subject"]]
    entry = _entry("start_encounter", refs, refs, (shade,))
    entry["encounter"]["sunlight"] = [_call([shade["subject"]], "none")]
    gm.append([entry])
    body = _turn(client, story, "A shadow peels off the crypt wall.")
    assert body["disposition"] == "delivered", body["pipeline_error_summary"]
    assert rolled == ["1d20", "1d20"]
    ((shadow, _, _, _),) = _creatures(client, story)
    (finding,) = _provenance(client, story, "start_encounter")["sunlight"]
    assert finding == {
        "subject": _ref(shadow),
        "in_sunlight": False,
        "decided": "gamemaster",
        "basis": BASIS,
    }
