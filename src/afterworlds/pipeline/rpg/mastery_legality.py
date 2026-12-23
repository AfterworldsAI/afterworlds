"""Weapon Mastery choices on the sheet -- CRD Issue 15d (#231) M1 AC2.

A class's Weapon Mastery (``classes.md``:262 Barbarian, :4727 Fighter,
:5570 Paladin, :6345 Ranger, :6974 Rogue) is one recorded choice of weapon
kinds (``ChoiceRecord`` of ``RecordChoice`` weapons, as
:func:`.advancement.gained` writes it), judged against the component's one
typed ``WeaponMasteryChoiceFact``:

* gained: the feature is in a held class's progression at its level; a
  choice under one the character has not gained is invented;
* how many: the count at the class level (``count_by_level``, else
  ``kinds_of_weapons``); fewer is a choice still to make, more is too many;
* which: what :func:`.grants.mastery_kind_refusal` admits, the one
  predicate play also uses: Simple or Martial (Melee for the Barbarian), or,
  for a rule naming proficiency (Paladin, Ranger, Rogue: "kinds of weapons
  ... with which you have proficiency"), a weapon the character is validly
  proficient with. A proficiency the sheet records wrongly is named by
  :mod:`.proficiency_legality`, not here twice, and its kinds are not
  offered.

A feat cited to a class or subclass feature the character has not gained
(a Wizard recording the Fighter's Fighting Style feat) is invented and
removable. Which feats a gained Fighting Style, or another feat choice,
admits and how many is :mod:`.fighting_style`'s judgment (typed from C26).

Nothing is chosen for the player. :func:`choices` offers the kinds still to
choose, :func:`findings` the recorded kinds to remove, :func:`edited` makes
both, and :func:`revision_failures` refuses only what a revision newly makes
wrong. Play reads the same record and predicate
(:func:`.grants.weapon_mastery`). An attack with a weapon that an unmade
choice here could cover refuses by name before any die (``attacks``'
``_refuse_unmade_mastery``, from :func:`choices`); one it could not cover
plays without a mastery. The Long Rest swap is a rest's, not this module's.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from afterworlds.ingestion.mechanical.representation import (
    RecordKind,
    WeaponCategoryFact,
    WeaponMasteryChoiceFact,
)
from afterworlds.models.dnd5e_state import (
    ChoiceRecord,
    Dnd5eCharacterState,
    FeatSelection,
    GrantSource,
    RecordChoice,
)
from afterworlds.pipeline.rpg import checks, grants
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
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
    "FEAT_PREFIX",
    "PREFIX",
    "PREFIXES",
    "Choice",
    "Finding",
    "choices",
    "edited",
    "failures",
    "findings",
    "revision_failures",
]

#: Repair ``choose`` and ``remove`` keys:
#: ``weapon_mastery:<record>:<component>:<kind>``.
PREFIX = "weapon_mastery:"
#: Repair ``remove`` keys for a feat cited to a class feature not gained:
#: ``feat_source:<feat>:<record>:<component or ->``.
FEAT_PREFIX = "feat_source:"
PREFIXES = (PREFIX, FEAT_PREFIX)


@dataclass(frozen=True)
class Option:
    key: str
    label: str


@dataclass(frozen=True)
class Choice:
    """Kinds still to choose under one Weapon Mastery."""

    source: str
    kind: str
    remaining: int
    options: tuple[Option, ...]


@dataclass(frozen=True)
class Finding:
    """A recorded kind to remove: not admitted, or past the count."""

    key: str
    label: str
    problem: str
    evidence: str = "nothing: remove it, or choose a kind the rule admits"


@dataclass(frozen=True)
class _Held:
    class_key: str
    level: int
    source: GrantSource
    schema_id: str
    rule: WeaponMasteryChoiceFact
    count: int


def _title(key: str) -> str:
    return key.rsplit(".", 1)[-1].replace("_", " ").title()


def _where(source: GrantSource) -> str:
    return f"{source.record_key}/{source.component_key}"


def _key(source: GrantSource, kind: str) -> str:
    return f"{PREFIX}{source.record_key}:{source.component_key}:{kind}"


def _rule(
    index: AuthorityIndex, record: str, component: str | None
) -> tuple[WeaponMasteryChoiceFact, str] | None:
    found = index.component(record, component) if component else None
    rules = [
        f.fact
        for f in (found.facts if found is not None else ())
        if isinstance(f.fact, WeaponMasteryChoiceFact)
    ]
    if found is None or len(rules) != 1:
        return None
    return rules[0], component_schema_id(found)


def _held(index: AuthorityIndex, state: Dnd5eCharacterState) -> list[_Held]:
    """Each Weapon Mastery a held class level has gained, with its count."""
    out: list[_Held] = []
    for cl in state.classes or ():
        for e in index.progression(cl.class_record_key):
            if e.level > cl.level:
                continue
            record = index.record(e.entitlement_key)
            for c in record.components if record is not None else ():
                typed = _rule(index, e.entitlement_key, c.semantic_key)
                if typed is None:
                    continue
                rule, schema_id = typed
                count = max(
                    (x.count for x in rule.count_by_level if x.level <= cl.level),
                    default=rule.kinds_of_weapons,
                )
                out.append(
                    _Held(
                        cl.class_record_key,
                        cl.level,
                        GrantSource(
                            record_key=e.entitlement_key, component_key=c.semantic_key
                        ),
                        schema_id,
                        rule,
                        count,
                    )
                )
    return out


def _recorded(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> dict[tuple[str, str | None], list[ChoiceRecord]]:
    """The recorded choices made under a typed Weapon Mastery, by source."""
    out: dict[tuple[str, str | None], list[ChoiceRecord]] = {}
    for choice in state.choices or ():
        source = choice.source
        if _rule(index, source.record_key, source.component_key) is not None:
            out.setdefault((source.record_key, source.component_key), []).append(choice)
    return out


def _is_weapon(index: AuthorityIndex, key: str) -> bool:
    record = index.record(key)
    return record is not None and any(
        isinstance(f.fact, WeaponCategoryFact)
        for c in record.components
        for f in c.facts
    )


def _kind_fault(
    index: AuthorityIndex,
    state: Dnd5eCharacterState,
    rule: WeaponMasteryChoiceFact,
    kind: str,
) -> StateFailure | Literal[True] | None:
    """Why *rule* does not admit *kind* for this character
    (:func:`.grants.mastery_kind_refusal`, the predicate play uses); ``None``
    when it does; ``True`` when the proficiency it rests on is itself
    refused (named by proficiency legality, not here twice, but removable
    with that repair)."""
    try:
        refusal = grants.mastery_kind_refusal(index, rule, kind, state)
    except AdjudicationRefusal:
        return True
    if refusal is None:
        return None
    code = (
        FailureCode.MISSING_AUTHORITY
        if refusal.kind is RefusalKind.MISSING_AUTHORITY
        else FailureCode.INCONSISTENT
    )
    return StateFailure(code, "choices", refusal.detail)


def _offerable(
    index: AuthorityIndex,
    state: Dnd5eCharacterState,
    rule: WeaponMasteryChoiceFact,
    kind: str,
) -> bool:
    """Whether play would admit *kind* now: unlike :func:`_kind_fault`, a
    kind resting on a refused proficiency is not offered."""
    try:
        return grants.mastery_kind_refusal(index, rule, kind, state) is None
    except AdjudicationRefusal:
        return False


@dataclass(frozen=True)
class _Judged:
    """One Weapon Mastery as recorded: failures, kinds to remove (key, why)
    and how many are still to choose."""

    failures: tuple[StateFailure, ...]
    remove: tuple[tuple[str, str], ...]
    remaining: int
    #: Kinds that stand but are recorded again: removal keeps one.
    keep_one: frozenset[str] = frozenset()


def _judge(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> list[tuple[GrantSource, _Held | None, _Judged]]:
    held = {
        (h.source.record_key, h.source.component_key): h for h in _held(index, state)
    }
    recorded = _recorded(index, state)
    out: list[tuple[GrantSource, _Held | None, _Judged]] = []
    for at in sorted(set(held) | set(recorded), key=str):
        records = recorded.get(at, [])
        h = held.get(at)
        source = GrantSource(record_key=at[0], component_key=at[1])
        where = _where(source)
        path = f"choices[{where}]"
        kinds = [
            s.record_key
            for c in records
            for s in c.selected
            if isinstance(s, RecordChoice)
        ]
        found: list[StateFailure] = []
        if any(not isinstance(s, RecordChoice) for c in records for s in c.selected):
            found.append(
                StateFailure(
                    FailureCode.INCONSISTENT,
                    path,
                    f"{where} selects something other than weapon kinds",
                )
            )
        if h is None:
            found.append(
                StateFailure(
                    FailureCode.INCONSISTENT,
                    path,
                    f"Weapon Mastery is recorded under {where}, which the "
                    "character has not gained",
                )
            )
            remove = tuple(
                (_key(source, k), "not gained") for k in dict.fromkeys(kinds)
            )
            out.append((source, None, _Judged(tuple(found), remove, 0)))
            continue
        # Play refuses a choice made under another schema (a stale rule
        # version); its kinds are named here and chosen again.
        stale = {
            s.record_key
            for c in records
            if c.schema_id != h.schema_id
            for s in c.selected
            if isinstance(s, RecordChoice)
        }
        bad: dict[str, str] = {}
        good: list[str] = []
        shaky: list[str] = []
        for kind in kinds:
            if kind in good or kind in bad or kind in shaky:
                bad.setdefault(kind, "chosen twice")
                continue
            if kind in stale:
                bad[kind] = "chosen under another version of this rule"
                continue
            fault = _kind_fault(index, state, h.rule, kind)
            if fault is None:
                good.append(kind)
            elif fault is True:
                # Play refuses it; it takes no place, so its replacement is
                # offered and both are repaired in the grant's request.
                shaky.append(kind)
            elif fault.code is FailureCode.MISSING_AUTHORITY:
                found.append(StateFailure(fault.code, f"{path}.{kind}", fault.detail))
                good.append(kind)  # kept: it may be legitimate
            else:
                bad[kind] = fault.detail
        found += [
            StateFailure(
                FailureCode.INCONSISTENT,
                f"{path}.{kind}",
                f"{where} records {kind}: {why}",
            )
            for kind, why in bad.items()
        ]
        if len(good) > h.count:
            found.append(
                StateFailure(
                    FailureCode.BOUND_EXCEEDED,
                    f"{path}.count",
                    f"{where} records {len(good)} kinds of weapon; "
                    f"{_title(h.class_key)} {h.level} allows {h.count}",
                )
            )
        # A rule typing neither limit admits nothing to offer: not asked.
        typed = bool(h.rule.categories or h.rule.requires_weapon_proficiency)
        remaining = max(0, h.count - len(good)) if typed else 0
        if remaining:
            found.append(
                StateFailure(
                    FailureCode.MISSING_STATE,
                    f"{path}.count",
                    f"{where}: choose {h.count} kinds of weapon for Weapon Mastery "
                    f"({len(good)} chosen)",
                )
            )
        remove = tuple((_key(source, k), why) for k, why in bad.items())
        remove += tuple(
            (
                _key(source, k),
                "it rests on a weapon proficiency the sheet records wrongly",
            )
            for k in shaky
        )
        if len(good) > h.count:
            remove += tuple(
                (_key(source, k), f"more than the {h.count} allowed") for k in good
            )
        over = len(good) > h.count
        keep = frozenset(k for k in good if bad.get(k) == "chosen twice" and not over)
        out.append((source, h, _Judged(tuple(found), remove, remaining, keep)))
    return out


def _feat_faults(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> list[tuple[str, FeatSelection]]:
    """Feats cited to a class or subclass feature the character has not
    gained (a Wizard's Fighting Style feat), each with its removal key.
    Which feats a gained feature admits is :mod:`.fighting_style`'s
    judgment where the binding types it (C26), not this module's."""
    # A subclass feature counts from its own gain level (``gained_by``).
    cited = frozenset(f.source.record_key for f in state.feats or ())
    held = checks._features(state, index, cited)
    out: list[tuple[str, FeatSelection]] = []
    for feat in state.feats or ():
        source = feat.source
        record = index.record(source.record_key)
        if (
            record is not None
            and record.kind is RecordKind.CLASS_FEATURE
            and source.record_key not in held
        ):
            key = (
                f"{FEAT_PREFIX}{feat.feat_record_key}:{source.record_key}:"
                f"{source.component_key or '-'}"
            )
            out.append((key, feat))
    return out


def failures(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> tuple[StateFailure, ...]:
    """Why the recorded Weapon Mastery choices, and feats cited to class
    features, are not legal; empty when they are."""
    if not state.classes:
        return ()
    return tuple(f for _, _, j in _judge(index, state) for f in j.failures) + tuple(
        StateFailure(
            FailureCode.INCONSISTENT,
            f"feats[{feat.feat_record_key}]",
            f"{feat.feat_record_key} is recorded from {_where(feat.source)}, which "
            "the character has not gained",
        )
        for _, feat in _feat_faults(index, state)
    )


def revision_failures(
    index: AuthorityIndex, stored: Dnd5eCharacterState, proposed: Dnd5eCharacterState
) -> tuple[StateFailure, ...]:
    """What replacing *stored* with *proposed* newly makes wrong, by kind of
    fault and where (a count still short or over is the same fault as it
    moves), so a partial repair or a level is never refused for what the
    sheet already was."""
    before = {(f.code, f.path) for f in failures(index, stored)}
    return tuple(f for f in failures(index, proposed) if (f.code, f.path) not in before)


def _options(
    index: AuthorityIndex, state: Dnd5eCharacterState, h: _Held, taken: set[str]
) -> tuple[Option, ...]:
    return tuple(
        Option(_key(h.source, k), _title(k))
        for k in sorted(index.records)
        if k not in taken
        and _is_weapon(index, k)
        and _offerable(index, state, h.rule, k)
    )


def choices(index: AuthorityIndex, state: Dnd5eCharacterState) -> tuple[Choice, ...]:
    """Each held Weapon Mastery with kinds still to choose, and its legal
    kinds (those not chosen already)."""
    if not state.classes:
        return ()
    out: list[Choice] = []
    for source, h, judged in _judge(index, state):
        if h is None or not judged.remaining:
            continue
        taken = {
            s.record_key
            for c in _recorded(index, state).get(
                (source.record_key, source.component_key), []
            )
            for s in c.selected
            if isinstance(s, RecordChoice)
        }
        options = _options(index, state, h, taken)
        if options:
            out.append(
                Choice(
                    f"{_title(h.class_key)} Weapon Mastery",
                    "weapon mastery kind",
                    # Never more than it offers: the sheet takes a choice
                    # whole, so a larger count could never be sent.
                    min(judged.remaining, len(options)),
                    options,
                )
            )
    return tuple(out)


def findings(index: AuthorityIndex, state: Dnd5eCharacterState) -> tuple[Finding, ...]:
    """Each recorded kind, and feat from a feature not gained, the player
    may remove, with why."""
    if not state.classes:
        return ()
    return tuple(
        Finding(
            key,
            f"Weapon Mastery {_title(key.rsplit(':', 1)[-1])} from "
            f"{_where(source)}",
            why,
        )
        for source, _, judged in _judge(index, state)
        for key, why in judged.remove
    ) + tuple(
        Finding(
            key,
            f"{_title(feat.feat_record_key)} from {_where(feat.source)}",
            f"the character has not gained {feat.source.record_key}",
        )
        for key, feat in _feat_faults(index, state)
    )


def _refuse(detail: str) -> InvalidStateError:
    return InvalidStateError(
        (StateFailure(FailureCode.INCONSISTENT, "choices", detail),)
    )


def _first_of(once: set[tuple[str, str, str]], at: tuple[str, str, str]) -> bool:
    """True the first time *at* is met among *once* (consumed)."""
    if at in once:
        once.discard(at)
        return True
    return False


def edited(
    index: AuthorityIndex,
    state: Dnd5eCharacterState,
    choose: tuple[str, ...],
    remove: tuple[str, ...],
) -> tuple[Dnd5eCharacterState, tuple[str, ...]]:
    """*state* with the named kinds removed, then the picked ones added, and
    what changed. A key not offered, or picks past the count, is refused and
    nothing is done."""
    if not choose and not remove:
        return state, ()
    removable = {f.key for f in findings(index, state)}
    if any(k not in removable for k in remove) or len(set(remove)) != len(remove):
        raise _refuse("a Weapon Mastery kind named for removal is not one to remove")
    dropped = {id(f) for k, f in _feat_faults(index, state) if k in remove}
    changes = [
        f"{f.feat_record_key} from {_where(f.source)} removed"
        for f in state.feats or ()
        if id(f) in dropped
    ]
    if dropped:
        state = state.model_copy(
            update={
                "feats": tuple(f for f in state.feats or () if id(f) not in dropped)
            }
        )
    remove = tuple(k for k in remove if k.startswith(PREFIX))
    gone = {tuple(k.removeprefix(PREFIX).rsplit(":", 2)) for k in remove}
    # A standing kind chosen twice loses its repeats, never itself.
    once = {
        (source.record_key, source.component_key or "", k)
        for source, _, judged in _judge(index, state)
        for k in judged.keep_one
    }
    kept: list[ChoiceRecord] = []
    for c in state.choices or ():
        at = (c.source.record_key, c.source.component_key or "")
        dropped_here = {
            i: s
            for i, s in enumerate(c.selected)
            if isinstance(s, RecordChoice)
            and (*at, s.record_key) in gone
            and not _first_of(once, (*at, s.record_key))
        }
        selected = tuple(s for i, s in enumerate(c.selected) if i not in dropped_here)
        if len(selected) != len(c.selected):
            changes += [
                f"Weapon Mastery {s.record_key} from {_where(c.source)} removed"
                for s in dropped_here.values()
            ]
        if selected or len(selected) == len(c.selected):
            kept.append(c.model_copy(update={"selected": selected}))
    state = state.model_copy(update={"choices": tuple(kept)})
    if not choose:
        return state, tuple(changes)
    offered = {o.key: c for c in choices(index, state) for o in c.options}
    if any(k not in offered for k in choose) or len(set(choose)) != len(choose):
        raise _refuse("a Weapon Mastery kind chosen is not one the sheet offers")
    by_source = {h.source: h for h in _held(index, state)}
    records = list(state.choices or ())
    for key in choose:
        record, component, kind = key.removeprefix(PREFIX).rsplit(":", 2)
        source = GrantSource(record_key=record, component_key=component)
        h = by_source[source]
        made = next(
            (
                i
                for i, c in enumerate(records)
                if (c.source.record_key, c.source.component_key) == (record, component)
                and c.schema_id == h.schema_id  # never onto a stale record
            ),
            None,
        )
        pick = RecordChoice(record_key=kind)
        if made is None:
            records.append(
                ChoiceRecord(
                    choice_id=f"{h.class_key}:weapon_mastery",
                    source=source,
                    schema_id=h.schema_id,
                    selected=(pick,),
                )
            )
        else:
            records[made] = records[made].model_copy(
                update={"selected": (*records[made].selected, pick)}
            )
        changes.append(f"Weapon Mastery {kind} chosen at {_where(source)}")
    state = state.model_copy(update={"choices": tuple(records)})
    over = [f for f in failures(index, state) if f.code is FailureCode.BOUND_EXCEEDED]
    if over:
        raise _refuse(f"{over[0].detail}; choose no more than that")
    return state, tuple(changes)
