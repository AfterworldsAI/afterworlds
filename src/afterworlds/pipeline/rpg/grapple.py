"""CRD Issue 15d (#231) M2 P1-04: the Unarmed Strike's Grapple and Shove
options and ending a grapple, as a rule kernel over typed authority.

Source (``rules-glossary.md``):

* :1493 an Unarmed Strike is *"a melee attack that involves you using your
  body to damage, grapple, or shove a target within 5 feet of you"*;
* :1499 Grapple: *"The target must succeed on a Strength or Dexterity saving
  throw (it chooses which), or it has the Grappled condition. The DC for the
  saving throw and any escape attempts equals 8 plus your Strength modifier
  and Proficiency Bonus. This grapple is possible only if the target is no
  more than one size larger than you and if you have a hand free to grab
  it."*;
* :1501 Shove: *"... or you either push it 5 feet away or cause it to have
  the Prone condition. ... This shove is possible only if the target is no
  more than one size larger than you."*;
* :840 One Grapple per Hand, and :842 Ending a Grapple;
* ``classes.md``:5068 Dexterous Attacks, the Monk's Dexterity for the save DC.

Every number comes from a typed fact: the schema 40 (since C28)
``unarmed_strike_option``, ``grapple_escape`` and ``ability_substitution``
families, and the accepted C27 reach and option choice. A release that does
not type them refuses (``MISSING_AUTHORITY``); no rule value is a constant
here. Every refusal comes before any die. The live operations over this
kernel are :mod:`.grapple_ops`.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import Protocol

from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    ActionCost,
    AdvantageFact,
    AdvantageState,
    AttackReachFact,
    ComponentReference,
    ConditionEffectFact,
    ConditionEffectKind,
    ConditionKind,
    CreatureSize,
    EffectOptionChoiceFact,
    RollActor,
    RollContext,
    RollSpec,
    Skill,
)
from afterworlds.models.dnd5e_state import ConditionInstance, SubjectReference
from afterworlds.models.enums import ConditionVisibility
from afterworlds.models.rpg import HandFacts, SheetEffect
from afterworlds.pipeline.rpg import attacks
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    RefusalKind,
    certify_template,
)
from afterworlds.pipeline.rpg.checks import proficiency_bonus
from afterworlds.pipeline.rpg.conditions import cannot_act, effective
from afterworlds.pipeline.rpg.defense import condition_immune, facts_of, template
from afterworlds.pipeline.rpg.dice import DiceService
from afterworlds.pipeline.rpg.ids import new_id
from afterworlds.pipeline.rpg.mastery import reference
from afterworlds.pipeline.rpg.open_increases import ability_score
from afterworlds.pipeline.rpg.saves import PreparedSave, RolledSave
from afterworlds.pipeline.rpg.saves import prepare as prepare_save
from afterworlds.pipeline.rpg.saves import roll as roll_save
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.turn import TurnCharacter, TurnSubject

UNARMED_STRIKE = "glossary.unarmed_strike"
GRAPPLE = "grapple_option"
SHOVE = "shove_option"
GRAPPLING = "glossary.grappling"
ENDING_A_GRAPPLE = "ending_a_grapple"
ONE_GRAPPLE_PER_HAND = "one_grapple_per_hand"
MARTIAL_ARTS = "classes.monk.martial_arts"
DEXTEROUS_ATTACKS = "dexterous_attacks"
#: ``SubstitutedRoll.UNARMED_STRIKE_SAVE_DC`` (schema 40).
_SAVE_DC_ROLL = "unarmed_strike_save_dc"
_SIZES = tuple(CreatureSize)


# Schema 40's shapes, read structurally (the landed classes in
# ``representation`` satisfy them).
class SaveDcShape(Protocol):
    @property
    def base(self) -> int: ...
    @property
    def ability(self) -> AbilityScore: ...
    @property
    def plus_proficiency_bonus(self) -> bool: ...


class UnarmedStrikeOption(Protocol):
    @property
    def save_abilities(self) -> tuple[AbilityScore, ...]: ...
    @property
    def target_chooses_ability(self) -> bool: ...
    @property
    def dc(self) -> SaveDcShape: ...
    @property
    def target_max_sizes_larger(self) -> int: ...
    @property
    def requires_free_hand(self) -> bool: ...
    @property
    def dc_is_escape_dc(self) -> bool: ...
    @property
    def shove_outcomes(self) -> tuple[str, ...]: ...
    @property
    def push_ft(self) -> int | None: ...


class AbilitySubstitution(Protocol):
    @property
    def from_ability(self) -> AbilityScore: ...
    @property
    def to_ability(self) -> AbilityScore: ...
    @property
    def rolls(self) -> tuple[str, ...]: ...
    @property
    def optional(self) -> bool: ...
    @property
    def while_gate(self) -> ComponentReference | None: ...


class GrappleEscape(Protocol):
    @property
    def cost(self) -> ActionCost: ...
    @property
    def checks(self) -> tuple[RollSpec, ...]: ...
    @property
    def escape_dc_of(self) -> ComponentReference: ...
    @property
    def ends_if_grappler_incapacitated(self) -> bool: ...
    @property
    def ends_beyond_range(self) -> bool: ...
    @property
    def grappler_can_release_freely(self) -> bool: ...


def _refuse(kind: RefusalKind, detail: str) -> AdjudicationRefusal:
    return AdjudicationRefusal(kind, detail)


def _typed(index: AuthorityIndex, record: str, component: str, family: str) -> object:
    # Matched by family value: the landed schema 40 class's ``FAMILY``.
    found = [
        f
        for f in facts_of(index, record, component)
        if getattr(getattr(type(f), "FAMILY", None), "value", None) == family
    ]
    if len(found) != 1:
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY,
            f"{record}/{component} states no single typed {family} in this release",
        )
    return found[0]


def option_rule(index: AuthorityIndex, option: str) -> UnarmedStrikeOption:
    """The typed rule of the Unarmed Strike's *option*, checked against its
    own failure shape: Grapple's accepted ``condition_effect`` (Grappled) and
    escape DC, or Shove's outcomes and push."""
    choice = [
        f
        for f in facts_of(index, UNARMED_STRIKE, "effect_choice")
        if isinstance(f, EffectOptionChoiceFact)
    ]
    if len(choice) != 1:
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY, f"{UNARMED_STRIKE}'s options are not typed"
        )
    if option not in choice[0].options:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{option} is not one of {UNARMED_STRIKE}'s options",
        )
    if option not in (GRAPPLE, SHOVE):
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{UNARMED_STRIKE}/{option} is the weapon attack path's, not this kernel's",
        )
    rule: UnarmedStrikeOption = _typed(  # type: ignore[assignment]
        index, UNARMED_STRIKE, option, "unarmed_strike_option"
    )
    applies = [
        f.condition
        for f in facts_of(index, UNARMED_STRIKE, option)
        if isinstance(f, ConditionEffectFact)
        and f.effect is ConditionEffectKind.APPLIES
    ]
    grapple_shape = (
        applies == [ConditionKind.GRAPPLED]
        and rule.dc_is_escape_dc
        and not rule.shove_outcomes
        and rule.push_ft is None
    )
    shove_shape = (
        not applies
        and not rule.dc_is_escape_dc
        and bool(rule.shove_outcomes)
        and set(rule.shove_outcomes) <= {"push", "prone"}
        and (("push" in rule.shove_outcomes) == (rule.push_ft is not None))
    )
    if not (grapple_shape if option == GRAPPLE else shove_shape):
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY,
            f"{UNARMED_STRIKE}/{option} is typed in a shape this kernel does not "
            "execute",
        )
    if not rule.target_chooses_ability or not rule.save_abilities:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{UNARMED_STRIKE}/{option}: only a save the target chooses is executed",
        )
    return rule


