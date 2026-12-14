"""CRD Issue 15d (#231 M1): Heroic Inspiration and Halfling Luck on ordinary
delivered Turns, through the orchestrator, the real adjudication pass and the
real action-resolution sequence (ADR-015b Group 3 post-roll amendment).

A shown roll of a holder's die pauses right after the die for the player's
choice; the resume delivers the composed result once, with the original die
kept in the audit and never proved alone as the outcome. Hidden, nothing is
asked or told: Luck is taken, Heroic Inspiration saved without a standing
preference. Untyped, Luck refuses before any die; typed, it plays.

Authority: the recorded, selected release (C23), its reroll facts checked to
be exactly C23's (``typed_index``).
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any
from uuid import UUID

import pytest
import sqlalchemy as sa

from afterworlds.entitlement.enums import RuntimeAccessPath
from afterworlds.ingestion.mechanical.representation import (
    MovementMode,
    fact_from_payload,
)
from afterworlds.models.dnd5e_state import (
    ConditionInstance,
    ConditionKind,
    CreatureState,
    DeathState,
    GrantSource,
    HitPoints,
    OriginSelection,
    SpeedGrant,
    SubjectReference,
    ZeroHitPointTreatment,
)
from afterworlds.models.enums import DiceHandling, RpgInteractionPhase
from afterworlds.models.rpg import (
    DiceResult,
    MechanicalDecisionSubmission,
    PhysicalAggregateRollSubmission,
    PlayerRollTermResult,
    RawPlayerRollSubmission,
)
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import rerolls
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.dice import SystemRandomDiceService
from afterworlds.pipeline.rpg.roll_evidence import (
    EvidenceBasis,
    RollEvidenceState,
    read_turn_roll_evidence,
)
from afterworlds.pipeline.rpg.sequence import (
    ActionResolutionService,
    PendingRollInvalidAggregateError,
)
from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
from afterworlds.services.dnd5e_state import coordination, holdings, validation
from afterworlds.services.dnd5e_state import store as state_store
from afterworlds.services.dnd5e_state.holdings import (
    Holder,
    HolderKind,
    create_item,
    items_held_by,
)
from afterworlds.services.dnd5e_state.turn import TurnCharacter, TurnCreature
from tests.ingestion.mechanical.test_retaliation_and_reroll_facts import (
    INSPIRATION_REROLL,
    INSPIRATION_SPENT,
    LUCK,
    ONE_DIE,
)
from tests.pipeline.orchestrator import test_spatial_turn as spatial
from tests.pipeline.orchestrator.test_rage_turn import _json, _start_encounter
from tests.pipeline.rpg.test_adjudication_service import _FakeProvider
from tests.pipeline.rpg.test_rage import _with_facts, selected_index
from tests.rpg_characters import srd_character
from tests.services.dnd5e_state.builders import legal_character

LUCK_AT_0 = f"{rerolls.LUCK}:0"
HEROIC_AT_0 = f"{rerolls.HEROIC}:0"


_C23 = {
    rerolls.LUCK_TRAIT: (LUCK,),
    ("play.d20_tests", rerolls.HEROIC): (INSPIRATION_REROLL, INSPIRATION_SPENT),
    ("play.d20_tests", "rerolls"): (ONE_DIE,),
}


def typed_index(base: Any = None) -> Any:
    """*base* (the selected release by default), unchanged, once its recorded
    reroll facts are checked to be exactly C23's."""
    base = base or selected_index()
    recorded = {
        part: tuple(f.fact for f in base.component(*part).facts) for part in _C23
    }
    assert recorded == {
        part: tuple(map(fact_from_payload, payloads)) for part, payloads in _C23.items()
    }
    return base


def untyped_index() -> Any:
    """The selected release with the three reroll components stripped of facts."""
    return _with_facts({part: () for part in _C23})


def _d20(*keys: str) -> tuple[tuple[str, str], ...]:
    return tuple(("play.d20_tests", k) for k in keys)


class _Pass:
    """The real adjudication pass (provider stubbed); the character is read
    from the store under *index*, as production's readers do."""

    def __init__(self, factory: Any, index: Any) -> None:
        self._factory, self.index = factory, index
        self.rolls: list[dict[str, Any]] = []
        self.raised: list[Exception] = []
        self.sheet_id: UUID | None = None
        self.service = RpgAdjudicationPassService(
            adapter=D20RulesSystemAdapter(),
            subject_loader=self._subject,
            coordination_loader=self._coordination,
            bounded_loader=lambda _story, _ref: [],
            aura_loader=lambda _story: [],
        )

    def _coordination(self, story_id: UUID) -> Any:
        with self._factory() as s:
            return coordination.read(s, story_id)

    def character(self) -> TurnCharacter:
        assert self.sheet_id is not None
        with self._factory() as s:
            stored = state_store.get_character(s, self.sheet_id)
            assert stored is not None
            items = items_held_by(s, Holder(HolderKind.CHARACTER, self.sheet_id))
        ready = validation.validate_character(
            self.index, stored.state
        ) + validation.character_readiness(self.index, stored.state)
        return TurnCharacter(stored, ready, items, self.index)

    def _subject(self, _story: UUID, ref: Any) -> Any:
        if ref.kind == "character":
            return self.character()
        with self._factory() as s:
            stored = state_store.get_creature(s, ref.subject_id)
        assert stored is not None
        return TurnCreature(stored, (), (), self.index)

    def is_adjudicable(self, sheet: Any) -> bool:
        return D20RulesSystemAdapter().is_adjudicable(sheet)

    def adjudicate(self, ctx: Any, state: Any, sheet: Any, dice: Any, **kw: Any) -> Any:
        kw["provider"] = _FakeProvider(self.rolls)
        try:
            return self.service.adjudicate(ctx, state, sheet, dice, **kw)
        except Exception as exc:
            self.raised.append(exc)
            raise

    def prepare_turn(self, *args: Any, **kw: Any) -> Any:
        return self.service.prepare_turn(*args, **kw)

    def resolve_turn(self, *args: Any, **kw: Any) -> Any:
        return self.service.resolve_turn(*args, **kw)


