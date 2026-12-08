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

from collections import defaultdict
from collections.abc import Generator, Iterable, Iterator, Mapping
from dataclasses import dataclass
from itertools import permutations, product
from typing import Literal

from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    ClassHitPointsFact,
    ClassHitPointsWhen,
    DieSize,
    HitPointDieFact,
    HitPointIncreasePer,
    HitPointMaximumIncreaseFact,
    LevelHitPointGainFact,
    MulticlassHitPointsFact,
    ProgressionEntryFact,
)
from afterworlds.models.dnd5e_state import AbilityAdjustment, Dnd5eCharacterState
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
    "stated_maximum",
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
    #: The class level at which the source is gained, read from the source
    #: component's own ``progression_entry``; ``None`` when it states none.
    gained_at_class_level: int | None = None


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

    Read from the five schema-25 families the recorded C13 successor types
    (``review-15d-m1/recording-c13/``). A binding recorded before it (C12 and
    earlier) states none and answers ``None``; so does one that lacks the
    gain rule, the multiclass rule or the Constitution rule the check
    applies, which is refused rather than half-read.
    """
    dice: dict[str, DieSize] = {}
    level_1: dict[str, int] = {}
    fixed: dict[str, int] = {}
    increases: list[HitPointIncrease] = []
    gain: LevelHitPointGainFact | None = None
    level_1_at: int | None = None
    per_modifier_point = False
    for record_key, record in index.records.items():
        for component in record.components:
            facts = [f.fact for f in component.facts]
            gained = [f.level for f in facts if isinstance(f, ProgressionEntryFact)]
            for fact in facts:
                if isinstance(fact, HitPointDieFact):
                    dice[record_key] = fact.die
                elif isinstance(fact, ClassHitPointsFact):
                    if fact.plus_modifier is AbilityScore.CONSTITUTION:
                        table = (
                            level_1
                            if fact.when is ClassHitPointsWhen.LEVEL_1
                            else fixed
                        )
                        table[fact.class_key] = fact.base
                elif isinstance(fact, LevelHitPointGainFact):
                    gain = fact
                elif isinstance(fact, MulticlassHitPointsFact):
                    level_1_at = fact.level_1_hit_points_at_character_level
                elif isinstance(fact, HitPointMaximumIncreaseFact):
                    if (
                        fact.per
                        is HitPointIncreasePer.LEVEL_ATTAINED_PER_MODIFIER_POINT
                    ):
                        # What lets the check apply the current Constitution
                        # modifier to every level attained.
                        per_modifier_point = (fact.amount, fact.modifier) == (
                            1,
                            AbilityScore.CONSTITUTION,
                        )
                        continue
                    increases.append(
                        HitPointIncrease(
                            record_key=record_key,
                            component_key=component.semantic_key,
                            amount=fact.amount,
                            per=(
                                "once"
                                if fact.per is HitPointIncreasePer.ONCE
                                else "level_gained"
                            ),
                            class_key=fact.class_key,
                            gained_at_class_level=(
                                gained[0] if len(gained) == 1 else None
                            ),
                        )
                    )
    if (
        gain is None
        or level_1_at is None
        or not per_modifier_point
        or gain.plus_modifier is not AbilityScore.CONSTITUTION
    ):
        return None
    return HitPointRules(
        dice=dice,
        level_1=level_1,
        # The fixed table is usable only where the gain rule permits it.
        fixed=fixed if gain.or_fixed_value else {},
        minimum_gain=gain.minimum_total,
        level_1_at_character_level=level_1_at,
        increases=tuple(
            sorted(increases, key=lambda i: (i.record_key, i.component_key, i.per))
        ),
    )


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
        cited = {a.source.choice_id for a in adjustments} | {
            f.source.choice_id for f in feats
        }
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


_Group = tuple[str, str | None, str | None]


def _group(a: AbilityAdjustment) -> _Group:
    """The increase an adjustment is part of: a source, and its choice."""
    return (a.source.record_key, a.source.component_key, a.source.choice_id)


def _histories(
    index: AuthorityIndex, state: Dnd5eCharacterState, groups: tuple[_Group, ...]
) -> set[tuple[int, ...]]:
    """Every way the record allows *groups*' increases to have been gained:
    one character level per group, 0 being creation.

    A background's or species' is held from creation. A class feature's, or
    a feat chosen through one, was gained at a level the class's progression
    states; selections made through one feature were made at different such
    levels, and which took which is not recorded. When any other source was
    gained is not recorded at all: creation and the latest level bound it.
    """
    assert state.classes is not None and state.level_history is not None
    history = state.level_history
    origins = {o.record_key for o in (state.species, state.background) if o}
    feats = state.feats or ()
    # What was gained at a source's levels: the feat selections made through
    # it (by position), and the increases no feat selection earned.
    pools: dict[str, list[object]] = defaultdict(list)
    for position, feat in enumerate(feats):
        pools[feat.source.record_key].append(position)
    earned_by: list[object] = []
    for g in groups:
        of_feat = [i for i, f in enumerate(feats) if f.feat_record_key == g[0]]
        owner: object = next(
            (i for i in of_feat if g[2] in feats[i].choice_ids or len(of_feat) == 1),
            g,
        )
        if owner is g:
            pools[g[0]].append(g)
        earned_by.append(owner)
    options: list[list[dict[object, int]]] = []
    for key, members in pools.items():
        if not any(m in earned_by for m in members):
            continue
        gained = [
            [n for n, k in enumerate(history, start=1) if k == c.class_record_key][
                entry.level - 1
            ]
            for c in state.classes
            for entry in index.progression(c.class_record_key)
            if entry.entitlement_key == key and entry.level <= c.level
        ]
        ways: Iterable[tuple[int, ...]]
        if key in origins:
            ways = [(0,) * len(members)]
        elif len(members) <= len(gained):
            ways = permutations(gained, len(members))
        else:
            ways = product(gained or (0, len(history)), repeat=len(members))
        options.append([dict(zip(members, way, strict=True)) for way in ways])
    return {
        tuple({k: v for way in chosen for k, v in way.items()}[e] for e in earned_by)
        for chosen in product(*options)
    }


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
    groups = tuple(
        dict.fromkeys(
            _group(a) for a in adjustments if a.ability is AbilityScore.CONSTITUTION
        )
    )
    known: dict[frozenset[_Group], int] = {}

    def modifier(later: frozenset[_Group]) -> int:
        if later not in known:
            held = tuple(a for a in adjustments if _group(a) not in later)
            then = state.model_copy(update={"ability_adjustments": held})
            score, _ = grants.ability_score(index, then, AbilityScore.CONSTITUTION)
            known[later] = (score - 10) // 2
        return known[later]

    # Now, first: an increase the sheet is not entitled to refuses here.
    now = modifier(frozenset())
    histories = _histories(index, state, groups)
    when_gained = []
    for level in range(1, len(state.level_history) + 1):
        then = {
            modifier(
                frozenset(g for g, at in zip(groups, h, strict=True) if at >= level)
            )
            for h in histories
        }
        when_gained.append((min(then), max(then)))
    return now, when_gained


def _stated(
    index: AuthorityIndex, rules: HitPointRules, state: Dnd5eCharacterState
) -> Generator[StateFailure, None, tuple[int, list[str]] | None]:
    """Yields why the maximum is not established; otherwise returns the
    maximum the build and recorded evidence state, with its parts."""
    missing = [
        name
        for name in ("classes", "level_history", "ability_scores", "hit_points")
        if getattr(state, name) is None
    ]
    if missing:
        for name in missing:
            yield _fail(FailureCode.MISSING_STATE, name, "not recorded")
        return None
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
        return None
    gains = state.hit_point_gains
    if gains is None:
        yield _fail(
            FailureCode.MISSING_STATE,
            "hit_point_gains",
            "record how each level's Hit Points were gained: "
            + "; ".join(_asked(rules, history)),
        )
        return None
    if len(gains) != len(history):
        yield _fail(
            FailureCode.INCONSISTENT,
            "hit_point_gains",
            f"{len(gains)} gain(s) are recorded for {len(history)} level(s)",
        )
        return None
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
        return None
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
            # A higher modifier never adds more, so the extremes agreeing
            # means every history does; here they do not.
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
        return None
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
            continue
        for c in state.classes:
            if c.subclass_record_key is None or not increase.record_key.startswith(
                f"{c.subclass_record_key}."
            ):
                continue
            if increase.gained_at_class_level is None:
                yield _fail(
                    FailureCode.MISSING_AUTHORITY,
                    _MAXIMUM,
                    f"{where} increases the maximum from the level it is "
                    "gained, which the bound Rules Package does not state",
                )
                return None
            # A subclass feature is held from the character level at which
            # its class reaches the feature's level, and not before.
            # shortcut: whether the sheet may hold this subclass is not judged
            # here; revisit when subclass gain level is validated (AC2).
            levels = [n for n, k in enumerate(history, 1) if k == c.class_record_key]
            if len(levels) < increase.gained_at_class_level:
                continue
            since = levels[increase.gained_at_class_level - 1]
            amount = increase.amount * (
                1
                if increase.per == "once"
                else sum(
                    n > since and increase.class_key in (None, k)
                    for n, k in enumerate(history, 1)
                )
            )
            expected += amount
            parts.append(f"{where} {amount:+d}")
    return expected, parts


def _legal(
    index: AuthorityIndex, rules: HitPointRules, state: Dnd5eCharacterState
) -> Iterator[StateFailure]:
    stated = yield from _stated(index, rules, state)
    if stated is None:
        return
    expected, parts = stated
    assert state.hit_points is not None
    if state.hit_points.maximum != expected:
        yield _fail(
            FailureCode.INCONSISTENT,
            _MAXIMUM,
            f"maximum {state.hit_points.maximum} is not the {expected} this "
            f"build states ({'; '.join(parts)}); record {expected}",
        )


def stated_maximum(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> tuple[int | None, tuple[StateFailure, ...]]:
    """The maximum *state*'s build and recorded evidence state, whatever
    maximum it stores; ``None``, with why, when that is not established."""
    rules = hit_point_rules(index)
    if rules is None:
        return None, (_NO_AUTHORITY,)
    failures: list[StateFailure] = []
    steps = _stated(index, rules, state)
    while True:
        try:
            failures.append(next(steps))
        except StopIteration as done:
            stated = done.value
            return (None if stated is None else stated[0]), tuple(failures)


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
