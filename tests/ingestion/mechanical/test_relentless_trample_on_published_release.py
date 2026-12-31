"""CRD Issue 15d (#231): Relentless Rage after a creature save effect, the
Centaur Trooper's Trampling Charge, through the product on the selected
release.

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
a Dexterity save, which brings Danger Sense in for any Barbarian 2+ (C21;
on C20 it refused before a die). The charge is a Strength save (DC 14; failure:
1d6 + 4 Bludgeoning and Prone, ``monsters-A-Z.md``). The story has no map,
so the GameMaster names its target (OD-15c-1) and the effect spends the
entry's Recharge itself.

Harness as the peer's: the real ``create_app`` on a private copy of the
published-release store (``rpg_spine``), the Barbarian 11 created through
setup, no feature, contributor set, certificate or rule patched; only the
backend dice are scripted (``_d20``: each d20 the next face, any other die
2). State set outside play: the Barbarian's 1 Hit Point, as a prior fight
left it (as the peer does). The centaur is used as ``start_encounter`` mints
it (its uses recorded, none spent), and the charge spends its Recharge. The
Rage is entered in play.

Dice: the raging Barbarian's Strength save has Rage's Advantage (two d20s,
both 1: it fails); the d6 shows 2, so 6 Bludgeoning, halved by Rage to 3,
drops it from 1 to 0 without killing it outright. The Relentless save is
DC 10 Constitution (first use); success sets twice the Barbarian level, 22.

Retaliation (CRD Issue 15d, #231 Owner choice A): the Barbarian 11 is a
Berserker, and the charge enters their space, so the centaur is within 5
feet as its damage lands (``targets_within_5_feet``). The GameMaster offers
Retaliation right after the charge with the Barbarian's Handaxe (Slashing:
nothing it shows names the charge's Bludgeoning). Survival comes first: only
a successful Relentless save leaves them standing and able to answer, so
only then is the player asked again, and strikes back; a failed or declined
save leaves them at 0 Hit Points and the offer passes unasked, spending
nothing.

Runs on the recorded, selected release once it types Retaliation (C23);
until then the C23 cases skip and the control proves the charge is held
before any die on a release that doesn't.
"""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID

import pytest

from afterworlds.ingestion.mechanical.representation import ConditionKind
from afterworlds.models.dnd5e_state import SubjectReference
from afterworlds.pipeline.rpg import rage, retaliation
from afterworlds.pipeline.rpg.capability import CERTIFIED_RELEASE
from afterworlds.services.dnd5e_state import coordination, store
from afterworlds.services.dnd5e_state.authority import authority_index
from afterworlds.services.dnd5e_state.holdings import Holder, HolderKind, create_item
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
    # Minted from its stat block by start_encounter: its uses recorded, none
    # spent (no seed; the Recharge entry is usable as encounter creation left it).
    with s.session_factory() as session:
        centaur_state = store.get_creature(session, UUID(other))
    assert centaur_state is not None and centaur_state.state.usage_counters == ()
    return story, sheet, other


TAKE, LET_GO = f"{retaliation.TAKE}:0", retaliation.LET_GO


def _typed_or_skip() -> None:
    """The C23 cases run once the recorded, selected release types
    Retaliation's trigger and attack."""
    if not retaliation.typed(real_index()):
        pytest.skip("C23 not recorded: the selected release leaves Retaliation untyped")


def _charge(centaur: str, sheet: str, visibility: str) -> dict[str, Any]:
    """The charge entered the Barbarian's space: the centaur is within 5 feet
    of them as its damage lands."""
    return {
        "check_label": ENTRY,
        "subsystem_tag": "trample",
        "visibility": visibility,
        "operation": "creature_save_effect",
        "creature_save_effect": {
            "source": _ref(centaur),
            "entry": ENTRY,
            "targets": [_ref(sheet, "character")],
            "targets_within_5_feet": [_ref(sheet, "character")],
        },
    }


