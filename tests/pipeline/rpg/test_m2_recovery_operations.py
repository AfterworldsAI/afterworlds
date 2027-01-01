"""The recovery operations — CRD Issue 15d (#231) M2, D4.

``second_wind``, ``lay_on_hands`` and ``healing_item`` as the adapter runs
them (:func:`.recovery.prepare`, :func:`.recovery.resolve`): every refusal
before the first die or question, and the certified record. The rules are
schema 40 facts the selected C28 release types; with them removed in memory
(:func:`.test_m2_recovery.untyped`) each refuses by name before any die.
Delivered Turns:
``tests/pipeline/orchestrator/test_m2_recovery_turns.py``.
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any

import pytest

from afterworlds.models.dnd5e_state import DeathState
from afterworlds.models.enums import RollVisibility
from afterworlds.models.rpg import RollProposal, SubjectRef
from afterworlds.pipeline.rpg import capability, recovery
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from tests.pipeline.rpg.test_m2_recovery import (
    POISONED,
    POTION,
    NoDice,
    Script,
    _current,
    _dying,
    _fighter,
    _hp,
    _paladin,
    untyped,
)
from tests.pipeline.rpg.test_rage import _with_state, selected_index
from tests.pipeline.rpg.test_rest import _barb
from tests.rpg_characters import item


@pytest.fixture(scope="module")
def pending() -> Any:
    """The selected C28 release, which types the recovery rules itself."""
    return selected_index()


def _proposal(operation: str, **fields: Any) -> RollProposal:
    return RollProposal(
        check_label=operation.replace("_", " ").title(),
        subsystem_tag="healing",
        visibility=RollVisibility.SHOWN,
        operation=operation,
        **fields,
    )


def _at(subject: Any) -> SubjectRef:
    return SubjectRef(kind="character", subject_id=subject.subject_id)


def _refused(kind: RefusalKind, call: Any) -> str:
    with pytest.raises(AdjudicationRefusal) as caught:
        call()
    assert caught.value.kind is kind, caught.value
    return str(caught.value)


def test_each_operation_is_registered_and_certified_on_the_selected_release() -> None:
    index = selected_index()
    for op in (
        capability.Operation.SECOND_WIND,
        capability.Operation.LAY_ON_HANDS,
        capability.Operation.HEALING_ITEM,
    ):
        assert capability.MANIFEST[op].status is capability.CapabilityStatus.EXECUTABLE
        assert capability.certify(op, index).fingerprint == (
            capability.MANIFEST[op].fingerprint
        )


def test_without_the_typed_facts_each_refuses_by_name_before_any_die() -> None:
    index = untyped()
    fighter = _fighter(index)
    potion = item(POTION)
    holder = dataclasses.replace(fighter, items=(potion,))
    paladin = _paladin(index)
    for proposal, user, named in (
        (_proposal("second_wind"), fighter, "second_wind"),
        (_proposal("lay_on_hands"), paladin, "lay_on_hands"),
        (
            _proposal("healing_item", healing_item_id=potion.item_id),
            holder,
            "potion_of_healing",
        ),
    ):
        detail = _refused(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            lambda p=proposal, u=user: recovery.prepare(p, u, {}),
        )
        assert named in detail and "under this binding" in detail


def test_the_preflight_draws_nothing_and_the_resolve_is_certified(
    pending: Any,
) -> None:
    fighter = _fighter(pending)
    proposal = _proposal("second_wind")
    recovery.prepare(proposal, fighter, {})  # NoDice is never reached
    effects, provenance, faces = recovery.resolve(
        proposal, fighter, {}, Script([7], [])
    )
    record = json.loads(provenance)
    assert record["operation"] == "second_wind" and faces == (7,)
    assert record["certificate"]["operation"] == "second_wind"
    assert record["target"]["subject_id"] == str(fighter.subject_id)
    assert record["after"] == 3 + 7 + 2 and effects


def test_lay_on_hands_and_a_potion_reach_another_creature(pending: Any) -> None:
    paladin = _paladin(pending)
    ally = _with_state(
        _hp(_barb(index=pending), maximum=40, current=5), conditions=(POISONED,)
    )
    subjects = {("character", str(ally.subject_id)): ally}
    proposal = _proposal("lay_on_hands", subject=_at(ally), recipient_within=True)
    recovery.prepare(proposal, paladin, subjects)
    effects, provenance, _ = recovery.resolve(
        proposal, paladin, subjects, Script([], ["cure_poisoned", "5"])
    )
    record = json.loads(provenance)
    assert record["cured"] == "poisoned" and record["drawn"] == 10
    assert {e.subject_id for e in effects} == {paladin.subject_id, ally.subject_id}
    potion = item(POTION)
    holder = dataclasses.replace(_fighter(pending), items=(potion,))
    dying = _dying(_hp(_barb(index=pending), maximum=40))
    given = _proposal(
        "healing_item",
        healing_item_id=potion.item_id,
        subject=_at(dying),
        recipient_within=True,
    )
    effects, provenance, faces = recovery.resolve(
        given, holder, {("character", str(dying.subject_id)): dying}, Script([1, 2], [])
    )
    assert json.loads(provenance)["administered"] is True and faces == (1, 2)


@pytest.mark.parametrize(
    ("proposal", "detail"),
    [
        (_proposal("second_wind", rest_step="finish"), "names none of: rest_step"),
        (_proposal("healing_item"), "names an item the character holds"),
    ],
)
def test_foreign_or_missing_selections_refuse_before_any_die(
    pending: Any, proposal: RollProposal, detail: str
) -> None:
    fighter = _fighter(pending)
    if proposal.operation == "healing_item":
        found = _refused(
            RefusalKind.INVALID_SELECTION,
            lambda: recovery.used_component(proposal, fighter),
        )
    else:
        found = _refused(
            RefusalKind.INVALID_SELECTION,
            lambda: recovery.prepare(proposal, fighter, {}),
        )
    assert detail in found


def test_second_wind_heals_only_its_user_and_the_dead_regain_nothing(
    pending: Any,
) -> None:
    fighter = _fighter(pending)
    other = _barb(index=pending)
    subjects = {("character", str(other.subject_id)): other}
    assert "heals its user" in _refused(
        RefusalKind.INVALID_SELECTION,
        lambda: recovery.prepare(
            _proposal("second_wind", subject=_at(other)), fighter, subjects
        ),
    )
    dead = _with_state(
        _dying(_hp(other, maximum=40)),
        death_state=DeathState(successes=0, failures=3, stable=False, dead=True),
    )
    potion = item(POTION)
    holder = dataclasses.replace(fighter, items=(potion,))
    given = _proposal(
        "healing_item",
        healing_item_id=potion.item_id,
        subject=_at(dead),
        recipient_within=True,
    )
    assert "dead" in _refused(
        RefusalKind.INVALID_SELECTION,
        lambda: recovery.resolve(
            given, holder, {("character", str(dead.subject_id)): dead}, NoDice()
        ),
    )


KIT = "equipment.adventuring_gear.healers_kit"


def _kit_user(index: Any, charges: int | None, quantity: int = 1) -> Any:
    kit = dataclasses.replace(item(KIT, quantity), charges_remaining=charges)
    return dataclasses.replace(_fighter(index), items=(kit,)), kit


def test_a_healers_kit_stabilizes_the_dying_for_one_recorded_use(
    pending: Any,
) -> None:
    user, kit = _kit_user(pending, 10)
    dying = _dying(_hp(_barb(index=pending), maximum=40))
    subjects = {("character", str(dying.subject_id)): dying}
    use = _proposal("healing_item", healing_item_id=kit.item_id, subject=_at(dying))
    recovery.prepare(use, user, subjects)
    effects, provenance, _ = recovery.resolve(use, user, subjects, Script([2], []))
    record = json.loads(provenance)
    assert record["stabilized"] and (record["uses_before"], record["uses_after"]) == (
        10,
        9,
    )
    [spend] = [e for e in effects if e.target == "item_quantity"]
    assert json.loads(spend.value_json) == {"item_id": str(kit.item_id), "charges": 9}
    [death] = [e for e in effects if e.target == "death_state"]
    assert json.loads(death.value_json)["stable"] is True


@pytest.mark.parametrize(
    ("charges", "quantity", "target", "kind", "detail"),
    [
        (None, 1, "dying", RefusalKind.MISSING_STATE, "records no uses left"),
        (0, 1, "dying", RefusalKind.INVALID_SELECTION, "no uses left"),
        (10, 2, "dying", RefusalKind.UNSUPPORTED_CAPABILITY, "a holding of its own"),
        (10, 1, "standing", RefusalKind.INVALID_SELECTION, "has 0 Hit Points"),
    ],
)
def test_a_healers_kit_refuses_before_any_die(
    pending: Any,
    charges: int | None,
    quantity: int,
    target: str,
    kind: RefusalKind,
    detail: str,
) -> None:
    user, kit = _kit_user(pending, charges, quantity)
    other = _hp(_barb(index=pending), maximum=40, current=9)
    if target == "dying":
        other = _dying(other)
    use = _proposal("healing_item", healing_item_id=kit.item_id, subject=_at(other))
    subjects = {("character", str(other.subject_id)): other}
    assert detail in _refused(kind, lambda: recovery.prepare(use, user, subjects))


def test_without_its_typed_facts_a_healers_kit_is_untyped() -> None:
    index = untyped()
    user, kit = _kit_user(index, 10)
    dying = _dying(_hp(_barb(index=index), maximum=40))
    use = _proposal("healing_item", healing_item_id=kit.item_id, subject=_at(dying))
    detail = _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY,
        lambda: recovery.prepare(
            use, user, {("character", str(dying.subject_id)): dying}
        ),
    )
    assert "healers_kit" in detail


# ---------------------------------------------------------------------------
# Source-defined recipients (#231 M2 D4 review): a touch, 5 feet, Unconscious
# ---------------------------------------------------------------------------


def _ally(index: Any) -> Any:
    return _hp(_barb(index=index), maximum=40, current=5)


@pytest.mark.parametrize("operation", ["lay_on_hands", "healing_item"])
@pytest.mark.parametrize("within", [None, False])
def test_another_recipient_needs_the_gamemasters_distance_statement(
    pending: Any, operation: str, within: bool | None
) -> None:
    ally = _ally(pending)
    subjects = {("character", str(ally.subject_id)): ally}
    potion = item(POTION)
    user = (
        _paladin(pending)
        if operation == "lay_on_hands"
        else dataclasses.replace(_fighter(pending), items=(potion,))
    )
    extra = {} if operation == "lay_on_hands" else {"healing_item_id": potion.item_id}
    use = _proposal(operation, subject=_at(ally), recipient_within=within, **extra)
    detail = _refused(
        RefusalKind.INVALID_SELECTION,
        lambda: recovery.resolve(use, user, subjects, NoDice()),
    )
    assert f"{operation} reaches another creature within 5 feet" in detail


def test_the_user_itself_takes_no_distance_statement(pending: Any) -> None:
    paladin = _paladin(pending)
    detail = _refused(
        RefusalKind.INVALID_SELECTION,
        lambda: recovery.prepare(
            _proposal("lay_on_hands", recipient_within=True), paladin, {}
        ),
    )
    assert "only for lay_on_hands on another creature" in detail


def test_a_healers_kit_needs_an_unconscious_record_never_inferred(
    pending: Any,
) -> None:
    """0 Hit Points and dying, but no Unconscious condition recorded or
    implied: the kit refuses; nothing is invented for it."""
    user, kit = _kit_user(pending, 10)
    bare = _with_state(
        _hp(_barb(index=pending), maximum=40, current=0),
        conditions=(),
        death_state=DeathState(successes=0, failures=1, stable=False, dead=False),
    )
    use = _proposal("healing_item", healing_item_id=kit.item_id, subject=_at(bare))
    assert "an Unconscious creature" in _refused(
        RefusalKind.INVALID_SELECTION,
        lambda: recovery.prepare(
            use, user, {("character", str(bare.subject_id)): bare}
        ),
    )


def test_a_healers_kit_records_at_most_its_typed_uses(pending: Any) -> None:
    user, kit = _kit_user(pending, 11)
    dying = _dying(_hp(_barb(index=pending), maximum=40))
    use = _proposal("healing_item", healing_item_id=kit.item_id, subject=_at(dying))
    assert "outside the 0 to 10" in _refused(
        RefusalKind.MISSING_STATE,
        lambda: recovery.prepare(
            use, user, {("character", str(dying.subject_id)): dying}
        ),
    )


def test_fast_hands_lets_a_thief_use_the_kit_as_a_bonus_action(pending: Any) -> None:
    from afterworlds.ingestion.mechanical.representation import (
        ActionCost,
        BonusActionGrantFact,
    )
    from tests.pipeline.rpg.c28_selected import as_candidate, without
    from tests.rpg_characters import srd_character
    from tests.services.dnd5e_state.builders import legal_character

    index = pending
    assert as_candidate(index, *recovery.FAST_HANDS, BonusActionGrantFact)
    # Without the typed grant, Fast Hands lets nothing through.
    assert not recovery.fast_hands(
        without(index, *recovery.FAST_HANDS, BonusActionGrantFact),
        srd_character(
            legal_character(index, "classes.rogue", 3, subclass="classes.rogue.thief")
        ),
    )
    kit = dataclasses.replace(item(KIT), charges_remaining=10)
    state = legal_character(index, "classes.rogue", 3, subclass="classes.rogue.thief")
    thief = srd_character(state, items=(kit,), index=index)
    as_bonus = _proposal(
        "healing_item", healing_item_id=kit.item_id, utilize_as="bonus_action"
    )
    assert recovery.utilize_cost(as_bonus, thief) is ActionCost.BONUS_ACTION
    assert recovery.utilize_cost(
        as_bonus.model_copy(update={"utilize_as": None}), thief
    ) is (ActionCost.ACTION)
    fighter, _ = _kit_user(index, 10)
    assert "Fast Hands" in _refused(
        RefusalKind.INVALID_SELECTION,
        lambda: recovery.utilize_cost(as_bonus, fighter),
    )
    # A potion is never a Utilize action.
    potion = item(POTION)
    drinker = dataclasses.replace(fighter, items=(potion,))
    assert "Healer's Kit" in _refused(
        RefusalKind.INVALID_SELECTION,
        lambda: recovery.prepare(
            _proposal(
                "healing_item", healing_item_id=potion.item_id, utilize_as="action"
            ),
            drinker,
            {},
        ),
    )


@pytest.mark.parametrize(
    ("operation", "far", "refused"),
    [
        ("healing_item", 2, True),  # 10 feet: beyond a potion's 5
        ("healing_item", 1, False),  # 5 feet
        ("lay_on_hands", 2, True),  # beyond a 5-foot reach
        ("lay_on_hands", 1, False),
    ],
)
def test_the_map_refuses_a_contradicted_distance_before_any_die(
    pending: Any, operation: str, far: int, refused: bool
) -> None:
    from tests.pipeline.rpg.test_m1_protection_reach import _placement, _snap, _token

    ally = _ally(pending)
    potion = item(POTION)
    user = (
        _paladin(pending)
        if operation == "lay_on_hands"
        else dataclasses.replace(_fighter(pending), items=(potion,))
    )
    extra = {} if operation == "lay_on_hands" else {"healing_item_id": potion.item_id}
    use = _proposal(operation, subject=_at(ally), recipient_within=True, **extra)
    placement = _placement(_snap(_token(user, (0, 0)), _token(ally, (far, 0))))
    if not refused:
        recovery.check_map(use, user, [ally], placement)
        return
    assert "the scene's map places the recipient 10 feet away" in _refused(
        RefusalKind.INVALID_SELECTION,
        lambda: recovery.check_map(use, user, [ally], placement),
    )
    # Unplaced or coarse: the GameMaster's statement stands.
    recovery.check_map(use, user, [ally], _placement(_snap(_token(user, (0, 0)))))


def test_the_adapter_dispatches_and_labels_them(pending: Any) -> None:
    adapter = D20RulesSystemAdapter()
    fighter = _fighter(pending)
    proposal = _proposal("second_wind")
    adapter.require_supported(proposal, fighter, {}, None)
    record = adapter.resolve_roll(
        proposal, fighter, None, Script([4], []), False, subjects={}  # type: ignore[arg-type]
    )
    assert record.raw_rolls == () and json.loads(record.modifiers_json)["faces"] == [4]
    from afterworlds.pipeline.rpg.adapter import public_label

    assert public_label(record) == "Second Wind"
    after = record.sheet_effects
    assert any(e.target == "usage_counter" for e in after)
    assert _current(fighter) == 3
