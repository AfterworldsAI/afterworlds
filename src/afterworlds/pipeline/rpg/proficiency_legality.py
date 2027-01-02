"""Proficiency and training legality -- CRD Issue 15d, acceptance criterion 2.

CRD Issue 2b checks that a recorded grant's source exists; ``grants`` checks
a grant an operation consumes against what its source entitles. Neither
notices a grant that is missing. This module reconciles a character's whole
cohort of proficiencies (skills, saving throws, tools) and weapon and armor
training against the typed grants of the sources it holds, under its bound
(effective) package:

* its **initial class**: the ``level_1_character`` traits only (saving
  throws, weapons, armor, tools, and its skill and tool choices);
* each **later class**: only its ``as_a_multiclass_character`` traits
  (``character-creation.md`` "Multiclassing" > "Proficiencies": "you gain
  only some of the new class's starting proficiencies");
* its **background** and **species**, the **feats** it selected (once per
  selection), and the **class features** it has gained (a feature's
  ``gain_levels`` reached, or its subclass ``eligibility`` met).

Three findings, and one note:

* *invented* -- a recorded grant its cited source does not entitle (or a
  choice taken more often than its count), read through ``grants``;
* *missing* -- a fixed grant a held source states that is not recorded with
  that source (a value granted by two sources is recorded once per source:
  an overlap of fixed grants is valid and keeps both provenances);
* *unchosen* -- a held choice with fewer picks than its count;
* *overlaps* -- a pick that names a value a different source already gives.
  Legal under Owner Decision A (relayed by the 9 December 2026 assignment; see
  ``docs/architecture/issue-15d-srd-playability.md``, "Overlapping
  proficiencies"): the choice is spent, both grants stay recorded with their
  sources, and the bonus applies once (play readers answer a boolean or a
  multiplier, never a count). Not a failure: :func:`overlap_notes` words it
  for the player to keep or choose again before confirming at setup, and
  :func:`overlap` for a sheet repair's pick. A repeatable
  feat (Skilled, ``feats.md:51-57``) chosen twice is two acquisitions, each
  with its own picks: the same skill in each is such an overlap, a repeat
  within one is refused. A pick's acquisition is the feat selection whose
  ``choice_ids`` cite its choice; picks citing none are judged only on
  whether some division among the selections is possible.

Primal Knowledge ("another skill ... from the skill list available to
Barbarians at level 1", ``classes.md:282``) is the exception to the
overlaps (Owner Decision B, relayed by the 9 December 2026 assignment): its
pick must be a skill the character was not already proficient in, from any
source, when it gained the feature. A pick a source gained earlier already
gives is refused (that grant stands); a source gained later is an ordinary
overlap and never makes it wrong. When is read only from what the sheet
records (``level_history``, the feature's progression level, the feat
selection a pick cites); where that does not place the other source, the
evidence is asked for and the pick is neither refused nor passed.

The weapons a qualified category names ("Martial weapons that have the Light
property") are recorded one grant per weapon, since the sheet records a
category or one weapon; they are read from the bound weapons' own category
and property facts. A chosen class option's grant (Divine Order's Protector,
Primal Order's Warden) is a choice the sheet records only through its
grants, so its absence is not judged here (``grants.chosen_option`` judges a
recorded one). An Expertise choice (``ExpertiseChoiceFact``, once per gain)
is a held choice: its picks are counted and an unmade one is *unchosen*; each
recorded Expertise grant is validated as ``grants.skill_proficiency`` does.

A class feature's languages (``LanguageGrantFact``: Thieves' Cant, Deft
Explorer; CRD Issue 15d M2) are judged the same way: its ``known`` languages
are fixed grants, its ``choose`` count a held choice whose picks come from its
language tables. Unlike a proficiency, a chosen language must be one the
character does not already know (the fact's own reading): a pick repeating a
language recorded from any source, or the fact's own ``known``, is refused
and never offered. Only a language sourced to such a component is judged; the
base languages (Common and two Standard, ``character-creation.md``:202) and
any other source's are untyped in the package, so they count only as known.

A historic binding that types no level-1 grant is not judged. A binding that
types some but lacks a family (absent, or suppressed by an override) is
judged, and each field that family decides is refused by name
(:func:`unjudged`). Play reads proficiency through this module's readers,
which refuse before any die a "not proficient" answer that an unrecorded
fixed grant or an unjudgeable field would make wrong; the sheet's repair
(:func:`repaired`) adds an omitted fixed grant.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field

from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    ArmorTrainingGrantFact,
    ExpertiseChoiceFact,
    GrantContext,
    LanguageGrantFact,
    MulticlassProficiencyGrantFact,
    MulticlassSkillProficiencyChoiceFact,
    QualifiedWeaponCategory,
    RecordKind,
    SavingThrowProficiencyGrantFact,
    Skill,
    SkillProficiencyChoiceFact,
    SkillProficiencyGrantFact,
    ToolEntryFact,
    ToolProficiencyChoiceFact,
    ToolProficiencyGrantFact,
    ToolVariant,
    WeaponCategory,
    WeaponCategoryFact,
    WeaponProficiencyGrantFact,
    WeaponProperty,
    WeaponPropertyFact,
)
from afterworlds.models.dnd5e_state import (
    ArmorTrainingGrant,
    ChoiceRecord,
    Dnd5eCharacterState,
    GrantSource,
    LanguageGrant,
    SavingThrowGrant,
    SkillGrant,
    SkillSpecialization,
    ToolGrant,
    VocabularyChoice,
    WeaponProficiencyGrant,
)
from afterworlds.models.dnd5e_vocabulary import ArmorCategory, Language
from afterworlds.pipeline.rpg import grants
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.errors import (
    FailureCode,
    InvalidStateError,
    StateFailure,
)
from afterworlds.services.dnd5e_state.validation import tool_variants

__all__ = [
    "GRANT_FIELDS",
    "PRIMAL_KNOWLEDGE",
    "Exchange",
    "Finding",
    "Grant",
    "GrantReport",
    "OpenChoice",
    "Option",
    "armor_training",
    "describe_specialization",
    "edited",
    "entry_grants",
    "exchange_refusal",
    "exchanged",
    "findings",
    "grant_failures",
    "grant_key",
    "open_choices",
    "overlap",
    "overlap_notes",
    "primal_exchanges",
    "primal_fallback",
    "primal_unplaced",
    "repaired",
    "report",
    "revision_failures",
    "save_proficiency",
    "skill_proficiency",
    "specialized",
    "stated",
    "tool_proficiency",
    "unjudged",
    "unplaced_refusal",
    "weapon_proficiency",
    "where",
]

Grant = (
    SkillGrant
    | SavingThrowGrant
    | WeaponProficiencyGrant
    | ArmorTrainingGrant
    | ToolGrant
    | LanguageGrant
)

#: The sheet fields this module judges, with the grant type each holds.
GRANT_FIELDS: dict[str, type[Grant]] = {
    "skill_proficiencies": SkillGrant,
    "saving_throw_proficiencies": SavingThrowGrant,
    "weapon_proficiencies": WeaponProficiencyGrant,
    "armor_training": ArmorTrainingGrant,
    "tool_proficiencies": ToolGrant,
    "languages": LanguageGrant,
}
_FIELD = {kind: name for name, kind in GRANT_FIELDS.items()}

#: The kind of a class feature's language choice (``LanguageGrantFact``).
LANGUAGE = "language"
#: The accepted C31 language tables (``character-creation.md``:206, :261).
#: Together they list exactly the ``Language`` vocabulary
#: (``tests/models/test_dnd5e_vocabulary.py``). Every C31 fact cites both, so
#: no per-table split is kept: a fact citing any other set fails closed.
_TABLES = "character_creation.create_your_character"
LANGUAGE_TABLES: frozenset[tuple[str, str]] = frozenset(
    {(_TABLES, "standard_languages"), (_TABLES, "rare_languages")}
)


#: Where an unmade language choice's failure lists its legal languages.
_LEGAL = "; legal: "

#: "Every player character knows Common" (``character-creation.md``:204):
#: known whether or not the sheet records it, so never a class pick.
_ALWAYS_KNOWN = frozenset({Language.COMMON})


def language_named(printed: str) -> Language | None:
    """The ``Language`` a table prints as *printed* ("Thieves' Cant")."""
    key = printed.strip().lower().replace("'", "").replace(" ", "_")
    return next((m for m in Language if m.value == key), None)


def _language_fact(
    index: AuthorityIndex, source: GrantSource
) -> LanguageGrantFact | None:
    """The ``LanguageGrantFact`` of *source*'s component, if it types one."""
    record = index.record(source.record_key)
    return next(
        (
            f.fact
            for c in (record.components if record is not None else ())
            if c.semantic_key == source.component_key
            for f in c.facts
            if isinstance(f.fact, LanguageGrantFact)
        ),
        None,
    )


def _language_terms(
    index: AuthorityIndex,
    fact: LanguageGrantFact,
) -> tuple[frozenset[Language], frozenset[Language]] | None:
    """*fact*'s known languages and the languages its tables list; ``None``
    (fail closed: nothing is offered and the sheet is told why) when a known
    name is unreadable, the fact cites other than both accepted tables, or a
    table is missing from or changed by an override in this binding."""
    known = [language_named(k) for k in fact.known]
    cited = {(r.record_key, r.component_key) for r in fact.from_tables}
    if (
        None in known
        or cited != LANGUAGE_TABLES
        or _TABLES in index.overridden
        or any(index.component(r, c) is None for r, c in cited)
    ):
        return None
    return frozenset(k for k in known if k is not None), frozenset(Language)


#: (record, component, kind): one choice's picks, as ``grants`` keys them.
_ChoiceKey = tuple[str, str | None, str]

#: The kind of a skill Expertise choice (Rogue 1, Bard 2, Ranger 2, Wizard 2's
#: Scholar): its picks are ``SkillGrant``s with ``expertise`` set, whose
#: count and eligibility ``grants.skill_proficiency`` judges.
EXPERTISE = "expertise"


@dataclass(frozen=True)
class GrantReport:
    #: Each recorded grant its source does not entitle, with why.
    invented: tuple[tuple[Grant | None, StateFailure], ...]
    #: Fixed grants of held sources not recorded with that source.
    missing: tuple[Grant, ...]
    unchosen: tuple[StateFailure, ...]
    #: (pick, other): a choice naming a value *other*'s source already gives.
    #: Legal (Owner Decision A); never a failure.
    overlaps: tuple[tuple[Grant, Grant], ...]
    #: Each held choice's picks recorded, and the picks it needs.
    picks: dict[_ChoiceKey, list[Grant]] = field(default_factory=dict)
    needed: dict[_ChoiceKey, int] = field(default_factory=dict)
    #: Primal Knowledge picks another source also gives, when the sheet does
    #: not record which came first: evidence asked, neither refused nor passed.
    undated: tuple[tuple[Grant | None, StateFailure], ...] = ()

    def failures(self) -> tuple[StateFailure, ...]:
        return (
            *(f for _, f in self.invented),
            *(f for _, f in self.undated),
            *(
                StateFailure(
                    FailureCode.MISSING_STATE,
                    _FIELD[type(g)],
                    f"{where(g.source)} grants {describe(g)}, which is not recorded",
                )
                for g in self.missing
            ),
            *self.unchosen,
        )


def where(source: GrantSource, *, choice: bool = True) -> str:
    """*source* as the player reads it, with the choice it cites (two
    selections of one feat differ only there)."""
    path = f"{source.record_key}/{source.component_key or '-'}"
    return (
        f"{path} (choice {source.choice_id})" if choice and source.choice_id else path
    )


def describe(grant: Grant) -> str:
    """*grant*'s value, for a player-facing sentence."""
    if isinstance(grant, SkillGrant):
        return (
            f"{grant.skill.value} {'Expertise' if grant.expertise else 'proficiency'}"
        )
    if isinstance(grant, SavingThrowGrant):
        return f"{grant.ability.value} saving throw proficiency"
    if isinstance(grant, WeaponProficiencyGrant):
        if grant.weapon_record_key is not None:
            return f"proficiency with {grant.weapon_record_key}"
        return f"proficiency with {grant.category} weapons"
    if isinstance(grant, ArmorTrainingGrant):
        return f"{grant.category.value} training"
    if isinstance(grant, LanguageGrant):
        return f"the {language_label(grant.language)} language"
    kind = f" ({grant.variant.value})" if grant.variant else ""
    return f"{grant.component_key or grant.record_key}{kind} proficiency"


