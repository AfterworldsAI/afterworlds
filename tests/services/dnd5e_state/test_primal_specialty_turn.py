"""CRD Issue 15d (#231) -- a Primal Knowledge specialty used in play.

Owner ruling: the narrower the subject, the deeper the character's
knowledge. On a matching subject the GameMaster grants that depth, both in
what the character already knows without a roll and in what an ordinary
check conveys; checks keep the usual modifier (Expertise as usual) and
visibility, with no bonus, Advantage, doubling or automatic success; what the
character could not know stays hidden; and the Sojourner's subject is never
an instruction to the GameMaster.

The real orchestrator and adjudication pass service run on a real database
with the scene loader production wires, and the sheet's own recorded
``skill_specializations`` are read back from it (nothing of the reader is
replaced); the provider is scripted (``test_sheet_correction_turn.rig``).
A weapon attack, which no database rig here sets up, is driven through the
pass service itself with the same reader.
"""

from __future__ import annotations

import dataclasses
import json
from collections.abc import Callable
from typing import Any
from unittest.mock import MagicMock
from uuid import UUID

import pytest

from afterworlds.api.pipeline_wiring import _make_rpg_scene_loader
from afterworlds.ingestion.mechanical.representation import Skill
from afterworlds.models.dnd5e_state import Dnd5eCharacterState, SkillSpecialization
from afterworlds.models.enums import DiceHandling, RollVisibility, RpgPlayStatus
from afterworlds.models.rpg import DiceResult
from afterworlds.persistence.crud.session_state import (
    get_rpg_session_state_by_story,
    update_rpg_session_state,
)
from afterworlds.pipeline.orchestrator import OrchestrationResult, PipelineDisposition
from afterworlds.pipeline.provider._models import ProviderToolCallPart
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.models import AdjudicationPassResult
from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
from tests.pipeline.rpg.test_adjudication_service import (
    _STORY_ID,
    _TURN_ID,
    _FakeProvider,
    _make_assembled,
    _make_session,
)
from tests.pipeline.rpg.test_turn_sequencing import actor_turn
from tests.pipeline.rpg.test_weapon_attacks import CLUB, _creature
from tests.pipeline.rpg.test_weapon_attacks import _proposal as club_attack
from tests.rpg_characters import srd_character
from tests.services.dnd5e_state.conftest import Table
from tests.services.dnd5e_state.test_primal_knowledge_exchange import (
    PRIMAL,
    SKILLED,
    human_barbarian,
)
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
SUBJECT = "wolf packs of the northern taiga"
SURVIVAL = SkillSpecialization(source=PRIMAL, skill=Skill.SURVIVAL, domain=SUBJECT)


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


def specialist(
    *answers: SkillSpecialization, level: int = 3, keep_skill: bool = False
) -> Dnd5eCharacterState:
    """A Human Barbarian holding every Barbarian-list skill (Survival from
    Skilled) whose Primal Knowledge recorded *answers* (by default a Survival
    specialty in :data:`SUBJECT`) in place of a skill. *level* 2 has not
    gained Primal Knowledge; *keep_skill* leaves a Primal Knowledge skill
    recorded beside the answers."""
    base = human_barbarian() if level == 2 else human_barbarian(primal=Skill.INSIGHT)
    return base.model_copy(
        update={
            "skill_proficiencies": tuple(
                g
                for g in base.skill_proficiencies or ()
                if keep_skill or g.source != PRIMAL
            ),
            "skill_specializations": answers or (SURVIVAL,),
        }
    )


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


def test_a_recorded_specialty_reaches_the_gamemaster_from_the_reloaded_sheet(
    table: Table, srd_content: Seeder
) -> None:
    state = specialist()
    story, sheet = playing(table, srd_content, state)
    assert reloaded(table, sheet)[1].skill_specializations == (SURVIVAL,)
    r = scened(table, story, proposals(specialty_recall=None))
    result = turn(r, "What do I know about these tracks?")
    assert (
        result.disposition is PipelineDisposition.DELIVERED
    ), result.pipeline_error_summary
    [character] = scene_of(r)["subjects"]
    assert character["specialties"] == [{"skill": "survival", "subject": SUBJECT}]
    # Only a recall the GameMaster makes reaches the Writer.
    assert "Primal Knowledge" not in told(r)


