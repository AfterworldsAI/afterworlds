"""Armor Class and damage responses of an attack's target — CRD Issue 15c.

Every number comes from the target's own exact binding and recorded state:

* a character's AC: the worn armor's typed ``armor_class_formula`` (or the
  typed ``base_armor_class`` with no armor), the validated Dexterity modifier
  within the formula's cap, and a held Shield's typed ``shield_bonus`` when the
  character has validated Shield training (``shield_training_requirement``:
  an untrained Shield gives no AC benefit); with no armor worn, a Barbarian's
  typed ``unarmored_armor_class`` (CRD Issue 15d C19) when the sheet's
  ``base_armor_class`` records it, the ordinary base when it records the
  default, and a refusal before any die when it records neither and the two
  differ (Only One Base AC: the bearer's choice, never made for them);
* a creature's AC: its template's typed ``creature_defense``;
* damage responses: a creature template's typed, unconditional
  ``damage_response`` facts.

Anything that could change these and is not executed here refuses rather than
being ignored:
- a recorded alternative base AC other than a typed Barbarian Unarmored
  Defense (Draconic Resilience, Mage Armor), and an untyped one (Monk's
  Unarmored Defense, the Barbarian's before C19);
- an active effect or an equipped or attuned magic item;
- AC-contributing features and feats;
- a parameterized or conditional creature defense;
- a character's recorded damage response whose grant entitlement is not
  validated here.
"""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass, field, fields

from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    AdvantageFact,
    AdvantageState,
    ArmorClassFormulaFact,
    BaseArmorClassFact,
    ConditionEffectFact,
    ConditionEffectKind,
    ConditionKind,
    ContributorPredicate,
    ContributorStated,
    CreatureConditionalDefenseFact,
    CreatureDefenseFact,
    CreatureDefenseParameterizedFact,
    CreatureRollModifierFact,
    DamageResponseFact,
    DamageResponseKind,
    DamageScope,
    DamageType,
    RecordKind,
    RollActor,
    RollContext,
    ShieldBonusFact,
    UnarmoredArmorClassFact,
)
from afterworlds.models.dnd5e_state import Dnd5eCharacterState
from afterworlds.models.dnd5e_vocabulary import ArmorCategory
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    RefusalKind,
    certify_template,
)
from afterworlds.pipeline.rpg.grants import ability_score, gained_by
from afterworlds.pipeline.rpg.mastery import other_effects
from afterworlds.pipeline.rpg.proficiency_legality import armor_training
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.turn import (
    TurnCharacter,
    TurnCreature,
    TurnSubject,
)

__all__ = [
    "ARMOR_CLASS_CONTRIBUTORS",
    "ArmorClass",
    "armor_class",
    "damage_responses",
    "facts_of",
    "untrained_armor",
    "worn_training",
]

#: Features and feats that change their holder's Armor Class or the attacks
#: against them, read entry by entry from the pinned source (CRD Issue 15c
#: attack-contributor scan): Defense (+1 AC in armor), Unarmored Defense and
#: Draconic Resilience (alternative bases), Uncanny Dodge (halve an attack's
#: damage), Elusive (no Advantage against), Deflect Attacks (reduce damage),
#: Defensive Tactics. A target holding one refuses until it is executed.
ARMOR_CLASS_CONTRIBUTORS: frozenset[str] = frozenset(
    {
        "feats.defense",
        "classes.barbarian.unarmored_defense",
        "classes.monk.unarmored_defense",
        "classes.sorcerer.draconic_sorcery.draconic_resilience",
        "classes.rogue.uncanny_dodge",
        "classes.rogue.elusive",
        "classes.monk.deflect_attacks",
        "classes.ranger.hunter.defensive_tactics",
    }
)

_BASE_AC = ("play.d20_tests", "base_ac")
BARBARIAN_UNARMORED = "classes.barbarian.unarmored_defense"


