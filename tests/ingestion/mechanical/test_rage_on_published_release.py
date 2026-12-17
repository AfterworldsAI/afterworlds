"""CRD Issue 15d (#231): Rage on the published, selected release.

``create_app`` on a private copy of the published-release store (the 15c
``g1_store``, which publishes the committed oracle ``CERTIFIED_RELEASE``
selects), the fake provider and an entitled Sojourner. A Barbarian 1 is
created on the story's sheet under the published binding; its armor is held
in the story's holdings. Every Turn goes through ``POST /turns``: only the
GameMaster's proposals and, for Initiative, the backend dice are scripted.
The production resolver reloads the sheet, its holdings and the exact bound
authority each Turn.

Entry, Heavy armor, elapsed time (Owner ruling A), extension, the lapse at
the end of the next turn, the ten-minute end and an encounter crossing are
each proved on the delivered path, as is a house rule on the Rage record
activated through the shared-change path and refused as an override.
"""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from afterworlds.ingestion.mechanical.representation import (
    AttackDamageBonusFact,
    EffectEntryRestrictionFact,
    HeroicInspirationGainFact,
    RestInterruptionFact,
)
from afterworlds.models.dnd5e_state import BaseArmorClass, GrantSource
from afterworlds.models.enums import DiceHandling, OverrideOperationEnum, RpgPlayStatus
from afterworlds.persistence.crud.session_state import (
    get_rpg_session_state_by_story,
    update_rpg_session_state,
)
from afterworlds.services.dnd5e_state import coordination, service, store
from afterworlds.services.dnd5e_state.authority import authority_index
from afterworlds.services.dnd5e_state.holdings import Holder, HolderKind, create_item
from afterworlds.services.dnd5e_state.shared_changes import (
    ChangeStatus,
    OverrideSpec,
    activate,
    request_change,
)
from afterworlds.services.rules_authority.override_set import EMPTY_OVERRIDE_SET_UUID
from afterworlds.services.rules_authority.targets import (
    MechanicalTarget,
    MechanicalTargetKind,
)
from tests.ingestion.mechanical.test_bounded_d20_on_published_release import (
    NOW,
    PACKAGE,
    RELEASE,
    _edge_roll,
    _rows,
    _turn,
    client,
    g1_store,
    gm,
)
from tests.ingestion.mechanical.test_combat_entry_on_published_release import (
    _d20,
    _entry,
    _new,
    _ref,
)
from tests.services.dnd5e_state.builders import legal_character, real_index

__all__ = ["client", "g1_store", "gm"]  # fixtures used by pytest

GM = list[list[dict[str, Any]]]
RAGE = "classes.barbarian.rage"
PLATE, SCALE, LEATHER = (
    "equipment.armor.plate_armor",
    "equipment.armor.scale_mail",
    "equipment.armor.leather_armor",
)


def _story(
    client: TestClient, *armor: str, character: Any = None, **sheet_update: Any
) -> tuple[str, str]:
    """An in-play story whose character is *character* (by default a
    Barbarian 1)
    on the published binding, validated on creation, holding *armor*
    equipped; *sheet_update* changes the default. (story id, sheet id)."""
    resp = client.post(
        "/api/stories",
        json={"title": "Rage", "mode": "rpg", "character_name": "Brakka"},
    )
    assert resp.status_code == 201, resp.text
    story = str(resp.json()["story_id"])
    with client.app.state.session_factory() as s:
        state = get_rpg_session_state_by_story(s, UUID(story))
        assert state is not None
        sheet = state.character_sheet_id
        stored = service.create_character(
            s,
            sheet,
            PACKAGE,
            (
                character or legal_character(real_index(), "classes.barbarian", 1)
            ).model_copy(update=sheet_update),
            now=NOW,
        )
        for record in armor:
            create_item(
                s,
                authority_index(s, stored.binding, now=NOW),  # the sheet's own
                Holder(HolderKind.CHARACTER, sheet),
                record,
                now=NOW,
                equipped=True,
            )
        update_rpg_session_state(
            s,
            state.model_copy(
                update={
                    "play_status": RpgPlayStatus.IN_PLAY,
                    "dice_handling": DiceHandling.AI_ROLLS,
                    "gm_cheating": False,
                }
            ),
        )
        s.commit()
    return story, str(sheet)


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


def _begin(sheet: str) -> dict[str, Any]:
    return _edge_roll("begin_turn", sheet, "character")


def _end(sheet: str) -> dict[str, Any]:
    return _edge_roll("end_turn", sheet, "character")


def _play(client: TestClient, gm: GM, story: str, *proposals: dict[str, Any]) -> Any:
    gm.append(list(proposals))
    return _turn(client, story, "The fury holds.")


#: The player's standing answer to Rage's extension election (C19), asked
#: on entry through the decision source: attacks never extend it, so a
#: historical C18 sequence keeps its meaning on the selected release.
KEEP = "keep_rage"


def _pending(client: TestClient, story: str) -> Any:
    resp = client.get(f"/api/stories/{story}/rpg/pending-interaction")
    assert resp.status_code == 200, resp.text
    return resp.json()["interaction"]


