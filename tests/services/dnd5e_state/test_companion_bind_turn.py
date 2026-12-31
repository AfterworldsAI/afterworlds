"""#231 M2 S1 (OD-M2-1): the GameMaster binds and releases a classed
companion in an ordinary delivered Turn.

The real orchestrator and adjudication pass service run on a real database;
the provider is scripted (``test_sheet_correction_turn.rig``), with the
production companion checker attached. What is proved: a bind in a Turn
with no roll is judged before narration and written with the delivered Turn
(sheet, holdings and ``bound`` event, naming the Turn); a Turn that fails
after it rolls back whole and the retry binds once; a bind beside a roll, an
illegal sheet or no registry fails the Turn and writes nothing; a release is
delivered and keeps the sheet. P-BIND-01, P-BIND-02, K-12."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any
from uuid import UUID

import pytest
import sqlalchemy as sa

from afterworlds.api.pipeline_wiring import _make_rpg_companion_checker
from afterworlds.persistence.orm.character_sheet import RpgCharacterSheetBaseORM
from afterworlds.persistence.orm.dnd5e_state import RpgCompanionEventORM
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.services import companions
from tests.services.dnd5e_state.conftest import Table
from tests.services.dnd5e_state.test_companion_bind import _proposal
from tests.services.dnd5e_state.test_experience_award_turn import (
    ROLL,
    playing,
    proposals,
)
from tests.services.dnd5e_state.test_sheet_correction_turn import GameMaster, Rig, rig
from tests.services.dnd5e_state.test_sheet_repair import reloaded

Seeder = Callable[..., None]


def _bind(maximum: int = 11, **updates: Any) -> dict[str, Any]:
    """The shared legal bind (``test_companion_bind._proposal``: on C28 its
    starting equipment and coins), as the GameMaster proposes it."""
    return _proposal(maximum, **updates).model_dump(mode="json", exclude_none=True)


def _rig(table: Table, story: UUID, *parts: Any, checker: bool = True) -> Rig:
    r = rig(table, story, GameMaster(list(parts)))
    if checker:
        service = r.orch._rpg_adjudication_service  # noqa: SLF001 - test wiring
        service._companion_checker = _make_rpg_companion_checker(table.factory)
    return r


def _registry(table: Table, story: UUID) -> tuple[list[tuple[str, str]], int]:
    with table.factory() as s:
        events = [
            (k, t)
            for k, t in s.execute(
                sa.select(RpgCompanionEventORM.kind, RpgCompanionEventORM.turn_id)
                .where(RpgCompanionEventORM.story_id == str(story))
                .order_by(RpgCompanionEventORM.sequence)
            ).all()
        ]
        sheets = s.execute(
            sa.select(sa.func.count()).where(
                RpgCharacterSheetBaseORM.story_id == str(story)
            )
        ).scalar_one()
    return events, sheets


def test_a_bind_is_delivered_with_the_turn(table: Table, srd_content: Seeder) -> None:
    story, hero = playing(table, srd_content)
    before = reloaded(table, hero)
    r = _rig(table, story, proposals(companion_bind=_bind()))
    try:
        result = r.turn("A sellsword named Tamsin offers to travel with us.")
    finally:
        r.orch.close()
    assert (
        result.disposition is PipelineDisposition.DELIVERED
    ), result.pipeline_error_summary
    [asked] = r.gamemaster.requests
    schema = asked.tool_definitions[0].input_schema["properties"]
    assert {"companion_bind", "companion_release"} <= schema.keys()
    events, sheets = _registry(table, story)
    assert events == [("bound", str(result.turn_id))] and sheets == 2
    with table.factory() as s:
        [(sheet, found)] = companions.open_companions(s, story).items()
    assert found.label == "Tamsin" and found.treatment.as_character
    assert reloaded(table, hero) == before  # the hero is untouched
    told = "\n".join(
        e.content for e in r.writer.calls[-1][0].pass_forward_ledger.entries
    )
    assert "Tamsin joins the party" in told and str(sheet) not in told


def test_a_failed_turn_binds_nothing_and_its_retry_binds_once(
    table: Table, srd_content: Seeder
) -> None:
    story, _ = playing(table, srd_content)
    r = _rig(table, story, proposals(companion_bind=_bind()))
    r.writer.raise_exc = RuntimeError("the Writer failed")
    try:
        assert r.turn().disposition is not PipelineDisposition.DELIVERED
        assert _registry(table, story) == ([], 1)
        r.writer.raise_exc = None
        assert r.turn().disposition is PipelineDisposition.DELIVERED
        # The same companion again is a second sheet: refused, nothing written.
        assert r.turn().disposition is PipelineDisposition.PIPELINE_ERROR
    finally:
        r.orch.close()
    events, sheets = _registry(table, story)
    assert [k for k, _ in events] == ["bound"] and sheets == 2


@pytest.mark.parametrize(
    ("part", "checker", "named"),
    [
        (proposals(rolls=[ROLL], companion_bind=_bind()), True, "proposes no roll"),
        (proposals(companion_bind=_bind(maximum=12)), True, "hit_points.maximum"),
        (proposals(companion_bind=_bind(picks=[])), True, "open choice"),
        (proposals(companion_bind=_bind()), False, "cannot be registered here"),
        (
            proposals(
                companion_bind={
                    k: v for k, v in _bind().items() if k != "zero_hit_point_treatment"
                }
            ),
            True,
            "schema validation",
        ),
    ],
    ids=[
        "beside_a_roll",
        "illegal_maximum",
        "open_choice",
        "no_registry",
        "no_treatment",
    ],
)
def test_an_unusable_bind_fails_the_turn_and_writes_nothing(
    table: Table, srd_content: Seeder, part: Any, checker: bool, named: str
) -> None:
    story, hero = playing(table, srd_content)
    before = reloaded(table, hero)
    r = _rig(table, story, part, checker=checker)
    try:
        result = r.turn()
    finally:
        r.orch.close()
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    assert named in (result.pipeline_error_summary or "")
    assert _registry(table, story) == ([], 1)
    assert reloaded(table, hero) == before and r.writer.calls == []


def test_the_prompt_states_the_companion_contract() -> None:
    """Prompt v56 (v55 proposed amendment M-6), as production loads it."""
    from afterworlds.pipeline.rpg.service import load_adjudication_prompt

    prompt = " ".join(load_adjudication_prompt().split())
    # v56 stays in the version history under v57 (#231 M2 Retaliation offers).
    assert "; v56 (CRD Issue 15d, #231 M2 integration" in prompt
    assert "v55 (CRD Issue 15d, #231 M2 classed companions" in prompt
    for text in (
        "The Sojourner never directs one",
        "`zero_hit_point_treatment`, which is your choice for that individual",
        "give each option key in `picks`",
        "A bind always creates a new person with a new sheet",
        "companion cannot bear the hero's name",
        "A released companion returns with `companion_resume`, naming its exact",
        "It is refused while the companion is in a tracked encounter",
        "every roll of that Turn names the companion as its `actor`",
        "Name it among the combatants of `start_encounter` like the hero",
        "judge its part's `knowledge` like any other helper's",
        "A companion cannot yet join a fight under way",
        "naming itself as both `mover` and `actor`",
        "or its `decline_reaction` (the companion its `actor` and `subject`)",
        "its Bonus Action with `bonus_action`",
        "A companion gains a level only by your `companion_advance`",
        "A companion's rest step names the companion as its `subject` too",
        "but a Turn begins at most one turn",
        "stand as resolved, never run again",
        "with two exceptions: a classed companion's reach",
        "the Sojourner's offer after it",
        "give the creature's `creature_attack` on the companion",
        "has already taken their action (or their Bonus Action",
        "is refused by name",
    ):
        assert text in prompt, text
    assert "cannot yet advance" not in prompt
    assert "cannot yet move on the map" not in prompt
    assert "or the reach of more than one party member" not in prompt


def test_a_release_is_delivered_and_keeps_the_sheet(
    table: Table, srd_content: Seeder
) -> None:
    story, hero = playing(table, srd_content)
    r = _rig(table, story, proposals(companion_bind=_bind()))
    try:
        assert r.turn().disposition is PipelineDisposition.DELIVERED
        with table.factory() as s:
            [sheet] = companions.open_companions(s, story)
        release = {
            "subject": {"kind": "character", "subject_id": str(sheet)},
            "reason": "Tamsin heads home",
        }
        hero_release = {
            **release,
            "subject": {"kind": "character", "subject_id": str(hero)},
        }
        r.gamemaster.parts = [proposals(companion_release=hero_release)]
        refused = r.turn()
        assert refused.disposition is PipelineDisposition.PIPELINE_ERROR
        assert companions.NOT_A_COMPANION in (refused.pipeline_error_summary or "")
        r.gamemaster.parts = [proposals(companion_release=release)]
        assert r.turn().disposition is PipelineDisposition.DELIVERED
    finally:
        r.orch.close()
    events, sheets = _registry(table, story)
    assert [k for k, _ in events] == ["bound", "released"] and sheets == 2
    with table.factory() as s:
        assert companions.open_companions(s, story) == {}
    assert reloaded(table, sheet)[1].hit_points is not None
