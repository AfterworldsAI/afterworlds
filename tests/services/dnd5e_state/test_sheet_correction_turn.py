"""CRD Issue 15d, Owner ruling of 2026-12-07 -- a sheet correction held for
the GameMaster, settled in the ordinary Turn.

The real orchestrator and the real adjudication pass service run on a real
database with the recorded C13 successor's records behind the binding; the
provider is scripted, and the other passes are the orchestrator suite's
fakes. The held correction is created through the player's API seam.

What is proved: the next in-character Turn asks the GameMaster one forced
``determine_reduction`` question and nothing else; code applies the
consequence in that Turn's transaction, with its event; a provider failure,
refusal or unusable answer writes nothing and leaves the correction waiting
(no default, no coin); an ``unresolved`` answer is a delivered deferral that
changes nothing, frees ordinary Turns and can be asked again; death is not
an answer outside a tracked encounter; a
Turn that fails after the determination rolls back whole; a delivered
settlement is not applied twice; and a Turn with no correction waiting is
adjudicated as it always was.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID, uuid4

import pytest

from afterworlds.api import rpg_sheet as seam
from afterworlds.api.pipeline_wiring import (
    _make_rpg_coordination_loader,
    _make_rpg_correction_loader,
    _make_rpg_session_resolver,
    _make_rpg_session_sheet_resolver,
    _utc_now,
)
from afterworlds.api.story_bootstrap import ensure_story_turn_anchor_node
from afterworlds.entitlement.enums import ModelTier, RuntimeAccessPath
from afterworlds.models.dnd5e_state import (
    DeathState,
    Dnd5eCharacterState,
    InitiativeEntry,
    SubjectReference,
)
from afterworlds.models.enums import IntentType, RpgPlayStatus, StoryMode
from afterworlds.persistence.crud.session_state import (
    get_rpg_session_state_by_story,
    update_rpg_session_state,
)
from afterworlds.pipeline._refusal import PassIdentifier
from afterworlds.pipeline.orchestrator import (
    CapabilityProfileAwareSafetyPolicy,
    OrchestrationResult,
    OrchestratorService,
    PipelineDisposition,
)
from afterworlds.pipeline.provider._models import (
    ProviderCallRequest,
    ProviderCallResult,
    ProviderToolCallPart,
)
from afterworlds.pipeline.provider._routing import (
    EligibleModelRoute,
    SafetyWhitelistStatus,
    TurnProviderBinding,
)
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.config import AdjudicationConfig
from afterworlds.pipeline.rpg.dice import SystemRandomDiceService
from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
from afterworlds.pipeline.safety.models import SafetyReport, SafetyResult, SafetyTarget
from afterworlds.services.dnd5e_state import coordination
from afterworlds.services.dnd5e_state.turn import RpgTurnHold
from tests.pipeline.orchestrator.conftest import (
    FakeContextBuilder,
    FakeContradictionService,
    FakeExtractorService,
    FakeIntentClassifier,
    FakePlannerService,
    FakeSafetyService,
    FakeWriterService,
    fixed_mode_resolver,
    make_intent,
    make_refusal,
)
from tests.services.dnd5e_state.conftest import NOW, Table
from tests.services.dnd5e_state.test_sheet_repair import (
    corrections,
    in_story,
    reduced,
    reloaded,
    request,
    waiting,
)
from tests.services.dnd5e_state.test_sheet_revision import FIXED, LEVEL_1, fighter

Seeder = Callable[..., None]
SOJOURNER = uuid4()
BASIS = "the wight's touch, in the crypt"


def answer(timing: str, **more: Any) -> ProviderToolCallPart:
    return ProviderToolCallPart(
        tool_name="determine_reduction",
        tool_input={"timing": timing, "basis": BASIS, **more},
    )


@dataclass
class GameMaster:
    """The Turn's provider adapter: one scripted answer, every request kept."""

    parts: list[Any] = field(default_factory=list)
    fails: Exception | None = None
    requests: list[ProviderCallRequest] = field(default_factory=list)
    provider_name: str = "fake"

    def call(self, request: ProviderCallRequest) -> ProviderCallResult:
        self.requests.append(request)
        if self.fails is not None:
            raise self.fails
        return ProviderCallResult(
            pass_id=request.pass_id,
            provider_name="fake",
            model_identifier="fake:model",
            model_tier=next(iter(ModelTier)),
            content_parts=self.parts,
            input_token_count=40,
            output_token_count=7,
            cache_read_token_count=None,
            cache_creation_token_count=3,
            cache_warmed=False,
            latency_ms=5,
        )


@dataclass
class Rig:
    orch: OrchestratorService
    gamemaster: GameMaster
    writer: FakeWriterService
    story: UUID
    node: UUID

    def turn(self, text: str = "I steady myself.") -> OrchestrationResult:
        return self.orch.orchestrate_turn(
            self.story, self.node, text, SOJOURNER, RuntimeAccessPath.HOSTED
        )


