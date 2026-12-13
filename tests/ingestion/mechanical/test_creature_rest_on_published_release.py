"""CRD Issue 15d (#231): a creature's rest gives back its limited entries,
through the product on the selected release.

Harness as ``test_creature_uses_on_published_release``: the real
``create_app`` on a private copy of the published-release store, the
character created through setup, the Vrock minted by the GameMaster's own
``start_encounter``. Nothing seeds a creature's state and no rule is
patched; only the backend dice are scripted.

The Vrock's Stunning Screech (1/Day) is spent in a fight. Ending the fight
and starting another gives nothing back. A Short Rest the GameMaster names
for the Vrock does not return it; a Long Rest does (``monsters.md``:429), and
restores its Hit Points. Each rest is a code-named episode on the Vrock's
own state; the character's state is untouched by it.

Written against C20 as recorded and not yet run: the schema 33 mint (C21) is
in progress and published builds refuse with schema_mismatch until it is
recorded and selected.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

import pytest

from afterworlds.services.dnd5e_state import store
from tests.api._spine import Spine
from tests.ingestion.mechanical.test_bounded_d20_on_published_release import (
    _edge_roll,
    g1_store,
)
from tests.ingestion.mechanical.test_combat_entry_on_published_release import (
    _entry,
    _ref,
)
from tests.ingestion.mechanical.test_crd21_rpg_spine import rpg_spine
from tests.ingestion.mechanical.test_creature_uses_on_published_release import (
    SCREECH,
    VROCK,
    _dice,
    _effect,
    _fight,
    _replays,
    _spent,
    _turn_of,
)
from tests.ingestion.mechanical.test_relentless_persistent_rage_on_published_release import (  # noqa: E501
    _audits,
    _delivered,
    _end_encounter,
    _rest,
    _set_up,
    _state,
)

__all__ = ["g1_store", "rpg_spine"]  # fixtures used by pytest

HOUR = 3600


def _creature(s: Spine, creature: str) -> Any:
    with s.session_factory() as session:
        stored = store.get_creature(session, UUID(creature))
    assert stored is not None
    return stored


def _vrock_rests(s: Spine, story: str, vrock: str, kind: str, n: int) -> None:
    """The GameMaster's rest *n* for the Vrock, started and finished."""
    who = {"subject": _ref(vrock)}
    _delivered(s, story, _rest("start", rest=kind, **who))
    segment = {"instance_id": f"rest-{n}.1"}
    if kind == "short":
        finish = _rest(
            "finish",
            attestation=segment | {"elapsed_seconds": HOUR},
            hit_point_dice="decline",
            rest_activity={"beyond_light_activity": False},
            **who,
        )
    else:
        finish = _rest(
            "finish",
            attestation=segment | {"elapsed_seconds": 8 * HOUR},
            rest_activity={
                "sleep_seconds": 6 * HOUR,
                "light_activity_seconds": 2 * HOUR,
            },
            **who,
        )
    _delivered(s, story, finish)


def test_a_vrocks_long_rest_gives_back_its_daily_screech(
    rpg_spine: Spine, monkeypatch: pytest.MonkeyPatch
) -> None:
    s = rpg_spine
    story, sheet = _set_up(s, 1)
    counter = f"{VROCK}/{SCREECH}"
    # Each fight: Initiative the Barbarian's 1, the Vrock's 20; the Barbarian's
    # Constitution save against the Screech 20.
    _dice(monkeypatch, (1, 20, 20, 1, 20, 20))
    vrock = _fight(s, story, sheet, VROCK, "Skreel")
    _delivered(
        s,
        story,
        _edge_roll("begin_turn", vrock),
        _effect(vrock, SCREECH, sheet),
        _edge_roll("end_turn", vrock),
    )
    assert _spent(s, vrock, counter) == (1, 1)
    _delivered(s, story, *_turn_of(sheet, "character"))
    _end_encounter(s, story, sheet)
    # Ending a fight gives nothing back (re-entry unrested: the uses module).
    assert _spent(s, vrock, counter) == (1, 1)

    character = _state(s, sheet).state
    # A Short Rest named for the Vrock returns no X/Day use.
    _vrock_rests(s, story, vrock, "short", 1)
    assert _spent(s, vrock, counter) == (1, 1)
    # A Long Rest does, on the Vrock's own episode; the character is untouched.
    _vrock_rests(s, story, vrock, "long", 2)
    assert _spent(s, vrock, counter) == (0, 1)
    anchors = _creature(s, vrock).state.rest_anchors
    assert anchors is not None and anchors.episode is None
    assert (anchors.last_short_rest_marker, anchors.last_long_rest_marker) == (
        "rest-1",
        "rest-2",
    )
    assert _state(s, sheet).state == character
    [*_, finished] = _audits(s, story, "rest")
    assert finished["subject"]["subject_id"] == vrock
    assert finished["uses"] == [
        {"counter": counter, "expended_before": 1, "expended_after": 0}
    ]

    # The next fight: the Screech is usable again, and spent again.
    refs = [_ref(sheet, "character"), _ref(vrock)]
    _delivered(s, story, _entry("start_encounter", refs, refs))
    _delivered(
        s,
        story,
        _edge_roll("begin_turn", vrock),
        _effect(vrock, SCREECH, sheet),
    )
    assert _spent(s, vrock, counter) == (1, 1)
    assert _replays(s, story)
