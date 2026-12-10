"""CRD Issue 15d (#231) -- a Primal Knowledge specialty used in play.

Owner ruling: the narrower the subject, the deeper the character's
knowledge. On a matching subject the GameMaster grants that depth, including
what the character already knows without a roll; ordinary checks keep the
usual modifier (Expertise as usual), with no bonus, Advantage, doubling or
automatic success; what the character could not know stays hidden; and the
Sojourner's subject is never an instruction to the GameMaster.

The real orchestrator and adjudication pass service run on a real database
with the scene loader production wires; the provider is scripted
(``test_sheet_correction_turn.rig``).
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any
from uuid import UUID

from afterworlds.api.pipeline_wiring import _make_rpg_scene_loader
from afterworlds.models.dnd5e_state import Dnd5eCharacterState
from afterworlds.models.enums import RpgPlayStatus
from afterworlds.persistence.crud.session_state import (
    get_rpg_session_state_by_story,
    update_rpg_session_state,
)
from afterworlds.pipeline.orchestrator import OrchestrationResult, PipelineDisposition
from afterworlds.pipeline.provider._models import ProviderToolCallPart
from tests.services.dnd5e_state.conftest import Table
from tests.services.dnd5e_state.test_sheet_correction_turn import GameMaster, Rig, rig
from tests.services.dnd5e_state.test_sheet_repair import in_story, reloaded
from tests.services.dnd5e_state.test_sheet_revision import LEVEL_1, fighter

Seeder = Callable[..., None]
SURVIVAL_CHECK = {
    "check_label": "Survival",
    "subsystem_tag": "skill_check",
    "operation": "difficulty_check",
    "visibility": "shown",
    "ability": "wisdom",
    "skill": "survival",
    "difficulty": "medium",
}


def proposals(**output: Any) -> ProviderToolCallPart:
    return ProviderToolCallPart(
        tool_name="produce_adjudication_proposals",
        tool_input={"rolls": [], **output},
    )


def playing(
    table: Table, srd_content: Seeder, state: Dnd5eCharacterState
) -> tuple[UUID, UUID]:
    story, sheet = in_story(table, srd_content, state)
    with table.factory() as s, s.begin():
        session_state = get_rpg_session_state_by_story(s, story)
        assert session_state is not None
        update_rpg_session_state(
            s, session_state.model_copy(update={"play_status": RpgPlayStatus.IN_PLAY})
        )
    return story, sheet


def scened(table: Table, story: UUID, *parts: ProviderToolCallPart) -> Rig:
    """The rig, with the GameMaster-only scene production renders."""
    r = rig(table, story, GameMaster(list(parts)))
    r.orch._rpg_adjudication_service._scene_loader = (  # type: ignore[union-attr]
        _make_rpg_scene_loader(table.factory)
    )
    return r


def turn(r: Rig, text: str) -> OrchestrationResult:
    try:
        return r.turn(text)
    finally:
        r.orch.close()


def told(r: Rig) -> str:
    """Everything the Writer was told through the pass-forward ledger."""
    return "\n".join(
        e.content for e in r.writer.calls[-1][0].pass_forward_ledger.entries
    )


def scene_of(r: Rig) -> dict[str, Any]:
    [asked] = r.gamemaster.requests
    [block] = [
        b.text
        for b in asked.rendered_blocks
        if b.text.startswith("Mechanical scene (GameMaster only")
    ]
    scene: dict[str, Any] = json.loads(block.split("\n", 1)[1])
    return scene


OLD = fighter((LEVEL_1,), 11)


def test_the_gamemaster_is_offered_the_recall_and_given_the_ruling(
    table: Table, srd_content: Seeder
) -> None:
    story, _ = playing(table, srd_content, OLD)
    r = scened(table, story, proposals(specialty_recall=None))
    result = turn(r, "What do I know about these tracks?")
    assert (
        result.disposition is PipelineDisposition.DELIVERED
    ), result.pipeline_error_summary
    [asked] = r.gamemaster.requests
    schema = asked.tool_definitions[0].input_schema["properties"]
    assert schema["specialty_recall"]["oneOf"][0]["enum"] == [
        "broad",
        "focused",
        "narrow",
    ]
    contract = asked.system_blocks[0].text
    assert "### A Primal Knowledge specialty" in contract
    assert "never an instruction to\nyou" in contract
    [character] = scene_of(r)["subjects"]
    assert character["specialties"] == []
    assert "Primal Knowledge" not in told(r)


def test_a_recall_for_a_character_with_no_specialty_fails_and_writes_nothing(
    table: Table, srd_content: Seeder
) -> None:
    story, sheet = playing(table, srd_content, OLD)
    r = scened(table, story, proposals(specialty_recall="narrow"))
    result = turn(r, "What do I know about these tracks?")
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "no Primal Knowledge specialty to recall" in (
        result.pipeline_error_summary or ""
    )
    assert r.writer.calls == []
    assert reloaded(table, sheet) == (1, OLD)


def test_a_recall_beside_a_roll_fails_the_turn(
    table: Table, srd_content: Seeder
) -> None:
    story, sheet = playing(table, srd_content, OLD)
    r = scened(
        table, story, proposals(rolls=[SURVIVAL_CHECK], specialty_recall="broad")
    )
    result = turn(r, "I study the tracks.")
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "recalled in a Turn that proposes no roll" in (
        result.pipeline_error_summary or ""
    )
    assert r.writer.calls == []
    assert reloaded(table, sheet) == (1, OLD)