def rig(
    table: Table,
    story: UUID,
    gamemaster: GameMaster,
    intent: IntentType = IntentType.IN_CHARACTER_ACTION,
) -> Rig:
    route = EligibleModelRoute(
        provider_name="fake",
        model_identifier="fake:model",
        whitelist_status=SafetyWhitelistStatus.NOT_WHITELISTED,
        supports_required_capabilities=False,
    )
    binding = TurnProviderBinding(
        adapter=gamemaster,  # type: ignore[arg-type]
        primary_writer_route=route,
        eligible_writer_routes=(route,),
        access_path=RuntimeAccessPath.HOSTED,
    )

    class Resolver:
        def resolve_for_turn(self, access_path: object, sojourner_id: object) -> object:
            return binding

    with table.factory() as s, s.begin():
        node = ensure_story_turn_anchor_node(s, story, StoryMode.RPG).node_id
    writer = FakeWriterService()
    orch = OrchestratorService(
        intent_classifier=FakeIntentClassifier(make_intent(intent)),
        context_builder=FakeContextBuilder(),
        # Priced like any provider pass, so a delivered Turn can be settled.
        safety_service=FakeSafetyService(
            *(
                SafetyResult(
                    report=SafetyReport(concerns=[]),
                    target=target,
                    input_token_count=10,
                    output_token_count=2,
                )
                for target in (SafetyTarget.INPUT, SafetyTarget.OUTPUT)
            )
        ),
        planner_service=FakePlannerService(),
        writer_service=writer,
        extractor_service=FakeExtractorService(),
        contradiction_service=FakeContradictionService(),
        session_factory=table.factory,
        safety_policy=CapabilityProfileAwareSafetyPolicy(),
        provider_resolver=Resolver(),  # type: ignore[arg-type]
        mode_resolver=fixed_mode_resolver(StoryMode.RPG),
        rpg_adjudication_service=RpgAdjudicationPassService(
            D20RulesSystemAdapter(),
            AdjudicationConfig(),
            coordination_loader=_make_rpg_coordination_loader(table.factory),
        ),
        rpg_session_sheet_resolver=_make_rpg_session_sheet_resolver(table.factory),
        rpg_session_resolver=_make_rpg_session_resolver(table.factory),
        rpg_turn_hold=RpgTurnHold(table.factory, _utc_now),
        rpg_dice_service=SystemRandomDiceService(7),
        rpg_correction_loader=_make_rpg_correction_loader(table.factory),
    )
    return Rig(orch, gamemaster, writer, story, node)


def held_story(
    table: Table, srd_content: Seeder, old: Dnd5eCharacterState
) -> tuple[UUID, UUID]:
    """A story whose player confirmed a repair the reduction holds."""
    story, sheet = in_story(table, srd_content, old)
    with table.factory() as s, s.begin():
        state = get_rpg_session_state_by_story(s, story)
        assert state is not None
        update_rpg_session_state(
            s, state.model_copy(update={"play_status": RpgPlayStatus.IN_PLAY})
        )
    done = seam.run_sheet_repair(table.factory, story, request(1))
    assert done.correction_held is True
    return story, sheet


def in_encounter(table: Table, story: UUID, sheet: UUID) -> None:
    """The story's character in a tracked fight (round 1)."""
    with table.factory() as s, s.begin():
        read = coordination.read(s, story)
        entry = InitiativeEntry(
            subject=SubjectReference(kind="character", subject_id=sheet), total=12
        )
        document, edge = coordination.start_encounter(
            read.document, (entry,), encounter_id=uuid4()
        )
        coordination.commit(s, read, document, (edge,), turn_id=uuid4(), now=NOW)


OLD = reduced(fighter((LEVEL_1, FIXED), 30, current=25), 25)