def _unarmored_defense(index: AuthorityIndex) -> UnarmoredArmorClassFact | None:
    """Barbarian Unarmored Defense's one typed fact (C19), or ``None`` when it
    is not typed or a Shield ends it (not executed here), so it refuses."""
    found = [
        f
        for f in facts_of(index, BARBARIAN_UNARMORED, "unarmored_defense")
        if isinstance(f, UnarmoredArmorClassFact)
    ]
    if len(found) != 1 or not found[0].shield_allowed:
        return None
    return found[0]


def facts_of(
    index: AuthorityIndex, record: str, component: str | None = None
) -> list[object]:
    """The typed facts of a record (all components) or of one component."""
    found = index.record(record)
    if found is None:
        return []
    return [
        f.fact
        for c in found.components
        if component is None or c.semantic_key == component
        for f in c.facts
    ]


def only_in_sunlight(when: ContributorPredicate | None) -> bool:
    """Whether *when* is the stated "while in sunlight" and nothing else: the
    one stated circumstance code settles, from the sunlight determination
    made for the roll (CRD Issue 15d)."""
    return (
        when is not None
        and when.stated is ContributorStated.SUBJECT_IN_SUNLIGHT
        and all(
            getattr(when, f.name) is None for f in fields(when) if f.name != "stated"
        )
    )


def sunlight_disadvantage(fact: object, contexts: Collection[RollContext]) -> bool:
    """Whether *fact* is a creature's plain Disadvantage on its own rolls in
    *contexts* whose only condition is the stated "while in sunlight" (Sunlight
    Sensitivity, the Shadow's Sunlight Weakness, a vampire's Sunlight)."""
    if not isinstance(fact, CreatureRollModifierFact):
        return False
    effects = [
        e
        for e in fact.effects
        if e.roll.actor is RollActor.SUBJECT and e.roll.context in contexts
    ]
    return (
        bool(effects)
        and only_in_sunlight(fact.applies_when)
        and fact.skill is None
        and fact.purpose is None
        and all(
            isinstance(e, AdvantageFact)
            and e.state is AdvantageState.DISADVANTAGE
            and e.roll.ability is None
            and e.roll.skill is None
            and e.use_limit is None
            and not e.requires_proficiencies
            for e in effects
        )
    )


def turns_on_sunlight(subject: object, contexts: Collection[RollContext]) -> bool:
    """Whether *subject* is a creature whose own rolls in *contexts* its stat
    block gives Disadvantage "while in sunlight", so that such a roll needs
    its exposure determined."""
    if not isinstance(subject, TurnCreature) or subject.index is None:
        return False
    key = subject.stored.state.template_record_key
    return any(
        sunlight_disadvantage(fact, contexts) for fact in facts_of(subject.index, key)
    )


def in_sunlight(creature: TurnCreature, where: str) -> bool:
    """The sunlight determination made for *creature* in the operation being
    resolved (the GameMaster's, for where and when the roll is made, or its
    coin), or a typed refusal when the operation carries none: *where* is
    never applied or skipped on a guess, or on an earlier finding."""
    if creature.in_sunlight is None:
        raise _refuse(
            RefusalKind.MISSING_STATE,
            f"{where} applies while the creature is in sunlight, and this "
            "operation carries no sunlight determination for it",
        )
    return creature.in_sunlight


def _refuse(kind: RefusalKind, detail: str) -> AdjudicationRefusal:
    return AdjudicationRefusal(kind, detail)


@dataclass(frozen=True)
class ArmorClass:
    value: int
    source: str
    breakdown: dict[str, int] = field(default_factory=dict)
    #: Certified records the value rests on: the worn armor's and Shield's
    #: own records, the Shield training's source, Unarmored Defense.
    authorities: dict[str, str] = field(default_factory=dict)


def _training_source(
    index: AuthorityIndex, state: Dnd5eCharacterState, category: ArmorCategory
) -> dict[str, str]:
    """The certified source of the *category* training ``armor_training``
    admitted (the first grant of it): subject-specific authority outside
    any fingerprint."""
    grant = next(g for g in state.armor_training or () if g.category is category)
    key = grant.source.record_key
    return {f"source:{key}": certify_template(index, key)}


