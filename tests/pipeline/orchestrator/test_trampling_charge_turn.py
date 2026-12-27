"""The Centaur Trooper's Trampling Charge through the Turn (issue #211 M2c3,
ADR-015b 15b-46 and 15b-42).

*"The centaur moves up to its Speed without provoking Opportunity Attacks and
can move through the spaces of Medium or smaller creatures. Each creature
whose space the centaur enters is targeted once by the following effect."*

The GameMaster proposes the move with ``entry`` and, right after it, the
entry's save effect with ``follows_move`` on exactly the creatures the move
entered. The move spends the entry's Bonus Action and its Recharge, not the
centaur's turn movement. The real adjudication pass and the real planner run
on the mill yard, and the centaur moves on its own recorded 50-ft Speed.
"""

from __future__ import annotations

import dataclasses
import json
from functools import partial
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest

from afterworlds.entitlement.enums import RuntimeAccessPath
from afterworlds.mapper import coords, fixture
from afterworlds.mapper.models import Edge, Feature, Token
from afterworlds.models.dnd5e_state import (
    InitiativeEntry,
    ReadiedAction,
    ReadyResponse,
    ReadyTrigger,
    SubjectReference,
)
from afterworlds.models.enums import DiceHandling, RollVisibility
from afterworlds.models.rpg import RollProposal
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import committed
from afterworlds.pipeline.rpg import service as rpg_service
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.sequence import Delivery
from afterworlds.services.dnd5e_state import coordination
from afterworlds.services.dnd5e_state import store as state_store
from afterworlds.services.dnd5e_state.turn import TurnCreature
from tests.pipeline.orchestrator import test_readied_action_turn as readied
from tests.pipeline.orchestrator import test_spatial_turn as spatial_rig
from tests.pipeline.orchestrator.test_creature_move_turn import _ledger, _Pass
from tests.pipeline.orchestrator.test_encounter_movement import _kinds, _reader
from tests.pipeline.orchestrator.test_opportunity_attack_turn import SOJOURNER
from tests.pipeline.orchestrator.test_spatial_turn import _make_rig, _Rig
from tests.pipeline.rpg.test_weapon_attacks import _creature
from tests.rpg_characters import srd_character

CENTAUR = "monsters.centaur.centaur_trooper"
ENTRY = "Trampling Charge"


class _Kept(_Pass):
    """The pass, keeping its last result."""

    last: Any = None

    def adjudicate(self, ctx: Any, state: Any, sheet: Any, dice: Any, **kw: Any) -> Any:
        self.last = super().adjudicate(ctx, state, sheet, dice, **kw)
        return self.last


