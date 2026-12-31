"""#231 M2 S2 (party contract K-03 to K-06, A-41, A-42, A-48): a classed
companion acts in its own delivered Turn, through the orchestrator, the
real adjudication pass and the real action-resolution sequence.

The companion attacks with its own weapon and sheet; its dice are the
engine's in a player-rolled story; its Halfling Luck after a 1 is the
GameMaster's choice, asked in the same adjudication, never a Sojourner
pending interaction; its Heroic Inspiration is never offered. Its effects
land on its own sheet by compare-and-swap; the hero is untouched. Anything
outside the companion operations, a mixed Turn, or an actor that is not an
open companion of the story refuses the whole Turn before any die.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest

from afterworlds.entitlement.enums import ModelTier, PipelinePassId
from afterworlds.models.character_sheet import RpgCharacterSheetBase
from afterworlds.persistence.crud.character_sheet import create_rpg_base_sheet
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.provider._models import (
    ProviderCallResult,
    ProviderToolCallPart,
)
from afterworlds.pipeline.rpg import rerolls
from afterworlds.pipeline.rpg.caller import (
    DECIDE_CHOICE_TOOL_NAME,
    PRODUCE_ADJUDICATION_PROPOSALS_TOOL_NAME,
)
from afterworlds.services import companions
from afterworlds.services.dnd5e_state import store as state_store
from afterworlds.services.dnd5e_state.holdings import (
    Holder,
    HolderKind,
    create_item,
    items_held_by,
)
from afterworlds.services.dnd5e_state.turn import TurnCharacter
from tests.pipeline.orchestrator.test_rage_turn import _start_encounter
from tests.pipeline.orchestrator.test_reroll_turn import (
    _attacks,
    _breath_turn,
    _delivered,
    _edge,
    _ref,
    _World,
    faces,  # noqa: F401 - fixture
    opened,  # noqa: F401 - fixture
)

LUCK_AT_0 = f"{rerolls.LUCK}:0"


class _GameMaster:
    """The provider: the Turn's proposals, then each companion choice."""

    def __init__(self, rolls: list[dict[str, Any]], choice: str = LUCK_AT_0) -> None:
        self.rolls, self.choice = rolls, choice
        self.requests: list[Any] = []

    @property
    def provider_name(self) -> str:
        return "fake"

    def call(self, request: Any) -> Any:
        self.requests.append(request)
        if request.forced_tool_name == DECIDE_CHOICE_TOOL_NAME:
            part = ProviderToolCallPart(
                tool_name=DECIDE_CHOICE_TOOL_NAME,
                tool_input={"option_id": self.choice, "basis": "she is lucky"},
            )
        else:
            part = ProviderToolCallPart(
                tool_name=PRODUCE_ADJUDICATION_PROPOSALS_TOOL_NAME,
                tool_input={"rolls": self.rolls, "reasoning_note": None},
            )
        return ProviderCallResult(
            pass_id=PipelinePassId.RPG_ADJUDICATION,
            provider_name="fake",
            model_identifier="fake-model",
            model_tier=ModelTier.HAIKU,
            content_parts=[part],
            input_token_count=1,
            output_token_count=1,
            cache_read_token_count=None,
            cache_creation_token_count=None,
            cache_warmed=False,
            latency_ms=1,
        )


def _companion(world: _World, state: Any = None, **update: Any) -> UUID:
    """A registered companion: the hero's legal Halfling Wizard 3 build
    (or *state*), holding Heroic Inspiration, with its own club."""
    rig, adjudication = world.rig, world.adjudication
    state = (state or adjudication.character().stored.state).model_copy(
        update={"heroic_inspiration": True, **update}
    )
    moment = datetime(2026, 12, 29, tzinfo=UTC)
    with rig.session_factory() as s:
        base = create_rpg_base_sheet(
            s,
            RpgCharacterSheetBase(
                story_id=rig.story_id,
                character_name="Tamsin",
                created_at=moment,
                updated_at=moment,
            ),
        )
        state_store.create_character_state(
            s, base.sheet_id, state, adjudication.index.binding, now="t"
        )
        create_item(
            s,
            adjudication.index,
            Holder(HolderKind.CHARACTER, base.sheet_id),
            "equipment.weapons.club",
            equipped=True,
            now="t",
        )
        companions._append(  # noqa: SLF001 - the bind's own writer
            s,
            rig.story_id,
            base.sheet_id,
            "bound",
            {"label": "Tamsin", "zero_hit_point_treatment": "character"},
            turn_id=uuid4(),
            now="t",
        )
        s.commit()
    hero_loader = adjudication._subject  # noqa: SLF001

    def read(story: UUID, ref: Any) -> Any:
        if ref.kind != "character" or ref.subject_id != base.sheet_id:
            return hero_loader(story, ref)
        with rig.session_factory() as s:
            stored = state_store.get_character(s, base.sheet_id)
            items = items_held_by(s, Holder(HolderKind.CHARACTER, base.sheet_id))
            found = companions.companion_of(s, base.sheet_id)
        assert stored is not None
        return TurnCharacter(
            stored,
            (),
            items,
            adjudication.index,
            zero_hit_point_treatment=None if found is None else found.treatment,
        )

    adjudication.service._subject_loader = read  # noqa: SLF001
    world.companion_read = read  # type: ignore[attr-defined]
    return base.sheet_id