def _reach_ft(index: AuthorityIndex) -> int:
    reach = [
        f
        for f in facts_of(index, UNARMED_STRIKE, "definition")
        if isinstance(f, AttackReachFact)
    ]
    if len(reach) != 1:
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY, f"{UNARMED_STRIKE}'s reach is not typed"
        )
    return reach[0].reach_feet


def _size(subject: TurnSubject, who: str) -> CreatureSize:
    size = attacks._size(subject)  # noqa: SLF001
    if size is None:
        raise _refuse(RefusalKind.MISSING_STATE, f"the {who}'s size is not known")
    return size


def sizes_of(subject: TurnSubject) -> tuple[CreatureSize, ...]:
    """Every size *subject* may be: its one resolved size (a character's
    recorded size, a stat block printing one), or each size a stat block
    prints ("Medium or Small"), since no creature records which it is. Empty:
    not known."""
    try:
        return (_size(subject, "subject"),)
    except AdjudicationRefusal:
        pass  # no one size: read what the stat block prints
    from afterworlds.ingestion.mechanical.representation import CreatureSizeFact
    from afterworlds.services.dnd5e_state.turn import TurnCreature

    if not isinstance(subject, TurnCreature) or subject.index is None:
        return ()
    printed = (
        s
        for f in facts_of(subject.index, template(subject))
        if isinstance(f, CreatureSizeFact)
        for s in f.sizes
    )
    return tuple(dict.fromkeys(printed))


