"""Armor Class and damage responses of an attack's target — CRD Issues 15c/15d.

Every number comes from the target's own exact binding and recorded state:

* a character's AC: the worn armor's typed ``armor_class_formula`` (or the
  typed ``base_armor_class`` with no armor), the Dexterity modifier within the
  formula's cap, and a held Shield's typed ``shield_bonus`` given Shield
  training. With no armor, a typed alternative base among ``ALTERNATIVE_BASES``
  (Barbarian or Monk Unarmored Defense, Draconic Resilience; the Monk's only
  without a Shield) applies when the sheet's ``base_armor_class`` records it,
  the ordinary base when it records the default, and refuses before any die
  when it records neither and the two differ (Only One Base AC: the bearer's
  choice, never made for them). An untyped Monk Unarmored Defense is inert in
  armor or behind a Shield;
* a creature's AC: its template's typed ``creature_defense``;
* damage responses: a creature template's typed, unconditional
  ``damage_response`` facts; a character's typed ``damage_response_grant``
  facts (standing, chosen option or in-light conditional; C22) and Rage's.

Anything that could change these and is not executed here refuses rather than
being ignored:
- a recorded base AC that is not a typed alternative held (Mage Armor is an
  active effect), or an untyped one;
- an active effect other than an executed Rage, or an equipped or attuned
  magic item;
- other AC contributors (:data:`ARMOR_CLASS_CONTRIBUTORS`);
- a parameterized or conditional creature defense, or a qualified response;
- untyped damage contributors (:data:`DAMAGE_CONTRIBUTORS`, working
  :data:`DAMAGE_ITEMS`, Stone's Endurance); a qualified, rest-selected,
  unrecorded-option or unstated-light grant; and a recorded character
  response or condition immunity no typed source validates.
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
    ChosenOption,
    ConditionalDefenseKind,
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
    DamageResponseGrantFact,
    DamageResponseKind,
    DamageScope,
    DamageType,
    GrantAuthority,
    Illumination,
    RecordKind,
    RollActor,
    RollContext,
    ShieldBonusFact,
    UnarmoredArmorClassFact,
)
from afterworlds.models.dnd5e_state import (
    VOCABULARIES,
    DamageResponseGrant,
    Dnd5eCharacterState,
    VocabularyChoice,
)
from afterworlds.models.dnd5e_vocabulary import ORIGIN_CHOICE_SOURCES, ArmorCategory
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    RefusalKind,
    certify_template,
    require_grant_baseline,
)
from afterworlds.pipeline.rpg.grants import (
    DEFENSE,
    fighting_style,
    gained_by,
    refuse_unchosen_subclass,
)
from afterworlds.pipeline.rpg.mastery import other_effects
from afterworlds.pipeline.rpg.open_increases import ability_score
from afterworlds.pipeline.rpg.proficiency_legality import armor_training
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.turn import (
    TurnCharacter,
    TurnCreature,
    TurnSubject,
)
from afterworlds.services.dnd5e_state.validation import ALTERNATIVE_BASES, typed_base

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
        # Cutting Words (classes.md:1700): a Reaction against a creature's
        # attack or damage roll (CRD Issue 15d AC1, #231 M1).
        "classes.bard.college_of_lore.cutting_words",
    }
)
#: Reactions to a creature's damage roll, refused where a creature rolls
#: damage against their holder (:func:`.damage.preflight`), not on a fall:
#: Cutting Words, and Retaliation (classes.md:365, Berserker 10).
CREATURE_DAMAGE_REACTIONS = frozenset(
    {
        "classes.bard.college_of_lore.cutting_words",
        "classes.barbarian.path_of_the_berserker.retaliation",
    }
)


def storms_thunder(state: Dnd5eCharacterState) -> bool:
    """A Goliath whose recorded Giant Ancestry is Storm Giant: "When you take
    damage from a creature within 60 feet of you, you can take a Reaction"
    (character-origins.md:273). Unrecorded, every damage already refuses."""
    species = state.species.record_key if state.species is not None else None
    return species == "character_origins.goliath" and "storm_giant" in _chosen(
        state, "giant_ancestry"
    )


_BASE_AC = ("play.d20_tests", "base_ac")
BARBARIAN_UNARMORED = "classes.barbarian.unarmored_defense"
MONK_UNARMORED = "classes.monk.unarmored_defense"

_ALL_DAMAGE = frozenset(DamageType)
_BPS = frozenset({DamageType.BLUDGEONING, DamageType.PIERCING, DamageType.SLASHING})

#: Class features and feats that change the damage their holder takes and
#: that no binding types, from the AC1 source scan (``classes.md``;
#: ``tests/pipeline/rpg/ac1_contributors.json``), each with the damage types
#: it can reach: where one can apply, the damage refuses before any die (#231
#: M1); a subclass feature is held from its gain level. C22 types the others
#: as ``damage_response_grant`` (:func:`grant_responses`).
DAMAGE_CONTRIBUTORS: dict[str, frozenset[DamageType]] = {
    "classes.ranger.hunter.superior_hunters_defense": _ALL_DAMAGE,  # :6764
}

#: Magic items whose wearer or holder takes less damage (``magic-items.md``
#: "Resistance"/"reduce the damage" lines): equipped, and attuned to their
#: holder where the item requires it, they refuse damage of the types they can
#: reach, before any die (#231 M1). An unequipped or unattuned item is inert.
DAMAGE_ITEMS: dict[str, frozenset[DamageType]] = {
    "magic_items.armor_of_invulnerability": _BPS,  # :802
    "magic_items.armor_of_resistance": _ALL_DAMAGE,  # :810, the GM's type
    "magic_items.armor_of_vulnerability": _BPS,  # :859
    "magic_items.belt_of_dwarvenkind": frozenset({DamageType.POISON}),  # :1126
    "magic_items.boots_of_the_winterlands": frozenset({DamageType.COLD}),  # :1217
    "magic_items.brooch_of_shielding": frozenset({DamageType.FORCE}),  # :1251
    "magic_items.cloak_of_arachnida": frozenset({DamageType.POISON}),  # :1412
    "magic_items.dragon_scale_mail": _ALL_DAMAGE,  # :1805, by its dragon
    "magic_items.frost_brand": frozenset({DamageType.FIRE}),  # :2211
    "magic_items.gloves_of_missile_snaring": _ALL_DAMAGE,  # :2264
    "magic_items.helm_of_brilliance": frozenset({DamageType.FIRE}),  # :2402
    "magic_items.ring_of_elemental_command": frozenset(
        {DamageType.LIGHTNING, DamageType.ACID, DamageType.FIRE}
    ),  # :3521-3525
    "magic_items.ring_of_resistance": _ALL_DAMAGE,  # :3614, by its gemstone
    "magic_items.shield_of_missile_attraction": _ALL_DAMAGE,  # :4048
    "magic_items.staff_of_fire": frozenset({DamageType.FIRE}),  # :4224
    "magic_items.staff_of_frost": frozenset({DamageType.COLD}),  # :4259
}
#: Every item above prints "(Requires Attunement...)" but Ring of Resistance
#: ("_Ring, Rare_", :3612): worn, it works unattuned.
_UNATTUNED_ITEMS = frozenset({"magic_items.ring_of_resistance"})
#: Items reaching only damage from an attack with a Ranged (or Thrown) weapon
#: (:2264, :4048), so neither a melee attack, a save effect nor a fall; the
#: Gloves by a Reaction (:func:`.damage.preflight`, *attack*).
MISSILE_ITEMS = frozenset(
    {
        "magic_items.gloves_of_missile_snaring",
        "magic_items.shield_of_missile_attraction",
    }
)
REACTION_ITEMS = frozenset({"magic_items.gloves_of_missile_snaring"})


def active_items(character: TurnCharacter, keys: Collection[str]) -> list[str]:
    """The record keys of *character*'s items among *keys* that work now:
    equipped, and attuned to it unless the item works unattuned."""
    return sorted(
        i.record_key
        for i in character.items
        if i.record_key in keys
        and i.equipped
        and (
            i.record_key in _UNATTUNED_ITEMS
            or i.attuned_subject_id == character.subject_id
        )
    )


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
    from afterworlds.pipeline.rpg import dodge, rage

    # Rage and Dodge (#231 M2) type nothing about Armor Class.
    done = rage.executed(character) | dodge.ids(character)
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
    # A subclass the sheet leaves unchosen could hold one (#231 AC2).
    refuse_unchosen_subclass(
        index, character.stored.state, ARMOR_CLASS_CONTRIBUTORS.__contains__
    )
    # Defense is read below, only where armor is worn. A typed defensive
    # Reaction is answered after the hit (#231 M2, :mod:`.hit_defense`).
    from afterworlds.pipeline.rpg import hit_defense

    held = _held_features(character, index) & ARMOR_CLASS_CONTRIBUTORS - {
        DEFENSE
    } - hit_defense.executable_features(character)
    armored = bool(_worn_armor(character, index))
    shielded = any(
        i.equipped and i.record_key == "equipment.armor.shield" for i in character.items
    )
    # The alternative bases held that the binding types, by record: (component,
    # fact). Typed, each is executed below; untyped, it refuses like any other.
    typed: dict[str, tuple[str, UnarmoredArmorClassFact]] = {}
    for record, component in ALTERNATIVE_BASES.values():
        fact = typed_base(index, record, component) if record in held else None
        if fact is not None:
            typed[record] = (component, fact)
    if MONK_UNARMORED not in typed and (armored or shielded):
        # "While you aren't wearing armor or wielding a Shield" (classes.md:5072):
        # inert, so it cannot block the armored or shielded Monk (#231 M1).
        held.discard(MONK_UNARMORED)
    found = sorted(held - set(typed))
    if found:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"the target's {found[0]} can change attacks against it and is not "
            "executable here",
        )
    if chosen is not None and not (
        chosen.record_key in typed
        and chosen.component_key in (None, typed[chosen.record_key][0])
    ):
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"the target's recorded base AC ({chosen.record_key}) is not "
            "executable here",
        )
    # Each typed base applies only without armor, and behind a Shield only
    # where its fact allows one (Monk: "aren't ... wielding a Shield").
    active = {
        record: entry
        for record, entry in typed.items()
        if not armored and (entry[1].shield_allowed or not shielded)
    }

    def modifier(ability: AbilityScore) -> int:
        return (ability_score(index, state, ability)[0] - 10) // 2

    # Dexterity is read only where the applied formula adds it: an open increase
    # that may raise it cannot block Heavy armor, which ignores it (#231 M1).
    worn = _worn_armor(character, index)
    if len(worn) > 1:
        raise _refuse(
            RefusalKind.INVALID_SELECTION, "the target wears more than one armor"
        )
    authorities: dict[str, str] = {}
    for record in sorted(typed):
        # Read even when armor or a Shield makes it inert: that rests on it.
        authorities[f"source:{record}"] = certify_template(index, record)
    if worn:
        record, formula = worn[0]
        # The worn armor's own record: only it, so an override of armor this
        # character does not wear leaves it playable.
        authorities[f"source:{record}"] = certify_template(index, record)
        add = modifier(AbilityScore.DEXTERITY) if formula.adds_dexterity_modifier else 0
        if formula.dexterity_maximum is not None:
            add = min(add, formula.dexterity_maximum)
        breakdown, source = {"armor_base": formula.base}, record
        # "While you're wearing Light, Medium, or Heavy armor" (feats.md:95):
        # trained or not; a Shield is not armor.
        styled = fighting_style(index, state, DEFENSE)
        if styled is not None:
            breakdown["defense"], rests_on = styled
            authorities |= rests_on
    else:
        bases = [
            f for f in facts_of(index, *_BASE_AC) if isinstance(f, BaseArmorClassFact)
        ]
        if len(bases) != 1:
            raise _refuse(RefusalKind.MISSING_AUTHORITY, "no typed base Armor Class")
        # A chosen active base replaces the ordinary one; only its own modifiers
        # are read below.
        ordinary = not (chosen is not None and chosen.record_key in active)
        add = (
            modifier(AbilityScore.DEXTERITY)
            if ordinary and bases[0].adds_dexterity_modifier
            else 0
        )
        breakdown, source = (
            {"base": bases[0].base},
            "/".join(_BASE_AC),
        )
        # Alternatives are evaluated only to settle an unmade choice: a recorded
        # one (ordinary or not) never reads a base it does not apply.
        for record, (_, fact) in sorted(active.items() if recorded is None else ()):
            value = fact.base + sum(modifier(m) for m in fact.adds_modifiers)
            if value != bases[0].base + add:
                # Only One Base AC: the bearer chooses; never picked for them.
                raise _refuse(
                    RefusalKind.MISSING_STATE,
                    f"the target's {record} and the ordinary base give "
                    "different Armor Classes, and the sheet records no choice "
                    "between them (base_armor_class)",
                )
        if chosen is not None and chosen.record_key in active:
            component, fact = active[chosen.record_key]
            breakdown = {f"{component}_base": fact.base}
            breakdown |= {
                f"{m.value}_modifier": v
                for m in fact.adds_modifiers
                if (v := modifier(m))
            }
            source, add = chosen.record_key, 0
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


def _chosen(state: Dnd5eCharacterState, vocabulary: str) -> set[str]:
    return {
        s.value
        for c in state.choices or ()
        for s in c.selected
        if isinstance(s, VocabularyChoice) and s.vocabulary == vocabulary
    }


def _species_damage(state: Dnd5eCharacterState) -> tuple[str, frozenset[DamageType]]:
    """The untyped species trait that changes the damage its holder takes,
    with the types it reaches (empty: none): Goliath Stone's Endurance, for
    a recorded Stone Giant ancestry or none recorded. The Orc's Relentless
    Endurance is judged at a drop to 0 (:func:`.damage.preflight`)."""
    species = state.species.record_key if state.species is not None else None
    if species == "character_origins.goliath":  # :271, Stone's Endurance
        chosen = _chosen(state, "giant_ancestry")
        stone = not chosen or "stone_giant" in chosen
        return f"{species}/giant_ancestry", _ALL_DAMAGE if stone else frozenset()
    return "", frozenset()


def refuse_damage_contributors(
    character: TurnCharacter, damage_type: DamageType
) -> None:
    """Refuse, before any die, damage of *damage_type* to *character* that an
    untyped species trait, feature or a working magic item could change (#231
    M1, AC1). Missile items are the attack's (:func:`.damage.preflight`)."""
    index = character.index
    assert index is not None
    state = character.stored.state

    def unsupported(what: str) -> AdjudicationRefusal:
        return _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"the target's {what} can change the {damage_type.value} damage it "
            "takes and is not executable here",
        )

    from afterworlds.pipeline.rpg import species_traits

    trait, types = _species_damage(state)
    # #231 M2: typed, Stone's Endurance is offered on a creature attack's hit
    # (:func:`.species_traits.hit_route`); every other damage keeps the hold.
    if damage_type in types and not species_traits.stone_answered(character):
        raise unsupported(f"species trait {trait}")
    refuse_unchosen_subclass(
        index, state, lambda k: damage_type in DAMAGE_CONTRIBUTORS.get(k, ())
    )
    held = _held_features(character, index)
    for key, reaches in sorted(DAMAGE_CONTRIBUTORS.items()):
        if key in held and damage_type in reaches:
            raise unsupported(f"feature or feat {key}")
    reaching = {k for k, v in DAMAGE_ITEMS.items() if damage_type in v}
    for item in active_items(character, reaching - MISSILE_ITEMS):
        raise unsupported(f"magic item {item}")