def _provide(world: _World, gm: _GameMaster) -> None:
    service = world.adjudication.service

    def adjudicate(ctx: Any, state: Any, sheet: Any, dice: Any, **kw: Any) -> Any:
        kw["provider"] = gm
        try:
            return service.adjudicate(ctx, state, sheet, dice, **kw)
        except Exception as exc:
            world.adjudication.raised.append(exc)
            raise

    world.adjudication.adjudicate = adjudicate  # type: ignore[method-assign]


def _club_of(world: _World, sheet: UUID, actor: UUID | None) -> dict[str, Any]:
    with world.rig.session_factory() as s:
        [club] = items_held_by(s, Holder(HolderKind.CHARACTER, sheet))
    roll = {
        "check_label": "Club attack",
        "subsystem_tag": "attack",
        "visibility": "shown",
        "operation": "weapon_attack",
        "weapon_attack": {
            "weapon_item_id": str(club.item_id),
            "target": _ref(world.foe),
            "range": "within_reach",
            "cover": "none",
            "attacker_light": "bright",
            "target_light": "bright",
            "hands": {
                "held": [{"item_id": str(club.item_id), "hands": 1}],
                "free_hands": 1,
            },
        },
    }
    if actor is not None:
        roll["actor"] = {"kind": "character", "subject_id": str(actor)}
    return roll


def _as(roll: dict[str, Any], actor: UUID) -> dict[str, Any]:
    return {**roll, "actor": {"kind": "character", "subject_id": str(actor)}}


def _turn(world: _World) -> Any:
    return world.rig.turn("Tamsin swings at the wolf.")


def _sheet(world: _World, sheet: UUID) -> Any:
    with world.rig.session_factory() as s:
        stored = state_store.get_character(s, sheet)
    assert stored is not None
    return stored