def _setup(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    hero_at: str,
    features: tuple[Feature, ...] = (),
    sequences: Any = None,
    ready: ReadyResponse | None = None,
    extra: tuple[Token, ...] = (),
) -> tuple[_Rig, _Kept, TurnCreature]:
    """The mill yard in combat, the centaur's turn begun: the Large centaur
    stands on F5 (F5 to G6), Kael on *hero_at*."""
    centaur = _creature(CENTAUR, hp=45)
    state = centaur.stored.state.model_copy(update={"usage_counters": ()})
    centaur = dataclasses.replace(
        centaur, stored=dataclasses.replace(centaur.stored, state=state)
    )
    kael = srd_character()
    monkeypatch.setattr(spatial_rig, "srd_character", lambda: kael)
    snapshot = fixture.build(
        fixture.FixtureRefs(
            hero_ref=f"character:{kael.sheet_id}",
            goblin_ref=f"creature:{centaur.subject_id}",
        ),
        with_hidden=False,
    )
    snapshot = snapshot.model_copy(
        update={
            "features": (*snapshot.features, *features),
            "tokens": tuple(
                (
                    t.model_copy(
                        update={
                            "square": coords.parse("F5"),
                            "footprint": 2,
                            "label": "centaur",
                        }
                    )
                    if t.token_id == fixture.GOBLIN
                    else (
                        t.model_copy(update={"square": coords.parse(hero_at)})
                        if t.token_id == fixture.HERO
                        else t
                    )
                )
                for t in snapshot.tokens
            )
            + extra,
        }
    )
    adjudication = _Kept(session_factory, centaur)
    rig = _make_rig(
        session_factory,
        snapshot,
        coordination_reader=_reader(session_factory),
        adjudication=adjudication,
        subject_loader=adjudication._subject,  # noqa: SLF001
        sequences=sequences,
    )
    adjudication.sheet = rig.sheet
    # The centaur is a creature of the story: the condition and the Recharge
    # its charge leaves are checked against the story's creatures.
    with monkeypatch.context() as m, session_factory() as s:
        m.setattr(state_store, "uuid4", lambda: centaur.subject_id)
        state_store.create_creature(
            s,
            rig.story_id,
            "Centaur",
            centaur.stored.state,
            rig.sheet.stored.binding,
            now="t",
        )
        s.commit()
    hero = SubjectReference(kind="character", subject_id=rig.sheet.sheet_id)
    mover = SubjectReference(kind="creature", subject_id=centaur.subject_id)
    with session_factory() as s:
        read = coordination.read(s, rig.story_id)
        if ready is None:
            order = (
                InitiativeEntry(subject=mover, total=15),
                InitiativeEntry(subject=hero, total=9),
            )
            doc, start = coordination.start_encounter(
                read.document, order, encounter_id=uuid4()
            )
            steps = [start]
        else:
            # Kael's turn came first, and he readied *ready* for the
            # centaur entering D5.
            order = (
                InitiativeEntry(subject=hero, total=15),
                InitiativeEntry(subject=mover, total=9),
            )
            doc, start = coordination.start_encounter(
                read.document, order, encounter_id=uuid4()
            )
            doc, h_begin = coordination.apply_edge(
                doc, "begin", hero, begun_this_turn=False
            )
            doc, held = coordination.ready(
                doc,
                ReadiedAction(
                    reactor=hero,
                    trigger=ReadyTrigger(squares=("D5",), by=mover),
                    response=ready,
                ),
            )
            doc, h_end = coordination.apply_edge(doc, "end", hero, begun_this_turn=True)
            steps = [start, h_begin, held, h_end]
        doc, begin = coordination.apply_edge(doc, "begin", mover, begun_this_turn=False)
        coordination.commit(s, read, doc, (*steps, begin), turn_id=uuid4(), now="t")
        s.commit()
    return rig, adjudication, centaur


@pytest.fixture()
def charge(session_factory: Any, monkeypatch: pytest.MonkeyPatch, request: Any) -> Any:
    hero_at = getattr(request, "param", "D5")
    rig, adjudication, centaur = _setup(session_factory, monkeypatch, hero_at)
    yield rig, adjudication, centaur
    rig.orch.close()


def _subject(centaur: TurnCreature) -> dict[str, str]:
    return {"kind": "creature", "subject_id": str(centaur.subject_id)}


def _move(centaur: TurnCreature, *route: str, **over: Any) -> dict[str, Any]:
    return {
        "check_label": "The centaur charges",
        "subsystem_tag": "movement",
        "visibility": RollVisibility.SHOWN.value,
        "operation": "creature_move",
        "creature_move": {
            "mover": _subject(centaur),
            "route": list(route),
            "aware_of": [fixture.HERO],
            **over,
        },
    }


def _trample(centaur: TurnCreature, rig: _Rig, **over: Any) -> dict[str, Any]:
    return {
        "check_label": "The centaur tramples",
        "subsystem_tag": "trample",
        "visibility": RollVisibility.SHOWN.value,
        "operation": "creature_save_effect",
        "creature_save_effect": {
            "source": _subject(centaur),
            "entry": ENTRY,
            "targets": [{"kind": "character", "subject_id": str(rig.sheet.sheet_id)}],
            "follows_move": True,
            **over,
        },
    }


def _square(rig: _Rig, token_id: str) -> str:
    token = rig.revisions()[-1].snapshot.token(token_id)
    assert token is not None and token.square is not None
    return coords.label(token.square)


def _document(rig: _Rig) -> Any:
    with rig.session_factory() as s:
        return coordination.read(s, rig.story_id).document


def _mover(centaur: TurnCreature) -> SubjectReference:
    return SubjectReference(kind="creature", subject_id=centaur.subject_id)


def _delivered(result: Any) -> None:
    assert (
        result.disposition is PipelineDisposition.DELIVERED
    ), result.pipeline_error_summary