#: The route's light where a grant's printed degree holds (``LightLevel``):
#: Magical Darkness is Darkness. Heavily obscured states no light.
_LIT = {
    "dim": Illumination.DIM_LIGHT,
    "darkness": Illumination.DARKNESS,
    "magical_darkness": Illumination.DARKNESS,
}
#: The sheet vocabulary that records each origin choice component.
_VOCABULARY = {
    source: name
    for name, enum in VOCABULARIES.items()
    for vocabulary, source in ORIGIN_CHOICE_SOURCES.items()
    if vocabulary is enum
}


def _option(state: Dnd5eCharacterState, chosen: ChosenOption) -> bool | None:
    """Whether the sheet chose *chosen*'s option; ``None`` when it records no
    such choice (a class-side option no sheet records yet)."""
    vocabulary = _VOCABULARY.get(
        (chosen.choice.record_key, chosen.choice.component_key)
    )
    values = _chosen(state, vocabulary) if vocabulary is not None else set()
    return chosen.option in values if values else None


def _covers(fact: DamageResponseGrantFact, damage_type: DamageType) -> bool:
    if fact.scope is DamageScope.ALL:
        return damage_type not in fact.except_types
    return fact.damage_type is damage_type


def grant_responses(
    character: TurnCharacter, damage_type: DamageType, light: str | None
) -> tuple[DamageResponseKind, ...]:
    """*character*'s responses to *damage_type* from the C22 typed grants of
    its species and the features and feats it holds (``damage_response_grant``,
    #231 M1): a standing grant applies, for its recorded option only; a
    conditional one only within its printed light (*light*: the route's); a
    rest-selected one refuses, since no sheet records the selection, as does
    an option the sheet does not record or a light the route does not state."""
    index = character.index
    assert index is not None
    state = character.stored.state
    records = [state.species.record_key] if state.species is not None else []

    def covers(key: str) -> bool:
        record = index.record(key)
        return any(
            isinstance(ef.fact, DamageResponseGrantFact)
            and _covers(ef.fact, damage_type)
            for c in (record.components if record is not None else ())
            for ef in c.facts
        )

    # A subclass the sheet leaves unchosen could grant one (#231 AC2).
    refuse_unchosen_subclass(index, state, covers)
    held = sorted(_held_features(character, index))
    # A held grant an override removed leaves nothing below to certify.
    require_grant_baseline(index, records + held, ("damage_response_grant",))
    found: list[DamageResponseKind] = []
    for key in records + held:
        record = index.record(key)
        for component in record.components if record is not None else ():
            for ef in component.facts:
                fact = ef.fact
                if not isinstance(fact, DamageResponseGrantFact):
                    continue
                # Read whatever it covers, chooses or needs: the result rests
                # on it even where it does not apply, so an override refuses.
                certify_template(index, key)
                if not _covers(fact, damage_type):
                    continue
                where = f"{key}/{component.semantic_key}"

                def refused(why: str, where: str = where) -> AdjudicationRefusal:
                    return _refuse(
                        RefusalKind.UNSUPPORTED_CAPABILITY,
                        f"the target's {where} can change the {damage_type.value} "
                        f"damage it takes, and {why}",
                    )

                if ef.qualifier is not None or component.applies_when is not None:
                    raise refused("its qualified grant is not executable here")
                if fact.authority is GrantAuthority.REST_SELECTED:
                    raise refused("the sheet records no type selected at a rest")
                if fact.chosen is not None:
                    chose = _option(state, fact.chosen)
                    if chose is None:
                        choice = fact.chosen.choice
                        raise refused(
                            "the sheet records no choice of "
                            f"{choice.record_key}/{choice.component_key}"
                        )
                    if not chose:
                        continue
                if fact.authority is GrantAuthority.CONDITIONAL:
                    if light == "bright":
                        continue
                    lit = _LIT.get(light or "")
                    if lit is None:
                        raise refused(
                            "it holds only within "
                            + " or ".join(i.value for i in fact.while_in)
                            + ", and the target's light here is not stated"
                        )
                    if lit not in fact.while_in:
                        continue
                found.append(fact.response)
    return tuple(found)