def worn_training(character: TurnCharacter, index: AuthorityIndex) -> dict[str, str]:
    """The certified sources of the training that spares *character* the
    untrained-armor penalty for each armor worn (none untrained)."""
    state = character.stored.state
    out: dict[str, str] = {}
    for _, formula in _worn_armor(character, index):
        category = ArmorCategory(formula.category.value)
        if armor_training(index, state, category):
            out |= _training_source(index, state, category)
    return out


def _held_features(character: TurnCharacter, index: AuthorityIndex) -> set[str]:
    state = character.stored.state
    held = {f.feat_record_key for f in state.feats or ()}
    for cl in state.classes or ():
        held |= {
            e.entitlement_key
            for e in index.progression(cl.class_record_key)
            if e.level <= cl.level
        }
        if cl.subclass_record_key:
            prefix = cl.subclass_record_key + "."
            held |= {
                k
                for k in index.records
                if k.startswith(prefix) and gained_by(index, k, cl.level)
            }
    return held


def untrained_armor(character: TurnCharacter, index: AuthorityIndex) -> str | None:
    """The worn armor the character lacks training with, if any."""
    state = character.stored.state
    for record, formula in _worn_armor(character, index):
        if not armor_training(index, state, ArmorCategory(formula.category.value)):
            return record
    return None


def _worn_armor(
    character: TurnCharacter, index: AuthorityIndex
) -> list[tuple[str, ArmorClassFormulaFact]]:
    worn = []
    for item in character.items:
        if not item.equipped or not item.record_key.startswith("equipment.armor."):
            continue
        formulas = [
            f
            for f in facts_of(index, item.record_key)
            if isinstance(f, ArmorClassFormulaFact)
        ]
        if formulas:
            worn.append((item.record_key, formulas[0]))
    return worn


