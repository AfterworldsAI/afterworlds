"""A charge read from the route a creature walked (issue #211 M2c3a,
ADR-015b 15b-46).

The rhinoceros's Gore deals 2d8 more and knocks a Large-or-smaller target
Prone "if it moved 20+ feet straight toward the target immediately before
the hit"; the goat's Ram deals 1d4 instead of 1. In a mapped encounter code
reads that from the squares the creature actually travelled this turn; with
no map the GameMaster states it (OD-15c-1). After a swerve the attack still
lands, without the extra effect, and an attack ends the route, so only the
first attack after a charge has it.
"""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest

from afterworlds.mapper import coords, fixture
from afterworlds.mapper.models import Snapshot
from afterworlds.models.dnd5e_state import (
    InitiativeEntry,
    SubjectReference,
    TurnCoordination,
)
from afterworlds.models.enums import DiceHandling, RollVisibility
from afterworlds.models.rpg import CreatureMoveSelection
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.charges import straight_toward_ft
from afterworlds.pipeline.rpg.creature_moves import CreatureMovePlan
from afterworlds.pipeline.rpg.movement import MoveOutcome
from afterworlds.pipeline.rpg.spatial_turn import SpatialTurnService
from afterworlds.services.dnd5e_state import coordination
from afterworlds.services.dnd5e_state.coordination import EdgeRefused
from afterworlds.services.dnd5e_state.turn import TurnCreature
from tests.pipeline.rpg.test_adjudication_service import (
    _STORY_ID,
    _TURN_ID,
    _FakeProvider,
    _make_assembled,
    _make_session,
)
from tests.pipeline.rpg.test_creature_attacks import (
    _bite,
    _resolve,
    _subjects,
)
from tests.pipeline.rpg.test_opportunity_attacks import _service
from tests.pipeline.rpg.test_weapon_attacks import _attacker, _creature, _dice

HERO = _attacker(size="medium")
RHINO = "animals.rhinoceros"


def _sq(*labels: str) -> tuple[tuple[int, int], ...]:
    return tuple(coords.parse(label) for label in labels)


# --- the geometry --------------------------------------------------------


def test_a_straight_run_at_the_target_counts_every_step() -> None:
    assert straight_toward_ft(_sq("H8", "G8", "F8", "E8", "D8"), 1, _sq("C8")) == 20


def test_only_the_last_straight_stretch_counts_after_a_swerve() -> None:
    """Two steps south, then two west at the target: 10 ft, not 20."""
    route = _sq("F6", "F7", "F8", "E8", "D8")
    assert straight_toward_ft(route, 1, _sq("B8")) == 10


def test_a_diagonal_run_is_straight_too() -> None:
    route = _sq("A1", "B2", "C3", "D4", "E5")
    assert straight_toward_ft(route, 1, _sq("G7")) == 20


def test_a_last_step_away_or_sideways_is_no_charge() -> None:
    assert straight_toward_ft(_sq("D8", "E8"), 1, _sq("C8")) == 0
    # North along the target's column edge: no nearer (grid distance).
    assert straight_toward_ft(_sq("D8", "D7"), 1, _sq("A7")) == 0


def test_no_move_is_no_charge() -> None:
    assert straight_toward_ft((), 1, _sq("C8")) == 0
    assert straight_toward_ft(_sq("D8"), 1, _sq("C8")) == 0


def test_a_large_attacker_is_measured_from_its_nearest_square() -> None:
    """A 2x2 creature's route is its top-left square; it is adjacent once
    any of its squares is. Running west from H8 to E8 at B8: its nearest
    square closes in on each step."""
    assert straight_toward_ft(_sq("H8", "G8", "F8", "E8"), 2, _sq("B8")) == 15
    # Already beside it, a step along its side brings it no nearer.
    assert straight_toward_ft(_sq("C8", "C7"), 2, _sq("B8")) == 0


def test_a_target_with_no_square_refuses() -> None:
    with pytest.raises(ValueError, match="no square"):
        straight_toward_ft(_sq("D8"), 1, ())


# --- with no map: the GameMaster states it --------------------------------


