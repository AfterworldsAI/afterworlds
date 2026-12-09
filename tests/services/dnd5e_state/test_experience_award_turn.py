"""CRD Issue 15d -- the GameMaster awards Experience Points in an ordinary
Turn, and the player gains the level from the sheet.

The real orchestrator and adjudication pass service run on a real database
with the recorded C14 successor's records behind the binding; the provider is
scripted (``test_sheet_correction_turn.rig``). What is proved: an award in a
Turn with no roll is written with the delivered Turn, once, with its event,
and the Writer is told the amount and total but not the reason; a Turn that
fails after the award rolls back whole and the next Turn's award is the only
one; an award beside a roll, or an unusable one (including any creature
reward, refused typed whatever amount it states), fails the Turn and writes
nothing; and the level the award reaches is gained through the player's
seam, not by the award. That no creature of the story blocks a challenge
award, and that a refusal names none, is proved over HTTP in
``test_xp_advancement_on_published_release``; a creature reward paid for a
proven defeat, in ``test_creature_reward_on_published_release``.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any
from uuid import UUID

import pytest
import sqlalchemy as sa

from afterworlds.api import rpg_sheet as seam
from afterworlds.api.dto import RpgSheetAdvanceRequest
from afterworlds.models.enums import RpgPlayStatus
from afterworlds.persistence.crud.session_state import (
    get_rpg_session_state_by_story,
    update_rpg_session_state,
)
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.provider._models import ProviderToolCallPart
from afterworlds.pipeline.rpg.creature_rewards import REFUSAL
from tests.services.dnd5e_state.conftest import Table
from tests.services.dnd5e_state.test_sheet_advancement import events
from tests.services.dnd5e_state.test_sheet_correction_turn import GameMaster, rig
from tests.services.dnd5e_state.test_sheet_repair import in_story, reloaded
from tests.services.dnd5e_state.test_sheet_revision import LEVEL_1, fighter

Seeder = Callable[..., None]
REASON = "Recovered the stolen reliquary and returned it to the shrine"
OLD = fighter((LEVEL_1,), 11)


def proposals(**output: Any) -> ProviderToolCallPart:
    return ProviderToolCallPart(
        tool_name="produce_adjudication_proposals",
        tool_input={"rolls": [], **output},
    )


def awarded(amount: Any = 300, reason: str = REASON) -> ProviderToolCallPart:
    return proposals(
        experience_award={"basis": "challenge", "amount": amount, "reason": reason}
    )


def playing(table: Table, srd_content: Seeder) -> tuple[UUID, UUID]:
    story, sheet = in_story(table, srd_content, OLD)
    with table.factory() as s, s.begin():
        state = get_rpg_session_state_by_story(s, story)
        assert state is not None
        update_rpg_session_state(
            s, state.model_copy(update={"play_status": RpgPlayStatus.IN_PLAY})
        )
    return story, sheet


def test_an_award_is_delivered_with_the_turn_and_a_level_is_the_players(
    table: Table, srd_content: Seeder
) -> None:
    story, sheet = playing(table, srd_content)
    r = rig(table, story, GameMaster([awarded()]))
    try:
        result = r.turn("I set the reliquary back on the shrine.")
    finally:
        r.orch.close()
    assert (
        result.disposition is PipelineDisposition.DELIVERED
    ), result.pipeline_error_summary
    # The ordinary request offers the award field; nothing forced a second call.
    [asked] = r.gamemaster.requests
    assert asked.forced_tool_name == "produce_adjudication_proposals"
    schema = asked.tool_definitions[0].input_schema["properties"]
    assert "experience_award" in schema
    revision, state = reloaded(table, sheet)
    assert (revision, state.experience_points) == (2, 300)
    assert state.model_dump(exclude={"experience_points"}) == OLD.model_dump(
        exclude={"experience_points"}
    )
    [(kind, at, turn, payload)] = events(table, story)
    assert (kind, at, turn) == ("awarded", 1, str(result.turn_id))
    assert (payload["amount"], payload["reason"]) == (300, REASON)
    told = "\n".join(
        e.content for e in r.writer.calls[-1][0].pass_forward_ledger.entries
    )
    assert "300 Experience Points, for a total of 300" in told
    assert REASON not in told
    # The award made a level available; it did not gain it.
    view = seam.read_sheet_view(table.factory, story)
    assert (view.level, view.experience_points, view.advancement_available) == (
        1,
        300,
        True,
    )
    assert view.next_level_at == 300 and view.reached_level == 2
    done = seam.run_sheet_advance(
        table.factory,
        story,
        RpgSheetAdvanceRequest(
            expected_sheet_revision=2,
            class_record_key="classes.fighter",
            method="fixed",
            confirm=True,
        ),
    )
    assert (done.level, done.maximum_hp, done.sheet_revision) == (2, 18, 3)
    assert [e[0] for e in events(table, story)] == ["awarded", "advanced"]


def test_a_turn_that_fails_after_the_award_rolls_back_and_awards_once_later(
    table: Table, srd_content: Seeder
) -> None:
    story, sheet = playing(table, srd_content)
    r = rig(table, story, GameMaster([awarded()]))
    r.writer.raise_exc = RuntimeError("the Writer failed")
    try:
        assert r.turn().disposition is not PipelineDisposition.DELIVERED
        assert reloaded(table, sheet) == (1, OLD) and events(table, story) == []
        r.writer.raise_exc = None
        assert r.turn().disposition is PipelineDisposition.DELIVERED
        # A Turn with no award changes nothing.
        r.gamemaster.parts = [proposals()]
        assert r.turn().disposition is PipelineDisposition.DELIVERED
    finally:
        r.orch.close()
    revision, state = reloaded(table, sheet)
    assert (revision, state.experience_points) == (2, 300)
    assert [e[0] for e in events(table, story)] == ["awarded"]


ROLL = {
    "check_label": "Athletics",
    "subsystem_tag": "skill_check",
    "operation": "difficulty_check",
    "visibility": "shown",
}


@pytest.mark.parametrize(
    "part",
    [
        proposals(
            rolls=[ROLL],
            experience_award={"basis": "challenge", "amount": 50, "reason": REASON},
        ),
        awarded(0),
        awarded("300"),
        awarded(300, ""),
        proposals(experience_award={"basis": "challenge", "amount": 300}),
        proposals(experience_award={"amount": 300, "reason": REASON}),
        proposals(experience_award={"basis": "challenge", "reason": REASON}),
        # A creature reward is fixed by the stat block: refused, typed, with
        # or without an amount of the GameMaster's, and, with no reader to
        # prove a defeat (this rig wires none), even naming a creature.
        proposals(experience_award={"basis": "creatures", "reason": REASON}),
        proposals(
            experience_award={"basis": "creatures", "amount": 450, "reason": REASON}
        ),
        proposals(
            experience_award={
                "basis": "creatures",
                "creature": {
                    "kind": "creature",
                    "subject_id": "7f6e2a8e-0b1c-4d2e-9f3a-5b6c7d8e9f01",
                },
                "reason": REASON,
            }
        ),
    ],
    ids=[
        "beside_a_roll",
        "zero",
        "a_string",
        "no_reason",
        "missing_reason",
        "no_basis",
        "challenge_without_amount",
        "creatures",
        "creatures_with_amount",
        "creatures_without_a_reader",
    ],
)
def test_an_unusable_award_fails_the_turn_and_writes_nothing(
    table: Table, srd_content: Seeder, part: ProviderToolCallPart
) -> None:
    story, sheet = playing(table, srd_content)
    r = rig(table, story, GameMaster([part]))
    try:
        result = r.turn()
    finally:
        r.orch.close()
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    assert reloaded(table, sheet) == (1, OLD) and events(table, story) == []
    assert r.writer.calls == []
    if part.tool_input["experience_award"].get("basis") == "creatures":
        assert (result.pipeline_error_summary or "").endswith(
            f"[unsupported_capability] {REFUSAL}"
        )


MARKER = "gm-only-fixture-marker-7f3a"


@pytest.mark.parametrize(
    "part",
    [
        # Unpatched, Pydantic's error echoed each award whole (both checked to
        # carry the marker; a longer input is shown truncated).
        proposals(experience_award={"reason": MARKER}),
        proposals(experience_award={MARKER: 1}),
    ],
    ids=["missing_amount", "extra_field"],
)
def test_a_malformed_proposal_never_shows_its_content_to_the_player(
    table: Table, srd_content: Seeder, part: ProviderToolCallPart
) -> None:
    story, sheet = playing(table, srd_content)
    r = rig(table, story, GameMaster([part]))
    try:
        result = r.turn()
    finally:
        r.orch.close()
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    assert result.pipeline_error_summary == (
        "adjudication pass failed: Adjudication tool input failed schema validation"
    )
    assert MARKER not in result.model_dump_json()
    assert reloaded(table, sheet) == (1, OLD) and events(table, story) == []
    # Nothing stored anywhere carries it either (the failed Turn is rolled
    # back, and its summary is returned, not stored).
    metadata = sa.MetaData()
    metadata.reflect(table.runtime.engine)
    with table.runtime.engine.connect() as c:
        for t in metadata.sorted_tables:
            assert MARKER not in repr(c.execute(sa.select(t)).all()), t.name
