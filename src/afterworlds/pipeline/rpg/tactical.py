"""Fighter Tactical Mind — CRD Issue 15d (#231) M2, readings R-TM-1…3.

"When you fail an ability check, you can expend a use of your Second Wind
to push yourself toward success. Rather than regaining Hit Points, you roll
1d10 and add the number rolled to the ability check, potentially turning it
into a success. If the check still fails, this use of Second Wind isn't
expended." (C28 ``failed_check_bonus`` + ``feature_use_cost``.)

* **Actual failure (R-TM-1).** Offered only on a check whose total is below
  its DC: never on Initiative (no DC) or a contest (a loss or tie is not a
  failed check). A grapple escape is eligible: ``grapple_ops`` rolls its own
  check and calls :func:`push`.
* **The choice.** A shown failure asks the roller (use / keep). A hidden one
  never asks: the standing preference set at gain
  (``tactical_mind_hidden_fail``) decides, and absent the use is kept
  (R-TM-2). A GameMaster-run companion's choice is the GameMaster's, asked in
  the adjudication, hidden or not (R-TM-3; reactions' precedent: only the
  Sojourner is never asked on a hidden roll).
* **Accounting.** The same counter as Second Wind
  (``classes.fighter:second_wind``), so rests regain it as Second Wind's
  typed regain says. A use is written only when the new total meets the DC.

Only the schema 40 facts (since C28) admit it: on a binding that types none
(C27) the feature stays a refused check contributor
(``checks.CHECK_CONTRIBUTING_FEATURES``).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from afterworlds.ingestion.mechanical.representation import (
    FailedCheckBonusFact,
    FeatureUseCostFact,
    FeatureUsesFact,
)
from afterworlds.models.dnd5e_state import Dnd5eCharacterState, UsageCounter
from afterworlds.models.enums import RollPurpose
from afterworlds.models.rpg import SheetEffect
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    Operation,
    RefusalKind,
    certify_template,
)
from afterworlds.pipeline.rpg.defense import facts_of
from afterworlds.pipeline.rpg.dice import (
    DecisionOption,
    DecisionRequest,
    RollRequest,
    decide,
    request,
)
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.turn import TurnCharacter

if TYPE_CHECKING:
    from afterworlds.pipeline.rpg.checks import RolledCheck

TACTICAL_MIND = "classes.fighter.tactical_mind"
_COMPONENT = "tactical_mind"
_SECOND_WIND = ("classes.fighter.second_wind", "second_wind")
USE, KEEP = "use", "keep"
#: ``Dnd5eCharacterState.tactical_mind_hidden_fail``: spend on a hidden fail.
HIDDEN_SPEND = "spend"
#: Checks with a DC this module follows (first aid is ``stabilize``).
OFFERED = frozenset(
    {
        Operation.FIXED_DC_CHECK,
        Operation.DIFFICULTY_CHECK,
        Operation.TOOL_CHECK,
        Operation.STABILIZE,
        # Its check is grapple_ops' own: :func:`push` from there.
        Operation.ESCAPE_GRAPPLE,
    }
)
#: Checks that no longer refuse the typed feature: the offered ones, and a
#: contest, which can never be offered it (R-TM-1).
EXECUTED = OFFERED | {Operation.CONTEST}


@dataclass(frozen=True)
class Typed:
    count: int
    die: str
    spend: int
    counter_id: str


def _typed_facts[F](index: AuthorityIndex, kind: type[F]) -> list[F]:
    facts = facts_of(index, TACTICAL_MIND, _COMPONENT)
    return [f for f in facts if isinstance(f, kind)]


def typed(index: AuthorityIndex) -> Typed | None:
    """The feature as C28 types it, or ``None`` (C27: untyped, refused)."""
    try:
        bonus = _typed_facts(index, FailedCheckBonusFact)
        cost = _typed_facts(index, FeatureUseCostFact)
        uses = [
            f for f in facts_of(index, *_SECOND_WIND) if isinstance(f, FeatureUsesFact)
        ]
    except (AdjudicationRefusal, KeyError):
        return None
    if len(bonus) != 1 or len(cost) != 1 or len(uses) != 1:
        return None
    b, c, u = bonus[0], cost[0], uses[0]
    of = getattr(c, "uses_of", None)
    dice = getattr(b, "dice", None)
    if (
        not getattr(b, "optional", False)
        or not getattr(b, "refunded_if_still_failed", False)
        or dice is None
        or getattr(dice, "modifier", 0) != 0
        or of is None
        or (of.record_key, of.component_key) != _SECOND_WIND
        or u.count_from is None
    ):
        return None
    return Typed(
        count=dice.count,
        die=getattr(dice.die, "value", dice.die),
        spend=int(c.uses),
        counter_id=f"{u.count_from.record_key}:{u.entitlement_key}",
    )


def gained(index: AuthorityIndex, state: Dnd5eCharacterState) -> bool:
    return any(
        e.entitlement_key == TACTICAL_MIND and e.level <= c.level
        for c in state.classes or ()
        for e in index.progression(c.class_record_key)
    )


def _counter(state: Dnd5eCharacterState, counter_id: str) -> UsageCounter | None:
    return next(
        (c for c in state.usage_counters or () if c.counter_id == counter_id), None
    )


def executed(operation: Operation, character: TurnCharacter) -> bool:
    """Whether the check *operation* executes the feature (so it does not
    refuse it), refusing before any die when a gained feature has no
    Second Wind uses recorded to spend."""
    index = character.index
    if operation not in EXECUTED or index is None:
        return False
    t = typed(index)
    if t is None:
        return False
    state = character.stored.state
    if operation in OFFERED and gained(index, state):
        counter = _counter(state, t.counter_id)
        if counter is None or counter.maximum is None:
            raise AdjudicationRefusal(
                RefusalKind.MISSING_STATE,
                "the character records no Second Wind uses for Tactical Mind",
            )
    return True


def preference_offered(index: AuthorityIndex, state: Dnd5eCharacterState) -> bool:
    """Whether *state* may set the hidden-fail preference: gained, typed."""
    return typed(index) is not None and gained(index, state)


def after(
    rolled: RolledCheck,
    character: TurnCharacter,
    dice: object,
    *,
    hidden: bool,
) -> tuple[RolledCheck, tuple[SheetEffect, ...]]:
    """*rolled* after Tactical Mind, with the Second Wind use it spent (if
    any). Unchanged when not offered."""
    p = rolled.prepared
    if p.dc is None or p.operation not in OFFERED:
        return rolled, ()
    pushed = push(
        character,
        dice,
        total=rolled.total,
        dc=p.dc,
        skill=p.skill is not None,
        hidden=hidden,
    )
    if pushed is None:
        return rolled, ()
    return (
        replace(
            rolled,
            tactical_bonus=pushed.die,
            reaction_bonus=rolled.reaction_bonus + pushed.reacted,
            tactical=pushed.record,
        ),
        pushed.effects,
    )


@dataclass(frozen=True)
class Pushed:
    """Tactical Mind's outcome on one failed check: the d10 (*die*), any
    Reaction bonus taken on that die (*reacted*), the record and the Second
    Wind use written (only on a success)."""

    die: int
    reacted: int
    record: dict[str, object]
    effects: tuple[SheetEffect, ...]

    @property
    def bonus(self) -> int:
        return self.die + self.reacted


def push(
    character: TurnCharacter,
    dice: object,
    *,
    total: int,
    dc: int,
    skill: bool,
    hidden: bool,
) -> Pushed | None:
    """Tactical Mind on a failed check of *character* with *total* against
    *dc* (``None``: not offered: a success, untyped, not gained, no use
    left). Any caller that rolls a DC check executes it through here and
    carries :attr:`Pushed.effects` (a grapple escape, R-TM-1)."""
    index = character.index
    if total >= dc or index is None:
        return None
    t = typed(index)
    state = character.stored.state
    if t is None or not gained(index, state):
        return None
    counter = _counter(state, t.counter_id)
    if counter is None or counter.maximum is None:
        return None  # ``executed`` refused this before the die
    if counter.expended + t.spend > counter.maximum:
        return None  # no use left: the check rolls with no offer
    who = ("character", str(character.subject_id))
    source = f"{TACTICAL_MIND}/{_COMPONENT}"
    record: dict[str, object] = {"total_before": total, "dc": dc}
    # A classed companion's choice is the GameMaster's even on a hidden roll
    # (R-TM-3): the same test as ``PreparedTurn.gamemaster_runs``; the dice
    # the adapter gets are wrapped, so they are not asked.
    companion = character.zero_hit_point_treatment is not None
    if companion or not hidden:
        # Never the total or the DC: the player's view of a check shows no
        # target (15b-17); being offered says only that it failed.
        choice = decide(
            dice,
            DecisionRequest(
                decider=who,
                prompt=(
                    "The check fails. Expend a use of Second Wind for Tactical "
                    f"Mind: roll {t.count}{t.die} and add it to the check (the "
                    "use is kept if the check still fails)?"
                ),
                options=(
                    DecisionOption(USE, "Use Tactical Mind", ()),
                    DecisionOption(KEEP, "Keep the roll as it is", ()),
                ),
                source_refs=(source,),
            ),
        )
        record["chosen_by"] = "decision" if choice is not None else "none"
    else:
        choice = USE if state.tactical_mind_hidden_fail == HIDDEN_SPEND else KEEP
        record["chosen_by"] = "standing_preference"
    record["choice"] = choice or KEEP
    if choice != USE:
        return Pushed(0, 0, record, ())
    drawn = request(
        dice,  # type: ignore[arg-type]
        f"{t.count}{t.die}",
        RollRequest(
            purpose=RollPurpose.SKILL_CHECK if skill else RollPurpose.ABILITY_CHECK,
            roller=who,
            label="Tactical Mind",
            source_refs=(source,),
        ),
    )
    # A Reaction taken on this die (its purpose is the check's) adds to the
    # check: kept, never dropped with the Reaction spent.
    die, reacted = drawn.chosen, drawn.bonus
    succeeded = total + die + reacted >= dc
    record |= {
        "faces": list(drawn.raw_rolls),
        "bonus": die,
        **({"reaction_bonus": reacted} if reacted else {}),
        "total_after": total + die + reacted,
        "use_expended": succeeded,
        "uses_expended_before": counter.expended,
        "authorities": {
            f"source:{TACTICAL_MIND}": certify_template(index, TACTICAL_MIND)
        },
    }
    if not succeeded:
        return Pushed(die, reacted, record, ())
    spent = counter.model_copy(update={"expended": counter.expended + t.spend})
    return Pushed(
        die,
        reacted,
        record,
        (
            SheetEffect(
                target="usage_counter",
                operation="set",
                value_json=json.dumps(spent.model_dump(mode="json")),
                subject_kind="character",
                subject_id=character.subject_id,
            ),
        ),
    )
