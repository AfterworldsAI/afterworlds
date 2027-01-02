"""Action-resolution steps: the sequence dice source and its snapshots.

CRD Issue 15b. A turn's operations are resolved by the same 15c code whoever
rolls. :class:`SequenceDice` is the dice source an adjudicating turn and an
action-resolution sequence give that code. For each described die
(:func:`.dice.request`) it builds the structured
:class:`~afterworlds.models.rpg.RollInstructionSnapshot`, then:

* serves a die the sequence already accepted, after checking the instruction
  it rebuilds equals the stored one (a mismatch is an integrity failure,
  never a silent replacement);
* serves the Sojourner's validated submission for the pending die;
* pauses (:class:`~.models.PlayerInputRequired`) when the die is the acting
  character's to roll and the story's dice are player-rolled;
* otherwise rolls it with the backend dice service, as an AI or hidden step.

Result-triggered decisions (:func:`.dice.decide`) are served or paused the same
way. Identities are deterministic per sequence and operation
(:mod:`.ids`), so an operation computed again yields the same instruction,
decision options and effects.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field, replace
from typing import Any
from uuid import UUID

from afterworlds.models.enums import (
    DiceSelectionRule,
    ModifierVisibility,
    ResolvedStepKind,
    RollAdjustmentTiming,
    RollContribution,
    RollVisibility,
    RpgInteractionPhase,
)
from afterworlds.models.rpg import (
    ContestLinkage,
    ContestResolution,
    DiceResult,
    MechanicalDecisionOption,
    MechanicalDecisionOptionSnapshot,
    MechanicalDecisionSnapshot,
    NaturalOutcome,
    PendingMechanicalDecisionView,
    PlayerAdjustmentOptionView,
    PlayerModifierView,
    PlayerRollInstructionView,
    PlayerRollTermView,
    RerollLink,
    ResolvedAdjudicationRecord,
    RollAdjustmentOption,
    RollInstructionSnapshot,
    RollModifierComponent,
    RollProposal,
    SequenceProgressView,
    SheetEffect,
    SubjectRef,
    WriterAdjudicationView,
)
from afterworlds.pipeline.rpg import ids, reaction_choices, rerolls
from afterworlds.pipeline.rpg.dice import (
    DecisionOption,
    DecisionRequest,
    DiceService,
    RollRequest,
    modifier_total,
    parse_expression,
    term_of,
)
from afterworlds.pipeline.rpg.models import (
    ActionSequenceIntegrityError,
    GameMasterDecisionRequired,
    PlayerInputRequired,
    PreflightGapError,
)
from afterworlds.pipeline.rpg.reaction_choices import Responder, Taken
from afterworlds.pipeline.rpg.rerolls import Holder

#: The GameMaster's answer that a Reaction triggered "while holding a
#: weapon" has no weapon established in hand (#231 M1): no trigger, nothing
#: spent, recorded as itself (never a decline).
INAPPLICABLE = "inapplicable"

#: Whether the Turn being checked can ask a post-roll decision (an
#: action-resolution sequence can persist one). Set by the preflight around
#: each operation's checks; a Reaction plan bound where it is False would
#: fail after its die, so the hold stays before it.
_DECIDING: ContextVar[bool] = ContextVar("post_roll_decisions", default=True)


@contextmanager
def deciding(possible: bool) -> Iterator[None]:
    """Check operations knowing whether post-roll decisions can be asked."""
    token = _DECIDING.set(possible)
    try:
        yield
    finally:
        _DECIDING.reset(token)


def can_decide() -> bool:
    """Whether a Reaction found while checking may be asked after its die
    (:func:`deciding`); otherwise it keeps its pre-die hold."""
    return _DECIDING.get()


__all__ = [
    "INAPPLICABLE",
    "can_decide",
    "deciding",
    "AcceptedDecision",
    "AcceptedRoll",
    "NewStep",
    "SequenceDice",
    "MoveContinuation",
    "SequenceStart",
    "decision_view",
    "roll_view",
]


def _signed(value: int) -> str:
    return f"+ {value}" if value >= 0 else f"- {-value}"


def build_snapshot(
    expression: str,
    request: RollRequest,
    *,
    sequence_id: UUID,
    operation: int,
    die: int,
    revision: int,
) -> RollInstructionSnapshot:
    """The structured instruction of one described die, with identities
    derived from its place in the sequence."""
    base = f"{operation}:{die}"
    term = term_of(expression, ids.derived(sequence_id, f"term:{base}:0"))
    modifiers = tuple(
        RollModifierComponent(
            modifier_id=ids.derived(sequence_id, f"modifier:{base}:{i}"),
            label=label,
            value=value,
            visibility=ModifierVisibility.PLAYER_VISIBLE,
            source_kind="rule",
            source_reference=source,
        )
        for i, (label, value, source) in enumerate(request.modifiers)
        if value
    )
    kind, subject = request.roller
    contest = request.contest
    snapshot = RollInstructionSnapshot(
        instruction_id=ids.derived(sequence_id, f"instruction:{base}"),
        instruction_revision=revision,
        purpose=request.purpose,
        terms=(term,),
        modifier_components=modifiers,
        display_label=request.label,
        dc=request.dc,
        source_rule_refs=request.source_refs,
        adjustment_options=tuple(
            RollAdjustmentOption(
                option_id=option_id,
                ability_id=ability_id,
                timing=timing,
                player_visible_label=label,
            )
            for timing, offered in (
                (RollAdjustmentTiming.PRE_ROLL, request.options),
                (RollAdjustmentTiming.POST_ROLL_BEFORE_OUTCOME, request.post_roll),
            )
            for option_id, ability_id, label in offered
        ),
        sequence_id=sequence_id,
        step_id=ids.derived(sequence_id, f"step:{base}"),
        roller=SubjectRef(kind=kind, subject_id=UUID(subject)),  # type: ignore[arg-type]
        operation_index=operation,
        die_index=die,
        natural_outcomes=tuple(
            NaturalOutcome(face=face, outcome=outcome)  # type: ignore[arg-type]
            for face, outcome in request.naturals
        ),
        critical_on_success=request.critical_on_success,
        contest=_linkage(contest, request, sequence_id, operation, die),
        faces_counted=request.faces_counted,
        display_expression="",
    )
    return snapshot.model_copy(
        update={"display_expression": player_expression(snapshot)}
    )


def _linkage(
    contest: object,
    request: RollRequest,
    sequence_id: UUID,
    operation: int,
    die: int,
) -> ContestLinkage | None:
    """A contest participant's backend-only linkage; the first participant's
    carries the counterpart's instruction, frozen now (Group 17)."""
    if not isinstance(contest, ContestLinkage):
        return None
    if request.counterpart is None:
        return contest
    expression, counterpart = request.counterpart
    frozen = build_snapshot(
        expression,
        counterpart,
        sequence_id=sequence_id,
        operation=operation,
        die=die + 1,
        revision=1,
    )
    return contest.model_copy(update={"counterpart_instruction": frozen})


#: The ``kind`` of a GameMaster's question that is a companion's own choice
#: (#231 M2, K-06), not a Reaction (``caller.ReactionQuestion``).
CHOICE = "choice"


