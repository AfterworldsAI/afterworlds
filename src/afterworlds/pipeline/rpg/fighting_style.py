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

Nothing is chosen for the player. :func:`choices` offers the pick still to
make, :func:`findings` the entries to remove, :func:`edited` makes both, and
:func:`revision_failures` refuses only what a revision newly makes wrong. A
level gain may choose a newly gained style, or replace the Fighter's
(:func:`level_offer`, :func:`level_gained`); an unmade one is asked for on
the sheet afterwards, never blocking the level. Play reads
:func:`held_style_feats`.
"""

from __future__ import annotations

from dataclasses import dataclass

from afterworlds.ingestion.mechanical.representation import (
    FightingStyleCantripOptionFact,
    FightingStyleFeatChoiceFact,
    FightingStyleFeatFact,
    SpellDescriptorFact,
)
from afterworlds.models.dnd5e_state import (
    Dnd5eCharacterState,
    FeatSelection,
    GrantSource,
    SpellAccess,
)
from afterworlds.pipeline.rpg.grants import gained_by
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
    "judges_cantrip",
    "level_offer",
    "level_gained",
    "level_refusal",
    "revision_failures",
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
    #: Removal key and why.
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
        remove: list[tuple[str, str]] = []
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
                remove += [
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
                remove += [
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
            remove += [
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
        out.append(
            _Judged(
                f,
                tuple(found),
                tuple(dict.fromkeys(remove)),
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


def failures(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> tuple[StateFailure, ...]:
    """Why the recorded Fighting Style picks are not legal; empty when they
    are (and under a binding that does not type them)."""
    return tuple(dict.fromkeys(x for j in _judge(index, state) for x in j.failures))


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
    """Each recorded feat or option cantrip the player may remove, with why."""
    return tuple(
        Finding(
            key,
            f"{_title(key.rsplit(':', 1)[-1])} from {_feature_title(j.feature)}",
            why,
        )
        for j in _judge(index, state)
        for key, why in j.remove
    )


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
    removable = {f.key for f in findings(index, state)}
    if any(k not in removable for k in remove) or len(set(remove)) != len(remove):
        raise _refuse("a Fighting Style entry named for removal is not one to remove")
    changes: list[str] = []
    gone = {_parse(k) for k in remove}
    feats = list(state.feats or ())
    access = list(state.spell_access or ())
    for record, component, _, target in sorted(gone):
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
