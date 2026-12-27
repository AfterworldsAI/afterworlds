"""CRD Issue 15d (#231) M1 AC2, PR #266 P2: the open-maximum death bound is
the damage the target can *take*, after this type's response, as Split's is
(``damage._modified``; ``open_maximum.before_damage``).

The bare Sage Wizard 1 (``test_m1_open_maximum``), made a Dwarf: 7/7, its
background increase unrecorded (the maximum may be 8), Dwarven Resilience's
Poison Resistance. Massive damage kills when the remainder past 0 is at
least the maximum (``playing-the-game.md``:1219); Resistance halves, rounded
down (``rules-glossary.md`` "Resistance").

* 14 Poison can deal at most 7, which leaves 0 past 0: no death on either
  maximum, so it resolves (before: the raw 14 refused it).
* 28 Poison (14 taken) kills on the stored 7 and refuses; 27 (13) does not.
* Mixed types: each type the damage can deal is preflighted with the whole
  bound (``creature_attacks`` ``check``, ``creature_effects``), so the
  Piercing part's unhalved 14 still refuses. Nothing is under-bounded.
* Immunity bounds nothing; Vulnerability doubles; at 0 Hit Points the halved
  bound is judged alone. A recorded increase is the control.
"""

from __future__ import annotations

import pytest

from afterworlds.models.dnd5e_state import (
    DamageResponseGrant,
    DamageResponseKind,
    DamageType,
    Dnd5eCharacterState,
    GrantSource,
    OriginSelection,
)
from afterworlds.pipeline.rpg import damage
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.services.dnd5e_state.turn import TurnCharacter
from tests.pipeline.rpg.test_m1_open_maximum import SAGE, _at, _recorded
from tests.services.dnd5e_state.test_m1_open_increase_sheet import _bare_sage

DWARF = "character_origins.dwarf"
REACHES = "this damage can reach the Hit Point maximum"


def _dwarf(state: Dnd5eCharacterState) -> Dnd5eCharacterState:
    return state.model_copy(
        update={
            "species": OriginSelection(record_key=DWARF),
            "damage_responses": (
                DamageResponseGrant(
                    damage_type=DamageType.POISON,
                    response=DamageResponseKind.RESISTANCE,
                    source=GrantSource(
                        record_key=DWARF, component_key="dwarven_resilience"
                    ),
                ),
            ),
        }
    )


def _target(current: int = 7, recorded: bool = False) -> TurnCharacter:
    return _at(_dwarf(_recorded() if recorded else _bare_sage()), current)


def _hit(target: TurnCharacter, kind: DamageType, most: int | None) -> None:
    damage.preflight(target, kind, most=most)


def _refuses(target: TurnCharacter, kind: DamageType, most: int | None) -> None:
    with pytest.raises(AdjudicationRefusal) as caught:
        _hit(target, kind, most)
    assert caught.value.kind is RefusalKind.MISSING_STATE
    assert SAGE in caught.value.detail and REACHES in caught.value.detail


def test_the_dwarf_resists_poison_through_its_grant() -> None:
    target = _target()
    assert damage.damage_responses(target, DamageType.POISON) == (
        DamageResponseKind.RESISTANCE,
    )
    assert damage.damage_responses(target, DamageType.PIERCING) == ()


@pytest.mark.parametrize(
    ("most", "lethal"),
    [
        (14, False),  # P2: 7 taken, 0 past 0 - before the fix the raw 14 refused
        (15, False),  # 7 taken (rounded down)
        (27, False),  # 13 taken: 6 past 0
        (28, True),  # 14 taken: 7 past 0, death on the stored 7, not on 8
        (29, True),  # 14 taken (rounded down)
        (None, True),  # an unknown bound counts as able
    ],
)
def test_resisted_poison_is_bounded_by_what_can_be_taken(
    most: int | None, lethal: bool
) -> None:
    if lethal:
        _refuses(_target(), DamageType.POISON, most)
    else:
        _hit(_target(), DamageType.POISON, most)


def test_mixed_types_are_not_under_bounded() -> None:
    """Poison and Piercing, 14 at most in all: the callers preflight each
    type with the whole bound. The Poison check alone passes; the Piercing
    one, which no response halves, refuses, so the damage does."""
    target = _target()
    _hit(target, DamageType.POISON, 14)
    _refuses(target, DamageType.PIERCING, 14)
    with pytest.raises(AdjudicationRefusal):
        for kind in (DamageType.POISON, DamageType.PIERCING):  # as the routes do
            _hit(target, kind, 14)


@pytest.mark.parametrize(("most", "lethal"), [(13, False), (14, True)])
def test_at_zero_hit_points_the_halved_bound_is_judged(most: int, lethal: bool) -> None:
    """At 0, damage at least the maximum kills (:1239): 14 Poison is 7."""
    target = _target(current=0)
    if lethal:
        _refuses(target, DamageType.POISON, most)
    else:
        _hit(target, DamageType.POISON, most)


@pytest.mark.parametrize(
    ("response", "most", "lethal"),
    [
        (DamageResponseKind.IMMUNITY, 100, False),
        (DamageResponseKind.VULNERABILITY, 6, False),  # 12: 5 past 0
        (DamageResponseKind.VULNERABILITY, 7, True),  # 14: 7 past 0
    ],
)
def test_immunity_and_vulnerability(
    monkeypatch: pytest.MonkeyPatch,
    response: DamageResponseKind,
    most: int,
    lethal: bool,
) -> None:
    """No character source grants these here, so the responses ``preflight``
    reads are given directly; the arithmetic is ``_modified``'s."""
    monkeypatch.setattr(damage, "damage_responses", lambda *_a, **_k: (response,))
    if lethal:
        _refuses(_target(), DamageType.POISON, most)
    else:
        _hit(_target(), DamageType.POISON, most)


def test_control_a_recorded_increase_is_not_held() -> None:
    _hit(_target(recorded=True), DamageType.POISON, 28)
    _hit(_target(recorded=True), DamageType.PIERCING, 14)
