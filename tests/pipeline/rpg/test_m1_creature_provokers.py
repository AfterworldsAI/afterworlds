"""CRD Issue 15d (#231 M1): a GameMaster creature's move past a creature
whose spent Reaction the record can't keep (``creature_moves.provokers``).

A Marilith's Reactive (:11143) renews its Reaction on every turn, and a
Hydra's Reactive Heads (:9765) give it extra Reactions for Opportunity
Attacks. Recorded spent, either was silently not a provoker, so the route
went through; now it provokes, and the caller refuses the route as it does
for any provoker (no Opportunity Attack is executed on this route). Spent
in the active turn the Marilith is spent; ordinary creatures, incapacity and
staying in reach are unchanged. Disengage never reaches ``provokers``
(``spatial_turn``: ``spared``).
"""

from __future__ import annotations

from typing import Any
from uuid import uuid4

import pytest

from afterworlds.ingestion.mechanical.representation import ConditionKind
from afterworlds.mapper import fixture
from afterworlds.models.dnd5e_state import (
    InitiativeEntry,
    SubjectReference,
    TurnCoordination,
)
from afterworlds.pipeline.rpg.creature_moves import provokers, reach_left
from afterworlds.services.dnd5e_state import coordination
from afterworlds.services.dnd5e_state.turn import TurnCreature
from tests.pipeline.rpg.test_creature_moves import (
    HERO,
    _away,
    _goblin,
    _state,
    _yard,
)
from tests.pipeline.rpg.test_reactions import GOBLIN_TEMPLATE, _with
from tests.pipeline.rpg.test_weapon_attacks import _creature

MARILITH = "monsters.marilith.marilith"
HYDRA = "monsters.hydra.hydra"
OTHER = SubjectReference(kind="creature", subject_id=uuid4())
#: From G8, beside F8, away east: leaves 5 and 10 ft of F8.
AWAY = ("G8", "H8", "I8", "J8")


def _ref(creature: TurnCreature) -> SubjectReference:
    return SubjectReference(kind="creature", subject_id=creature.subject_id)


def _combat(mover: TurnCreature, reactor: TurnCreature, spent: str | None) -> Any:
    """The mover's turn, the reactor's Reaction taken in it (``this_turn``),
    in OTHER's turn before it (``earlier_turn``), or stored with no turn
    (``unrecorded_turn``)."""
    order = (
        InitiativeEntry(subject=_ref(mover), total=20),
        InitiativeEntry(subject=_ref(reactor), total=10),
        InitiativeEntry(subject=OTHER, total=5),
    )
    doc, _ = coordination.start_encounter(
        TurnCoordination(), order, encounter_id=uuid4()
    )
    if spent in ("earlier_turn", "unrecorded_turn"):
        # Round 1 played to OTHER's turn, where the reactor reacts; then the
        # mover's next turn (the reactor's own turn has not come again).
        for who in (_ref(mover), _ref(reactor)):
            doc, _ = coordination.apply_edge(doc, "begin", who, begun_this_turn=False)
            doc, _ = coordination.apply_edge(doc, "end", who, begun_this_turn=True)
        doc, _ = coordination.apply_edge(doc, "begin", OTHER, begun_this_turn=False)
        doc, _ = coordination.take_reaction(doc, _ref(reactor))
        doc, _ = coordination.apply_edge(doc, "end", OTHER, begun_this_turn=True)
    doc, _ = coordination.apply_edge(doc, "begin", _ref(mover), begun_this_turn=False)
    if spent == "this_turn":
        doc, _ = coordination.take_reaction(doc, _ref(reactor))
    if spent == "unrecorded_turn":
        stored = doc.model_dump(mode="json")
        del stored["encounter"]["reactions_spent"][0]["taken_in_turn"]
        doc = TurnCoordination.model_validate(stored)
    assert (spent is None) is not coordination.reaction_spent(doc, _ref(reactor))
    return doc


def _found(
    reactor: TurnCreature, spent: str | None, route: tuple[str, ...] = AWAY
) -> list[str]:
    mover = _goblin()
    snap, moving, hero = _yard(mover)
    # The reactor stands at F8 on the hero's side, as a creature.
    token = hero.model_copy(
        update={"token_id": "reactor", "ref": f"creature:{reactor.subject_id}"}
    )
    return provokers(
        snap,
        mover=moving,
        travelled=_away(*route),
        document=_combat(mover, reactor, spent),
        reactors=[(token, _ref(reactor), reactor)],
    )


