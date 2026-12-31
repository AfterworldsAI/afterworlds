"""CRD Issue 15d (#231): Relentless Rage (Barbarian 11), Persistent Rage
(Barbarian 15) and Feral Instinct, through the product on the selected C20.

The real ``create_app`` on a private copy of the published-release store,
with the production provider resolver, readiness and binding; only the
provider transport and credential storage are doubled (``rpg_spine``). Each
Barbarian is created the way a Sojourner creates one: the setup Writer
proposes the completed sheet, setup validates it against the selected
binding, the Sojourner accepts it and confirms play configuration. Nothing
seeds the sheet, and no feature, contributor set or certificate is patched.
Only the backend dice are scripted (``_d20``); the GameMaster's adjudication
output is the scripted provider's.

One piece of state is set outside play: where a prior fight's Hit Points
are needed, the current Hit Points are saved as a prior session left them
(``_save``), as the C19 published proof does. Rage uses are spent in play.

Owner rulings exercised (15d): A, after hidden damage would drop a raging
Barbarian to 0 Hit Points without outright death, the optional Relentless
save is asked at once, revealing only the character's consequence and the
player's own choice; and, during a running rest, earned interruption credit
first, then the optional Persistent regain for uses still spent, nothing
spent when full.
"""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID

import pytest
import sqlalchemy as sa