def _value(grant: Grant) -> tuple[object, ...]:
    if isinstance(grant, SkillGrant):
        return ("skill", grant.skill, grant.expertise)
    if isinstance(grant, SavingThrowGrant):
        return ("save", grant.ability)
    if isinstance(grant, WeaponProficiencyGrant):
        return ("weapon", grant.category, grant.weapon_record_key)
    if isinstance(grant, ArmorTrainingGrant):
        return ("armor", grant.category)
    if isinstance(grant, LanguageGrant):
        return (LANGUAGE, grant.language)
    return ("tool", grant.record_key, grant.component_key, grant.variant)


def language_label(language: Language) -> str:
    """*language* as its table prints it."""
    if language is Language.THIEVES_CANT:
        return "Thieves' Cant"
    return _title(language.value)


def _key(grant: Grant) -> tuple[object, ...]:
    return (*_value(grant), grant.source.record_key, grant.source.component_key)


def _recorded(state: Dnd5eCharacterState) -> list[Grant]:
    return [g for name in GRANT_FIELDS for g in getattr(state, name) or ()]


# ---------------------------------------------------------------------------
# What the held sources state
# ---------------------------------------------------------------------------


#: The level-1 grant families every class of a grant-typing package states
#: (C16 types all four for all twelve classes, empty where a class has none),
#: with the fields each judges. Tool grants are not universal, so a class
#: without one is not incomplete.
_LEVEL_1: dict[type, tuple[str, tuple[str, ...]]] = {
    SavingThrowProficiencyGrantFact: (
        "level-1 saving throw grant",
        ("saving_throw_proficiencies",),
    ),
    ArmorTrainingGrantFact: ("level-1 armor training grant", ("armor_training",)),
    WeaponProficiencyGrantFact: (
        "level-1 weapon proficiency grant",
        ("weapon_proficiencies",),
    ),
    SkillProficiencyChoiceFact: ("level-1 skill choice", ("skill_proficiencies",)),
}
#: A later class's multiclass grants (``entry_grants`` requires both).
_ENTRY: dict[type, tuple[str, tuple[str, ...]]] = {
    MulticlassProficiencyGrantFact: (
        "multiclass proficiency grant",
        (
            "saving_throw_proficiencies",
            "armor_training",
            "weapon_proficiencies",
            "tool_proficiencies",
        ),
    ),
    MulticlassSkillProficiencyChoiceFact: (
        "multiclass skill choice",
        ("skill_proficiencies",),
    ),
}


def _initial(state: Dnd5eCharacterState) -> str:
    assert state.classes
    return (state.level_history or (state.classes[0].class_record_key,))[0]


def _typed(
    index: AuthorityIndex,
    record_key: str,
    families: dict[type, tuple[str, tuple[str, ...]]],
    context: GrantContext | None = None,
) -> set[type]:
    """Which of *families* *record_key* types (in *context*, when given)."""
    record = index.record(record_key)
    return {
        type(f.fact)
        for c in (record.components if record is not None else ())
        for f in c.facts
        if type(f.fact) in families
        and (context is None or fact_context(f.fact) is context)
    }


def stated(index: AuthorityIndex, state: Dnd5eCharacterState) -> bool:
    """Whether the bound package types the initial class's level-1 grants at
    all, so the cohort can be judged. A historic binding that types none of
    them is not judged (as ``sheet_legality`` leaves a maximum unjudged
    without its rule). One that types only some, or whose record an applied
    override touched, is judged: each family it lacks is refused by name
    (:func:`unjudged`), never taken as permission."""
    if not state.classes:
        return False
    initial = _initial(state)
    if _typed(index, initial, _LEVEL_1, GrantContext.LEVEL_1_CHARACTER):
        return True
    # An override marks a touched record, not a grant-typing package: only a
    # package that types level-1 grants elsewhere is judged for it.
    return initial in index.overridden and any(
        _typed(index, key, _LEVEL_1, GrantContext.LEVEL_1_CHARACTER)
        for key in index.records
        if key != initial
    )


def unjudged(index: AuthorityIndex, state: Dnd5eCharacterState) -> dict[str, str]:
    """Each grant field a held class's typed authority leaves unjudgeable
    under a binding that is judged (:func:`stated`): field -> why. A family
    that is absent, suppressed or overridden cannot say which grants the
    class gives, so neither an omission nor a "not proficient" stands."""
    if not stated(index, state):
        return {}
    assert state.classes
    initial = _initial(state)
    held: list[
        tuple[str, dict[type, tuple[str, tuple[str, ...]]], GrantContext | None]
    ] = [(initial, _LEVEL_1, GrantContext.LEVEL_1_CHARACTER)]
    held += [
        (f"{c.class_record_key}.as_a_multiclass_character", _ENTRY, None)
        for c in state.classes
        if c.class_record_key != initial
    ]
    out: dict[str, str] = {}
    for record_key, families, context in held:
        typed = _typed(index, record_key, families, context)
        changed = (
            " (an applied override changed it)"
            if record_key in index.overridden
            else ""
        )
        for family, (noun, fields) in families.items():
            if family in typed:
                continue
            for name in fields:
                out.setdefault(
                    name,
                    f"{record_key} states no typed {noun} under this binding"
                    f"{changed}, so the character's "
                    f"{name.replace('_', ' ')} cannot be judged against it",
                )
    return out


def _held_facts(
    index: AuthorityIndex, state: Dnd5eCharacterState, classes: grants._Classes
) -> Iterator[tuple[GrantSource, object, int]]:
    """Each typed grant fact a held source states: (source, fact, times)."""

    def facts(record_key: str) -> Iterator[tuple[GrantSource, object]]:
        record = index.record(record_key)
        for c in record.components if record is not None else ():
            source = GrantSource(record_key=record_key, component_key=c.semantic_key)
            for f in c.facts:
                yield source, f.fact

    for source, fact in facts(classes.initial):
        if getattr(fact, "context", None) is GrantContext.LEVEL_1_CHARACTER:
            yield source, fact, 1
    for key in classes.levels:
        if key == classes.initial:
            continue
        for source, fact in facts(f"{key}.as_a_multiclass_character"):
            if isinstance(
                fact,
                (MulticlassProficiencyGrantFact, MulticlassSkillProficiencyChoiceFact),
            ):
                yield source, fact, 1
    origin_facts = (
        SkillProficiencyGrantFact,
        SkillProficiencyChoiceFact,
        ToolProficiencyGrantFact,
        ToolProficiencyChoiceFact,
    )
    for origin in (state.species, state.background):
        if origin is None:
            continue
        for source, fact in facts(origin.record_key):
            if isinstance(fact, origin_facts) and fact_context(fact) is None:
                yield source, fact, 1
    selections: dict[str, int] = defaultdict(int)
    for feat in state.feats or ():
        selections[feat.feat_record_key] += 1
    for feat_key, times in selections.items():
        for source, fact in facts(feat_key):
            if isinstance(fact, origin_facts):
                yield source, fact, times
    owners = tuple(classes.levels)
    for key in index.records:
        if key.endswith(".as_a_multiclass_character") or not key.startswith(
            tuple(f"{k}." for k in owners)
        ):
            continue
        for source, fact in facts(key):
            if isinstance(fact, ExpertiseChoiceFact):
                # Expertise is chosen anew at each gain (Rogue 1 and 6).
                gains = grants._gains(index, classes, fact.gain_levels.entitlement_key)
                if gains:
                    yield source, fact, gains
                continue
            if isinstance(fact, LanguageGrantFact):
                # Gained once, with its feature (Rogue 1, Ranger 2).
                if grants._gains(index, classes, key):
                    yield source, fact, 1
                continue
            if not isinstance(
                fact, (SavingThrowProficiencyGrantFact, SkillProficiencyChoiceFact)
            ):
                continue
            gain = fact.gain_levels
            eligible = isinstance(fact, SkillProficiencyChoiceFact) and (
                (e := fact.eligibility) is not None
                and classes.subclasses.get(e.subclass_key) == e.class_key
                and classes.levels.get(e.class_key, 0) >= e.minimum_class_level
            )
            if eligible or (
                gain is not None and grants._gains(index, classes, gain.entitlement_key)
            ):
                yield source, fact, 1


def fact_context(fact: object) -> GrantContext | None:
    return getattr(fact, "context", None)


def _armor(
    source: GrantSource, armor: tuple[object, ...], shields: bool
) -> list[Grant]:
    out: list[Grant] = [
        ArmorTrainingGrant(
            category=ArmorCategory(str(getattr(a, "value", a))), source=source
        )
        for a in armor
    ]
    if shields:
        out.append(ArmorTrainingGrant(category=ArmorCategory.SHIELD, source=source))
    return out


def _qualifying(index: AuthorityIndex, q: QualifiedWeaponCategory) -> list[str]:
    """The bound weapons of *q*'s category with any of its properties."""
    out = []
    for key, record in sorted(index.records.items()):
        facts = [f.fact for c in record.components for f in c.facts]
        categories = [f.category for f in facts if isinstance(f, WeaponCategoryFact)]
        properties = {
            f.weapon_property for f in facts if isinstance(f, WeaponPropertyFact)
        }
        if categories == [q.category] and properties & set(q.with_any_property):
            out.append(key)
    return out


def _fixed(index: AuthorityIndex, source: GrantSource, fact: object) -> list[Grant]:
    """The fixed grants *fact* states, as the sheet records them."""
    if isinstance(fact, SavingThrowProficiencyGrantFact):
        return [SavingThrowGrant(ability=a, source=source) for a in fact.abilities]
    if isinstance(fact, SkillProficiencyGrantFact):
        return [
            SkillGrant(skill=s, expertise=False, source=source) for s in fact.skills
        ]
    if isinstance(fact, ToolProficiencyGrantFact):
        return [
            ToolGrant(
                record_key=t.record_key,
                component_key=t.component_key,
                expertise=False,
                source=source,
            )
            for t in fact.tools
        ]
    if isinstance(fact, ArmorTrainingGrantFact):
        return _armor(source, fact.armor, fact.shields)
    if isinstance(fact, LanguageGrantFact):
        terms = _language_terms(index, fact)
        return [
            LanguageGrant(language=k, source=source)
            for k in sorted(terms[0] if terms else ())
        ]
    if isinstance(fact, WeaponProficiencyGrantFact):
        return [
            *(
                WeaponProficiencyGrant(category=c, source=source)
                for c in fact.categories
            ),
            *(
                WeaponProficiencyGrant(weapon_record_key=w, source=source)
                for q in fact.qualified
                for w in _qualifying(index, q)
            ),
        ]
    if isinstance(fact, MulticlassProficiencyGrantFact):
        return [
            *(SavingThrowGrant(ability=a, source=source) for a in fact.saving_throws),
            *(
                WeaponProficiencyGrant(category=c, source=source)
                for c in fact.weapons.categories
            ),
            *_armor(source, fact.armor_training.armor, fact.armor_training.shields),
            *(
                ToolGrant(
                    record_key=t.record_key,
                    component_key=t.component_key,
                    expertise=False,
                    source=source,
                )
                for t in fact.tool_grant
            ),
        ]
    return []


def _choices(
    source: GrantSource, fact: object, times: int
) -> list[tuple[_ChoiceKey, int]]:
    """The choices *fact* states, keyed as ``grants`` keys their picks, with
    the number of picks each needs."""
    where = (source.record_key, source.component_key)
    if isinstance(fact, SkillProficiencyChoiceFact):
        return [((*where, "skill"), fact.count * times)]
    if isinstance(fact, ToolProficiencyChoiceFact):
        return [((*where, "tool"), fact.count * times)]
    if isinstance(fact, MulticlassSkillProficiencyChoiceFact) and fact.count:
        return [((*where, "multiclass"), fact.count)]
    if isinstance(fact, MulticlassProficiencyGrantFact) and fact.tool_choice:
        return [((*where, "multiclass-tool"), fact.tool_choice.count)]
    if isinstance(fact, ExpertiseChoiceFact):
        return [((*where, EXPERTISE), fact.count_per_gain * times)]
    if isinstance(fact, LanguageGrantFact) and fact.choose:
        return [((*where, LANGUAGE), fact.choose * times)]
    return []


