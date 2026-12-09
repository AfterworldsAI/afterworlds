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
overlaps: its pick may not repeat a Barbarian level 1 pick, and is refused
(the earlier pick stands).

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
from dataclasses import dataclass, field

from afterworlds.ingestion.mechanical.representation import (
    ArmorTrainingGrantFact,
    GrantContext,
    MulticlassProficiencyGrantFact,
    MulticlassSkillProficiencyChoiceFact,
    QualifiedWeaponCategory,
    SavingThrowProficiencyGrantFact,
    Skill,
    SkillProficiencyChoiceFact,
    SkillProficiencyGrantFact,
    ToolEntryFact,
    ToolProficiencyChoiceFact,
    ToolProficiencyGrantFact,
    ToolVariant,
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
from afterworlds.services.dnd5e_state.errors import (
    FailureCode,
    InvalidStateError,
    StateFailure,
)
from afterworlds.services.dnd5e_state.validation import tool_variants

__all__ = [
    "GRANT_FIELDS",
    "Finding",
    "Grant",
    "GrantReport",
    "OpenChoice",
    "Option",
    "edited",
    "entry_grants",
    "findings",
    "grant_failures",
    "grant_key",
    "open_choices",
    "overlap",
    "overlap_notes",
    "repaired",
    "report",
    "revision_failures",
    "stated",
    "where",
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
    #: Each held choice's picks recorded, and the picks it needs.
    picks: dict[_ChoiceKey, list[Grant]] = field(default_factory=dict)
    needed: dict[_ChoiceKey, int] = field(default_factory=dict)

    def failures(self) -> tuple[StateFailure, ...]:
        return (
            *(f for _, f in self.invented),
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
    invented += _repeated_another(index, picks)
    refused = {id(g) for g, _ in invented}
    return GrantReport(
        tuple(invented),
        tuple(missing),
        tuple(unchosen),
        _overlaps(state, picks, recorded, refused),
        picks,
        needed,
    )


def _noun(kind: str) -> str:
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


#: A choice the SRD words as *another* skill from a list a different choice
#: offers: its pick may not repeat a pick recorded under that list's choice.
#: shortcut: Primal Knowledge only ("You gain proficiency in another skill of
#: your choice from the skill list available to Barbarians at level 1",
#: classes.md:282); no typed fact states "another", so the source is named
#: here. Type it in the package if a second such choice appears.
_ANOTHER = frozenset({("classes.barbarian.primal_knowledge", "primal_knowledge")})


def _listed(index: AuthorityIndex, key: _ChoiceKey) -> tuple[str, str | None] | None:
    """The choice whose list an *another* choice (:data:`_ANOTHER`) names."""
    if key[:2] not in _ANOTHER or key[1] is None:
        return None
    component = index.component(key[0], key[1])
    refs = [
        f.fact.from_reference
        for f in (component.facts if component else ())
        if isinstance(f.fact, SkillProficiencyChoiceFact) and f.fact.from_reference
    ]
    return (refs[0].record_key, refs[0].component_key) if len(refs) == 1 else None


def _barred(
    index: AuthorityIndex, picks: dict[_ChoiceKey, list[Grant]], key: _ChoiceKey
) -> set[tuple[object, ...]]:
    """The values *key* may not take under an *another* rule: the listed
    choice's picks for an *another* choice, and the *another* choice's
    picks for the choice it lists."""
    listed = _listed(index, key)
    linked = [k for k in picks if k[:2] == listed or _listed(index, k) == key[:2]]
    return {_value(g) for k in linked for g in picks[k]}


def _repeated_another(
    index: AuthorityIndex, picks: dict[_ChoiceKey, list[Grant]]
) -> list[tuple[Grant | None, StateFailure]]:
    """Each *another* pick (:data:`_ANOTHER`) repeating a pick made from the
    list it names. The later choice is refused; the earlier one stands."""
    out: list[tuple[Grant | None, StateFailure]] = []
    for key, chosen in picks.items():
        listed = _listed(index, key)
        if listed is None:
            continue
        earlier = {_value(g) for k, c in picks.items() if k[:2] == listed for g in c}
        for grant in chosen:
            if _value(grant) in earlier:
                out.append(
                    (
                        grant,
                        StateFailure(
                            FailureCode.INCONSISTENT,
                            _FIELD[type(grant)],
                            f"{key[0]}/{key[1]} gives another skill from the "
                            f"{listed[0]}/{listed[1]} list; {describe(grant)} was "
                            "already chosen there, so choose a different skill for "
                            f"{key[0]}/{key[1]}",
                        ),
                    )
                )
    return out


def _acquisition(state: Dnd5eCharacterState, grant: Grant) -> int | None:
    """Which acquisition of its source *grant* was chosen under: the position
    of the feat selection whose ``choice_ids`` cite its choice (or the only
    selection, when the grant cites none); 0 for a source held once; ``None``
    when a repeated feat's grant cites no selection's choice."""
    feats = state.feats or ()
    mine = [
        i for i, f in enumerate(feats) if f.feat_record_key == grant.source.record_key
    ]
    if not mine:
        return 0
    cited = grant.source.choice_id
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
        owner = _acquisition(state, grant)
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
        x, y = _acquisition(state, g), _acquisition(state, pick)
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
        barred = _barred(index, found.picks, key)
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
    for grant, failure in found.invented:
        if grant is None:
            continue
        judgeable = failure.code is FailureCode.INCONSISTENT
        evidence = (
            "a source this character holds that grants it, or a recorded "
            "GameMaster ruling authorizing it; this sheet records neither"
            if judgeable
            else "typed authority for this grant in the story's Rules Package; "
            "until then it is kept and cannot be judged or removed here"
        )
        siblings = next(
            (c for c in found.picks.values() if any(g is grant for g in c)), [grant]
        )
        for g in siblings:
            # Identical grants share a key: one row, and removing it removes one.
            if grant_key(g) not in listed:
                listed.add(grant_key(g))
                out.append(Finding(g, failure.detail, evidence, judgeable))
    return tuple(out)


def edited(
    index: AuthorityIndex,
    state: Dnd5eCharacterState,
    choose: tuple[str, ...],
    remove: tuple[str, ...],
) -> tuple[Dnd5eCharacterState, tuple[str, ...], tuple[str, ...]]:
    """*state* with the player's named removals, then picks, applied; what
    changed and the overlap warnings of the picks. Each key must name a
    removable :func:`findings` grant or an :func:`open_choices` option of
    *state* (picks are judged after the removals); anything else is refused
    and nothing is applied."""

    def refuse(detail: str) -> InvalidStateError:
        return InvalidStateError(
            (StateFailure(FailureCode.INCONSISTENT, "proficiencies", detail),)
        )

    if len(set(choose)) != len(choose) or len(set(remove)) != len(remove):
        raise refuse("a grant is named twice")
    changes: list[str] = []
    removable = {
        grant_key(f.grant): f.grant for f in findings(index, state) if f.removable
    }
    fields = {name: list(getattr(state, name) or ()) for name in GRANT_FIELDS}
    for key in remove:
        grant = removable.get(key)
        if grant is None:
            raise refuse("a grant named for removal is not one the player may remove")
        fields[_FIELD[type(grant)]].remove(grant)
        changes.append(f"{describe(grant)} from {where(grant.source)} removed")
    state = state.model_copy(update={k: tuple(v) for k, v in fields.items()})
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
    for grant, failure in result.invented:
        if id(grant) in mine:
            raise refuse(failure.detail)
    warnings = tuple(overlap(p, o) for p, o in result.overlaps if id(p) in mine)
    return state, tuple(changes), warnings