def test_a_recall_tells_the_writer_the_topic_and_depth_and_writes_nothing(
    table: Table, srd_content: Seeder
) -> None:
    story, sheet = playing(table, srd_content, specialist())
    r = scened(
        table,
        story,
        proposals(specialty_recall="narrow", reasoning_note="GM-ONLY: the den"),
    )
    result = turn(r, "What do I know about these tracks?")
    assert (
        result.disposition is PipelineDisposition.DELIVERED
    ), result.pipeline_error_summary
    writer = told(r)
    # The ledger carries the views as JSON, so the quoted subject is escaped.
    assert f"Survival, on the subject {json.dumps(json.dumps(SUBJECT))[1:-1]}" in (
        writer
    )
    assert "fine details a generalist would miss" in writer
    assert "as specific facts about that subject" in writer
    assert "an outcome stands exactly as given" in writer
    assert "GM-ONLY" not in writer
    assert reloaded(table, sheet)[0] == 1


def test_a_recall_rides_an_experience_award_in_the_same_turn(
    table: Table, srd_content: Seeder
) -> None:
    story, sheet = playing(table, srd_content, specialist())
    award = {"basis": "challenge", "amount": 50, "reason": "read the pack's trail"}
    r = scened(
        table, story, proposals(specialty_recall="broad", experience_award=award)
    )
    result = turn(r, "I read the trail and tell the others where the pack went.")
    assert (
        result.disposition is PipelineDisposition.DELIVERED
    ), result.pipeline_error_summary
    writer = told(r)
    assert "a sound working knowledge of its common facts" in writer
    assert "awards the character 50 Experience Points" in writer
    assert reloaded(table, sheet)[1].experience_points == 2750


UNPROVEN: dict[str, Callable[[], Dnd5eCharacterState]] = {
    "forgone-not-named": lambda: specialist(SkillSpecialization(source=PRIMAL)),
    "not-primal-knowledges-answer": lambda: specialist(
        SURVIVAL.model_copy(update={"source": SKILLED})
    ),
    "skill-not-proficient": lambda: specialist(
        SURVIVAL.model_copy(update={"skill": Skill.STEALTH})
    ),
    "two-answers": lambda: specialist(
        SURVIVAL, SURVIVAL.model_copy(update={"domain": "elk"})
    ),
    "beside-a-primal-skill": lambda: specialist(keep_skill=True),
    "primal-knowledge-not-gained": lambda: specialist(level=2),
}


@pytest.mark.parametrize("case", sorted(UNPROVEN))
def test_an_unproven_specialty_is_neither_shown_nor_recalled(
    table: Table, srd_content: Seeder, case: str
) -> None:
    story, sheet = playing(table, srd_content, UNPROVEN[case]())
    r = scened(table, story, proposals(specialty_recall="focused"))
    result = turn(r, "What do I know about these tracks?")
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "no Primal Knowledge specialty to recall" in (
        result.pipeline_error_summary or ""
    )
    [character] = scene_of(r)["subjects"]
    assert character["specialties"] == []
    assert r.writer.calls == []
    assert reloaded(table, sheet)[0] == 1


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


def test_beside_a_roll_a_recall_needs_a_specialty_not_an_empty_turn(
    table: Table, srd_content: Seeder
) -> None:
    story, sheet = playing(table, srd_content, OLD)
    r = scened(
        table, story, proposals(rolls=[SURVIVAL_CHECK], specialty_recall="broad")
    )
    result = turn(r, "I study the tracks.")
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    summary = result.pipeline_error_summary or ""
    assert "no Primal Knowledge specialty to recall" in summary
    assert "proposes no roll" not in summary
    assert r.writer.calls == []
    assert reloaded(table, sheet) == (1, OLD)


def test_beside_a_check_the_recall_meets_only_the_checks_own_refusal(
    table: Table, srd_content: Seeder
) -> None:
    """On a stored story the check alone and with the recall fail alike
    (this fixture's binding certifies no check): the recall adds no refusal
    of its own and writes nothing."""
    story, sheet = playing(table, srd_content, specialist())
    summaries = []
    for recall in (None, "narrow"):
        r = scened(
            table,
            story,
            proposals(rolls=[SURVIVAL_CHECK], specialty_recall=recall),
        )
        result = turn(r, "I study the tracks.")
        assert result.disposition is PipelineDisposition.PIPELINE_ERROR
        assert r.writer.calls == []
        summaries.append(result.pipeline_error_summary or "")
    assert summaries[0] == summaries[1]
    assert reloaded(table, sheet)[0] == 1


