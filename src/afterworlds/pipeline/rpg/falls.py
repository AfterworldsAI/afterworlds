"""A fall's damage and Prone, recorded by Sojourn (issue #211, ADR-015).

Movement adjudication rolls a fall on the dice rails (``movement._fall``) and
the mapper only saves where the mover ended. What the fall does to the mover
is Sojourn's: this module turns the rolled fall into one resolved record,
whose audit row and sheet effects the Turn writes atomically with the
delivered Turn, like any other roll (Fork B1). It reads the rules through the
mover's authority (``damage.take_damage``) and writes nothing itself.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import replace
from typing import TYPE_CHECKING, NoReturn
from uuid import UUID

from afterworlds.ingestion.mechanical.representation import (
    ActionCost,
    ActionEconomyFact,
    ApplicabilityKind,
    ConditionKind,
    DamageOutcome,
    DamageType,
)
from afterworlds.models.dnd5e_state import SubjectReference
from afterworlds.models.enums import ConditionVisibility, RollVisibility
from afterworlds.models.rpg import (
    ReactionRef,
    ResolvedAdjudicationRecord,
    SheetEffect,
    SubjectRef,
    WriterAdjudicationView,
)
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    RefusalKind,
    certify_fall,
    certify_template,
)
from afterworlds.pipeline.rpg.conditions import cannot_act
from afterworlds.pipeline.rpg.damage import (
    preflight,
    take_damage,
    with_relentless_rage,
)
from afterworlds.pipeline.rpg.defense import (
    _held_features,
    active_items,
    condition_immune,
    template_digests,
)
from afterworlds.pipeline.rpg.dice import (
    DecisionOption,
    DecisionRequest,
    decide,
    parse_expression,
    request,
)
from afterworlds.pipeline.rpg.ids import new_id
from afterworlds.pipeline.rpg.movement import FallRoll, fall_request
from afterworlds.services.dnd5e_state.coordination import reaction_spent
from afterworlds.services.dnd5e_state.turn import TurnCharacter

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from afterworlds.models.dnd5e_state import TurnCoordination
    from afterworlds.models.rpg import DiceResult
    from afterworlds.pipeline.rpg.dice import DiceService, RollRequest
    from afterworlds.pipeline.rpg.steps import SequenceDice
    from afterworlds.services.dnd5e_state.authority import AuthorityIndex

_log = logging.getLogger(__name__)

#: Damage outcomes after which nothing lands Prone.
_DEAD = frozenset({"died", "died_massive_damage", "died_by_attack", "already_dead"})

#: The sheet fields a fall's damage sets; another record of the same Turn
#: setting one would be overwritten, so the Turn refuses that pairing.
HIT_POINT_TARGETS = frozenset({"current_hp", "temporary_hp", "death_state"})


def fall_operation(
    fall: FallRoll,
    mover: TurnCharacter,
    dice: SequenceDice,
    *,
    gm_cheating: bool,
    coordination: TurnCoordination | None = None,
    records: Sequence[ResolvedAdjudicationRecord] = (),
) -> tuple[ResolvedAdjudicationRecord, WriterAdjudicationView]:
    """The fall as one operation of an action-resolution sequence (CRD Issue
    15d): its die on the sequence's ledger, then :func:`fall_record` with
    the sequence as decision source, so Relentless Rage's question pauses
    durably. *fall* gives the depth, expression and Prone; its die is the
    one *dice* serves (the move's own roll, accepted when the sequence
    began, then from the ledger), never rolled again. *coordination* and
    *records*: see :func:`reaction_spent_in`."""
    if not fall.expression:  # too short to roll: no die, no damage
        return fall_record(fall, mover, gm_cheating=gm_cheating, dice=dice)
    result = request(dice, fall.expression, fall_request(fall.depth_ft, dice.actor))
    rolled = replace(fall, raw_rolls=tuple(result.raw_rolls), total=result.chosen)
    return fall_record(
        rolled,
        mover,
        gm_cheating=gm_cheating,
        dice=dice,
        coordination=coordination,
        records=records,
    )


#: What changes a fall's damage beyond the mover's damage responses (CRD
#: Issue 15d AC1, #231 M1): the Monk's Slow Fall Reaction (``classes.md``:5117)
#: and a worn Ring of Feather Falling (``magic-items.md``:3568). Typed by
#: schema 36 (candidate C24: ``fall_damage_reduction`` beside ``action_economy
#: {reaction}``, and ``slowed_descent``), read by family value as
#: :mod:`.champion` reads its facts; untyped (recorded C23), a fall onto a
#: holder refuses before any effect.
SLOW_FALL = "classes.monk.slow_fall"
RING = "magic_items.ring_of_feather_falling"
#: The fall's own rule (its damage dice and Prone on landing), certified
#: against an override before the fall's die (#231 M1).
FALLING = "glossary.falling"
#: Slow Fall's Reaction on the fall record (``ReactionRef.trigger_id``).
SLOW_FALL_TRIGGER = "slow_fall:fall"
FALL_FEATURES = frozenset({SLOW_FALL})
FALL_ITEMS = frozenset({RING})
#: Slow Fall's options: use the Reaction, or take the fall's full damage.
USE_SLOW_FALL, FULL_DAMAGE = "slow_fall", "full_damage"


def _value(v: object) -> object:
    return getattr(v, "value", v)


def _typed(index: AuthorityIndex, record: str, family: str) -> object | None:
    """The one fact of *family* on *record*'s own component, its record
    certified (an override refuses); ``None`` when untyped. A shape this
    runtime does not execute refuses."""
    component = index.component(record, record.rsplit(".", 1)[1])
    found = [
        ef
        for ef in (component.facts if component else ())
        if _value(getattr(ef.fact, "FAMILY", None)) == family
    ]
    if not found:
        return None
    assert component is not None  # noqa: S101 — facts found on it
    reaction = [
        ef
        for ef in component.facts
        if isinstance(ef.fact, ActionEconomyFact)
        and ef.fact.cost is ActionCost.REACTION
    ]
    if (
        len(found) != 1
        or found[0].qualifier is not None
        or component.applies_when is not None
        # Slow Fall is taken with a Reaction; the Ring with none.
        or len(reaction) != (record == SLOW_FALL)
    ):
        raise AdjudicationRefusal(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{record} is typed in a shape this fall does not execute",
        )
    certify_template(index, record)
    return found[0].fact


def _descent(mover: TurnCharacter, index: AuthorityIndex) -> int | None:
    """The feet per round of a typed Ring of Feather Falling *mover* wears
    attuned (:func:`.defense.active_items`; it requires attunement, :3566),
    or ``None``."""
    if not active_items(mover, FALL_ITEMS):
        return None
    fact = _typed(index, RING, "slowed_descent")
    if fact is None:
        return None
    feet = getattr(fact, "feet_per_round")  # noqa: B009
    if not isinstance(feet, int) or feet < 1:
        raise AdjudicationRefusal(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{RING}'s typed descent is not one this fall executes",
        )
    return feet


def _slow_fall(
    mover: TurnCharacter, index: AuthorityIndex
) -> tuple[int, dict[str, str]] | None:
    """Slow Fall's reduction for *mover* (the typed multiple of its one
    recorded class level) and the authorities it rests on, or ``None``
    when it has not gained the feature or it is untyped."""
    if SLOW_FALL not in _held_features(mover, index):
        return None
    fact = _typed(index, SLOW_FALL, "fall_damage_reduction")
    if fact is None:
        return None
    multiple = getattr(fact, "reduced_by")  # noqa: B009
    levels = [
        cl.level
        for cl in mover.stored.state.classes or ()
        if cl.class_record_key == multiple.class_record_key
    ]
    if len(levels) != 1 or multiple.times < 1:
        raise AdjudicationRefusal(
            RefusalKind.MISSING_STATE,
            f"the mover records no single {multiple.class_record_key} level for "
            f"{SLOW_FALL}'s reduction",
        )
    return multiple.times * levels[0], {
        f"feature:{SLOW_FALL}": certify_template(index, SLOW_FALL),
        f"source:{multiple.class_record_key}": certify_template(
            index, multiple.class_record_key
        ),
    }


def refuse_fall_contributors(mover: TurnCharacter) -> None:
    """Refuse a fall whose damage a held feature or worn item could change
    and this runtime cannot execute: untyped, or typed in another shape."""
    index = mover.index
    if index is None:
        raise AdjudicationRefusal(
            RefusalKind.MISSING_AUTHORITY, "the mover's authority is not resolved"
        )
    held = sorted(_held_features(mover, index) & FALL_FEATURES)
    worn = active_items(mover, FALL_ITEMS)  # the Ring requires attunement (:3566)
    untyped = [k for k in held if _slow_fall(mover, index) is None] + [
        k for k in worn if _descent(mover, index) is None
    ]
    if untyped:
        raise AdjudicationRefusal(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"the mover's {untyped[0]} can change a fall's damage and is not "
            "executable here",
        )


def _certified(index: AuthorityIndex, damaged: bool) -> dict[str, object]:
    """The fall's certificate, or a refusal where the runtime is not
    certified for the rules it reads (#231 M1): its own rule on every rolled
    fall, and the damage rules where it deals damage (*damaged*), each a
    pinned set (:func:`.capability.certify_fall`: another release, or an
    override of a governing component), and any override of the fall's own
    record (:func:`.capability.certify_template`)."""
    certify_template(index, FALLING)
    found = [certify_fall(index, "fall")]
    if damaged:
        found.append(certify_fall(index, "fall_damage"))
    head = {k: v for k, v in found[0].items() if k not in ("rules", "fingerprint")}
    return head | {"fingerprints": {c["rules"]: c["fingerprint"] for c in found}}


def _deeper(descent: int, depth_ft: int) -> None:
    """Refuse a fall deeper than the Ring's one round of descent."""
    if depth_ft > descent:
        # The move puts the mover at the bottom now; a descent of more than
        # one round's feet would land in a later round.
        raise AdjudicationRefusal(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"the mover's {RING} slows its descent to {descent} ft per round: "
            f"a {depth_ft}-ft fall lands in a later round, which this route "
            "does not track",
        )


def _damage_checks(mover: TurnCharacter, most: int) -> None:
    """Everything the fall's damage (at most *most*) reads that a creature's
    damage reads too (:func:`.damage.preflight`: Gift of the Protectors at a
    drop, a condition's or an active effect's damage response, Relentless
    Rage and Endurance, the species, feature and item contributors), bar the
    Reactions to a creature's roll (#231 M1: falls had skipped it)."""
    preflight(mover, DamageType.BLUDGEONING, relentless=True, most=most, creature=False)


def _most(expression: str) -> int:
    count, sides, _, _ = parse_expression(expression)
    return count * sides


def fall_preflight(
    mover: TurnCharacter, depth_ft: int, expression: str, *, prone: bool
) -> None:
    """Before a fall's die (#231 M1): every refusal :func:`fall_record`
    could raise that does not turn on the die, judged on the most the die
    can show. Slow Fall's Reaction is checked by :func:`slow_fall_ready`
    where the move's encounter is known."""
    if not expression:
        return
    refuse_fall_contributors(mover)
    index = mover.index
    assert index is not None  # noqa: S101 — checked just above
    descent = _descent(mover, index)
    _certified(index, damaged=descent is None)
    if descent is not None:
        _deeper(descent, depth_ft)
        return  # "take no damage from falling": nothing more is read
    most = _most(expression)
    _damage_checks(mover, most)
    if prone:
        _prone_authority(mover)
        try:
            condition_immune(mover, ConditionKind.PRONE)
        except AdjudicationRefusal:
            # Needed only where damage is taken and the mover lives: a fall
            # can always deal some, so this refuses before the die.
            if _takes(mover, most):
                raise


def fall_damages(mover: TurnCharacter, expression: str) -> bool:
    """Whether a fall rolling *expression* can damage *mover*, as read
    (#231 M1: a trait changing the damage a creature takes bears only then):
    a die to roll, no descent (Feather Fall's "no damage"), and some damage
    left after the mover's responses."""
    index = mover.index
    if not expression or index is None or _descent(mover, index) is not None:
        return False
    return _takes(mover, _most(expression))


def _takes(mover: TurnCharacter, amount: int) -> bool:
    return (
        take_damage(
            mover, amount, DamageType.BLUDGEONING, critical=False, relentless=True
        ).taken
        > 0
    )


def reaction_spent_in(
    mover: TurnCharacter,
    document: TurnCoordination | None,
    records: Sequence[ResolvedAdjudicationRecord] = (),
) -> bool:
    """Whether *mover*'s Reaction is spent in the encounter *document* (the
    coordination the Turn commits against) tracks, for Slow Fall. Refuses
    where it cannot be judged: no encounter recorded, the mover outside its
    Initiative order, or another record of this Turn (*records*) taking the
    mover's Reaction, whose order against the fall is not established."""
    me = SubjectReference(kind="character", subject_id=mover.sheet_id)
    encounter = None if document is None else document.encounter
    if encounter is None:
        _slow_fall_unreadable(True)
    assert document is not None and encounter is not None  # noqa: S101 — refused
    assert mover.index is not None  # noqa: S101 — read with Slow Fall
    certify_fall(mover.index, "slow_fall_reaction")  # the Reaction it spends
    if me not in {e.subject for e in encounter.order}:
        raise AdjudicationRefusal(
            RefusalKind.MISSING_STATE,
            f"{SLOW_FALL}/slow_fall is taken with a Reaction; the mover is not in "
            "the tracked encounter's Initiative order",
        )
    if any(
        r.reaction is not None
        and r.reaction.taken
        and (r.reaction.reactor.kind, r.reaction.reactor.subject_id)
        == ("character", mover.sheet_id)
        for r in records
    ):
        raise AdjudicationRefusal(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{SLOW_FALL}/slow_fall is taken with a Reaction, which another record "
            "of this Turn takes; their order against the fall is not established",
        )
    return reaction_spent(document, me)


def slow_fall_ready(
    mover: TurnCharacter,
    expression: str,
    encounter: bool | None,
    read: (
        Callable[
            [], tuple[TurnCoordination | None, Sequence[ResolvedAdjudicationRecord]]
        ]
        | None
    ) = None,
) -> None:
    """Before a fall's die: refuse where Slow Fall would be offered and its
    Reaction cannot be judged (:func:`_slow_fall_answer`): where the Turn did
    not establish whether an encounter tracks it, or, in a tracked encounter,
    where *read* (the Turn's coordination and its records so far) cannot
    settle it (:func:`reaction_spent_in`)."""
    index = mover.index
    if not expression or index is None or encounter is False:
        return
    if _descent(mover, index) is not None or _slow_fall(mover, index) is None:
        return
    state = mover.stored.state
    down = (state.death_state is not None and state.death_state.dead) or (
        state.hit_points is None or state.hit_points.current <= 0
    )
    if down or cannot_act(mover, ActionCost.REACTION) is not None:
        return
    if not _takes(mover, _most(expression)):
        return
    if encounter is None or read is None:
        _slow_fall_unreadable(encounter)
    if encounter:
        reaction_spent_in(mover, *read())


def _slow_fall_unreadable(encounter: bool | None) -> NoReturn:
    where = (
        "in a tracked encounter the Turn's coordination does not record, so "
        "this fall cannot read the mover's Reaction or record it spent"
        if encounter
        else "where the Turn did not establish whether an encounter tracks "
        "the mover's Reaction"
    )
    raise AdjudicationRefusal(
        RefusalKind.UNSUPPORTED_CAPABILITY,
        f"{SLOW_FALL}/slow_fall is taken with a Reaction; the mover falls {where}",
    )


_FALL_LABEL = re.compile(r"Falling (\d+) ft")


def fall_depth(described: RollRequest) -> int | None:
    """The depth of the fall *described* is the die of (exactly as
    :func:`.movement.fall_request` describes it), or ``None``."""
    found = _FALL_LABEL.fullmatch(described.label)
    if found is None:
        return None
    depth = int(found.group(1))
    return depth if described == fall_request(depth, described.roller) else None


class FallRefused(AdjudicationRefusal):
    """A fall refused before its die, naming nothing: the fall is into a
    hidden pit, which a refusal naming it would disclose (#231 M1). The
    precise refusal is the cause, and is logged."""


class FallGuard:
    """The move's dice (issue #211), checking the mover's fall protections
    before the fall's die is drawn (#231 M1). *check* receives the fall's
    roller, depth and expression and raises a refusal; every die passes
    through to *dice* unchanged."""

    def __init__(
        self,
        dice: DiceService,
        check: Callable[[tuple[str, str], int, str], None],
    ) -> None:
        self._dice = dice
        self._check = check

    def roll(self, expression: str) -> DiceResult:
        return self._dice.roll(expression)

    def check(self, expression: str, described: RollRequest) -> None:
        """The checks :meth:`roll_described` runs before a fall's die, alone:
        for a fall whose die is drawn later, on a sequence's ledger (#231 M2,
        the Sojourner's own die in a player-rolled story)."""
        depth = fall_depth(described)
        if depth is None:
            return
        try:
            self._check(described.roller, depth, expression)
        except AdjudicationRefusal as exc:
            _log.warning("a fall was refused before its die: %s", exc)
            raise FallRefused(
                exc.kind, "the move could not be resolved; nothing was rolled"
            ) from exc

    def roll_described(self, expression: str, described: RollRequest) -> DiceResult:
        self.check(expression, described)
        return request(self._dice, expression, described)


def _slow_fall_answer(
    fall: FallRoll,
    mover: TurnCharacter,
    reduction: int,
    authorities: dict[str, str],
    dice: SequenceDice | None,
    needs_prone: Callable[[int], None],
    coordination: TurnCoordination | None,
    records: Sequence[ResolvedAdjudicationRecord],
) -> tuple[int, dict[str, object]]:
    """The fall's damage as Slow Fall's question leaves it, and its record.
    Offered (``classes.md``:5117 "you can take a Reaction") when the full
    damage would be taken and the mover can react; everything either answer
    needs is settled first, so nothing refuses after the choice.

    Its Reaction is tracked only in an encounter (``fall.encounter``): there
    it is read from *coordination*, the document the Turn commits against
    (:func:`reaction_spent_in`); spent, nothing is offered. Used, the record
    carries the Reaction, spent with the delivering Turn until the start of
    the mover's next turn. Where the Turn did not establish the encounter,
    the fall refuses. The reduction applies before Resistance
    (``playing-the-game.md``:1189)."""
    record: dict[str, object] = {
        "feature": f"{SLOW_FALL}/slow_fall",
        "reduction": reduction,
        "authorities": authorities,
    }
    full = take_damage(
        mover, fall.total, DamageType.BLUDGEONING, critical=False, relentless=True
    )
    state = mover.stored.state
    down = (state.death_state is not None and state.death_state.dead) or (
        state.hit_points is None or state.hit_points.current <= 0
    )
    if full.taken <= 0:
        return fall.total, record | {"result": "not_offered", "reason": "no_damage"}
    if down or cannot_act(mover, ActionCost.REACTION) is not None:
        return fall.total, record | {"result": "not_offered", "reason": "cannot_react"}
    if fall.encounter is None:
        _slow_fall_unreadable(None)
    if fall.encounter:
        taken = reaction_spent_in(mover, coordination, records)
        assert mover.index is not None  # noqa: S101 — read with Slow Fall
        reaction = certify_fall(mover.index, "slow_fall_reaction")["fingerprint"]
        record["authorities"] = authorities | {"rule:glossary.reaction": reaction}
        if taken:
            return fall.total, record | {
                "result": "not_offered",
                "reason": "reaction_spent",
            }
    if dice is None or getattr(type(dice), "decide", None) is None:
        raise AdjudicationRefusal(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{SLOW_FALL}/slow_fall is the player's choice and this route has no "
            "decision source to offer it",
        )
    reduced = max(0, fall.total - reduction)
    needs_prone(fall.total)
    needs_prone(reduced)
    chosen = decide(
        dice,
        DecisionRequest(
            decider=("character", str(mover.subject_id)),
            prompt=(
                f"You fall. Use your Reaction to reduce the damage you take from "
                f"the fall by {reduction} (Slow Fall)?"
            ),
            options=(
                DecisionOption(USE_SLOW_FALL, f"Use Slow Fall (-{reduction})", ()),
                DecisionOption(FULL_DAMAGE, "No, take the full damage", ()),
            ),
            source_refs=(f"{SLOW_FALL}/slow_fall",),
        ),
    )
    if chosen == USE_SLOW_FALL:
        # Outside an encounter no Reaction is tracked (coordination.reaction_spent).
        spent = "spent" if fall.encounter else "not_tracked"
        return reduced, record | {"result": "used", "reaction": spent}
    if chosen == FULL_DAMAGE:
        return fall.total, record | {"result": "declined"}
    raise AdjudicationRefusal(
        RefusalKind.INVALID_SELECTION, f"{chosen!r} is not a Slow Fall option"
    )


def relentless_asked(fall: FallRoll, mover: TurnCharacter) -> bool:
    """Whether *fall* would offer *mover* Relentless Rage's save: it is
    raging with the feature and the fall's damage drops it to 0 without
    killing it (:func:`.damage.with_relentless_rage`). A worn Ring leaves no
    damage; Slow Fall's answer is not known yet, so either amount counts.

    #231 M1: nor is a reroll's. The mover's post-roll reroll of the fall's
    die (Heroic Inspiration: one die, :func:`.rerolls.choices`) is asked
    before the damage, and the save a resumed sequence reaches is never
    scanned again (``sequence._replay``), so every total one reroll of an
    eligible die can leave counts too.

    #231 M2: a die not drawn yet (the Sojourner's own, in a player-rolled
    story) can show any total its expression can, so each of them counts."""
    from afterworlds.pipeline.rpg import rage

    index = mover.index
    unrolled = bool(fall.expression) and not fall.raw_rolls
    if (fall.total <= 0 and not unrolled) or not rage.relentless_holder(mover):
        return False
    assert index is not None  # noqa: S101 — a holder's authority is resolved
    if fall.expression and _descent(mover, index) is not None:
        return False
    if unrolled:
        count, sides, _, _ = parse_expression(fall.expression)
        amounts = set(range(count, count * sides + 1))
    else:
        amounts = {fall.total, *(_rerolled(fall, mover) if fall.expression else ())}
    slow = _slow_fall(mover, index) if fall.expression else None
    if slow is not None:  # either answer may be the one that drops it to 0
        amounts |= {max(0, a - slow[0]) for a in amounts}
    return any(
        take_damage(
            mover, amount, DamageType.BLUDGEONING, critical=False, relentless=True
        ).outcome
        == "unconscious_and_dying"
        for amount in amounts
        if amount > 0
    )


def _rerolled(fall: FallRoll, mover: TurnCharacter) -> set[int]:
    """The fall's totals after the mover rerolls one die of its pool
    (:func:`.rerolls.choices`: a die whose face a held reroll applies to; a
    second ability rerolls only that same die, so no other total is
    reachable)."""
    from afterworlds.pipeline.rpg import rerolls

    holder = rerolls.holder_of(mover)
    if holder is None:
        return set()
    _, sides, _, _ = parse_expression(fall.expression)
    purpose = fall_request(fall.depth_ft, ("character", str(mover.sheet_id))).purpose
    return {
        fall.total - face + k
        for source in (holder.luck, holder.heroic)
        if source is not None
        for face in set(fall.raw_rolls)
        if source.applies(purpose, sides, face)
        for k in range(1, sides + 1)
    }


def fall_record(
    fall: FallRoll,
    mover: TurnCharacter,
    *,
    gm_cheating: bool,
    dice: SequenceDice | None = None,
    coordination: TurnCoordination | None = None,
    records: Sequence[ResolvedAdjudicationRecord] = (),
) -> tuple[ResolvedAdjudicationRecord, WriterAdjudicationView]:
    """The fall's record and Writer view for *mover*, or a typed refusal
    (``AdjudicationRefusal``) when its authority can't settle the damage.
    *dice*: a sequence's decision source, which offers Relentless Rage's
    save at a drop to 0 (:func:`.damage.with_relentless_rage`); without
    one, that drop refuses (the save is never silently skipped).
    *coordination* and *records*: where Slow Fall's Reaction is read in an
    encounter (:func:`reaction_spent_in`)."""
    descent: int | None = None
    slow: tuple[int, dict[str, str]] | None = None
    certificate: dict[str, object] | None = None
    if fall.expression:  # a fall too short to roll has no damage to change
        refuse_fall_contributors(mover)
        assert mover.index is not None  # noqa: S101 — checked just above
        descent = _descent(mover, mover.index)
        certificate = _certified(
            mover.index, damaged=descent is None and fall.total > 0
        )
        if descent is not None:
            _deeper(descent, fall.depth_ft)
        else:
            slow = _slow_fall(mover, mover.index)
            if fall.total > 0:
                _damage_checks(mover, fall.total)
    effects: list[SheetEffect] = []
    reaction: ReactionRef | None = None
    damage: dict[str, object] | None = None
    outcome = "none"
    taken = 0
    # A raging mover's Resistance rests on Rage (none certified otherwise).
    templates = template_digests(mover)
    # Prone's authority is read before any damage or decision: a fall that
    # cannot settle Prone refuses before Relentless Rage is ever asked.
    immune: bool | AdjudicationRefusal = False
    if fall.prone:
        _prone_authority(mover)
        try:
            immune = condition_immune(mover, ConditionKind.PRONE)
        except AdjudicationRefusal as exc:
            immune = exc  # refuses only where Prone turns out to be needed

    def needs_prone(amount: int) -> None:
        """Refuse where *amount* would need the Prone that cannot be settled."""
        if not isinstance(immune, AdjudicationRefusal) or amount <= 0:
            return
        found = take_damage(
            mover,
            amount,
            DamageType.BLUDGEONING,
            critical=False,
            relentless=dice is not None,
        )
        if found.taken > 0 and found.outcome not in _DEAD:
            raise immune

    if descent is not None:
        # "take no damage from falling": nothing is taken, so not Prone.
        assert mover.index is not None  # noqa: S101 — read with the descent
        damage = {
            "taken": 0,
            "outcome": "none",
            "prevented_by": f"{RING}/ring_of_feather_falling",
            "feet_per_round": descent,
            "authority": certify_template(mover.index, RING),
        }
    elif fall.total > 0:
        amount, asked = fall.total, None
        if slow is not None:
            amount, asked = _slow_fall_answer(
                fall, mover, slow[0], slow[1], dice, needs_prone, coordination, records
            )
        if amount > 0:
            result = take_damage(
                mover,
                amount,
                DamageType.BLUDGEONING,
                critical=False,
                relentless=dice is not None,
            )
            # Whether Prone is needed rests on the damage taken and on death
            # alone, which neither Relentless answer changes: settled here,
            # before the question.
            needs_prone(amount)
            if dice is not None:
                result = with_relentless_rage(mover, result, dice)
            effects.extend(result.effects)
            damage = result.provenance()
            outcome = result.outcome
            taken = result.taken
        else:  # Slow Fall took it all
            damage = {"taken": 0, "outcome": "none"}
        if asked is not None:
            damage["slow_fall"] = asked
            if asked.get("reaction") == "spent":
                # Committed with the delivering Turn (_commit_turn_edges).
                reaction = ReactionRef(
                    trigger_id=SLOW_FALL_TRIGGER,
                    reactor=SubjectRef(kind="character", subject_id=mover.sheet_id),
                    taken=True,
                )
    prone = "not_applicable"
    if fall.prone:
        if taken == 0:
            # "lands Prone unless it avoids taking any damage from the fall"
            prone = "no_damage"
        elif outcome in _DEAD:
            prone = "dead"
        elif immune:
            prone = "immune"
        elif any(
            c.condition is ConditionKind.PRONE
            for c in mover.stored.state.conditions or ()
        ):
            prone = "already_prone"
        else:
            prone = "applied"
            effects.append(
                SheetEffect(
                    target="prone",
                    operation="apply_condition",
                    value_json=json.dumps(
                        {
                            "instance_id": new_id(),
                            "condition": ConditionKind.PRONE.value,
                            "visibility": ConditionVisibility.VISIBLE.value,
                            "source": {
                                "record_key": "glossary.falling",
                                "component_key": "prone_on_landing",
                            },
                        }
                    ),
                    subject_kind="character",
                    subject_id=mover.sheet_id,
                )
            )
    label = f"Falling {fall.depth_ft} ft"
    record = ResolvedAdjudicationRecord(
        check_label=label,
        visibility=RollVisibility.SHOWN,
        expression=fall.expression,
        raw_rolls=fall.raw_rolls,
        modifiers_json=json.dumps(
            {
                "operation": "fall",
                "depth_ft": fall.depth_ft,
                "damage_type": DamageType.BLUDGEONING.value,
                "damage": damage,
                "prone": prone,
                "source_refs": ["glossary.falling"],
                **({"templates": templates} if templates else {}),
                **({"certificate": certificate} if certificate else {}),
                # #231 M2 (#267): a fall from flight lost, and what that
                # flight was certified on (spatial_turn.flight_authorities).
                **({"flight": dict(fall.flight)} if fall.flight else {}),
            },
            sort_keys=True,
        ),
        total=fall.total,
        outcome="undetermined",
        sheet_effects=tuple(effects),
        source="ai",
        gm_cheating_at_roll=gm_cheating,
        reaction=reaction,
    )
    return record, writer_view(record, mover.sheet_id)


def fall_stored(fall: FallRoll) -> dict[str, object]:
    """What a sequence keeps of *fall*: never its die (that is a ledger step)."""
    return {
        "depth_ft": fall.depth_ft,
        "expression": fall.expression,
        "prone": fall.prone,
        # Kept only when established, so the resumed fall reads it as asked.
        **({} if fall.encounter is None else {"encounter": fall.encounter}),
        # #231 M2 (#267): only for a fall from flight, so others read the same.
        **({"flight": dict(fall.flight)} if fall.flight else {}),
    }


def fall_from(stored: dict[str, object]) -> FallRoll:
    encounter = stored.get("encounter")
    flight = stored.get("flight")
    return FallRoll(
        depth_ft=int(stored["depth_ft"]),  # type: ignore[call-overload]
        expression=str(stored["expression"]),
        raw_rolls=(),
        total=0,
        prone=bool(stored["prone"]),
        encounter=None if encounter is None else bool(encounter),
        flight=(
            tuple(sorted((str(k), str(v)) for k, v in flight.items()))
            if isinstance(flight, dict)
            else ()
        ),
    )


def is_fall(record: ResolvedAdjudicationRecord) -> bool:
    """Whether *record* is a fall's: any other record's provenance, however
    shaped, is simply not one."""
    try:
        facts = json.loads(record.modifiers_json)
    except ValueError:
        return False
    return isinstance(facts, dict) and facts.get("operation") == "fall"


def writer_view(
    record: ResolvedAdjudicationRecord, mover: UUID | None
) -> WriterAdjudicationView:
    """A fall record's Writer view, from the record and the falling acting
    character's sheet id (a sequence's delivery rebuilds it from its
    ledger)."""
    from afterworlds.pipeline.rpg.adapter import own_hit_points

    facts = json.loads(record.modifiers_json)
    damage = facts["damage"]
    summary = _summary(
        facts["depth_ft"],
        damage,
        "none" if damage is None else damage["outcome"],
        facts["prone"],
    )
    # The fall's own text names the damage; add only the Hit Points lines.
    return WriterAdjudicationView(
        check_label=record.check_label,
        visibility=RollVisibility.SHOWN,
        player_facing_summary=" ".join((summary, *own_hit_points(record, mover))),
        total=record.total,
    )


def _prone_authority(mover: TurnCharacter) -> None:
    if not _prone_needs_damage(mover):
        raise AdjudicationRefusal(
            RefusalKind.MISSING_AUTHORITY,
            "glossary.falling › prone_on_landing: not Prone on any damage",
        )


def _prone_needs_damage(mover: TurnCharacter) -> bool:
    """Whether the mover's authority lands it Prone on any damage from the
    fall: ``prone_on_landing`` applies on the ``any_damage`` outcome."""
    index = mover.index
    record = index.record("glossary.falling") if index is not None else None
    if record is None:
        return False
    whens = [
        c.applies_when
        for c in record.components
        if c.semantic_key == "prone_on_landing"
    ]
    return (
        len(whens) == 1
        and whens[0] is not None
        and whens[0].kind is ApplicabilityKind.DAMAGE_OUTCOME
        and whens[0].damage_outcome is DamageOutcome.ANY_DAMAGE
        and not whens[0].negated
    )


def _summary(
    depth_ft: int, damage: dict[str, object] | None, outcome: str, prone: str
) -> str:
    parts = [f"Fell {depth_ft} ft"]
    if damage is not None and damage.get("prevented_by"):
        parts.append(
            "descended slowly with the Ring of Feather Falling and took no damage"
        )
    elif damage is not None:
        slow = damage.get("slow_fall")
        if isinstance(slow, dict) and slow.get("result") == "used":
            parts.append(f"used Slow Fall to reduce the damage by {slow['reduction']}")
        parts.append(f"took {damage['taken']} bludgeoning damage")
        relentless = damage.get("relentless_rage")
        if isinstance(relentless, dict) and relentless.get("result") == "succeeded":
            parts.append(
                "would have dropped to 0 Hit Points, but Relentless Rage kept them "
                f"standing at {relentless['hit_points']} Hit Points"
            )
        endured = damage.get("relentless_endurance")
        if isinstance(endured, dict) and endured.get("result") == "used":
            parts.append(
                "was reduced to 0 Hit Points, but Relentless Endurance dropped them "
                f"to {endured['hit_points']} Hit Point instead"
            )
        follows = {
            "unconscious_and_dying": "dropped to 0 Hit Points, Unconscious",
            "death_save_failure": "already at 0 Hit Points, failed a death save",
            "died": "died",
            "died_massive_damage": "died",
            "already_dead": "was already dead",
        }.get(outcome)
        if follows is not None:
            parts.append(follows)
    if prone == "applied":
        parts.append("landed Prone")
    return ", ".join(parts) + "."
