"""CRD Issue 15d (#231) milestone 1 playtest, chained through the product.

One Sojourner, one story, on the published-release store and the selected
binding (``CERTIFIED_RELEASE``: C27 as of #265; the function keeps its C24
name because inventory rows link it by node ID): the real ``create_app``
with the production provider resolver, readiness and binding; only the
provider transport is scripted (``rpg_spine``), so the setup Writer's sheet
and the GameMaster's adjudication proposals are scripted data that code still
validates. Only the backend dice are scripted (``_d20``). No live provider
is contacted, and nothing is published or activated outside the test's
temporary store.

The milestone-1 playtest, in order (#231 "Delivery milestones"):

1. **Create** a Dwarf Fighter 1 through GM-led setup. An inconsistent
   proposal (maximum Hit Points 11 where the build states 12; Dwarven
   Resilience's Poison Resistance not recorded) is named and refused at
   Accept with nothing stored (AC2). A reproposal inventing a Swim Speed and
   a Fire Resistance on the Dwarf's own sources is refused the same way;
   the legal proposal is then accepted in the same setup. The Fighter 1's
   Athletics check rolls (AC1: Tactical Mind is not yet held).
2. **Encounter** with a creature the pre-correction Initiative roster
   refused: an Archmage, whose printed Initiative (+7) is not its Dexterity
   modifier (+2), rolls its printed modifier at ``start_encounter``.
3. **Formerly silent defense**: a Venomous Snake's Bite reaches the Dwarf
   while the sheet records no Poison Resistance (test-only seeding of a
   legacy sheet: the product cannot store that omission). The Poison part
   is still halved from the typed grant (priority finding, Dwarven
   Resilience).
4. **Repair** the omission through the sheet route (preview writes
   nothing; confirm; reload).
5. **Advance** to Fighter 2 from the GameMaster's award (preview, confirm,
   reload; a repeated confirm is stale, the same request at the fresh
   revision is player-invalid). The level-2 sheet's Speed, Armor Class,
   resistances, proficiency legality and Hit Points are read back through
   the readers play uses (``price_character``, ``armor_class``, legality).
   The level brings Tactical Mind, an AC1 check contributor. M1 (C25-C27)
   refused the same Athletics check by name before any die; since C28 it
   executes: the failure offers it, the player uses it, the d10 leaves the
   check short and the Second Wind use is kept. Initiative (which cannot
   fail) still rolls as the Fighter 2 enters a fight with a Giant Ape, another profile
   the pre-correction roster refused. A second app over the same store (a
   restarted server) reads the same sheet and fight, and play continues.
   After step 6 a restarted app reads the repaired maximum again.
6. **Repair** an inconsistent maximum on a legacy sheet with no Hit Point
   evidence (test-only seeding again): named, the player supplies evidence,
   the server computes the maximum, and it survives reload.

Test-only seeding is ``_save`` (``store.save_state``) and is named at each
use. Everything else is a player or GameMaster surface. What the player is
shown is asserted on the player's own reads (the turn's ``visible_state``,
``GET /visible-state``, ``/rpg/sheet``, ``/scene``) and on the code-authored
summaries the Writer is handed to narrate (``_shown``).
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from afterworlds.api.app import create_app
from afterworlds.api.config import ApiSettings
from afterworlds.ingestion.mechanical.representation import (
    CreatureInitiativeFact,
    MovementMode,
)
from afterworlds.models.dnd5e_state import (
    DamageResponseGrant,
    DamageResponseKind,
    DamageType,
    Dnd5eCharacterState,
    HitPointGain,
    SpeedGrant,
)
from afterworlds.pipeline.rpg import (
    armor_class_legality,
    defense,
    encounters,
    initiative_roster,
    proficiency_legality,
    sheet_legality,
    spatial_turn,
    trait_legality,
)
from afterworlds.pipeline.rpg.capability import CERTIFIED_RELEASE
from afterworlds.services import rpg_setup
from afterworlds.services.dnd5e_state import coordination, store
from afterworlds.services.dnd5e_state.turn import load_turn_character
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
from tests.ingestion.mechanical.test_relentless_persistent_rage_on_published_release import (  # noqa: E501
    _CONFIG,
    _audits,
    _op,
    _view,
)
from tests.services.dnd5e_state.builders import ELF, real_index, with_legal_grants
from tests.services.dnd5e_state.test_sheet_revision import FIXED, LEVEL_1, fighter
from tests.services.dnd5e_state.test_trait_legality import _as

__all__ = ["g1_store", "rpg_spine"]  # fixtures used by pytest

DWARF = "character_origins.dwarf"
ARCHMAGE = "monsters.mages.archmage"  # Initiative +7 (17); Dexterity 14 (+2)
SNAKE = "animals.venomous_snake"
APE = "animals.giant_ape"  # Initiative +5 (15); Dexterity 14 (+2)
#: Fighter 1 (10) + Constitution +1 + Dwarven Toughness +1, from the probe of
#: setup's own judge chain on C24; Fighter 2 adds 6 + 1 + 1.
LEVEL_1_MAX, LEVEL_2_MAX = 12, 20


def _dwarf_fighter(maximum: int, *, resilience: bool) -> Dnd5eCharacterState:
    """A Dwarf Fighter 1 (the Elf of the builders re-speciesed, its
    proficiency cohort restated) with *maximum* Hit Points, recording
    Dwarven Resilience's Poison Resistance when *resilience*."""
    index = real_index()
    base = _as(fighter((LEVEL_1,), maximum), DWARF)
    base = with_legal_grants(
        index,
        base.model_copy(
            update={
                "senses": (),
                "languages": tuple(
                    g for g in base.languages or () if g.source.record_key != ELF
                ),
            }
        ),
    )
    if resilience:
        from afterworlds.pipeline.rpg import trait_legality

        base, _ = trait_legality.repaired(index, base)
    return base