class _World:
    def __init__(self, rig: Any, adjudication: _Pass, wolf: UUID) -> None:
        self.rig, self.adjudication, self.wolf = rig, adjudication, wolf
        self.sequences: ActionResolutionService

    @property
    def me(self) -> SubjectReference:
        return SubjectReference(kind="character", subject_id=self.rig.sheet.sheet_id)

    @property
    def foe(self) -> SubjectReference:
        return SubjectReference(kind="creature", subject_id=self.wolf)

    def state(self) -> Any:
        return self.adjudication.character().stored.state

    def wolf_hp(self) -> int:
        with self.rig.session_factory() as s:
            stored = state_store.get_creature(s, self.wolf)
        assert stored is not None and stored.state.hit_points is not None
        return stored.state.hit_points.current

    def resume(self, sequence_id: UUID) -> Any:
        return self.rig.orch.orchestrate_rpg_resume(
            self.rig.story_id,
            self.rig.node_id,
            sequence_id,
            access_path=RuntimeAccessPath.HOSTED,
            sojourner_id=spatial.SOJOURNER,
        )

    def answer(self, option_id: str) -> Any:
        view = self.sequences.current(self.rig.story_id)
        assert view is not None and view.pending_decision is not None
        decision = view.pending_decision
        return self.sequences.submit_decision(
            MechanicalDecisionSubmission(
                decision_request_id=decision.decision_request_id,
                expected_decision_revision=decision.decision_revision,
                option_id=option_id,
            )
        )

    def report(self, *values: int) -> Any:
        view = self.sequences.current(self.rig.story_id)
        assert view is not None and view.pending_roll is not None
        pending = view.pending_roll
        [term] = pending.terms
        return self.sequences.consume_roll(
            RawPlayerRollSubmission(
                source="physical_self_report",
                pending_roll_request_id=pending.pending_roll_request_id,
                expected_instruction_revision=pending.instruction_revision,
                term_results=(
                    PlayerRollTermResult(term_id=term.term_id, values=values),
                ),
            )
        )


