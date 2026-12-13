"""CRD Issue 15d (#231): Relentless Rage after a creature save effect, the
Centaur Trooper's Trampling Charge, through the product on the selected C20.

The published-route peer (``test_relentless_persistent_rage_on_published_release``)
proves a hidden weapon hit; this file proves the typed save-effect route
(``creature_save_effect``), which ``creature_effects.roll`` resolves with
the Turn's decision source. Its in-memory siblings in
``test_relentless_persistent_rage`` resolve the charge through the adapter:
``test_a_trample_save_effect_offers_it_too`` asks a decision source in three
cases (no answer, ``not_asked``; ``drop_to_0``, declined; ``relentless_rage``,
succeeded), and ``test_a_trample_with_no_decision_source_lets_the_drop_stand``
proves the drop with no decision source. This file proves the same choice
through the product's paused and resumed sequence.

Why the Trampling Charge: every other Trample (Elephant, Mammoth, Gorgon) is
a Dexterity save, which Danger Sense refuses for any Barbarian 2+ before a
die (``test_rage_combat``). The charge is a Strength save (DC 14; failure:
1d6 + 4 Bludgeoning and Prone, ``monsters-A-Z.md``). The story has no map,
so the GameMaster names its target (OD-15c-1) and the effect spends the
entry's Recharge itself.

Harness as the peer's: the real ``create_app`` on a private copy of the
published-release store (``rpg_spine``), the Barbarian 11 created through
setup, no feature, contributor set, certificate or rule patched; only the
backend dice are scripted (``_d20``: each d20 the next face, any other die
2). State set outside play: the Barbarian's 1 Hit Point, as a prior fight
left it (as the peer does), and the minted centaur's entry uses recorded as
none spent (``_no_uses_spent``, a disclosed runtime gap). The Rage is
entered in play.

Dice: the raging Barbarian's Strength save has Rage's Advantage (two d20s,
both 1: it fails); the d6 shows 2, so 6 Bludgeoning, halved by Rage to 3,
drops it from 1 to 0 without killing it outright. The Relentless save is
DC 10 Constitution (first use); success sets twice the Barbarian level, 22.

Runs on the recorded, selected C20 (projection ``70905440-…``).
"""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID

import pytest

from afterworlds.ingestion.mechanical.representation import ConditionKind
from afterworlds.pipeline.rpg import rage
from afterworlds.pipeline.rpg.capability import CERTIFIED_RELEASE
from afterworlds.services.dnd5e_state import coordination, store
from tests.api._spine import Spine
from tests.ingestion.mechanical.test_bounded_d20_on_published_release import (
    NOW,
    _edge_roll,
    g1_store,
)
from tests.ingestion.mechanical.test_combat_entry_on_published_release import (
    _d20,
    _entry,
    _new,
    _ref,
)
from tests.ingestion.mechanical.test_crd21_rpg_spine import rpg_spine
from tests.ingestion.mechanical.test_relentless_persistent_rage_on_published_release import (  # noqa: E501
    _answer,
    _audits,
    _counter,
    _decision,
    _delivered,
    _play,
    _public,
    _rage,
    _save,
    _set_up,
    _standing,
    _state,
)
from tests.services.dnd5e_state.builders import real_index

__all__ = ["g1_store", "rpg_spine"]  # fixtures used by pytest

CENTAUR = "monsters.centaur.centaur_trooper"
ENTRY = "Trampling Charge"


def _centaur_first_at_one(
    s: Spine, monkeypatch: pytest.MonkeyPatch
) -> tuple[str, str, str]:
    """A Barbarian 11 in an encounter with one Centaur Trooper, first in the
    order (Feral Instinct's two d20s, 20 and 20, against the centaur's 1),
    raging (the election kept), at 1 Hit Point as a prior fight left it, the
    centaur about to act. (story, sheet, centaur id)."""
    story, sheet = _set_up(s, 11)
    # The selected release types Relentless Rage (C20), and the sheet binds it.
    relentless = real_index().component(rage.RELENTLESS_RAGE, "relentless_rage")
    assert relentless is not None and relentless.facts
    projection = _state(s, sheet).binding.mechanical_projection_uuid
    assert projection == CERTIFIED_RELEASE[2]
    _d20(monkeypatch, 20, 20, 1)
    centaur = _new("Trooper", template=CENTAUR)
    refs = [_ref(sheet, "character"), centaur["subject"]]
    _delivered(s, story, _entry("start_encounter", refs, refs, (centaur,)))
    with s.session_factory() as session:
        encounter = coordination.read(session, UUID(story)).document.encounter
    assert encounter is not None
    [other] = [
        str(e.subject.subject_id)
        for e in encounter.order
        if str(e.subject.subject_id) != sheet
    ]
    _delivered(
        s,
        story,
        _edge_roll("begin_turn", sheet, "character"),
        _rage(),
        _edge_roll("end_turn", sheet, "character"),
    )
    assert _standing(s, sheet) is not None
    hp = _state(s, sheet).state.hit_points
    _save(s, sheet, hit_points=hp.model_copy(update={"current": 1}))
    _no_uses_spent(s, other)
    return story, sheet, other


def _no_uses_spent(s: Spine, creature: str) -> None:
    """The centaur's state with its entry uses recorded, none spent.

    shortcut: ``encounters.newcomer`` mints a creature with no usage counters
    (``None``), and ``creature_effects.usable`` refuses that before any die
    (MISSING_STATE), so no minted creature can use a Recharge entry; drop
    this once the runtime owner settles it (reported, #231)."""
    with s.session_factory() as session:
        stored = store.get_creature(session, UUID(creature))
        assert stored is not None and stored.state.usage_counters is None
        store.save_state(
            session,
            "creature",
            UUID(creature),
            stored.state.model_copy(update={"usage_counters": ()}),
            expected_revision=stored.revision,
            expected_binding=stored.binding,
            now=NOW,
        )
        session.commit()