# ---------------------------------------------------------------------------
# What is recorded
# ---------------------------------------------------------------------------


def _single(state: Dnd5eCharacterState, grant: Grant) -> Dnd5eCharacterState:
    return state.model_copy(update={_FIELD[type(grant)]: (grant,)})


def _weapon_facts(index: AuthorityIndex, key: str) -> tuple[object, frozenset[object]]:
    record = index.record(key)
    facts = [f.fact for c in (record.components if record else ()) for f in c.facts]
    categories = [f.category for f in facts if isinstance(f, WeaponCategoryFact)]
    return (
        categories[0] if len(categories) == 1 else None,
        frozenset(
            f.weapon_property for f in facts if isinstance(f, WeaponPropertyFact)
        ),
    )


def _check(index: AuthorityIndex, state: Dnd5eCharacterState, grant: Grant) -> None:
    """Refuse unless *grant*'s source entitles it (counts aside)."""
    one = _single(state, grant)
    if isinstance(grant, SavingThrowGrant):
        grants.save_proficiency(index, one, grant.ability)
    elif isinstance(grant, ArmorTrainingGrant):
        grants.armor_training(index, one, grant.category)
    elif isinstance(grant, WeaponProficiencyGrant):
        if grant.weapon_record_key is None:
            grants.weapon_proficiency(index, one, "-", grant.category, frozenset())
        else:
            category, properties = _weapon_facts(index, grant.weapon_record_key)
            grants.weapon_proficiency(
                index,
                one,
                grant.weapon_record_key,
                category,  # type: ignore[arg-type]
                properties,  # type: ignore[arg-type]
            )


def _failure(grant: Grant | None, refusal: AdjudicationRefusal) -> StateFailure:
    code = {
        RefusalKind.MISSING_STATE: FailureCode.MISSING_STATE,
        RefusalKind.MISSING_AUTHORITY: FailureCode.MISSING_AUTHORITY,
        RefusalKind.UNSUPPORTED_CAPABILITY: FailureCode.MISSING_AUTHORITY,
    }.get(refusal.kind, FailureCode.INCONSISTENT)
    path = "classes" if grant is None else _FIELD[type(grant)]
    return StateFailure(code, path, refusal.detail)


def _class_cited(
    index: AuthorityIndex,
    recorded: list[Grant],
    levels: dict[str, int],
    gained: dict[tuple[str, str | None], LanguageGrantFact],
) -> tuple[dict[int, GrantSource], list[tuple[Grant | None, StateFailure]]]:
    """Languages cited to a class record itself (a sheet recorded before its
    features were typed), where that class types a ``LanguageGrantFact``: on
    a single-class character with exactly one such feature gained, each is
    judged as that feature's (by ``id``), so it fills the feature's known
    language or choice and nothing is added beside it; anything else is
    refused by name, changing nothing. A class typing no language fact (a
    Druid's Druidic) is left unjudged."""
    attributed: dict[int, GrantSource] = {}
    refused: list[tuple[Grant | None, StateFailure]] = []
    for grant in recorded:
        if not isinstance(grant, LanguageGrant) or grant.source.component_key:
            continue
        cls = grant.source.record_key
        if index.kind(cls) is not RecordKind.CLASS:
            continue
        features = [
            GrantSource(record_key=key, component_key=c.semantic_key)
            for key, record in index.records.items()
            if key.startswith(f"{cls}.")
            for c in record.components
            if any(isinstance(f.fact, LanguageGrantFact) for f in c.facts)
        ]
        if not features:
            continue
        mine = [s for s in features if (s.record_key, s.component_key) in gained]
        if cls not in levels:
            why = "a class this character does not have"
        elif len(levels) > 1:
            why = (
                "the class itself on a multiclass character, so which feature "
                "gave it cannot be told; cite the feature"
            )
        elif not mine:
            why = "the class itself, which grants no language at this level"
        elif len(mine) > 1:
            why = (
                "the class itself, whose features grant more than one "
                "language choice; cite the feature"
            )
        else:
            attributed[id(grant)] = mine[0]
            continue
        refused.append(
            (
                grant,
                StateFailure(
                    FailureCode.INCONSISTENT,
                    "languages",
                    f"{describe(grant)} is recorded from {where(grant.source)}, {why}",
                ),
            )
        )
    return attributed, refused


def report(index: AuthorityIndex, state: Dnd5eCharacterState) -> GrantReport:
    """*state*'s proficiency and training cohort against its held sources."""
    try:
        classes = grants._classes(state)
    except AdjudicationRefusal as refusal:
        return GrantReport(((None, _failure(None, refusal)),), (), (), ())
    invented: list[tuple[Grant | None, StateFailure]] = []
    picks: dict[_ChoiceKey, list[Grant]] = defaultdict(list)
    allowances: dict[_ChoiceKey, int] = {}
    recorded = _recorded(state)
    expert: list[SkillGrant] = []
    held_facts = list(_held_facts(index, state, classes))
    gained = {
        (s.record_key, s.component_key): f
        for s, f, _ in held_facts
        if isinstance(f, LanguageGrantFact)
    }
    invented += [
        (
            None,
            StateFailure(
                FailureCode.MISSING_AUTHORITY,
                "languages",
                f"{where(GrantSource(record_key=k[0], component_key=k[1]))} names a "
                "language this vocabulary does not list, or language tables "
                "this Rules Package does not hold unchanged, so its languages "
                "cannot be judged",
            ),
        )
        for k, f in gained.items()
        if _language_terms(index, f) is None
    ]
    attributed, refused_cited = _class_cited(index, recorded, classes.levels, gained)
    invented += refused_cited
    for grant in recorded:
        if isinstance(grant, LanguageGrant):
            source = attributed.get(id(grant), grant.source)
            tongue = _language_fact(index, source)
            terms = None if tongue is None else _language_terms(index, tongue)
            if tongue is None or terms is None:
                continue  # a base language, or one no typed fact can judge
            where_ = (source.record_key, source.component_key)
            if where_ not in gained:
                invented.append(
                    (
                        grant,
                        StateFailure(
                            FailureCode.INCONSISTENT,
                            "languages",
                            f"{describe(grant)} is recorded from "
                            f"{where(grant.source)}, a feature this character has "
                            "not gained",
                        ),
                    )
                )
            elif grant.language not in terms[1]:
                invented.append(
                    (
                        grant,
                        StateFailure(
                            FailureCode.INCONSISTENT,
                            "languages",
                            f"{where(grant.source)} chooses from its language "
                            f"tables, which do not list {describe(grant)}",
                        ),
                    )
                )
            elif grant.language not in terms[0]:
                key = (*where_, LANGUAGE)
                picks[key].append(grant)
                allowances[key] = tongue.choose
            continue
        if isinstance(grant, SkillGrant) and grant.expertise:
            expert.append(grant)
            # Counted toward its choice; its count and eligibility are judged
            # below by ``grants.skill_proficiency``, so no allowance here.
            picks[
                (grant.source.record_key, grant.source.component_key, EXPERTISE)
            ].append(grant)
            continue
        try:
            if isinstance(grant, ToolGrant) and grant.expertise:
                raise AdjudicationRefusal(
                    RefusalKind.UNSUPPORTED_CAPABILITY,
                    f"tool Expertise ({where(grant.source)}) has no typed source "
                    "authority",
                )
            if isinstance(grant, (SkillGrant, ToolGrant)):
                pick = (
                    grants._skill_grant_count(index, state, classes, grant)
                    if isinstance(grant, SkillGrant)
                    else grants._tool_grant_count(index, state, classes, grant)
                )
                if pick is not None:
                    picks[pick[0]].append(grant)
                    allowances[pick[0]] = pick[1]
            else:
                _check(index, state, grant)
        except AdjudicationRefusal as refusal:
            invented.append((grant, _failure(grant, refusal)))
    keys = {_key(g) for g in recorded} | {
        (*_value(g), s.record_key, s.component_key)
        for g in recorded
        if (s := attributed.get(id(g))) is not None
    }
    missing: list[Grant] = []
    for source, fact, _ in held_facts:
        for grant in _fixed(index, source, fact):
            if _key(grant) not in keys and grant not in missing:
                missing.append(grant)
    needed: dict[_ChoiceKey, int] = {}
    for source, fact, times in held_facts:
        for key, count in _choices(source, fact, times):
            needed[key] = needed.get(key, 0) + count
    invented += _specializations(state, picks, needed)
    unchosen = []
    refused_ids = {id(g) for g, _ in invented}
    for key, count in needed.items():
        taken = len(picks.get(key, ()))
        if taken < count:
            noun = "Expertise" if key[2] == EXPERTISE else _noun(key[2])
            offer = ""
            if key[2] == LANGUAGE and (
                terms := _language_terms(index, gained[(key[0], key[1])])
            ):
                # Named so a setup or bind asks from them (``open_choices``'
                # options, by schema value): the prompt sees only this text.
                known = (
                    {
                        g.language
                        for g in recorded
                        if isinstance(g, LanguageGrant) and id(g) not in refused_ids
                    }
                    | terms[0]
                    | _ALWAYS_KNOWN
                )
                offer = _LEGAL + ", ".join(
                    lang.value for lang in Language if lang in terms[1] - known
                )
            unchosen.append(
                StateFailure(
                    FailureCode.MISSING_STATE,
                    (
                        "languages"
                        if key[2] == LANGUAGE
                        else f"{_noun(key[2])}_proficiencies"
                    ),
                    f"{key[0]}/{key[1]} offers {count} {noun} choice(s); "
                    f"{taken} recorded, choose {count - taken} more{offer}",
                )
            )
    for key, chosen in picks.items():
        if key[2] == EXPERTISE:
            continue
        allowed = allowances[key]
        if len(chosen) > allowed:
            invented.append(
                (
                    chosen[-1],
                    StateFailure(
                        FailureCode.INCONSISTENT,
                        _FIELD[type(chosen[-1])],
                        f"{key[0]}/{key[1]} entitles {allowed} choice(s); the "
                        f"character records {len(chosen)}",
                    ),
                )
            )
        elif fault := _division_fault(state, key, chosen, allowed):
            grant, detail = fault
            invented.append(
                (
                    grant,
                    StateFailure(FailureCode.INCONSISTENT, _FIELD[type(grant)], detail),
                )
            )
    invented += _known_already(recorded, missing, picks, invented)
    # Expertise rests on the proficiency picks, which ``skill_proficiency``
    # validates whole: judged only once they stand (counts included), so a
    # pick's fault is not reported again against an Expertise grant. A
    # language's fault changes no skill.
    standing = not any(f.path != "languages" for _, f in invented)
    for grant in expert if standing else ():
        try:
            grants.skill_proficiency(index, state, grant.skill)
        except AdjudicationRefusal as refusal:
            invented.append((grant, _failure(grant, refusal)))
    givers = _givers([g for g, _ in invented], recorded, missing)
    wrong = {id(g) for g, _ in invented}
    held = {
        g.skill
        for g in [*recorded, *missing]
        if isinstance(g, SkillGrant) and id(g) not in wrong
    }
    invented += [
        (
            None,
            StateFailure(
                FailureCode.INCONSISTENT,
                "skill_specializations",
                f"{where(s.source)} records a domain of {s.skill.value}, a skill "
                "the character is not proficient in",
            ),
        )
        for s in state.skill_specializations or ()
        if s.skill is not None and s.skill not in held
    ]
    late, undated = _not_new(index, state, picks, givers)
    invented += late
    # An undated pick is neither refused nor passed, so it gets no keep-it note.
    refused = {id(g) for g, _ in (*invented, *undated)}
    return GrantReport(
        tuple(invented),
        tuple(missing),
        tuple(unchosen),
        _overlaps(state, picks, recorded, refused),
        picks,
        needed,
        tuple(undated),
    )


