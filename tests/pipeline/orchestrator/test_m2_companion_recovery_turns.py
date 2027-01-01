"""CRD Issue 15d (#231 M2, D4 x OD-M2-1): a GameMaster-run classed companion's
recovery on ordinary delivered Turns, through the orchestrator, the real
adjudication pass and the real action-resolution sequence.

The companion uses its own Lay on Hands pool, Second Wind and held potion,
on itself or on another (the hero); every choice is the GameMaster's, asked
in the same adjudication, never the Sojourner's; its Bonus Action and
resources are spent on its own sheet, the hero's untouched. The hero's own
Lay on Hands on the companion is the Sojourner's choice (no inversion).
A downed target wakes; a maximum reduction caps the regain; a companion
cannot spend the hero's item; a failed delivery writes nothing and the retry
spends once; a companion's Short Rest asks the GameMaster die by die.

Authority: the selected C28 release, as in
:mod:`tests.pipeline.orchestrator.test_m2_recovery_turns`.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

import pytest

from afterworlds.ingestion.mechanical.representation import ConditionKind, DieSize
from afterworlds.models.dnd5e_state import (
    ConditionInstance,
    DeathState,
    GrantSource,
    HitPoints,
    SubjectReference,
)
from afterworlds.models.enums import ConditionVisibility
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import recovery
from afterworlds.pipeline.rpg.caller import DECIDE_CHOICE_TOOL_NAME
from afterworlds.services.dnd5e_state.holdings import (
    Holder,
    HolderKind,
    create_item,
    items_held_by,
)
from tests.pipeline.orchestrator import test_companion_turn as party
from tests.pipeline.orchestrator import test_spatial_turn as spatial
from tests.pipeline.orchestrator.test_m2_recovery_turns import (  # noqa: F401
    POISONED,
    POTION,
    _hero,
    _op,
    candidate,
    faces,
    opened,
)
from tests.pipeline.orchestrator.test_reroll_turn import _delivered, _edge, _World


class _Choices(party._GameMaster):  # noqa: SLF001
    """The GameMaster: the Turn's proposals, then each choice in order."""

    def __init__(self, rolls: list[dict[str, Any]], *choices: str) -> None:
        super().__init__(rolls)
        self.queue = list(choices)

    def call(self, request: Any) -> Any:
        if request.forced_tool_name == DECIDE_CHOICE_TOOL_NAME:
            self.choice = self.queue.pop(0)
        return super().call(request)

    def asked(self) -> list[str]:
        return [
            r.rendered_blocks[-1].text
            for r in self.requests
            if r.forced_tool_name == DECIDE_CHOICE_TOOL_NAME
        ]


def _ref(sheet: UUID) -> SubjectReference:
    return SubjectReference(kind="character", subject_id=sheet)


def _named(sheet: UUID) -> dict[str, str]:
    return {"kind": "character", "subject_id": str(sheet)}


def _counter(state: Any, counter_id: str) -> Any:
    return next(c for c in state.usage_counters or () if c.counter_id == counter_id)


def _bonus(world: _World, who: SubjectReference) -> int:
    document = world.adjudication._coordination(
        world.rig.story_id
    ).document  # noqa: SLF001
    return sum(
        u.key == "play.actions/one_bonus_action" and u.subject == who
        for u in document.uses
    )


def _companion_turn(
    world: _World, sheet: UUID, *rolls: dict[str, Any], choices: tuple[str, ...] = ()
) -> tuple[Any, _Choices]:
    gm = _Choices(
        [
            party._as(_edge("begin_turn", _ref(sheet)), sheet),  # noqa: SLF001
            *(party._as(r, sheet) for r in rolls),  # noqa: SLF001
        ],
        *choices,
    )
    party._provide(world, gm)  # noqa: SLF001
    return world.rig.turn("Tamsin tends to the wounded."), gm


def _potion(world: _World, sheet: UUID, index: Any, record: str = POTION) -> UUID:
    with world.rig.session_factory() as s:
        create_item(s, index, Holder(HolderKind.CHARACTER, sheet), record, now="t")
        s.commit()
        return next(
            i.item_id
            for i in items_held_by(s, Holder(HolderKind.CHARACTER, sheet))
            if i.record_key == record
        )


