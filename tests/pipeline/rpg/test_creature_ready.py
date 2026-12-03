"""A GameMaster creature readies one of its attacks (issue #211 M2c, ADR-015b
15b-38 and 15b-43): the ``ready`` operation with a creature ``holder`` on
its own turn, what it costs, and where on the Sojourner's move it is set
off, as each square is entered and before an Opportunity Attack there.
"""

from __future__ import annotations

from typing import Any
from uuid import uuid4

import pytest
from pydantic import ValidationError

from afterworlds.mapper import fixture
from afterworlds.mapper.models import Snapshot, Square
from afterworlds.models.dnd5e_state import (
    InitiativeEntry,
    ReadiedAction,
    ReadyResponse,
    ReadyTrigger,
    SubjectReference,
    TurnCoordination,
)
from afterworlds.models.enums import DiceHandling, RollVisibility
from afterworlds.models.rpg import ReadySelection
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.creature_attacks import _attack_fact
from afterworlds.pipeline.rpg.reactions import (
    in_order,
    opportunity_triggers,
    readied_bands,
    readied_entry,
    ready_trigger_id,
    ready_triggers,
)
from afterworlds.pipeline.rpg.spatial_turn import happened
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
from tests.pipeline.rpg.test_weapon_attacks import CLUB, _attacker, _creature, _dice

#: The hero's walk from B5 that never comes within the goblin's reach at G8:
#: C6, D7 (15 ft from the goblin) and E8 (10 ft).
WALK: tuple[Square, ...] = ((1, 4), (2, 5), (3, 6), (4, 7))
#: Up beside the goblin at F8, then away from it to E9.
PAST: tuple[Square, ...] = ((3, 6), (4, 7), (5, 7), (4, 8))


def _ref(subject: TurnCharacter | TurnCreature) -> SubjectReference:
    kind = "creature" if isinstance(subject, TurnCreature) else "character"
    return SubjectReference(kind=kind, subject_id=subject.subject_id)  # type: ignore[arg-type]


def _goblin_s_turn(hero: TurnCharacter, goblin: TurnCreature) -> TurnCoordination:
    """The goblin goes first, and its turn has begun."""
    doc, _ = coordination.start_encounter(
        TurnCoordination(),
        (
            InitiativeEntry(subject=_ref(goblin), total=20),
            InitiativeEntry(subject=_ref(hero), total=10),
        ),
        encounter_id=uuid4(),
    )
    doc, _ = coordination.apply_edge(doc, "begin", _ref(goblin), begun_this_turn=False)
    return doc


def _held(
    hero: TurnCharacter,
    goblin: TurnCreature,
    squares: tuple[str, ...],
    entry: str = "Shortbow",
    by: SubjectReference | None = None,
) -> TurnCoordination:
    """The goblin readied *entry* on its turn, which has ended."""
    doc, _ = coordination.ready(
        _goblin_s_turn(hero, goblin),
        ReadiedAction(
            reactor=_ref(goblin),
            trigger=ReadyTrigger(squares=squares, by=by),
            response=ReadyResponse(kind="attack", entry=entry),
        ),
    )
    doc, _ = coordination.apply_edge(doc, "end", _ref(goblin), begun_this_turn=True)
    doc, _ = coordination.apply_edge(doc, "begin", _ref(hero), begun_this_turn=False)
    return doc


def _yard(hero: TurnCharacter, goblin: TurnCreature, *, dark: bool = False) -> Snapshot:
    snap = fixture.build(
        fixture.FixtureRefs(
            hero_ref=f"character:{hero.subject_id}",
            goblin_ref=f"creature:{goblin.subject_id}",
        ),
        with_hidden=False,
    )
    if not dark:
        return snap
    areas = tuple(
        a.model_copy(update={"indoors": True}) if a.area_id == "yard" else a
        for a in snap.areas
    )
    return snap.model_copy(update={"areas": areas})


def _triggers(
    hero: TurnCharacter,
    goblin: TurnCreature,
    document: TurnCoordination,
    travelled: tuple[Square, ...] = WALK,
    *,
    dark: bool = False,
) -> tuple[Any, ...]:
    return ready_triggers(
        _yard(hero, goblin, dark=dark),
        mover_token=fixture.HERO,
        mover_ref=_ref(hero),
        mover=hero,
        travelled=travelled,
        document=document,
        creatures={fixture.GOBLIN: goblin},
    )


