"""The Sojourner's readied action on a GameMaster creature's move (issue #211
M2c, ADR-015b 15b-38, 15b-40, 15b-41 and 15b-43).

Kael readied, on his own turn, an attack with his club or shutting a gate,
for when a creature enters chosen squares. When the goblin's route first
enters them where Kael sees it and can still react, and the response can
land, the move stops there and the GameMaster offers the readied response;
the Sojourner decides. Taking it spends Kael's Reaction and ends the Ready;
declining keeps it. A shut gate doesn't stop the goblin by itself: the rest
of its route is walked on the map with the gate shut.

The real adjudication pass runs the announce Turn with a stub provider and
the real sequence dice; the resume builds the sequence's delivery by hand,
as ``test_character_reaction_turn`` does.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest

from afterworlds.entitlement.enums import RuntimeAccessPath
from afterworlds.mapper import fixture, store
from afterworlds.mapper.models import Edge, Feature, SetFeatureState, Token
from afterworlds.models.dnd5e_state import (
    InitiativeEntry,
    ReadiedAction,
    ReadyResponse,
    ReadyTrigger,
    SubjectReference,
)
from afterworlds.models.enums import RollVisibility
from afterworlds.models.rpg import ReactionRef, ResolvedAdjudicationRecord, SubjectRef
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import creature_moves, reactions
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.sequence import Delivery
from afterworlds.services.dnd5e_state import coordination
from afterworlds.services.dnd5e_state.turn import TurnCreature
from tests.pipeline.orchestrator import test_spatial_turn as spatial_rig
from tests.pipeline.orchestrator.test_character_reaction_turn import (
    _Pass,
    _spent,
    _square,
)
from tests.pipeline.orchestrator.test_creature_move_turn import _ledger, _move
from tests.pipeline.orchestrator.test_encounter_movement import _kinds, _reader
from tests.pipeline.orchestrator.test_opportunity_attack_turn import (
    SOJOURNER,
    _Sequences,
)
from tests.pipeline.orchestrator.test_spatial_turn import _make_rig, _Rig
from tests.pipeline.rpg.test_creature_moves import _with_walk
from tests.pipeline.rpg.test_reactions import GOBLIN_TEMPLATE
from tests.pipeline.rpg.test_weapon_attacks import CLUB, _creature, hands_for
from tests.rpg_characters import srd_character

#: An open gate on the line between Kael's square (B5) and C5.
GATE = "gate"


def _gate() -> Feature:
    return Feature(
        feature_id=GATE,
        kind="door",
        label="gate",
        edge=Edge(orient="v", col=2, row=4),
        state="open",
        fits="medium",
        blocks_sight="full",
    )


def _setup(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    response: ReadyResponse,
    squares: tuple[str, ...] | None = None,
    extra: tuple[Token, ...] = (),
    features: tuple[Feature, ...] = (),
) -> tuple[_Rig, _Pass, _Sequences, TurnCreature]:
    """The mill yard with an open gate beside Kael, in combat: Kael's turn
    came first and readied *response* for the goblin entering *squares*,
    by default C5 (the club) or D5 (the gate); the goblin's turn is
    begun."""
    goblin = _creature(GOBLIN_TEMPLATE, hp=10)
    kael = srd_character()
    monkeypatch.setattr(spatial_rig, "srd_character", lambda: kael)
    snapshot = fixture.build(
        fixture.FixtureRefs(
            hero_ref=f"character:{kael.sheet_id}",
            goblin_ref=f"creature:{goblin.subject_id}",
        ),
        with_hidden=False,
    )
    snapshot = snapshot.model_copy(
        update={
            "features": (*snapshot.features, _gate(), *features),
            "tokens": (*snapshot.tokens, *extra),
        }
    )
    adjudication = _Pass(session_factory, goblin)
    sequences = _Sequences()
    rig = _make_rig(
        session_factory,
        snapshot,
        coordination_reader=_reader(session_factory),
        adjudication=adjudication,
        sequences=sequences,
        subject_loader=adjudication._subject,  # noqa: SLF001
    )
    adjudication.sheet = rig.sheet
    hero = SubjectReference(kind="character", subject_id=rig.sheet.sheet_id)
    goblin_ref = SubjectReference(kind="creature", subject_id=goblin.subject_id)
    order = (
        InitiativeEntry(subject=hero, total=15),
        InitiativeEntry(subject=goblin_ref, total=9),
    )
    if squares is None:
        squares = ("C5",) if response.kind == "attack" else ("D5",)
    held = ReadiedAction(
        reactor=hero,
        trigger=ReadyTrigger(squares=squares, by=goblin_ref),
        response=response,
    )
    with session_factory() as s:
        read = coordination.read(s, rig.story_id)
        doc, start = coordination.start_encounter(
            read.document, order, encounter_id=uuid4()
        )
        doc, begin = coordination.apply_edge(doc, "begin", hero, begun_this_turn=False)
        doc, readied = coordination.ready(doc, held)
        doc, end = coordination.apply_edge(doc, "end", hero, begun_this_turn=True)
        doc, g_begin = coordination.apply_edge(
            doc, "begin", goblin_ref, begun_this_turn=False
        )
        coordination.commit(
            s,
            read,
            doc,
            (start, begin, readied, end, g_begin),
            turn_id=uuid4(),
            now="t",
        )
        s.commit()
    return rig, adjudication, sequences, goblin


@pytest.fixture()
def club(session_factory: Any, monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.setattr(creature_moves, "_template_facts", _with_walk)
    response = ReadyResponse(kind="attack", weapon_item_id=CLUB.item_id)
    rig, adjudication, sequences, goblin = _setup(
        session_factory, monkeypatch, response
    )
    yield rig, adjudication, sequences, goblin
    rig.orch.close()


@pytest.fixture()
def club_far_and_near(session_factory: Any, monkeypatch: pytest.MonkeyPatch) -> Any:
    """The club readied for E7, out of its reach from B5, and C5, in it."""
    monkeypatch.setattr(creature_moves, "_template_facts", _with_walk)
    response = ReadyResponse(kind="attack", weapon_item_id=CLUB.item_id)
    rig, adjudication, sequences, goblin = _setup(
        session_factory, monkeypatch, response, ("E7", "C5")
    )
    yield rig, adjudication, sequences, goblin
    rig.orch.close()


#: A closed door on the line between C5 and C4, which the goblin opens from
#: C5 on its way north.
NORTH_DOOR = "north-door"


@pytest.fixture()
def club_before_a_door(session_factory: Any, monkeypatch: pytest.MonkeyPatch) -> Any:
    """The club readied for C5, with a closed door north of C5."""
    monkeypatch.setattr(creature_moves, "_template_facts", _with_walk)
    response = ReadyResponse(kind="attack", weapon_item_id=CLUB.item_id)
    door = Feature(
        feature_id=NORTH_DOOR,
        kind="door",
        label="north door",
        edge=Edge(orient="h", col=2, row=4),
        state="closed",
        fits="medium",
        blocks_sight="full",
    )
    rig, adjudication, sequences, goblin = _setup(
        session_factory, monkeypatch, response, features=(door,)
    )
    yield rig, adjudication, sequences, goblin
    rig.orch.close()


@pytest.fixture()
def gate_behind_an_ally(session_factory: Any, monkeypatch: pytest.MonkeyPatch) -> Any:
    """The gate readied for D5, where another goblin stands."""
    monkeypatch.setattr(creature_moves, "_template_facts", _with_walk)
    response = ReadyResponse(kind="close_door", door_id=GATE)
    ally = Token(
        token_id="ally",
        glyph="g",
        ref=f"creature:{uuid4()}",
        side="hostile",
        label="goblin",
        square=(3, 4),
    )
    rig, adjudication, sequences, goblin = _setup(
        session_factory, monkeypatch, response, extra=(ally,)
    )
    yield rig, adjudication, sequences, goblin
    rig.orch.close()


@pytest.fixture()
def gate(session_factory: Any, monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.setattr(creature_moves, "_template_facts", _with_walk)
    response = ReadyResponse(kind="close_door", door_id=GATE)
    rig, adjudication, sequences, goblin = _setup(
        session_factory, monkeypatch, response
    )
    yield rig, adjudication, sequences, goblin
    rig.orch.close()


def _attack(goblin: TurnCreature, **over: Any) -> dict[str, Any]:
    return {
        "check_label": "Kael's readied attack",
        "subsystem_tag": "attack",
        "visibility": RollVisibility.SHOWN.value,
        "operation": "weapon_attack",
        "reaction_to": reactions.ready_offer_for(fixture.GOBLIN),
        "weapon_attack": {
            "weapon_item_id": str(CLUB.item_id),
            "target": {"kind": "creature", "subject_id": str(goblin.subject_id)},
            "range": "within_reach",
            "cover": "none",
            "attacker_light": "bright",
            "target_light": "bright",
            "hands": hands_for(CLUB).model_dump(mode="json"),
            **over,
        },
    }


def _shut() -> dict[str, Any]:
    return {
        "check_label": "Kael shuts the gate",
        "subsystem_tag": "interaction",
        "visibility": RollVisibility.SHOWN.value,
        "operation": "close_door",
        "reaction_to": reactions.ready_offer_for(fixture.GOBLIN),
    }


def _hero(rig: _Rig) -> SubjectReference:
    return SubjectReference(kind="character", subject_id=rig.sheet.sheet_id)


def _document(rig: _Rig) -> Any:
    with rig.session_factory() as s:
        return coordination.read(s, rig.story_id).document


def _announced(yard: Any, *rolls: dict[str, Any]) -> Any:
    rig, adjudication, _, _ = yard
    adjudication.rolls = list(rolls)
    result = rig.turn("Kael waits by the gate.")
    assert (
        result.disposition is PipelineDisposition.DELIVERED
    ), result.pipeline_error_summary
    return result


def _gate_state(rig: _Rig) -> str | None:
    door = rig.revisions()[-1].snapshot.feature(GATE)
    assert door is not None
    return door.state


def test_the_goblin_stops_where_it_enters_the_readied_squares(club: Any) -> None:
    rig, _, sequences, goblin = club
    _announced(
        club,
        _move(goblin, "C5", "C4", aware_of=[fixture.HERO], after_hit="keep_going"),
        _attack(goblin),
    )
    start = sequences.started
    assert start is not None
    # The Sojourner is asked; nothing is taken for them.
    assert start.pause.decision is not None and start.pause.roll is None
    [moved] = start.records
    assert moved.creature_move is not None
    paused_by = moved.creature_move.paused_by
    assert paused_by is not None and paused_by.startswith(reactions.READY_PREFIX)
    assert moved.creature_move.ahead[-1] == "C4"
    assert _square(rig, fixture.GOBLIN) == "C5"
    # The Writer hears that it came into the readied squares, not that it is
    # leaving Kael's reach.
    [facts] = _ledger(rig, "rpg_creature_movement")
    [fact] = json.loads(facts)["creature_moves"]
    assert fact["entered_your_readied_squares"] is True
    assert "about_to_leave_your_reach" not in fact
    # Their Ready is still held while they decide.
    assert coordination.readied(_document(rig), _hero(rig)) is not None


def test_an_entry_out_of_reach_waits_for_one_the_club_can_reach(
    club_far_and_near: Any,
) -> None:
    rig, _, sequences, goblin = club_far_and_near
    _announced(
        club_far_and_near,
        _move(goblin, "E7", "C5", aware_of=[fixture.HERO], after_hit="stop"),
        _attack(goblin),
    )
    start = sequences.started
    assert start is not None
    [moved] = start.records
    assert moved.creature_move is not None
    paused_by = moved.creature_move.paused_by
    assert paused_by is not None and paused_by.startswith(reactions.READY_PREFIX)
    # Not at E7, out of the club's reach, but at C5, beside Kael.
    assert "E7" in moved.creature_move.travelled
    assert moved.creature_move.travelled[-1] == "C5"
    assert _square(rig, fixture.GOBLIN) == "C5"


def test_the_door_ahead_stays_shut_until_the_ready_resolves(
    club_before_a_door: Any,
) -> None:
    """Codex round 6: the Ready comes as the goblin enters C5, before it
    opens the north door from there (ADR-015b 15b-40/43), so the paused
    scene still has that door shut."""
    rig, _, sequences, goblin = club_before_a_door
    _announced(
        club_before_a_door,
        _move(goblin, "C5", "C4", aware_of=[fixture.HERO], after_hit="stop"),
        _attack(goblin),
    )
    start = sequences.started
    assert start is not None
    [moved] = start.records
    assert moved.creature_move is not None
    paused_by = moved.creature_move.paused_by
    assert paused_by is not None and paused_by.startswith(reactions.READY_PREFIX)
    assert _square(rig, fixture.GOBLIN) == "C5"
    door = rig.revisions()[-1].snapshot.feature(NORTH_DOOR)
    assert door is not None and door.state == "closed"


def test_a_ready_set_off_where_the_creature_can_t_stop_is_refused(
    gate_behind_an_ally: Any,
) -> None:
    rig, adjudication, sequences, goblin = gate_behind_an_ally
    adjudication.rolls = [
        _move(goblin, "D5", "C4", aware_of=[fixture.HERO]),
        _shut(),
    ]
    before = rig.revisions()
    result = rig.turn("Kael waits by the gate.")
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "can't stop in" in (result.pipeline_error_summary or "")
    assert rig.revisions() == before
    assert sequences.started is None


def test_an_offer_is_required_when_the_route_enters_the_readied_squares(
    club: Any,
) -> None:
    rig, adjudication, sequences, goblin = club
    adjudication.rolls = [
        _move(goblin, "C5", "C4", aware_of=[fixture.HERO], after_hit="stop")
    ]
    before = rig.revisions()
    result = rig.turn("Kael waits.")
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    assert rig.revisions() == before
    assert sequences.started is None


def test_the_offer_must_use_the_readied_weapon_on_the_mover(club: Any) -> None:
    rig, adjudication, sequences, goblin = club
    adjudication.rolls = [
        _move(goblin, "C5", "C4", aware_of=[fixture.HERO], after_hit="stop"),
        _shut(),
    ]
    result = rig.turn("Kael waits.")
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "readied" in (result.pipeline_error_summary or "")
    assert sequences.started is None


def test_a_route_that_never_enters_the_squares_asks_nothing(club: Any) -> None:
    rig, adjudication, sequences, goblin = club
    adjudication.rolls = [_move(goblin, "E8")]
    result = rig.turn("Kael waits.")
    assert (
        result.disposition is PipelineDisposition.DELIVERED
    ), result.pipeline_error_summary
    assert _square(rig, fixture.GOBLIN) == "E8"
    assert sequences.started is None
    assert coordination.readied(_document(rig), _hero(rig)) is not None


def test_disengaging_does_not_spare_the_goblin_a_ready(club: Any) -> None:
    rig, _, sequences, goblin = club
    _announced(
        club,
        _move(
            goblin,
            "C5",
            "C4",
            aware_of=[fixture.HERO],
            after_hit="stop",
            disengage=True,
        ),
        _attack(goblin),
    )
    assert sequences.started is not None
    assert _square(rig, fixture.GOBLIN) == "C5"


def test_the_gate_is_offered_where_the_goblin_enters_its_squares(gate: Any) -> None:
    rig, _, sequences, goblin = gate
    _announced(gate, _move(goblin, "D5", "C4", aware_of=[fixture.HERO]), _shut())
    start = sequences.started
    assert start is not None
    assert start.pause.decision is not None
    assert _square(rig, fixture.GOBLIN) == "D5"
    assert _gate_state(rig) == "open"


def test_a_shut_gate_s_ready_is_not_offered_when_the_gate_is_already_shut(
    gate: Any,
) -> None:
    rig, adjudication, sequences, goblin = gate
    with rig.session_factory() as s:
        head = rig.revisions()[-1]
        store.stage_revision(
            s,
            map_id=head.map_id,
            updates=[
                SetFeatureState(
                    base_revision=head.revision, feature_id=GATE, state="closed"
                )
            ],
            base_revision=head.revision,
            now=datetime.now(tz=UTC),
        )
        s.commit()
    adjudication.rolls = [_move(goblin, "D5", "C4", aware_of=[fixture.HERO])]
    result = rig.turn("Kael waits.")
    assert (
        result.disposition is PipelineDisposition.DELIVERED
    ), result.pipeline_error_summary
    assert sequences.started is None
    assert _square(rig, fixture.GOBLIN) == "C4"


def _answer(
    rig: _Rig,
    sequences: _Sequences,
    goblin: TurnCreature,
    *,
    taken: bool,
    goes_on: bool,
    door: bool = False,
) -> Any:
    """Resume once the Sojourner answered: the offer's record as the
    sequence resolved it, the move a checkpoint already delivered."""
    start = sequences.started
    assert start is not None
    [moved] = start.records
    assert moved.creature_move is not None
    hero = SubjectRef(kind="character", subject_id=rig.sheet.sheet_id)
    struck = taken and not door
    offer = ResolvedAdjudicationRecord(
        check_label="Kael's readied action",
        visibility=RollVisibility.SHOWN,
        expression="1d20+2" if struck else "",
        raw_rolls=(15,) if struck else (),
        modifiers_json=json.dumps(
            {"operation": "close_door" if door else "weapon_attack"}
        ),
        total=17 if struck else 0,
        outcome="success" if struck else "undetermined",
        sheet_effects=(),
        source="player",
        gm_cheating_at_roll=False,
        door_closed=GATE if door and taken else None,
        reaction=ReactionRef(
            trigger_id=moved.creature_move.paused_by or "",
            reactor=hero,
            taken=taken,
            move_goes_on=goes_on,
        ),
    )
    records = (moved, offer)
    with rig.session_factory() as s:
        read = coordination.read(s, rig.story_id)
    state = rig.orch._rpg_session_resolver(rig.story_id)  # noqa: SLF001
    sequences.delivery = Delivery(
        bundle=SimpleNamespace(  # type: ignore[arg-type]
            originating_user_input="Kael waits by the gate.",
            writer_views=tuple(
                D20RulesSystemAdapter().to_writer_view(r) for r in records
            ),
            session_id=state.session_id,
            character_id=rig.sheet.sheet_id,
            sequence_id=start.sequence_id,
        ),
        records=records,
        events=(),
        prepared=SimpleNamespace(  # type: ignore[arg-type]
            sheet=rig.sheet,
            subjects={("creature", str(goblin.subject_id)): goblin},
            coordination=read,
            discovery=None,
        ),
        revision=2,
        delivered=1,
    )
    result = rig.orch.orchestrate_rpg_resume(
        rig.story_id,
        rig.node_id,
        start.sequence_id,
        access_path=RuntimeAccessPath.HOSTED,
        sojourner_id=SOJOURNER,
    )
    assert (
        result.disposition is PipelineDisposition.DELIVERED
    ), result.pipeline_error_summary
    return result


def test_shutting_the_gate_spends_the_reaction_and_the_goblin_goes_on(
    gate: Any,
) -> None:
    rig, _, sequences, goblin = gate
    _announced(gate, _move(goblin, "D5", "C4", aware_of=[fixture.HERO]), _shut())
    spent = _spent(rig, goblin)
    assert spent is not None
    before = len(rig.revisions())
    _answer(rig, sequences, goblin, taken=True, goes_on=True, door=True)
    revisions = rig.revisions()
    # The gate's revision first, then the rest of the move on top of it.
    assert len(revisions) == before + 2
    shut = revisions[-2].snapshot.feature(GATE)
    assert shut is not None and shut.state == "closed"
    assert _gate_state(rig) == "closed"
    assert _square(rig, fixture.GOBLIN) == "C4"
    assert _spent(rig, goblin) == spent + 5
    document = _document(rig)
    assert coordination.reaction_spent(document, _hero(rig))
    assert coordination.readied(document, _hero(rig)) is None
    assert "reaction" in _kinds(rig)


def test_letting_the_goblin_through_keeps_the_ready(gate: Any) -> None:
    rig, _, sequences, goblin = gate
    _announced(gate, _move(goblin, "D5", "C4", aware_of=[fixture.HERO]), _shut())
    _answer(rig, sequences, goblin, taken=False, goes_on=True, door=True)
    assert _gate_state(rig) == "open"
    assert _square(rig, fixture.GOBLIN) == "C4"
    document = _document(rig)
    assert not coordination.reaction_spent(document, _hero(rig))
    assert coordination.readied(document, _hero(rig)) is not None


def test_a_readied_hit_the_gamemaster_said_stops_it_leaves_it_there(
    club: Any,
) -> None:
    rig, _, sequences, goblin = club
    _announced(
        club,
        _move(goblin, "C5", "C4", aware_of=[fixture.HERO], after_hit="stop"),
        _attack(goblin),
    )
    before = len(rig.revisions())
    _answer(rig, sequences, goblin, taken=True, goes_on=False)
    assert _square(rig, fixture.GOBLIN) == "C5"
    assert len(rig.revisions()) == before
    facts = _ledger(rig, "rpg_creature_movement")
    [fact] = json.loads(facts[-1])["creature_moves"]
    assert fact["stays_at"] == "C5"
    assert fact["stopped_after_your_readied_action"] is True
    document = _document(rig)
    assert coordination.readied(document, _hero(rig)) is None


def test_a_route_that_stops_for_both_reactions_is_refused(club: Any) -> None:
    """Interim: entering the readied square and then leaving Kael's reach
    would offer two Reactions on one move."""
    rig, adjudication, sequences, goblin = club
    adjudication.rolls = [
        _move(goblin, "C5", "D6", aware_of=[fixture.HERO], after_hit="stop"),
        _attack(goblin),
    ]
    before = rig.revisions()
    result = rig.turn("Kael waits.")
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "Ready" in (result.pipeline_error_summary or "")
    assert rig.revisions() == before
    assert sequences.started is None