# ---------------------------------------------------------------------------
# Beside a supported roll: the pass service, with the same reader
# ---------------------------------------------------------------------------


class _Recalling(_FakeProvider):
    """The scripted GameMaster, with a recall beside its rolls."""

    def __init__(self, rolls: list[Any], recall: str | None) -> None:
        super().__init__(rolls)
        self._recall = recall

    def call(self, request: Any) -> Any:
        result = super().call(request)
        [part] = result.content_parts
        part.tool_input["specialty_recall"] = self._recall
        return result


BARBARIAN = srd_character(specialist(), items=(CLUB,))
WOLF = _creature(hp=40)


def _pass(proposal: Any, recall: str | None) -> AdjudicationPassResult:
    """One pass for :data:`BARBARIAN`, the GameMaster proposing *proposal*
    (and *recall*), with fixed dice."""
    dice = MagicMock()

    def roll(expression: str) -> DiceResult:
        face = 15 if "d20" in expression else 3
        return DiceResult(expression=expression, raw_rolls=(face,), chosen=face)

    dice.roll.side_effect = roll
    return RpgAdjudicationPassService(
        adapter=D20RulesSystemAdapter(),
        subject_loader=lambda _story, _ref: WOLF,
        coordination_loader=actor_turn(BARBARIAN),
        bounded_loader=lambda _story, _ref: [],
    ).adjudicate(
        _make_assembled(),
        _make_session(DiceHandling.AI_ROLLS),
        BARBARIAN,
        dice,
        provider=_Recalling([proposal], recall),
        story_id=_STORY_ID,
        originating_turn_id=_TURN_ID,
    )


def _attack(visibility: RollVisibility, recall: str | None) -> AdjudicationPassResult:
    attack = club_attack(WOLF).model_copy(update={"visibility": visibility})
    return _pass(attack.model_dump(mode="json", exclude_none=True), recall)


def _numbers(result: AdjudicationPassResult) -> list[tuple[Any, ...]]:
    return [
        (r.expression, r.raw_rolls, r.total, r.outcome, r.modifiers_json, r.visibility)
        for r in result.proposals
    ]


def test_a_recall_rides_a_weapon_attack_and_changes_nothing_of_it() -> None:
    """The Barbarian's club attack resolves identically with and without the
    recall: the same dice, modifiers, total, outcome and visibility, and the
    same Writer view of it; the recall only adds its own view, whose text is
    the same beside a hidden roll as beside a shown one."""
    recalls = []
    for visibility in (RollVisibility.SHOWN, RollVisibility.HIDDEN):
        plain, recalled = _attack(visibility, None), _attack(visibility, "narrow")
        assert plain.proposals and _numbers(recalled) == _numbers(plain)
        *views, recall = recalled.writer_views
        assert tuple(views) == plain.writer_views
        assert recall.check_label == "Primal Knowledge"
        assert recall.total is recall.dc is recall.outcome is None
        assert json.dumps(SUBJECT) in recall.player_facing_summary
        recalls.append(recall)
    assert views[0].player_facing_summary == "The scene continues."
    assert recalls[0] == recalls[1]


def test_a_specialists_check_is_refused_as_it_is_without_the_recall() -> None:
    """On the certified authority the Barbarian's Survival check is refused,
    with or without the recall, by the ordinary refusal of its not yet
    executable check contributors (Rage, and Primal Knowledge's own
    Strength checks while raging): the recall neither opens the check nor
    adds a refusal. Its modifier is therefore not reachable here."""
    details = []
    for recall in (None, "narrow"):
        with pytest.raises(AdjudicationRefusal) as caught:
            _pass(SURVIVAL_CHECK, recall)
        details.append((caught.value.kind, caught.value.detail))
    assert details[0] == details[1]
    assert details[0][0] is RefusalKind.UNSUPPORTED_CAPABILITY
    assert "can contribute to this check and is not executable here" in (details[0][1])


def test_the_reader_needs_the_bound_authority() -> None:
    """Without an authority to prove it against, no specialty is shown."""
    from afterworlds.pipeline.rpg import specialty

    barbarian = srd_character(specialist())
    assert specialty.specialties(barbarian) == (
        {"skill": "survival", "subject": SUBJECT},
    )
    assert specialty.specialties(dataclasses.replace(barbarian, index=None)) == ()