def test_the_charge_tramples_kael_and_spends_the_bonus_action(charge: Any) -> None:
    rig, adjudication, centaur = charge
    adjudication.rolls = [
        _move(centaur, "B5", entry=ENTRY),
        _trample(centaur, rig),
    ]
    result = rig.turn("I stand my ground.")
    _delivered(result)
    # Through Kael's space on D5: the centaur ends beyond him.
    assert _square(rig, fixture.GOBLIN) == "B5"
    assert _square(rig, fixture.HERO) == "D5"
    document = _document(rig)
    # The entry's own movement: none of the centaur's turn movement spent.
    assert coordination.spent_ft(document, _mover(centaur)) == 0
    keys = [u.key for u in document.uses if u.subject == _mover(centaur)]
    assert keys == ["play.actions/one_bonus_action"]
    move, trample = adjudication.last.proposals
    assert move.creature_move.entry == ENTRY
    assert move.creature_move.entered == (fixture.HERO,)
    # The Recharge use is spent with the move, none with the effect.
    counter = f"{CENTAUR}/{ENTRY}"
    assert [e.subject_id for e in move.sheet_effects if counter in e.value_json] == [
        centaur.subject_id
    ]
    assert not [e for e in trample.sheet_effects if counter in e.value_json]
    # Kael's damage is his own roll, as each creature is entered in turn.
    [result] = json.loads(trample.modifiers_json)["targets"]
    assert len(result["damage_rolled"]) == 1
    [facts] = _ledger(rig, "rpg_creature_movement")
    [moved] = json.loads(facts)["creature_moves"]
    assert moved["by"] == ENTRY
    assert moved["went_through"] == ["Kael"]


def test_it_still_has_its_turn_movement_after_the_charge(charge: Any) -> None:
    rig, adjudication, centaur = charge
    adjudication.rolls = [
        _move(centaur, "B5", entry=ENTRY),
        _trample(centaur, rig),
        # It ends next to Kael: leaving his reach now provokes, as usual.
        _move(centaur, "B1", disengage=True),
    ]
    _delivered(rig.turn("I stand my ground."))
    assert _square(rig, fixture.GOBLIN) == "B1"
    assert coordination.spent_ft(_document(rig), _mover(centaur)) == 20


def test_a_second_charge_in_the_turn_is_refused(charge: Any) -> None:
    rig, adjudication, centaur = charge
    adjudication.rolls = [
        _move(centaur, "B5", entry=ENTRY),
        _trample(centaur, rig),
        _move(centaur, "B1", entry=ENTRY),
    ]
    before = rig.revisions()
    result = rig.turn("I stand my ground.")
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    assert rig.revisions() == before


def test_a_charge_that_enters_kael_needs_its_effect_next(charge: Any) -> None:
    rig, adjudication, centaur = charge
    adjudication.rolls = [_move(centaur, "B5", entry=ENTRY)]
    before = rig.revisions()
    result = rig.turn("I stand my ground.")
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "follows_move" in (result.pipeline_error_summary or "")
    assert rig.revisions() == before
    assert _kinds(rig) == ["start_encounter", "begin"]


def test_the_effect_follows_only_a_charge_that_entered_someone(charge: Any) -> None:
    rig, adjudication, centaur = charge
    # North, away from Kael: it enters no one.
    adjudication.rolls = [
        _move(centaur, "F2", entry=ENTRY),
        _trample(centaur, rig),
    ]
    before = rig.revisions()
    result = rig.turn("I stand my ground.")
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    assert rig.revisions() == before


def test_on_the_map_the_effect_cannot_stand_alone(charge: Any) -> None:
    # Without its move, the map could not say whose spaces it entered.
    rig, adjudication, centaur = charge
    adjudication.rolls = [_trample(centaur, rig, follows_move=False)]
    before = rig.revisions()
    result = rig.turn("I stand my ground.")
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "on the map" in (result.pipeline_error_summary or "")
    assert rig.revisions() == before
    assert _kinds(rig) == ["start_encounter", "begin"]


def test_on_the_map_the_move_s_own_effect_cannot_stand_alone(charge: Any) -> None:
    # Codex round 13: an effect marked as following its move, with no move
    # before it, was let through as if a checkpoint had delivered its move.
    rig, adjudication, centaur = charge
    adjudication.rolls = [_trample(centaur, rig)]
    before = rig.revisions()
    square = _square(rig, fixture.GOBLIN)
    result = rig.turn("I stand my ground.")
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "follows no committed move" in (result.pipeline_error_summary or "")
    assert rig.revisions() == before
    assert _square(rig, fixture.GOBLIN) == square
    document = _document(rig)
    assert [u.key for u in document.uses if u.subject == _mover(centaur)] == []