def _character_ac(character: TurnCharacter, index: AuthorityIndex) -> ArmorClass:
    state: Dnd5eCharacterState = character.stored.state
    recorded = state.base_armor_class  # the sheet's Only One Base AC choice
    chosen = recorded.source if recorded is not None else None
    from afterworlds.pipeline.rpg import rage

    done = rage.executed(character)  # Rage types nothing about Armor Class
    unexecuted = [e for e in other_effects(character) if e.instance_id not in done]
    if unexecuted:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"the target's active effect {unexecuted[0].source.record_key} "
            "can change its Armor Class and is not executable here",
        )
    for item in character.items:
        if index.kind(item.record_key) is RecordKind.MAGIC_ITEM and (
            item.equipped or item.attuned_subject_id
        ):
            raise _refuse(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"the target's magic item {item.record_key} is not executable here",
            )
    held = _held_features(character, index) & ARMOR_CLASS_CONTRIBUTORS
    unarmored = _unarmored_defense(index) if BARBARIAN_UNARMORED in held else None
    found = sorted(held - ({BARBARIAN_UNARMORED} if unarmored else set()))
    if found:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"the target's {found[0]} can change attacks against it and is not "
            "executable here",
        )
    if chosen is not None and not (
        unarmored is not None
        and chosen.record_key == BARBARIAN_UNARMORED
        and chosen.component_key in (None, "unarmored_defense")
    ):
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"the target's recorded base AC ({chosen.record_key}) is not "
            "executable here",
        )

    def modifier(ability: AbilityScore) -> int:
        return (ability_score(index, state, ability)[0] - 10) // 2

    dex = modifier(AbilityScore.DEXTERITY)
    worn = _worn_armor(character, index)
    if len(worn) > 1:
        raise _refuse(
            RefusalKind.INVALID_SELECTION, "the target wears more than one armor"
        )
    authorities: dict[str, str] = {}
    if unarmored is not None:
        # Read even when armor makes it inert: that it is inert rests on it.
        authorities[f"source:{BARBARIAN_UNARMORED}"] = certify_template(
            index, BARBARIAN_UNARMORED
        )
    if worn:
        record, formula = worn[0]
        # The worn armor's own record: only it, so an override of armor this
        # character does not wear leaves it playable.
        authorities[f"source:{record}"] = certify_template(index, record)
        add = dex if formula.adds_dexterity_modifier else 0
        if formula.dexterity_maximum is not None:
            add = min(add, formula.dexterity_maximum)
        breakdown, source = {"armor_base": formula.base}, record
    else:
        bases = [
            f for f in facts_of(index, *_BASE_AC) if isinstance(f, BaseArmorClassFact)
        ]
        if len(bases) != 1:
            raise _refuse(RefusalKind.MISSING_AUTHORITY, "no typed base Armor Class")
        add = dex if bases[0].adds_dexterity_modifier else 0
        breakdown, source = (
            {"base": bases[0].base},
            "/".join(_BASE_AC),
        )
        if unarmored is not None:
            adds = {m: modifier(m) for m in unarmored.adds_modifiers}
            differs = unarmored.base + sum(adds.values()) != bases[0].base + add
            if recorded is None and differs:
                # Only One Base AC: the bearer chooses; never picked for them.
                raise _refuse(
                    RefusalKind.MISSING_STATE,
                    f"the target's {BARBARIAN_UNARMORED} and the ordinary base "
                    "give different Armor Classes, and the sheet records no "
                    "choice between them (base_armor_class)",
                )
        if unarmored is not None and chosen is not None:
            breakdown = {"unarmored_defense_base": unarmored.base}
            breakdown |= {f"{m.value}_modifier": v for m, v in adds.items() if v}
            source, add = BARBARIAN_UNARMORED, 0
    if add:
        breakdown["dexterity_modifier"] = add
    shields = [
        i
        for i in character.items
        if i.equipped and i.record_key == "equipment.armor.shield"
    ]
    if len(shields) > 1:
        raise _refuse(
            RefusalKind.INVALID_SELECTION, "the target holds more than one Shield"
        )
    if shields and armor_training(index, state, ArmorCategory.SHIELD):
        bonus = [
            f
            for f in facts_of(index, "equipment.armor.shield")
            if isinstance(f, ShieldBonusFact)
        ]
        if len(bonus) != 1:
            raise _refuse(RefusalKind.MISSING_AUTHORITY, "no typed Shield bonus")
        breakdown["shield"] = bonus[0].bonus
        authorities["source:equipment.armor.shield"] = certify_template(
            index, "equipment.armor.shield"
        )
        authorities |= _training_source(index, state, ArmorCategory.SHIELD)
    return ArmorClass(sum(breakdown.values()), source, breakdown, authorities)


def template(creature: TurnCreature) -> str:
    """*creature*'s template, certified under its own binding: every read of
    creature template authority goes through here (CRD Issue 15c)."""
    index = creature.index
    if index is None:
        raise _refuse(RefusalKind.MISSING_AUTHORITY, "the creature's authority")
    key = creature.stored.state.template_record_key
    certify_template(index, key)
    return key


def _template(creature: TurnCreature, index: AuthorityIndex) -> str:
    del index
    return template(creature)


def _creature_ac(creature: TurnCreature, index: AuthorityIndex) -> ArmorClass:
    template = _template(creature, index)
    if other_effects(creature):
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            "the creature's active effect can change its Armor Class and is not "
            "executable here",
        )
    facts = facts_of(index, template)
    if any(isinstance(f, CreatureDefenseParameterizedFact) for f in facts):
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{template}'s Armor Class is parameterized by its summoning and is not "
            "executable here",
        )
    defenses = [f for f in facts if isinstance(f, CreatureDefenseFact)]
    if len(defenses) != 1:
        raise _refuse(RefusalKind.MISSING_AUTHORITY, f"{template} states no single AC")
    return ArmorClass(
        defenses[0].armor_class, template, {"armor_class": defenses[0].armor_class}
    )