def gamemaster_choice(described: DecisionRequest) -> dict[str, object]:
    """The engine's facts of a classed companion's choice, for the
    GameMaster (``caller.ChoiceQuestion`` less its number): whose it is, what
    is asked and the options it offers, by id. Never the Sojourner's."""
    kind, subject_id = described.decider
    return {
        "kind": CHOICE,
        "subject": {"kind": kind, "subject_id": subject_id},
        "prompt": described.prompt,
        "options": [
            {"option_id": o.option_id, "label": o.label} for o in described.options
        ],
    }


def build_decision(
    described: DecisionRequest,
    *,
    sequence_id: UUID,
    operation: int,
    index: int,
    gamemaster: bool = False,
) -> MechanicalDecisionSnapshot:
    base = f"{operation}:{index}"
    return MechanicalDecisionSnapshot(
        chooser="gamemaster" if gamemaster else "sojourner",
        decision_id=ids.derived(sequence_id, f"decision:{base}"),
        decision_revision=1,
        prompt=described.prompt,
        options=tuple(
            MechanicalDecisionOptionSnapshot(
                option_id=o.option_id,
                player_visible_label=o.label,
                source_rule_ref=(
                    described.source_refs[0] if described.source_refs else None
                ),
                provisional_effects_json=json.dumps(
                    [e.model_dump(mode="json") for e in o.effects], sort_keys=True
                ),
                route=o.route,
            )
            for o in described.options
        ),
        source_rule_refs=described.source_refs,
        sequence_id=sequence_id,
        step_id=ids.derived(sequence_id, f"decision-step:{base}"),
    )


def _reproduces(
    stored: MechanicalDecisionSnapshot, built: MechanicalDecisionSnapshot
) -> bool:
    """*stored* is the question *built* asks now, or that question as a
    sequence stored it under the reroll's or Retaliation's earlier wording
    (kept as stored)."""
    from afterworlds.pipeline.rpg import retaliation

    return (
        rerolls.reproduces(stored.prompt, built.prompt)
        or retaliation.reproduces(stored.prompt, built.prompt)
    ) and stored == (built.model_copy(update={"prompt": stored.prompt}))


@dataclass(frozen=True)
class AcceptedRoll:
    """A validated roll for the pending die: the stored snapshot it was
    validated against, the dice it yields, and its provenance."""

    snapshot: RollInstructionSnapshot
    result: DiceResult
    kind: ResolvedStepKind
    pending_roll_request_id: UUID | None = None
    #: ``{term_id: values}`` when raw values were supplied.
    raw_values: dict[str, list[int]] | None = None
    reported_aggregate: int | None = None
    source: str = "backend_dice_service"
    #: On a contest-completing roll: the combined result (Group 17).
    contest_resolution: ContestResolution | None = None


@dataclass(frozen=True)
class AcceptedDecision:
    snapshot: MechanicalDecisionSnapshot
    option_id: str
    operation: int
    index: int
    #: A contest's resolution, when keeping a die after a post-roll question
    #: completed it (ADR-015b Group 3 post-roll amendment).
    contest_resolution: ContestResolution | None = None


@dataclass(frozen=True)
class NewStep:
    """A step accepted in this run, in the order it happened."""

    roll: AcceptedRoll | None = None
    decision: AcceptedDecision | None = None

    @property
    def operation(self) -> int:
        if self.roll is not None:
            return self.roll.snapshot.operation_index
        assert self.decision is not None
        return self.decision.operation