@pytest.mark.parametrize(
    ("first", "exempt"),
    [
        ("none", False),
        ("matching move", True),
        ("other entry", False),
        ("other mover", False),
        ("effect", False),
    ],
)
@pytest.mark.parametrize("delivered", [0, 1, 2])
def test_only_a_delivered_move_of_its_own_lets_the_effect_skip_the_check(
    charge: Any, first: str, exempt: bool, delivered: int
) -> None:
    """The resume exemption, swept: what comes before the effect against how
    much of the Turn a checkpoint delivered. Only the effect's own move,
    already delivered, spares it the check; the move's plan is not read
    again on resume, so with no plan the check refuses."""
    rig, _, centaur = charge
    other = {"kind": "character", "subject_id": str(rig.sheet.sheet_id)}
    effect = _trample(centaur, rig)
    lead = {
        "none": [],
        "matching move": [_move(centaur, "F2", entry=ENTRY)],
        "other entry": [_move(centaur, "F2")],
        "other mover": [_move(centaur, "F2", entry=ENTRY, mover=other)],
        "effect": [_trample(centaur, rig)],
    }[first]
    proposals = [RollProposal.model_validate(p) for p in [*lead, effect]]
    index = len(proposals) - 1
    if delivered > index:
        return  # the effect itself delivered: not checked at all
    run = partial(rpg_service._trampled, proposals, {}, delivered, {}, mapped=True)
    if exempt and delivered > index - 1:
        run()
    else:
        with pytest.raises(AdjudicationRefusal, match="follows no committed move"):
            run()


def test_a_charge_that_enters_no_one_still_spends_the_bonus_action(
    charge: Any,
) -> None:
    rig, adjudication, centaur = charge
    adjudication.rolls = [_move(centaur, "F2", entry=ENTRY)]
    _delivered(rig.turn("I stand my ground."))
    document = _document(rig)
    keys = [u.key for u in document.uses if u.subject == _mover(centaur)]
    assert keys == ["play.actions/one_bonus_action"]
    assert coordination.spent_ft(document, _mover(centaur)) == 0


def _player_rolled(adjudication: _Kept, monkeypatch: pytest.MonkeyPatch) -> None:
    real = adjudication.adjudicate

    def rolled(ctx: Any, state: Any, sheet: Any, dice: Any, **kw: Any) -> Any:
        mode = DiceHandling.PLAYER_ROLLS
        return real(
            ctx, state.model_copy(update={"dice_handling": mode}), sheet, dice, **kw
        )

    monkeypatch.setattr(adjudication, "adjudicate", rolled)


@pytest.mark.parametrize("charge", ["E7"], indirect=True)
def test_the_charge_provokes_no_opportunity_attack(charge: Any) -> None:
    """Kael stands next to the centaur (E7); an ordinary move north leaves
    his reach and would stop for his Opportunity Attack."""
    rig, adjudication, centaur = charge
    adjudication.rolls = [_move(centaur, "F1", entry=ENTRY)]
    _delivered(rig.turn("I stand my ground."))
    assert _square(rig, fixture.GOBLIN) == "F1"


def test_dash_or_after_hit_with_an_entry_is_refused(charge: Any) -> None:
    rig, adjudication, centaur = charge
    for extra in ({"dash": True}, {"disengage": True}, {"after_hit": "stop"}):
        adjudication.rolls = [_move(centaur, "F2", entry=ENTRY, **extra)]
        result = rig.turn("I stand my ground.")
        assert result.disposition is PipelineDisposition.PIPELINE_ERROR, extra


def test_an_entry_that_moves_no_one_is_refused(charge: Any) -> None:
    rig, adjudication, centaur = charge
    adjudication.rolls = [_move(centaur, "F2", entry="Pike")]
    result = rig.turn("I stand my ground.")
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    # #231 M1 (AC6): the refusal names the centaur's template (its stat
    # block), so the party reads it generically; the seam keeps it.
    from afterworlds.pipeline.rpg import disclosure

    assert disclosure.GENERIC in (result.pipeline_error_summary or "")