def test_a_companions_attack_is_the_gamemasters_and_lands_on_its_own_sheet(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    """In a player-rolled story the companion's d20 is the engine's (no
    pause); its 1 offers Luck, which the GameMaster takes in the same
    adjudication; Heroic Inspiration is never offered and stays held. The
    reroll hits; the wolf is damaged; the hero is untouched."""
    world = opened(_player=True)
    sheet = _companion(world)
    hero_before = world.adjudication.character().stored
    companion_before = _sheet(world, sheet)
    gm = _GameMaster(
        [
            _as(_edge("begin_turn", _companion_ref(sheet)), sheet),
            _club_of(world, sheet, sheet),
        ]
    )
    _provide(world, gm)
    faces[:] = [1, 18]
    wolf_before = world.wolf_hp()
    result = _delivered(_turn(world))
    assert world.sequences.current(world.rig.story_id) is None  # never paused
    choices = [r for r in gm.requests if r.forced_tool_name == DECIDE_CHOICE_TOOL_NAME]
    assert len(choices) == 1
    asked = choices[0].rendered_blocks[-1].text
    assert "[Companion choice]" in asked and str(sheet) in asked
    assert "Heroic Inspiration" not in asked
    assert world.wolf_hp() < wolf_before
    hero_after = world.adjudication.character().stored
    assert hero_after.revision == hero_before.revision
    after = _sheet(world, sheet)
    assert after.state.heroic_inspiration is True  # never spent (A-48)
    assert after.revision >= companion_before.revision
    assert str(sheet) not in (result.delivered_output or "")


def test_a_dying_companions_death_save_lands_on_its_own_sheet(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    """K-04, K-13: its turn begins with its own death save (treated like a
    character); the GameMaster takes its Luck on the 1; the 20 regains 1 Hit
    Point on the companion's sheet. Every effect is addressed to it: the
    hero's sheet and revision are untouched."""
    from afterworlds.models.dnd5e_state import DeathState, HitPoints

    world = opened(_player=True)
    sheet = _companion(
        world,
        hit_points=HitPoints(current=0, maximum=7, temporary=0),
        death_state=DeathState(successes=0, failures=0, stable=False, dead=False),
    )
    hero_before = world.adjudication.character().stored
    gm = _GameMaster([_as(_edge("begin_turn", _companion_ref(sheet)), sheet)])
    _provide(world, gm)
    faces[:] = [1, 20]
    _delivered(_turn(world))
    after = _sheet(world, sheet).state
    assert after.hit_points.current == 1, after.hit_points
    assert after.heroic_inspiration is True
    hero_after = world.adjudication.character().stored
    assert hero_after.revision == hero_before.revision
    assert hero_after.state == hero_before.state


@pytest.mark.parametrize("stale", [False, True])
def test_the_hero_pauses_after_a_companions_turn_and_nothing_runs_twice(
    opened: Any, faces: list[int], stale: bool  # noqa: F811
) -> None:
    """K-06 (P-PAUSE-01 b, backend dice): one Turn carries the companion's
    turn (its club shows 1; the GameMaster takes its Luck) and then a
    GameMaster wyrmling's, whose Acid Breath forces the hero's save. The
    hero's shown 1 pauses for the Sojourner's own Luck; nothing of the
    companion's is a pending interaction. The resume (the durable replay,
    ``sequence._replay``) folds the companion's operation from its record:
    no second club die, damage die or GameMaster question; the wolf is
    damaged once. ``stale`` (P-RES-01): the companion's sheet moves before
    the answer, so the resume is refused before any die, nothing written."""
    world = opened()
    sheet = _companion(world)
    companion = _companion_ref(sheet)
    # A delivered Turn begins at most one actor turn (U-1 is not lifted): the
    # companion's turn begins in a Turn of its own, and the paused Turn ends
    # it and begins the wyrmling's.
    _provide(world, _GameMaster([_as(_edge("begin_turn", companion), sheet)]))
    _delivered(_turn(world))
    gm = _GameMaster(
        [
            _club_of(world, sheet, sheet),
            _as(_edge("end_turn", companion), sheet),
            *_breath_turn(world, "shown")[:2],
        ]
    )
    _provide(world, gm)
    faces[:] = [1, 18, 1, 20]  # wren's 1, its reroll; the hero's 1, its reroll
    wolf_before = world.wolf_hp()
    hero_hp = world.adjudication.character().stored.state.hit_points.current
    _delivered(world.rig.turn("Tamsin swings; the wyrmling breathes."))

    def asked() -> int:
        return sum(r.forced_tool_name == DECIDE_CHOICE_TOOL_NAME for r in gm.requests)

    view = world.sequences.current(world.rig.story_id)
    assert view is not None and view.pending_decision is not None, world.drawn
    assert [o.option_id for o in view.pending_decision.options] == [
        LUCK_AT_0,
        rerolls.KEEP,
    ]
    assert str(sheet) not in view.pending_decision.prompt
    assert asked() == 1  # wren's Luck, the GameMaster's, in the same adjudication
    drawn = list(world.drawn)  # type: ignore[attr-defined]
    if stale:
        moved = _sheet(world, sheet)
        with world.rig.session_factory() as s:
            state_store.save_state(
                s,
                "character",
                sheet,
                moved.state.model_copy(update={"heroic_inspiration": False}),
                expected_revision=moved.revision,
                expected_binding=moved.binding,
                now="t",
            )
            s.commit()
        hp_paused = world.wolf_hp()
        try:
            ready = world.answer(LUCK_AT_0)
        except Exception:  # noqa: BLE001 - refused at the answer is as good
            ready = None
        if ready is not None:
            again = world.resume(ready.sequence_id)
            assert again.disposition is not PipelineDisposition.DELIVERED
        assert world.drawn == drawn  # type: ignore[attr-defined]
        assert world.wolf_hp() == hp_paused
        assert asked() == 1
        return
    ready = world.answer(LUCK_AT_0)
    _delivered(world.resume(ready.sequence_id))
    assert asked() == 1, "the GameMaster was asked again on resume"
    after = list(world.drawn)  # type: ignore[attr-defined]
    assert after[: len(drawn)] == drawn
    # Only the hero's reroll and the breath's later dice are new: no club die.
    assert after[len(drawn) :].count("1d20") == 1, after
    assert "1d4" not in after[len(drawn) :], after
    assert world.wolf_hp() < wolf_before
    hits = [a for a in _attacks(world, ready.sequence_id) if a.get("hit") is True]
    assert len(hits) == 1
    assert world.adjudication.character().stored.state.hit_points.current < hero_hp
    assert world.sequences.current(world.rig.story_id) is None


def test_a_companions_rest_is_its_own_episode(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    """A-20 (P-REST-01): in its own Turn the companion starts a Short Rest
    on its own sheet, named as the rest's subject (rest.py's interface, with
    the hero as the Turn's character); the hero's rest anchors and revision
    are untouched. Unnamed, the rest would be the hero's: refused before any
    die."""
    from tests.pipeline.orchestrator.test_rage_turn import _rest

    world = opened()
    sheet = _companion(world)
    hero_before = world.adjudication.character().stored
    unnamed = _as(_rest("start", rest="short"), sheet)
    _provide(world, _GameMaster([unnamed]))
    refused = _turn(world)
    assert refused.disposition is not PipelineDisposition.DELIVERED
    assert "names it as its subject" in (refused.pipeline_error_summary or "")
    own = {**unnamed, "subject": {"kind": "character", "subject_id": str(sheet)}}
    _provide(world, _GameMaster([own]))
    _delivered(_turn(world))
    assert _sheet(world, sheet).state.rest_anchors.episode is not None
    hero_after = world.adjudication.character().stored
    assert hero_after.revision == hero_before.revision
    assert hero_after.state.rest_anchors.episode is None
    assert world.drawn == []  # type: ignore[attr-defined]


def _companion_ref(sheet: UUID) -> Any:
    from afterworlds.models.dnd5e_state import SubjectReference

    return SubjectReference(kind="character", subject_id=sheet)


def _order(world: _World) -> list[tuple[str, str]]:
    import sqlalchemy as sa

    from afterworlds.persistence.orm.dnd5e_state import RpgTurnEdgeORM

    with world.rig.session_factory() as s:
        edges = s.scalars(
            sa.select(RpgTurnEdgeORM).where(
                RpgTurnEdgeORM.story_id == str(world.rig.story_id),
                RpgTurnEdgeORM.kind == "start_encounter",
            )
        ).all()
    return [
        (e["subject"]["kind"], e["subject"]["subject_id"])
        for edge in edges
        for e in (edge.payload or {})["order"]
    ]


@pytest.mark.parametrize("registered", [True, False])
def test_an_encounter_admits_the_hero_and_open_companions_only(
    opened: Any, faces: list[int], registered: bool  # noqa: F811
) -> None:
    """K-07 (A-11, A-12): the hero's Turn starts a fight with its open
    companion among the combatants, each rolling its own Initiative; a
    character outside the party is refused before any die."""
    world = opened()
    sheet = _companion(world)
    if not registered:
        with world.rig.session_factory() as s:
            s.execute(
                companions.RpgCompanionEventORM.__table__.delete().where(  # type: ignore[attr-defined]
                    companions.RpgCompanionEventORM.sheet_id == str(sheet)
                )
            )
            s.commit()
    _provide(
        world,
        _GameMaster([_start_encounter(world.me, _companion_ref(sheet), world.foe)]),
    )
    faces[:] = [12, 9, 4]
    result = _turn(world)
    if registered:
        assert (
            result.disposition is PipelineDisposition.DELIVERED
        ), result.pipeline_error_summary
        assert set(_order(world)) == {
            ("character", str(world.me.subject_id)),
            ("character", str(sheet)),
            ("creature", str(world.wolf)),
        }
        return
    assert result.disposition is not PipelineDisposition.DELIVERED
    assert "a companion in the party" in (result.pipeline_error_summary or "")
    assert world.drawn == []  # type: ignore[attr-defined]
    assert _order(world) == []


@pytest.mark.parametrize("visibility", ["shown", "hidden"])
def test_a_companions_persistent_rage_is_answered_by_the_gamemaster(
    opened: Any, faces: list[int], visibility: str  # noqa: F811
) -> None:
    """A-14, A-41 (Owner's companion policy): the hero's Turn starts a
    fight with a companion Barbarian 15 whose Rages are spent. Its
    Persistent Rage regain at Initiative is the GameMaster's, asked once in
    the same adjudication, privately, shown or hidden; the Sojourner is
    never prompted and the Turn never pauses. The uses come back on the
    companion's sheet only."""
    from tests.services.dnd5e_state.builders import legal_character

    world = opened()
    index = world.adjudication.index
    base = legal_character(index, "classes.barbarian", 15)
    state = base.model_copy(
        update={
            "usage_counters": tuple(
                (
                    c.model_copy(update={"expended": 2})
                    if c.entitlement_key == "rages"
                    else c
                )
                for c in base.usage_counters or ()
            )
        }
    )
    sheet = _companion(world, state)
    hero_before = world.adjudication.character().stored
    gm = _GameMaster(
        [
            {
                **_start_encounter(world.me, _companion_ref(sheet), world.foe),
                "visibility": visibility,
            }
        ],
        choice="regain_rage",
    )
    _provide(world, gm)
    faces[:] = [12, 9, 4]
    _delivered(_turn(world))
    assert world.sequences.current(world.rig.story_id) is None  # never paused
    choices = [r for r in gm.requests if r.forced_tool_name == DECIDE_CHOICE_TOOL_NAME]
    assert len(choices) == 1, len(choices)
    assert str(sheet) in choices[0].rendered_blocks[-1].text
    [rages] = [
        c
        for c in _sheet(world, sheet).state.usage_counters
        if c.entitlement_key == "rages"
    ]
    assert rages.expended == 0
    hero_after = world.adjudication.character().stored
    assert hero_after.state.usage_counters == hero_before.state.usage_counters


@pytest.mark.parametrize(
    "case",
    [
        "mixed",
        "unopened_operation",
        "hero_as_actor",
        "unregistered",
        "released",
        "edge_in_hero_turn",
    ],
)
def test_an_unusable_companion_turn_is_refused_before_any_die(
    opened: Any, faces: list[int], case: str  # noqa: F811
) -> None:
    world = opened()
    sheet = _companion(world)
    hero = world.rig.sheet.sheet_id
    attack = _club_of(world, sheet, sheet)
    rolls: list[dict[str, Any]] = {
        "mixed": [_edge("begin_turn", world.me), attack],
        "unopened_operation": [
            attack,
            {
                "check_label": "First aid",
                "subsystem_tag": "help",
                "visibility": "shown",
                "operation": "stabilize",
                "subject": _ref(world.foe),
                "actor": attack["actor"],
            },
        ],
        "hero_as_actor": [_as(_club_of(world, hero, None), hero)],
        "unregistered": [attack],
        "released": [attack],
        "edge_in_hero_turn": [_edge("begin_turn", _companion_ref(sheet))],
    }[case]
    if case == "unregistered":
        with world.rig.session_factory() as s:
            s.execute(
                companions.RpgCompanionEventORM.__table__.delete().where(  # type: ignore[attr-defined]
                    companions.RpgCompanionEventORM.sheet_id == str(sheet)
                )
            )
            s.commit()
    if case == "released":
        with world.rig.session_factory() as s:
            companions._append(  # noqa: SLF001
                s, world.rig.story_id, sheet, "released", {}, turn_id=uuid4(), now="t"
            )
            s.commit()
    _provide(world, _GameMaster(rolls))
    before = _sheet(world, sheet).revision
    result = _turn(world)
    assert result.disposition is not PipelineDisposition.DELIVERED
    expected = {
        "mixed": "a Turn of their own",
        "unopened_operation": "cannot take stabilize yet",
        "hero_as_actor": companions.NOT_A_COMPANION,
        "unregistered": companions.NOT_A_COMPANION,
        "released": companions.NOT_A_COMPANION,
        "edge_in_hero_turn": "begins and ends in a Turn of its own",
    }[case]
    assert expected in (
        result.pipeline_error_summary or ""
    ), result.pipeline_error_summary
    assert world.drawn == []  # type: ignore[attr-defined]
    assert _sheet(world, sheet).revision == before
