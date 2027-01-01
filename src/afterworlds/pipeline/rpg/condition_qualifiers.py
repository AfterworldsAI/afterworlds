"""CRD Issue 15d (#231) M2: the schema 40 (C28) qualifiers on a condition's
own roll facts, judged per condition instance.

Two qualifiers are executed, each only where the release types it:

* Grappled, ``target_role: condition_source`` negated (*"against any target
  other than the grappler"*, ``rules-glossary.md``:830). Owner decision A
  (30 Dec 2026, ``review-15d-m2/grapple/decision.md``): each active grapple
  (one recorded instance, its ``referent`` the grappler) imposes the
  Disadvantage when the target is not its own grappler; the roll has it once.
* Frightened, ``perception: condition_source_in_line_of_sight`` (*"while the
  source of fear is within line of sight"*, :820): the GameMaster states,
  per roll, whether each source is within the roller's line of sight
  (:class:`.models.rpg.ConditionSourceSight`). Where the scene's map places
  both, :func:`check_map` refuses a statement its geometry contradicts.

Recorded C27 types neither, so its components still refuse in every
consumer. Any other qualifier stays a refusal.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import TYPE_CHECKING

from afterworlds.models.dnd5e_state import ConditionInstance, SubjectReference
from afterworlds.models.rpg import ConditionSourceSight, SubjectRef
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.services.dnd5e_state.turn import TurnCreature, TurnSubject
from afterworlds.services.rules_authority.application import EffectiveFact

if TYPE_CHECKING:
    from afterworlds.pipeline.rpg.aura_reach import Placement

TARGET_ROLE = "target_role"
CONDITION_SOURCE = "condition_source"
PERCEPTION = "perception"
SOURCE_IN_SIGHT = "condition_source_in_line_of_sight"

__all__ = ["check_map", "executable", "holds", "sight_needed"]


def _value(x: object) -> object:
    return getattr(x, "value", x)


def _shape(ef: EffectiveFact) -> str | None:
    """Which executed qualifier *ef* carries, or ``None``."""
    q = ef.qualifier.applies_when if ef.qualifier is not None else None
    if q is None:
        return None
    # Read by value: the landed ApplicabilityKind/TargetRole/PerceptionRelation
    # members' values.
    kind = _value(getattr(q, "kind", None))
    if (
        kind == TARGET_ROLE
        and _value(getattr(q, "target_role", None)) == CONDITION_SOURCE
        and q.negated
    ):
        return TARGET_ROLE
    if (
        kind == PERCEPTION
        and _value(getattr(q, "perception", None)) == SOURCE_IN_SIGHT
        and not q.negated
    ):
        return PERCEPTION
    return None


def executable(ef: EffectiveFact) -> bool:
    """Whether *ef*'s own qualifier is one judged here."""
    return _shape(ef) is not None


def _ref(subject: TurnSubject) -> SubjectReference:
    if isinstance(subject, TurnCreature):
        return SubjectReference(kind="creature", subject_id=subject.subject_id)
    return SubjectReference(kind="character", subject_id=subject.subject_id)


def holds(
    ef: EffectiveFact,
    instance: ConditionInstance | None,
    roller: TurnSubject,
    other: TurnSubject | None,
    sight: Sequence[ConditionSourceSight],
    where: str,
) -> bool:
    """Whether *ef* applies to this roll by *roller* (against *other*, the
    attack's target), judged on the one condition *instance*: its recorded
    source and the GameMaster's *sight* statements. Refuses what is not
    established."""
    shape = _shape(ef)
    assert shape is not None  # noqa: S101 — callers ask executable() first
    source = instance.referent if instance is not None else None
    if source is None:
        raise AdjudicationRefusal(
            RefusalKind.MISSING_STATE,
            f"{where} turns on the condition's source, which is not recorded",
        )
    if shape == TARGET_ROLE:
        if other is None:
            raise AdjudicationRefusal(
                RefusalKind.MISSING_STATE, f"{where} turns on the roll's target"
            )
        return _ref(other) != source
    me = _ref(roller)
    stated = [
        s.in_line_of_sight
        for s in sight
        if (s.subject.kind, s.subject.subject_id) == (me.kind, me.subject_id)
        and (s.source.kind, s.source.subject_id) == (source.kind, source.subject_id)
    ]
    if len(stated) != 1:
        raise AdjudicationRefusal(
            RefusalKind.MISSING_STATE,
            f"{where}: whether its source is within the roller's line of sight "
            "is stated once in source_sight for this roll",
        )
    return stated[0]


def sight_needed(subject: TurnSubject) -> tuple[SubjectRef, ...]:
    """The sources *subject*'s recorded conditions name, for the sight a roll
    may need stated (a prompt aid; the judge is :func:`holds`)."""
    seen: list[SubjectRef] = []
    for c in subject.stored.state.conditions or ():
        r = c.referent
        if r is not None and r.kind != "cast_member":
            ref = SubjectRef(kind=r.kind, subject_id=r.subject_id)
            if ref not in seen:
                seen.append(ref)
    return tuple(seen)


def check_map(
    placement: Placement | None,
    sight: Iterable[ConditionSourceSight],
    subjects: Iterable[TurnSubject],
) -> None:
    """Refuse a sight statement the scene's map contradicts (#211: the map
    reports geometry, Sojourn decides): stated in line of sight while every
    line between the two is blocked, or out of it while one is clear. A
    coarse, stale or missing placement leaves the statement standing."""
    if placement is None:
        return
    from afterworlds.mapper.geometry import sight_line
    from afterworlds.mapper.models import token_squares

    by_key = {(_ref(s).kind, _ref(s).subject_id): s for s in subjects}
    for stated in sight:
        a = by_key.get((stated.subject.kind, stated.subject.subject_id))
        b = by_key.get((stated.source.kind, stated.source.subject_id))
        one = placement.token(a) if a is not None else None
        other = placement.token(b) if b is not None else None
        if one is None or other is None:
            continue
        mine, theirs = token_squares(one), token_squares(other)
        if not mine or not theirs:
            continue
        clear = any(
            sight_line(
                placement.snapshot, s, t, ignore=(one.token_id, other.token_id)
            ).clear
            for s in mine
            for t in theirs
        )
        if clear != stated.in_line_of_sight:
            precise = AdjudicationRefusal(
                RefusalKind.INVALID_SELECTION,
                "source_sight does not match the scene's map: "
                + (
                    "a line between them is clear" if clear else "every line is blocked"
                ),
            )
            if not placement.hidden([x for x in (a, b) if x is not None]):
                raise precise
            from afterworlds.pipeline.rpg.aura_reach import _GENERIC

            raise AdjudicationRefusal(
                RefusalKind.INVALID_SELECTION, _GENERIC
            ) from precise
