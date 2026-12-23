"""Fighting Style choices on the sheet -- CRD Issue 15d (#231) M1 AC2.

A Fighting Style feature (``classes.md``:4713 Fighter 1, :4801 Champion 7,
:5576 Paladin 2, :6360 Ranger 2) grants one Fighting Style feat of the
player's choice (``feats.md``:83-107). The Paladin's and Ranger's offer,
instead of the feat, two cantrips from the Cleric (Druid) list: Blessed
Warrior, Druidic Warrior. The sheet records the pick as what it grants:

* a feat: a ``FeatSelection`` cited to the feature's choice component;
* the option: its cantrips known, cited to the option's component.

Judged only where the binding types the choice (C26's
``fighting_style_feat_choice``, ``fighting_style_feat`` and
``fighting_style_cantrip_option``); an earlier binding (C25) judges nothing
here and its level gains bringing a style feature stay refused.
For each gained feature: one pick, the feat or the option, never both; the
feat in the Fighting Style category; no feat held twice from any source (a
feat is taken once, ``feats.md``:17); the option's cantrips distinct, level
0, on the bound list and not known twice. A feat cited to a feature the
character has not gained is :mod:`.mastery_legality`'s finding, not judged
twice; an option cantrip cited to one is named here.

A Fighting Style feat taken through another feat choice (an Ability Score
Improvement's "or another feat of your choice for which you qualify",
``classes.md``:288) is judged by that choice's typed ``feat_choice`` and the
feat's typed prerequisite, the Fighting Style feature (``feats.md``:87):
held when the character has gained any typed style feature, whichever
option it took there (C26 contract). Identical faulty entries are removed
together by their one key.

Nothing is chosen for the player. :func:`choices` offers the pick still to
make, :func:`findings` the entries to remove, :func:`edited` makes both, and
:func:`revision_failures` refuses only what a revision newly makes wrong. A
level gain may choose a newly gained style, or replace the Fighter's
(:func:`level_offer`, :func:`level_gained`); an unmade one is asked for on
the sheet afterwards, never blocking the level. Play reads
:func:`held_style_feats`.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from afterworlds.ingestion.mechanical.representation import (
    FeatChoiceFact,
    FeatGrantFact,
    FightingStyleCantripOptionFact,
    FightingStyleFeatChoiceFact,
    FightingStyleFeatFact,
    RecordKind,
    SpellDescriptorFact,
)
from afterworlds.models.dnd5e_state import (
    Dnd5eCharacterState,
    FeatSelection,
    GrantSource,
    SpellAccess,
)
from afterworlds.pipeline.rpg.grants import (
    feat_grant_component,
    feat_grant_identity,
    gained_by,
)
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.errors import (
    FailureCode,
    InvalidStateError,
    StateFailure,
)

__all__ = [
    "PREFIX",
    "Choice",
    "Finding",
    "LevelOffer",
    "choices",
    "edited",
    "failures",
    "findings",
    "held_style_feats",
    "held_through_feat_choices",
    "judges_cantrip",
    "level_offer",
    "level_gained",
    "level_refusal",
    "revision_failures",
    "through_feat_choice_rests_on",
]

#: Repair keys: ``fighting_style:<feature>:<component>:<verb>[:<record>]``,
#: verbs ``feat``, ``warrior``, ``cantrip`` (choose) and ``drop`` (remove).
PREFIX = "fighting_style:"


@dataclass(frozen=True)
class Option:
    key: str
    label: str


@dataclass(frozen=True)
class Choice:
    source: str
    kind: str
    remaining: int
    options: tuple[Option, ...]


@dataclass(frozen=True)
class Finding:
    key: str
    label: str
    problem: str
    evidence: str = "nothing: remove it, or choose what the feature allows"
    #: How many identical recorded entries the key removes.
    entries: int = 1


@dataclass(frozen=True)
class _Option:
    """A cantrip option offered instead of a feature's feat."""

    component: str
    rule: FightingStyleCantripOptionFact


@dataclass(frozen=True)
class _Feature:
    """A style feature's feat choice, with its cantrip option if any."""

    record: str
    component: str
    rule: FightingStyleFeatChoiceFact
    option: _Option | None


# -- typed authority (one reader each, so a rename is one line) -------------


def _style_feat(index: AuthorityIndex, feat: str) -> bool:
    record = index.record(feat)
    return record is not None and any(
        isinstance(f.fact, FightingStyleFeatFact)
        for c in record.components
        for f in c.facts
    )


