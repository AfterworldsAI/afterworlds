"""A GameMaster creature's move on the map (issue #211 M2b3c1, ADR-015b
Group 18).

The creature is priced from its stat block and state; its route is checked
for the Opportunity Attacks it would draw before any die, and the move spends
its turn's movement (and Dash or Disengage its action). The Owner's call of
2026-12-01: a creature knows its terrain, but not where the party's members
are unless the GameMaster says it perceived them.

**Stand-in Speed.** The accepted Rules Package types no creature's Speed yet
(no stat block's Speed line is a ``CreatureSpeedFact``), so every creature
move is refused in play until it does. These tests add a stand-in walking
Speed to the template's facts (``stand_in_speed``) and one test pins the
refusal without it.
"""

from __future__ import annotations

import dataclasses
import json
from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest

from afterworlds.ingestion.mechanical.representation import (
    CreatureSpeedFact,
    MovementMode,
)
from afterworlds.mapper import coords, fixture
from afterworlds.mapper.models import Snapshot, Token
from afterworlds.models.dnd5e_state import (
    ActiveEffect,
    GrantSource,
    InitiativeEntry,
    SubjectReference,
    TurnCoordination,
)
from afterworlds.models.enums import DiceHandling, RollVisibility
from afterworlds.models.rpg import CreatureMoveSelection, SubjectRef
from afterworlds.pipeline.rpg import creature_moves
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.creature_moves import (
    CreatureMovePlan,
    price_creature,
    provokers,
    reaches_of,
    waypoints,
)
from afterworlds.pipeline.rpg.economy import move_benefits
from afterworlds.pipeline.rpg.movement import EFFECT_HELD, MoveOutcome
from afterworlds.pipeline.rpg.spatial_turn import _creature_knows
from afterworlds.services.dnd5e_state import coordination
from afterworlds.services.dnd5e_state.turn import TurnCreature
from tests.pipeline.rpg.test_adjudication_service import (
    _STORY_ID,
    _TURN_ID,
    _FakeProvider,
    _make_assembled,
    _make_session,
)
from tests.pipeline.rpg.test_opportunity_attacks import _service
from tests.pipeline.rpg.test_reactions import GOBLIN_TEMPLATE, WYVERN
from tests.pipeline.rpg.test_weapon_attacks import _attacker, _creature, _dice

HERO = _attacker()

_REAL_FACTS = creature_moves._template_facts  # noqa: SLF001


def _with_walk(creature: TurnCreature) -> list[object]:
    return [*_REAL_FACTS(creature), CreatureSpeedFact(MovementMode.WALK, 30)]


