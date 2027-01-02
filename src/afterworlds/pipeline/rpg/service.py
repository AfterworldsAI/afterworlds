"""RPG Adjudication pass service — CRD Issues 15, 15c and 15b.

Responsibilities:
  a. Render AssembledContext (the turn's one stable prefix) into a
     ProviderCallRequest.
  b. Call the LLM via forced tool use → AdjudicationProposalOutput. The
     GameMaster's judgement is advisory: it names roster operations and
     code-admitted identities, never numbers.
  c. Refuse (typed, before anything else) proposals beyond
     ADJUDICATION_MAX_ROLLS_PER_TURN.
  d. Validate and certify every proposal before any die is rolled
     (:meth:`RpgAdjudicationPassService.prepare_turn`).
  e. Resolve each through D20RulesSystemAdapter
     (:meth:`RpgAdjudicationPassService.resolve_turn`) with the turn's
     :class:`~.steps.SequenceDice`. Who rolls each die follows the story's
     dice handling (CRD Issue 15b): a player-rolled die of the acting
     character, or a result-triggered decision, pauses the turn into an
     action-resolution sequence; otherwise every die is a backend roll.
  f. Return AdjudicationPassResult with resolved records + writer views, or
     the sequence start of a paused turn.

Architectural invariants enforced here:
  - Roll-authorship is structural: schema forbids result/DC/modifier fields on
    proposals; the adapter holds all resolution logic.
  - gm_cheating=off is honoured at record creation time in the adapter; this
    service never overrides it.
  - Refusals are typed (``AdjudicationRefusal``) and visible; a mechanic is
    never dropped into narration.
  - Fail-closed for LLM/parse failures: AdjudicationPassError on any provider,
    parsing, or schema validation failure.  No silent fallback.
"""

from __future__ import annotations

import json
import logging
from collections import Counter
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any, Never
from uuid import UUID, uuid4

from pydantic import ValidationError

from afterworlds.entitlement.enums import PipelinePassId
from afterworlds.ingestion.mechanical.representation import ConditionKind, CreatureSize
from afterworlds.mapper import coords
from afterworlds.mapper.models import Token
from afterworlds.mapper.views import STORY_REF
from afterworlds.models.context import AssembledContext
from afterworlds.models.dnd5e_state import (
    Encounter,
    ReadiedAction,
    ReadyResponse,
    ReadyTrigger,
    SubjectReference,
    TurnCoordination,
)
from afterworlds.models.enums import DiceHandling, RollVisibility
from afterworlds.models.rpg import (
    AdjudicationProposalOutput,
    BystanderSize,
    CompanionAdvanceProposal,
    CompanionBindProposal,
    CompanionReleaseProposal,
    CompanionResumeProposal,
    ContestResolution,
    CreatureMoveRef,
    DiceResult,
    EncounterEvent,
    ExperienceAwardProposal,
    MechanicalDecisionSnapshot,
    ReactionRef,
    ReadySelection,
    ResolvedAdjudicationRecord,
    RollInstructionSnapshot,
    RollProposal,
    SheetEffect,
    SubjectRef,
    SunlightCall,
    SunlightFound,
    TurnUseRef,
    WeaponAttackSelection,
    WriterAdjudicationView,
)
from afterworlds.pipeline._refusal import ProviderRefusalError
from afterworlds.pipeline._stable_prefix_renderer import (
    TTL_DEFAULT,
    TTL_EXTENDED,
    RenderedBlock,
    render_stable_prefix_blocks,
)
from afterworlds.pipeline.provider._models import (
    ProviderCallRequest,
    ProviderToolCallPart,
    ProviderToolDefinition,
)
from afterworlds.pipeline.rpg import (
    attacks,
    aura_reach,
    auras,
    burst,
    bystanders,
    capability,
    checks,
    committed,
    condition_qualifiers,
    created_turns,
    creature_attacks,
    creature_effects,
    creature_rewards,
    damage,
    economy,
    encounter_rewards,
    encounters,
    fiend,
    grapple_moves,
    grapple_ops,
    hit_reactions,
    inspiration,
    orc,
    prose_holds,
    reaction_choices,
    reactions,
    rerolls,
    retaliation,
    shared_space,
    specialty,
    split,
    troll_limbs,
)
from afterworlds.pipeline.rpg.caller import (
    DECIDE_CHOICE_TOOL_NAME,
    DECIDE_CHOICE_TOOL_SPEC,
    DECIDE_REACTION_TOOL_NAME,
    DECIDE_REACTION_TOOL_SPEC,
    DETERMINE_REDUCTION_TOOL_NAME,
    DETERMINE_SIZES_TOOL_NAME,
    DETERMINE_SIZES_TOOL_SPEC,
    DETERMINE_SUNLIGHT_TOOL_NAME,
    DETERMINE_SUNLIGHT_TOOL_SPEC,
    PRODUCE_ADJUDICATION_PROPOSALS_TOOL_NAME,
    PRODUCE_ADJUDICATION_PROPOSALS_TOOL_SPEC,
    ChoiceQuestion,
    ReactionQuestion,
    choice_question_block,
    determine_reduction_tool_spec,
    parse_choice_decision,
    parse_reaction_decisions,
    reaction_question_block,
)
from afterworlds.pipeline.rpg.capability import (
    COMPANION_OPERATIONS,
    AdjudicationRefusal,
    Operation,
    RefusalKind,
)
from afterworlds.pipeline.rpg.config import (
    ADJUDICATION_CLARIFICATION_MAX_TOKENS,
    ADJUDICATION_MAX_ROLLS_PER_TURN,
    ADJUDICATION_MAX_TOKENS,
    AdjudicationConfig,
)
from afterworlds.pipeline.rpg.damage import RELENTLESS_ENDURANCE
from afterworlds.pipeline.rpg.defense import turns_on_sunlight
from afterworlds.pipeline.rpg.dice import DecisionOption, DecisionRequest, RollRequest
from afterworlds.pipeline.rpg.dice import decide as dice_decide
from afterworlds.pipeline.rpg.dice import request as dice_request
from afterworlds.pipeline.rpg.models import (
    ActionResolutionError,
    AdjudicationPassError,
    AdjudicationPassResult,
    GameMasterDecisionRequired,
    PlayerInputRequired,
    PreflightGapError,
)
from afterworlds.pipeline.rpg.steps import (
    CHOICE,
    INAPPLICABLE,
    AcceptedDecision,
    CompletedSequence,
    SequenceDice,
    SequenceStart,
    deciding,
)
from afterworlds.prompt_contracts import PROMPT_DIR
from afterworlds.services import rpg_sheet
from afterworlds.services.dnd5e_state.coordination import (
    EdgeRefused,
    StoredCoordination,
    apply_edge,
    attacked,
    react,
    reaction_spent,
    ready,
    reassess,
    record_move,
    route_of,
    spent_ft,
    take_use,
)
from afterworlds.services.dnd5e_state.turn import (
    TurnCharacter,
    TurnCreature,
    TurnSubject,
    advanced,
    with_possible,
)

if TYPE_CHECKING:
    from afterworlds.models.session import RpgSessionState
    from afterworlds.pipeline.provider._protocol import ProviderAdapter
    from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
    from afterworlds.pipeline.rpg.creature_moves import (
        CharacterPause,
        CreatureMovePlan,
        CreatureMovePlanner,
    )
    from afterworlds.pipeline.rpg.dice import DiceService
    from afterworlds.pipeline.rpg.movement import MoveOutcome

logger = logging.getLogger(__name__)

#: A Turn with a hidden proposal fails with this alone (#231 AC6): it says
#: neither what was refused nor that anything was hidden.
_WITHHELD = "the GameMaster's adjudication of this Turn could not be completed"

# ---------------------------------------------------------------------------
# Prompt loading
# ---------------------------------------------------------------------------

_PROMPT_DIR: Path = PROMPT_DIR


class UnknownPromptError(ValueError):
    """Raised when the adjudication prompt file is missing."""


_EDGE_OPERATIONS = ("begin_turn", "end_turn")
#: Operations whose check or save totals read a post-roll Reaction's bonus
#: (``checks.RolledCheck``, ``saves.RolledSave``, ``contests.roll``,
#: ``encounters.roll_start``; #231 M1), each certified under the
#: Reaction-answer rules (``capability._ANSWERING_OPERATIONS``, pinned
#: ``⊆`` there). A contest and Initiative state range per roller
#: (:func:`.burst.coverage`).
_ANSWERABLE = frozenset(
    {
        Operation.FIXED_DC_CHECK.value,
        Operation.DIFFICULTY_CHECK.value,
        Operation.TOOL_CHECK.value,
        Operation.CREATURE_SAVE_EFFECT.value,
        Operation.CONTEST.value,
        Operation.START_ENCOUNTER.value,
        Operation.JOIN_ENCOUNTER.value,
    }
)
#: Operations whose totals read the bonus too (``checks.RolledCheck`` for
#: standalone Initiative and first aid's check; ``lifecycle.RolledDeathSave``
#: for a turn start's death save, whose record carries the death save's
#: certificate), answerable only once every certificate they rest on governs
#: the Reaction-answer rules (``capability._ANSWERING_OPERATIONS``): until
#: then the hold stands, so an override of those rules is never unrefused.
_ANSWERABLE_ONCE_CERTIFIED: dict[str, frozenset[Operation]] = {
    Operation.INITIATIVE.value: frozenset({Operation.INITIATIVE}),
    Operation.STABILIZE.value: frozenset({Operation.STABILIZE}),
    Operation.BEGIN_TURN.value: frozenset(
        {Operation.BEGIN_TURN, Operation.DEATH_SAVING_THROW}
    ),
}


def _answerable(operation: str | None) -> bool:
    """Whether a post-roll Reaction may answer *operation*'s rolls (#231 M1)."""
    if operation in _ANSWERABLE:
        return True
    needs = _ANSWERABLE_ONCE_CERTIFIED.get(operation or "")
    return (
        needs is not None and needs <= capability._ANSWERING_OPERATIONS
    )  # noqa: SLF001


#: The acting character's own saving throws (#231 M1, WS-D: an Aura of
#: Authority covers an ally's).
_SHEET_SAVES = ("saving_throw", "death_saving_throw")
#: Encounter operations (issue #211 M2), checked against the coordination's
#: encounter state like edges.
_ENCOUNTER_OPERATIONS = (
    "start_encounter",
    "end_encounter",
    "leave_encounter",
    "join_encounter",
)
#: Those whose Initiative order is the dice's (CRD Issue 15d adds the join).
_ORDERING = ("start_encounter", "join_encounter")
#: A GameMaster creature's move (issue #211 M2b3c1) spends its turn's
#: movement, checked against the coordination like an edge.
_MOVE = Operation.CREATURE_MOVE.value
#: Readying an action (issue #211 M2c) is held in the encounter state.
_READY = Operation.READY.value
_COORDINATED = (*_EDGE_OPERATIONS, *_ENCOUNTER_OPERATIONS, _MOVE, _READY)
#: Checks a ``ready``'s squares and door on the scene's map (issue #211 M2c).
ReadyChecker = Callable[[ReadySelection], None]
#: Reads on the scene's map how far an attacker charged its target, in feet,
#: from the route it travelled (issue #211 M2c3, ADR-015b 15b-46).
#: It reads on the map the Turn's creature moves so far leave.
ChargeReader = Callable[
    [
        SubjectReference,
        SubjectReference,
        tuple[str, ...],
        "tuple[CreatureMovePlan, ...]",
    ],
    int,
]
#: The operations a Turn with a creature move may hold (issue #211 M2b3c1):
#: a GameMaster creature's own turn, which never pauses for the Sojourner.
_WITH_MOVES = frozenset(
    {
        _MOVE,
        Operation.CREATURE_ATTACK.value,
        Operation.CREATURE_SAVE_EFFECT.value,
        _READY,
        "begin_turn",
        "end_turn",
        "end_encounter",
        "leave_encounter",
    }
)


def _coordinated(proposal: RollProposal) -> bool:
    """Whether *proposal* is checked against the coordination: an edge, an
    encounter operation or a Reaction decision (issue #211 M2b)."""
    return proposal.operation in _COORDINATED or (
        proposal.reaction_to is not None
        or proposal.operation == Operation.DECLINE_REACTION.value
    )


def readied_action(sel: ReadySelection, character_id: UUID) -> ReadiedAction:
    """The Ready *sel* names (issue #211 M2c): held by its ``holder``, a
    creature the GameMaster controls, or else by the acting character, whose
    subject is *character_id*."""
    return ReadiedAction(
        reactor=(
            SubjectReference(kind="character", subject_id=character_id)
            if sel.holder is None
            else SubjectReference(kind="creature", subject_id=sel.holder.subject_id)
        ),
        trigger=ReadyTrigger(
            squares=sel.squares,
            by=(
                None
                if sel.by is None
                else SubjectReference(kind=sel.by.kind, subject_id=sel.by.subject_id)
            ),
        ),
        response=ReadyResponse(
            kind=sel.response,
            weapon_item_id=sel.weapon_item_id,
            entry=sel.entry,
            door_id=sel.door_id,
        ),
    )


def _ledger(
    document: TurnCoordination,
    proposals: list[RollProposal],
    actor: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
    openers: dict[int, tuple[SubjectReference, str]],
    delivered: int = 0,
    planner: CreatureMovePlanner | None = None,
    plans: dict[int, CreatureMovePlan] | None = None,
    ready_check: ReadyChecker | None = None,
    charge_read: ChargeReader | None = None,
    charged: dict[int, RollProposal] | None = None,
    before: dict[int, TurnCoordination] | None = None,
) -> TurnCoordination:
    """*document* after the proposals' actor-turn edges and action/once-per-
    turn uses, in order, or a typed refusal for the first that is not legal
    (contract G1; :mod:`.economy`). Checked before any die.

    The first *delivered* operations were applied by a delivery checkpoint
    (ADR-015b 15b-50): *document* already holds their edges, uses and
    Reactions, so they are not spent again, only remembered.

    Each ``creature_move`` is planned on the map here by *planner*, with the
    movement its turn has spent so far, and its plan put in *plans* by
    index (issue #211 M2b3c1). Each ``ready`` is checked on the map by
    *ready_check* and held (M2c).

    A ``creature_attack`` whose extra effect turns on a charge reads it
    from the route its attacker travelled, by *charge_read* on the map
    (M2c3, ADR-015b 15b-46), and goes in *charged* by index with the charge
    settled. An attack by the active combatant ends the route before it.

    *before* gets, by index, the document each operation is checked on."""
    begun = started = False
    # The proposals as checked so far, each charge settled (issue #211 M2c3):
    # a follow-up's check reads the attack before it as settled here.
    seen = list(proposals)
    for index, proposal in enumerate(proposals):
        if index < delivered:
            started = started or proposal.operation in _ORDERING
            begun = begun or proposal.operation == "begin_turn"
            continue
        if before is not None:
            before[index] = document
        if started and proposal.operation in _COORDINATED:
            raise AdjudicationRefusal(
                RefusalKind.INVALID_SELECTION,
                "combat started or was joined this Turn and its Initiative "
                "order is not known until its dice are rolled: the next turn "
                "edge or encounter event comes in a later Turn",
            )
        if proposal.operation in _ENCOUNTER_OPERATIONS:
            try:
                document = _encounter_checked(document, proposal)
            except EdgeRefused as exc:
                raise AdjudicationRefusal(
                    RefusalKind.INVALID_SELECTION, str(exc)
                ) from exc
            started = proposal.operation in _ORDERING
            continue
        sel = proposal.weapon_attack
        if sel is not None and sel.cleave:
            _cleave_follows(proposals, index)
        if sel is not None and sel.extra == "horde_breaker":
            # #231 M2 martial: Horde Breaker follows its attack directly.
            from afterworlds.pipeline.rpg import riders

            riders.horde_follows(proposals, index)
        creature = proposal.creature_attack
        if creature is not None:
            settled = _charge(
                document,
                proposal,
                subjects,
                charge_read,
                tuple(plans.values()) if plans else (),
            )
            seen[index] = settled
            if settled is not proposal and charged is not None:
                charged[index] = settled
            if creature.follows_up:
                creature_attacks.check_follow_up(seen, index, actor, subjects)
            document = _route_spent(document, creature.attacker)[0]
        document = _spend(
            document, proposal, *_resolver_of(proposal, actor, subjects), index, openers
        )
        if proposal.operation == _MOVE:
            document = _planned_move(
                document,
                proposal,
                index,
                subjects,
                planner,
                plans,
                _answered_before(proposals, index),
            )
        answer = reactions.is_gm_answer(proposal)
        if answer and proposal.operation in (
            Operation.WEAPON_ATTACK.value,
            Operation.CREATURE_ATTACK.value,
        ):
            # #231 M2 (A-44 and its mirror): the answering reactor's
            # Opportunity Attack spends its Reaction, so a second answer by it
            # in the Turn is refused.
            reactor = reactions.answer_reactor(proposal)
            from afterworlds.pipeline.rpg.creature_moves import _can_react

            answering = subjects.get((reactor.kind, str(reactor.subject_id)))
            if answering is None or not _can_react(document, reactor, answering):
                raise AdjudicationRefusal(
                    RefusalKind.INVALID_SELECTION,
                    f"{proposal.check_label!r}: that reactor can't take an "
                    "Opportunity Attack now (its Reaction spent, or it is down, "
                    "Incapacitated or Blinded)",
                )
            try:
                document, _ = react(
                    document,
                    reactor,
                    every_turn=reactions.per_turn_holder(answering),
                )
            except EdgeRefused as exc:
                raise AdjudicationRefusal(
                    RefusalKind.INVALID_SELECTION, str(exc)
                ) from exc
        # The Sojourner's Retaliation is spent only if triggered and taken
        # (the resolve tail), and a Turn may offer it after each hit: checked
        # before any die by retaliation.check_turn, never spent here.
        offered = reactions.is_offer(proposal) and not retaliation.is_offer(proposal)
        if proposal.operation == _READY and proposal.ready is not None:
            if ready_check is None:
                raise AdjudicationRefusal(
                    RefusalKind.UNSUPPORTED_CAPABILITY,
                    "a Ready names squares of the scene's map, and no map is "
                    "read this Turn",
                )
            ready_check(proposal.ready)
            held = readied_action(proposal.ready, actor.subject_id)
            try:
                # #231 M1: a typed per-turn holder may ready past a spent one.
                document, _ = ready(
                    document,
                    held,
                    every_turn=reactions.per_turn_holder(
                        subjects.get((held.reactor.kind, str(held.reactor.subject_id)))
                    ),
                )
            except EdgeRefused as exc:
                raise AdjudicationRefusal(
                    RefusalKind.INVALID_SELECTION, str(exc)
                ) from exc
        # #231 M1: a creature's readied door spends its Reaction here too, as
        # delivery's record does, so later operations see it spent.
        door = (
            proposal.operation == Operation.CLOSE_DOOR.value
            and proposal.reaction_to is not None
            and proposal.subject is not None
        )
        if (
            (creature is not None and proposal.reaction_to is not None and not answer)
            or offered
            or door
        ):
            if door:
                assert proposal.subject is not None  # noqa: S101 — door
                reactor = SubjectReference(
                    kind=proposal.subject.kind, subject_id=proposal.subject.subject_id
                )
            else:
                reactor = (
                    SubjectReference(kind="character", subject_id=actor.subject_id)
                    if offered or creature is None
                    else SubjectReference(
                        kind=creature.attacker.kind,
                        subject_id=creature.attacker.subject_id,
                    )
                )
            try:
                # #231 M1: a typed per-turn Reaction renews and keeps a Ready.
                document, _ = react(
                    document,
                    reactor,
                    every_turn=reactions.per_turn_holder(
                        subjects.get((reactor.kind, str(reactor.subject_id)))
                    ),
                    fires_ready=reactions.fires_ready(proposal.reaction_to),
                )
            except EdgeRefused as exc:
                raise AdjudicationRefusal(
                    RefusalKind.INVALID_SELECTION, str(exc)
                ) from exc
        if proposal.operation not in _EDGE_OPERATIONS or proposal.subject is None:
            continue
        kind = "begin" if proposal.operation == "begin_turn" else "end"
        subject = SubjectReference(
            kind=proposal.subject.kind, subject_id=proposal.subject.subject_id
        )
        try:
            document, _ = apply_edge(document, kind, subject, begun_this_turn=begun)
        except EdgeRefused as exc:
            raise AdjudicationRefusal(RefusalKind.INVALID_SELECTION, str(exc)) from exc
        begun = begun or kind == "begin"
    return document


def _move_paid(
    document: TurnCoordination, sheet: TurnCharacter, moved: MoveOutcome | None
) -> TurnCoordination:
    """*document* after the Sojourner's own move's Dash and Disengage (#231
    M2-DSH-01). The move resolved before adjudication and commits first
    (orchestrator ``_moved_on``), so the Turn's operations are checked on
    the action (or Bonus Action) it took, and a conflict is refused before
    any die. Outside an encounter nothing is spent."""
    if (
        moved is None
        or not moved.movement_spent_ft
        or not (moved.dash or moved.disengage)
        or document.active is None
    ):
        return document
    by = SubjectReference(kind="character", subject_id=sheet.subject_id)
    grants, held = (
        economy.movement_grants(sheet) if moved.bonus_action else (frozenset(), {})
    )
    for use in economy.movement_actions(
        by,
        economy._used(document, by),
        moved.dash,
        moved.disengage,
        bonus=moved.bonus_action,
        grants=grants,
        held=held,
        package=moved.focus_step,
    ):
        try:
            document = take_use(document, use.by, use.key)
        except EdgeRefused as exc:
            raise AdjudicationRefusal(
                RefusalKind.INVALID_SELECTION,
                f"the Sojourner's move took its Dash or Disengage: {exc}",
            ) from exc
    return document


def _move_ref(plan: CreatureMovePlan, aware_of: tuple[str, ...]) -> CreatureMoveRef:
    out = plan.outcome
    return CreatureMoveRef(
        aware_of=tuple(sorted(set(aware_of))),
        mover=SubjectRef(
            kind="character" if plan.mover.kind == "character" else "creature",
            subject_id=plan.mover.subject_id,
        ),
        token_id=plan.token_id,
        travelled=tuple(coords.label(s) for s in out.travelled),
        movement_spent_ft=out.movement_spent_ft,
        distance_ft=out.distance_ft,
        dash=out.dash,
        disengage=out.disengage,
        stopped_by=out.stopped_by,
        paused_by=None if plan.pause is None else plan.pause.trigger_id,
        ahead=(
            ()
            if plan.pause is None
            else tuple(coords.label(s) for s in plan.pause.ahead)
        ),
        doors_opened=0 if plan.pause is None else plan.pause.doors_opened,
        entry=plan.entry,
        entered=tuple(t.token_id for t in plan.entered),
    )


def _enters_lit(
    subjects: dict[tuple[str, str], TurnSubject],
) -> Callable[[SubjectRef], bool]:
    """Whether a combatant's Initiative turns on sunlight, among *subjects*."""
    contexts = checks.initiative_contexts()
    return lambda ref: turns_on_sunlight(
        subjects.get((ref.kind, str(ref.subject_id))), contexts
    )


def _determined(
    record: ResolvedAdjudicationRecord, found: tuple[SunlightFound, ...]
) -> ResolvedAdjudicationRecord:
    """*record* with the sunlight findings its roll's determination settled
    (CRD Issue 15d), each with its basis and whether the coin decided it, on
    the record and in its audit provenance: backend only."""
    if not found:
        return record
    provenance = json.loads(record.modifiers_json)
    provenance["sunlight"] = [f.model_dump(mode="json") for f in found]
    return record.model_copy(
        update={
            "sunlight": found,
            "modifiers_json": json.dumps(provenance, sort_keys=True),
        }
    )


def _with_immunities(
    record: ResolvedAdjudicationRecord, found: dict[str, dict[str, object]]
) -> ResolvedAdjudicationRecord:
    """*record* with the executed aura or Mindless Rage Immunities that
    changed its operation (:func:`.auras.immunities`), each with its
    certified digest, in its audit provenance (#231 M1): backend only."""
    if not found:
        return record
    provenance = json.loads(record.modifiers_json)
    provenance["aura_immunities"] = found
    return record.model_copy(
        update={"modifiers_json": json.dumps(provenance, sort_keys=True)}
    )


def _in_encounter(
    record: ResolvedAdjudicationRecord, document: TurnCoordination
) -> ResolvedAdjudicationRecord:
    """*record* bound in its audit provenance to the encounter tracked when
    it was resolved (``None``: none was), before its own encounter event
    applies (CRD Issue 15d): a settlement reads this, never the Turn's
    time, so an operation after ``end_encounter`` or before
    ``start_encounter`` in the same Turn, or resumed in a sequence, is
    placed where it actually ran. Only a record that sets a creature dead
    (:func:`creature_rewards.death_records`) is stamped; no other record's
    provenance changes."""
    effects = list(record.sheet_effects)
    if not any(
        e.subject_kind == "creature"
        and e.subject_id is not None
        and creature_rewards._sets_dead(effects, e.subject_id)
        for e in effects
    ):
        return record
    provenance = json.loads(record.modifiers_json)
    if not isinstance(provenance, dict):
        return record
    encounter = document.encounter
    provenance["in_encounter"] = (
        None if encounter is None else str(encounter.encounter_id)
    )
    return record.model_copy(
        update={"modifiers_json": json.dumps(provenance, sort_keys=True)}
    )


def _offered(
    proposals: list[RollProposal],
    moves: dict[int, CreatureMovePlan],
    sheet: TurnCharacter,
    delivered: int,
    sequences: bool,
) -> None:
    """The Sojourner's own Opportunity Attack on a creature's move (issue
    #211 M2b3c2, ADR-015b 15b-42), or their Ready's response (M2c, 15b-43),
    checked before any die: a move whose route leaves their character's
    reach, or enters the squares of their Ready, is followed at once by the
    offered ``weapon_attack`` (or, for a readied door, ``close_door``)
    naming it, and the two end the Turn; an offer follows such a move only.
    A move a delivery checkpoint applied was checked when it was planned."""
    for index, proposal in enumerate(proposals):
        if index < delivered:
            continue
        # A committed move's own effect comes between it and the offer
        # (issue #211 M2c3): the creatures it entered before the pause.
        own = 1 if _follows_move(proposals, index + 1) else 0
        at = index + 1 + own
        nxt = proposals[at] if at < len(proposals) else None
        if proposal.operation == _MOVE:
            plan = moves.get(index)
            move = proposal.creature_move
            if plan is None or plan.pause is None or move is None:
                continue
            pause = plan.pause
            readied = pause.readied if pause.kind == "ready" else None
            what = "Opportunity Attack" if readied is None else "readied action"
            wanted = (
                reactions.offer_for(plan.token_id)
                if readied is None
                else reactions.ready_offer_for(plan.token_id)
            )
            if nxt is None or not reactions.is_offer(nxt) or nxt.reaction_to != wanted:
                if readied is None:
                    where = (
                        f"leaves {pause.token_id}'s reach at "
                        f"{coords.label(pause.square)}, where the Sojourner's "
                        "character could make an Opportunity Attack: offer it "
                        "right after the move as a weapon_attack"
                    )
                    other = "Disengage, or choose another route"
                else:
                    response = (
                        "a weapon_attack with the readied weapon"
                        if readied.response.kind == "attack"
                        else "a close_door"
                    )
                    where = (
                        f"enters the squares {pause.token_id} readied an "
                        f"action for at {coords.label(pause.square)}: offer "
                        f"its response right after the move as {response}"
                    )
                    other = "or choose another route"
                raise AdjudicationRefusal(
                    RefusalKind.INVALID_SELECTION,
                    f"{proposal.check_label!r}: {plan.token_id}'s route {where} "
                    f"with reaction_to {wanted!r}, {other}",
                )
            if at + 1 != len(proposals):
                raise AdjudicationRefusal(
                    RefusalKind.INVALID_SELECTION,
                    f"{proposal.check_label!r} pauses for the Sojourner's "
                    f"{what}, so the move and its offer end the Turn; the "
                    "creature's other actions come in a later Turn",
                )
            attacks_it = readied is None or readied.response.kind == "attack"
            # A committed move goes on by its terms, not the GameMaster's.
            if attacks_it and move.after_hit is None and move.entry is None:
                raise AdjudicationRefusal(
                    RefusalKind.INVALID_SELECTION,
                    f"{proposal.check_label!r}: say with after_hit whether "
                    f"{plan.token_id} keeps going or stops if the Sojourner's "
                    f"{what} hits it",
                )
            if not sequences:
                raise AdjudicationRefusal(
                    RefusalKind.UNSUPPORTED_CAPABILITY,
                    f"the Sojourner decides their {what}, and no "
                    "action-resolution sequence can be persisted here to ask",
                )
            if readied is None:
                _check_offer(nxt, plan, pause, sheet)
            else:
                _check_ready_offer(nxt, plan, pause, readied)
            continue
        if not reactions.is_offer(proposal) or retaliation.is_offer(proposal):
            continue  # a Retaliation answers damage (retaliation.check_turn)
        moved_at = _move_index(proposals, index)
        before = proposals[moved_at] if moved_at >= 0 else None
        planned_move = moves.get(moved_at)
        if (
            before is None
            or before.operation != _MOVE
            or (
                moved_at >= delivered
                and (planned_move is None or planned_move.pause is None)
            )
        ):
            raise AdjudicationRefusal(
                RefusalKind.INVALID_SELECTION,
                f"{proposal.check_label!r} names a Reaction for the "
                "Sojourner's character that no creature move just before it "
                "gives: the route must leave their reach (without Disengage) "
                "or enter the squares of their Ready, where they see the "
                "creature and can react",
            )


def _follows_move(proposals: Sequence[RollProposal], index: int) -> bool:
    """Whether the proposal at *index* is a committed move's own effect
    (issue #211 M2c3), which comes right after its move."""
    if not 0 <= index < len(proposals):
        return False
    sel = proposals[index].creature_save_effect
    return sel is not None and sel.follows_move


def _move_index(proposals: Sequence[RollProposal], offer: int) -> int:
    """The index of the move an offer at *offer* answers: the operation just
    before it, or just before a committed move's own effect between them."""
    return offer - 2 if _follows_move(proposals, offer - 1) else offer - 1