def _features(index: AuthorityIndex) -> list[_Feature]:
    """Every style feature the binding types, with its option."""
    choices: dict[tuple[str, str], FightingStyleFeatChoiceFact] = {}
    options: dict[tuple[str, str], _Option] = {}
    for key, record in index.records.items():
        for c in record.components:
            for f in c.facts:
                if isinstance(f.fact, FightingStyleFeatChoiceFact):
                    choices[(key, c.semantic_key)] = f.fact
                elif isinstance(f.fact, FightingStyleCantripOptionFact):
                    at = f.fact.instead_of
                    options[(at.record_key, at.component_key)] = _Option(
                        c.semantic_key, f.fact
                    )
    return [
        _Feature(record, component, rule, options.get((record, component)))
        for (record, component), rule in sorted(choices.items())
    ]


def _gained(index: AuthorityIndex, state: Dnd5eCharacterState) -> list[_Feature]:
    """The style features gained: in a held class's progression at its
    level, or a subclass feature from its own gain level (as
    ``checks._features`` reads them; not imported, so that :mod:`.grants`
    may import this module)."""
    held: set[str] = set()
    for cl in state.classes or ():
        held |= {
            e.entitlement_key
            for e in index.progression(cl.class_record_key)
            if e.level <= cl.level
        }
        if cl.subclass_record_key:
            prefix = cl.subclass_record_key + "."
            held |= {
                f.record
                for f in _features(index)
                if f.record.startswith(prefix) and gained_by(index, f.record, cl.level)
            }
    return [f for f in _features(index) if f.record in held]


def _levels(index: AuthorityIndex, spell: str) -> set[int]:
    record = index.record(spell)
    return {
        f.fact.level
        for c in (record.components if record is not None else ())
        for f in c.facts
        if isinstance(f.fact, SpellDescriptorFact)
    }


def _list_cantrips(index: AuthorityIndex, cls: str) -> tuple[str, ...]:
    return tuple(
        sorted(s for s in index.spell_lists.get(cls, ()) if _levels(index, s) == {0})
    )


def judges_cantrip(index: AuthorityIndex, entry: SpellAccess) -> bool:
    """Whether *entry* is a cantrip cited to a typed cantrip option (judged
    here, not by :mod:`.order_roles`)."""
    return entry.mode == "cantrip_known" and any(
        f.option is not None
        and (entry.source.record_key, entry.source.component_key)
        == (f.record, f.option.component)
        for f in _features(index)
    )


# -- judging ----------------------------------------------------------------


def _title(key: str) -> str:
    return key.rsplit(".", 1)[-1].replace("_", " ").title()


def _feature_title(f: _Feature) -> str:
    owner = f.record.split(".")[1].title()
    return f"{owner} {_title(f.component)}"


def _key(record: str, component: str, verb: str, target: str = "") -> str:
    return f"{PREFIX}{record}:{component}:{verb}" + (f":{target}" if target else "")


@dataclass(frozen=True)
class _Judged:
    feature: _Feature
    failures: tuple[StateFailure, ...]
    #: Removal key and why, once per recorded entry it removes.
    remove: tuple[tuple[str, str], ...]
    #: Feats and cantrips that stand.
    feats: tuple[str, ...]
    cantrips: tuple[str, ...]

    @property
    def made(self) -> bool:
        f = self.feature
        option = f.option.rule.cantrips if f.option is not None else None
        return len(self.feats) >= f.rule.count or (
            option is not None and len(self.cantrips) >= option
        )


def _first_holders(state: Dnd5eCharacterState) -> dict[str, int]:
    """The first selection (index in ``state.feats``) of each feat."""
    first: dict[str, int] = {}
    for i, feat in enumerate(state.feats or ()):
        first.setdefault(feat.feat_record_key, i)
    return first