def test_it_cannot_charge_through_a_large_creature(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only "Medium or smaller" creatures are passed through: a Large one
    (a two-square token) still bars the way."""
    ogre = Token(
        token_id="ogre",
        glyph="O",
        ref=f"creature:{uuid4()}",
        side="hostile",
        label="ogre",
        square=coords.parse("D5"),
        footprint=2,
    )
    rig, adjudication, centaur = _setup(
        session_factory, monkeypatch, "A1", extra=(ogre,)
    )
    try:
        adjudication.rolls = [_move(centaur, "D5", "B5", entry=ENTRY)]
        before = rig.revisions()
        result = rig.turn("I watch.")
        assert result.disposition is PipelineDisposition.PIPELINE_ERROR
        assert rig.revisions() == before
    finally:
        rig.orch.close()


# -- a Ready on the way -------------------------------------------------------


@pytest.fixture()
def gate(session_factory: Any, monkeypatch: pytest.MonkeyPatch) -> Any:
    """The centaur on F5 and Kael on B5, who readied shutting the gate
    between B5 and C5 for when the centaur enters D5."""
    sequences = readied._Sequences()
    rig, adjudication, centaur = _setup(
        session_factory,
        monkeypatch,
        "B5",
        features=(readied._gate(),),
        sequences=sequences,
        ready=ReadyResponse(kind="close_door", door_id=readied.GATE),
    )
    yield rig, adjudication, sequences, centaur
    rig.orch.close()


def _hero(rig: _Rig) -> SubjectReference:
    return SubjectReference(kind="character", subject_id=rig.sheet.sheet_id)


def test_the_charge_stops_for_kael_s_ready_and_goes_on(gate: Any) -> None:
    rig, adjudication, sequences, centaur = gate
    adjudication.rolls = [
        _move(centaur, "D5", "D2", entry=ENTRY),
        readied._shut(),
    ]
    _delivered(rig.turn("Kael waits by the gate."))
    start = sequences.started
    assert start is not None
    [moved] = start.records
    assert moved.creature_move is not None
    assert moved.creature_move.paused_by is not None
    assert _square(rig, fixture.GOBLIN) == "D5"
    # Kael lets it pass; a committed move goes on to D2 by itself.
    readied._answer(rig, sequences, centaur, taken=False, goes_on=True, door=True)
    assert _square(rig, fixture.GOBLIN) == "D2"
    # The entry's own movement still spends none of the turn's.
    assert coordination.spent_ft(_document(rig), _mover(centaur)) == 0


def test_the_charge_stopped_by_kael_s_ready_stays_put(gate: Any) -> None:
    rig, adjudication, sequences, centaur = gate
    adjudication.rolls = [
        _move(centaur, "D5", "D2", entry=ENTRY),
        readied._shut(),
    ]
    _delivered(rig.turn("Kael waits by the gate."))
    readied._answer(rig, sequences, centaur, taken=True, goes_on=False, door=True)
    assert _square(rig, fixture.GOBLIN) == "D5"


def test_trampling_after_kael_s_ready_is_refused_for_now(gate: Any) -> None:
    """Interim: the creature it would enter after the Ready has no dice on
    the sequence for its effect, so the route is refused before any die."""
    rig, adjudication, sequences, centaur = gate
    adjudication.rolls = [
        _move(centaur, "D5", "B5", "B3", entry=ENTRY),
        readied._shut(),
    ]
    before = rig.revisions()
    result = rig.turn("Kael waits by the gate.")
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "after the Sojourner's Ready" in (result.pipeline_error_summary or "")
    assert rig.revisions() == before
    assert sequences.started is None


@pytest.fixture()
def gate_beside_kael(session_factory: Any, monkeypatch: pytest.MonkeyPatch) -> Any:
    """As *gate*, but Kael stands on F3, where a charge by way of E3 goes
    through him on its way to D5, beside a gate to his north (F2 to F3)."""
    sequences = readied._Sequences()
    north = readied._gate().model_copy(update={"edge": Edge(orient="h", col=5, row=2)})
    rig, adjudication, centaur = _setup(
        session_factory,
        monkeypatch,
        "F3",
        features=(north,),
        sequences=sequences,
        ready=ReadyResponse(kind="close_door", door_id=readied.GATE),
    )
    yield rig, adjudication, sequences, centaur
    rig.orch.close()


@pytest.mark.parametrize(
    ("rest", "ends"),
    [
        # Back through Kael, whom it already trampled: no second save, and
        # the rest is walked.
        (("E3", "F5"), "F5"),
        # Back through Kael and on beyond him.
        (("E3", "G4"), "G4"),
        # Away from Kael, through no one.
        (("D2",), "D2"),
    ],
)
@pytest.mark.parametrize(
    ("taken", "goes_on"),
    [(False, True), (True, True), (True, False)],
    ids=["declined", "gate-shut-goes-on", "gate-shut-stops"],
)
def test_the_rest_may_pass_again_through_creatures_already_trampled(
    gate_beside_kael: Any,
    rest: tuple[str, ...],
    ends: str,
    taken: bool,
    goes_on: bool,
) -> None:
    """Codex round 14, swept: a charge that tramples Kael, stops for his
    Ready, then goes on (back through him, on beyond him, or away) or
    stays, whether he shuts the gate or lets it pass. The rest of a charge
    a Ready paused was checked for creatures entered on its own, so going
    back through one already trampled ended the move where it stood; and
    the effect before the Ready was refused as stating where a moved
    creature stood."""
    rig, adjudication, sequences, centaur = gate_beside_kael
    adjudication.rolls = [
        _move(centaur, "E3", "D5", *rest, entry=ENTRY),
        _trample(centaur, rig),
        readied._shut(),
    ]
    _delivered(rig.turn("Kael waits by the gate."))
    start = sequences.started
    assert start is not None
    assert start.records[0].creature_move is not None
    assert start.records[0].creature_move.entered == (fixture.HERO,)
    # It stops for the Ready as it comes into D5 (D4 to E5).
    assert _square(rig, fixture.GOBLIN) == "D4"
    readied._answer(rig, sequences, centaur, taken=taken, goes_on=goes_on, door=True)
    assert _square(rig, fixture.GOBLIN) == (ends if goes_on else "D4")
    assert coordination.spent_ft(_document(rig), _mover(centaur)) == 0


def test_with_player_rolled_dice_a_trample_before_a_ready_holds_kael_s_save(
    gate_beside_kael: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Checked as far as the first Turn: the move to the Ready is delivered
    and the sequence holds Kael's save (and the Ready after it)."""
    rig, adjudication, sequences, centaur = gate_beside_kael
    _player_rolled(adjudication, monkeypatch)
    adjudication.rolls = [
        _move(centaur, "E3", "D5", "D2", entry=ENTRY),
        _trample(centaur, rig),
        readied._shut(),
    ]
    _delivered(rig.turn("Kael waits by the gate."))
    start = sequences.started
    assert start is not None
    assert [r.check_label for r in start.records] == ["The centaur charges"]
    assert _square(rig, fixture.GOBLIN) == "D4"


# -- the roster's other committed entries --------------------------------------


@pytest.mark.parametrize(
    ("template", "entry"),
    [
        ("monsters.unicorn.unicorn", "Charging Horn"),
        ("monsters.gelatinous_cube.gelatinous_cube", "Engulf"),
    ],
)
def test_the_other_committed_entries_refuse(template: str, entry: str) -> None:
    with pytest.raises(AdjudicationRefusal) as caught:
        committed.terms(_creature(template, hp=50), entry)
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY


# -- The save pause: the creature's Turn waits for the Sojourner's die -------


def _service(adjudication: _Kept) -> Any:
    """The real adjudication pass on the rig's store, as a resumed sequence
    runs it: no map planner, as the sequence service reads it."""
    from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService

    return RpgAdjudicationPassService(
        adapter=D20RulesSystemAdapter(),
        subject_loader=adjudication._subject,  # noqa: SLF001
        coordination_loader=adjudication._coordination,  # noqa: SLF001
        bounded_loader=lambda _story, _ref: [],
        aura_loader=lambda _story: [],
    )


def _announce(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, rolls: Any
) -> tuple[_Rig, _Kept, TurnCreature, Any, Any]:
    """Kael on D5, the Sojourner rolling their own dice, and the centaur's
    Turn proposed by *rolls* (a function of the centaur and the rig)."""
    sequences = readied._Sequences()
    rig, adjudication, centaur = _setup(
        session_factory, monkeypatch, "D5", sequences=sequences
    )
    _player_rolled(adjudication, monkeypatch)
    adjudication.rolls = rolls(centaur, rig)
    return rig, adjudication, centaur, sequences, rig.turn("I stand my ground.")


def _prone(rig: _Rig) -> bool:
    with rig.session_factory() as s:
        stored = state_store.get_character(s, rig.sheet.sheet_id)
    assert stored is not None
    return any(c.condition.value == "prone" for c in stored.state.conditions or ())


def _hp(rig: _Rig) -> int:
    with rig.session_factory() as s:
        stored = state_store.get_character(s, rig.sheet.sheet_id)
    assert stored is not None and stored.state.hit_points is not None
    return stored.state.hit_points.current


def _resume(
    rig: _Rig,
    adjudication: _Kept,
    sequences: Any,
    reported: int,
) -> Any:
    """The Sojourner reports their save's total: the sequence resolves the
    rest from the delivered move, as the sequence service replays it, and
    the resume Turn delivers it."""
    from afterworlds.models.rpg import PhysicalAggregateRollSubmission
    from afterworlds.pipeline.rpg.dice import SystemRandomDiceService
    from afterworlds.pipeline.rpg.sequence import _validate_roll
    from afterworlds.pipeline.rpg.steps import SequenceDice

    start = sequences.started
    assert start is not None and start.pause.roll is not None
    snapshot = start.pause.roll
    service = _service(adjudication)
    delivered = len(start.records)
    prepared = service.prepare_turn(
        rig.story_id, adjudication.sheet, list(start.proposals), delivered=delivered
    )
    dice = SequenceDice(
        backend=SystemRandomDiceService(3),
        sequence_id=start.sequence_id,
        actor=("character", str(rig.sheet.sheet_id)),
        player_rolls=True,
        accept=_validate_roll(
            snapshot,
            PhysicalAggregateRollSubmission(
                source="physical_self_report",
                pending_roll_request_id=uuid4(),
                expected_instruction_revision=snapshot.instruction_revision,
                reported_aggregate=reported,
            ),
        ),
    )
    records = list(start.records)
    service.resolve_turn(prepared, False, dice, records, delivered=delivered)
    state = rig.orch._rpg_session_resolver(rig.story_id)  # noqa: SLF001
    sequences.delivery = Delivery(
        bundle=SimpleNamespace(  # type: ignore[arg-type]
            originating_user_input="I stand my ground.",
            writer_views=tuple(
                D20RulesSystemAdapter().to_writer_view(r) for r in records
            ),
            session_id=state.session_id,
            character_id=rig.sheet.sheet_id,
            sequence_id=start.sequence_id,
        ),
        records=tuple(records),
        events=(),
        prepared=prepared,
        revision=2,
        delivered=delivered,
    )
    result = rig.orch.orchestrate_rpg_resume(
        rig.story_id,
        rig.node_id,
        start.sequence_id,
        access_path=RuntimeAccessPath.HOSTED,
        sojourner_id=SOJOURNER,
    )
    _delivered(result)
    return records


def _charge(centaur: TurnCreature, rig: _Rig) -> list[dict[str, Any]]:
    return [_move(centaur, "B5", entry=ENTRY), _trample(centaur, rig)]


def test_with_player_rolled_dice_the_charge_pauses_for_kael_s_save(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """While the Sojourner rolls their own dice, the charge still goes
    through Kael (Owner, 2026-12-05): the Turn delivers the move and pauses
    for his Strength save; nothing of the effect is applied yet."""
    rig, adjudication, centaur, sequences, result = _announce(
        session_factory, monkeypatch, _charge
    )
    try:
        _delivered(result)
        start = sequences.started
        assert start is not None and start.pause.roll is not None
        assert start.pause.roll.operation_index == 1
        [moved] = start.records
        assert moved.creature_move is not None
        assert moved.creature_move.entered == (fixture.HERO,)
        # The announce Turn delivers the move, staged with the sequence.
        assert _square(rig, fixture.GOBLIN) == "B5"
        assert rig.revisions()[-1].sequence_id == start.sequence_id
        [(sequence_id, delivered, _)] = sequences.checkpoints
        assert (sequence_id, delivered) == (start.sequence_id, 1)
        document = _document(rig)
        keys = [u.key for u in document.uses if u.subject == _mover(centaur)]
        assert keys == ["play.actions/one_bonus_action"]
        assert not _prone(rig)
        [facts] = _ledger(rig, "rpg_creature_movement")
        [fact] = json.loads(facts)["creature_moves"]
        assert fact["went_through"] == ["Kael"]
        ledger = json.loads(dict(rig.seen.writer)["rpg_adjudication"])
        assert ledger["pending_player_roll_instruction"]
    finally:
        rig.orch.close()


@pytest.mark.parametrize(("reported", "prone"), [(1, True), (19, False)])
def test_kael_s_save_resumes_the_charge_s_effect(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    reported: int,
    prone: bool,
) -> None:
    """His reported save settles the effect when the sequence resumes: a
    failure knocks him Prone and hurts him, a success does neither. The
    move the announce Turn delivered is not walked or spent again."""
    rig, adjudication, centaur, sequences, result = _announce(
        session_factory, monkeypatch, _charge
    )
    try:
        _delivered(result)
        hp, head = _hp(rig), rig.revisions()[-1]
        spent = coordination.spent_ft(_document(rig), _mover(centaur))
        records = _resume(rig, adjudication, sequences, reported)
        _, trample = records
        assert trample.check_label == "The centaur tramples"
        [target] = json.loads(trample.modifiers_json)["targets"]
        assert target
        assert _prone(rig) is prone
        assert (_hp(rig) < hp) is prone
        assert _square(rig, fixture.GOBLIN) == "B5"
        assert rig.revisions()[-1].snapshot == head.snapshot
        assert coordination.spent_ft(_document(rig), _mover(centaur)) == spent
        assert len(sequences.completed) == 1
    finally:
        rig.orch.close()


# -- Sweep: the Turn's shapes against who rolls the dice ---------------------


def _edge(subject: dict[str, str], operation: str) -> dict[str, Any]:
    return {
        "check_label": operation,
        "subsystem_tag": "turn",
        "visibility": RollVisibility.SHOWN.value,
        "operation": operation,
        "subject": subject,
    }


def _kael(rig: _Rig) -> dict[str, str]:
    return {"kind": "character", "subject_id": str(rig.sheet.sheet_id)}


#: Each shape of the centaur's Turn, Kael on D5: its proposals, and what
#: comes of it while the Sojourner rolls their own dice: ``pause`` (the
#: moves delivered, the Turn paused at Kael's save, with the coordination
#: steps the resume then records), ``refused`` (a die of theirs before a
#: later move), or ``whole`` (nothing of theirs to roll). With the backend
#: rolling every die, every shape is delivered whole.
_SHAPES: dict[str, tuple[Any, str, tuple[str, ...]]] = {
    "through Kael": (_charge, "pause", ()),
    "through Kael, then its turn ends": (
        lambda c, r: [*_charge(c, r), _edge(_subject(c), "end_turn")],
        "pause",
        ("end",),
    ),
    "through Kael, its turn ends and his begins": (
        lambda c, r: [
            *_charge(c, r),
            _edge(_subject(c), "end_turn"),
            _edge(_kael(r), "begin_turn"),
        ],
        "pause",
        ("end", "begin"),
    ),
    "through Kael, then a move away": (
        lambda c, r: [*_charge(c, r), _move(c, "B1", disengage=True)],
        "refused",
        (),
    ),
    "past Kael": (lambda c, r: [_move(c, "F2", entry=ENTRY)], "whole", ()),
    "past Kael, then its turn ends": (
        lambda c, r: [_move(c, "F2", entry=ENTRY), _edge(_subject(c), "end_turn")],
        "whole",
        (),
    ),
}


@pytest.mark.parametrize("shape", list(_SHAPES))
@pytest.mark.parametrize("player_rolls", [True, False])
def test_each_shape_of_the_charge_turn_against_who_rolls(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    shape: str,
    player_rolls: bool,
) -> None:
    rolls, expected, resumed = _SHAPES[shape]
    if not player_rolls:
        expected = "whole"
    sequences = readied._Sequences()
    rig, adjudication, centaur = _setup(
        session_factory, monkeypatch, "D5", sequences=sequences
    )
    try:
        if player_rolls:
            _player_rolled(adjudication, monkeypatch)
        adjudication.rolls = rolls(centaur, rig)
        before = rig.revisions()
        kinds = _kinds(rig)
        result = rig.turn("I stand my ground.")
        if expected == "refused":
            assert result.disposition is PipelineDisposition.PIPELINE_ERROR
            assert "after its last move" in (result.pipeline_error_summary or "")
            assert rig.revisions() == before
            assert _kinds(rig) == kinds
            return
        _delivered(result)
        last = [r for r in adjudication.rolls if "creature_move" in r][-1]
        assert _square(rig, fixture.GOBLIN) == last["creature_move"]["route"][-1]
        if expected == "whole":
            # Every die came from the backend: the Turn is whole.
            assert sequences.started is None
            return
        start = sequences.started
        assert start is not None and start.pause.roll is not None
        assert start.pause.roll.operation_index == 1
        assert len(start.records) == 1
        held = _kinds(rig)
        # Nothing after the save is recorded yet.
        assert held[-len(resumed) :] != list(resumed) or not resumed
        _resume(rig, adjudication, sequences, 1)
        assert _prone(rig)
        assert _square(rig, fixture.GOBLIN) == "B5"
        assert _kinds(rig)[len(held) :] == list(resumed)
    finally:
        rig.orch.close()