def _gore(rhino: TurnCreature, target: Any, **facts: Any) -> Any:
    return _bite(rhino, target, entry="Gore", target_within_5_feet=True, **facts)


def test_a_stated_charge_adds_the_gore_s_damage_and_knocks_prone() -> None:
    rhino = _creature(RHINO, hp=45)
    dice = _dice((15,), (1, 1))
    record = _resolve(
        _gore(rhino, HERO, moved_straight_toward_target=True),
        HERO,
        _subjects(rhino),
        dice,
    )
    assert dice.calls == ["1d20", "2d8", "2d8"]
    provenance = json.loads(record.modifiers_json)
    assert provenance["damage"][0]["rolled"] == 9  # 2d8 (2) + 5, then 2d8 (2)
    assert provenance["rider"]["conditional_damage"] is True
    assert provenance["rider"]["condition"] == "prone"
    assert "prone" in {e.target for e in record.sheet_effects}


def test_no_charge_still_hits_without_the_extra() -> None:
    rhino = _creature(RHINO, hp=45)
    dice = _dice((15,), (1, 1))
    record = _resolve(
        _gore(rhino, HERO, moved_straight_toward_target=False),
        HERO,
        _subjects(rhino),
        dice,
    )
    assert dice.calls == ["1d20", "2d8"]
    provenance = json.loads(record.modifiers_json)
    assert provenance["damage"][0]["rolled"] == 7
    assert provenance["rider"] == {"result": "not_charged"}
    assert "prone" not in {e.target for e in record.sheet_effects}


def test_a_target_too_large_takes_neither() -> None:
    rhino, huge = _creature(RHINO, hp=45), _attacker(size="huge")
    dice = _dice((15,), (1, 1))
    record = _resolve(
        _gore(rhino, huge, moved_straight_toward_target=True),
        huge,
        _subjects(rhino),
        dice,
    )
    assert dice.calls == ["1d20", "2d8"]
    assert json.loads(record.modifiers_json)["rider"] == {"result": "too_large"}


def test_an_unstated_charge_with_no_map_refuses() -> None:
    from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter

    rhino = _creature(RHINO, hp=45)
    with pytest.raises(AdjudicationRefusal) as caught:
        D20RulesSystemAdapter().require_supported(
            _gore(rhino, HERO), HERO, _subjects(rhino)
        )
    assert caught.value.kind is RefusalKind.MISSING_STATE


def test_the_goat_s_charge_replaces_its_damage() -> None:
    goat = _creature("animals.goat", hp=4)
    for moved, calls, rolled in ((True, ["1d20", "1d4"], 3), (False, ["1d20"], 1)):
        dice = _dice((15,), (3,))
        record = _resolve(
            _bite(
                goat,
                HERO,
                entry="Ram",
                target_within_5_feet=True,
                moved_straight_toward_target=moved,
            ),
            HERO,
            _subjects(goat),
            dice,
        )
        assert dice.calls == calls
        assert json.loads(record.modifiers_json)["damage"][0]["rolled"] == rolled


# --- the route kept on the encounter ---------------------------------------


def _ref(subject: Any) -> SubjectReference:
    kind = "creature" if isinstance(subject, TurnCreature) else "character"
    return SubjectReference(kind=kind, subject_id=subject.subject_id)  # type: ignore[arg-type]


def _combat(first: Any, *others: Any) -> TurnCoordination:
    order = (
        InitiativeEntry(subject=_ref(first), total=20),
        InitiativeEntry(subject=_ref(HERO), total=10),
        *(InitiativeEntry(subject=_ref(o), total=5) for o in others),
    )
    doc, _ = coordination.start_encounter(
        TurnCoordination(), order, encounter_id=uuid4()
    )
    doc, _ = coordination.apply_edge(doc, "begin", _ref(first), begun_this_turn=False)
    return doc


