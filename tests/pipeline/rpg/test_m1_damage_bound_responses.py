"""CRD Issue 15d (#231) M1, PR #266 P2 family: every drop or death bound
``damage.preflight`` hands a held trait is the damage the target can *take*
after this type's response (``damage._modified``, as Split's and the open
maximum's are), and Dark One's Blessing reads it the same way.

Each route preflights every type it can deal with the whole bound
(``creature_attacks`` ``check``, ``creature_effects``; a weapon or a fall
deals one type), so the largest per-type bound bounds any mix: a Resisted
type's halved bound never lets an unresisted part through. A type chosen at
use doubles (Fiend). Immunity bounds nothing; Vulnerability doubles; an
unknown bound counts as able.

Reachable cases on the selected release (probe: Balor resists Cold; 14
creatures, among them the Awakened Tree, resist Bludgeoning; Rage resists
Bludgeoning, Piercing and Slashing; a Dwarf resists Poison). The Hydra and
the Troll type no response, so their bound cannot narrow (asserted below).
"""

from __future__ import annotations

import dataclasses
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import AbilityScore
from afterworlds.models.dnd5e_state import (
    DamageResponseGrant,
    DamageResponseKind,
    DamageType,
    GrantSource,
    OriginSelection,
)
from afterworlds.pipeline.rpg import damage, fiend, prose_holds
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.grants import ability_score
from afterworlds.services.dnd5e_state.turn import TurnCharacter
from tests.pipeline.rpg.test_ac1_contributor_comparison import _character, _creature
from tests.pipeline.rpg.test_fiend_c24 import _attack, _dice, _resolve, _warlock
from tests.pipeline.rpg.test_fiend_c24 import _creature as _fiend_creature
from tests.pipeline.rpg.test_fiend_c24 import _refused as _fiend_refused
from tests.pipeline.rpg.test_prose_holds import _club_then_bite, _pick
from tests.pipeline.rpg.test_rage import _with_state

_M = "monsters."
ENDURANCE = "relentless_endurance"


def _refuses(call: Any, *words: str) -> AdjudicationRefusal:
    with pytest.raises(AdjudicationRefusal) as caught:
        call()
    for word in words:
        assert word in caught.value.detail, caught.value
    return caught.value


def _hp(subject: Any, current: int) -> Any:
    state = subject.stored.state
    hp = state.hit_points.model_copy(
        update={"current": current, "maximum": max(current, state.hit_points.maximum)}
    )
    return dataclasses.replace(
        subject,
        stored=dataclasses.replace(
            subject.stored, state=state.model_copy(update={"hit_points": hp})
        ),
    )


# -- Orc: Relentless Endurance, one hit and summed over a Turn ------------------


def _raging_orc(current: int) -> TurnCharacter:
    """A raging Orc Barbarian 3 (Rage: Bludgeoning, Piercing and Slashing
    Resistance; no Relentless Rage before 11), not the acting character, so
    its Relentless Endurance cannot be offered and is judged on its Hit
    Points."""
    barbarian = _character({"raging_barbarian": 3})
    orc_ = _with_state(
        barbarian, species=OriginSelection(record_key="character_origins.orc")
    )
    return _hp(orc_, current)  # type: ignore[no-any-return]


def test_the_raging_orc_resists_bludgeoning_not_fire() -> None:
    orc_ = _raging_orc(5)
    assert damage.damage_responses(orc_, DamageType.BLUDGEONING) == (
        DamageResponseKind.RESISTANCE,
    )
    assert damage.damage_responses(orc_, DamageType.FIRE) == ()


@pytest.mark.parametrize(
    ("kind", "most", "held"),
    [
        (DamageType.BLUDGEONING, 9, False),  # 4 taken < 5 (before: raw 9 held)
        (DamageType.BLUDGEONING, 10, True),  # 5 taken drops it
        (DamageType.BLUDGEONING, 11, True),  # 5 (rounded down)
        (DamageType.BLUDGEONING, None, True),  # unknown
        (DamageType.FIRE, 9, True),  # unresisted: a mix's Fire part keeps 9
    ],
)
def test_an_orcs_drop_is_judged_on_what_it_can_take(
    kind: DamageType, most: int | None, held: bool
) -> None:
    def hit() -> None:
        damage.preflight(_raging_orc(5), kind, most=most)

    if held:
        _refuses(hit, ENDURANCE)
    else:
        hit()