def _propose(s: Spine, story: str, state: Dnd5eCharacterState, said: str) -> None:
    s.provider.push(
        "rpg_setup_writer",
        Reply(
            tool_input={
                "schema_version": 1,
                "gm_text": "Here is your Dwarf as written.",
                "result": {
                    "kind": "character_proposal",
                    "path": "completed_sheet",
                    "character": state.model_dump(mode="json"),
                    "unresolved": [],
                },
            }
        ),
    )
    s.turn(story, said)


def _sheet_id(s: Spine, story: str) -> str:
    with s.session_factory() as session:
        return str(rpg_setup._state(session, UUID(story)).character_sheet_id)


def _stored(s: Spine, sheet: str) -> Any:
    with s.session_factory() as session:
        return store.get_character(session, UUID(sheet))


def _save(s: Spine, sheet: str, **update: Any) -> None:
    """TEST-ONLY SEEDING: the stored sheet as an earlier build left it. No
    player or GameMaster route can store these faults today."""
    with s.session_factory() as session:
        found = store.get_character(session, UUID(sheet))
        assert found is not None
        store.save_state(
            session,
            "character",
            UUID(sheet),
            found.state.model_copy(update=update),
            expected_revision=found.revision,
            expected_binding=found.binding,
            now=NOW,
        )
        session.commit()


def _sheet(s: Spine, story: str) -> dict[str, Any]:
    resp = s.client.get(f"/api/stories/{story}/rpg/sheet")
    assert resp.status_code == 200, resp.text
    return resp.json()  # type: ignore[no-any-return]


def _post(s: Spine, story: str, route: str, body: dict[str, Any]) -> Any:
    return s.client.post(f"/api/stories/{story}/rpg/sheet/{route}", json=body)


def _play(s: Spine, story: str, tool_input: dict[str, Any]) -> dict[str, Any]:
    s.provider.push("rpg_adjudication", Reply(tool_input=tool_input))
    body = s.turn(story, "I stand my ground.")
    assert body["disposition"] == "delivered", body.get("pipeline_error_summary")
    return body


def _shown(s: Spine) -> list[str]:
    """The code-authored ``player_facing_summary`` lines the last Writer call
    was handed to narrate: the only surface where a shown roll's result
    reaches the player (the transcript carries the narration)."""
    [texts] = [c.texts for c in s.provider.calls_for("writer")][-1:]
    [views] = [
        line
        for line in "\n".join(texts).splitlines()
        if line.startswith('{"pending_player_roll_instruction"')
    ]
    return [v["player_facing_summary"] for v in json.loads(views)["views"]]


@contextmanager
def _restarted(s: Spine, tmp_path: Path) -> Iterator[Spine]:
    """A second app over the same store (``rpg_spine``'s ``tmp_path``), as a
    restarted server, sharing the scripted transport."""
    app = create_app(
        ApiSettings(
            database_url=f"sqlite:///{tmp_path / 'store.db'}",
            frontend_dist_dir=tmp_path / "x",
        )
    )
    with TestClient(app) as client:
        yield Spine(client, s.provider)