def test_a_move_from_where_the_route_ends_carries_it_on() -> None:
    rhino = _creature(RHINO, hp=45)
    me = _ref(rhino)
    doc, edge = coordination.record_move(_combat(rhino), me, 10, ("H8", "G8", "F8"))
    assert edge.payload is not None
    assert list(edge.payload["squares"]) == ["H8", "G8", "F8"]
    doc, _ = coordination.record_move(doc, me, 5, ("F8", "E8"))
    assert coordination.route_of(doc, me) == ("H8", "G8", "F8", "E8")
    # One that sets out elsewhere (it was moved between) starts a new one.
    doc, _ = coordination.record_move(doc, me, 5, ("A1", "B1"))
    assert coordination.route_of(doc, me) == ("A1", "B1")
    # One with no squares says nothing of where it went.
    doc, _ = coordination.record_move(doc, me, 5)
    assert coordination.route_of(doc, me) == ()


def test_an_attack_ends_the_route_and_replays() -> None:
    """The route is rebuilt from the logged events alone (invariant 11)."""
    rhino = _creature(RHINO, hp=45)
    me = _ref(rhino)
    order = (
        InitiativeEntry(subject=me, total=20),
        InitiativeEntry(subject=_ref(HERO), total=10),
    )
    doc, opened = coordination.start_encounter(
        TurnCoordination(), order, encounter_id=uuid4()
    )
    doc, begun = coordination.apply_edge(doc, "begin", me, begun_this_turn=False)
    doc, moved = coordination.record_move(doc, me, 10, ("H8", "G8", "F8"))
    halfway = coordination.replay([("t1", e) for e in (opened, begun, moved)])
    assert coordination.route_of(halfway, me) == ("H8", "G8", "F8")
    doc, hit = coordination.attacked(doc, me)
    assert hit.kind == "attacked"
    assert coordination.route_of(doc, me) == ()
    assert doc.encounter is not None and doc.encounter.movement_spent_ft == 10
    events = [("t1", e) for e in (opened, begun, moved, hit)]
    assert coordination.replay(events) == doc


def test_only_the_active_combatant_has_a_route_or_attacks() -> None:
    rhino = _creature(RHINO, hp=45)
    doc, _ = coordination.record_move(_combat(rhino), _ref(rhino), 10, ("H8", "G8"))
    assert coordination.route_of(doc, _ref(HERO)) == ()
    with pytest.raises(EdgeRefused):
        coordination.attacked(doc, _ref(HERO))


def test_the_next_turn_starts_with_no_route() -> None:
    rhino = _creature(RHINO, hp=45)
    doc, _ = coordination.record_move(_combat(rhino), _ref(rhino), 10, ("H8", "G8"))
    assert doc.encounter is not None
    assert doc.encounter.advanced().travelled == ()


# --- on the map ---------------------------------------------------------------


class _Walk:
    """A planner that walks each move along the next of *legs*, so the
    route the creature travelled is what the test sets."""

    def __init__(self, *legs: tuple[str, ...]) -> None:
        self.legs = list(legs)
        #: The map each move leaves: the test's own (the target stays put).
        self.after: Any = None

    def __call__(
        self,
        selection: CreatureMoveSelection,
        creature: TurnCreature,
        spent_ft: int,
        document: TurnCoordination,
        before: tuple[CreatureMovePlan, ...],
    ) -> CreatureMovePlan:
        squares = _sq(*self.legs.pop(0))
        feet = 5 * (len(squares) - 1)
        outcome = MoveOutcome(
            token_id=fixture.GOBLIN,
            status="completed",
            route=squares,
            travelled=squares,
            distance_ft=feet,
            movement_spent_ft=feet,
            final_square=squares[-1],
            stopped_by=None,
            refused=None,
            dash=selection.dash,
            disengage=selection.disengage,
            source="gamemaster",
        )
        scene: Any = SimpleNamespace()
        after: Any = SimpleNamespace(truth=self.after)
        return CreatureMovePlan(
            mover=_ref(creature),
            token_id=fixture.GOBLIN,
            scene=scene,
            outcome=outcome,
            after=after,
            seen_from=True,
            seen_to=True,
        )


def _map(rhino: TurnCreature, hero_at: str = "C8") -> Snapshot:
    refs = fixture.FixtureRefs(
        hero_ref=f"character:{HERO.subject_id}",
        goblin_ref=f"creature:{rhino.subject_id}",
    )
    snap = fixture.build(refs, with_hidden=False)
    return snap.model_copy(
        update={
            "tokens": tuple(
                (
                    t.model_copy(update={"square": coords.parse(hero_at)})
                    if t.token_id == fixture.HERO
                    else t
                )
                for t in snap.tokens
            )
        }
    )