KIT = "equipment.adventuring_gear.healers_kit"


def _kit_uses(world: _World, sheet: UUID) -> list[int | None]:
    with world.rig.session_factory() as s:
        return [
            i.charges_remaining
            for i in items_held_by(s, Holder(HolderKind.CHARACTER, sheet))
            if i.record_key == KIT
        ]


def _actions(world: _World, who: SubjectReference) -> int:
    document = world.adjudication._coordination(
        world.rig.story_id
    ).document  # noqa: SLF001
    return sum(
        u.key == "glossary.action/action" and u.subject == who for u in document.uses
    )


# 0 Hit Points' Unconscious, recorded as the damage rules record it.
_FALL = ConditionInstance(
    instance_id="fall",
    condition=ConditionKind.UNCONSCIOUS,
    visibility=ConditionVisibility.VISIBLE,
    source=GrantSource(
        record_key="play.damage_and_healing", component_key="falling_unconscious"
    ),
)
_DYING = {
    "hit_points": HitPoints(current=0, maximum=40, temporary=0),
    "death_state": DeathState(successes=0, failures=2, stable=False, dead=False),
    "conditions": (_FALL,),
}
_STANDING = {
    "hit_points": HitPoints(current=20, maximum=40, temporary=0),
    "death_state": DeathState(successes=0, failures=0, stable=False, dead=False),
    "conditions": (),
}


def _potions(world: _World, sheet: UUID) -> int:
    with world.rig.session_factory() as s:
        return sum(
            i.quantity
            for i in items_held_by(s, Holder(HolderKind.CHARACTER, sheet))
            if i.record_key == POTION
        )


_PALADIN = _hero("classes.paladin", 2, DieSize.D10, hp=4, conditions=(POISONED,))


# ---------------------------------------------------------------------------
# Lay on Hands: the companion's pool, the GameMaster's choices, on the hero
# ---------------------------------------------------------------------------