def _trampled(
    proposals: list[RollProposal],
    moves: dict[int, CreatureMovePlan],
    delivered: int,
    subjects: dict[tuple[str, str], TurnSubject],
    *,
    mapped: bool,
) -> None:
    """A committed move's own effect (issue #211 M2c3), checked before any
    die: a move that entered creatures' spaces is followed at once by its
    effect on exactly those creatures, in the order it entered them, and
    such an effect follows only its own move on the map. On the map the
    effect never stands alone: the move decides whose spaces it entered.
    With no map, the GameMaster names the creatures of an ordinary save
    effect (OD-15c-1)."""
    for index, proposal in enumerate(proposals):
        if index < delivered:
            continue
        plan = moves.get(index)
        move = proposal.creature_move
        if plan is not None and move is not None and plan.entered:
            wanted = tuple(_token_subject(t) for t in plan.entered)
            nxt = proposals[index + 1] if index + 1 < len(proposals) else None
            sel = None if nxt is None else nxt.creature_save_effect
            if (
                sel is None
                or not sel.follows_move
                or sel.entry != move.entry
                or (sel.source.kind, sel.source.subject_id)
                != (move.mover.kind, move.mover.subject_id)
            ):
                raise AdjudicationRefusal(
                    RefusalKind.INVALID_SELECTION,
                    f"{proposal.check_label!r}: {plan.token_id}'s {move.entry} "
                    "entered the spaces of "
                    f"{', '.join(t.token_id for t in plan.entered)}: follow the "
                    "move at once with its creature_save_effect (follows_move) "
                    "on them",
                )
            assert nxt is not None  # noqa: S101 — sel came from it
            named = tuple((r.kind, r.subject_id) for r in sel.targets)
            if named != wanted:
                raise AdjudicationRefusal(
                    RefusalKind.INVALID_SELECTION,
                    f"{nxt.check_label!r} targets exactly the creatures "
                    f"{plan.token_id}'s {move.entry} entered, in the order it "
                    f"entered them: {', '.join(t.token_id for t in plan.entered)}",
                )
            continue
        sel = proposal.creature_save_effect
        if sel is None:
            continue
        if not sel.follows_move:
            source = subjects.get((sel.source.kind, str(sel.source.subject_id)))
            if (
                mapped
                and isinstance(source, TurnCreature)
                and committed.is_committed(source, sel.entry)
            ):
                raise AdjudicationRefusal(
                    RefusalKind.INVALID_SELECTION,
                    f"{proposal.check_label!r}: on the map, {sel.entry} is "
                    "played as its creature_move with that entry, followed at "
                    "once by this effect (follows_move) on the creatures the "
                    "move entered",
                )
            continue
        before = proposals[index - 1].creature_move if index > 0 else None
        if (
            index > 0
            and index - 1 < delivered
            and before is not None
            and before.entry == sel.entry
            and (before.mover.kind, before.mover.subject_id)
            == (sel.source.kind, sel.source.subject_id)
        ):
            # Its move was delivered by a checkpoint, and checked with this
            # effect when it was planned (issue #211): the sequence resumes
            # at the effect. Nothing else is exempt: an effect with no move
            # before it is refused here, on a fresh Turn or a resumed one.
            continue
        prior = moves.get(index - 1)
        if (
            prior is None
            or before is None
            or before.entry != sel.entry
            or not prior.entered
            or (before.mover.kind, before.mover.subject_id)
            != (sel.source.kind, sel.source.subject_id)
        ):
            raise AdjudicationRefusal(
                RefusalKind.INVALID_SELECTION,
                f"{proposal.check_label!r} follows no committed move by its "
                f"source with {sel.entry} on the map that entered a creature's "
                "space; with no map, leave follows_move out and name its targets",
            )


def _token_subject(token: Token) -> tuple[str, UUID]:
    """The subject a token entered stands for, or a typed refusal: the
    effect can target only a character or creature of the story."""
    kind, _, subject_id = token.ref.partition(":")
    try:
        return kind, UUID(subject_id)
    except ValueError:
        raise AdjudicationRefusal(
            RefusalKind.MISSING_STATE,
            f"{token.token_id} is no character or creature the effect can " "target",
        ) from None


def _check_ready_offer(
    offer: RollProposal,
    plan: CreatureMovePlan,
    pause: CharacterPause,
    readied: ReadiedAction,
) -> None:
    """The offered response against the Ready it answers (issue #211 M2c,
    15b-38): the readied door shut, or one attack with the readied weapon
    against the mover, from the interruption point."""
    response = readied.response
    problem = None
    if response.kind == "close_door":
        if offer.operation != Operation.CLOSE_DOOR.value:
            problem = "is a close_door, as readied"
    else:
        sel = offer.weapon_attack
        if offer.operation != Operation.WEAPON_ATTACK.value or sel is None:
            problem = "is a weapon_attack, as readied"
        elif sel.weapon_item_id != response.weapon_item_id:
            problem = "is made with the readied weapon"
        elif (sel.target.kind, sel.target.subject_id) != (
            "creature",
            plan.mover.subject_id,
        ):
            problem = "targets the creature that moved"
        elif sel.cleave or sel.extra is not None:
            problem = "is one attack, with no Cleave or extra attack"
        elif sel.push_ft is not None:
            problem = "doesn't push its target (a push is not executed here yet)"
        elif sel.thrown:
            problem = "is not thrown (a thrown readied attack is not executed yet)"
        elif pause.reach_ft and not _melee(sel):
            problem = "is a melee attack made within reach, as the weapon is"
        elif not pause.reach_ft and _melee(sel):
            problem = "is a ranged attack, as the weapon is"
        elif pause.reach_ft and pause.distance_ft > pause.reach_ft:
            problem = (
                f"reaches the creature {pause.distance_ft} feet away where it "
                f"stops (this weapon reaches {pause.reach_ft})"
            )
        elif (
            pause.reach_ft
            and sel.target_within_5_feet is not None
            and sel.target_within_5_feet != (pause.distance_ft <= 5)
        ):
            problem = (
                "states target_within_5_feet as the interruption point has it "
                f"({pause.distance_ft} feet)"
            )
    if problem is not None:
        raise AdjudicationRefusal(
            RefusalKind.INVALID_SELECTION,
            f"{offer.check_label!r}: the Sojourner's readied response {problem}",
        )


def _check_offer(
    offer: RollProposal,
    plan: CreatureMovePlan,
    pause: CharacterPause,
    sheet: TurnCharacter,
) -> None:
    """The offered attack against the move it interrupts (15b-38: one melee
    weapon attack against the mover, from the interruption point)."""
    from afterworlds.ingestion.mechanical.representation import WeaponProperty
    from afterworlds.pipeline.rpg.attacks import _weapon

    sel = offer.weapon_attack
    assert sel is not None  # noqa: S101 — is_offer checked it
    problem = None
    if (sel.target.kind, sel.target.subject_id) != ("creature", plan.mover.subject_id):
        problem = "targets the creature that moved"
    elif not _melee(sel):
        problem = "is a melee attack made within reach, not thrown"
    elif sel.cleave or sel.extra is not None:
        problem = "is one attack, with no Cleave or extra attack"
    elif sel.push_ft is not None:
        problem = "doesn't push its target (a push is not executed here yet)"
    if problem is None:
        item = next((i for i in sheet.items if i.item_id == sel.weapon_item_id), None)
        reach = None
        if grapple_ops.live(offer, sheet.index):
            # #231 M2 P1-04: "one melee attack with a weapon or an Unarmed
            # Strike" (rules-glossary.md:1121); a Grapple or a Shove's Prone.
            from afterworlds.pipeline.rpg.grapple import _reach_ft

            assert sheet.index is not None  # noqa: S101 — live read it
            reach = _reach_ft(sheet.index)
        elif sel.unarmed_strike == "damage_option":
            # #231 M2: an Unarmed Strike's Damage; its typed 5-foot reach is
            # checked with the attack (attacks._unarmed).
            reach = 5
        elif item is not None and sheet.index is not None:
            try:
                weapon = _weapon(sheet.index, item)
            except AdjudicationRefusal:
                weapon = None
            if weapon is not None:
                reach = 10 if WeaponProperty.REACH in weapon.properties else 5
        if reach is None:
            problem = "is made with a melee weapon the character carries"
        elif pause.distance_ft > reach:
            problem = (
                f"reaches the creature {pause.distance_ft} feet away where it "
                f"leaves their reach (this weapon reaches {reach})"
            )
        elif sel.target_within_5_feet is not None and sel.target_within_5_feet != (
            pause.distance_ft <= 5
        ):
            problem = (
                "states target_within_5_feet as the interruption point has it "
                f"({pause.distance_ft} feet)"
            )
    if problem is not None:
        raise AdjudicationRefusal(
            RefusalKind.INVALID_SELECTION,
            f"{offer.check_label!r}: the Sojourner's Opportunity Attack {problem}",
        )


def _use_refs(spent: list[economy.Use]) -> list[TurnUseRef]:
    return [
        TurnUseRef(
            by=SubjectRef(kind=u.by.kind, subject_id=u.by.subject_id),  # type: ignore[arg-type]
            key=u.key,
        )
        for u in spent
    ]


def _charge(
    document: TurnCoordination,
    proposal: RollProposal,
    subjects: dict[tuple[str, str], TurnSubject],
    read: ChargeReader | None,
    before: tuple[CreatureMovePlan, ...] = (),
) -> RollProposal:
    """*proposal*, a ``creature_attack``, with whether its attacker charged
    the target read on the map (issue #211 M2c3, ADR-015b 15b-46), when its
    entry prints a charge and a map is read this Turn: the last straight
    stretch toward the target of the route the attacker travelled since its
    turn began or it last attacked, on the map the Turn's creature moves
    *before* it leave. With no map, the GameMaster states it (OD-15c-1). A
    statement the map contradicts refuses."""
    sel = proposal.creature_attack
    if sel is None or read is None or document.encounter is None:
        return proposal
    attacker = subjects.get((sel.attacker.kind, str(sel.attacker.subject_id)))
    if not isinstance(attacker, TurnCreature):
        return proposal
    printed = creature_attacks.charge_ft(attacker, sel.entry)
    if printed is None:
        return proposal
    by = SubjectReference(kind=sel.attacker.kind, subject_id=sel.attacker.subject_id)
    at = SubjectReference(kind=sel.target.kind, subject_id=sel.target.subject_id)
    feet = read(by, at, route_of(document, by), before)
    moved = feet >= printed
    stated = sel.moved_straight_toward_target
    if stated is not None and stated != moved:
        # #231 M1 (AC6): a shown refusal reaches the party, and the attacker
        # can be unseen: the distance it moved stays on the cause.
        raise AdjudicationRefusal(
            RefusalKind.INVALID_SELECTION,
            f"{proposal.check_label!r}: moved_straight_toward_target differs from "
            "the route the map records; leave it out and the map decides",
        ) from AdjudicationRefusal(
            RefusalKind.INVALID_SELECTION,
            f"on the map the attacker moved {feet} feet straight toward the target "
            f"just before it, so it {'did' if moved else 'did not'} charge "
            f"{printed}+ feet",
        )
    return proposal.model_copy(
        update={
            "creature_attack": sel.model_copy(
                update={"moved_straight_toward_target": moved}
            )
        }
    )


def _route_spent(
    document: TurnCoordination, attacker: SubjectRef
) -> tuple[TurnCoordination, bool]:
    """*document* after *attacker* attacks: an attack by the active
    combatant ends the route it travelled before (issue #211 M2c3), and
    whether there was one to end."""
    by = SubjectReference(kind=attacker.kind, subject_id=attacker.subject_id)
    if not route_of(document, by):
        return document, False
    return attacked(document, by)[0], True


def _planned_move(
    document: TurnCoordination,
    proposal: RollProposal,
    index: int,
    subjects: dict[tuple[str, str], TurnSubject],
    planner: CreatureMovePlanner | None,
    plans: dict[int, CreatureMovePlan] | None,
    answered: tuple[SubjectReference, ...] = (),
) -> TurnCoordination:
    """*document* after the ``creature_move`` at *index* spends its movement,
    planned on the map before any die (issue #211 M2b3c1). A classed
    companion moves the same way when it is the proposal's ``actor`` (#231
    M2, K-08). *answered* are the companions whose answers just before it
    split a creature's move at their exit (A-44): planned exempt from them,
    the leg must leave each one's reach at its first step."""
    move = proposal.creature_move
    if move is None:
        raise AdjudicationRefusal(
            RefusalKind.INVALID_SELECTION, "creature_move names no move"
        )
    if planner is None or plans is None:
        raise AdjudicationRefusal(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            "a creature moves on the scene's map, and no map is read this Turn",
        )
    creature = subjects.get((move.mover.kind, str(move.mover.subject_id)))
    companion = (
        isinstance(creature, TurnCharacter)
        and creature.zero_hit_point_treatment is not None
        and proposal.actor is not None
        and (proposal.actor.kind, proposal.actor.subject_id)
        == ("character", creature.subject_id)
    )
    if not (isinstance(creature, TurnCreature) or companion):
        raise AdjudicationRefusal(
            RefusalKind.INVALID_SELECTION,
            "creature_move moves a creature, or a companion named as its actor",
        )
    assert isinstance(creature, TurnCreature | TurnCharacter)  # noqa: S101
    ref = SubjectReference(kind=move.mover.kind, subject_id=creature.subject_id)
    try:
        spent = spent_ft(document, ref)
    except EdgeRefused as exc:
        raise AdjudicationRefusal(RefusalKind.INVALID_SELECTION, str(exc)) from exc
    if spent is None:
        raise AdjudicationRefusal(
            RefusalKind.INVALID_SELECTION,
            "a creature moves on the map on its turn in an encounter",
        )
    if move.entry is not None and isinstance(creature, TurnCreature):
        # Committed movement (issue #211 M2c3): the entry's own move, which
        # spends a use of it and none of the creature's turn movement.
        creature_effects.usable(creature, move.entry)
        spent = 0
    plan = (
        planner(
            move,
            creature,
            spent,
            document,
            tuple(plans.values()),
            exempt=frozenset(answered),
        )
        if answered
        else planner(move, creature, spent, document, tuple(plans.values()))
    )
    for reactor in answered:
        if reactor not in plan.exits:
            raise AdjudicationRefusal(
                RefusalKind.INVALID_SELECTION,
                f"{proposal.check_label!r} follows an answer to "
                f"{plan.token_id}'s move, so it must leave the answering "
                "reactor's reach at its first step, where it sees it; this "
                "one doesn't, so no Opportunity Attack is on offer there",
            )
    plans[index] = plan
    try:
        document, _ = record_move(
            document,
            ref,
            0 if move.entry is not None else plan.outcome.movement_spent_ft,
            tuple(coords.label(s) for s in plan.outcome.travelled),
        )
    except EdgeRefused as exc:
        raise AdjudicationRefusal(RefusalKind.INVALID_SELECTION, str(exc)) from exc
    return document


def _answered_before(
    proposals: Sequence[RollProposal], index: int
) -> tuple[SubjectReference, ...]:
    """The GameMaster-run reactors whose answers come just before the
    operation at *index* (#231 M2, A-44 and its mirror), in order: each
    companion, or creature answering a companion's move."""
    out: list[SubjectReference] = []
    at = index - 1
    while at >= 0 and reactions.is_gm_answer(proposals[at]):
        out.insert(0, reactions.answer_reactor(proposals[at]))
        at -= 1
    return tuple(out)


def _halts(
    records: Sequence[ResolvedAdjudicationRecord],
    proposals: Sequence[RollProposal],
    index: int,
) -> bool:
    """Whether a companion's taken Opportunity Attack just before the leg at
    *index* stopped its mover there (#231 M2, A-44; ADR-015b 15b-45)."""
    count = len(_answered_before(proposals, index))
    return any(
        r.reaction is not None and r.reaction.taken and r.reaction.move_goes_on is False
        for r in records[index - count : index]
    )


def _answer_reaction(
    record: ResolvedAdjudicationRecord,
    proposal: RollProposal,
    proposals: Sequence[RollProposal],
    index: int,
) -> ResolvedAdjudicationRecord:
    """*record*, a GameMaster-run reactor's taken Opportunity Attack on a
    move (#231 M2, A-44 and its mirror), with its Reaction: spent by its
    reactor, and whether the mover goes on along the next leg, by that leg's
    ``after_hit`` (ADR-015b 15b-45)."""
    attack = proposal.weapon_attack or proposal.creature_attack
    assert attack is not None  # noqa: S101 — a taken answer
    assert proposal.reaction_to is not None  # noqa: S101 — an answer
    reactor = reactions.answer_reactor(proposal)
    after = index + 1
    while after < len(proposals) and reactions.is_gm_answer(proposals[after]):
        after += 1
    leg = proposals[after].creature_move if after < len(proposals) else None
    return record.model_copy(
        update={
            "reaction": ReactionRef(
                trigger_id=proposal.reaction_to,
                reactor=SubjectRef(kind=reactor.kind, subject_id=reactor.subject_id),  # type: ignore[arg-type]
                taken=True,
                move_goes_on=reactions.move_goes_on(
                    record,
                    SubjectRef(
                        kind=attack.target.kind, subject_id=attack.target.subject_id
                    ),
                    None if leg is None else leg.after_hit,
                ),
            )
        }
    )


def _companion_answers(
    proposals: list[RollProposal],
    moves: dict[int, CreatureMovePlan],
    delivered: int,
) -> None:
    """The GameMaster's answers for classed companions to a creature's move
    leaving their reach (#231 M2, A-44; split at the exit, Owner 30 December
    2026), checked before any die. Each comes between two legs of one
    creature's move: the leg to the edge of the companion's reach, then the
    rest, which leaves it at its first step (checked as that leg is
    planned). Each names the mover's offer, once per companion; an attack
    is a melee attack within reach on the mover, and the next leg says with
    ``after_hit`` whether the mover keeps going if hit. After a taken
    answer, the mover's own actions come in a later Turn: only its further
    legs and its ``end_turn`` follow, as for the Sojourner's offer."""
    taken_on: dict[str, int] = {}
    for index, proposal in enumerate(proposals):
        mover = proposal.creature_move.mover if proposal.creature_move else None
        actor_of = _acting(proposal) or (
            None
            if proposal.subject is None or proposal.operation not in _EDGE_OPERATIONS
            else (proposal.subject.kind, str(proposal.subject.subject_id))
        )
        for key, at in taken_on.items():
            if index <= at or index < delivered:
                continue
            if (
                actor_of is not None
                and actor_of[1] == key
                and proposal.operation != "end_turn"
            ):
                raise AdjudicationRefusal(
                    RefusalKind.INVALID_SELECTION,
                    f"{proposal.check_label!r}: an Opportunity Attack "
                    "interrupted this mover's move, so its other actions come "
                    "in a later Turn",
                )
        if mover is not None or not reactions.is_gm_answer(proposal):
            continue
        if index < delivered:
            continue
        label = proposal.check_label
        # A companion answers a creature's move; a creature, a companion's.
        companion = reactions.is_companion_answer(proposal)
        first = index
        while first > 0 and reactions.is_gm_answer(proposals[first - 1]):
            first -= 1
        last = index
        while last + 1 < len(proposals) and reactions.is_gm_answer(proposals[last + 1]):
            last += 1
        # The leg to the edge may be none: a creature that starts its move
        # beside the companion leaves its reach at its first step.
        legs = (first - 1, last + 1)
        sel = [
            proposals[i].creature_move if 0 <= i < len(proposals) else None
            for i in legs
        ]
        if (
            sel[1] is None
            or (
                sel[0] is not None
                and (sel[0].mover.kind, sel[0].mover.subject_id)
                != (sel[1].mover.kind, sel[1].mover.subject_id)
            )
            or sel[1].mover.kind != ("creature" if companion else "character")
            or legs[1] not in moves
        ):
            raise AdjudicationRefusal(
                RefusalKind.INVALID_SELECTION,
                f"{label!r} answers "
                + (
                    "a creature's move for a companion"
                    if companion
                    else "a companion's move for a creature"
                )
                + ", so it comes right before the leg of that move that leaves "
                "the answering reactor's reach at its first step, after any "
                "leg to the edge",
            )
        plan = moves[legs[1]]
        wanted = reactions.offer_for(plan.token_id)
        if proposal.reaction_to != wanted:
            raise AdjudicationRefusal(
                RefusalKind.INVALID_SELECTION,
                f"{label!r} answers {plan.token_id}'s move: its reaction_to "
                f"is {wanted!r}",
            )
        reactor = reactions.answer_reactor(proposal)
        answering = [
            reactions.answer_reactor(proposals[i]) for i in range(first, last + 1)
        ]
        if answering.count(reactor) > 1:
            raise AdjudicationRefusal(
                RefusalKind.INVALID_SELECTION,
                f"{label!r}: a reactor answers one exit once",
            )
        leaving = SubjectReference(
            kind=sel[1].mover.kind, subject_id=sel[1].mover.subject_id
        )
        if proposal.operation == Operation.DECLINE_REACTION.value:
            if companion and (
                proposal.subject is None or reactions._ref(proposal.subject) != reactor
            ):
                raise AdjudicationRefusal(
                    RefusalKind.INVALID_SELECTION,
                    f"{label!r} declines the companion's own Opportunity "
                    "Attack: its subject is the companion",
                )
            continue
        attack = proposal.weapon_attack
        if attack is not None and (
            reactions._ref(attack.target) != leaving or not _melee(attack)
        ):
            raise AdjudicationRefusal(
                RefusalKind.INVALID_SELECTION,
                f"{label!r}: an Opportunity Attack is one melee attack within "
                f"reach on {plan.token_id}, the creature leaving",
            )
        if not companion:
            # The creature's attack is checked as on the Sojourner's own
            # move: its eligible entries, the band at the interruption point.
            trigger = next((t for t in plan.triggers if t.reactor == reactor), None)
            if trigger is None:
                raise PreflightGapError(
                    "an answered creature's trigger was not planned"
                )
            reactions._check(proposal, trigger, leaving)
        if sel[1].after_hit is None:
            raise AdjudicationRefusal(
                RefusalKind.INVALID_SELECTION,
                f"{proposals[legs[1]].check_label!r}: say with after_hit "
                f"whether {plan.token_id} keeps going or stops if the "
                "Opportunity Attack hits it",
            )
        taken_on[str(sel[1].mover.subject_id)] = legs[1]


def _moves_alone(
    prepared: PreparedTurn,
    adapter: D20RulesSystemAdapter,
    player_rolls: bool,
    triggers: tuple[reactions.OpportunityTrigger, ...],
) -> None:
    """A Turn with a creature move is a GameMaster creature's own turn
    (issue #211 M2b3c1): its operations are the creature's turn edges,
    attacks and effects. A move the Sojourner's own move interrupts is
    refused, as their Opportunity Attack comes with M2b3c2.

    While the Sojourner rolls their own dice, the Turn may pause for one of
    their dice only after its last move (issue #211): the moves are
    delivered with the announce Turn, a delivery checkpoint (ADR-015b
    15b-50), and the sequence holds the die and what follows, so no move is
    left to plan again when it resumes. A die asked before or between the
    moves is refused, as before."""
    if not prepared.moves:
        return
    if triggers:
        raise AdjudicationRefusal(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            "a creature moves in a Turn whose move triggers Opportunity "
            "Attacks; the creature's turn comes in a later Turn",
        )
    sheet, subjects = prepared.sheet, prepared.subjects
    actor = ("character", str(sheet.subject_id))
    last_move = max(prepared.moves)
    # CRD Issue 15d: a shown die of a reroll holder asks after it is rolled
    # (Heroic Inspiration, Luck), whoever rolls it: the same pause.
    rerolling = actor in rerolls.holders(sheet, subjects)
    for index, proposal in enumerate(prepared.proposals):
        if retaliation.is_offer(proposal) and index < last_move:
            raise AdjudicationRefusal(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"{proposal.check_label!r} could ask the Sojourner their "
                "Retaliation before a creature's move later in the Turn, and the "
                "Turn can pause for them only after its last move: put the move "
                "first, or play the rest in a later Turn",
            )
        if (
            index < last_move
            and proposal.visibility is not RollVisibility.HIDDEN
            and any(p.chooser is not None for p in prepared.answering.get(index, ()))
        ):
            # Their familiar's post-roll Reaction (#231 M1) pauses like a die;
            # a hidden roll never asks them (the use is kept).
            raise AdjudicationRefusal(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"{proposal.check_label!r} could ask the Sojourner a Reaction "
                "choice before a creature's move later in the Turn, and the "
                "Turn can pause for them only after its last move: put the "
                "move first, or play the rest in a later Turn",
            )
        if reactions.is_offer(proposal):
            continue  # the Sojourner's own, checked with its move (M2b3c2)
        # #231 M2 (K-06): a classed companion's operations, checked by
        # _companion_actor, ride a creature's move; the checks below keep any
        # question for the Sojourner after the last move.
        # A creature's answer to a companion's move rides it (A-44's mirror).
        if (
            proposal.actor is None
            and not reactions.is_creature_answer(proposal)
            and (proposal.operation not in _WITH_MOVES or proposal.reaction_to)
        ):
            raise AdjudicationRefusal(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"{proposal.operation!r} can't share a Turn with a creature's "
                "move yet: a creature's move comes with its own turn's edges, "
                "attacks and effects only",
            )
        if index < last_move and adapter.may_ask_after_dice(
            proposal, sheet  # the Sojourner is asked; a companion's is the GM's
        ):
            raise AdjudicationRefusal(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"{proposal.check_label!r} could ask the Sojourner their Relentless "
                "Endurance or Relentless Rage choice before a creature's move "
                "later in the Turn, and the Turn can pause for them only after "
                "its last move: put the move first, or play the rest in a later "
                "Turn",
            )
        shown_reroll = rerolling and proposal.visibility is not RollVisibility.HIDDEN
        if not (player_rolls or shown_reroll) or index > last_move:
            continue
        ref = proposal.subject
        own_turn = (
            proposal.operation == "begin_turn"
            and ref is not None
            and (ref.kind, str(ref.subject_id)) == actor
        )
        if own_turn or actor in adapter.savers(
            proposal, *_resolver_of(proposal, sheet, subjects)
        ):
            raise AdjudicationRefusal(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"{proposal.check_label!r} could ask the Sojourner for a die "
                "or whether to reroll one before a creature's move later in "
                "the Turn, and the Turn can pause for them only after its "
                "last move: put the move first, or play the rest in a later "
                "Turn",
            )


def _gamemaster_answers(
    prepared: PreparedTurn,
    adapter: D20RulesSystemAdapter,
    player_rolls: bool,
    triggers: tuple[reactions.OpportunityTrigger, ...],
) -> None:
    """Before any die (#231 M1): a GameMaster's post-roll Reaction choice is
    asked in the adjudication that holds the provider (15b-44), or, when it
    falls after a pause for the Sojourner, by the Turn that delivers that
    pause's answer (ADR-015b 15b-44 as amended; advancement still calls no
    provider). Only a move's interrupted Turn keeps the hold: it resolves on
    its own dice and its pause checkpoints the move, which no GameMaster
    question may interleave. Burst's plans are here; Parry's are bound inside
    the attack's own preflight, so :meth:`prepare_turn` holds them there
    (``interrupted``, :func:`.steps.deciding`)."""
    del adapter, player_rolls  # the pause no longer matters (lane B)
    if triggers and any(
        p.chooser is None for plans in prepared.answering.values() for p in plans
    ):
        raise AdjudicationRefusal(
            RefusalKind.UNSUPPORTED_CAPABILITY, burst._HELD  # noqa: SLF001
        )


def gamemaster_question_due(
    snapshot: MechanicalDecisionSnapshot,
    answered: Collection[UUID],
    rolls: int,
    per_roll: int = 1,
) -> None:
    """Fail closed, before the provider is asked, on a GameMaster Reaction
    question that makes no progress (#231 M1). Each question answers one roll
    that already shows, once per holder, so a Turn asks at most *per_roll*
    (:func:`gamemaster_per_roll`) per roll drawn, however many savers one
    operation has: *snapshot*'s decision already in *answered* (asked
    again), or more questions than that, is a replay that does not advance,
    never another provider call."""
    if snapshot.decision_id in answered:
        raise AdjudicationPassError(
            "the GameMaster's answered question was asked again"
        )
    if len(answered) >= rolls * max(1, per_roll):
        raise AdjudicationPassError(
            "the Turn asked the GameMaster more Reaction choices than it drew rolls"
        )


def gamemaster_per_roll(
    prepared: PreparedTurn,
    asked: Iterable[MechanicalDecisionSnapshot] = (),
) -> int:
    """How many GameMaster questions one roll of the Turn can raise (#231
    M1): each distinct holder the GameMaster answers for, at least one. They
    are the GameMaster-chosen holders bound in *prepared* and those of the
    questions already *asked* (a ``take:<holder>`` option), which covers
    operations a delivery checkpoint already applied (not prepared again)."""
    holders = {
        p.holder[1]
        for plans in prepared.answering.values()
        for p in plans
        if p.chooser is None
    }
    holders |= {
        o.option_id.removeprefix("take:")
        for s in asked
        for o in s.options
        if o.option_id.startswith("take:")
    }
    return max(1, len(holders))


def _lapses(
    proposal: RollProposal,
    records: list[ResolvedAdjudicationRecord],
    mover: TurnCharacter,
    kept: frozenset[int] = frozenset(),
    ends: frozenset[str] = frozenset(),
) -> bool:
    """Whether *proposal*, a Reaction decision or the mover's end_turn in a
    Turn whose move triggered one, lapses: an earlier Opportunity Attack
    changed the mover, so the move stopped before reaching it. *kept* are
    the operations after which the Sojourner chose to keep going; *ends*
    the triggers on the move's last square, which stop nothing."""
    if not (_coordinated(proposal) and proposal.operation != "begin_turn"):
        return False
    if proposal.operation == _READY:
        return False  # a Ready readied on a stopped move still holds
    if proposal.operation in _ENCOUNTER_OPERATIONS:
        return False
    ref = SubjectReference(kind="character", subject_id=mover.subject_id)
    return reactions.stopped_by(records, ref, kept, ends) is not None


def _paused_at(pause: PlayerInputRequired) -> int:
    """The operation a sequence paused at: its die's, or its question's."""
    if isinstance(pause.roll, RollInstructionSnapshot):
        return pause.roll.operation_index
    return int(pause.decision[1]) if pause.decision is not None else -1


def _paused_offer(
    pause: PlayerInputRequired, proposals: list[RollProposal]
) -> int | None:
    """The operation of the Sojourner's Opportunity Attack a sequence
    paused at (issue #211 M2b3c2), its question or one of its dice, or
    ``None`` for any other pause; their Ready's response pauses the same
    way (M2c)."""
    op = _paused_at(pause)
    if (
        0 <= op < len(proposals)
        and reactions.is_offer(proposals[op])
        # A Retaliation's question pauses like any decision (CRD Issue 15d).
        and not retaliation.is_offer(proposals[op])
    ):
        return op
    return None


def _triggered(proposals: list[RollProposal]) -> bool:
    """Whether the Turn's move triggered Opportunity Attacks (issue #211
    M2b): only such a Turn carries Reaction decisions."""
    return any(
        (p.reaction_to is not None and not reactions.is_offer(p))
        or p.operation == Operation.DECLINE_REACTION.value
        for p in proposals
    )


def _can_continue(mover: TurnCharacter) -> bool:
    """Whether the mover could go on moving (ADR-015b 15b-45): it has Hit
    Points left and its conditions leave it a walking Speed. A state that
    can't be read counts as unable, so the move stops as it would without
    the question."""
    from afterworlds.pipeline.rpg.movement import (
        RulesChanged,
        profile_from_state,
        under_conditions,
    )

    hp = mover.stored.state.hit_points
    if hp is None or hp.current <= 0:
        return False
    profile = profile_from_state(str(mover.subject_id), mover.stored.state)
    if profile is None:
        return False
    try:
        limited = under_conditions(profile, mover)
    except RulesChanged:
        return False
    from afterworlds.pipeline.rpg import species_traits

    # #231 M2: Frost's Chills and Slow add up (None: untyped, unreadable).
    cut = species_traits.speed_cut_ft(mover)
    return limited is not None and cut is not None and limited.walk_ft > cut


def _grounds(mover: TurnCharacter) -> bool:
    """#231 M2: whether *mover*, aloft, now falls (:func:`.spatial_turn.grounds`)."""
    from afterworlds.pipeline.rpg.spatial_turn import grounds

    return grounds(mover)


def _keep_going(
    dice_service: DiceService,
    proposal: RollProposal,
    index: int,
    mover: TurnCharacter,
    operation: Callable[[int, bool], AbstractContextManager[None]] | None,
) -> bool:
    """The Sojourner's "keep going?" after an Opportunity Attack changed
    their character mid-move (ADR-015b 15b-45): asked as that operation's
    decision, so a sequence pauses for it and replays it, numbered after
    any question the attack itself asked the mover (CRD Issue 15d). With
    no decision source (no sequence can be persisted) the move stops there,
    as before."""
    if operation is None:
        return False
    with operation(index, False):
        # CRD Issue 15d: the attack may have asked the mover first (a reroll
        # of their save, Relentless Rage); this question follows those.
        after = getattr(type(dice_service), "after_earlier_questions", None)
        if after is not None:
            after(dice_service, index, reactions.KEEP_GOING_SOURCE)
        choice = dice_decide(
            dice_service,
            DecisionRequest(
                decider=("character", str(mover.subject_id)),
                prompt=(
                    f"{proposal.check_label} hit you as you moved. Keep going "
                    "along the rest of your route, or stop here?"
                ),
                options=(
                    DecisionOption(reactions.KEEP_GOING, "Keep going", ()),
                    DecisionOption(reactions.STOP_HERE, "Stop here", ()),
                ),
                source_refs=(reactions.KEEP_GOING_SOURCE,),
            ),
        )
    return choice == reactions.KEEP_GOING


