"""CRD Issue 15d (#231) review: Rage entry guards before any use is spent.

Armor: an equipped item whose armor category the binding does not type (the
published, prose-bound ``magic_items.dwarven_plate`` and
``plate_armor_of_etherealness``; an armor-table record with no typed
formula; a record absent from the binding) refuses entry and the matching
early-end reads, instead of passing as unarmored. Typed non-armor equipment
and a Shield stay as they were.

Concentration: nothing executes Rage's interaction with Concentration yet,
so a character recorded as concentrating is refused entry; another caster's
concentration effect on it, or a spell merely received, is not.
"""

from __future__ import annotations

import dataclasses
from typing import Any
from uuid import uuid4

import pytest

from afterworlds.ingestion.mechanical.representation import (
    ArmorCategory,
    ArmorClassFormulaFact,
)
from afterworlds.models.dnd5e_state import (
    ActiveEffect,
    GrantSource,
    SubjectReference,
    TurnCoordination,
)
from afterworlds.pipeline.rpg import rage
from afterworlds.pipeline.rpg.capability import RefusalKind
from afterworlds.services.dnd5e_state.turn import TurnCharacter
from tests.pipeline.rpg.test_rage import (
    C17_PROJECTION,
    LEATHER,
    PLATE,
    RAGE,
    SCALE,
    _applied,
    _barbarian,
    _coordination,
    _me,
    _rage,
    _rages,
    _refused,
    _resolve,
    _standing,
    _with_facts,
    _with_state,
    c17_index,
    selected_index,
)
from tests.rpg_characters import item


def _worn(record_key: str) -> Any:
    return dataclasses.replace(item(record_key), equipped=True)


DWARVEN = _worn("magic_items.dwarven_plate")
ETHEREAL = _worn("magic_items.plate_armor_of_etherealness")
SHIELD = _worn("equipment.armor.shield")
CLUB = _worn("equipment.weapons.club")
_MAGIC_ARMOR = [
    pytest.param(DWARVEN, id="dwarven"),
    pytest.param(ETHEREAL, id="ethereal"),
]


def _enters(barbarian: TurnCharacter) -> TurnCharacter:
    """*barbarian* after a delivered entry: one use spent, the Rage standing."""
    record = _resolve(barbarian, _rage(), _coordination(barbarian))
    after = _applied(barbarian, record)
    assert _standing(after).elapsed_seconds == 0
    assert _rages(after).expended == _rages(barbarian).expended + 1
    return after


# ---------------------------------------------------------------------------
# Armor
# ---------------------------------------------------------------------------


def test_the_published_magic_armor_records_type_no_armor_category() -> None:
    """The finding's premise on the selected release: both are prose-bound
    magic items, so no formula states their category."""
    index = selected_index()
    for worn in (DWARVEN, ETHEREAL):
        record = index.record(worn.record_key)
        assert record is not None
        assert not [
            f
            for c in record.components
            for f in c.facts
            if isinstance(f.fact, ArmorClassFormulaFact)
        ]


@pytest.mark.parametrize("worn", _MAGIC_ARMOR)
@pytest.mark.parametrize("expended", [0, 3])
def test_entry_in_unverifiable_magic_armor_is_refused_before_a_use(
    worn: Any, expended: int
) -> None:
    """Refused before the counter is read: at 3 of 3 expended the armor, not
    the exhausted counter, is the refusal."""
    refusal = _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY,
        _barbarian(items=(worn,), expended=expended),
        _rage(),
    )
    assert worn.record_key in refusal.detail
    assert "heavy armor" in refusal.detail


@pytest.mark.parametrize("worn", _MAGIC_ARMOR)
@pytest.mark.parametrize("mode", ["extend", "elapsed"])
def test_a_standing_rage_in_unverifiable_armor_is_not_read_as_raging(
    worn: Any, mode: str
) -> None:
    """The early end (donning Heavy armor) cannot be ruled out, so extension
    and time attestation refuse, on the selected recorded release."""
    raging = _barbarian(raging=True, items=(worn,), index=selected_index())
    proposal = _rage("extend") if mode == "extend" else _rage(seconds=60)
    refusal = _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY, raging, proposal, TurnCoordination()
    )
    assert worn.record_key in refusal.detail


def test_a_proved_heavy_armor_is_the_refusal_beside_an_unverifiable_one() -> None:
    for items in ((DWARVEN, PLATE), (PLATE, DWARVEN)):
        refusal = _refused(
            RefusalKind.INVALID_SELECTION, _barbarian(items=items), _rage()
        )
        assert "not entered in heavy armor" in refusal.detail


def test_an_armor_record_absent_from_the_binding_is_refused() -> None:
    refusal = _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY,
        _barbarian(items=(_worn("equipment.armor.mithral_plate"),)),
        _rage(),
    )
    assert "equipment.armor.mithral_plate" in refusal.detail


def _plate_formula() -> ArmorClassFormulaFact:
    found = selected_index().component("equipment.armor.plate_armor", "plate_armor")
    assert found is not None
    [fact] = [f.fact for f in found.facts]
    assert isinstance(fact, ArmorClassFormulaFact)
    return fact


def test_a_typed_heavy_formula_outside_the_armor_table_is_still_heavy() -> None:
    """In-memory variant: the typed formula, not table membership, decides."""
    index = _with_facts({("equipment.weapons.club", "club"): (_plate_formula(),)})
    club = index.component("equipment.weapons.club", "club")
    assert club is not None and [f.fact for f in club.facts] == [_plate_formula()]
    refusal = _refused(
        RefusalKind.INVALID_SELECTION, _barbarian(items=(CLUB,), index=index), _rage()
    )
    assert "not entered in heavy armor" in refusal.detail


