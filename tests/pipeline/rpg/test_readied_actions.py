"""The Sojourner's character readies an action (issue #211 M2c, ADR-015b
15b-38, 15b-40 and 15b-43): the ``ready`` operation on its own turn, its
selection, what it costs, how it is checked on the map before any die, and
where on a GameMaster creature's route it is set off.
"""

from __future__ import annotations

from typing import Any
from uuid import uuid4

import pytest
from pydantic import ValidationError

from afterworlds.mapper import coords, fixture
from afterworlds.mapper.models import Edge, Feature, Snapshot, Token
from afterworlds.models.dnd5e_state import (
    InitiativeEntry,
    ReadiedAction,
    ReadyResponse,
    ReadyTrigger,
    SubjectReference,
    TurnCoordination,
)
from afterworlds.models.enums import DiceHandling, RollVisibility
from afterworlds.models.rpg import ReadySelection, SubjectRef
from afterworlds.pipeline.rpg import scene, spatial_turn
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.creature_moves import (
    readied_fires,
    readied_range,
    readied_reach,
)
from afterworlds.pipeline.rpg.reactions import entries_into
from afterworlds.pipeline.rpg.spatial_turn import SpatialTurnService
from afterworlds.services.dnd5e_state import coordination
from afterworlds.services.dnd5e_state.turn import TurnCharacter, TurnCreature
from tests.pipeline.rpg.test_adjudication_service import (
    _STORY_ID,
    _TURN_ID,
    _FakeProvider,
    _make_assembled,
    _make_session,
)
from tests.pipeline.rpg.test_opportunity_attacks import _service
from tests.pipeline.rpg.test_reactions import GOBLIN_TEMPLATE
from tests.pipeline.rpg.test_weapon_attacks import (
    CLUB,
    LONGBOW,
    _attacker,
    _creature,
    _dice,
    _wielded,
)

GATE = "gate"


def _ref(subject: TurnCharacter | TurnCreature) -> SubjectReference:
    kind = "creature" if isinstance(subject, TurnCreature) else "character"
    return SubjectReference(kind=kind, subject_id=subject.subject_id)  # type: ignore[arg-type]


def _hero_s_turn(hero: TurnCharacter, goblin: TurnCreature) -> TurnCoordination:
    doc, _ = coordination.start_encounter(
        TurnCoordination(),
        (
            InitiativeEntry(subject=_ref(hero), total=20),
            InitiativeEntry(subject=_ref(goblin), total=10),
        ),
        encounter_id=uuid4(),
    )
    doc, _ = coordination.apply_edge(doc, "begin", _ref(hero), begun_this_turn=False)
    return doc


def _ready(**over: Any) -> dict[str, Any]:
    return {
        "check_label": "Kael readies his club",
        "subsystem_tag": "action",
        "visibility": RollVisibility.SHOWN.value,
        "operation": "ready",
        "ready": {
            "squares": ["C5"],
            "by": None,
            "response": "attack",
            "weapon_item_id": str(CLUB.item_id),
            "door_id": None,
            **over,
        },
    }


def _adjudicate(
    hero: TurnCharacter,
    goblin: TurnCreature,
    proposals: list[dict[str, Any]],
    *,
    document: TurnCoordination | None = None,
    check: Any = None,
) -> Any:
    seen: list[ReadySelection] = []

    def recorded(selection: ReadySelection) -> None:
        seen.append(selection)

    result = _service(document or _hero_s_turn(hero, goblin), [goblin]).adjudicate(
        _make_assembled(),
        _make_session(DiceHandling.AI_ROLLS),
        hero,
        _dice((18,), (3,)),
        provider=_FakeProvider(proposals),
        story_id=_STORY_ID,
        originating_turn_id=_TURN_ID,
        ready_check=recorded if check is None else check,
    )
    return result, seen