def _encounter_checked(
    document: TurnCoordination, proposal: RollProposal
) -> TurnCoordination:
    """*document* after an encounter operation checked before any die, or
    :class:`EdgeRefused`."""
    if proposal.operation in _ORDERING:
        if proposal.encounter is None:
            raise EdgeRefused(f"{proposal.operation} names its combatants")
        return encounters.provisional(
            document,
            proposal.encounter,
            joining=proposal.operation == "join_encounter",
        )
    if proposal.operation == "end_encounter":
        return encounters.apply(document, EncounterEvent(kind="end"))[0]
    return encounters.apply(document, encounters.leave_event(proposal))[0]


def _gamemaster_creatures(proposal: RollProposal) -> bool:
    """Whether *proposal* is a GameMaster creature's own operation (its
    attack, move, effect or turn edge) or the hero's Reaction offer on one,
    which may ride a companion's Turn (#231 M2, K-06)."""
    if proposal.reaction_to is not None:
        return True
    if proposal.operation in (
        Operation.CREATURE_ATTACK.value,
        Operation.CREATURE_SAVE_EFFECT.value,
        Operation.DECLINE_REACTION.value,
    ):
        return True
    if proposal.operation == Operation.CREATURE_MOVE.value:
        return (
            proposal.creature_move is not None
            and proposal.creature_move.mover.kind == "creature"
        )
    return (
        proposal.operation in _EDGE_OPERATIONS
        and proposal.subject is not None
        and proposal.subject.kind == "creature"
    )


def _offer_group(
    proposal: RollProposal,
    offered: dict[str, set[tuple[str, str]]],
    moved: set[tuple[str, str]],
) -> str | None:
    """A Retaliation offer's group (its ``reaction_to``): its offers are
    alternatives, only one taken, so a Shove's push in one moves nothing its
    siblings state. Every other group's held moves join *moved* now, before
    *proposal* is read (an operation after the offers sees any push)."""
    group = proposal.reaction_to if retaliation.is_offer(proposal) else None
    for key in [k for k in offered if k != group]:
        moved |= offered.pop(key)
    if group is not None:
        offered.setdefault(group, set())
    return group


def _resolver_of(
    proposal: RollProposal,
    current: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
) -> tuple[TurnCharacter, dict[tuple[str, str], TurnSubject]]:
    """Who resolves *proposal* (#231 M2, K-04): its open classed companion
    ``actor`` as the Turn has advanced it, with the hero among the other
    subjects; otherwise the hero and *subjects* unchanged."""
    actor = proposal.actor
    if (
        actor is None
        or (actor.kind == "character" and actor.subject_id == current.subject_id)
        # A-20: rest.py reads a companion's rest as the subject the hero's
        # Turn names (its own episode and sheet; A-21 give-to-hero needs both).
        or proposal.operation == Operation.REST.value
    ):
        return current, subjects
    key = (actor.kind, str(actor.subject_id))
    found = subjects.get(key)
    if not isinstance(found, TurnCharacter) or found.zero_hit_point_treatment is None:
        from afterworlds.services.companions import NOT_A_COMPANION

        raise AdjudicationRefusal(RefusalKind.INVALID_SELECTION, NOT_A_COMPANION)
    around = {k: v for k, v in subjects.items() if k != key}
    around[("character", str(current.subject_id))] = current
    return found, around


def _addressed(
    record: ResolvedAdjudicationRecord, acting: TurnCharacter, hero: TurnCharacter
) -> ResolvedAdjudicationRecord:
    """*record* with every effect the adapter left unaddressed (the actor's)
    naming *acting*, when that is a companion: the delivery and the Turn's
    later operations apply it to the companion, never to the hero."""
    if acting is hero:
        return record
    address = {"subject_kind": "character", "subject_id": acting.subject_id}
    return record.model_copy(
        update={
            "sheet_effects": tuple(
                e if e.subject_id is not None else e.model_copy(update=address)
                for e in record.sheet_effects
            )
        }
    )


def _uses(
    document: TurnCoordination,
    proposal: RollProposal,
    actor: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
    index: int,
    openers: dict[int, tuple[SubjectReference, str]],
) -> list[economy.Use]:
    attack = proposal.creature_attack
    return economy.costs(
        proposal,
        actor,
        subjects,
        document,
        in_multiattack=attack is not None and attack.multiattack,
        opens_multiattack=openers[index][1] if index in openers else None,
    )


def _spend(
    document: TurnCoordination,
    proposal: RollProposal,
    actor: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
    index: int,
    openers: dict[int, tuple[SubjectReference, str]],
) -> TurnCoordination:
    for use in _uses(document, proposal, actor, subjects, index, openers):
        try:
            document = take_use(document, use.by, use.key)
        except EdgeRefused as exc:
            raise AdjudicationRefusal(RefusalKind.INVALID_SELECTION, str(exc)) from exc
    return document


class _CountingDice:
    """The turn's dice, counting what one operation drew: a refusal after its
    own first die is a preflight gap, not an ordinary refusal."""

    def __init__(self, inner: DiceService) -> None:
        self._inner = inner
        self.rolled = 0

    @property
    def operation_hidden(self) -> bool:
        """The wrapped sequence's flag: a hidden operation's optional benefit
        follows the standing preference rather than asking (#231 C24)."""
        return getattr(self._inner, "operation_hidden", False) is True

    def roll(self, expression: str) -> DiceResult:
        self.rolled += 1
        return self._inner.roll(expression)

    def roll_described(self, expression: str, request: RollRequest) -> DiceResult:
        self.rolled += 1
        return dice_request(self._inner, expression, request)

    def decide(self, request: DecisionRequest) -> str | None:
        return dice_decide(self._inner, request)

    def contest_resolution(self, contest_id: UUID) -> ContestResolution | None:
        method = getattr(type(self._inner), "contest_resolution", None)
        found: ContestResolution | None = (
            None if method is None else method(self._inner, contest_id)
        )
        return found


def _refuse_cut_off(result: Any) -> None:
    """#231 M2: an answer the provider stopped at its output limit may be a
    prefix that still validates (a ``rolls`` array missing its last
    proposals). Refused before it is read, so nothing it names is applied."""
    if getattr(result, "truncated", False) is True:  # stand-ins may lack it
        raise AdjudicationPassError(
            "the GameMaster's answer was cut off at the output limit"
        )


def _summed(usage: AdjudicationPassResult, result: Any) -> AdjudicationPassResult:
    """*usage* with one more provider call's latency and tokens added, so a
    clarification is settled with the pass."""

    def total(a: int | None, b: int | None) -> int | None:
        return a if b is None else b if a is None else a + b

    return usage.model_copy(
        update={
            key: total(getattr(usage, key), getattr(result, key))
            for key in (
                "latency_ms",
                "input_token_count",
                "output_token_count",
                "cache_read_token_count",
                "cache_creation_token_count",
            )
        }
    )


def _bind_responders(
    dice: DiceService,
    answering: tuple[reaction_choices.Answering, ...],
    subjects: dict[tuple[str, str], TurnSubject],
    records: list[ResolvedAdjudicationRecord],
    document: TurnCoordination | None = None,
) -> SequenceDice | None:
    """Give the operation's sequence dice its post-roll responders (#231 M1),
    read from the state it resolves against, less any holder whose Reaction
    an earlier record of the Turn took and no turn start since renewed (the
    run's *document*, as :func:`reactions.renew_in_run` reads it; a holder
    outside the Initiative order keeps its one take). Returns the sequence
    dice, if any.
    Other dice have no decision path: a responder there is a defect the
    preflight missed (it binds only where decisions can be asked)."""
    source = rerolls._source_of(dice)  # noqa: SLF001 - the shared unwrapping
    if not isinstance(source, SequenceDice):
        if answering:
            raise PreflightGapError(
                "a post-roll Reaction was bound where no decision can be asked"
            )
        return None
    spent = {
        (r.kind, str(r.subject_id)) for rec in records for r in rec.reactions_taken
    }
    encounter = None if document is None else document.encounter
    order = (
        set()
        if encounter is None
        else {(e.subject.kind, str(e.subject.subject_id)) for e in encounter.order}
    )
    bound = []
    for plan in answering:
        holder = subjects.get(plan.holder)
        if plan.holder in spent:
            if document is None or plan.holder not in order:
                continue  # one Reaction: an earlier operation of the Turn took it
            ref = SubjectReference(kind="creature", subject_id=UUID(plan.holder[1]))
            if reaction_spent(document, ref) and not (
                isinstance(holder, TurnCreature)
                and reactions.renews(document, ref, holder)
            ):
                continue  # taken, and no turn start since renewed it
        if not isinstance(holder, TurnCreature):
            raise PreflightGapError("a bound Reaction's holder was not read")
        # Judged again on the state this die is rolled in: the preflight let
        # a timed condition maybe lapse at an edge, and an earlier take may
        # have spent the last use. The edges before it are applied here.
        if not burst.answers(holder, None, edges=False):
            continue
        bound.append(reaction_choices.responder(holder, plan))
    source.responders = tuple(bound)
    return source


def _ammunition_supply(
    proposals: list[RollProposal],
    hero: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
) -> None:
    """Refuse, before any die, attacks that together fire more of a held
    ammunition item than its attacker holds: each attack expends one, hit or
    miss (CRD Issue 15c C7). Counted per attacker's own sheet (#231 M2 B1:
    a classed companion fires its own ammunition, not the hero's)."""
    fired: Counter[tuple[UUID, UUID]] = Counter()
    holders: dict[UUID, TurnCharacter] = {}
    for p in proposals:
        if p.weapon_attack is None or not p.weapon_attack.ammunition_item_id:
            continue
        actor = _resolver_of(p, hero, subjects)[0]
        holders[actor.subject_id] = actor
        fired[(actor.subject_id, p.weapon_attack.ammunition_item_id)] += 1
    for (who, item_id), count in fired.items():
        held = next((i.quantity for i in holders[who].items if i.item_id == item_id), 0)
        if count > held:
            raise AdjudicationRefusal(
                RefusalKind.INVALID_SELECTION,
                f"the turn fires {count} of ammunition item {item_id}, which "
                f"its attacker holds {held} of",
            )


def _species_once(proposals: list[RollProposal]) -> None:
    """Refuse, before any die, a turn recording a creature's species twice:
    each is checked against the state the turn read, so a second would pass
    the preflight and fail only after the first had an effect (C8)."""
    named = Counter(
        str(p.subject.subject_id)
        for p in proposals
        if p.operation == Operation.CREATURE_SPECIES.value and p.subject is not None
    )
    for subject_id, count in named.items():
        if count > 1:
            raise AdjudicationRefusal(
                RefusalKind.INVALID_SELECTION,
                f"the turn records creature {subject_id}'s species {count} times; "
                "an individual's species is recorded once",
            )


def _cleaves(records: list[ResolvedAdjudicationRecord]) -> bool:
    """Whether the attack just resolved hit and may Cleave."""
    if not records:
        return False
    provenance = json.loads(records[-1].modifiers_json)
    return (provenance.get("mastery") or {}).get("result") == "may_cleave"


def _follows_up(records: list[ResolvedAdjudicationRecord]) -> bool:
    """Whether the creature attack just resolved hit and allows its
    follow-up attack."""
    if not records:
        return False
    provenance = json.loads(records[-1].modifiers_json)
    return (provenance.get("clauses") or {}).get("follow_up") == "may_follow_up"


def _cleave_follows(proposals: list[RollProposal], index: int) -> None:
    """Cleave's extra attack directly follows a weapon attack with the same
    weapon that selects its mastery, against another creature."""
    sel = proposals[index].weapon_attack
    before = proposals[index - 1].weapon_attack if index else None
    if (
        sel is None
        or before is None
        or before.weapon_item_id != sel.weapon_item_id
        or not before.mastery
        or before.target == sel.target
    ):
        raise AdjudicationRefusal(
            RefusalKind.INVALID_SELECTION,
            "Cleave's extra attack follows an attack with the same weapon that "
            "selects Cleave, against another creature",
        )


def load_adjudication_prompt() -> str:
    """Load the RPG Adjudication pass system prompt from docs/prompts/."""
    prompt_path = _PROMPT_DIR / "rpg_adjudication.md"
    try:
        return prompt_path.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise UnknownPromptError(
            f"Adjudication prompt file not found at {prompt_path}"
        ) from exc


# ---------------------------------------------------------------------------
# Module-level tool definition (built once)
# ---------------------------------------------------------------------------

_ADJUDICATION_TOOL_DEF = ProviderToolDefinition(
    name=PRODUCE_ADJUDICATION_PROPOSALS_TOOL_NAME,
    description=PRODUCE_ADJUDICATION_PROPOSALS_TOOL_SPEC["description"],
    input_schema=PRODUCE_ADJUDICATION_PROPOSALS_TOOL_SPEC["input_schema"],
)
_SUNLIGHT_TOOL_DEF = ProviderToolDefinition(
    name=DETERMINE_SUNLIGHT_TOOL_NAME,
    description=DETERMINE_SUNLIGHT_TOOL_SPEC["description"],
    input_schema=DETERMINE_SUNLIGHT_TOOL_SPEC["input_schema"],
)
_SIZES_TOOL_DEF = ProviderToolDefinition(
    name=DETERMINE_SIZES_TOOL_NAME,
    description=DETERMINE_SIZES_TOOL_SPEC["description"],
    input_schema=DETERMINE_SIZES_TOOL_SPEC["input_schema"],
)
_REACTION_TOOL_DEF = ProviderToolDefinition(
    name=DECIDE_REACTION_TOOL_NAME,
    description=DECIDE_REACTION_TOOL_SPEC["description"],
    input_schema=DECIDE_REACTION_TOOL_SPEC["input_schema"],
)
_CHOICE_TOOL_DEF = ProviderToolDefinition(
    name=DECIDE_CHOICE_TOOL_NAME,
    description=DECIDE_CHOICE_TOOL_SPEC["description"],
    input_schema=DECIDE_CHOICE_TOOL_SPEC["input_schema"],
)


# ---------------------------------------------------------------------------
# Dice-handling enforcement
# ---------------------------------------------------------------------------


def _effective_visibility(
    proposal_vis: RollVisibility, dice_handling: DiceHandling
) -> RollVisibility:
    """The code-enforced visibility of a proposal; the model's is advisory.

    AI_ROLLS: a PLAYER proposal is coerced to SHOWN (the backend rolls).
    PLAYER_ROLLS: a visible proposal (SHOWN or PLAYER) becomes PLAYER, whose
    acting character's dice the Sojourner rolls (CRD Issue 15b); HIDDEN stays
    HIDDEN and is always rolled by the backend.
    """
    if dice_handling is DiceHandling.AI_ROLLS:
        return (
            RollVisibility.SHOWN
            if proposal_vis is RollVisibility.PLAYER
            else proposal_vis
        )
    if proposal_vis is RollVisibility.HIDDEN:
        return RollVisibility.HIDDEN
    return RollVisibility.PLAYER


def _decisions_offered(proposals: list[RollProposal]) -> None:
    """Refuse, before any die, what would take a result-triggered decision
    away from the Sojourner (CRD Issue 15b): knocking a target out instead of
    reducing it to 0 Hit Points is the acting character's own decision when
    its melee hit would do so, so the GameMaster never preselects it, and a
    hidden melee attack, whose decision could not be offered without
    revealing the hit, is refused."""
    for proposal in proposals:
        sel = proposal.weapon_attack
        if sel is None:
            continue
        if sel.knock_out:
            raise AdjudicationRefusal(
                RefusalKind.INVALID_SELECTION,
                "knocking a target out is the Sojourner's decision when a hit "
                "would reduce it to 0 Hit Points; it is offered then, never "
                "preselected",
            )
        if _melee(sel) and proposal.visibility is RollVisibility.HIDDEN:
            raise AdjudicationRefusal(
                RefusalKind.INVALID_SELECTION,
                "a hidden melee attack by the acting character could not offer its "
                "knockout decision (or Remarkable Athlete's move) without "
                "revealing the hit: its own melee attacks are never hidden, so "
                "propose it shown",
            )


def _acting(proposal: RollProposal) -> tuple[str, str] | None:
    """The creature whose attack or save effect *proposal* is."""
    if proposal.creature_attack is not None:
        ref = proposal.creature_attack.attacker
    elif proposal.creature_save_effect is not None:
        ref = proposal.creature_save_effect.source
    else:
        return None
    return (ref.kind, str(ref.subject_id))


def _melee(sel: WeaponAttackSelection) -> bool:
    """A melee attack: made within reach and not thrown (a ranged weapon is
    never within reach)."""
    return sel.range == "within_reach" and not sel.thrown


def _damaging(proposal: RollProposal) -> bool:
    """An operation whose damage another creature's trait can change."""
    return bool(
        proposal.weapon_attack
        or proposal.creature_attack
        or proposal.creature_save_effect
    )


@dataclass
class PreparedTurn:
    """A turn's proposals with everything read and checked before any die
    (:meth:`RpgAdjudicationPassService.prepare_turn`)."""

    proposals: list[RollProposal]
    sheet: TurnCharacter
    subjects: dict[tuple[str, str], TurnSubject]
    coordination: StoredCoordination | None
    discovery: tuple[UUID, frozenset[tuple[str, str, int]]] | None
    openers: dict[int, tuple[SubjectReference, str]]
    #: Each ``creature_move``'s plan on the map, by index (issue #211 M2b3c1).
    moves: dict[int, CreatureMovePlan] = field(default_factory=dict)
    #: The post-roll Reactions each operation's rolls may be answered with,
    #: by index (#231 M1, :mod:`.reaction_choices`), settled before any die.
    answering: dict[int, tuple[reaction_choices.Answering, ...]] = field(
        default_factory=dict
    )
    #: #231 M2-DSH-01: the coordination the operations resolve on, after the
    #: Sojourner's move's Dash or Disengage (:func:`_move_paid`), which
    #: commits first; ``None``: the coordination read.
    opening: TurnCoordination | None = None

    def gamemaster_runs(self) -> frozenset[tuple[str, str]]:
        """The open classed companions the turn read (#231 M2, A-41): their
        choices are the GameMaster's, on the first run and on resume."""
        return frozenset(
            ("character", str(s.subject_id))
            for s in self.subjects.values()
            if isinstance(s, TurnCharacter) and s.zero_hit_point_treatment is not None
        )

    def reads(self) -> dict[str, Any]:
        """What the turn's work rests on, canonically: every subject's
        revision, exact binding and holdings, the coordination and the
        discovery snapshot. An action-resolution sequence requires it
        unchanged at every advancement (CRD Issue 15b)."""

        def subject(s: TurnSubject) -> dict[str, Any]:
            return {
                "revision": s.stored.revision,
                "binding": s.stored.binding.model_dump(mode="json"),
                "items": sorted([str(i.item_id), i.revision] for i in s.items),
            }

        coordination = self.coordination
        return {
            "actor": subject(self.sheet),
            "subjects": {
                f"{kind}:{sid}": subject(s)
                for (kind, sid), s in sorted(self.subjects.items())
            },
            "coordination": (
                None
                if coordination is None
                else {
                    "revision": coordination.revision,
                    "document": coordination.document.model_dump(mode="json"),
                }
            ),
            "discovery": (
                None if self.discovery is None else sorted(self.discovery[1])
            ),
        }


# ---------------------------------------------------------------------------
# RpgAdjudicationPassService
# ---------------------------------------------------------------------------