@dataclass
class SequenceDice:
    """The dice and decision source of an adjudicating turn or sequence.

    ``rolls``/``decisions`` are what the sequence already accepted, by
    operation, in order. ``accept`` is the pending die's validated roll, or
    the pending decision's choice. ``revisions`` holds each adjusted
    instruction's current revision.
    """

    backend: DiceService
    sequence_id: UUID
    actor: tuple[str, str]
    player_rolls: bool
    rolls: dict[int, list[AcceptedRoll]] = field(default_factory=dict)
    decisions: dict[int, list[AcceptedDecision]] = field(default_factory=dict)
    accept: AcceptedRoll | AcceptedDecision | None = None
    revisions: dict[str, int] = field(default_factory=dict)
    new_steps: list[NewStep] = field(default_factory=list)
    #: How many of ``new_steps`` are already in ``rolls``/``decisions`` (a
    #: :meth:`restarted` run serves them as accepted): each is folded once.
    _folded: int = 0
    #: Who may reroll a die once it shows (CRD Issue 15d; ADR-015b Group 3
    #: post-roll amendment), bound per operation from the state it resolves
    #: against (:func:`.rerolls.bind`). ``None`` until bound: a character's
    #: die then fails closed rather than skip a reroll it may be owed.
    holders: dict[tuple[str, str], Holder] | None = None
    #: Heroic Inspiration expended, by operation: the operation's record
    #: carries these effects (its own sheet effects, applied at delivery).
    spent_effects: dict[int, list[SheetEffect]] = field(default_factory=dict)
    #: Each reroll taken, by operation: the record's provenance carries them.
    rerolled: dict[int, list[dict[str, object]]] = field(default_factory=dict)
    #: The operation's post-roll Reaction responders (#231 M1), bound before
    #: its dice (:func:`.reaction_choices` contract); none by default.
    responders: tuple[Responder, ...] = ()
    #: Each Reaction taken, by operation: its record carries the spend.
    taken: dict[int, list[Taken]] = field(default_factory=dict)
    #: Whether the GameMaster can be asked here (the adjudication pass, which
    #: holds the provider). Elsewhere a GameMaster's question is a preflight
    #: gap: advancement calls no provider (ADR-015b 15b-20).
    gamemaster: bool = False
    #: #231 M2 (K-06): the classed companions the GameMaster runs among the
    #: Turn's subjects, whose choices :meth:`decide` asks the GameMaster.
    #: Empty (a resumed sequence): such a choice fails closed.
    gamemaster_runs: frozenset[tuple[str, str]] = frozenset()
    #: Every answer to a Reaction question, by operation (take, decline,
    #: inapplicable): its record's provenance carries them.
    answers: dict[int, list[dict[str, object]]] = field(default_factory=dict)
    #: Holders whose Reaction this run took, across operations: one each.
    _reacted: set[tuple[str, str]] = field(default_factory=set)
    #: The die served last in the operation, as it stands, and whether it is
    #: hidden: the one a Reaction answers (:meth:`react`).
    _last: tuple[RollInstructionSnapshot, DiceResult, bool] | None = None
    _operation: int = -1
    _hidden: bool = False
    _die: int = 0
    _decision: int = 0
    #: The next of the operation's accepted rolls, in the order drawn (a
    #: reroll is drawn between its die and the next one).
    _cursor: int = 0
    #: Holders who expended Heroic Inspiration in the current operation. A
    #: later operation's holders are bound from state with that expenditure
    #: applied (:func:`.rerolls.bind`), so one regained meanwhile (a Long
    #: Rest's Resourceful) is offered again (#251).
    _spent: set[tuple[str, str]] = field(default_factory=set)
    #: This run's dice of the current operation: ``die -> (snapshot, dice)``.
    _served: dict[int, tuple[RollInstructionSnapshot, DiceResult]] = field(
        default_factory=dict
    )
    #: Each contest's one combined resolution, accepted or new.
    _resolutions: dict[UUID, ContestResolution] = field(default_factory=dict)

    @property
    def operation_hidden(self) -> bool:
        """Whether the operation resolving now is hidden from the player."""
        return self._hidden

    @contextmanager
    def operation(self, index: int, hidden: bool) -> Iterator[None]:
        """Resolve operation *index* (its dice, decisions and identities)."""
        self._operation, self._hidden = index, hidden
        self._die = self._decision = self._cursor = 0
        self._served = {}
        self._spent = set()
        self._last = None
        with ids.scoped(ids.derived(self.sequence_id, f"operation:{index}")):
            yield

    def roll(self, expression: str) -> DiceResult:
        raise ActionSequenceIntegrityError(
            f"an undescribed {expression} roll in a turn's resolution: every die "
            "is a described request"
        )

    def roll_described(self, expression: str, request: RollRequest) -> DiceResult:
        op, die = self._operation, self._die
        self._die += 1
        hidden = self._hidden or request.hidden
        request = self._announced(expression, request, hidden)
        snapshot = build_snapshot(
            expression,
            request,
            sequence_id=self.sequence_id,
            operation=op,
            die=die,
            revision=self.revisions.get(f"{op}:{die}", 1),
        )
        frozen = self._frozen(die)
        if frozen is not None and frozen != snapshot:
            raise ActionSequenceIntegrityError(
                "a contest participant's instruction is not the one frozen when "
                "the contest was created"
            )
        result, last = self._draw(expression, request, snapshot)
        result, last = self._post_roll(request, snapshot, result, last, hidden)
        result, last = self._reactions(request, snapshot, result, last, hidden)
        if last is not None:
            # The die's final step was taken in this run: a contest it
            # completes is resolved on the result as it now stands, and the
            # resolution rides on that step (ADR-015b Group 17; Group 3
            # post-roll amendment).
            resolution = self._resolution(die, snapshot, result)
            if resolution is not None:
                self._resolutions[resolution.contest_id] = resolution
                self._attach(last, resolution)
        return self._serve(die, snapshot, result)

    def announced(self, expression: str, request: RollRequest) -> RollRequest:
        """*request* as a shown die of this run is described, its post-roll
        options included: for a die accepted before the run draws it (a
        move's fall)."""
        return self._announced(expression, request, self._hidden or request.hidden)

    def _announced(
        self, expression: str, request: RollRequest, hidden: bool
    ) -> RollRequest:
        """*request* and any frozen counterpart with the post-roll options
        their rollers hold now (:func:`.rerolls.announce`)."""
        rollers = [request.roller]
        if request.counterpart is not None:
            rollers.append(request.counterpart[1].roller)
        if self.holders is None and any(k == "character" for k, _ in rollers):
            raise ActionSequenceIntegrityError(
                "a character's die was described before its operation bound "
                "who may reroll (rerolls.bind)"
            )
        holders = self.holders or {}
        request = rerolls.announce(
            request,
            holders.get(request.roller),
            parse_expression(expression)[1],
            heroic_left=request.roller not in self._spent,
            hidden=hidden,
        )
        if request.counterpart is None:
            return request
        expr, other = request.counterpart
        announced = rerolls.announce(
            other,
            holders.get(other.roller),
            parse_expression(expr)[1],
            heroic_left=other.roller not in self._spent,
            hidden=self._hidden or other.hidden,
        )
        return replace(request, counterpart=(expr, announced))

    def _draw(
        self, expression: str, request: RollRequest, snapshot: RollInstructionSnapshot
    ) -> tuple[DiceResult, int | None]:
        """The die *snapshot* describes: already accepted, the Sojourner's
        submission, a pause for it, or the backend's. Returns its dice and,
        when taken in this run (drawn or submitted), its index in
        ``new_steps``."""
        op = self._operation
        done = self.rolls.get(op, [])
        position = self._cursor
        self._cursor += 1
        if position < len(done):
            if done[position].snapshot != snapshot:
                raise ActionSequenceIntegrityError(
                    "an accepted roll's instruction is not reproduced by the "
                    "current state"
                )
            accepted = done[position].contest_resolution
            if accepted is not None:
                self._resolutions[accepted.contest_id] = accepted
            return done[position].result, None
        accept = self.accept
        if (
            isinstance(accept, AcceptedRoll)
            and accept.snapshot.operation_index == op
            and accept.snapshot.die_index == snapshot.die_index
        ):
            if accept.snapshot != snapshot:
                raise ActionSequenceIntegrityError(
                    "the pending instruction is not reproduced by the current state"
                )
            self._record(NewStep(roll=accept))
            return accept.result, len(self.new_steps) - 1
        if self.player_owned(request):
            raise PlayerInputRequired(roll=snapshot)
        result = self.backend.roll(expression)
        hidden = self._hidden or request.hidden
        kind = ResolvedStepKind.HIDDEN_ROLL if hidden else ResolvedStepKind.AI_ROLL
        self._record(NewStep(roll=AcceptedRoll(snapshot, result, kind)))
        return result, len(self.new_steps) - 1

    def _post_roll(
        self,
        request: RollRequest,
        snapshot: RollInstructionSnapshot,
        result: DiceResult,
        last: int | None,
        hidden: bool,
    ) -> tuple[DiceResult, int | None]:
        """Rerolls the roller takes now that the die shows, before anything
        uses it (CRD Issue 15d; ADR-015b Group 3 post-roll amendment): a shown
        roll asks, on the holder's turn or off it; a hidden one takes Luck and
        spends Heroic Inspiration only under the standing preference. Each
        reroll is a described die of the same operation; the pool keeps the
        new die in place of the old and selects its kept die again. Once a die
        is rerolled, only that die may be rerolled again, by another ability.
        Returns the dice as they now stand and the index of the run's step
        that settled them, if any."""
        holder = (self.holders or {}).get(request.roller)
        offered = frozenset(o[0] for o in request.post_roll)
        if holder is None or not offered:
            return result, last
        op, die = snapshot.operation_index, snapshot.die_index
        term = snapshot.terms[0]
        values = tuple(result.raw_rolls)
        if not values:
            if term.count != 1:
                raise ActionSequenceIntegrityError(
                    "a pool a reroll may follow was accepted without its faces"
                )
            values = (result.chosen,)
        used: set[str] = set()
        chosen = result.chosen
        attempt = 0
        only: int | None = None
        while True:
            found = rerolls.choices(
                holder, snapshot.purpose, term, values, offered - used, only
            )
            if not found:
                break
            if hidden:
                pick = rerolls.automatic(found, holder, snapshot.purpose, term.sides)
            else:
                before = len(self.new_steps)
                option = self.decide(
                    rerolls.decision(
                        holder, snapshot.display_label, term, values, found
                    )
                )
                last = before if len(self.new_steps) > before else None
                pick = next((c for c in found if c.option_id == option), None)
                if pick is None and option != rerolls.KEEP:
                    raise ActionSequenceIntegrityError(
                        f"{option!r} is not a reroll this die offered"
                    )
            if pick is None:
                break
            attempt += 1
            expression, described = rerolls.reroll_request(request, pick, term.sides)
            again = build_snapshot(
                expression,
                described,
                sequence_id=self.sequence_id,
                operation=op,
                die=rerolls.REROLL_STRIDE * attempt + die,
                revision=1,
            ).model_copy(
                update={
                    "reroll": RerollLink(
                        rerolls_step_id=snapshot.step_id,
                        position=pick.position,
                        ability_id=pick.ability,
                    )
                }
            )
            new, last = self._draw(expression, described, again)
            face = new.raw_rolls[0] if new.raw_rolls else new.chosen
            # The die it replaced, kept on the record: a run that never pauses
            # has no ledger to hold it (a hidden reroll, an unasked one).
            self.rerolled.setdefault(op, []).append(
                {
                    "die": die,
                    "position": pick.position,
                    "ability": pick.ability,
                    "replaced": values[pick.position],
                    "face": face,
                }
            )
            values, chosen = rerolls.compose(term, values, pick.position, face)
            used.add(pick.ability)
            only = pick.position
            if pick.ability == rerolls.HEROIC:
                self._spent.add(holder.subject)
                self.spent_effects.setdefault(op, []).append(rerolls.spend(holder))
        if attempt == 0:
            return result, last
        return (
            DiceResult(expression=result.expression, raw_rolls=values, chosen=chosen),
            last,
        )

    def _reactions(
        self,
        request: RollRequest,
        snapshot: RollInstructionSnapshot,
        result: DiceResult,
        last: int | None,
        hidden: bool,
    ) -> tuple[DiceResult, int | None]:
        """Each bound responder that can answer this die, once the roller's
        rerolls settled (#231 M1, :mod:`.reaction_choices`): its chooser takes
        or declines. A take adds its amount to the total (never the die) and
        is kept for the record (:meth:`claim_reactions`). The Sojourner is
        asked on a shown roll only; a hidden one keeps the use (standing
        default, as hidden Initiative never asks). The GameMaster is asked
        in the same adjudication (:meth:`decide_gm`)."""
        # A contest participant's die is answered before the contest is
        # compared (``roll_described``), so its resolution reads the bonus.
        faces = tuple(result.raw_rolls) or (result.chosen,)
        self._last = (snapshot, result, hidden)
        for responder in self.responders:
            if not responder.answers(snapshot.purpose, request.roller):
                continue
            take = reaction_choices.option_id(responder)
            response = responder.response
            source = (response.source_ref,)
            total = _total(snapshot, result)
            before = len(self.new_steps)
            taken = self.react(
                responder,
                gamemaster=DecisionRequest(
                    decider=("gamemaster", ""),
                    prompt=reaction_choices.gamemaster_prompt(
                        responder,
                        snapshot.display_label,
                        request.roller,
                        faces,
                        total,
                        snapshot.dc,
                    ),
                    options=(
                        DecisionOption(take, f"Take {response.entry}", ()),
                        DecisionOption(reaction_choices.DECLINE, "Decline", ()),
                    ),
                    source_refs=source,
                    question=reaction_choices.question(
                        responder,
                        snapshot.display_label,
                        request.roller,
                        faces,
                        total,
                        snapshot.dc,
                    ),
                ),
                player=DecisionRequest(
                    decider=responder.chooser or ("gamemaster", ""),
                    prompt=reaction_choices.player_prompt(
                        responder, snapshot.display_label, faces
                    ),
                    options=(
                        DecisionOption(
                            take,
                            f"Use {response.entry} (+{response.amount})",
                            responder.spend,
                        ),
                        DecisionOption(
                            reaction_choices.DECLINE, "Keep the roll as it is", ()
                        ),
                    ),
                    source_refs=source,
                ),
            )
            if len(self.new_steps) > before:
                last = before
            if taken:
                result = result.model_copy(
                    update={"bonus": result.bonus + response.amount}
                )
                self._last = (snapshot, result, hidden)
        return result, last

    def react(
        self,
        responder: Responder,
        *,
        gamemaster: DecisionRequest,
        player: DecisionRequest,
        die: int | None = None,
    ) -> bool:
        """Whether *responder* takes its Reaction on the die that stands now
        (#231 M1): the shared ask-and-record path of every post-roll
        Reaction (Burst of Ingenuity here, Parry from
        :func:`.hit_reactions.parried`). The caller applies what a take does
        (a roll bonus, an AC bonus); this records it.

        * A holder that already reacted in this run is not asked again.
        * The GameMaster's choice (``chooser is None``) is asked with
          *gamemaster*, given its typed question (``caller.ReactionQuestion``
          less its number) when the caller has none. A Reaction triggered
          "while holding a weapon" is attested on that question: the
          GameMaster may answer :data:`INAPPLICABLE`, recorded as itself.
        * The Sojourner's (their familiar's) is asked with *player* on a shown
          roll; a hidden one keeps the use, unasked.

        A take is kept for the record (:meth:`claim_reactions`); every answer
        is on its provenance (``reaction_decisions``). *die*: the die it
        answers, by default the one served last."""
        if responder.holder in self._reacted:
            return False
        if self._last is None:
            raise ActionSequenceIntegrityError("a Reaction was asked before any die")
        snapshot, result, hidden = self._last
        index = snapshot.die_index if die is None else die
        take = reaction_choices.option_id(responder)
        weapons = _held_weapon(responder)
        if responder.chooser is None:
            described = gamemaster
            if weapons is not None and INAPPLICABLE not in {
                o.option_id for o in described.options
            }:
                described = replace(
                    described,
                    options=(
                        *described.options,
                        DecisionOption(
                            INAPPLICABLE, "Not established as holding a weapon", ()
                        ),
                    ),
                )
            described = replace(
                described,
                question=_canonical(
                    _question(responder, snapshot, result, weapons)
                    if described.question is None
                    else described.question
                ),
            )
            option = self.decide_gm(described)
            allowed = {o.option_id for o in described.options}
        elif hidden:
            option = reaction_choices.DECLINE
            allowed = {option}
        else:
            option = self.decide(player)
            allowed = {o.option_id for o in player.options}
        if option not in allowed:
            raise ActionSequenceIntegrityError(
                f"{option!r} is not an answer this Reaction offered"
            )
        decision = (
            "take"
            if option == take
            else "inapplicable" if option == INAPPLICABLE else "decline"
        )
        self.answers.setdefault(snapshot.operation_index, []).append(
            {
                "holder": {"kind": responder.holder[0], "id": responder.holder[1]},
                "entry": responder.response.entry,
                "source": responder.response.source_ref,
                "die": index,
                "decision": decision,
                "chooser": "gamemaster" if responder.chooser is None else "player",
                "asked": not (hidden and responder.chooser is not None),
            }
        )
        if decision != "take":
            return False
        self._reacted.add(responder.holder)
        self.taken.setdefault(snapshot.operation_index, []).append(
            Taken(responder, index, responder.response.amount)
        )
        return True

    def renew(self, holders: Iterable[tuple[str, str]]) -> None:
        """*holders* may react again in this run: a turn start renewed their
        Reaction ("until the start of your next turn"; a typed per-turn
        holder's on every turn). The caller walks the Turn's records in
        order, so a take after the renewal is seen again from its record."""
        self._reacted.difference_update(holders)

    def claim_reactions(self, record: Any, operation: int) -> Any:
        """*record* (a ``ResolvedAdjudicationRecord``) carrying *operation*'s
        takes: each holder's Reaction (``reactions_taken``), its use spent
        (sheet effects) and the bonus on the provenance (``reactions``)."""
        taken = self.taken.pop(operation, [])
        answers = self.answers.pop(operation, [])
        if not taken and not answers:
            return record
        provenance = json.loads(record.modifiers_json or "{}")
        if answers:
            provenance["reaction_decisions"] = answers
        if not taken:
            return record.model_copy(
                update={"modifiers_json": json.dumps(provenance, sort_keys=True)}
            )
        provenance["reactions"] = [
            {
                "holder": {"kind": t.responder.holder[0], "id": t.responder.holder[1]},
                "entry": t.responder.response.entry,
                "source": t.responder.response.source_ref,
                "die": t.die,
                "added": t.amount,
                "response": _kind(t.responder),
                "chooser": "gamemaster" if t.responder.chooser is None else "player",
            }
            for t in taken
        ]
        return record.model_copy(
            update={
                "sheet_effects": (
                    *record.sheet_effects,
                    *(e for t in taken for e in t.responder.spend),
                ),
                "reactions_taken": (
                    *record.reactions_taken,
                    *(
                        SubjectRef(
                            kind=t.responder.holder[0],  # type: ignore[arg-type]
                            subject_id=UUID(t.responder.holder[1]),
                        )
                        for t in taken
                    ),
                ),
                "modifiers_json": json.dumps(provenance, sort_keys=True),
            }
        )

    def restarted(self, answer: AcceptedDecision) -> SequenceDice:
        """This run's dice resolved again with the GameMaster's *answer*: every
        step it took is served as accepted (snapshots checked, nothing drawn
        twice) and kept as this run's, and *answer* is taken where it was
        asked (15b-44)."""
        rolls = {op: list(v) for op, v in self.rolls.items()}
        decisions = {op: list(v) for op, v in self.decisions.items()}
        # Only the steps taken since the last restart: earlier ones are
        # already accepted here (a second GameMaster ask in one run).
        for step in self.new_steps[self._folded :]:
            if step.roll is not None:
                rolls.setdefault(step.roll.snapshot.operation_index, []).append(
                    step.roll
                )
            else:
                assert step.decision is not None  # noqa: S101 - one or the other
                decisions.setdefault(step.decision.operation, []).append(step.decision)
        return SequenceDice(
            backend=self.backend,
            sequence_id=self.sequence_id,
            actor=self.actor,
            player_rolls=self.player_rolls,
            rolls=rolls,
            decisions=decisions,
            accept=answer,
            revisions=dict(self.revisions),
            new_steps=list(self.new_steps),
            _folded=len(self.new_steps),
            gamemaster=self.gamemaster,
            gamemaster_runs=self.gamemaster_runs,
        )

    def unclaimed(self, paused: bool = False) -> None:
        """Fail a run whose Heroic Inspiration expenditure, reroll or Reaction
        no record took (:func:`.rerolls.claim`, :meth:`claim_reactions`): a
        reroll or a Reaction is never free or unrecorded by omission. When the
        run *paused*, the paused operation has no record yet; each is taken
        again when it completes."""
        open_op = self._operation if paused else None
        if any(
            v
            for taken in (self.spent_effects, self.rerolled, self.taken, self.answers)
            for op, v in taken.items()
            if op != open_op
        ):
            raise ActionSequenceIntegrityError(
                "a reroll, Heroic Inspiration expenditure or Reaction was taken by "
                "an operation whose record does not carry it"
            )

    def _attach(self, index: int, resolution: ContestResolution) -> None:
        """Carry a contest's resolution on the run's step that completed it."""
        step = self.new_steps[index]
        if step.roll is not None:
            roll = replace(step.roll, contest_resolution=resolution)
            self.new_steps[index] = NewStep(roll=roll)
        else:
            assert step.decision is not None  # noqa: S101 - one or the other
            decision = replace(step.decision, contest_resolution=resolution)
            self.new_steps[index] = NewStep(decision=decision)

    def contest_resolution(self, contest_id: UUID) -> ContestResolution | None:
        """The contest's combined resolution as its completing event holds it
        (the participants' actual steps): the one the record reuses."""
        return self._resolutions.get(contest_id)

    def _serve(
        self, die: int, snapshot: RollInstructionSnapshot, result: DiceResult
    ) -> DiceResult:
        self._served[die] = (snapshot, result)
        return result

    def _frozen(self, die: int) -> RollInstructionSnapshot | None:
        """The instruction a contest's first participant froze for this die."""
        earlier = self._served.get(die - 1)
        if earlier is None or earlier[0].contest is None:
            return None
        return earlier[0].contest.counterpart_instruction

    def _resolution(
        self, die: int, snapshot: RollInstructionSnapshot, result: DiceResult
    ) -> ContestResolution | None:
        """The contest's combined result, when this die completes one: both
        authoritative totals compared once (Group 17)."""
        from afterworlds.pipeline.rpg.contests import compare

        if snapshot.contest is None or snapshot.contest.counterpart_instruction:
            return None
        first = self._served.get(die - 1)
        if first is None or first[0].contest is None:
            raise ActionSequenceIntegrityError("a contest lost its first participant")
        before, dice_before = first
        assert before.contest is not None
        return compare(
            snapshot.contest.contest_id,
            (before.roller, before.step_id, _total(before, dice_before)),
            (snapshot.roller, snapshot.step_id, _total(snapshot, result)),
            before.contest.certificate,
        )

    def answered(self, op: int, ref: str | None = None) -> bool:
        """Whether operation *op* has a decision the Sojourner already
        answered, or answers now: a delivered operation's question is asked
        again only to replay that answer (ADR-015b 15b-50). With *ref*, only
        a decision resting on that rule counts (an operation's earlier
        questions, a reroll's say, are not that one)."""
        accept = self.accept
        found = [*self.decisions.get(op, ())]
        if isinstance(accept, AcceptedDecision) and accept.operation == op:
            found.append(accept)
        return any(ref is None or ref in d.snapshot.source_rule_refs for d in found)

    def after_earlier_questions(self, op: int, ref: str) -> None:
        """Number the operation's question resting on *ref* after every other
        decision *op* took (a reroll's, say), whether this run replayed,
        accepted or never reached them: it is asked once the operation's own
        resolution is over, in a scope opened again for it."""
        taken = [
            *self.decisions.get(op, ()),
            *(
                s.decision
                for s in self.new_steps[self._folded :]
                if s.decision is not None
            ),
        ]
        self._decision = sum(
            1
            for d in taken
            if d.operation == op and ref not in d.snapshot.source_rule_refs
        )

    def decide(self, described: DecisionRequest) -> str:
        if described.decider[0] == "character" and described.decider != tuple(
            self.actor
        ):
            # #231 M2 (A-41, ADR-015b 15b-39): a character the Sojourner does
            # not control is never asked of the Sojourner. ``actor`` is the
            # sequence character, always the hero (K-04), whoever acts in
            # the operation. A classed companion's choice is the
            # GameMaster's, asked in this adjudication; any other
            # character's (an unregistered sheet's) fails closed.
            if tuple(described.decider) in self.gamemaster_runs:
                return self.decide_gm(
                    replace(
                        described,
                        question=described.question or gamemaster_choice(described),
                    )
                )
            raise PreflightGapError(
                "a choice of a character the Sojourner does not direct was "
                "reached; it is the GameMaster's and is not executed yet"
            )
        op, index = self._operation, self._decision
        self._decision += 1
        snapshot = build_decision(
            described, sequence_id=self.sequence_id, operation=op, index=index
        )
        done = self.decisions.get(op, [])
        if index < len(done):
            if not _reproduces(done[index].snapshot, snapshot):
                raise ActionSequenceIntegrityError(
                    "an accepted decision is not reproduced by the current state"
                )
            accepted = done[index].contest_resolution
            if accepted is not None:
                self._resolutions[accepted.contest_id] = accepted
            return done[index].option_id
        accept = self.accept
        if isinstance(accept, AcceptedDecision) and (
            accept.operation,
            accept.index,
        ) == (
            op,
            index,
        ):
            if not _reproduces(accept.snapshot, snapshot):
                raise ActionSequenceIntegrityError(
                    "the pending decision is not reproduced by the current state"
                )
            self._record(NewStep(decision=accept))
            return accept.option_id
        raise PlayerInputRequired(decision=(snapshot, op, index))

    def decide_gm(self, described: DecisionRequest) -> str:
        """The GameMaster's choice (ADR-015b 15b-39, 15b-44): replayed or
        accepted exactly as :meth:`decide`'s, numbered among the operation's
        questions; otherwise asked of the GameMaster in the same adjudication
        (:class:`.GameMasterDecisionRequired`), never offered to the
        Sojourner. Where no GameMaster can be asked (advancement), reaching
        one is a defect the preflight missed, before anything commits."""
        op, index = self._operation, self._decision
        self._decision += 1
        snapshot = build_decision(
            described,
            sequence_id=self.sequence_id,
            operation=op,
            index=index,
            gamemaster=True,
        )
        done = self.decisions.get(op, [])
        if index < len(done):
            if not _reproduces(done[index].snapshot, snapshot):
                raise ActionSequenceIntegrityError(
                    "an accepted decision is not reproduced by the current state"
                )
            # A contest's resolution rides on its last step, which may be
            # this answer (Burst on a participant's die), as in :meth:`decide`.
            accepted = done[index].contest_resolution
            if accepted is not None:
                self._resolutions[accepted.contest_id] = accepted
            return done[index].option_id
        accept = self.accept
        if isinstance(accept, AcceptedDecision) and (
            accept.operation,
            accept.index,
        ) == (
            op,
            index,
        ):
            if not _reproduces(accept.snapshot, snapshot):
                raise ActionSequenceIntegrityError(
                    "the GameMaster's answer is not to the question now asked"
                )
            self._record(NewStep(decision=accept))
            return accept.option_id
        if not self.gamemaster:
            raise PreflightGapError(
                "a GameMaster's Reaction choice was reached where the GameMaster "
                "cannot be asked, which the preflight missed"
            )
        need = GameMasterDecisionRequired(decision=(snapshot, op, index))
        need.question = described.question
        raise need

    def player_owned(self, request: RollRequest) -> bool:
        """The die is the acting character's own and the story's dice are
        player-rolled; a hidden die is always the backend's."""
        return (
            self.player_rolls
            and not (self._hidden or request.hidden)
            and request.roller == self.actor
        )

    def _record(self, step: NewStep) -> None:
        self.new_steps.append(step)
        if self.accept is not None and (
            step.roll is self.accept or step.decision is self.accept
        ):
            self.accept = None