def by_size[T](
    what: str,
    judge: Callable[[CreatureSize, CreatureSize], T],
    a: tuple[TurnSubject, str],
    b: tuple[TurnSubject, str],
) -> T:
    """*judge*'s answer for the sizes of *a* and *b* (each ``(subject,
    who)``), read across every size each may be (:func:`sizes_of`): one
    answer is the rule's, whichever printed size the creature is. Refuses
    (``MISSING_STATE``, before any die) where a size is not known, or where
    the printed sizes answer *what* differently, so the creature's actual
    size decides it and no size is assumed."""
    found = [(who, sizes_of(s)) for s, who in (a, b)]
    for who, sizes in found:
        if not sizes:
            raise _refuse(RefusalKind.MISSING_STATE, f"the {who}'s size is not known")
    answers = {judge(x, y) for x in found[0][1] for y in found[1][1]}
    if len(answers) == 1:
        return answers.pop()
    multi = [
        f"the {who}'s ({' or '.join(s.value.title() for s in sizes)})"
        for who, sizes in found
        if len(sizes) > 1
    ]
    raise _refuse(
        RefusalKind.MISSING_STATE,
        f"{what} depends on which printed size {' and '.join(multi)} is, and "
        "no size is recorded for it",
    )


def _dc_ability(
    actor: TurnCharacter,
    rule: UnarmedStrikeOption,
    dexterous: bool,
    martial_arts_gate: bool | None,
) -> tuple[AbilityScore, str]:
    """The DC's ability, and its source: the rule's own, or (*dexterous*)
    Dexterous Attacks' substitution while Martial Arts' gate holds (the Monk
    lane evaluates the gate and passes its result)."""
    if not dexterous:
        return rule.dc.ability, f"{UNARMED_STRIKE}/dc"
    index = actor.index
    assert index is not None
    if MARTIAL_ARTS not in attacks._held(index, actor.stored.state):  # noqa: SLF001
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"the character does not have {MARTIAL_ARTS}",
        )
    sub: AbilitySubstitution = _typed(  # type: ignore[assignment]
        index, MARTIAL_ARTS, DEXTEROUS_ATTACKS, "ability_substitution"
    )
    if _SAVE_DC_ROLL not in sub.rolls or sub.from_ability is not rule.dc.ability:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{MARTIAL_ARTS}/{DEXTEROUS_ATTACKS} does not substitute this save DC",
        )
    if sub.while_gate is not None:
        if martial_arts_gate is None:
            raise _refuse(
                RefusalKind.MISSING_STATE,
                f"whether {sub.while_gate.record_key}/{sub.while_gate.component_key}"
                "'s conditions hold is not established",
            )
        if not martial_arts_gate:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"{MARTIAL_ARTS}'s benefits do not apply: the character is not "
                "unarmed or wielding only Monk weapons without armor or a Shield",
            )
    return sub.to_ability, f"{MARTIAL_ARTS}/{DEXTEROUS_ATTACKS}"


