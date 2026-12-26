"""#231 M1: Split's resolution backstop (:func:`.split.after_damage`).

The preflight (:func:`.split.before_damage`) judges a bound. Each
creature-damage route also checks the damage it actually rolled, on the ooze
as the hit found it and before anything is written, so a damage addend the
bound misses refuses instead of Bloodying the ooze silently (the 23 December
residual "Split has no resolution backstop").

Each route is witnessed with its bound bypassed (``split._may_bloody`` made to
answer no, or the whole preflight disabled): the backstop refuses. The paired
controls show it rightly silent (a hit that cannot Bloody, a Reaction spent),
and a controlled negative (the backstop disabled too) shows the wrong answer
it prevents.
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import ConditionKind, DamageType
from afterworlds.models.dnd5e_state import ConditionInstance
from afterworlds.pipeline.rpg import split
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal
from tests.pipeline.rpg.test_creature_attacks import _bite
from tests.pipeline.rpg.test_m1_playability import _reaction_taken
from tests.pipeline.rpg.test_m1_split import (
    CLUB,
    JELLY,
    PUDDING,
    _breath_on,
    _held,
    _ooze,
)
from tests.pipeline.rpg.test_weapon_attacks import (
    _attacker,
    _creature,
    _dice,
    _proposal,
)

BLUDGEONING = DamageType.BLUDGEONING


def _down() -> tuple[ConditionInstance, ...]:
    return (
        ConditionInstance(
            instance_id="split-backstop-down",
            condition=ConditionKind.INCAPACITATED,
            visibility="visible",  # type: ignore[arg-type]
        ),
    )


# ---------------------------------------------------------------------------
# The seam
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("foe", "types", "taken", "spent"),
    [
        (lambda: _ooze(52), (BLUDGEONING,), 26, False),  # 52 -> 26: half
        (lambda: _ooze(52), (DamageType.SLASHING,), 0, False),  # immune, subjected
        (lambda: _ooze(52), (BLUDGEONING, DamageType.LIGHTNING), 0, False),
        (lambda: _ooze(30, temporary=2), (BLUDGEONING,), 6, False),  # 2 absorbed
    ],
)
def test_damage_that_meets_the_trigger_refuses(
    foe: Any, types: tuple[DamageType, ...], taken: int, spent: bool
) -> None:
    with pytest.raises(AdjudicationRefusal) as caught:
        split.after_damage(foe(), types, taken, spent)
    _held(caught.value)


@pytest.mark.parametrize(
    ("foe", "taken", "spent"),
    [
        (lambda: _ooze(52), 25, False),  # 27 left: above half
        (lambda: _ooze(52), 52, True),  # its Reaction spent
        (lambda: _ooze(9), 9, False),  # under 10 Hit Points as the hit found it
        (lambda: _ooze(20), 10, False),  # already Bloodied
        (lambda: _ooze(52, conditions=_down()), 52, False),  # no Reaction
        (lambda: _ooze(30, temporary=5), 8, False),  # 5 absorbed: 27 left
        (lambda: _creature("animals.giant_rat", hp=7), 7, False),  # no Split
    ],
)
def test_damage_split_cannot_answer_is_silent(
    foe: Any, taken: int, spent: bool
) -> None:
    split.after_damage(foe(), (BLUDGEONING,), taken, spent)


# ---------------------------------------------------------------------------
# The routes, with the preflight's bound bypassed
# ---------------------------------------------------------------------------


@pytest.fixture
def unbounded(monkeypatch: pytest.MonkeyPatch) -> None:
    """The preflight's bound bypassed: it never judges a hit able to Bloody."""
    monkeypatch.setattr(split, "_may_bloody", lambda *_: False)


def _club(foe: Any, face: int, spent: bool = False) -> Any:
    attacker = _attacker(CLUB)
    return D20RulesSystemAdapter().resolve_roll(
        _proposal(foe, CLUB),
        attacker,
        None,
        _dice((19,), (face,)),
        gm_cheating=False,
        subjects={("creature", str(foe.subject_id)): foe},
        coordination=_reaction_taken(attacker, foe) if spent else None,
    )


def _taken(record: Any) -> int:
    return int(json.loads(record.modifiers_json)["damage"]["taken"])


def test_the_club_route_without_its_bound_is_held_once_the_damage_bloodies(
    unbounded: None,
) -> None:
    """A 27 of 52 jelly (half is 26): the preflight, bypassed, lets the Club
    through. Any damage that lands Bloodies it; the backstop refuses before
    the record is made. The Club's real bound holds it before any die
    (:func:`test_m1_split.test_a_bounded_club_hit_holds_only_where_it_can_bloody`)."""
    with pytest.raises(AdjudicationRefusal) as caught:
        _club(_ooze(27), 4)
    _held(caught.value)


def test_the_club_route_is_silent_where_the_damage_cannot_bloody(
    unbounded: None,
) -> None:
    """The same bypass at 52 Hit Points, and at 27 with the Reaction spent:
    the hit is delivered as rolled."""
    assert _taken(_club(_ooze(52), 4)) > 0
    assert _taken(_club(_ooze(27), 4, spent=True)) > 0