@dataclass(frozen=True)
class CompletedSequence:
    """A turn resolved with no Sojourner input whose operations ADR-015b
    Group 17 still requires on the event ledger (a contest: both
    participants' roll events, the combined resolution on the completing one,
    one audit row per participant from its event). Persisted already
    completed, inside its originating Turn's transaction: no pending
    interaction, no ready state and no resume."""

    sequence_id: UUID
    #: The turn's code-validated proposals (identities only, never numbers).
    proposals: tuple[RollProposal, ...]
    #: What the work rests on (``PreparedTurn.reads``).
    reads: dict[str, Any]
    gm_cheating: bool
    player_rolls: bool
    #: Every operation of the turn, resolved, in order.
    records: tuple[ResolvedAdjudicationRecord, ...]
    #: Every die the turn drew (all backend), in order.
    steps: tuple[NewStep, ...]


def _carried(value: Any) -> tuple[int, int]:
    """A stored ``MoveContinuation.carried``; none before it was stored."""
    if value is None:
        return (0, 0)
    doors, on_foot = value
    return (int(doors), int(on_foot))


@dataclass(frozen=True)
class MoveContinuation:
    """The unfinished part of a move a sequence paused (ADR-015b 15b-41,
    issue #211 M2b2): the Sojourner's ordinary move, as intent only. The
    move's squares are its planned travelled squares; it went as far as
    ``paused_at`` (the paused trigger's interruption point) with the
    announce Turn. Each trigger on the route is named with its step, so the
    rest of the move is cut where a later one stopped it. Resume walks the
    rest against the state as it then stands; it never replays it."""

    mover_token: str
    travelled: tuple[str, ...]
    paused_at: int
    triggers: tuple[tuple[str, int], ...]
    dash: bool = False
    disengage: bool = False
    kind: str = "ordinary"
    #: The trigger the move paused at: effects of attacks up to it apply to
    #: the whole rest of the move; later ones only from their own step.
    paused_by: str = ""
    #: What the move carried at the pause (``MoveIntent.carried``): doors
    #: opened and squares on foot toward a run-up, so the rest keeps them.
    carried: tuple[int, int] = (0, 0)
    #: A move on into an area still sketched (issue #211): its coarse step
    #: through the way after the route's last square, as plain data (the
    #: way, the area, the zone, the crossing square's label, passable).
    hop: dict[str, Any] | None = None
    #: #231 M2-DSH-01: its Dash or Disengage was taken as a Bonus Action.
    bonus_action: bool = False
    #: The surfaces the mover chose where there is more than one, as
    #: ``(square label, feet)`` (``MoveIntent.surfaces``).
    surfaces: tuple[tuple[str, int], ...] = ()
    #: #231 M2: a flight's height at each of *travelled* (``MoveIntent.z_ft``),
    #: as intent only; empty for a walk.
    z_ft: tuple[int, ...] = ()
    #: #231 M2 (ADR-015b 15b-45): the triggers the flight meets aloft
    #: (``OpportunityTrigger.aloft``): a hit there that grounds the flier asks
    #: no "keep going?" on resume either.
    aloft: tuple[str, ...] = ()

    def dump(self) -> dict[str, Any]:
        return {
            # Only when set, so a continuation saved before them reads the same.
            **({"aloft": list(self.aloft)} if self.aloft else {}),
            **({"bonus_action": True} if self.bonus_action else {}),
            **({"surfaces": [list(s) for s in self.surfaces]} if self.surfaces else {}),
            **({"z_ft": list(self.z_ft)} if self.z_ft else {}),
            "hop": self.hop,
            "carried": list(self.carried),
            "paused_by": self.paused_by,
            "mover_token": self.mover_token,
            "travelled": list(self.travelled),
            "paused_at": self.paused_at,
            "triggers": [list(t) for t in self.triggers],
            "dash": self.dash,
            "disengage": self.disengage,
            "kind": self.kind,
        }

    @classmethod
    def load(cls, data: dict[str, Any]) -> MoveContinuation:
        return cls(
            mover_token=str(data["mover_token"]),
            travelled=tuple(str(s) for s in data["travelled"]),
            paused_at=int(data["paused_at"]),
            triggers=tuple((str(t), int(i)) for t, i in data["triggers"]),
            dash=bool(data["dash"]),
            disengage=bool(data["disengage"]),
            kind=str(data["kind"]),
            paused_by=str(data.get("paused_by", "")),
            carried=_carried(data.get("carried")),
            hop=data.get("hop"),
            bonus_action=bool(data.get("bonus_action", False)),
            surfaces=tuple((str(s), int(z)) for s, z in data.get("surfaces", ())),
            z_ft=tuple(int(z) for z in data.get("z_ft", ())),
            aloft=tuple(str(t) for t in data.get("aloft", ())),
        )

    def rest_z(self) -> tuple[int, ...] | None:
        """A flight's heights from the pause on, aligned with
        :meth:`remaining`'s squares (a hidden thing may have cut *travelled*
        short of the intent), or ``None`` for a walk."""
        return self.z_ft[self.paused_at : len(self.travelled)] if self.z_ft else None

    def remaining(self, stopped_by: str | None) -> tuple[tuple[str, ...], int | None]:
        """The squares still to move, from the interruption point, and the
        index among them where a later trigger stopped the move (``None``
        when it runs on). A stop at the paused trigger itself leaves nothing
        to move (index 0)."""
        rest = self.travelled[self.paused_at :]
        if stopped_by is None:
            return rest, None
        return rest, max(0, dict(self.triggers)[stopped_by] - self.paused_at)

    def step_of(self, trigger_id: str) -> int | None:
        """The travelled step of *trigger_id* on this move, if it is one."""
        return dict(self.triggers).get(trigger_id)


