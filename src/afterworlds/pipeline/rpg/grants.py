"""Contributing-grant entitlement — CRD Issue 15c.

CRD Issue 2b records grants with their source; it validates identity, not
entitlement. Storage provenance is not entitlement (Codex grant-trust review).
Before an operation uses a recorded grant's number, this module checks the
grant against the exact typed grant authority its source states under the
character's binding (native C5, schema 19):

* the source is one the character holds: its initial class's level-1 traits,
  a later class's multiclass traits, its background or species, a feat it
  holds by an entitled selection, or a class/subclass feature it has gained;
* the source's typed grant or choice admits the granted value, and the number
  of grants taken from one choice stays within its stated count (per gain);
* an ability adjustment's amounts form one of its rule's patterns, over
  admitted (and, where stated, distinct) abilities, and its cap is the typed
  ``maximum_score`` — never a recorded value or a default;
* Expertise comes from an expertise source, on a skill the character is
  proficient in by a separate valid grant, never twice for one skill
  (``glossary.expertise``).

A grant whose source states no typed grant is ``MISSING_AUTHORITY``; one its
source does not entitle is ``INVALID_SELECTION``; state the check needs and the
character lacks is ``MISSING_STATE``. Full character-build legality is out of
scope (#191): only grants an operation consumes are validated.
"""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from itertools import permutations
from typing import TYPE_CHECKING

from afterworlds.ingestion.mechanical.representation import (
    AbilityIncreaseChoiceFact,
    AbilityIncreaseRuleFact,
    AbilityScore,
    ArmoredArmorClassBonusFact,
    ArmorTrainingGrantFact,
    ComponentReference,
    DamageDieFloorFact,
    ExpertiseChoiceFact,
    ExpertiseRuleFact,
    ExtraAttackAbilityDamageFact,
    FeatChoiceFact,
    FeatGrantFact,
    FeatPrerequisiteFact,
    FightingStyleFeatChoiceFact,
    GrantContext,
    MulticlassProficiencyGrantFact,
    MulticlassSkillProficiencyChoiceFact,
    ProgressionEntryFact,
    QualifiedWeaponCategory,
    RangeClass,
    SavingThrowProficiencyGrantFact,
    Skill,
    SkillProficiencyChoiceFact,
    SkillProficiencyGrantFact,
    ToolEntryFact,
    ToolProficiencyChoiceFact,
    ToolProficiencyGrantFact,
    ToolSelector,
    ToolVariant,
    WeaponAndArmorGrantFact,
    WeaponAttackRollBonusFact,
    WeaponCategory,
    WeaponCategoryFact,
    WeaponMasteryChoiceFact,
    WeaponProficiencyGrantFact,
    WeaponProperty,
    WeaponPropertyFact,
    WeaponRangeClassFact,
)
from afterworlds.ingestion.mechanical.representation import (
    ArmorCategory as ArmoredCategory,
)
from afterworlds.models.dnd5e_state import (
    AbilityAdjustment,
    ArmorTrainingGrant,
    ChoiceRecord,
    Dnd5eCharacterState,
    FeatSelection,
    GrantSource,
    OptionChoice,
    RecordChoice,
    SkillGrant,
    ToolGrant,
    VocabularyChoice,
    WeaponProficiencyGrant,
)
from afterworlds.models.dnd5e_vocabulary import ArmorCategory
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    RefusalKind,
    certify_template,
)
from afterworlds.services.dnd5e_state.authority import (
    AuthorityIndex,
    component_schema_id,
)
from afterworlds.services.dnd5e_state.validation import tool_variant_failure

if TYPE_CHECKING:
    from afterworlds.pipeline.rpg.feat_legality import OpenIncrease

__all__ = [
    "EXPERTISE_RULE",
    "FIGHTING_STYLE_FEATS",
    "ability_score",
    "fighting_style",
    "armor_training",
    "chosen_option",
    "gained_by",
    "gain_level",
    "mastery_kind_refusal",
    "refuse_unchosen_subclass",
    "save_proficiency",
    "subclasses",
    "unchosen_subclass_features",
    "skill_proficiency",
    "tool_proficiency",
    "weapon_mastery",
    "weapon_proficiency",
]

#: The rule component every Expertise grant is checked against.
EXPERTISE_RULE = ("glossary.expertise", "gaining_expertise")


def gained_by(index: AuthorityIndex, feature: str, class_level: int) -> bool:
    """Whether a subclass *feature* is gained at *class_level* of its class,
    by the progression entry its own record types (Survivor: Fighter 18).
    Untyped, it counts as gained, so its hold refuses rather than omits."""
    levels = [
        e.level for e in index.progression(feature) if e.entitlement_key == feature
    ]
    return not levels or min(levels) <= class_level


def gain_level(index: AuthorityIndex, key: str) -> int | None:
    """The one level *key*'s record states it is gained at, or ``None``."""
    record = index.record(key)
    levels = {
        f.fact.level
        for c in (record.components if record is not None else ())
        for f in c.facts
        if isinstance(f.fact, ProgressionEntryFact)
    }
    return levels.pop() if len(levels) == 1 else None


def subclasses(index: AuthorityIndex, class_key: str) -> tuple[str, ...]:
    """*class_key*'s subclasses under the binding: its members whose own
    members state the level each is gained at. A class feature (Action
    Surge) is a member of the class too, so membership alone is not enough."""
    return tuple(
        sorted(
            m
            for m in index.members.get(class_key, ())
            if index.record(m) is not None
            and any(gain_level(index, k) is not None for k in index.members.get(m, ()))
        )
    )