def _known_already(
    recorded: list[Grant],
    missing: list[Grant],
    picks: dict[_ChoiceKey, list[Grant]],
    invented: list[tuple[Grant | None, StateFailure]],
) -> list[tuple[Grant | None, StateFailure]]:
    """Each language pick naming a language the character already knows: from
    a grant that is no pick (a base language, a fact's known one, recorded or
    omitted) or an earlier pick. ``LanguageGrantFact``: "a chosen language is
    one the subject does not already know". A pick already refused is skipped.
    shortcut: judged on the sheet as it stands, not on when each source was
    gained; a later source repeating an earlier pick would refuse it. Only a
    multiclass entry could do that, and none into Rogue or Ranger is admitted
    yet (their entry skill choice); date it by ``_when`` once one is."""
    chose = [g for key, chosen in picks.items() if key[2] == LANGUAGE for g in chosen]
    mine = {id(g) for g in chose}
    wrong = {id(g) for g, _ in invented}
    seen: dict[Language, Grant] = {
        g.language: g
        for g in reversed([*recorded, *missing])
        if isinstance(g, LanguageGrant) and id(g) not in mine | wrong
    }
    out: list[tuple[Grant | None, StateFailure]] = []
    for grant in (g for g in recorded if id(g) in mine):
        assert isinstance(grant, LanguageGrant)
        other = seen.get(grant.language)
        giver = (
            where(other.source)
            if other is not None
            else "character creation (every player character knows Common)"
        )
        if (other is not None or grant.language in _ALWAYS_KNOWN) and id(
            grant
        ) not in wrong:
            out.append(
                (
                    grant,
                    StateFailure(
                        FailureCode.INCONSISTENT,
                        "languages",
                        f"{where(grant.source)} chooses {describe(grant)}, which "
                        f"the character already knows from {giver}; choose a "
                        "language it does not know",
                    ),
                )
            )
        seen.setdefault(grant.language, grant)
    return out


def _noun(kind: str) -> str:
    if kind == LANGUAGE:
        return LANGUAGE
    return "tool" if "tool" in kind else "skill"


def overlap(pick: Grant, other: Grant) -> str:
    """The warning for a pick another source, or another selection of the
    same feat, already gives (Owner option A: legal, both kept, counted once)."""
    giver = where(other.source)
    if (pick.source.record_key, pick.source.component_key) == (
        other.source.record_key,
        other.source.component_key,
    ):
        giver = f"another {where(other.source, choice=False)} selection"
    return (
        f"{where(pick.source)} is chosen as {describe(pick)}, which {giver} "
        "already gives; both are kept and it counts once"
    )


#: Primal Knowledge ("another skill of your choice from the skill list
#: available to Barbarians at level 1", classes.md:282) must give a skill the
#: character was not already proficient in, from any source, when it gained
#: the feature (Owner Decision B). A source gained later is an ordinary
#: Decision A overlap and never makes the pick wrong.
#: shortcut: Primal Knowledge only; no typed fact states "another", so the
#: choice is named here. Type it in the package if a second such choice appears.
_NEW_SKILL: _ChoiceKey = (
    "classes.barbarian.primal_knowledge",
    "primal_knowledge",
    "skill",
)
_UNDATED_EVIDENCE = (
    "evidence of when the other source was gained, before or after Primal "
    "Knowledge; this sheet records none"
)


def _reached(state: Dnd5eCharacterState, class_key: str, level: int) -> int | None:
    """The character level at which *class_key* reached *level*, from the
    recorded level history (a single class needs none); ``None`` otherwise."""
    if state.level_history is None:
        classes = state.classes or ()
        alone = len(classes) == 1 and classes[0].class_record_key == class_key
        return level if alone and classes[0].level >= level else None
    at = [i for i, k in enumerate(state.level_history, 1) if k == class_key]
    return at[level - 1] if len(at) >= level else None


def _gained_at(
    index: AuthorityIndex, state: Dnd5eCharacterState, record_key: str
) -> frozenset[int] | None:
    """The character levels at which *record_key* may have been gained: an
    origin at 1, a class's traits at its first level, a feature at each
    reached level its progression or eligibility states (an Ability Score
    Improvement more than once). ``None`` when the sheet does not record it."""
    if record_key in {o.record_key for o in (state.species, state.background) if o}:
        return frozenset({1})
    held = {c.class_record_key: c.level for c in state.classes or ()}
    owner = record_key.removesuffix(".as_a_multiclass_character")
    if owner in held:
        levels = [_reached(state, owner, 1)]
    else:
        record = index.record(record_key)
        eligible = [
            e
            for c in (record.components if record is not None else ())
            for f in c.facts
            if (e := getattr(f.fact, "eligibility", None)) is not None
        ]
        levels = [
            _reached(state, k, e.level)
            for k in held
            for e in index.progression(k)
            if e.entitlement_key == record_key and e.level <= held[k]
        ] + [_reached(state, e.class_key, e.minimum_class_level) for e in eligible]
    if not levels or None in levels:
        return None
    return frozenset(x for x in levels if x is not None)


def _when(
    index: AuthorityIndex, state: Dnd5eCharacterState, source: GrantSource
) -> frozenset[int] | None:
    """When a grant citing *source* may have been gained: a feat's pick by
    the selection it cites, or by any of the feat's selections when it cites
    none (which one is not invented)."""
    feats = state.feats or ()
    mine = [i for i, f in enumerate(feats) if f.feat_record_key == source.record_key]
    if not mine:
        return _gained_at(index, state, source.record_key)
    one = _acquisition(state, source)
    levels: set[int] = set()
    for i in mine if one is None else [one]:
        at = _gained_at(index, state, feats[i].source.record_key)
        if at is None:
            return None
        levels |= at
    return frozenset(levels)


def _primal_level(index: AuthorityIndex, state: Dnd5eCharacterState) -> int | None:
    gained = _gained_at(index, state, _NEW_SKILL[0])
    return min(gained) if gained is not None and len(gained) == 1 else None


def _later(at: frozenset[int] | None, primal: int | None) -> bool:
    """Known to be gained no earlier than Primal Knowledge."""
    return at is not None and primal is not None and min(at) >= primal


def _givers(
    found_invented: list[Grant | None], recorded: list[Grant], missing: list[Grant]
) -> list[SkillGrant]:
    """The skill proficiencies the character holds: those recorded and
    standing, and the fixed grants its sources state but the sheet omits.
    Expertise is not one: it rests on a proficiency and gives none."""
    refused = {id(g) for g in found_invented}
    return [
        g
        for g in [*recorded, *missing]
        if isinstance(g, SkillGrant)
        and not g.expertise
        and id(g) not in refused
        and (g.source.record_key, g.source.component_key) != _NEW_SKILL[:2]
    ]


def _not_new(
    index: AuthorityIndex,
    state: Dnd5eCharacterState,
    picks: dict[_ChoiceKey, list[Grant]],
    givers: list[SkillGrant],
) -> tuple[
    list[tuple[Grant | None, StateFailure]], list[tuple[Grant | None, StateFailure]]
]:
    """Each Primal Knowledge pick (:data:`_NEW_SKILL`) a source gained before
    it already gives (refused; the earlier grant stands), and each a source
    gives whose time the sheet does not place (evidence asked: neither
    refused nor passed)."""
    refused: list[tuple[Grant | None, StateFailure]] = []
    undated: list[tuple[Grant | None, StateFailure]] = []
    primal = _primal_level(index, state)
    name = f"{_NEW_SKILL[0]}/{_NEW_SKILL[1]}"
    gained = "" if primal is None else f" (character level {primal})"
    for grant in picks.get(_NEW_SKILL, []):
        assert isinstance(grant, SkillGrant)
        timed = [
            (g, _when(index, state, g.source)) for g in givers if g.skill is grant.skill
        ]
        early = next(
            (
                g
                for g, at in timed
                if at is not None and primal is not None and max(at) < primal
            ),
            None,
        )
        unplaced = next((g for g, at in timed if not _later(at, primal)), None)
        if early is not None:
            refused.append(
                (
                    grant,
                    StateFailure(
                        FailureCode.INCONSISTENT,
                        "skill_proficiencies",
                        f"{name} gives another skill, one the character was not "
                        f"already proficient in when it gained the feature{gained}; "
                        f"{describe(grant)} was already given by "
                        f"{where(early.source)}, so choose a different skill for "
                        f"{name}",
                    ),
                )
            )
        elif unplaced is not None:
            undated.append(
                (
                    grant,
                    StateFailure(
                        FailureCode.MISSING_STATE,
                        "skill_proficiencies",
                        f"{name} gives another skill, one the character was not "
                        f"already proficient in when it gained the feature{gained}; "
                        f"{where(unplaced.source)} also gives {describe(grant)}, and "
                        "the sheet does not record whether it was gained before "
                        f"then: record when, or choose a different skill for {name}",
                    ),
                )
            )
    return refused, undated


def _specializations(
    state: Dnd5eCharacterState,
    picks: dict[_ChoiceKey, list[Grant]],
    needed: dict[_ChoiceKey, int],
) -> list[tuple[Grant | None, StateFailure]]:
    """Owner ruling C (:func:`primal_fallback`): a recorded specialization,
    or the explicit record of forgoing one, makes Primal Knowledge's choice,
    so *needed* asks for one pick fewer. Refused: one for a feature not held,
    beside a Primal Knowledge skill, or a second one."""
    out: list[tuple[Grant | None, StateFailure]] = []
    for spec in state.skill_specializations or ():
        made = (spec.source.record_key, spec.source.component_key) == _NEW_SKILL[:2]
        problem = None
        if not made or not needed.get(_NEW_SKILL):
            problem = "is not a choice this character has left to make"
        elif picks.get(_NEW_SKILL):
            problem = "is recorded beside a skill for the same choice; keep one"
        if problem is None:
            needed[_NEW_SKILL] -= 1
            continue
        out.append(
            (
                None,
                StateFailure(
                    FailureCode.INCONSISTENT,
                    "skill_specializations",
                    f"the specialization recorded for {where(spec.source)} {problem}",
                ),
            )
        )
    return out


def _barred(
    index: AuthorityIndex,
    state: Dnd5eCharacterState,
    found: GrantReport,
    key: _ChoiceKey,
) -> set[tuple[object, ...]]:
    """The values *key* may not be offered under Owner Decision B: for
    Primal Knowledge, each skill held from a source not known to be gained
    after it; for a choice not known to be made after it, Primal
    Knowledge's picks (taking one would make that pick wrong)."""
    primal = _primal_level(index, state)
    if key == _NEW_SKILL:
        givers = _givers(
            [g for g, _ in found.invented], _recorded(state), list(found.missing)
        )
        return {
            ("skill", g.skill, False)
            for g in givers
            if not _later(_when(index, state, g.source), primal)
        }
    chosen = found.picks.get(_NEW_SKILL, [])
    source = GrantSource(record_key=key[0], component_key=key[1])
    if not chosen or _later(_when(index, state, source), primal):
        return set()
    return {_value(g) for g in chosen}


def _acquisition(state: Dnd5eCharacterState, source: GrantSource) -> int | None:
    """Which acquisition of *source* a grant citing it was chosen under: the
    position of the feat selection whose ``choice_ids`` cite its choice (or
    the only selection, when it cites none); 0 for a source held once;
    ``None`` when a repeated feat's grant cites no selection's choice."""
    feats = state.feats or ()
    mine = [i for i, f in enumerate(feats) if f.feat_record_key == source.record_key]
    if not mine:
        return 0
    cited = source.choice_id
    if len(mine) == 1 and cited is None:
        return mine[0]
    return next((i for i in mine if cited in feats[i].choice_ids), None)