@pytest.mark.parametrize(
    ("response", "most", "held"),
    [
        (DamageResponseKind.VULNERABILITY, 2, False),  # 4 < 5
        (DamageResponseKind.VULNERABILITY, 3, True),  # 6
        (DamageResponseKind.IMMUNITY, 100, False),  # 0: no drop
    ],
)
def test_an_orcs_vulnerability_doubles_and_immunity_bounds_nothing(
    monkeypatch: pytest.MonkeyPatch,
    response: DamageResponseKind,
    most: int,
    held: bool,
) -> None:
    """No character source grants these here: the responses ``preflight``
    reads are given directly."""
    monkeypatch.setattr(damage, "damage_responses", lambda *_a, **_k: (response,))

    def hit() -> None:
        damage.preflight(_raging_orc(5), DamageType.FIRE, most=most)

    if held:
        _refuses(hit, ENDURANCE)
    else:
        hit()


@pytest.mark.parametrize(
    ("current", "resisted", "rolls"),
    [(12, True, True), (11, True, False), (12, False, False)],
)
def test_an_orcs_turn_sums_the_bounds_it_can_take(
    monkeypatch: pytest.MonkeyPatch, current: int, resisted: bool, rolls: bool
) -> None:
    """A delivered Turn: a Fighter's Club (most 8; 4 taken Resisted) then a
    wolf's Bite (most 14; 7 taken Resisted). The Turn sums the taken bounds
    and judges the Bite on what the Club can leave: at 12 on 8, so it rolls
    (the raw sum left 4, and held it); at 11 on 7, which the Bite can drop;
    unresisted at 12 on 4. Held before any die either way.

    A non-acting Orc Wizard whose Bludgeoning and Piercing Resistance is
    given here: a raging Orc's second hit in a Turn is held first, because
    the Turn's view adds the Club's possible Unconscious, which ends Rage
    (``rage._still_standing``; a separate, conservative hold)."""
    target = _hp(
        _character({"cls": "classes.wizard", "level": 3, "species": "orc"}), current
    )
    if resisted:
        real = damage.damage_responses

        def responses(subject: Any, kind: DamageType, *a: Any) -> Any:
            if subject.subject_id == target.subject_id and kind in (
                DamageType.BLUDGEONING,
                DamageType.PIERCING,
            ):
                return (DamageResponseKind.RESISTANCE,)
            return real(subject, kind, *a)

        monkeypatch.setattr(damage, "damage_responses", responses)
    if rolls:
        assert _club_then_bite(target).roll.called
        return
    _refuses(lambda: _club_then_bite(target), ENDURANCE)


# -- Gift of the Protectors (Dwarf Warlock, Poison Resistance) --------------------


def _warded(current: int) -> TurnCharacter:
    base = _character({"cls": "classes.warlock", "level": 3, "species": "dwarf"})
    dwarf = _with_state(
        base,
        damage_responses=(
            DamageResponseGrant(
                damage_type=DamageType.POISON,
                response=DamageResponseKind.RESISTANCE,
                source=GrantSource(
                    record_key="character_origins.dwarf",
                    component_key="dwarven_resilience",
                ),
            ),
        ),
    )
    return _hp(_pick(dwarf, prose_holds.GIFT_OF_THE_PROTECTORS), current)  # type: ignore[no-any-return]


@pytest.mark.parametrize(
    ("kind", "most", "held"),
    [
        (DamageType.POISON, 11, False),  # 5 taken < 6 (before: raw 11 held)
        (DamageType.POISON, 12, True),  # 6 drops it
        (DamageType.COLD, 6, True),  # unresisted
        (DamageType.COLD, 5, False),
    ],
)
def test_gift_of_the_protectors_is_judged_on_what_its_holder_can_take(
    kind: DamageType, most: int, held: bool
) -> None:
    warded = _warded(6)
    assert damage.damage_responses(warded, DamageType.POISON) == (
        DamageResponseKind.RESISTANCE,
    )

    def hit() -> None:
        damage.preflight(warded, kind, most=most)

    if held:
        _refuses(hit, prose_holds.GIFT_OF_THE_PROTECTORS)
    else:
        hit()