def part_rules(index: AuthorityIndex) -> frozenset[str]:
    """The typed ``grapple_rule`` values of One Grapple per Hand
    (rules-glossary.md:840): ``requires_free_hand``, ``one_creature_per_part``,
    ``part_cant_target_others``; empty where the rule is prose (C27)."""
    return frozenset(
        str(getattr(f, "rule", ""))
        for f in facts_of(index, GRAPPLING, ONE_GRAPPLE_PER_HAND)
        if getattr(getattr(type(f), "FAMILY", None), "value", None) == "grapple_rule"
    )


def grapples_held(actor: TurnSubject, subjects: Iterable[TurnSubject]) -> int:
    """How many of *subjects* record a Grappled condition *actor* imposes."""
    me = reference(actor)
    return sum(
        1
        for s in subjects
        for c in s.stored.state.conditions or ()
        if c.condition is ConditionKind.GRAPPLED and c.referent == me
    )


@dataclass(frozen=True)
class PreparedOption:
    """A Grapple or Shove fully derived: every input fixed, no die rolled."""

    option: str
    rule: UnarmedStrikeOption
    dc: int
    breakdown: dict[str, int]
    dc_source: str
    save: PreparedSave
    shove_outcome: str | None
    #: Whether the target is immune to the condition a failure gives, read
    #: before the die (:func:`.defense.condition_immune` can refuse).
    immune: bool


