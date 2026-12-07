"""Sheet legality -- CRD Issue 15d, acceptance criterion 2: the Hit Point
maximum.

CRD Issue 2b stores the maximum (ADR-0003) and validates identities; it never
certified that a maximum is the one the character's build states. This module
does, from the bound Rules Package and the sheet's recorded evidence
(:class:`~afterworlds.models.dnd5e_state.HitPointGain`): the class's level 1
amount, each later level's rolled Hit Point Die or permitted fixed value, the
Constitution modifier, and the increases a held source states.

Three outcomes, never two. A maximum is legal (no failure), illegal
(``INCONSISTENT`` / ``BOUND_EXCEEDED``, naming the expected value), or **not
established** (``MISSING_AUTHORITY`` / ``MISSING_STATE``): the package states
no rule, the sheet records no evidence, or an input cannot be determined.
Not established is never treated as legal and never as invented.

Every rule value comes from :class:`HitPointRules`; no die size or table
amount is written here. Current Hit Points, temporary Hit Points and a
recorded ``maximum_reduction`` are not read: only the stored maximum is
judged.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from typing import Literal

from afterworlds.ingestion.mechanical.representation import AbilityScore, DieSize
from afterworlds.models.dnd5e_state import (
    AbilityAdjustment,
    Dnd5eCharacterState,
    GrantSource,
)
from afterworlds.pipeline.rpg import grants
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.errors import FailureCode, StateFailure

__all__ = [
    "HitPointIncrease",
    "HitPointRules",
    "hit_point_failures",
    "hit_point_rules",
    "revision_failures",
]

_MAXIMUM = "hit_points.maximum"


@dataclass(frozen=True)
class HitPointIncrease:
    """One stated increase of the maximum, held through its source record."""

    record_key: str
    component_key: str
    amount: int
    per: Literal["once", "level_gained"]
    #: Count only levels gained in this class; ``None`` counts every level.
    class_key: str | None = None


@dataclass(frozen=True)
class HitPointRules:
    """What a binding states about a character's Hit Point maximum."""

    dice: Mapping[str, DieSize]
    level_1: Mapping[str, int]
    fixed: Mapping[str, int]
    #: The least a later level adds (rolled or fixed, modifier included).
    minimum_gain: int
    #: The character level at which the level 1 amount is gained.
    level_1_at_character_level: int
    increases: tuple[HitPointIncrease, ...] = ()


def hit_point_rules(index: AuthorityIndex) -> HitPointRules | None:
    """The Hit Point rules *index* states, or ``None`` when it states none.

    Representation schema 24 has no fact family for a class's Hit Point Die,
    the level 1 and fixed amounts or a maximum increase, so no accepted
    binding states them: every one answers ``None``. The reviewed successor
    that types them is raw candidate C13 (``review-15d-m1/candidate-c13/``);
    its schema lands only with a recorded successor, and reading those facts
    lands here with it.
    """
    del index
    return None


def _fail(code: FailureCode, path: str, detail: str) -> StateFailure:
    return StateFailure(code, path, detail)


_NO_AUTHORITY = _fail(
    FailureCode.MISSING_AUTHORITY,
    _MAXIMUM,
    "the bound Rules Package states no typed Hit Point rule (class Hit Point "
    "Die, level 1 and per-level amounts), so a Hit Point maximum cannot be "
    "validated or changed under it",
)


