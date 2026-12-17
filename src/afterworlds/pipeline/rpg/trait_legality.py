"""Speed and damage-response legality -- CRD Issue 15d, acceptance criterion 2.

The sheet's ``speeds`` and ``damage_responses`` record standing, unconditional
grants, each with its source (2b). CRD Issue 2b checks only that the source
exists. This module judges them against the sheet's own records and the
bound authority's typed grants (C22's ``speed_grant``,
``speed_increase`` and ``damage_response_grant``); no SRD number is written
here.

A recorded entry is wrong when:

* *not held* -- it cites a source the character does not hold (its species
  or background, a class or subclass it has, a class feature it has gained,
  a feat it selected);
* *active only* -- its source types a duration (``EffectLastsFact`` or
  ``EffectMaximumDurationFact``: Rage), so it applies only while active and is
  derived in play, never recorded as standing (#231 Owner ruling Q1);
* *conditional* -- its source's only matching grants hold under a condition
  judged in play (a ``conditional`` damage response; a ``speed_increase``,
  which depends on worn armor: Owner rulings Q2, Q4);
* *invented* -- no grant of its source matches it for this character (its
  mode or damage type, its value, or the option the character chose), it
  cites a component of the source that types none, or the source types none
  of that kind at all on a binding that types the kind (C22 typed every
  standing one a species, class feature or feat gives; an override that
  strips one leaves none);
* *replaced* -- a general grant of one mode where the character chose an
  option whose grant replaces it (a Wood Elf's 35-foot Speed, not the Elf's
  30: C22 ``reviewed.json``);
* *relational* -- a number recorded for a Speed equal to the character's
  Speed (``equal_to_speed``), which follows Speed as it stands in play;
* *conflicting* -- two Speeds of one movement mode with different values or
  hover: a character has one Speed per mode (Q2).

A standing grant the character holds with nothing recorded for it is
*omitted* (never a relational one). A grant's option counts as chosen only
where the sheet records the choice (origin vocabularies); an origin choice
a species grant keys on and the sheet does not record is *unchosen*, named
on the field it decides and offered to the player (:func:`origin_choices`,
:func:`chosen`). A class-side option no sheet records yet is neither
required nor refused. Not judged here: a rest-selected response (mutable
state with rest timing: Q3), and any binding that types no grant of that
kind (C21 and earlier: values and omissions unjudged).

Nothing recorded is removed for the player: a faulty entry may lack only its
evidence (a legacy sheet), so the player names each removal (:func:`edited`).
The one exception is the player's own origin pick (:func:`chosen`): a species
entry only that pick makes wrong goes with it, listed in the preview, since
it is legal until the pick and the pick could not pass the revision gate
beside it.
An omission with exactly one value the sources determine is added by the
repair (:func:`repaired`).
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from afterworlds.ingestion.mechanical.representation import (
    ChosenOption,
    DamageResponseGrantFact,
    DamageScope,
    EffectLastsFact,
    EffectMaximumDurationFact,
    GrantAuthority,
    MovementMode,
    SpeedGrantFact,
    SpeedIncreaseFact,
)
from afterworlds.models.dnd5e_state import (
    VOCABULARIES,
    ChoiceRecord,
    DamageResponseGrant,
    Dnd5eCharacterState,
    GrantSource,
    SpeedGrant,
    VocabularyChoice,
)
from afterworlds.models.dnd5e_vocabulary import ORIGIN_CHOICE_SOURCES
from afterworlds.pipeline.rpg.armor_class_legality import gained
from afterworlds.pipeline.rpg.invocations import (
    held_invocations,
    prerequisite_failures,
)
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
    "CHOICE_PREFIX",
    "FIELDS",
    "OriginChoice",
    "Trait",
    "TraitFinding",
    "choice_key",
    "chosen",
    "describe",
    "edited",
    "failures",
    "findings",
    "key",
    "origin_choices",
    "repaired",
    "revision_failures",
]

Trait = SpeedGrant | DamageResponseGrant
FIELDS: dict[str, type[Trait]] = {
    "speeds": SpeedGrant,
    "damage_responses": DamageResponseGrant,
}
_FIELD = {kind: name for name, kind in FIELDS.items()}
_DURATIONS = (EffectLastsFact, EffectMaximumDurationFact)
#: The sheet vocabulary that records each origin choice component.
_VOCABULARY = {
    source: name
    for name, enum in VOCABULARIES.items()
    for vocabulary, source in ORIGIN_CHOICE_SOURCES.items()
    if vocabulary is enum
}


@dataclass(frozen=True)
class TraitFinding:
    """A recorded Speed or damage response the player may remove."""

    grant: Trait
    problem: str
    evidence: str


@dataclass(frozen=True)
class _Fault:
    #: What the fault is about, stable across revisions (the revision gate).
    identity: str
    failure: StateFailure
    #: The recorded entry, or ``None`` for an omission.
    grant: Trait | None = None
    evidence: str = ""
    #: An omission's only determined entry, which the repair adds.
    adds: Trait | None = None


def key(grant: Trait) -> str:
    """*grant*'s identity on the player's surface (as ``grant_key``)."""
    return f"{_FIELD[type(grant)]}:{grant.model_dump_json()}"


def _where(source: GrantSource) -> str:
    return f"{source.record_key}/{source.component_key or '-'}"


def describe(grant: Trait) -> str:
    if isinstance(grant, SpeedGrant):
        hover = " (hover)" if grant.hover else ""
        return f"{grant.mode.value} Speed {grant.feet} ft.{hover}"
    return f"{grant.response.value} to {grant.damage_type.value} damage"


def _holds(index: AuthorityIndex, state: Dnd5eCharacterState, record: str) -> bool:
    classes = state.classes or ()
    return (
        record in {o.record_key for o in (state.species, state.background) if o}
        or record in {c.class_record_key for c in classes}
        or record in {c.subclass_record_key for c in classes if c.subclass_record_key}
        or any(f.feat_record_key == record for f in state.feats or ())
        or gained(index, state, record)
        or record in held_invocations(index, state)
    )


def _active_only(
    index: AuthorityIndex, state: Dnd5eCharacterState, record: str
) -> bool:
    # A species or background is held for good, whatever its traits last.
    if record in {o.record_key for o in (state.species, state.background) if o}:
        return False
    found = index.record(record)
    return found is not None and any(
        isinstance(f.fact, _DURATIONS) for c in found.components for f in c.facts
    )


def _facts(
    index: AuthorityIndex, record: str, kind: type[object]
) -> list[tuple[str, object]]:
    """(component, fact) for each fact of *kind* on *record*."""
    found = index.record(record)
    return [
        (c.semantic_key, f.fact)
        for c in (found.components if found is not None else ())
        for f in c.facts
        if isinstance(f.fact, kind)
    ]


def _option(state: Dnd5eCharacterState, chosen: ChosenOption | None) -> bool | None:
    """Whether the sheet chose *chosen*'s option: ``None`` when it records no
    choice of that kind (a class-side choice no sheet records yet)."""
    if chosen is None:
        return True
    vocabulary = _VOCABULARY.get(
        (chosen.choice.record_key, chosen.choice.component_key)
    )
    values = [
        s.value
        for c in state.choices or ()
        for s in c.selected
        if isinstance(s, VocabularyChoice) and s.vocabulary == vocabulary
    ]
    if vocabulary is None or not values:
        return None
    return chosen.option in values


def _covers(fact: DamageResponseGrantFact, grant: DamageResponseGrant) -> bool:
    if fact.response != grant.response:
        return False
    if fact.scope is DamageScope.ALL:
        return grant.damage_type not in fact.except_types
    return fact.damage_type == grant.damage_type


def _changed(index: AuthorityIndex, record: str) -> str:
    return " (an applied override changed it)" if record in index.overridden else ""


def _inconsistent(path: str, detail: str) -> StateFailure:
    return StateFailure(FailureCode.INCONSISTENT, path, detail)


def _recorded_fault(
    index: AuthorityIndex, state: Dnd5eCharacterState, name: str, grant: Trait
) -> _Fault | None:
    record = grant.source.record_key
    said = f"{describe(grant)} from {_where(grant.source)}"
    if not _holds(index, state, record):
        return _Fault(
            key(grant),
            _inconsistent(
                name,
                f"{describe(grant)} cites {_where(grant.source)}, which this "
                "character does not hold",
            ),
            grant,
            "a source this character holds that grants it; this sheet records none",
        )
    if _active_only(index, state, record):
        return _Fault(
            key(grant),
            _inconsistent(
                name,
                f"{said} applies only while that effect is active, and is applied "
                "in play then, not recorded as standing",
            ),
            grant,
            "none: play applies it while the effect is active",
        )
    problem = (
        _speed_problem(index, state, grant)
        if isinstance(grant, SpeedGrant)
        else _response_problem(index, state, grant)
    )
    if problem is None:
        return None
    detail, evidence = problem
    return _Fault(
        key(grant),
        _inconsistent(name, f"{said} {detail}{_changed(index, record)}"),
        grant,
        evidence,
    )


def _effective(
    state: Dnd5eCharacterState, facts: Sequence[tuple[str, object]]
) -> list[tuple[str, object]]:
    """*facts* (a record's Speed grants) as they stand for this character:
    an option it did not choose drops out, and of one mode, a grant keyed to
    an option it chose replaces the general one (a Wood Elf's "Your Speed
    increases to 35 feet" replaces the Elf's 30: C22 ``reviewed.json``)."""
    kept = [
        (c, f)
        for c, f in facts
        if isinstance(f, SpeedGrantFact) and _option(state, f.chosen) is not False
    ]
    chosen = {
        f.mode
        for _, f in kept
        if isinstance(f, SpeedGrantFact) and _option(state, f.chosen) and f.chosen
    }
    return [
        (c, f)
        for c, f in kept
        if isinstance(f, SpeedGrantFact) and (f.chosen or f.mode not in chosen)
    ]


def _cited(facts: Sequence[tuple[str, object]], component: str | None) -> list[object]:
    return [f for c, f in facts if component is None or c == component]


def _wrong_component(
    facts: Sequence[tuple[str, object]], component: str | None, what: str
) -> tuple[str, str] | None:
    """A fault when *component* is cited and types none of *facts*, which
    the record types on its other components."""
    if not facts or _cited(facts, component):
        return None
    others = ", ".join(dict.fromkeys(c for c, _ in facts))
    return (
        f"cites component {component}, which grants no {what}; this source "
        f"grants it on {others}",
        "the component of its source that grants it",
    )


def _speed_problem(
    index: AuthorityIndex, state: Dnd5eCharacterState, grant: SpeedGrant
) -> tuple[str, str] | None:
    record, component = grant.source.record_key, grant.source.component_key
    every = _facts(index, record, SpeedGrantFact)
    standing = _effective(state, every)
    usable = [
        f
        for f in _cited(standing, component)
        if isinstance(f, SpeedGrantFact) and f.mode == grant.mode
    ]
    # Fast Movement; Roving's +10 beside its relational Climb and Swim Speeds.
    if not usable and _cited(_facts(index, record, SpeedIncreaseFact), component):
        return (
            "is an increase that depends on what the character wears, "
            "applied in play, not recorded as standing",
            "none: play applies it when the character moves",
        )
    if not every:
        return _types_none(index, SpeedGrantFact, "Speed")
    wrong = _wrong_component(every, component, "Speed")
    if wrong is not None:
        return wrong
    if not usable:
        held = [
            f
            for _, f in standing
            if isinstance(f, SpeedGrantFact) and f.mode == grant.mode
        ]
        if held:
            return (
                f"is replaced for this character's choices: this source's "
                f"{grant.mode.value} Speed is {_list(_speeds(held))}",
                "the Speed its source grants for this character's choices",
            )
        return (
            f"is not a Speed this source grants this character: it grants "
            f"{_list(_speeds([f for _, f in standing]))}",
            "a Speed the source grants for this character's choices",
        )
    if any(f.equal_to_speed for f in usable if isinstance(f, SpeedGrantFact)):
        return (
            "equals the character's Speed as it stands (increases included), "
            "so it is not recorded as a number",
            "none: a move derives it from the character's Speed",
        )
    if grant.feet not in {f.feet for f in usable if isinstance(f, SpeedGrantFact)}:
        return (
            f"is not the {grant.mode.value} Speed this source grants: "
            f"{_list(_speeds(usable))}",
            "the Speed its source grants",
        )
    return None


def _response_problem(
    index: AuthorityIndex, state: Dnd5eCharacterState, grant: DamageResponseGrant
) -> tuple[str, str] | None:
    every = _facts(index, grant.source.record_key, DamageResponseGrantFact)
    wrong = _wrong_component(every, grant.source.component_key, "damage response")
    if wrong is not None:
        return wrong
    grants = [
        f
        for f in _cited(every, grant.source.component_key)
        if isinstance(f, DamageResponseGrantFact)
    ]
    if not grants:
        return _types_none(index, DamageResponseGrantFact, "damage response")
    usable = [
        f for f in grants if _covers(f, grant) and _option(state, f.chosen) is not False
    ]
    if not usable:
        return (
            "is not a damage response this source grants this character",
            "a damage response the source grants for this character's choices",
        )
    if all(f.authority is GrantAuthority.CONDITIONAL for f in usable):
        lights = sorted({i.value for f in usable for i in f.while_in})
        return (
            f"holds only while in {' or '.join(lights)}, judged in play then, "
            "not recorded as standing",
            "none: play applies it while its condition holds",
        )
    return None  # standing, or a rest selection (mutable state: not judged)


def _types_none(
    index: AuthorityIndex, kind: type[object], what: str
) -> tuple[str, str] | None:
    """A recorded entry whose held source types no *kind* grant: unjudged on
    a binding that types none at all (C21 and earlier); otherwise invented.
    C22 typed every standing Speed and Resistance a species, class feature or
    feat gives (``review-15d-m1/candidate-c22``), so a source typing none, or
    one an override stripped (``_changed`` says so), grants none."""
    if not any(
        isinstance(f.fact, kind)
        for r in index.records.values()
        for c in r.components
        for f in c.facts
    ):
        return None
    return (
        f"is not a {what} this source grants: it grants none under this binding",
        "a source this character holds that grants it; this sheet records none",
    )


def _speeds(facts: Sequence[object]) -> list[str]:
    out = []
    for f in facts:
        assert isinstance(f, SpeedGrantFact)  # noqa: S101 -- filtered by kind
        value = "equal to Speed" if f.equal_to_speed else f"{f.feet} ft."
        out.append(f"{f.mode.value} {value}")
    return out


def _list(items: list[str]) -> str:
    return ", ".join(dict.fromkeys(items)) or "none"


def _held_grants(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> Iterator[tuple[GrantSource, object]]:
    """Each standing grant fact of a held source whose option the sheet
    chose (or that has none)."""
    for record_key, record in index.records.items():
        facts = [
            (c.semantic_key, f.fact)
            for c in record.components
            for f in c.facts
            if isinstance(f.fact, SpeedGrantFact | DamageResponseGrantFact)
        ]
        if not facts or not _holds(index, state, record_key):
            continue
        standing = {id(f) for _, f in _effective(state, facts)}
        for component, fact in facts:
            if isinstance(fact, SpeedGrantFact) and id(fact) not in standing:
                continue  # an option not chosen, or replaced by a chosen one
            assert isinstance(
                fact, SpeedGrantFact | DamageResponseGrantFact
            )  # noqa: S101
            if _option(state, fact.chosen) is not True:
                continue
            if isinstance(fact, DamageResponseGrantFact) and (
                fact.authority is not GrantAuthority.STANDING
                or fact.scope is not DamageScope.SPECIFIC
            ):
                continue
            if isinstance(fact, SpeedGrantFact) and fact.equal_to_speed:
                continue
            yield GrantSource(record_key=record_key, component_key=component), fact


def _omissions(index: AuthorityIndex, state: Dnd5eCharacterState) -> list[_Fault]:
    out: list[_Fault] = []
    speeds: dict[MovementMode, list[SpeedGrant]] = defaultdict(list)
    responses = {(r.damage_type, r.response) for r in state.damage_responses or ()}
    recorded_modes = {s.mode for s in state.speeds or ()}
    for source, fact in _held_grants(index, state):
        if isinstance(fact, SpeedGrantFact):
            if fact.mode not in recorded_modes and fact.feet is not None:
                speeds[fact.mode].append(
                    SpeedGrant(mode=fact.mode, feet=fact.feet, source=source)
                )
            continue
        assert isinstance(fact, DamageResponseGrantFact)  # noqa: S101
        assert fact.damage_type is not None  # noqa: S101 -- specific scope
        if (fact.damage_type, fact.response) in responses:
            continue
        responses.add((fact.damage_type, fact.response))  # one omission each
        grant = DamageResponseGrant(
            damage_type=fact.damage_type, response=fact.response, source=source
        )
        out.append(_omitted("damage_responses", [grant]))
    for options in speeds.values():
        out.append(_omitted("speeds", options))
    return out


def _omitted(name: str, options: Sequence[Trait]) -> _Fault:
    first = options[0]
    said = " or ".join(dict.fromkeys(describe(o) for o in options))
    sources = ", ".join(dict.fromkeys(_where(o.source) for o in options))
    values = {o.model_dump_json(exclude={"source"}) for o in options}
    return _Fault(
        f"omitted:{key(first)}",
        StateFailure(
            FailureCode.MISSING_STATE,
            name,
            f"{sources} grants {said}, which is not recorded",
        ),
        adds=first if len(values) == 1 else None,
    )


#: Prefix of a repair pick naming an origin choice (:func:`choice_key`).
CHOICE_PREFIX = "origin_choice:"


@dataclass(frozen=True)
class OriginChoice:
    """An origin choice the sheet does not record on which a typed Speed or
    damage response of its species depends (Draconic Ancestry, Elven
    Lineage, Fiendish Legacy): the player picks one of *values*."""

    source: GrantSource
    vocabulary: str
    values: tuple[str, ...]


def choice_key(vocabulary: str, value: str) -> str:
    """A pick's identity on the player's surface (a repair ``choose`` key)."""
    return f"{CHOICE_PREFIX}{vocabulary}:{value}"


def _unchosen(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> dict[str, tuple[GrantSource, set[str]]]:
    """Each origin vocabulary a species grant keys on that the sheet records
    no value of: its offering component and the fields it decides."""
    out: dict[str, tuple[GrantSource, set[str]]] = {}
    if state.species is None:
        return out
    record = state.species.record_key
    for field_name, kind in (
        ("speeds", SpeedGrantFact),
        ("damage_responses", DamageResponseGrantFact),
    ):
        for _, fact in _facts(index, record, kind):
            chosen = getattr(fact, "chosen", None)
            if chosen is None or _option(state, chosen) is not None:
                continue
            vocabulary = _VOCABULARY.get(
                (chosen.choice.record_key, chosen.choice.component_key)
            )
            if vocabulary is None:
                continue  # a class-side option no sheet records yet
            source = GrantSource(
                record_key=chosen.choice.record_key,
                component_key=chosen.choice.component_key,
            )
            out.setdefault(vocabulary, (source, set()))[1].add(field_name)
    return out


def _unchosen_faults(index: AuthorityIndex, state: Dnd5eCharacterState) -> list[_Fault]:
    nouns = {"speeds": "Speed", "damage_responses": "damage resistances"}
    return [
        _Fault(
            f"unchosen:{vocabulary}:{name}",
            StateFailure(
                FailureCode.MISSING_STATE,
                name,
                f"{_where(source)} offers the {vocabulary.replace('_', ' ')} choice "
                f"that decides this character's {nouns[name]}, and the sheet "
                "records none; choose one",
            ),
        )
        for vocabulary, (source, fields) in _unchosen(index, state).items()
        for name in sorted(fields)
    ]


def origin_choices(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> tuple[OriginChoice, ...]:
    """The unmade origin choices a typed grant depends on, with every value
    the sheet's vocabulary admits."""
    return tuple(
        OriginChoice(
            source, vocabulary, tuple(m.value for m in VOCABULARIES[vocabulary])
        )
        for vocabulary, (source, _) in _unchosen(index, state).items()
    )


def chosen(
    index: AuthorityIndex, state: Dnd5eCharacterState, keys: tuple[str, ...]
) -> tuple[Dnd5eCharacterState, tuple[str, ...]]:
    """*state* with the player's origin picks (keys of :func:`origin_choices`,
    one per choice) recorded, and what changed. A recorded entry of the
    species that only the pick makes wrong (an Elf's 30 once Wood Elf is
    chosen) is removed with it, listed for the preview; the grants the pick
    now determines are added by :func:`repaired`. Anything not offered, or
    two values for one choice, is refused and nothing is done."""
    if not keys:
        return state, ()
    offered = {
        choice_key(o.vocabulary, v): (o, v)
        for o in origin_choices(index, state)
        for v in o.values
    }
    picked: dict[str, tuple[OriginChoice, str]] = {}
    for named in keys:
        if named not in offered:
            raise _refuse("a choice named is not one the sheet offers")
        offer, value = offered[named]
        if offer.vocabulary in picked:
            raise _refuse("one value is chosen for each choice")
        picked[offer.vocabulary] = (offer, value)
    before = {key(f.grant) for f in _faults(index, state) if f.grant is not None}
    records = list(state.choices or ())
    changes: list[str] = []
    for offer, value in picked.values():
        pick = VocabularyChoice(vocabulary=offer.vocabulary, value=value)
        at = next((i for i, c in enumerate(records) if c.source == offer.source), None)
        if at is None:
            component = index.component(
                offer.source.record_key, offer.source.component_key or ""
            )
            assert component is not None  # noqa: S101 -- offered from it
            records.append(
                ChoiceRecord(
                    choice_id=_where(offer.source),
                    source=offer.source,
                    schema_id=component_schema_id(component),
                    selected=(pick,),
                )
            )
        else:
            records[at] = records[at].model_copy(
                update={"selected": (*records[at].selected, pick)}
            )
        changes.append(
            f"{offer.vocabulary.replace('_', ' ')} {value.replace('_', ' ')} "
            f"chosen at {_where(offer.source)}"
        )
    state = state.model_copy(update={"choices": tuple(records)})
    species = state.species.record_key if state.species is not None else None
    stale = {
        key(f.grant): f.grant
        for f in _faults(index, state)
        if f.grant is not None
        and key(f.grant) not in before
        and f.grant.source.record_key == species
    }
    fields = {name: list(getattr(state, name) or ()) for name in FIELDS}
    for grant in stale.values():
        fields[_FIELD[type(grant)]].remove(grant)
        changes.append(
            f"{describe(grant)} from {_where(grant.source)} removed: the choice "
            "replaces it"
        )
    return state.model_copy(update={k: tuple(v) for k, v in fields.items()}), tuple(
        changes
    )


def _faults(index: AuthorityIndex, state: Dnd5eCharacterState) -> list[_Fault]:
    out: list[_Fault] = _unchosen_faults(index, state)
    for name in FIELDS:
        grants: tuple[Trait, ...] = getattr(state, name) or ()
        for grant in grants:
            fault = _recorded_fault(index, state, name, grant)
            if fault is not None:
                out.append(fault)
    by_mode: dict[MovementMode, list[SpeedGrant]] = defaultdict(list)
    for speed in state.speeds or ():
        by_mode[speed.mode].append(speed)
    for mode, speeds in by_mode.items():
        if len({(s.feet, bool(s.hover)) for s in speeds}) < 2:
            continue
        listed = ", ".join(f"{describe(s)} from {_where(s.source)}" for s in speeds)
        failure = _inconsistent(
            "speeds",
            f"the sheet records different {mode.value} Speeds ({listed}); a "
            "character has one Speed of each kind",
        )
        for s in speeds:
            out.append(
                _Fault(
                    f"conflict:{key(s)}",
                    failure,
                    s,
                    "which of them stands; remove the others",
                )
            )
    # An invocation pick its reviewed prerequisite refuses (Gift of the Depths
    # below Warlock 5): it grants nothing, and setup or a revision adding it is
    # refused; the player changes the pick.
    out += [_Fault(i, f) for i, f in prerequisite_failures(index, state)]
    return out + _omissions(index, state)


def failures(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> tuple[StateFailure, ...]:
    """Why *state*'s recorded Speeds and damage responses are not the
    standing grants it holds; empty when none is found wrong."""
    return tuple(dict.fromkeys(f.failure for f in _faults(index, state)))


def revision_failures(
    index: AuthorityIndex, stored: Dnd5eCharacterState, proposed: Dnd5eCharacterState
) -> tuple[StateFailure, ...]:
    """What replacing *stored* with *proposed* would newly make wrong, so a
    sheet stored before this check is never refused for what it was: an
    entry (or omission) already at fault stays so, whatever the reason now."""
    before = {f.identity for f in _faults(index, stored)}
    return tuple(
        dict.fromkeys(
            f.failure for f in _faults(index, proposed) if f.identity not in before
        )
    )


def findings(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> tuple[TraitFinding, ...]:
    """Each faulty recorded entry, once, for the player to keep or remove."""
    out: dict[str, TraitFinding] = {}
    for fault in _faults(index, state):
        if fault.grant is not None:
            out.setdefault(
                key(fault.grant),
                TraitFinding(fault.grant, fault.failure.detail, fault.evidence),
            )
    return tuple(out.values())


def repaired(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> tuple[Dnd5eCharacterState, tuple[str, ...]]:
    """*state* with each omitted grant its sources determine (one value)
    added, and what changed; nothing recorded is touched."""
    adds = [f.adds for f in _faults(index, state) if f.adds is not None]
    if not adds:
        return state, ()
    fields = {name: list(getattr(state, name) or ()) for name in FIELDS}
    for grant in adds:
        fields[_FIELD[type(grant)]].append(grant)
    return state.model_copy(update={k: tuple(v) for k, v in fields.items()}), tuple(
        f"{describe(g)} from {_where(g.source)} added" for g in adds
    )


def edited(
    index: AuthorityIndex, state: Dnd5eCharacterState, remove: tuple[str, ...]
) -> tuple[Dnd5eCharacterState, tuple[str, ...]]:
    """*state* with the player's named removals (keys of :func:`findings`),
    and what changed. A key that names no finding is refused, nothing done."""
    if len(set(remove)) != len(remove):
        raise _refuse("an entry is named twice")
    removable = {key(f.grant): f.grant for f in findings(index, state)}
    fields: dict[str, list[Trait]] = {}
    changes: list[str] = []
    for named in remove:
        grant = removable.get(named)
        if grant is None:
            raise _refuse("an entry named for removal is not one the player may remove")
        name = _FIELD[type(grant)]
        fields.setdefault(name, list(getattr(state, name) or ())).remove(grant)
        changes.append(f"{describe(grant)} from {_where(grant.source)} removed")
    return state.model_copy(update={k: tuple(v) for k, v in fields.items()}), tuple(
        changes
    )


def _refuse(detail: str) -> InvalidStateError:
    return InvalidStateError(
        (StateFailure(FailureCode.INCONSISTENT, "speeds/damage_responses", detail),)
    )