def _division_fault(
    state: Dnd5eCharacterState, key: _ChoiceKey, chosen: list[Grant], allowed: int
) -> tuple[Grant, str] | None:
    """The pick that keeps *chosen* from being the picks of *key*'s
    acquisitions, each choosing its own ``allowed / n`` different options
    (Skilled: "You can take this feat more than once", feats.md:57, each
    time three choices), and why. A pick no acquisition's choice cites is
    placed in any acquisition that can take it; which one took it is not
    invented, only whether one could."""
    owners = sorted(
        {i for i, f in enumerate(state.feats or ()) if f.feat_record_key == key[0]}
    ) or [0]
    per = allowed // len(owners)
    groups: dict[int, list[Grant]] = {i: [] for i in owners}
    pool: list[Grant] = []
    for grant in chosen:
        owner = _acquisition(state, grant.source)
        (pool if owner is None else groups[owner]).append(grant)
    for picked in groups.values():
        values = [_value(g) for g in picked]
        # The repeat itself is refused, so the pick it repeats stands.
        repeat = next(
            (g for i, g in enumerate(picked) if values[i] in values[:i]), None
        )
        if repeat is not None:
            return repeat, f"{key[0]}/{key[1]} records the same choice twice"
        if len(picked) > per:
            return picked[-1], (
                f"{key[0]}/{key[1]} entitles {per} choice(s) per selection; one "
                f"selection's choices record {len(picked)}"
            )
    lists = [{_value(g) for g in v} for v in groups.values()]
    room = [per - len(v) for v in groups.values()]
    values = [_value(g) for g in pool]
    if _divisible(lists, room, values):
        return None
    # Refuse a pick whose removal lets the rest divide, so a replacement can
    # be offered for it (the last such; the last pick when none is).
    culprit = next(
        (
            pool[i]
            for i in reversed(range(len(pool)))
            if _divisible(lists, room, values[:i] + values[i + 1 :])
        ),
        pool[-1],
    )
    return culprit, (
        f"{key[0]}/{key[1]} was taken {len(owners)} times, each choosing {per} "
        "different option(s); the picks that cite no selection's choice cannot be "
        "divided that way: cite each pick's choice, or choose another option"
    )


def _divisible(
    groups: list[set[tuple[object, ...]]],
    room: list[int],
    pool: list[tuple[object, ...]],
) -> bool:
    """Whether *pool* can be shared among *groups* without repeating a value
    in a group or exceeding its *room*: a maximum flow from each value (as
    many units as it appears) through each group lacking it (one unit) to
    the group's room. Each search places one more pick or proves none fits,
    so it ends after at most ``len(pool)`` searches, feasible or not."""
    edges: dict[object, dict[object, int]] = defaultdict(lambda: defaultdict(int))
    for value in pool:
        edges["pool"][("value", value)] += 1
        for i, group in enumerate(groups):
            if value not in group:
                edges[("value", value)][("group", i)] = 1
    for i, r in enumerate(room):
        edges[("group", i)]["room"] = r

    def augment(node: object, seen: set[object]) -> bool:
        if node == "room":
            return True
        seen.add(node)
        for nxt, capacity in list(edges[node].items()):
            if capacity > 0 and nxt not in seen and augment(nxt, seen):
                edges[node][nxt] -= 1
                edges[nxt][node] += 1
                return True
        return False

    return all(augment("pool", set()) for _ in pool)


def _overlaps(
    state: Dnd5eCharacterState,
    picks: dict[_ChoiceKey, list[Grant]],
    recorded: list[Grant],
    refused: set[int],
) -> tuple[tuple[Grant, Grant], ...]:
    """Each pick naming a value another source, or another acquisition of
    the same feat, already gives: once per pair, on the later pick when both
    are choices. (A repeat inside one pick-list, or a refused pick, is not
    an overlap: ``report`` names it.)"""
    position = {id(g): i for i, g in enumerate(recorded)}
    chose = {id(g) for chosen in picks.values() for g in chosen}
    out = []
    for chosen in picks.values():
        for pick in chosen:
            if id(pick) in refused:
                continue
            earlier = [
                g
                for g in recorded
                if id(g) not in refused
                and not (id(g) in chose and position[id(g)] > position[id(pick)])
            ]
            other = _given_by(state, pick, earlier)
            if other is not None:
                out.append((pick, other))
    return tuple(out)


def _given_by(
    state: Dnd5eCharacterState, pick: Grant, others: list[Grant]
) -> Grant | None:
    """The first of *others* giving *pick*'s value from another source, or
    from another acquisition of *pick*'s. A repeated feat's equal picks are
    of different acquisitions unless both cite the same one: none holds a
    value twice (:func:`_division_fault`), so none is assigned here."""

    def apart(g: Grant) -> bool:
        if (g.source.record_key, g.source.component_key) != (
            pick.source.record_key,
            pick.source.component_key,
        ):
            return True
        x, y = _acquisition(state, g.source), _acquisition(state, pick.source)
        return x is None or y is None or x != y

    return next(
        (g for g in others if g is not pick and _value(g) == _value(pick) and apart(g)),
        None,
    )


def _title(key: str) -> str:
    """``sleight_of_hand`` -> ``Sleight of Hand`` (the SRD's printed casing)."""
    small = {"of", "the", "a", "an"}
    words = key.split("_")
    return " ".join(
        w if i and w in small else w.capitalize() for i, w in enumerate(words)
    )


def _name(grant: Grant) -> str:
    if isinstance(grant, SkillGrant):
        return _title(grant.skill.value)
    if isinstance(grant, ToolGrant):
        # shortcut: the bound package types no printed tool name, so the key is
        # titled ("Calligraphers Supplies", no apostrophe); use one once typed.
        base = _title(grant.component_key or grant.record_key.rsplit(".", 1)[-1])
        return f"{base} ({_title(grant.variant.value)})" if grant.variant else base
    return describe(grant)


def _source_name(source: GrantSource) -> str:
    parts = [
        p for p in source.record_key.split(".")[1:] if p != "as_a_multiclass_character"
    ]
    return _title(parts[-1] if parts else source.record_key)


def overlap_notes(index: AuthorityIndex, state: Dnd5eCharacterState) -> tuple[str, ...]:
    """A player-facing line for each choice that repeats a proficiency
    another source gives (Owner Decision A): legal, shown before the player
    confirms so they can keep it or choose again. Only the choice is
    offered for replacement, never the other source's grant."""
    if not stated(index, state):
        return ()
    notes = []
    for pick, other in report(index, state).overlaps:
        given, chosen = _source_name(other.source), _source_name(pick.source)
        if given == chosen:  # two selections of one repeatable feat
            given, chosen = f"Your other {given} feat", f"this {chosen} feat"
        notes.append(
            f"{given} already gives {_name(pick)}. Choosing {_name(pick)} for "
            f"{chosen} spends that choice and adds no second Proficiency Bonus. "
            f"Keep it, or choose another option for {chosen}."
        )
    return tuple(notes)