# -- readying it ---------------------------------------------------------------


def _ready(goblin: TurnCreature, **over: Any) -> dict[str, Any]:
    return {
        "check_label": "The goblin nocks an arrow and waits",
        "subsystem_tag": "action",
        "visibility": RollVisibility.SHOWN.value,
        "operation": "ready",
        "ready": {
            "holder": {"kind": "creature", "subject_id": str(goblin.subject_id)},
            "squares": ["D7"],
            "by": None,
            "response": "attack",
            "weapon_item_id": None,
            "entry": "Shortbow",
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
) -> Any:
    seen: list[ReadySelection] = []
    return (
        _service(document or _goblin_s_turn(hero, goblin), [goblin]).adjudicate(
            _make_assembled(),
            _make_session(DiceHandling.AI_ROLLS),
            hero,
            _dice((18,), (3,)),
            provider=_FakeProvider(proposals),
            story_id=_STORY_ID,
            originating_turn_id=_TURN_ID,
            ready_check=seen.append,
        ),
        seen,
    )


def test_a_creature_readies_one_of_its_attacks_with_its_action() -> None:
    hero, goblin = _attacker(CLUB), _creature(GOBLIN_TEMPLATE, hp=10)
    result, seen = _adjudicate(hero, goblin, [_ready(goblin)])
    [record] = result.proposals
    assert record.raw_rolls == ()
    assert record.readied is not None
    assert record.readied.holder is not None
    assert record.readied.holder.subject_id == goblin.subject_id
    assert record.readied.entry == "Shortbow"
    [use] = record.turn_uses
    assert use.key.endswith("action")
    assert seen == [record.readied]


def test_a_creature_s_ready_needs_its_own_turn() -> None:
    hero, goblin = _attacker(CLUB), _creature(GOBLIN_TEMPLATE, hp=10)
    doc, _ = coordination.start_encounter(
        TurnCoordination(),
        (
            InitiativeEntry(subject=_ref(hero), total=20),
            InitiativeEntry(subject=_ref(goblin), total=10),
        ),
        encounter_id=uuid4(),
    )
    doc, _ = coordination.apply_edge(doc, "begin", _ref(hero), begun_this_turn=False)
    with pytest.raises(AdjudicationRefusal):
        _adjudicate(hero, goblin, [_ready(goblin)], document=doc)


def test_a_creature_can_t_ready_for_itself() -> None:
    hero, goblin = _attacker(CLUB), _creature(GOBLIN_TEMPLATE, hp=10)
    itself = {"kind": "creature", "subject_id": str(goblin.subject_id)}
    with pytest.raises(AdjudicationRefusal) as caught:
        _adjudicate(hero, goblin, [_ready(goblin, by=itself)])
    assert caught.value.kind is RefusalKind.INVALID_SELECTION


def test_a_creature_readies_a_door_to_shut_with_its_action() -> None:
    hero, goblin = _attacker(CLUB), _creature(GOBLIN_TEMPLATE, hp=10)
    shut = _ready(goblin, response="close_door", entry=None, door_id="gate")
    result, seen = _adjudicate(hero, goblin, [shut])
    [record] = result.proposals
    assert record.readied is not None and record.readied.door_id == "gate"
    [use] = record.turn_uses
    assert use.key.endswith("action")
    # The door is checked on the map before any die.
    assert seen == [record.readied]


def test_a_creature_readies_only_an_attack_it_has() -> None:
    hero, goblin = _attacker(CLUB), _creature(GOBLIN_TEMPLATE, hp=10)
    with pytest.raises(AdjudicationRefusal):
        _adjudicate(hero, goblin, [_ready(goblin, entry="Fire Breath")])


@pytest.mark.parametrize(
    "fields",
    [
        {"entry": None},
        {"weapon_item_id": str(CLUB.item_id)},
        {"weapon_item_id": str(CLUB.item_id), "entry": None},
        {"holder": {"kind": "character", "subject_id": str(uuid4())}},
    ],
)
def test_a_creature_s_selection_names_its_entry_alone(fields: dict[str, Any]) -> None:
    goblin = _creature(GOBLIN_TEMPLATE, hp=10)
    with pytest.raises(ValidationError):
        ReadySelection.model_validate(_ready(goblin, **fields)["ready"])


def test_the_character_s_own_ready_names_a_weapon_not_an_entry() -> None:
    with pytest.raises(ValidationError):
        ReadySelection.model_validate(
            {
                "squares": ["D7"],
                "response": "attack",
                "weapon_item_id": str(CLUB.item_id),
                "entry": "Scimitar",
            }
        )
    with pytest.raises(ValidationError):
        ReadyResponse(kind="attack", weapon_item_id=CLUB.item_id, entry="Scimitar")
    with pytest.raises(ValidationError):
        ReadyResponse(kind="close_door", door_id="gate", entry="Scimitar")


# -- what it can be made at ----------------------------------------------------


def test_a_readied_attack_s_range_bands() -> None:
    goblin = _creature(GOBLIN_TEMPLATE, hp=10)
    scimitar, shortbow = _attack_fact(goblin, "Scimitar"), _attack_fact(
        goblin, "Shortbow"
    )
    assert readied_bands(scimitar, 5) == ("within_reach",)
    assert readied_bands(scimitar, 10) == ()
    assert readied_bands(shortbow, 15) == ("within_normal_range",)
    assert readied_bands(shortbow, 100) == ("beyond_normal_within_long_range",)
    assert readied_bands(shortbow, 1000) == ()


def test_an_unknown_entry_can_t_be_readied() -> None:
    goblin = _creature(GOBLIN_TEMPLATE, hp=10)
    assert readied_entry(goblin, "Shortbow").entry == "Shortbow"
    with pytest.raises(AdjudicationRefusal):
        readied_entry(goblin, "Fire Breath")


# -- where the Sojourner's move sets it off -------------------------------------


def test_entering_the_squares_sets_off_the_readied_attack() -> None:
    hero, goblin = _attacker(CLUB), _creature(GOBLIN_TEMPLATE, hp=10)
    [trigger] = _triggers(hero, goblin, _held(hero, goblin, ("D7",)))
    assert trigger.trigger_id == ready_trigger_id(fixture.GOBLIN, 2, (3, 6))
    assert trigger.trigger_id.startswith("ready:")
    assert (trigger.kind, trigger.step, trigger.square) == ("ready", 2, (3, 6))
    assert trigger.on_entry and not trigger.last
    assert trigger.entries == ("Shortbow",)
    assert (trigger.bands, trigger.distance_ft) == (("within_normal_range",), 15)
    shown = trigger.ledger()
    assert shown["kind"] == "ready"
    assert shown["range"] == ["within_normal_range"]
    assert shown["distance_ft"] == 15
    assert "reach_ft" not in shown


def test_a_ready_on_the_move_s_last_square_is_marked_last() -> None:
    hero, goblin = _attacker(CLUB), _creature(GOBLIN_TEMPLATE, hp=10)
    [trigger] = _triggers(hero, goblin, _held(hero, goblin, ("E8",)))
    assert trigger.step == 3 and trigger.last


def test_a_melee_ready_out_of_reach_never_fires() -> None:
    hero, goblin = _attacker(CLUB), _creature(GOBLIN_TEMPLATE, hp=10)
    assert _triggers(hero, goblin, _held(hero, goblin, ("D7",), "Scimitar")) == ()
    # Codex round 1 on #226: out of reach it can't land whatever the goblin
    # sees, so a dark yard doesn't refuse the move.
    doc = _held(hero, goblin, ("D7",), "Scimitar")
    assert _triggers(hero, goblin, doc, dark=True) == ()
    # A shot it could make still turns on whether it sees the mover.
    with pytest.raises(AdjudicationRefusal) as caught:
        _triggers(hero, goblin, _held(hero, goblin, ("D7",)), dark=True)
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY


def test_a_ready_for_another_creature_is_not_set_off_by_the_hero() -> None:
    hero, goblin = _attacker(CLUB), _creature(GOBLIN_TEMPLATE, hp=10)
    other = SubjectReference(kind="creature", subject_id=uuid4())
    assert _triggers(hero, goblin, _held(hero, goblin, ("D7",), by=other)) == ()
    [trigger] = _triggers(hero, goblin, _held(hero, goblin, ("D7",), by=_ref(hero)))
    assert trigger.step == 2


def test_a_spent_reaction_or_no_encounter_sets_off_nothing() -> None:
    hero, goblin = _attacker(CLUB), _creature(GOBLIN_TEMPLATE, hp=10)
    doc = _held(hero, goblin, ("D7",))
    doc, _ = coordination.take_reaction(doc, _ref(goblin))
    assert _triggers(hero, goblin, doc) == ()
    assert _triggers(hero, goblin, TurnCoordination()) == ()


def test_a_ready_comes_before_an_opportunity_attack_on_the_same_square() -> None:
    hero, goblin = _attacker(CLUB), _creature(GOBLIN_TEMPLATE, hp=10)
    doc = _held(hero, goblin, ("F8",), "Scimitar")
    snap = _yard(hero, goblin)
    readies = _triggers(hero, goblin, doc, PAST)
    attacks = opportunity_triggers(
        snap,
        mover_token=fixture.HERO,
        mover=hero,
        travelled=PAST,
        disengage=False,
        document=doc,
        creatures={fixture.GOBLIN: goblin},
    )
    [ready] = readies
    [attack] = attacks
    assert ready.step == attack.step == 2
    assert ready.bands == ("within_reach",) and ready.distance_ft == 5
    assert in_order((attack, ready), doc) == (ready, attack)


def test_a_ready_happens_on_the_square_it_entered_and_an_attack_on_leaving() -> None:
    ready, attack = "ready:goblin:2:D7", "opportunity_attack:goblin:2:D7"
    # The rest of the move ended on index 2, having left squares 0 and 1.
    assert happened(ready, 2, 2, 2)
    assert not happened(attack, 2, 2, 2)
    assert not happened(ready, 3, 2, 2)
    assert happened(attack, 1, 2, 2)


def test_the_held_ready_is_the_creature_s_with_its_entry() -> None:
    from afterworlds.pipeline.rpg.service import readied_action

    hero, goblin = _attacker(CLUB), _creature(GOBLIN_TEMPLATE, hp=10)
    sel = ReadySelection.model_validate(_ready(goblin)["ready"])
    held = readied_action(sel, hero.subject_id)
    assert held.reactor == _ref(goblin)
    assert held.response == ReadyResponse(kind="attack", entry="Shortbow")
    assert held.trigger.squares == ("D7",)


# -- the GameMaster's decision on the move --------------------------------------


def _shoot(goblin: TurnCreature, hero: TurnCharacter, trigger: str, **over: Any) -> Any:
    from tests.pipeline.rpg.test_opportunity_attacks import _ref as as_ref

    return {
        "check_label": "The goblin looses its readied arrow",
        "subsystem_tag": "attack",
        "visibility": RollVisibility.SHOWN.value,
        "operation": "creature_attack",
        "creature_attack": {
            "attacker": as_ref(goblin),
            "entry": "Shortbow",
            "target": as_ref(hero),
            "range": "within_normal_range",
            "cover": "none",
            "attacker_light": "bright",
            "target_light": "bright",
            "hostiles_within_5_feet": [],
            **over,
        },
        "reaction_to": trigger,
    }


def _on_the_move(
    squares: tuple[str, ...], proposals: Any, *, sequences: bool = False
) -> tuple[Any, Any, Any]:
    from tests.pipeline.rpg.test_opportunity_attacks import HERO

    goblin = _creature(GOBLIN_TEMPLATE, hp=10)
    doc = _held(HERO, goblin, squares)
    [trigger] = _triggers(HERO, goblin, doc)
    dice = _dice((18,), (3,))
    result = _service(doc, [goblin]).adjudicate(
        _make_assembled(),
        _make_session(DiceHandling.AI_ROLLS),
        HERO,
        dice,
        provider=_FakeProvider(proposals(goblin, HERO, trigger.trigger_id)),
        story_id=_STORY_ID,
        originating_turn_id=_TURN_ID,
        sequences=sequences,
        triggers=(trigger,),
    )
    return result, trigger, dice


def test_a_readied_hit_stops_the_move_where_it_was_made() -> None:
    result, trigger, dice = _on_the_move(("D7",), lambda g, h, t: [_shoot(g, h, t)])
    assert dice.calls == ["1d20", "1d6"]
    [record] = result.proposals
    assert record.reaction is not None and record.reaction.taken
    assert record.turn_uses == ()
    assert result.stopped_by == trigger.trigger_id


def test_a_readied_hit_short_of_the_end_asks_the_sojourner_to_keep_going() -> None:
    result, trigger, _ = _on_the_move(
        ("D7",), lambda g, h, t: [_shoot(g, h, t)], sequences=True
    )
    assert result.sequence is not None
    snapshot, _, _ = result.sequence.pause.decision
    assert [o.option_id for o in snapshot.options] == ["keep_going", "stop"]


def test_a_readied_hit_on_the_last_square_asks_nothing() -> None:
    result, trigger, dice = _on_the_move(
        ("E8",), lambda g, h, t: [_shoot(g, h, t)], sequences=True
    )
    assert trigger.last
    assert dice.calls == ["1d20", "1d6"]
    assert result.sequence is None
    [record] = result.proposals
    assert record.reaction is not None and record.reaction.taken


def test_a_readied_attack_is_made_at_a_band_the_distance_allows() -> None:
    with pytest.raises(AdjudicationRefusal) as caught:
        _on_the_move(("D7",), lambda g, h, t: [_shoot(g, h, t, range="within_reach")])
    assert caught.value.kind is RefusalKind.INVALID_SELECTION
    assert "readied attack" in caught.value.detail
    with pytest.raises(AdjudicationRefusal):
        _on_the_move(
            ("D7",), lambda g, h, t: [_shoot(g, h, t, target_within_5_feet=True)]
        )
    with pytest.raises(AdjudicationRefusal):
        _on_the_move(("D7",), lambda g, h, t: [_shoot(g, h, t, entry="Scimitar")])


def test_a_declined_ready_rolls_nothing() -> None:
    from tests.pipeline.rpg.test_opportunity_attacks import _decline

    result, _, dice = _on_the_move(("D7",), lambda g, h, t: [_decline(g, t)])
    assert dice.calls == []
    [record] = result.proposals
    assert record.reaction is None or not record.reaction.taken
    assert result.stopped_by is None


def test_taking_a_reaction_ends_the_creature_s_ready() -> None:
    hero, goblin = _attacker(CLUB), _creature(GOBLIN_TEMPLATE, hp=10)
    doc = _held(hero, goblin, ("D7",))
    assert coordination.readied(doc, _ref(goblin)) is not None
    doc, _ = coordination.take_reaction(doc, _ref(goblin))
    assert coordination.readied(doc, _ref(goblin)) is None


@pytest.mark.parametrize("sequences", [False, True])
def test_a_last_square_hit_lets_the_turn_end_it_was_proposed_with(
    sequences: bool,
) -> None:
    """Codex review on #225: a hit on the move's last square stops nothing,
    so the decisions after it, and the mover's end_turn, still resolve."""
    import json

    from tests.pipeline.rpg.test_opportunity_attacks import _end_turn

    result, trigger, dice = _on_the_move(
        ("E8",), lambda g, h, t: [_shoot(g, h, t), _end_turn()], sequences=sequences
    )
    assert trigger.last
    assert result.sequence is None
    assert dice.calls == ["1d20", "1d6"]
    hit, ended = result.proposals
    assert hit.reaction is not None and hit.reaction.taken
    assert json.loads(ended.modifiers_json).get("lapsed") is None
    assert ended.turn_edge is not None and ended.turn_edge.kind == "end"
    assert result.stopped_by is None


def test_a_hit_short_of_the_end_still_lapses_the_turn_end() -> None:
    import json

    from tests.pipeline.rpg.test_opportunity_attacks import _end_turn

    result, trigger, _ = _on_the_move(
        ("D7",), lambda g, h, t: [_shoot(g, h, t), _end_turn()]
    )
    _, ended = result.proposals
    assert json.loads(ended.modifiers_json).get("lapsed") == "not_triggered"
    assert result.stopped_by == trigger.trigger_id