def _handaxe(s: Spine, sheet: str) -> str:
    """An equipped Handaxe on the Barbarian, admitted under its own binding."""
    with s.session_factory() as session:
        stored = store.get_character(session, UUID(sheet))
        assert stored is not None
        made = create_item(
            session,
            authority_index(session, stored.binding, now=NOW),
            Holder(HolderKind.CHARACTER, UUID(sheet)),
            "equipment.weapons.handaxe",
            equipped=True,
            now=NOW,
        )
        session.commit()
    return str(made.item_id)


def _offers(centaur: str, axe: str) -> list[dict[str, Any]]:
    """The Barbarian's Retaliation against the centaur as the GameMaster
    offers it: their Handaxe, with one judgment and scene. The engine adds
    every Unarmed Strike way (``retaliation.expand``): on the selected
    release its Damage option, Shove's push and prone and, the Handaxe
    leaving a hand free, Grapple, the centaur saving with ``target_save``."""
    return [
        {
            "check_label": "Strike back",
            "subsystem_tag": "attack",
            "visibility": "shown",
            "operation": "weapon_attack",
            "reaction_to": retaliation.offer_for(centaur),
            "retaliation": {
                "source_remains_hidden": False,
                "unseen_by_source": False,
                "basis": "it trampled through them and stands in reach",
                "target_save": "strength",
            },
            "weapon_attack": {
                "weapon_item_id": axe,
                "target": _ref(centaur),
                "range": "within_reach",
                "cover": "none",
                "attacker_light": "bright",
                "target_light": "bright",
                "hands": {"held": [{"item_id": axe, "hands": 1}], "free_hands": 1},
            },
        }
    ]


#: The Handaxe, then the added Unarmed Strike's Damage, push, prone, Grapple.
WAYS = 5


def _submit(s: Spine, story: str, option: str) -> dict[str, Any]:
    """The pending decision answered *option* through the decision route."""
    decision = _decision(s, story)
    resp = s.client.post(
        f"/api/stories/{story}/rpg/decisions",
        json={
            "decision_request_id": decision["decision_request_id"],
            "expected_decision_revision": decision["decision_revision"],
            "option_id": option,
        },
    )
    assert resp.status_code == 200, resp.text
    return resp.json()  # type: ignore[no-any-return]


