"""CRD Issue 15d (#231) milestone 1 playtest, chained through the product.

One Sojourner, one story, on the published-release store and the selected
C24 binding: the real ``create_app`` with the production provider resolver,
readiness and binding; only the provider transport is scripted
(``rpg_spine``), so the setup Writer's sheet and the GameMaster's
adjudication proposals are scripted data that code still validates. Only the
backend dice are scripted (``_d20``). No live provider is contacted, and
nothing is published or activated outside the test's temporary store.

The milestone-1 playtest, in order (#231 "Delivery milestones"):

1. **Create** a Dwarf Fighter 1 through GM-led setup. An inconsistent
   proposal (maximum Hit Points 11 where the build states 12; Dwarven
   Resilience's Poison Resistance not recorded) is named and refused at
   Accept with nothing stored (AC2). A reproposal inventing a Swim Speed and
   a Fire Resistance on the Dwarf's own sources is refused the same way;
   the legal proposal is then accepted in the same setup.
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
6. **Repair** an inconsistent maximum on a legacy sheet with no Hit Point
   evidence (test-only seeding again): named, the player supplies evidence,
   the server computes the maximum, and it survives reload.

Test-only seeding is ``_save`` (``store.save_state``) and is named at each
use. Everything else is a player or GameMaster surface.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

import pytest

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
    rpg_spine: Spine, monkeypatch: pytest.MonkeyPatch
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
    _play(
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
    [attack] = _audits(s, story, "creature_attack")
    parts = attack["damage"]
    assert any(p["responses"] == ["resistance"] for p in parts), parts
    taken = sum(p["taken"] for p in parts)
    # 1d4 + 2 Piercing (2 + 2) and 1d6 Poison (2, halved to 1).
    assert taken == 5, parts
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