def _explained(character: TurnCharacter, recorded: DamageResponseGrant) -> bool:
    """Whether a typed standing grant *character* holds from the recorded
    entry's own source states it (AC2 validates the entry against it)."""
    index = character.index
    assert index is not None
    state = character.stored.state
    source = recorded.source
    held = _held_features(character, index)
    if state.species is not None:
        held.add(state.species.record_key)
    if source.record_key not in held:
        return False
    record = index.record(source.record_key)
    return any(
        isinstance(f := ef.fact, DamageResponseGrantFact)
        and f.authority is GrantAuthority.STANDING
        and f.response is recorded.response
        and _covers(f, recorded.damage_type)
        and (f.chosen is None or _option(state, f.chosen) is True)
        for c in (record.components if record is not None else ())
        if source.component_key in (None, c.semantic_key)
        for ef in c.facts
    )


def damage_responses(
    target: TurnSubject, damage_type: DamageType, light: str | None = None
) -> tuple[DamageResponseKind, ...]:
    """The target's responses to *damage_type*: a creature's unconditional
    typed ones; a character's typed grants (:func:`grant_responses`, *light*)
    and Rage's. A conditional creature defense, a recorded response no typed
    standing grant explains, or an untyped contributor
    (:func:`refuse_damage_contributors`) refuses."""
    index = target.index
    assert index is not None
    if isinstance(target, TurnCreature):
        template = _template(target, index)
        found = []
        for f in facts_of(index, template):
            if (
                isinstance(f, CreatureConditionalDefenseFact)
                # A condition immunity changes no damage (condition_immune
                # asks about it); a selected type is one of its vocabulary.
                and f.kind is not ConditionalDefenseKind.CONDITION_IMMUNITY
                and f.damage_type in (None, damage_type)
                and (f.selection is None or damage_type in f.selection.vocabulary)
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
    from afterworlds.pipeline.rpg import rage

    assert isinstance(target, TurnCharacter)  # noqa: S101 — creatures returned
    if any(
        r.damage_type is damage_type and not _explained(target, r)
        for r in state.damage_responses or ()
    ):
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"the target's recorded {damage_type.value} damage response is not "
            "validated against its source here",
        )
    refuse_damage_contributors(target, damage_type)
    return grant_responses(target, damage_type, light) + rage.resistances(
        target, damage_type
    )