def prepare_option(
    actor: TurnCharacter,
    target: TurnSubject,
    option: str,
    *,
    save_ability: AbilityScore | None,
    within_reach: bool | None,
    hands: HandFacts | None,
    subjects: Iterable[TurnSubject],
    shove_outcome: str | None = None,
    dexterous: bool = False,
    martial_arts_gate: bool | None = None,
) -> PreparedOption:
    """Validate a Grapple or Shove by *actor* on *target* and derive its save,
    or refuse (typed) before any die.

    The GameMaster's facts: *within_reach* (the Unarmed Strike's typed reach),
    *hands* (a free hand, for Grapple) and *subjects* (every subject in play,
    to count the grapples *actor* holds). The target's choice:
    *save_ability*. The shover's choice: *shove_outcome*. The Monk's choice:
    *dexterous*, with Martial Arts' gate result."""
    index = actor.index
    if index is None:
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY,
            "the character's exact binding authority was not resolved",
        )
    rule = option_rule(index, option)
    where = f"{UNARMED_STRIKE}/{option}"
    if target.subject_id == actor.subject_id:
        raise _refuse(RefusalKind.INVALID_SELECTION, f"{where} targets another")
    reach = _reach_ft(index)
    if within_reach is None:
        raise _refuse(
            RefusalKind.MISSING_STATE,
            f"whether the target is within {reach} feet is not established",
        )
    if not within_reach:
        raise _refuse(
            RefusalKind.INVALID_SELECTION, f"the target is not within {reach} feet"
        )
    limit = rule.target_max_sizes_larger
    if not by_size(
        f"whether {where} is possible",
        lambda theirs, mine: _SIZES.index(theirs) - _SIZES.index(mine) <= limit,
        (target, "target"),
        (actor, "character"),
    ):
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{where} is possible only against a target no more than "
            f"{rule.target_max_sizes_larger} size(s) larger",
        )
    if rule.requires_free_hand:
        if hands is None:
            raise _refuse(
                RefusalKind.MISSING_STATE, f"{where} needs the character's hand facts"
            )
        if hands.free_hands < 1:
            raise _refuse(RefusalKind.INVALID_SELECTION, f"{where} needs a free hand")
        # One Grapple per Hand (rules-glossary.md:840): each hand holds one
        # creature, so another grapple needs another free hand (*hands*, which
        # the route checks against the grapples held). Prose (C27): refused.
        if grapples_held(actor, subjects) and not {
            "requires_free_hand",
            "one_creature_per_part",
        } <= part_rules(index):
            raise _refuse(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"{GRAPPLING}/{ONE_GRAPPLE_PER_HAND}: a second grapple by the "
                "same grappler is not typed and is not executable here",
            )
    if option == SHOVE:
        if shove_outcome not in rule.shove_outcomes:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"a Shove names one of {', '.join(rule.shove_outcomes)}",
            )
    elif shove_outcome is not None:
        raise _refuse(RefusalKind.INVALID_SELECTION, "only a Shove names an outcome")
    if save_ability is None:
        raise _refuse(
            RefusalKind.MISSING_STATE, f"the target chooses its save for {where}"
        )
    if save_ability not in rule.save_abilities:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{where}'s save is one of "
            f"{', '.join(a.value for a in rule.save_abilities)}",
        )
    ability, ability_source = _dc_ability(actor, rule, dexterous, martial_arts_gate)
    score, _ = ability_score(index, actor.stored.state, ability)
    breakdown = {"base": rule.dc.base, f"{ability.value}_modifier": (score - 10) // 2}
    if rule.dc.plus_proficiency_bonus:
        level = sum(c.level for c in actor.stored.state.classes or ())
        breakdown["proficiency_bonus"] = proficiency_bonus(index, level)
    dc = sum(breakdown.values())
    imposes = frozenset(
        {ConditionKind.GRAPPLED}
        if option == GRAPPLE
        else {ConditionKind.PRONE} if shove_outcome == "prone" else set()
    )
    save = prepare_save(target, save_ability, dc, where, imposes, magical=False)
    immune = any(condition_immune(target, c) for c in imposes)
    return PreparedOption(
        option, rule, dc, breakdown, ability_source, save, shove_outcome, immune
    )


def _apply(target: TurnSubject, value: dict[str, object]) -> SheetEffect:
    return SheetEffect(
        target=str(value["condition"]),
        operation="apply_condition",
        value_json=json.dumps(value),
        subject_kind=attacks.subject_key(target)[0],  # type: ignore[arg-type]
        subject_id=target.subject_id,
    )


def _clear(subject: TurnSubject, instance: ConditionInstance) -> SheetEffect:
    return SheetEffect(
        target=instance.condition.value,
        operation="clear_condition",
        value_json=json.dumps({"instance_id": instance.instance_id}),
        subject_kind=attacks.subject_key(subject)[0],  # type: ignore[arg-type]
        subject_id=subject.subject_id,
    )


def resolve_option(
    prepared: PreparedOption,
    actor: TurnCharacter,
    target: TurnSubject,
    dice: DiceService,
) -> tuple[list[SheetEffect], dict[str, object]]:
    """Roll the target's save and apply the option's failure: Grappled (its
    escape DC the option's DC), a push for #211 forced movement, or Prone."""
    saved: RolledSave = roll_save(prepared.save, dice)
    out: dict[str, object] = {
        "option": prepared.option,
        "dc": prepared.dc,
        "dc_breakdown": prepared.breakdown,
        "dc_ability_source": prepared.dc_source,
        "save": saved.provenance(),
    }
    if saved.succeeded:
        return [], {**out, "result": "resisted"}
    source = {"record_key": UNARMED_STRIKE, "component_key": prepared.option}
    if prepared.immune:
        return [], {**out, "result": "immune"}
    if prepared.option == GRAPPLE:
        value: dict[str, object] = {
            "instance_id": new_id(),
            "condition": ConditionKind.GRAPPLED.value,
            "visibility": ConditionVisibility.VISIBLE.value,
            "source": source,
            "referent": reference(actor).model_dump(mode="json"),
            "escape_dc": prepared.dc,
        }
        return [_apply(target, value)], {**out, "result": "grappled"}
    if prepared.shove_outcome == "push":
        return [], {**out, "result": "pushed", "feet": prepared.rule.push_ft}
    if any(
        c.condition is ConditionKind.PRONE for c in target.stored.state.conditions or ()
    ):
        return [], {**out, "result": "already_prone"}
    value = {
        "instance_id": new_id(),
        "condition": ConditionKind.PRONE.value,
        "visibility": ConditionVisibility.VISIBLE.value,
        "source": source,
    }
    return [_apply(target, value)], {**out, "result": "prone"}


def escape_rule(index: AuthorityIndex) -> GrappleEscape:
    rule: GrappleEscape = _typed(  # type: ignore[assignment]
        index, GRAPPLING, ENDING_A_GRAPPLE, "grapple_escape"
    )
    if (rule.escape_dc_of.record_key, rule.escape_dc_of.component_key) != (
        UNARMED_STRIKE,
        GRAPPLE,
    ):
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY,
            f"{GRAPPLING}/{ENDING_A_GRAPPLE} names an escape DC this kernel does "
            "not read",
        )
    return rule


