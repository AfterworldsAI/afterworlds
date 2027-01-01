"""CRD Issue 15d (#231 M2): the martial lane on ordinary delivered Turns.

Through the orchestrator, the real adjudication pass and the real
action-resolution sequence (``test_reroll_turn._world``), each sheet read
back from the store: a Champion Fighter 5 makes two attacks, surges, makes
the third, and in a later delivery of the same Turn the fourth and a Second
Wind (its Bonus Action); a fifth attack is refused and nothing is spent.

Authority: the selected release (C28), recorded and certified as it is:
nothing injected, no stand-in. Nothing here is acceptance.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

import pytest

from afterworlds.api.pipeline_wiring import _bounded_by
from afterworlds.ingestion.mechanical.representation import DieSize
from afterworlds.mapper import fixture
from afterworlds.mapper import store as map_store
from afterworlds.mapper.models import Token
from afterworlds.models.dnd5e_state import (
    CreatureState,
    DeathState,
    HitPoints,
    ZeroHitPointTreatment,
)
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import recovery
from afterworlds.services.dnd5e_state import store as state_store
from afterworlds.services.dnd5e_state.holdings import Holder, HolderKind, create_item
from tests.pipeline.orchestrator import test_companion_turn as party
from tests.pipeline.orchestrator import test_reroll_turn as rr
from tests.pipeline.orchestrator import test_spatial_turn as spatial
from tests.pipeline.orchestrator.test_m2_companion_recovery_turns import (
    _companion_turn,
)
from tests.pipeline.orchestrator.test_m2_recovery_turns import (  # noqa: F401
    _bonus_used,
    _counter,
    _op,
    _records,
    opened,
)
from tests.pipeline.orchestrator.test_reroll_turn import (  # noqa: F401 (fixture)
    _club,
    _delivered,
    _edge,
    faces,
)
from tests.pipeline.rpg import c28_martial
from tests.pipeline.rpg.test_rage import selected_index
from tests.services.dnd5e_state.builders import legal_character

SURGE = "classes.fighter:classes.fighter.action_surge"


@pytest.fixture(scope="module")
def candidate() -> Any:  # overrides the recovery module's overlay
    """The selected release itself: ``opened``'s certification remap is then
    the identity."""
    return selected_index()


def _champion(index: Any) -> Any:
    state = legal_character(
        index,
        "classes.fighter",
        5,
        subclass="classes.fighter.champion",
        hit_die=DieSize.D10,
    )
    state = recovery.created_pool(index, state)
    points = state.hit_points
    assert points is not None
    return state.model_copy(
        update={"hit_points": points.model_copy(update={"current": 5})}
    )


def _declined(swing: dict[str, Any]) -> dict[str, Any]:
    """#231 M2 AC3: a Champion's attack on the map names Remarkable
    Athlete's move or declines it in advance; these Turns decline it."""
    return {**swing, "weapon_attack": {**swing["weapon_attack"], "athlete_move": False}}


def _surge() -> dict[str, Any]:
    return {
        "check_label": "Action Surge",
        "subsystem_tag": "feature",
        "visibility": "shown",
        "operation": "action_surge",
    }