#: Class features giving their holder Immunity to a condition, untyped under
#: C24 (#231 M1): Aura of Devotion and Aura of Courage, inactive while the
#: holder is Incapacitated (classes.md:5978, :5635, :5623), and Mindless Rage
#: while raging (:361). An ally's coverage is :func:`.bystanders.condition_targets`'.
CONDITION_IMMUNITY_FEATURES: dict[str, frozenset[ConditionKind]] = {
    "classes.paladin.oath_of_devotion.aura_of_devotion": frozenset(
        {ConditionKind.CHARMED}
    ),
    "classes.paladin.aura_of_courage": frozenset({ConditionKind.FRIGHTENED}),
    "classes.barbarian.path_of_the_berserker.mindless_rage": frozenset(
        {ConditionKind.CHARMED, ConditionKind.FRIGHTENED}
    ),
}


def refuse_feature_immunity(character: TurnCharacter, condition: ConditionKind) -> None:
    """Refuse, naming it, a held feature of *character* that gives it Immunity
    to *condition* now: no binding types these, so applying the condition
    would be wrong and skipping it unproven."""
    from afterworlds.pipeline.rpg import rage
    from afterworlds.pipeline.rpg.bystanders import working
    from afterworlds.pipeline.rpg.saves import _held_keys

    assert character.index is not None  # noqa: S101 — read before any die
    raging = rage.active(character) is not None
    # A subclass the sheet leaves unchosen could hold one (#231 AC2).
    refuse_unchosen_subclass(
        character.index,
        character.stored.state,
        lambda k: condition in CONDITION_IMMUNITY_FEATURES.get(k, ())
        and (raging or k != "classes.barbarian.path_of_the_berserker.mindless_rage")
        and bool(working(character, {k})),
    )
    from afterworlds.pipeline.rpg import auras

    held = _held_keys(
        character, character.index, frozenset(CONDITION_IMMUNITY_FEATURES)
    )
    # Typed (C25 as proposed), each is executed by :func:`.auras.immune`.
    held -= auras.executable(character)
    if rage.active(character) is None:
        held.discard("classes.barbarian.path_of_the_berserker.mindless_rage")
    held = working(character, held)  # the auras are off while Incapacitated
    found = sorted(
        k for k in held if condition in CONDITION_IMMUNITY_FEATURES.get(k, ())
    )
    if found:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"the target's {', '.join(found)} gives it Immunity to the "
            f"{condition.value} condition and is not executable here",
        )


