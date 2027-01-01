"""CRD Issue 15d (#231 M2): Giant Ancestry's Reactions on delivered Turns.

Through the orchestrator, the real adjudication pass and the action-resolution
sequence (``test_reroll_turn._world``), the sheet read back from the store:
the wolf's Bite hits the Goliath Sojourner, who is asked after the damage dice
(character-origins.md:271, 273). Authority: the selected release, as it is.
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import AbilityScore, DieSize
from afterworlds.models.dnd5e_state import SubjectReference
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import hit_defense, recovery
from afterworlds.services.dnd5e_state import coordination
from tests.pipeline.orchestrator import test_reroll_turn as rr
from tests.pipeline.orchestrator.test_m2_recovery_turns import opened  # noqa: F401
from tests.pipeline.orchestrator.test_reroll_turn import (  # noqa: F401 (fixture)
    _delivered,
    _edge,
    faces,
)
from tests.pipeline.rpg.test_ac1_contributor_comparison import _character
from tests.pipeline.rpg.test_m2_giant_ancestry import ancestry
from tests.pipeline.rpg.test_rage import selected_index


@pytest.fixture(scope="module")
def candidate() -> Any:
    return selected_index()


def _goliath(giant: str) -> Any:
    def build(index: Any) -> Any:
        state = _character(
            {
                "cls": "classes.fighter",
                "level": 2,
                "species": "goliath",
                "items": ["equipment.weapons.club"],
            }
        ).stored.state
        state = recovery.created_pool(index, ancestry(state, giant))
        points = state.hit_points
        assert points is not None
        points = points.model_copy(update={"current": 30, "maximum": 30})
        return state.model_copy(update={"hit_points": points})

    return build


def _bite(world: Any, by: SubjectReference | None = None) -> list[dict[str, Any]]:
    by = by or world.foe
    bite = {
        "check_label": "The wolf bites",
        "subsystem_tag": "attack",
        "visibility": "shown",
        "operation": "creature_attack",
        "creature_attack": {
            "attacker": rr._ref(by),  # noqa: SLF001
            "entry": "Bite",
            "target": rr._ref(world.me),  # noqa: SLF001
            "range": "within_reach",
            "cover": "none",
            "attacker_light": "bright",
            "target_light": "bright",
            "allies_within_5_feet_of_target": [],
        },
    }
    return [_edge("begin_turn", by), bite, _edge("end_turn", by)]


def test_stones_endurance_reduces_a_bite_on_a_delivered_turn(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    """The Bite hits (15; 3 + 2 = 5); asked after its dice, the player takes
    Stone's Endurance: 1d12 (3) + Constitution off the 5, one use spent."""
    world = opened(_goliath("stone_giant"))
    before = world.state().hit_points.current
    faces[:] = [15]
    world.adjudication.rolls = _bite(world)
    _delivered(world.rig.turn("The wolf lunges at me."))
    assert world.state().hit_points.current == before  # nothing before the answer
    asked = world.sequences.current(world.rig.story_id).pending_decision
    assert "Stone's Endurance" in str(asked.options)
    ready = world.answer(f"take:{hit_defense.STONE}")
    _delivered(world.resume(ready.sequence_id))
    con = hit_defense._modifier(  # noqa: SLF001
        world.adjudication.character(), AbilityScore.CONSTITUTION
    )
    assert "1d12" in world.drawn and world.drawn.count("1d20") == 1
    assert world.state().hit_points.current == before - max(0, 5 - (3 + con))
    [counter] = [
        c
        for c in world.state().usage_counters or ()
        if c.counter_id.endswith("giant_ancestry")
    ]
    assert (counter.maximum, counter.expended) == (2, 1)


def _fight(world: Any) -> SubjectReference:
    """A tracked fight (Reactions are tracked only in one): the wolf, a
    second wolf, then the Goliath, in Initiative order. Returns the second."""
    from uuid import uuid4

    from afterworlds.models.dnd5e_state import (
        CreatureState,
        DeathState,
        HitPoints,
        InitiativeEntry,
        ZeroHitPointTreatment,
    )
    from afterworlds.services.dnd5e_state import store as state_store

    index = world.adjudication.index
    with world.rig.session_factory() as s:
        other = state_store.create_creature(
            s,
            world.rig.story_id,
            "Second wolf",
            CreatureState(
                template_record_key="animals.wolf",
                hit_points=HitPoints(current=40, maximum=40, temporary=0),
                conditions=(),
                active_effects=(),
                death_state=DeathState(
                    successes=0, failures=0, stable=False, dead=False
                ),
                zero_hit_point_treatment=ZeroHitPointTreatment(subject="monster"),
            ),
            index.binding,
            now="t",
        ).creature_id
        second = SubjectReference(kind="creature", subject_id=other)
        read = coordination.read(s, world.rig.story_id)
        order = tuple(
            InitiativeEntry(subject=who, total=total)
            for who, total in ((world.foe, 20), (second, 15), (world.me, 10))
        )
        doc, start = coordination.start_encounter(
            read.document, order, encounter_id=uuid4()
        )
        coordination.commit(s, read, doc, (start,), turn_id=uuid4(), now="t")
        s.commit()
    return second