def _grapples_by(
    subject: TurnSubject, grappler: SubjectReference
) -> list[ConditionInstance]:
    found = [
        c
        for c in subject.stored.state.conditions or ()
        if c.condition is ConditionKind.GRAPPLED and c.referent == grappler
    ]
    if not found:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "the subject is not grappled by that grappler",
        )
    return found


def _grapple_by(subject: TurnSubject, grappler: SubjectReference) -> ConditionInstance:
    """The grapple an escape ends. Held by one grappler with two hands (:840),
    each is its own grapple and escape (:842 "the grapple's escape DC"); with
    equal escape DCs which one is immaterial, so the first recorded. Unequal,
    which one the escapee attempts is unstated: refused."""
    found = _grapples_by(subject, grappler)
    if len({c.escape_dc for c in found}) > 1:
        raise _refuse(
            RefusalKind.MISSING_STATE,
            "the subject records grapples by that grappler with different "
            "escape DCs; which one it escapes is not stated",
        )
    return found[0]


@dataclass(frozen=True)
class EscapeCheck:
    """An escape attempt fully derived: the check to make, its DC and cost."""

    instance: ConditionInstance
    ability: AbilityScore
    skill: Skill
    dc: int
    cost: ActionCost


def prepare_escape(
    grappled: TurnSubject,
    grappler: SubjectReference,
    ability: AbilityScore,
    skill: Skill,
) -> EscapeCheck:
    """The Grappled creature's escape from *grappler* with its chosen check,
    or a refusal: one of the typed checks, against the escape DC recorded
    when the grapple was applied, for the typed cost."""
    index = grappled.index
    assert index is not None
    rule = escape_rule(index)
    instance = _grapple_by(grappled, grappler)
    allowed = {
        (c.ability, c.skill)
        for c in rule.checks
        if c.actor is RollActor.SUBJECT and c.context is RollContext.ABILITY_CHECK
    }
    if (ability, skill) not in allowed:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{GRAPPLING}/{ENDING_A_GRAPPLE} admits no {ability.value} "
            f"({skill.value}) check",
        )
    if instance.escape_dc is None:
        raise _refuse(RefusalKind.MISSING_STATE, "the grapple records no escape DC")
    blocked = cannot_act(grappled, rule.cost)
    if blocked is not None:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"the grappled subject can't take its {rule.cost.value} ({blocked})",
        )
    return EscapeCheck(instance, ability, skill, instance.escape_dc, rule.cost)


def _ends_grapple(fact: object) -> bool:
    """The holder's own unlimited Advantage on any ability check it makes to
    end the Grappled condition."""
    return (
        isinstance(fact, AdvantageFact)
        and fact.state is AdvantageState.ADVANTAGE
        and fact.roll.actor is RollActor.SUBJECT
        and fact.roll.context is RollContext.ABILITY_CHECK
        and fact.roll.ability is None
        and fact.roll.skill is None
        and fact.use_limit is None
        and not fact.requires_proficiencies
        and fact.attack_ability is None
        and fact.to_end_condition is ConditionKind.GRAPPLED
    )


