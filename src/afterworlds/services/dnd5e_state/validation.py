"""Validate 2b state against its bound effective authority.

Two separate questions, both answered with typed :class:`StateFailure` values:

* :func:`validate_character` / :func:`validate_creature` — is every recorded
  identity an accepted identity of the right kind, was every recorded choice
  made under the source schema the authority still states, and does every
  value respect the bounds the **structured** authority states? Prose-bound
  limits are not invented: where a maximum is stated only in prose, nothing
  is checked against it.
* :func:`character_readiness` / :func:`creature_readiness` — is every family
  the authority makes applicable recorded? Explicit empty, zero or ``False``
  is recorded state; ``None`` is missing.

Neither certifies legality, eligibility or executable mechanics. A ready,
valid character is one whose recorded inputs are well-formed for its binding;
whether a choice was legal, and what any of it computes to, is CRD Issue 15c.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import suppress
from typing import Literal

from afterworlds.ingestion.mechanical.representation import (
    CheckAbilityOptionFact,
    CreatureTypeFact,
    RecordKind,
    Skill,
    ToolVariant,
    ToolVariantsFact,
    UnarmoredArmorClassFact,
    WeaponCategoryFact,
)
from afterworlds.models.dnd5e_state import (
    VOCABULARIES,
    BaseArmorClass,
    ChoiceRecord,
    CreatureState,
    Dnd5eCharacterState,
    GrantSource,
    OptionChoice,
    RecordChoice,
    UsageCounter,
    VocabularyChoice,
)
from afterworlds.models.dnd5e_vocabulary import ORIGIN_CHOICE_SOURCES
from afterworlds.services.dnd5e_state.authority import (
    AuthorityIndex,
    component_schema_id,
)
from afterworlds.services.dnd5e_state.errors import FailureCode, StateFailure

__all__ = [
    "ALTERNATIVE_BASES",
    "BASE_ARMOR_CLASS_CHOICES",
    "typed_base",
    "UNARMORED_DEFENSE",
    "base_armor_class_choice",
    "base_armor_class_of",
    "base_armor_class_options",
    "FAMILIAR_SOURCES",
    "KNOWN_COUNT_ENTITLEMENTS",
    "character_readiness",
    "primal_strength_options",
    "tool_variant_failure",
    "tool_variants",
    "creature_readiness",
    "validate_character",
    "validate_creature",
]

#: Progression entitlements whose quantity counts things known or prepared,
#: not uses expended. Every other entitlement with a quantity is a usage
#: counter's structured maximum (``rages``, ``focus_points``, ...).
KNOWN_COUNT_ENTITLEMENTS = frozenset(
    {"cantrips", "prepared_spells", "weapon_mastery", "eldritch_invocations"}
)

_ITEM_KINDS = frozenset({RecordKind.EQUIPMENT, RecordKind.MAGIC_ITEM})

#: Primal Knowledge's check option (CRD Issue 15d, C17).
_PRIMAL_OPTION = ("classes.barbarian.primal_knowledge", "primal_knowledge")


def primal_strength_options(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> tuple[Skill, ...]:
    """The skills whose hidden checks the player may set to Strength: the
    Primal Knowledge option's typed skills, once a class level of *state* has
    gained the feature; empty otherwise (#231 Owner ruling on hidden checks)."""
    record, component = _PRIMAL_OPTION
    if not any(
        e.entitlement_key == record and e.level <= c.level
        for c in state.classes or ()
        for e in index.progression(c.class_record_key)
    ):
        return ()
    found = index.component(record, component)
    facts = [
        f.fact
        for f in (found.facts if found else ())
        if isinstance(f.fact, CheckAbilityOptionFact)
    ]
    return tuple(facts[0].skills) if len(facts) == 1 else ()


#: Persistent Rage (Barbarian 15): its standing hidden-Initiative preference
#: (``Dnd5eCharacterState.persistent_rage_hidden_initiative``).
PERSISTENT_RAGE = "classes.barbarian.persistent_rage"


def persistent_rage_preference_offered(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> bool:
    """Whether *state* may set Persistent Rage's hidden-Initiative
    preference: a class level of it has gained the feature (#231 Owner
    decision of 12 December 2026)."""
    return any(
        e.entitlement_key == PERSISTENT_RAGE and e.level <= c.level
        for c in state.classes or ()
        for e in index.progression(c.class_record_key)
    )


def uncanny_metabolism_preference_offered(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> bool:
    """Whether *state* may set Uncanny Metabolism's hidden-Initiative
    preference: a Monk level has gained it and its regain and healing are
    typed (#231 M2; the selected C27 release types no healing: nothing
    offered)."""
    from afterworlds.pipeline.rpg import metabolism
    from afterworlds.pipeline.rpg.capability import AdjudicationRefusal

    gained = any(
        e.entitlement_key == metabolism.UNCANNY_METABOLISM and e.level <= c.level
        for c in state.classes or ()
        for e in index.progression(c.class_record_key)
    )
    try:
        return gained and metabolism.typed(index)
    except AdjudicationRefusal:
        return False


def alert_preference_offered(index: AuthorityIndex, state: Dnd5eCharacterState) -> bool:
    """Whether *state* may set Alert's hidden-Initiative preference: it holds
    the feat and both its Initiative rules are typed (#231 M2; the selected
    C27 release types neither: nothing offered)."""
    from afterworlds.pipeline.rpg import alert
    from afterworlds.pipeline.rpg.capability import AdjudicationRefusal

    try:
        return alert.holds(state) and alert.typed(index)
    except AdjudicationRefusal:
        return False


def feat_preference_offers(index: AuthorityIndex) -> tuple[str, ...]:
    """The feats whose pick at gain opens a hidden-roll preference, so the
    pick can carry it (#231 M2): each one typed in the release."""
    from afterworlds.pipeline.rpg import alert, riders
    from afterworlds.pipeline.rpg.capability import AdjudicationRefusal

    try:
        alerted = alert.typed(index)
    except AdjudicationRefusal:
        alerted = False
    offers = [
        (alert.ALERT, alerted),
        (riders.SAVAGE_ATTACKER, riders.savage_typed(index)),
    ]
    return tuple(feat for feat, typed in offers if typed)


def heroic_inspiration_preference_offered(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> bool:
    """Whether *state* may set Heroic Inspiration's hidden-roll preference:
    Resourceful or Heroic Warrior gained, with its gain and the reroll typed
    (#231). A reroll typed in a shape play cannot execute offers nothing
    here; play refuses it before any die."""
    from afterworlds.pipeline.rpg.capability import AdjudicationRefusal
    from afterworlds.pipeline.rpg.rerolls import (
        hidden_preference_offered,
        warrior_preference_offered,
    )

    species = state.species.record_key if state.species is not None else None
    # Each source on its own: one refusing does not hide the other.
    with suppress(AdjudicationRefusal):
        if hidden_preference_offered(index, species):
            return True
    try:
        return warrior_preference_offered(index, state)
    except AdjudicationRefusal:
        return False


def heroic_inspiration_award_allows_preference(index: AuthorityIndex) -> bool:
    """Whether the binding lets a character hold Heroic Inspiration's
    hidden-roll preference through the GameMaster's award (#231): the award
    typed (C25, ``play.d20_tests/gaining_heroic_inspiration``) and the reroll
    typed. Any character may be awarded it, so this admits the stored value;
    the sheet offers it only once an award is on the record
    (``rpg_sheet.heroic_preference_offered``)."""
    from afterworlds.pipeline.rpg import inspiration, rerolls
    from afterworlds.pipeline.rpg.capability import AdjudicationRefusal

    gaining = index.component(*inspiration._GAINING)
    if not inspiration._facts(gaining, inspiration._FAMILY):
        return False
    try:
        return (
            rerolls._source(
                index, rerolls._D20_TESTS_RECORD, rerolls.HEROIC, rerolls.HEROIC
            )
            is not None
        )
    except AdjudicationRefusal:
        return False


def relentless_endurance_preference_offered(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> bool:
    """Whether *state* may set Relentless Endurance's hidden-drop
    preference: an Orc, with the trait typed in a shape play executes
    (#231 Owner guidance: set at acquisition)."""
    from afterworlds.pipeline.rpg import orc
    from afterworlds.pipeline.rpg.capability import AdjudicationRefusal

    if state.species is None or state.species.record_key != "character_origins.orc":
        return False
    try:
        return orc.terms(index) is not None
    except AdjudicationRefusal:
        return False


def sneak_attack_preference_offered(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> bool:
    """Whether *state* may set Sneak Attack's hidden-hit preference: the
    feature gained, and typed in the shape play executes (#231 M2 R-SA-1:
    set at gain)."""
    from afterworlds.pipeline.rpg import martial

    return martial.sneak_attack(index, state) is not None


def savage_attacker_preference_offered(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> bool:
    """Whether *state* may set Savage Attacker's hidden-hit preference: the
    feat held, and typed in the shape play executes (#231 M2: set at gain)."""
    from afterworlds.pipeline.rpg import riders

    return riders.savage_attacker(index, state) is not None


def tactical_mind_preference_offered(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> bool:
    """Whether *state* may set Tactical Mind's hidden-fail preference: the
    feature gained and typed (#231 M2 R-TM-2: set at gain)."""
    from afterworlds.pipeline.rpg import tactical

    return tactical.preference_offered(index, state)


def heroic_warrior_preference_offered(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> bool:
    """Whether *state* may set Heroic Warrior's hidden-turn preference: the
    feature gained with its turn-start gain typed (#231)."""
    from afterworlds.pipeline.rpg.capability import AdjudicationRefusal
    from afterworlds.pipeline.rpg.rerolls import warrior_gained

    try:
        return warrior_gained(index, state)
    except AdjudicationRefusal:
        return False


#: The alternative base AC calculations a sheet records by the player's own
#: choice (CRD Issue 15d; ``playing-the-game.md`` "Only One Base AC"), each
#: the component of the class feature that types it. ``default`` is the
#: ordinary 10 + Dexterity; ``unarmored_defense`` keeps its earlier meaning,
#: the Barbarian's.
UNARMORED_DEFENSE = ("classes.barbarian.unarmored_defense", "unarmored_defense")
BaseArmorClassChoice = Literal[
    "default", "unarmored_defense", "monk_unarmored_defense", "draconic_resilience"
]
ALTERNATIVE_BASES: dict[BaseArmorClassChoice, tuple[str, str]] = {
    "unarmored_defense": UNARMORED_DEFENSE,
    "monk_unarmored_defense": ("classes.monk.unarmored_defense", "unarmored_defense"),
    "draconic_resilience": (
        "classes.sorcerer.draconic_sorcery.draconic_resilience",
        "draconic_resilience",
    ),
}
BASE_ARMOR_CLASS_CHOICES: tuple[BaseArmorClassChoice, ...] = (
    "default",
    *ALTERNATIVE_BASES,
)


def typed_base(
    index: AuthorityIndex, record: str, component: str
) -> UnarmoredArmorClassFact | None:
    """The one ``UnarmoredArmorClassFact`` *component* of *record* types, or
    ``None`` when it types none or several."""
    found = index.component(record, component)
    facts = [
        f.fact
        for f in (found.facts if found else ())
        if isinstance(f.fact, UnarmoredArmorClassFact)
    ]
    return facts[0] if len(facts) == 1 else None


def base_armor_class_options(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> tuple[BaseArmorClassChoice, ...]:
    """The base AC calculations the player may record: the ordinary one and
    each alternative a class level or subclass of *state* has gained whose
    component the bound authority types as one ``UnarmoredArmorClassFact``;
    empty when there is none. Whether it applies (armor, a Shield) is play's,
    turn by turn. Untyped (C21 and earlier for the Monk and Draconic
    Resilience), nothing is offered for it: an attack would refuse it."""
    # Imported here: the pipeline's grants read this module.
    from afterworlds.pipeline.rpg.armor_class_legality import gained

    offered = tuple(
        choice
        for choice, (record, component) in ALTERNATIVE_BASES.items()
        if gained(index, state, record)
        and typed_base(index, record, component) is not None
    )
    return ("default", *offered) if offered else ()


def base_armor_class_choice(
    state: Dnd5eCharacterState,
) -> BaseArmorClassChoice | None:
    """The recorded choice among :data:`BASE_ARMOR_CLASS_CHOICES`, or
    ``None``: none recorded, or another source (a legacy entry that names no
    component reads as its record's alternative)."""
    recorded = state.base_armor_class
    if recorded is None:
        return None
    if recorded.source is None:
        return "default"
    for choice, (record, component) in ALTERNATIVE_BASES.items():
        if recorded.source.record_key == record and (
            recorded.source.component_key in (None, component)
        ):
            return choice
    return None


def base_armor_class_of(choice: str) -> BaseArmorClass:
    """The sheet's ``base_armor_class`` for *choice*."""
    if choice == "default":
        return BaseArmorClass()
    record, component = ALTERNATIVE_BASES[choice]  # type: ignore[index]
    return BaseArmorClass(
        source=GrantSource(record_key=record, component_key=component)
    )


def _fail(code: FailureCode, path: str, detail: str) -> StateFailure:
    return StateFailure(code, path, detail)


def _identity(
    index: AuthorityIndex, key: str, kinds: frozenset[RecordKind], path: str
) -> Iterator[StateFailure]:
    kind = index.kind(key)
    if kind is None:
        yield _fail(
            FailureCode.INVALID_IDENTITY, path, f"{key!r} is not an accepted record"
        )
    elif kinds and kind not in kinds:
        allowed = sorted(k.value for k in kinds)
        yield _fail(
            FailureCode.WRONG_KIND, path, f"{key!r} is a {kind.value}, not {allowed}"
        )


#: The accepted catalogue of tools (``equipment.md`` "Tools").
TOOL_CATALOGUE = "equipment.tools"
#: The capabilities a sense grant records: the special senses the source
#: defines (``playing-the-game.md``:756 "Special Senses") and Telepathy
#: (``rules-glossary.md``:1449).
SENSE_RECORDS = frozenset(
    {
        "glossary.blindsight",
        "glossary.darkvision",
        "glossary.tremorsense",
        "glossary.truesight",
        "glossary.telepathy",
    }
)


def _is_weapon(index: AuthorityIndex, key: str) -> bool:
    """A weapon is a record the accepted authority states a weapon category for
    (schema 18, G1): every SRD weapon carries one; armor and gear do not."""
    record = index.record(key)
    return record is not None and any(
        isinstance(f.fact, WeaponCategoryFact)
        for c in record.components
        for f in c.facts
    )


def _is_tool(index: AuthorityIndex, key: str) -> bool:
    return index.is_member(TOOL_CATALOGUE, key)


def tool_variants(
    index: AuthorityIndex, record_key: str, component_key: str | None
) -> frozenset[ToolVariant]:
    """The typed kinds of a Gaming Set or Musical Instrument component, each a
    separate proficiency; empty for any other tool. Stated per activity
    option, so read across the component and its options."""
    c = None if component_key is None else index.component(record_key, component_key)
    facts = [
        *(c.facts if c else ()),
        *(f for o in (c.options if c else ()) for f in o.facts),
    ]
    return frozenset(
        v
        for f in facts
        if isinstance(f.fact, ToolVariantsFact)
        for v in f.fact.variants
    )


#: Schema 40's standing choice among a record's sibling components (Hunter's
#: Prey), read by family name (the landed ``FeatureOptionSelectionFact``'s).
FEATURE_OPTION_SELECTION = "feature_option_selection"


def feature_option_keys(
    index: AuthorityIndex, record_key: str, component_key: str | None
) -> tuple[str, ...]:
    """The option keys *component_key*'s one typed ``feature_option_selection``
    fact states, in printed order: each a sibling component of the same
    record, of which the holder keeps exactly one (schema 40, CRD Issue 15d
    #231). ``()`` (nothing admitted) when the component types none or two, or
    a key is repeated, is the component itself, or names no sibling."""
    c = None if component_key is None else index.component(record_key, component_key)
    record = index.record(record_key)
    if c is None or record is None:
        return ()
    found: list[object] = [
        f.fact
        for f in c.facts
        if str(getattr(type(f.fact), "FAMILY", "")) == FEATURE_OPTION_SELECTION
    ]
    if len(found) != 1:
        return ()
    # Read by name (the family is not in the landed union): only a sequence
    # of strings is an option list; anything else admits nothing.
    options = getattr(found[0], "options", None)
    if not isinstance(options, (tuple, list)) or not all(
        isinstance(getattr(o, "value", o), str) for o in options
    ):
        return ()
    keys = tuple(str(getattr(o, "value", o)) for o in options)
    siblings = {s.semantic_key for s in record.components} - {component_key}
    if not keys or len(set(keys)) != len(keys) or not set(keys) <= siblings:
        return ()
    return keys


def tool_variant_failure(
    index: AuthorityIndex, record_key: str, component_key: str | None, variant: object
) -> str | None:
    """Why a recorded tool kind is not one of its tool's typed variants, or
    ``None`` (no kind recorded). Checked from the raw value, so state built
    without model validation still fails closed."""
    if variant is None:
        return None
    if variant not in {
        v.value for v in tool_variants(index, record_key, component_key)
    }:
        return f"{variant!r} is not a typed kind of {record_key}/{component_key}"
    return None


def _domain(
    index: AuthorityIndex,
    key: str,
    within: Callable[[AuthorityIndex, str], bool],
    what: str,
    path: str,
) -> Iterator[StateFailure]:
    """A field's narrower identity domain than its record kind.

    The record kind says what kind of record a key is; the field may name only
    some of them (a weapon proficiency names a weapon, not armor). Domains come
    from accepted structured authority or the source's own lists; whether a
    grant was legal for the character is not 2b's.
    """
    if index.record(key) is not None and not within(index, key):
        yield _fail(FailureCode.WRONG_KIND, path, f"{key!r} is not {what}")


def _source(
    index: AuthorityIndex, source: GrantSource, path: str
) -> Iterator[StateFailure]:
    yield from _identity(index, source.record_key, frozenset(), f"{path}.source")
    if (
        source.component_key is not None
        and index.record(source.record_key) is not None
        and index.component(source.record_key, source.component_key) is None
    ):
        yield _fail(
            FailureCode.INVALID_IDENTITY,
            f"{path}.source",
            f"{source.record_key!r} has no component {source.component_key!r}",
        )


#: Origin-choice vocabularies by name, with the component that offers each.
_SCOPED_VOCABULARIES = {
    name: ORIGIN_CHOICE_SOURCES[enum]
    for name, enum in VOCABULARIES.items()
    if enum in ORIGIN_CHOICE_SOURCES
}


def _selections(
    index: AuthorityIndex,
    selected: tuple[object, ...],
    source: GrantSource,
    path: str,
) -> Iterator[StateFailure]:
    """Each selected identity exists. Whether it was a legal pick is 15c's.

    Checked from the values themselves, so state built without model
    validation (``model_copy``) still fails closed.

    An option is one of the component's own ``options``; only a component
    stating none admits instead the sibling keys of its one typed
    ``feature_option_selection`` (:func:`feature_option_keys`), and then
    exactly one is held.
    """
    component = (
        None
        if source.component_key is None
        else index.component(source.record_key, source.component_key)
    )
    structured = (
        feature_option_keys(index, source.record_key, source.component_key)
        if component is not None and not component.options
        else ()
    )
    if structured and len(selected) != 1:
        yield _fail(
            FailureCode.INCONSISTENT,
            f"{path}.selected",
            f"{source.record_key}/{source.component_key} holds exactly one of "
            f"{', '.join(structured)}, not {len(selected)}",
        )
    for i, sel in enumerate(selected):
        at = f"{path}.selected[{i}]"
        if isinstance(sel, RecordChoice):
            if index.record(sel.record_key) is None:
                yield _fail(
                    FailureCode.INVALID_IDENTITY,
                    at,
                    f"{sel.record_key!r} is not an accepted record",
                )
        elif isinstance(sel, OptionChoice):
            options = (
                {o.semantic_key for o in component.options} if component else set()
            ) | set(structured)
            if sel.option_key not in options:
                yield _fail(
                    FailureCode.INVALID_IDENTITY,
                    at,
                    f"{source.record_key}/{source.component_key} states no option "
                    f"{sel.option_key!r}",
                )
        elif isinstance(sel, VocabularyChoice):
            enum = VOCABULARIES.get(sel.vocabulary)
            if enum is None or sel.value not in {m.value for m in enum}:
                yield _fail(
                    FailureCode.INVALID_IDENTITY,
                    at,
                    f"{sel.value!r} is not a {sel.vocabulary}",
                )
            elif (scope := _SCOPED_VOCABULARIES.get(sel.vocabulary)) is not None and (
                scope != (source.record_key, source.component_key)
            ):
                yield _fail(
                    FailureCode.INVALID_IDENTITY,
                    at,
                    f"a {sel.vocabulary} is chosen under {scope[0]}/{scope[1]}, "
                    f"not {source.record_key}/{source.component_key}",
                )
        else:
            yield _fail(
                FailureCode.INVALID_IDENTITY,
                at,
                f"{sel!r} is not a typed selection (record, option or vocabulary)",
            )


def _choices(
    index: AuthorityIndex, choices: tuple[ChoiceRecord, ...]
) -> Iterator[StateFailure]:
    for choice in choices:
        path = f"choices[{choice.choice_id}]"
        if choice.source.component_key is None:
            yield _fail(
                FailureCode.INVALID_IDENTITY,
                path,
                "a choice names the component that states it",
            )
            continue
        yield from _source(index, choice.source, path)
        component = index.component(
            choice.source.record_key, choice.source.component_key
        )
        if component is not None and component_schema_id(component) != choice.schema_id:
            yield _fail(
                FailureCode.SCHEMA_CHANGED,
                path,
                f"{choice.source.record_key}/{choice.source.component_key} no "
                "longer states the schema this choice was made under",
            )
        yield from _selections(index, choice.selected, choice.source, path)
    # A standing feature option is held once: two records are ambiguous.
    held = [
        (c.source.record_key, c.source.component_key)
        for c in choices
        if feature_option_keys(index, c.source.record_key, c.source.component_key)
    ]
    for record_key, component_key in sorted({h for h in held if held.count(h) > 1}):
        yield _fail(
            FailureCode.INCONSISTENT,
            "choices",
            f"{record_key}/{component_key} is recorded more than once; its "
            "option is held once",
        )


def _unearned_options(
    index: AuthorityIndex,
    choices: tuple[ChoiceRecord, ...],
    state: Dnd5eCharacterState | None,
) -> Iterator[StateFailure]:
    """A standing feature option (:func:`feature_option_keys`) is held only
    for a feature the sheet has gained, by the predicate its offer uses
    (:func:`.martial.class_level`); *state* ``None``: a creature, which gains
    no class feature. Other choices are not judged here."""
    # Imported here: the pipeline's grants read this module.
    from afterworlds.pipeline.rpg.martial import class_level

    for c in choices:
        record, component = c.source.record_key, c.source.component_key
        if not feature_option_keys(index, record, component):
            continue
        if state is None or class_level(index, state, record) is None:
            yield _fail(
                FailureCode.INCONSISTENT,
                f"choices[{c.choice_id}]",
                f"{record}/{component} is recorded, but the sheet has not gained "
                f"{record}",
            )


def _counter_maximum(
    index: AuthorityIndex, counter: UsageCounter, class_levels: dict[str, int]
) -> Iterator[StateFailure]:
    path = f"usage_counters[{counter.counter_id}]"
    if counter.entitlement_key is None:
        return
    class_key = counter.source.record_key
    level = class_levels.get(class_key)
    if level is None:
        yield _fail(
            FailureCode.INCONSISTENT,
            path,
            f"entitlement {counter.entitlement_key!r} is sourced from "
            f"{class_key!r}, which the character has no levels in",
        )
        return
    entries = [
        e
        for e in index.progression(class_key)
        if e.entitlement_key == counter.entitlement_key
        and e.quantity is not None
        and e.level <= level
    ]
    if not entries or counter.entitlement_key in KNOWN_COUNT_ENTITLEMENTS:
        yield _fail(
            FailureCode.INVALID_IDENTITY,
            path,
            f"{class_key!r} states no usage entitlement "
            f"{counter.entitlement_key!r} at level {level}",
        )
        return
    expected = max(entries, key=lambda e: e.level).quantity
    if counter.maximum != expected:
        yield _fail(
            FailureCode.BOUND_EXCEEDED,
            path,
            f"maximum {counter.maximum} is not the stated {expected} at "
            f"{class_key} level {level}",
        )


#: The accepted record that states each hazard kind; contagions are the
#: members of the accepted Magical Contagions catalogue.
_HAZARD_RECORDS = {
    "burning": "glossary.burning",
    "dehydration": "glossary.dehydration",
    "malnutrition": "glossary.malnutrition",
    "suffocation": "glossary.suffocation",
}
CONTAGION_CATALOGUE = "gameplay_toolbox.curses_and_magical_contagions"


def _hazard(index: AuthorityIndex, hazard: object, path: str) -> Iterator[StateFailure]:
    kind = getattr(hazard, "kind", None)
    source = getattr(hazard, "source", None)
    if not isinstance(source, GrantSource) or kind is None:
        yield _fail(FailureCode.INVALID_IDENTITY, path, "not a typed hazard entry")
        return
    yield from _source(index, source, path)
    key = source.record_key
    if kind == "contagion":
        if not index.is_member(CONTAGION_CATALOGUE, key):
            yield _fail(
                FailureCode.WRONG_KIND,
                path,
                f"{key!r} is not an accepted Magical Contagion",
            )
    elif _HAZARD_RECORDS.get(kind) != key:
        yield _fail(
            FailureCode.WRONG_KIND,
            path,
            f"a {kind} hazard is stated by {_HAZARD_RECORDS.get(kind)!r}, not {key!r}",
        )


def _shared(
    index: AuthorityIndex, state: Dnd5eCharacterState | CreatureState
) -> Iterator[StateFailure]:
    yield from _choices(index, state.choices or ())
    for adj in state.ability_adjustments or ():
        yield from _source(
            index, adj.source, f"ability_adjustments[{adj.ability.value}]"
        )
    if state.hit_points is not None and state.hit_points.temporary_source:
        yield from _source(
            index, state.hit_points.temporary_source, "hit_points.temporary_source"
        )
    for cond in state.conditions or ():
        if cond.source is not None:
            yield from _source(index, cond.source, f"conditions[{cond.instance_id}]")
    for effect in state.active_effects or ():
        path = f"active_effects[{effect.instance_id}]"
        yield from _source(index, effect.source, path)
        yield from _selections(index, effect.selections or (), effect.source, path)
        if effect.form_record_key is not None:
            yield from _identity(
                index, effect.form_record_key, frozenset({RecordKind.CREATURE}), path
            )
    for counter in state.usage_counters or ():
        yield from _source(
            index, counter.source, f"usage_counters[{counter.counter_id}]"
        )
    for i, hazard in enumerate(state.hazards or ()):
        yield from _hazard(index, hazard, f"hazards[{i}]")


def validate_character(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> tuple[StateFailure, ...]:
    """Every identity, choice schema and structured bound of *state*."""
    out: list[StateFailure] = list(_shared(index, state))
    out += _unearned_options(index, state.choices or (), state)
    one = frozenset
    if state.species is not None:
        out += _identity(
            index, state.species.record_key, one({RecordKind.SPECIES}), "species"
        )
    if state.background is not None:
        out += _identity(
            index,
            state.background.record_key,
            one({RecordKind.BACKGROUND}),
            "background",
        )
    class_levels: dict[str, int] = {}
    for c in state.classes or ():
        path = f"classes[{c.class_record_key}]"
        out += _identity(index, c.class_record_key, one({RecordKind.CLASS}), path)
        class_levels[c.class_record_key] = c.level
        if c.subclass_record_key is not None:
            out += _identity(
                index, c.subclass_record_key, one({RecordKind.CLASS_FEATURE}), path
            )
            if index.record(c.subclass_record_key) is not None and not index.is_member(
                c.class_record_key, c.subclass_record_key
            ):
                out.append(
                    _fail(
                        FailureCode.INCONSISTENT,
                        path,
                        f"{c.subclass_record_key!r} is not catalogued under "
                        f"{c.class_record_key!r}",
                    )
                )
    for feat in state.feats or ():
        path = f"feats[{feat.feat_record_key}]"
        out += _identity(index, feat.feat_record_key, one({RecordKind.FEAT}), path)
        out += _source(index, feat.source, path)
    grant_lists: list[tuple[str, tuple[object, ...]]] = [
        ("skill_proficiencies", state.skill_proficiencies or ()),
        ("skill_specializations", state.skill_specializations or ()),
        ("saving_throw_proficiencies", state.saving_throw_proficiencies or ()),
        ("weapon_proficiencies", state.weapon_proficiencies or ()),
        ("armor_training", state.armor_training or ()),
        ("tool_proficiencies", state.tool_proficiencies or ()),
        ("languages", state.languages or ()),
        ("speeds", state.speeds or ()),
        ("senses", state.senses or ()),
        ("damage_responses", state.damage_responses or ()),
        ("spell_slot_pools", state.spell_slot_pools or ()),
        ("spell_access", state.spell_access or ()),
    ]
    for name, grants in grant_lists:
        for i, grant in enumerate(grants):
            out += _source(index, grant.source, f"{name}[{i}]")  # type: ignore[attr-defined]
    if state.primal_strength_skills:
        allowed = primal_strength_options(index, state)
        out += [
            _fail(
                FailureCode.INCONSISTENT,
                "primal_strength_skills",
                f"{s.value} is not a Primal Knowledge option skill this character "
                "has gained",
            )
            for s in state.primal_strength_skills
            if s not in allowed
        ]
    if state.persistent_rage_hidden_initiative is not None and not (
        persistent_rage_preference_offered(index, state)
    ):
        out.append(
            _fail(
                FailureCode.INCONSISTENT,
                "persistent_rage_hidden_initiative",
                "the character has not gained Persistent Rage",
            )
        )
    if state.uncanny_metabolism_hidden_initiative is not None and not (
        uncanny_metabolism_preference_offered(index, state)
    ):
        out.append(
            _fail(
                FailureCode.INCONSISTENT,
                "uncanny_metabolism_hidden_initiative",
                "the character has not gained Uncanny Metabolism, typed",
            )
        )
    if state.alert_hidden_initiative is not None and not (
        alert_preference_offered(index, state)
    ):
        out.append(
            _fail(
                FailureCode.INCONSISTENT,
                "alert_hidden_initiative",
                "the character does not hold Alert, typed",
            )
        )
    if state.heroic_inspiration_hidden_reroll is not None and not (
        heroic_inspiration_preference_offered(index, state)
        or heroic_inspiration_award_allows_preference(index)
    ):
        out.append(
            _fail(
                FailureCode.INCONSISTENT,
                "heroic_inspiration_hidden_reroll",
                "the character has not gained Resourceful or Heroic Warrior, "
                "and the GameMaster's award is not typed, with Heroic "
                "Inspiration's reroll typed",
            )
        )
    if state.relentless_endurance_hidden_drop is not None and not (
        relentless_endurance_preference_offered(index, state)
    ):
        out.append(
            _fail(
                FailureCode.INCONSISTENT,
                "relentless_endurance_hidden_drop",
                "the character is not an Orc with Relentless Endurance typed",
            )
        )
    if state.heroic_warrior_hidden_turn is not None and not (
        heroic_warrior_preference_offered(index, state)
    ):
        out.append(
            _fail(
                FailureCode.INCONSISTENT,
                "heroic_warrior_hidden_turn",
                "the character has not gained Heroic Warrior with its turn-start "
                "gain typed",
            )
        )
    if state.sneak_attack_hidden_hit is not None and not (
        sneak_attack_preference_offered(index, state)
    ):
        out.append(
            _fail(
                FailureCode.INCONSISTENT,
                "sneak_attack_hidden_hit",
                "the character has not gained Sneak Attack with it typed",
            )
        )
    if state.tactical_mind_hidden_fail is not None and not (
        tactical_mind_preference_offered(index, state)
    ):
        out.append(
            _fail(
                FailureCode.INCONSISTENT,
                "tactical_mind_hidden_fail",
                "the character has not gained Tactical Mind with it typed",
            )
        )
    if state.savage_attacker_hidden_hit is not None and not (
        savage_attacker_preference_offered(index, state)
    ):
        out.append(
            _fail(
                FailureCode.INCONSISTENT,
                "savage_attacker_hidden_hit",
                "the character has not gained Savage Attacker with it typed",
            )
        )
    for i, w in enumerate(state.weapon_proficiencies or ()):
        if w.weapon_record_key is not None:
            path = f"weapon_proficiencies[{i}]"
            out += _identity(
                index, w.weapon_record_key, one({RecordKind.EQUIPMENT}), path
            )
            out += _domain(index, w.weapon_record_key, _is_weapon, "a weapon", path)
    for i, t in enumerate(state.tool_proficiencies or ()):
        path = f"tool_proficiencies[{i}]"
        out += _identity(index, t.record_key, _ITEM_KINDS, path)
        out += _domain(index, t.record_key, _is_tool, "a tool", path)
        if (
            t.component_key is not None
            and index.record(t.record_key) is not None
            and index.component(t.record_key, t.component_key) is None
        ):
            out.append(
                _fail(
                    FailureCode.INVALID_IDENTITY,
                    path,
                    f"{t.record_key!r} has no component {t.component_key!r}",
                )
            )
        if failure := tool_variant_failure(
            index, t.record_key, t.component_key, t.variant
        ):
            out.append(_fail(FailureCode.INVALID_IDENTITY, path, failure))
    for i, s in enumerate(state.senses or ()):
        path = f"senses[{i}]"
        out += _identity(
            index, s.sense_record_key, one({RecordKind.GLOSSARY_RULE}), path
        )
        out += _domain(
            index, s.sense_record_key, lambda _, k: k in SENSE_RECORDS, "a sense", path
        )
    for i, a in enumerate(state.spell_access or ()):
        out += _identity(
            index, a.spell_record_key, one({RecordKind.SPELL}), f"spell_access[{i}]"
        )
    for counter in state.usage_counters or ():
        out += _counter_maximum(index, counter, class_levels)
    out += _slot_totals(index, state, class_levels)
    if state.base_armor_class is not None and state.base_armor_class.source:
        out += _source(index, state.base_armor_class.source, "base_armor_class")
    return tuple(out)


def _slot_totals(
    index: AuthorityIndex, state: Dnd5eCharacterState, class_levels: dict[str, int]
) -> Iterator[StateFailure]:
    """Single-class slot totals must equal the structured slot table.

    A multiclass caster's combined table is stated only in prose, so its
    stored totals are authoritative as recorded (ADR-0003) and not checked.
    """
    if len(class_levels) != 1:
        return
    ((class_key, level),) = class_levels.items()
    rows = [r for r in index.slot_progression(class_key) if r.character_level == level]
    if not rows:
        return
    expected = {r.slot_level: r.slots for r in rows}
    pools = [
        p for p in state.spell_slot_pools or () if p.source.record_key == class_key
    ]
    for pool in pools:
        got = {s.level: s.total for s in pool.levels}
        if got != expected:
            yield _fail(
                FailureCode.BOUND_EXCEEDED,
                f"spell_slot_pools[{pool.pool_id}]",
                f"totals {got} are not the stated {expected} at {class_key} "
                f"level {level}",
            )


def _humanoid(index: AuthorityIndex, key: str) -> bool:
    """Whether *key* states exactly one creature type, fixed Humanoid."""
    record = index.record(key)
    facts = [
        f.fact
        for c in (record.components if record is not None else ())
        for f in c.facts
        if isinstance(f.fact, CreatureTypeFact)
    ]
    return (
        len(facts) == 1
        and facts[0].type is not None
        and (facts[0].type.value == "humanoid")
    )


def species_open(index: AuthorityIndex, template: str) -> bool:
    """Whether a creature of *template* may record a species (CRD Issue 15c,
    Owner decision 2026-10-13): its source leaves the individual's species
    open, as ``monsters.md``:55 states of every Humanoid stat block. Decided
    from the template's own fixed Humanoid type; nothing else is eligible."""
    return index.kind(template) is RecordKind.CREATURE and _humanoid(index, template)


def species_options(index: AuthorityIndex) -> tuple[str, ...]:
    """The species a source-open creature may record: every accepted species
    under *index* whose own creature type is Humanoid."""
    return tuple(
        key
        for key in sorted(index.records)
        if index.kind(key) is RecordKind.SPECIES and _humanoid(index, key)
    )


def _creature_species(
    index: AuthorityIndex, state: CreatureState
) -> Iterator[StateFailure]:
    selected = state.species
    if selected is None:
        return
    if selected.template_record_key != state.template_record_key:
        yield _fail(
            FailureCode.INCONSISTENT,
            "species",
            "recorded for another template",
        )
    elif not species_open(index, state.template_record_key):
        yield _fail(
            FailureCode.INCONSISTENT,
            "species",
            f"{state.template_record_key} is not a source-open Humanoid",
        )
    elif selected.species_record_key not in species_options(index):
        yield _fail(
            FailureCode.INVALID_IDENTITY,
            "species",
            f"{selected.species_record_key!r} is not an accepted Humanoid species",
        )


def validate_creature(
    index: AuthorityIndex, state: CreatureState
) -> tuple[StateFailure, ...]:
    out = list(
        _identity(
            index,
            state.template_record_key,
            frozenset({RecordKind.CREATURE}),
            "template",
        )
    )
    out += _shared(index, state)
    out += _unearned_options(index, state.choices or (), None)
    if state.summon is not None:
        out += _source(index, state.summon.source, "summon")
    for i, speed in enumerate(state.speeds or ()):
        out += _source(index, speed.source, f"speeds[{i}]")
    out += _creature_species(index, state)
    return tuple(out)


#: Families every character records, whatever its classes.
_CHARACTER_FAMILIES = (
    "alignment",
    "species",
    "background",
    "classes",
    "level_history",
    "experience_points",
    "ability_scores",
    "ability_adjustments",
    "skill_proficiencies",
    "saving_throw_proficiencies",
    "weapon_proficiencies",
    "armor_training",
    "tool_proficiencies",
    "languages",
    "feats",
    "choices",
    "size",
    "creature_type",
    "speeds",
    "senses",
    "damage_responses",
    "condition_immunities",
    "hit_points",
    "hit_point_dice",
    "death_state",
    "hazards",
    "heroic_inspiration",
    "conditions",
    "active_effects",
    "usage_counters",
    "currency",
    "rest_anchors",
)


def character_readiness(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> tuple[StateFailure, ...]:
    """Missing applicable families. Readiness is not legality."""
    out = [
        _fail(FailureCode.MISSING_STATE, name, "not recorded")
        for name in _CHARACTER_FAMILIES
        if getattr(state, name) is None
    ]
    levels = {c.class_record_key: c.level for c in state.classes or ()}
    has_slots = any(
        r.slots > 0 and r.character_level == level
        for key, level in levels.items()
        for r in index.slot_progression(key)
    )
    if has_slots and state.spell_slot_pools is None:
        out.append(_fail(FailureCode.MISSING_STATE, "spell_slot_pools", "not recorded"))
    has_spells = has_slots or any(
        e.entitlement_key in {"cantrips", "prepared_spells"}
        and e.quantity
        and e.level <= level
        for key, level in levels.items()
        for e in index.progression(key)
    )
    if has_spells and state.spell_access is None:
        out.append(_fail(FailureCode.MISSING_STATE, "spell_access", "not recorded"))
    recorded = {
        (c.source.record_key, c.entitlement_key) for c in state.usage_counters or ()
    }
    for key, level in sorted(levels.items()):
        due = {
            e.entitlement_key
            for e in index.progression(key)
            if e.quantity
            and e.level <= level
            and e.entitlement_key not in KNOWN_COUNT_ENTITLEMENTS
        }
        for entitlement in sorted(due - {e for k, e in recorded if k == key}):
            out.append(
                _fail(
                    FailureCode.MISSING_STATE,
                    f"usage_counters[{key}:{entitlement}]",
                    "the class states this usage entitlement at its level",
                )
            )
    return tuple(out)


#: Sources that create a familiar through Find Familiar: the spell
#: (``spells.md`` "Find Familiar"), Wild Companion (``classes.md``:3511) and
#: Pact of the Chain (``classes.md``:9122). A familiar's chosen creature type
#: ("a Celestial, Fey, or Fiend ... instead of a Beast") and whether it is
#: present or dismissed to the pocket dimension are applicable state.
FAMILIAR_SOURCES = frozenset(
    {
        "spells.find_familiar",
        "classes.druid.wild_companion",
        "classes.warlock.eldritch_invocation_options.pact_of_the_chain",
    }
)


def creature_readiness(state: CreatureState) -> tuple[StateFailure, ...]:
    """Missing applicable families. Readiness is not legality."""
    required = ["hit_points", "conditions", "active_effects", "hazards"]
    if state.summon is not None and state.summon.source.record_key in FAMILIAR_SOURCES:
        required += ["creature_type", "presence"]
    return tuple(
        _fail(FailureCode.MISSING_STATE, name, "not recorded")
        for name in required
        if getattr(state, name) is None
    )