def test_storms_thunder_answers_a_bite_on_a_delivered_turn(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    """In a tracked fight the Bite hits for 5; asked after it, the player
    takes Storm's Thunder: the wolf takes the 1d8's 3 Thunder, one use and
    the Reaction spent. The second wolf's hit in the same round, before the
    Goliath's turn renews the Reaction, asks nothing."""
    world = opened(_goliath("storm_giant"))
    second = _fight(world)
    before, wolf = world.state().hit_points.current, world.wolf_hp()
    faces[:] = [15]
    world.adjudication.rolls = _bite(world)
    _delivered(world.rig.turn("The wolf lunges at me."))
    asked = world.sequences.current(world.rig.story_id).pending_decision
    assert "Storm's Thunder" in asked.prompt
    ready = world.answer("use:storms_thunder")
    _delivered(world.resume(ready.sequence_id))
    assert world.state().hit_points.current == before - 5
    assert "1d8" in world.drawn and world.wolf_hp() == wolf - 3
    [counter] = [
        c
        for c in world.state().usage_counters or ()
        if c.counter_id.endswith("giant_ancestry")
    ]
    assert counter.expended == 1
    with world.rig.session_factory() as s:
        document = coordination.read(s, world.rig.story_id).document
    assert coordination.reaction_spent(document, world.me)
    drawn, hp = len(world.drawn), world.state().hit_points.current
    faces[:] = [15]
    world.adjudication.rolls = _bite(world, second)
    _delivered(world.rig.turn("The second wolf lunges."))
    assert world.sequences.current(world.rig.story_id) is None
    assert world.state().hit_points.current == hp - 5
    assert "1d8" not in world.drawn[drawn:] and world.wolf_hp() == wolf - 3


@pytest.mark.parametrize(
    ("chills", "slows", "to", "delivered"),
    [
        (0, 0, "D8", True),
        (2, 0, "E8", True),
        (2, 0, "D8", False),
        (1, 1, "E8", True),
        (1, 1, "D8", False),
        (0, 2, "C8", True),
    ],
)
def test_a_slowed_or_chilled_goblins_map_move_walks_its_reduced_speed(
    session_factory: Any, chills: int, slows: int, to: str, delivered: bool
) -> None:
    """The goblin's 30-ft walk on the mill yard, through the real pass and the
    map. Two Frost's Chills (cumulative) or one chill and a Slow leave 10 ft:
    G8 -> E8 (10 ft) is staged, G8 -> D8 (15 ft, staged unslowed) is refused
    with nothing changed. Two wielders' Slows still cut only 10 ft
    (equipment.md), so G8 -> C8 (20 ft) is staged."""
    from afterworlds.mapper import fixture
    from tests.pipeline.orchestrator import test_creature_move_turn as moves
    from tests.pipeline.rpg.test_m2_giant_ancestry import _chill, _slow
    from tests.pipeline.rpg.test_m2_giant_ancestry import _goliath as hero_of

    typed = selected_index()
    rig, adjudication, goblin = moves._setup(session_factory)  # noqa: SLF001
    try:
        goblin = dataclasses.replace(goblin, index=typed)
        frost = hero_of(typed, "frost_giant")
        for _ in range(chills):
            goblin = _chill(goblin, frost)
        for _ in range(slows):
            goblin = _slow(goblin, hero_of(typed, "fire_giant"))
        adjudication.goblin = goblin
        before = rig.revisions()
        adjudication.rolls = [moves._move(goblin, to)]  # noqa: SLF001
        result = rig.turn("I wait for it, sword ready.")
        if delivered:
            assert (
                result.disposition is PipelineDisposition.DELIVERED
            ), result.pipeline_error_summary
            assert moves._square(rig, fixture.GOBLIN) == to  # noqa: SLF001
        else:
            assert result.disposition is PipelineDisposition.PIPELINE_ERROR
            assert rig.revisions() == before
    finally:
        rig.orch.close()


#: B5 up to B1 then east to F1: eight straight steps, 40 ft, clear of the
#: yard's pits, barrels and walls for a 1- or 2-square token.
FORTY_FT = ("B5", "B4", "B3", "B2", "B1", "C1", "D1", "E1", "F1")
#: Two steps up, 10 ft: any Goliath's Speed covers it.
TEN_FT = ("B5", "B4", "B3")


@pytest.mark.parametrize(
    ("large", "footprint", "route", "ends", "refused"),
    [
        (False, 1, TEN_FT, "B3", None),
        (False, 1, FORTY_FT, "B5", "over"),
        (True, 1, TEN_FT, "B5", "size"),
        (False, 2, TEN_FT, "B5", "size"),
        (True, 2, FORTY_FT, "F1", None),
    ],
    ids=[
        "medium walks",
        "35 ft short of 40",
        "Large on 1 square held",
        "Medium on 2x2 held",
        "Large on 2x2 walks 45 ft",
    ],
)
def test_a_goliath_moves_on_the_map_only_at_its_token_s_size(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    large: bool,
    footprint: int,
    route: tuple[str, ...],
    ends: str,
    refused: str | None,
) -> None:
    """Delivered walks on the mill yard, the mover priced as production
    prices it (``price_character``). A standing Large Form (Speed 45) moves
    only on a 2x2 token; on a 1-square token, or a Medium Goliath on a 2x2
    one, the move is refused by name and nothing moves, however short. The
    2x2 token is built by the test (no map update makes one yet,
    ``large-form-interface.md``)."""
    from afterworlds.mapper import coords, fixture
    from afterworlds.pipeline.rpg.movement import OVER_BUDGET
    from afterworlds.pipeline.rpg.spatial_turn import WRONG_SIZE, DrawnRoute
    from tests.pipeline.orchestrator import test_spatial_turn as spatial
    from tests.pipeline.orchestrator.test_flight_certification_turn import (
        _priced_as_production,
    )
    from tests.pipeline.rpg import test_m2_species_active as active

    made = active._hero(  # noqa: SLF001
        active._index(), "goliath", sub="classes.fighter.champion"  # noqa: SLF001
    )
    hero = dataclasses.replace(
        made,
        stored=dataclasses.replace(
            made.stored, state=ancestry(made.stored.state, "stone_giant")
        ),
    )
    if large:
        start = active._trait("large_form", space_for_size=True)  # noqa: SLF001
        hero = active._after(hero, active._resolve(hero, start))  # noqa: SLF001
    snap = fixture.build()
    snap = snap.model_copy(
        update={
            "tokens": tuple(
                (
                    t.model_copy(update={"footprint": footprint})
                    if t.token_id == fixture.HERO
                    else t
                )
                for t in snap.tokens
            )
        }
    )
    monkeypatch.setattr(spatial, "srd_character", lambda: hero)
    rig = spatial._make_rig(session_factory, snap)  # noqa: SLF001
    try:
        _priced_as_production(rig)
        before = rig.revisions()
        result = rig.turn("I go.", DrawnRoute(squares=route))
        assert result.disposition is PipelineDisposition.DELIVERED
        token = rig.revisions()[-1].snapshot.token(fixture.HERO)
        assert token is not None and token.square is not None
        assert (coords.label(token.square), token.footprint) == (ends, footprint)
        told = [
            json.loads(c)["refused"] for n, c in rig.seen.writer if n == "rpg_movement"
        ]
        if refused is None:
            assert len(rig.revisions()) == len(before) + 1
        else:
            assert rig.revisions() == before
            why = WRONG_SIZE if refused == "size" else OVER_BUDGET
            assert len(told) == 1 and why in str(told[0]), told
    finally:
        rig.orch.close()


def test_a_companion_goliaths_stones_endurance_is_the_gamemasters(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    """A companion Goliath (Stone): the GameMaster decides, never the player;
    the reduced Bite and the spent use land on the companion's own row."""
    from afterworlds.models.dnd5e_state import HitPoints
    from tests.pipeline.orchestrator import test_companion_turn as party
    from tests.pipeline.orchestrator.test_m2_companion_recovery_turns import _Choices
    from tests.pipeline.orchestrator.test_m2_recovery_turns import _hero
    from tests.services.dnd5e_state.builders import legal_character

    index = selected_index()
    w = opened(_hero("classes.wizard", 3, DieSize.D6, hp=20), index)
    stone = ancestry(legal_character(index, "classes.fighter", 2), "stone_giant")
    sheet = party._companion(  # noqa: SLF001
        w, stone, hit_points=HitPoints(current=40, maximum=40, temporary=0)
    )
    hero_before = w.state()
    bite = _bite(w)[1] | {
        "creature_attack": {
            **_bite(w)[1]["creature_attack"],
            "target": {"kind": "character", "subject_id": str(sheet)},
        }
    }
    gm = _Choices(
        [_edge("begin_turn", w.foe), bite, _edge("end_turn", w.foe)],
        f"take:{hit_defense.STONE}",
    )
    party._provide(w, gm)  # noqa: SLF001
    faces[:] = [15]
    result = w.rig.turn("The wolf leaps at the Goliath.")
    assert result.disposition is PipelineDisposition.DELIVERED, (
        result.pipeline_error_summary,
        w.adjudication.raised,
    )
    asked = gm.asked()
    assert len(asked) == 1 and "[Companion choice]" in asked[0], asked
    assert "Stone's Endurance" in asked[0]
    assert w.sequences.current(w.rig.story_id) is None  # never the player's
    companion = party._sheet(w, sheet).state  # noqa: SLF001
    as_turn = dataclasses.replace(
        w.adjudication.character(), stored=party._sheet(w, sheet)  # noqa: SLF001
    )
    con = hit_defense._modifier(as_turn, AbilityScore.CONSTITUTION)  # noqa: SLF001
    assert companion.hit_points.current == 40 - max(0, 5 - (3 + con))
    [counter] = [
        c
        for c in companion.usage_counters or ()
        if c.counter_id.endswith("giant_ancestry")
    ]
    assert counter.expended == 1
    assert w.state() == hero_before