@dataclass(frozen=True)
class SequenceStart:
    """A turn whose resolution paused for the Sojourner (CRD Issue 15b):
    everything the announce transaction persists as a new sequence. Nothing
    here is sheet, audit or delivered-result authority yet."""

    sequence_id: UUID
    #: The turn's code-validated proposals (identities only, never numbers).
    proposals: tuple[RollProposal, ...]
    #: What the work rests on (``PreparedTurn.reads``), required unchanged.
    reads: dict[str, Any]
    gm_cheating: bool
    player_rolls: bool
    #: Operations resolved before the pause, in order.
    records: tuple[ResolvedAdjudicationRecord, ...]
    #: Backend dice drawn before the pause, in order.
    steps: tuple[NewStep, ...]
    pause: PlayerInputRequired
    #: The move the pause interrupted (issue #211 M2b2), if any.
    continuation: MoveContinuation | None = None
    #: The later triggers that move can't reach from its pause (issue #211
    #: M2b3): their attacks lapse before any die.
    unreached: tuple[str, ...] = ()
    #: Issue #211 (ADR-015b 15b-47): the route left to the Sojourner, as
    #: ``RouteChoice.as_json()``. Its decision is the sequence's only step;
    #: the move resolves on the delivery Turn, on the route chosen.
    route_choice: dict[str, Any] | None = None
    #: CRD Issue 15d: a fall whose damage asks the Sojourner (Relentless
    #: Rage at a drop to 0), as ``{"depth_ft", "expression", "prone"}``. It
    #: is the sequence's only operation; its die is the first step.
    fall: dict[str, Any] | None = None
    #: #231 M1: the GameMaster's Heroic Inspiration award this Turn made,
    #: as its reason (GameMaster-only, backend plan only). It is given after
    #: the sequence's last operation, on its final delivery (ADR-015b).
    award: str | None = None
    #: Whether a hidden roll the sequence does not hold (a fall's announce
    #: Turn's own) sits beside the award, so its final view stays neutral.
    award_hidden: bool = False
    #: #231 M2: each Retaliation way whose push couldn't be made as the Turn
    #: paused, ``(operation index, why)`` (``grapple_moves.offer_gates``);
    #: choosing one is refused before its die.
    unpushable: tuple[tuple[int, str], ...] = ()
    #: #231 M2: the fall the operations resolved before the pause caused (a
    #: flier they leave aloft without flight), resolved with the announce
    #: Turn and applied by its delivery checkpoint (ADR-015b 15b-50) as the
    #: operation after the proposals; its die, if any, is among *steps*.
    landed: ResolvedAdjudicationRecord | None = None
    #: #231 M2: a fall that came before the Sojourner could act, the Turn's
    #: only operation: the action they stated was not taken, and its resume
    #: narrates the fall alone (``_Plan.deferred``).
    deferred: bool = False

    def announcement(self) -> WriterAdjudicationView:
        """The announce Turn's Writer view: what the Sojourner is asked for,
        as the player sees it, and no result."""
        roll = self.pause.roll
        decision = self.pause.decision
        return announcement(
            roll if isinstance(roll, RollInstructionSnapshot) else None,
            None if decision is None else decision[0],
        )