def _judge(index: AuthorityIndex, state: Dnd5eCharacterState) -> list[_Judged]:
    first = _first_holders(state)
    feats = list(enumerate(state.feats or ()))
    known = [a for a in state.spell_access or () if a.mode == "cantrip_known"]
    out: list[_Judged] = []
    for f in _gained(index, state):
        where = f"{f.record}/{f.component}"
        path = f"feats[{where}]"
        found: list[StateFailure] = []
        remove: list[tuple[str, str]] = []  # one per faulty entry
        extra: list[tuple[str, str]] = []  # a standing entry's, once per key
        good_feats: list[str] = []
        cited: dict[str, str] = {}  # each good feat's component, as keyed

        def bad(
            target: str,
            why: str,
            at: str = path,
            comp: str = f.component,
            record: str = f.record,
            found: list[StateFailure] = found,
            remove: list[tuple[str, str]] = remove,
        ) -> None:
            found.append(StateFailure(FailureCode.INCONSISTENT, f"{at}.{target}", why))
            remove.append((_key(record, comp, "drop", target), why))

        for i, sel in feats:
            if sel.source.record_key != f.record:
                continue
            feat = sel.feat_record_key
            # A legacy citation of the feature alone names its one feat choice.
            if sel.source.component_key not in (f.component, None):
                bad(
                    feat,
                    f"{feat} is cited to {f.record}/"
                    f"{sel.source.component_key}, which grants no feat",
                    comp=sel.source.component_key or "-",
                )
            elif not _style_feat(index, feat):
                bad(
                    feat,
                    f"{feat} is not a Fighting Style feat; {where} grants one",
                    comp=sel.source.component_key or "-",
                )
            elif first[feat] != i or feat in good_feats:
                bad(
                    feat,
                    f"{feat} is already held; a feat is taken once",
                    comp=sel.source.component_key or "-",
                )
            else:
                good_feats.append(feat)
                cited[feat] = sel.source.component_key or "-"
        good_cantrips: list[str] = []
        if f.option is not None:
            o = f.option
            opath = f"spell_access[{f.record}/{o.component}]"
            listed = set(_list_cantrips(index, o.rule.spell_list_of))
            mine = [
                a
                for a in known
                if (a.source.record_key, a.source.component_key)
                == (f.record, o.component)
            ]
            ids = {id(a) for a in mine}
            for a in mine:
                spell = a.spell_record_key
                others = sum(
                    b.spell_record_key == spell for b in known if id(b) not in ids
                )
                if spell not in listed:
                    bad(
                        spell,
                        f"{spell} is not a cantrip on the {o.rule.spell_list_of} "
                        "spell list",
                        at=opath,
                        comp=o.component,
                    )
                elif spell in good_cantrips or others:
                    bad(
                        spell,
                        f"{spell} would be known twice; a cantrip is known once",
                        at=opath,
                        comp=o.component,
                    )
                else:
                    good_cantrips.append(spell)
            if good_feats and good_cantrips:
                found.append(
                    StateFailure(
                        FailureCode.INCONSISTENT,
                        path,
                        f"{where} records both a feat and {_title(o.component)}; "
                        "the Sojourner takes one, never both",
                    )
                )
                extra += [
                    (_key(f.record, cited[x], "drop", x), "one pick, not both")
                    for x in good_feats
                ] + [
                    (_key(f.record, o.component, "drop", x), "one pick, not both")
                    for x in good_cantrips
                ]
            if len(good_cantrips) > o.rule.cantrips:
                found.append(
                    StateFailure(
                        FailureCode.BOUND_EXCEEDED,
                        f"{opath}.count",
                        f"{_title(o.component)} teaches {o.rule.cantrips} "
                        f"cantrips; the sheet records {len(good_cantrips)}",
                    )
                )
                extra += [
                    (_key(f.record, o.component, "drop", x), "more than allowed")
                    for x in good_cantrips
                ]
        if len(good_feats) > f.rule.count:
            found.append(
                StateFailure(
                    FailureCode.BOUND_EXCEEDED,
                    f"{path}.count",
                    f"{where} grants {f.rule.count} Fighting Style feat; the "
                    f"sheet records {len(good_feats)}",
                )
            )
            extra += [
                (_key(f.record, cited[x], "drop", x), "more than allowed")
                for x in good_feats
            ]
        judged = _Judged(f, (), (), tuple(good_feats), tuple(good_cantrips))
        if not judged.made and not any(
            x.code is not FailureCode.MISSING_STATE for x in found
        ):
            what = "a Fighting Style feat"
            if f.option is not None:
                what += (
                    f", or {_title(f.option.component)}'s {f.option.rule.cantrips} "
                    f"{_title(f.option.rule.spell_list_of)} cantrips"
                )
            found.append(
                StateFailure(
                    FailureCode.MISSING_STATE,
                    f"{path}.count",
                    f"{where}: choose {what}",
                )
            )
        # A standing entry is removed once, whichever faults name it.
        firsts: dict[str, str] = {}
        for k, why in extra:
            firsts.setdefault(k, why)
        out.append(
            _Judged(
                f,
                tuple(found),
                (*remove, *firsts.items()),
                tuple(good_feats),
                tuple(good_cantrips),
            )
        )
    out += _ungained_cantrips(index, state, {j.feature.record for j in out})
    return out