def escape_advantage(
    character: TurnCharacter,
) -> tuple[frozenset[str], tuple[str, ...], dict[str, str]]:
    """The escape check's species Advantage (#231 M2): each trait of the
    character's species typed as Advantage on an ability check to end the
    Grappled condition (Powerful Build, ``character-origins.md``:277), with
    the species' certified authority. A trait whose ability-check Advantage
    is typed in another shape, or under a condition, stays held."""
    index, species = character.index, character.stored.state.species
    record = (
        index.record(species.record_key)
        if index is not None and species is not None
        else None
    )
    done: list[str] = []
    for component in record.components if record is not None else ():
        typed = [
            ef
            for ef in component.facts
            if isinstance(ef.fact, AdvantageFact)
            and ef.fact.roll.context is RollContext.ABILITY_CHECK
        ]
        if (
            typed
            and component.applies_when is None
            and all(ef.qualifier is None and _ends_grapple(ef.fact) for ef in typed)
        ):
            assert species is not None  # noqa: S101 - record read from it
            done.append(f"{species.record_key}/{component.semantic_key}")
    if not done:
        return frozenset(), (), {}
    assert index is not None and species is not None  # noqa: S101 - as above
    key = species.record_key
    authority = {f"species:{key}": certify_template(index, key)}
    return frozenset(done), tuple(done), authority


def escape_outcome(
    grappled: TurnSubject, check: EscapeCheck, total: int
) -> tuple[list[SheetEffect], dict[str, object]]:
    """The check's *total* against the escape DC: a success ends the
    condition on the grappled subject (its dependants cascade on clear)."""
    escaped = total >= check.dc
    effects = [_clear(grappled, check.instance)] if escaped else []
    return effects, {
        "result": "escaped" if escaped else "held",
        "total": total,
        "dc": check.dc,
    }


def release(grappled: TurnSubject, grappler: SubjectReference) -> list[SheetEffect]:
    """The grappler lets go: no action, when the typed rule says so. It
    releases the creature (:842), so every grapple it holds on it."""
    assert grappled.index is not None
    if not escape_rule(grappled.index).grappler_can_release_freely:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{GRAPPLING}/{ENDING_A_GRAPPLE} types no free release",
        )
    return [_clear(grappled, c) for c in _grapples_by(grappled, grappler)]


def automatic_ends(
    grappled: TurnSubject,
    grapplers: Iterable[TurnSubject],
    beyond_range: Mapping[str, bool],
) -> list[SheetEffect]:
    """The grapples on *grappled* that end on their own: the grappler is
    Incapacitated (recorded or implied), or the GameMaster states the distance
    exceeds the grapple's range (*beyond_range*, by grappler subject id)."""
    assert grappled.index is not None
    rule = escape_rule(grappled.index)
    by_ref = {reference(g): g for g in grapplers}
    out = []
    for c in grappled.stored.state.conditions or ():
        if c.condition is not ConditionKind.GRAPPLED:
            continue
        holder = by_ref.get(c.referent) if c.referent is not None else None
        if holder is None:
            raise _refuse(
                RefusalKind.MISSING_STATE,
                f"grapple {c.instance_id}'s grappler is unread",
            )
        assert holder.index is not None
        incapacitated = rule.ends_if_grappler_incapacitated and any(
            e.condition is ConditionKind.INCAPACITATED
            for e in effective(holder, holder.index)
        )
        if rule.ends_beyond_range and not incapacitated:
            far = beyond_range.get(str(holder.subject_id))
            if far is None:
                raise _refuse(
                    RefusalKind.MISSING_STATE,
                    "whether the grappler is beyond the grapple's range is not "
                    "established",
                )
        else:
            far = False
        if incapacitated or far:
            out.append(_clear(grappled, c))
    return out