def armor_class(target: TurnSubject) -> ArmorClass:
    """The target's Armor Class from its own exact binding, or a refusal."""
    index = target.index
    if index is None:
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY, "the target's authority is not resolved"
        )
    if isinstance(target, TurnCreature):
        return _creature_ac(target, index)
    return _character_ac(target, index)


def damage_responses(
    target: TurnSubject, damage_type: DamageType
) -> tuple[DamageResponseKind, ...]:
    """The target's responses to *damage_type*, each unconditional; a
    conditional or unvalidated response refuses."""
    index = target.index
    assert index is not None
    if isinstance(target, TurnCreature):
        template = _template(target, index)
        found = []
        for f in facts_of(index, template):
            if isinstance(f, CreatureConditionalDefenseFact) and (
                f.damage_type in (None, damage_type)
            ):
                raise _refuse(
                    RefusalKind.UNSUPPORTED_CAPABILITY,
                    f"{template} has a conditional defense ({f.kind.value}) that can "
                    "apply to this damage and is not executable here",
                )
            if isinstance(f, DamageResponseFact):
                applies = (
                    f.scope is DamageScope.ALL and damage_type not in f.except_types
                ) or (f.scope is DamageScope.SPECIFIC and f.damage_type is damage_type)
                if not applies:
                    continue
                if f.scope is DamageScope.SPECIFIC and f.except_types:
                    raise _refuse(
                        RefusalKind.UNSUPPORTED_CAPABILITY,
                        f"{template}'s qualified {f.response.value} is not "
                        "executable here",
                    )
                found.append(f.response)
        return tuple(found)
    state = target.stored.state
    if any(r.damage_type is damage_type for r in state.damage_responses or ()):
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"the target's recorded {damage_type.value} damage response is not "
            "validated against its source here",
        )
    from afterworlds.pipeline.rpg import rage

    assert isinstance(target, TurnCharacter)  # noqa: S101 — creatures returned
    return rage.resistances(target, damage_type)


def condition_immune(target: TurnSubject, condition: ConditionKind) -> bool:
    """Whether *target* is immune to *condition*: a creature template's typed,
    unqualified immunity, or one its conditions state (Petrified: Poisoned).
    A character's recorded immunity is not validated against its source here,
    so it refuses."""
    from afterworlds.pipeline.rpg.conditions import effective

    index = target.index
    assert index is not None

    def immune(facts: list[object]) -> bool:
        return any(
            isinstance(f, ConditionEffectFact)
            and f.effect is ConditionEffectKind.IMMUNITY
            and f.condition is condition
            for f in facts
        )

    for eff in effective(target, index):
        if immune(facts_of(index, f"glossary.{eff.condition.value}")):
            return True
    if isinstance(target, TurnCreature):
        return immune(facts_of(index, _template(target, index)))
    if condition in (target.stored.state.condition_immunities or ()):
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"the target's recorded {condition.value} immunity is not validated "
            "against its source here",
        )
    return False


def template_digests(*subjects: TurnSubject) -> dict[str, str]:
    """The certified template digest of every creature among *subjects*,
    keyed ``creature:<id>``, and of the Rage feature of every character among
    them with a standing Rage, keyed ``character:<id>/<Rage>``: its Resistance
    and its Armor Class waiver (:func:`rage.executed`) are read for that
    character, so the operation rests on it and an override of it refuses.
    A character not raging reads nothing of Rage, so certifies nothing."""
    from afterworlds.pipeline.rpg import rage

    out: dict[str, str] = {}
    for subject in subjects:
        if isinstance(subject, TurnCreature):
            assert subject.index is not None
            out[f"creature:{subject.subject_id}"] = certify_template(
                subject.index, template(subject)
            )
        elif subject.index is not None and rage.active(subject) is not None:
            out[f"character:{subject.subject_id}/{rage.RAGE}"] = certify_template(
                subject.index, rage.RAGE
            )
    return out