def announcement(
    roll: RollInstructionSnapshot | None,
    decision: MechanicalDecisionSnapshot | None,
) -> WriterAdjudicationView:
    """A pause's Writer view: the roll or decision the Sojourner is asked
    for, as the player sees it, and no result."""
    if roll is not None:
        label = roll.display_label
        summary = f"Roll needed: {label} ({player_expression(roll)})"
    else:
        assert decision is not None  # noqa: S101 — a pause asks one of them
        label = "Decision"
        summary = f"Decision needed: {decision.prompt}"
    return WriterAdjudicationView(
        check_label=label,
        visibility=RollVisibility.PLAYER,
        player_facing_summary=summary,
    )


def roll_view(
    snapshot: RollInstructionSnapshot,
    pending_roll_request_id: UUID,
    *,
    step_index: int,
    known_step_count: int | None = None,
) -> PlayerRollInstructionView:
    """The player-visible projection: no hidden modifier or its existence,
    no target, roller, linkage or rule reference (15b-17)."""
    visible = tuple(
        PlayerModifierView(modifier_id=m.modifier_id, label=m.label, value=m.value)
        for m in snapshot.modifier_components
        if m.visibility is ModifierVisibility.PLAYER_VISIBLE
    )
    return PlayerRollInstructionView(
        pending_roll_request_id=pending_roll_request_id,
        sequence_id=snapshot.sequence_id,
        instruction_id=snapshot.instruction_id,
        instruction_revision=snapshot.instruction_revision,
        purpose=snapshot.purpose,
        interaction_phase=RpgInteractionPhase.PENDING_ROLL,
        progress=SequenceProgressView(
            step_index=step_index,
            known_step_count=known_step_count,
            step_label=snapshot.display_label,
        ),
        display_label=snapshot.display_label,
        display_expression=player_expression(snapshot),
        terms=tuple(
            PlayerRollTermView(
                term_id=t.term_id,
                count=t.count,
                sides=t.sides,
                selection_rule=t.selection_rule,
                keep_count=t.keep_count,
                contribution=t.contribution,
                label=t.label,
            )
            for t in snapshot.terms
        ),
        visible_modifiers=visible,
        visible_modifier_total=sum(m.value for m in visible),
        adjustment_options=_options(snapshot, RollAdjustmentTiming.PRE_ROLL),
        post_roll_options=_options(
            snapshot, RollAdjustmentTiming.POST_ROLL_BEFORE_OUTCOME
        ),
        raw_values_required=raw_values_required(snapshot),
    )