def grant_failures(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> tuple[StateFailure, ...]:
    """Why *state*'s cohort is not the one its sources state, and each field
    its binding's authority cannot judge; empty when it is, or when the
    binding does not type it (:func:`stated`)."""
    if not stated(index, state):
        return ()
    return report(index, state).failures() + tuple(
        StateFailure(FailureCode.MISSING_AUTHORITY, field, why)
        for field, why in unjudged(index, state).items()
    )


# ---------------------------------------------------------------------------
# Play: a "not proficient" answer an omission or a gap would make wrong
# ---------------------------------------------------------------------------


def _refuse_unrecorded(
    index: AuthorityIndex,
    state: Dnd5eCharacterState,
    field: str,
    covers: Callable[[Grant], bool],
    what: str,
) -> None:
    """Refuse, before any die, a "not proficient" answer for *what* that a
    held source contradicts (a fixed grant of it not recorded, as on a sheet
    stored before this check) or that the binding cannot judge
    (:func:`unjudged`). A value another source records is answered by the
    reader, once, and never reaches here."""
    if not stated(index, state):
        return
    # Skills are decided only by choices, which an omission cannot reveal
    # (an unmade choice is not guarded either): their gap stays in review.
    why = None if field == "skill_proficiencies" else unjudged(index, state).get(field)
    if why:
        raise AdjudicationRefusal(RefusalKind.MISSING_AUTHORITY, f"{what}: {why}")
    for source, fact, _ in _held_facts(index, state, grants._classes(state)):
        for grant in _fixed(index, source, fact):
            if covers(grant):
                raise AdjudicationRefusal(
                    RefusalKind.MISSING_STATE,
                    f"{what}: {where(grant.source)} grants {describe(grant)}, "
                    "which the sheet does not record; repair the sheet to add it",
                )


def save_proficiency(
    index: AuthorityIndex, state: Dnd5eCharacterState, ability: AbilityScore
) -> bool:
    """:func:`grants.save_proficiency`, refusing a "no" a source contradicts."""
    if grants.save_proficiency(index, state, ability):
        return True
    _refuse_unrecorded(
        index,
        state,
        "saving_throw_proficiencies",
        lambda g: isinstance(g, SavingThrowGrant) and g.ability is ability,
        f"{ability.value} saving throw",
    )
    return False


def skill_proficiency(
    index: AuthorityIndex, state: Dnd5eCharacterState, skill: Skill
) -> tuple[int, str | None]:
    """:func:`grants.skill_proficiency`, refusing a "no" a source contradicts."""
    found = grants.skill_proficiency(index, state, skill)
    if not found[0]:
        _refuse_unrecorded(
            index,
            state,
            "skill_proficiencies",
            lambda g: isinstance(g, SkillGrant) and g.skill is skill,
            f"{skill.value} check",
        )
    return found


def tool_proficiency(
    index: AuthorityIndex,
    state: Dnd5eCharacterState,
    record: str,
    component: str,
    variant: ToolVariant | None = None,
) -> bool:
    """:func:`grants.tool_proficiency`, refusing a "no" a source contradicts."""
    if grants.tool_proficiency(index, state, record, component, variant):
        return True
    _refuse_unrecorded(
        index,
        state,
        "tool_proficiencies",
        lambda g: isinstance(g, ToolGrant)
        and (g.record_key, g.component_key) == (record, component),
        f"check with {record}",
    )
    return False


def weapon_proficiency(
    index: AuthorityIndex,
    state: Dnd5eCharacterState,
    weapon_record: str,
    weapon_category: WeaponCategory | None,
    weapon_properties: frozenset[WeaponProperty],
) -> bool:
    """:func:`grants.weapon_proficiency`, refusing a "no" a source contradicts."""
    if grants.weapon_proficiency(
        index, state, weapon_record, weapon_category, weapon_properties
    ):
        return True
    _refuse_unrecorded(
        index,
        state,
        "weapon_proficiencies",
        lambda g: isinstance(g, WeaponProficiencyGrant)
        and (
            g.weapon_record_key == weapon_record
            if g.weapon_record_key is not None
            else g.category is weapon_category
        ),
        f"attack with {weapon_record}",
    )
    return False


def armor_training(
    index: AuthorityIndex, state: Dnd5eCharacterState, category: ArmorCategory
) -> bool:
    """:func:`grants.armor_training`, refusing a "no" a source contradicts."""
    if grants.armor_training(index, state, category):
        return True
    _refuse_unrecorded(
        index,
        state,
        "armor_training",
        lambda g: isinstance(g, ArmorTrainingGrant) and g.category is category,
        f"{category.value} training",
    )
    return False


def revision_failures(
    index: AuthorityIndex, stored: Dnd5eCharacterState, proposed: Dnd5eCharacterState
) -> tuple[StateFailure, ...]:
    """What replacing *stored* with *proposed* would newly make wrong. A
    revision that changes no grant or held source is not judged; one that
    does may not add a failure the stored sheet did not already carry, so a
    sheet accepted before this check is never refused for what it was."""
    fields = (
        *GRANT_FIELDS,
        "skill_specializations",
        "classes",
        "level_history",
        "background",
        "species",
        "feats",
    )
    if all(getattr(stored, f) == getattr(proposed, f) for f in fields):
        return ()

    def same(f: StateFailure) -> tuple[object, ...]:
        # A language choice's listed legal languages move with the recorded
        # ones; the choice left open is still the one the sheet carried.
        return (f.code, f.path, f.detail.split(_LEGAL)[0])

    before = {same(f) for f in grant_failures(index, stored)}
    # A feat taken in this revision offers its own picks next (Skilled's
    # three), as feat_legality offers its increase: a choice still to make,
    # not a failure (#231 M2 owner route).
    taken = [f.feat_record_key for f in proposed.feats or ()]
    held = [f.feat_record_key for f in stored.feats or ()]
    opened = tuple(f"{k}/" for k in set(taken) if taken.count(k) > held.count(k))
    return tuple(
        f
        for f in grant_failures(index, proposed)
        if same(f) not in before
        and not (
            f.code is FailureCode.MISSING_STATE
            and f.detail.startswith(opened)
            and "recorded, choose" in f.detail
        )
    )


# ---------------------------------------------------------------------------
# A first level in a new class, and repair
# ---------------------------------------------------------------------------


def entry_grants(
    index: AuthorityIndex, class_key: str
) -> tuple[tuple[Grant, ...], tuple[str, ...]] | None:
    """What a first level in *class_key* grants a multiclass character: its
    fixed grants, and the choices it needs (named). ``None`` when the
    package does not state exactly one of each multiclass fact."""
    record_key = f"{class_key}.as_a_multiclass_character"
    record = index.record(record_key)
    found = [
        (GrantSource(record_key=record_key, component_key=c.semantic_key), f.fact)
        for c in (record.components if record is not None else ())
        for f in c.facts
        if isinstance(
            f.fact,
            (MulticlassProficiencyGrantFact, MulticlassSkillProficiencyChoiceFact),
        )
    ]
    kinds = sorted(type(fact).__name__ for _, fact in found)
    if kinds != [
        "MulticlassProficiencyGrantFact",
        "MulticlassSkillProficiencyChoiceFact",
    ]:
        return None
    fixed = tuple(g for source, fact in found for g in _fixed(index, source, fact))
    names = []
    for source, fact in found:
        for key, count in _choices(source, fact, 1):
            names.append(f"{count} {_noun(key[2])} proficiency choice(s)")
    return fixed, tuple(names)


def with_grants(
    state: Dnd5eCharacterState, added: tuple[Grant, ...]
) -> Dnd5eCharacterState:
    """*state* with *added* appended to their fields."""
    update: dict[str, tuple[Grant, ...]] = {}
    for grant in added:
        name = _FIELD[type(grant)]
        update[name] = (*update.get(name, getattr(state, name) or ()), grant)
    return state.model_copy(update=update)


def repaired(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> tuple[Dnd5eCharacterState, tuple[str, ...]]:
    """*state* with what its sources determine put right, and what changed.

    A recorded grant its cited source does not entitle is re-sourced when
    exactly one held source states it as a fixed grant that is not recorded
    (its provenance was lost; its value is kept). Every other missing fixed
    grant is added. Nothing else moves: a valid grant is never re-sourced, a
    missing choice is the player's to make, and a grant no held source
    states is left for the GameMaster or player to resolve."""
    if not stated(index, state):
        return state, ()
    found = report(index, state)
    missing = list(found.missing)
    changes: list[str] = []
    fields = {name: list(getattr(state, name) or ()) for name in GRANT_FIELDS}
    for grant, _ in found.invented:
        # A Primal Knowledge pick is refused for when it was made, not for a
        # lost source: the player replaces it.
        if grant is None or grant in found.picks.get(_NEW_SKILL, []):
            continue
        matches = [m for m in missing if _value(m) == _value(grant)]
        if len(matches) != 1:
            continue
        (target,) = matches
        missing.remove(target)
        name = _FIELD[type(grant)]
        position = next(i for i, g in enumerate(fields[name]) if g is grant)
        fields[name][position] = grant.model_copy(update={"source": target.source})
        changes.append(
            f"{describe(grant)}: source {where(grant.source)} -> "
            f"{where(target.source)}"
        )
    for grant in missing:
        fields[_FIELD[type(grant)]].append(grant)
        changes.append(f"{describe(grant)} from {where(grant.source)} added")
    if not changes:
        return state, ()
    return state.model_copy(update={k: tuple(v) for k, v in fields.items()}), tuple(
        changes
    )


# ---------------------------------------------------------------------------
# What the player may change: open choices and invented grants
# ---------------------------------------------------------------------------


def grant_key(grant: Grant) -> str:
    """*grant*'s stable identity on the player's surface: its field and full
    value, source included. A request names grants only by these keys."""
    return f"{_FIELD[type(grant)]}:{grant.model_dump_json()}"


@dataclass(frozen=True)
class Option:
    grant: Grant
    #: The overlap warning when another source already gives this value
    #: (legal under option A: both kept, counted once); ``None`` otherwise.
    overlap: str | None


@dataclass(frozen=True)
class OpenChoice:
    """A held choice with picks still to make, and every pick its source
    entitles now (each checked by the same judge as a recorded pick)."""

    source: GrantSource
    kind: str
    remaining: int
    options: tuple[Option, ...]


@dataclass(frozen=True)
class Finding:
    """A recorded grant no held source entitles, as the player reviews it."""

    grant: Grant
    problem: str
    #: What would establish it as held; the sheet records none of it.
    evidence: str
    #: The player may remove it. Not for a grant the binding cannot judge.
    removable: bool


def _tool_targets(index: AuthorityIndex) -> Iterator[ToolGrant]:
    """Every bound tool, one per typed kind where it has kinds (a source-less
    template: the caller sets the source)."""
    placeholder = GrantSource(record_key="-")
    for key, record in sorted(index.records.items()):
        for c in record.components:
            facts = [*c.facts, *(f for o in c.options for f in o.facts)]
            if not any(isinstance(f.fact, ToolEntryFact) for f in facts):
                continue
            kinds: list[ToolVariant | None] = [
                *sorted(tool_variants(index, key, c.semantic_key))
            ]
            for kind in kinds or [None]:
                yield ToolGrant(
                    record_key=key,
                    component_key=c.semantic_key,
                    expertise=False,
                    source=placeholder,
                    variant=kind,
                )


def open_choices(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> tuple[OpenChoice, ...]:
    """The choices *state* has not fully made, with their legal picks."""
    if not stated(index, state):
        return ()
    found = report(index, state)
    classes = grants._classes(state)
    recorded = _recorded(state)
    wants_tools: dict[_ChoiceKey, bool] = {}
    for source, fact, times in _held_facts(index, state, classes):
        for key, _ in _choices(source, fact, times):
            wants_tools[key] = wants_tools.get(key, False) or (
                "tool" in key[2] or getattr(fact, "or_tools", None) is not None
            )
    # A refused pick does not fill its choice: the player replaces it in the
    # same request that removes it (removal alone would leave the choice
    # unmade, a failure the sheet did not carry).
    refused = {id(g) for g, _ in found.invented}
    standing_grants = [g for g in recorded if id(g) not in refused]
    out = []
    for key, count in found.needed.items():
        taken = [g for g in found.picks.get(key, []) if id(g) not in refused]
        if len(taken) >= count:
            continue
        source = GrantSource(record_key=key[0], component_key=key[1])
        if key[2] == EXPERTISE:
            # Judged without refused grants: the player removes one and
            # picks its replacement in the same request.
            standing = state.model_copy(
                update={
                    name: tuple(
                        g for g in getattr(state, name) or () if id(g) not in refused
                    )
                    for name in GRANT_FIELDS
                }
            )
            options = [
                Option(grant, None)
                for grant in (
                    SkillGrant(skill=s, expertise=True, source=source) for s in Skill
                )
                if _expertise_allowed(index, standing, grant)
            ]
            out.append(OpenChoice(source, key[2], count - len(taken), tuple(options)))
            continue
        if key[2] == LANGUAGE:
            fact = _language_fact(index, source)
            terms = None if fact is None else _language_terms(index, fact)
            # Every language its tables list that the character does not
            # know (the fact's own known ones included); none when the
            # binding's terms cannot be read (``report`` says why).
            known = {
                g.language
                for g in [*standing_grants, *found.missing]
                if isinstance(g, LanguageGrant)
            }
            out.append(
                OpenChoice(
                    source,
                    key[2],
                    count - len(taken),
                    tuple(
                        Option(LanguageGrant(language=lang, source=source), None)
                        for lang in Language
                        if terms is not None
                        and lang in terms[1]
                        and lang not in known | terms[0] | _ALWAYS_KNOWN
                    ),
                )
            )
            continue
        barred = _barred(index, state, found, key)
        candidates: list[Grant] = (
            [SkillGrant(skill=s, expertise=False, source=source) for s in Skill]
            if "tool" not in key[2]
            else []
        )
        if wants_tools.get(key):
            candidates += [
                t.model_copy(update={"source": source}) for t in _tool_targets(index)
            ]
        options = []
        for grant in candidates:
            if _value(grant) in barred:
                continue
            try:
                pick = (
                    grants._skill_grant_count(index, state, classes, grant)
                    if isinstance(grant, SkillGrant)
                    else grants._tool_grant_count(index, state, classes, grant)  # type: ignore[arg-type]
                )
            except AdjudicationRefusal:
                continue
            # The judge ``report`` applies to a recorded pick: one acquisition
            # never takes a value twice (this subsumes the choice's own picks).
            if (
                pick is None
                or pick[0] != key
                or _division_fault(state, key, [*taken, grant], pick[1])
            ):
                continue
            other = _given_by(state, grant, standing_grants)
            options.append(
                Option(grant, None if other is None else overlap(grant, other))
            )
        out.append(OpenChoice(source, key[2], count - len(taken), tuple(options)))
    return tuple(out)


def _expertise_allowed(
    index: AuthorityIndex, state: Dnd5eCharacterState, grant: SkillGrant
) -> bool:
    """Whether *grant* may be recorded: the judge play reads it through
    (a skill the character is proficient in, on the source's list, within
    its count, not already Expertise) accepts it beside what is recorded."""
    try:
        multiplier, _ = grants.skill_proficiency(
            index, with_grants(state, (grant,)), grant.skill
        )
    except AdjudicationRefusal:
        return False
    return multiplier > 1


def findings(index: AuthorityIndex, state: Dnd5eCharacterState) -> tuple[Finding, ...]:
    """Each recorded grant *state*'s held sources do not entitle, and, for a
    choice taken too often or twice, each of its picks (which to drop is the
    player's). Nothing here is a ruling: the sheet records no override, and
    C16 states none, so a grant is never treated as authorized here."""
    if not stated(index, state):
        return ()
    found = report(index, state)
    out: list[Finding] = []
    listed: set[str] = set()
    undated = {id(g) for g, _ in found.undated}
    for grant, failure in (*found.invented, *found.undated):
        if grant is None:
            continue
        # An undated pick is the player's own choice: they may replace it.
        judgeable = failure.code is FailureCode.INCONSISTENT or id(grant) in undated
        evidence = (
            _UNDATED_EVIDENCE
            if id(grant) in undated
            else (
                "a source this character holds that grants it, or a recorded "
                "GameMaster ruling authorizing it; this sheet records neither"
                if judgeable
                else "typed authority for this grant in the story's Rules Package; "
                "until then it is kept and cannot be judged or removed here"
            )
        )
        # An Expertise fault is per grant (``grants.skill_proficiency``
        # names each of an over-taken choice already); so is a language
        # already known, unless the choice is over-taken.
        siblings = next(
            (
                c
                for k, c in found.picks.items()
                if k[2] != EXPERTISE
                and (k[2] != LANGUAGE or " entitles " in failure.detail)
                and any(g is grant for g in c)
            ),
            [grant],
        )
        for g in siblings:
            # Identical grants share a key: one row, and removing it removes one.
            if grant_key(g) not in listed:
                listed.add(grant_key(g))
                out.append(Finding(g, failure.detail, evidence, judgeable))
    return tuple(out)


def _refuse(detail: str) -> InvalidStateError:
    return InvalidStateError(
        (StateFailure(FailureCode.INCONSISTENT, "proficiencies", detail),)
    )


def edited(
    index: AuthorityIndex,
    state: Dnd5eCharacterState,
    choose: tuple[str, ...],
    remove: tuple[str, ...],
    exchange: tuple[str, ...] | None = None,
    specialization: SkillSpecialization | None = None,
) -> tuple[Dnd5eCharacterState, tuple[str, ...], tuple[str, ...]]:
    """*state* with the player's named removals, then *exchange* (a
    :func:`primal_exchanges` chain by its keys: the pick moved to Primal
    Knowledge, each pick moved after it, then the new skill) or
    *specialization* (:func:`specialized`), then picks, applied; what changed
    and the overlap warnings of the picks.
    Each key must name a removable :func:`findings` grant, an offered
    exchange or an :func:`open_choices` option of *state* (each judged after
    the steps before it); anything else is refused and nothing is applied."""
    refuse = _refuse

    if not choose and not remove and exchange is None and specialization is None:
        return state, (), ()
    original = state
    if len(set(choose)) != len(choose) or len(set(remove)) != len(remove):
        raise _refuse("a grant is named twice")
    if exchange is not None and specialization is not None:
        raise refuse("an exchange and a specialization cannot both be made")
    changes: list[str] = []
    removable = {
        grant_key(f.grant): f.grant for f in findings(index, state) if f.removable
    }
    # Only the fields a removal touches are rewritten.
    fields: dict[str, list[Grant]] = {}
    for key in remove:
        grant = removable.get(key)
        if grant is None:
            raise refuse("a grant named for removal is not one the player may remove")
        name = _FIELD[type(grant)]
        fields.setdefault(name, list(getattr(state, name) or ())).remove(grant)
        changes.append(f"{describe(grant)} from {where(grant.source)} removed")
    state = state.model_copy(update={k: tuple(v) for k, v in fields.items()})
    if exchange is not None:
        if len(exchange) < 2:
            raise refuse("an exchange names a skill to move and a new skill")
        state, moved = exchanged(
            index, state, exchange[0], exchange[-1], tuple(exchange[1:-1])
        )
        changes += moved
    if specialization is not None:
        state, line = specialized(index, state, specialization)
        changes.append(line)
    offered: dict[str, tuple[OpenChoice, Option]] = {
        grant_key(o.grant): (c, o)
        for c in open_choices(index, state)
        for o in c.options
    }
    taken: dict[_ChoiceKey, int] = defaultdict(int)
    added: list[Grant] = []
    for key in choose:
        found = offered.get(key)
        if found is None:
            raise refuse("a pick named is not one of this sheet's open choices")
        choice, option = found
        made = (choice.source.record_key, choice.source.component_key, choice.kind)
        taken[made] += 1
        if taken[made] > choice.remaining:
            raise refuse(
                f"{where(choice.source)} has {choice.remaining} choice(s) to make"
            )
        added.append(option.grant)
        changes.append(f"{describe(option.grant)} from {where(choice.source)} chosen")
    state = with_grants(state, tuple(added))
    # Each pick was offered alone; together they are judged as recorded picks
    # (two picks one acquisition cannot both take, a pick beside a refused
    # pick left in place), and their overlaps are named the same way.
    result = report(index, state)
    mine = {id(g) for g in added}
    for grant, failure in (*result.invented, *result.undated):
        if id(grant) in mine:
            raise refuse(failure.detail)
    # A removal may not leave a recorded domain without its skill.
    kept = {f for _, f in report(index, original).invented}
    for _, failure in result.invented:
        if failure.path == "skill_specializations" and failure not in kept:
            raise refuse(failure.detail)
    warnings = tuple(overlap(p, o) for p, o in result.overlaps if id(p) in mine)
    return state, tuple(changes), warnings


# ---------------------------------------------------------------------------
# Primal Knowledge with no new skill to give (Owner ruling C)
# ---------------------------------------------------------------------------

#: The narrower domains offered for each skill when Primal Knowledge has no
#: new skill to give (Owner ruling C): authored, setting-neutral examples, so
#: the player chooses one instead of inventing it, and none is a whole skill.
#: Not Rules Package canon: a domain changes no number. Its depth in play is
#: the GameMaster's to grant (``pipeline.rpg.specialty``).
_DOMAINS: dict[Skill, tuple[str, ...]] = {
    Skill.ACROBATICS: (
        "Balance on narrow or unstable footing",
        "Tumbling and safe falls",
        "Rope and rigging work",
    ),
    Skill.ANIMAL_HANDLING: (
        "Horses and other mounts",
        "Hounds and hunting animals",
        "Calming frightened beasts",
    ),
    Skill.ARCANA: (
        "Magical runes and sigils",
        "The planes of existence",
        "Traditions and schools of magic",
    ),
    Skill.ATHLETICS: (
        "Climbing cliffs and walls",
        "Swimming in rough water",
        "Wrestling and grappling",
    ),
    Skill.DECEPTION: (
        "Disguises and false identities",
        "Bluffing under questioning",
        "Cons and swindles",
    ),
    Skill.HISTORY: (
        "Ancient wars and battles",
        "Noble and royal lineages",
        "Ruins and lost civilizations",
    ),
    Skill.INSIGHT: (
        "Spotting lies and evasions",
        "Reading the mood of a crowd",
        "Motives of the desperate",
    ),
    Skill.INTIMIDATION: (
        "Threats on the battlefield",
        "Interrogation",
        "Facing down beasts",
    ),
    Skill.INVESTIGATION: (
        "Traps and hidden mechanisms",
        "Forged documents",
        "Reading the scene of a crime",
    ),
    Skill.MEDICINE: (
        "Wounds and battlefield care",
        "Poisons and their remedies",
        "Diseases and contagion",
    ),
    Skill.NATURE: (
        "Wild plants and fungi",
        "Weather and the seasons",
        "Rivers, lakes and coasts",
    ),
    Skill.PERCEPTION: (
        "Spotting ambushes",
        "Hearing approaching danger",
        "Hidden doors and seams",
    ),
    Skill.PERFORMANCE: (
        "Songs and ballads",
        "Storytelling and oral lore",
        "Dance",
    ),
    Skill.PERSUASION: (
        "Bargaining and trade",
        "Diplomacy and parley",
        "Rallying allies",
    ),
    Skill.RELIGION: (
        "Rites and holy days",
        "Gods and their symbols",
        "The undead and restless dead",
    ),
    Skill.SLEIGHT_OF_HAND: (
        "Picking pockets",
        "Concealing small objects",
        "Card and coin tricks",
    ),
    Skill.STEALTH: (
        "Moving silently through woodland",
        "Shadowing someone through a town",
        "Ambush sites and hiding places",
    ),
    Skill.SURVIVAL: (
        "Tracking",
        "Foraging and finding water",
        "Weather signs",
        "Navigating by the stars",
    ),
}


def unplaced_refusal(picks: tuple[SkillGrant, ...]) -> str:
    """Why Primal Knowledge's choice cannot be made yet when an exchange
    would be open but the sheet does not record when (or under which
    selection) *picks* were chosen (:func:`primal_unplaced`): evidence the
    sheet can supply, not an unavailable choice, so nothing else is offered."""
    named = "; ".join(f"{describe(g)} from {where(g.source)}" for g in picks)
    return (
        "Primal Knowledge gives a skill from the Barbarian list that this "
        "character is not yet proficient in, and it already holds every one. An "
        "exchange under the Owner's rulings would be open through these picks, "
        f"but the sheet does not record when, or under which selection, they "
        f"were chosen: {named}. Record that evidence (each must be chosen before "
        "Primal Knowledge to move) before Primal Knowledge's choice is made."
    )


def primal_fallback(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> tuple[SkillSpecialization, ...]:
    """The Owner's ruling C for #231 (relayed 10 December 2026): the
    narrower domains offered when Primal Knowledge's choice is open with no
    untrained list skill, no exchange chain (:func:`primal_exchanges`) and
    no missing evidence (:func:`primal_unplaced`), all checked by the
    caller. Each is one of :data:`_DOMAINS` for a skill the character is
    proficient in; the player accepts one (:func:`specialized`) or forgoes
    the choice. No skill or tool is substituted."""
    found = report(index, state)
    givers = _givers(
        [g for g, _ in found.invented], _recorded(state), list(found.missing)
    )
    return tuple(
        SkillSpecialization(source=PRIMAL_KNOWLEDGE, skill=skill, domain=domain)
        for skill in sorted({g.skill for g in givers})
        for domain in _DOMAINS[skill]
    )


def specialized(
    index: AuthorityIndex, state: Dnd5eCharacterState, spec: SkillSpecialization
) -> tuple[Dnd5eCharacterState, str]:
    """*state* with *spec* recorded for Primal Knowledge (a domain
    :func:`primal_fallback` offers, or the explicit forgoing of the choice),
    and what changed. Refused, with nothing applied, unless the choice is
    open with no untrained skill, no exchange and no missing evidence."""
    if spec.source != PRIMAL_KNOWLEDGE:
        raise _refuse("a specialization is recorded only for Primal Knowledge")
    choice = next(
        (c for c in open_choices(index, state) if c.source == PRIMAL_KNOWLEDGE), None
    )
    if choice is None or choice.options or primal_exchanges(index, state):
        raise _refuse(
            f"{where(PRIMAL_KNOWLEDGE)} takes a specialization only when it has no "
            "new skill to give and no earlier choice can move to it"
        )
    unplaced = primal_unplaced(index, state)
    if unplaced:
        raise _refuse(unplaced_refusal(unplaced))
    if spec.skill is not None and spec not in primal_fallback(index, state):
        raise _refuse(
            f"{spec.domain} of {spec.skill.value} is not one of the domains "
            f"offered for {where(PRIMAL_KNOWLEDGE)}"
        )
    recorded = (*(state.skill_specializations or ()), spec)
    return state.model_copy(update={"skill_specializations": recorded}), (
        describe_specialization(spec)
    )


def describe_specialization(spec: SkillSpecialization) -> str:
    """The player-facing line for a recorded answer to ruling C."""
    if spec.skill is None:
        return (
            f"{where(spec.source)} forgone: no new skill was left to give; the "
            "level's other benefits are gained as usual"
        )
    skill = spec.skill.value.replace("_", " ")
    return (
        f"{spec.domain} chosen as a {skill} specialty for {where(spec.source)} "
        "(no new skill was left to give): the GameMaster grants deeper knowledge "
        f"of it in play, and checks use the usual {skill} modifier"
    )


# ---------------------------------------------------------------------------
# Primal Knowledge when every skill on its list is held (Owner rulings)
# ---------------------------------------------------------------------------

#: The Owner's rulings for #231 (relayed by the 9 and 10 December 2026
#: assignments, under Decision B): when the character already holds every
#: skill on the Barbarian list, the player may move one of them that an
#: earlier skill *choice* alone gives (a class's level-1 or multiclass pick,
#: a species trait's such as Keen Senses or Skillful, a feat's such as
#: Skilled) to Primal Knowledge. The choice it leaves takes a new skill from
#: its own legal options, or (a linked exchange) a skill another earlier
#: choice gives, whose choice then does the same: any finite chain, each
#: choice changed once, ending in one new skill. A fixed grant (a
#: background's, say) never moves, and every skill held stays held. With no
#: such chain, the choice waits for the sheet's missing evidence when that
#: alone stands in the way (:func:`unplaced_refusal`); otherwise ruling C
#: offers a narrower domain or forgoing it (:func:`primal_fallback`).
PRIMAL_KNOWLEDGE = GrantSource(record_key=_NEW_SKILL[0], component_key=_NEW_SKILL[1])


@dataclass(frozen=True)
class Exchange:
    """An earlier choice's skill pick that may move in the Owner's exchange:
    to Primal Knowledge (``first``), or into the choice another offered pick
    leaves (that pick's ``then`` keys it). The choice this pick leaves takes
    one of ``replacements`` (new skills, each citing the pick's source and
    choice, as the pick did) or a pick keyed in ``then``, never one of a
    choice the chain already changed (``choice`` names it)."""

    grant: SkillGrant
    replacements: tuple[SkillGrant, ...]
    first: bool = True
    then: tuple[str, ...] = ()

    @property
    def choice(self) -> str:
        """The choice this pick fills, as the player reads it: one per
        acquisition among offered picks (a repeated feat's offered pick
        cites its selection's choice)."""
        return where(self.grant.source)


def _reselect(
    choices: tuple[ChoiceRecord, ...] | None,
    choice_id: str,
    old: Skill,
    new: Skill | None,
) -> tuple[ChoiceRecord, ...] | None:
    """*choices* with record *choice_id* selecting *new* where it selected
    *old* (``None``: nothing in its place)."""
    if choices is None:
        return None
    was = VocabularyChoice(vocabulary="skill", value=old.value)
    put = (
        () if new is None else (VocabularyChoice(vocabulary="skill", value=new.value),)
    )
    out = []
    for c in choices:
        if c.choice_id == choice_id and was in c.selected:
            i = c.selected.index(was)
            c = c.model_copy(
                update={"selected": (*c.selected[:i], *put, *c.selected[i + 1 :])}
            )
        out.append(c)
    return tuple(out)


def _chained(
    state: Dnd5eCharacterState,
    chain: Sequence[SkillGrant],
    replacement: SkillGrant | None,
) -> Dnd5eCharacterState:
    """*state* with the first recorded grant of *chain* given to Primal
    Knowledge, each later one's skill given to the choice the one before it
    leaves (under that one's source, its choice record selecting it
    instead), and *replacement* recorded in the last one's place (``None``:
    left open); any other Primal Knowledge pick dropped. Every other grant
    and choice is kept as it is, in place."""
    incoming: dict[int, SkillGrant | None] = {
        id(g): SkillGrant(skill=n.skill, expertise=False, source=g.source)
        for g, n in zip(chain, chain[1:], strict=False)
    }
    incoming[id(chain[-1])] = replacement
    skills: list[SkillGrant] = []
    for g in state.skill_proficiencies or ():
        if id(g) in incoming:
            new = incoming[id(g)]
            skills += [new] if new is not None else []
        elif (g.source.record_key, g.source.component_key) != _NEW_SKILL[:2]:
            skills.append(g)
    skills.append(
        SkillGrant(skill=chain[0].skill, expertise=False, source=PRIMAL_KNOWLEDGE)
    )
    choices = state.choices
    for g in chain:
        if g.source.choice_id is not None:
            new = incoming[id(g)]
            choices = _reselect(
                choices, g.source.choice_id, g.skill, None if new is None else new.skill
            )
    return state.model_copy(
        update={"skill_proficiencies": tuple(skills), "choices": choices}
    )


def _wrong(index: AuthorityIndex, state: Dnd5eCharacterState) -> set[int]:
    found = report(index, state)
    return {id(g) for g, _ in (*found.invented, *found.undated)}


#: A standing pick of an earlier choice, with the choice it fills.
_Movable = tuple[SkillGrant, _ChoiceKey]


def _exhausted(index: AuthorityIndex, state: Dnd5eCharacterState) -> bool:
    """Primal Knowledge's choice is open and its list offers no skill the
    character lacks."""
    if not stated(index, state):
        return False
    primal = next(
        (c for c in open_choices(index, state) if c.source == PRIMAL_KNOWLEDGE), None
    )
    return primal is not None and not primal.options


def _movable(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> tuple[list[_Movable], list[_Movable]]:
    """Each standing skill pick of an earlier choice (never a fixed grant,
    an Expertise or Primal Knowledge's own; identical picks once), split:
    those the sheet records as made before Primal Knowledge, under a
    selection it names, and those it does not place (absent evidence: an
    undated pick, a repeated feat's pick citing no selection, or Primal
    Knowledge's own level unknown). A pick known to be made at or after
    Primal Knowledge is in neither: the exchange is made when it is gained,
    so a later choice never changes in it."""
    found = report(index, state)
    refused = {id(g) for g, _ in (*found.invented, *found.undated)}
    gained = _primal_level(index, state)
    choice_of = {
        id(g): key
        for key, picks in found.picks.items()
        if key != _NEW_SKILL and key[2] != EXPERTISE
        for g in picks
    }
    dated: list[_Movable] = []
    unplaced: list[_Movable] = []
    seen: set[str] = set()
    for grant in state.skill_proficiencies or ():
        key = choice_of.get(id(grant))
        if key is None or id(grant) in refused or grant_key(grant) in seen:
            continue
        seen.add(grant_key(grant))
        at = _when(index, state, grant.source)
        if _later(at, gained):
            continue
        known = (
            _acquisition(state, grant.source) is not None
            and at is not None
            and gained is not None
            and max(at) < gained
        )
        (dated if known else unplaced).append((grant, key))
    return dated, unplaced


def _graph(
    index: AuthorityIndex, state: Dnd5eCharacterState, picks: list[_Movable]
) -> tuple[Exchange, ...]:
    """The exchange offered through *picks*: each, with whether it may move
    to Primal Knowledge (moving it leaves Primal Knowledge's pick legal
    under Decision B: it alone gives a Barbarian skill), the new skills the
    choice it leaves may take (legal for it under the bound authority, none
    the character holds) and the picks that choice may take instead (each
    of another choice, legal for it, not the skill that left it). Only
    picks through which a chain reaches a new skill are kept.

    One judgement per pick, not per chain: a pick's choice changes once in
    a chain, so what it may take depends on that choice alone, and the
    character's skills (the moved ones kept) are the same along any chain.
    :func:`exchanged` judges the whole chain the player names again."""
    standing = report(index, state)
    refused = [g for g, _ in (*standing.invented, *standing.undated)]
    held = {g.skill for g in _givers(refused, _recorded(state), list(standing.missing))}
    nodes: dict[str, Exchange] = {}
    for grant, key in picks:
        moved = _chained(state, (grant,), None)
        after = report(index, moved)
        wrong = {id(g) for g, _ in (*after.invented, *after.undated)}
        # Primal Knowledge's pick is appended last; off its list it is no
        # pick of its choice at all.
        primal = (moved.skill_proficiencies or ())[-1]
        first = id(primal) not in wrong and any(
            g is primal for g in after.picks.get(_NEW_SKILL, [])
        )
        # The choice it leaves, as ``report`` keys it (a later class's is its
        # ``as_a_multiclass_character`` record, kind "multiclass").
        vacancy = next(
            (
                c
                for c in open_choices(index, moved)
                if (c.source.record_key, c.source.component_key, c.kind) == key
            ),
            None,
        )
        options = {
            o.grant.skill: o.grant
            for o in (vacancy.options if vacancy is not None else ())
            if isinstance(o.grant, SkillGrant)
        }
        replacements = tuple(
            g.model_copy(update={"source": grant.source})
            for s, g in options.items()
            if s not in held
        )
        then = tuple(
            grant_key(other)
            for other, _ in picks
            if other.skill in options
            and other.skill is not grant.skill
            and where(other.source) != where(grant.source)
        )
        nodes[grant_key(grant)] = Exchange(grant, replacements, first, then)
    # Keep the picks a chain from Primal Knowledge reaches that reach a new
    # skill. shortcut: reachability ignores the once-per-choice rule, so a
    # pick may be kept whose only onward picks are of a choice the chain
    # already changed (the panel hides those; ``exchanged`` refuses them).
    ends = {k for k, n in nodes.items() if n.replacements}
    grew = True
    while grew:
        more = {k for k, n in nodes.items() if k not in ends and ends & set(n.then)}
        ends |= more
        grew = bool(more)
    reached = {k for k, n in nodes.items() if n.first and k in ends}
    frontier = list(reached)
    while frontier:
        for k in nodes[frontier.pop()].then:
            if k in ends and k not in reached:
                reached.add(k)
                frontier.append(k)
    return tuple(
        Exchange(
            n.grant, n.replacements, n.first, tuple(t for t in n.then if t in reached)
        )
        for k, n in nodes.items()
        if k in reached
    )


def primal_exchanges(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> tuple[Exchange, ...]:
    """The exchange the Owner's rulings offer, when Primal Knowledge's choice
    is open and its list offers no skill the character lacks: each pick
    that may take part (:func:`_graph`), of a choice the sheet records as
    made before Primal Knowledge (:func:`_movable`). The player names one
    chain: a ``first`` pick, then picks each in the one before's ``then``,
    then one of the last one's ``replacements`` (:func:`exchange_refusal`).
    A refused Primal Knowledge pick is judged as removed; the player names
    it for removal in the same request (:func:`edited`)."""
    if not _exhausted(index, state):
        return ()
    return _graph(index, state, _movable(index, state)[0])


def primal_unplaced(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> tuple[SkillGrant, ...]:
    """When no exchange is offered: the picks whose time or selection the
    sheet does not record through which one would be (absent evidence,
    which the sheet can supply); empty when none would, so the exchange is
    unavailable on this sheet whatever it records."""
    if not _exhausted(index, state):
        return ()
    dated, unplaced = _movable(index, state)
    if not unplaced or _graph(index, state, dated):
        return ()
    asked = {grant_key(g) for g, _ in unplaced}
    return tuple(
        e.grant
        for e in _graph(index, state, dated + unplaced)
        if grant_key(e.grant) in asked
    )


def exchange_refusal(
    exchanges: tuple[Exchange, ...],
    relinquish: str | None,
    chain: tuple[str, ...],
    replacement: str | None,
) -> str | None:
    """Why the chain named (*relinquish* moved to Primal Knowledge, each of
    *chain* into the choice the one before leaves, *replacement* the last
    one's new skill) is not one *exchanges* offers, as a player-facing
    sentence; ``None`` when it is. Each choice changes once."""
    offered = {grant_key(e.grant): e for e in exchanges}
    node = offered.get(relinquish or "")
    if node is None or not node.first:
        return (
            "Choose one of the earlier choices' skills offered to move to Primal "
            "Knowledge."
        )
    path = [node]
    for key in chain:
        nxt = offered.get(key)
        if (
            key not in path[-1].then
            or nxt is None
            or nxt.choice in {n.choice for n in path}
        ):
            return (
                f"Choose a new skill for {path[-1].choice}, or one of the skills "
                "offered to move into it from a choice this exchange has not "
                "changed."
            )
        path.append(nxt)
    if replacement not in {grant_key(r) for r in path[-1].replacements}:
        return f"Choose one of the new skills offered for {path[-1].choice}."
    return None


def exchanged(
    index: AuthorityIndex,
    state: Dnd5eCharacterState,
    relinquish: str,
    replacement: str,
    chain: tuple[str, ...] = (),
) -> tuple[Dnd5eCharacterState, tuple[str, ...]]:
    """*state* with an offered :func:`primal_exchanges` chain made: the
    earlier choice's pick keyed *relinquish* given to Primal Knowledge, each
    pick keyed in *chain* given to the choice the one before it left, and
    the new skill keyed *replacement* chosen for the last one's choice; and
    every move, in words. Refused, with nothing applied, for a chain not
    offered, one leaving a grant wrong the sheet did not already judge wrong
    (nothing recorded is invalidated in retrospect), and beside a Primal
    Knowledge pick still recorded."""
    if any(
        (g.source.record_key, g.source.component_key) == _NEW_SKILL[:2]
        for g in state.skill_proficiencies or ()
    ):
        raise _refuse(
            f"{where(PRIMAL_KNOWLEDGE)} already records a skill; name it for "
            "removal in the same request to move another skill to it"
        )
    exchanges = primal_exchanges(index, state)
    refusal = exchange_refusal(exchanges, relinquish, chain, replacement)
    if refusal is not None:
        raise _refuse(refusal)
    offered = {grant_key(e.grant): e for e in exchanges}
    moves = [offered[k].grant for k in (relinquish, *chain)]
    (pick,) = (
        r
        for r in offered[grant_key(moves[-1])].replacements
        if grant_key(r) == replacement
    )
    after = _chained(state, moves, pick)
    if not _wrong(index, after) <= _wrong(index, state):
        raise _refuse(
            "that exchange would leave a grant on this sheet wrong: choose "
            "another chain or new skill"
        )
    return after, (
        f"{describe(moves[0])} from {where(moves[0].source)} moved to "
        f"{where(PRIMAL_KNOWLEDGE)}",
        *(
            f"{describe(g)} from {where(g.source)} moved to {where(before.source)}"
            for before, g in zip(moves, moves[1:], strict=False)
        ),
        f"{describe(pick)} from {where(pick.source)} chosen in its place",
    )