def test_readying_an_attack_spends_the_action_and_is_checked_on_the_map() -> None:
    hero, goblin = _attacker(CLUB), _creature(GOBLIN_TEMPLATE, hp=10)
    result, seen = _adjudicate(hero, goblin, [_ready()])
    [record] = result.proposals
    assert record.raw_rolls == ()
    assert record.readied is not None
    assert record.readied.squares == ("C5",)
    assert record.readied.weapon_item_id == CLUB.item_id
    assert [u.key for u in record.turn_uses][0].endswith("action")
    assert seen == [record.readied]


def test_a_ready_for_one_creature_names_one_in_this_story() -> None:
    """Codex round 7: the creature a Ready waits for is read with the
    story's subjects, so one that isn't there is refused before the action
    is spent."""
    hero, goblin = _attacker(CLUB), _creature(GOBLIN_TEMPLATE, hp=10)
    for_goblin = {"kind": "creature", "subject_id": str(goblin.subject_id)}
    result, _ = _adjudicate(hero, goblin, [_ready(by=for_goblin)])
    [record] = result.proposals
    assert record.readied is not None and record.readied.by is not None
    assert record.readied.by.subject_id == goblin.subject_id
    stranger = {"kind": "creature", "subject_id": str(uuid4())}
    with pytest.raises(AdjudicationRefusal) as caught:
        _adjudicate(hero, goblin, [_ready(by=stranger)])
    assert caught.value.kind is RefusalKind.MISSING_STATE


def test_a_ready_with_no_map_read_is_refused() -> None:
    hero, goblin = _attacker(CLUB), _creature(GOBLIN_TEMPLATE, hp=10)
    with pytest.raises(AdjudicationRefusal) as caught:
        _service(_hero_s_turn(hero, goblin), [goblin]).adjudicate(
            _make_assembled(),
            _make_session(DiceHandling.AI_ROLLS),
            hero,
            _dice((18,), (3,)),
            provider=_FakeProvider([_ready()]),
            story_id=_STORY_ID,
            originating_turn_id=_TURN_ID,
        )
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY


def test_the_map_check_refuses_before_any_die() -> None:
    hero, goblin = _attacker(CLUB), _creature(GOBLIN_TEMPLATE, hp=10)

    def refuse(_selection: ReadySelection) -> None:
        raise AdjudicationRefusal(RefusalKind.INVALID_SELECTION, "not on the map")

    with pytest.raises(AdjudicationRefusal, match="not on the map"):
        _adjudicate(hero, goblin, [_ready()], check=refuse)


def test_a_ready_needs_the_character_s_own_turn() -> None:
    hero, goblin = _attacker(CLUB), _creature(GOBLIN_TEMPLATE, hp=10)
    doc = _hero_s_turn(hero, goblin)
    doc, _ = coordination.apply_edge(doc, "end", _ref(hero), begun_this_turn=True)
    doc, _ = coordination.apply_edge(doc, "begin", _ref(goblin), begun_this_turn=False)
    with pytest.raises(AdjudicationRefusal):
        _adjudicate(hero, goblin, [_ready()], document=doc)


def test_a_second_ready_in_one_turn_is_refused() -> None:
    hero, goblin = _attacker(CLUB), _creature(GOBLIN_TEMPLATE, hp=10)
    doc, _ = coordination.ready(
        _hero_s_turn(hero, goblin),
        ReadiedAction(
            reactor=_ref(hero),
            trigger=ReadyTrigger(squares=("D5",)),
            response=ReadyResponse(kind="close_door", door_id=GATE),
        ),
    )
    with pytest.raises(AdjudicationRefusal):
        _adjudicate(hero, goblin, [_ready()], document=doc)


def _arrows(quantity: int) -> Any:
    from tests.pipeline.rpg.test_weapon_attacks import item

    return item("equipment.adventuring_gear.arrows", quantity=quantity)