def _options(
    snapshot: RollInstructionSnapshot, timing: RollAdjustmentTiming
) -> tuple[PlayerAdjustmentOptionView, ...]:
    return tuple(
        PlayerAdjustmentOptionView(
            option_id=o.option_id,
            player_visible_label=o.player_visible_label,
            resource_preview=o.resource_preview,
        )
        for o in snapshot.adjustment_options
        if o.timing is timing
    )


def raw_values_required(snapshot: RollInstructionSnapshot) -> bool:
    """Whether each die's face must be reported: a post-roll option chooses
    among a pool's faces, or each face is counted on its own, and an
    aggregate total does not show them."""
    return (
        snapshot.faces_counted
        or any(
            o.timing is RollAdjustmentTiming.POST_ROLL_BEFORE_OUTCOME
            for o in snapshot.adjustment_options
        )
    ) and any(t.count > 1 for t in snapshot.terms)


def _total(snapshot: RollInstructionSnapshot, result: DiceResult) -> int:
    """A die's authoritative total: its kept dice, every modifier and any
    post-roll Reaction's bonus."""
    return (
        result.chosen
        + modifier_total(snapshot, visible=True)
        + modifier_total(snapshot, visible=False)
        + result.bonus
    )


def _kind(responder: Responder) -> str:
    """``ac_bonus`` (Parry) or ``roll_bonus`` (Burst of Ingenuity)."""
    return str(responder.response.kind)


