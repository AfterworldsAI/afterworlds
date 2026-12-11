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

from afterworlds.ingestion.mechanical.representation import EffectEntryRestrictionFact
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


def _story(client: TestClient, *armor: str) -> tuple[str, str]:
    """An in-play story whose character is a Barbarian 1 on the published
    binding, holding *armor* equipped. (story id, sheet id)."""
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
            legal_character(real_index(), "classes.barbarian", 1),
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


def _delivered(client: TestClient, gm: GM, story: str, *proposals: Any) -> None:
    body = _play(client, gm, story, *proposals)
    assert body["disposition"] == "delivered", body["pipeline_error_summary"]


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
    rows = _rows(
        client,
        "SELECT modifiers_json FROM rpg_roll_audit WHERE story_id = :s"
        " ORDER BY global_sequence",
        s=story,
    )
    return [
        p
        for r in rows
        if (p := json.loads(r.modifiers_json)).get("operation") == "rage"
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
    """The selected C18's typed entry restriction on ``rage/rage``, by key."""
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
    rule = OverrideSpec(
        override_id="house-rage-in-any-armor",
        target=MechanicalTarget(
            kind=MechanicalTargetKind.FACT,
            record_key=RAGE,
            component_key="rage",
            fact_key=_restriction_key(),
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
    counterpart on the selected C18. The sheet is bound after activation, so
    the Turn reads the override-applied authority. Rage's changed template is
    refused as an override before any use is spent or Rage granted: it is
    not read as pre-C18, and plate is not admitted by the removed
    restriction. Without the rule, C18 enters unarmored and refuses plate."""
    if house_rule:
        _activate_house_rule(client)
    story, sheet = _story(client, *armor)
    binding = _state(client, sheet).binding
    with client.app.state.session_factory() as s:
        index = authority_index(s, binding, now=NOW)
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