def _charge(centaur: str, sheet: str, visibility: str) -> dict[str, Any]:
    return {
        "check_label": ENTRY,
        "subsystem_tag": "trample",
        "visibility": visibility,
        "operation": "creature_save_effect",
        "creature_save_effect": {
            "source": _ref(centaur),
            "entry": ENTRY,
            "targets": [_ref(sheet, "character")],
        },
    }


def _prone(s: Spine, sheet: str) -> bool:
    return ConditionKind.PRONE in {
        c.condition for c in _state(s, sheet).state.conditions or ()
    }


def _secrets(centaur: str) -> tuple[str, ...]:
    """What names the charge: its source, entry, operation, save and damage."""
    return (
        centaur,
        "centaur",
        "trooper",
        "trampl",
        "creature_save_effect",
        "bludgeon",
        "strength",
        "dc 14",
    )


def _question(decision: dict[str, Any]) -> str:
    """The question the player reads: its prompt and option labels."""
    return " ".join(
        [decision["prompt"], *(o["player_visible_label"] for o in decision["options"])]
    ).lower()


@pytest.mark.parametrize("visibility", ["shown", "hidden"])
@pytest.mark.parametrize(
    ("option", "save", "hit_points", "raging", "uses", "result"),
    [
        pytest.param("relentless_rage", 18, 22, True, 1, "succeeded", id="succeeded"),
        pytest.param("relentless_rage", 1, 0, False, 1, "failed", id="failed"),
        pytest.param("drop_to_0", None, 0, False, 0, "declined", id="declined"),
    ],
)
def test_a_trampling_charge_asks_relentless_after_its_dice(
    rpg_spine: Spine,
    monkeypatch: pytest.MonkeyPatch,
    visibility: str,
    option: str,
    save: int | None,
    hit_points: int,
    raging: bool,
    uses: int,
    result: str,
) -> None:
    """The charge's failed save and damage drop the raging Barbarian 11 to 0
    Hit Points without killing it outright. The Turn pauses after those
    dice with the player's own choice, which names only the drop and the
    character's own save (Owner ruling A, shown or hidden); nothing is
    applied before the answer. Resuming serves the stored save and damage
    dice (only the Relentless d20 is new) and settles: a success sets 22
    Hit Points with the Rage standing and the charge's Prone still applied;
    a failed save is still a use and drops to 0, ending the Rage; declining
    spends nothing. Resuming the delivered sequence again is the defined
    replay (``409 action_sequence_already_completed``) and writes nothing."""
    s = rpg_spine
    story, sheet, centaur = _centaur_first_at_one(s, monkeypatch)
    # What the Sojourner could already see: the centaur entered the encounter
    # shown, and the sheet lists Rage's Bludgeoning resistance.
    baseline = _public(s, story)
    rolled = _d20(monkeypatch, 1, 1, *(() if save is None else (save,)))
    paused = _play(
        s,
        story,
        _edge_roll("begin_turn", centaur),
        _charge(centaur, sheet, visibility),
        _edge_roll("end_turn", centaur),
    )
    decision = _decision(s, story)
    assert [o["option_id"] for o in decision["options"]] == [
        "relentless_rage",
        "drop_to_0",
    ]
    assert decision["prompt"] == (
        "You drop to 0 Hit Points while raging. Make a DC 10 Constitution saving "
        "throw (Relentless Rage)? On a success your Hit Points become 22 instead."
    )
    asked = _question(decision)
    for secret in _secrets(centaur):
        assert secret not in asked, secret
    # The charge's damage and save (Rage's Advantage) were thrown before the
    # question; nothing is applied yet.
    before = list(rolled)
    assert before == ["1d6", "2d20kh1"], before
    assert _state(s, sheet).state.hit_points.current == 1
    assert _standing(s, sheet) is not None
    delivered = _answer(s, story, option)
    # Only the Relentless save is new: the stored dice were not thrown again.
    assert rolled[len(before) :] == (["1d20"] if save is not None else []), rolled
    after = _state(s, sheet)
    assert after.state.hit_points.current == hit_points
    assert (_standing(s, sheet) is not None) is raging
    assert _counter(s, sheet, rage.RELENTLESS_COUNTER) == uses
    assert _prone(s, sheet)  # the charge's failure rider, whatever the answer
    [audit] = _audits(s, story, "creature_save_effect")
    [target] = audit["targets"]
    assert target["damage"]["relentless_rage"]["result"] == result
    replay = s.client.post(
        f"/api/stories/{story}/rpg/sequences/{delivered['_sequence_id']}/resume"
    )
    assert replay.status_code == 409, replay.text
    assert "action_sequence_already_completed" in replay.text
    assert _state(s, sheet).revision == after.revision
    if visibility == "hidden":
        # Owner ruling A: nothing of the hidden charge reaches the Sojourner.
        # The Turn bodies' own fields name none of it; their visible state is
        # the visible-state route's, which (with every other public route)
        # shows no more of it than before the charge (the shown encounter
        # named the centaur; the sheet may list Rage's resistances, which an
        # ended Rage drops).
        bodies = json.dumps(
            [
                {k: v for k, v in body.items() if k != "visible_state"}
                for body in (paused, delivered)
            ]
        ).lower()
        shown = _public(s, story)
        for secret in _secrets(centaur):
            assert secret not in bodies, secret
            assert shown.count(secret) <= baseline.count(secret), secret