def _ungained_cantrips(
    index: AuthorityIndex, state: Dnd5eCharacterState, gained: set[str]
) -> list[_Judged]:
    """Option cantrips cited to a style feature the character has not
    gained: invented, removable."""
    out = []
    for f in _features(index):
        if f.option is None or f.record in gained:
            continue
        cited = [
            a.spell_record_key
            for a in state.spell_access or ()
            if a.mode == "cantrip_known"
            and (a.source.record_key, a.source.component_key)
            == (f.record, f.option.component)
        ]
        if not cited:
            continue
        where = f"{f.record}/{f.option.component}"
        out.append(
            _Judged(
                f,
                tuple(
                    StateFailure(
                        FailureCode.INCONSISTENT,
                        f"spell_access[{where}].{s}",
                        f"{s} is recorded as a cantrip from {where}, which the "
                        "character has not gained",
                    )
                    for s in cited
                ),
                tuple(
                    (_key(f.record, f.option.component, "drop", s), "not gained")
                    for s in cited
                ),
                (),
                (),
            )
        )
    return out


def _through_feat_choices(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> tuple[list[tuple[StateFailure, str | None]], dict[str, frozenset[str]]]:
    """Fighting Style feats recorded through a feat choice that is not a
    style feature's: each fault with its removal key (``None``: evidence
    asked for, nothing to remove), and the feats held, each with the records
    its holding rests on (the choice's source; the style feature that met
    the prerequisite).

    Judged where the binding types ``fighting_style_feat`` (C26). The
    source must type a feat grant or choice; the choice admits the feat by
    name, or by "any feat whose prerequisites are met", and then the
    character met the prerequisite, a Fighting Style feature, when the feat
    was taken (:func:`_qualified_gains`); the feat is not held twice; the
    choice's gains are not exceeded. A class feature not gained is
    :mod:`.mastery_legality`'s finding, not named twice."""
    styles = {f.record for f in _features(index)}
    progressed = {
        e.entitlement_key
        for cl in state.classes or ()
        for e in index.progression(cl.class_record_key)
        if e.level <= cl.level
    }
    first = _first_holders(state)
    faults: list[tuple[StateFailure, str | None]] = []
    held: dict[str, frozenset[str]] = {}
    # Feats an "any feat" choice admits, by grant (a bare citation and its
    # component are one), to judge when taken; each keeps its own citation.
    timed: dict[
        tuple[str, str | None], list[tuple[str, GrantSource, FeatChoiceFact]]
    ] = {}
    for i, sel in enumerate(state.feats or ()):
        feat, src = sel.feat_record_key, sel.source
        if src.record_key in styles or not _style_feat(index, feat):
            continue
        record = index.record(src.record_key)
        if (
            record is not None
            and record.kind is RecordKind.CLASS_FEATURE
            and src.record_key not in progressed
        ):
            continue
        facts = _feat_facts(index, src)
        rules = [x for x in facts if isinstance(x, FeatChoiceFact)]
        granted = any(isinstance(x, FeatGrantFact) and x.feat == feat for x in facts)
        where = f"{src.record_key}/{src.component_key}"
        code, why = FailureCode.INCONSISTENT, ""
        named = granted or any(r.named_feat == feat for r in rules)
        anyfeat = [r for r in rules if r.or_any_feat_whose_prerequisites_are_met]
        if not rules and not granted:
            why = f"{where} grants no feat"
        elif not named and not anyfeat:
            why = f"{where} does not admit a Fighting Style feat"
        elif first[feat] != i:
            why = f"{feat} is already held; a feat is taken once"
        else:
            allowed = _allowed(index, state, rules)
            # A repeat is named "already held" alone, so it is not counted:
            # removing it never takes the entry that stands.
            grant = feat_grant_identity(index, src)
            taken = sum(
                feat_grant_identity(index, f.source) == grant
                and first[f.feat_record_key] == j
                for j, f in enumerate(state.feats or ())
            )
            if allowed is not None and taken > allowed:
                code = FailureCode.BOUND_EXCEEDED
                why = f"{where} entitles {allowed} feat(s); the sheet records {taken}"
        key = _key(src.record_key, src.component_key or "-", "drop", feat)
        if why:
            faults.append((StateFailure(code, f"feats[{where}].{feat}", why), key))
        elif named:
            held[feat] = frozenset({src.record_key})
        else:
            timed.setdefault(feat_grant_identity(index, src), []).append(
                (feat, src, anyfeat[0])
            )
    for (record_key, component), picks in timed.items():
        src = GrantSource(record_key=record_key, component_key=component)
        where = f"{record_key}/{component}"
        least, most, why, rests = _qualified_gains(index, state, src, picks[0][2])
        for feat, cited, _ in picks:
            at = f"{cited.record_key}/{cited.component_key}"
            path = f"feats[{at}].{feat}"
            key = _key(cited.record_key, cited.component_key or "-", "drop", feat)
            if len(picks) <= least:
                held[feat] = frozenset({record_key, *rests})
            elif len(picks) > most:
                failure = StateFailure(FailureCode.INCONSISTENT, path, f"{feat} {why}")
                faults.append((failure, key))
            else:  # the order of levels decides, and the sheet lacks it
                ask = (
                    f"{feat} through {where} requires the Fighting Style feature when "
                    "it was taken; record the order the levels were gained "
                    "(level_history) to show it"
                )
                faults.append(
                    (
                        StateFailure(FailureCode.MISSING_STATE, "level_history", ask),
                        None,
                    )
                )
    return faults, held


def _qualified_gains(
    index: AuthorityIndex,
    state: Dnd5eCharacterState,
    src: GrantSource,
    rule: FeatChoiceFact,
) -> tuple[int, int, str, frozenset[str]]:
    """How many of *src*'s feat gains came after the character gained a
    Fighting Style feature (``feats.md``:87; a feat's prerequisite is met
    when it is taken): the fewest and most any order of levels allows, why
    a feat beyond that fails, and the style feature(s) a qualified gain
    rests on. ``level_history`` fixes the order, so the two agree; without
    it only a class's own levels are ordered. A history that does not match
    the class levels (stale; the model refuses one, a copy need not) orders
    nothing.

    The style features are the class-level ones the binding types (the
    reviewed routes); a subclass's additional style always follows its
    class's own. A source no class progression gains (none in SRD 5.2.1
    admits a Fighting Style feat) is never counted as qualified."""
    route = {f.record for f in _features(index) if f.record.count(".") == 2}
    entitlement = rule.gain_levels.entitlement_key if rule.gain_levels else None
    entitlement = entitlement or src.record_key
    none = "requires the Fighting Style feature, which the character has not gained"
    history = state.level_history
    if history is not None and Counter(history) != {
        cl.class_record_key: cl.level for cl in state.classes or ()
    }:
        history = None
    if history is not None:
        reached: dict[str, int] = {}
        style: tuple[int, str] | None = None
        gains: list[int] = []
        for at, cls in enumerate(history, 1):
            reached[cls] = reached.get(cls, 0) + 1
            for e in index.progression(cls):
                if e.level != reached[cls]:
                    continue
                if e.entitlement_key in route and style is None:
                    style = at, e.entitlement_key
                if e.entitlement_key == entitlement:
                    gains.append(at)
        if style is None:
            return 0, 0, none, frozenset()
        after = sum(at > style[0] for at in gains)
        levels = ", ".join(str(at) for at in gains) or "none"
        return (
            after,
            after,
            (
                "requires the Fighting Style feature when it is taken; by the "
                "recorded level order the feature came at character level "
                f"{style[0]}, and "
                f"{src.record_key}/{src.component_key} at character level(s) {levels}, "
                f"{after} of them after it"
            ),
            frozenset({style[1]}),
        )
    own_style: dict[str, tuple[int, str]] = {}
    gained: list[tuple[str, int]] = []
    for cl in state.classes or ():
        for e in index.progression(cl.class_record_key):
            if e.level > cl.level:
                continue
            if e.entitlement_key in route:
                own_style[cl.class_record_key] = min(
                    (e.level, e.entitlement_key),
                    own_style.get(cl.class_record_key, (e.level, e.entitlement_key)),
                )
            if e.entitlement_key == entitlement:
                gained.append((cl.class_record_key, e.level))
    if not own_style:
        return 0, 0, none, frozenset()
    early = [
        cls for cls, level in gained if cls in own_style and own_style[cls][0] < level
    ]
    rests = frozenset(own_style[cls][1] for cls in early)
    return len(early), len(gained), none, rests


def _feat_facts(index: AuthorityIndex, src: GrantSource) -> list[object]:
    """The facts of *src*'s component; for a citation of the record alone,
    its one component typing a feat grant or choice (as a legacy style
    citation is read: :func:`.grants.feat_grant_component`), else none."""
    resolved = feat_grant_component(index, src)
    component = None if resolved is None else index.component(src.record_key, resolved)
    return [x.fact for x in component.facts] if component is not None else []


def _allowed(
    index: AuthorityIndex, state: Dnd5eCharacterState, rules: list[FeatChoiceFact]
) -> int | None:
    """How many feats a component's typed choice entitles now (``None``:
    unstated). A choice gained at levels counts each gain."""
    if len(rules) != 1:
        return None
    rule = rules[0]
    if rule.gain_levels is None:
        return rule.count
    gains = sum(
        e.entitlement_key == rule.gain_levels.entitlement_key and e.level <= cl.level
        for cl in state.classes or ()
        for e in index.progression(cl.class_record_key)
    )
    return gains * (rule.count_per_gain or 1)


def held_through_feat_choices(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> frozenset[str]:
    """The Fighting Style feats this character legally holds through a feat
    choice other than a style feature's (an Ability Score Improvement):
    the play reader's predicate for that route."""
    return frozenset(_through_feat_choices(index, state)[1])


def through_feat_choice_rests_on(
    index: AuthorityIndex, state: Dnd5eCharacterState, feat: str
) -> frozenset[str]:
    """The records *feat*'s holding through a feat choice rests on: the
    choice's source and the style feature that met its prerequisite. Empty
    when it is not so held."""
    return _through_feat_choices(index, state)[1].get(feat, frozenset())


def failures(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> tuple[StateFailure, ...]:
    """Why the recorded Fighting Style picks are not legal; empty when they
    are (and under a binding that does not type them)."""
    return tuple(
        dict.fromkeys(
            [x for j in _judge(index, state) for x in j.failures]
            + [x for x, _ in _through_feat_choices(index, state)[0]]
        )
    )


def revision_failures(
    index: AuthorityIndex, stored: Dnd5eCharacterState, proposed: Dnd5eCharacterState
) -> tuple[StateFailure, ...]:
    """What replacing *stored* with *proposed* newly makes wrong. A style
    still to choose is never refused: a level is gained and the style asked
    for on the sheet."""
    before = {(f.code, f.path) for f in failures(index, stored)}
    return tuple(
        f
        for f in failures(index, proposed)
        if (f.code, f.path) not in before and f.code is not FailureCode.MISSING_STATE
    )


def held_style_feats(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> frozenset[str]:
    """The Fighting Style feats this character legally holds through a
    gained style feature: the play reader's predicate. A sheet whose pick is
    faulty for a feature holds nothing from that feature."""
    return frozenset(
        feat
        for j in _judge(index, state)
        if not any(x.code is not FailureCode.MISSING_STATE for x in j.failures)
        for feat in j.feats
    )


# -- the player's picks ------------------------------------------------------


def _taken(state: Dnd5eCharacterState) -> set[str]:
    return {f.feat_record_key for f in state.feats or ()}


def _style_options(index: AuthorityIndex, taken: set[str], f: _Feature) -> list[Option]:
    return [
        Option(_key(f.record, f.component, "feat", k), _title(k))
        for k in sorted(index.records)
        if k not in taken and _style_feat(index, k)
    ]


def choices(index: AuthorityIndex, state: Dnd5eCharacterState) -> tuple[Choice, ...]:
    """Each gained style feature whose pick is still to make: its feats
    (not held from any source) and, where offered, its option with the
    list cantrips not already known. A partly made option offers only its
    remaining cantrips."""
    taken = _taken(state)
    known = {
        a.spell_record_key
        for a in state.spell_access or ()
        if a.mode == "cantrip_known"
    }
    out: list[Choice] = []
    gained = {g.record for g in _gained(index, state)}
    for j in _judge(index, state):
        f = j.feature
        if j.made or f.record not in gained:
            continue
        if any(x.code is not FailureCode.MISSING_STATE for x in j.failures):
            continue  # removals first: the pick is offered on a clean slate
        title = _feature_title(f)
        if not j.cantrips:
            options = _style_options(index, taken, f)
            if f.option is not None:
                options.append(
                    Option(
                        _key(f.record, f.option.component, "warrior"),
                        f"{_title(f.option.component)} (two "
                        f"{_title(f.option.rule.spell_list_of)} cantrips, below)",
                    )
                )
            if options:
                out.append(Choice(title, "Fighting Style", 1, tuple(options)))
        if f.option is not None:
            o = f.option
            cantrips = [
                Option(_key(f.record, o.component, "cantrip", s), _title(s))
                for s in _list_cantrips(index, o.rule.spell_list_of)
                if s not in known
            ]
            remaining = o.rule.cantrips - len(j.cantrips)
            if cantrips and remaining > 0:
                out.append(
                    Choice(
                        title,
                        f"{_title(o.component)} cantrip (only with "
                        f"{_title(o.component)})",
                        remaining,
                        tuple(cantrips),
                    )
                )
    return tuple(out)


def findings(index: AuthorityIndex, state: Dnd5eCharacterState) -> tuple[Finding, ...]:
    """Each recorded feat or option cantrip the player may remove, with why;
    identical entries are one finding naming how many it removes."""
    found: dict[str, Finding] = {}
    rows = [
        (key, f"{_title(key.rsplit(':', 1)[-1])} from {_feature_title(j.feature)}", why)
        for j in _judge(index, state)
        for key, why in j.remove
    ] + [
        (key, f"{_title(key.rsplit(':', 1)[-1])} from {_source_title(key)}", x.detail)
        for x, key in _through_feat_choices(index, state)[0]
        if key is not None
    ]
    for key, label, why in rows:
        if key in found:
            n = found[key].entries + 1
            found[key] = Finding(key, f"{label} (recorded {n} times)", why, entries=n)
        else:
            found[key] = Finding(key, label, why)
    return tuple(found.values())


def _source_title(key: str) -> str:
    """'Fighter Ability Score Improvement' for a removal key's source."""
    record = _parse(key)[0]
    parts = record.split(".")
    owner = f"{parts[1].title()} " if len(parts) > 2 else ""
    return owner + _title(record)


def _refuse(detail: str) -> InvalidStateError:
    return InvalidStateError((StateFailure(FailureCode.INCONSISTENT, "feats", detail),))


def _parse(key: str) -> tuple[str, str, str, str]:
    record, component, verb, *target = key.removeprefix(PREFIX).split(":")
    return record, component, verb, target[0] if target else ""


def edited(
    index: AuthorityIndex,
    state: Dnd5eCharacterState,
    choose: tuple[str, ...],
    remove: tuple[str, ...],
) -> tuple[Dnd5eCharacterState, tuple[str, ...]]:
    """*state* with the named entries removed, then the picks made, and what
    changed. A key not offered, a part of a choice, or both a feat and the
    option for one feature is refused and nothing is done."""
    if not choose and not remove:
        return state, ()
    start = state
    removable = {f.key: f.entries for f in findings(index, state)}
    if any(k not in removable for k in remove) or len(set(remove)) != len(remove):
        raise _refuse("a Fighting Style entry named for removal is not one to remove")
    changes: list[str] = []
    # Identical entries share a key; it removes the faulty ones, never one
    # that stands (a feat held once keeps its first entry).
    gone = sorted(_parse(k) for k in remove for _ in range(removable[k]))
    feats = list(state.feats or ())
    access = list(state.spell_access or ())
    for record, component, _, target in gone:
        at = next(
            (
                i
                for i, s in enumerate(feats)
                if (
                    s.source.record_key,
                    s.source.component_key or "-",
                    s.feat_record_key,
                )
                == (record, component, target)
            ),
            None,
        )
        if at is not None:
            del feats[at]
            changes.append(f"{target} from {record}/{component} removed")
            continue
        at = next(
            (
                i
                for i, a in enumerate(access)
                if (a.source.record_key, a.source.component_key, a.spell_record_key)
                == (record, component, target)
            ),
            None,
        )
        if at is None:
            raise _refuse(f"{target} from {record}/{component} is not on the sheet")
        del access[at]
        changes.append(f"the cantrip {target} from {record}/{component} removed")
    state = state.model_copy(
        update={
            "feats": tuple(feats) if feats or state.feats is not None else None,
            "spell_access": (
                tuple(access) if access or state.spell_access is not None else None
            ),
        }
    )
    if not choose:
        return state, tuple(changes)
    offered = {o.key: c for c in choices(index, state) for o in c.options}
    if any(k not in offered for k in choose) or len(set(choose)) != len(choose):
        raise _refuse("a Fighting Style pick is not one the sheet offers")
    by_choice: dict[Choice, int] = {}
    for k in choose:
        by_choice[offered[k]] = by_choice.get(offered[k], 0) + 1
    if any(n != c.remaining for c, n in by_choice.items()):
        raise _refuse("each Fighting Style choice is made whole")
    by_feature = {f.record: f for f in _gained(index, state)}
    picked = [_parse(k) for k in choose]
    for record in {p[0] for p in picked}:
        f = by_feature[record]
        verbs = {p[2] for p in picked if p[0] == record}
        option_chosen = f.option is not None and any(
            j.feature.record == record and j.cantrips for j in _judge(index, state)
        )
        if "feat" in verbs and verbs & {"warrior", "cantrip"}:
            raise _refuse(
                f"{record}: take a Fighting Style feat or the option, not both"
            )
        if "cantrip" in verbs and "warrior" not in verbs and not option_chosen:
            raise _refuse(f"{record}: choose the option together with its cantrips")
        if "warrior" in verbs and "cantrip" not in verbs:
            raise _refuse(f"{record}: the option needs its cantrips")
    for record, component, verb, target in picked:
        if verb == "feat":
            feats.append(
                FeatSelection(
                    feat_record_key=target,
                    source=GrantSource(record_key=record, component_key=component),
                )
            )
            changes.append(f"Fighting Style feat {target} chosen at {record}")
        elif verb == "cantrip":
            access.append(
                SpellAccess(
                    pool_id=f"{record}/{component}",
                    spell_record_key=target,
                    mode="cantrip_known",
                    source=GrantSource(record_key=record, component_key=component),
                )
            )
            changes.append(f"the cantrip {target} chosen at {record}/{component}")
    state = state.model_copy(
        update={
            "feats": tuple(feats) if feats or state.feats is not None else None,
            "spell_access": (
                tuple(access) if access or state.spell_access is not None else None
            ),
        }
    )
    new = revision_failures(index, start, state)
    if new:
        raise _refuse(new[0].detail)
    return state, tuple(changes)


# -- a level gain --------------------------------------------------------------


@dataclass(frozen=True)
class LevelOffer:
    """A Fighting Style pick a level gain may make: the feats offered, the
    feature they are chosen through and, for a Fighter replacement, the feat
    replaced (``None``: a style not yet chosen)."""

    options: tuple[str, ...]
    feature: str
    component: str
    replacing: str | None = None


def level_refusal(index: AuthorityIndex, class_key: str, level: int) -> str | None:
    """Why class level *level* of *class_key* cannot be gained because of a
    style feature it brings: the binding does not type its choice. ``None``
    when it brings none or the choice is typed."""
    brings = {
        e.entitlement_key for e in index.progression(class_key) if e.level == level
    }
    typed = {f.record for f in _features(index)}
    untyped = sorted(
        k for k in brings if k.endswith(".fighting_style") and k not in typed
    )
    if untyped:
        return (
            f"Level {level} in this class brings a Fighting Style, whose choice "
            "this story's Rules Package does not state, so this sheet cannot "
            "record it yet."
        )
    return None


def level_offer(
    index: AuthorityIndex, state: Dnd5eCharacterState, class_key: str, level: int
) -> LevelOffer | None:
    """The style pick class level *level* of *class_key* allows: a style
    feature it newly brings; else one already gained with nothing chosen yet
    (left pending, as Weapon Mastery may be); else
    (``replaceable_on_class_level_gain``) a replacement of the feat recorded
    for a held one of this class. ``None`` while the sheet has a style fault
    to repair."""
    taken = _taken(state)

    def offer(f: _Feature, replacing: str | None = None) -> LevelOffer:
        names = tuple(o.key.rsplit(":", 1)[-1] for o in _style_options(index, taken, f))
        return LevelOffer(names, f.record, f.component, replacing)

    brings = {
        e.entitlement_key for e in index.progression(class_key) if e.level == level
    }
    for f in _features(index):
        if f.record in brings:
            return offer(f)
    judged = _judge(index, state)
    if any(x.code is not FailureCode.MISSING_STATE for j in judged for x in j.failures):
        return None  # repair the sheet first
    for j in judged:
        if not j.feats and not j.cantrips:
            return offer(j.feature)
    for j in judged:
        f = j.feature
        mine = any(e.entitlement_key == f.record for e in index.progression(class_key))
        if mine and f.rule.replaceable_on_class_level_gain and len(j.feats) == 1:
            return offer(f, j.feats[0])
    return None


def level_gained(
    index: AuthorityIndex,
    before: Dnd5eCharacterState,
    after: Dnd5eCharacterState,
    class_key: str,
    level: int,
    pick: str,
) -> tuple[Dnd5eCharacterState, str]:
    """*after* (the level gained) with *pick* (admitted by
    :func:`level_offer` on *before*) recorded, and what changed."""
    offer = level_offer(index, before, class_key, level)
    assert offer is not None and pick in offer.options  # noqa: S101
    feats = list(after.feats or ())
    if offer.replacing is None:
        feats.append(
            FeatSelection(
                feat_record_key=pick,
                source=GrantSource(
                    record_key=offer.feature, component_key=offer.component
                ),
            )
        )
        told = f"Fighting Style feat {pick} chosen at {offer.feature}"
    else:
        i = next(
            i
            for i, s in enumerate(feats)
            if s.feat_record_key == offer.replacing
            and s.source.record_key == offer.feature
        )
        feats[i] = feats[i].model_copy(update={"feat_record_key": pick})
        told = f"Fighting Style feat {offer.replacing} replaced by {pick}"
    return after.model_copy(update={"feats": tuple(feats)}), told