def _order(s: Spine, story: str) -> list[tuple[str, int]] | None:
    """The stored Initiative order (backend read), or None with no fight."""
    with s.session_factory() as session:
        fight = coordination.read(session, UUID(story)).document.encounter
    if fight is None:
        return None
    return [(str(e.subject.subject_id), e.total) for e in fight.order]


def _refused(s: Spine, story: str, tool_input: dict[str, Any]) -> dict[str, Any]:
    s.provider.push("rpg_adjudication", Reply(tool_input=tool_input))
    resp = s.client.post(f"/api/stories/{story}/turns", json={"user_input": "I try."})
    assert resp.status_code == 200, resp.text
    body: dict[str, Any] = resp.json()
    assert (body["disposition"], body["turn_id"]) == ("pipeline_error", None), body
    return body


def _athletics() -> dict[str, Any]:
    return {
        "check_label": "Athletics check",
        "subsystem_tag": "check",
        "visibility": "shown",
        "operation": "difficulty_check",
        "ability": "strength",
        "skill": "athletics",
        "difficulty": "medium",
    }


def _bite(snake: str, sheet: str) -> dict[str, Any]:
    return {
        "check_label": "Bite",
        "subsystem_tag": "attack",
        "visibility": "shown",
        "operation": "creature_attack",
        "creature_attack": {
            "attacker": _ref(snake),
            "entry": "Bite",
            "target": _ref(sheet, "character"),
            "range": "within_reach",
            "cover": "none",
            "attacker_light": "bright",
            "target_light": "bright",
            "target_within_5_feet": True,
            "allies_within_5_feet_of_target": [],
        },
    }


