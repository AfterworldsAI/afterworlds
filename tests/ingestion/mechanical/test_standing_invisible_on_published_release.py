"""CRD Issue 15d (#231) M1: a narrated Invisible Stalker enters combat
through an ordinary delivered Turn on the published C26 release and rolls
its Initiative with the Advantage its standing Invisible gives
(``rules-glossary.md``:992), while nothing records the condition."""

from __future__ import annotations

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.ingestion.mechanical.test_bounded_d20_on_published_release import (
    REQUESTS,
    _rpg_story,
    _turn,
    client,
    g1_store,
    gm,
)
from tests.ingestion.mechanical.test_combat_entry_correction_on_published_release import (  # noqa: E501
    _writer,
)
from tests.ingestion.mechanical.test_combat_entry_on_published_release import (
    _creatures,
    _d20,
    _entry,
    _new,
    _order,
    _provenance,
    _ref,
)
from tests.ingestion.mechanical.test_rpg_actions_on_published_release import _sheet

__all__ = ["client", "g1_store", "gm"]  # fixtures used by pytest

GM = list[list[dict[str, Any]]]
STALKER = "monsters.invisible_stalker.invisible_stalker"


def test_a_narrated_stalker_rolls_initiative_with_advantage_and_records_nothing(
    client: TestClient, gm: GM, monkeypatch: pytest.MonkeyPatch
) -> None:
    story = _rpg_story(client)
    hero = _sheet(client, story)
    rolled = _d20(monkeypatch, 1, 4, 20)  # the hero, then the stalker's two
    stalker = _new("Whisper", STALKER)
    refs = [_ref(hero, "character"), stalker["subject"]]
    gm.append([_entry("start_encounter", refs, refs, (stalker,))])
    before = len(REQUESTS)
    body = _turn(client, story, "The air in the hall goes still.")
    assert body["disposition"] == "delivered", body["pipeline_error_summary"]

    assert rolled == ["1d20", "2d20kh1"]
    ((creature_id, _, _, document),) = _creatures(client, story)
    assert dict(_order(client, story))[creature_id] == 20 + 7
    (mine,) = [
        r
        for r in _provenance(client, story, "start_encounter")["rolls"]
        if r["templates"]
    ]
    assert (mine["raw_rolls"], mine["chosen"]) == ([4, 20], 20)
    assert mine["advantage_sources"] == ["glossary.invisible/surprise"]
    # Read for the roll only: the stored creature records no condition.
    assert document["conditions"] == []
    # Neither the condition, its rule nor the two dice reach the player's
    # surfaces or the Writer: they see the totals.
    # (The Writer's own rules text may define the condition: only the
    # lines reporting this roll are read.)
    told = "\n".join(
        line for line in _writer(before).splitlines() if "Combat begins" in line
    )
    assert "Combat begins" in told
    # No map, so no scene: the player's surface is the pending interaction.
    pending = client.get(f"/api/stories/{story}/rpg/pending-interaction")
    assert pending.status_code == 200, pending.text
    shown = (pending.text + json.dumps(body) + told).lower()
    assert "invisib" not in shown and "glossary" not in shown
    assert "2d20" not in shown