def _resume(s: Spine, story: str, sequence_id: str) -> dict[str, Any]:
    resumed = s.client.post(f"/api/stories/{story}/rpg/sequences/{sequence_id}/resume")
    assert resumed.status_code == 200, resumed.text
    body: dict[str, Any] = resumed.json()
    assert body["disposition"] == "delivered", body
    return {**body, "_sequence_id": sequence_id}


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
    replay (``409 action_sequence_already_completed``) and writes nothing.

    Retaliation, offered after the charge: a success leaves them standing,
    so the player is asked next (naming nothing of the charge) and strikes
    back with the Handaxe, Prone so at Disadvantage, spending the Reaction;
    at 0 Hit Points the offer passes unasked and spends nothing."""
    _typed_or_skip()
    s = rpg_spine
    story, sheet, centaur = _centaur_first_at_one(s, monkeypatch)
    axe = _handaxe(s, sheet)
    with s.session_factory() as session:
        found = store.get_creature(session, UUID(centaur))
    assert found is not None and found.state.hit_points is not None
    centaur_hp = found.state.hit_points.current
    # What the Sojourner could already see: the centaur entered the encounter
    # shown, and the sheet lists Rage's Bludgeoning resistance.
    baseline = _public(s, story)
    standing = save is not None and hit_points > 0
    # The Strike back (Prone: Disadvantage) needs two more d20s.
    struck = (15, 15) if standing else ()
    rolled = _d20(monkeypatch, 1, 1, *(() if save is None else (save,)), *struck)
    paused = _play(
        s,
        story,
        _edge_roll("begin_turn", centaur),
        _charge(centaur, sheet, visibility),
        *_offers(centaur, axe),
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
    submitted = _submit(s, story, option)
    retaliated: dict[str, Any] | None = None
    if standing:
        # Standing and able to react: the Retaliation question comes next.
        assert submitted["interaction_phase"] == "pending_mechanical_decision"
        retaliated = _decision(s, story)
        assert [o["option_id"] for o in retaliated["options"]] == [
            *(f"{retaliation.TAKE}:{i}" for i in range(WAYS)),
            LET_GO,
        ]
        for secret in _secrets(centaur):
            assert secret not in _question(retaliated), secret
        submitted = _submit(s, story, TAKE)
    assert submitted["interaction_phase"] == "ready_for_narration", submitted
    delivered = _resume(s, story, submitted["sequence_id"])
    # Only the Relentless save is new, then the Strike back's dice: the stored
    # dice were not thrown again.
    assert rolled[len(before) :] == (
        (["1d20"] if save is not None else [])
        + (["2d20kl1", "1d6"] if standing else [])
    ), rolled
    after = _state(s, sheet)
    assert after.state.hit_points.current == hit_points
    assert (_standing(s, sheet) is not None) is raging
    assert _counter(s, sheet, rage.RELENTLESS_COUNTER) == uses
    with s.session_factory() as session:
        charged = store.get_creature(session, UUID(centaur))
    assert charged is not None
    assert [
        (c.counter_id, c.expended, c.maximum) for c in charged.state.usage_counters
    ] == [(f"{CENTAUR}/{ENTRY}", 1, 1)]
    assert _prone(s, sheet)  # the charge's failure rider, whatever the answer
    [audit] = _audits(s, story, "creature_save_effect")
    [target] = audit["targets"]
    assert target["damage"]["relentless_rage"]["result"] == result
    # Retaliation: taken only when the save left them standing.
    # The Handaxe's offer, then every other way to strike back, unanswered.
    [offer, *others] = _audits(s, story, "weapon_attack")
    assert len(others) == WAYS - 1  # the added ways, each answered once
    with s.session_factory() as session:
        document = coordination.read(session, UUID(story)).document
        hit = store.get_creature(session, UUID(centaur))
    me = SubjectReference(kind="character", subject_id=UUID(sheet))
    assert coordination.reaction_spent(document, me) is standing
    assert hit is not None and hit.state.hit_points is not None
    if standing:
        assert offer["retaliation"]["choice"] == TAKE
        assert offer["hit"] is True
        for other in others:
            assert (other["retaliation"], other["choice"]) == ("not_chosen", TAKE)
        assert hit.state.hit_points.current < centaur_hp
    else:
        assert (offer["retaliation"], offer["reason"]) == ("not_triggered", "down")
        for other in others:
            assert (other["retaliation"], other["reason"]) == ("not_triggered", "down")
        assert hit.state.hit_points.current == centaur_hp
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


def test_without_typed_retaliation_the_charge_is_held_before_any_die(
    rpg_spine: Spine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The control, on a selected release that does not type Retaliation's
    trigger and attack (C22): the charge on the Berserker 11 from within 5
    feet, with their Reaction unspent, has no executable answer, so the Turn
    fails before any die, shown, naming Retaliation. Nothing is rolled,
    asked, applied or spent."""
    if retaliation.typed(real_index()):
        pytest.skip("the selected release types Retaliation: the C23 cases run")
    s = rpg_spine
    story, sheet, centaur = _centaur_first_at_one(s, monkeypatch)
    before = _state(s, sheet)
    rolled = _d20(monkeypatch, 1, 1)
    held = _play(
        s,
        story,
        _edge_roll("begin_turn", centaur),
        _charge(centaur, sheet, "shown"),
        _edge_roll("end_turn", centaur),
    )
    assert held["disposition"] == "pipeline_error", held
    assert "retaliation" in json.dumps(held).lower()
    assert rolled == []
    assert _state(s, sheet).revision == before.revision
    assert _counter(s, sheet, rage.RELENTLESS_COUNTER) == 0