@pytest.fixture()
def stand_in_speed(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """A stand-in 30-ft walking Speed on every template (see the module
    docstring): the Rules Package update that types the real ones is
    separate."""
    monkeypatch.setattr(creature_moves, "_template_facts", _with_walk)
    yield


def _goblin(hp: int = 10) -> TurnCreature:
    return _creature(GOBLIN_TEMPLATE, hp=hp)


def _state(creature: TurnCreature, **changes: Any) -> TurnCreature:
    state = creature.stored.state.model_copy(update=changes)
    return dataclasses.replace(
        creature, stored=dataclasses.replace(creature.stored, state=state)
    )


def _refusal(kind: RefusalKind, call: Any, *args: Any, **kw: Any) -> str:
    with pytest.raises(AdjudicationRefusal) as caught:
        call(*args, **kw)
    assert caught.value.kind is kind, caught.value
    return caught.value.detail


# -- pricing -------------------------------------------------------------------


def test_the_rules_package_types_no_creature_speed_so_a_move_is_refused() -> None:
    """The gap this PR surfaces: without a typed Speed the move is refused,
    never guessed."""
    detail = _refusal(RefusalKind.UNSUPPORTED_CAPABILITY, price_creature, _goblin())
    assert "no walking Speed" in detail


@pytest.mark.usefixtures("stand_in_speed")
def test_a_creature_is_priced_from_its_stat_block() -> None:
    profile, _ = price_creature(_goblin())
    assert profile.walk_ft == 30
    assert profile.strength == 8  # the Goblin Warrior prints Str 8
    assert profile.size == "small"
    assert profile.swim_ft == profile.climb_ft == 0
    assert profile.held is None


def test_only_the_true_form_s_speeds_are_priced(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A werebear-like stat block: Speed 30 ft., and 40 ft. and Climb 30 ft.
    in bear form, with a GameMaster's choice of Climb or Fly 20 ft. The form
    and choice speeds are not priced, because no current form or choice is
    recorded."""

    def facts(creature: TurnCreature) -> list[object]:
        return [
            *_REAL_FACTS(creature),
            CreatureSpeedFact(MovementMode.WALK, 30),
            CreatureSpeedFact(MovementMode.WALK, 40, form="bear"),
            CreatureSpeedFact(MovementMode.CLIMB, 30, form="bear"),
            CreatureSpeedFact(MovementMode.CLIMB, 20, gamemaster_choice=True),
            CreatureSpeedFact(MovementMode.FLY, 20, gamemaster_choice=True),
            CreatureSpeedFact(MovementMode.SWIM, 40, variant="toad"),
            CreatureSpeedFact(MovementMode.FLY, 60, minimum_spell_level=4),
        ]

    monkeypatch.setattr(creature_moves, "_template_facts", facts)
    profile, _ = price_creature(_goblin())
    assert profile.walk_ft == 30
    assert profile.climb_ft == profile.swim_ft == 0


@pytest.mark.usefixtures("stand_in_speed")
def test_a_recorded_speed_is_refused_not_guessed() -> None:
    goblin = _state(_goblin(), speeds=())
    detail = _refusal(RefusalKind.UNSUPPORTED_CAPABILITY, price_creature, goblin)
    assert "records its own Speeds" in detail


@pytest.mark.usefixtures("stand_in_speed")
def test_a_creature_at_zero_hit_points_does_not_move() -> None:
    _refusal(RefusalKind.INVALID_SELECTION, price_creature, _goblin(hp=0))


@pytest.mark.usefixtures("stand_in_speed")
def test_an_effect_that_may_change_speed_holds_the_move() -> None:
    haste = ActiveEffect(
        instance_id="haste",
        source=GrantSource(record_key="spells.haste"),
        concentration=True,
    )
    profile, _ = price_creature(_state(_goblin(), active_effects=(haste,)))
    assert profile.held == EFFECT_HELD


# -- waypoints -----------------------------------------------------------------


def _selection(*route: str, **over: Any) -> CreatureMoveSelection:
    return CreatureMoveSelection(
        mover=SubjectRef(kind="creature", subject_id=uuid4()),
        route=route,
        **over,
    )


def test_the_creature_s_own_square_may_lead_the_route() -> None:
    start = coords.parse("G8")
    assert waypoints(_selection("G8", "E8"), start) == (coords.parse("E8"),)
    assert waypoints(_selection("E8", "E6"), start) == (
        coords.parse("E8"),
        coords.parse("E6"),
    )


def test_a_route_that_goes_nowhere_or_names_no_square_is_refused() -> None:
    start = coords.parse("G8")
    _refusal(RefusalKind.INVALID_SELECTION, waypoints, _selection("G8"), start)
    _refusal(RefusalKind.INVALID_SELECTION, waypoints, _selection("8G"), start)


# -- reach and provocation -----------------------------------------------------


def test_reach_comes_from_the_attacks_a_creature_could_make() -> None:
    assert reaches_of(_goblin()) == (5,)
    assert reaches_of(_creature(WYVERN, hp=100)) == (5, 10)
    assert reaches_of(HERO) == (5,)  # an Unarmed Strike


def _ref(subject: Any) -> SubjectReference:
    kind = "creature" if isinstance(subject, TurnCreature) else "character"
    return SubjectReference(kind=kind, subject_id=subject.subject_id)  # type: ignore[arg-type]


def _combat(goblin: TurnCreature, *others: Any) -> TurnCoordination:
    """Combat with the goblin's turn begun."""
    order = (
        InitiativeEntry(subject=_ref(goblin), total=20),
        InitiativeEntry(subject=_ref(HERO), total=10),
        *(InitiativeEntry(subject=_ref(o), total=5) for o in others),
    )
    doc, _ = coordination.start_encounter(
        TurnCoordination(), order, encounter_id=uuid4()
    )
    doc, _ = coordination.apply_edge(doc, "begin", _ref(goblin), begun_this_turn=False)
    return doc


def _yard(goblin: TurnCreature) -> tuple[Snapshot, Token, Token]:
    """The mill yard with the hero at F8, beside the goblin at G8."""
    refs = fixture.FixtureRefs(
        hero_ref=f"character:{HERO.subject_id}",
        goblin_ref=f"creature:{goblin.subject_id}",
    )
    snap = fixture.build(refs, with_hidden=False)
    hero = snap.token(fixture.HERO)
    assert hero is not None
    hero = hero.model_copy(update={"square": coords.parse("F8")})
    snap = snap.model_copy(
        update={
            "tokens": tuple(
                hero if t.token_id == fixture.HERO else t for t in snap.tokens
            )
        }
    )
    mover = snap.token(fixture.GOBLIN)
    assert mover is not None
    return snap, mover, hero


def _away(*labels: str) -> tuple[Any, ...]:
    return tuple(coords.parse(label) for label in labels)


def test_leaving_the_hero_s_reach_provokes_and_staying_in_it_does_not() -> None:
    goblin = _goblin()
    snap, mover, hero = _yard(goblin)
    document = _combat(goblin)
    reactors = [(hero, _ref(HERO), HERO)]
    found = provokers(
        snap,
        mover=mover,
        travelled=_away("G8", "H8", "H9"),
        document=document,
        reactors=reactors,
    )
    assert found == [fixture.HERO]
    # G8 to G9 stays within 5 feet of F8.
    assert (
        provokers(
            snap,
            mover=mover,
            travelled=_away("G8", "G9"),
            document=document,
            reactors=reactors,
        )
        == []
    )


def test_leaving_a_shorter_reach_provokes_inside_a_longer_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """15b-42: leaving any eligible attack's reach provokes, not only the
    longest. G8 to H8 stays within 10 feet of the hero at F8 but leaves 5."""
    goblin = _goblin()
    snap, mover, hero = _yard(goblin)
    reactors = [(hero, _ref(HERO), HERO)]
    kwargs: dict[str, Any] = {
        "mover": mover,
        "travelled": _away("G8", "H8"),
        "document": _combat(goblin),
        "reactors": reactors,
    }
    monkeypatch.setattr(creature_moves, "reaches_of", lambda _s: (10,))
    assert provokers(snap, **kwargs) == []
    monkeypatch.setattr(creature_moves, "reaches_of", lambda _s: (5, 10))
    assert provokers(snap, **kwargs) == [fixture.HERO]


def test_a_spent_reaction_or_a_downed_or_absent_reactor_provokes_nothing() -> None:
    goblin = _goblin()
    snap, mover, hero = _yard(goblin)
    away = _away("G8", "H8", "H9")
    document = _combat(goblin)
    spent, _ = coordination.take_reaction(document, _ref(HERO))
    downed = _state(
        HERO,  # type: ignore[arg-type]
        hit_points=HERO.stored.state.hit_points.model_copy(  # type: ignore[union-attr]
            update={"current": 0}
        ),
    )
    for doc, subject in ((spent, HERO), (document, downed)):
        assert (
            provokers(
                snap,
                mover=mover,
                travelled=away,
                document=doc,
                reactors=[(hero, _ref(HERO), subject)],
            )
            == []
        )
    # Not in the Initiative order: no Reaction in this encounter.
    stranger = _creature(GOBLIN_TEMPLATE, hp=7)
    outsider = hero.model_copy(
        update={"token_id": "outsider", "ref": f"creature:{stranger.subject_id}"}
    )
    assert (
        provokers(
            snap,
            mover=mover,
            travelled=away,
            document=document,
            reactors=[(outsider, _ref(stranger), stranger)],
        )
        == []
    )


# -- what a creature knows (Owner, 2026-12-01) --------------------------------


def test_a_creature_knows_only_the_party_members_it_perceived() -> None:
    snap = fixture.build()
    second = Token(
        token_id="scout", glyph="S", ref="character:scout", side="party", square=(3, 3)
    )
    snap = snap.model_copy(update={"tokens": (*snap.tokens, second)})
    known = _creature_knows(snap, ("scout",))
    ids = {t.token_id for t in known.tokens}
    assert "scout" in ids and fixture.HERO not in ids
    # Its own side and the terrain stay whole, hidden ones included.
    assert {fixture.GOBLIN, fixture.LURKER} <= ids
    assert known.pits == snap.pits
    assert _creature_knows(snap, ()).token(fixture.HERO) is None


def test_aware_of_must_name_party_tokens() -> None:
    snap = fixture.build()
    _refusal(RefusalKind.INVALID_SELECTION, _creature_knows, snap, (fixture.GOBLIN,))


# -- through the adjudication pass --------------------------------------------


def _move(goblin: TurnCreature, **over: Any) -> dict[str, Any]:
    selection = {
        "mover": {"kind": "creature", "subject_id": str(goblin.subject_id)},
        "route": ["E8"],
        "dash": False,
        "disengage": False,
        "aware_of": [],
        **over,
    }
    return {
        "check_label": "The goblin moves",
        "subsystem_tag": "movement",
        "visibility": RollVisibility.SHOWN.value,
        "operation": "creature_move",
        "creature_move": selection,
    }


class _Planner:
    """A planner that walks *feet* per move without a map: the pass's own
    contract (spend, records, refusals) is what these tests read."""

    def __init__(
        self, feet: int = 10, *, seen: bool = True, stopped: bool = False
    ) -> None:
        self.feet, self.seen, self.stopped = feet, seen, stopped
        self.calls: list[tuple[int, int]] = []

    def __call__(
        self,
        selection: CreatureMoveSelection,
        creature: TurnCreature,
        spent_ft: int,
        document: TurnCoordination,
        before: tuple[CreatureMovePlan, ...],
    ) -> CreatureMovePlan:
        self.calls.append((spent_ft, len(before)))
        squares = _away("G8", "F8", "E8")
        outcome = MoveOutcome(
            token_id=fixture.GOBLIN,
            status="stopped" if self.stopped else "completed",
            route=squares,
            travelled=squares,
            distance_ft=self.feet,
            movement_spent_ft=self.feet,
            final_square=squares[-1],
            stopped_by="creature:hero" if self.stopped else None,
            refused=None,
            dash=selection.dash,
            disengage=selection.disengage,
            source="gamemaster",
        )
        scene: Any = SimpleNamespace()
        return CreatureMovePlan(
            mover=_ref(creature),
            token_id=fixture.GOBLIN,
            scene=scene,
            outcome=outcome,
            after=scene,
            seen_from=self.seen,
            seen_to=self.seen,
        )


class _Seeing(_Planner):
    """A :class:`_Planner` noting the Dash and Disengage each leg walks with."""

    def __init__(self) -> None:
        super().__init__()
        self.seen: list[tuple[bool, bool]] = []

    def __call__(
        self,
        selection: CreatureMoveSelection,
        creature: TurnCreature,
        spent_ft: int,
        document: TurnCoordination,
        before: tuple[CreatureMovePlan, ...],
    ) -> CreatureMovePlan:
        self.seen.append(move_benefits(document, _ref(creature)))
        return super().__call__(selection, creature, spent_ft, document, before)


def _adjudicate(
    goblin: TurnCreature,
    proposals: list[dict[str, Any]],
    planner: Any,
    *,
    document: TurnCoordination | None = None,
    handling: DiceHandling = DiceHandling.AI_ROLLS,
    triggers: tuple[Any, ...] = (),
) -> Any:
    return _service(document or _combat(goblin), [goblin]).adjudicate(
        _make_assembled(),
        _make_session(handling),
        HERO,
        _dice((18,), (3,)),
        provider=_FakeProvider(proposals),
        story_id=_STORY_ID,
        originating_turn_id=_TURN_ID,
        triggers=triggers,
        creature_moves=planner,
        gamemaster_map="[GameMaster map]",
    )


def test_a_move_is_recorded_with_no_die_and_spends_its_turn_s_movement() -> None:
    goblin = _goblin()
    planner = _Planner(10)
    result = _adjudicate(goblin, [_move(goblin)], planner)
    assert planner.calls == [(0, 0)]
    [record] = result.proposals
    assert record.raw_rolls == () and record.expression == ""
    assert record.creature_move is not None
    assert record.creature_move.travelled == ("G8", "F8", "E8")
    assert record.creature_move.movement_spent_ft == 10
    assert record.creature_move.aware_of == ()
    assert record.turn_uses == ()
    assert record.visibility is RollVisibility.SHOWN
    [plan] = result.creature_moves
    assert plan.token_id == fixture.GOBLIN


def test_the_creature_s_knowledge_is_kept_with_its_move() -> None:
    """15b-51: the party tokens the GameMaster said it perceived are what
    its route was judged on, so the record keeps them."""
    goblin = _goblin()
    result = _adjudicate(
        goblin, [_move(goblin, aware_of=[fixture.HERO, fixture.HERO])], _Planner()
    )
    [record] = result.proposals
    assert record.creature_move.aware_of == (fixture.HERO,)
    assert json.loads(record.modifiers_json)["aware_of"] == [fixture.HERO]


def test_a_move_the_party_never_sees_is_recorded_hidden() -> None:
    goblin = _goblin()
    result = _adjudicate(goblin, [_move(goblin)], _Planner(seen=False))
    [record] = result.proposals
    assert record.visibility is RollVisibility.HIDDEN
    assert record.source == "hidden"


def test_dash_and_disengage_each_take_the_creature_s_action() -> None:
    goblin = _goblin()
    result = _adjudicate(goblin, [_move(goblin, dash=True)], _Planner())
    [record] = result.proposals
    assert [u.key for u in record.turn_uses] == [
        "glossary.action/action",
        "glossary.dash/dash",
    ]
    assert record.turn_uses[0].by.subject_id == goblin.subject_id
    with pytest.raises(AdjudicationRefusal):
        _adjudicate(goblin, [_move(goblin, dash=True, disengage=True)], _Planner())


def test_a_dash_or_disengage_lasts_the_rest_of_the_creature_s_turn() -> None:
    """Each is "for the (rest of the) current turn": a later leg walks with
    it, whether it names it again or not, and takes no second action."""
    goblin = _goblin()
    for flag in ("dash", "disengage"):
        planner = _Seeing()
        result = _adjudicate(
            goblin,
            [
                _move(goblin, **{flag: True}),
                _move(goblin),
                _move(goblin, **{flag: True}),
            ],
            planner,
        )
        first, *later = result.proposals
        assert len(first.turn_uses) == 2
        assert all(r.turn_uses == () for r in later)
        assert planner.seen == [(flag == "dash", flag == "disengage")] * 3


def test_a_later_move_walks_on_from_the_earlier_one() -> None:
    """A creature may break up its movement (move, attack, move): each move
    is planned on the map the one before it leaves, with what it spent."""
    goblin = _goblin()
    planner = _Planner(10)
    result = _adjudicate(goblin, [_move(goblin), _move(goblin)], planner)
    assert planner.calls == [(0, 0), (10, 1)]
    assert [r.creature_move.movement_spent_ft for r in result.proposals] == [10, 10]


def test_a_move_that_stopped_short_leaves_later_spatial_facts_stale() -> None:
    """A creature that ran into a party member it didn't know of stands
    short of where the GameMaster meant it to: an attack stating where it is
    needs a later Turn."""
    goblin = _goblin()
    attack = {
        "check_label": "The goblin slashes",
        "subsystem_tag": "attack",
        "visibility": RollVisibility.SHOWN.value,
        "operation": "creature_attack",
        "creature_attack": {
            "attacker": {"kind": "creature", "subject_id": str(goblin.subject_id)},
            "entry": "Scimitar",
            "target": {"kind": "character", "subject_id": str(HERO.subject_id)},
            "range": "within_reach",
            "cover": "none",
            "attacker_light": "bright",
            "target_light": "bright",
        },
    }
    with pytest.raises(AdjudicationRefusal) as caught:
        _adjudicate(goblin, [_move(goblin), attack], _Planner(stopped=True))
    assert caught.value.kind is RefusalKind.INVALID_SELECTION
    assert "later turn" in caught.value.detail


def _opening(subject: Any) -> dict[str, Any]:
    return {
        "check_label": "The goblin's turn",
        "subsystem_tag": "turn",
        "visibility": RollVisibility.SHOWN.value,
        "operation": "begin_turn",
        "subject": {"kind": "creature", "subject_id": str(subject.subject_id)},
    }


def test_a_creature_may_begin_its_turn_and_move_in_one_adjudication() -> None:
    """Opening a turn with no death save leaves the creature as the Turn
    read it, and its move is priced on the new turn's movement."""
    goblin = _goblin()
    ended = _combat(goblin)
    ended, _ = coordination.record_move(ended, _ref(goblin), 30)
    for kind, who in (("end", goblin), ("begin", HERO), ("end", HERO)):
        ended, _ = coordination.apply_edge(
            ended, kind, _ref(who), begun_this_turn=False
        )
    planner = _Planner(10)
    result = _adjudicate(
        goblin, [_opening(goblin), _move(goblin)], planner, document=ended
    )
    assert planner.calls == [(0, 0)]
    begun, moved = result.proposals
    assert begun.turn_edge is not None and begun.turn_edge.kind == "begin"
    assert moved.creature_move is not None
    assert moved.creature_move.movement_spent_ft == 10


def test_a_move_without_a_map_or_off_its_turn_is_refused() -> None:
    goblin = _goblin()
    with pytest.raises(AdjudicationRefusal) as caught:
        _adjudicate(goblin, [_move(goblin)], None)
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    hero_first, _ = coordination.start_encounter(
        TurnCoordination(),
        (
            InitiativeEntry(subject=_ref(HERO), total=20),
            InitiativeEntry(subject=_ref(goblin), total=10),
        ),
        encounter_id=uuid4(),
    )
    hero_first, _ = coordination.apply_edge(
        hero_first, "begin", _ref(HERO), begun_this_turn=False
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        _adjudicate(goblin, [_move(goblin)], _Planner(), document=hero_first)
    assert caught.value.kind is RefusalKind.INVALID_SELECTION


def test_a_move_shares_its_turn_only_with_the_creature_s_own_operations() -> None:
    goblin = _goblin()
    stabilize = {
        "check_label": "First aid",
        "subsystem_tag": "help",
        "visibility": RollVisibility.SHOWN.value,
        "operation": "stabilize",
        "subject": {"kind": "creature", "subject_id": str(goblin.subject_id)},
    }
    with pytest.raises(AdjudicationRefusal) as caught:
        _adjudicate(goblin, [_move(goblin), stabilize], _Planner())
    assert caught.value.kind in (
        RefusalKind.UNSUPPORTED_CAPABILITY,
        RefusalKind.INVALID_SELECTION,
    )


def test_a_move_in_a_turn_whose_own_move_triggers_attacks_is_refused() -> None:
    goblin = _goblin()
    trigger: Any = SimpleNamespace(trigger_id="t1", reactor=_ref(goblin))
    with pytest.raises(AdjudicationRefusal) as caught:
        _adjudicate(goblin, [_move(goblin)], _Planner(), triggers=(trigger,))
    assert caught.value.kind in (
        RefusalKind.UNSUPPORTED_CAPABILITY,
        RefusalKind.INVALID_SELECTION,
    )
