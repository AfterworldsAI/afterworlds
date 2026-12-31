"""#231 M2-DSH-01: what a move's Dash and Disengage take, checked before any
die, for the Sojourner's own move and a companion's.

* Each takes the action (the surged one once Action Surge gave it), or the
  Bonus Action through a lawful grant: C28's Cunning Action. Adrenaline Rush
  is refused by name while its uses and Temporary Hit Points are unspent.
  Step of the Wind's paid half: ``test_m2_step_of_the_wind``.
* The Sojourner's move resolves before adjudication and commits first, so a
  Dash and an attack in one Turn are refused before any die, unless Action
  Surge gave the second action.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest

from afterworlds.models.dnd5e_state import (
    InitiativeEntry,
    SubjectReference,
    TurnCoordination,
)
from afterworlds.pipeline.rpg import economy
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal
from afterworlds.pipeline.rpg.economy import (
    ACTION,
    BONUS_ACTION,
    DASHED,
    SURGE,
    SURGED_ACTION,
    movement_actions,
    movement_grants,
)
from afterworlds.pipeline.rpg.service import _move_paid
from afterworlds.services.dnd5e_state import coordination
from tests.pipeline.rpg.test_companion_moves import (
    _adjudicate,
    _club,
    _combat,
    _yard,
)

HERO = SubjectReference(kind="character", subject_id=uuid4())


def _turn(*used: str) -> TurnCoordination:
    doc, _ = coordination.start_encounter(
        TurnCoordination(),
        (InitiativeEntry(subject=HERO, total=10),),
        encounter_id=uuid4(),
    )
    doc, _ = coordination.apply_edge(doc, "begin", HERO, begun_this_turn=False)
    for key in used:
        doc = coordination.take_use(doc, HERO, key)
    return doc


def _dashed(bonus: bool = False) -> Any:
    return SimpleNamespace(
        movement_spent_ft=30,
        dash=True,
        disengage=False,
        bonus_action=bonus,
        focus_step=False,
        token_id="hero",
        updates=(),
    )


def _rogue(level: int, *, typed: bool) -> Any:
    """C28 records Cunning Action; *typed* False strips it (C27's shape)."""
    from tests.pipeline.rpg.test_grapple import untyped
    from tests.services.dnd5e_state.builders import complete_character, real_index

    index = real_index()
    if not typed:
        index = untyped(("classes.rogue.cunning_action", "cunning_action"))
    state = complete_character(index, "classes.rogue", level)
    return SimpleNamespace(
        subject_id=HERO.subject_id, index=index, stored=SimpleNamespace(state=state)
    )


# -- grants -------------------------------------------------------------------


def test_cunning_action_is_a_lawful_grant() -> None:
    lawful, held = movement_grants(_rogue(2, typed=True))
    assert {"glossary.dash", "glossary.disengage"} <= lawful and held == {}
    uses = movement_actions(HERO, [], True, False, bonus=True, grants=lawful)
    assert [u.key for u in uses] == [BONUS_ACTION, DASHED]


def test_untyped_no_grant_is_typed() -> None:
    assert movement_grants(_rogue(2, typed=False)) == (frozenset(), {})
    with pytest.raises(AdjudicationRefusal, match="Bonus Action"):
        movement_actions(HERO, [], True, False, bonus=True)


def test_adrenaline_rush_is_refused_by_name(monkeypatch: pytest.MonkeyPatch) -> None:
    """Its uses and Temporary Hit Points are unspent: never a free Dash."""
    from afterworlds.pipeline.rpg import everyday

    monkeypatch.setattr(
        everyday,
        "bonus_action_grants",
        lambda *_: {"character_origins.orc": frozenset({"glossary.dash"})},
    )
    lawful, held = movement_grants(_rogue(1, typed=False))
    assert lawful == frozenset() and held == {"glossary.dash": "Adrenaline Rush"}
    with pytest.raises(AdjudicationRefusal, match="Adrenaline Rush"):
        movement_actions(HERO, [], True, False, bonus=True, grants=lawful, held=held)


# -- the Sojourner's own move, before any die ----------------------------------


def test_the_hero_s_dash_takes_the_action_first() -> None:
    sheet = SimpleNamespace(subject_id=HERO.subject_id)
    after = _move_paid(_turn(), sheet, _dashed())  # type: ignore[arg-type]
    assert {ACTION, DASHED} <= set(economy._used(after, HERO))
    with pytest.raises(AdjudicationRefusal, match="already used"):
        _move_paid(_turn(ACTION), sheet, _dashed())  # type: ignore[arg-type]


def test_action_surge_pays_a_dash_after_the_action() -> None:
    sheet = SimpleNamespace(subject_id=HERO.subject_id)
    after = _move_paid(_turn(ACTION, SURGE), sheet, _dashed())  # type: ignore[arg-type]
    assert SURGED_ACTION in economy._used(after, HERO)


def test_a_lawful_bonus_dash_leaves_the_action() -> None:
    after = _move_paid(_turn(ACTION), _rogue(2, typed=True), _dashed(bonus=True))
    assert {BONUS_ACTION, DASHED} <= set(economy._used(after, HERO))


def test_outside_an_encounter_nothing_is_paid() -> None:
    sheet = SimpleNamespace(subject_id=HERO.subject_id)
    assert _move_paid(TurnCoordination(), sheet, _dashed()) == TurnCoordination()  # type: ignore[arg-type]


def test_a_dash_and_an_attack_in_one_turn_are_refused_before_any_die() -> None:
    yard = _yard(hero_at="F8")
    document = _combat(yard, yard.hero, yard.goblin)
    dashed = SimpleNamespace(
        movement_spent_ft=5,
        dash=True,
        disengage=False,
        bonus_action=False,
        focus_step=False,
        token_id="hero",
        updates=(),
    )
    swing = _club(yard.hero, yard.goblin)
    del swing["actor"]  # the Sojourner's own roll names no actor
    with pytest.raises(AdjudicationRefusal, match="already used"):
        _adjudicate(yard, document, [swing], hero_move=dashed)
    # With Action Surge taken, the attack takes the surged action.
    surged = coordination.take_use(document, yard.ref(yard.hero), SURGE)
    result = _adjudicate(yard, surged, [swing], 18, 3, hero_move=dashed)
    [attack] = result.proposals
    # Recorded as the commit replays it, after the move's Dash took the action.
    assert attack.turn_uses[0].key == SURGED_ACTION
