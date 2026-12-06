"""The Sojourner's own Opportunity Attack on a GameMaster creature's move
(issue #211 M2b3c2, ADR-015b 15b-39, 15b-42 and 15b-45).

A creature whose route leaves the reach of the Sojourner's character, where
the character sees it and can still react, stops at the edge of that reach.
The GameMaster offers the character's Opportunity Attack right after the
move; the Sojourner decides, since Sojourn never takes a Reaction for them
(Owner, 2026-11-25). The announce Turn is a delivery checkpoint: the move so
far is narrated, staged and spent with it. Once they answer, the rest of the
route is walked from where the creature stands, unless their hit stopped it
(the GameMaster's ``after_hit``).

The real adjudication pass runs the announce Turn with a stub provider and
the real sequence dice; the resume builds the sequence's delivery by hand,
as ``test_opportunity_attack_turn`` does.
"""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

import pytest

from afterworlds.entitlement.enums import RuntimeAccessPath
from afterworlds.mapper import coords, fixture
from afterworlds.models.dnd5e_state import InitiativeEntry, SubjectReference
from afterworlds.models.enums import RollVisibility
from afterworlds.models.rpg import ReactionRef, ResolvedAdjudicationRecord, SubjectRef
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import reactions
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.sequence import Delivery
from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
from afterworlds.services.dnd5e_state import coordination
from afterworlds.services.dnd5e_state.errors import SubjectNotFoundError
from afterworlds.services.dnd5e_state.turn import TurnCharacter, TurnCreature
from tests.pipeline.orchestrator import test_spatial_turn as spatial_rig
from tests.pipeline.orchestrator.test_creature_move_turn import _ledger, _move
from tests.pipeline.orchestrator.test_encounter_movement import _kinds, _reader
from tests.pipeline.orchestrator.test_opportunity_attack_turn import (
    SOJOURNER,
    _Sequences,
)
from tests.pipeline.orchestrator.test_spatial_turn import _make_rig, _Rig
from tests.pipeline.rpg.test_adjudication_service import _FakeProvider
from tests.pipeline.rpg.test_reactions import GOBLIN_TEMPLATE
from tests.pipeline.rpg.test_weapon_attacks import CLUB, _creature, hands_for
from tests.rpg_characters import srd_character

#: The goblin comes up beside Kael (B5) and walks on, out of the club's
#: reach at its step from C6 to D6.
PAST_KAEL = ("C6", "D6")


class _Pass:
    """The real adjudication pass, its provider stubbed to propose *rolls*;
    Kael holds a club."""

    def __init__(self, session_factory: Any, goblin: TurnCreature) -> None:
        self._factory = session_factory
        self.goblin = goblin
        self.rolls: list[dict[str, Any]] = []
        self.sheet: Any = None
        self.armed = True

    def is_adjudicable(self, sheet: object) -> bool:
        return True

    def _held(self, sheet: TurnCharacter) -> TurnCharacter:
        items = (CLUB,) if self.armed else ()
        return TurnCharacter(sheet.stored, sheet.readiness, items, sheet.index)

    def _coordination(self, story_id: UUID) -> Any:
        with self._factory() as s:
            return coordination.read(s, story_id)

    def _subject(self, _story: UUID, ref: SubjectRef) -> Any:
        if ref.kind == "creature":
            if ref.subject_id != self.goblin.subject_id:
                # As the store answers for a creature not in the story.
                raise SubjectNotFoundError(f"creature {ref.subject_id}")
            return self.goblin
        return self._held(self.sheet)

    def adjudicate(self, ctx: Any, state: Any, sheet: Any, dice: Any, **kw: Any) -> Any:
        self.sheet = sheet
        service = RpgAdjudicationPassService(
            adapter=D20RulesSystemAdapter(),
            subject_loader=self._subject,
            coordination_loader=self._coordination,
            bounded_loader=lambda _story, _ref: [],
            aura_loader=lambda _story: [],
        )
        kw["provider"] = _FakeProvider(self.rolls)
        return service.adjudicate(ctx, state, self._held(sheet), dice, **kw)