def hit_point_failures(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> tuple[StateFailure, ...]:
    """Why *state*'s stored maximum is illegal or not established; empty when
    it is exactly what its build and recorded evidence state."""
    rules = hit_point_rules(index)
    if rules is None:
        return (_NO_AUTHORITY,)
    return tuple(_legal(index, rules, state))


def _inputs(state: Dnd5eCharacterState) -> tuple[object, ...]:
    """Everything the maximum is decided from.

    A sheet with sourced increases has its Constitution judged by
    ``grants.ability_score``, which validates every increase (a pattern spans
    abilities) against what entitles it: the feats and background held, the
    choices they cite, and the base scores a feat's prerequisite reads. Those
    are inputs too, or a revision could drop an increase's source and keep
    the maximum it paid for.
    """
    adjustments = state.ability_adjustments or ()
    entitling: tuple[object, ...] = ()
    if adjustments:
        feats = state.feats or ()
        cited = (
            {a.source.choice_id for a in adjustments}
            | {f.source.choice_id for f in feats}
            | {i for f in feats for i in f.choice_ids}
        )
        entitling = (
            state.ability_scores,
            adjustments,
            feats,
            state.background,
            tuple(c for c in state.choices or () if c.choice_id in cited),
        )
    return (
        state.classes,
        state.level_history,
        state.hit_point_gains,
        None if state.hit_points is None else state.hit_points.maximum,
        None if state.ability_scores is None else state.ability_scores.constitution,
        state.species,
        *entitling,
    )


def revision_failures(
    index: AuthorityIndex, stored: Dnd5eCharacterState, proposed: Dnd5eCharacterState
) -> tuple[StateFailure, ...]:
    """Why replacing *stored* with *proposed* is refused (advancement and
    repair). A revision that changes nothing the maximum is decided from is
    not an affected operation and is not judged."""
    if _inputs(stored) == _inputs(proposed):
        return ()
    rules = hit_point_rules(index)
    if rules is None:
        return (_NO_AUTHORITY,)
    return tuple(_kept(stored, proposed)) or tuple(_legal(index, rules, proposed))


def _kept(
    stored: Dnd5eCharacterState, proposed: Dnd5eCharacterState
) -> Iterator[StateFailure]:
    """Levels gained and evidence already recorded are never rewritten:
    otherwise a repair could record whatever rolls sum to any maximum."""
    for name in ("level_history", "hit_point_gains"):
        old = getattr(stored, name)
        if old is None:
            continue
        new = getattr(proposed, name) or ()
        if tuple(new[: len(old)]) != tuple(old):
            yield _fail(
                FailureCode.INCONSISTENT,
                name,
                f"the {len(old)} recorded level(s) are kept as recorded; a "
                "revision only adds levels after them",
            )


def _acquired(
    index: AuthorityIndex, state: Dnd5eCharacterState, source: GrantSource
) -> tuple[int, int]:
    """The earliest and latest character level at which *source*'s increase
    was gained; 0 is creation. A background's or species' is held from
    creation, a class feature's (or a feat chosen through one) from a level
    the class's progression states. Which of several such levels, or when any
    other source was gained, is not recorded: that is the whole range."""
    assert state.classes is not None and state.level_history is not None
    history = state.level_history
    origins = {o.record_key for o in (state.species, state.background) if o}
    feats = [f for f in state.feats or () if f.feat_record_key == source.record_key]
    owners = [f for f in feats if source.choice_id in f.choice_ids] or feats
    levels: list[int] = []
    for key in {f.source.record_key for f in owners} or {source.record_key}:
        if key in origins:
            levels.append(0)
            continue
        gained = [
            [n for n, k in enumerate(history, start=1) if k == c.class_record_key][
                entry.level - 1
            ]
            for c in state.classes
            for entry in index.progression(c.class_record_key)
            if entry.entitlement_key == key and entry.level <= c.level
        ]
        levels += gained or [0, len(history)]
    return min(levels), max(levels)


def _modifiers(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> tuple[int, list[tuple[int, int]]]:
    """The Constitution modifier now, and the least and greatest it can have
    been when each level's Hit Points were gained.

    A level's Hit Points are gained before that level's features and feats
    (SRD "Gaining a Level", steps 2 then 3 and 5), so a level counts only
    the increases gained before it. Each score is ``grants.ability_score``'s
    own, over the increases held by then.
    """
    assert state.level_history is not None
    adjustments = state.ability_adjustments or ()

    def group(a: AbilityAdjustment) -> tuple[str, str | None, str | None]:
        return (a.source.record_key, a.source.component_key, a.source.choice_id)

    when = {
        group(a): _acquired(index, state, a.source)
        for a in adjustments
        if a.ability is AbilityScore.CONSTITUTION
    }
    known: dict[frozenset[object], int] = {}

    def modifier(level: int, bound: int) -> int:
        later = frozenset(g for g, levels in when.items() if levels[bound] >= level)
        if later not in known:
            held = tuple(a for a in adjustments if group(a) not in later)
            then = state.model_copy(update={"ability_adjustments": held})
            score, _ = grants.ability_score(index, then, AbilityScore.CONSTITUTION)
            known[later] = (score - 10) // 2
        return known[later]

    count = len(state.level_history)
    # Now, first: an increase the sheet is not entitled to refuses here.
    return modifier(count + 1, 1), [
        (modifier(n, 1), modifier(n, 0)) for n in range(1, count + 1)
    ]


def _legal(
    index: AuthorityIndex, rules: HitPointRules, state: Dnd5eCharacterState
) -> Iterator[StateFailure]:
    missing = [
        name
        for name in ("classes", "level_history", "ability_scores", "hit_points")
        if getattr(state, name) is None
    ]
    if missing:
        for name in missing:
            yield _fail(FailureCode.MISSING_STATE, name, "not recorded")
        return
    assert state.classes is not None and state.level_history is not None
    assert state.hit_points is not None
    history = state.level_history
    blocked = False
    for c in state.classes:
        path = f"classes[{c.class_record_key}]"
        die = rules.dice.get(c.class_record_key)
        if (
            die is None
            or c.class_record_key not in rules.fixed
            or c.class_record_key not in rules.level_1
        ):
            blocked = True
            yield _fail(
                FailureCode.MISSING_AUTHORITY,
                path,
                "the bound Rules Package states no Hit Point Die or amounts "
                "for this class",
            )
        elif c.hit_die != die:
            blocked = True
            yield _fail(
                FailureCode.INCONSISTENT,
                path,
                f"hit_die {c.hit_die} is not the class's stated {die}",
            )
    if blocked:
        return
    gains = state.hit_point_gains
    if gains is None:
        yield _fail(
            FailureCode.MISSING_STATE,
            "hit_point_gains",
            "record how each level's Hit Points were gained: "
            + "; ".join(_asked(rules, history)),
        )
        return
    if len(gains) != len(history):
        yield _fail(
            FailureCode.INCONSISTENT,
            "hit_point_gains",
            f"{len(gains)} gain(s) are recorded for {len(history)} level(s)",
        )
        return
    try:
        modifier, when_gained = _modifiers(index, state)
    except AdjudicationRefusal as refusal:
        # An increase its source does not grant is the sheet's own fault;
        # anything else leaves the modifier, and so the maximum, unknown.
        yield _fail(
            {
                RefusalKind.MISSING_STATE: FailureCode.MISSING_STATE,
                RefusalKind.INVALID_SELECTION: FailureCode.INCONSISTENT,
            }.get(refusal.kind, FailureCode.MISSING_AUTHORITY),
            "ability_adjustments",
            f"the Constitution modifier is not established: {refusal.detail}",
        )
        return
    expected = 0
    parts: list[str] = []
    failed = False
    for number, (class_key, gain) in enumerate(
        zip(history, gains, strict=True), start=1
    ):
        path = f"hit_point_gains[{number - 1}]"
        first = number == rules.level_1_at_character_level
        if first != (gain.method == "level_1"):
            failed = True
            yield _fail(
                FailureCode.INCONSISTENT,
                path,
                f"level {number} is recorded as {gain.method}; the level 1 "
                f"amount is gained at character level "
                f"{rules.level_1_at_character_level} only",
            )
            continue
        if first:
            expected += rules.level_1[class_key] + modifier
            parts.append(f"level {number} {class_key} {rules.level_1[class_key]}")
            continue
        faces = int(rules.dice[class_key].value[1:])
        if gain.roll is not None and gain.roll > faces:
            failed = True
            yield _fail(
                FailureCode.BOUND_EXCEEDED,
                path,
                f"a roll of {gain.roll} is not a result of {class_key}'s "
                f"{rules.dice[class_key].value}",
            )
            continue
        value = gain.roll if gain.roll is not None else rules.fixed[class_key]
        # The gain is floored with the modifier held when the level was
        # gained; each later modifier increase then adds 1 for this level.
        low, high = when_gained[number - 1]
        amounts = {
            max(rules.minimum_gain, value + then) + modifier - then
            for then in (low, high)
        }
        if len(amounts) > 1:
            # shortcut: bounds only, so increases that must have been gained
            # at different levels can refuse though every order agrees;
            # enumerate the orders if that refusal is ever met in play.
            failed = True
            yield _fail(
                FailureCode.MISSING_STATE,
                path,
                f"level {number}'s gain is raised to the minimum of "
                f"{rules.minimum_gain} if the Constitution modifier was "
                f"{low:+d} when that level was gained, and not if it was "
                f"{high:+d}; record evidence of the level at which each "
                "Constitution increase was gained",
            )
            continue
        (amount,) = amounts
        expected += amount
        raised = (
            f" raised to the minimum {rules.minimum_gain} at modifier {low:+d}"
            if value + low < rules.minimum_gain
            else ""
        )
        parts.append(f"level {number} {class_key} {gain.method} {value}{raised}")
    if failed:
        return
    parts.append(f"Constitution modifier {modifier:+d} for each level attained")
    for increase in rules.increases:
        where = f"{increase.record_key}/{increase.component_key}"
        if state.species is not None and state.species.record_key == (
            increase.record_key
        ):
            gained = [
                key
                for key in history[1:]
                if increase.class_key is None or key == increase.class_key
            ]
            amount = increase.amount * (1 if increase.per == "once" else len(gained))
            expected += amount
            parts.append(f"{where} {amount:+d}")
        elif any(
            c.subclass_record_key is not None
            and increase.record_key.startswith(f"{c.subclass_record_key}.")
            for c in state.classes
        ):
            # shortcut: a subclass feature's increase counts from the level
            # the feature is gained, which this check does not read yet;
            # compute it when subclass gain levels are validated (AC2).
            yield _fail(
                FailureCode.MISSING_AUTHORITY,
                _MAXIMUM,
                f"{where} increases the maximum from the level it is gained, "
                "which this check does not establish yet",
            )
            return
    if state.hit_points.maximum != expected:
        yield _fail(
            FailureCode.INCONSISTENT,
            _MAXIMUM,
            f"maximum {state.hit_points.maximum} is not the {expected} this "
            f"build states ({'; '.join(parts)}); record {expected}",
        )


def _asked(rules: HitPointRules, history: tuple[str, ...]) -> list[str]:
    """The evidence or choice each level needs, for a sheet that records none."""
    out = []
    for number, class_key in enumerate(history, start=1):
        if number == rules.level_1_at_character_level:
            out.append(f"level {number} {class_key}: level_1")
        else:
            out.append(
                f"level {number} {class_key}: the {rules.dice[class_key].value} "
                "result rolled, or fixed"
            )
    return out