def test_a_fighter_5_surges_and_finishes_the_turn_with_a_bonus_action(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = opened(_champion)
    assert _counter(world, SURGE).expended == 0
    swing = _declined(_club(world))
    # Delivery 1 (the per-Turn bound of five): two attacks, the surge, a third.
    world.adjudication.rolls = [_edge("begin_turn", world.me), swing, swing]
    world.adjudication.rolls += [_surge(), swing]
    _delivered(world.rig.turn("Two swings, then I surge and swing again."))
    assert _counter(world, SURGE).expended == 1  # reloaded from the store
    assert world.drawn.count("1d20") == 3
    # Delivery 2, the same Turn: the fourth attack and Second Wind.
    # #231 M2 AC3: on the map, Tactical Shift declined in advance.
    world.adjudication.rolls = [swing, _op("second_wind", tactical_move=False)]
    _delivered(world.rig.turn("The last swing; then I catch my breath."))
    assert world.drawn.count("1d20") == 4
    assert _bonus_used(world) == 1
    assert len(_records(world, "second_wind")) == 1
    assert world.state().hit_points.current > 5
    # A fifth attack is beyond both Attack actions: refused, nothing spent.
    world.adjudication.rolls = [swing]
    refused = world.rig.turn("Once more.")
    assert refused.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "a further one needs another action" in str(refused.pipeline_error_summary)
    assert world.drawn.count("1d20") == 4
    assert _counter(world, SURGE).expended == 1
    # A second surge in the same Turn is refused too.
    world.adjudication.rolls = [_surge()]
    refused = world.rig.turn("I surge again.")
    assert refused.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "already used" in str(refused.pipeline_error_summary)
    assert _counter(world, SURGE).expended == 1
    # And the Turn ends.
    world.adjudication.rolls = [_edge("end_turn", world.me)]
    _delivered(world.rig.turn("I end my turn."))


def test_a_companions_action_surge_is_its_own_on_its_own_turn(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = opened(_champion)
    sheet = party._companion(world)  # noqa: SLF001 — a Fighter 5 like the hero
    hero_before = world.state()
    # On the hero's turn the companion cannot surge: refused, nothing spent.
    party._provide(  # noqa: SLF001
        world,
        party._GameMaster(  # noqa: SLF001
            [_edge("begin_turn", world.me), party._as(_surge(), sheet)]  # noqa: SLF001
        ),
    )
    refused = world.rig.turn("Tamsin surges.")
    assert refused.disposition is PipelineDisposition.PIPELINE_ERROR
    assert _mine(world, sheet).expended == 0
    # On its own turn (the refused Turn began nothing): its use is spent; the
    # hero's sheet is untouched.
    done, _ = _companion_turn(world, sheet, _surge())
    _delivered(done)
    assert _mine(world, sheet).expended == 1
    assert world.state() == hero_before


def _mine(world: Any, sheet: Any) -> Any:
    state = party._sheet(world, sheet).state  # noqa: SLF001
    return next(c for c in state.usage_counters or () if c.counter_id == SURGE)


def _creature(world: Any, template: str, name: str, hp: int = 300) -> UUID:
    """Another creature in the story, read from the store like the wolf."""
    state = CreatureState(
        template_record_key=template,
        hit_points=HitPoints(current=hp, maximum=hp, temporary=0),
        conditions=(),
        active_effects=(),
        death_state=DeathState(successes=0, failures=0, stable=False, dead=False),
        zero_hit_point_treatment=ZeroHitPointTreatment(subject="monster"),
    )
    with world.rig.session_factory() as s:
        made = state_store.create_creature(
            s,
            world.rig.story_id,
            name,
            state,
            world.adjudication.index.binding,
            now="t",
        ).creature_id
        s.commit()
    return made


def _stored(world: Any, creature: UUID) -> Any:
    with world.rig.session_factory() as s:
        found = state_store.get_creature(s, creature)
    assert found is not None
    return found.state


def _rogue(index: Any) -> Any:
    """A Thief 3."""
    state = legal_character(
        index, "classes.rogue", 3, subclass="classes.rogue.thief", hit_die=DieSize.D8
    )
    return recovery.created_pool(index, state)


def _mapped(world: Any, ally: UUID, ally_square: tuple[int, int]) -> None:
    """The mill yard as the active scene: the hero beside the wolf (the
    fixture's goblin square), the ally on *ally_square*."""
    snap = fixture.build(
        fixture.FixtureRefs(
            hero_ref=f"character:{world.rig.sheet.sheet_id}",
            goblin_ref=f"creature:{world.wolf}",
        ),
        with_hidden=False,
    )
    tokens = tuple(
        t.model_copy(update={"square": (5, 7)}) if t.token_id == fixture.HERO else t
        for t in snap.tokens
    )
    hound = Token(
        token_id="hound",
        glyph="H",
        ref=f"creature:{ally}",
        side="party",
        square=ally_square,
    )
    with world.rig.session_factory() as s:
        map_store.begin_scene(
            s,
            story_id=world.rig.story_id,
            place_key="sneak-yard",
            label="The sneak yard",
            snapshot=snap.model_copy(update={"tokens": (*tokens, hound)}),
            seed=fixture.SEED,
            now=spatial.NOW,
        )
        s.commit()


def _stab(world: Any, ally: UUID) -> dict[str, Any]:
    swing = _club(world)  # read while the club is the only item
    with world.rig.session_factory() as s:
        create_item(
            s,
            world.adjudication.index,
            Holder(HolderKind.CHARACTER, world.rig.sheet.sheet_id),
            "equipment.weapons.dagger",
            equipped=True,
            now="t",
        )
        s.commit()
    [dagger] = [
        i
        for i in world.adjudication.character().items
        if i.record_key == "equipment.weapons.dagger"
    ]
    attack = {
        **swing["weapon_attack"],
        "weapon_item_id": str(dagger.item_id),
        "ability": "dexterity",
        "hands": {
            "held": [{"item_id": str(dagger.item_id), "hands": 1}],
            "free_hands": 1,
        },
        "allies_within_5_feet_of_target": [
            {"kind": "creature", "subject_id": str(ally)}
        ],
    }
    return {**swing, "check_label": "Dagger attack", "weapon_attack": attack}


@pytest.mark.parametrize(("square", "delivered"), [((7, 7), True), ((9, 7), False)])
def test_a_mapped_ally_beside_the_target_makes_a_sneak_attack(
    opened: Any,  # noqa: F811
    faces: list[int],  # noqa: F811
    square: tuple[int, int],
    delivered: bool,
) -> None:
    """The named ally 5 feet from the wolf on the scene's map: the hit asks,
    and the Sojourner's answer deals Sneak Attack. 15 feet away, the map
    contradicts the GameMaster's fact: refused before any die."""
    world = opened(_rogue)
    hound = _creature(world, "animals.wolf", "Hound", hp=11)
    _mapped(world, hound, square)
    stab = _stab(world, hound)
    faces[:] = [15, 2, 3, 4]
    world.adjudication.rolls = [_edge("begin_turn", world.me), stab]
    result = world.rig.turn("I stab the wolf while my hound keeps it busy.")
    if not delivered:
        assert result.disposition is PipelineDisposition.PIPELINE_ERROR
        assert "15 feet" in (result.pipeline_error_summary or "")
        assert not any("d20" in d for d in world.drawn)
        return
    _delivered(result)
    ready = world.answer("sneak_attack")
    _delivered(world.resume(ready.sequence_id))
    [struck] = rr._attacks(world, ready.sequence_id)
    assert struck["hit"] is True and struck["sneak_attack"]["applied"] is True
    assert "2d6" in world.drawn


def test_a_champions_19_hits_an_ancient_dragon_behind_cover_on_a_delivered_turn(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    """AC 22 and three-quarters cover: 27, beyond a 19's total (+6), and an
    18 misses; Improved Critical's 19 is a Critical Hit, so it hits."""
    world = opened(_champion)
    beast = _creature(world, "monsters.red_dragons.ancient_red_dragon", "Dragon")
    swing = _declined(_club(world))
    covered = {
        **swing,
        "weapon_attack": {
            **swing["weapon_attack"],
            "target": {"kind": "creature", "subject_id": str(beast)},
            "cover": "three_quarters",
        },
    }
    faces[:] = [18, 19]
    world.adjudication.rolls = [_edge("begin_turn", world.me), covered, covered]
    _delivered(world.rig.turn("I swing twice at the Tarrasque."))
    missed, struck = _records(world, "weapon_attack")
    assert missed["hit"] is False
    assert struck["hit"] is True and struck["critical"] is True
    assert "2d4" in world.drawn  # the club's die, doubled
    assert _stored(world, beast).hit_points.current < 300


# ---------------------------------------------------------------------------
# A Monk's turn: Martial Arts, Stunning Strike, Flurry of Blows, Open Hand
# ---------------------------------------------------------------------------

FOCUS = "classes.monk:focus_points"


def _open_hand_monk(index: Any) -> Any:
    state = legal_character(
        index,
        "classes.monk",
        5,
        subclass="classes.monk.warrior_of_the_open_hand",
        hit_die=DieSize.D8,
    )
    return recovery.created_pool(index, state)


def _punch(world: Any, **facts: Any) -> dict[str, Any]:
    swing = _club(world)
    attack = {
        **swing["weapon_attack"],
        "weapon_item_id": None,
        "unarmed_strike": "damage_option",
        "hands": {"held": [], "free_hands": 2},
        **facts,
    }
    return {**swing, "check_label": "Unarmed Strike", "weapon_attack": attack}


def test_a_monk_stuns_flurries_and_topples_and_the_stun_ends_on_its_next_turn(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = opened(_open_hand_monk)
    assert _counter(world, FOCUS).expended == 0
    # The punch hits, the wolf's Constitution save fails; both Flurry strikes
    # hit, the Topple's Dexterity save fails.
    faces[:] = [15, 2, 15, 15, 2]
    world.adjudication.rolls = [
        _edge("begin_turn", world.me),
        _punch(world, stunning_strike=True),
        _punch(world, extra="flurry_of_blows"),
        _punch(world, extra="flurry_of_blows", open_hand_technique="topple"),
    ]
    _delivered(world.rig.turn("I strike to stun, then a flurry to knock it down."))
    assert _counter(world, FOCUS).expended == 2  # Flurry's and the stun's
    assert _bonus_used(world) == 1
    wolf = _stored(world, world.wolf)
    held = {c.condition.value for c in wolf.conditions or ()}
    assert {"stunned", "prone"} <= held
    assert world.drawn.count("1d8") == 3  # the Martial Arts die, each hit
    # A second Stunning Strike this turn is refused; nothing is spent.
    world.adjudication.rolls = [_punch(world, stunning_strike=True)]
    refused = world.rig.turn("Again.")
    assert refused.disposition is PipelineDisposition.PIPELINE_ERROR
    assert _counter(world, FOCUS).expended == 2
    # The stun lasts until the start of the Monk's next turn. Turn-bounded
    # holders by production's own test (``_bounded_by``) over the stored wolf,
    # as the Help test does (the rig stubs the loader empty).
    read = world.adjudication._subject  # noqa: SLF001

    def bounded(story: UUID, ref: Any) -> list[Any]:
        doc = _stored(world, world.wolf).model_dump(mode="json")
        return [read(story, world.foe)] if _bounded_by(doc, ref) else []

    world.adjudication.service._bounded_loader = bounded  # noqa: SLF001
    world.adjudication.rolls = [_edge("end_turn", world.me)]
    _delivered(world.rig.turn("I end my turn."))
    assert "stunned" in {
        c.condition.value for c in _stored(world, world.wolf).conditions
    }
    world.adjudication.rolls = [_edge("begin_turn", world.me)]
    _delivered(world.rig.turn("My turn again."))
    after = {c.condition.value for c in _stored(world, world.wolf).conditions}
    assert "stunned" not in after and "prone" in after


def test_a_monks_bonus_action_unarmed_strike_on_a_delivered_turn(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = opened(_open_hand_monk)
    world.adjudication.rolls = [
        _edge("begin_turn", world.me),
        _punch(world),
        _punch(world),
        _punch(world, extra="martial_arts"),
    ]
    _delivered(world.rig.turn("Two blows, then a third."))
    assert len(_records(world, "weapon_attack")) == 3
    assert _bonus_used(world) == 1
    assert _counter(world, FOCUS).expended == 0  # Martial Arts costs no Focus
    # Flurry now: the Bonus Action is spent.
    world.adjudication.rolls = [_punch(world, extra="flurry_of_blows")]
    refused = world.rig.turn("A flurry.")
    assert refused.disposition is PipelineDisposition.PIPELINE_ERROR
    assert _counter(world, FOCUS).expended == 0


# ---------------------------------------------------------------------------
# AC3 level 1-5 witnesses: a ranged Sneak Attack at Rogue 1, the hero's own
# Uncanny Dodge, Alert's bonus in the stored Initiative total
# ---------------------------------------------------------------------------

UNCANNY = "classes.rogue.uncanny_dodge"


def _rogue_1(index: Any) -> Any:
    state = legal_character(index, "classes.rogue", 1, hit_die=DieSize.D8)
    return recovery.created_pool(index, state)


def _alert_rogue_5(index: Any) -> Any:
    """A Thief 5 (Uncanny Dodge; Proficiency Bonus 3) holding Alert, on the
    source the test's Alert rows use (``test_m2_alert._alert``)."""
    from afterworlds.models.dnd5e_state import FeatSelection

    state = recovery.created_pool(
        index,
        legal_character(
            index,
            "classes.rogue",
            5,
            subclass="classes.rogue.thief",
            hit_die=DieSize.D8,
        ),
    )
    source = (state.skill_proficiencies or ())[0].source
    alert = FeatSelection(feat_record_key="feats.alert", source=source)
    return state.model_copy(update={"feats": (*(state.feats or ()), alert)})


def _dex(world: Any) -> int:
    scores = world.state().ability_scores
    assert scores is not None
    return (scores.dexterity - 10) // 2


def _dart(world: Any, ally: UUID) -> dict[str, Any]:
    """A thrown Dart (a Simple Ranged weapon, Finesse) at the wolf from
    beyond 5 feet, the GameMaster naming *ally* beside the wolf."""
    swing = _club(world)
    with world.rig.session_factory() as s:
        create_item(
            s,
            world.adjudication.index,
            Holder(HolderKind.CHARACTER, world.rig.sheet.sheet_id),
            "equipment.weapons.dart",
            equipped=True,
            now="t",
        )
        s.commit()
    [dart] = [
        i
        for i in world.adjudication.character().items
        if i.record_key == "equipment.weapons.dart"
    ]
    attack = {
        **swing["weapon_attack"],
        "weapon_item_id": str(dart.item_id),
        "ability": "dexterity",
        "range": "within_normal_range",
        "thrown": True,
        "target_within_5_feet": False,
        "hostiles_within_5_feet": [],
        "hands": {
            "held": [{"item_id": str(dart.item_id), "hands": 1}],
            "free_hands": 1,
        },
        "allies_within_5_feet_of_target": [
            {"kind": "creature", "subject_id": str(ally)}
        ],
    }
    return {**swing, "check_label": "Dart attack", "weapon_attack": attack}


def test_a_rogue_1_dart_makes_a_ranged_sneak_attack_of_one_d6(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    """Rogue 1: a thrown Dart hits (15), the Sojourner takes Sneak Attack, and
    it deals 1d6 (Rogue 1), not 2d6: the wolf loses the Dart's 3 +
    Dexterity and the 3 of the d6, read back from the store."""
    world = opened(_rogue_1)
    hound = _creature(world, "animals.wolf", "Hound", hp=11)
    faces[:] = [15]
    world.adjudication.rolls = [_edge("begin_turn", world.me), _dart(world, hound)]
    _delivered(world.rig.turn("I throw a dart at the wolf my hound holds."))
    ready = world.answer("sneak_attack")
    _delivered(world.resume(ready.sequence_id))
    [struck] = rr._attacks(world, ready.sequence_id)
    assert struck["hit"] is True and struck["sneak_attack"]["applied"] is True
    assert "1d6" in world.drawn and "2d6" not in world.drawn
    assert world.wolf_hp() == 40 - (3 + _dex(world) + 3)


def test_the_heros_own_uncanny_dodge_halves_a_bite_on_a_delivered_turn(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    """The wolf's Bite (15: a hit; 3 + 2 = 5) on the Sojourner's Rogue 5: the
    player is asked after the damage dice and takes Uncanny Dodge; the Bite
    is not redrawn, 5 is halved to 2 (round down), read from the store."""
    world = opened(_alert_rogue_5)
    before = world.state().hit_points.current
    faces[:] = [15]
    bite = {
        "check_label": "The wolf bites",
        "subsystem_tag": "attack",
        "visibility": "shown",
        "operation": "creature_attack",
        "creature_attack": {
            "attacker": rr._ref(world.foe),  # noqa: SLF001
            "entry": "Bite",
            "target": rr._ref(world.me),  # noqa: SLF001
            "range": "within_reach",
            "cover": "none",
            "attacker_light": "bright",
            "target_light": "bright",
            "allies_within_5_feet_of_target": [],
        },
        "hit_defense": {"sees_attacker": True, "redirect_within": []},
    }
    world.adjudication.rolls = [
        _edge("begin_turn", world.foe),
        bite,
        _edge("end_turn", world.foe),
    ]
    _delivered(world.rig.turn("The wolf lunges at me."))
    assert world.state().hit_points.current == before  # nothing before the answer
    asked = world.sequences.current(world.rig.story_id).pending_decision
    assert "5 damage" in asked.prompt and "Uncanny Dodge" in asked.prompt
    ready = world.answer(f"take:{UNCANNY}")
    _delivered(world.resume(ready.sequence_id))
    assert world.drawn.count("1d20") == 1  # the Bite's d20, never again
    assert world.state().hit_points.current == before - 2


def test_alerts_bonus_is_in_the_stored_initiative_total(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    """A delivered start: the Alert Rogue 5's Initiative is its d20 10 +
    Dexterity + Proficiency Bonus 3, in the audit and in the stored order;
    with no ally, no swap is offered."""
    from tests.pipeline.orchestrator.test_rage_turn import _start_encounter

    world = opened(_alert_rogue_5)
    faces[:] = [10, 5]
    world.adjudication.rolls = [_start_encounter(world.me, world.foe)]
    _delivered(world.rig.turn("I draw my blade."))
    [start] = _records(world, "start_encounter")
    mine = start["rolls"][0]
    assert mine["raw_rolls"] == [10]
    assert mine["breakdown"]["proficiency_bonus"] == 3
    assert mine["total"] == 10 + _dex(world) + 3
    assert start["alert_swaps"][0]["result"] == "no_eligible_ally"
    encounter = world.adjudication._coordination(  # noqa: SLF001
        world.rig.story_id
    ).document.encounter
    assert encounter is not None
    totals = {e.subject: e.total for e in encounter.order}
    assert totals[world.me] == mine["total"]


def test_an_untyped_surge_refuses_before_any_die(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    # Explicit mutation: the selected release with Action Surge untyped.
    untyped = c28_martial.untyped(
        selected_index(), ("classes.fighter.action_surge", "action_surge")
    )
    world = opened(_champion, untyped)
    world.adjudication.rolls = [_edge("begin_turn", world.me), _surge()]
    refused = world.rig.turn("I surge.")
    assert refused.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "action_surge" in str(refused.pipeline_error_summary)
    assert world.drawn == []