@pytest.fixture()
def faces(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    """Backend dice: each d20 drawn takes the next queued face (15 once the
    queue is empty), every other die 3. Each expression is recorded on
    ``drawn``."""
    queue: list[int] = []
    others: list[int] = []  # other dice's faces, 3 once empty (``_World.others``)

    def roll(self: object, expression: str) -> DiceResult:
        queue_drawn.append(expression)
        count, _, rest = expression.partition("d")
        if rest.startswith("20"):
            raw = tuple(queue.pop(0) if queue else 15 for _ in range(int(count)))
            chosen = min(raw) if "kl" in rest else max(raw)
        else:
            raw = tuple(others.pop(0) if others else 3 for _ in range(int(count)))
            chosen = sum(raw)
        return DiceResult(expression=expression, raw_rolls=raw, chosen=chosen)

    queue_drawn: list[str] = []
    monkeypatch.setattr(SystemRandomDiceService, "roll", roll)
    monkeypatch.setattr(_World, "drawn", queue_drawn, raising=False)
    monkeypatch.setattr(_World, "others", others, raising=False)
    return queue


def _world(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    *,
    index: Any = None,
    species: str | None = "halfling",
    **update: Any,
) -> _World:
    index = index or typed_index()
    player = update.pop("_player", False)
    state = legal_character(index, "classes.wizard", 3)
    if species is not None:
        # The builder's Elf, swapped: none of its Elf-sourced grants kept.
        key = f"character_origins.{species}"
        update["species"] = OriginSelection(record_key=key)
        for name in type(state).model_fields:
            held = getattr(state, name)
            if isinstance(held, tuple) and any(hasattr(g, "source") for g in held):
                update[name] = tuple(
                    g
                    for g in held
                    if getattr(g, "source", None) is None
                    or g.source.record_key != "character_origins.elf"
                )
        update["speeds"] += (
            SpeedGrant(
                mode=MovementMode.WALK,
                feet=30,
                source=GrantSource(record_key=key, component_key="speed"),
            ),
        )
    hero = srd_character(state.model_copy(update=update), index=index)
    monkeypatch.setattr(spatial, "srd_character", lambda: hero)
    monkeypatch.setattr(holdings, "require_current", lambda *_a, **_k: None)
    monkeypatch.setattr(holdings, "authority_index", lambda *_a, **_k: index)
    adjudication = _Pass(session_factory, index)
    _RAISED[:] = [adjudication.raised]
    rig = spatial._make_rig(session_factory, adjudication=adjudication)
    adjudication.sheet_id = rig.sheet.sheet_id
    wolf_state = CreatureState(
        template_record_key="animals.wolf",
        hit_points=HitPoints(current=40, maximum=40, temporary=0),
        conditions=(),
        active_effects=(),
        death_state=DeathState(successes=0, failures=0, stable=False, dead=False),
        zero_hit_point_treatment=ZeroHitPointTreatment(subject="monster"),
    )
    with session_factory() as s:
        wolf = state_store.create_creature(
            s, rig.story_id, "Wolf", wolf_state, index.binding, now="t"
        ).creature_id
        create_item(
            s,
            index,
            Holder(HolderKind.CHARACTER, rig.sheet.sheet_id),
            "equipment.weapons.club",
            equipped=True,
            now="t",
        )
        s.commit()
    session_state = rig.orch._rpg_session_resolver(rig.story_id)  # noqa: SLF001
    if player:
        session_state = session_state.model_copy(
            update={"dice_handling": DiceHandling.PLAYER_ROLLS}
        )

    def current(_story: UUID) -> tuple[Any, TurnCharacter]:
        return session_state, adjudication.character()

    rig.orch._rpg_session_sheet_resolver = current  # noqa: SLF001
    made = _World(rig, adjudication, wolf)
    made.sequences = ActionResolutionService(
        adjudication,  # type: ignore[arg-type]
        D20RulesSystemAdapter(),
        SystemRandomDiceService(),
        session_factory,
        current,
    )
    rig.orch._rpg_sequence_service = made.sequences  # noqa: SLF001
    return made


@pytest.fixture()
def opened(session_factory: Any, monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    worlds: list[_World] = []

    def open_(**kw: Any) -> _World:
        worlds.append(_world(session_factory, monkeypatch, **kw))
        return worlds[-1]

    yield open_
    for w in worlds:
        w.rig.orch.close()


def _ref(who: SubjectReference) -> dict[str, str]:
    return {"kind": who.kind, "subject_id": str(who.subject_id)}


def _edge(operation: str, who: SubjectReference) -> dict[str, Any]:
    return {
        "check_label": "Turn",
        "subsystem_tag": "turn",
        "visibility": "shown",
        "operation": operation,
        "subject": _ref(who),
    }


def _club(world: _World, visibility: str = "shown") -> dict[str, Any]:
    [club] = world.adjudication.character().items
    return {
        "check_label": "Club attack",
        "subsystem_tag": "attack",
        "visibility": visibility,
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


def _attack_turn(world: _World, visibility: str = "shown") -> list[dict[str, Any]]:
    return [_edge("begin_turn", world.me), _club(world, visibility)]


def _audit(world: _World) -> list[Any]:
    return sorted(spatial._audit_rows(world.rig), key=lambda r: r.global_sequence)


def _records(world: _World, sequence_id: UUID) -> list[dict[str, Any]]:
    with world.rig.session_factory() as s:
        raw = s.execute(
            sa.text(
                "SELECT records_json FROM action_resolution_sequences"
                " WHERE sequence_id = :q"
            ),
            {"q": str(sequence_id)},
        ).scalar_one()
    return list(json.loads(raw))


def _evidence(world: _World) -> list[Any]:
    turns = {r.turn_id for r in _audit(world)}
    with world.rig.session_factory() as s:
        return [
            e
            for t in sorted(turns)
            for e in read_turn_roll_evidence(
                s, story_id=world.rig.story_id, turn_id=UUID(t)
            )
        ]


_RAISED: list[list[Exception]] = []


def _delivered(result: Any) -> Any:
    causes = [repr(e.__cause__ or e) for raised in _RAISED for e in raised]
    assert result.disposition is PipelineDisposition.DELIVERED, (
        result.pipeline_error_summary,
        causes,
    )
    return result


def _attacks(world: _World, sequence_id: UUID) -> list[dict[str, Any]]:
    return [
        {**json.loads(r["modifiers_json"]), "record_total": r["total"]}
        for r in _records(world, sequence_id)
        if json.loads(r["modifiers_json"]).get("operation") == "weapon_attack"
    ]


# -- Luck and Heroic Inspiration on a shown attack, delivered ----------------


@pytest.mark.parametrize(
    ("species", "inspired", "first", "option"),
    [
        pytest.param("halfling", False, 1, LUCK_AT_0, id="luck"),
        pytest.param("human", True, 4, HEROIC_AT_0, id="heroic-inspiration"),
    ],
)
def test_a_shown_attack_pauses_after_the_die_and_the_resume_delivers_the_reroll(
    opened: Any,
    faces: list[int],
    species: str,
    inspired: bool,
    first: int,
    option: str,
) -> None:
    world = opened(species=species, heroic_inspiration=inspired)
    faces[:] = [first, 15]
    world.adjudication.rolls = _attack_turn(world)
    _delivered(world.rig.turn("I swing my club at the wolf."))
    # The die is drawn and the question asked; nothing lands or is audited.
    assert world.drawn == ["1d20"]
    assert world.wolf_hp() == 40 and _audit(world) == []
    view = world.sequences.current(world.rig.story_id)
    assert view is not None and view.pending_decision is not None
    assert [o.option_id for o in view.pending_decision.options] == [
        option,
        rerolls.KEEP,
    ]
    asked = view.pending_decision.prompt.lower()
    assert f"shows {first}." in asked and "13" not in asked  # no target
    ready = world.answer(option)
    assert ready.interaction_phase is RpgInteractionPhase.READY_FOR_NARRATION
    resumed = _delivered(world.resume(ready.sequence_id))
    # The new die is drawn once, after the answer; the club's damage die is
    # never asked about (Heroic Inspiration is spent, Luck is d20 only).
    assert world.drawn == ["1d20", "1d20", "1d4"], world.drawn
    assert world.wolf_hp() < 40
    [attack] = _attacks(world, ready.sequence_id)
    assert attack["hit"] is True
    # Exactly one expenditure, in the operation's record, applied once.
    spent = [
        e
        for r in _records(world, ready.sequence_id)
        for e in r["sheet_effects"]
        if e["target"] == "heroic_inspiration"
    ]
    assert len(spent) == (1 if inspired else 0)
    assert world.state().heroic_inspiration is False
    # The original die stays in the audit beside its reroll; neither is proved
    # alone as the roll's outcome, so no stale miss is answered.
    raws = [json.loads(r.raw_rolls_json) for r in _audit(world) if r.expression]
    assert [first] in raws and [15] in raws
    unproved = (RollEvidenceState.UNVERIFIED, EvidenceBasis.UNPROVABLE_SHAPE)
    judged = [(e.state, e.basis, e.facts) for e in _evidence(world)]
    assert [j[:2] for j in judged[:2]] == [unproved, unproved], judged
    assert judged[2][0] is RollEvidenceState.PUBLIC, judged  # the damage die
    # The Writer is told the hit the composed roll made, not the first die's.
    [told] = [
        v
        for v in resumed.rpg_adjudication_result.writer_views
        if v.check_label == "Club attack"
    ]
    assert told.outcome == "success" and told.total == attack["record_total"], told
    # A replayed resume is refused, not applied twice.
    again = world.resume(ready.sequence_id)
    assert again.disposition is PipelineDisposition.PIPELINE_ERROR
    assert world.drawn == ["1d20", "1d20", "1d4"]


def test_a_stale_answer_and_a_failed_delivery_neither_reroll_nor_spend_twice(
    opened: Any, faces: list[int]
) -> None:
    from afterworlds.pipeline.rpg.models import ActionResolutionError

    world = opened(species="human", heroic_inspiration=True)
    faces[:] = [4, 15]
    world.adjudication.rolls = _attack_turn(world)
    _delivered(world.rig.turn("I swing my club at the wolf."))
    view = world.sequences.current(world.rig.story_id)
    assert view is not None and view.pending_decision is not None
    stale = view.pending_decision
    ready = world.answer(HEROIC_AT_0)
    drawn = list(world.drawn)
    # The same answer again (a retried request) is refused and draws nothing.
    with pytest.raises(ActionResolutionError):
        world.sequences.submit_decision(
            MechanicalDecisionSubmission(
                decision_request_id=stale.decision_request_id,
                expected_decision_revision=stale.decision_revision,
                option_id=HEROIC_AT_0,
            )
        )
    assert world.drawn == drawn
    # A failed narration rolls the delivery back: nothing spent or landed.
    writer = world.rig.orch._writer_service  # noqa: SLF001
    writer.raise_exc = RuntimeError("writer down")
    failed = world.resume(ready.sequence_id)
    assert failed.disposition is PipelineDisposition.PIPELINE_ERROR
    assert world.state().heroic_inspiration is True
    assert world.wolf_hp() == 40 and _audit(world) == []
    # The retry delivers the same dice once, with one expenditure.
    writer.raise_exc = None
    _delivered(world.resume(ready.sequence_id))
    assert world.drawn == drawn
    assert world.state().heroic_inspiration is False
    assert world.wolf_hp() < 40
    spent = [
        e
        for r in _records(world, ready.sequence_id)
        for e in r["sheet_effects"]
        if e["target"] == "heroic_inspiration"
    ]
    assert len(spent) == 1


def test_heroic_inspiration_rerolls_a_damage_die(opened: Any, faces: list[int]) -> None:
    """Any die (``playing-the-game.md``:419): the d20 is kept, then the
    club's 1 is rerolled to 4."""
    world = opened(species="human", heroic_inspiration=True)
    faces[:] = [15]
    world.others[:] = [1, 4]
    world.adjudication.rolls = _attack_turn(world)
    _delivered(world.rig.turn("I swing my club at the wolf."))
    ready = world.answer(rerolls.KEEP)  # the d20's question
    assert ready.pending_decision is not None
    assert "d4 shows 1" in ready.pending_decision.prompt
    assert [o.option_id for o in ready.pending_decision.options] == [
        HEROIC_AT_0,
        rerolls.KEEP,
    ]
    ready = world.answer(HEROIC_AT_0)
    assert ready.interaction_phase is RpgInteractionPhase.READY_FOR_NARRATION
    _delivered(world.resume(ready.sequence_id))
    assert world.drawn == ["1d20", "1d4", "1d4"], world.drawn
    raws = [json.loads(r.raw_rolls_json) for r in _audit(world) if r.expression]
    assert [1] in raws and [4] in raws, raws
    [attack] = _attacks(world, ready.sequence_id)
    assert attack["damage"]["taken"] == 4 - 1, attack  # the reroll's 4, Strength 8
    assert world.wolf_hp() == 40 - 3
    assert world.state().heroic_inspiration is False


def test_luck_rerolls_a_death_save(opened: Any, faces: list[int]) -> None:
    """A dying Halfling's turn begins with its death save (a saving throw,
    so a D20 Test): the 1 is rerolled to 20, which regains 1 Hit Point."""
    from afterworlds.models.dnd5e_state import DeathState as Death

    world = opened(
        hit_points=HitPoints(current=0, maximum=7, temporary=0),
        death_state=Death(successes=0, failures=0, stable=False, dead=False),
    )
    faces[:] = [1, 20]
    world.adjudication.rolls = [_edge("begin_turn", world.me)]
    _delivered(world.rig.turn("I fight to stay alive."))
    view = world.sequences.current(world.rig.story_id)
    assert view is not None and view.pending_decision is not None
    assert [o.option_id for o in view.pending_decision.options] == [
        LUCK_AT_0,
        rerolls.KEEP,
    ]
    ready = world.answer(LUCK_AT_0)
    _delivered(world.resume(ready.sequence_id))
    after = world.state()
    assert after.hit_points.current == 1, after.hit_points
    assert after.death_state.failures == 0


def test_a_reloaded_service_replays_the_pause_and_delivers_once(
    opened: Any, faces: list[int], session_factory: Any
) -> None:
    """A reload between the die, the question and the reroll: fresh services
    read the same pending question from the store, and the resume delivers
    the reroll once."""
    world = opened(species="human", heroic_inspiration=True)
    faces[:] = [4, 15]
    world.adjudication.rolls = _attack_turn(world)
    _delivered(world.rig.turn("I swing my club at the wolf."))
    before = world.sequences.current(world.rig.story_id)

    def reload() -> None:
        fresh = ActionResolutionService(
            world.adjudication,  # type: ignore[arg-type]
            D20RulesSystemAdapter(),
            SystemRandomDiceService(),
            session_factory,
            world.rig.orch._rpg_session_sheet_resolver,  # noqa: SLF001
        )
        world.sequences = fresh
        world.rig.orch._rpg_sequence_service = fresh  # noqa: SLF001

    reload()
    assert world.sequences.current(world.rig.story_id) == before
    ready = world.answer(HEROIC_AT_0)
    assert world.drawn == ["1d20", "1d20", "1d4"]
    reload()
    _delivered(world.resume(ready.sequence_id))
    assert world.drawn == ["1d20", "1d20", "1d4"]  # nothing drawn again
    assert world.state().heroic_inspiration is False
    spent = [
        e
        for r in _records(world, ready.sequence_id)
        for e in r["sheet_effects"]
        if e["target"] == "heroic_inspiration"
    ]
    assert len(spent) == 1


def test_keeping_the_roll_spends_nothing_and_misses(
    opened: Any, faces: list[int]
) -> None:
    world = opened(species="human", heroic_inspiration=True)
    faces[:] = [2]
    world.adjudication.rolls = _attack_turn(world)
    _delivered(world.rig.turn("I swing my club at the wolf."))
    ready = world.answer(rerolls.KEEP)
    _delivered(world.resume(ready.sequence_id))
    assert world.drawn == ["1d20"]
    assert world.state().heroic_inspiration is True
    [attack] = _attacks(world, ready.sequence_id)
    assert attack["hit"] is False


# -- Disadvantage: one die chosen, the kept die selected again ---------------


def test_heroic_inspiration_rerolls_the_die_the_player_chooses_under_disadvantage(
    opened: Any, faces: list[int]
) -> None:
    prone = ConditionInstance(
        instance_id="prone", condition=ConditionKind.PRONE, visibility="visible"  # type: ignore[arg-type]
    )
    world = opened(species="human", heroic_inspiration=True, conditions=(prone,))
    faces[:] = [9, 4, 15]
    world.adjudication.rolls = _attack_turn(world)
    _delivered(world.rig.turn("I swing from the ground."))
    view = world.sequences.current(world.rig.story_id)
    assert view is not None and view.pending_decision is not None
    assert [o.option_id for o in view.pending_decision.options] == [
        HEROIC_AT_0,
        f"{rerolls.HEROIC}:1",
        rerolls.KEEP,
    ]
    # The 4 (die 1) is rerolled to 15: (9, 15) keeps 9, and nothing more
    # is asked of die 0.
    ready = world.answer(f"{rerolls.HEROIC}:1")
    assert ready.interaction_phase is RpgInteractionPhase.READY_FOR_NARRATION
    _delivered(world.resume(ready.sequence_id))
    original, reroll = (
        r for r in _audit(world) if r.expression and "20" in r.expression
    )
    assert json.loads(original.raw_rolls_json) == [9, 4]
    assert json.loads(reroll.raw_rolls_json) == [15]
    [attack] = _attacks(world, ready.sequence_id)
    assert attack["record_total"] == original.total + 5, attack
    assert world.state().heroic_inspiration is False


def test_luck_rerolls_the_one_under_disadvantage_and_keeps_the_lower_again(
    opened: Any, faces: list[int]
) -> None:
    prone = ConditionInstance(
        instance_id="prone", condition=ConditionKind.PRONE, visibility="visible"  # type: ignore[arg-type]
    )
    world = opened(conditions=(prone,))
    faces[:] = [1, 15, 12]
    world.adjudication.rolls = _attack_turn(world)
    _delivered(world.rig.turn("I swing from the ground."))
    assert world.drawn == ["2d20kl1"]
    view = world.sequences.current(world.rig.story_id)
    assert view is not None and view.pending_decision is not None
    prompt = view.pending_decision.prompt
    assert "1, 15" in prompt and "only one" in prompt
    ready = world.answer(LUCK_AT_0)
    _delivered(world.resume(ready.sequence_id))
    assert world.drawn[:2] == ["2d20kl1", "1d20"]
    [attack] = _attacks(world, ready.sequence_id)
    # (12, 15) keeps 12, not the 15 that was never rerolled.
    original, reroll = (
        r for r in _audit(world) if r.expression and "20" in r.expression
    )
    assert json.loads(original.raw_rolls_json) == [1, 15]
    assert json.loads(reroll.raw_rolls_json) == [12]
    assert attack["record_total"] == original.total + 11, attack


# -- Off the holder's turn: a save forced by a creature's effect -------------


def _breath_turn(world: _World, visibility: str) -> list[dict[str, Any]]:
    """A stored Black Dragon Wyrmling's turn: Acid Breath (a Dexterity save)
    on the character. Its d20 faces are queued by the caller."""
    from tests.pipeline.rpg.test_creature_effects import _breath, _wyrmling

    with world.rig.session_factory() as s:
        stored = state_store.create_creature(
            s,
            world.rig.story_id,
            "Wyrmling",
            _wyrmling().stored.state,
            world.adjudication.index.binding,
            now="t",
        )
        s.commit()
    foe = SubjectReference(kind="creature", subject_id=stored.creature_id)
    dragon = world.adjudication._subject(world.rig.story_id, foe)  # noqa: SLF001
    breath = _json(_breath(dragon, world.adjudication.character()))
    breath["visibility"] = visibility
    return [_edge("begin_turn", foe), breath, _edge("end_turn", foe)]


def _save(world: _World, sequence_id: UUID | None = None) -> dict[str, Any]:
    """The character's save in the breath's record."""
    if sequence_id is None:
        rows = [json.loads(r.modifiers_json) for r in _audit(world)]
    else:
        rows = [json.loads(r["modifiers_json"]) for r in _records(world, sequence_id)]
    [effect] = [m for m in rows if m.get("operation") == "creature_save_effect"]
    [target] = effect["targets"]
    return dict(target["save"])


def test_luck_rerolls_a_save_forced_on_the_creatures_turn(
    opened: Any, faces: list[int]
) -> None:
    world = opened()
    world.adjudication.rolls = _breath_turn(world, "shown")
    faces[:] = [1, 20]
    before = world.state().hit_points.current
    _delivered(world.rig.turn("I brace."))
    view = world.sequences.current(world.rig.story_id)
    assert view is not None and view.pending_decision is not None, world.drawn
    assert [o.option_id for o in view.pending_decision.options] == [
        LUCK_AT_0,
        rerolls.KEEP,
    ]
    assert "acid" not in view.pending_decision.prompt.lower()
    ready = world.answer(LUCK_AT_0)
    _delivered(world.resume(ready.sequence_id))
    # The rerolled 20 saves: half of the breath's damage, not all of it.
    save = _save(world, ready.sequence_id)
    assert (save["outcome"], save["raw_rolls"]) == ("success", [20]), save
    assert world.state().hit_points.current < before


# -- Hidden: nothing asked or told --------------------------------------------


@pytest.mark.parametrize(
    ("species", "inspired", "preference", "rerolled"),
    [
        pytest.param("halfling", False, None, True, id="luck"),
        pytest.param("human", True, None, False, id="heroic-saved"),
        pytest.param(
            "human", True, rerolls.HIDDEN_NATURAL_1, True, id="heroic-preference"
        ),
    ],
)
def test_a_hidden_save_never_asks_and_follows_the_standing_choice(
    opened: Any,
    faces: list[int],
    species: str,
    inspired: bool,
    preference: str | None,
    rerolled: bool,
) -> None:
    """A hidden roll of the character's (#231; hidden melee by the acting
    character is refused elsewhere, its knockout cannot be asked hidden)."""
    world = opened(
        species=species,
        heroic_inspiration=inspired,
        heroic_inspiration_hidden_reroll=preference,
    )
    world.adjudication.rolls = _breath_turn(world, "hidden")
    faces[:] = [1, 20]
    result = _delivered(world.rig.turn("I brace."))
    assert world.sequences.current(world.rig.story_id) is None  # nothing pending
    assert world.drawn.count("1d20") == (2 if rerolled else 1), world.drawn
    save = _save(world)
    assert save["raw_rolls"] == ([20] if rerolled else [1]), save
    # No pause, so no ledger: the record's provenance keeps the die replaced.
    [taken] = [
        json.loads(r.modifiers_json).get("rerolls", [])
        for r in _audit(world)
        if json.loads(r.modifiers_json).get("operation") == "creature_save_effect"
    ]
    ability = rerolls.LUCK if species == "halfling" else rerolls.HEROIC
    expected = [{"ability": ability, "replaced": 1, "face": 20}] if rerolled else []
    assert [
        {k: t[k] for k in ("ability", "replaced", "face")} for t in taken
    ] == expected, taken
    assert world.state().heroic_inspiration is (inspired and not rerolled)
    told = json.dumps(
        [
            [
                v.model_dump(mode="json")
                for v in result.rpg_adjudication_result.writer_views
            ],
            str(result.delivered_output),
        ]
    ).lower()
    for secret in ("luck", "heroic", "reroll", "inspiration"):
        assert secret not in told, secret
    assert _evidence(world) == []  # no public roll to read


# -- Guards: Luck refuses untyped, plays typed --------------------------------


@pytest.mark.parametrize("path", ["attack", "initiative"])
def test_a_halflings_check_and_attack_refuse_stripped_luck_and_play_recorded(
    opened: Any, faces: list[int], path: str
) -> None:
    untyped = opened(index=untyped_index())
    turns = (
        _attack_turn(untyped)
        if path == "attack"
        else [_start_encounter(untyped.me, untyped.foe)]
    )
    untyped.adjudication.rolls = turns
    refused = untyped.rig.turn("I act.")
    assert refused.disposition is PipelineDisposition.PIPELINE_ERROR
    # With C23 recorded, an untyped Luck is itself a changed governing
    # component: certification refuses before the guard is consulted
    # (test_rerolls covers luck_executable's untyped answer).
    assert "incompatible_certification" in str(refused.pipeline_error_summary)
    assert untyped.drawn == [] and _audit(untyped) == []
    typed = opened()
    typed.adjudication.rolls = (
        _attack_turn(typed)
        if path == "attack"
        else [_start_encounter(typed.me, typed.foe)]
    )
    _delivered(typed.rig.turn("I act."))
    assert typed.drawn and typed.sequences.current(typed.rig.story_id) is None


# -- Player rolls: each face reported, the reroll a physical die --------------


def test_a_physical_pool_reports_each_face_and_its_reroll(
    opened: Any, faces: list[int]
) -> None:
    prone = ConditionInstance(
        instance_id="prone", condition=ConditionKind.PRONE, visibility="visible"  # type: ignore[arg-type]
    )
    world = opened(conditions=(prone,), _player=True)
    world.adjudication.rolls = _attack_turn(world)
    _delivered(world.rig.turn("I swing from the ground."))
    view = world.sequences.current(world.rig.story_id)
    assert view is not None and view.pending_roll is not None
    assert view.pending_roll.raw_values_required is True
    assert view.pending_roll.post_roll_options
    with pytest.raises(PendingRollInvalidAggregateError):
        world.sequences.consume_roll(
            PhysicalAggregateRollSubmission(
                source="physical_self_report",
                pending_roll_request_id=view.pending_roll.pending_roll_request_id,
                expected_instruction_revision=view.pending_roll.instruction_revision,
                reported_aggregate=1,
            )
        )
    world.report(1, 15)
    world.answer(LUCK_AT_0)
    ready = world.report(12)
    assert ready.pending_roll is not None and not ready.pending_roll.post_roll_options
    ready = world.report(3)  # the club's damage: no reroll is offered on it
    assert ready.interaction_phase is RpgInteractionPhase.READY_FOR_NARRATION
    _delivered(world.resume(ready.sequence_id))
    assert world.drawn == []
    raws = [json.loads(r.raw_rolls_json) for r in _audit(world) if r.expression]
    assert [1, 15] in raws and [12] in raws


# -- The mover's end_turn after a triggered move draws no die -----------------


def test_an_end_turn_edge_draws_no_die_even_for_a_dying_holder() -> None:
    """Why a triggers Turn needs no reroll preflight for the mover's end_turn
    (it would otherwise need one before any die): an end edge only expires
    turn-bounded effects; death saves and Recharge are begin-only."""
    from unittest.mock import MagicMock

    from afterworlds.models.dnd5e_state import DeathState as Death
    from afterworlds.models.rpg import RollProposal

    index = typed_index()
    state = legal_character(index, "classes.wizard", 3)
    assert state.hit_points is not None
    dying = state.model_copy(
        update={
            "heroic_inspiration": True,
            "hit_points": state.hit_points.model_copy(update={"current": 0}),
            "death_state": Death(successes=0, failures=0, stable=False, dead=False),
        }
    )
    hero = srd_character(dying, index=index)
    assert rerolls.holder_of(hero) is not None
    dice = MagicMock()
    dice.roll.side_effect = AssertionError("an end edge drew a die")
    proposal = RollProposal.model_validate(
        _edge(
            "end_turn", SubjectReference(kind="character", subject_id=hero.subject_id)
        )
    )
    record = D20RulesSystemAdapter().resolve_roll(proposal, hero, None, dice, False)
    assert record.expression == "" and record.raw_rolls == ()
    assert dice.roll.call_count == 0


# -- S1 (contests): certified alongside, narrowly ------------------------------


def _s1_typed(**changes: Any) -> Any:
    """The certified release with S1 applied in memory (*changes* alter its
    authored text: a changed supplement) and C23's reroll facts typed."""
    from tests.services.dnd5e_state.builders import (
        PACKAGE,
        RELEASE,
        committed_inputs_for,
        index_for,
        s1_entry,
        s1_index,
    )

    if not changes:
        return typed_index(s1_index())
    inputs = committed_inputs_for(PACKAGE, RELEASE)
    assert inputs is not None
    return typed_index(index_for(inputs, (s1_entry(**changes),)))


def _halfling(index: Any, inspired: bool = True) -> TurnCharacter:
    state = legal_character(index, "classes.wizard", 3).model_copy(
        update={
            "species": OriginSelection(record_key="character_origins.halfling"),
            "heroic_inspiration": inspired,
        }
    )
    return srd_character(state, index=index)


def test_the_authentic_s1_binding_keeps_luck_and_heroic_inspiration() -> None:
    index = _s1_typed()
    assert index.overridden == frozenset({"play.d20_tests"})
    holder = rerolls.holder_of(_halfling(index))
    assert holder is not None and holder.luck is not None
    assert holder.heroic is not None
    assert rerolls.luck_executable("character_origins.halfling", index)


def test_a_changed_s1_or_a_changed_governing_component_refuses() -> None:
    import dataclasses

    from afterworlds.pipeline.rpg.capability import AdjudicationRefusal

    changed_s1 = _s1_typed(authored_prose="A tie goes to the initiator.")
    with pytest.raises(AdjudicationRefusal, match="supplement S1 only"):
        rerolls.holder_of(_halfling(changed_s1))
    # S1 itself, but an override supplied the governing one-die limit.
    index = _s1_typed()
    records = dict(index.records)
    record = records["play.d20_tests"]
    records["play.d20_tests"] = dataclasses.replace(
        record,
        components=tuple(
            (
                dataclasses.replace(c, supplied_by_override_id="house-rule")
                if c.semantic_key == "rerolls"
                else c
            )
            for c in record.components
        ),
    )
    house = dataclasses.replace(index, records=records)
    with pytest.raises(AdjudicationRefusal, match="play.d20_tests/rerolls"):
        rerolls.holder_of(_halfling(house))


# -- A contest resolves on the rerolled die ------------------------------------


def test_a_contest_resolves_on_the_lucky_reroll(opened: Any, faces: list[int]) -> None:
    """On the authentic S1 binding (contests are its supplement), with no
    certification lifted: the sequence's contest arithmetic (``_final``,
    ``_check_contests``) resolves on the rerolled die."""
    index = _s1_typed()
    world = opened(index=index)
    me = {"subject": _ref(world.me), "ability": "strength", "skill": "athletics"}
    wolf = {"subject": _ref(world.foe), "ability": "strength", "skill": "athletics"}
    world.adjudication.rolls = [
        {
            "check_label": "Arm wrestling",
            "subsystem_tag": "contest",
            "visibility": "shown",
            "operation": "contest",
            "contest": {
                "initiator": me,
                "resister": wolf,
                "stakes": "the bone",
                "counterpart_perceived": True,
            },
        }
    ]
    # Mine a 1, then Luck's 20; the wolf's die 10 whenever it is drawn.
    faces[:] = [1, 20, 10]
    _delivered(world.rig.turn("I wrestle the bone from the wolf."))
    ready = world.answer(LUCK_AT_0)
    assert ready.interaction_phase is RpgInteractionPhase.READY_FOR_NARRATION
    _delivered(world.resume(ready.sequence_id))
    assert world.drawn.count("1d20") == 3, world.drawn
    [record] = [
        r for r in _records(world, ready.sequence_id) if r["contest_resolution"]
    ]
    resolution = record["contest_resolution"]
    stored = [
        json.loads(a.contest_resolution_json)
        for a in _audit(world)
        if a.contest_resolution_json
    ]
    assert stored == [resolution], (stored, resolution)
    raws = [json.loads(a.raw_rolls_json) for a in _audit(world) if a.expression]
    assert [1] in raws and [20] in raws, raws
    assert resolution["winner"]["subject_id"] == str(world.me.subject_id), resolution