def test_a_companions_lay_on_hands_on_the_hero_is_the_gamemasters(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = opened(_PALADIN)
    sheet = party._companion(world)  # noqa: SLF001 — a Paladin 2 like the hero
    hero_before = world.state()
    heal = _op("lay_on_hands", subject=_named(world.rig.sheet.sheet_id))
    # A touch: without the GameMaster's statement that the hero is within
    # reach, refused before any question, die or spending.
    far, gm = _companion_turn(world, sheet, heal)
    assert far.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "within 5 feet" in (far.pipeline_error_summary or "")
    assert gm.asked() == [] and world.drawn == []  # type: ignore[attr-defined]
    assert world.state() == hero_before
    untouched = party._sheet(world, sheet).state  # noqa: SLF001
    assert _counter(untouched, recovery.LAY_ON_HANDS_COUNTER).expended == 0
    result, gm = _companion_turn(
        world,
        sheet,
        {**heal, "recipient_within": True},
        choices=("cure_poisoned", "3"),
    )
    _delivered(result)
    asked = gm.asked()
    assert len(asked) == 2 and all("[Companion choice]" in a for a in asked)
    assert world.sequences.current(world.rig.story_id) is None  # never the player's
    hero = world.state()
    assert not hero.conditions and hero.hit_points.current == 7
    # The hero's own pool and Bonus Action are untouched; the companion's spent.
    hero_pool = _counter(hero, recovery.LAY_ON_HANDS_COUNTER)
    assert hero_pool == _counter(hero_before, recovery.LAY_ON_HANDS_COUNTER)
    mine = _counter(
        party._sheet(world, sheet).state, recovery.LAY_ON_HANDS_COUNTER
    )  # noqa: SLF001
    assert (mine.maximum, mine.expended) == (10, 8)
    assert _bonus(world, _ref(sheet)) == 1 and _bonus(world, world.me) == 0


def test_the_heros_lay_on_hands_on_the_companion_is_the_sojourners(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = opened(_PALADIN)
    sheet = party._companion(  # noqa: SLF001
        world, hit_points=HitPoints(current=2, maximum=40, temporary=0)
    )
    # The hero's touch needs the same statement: refused before any question.
    party._provide(  # noqa: SLF001
        world,
        _Choices(
            [_edge("begin_turn", world.me), _op("lay_on_hands", subject=_named(sheet))]
        ),
    )
    far = world.rig.turn("I reach for Tamsin across the hall.")
    assert far.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "within 5 feet" in (far.pipeline_error_summary or "")
    assert world.sequences.current(world.rig.story_id) is None
    assert _counter(world.state(), recovery.LAY_ON_HANDS_COUNTER).expended == 0
    gm = _Choices(
        [
            _edge("begin_turn", world.me),
            _op("lay_on_hands", subject=_named(sheet), recipient_within=True),
        ]
    )
    party._provide(world, gm)  # noqa: SLF001
    _delivered(world.rig.turn("I lay my hand on Tamsin."))
    assert gm.asked() == []  # the GameMaster is never asked the hero's choice
    world.answer("no_cure")
    ready = world.answer("4")
    _delivered(world.resume(ready.sequence_id))
    companion = party._sheet(world, sheet).state  # noqa: SLF001
    assert companion.hit_points.current == 6
    assert _counter(companion, recovery.LAY_ON_HANDS_COUNTER).expended == 0
    assert _counter(world.state(), recovery.LAY_ON_HANDS_COUNTER).expended == 4
    # The durable replay is spent: a second resume heals nobody again.
    again = world.resume(ready.sequence_id)
    assert again.disposition is PipelineDisposition.PIPELINE_ERROR
    assert party._sheet(world, sheet).state.hit_points.current == 6  # noqa: SLF001
    assert _counter(world.state(), recovery.LAY_ON_HANDS_COUNTER).expended == 4


def test_a_failed_companion_delivery_writes_nothing_and_the_retry_spends_once(
    opened: Any, faces: list[int], monkeypatch: pytest.MonkeyPatch  # noqa: F811
) -> None:
    world = opened(_PALADIN)
    sheet = party._companion(world)  # noqa: SLF001
    real = spatial._Writer.write  # noqa: SLF001

    def fail(*_a: Any, **_k: Any) -> Any:
        raise RuntimeError("writer unavailable")

    monkeypatch.setattr(spatial._Writer, "write", fail)  # noqa: SLF001
    heal = _op(
        "lay_on_hands", subject=_named(world.rig.sheet.sheet_id), recipient_within=True
    )
    blocked, _ = _companion_turn(world, sheet, heal, choices=("no_cure", "5"))
    assert blocked.disposition is not PipelineDisposition.DELIVERED
    assert world.state().hit_points.current == 4
    pool = recovery.LAY_ON_HANDS_COUNTER
    assert (
        _counter(party._sheet(world, sheet).state, pool).expended == 0
    )  # noqa: SLF001
    monkeypatch.setattr(spatial._Writer, "write", real)  # noqa: SLF001
    done, _ = _companion_turn(world, sheet, heal, choices=("no_cure", "5"))
    _delivered(done)
    assert world.state().hit_points.current == 9
    assert (
        _counter(party._sheet(world, sheet).state, pool).expended == 5
    )  # noqa: SLF001


# ---------------------------------------------------------------------------
# Second Wind: the companion's own use, on itself only
# ---------------------------------------------------------------------------


def test_a_companions_second_wind_is_its_own(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = opened(_hero("classes.fighter", 2, DieSize.D10, hp=5))
    sheet = party._companion(  # noqa: SLF001
        world, hit_points=HitPoints(current=3, maximum=40, temporary=0)
    )
    use = "classes.fighter:second_wind"
    hero_before = world.state()
    on_hero = _op("second_wind", subject=_named(world.rig.sheet.sheet_id))
    refused, _ = _companion_turn(world, sheet, on_hero)
    assert refused.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "Second Wind heals its user" in (refused.pipeline_error_summary or "")
    assert world.drawn == []  # type: ignore[attr-defined] — before any die
    world.others[:] = [6]  # type: ignore[attr-defined]
    _delivered(_companion_turn(world, sheet, _op("second_wind"))[0])
    companion = party._sheet(world, sheet).state  # noqa: SLF001
    assert companion.hit_points.current == 3 + 6 + 2
    assert _counter(companion, use).expended == 1
    assert world.state() == hero_before  # its use, HP and Bonus Action untouched


# ---------------------------------------------------------------------------
# A potion: the companion's own, given to the downed hero; never the hero's
# ---------------------------------------------------------------------------


def test_a_companions_potion_wakes_the_downed_hero_under_its_reduction(
    opened: Any, faces: list[int], candidate: Any  # noqa: F811
) -> None:
    def downed(index: Any) -> Any:
        state = _hero("classes.fighter", 2, DieSize.D10, hp=0)(index)
        return state.model_copy(
            update={
                "hit_points": state.hit_points.model_copy(
                    update={"maximum_reduction": 35}
                ),
                "death_state": DeathState(
                    successes=0, failures=1, stable=False, dead=False
                ),
                "conditions": (_FALL,),
            }
        )

    world = opened(downed)
    sheet = party._companion(world, **_STANDING)  # noqa: SLF001
    hero_potion = _potion(world, world.rig.sheet.sheet_id, candidate)
    own = _potion(world, sheet, candidate)
    hero = _named(world.rig.sheet.sheet_id)
    # The hero's potion is not the companion's to spend: refused before any die.
    taken, _ = _companion_turn(
        world,
        sheet,
        _op("healing_item", subject=hero, healing_item_id=str(hero_potion)),
    )
    assert taken.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "an item the character holds" in (taken.pipeline_error_summary or "")
    assert world.drawn == []  # type: ignore[attr-defined]
    # Administered to another within 5 feet: unstated, refused, nothing drunk.
    give = _op("healing_item", subject=hero, healing_item_id=str(own))
    far, _ = _companion_turn(world, sheet, give)
    assert far.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "within 5 feet" in (far.pipeline_error_summary or "")
    assert world.drawn == [] and _potions(world, sheet) == 1  # type: ignore[attr-defined]
    world.others[:] = [4, 4]  # type: ignore[attr-defined] — 2d4+2 = 10
    _delivered(_companion_turn(world, sheet, {**give, "recipient_within": True})[0])
    state = world.state()
    assert state.hit_points.current == 5  # 40 less 35: the regain's ceiling
    # Awake, still Prone from the fall.
    assert [c.condition for c in state.conditions] == [ConditionKind.PRONE]
    assert state.death_state.failures == 0 and not state.death_state.stable
    assert (
        _potions(world, sheet) == 0 and _potions(world, world.rig.sheet.sheet_id) == 1
    )


# ---------------------------------------------------------------------------
# A companion's Short Rest: the GameMaster spends its Hit Point Dice
# ---------------------------------------------------------------------------


def test_a_companions_hit_point_dice_are_the_gamemasters_die_by_die(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = opened(_hero("classes.fighter", 2, DieSize.D10, hp=5))
    sheet = party._companion(  # noqa: SLF001
        world, hit_points=HitPoints(current=4, maximum=40, temporary=0)
    )
    hero_before = world.state()
    me = _named(sheet)
    start = _Choices(
        [
            party._as(_op("rest", subject=me, rest_step="start", rest="short"), sheet)
        ]  # noqa: SLF001
    )
    party._provide(world, start)  # noqa: SLF001
    _delivered(world.rig.turn("Tamsin rests."))
    anchors = party._sheet(world, sheet).state.rest_anchors  # noqa: SLF001
    instance = f"{anchors.episode.instance_id}.1"
    world.others[:] = [7]  # type: ignore[attr-defined]
    finish = _Choices(
        [
            party._as(  # noqa: SLF001
                _op(
                    "rest",
                    subject=me,
                    rest_step="finish",
                    hit_point_dice="spend",
                    attestation={"instance_id": instance, "elapsed_seconds": 3600},
                    rest_activity={"beyond_light_activity": False},
                ),
                sheet,
            )
        ],
        "d10",
        "stop",
    )
    party._provide(world, finish)  # noqa: SLF001
    _delivered(world.rig.turn("An hour later."))
    assert len(finish.asked()) == 2  # a die, then stop: each its own question
    assert world.sequences.current(world.rig.story_id) is None
    companion = party._sheet(world, sheet).state  # noqa: SLF001
    assert [p.expended for p in companion.hit_point_dice or ()] == [1]
    assert companion.hit_points.current > 4
    after = world.state()
    assert after.hit_point_dice == hero_before.hit_point_dice
    assert after.hit_points == hero_before.hit_points


# ---------------------------------------------------------------------------
# A Healer's Kit: the Utilize action, one recorded use, a dying creature Stable
# ---------------------------------------------------------------------------


def test_the_heros_healers_kit_stabilizes_the_dying_companion(
    opened: Any, faces: list[int], candidate: Any  # noqa: F811
) -> None:
    world = opened(_hero("classes.fighter", 2, DieSize.D10, hp=20))
    sheet = party._companion(world, **_DYING)  # noqa: SLF001
    kit = _potion(world, world.rig.sheet.sheet_id, candidate, KIT)
    assert _kit_uses(world, world.rig.sheet.sheet_id) == [10]  # recorded at creation
    use = _op("healing_item", subject=_named(sheet), healing_item_id=str(kit))
    gm = _Choices([_edge("begin_turn", world.me), use])
    party._provide(world, gm)  # noqa: SLF001
    _delivered(world.rig.turn("I bind Tamsin's wounds."))
    death = party._sheet(world, sheet).state.death_state  # noqa: SLF001
    assert death.stable and death.failures == 0 and not death.dead
    assert party._sheet(world, sheet).state.hit_points.current == 0  # noqa: SLF001
    assert _kit_uses(world, world.rig.sheet.sheet_id) == [9]
    assert _actions(world, world.me) == 1 and _bonus(world, world.me) == 0
    assert "1d20" not in world.drawn  # type: ignore[attr-defined] — no check
    # A Stable creature is not stabilized again: refused, nothing spent.
    gm = _Choices([use])
    party._provide(world, gm)  # noqa: SLF001
    again = world.rig.turn("Once more.")
    assert again.disposition is PipelineDisposition.PIPELINE_ERROR
    assert _kit_uses(world, world.rig.sheet.sheet_id) == [9]


def test_a_healers_kit_needs_the_recorded_unconscious_condition(
    opened: Any, faces: list[int], candidate: Any  # noqa: F811
) -> None:
    """0 Hit Points and dying, but no Unconscious record: refused before
    any die or spending; no condition is invented for it."""
    world = opened(_hero("classes.fighter", 2, DieSize.D10, hp=20))
    sheet = party._companion(world, **{**_DYING, "conditions": ()})  # noqa: SLF001
    kit = _potion(world, world.rig.sheet.sheet_id, candidate, KIT)
    use = _op("healing_item", subject=_named(sheet), healing_item_id=str(kit))
    party._provide(
        world, _Choices([_edge("begin_turn", world.me), use])
    )  # noqa: SLF001
    refused = world.rig.turn("I bind Tamsin's wounds.")
    assert refused.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "an Unconscious creature" in (refused.pipeline_error_summary or "")
    assert _kit_uses(world, world.rig.sheet.sheet_id) == [10]
    companion = party._sheet(world, sheet).state  # noqa: SLF001
    assert not companion.conditions and not companion.death_state.stable


def test_a_companions_healers_kit_stabilizes_the_dying_hero(
    opened: Any, faces: list[int], candidate: Any  # noqa: F811
) -> None:
    world = opened(
        _hero(
            "classes.fighter",
            2,
            DieSize.D10,
            hp=0,
            death_state=_DYING["death_state"],
            conditions=(_FALL,),
        )
    )
    sheet = party._companion(world, **_STANDING)  # noqa: SLF001
    kit = _potion(world, sheet, candidate, KIT)
    hero = _named(world.rig.sheet.sheet_id)
    done, gm = _companion_turn(
        world, sheet, _op("healing_item", subject=hero, healing_item_id=str(kit))
    )
    _delivered(done)
    assert gm.asked() == []  # nothing to choose
    assert world.state().death_state.stable
    assert _kit_uses(world, sheet) == [9]
    assert _actions(world, _ref(sheet)) == 1 and _actions(world, world.me) == 0