def _answered(client: TestClient, story: str, elect: str) -> Any:
    """The Turn's pending Rage election, answered by the player through the
    decision route and the sequence resumed to delivery; ``None`` when none
    is pending (no election typed under the binding)."""
    pending = _pending(client, story)
    decision = pending.get("pending_decision") if pending else None
    if decision is None:
        return None
    assert {o["option_id"] for o in decision["options"]} >= {"extend_rage", KEEP}
    assert "enemy" not in json.dumps(decision).lower()  # nothing secret asked
    resp = client.post(
        f"/api/stories/{story}/rpg/decisions",
        json={
            "decision_request_id": decision["decision_request_id"],
            "expected_decision_revision": decision["decision_revision"],
            "option_id": elect,
        },
    )
    assert resp.status_code == 200, resp.text
    ready = resp.json()
    assert ready["interaction_phase"] == "ready_for_narration", ready
    resumed = client.post(
        f"/api/stories/{story}/rpg/sequences/{ready['sequence_id']}/resume"
    )
    assert resumed.status_code == 200, resumed.text
    body = resumed.json()
    assert body["disposition"] == "delivered", body
    return decision


def _delivered(
    client: TestClient, gm: GM, story: str, *proposals: Any, elect: str = KEEP
) -> Any:
    """A delivered Turn; a Rage entry's election, when asked, answered
    *elect*. The answered decision, or ``None``."""
    body = _play(client, gm, story, *proposals)
    decision = _answered(client, story, elect)
    if decision is None:
        assert body["disposition"] == "delivered", body["pipeline_error_summary"]
    return decision


def _failed(client: TestClient, gm: GM, story: str, *proposals: Any) -> str:
    """A Turn that fails closed: its summary."""
    body = _play(client, gm, story, *proposals)
    assert body["disposition"] == "pipeline_error", body
    return str(body["pipeline_error_summary"])


def _state(client: TestClient, sheet: str) -> Any:
    with client.app.state.session_factory() as s:
        stored = store.get_character(s, UUID(sheet))
    assert stored is not None
    return stored


def _standing(client: TestClient, sheet: str) -> Any:
    found = [
        e
        for e in _state(client, sheet).state.active_effects or ()
        if e.source.record_key == RAGE
    ]
    return found[0] if found else None


def _expended(client: TestClient, sheet: str) -> int:
    [counter] = [
        c
        for c in _state(client, sheet).state.usage_counters or ()
        if c.entitlement_key == "rages"
    ]
    return int(counter.expended)


def _rage_audits(client: TestClient, story: str) -> list[dict[str, Any]]:
    """Every delivered Rage record's provenance, in Turn order. A Turn
    resolved directly audits it in ``rpg_roll_audit``; one resumed through
    an action-resolution sequence (C19's entry election) keeps the dice-free
    record in the sequence's ``records_json``, whose final audit projects
    roll events only. A Rage record is dice-free, so it is in exactly one."""
    direct = _rows(
        client,
        "SELECT t.timestamp AS at, a.global_sequence AS n, a.modifiers_json AS m"
        " FROM rpg_roll_audit a JOIN turns t ON t.turn_id = a.turn_id"
        " WHERE a.story_id = :s",
        s=story,
    )
    sequenced = _rows(
        client,
        "SELECT t.timestamp AS at, q.records_json AS records"
        " FROM action_resolution_sequences q"
        " JOIN turns t ON t.turn_id = q.originating_turn_id"
        " WHERE q.story_id = :s",
        s=story,
    )
    found = [(r.at, r.n, json.loads(r.m)) for r in direct]
    found += [
        (r.at, i, json.loads(record["modifiers_json"]))
        for r in sequenced
        for i, record in enumerate(json.loads(r.records))
    ]
    return [
        p
        for _, _, p in sorted(found, key=lambda f: (f[0], f[1]))
        if p.get("operation") == "rage"
    ]


def test_the_published_binding_is_the_selected_release(client: TestClient) -> None:
    """The story's sheet is bound to the release ``CERTIFIED_RELEASE`` names,
    so every Turn below runs on the selected package, not a test index."""
    from afterworlds.pipeline.rpg.capability import CERTIFIED_RELEASE

    _, sheet = _story(client)
    binding = _state(client, sheet).binding
    assert (
        binding.package_uuid,
        binding.release_version,
        binding.mechanical_projection_uuid,
    ) == CERTIFIED_RELEASE


@pytest.mark.parametrize(
    "armor", [(), (LEATHER,), (SCALE,)], ids=["unarmored", "light", "medium"]
)
def test_entry_outside_heavy_armor_spends_a_use_on_the_delivered_turn(
    client: TestClient, gm: GM, armor: tuple[str, ...]
) -> None:
    story, sheet = _story(client, *armor)
    before = _expended(client, sheet)
    _delivered(client, gm, story, _begin(sheet), _rage())
    effect = _standing(client, sheet)
    assert effect is not None and effect.elapsed_seconds == 0
    assert _expended(client, sheet) == before + 1
    [entered] = _rage_audits(client, story)
    assert entered["rage"] == "enter"
    assert entered["uses"]["expended_after"] == before + 1
    assert f"feature:{RAGE}" in entered["authorities"]


