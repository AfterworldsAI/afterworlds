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
  for the player to keep or choose again before confirming.

The weapons a qualified category names ("Martial weapons that have the Light
property") are recorded one grant per weapon, since the sheet records a
category or one weapon; they are read from the bound weapons' own category
and property facts. A chosen class option's grant (Divine Order's Protector,
Primal Order's Warden) is a choice the sheet records only through its
grants, so its absence is not judged here (``grants.chosen_option`` judges a
recorded one). Expertise counts are not judged; a recorded Expertise grant is
validated as ``grants.skill_proficiency`` does.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass

from afterworlds.ingestion.mechanical.representation import (
    ArmorTrainingGrantFact,
    GrantContext,
    MulticlassProficiencyGrantFact,
    MulticlassSkillProficiencyChoiceFact,
    QualifiedWeaponCategory,
    SavingThrowProficiencyGrantFact,
    SkillProficiencyChoiceFact,
    SkillProficiencyGrantFact,
    ToolProficiencyChoiceFact,
    ToolProficiencyGrantFact,
    WeaponCategoryFact,
    WeaponProficiencyGrantFact,
    WeaponPropertyFact,
)
from afterworlds.models.dnd5e_state import (
    ArmorTrainingGrant,
    Dnd5eCharacterState,
    GrantSource,
    SavingThrowGrant,
    SkillGrant,
    ToolGrant,
    WeaponProficiencyGrant,
)
from afterworlds.models.dnd5e_vocabulary import ArmorCategory
from afterworlds.pipeline.rpg import grants
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.errors import FailureCode, StateFailure

__all__ = [
    "GRANT_FIELDS",
    "Grant",
    "GrantReport",
    "entry_grants",
    "grant_failures",
    "overlap_notes",
    "repaired",
    "report",
    "revision_failures",
    "stated",
]

Grant = (
    SkillGrant
    | SavingThrowGrant
    | WeaponProficiencyGrant
    | ArmorTrainingGrant
    | ToolGrant
)

#: The sheet fields this module judges, with the grant type each holds.
GRANT_FIELDS: dict[str, type[Grant]] = {
    "skill_proficiencies": SkillGrant,
    "saving_throw_proficiencies": SavingThrowGrant,
    "weapon_proficiencies": WeaponProficiencyGrant,
    "armor_training": ArmorTrainingGrant,
    "tool_proficiencies": ToolGrant,
}
_FIELD = {kind: name for name, kind in GRANT_FIELDS.items()}

#: (record, component, kind): one choice's picks, as ``grants`` keys them.
_ChoiceKey = tuple[str, str | None, str]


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

    def failures(self) -> tuple[StateFailure, ...]:
        return (
            *(f for _, f in self.invented),
            *(
                StateFailure(
                    FailureCode.MISSING_STATE,
                    _FIELD[type(g)],
                    f"{_where(g.source)} grants {describe(g)}, which is not recorded",
                )
                for g in self.missing
            ),
            *self.unchosen,
        )


def _where(source: GrantSource) -> str:
    return f"{source.record_key}/{source.component_key or '-'}"


def describe(grant: Grant) -> str:
    """*grant*'s value, for a player-facing sentence."""
    if isinstance(grant, SkillGrant):
        return f"{grant.skill.value} proficiency"
    if isinstance(grant, SavingThrowGrant):
        return f"{grant.ability.value} saving throw proficiency"
    if isinstance(grant, WeaponProficiencyGrant):
        if grant.weapon_record_key is not None:
            return f"proficiency with {grant.weapon_record_key}"
        return f"proficiency with {grant.category} weapons"
    if isinstance(grant, ArmorTrainingGrant):
        return f"{grant.category.value} training"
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
    return ("tool", grant.record_key, grant.component_key, grant.variant)


def _key(grant: Grant) -> tuple[object, ...]:
    return (*_value(grant), grant.source.record_key, grant.source.component_key)


def _recorded(state: Dnd5eCharacterState) -> list[Grant]:
    return [g for name in GRANT_FIELDS for g in getattr(state, name) or ()]


# ---------------------------------------------------------------------------
# What the held sources state
# ---------------------------------------------------------------------------


def stated(index: AuthorityIndex, state: Dnd5eCharacterState) -> bool:
    """Whether the bound package types the initial class's level 1 grants,
    so the cohort can be judged. A binding that does not is not judged (as
    ``sheet_legality`` leaves a maximum unjudged without its rule)."""
    if not state.classes:
        return False
    initial = (state.level_history or (state.classes[0].class_record_key,))[0]
    record = index.record(initial)
    return record is not None and any(
        isinstance(f.fact, SavingThrowProficiencyGrantFact)
        and f.fact.context is GrantContext.LEVEL_1_CHARACTER
        for c in record.components
        for f in c.facts
    )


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
    for grant in recorded:
        if isinstance(grant, SkillGrant) and grant.expertise:
            expert.append(grant)
            continue
        try:
            if isinstance(grant, ToolGrant) and grant.expertise:
                raise AdjudicationRefusal(
                    RefusalKind.UNSUPPORTED_CAPABILITY,
                    f"tool Expertise ({_where(grant.source)}) has no typed source "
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
    # Expertise rests on the proficiency picks, which ``skill_proficiency``
    # validates whole: judged only once they stand, so a pick's fault is not
    # reported again against an Expertise grant.
    for grant in expert if not invented else ():
        try:
            grants.skill_proficiency(index, state, grant.skill)
        except AdjudicationRefusal as refusal:
            invented.append((grant, _failure(grant, refusal)))
    held_facts = list(_held_facts(index, state, classes))
    keys = {_key(g) for g in recorded}
    missing: list[Grant] = []
    for source, fact, _ in held_facts:
        for grant in _fixed(index, source, fact):
            if _key(grant) not in keys and grant not in missing:
                missing.append(grant)
    needed: dict[_ChoiceKey, int] = {}
    for source, fact, times in held_facts:
        for key, count in _choices(source, fact, times):
            needed[key] = needed.get(key, 0) + count
    unchosen = []
    for key, count in needed.items():
        taken = len(picks.get(key, ()))
        if taken < count:
            unchosen.append(
                StateFailure(
                    FailureCode.MISSING_STATE,
                    f"{_noun(key[2])}_proficiencies",
                    f"{key[0]}/{key[1]} offers {count} {_noun(key[2])} choice(s); "
                    f"{taken} recorded, choose {count - taken} more",
                )
            )
    for key, chosen in picks.items():
        allowed = allowances[key]
        values = [_value(g) for g in chosen]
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
        elif len(set(values)) != len(values):
            invented.append(
                (
                    chosen[-1],
                    StateFailure(
                        FailureCode.INCONSISTENT,
                        _FIELD[type(chosen[-1])],
                        f"{key[0]}/{key[1]} records the same choice twice",
                    ),
                )
            )
    return GrantReport(
        tuple(invented), tuple(missing), tuple(unchosen), _overlaps(picks, recorded)
    )


def _noun(kind: str) -> str:
    return "tool" if "tool" in kind else "skill"


def _overlaps(
    picks: dict[_ChoiceKey, list[Grant]], recorded: list[Grant]
) -> tuple[tuple[Grant, Grant], ...]:
    """Each pick naming a value a different source's grant already gives.
    (A repeat inside one pick-list is not an overlap: ``report`` refuses it.)"""
    out = []
    for chosen in picks.values():
        for pick in chosen:
            other = next(
                (
                    g
                    for g in recorded
                    if g is not pick
                    and _value(g) == _value(pick)
                    and (g.source.record_key, g.source.component_key)
                    != (pick.source.record_key, pick.source.component_key)
                ),
                None,
            )
            if other is not None:
                out.append((pick, other))
    return tuple(out)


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
    return tuple(
        f"{_source_name(other.source)} already gives {_name(pick)}. Choosing "
        f"{_name(pick)} for {_source_name(pick.source)} spends that choice and "
        "adds no second Proficiency Bonus. Keep it, or choose another option "
        f"for {_source_name(pick.source)}."
        for pick, other in report(index, state).overlaps
    )


def grant_failures(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> tuple[StateFailure, ...]:
    """Why *state*'s cohort is not the one its sources state; empty when it
    is, or when the binding does not type it (:func:`stated`)."""
    return report(index, state).failures() if stated(index, state) else ()


def revision_failures(
    index: AuthorityIndex, stored: Dnd5eCharacterState, proposed: Dnd5eCharacterState
) -> tuple[StateFailure, ...]:
    """What replacing *stored* with *proposed* would newly make wrong. A
    revision that changes no grant or held source is not judged; one that
    does may not add a failure the stored sheet did not already carry, so a
    sheet accepted before this check is never refused for what it was."""
    fields = (
        *GRANT_FIELDS,
        "classes",
        "level_history",
        "background",
        "species",
        "feats",
    )
    if all(getattr(stored, f) == getattr(proposed, f) for f in fields):
        return ()
    before = set(grant_failures(index, stored))
    return tuple(f for f in grant_failures(index, proposed) if f not in before)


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
        if grant is None:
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
            f"{describe(grant)}: source {_where(grant.source)} -> "
            f"{_where(target.source)}"
        )
    for grant in missing:
        fields[_FIELD[type(grant)]].append(grant)
        changes.append(f"{describe(grant)} from {_where(grant.source)} added")
    if not changes:
        return state, ()
    return state.model_copy(update={k: tuple(v) for k, v in fields.items()}), tuple(
        changes
    )
