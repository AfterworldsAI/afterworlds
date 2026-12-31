"""Ability scores, feats and starting XP on the sheet -- CRD Issue 15d (#231)
M1 AC2 ("detect omitted grants as well as invented ones").

Setup judged the Hit Point maximum's Constitution, the proficiencies, traits,
Weapon Masteries and Fighting Styles, but no other feat or increase, so an
invented feat (Alert cited to the Sage), an omitted background feat, an
illegal background increase or a base score of 30 were accepted. This module
judges them from typed authority, reusing the certified readers play uses:

* **Base scores** (``character-creation.md``:298-351): every generation
  method yields 3 to 18 (Standard Array 8-15, Point Cost 8-15, 4d6 dropping
  the lowest 3-18). A base score outside that range is no method's result.
  The bound is reviewed prose: no release types the methods.
* **Increases**: each recorded group is judged by
  :func:`.grants.ability_score` (its source held, pattern, abilities, cap,
  earned count). An increase a held source states and the sheet does not
  record (a background's, ``character-creation.md``:162; a feat's, such as
  Grappler or the Ability Score Improvement) is a choice still to make.
* **Feats**: each selection is judged by the feat reader play uses
  (``grants._feat_entitled``: its source grants it, its typed prerequisites,
  its count). A background's fixed feat (``FeatGrantFact``) the sheet omits
  is added by the repair; a feat a held choice entitles (the Human's
  Versatile, each Ability Score Improvement) and the sheet omits is offered:
  every feat that reader admits for it. Fighting Style feats and feats cited
  to a class feature not gained are :mod:`.fighting_style`'s and
  :mod:`.mastery_legality`'s findings, not named twice.
* **Starting XP** (setup only, ``character-creation.md``:112 and :839): a
  character begins with the minimum XP of its level (0 at level 1), from
  the bound Character Advancement table.

A refusal the readers make for want of typed authority or recorded order
(``MISSING_AUTHORITY``, ``UNSUPPORTED_CAPABILITY``, ``MISSING_STATE``) is
"not established": shown, never treated as legal, and not a setup refusal of
an otherwise legal build. Nothing is chosen for the player:
:func:`choices` offers, :func:`findings` names removals, :func:`edited`
makes both, :func:`repaired` adds the one determined omission, and
:func:`revision_failures` refuses only what a revision newly makes wrong.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from itertools import combinations, permutations

from afterworlds.ingestion.mechanical.representation import (
    AbilityIncreaseChoiceFact,
    AbilityIncreaseRuleFact,
    AbilityScore,
    FeatChoiceFact,
    FeatGrantFact,
    RecordKind,
)
from afterworlds.models.dnd5e_state import (
    AbilityAdjustment,
    ChoiceRecord,
    Dnd5eCharacterState,
    FeatSelection,
    GrantSource,
    VocabularyChoice,
)
from afterworlds.pipeline.rpg import advancement, fighting_style, grants
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.mastery_legality import Choice, Finding, Option
from afterworlds.services.dnd5e_state.authority import (
    AuthorityIndex,
    component_schema_id,
)
from afterworlds.services.dnd5e_state.errors import (
    FailureCode,
    InvalidStateError,
    StateFailure,
)

__all__ = [
    "BASE_SCORE_RANGE",
    "OpenIncrease",
    "PREFIX",
    "blocking",
    "choices",
    "edited",
    "failures",
    "findings",
    "open_increases",
    "reach",
    "repaired",
    "revision_failures",
    "starting_xp_failures",
]

#: Repair ``choose`` and ``remove`` keys: ``feat_legality:<kind>:...``.
PREFIX = "feat_legality:"
#: The least and greatest base score any generation method yields
#: (``character-creation.md``:304-351; reviewed prose, December 2026).
BASE_SCORE_RANGE = (3, 18)
#: ``character-creation.md``:304 (Standard Array) and :308-347 (Point Cost:
#: 27 points, the Ability Score Point Costs table); reviewed prose, no release
#: types the methods (issue doc "Untyped dependencies").
STANDARD_ARRAY = (15, 14, 13, 12, 10, 8)
POINT_COSTS = {8: 0, 9: 1, 10: 2, 11: 3, 12: 4, 13: 5, 14: 7, 15: 9}
POINT_BUDGET = 27
_ABILITIES = tuple(AbilityScore)
_CODES = {
    RefusalKind.INVALID_SELECTION: FailureCode.INCONSISTENT,
    RefusalKind.MISSING_STATE: FailureCode.MISSING_STATE,
}


@dataclass(frozen=True)
class _Fault:
    #: Stable across revisions (the revision gate).
    identity: str
    failure: StateFailure
    #: Removal keys this fault offers, with their labels.
    drops: tuple[tuple[str, str], ...] = ()
    #: A determined omission the repair adds.
    adds: FeatSelection | None = None
    #: An open choice: (label, kind, options).
    choice: Choice | None = None
    #: The values at fault: a revision keeps a stored fault only as it was
    #: or smaller (a subset), never changed into another wrong value.
    entries: frozenset[str] = frozenset()


def _counted(values: Iterable[str]) -> list[str]:
    """Each value with its occurrence (``x#0``, ``x#1``): a multiset as a set."""
    seen: dict[str, int] = defaultdict(int)
    out = []
    for v in values:
        out.append(f"{v}#{seen[v]}")
        seen[v] += 1
    return out


def _where(source: GrantSource) -> str:
    return f"{source.record_key}/{source.component_key or '-'}"


def _failure(refusal: AdjudicationRefusal, path: str, what: str) -> StateFailure:
    return StateFailure(
        _CODES.get(refusal.kind, FailureCode.MISSING_AUTHORITY),
        path,
        f"{what}: {refusal.detail}",
    )


def _component(
    index: AuthorityIndex, record: str, kind: type
) -> list[tuple[str, object]]:
    """(component key, fact) for each fact of *kind* on *record*."""
    found = index.record(record)
    return [
        (c.semantic_key, f.fact)
        for c in (found.components if found is not None else ())
        for f in c.facts
        if isinstance(f.fact, kind)
    ]


# -- base scores -------------------------------------------------------------


def _base_faults(state: Dnd5eCharacterState) -> list[_Fault]:
    if state.ability_scores is None:
        return []
    low, high = BASE_SCORE_RANGE
    scores = [getattr(state.ability_scores, a.value) for a in _ABILITIES]
    method = state.ability_score_method
    wrong = None
    if method == "standard_array" and sorted(scores) != sorted(STANDARD_ARRAY):
        wrong = (
            f"base scores {scores} are not the Standard Array "
            f"{list(STANDARD_ARRAY)}, each used once"
        )
    elif method == "point_cost" and any(s not in POINT_COSTS for s in scores):
        wrong = f"base scores {scores}: Point Cost buys only 8 to 15"
    elif (
        method == "point_cost"
        and (spent := sum(POINT_COSTS[s] for s in scores)) > POINT_BUDGET
    ):
        wrong = f"base scores {scores} cost {spent} points; Point Cost has 27"
    method_faults = (
        []
        if wrong is None
        else [
            _Fault(
                "method",
                StateFailure(FailureCode.INCONSISTENT, "ability_score_method", wrong),
                entries=frozenset({f"{method}:{scores}"}),
            )
        ]
    )
    return method_faults + [
        _Fault(
            f"base:{a.value}",
            StateFailure(
                FailureCode.BOUND_EXCEEDED,
                f"ability_scores.{a.value}",
                f"base score {score} is no generation method's result "
                f"({low} to {high}: Standard Array, Point Cost or 4d6); "
                "increases are recorded apart, with their source",
            ),
            entries=frozenset({str(score)}),
        )
        for a in _ABILITIES
        if not low <= (score := getattr(state.ability_scores, a.value)) <= high
    ]


# -- increases ---------------------------------------------------------------


_Group = tuple[str, str | None, str | None]


def _groups(state: Dnd5eCharacterState) -> dict[_Group, list[AbilityAdjustment]]:
    out: dict[_Group, list[AbilityAdjustment]] = defaultdict(list)
    for a in state.ability_adjustments or ():
        s = a.source
        out[(s.record_key, s.component_key, s.choice_id)].append(a)
    return out


def _drop_key(group: _Group) -> str:
    return f"{PREFIX}increase:{group[0]}:{group[1] or '-'}:{group[2] or '-'}"


def _increase_faults(index: AuthorityIndex, state: Dnd5eCharacterState) -> list[_Fault]:
    if state.ability_scores is None or not state.classes:
        return []
    groups = _groups(state)
    out: list[_Fault] = []
    alone_bad = False
    for group, members in groups.items():
        trial = state.model_copy(update={"ability_adjustments": tuple(members)})
        try:
            grants.ability_score(index, trial, members[0].ability)
        except AdjudicationRefusal as refusal:
            if refusal.kind is not RefusalKind.INVALID_SELECTION:
                continue  # not established alone; judged below with the rest
            alone_bad = True
            label = ", ".join(f"+{a.amount} {a.ability.value}" for a in members)
            out.append(
                _Fault(
                    f"increase:{group}",
                    _failure(refusal, "ability_adjustments", "an increase"),
                    drops=((_drop_key(group), f"{label} from {group[0]}"),),
                    entries=frozenset(
                        _counted(f"{a.ability}+{a.amount}" for a in members)
                    ),
                )
            )
    if not alone_bad:
        for ability in _ABILITIES:
            try:
                grants.ability_score(index, state, ability)
            except AdjudicationRefusal as refusal:
                out.append(
                    _Fault(
                        # Order-dependent or unestablished as a whole: each
                        # group alone is judged above, with its values.
                        "increases",
                        _failure(refusal, "ability_adjustments", "the increases"),
                    )
                )
                break
    return out


def _increase_rule(
    index: AuthorityIndex, fact: AbilityIncreaseChoiceFact
) -> (
    tuple[tuple[AbilityScore, ...], tuple[tuple[int, ...], ...], bool, int | None]
    | None
):
    """(abilities, patterns, distinct, cap) the increase allows, or ``None``.
    The cap is the typed ``maximum_score``, the rule's when it names one (as
    :func:`.grants._increase_rule` reads it); ``None``: untyped."""
    patterns, distinct = fact.patterns, bool(fact.distinct_abilities)
    maximum = fact.maximum_score
    if fact.rule is not None:
        rules = [
            f
            for k, f in _component(index, fact.rule.record_key, AbilityIncreaseRuleFact)
            if k == fact.rule.component_key
        ]
        if len(rules) != 1:
            return None
        assert isinstance(rules[0], AbilityIncreaseRuleFact)
        patterns, distinct = rules[0].patterns, rules[0].distinct_abilities
        maximum = rules[0].maximum_score
    abilities = _ABILITIES if fact.any_ability else tuple(fact.abilities)
    return (abilities, patterns, distinct, maximum) if patterns and abilities else None


def _increase_options(
    abilities: tuple[AbilityScore, ...],
    patterns: tuple[tuple[int, ...], ...],
    distinct: bool,
) -> list[tuple[tuple[AbilityScore, int], ...]]:
    out: list[tuple[tuple[AbilityScore, int], ...]] = []
    for pattern in sorted({tuple(sorted(p, reverse=True)) for p in patterns}):
        picks = (
            permutations(abilities, len(pattern))
            if distinct or len(pattern) == 1
            else combinations(abilities, len(pattern))
        )
        seen: set[tuple[tuple[AbilityScore, int], ...]] = set()
        for chosen in picks:
            option = tuple(sorted(zip(chosen, pattern, strict=True), key=str))
            if option not in seen:
                seen.add(option)
                out.append(option)
    return out


def _option_key(
    source: GrantSource,
    option: tuple[tuple[AbilityScore, int], ...],
    position: int | None = None,
) -> str:
    """*position*: the feat selection the increase cites (``None``: the
    background's)."""
    amounts = ",".join(f"{a.value}={n}" for a, n in option)
    return (
        f"{PREFIX}raise:{source.record_key}:{source.component_key}:"
        f"{'-' if position is None else position}:{source.choice_id or '-'}:{amounts}"
    )


def _fresh_id(state: Dnd5eCharacterState, record: str, taken: set[str]) -> str:
    """A choice id no choice or selection on *state* (nor *taken*) holds:
    an id minted by position would collide once an earlier feat is removed."""
    used = taken | {c.choice_id for c in state.choices or ()}
    used |= {i for f in state.feats or () for i in f.choice_ids}
    used |= {a.source.choice_id or "" for a in state.ability_adjustments or ()}
    n = 0
    while f"{record}#{n}" in used:
        n += 1
    taken.add(f"{record}#{n}")
    return f"{record}#{n}"


#: One option of an increase: (ability, amount) pairs.
IncreaseOption = tuple[tuple[AbilityScore, int], ...]


@dataclass(frozen=True)
class OpenIncrease:
    """An ability score increase that a held background or feat selection
    states and the sheet does not record (#231 M1 AC2). This is the one
    typed projection the sheet's choice, the play guard
    (:mod:`.open_increases`), feat prerequisite timing
    (:func:`.grants._minimum_met_when_taken`) and the Hit Point maximum read.
    """

    #: The granting component. A feat's cites the choice id its pick mints.
    source: GrantSource
    #: The feat selection's position in ``feats``; ``None`` for the background.
    position: int | None
    #: Every option its typed rule allows; ``None``: its pattern is untyped.
    options: tuple[IncreaseOption, ...] | None
    #: Its typed cap ("to a maximum of 20"); ``None``: untyped.
    maximum: int | None

    @property
    def where(self) -> str:
        return _where(self.source)

    def most(self, ability: AbilityScore) -> int | None:
        """The most one option adds to *ability* (``0``: none reaches it);
        ``None`` when the pattern is untyped."""
        if self.options is None:
            return None
        return max((n for o in self.options for a, n in o if a is ability), default=0)

    def can_raise(self, ability: AbilityScore, score: int | None) -> bool:
        """Whether choosing it could raise *ability* from *score* (``None``:
        not readable). An untyped pattern or cap may; a cap the score has
        reached cannot."""
        most = self.most(ability)
        if most == 0:
            return False
        return (
            most is None
            or self.maximum is None
            or score is None
            or (score < self.maximum)
        )


def reach(
    increases: Iterable[OpenIncrease], ability: AbilityScore, score: int
) -> int | None:
    """The highest *ability* the *increases* together could take *score* to.
    Each adds at most its largest amount and never passes its own cap.
    Taking the lowest caps first leaves the most room under the higher ones,
    so no order reaches higher. ``None`` when one that reaches *ability* has
    an untyped pattern or cap."""
    relevant = [i for i in increases if i.most(ability) != 0]
    capped: list[tuple[int, int]] = []
    for i in relevant:
        most = i.most(ability)
        if most is None or i.maximum is None:
            return None
        capped.append((i.maximum, most))
    for maximum, most in sorted(capped):
        score = max(score, min(score + most, maximum))
    return score


def open_increases(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> tuple[OpenIncrease, ...]:
    """Each increase a held background or feat selection states and the
    sheet does not record. A feat's are counted per selection, each cited by
    its own choice id (as ``grants._bind_to_earned`` reads them). Reads
    typed authority and the sheet only (no ability score), so any reader
    may call it."""
    cited = {(g[0], g[1]): g for g in _groups(state)}
    cited_ids = {g[2] for g in _groups(state)}
    feats = list(state.feats or ())
    # (record, its feat selection's position, or -1 for the background)
    holders: list[tuple[str, int]] = [
        (f.feat_record_key, i) for i, f in enumerate(feats)
    ]
    if state.background is not None:
        holders.insert(0, (state.background.record_key, -1))
    out: list[OpenIncrease] = []
    minted: set[str] = set()
    for record, number in holders:
        selection = feats[number] if number >= 0 else None
        for component, fact in _component(index, record, AbilityIncreaseChoiceFact):
            assert isinstance(fact, AbilityIncreaseChoiceFact)
            if selection is None:
                if (record, component) in cited:
                    continue
                source = GrantSource(record_key=record, component_key=component)
            else:
                mine = [i for i in selection.choice_ids if i in cited_ids]
                single = sum(f.feat_record_key == record for f in feats) == 1
                if mine or (single and (record, component) in cited):
                    continue
                source = GrantSource(
                    record_key=record,
                    component_key=component,
                    choice_id=_fresh_id(state, record, minted),
                )
            rule = _increase_rule(index, fact)
            out.append(
                OpenIncrease(
                    source=source,
                    position=None if selection is None else number,
                    options=(
                        None if rule is None else tuple(_increase_options(*rule[:3]))
                    ),
                    maximum=None if rule is None else rule[3],
                )
            )
    return tuple(out)


def _open_increases(index: AuthorityIndex, state: Dnd5eCharacterState) -> list[_Fault]:
    """:func:`open_increases` as sheet faults: each a choice to make, or an
    untyped pattern named."""
    out: list[_Fault] = []
    for inc in open_increases(index, state):
        s = inc.source
        identity = (
            f"open_increase:{s.record_key}/{s.component_key}/"
            f"{-1 if inc.position is None else inc.position}"
        )
        if inc.options is None:
            out.append(
                _Fault(
                    identity,
                    StateFailure(
                        FailureCode.MISSING_AUTHORITY,
                        "ability_adjustments",
                        f"{inc.where} states an increase whose pattern the bound "
                        "Rules Package does not type",
                    ),
                )
            )
            continue
        out.append(
            _Fault(
                identity,
                StateFailure(
                    FailureCode.MISSING_STATE,
                    "ability_adjustments",
                    f"{inc.where} gives an ability score increase the sheet does "
                    "not record; choose it",
                ),
                choice=Choice(
                    source=inc.where,
                    kind="ability score increase",
                    remaining=1,
                    options=tuple(
                        Option(
                            key=_option_key(s, o, inc.position),
                            label=" and ".join(f"+{n} {a.value.title()}" for a, n in o),
                        )
                        for o in inc.options
                    ),
                ),
            )
        )
    return out


# -- feats -------------------------------------------------------------------


def _skipped(
    index: AuthorityIndex, state: Dnd5eCharacterState, sel: FeatSelection
) -> bool:
    """A Fighting Style feat, or a feat cited to a class feature not gained:
    the other modules' findings."""
    if fighting_style._style_feat(index, sel.feat_record_key):
        return True
    record = index.record(sel.source.record_key)
    progressed = {
        e.entitlement_key
        for c in state.classes or ()
        for e in index.progression(c.class_record_key)
        if e.level <= c.level
    }
    return (
        record is not None
        and record.kind is RecordKind.CLASS_FEATURE
        and sel.source.record_key not in progressed
    )


def _feat_drop(position: int, sel: FeatSelection) -> tuple[str, str]:
    return (
        f"{PREFIX}feat:{position}:{sel.feat_record_key}",
        f"{sel.feat_record_key} from {_where(sel.source)}",
    )


def _fixed(index: AuthorityIndex, sel: FeatSelection) -> bool:
    """Whether *sel*'s source grants it outright (``FeatGrantFact``)."""
    return any(
        k == sel.source.component_key
        and getattr(f, "feat", None) == sel.feat_record_key
        for k, f in _component(index, sel.source.record_key, FeatGrantFact)
    )


def _feat_faults(index: AuthorityIndex, state: Dnd5eCharacterState) -> list[_Fault]:
    try:
        classes = grants._classes(state)
    except AdjudicationRefusal:
        return []  # readiness and the level order name it
    out: list[_Fault] = []
    feats = list(state.feats or ())
    for key in dict.fromkeys(f.feat_record_key for f in feats):
        mine = [(i, f) for i, f in enumerate(feats) if f.feat_record_key == key]
        if all(_skipped(index, state, f) for _, f in mine):
            continue
        try:
            grants._feat_entitled(index, state, classes, key)
        except AdjudicationRefusal as refusal:
            # A fixed grant (a background's) is never offered for removal
            # beside another copy: the repair would add it back.
            chosen = [(i, f) for i, f in mine if not _fixed(index, f)] or mine
            out.append(
                _Fault(
                    f"feat:{key}",
                    _failure(refusal, f"feats[{key}]", key),
                    drops=(
                        tuple(_feat_drop(i, f) for i, f in chosen)
                        if refusal.kind is RefusalKind.INVALID_SELECTION
                        else ()
                    ),
                    entries=frozenset(_counted(_where(f.source) for _, f in mine)),
                )
            )
    return out


def _omitted_feats(index: AuthorityIndex, state: Dnd5eCharacterState) -> list[_Fault]:
    """The background's fixed feat, and each feat a held choice (species,
    class feature gained) entitles, that the sheet does not record."""
    try:
        classes = grants._classes(state)
    except AdjudicationRefusal:
        return []
    feats = list(state.feats or ())
    out: list[_Fault] = []
    if state.background is not None:
        bg = state.background.record_key
        for component, fact in _component(index, bg, FeatGrantFact):
            assert isinstance(fact, FeatGrantFact)
            if any(
                f.feat_record_key == fact.feat and f.source.record_key == bg
                for f in feats
            ):
                continue
            adds = FeatSelection(
                feat_record_key=fact.feat,
                source=GrantSource(record_key=bg, component_key=component),
            )
            out.append(
                _Fault(
                    f"omitted_feat:{bg}/{component}",
                    StateFailure(
                        FailureCode.INCONSISTENT,
                        f"feats[{fact.feat}]",
                        f"{bg}/{component} grants {fact.feat}, which the sheet "
                        "omits; the repair records it",
                    ),
                    adds=adds,
                )
            )
    held: list[str] = []
    if state.species is not None:
        held.append(state.species.record_key)
    held += [
        e.entitlement_key
        for c in state.classes or ()
        for e in index.progression(c.class_record_key)
        if e.level <= c.level
    ]
    style = {f.record for f in fighting_style._features(index)}
    for record in dict.fromkeys(held):
        if record in style:
            continue
        for component, fact in _component(index, record, FeatChoiceFact):
            assert isinstance(fact, FeatChoiceFact)
            if fact.gain_levels is not None:
                allowed = grants._gains(
                    index, classes, fact.gain_levels.entitlement_key
                )
                allowed *= fact.count_per_gain or 1
            else:
                allowed = fact.count or 0
            source = GrantSource(record_key=record, component_key=component)
            here = grants.feat_grant_identity(index, source)
            taken = sum(
                grants.feat_grant_identity(index, f.source) == here for f in feats
            )
            if taken >= allowed:
                continue
            out.append(_feat_choice(index, state, source, allowed - taken))
    return out


def _feat_choice(
    index: AuthorityIndex,
    state: Dnd5eCharacterState,
    source: GrantSource,
    remaining: int,
) -> _Fault:
    """Every feat the play reader admits under *source* for this character,
    one at a time (a feat with its own choice is then offered that)."""
    options = []
    for key in sorted(index.records):
        if index.kind(key) is not RecordKind.FEAT or fighting_style._style_feat(
            index, key
        ):
            continue
        trial = state.model_copy(
            update={
                "feats": (
                    *(state.feats or ()),
                    FeatSelection(feat_record_key=key, source=source),
                )
            }
        )
        try:
            grants._feat_entitled(index, trial, grants._classes(trial), key)
        except AdjudicationRefusal:
            continue
        options.append(
            Option(
                key=f"{PREFIX}take:{source.record_key}:{source.component_key}:{key}",
                label=advancement._printed(key),
            )
        )
    where = _where(source)
    return _Fault(
        f"open_feat:{where}",
        StateFailure(
            FailureCode.MISSING_STATE,
            f"feats[{where}]",
            f"{where} entitles {remaining} more feat(s) the sheet does not record; "
            "choose",
        ),
        choice=Choice(source=where, kind="feat", remaining=1, options=tuple(options)),
    )


# -- the module's surface -----------------------------------------------------


def _faults(index: AuthorityIndex, state: Dnd5eCharacterState) -> list[_Fault]:
    return (
        _base_faults(state)
        + _increase_faults(index, state)
        + _feat_faults(index, state)
        + _omitted_feats(index, state)
        + _open_increases(index, state)
    )


def failures(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> tuple[StateFailure, ...]:
    """Everything this module finds; empty when nothing is."""
    return tuple(dict.fromkeys(f.failure for f in _faults(index, state)))


def blocking(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> tuple[StateFailure, ...]:
    """What setup refuses: the wrong (invented, out of range, omitted fixed
    grant), not the unestablished or the choice still to make."""
    return tuple(
        f
        for f in failures(index, state)
        if f.code in (FailureCode.INCONSISTENT, FailureCode.BOUND_EXCEEDED)
    )


def revision_failures(
    index: AuthorityIndex, stored: Dnd5eCharacterState, proposed: Dnd5eCharacterState
) -> tuple[StateFailure, ...]:
    """What replacing *stored* with *proposed* newly makes wrong: a sheet
    stored before this check is never refused for what it already was. A
    choice still to make is offered, not refused (a feat taken now offers
    its own increase next), as a pending Weapon Mastery or Fighting Style."""
    before = {f.identity: f.entries for f in _faults(index, stored)}
    return tuple(
        dict.fromkeys(
            f.failure
            for f in _faults(index, proposed)
            if f.choice is None
            and not (f.identity in before and f.entries <= before[f.identity])
        )
    )


def choices(index: AuthorityIndex, state: Dnd5eCharacterState) -> tuple[Choice, ...]:
    return tuple(f.choice for f in _faults(index, state) if f.choice is not None)


def findings(index: AuthorityIndex, state: Dnd5eCharacterState) -> tuple[Finding, ...]:
    out: dict[str, Finding] = {}
    for fault in _faults(index, state):
        for key, label in fault.drops:
            out.setdefault(key, Finding(key, label, fault.failure.detail))
    return tuple(out.values())


def repaired(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> tuple[Dnd5eCharacterState, tuple[str, ...]]:
    """*state* with each omitted fixed feat added, and what changed."""
    adds = [f.adds for f in _faults(index, state) if f.adds is not None]
    if not adds:
        return state, ()
    return state.model_copy(update={"feats": (*(state.feats or ()), *adds)}), tuple(
        f"{a.feat_record_key} from {_where(a.source)} added" for a in adds
    )


def _refuse(detail: str) -> InvalidStateError:
    return InvalidStateError(
        (StateFailure(FailureCode.INCONSISTENT, "feats/ability_adjustments", detail),)
    )


def edited(
    index: AuthorityIndex,
    state: Dnd5eCharacterState,
    choose: tuple[str, ...],
    remove: tuple[str, ...],
) -> tuple[Dnd5eCharacterState, tuple[str, ...]]:
    """*state* with the player's removals (keys of :func:`findings`), then
    picks (keys of :func:`choices` on *state*), each judged on the state it
    is made on; a key not offered is refused, nothing done. After removals a
    feat increase pick is carried to the same selection (:func:`_remapped`),
    since removals shift the position and minted id its key names."""
    if len(set(choose)) != len(choose) or len(set(remove)) != len(remove):
        raise _refuse("an entry is named twice")
    changes: list[str] = []
    removable = {f.key for f in findings(index, state)}
    if any(k not in removable for k in remove):
        raise _refuse("an entry named for removal is not one the player may remove")
    feats = list(state.feats or ())
    # The feat increases offered on the sheet the player saw, by key: a pick
    # names its selection by position and minted id, which removals shift.
    offered_before = (
        {
            _option_key(i.source, o, i.position): (i, o)
            for i in open_increases(index, state)
            if i.position is not None and i.options
            for o in i.options
        }
        if remove
        else {}
    )
    adjustments = list(state.ability_adjustments or ())
    gone_feats: set[int] = set()
    # Choice ids that go: a removed selection's own, and a removed increase's.
    gone_ids: set[str] = set()
    for key in remove:
        kind, rest = key.removeprefix(PREFIX).split(":", 1)
        if kind == "feat":
            position = int(rest.split(":", 1)[0])
            gone_feats.add(position)
            gone_ids.update(feats[position].choice_ids)
            changes.append(f"{feats[position].feat_record_key} removed")
        else:
            record, component, choice_id = rest.split(":")
            group = (record, None if component == "-" else component)
            cid = None if choice_id == "-" else choice_id
            adjustments = [
                a
                for a in adjustments
                if (a.source.record_key, a.source.component_key, a.source.choice_id)
                != (*group, cid)
            ]
            if cid is not None:
                gone_ids.add(cid)
            changes.append(f"the increase from {record} removed")
    dropped = {feats[i].feat_record_key for i in gone_feats}
    kept = [
        f.model_copy(
            update={"choice_ids": tuple(i for i in f.choice_ids if i not in gone_ids)}
        )
        for i, f in enumerate(feats)
        if i not in gone_feats
    ]
    still = {f.feat_record_key for f in kept}
    # An increase rests on its feat: a removed selection takes the increases
    # and choices it cites, and the feat's last selection its uncited ones.
    orphan = dropped - still

    def stays(source: GrantSource, choice_id: str | None) -> bool:
        return source.record_key not in orphan and choice_id not in gone_ids

    state = state.model_copy(
        update={
            "feats": tuple(kept),
            "ability_adjustments": tuple(
                a for a in adjustments if stays(a.source, a.source.choice_id)
            ),
            "choices": (
                tuple(c for c in state.choices or () if stays(c.source, c.choice_id))
                if state.choices is not None
                else None
            ),
        }
    )
    moved = {
        old: new
        for new, old in enumerate(i for i in range(len(feats)) if i not in gone_feats)
    }
    for key in choose:
        if gone_feats or gone_ids:
            key = _remapped(index, state, key, offered_before, moved)
        offered = {o.key for c in choices(index, state) for o in c.options}
        if key not in offered:
            raise _refuse("a pick is not one the sheet offers")
        state, change = _picked(index, state, key)
        changes.append(change)
    return state, tuple(changes)


def _remapped(
    index: AuthorityIndex,
    state: Dnd5eCharacterState,
    key: str,
    before: dict[str, tuple[OpenIncrease, IncreaseOption]],
    moved: dict[int, int],
) -> str:
    """*key*, a pick the sheet offered before this repair's removals, as the
    same option of the same selection's increase on *state* (after them).
    A pick on a removed selection, or a feat increase key the sheet did not
    offer before the removals, is refused: its position may now name another
    selection."""
    if key in before:
        was, option = before[key]
        assert was.position is not None
        at = moved.get(was.position)
        if at is None:
            raise _refuse("a pick names a feat selection removed in the same repair")
        for inc in open_increases(index, state):
            if (
                inc.position == at
                and (inc.source.record_key, inc.source.component_key)
                == (was.source.record_key, was.source.component_key)
                and option in (inc.options or ())
            ):
                return _option_key(inc.source, option, at)
        raise _refuse("a pick is not one the sheet offers")
    fields = key.removeprefix(f"{PREFIX}raise:").split(":")
    if key.startswith(f"{PREFIX}raise:") and len(fields) > 2 and fields[2] != "-":
        raise _refuse("a pick is not one the sheet offers")
    return key


def _picked(
    index: AuthorityIndex, state: Dnd5eCharacterState, key: str
) -> tuple[Dnd5eCharacterState, str]:
    kind, rest = key.removeprefix(PREFIX).split(":", 1)
    if kind == "take":
        record, component, feat = rest.split(":")
        selection = FeatSelection(
            feat_record_key=feat,
            source=GrantSource(record_key=record, component_key=component),
        )
        return (
            state.model_copy(update={"feats": (*(state.feats or ()), selection)}),
            f"{feat} taken through {record}/{component}",
        )
    record, component, at, choice_id, amounts = rest.split(":")
    cid = None if choice_id == "-" else choice_id
    raised = [
        (AbilityScore(a), int(n)) for a, n in (p.split("=") for p in amounts.split(","))
    ]
    source = GrantSource(record_key=record, component_key=component, choice_id=cid)
    update: dict[str, object] = {
        "ability_adjustments": (
            *(state.ability_adjustments or ()),
            *(AbilityAdjustment(ability=a, amount=n, source=source) for a, n in raised),
        )
    }
    if cid is not None:
        # A feat's increase cites its selection through a choice made under
        # the feat's component (``grants._linked``, ``_bind_to_earned``).
        found = index.component(record, component)
        assert found is not None
        position = int(at)
        feats = list(state.feats or ())
        feats[position] = feats[position].model_copy(
            update={"choice_ids": (*feats[position].choice_ids, cid)}
        )
        update["feats"] = tuple(feats)
        update["choices"] = (
            *(state.choices or ()),
            ChoiceRecord(
                choice_id=cid,
                source=GrantSource(record_key=record, component_key=component),
                schema_id=component_schema_id(found),
                selected=tuple(
                    VocabularyChoice(vocabulary="ability", value=a.value)
                    for a, _ in raised
                ),
            ),
        )
    label = " and ".join(f"+{n} {a.value.title()}" for a, n in raised)
    return state.model_copy(update=update), f"{label} from {record} recorded"


def starting_xp_failures(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> tuple[StateFailure, ...]:
    """Setup only: a new character records the minimum XP of its level."""
    table = advancement.thresholds(index)
    if table is None or state.experience_points is None or not state.classes:
        return ()
    level = sum(c.level for c in state.classes)
    if level > len(table) or state.experience_points == table[level - 1]:
        return ()
    return (
        StateFailure(
            FailureCode.INCONSISTENT,
            "experience_points",
            f"a new level {level} character begins with {table[level - 1]} XP, "
            f"the minimum for its level; {state.experience_points} is recorded",
        ),
    )