def test_a_bow_fires_only_with_an_arrow_left() -> None:
    assert readied_fires(_attacker(LONGBOW, _arrows(2)), LONGBOW.item_id)
    assert not readied_fires(_attacker(LONGBOW), LONGBOW.item_id)
    assert not readied_fires(_attacker(LONGBOW, _arrows(0)), LONGBOW.item_id)
    # Sling bullets are no arrows.
    from tests.pipeline.rpg.test_weapon_attacks import item

    bullets = item("equipment.adventuring_gear.bullets_sling", quantity=5)
    assert not readied_fires(_attacker(LONGBOW, bullets), LONGBOW.item_id)
    assert readied_fires(_attacker(CLUB), CLUB.item_id)
    with pytest.raises(LookupError):
        readied_fires(_attacker(CLUB), uuid4())


def test_readying_a_bow_with_no_arrows_is_refused() -> None:
    hero, goblin = _attacker(LONGBOW), _creature(GOBLIN_TEMPLATE, hp=10)
    with pytest.raises(AdjudicationRefusal, match="no ammunition") as caught:
        _adjudicate(hero, goblin, [_ready(weapon_item_id=str(LONGBOW.item_id))])
    assert caught.value.kind is RefusalKind.INVALID_SELECTION


def test_a_readied_weapon_must_be_carried() -> None:
    hero, goblin = _attacker(), _creature(GOBLIN_TEMPLATE, hp=10)
    with pytest.raises(AdjudicationRefusal):
        _adjudicate(hero, goblin, [_ready()])


def test_close_door_is_only_a_ready_s_response() -> None:
    hero, goblin = _attacker(CLUB), _creature(GOBLIN_TEMPLATE, hp=10)
    shut = {
        "check_label": "Shut the gate",
        "subsystem_tag": "interaction",
        "visibility": RollVisibility.SHOWN.value,
        "operation": "close_door",
    }
    with pytest.raises(AdjudicationRefusal):
        _adjudicate(hero, goblin, [shut])