def unchosen_subclass_features(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> dict[str, AdjudicationRefusal]:
    """The subclass features the sheet leaves unsettled, each with its
    refusal (#231 AC2): a class that has reached a feature of a subclass the
    binding states for it, but records no subclass, or one that is not among
    them (a class feature such as Action Surge, a foreign subclass). Whether
    the character has the feature is then unknown, so an operation it could
    change refuses until the sheet's repair records the subclass. Below the
    feature's gain level, or under a binding that states no subclass for the
    class (an older binding), nothing is unsettled."""
    out: dict[str, AdjudicationRefusal] = {}
    for cl in state.classes or ():
        stated = subclasses(index, cl.class_record_key)
        recorded = cl.subclass_record_key
        if not stated or recorded in stated:
            continue
        if recorded is None:
            kind, why = (
                RefusalKind.MISSING_STATE,
                f"{cl.class_record_key} level {cl.level} records no subclass",
            )
        else:
            kind, why = (
                RefusalKind.INVALID_SELECTION,
                f"{cl.class_record_key} records {recorded}, which is not one of "
                "its subclasses under this Rules Package",
            )
        for sub in stated:
            for key in index.members.get(sub, ()):
                if gained_by(index, key, cl.level):
                    out.setdefault(
                        key,
                        AdjudicationRefusal(
                            kind,
                            f"{why}, so whether {key} changes this is unknown; "
                            "choose the subclass in the character sheet's repair "
                            "first",
                        ),
                    )
    return out


def refuse_unchosen_subclass(
    index: AuthorityIndex,
    state: Dnd5eCharacterState,
    bears: Callable[[str], bool],
) -> None:
    """Refuse when a feature :func:`unchosen_subclass_features` names *bears*
    on the operation; an operation none bears on proceeds."""
    for key, refusal in sorted(unchosen_subclass_features(index, state).items()):
        if bears(key):
            raise refusal


def _invalid(detail: str) -> AdjudicationRefusal:
    return AdjudicationRefusal(RefusalKind.INVALID_SELECTION, detail)


def _missing(detail: str) -> AdjudicationRefusal:
    return AdjudicationRefusal(RefusalKind.MISSING_AUTHORITY, detail)


def _where(source: GrantSource) -> str:
    return f"{source.record_key}/{source.component_key or '-'}"


def _facts(
    index: AuthorityIndex, source: GrantSource, state: Dnd5eCharacterState
) -> list[object]:
    """The typed facts *source* states for this character: its direct facts,
    plus the facts of the option the character's linked choice selected."""
    if source.component_key is None:
        raise _invalid(f"{source.record_key} names no granting component")
    component = index.component(source.record_key, source.component_key)
    if component is None:
        raise _missing(f"{_where(source)} is absent from the binding")
    facts: list[object] = [f.fact for f in component.facts]
    if component.options:
        chosen = _chosen_options(state, source)
        facts += [
            f.fact
            for o in component.options
            if o.semantic_key in chosen
            for f in o.facts
        ]
    return facts


def _linked(state: Dnd5eCharacterState, source: GrantSource) -> ChoiceRecord | None:
    """The choice a grant cites, which must be a choice made under the same
    source: a ``choice_id`` never authorizes another source's grant."""
    if source.choice_id is None:
        return None
    linked = {c.choice_id: c for c in state.choices or ()}.get(source.choice_id)
    if linked is None:
        raise _invalid(f"{_where(source)} cites unrecorded choice {source.choice_id!r}")
    if (linked.source.record_key, linked.source.component_key) != (
        source.record_key,
        source.component_key,
    ):
        raise _invalid(
            f"{_where(source)} cites choice {source.choice_id!r}, which was made "
            f"under {_where(linked.source)}"
        )
    return linked


def _chosen_options(state: Dnd5eCharacterState, source: GrantSource) -> set[str]:
    linked = _linked(state, source)
    if linked is None:
        return set()
    return {s.option_key for s in linked.selected if isinstance(s, OptionChoice)}


def _selected(
    state: Dnd5eCharacterState, source: GrantSource, vocabulary: str
) -> set[str] | None:
    """The values of *vocabulary* the linked choice selected; ``None`` when the
    grant cites no choice."""
    linked = _linked(state, source)
    if linked is None:
        return None
    return {
        s.value
        for s in linked.selected
        if isinstance(s, VocabularyChoice) and s.vocabulary == vocabulary
    }


def _require_selected(
    state: Dnd5eCharacterState, source: GrantSource, vocabulary: str, value: str
) -> None:
    """A grant citing a choice must grant what that choice selected."""
    selected = _selected(state, source, vocabulary)
    if selected is not None and value not in selected:
        raise _invalid(
            f"{_where(source)} grants {value}, but its choice "
            f"{source.choice_id!r} selected {sorted(selected) or 'no ' + vocabulary}"
        )


# ---------------------------------------------------------------------------
# Held sources
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _Classes:
    levels: dict[str, int]
    initial: str
    subclasses: dict[str, str]
    total: int


def _classes(state: Dnd5eCharacterState) -> _Classes:
    classes = state.classes
    if not classes:
        raise AdjudicationRefusal(
            RefusalKind.MISSING_STATE, "the character records no class"
        )
    if state.level_history:
        initial = state.level_history[0]
    elif len(classes) == 1:
        initial = classes[0].class_record_key
    else:
        raise AdjudicationRefusal(
            RefusalKind.MISSING_STATE,
            "a multiclass character's level history is not recorded, so its "
            "initial class (and level-1 grants) cannot be established",
        )
    return _Classes(
        levels={c.class_record_key: c.level for c in classes},
        initial=initial,
        subclasses={
            c.subclass_record_key: c.class_record_key
            for c in classes
            if c.subclass_record_key
        },
        total=sum(c.level for c in classes),
    )


def _gains(index: AuthorityIndex, classes: _Classes, entitlement_key: str) -> int:
    """How many times the character has gained *entitlement_key* by level."""
    return sum(
        1
        for class_key, level in classes.levels.items()
        for entry in index.progression(class_key)
        if entry.entitlement_key == entitlement_key and entry.level <= level
    )


def _repeatable(index: AuthorityIndex, feat_key: str) -> bool:
    """Whether a typed fact of the feat states it repeatable: the Ability
    Score Improvement's increase choice and Skilled's skill choice do."""
    record = index.record(feat_key)
    return record is not None and any(
        getattr(f.fact, "repeatable", None) is True
        for c in record.components
        for f in c.facts
    )


def _feat_prerequisite(
    index: AuthorityIndex, feat_key: str
) -> FeatPrerequisiteFact | None:
    record = index.record(feat_key)
    if record is None:
        raise _missing(f"{feat_key} is absent from the binding")
    found = [
        f.fact
        for c in record.components
        for f in c.facts
        if isinstance(f.fact, FeatPrerequisiteFact)
    ]
    return found[0] if found else None


def _feat_entitled(
    index: AuthorityIndex,
    state: Dnd5eCharacterState,
    classes: _Classes,
    feat_key: str,
) -> list[FeatSelection]:
    """The character's selections of *feat_key*, each checked against the
    source that granted it and the feat's typed prerequisites."""
    selections = [f for f in state.feats or () if f.feat_record_key == feat_key]
    if not selections:
        raise _invalid(f"the character holds no selection of {feat_key}")
    if (
        len(selections) > 1
        and not _repeatable(index, feat_key)
        and not _states_repeatable(index, feat_key)
    ):
        raise _invalid(
            f"{feat_key} is selected {len(selections)} times; a feat is taken "
            "once unless its description has a Repeatable subsection "
            f"(feats.md), and {feat_key}'s has none"
        )
    if len(selections) > 1 and not _repeatable(index, feat_key):
        raise _missing(
            f"{feat_key} is selected {len(selections)} times, and no typed fact "
            "states that it is repeatable (a feat is taken once unless its source "
            "says otherwise; unstated is not permission)"
        )
    prerequisite = _feat_prerequisite(index, feat_key)
    for selection in selections:
        _check_feat_source(index, state, classes, selection, prerequisite)
        if prerequisite is None:
            continue
        if (
            prerequisite.minimum_character_level is not None
            and classes.total < prerequisite.minimum_character_level
        ):
            raise _invalid(
                f"{feat_key} requires character level "
                f"{prerequisite.minimum_character_level}; the character is level "
                f"{classes.total}"
            )
        if prerequisite.minimum_ability_score is not None:
            _minimum_met_when_taken(
                index, state, feat_key, prerequisite, len(selections)
            )
        if prerequisite.requires_feature is not None:
            raise AdjudicationRefusal(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"{feat_key}'s {prerequisite.requires_feature.value} prerequisite "
                "is not validated here",
            )
    return selections


#: The component a feat's "Repeatable" subsection is recorded as. "A feat can
#: be taken only once unless its description states otherwise in a
#: 'Repeatable' subsection" (``feats.md``:17). On C27 these are Ability Score
#: Improvement, Magic Initiate and Skilled, as in the SRD.
REPEATABLE_COMPONENT = "repeatable"


def _states_repeatable(index: AuthorityIndex, feat_key: str) -> bool:
    """Whether *feat_key*'s description has a Repeatable subsection. Whether
    a given repeat is legal is then the typed fact's (:func:`_repeatable`):
    Magic Initiate's "a different spell list each time" is untyped."""
    record = index.record(feat_key)
    return record is None or any(
        c.semantic_key == REPEATABLE_COMPONENT for c in record.components
    )


def _minimum_met_when_taken(
    index: AuthorityIndex,
    state: Dnd5eCharacterState,
    feat_key: str,
    prerequisite: FeatPrerequisiteFact,
    held: int,
) -> None:
    """A feat's ability minimum must be met when the feat is taken
    (``feats.md``:13), so the feat's own increase never qualifies it.

    The sheet records no acquisition order, except that origin increases
    come at creation (``character-creation.md``:162). So they precede a feat
    whose minimum level is above 1 (Grappler: Level 4+).
    * **Met:** the base scores plus those validated origin increases meet the
      minimum. An invalid origin increase qualifies nothing; it is its own
      finding.
    * **Illegal:** no order could meet it. That is the earlier score, plus
      every other recorded increase, plus the most a still-open increase
      could add.
    * **Open:** a still-open origin increase could meet it, so that choice
      comes first.
    * **Not established:** only another feat's increase, recorded or open,
      could meet it, and the sheet records no order between that feat and
      this one.
    """
    minimum = prerequisite.minimum_ability_score
    base = state.ability_scores
    if minimum is None or base is None:
        return
    need = (
        f"{feat_key} requires {' or '.join(a.value for a in minimum.any_of)} "
        f"{minimum.score}+ when it is taken"
    )
    adjustments = state.ability_adjustments or ()
    level = prerequisite.minimum_character_level
    # Origins precede the feat only when its minimum level is above 1.
    origins = (
        {o.record_key for o in (state.species, state.background) if o}
        if level is not None and level > 1
        else set()
    )
    early = state.model_copy(
        update={
            "ability_adjustments": tuple(
                a for a in adjustments if a.source.record_key in origins
            )
        }
    )

    def known(ability: AbilityScore) -> int:
        try:
            return ability_score(index, early, ability)[0]
        except AdjudicationRefusal as refusal:
            if refusal.kind is not RefusalKind.INVALID_SELECTION:
                raise
            return int(getattr(base, ability.value))

    if any(getattr(base, a.value) >= minimum.score for a in minimum.any_of) or any(
        known(a) >= minimum.score for a in minimum.any_of
    ):
        return
    # Lazy: feat_legality imports this module.
    from afterworlds.pipeline.rpg import feat_legality

    # Not the feat's own increase. With several selections (a repeatable
    # feat), another selection's increase may have come first.
    others = [
        a
        for a in adjustments
        if a.source.record_key not in origins
        and (held > 1 or a.source.record_key != feat_key)
    ]
    still_open = [
        i
        for i in feat_legality.open_increases(index, state)
        if held > 1 or i.source.record_key != feat_key
    ]
    early_open = [i for i in still_open if i.source.record_key in origins]

    def reached(
        ability: AbilityScore, score: int, increases: list[OpenIncrease]
    ) -> float:
        """*score* raised as far as *increases* could, each under its own cap
        (``None``, untyped: anything)."""
        top = feat_legality.reach(increases, ability, score)
        return math.inf if top is None else top

    def recorded(ability: AbilityScore) -> int:
        # shortcut: other recorded increases are summed uncapped, an upper
        # bound; caps of 20 or 30 cannot bind below the SRD's minimum of 13.
        return known(ability) + sum(a.amount for a in others if a.ability is ability)

    best = max(reached(a, recorded(a), still_open) for a in minimum.any_of)
    if best < minimum.score:
        raise _invalid(
            f"{need}. Its own increase cannot qualify it, and the base scores "
            "with every other increase the sheet records or may still choose "
            f"reach at most {int(best)}"
        )
    if any(reached(a, known(a), early_open) >= minimum.score for a in minimum.any_of):
        asked = sorted({i.where for i in early_open})
        raise AdjudicationRefusal(
            RefusalKind.MISSING_STATE,
            f"{need}. It is met only if an increase still to choose raises it "
            f"({', '.join(asked)}); make that choice first",
        )
    sources = sorted(
        {a.source.record_key for a in others if a.ability in minimum.any_of}
        | {
            i.source.record_key
            for i in still_open
            if i.source.record_key not in origins
            and any(i.most(a) != 0 for a in minimum.any_of)
        }
    )
    raise AdjudicationRefusal(
        RefusalKind.UNSUPPORTED_CAPABILITY,
        f"{need}. It is met only with the increase from {', '.join(sources)}, "
        f"and the sheet records no order between that and {feat_key}",
    )


def _check_feat_source(
    index: AuthorityIndex,
    state: Dnd5eCharacterState,
    classes: _Classes,
    selection: FeatSelection,
    prerequisite: FeatPrerequisiteFact | None,
) -> None:
    source = selection.source
    feat = selection.feat_record_key
    linked = _linked(state, source)
    if linked is not None and not any(
        isinstance(s, RecordChoice) and s.record_key == feat for s in linked.selected
    ):
        raise _invalid(
            f"{feat} cites choice {source.choice_id!r} under {_where(source)}, "
            "which did not select it"
        )
    facts = _facts(index, source, state)
    if any(isinstance(f, FeatGrantFact) and f.feat == feat for f in facts):
        _require_held(index, state, classes, source)
        return
    for choice in (f for f in facts if isinstance(f, FeatChoiceFact)):
        in_category = prerequisite is None or (
            choice.category is None or choice.category is prerequisite.category
        )
        admits = (
            choice.named_feat == feat
            or (
                choice.named_feat is None
                and choice.category is not None
                and in_category
            )
            # "or another feat of your choice for which you qualify": any
            # category; the feat's own typed prerequisite is checked by the
            # caller.
            or bool(choice.or_any_feat_whose_prerequisites_are_met)
        )
        if not admits:
            continue
        if choice.named_feat != feat and prerequisite is None:
            # A feat with no typed category or prerequisite (the Fighting
            # Style feats; C7 typed the Origin ones): its eligibility under a
            # category or "any feat you qualify for" choice cannot be
            # certified from typed authority.
            raise _missing(
                f"{feat} states no typed category or prerequisite, so its "
                f"eligibility under {_where(source)} cannot be certified"
            )
        _require_held(index, state, classes, source)
        allowed = choice.count
        if choice.gain_levels is not None:
            gains = _gains(index, classes, choice.gain_levels.entitlement_key)
            allowed = gains * (choice.count_per_gain or 1)
        here = feat_grant_identity(index, source)
        taken = sum(
            1 for f in state.feats or () if feat_grant_identity(index, f.source) == here
        )
        if allowed is not None and taken > allowed:
            raise _invalid(
                f"{_where(source)} entitles {allowed} feat selection(s); the "
                f"character records {taken}"
            )
        return
    if not any(isinstance(f, (FeatGrantFact, FeatChoiceFact)) for f in facts):
        raise _missing(f"{_where(source)} states no typed feat grant or choice")
    raise _invalid(f"{_where(source)} does not grant {feat}")


def feat_grant_component(index: AuthorityIndex, source: GrantSource) -> str | None:
    """The component a feat selection's *source* names: its own when the
    record has it; for a legacy citation of the record alone, the record's
    one component typing a feat grant or choice. ``None``: absent, or
    ambiguous (several such components)."""
    record = index.record(source.record_key)
    components = [
        c
        for c in (record.components if record is not None else ())
        if c.semantic_key == source.component_key
        or (
            source.component_key is None
            and any(
                isinstance(x.fact, (FeatChoiceFact, FeatGrantFact)) for x in c.facts
            )
        )
    ]
    return components[0].semantic_key if len(components) == 1 else None


def feat_grant_identity(
    index: AuthorityIndex, source: GrantSource
) -> tuple[str, str | None]:
    """One grant's identity for counting and timing its feat selections: a
    bare citation and its resolved component are the same grant; an absent
    or ambiguous citation stays its own."""
    return source.record_key, (
        feat_grant_component(index, source) or source.component_key
    )


def _require_held(
    index: AuthorityIndex,
    state: Dnd5eCharacterState,
    classes: _Classes,
    source: GrantSource,
    *,
    context: GrantContext | None = None,
    multiclass: bool = False,
) -> None:
    """Refuse unless the character holds the record *source* names."""
    key = source.record_key
    if multiclass:
        class_key = key.removesuffix(".as_a_multiclass_character")
        if class_key not in classes.levels or class_key == classes.initial:
            raise _invalid(
                f"{key} applies only to a class taken after the first; "
                f"{class_key} is not one"
            )
        return
    if context is GrantContext.LEVEL_1_CHARACTER:
        if key != classes.initial:
            raise _invalid(
                f"{_where(source)} is granted to a level-1 {key} only; the "
                f"character's initial class is {classes.initial}"
            )
        return
    if key in classes.levels or key in classes.subclasses:
        return
    origins = {o.record_key for o in (state.species, state.background) if o}
    if key in origins:
        return
    if any(f.feat_record_key == key for f in state.feats or ()):
        _feat_entitled(index, state, classes, key)
        return
    if _gains(index, classes, key) > 0:
        return
    raise _invalid(f"the character does not hold {key}, the source of this grant")


def _instances(
    index: AuthorityIndex,
    state: Dnd5eCharacterState,
    classes: _Classes,
    source: GrantSource,
) -> int:
    """How many times the character earned *source*'s grant: once per valid
    selection of a feat, once for any other held source."""
    if any(f.feat_record_key == source.record_key for f in state.feats or ()):
        return len(_feat_entitled(index, state, classes, source.record_key))
    return 1


# ---------------------------------------------------------------------------
# Ability scores
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _IncreaseRule:
    abilities: frozenset[AbilityScore]
    any_ability: bool
    patterns: frozenset[tuple[int, ...]]
    distinct: bool
    maximum: int


#: Class capstones whose increase is fixed, not chosen ("increase by 4, to a
#: maximum of 25"): Primal Champion (``classes.md``:347, Barbarian 20) and
#: Body and Mind (:5181, Monk 20). Stored scores are base scores
#: (``Dnd5eAbilityScores``), and no binding types either increase, so a
#: holder's score of these abilities with no increase recorded would read 4
#: low: it is refused instead (#231 M1). A recorded one refuses on its
#: untyped source below. Other abilities read as usual.
FIXED_INCREASES: dict[str, frozenset[AbilityScore]] = {
    "classes.barbarian.primal_champion": frozenset(
        {AbilityScore.STRENGTH, AbilityScore.CONSTITUTION}
    ),
    "classes.monk.body_and_mind": frozenset(
        {AbilityScore.DEXTERITY, AbilityScore.WISDOM}
    ),
}


def ability_score(
    index: AuthorityIndex, state: Dnd5eCharacterState, ability: AbilityScore
) -> tuple[int, tuple[str, ...]]:
    """The validated adjusted score and the sources applied to it.

    Every adjustment the character records is validated, not only those for
    *ability*: a pattern spans abilities (+2/+1), so one invalid half voids
    the whole increase.
    """
    if state.ability_scores is None:
        raise AdjudicationRefusal(RefusalKind.MISSING_STATE, "no ability scores")
    classes = _classes(state)
    for key, reaches in FIXED_INCREASES.items():
        if (
            ability in reaches
            and _gains(index, classes, key)
            and not any(
                a.source.record_key == key for a in state.ability_adjustments or ()
            )
        ):
            raise _missing(
                f"{key} increases {ability.value} by a fixed amount the sheet "
                "records no increase for, and the Rules Package types none to "
                "record"
            )
    score: int = getattr(state.ability_scores, ability.value)
    applied: list[tuple[int, str, int]] = []  # (cap, source, amount)
    groups = _adjustment_groups(state.ability_adjustments or ())
    _bind_to_earned(index, state, classes, groups)
    for adjustments in groups.values():
        source = adjustments[0].source
        _linked(state, source)
        rule = _increase_rule(index, state, classes, source)
        amounts = tuple(sorted((a.amount for a in adjustments), reverse=True))
        if amounts not in rule.patterns:
            raise _invalid(
                f"{_where(source)}: increases {list(amounts)} are not one of its "
                f"patterns {sorted(list(p) for p in rule.patterns)}"
            )
        abilities = [a.ability for a in adjustments]
        selected = _selected(state, source, "ability")
        if selected is not None and selected != {a.value for a in abilities}:
            raise _invalid(
                f"{_where(source)}: increases to "
                f"{sorted(a.value for a in abilities)} disagree with choice "
                f"{source.choice_id!r}, which selected {sorted(selected)}"
            )
        if rule.distinct and len(set(abilities)) != len(abilities):
            raise _invalid(
                f"{_where(source)}: the increases must be to different abilities"
            )
        for a in adjustments:
            if not rule.any_ability and a.ability not in rule.abilities:
                raise _invalid(f"{_where(source)} cannot increase {a.ability.value}")
            if a.maximum is not None and a.maximum != rule.maximum:
                raise _invalid(
                    f"{_where(source)}: recorded maximum {a.maximum} differs from "
                    f"the source's {rule.maximum}"
                )
            if a.ability is ability:
                applied.append((rule.maximum, _where(source), a.amount))
    return _order_independent(score, applied, ability), tuple(w for _, w, _ in applied)


def _order_independent(
    base: int, applied: list[tuple[int, str, int]], ability: AbilityScore
) -> int:
    """The score after *applied* increases, when it does not depend on the
    order they were gained in; a refusal when it does.

    Each increase raises the score but not past its own cap. Within one cap the
    order cannot matter; across caps it can (a +1 to 30 before or after a +2
    to 20, from 19). CRD Issue 2b records no acquisition order, so the result
    is taken only if every order of the cap groups agrees.
    """
    by_cap: dict[int, int] = defaultdict(int)
    for cap, _, amount in applied:
        by_cap[cap] += amount
    results = set()
    for order in permutations(sorted(by_cap)):
        score = base
        for cap in order:
            score = max(score, min(score + by_cap[cap], cap))
        results.add(score)
    if len(results) != 1:
        raise AdjudicationRefusal(
            RefusalKind.MISSING_STATE,
            f"{ability.value}: the increases' caps make the score depend on the "
            f"order they were gained ({sorted(results)}), which is not recorded",
        )
    return results.pop()


def _adjustment_groups(
    adjustments: Iterable[AbilityAdjustment],
) -> dict[tuple[str, str | None, str | None], list[AbilityAdjustment]]:
    """One group per increase taken: a source, and its linked choice."""
    groups: dict[tuple[str, str | None, str | None], list[AbilityAdjustment]] = (
        defaultdict(list)
    )
    for a in adjustments:
        if a.amount <= 0:
            raise AdjudicationRefusal(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"{_where(a.source)}: an ability decrease is not executable here",
            )
        s = a.source
        groups[(s.record_key, s.component_key, s.choice_id)].append(a)
    return groups


def _bind_to_earned(
    index: AuthorityIndex,
    state: Dnd5eCharacterState,
    classes: _Classes,
    groups: dict[tuple[str, str | None, str | None], list[AbilityAdjustment]],
) -> None:
    """Each increase group is one earned increase. A source earns one per
    valid selection of a feat (and the group must cite that selection's
    choice), and one for any other held source; no earned increase is taken
    twice under different choice ids."""
    by_source: dict[tuple[str, str | None], list[str | None]] = defaultdict(list)
    for record, component, choice_id in groups:
        by_source[(record, component)].append(choice_id)
    for (record, component), choice_ids in by_source.items():
        source = GrantSource(record_key=record, component_key=component)
        earned = _instances(index, state, classes, source)
        if len(choice_ids) > earned:
            raise _invalid(
                f"{_where(source)} was earned {earned} time(s); the character "
                f"records {len(choice_ids)} increases from it"
            )
        selections = [f for f in state.feats or () if f.feat_record_key == record]
        if not selections:
            continue
        used: set[int] = set()
        for choice_id in choice_ids:
            owner = next(
                (
                    i
                    for i, sel in enumerate(selections)
                    if i not in used
                    and (
                        choice_id in sel.choice_ids
                        or (choice_id is None and len(selections) == 1)
                    )
                ),
                None,
            )
            if owner is None:
                raise _invalid(
                    f"{_where(source)}: increase {choice_id!r} cites no selection "
                    f"of {record} it was earned by"
                )
            used.add(owner)


def _increase_rule(
    index: AuthorityIndex,
    state: Dnd5eCharacterState,
    classes: _Classes,
    source: GrantSource,
) -> _IncreaseRule:
    facts = _facts(index, source, state)
    choices = [f for f in facts if isinstance(f, AbilityIncreaseChoiceFact)]
    if len(choices) != 1:
        raise _missing(f"{_where(source)} states no single typed ability increase")
    choice = choices[0]
    _require_held(index, state, classes, source)
    patterns = choice.patterns
    distinct = bool(choice.distinct_abilities)
    maximum = choice.maximum_score
    if choice.rule is not None:
        ref = index.component(choice.rule.record_key, choice.rule.component_key)
        rules = [
            f.fact
            for f in (ref.facts if ref else ())
            if isinstance(f.fact, AbilityIncreaseRuleFact)
        ]
        if len(rules) != 1:
            raise _missing(f"{_where(source)}'s increase rule is absent")
        patterns = rules[0].patterns
        distinct = rules[0].distinct_abilities
        maximum = rules[0].maximum_score
    if not patterns or maximum is None:
        raise _missing(f"{_where(source)} states no increase pattern or maximum")
    return _IncreaseRule(
        abilities=frozenset(choice.abilities),
        any_ability=bool(choice.any_ability),
        patterns=frozenset(tuple(sorted(p, reverse=True)) for p in patterns),
        distinct=distinct,
        maximum=maximum,
    )


# ---------------------------------------------------------------------------
# Skills and Expertise
# ---------------------------------------------------------------------------


def _skill_options(
    index: AuthorityIndex,
    from_skills: tuple[Skill, ...],
    reference: ComponentReference | None,
) -> set[Skill]:
    options = set(from_skills)
    if reference is not None:
        ref = index.component(reference.record_key, reference.component_key)
        for f in ref.facts if ref else ():
            if isinstance(f.fact, SkillProficiencyChoiceFact):
                options |= set(f.fact.from_skills)
    return options


#: One pick a grant spends from a choice: the choice's key and its allowance
#: (count per earned instance, times the instances); ``None`` for a fixed grant.
_Pick = tuple[tuple[str, str | None, str], int] | None


def _pick(
    index: AuthorityIndex,
    state: Dnd5eCharacterState,
    classes: _Classes,
    source: GrantSource,
    kind: str,
    count: int,
) -> _Pick:
    allowance = count * _instances(index, state, classes, source)
    return (source.record_key, source.component_key, kind), allowance


def _skill_grant_count(
    index: AuthorityIndex,
    state: Dnd5eCharacterState,
    classes: _Classes,
    grant: SkillGrant,
) -> _Pick:
    """Validate a proficiency grant; return the pick it spends."""
    source = grant.source
    _require_selected(state, source, "skill", grant.skill.value)
    facts = _facts(index, source, state)
    for fact in facts:
        if isinstance(fact, SkillProficiencyGrantFact) and grant.skill in fact.skills:
            _require_held(index, state, classes, source)
            return None
    for fact in facts:
        if isinstance(fact, SkillProficiencyChoiceFact) and grant.skill in (
            _skill_options(index, fact.from_skills, fact.from_reference)
        ):
            e = fact.eligibility
            if e is None:
                # A subclass feature is held through its eligibility, below:
                # its record is in no class progression, so this would refuse it.
                _require_held(index, state, classes, source, context=fact.context)
            if e is not None and (
                classes.subclasses.get(e.subclass_key) != e.class_key
                or classes.levels.get(e.class_key, 0) < e.minimum_class_level
            ):
                raise _invalid(
                    f"{_where(source)} requires {e.subclass_key} at "
                    f"{e.class_key} level {e.minimum_class_level}"
                )
            return _pick(index, state, classes, source, "skill", fact.count)
        if isinstance(fact, MulticlassSkillProficiencyChoiceFact) and grant.skill in (
            _skill_options(index, fact.from_skills, fact.from_reference)
        ):
            _require_held(index, state, classes, source, multiclass=True)
            return (source.record_key, source.component_key, "multiclass"), fact.count
    granting = (
        SkillProficiencyGrantFact,
        SkillProficiencyChoiceFact,
        MulticlassSkillProficiencyChoiceFact,
    )
    if not any(isinstance(f, granting) for f in facts):
        raise _missing(f"{_where(source)} states no typed skill grant")
    raise _invalid(f"{_where(source)} does not grant {grant.skill.value}")


def _within_counts(picks: Iterable[_Pick]) -> None:
    taken: Counter[tuple[str, str | None, str]] = Counter()
    limits: dict[tuple[str, str | None, str], int] = {}
    for pick in picks:
        if pick is None:
            continue
        key, allowance = pick
        taken[key] += 1
        limits[key] = allowance
    for key, n in taken.items():
        if n > limits[key]:
            raise _invalid(
                f"{key[0]}/{key[1]} entitles {limits[key]} choice(s); the "
                f"character records {n}"
            )


def _expertise_rule(index: AuthorityIndex) -> ExpertiseRuleFact:
    component = index.component(*EXPERTISE_RULE)
    rules = [
        f.fact
        for f in (component.facts if component else ())
        if isinstance(f.fact, ExpertiseRuleFact)
    ]
    if len(rules) != 1:
        raise _missing("glossary.expertise states no typed Expertise rule")
    return rules[0]


def _check_expertise_source(
    index: AuthorityIndex,
    state: Dnd5eCharacterState,
    classes: _Classes,
    grant: SkillGrant,
    all_expert: list[SkillGrant],
) -> None:
    source = grant.source
    facts = [
        f for f in _facts(index, source, state) if isinstance(f, ExpertiseChoiceFact)
    ]
    if len(facts) != 1:
        raise _invalid(f"{_where(source)} grants no Expertise")
    fact = facts[0]
    if fact.from_skills and grant.skill not in fact.from_skills:
        raise _invalid(f"{_where(source)} cannot give Expertise in {grant.skill.value}")
    gains = _gains(index, classes, fact.gain_levels.entitlement_key)
    if gains == 0:
        raise _invalid(
            f"the character has not gained {fact.gain_levels.entitlement_key}"
        )
    taken = sum(
        1
        for g in all_expert
        if (g.source.record_key, g.source.component_key)
        == (source.record_key, source.component_key)
    )
    if taken > gains * fact.count_per_gain:
        raise _invalid(
            f"{_where(source)} entitles {gains * fact.count_per_gain} Expertise "
            f"choice(s); the character records {taken}"
        )


def skill_proficiency(
    index: AuthorityIndex, state: Dnd5eCharacterState, skill: Skill
) -> tuple[int, str | None]:
    """The proficiency-bonus multiplier for *skill* (0, 1, or Expertise's) and
    the Expertise source, after validating the grants it depends on.

    Count limits are checked across every recorded proficiency grant, since a
    choice's other picks consume the same allowance.
    """
    grants = state.skill_proficiencies or ()
    classes = _classes(state)
    plain = [g for g in grants if not g.expertise]
    expert = [g for g in grants if g.expertise]
    _proficiency_picks(index, state, classes)
    proficient = any(g.skill is skill for g in plain)
    mine = [g for g in expert if g.skill is skill]
    if not mine:
        return (1 if proficient else 0), None
    rule = _expertise_rule(index)
    if len(mine) > 1 and rule.no_duplicate:
        raise _invalid(f"{skill.value} records Expertise more than once")
    if rule.requires_skill_proficiency and not proficient:
        raise _invalid(
            f"Expertise in {skill.value} requires proficiency in it by a "
            "separate grant"
        )
    _check_expertise_source(index, state, classes, mine[0], expert)
    return rule.proficiency_bonus_multiplier, _where(mine[0].source)


# ---------------------------------------------------------------------------
# Saving throws and tools
# ---------------------------------------------------------------------------


def save_proficiency(
    index: AuthorityIndex, state: Dnd5eCharacterState, ability: AbilityScore
) -> bool:
    """Whether the character is validly proficient in *ability*'s saves."""
    classes = _classes(state)
    proficient = False
    for grant in state.saving_throw_proficiencies or ():
        facts = _facts(index, grant.source, state)
        admitted = False
        for fact in facts:
            if (
                isinstance(fact, SavingThrowProficiencyGrantFact)
                and grant.ability in fact.abilities
            ):
                _require_held(index, state, classes, grant.source, context=fact.context)
                if fact.gain_levels is not None and not _gains(
                    index, classes, fact.gain_levels.entitlement_key
                ):
                    raise _invalid(
                        "the character has not gained "
                        f"{fact.gain_levels.entitlement_key}"
                    )
                admitted = True
            if (
                isinstance(fact, MulticlassProficiencyGrantFact)
                and grant.ability in fact.saving_throws
            ):
                _require_held(index, state, classes, grant.source, multiclass=True)
                admitted = True
        if not admitted:
            granting = (SavingThrowProficiencyGrantFact, MulticlassProficiencyGrantFact)
            if not any(isinstance(f, granting) for f in facts):
                raise _missing(
                    f"{_where(grant.source)} states no typed saving-throw grant"
                )
            raise _invalid(
                f"{_where(grant.source)} does not grant {grant.ability.value} saves"
            )
        proficient |= grant.ability is ability
    return proficient


def _tool_matches(
    index: AuthorityIndex, selector: ToolSelector, record: str, component: str | None
) -> bool:
    if selector.any_tool_entry:
        return True
    if selector.tool_variants_of is not None:
        ref = selector.tool_variants_of
        return (record, component) == (ref.record_key, ref.component_key)
    if selector.tool_category is not None and component is not None:
        c = index.component(record, component)
        facts = [
            *(c.facts if c else ()),
            *(f for o in (c.options if c else ()) for f in o.facts),
        ]
        return any(
            isinstance(f.fact, ToolEntryFact)
            and f.fact.category is selector.tool_category
            for f in facts
        )
    return False


def _tool_grant_count(
    index: AuthorityIndex,
    state: Dnd5eCharacterState,
    classes: _Classes,
    grant: ToolGrant,
) -> _Pick:
    """Validate a tool grant; return the pick it spends. A skill choice that
    may be spent on tools instead (Skilled's ``or_tools``) shares one
    allowance with its skill picks."""
    source = grant.source
    target = (grant.record_key, grant.component_key)
    if failure := tool_variant_failure(index, *target, grant.variant):
        raise _invalid(failure)
    linked = _linked(state, source)
    if linked is not None and not any(
        (isinstance(s, RecordChoice) and s.record_key == grant.record_key)
        or (isinstance(s, OptionChoice) and s.option_key == grant.component_key)
        for s in linked.selected
    ):
        raise _invalid(
            f"{_where(source)} grants {target[0]}/{target[1]}, but its choice "
            f"{source.choice_id!r} did not select it"
        )
    facts = _facts(index, source, state)
    for fact in facts:
        if isinstance(fact, ToolProficiencyGrantFact) and any(
            (t.record_key, t.component_key) == target for t in fact.tools
        ):
            _require_held(index, state, classes, source, context=fact.context)
            return None
        if isinstance(fact, ToolProficiencyChoiceFact) and any(
            _tool_matches(index, s, *target) for s in fact.options
        ):
            _require_held(index, state, classes, source, context=fact.context)
            return _pick(index, state, classes, source, "tool", fact.count)
        if (
            isinstance(fact, SkillProficiencyChoiceFact)
            and fact.or_tools is not None
            and _tool_matches(index, fact.or_tools, *target)
        ):
            _require_held(index, state, classes, source, context=fact.context)
            return _pick(index, state, classes, source, "skill", fact.count)
        if isinstance(fact, MulticlassProficiencyGrantFact):
            if any((t.record_key, t.component_key) == target for t in fact.tool_grant):
                _require_held(index, state, classes, source, multiclass=True)
                return None
            if fact.tool_choice is not None and any(
                _tool_matches(index, s, *target) for s in fact.tool_choice.options
            ):
                _require_held(index, state, classes, source, multiclass=True)
                key = (source.record_key, source.component_key, "multiclass-tool")
                return key, fact.tool_choice.count
    granting = (
        ToolProficiencyGrantFact,
        ToolProficiencyChoiceFact,
        MulticlassProficiencyGrantFact,
        SkillProficiencyChoiceFact,
    )
    if not any(isinstance(f, granting) for f in facts):
        raise _missing(f"{_where(source)} states no typed tool grant")
    raise _invalid(f"{_where(source)} does not grant {target[0]}/{target[1]}")


def _proficiency_picks(
    index: AuthorityIndex, state: Dnd5eCharacterState, classes: _Classes
) -> None:
    """Validate every skill-proficiency and tool grant and their shared choice
    allowances: a choice's picks are counted across both collections."""
    _within_counts(
        [
            *(
                _skill_grant_count(index, state, classes, g)
                for g in state.skill_proficiencies or ()
                if not g.expertise
            ),
            *(
                _tool_grant_count(index, state, classes, g)
                for g in state.tool_proficiencies or ()
            ),
        ]
    )


def tool_proficiency(
    index: AuthorityIndex,
    state: Dnd5eCharacterState,
    record: str,
    component: str,
    variant: ToolVariant | None = None,
) -> bool:
    """Whether the character is validly proficient with the tool at
    (*record*, *component*) -- for a Gaming Set or Musical Instrument, with
    its kind *variant*, each kind a separate proficiency. A grant of such a
    tool that records no kind refuses: which kind it gives is unrecorded.
    Tool Expertise has no typed source and refuses."""
    classes = _classes(state)
    for grant in state.tool_proficiencies or ():
        if grant.expertise:
            raise AdjudicationRefusal(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"tool Expertise ({_where(grant.source)}) has no typed source "
                "authority",
            )
    _proficiency_picks(index, state, classes)
    mine = [
        g
        for g in state.tool_proficiencies or ()
        if (g.record_key, g.component_key) == (record, component)
    ]
    if variant is None:
        return bool(mine)
    if any(g.variant is None for g in mine):
        raise AdjudicationRefusal(
            RefusalKind.MISSING_STATE,
            f"a {record}/{component} grant records no kind; each kind is a "
            "separate proficiency",
        )
    return any(g.variant == variant for g in mine)


# ---------------------------------------------------------------------------
# Weapon proficiency and armor training
# ---------------------------------------------------------------------------


def _weapon_admitted(
    fact: object,
    grant: WeaponProficiencyGrant,
    weapon_category: WeaponCategory | None,
    weapon_properties: frozenset[WeaponProperty],
) -> bool:
    """Whether a typed weapon grant *fact* admits the recorded *grant*."""
    categories: tuple[WeaponCategory, ...] = ()
    qualified: tuple[QualifiedWeaponCategory, ...] = ()
    if isinstance(fact, WeaponProficiencyGrantFact):
        categories, qualified = fact.categories, fact.qualified
    elif isinstance(fact, (MulticlassProficiencyGrantFact, WeaponAndArmorGrantFact)):
        categories = fact.weapons.categories
    else:
        return False
    if grant.category is not None:
        return grant.category in categories
    # A grant of one weapon: its category is granted, or a qualified category
    # whose printed properties the weapon has.
    return weapon_category in categories or any(
        q.category is weapon_category and weapon_properties & set(q.with_any_property)
        for q in qualified
    )


def weapon_proficiency(
    index: AuthorityIndex,
    state: Dnd5eCharacterState,
    weapon_record: str,
    weapon_category: WeaponCategory | None,
    weapon_properties: frozenset[WeaponProperty],
) -> bool:
    """Whether the character is validly proficient with *weapon_record*.

    Every recorded weapon grant that could cover it is validated against its
    source; a grant whose source does not admit it refuses.
    """
    classes = _classes(state)
    for grant in state.weapon_proficiencies or ():
        covers = (
            grant.weapon_record_key == weapon_record
            if grant.weapon_record_key is not None
            else grant.category is weapon_category
        )
        if not covers:
            continue
        own_properties = weapon_properties if grant.weapon_record_key else frozenset()
        facts = _facts(index, grant.source, state)
        admitting = [
            f
            for f in facts
            if _weapon_admitted(f, grant, weapon_category, own_properties)
        ]
        if not admitting:
            granting = (
                WeaponProficiencyGrantFact,
                MulticlassProficiencyGrantFact,
                WeaponAndArmorGrantFact,
            )
            if not any(isinstance(f, granting) for f in facts):
                raise _missing(f"{_where(grant.source)} states no typed weapon grant")
            raise _invalid(f"{_where(grant.source)} does not grant {weapon_record}")
        fact = admitting[0]
        if isinstance(fact, MulticlassProficiencyGrantFact):
            _require_held(index, state, classes, grant.source, multiclass=True)
        elif isinstance(fact, WeaponProficiencyGrantFact):
            _require_held(index, state, classes, grant.source, context=fact.context)
        else:
            assert isinstance(fact, WeaponAndArmorGrantFact)
            _require_held(index, state, classes, grant.source)
            if not _gains(index, classes, fact.gain_levels.entitlement_key):
                raise _invalid(
                    f"the character has not gained {fact.gain_levels.entitlement_key}"
                )
        return True
    return False


def _armor_admitted(fact: object, category: ArmorCategory) -> bool:
    """Whether a typed armor grant *fact* trains *category*."""
    if isinstance(fact, ArmorTrainingGrantFact):
        armor, shields = fact.armor, fact.shields
    elif isinstance(fact, (MulticlassProficiencyGrantFact, WeaponAndArmorGrantFact)):
        armor, shields = fact.armor_training.armor, fact.armor_training.shields
    else:
        return False
    return category.value in {a.value for a in armor} or (
        category is ArmorCategory.SHIELD and shields
    )


def armor_training(
    index: AuthorityIndex, state: Dnd5eCharacterState, category: ArmorCategory
) -> bool:
    """Whether the character has valid training with *category* (Light,
    Medium, Heavy armor or Shields)."""
    classes = _classes(state)
    for grant in state.armor_training or ():
        if grant.category is not category:
            continue
        facts = _facts(index, grant.source, state)
        for fact in facts:
            if not _armor_admitted(fact, category):
                continue
            if isinstance(fact, MulticlassProficiencyGrantFact):
                _require_held(index, state, classes, grant.source, multiclass=True)
            elif isinstance(fact, ArmorTrainingGrantFact):
                _require_held(index, state, classes, grant.source, context=fact.context)
            else:
                _require_held(index, state, classes, grant.source)
            return True
        raise _invalid(
            f"{_where(grant.source)} does not grant {category.value} training"
        )
    return False


def chosen_option(
    index: AuthorityIndex, state: Dnd5eCharacterState, feature: str, option: str
) -> bool:
    """Whether the character validly chose *option* of class feature *feature*.

    State records that choice only through the option's weapon and armor
    grants. Every grant citing *option* is validated against the option's typed
    grant for *feature*, its category and the option's gain level; a grant that
    fails refuses rather than being ignored, so no unproven grant decides the
    choice.
    """
    classes = _classes(state)
    cited = False
    recorded: list[WeaponProficiencyGrant | ArmorTrainingGrant] = [
        *(state.weapon_proficiencies or ()),
        *(state.armor_training or ()),
    ]
    for grant in recorded:
        source = grant.source
        if (source.record_key, source.component_key) != (feature, option):
            continue
        where = _where(source)
        facts = [
            f
            for f in _facts(index, source, state)
            if isinstance(f, WeaponAndArmorGrantFact) and f.chosen_option_of == feature
        ]
        if not facts:
            raise _missing(f"{where} states no typed grant of a {feature} choice")
        if isinstance(grant, ArmorTrainingGrant):
            what = f"{grant.category.value} training"
            admitted = [f for f in facts if _armor_admitted(f, grant.category)]
        else:
            what = grant.weapon_record_key or str(grant.category)
            category = grant.category or _weapon_category(index, what)
            admitted = [
                f for f in facts if _weapon_admitted(f, grant, category, frozenset())
            ]
        if not admitted:
            raise _invalid(f"{where} does not grant {what}")
        _require_held(index, state, classes, source)
        gained_by = admitted[0].gain_levels.entitlement_key
        if not _gains(index, classes, gained_by):
            raise _invalid(f"the character has not gained {gained_by}")
        cited = True
    return cited


def _weapon_category(index: AuthorityIndex, weapon_record: str) -> WeaponCategory:
    weapon = index.record(weapon_record)
    categories = [
        f.fact.category
        for c in (weapon.components if weapon is not None else ())
        for f in c.facts
        if isinstance(f.fact, WeaponCategoryFact)
    ]
    if len(categories) != 1:
        raise _missing(f"{weapon_record} states no single weapon category")
    return categories[0]


def weapon_mastery(
    index: AuthorityIndex,
    state: Dnd5eCharacterState,
    weapon_record: str,
    weapon_category: WeaponCategory | None,
) -> bool:
    """Whether a validated Weapon Mastery choice lets the character use
    *weapon_record*'s mastery property.

    Each recorded choice made under a component with a typed
    ``weapon_mastery_choice`` is validated: its source feature gained, the
    choice made under the component's current schema, every selection a weapon
    record of an admitted category, and no more kinds than the class level's
    typed count. A choice that fails refuses rather than being ignored.
    """
    classes = _classes(state)
    covered = False
    for choice in state.choices or ():
        source = choice.source
        if source.component_key is None:
            continue
        component = index.component(source.record_key, source.component_key)
        rules = [
            f.fact
            for f in (component.facts if component else ())
            if isinstance(f.fact, WeaponMasteryChoiceFact)
        ]
        if component is None or not rules:
            continue
        rule = rules[0]
        where = _where(source)
        if choice.schema_id != component_schema_id(component):
            raise _invalid(f"{where}: the choice was made under another schema")
        gained_by = (
            rule.gain_levels.entitlement_key if rule.gain_levels else None
        ) or (source.record_key)
        if not _gains(index, classes, gained_by):
            raise _invalid(f"the character has not gained {gained_by}")
        level = next(
            (
                classes.levels[k]
                for k in classes.levels
                if any(e.entitlement_key == gained_by for e in index.progression(k))
            ),
            0,
        )
        allowed = max(
            (c.count for c in rule.count_by_level if c.level <= level),
            default=rule.kinds_of_weapons,
        )
        kinds = [s.record_key for s in choice.selected if isinstance(s, RecordChoice)]
        if len(kinds) != len(choice.selected) or len(set(kinds)) != len(kinds):
            raise _invalid(f"{where} selects something other than weapon kinds")
        if len(kinds) > allowed:
            raise _invalid(
                f"{where} selects {len(kinds)} weapon kinds; level {level} allows "
                f"{allowed}"
            )
        for kind in kinds:
            refusal = mastery_kind_refusal(index, rule, kind, state)
            if refusal is not None:
                raise AdjudicationRefusal(refusal.kind, f"{where}: {refusal.detail}")
        covered = covered or weapon_record in kinds
    del weapon_category
    return covered


def mastery_kind_refusal(
    index: AuthorityIndex,
    rule: WeaponMasteryChoiceFact,
    kind: str,
    state: Dnd5eCharacterState | None = None,
) -> AdjudicationRefusal | None:
    """Why *rule* does not admit the weapon kind *kind* for the character
    *state*; ``None`` when it does. The one predicate play, setup, the sheet
    and its repair, and advancement judge a kind by.

    *kind* is a weapon record of one category. A rule naming categories
    admits one of them and, when it says Melee, the bound Melee group
    (``WeaponRangeClassFact``). A rule requiring proficiency (Paladin,
    Ranger, Rogue: "kinds of weapons ... with which you have proficiency")
    admits a weapon the character is validly proficient with
    (:func:`weapon_proficiency`, whose refusal of a wrongly recorded grant
    propagates). Without a character, or with neither limit typed, the
    limit is missing authority."""
    weapon = index.record(kind)
    facts = [f.fact for c in (weapon.components if weapon else ()) for f in c.facts]
    categories = [f.category for f in facts if isinstance(f, WeaponCategoryFact)]
    if len(categories) != 1 or (
        rule.categories and categories[0] not in rule.categories
    ):
        return _invalid(f"{kind} is not an admitted weapon kind")
    if not rule.categories and not rule.requires_weapon_proficiency:
        return _missing("its kinds are limited in a way not executed here")
    if rule.melee_only:
        ranges = [f.range_class for f in facts if isinstance(f, WeaponRangeClassFact)]
        if len(ranges) != 1:
            return _missing(f"{kind} states no single Melee or Ranged group")
        if ranges[0] is not RangeClass.MELEE:
            return _invalid(f"{kind} is not a Melee weapon")
    if rule.requires_weapon_proficiency:
        if state is None:
            return _missing(
                "its kinds are the weapons a character is proficient with, and "
                "no character is judged here"
            )
        properties = frozenset(
            f.weapon_property for f in facts if isinstance(f, WeaponPropertyFact)
        )
        if not weapon_proficiency(index, state, kind, categories[0], properties):
            return _invalid(
                f"the character has no proficiency with {kind}, and these kinds "
                "are chosen from weapons it is proficient with"
            )
    return None


#: The SRD's Fighting Style feats (``feats.md``:85-107). Play asks about one
#: only where its own clause can change the roll in hand (:mod:`.attacks`,
#: :mod:`.defense`), so a held style never blocks a roll it can't change.
ARCHERY = "feats.archery"
DEFENSE = "feats.defense"
GREAT_WEAPON_FIGHTING = "feats.great_weapon_fighting"
TWO_WEAPON_FIGHTING = "feats.two_weapon_fighting"
FIGHTING_STYLE_FEATS = frozenset(
    {ARCHERY, DEFENSE, GREAT_WEAPON_FIGHTING, TWO_WEAPON_FIGHTING}
)


_StyleFact = (
    WeaponAttackRollBonusFact
    | ArmoredArmorClassBonusFact
    | DamageDieFloorFact
    | ExtraAttackAbilityDamageFact
)

#: Each style's C26 fact (schema 38), so a binding that does not type it
#: (C25) refuses where it applies.
_STYLE_FACT: dict[str, type[_StyleFact]] = {
    ARCHERY: WeaponAttackRollBonusFact,
    DEFENSE: ArmoredArmorClassBonusFact,
    GREAT_WEAPON_FIGHTING: DamageDieFloorFact,
    TWO_WEAPON_FIGHTING: ExtraAttackAbilityDamageFact,
}


def _style_value(fact: _StyleFact) -> int | None:
    """The number *fact* states when it is the clause play executes
    (``feats.md``:89, :95, :101, :107): Archery's attack bonus, Defense's AC
    bonus, Great Weapon Fighting's ``treated_as`` (Two-Weapon Fighting's is
    its presence, 1); ``None`` for any other shape."""
    if isinstance(fact, WeaponAttackRollBonusFact):
        ok = fact.range_class is RangeClass.RANGED
        return fact.bonus if ok else None
    if isinstance(fact, ArmoredArmorClassBonusFact):
        ok = set(fact.while_wearing) == set(ArmoredCategory)
        return fact.bonus if ok else None
    if isinstance(fact, DamageDieFloorFact):
        ok = (
            fact.faces_at_most == fact.treated_as - 1
            and fact.range_class is RangeClass.MELEE
            and fact.held_with_two_hands
            and set(fact.weapon_properties_any_of)
            == {WeaponProperty.TWO_HANDED, WeaponProperty.VERSATILE}
        )
        return fact.treated_as if ok else None
    of = (fact.of.record_key, fact.of.component_key)
    return 1 if of == ("equipment.weapons.light", "light") else None


def _style_typed(index: AuthorityIndex, feat: str) -> int | None:
    """*feat*'s typed value, or ``None`` while the binding types none."""
    kind = _STYLE_FACT[feat]
    record = index.record(feat)
    found = [
        f.fact
        for c in (record.components if record is not None else ())
        for f in c.facts
        if isinstance(f.fact, kind)
    ]
    if not found:
        return None
    value = _style_value(found[0]) if len(found) == 1 else None
    if value is None:
        raise _missing(
            f"{feat}'s typed {kind.FAMILY.value} is not the clause executed here"
        )
    return value


def fighting_style(
    index: AuthorityIndex, state: Dnd5eCharacterState, feat: str
) -> tuple[int, dict[str, str]] | None:
    """*feat*'s typed value when the character holds it, for a roll its
    clause applies to, with the records that value rests on certified (the
    feat; the style feature and the class whose progression grants it, or
    the feat choice's source); ``None`` when the sheet records no selection
    of it. Held through a Fighting Style feature is
    :func:`.fighting_style.held_style_feats`'s judgment; through another feat
    choice (an Ability Score Improvement's "another feat ... for which you
    qualify"), :func:`.fighting_style.held_through_feat_choices`', which
    judges the prerequisite when the feat was taken and also certifies the
    choice's source and the style feature that met it. Otherwise the generic
    feat check (:func:`_feat_entitled`) judges, and refuses a style feat by
    name. Anything those can't confirm, or a
    binding that types no value, refuses naming *feat*: never a bonus by
    assumption, never silently omitted (two picks for one feature leave
    which one the character has undetermined)."""
    from afterworlds.pipeline.rpg import fighting_style as styles

    picks = [f for f in state.feats or () if f.feat_record_key == feat]
    if not picks:
        return None
    value = _style_typed(index, feat)
    if value is None:
        raise _missing(f"{feat} applies here, and this binding types no value for it")
    features = _style_features(index)
    sources = {p.source.record_key for p in picks}
    through = styles.through_feat_choice_rests_on(index, state, feat)
    held = feat in styles.held_style_feats(index, state)
    if held or through:
        # The pick held is the one cited to a gained style feature, or the
        # one taken through another feat choice (an Ability Score
        # Improvement) after a style feature was gained; "held" rests on
        # those records and on the progressions gaining them. One value
        # either way: a feat is held once, never stacked.
        sources = sources & features if held else set(through)
        sources |= {
            cl.class_record_key
            for cl in state.classes or ()
            if any(
                e.level <= cl.level and e.entitlement_key in sources
                for e in index.progression(cl.class_record_key)
            )
            or (
                cl.subclass_record_key is not None
                and any(s.startswith(cl.subclass_record_key + ".") for s in sources)
            )
        }
    elif sources & features:
        raise _invalid(
            f"{feat} applies here, and the sheet's Fighting Style pick for it is "
            "not one the character holds; repair it on the sheet"
        )
    else:
        try:
            _feat_entitled(index, state, _classes(state), feat)
        except AdjudicationRefusal as refusal:
            raise AdjudicationRefusal(
                refusal.kind, f"{feat} applies here: {refusal.detail}"
            ) from None
    return value, {
        f"source:{key}": certify_template(index, key)
        for key in sorted({feat, *sources})
    }


def _style_features(index: AuthorityIndex) -> set[str]:
    """The records whose component types a Fighting Style feat choice."""
    return {
        key
        for key, record in index.records.items()
        for c in record.components
        for f in c.facts
        if isinstance(f.fact, FightingStyleFeatChoiceFact)
    }