def _held_weapon(responder: Responder) -> list[str] | None:
    """The question's ``weapons``: ``[]`` for a Reaction triggered "while
    holding a weapon" (Parry), which the GameMaster attests with no hint
    from code (no held-item state for a creature), ``None`` otherwise."""
    return [] if responder.response.requires_holding_weapon else None


def _ref(subject: Any) -> Any:
    """A subject as the adjudication contract names one everywhere:
    ``{kind, subject_id}``."""
    if isinstance(subject, dict) and "id" in subject and "subject_id" not in subject:
        return {"kind": subject.get("kind"), "subject_id": subject["id"]}
    return subject


def _canonical(question: dict[str, Any]) -> dict[str, Any]:
    """One key set for every GameMaster Reaction question, whichever
    producer built it (Burst's :func:`.reaction_choices.question`, Parry's
    :func:`.hit_reactions.parried`, :func:`_question`): subjects as
    ``{kind, subject_id}``, the roll's target as ``against`` (prompt
    contract v51, ``rpg_adjudication.md``)."""
    roll = dict(question.get("roll") or {})
    if "dc" in roll and "against" not in roll:
        roll["against"] = roll.pop("dc")
    if "roller" in roll:
        roll["roller"] = _ref(roll["roller"])
    return {**question, "holder": _ref(question.get("holder")), "roll": roll}


def _question(
    responder: Responder,
    snapshot: RollInstructionSnapshot,
    result: DiceResult,
    weapons: list[str] | None,
) -> dict[str, object]:
    """The GameMaster's typed question about the die *snapshot* describes
    (``caller.ReactionQuestion`` less its number). Engine facts only: the
    GameMaster decides take, decline or (held weapon) inapplicable."""
    faces = tuple(result.raw_rolls) or (result.chosen,)
    total = _total(snapshot, result)
    roller = (snapshot.roller.kind, str(snapshot.roller.subject_id))
    kind = _kind(responder)
    if kind != "ac_bonus":
        return {
            **reaction_choices.question(
                responder, snapshot.display_label, roller, faces, total, snapshot.dc
            ),
            "weapons": weapons,
        }
    amount = responder.response.amount
    return {
        "holder": {"kind": responder.holder[0], "id": responder.holder[1]},
        "reaction": responder.response.entry,
        "response": "ac_bonus",
        "amount": amount,
        "roll": {
            "kind": "attack",
            "label": snapshot.display_label,
            "roller": {"kind": roller[0], "id": roller[1]},
            "d20": list(faces),
            "total": total,
            "against": snapshot.dc,
            "against_if_taken": None if snapshot.dc is None else snapshot.dc + amount,
        },
        "weapons": weapons,
    }


def player_expression(snapshot: RollInstructionSnapshot) -> str:
    """The dice and the visible modifier total, as the player sees them: a
    hidden modifier changes neither the text nor its sign (15b-17)."""
    parts = []
    for i, t in enumerate(snapshot.terms):
        keep = ""
        if t.keep_count is not None:
            rule = "kh" if t.selection_rule is DiceSelectionRule.KEEP_HIGHEST else "kl"
            keep = f"{rule}{t.keep_count}"
        text = f"{t.count}d{t.sides}{keep}"
        if i:
            sign = "-" if t.contribution is RollContribution.SUBTRACT else "+"
            text = f"{sign} {text}"
        elif t.contribution is RollContribution.SUBTRACT:
            text = f"-{text}"
        parts.append(text)
    visible = modifier_total(snapshot, visible=True)
    if visible:
        parts.append(_signed(visible))
    return " ".join(parts)


def decision_view(
    snapshot: MechanicalDecisionSnapshot,
) -> PendingMechanicalDecisionView:
    """Only the prompt and each option's id and label reach the player."""
    return PendingMechanicalDecisionView(
        decision_request_id=snapshot.decision_id,
        sequence_id=snapshot.sequence_id,
        decision_revision=snapshot.decision_revision,
        interaction_phase=RpgInteractionPhase.PENDING_MECHANICAL_DECISION,
        prompt=snapshot.prompt,
        options=tuple(
            MechanicalDecisionOption(
                option_id=o.option_id,
                player_visible_label=o.player_visible_label,
                route=o.route,
            )
            for o in snapshot.options
        ),
    )