def test_entry_in_heavy_armor_fails_the_turn_and_spends_nothing(
    client: TestClient, gm: GM
) -> None:
    story, sheet = _story(client, PLATE)
    before = _expended(client, sheet)
    summary = _failed(client, gm, story, _begin(sheet), _rage())
    assert "invalid_selection" in summary
    assert "not entered in heavy armor" in summary
    assert _standing(client, sheet) is None
    assert _expended(client, sheet) == before
    assert _rage_audits(client, story) == []
    with client.app.state.session_factory() as s:
        document = coordination.read(s, UUID(story)).document
    assert document.active is None and document.uses == ()  # nothing applied


def test_one_rage_is_extended_timed_and_ends_at_ten_minutes(
    client: TestClient, gm: GM
) -> None:
    """Entered, its turn ended; 120 s pass outside any turn; the next turn
    extends it; 599 s still raging; the same total changes nothing; a lower
    total is refused; 600 s ends it with no use refunded or spent."""
    story, sheet = _story(client)
    before = _expended(client, sheet)
    _delivered(client, gm, story, _begin(sheet), _rage(), _end(sheet))
    rage_id = _standing(client, sheet).instance_id
    _delivered(client, gm, story, _elapsed(rage_id, 120))
    assert _standing(client, sheet).elapsed_seconds == 120
    _delivered(client, gm, story, _begin(sheet), _rage("extend"), _end(sheet))
    assert _standing(client, sheet).instance_id == rage_id
    _delivered(client, gm, story, _elapsed(rage_id, 599))
    assert _standing(client, sheet).elapsed_seconds == 599
    _delivered(client, gm, story, _elapsed(rage_id, 599))
    assert "only moves forward" in _failed(client, gm, story, _elapsed(rage_id, 300))
    assert _standing(client, sheet).elapsed_seconds == 599
    _delivered(client, gm, story, _elapsed(rage_id, 600))
    assert _standing(client, sheet) is None
    assert _expended(client, sheet) == before + 1
    results = [a.get("result") for a in _rage_audits(client, story)]
    assert results == [None, "recorded", None, "recorded", "unchanged", "ended"]
    assert "not the character's standing Rage" in _failed(
        client, gm, story, _elapsed(rage_id, 700)
    )


def test_an_unextended_rage_lapses_at_the_end_of_its_next_turn(
    client: TestClient, gm: GM
) -> None:
    story, sheet = _story(client)
    _delivered(client, gm, story, _begin(sheet), _rage(), _end(sheet))
    assert _standing(client, sheet) is not None
    _delivered(client, gm, story, _begin(sheet))
    assert _standing(client, sheet) is not None  # standing through that turn
    _delivered(client, gm, story, _end(sheet))
    assert _standing(client, sheet) is None
    assert "no Rage to extend" in _failed(
        client, gm, story, _begin(sheet), _rage("extend")
    )