def test_the_m1_playtest_runs_through_the_product_on_the_selected_c24(
    rpg_spine: Spine, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    s = rpg_spine
    index = real_index()
    assert index.binding.mechanical_projection_uuid == CERTIFIED_RELEASE[2]

    # -- 1. Create: an inconsistent sheet is refused, the legal one accepted.
    s.seed_hosted()
    resp = s.client.post(
        "/api/stories", json={"title": "Deep", "mode": "rpg", "character_name": "Brom"}
    )
    assert resp.status_code == 201, resp.text
    story = str(resp.json()["story_id"])
    s.turn(story, "A mountain hold under siege by things from the deep roads.")
    target = _view(s, story)["world_target"]
    _op(
        s, story, "confirm-world", {"expected_world_revision": target["world_revision"]}
    )
    _op(s, story, "rules-package", {"package_uuid": str(PACKAGE)})

    _propose(
        s,
        story,
        _dwarf_fighter(11, resilience=False),
        "A Dwarf Fighter, 11 Hit Points.",
    )
    candidate = _view(s, story)["candidate"]
    named = " | ".join(candidate["problems"])
    assert "hit_points.maximum: maximum 11 is not the 12" in named, named
    assert "dwarven_resilience grants resistance to poison" in named, named
    refused = s.client.post(
        f"/api/stories/{story}/rpg/setup/accept-character",
        json={"expected_candidate_revision": candidate["revision"]},
    )
    assert refused.status_code == 422, refused.text
    sheet = _sheet_id(s, story)
    assert _stored(s, sheet) is None  # nothing stored

    # The reproposal fixes those but invents a Swim Speed and a Fire
    # Resistance, cited to the Dwarf's own Speed and Dwarven Resilience.
    legal = _dwarf_fighter(LEVEL_1_MAX, resilience=True)
    [walk], [resists_poison] = legal.speeds, legal.damage_responses
    invented = legal.model_copy(
        update={
            "speeds": (
                walk,
                SpeedGrant(mode=MovementMode.SWIM, feet=30, source=walk.source),
            ),
            "damage_responses": (
                resists_poison,
                DamageResponseGrant(
                    damage_type=DamageType.FIRE,
                    response=DamageResponseKind.RESISTANCE,
                    source=resists_poison.source,
                ),
            ),
        }
    )
    _propose(s, story, invented, "12 Hit Points; I swim, and fire can't touch me.")
    candidate = _view(s, story)["candidate"]
    named = " | ".join(candidate["problems"])
    assert "maximum 11" not in named, named
    assert (
        "swim Speed 30 ft. from character_origins.dwarf/speed is not a Speed "
        "this source grants"
    ) in named, named
    assert (
        "resistance to fire damage from character_origins.dwarf/"
        "dwarven_resilience is not a damage response this source grants"
    ) in named, named
    refused = s.client.post(
        f"/api/stories/{story}/rpg/setup/accept-character",
        json={"expected_candidate_revision": candidate["revision"]},
    )
    assert (refused.status_code, refused.json()["error_code"]) == (
        422,
        "validation_failed",
    ), refused.text
    assert _stored(s, sheet) is None  # still nothing stored

    _propose(s, story, legal, "Fine: walking, and only poison resisted.")
    candidate = _view(s, story)["candidate"]
    assert candidate["problems"] == [], candidate["problems"]
    _op(
        s,
        story,
        "accept-character",
        {"expected_candidate_revision": candidate["revision"]},
    )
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
    created = _stored(s, sheet)
    assert created.binding.mechanical_projection_uuid == CERTIFIED_RELEASE[2]
    assert created.state.hit_points.maximum == LEVEL_1_MAX
    poison = (DamageType.POISON, DamageResponseKind.RESISTANCE)
    assert [(r.damage_type, r.response) for r in created.state.damage_responses] == [
        poison
    ]
    # The player's own reads: the sidebar and the sheet.
    assert s.visible(story)["character"] == {
        "character_name": "Brom",
        "character_class": "Fighter 1",
        "level": 1,
        "current_hp": LEVEL_1_MAX,
        "maximum_hp": LEVEL_1_MAX,
        "active_conditions": [],
    }
    first = _sheet(s, story)
    assert (first["level"], first["maximum_hp"], first["problems"]) == (1, 12, [])

    # AC1 inapplicable case (``ac1_contributors.json`` ``tactical_mind``):
    # Tactical Mind is gained at Fighter 2, so the Fighter 1's Athletics check
    # rolls. The player is shown the code's result: 12 - 1 against DC 15.
    _d20(monkeypatch, 12)
    _play(s, story, {"rolls": [_athletics()]})
    assert _shown(s) == ["Strength (Athletics) check: rolled 11, vs DC 15, — failure"]
    [check] = _audits(s, story, "difficulty_check")
    assert check["breakdown"] == {"strength_modifier": -1}, check

    # -- 3 (seeding). A legacy sheet omitting the Poison Resistance.
    _save(s, sheet, damage_responses=())  # TEST-ONLY SEEDING
    view = _sheet(s, story)
    assert [p["path"] for p in view["grant_problems"]] == ["damage_responses"]
    assert _stored(s, sheet).state.damage_responses == ()

    # -- 2. Encounter: the Archmage was refused by the pre-correction roster.
    # The pre-correction gate (``initiative_roster.require``) admitted only
    # DEXTERITY_ONLY templates; the Archmage's printed +7 is not its +2.
    assert ARCHMAGE not in initiative_roster.DEXTERITY_ONLY
    [printed] = [
        f.modifier
        for f in encounters.facts_of(index, ARCHMAGE)
        if isinstance(f, CreatureInitiativeFact)
    ]
    assert printed == 7
    _d20(monkeypatch, 2, 20, 1, 15)  # Brom, the snake, the Archmage; the bite
    snake_new, mage_new = _new("Hiss", SNAKE), _new("Vess", ARCHMAGE)
    refs = [_ref(sheet, "character"), snake_new["subject"], mage_new["subject"]]
    entry = _entry("start_encounter", refs, refs, (snake_new, mage_new))
    _play(s, story, {"rolls": [entry]})
    # A shown entry hands the Writer each seen roll and the acting order, the
    # creatures by the names they entered under (gaps.md 3). There is still
    # no scene, and a scene's player view (``api/scene.py``) has no order.
    assert _shown(s) == [
        "Combat begins. Initiative: you 4, Hiss 22, Vess 8. Acting order: "
        "Hiss (22), Vess (8), you (4)."
    ]
    scene = s.client.get(f"/api/stories/{story}/scene")
    assert scene.status_code == 404, scene.text
    [started] = _audits(s, story, "start_encounter")
    mage_roll = started["rolls"][2]  # one roll per combatant, in order
    assert mage_roll["breakdown"] == {"initiative_modifier": 7}, mage_roll
    assert mage_roll["raw_rolls"] == [1], mage_roll
    with s.session_factory() as session:
        encounter = coordination.read(session, UUID(story)).document.encounter
    assert encounter is not None
    assert len(encounter.order) == 3
    snake = str(encounter.next_subject.subject_id)  # 20 + its modifier: first
    assert snake != sheet

    # -- 3. The snake's Bite: Poison halved from the typed grant.
    before = _stored(s, sheet).state.hit_points.current
    bitten = _play(
        s,
        story,
        {
            "rolls": [
                _edge_roll("begin_turn", snake),
                _bite(snake, sheet),
                _edge_roll("end_turn", snake),
            ]
        },
    )
    # The Writer is handed the hit (15 + 4), the damage as rolled and taken,
    # the Resistance applied and the Hit Points before and after (gaps.md 4).
    assert _shown(s) == [
        "Turn begins",
        "Bite: rolled 19, — success. You took 5 damage (rolled 6; Resistance "
        "applied). Your Hit Points: 12 → 7.",
        "Turn ends",
    ]
    assert bitten["visible_state"]["character"]["current_hp"] == before - 5
    [attack] = _audits(s, story, "creature_attack")
    parts = attack["damage"]
    # 1d4 + 2 Piercing (2 + 2) and 1d6 Poison (2, halved to 1): one record of
    # 6 rolled, 5 taken. The Piercing is not halved (that would leave 3), so
    # the Resistance reaches only the Poison (AC1 applicable/inapplicable).
    assert [(p["rolled"], p["taken"], p["responses"]) for p in parts] == [
        (6, 5, ["resistance"])
    ], parts
    hit = _stored(s, sheet).state
    assert hit.hit_points.current == before - 5
    assert hit.damage_responses == ()  # still the seeded omission
    _play(
        s,
        story,
        {
            "rolls": [
                _edge_roll("end_encounter", sheet, "character") | {"subject": None}
            ]
        },
    )

    # -- 4. Repair the omission through the sheet route.
    view = _sheet(s, story)
    at = view["sheet_revision"]
    preview = _post(
        s, story, "repair", {"expected_sheet_revision": at, "confirm": False}
    )
    assert preview.status_code == 200, preview.text
    assert any(
        "dwarven_resilience added" in g for g in preview.json()["proposal"]["grants"]
    )
    assert _stored(s, sheet).revision == at  # a preview writes nothing
    fixed = _post(s, story, "repair", {"expected_sheet_revision": at, "confirm": True})
    assert fixed.status_code == 200, fixed.text
    reread = _sheet(s, story)
    assert reread["grant_problems"] == [] and reread["sheet_revision"] == at + 1
    assert [
        (r.damage_type, r.response) for r in _stored(s, sheet).state.damage_responses
    ] == [poison]

    # -- 5. Advance: the GameMaster's award, then the player's level.
    _play(
        s,
        story,
        {
            "rolls": [],
            "experience_award": {
                "basis": "challenge",
                "reason": "Held the gate against the deep-road raid",
                "amount": 300,
            },
        },
    )
    view = _sheet(s, story)
    assert (view["level"], view["advancement_available"]) == (1, True)
    advance = {
        "expected_sheet_revision": view["sheet_revision"],
        "class_record_key": "classes.fighter",
        "method": "fixed",
    }
    preview = _post(s, story, "advance", {**advance, "confirm": False})
    assert preview.status_code == 200, preview.text
    assert preview.json()["level_gain"]["level"] == 2
    assert _stored(s, sheet).revision == view["sheet_revision"]
    gained = _post(s, story, "advance", {**advance, "confirm": True})
    assert gained.status_code == 200, gained.text
    reread = _sheet(s, story)
    assert (reread["level"], reread["maximum_hp"], reread["problems"]) == (
        2,
        LEVEL_2_MAX,
        [],
    )
    current = _stored(s, sheet).state.hit_points.current
    assert current == before - 5  # a level raises the maximum only
    again = _post(s, story, "advance", {**advance, "confirm": True})
    assert (again.status_code, again.json()["error_code"]) == (
        409,
        "sheet_revision_stale",
    )
    # At the fresh revision the same request is a player-invalid change, not
    # a stale one: 300 Experience Points do not reach level 3. The internal
    # gate a legal advance still passes (``rpg_sheet._judge_revision`` on the
    # gained sheet) has no real failing witness here, and none is injected.
    fresh = _post(
        s,
        story,
        "advance",
        {
            **advance,
            "expected_sheet_revision": reread["sheet_revision"],
            "confirm": True,
        },
    )
    assert reread["advancement_blockers"], reread
    assert (fresh.status_code, fresh.json()["error_code"]) == (422, "validation_failed")
    assert fresh.json()["detail"]["problems"] == "; ".join(
        reread["advancement_blockers"]
    )
    assert _stored(s, sheet).revision == reread["sheet_revision"]

    # The level-2 sheet through the readers play uses, after reload.
    with s.session_factory() as session:
        level_2 = load_turn_character(session, UUID(sheet), now=NOW)
    state, at_2 = level_2.stored.state, level_2.index
    assert at_2 is not None and level_2.readiness == ()
    assert state.hit_points.maximum == LEVEL_2_MAX  # persisted
    priced = spatial_turn.price_character(level_2)
    assert priced is not None
    profile, _ = priced
    assert (profile.walk_ft, profile.swim_ft, profile.held) == (30, 0, None)
    assert spatial_turn.speed_hold(level_2) is None
    ac = defense.armor_class(level_2)  # unarmored: 10 + Dexterity modifier
    assert ac.value == 10 + (state.ability_scores.dexterity - 10) // 2, ac
    assert [(r.damage_type, r.response) for r in state.damage_responses] == [poison]
    assert trait_legality.failures(at_2, state) == ()
    assert proficiency_legality.grant_failures(at_2, state) == ()
    assert armor_class_legality.failures(at_2, state) == ()
    assert sheet_legality.hit_point_failures(at_2, state) == ()
    level_2_view = {
        "character_name": "Brom",
        "character_class": "Fighter 2",
        "level": 2,
        "current_hp": before - 5,
        "maximum_hp": LEVEL_2_MAX,
        "active_conditions": [],
    }
    assert s.visible(story)["character"] == level_2_view

    # AC1 applicable case, gained with the level: Tactical Mind (Fighter 2,
    # classes.md:4741) can turn any failed check. M1 (C25-C27) refused this
    # check naming it, before any die; since C28 it executes (#231 M2,
    # ``pipeline/rpg/tactical.py``). The failed d20 offers it to the player,
    # never showing the total or the DC, with nothing written yet. Used, the
    # d10 (2) leaves 13 short of DC 15: the check still fails, so the Second
    # Wind use is kept and the sheet is unchanged.
    turns = len(s.transcript(story))
    sheet_before = _sheet(s, story)
    thrown = _d20(monkeypatch, 12)
    _play(s, story, {"rolls": [_athletics()]})
    assert thrown == ["1d20"]  # the d10 only on the answer
    resp = s.client.get(f"/api/stories/{story}/rpg/pending-interaction")
    assert resp.status_code == 200, resp.text
    asked = resp.json()["interaction"]["pending_decision"]
    assert asked["prompt"] == (
        "The check fails. Expend a use of Second Wind for Tactical Mind: roll "
        "1d10 and add it to the check (the use is kept if the check still fails)?"
    )
    assert [o["option_id"] for o in asked["options"]] == ["use", "keep"]
    assert _sheet(s, story) == sheet_before
    resp = s.client.post(
        f"/api/stories/{story}/rpg/decisions",
        json={
            "decision_request_id": asked["decision_request_id"],
            "expected_decision_revision": asked["decision_revision"],
            "option_id": "use",
        },
    )
    assert resp.status_code == 200, resp.text
    ready = resp.json()
    assert ready["interaction_phase"] == "ready_for_narration", ready
    resp = s.client.post(
        f"/api/stories/{story}/rpg/sequences/{ready['sequence_id']}/resume"
    )
    assert resp.status_code == 200, resp.text
    resumed = resp.json()
    assert resumed["disposition"] == "delivered", resumed["pipeline_error_summary"]
    assert thrown == ["1d20", "1d10"]
    assert len(s.transcript(story)) > turns
    assert _shown(s) == ["Strength (Athletics) check: rolled 13, vs DC 15, — failure"]
    _, pushed = _audits(s, story, "difficulty_check")
    record = pushed["tactical_mind"]
    assert {k: record[k] for k in record if k != "authorities"} == {
        "total_before": 11,
        "dc": 15,
        "chosen_by": "decision",
        "choice": "use",
        "faces": [2],
        "bonus": 2,
        "total_after": 13,
        "use_expended": False,
        "uses_expended_before": 0,
    }, record
    assert list(record["authorities"]) == ["source:classes.fighter.tactical_mind"]
    [second_wind] = [
        c
        for c in _stored(s, sheet).state.usage_counters or ()
        if c.counter_id == "classes.fighter:second_wind"
    ]
    assert second_wind.expended == 0  # refunded: the check still failed
    assert resumed["visible_state"]["character"] == level_2_view
    assert _sheet(s, story) == sheet_before

    # AC1 inapplicable case: an Initiative roll cannot fail, so the Fighter 2
    # still enters a fight, with a Giant Ape this time (printed +5, Dexterity
    # +2), another profile the pre-correction roster refused.
    assert APE not in initiative_roster.DEXTERITY_ONLY
    _d20(monkeypatch, 11, 9)  # Brom, the ape
    ape_new = _new("Grak", APE)
    refs = [_ref(sheet, "character"), ape_new["subject"]]
    _play(s, story, {"rolls": [_entry("start_encounter", refs, refs, (ape_new,))]})
    assert _shown(s) == [
        "Combat begins. Initiative: you 13, Grak 14. Acting order: Grak (14), "
        "you (13)."
    ]
    brom_roll, ape_roll = _audits(s, story, "start_encounter")[-1]["rolls"]
    assert (brom_roll["raw_rolls"], brom_roll["total"]) == ([11], 13), brom_roll
    assert brom_roll["breakdown"] == {"dexterity_modifier": 2}, brom_roll
    assert ape_roll["breakdown"] == {"initiative_modifier": 5}, ape_roll
    assert (ape_roll["raw_rolls"], ape_roll["total"]) == ([9], 14), ape_roll
    # The stored order the Writer's line was drawn from.
    ape_id = str(_audits(s, story, "start_encounter")[-1]["admitted"][0]["subject_id"])
    order = [(ape_id, 14), (sheet, 13)]
    assert _order(s, story) == order

    # Reload: a second app over the same store, as a restarted server.
    with _restarted(s, tmp_path) as r:
        assert r.visible(story)["character"] == level_2_view
        assert _sheet(r, story) == sheet_before
        assert _order(r, story) == order  # the fight survived the restart
        # Play continues on the restarted server.
        ended = _play(
            r,
            story,
            {
                "rolls": [
                    _edge_roll("end_encounter", sheet, "character") | {"subject": None}
                ]
            },
        )
        assert ended["visible_state"]["character"] == level_2_view
        assert _order(r, story) is None

    # -- 6. Repair a maximum with no evidence (legacy sheet).
    hp = _stored(s, sheet).state.hit_points
    _save(  # TEST-ONLY SEEDING
        s,
        sheet,
        hit_point_gains=None,
        hit_points=hp.model_copy(update={"maximum": 30}),
    )
    view = _sheet(s, story)
    assert view["problems"] and view["maximum_hp"] == 30, view["problems"]
    assert [a["level"] for a in view["asks"]] == [1, 2], view["asks"]
    evidence = [{"method": "level_1"}, {"method": "fixed"}]
    at = view["sheet_revision"]
    body = {"expected_sheet_revision": at, "hit_point_evidence": evidence}
    preview = _post(s, story, "repair", {**body, "confirm": False})
    assert preview.status_code == 200, preview.text
    proposal = preview.json()["proposal"]
    assert (proposal["maximum_from"], proposal["maximum_to"]) == (30, LEVEL_2_MAX)
    assert _stored(s, sheet).revision == at
    fixed = _post(s, story, "repair", {**body, "confirm": True})
    assert fixed.status_code == 200, fixed.text
    reread = _sheet(s, story)
    assert (reread["maximum_hp"], reread["problems"]) == (LEVEL_2_MAX, [])
    final = _stored(s, sheet)
    assert final.state.hit_point_gains == (LEVEL_1, FIXED)
    assert final.state.hit_points.maximum == LEVEL_2_MAX
    assert final.binding.mechanical_projection_uuid == CERTIFIED_RELEASE[2]
    assert isinstance(final.state.hit_point_gains[0], HitPointGain)
    # The repaired maximum survives a restart, on the player's reads.
    with _restarted(s, tmp_path) as r:
        assert _sheet(r, story) == reread
        assert r.visible(story)["character"]["maximum_hp"] == LEVEL_2_MAX