def _reader(snap: Snapshot) -> Any:
    spatial = SpatialTurnService(lambda: None, lambda *_: None)  # type: ignore[arg-type,return-value]
    return spatial.charge_reader(SimpleNamespace(truth=snap))  # type: ignore[arg-type]


def _walk(rhino: TurnCreature) -> dict[str, Any]:
    return {
        "check_label": "The rhinoceros charges",
        "subsystem_tag": "movement",
        "visibility": RollVisibility.SHOWN.value,
        "operation": "creature_move",
        "creature_move": {
            "mover": {"kind": "creature", "subject_id": str(rhino.subject_id)},
            "route": ["D8"],
            "dash": False,
            "disengage": False,
            "aware_of": [fixture.HERO],
        },
    }


def _gore_at(rhino: TurnCreature, entry: str = "Gore", **facts: Any) -> dict[str, Any]:
    return {
        "check_label": "The rhinoceros gores",
        "subsystem_tag": "attack",
        "visibility": RollVisibility.SHOWN.value,
        "operation": "creature_attack",
        "creature_attack": {
            "attacker": {"kind": "creature", "subject_id": str(rhino.subject_id)},
            "entry": entry,
            "target": {"kind": "character", "subject_id": str(HERO.subject_id)},
            "range": "within_reach",
            "cover": "none",
            "attacker_light": "bright",
            "target_light": "bright",
            "target_within_5_feet": True,
            **facts,
        },
    }


def _turn(
    rhino: TurnCreature,
    proposals: list[dict[str, Any]],
    planner: Any,
    *,
    document: TurnCoordination | None = None,
    snap: Snapshot | None = None,
) -> Any:
    snap = snap or _map(rhino)
    if isinstance(planner, _Walk) and planner.after is None:
        planner.after = snap
    return _service(document or _combat(rhino), [rhino]).adjudicate(
        _make_assembled(),
        _make_session(DiceHandling.AI_ROLLS),
        HERO,
        _dice((15,), (1, 1)),
        provider=_FakeProvider(proposals),
        story_id=_STORY_ID,
        originating_turn_id=_TURN_ID,
        creature_moves=planner,
        gamemaster_map="[GameMaster map]",
        charge_read=_reader(snap),
    )


def _rider(record: Any) -> Any:
    return json.loads(record.modifiers_json)["rider"]


STRAIGHT = ("H8", "G8", "F8", "E8", "D8")


def test_a_straight_20_ft_charge_on_the_map_gores_with_the_extra() -> None:
    rhino = _creature(RHINO, hp=45)
    result = _turn(rhino, [_walk(rhino), _gore_at(rhino)], _Walk(STRAIGHT))
    _, gore = result.proposals
    assert _rider(gore)["condition"] == "prone"
    assert json.loads(gore.modifiers_json)["damage"][0]["rolled"] == 9
    assert gore.route_spent is not None
    assert gore.route_spent.subject_id == rhino.subject_id


def test_a_swerve_on_the_map_lands_the_gore_without_the_extra() -> None:
    rhino = _creature(RHINO, hp=45)
    # South two squares, then west two at the hero: only 10 ft straight.
    swerve = ("H6", "H7", "H8", "G8", "F8")
    result = _turn(
        rhino, [_walk(rhino), _gore_at(rhino)], _Walk(swerve), snap=_map(rhino, "E8")
    )
    _, gore = result.proposals
    assert _rider(gore) == {"result": "not_charged"}
    assert gore.outcome == "success"


def test_two_legs_in_one_line_make_one_charge() -> None:
    rhino = _creature(RHINO, hp=45)
    legs = _Walk(("H8", "G8", "F8"), ("F8", "E8", "D8"))
    result = _turn(rhino, [_walk(rhino), _walk(rhino), _gore_at(rhino)], legs)
    assert _rider(result.proposals[-1])["condition"] == "prone"