@pytest.mark.parametrize("template", [MARILITH, HYDRA, GOBLIN_TEMPLATE])
def test_an_unspent_creature_provokes_as_before(template: str) -> None:
    assert _found(_creature(template, hp=200), None) == ["reactor"]


@pytest.mark.parametrize("spent", ["earlier_turn", "unrecorded_turn"])
def test_a_marilith_spent_on_another_turn_still_provokes(spent: str) -> None:
    assert _found(_creature(MARILITH, hp=200), spent) == ["reactor"]


def test_a_marilith_spent_in_this_turn_does_not() -> None:
    assert _found(_creature(MARILITH, hp=200), "this_turn") == []


@pytest.mark.parametrize("spent", ["this_turn", "earlier_turn", "unrecorded_turn"])
def test_a_spent_hydra_still_provokes(spent: str) -> None:
    assert _found(_creature(HYDRA, hp=184), spent) == ["reactor"]


@pytest.mark.parametrize("spent", ["this_turn", "earlier_turn", "unrecorded_turn"])
def test_an_ordinary_spent_creature_does_not(spent: str) -> None:
    assert _found(_creature(GOBLIN_TEMPLATE, hp=10), spent) == []


@pytest.mark.parametrize("template", [MARILITH, HYDRA])
def test_prior_incapacity_and_staying_in_reach_still_provoke_nothing(
    template: str,
) -> None:
    down = _with(_creature(template, hp=200), ConditionKind.INCAPACITATED)
    assert _found(down, "earlier_turn") == []
    up = _creature(template, hp=200)
    assert up.stored.state.hit_points is not None
    downed = _state(
        up, hit_points=up.stored.state.hit_points.model_copy(update={"current": 0})
    )
    assert _found(downed, "earlier_turn") == []
    # G8 to G9 stays within 5 feet of F8.
    assert _found(_creature(template, hp=200), "earlier_turn", ("G8", "G9")) == []


def test_with_the_tables_emptied_the_spent_holders_are_silent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Controlled negative: the omission this fixes. Under the selected
    authority (C27) the Marilith's typed allowance alone still provokes; with
    that fact removed too (an authority keeping Reactive in prose) it is
    silent."""
    from afterworlds.ingestion.mechanical.representation import (
        CreatureReactionAllowanceFact,
    )
    from afterworlds.pipeline.rpg import defense, hit_reactions, reactions

    monkeypatch.setattr(hit_reactions, "EVERY_TURN", frozenset())
    monkeypatch.setattr(reactions, "EXTRA_OPPORTUNITY", frozenset())
    assert _found(_creature(MARILITH, hp=200), "earlier_turn") == ["reactor"]
    real = defense.facts_of

    def untyped(index: Any, record: str, component: str | None = None) -> Any:
        found = real(index, record, component)
        return [f for f in found if not isinstance(f, CreatureReactionAllowanceFact)]

    monkeypatch.setattr(defense, "facts_of", untyped)
    assert _found(_creature(MARILITH, hp=200), "earlier_turn") == []
    assert _found(_creature(HYDRA, hp=184), "this_turn") == []


def test_the_sojourner_s_own_reach_is_unchanged() -> None:
    """``reach_left`` shares the check; a character is never a template
    holder, so a spent Sojourner still has nothing to offer."""
    mover = _goblin()
    snap, moving, hero = _yard(mover)
    order = (
        InitiativeEntry(subject=_ref(mover), total=20),
        InitiativeEntry(
            subject=SubjectReference(kind="character", subject_id=HERO.subject_id),
            total=10,
        ),
    )
    doc, _ = coordination.start_encounter(
        TurnCoordination(), order, encounter_id=uuid4()
    )
    doc, _ = coordination.apply_edge(doc, "begin", _ref(mover), begun_this_turn=False)
    me = SubjectReference(kind="character", subject_id=HERO.subject_id)
    reactor = (hero, me, HERO)
    assert reach_left(
        snap, mover=moving, travelled=_away(*AWAY), document=doc, reactor=reactor
    )
    doc, _ = coordination.take_reaction(doc, me)
    assert (
        reach_left(
            snap, mover=moving, travelled=_away(*AWAY), document=doc, reactor=reactor
        )
        is None
    )
    assert hero.token_id == fixture.HERO