def test_disabling_the_backstop_too_bloodies_the_jelly_silently(
    unbounded: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Controlled negative: with the backstop also disabled, the 27 of 52
    jelly is Bloodied with no refusal, the wrong answer the backstop
    prevents."""
    monkeypatch.setattr(split, "after_damage", lambda *_: None)
    record = _club(_ooze(27), 4)
    left = [
        json.loads(e.value_json)
        for e in record.sheet_effects
        if e.target == "current_hp"
    ]
    assert left and 2 * left[-1] <= 52


def _rat_bite(foe: Any, face: int) -> Any:
    rat = _creature("animals.giant_rat", hp=7)
    subjects = {("creature", str(c.subject_id)): c for c in (rat, foe)}
    return D20RulesSystemAdapter().resolve_roll(
        _bite(rat, foe), _attacker(), None, _dice((15,), (face,)), False, subjects
    )


def test_the_creature_attack_route_without_its_bound(unbounded: None) -> None:
    """A Giant Rat's Bite (1d4 + 3) on a 33 of 52 jelly: 4 + 3 leaves 26,
    which Bloodies it, so the backstop refuses; 1 + 3 leaves 29 and is
    delivered. (Its real bound, 11, holds 33 before any die.)"""
    with pytest.raises(AdjudicationRefusal) as caught:
        _rat_bite(_ooze(33), 4)
    _held(caught.value)
    record = _rat_bite(_ooze(33), 1)
    assert "current_hp" in {e.target for e in record.sheet_effects}


def test_the_save_effect_route_without_its_preflight(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Lightning Breath on an unhurt pudding with Split's whole preflight
    disabled: Lightning subjects it whatever the amount, so the backstop
    refuses; with the Reaction taken it resolves."""
    monkeypatch.setattr(split, "before_damage", lambda *_: None)
    foe = _ooze(68, 68, PUDDING)
    breath, subjects = _breath_on(foe)
    adapter = D20RulesSystemAdapter()
    with pytest.raises(AdjudicationRefusal) as caught:
        adapter.resolve_roll(
            breath, _attacker(), None, _dice((5,), (6,)), False, subjects
        )
    _held(caught.value)
    wyrmling = next(s for s in subjects.values() if s is not foe)
    record = adapter.resolve_roll(
        breath,
        _attacker(),
        None,
        _dice((5,), (6,)),
        False,
        subjects,
        coordination=_reaction_taken(wyrmling, foe),
    )
    assert record.outcome


def test_the_graze_route_without_its_preflight(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A Greatsword's Graze on a miss is Slashing: with Split's preflight
    disabled the backstop refuses on the graze itself; with the Reaction
    taken the miss grazes and the Immunity takes it all."""
    from tests.pipeline.rpg.test_masteries import GREATSWORD
    from tests.pipeline.rpg.test_masteries import _fighter as _mastery_fighter

    monkeypatch.setattr(split, "before_damage", lambda *_: None)
    fighter = _mastery_fighter("greatsword", items=(GREATSWORD,))
    foe = _ooze(52)
    proposal = _proposal(foe, GREATSWORD, mastery=True)
    adapter = D20RulesSystemAdapter()
    subjects = {("creature", str(foe.subject_id)): foe}
    with pytest.raises(AdjudicationRefusal) as caught:
        adapter.resolve_roll(
            proposal, fighter, None, _dice((2,)), gm_cheating=False, subjects=subjects
        )
    _held(caught.value)
    record = adapter.resolve_roll(
        proposal,
        fighter,
        None,
        _dice((2,)),
        gm_cheating=False,
        subjects=subjects,
        coordination=_reaction_taken(fighter, foe),
    )
    mastery = json.loads(record.modifiers_json)["mastery"]
    assert record.outcome == "failure" and mastery["mastery"] == "graze"
    assert mastery["damage"]["taken"] == 0


def _pair_on(current: int) -> Any:
    """A Fighter's Club then Light extra Dagger on a jelly of 52 maximum, in
    one real Turn (the adjudication service), every d20 15 and every damage
    die 3."""
    from tests.pipeline.rpg.test_m1_split import _light_pair
    from tests.pipeline.rpg.test_masteries import _actor_turn_service

    turn, _ = _light_pair(_ooze(current))
    return _actor_turn_service(*turn)


def _each_taken(result: Any) -> list[int]:
    return [_taken(p) for p in result.proposals]


def test_the_second_hit_is_judged_on_the_damage_the_first_dealt(
    unbounded: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Across operations: with the bound bypassed, a Turn whose first hit
    leaves the jelly above half and whose second takes it to half refuses
    on the second, judged on the Hit Points the first actually left. The
    same Turn with one Hit Point more each way is delivered."""
    from afterworlds.pipeline.rpg.models import PreflightGapError

    with monkeypatch.context() as off:
        off.setattr(split, "after_damage", lambda *_: None)
        club, dagger = _each_taken(_pair_on(52)[0])
    assert club > 0 and dagger > 0
    real, found = split.after_damage, []

    def watched(target: Any, types: Any, taken: int, spent: bool) -> None:
        hp = target.stored.state.hit_points
        found.append(hp.current)
        real(target, types, taken, spent)

    monkeypatch.setattr(split, "after_damage", watched)
    first_leaves_27 = 26 + club + 1
    # A refusal after the Turn's earlier dice is the service's typed gap.
    with pytest.raises(PreflightGapError) as caught:
        _pair_on(first_leaves_27)
    assert isinstance(caught.value.__cause__, AdjudicationRefusal)
    _held(caught.value.__cause__)
    # The first hit passed on its own; the second was judged on what it left.
    assert found == [first_leaves_27, first_leaves_27 - club]
    found.clear()
    # Neither alone nor together: both delivered, as rolled.
    result, _ = _pair_on(26 + club + dagger + 1)
    assert _each_taken(result) == [club, dagger]


def test_the_holders_are_unchanged() -> None:
    """The backstop reads the same holders and terms as the preflight."""
    assert set(split.TERMS) == {JELLY, PUDDING}
    assert dataclasses.is_dataclass(split.TERMS[JELLY])