def _offer(rig: _Rig, goblin: TurnCreature, **over: Any) -> dict[str, Any]:
    return {
        "check_label": "Kael's Opportunity Attack",
        "subsystem_tag": "attack",
        "visibility": RollVisibility.SHOWN.value,
        "operation": "weapon_attack",
        "reaction_to": reactions.offer_for(fixture.GOBLIN),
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


def _setup(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> tuple[_Rig, _Pass, _Sequences, TurnCreature]:
    """The mill yard in combat, the goblin's turn begun, Kael next. Kael's
    token stands for the story's character."""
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
        InitiativeEntry(subject=goblin_ref, total=15),
        InitiativeEntry(subject=hero, total=9),
    )
    with session_factory() as s:
        read = coordination.read(s, rig.story_id)
        doc, start = coordination.start_encounter(
            read.document, order, encounter_id=uuid4()
        )
        doc, begin = coordination.apply_edge(
            doc, "begin", goblin_ref, begun_this_turn=False
        )
        coordination.commit(s, read, doc, (start, begin), turn_id=uuid4(), now="t")
        s.commit()
    return rig, adjudication, sequences, goblin


@pytest.fixture()
def yard(session_factory: Any, monkeypatch: pytest.MonkeyPatch) -> Any:
    rig, adjudication, sequences, goblin = _setup(session_factory, monkeypatch)
    yield rig, adjudication, sequences, goblin
    rig.orch.close()


def _square(rig: _Rig, token_id: str) -> str:
    token = rig.revisions()[-1].snapshot.token(token_id)
    assert token is not None and token.square is not None
    return coords.label(token.square)


def _spent(rig: _Rig, goblin: TurnCreature) -> int | None:
    with rig.session_factory() as s:
        document = coordination.read(s, rig.story_id).document
    ref = SubjectReference(kind="creature", subject_id=goblin.subject_id)
    return coordination.spent_ft(document, ref)


def _announced(
    yard: Any,
    after_hit: str = "keep_going",
    route: tuple[str, ...] = PAST_KAEL,
    aware_of: tuple[str, ...] = (fixture.HERO,),
    **over: Any,
) -> Any:
    rig, adjudication, sequences, goblin = yard
    adjudication.rolls = [
        _move(goblin, *route, aware_of=list(aware_of), after_hit=after_hit, **over),
        _offer(rig, goblin),
    ]
    result = rig.turn("I watch the goblin, club raised.")
    assert (
        result.disposition is PipelineDisposition.DELIVERED
    ), result.pipeline_error_summary
    return result


def test_the_move_stops_at_the_edge_of_kael_s_reach_and_asks_the_sojourner(
    yard: Any,
) -> None:
    rig, _, sequences, goblin = yard
    _announced(yard)
    start = sequences.started
    assert start is not None
    # They are asked, as the offer's own question; nothing is taken for them.
    assert start.pause.decision is not None
    assert start.pause.roll is None
    [moved] = start.records
    assert moved.creature_move is not None
    assert moved.creature_move.paused_by is not None
    assert moved.creature_move.ahead == ("C6", "D6")
    # The announce Turn delivers the move so far, staged with the sequence.
    assert _square(rig, fixture.GOBLIN) == "C6"
    head = rig.revisions()[-1]
    assert head.sequence_id == start.sequence_id
    assert sequences.checkpoints and sequences.checkpoints[0][1] == 1
    assert _kinds(rig)[-1] == "move"
    [facts] = _ledger(rig, "rpg_creature_movement")
    [fact] = json.loads(facts)["creature_moves"]
    assert fact["about_to_leave_your_reach"] is True
    assert fact["to"] == "C6"
    spent = _spent(rig, goblin)
    assert spent is not None and spent > 0


def test_an_offer_is_required_when_the_route_leaves_kael_s_reach(yard: Any) -> None:
    rig, adjudication, sequences, goblin = yard
    adjudication.rolls = [
        _move(goblin, *PAST_KAEL, aware_of=[fixture.HERO], after_hit="stop")
    ]
    before = rig.revisions()
    result = rig.turn("I watch the goblin.")
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "Opportunity Attack" in (result.pipeline_error_summary or "")
    assert rig.revisions() == before
    assert sequences.started is None


def test_an_offer_needs_the_goblin_s_after_hit(yard: Any) -> None:
    rig, adjudication, sequences, goblin = yard
    adjudication.rolls = [
        _move(goblin, *PAST_KAEL, aware_of=[fixture.HERO]),
        _offer(rig, goblin),
    ]
    result = rig.turn("I watch the goblin.")
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "after_hit" in (result.pipeline_error_summary or "")
    assert sequences.started is None


def test_an_unarmed_kael_cannot_be_offered_an_opportunity_attack(yard: Any) -> None:
    """Interim: an Unarmed Strike is not offered yet, so the route that
    gives one is refused before any die."""
    rig, adjudication, sequences, goblin = yard
    adjudication.armed = False
    adjudication.rolls = [
        _move(goblin, *PAST_KAEL, aware_of=[fixture.HERO], after_hit="stop"),
        _offer(rig, goblin),
    ]
    before = rig.revisions()
    result = rig.turn("I watch the goblin.")
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    assert rig.revisions() == before
    assert sequences.started is None


def test_an_offer_with_no_paused_move_is_refused(yard: Any) -> None:
    rig, adjudication, sequences, goblin = yard
    adjudication.rolls = [_move(goblin, "E8"), _offer(rig, goblin)]
    result = rig.turn("I wait.")
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    assert sequences.started is None


def test_disengaging_past_kael_asks_nothing(yard: Any) -> None:
    rig, adjudication, sequences, goblin = yard
    adjudication.rolls = [
        _move(goblin, *PAST_KAEL, aware_of=[fixture.HERO], disengage=True)
    ]
    result = rig.turn("I watch the goblin.")
    assert (
        result.disposition is PipelineDisposition.DELIVERED
    ), result.pipeline_error_summary
    assert _square(rig, fixture.GOBLIN) == "D6"
    assert sequences.started is None


def _answer(
    rig: _Rig,
    sequences: _Sequences,
    goblin: TurnCreature,
    *,
    taken: bool,
    goes_on: bool,
) -> Any:
    """Resume once the Sojourner answered: the offer's record as the
    sequence resolved it, the move a checkpoint already delivered."""
    start = sequences.started
    assert start is not None
    [moved] = start.records
    assert moved.creature_move is not None
    hero = SubjectRef(kind="character", subject_id=rig.sheet.sheet_id)
    offer = ResolvedAdjudicationRecord(
        check_label="Kael's Opportunity Attack",
        visibility=RollVisibility.SHOWN,
        expression="" if not taken else "1d20+2",
        raw_rolls=() if not taken else (15,),
        modifiers_json=json.dumps({"operation": "weapon_attack"}),
        total=0 if not taken else 17,
        outcome="undetermined" if not taken else "success",
        sheet_effects=(),
        source="player",
        gm_cheating_at_roll=False,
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
            originating_user_input="I watch the goblin, club raised.",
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


def test_letting_it_go_walks_the_rest_of_the_goblin_s_route(yard: Any) -> None:
    rig, _, sequences, goblin = yard
    _announced(yard)
    spent = _spent(rig, goblin)
    assert spent is not None
    _answer(rig, sequences, goblin, taken=False, goes_on=True)
    assert _square(rig, fixture.GOBLIN) == "D6"
    assert sequences.started is not None
    assert rig.revisions()[-1].sequence_id == sequences.started.sequence_id
    # The rest's movement counts against the goblin's turn.
    assert _spent(rig, goblin) == spent + 5
    assert len(sequences.completed) == 1
    facts = _ledger(rig, "rpg_creature_movement")
    [fact] = json.loads(facts[-1])["creature_moves"]
    assert (fact["from"], fact["to"]) == ("C6", "D6")
    # A declined attack spends no Reaction.
    with rig.session_factory() as s:
        document = coordination.read(s, rig.story_id).document
    hero = SubjectReference(kind="character", subject_id=rig.sheet.sheet_id)
    assert not coordination.reaction_spent(document, hero)


def test_a_hit_the_gamemaster_said_stops_it_leaves_it_where_it_stands(
    yard: Any,
) -> None:
    rig, _, sequences, goblin = yard
    _announced(yard, after_hit="stop")
    spent = _spent(rig, goblin)
    before = len(rig.revisions())
    _answer(rig, sequences, goblin, taken=True, goes_on=False)
    assert _square(rig, fixture.GOBLIN) == "C6"
    assert len(rig.revisions()) == before
    assert _spent(rig, goblin) == spent
    facts = _ledger(rig, "rpg_creature_movement")
    [fact] = json.loads(facts[-1])["creature_moves"]
    assert fact["stays_at"] == "C6"
    with rig.session_factory() as s:
        document = coordination.read(s, rig.story_id).document
    hero = SubjectReference(kind="character", subject_id=rig.sheet.sheet_id)
    assert coordination.reaction_spent(document, hero)


def test_the_rest_keeps_the_route_past_a_party_member_it_did_not_know_of(
    yard: Any,
) -> None:
    """The goblin, not knowing Kael is there, Dashes to come back past him
    to B5, his square. The pause keeps that whole route as the rest, so
    letting it go walks it and the goblin runs into Kael, rather than the
    rest ending where the first look stopped it."""
    rig, _, sequences, goblin = yard
    _announced(yard, route=("C6", "D6", "C6", "B5"), aware_of=(), dash=True)
    start = sequences.started
    assert start is not None
    [moved] = start.records
    assert moved.creature_move is not None
    assert moved.creature_move.ahead == ("C6", "D6", "C6", "B5")
    _answer(rig, sequences, goblin, taken=False, goes_on=True)
    assert _square(rig, fixture.GOBLIN) == "C6"
    facts = _ledger(rig, "rpg_creature_movement")
    [fact] = json.loads(facts[-1])["creature_moves"]
    assert fact["stopped_short"] is True