# -- Death Burst (Balor: Cold Resistance; Magma Mephit: Cold Vulnerability) -------


@pytest.mark.parametrize(
    ("template", "kind", "most", "held"),
    [
        ("balor.balor", "cold", 19, False),  # 9 taken < 10 (before: raw 19 held)
        ("balor.balor", "cold", 20, True),  # 10 kills
        ("balor.balor", "piercing", 10, True),  # unresisted
        ("balor.balor", "fire", 500, False),  # Immunity
        ("mephits.magma_mephit", "cold", 5, True),  # Vulnerability: 10
        ("mephits.magma_mephit", "cold", 4, False),  # 8 < 10
    ],
)
def test_death_burst_is_judged_on_what_its_holder_can_take(
    template: str, kind: str, most: int, held: bool
) -> None:
    holder = _creature({"creature": _M + template, "hp": 10, "max_hp": 10})

    def hit() -> None:
        damage.preflight(holder, DamageType(kind), most=most)

    if held:
        _refuses(hit, "resolves when it dies")
    else:
        hit()


def test_the_hydra_and_the_troll_type_no_response_to_narrow() -> None:
    """Their bound is the raw one on every type (no typed Resistance or
    Vulnerability), so Multiple Heads and Loathsome Limbs keep it."""
    for template in ("hydra.hydra", "troll.troll"):
        held = _creature({"creature": _M + template, "hp": 80})
        assert all(damage.damage_responses(held, t) == () for t in DamageType)


# -- Dark One's Blessing (a Fiend Warlock's Club on a Resistant tree) --------------


def _club_bound(warlock: TurnCharacter) -> int:
    """The Club's most (a Critical Hit's 2d4 plus Strength), as
    ``test_fiend_c24.test_a_targets_vulnerability_counts_toward_the_drop``."""
    assert warlock.index is not None
    strength, _ = ability_score(
        warlock.index, warlock.stored.state, AbilityScore.STRENGTH
    )
    return 8 + max(0, (strength - 10) // 2)


TREE = "monsters.awakened_plants.awakened_tree"


def test_a_resisted_club_that_cannot_drop_needs_no_enemy_fact() -> None:
    """Halved, the Club cannot drop a tree at half its bound plus 1, so the
    enemy fact is not asked (before: the raw bound asked it); at half it
    can, and the fact is asked before any die."""
    warlock = _warlock()
    half = _club_bound(warlock) // 2
    tree = _fiend_creature(half + 1, TREE, maximum=half + 1)
    assert damage.damage_responses(tree, DamageType.BLUDGEONING) == (
        DamageResponseKind.RESISTANCE,
    )
    record, _ = _resolve(_attack(tree, enemy=None), warlock, [tree], _dice((19,), (4,)))
    assert "damage" in record
    low = _fiend_creature(half, TREE, maximum=half)
    refusal = _fiend_refused(_attack(low, enemy=None), warlock, [low])
    assert refusal.kind is RefusalKind.MISSING_STATE
    assert "target_is_enemy" in refusal.detail


def test_the_blessings_bound_takes_the_largest_type_and_doubles_a_chosen_one() -> None:
    """The tree resists Bludgeoning and is Vulnerable to Fire: 10 of
    Bludgeoning is 5, but a mix with Fire may take 20, and a type chosen at
    use is doubled."""
    tree = _fiend_creature(8, TREE, maximum=8)
    assert damage.damage_responses(tree, DamageType.FIRE) == (
        DamageResponseKind.VULNERABILITY,
    )
    assert not fiend._could_drop(tree, 10, [DamageType.BLUDGEONING])
    assert fiend._could_drop(tree, 10, [DamageType.BLUDGEONING, DamageType.FIRE])
    assert fiend._could_drop(tree, 10, [DamageType.BLUDGEONING, None])
    assert fiend._could_drop(tree, None, [DamageType.BLUDGEONING])
    assert fiend._could_drop(tree, 16, [DamageType.BLUDGEONING])  # 8