from afterworlds.models.dnd5e_state import (
    BaseArmorClass,
    DieSize,
    GrantSource,
    HitPointGain,
)
from afterworlds.pipeline.rpg import advancement, rage, sheet_legality
from afterworlds.pipeline.rpg.capability import CERTIFIED_RELEASE
from afterworlds.services import rpg_setup
from afterworlds.services.dnd5e_state import coordination, store
from scripts.scripted_provider import Reply
from tests.api._spine import Spine
from tests.ingestion.mechanical.test_bounded_d20_on_published_release import (
    NOW,
    PACKAGE,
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
from tests.services.dnd5e_state.builders import (
    legal_character,
    real_index,
    with_feat_picks,
)

__all__ = ["g1_store", "rpg_spine"]  # fixtures used by pytest

BARBARIAN = "classes.barbarian"
BERSERKER = "classes.barbarian.path_of_the_berserker"
RAGE = "classes.barbarian.rage"
FERAL_INSTINCT = "classes.barbarian.feral_instinct"
HOUR = 3600
UNARMORED = BaseArmorClass(
    source=GrantSource(
        record_key="classes.barbarian.unarmored_defense",
        component_key="unarmored_defense",
    )
)
_CONFIG = {
    "dice_handling": "ai_rolls",
    "gm_cheating": False,
    "tone": "gritty",
    "session_type": "campaign",
    "house_rules": None,
    "acceptable_content": "no gore",
}


# ---------------------------------------------------------------------------
# Setup, through the product
# ---------------------------------------------------------------------------


def _sheet_for(level: int) -> dict[str, Any]:
    """A Barbarian *level* (Path of the Berserker from level 3): the shared
    legal cohort, the fixed Hit Point value at every level after the first
    (and the maximum it states), Unarmored Defense chosen. Setup validates
    every field."""
    index = real_index()
    table = advancement.thresholds(index)
    assert table is not None
    subclass = BERSERKER if level >= 3 else None
    # Its Ability Score Improvement feats taken: setup asks them before Accept.
    state = with_feat_picks(
        index,
        legal_character(
            index, BARBARIAN, level, subclass=subclass, hit_die=DieSize.D12
        ),
    ).model_copy(
        update={
            "hit_point_gains": (HitPointGain(method="level_1"),)
            + (HitPointGain(method="fixed"),) * (level - 1),
            "base_armor_class": UNARMORED,
            # A new character begins with its level's minimum XP (CRD Issue 15d AC2).
            "experience_points": table[level - 1],
        }
    )
    stated = sheet_legality.stated_maximum(index, state)
    maximum = stated[0] if isinstance(stated, tuple) else stated
    assert maximum is not None and state.hit_points is not None
    hp = state.hit_points.model_copy(update={"maximum": maximum, "current": maximum})
    return state.model_copy(update={"hit_points": hp}).model_dump(mode="json")


def _view(s: Spine, story: str) -> dict[str, Any]:
    resp = s.client.get(f"/api/stories/{story}/rpg/setup")
    assert resp.status_code == 200, resp.text
    return resp.json()  # type: ignore[no-any-return]


def _op(s: Spine, story: str, name: str, body: dict[str, Any]) -> dict[str, Any]:
    resp = s.client.post(f"/api/stories/{story}/rpg/setup/{name}", json=body)
    assert resp.status_code == 200, resp.text
    return resp.json()  # type: ignore[no-any-return]


def _set_up(s: Spine, level: int, preference: str | None = None) -> tuple[str, str]:
    """A fresh story through world, package, character and configuration to
    play, the Barbarian proposed by the setup Writer and accepted by the
    Sojourner, who sets Persistent Rage's hidden-Initiative *preference* on
    Accept as the character gains it (omitted when None). (story id, sheet
    id)."""
    # The scripted transport bills body size / 4 per pass, so the full C29
    # package prefix outruns 1000 credits in the long rest-and-initiative plays
    # (same budget as ``m1_owner_play``/``m2_owner_play``).
    s.seed_hosted("100000")
    resp = s.client.post(
        "/api/stories",
        json={"title": "Fury", "mode": "rpg", "character_name": "Brakka"},
    )
    assert resp.status_code == 201, resp.text
    story = str(resp.json()["story_id"])
    s.turn(story, "A frozen steppe where the clans hunt by starlight.")
    target = _view(s, story)["world_target"]
    _op(
        s, story, "confirm-world", {"expected_world_revision": target["world_revision"]}
    )
    _op(s, story, "rules-package", {"package_uuid": str(PACKAGE)})
    s.provider.push(
        "rpg_setup_writer",
        Reply(
            tool_input={
                "schema_version": 1,
                "gm_text": "Here is your Barbarian as written.",
                "result": {
                    "kind": "character_proposal",
                    "path": "completed_sheet",
                    "character": _sheet_for(level),
                    "unresolved": [],
                },
            }
        ),
    )
    s.turn(story, f"Here is my sheet: Barbarian {level}, Path of the Berserker.")
    candidate = _view(s, story)["candidate"]
    assert candidate["problems"] == [], candidate["problems"]
    # Offered only to a character gaining Persistent Rage (Barbarian 15).
    assert candidate["persistent_rage_preference_offered"] is (level >= 15)
    # Only One Base AC: the bases differ, so the Sojourner chooses Unarmored
    # Defense on Accept (CRD Issue 15d AC2), as the sheet above records it.
    assert candidate["base_armor_class_options"] == ["default", "unarmored_defense"]
    accept: dict[str, Any] = {
        "expected_candidate_revision": candidate["revision"],
        "base_armor_class": "unarmored_defense",
    }
    if preference is not None:
        accept["persistent_rage_hidden_initiative"] = preference
    _op(s, story, "accept-character", accept)
    resp = s.client.post(
        f"/api/stories/{story}/setup",
        json={
            "mode": "rpg",
            **{k: v for k, v in _CONFIG.items() if v is not None},
            "expected_configuration_revision": _view(s, story)[
                "configuration_revision"
            ],
        },
    )
    assert resp.status_code == 200, resp.text
    s.turn(story, "Ready to confirm settings.")
    revision = _view(s, story)["configuration_target"]["configuration_revision"]
    done = _op(s, story, "complete", {"expected_configuration_revision": revision})
    assert (done["phase"], done["play_status"]) == ("complete", "in_play")
    with s.session_factory() as session:
        sheet = rpg_setup._state(session, UUID(story)).character_sheet_id
    return story, str(sheet)


# ---------------------------------------------------------------------------
# Play helpers
# ---------------------------------------------------------------------------


def _play(s: Spine, story: str, *rolls: dict[str, Any]) -> dict[str, Any]:
    s.provider.push("rpg_adjudication", Reply(tool_input={"rolls": list(rolls)}))
    return s.turn(story, "The fury holds.")


def _pending(s: Spine, story: str) -> Any:
    resp = s.client.get(f"/api/stories/{story}/rpg/pending-interaction")
    assert resp.status_code == 200, resp.text
    return resp.json()["interaction"]


def _decision(s: Spine, story: str) -> dict[str, Any]:
    pending = _pending(s, story)
    assert pending is not None and pending.get("pending_decision"), pending
    return pending["pending_decision"]  # type: ignore[no-any-return]


def _answer(s: Spine, story: str, option: str) -> dict[str, Any]:
    """The pending decision answered *option* through the decision route
    and its sequence resumed to delivery: the resumed Turn, with the
    sequence id under ``"_sequence_id"``."""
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
    ready = resp.json()
    assert ready["interaction_phase"] == "ready_for_narration", ready
    resumed = s.client.post(
        f"/api/stories/{story}/rpg/sequences/{ready['sequence_id']}/resume"
    )
    assert resumed.status_code == 200, resumed.text
    body: dict[str, Any] = resumed.json()
    assert body["disposition"] == "delivered", body
    return {**body, "_sequence_id": ready["sequence_id"]}


def _delivered(s: Spine, story: str, *rolls: dict[str, Any]) -> dict[str, Any]:
    """A Turn delivered outright; a Barbarian 11's Rage election, when asked,
    kept (attacks do not extend it)."""
    body = _play(s, story, *rolls)
    pending = _pending(s, story)
    if pending and pending.get("pending_decision"):
        options = {o["option_id"] for o in pending["pending_decision"]["options"]}
        # A Barbarian 11 with Topple may also extend it by a forced save only.
        assert options == {"extend_rage", "extend_rage_if_save", "keep_rage"}, options
        return _answer(s, story, "keep_rage")
    assert body["disposition"] == "delivered", body.get("pipeline_error_summary", body)
    return body


def _state(s: Spine, sheet: str) -> Any:
    with s.session_factory() as session:
        stored = store.get_character(session, UUID(sheet))
    assert stored is not None
    return stored


def _save(s: Spine, sheet: str, **update: Any) -> None:
    """The stored sheet as a prior session left it (state only)."""
    with s.session_factory() as session:
        stored = store.get_character(session, UUID(sheet))
        assert stored is not None
        store.save_state(
            session,
            "character",
            UUID(sheet),
            stored.state.model_copy(update=update),
            expected_revision=stored.revision,
            expected_binding=stored.binding,
            now=NOW,
        )
        session.commit()


def _counter(s: Spine, sheet: str, counter_id: str) -> int:
    found = [
        c.expended
        for c in _state(s, sheet).state.usage_counters or ()
        if c.counter_id == counter_id
    ]
    return int(found[0]) if found else 0


def _rages(s: Spine, sheet: str) -> tuple[int, int]:
    """(expended, maximum) of the Rages counter."""
    [c] = [
        c
        for c in _state(s, sheet).state.usage_counters or ()
        if c.entitlement_key == "rages"
    ]
    return int(c.expended), int(c.maximum)


def _standing(s: Spine, sheet: str) -> Any:
    found = [
        e
        for e in _state(s, sheet).state.active_effects or ()
        if e.source.record_key == RAGE
    ]
    return found[0] if found else None


def _audits(s: Spine, story: str, operation: str) -> list[dict[str, Any]]:
    """The story's *operation* records: the roll audit's, and those an
    action-resolution sequence resolved (its own records; the ledger audits
    their dice as rolls, whose modifiers are a list, not an operation)."""
    with s.session_factory() as session:
        audited = session.execute(
            sa.text(
                "SELECT modifiers_json FROM rpg_roll_audit WHERE story_id = :s"
                " ORDER BY global_sequence"
            ),
            {"s": story},
        ).scalars()
        sequenced = session.execute(
            sa.text(
                "SELECT records_json FROM action_resolution_sequences"
                " WHERE story_id = :s ORDER BY rowid"
            ),
            {"s": story},
        ).scalars()
        raws = [
            *audited,
            *(r["modifiers_json"] for q in sequenced for r in json.loads(q)),
        ]
    return [
        p
        for raw in raws
        if isinstance(p := json.loads(raw), dict) and p.get("operation") == operation
    ]


def _rage(mode: str = "enter") -> dict[str, Any]:
    return {
        "check_label": "Rage",
        "subsystem_tag": "rage",
        "visibility": "shown",
        "operation": "rage",
        "rage": mode,
    }


def _elapsed(instance: str, seconds: int) -> dict[str, Any]:
    return {
        **_rage("elapsed"),
        "attestation": {"instance_id": instance, "elapsed_seconds": seconds},
    }


def _encounter(
    s: Spine, story: str, sheet: str, monkeypatch: pytest.MonkeyPatch, *faces: int
) -> str:
    """An encounter with one Goblin Warrior, through the GameMaster's
    ``start_encounter``; *faces* are the d20s thrown, the character's first.
    The goblin's id."""
    _d20(monkeypatch, *faces)
    goblin = _new("Grik")
    refs = [_ref(sheet, "character"), goblin["subject"]]
    _delivered(s, story, _entry("start_encounter", refs, refs, (goblin,)))
    with s.session_factory() as session:
        encounter = coordination.read(session, UUID(story)).document.encounter
    assert encounter is not None
    [other] = [
        str(e.subject.subject_id)
        for e in encounter.order
        if str(e.subject.subject_id) != sheet
    ]
    return other


def _hidden_scimitar(goblin: str, sheet: str) -> dict[str, Any]:
    return {
        "check_label": "Scimitar",
        "subsystem_tag": "attack",
        "visibility": "hidden",
        "operation": "creature_attack",
        "creature_attack": {
            "attacker": _ref(goblin),
            "entry": "Scimitar",
            "target": _ref(sheet, "character"),
            "range": "within_reach",
            "cover": "none",
            "attacker_light": "bright",
            "target_light": "bright",
            "target_within_5_feet": True,
            "allies_within_5_feet_of_target": [],
        },
    }


def _hidden_shortbow(goblin: str, sheet: str) -> dict[str, Any]:
    """The goblin's hidden Shortbow from beyond 5 feet. Retaliation answers
    only damage "from a creature that is within 5 feet" (classes.md:365),
    so no Reaction of the Barbarian's can answer this hit."""
    return {
        **_hidden_scimitar(goblin, sheet),
        "check_label": "Shortbow",
        "creature_attack": {
            **_hidden_scimitar(goblin, sheet)["creature_attack"],
            "entry": "Shortbow",
            "range": "within_normal_range",
            "target_within_5_feet": False,
            "hostiles_within_5_feet": [],
        },
    }


#: What a hidden goblin attack must never show the Sojourner.
_SECRETS = ("grik", "goblin", "scimitar", "shortbow", "creature_attack")


def _public(s: Spine, story: str, *bodies: dict[str, Any]) -> str:
    """Everything the Sojourner's public routes show for the story, and the
    given Turn responses, as one lowercase text."""
    shown: list[Any] = [*bodies]
    for path in ("rpg/pending-interaction", "rpg/sheet", "visible-state"):
        resp = s.client.get(f"/api/stories/{story}/{path}")
        assert resp.status_code == 200, resp.text
        shown.append(resp.json())
    resp = s.client.get(f"/api/stories/{story}/turns?limit=200")
    assert resp.status_code == 200, resp.text
    shown.append(resp.json())
    return json.dumps(shown).lower()


def _end_encounter(s: Spine, story: str, sheet: str) -> None:
    _delivered(
        s, story, _edge_roll("end_encounter", sheet, "character") | {"subject": None}
    )


def _rest(step: str, **kw: Any) -> dict[str, Any]:
    return {
        "check_label": "Rest",
        "subsystem_tag": "rest",
        "visibility": "shown",
        "operation": "rest",
        "rest_step": step,
        **kw,
    }


def _short_rest(s: Spine, story: str, episode: int) -> None:
    """A Short Rest kept to light activity, Hit Point Dice declined."""
    _delivered(s, story, _rest("start", rest="short"))
    _delivered(
        s,
        story,
        _rest(
            "finish",
            attestation={"instance_id": f"rest-{episode}.1", "elapsed_seconds": HOUR},
            hit_point_dice="decline",
            rest_activity={"beyond_light_activity": False},
        ),
    )


def _long_rest(s: Spine, story: str, episode: int) -> None:
    """A Long Rest: 6 hours' sleep and 2 of light activity, options declined."""
    _delivered(s, story, _rest("start", rest="long"))
    _delivered(
        s,
        story,
        _rest(
            "finish",
            attestation={
                "instance_id": f"rest-{episode}.1",
                "elapsed_seconds": 8 * HOUR,
            },
            rest_options="decline",
            rest_activity={
                "sleep_seconds": 6 * HOUR,
                "light_activity_seconds": 2 * HOUR,
            },
        ),
    )


# ---------------------------------------------------------------------------
# The selected release and the setup route
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("level", [11, 15])
def test_setup_records_a_real_barbarian_on_the_selected_c20(
    rpg_spine: Spine, level: int
) -> None:
    """The Barbarian is accepted by setup under the binding the selector
    names, and the player's own sheet route reads it back."""
    s = rpg_spine
    story, sheet = _set_up(s, level)
    assert real_index().binding.mechanical_projection_uuid == CERTIFIED_RELEASE[2]
    stored = _state(s, sheet)
    assert stored.binding.mechanical_projection_uuid == CERTIFIED_RELEASE[2]
    assert stored.state.classes[0].level == level
    assert stored.state.classes[0].subclass_record_key == BERSERKER
    view = s.client.get(f"/api/stories/{story}/rpg/sheet")
    assert view.status_code == 200, view.text
    # The release this proof binds to types both features (C20).
    for record in (rage.RELENTLESS_RAGE, rage.PERSISTENT_RAGE):
        component = real_index().component(record, record.rsplit(".", 1)[1])
        assert component is not None and component.facts, record


# ---------------------------------------------------------------------------
# Feral Instinct
# ---------------------------------------------------------------------------


def test_feral_instinct_gives_initiative_advantage(
    rpg_spine: Spine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A Barbarian 11 rolls Initiative with Advantage: two d20s, the higher
    kept, Feral Instinct named as the source. The goblin rolls one."""
    s = rpg_spine
    story, sheet = _set_up(s, 11)
    _encounter(s, story, sheet, monkeypatch, 3, 17, 9)
    [entry] = _audits(s, story, "start_encounter")
    [mine] = [
        r
        for r in entry["rolls"]
        if any(str(m["subject_id"]) == sheet for m in r["members"])
    ]
    assert mine["raw_rolls"] == [3, 17] and mine["chosen"] == 17, mine
    assert any(FERAL_INSTINCT in source for source in mine["advantage_sources"])
    [theirs] = [r for r in entry["rolls"] if r is not mine]
    assert theirs["raw_rolls"] == [9] and theirs["advantage_sources"] == []


# ---------------------------------------------------------------------------
# Relentless Rage, from a hidden source
# ---------------------------------------------------------------------------


def _raging_at_one(s: Spine, monkeypatch: pytest.MonkeyPatch) -> tuple[str, str, str]:
    """A Barbarian 11 first in the order, raging (the election kept), at 1
    Hit Point as a prior fight left it, the goblin about to act."""
    story, sheet = _set_up(s, 11)
    goblin = _encounter(s, story, sheet, monkeypatch, 20, 20, 1)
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
    return story, sheet, goblin


@pytest.mark.parametrize(
    ("option", "save", "hit_points", "raging", "uses"),
    [
        pytest.param("relentless_rage", 18, 22, True, 1, id="succeeded"),
        pytest.param("relentless_rage", 1, 0, False, 1, id="failed"),
        pytest.param("drop_to_0", None, 0, False, 0, id="declined"),
    ],
)
def test_a_hidden_hit_asks_relentless_at_once_and_reveals_nothing_hidden(
    rpg_spine: Spine,
    monkeypatch: pytest.MonkeyPatch,
    option: str,
    save: int | None,
    hit_points: int,
    raging: bool,
    uses: int,
) -> None:
    """Owner ruling A. The goblin's hidden Shortbow, from beyond 5 feet, hits
    (1d6 + 2, halved by Rage: 2) a raging Barbarian 11 at 1 Hit Point, which
    would drop it to 0 without killing it outright. Retaliation can't answer
    a source beyond 5 feet (``_hidden_shortbow``), so no Reaction is open.
    The Turn pauses at once with the player's own choice; the question,
    every public view and the delivered Turn reveal no source, attack, roll,
    the attack's DC, damage or modifier. A success sets twice the Barbarian
    level (22) and the Rage stands; a failed save is still a use and drops
    to 0, ending the Rage; declining spends nothing."""
    s = rpg_spine
    story, sheet, goblin = _raging_at_one(s, monkeypatch)
    _d20(monkeypatch, 18, *(() if save is None else (save,)))
    paused = _play(
        s,
        story,
        _edge_roll("begin_turn", goblin),
        _hidden_shortbow(goblin, sheet),
        _edge_roll("end_turn", goblin),
    )
    decision = _decision(s, story)
    assert [o["option_id"] for o in decision["options"]] == [
        "relentless_rage",
        "drop_to_0",
    ]
    asked = _public(s, story, paused)
    for secret in (goblin, *_SECRETS):
        assert secret not in asked, secret
    # Nothing is applied before the answer.
    assert _state(s, sheet).state.hit_points.current == 1
    delivered = _answer(s, story, option)
    after = _state(s, sheet).state
    assert after.hit_points.current == hit_points
    assert (_standing(s, sheet) is not None) is raging
    assert _counter(s, sheet, rage.RELENTLESS_COUNTER) == uses
    shown = _public(s, story, paused, delivered)
    for secret in (goblin, *_SECRETS):
        assert secret not in shown, secret
    if option == "relentless_rage" and hit_points:
        # Recharge: finishing a Short Rest resets the save's DC.
        _end_encounter(s, story, sheet)
        _short_rest(s, story, 1)
        assert _counter(s, sheet, rage.RELENTLESS_COUNTER) == 0


def test_a_hidden_hit_within_5_feet_holds_an_eligible_retaliation(
    rpg_spine: Spine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Retaliation answers damage from a creature within 5 feet and states
    no sight requirement (classes.md:365); a hidden roll does not rule it
    out. The goblin's hidden Scimitar, within 5 feet of the raging
    Barbarian 11 whose Reaction is unspent, is proposed with no Retaliation
    offer after it (on a release that does not type Retaliation, there is no
    executable path for it either), so it is held before any die: the Turn
    fails with the refusal's kind only (#231 AC6). Nothing is rolled, asked, applied or
    spent, and no public view names the source or the Reaction."""
    s = rpg_spine
    story, sheet, goblin = _raging_at_one(s, monkeypatch)
    before = _state(s, sheet)
    thrown = _d20(monkeypatch, 18)
    held = _play(
        s,
        story,
        _edge_roll("begin_turn", goblin),
        _hidden_scimitar(goblin, sheet),
        _edge_roll("end_turn", goblin),
    )
    assert held["disposition"] == "pipeline_error", held
    assert thrown == []
    pending = _pending(s, story)
    assert not (pending and pending.get("pending_decision")), pending
    after = _state(s, sheet)
    assert after.revision == before.revision
    assert after.state.hit_points.current == 1
    assert _standing(s, sheet) is not None
    assert _counter(s, sheet, rage.RELENTLESS_COUNTER) == 0
    shown = _public(s, story, held)
    for secret in (goblin, *_SECRETS, "retaliation"):
        assert secret not in shown, secret


# ---------------------------------------------------------------------------
# Persistent Rage
# ---------------------------------------------------------------------------


def _spend(s: Spine, story: str, sheet: str, count: int) -> None:
    """*count* Rages spent in play, each entered on the character's own turn
    and ended at ten minutes of attested time (a Persistent Rage asks no
    election and outlasts its turn)."""
    for _ in range(count):
        _delivered(
            s,
            story,
            _edge_roll("begin_turn", sheet, "character"),
            _rage(),
            _edge_roll("end_turn", sheet, "character"),
        )
        standing = _standing(s, sheet)
        assert standing is not None
        _delivered(s, story, _elapsed(standing.instance_id, 599))
        assert _standing(s, sheet) is not None  # not yet ten minutes
        _delivered(s, story, _elapsed(standing.instance_id, 600))
        assert _standing(s, sheet) is None


def test_initiative_offers_the_regain_once_and_a_replay_spends_nothing(
    rpg_spine: Spine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A Barbarian 15 with two Rages spent (each ended at ten minutes)
    rolls Initiative with Feral Instinct's Advantage and is asked whether to
    regain them; taking it restores every expended use and spends the
    feature. Resuming the delivered sequence again is the defined replay
    (``409 action_sequence_already_completed``) and changes nothing. The
    feature returns on finishing a Long Rest, not a Short Rest."""
    s = rpg_spine
    story, sheet = _set_up(s, 15)
    _spend(s, story, sheet, 2)
    assert _rages(s, sheet)[0] == 2
    _d20(monkeypatch, 4, 15, 9)
    goblin = _new("Grik")
    refs = [_ref(sheet, "character"), goblin["subject"]]
    _play(s, story, _entry("start_encounter", refs, refs, (goblin,)))
    decision = _decision(s, story)
    assert [o["option_id"] for o in decision["options"]] == [
        "regain_rage",
        "keep_persistent_rage",
    ]
    delivered = _answer(s, story, "regain_rage")
    after = _state(s, sheet)
    assert _rages(s, sheet)[0] == 0
    assert _counter(s, sheet, rage.PERSISTENT_COUNTER) == 1
    replay = s.client.post(
        f"/api/stories/{story}/rpg/sequences/{delivered['_sequence_id']}/resume"
    )
    assert replay.status_code == 409, replay.text
    assert "action_sequence_already_completed" in replay.text
    assert _state(s, sheet).revision == after.revision
    [entry] = _audits(s, story, "start_encounter")
    assert entry["persistent_rage"]["result"] == "regained"
    assert FERAL_INSTINCT in json.dumps(entry)
    _end_encounter(s, story, sheet)
    _short_rest(s, story, 1)
    assert _counter(s, sheet, rage.PERSISTENT_COUNTER) == 1
    _long_rest(s, story, 2)
    assert _counter(s, sheet, rage.PERSISTENT_COUNTER) == 0


@pytest.mark.parametrize("answer", ["keep_persistent_rage", None])
def test_declined_or_full_spends_nothing(
    rpg_spine: Spine, monkeypatch: pytest.MonkeyPatch, answer: str | None
) -> None:
    """Declining keeps the uses spent and the feature unspent. With every
    Rage unspent nothing is offered or spent."""
    s = rpg_spine
    story, sheet = _set_up(s, 15)
    if answer is not None:
        _spend(s, story, sheet, 1)
    _d20(monkeypatch, 4, 15, 9)
    goblin = _new("Grik")
    refs = [_ref(sheet, "character"), goblin["subject"]]
    body = _play(s, story, _entry("start_encounter", refs, refs, (goblin,)))
    if answer is None:
        assert body["disposition"] == "delivered", body
        pending = _pending(s, story)
        assert not (pending and pending.get("pending_decision"))
        assert _rages(s, sheet)[0] == 0
    else:
        _answer(s, story, answer)
        assert _rages(s, sheet)[0] == 1
    assert _counter(s, sheet, rage.PERSISTENT_COUNTER) == 0


#: What only the audit may say of a hidden Initiative's regain.
_REGAIN_SECRETS = (
    "regain",
    "saved_for_later",
    "standing_preference",
    "chosen_by",
    "expended_before",
    "persistent_rage_hidden_initiative",
)


@pytest.mark.parametrize(
    ("preference", "visibility", "result"),
    [
        pytest.param("regain_expended_uses", "hidden", "regained", id="set-hidden"),
        pytest.param(None, "hidden", "saved_for_later", id="absent-hidden"),
        pytest.param("regain_expended_uses", "shown", "asked", id="set-shown"),
    ],
)
def test_hidden_initiative_follows_the_preference_set_on_acquisition(
    rpg_spine: Spine,
    monkeypatch: pytest.MonkeyPatch,
    preference: str | None,
    visibility: str,
    result: str,
) -> None:
    """Owner decision (#231, 12 December 2026). The Sojourner sets Persistent
    Rage's hidden-Initiative preference on Accept, as the Barbarian 15 gains
    the feature, or leaves it out. A hidden Initiative never asks or reveals
    the regain: the preference regains every spent use, and its absence
    saves the regain for later. A shown Initiative still asks, whatever the
    preference."""
    s = rpg_spine
    story, sheet = _set_up(s, 15, preference)
    stored = _state(s, sheet).state
    assert stored.persistent_rage_hidden_initiative == preference
    _spend(s, story, sheet, 2)
    baseline = _public(s, story)
    _d20(monkeypatch, 4, 15, 9)
    goblin = _new("Grik")
    refs = [_ref(sheet, "character"), goblin["subject"]]
    body = _play(
        s, story, _entry("start_encounter", refs, refs, (goblin,), (), visibility)
    )
    if result == "asked":
        decision = _decision(s, story)
        assert [o["option_id"] for o in decision["options"]] == [
            "regain_rage",
            "keep_persistent_rage",
        ]
        _answer(s, story, "keep_persistent_rage")
        assert _rages(s, sheet)[0] == 2
        assert _counter(s, sheet, rage.PERSISTENT_COUNTER) == 0
        return
    assert body["disposition"] == "delivered", body
    pending = _pending(s, story)
    assert not (pending and pending.get("pending_decision")), pending
    [entry] = _audits(s, story, "start_encounter")
    assert entry["persistent_rage"]["result"] == result
    assert entry["persistent_rage"]["chosen_by"] == "standing_preference"
    regained = result == "regained"
    assert _rages(s, sheet)[0] == (0 if regained else 2)
    assert _counter(s, sheet, rage.PERSISTENT_COUNTER) == (1 if regained else 0)
    shown = _public(s, story, body)
    for secret in _REGAIN_SECRETS:
        assert shown.count(secret) <= baseline.count(secret), secret


@pytest.mark.parametrize("spent", [1, 3])
def test_initiative_over_a_running_rest_credits_first_then_offers_the_rest(
    rpg_spine: Spine, monkeypatch: pytest.MonkeyPatch, spent: int
) -> None:
    """Owner rule (#231). A Barbarian 15 with *spent* Rages spent starts a
    Long Rest; 70 minutes in, a shown Initiative stops it. The regain waits
    on the rest: nothing is asked at the roll. Settling the interruption
    first gives the Short Rest benefits its hour earned (one Rage back),
    then offers the regain only for uses still spent: with one spent,
    nothing is left, so nothing is asked or spent; with three, two are
    still spent and taking the regain restores them."""
    s = rpg_spine
    story, sheet = _set_up(s, 15)
    _spend(s, story, sheet, spent)
    _delivered(s, story, _rest("start", rest="long"))
    _d20(monkeypatch, 4, 15, 9)
    goblin = _new("Grik")
    refs = [_ref(sheet, "character"), goblin["subject"]]
    _delivered(s, story, _entry("start_encounter", refs, refs, (goblin,)))
    pending = _pending(s, story)
    assert not (pending and pending.get("pending_decision")), pending
    [entry] = _audits(s, story, "start_encounter")
    assert entry["persistent_rage"]["result"] == "after_rest_settlement"
    assert entry["persistent_rage"]["expended_before"] == spent
    assert _rages(s, sheet)[0] == spent
    # The GameMaster settles what the application recorded: no event named,
    # nothing timed; the earned Short Rest asks about Hit Point Dice.
    interrupt = _rest(
        "interrupt",
        attestation={"instance_id": "rest-1.1", "elapsed_seconds": 70 * 60},
        hit_point_dice="decline",
    )
    body = _play(s, story, interrupt)
    if spent == 1:
        assert body["disposition"] == "delivered", body
        pending = _pending(s, story)
        assert not (pending and pending.get("pending_decision")), pending
    else:
        decision = _decision(s, story)
        assert [o["option_id"] for o in decision["options"]] == [
            "regain_rage",
            "keep_persistent_rage",
        ]
        assert _rages(s, sheet)[0] == spent  # nothing applied before the answer
        _answer(s, story, "regain_rage")
    [settled] = [a for a in _audits(s, story, "rest") if a["step"] == "interrupt"]
    assert settled["credited"] is True
    [use] = [u for u in settled["uses"] if u["expended_before"] == spent]
    assert use["expended_after"] == spent - 1
    regain = "nothing_to_regain" if spent == 1 else "regained"
    assert settled["persistent_rage"]["result"] == regain
    assert _rages(s, sheet)[0] == 0
    assert _counter(s, sheet, rage.PERSISTENT_COUNTER) == (0 if spent == 1 else 1)
    episode = _state(s, sheet).state.rest_anchors.episode
    assert episode.status == "interrupted" and not episode.regain_waits