def test_an_attack_after_the_charge_was_spent_has_no_extra() -> None:
    """An attack ends the route (Triceratops-style Multiattack), so a later
    one reads no charge unless the creature runs at the target again."""
    rhino = _creature(RHINO, hp=45)
    me = _ref(rhino)
    document, _ = coordination.record_move(_combat(rhino), me, 20, STRAIGHT)
    document, _ = coordination.attacked(document, me)
    result = _turn(rhino, [_gore_at(rhino)], _Walk(), document=document)
    [gore] = result.proposals
    assert _rider(gore) == {"result": "not_charged"}
    assert gore.route_spent is None


def test_a_later_turn_reads_the_route_the_encounter_kept() -> None:
    """A Gore proposed on a later Turn of the same creature's turn reads the
    route recorded on the encounter."""
    rhino = _creature(RHINO, hp=45)
    me = _ref(rhino)
    document, _ = coordination.record_move(_combat(rhino), me, 20, STRAIGHT)
    result = _turn(rhino, [_gore_at(rhino)], _Walk(), document=document)
    [gore] = result.proposals
    assert _rider(gore)["condition"] == "prone"
    assert gore.route_spent is not None


def test_a_statement_the_map_contradicts_refuses() -> None:
    rhino = _creature(RHINO, hp=45)
    with pytest.raises(AdjudicationRefusal) as caught:
        _turn(
            rhino,
            [_walk(rhino), _gore_at(rhino, moved_straight_toward_target=True)],
            _Walk(("F8", "E8", "D8")),
        )
    assert caught.value.kind is RefusalKind.INVALID_SELECTION
    assert "map decides" in caught.value.detail


def test_a_target_with_no_token_refuses() -> None:
    rhino = _creature(RHINO, hp=45)
    snap = _map(rhino)
    snap = snap.model_copy(
        update={"tokens": tuple(t for t in snap.tokens if t.token_id != fixture.HERO)}
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        _turn(rhino, [_walk(rhino), _gore_at(rhino)], _Walk(STRAIGHT), snap=snap)
    assert caught.value.kind is RefusalKind.MISSING_STATE


def test_a_follow_up_reads_the_charge_the_map_settled() -> None:
    """Codex review on #229: the allosaurus's Bite may follow a Claws hit
    after a 30-ft charge. With the map deciding, neither proposal states the
    charge, and the Bite's check reads the Claws as settled."""
    allosaurus = _creature("animals.allosaurus", hp=51)
    run = ("J8", "I8", "H8", "G8", "F8", "E8", "D8")
    result = _turn(
        allosaurus,
        [
            _walk(allosaurus),
            _gore_at(allosaurus, "Claws"),
            _gore_at(allosaurus, "Bite", follows_up=True),
        ],
        _Walk(run),
    )
    _, claws, bite = result.proposals
    provenance = json.loads(claws.modifiers_json)
    assert provenance["clauses"]["follow_up"] == "may_follow_up"
    assert json.loads(bite.modifiers_json)["entry"] == "Bite"
    # Swerving into the last square leaves no charge, so no Bite follows.
    with pytest.raises(AdjudicationRefusal) as caught:
        _turn(
            allosaurus,
            [
                _walk(allosaurus),
                _gore_at(allosaurus, "Claws"),
                _gore_at(allosaurus, "Bite", follows_up=True),
            ],
            _Walk(("J7", "I7", "H7", "G7", "F7", "E7", "D8")),
        )
    assert caught.value.kind is RefusalKind.INVALID_SELECTION


def test_the_charge_is_read_on_the_map_the_turn_s_moves_left() -> None:
    """Codex review on #229: a Turn may move one creature and then have
    another charge it. The reader measures against where the earlier moves
    left the target, not where the Turn began."""
    rhino = _creature(RHINO, hp=45)
    began = _map(rhino, hero_at="J8")  # east of the run: no charge
    moved = _map(rhino, hero_at="C8")  # west of it, after a move
    read = _reader(began)
    me, at = _ref(rhino), _ref(HERO)
    assert read(me, at, STRAIGHT, ()) == 0
    plan: Any = SimpleNamespace(after=SimpleNamespace(truth=moved))
    assert read(me, at, STRAIGHT, (plan,)) == 20