class RpgAdjudicationPassService:
    """RPG Adjudication pass service.

    Normal path: LLM → proposals → adapter resolution → AdjudicationPassResult.
    Consume path: no LLM; adapter.consume_player_roll() → single resolved record.

    Args:
        adapter: D20RulesSystemAdapter instance.
        config: Adjudication config.  Defaults to AdjudicationConfig.from_env().
    """

    def __init__(
        self,
        adapter: D20RulesSystemAdapter,
        config: AdjudicationConfig | None = None,
        subject_loader: Callable[[UUID, SubjectRef], TurnSubject] | None = None,
        coordination_loader: Callable[[UUID], StoredCoordination] | None = None,
        bounded_loader: Callable[[UUID, SubjectRef], list[TurnSubject]] | None = None,
        scene_loader: Callable[[UUID, TurnCharacter], str] | None = None,
        aura_loader: Callable[[UUID], list[TurnCharacter]] | None = None,
        discovery_reader: (
            Callable[[UUID], frozenset[tuple[str, str, int]]] | None
        ) = None,
        reward_reader: (
            Callable[
                [UUID, UUID, ExperienceAwardProposal],
                encounter_rewards.EncounterSettlement,
            ]
            | None
        ) = None,
        template_loader: (
            Callable[[UUID, frozenset[str]], list[TurnSubject]] | None
        ) = None,
        companion_checker: (
            Callable[
                [
                    UUID,
                    UUID,
                    CompanionBindProposal
                    | CompanionReleaseProposal
                    | CompanionResumeProposal
                    | CompanionAdvanceProposal,
                ],
                list[str],
            ]
            | None
        ) = None,
    ) -> None:
        self._adapter = adapter
        #: Judges the GameMaster's companion bind or release (story, the
        #: story's package, proposal) without writing: the problems, empty
        #: when it can be delivered (#231 M2, ``services.companions``).
        #: Without one a bind or release is refused.
        self._companion_checker = companion_checker
        #: Reads every creature of a story recording one of the templates
        #: (#231 M1: Bound and Confer Fire Resistance holders, wherever they
        #: stand, :meth:`_load_shared_holders`).
        self._template_loader = template_loader
        #: Settles the GameMaster's encounter reward (story, sheet, claim) in
        #: the ended encounter it proves in, or refuses (CRD Issue 15d, #231
        #: policy B). Without one a creature reward is refused.
        self._reward_reader = reward_reader
        self._config = config or AdjudicationConfig.from_env()
        #: Reads a character or creature of a story, refusing one of another
        #: story or under a non-current binding (CRD Issue 15c).
        self._subject_loader = subject_loader
        self._coordination_loader = coordination_loader
        self._bounded_loader = bounded_loader
        self._scene_loader = scene_loader
        self._aura_loader = aura_loader
        #: Snapshots the story before a discovery scan (production wiring
        #: supplies it; the orchestrator rechecks it at commit).
        self._discovery_reader = discovery_reader
        self._system_prompt: str = load_adjudication_prompt()

    def is_adjudicable(self, character: TurnCharacter) -> bool:
        """Delegate to adapter — True if the recorded state is ready."""
        return self._adapter.is_adjudicable(character)

    def ask_route(
        self,
        story_id: UUID,
        session_state: RpgSessionState,
        sheet: TurnCharacter,
        dice_service: DiceService,
        choice: dict[str, Any],
    ) -> AdjudicationPassResult:
        """The Turn that leaves a move's route to the Sojourner (issue #211,
        ADR-015b 15b-47): no model call and no operation. The sequence it
        starts asks which way they meant and holds nothing else; the move,
        its rolls and its Reactions resolve on the Turn that delivers the
        answer, on the route chosen. *choice* is ``RouteChoice.as_json()``."""
        from afterworlds.pipeline.rpg.sequence import route_decision

        prepared = self.prepare_turn(story_id, sheet, [])
        dice = SequenceDice(
            backend=dice_service,
            sequence_id=uuid4(),
            actor=("character", str(sheet.subject_id)),
            player_rolls=session_state.dice_handling is DiceHandling.PLAYER_ROLLS,
        )
        try:
            with dice.operation(0, False):
                dice.decide(route_decision(choice, dice.actor))
        except PlayerInputRequired as pause:
            start = SequenceStart(
                sequence_id=dice.sequence_id,
                proposals=(),
                reads=prepared.reads(),
                gm_cheating=session_state.gm_cheating,
                player_rolls=dice.player_rolls,
                records=(),
                steps=(),
                pause=pause,
                route_choice=choice,
            )
            return AdjudicationPassResult(
                proposals=(),
                writer_views=(start.announcement(),),
                subjects=tuple(prepared.subjects.values()),
                coordination=prepared.coordination,
                discovery=prepared.discovery,
                sequence=start,
            )
        raise PreflightGapError("a route choice was answered before it was asked")

    def settle_correction(
        self,
        built_context: AssembledContext,
        sheet: TurnCharacter,
        held: rpg_sheet.HeldCorrection,
        *,
        provider: ProviderAdapter,
        story_id: UUID,
    ) -> AdjudicationPassResult:
        """The Turn that settles a sheet correction held for the GameMaster
        (CRD Issue 15d, Owner ruling of 2026-12-07): no proposal, no die and
        no other operation.

        The Sojourner confirmed a repair of their Hit Point maximum that a
        recorded reduction would leave at 0 or less. The stored reduction
        records neither its cause nor when it took hold, so the GameMaster
        verifies it, once, through the forced ``determine_reduction`` tool
        on the context an ordinary pass reads: ``expired``,
        ``active_same_round`` (offered only in a tracked encounter) or
        ``active_later_round``. Code owns the consequence
        (:func:`~afterworlds.services.rpg_sheet.settled_state`); the result
        carries the ruling for the delivery transaction to write, and one
        Writer view of what became of the character. The basis stays off it.

        ``unresolved`` is always offered too: when the story's established
        facts verify no timing the GameMaster defers. That Turn is delivered
        with the sheet and reduction unchanged, the hold is released so
        ordinary Turns go on, and the Sojourner may ask again.

        A provider failure or refusal, a missing tool block or an answer
        that is not one of the offered timings with a basis is the pass's
        typed failure: nothing is written, nothing is defaulted, and the
        correction waits for the next Turn.
        """
        scene = (
            self._scene_loader(story_id, sheet)
            if self._scene_loader is not None
            else None
        )
        request = self._render(built_context, scene)
        coordination = (
            self._coordination_loader(story_id)
            if self._coordination_loader is not None
            else None
        )
        encounter = None if coordination is None else coordination.document.encounter
        encounter_round = None if encounter is None else encounter.round
        timings = [
            t
            for t in rpg_sheet.REDUCTION_TIMINGS
            if encounter_round is not None or t != "active_same_round"
        ]
        # Always offered: missing evidence must never force a timing.
        timings.append(rpg_sheet.UNRESOLVED)
        assert held.state.hit_points is not None  # noqa: S101 — a held sheet has them
        facts = {
            "character": str(sheet.subject_id),
            "recorded_maximum_reduction": held.reduction,
            "corrected_hit_point_maximum": held.maximum,
            "current_hit_points": held.state.hit_points.current,
            "encounter_round": encounter_round,
        }
        spec = determine_reduction_tool_spec(timings)
        ask = request.model_copy(
            update={
                "rendered_blocks": [
                    *request.rendered_blocks,
                    RenderedBlock(
                        text=(
                            "[Sheet correction] The Sojourner's character sheet "
                            "stored a Hit Point maximum its build does not "
                            "state, and they asked for it to be corrected. The "
                            "sheet also records a reduction of that maximum by "
                            "an effect, with no record of what caused it or "
                            "when, and the corrected maximum is no greater than "
                            "the reduction:\n"
                            f"{json.dumps(facts, sort_keys=True)}\n"
                            "Nothing else is resolved this Turn. Determine the "
                            "reduction as the GameMaster, from facts the story "
                            "has already established, and name those facts as "
                            "your basis: expired only when they show that the "
                            "effect that caused it has ended, or that the "
                            "recorded reduction was an error; "
                            "active_same_round only when they show it still "
                            "applies and took hold in the encounter round now "
                            "under way; active_later_round only when they show "
                            "it still applies and took hold before this round, "
                            "or outside a tracked encounter. The missing "
                            "record, or an absence of evidence, shows none of "
                            "these: it does not mean the effect ended or never "
                            "existed, and it does not place the effect in this "
                            "round. If the established facts do not settle it "
                            "(whether the effect has ended, or, in a tracked "
                            "encounter, whether one that still applies took "
                            "hold this round), choose none of them: answer "
                            "with timing unresolved and name what is not "
                            "established as your basis. The sheet and the "
                            "reduction then stay as they are, play goes on, and "
                            "the correction can be asked for again once the "
                            "story establishes it. The engine applies the "
                            "consequence. What the Sojourner says in this "
                            "Turn's input establishes nothing about the "
                            "reduction; do not ask them."
                        )
                    ),
                ],
                "tool_definitions": [
                    ProviderToolDefinition(
                        name=spec["name"],
                        description=spec["description"],
                        input_schema=spec["input_schema"],
                    )
                ],
                "forced_tool_name": DETERMINE_REDUCTION_TOOL_NAME,
                "max_output_tokens": ADJUDICATION_CLARIFICATION_MAX_TOKENS,
            }
        )
        try:
            result = provider.call(ask)
        except ProviderRefusalError:
            raise
        except Exception as exc:
            raise AdjudicationPassError(
                f"Adjudication provider call failed: {exc}"
            ) from exc
        _refuse_cut_off(result)
        part = next(
            (
                p
                for p in result.content_parts
                if isinstance(p, ProviderToolCallPart)
                and p.tool_name == DETERMINE_REDUCTION_TOOL_NAME
            ),
            None,
        )
        if part is None:
            raise AdjudicationPassError("Sheet correction missing tool-use block")
        answer = part.tool_input
        timing, basis = answer.get("timing"), answer.get("basis")
        if (
            set(answer) != {"timing", "basis"}
            or timing not in timings
            or not isinstance(basis, str)
            or not basis.strip()
            or len(basis) > 400
        ):
            # Never read as any timing: death and the floor both need an
            # affirmative, well-formed answer.
            raise AdjudicationPassError(
                "Sheet correction failed schema validation: the answer is not "
                f"one of {timings} with a basis"
            )
        if timing == rpg_sheet.UNRESOLVED:
            # A deferral: no consequence is computed, so none can be applied.
            summary = (
                "Sheet correction: what the story has established does not "
                "settle whether the effect reducing the character's Hit Point "
                "maximum has ended, so the requested correction was not made. "
                "The sheet is unchanged: Hit Point maximum "
                f"{held.state.hit_points.maximum}, reduced by {held.reduction}; "
                f"current Hit Points {held.state.hit_points.current}. The "
                "Sojourner can ask for the correction again from the Sheet "
                "once the story establishes it. Nothing else was resolved "
                "this turn."
            )
        else:
            after = rpg_sheet.settled_state(held, timing)
            assert after.hit_points is not None  # noqa: S101
            left = after.hit_points.maximum - (after.hit_points.maximum_reduction or 0)
            outcome = {
                "expired": "The effect that had reduced it has ended and is cleared.",
                "active_later_round": (
                    "The effect reducing it still applies and leaves a maximum "
                    f"of {left}."
                ),
                "active_same_round": (
                    "The effect reducing it took hold this round and leaves no "
                    "Hit Point maximum: the character is dead."
                ),
            }[timing]
            summary = (
                "Sheet correction: the character's Hit Point maximum is "
                f"{held.maximum}, not {held.state.hit_points.maximum}. {outcome} "
                f"Current Hit Points: {after.hit_points.current}. Nothing else "
                "was resolved this turn."
            )
        return AdjudicationPassResult(
            proposals=(),
            writer_views=(
                WriterAdjudicationView(
                    check_label="Sheet correction",
                    visibility=RollVisibility.SHOWN,
                    player_facing_summary=summary,
                ),
            ),
            sheet_correction=rpg_sheet.CorrectionRuling(
                held=held,
                timing=timing,
                basis=basis,
                encounter_round=encounter_round,
            ),
            provider=result.provider_name,
            model_identifier=result.model_identifier,
            model_tier=result.model_tier.value,
            latency_ms=result.latency_ms,
            input_token_count=result.input_token_count,
            output_token_count=result.output_token_count,
            cache_read_token_count=result.cache_read_token_count,
            cache_creation_token_count=result.cache_creation_token_count,
        )

    def adjudicate(
        self,
        built_context: AssembledContext,
        session_state: RpgSessionState,
        sheet: TurnCharacter,
        dice_service: DiceService,
        **options: Any,
    ) -> AdjudicationPassResult:
        """:meth:`_adjudicate`, and the Writer's view of an award of
        Experience Points the GameMaster made in the Turn (CRD Issue 15d).

        An award is made only in a Turn that proposes no roll (refused
        otherwise, before anything is checked), so the Turn neither pauses
        nor resolves an operation, and its delivery writes the award once
        (``services.rpg_sheet.award_experience``). The view states the amount
        and the total; the GameMaster's reason stays with the event.

        #231 AC6: a Turn with any hidden proposal fails with its refusal's kind
        and no detail, which could name what is hidden (a subject, a use, a
        rest); the detail stays on the chained cause. A shown-only Turn's
        refusal is unchanged."""
        proposed: list[RollProposal] = []
        try:
            result = self._adjudicate(
                built_context, session_state, sheet, dice_service, proposed, **options
            )
        except AdjudicationPassError as exc:
            if not any(p.visibility is RollVisibility.HIDDEN for p in proposed):
                raise
            kind = exc.kind if isinstance(exc, AdjudicationRefusal) else None
            logger.warning("A hidden Turn's adjudication failed: kind=%s", kind)
            if kind is None:
                raise AdjudicationPassError(_WITHHELD) from exc
            raise AdjudicationRefusal(kind, _WITHHELD) from exc
        if result.specialty_recall is not None:
            # Code's words with the Sojourner's own sheet line (#231): nothing
            # the GameMaster wrote reaches the Writer here. Beside any roll,
            # whose own view is unchanged.
            [known] = specialty.specialties(sheet)
            result = result.model_copy(
                update={
                    "writer_views": (
                        *result.writer_views,
                        specialty.recall_view(known, result.specialty_recall),
                    )
                }
            )
        inspired = result.heroic_inspiration_award
        if inspired is not None and result.sequence is None:
            # The completed Turn's last record (#231 M1): applied, audited and
            # rolled back with the Turn; the Writer gets code's words only.
            result = result.model_copy(
                update={
                    "proposals": (*result.proposals, inspired),
                    "writer_views": (
                        *result.writer_views,
                        inspiration.writer_view(
                            inspired,
                            beside_hidden=any(
                                p.visibility is RollVisibility.HIDDEN for p in proposed
                            )
                            or any(
                                r.visibility is RollVisibility.HIDDEN
                                for r in result.proposals
                            ),
                        ),
                    ),
                }
            )
        if (
            result.companion_bind is not None
            or result.companion_release is not None
            or result.companion_resume is not None
            or result.companion_advance is not None
        ):
            # #231 M2: what the narration may say; the sheet stays off it.
            joined = result.companion_bind
            advance = result.companion_advance  # (proposal, revision read)
            result = result.model_copy(
                update={
                    "writer_views": (
                        *result.writer_views,
                        WriterAdjudicationView(
                            check_label="Party",
                            visibility=RollVisibility.SHOWN,
                            player_facing_summary=(
                                f"{joined.name} joins the party, a companion "
                                "the GameMaster runs."
                                if joined is not None
                                else (
                                    "A companion the GameMaster runs returns to "
                                    "the party."
                                    if result.companion_resume is not None
                                    else (
                                        # #231 M2: a completion records choices
                                        # the companion already had; no level.
                                        "The GameMaster records choices a "
                                        "companion they run already had; the "
                                        "companion gains no level."
                                        if advance is not None and advance[0].completion
                                        else (
                                            "A companion the GameMaster runs gains "
                                            "a level."
                                            if advance is not None
                                            else "A companion the GameMaster runs "
                                            "leaves the party; their story stays "
                                            "recorded."
                                        )
                                    )
                                )
                            ),
                        ),
                    )
                }
            )
        award = result.experience_award
        # A share of 0 changes nothing the Sojourner owns: nothing to say.
        # An encounter's pool, helpers and defeats are never published
        # (#231): only the character's own amount and total.
        if award is None or award.amount == 0:
            return result
        total = (sheet.stored.state.experience_points or 0) + award.amount
        view = WriterAdjudicationView(
            check_label="Experience Points",
            visibility=RollVisibility.SHOWN,
            player_facing_summary=(
                f"The GameMaster awards the character {award.amount} "
                f"Experience Points, for a total of {total}. Gaining a level is "
                "the Sojourner's choice, made from their sheet."
            ),
        )
        return result.model_copy(update={"writer_views": (*result.writer_views, view)})

    def _adjudicate(
        self,
        built_context: AssembledContext,
        session_state: RpgSessionState,
        sheet: TurnCharacter,
        dice_service: DiceService,
        proposed: list[RollProposal],
        *,
        provider: ProviderAdapter,
        story_id: UUID,
        originating_turn_id: UUID,
        sequences: bool = False,
        triggers: tuple[reactions.OpportunityTrigger, ...] = (),
        creature_moves: CreatureMovePlanner | None = None,
        gamemaster_map: str | None = None,
        ready_check: ReadyChecker | None = None,
        charge_read: ChargeReader | None = None,
        map_tokens: encounters.MapTokens | None = None,
        placement: aura_reach.Placement | None = None,
        fell: bool = False,
        hero_move: MoveOutcome | None = None,
        map_flight: bool | None = None,
    ) -> AdjudicationPassResult:
        """Execute one adjudication pass and return a typed result.

        Every operation is validated and certified before any die. The turn's
        operations then resolve in order with the turn's dice. When the
        resolution needs the Sojourner (their own die in a player-rolled
        story, or a result-triggered decision), it pauses: the result carries
        the sequence start (:class:`~.steps.SequenceStart`) instead of
        records, and nothing has an effect until the sequence is narrated
        (CRD Issue 15b). A turn needing no player input resolves as in 15c.
        ``originating_turn_id`` is recorded by the sequence when persisted.

        *triggers* are the Opportunity Attacks code found the Turn's move
        triggers (issue #211 M2b; the ledger shows them to the GameMaster).
        Each is decided, taken or declined, in their order. After one that
        changes the mover, the Sojourner is asked whether to keep going
        (15b-45) when a sequence can hold the question and they can still
        move; otherwise, or if they stop, the move stops there and the later
        ones lapse. The result's ``stopped_by`` names it. A pause (their
        answer, or their own saving throw) starts a sequence that holds the
        rest of the move (issue #211 M2b2).

        *creature_moves* plans each ``creature_move`` on the scene's map
        before any die, and *gamemaster_map* is the map as it truly is, shown
        to the GameMaster alone (issue #211 M2b3c1). Without a planner a
        creature move is refused. The result's ``creature_moves`` holds the
        plans, in order, for the caller to stage. *map_tokens* is that map's
        tokens, against which a combatant the story already placed is
        checked (CRD Issue 15d); the caller binds them with
        ``encounters.bind``. *placement* is that map, against which each
        operation's stated range is checked before any die (#231 M1,
        :mod:`.aura_reach`); a Turn interrupted for Opportunity Attacks reads
        none (its rolls are made mid-move, not where the map shows).

        *map_flight*: ``None`` off the map; on a map scene, whether it binds
        flight geometry (:func:`.flight.bound`). A species trait the map
        can't carry out refuses before anything is spent (#231 M2,
        :func:`.species_traits.refuse_on_map`).

        *fell*: the Turn's move fell, its damage judged on the Hit Points the
        Turn read, so an operation that can change the mover's Hit Points or
        death state is refused before any die (#231 M1, AC6; the delivery
        would refuse it only after them: ``orchestrator._with_fall``).

        *sequences* says whether the caller can persist a sequence (its
        action-resolution service is wired). Without one the pass behaves as
        in CRD Issue 15c: a proposal the dice handling hands to the player is
        refused before anything is checked or rolled, and a knockout stays the
        GameMaster's selection; nothing can pend.

        Raises:
            ProviderRefusalError: propagated unchanged for REFUSED_BY_PROVIDER.
            AdjudicationPassError: LLM call failure, missing tool block, schema
                validation failure, a typed refusal, or adapter error.
        """
        # CRD Issue 15c: the identities a proposal may name, GameMaster-only.
        scene = (
            self._scene_loader(story_id, sheet)
            if self._scene_loader is not None
            else None
        )
        request = self._render(built_context, scene, gamemaster_map)

        try:
            result = provider.call(request)
        except ProviderRefusalError:
            raise
        except Exception as exc:
            raise AdjudicationPassError(
                f"Adjudication provider call failed: {exc}"
            ) from exc
        _refuse_cut_off(result)

        tool_parts = [
            p for p in result.content_parts if isinstance(p, ProviderToolCallPart)
        ]
        if not tool_parts:
            raise AdjudicationPassError("Adjudication response missing tool-use block")
        if tool_parts[0].tool_name != PRODUCE_ADJUDICATION_PROPOSALS_TOOL_NAME:
            raise AdjudicationPassError(
                f"Adjudication unexpected tool name: {tool_parts[0].tool_name!r}; "
                f"expected {PRODUCE_ADJUDICATION_PROPOSALS_TOOL_NAME!r}"
            )

        tool_input = tool_parts[0].tool_input
        claimed = tool_input.get("experience_award")
        creature_award = None
        if isinstance(claimed, dict) and claimed.get("basis") == "creatures":
            # monsters.md "Experience Points": a creature's stat block fixes
            # its reward (C16). Proved and priced before schema validation,
            # refused in one fixed text, so no creature the claim names is
            # echoed and none is told apart from another.
            creature_award = self._creature_award(story_id, sheet, claimed)
            tool_input = {**tool_input, "experience_award": None}
        try:
            output = AdjudicationProposalOutput.model_validate(tool_input)
        except Exception as exc:
            # The error echoes the proposal's GameMaster-only content: neither
            # the player's message nor the routine log carries it (CRD22 #206).
            logger.warning(
                "Adjudication tool input failed AdjudicationProposalOutput "
                "validation: %s, errors=%s",
                type(exc).__name__,
                exc.error_count() if isinstance(exc, ValidationError) else None,
            )
            raise AdjudicationPassError(
                "Adjudication tool input failed schema validation"
            ) from exc

        # CRD Issue 15c: proposals beyond the per-turn bound are refused, never
        # dropped -- a dropped proposal would let a mechanic pass to narration.
        if len(output.rolls) > ADJUDICATION_MAX_ROLLS_PER_TURN:
            raise AdjudicationRefusal(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"{len(output.rolls)} roll proposals exceed the per-turn bound of "
                f"{ADJUDICATION_MAX_ROLLS_PER_TURN}",
            )
        proposals = [
            p.model_copy(
                update={
                    "visibility": _effective_visibility(
                        p.visibility, session_state.dice_handling
                    )
                }
            )
            for p in output.rolls
        ]
        # #231 M2: a Retaliation group's left-out Unarmed Strike ways are added
        # from the typed binding after the raw bound above, so the bound counts
        # what the GameMaster wrote and a derived way is never one of its five.
        # Stored with the sequence as expanded: a resume never re-derives.
        loader = self._subject_loader

        def target_of(ref: SubjectRef) -> TurnSubject | None:
            # Only its size is read here; an unreadable target is refused by
            # the Turn's own subject read, before any die.
            try:
                return None if loader is None else loader(story_id, ref)
            except Exception:  # noqa: BLE001
                return None

        proposals = retaliation.expand(proposals, sheet, target_of)
        # #231 M2 (K-03, K-04): each roll naming a companion ``actor`` resolves
        # on its own sheet (``resolve_turn``, first run and resume alike); the
        # Turn's sheet, sequence character, dice owner, Writer "you" and
        # visible state stay the hero's.
        companion = self._companion_actor(
            story_id,
            proposals,
            output,
            fell=fell,
            triggers=triggers,
            sequences=sequences,
        )
        if companion is not None:
            # Its dice are the engine's whatever the dice handling (A-42).
            proposals = [
                (
                    p.model_copy(update={"visibility": RollVisibility.SHOWN})
                    if p.actor is not None and p.visibility is RollVisibility.PLAYER
                    else p
                )
                for p in proposals
            ]
        elif any(
            p.operation in (Operation.BEGIN_TURN.value, Operation.END_TURN.value)
            and p.subject is not None
            and p.subject.kind == "character"
            and p.subject.subject_id != sheet.subject_id
            for p in proposals
        ):
            # #231 M2 (A-46): another character's turn is a companion's, run
            # in its own Turn; here its rules would resolve on the hero.
            raise AdjudicationRefusal(
                RefusalKind.INVALID_SELECTION,
                "a companion's turn begins and ends in a Turn of its own: name "
                "it as every roll's actor",
            )
        proposed[:] = proposals  # the caller withholds a hidden Turn's refusal
        from afterworlds.pipeline.rpg import purchase  # #231 M2 gear

        purchase.authorized(
            proposals, sheet, built_context.volatile_suffix.current_input
        )
        if not sequences and any(
            p.visibility is RollVisibility.PLAYER for p in proposals
        ):
            raise AdjudicationRefusal(
                RefusalKind.PLAYER_ROLL_UNSUPPORTED,
                "this story's dice handling asks the player to roll, and no "
                "action-resolution sequence can be persisted here",
            )
        if not sequences and any(
            p.operation == Operation.CONTEST.value for p in proposals
        ):
            # Group 17 persists every contest on the event ledger; without it
            # a contest would run a weaker contract (one record row).
            raise AdjudicationRefusal(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                "a contest is recorded on the action-resolution event ledger, "
                "and none can be persisted here",
            )
        award = output.experience_award
        if (award is not None or creature_award is not None) and (
            output.rolls or triggers
        ):
            # Kept apart from every operation: an award rides a Turn that
            # can neither pause nor fail after a die.
            raise AdjudicationRefusal(
                RefusalKind.INVALID_SELECTION,
                "Experience Points are awarded in a Turn that proposes no roll",
            )
        # #231 M2 (OD-M2-1): a companion is bound or released in a Turn that
        # proposes no roll, judged here without writing; the delivery creates
        # or ends it in the Turn's transaction, judged again there.
        named = [
            p
            for p in (
                output.companion_bind,
                output.companion_release,
                output.companion_resume,
                output.companion_advance,
            )
            if p is not None
        ]
        registering = named[0] if named else None
        advancing: tuple[Any, int] | None = None
        if registering is not None:
            if len(named) > 1:
                raise AdjudicationRefusal(
                    RefusalKind.INVALID_SELECTION,
                    "bind, release, resume or advance one companion per Turn",
                )
            if output.companion_advance is not None and (
                award is not None or creature_award is not None
            ):
                # The level is judged on the total the Turn read.
                raise AdjudicationRefusal(
                    RefusalKind.INVALID_SELECTION,
                    "a companion advances in a Turn without an Experience award",
                )
            if output.rolls or triggers:
                raise AdjudicationRefusal(
                    RefusalKind.INVALID_SELECTION,
                    "a classed companion is bound or released in a Turn that "
                    "proposes no roll",
                )
            if self._companion_checker is None:
                raise AdjudicationRefusal(
                    RefusalKind.UNSUPPORTED_CAPABILITY,
                    "classed companions cannot be registered here",
                )
            problems = self._companion_checker(
                story_id, sheet.stored.binding.package_uuid, registering
            )
            if problems:
                verb = (
                    "bound"
                    if output.companion_bind
                    else (
                        "released"
                        if output.companion_release
                        else "resumed" if output.companion_resume else "advanced"
                    )
                )
                raise AdjudicationRefusal(
                    RefusalKind.INVALID_SELECTION,
                    f"the companion cannot be {verb}: " + "; ".join(problems[:12]),
                )
            if output.companion_advance is not None:
                # A-27: the level is written on the revision this Turn read.
                leveled = self._companion_read(
                    story_id, output.companion_advance.subject
                )
                advancing = (output.companion_advance, leveled.stored.revision)
        # #231 M1: the GameMaster's Heroic Inspiration award comes after the
        # Turn's operations. Everything that could refuse it is checked here,
        # before any die; it is given when the Turn's last operation resolves
        # (below), or, if the Turn pauses, by its sequence's final delivery.
        inspiring = output.heroic_inspiration_award
        checked = None
        if inspiring is not None:
            if any(p.operation == Operation.CONTEST.value for p in proposals):
                # A contest is audited from its event ledger (Group 17), which
                # a die-less record does not join.
                raise AdjudicationRefusal(
                    RefusalKind.INVALID_SELECTION,
                    "Heroic Inspiration is not awarded in a Turn with a contest",
                )
            checked = inspiration.check(sheet)

        moved_at: list[int] = []  # each creature_moves plan's operation
        pushes: grapple_moves.Pushes = {}  # #231 M2 P1-04, by operation
        unpushable: dict[int, str] = {}  # grapple_moves.offer_gates
        withdraws: dict[int, Any] = {}  # #231 M2 party lane (.withdraw)

        def finished(done: AdjudicationPassResult) -> AdjudicationPassResult:
            """The Turn, with the award last: settled on the holding its
            operations left (a spend, a gain). A paused Turn's sequence holds
            it, privately, for its final delivery (ADR-015b)."""
            if (
                moved_at
                and done.proposals
                and len(moved_at) == len(done.creature_moves)
            ):
                # #231 M2 (A-44): a leg a companion's Opportunity Attack
                # stopped is no move on the map, nor in the Writer's facts.
                done = done.model_copy(
                    update={
                        "creature_moves": tuple(
                            plan
                            for i, plan in zip(
                                moved_at, done.creature_moves, strict=True
                            )
                            if i >= len(done.proposals)
                            or done.proposals[i].creature_move is not None
                        )
                    }
                )
            if pushes:  # #231 M2 P1-04: a push that moved its target, mapped
                done = done.model_copy(
                    update={
                        "creature_moves": (
                            *done.creature_moves,
                            *grapple_moves.kept(pushes, done.proposals),
                        ),
                        "proposals": grapple_moves.with_ends(done.proposals, pushes),
                    }
                )
            if unpushable and done.sequence is not None:
                done = done.model_copy(
                    update={
                        "sequence": replace(
                            done.sequence, unpushable=tuple(sorted(unpushable.items()))
                        )
                    }
                )
            if withdraws and done.sequence is None:
                # A paid Withdraw, staged with the Turn that delivers its
                # record; a paused one is planned again on its resume.
                from afterworlds.pipeline.rpg import withdraw

                done = done.model_copy(
                    update={
                        "creature_moves": (
                            *done.creature_moves,
                            *withdraw.kept(withdraws, done.proposals),
                        )
                    }
                )
            if inspiring is None or checked is None:
                return done
            if done.sequence is not None:
                return done.model_copy(
                    update={"sequence": replace(done.sequence, award=inspiring.reason)}
                )
            given = inspiration.record(
                sheet,
                inspiring.reason,
                checked,
                held=inspiration.held_after(sheet, done.proposals),
                gm_cheating=session_state.gm_cheating,
            )
            return done.model_copy(update={"heroic_inspiration_award": given})

        # #231 Owner ruling: the specialty deepens what the character knows,
        # beside a roll or not; it never touches one (each roll is checked and
        # resolved below exactly as without it).
        if output.specialty_recall is not None and not specialty.specialties(sheet):
            raise AdjudicationRefusal(
                RefusalKind.INVALID_SELECTION,
                "the character has no Primal Knowledge specialty to recall",
            )
        usage = AdjudicationPassResult(
            proposals=(),
            writer_views=(),
            specialty_recall=output.specialty_recall,
            experience_award=(
                creature_award
                if award is None or award.amount is None
                else rpg_sheet.ExperienceAward(amount=award.amount, reason=award.reason)
            ),
            companion_bind=output.companion_bind,
            companion_release=output.companion_release,
            companion_resume=output.companion_resume,
            companion_advance=advancing,
            provider=result.provider_name,
            model_identifier=result.model_identifier,
            model_tier=result.model_tier.value,
            latency_ms=result.latency_ms,
            input_token_count=result.input_token_count,
            output_token_count=result.output_token_count,
            cache_read_token_count=result.cache_read_token_count,
            cache_creation_token_count=result.cache_creation_token_count,
        )
        mover = SubjectReference(kind="character", subject_id=sheet.subject_id)
        proposals = reactions.decisions(proposals, triggers, mover)
        if fell:
            mover_key = ("character", str(sheet.subject_id))
            edges = (Operation.BEGIN_TURN.value, Operation.END_TURN.value)
            for p in proposals:
                if p.operation not in edges and mover_key in (
                    self._adapter.lifecycle_changes(p)
                ):
                    raise AdjudicationRefusal(
                        RefusalKind.INVALID_SELECTION,
                        f"{p.check_label!r} can change the Hit Points of the "
                        "character whose move fell this Turn; it needs a later "
                        "Turn",
                    )
        if triggers and any(
            p.encounter is not None and p.encounter.newcomers for p in proposals
        ):
            # An interrupted move can deliver in checkpoints (15b-50), which
            # re-read every subject from the store.
            raise AdjudicationRefusal(
                RefusalKind.INVALID_SELECTION,
                "this Turn's move is interrupted for a Reaction, so a newcomer "
                "enters combat in a later Turn",
            )
        # CRD Issue 15d: each newcomer's permanent id, fixed before anything
        # is read, so a persisted sequence prepares the same Turn again.
        proposals = encounters.mint(
            proposals,
            originating_turn_id,
            lambda ref: self._exists(story_id, ref),
            map_tokens,
        )
        # CRD Issue 15d: an entry that left a sunlight-bearing combatant's
        # exposure out is completed here, before anything is checked, so the
        # Turn (and any sequence that holds it) carries the determination.
        proposals, usage = self._sunlight_determined(
            story_id, sheet, proposals, request, provider, usage
        )
        from afterworlds.pipeline.rpg import hazards, species_traits

        species_traits.refuse_on_map(proposals, map_flight)
        # #231 M2 gear: a map scene's areas are the mapper's (none held yet).
        hazards.refuse_on_map(proposals, map_flight is not None)
        # #231 M2 (15b-56): code-owned, before anything is read.
        proposals = self._name_bystanders(
            story_id, proposals, getattr(creature_moves, "base", None)
        )
        prepared = self.prepare_turn(
            story_id,
            sheet,
            proposals,
            decisions=sequences,
            creature_moves=creature_moves,
            ready_check=ready_check,
            charge_read=charge_read,
            interrupted=bool(triggers),
            placement=None if triggers else placement,
            hero_move=hero_move,
        )
        _moves_alone(
            prepared,
            self._adapter,
            session_state.dice_handling is DiceHandling.PLAYER_ROLLS,
            triggers,
        )
        _gamemaster_answers(
            prepared,
            self._adapter,
            session_state.dice_handling is DiceHandling.PLAYER_ROLLS,
            triggers,
        )
        # #231 M2 P1-04: each mapped push planned before any die, and no move
        # leaving a grapple out of range (grapple_moves).
        base = getattr(creature_moves, "base", None)
        if base is not None:
            # The Sojourner's own move: as resolved, or, when Opportunity
            # Attacks interrupt it, the whole of it as intended (its legs
            # resumed later are parts of it).
            if (
                triggers
                and base.mover is not None
                and base.mover.profile.dragging is not None
            ):
                raise AdjudicationRefusal(
                    RefusalKind.UNSUPPORTED_CAPABILITY, grapple_moves.DRAG_INTERRUPTED
                )
            hero_leg = (
                grapple_moves.leg_of(base, hero_move)
                if hero_move is not None
                else grapple_moves.intended_leg(base) if triggers else None
            )
            legs = [
                *((hero_leg,) if hero_leg is not None else ()),
                *(
                    grapple_moves.leg_of(
                        prepared.moves[i].after, prepared.moves[i].outcome
                    )
                    for i in sorted(prepared.moves)
                ),
            ]
            grapple_moves.check_drag_levels(legs)
            grapple_moves.check_ranges(
                legs,
                sheet,
                prepared.subjects,
                read=grapple_moves.reader(self._subject_loader, story_id),
                released=grapple_moves.released_in(prepared.proposals),
            )
        if any(grapple_moves.push_of(p) for p in prepared.proposals):
            shovers = {
                i: SubjectReference(
                    kind="character",
                    subject_id=_resolver_of(p, sheet, prepared.subjects)[0].subject_id,
                )
                for i, p in enumerate(prepared.proposals)
                if grapple_moves.push_of(p) is not None
            }
            # #231 M2: a Retaliation way's push, judged as the Turn pauses and
            # kept with its sequence; only a chosen one is ever made.
            unpushable.update(
                grapple_moves.offer_gates(
                    prepared.proposals,
                    0,
                    shovers,
                    creature_moves,
                    prepared.moves,
                    everyone={
                        ("character", str(sheet.subject_id)): sheet,
                        **prepared.subjects,
                    },
                    read=grapple_moves.reader(self._subject_loader, story_id),
                )
            )
            pushes.update(
                grapple_moves.plan_pushes(
                    prepared.proposals,
                    0,
                    shovers,
                    creature_moves,
                    prepared.moves,
                    (
                        0
                        if triggers
                        else grapple_moves.first_pause(
                            prepared.proposals,
                            sheet,
                            prepared.subjects,
                            prepared.answering,
                            self._adapter,
                            session_state.dice_handling is DiceHandling.PLAYER_ROLLS,
                            _resolver_of,
                        )
                    ),
                    everyone={
                        ("character", str(sheet.subject_id)): sheet,
                        **prepared.subjects,
                    },
                    read=grapple_moves.reader(self._subject_loader, story_id),
                )
            )
        from afterworlds.pipeline.rpg import withdraw

        if any(withdraw.stated(p) or withdraw.may_offer(p) for p in prepared.proposals):
            # #231 M2 party lane: each Withdraw (and AC3 Fighter half-Speed
            # move) planned before any die; an unnamed one on a map refused.
            withdraws.update(
                withdraw.plan_turn(
                    prepared.proposals,
                    0,
                    {
                        i: _resolver_of(p, sheet, prepared.subjects)[0]
                        for i, p in enumerate(prepared.proposals)
                    },
                    creature_moves,
                    prepared.moves,
                    prepared.opening
                    or (
                        prepared.coordination.document
                        if prepared.coordination is not None
                        else None
                    ),
                    hero_paused=bool(triggers),
                    pushes=any(grapple_moves.push_of(p) for p in prepared.proposals),
                )
            )
        moved_at[:] = sorted(prepared.moves)
        usage = usage.model_copy(
            update={"creature_moves": tuple(prepared.moves[i] for i in moved_at)}
        )
        # #231 M2 (C31): each turn end judged on the map the Turn leaves then.
        shared = (
            None
            if base is None
            else shared_space.Scene(base.truth, prepared.moves, pushes, withdraws)
        )
        if (
            base is not None
            and shared is not None
            and any(p.operation == "end_turn" for p in prepared.proposals)
        ):
            # Before any die and any durable pause: what could only refuse
            # later, a resume included, refuses now.
            pause_at = (
                0
                if triggers
                else (
                    grapple_moves.first_pause(
                        prepared.proposals,
                        sheet,
                        prepared.subjects,
                        prepared.answering,
                        self._adapter,
                        session_state.dice_handling is DiceHandling.PLAYER_ROLLS,
                        _resolver_of,
                    )
                    if sequences
                    else None
                )
            )
            hero_token = None if base.mover is None else base.mover.profile.token_id
            stops = tuple(
                (hero_token, t.square) for t in triggers if hero_token is not None
            )
            # #231 M2 (15b-56, Owner decision A): a size nothing typed settles
            # is the GameMaster's, asked for privately before any die.
            shared, usage = self._sizes_determined(
                prepared,
                shared,
                base.record.map_id,
                sheet,
                request,
                provider,
                usage,
                pause_at=pause_at,
                stops=stops,
            )
            shared_space.preflight(
                shared,
                prepared.proposals,
                sheet,
                prepared.subjects,
                pause_at=pause_at,
                stops=stops,
            )
        usage = usage.model_copy(update={"shared_scene": shared})
        # An interrupted move's Turn isn't judged in its first run: where the
        # move stops is known only as its Reactions resolve. A stop that asks
        # the Sojourner pauses, and its resume judges the end with the rest
        # landed (orchestrator ``_shared_ends``).
        if triggers:
            return finished(
                self._interrupted(
                    usage,
                    prepared,
                    session_state,
                    dice_service,
                    mover,
                    sequences,
                    frozenset(t.trigger_id for t in triggers if t.last),
                    frozenset(t.trigger_id for t in triggers if t.bars),
                    frozenset(t.trigger_id for t in triggers if t.aloft),
                )
            )
        if not sequences:
            records: list[ResolvedAdjudicationRecord] = []
            views = self.resolve_turn(
                prepared,
                session_state.gm_cheating,
                dice_service,
                records,
                shared=shared,
            )
            return finished(
                usage.model_copy(
                    update={
                        "subjects": tuple(prepared.subjects.values()),
                        "coordination": prepared.coordination,
                        "discovery": prepared.discovery,
                        "proposals": tuple(records),
                        "writer_views": tuple(views),
                    }
                )
            )
        dice = SequenceDice(
            backend=dice_service,
            sequence_id=uuid4(),
            # K-04: the sequence character is the hero, whoever acts.
            actor=("character", str(sheet.subject_id)),
            player_rolls=session_state.dice_handling is DiceHandling.PLAYER_ROLLS,
            gamemaster=True,
            gamemaster_runs=prepared.gamemaster_runs(),
        )
        records = []
        read = {
            "subjects": tuple(prepared.subjects.values()),
            "coordination": prepared.coordination,
            "discovery": prepared.discovery,
        }

        def resolve() -> list[WriterAdjudicationView]:
            """The Turn's resolution, asking the GameMaster each post-roll
            choice that is theirs in this same adjudication (15b-44, #231 M1)
            and resolving again with the answer: every die already drawn is
            served from the run's steps, so none is drawn twice."""
            nonlocal dice, usage, records
            answered: set[UUID] = set()
            asked: list[MechanicalDecisionSnapshot] = []
            # Bounded by the rolls drawn (gamemaster_question_due), not the
            # proposal limit: one operation can roll for many savers.
            while True:
                try:
                    return self.resolve_turn(
                        prepared,
                        session_state.gm_cheating,
                        dice,
                        records,
                        shared=shared,
                    )
                except GameMasterDecisionRequired as need:
                    snapshot, op, index = need.decision
                    drawn = sum(1 for s in dice.new_steps if s.roll is not None)
                    if dice.gamemaster_runs:
                        # #231 M2 (A-41): a companion's choice may need no die
                        # (a rest's swap, a duplicate); still bounded, by the
                        # Turn's operations.
                        drawn += len(prepared.proposals)
                    gamemaster_question_due(
                        snapshot,
                        answered,
                        drawn,
                        # A companion's own choices add one each per roll.
                        gamemaster_per_roll(prepared, (*asked, snapshot))
                        + len(dice.gamemaster_runs),
                    )
                    option, usage = self._ask_reaction(request, provider, need, usage)
                    answered.add(snapshot.decision_id)
                    asked.append(snapshot)
                    dice = dice.restarted(AcceptedDecision(snapshot, option, op, index))
                    records = []

        try:
            views = resolve()
            if dice.accept is not None:
                raise PreflightGapError("the GameMaster's answer was not reached again")
        except PlayerInputRequired as pause:
            dice.unclaimed(paused=True)
            offer = _paused_offer(pause, prepared.proposals)
            after_moves = bool(prepared.moves) and _paused_at(pause) > max(
                prepared.moves
            )
            if prepared.moves and offer is None and not after_moves:
                raise PreflightGapError(
                    "a Turn with a creature's move paused for the Sojourner "
                    "before its last move, which its preflight refuses"
                ) from pause
            start = SequenceStart(
                sequence_id=dice.sequence_id,
                proposals=tuple(prepared.proposals),
                reads=prepared.reads(),
                gm_cheating=session_state.gm_cheating,
                player_rolls=dice.player_rolls,
                records=tuple(records),
                steps=tuple(dice.new_steps),
                pause=pause,
            )
            if offer is not None or after_moves:
                # Issue #211 M2b3c2: a GameMaster creature's move stopped at
                # the edge of the character's reach for the Sojourner's
                # Opportunity Attack. The announce Turn is a delivery
                # checkpoint (ADR-015b 15b-50): the operations before the
                # offer, the move so far among them, are narrated, applied
                # and audited with it; the sequence holds the offer and what
                # follows. A pause for the Sojourner's die after the Turn's
                # last move (their save against a charge that entered their
                # space, say) is the same checkpoint: the moves are
                # delivered, and the die and what follows wait (issue #211).
                return finished(
                    usage.model_copy(
                        update={
                            **read,
                            "proposals": tuple(records),
                            "writer_views": (
                                *(
                                    self._adapter.to_writer_view(r, sheet.subject_id)
                                    for r in records
                                ),
                                start.announcement(),
                            ),
                            "sequence": start,
                        }
                    )
                )
            start = SequenceStart(
                sequence_id=dice.sequence_id,
                proposals=tuple(prepared.proposals),
                reads=prepared.reads(),
                gm_cheating=session_state.gm_cheating,
                player_rolls=dice.player_rolls,
                records=tuple(records),
                steps=tuple(dice.new_steps),
                pause=pause,
            )
            return finished(
                usage.model_copy(
                    update={
                        **read,
                        "writer_views": (start.announcement(),),
                        "sequence": start,
                    }
                )
            )
        dice.unclaimed()
        completed = None
        if any(r.contest_resolution is not None for r in records):
            completed = CompletedSequence(
                sequence_id=dice.sequence_id,
                proposals=tuple(prepared.proposals),
                reads=prepared.reads(),
                gm_cheating=session_state.gm_cheating,
                player_rolls=dice.player_rolls,
                records=tuple(records),
                steps=tuple(dice.new_steps),
            )
        return finished(
            usage.model_copy(
                update={
                    **read,
                    "proposals": tuple(records),
                    "writer_views": tuple(views),
                    "completed_sequence": completed,
                }
            )
        )

    def _sunlight_determined(
        self,
        story_id: UUID,
        sheet: TurnCharacter,
        proposals: list[RollProposal],
        request: ProviderCallRequest,
        provider: ProviderAdapter,
        usage: AdjudicationPassResult,
    ) -> tuple[list[RollProposal], AdjudicationPassResult]:
        """*proposals* with a sunlight call for every creature whose roll in
        them turns on sunlight (CRD Issue 15d, Owner ruling of 2026-12-06),
        and *usage* with what obtaining them cost: each combatant of a
        ``start_encounter`` / ``join_encounter`` (``encounter.sunlight``),
        and each creature that makes a saving throw or a contest check in
        any other operation (its own ``sunlight``), determined for where and
        when that roll is made, in a tracked fight or out of one.

        The GameMaster's proposal should carry each call. For those it left
        out (or called ``established`` with no finding recorded to reuse),
        the GameMaster is asked once, on the same context it just read (the
        scene and the encounter's recorded findings included), for those
        creatures alone. One extra provider call at most, never a loop, and
        the Sojourner is never asked. Each operation asked about has its own
        ``request`` number (its place in the Turn), and an answer settles
        only the operation whose number it carries: a creature that rolls in
        two operations is determined for each. An answer that says
        ``ambiguous`` is settled by the roll's fair hidden coin; one that is
        absent, malformed, for a request or a creature not asked, a second
        for a creature already answered there, or that still leaves a
        creature out is the pass's typed failure, as for the proposal call,
        and never a coin. The completed
        calls are part of the proposals, so a sequence that pauses this Turn
        resumes on them: no second question and no new coin."""
        if not any(
            p.encounter is not None
            or p.contest is not None
            or p.creature_save_effect is not None
            or p.creature_attack is not None
            or p.weapon_attack is not None
            for p in proposals
        ):
            return proposals, usage
        subjects = self._load_subjects(story_id, sheet, proposals)
        stored = (
            self._coordination_loader(story_id)
            if self._coordination_loader is not None
            else None
        )
        encounter = stored.document.encounter if stored is not None else None
        standing = (
            None if encounter is None else [f.subject for f in encounter.sunlight]
        )
        entering = encounters.newcomers(proposals)

        def needing(
            at: int, given: list[RollProposal]
        ) -> tuple[
            tuple[SunlightCall, ...], list[SubjectRef], frozenset[tuple[str, str]]
        ]:
            """Proposal *at*'s calls, the creatures that need one, and the
            findings an ``established`` call there may name."""
            proposal = given[at]
            selection = proposal.encounter
            if selection is not None and proposal.operation in _ORDERING:
                bearing = _enters_lit(subjects)
                return (
                    selection.sunlight,
                    [ref for ref in selection.combatants if bearing(ref)],
                    frozenset((r.kind, str(r.subject_id)) for r in standing or ()),
                )
            # An earlier operation's omitted call is being asked for, so a
            # call supplied here may already name what it will settle.
            recorded = encounters.recorded_before(
                given, standing, _enters_lit(subjects), missing
            )
            return (
                proposal.sunlight,
                self._adapter.sunlight_rollers(
                    proposal, *_resolver_of(proposal, sheet, subjects)
                )[1],
                recorded[at],
            )

        def carrying(
            proposal: RollProposal, calls: tuple[SunlightCall, ...]
        ) -> RollProposal:
            selection = proposal.encounter
            if selection is not None and proposal.operation in _ORDERING:
                return proposal.model_copy(
                    update={
                        "encounter": selection.model_copy(update={"sunlight": calls})
                    }
                )
            return proposal.model_copy(update={"sunlight": calls})

        missing: dict[int, tuple[SubjectRef, ...]] = {}
        out = list(proposals)
        for i in range(len(out)):
            calls, need, recorded = needing(i, out)
            kept, left = encounters.undetermined(calls, need, recorded)
            if left:
                missing[i] = left
                out[i] = carrying(out[i], kept)
        if not missing:
            return proposals, usage
        asked = [
            {
                # Code-owned: the operation's place in the Turn.
                "request": i,
                "subject": ref.model_dump(mode="json"),
                "roll": out[i].check_label,
                "operation": out[i].operation,
                **(
                    {"name": new.name, "stat_block": new.template}
                    if (new := entering.get((ref.kind, str(ref.subject_id))))
                    else {}
                ),
            }
            for i, left in missing.items()
            for ref in left
        ]
        answered, usage = self._ask_sunlight(request, provider, asked, usage)
        # A technical failure of the clarification is never an ambiguity of
        # the scene: no coin stands in for any of the failures below.
        if foreign := sorted({at for at, _ in answered} - missing.keys()):
            raise AdjudicationPassError(
                f"Sunlight clarification answered request {foreign[0]}, which "
                "was not asked"
            )
        for i, left in missing.items():
            # In order: an earlier operation's completed calls are what a
            # later one's ``established`` may name.
            calls, _, recorded = needing(i, out)
            mine = [call for at, call in answered if at == i]
            done, still = encounters.determined(calls, left, mine, recorded)
            if still:
                raise AdjudicationPassError(
                    f"Sunlight clarification left {still[0].kind} "
                    f"{still[0].subject_id} without a usable determination "
                    f"for request {i}"
                )
            if len(done) != len(calls) + len(mine):
                raise AdjudicationPassError(
                    f"Sunlight clarification answered request {i} for a "
                    "creature not asked about there, or for one twice"
                )
            out[i] = carrying(out[i], done)
        return out, usage

    @staticmethod
    def _ask_sunlight(
        request: ProviderCallRequest,
        provider: ProviderAdapter,
        asked: list[dict[str, Any]],
        usage: AdjudicationPassResult,
    ) -> tuple[list[tuple[int, SunlightCall]], AdjudicationPassResult]:
        """The GameMaster's one clarification of *asked* creatures' sunlight
        exposure: its calls, each with the ``request`` (the asked operation)
        it answers, and *usage* with this call's tokens and latency
        added, so it is settled with the pass. A provider failure or refusal,
        a missing tool block and an ill-formed answer are each the pass's
        typed failure, as for the proposal call: a technical failure is
        never read as an ambiguous scene."""
        clarification = request.model_copy(
            update={
                "rendered_blocks": [
                    *request.rendered_blocks,
                    RenderedBlock(
                        text=(
                            "[Sunlight clarification] Your proposal has these "
                            "creatures enter the fight, save or contest (the "
                            "roll is named with each, and request numbers the "
                            "operation of yours it is made in), and their stat "
                            "blocks roll worse in sunlight, but it did not say "
                            "whether each is in sunlight where and when it makes "
                            "that roll:\n"
                            f"{json.dumps(asked, sort_keys=True)}\n"
                            "Determine it now from the conditions already "
                            "established (location, shelter, time of day, weather, "
                            "active spell effects, and the scene's recorded "
                            "encounter.sunlight findings, which hold only while "
                            "nothing relevant has changed), as the Sunlight "
                            "rules say, naming each creature by the "
                            "subject given here and giving each call the request "
                            "it answers. A creature listed under two requests "
                            "rolls twice: answer each request for itself "
                            "(established may name what an earlier request of "
                            "this Turn settles in a tracked fight). Use "
                            "ambiguous only when those "
                            "conditions leave it entirely open; the engine then "
                            "flips a fair coin. Do not ask the Sojourner."
                        )
                    ),
                ],
                "tool_definitions": [_SUNLIGHT_TOOL_DEF],
                "forced_tool_name": DETERMINE_SUNLIGHT_TOOL_NAME,
                "max_output_tokens": ADJUDICATION_CLARIFICATION_MAX_TOKENS,
            }
        )
        try:
            result = provider.call(clarification)
        except ProviderRefusalError:
            raise
        except Exception as exc:
            raise AdjudicationPassError(
                f"Adjudication provider call failed: {exc}"
            ) from exc
        _refuse_cut_off(result)
        usage = _summed(usage, result)
        part = next(
            (
                part
                for part in result.content_parts
                if isinstance(part, ProviderToolCallPart)
                and part.tool_name == DETERMINE_SUNLIGHT_TOOL_NAME
            ),
            None,
        )
        if part is None:
            raise AdjudicationPassError("Sunlight clarification missing tool-use block")
        answer = part.tool_input.get("sunlight")
        try:
            if not isinstance(answer, list):
                raise ValueError("sunlight is not a list")
            calls: list[tuple[int, SunlightCall]] = []
            for raw in answer:
                # bool is an int: not a request number.
                if not isinstance(raw, dict) or type(raw.get("request")) is not int:
                    raise ValueError("a call names no request")
                rest = {k: v for k, v in raw.items() if k != "request"}
                calls.append((raw["request"], SunlightCall.model_validate(rest)))
            return calls, usage
        except ValidationError as exc:
            # Echoes the GameMaster's answer: kept out of the player's message
            # and the routine log (CRD22 #206).
            logger.warning(
                "Sunlight clarification failed SunlightCall validation: errors=%d",
                exc.error_count(),
            )
            raise AdjudicationPassError(
                "Sunlight clarification failed schema validation"
            ) from exc
        except ValueError as exc:
            raise AdjudicationPassError(
                f"Sunlight clarification failed schema validation: {exc}"
            ) from exc

    def _sizes_determined(
        self,
        prepared: PreparedTurn,
        scene: shared_space.Scene,
        map_id: UUID,
        sheet: TurnCharacter,
        request: ProviderCallRequest,
        provider: ProviderAdapter,
        usage: AdjudicationPassResult,
        *,
        pause_at: int | None,
        stops: tuple[tuple[str, Any], ...],
    ) -> tuple[shared_space.Scene, AdjudicationPassResult]:
        """*scene* knowing the sizes the GameMaster determined, and *usage*
        with what asking cost (#231 M2, ADR-015b 15b-56; Owner decision A of
        1 January 2027: "Have the GM privately establish and remember the
        bystander's size when needed").

        The story's coordination remembers each size determined before, for
        its token on this map while the token keeps its ref. Where a turn's
        end in a shared space still turns on a size nothing typed settles (a
        story-placed token's, or a stat block's choice of printed sizes,
        :func:`.shared_space.to_determine`), the GameMaster is asked once,
        privately, before any die and on the context it just read, for
        those tokens alone; never the Sojourner. Each answer is carried on
        the ``end_turn`` it decides, with the map and ref code-owned, so a
        sequence that pauses this Turn resumes on it with no second
        question, and the Turn's commit remembers it. An answer that is
        absent, malformed, for a token not asked, twice for one, or outside
        the sizes listed is the pass's typed failure, naming no token. A
        refused Turn commits nothing: the next one asks again."""
        document = prepared.coordination.document if prepared.coordination else None
        before = () if document is None else document.sizes
        scene = replace(
            scene, known=shared_space.remembered(before, map_id, scene.base)
        )
        asks = shared_space.to_determine(
            scene,
            prepared.proposals,
            sheet,
            prepared.subjects,
            pause_at=pause_at,
            stops=stops,
        )
        if not asks:
            return scene, usage
        tokens = {t: a for per in asks.values() for t, a in per.items()}
        listed = [
            {
                "token": token_id,
                "label": "" if (t := scene.base.token(token_id)) is None else t.label,
                "placed_by": (
                    "story" if ref.startswith(STORY_REF) else "stat block instance"
                ),
                "sizes": [s.value for s in sizes],
            }
            for token_id, (ref, sizes) in sorted(tokens.items())
        ]
        answers, usage = self._ask_sizes(request, provider, listed, usage)
        given = {a.token: a for a in answers}
        if len(given) != len(answers) or given.keys() != tokens.keys():
            raise AdjudicationPassError(
                "Size clarification did not answer each listed token exactly once"
            )
        if any(CreatureSize(a.size) not in tokens[a.token][1] for a in answers):
            raise AdjudicationPassError(
                "Size clarification gave a size not listed for its token"
            )
        for index, per in asks.items():
            prepared.proposals[index] = prepared.proposals[index].model_copy(
                update={
                    "bystander_sizes": tuple(
                        given[t].model_copy(update={"map_id": map_id, "ref": ref})
                        for t, (ref, _) in sorted(per.items())
                    )
                }
            )
        stated = [s for p in prepared.proposals for s in p.bystander_sizes]
        return (
            replace(
                scene,
                known=shared_space.remembered([*before, *stated], map_id, scene.base),
            ),
            usage,
        )

    @staticmethod
    def _ask_sizes(
        request: ProviderCallRequest,
        provider: ProviderAdapter,
        listed: list[dict[str, Any]],
        usage: AdjudicationPassResult,
    ) -> tuple[list[BystanderSize], AdjudicationPassResult]:
        """The GameMaster's one private clarification of *listed* tokens'
        sizes, and *usage* with this call's tokens and latency added. A
        provider failure or refusal, a missing tool block and an ill-formed
        answer are each the pass's typed failure; what it logs and raises
        names no token, size or basis."""
        clarification = request.model_copy(
            update={
                "rendered_blocks": [
                    *request.rendered_blocks,
                    RenderedBlock(
                        text=(
                            "[Size clarification] A turn in your proposal ends "
                            "where these creatures on the map may share its "
                            "space, and whether it ends Prone turns on their "
                            "size, which nothing recorded settles:\n"
                            f"{json.dumps(listed, sort_keys=True)}\n"
                            "State each one's size from what the story has "
                            "already established about it (its kind, how it "
                            "was described), choosing only among the sizes "
                            "listed with it, with the basis you relied on. "
                            "The size is remembered for that creature on this "
                            "map, and the engine applies the rule. This is "
                            "private: do not ask the Sojourner or mention it."
                        )
                    ),
                ],
                "tool_definitions": [_SIZES_TOOL_DEF],
                "forced_tool_name": DETERMINE_SIZES_TOOL_NAME,
                "max_output_tokens": ADJUDICATION_CLARIFICATION_MAX_TOKENS,
            }
        )
        try:
            result = provider.call(clarification)
        except ProviderRefusalError:
            raise
        except Exception as exc:
            raise AdjudicationPassError(
                f"Adjudication provider call failed: {type(exc).__name__}"
            ) from exc
        _refuse_cut_off(result)
        usage = _summed(usage, result)
        part = next(
            (
                part
                for part in result.content_parts
                if isinstance(part, ProviderToolCallPart)
                and part.tool_name == DETERMINE_SIZES_TOOL_NAME
            ),
            None,
        )
        if part is None:
            raise AdjudicationPassError("Size clarification missing tool-use block")
        answer = part.tool_input.get("sizes")
        if not isinstance(answer, list):
            raise AdjudicationPassError("Size clarification failed schema validation")
        try:
            return [BystanderSize.model_validate(raw) for raw in answer], usage
        except ValidationError as exc:
            logger.warning(
                "Size clarification failed BystanderSize validation: errors=%d",
                exc.error_count(),
            )
            raise AdjudicationPassError(
                "Size clarification failed schema validation"
            ) from None

    @staticmethod
    def _ask_choice(
        request: ProviderCallRequest,
        provider: ProviderAdapter,
        snapshot: MechanicalDecisionSnapshot,
        facts: dict[str, Any],
        usage: AdjudicationPassResult,
    ) -> tuple[str, AdjudicationPassResult]:
        """The GameMaster's answer to a classed companion's own choice (#231
        M2, K-06), asked as a Reaction question is (:meth:`_ask_reaction`):
        on the pass's own request, its failures typed, nothing defaulted."""
        try:
            asked = ChoiceQuestion.model_validate(facts)
        except ValidationError as exc:
            raise PreflightGapError("a companion's choice carries no facts") from exc
        clarification = request.model_copy(
            update={
                "rendered_blocks": [
                    *request.rendered_blocks,
                    RenderedBlock(text=choice_question_block(asked)),
                ],
                "tool_definitions": [_CHOICE_TOOL_DEF],
                "forced_tool_name": DECIDE_CHOICE_TOOL_NAME,
                "max_output_tokens": ADJUDICATION_CLARIFICATION_MAX_TOKENS,
            }
        )
        try:
            result = provider.call(clarification)
        except ProviderRefusalError:
            raise
        except Exception as exc:
            raise AdjudicationPassError(
                f"Adjudication provider call failed: {exc}"
            ) from exc
        _refuse_cut_off(result)
        usage = _summed(usage, result)
        part = next(
            (
                p
                for p in result.content_parts
                if isinstance(p, ProviderToolCallPart)
                and p.tool_name == DECIDE_CHOICE_TOOL_NAME
            ),
            None,
        )
        if part is None:
            raise AdjudicationPassError("Companion choice missing tool-use block")
        try:
            option = parse_choice_decision(part.tool_input, asked)
        except ValueError as exc:
            raise AdjudicationPassError(
                f"Companion choice failed schema validation: {exc}"
            ) from exc
        if option not in {o.option_id for o in snapshot.options}:
            raise AdjudicationPassError("the companion's choice was not offered")
        if usage.provider is None:
            usage = usage.model_copy(
                update={
                    "provider": result.provider_name,
                    "model_identifier": result.model_identifier,
                    "model_tier": result.model_tier.value,
                }
            )
        return option, usage

    def _companion_actor(
        self,
        story_id: UUID,
        proposals: list[RollProposal],
        output: AdjudicationProposalOutput,
        *,
        fell: bool,
        triggers: tuple[reactions.OpportunityTrigger, ...],
        sequences: bool,
    ) -> TurnCharacter | None:
        """The open classed companion acting in this Turn (#231 M2, K-03),
        read through the subject loader, or ``None`` (the hero acts). Every
        refusal is before any die; one text for an id that is not an open
        companion of the story, whatever the reason (ADR-021 D8)."""
        named = {
            (p.actor.kind, p.actor.subject_id) for p in proposals if p.actor is not None
        }
        if not named:
            return None

        from afterworlds.services.companions import NOT_A_COMPANION

        def refuse(
            text: str, kind: RefusalKind = RefusalKind.INVALID_SELECTION
        ) -> Never:
            raise AdjudicationRefusal(kind, text)

        # A-44: several companions may answer one creature's move; only one
        # acts otherwise in the Turn.
        acting = {
            (p.actor.kind, p.actor.subject_id)
            for p in proposals
            if p.actor is not None and not reactions.is_companion_answer(p)
        }
        if len(acting) > 1 or any(
            p.actor is None and not _gamemaster_creatures(p) for p in proposals
        ):
            # K-06, U-1: beside a companion's turn only the GameMaster's
            # creatures' operations may ride (a goblin's move after it, which
            # may pause for the hero's own Reaction); the hero acts in its own.
            refuse(
                "a companion's operations are a Turn of their own: every roll of "
                "the Turn names the same actor, or is a GameMaster creature's "
                "or a companion's answer to its move"
            )
        read: dict[UUID, TurnCharacter] = {}
        for kind, subject_id in sorted(named, key=lambda n: (n[0], str(n[1]))):
            if kind != "character" or self._subject_loader is None:
                refuse(NOT_A_COMPANION)
            try:
                loaded = self._subject_loader(
                    story_id, SubjectRef(kind="character", subject_id=subject_id)
                )
            except Exception:  # noqa: BLE001 - any id not read refuses alike
                refuse(NOT_A_COMPANION)
            if (
                not isinstance(loaded, TurnCharacter)
                or loaded.zero_hit_point_treatment is None
            ):
                refuse(NOT_A_COMPANION)
            read[subject_id] = loaded
        (_, first_id), *_ = sorted(acting or named, key=lambda n: str(n[1]))
        found = read[first_id]
        for p in proposals:
            if p.actor is None:
                continue  # a GameMaster creature's, checked as ever
            own = read[p.actor.subject_id]
            if p.operation not in COMPANION_OPERATIONS:
                refuse(
                    f"{p.check_label!r}: a classed companion cannot take "
                    f"{p.operation} yet; the whole Turn is refused before any die",
                    RefusalKind.UNSUPPORTED_CAPABILITY,
                )
            if p.operation in _EDGE_OPERATIONS and (
                p.subject is None or p.subject.subject_id != own.subject_id
            ):
                # A-46: a companion's Turn marks only its own turn's edges.
                refuse(f"{p.check_label!r} marks a turn that is not the companion's")
            moving = p.creature_move
            if moving is not None and (
                moving.mover.kind != "character"
                or moving.mover.subject_id != own.subject_id
            ):
                refuse(f"{p.check_label!r}: a companion moves only itself")
            if p.operation == Operation.REST.value and (
                p.subject is None or p.subject.subject_id != own.subject_id
            ):
                refuse(
                    f"{p.check_label!r}: a companion's rest step names it as its "
                    "subject"
                )
        if not sequences:
            refuse(
                "a companion's choices are asked of the GameMaster through an "
                "action-resolution sequence, and none can be persisted here",
                RefusalKind.UNSUPPORTED_CAPABILITY,
            )
        if fell or triggers:
            refuse("a companion acts in a Turn without the Sojourner's move")
        if (
            output.heroic_inspiration_award is not None
            or output.specialty_recall is not None
        ):
            refuse("that is the Sojourner's character's, not in a companion's Turn")
        return found

    @staticmethod
    def _ask_reaction(
        request: ProviderCallRequest,
        provider: ProviderAdapter,
        need: GameMasterDecisionRequired,
        usage: AdjudicationPassResult,
    ) -> tuple[str, AdjudicationPassResult]:
        """The GameMaster's answer to one post-roll Reaction question (#231
        M1, 15b-44), asked on the pass's own request with one more block (the
        stable prefix reused, as the sunlight clarification is) and summed
        into the pass's usage. A provider failure or refusal, a missing tool
        block or an answer code cannot take is the pass's typed failure:
        nothing is defaulted, so no trigger is silently lost."""
        snapshot = need.decision[0]
        facts = need.question
        if facts is None:
            raise PreflightGapError("a GameMaster's question carries no facts")
        if facts.get("kind") == CHOICE:
            return RpgAdjudicationPassService._ask_choice(
                request, provider, snapshot, facts, usage
            )
        asked = ReactionQuestion.model_validate({"question": 0, **facts})
        clarification = request.model_copy(
            update={
                "rendered_blocks": [
                    *request.rendered_blocks,
                    RenderedBlock(text=reaction_question_block([asked])),
                ],
                "tool_definitions": [_REACTION_TOOL_DEF],
                "forced_tool_name": DECIDE_REACTION_TOOL_NAME,
                "max_output_tokens": ADJUDICATION_CLARIFICATION_MAX_TOKENS,
            }
        )
        try:
            result = provider.call(clarification)
        except ProviderRefusalError:
            raise
        except Exception as exc:
            raise AdjudicationPassError(
                f"Adjudication provider call failed: {exc}"
            ) from exc
        _refuse_cut_off(result)
        usage = _summed(usage, result)
        part = next(
            (
                p
                for p in result.content_parts
                if isinstance(p, ProviderToolCallPart)
                and p.tool_name == DECIDE_REACTION_TOOL_NAME
            ),
            None,
        )
        if part is None:
            raise AdjudicationPassError("Reaction decision missing tool-use block")
        try:
            [answer] = parse_reaction_decisions(part.tool_input, [asked]).values()
        except ValueError as exc:
            raise AdjudicationPassError(
                f"Reaction decision failed schema validation: {exc}"
            ) from exc
        if usage.provider is None:
            usage = usage.model_copy(
                update={
                    "provider": result.provider_name,
                    "model_identifier": result.model_identifier,
                    "model_tier": result.model_tier.value,
                }
            )
        offered = [o.option_id for o in snapshot.options]
        wanted = {
            "take": next((o for o in offered if o.startswith("take:")), None),
            "decline": reaction_choices.DECLINE,
            "inapplicable": INAPPLICABLE,
        }[answer.decision]
        if wanted not in offered:
            raise AdjudicationPassError(
                f"Reaction decision {answer.decision!r} is not an answer this "
                "question offered"
            )
        return str(wanted), usage

    def ask_reaction(
        self,
        built_context: AssembledContext,
        story_id: UUID,
        sheet: TurnCharacter,
        provider: ProviderAdapter,
        snapshot: MechanicalDecisionSnapshot,
        question: dict[str, Any],
    ) -> tuple[str, AdjudicationPassResult]:
        """The GameMaster's answer to a Reaction question a sequence reached
        after the Sojourner's input (#231 M1, ADR-015b 15b-44 as amended),
        asked by the delivery Turn: the adjudication request rendered from
        that Turn's stable prefix and the scene's identities, one block more,
        and the forced tool. Returns the chosen option and the call's usage,
        settled with the Turn. Failures are typed as :meth:`_ask_reaction`'s;
        nothing is committed here."""
        scene = (
            self._scene_loader(story_id, sheet)
            if self._scene_loader is not None
            else None
        )
        request = self._render(built_context, scene)
        need = GameMasterDecisionRequired(decision=(snapshot, 0, 0))
        need.question = question
        return self._ask_reaction(
            request,
            provider,
            need,
            AdjudicationPassResult(proposals=(), writer_views=()),
        )

    def _interrupted(
        self,
        usage: AdjudicationPassResult,
        prepared: PreparedTurn,
        session_state: RpgSessionState,
        dice_service: DiceService,
        mover: SubjectReference,
        sequences: bool,
        ends: frozenset[str] = frozenset(),
        barring: frozenset[str] = frozenset(),
        aloft: frozenset[str] = frozenset(),
    ) -> AdjudicationPassResult:
        """A Turn whose move triggered Opportunity Attacks, or a creature's
        readied attack (issue #211 M2c). *aloft*: the triggers whose
        interruption point the mover's flight reaches aloft (#231 M2).

        Its Reaction decisions resolve in trigger order with creature dice.
        Two things can pause it for the Sojourner (issue #211 M2b2): an
        attack whose hit asks the mover for a saving throw the Sojourner
        rolls, and "keep going?" after an attack changed the mover while
        they can still move (ADR-015b 15b-45). The pause starts a sequence
        like any other, and the result names the trigger it paused at
        (``stopped_by``): the move goes as far as that interruption point
        with this Turn, and the rest waits for the sequence. That Turn is a
        delivery checkpoint (ADR-015b 15b-50): what resolved before the pause
        is its result, narrated, applied and audited with it."""
        records: list[ResolvedAdjudicationRecord] = []
        dice: DiceService = dice_service
        if sequences:
            dice = SequenceDice(
                backend=dice_service,
                sequence_id=uuid4(),
                actor=("character", str(prepared.sheet.subject_id)),
                player_rolls=(session_state.dice_handling is DiceHandling.PLAYER_ROLLS),
            )
        read = {
            "subjects": tuple(prepared.subjects.values()),
            "coordination": prepared.coordination,
            "discovery": prepared.discovery,
        }
        try:
            views = self.resolve_turn(
                prepared,
                session_state.gm_cheating,
                dice,
                records,
                ends=ends,
                barring=barring,
                aloft=aloft,
            )
        except PlayerInputRequired as pause:
            assert isinstance(dice, SequenceDice)  # only a sequence pauses
            dice.unclaimed(paused=True)
            op = (
                pause.roll.operation_index
                if isinstance(pause.roll, RollInstructionSnapshot)
                else int(pause.decision[1]) if pause.decision is not None else -1
            )
            if not 0 <= op < len(prepared.proposals):
                raise PreflightGapError(
                    "an interrupted move paused outside its operations"
                ) from pause
            at = prepared.proposals[op].reaction_to
            if at is None:
                raise PreflightGapError(
                    "an interrupted move paused at an operation that is not an "
                    "Opportunity Attack"
                ) from pause
            start = SequenceStart(
                sequence_id=dice.sequence_id,
                proposals=tuple(prepared.proposals),
                reads=prepared.reads(),
                gm_cheating=session_state.gm_cheating,
                player_rolls=dice.player_rolls,
                records=tuple(records),
                steps=tuple(dice.new_steps),
                pause=pause,
            )
            # ADR-015b 15b-50: the announce Turn is a delivery checkpoint.
            # The operations resolved before the pause (the attack that hit,
            # the Reactions taken) are narrated, applied and audited with it;
            # the sequence holds only what comes after.
            return usage.model_copy(
                update={
                    **read,
                    "proposals": tuple(records),
                    "writer_views": (
                        *(
                            self._adapter.to_writer_view(r, prepared.sheet.subject_id)
                            for r in records
                        ),
                        start.announcement(),
                    ),
                    "sequence": start,
                    "stopped_by": at,
                }
            )
        if isinstance(dice, SequenceDice):
            dice.unclaimed()
        return usage.model_copy(
            update={
                **read,
                "proposals": tuple(records),
                "writer_views": tuple(views),
                "stopped_by": reactions.stopped_by(records, mover, ends=ends),
            }
        )

    def prepare_turn(
        self,
        story_id: UUID,
        sheet: TurnCharacter,
        proposals: list[RollProposal],
        *,
        decisions: bool = True,
        delivered: int = 0,
        creature_moves: CreatureMovePlanner | None = None,
        ready_check: ReadyChecker | None = None,
        charge_read: ChargeReader | None = None,
        interrupted: bool = False,
        placement: aura_reach.Placement | None = None,
        hero_move: MoveOutcome | None = None,
    ) -> PreparedTurn:
        """Read every subject the proposals name and check every proposal
        before any die is rolled (CRD Issues 2b, 15c). Dice-free and
        deterministic for the same stored state, so an action-resolution
        sequence repeats it to verify its reads (CRD Issue 15b).

        *decisions*: the Sojourner's result-triggered decisions can be
        offered (an action-resolution sequence can persist them). The
        knockout is then theirs, never preselected, and a melee hit may leave
        its target Unconscious whatever was selected.

        *delivered*: the first operations a delivery checkpoint already
        applied (ADR-015b 15b-50). Their effects, uses, Reactions and
        expenditure are in the state read, so they are not checked or spent
        again; their subjects are still read, so the sequence rests on the
        same reads.

        *creature_moves* plans each ``creature_move`` (issue #211 M2b3c1);
        a sequence pauses such a Turn only after its last move, which the
        announce Turn delivers, so no move is ever left to plan on resume.

        *ready_check* checks each ``ready``'s squares and door on the scene's
        map (M2c). *charge_read* reads a charge on it (M2c3): the turn's
        proposals come back with each charge it read settled.

        *interrupted*: the Turn's move triggers Opportunity Attacks (#211
        M2b), so no GameMaster's post-roll Reaction is bound (guard 7).

        *placement*: the scene's map as the Turn's move left it (#231 M1,
        :mod:`.aura_reach`), against which ``auras_in_range`` and
        ``reaction_coverage`` are checked; it only refuses a contradiction.
        ``None`` (no scene, an interrupted move, a resumed sequence) reads
        none, and the stated facts stand as before."""
        subjects = self._load_subjects(story_id, sheet, proposals)
        coordination = self._load_coordination(story_id, proposals)
        discovery = None
        scans = (
            any(p.operation in _EDGE_OPERATIONS for p in proposals)
            or any(
                self._aura_savers(p, *_resolver_of(p, sheet, subjects))
                for p in proposals
            )
            # #231 M1: :meth:`_burst` scans the story for every roller; a
            # sphinx's absence is as material as an aura holder's.
            or (
                self._template_loader is not None
                and any(burst.may_roll(p) for p in proposals)
            )
        )
        if scans and self._discovery_reader is not None:
            # Taken before the scans: a change after it fails the commit.
            discovery = (story_id, self._discovery_reader(story_id))
        self._load_bounded(story_id, sheet, proposals, subjects)
        self._load_blessing_holders(story_id, sheet, proposals, subjects)
        self._load_shared_holders(story_id, proposals, subjects)
        self._load_limb_holders(story_id, proposals, subjects)
        self._load_sharers(story_id, sheet, proposals, subjects, coordination)
        standing = coordination.document.encounter if coordination else None
        # CRD Issue 15d: no roll reads the encounter's sunlight finding
        # unasked. Each operation carries the GameMaster's determination for
        # where and when its roll is made; these are the findings an
        # ``established`` call may name at each.
        recorded = encounters.recorded_before(
            proposals,
            None if standing is None else [f.subject for f in standing.sunlight],
            _enters_lit(subjects),
        )
        # Contract G1: every actor-turn edge is a legal transition, checked in
        # order before any die is rolled.
        openers = self._multiattacks(proposals, subjects)
        if coordination is None and any(
            _coordinated(p)
            or _uses(
                TurnCoordination(),
                p,
                *_resolver_of(p, sheet, subjects),
                i,
                openers,
            )
            for i, p in enumerate(proposals)
        ):
            raise AdjudicationRefusal(
                RefusalKind.MISSING_STATE,
                "these operations spend the actor's turn, and no turn "
                "coordination is read",
            )
        moves: dict[int, CreatureMovePlan] = {}
        documents: dict[int, TurnCoordination] = {}
        opening: TurnCoordination | None = None
        if delivered and any(p.operation == _MOVE for p in proposals[delivered:]):
            # A move a checkpoint applied (issue #211 M2b3c2) is in the state
            # read; one still ahead would need planning again.
            raise PreflightGapError("a creature's move was held by a sequence")
        if coordination is not None:
            charged: dict[int, RollProposal] = {}
            # #231 M2 martial: the hero's own move commits after adjudication,
            # so its feet are not yet in the document Steady Aim reads.
            from afterworlds.pipeline.rpg import riders

            riders.refuse_aim_after_move(proposals[delivered:], hero_move)
            paid = _move_paid(coordination.document, sheet, hero_move)
            opening = None if paid is coordination.document else paid
            _ledger(
                paid,
                proposals,
                sheet,
                subjects,
                openers,
                delivered,
                creature_moves,
                moves,
                ready_check,
                charge_read,
                charged,
                documents,
            )
            proposals = [charged.get(i, p) for i, p in enumerate(proposals)]
        _offered(proposals, moves, sheet, delivered, decisions)
        _companion_answers(proposals, moves, delivered)
        # CRD Issue 15d (#231): the Sojourner's Retaliation after each
        # creature operation that can damage them from within 5 feet.
        retaliation.check_turn(
            proposals, sheet, subjects, documents, delivered, decisions
        )
        _trampled(
            proposals, moves, delivered, subjects, mapped=creature_moves is not None
        )
        ahead = proposals[delivered:]
        self._limited_uses(ahead, subjects)
        _ammunition_supply(ahead, sheet, subjects)
        _species_once(proposals)
        if ahead:
            # CRD Issue 15d: post-roll rerolls, their overrides and shapes
            # refused before any die; without a sequence none can be asked.
            rerolls.preflight(sheet, subjects, sequences=decisions)
        # #231 M2 P1-04: the hero's own save or escape check is asked.
        grapple_ops.check_asks(ahead, sheet, subjects, decisions, _resolver_of)
        if decisions:
            _decisions_offered(proposals)
        # #231 M1: the map each operation's stated range is checked on.
        placed = self._placements(placement, ahead, moves, delivered)
        # #231 M2 everyday: an attack's or Hide's unstated distance, measured.
        from afterworlds.pipeline.rpg import vision as _seen

        proposals = [
            *proposals[:delivered],
            *(
                _seen.with_map_distance(p, sheet, subjects.values(), placed[i])
                for i, p in enumerate(ahead)
            ),
        ]
        ahead = proposals[delivered:]
        # #231 M1, WS-D: a combatant's start-of-turn aura or Aura of Authority.
        covering = self._roster_holds(
            story_id, sheet, proposals, subjects, standing, delivered, placed
        )
        # #231 M1: a Sphinx of Wonder's Burst of Ingenuity (:mod:`.burst`):
        # held, or answered after the die (:mod:`.reaction_choices`).
        answering: dict[int, tuple[reaction_choices.Answering, ...]] = {}
        bursting = self._burst(
            story_id,
            sheet,
            proposals,
            subjects,
            delivered,
            coordination.document if coordination is not None else None,
            documents,
            decisions,
            answering,
            placed,
        )
        aura_holders = self._auras(
            story_id,
            sheet,
            proposals,
            subjects,
            delivered,
            frozenset(
                str(s.subject_id)
                for s in subjects.values()
                # A sphinx first: it is not read for roster holds, so a
                # house-ruled one bears only where Burst says (#231 M1).
                if burst.holds(s) or prose_holds.roster_holder(s)
            ),
        )
        # One subject's hand facts agree across the turn's operations: none
        # changes grip, so a difference is a contradiction.
        hands = {
            p.weapon_attack.hands
            for p in proposals
            if p.weapon_attack is not None and p.weapon_attack.hands is not None
        }
        if len(hands) > 1:
            raise AdjudicationRefusal(
                RefusalKind.INVALID_SELECTION,
                "the attacker's hand facts differ between operations of this turn",
            )

        # CRD Issue 2b: check every proposal before any has an effect, so a
        # later unsupported check cannot follow an earlier roll. CRD Issue
        # 15c: each is checked with every condition the turn's earlier
        # operations could apply already present (``with_possible``; ids in
        # ``subject.speculative``). Not every refusal grows with a subject's
        # conditions: a projected Incapacitated (or kin) on a Reaction's
        # holder would silence a hold the dice may never lift. So a Reaction
        # hold ignores projected instances and only a recorded condition
        # rules the Reaction out (#231 M1: .hit_reactions, .split, and
        # Protective Magic, .prose_holds.refuse_hit_reaction; _burst judges
        # unprojected subjects before this loop); other Reaction reads are
        # not audited for this.
        possible: dict[tuple[str, str], set[ConditionKind]] = {}
        # Conditions only an offered Retaliation could apply, by subject.
        offer_only: dict[tuple[str, str], set[ConditionKind]] = {}
        actor_key = ("character", str(sheet.subject_id))
        moved: set[tuple[str, str]] = set()
        changed: set[tuple[str, str]] = set()
        # Orcs above 0 Hit Points an earlier operation can damage.
        damaged: set[tuple[str, str]] = set()
        # Their summed preflight damage bounds (None: a bound not known).
        orc_spent: dict[tuple[str, str], int | None] = {}
        # Likewise each Split holder's, by subject id (:func:`.split.judging`).
        split_spent: dict[str, int | None] = {}
        # Subjects an earlier operation can damage or grapple (prose holds).
        touched: set[tuple[str, str]] = set()
        # Subjects an earlier operation could change in a way a move's price
        # reads: `changed`, less a turn the mover opens without a death save
        # (issue #211 M2b3c1), which leaves it as the Turn read it.
        reprice: set[tuple[str, str]] = set()
        # #231 M2 S6: subjects changed by anything but a companion's answer to
        # a move; the answered leg lapses unless the move goes on unchanged.
        unanswered: set[tuple[str, str]] = set()
        ahead_sheet, ahead_subjects = sheet, subjects
        offered: dict[str, set[tuple[str, str]]] = {}
        for offset, proposal in enumerate(ahead):
            group = _offer_group(proposal, offered, moved)
            # #231 M2: a stated source sight the scene's map contradicts.
            condition_qualifiers.check_map(
                placed[offset], proposal.source_sight, [sheet, *subjects.values()]
            )
            # #231 M2: a named Sneak Attack ally the map places too far.
            attacks.check_sneak_map(
                proposal, [sheet, *subjects.values()], placed[offset]
            )
            # #231 M2 martial: a Horde Breaker creature the map places beyond
            # 5 feet of the turn's recorded original target.
            from afterworlds.pipeline.rpg import riders as _riders

            _riders.check_horde_map(
                proposal,
                documents.get(delivered + offset),
                [sheet, *subjects.values()],
                placed[offset],
            )
            # #231 M2 D4: a healing recipient the map places beyond reach.
            from afterworlds.pipeline.rpg import recovery as _recovery

            _recovery.check_map(proposal, sheet, subjects.values(), placed[offset])
            # #231 M2: a redirect creature the map places beyond its range.
            from afterworlds.pipeline.rpg import hit_defense as _hit_defense

            _hit_defense.check_map(
                proposal, (sheet, *subjects.values()), placed[offset]
            )
            # #231 M2 everyday: a Help enemy the map places beyond 5 feet.
            from afterworlds.pipeline.rpg import everyday as _everyday

            _everyday.check_map(proposal, sheet, subjects.values(), placed[offset])
            # #231 M2 everyday: a Hide's stated cover a clear line contradicts.
            from afterworlds.pipeline.rpg import hide as _hide

            _hide.check_map(proposal, sheet, subjects.values(), placed[offset])
            # #231 M2 everyday: an attack after this Turn's hide states sight.
            _hide.same_turn(proposal, ahead[:offset], sheet, subjects.values())
            # #231 M2 everyday: an attack's stated distance the map contradicts.
            from afterworlds.pipeline.rpg import vision as _vision

            _vision.check_map(proposal, sheet, subjects.values(), placed[offset])
            # #231 M2 Paladin: a Divine Sense range the map contradicts.
            from afterworlds.pipeline.rpg import channel_divinity as _divinity

            _divinity.check_map(proposal, sheet, subjects.values(), placed[offset])
            # #231 M2 martial: a Poison's end of turn needs a later Turn.
            _riders.poison_then_edge(proposal, proposals[: delivered + offset])
            # Whether a subject is dying, knocked out or has a recovery
            # instance is not monotone like conditions: an earlier operation
            # of this turn can falsify it after its dice. Such an operation
            # needs a later turn.
            unsettled = changed & self._adapter.lifecycle_reads(proposal)
            if unsettled:
                kind, subject_id = sorted(unsettled)[0]
                raise AdjudicationRefusal(
                    RefusalKind.INVALID_SELECTION,
                    f"{proposal.check_label!r} turns on {kind} {subject_id}'s "
                    "zero-HP state, which an earlier operation of this turn can "
                    "change; it needs a later turn",
                )
            # Its preflight judged the drop to 0 on the Turn's Hit Points: a
            # later one is judged on what the earlier ones' bounds can leave
            # (#231 M1), and refused only when they could already drop it.
            # #231 M2 G1: read as the preflight below reads it, so a companion
            # no GameMaster can be asked for (an interrupted move) is summed.
            with deciding(decisions and not interrupted):
                orcs = self._adapter.relentless_targets(
                    proposal, *_resolver_of(proposal, sheet, subjects)
                )
            lowered: list[tuple[tuple[str, str], str, int]] = []
            for key in sorted(orcs & damaged):
                hp = (
                    sheet if key == actor_key else subjects[key]
                ).stored.state.hit_points
                assert hp is not None  # noqa: S101 - relentless_targets read it
                spent = orc_spent.get(key)
                # Temporary Hit Points absorb the earlier bounds first.
                temporary = hp.temporary or 0
                if spent is None or spent - temporary >= hp.current:
                    raise AdjudicationRefusal(
                        RefusalKind.INVALID_SELECTION,
                        f"{proposal.check_label!r} damages {key[0]} {key[1]}, whose "
                        f"{RELENTLESS_ENDURANCE} turns on Hit Points an earlier "
                        "operation of this turn can lower; it needs a later turn",
                    )
                if temporary:
                    lowered.append((key, "temporary_hp", max(0, temporary - spent)))
                lowered.append(
                    (key, "current_hp", hp.current - max(0, spent - temporary))
                )
            damaged |= orcs
            # Likewise a held prose trait (#231 M1, WS-D, prose_holds).
            held = touched & self._adapter.prose_held_targets(
                proposal, *_resolver_of(proposal, sheet, subjects)
            )
            # And a drop Dark One's Blessing turns on (#231 M1, C24, fiend).
            blessed = touched & fiend.judged_on_hit_points(
                proposal, *_resolver_of(proposal, sheet, subjects)
            )
            if blessed:
                kind, subject_id = sorted(blessed)[0]
                raise AdjudicationRefusal(
                    RefusalKind.INVALID_SELECTION,
                    f"{proposal.check_label!r} can drop {kind} {subject_id}, whose "
                    f"drop to 0 {fiend.DARK_ONES_BLESSING} turns on was judged on Hit "
                    "Points an earlier operation of this turn can lower; state "
                    "target_is_enemy on the attacker's own attack, or "
                    "enemies_within_10_feet on another's damage, or use a later turn",
                )
            touched |= self._adapter.prose_touched(proposal)
            if held:
                kind, subject_id = sorted(held)[0]
                raise AdjudicationRefusal(
                    RefusalKind.INVALID_SELECTION,
                    f"{proposal.check_label!r} reaches {kind} {subject_id}, whose "
                    "held trait was judged on Hit Points or a grapple an earlier "
                    "operation of this turn can change; it needs a later turn",
                )
            if proposal.creature_move is not None:
                mover = proposal.creature_move.mover
                mover_key: tuple[str, str] = (mover.kind, str(mover.subject_id))
                if mover_key in moved or (
                    mover_key in unanswered
                    and (mover_key in reprice or mover_key in possible)
                ):
                    # Its plan priced it as the Turn read it.
                    raise AdjudicationRefusal(
                        RefusalKind.INVALID_SELECTION,
                        f"{proposal.check_label!r} moves {mover.kind} "
                        f"{mover.subject_id}, which an earlier operation of this "
                        "turn can change; its move needs a later turn",
                    )
            changes = self._adapter.lifecycle_changes(proposal)
            saving = self._aura_savers(
                proposal, *_resolver_of(proposal, sheet, subjects), changed
            )
            changed |= changes
            repriced = changes - self._adapter.plain_opening(
                proposal, *_resolver_of(proposal, sheet, subjects)
            )
            reprice |= repriced
            answer = reactions.is_gm_answer(proposal)
            if not answer:
                unanswered |= repriced
            spatial = self._adapter.spatial_subjects(
                proposal, _resolver_of(proposal, sheet, subjects)[0]
            )
            if saving:
                # "Out of range" of each aura holder is consumed too.
                spatial |= aura_holders
            spatial |= covering.get(offset, set())
            spatial |= bursting.get(offset, set())
            if _damaging(proposal):
                # Bound's 60 feet, stated in its auras_in_range (#231 M1).
                spatial |= prose_holds.shared_in_range(subjects.values())
                here = placed[offset]
                hurt = self._adapter.prose_touched(proposal)
                seen = {actor_key: sheet, **subjects}
                # An unread creature is unmeasured: then nothing is judged.
                if here is not None and hurt <= set(seen):
                    selected = (
                        proposal.weapon_attack
                        or proposal.creature_attack
                        or proposal.creature_save_effect
                    )
                    aura_reach.check_bound(
                        subjects.values(),
                        [seen[k] for k in sorted(hurt)],
                        (selected or proposal).auras_in_range,
                        here,
                    )
            effect = proposal.creature_save_effect
            if effect is not None and effect.follows_move:
                # A committed move's own effect (issue #211): code found its
                # targets on the route walked, which ends where it stopped,
                # a Ready's interruption point included, so where its source
                # and targets stand is no fact the GameMaster stated.
                spatial = spatial - {
                    (r.kind, str(r.subject_id))
                    for r in (effect.source, *effect.targets)
                }
            if (
                reactions.is_offer(proposal)
                and not retaliation.is_offer(proposal)
                and proposal.weapon_attack is not None
            ):
                # The Sojourner's Opportunity Attack on the move just before
                # it: code checked its distance at the interruption point.
                target = proposal.weapon_attack.target
                spatial = spatial - {(target.kind, str(target.subject_id))}
            rollers, needing = self._adapter.sunlight_rollers(
                proposal, *_resolver_of(proposal, sheet, subjects)
            )
            encounters.check_roll(
                proposal.sunlight, rollers, needing, recorded[delivered + offset]
            )
            exposure: dict[tuple[str, str], bool] = {
                (ref.kind, str(ref.subject_id)): call.exposure != "none"
                for call in proposal.sunlight
                for ref in call.subjects
            }
            # Where a creature stands is what its sunlight call was made on.
            spatial |= exposure.keys()
            stale = moved & spatial
            if stale:
                raise AdjudicationRefusal(
                    RefusalKind.INVALID_SELECTION,
                    f"{proposal.check_label!r} states spatial facts about "
                    f"{sorted(stale)[0][0]} {sorted(stale)[0][1]}, which an earlier "
                    "operation of this turn can move; they need a later turn",
                )
            (moved if group is None else offered[group]).update(
                self._adapter.moved_subjects(proposal)
            )
            plan = moves.get(delivered + offset)
            if plan is not None and plan.outcome.status != "completed":
                # It ran into a party member it didn't know of (issue #211
                # M2b3c1) and stands short of where the GameMaster meant it
                # to: what later operations state about where it is was
                # judged on the planned route, so they need a later Turn.
                moved.add(("creature", str(plan.mover.subject_id)))
            shown = {key: set(kinds) for key, kinds in possible.items()}
            if retaliation.is_offer(proposal) and actor_key in shown:
                # Down or unable to react, the offer is not triggered: never a
                # refusal after the creature's dice.
                shown[actor_key] -= retaliation.NO_REACTION
            acting = _acting(proposal)
            if acting is not None and acting in shown:
                # Only a taken Retaliation could leave the creature unable to
                # act; its later operation then lapses (_resolve_one).
                shown[acting] -= offer_only.get(acting, set()) & retaliation.NO_REACTION
            view, view_subjects = with_possible(ahead_sheet, ahead_subjects, shown)
            # Dice-free: whether it is in sunlight changes no refusal, so an
            # ``ambiguous`` or ``established`` call stands in as exposed here.
            view_subjects = encounters.lit(view_subjects, exposure)
            # The aura holders it names cover its savers for it alone (#231 M1).
            view, view_subjects = auras.cover(
                proposal,
                view,
                view_subjects,
                self._aura_asked(proposal, view, view_subjects),
            )
            if proposal.operation == "end_turn":
                # Loathsome Limbs: the holders this end can sever include those
                # the Turn's earlier operations can damage (CRD Issue 15d).
                found = documents.get(delivered + offset)
                active = found.active if found is not None else None
                troll_limbs.check_end(
                    view_subjects.values(), active.instance if active else 0, touched
                )
            if lowered:
                view, view_subjects = advanced(
                    view,
                    view_subjects,
                    tuple(
                        SheetEffect(
                            target=target,
                            operation="set",
                            value_json=json.dumps(left),
                            subject_kind=key[0],  # type: ignore[arg-type]
                            subject_id=key[1],  # type: ignore[arg-type]
                        )
                        for key, target, left in lowered
                    ),
                )
            # #231 M2 (K-04): a companion's roll is checked on its own sheet.
            doer, doer_subjects = _resolver_of(proposal, view, view_subjects)
            try:
                with (
                    orc.judging() as judged,
                    split.judging(dict(split_spent)) as split_judged,
                    # #231 M1: a Reaction asked after the die (Parry) binds
                    # only where it can be asked and answered as it stands;
                    # else it holds here, before any die. A move's interrupted
                    # Turn asks no GameMaster's (guard 7, 15b-44 as amended).
                    # A turn start inside the run renews Reactions there
                    # (resolve_turn: reactions.renew_in_run).
                    deciding(decisions and not interrupted),
                ):
                    self._adapter.require_supported(
                        proposal,
                        doer,
                        doer_subjects,
                        documents.get(delivered + offset),
                    )
                for key in orcs:
                    bound, before = judged.get(key[1]), orc_spent.get(key, 0)
                    orc_spent[key] = (
                        None if bound is None or before is None else before + bound
                    )
                for holder, bound in split_judged.items():
                    before = split_spent.get(holder, 0)
                    split_spent[holder] = (
                        None if bound is None or before is None else before + bound
                    )
            except AdjudicationRefusal:
                raise
            except Exception as exc:
                raise AdjudicationPassError(
                    f"Unsupported proposal {proposal.check_label!r}: {exc}"
                ) from exc
            # An operation's certain effects (a Rage, a turn edge's expiry):
            # later proposals are checked on the state after them, on the
            # turn the ledger found active (CRD Issue 15d, Rage).
            previewed = self._adapter.preview_effects(
                proposal, doer, doer_subjects, documents.get(delivered + offset)
            )
            if doer is not view:
                previewed = tuple(
                    (
                        e
                        if e.subject_id is not None
                        else e.model_copy(
                            update={
                                "subject_kind": "character",
                                "subject_id": doer.subject_id,
                            }
                        )
                    )
                    for e in previewed
                )
            if previewed:
                ahead_sheet, ahead_subjects = advanced(
                    ahead_sheet, ahead_subjects, previewed
                )
            added = {
                key: set(kinds)
                for key, kinds in self._adapter.possible_conditions(
                    proposal, doer, doer_subjects
                ).items()
            }
            sel = proposal.weapon_attack
            if decisions and sel is not None and _melee(sel):
                # The knockout decision may leave the target Unconscious.
                key = (sel.target.kind, str(sel.target.subject_id))
                added.setdefault(key, set()).add(ConditionKind.UNCONSCIOUS)
            for who, kinds in added.items():
                if retaliation.is_offer(proposal):
                    offer_only.setdefault(who, set()).update(
                        kinds - possible.get(who, set())
                    )
                elif who in offer_only:
                    offer_only[who] -= kinds
                possible.setdefault(who, set()).update(kinds)
                if not answer:
                    unanswered.add(who)
        return PreparedTurn(
            proposals=proposals,
            sheet=sheet,
            subjects=subjects,
            coordination=coordination,
            discovery=discovery,
            openers=openers,
            moves=moves,
            answering=answering,
            opening=opening,
        )

    def resolve_turn(
        self,
        prepared: PreparedTurn,
        gm_cheating: bool,
        dice_service: DiceService,
        records: list[ResolvedAdjudicationRecord],
        *,
        delivered: int = 0,
        unreached: frozenset[str] = frozenset(),
        ends: frozenset[str] = frozenset(),
        barring: frozenset[str] = frozenset(),
        unpushable: Mapping[int, str] | None = None,
        aloft: frozenset[str] = frozenset(),
        shared: shared_space.Scene | None = None,
    ) -> list[WriterAdjudicationView]:
        """Resolve the prepared operations in order; return their Writer
        views. *shared*: the Turn's map (first run), on which each
        ``end_turn`` judges ending a turn in another creature's space
        (:mod:`.shared_space`). A replay passes the map it reads
        (``Scene.resumed``) and judges there each end no move came before;
        the delivery judges the rest where the rest of its move is planned.
        *unpushable*: the Retaliation ways whose push couldn't be made
        as the Turn paused (``SequenceStart.unpushable``); one chosen is
        refused before its die. *records* holds what is already resolved:
        those operations are folded from their records, never resolved
        again, and every newly resolved one is appended. A sequence pause
        (:class:`~.models.PlayerInputRequired`) passes through, leaving
        *records* as resolved so far.

        The first *delivered* were applied by a delivery checkpoint (ADR-015b
        15b-50): the state *prepared* read already holds their effects,
        edges and Reactions, so they are not folded again. Their "keep
        going?" answer is replayed if one was given.

        *unreached* are the Opportunity Attack triggers a paused move cannot
        reach from where it stands (issue #211 M2b3): their operations lapse
        before any die, as a later trigger past a stop does. *ends* are the
        triggers on the move's last square (a creature's Ready there, M2c):
        nothing is left to keep going along, so a hit there asks nothing
        (ADR-015b 15b-45). *barring* are a creature's readied doors that
        stand across the rest of the route (M2c): shut, the door changes the
        move as a hit would, and the record says so. *aloft* are the triggers
        the mover's flight meets aloft (#231 M2): a hit there that leaves it
        unable to stay up (:func:`.spatial_turn.grounds`) drops it, and the
        rest of the flight lapses, so the move ends there with its fall and
        asks nothing (15b-45: no route left)."""
        proposals, sheet = prepared.proposals, prepared.sheet
        subjects, openers = prepared.subjects, prepared.openers
        coordination = prepared.coordination
        done = len(records)
        if delivered > done:
            raise PreflightGapError("a checkpoint delivered operations not resolved")
        answered = getattr(type(dice_service), "answered", None)
        views: list[WriterAdjudicationView] = []
        # Each operation reads the state the turn's earlier operations left
        # (CRD Issue 15c): two hits on one target compound. The snapshots the
        # turn read stay in the result, unadvanced: the orchestrator rechecks
        # their revisions and applies every effect to them in order.
        current, current_subjects = sheet, dict(subjects)
        document = coordination.document if coordination is not None else None
        if prepared.opening is not None:
            document = prepared.opening
        begun = False
        method = getattr(type(dice_service), "operation", None)
        operation = None if method is None else lambda i, h: method(dice_service, i, h)
        # Issue #211 M2b2: the operations after which the Sojourner chose to
        # keep moving, asked live so a sequence replays its answers.
        triggered = _triggered(proposals)
        mover = SubjectReference(kind="character", subject_id=sheet.subject_id)
        kept: set[int] = set()
        # #231 M2 (A-44): movers a companion's Opportunity Attack stopped.
        halted: dict[str, bool] = {}
        if delivered and document is not None:
            # #231 M1: a checkpoint's turn start is in the state read.
            reactions.renew_in_run(dice_service, document, current_subjects)
        for index, proposal in enumerate(proposals):
            if index < delivered:
                record = records[index]
                views.append(self._adapter.to_writer_view(record, sheet.subject_id))
                begun = begun or (
                    record.turn_edge is not None and record.turn_edge.kind == "begin"
                )
                if (
                    triggered
                    and answered is not None
                    and answered(dice_service, index, reactions.KEEP_GOING_SOURCE)
                    and _keep_going(dice_service, proposal, index, current, operation)
                ):
                    kept.add(index)
                continue
            if index < done:
                record = records[index]
            elif index in prepared.moves and (
                halted.get(str(prepared.moves[index].mover.subject_id))
                or _halts(records, proposals, index)
            ):
                # #231 M2 (A-44): a companion's Opportunity Attack stopped the
                # mover at the edge of its reach (15b-45): the rest of its move
                # never comes, its token stays, and nothing of it is spent.
                plan = prepared.moves[index]
                halted[str(plan.mover.subject_id)] = True
                seen = RollVisibility.SHOWN if plan.seen_from else RollVisibility.HIDDEN
                record = self._adapter.not_triggered(
                    proposal.model_copy(update={"visibility": seen}),
                    gm_cheating,
                    "lapsed",
                )
                records.append(record)
            elif index in prepared.moves:
                plan = prepared.moves[index]
                assert proposal.creature_move is not None
                record = self._adapter.move_record(
                    proposal,
                    current_subjects,
                    _move_ref(plan, proposal.creature_move.aware_of),
                    gm_cheating,
                    seen=plan.seen_from or plan.seen_to,
                )
                if document is not None:
                    spent = _uses(document, proposal, current, subjects, index, openers)
                    record = record.model_copy(
                        update={"turn_uses": tuple(_use_refs(spent))}
                    )
                    if any(u.key == economy.STEPPED for u in spent):
                        # #231 M2 party lane: a companion's paid Step of the
                        # Wind writes its Focus Point with the move, read from
                        # the Turn's advanced sheet (other spends compose).
                        stepper = current_subjects.get(
                            ("character", str(proposal.creature_move.mover.subject_id))
                        )
                        assert isinstance(stepper, TurnCharacter)  # noqa: S101
                        record = record.model_copy(
                            update={
                                "sheet_effects": (
                                    *record.sheet_effects,
                                    economy.step_for_focus(stepper),
                                )
                            }
                        )
                entry = proposal.creature_move.entry
                moving = current_subjects.get(
                    ("creature", str(proposal.creature_move.mover.subject_id))
                )
                if entry is not None and isinstance(moving, TurnCreature):
                    # Committed movement spends a use of its entry (M2c3).
                    used = creature_effects.spend(
                        moving, entry, creature_effects.usable(moving, entry)
                    )
                    record = record.model_copy(
                        update={"sheet_effects": (*record.sheet_effects, *used)}
                    )
                records.append(record)
            elif retaliation.is_offer(proposal):
                record = self._retaliate(
                    proposal,
                    index,
                    proposals,
                    records,
                    current,
                    current_subjects,
                    document,
                    gm_cheating,
                    dice_service,
                    operation,
                    (unpushable or {}).get(index),
                )
                records.append(record)
            elif reactions.is_offer(proposal) and (
                (at := _move_index(proposals, index)) in prepared.moves
                and halted.get(str(prepared.moves[at].mover.subject_id))
                and records[at].creature_move is None
            ):
                # #231 M2 (K-06): a companion's hit at the same exit stopped the
                # mover, so its leg lapsed: the Sojourner is never asked.
                record = self._adapter.not_triggered(proposal, gm_cheating, "lapsed")
                records.append(record)
            elif reactions.is_offer(proposal):
                moved_at = _move_index(proposals, index)
                before = proposals[moved_at].creature_move if moved_at >= 0 else None
                record = self._offer(
                    proposal,
                    None if before is None else before.after_hit,
                    index,
                    records,
                    current,
                    current_subjects,
                    document,
                    gm_cheating,
                    dice_service,
                    operation,
                    moved_at=moved_at,
                )
                records.append(record)
            else:
                # #231 M2 (K-04): a companion's roll resolves on its own sheet,
                # first run and resume alike; the hero is then a subject.
                acting, around = _resolver_of(proposal, current, current_subjects)
                record, skipped = self._resolve_one(
                    proposal,
                    index,
                    records,
                    acting,
                    around,
                    document,
                    gm_cheating,
                    dice_service,
                    operation,
                    frozenset(kept),
                    unreached,
                    ends,
                    prepared.answering.get(index, ()),
                )
                record = _addressed(record, acting, current)
                if proposal.bystander_sizes:
                    # #231 M2 (15b-56): the sizes determined for this end,
                    # remembered with the Turn that resolves it, or the one
                    # where it lapses (a hit that stopped the move): once
                    # established, a size is never asked again.
                    record = record.model_copy(
                        update={"bystander_sizes": proposal.bystander_sizes}
                    )
                if (
                    shared is not None
                    and not skipped
                    and shared_space.ends_turn(record)
                    and shared.judges(records)
                ):
                    # #231 M2 (C31): after the edge's expiry and repeat saves,
                    # on the map the operations before it leave.
                    record = shared_space.settle(
                        record,
                        shared.truth_at(index, records),
                        current,
                        current_subjects,
                        known=shared.known,
                    )
                if (
                    not skipped
                    and reactions.is_gm_answer(proposal)
                    and (proposal.weapon_attack or proposal.creature_attack) is not None
                ):
                    record = _answer_reaction(record, proposal, proposals, index)
                if (
                    record.door_closed is not None
                    and record.reaction is not None
                    and record.reaction.trigger_id in barring
                ):
                    record = record.model_copy(
                        update={
                            "reaction": record.reaction.model_copy(
                                update={"bars_route": True}
                            )
                        }
                    )
                if document is not None and not skipped:
                    # A Cleave or follow-up attack that is not triggered takes
                    # no use.
                    spent = _uses(
                        document,
                        proposal,
                        acting,
                        subjects if acting is current else around,
                        index,
                        openers,
                    )
                    if spent:
                        record = record.model_copy(
                            update={
                                "turn_uses": (
                                    *(
                                        TurnUseRef(
                                            by=SubjectRef(
                                                kind=u.by.kind,  # type: ignore[arg-type]
                                                subject_id=u.by.subject_id,
                                            ),
                                            key=u.key,
                                        )
                                        for u in spent
                                    ),
                                    # Taken after its die (Sneak Attack, #231 M2).
                                    *record.turn_uses,
                                )
                            }
                        )
                attacker = (
                    proposal.creature_attack.attacker
                    if proposal.creature_attack is not None
                    else None
                )
                if (
                    document is not None
                    and not skipped
                    and attacker is not None
                    and _route_spent(document, attacker)[1]
                ):
                    # Issue #211 M2c3: its attack ends the route it travelled.
                    record = record.model_copy(update={"route_spent": attacker})
                records.append(record)
            if index >= done:
                # Loathsome Limbs' tallies, stamped with the turn the damage
                # landed in, on the state this operation read.
                record = records[index] = record.model_copy(
                    update={
                        "sheet_effects": troll_limbs.stamp(
                            record.sheet_effects, document, current_subjects
                        )
                    }
                )
                # #231 M2 P1-04: a grapple ends when its grappler becomes
                # Incapacitated (rules-glossary.md:842), on this same state.
                record = records[index] = record.model_copy(
                    update={
                        "sheet_effects": grapple_ops.ended(
                            record.sheet_effects, current, current_subjects
                        )
                    }
                )
                # #231 M2: a condition this operation applies that brings a
                # standing trait's typed early end (Draconic Flight's
                # Incapacitated) records that end with it, on every path.
                from afterworlds.pipeline.rpg import species_traits

                record = records[index] = record.model_copy(
                    update={
                        "sheet_effects": species_traits.ended_in(
                            record.sheet_effects, current, current_subjects
                        )
                    }
                )
            if index >= done and document is not None:
                record = records[index] = _in_encounter(record, document)
            views.append(self._adapter.to_writer_view(record, sheet.subject_id))
            if document is not None:
                for use in record.turn_uses:
                    document = take_use(
                        document,
                        SubjectReference(
                            kind=use.by.kind, subject_id=use.by.subject_id
                        ),
                        use.key,
                    )
            if record.creature_move is not None and document is not None:
                moved_by = record.creature_move.mover
                document, _ = record_move(
                    document,
                    SubjectReference(
                        kind=moved_by.kind, subject_id=moved_by.subject_id
                    ),
                    record.creature_move.turn_movement_ft,
                    record.creature_move.travelled,
                )
            if record.route_spent is not None and document is not None:
                document, _ = attacked(
                    document,
                    SubjectReference(
                        kind=record.route_spent.kind,
                        subject_id=record.route_spent.subject_id,
                    ),
                )
            if (
                record.sunlight
                and document is not None
                and document.encounter is not None
            ):
                document, _ = reassess(document, encounters.findings(record.sunlight))
            if record.encounter_event is not None and document is not None:
                document, _ = encounters.apply(document, record.encounter_event)
            if document is not None:
                document, _ = troll_limbs.place(document, record)
            held = (
                None
                if record.readied is None
                else readied_action(record.readied, sheet.subject_id)
            )
            readier = (
                None
                if held is None
                else SubjectRef(
                    kind=held.reactor.kind,  # type: ignore[arg-type]
                    subject_id=held.reactor.subject_id,
                )
            )
            taken = record.reaction is not None and record.reaction.taken
            if index >= done:
                # #231 M1: the takers (and readier) whose typed per-turn
                # allowance (C27 Reactive) the commit reads, from the state
                # this resolved on.
                takers = (
                    *((record.reaction.reactor,) if record.reaction and taken else ()),
                    *record.reactions_taken,
                    *((readier,) if readier is not None else ()),
                )
                per_turn = tuple(
                    t
                    for t in takers
                    if reactions.per_turn_holder(
                        current_subjects.get((t.kind, str(t.subject_id)))
                    )
                )
                if per_turn:
                    record = records[index] = record.model_copy(
                        update={"reactions_every_turn": per_turn}
                    )
            if held is not None and document is not None:
                document, _ = ready(
                    document,
                    held,
                    every_turn=readier in record.reactions_every_turn,
                )
            if taken and document is not None:
                assert record.reaction is not None
                ref = record.reaction.reactor
                document, _ = react(
                    document,
                    SubjectReference(kind=ref.kind, subject_id=ref.subject_id),
                    every_turn=ref in record.reactions_every_turn,
                    fires_ready=reactions.fires_ready(record.reaction.trigger_id),
                )
            if document is not None:
                # #231 M1: a Parry or Burst take spends its Reaction for the
                # operations after it, as the commit spends it.
                document = reactions.post_roll_spent(document, record)
            if record.turn_edge is not None and document is not None:
                ref = record.turn_edge.subject
                document, _ = apply_edge(
                    document,
                    record.turn_edge.kind,
                    SubjectReference(kind=ref.kind, subject_id=ref.subject_id),
                    begun_this_turn=begun,
                )
                begun = begun or record.turn_edge.kind == "begin"
                if record.turn_edge.kind == "begin":
                    # A turn start renews Reactions: ask each holder again.
                    reactions.renew_in_run(dice_service, document, current_subjects)
            current, current_subjects = advanced(
                current, current_subjects, record.sheet_effects
            )
            if (
                triggered
                and reactions.material(record, mover)
                and proposal.reaction_to not in ends
                and reactions.stopped_by(records[:index], mover, frozenset(kept), ends)
                is None
                and _can_continue(current)
                and not (proposal.reaction_to in aloft and _grounds(current))
                and _keep_going(dice_service, proposal, index, current, operation)
            ):
                kept.add(index)
        return views

    def _offer(
        self,
        proposal: RollProposal,
        after_hit: str | None,
        index: int,
        records: list[ResolvedAdjudicationRecord],
        current: TurnCharacter,
        current_subjects: dict[tuple[str, str], TurnSubject],
        document: TurnCoordination | None,
        gm_cheating: bool,
        dice_service: DiceService,
        operation: Callable[[int, bool], AbstractContextManager[None]] | None,
        *,
        moved_at: int | None = None,
    ) -> ResolvedAdjudicationRecord:
        """The Sojourner's own Opportunity Attack on the creature move just
        before it (issue #211 M2b3c2, ADR-015b 15b-39 and 15b-42), or their
        Ready's response (M2c, 15b-43): asked as this operation's decision,
        since Sojourn never takes a Reaction for them, so a sequence pauses
        for it with the move stopped at the interruption point. Taken, the
        attack resolves (or the door shuts) and spends their Reaction, which
        ends the Ready; declined, a Ready still holds. Either way the record
        says whether the move goes on: a shut door is met on the rest of the
        route, walked against the map as it then stands (15b-41)."""
        # The move just before, or before a committed move's effect (M2c3).
        at = index - 1 if moved_at is None else moved_at
        moved = records[at].creature_move if 0 <= at < len(records) else None
        if moved is None or moved.paused_by is None:
            raise PreflightGapError(
                f"{proposal.check_label!r} offers a Reaction on a "
                "move that did not pause for it"
            )
        if operation is None:
            raise PreflightGapError(
                "the Sojourner's Reaction needs a sequence to ask them"
            )
        reactor = SubjectRef(kind="character", subject_id=current.subject_id)
        hidden = proposal.visibility is RollVisibility.HIDDEN
        assert proposal.reaction_to is not None  # noqa: S101 — is_offer
        readied = proposal.reaction_to.startswith(reactions.READY_PREFIX)
        door = proposal.operation == Operation.CLOSE_DOOR.value
        if not readied:
            request = DecisionRequest(
                decider=("character", str(current.subject_id)),
                prompt=(
                    "It's moving out of your reach. Take your Opportunity "
                    "Attack, or let it go?"
                ),
                options=(
                    DecisionOption(
                        reactions.TAKE_ATTACK, "Take the Opportunity Attack", ()
                    ),
                    DecisionOption(reactions.LET_GO, "Let it go", ()),
                ),
                source_refs=(reactions.OFFER_SOURCE,),
            )
            take = reactions.TAKE_ATTACK
        else:
            act = "Shut the door" if door else "Take your readied attack"
            request = DecisionRequest(
                decider=("character", str(current.subject_id)),
                prompt=f"It's come into the space you readied for. {act}, or hold it?",
                options=(
                    DecisionOption(reactions.TAKE_READIED, act, ()),
                    DecisionOption(reactions.HOLD_READIED, "Hold it", ()),
                ),
                source_refs=(reactions.READY_SOURCE,),
            )
            take = reactions.TAKE_READIED
        # One operation scope for the question and the attack, so a replay
        # meets the answer and the dice in the order they were drawn.
        with operation(index, hidden):
            choice = dice_decide(dice_service, request)
            if choice == take:
                record, _ = self._resolve_one(
                    proposal,
                    index,
                    records,
                    current,
                    current_subjects,
                    document,
                    gm_cheating,
                    dice_service,
                    None,
                )
                return record.model_copy(
                    update={
                        "reaction": ReactionRef(
                            trigger_id=moved.paused_by,
                            reactor=reactor,
                            taken=True,
                            move_goes_on=(
                                True
                                if door
                                else (
                                    reactions.committed_goes_on(record, moved.mover)
                                    if moved.entry is not None
                                    else reactions.move_goes_on(
                                        record, moved.mover, after_hit
                                    )
                                )
                            ),
                        )
                    }
                )
        return ResolvedAdjudicationRecord(
            check_label=proposal.check_label,
            visibility=proposal.visibility,
            expression="",
            raw_rolls=(),
            modifiers_json=json.dumps(
                {
                    "operation": Operation.DECLINE_REACTION.value,
                    "reaction_to": moved.paused_by,
                    "subject": reactor.model_dump(mode="json"),
                },
                sort_keys=True,
            ),
            total=0,
            outcome="undetermined",
            sheet_effects=(),
            source="player",
            gm_cheating_at_roll=gm_cheating,
            reaction=ReactionRef(
                trigger_id=moved.paused_by,
                reactor=reactor,
                taken=False,
                move_goes_on=True,
            ),
        )

    def _retaliate(
        self,
        proposal: RollProposal,
        index: int,
        proposals: list[RollProposal],
        records: list[ResolvedAdjudicationRecord],
        current: TurnCharacter,
        current_subjects: dict[tuple[str, str], TurnSubject],
        document: TurnCoordination | None,
        gm_cheating: bool,
        dice_service: DiceService,
        operation: Callable[[int, bool], AbstractContextManager[None]] | None,
        unpushable: str | None = None,
    ) -> ResolvedAdjudicationRecord:
        """The Sojourner's Retaliation (CRD Issue 15d, #231 Owner choice A),
        judged on the state the creature's operation left: not triggered (no
        question, nothing spent, hidden), or asked once for the group of
        offers at its first, since Sojourn never takes a Reaction for them.
        The player strikes back with one offered weapon, spending their
        Reaction (the resolve tail), or lets it go, spending nothing."""
        first, end = retaliation.group(proposals, index)
        if index > first:
            # The group's one question, or its not triggering, was settled at
            # its first offer: read before the trigger, which a sibling taken
            # earlier in the group (its Reaction now spent) would change.
            choice = retaliation.chosen(records[first])
            if choice is None:
                reason = json.loads(records[first].modifiers_json).get("reason")
                return retaliation.not_triggered(proposal, gm_cheating, str(reason))
            if choice != f"{retaliation.TAKE}:{index - first}":
                return retaliation.not_chosen(proposal, gm_cheating, choice)
        found = retaliation.trigger(
            proposals, records, first, current, current_subjects, document
        )
        if isinstance(found, str):
            return retaliation.not_triggered(proposal, gm_cheating, found)
        mine = f"{retaliation.TAKE}:{index - first}"
        hit: retaliation.Trigger = found

        def strike(
            scope: Callable[[int, bool], AbstractContextManager[None]] | None,
        ) -> ResolvedAdjudicationRecord:
            if unpushable is not None:
                # #231 M2: this way's push couldn't be made as the Turn paused
                # (grapple_moves.offer_gates): refused before its die, so the
                # whole answer rolls back and the Sojourner chooses again. The
                # why stays in the sequence's plan: it may name what's hidden.
                raise AdjudicationRefusal(
                    RefusalKind.INVALID_SELECTION,
                    "that Shove can't push here now; choose another way",
                )
            record, skipped = self._resolve_one(
                proposal,
                index,
                records,
                current,
                current_subjects,
                document,
                gm_cheating,
                dice_service,
                scope,
            )
            if skipped:
                return record  # lapsed: never stamped taken, nothing spent
            return retaliation.taken(proposal, record, hit, current, mine)

        if index > first:
            return strike(operation)  # the player chose this one (above)
        if operation is None:
            raise PreflightGapError(
                "the Sojourner's Retaliation needs a sequence to ask them"
            )
        request = retaliation.request(
            current, retaliation.weapons(current, proposals[first:end])
        )
        # One operation scope for the question and the attack, so a replay
        # meets the answer and the dice in the order they were drawn.
        with operation(index, proposal.visibility is RollVisibility.HIDDEN):
            asked = dice_decide(dice_service, request)
            if asked == mine:
                return strike(None)
        # Only an option offered strikes back; anything else lets it go.
        if asked in {o.option_id for o in request.options[:-1]}:
            assert asked is not None  # noqa: S101 — an offered option
            return retaliation.not_chosen(proposal, gm_cheating, asked)
        return retaliation.declined(proposal, gm_cheating, hit, current)

    def _resolve_one(
        self,
        proposal: RollProposal,
        index: int,
        records: list[ResolvedAdjudicationRecord],
        current: TurnCharacter,
        current_subjects: dict[tuple[str, str], TurnSubject],
        document: TurnCoordination | None,
        gm_cheating: bool,
        dice_service: DiceService,
        operation: Callable[[int, bool], AbstractContextManager[None]] | None,
        kept: frozenset[int] = frozenset(),
        unreached: frozenset[str] = frozenset(),
        ends: frozenset[str] = frozenset(),
        answering: tuple[reaction_choices.Answering, ...] = (),
    ) -> tuple[ResolvedAdjudicationRecord, bool]:
        """One operation's record, and whether it was skipped (an extra
        attack whose trigger did not happen). *answering*: the post-roll
        Reactions the preflight bound to its rolls (#231 M1)."""
        sel = proposal.weapon_attack
        creature = proposal.creature_attack
        if proposal.reaction_to is not None and proposal.reaction_to in unreached:
            # Issue #211 M2b3: the paused move can't reach this trigger from
            # where it stands, so its attack never comes; no die is drawn.
            return self._adapter.not_triggered(proposal, gm_cheating, "lapsed"), True
        if _lapses(proposal, records, current, kept, ends):
            # The move stopped at an earlier Opportunity Attack that changed
            # the mover (issue #211 M2b): no later trigger is reached, and
            # the mover's turn is not ended for them.
            return self._adapter.not_triggered(proposal, gm_cheating, "lapsed"), True
        acting = _acting(proposal)
        if acting is not None and retaliation.lapse(current_subjects.get(acting)):
            # An earlier operation of the Turn (the Sojourner's Retaliation)
            # left the creature dead or unable to act: the rest of its action
            # never comes, and no die is drawn (CRD Issue 15d).
            return self._adapter.not_triggered(proposal, gm_cheating, "lapsed"), True
        skipped = (sel is not None and sel.cleave and not _cleaves(records)) or (
            creature is not None and creature.follows_up and not _follows_up(records)
        )
        if skipped:
            record = self._adapter.not_triggered(
                proposal, gm_cheating, "cleave" if sel is not None else "follow_up"
            )
            return record, True
        # CRD Issue 15d: who may reroll this operation's dice once they show,
        # from the state it resolves against.
        rerolls.bind(dice_service, current, current_subjects)
        sequence = _bind_responders(
            dice_service, answering, current_subjects, records, document
        )
        counted = _CountingDice(dice_service)
        hidden = proposal.visibility is RollVisibility.HIDDEN
        scope = operation(index, hidden) if operation is not None else nullcontext()
        try:
            with scope:
                # CRD Issue 15d: this roll's own sunlight determination, any
                # coin drawn before its dice, applied to this operation alone.
                found = encounters.settle_roll(
                    proposal.sunlight,
                    (
                        document.encounter.sunlight
                        if document is not None and document.encounter is not None
                        else ()
                    ),
                    counted,
                )
                # The aura holders it names cover its savers for it alone,
                # read as they stand now (#231 M1).
                lit_subjects = encounters.lit(
                    current_subjects,
                    {
                        (f.subject.kind, str(f.subject.subject_id)): f.in_sunlight
                        for f in found
                    },
                )
                asked = self._aura_asked(proposal, current, lit_subjects)
                covered, covered_subjects = auras.cover(
                    proposal, current, lit_subjects, asked
                )
                # Executed Immunities among the asked subjects, read before
                # any die and only when one is in play (#231 M1 provenance).
                asked_subjects = [
                    s
                    for k, s in (
                        (("character", str(covered.subject_id)), covered),
                        *covered_subjects.items(),
                    )
                    if k in asked
                ]
                possible = (
                    self._adapter.possible_conditions(proposal, current, lit_subjects)
                    if any(
                        auras.immune(s, c)
                        for s in asked_subjects
                        for c in (ConditionKind.CHARMED, ConditionKind.FRIGHTENED)
                    )
                    else None
                )
                resolved = self._adapter.resolve_roll(
                    proposal,
                    covered,
                    None,
                    counted,
                    gm_cheating,
                    covered_subjects,
                    document,
                )
                if possible is not None:
                    resolved = _with_immunities(
                        resolved, auras.immunities(asked_subjects, possible)
                    )
            resolved = rerolls.claim(resolved, dice_service, index)
            if sequence is not None:
                resolved = sequence.claim_reactions(resolved, index)
                sequence.responders = ()
            return _determined(resolved, found), False
        except PlayerInputRequired:
            raise
        except AdjudicationRefusal as exc:
            if records or counted.rolled:
                # Dice were rolled; discarding them would let a retry reroll
                # (Architecture Invariant 10). The preflight should have
                # refused this before any die: a defect, not a refusal.
                raise PreflightGapError(
                    f"{proposal.check_label!r} refused after earlier dice "
                    f"were rolled, which the preflight missed: {exc}"
                ) from exc
            raise
        except ActionResolutionError:
            raise
        except Exception as exc:
            raise AdjudicationPassError(
                f"Adapter failed to resolve proposal {proposal.check_label!r}: {exc}"
            ) from exc

    def _load_subjects(
        self,
        story_id: UUID,
        sheet: TurnCharacter,
        proposals: list[RollProposal],
    ) -> dict[tuple[str, str], TurnSubject]:
        """Every subject the proposals name besides the acting character, each
        read once with its own binding and revision (CRD Issue 15c)."""
        refs: dict[tuple[str, str], SubjectRef] = {}
        # CRD Issue 15d: a newcomer has no instance to read until its entry
        # is delivered, so it is read from its stat block instead.
        entering = encounters.newcomers(proposals)
        # #231 M1: a join's tie order names those already in the fight; they
        # are read where they can be, so a placed arrival's creator and a
        # creature placed behind its creator are known before any die. One
        # that cannot be read is left to the ordinary checks.
        standing: dict[tuple[str, str], SubjectRef] = {}
        for proposal in proposals:
            if proposal.operation == "join_encounter" and proposal.encounter:
                standing |= {
                    (r.kind, str(r.subject_id)): r for r in proposal.encounter.tie_order
                }
        standing.pop(("character", str(sheet.sheet_id)), None)
        for proposal in proposals:
            # #231 M2 (K-04): a companion actor is a read subject, so its
            # revision and holdings are rechecked at commit and on resume.
            named = [proposal.subject, proposal.actor]
            if proposal.creature_move is not None:
                named.append(proposal.creature_move.mover)
            weapon, creature = proposal.weapon_attack, proposal.creature_attack
            area = proposal.creature_save_effect
            if weapon is not None:
                named += [
                    weapon.target,
                    *(weapon.hostiles_within_5_feet or ()),
                    # #231 M2 martial: a named Sneak Attack ally is read too.
                    *(weapon.allies_within_5_feet_of_target or ()),
                ]
            if creature is not None:
                named += [
                    creature.attacker,
                    creature.target,
                    *(creature.hostiles_within_5_feet or ()),
                    *(creature.allies_within_5_feet_of_target or ()),
                ]
            if area is not None:
                named += [area.source, *area.targets]
            if proposal.contest is not None:
                named += [
                    proposal.contest.initiator.subject,
                    proposal.contest.resister.subject,
                ]
            if proposal.encounter is not None:
                named += list(proposal.encounter.combatants)
            if proposal.ready is not None:
                # A Ready for one creature, or held by one, names one in this
                # story, read before the action is spent (issue #211 M2c).
                named += [proposal.ready.by, proposal.ready.holder]
            if proposal.help is not None:  # #231 M2 everyday
                named += [proposal.help.enemy, *proposal.help.allies]
            if proposal.hide is not None:  # #231 M2 everyday
                named += list(proposal.hide.enemies)
                if proposal.hide.hider is not None:
                    named.append(proposal.hide.hider)
            if proposal.find is not None:  # #231 M2 everyday
                named += [proposal.find.seeker, proposal.find.hider]
            if proposal.grapple_end is not None:  # #231 M2 P1-04
                named += [proposal.grapple_end.grappled, proposal.grapple_end.grappler]
            if proposal.hit_defense is not None:  # #231 M2 Deflect Attacks
                named += list(proposal.hit_defense.redirect_within)
            if proposal.item_grant is not None:  # #231 M2 gear
                named.append(proposal.item_grant.recipient)
            if proposal.purchase is not None:  # #231 M2 gear
                named.append(proposal.purchase.buyer)
            if proposal.thrown is not None:  # #231 M2 gear
                named.append(proposal.thrown.target)
            if proposal.net_escape is not None:  # #231 M2 gear
                named += [proposal.net_escape.restrained, proposal.net_escape.escaper]
            if proposal.burning is not None:  # #231 M2 gear
                named.append(proposal.burning.subject)
            if proposal.hazard is not None:  # #231 M2 gear
                named += [proposal.hazard.placer, proposal.hazard.subject]
            if proposal.gear_use is not None:  # #231 M2 gear: Oil on a creature
                named.append(proposal.gear_use.subject)
            divine = proposal.channel_divinity  # #231 M2 Paladin: Divine Sense
            if divine is not None and divine.within_range is not None:
                named += list(divine.within_range)
            # #231 M2: a grapple Cloud's Jaunt ends is written on its creature.
            named += list(proposal.jaunt_out_of_reach or ())
            for ref in named:
                if ref is None:
                    continue
                named_key = (ref.kind, str(ref.subject_id))
                if named_key in entering and proposal.operation not in _ORDERING:
                    # Nothing else can rest on an instance that exists only
                    # once this Turn is delivered.
                    raise AdjudicationRefusal(
                        RefusalKind.INVALID_SELECTION,
                        f"{proposal.check_label!r} names creature "
                        f"{ref.subject_id}, which enters combat in this Turn; "
                        "it needs a later Turn",
                    )
                refs[named_key] = ref
        refs.pop(("character", str(sheet.sheet_id)), None)
        made: dict[tuple[str, str], TurnSubject] = {}
        for entry_key, new in entering.items():
            refs.pop(entry_key, None)
            standing.pop(entry_key, None)
            made[entry_key] = encounters.newcomer(story_id, new, sheet)
        if not refs and not standing:
            return made
        if self._subject_loader is None:
            if not refs:
                return made
            raise AdjudicationRefusal(
                RefusalKind.MISSING_STATE,
                "no subject reader is wired, so a target cannot be read",
            )
        subjects: dict[tuple[str, str], TurnSubject] = dict(made)
        for key, ref in standing.items():
            if key in refs:
                continue
            try:
                subjects[key] = self._subject_loader(story_id, ref)
            except Exception:  # noqa: BLE001 - optional context, see above
                continue
        for key, ref in refs.items():
            try:
                subjects[key] = self._subject_loader(story_id, ref)
            except AdjudicationRefusal:
                raise
            except Exception as exc:  # noqa: BLE001
                raise AdjudicationRefusal(
                    RefusalKind.MISSING_STATE,
                    f"{ref.kind} {ref.subject_id} could not be read for this "
                    f"story: {exc}",
                ) from exc
        # #231 M1: a steed's turn turns on whether its creator is
        # Incapacitated, so a creature creator is read with its begin_turn
        # where it can be (one that cannot is refused by the turn's check).
        for proposal in proposals:
            ref = proposal.subject
            begun = subjects.get((ref.kind, str(ref.subject_id))) if ref else None
            summon = (
                begun.stored.state.summon
                if isinstance(begun, TurnCreature) and created_turns.ridable(begun)
                else None
            )
            by = summon.summoner_subject if summon is not None else None
            if proposal.operation != "begin_turn" or by is None:
                continue
            if ("creature", str(by)) in subjects or by == sheet.sheet_id:
                continue
            try:
                subjects[("creature", str(by))] = self._subject_loader(
                    story_id, SubjectRef(kind="creature", subject_id=by)
                )
            except Exception:  # noqa: BLE001 - optional context, see above
                continue
        return subjects

    def _creature_award(
        self, story_id: UUID, sheet: TurnCharacter, claimed: dict[str, Any]
    ) -> rpg_sheet.ExperienceAward:
        """The GameMaster's encounter reward, settled by the reader from the
        named defeats and helpers (#231 policy B); any malformed claim (an
        amount, a missing rationale, or the earlier one-creature or
        helpers-only shape) or no reader refuses in the reader's one fixed
        text."""
        refused = AdjudicationRefusal(
            RefusalKind.UNSUPPORTED_CAPABILITY, creature_rewards.REFUSAL
        )
        try:
            proposal = ExperienceAwardProposal.model_validate(claimed)
        except ValidationError:
            raise refused from None
        if self._reward_reader is None:
            raise refused
        settlement = self._reward_reader(story_id, sheet.sheet_id, proposal)
        # #231 M2 (A-24, A-28): every other character helper is an open
        # companion, read now so its share is credited on this revision.
        companions = []
        for kind, helper in settlement.helpers:
            if kind != "character" or helper == sheet.sheet_id:
                continue
            try:
                read = self._companion_read(
                    story_id, SubjectRef(kind="character", subject_id=helper)
                )
            except AdjudicationRefusal:
                raise refused from None
            companions.append((helper, read.stored.revision))
        return rpg_sheet.ExperienceAward(
            amount=rpg_sheet.character_share(settlement, sheet.sheet_id),
            reason=proposal.reason,
            settlement=settlement,
            companions=tuple(companions),
        )

    def _companion_read(self, story_id: UUID, ref: SubjectRef) -> TurnCharacter:
        """*ref* read as an open classed companion of the story, or refused
        with :data:`companions.NOT_A_COMPANION`."""
        from afterworlds.services.companions import NOT_A_COMPANION

        read: object = None
        if ref.kind == "character" and self._subject_loader is not None:
            try:
                read = self._subject_loader(story_id, ref)
            except Exception:  # noqa: BLE001 - refused below, whatever failed
                read = None
        if not isinstance(read, TurnCharacter) or read.zero_hit_point_treatment is None:
            raise AdjudicationRefusal(RefusalKind.INVALID_SELECTION, NOT_A_COMPANION)
        return read

    def _exists(self, story_id: UUID, ref: SubjectRef) -> bool:
        """Whether *ref* already names a subject of the story."""
        if self._subject_loader is None:
            return False
        try:
            self._subject_loader(story_id, ref)
        except Exception:  # noqa: BLE001
            return False
        return True

    @staticmethod
    def _multiattacks(
        proposals: list[RollProposal],
        subjects: dict[tuple[str, str], TurnSubject],
    ) -> dict[int, tuple[SubjectReference, str]]:
        """Each Multiattack (consecutive ``creature_attack`` proposals by one
        creature marked ``multiattack``), validated against the creature's
        printed alternatives before any die; keyed by its opening proposal,
        with the once-per-turn use it takes."""
        uses: dict[int, tuple[SubjectReference, str]] = {}
        index = 0
        while index < len(proposals):
            sel = proposals[index].creature_attack
            if sel is None or not sel.multiattack:
                index += 1
                continue
            end = index
            while end < len(proposals):
                if end > index and retaliation.is_offer(proposals[end]):
                    end += 1  # the Sojourner's Retaliation between its attacks
                    continue
                nxt = proposals[end].creature_attack
                if nxt is None or not nxt.multiattack or nxt.attacker != sel.attacker:
                    break
                end += 1
            attacker = subjects.get((sel.attacker.kind, str(sel.attacker.subject_id)))
            if not isinstance(attacker, TurnCreature):
                raise AdjudicationRefusal(
                    RefusalKind.MISSING_STATE, "the Multiattack's creature was not read"
                )
            entries = [
                p.creature_attack.entry
                for p in proposals[index:end]
                if p.creature_attack is not None
            ]
            creature_attacks.check_multiattack(attacker, entries)
            uses[index] = (
                SubjectReference(kind="creature", subject_id=attacker.subject_id),
                creature_attacks.multiattack_key(attacker),
            )
            index = end
        return uses

    @staticmethod
    def _limited_uses(
        proposals: list[RollProposal],
        subjects: dict[tuple[str, str], TurnSubject],
    ) -> None:
        """Refuse, before any die, proposals that together spend a creature's
        limited entry (Recharge, X/Day) beyond what it has left: each use is
        spent whether or not it hits or is saved against."""
        wanted: Counter[tuple[tuple[str, str], str]] = Counter()
        for proposal in proposals:
            for key, entry in creature_effects.limited_entries(proposal):
                wanted[(key, entry)] += 1
        for (key, entry), count in wanted.items():
            creature = subjects.get(key)
            if not isinstance(creature, TurnCreature):
                continue
            left = creature_effects.remaining(creature, entry)
            if left is not None and count > left:
                raise AdjudicationRefusal(
                    RefusalKind.INVALID_SELECTION,
                    f"{entry} is used {count} times this turn; {left} use(s) left",
                )

    def _auras(
        self,
        story_id: UUID,
        sheet: TurnCharacter,
        proposals: list[RollProposal],
        subjects: dict[tuple[str, str], TurnSubject],
        delivered: int = 0,
        also: frozenset[str] = frozenset(),
    ) -> set[tuple[str, str]]:
        """Refuse, before any die, a save another creature's aura could
        change (:mod:`.bystanders`). Holders are found in the whole story and
        read like any other subject, so their revisions are rechecked.
        *also*: combatant holders ``auras_in_range`` may name too."""
        forcing = []
        dropped: set[tuple[str, str]] = set()
        # Subjects an earlier operation of the Turn could change, by offset.
        prior: list[frozenset[str]] = []
        for p in proposals:
            prior.append(frozenset(i for _, i in dropped))
            # A Turn forcing no save brings only zero-HP saves, which fewer
            # auras can change.
            forced = self._adapter.savers(p, *_resolver_of(p, sheet, subjects))
            relevant = bystanders.AURAS if forced else bystanders.ZERO_HP_AURAS
            savers = self._aura_savers(p, *_resolver_of(p, sheet, subjects), dropped)
            # A hit applying Charmed or Frightened with no save: only the
            # auras giving Immunity to it bear on its target (#231 M1).
            covered, immune = bystanders.condition_targets(p, subjects)
            # A roller already Charmed or Frightened: an aura covering it
            # leaves that condition with no effect (#231 M1).
            rolling, suppressing = bystanders.conditioned(
                p, *_resolver_of(p, sheet, subjects), savers
            )
            # One area effect's saves are simultaneous (``playing-the-game.md``
            # :1168): its own damage cannot change the holder for them, so only
            # earlier operations unsettle it. A zero-HP save it may bring
            # follows that damage and keeps the Turn-wide read (``None``).
            same = p.creature_save_effect is not None
            simultaneous = [s for s in savers if same and s in forced]
            zero = bystanders.zero_hp_savers(p, *_resolver_of(p, sheet, subjects))
            later = [s for s in savers if s not in simultaneous or s in zero]
            forcing.append(
                (
                    p,
                    (
                        (simultaneous, relevant, "this save", prior[-1]),
                        (later, relevant, "this save", None),
                        (covered, immune, "this condition", None),
                        (rolling, suppressing, "this roller's condition", None),
                    ),
                    [*savers, *covered, *rolling],
                )
            )
            dropped |= self._adapter.lifecycle_changes(p)
        if not any(s for _, asks, _ in forcing for s, *_ in asks):
            return set()
        holders = self._aura_holders(story_id)
        for holder in holders:
            if holder.sheet_id != sheet.sheet_id:
                subjects.setdefault(("character", str(holder.sheet_id)), holder)
        # A holder the Turn could change (an edge ending its condition) is
        # read as active: its Incapacitated reading may not last (#231 M1).
        unsettled = frozenset(
            subject_id
            for p in proposals
            for _, subject_id in self._adapter.lifecycle_changes(p)
        )
        for proposal, asks, among in forcing[delivered:]:
            selection = (
                proposal.weapon_attack
                or proposal.creature_attack
                or proposal.creature_save_effect
            )
            for savers, relevant, what, earlier in asks:
                bystanders.check_auras(
                    holders,
                    savers,
                    (
                        selection.auras_in_range
                        if selection is not None
                        else proposal.auras_in_range
                    ),
                    relevant,
                    unsettled if earlier is None else earlier,
                    also,
                    what,
                    among,
                    auras.coverage(proposal),
                )
        return {("character", str(h.subject_id)) for h in holders}

    def _aura_asked(
        self,
        proposal: RollProposal,
        sheet: TurnCharacter,
        subjects: dict[tuple[str, str], TurnSubject],
    ) -> frozenset[tuple[str, str]]:
        """The subjects :meth:`_auras` asks *proposal*'s ``auras_in_range``
        about, the only ones it covers (:func:`.auras.cover`). A turn's own
        subject is included: its death save may follow a drop the reading
        before the Turn can't show."""
        savers = self._aura_savers(proposal, *_resolver_of(proposal, sheet, subjects))
        covered, _ = bystanders.condition_targets(proposal, subjects)
        try:
            rolling, _ = bystanders.conditioned(
                proposal, *_resolver_of(proposal, sheet, subjects), savers
            )
        except AdjudicationRefusal:
            # Its own untyped aura: refused by :meth:`_auras` before any die;
            # here it only decides another's cover, which it then has none of.
            rolling = []
        begun = (
            [(proposal.subject.kind, str(proposal.subject.subject_id))]
            if proposal.operation == "begin_turn" and proposal.subject is not None
            else []
        )
        return frozenset([*savers, *covered, *rolling, *begun])

    def _placements(
        self,
        placement: aura_reach.Placement | None,
        ahead: list[RollProposal],
        moves: Mapping[int, CreatureMovePlan],
        delivered: int,
    ) -> list[aura_reach.Placement | None]:
        """By offset, *placement* less the tokens an earlier operation of the
        Turn can move (a Push, a creature's move, one stopped short), and a
        committed move's own effect source: what each operation's stated
        range is checked on (#231 M1, :mod:`.aura_reach`)."""
        if placement is None:
            return [None] * len(ahead)
        out: list[aura_reach.Placement | None] = []
        moved: set[tuple[str, str]] = set()
        offered: dict[str, set[tuple[str, str]]] = {}
        for offset, proposal in enumerate(ahead):
            group = _offer_group(proposal, offered, moved)
            here = set(moved)
            effect = proposal.creature_save_effect
            if effect is not None and effect.follows_move:
                here.add((effect.source.kind, str(effect.source.subject_id)))
            out.append(placement.without(here))
            (moved if group is None else offered[group]).update(
                self._adapter.moved_subjects(proposal)
            )
            if proposal.creature_move is not None:
                mover = proposal.creature_move.mover
                moved.add((mover.kind, str(mover.subject_id)))
            plan = moves.get(delivered + offset)
            if plan is not None:
                moved.add(("creature", str(plan.mover.subject_id)))
        return out

    def _roster_holds(
        self,
        story_id: UUID,
        sheet: TurnCharacter,
        proposals: list[RollProposal],
        subjects: dict[tuple[str, str], TurnSubject],
        standing: Encounter | None,
        delivered: int,
        placed: Sequence[aura_reach.Placement | None] = (),
    ) -> dict[int, set[tuple[str, str]]]:
        """Refuse, before any die, a turn start or roll another combatant's
        held trait can change (#231 M1, WS-D, :func:`.prose_holds.
        check_covering`). Holders are the encounter roster's creatures and
        the Turn's subjects, read like any other subject so their revisions
        are rechecked; outside an encounter only the Turn's subjects are
        seen. A Barbed Hide holder's grappled combatants are added the same
        way for its turn start. Returns, by offset after *delivered*, the
        holders whose range each operation's ``auras_in_range`` stated.

        *placed*: by offset, the map each operation's list is checked on
        first (:func:`.aura_reach.check_map`); an omission is judged only
        where every earlier operation is another subject's turn edge, which
        cannot change the holder."""
        rolls: list[tuple[str | None, set[str]]] = []
        dropped: set[tuple[str, str]] = set()
        for p in proposals:
            rollers = {
                i
                for _, i in self._aura_savers(
                    p, *_resolver_of(p, sheet, subjects), dropped
                )
            }
            dropped |= self._adapter.lifecycle_changes(p)
            if p.weapon_attack is not None or p.operation in _SHEET_SAVES:
                rollers.add(str(sheet.subject_id))
            if p.creature_attack is not None:
                rollers.add(str(p.creature_attack.attacker.subject_id))
            starting = (
                str(p.subject.subject_id)
                if p.operation == "begin_turn" and p.subject is not None
                else None
            )
            rolls.append((starting, rollers))
        rolls = rolls[delivered:]
        if not any(starting or rollers for starting, rollers in rolls):
            return {}
        # A Barbed Hide holder beginning its turn: any combatant, character
        # too, may be the creature it grapples (``prose_holds.refuse_turn_start``).
        barbed = [
            s
            for starting, _ in rolls
            if starting is not None
            and (s := subjects.get(("creature", starting))) is not None
            and prose_holds.barbed(s)
        ]
        for entry in standing.order if standing is not None else ():
            key = (entry.subject.kind, str(entry.subject.subject_id))
            mine = key[0] == "character" and key[1] in {
                str(sheet.subject_id),
                str(sheet.sheet_id),
            }
            if mine or key in subjects or (key[0] != "creature" and not barbed):
                continue
            try:
                if self._subject_loader is None:
                    raise LookupError("no subject reader is wired")
                combatant = self._subject_loader(
                    story_id,
                    SubjectRef(
                        kind="creature" if key[0] == "creature" else "character",
                        subject_id=entry.subject.subject_id,
                    ),
                )
            except Exception as exc:  # noqa: BLE001 - fail closed, unnamed
                # Its held trait would otherwise be omitted silently; the
                # detail names no combatant the player may not have met.
                raise AdjudicationRefusal(
                    RefusalKind.MISSING_STATE,
                    "a combatant of the encounter could not be read, so whether "
                    "its trait changes this Turn is unknown",
                ) from exc
            if prose_holds.roster_holder(combatant) or any(
                prose_holds.grappled_by(combatant, b) for b in barbed
            ):
                subjects[key] = combatant
        holders = [s for s in subjects.values() if prose_holds.roster_holder(s)]
        covering: dict[int, set[tuple[str, str]]] = {}
        for offset, (proposal, (starting, rollers)) in enumerate(
            zip(proposals[delivered:], rolls, strict=True)
        ):
            selection = (
                proposal.weapon_attack
                or proposal.creature_attack
                or proposal.creature_save_effect
            )
            here = placed[offset] if placed else None
            if here is not None:
                earlier = proposals[delivered : delivered + offset]
                aura_reach.check_map(
                    holders,
                    [sheet, *subjects.values()],
                    starting,
                    rollers,
                    (selection or proposal).auras_in_range,
                    here,
                    settled=frozenset(
                        str(h.subject_id)
                        for h in holders
                        if all(
                            p.operation in ("begin_turn", "end_turn")
                            and p.subject is not None
                            and p.subject.subject_id != h.subject_id
                            for p in earlier
                        )
                    ),
                )
            asked = prose_holds.check_covering(
                holders,
                starting,
                rollers,
                (selection or proposal).auras_in_range,
            )
            covering[offset] = {("creature", i) for i in asked}
        return covering

    def _burst(
        self,
        story_id: UUID,
        sheet: TurnCharacter,
        proposals: list[RollProposal],
        subjects: dict[tuple[str, str], TurnSubject],
        delivered: int,
        document: TurnCoordination | None,
        documents: dict[int, TurnCoordination],
        decisions: bool = False,
        answering: dict[int, tuple[reaction_choices.Answering, ...]] | None = None,
        placed: Sequence[aura_reach.Placement | None] = (),
    ) -> dict[int, set[tuple[str, str]]]:
        """Refuse, before any die, an ability check or saving throw a Sphinx
        of Wonder's Burst of Ingenuity can answer (#231 M1, :mod:`.burst`),
        unless its post-roll choice executes there (:meth:`_answering`): then
        *answering* gets the choice, by operation index, and the roll goes on.
        Holders are the story's creatures of that template wherever they
        stand, and the Turn's subjects, read like any other subject so their
        revisions are rechecked. Each operation is judged on the turn
        document it will read (*documents*, else *document*). Returns, by
        offset after *delivered*, the holders whose range each operation's
        ``auras_in_range`` stated. *placed*: by offset, the map the stated
        range and ``reaction_coverage`` are checked on first
        (:func:`.aura_reach.check_burst`)."""
        answering = {} if answering is None else answering
        rolls: list[set[tuple[str, str]]] = []
        dropped: set[tuple[str, str]] = set()
        for p in proposals:
            savers = self._aura_savers(p, *_resolver_of(p, sheet, subjects), dropped)
            dropped |= self._adapter.lifecycle_changes(p)
            rolls.append(burst.rollers(p, *_resolver_of(p, sheet, subjects), savers))
        # Holders are read for the whole Turn, delivered operations included,
        # so a resumed sequence rests on the reads it paused with. A stated
        # ``reaction_coverage`` is always checked against them, even unneeded.
        claims = any(
            p.reaction_coverage
            or (
                p.creature_save_effect is not None
                and p.creature_save_effect.reaction_coverage
            )
            for p in proposals[delivered:]
        )
        if not any(rolls) and not claims:
            return {}
        rolls = rolls[delivered:]
        if self._template_loader is not None:
            try:
                found = self._template_loader(story_id, burst.TEMPLATES)
            except Exception as exc:  # noqa: BLE001 - fail closed, unnamed
                raise AdjudicationRefusal(
                    RefusalKind.MISSING_STATE,
                    "a creature of the story could not be read, so whether its "
                    "trait changes this roll is unknown",
                ) from exc
            for creature in filter(burst.holds, found):
                subjects.setdefault(("creature", str(creature.subject_id)), creature)
        # shortcut: unwired (test rigs) only the Turn's subjects are seen;
        # production wires the story reader (pipeline_wiring).
        holders = [s for s in subjects.values() if burst.holds(s)]
        if not holders and not claims:
            return {}
        ahead = proposals[delivered:]
        edges = any(p.operation in _EDGE_OPERATIONS for p in ahead)
        covering: dict[int, set[tuple[str, str]]] = {}
        # Subjects an earlier operation of the Turn can wake (#231 M1).
        changed: set[tuple[str, str]] = set()
        for offset, (proposal, rolling) in enumerate(zip(ahead, rolls, strict=True)):
            read = documents.get(delivered + offset, document)
            able: list[TurnSubject] = []
            # Holders an override changed: refused only where they bear on it.
            refused: dict[str, AdjudicationRefusal] = {}
            for h in holders:
                judged = burst.standing(
                    h,
                    read,
                    edges=edges,
                    unsettled=("creature", str(h.subject_id)) in changed,
                )
                if judged is False:
                    continue
                able.append(h)
                if isinstance(judged, AdjudicationRefusal):
                    refused[str(h.subject_id)] = judged
            # A holder an earlier operation can change is judged as read only.
            settled = not any(("creature", str(h.subject_id)) in changed for h in able)
            # A plain turn opening wakes no one (its timed lapses: *edges*).
            changed |= self._adapter.lifecycle_changes(
                proposal
            ) - self._adapter.plain_opening(
                proposal, *_resolver_of(proposal, sheet, subjects)
            )
            selection = (
                proposal.weapon_attack
                or proposal.creature_attack
                or proposal.creature_save_effect
            )
            in_range = (selection or proposal).auras_in_range
            # Per-roller range, checked before any die (#231 M1).
            covered = burst.coverage(
                proposal, (str(h.subject_id) for h in holders), rolling
            )
            here = placed[offset] if placed else None
            if here is not None:
                aura_reach.check_burst(
                    able,
                    rolling,
                    in_range,
                    covered,
                    {("character", str(sheet.subject_id)): sheet, **subjects},
                    here,
                    refused,
                )
            asked, bearing = burst.bearing_on(able, rolling, in_range, covered)
            covering[offset] = {("creature", i) for i in asked}
            if not bearing:
                continue
            # A shared Initiative roll is one roll: answering any member
            # answers the whole group, so it is never silently skipped.
            bearing, exact = burst.grouped(
                bearing,
                burst.shared_rolls(proposal, *_resolver_of(proposal, sheet, subjects)),
            )
            plans = (
                self._answering(
                    sheet,
                    proposal,
                    bearing,
                    refused,
                    (
                        None
                        if covered is None
                        else {**dict.fromkeys(exact, frozenset()), **covered}
                    ),
                )
                if decisions and settled
                else None
            )
            if plans is None:
                # The hold, as before.
                burst.check(able, rolling, in_range, refused, covered)
                raise AssertionError("burst.check found what bearing_on found")
            answering[delivered + offset] = plans
        return covering

    @staticmethod
    def _answering(
        sheet: TurnCharacter,
        proposal: RollProposal,
        bearing: list[tuple[TurnSubject, frozenset[tuple[str, str]]]],
        refused: dict[str, AdjudicationRefusal],
        covered: dict[str, frozenset[tuple[str, str]]] | None = None,
    ) -> tuple[reaction_choices.Answering, ...] | None:
        """The post-roll choices that replace Burst's hold on *proposal*, or
        ``None`` to keep the hold (#231 M1). Executes only where every part
        is built: a sheet check, a contest, a creature's save effect, an
        encounter's Initiative, and (once certified, :func:`_answerable`)
        standalone Initiative, first aid's check and a turn start's death save
        (whose totals read the bonus), and for **every** bearing holder the response
        its own bound typed fact states (:func:`.reaction_choices.
        executable`), one roller (its own, or the one its stated range names)
        or, stated per roller (*covered*: ``reaction_coverage``), each of
        them and its own roll in turn until it takes, its uses recorded and
        no override on it. A turn of its own later in the Turn renews its
        Reaction there, and it is asked again. One holder that cannot be
        executed keeps the hold for all: none is silently left out.

        Several holders each add their own response (SRD 5.2.1 states no
        same-name rule for creature traits; "Combining Spell Effects" is for
        spells), and identical additions commute. Each is asked on its own,
        in a fixed order (the GameMaster's holders by id, then the
        Sojourner's own), so a resume asks the same questions; the player's
        question never shows another holder's answer."""
        if not _answerable(proposal.operation):
            return None
        plans: list[reaction_choices.Answering] = []
        for holder, rollers in bearing:
            per_roller = covered is not None and str(holder.subject_id) in covered
            if len(rollers) != 1 and not per_roller:
                return None  # one naming for several rollers says not which
            if str(holder.subject_id) in refused or not isinstance(
                holder, TurnCreature
            ):
                return None
            if reaction_choices.executable(holder, "roll_bonus") is None:
                return None
            # A turn of its own later in the Turn renews its Reaction there
            # (resolve_turn: reactions.renew_in_run; _bind_responders).
            chooser = reaction_choices.controller(holder, sheet.subject_id)
            plan = reaction_choices.Answering(
                ("creature", str(holder.subject_id)),
                rollers,
                chooser,
                per_roller=per_roller,
            )
            try:
                reaction_choices.responder(holder, plan)
            except AdjudicationRefusal:
                return None  # unrecorded or spent uses: the hold stands
            plans.append(plan)
        plans.sort(key=lambda p: (p.chooser is not None, p.holder))
        return tuple(plans)

    def _load_blessing_holders(
        self,
        story_id: UUID,
        sheet: TurnCharacter,
        proposals: list[RollProposal],
        subjects: dict[tuple[str, str], TurnSubject],
    ) -> None:
        """Add every other story character that has gained Dark One's
        Blessing when the Turn can deal damage (#231 M1, :mod:`.fiend`), read
        like any other subject, so a drop it turns on is never omitted."""
        if self._aura_loader is None or not any(
            p.weapon_attack or p.creature_attack or p.creature_save_effect
            for p in proposals
        ):
            # shortcut: without the story reader only the characters the Turn
            # names are seen; production wires it (pipeline_wiring).
            return
        for character in self._aura_loader(story_id):
            if character.sheet_id == sheet.sheet_id:
                continue
            if character.index is None:
                # A Warlock with no subclass could hold it too (fiend.may_hold),
                # which an unresolved authority cannot settle (#231 M1).
                if any(
                    cl.subclass_record_key == "classes.warlock.fiend_patron"
                    or (
                        cl.class_record_key == "classes.warlock"
                        and cl.subclass_record_key is None
                    )
                    for cl in character.stored.state.classes or ()
                ):
                    raise AdjudicationRefusal(
                        RefusalKind.MISSING_AUTHORITY,
                        f"character {character.subject_id}'s authority is not "
                        f"resolved, so whether its {fiend.DARK_ONES_BLESSING} "
                        "turns on this damage is unknown",
                    )
                continue
            if fiend.holds(character) or fiend.may_hold(character):
                subjects.setdefault(("character", str(character.subject_id)), character)

    def _load_shared_holders(
        self,
        story_id: UUID,
        proposals: list[RollProposal],
        subjects: dict[tuple[str, str], TurnSubject],
    ) -> None:
        """Add every creature of the story holding Bound, Confer Fire
        Resistance or Protection when the Turn can deal damage (#231 M1,
        :func:`.prose_holds.check_shared_damage`, :func:`.hit_reactions.
        refuse`), read like any other
        subject, so its revision is rechecked at commit. Unread, the damage
        it could change fails closed, naming no creature."""
        if self._template_loader is None or not any(map(_damaging, proposals)):
            # shortcut: without the story reader only the Turn's subjects
            # and the encounter's roster are seen; production wires it.
            return
        for creature in self._shared_holders(story_id):
            subjects.setdefault(("creature", str(creature.subject_id)), creature)

    def _name_bystanders(
        self, story_id: UUID, proposals: list[RollProposal], base: Any
    ) -> list[RollProposal]:
        """*proposals* with each ``end_turn`` naming the story's creature and
        character instances standing on the Turn's map (*base*, a scene
        Turn; ``None``: no map) as its ``bystanders`` (#231 M2, ADR-015b
        15b-56): any of them may share the space the turn ends in, in the
        fight's order or not, and its own size and life decide the Prone.
        Code-owned and set before anything is read: a model's
        ``bystanders`` and ``bystander_sizes`` are discarded (sizes are
        asked for on demand, :meth:`_sizes_determined`). A token whose ref
        names no instance of the story is not named: it stays unknown and
        refuses where it matters. Kept with the Turn's proposals, so a
        resumed sequence reads the same ones."""
        if not any(p.operation == "end_turn" for p in proposals):
            return proposals
        named: list[SubjectRef] = []
        for token in () if base is None else base.truth.tokens:
            kind, _, sid = token.ref.partition(":")
            if kind not in ("creature", "character"):
                continue
            try:
                ref = SubjectRef(kind=kind, subject_id=UUID(sid))
            except ValueError:
                continue
            if ref not in named and self._exists(story_id, ref):
                named.append(ref)
        return [
            (
                p.model_copy(update={"bystanders": tuple(named), "bystander_sizes": ()})
                if p.operation == "end_turn"
                else p
            )
            for p in proposals
        ]

    def _load_sharers(
        self,
        story_id: UUID,
        sheet: TurnCharacter,
        proposals: list[RollProposal],
        subjects: dict[tuple[str, str], TurnSubject],
        coordination: StoredCoordination | None,
    ) -> None:
        """Add every combatant of the encounter's recorded order, and each
        ``end_turn``'s ``bystanders`` (the other instances on the Turn's map,
        :meth:`_name_bystanders`), when the Turn ends a turn (#231 M2,
        :mod:`.shared_space`): any of them may share the space the turn ends
        in, and its size or death decides the Prone. Read like any other
        subject, from the coordination and the proposals alone (no map), so
        a first run and its resume read the same ones and each revision is
        rechecked at commit. One that can't be read fails closed, unnamed,
        before any die (as the other holders): skipped, a resume that could
        read it would find its reads changed and never get past them."""
        encounter = coordination.document.encounter if coordination else None
        ends = [p for p in proposals if p.operation == "end_turn"]
        if self._subject_loader is None or not ends:
            return
        candidates = [
            *(
                SubjectRef(
                    kind=e.subject.kind,  # type: ignore[arg-type]
                    subject_id=e.subject.subject_id,
                )
                for e in (() if encounter is None else encounter.order)
            ),
            *(ref for p in ends for ref in p.bystanders),
        ]
        for candidate in candidates:
            key = (candidate.kind, str(candidate.subject_id))
            if key == ("character", str(sheet.subject_id)) or key in subjects:
                continue
            try:
                found = self._subject_loader(story_id, candidate)
            except Exception as exc:  # noqa: BLE001 - fail closed, unnamed
                raise AdjudicationRefusal(
                    RefusalKind.MISSING_STATE,
                    "a combatant could not be read, so whether a turn's end in "
                    "a shared space leaves it Prone is unknown",
                ) from exc
            subjects[key] = found

    def _load_limb_holders(
        self,
        story_id: UUID,
        proposals: list[RollProposal],
        subjects: dict[tuple[str, str], TurnSubject],
    ) -> None:
        """Add every creature of the story whose template prints Loathsome
        Limbs when the Turn ends a turn (CRD Issue 15d, :mod:`.troll_limbs`):
        any turn's end can sever its limb, whoever's turn it is. Read like
        any other subject, so its revision is rechecked at commit; unread,
        the end of the turn fails closed, naming no creature."""
        if not any(p.operation == "end_turn" for p in proposals):
            return
        if self._template_loader is None:
            # shortcut: without the story reader only the Turn's subjects are
            # seen; production wires it (pipeline_wiring).
            return
        try:
            holders = self._template_loader(
                story_id, frozenset(prose_holds.LOATHSOME_LIMBS)
            )
        except Exception as exc:  # noqa: BLE001 - fail closed, unnamed
            raise AdjudicationRefusal(
                RefusalKind.MISSING_STATE,
                "a creature of the story could not be read, so whether a turn's "
                "end severs its limb is unknown",
            ) from exc
        for creature in holders:
            subjects.setdefault(("creature", str(creature.subject_id)), creature)

    def _shared_holders(self, story_id: UUID) -> list[TurnSubject]:
        """Every creature of the story recording a :data:`.prose_holds.
        SHARED_DAMAGE` or :data:`.hit_reactions.BYSTANDER` template (so
        Protection is found whatever Bound's table holds); an unreadable one
        fails closed, unnamed."""
        assert self._template_loader is not None  # noqa: S101 - callers check
        try:
            return self._template_loader(
                story_id,
                frozenset(prose_holds.SHARED_DAMAGE)
                | frozenset(hit_reactions.BYSTANDER),
            )
        except Exception as exc:  # noqa: BLE001 - fail closed, unnamed
            raise AdjudicationRefusal(
                RefusalKind.MISSING_STATE,
                "a creature of the story could not be read, so whether its trait "
                "changes this damage is unknown",
            ) from exc

    def fall_shared(
        self,
        story_id: UUID,
        route: Sequence[tuple[int, int]] | None,
        tokens: Iterable[Token],
    ) -> None:
        """Refuse, before a damaging fall's die, a fall another creature's
        Bound could change, from the map (:func:`.prose_holds.fall_shared`)."""
        if self._template_loader is None:
            # shortcut: unwired (test rigs) no holder is read; production
            # wires the story reader (pipeline_wiring).
            return
        prose_holds.fall_shared(self._shared_holders(story_id), route, tokens)

    def _aura_holders(self, story_id: UUID) -> list[TurnCharacter]:
        """The story's aura holders, or a refusal when they can't be read."""
        if self._aura_loader is None:
            raise AdjudicationRefusal(
                RefusalKind.MISSING_STATE,
                "no reader of the story's aura holders is wired",
            )
        loaded = self._aura_loader(story_id)
        unread = [c for c in loaded if c.index is None]
        if unread:
            # An unread character's aura would otherwise be omitted silently.
            raise AdjudicationRefusal(
                RefusalKind.MISSING_AUTHORITY,
                f"character {unread[0].subject_id}'s authority is not resolved, so "
                "whether its aura changes this save is unknown",
            )
        return bystanders.aura_holders(loaded)

    def fall_auras(
        self,
        story_id: UUID,
        mover: TurnCharacter,
        tokens: Iterable[Token],
        document: TurnCoordination | None = None,
        records: Sequence[ResolvedAdjudicationRecord] = (),
    ) -> tuple[UUID, frozenset[tuple[str, str, int]]] | None:
        """Refuse a fall's Relentless Rage save an aura could change, from
        the map as the move leaves it (:func:`.bystanders.fall_auras`), or a
        Sphinx of Wonder's Burst of Ingenuity (:func:`.burst.fall`), whose
        Reaction is read from the encounter's *document* beside the Turn's
        other *records*. Returns the story snapshot taken before these scans
        (``None``: no reader wired), for the Turn's commit to recheck: a
        holder's absence is what lets the save roll."""
        snapshot = (
            (story_id, self._discovery_reader(story_id))
            if self._discovery_reader is not None
            else None
        )
        tokens = list(tokens)
        bystanders.fall_auras(self._aura_holders(story_id), mover, tokens)
        if self._template_loader is None:
            # shortcut: unwired (test rigs) no holder is read; production
            # wires the story reader (pipeline_wiring).
            return snapshot
        try:
            found = self._template_loader(story_id, burst.TEMPLATES)
        except Exception as exc:  # noqa: BLE001 - fail closed, unnamed
            raise AdjudicationRefusal(
                RefusalKind.MISSING_STATE,
                "a creature of the story could not be read, so whether its trait "
                "changes this fall's save is unknown",
            ) from exc
        burst.fall(found, mover, tokens, document, records)
        return snapshot

    def _aura_savers(
        self,
        proposal: RollProposal,
        sheet: TurnCharacter,
        subjects: dict[tuple[str, str], TurnSubject],
        dropped: set[tuple[str, str]] | None = None,
    ) -> list[tuple[str, str]]:
        """Every subject whose save in *proposal* an external aura could
        change: the saves it forces (:meth:`savers`) and the zero-HP saves it
        could bring (:func:`.bystanders.zero_hp_savers`). *dropped*: subjects
        an earlier operation of the Turn could drop to 0, whose ``begin_turn``
        may then bring a death save the Turn's reading can't show."""
        forced = self._adapter.savers(
            proposal, *_resolver_of(proposal, sheet, subjects)
        )
        more = bystanders.zero_hp_savers(
            proposal, *_resolver_of(proposal, sheet, subjects)
        )
        ref = proposal.subject
        if proposal.operation == "begin_turn" and ref is not None:
            key = (ref.kind, str(ref.subject_id))
            mine = key == ("character", str(sheet.subject_id))
            subject: TurnSubject | None = sheet if mine else subjects.get(key)
            # A creature that dies at 0 Hit Points makes no death save, nor
            # one whose Regeneration settles its 0 (a Troll).
            saves_dying = (
                isinstance(subject, TurnCharacter)
                or (
                    isinstance(subject, TurnCreature)
                    and (treatment := subject.stored.state.zero_hit_point_treatment)
                    is not None
                    and treatment.as_character
                )
            ) and not damage.settles_at_turn_start(subject)
            if key in (dropped or set()) and saves_dying:
                more.append(key)
        return forced + [k for k in dict.fromkeys(more) if k not in forced]

    def _load_bounded(
        self,
        story_id: UUID,
        sheet: TurnCharacter,
        proposals: list[RollProposal],
        subjects: dict[tuple[str, str], TurnSubject],
    ) -> None:
        """Add every subject of the story holding an effect bounded by an
        edge subject's turn (contract G2), so the edge can end it with the
        same recheck as any other subject."""
        for proposal in proposals:
            if proposal.operation not in _EDGE_OPERATIONS or proposal.subject is None:
                continue
            if self._bounded_loader is None:
                raise AdjudicationRefusal(
                    RefusalKind.MISSING_STATE,
                    "no reader of turn-bounded effects is wired, so an edge cannot "
                    "end them",
                )
            for holder in self._bounded_loader(story_id, proposal.subject):
                key = (
                    "creature" if isinstance(holder, TurnCreature) else "character",
                    str(holder.subject_id),
                )
                if key != ("character", str(sheet.sheet_id)):
                    subjects.setdefault(key, holder)

    def _load_coordination(
        self, story_id: UUID, proposals: list[RollProposal]
    ) -> StoredCoordination | None:
        """The story's actor-turn coordination, read once when a proposal is
        an actor-turn edge (contract G1)."""
        if not proposals:
            return None
        if not any(_coordinated(p) for p in proposals):
            if self._coordination_loader is not None:
                return self._coordination_loader(story_id)
            return None
        if self._coordination_loader is None:
            raise AdjudicationRefusal(
                RefusalKind.MISSING_STATE,
                "no turn-coordination reader is wired, so an actor-turn edge "
                "cannot be applied",
            )
        return self._coordination_loader(story_id)

    # -----------------------------------------------------------------------
    # Prompt rendering
    # -----------------------------------------------------------------------

    def _render(
        self,
        built_context: AssembledContext,
        scene: str | None = None,
        gamemaster_map: str | None = None,
    ) -> ProviderCallRequest:
        """Render AssembledContext into a ProviderCallRequest.

        Stable-prefix blocks are shared with the Planner/Writer for cache reuse.
        System blocks: adjudication pass contract + active mode contract.
        """
        ttl = TTL_EXTENDED if self._config.extended_ttl else TTL_DEFAULT
        rendered_blocks: list[RenderedBlock] = list(
            render_stable_prefix_blocks(built_context.stable_prefix, ttl)
        )

        ledger_text = built_context.pass_forward_ledger.render()
        if ledger_text:
            rendered_blocks.append(RenderedBlock(text=ledger_text))
        if scene:
            # After the shared stable prefix, which it never changes.
            rendered_blocks.append(RenderedBlock(text=scene))
        if gamemaster_map:
            # The map as it truly is (issue #211 M2b3c1): the GameMaster's
            # alone, never in the ledger the Writer shares.
            rendered_blocks.append(RenderedBlock(text=gamemaster_map))

        vs = built_context.volatile_suffix
        for turn in vs.recent_turns:
            rendered_blocks.append(
                RenderedBlock(
                    text=(
                        f"Player: {turn.user_input}\n"
                        f"Narrator: {turn.assistant_output}"
                    )
                )
            )
        rendered_blocks.append(
            RenderedBlock(
                text=(
                    f"Player: {vs.current_input}\n"
                    f"[Intent: {vs.classified_intent.intent_type.value}]"
                )
            )
        )

        return ProviderCallRequest(
            pass_id=PipelinePassId.RPG_ADJUDICATION,
            system_blocks=[
                RenderedBlock(text=self._system_prompt),
                RenderedBlock(text=built_context.stable_prefix.system_prompt),
            ],
            rendered_blocks=rendered_blocks,
            max_output_tokens=ADJUDICATION_MAX_TOKENS,
            tool_definitions=[_ADJUDICATION_TOOL_DEF],
            forced_tool_name=PRODUCE_ADJUDICATION_PROPOSALS_TOOL_NAME,
        )