def condition_immune(target: TurnSubject, condition: ConditionKind) -> bool:
    """Whether *target* is immune to *condition*: a creature template's typed,
    unqualified immunity, or one its conditions state (Petrified: Poisoned).
    A character's recorded immunity is not validated against its source here,
    so it refuses, as does an untyped feature's
    (:func:`refuse_feature_immunity`)."""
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
    from afterworlds.pipeline.rpg import auras

    # A typed aura or Mindless Rage, its own or a covering ally's (#231 M1).
    if auras.immune(target, condition):
        return True
    if isinstance(target, TurnCreature):
        template = _template(target, index)
        facts = facts_of(index, template)
        if immune(facts):
            return True
        for f in facts:
            if (
                isinstance(f, CreatureConditionalDefenseFact)
                and f.kind is ConditionalDefenseKind.CONDITION_IMMUNITY
                and f.condition is condition
            ):
                raise _refuse(
                    RefusalKind.UNSUPPORTED_CAPABILITY,
                    f"{template} has a conditional Immunity to the "
                    f"{condition.value} condition, which is not executable here",
                )
        return False
    if condition in (target.stored.state.condition_immunities or ()):
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"the target's recorded {condition.value} immunity is not validated "
            "against its source here",
        )
    refuse_feature_immunity(target, condition)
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