def test_the_gamemasters_encounter_carries_one_rage_in_and_out(
    client: TestClient, gm: GM, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A Rage entered in exploration crosses the GameMaster's own
    ``start_encounter`` (Initiative on backend dice, the character's roll
    without Advantage) and ``end_encounter``: its instance, time and single
    spent use carry through, and ten minutes still end it."""
    story, sheet = _story(client)
    before = _expended(client, sheet)
    _delivered(client, gm, story, _begin(sheet), _rage(), _end(sheet))
    rage_id = _standing(client, sheet).instance_id
    _delivered(client, gm, story, _elapsed(rage_id, 30))
    _d20(monkeypatch, 20, 1)  # the character first, then the goblin
    goblin = _new("Grik")
    refs = [_ref(sheet, "character"), goblin["subject"]]
    _delivered(client, gm, story, _entry("start_encounter", refs, refs, (goblin,)))
    with client.app.state.session_factory() as s:
        encounter = coordination.read(s, UUID(story)).document.encounter
    assert encounter is not None
    assert str(encounter.order[0].subject.subject_id) == sheet
    rolls = [
        json.loads(r.modifiers_json)
        for r in _rows(
            client,
            "SELECT modifiers_json FROM rpg_roll_audit WHERE story_id = :s",
            s=story,
        )
        if json.loads(r.modifiers_json).get("operation") == "start_encounter"
    ]
    [mine] = [
        r
        for r in rolls[0]["rolls"]
        if [m["subject_id"] for m in r["members"]] == [sheet]
    ]
    assert mine["advantage_sources"] == mine["disadvantage_sources"] == []
    assert (
        _standing(client, sheet).instance_id,
        _standing(client, sheet).elapsed_seconds,
    ) == (
        rage_id,
        30,
    )
    # The character's combat turn keeps it going; 36 s attested.
    _delivered(
        client,
        gm,
        story,
        _begin(sheet),
        _rage("extend"),
        _elapsed(rage_id, 36),
        _end(sheet),
    )
    creature = str(encounter.order[1].subject.subject_id)
    _delivered(
        client,
        gm,
        story,
        _edge_roll("begin_turn", creature),
        _edge_roll("end_turn", creature),
        {
            "check_label": "Combat ends",
            "subsystem_tag": "combat",
            "visibility": "shown",
            "operation": "end_encounter",
        },
    )
    with client.app.state.session_factory() as s:
        assert coordination.read(s, UUID(story)).document.encounter is None
    assert (
        _standing(client, sheet).instance_id,
        _standing(client, sheet).elapsed_seconds,
    ) == (
        rage_id,
        36,
    )
    _delivered(client, gm, story, _elapsed(rage_id, 600))
    assert _standing(client, sheet) is None
    assert _expended(client, sheet) == before + 1


def _restriction_key() -> str:
    """C18's typed entry restriction on ``rage/rage``, as the selected C19
    carries it, by key."""
    component = real_index().component(RAGE, "rage")
    assert component is not None
    [key] = [
        f.fact_key
        for f in component.facts
        if isinstance(f.fact, EffectEntryRestrictionFact)
    ]
    return key


def _activate_house_rule(client: TestClient) -> None:
    """A house rule removing only the entry restriction, requested and
    activated through the shared-change path: ``request_change`` trials it
    through the package resolver and refuses an inapplicable override."""
    _disable(client, "house-rage-in-any-armor", RAGE, "rage", _restriction_key())


def _fact_key(record: str, component: str | None, family: type) -> tuple[str, str]:
    """The selected release's one typed *family* fact on *record* (in
    *component*, or in whichever component holds it): (component, fact key)."""
    found = [
        (c.semantic_key, f.fact_key)
        for c in real_index().records[record].components
        if component in (None, c.semantic_key)
        for f in c.facts
        if isinstance(f.fact, family)
    ]
    assert len(found) == 1, found
    return found[0]


def _disable(
    client: TestClient, override_id: str, record: str, component: str, fact: str
) -> None:
    """A house rule disabling one fact of the selected release, requested
    and activated through the shared-change path, before any sheet binds."""
    rule = OverrideSpec(
        override_id=override_id,
        target=MechanicalTarget(
            kind=MechanicalTargetKind.FACT,
            record_key=record,
            component_key=component,
            fact_key=fact,
        ),
        operation=OverrideOperationEnum.DISABLE,
        payload={"patch": "disable"},
    )
    with client.app.state.session_factory() as s, s.begin():
        change = request_change(
            s, PACKAGE, RELEASE, (rule,), requested_by="owner", now=NOW
        )
    with client.app.state.session_factory() as s, s.begin():
        assert activate(s, change, now=NOW).status is ChangeStatus.ACTIVE


@pytest.mark.parametrize(
    ("house_rule", "armor"),
    [(False, ()), (False, (PLATE,)), (True, ()), (True, (PLATE,))],
    ids=["c18-unarmored", "c18-plate", "house-rule-unarmored", "house-rule-plate"],
)
def test_a_house_rule_on_rage_is_refused_before_any_use_on_the_delivered_turn(
    client: TestClient, gm: GM, house_rule: bool, armor: tuple[str, ...]
) -> None:
    """The override applied through the rules authority, against its
    counterpart on the selected C19, which carries C18's restriction. The
    sheet is bound after activation, so the Turn reads the override-applied
    authority. Rage's changed template is refused as an override before any
    use is spent or Rage granted: it is not read as pre-C18, and plate is not
    admitted by the removed restriction. Without the rule, the restriction
    lets Rage enter unarmored and refuses plate."""
    if house_rule:
        _activate_house_rule(client)
    story, sheet = _story(client, *armor)
    binding = _state(client, sheet).binding
    with client.app.state.session_factory() as s:
        index = authority_index(s, binding, now=NOW)
    # The production reader (replay) carries class spell lists (CRD Issue 15d).
    assert "spells.guidance" in index.spell_lists["classes.cleric"]
    assert "spells.fire_bolt" not in index.spell_lists["classes.cleric"]
    component = index.component(RAGE, "rage")
    assert component is not None
    restricted = any(f.fact_key == _restriction_key() for f in component.facts)
    assert (RAGE in index.overridden, restricted) == (house_rule, not house_rule)
    assert (str(binding.override_set_uuid) != EMPTY_OVERRIDE_SET_UUID) == house_rule
    before = _expended(client, sheet)
    _delivered(client, gm, story, _begin(sheet))  # the binding itself plays
    if not house_rule and not armor:
        _delivered(client, gm, story, _rage())
        assert _standing(client, sheet) is not None
        assert _expended(client, sheet) == before + 1
        return
    summary = _failed(client, gm, story, _rage())
    if house_rule:
        assert "incompatible_certification" in summary
        assert f"an override changed {RAGE}" in summary
        assert "types no entry restriction" not in summary
        assert "certified for release" not in summary
    else:
        assert "invalid_selection" in summary and "heavy armor" in summary
    assert _standing(client, sheet) is None
    assert _expended(client, sheet) == before
    assert _rage_audits(client, story) == []


def test_heavy_armor_donned_while_raging_holds_the_rage_as_an_unrecorded_end(
    client: TestClient, gm: GM
) -> None:
    """Donning is the typed early end, distinct from the entry restriction.
    Nothing in the product records that end yet, so once plate is worn the
    standing Rage is refused (``missing_state``), not read as raging."""
    story, sheet = _story(client)
    _delivered(client, gm, story, _begin(sheet), _rage(), _end(sheet))
    rage_id = _standing(client, sheet).instance_id
    with client.app.state.session_factory() as s:
        create_item(
            s,
            real_index(),
            Holder(HolderKind.CHARACTER, UUID(sheet)),
            PLATE,
            now=NOW,
            equipped=True,
        )
        s.commit()
    summary = _failed(client, gm, story, _elapsed(rage_id, 60))
    assert "missing_state" in summary and "plate_armor is worn" in summary
    assert _standing(client, sheet).elapsed_seconds == 0


# ---------------------------------------------------------------------------
# The larger batch on the selected C19: rests, combat benefits, overrides
# ---------------------------------------------------------------------------

HOUR = 3600
HUMAN = "character_origins.human"
SPELL = {"rest_interruption": "casting_spell_other_than_cantrip"}
SLEPT = {"sleep_seconds": 6 * HOUR, "light_activity_seconds": 2 * HOUR}
UNARMORED = BaseArmorClass(
    source=GrantSource(
        record_key="classes.barbarian.unarmored_defense",
        component_key="unarmored_defense",
    )
)


def _rest(
    step: str, segment: str | None = None, seconds: int | None = None, **kw: Any
) -> dict[str, Any]:
    out: dict[str, Any] = {
        "check_label": "Rest",
        "subsystem_tag": "rest",
        "visibility": "shown",
        "operation": "rest",
        "rest_step": step,
        **kw,
    }
    if segment is not None:
        out["attestation"] = {"instance_id": segment}
        if seconds is not None:
            out["attestation"]["elapsed_seconds"] = seconds
    return out


def _audits(client: TestClient, story: str, operation: str) -> list[dict[str, Any]]:
    rows = _rows(
        client,
        "SELECT modifiers_json FROM rpg_roll_audit WHERE story_id = :s"
        " ORDER BY global_sequence",
        s=story,
    )
    return [
        p
        for r in rows
        if (p := json.loads(r.modifiers_json)).get("operation") == operation
    ]


def _save(client: TestClient, sheet: str, **update: Any) -> None:
    """The stored sheet as a prior session left it (its state only; the
    binding and its authority are untouched)."""
    with client.app.state.session_factory() as s:
        stored = store.get_character(s, UUID(sheet))
        assert stored is not None
        store.save_state(
            s,
            "character",
            UUID(sheet),
            stored.state.model_copy(update=update),
            expected_revision=stored.revision,
            expected_binding=stored.binding,
            now=NOW,
        )
        s.commit()


def _human() -> Any:
    """An ordinary, legal Human Barbarian 2 (one Rage already spent), as the
    sheet services build it: it records ``heroic_inspiration`` False."""
    from tests.services.dnd5e_state.test_primal_knowledge_exchange import (
        human_barbarian,
    )

    return human_barbarian()


def _rages(client: TestClient, sheet: str) -> int:
    [counter] = [
        c
        for c in _state(client, sheet).state.usage_counters or ()
        if c.entitlement_key == "rages"
    ]
    return int(counter.maximum)


def _spend_every_rage(client: TestClient, gm: GM, story: str, sheet: str) -> int:
    """Every Rage spent in play, each ended at ten minutes, and the Hit
    Points down to 3 (as a prior fight left them): the maximum."""
    maximum = _rages(client, sheet)
    while _expended(client, sheet) < maximum:
        _delivered(client, gm, story, _begin(sheet), _rage(), _end(sheet))
        _delivered(
            client, gm, story, _elapsed(_standing(client, sheet).instance_id, 600)
        )
    assert _standing(client, sheet) is None
    hp = _state(client, sheet).state.hit_points
    _save(client, sheet, hit_points=hp.model_copy(update={"current": 3}))
    return maximum


def _episode(client: TestClient, sheet: str) -> Any:
    anchors = _state(client, sheet).state.rest_anchors
    return None if anchors is None else anchors.episode


def test_the_published_binding_is_the_selected_c19(client: TestClient) -> None:
    """Every test below runs on the release the selector names, and that
    release is C19: it types the rest interruptions, Rage Damage and Human
    Resourceful the runtime reads. On C18 this fails, by name."""
    from afterworlds.pipeline.rpg.capability import CERTIFIED_RELEASE

    c18 = "9fd11116-626e-53dc-bd57-3c55374e5cb1"
    assert str(CERTIFIED_RELEASE[2]) != c18
    # The tests' own reference index (sheets and fact keys are built from
    # it) is the selected release too, independently of the store.
    reference = real_index().binding
    assert (
        reference.package_uuid,
        reference.release_version,
        reference.mechanical_projection_uuid,
    ) == CERTIFIED_RELEASE
    _, sheet = _story(client)
    binding = _state(client, sheet).binding
    assert binding.mechanical_projection_uuid == CERTIFIED_RELEASE[2]
    with client.app.state.session_factory() as s:
        index = authority_index(s, binding, now=NOW)
    for source in (index, real_index()):
        for record, component, family in (
            ("glossary.long_rest", "interruptions", RestInterruptionFact),
            (RAGE, "rage_damage", AttackDamageBonusFact),
            (HUMAN, None, HeroicInspirationGainFact),
        ):
            assert any(
                isinstance(f.fact, family)
                for c in source.records[record].components
                if component in (None, c.semantic_key)
                for f in c.facts
            ), (record, family.__name__)


def test_a_long_rest_stopped_at_70_then_10_minutes_credits_one_rage_and_inspires(
    client: TestClient, gm: GM
) -> None:
    """The Owner's case on delivered Turns: an ordinary Human Barbarian with
    both Rages spent starts a Long Rest; a spell stops it after 70 minutes
    (a Short Rest's benefits: one Rage back); resumed, a second stops it
    after 10 (nothing more: the hour is fresh since the resumption). The
    stale first interruption, replayed after the resumption and a reload,
    changes nothing. It finishes only after 8 + 2 hours, with every Rage and
    Hit Point back and Resourceful's Heroic Inspiration gained."""
    story, sheet = _story(client, character=_human())
    stored = _state(client, sheet).state
    assert stored.species.record_key == HUMAN
    # Strict for a sheet the services build now: it records the absence, so
    # Resourceful's gain is ``gained`` (a legacy sheet's is tested below).
    assert stored.heroic_inspiration is False
    rages = _spend_every_rage(client, gm, story, sheet)
    maximum = _state(client, sheet).state.hit_points.maximum

    _delivered(client, gm, story, _rest("start", rest="long"))
    first = _rest("interrupt", "rest-1.1", 70 * 60, hit_point_dice="decline", **SPELL)
    _delivered(client, gm, story, first)
    assert _expended(client, sheet) == rages - 1
    _delivered(client, gm, story, _rest("resume", "rest-1.1"))
    assert _episode(client, sheet).segment == "rest-1.2"
    # The stale duplicate: the old segment is named once, so it credits no
    # second use (refused before any effect).
    assert "not the segment" in _failed(client, gm, story, first)
    assert "not the segment" in _failed(client, gm, story, _rest("resume", "rest-1.1"))
    assert _expended(client, sheet) == rages - 1
    _delivered(client, gm, story, _rest("interrupt", "rest-1.2", 10 * 60, **SPELL))
    assert _expended(client, sheet) == rages - 1
    _delivered(client, gm, story, _rest("resume", "rest-1.2"))

    last = 10 * HOUR - 80 * 60

    def finish(seconds: int) -> dict[str, Any]:
        return _rest(
            "finish", "rest-1.3", seconds, rest_options="decline", rest_activity=SLEPT
        )

    assert "needs 36000 seconds rested" in _failed(client, gm, story, finish(last - 1))
    assert _state(client, sheet).state.heroic_inspiration is False
    _delivered(client, gm, story, finish(last))
    after = _state(client, sheet).state
    assert _expended(client, sheet) == 0
    assert after.hit_points.current == maximum
    assert after.heroic_inspiration is True
    assert (after.rest_anchors.episode, after.rest_anchors.last_long_rest_marker) == (
        None,
        "rest-1",
    )
    records = _audits(client, story, "rest")
    credited = [r.get("credited") for r in records if r.get("event")]
    assert credited == [True, False]
    assert records[-1]["heroic_inspiration"] == {
        "by": f"{HUMAN}/resourceful",
        "before": False,
        "after": True,
        "duplicate_lost": False,
    }
    assert "no rest in progress" in _failed(client, gm, story, finish(last))
    assert _state(client, sheet).state == after


@pytest.mark.parametrize(
    "held", [True, None], ids=["already-inspired", "legacy-unrecorded"]
)
def test_initiative_stops_a_long_rest_and_its_rage_comes_back_before_combat_turns(
    client: TestClient, gm: GM, monkeypatch: pytest.MonkeyPatch, held: bool | None
) -> None:
    """Initiative, rolled by the application, stops the Long Rest. The
    GameMaster settles it in the next Turn, before any combat turn: 70
    minutes rested confer a Short Rest's benefits there and then, and the
    character's first combat turn rages on that use. Giving the rest up
    first, or settling it twice, is refused. After the fight it resumes and
    finishes after 8 + 1 hours, the Rage ended by the rest. Already
    inspired, the Human keeps one and Resourceful's duplicate is lost
    unasked. A legacy sheet that recorded nothing fails closed before the
    finish writes anything."""
    story, sheet = _story(client, character=_human())
    rages = _spend_every_rage(client, gm, story, sheet)
    _delivered(client, gm, story, _rest("start", rest="long"))

    creature = _fight(client, gm, monkeypatch, story, sheet)
    assert _episode(client, sheet).stopped_by == "rolling_initiative"

    # What Initiative earned cannot be dropped by giving the rest up.
    assert "outside combat" in _failed(client, gm, story, _rest("abandon", "rest-1.1"))
    settle = _rest("interrupt", "rest-1.1", 70 * 60, hit_point_dice="decline")
    with client.app.state.session_factory() as s:
        assert coordination.read(s, UUID(story)).document.active is None
    _delivered(client, gm, story, settle)  # between Initiative and any turn
    assert _expended(client, sheet) == rages - 1
    [settled] = [r for r in _audits(client, story, "rest") if r.get("event")]
    assert (settled["event"], settled["recorded_by"], settled["credited"]) == (
        "rolling_initiative",
        "application",
        True,
    )
    assert "outside combat" in _failed(client, gm, story, settle)  # once only
    assert _expended(client, sheet) == rages - 1

    _delivered(client, gm, story, _begin(sheet), _rage(), _end(sheet))
    rage_id = _standing(client, sheet).instance_id
    assert _expended(client, sheet) == rages
    _delivered(
        client,
        gm,
        story,
        _edge_roll("begin_turn", creature),
        _edge_roll("end_turn", creature),
        {
            "check_label": "Combat ends",
            "subsystem_tag": "combat",
            "visibility": "shown",
            "operation": "end_encounter",
        },
    )
    _delivered(client, gm, story, _rest("resume", "rest-1.1"))
    _save(client, sheet, heroic_inspiration=held)
    finish = _rest(
        "finish",
        "rest-1.2",
        9 * HOUR - 70 * 60,
        rest_options="decline",
        rest_activity=SLEPT,
    )
    if held is None:
        # A legacy sheet that never recorded it is not ready for its binding:
        # the Turn fails closed before any rest effect, so Resourceful never
        # guesses (the rest's ``unknown`` branch is unreachable on play).
        before = _state(client, sheet).state
        summary = _failed(client, gm, story, finish)
        assert "missing_state" in summary and "heroic_inspiration" in summary
        assert _state(client, sheet).state == before
        assert _standing(client, sheet).instance_id == rage_id
        return
    _delivered(client, gm, story, finish)
    after = _state(client, sheet).state
    assert _standing(client, sheet) is None and _expended(client, sheet) == 0
    assert after.heroic_inspiration is True
    finished = _audits(client, story, "rest")[-1]
    assert finished["rage_ended"] == rage_id
    assert finished["heroic_inspiration"] == {
        "by": f"{HUMAN}/resourceful",
        "before": held,
        "after": True,
        "duplicate_lost": held,
    }
    assert not any("resourceful" in d for d in finished.get("options_declined", ()))


def _goblin_hits(creature: str, sheet: str) -> dict[str, Any]:
    return {
        "check_label": "Scimitar",
        "subsystem_tag": "attack",
        "visibility": "shown",
        "operation": "creature_attack",
        "creature_attack": {
            "attacker": _ref(creature),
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


def _fight(
    client: TestClient, gm: GM, monkeypatch: pytest.MonkeyPatch, story: str, sheet: str
) -> str:
    """An encounter with one Goblin Warrior, the character first: the
    goblin's id."""
    _d20(monkeypatch, 20, 1)
    goblin = _new("Grik")
    refs = [_ref(sheet, "character"), goblin["subject"]]
    _delivered(client, gm, story, _entry("start_encounter", refs, refs, (goblin,)))
    with client.app.state.session_factory() as s:
        encounter = coordination.read(s, UUID(story)).document.encounter
    assert encounter is not None
    assert str(encounter.order[0].subject.subject_id) == sheet
    return str(encounter.order[1].subject.subject_id)


def test_rage_resists_an_ordinary_incoming_slashing_hit(
    client: TestClient, gm: GM, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The player's sheet, through its own route on the selected data: a
    Human Barbarian stored before the base Armor Class choice existed is
    offered both calculations, and with none recorded the goblin's attack
    fails closed before any die. The player records Unarmored Defense
    between Turns (``POST .../rpg/sheet/base-armor-class``, against the
    viewed revision). Then the goblin's Scimitar hits the same Barbarian
    twice with the same dice: unraged it takes the full damage, raging half
    (rounded down), from C19's typed Resistance to Bludgeoning, Piercing and
    Slashing."""
    story, sheet = _story(client, character=_human(), base_armor_class=None)
    view = client.get(f"/api/stories/{story}/rpg/sheet")
    assert view.status_code == 200, view.text
    assert view.json()["base_armor_class_options"] == ["default", "unarmored_defense"]
    assert view.json()["base_armor_class"] is None
    goblin = _fight(client, gm, monkeypatch, story, sheet)

    def hp() -> int:
        return int(_state(client, sheet).state.hit_points.current)

    def goblins_turn() -> tuple[dict[str, Any], ...]:
        return (
            _edge_roll("begin_turn", goblin),
            _goblin_hits(goblin, sheet),
            _edge_roll("end_turn", goblin),
        )

    def hit() -> int:
        before = hp()
        _d20(monkeypatch, 18)  # a hit, not a Critical Hit; every other die 2
        _delivered(client, gm, story, *goblins_turn())
        return before - hp()

    _delivered(client, gm, story, _begin(sheet), _end(sheet))
    thrown = _d20(monkeypatch, 18)
    summary = _failed(client, gm, story, *goblins_turn())
    assert "base_armor_class" in summary, summary
    assert thrown == [] and hp() == _state(client, sheet).state.hit_points.maximum
    between = client.get(f"/api/stories/{story}/rpg/sheet").json()
    chosen = client.post(
        f"/api/stories/{story}/rpg/sheet/base-armor-class",
        json={
            "expected_sheet_revision": between["sheet_revision"],
            "base_armor_class": "unarmored_defense",
        },
    )
    assert chosen.status_code == 200, chosen.text
    assert chosen.json()["base_armor_class"] == "unarmored_defense"
    assert _state(client, sheet).state.base_armor_class == UNARMORED
    full = hit()
    assert full > 1
    _delivered(client, gm, story, _begin(sheet), _rage(), _end(sheet))
    assert _standing(client, sheet) is not None
    assert hit() == full // 2
    assert _standing(client, sheet) is not None  # damage does not end it


@pytest.mark.parametrize(("elect", "extended"), [("extend_rage", True), (KEEP, False)])
def test_the_players_election_decides_whether_a_hidden_attack_extends_rage(
    client: TestClient,
    gm: GM,
    monkeypatch: pytest.MonkeyPatch,
    elect: str,
    extended: bool,
) -> None:
    """The player answers the election on entering Rage, before any target
    or roll is known. On the next turn the same hidden thrown Dagger at the
    goblin extends the Rage only when the player opted in: kept, the Rage
    lapses at the end of that turn; extended, it stands past it. Nothing is
    asked at the attack, and no Bonus Action is spent on it. (A hidden melee
    attack is refused before any die, as its knockout decision would reveal
    the hit, so the proof's hidden attack is a legal thrown one.)"""
    story, sheet = _story(client)
    with client.app.state.session_factory() as s:
        stored = store.get_character(s, UUID(sheet))
        assert stored is not None
        dagger = create_item(
            s,
            authority_index(s, stored.binding, now=NOW),
            Holder(HolderKind.CHARACTER, UUID(sheet)),
            "equipment.weapons.dagger",
            now=NOW,
            equipped=True,
        )
        s.commit()
    goblin = _fight(client, gm, monkeypatch, story, sheet)
    asked = _delivered(
        client, gm, story, _begin(sheet), _rage(), _end(sheet), elect=elect
    )
    assert asked is not None  # asked once, on entry
    _delivered(
        client,
        gm,
        story,
        _edge_roll("begin_turn", goblin),
        _edge_roll("end_turn", goblin),
    )
    dagger_id = str(dagger.item_id)
    attack = {
        "check_label": "Dagger throw",
        "subsystem_tag": "attack",
        "visibility": "hidden",
        "operation": "weapon_attack",
        "weapon_attack": {
            "weapon_item_id": dagger_id,
            "target": _ref(goblin),
            "range": "within_normal_range",
            "cover": "none",
            "attacker_light": "bright",
            "target_light": "bright",
            "thrown": True,
            "hostiles_within_5_feet": [],
            "ability": "strength",
            "hands": {"held": [{"item_id": dagger_id, "hands": 1}], "free_hands": 1},
            "target_is_enemy": True,
        },
    }
    _d20(monkeypatch, 15)
    _delivered(client, gm, story, _begin(sheet), attack, _end(sheet))
    assert _pending(client, story) is None or not _pending(client, story).get(
        "pending_decision"
    )
    assert (_standing(client, sheet) is not None) is extended
    [record] = _audits(client, story, "weapon_attack")
    assert record["rage"]["extended"] is extended
    assert record["rage"]["intent"] == elect


@pytest.mark.parametrize(
    ("override_id", "record", "component", "family", "step"),
    [
        (
            "house-no-rest-interruptions",
            "glossary.long_rest",
            "interruptions",
            RestInterruptionFact,
            "start",
        ),
        (
            "house-no-resourceful",
            HUMAN,
            None,
            HeroicInspirationGainFact,
            "finish",
        ),
    ],
    ids=["long-rest-procedure", "human-resourceful"],
)
def test_a_house_rule_on_a_rest_authority_fails_closed_before_any_write(
    client: TestClient,
    gm: GM,
    override_id: str,
    record: str,
    component: str | None,
    family: type,
    step: str,
) -> None:
    """A house rule disabling a fact the rest reads, activated through the
    rules-authority path before the Human Barbarian's sheet binds. The
    procedure's own fact refuses the rest at its start (the operation's
    certificate). With Resourceful's gain disabled, the finish fails closed
    and is never read as no gain: it is refused as the override it is
    (``incompatible_certification`` on the Human record), not as prose.
    Nothing is written either way."""
    found_component, fact = _fact_key(record, component, family)
    _disable(client, override_id, record, found_component, fact)
    story, sheet = _story(client, character=_human())
    binding = _state(client, sheet).binding
    assert str(binding.override_set_uuid) != EMPTY_OVERRIDE_SET_UUID
    with client.app.state.session_factory() as s:
        assert record in authority_index(s, binding, now=NOW).overridden
    if step == "start":
        summary = _failed(client, gm, story, _rest("start", rest="long"))
        assert "incompatible_certification" in summary
        assert _episode(client, sheet) is None
        return
    _delivered(client, gm, story, _rest("start", rest="long"))
    before = _state(client, sheet).state
    summary = _failed(
        client,
        gm,
        story,
        _rest(
            "finish", "rest-1.1", 8 * HOUR, rest_options="decline", rest_activity=SLEPT
        ),
    )
    assert "incompatible_certification" in summary
    assert f"an override changed {HUMAN}" in summary
    assert "unsupported_capability" not in summary
    assert _state(client, sheet).state == before
    assert _state(client, sheet).state.heroic_inspiration is False