@pytest.mark.parametrize(
    ("timing", "fight", "hit_points", "dead"),
    [
        ("expired", False, (18, None, 18), False),
        ("expired", True, (18, None, 18), False),
        ("active_same_round", True, (18, 25, 0), True),
        ("active_later_round", True, (18, 17, 1), False),
        ("active_later_round", False, (18, 17, 1), False),
    ],
)
def test_the_next_turn_asks_the_gamemaster_and_settles_the_correction(
    table: Table,
    srd_content: Seeder,
    timing: str,
    fight: bool,
    hit_points: tuple[int, int | None, int],
    dead: bool,
) -> None:
    story, sheet = held_story(table, srd_content, OLD)
    if fight:
        in_encounter(table, story, sheet)
    r = rig(table, story, GameMaster([answer(timing)]))
    try:
        result = r.turn("My wound was never that deep. I am fine.")
    finally:
        r.orch.close()
    assert (
        result.disposition is PipelineDisposition.DELIVERED
    ), result.pipeline_error_summary
    # One question, through the forced tool, with code-owned facts.
    [asked] = r.gamemaster.requests
    assert asked.forced_tool_name == "determine_reduction"
    [tool] = asked.tool_definitions
    offered = tool.input_schema["properties"]["timing"]["enum"]
    assert ("active_same_round" in offered) is fight
    block = asked.rendered_blocks[-1].text
    assert block.startswith("[Sheet correction]")
    facts = json.loads(block.split("\n")[1])
    assert facts == {
        "character": str(sheet),
        "recorded_maximum_reduction": 25,
        "corrected_hit_point_maximum": 18,
        "current_hit_points": 25,
        "encounter_round": 1 if fight else None,
    }
    assert "establishes nothing about the reduction" in block
    # The sheet, and nothing but its Hit Points and death state, moved.
    revision, state = reloaded(table, sheet)
    assert revision == 2 and state.hit_points is not None
    assert (
        state.hit_points.maximum,
        state.hit_points.maximum_reduction,
        state.hit_points.current,
    ) == hit_points
    assert (state.death_state is not None and state.death_state.dead) is dead
    settled = {"hit_points", "death_state"}
    assert state.model_dump(exclude=settled) == OLD.model_dump(exclude=settled)
    # The event is the delivered Turn's, with the basis the GameMaster gave.
    kind, at, turn, payload = corrections(table, story)[-1]
    assert (kind, at, turn) == ("settled", 1, str(result.turn_id))
    assert (payload["timing"], payload["basis"], payload["decided"]) == (
        timing,
        BASIS,
        "gamemaster",
    )
    assert payload["encounter_round"] == (1 if fight else None)
    assert payload["after"]["dead"] is dead
    assert waiting(table, story) is None
    # The Writer was told what became of the character, and not the basis.
    ledger = [e.content for e in r.writer.calls[-1][0].pass_forward_ledger.entries]
    told = "\n".join(ledger)
    assert "Sheet correction" in told and BASIS not in told
    assert ("the character is dead" in told) is dead
    view = seam.read_sheet_view(table.factory, story)
    assert (view.correction_held, view.problems, view.sheet_revision) == (False, [], 2)


@pytest.mark.parametrize(
    "gamemaster",
    [
        GameMaster(fails=RuntimeError("provider down")),
        GameMaster([]),  # no tool block
        GameMaster([answer("dead")]),  # not a timing
        GameMaster([answer("expired", approved_by="the player")]),
        GameMaster(
            [
                ProviderToolCallPart(
                    tool_name="determine_reduction",
                    tool_input={"timing": "expired", "basis": " "},
                )
            ]
        ),
        # Death is not offered where no round is tracked.
        GameMaster([answer("active_same_round")]),
    ],
    ids=["failure", "no_tool", "unknown", "extra_field", "no_basis", "no_round"],
)
def test_a_failed_or_unusable_determination_writes_nothing(
    table: Table, srd_content: Seeder, gamemaster: GameMaster
) -> None:
    story, sheet = held_story(table, srd_content, OLD)
    r = rig(table, story, gamemaster)
    try:
        result = r.turn()
    finally:
        r.orch.close()
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    assert reloaded(table, sheet) == (1, OLD)
    assert [e[0] for e in corrections(table, story)] == ["held"]
    assert waiting(table, story) is not None
    assert r.writer.calls == []