@pytest.mark.parametrize(
    "fields",
    [
        {"response": "attack"},
        {"response": "attack", "door_id": GATE, "weapon_item_id": str(uuid4())},
        {"response": "close_door"},
        {"response": "close_door", "door_id": GATE, "weapon_item_id": str(uuid4())},
    ],
)
def test_a_selection_names_exactly_its_response(fields: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        ReadySelection.model_validate({"squares": ["C5"], **fields})
    with pytest.raises(ValidationError):
        ReadyResponse.model_validate(
            {
                "kind": fields["response"],
                **{k: v for k, v in fields.items() if k != "response"},
            }
        )


def test_a_ready_names_at_least_one_square() -> None:
    with pytest.raises(ValidationError):
        ReadySelection.model_validate(
            {"squares": [], "response": "close_door", "door_id": GATE}
        )


def test_the_gamemaster_scene_lists_a_held_ready() -> None:
    hero, goblin = _attacker(CLUB), _creature(GOBLIN_TEMPLATE, hp=10)
    held = ReadiedAction(
        reactor=_ref(hero),
        trigger=ReadyTrigger(squares=("C5",), by=_ref(goblin)),
        response=ReadyResponse(kind="close_door", door_id=GATE),
    )
    doc, _ = coordination.ready(_hero_s_turn(hero, goblin), held)
    encounter = scene._encounter(doc)  # noqa: SLF001
    assert encounter is not None
    [listed] = encounter["readied"]
    assert listed["trigger"]["squares"] == ["C5"]
    assert listed["response"]["door_id"] == GATE
    plain = scene._encounter(_hero_s_turn(hero, goblin))  # noqa: SLF001
    assert plain is not None and "readied" not in plain


def test_a_melee_weapon_s_reach_and_a_ranged_weapon_s_none() -> None:
    hero = _attacker(CLUB, LONGBOW)
    assert readied_reach(hero, CLUB.item_id) == 5
    assert readied_reach(hero, LONGBOW.item_id) is None
    with pytest.raises(LookupError):
        readied_reach(hero, uuid4())


def test_a_ranged_weapon_s_farthest_reach_is_its_long_range() -> None:
    dart = _wielded("equipment.weapons.dart")
    hero = _attacker(CLUB, LONGBOW, dart)
    assert readied_range(hero, LONGBOW.item_id) == 600
    assert readied_range(hero, dart.item_id) == 60
    assert readied_range(hero, CLUB.item_id) is None
    with pytest.raises(LookupError):
        readied_range(hero, uuid4())


@pytest.mark.parametrize(
    ("farthest", "arrows", "lands"),
    [(20, 2, False), (30, 2, True), (30, 0, False)],
)
def test_a_readied_ranged_attack_lands_only_within_its_long_range(
    monkeypatch: pytest.MonkeyPatch, farthest: int, arrows: int, lands: bool
) -> None:
    """The goblin at G8 is 25 feet from Kael at B5: beyond a 20-foot long
    range it passes the Ready over; within 30 feet it pauses, at no reach
    (a ranged attack, not a melee one), but not with no arrow left."""
    monkeypatch.setattr(spatial_turn, "readied_range", lambda *_: farthest)
    snap = fixture.build(with_hidden=False)
    hero_token, goblin_token = snap.token(fixture.HERO), snap.token(fixture.GOBLIN)
    assert hero_token is not None and goblin_token is not None
    hero = _attacker(LONGBOW, _arrows(arrows))
    ref = _ref(hero)
    held = ReadiedAction(
        reactor=ref,
        trigger=ReadyTrigger(squares=("G8",)),
        response=ReadyResponse(kind="attack", weapon_item_id=LONGBOW.item_id),
    )
    pause = SpatialTurnService._ready_lands(  # noqa: SLF001
        snap,
        goblin_token,
        coords.parse("G8"),
        3,
        set(),
        hero_token,
        ref,
        hero,
        held,
    )
    assert (pause is not None) is lands
    if pause is not None:
        assert pause.reach_ft == 0


@pytest.mark.parametrize(("farthest", "refuses"), [(20, False), (30, True)])
def test_a_readied_attack_that_can_t_land_is_passed_over_before_any_darkness(
    monkeypatch: pytest.MonkeyPatch, farthest: int, refuses: bool
) -> None:
    """Codex round 1 on #226: in a dark yard, a shot beyond the bow's long
    range can't land whatever Kael sees, so the creature's move goes on; one
    within it still turns on whether he sees the goblin there."""
    monkeypatch.setattr(spatial_turn, "readied_range", lambda *_: farthest)
    built = fixture.build(with_hidden=False)
    snap = built.model_copy(
        update={
            "areas": tuple(
                a.model_copy(update={"indoors": True}) if a.area_id == "yard" else a
                for a in built.areas
            )
        }
    )
    hero_token, goblin_token = snap.token(fixture.HERO), snap.token(fixture.GOBLIN)
    assert hero_token is not None and goblin_token is not None
    hero = _attacker(LONGBOW, _arrows(2))
    ref = _ref(hero)
    held = ReadiedAction(
        reactor=ref,
        trigger=ReadyTrigger(squares=("G8",)),
        response=ReadyResponse(kind="attack", weapon_item_id=LONGBOW.item_id),
    )

    def lands() -> Any:
        return SpatialTurnService._ready_lands(  # noqa: SLF001
            snap,
            goblin_token,
            coords.parse("G8"),
            3,
            set(),
            hero_token,
            ref,
            hero,
            held,
        )

    if not refuses:
        assert lands() is None
        return
    with pytest.raises(AdjudicationRefusal) as caught:
        lands()
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY


# -- where the route sets it off ---------------------------------------------


def _token(square: str) -> Token:
    return Token(token_id="g", glyph="g", ref="creature:x", side="hostile").model_copy(
        update={"square": coords.parse(square)}
    )


def test_each_step_that_enters_the_squares_from_outside() -> None:
    travelled = tuple(coords.parse(s) for s in ("E5", "D5", "C5", "C4", "B4"))
    mover = _token("E5")
    assert entries_into(mover, travelled, ("C5", "B4")) == [2, 4]
    assert entries_into(mover, travelled, ("D5", "C5")) == [1]
    assert entries_into(mover, travelled, ("D5", "C4")) == [1, 3]
    # Starting inside sets nothing off until it leaves and comes back.
    assert entries_into(mover, travelled, ("E5",)) == []
    assert entries_into(mover, travelled, ("A1",)) == []
    # A label that isn't a square is no square.
    assert entries_into(mover, travelled, ("not a square", "C5")) == [2]


def _door_scene(state: str) -> tuple[Snapshot, Token]:
    snap = fixture.build(with_hidden=False)
    gate = Feature(
        feature_id=GATE,
        kind="door",
        label="gate",
        edge=Edge(orient="v", col=2, row=4),
        state=state,
        fits="medium",
        blocks_sight="full",
    )
    snap = snap.model_copy(update={"features": (*snap.features, gate)})
    hero = snap.token(fixture.HERO)
    assert hero is not None and coords.label(hero.square) == "B5"  # type: ignore[arg-type]
    return snap, hero


@pytest.mark.parametrize(
    ("state", "opened", "door", "at", "shuts"),
    [
        ("open", set(), GATE, "D5", True),
        # The creature stands in the doorway's far square, not across it.
        ("open", set(), GATE, "C5", True),
        # Closed and not opened on the way: nothing to shut.
        ("closed", set(), GATE, "D5", False),
        ("closed", {GATE}, GATE, "D5", True),
        # The mill door is far from Kael.
        ("open", set(), fixture.MILL_DOOR, "D5", False),
        # No such door; the barrels are no door.
        ("open", set(), "nowhere", "D5", False),
        ("open", set(), "barrels", "D5", False),
    ],
)
def test_whether_kael_can_shut_the_door(
    state: str, opened: set[str], door: str, at: str, shuts: bool
) -> None:
    snap, hero = _door_scene(state)
    assert (
        SpatialTurnService._can_shut(  # noqa: SLF001
            snap, door, hero, _token("E5"), coords.parse(at), opened
        )
        is shuts
    )


def test_a_large_creature_across_the_doorway_can_t_be_shut_out() -> None:
    snap, hero = _door_scene("open")
    ogre = _token("E5").model_copy(update={"footprint": 2})
    # A Large creature at B4 fills B4, C4, B5 and C5: across the gate.
    assert not SpatialTurnService._can_shut(  # noqa: SLF001
        snap, GATE, hero, ogre, coords.parse("B4"), set()
    )


def test_the_ready_s_squares_and_door_are_checked_on_the_map() -> None:
    snap, _ = _door_scene("open")
    scene_turn: Any = type("S", (), {"truth": snap})()
    check = SpatialTurnService.__new__(SpatialTurnService).ready_checker(scene_turn)
    check(ReadySelection(squares=("C5",), response="close_door", door_id=GATE))
    for bad in (
        ReadySelection(squares=("Z99",), response="close_door", door_id=GATE),
        ReadySelection(squares=("C5",), response="close_door", door_id="barrels"),
        ReadySelection(squares=("C5",), response="close_door", door_id="nowhere"),
    ):
        with pytest.raises(AdjudicationRefusal) as caught:
            check(bad)
        assert caught.value.kind is RefusalKind.INVALID_SELECTION


def test_a_selection_s_by_is_a_story_subject() -> None:
    sel = ReadySelection(
        squares=("C5",),
        by=SubjectRef(kind="creature", subject_id=uuid4()),
        response="close_door",
        door_id=GATE,
    )
    assert sel.by is not None