def test_any_equipped_magic_item_is_unverifiable_a_known_limit() -> None:
    """Magic items are prose-bound on the selected release, so even a magic
    weapon cannot be proved non-armor: refused, not read as unarmored."""
    refusal = _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY,
        _barbarian(items=(_worn("magic_items.thunderous_greatclub"),)),
        _rage(),
    )
    assert "magic_items.thunderous_greatclub" in refusal.detail


def test_an_override_retyping_plates_category_is_read_as_typed() -> None:
    """Boundary pinned for review, not endorsed: an override retyping plate
    as Medium is the effective view this reader (like ``defense``) reads,
    and ``certify(Operation.RAGE)`` does not cover the armor record, so
    entry spends a use. Owner decision needed."""
    medium = dataclasses.replace(_plate_formula(), category=ArmorCategory.MEDIUM)
    index = dataclasses.replace(
        _with_facts({("equipment.armor.plate_armor", "plate_armor"): (medium,)}),
        overridden=frozenset({"equipment.armor.plate_armor"}),
    )
    _enters(_barbarian(items=(PLATE,), index=index))


def test_an_override_removing_plates_formula_no_longer_passes_as_unarmored() -> None:
    """In-memory variant: plate's typed formula suppressed by an override.
    Before this guard the record was skipped and entry spent a use."""
    index = dataclasses.replace(
        _with_facts({("equipment.armor.plate_armor", "plate_armor"): ()}),
        overridden=frozenset({"equipment.armor.plate_armor"}),
    )
    assert rage.terms(index).entry_refused_in is ArmorCategory.HEAVY
    refusal = _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY,
        _barbarian(items=(PLATE,), index=index),
        _rage(),
    )
    assert "equipment.armor.plate_armor" in refusal.detail


def test_the_pre_c18_certification_refusal_still_comes_first() -> None:
    """The superseded C17 is refused at the release before the armor guard."""
    refusal = _refused(
        RefusalKind.INCOMPATIBLE_CERTIFICATION,
        _barbarian(items=(DWARVEN,), index=c17_index()),
        _rage(),
    )
    assert refusal.detail.endswith(f"projection {C17_PROJECTION}")
    assert DWARVEN.record_key not in refusal.detail


@pytest.mark.parametrize(
    "items",
    [
        pytest.param((CLUB,), id="weapon"),
        pytest.param((SHIELD,), id="shield"),
        pytest.param((LEATHER, SHIELD), id="light+shield"),
        pytest.param((SCALE, SHIELD, CLUB), id="medium+shield+weapon"),
        pytest.param((dataclasses.replace(DWARVEN, equipped=False),), id="carried"),
    ],
)
def test_typed_non_armor_and_lighter_armor_still_enter_and_extend(
    items: tuple[Any, ...],
) -> None:
    after = _enters(_barbarian(items=items))
    record = _resolve(after, _rage("extend"), _coordination(after, instance=3))
    assert rage.active(_applied(after, record)) is not None


# ---------------------------------------------------------------------------
# Concentration
# ---------------------------------------------------------------------------


def _bless(caster: SubjectReference | None, concentration: bool) -> ActiveEffect:
    return ActiveEffect(
        instance_id="bless-1",
        source=GrantSource(record_key="spells.bless"),
        cast_level=1,
        concentration=concentration,
        caster=caster,
    )


def _blessed(caster: str, concentration: bool) -> tuple[TurnCharacter, ActiveEffect]:
    barbarian = _barbarian()
    ref = {
        "self": _me(barbarian),
        "other": SubjectReference(kind="character", subject_id=uuid4()),
        "none": None,
    }[caster]
    bless = _bless(ref, concentration)
    return _with_state(barbarian, active_effects=(bless,)), bless


@pytest.mark.parametrize("caster", ["self", "none"])
@pytest.mark.parametrize("expended", [0, 3])
def test_a_concentrating_character_is_refused_entry_before_a_use(
    caster: str, expended: int
) -> None:
    """Its own concentration (or one no caster proves another's): refused,
    never ended or kept beside a Rage."""
    barbarian, _ = _blessed(caster, concentration=True)
    barbarian = _with_state(
        barbarian,
        usage_counters=tuple(
            (
                c.model_copy(update={"expended": expended})
                if c.entitlement_key == "rages"
                else c
            )
            for c in barbarian.stored.state.usage_counters or ()
        ),
    )
    refusal = _refused(RefusalKind.UNSUPPORTED_CAPABILITY, barbarian, _rage())
    assert "spells.bless" in refusal.detail
    assert "Concentration" in refusal.detail


@pytest.mark.parametrize(
    ("caster", "concentration"),
    [("other", True), ("other", False), ("none", False)],
    ids=["another-casters-concentration", "received", "received-no-caster"],
)
def test_a_spell_another_caster_maintains_does_not_bar_entry(
    caster: str, concentration: bool
) -> None:
    barbarian, bless = _blessed(caster, concentration)
    after = _enters(barbarian)
    assert bless in (after.stored.state.active_effects or ())  # untouched


def test_extending_while_concentrating_is_refused() -> None:
    raging = _barbarian(raging=True)
    raging = _with_state(
        raging,
        active_effects=(
            *(raging.stored.state.active_effects or ()),
            _bless(_me(raging), concentration=True),
        ),
    )
    refusal = _refused(RefusalKind.UNSUPPORTED_CAPABILITY, raging, _rage("extend"))
    assert "Concentration" in refusal.detail
    assert RAGE in {
        e.source.record_key for e in raging.stored.state.active_effects or ()
    }