@pytest.mark.parametrize("fight", [False, True], ids=["no_encounter", "encounter"])
def test_a_deferral_changes_nothing_frees_play_and_can_be_revisited(
    table: Table, srd_content: Seeder, fight: bool
) -> None:
    """The GameMaster cannot verify the reduction from what the story has
    established: ``unresolved`` is a valid forced-tool answer, not a failure."""
    story, sheet = held_story(table, srd_content, OLD)
    if fight:
        in_encounter(table, story, sheet)
    r = rig(table, story, GameMaster([answer("unresolved")]))
    try:
        result = r.turn()
        assert (
            result.disposition is PipelineDisposition.DELIVERED
        ), result.pipeline_error_summary
        # The forced tool's own enum admits the deferral, with or without a round.
        [asked] = r.gamemaster.requests
        assert asked.forced_tool_name == "determine_reduction"
        offered = asked.tool_definitions[0].input_schema["properties"]["timing"]["enum"]
        assert "unresolved" in offered
        assert ("active_same_round" in offered) is fight
        assert "timing unresolved" in asked.rendered_blocks[-1].text
        # Sheet and reduction stand; nobody died; the deferral is on the log.
        assert reloaded(table, sheet) == (1, OLD)
        kind, at, turn, payload = corrections(table, story)[-1]
        assert (kind, at, turn) == ("deferred", 1, str(result.turn_id))
        assert (payload["timing"], payload["basis"], payload["decided"]) == (
            "unresolved",
            BASIS,
            "gamemaster",
        )
        assert payload["hit_points"] == {
            "maximum": 30,
            "current": 25,
            "maximum_reduction": 25,
            "dead": False,
        }
        told = "\n".join(
            e.content for e in r.writer.calls[-1][0].pass_forward_ledger.entries
        )
        assert "The sheet is unchanged" in told
        assert BASIS not in told and "dead" not in told
        # The hold is released: the next Turn is ordinary adjudication.
        assert waiting(table, story) is None
        r.gamemaster.parts = [
            ProviderToolCallPart(
                tool_name="produce_adjudication_proposals", tool_input={"rolls": []}
            )
        ]
        assert r.turn().disposition is PipelineDisposition.DELIVERED
        assert r.gamemaster.requests[-1].forced_tool_name == (
            "produce_adjudication_proposals"
        )
        # The repair is on offer again; asking holds it for the GameMaster,
        # who can now settle it.
        view = seam.read_sheet_view(table.factory, story)
        assert view.correction_held is False and view.proposal is not None
        assert view.proposal.held is True
        assert seam.run_sheet_repair(table.factory, story, request(1)).correction_held
        r.gamemaster.parts = [answer("expired")]
        assert r.turn().disposition is PipelineDisposition.DELIVERED
    finally:
        r.orch.close()
    revision, state = reloaded(table, sheet)
    assert revision == 2 and state.hit_points is not None
    assert (state.hit_points.maximum, state.hit_points.maximum_reduction) == (18, None)
    assert [e[0] for e in corrections(table, story)] == [
        "held",
        "deferred",
        "held",
        "settled",
    ]


def test_a_provider_refusal_is_the_passs_typed_refusal_and_writes_nothing(
    table: Table, srd_content: Seeder
) -> None:
    story, sheet = held_story(table, srd_content, OLD)
    refusal = make_refusal(PassIdentifier.RPG_ADJUDICATION)
    r = rig(table, story, GameMaster(fails=refusal))
    try:
        result = r.turn()
    finally:
        r.orch.close()
    assert result.disposition is PipelineDisposition.REFUSED_BY_PROVIDER
    assert reloaded(table, sheet) == (1, OLD)
    assert waiting(table, story) is not None


def test_a_turn_that_fails_after_the_determination_rolls_back_and_is_asked_again(
    table: Table, srd_content: Seeder
) -> None:
    story, sheet = held_story(table, srd_content, OLD)
    in_encounter(table, story, sheet)
    r = rig(table, story, GameMaster([answer("active_same_round")]))
    r.writer.raise_exc = RuntimeError("the Writer failed")
    try:
        assert r.turn().disposition is not PipelineDisposition.DELIVERED
        # Nobody died of a Turn that was never delivered.
        assert reloaded(table, sheet) == (1, OLD)
        assert [e[0] for e in corrections(table, story)] == ["held"]
        # The next Turn asks again; its own answer is the one applied.
        r.writer.raise_exc = None
        r.gamemaster.parts = [answer("active_later_round")]
        assert r.turn().disposition is PipelineDisposition.DELIVERED
        assert len(r.gamemaster.requests) == 2
        _, state = reloaded(table, sheet)
        assert state.hit_points is not None and state.hit_points.current == 1
        assert state.death_state == OLD.death_state
        # A further Turn finds nothing waiting: ordinary adjudication.
        r.gamemaster.parts = [
            ProviderToolCallPart(
                tool_name="produce_adjudication_proposals", tool_input={"rolls": []}
            )
        ]
        assert r.turn().disposition is PipelineDisposition.DELIVERED
        assert r.gamemaster.requests[-1].forced_tool_name == (
            "produce_adjudication_proposals"
        )
    finally:
        r.orch.close()
    assert reloaded(table, sheet)[0] == 2
    assert [e[0] for e in corrections(table, story)] == ["held", "settled"]


def test_a_story_with_no_hold_needs_no_readable_sheet(table: Table) -> None:
    """The wired loader runs on every RPG Turn, sheet or no sheet."""
    assert _make_rpg_correction_loader(table.factory)(uuid4()) is None


def test_a_dead_character_stays_dead_through_the_turn(
    table: Table, srd_content: Seeder
) -> None:
    gone = DeathState(successes=0, failures=3, stable=False, dead=True)
    old = reduced(fighter((LEVEL_1, FIXED), 30, current=0), 25).model_copy(
        update={"death_state": gone}
    )
    story, sheet = held_story(table, srd_content, old)
    r = rig(table, story, GameMaster([answer("expired")]))
    try:
        assert r.turn().disposition is PipelineDisposition.DELIVERED
    finally:
        r.orch.close()
    _, state = reloaded(table, sheet)
    assert state.death_state == gone
    assert state.hit_points is not None and state.hit_points.current == 0
