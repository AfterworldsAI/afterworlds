"""Weapon attacks — CRD Issue 15c.

:func:`prepare` validates a ``weapon_attack`` completely and derives every
number from exact typed authority, recorded state and the GameMaster's
approved contextual selections (OD-15c-1), before any die is rolled.
:func:`roll` rolls the attack and, on a hit, the damage; the damage's
consequences for the target are subject-addressed effects (:mod:`.damage`).

Numbers and their sources (attacker's binding unless stated):

* the weapon: a held, equipped item instance of one of the accepted weapon
  records; its typed category, range class, properties, damage and ranges;
* the ability: ``attack_roll_ability`` (Strength melee, Dexterity ranged), a
  Finesse weapon's ``attack_ability_option`` selected by the GameMaster, a
  thrown melee weapon's ``thrown_attack`` (same as melee); the score is the
  validated adjusted score (:mod:`.grants`);
* proficiency: the validated weapon grant and the typed weapon
  ``proficiency_application``, by the typed band;
* the target's AC, in the target's own binding (:mod:`.defense`), plus the
  typed cover bonus for the selected degree;
* Advantage/Disadvantage: typed condition facts on both subjects, the
  Heavy property's ability requirement, the range band, close combat for a
  ranged attack, and untrained armor; natural 1 and 20 per
  ``natural_roll_outcome``;
* damage: the weapon's dice (Versatile two-handed: its typed die), doubled
  dice on a Critical Hit (``critical_damage``), plus the ability modifier
  (``damage_roll_rule``), never below its typed minimum.

Contributors this adapter does not execute refuse (see
``ATTACK_CONTRIBUTORS`` and :mod:`.defense`): masteries are a separate
selection not yet executed here, as are ammunition expenditure, the Light
property's extra attack, and sight that needs a sense's range.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING
from uuid import UUID

from afterworlds.ingestion.mechanical.models import ComponentHandling
from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    AbilityScoreRequirementFact,
    AdvantageFact,
    AdvantageState,
    AmmunitionSupplyFact,
    ArmorTrainingPenaltyFact,
    AttackAbilityOptionFact,
    AttackMadeWith,
    AttackReachFact,
    AttackRollAbilityFact,
    AutomaticOutcomeFact,
    ConditionEffectKind,
    ConditionKind,
    ContributorPredicate,
    CoverDefensiveBonusFact,
    CreatureRollModifierFact,
    CreatureSize,
    CreatureSizeFact,
    CriticalDamageFact,
    CriticalHitChange,
    CriticalHitRuleFact,
    DamageFact,
    DamageRollRuleFact,
    DamageType,
    DiceExpression,
    DieSize,
    EffectExtensionMeans,
    EffectOptionChoiceFact,
    EntrySubject,
    FormulaAttackFact,
    FormulaTerm,
    ItemWeaponUseFact,
    LightExtraAttackFact,
    MasteryDamage,
    MasteryDamageType,
    MasteryEffectFact,
    MasteryTrigger,
    ModifierDamage,
    NaturalRollOutcomeFact,
    ProficiencyApplicationFact,
    ProficiencyKind,
    RangeBandRuleFact,
    RangeClass,
    RecordKind,
    RecurrenceBoundary,
    RollActor,
    RollContext,
    TurnWhich,
    WeaponCategory,
    WeaponCategoryFact,
    WeaponMastery,
    WeaponMasteryChoiceFact,
    WeaponMasteryFact,
    WeaponProperty,
    WeaponPropertyFact,
    WeaponRangeClassFact,
)
from afterworlds.models.dnd5e_state import (
    ActiveEffect,
    ConditionInstance,
    Dnd5eCharacterState,
    EffectEnd,
    GrantSource,
    OptionChoice,
    RecordChoice,
    SubjectReference,
    TurnBoundEnd,
    TurnCoordination,
)
from afterworlds.models.enums import ConditionVisibility, RollPurpose, RollVisibility
from afterworlds.models.rpg import (
    ConditionSourceSight,
    CreatureAttackSelection,
    DiceResult,
    HandFacts,
    RollProposal,
    SheetEffect,
    SubjectRef,
    TurnUseRef,
    WeaponAttackSelection,
)
from afterworlds.pipeline.rpg import athlete as athlete_move
from afterworlds.pipeline.rpg import (
    bystanders,
    channel_divinity,
    condition_qualifiers,
    everyday,
    fiend,
    hit_defense,
    hit_reactions,
    martial,
    open_maximum,
    orc,
    prose_holds,
    rage,
    rerolls,
    riders,
    split,
    vision,
)
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    Certificate,
    Operation,
    RefusalKind,
    certify,
    certify_template,
    governing_fingerprint,
)
from afterworlds.pipeline.rpg.checks import proficiency_bonus
from afterworlds.pipeline.rpg.conditions import d20_reduction, effective
from afterworlds.pipeline.rpg.damage import (
    DamageTaken,
    bloodied,
    knockout_rule,
    preflight,
    reaction_gone,
    take_damage,
    with_undead_fortitude,
)
from afterworlds.pipeline.rpg.damage import possible_conditions as damage_conditions
from afterworlds.pipeline.rpg.defense import (
    _chosen,
    armor_class,
    condition_immune,
    facts_of,
    template_digests,
    untrained_armor,
    worn_training,
)
from afterworlds.pipeline.rpg.defense import template as template_of
from afterworlds.pipeline.rpg.dice import (
    DecisionOption,
    DecisionRequest,
    DiceService,
    RollRequest,
    decide,
    request,
)
from afterworlds.pipeline.rpg.grants import (
    ARCHERY,
    FIGHTING_STYLE_FEATS,
    GREAT_WEAPON_FIGHTING,
    TWO_WEAPON_FIGHTING,
    fighting_style,
    gained_by,
    refuse_unchosen_subclass,
    weapon_mastery,
)
from afterworlds.pipeline.rpg.hands import check_weapon_grip
from afterworlds.pipeline.rpg.ids import new_id
from afterworlds.pipeline.rpg.mastery import (
    attack_effects,
    new_effect,
    other_effects,
    reference,
)
from afterworlds.pipeline.rpg.open_increases import ability_score
from afterworlds.pipeline.rpg.proficiency_legality import weapon_proficiency
from afterworlds.pipeline.rpg.reaction_choices import Answering
from afterworlds.pipeline.rpg.saves import PreparedSave
from afterworlds.pipeline.rpg.saves import prepare as prepare_save
from afterworlds.pipeline.rpg.saves import roll as roll_save
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.holdings import ItemInstance
from afterworlds.services.dnd5e_state.turn import (
    ITEM_QUANTITY,
    TurnCharacter,
    TurnCreature,
    TurnSubject,
)

if TYPE_CHECKING:
    from afterworlds.pipeline.rpg import grapple, species_traits
    from afterworlds.pipeline.rpg.aura_reach import Placement

__all__ = [
    "ATTACK_CONTRIBUTORS",
    "possible_conditions",
    "PreparedAttack",
    "RolledAttack",
    "ammunition_held",
    "prepare",
    "roll",
]

#: Features, feats and traits that change their holder's weapon attack or
#: damage rolls automatically, read entry by entry from the pinned source
#: (``attack-contributor-scan.txt``). Optional activations a turn must choose
#: (Reckless Attack, Brutal Strike, Steady Aim, Sacred Weapon, Frenzy,
#: Stunning Strike) cannot be selected here and so never apply. A holder of
#: one of these refuses until it is executed.
ATTACK_CONTRIBUTORS: frozenset[str] = frozenset(
    {
        "classes.fighter.champion.improved_critical",
        "classes.fighter.champion.superior_critical",
        "classes.fighter.studied_attacks",
        "classes.rogue.sneak_attack",
        "classes.ranger.hunter.hunters_prey",
        "classes.ranger.hunter.superior_hunters_prey",
        "classes.paladin.radiant_strikes",
        "classes.cleric.blessed_strikes",
        "classes.cleric.improved_blessed_strikes",
        "classes.druid.elemental_fury",
        "classes.druid.improved_elemental_fury",
        "classes.monk.martial_arts",
        "classes.monk.empowered_strikes",
        "classes.warlock.eldritch_invocation_options.pact_of_the_blade",
        "classes.warlock.eldritch_invocation_options.lifedrinker",
        "classes.warlock.eldritch_invocation_options.eldritch_smite",
        "feats.archery",
        "feats.great_weapon_fighting",
        "feats.two_weapon_fighting",
        "feats.savage_attacker",
        "feats.grappler",
        "feats.boon_of_combat_prowess",
        "feats.boon_of_irresistible_offense",
        "character_origins.goliath",
        # CRD Issue 15d AC1 (#231 M1): Luck rerolls a natural 1 on any D20
        # Test (character-origins.md:291); Stroke of Luck turns a failed one
        # into a 20 (classes.md:7050). Dark One's Blessing (:9682) is no
        # longer held holder-wide: :mod:`.fiend` refuses only a drop it cannot
        # settle and executes its typed gain (C24).
        "character_origins.halfling",
        "classes.rogue.stroke_of_luck",
        # Peerless Skill adds a Bardic Inspiration die to a failed attack roll
        # (classes.md:1710).
        "classes.bard.college_of_lore.peerless_skill",
    }
)

SNEAK_ATTACK = "classes.rogue.sneak_attack"
GOLIATH = "character_origins.goliath"
#: Giant Ancestry benefits that change no attack the Goliath makes.
_GOLIATH_ATTACKLESS = frozenset({"cloud_giant", "stone_giant", "storm_giant"})

#: Procedure components the attack implements, beyond the check procedure.
ATTACK_PROCEDURE: tuple[tuple[str, str], ...] = (
    ("play.d20_tests", "attack_ability_modifier"),
    ("play.d20_tests", "natural_1"),
    ("play.d20_tests", "natural_20"),
    ("play.damage_and_healing", "damage_rolls"),
    ("play.damage_and_healing", "critical_hits"),
    ("play.proficiency", "weapon_proficiency"),
    ("play.combat", "cover_degrees"),
    ("play.combat", "close_combat"),
    ("play.combat", "unseen_attacker"),
    ("play.combat", "unseen_target"),
    ("equipment.weapons.range", "range"),
    ("equipment.weapons.finesse", "finesse"),
    ("equipment.weapons.heavy", "heavy"),
    ("equipment.weapons.thrown", "thrown"),
    ("equipment.weapons.two_handed", "two_handed"),
    ("equipment.weapons.versatile", "versatile"),
    ("equipment.weapons.reach", "reach"),
    ("equipment.armor", "light_medium_or_heavy_armor"),
    ("equipment.armor.shield", "shield"),
    ("play.d20_tests", "base_ac"),
)

_SIGHT_LIGHT = frozenset({"bright", "dim"})
_SIGHT_CONDITIONS = frozenset({ConditionKind.INVISIBLE, ConditionKind.BLINDED})


def _refuse(kind: RefusalKind, detail: str) -> AdjudicationRefusal:
    return AdjudicationRefusal(kind, detail)


@dataclass(frozen=True)
class _Weapon:
    record: str
    category: WeaponCategory
    range_class: RangeClass
    properties: dict[WeaponProperty, WeaponPropertyFact]
    damage: DamageFact


def _weapon(index: AuthorityIndex, item: ItemInstance) -> _Weapon:
    facts = facts_of(index, item.record_key)
    used = [f for f in facts if isinstance(f, ItemWeaponUseFact)]
    if len(used) == 1 and not item.record_key.startswith("equipment.weapons."):
        # #231 M2 gear: gear typed as usable as a weapon (a Torch: a Simple
        # Melee weapon whose hit deals its typed flat damage and type).
        use = used[0]
        return _Weapon(
            record=item.record_key,
            category=use.category,
            range_class=use.range_class,
            properties={},
            damage=DamageFact(
                damage_type=use.damage_type,
                dice=None,
                flat_amount=use.on_hit_damage,
                stated_average=None,
                maximum_dice=None,
                per=None,
            ),
        )
    categories = [f for f in facts if isinstance(f, WeaponCategoryFact)]
    ranges = [f for f in facts if isinstance(f, WeaponRangeClassFact)]
    damages = [f for f in facts if isinstance(f, DamageFact)]
    if not item.record_key.startswith("equipment.weapons.") or len(categories) != 1:
        raise _refuse(
            RefusalKind.INVALID_SELECTION, f"{item.record_key} is not a weapon"
        )
    if len(ranges) != 1 or len(damages) != 1:
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY,
            f"{item.record_key} states no single range class and damage",
        )
    return _Weapon(
        record=item.record_key,
        category=categories[0].category,
        range_class=ranges[0].range_class,
        properties={
            f.weapon_property: f for f in facts if isinstance(f, WeaponPropertyFact)
        },
        damage=damages[0],
    )


UNARMED_STRIKE = "glossary.unarmed_strike"


def _shape(index: AuthorityIndex, item: ItemInstance) -> martial.WeaponShape:
    w = _weapon(index, item)
    return (
        w.category.value,
        w.range_class.value,
        frozenset(p.value for p in w.properties),
    )


def martial_arts_for(
    actor: TurnCharacter, hands: HandFacts | None, item: ItemInstance | None
) -> martial.MartialArts | None:
    """Martial Arts (#231 M2 P1-03) for an attack with *item* (``None``: an
    Unarmed Strike), its gate read from the sheet (armor, a Shield) and the
    stated hand facts (what is wielded). ``None`` where it is not gained, not
    typed or its gate is shut. A gained, typed Martial Arts with no hand facts
    while a weapon is equipped refuses: what is wielded decides the gate."""
    index = actor.index
    state = actor.stored.state
    if (
        index is None
        or martial.class_level(index, state, martial.MARTIAL_ARTS) is None
        or not martial.martial_arts_typed(index)
    ):
        return None
    weapons = [i for i in actor.items if i.record_key.startswith("equipment.weapons.")]
    if hands is None and any(i.equipped for i in weapons):
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "Martial Arts turns on what the attacker wields: state its hand facts",
        )
    by_id = {i.item_id: i for i in weapons}
    wielded = tuple(
        _shape(index, by_id[g.item_id])
        for g in (hands.held if hands is not None else ())
        if g.item_id in by_id
    )
    from afterworlds.pipeline.rpg.defense import _worn_armor

    return martial.martial_arts(
        index,
        state,
        armored=bool(_worn_armor(actor, index)),
        shielded=any(
            i.equipped and i.record_key == "equipment.armor.shield" for i in actor.items
        ),
        attack_with=None if item is None else _shape(index, item),
        wielded=wielded,
    )


@dataclass(frozen=True)
class _Unarmed:
    reach: AttackReachFact
    formula: FormulaAttackFact


def _unarmed(proposal: RollProposal, index: AuthorityIndex) -> _Unarmed:
    """An Unarmed Strike's typed attack (``glossary.unarmed_strike``, C23):
    its reach and the chosen option's formula, or a refusal. Only the Damage
    option executes here; a typed Grapple or Shove is routed before this
    (:mod:`.grapple_ops`), an untyped one held below. #231 M2: an Unarmed
    Strike is one of the Attack action's attacks, a Retaliation, an
    Opportunity Attack or (Martial Arts) a Bonus Action, as any attack."""
    sel = proposal.weapon_attack
    assert sel is not None and sel.unarmed_strike is not None  # noqa: S101
    reach = [
        f
        for f in facts_of(index, UNARMED_STRIKE, "definition")
        if isinstance(f, AttackReachFact)
    ]
    choice = [
        f
        for f in facts_of(index, UNARMED_STRIKE, "effect_choice")
        if isinstance(f, EffectOptionChoiceFact)
    ]
    if len(reach) != 1 or len(choice) != 1:
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY,
            f"{UNARMED_STRIKE}'s reach and effect options are not typed",
        )
    if sel.unarmed_strike not in choice[0].options:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{sel.unarmed_strike} is not one of {UNARMED_STRIKE}'s options",
        )
    if sel.unarmed_strike != "damage_option":
        # shortcut: Grapple's DC, save and escape and all of Shove are prose
        # in C23; held until they are typed and executed.
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{UNARMED_STRIKE}/{sel.unarmed_strike}: its save DC and effect are "
            "stated only in prose and are not executed here",
        )
    formula = [
        f
        for f in facts_of(index, UNARMED_STRIKE, "damage_option")
        if isinstance(f, FormulaAttackFact)
    ]
    if len(formula) != 1:
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY, f"{UNARMED_STRIKE}'s Damage is not typed"
        )
    if reach[0].range_class is not RangeClass.MELEE or reach[0].reach_feet != 5:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{UNARMED_STRIKE}'s typed reach is not the one this runtime executes",
        )
    if (
        sel.two_handed
        or sel.thrown
        or sel.mastery
        or sel.push_ft is not None
        or sel.cleave
        or sel.extra not in (None, "martial_arts", "flurry_of_blows")
        or sel.ammunition_item_id is not None
    ):
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "an Unarmed Strike has no grip, throw, mastery, Cleave, Light extra "
            "attack or ammunition",
        )
    return _Unarmed(reach[0], formula[0])


@dataclass(frozen=True)
class PreparedAttack:
    """A fully validated weapon attack: every input fixed, no die rolled."""

    selection: WeaponAttackSelection
    weapon: str
    target: TurnSubject
    ability: AbilityScore
    attack_modifier: int
    #: ``None`` for a weapon printing a flat amount (the Blowgun's 1).
    damage_dice: DiceExpression | None
    damage_type: DamageType
    damage_modifier: int
    minimum_damage: int
    critical_multiplier: int
    target_ac: int
    advantage_sources: tuple[str, ...]
    disadvantage_sources: tuple[str, ...]
    certificate: Certificate
    breakdown: dict[str, int] = field(default_factory=dict)
    ac_breakdown: dict[str, int] = field(default_factory=dict)
    #: Rules that make any hit a Critical Hit (Paralyzed, Unconscious).
    automatic_critical: tuple[str, ...] = ()
    #: Each creature subject's certified template digest, and the attacker's
    #: weapon-grant and worn-armor training sources (``source:``), Weapon
    #: Mastery feature (``feature:``) and a character target's Shield
    #: training source (``target_source:``) the attack rests on.
    templates: dict[str, str] = field(default_factory=dict)
    #: The attacker's mastery effects this roll spends (Sap, Vex).
    spent: tuple[SheetEffect, ...] = ()
    #: The weapon's mastery property this attack uses, if any.
    mastery: _Mastery | None = None
    #: A weapon's flat printed damage, when it prints no dice.
    flat_damage: int | None = None
    #: The ammunition fired: item, record, kind (CRD Issue 15c C7).
    ammunition: dict[str, object] | None = None
    #: A Finesse weapon's admitted abilities (CRD Issue 15b: the pre-roll
    #: Strength/Dexterity switch offers the others; the same one is used for
    #: damage). Empty for any other weapon.
    ability_options: tuple[AbilityScore, ...] = ()
    #: Whether a hit that would reduce the target to 0 Hit Points may knock
    #: it out instead (a melee attack under the typed ``knocking_out``).
    knockout_available: bool = False
    #: The attacker's standing Rage: Rage Damage and the enemy fact for its
    #: extension (CRD Issue 15d C19).
    raging: rage.AttackRage | None = None
    #: The proposal is hidden from the player: nothing may be asked after
    #: its dice (Dark One's Blessing's keep-or-take, :mod:`.fiend`).
    hidden: bool = False
    #: Other characters the GameMaster names, for whom the target is an
    #: enemy within 10 feet: they gain at its drop (:mod:`.fiend`, #231 M1).
    bystanders: tuple[TurnCharacter, ...] = ()
    #: The Fighting Style feats this attack applies (#231 M1).
    styles: tuple[str, ...] = ()
    #: Great Weapon Fighting's counted face: a lower damage die counts as it.
    damage_die_floor: int | None = None
    #: The target's Parry, asked after the die (:func:`.hit_reactions.parried`).
    parry: Answering | None = None
    #: Improved Critical's lowered threshold (#231 M2): this face or higher
    #: is a Critical Hit, which hits regardless of AC.
    critical_from: int | None = None
    #: Sneak Attack offered on a hit (#231 M2), or ``None``.
    sneak: _Sneak | None = None
    #: A Goliath's Giant Ancestry rider offered on a hit (#231 M2), or ``None``.
    giant: species_traits.Benefit | None = None
    #: Martial Arts as it applied (#231 M2 P1-03): its die, whether it was
    #: rolled in place of the normal damage, the ability used.
    martial_arts: dict[str, object] | None = None
    #: A character target's defensive Reaction (#231 M2, :mod:`.hit_defense`).
    defense: hit_defense.Plan | None = None
    #: The Monk's Flurry of Blows, Stunning Strike and Open Hand (#231 M2).
    monk: _Monk | None = None
    #: Reckless Attack, Frenzy, Steady Aim, Cunning Strike, Colossus Slayer.
    riders: _Riders | None = None
    #: Sacred Weapon on this weapon (#231 M2 Paladin, :mod:`.channel_divinity`);
    #: after a hit, its record carries the damage type chosen.
    sacred: channel_divinity.Imbued | None = None
    #: #231 M2 everyday: the attack's sight both ways (:mod:`.vision`).
    sight: dict[str, object] | None = None
    #: A Champion's Remarkable Athlete, offered on a Critical Hit (:mod:`.athlete`).
    athlete: athlete_move.Plan | None = None

    @property
    def expression(self) -> str:
        adv, dis = bool(self.advantage_sources), bool(self.disadvantage_sources)
        if adv and not dis:
            return "2d20kh1"
        if dis and not adv:
            return "2d20kl1"
        return "1d20"


@dataclass(frozen=True)
class RolledAttack:
    prepared: PreparedAttack
    raw_rolls: tuple[int, ...]
    chosen: int
    hit: bool
    critical: bool
    damage_rolls: tuple[int, ...] = ()
    damage: DamageTaken | None = None
    mastery_effects: tuple[SheetEffect, ...] = ()
    mastery_result: dict[str, object] | None = None
    #: The attacker's Rage extended by this attack roll, hit or miss.
    rage_effects: tuple[SheetEffect, ...] = ()
    rage_result: dict[str, object] | None = None
    #: Dark One's Blessing when this attack (or its Graze) dropped its
    #: target to 0 Hit Points (:mod:`.fiend`).
    blessing_effects: tuple[SheetEffect, ...] = ()
    blessing_result: dict[str, object] | None = None
    #: Bystanders' Dark One's Blessing at that drop (#231 M1).
    bystander_results: tuple[dict[str, object], ...] = ()
    #: Each damage die as counted under Great Weapon Fighting; the raw faces
    #: stay in ``damage_rolls``.
    damage_counted: tuple[int, ...] = ()
    #: Sneak Attack's dice when applied, and its offer's record (#231 M2).
    sneak_rolls: tuple[int, ...] = ()
    sneak_result: dict[str, object] | None = None
    #: Once-per-turn uses this roll took after its die (Sneak Attack's).
    turn_uses: tuple[TurnUseRef, ...] = ()
    #: The target's defensive Reaction answer (#231 M2, :mod:`.hit_defense`).
    defense: hit_defense.Answered | None = None
    #: Stunning Strike's and Open Hand's effects on this hit, and their record.
    monk_effects: tuple[SheetEffect, ...] = ()
    monk_result: dict[str, object] | None = None
    #: Giant Ancestry's rider on this hit and its record (#231 M2).
    giant_effects: tuple[SheetEffect, ...] = ()
    giant_result: dict[str, object] | None = None
    #: Frenzy's, Colossus Slayer's and Cunning Strike's on this hit (#231 M2).
    rider_effects: tuple[SheetEffect, ...] = ()
    rider_result: dict[str, object] | None = None
    #: Remarkable Athlete's move on this Critical Hit, by name (:mod:`.athlete`).
    athlete_result: dict[str, object] | None = None

    @property
    def total(self) -> int:
        return self.chosen + self.prepared.attack_modifier

    @property
    def outcome(self) -> str:
        if self.critical:
            return "critical_success"
        return "success" if self.hit else "failure"

    @property
    def effects(self) -> tuple[SheetEffect, ...]:
        own = self.damage.effects if self.damage else ()
        return (
            *self.prepared.spent,
            *own,
            *self.mastery_effects,
            *self.rage_effects,
            *self.blessing_effects,
            *(self.defense.effects if self.defense else ()),
            *self.monk_effects,
            *self.giant_effects,
            *self.rider_effects,
        )

    @property
    def reactions_taken(self) -> tuple[SubjectRef, ...]:
        """The target whose Reaction its defensive answer took (#231 M2)."""
        if self.defense is None or self.defense.reacted is None:
            return ()
        kind, sid = self.defense.reacted
        return (SubjectRef(kind=kind, subject_id=UUID(sid)),)  # type: ignore[arg-type]

    @property
    def _open_hand_pushed(self) -> bool:
        technique = (self.monk_result or {}).get("open_hand_technique")
        return isinstance(technique, dict) and technique.get("result") == "pushed"

    def provenance_json(self) -> str:
        p = self.prepared
        return json.dumps(
            {
                "operation": Operation.WEAPON_ATTACK.value,
                "weapon": p.weapon,
                "target": {
                    "kind": p.selection.target.kind,
                    "subject_id": str(p.selection.target.subject_id),
                },
                "ability": p.ability.value,
                "visible_total": p.attack_modifier,
                "breakdown": p.breakdown,
                "target_ac": p.target_ac,
                "ac_breakdown": p.ac_breakdown,
                "contextual_facts": p.selection.model_dump(
                    mode="json", exclude={"weapon_item_id", "target"}
                ),
                "advantage_sources": list(p.advantage_sources),
                "disadvantage_sources": list(p.disadvantage_sources),
                "automatic_critical": list(p.automatic_critical),
                "hit": self.hit,
                "critical": self.critical,
                "damage_rolls": list(self.damage_rolls),
                "damage": self.damage.provenance() if self.damage else None,
                "mastery": self.mastery_result,
                # Only a raging attacker's record carries it.
                **({"rage": self.rage_result} if self.rage_result else {}),
                **(
                    {"dark_ones_blessing": self.blessing_result}
                    if self.blessing_result
                    else {}
                ),
                **(
                    {"dark_ones_blessing_bystanders": list(self.bystander_results)}
                    if self.bystander_results
                    else {}
                ),
                **({"fighting_styles": list(p.styles)} if p.styles else {}),
                **({"sneak_attack": self.sneak_result} if self.sneak_result else {}),
                **({"martial_arts": p.martial_arts} if p.martial_arts else {}),
                **({"monk": self.monk_result} if self.monk_result else {}),
                # grapple_moves.kept() stages a mapped push only on this key.
                **({"result": "pushed"} if self._open_hand_pushed else {}),
                **({"giant_ancestry": self.giant_result} if self.giant_result else {}),
                **({"riders": self.rider_result} if self.rider_result else {}),
                # withdraw.withdrew() stages a mapped move only on this key.
                **(
                    {athlete_move.KEY: self.athlete_result}
                    if self.athlete_result
                    else {}
                ),
                **({"sacred_weapon": p.sacred.record} if p.sacred else {}),
                **({"sight": p.sight} if p.sight else {}),
                **(
                    {"critical_from": p.critical_from}
                    if p.critical_from is not None
                    else {}
                ),
                **(
                    {"damage_counted": list(self.damage_counted)}
                    if self.damage_counted
                    else {}
                ),
                "ammunition": p.ammunition,
                "certificate": p.certificate.as_json(),
                "templates": p.templates,
                **(
                    {"hit_defense": self.defense.record}
                    if self.defense is not None and self.defense.record is not None
                    else {}
                ),
            },
            sort_keys=True,
        )


def _most(
    proposal: RollProposal,
    actor: TurnCharacter,
    target: TurnSubject,
    unarmed: _Unarmed | None,
    dice: DiceExpression | None,
    flat: int | None,
    modifier: int,
    ability: AbilityScore,
    *,
    always: bool = False,
    sneak: _Sneak | None = None,
    rider_faces: int = 0,
) -> int | None:
    """An upper bound on the hit's damage, for a target whose held trait
    turns on it (:func:`.prose_holds.drop_sensitive`; an Orc's Relentless
    Endurance, which this route cannot offer, :func:`.orc.before_damage`;
    Split, :func:`.split.before_damage`), or *always* (Dark One's Blessing,
    :mod:`.fiend`); ``None`` otherwise. The most :func:`roll` can total (or
    a Graze, its modifier): every die at its highest face, multiplied as the
    typed Critical Hit rule multiplies them, the larger ability modifier,
    Rage's bonus, and never below the typed minimum. Split has no resolution
    backstop, so this must stay the true maximum."""
    if not (
        always
        or prose_holds.drop_sensitive(target)
        or orc.holds(target)
        or split.holds(target)
        or open_maximum.holds(target)
    ):
        return None
    assert actor.index is not None
    rule = _one(
        facts_of(actor.index, "play.damage_and_healing", "damage_rolls"),
        DamageRollRuleFact,
        "damage rolls",
    )
    critical = _one(
        facts_of(actor.index, "play.damage_and_healing", "critical_hits"),
        CriticalDamageFact,
        "critical hits",
    )
    sel = proposal.weapon_attack
    assert sel is not None
    if unarmed is not None:
        score, _ = ability_score(
            actor.index, actor.stored.state, unarmed.formula.damage_ability
        )
        modifier = max(modifier, (score - 10) // 2)
    raged = rage.for_attack(
        actor,
        ability,
        sel,
        proposal.visibility is RollVisibility.HIDDEN,
        AttackMadeWith.WEAPON if unarmed is None else AttackMadeWith.UNARMED_STRIKE,
    )
    multiplier = critical.damage_dice_multiplier
    faces = 0 if dice is None else multiplier * dice.count * int(dice.die.value[1:])
    if sneak is not None:  # Sneak Attack's dice, doubled with the rest (#231 M2)
        faces += multiplier * sneak.count * int(sneak.die[1:])
    faces += multiplier * rider_faces  # Frenzy's and Colossus Slayer's dice
    return max(
        rule.minimum_damage,
        faces
        + (dice.modifier if dice else 0)
        + (flat or 0)
        + max(0, modifier)
        + (raged.damage_bonus if raged else 0),
    )


@dataclass(frozen=True)
class _Sneak:
    """Sneak Attack offered on this attack's hit (#231 M2 P1-02): its dice,
    the once-per-turn use it takes when applied, and its standing hidden-hit
    preference."""

    count: int
    die: str
    use_key: str
    authorities: dict[str, str]
    prefers: bool


def _sneak_candidate(
    actor: TurnCharacter,
    weapon: _Weapon,
    props: dict[WeaponProperty, WeaponPropertyFact],
    proposal: RollProposal,
    coordination: TurnCoordination | None,
) -> _Sneak | None:
    """Sneak Attack for a Finesse or Ranged weapon attack, before any die:
    held refuses while the binding types it not (the C27 hold); ``None``
    when its typed weapon clause excludes this weapon or its once-per-turn
    use is spent this turn (on any creature's turn, an Opportunity Attack's
    included)."""
    assert actor.index is not None  # noqa: S101 — prepare checked
    typed = martial.sneak_attack(actor.index, actor.stored.state)
    if typed is None:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{SNEAK_ATTACK} can change this attack and is not executable here",
        )
    fact = typed.fact
    if not (
        {str(p) for p in fact.weapon_properties} & {p.value for p in props}
        or weapon.range_class.value in {str(r) for r in fact.weapon_range_classes}
    ):
        return None
    if coordination is None or coordination.active is None:
        # Once per turn needs the turn's record to tell a second use.
        raise _refuse(
            RefusalKind.MISSING_STATE,
            f"{SNEAK_ATTACK} is once per turn, and this attack is not made in a "
            "turn the coordination records",
        )
    from afterworlds.pipeline.rpg.economy import SNEAK_ATTACK_USE, _ref

    me = _ref(actor)
    if any(
        u.subject == me
        and u.key == SNEAK_ATTACK_USE
        and u.instance == coordination.active.instance
        for u in coordination.uses
    ):
        return None
    return _Sneak(
        count=typed.count,
        die=str(fact.die),
        use_key=SNEAK_ATTACK_USE,
        authorities=typed.authorities,
        prefers=actor.stored.state.sneak_attack_hidden_hit == "apply",
    )


@dataclass(frozen=True)
class _Monk:
    """A Monk's riders on this attack (#231 M2), fixed before any die:
    Flurry of Blows' Focus spent now (its first strike), Stunning Strike's
    save and Focus write applied on a hit, Open Hand's option on a hit."""

    spent: tuple[SheetEffect, ...]
    authorities: dict[str, str]
    #: Stunning Strike: the target's prepared save and the Focus write.
    stun: tuple[PreparedSave, SheetEffect] | None = None
    #: Open Hand: the option, Push's or Topple's prepared save, the chosen
    #: Push distance, and the Monk's own grapples a Push ends.
    open_hand: (
        tuple[str, PreparedSave | None, int | None, tuple[SheetEffect, ...]] | None
    ) = None


def _focus_used_now(
    actor: TurnCharacter, coordination: TurnCoordination | None, key: str
) -> int:
    """How many of *actor*'s uses keyed *key* (or ``key#n``) this turn holds."""
    from afterworlds.pipeline.rpg.economy import _ref

    if coordination is None or coordination.active is None:
        return 0
    me = _ref(actor)
    return sum(
        u.subject == me
        and u.instance == coordination.active.instance
        and (u.key == key or u.key.startswith(f"{key}#"))
        for u in coordination.uses
    )


def _monk_riders(
    sel: WeaponAttackSelection,
    actor: TurnCharacter,
    target: TurnSubject,
    unarmed: bool,
    arts: martial.MartialArts | None,
    coordination: TurnCoordination | None,
    subjects: dict[tuple[str, str], TurnSubject] | None = None,
) -> _Monk | None:
    """Flurry of Blows' Focus, Stunning Strike and Open Hand Technique for
    this attack, or refuse before any die (not gained, not typed, used this
    turn, too few Focus Points). Each is the player's, stated with it."""
    from afterworlds.pipeline.rpg.economy import FLURRY, STUNNING_STRIKE_USE

    flurrying = sel.extra == "flurry_of_blows"
    if (sel.open_hand_push_ft is None) == (sel.open_hand_technique == "push"):
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "open_hand_push_ft states how far Open Hand's Push moves the target, "
            "with open_hand_technique push only",
        )
    if not (flurrying or sel.stunning_strike or sel.open_hand_technique):
        return None
    index, state = actor.index, actor.stored.state
    assert index is not None  # noqa: S101 — prepare checked
    spent: list[SheetEffect] = []
    authorities: dict[str, str] = {}
    points = 0
    held: martial.Focus | None = None
    if flurrying:
        rule = martial.flurry(index, state)
        if rule is None:
            raise _refuse(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"{martial.MONKS_FOCUS}/flurry_of_blows is not gained or not typed "
                "under this rules release",
            )
        held = rule.focus
        if not _focus_used_now(actor, coordination, FLURRY):
            points = rule.cost  # the first strike pays for the Bonus Action
            spent.append(martial.spend_focus(actor, held, points))
    stun = None
    if sel.stunning_strike:
        stunning = martial.stunning_strike(index, state)
        if stunning is None:
            raise _refuse(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"{martial.STUNNING_STRIKE} is not gained or not typed under this "
                "rules release",
            )
        # shortcut: a Monk weapon is read through the Martial Arts gate, so
        # an armored Monk's Monk weapon is refused; widen once the gate's
        # weapon set is read apart from its armor clause.
        if not unarmed and arts is None:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "Stunning Strike follows a hit with a Monk weapon or an Unarmed Strike",
            )
        if coordination is None or coordination.active is None:
            raise _refuse(
                RefusalKind.MISSING_STATE,
                "Stunning Strike is once per turn, and this attack is not made in a "
                "turn the coordination records",
            )
        if _focus_used_now(actor, coordination, STUNNING_STRIKE_USE):
            raise _refuse(
                RefusalKind.INVALID_SELECTION, "Stunning Strike was used this turn"
            )
        held = stunning.focus
        # Written after Flurry's (if any), so the total stands.
        write = martial.spend_focus(actor, held, points + stunning.cost)
        save = prepare_save(
            target,
            AbilityScore.CONSTITUTION,
            held.dc,
            f"{martial.STUNNING_STRIKE}/stunning_strike",
            frozenset({ConditionKind.STUNNED}),
            magical=False,
        )
        prose_holds.refuse_authority(target)
        stun = (save, write)
        authorities |= stunning.authorities
    hand = None
    if sel.open_hand_technique:
        if not flurrying:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "Open Hand Technique follows a hit by Flurry of Blows",
            )
        technique = martial.open_hand(index, state)
        if technique is None or held is None:
            raise _refuse(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"{martial.OPEN_HAND} is not gained or not typed under this rules "
                "release",
            )
        option = sel.open_hand_technique
        technique_save: PreparedSave | None = None
        if option != "addle":
            ability, imposes = (
                (AbilityScore.STRENGTH, frozenset[ConditionKind]())
                if option == "push"
                else (AbilityScore.DEXTERITY, frozenset({ConditionKind.PRONE}))
            )
            technique_save = prepare_save(
                target,
                ability,
                held.dc,
                f"{martial.OPEN_HAND}/{option}",
                imposes,
                magical=False,
            )
            prose_holds.refuse_authority(target)
        feet = sel.open_hand_push_ft
        pushed_out: tuple[SheetEffect, ...] = ()
        if feet is not None:
            if feet > technique.push_ft:
                raise _refuse(
                    RefusalKind.INVALID_SELECTION,
                    f"Open Hand's Push moves the target up to {technique.push_ft} "
                    "feet",
                )
            # The grapple lane's push terms: the Monk's own grapple on the
            # target ends when the push carries it out of reach; any other
            # grapple it touches refuses before any die.
            from afterworlds.pipeline.rpg.grapple_ops import _pushed_out

            pushed_out = _pushed_out(actor, target, subjects or {}, feet)
        hand = (option, technique_save, feet, pushed_out)
        authorities |= technique.authorities
    if held is not None:
        authorities |= held.authorities
    return _Monk(tuple(spent), authorities, stun, hand)


def _end_effect(holder: TurnSubject, effect: ActiveEffect) -> SheetEffect:
    return SheetEffect(
        target=effect.source.component_key or effect.source.record_key,
        operation="end_effect",
        value_json=json.dumps({"instance_id": effect.instance_id}),
        subject_kind=subject_key(holder)[0],  # type: ignore[arg-type]
        subject_id=holder.subject_id,
    )


def _until_start_of(
    holder: TurnSubject,
    record: str,
    component: str,
    of: TurnSubject,
    coordination: TurnCoordination | None,
    part: str | None = None,
) -> SheetEffect:
    """An active effect of *record* on *holder* until the start of *of*'s
    next turn; *part* names which of a feature's effects it is."""
    ref = SubjectReference(kind=subject_key(of)[0], subject_id=of.subject_id)  # type: ignore[arg-type]
    active = coordination.active if coordination is not None else None
    effect = ActiveEffect(
        instance_id=new_id(),
        source=GrantSource(record_key=record, component_key=component),
        concentration=False,
        caster=ref,
        selections=None if part is None else (OptionChoice(option_key=part),),
        ends=EffectEnd(
            kind="special",  # type: ignore[arg-type]
            turn=TurnBoundEnd(
                boundary="start",
                of=ref,
                created_in_turn=(
                    active.instance
                    if active is not None and active.subject == ref
                    else None
                ),
            ),
        ),
    )
    return SheetEffect(
        target=component,
        operation="apply_effect",
        value_json=effect.model_dump_json(),
        subject_kind=subject_key(holder)[0],  # type: ignore[arg-type]
        subject_id=holder.subject_id,
    )


def _monk_outcome(
    prepared: PreparedAttack,
    actor: TurnCharacter,
    dice: DiceService,
    taken: DamageTaken,
    coordination: TurnCoordination | None,
) -> tuple[list[SheetEffect], dict[str, object] | None, tuple[TurnUseRef, ...]]:
    """Stunning Strike and Open Hand Technique on this hit (#231 M2)."""
    from afterworlds.pipeline.rpg.economy import STUNNING_STRIKE_USE

    monk = prepared.monk
    if monk is None or (monk.stun is None and monk.open_hand is None):
        return [], None, ()
    target = prepared.target
    alive = taken.outcome not in ("died", "died_massive_damage")
    effects: list[SheetEffect] = []
    out: dict[str, object] = {}
    uses: tuple[TurnUseRef, ...] = ()
    if monk.stun is not None:
        save, write = monk.stun
        effects.append(write)
        uses = (
            TurnUseRef(
                by=SubjectRef(kind="character", subject_id=actor.subject_id),
                key=STUNNING_STRIKE_USE,
            ),
        )
        if not alive:
            out["stunning_strike"] = {"result": "target_died"}
        else:
            saved = roll_save(save, dice)
            stunned = not saved.succeeded and not condition_immune(
                target, ConditionKind.STUNNED
            )
            if stunned:
                effects.append(
                    _condition_until(target, ConditionKind.STUNNED, actor, coordination)
                )
            else:
                effects += [
                    _until_start_of(
                        target,
                        martial.STUNNING_STRIKE,
                        "stunning_strike",
                        actor,
                        coordination,
                        part,
                    )
                    for part in (martial.SPEED_HALVED, martial.NEXT_ATTACK_ADVANTAGE)
                ]
            out["stunning_strike"] = {
                "save": saved.provenance(),
                "result": "stunned" if stunned else "speed_halved_and_advantage",
            }
    if monk.open_hand is not None:
        option, technique_save, push_ft, pushed_out = monk.open_hand
        result: dict[str, object] = {"option": option}
        if not alive:
            result["result"] = "target_died"
        elif technique_save is None:  # Addle: no Opportunity Attacks till next turn
            effects.append(
                _until_start_of(target, martial.OPEN_HAND, "addle", target, None)
            )
            result["result"] = "addled"
        else:
            saved = roll_save(technique_save, dice)
            result["save"] = saved.provenance()
            if saved.succeeded:
                result["result"] = "resisted"
            elif option == "push":
                effects += pushed_out
                result |= {
                    "result": "pushed",
                    "feet": push_ft,
                    "ended_by_push": [json.loads(e.value_json) for e in pushed_out],
                }
            elif condition_immune(target, ConditionKind.PRONE) or any(
                c.condition is ConditionKind.PRONE for c in _conditions_of(target)
            ):
                result["result"] = "no_change"
            else:
                effects.append(
                    _condition_until(target, ConditionKind.PRONE, None, None)
                )
                result["result"] = "prone"
        out["open_hand_technique"] = result
    return effects, out, uses


@dataclass(frozen=True)
class _Grab:
    """Punch and Grab's Grapple, legal before any die (#231 M2 Grappler)."""

    prepared: grapple.PreparedOption
    authorities: dict[str, str]
    #: The Sojourner's hero is the target: its save is asked on the hit.
    asks: bool
    #: Used already this turn: this hit records ``not_used``.
    used: bool


@dataclass(frozen=True)
class _Riders:
    """The attack riders fixed before any die (#231 M2, :mod:`.riders`)."""

    advantage: tuple[str, ...] = ()
    spent: tuple[SheetEffect, ...] = ()
    authorities: dict[str, str] = field(default_factory=dict)
    #: Frenzy's and Colossus Slayer's dice on a hit, each once per turn.
    frenzy: riders.Dice | None = None
    colossus: riders.Dice | None = None
    #: Cunning Strike's effect, its save prepared (Trip's), if Sneak Attack
    #: is dealt.
    cunning: tuple[riders.Cunning, PreparedSave | None] | None = None
    #: Savage Attacker offered on a weapon hit, its use unspent this turn,
    #: and the hero's standing hidden-hit preference (``use``).
    savage: bool = False
    savage_prefers: bool = False
    #: Grappler's Punch and Grab, its Grapple prepared, applied on a hit.
    grab: _Grab | None = None

    def most_faces(self) -> int:
        """The riders' dice at their highest faces, before a Critical Hit."""
        return sum(d.count * d.die for d in (self.frenzy, self.colossus) if d)


#: The uses an attack roll of the attacker's own takes (:mod:`.economy`).
_ATTACK_KEYS = (
    "glossary.attack/attack_roll#",
    "equipment.weapons.light/light",
    "equipment.weapons.nick/nick",
    "equipment.weapons.cleave/cleave",
    f"{martial.MARTIAL_ARTS}/bonus_unarmed_strike",
    f"{martial.MONKS_FOCUS}/flurry_of_blows#",
)


def _owns_turn(actor: TurnCharacter, coordination: TurnCoordination | None) -> bool:
    """Whether it is *actor*'s own turn in an encounter."""
    from afterworlds.pipeline.rpg.economy import _ref

    active = coordination.active if coordination is not None else None
    return active is not None and active.subject == _ref(actor)


def _used_now(
    actor: TurnCharacter, coordination: TurnCoordination | None, *keys: str
) -> bool:
    """Whether *actor* took a use keyed (or prefixed) by any of *keys* this
    turn."""
    from afterworlds.pipeline.rpg.economy import _ref

    if coordination is None or coordination.active is None:
        return False
    me = _ref(actor)
    return any(
        u.subject == me
        and u.instance == coordination.active.instance
        and any(u.key == k or (k.endswith("#") and u.key.startswith(k)) for k in keys)
        for u in coordination.uses
    )


def _grappled_by(target: TurnSubject, actor: TurnSubject) -> bool:
    from afterworlds.pipeline.rpg.mastery import reference

    me = reference(actor)
    return any(
        c.condition is ConditionKind.GRAPPLED and c.referent == me
        for c in _conditions_of(target)
    )


def _untyped(record: str) -> AdjudicationRefusal:
    return _refuse(
        RefusalKind.UNSUPPORTED_CAPABILITY,
        f"{record} is not gained or not typed under this rules release",
    )


def _rider_plan(
    sel: WeaponAttackSelection,
    actor: TurnCharacter,
    target: TurnSubject,
    *,
    weapon: bool,
    ability: AbilityScore,
    coordination: TurnCoordination | None,
    rage_bonus: int | None,
) -> _Riders:
    """Reckless Attack, Frenzy, Steady Aim and Colossus Slayer on this
    attack, or a refusal before any die (#231 M2). The choices are the
    attacker's, stated with it; Frenzy and Colossus Slayer are automatic."""
    from afterworlds.pipeline.rpg.economy import _ref

    index, state = actor.index, actor.stored.state
    assert index is not None  # noqa: S101 — prepare checked
    active = coordination.active if coordination is not None else None
    own_turn = active is not None and active.subject == _ref(actor)
    advantage: list[str] = []
    spent: list[SheetEffect] = []
    authorities: dict[str, str] = {}
    reckless = riders.holds(state, riders.RECKLESS)
    if sel.reckless_attack:
        rule = riders.reckless(index, state)
        if rule is None:
            raise _untyped(riders.RECKLESS)
        if (
            not own_turn
            or reckless is not None
            or _used_now(actor, coordination, *_ATTACK_KEYS)
        ):
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "Reckless Attack is decided on the first attack roll of the "
                "Barbarian's own turn",
            )
        authorities |= rule
        spent.append(
            _until_start_of(
                actor, riders.RECKLESS, "reckless_attack", actor, coordination
            )
        )
    elif reckless is not None:
        rule = riders.reckless(index, state)
        if rule is None:
            raise _untyped(riders.RECKLESS)
        authorities |= rule
    recklessly = sel.reckless_attack or reckless is not None
    if recklessly and ability is AbilityScore.STRENGTH:
        advantage.append(f"{riders.RECKLESS}/reckless_attack")
    # Attack rolls against a reckless Barbarian have Advantage, by anyone.
    if riders.holds(target.stored.state, riders.RECKLESS) is not None:
        advantage.append(f"{riders.RECKLESS}/reckless_attack")
    # Grappler's Attack Advantage (feats.md:79): against a creature Grappled
    # by this attacker, once however many of its grapples hold the target. A
    # grapple on the attacker by another still gives Disadvantage (Owner
    # decision A); the two cancel as any Advantage does.
    if _grappled_by(target, actor):
        rule = riders.grappler(index, state)
        if rule is not None:
            authorities |= rule
            advantage.append(riders.GRAPPLER_ADVANTAGE)
    # Frenzy: raging, reckless this turn, the first Strength hit this turn.
    frenzy = None
    reckless_now = sel.reckless_attack or (
        reckless is not None
        and reckless.ends is not None
        and reckless.ends.turn is not None
        and active is not None
        and reckless.ends.turn.created_in_turn == active.instance
    )
    if (
        own_turn
        and reckless_now
        and rage_bonus
        and martial.class_level(index, state, riders.FRENZY) is not None
    ):
        frenzy = riders.frenzy(index, state, rage_bonus)
        if frenzy is None:
            raise _untyped(riders.FRENZY)
        authorities |= frenzy.authorities
        if ability is not AbilityScore.STRENGTH or _used_now(
            actor, coordination, riders.FRENZY_USE
        ):
            # "The first target you hit ... with a Strength-based attack"
            # (classes.md:357): an earlier Dexterity hit leaves it for a later
            # Strength hit; the once-per-turn use is taken by the hit it adds to.
            frenzy = None
    if sel.steady_aim:
        rule = riders.steady_aim(index, state)
        if rule is None:
            raise _untyped(riders.STEADY_AIM)
        encounter = coordination.encounter if coordination is not None else None
        if not own_turn or encounter is None:
            raise _refuse(
                RefusalKind.MISSING_STATE,
                "Steady Aim needs the Rogue's own turn in combat, where the "
                "movement it has spent is recorded",
            )
        from afterworlds.pipeline.rpg.withdraw import MOVED

        # A Withdraw moved the Rogue though it spent no movement (#231 M2).
        if encounter.movement_spent_ft or _used_now(actor, coordination, MOVED):
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "Steady Aim is used only if the Rogue hasn't moved this turn",
            )
        authorities |= rule
        advantage.append(f"{riders.STEADY_AIM}/steady_aim")
        spent.append(_until_end_of_turn(actor, riders.STEADY_AIM, "steady_aim"))
    colossus = None
    if martial.class_level(index, state, riders.HUNTERS_PREY) is not None:
        option = riders.prey_option(state)
        if option is None:
            raise _refuse(
                RefusalKind.MISSING_STATE,
                f"the sheet records no {riders.HUNTERS_PREY} option",
            )
        if option == "horde_breaker":
            # #231 M2: its follow-up attack is ``extra="horde_breaker"``;
            # every other attack only marks its target attacked (economy).
            horde = riders.horde_breaker(index, state)
            if horde is None:
                raise _untyped(f"{riders.HUNTERS_PREY}/horde_breaker")
            authorities |= horde
            return _Riders(
                advantage=tuple(advantage),
                spent=tuple(spent),
                authorities=authorities,
                frenzy=frenzy,
                colossus=None,
            )
        if option != "colossus_slayer":
            raise _refuse(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"{riders.HUNTERS_PREY}/{option} can change this attack and is not "
                "executable here",
            )
        rule_dice = riders.colossus_slayer(index, state)
        if rule_dice is None:
            raise _untyped(f"{riders.HUNTERS_PREY}/colossus_slayer")
        authorities |= rule_dice.authorities
        hp = target.stored.state.hit_points
        if (
            weapon
            and hp is not None
            and hp.current < hp.maximum - (hp.maximum_reduction or 0)
        ):
            if active is None:
                raise _refuse(
                    RefusalKind.MISSING_STATE,
                    "Colossus Slayer is once per turn, and this attack is not made "
                    "in a turn the coordination records",
                )
            if not _used_now(actor, coordination, riders.COLOSSUS_USE):
                colossus = rule_dice
    return _Riders(
        advantage=tuple(advantage),
        spent=tuple(spent),
        authorities=authorities,
        frenzy=frenzy,
        colossus=colossus,
    )


def _savage_plan(
    actor: TurnCharacter, coordination: TurnCoordination | None, applies: bool
) -> dict[str, str] | None:
    """Savage Attacker's authority for this weapon attack, ``None`` when it
    can't be used (not held, not a weapon's dice, or used this turn, on any
    creature's turn), or a refusal before any die without the turn's record
    its once-per-turn use needs."""
    assert actor.index is not None  # noqa: S101 — prepare checked
    rule = riders.savage_attacker(actor.index, actor.stored.state)
    if rule is None or not applies:
        return None
    if coordination is None or coordination.active is None:
        raise _refuse(
            RefusalKind.MISSING_STATE,
            f"{riders.SAVAGE_ATTACKER} is once per turn, and this attack is not "
            "made in a turn the coordination records",
        )
    return None if _used_now(actor, coordination, riders.SAVAGE_USE) else rule


def _punch_and_grab(
    proposal: RollProposal,
    actor: TurnCharacter,
    target: TurnSubject,
    subjects: Mapping[tuple[str, str], TurnSubject],
    coordination: TurnCoordination | None,
    arts: object,
) -> _Grab | None:
    """Grappler's Punch and Grab (feats.md:77): "When you hit a creature with
    an Unarmed Strike as part of the Attack action on your turn, you can use
    both the Damage and the Grapple option ... only once per turn." Stated
    with the Damage option; every Grapple rule is checked here, before any
    die (the kernel's, as the Grapple route checks it); the Grapple itself is
    made only on a hit. Its use is taken only when it is used."""
    sel = proposal.weapon_attack
    if sel is None or not sel.punch_and_grab:
        return None
    from afterworlds.pipeline.rpg import grapple, grapple_ops
    from afterworlds.pipeline.rpg.capability import certify_grapple
    from afterworlds.pipeline.rpg.economy import _ref

    index, state = actor.index, actor.stored.state
    assert index is not None  # noqa: S101 — prepare checked
    rule = riders.grappler(index, state)
    if rule is None:
        raise _refuse(
            RefusalKind.INVALID_SELECTION, "Punch and Grab needs the Grappler feat"
        )
    active = coordination.active if coordination is not None else None
    if (
        active is None
        or active.subject != _ref(actor)
        or sel.extra is not None
        or proposal.reaction_to is not None
    ):
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "Punch and Grab rides an Unarmed Strike made as part of the Attack "
            "action on the Grappler's own turn",
        )
    if not grapple_ops._typed_option(index, grapple.GRAPPLE):  # noqa: SLF001
        raise _untyped(f"{grapple.UNARMED_STRIKE}/{grapple.GRAPPLE}")
    if target.index is None:
        raise _refuse(RefusalKind.MISSING_STATE, "the target is not in play")
    authorities = {**rule, **certify_grapple(index)}
    certify_grapple(target.index)
    hero = grapple_ops.is_hero(target)
    if hero and sel.save_ability is not None:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "Punch and Grab's Grapple save is the Sojourner's own choice for "
            "their character: it is asked, never stated",
        )
    if hero and proposal.visibility is RollVisibility.HIDDEN:
        # shortcut: asking the hero's save would reveal a hidden hit; held
        # until a hidden ask is ruled.
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            "Punch and Grab against the Sojourner's character on a hidden roll "
            "is not executed",
        )
    grapple_rule = grapple.option_rule(index, grapple.GRAPPLE)
    stated = None if sel.save_ability is None else AbilityScore(sel.save_ability)
    dexterous = sel.ability == "dexterity"
    grapple_ops.check_hands(actor, sel.hands, subjects.values())
    prepared = grapple.prepare_option(
        actor,
        target,
        grapple.GRAPPLE,
        save_ability=stated or (grapple_rule.save_abilities[0] if hero else None),
        within_reach=sel.range == "within_reach",
        hands=sel.hands,
        subjects=subjects.values(),
        dexterous=dexterous,
        martial_arts_gate=(
            None
            if not dexterous or not martial.martial_arts_typed(index)
            else arts is not None
        ),
    )
    used = _used_now(actor, coordination, riders.PUNCH_AND_GRAB)
    return _Grab(prepared, authorities, hero, used)


def _grab_outcome(
    prepared: PreparedAttack,
    actor: TurnCharacter,
    dice: DiceService,
    taken: DamageTaken,
) -> tuple[list[SheetEffect], dict[str, object] | None, list[TurnUseRef]]:
    """Punch and Grab's Grapple after the hit's damage: the target's save,
    asked of the Sojourner for their hero; a dead target is not grappled."""
    grab = prepared.riders.grab if prepared.riders is not None else None
    if grab is None:
        return [], None, []
    if grab.used:
        return [], {"result": "not_used", "reason": "used_this_turn"}, []
    if taken.outcome in ("died", "died_massive_damage"):
        return [], {"result": "target_died"}, []
    from afterworlds.pipeline.rpg import grapple, grapple_ops

    option, chosen_by = grab.prepared, "gamemaster"
    if grab.asks:
        picked = grapple_ops._ask(  # noqa: SLF001
            dice,
            prepared.target,
            "Punch and Grab: which saving throw do you make against the Grapple?",
            tuple(
                (a.value, f"{a.value.title()} saving throw")
                for a in option.rule.save_abilities
            ),
            riders.PUNCH_AND_GRAB,
        )
        option = replace(
            option,
            save=prepare_save(
                prepared.target,
                AbilityScore(picked),
                option.dc,
                f"{grapple.UNARMED_STRIKE}/{grapple.GRAPPLE}",
                frozenset({ConditionKind.GRAPPLED}),
                magical=False,
            ),
        )
        chosen_by = "sojourner"
    effects, out = grapple.resolve_option(option, actor, prepared.target, dice)
    me = SubjectRef(kind="character", subject_id=actor.subject_id)
    return (
        effects,
        {**out, "save_chosen_by": chosen_by},
        [TurnUseRef(by=me, key=riders.PUNCH_AND_GRAB)],
    )


def _cunning_plan(
    sel: WeaponAttackSelection,
    actor: TurnCharacter,
    target: TurnSubject,
    sneak: _Sneak | None,
) -> tuple[riders.Cunning, PreparedSave | None] | None:
    """Cunning Strike's effect for this attack, or a refusal before any die:
    it needs Sneak Attack on this attack and enough of its dice to pay."""
    if sel.withdraw_route is not None and sel.cunning_strike != "withdraw":
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "withdraw_route states Cunning Strike's Withdraw move, stated with "
            "withdraw only",
        )
    if sel.cunning_strike is None:
        return None
    index, state = actor.index, actor.stored.state
    assert index is not None  # noqa: S101 — prepare checked
    rule = riders.cunning_strike(index, state, sel.cunning_strike)
    if rule is None:
        raise _untyped(f"{riders.CUNNING_STRIKE}/{sel.cunning_strike}_cost_1d6")
    if sel.cunning_strike == "poison" and not (
        rule.repeat and rule.lasts is not None and rule.requires_item is not None
    ):
        # #231 M2: executed only as typed (repeat save, duration, kit).
        raise _untyped(f"{riders.CUNNING_STRIKE}/poison_cost_1d6")
    if rule.requires_item is not None and not any(
        i.record_key == rule.requires_item for i in actor.items
    ):
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"Cunning Strike's {rule.option} needs {rule.requires_item} on the "
            "Rogue's person",
        )
    if sel.cunning_strike == "withdraw" and sel.withdraw_route is None:
        # #231 M2 party lane: executed only as a mapped move (:mod:`.withdraw`).
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            "Cunning Strike's Withdraw moves the Rogue after the attack, and is "
            "executed only on the scene's map with its withdraw_route named",
        )
    if sneak is None:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "Cunning Strike is paid from Sneak Attack's dice, which this attack "
            "can't deal",
        )
    if sneak.count < rule.cost:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"Cunning Strike's {rule.option} costs {rule.cost}{sneak.die} of "
            f"Sneak Attack's {sneak.count}{sneak.die}",
        )
    size = _size(target)
    if rule.max_size is not None and (
        size is None or size not in _SIZES_UP_TO(CreatureSize(rule.max_size))
    ):
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"Cunning Strike's {rule.option} affects a target {rule.max_size} or "
            "smaller",
        )
    save = None
    if rule.save is not None:
        save = prepare_save(
            target,
            rule.save,
            rule.dc,
            f"{riders.CUNNING_STRIKE}/{rule.option}_cost_1d6",
            (
                frozenset({ConditionKind(rule.condition)})
                if rule.condition
                else frozenset[ConditionKind]()
            ),
            magical=False,
        )
        prose_holds.refuse_authority(target)
    return rule, save


def _until_end_of_turn(holder: TurnSubject, record: str, component: str) -> SheetEffect:
    """An active effect of *record* on *holder* until the end of its current
    turn."""
    ref = SubjectReference(kind=subject_key(holder)[0], subject_id=holder.subject_id)  # type: ignore[arg-type]
    effect = ActiveEffect(
        instance_id=new_id(),
        source=GrantSource(record_key=record, component_key=component),
        concentration=False,
        caster=ref,
        ends=EffectEnd(
            kind="special",  # type: ignore[arg-type]
            turn=TurnBoundEnd(boundary="end", of=ref),
        ),
    )
    return SheetEffect(
        target=component,
        operation="apply_effect",
        value_json=effect.model_dump_json(),
        subject_kind=subject_key(holder)[0],  # type: ignore[arg-type]
        subject_id=holder.subject_id,
    )


def _rider_dice(
    dice_service: DiceService,
    actor: TurnCharacter,
    rolled: riders.Dice | None,
    multiplier: int,
    label: str,
    where: str,
) -> tuple[int, ...]:
    if rolled is None:
        return ()
    count = rolled.count * multiplier
    out = request(
        dice_service,
        f"{count}d{rolled.die}",
        RollRequest(
            purpose=RollPurpose.DAMAGE,
            roller=("character", str(actor.subject_id)),
            label=label,
            source_refs=(where, "play.damage_and_healing/critical_hits"),
        ),
    )
    return out.raw_rolls if len(out.raw_rolls) == count else (out.chosen,)


def _cunning_outcome(
    prepared: PreparedAttack,
    dice: DiceService,
    taken: DamageTaken,
    dealt: bool,
) -> tuple[list[SheetEffect], dict[str, object] | None]:
    """Cunning Strike's effect after the hit's damage (#231 M2): only when
    Sneak Attack was dealt; Trip's save, Prone on a failure; Poison's,
    Poisoned for its stated span, the save repeated at the end of each of
    the target's turns (:func:`riders.repeat_saves`)."""
    if prepared.riders is None or prepared.riders.cunning is None:
        return [], None
    rule, save = prepared.riders.cunning
    out: dict[str, object] = {"option": rule.option, "cost": rule.cost}
    target = prepared.target
    if not dealt:
        return [], out | {"result": "not_used"}
    if rule.option == "withdraw":
        # The Rogue's own move, made whether or not the target survived:
        # :func:`.withdraw.withdrew` stages the plan on this result alone.
        from afterworlds.pipeline.rpg.withdraw import WITHDREW

        return [], out | {"result": WITHDREW}
    if (
        taken.outcome in ("died", "died_massive_damage")
        or save is None
        or rule.condition is None
    ):
        return [], out | {"result": "target_died"}
    condition = ConditionKind(rule.condition)
    if condition_immune(target, condition) or (
        condition is ConditionKind.PRONE
        and any(c.condition is condition for c in _conditions_of(target))
    ):
        return [], out | {"result": "no_change"}  # nothing to save against
    saved = roll_save(save, dice)
    out["save"] = saved.provenance()
    if saved.succeeded:
        return [], out | {"result": "resisted"}
    effect = _condition_until(target, condition, None, None)
    value = json.loads(effect.value_json)
    value["source"] = {
        "record_key": riders.CUNNING_STRIKE,
        "component_key": f"{rule.option}_cost_1d6",
    }
    if rule.lasts is not None:
        # Code ends it there, on the GameMaster's attested time since now
        # (riders.repeat_saves; Owner ruling A).
        value["ends"] = {
            "kind": "timed",
            "amount": rule.lasts[0],
            "unit": rule.lasts[1],
        }
        value["elapsed_seconds"] = 0
    if rule.repeat:
        assert rule.save is not None  # noqa: S101 — a save rider
        value["repeat_save"] = {"ability": rule.save.value, "dc": rule.dc}
    effect = effect.model_copy(update={"value_json": json.dumps(value)})
    return [effect], out | {"result": condition.value}


def _condition_until(
    target: TurnSubject,
    condition: ConditionKind,
    of: TurnSubject | None,
    coordination: TurnCoordination | None,
) -> SheetEffect:
    """*condition* on *target*; with *of*, until the start of its next turn."""
    source = (
        {"record_key": martial.STUNNING_STRIKE, "component_key": "stunning_strike"}
        if of is not None
        else {"record_key": martial.OPEN_HAND, "component_key": "topple"}
    )
    value: dict[str, object] = {
        "instance_id": new_id(),
        "condition": condition.value,
        "visibility": ConditionVisibility.VISIBLE.value,
        "source": source,
    }
    if of is not None:
        ref = {"kind": subject_key(of)[0], "subject_id": str(of.subject_id)}
        active = coordination.active if coordination is not None else None
        value["ends"] = {
            "kind": "special",
            "turn": {
                "boundary": "start",
                "of": ref,
                "created_in_turn": (
                    active.instance
                    if active is not None
                    and (active.subject.kind, str(active.subject.subject_id))
                    == (ref["kind"], ref["subject_id"])
                    else None
                ),
            },
        }
    return SheetEffect(
        target=condition.value,
        operation="apply_condition",
        value_json=json.dumps(value),
        subject_kind=subject_key(target)[0],  # type: ignore[arg-type]
        subject_id=target.subject_id,
    )


def _sneak_arm(
    sneak: _Sneak | None,
    advantage: list[str],
    disadvantage: list[str],
    sel: WeaponAttackSelection,
    actor: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
) -> _Sneak | None:
    """The candidate when the roll qualifies (classes.md:6966): Advantage on
    it, or an ally of the attacker within 5 feet of the target, not
    Incapacitated, while the attacker has no Disadvantage. Advantage and
    Disadvantage together cancel: the attacker has neither
    (playing-the-game.md:409), so only the ally arm can hold.

    The ally is the GameMaster's fact (``allies_within_5_feet_of_target``;
    code derives no allegiance); code checks each named one is another read
    creature and not Incapacitated, and the scene's map refuses a distance it
    contradicts (:func:`check_sneak_map`). Unstated where it decides, it
    refuses by name before any die (R-SA-2)."""
    if sneak is None or (disadvantage and not advantage):
        return None
    if advantage and not disadvantage:
        return sneak
    named = sel.allies_within_5_feet_of_target
    if named is None:
        raise _refuse(
            RefusalKind.MISSING_STATE,
            f"{SNEAK_ATTACK} without Advantage turns on an ally within 5 feet of "
            "the target (allies_within_5_feet_of_target), which this attack does "
            "not state; nothing was rolled",
        )
    from afterworlds.pipeline.rpg.conditions import effective

    for ref in named:
        key = (ref.kind, str(ref.subject_id))
        if key == ("character", str(actor.subject_id)) or key == (
            sel.target.kind,
            str(sel.target.subject_id),
        ):
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "an ally within 5 feet of the target is neither the attacker "
                "nor the target",
            )
        ally = subjects.get(key)
        if ally is None or ally.index is None:
            raise _refuse(
                RefusalKind.MISSING_STATE,
                f"the named ally {ref.kind} {ref.subject_id} was not read",
            )
        if not any(
            e.condition is ConditionKind.INCAPACITATED
            for e in effective(ally, ally.index)
        ):
            return sneak
    return None


def check_sneak_map(
    proposal: RollProposal,
    subjects: Iterable[TurnSubject],
    placement: Placement | None,
) -> None:
    """Refuse, before any die, a named Sneak Attack ally the scene's map
    places beyond 5 feet of the target (#211: the map reports geometry,
    Sojourn decides). A coarse, stale or missing placement leaves the
    GameMaster's fact standing; a hidden token's refusal reveals nothing."""
    sel = proposal.weapon_attack
    if placement is None or sel is None or not sel.allies_within_5_feet_of_target:
        return
    from afterworlds.pipeline.rpg.aura_reach import token_ref

    by_ref = {token_ref(s): s for s in subjects}
    target = by_ref.get(f"{sel.target.kind}:{sel.target.subject_id}")
    for ref in sel.allies_within_5_feet_of_target:
        ally = by_ref.get(f"{ref.kind}:{ref.subject_id}")
        if target is None or ally is None:
            continue
        feet = placement.feet(ally, target)
        if feet is not None and feet > 5:
            precise = _refuse(
                RefusalKind.INVALID_SELECTION,
                f"allies_within_5_feet_of_target names a creature the scene's map "
                f"places {feet} feet from the target",
            )
            if not placement.hidden([ally, target]):
                raise precise
            raise _refuse(
                RefusalKind.INVALID_SELECTION, "this action can't be resolved here yet"
            ) from precise


def _held(index: AuthorityIndex, state: Dnd5eCharacterState) -> set[str]:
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
    for choice in state.choices or ():
        held |= {s.record_key for s in choice.selected if isinstance(s, RecordChoice)}
    if state.species is not None:
        held.add(state.species.record_key)
    return held


#: How each Rules Glossary condition component bears on a weapon attack
#: between its attacker and target, reviewed component by component:
#:
#: * ``rolls``: its typed Advantage/automatic-outcome facts, applied by whose
#:   roll and which context they name;
#: * ``no_action``: an attacker that can't take actions can't attack;
#: * ``charmer``: a Charmed attacker can't attack its charmer;
#: * ``auto_critical``: a hit from within 5 feet is a Critical Hit;
#: * ``prone_against``: Advantage from within 5 feet, else Disadvantage
#:   (prose-bound, executed by hand and governed by the component);
#: * ``damage``: changes the damage; :func:`.damage.preflight` applies or
#:   refuses it for every damage caller;
#: * ``none``: reviewed as not bearing on the attack (movement, speech,
#:   concentration; implied conditions are read through
#:   :func:`.conditions.effective`; sight refuses separately).
#:
#: A component not listed refuses: a binding may never add one silently.
_G = "glossary."
_ATTACK_RULES: dict[tuple[str, str], str] = {
    (_G + "blinded", "cant_see"): "rolls",
    (_G + "blinded", "attacks_affected"): "rolls",
    (_G + "charmed", "cant_harm_the_charmer"): "charmer",
    (_G + "charmed", "social_advantage"): "none",
    (_G + "deafened", "cant_hear"): "rolls",
    (_G + "frightened", "ability_checks_and_attacks_affected"): "rolls",
    (_G + "frightened", "cant_approach"): "none",
    (_G + "grappled", "attacks_affected"): "rolls",
    (_G + "grappled", "movable"): "none",
    (_G + "grappled", "speed_0"): "none",
    (_G + "incapacitated", "inactive"): "no_action",
    (_G + "incapacitated", "no_concentration"): "none",
    (_G + "incapacitated", "speechless"): "none",
    (_G + "incapacitated", "surprised"): "rolls",
    (_G + "invisible", "attacks_affected"): "rolls",
    (_G + "invisible", "concealed"): "none",
    (_G + "invisible", "surprise"): "rolls",
    (_G + "paralyzed", "automatic_critical_hits"): "auto_critical",
    (_G + "paralyzed", "attacks_affected"): "rolls",
    (_G + "paralyzed", "incapacitated"): "none",
    (_G + "paralyzed", "saving_throws_affected"): "rolls",
    (_G + "paralyzed", "speed_0"): "none",
    (_G + "petrified", "turned_to_inanimate_substance"): "none",
    (_G + "petrified", "attacks_affected"): "rolls",
    (_G + "petrified", "incapacitated"): "none",
    (_G + "petrified", "poison_immunity"): "none",
    (_G + "petrified", "resist_damage"): "damage",
    (_G + "petrified", "saving_throws_affected"): "rolls",
    (_G + "petrified", "speed_0"): "none",
    (_G + "poisoned", "ability_checks_and_attacks_affected"): "rolls",
    (_G + "prone", "attacks_against_affected"): "prone_against",
    (_G + "prone", "own_attacks_affected"): "rolls",
    (_G + "prone", "restricted_movement"): "none",
    (_G + "restrained", "attacks_affected"): "rolls",
    (_G + "restrained", "saving_throws_affected"): "rolls",
    (_G + "restrained", "speed_0"): "none",
    (_G + "stunned", "attacks_affected"): "rolls",
    (_G + "stunned", "incapacitated"): "none",
    (_G + "stunned", "saving_throws_affected"): "rolls",
    (_G + "unconscious", "automatic_critical_hits"): "auto_critical",
    (_G + "unconscious", "attacks_affected"): "rolls",
    (_G + "unconscious", "inert"): "none",
    (_G + "unconscious", "remains_prone"): "none",
    (_G + "unconscious", "saving_throws_affected"): "rolls",
    (_G + "unconscious", "speed_0"): "none",
    (_G + "unconscious", "unaware"): "none",
}


def trait_applies(
    holder: TurnSubject,
    other: TurnSubject,
    when: ContributorPredicate | None,
    melee: bool,
    where: str,
    *,
    attacking: bool,
    allies: Callable[[], bool] | None = None,
) -> bool:
    """Whether a creature's standing trait applies to this attack: each
    stated circumstance derived in code, or refused. *holder* holds the trait
    and is attacking (*attacking*) or attacked; *other* is the attack's other
    subject. *allies* settles Pack Tactics' named allies when attacking."""
    if when is None:
        return True
    ally = when.ally_within_ft_of_target is not None or when.ally_not is not None
    if (
        when.stated is not None
        or (when.target_missing_hit_points and not attacking)
        or (
            ally
            and (
                allies is None
                or when.ally_within_ft_of_target != 5
                or when.ally_not is not ConditionKind.INCAPACITATED
            )
        )
    ):
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{where}'s circumstance is not executable here",
        )
    applies = True
    if when.subject_bloodied:
        applies = bloodied(holder)
    if when.subject_not is not None:
        assert holder.index is not None
        applies = applies and all(
            e.condition is not when.subject_not for e in effective(holder, holder.index)
        )
    if when.attack is not None:
        applies = applies and (when.attack is RangeClass.MELEE) is melee
    if when.target_missing_hit_points:
        hp = other.stored.state.hit_points
        if hp is None:
            raise _refuse(RefusalKind.MISSING_STATE, "the target records no hit points")
        open_maximum.refuse_missing_read(other)  # #231 M1 AC2
        applies = applies and hp.current < hp.maximum - (hp.maximum_reduction or 0)
    if ally and applies:
        assert allies is not None
        applies = allies()
    return applies


def creature_traits(
    holder: TurnSubject,
    other: TurnSubject,
    melee: bool,
    out: _Modifiers,
    *,
    attacking: bool,
    allies: Callable[[], bool] | None = None,
) -> None:
    """A creature's standing traits on an attack it makes (*attacking*) or
    that is made against it: Advantage/Disadvantage applied, anything else
    refused, never ignored."""
    if not isinstance(holder, TurnCreature):
        return
    assert holder.index is not None
    side = RollActor.SUBJECT if attacking else RollActor.AGAINST_SUBJECT
    template = template_of(holder)
    for fact in facts_of(holder.index, template):
        if not isinstance(fact, CreatureRollModifierFact):
            continue
        rolls = [
            e
            for e in fact.effects
            if e.roll.context in (RollContext.ATTACK_ROLL, RollContext.D20_TEST)
            and e.roll.actor is side
        ]
        if not rolls:
            continue
        where = f"{template}/{fact.entry}"
        if fact.subject is not EntrySubject.SELF or any(
            not isinstance(e, AdvantageFact) for e in rolls
        ):
            raise _refuse(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"{where} changes this attack and is not executable here",
            )
        if trait_applies(
            holder,
            other,
            fact.applies_when,
            melee,
            where,
            attacking=attacking,
            allies=allies,
        ):
            for e in rolls:
                assert isinstance(e, AdvantageFact)
                (
                    out.advantage
                    if e.state is AdvantageState.ADVANTAGE
                    else out.disadvantage
                ).append(where)


@dataclass
class _Modifiers:
    advantage: list[str] = field(default_factory=list)
    disadvantage: list[str] = field(default_factory=list)
    automatic_critical: list[str] = field(default_factory=list)
    #: The attacker's Exhaustion reduction of the roll (0 or negative).
    exhaustion: int = 0


def _sight(
    attacker: TurnSubject,
    target: TurnSubject,
    sel: WeaponAttackSelection | CreatureAttackSelection,
) -> vision.AttackSight | None:
    """#231 M2 everyday: the attack's sight both ways where vision is typed
    (:func:`.vision.attack_sight`); without it, bright and dim light only."""
    sight = vision.attack_sight(
        attacker,
        target,
        attacker_light=sel.attacker_light,
        target_light=sel.target_light,
        distance_ft=sel.distance_ft,
        attacker_sees_target=sel.attacker_sees_target,
        target_sees_attacker=sel.target_sees_attacker,
        target_at_aimed_location=sel.target_at_aimed_location,
        through_heavily_obscured=sel.through_heavily_obscured,
        target_on_shared_surface=sel.target_on_shared_surface,
    )
    if sight is None and (
        sel.attacker_light not in _SIGHT_LIGHT or sel.target_light not in _SIGHT_LIGHT
    ):
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            "sight in darkness or heavy obscurement depends on a sense's range and "
            "is not executable here",
        )
    return sight


def _conditions(
    subject: TurnSubject,
    actor: RollActor,
    other: TurnSubject,
    within_5_feet: bool | None,
    out: _Modifiers,
    sight_judged: bool = False,
    source_sight: Sequence[ConditionSourceSight] = (),
    target_sees: bool | None = None,
) -> None:
    """Apply *subject*'s conditions to an attack made by (``SUBJECT``) or
    against (``AGAINST_SUBJECT``) it; *other* is the attack's other subject.
    *sight_judged*: an offered Retaliation, whose target is within 5 feet.
    *source_sight*: the proposal's statements for a typed source-sight
    qualifier (:mod:`.condition_qualifiers`, #231 M2). *target_sees*: the
    GameMaster's statement that *other* sees *subject*, when it is hidden."""
    from afterworlds.pipeline.rpg import hide

    index = subject.index
    assert index is not None
    attacking = actor is RollActor.SUBJECT
    if isinstance(subject, TurnCreature):
        # A stat block's standing condition (the Invisible Stalker's
        # Invisible) is read as a recorded one (#231 M1).
        from afterworlds.pipeline.rpg.encounters import _with_standing

        subject = _with_standing(subject, index, template_of(subject))
    found = effective(subject, index)
    if attacking:
        out.exhaustion = d20_reduction(found, index)
    for eff in found:
        if eff.condition is ConditionKind.EXHAUSTION:
            # Its one roll rule is the attacker's own D20 Test reduction:
            # a target's Exhaustion leaves the attack roll alone.
            continue
        seeing = vision.typed(index)
        if (
            eff.condition is ConditionKind.INVISIBLE
            and (seeing or eff.instance in hide.standing(subject))
            and (seeing or hide.typed(index))
            and hide.unseen_advantage(index, against=not attacking)
        ):
            # #231 M2 everyday: Invisible's attack rolls (hidden, or with
            # vision typed any Invisible), each only where the other creature
            # can't see it (judged by :func:`_sight`); the hider's own roll
            # ends its hiding (after it).
            if target_sees is None:
                field_name = (
                    "target_sees_attacker" if attacking else "attacker_sees_target"
                )
                raise _refuse(
                    RefusalKind.MISSING_STATE,
                    "an attack roll involving a hidden creature turns on whether "
                    f"the other can see it; state {field_name}",
                )
            if not target_sees:
                (out.advantage if attacking else out.disadvantage).append(
                    hide.INVISIBLE_ATTACKS
                )
            continue
        if (
            eff.condition in _SIGHT_CONDITIONS
            and not (
                # A Berserker 10 can't also reach Ranger 18 (Feral Senses'
                # Blindsight, classes.md:6408), so no sense's range is in play for
                # a Blinded one: Blinded's typed rules apply (#231 Owner choice A).
                sight_judged
                and attacking
                and eff.condition is ConditionKind.BLINDED
            )
            and not (
                # #231 M2 everyday: with vision typed, sight (Blindsight's range
                # included) is judged by _sight; Blinded's typed rules apply.
                seeing
                and eff.condition is ConditionKind.BLINDED
            )
        ):
            raise _refuse(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"{eff.condition.value}: sight that depends on a sense's "
                "range is not executable here",
            )
        record = index.record(f"glossary.{eff.condition.value}")
        assert record is not None  # effective() refuses an absent record
        for component in record.components:
            key = (record.semantic_key, component.semantic_key)
            where = "/".join(key)
            rule = _ATTACK_RULES.get(key)
            if rule is None:
                raise _refuse(
                    RefusalKind.UNSUPPORTED_CAPABILITY,
                    f"{where} has not been reviewed for weapon attacks",
                )
            if rule == "no_action" and attacking:
                raise _refuse(
                    RefusalKind.INVALID_SELECTION,
                    f"the attacker is {eff.condition.value} and can't take "
                    f"actions ({where})",
                )
            if rule == "charmer" and attacking:
                referent = eff.instance.referent if eff.instance else None
                if referent is None:
                    raise _refuse(
                        RefusalKind.MISSING_STATE,
                        "the attacker is Charmed and its charmer is not recorded",
                    )
                if str(referent.subject_id) == str(other.subject_id):
                    raise _refuse(
                        RefusalKind.INVALID_SELECTION,
                        f"a Charmed attacker can't attack its charmer ({where})",
                    )
            if rule in ("auto_critical", "prone_against") and not attacking:
                if within_5_feet is None:
                    raise _refuse(
                        RefusalKind.MISSING_STATE,
                        f"{where} turns on whether the attacker is within 5 feet "
                        "of the target",
                    )
                if rule == "auto_critical":
                    if not any(
                        isinstance(ef.fact, CriticalHitRuleFact)
                        and ef.fact.change is CriticalHitChange.AUTOMATIC_ON_HIT
                        for ef in component.facts
                    ):
                        raise _refuse(
                            RefusalKind.MISSING_AUTHORITY, f"{where} is not typed"
                        )
                    if within_5_feet:
                        out.automatic_critical.append(where)
                elif within_5_feet:
                    out.advantage.append(where)
                else:
                    out.disadvantage.append(where)
            if rule != "rolls":
                continue
            for ef in component.facts:
                fact = ef.fact
                if not isinstance(fact, (AdvantageFact, AutomaticOutcomeFact)):
                    continue
                spec = fact.roll
                contexts = (RollContext.ATTACK_ROLL, RollContext.D20_TEST)
                if spec.actor is not actor or spec.context not in contexts:
                    continue
                if (
                    attacking
                    and component.applies_when is None
                    and isinstance(fact, AdvantageFact)
                    and condition_qualifiers.executable(ef)
                ):
                    # C28's typed qualifier, judged per instance (Owner
                    # decision A): the roll has the state once.
                    if condition_qualifiers.holds(
                        ef, eff.instance, subject, other, source_sight, where
                    ):
                        side = (
                            out.advantage
                            if fact.state is AdvantageState.ADVANTAGE
                            else out.disadvantage
                        )
                        if where not in side:
                            side.append(where)
                    continue
                contextual = (
                    component.handling is not ComponentHandling.STRUCTURED
                    or component.applies_when is not None
                    or ef.qualifier is not None
                )
                if contextual or isinstance(fact, AutomaticOutcomeFact):
                    raise _refuse(
                        RefusalKind.UNSUPPORTED_CAPABILITY,
                        f"{where} can affect this attack under circumstances that "
                        "need judgement and is not executable here",
                    )
                if fact.state is AdvantageState.ADVANTAGE:
                    out.advantage.append(where)
                else:
                    out.disadvantage.append(where)


def _one[T](facts: list[object], family: type[T], where: str) -> T:
    found = [f for f in facts if isinstance(f, family)]
    if len(found) != 1:
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY, f"{where}: no single {family.__name__}"
        )
    return found[0]


def _agreeing_bindings(actor: TurnCharacter, target: TurnSubject) -> None:
    """Every shared procedure this operation uses must agree under both
    bindings; no precedence is chosen."""
    assert actor.index is not None and target.index is not None
    if actor.index.binding == target.index.binding:
        return
    mine = governing_fingerprint(actor.index, Operation.WEAPON_ATTACK)
    theirs = governing_fingerprint(target.index, Operation.WEAPON_ATTACK)
    if mine != theirs:
        raise _refuse(
            RefusalKind.INCOMPATIBLE_CERTIFICATION,
            "the attacker's and target's bindings disagree on the attack procedure",
        )


@dataclass(frozen=True)
class _Mastery:
    """The mastery property this attack uses, fixed before any die."""

    name: WeaponMastery
    rule: MasteryEffectFact
    save: PreparedSave | None = None
    push_ft: int | None = None


#: Masteries whose use waits on a classification: Nick and the Light extra
#: attack need to know which attack is the Attack action's (action economy,
#: surfaced for Codex); Cleave's extra attack is its own operation.
#: Nick is not a selected property: it is the ``extra="nick"`` attack.
_HELD_MASTERIES: dict[WeaponMastery, str] = {}


def _refuse_unmade_mastery(
    index: AuthorityIndex, state: Dnd5eCharacterState, weapon_record: str
) -> None:
    """Refuse, before any die, an attack with *weapon_record* that an unmade
    Weapon Mastery choice could cover (#231 M1 AC2: the property would apply
    had the player chosen it), as an unmade Expertise refuses a check."""
    from afterworlds.pipeline.rpg import mastery_legality

    for choice in mastery_legality.choices(index, state):
        if any(o.key.rsplit(":", 1)[-1] == weapon_record for o in choice.options):
            raise _refuse(
                RefusalKind.MISSING_STATE,
                f"{choice.source} has {choice.remaining} weapon kind(s) the sheet "
                f"has not chosen, and {weapon_record} is one it may choose; make "
                "the choice on the sheet first",
            )


def _mastery(
    sel: WeaponAttackSelection,
    actor: TurnCharacter,
    target: TurnSubject,
    weapon: _Weapon,
    ability_modifier: int,
    level: int,
) -> _Mastery | None:
    """The weapon's mastery property, when the wielder's validated Weapon
    Mastery choice covers the weapon and the property applies (optional ones
    only when selected); a selection it can't honour refuses."""
    index = actor.index
    assert index is not None
    printed = [
        f for f in facts_of(index, weapon.record) if isinstance(f, WeaponMasteryFact)
    ]
    has = len(printed) == 1 and weapon_mastery(
        index, actor.stored.state, weapon.record, weapon.category
    )
    if not has:
        if len(printed) == 1:
            _refuse_unmade_mastery(index, actor.stored.state, weapon.record)
        if sel.mastery or sel.push_ft is not None:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"the wielder can't use {weapon.record}'s mastery property",
            )
        return None
    name = printed[0].mastery
    record = f"equipment.weapons.{name.value}"
    rules = [f for f in facts_of(index, record) if isinstance(f, MasteryEffectFact)]
    if len(rules) != 1:
        raise _refuse(RefusalKind.MISSING_AUTHORITY, f"{record} is not typed")
    rule = rules[0]
    if rule.optional and not sel.mastery:
        if sel.push_ft is not None:
            raise _refuse(RefusalKind.INVALID_SELECTION, "a push needs Push selected")
        return None
    if not rule.optional and sel.mastery:
        raise _refuse(
            RefusalKind.INVALID_SELECTION, f"{name.value} is not a property to select"
        )
    if name is WeaponMastery.CLEAVE and (
        rule.trigger is not MasteryTrigger.HIT_MELEE_ATTACK_ROLL
        or weapon.range_class is not RangeClass.MELEE
        or sel.thrown
    ):
        raise _refuse(
            RefusalKind.INVALID_SELECTION, "Cleave follows a melee attack's hit"
        )
    if name is WeaponMastery.NICK:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "Nick is used as the Light property's extra attack (extra='nick'), not "
            "selected on an attack",
        )
    if name in _HELD_MASTERIES:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{name.value} waits on {_HELD_MASTERIES[name]}",
        )
    if name is WeaponMastery.PUSH:
        if sel.push_ft is None or rule.distance_ft_up_to is None:
            raise _refuse(RefusalKind.INVALID_SELECTION, "a push names its distance")
        if sel.push_ft > rule.distance_ft_up_to:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"Push moves a creature up to {rule.distance_ft_up_to} feet",
            )
        if rule.maximum_size is None or _size(target) not in _SIZES_UP_TO(
            rule.maximum_size
        ):
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "Push moves a creature no larger than "
                f"{rule.maximum_size.value if rule.maximum_size else '?'}",
            )
        return _Mastery(name, rule, push_ft=sel.push_ft)
    if sel.push_ft is not None:
        raise _refuse(RefusalKind.INVALID_SELECTION, "only Push moves the target")
    if name is WeaponMastery.TOPPLE:
        if rule.save is None or rule.dc is None:
            raise _refuse(RefusalKind.MISSING_AUTHORITY, "Topple's save is not typed")
        terms = {
            FormulaTerm.ATTACK_ABILITY_MODIFIER: ability_modifier,
            FormulaTerm.PROFICIENCY_BONUS: proficiency_bonus(index, level),
        }
        if any(term not in terms for term in rule.dc.plus):
            raise _refuse(RefusalKind.MISSING_AUTHORITY, "Topple's DC is not typed")
        dc = rule.dc.base + sum(terms[term] for term in rule.dc.plus)
        imposes = frozenset(
            e.condition
            for e in rule.on_failure
            if e.effect is ConditionEffectKind.APPLIES
        )
        # Nonmagical: the weapon is an ``equipment.weapons`` record and an
        # attacker with an equipped or attuned magic item refuses (``prepare``).
        save = prepare_save(
            target, rule.save, dc, f"{record}/{name.value}", imposes, magical=False
        )
        return _Mastery(name, rule, save=save)
    if name in (WeaponMastery.SAP, WeaponMastery.VEX, WeaponMastery.SLOW) and (
        rule.duration is None or rule.duration.turn is not TurnWhich.NEXT
    ):
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY, f"{name.value}'s duration is not typed"
        )
    if name is WeaponMastery.GRAZE and (
        rule.damage is not MasteryDamage.ATTACK_ABILITY_MODIFIER
        or rule.damage_type is not MasteryDamageType.WEAPON
    ):
        raise _refuse(RefusalKind.MISSING_AUTHORITY, "Graze's damage is not typed")
    return _Mastery(name, rule)


def _mastery_features(
    index: AuthorityIndex, state: Dnd5eCharacterState, weapon_record: str
) -> dict[str, str]:
    """The certified Weapon Mastery features whose choice covers
    *weapon_record* (validated by ``weapon_mastery``): the mastery an attack
    uses rests on their subject-specific authority."""
    out: dict[str, str] = {}
    for choice in state.choices or ():
        s = choice.source
        component = (
            index.component(s.record_key, s.component_key) if s.component_key else None
        )
        if (
            component is not None
            and any(
                isinstance(f.fact, WeaponMasteryChoiceFact) for f in component.facts
            )
            and any(
                isinstance(c, RecordChoice) and c.record_key == weapon_record
                for c in choice.selected
            )
        ):
            out[f"feature:{s.record_key}"] = certify_template(index, s.record_key)
    return out


def _cleave_rule(
    sel: WeaponAttackSelection, actor: TurnCharacter, weapon: _Weapon, ranged: bool
) -> MasteryEffectFact:
    """Validate Cleave's extra attack: a melee attack with a Cleave weapon the
    wielder's mastery covers, against a creature within reach and, on the
    GameMaster's fact, within 5 feet of the first (OD-15c-1)."""
    index = actor.index
    assert index is not None
    printed = [
        f for f in facts_of(index, weapon.record) if isinstance(f, WeaponMasteryFact)
    ]
    if (
        len(printed) != 1
        or printed[0].mastery is not WeaponMastery.CLEAVE
        or not weapon_mastery(index, actor.stored.state, weapon.record, weapon.category)
    ):
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"the wielder can't Cleave with {weapon.record}",
        )
    rules = [
        f
        for f in facts_of(index, "equipment.weapons.cleave", "cleave")
        if isinstance(f, MasteryEffectFact)
    ]
    if len(rules) != 1 or rules[0].second_target_within_ft != 5:
        raise _refuse(RefusalKind.MISSING_AUTHORITY, "Cleave is not typed")
    if ranged or sel.mastery:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "Cleave's extra attack is a melee attack using no further mastery",
        )
    if sel.cleave_within_5_feet is None:
        raise _refuse(
            RefusalKind.MISSING_STATE,
            "Cleave needs whether the second creature is within 5 feet of the first",
        )
    if not sel.cleave_within_5_feet:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "Cleave's second creature must be within 5 feet of the first",
        )
    return rules[0]


_ORDER = tuple(CreatureSize)


def _SIZES_UP_TO(maximum: CreatureSize) -> set[CreatureSize]:  # noqa: N802
    return set(_ORDER[: _ORDER.index(maximum) + 1])


def _size(subject: TurnSubject) -> CreatureSize | None:
    if isinstance(subject, TurnCreature):
        assert subject.index is not None
        sizes = [
            s
            for f in facts_of(subject.index, template_of(subject))
            if isinstance(f, CreatureSizeFact)
            for s in f.sizes
        ]
        return sizes[0] if len(sizes) == 1 else None
    from afterworlds.pipeline.rpg.species_traits import size

    # #231 M2: a standing Large Form makes the Goliath Large.
    return size(subject) or subject.stored.state.size


def _mastery_outcome(
    prepared: PreparedAttack,
    actor: TurnCharacter,
    dice: DiceService,
    hit: bool,
    taken: DamageTaken | None,
    coordination: TurnCoordination | None,
) -> tuple[list[SheetEffect], dict[str, object] | None]:
    """What the mastery does once the attack's dice are known."""
    m = prepared.mastery
    if m is None:
        return [], None
    target = prepared.target
    damaged = taken is not None and taken.taken > 0
    alive = taken is None or taken.outcome not in ("died", "died_massive_damage")
    trigger = m.rule.trigger
    applies = {
        MasteryTrigger.MISS_CREATURE: not hit,
        MasteryTrigger.HIT_CREATURE: hit,
        MasteryTrigger.HIT_AND_DAMAGE: hit and damaged,
        MasteryTrigger.HIT_MELEE_ATTACK_ROLL: hit,
    }.get(trigger)
    if applies is None:
        raise _refuse(RefusalKind.MISSING_AUTHORITY, f"{trigger.value} is not executed")
    if not applies:
        return [], {"mastery": m.name.value, "result": "not_triggered"}
    name = m.name
    if name is WeaponMastery.GRAZE:
        modifier = prepared.breakdown[f"{prepared.ability.value}_modifier"]
        grazed = take_damage(
            target,
            max(0, modifier),
            prepared.damage_type,
            critical=False,
            light=prepared.selection.target_light,
        )
        _split_backstop(prepared, grazed, coordination)
        grazed = with_undead_fortitude(
            target,
            grazed,
            dice,
            critical=False,
            parts=((max(0, modifier), prepared.damage_type),),
        )
        return list(grazed.effects), {
            "mastery": "graze",
            "result": "damaged",
            "damage": grazed.provenance(),
        }
    if name is WeaponMastery.PUSH:
        return [], {"mastery": "push", "result": "pushed", "feet": m.push_ft}
    if name is WeaponMastery.CLEAVE:
        # The extra attack is the next proposal (``cleave``).
        return [], {"mastery": "cleave", "result": "may_cleave"}
    if name is WeaponMastery.TOPPLE:
        assert m.save is not None
        if not alive:
            return [], {"mastery": "topple", "result": "target_died"}
        saved = roll_save(m.save, dice)
        out: dict[str, object] = {"mastery": "topple", "save": saved.provenance()}
        if saved.succeeded or condition_immune(target, ConditionKind.PRONE):
            return [], {**out, "result": "resisted" if saved.succeeded else "immune"}
        if any(c.condition is ConditionKind.PRONE for c in _conditions_of(target)):
            return [], {**out, "result": "already_prone"}
        return [
            SheetEffect(
                target="prone",
                operation="apply_condition",
                value_json=json.dumps(
                    {
                        "instance_id": new_id(),
                        "condition": ConditionKind.PRONE.value,
                        "visibility": ConditionVisibility.VISIBLE.value,
                        "source": {
                            "record_key": "equipment.weapons.topple",
                            "component_key": "topple",
                        },
                    }
                ),
                subject_kind=subject_key(target)[0],  # type: ignore[arg-type]
                subject_id=target.subject_id,
            )
        ], {**out, "result": "prone"}
    if not alive:
        return [], {"mastery": name.value, "result": "target_died"}
    assert m.rule.duration is not None
    boundary = {
        RecurrenceBoundary.START_OF_TURN: "start",
        RecurrenceBoundary.END_OF_TURN: "end",
    }[m.rule.duration.until]
    if name is WeaponMastery.SAP:
        return [new_effect(target, "sap", actor, boundary, coordination)], {
            "mastery": "sap",
            "result": "applied",
        }
    if name is WeaponMastery.SLOW:
        # #231 M2: each wielder's Slow is its own source, ending at its own
        # turn edge; the 10-ft cap is the pricers' (mastery.slow_ft). One
        # ending at this wielder's same edge already stands: nothing to add.
        if any(
            e.source.record_key == "equipment.weapons.slow"
            and e.ends is not None
            and e.ends.turn is not None
            and e.ends.turn.of == reference(actor)
            for e in target.stored.state.active_effects or ()
        ):
            return [], {"mastery": "slow", "result": "already_slowed"}
        return [new_effect(target, "slow", actor, boundary, coordination)], {
            "mastery": "slow",
            "result": "applied",
            "speed_reduction_ft": m.rule.speed_reduction_ft,
        }
    if name is WeaponMastery.VEX:
        return [new_effect(actor, "vex", actor, boundary, coordination, target)], {
            "mastery": "vex",
            "result": "applied",
        }
    raise _refuse(RefusalKind.UNSUPPORTED_CAPABILITY, f"{name.value} is not executed")


def _conditions_of(subject: TurnSubject) -> tuple[ConditionInstance, ...]:
    return subject.stored.state.conditions or ()


def prepare(
    proposal: RollProposal,
    actor: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
    coordination: TurnCoordination | None = None,
) -> PreparedAttack:
    """Validate a ``weapon_attack`` and derive every input, or refuse.
    *coordination*: the Turn's, so a target's spent Reaction is read."""
    sel = proposal.weapon_attack
    if sel is None:
        raise _refuse(
            RefusalKind.INVALID_SELECTION, "a weapon attack names no weapon or target"
        )
    index = actor.index
    if index is None:
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY, "the attacker's authority is not resolved"
        )
    certificate = certify(Operation.WEAPON_ATTACK, index)
    target = subjects.get((sel.target.kind, str(sel.target.subject_id)))
    if target is None or target.index is None:
        raise _refuse(
            RefusalKind.MISSING_STATE, "the target was not read for this turn"
        )
    if isinstance(target, TurnCharacter) and target.subject_id == actor.subject_id:
        raise _refuse(RefusalKind.INVALID_SELECTION, "an attacker cannot target itself")
    certify(Operation.WEAPON_ATTACK, target.index)
    _agreeing_bindings(actor, target)
    state = actor.stored.state

    # Contextual facts the attack needs (OD-15c-1).
    if sel.cover == "total":
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "a target behind Total Cover can't be targeted",
        )
    sight = _sight(actor, target, sel)

    # Contributors. Mastery effects and a typed Rage are executed where they
    # apply.
    from afterworlds.pipeline.rpg import dodge

    # #231 M2: the attacker's own Dodge changes nothing it rolls; a Dodging
    # character target's Disadvantage is read for a creature's attack only.
    done = rage.executed(actor) | dodge.ids(actor)
    if dodge.standing(target):
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            "the target is Dodging, which a character's attack does not read yet",
        )
    unexecuted = [e for e in other_effects(actor) if e.instance_id not in done]
    if unexecuted:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"active effect {unexecuted[0].source.record_key} can change "
            "this attack and is not executable here",
        )
    # A Fighting Style feat is read below only where its clause applies.
    contributors = ATTACK_CONTRIBUTORS - FIGHTING_STYLE_FEATS
    if rerolls.luck_executable(
        state.species.record_key if state.species else None, index
    ):
        # Luck, typed, is the dice path's post-roll reroll (CRD Issue 15d,
        # #231 M1); no other Halfling trait changes an attack.
        contributors = contributors - {"character_origins.halfling"}
    if martial.improved_critical_typed(index):
        # #231 M2: typed, Improved Critical is this roll's lowered Critical
        # Hit threshold (``critical_from`` below); untyped, it stays held.
        contributors = contributors - {martial.IMPROVED_CRITICAL}
    if martial.martial_arts_typed(index):
        # #231 M2 P1-03: typed, Martial Arts is read below where its gate
        # holds (its die and Dexterous Attacks); untyped, it stays held.
        contributors = contributors - {martial.MARTIAL_ARTS}
    if riders.prey_options(index)[0]:
        # #231 M2: typed, Hunter's Prey is read below by its recorded option
        # (:func:`_rider_plan`); untyped, it stays held.
        contributors = contributors - {riders.HUNTERS_PREY}
    if riders.savage_typed(index):
        # #231 M2: typed, Savage Attacker is this hit's second roll of the
        # weapon's damage dice (:func:`_savage_plan`); untyped, it stays held.
        contributors = contributors - {riders.SAVAGE_ATTACKER}
    if riders.grappler_typed(index):
        # #231 M2: typed, Grappler is this roll's Advantage against the
        # creature it grapples (:func:`_rider_plan`) and Punch and Grab
        # (:func:`_punch_and_grab`); untyped, it stays held.
        contributors = contributors - {riders.GRAPPLER}
    # A subclass the sheet leaves unchosen could hold one (#231 AC2).
    refuse_unchosen_subclass(index, state, contributors.__contains__)
    from afterworlds.pipeline.rpg import species_traits

    held = _held(index, state)
    ancestry = _chosen(state, "giant_ancestry")
    if GOLIATH in held and (
        (ancestry and ancestry <= _GOLIATH_ATTACKLESS)
        # #231 M2: typed, Fire's Burn, Frost's Chill and Hill's Tumble are
        # this hit's rider (:func:`.species_traits.hit_rider`, below).
        or species_traits.benefit(actor) is not None
    ):
        # Cloud's Jaunt, Stone's Endurance and Storm's Thunder change no
        # attack the Goliath makes (character-origins.md:263-273).
        held.discard(GOLIATH)
    found = sorted(held & contributors - {SNEAK_ATTACK})
    if found:
        # Every one is named, so a subclass feature found first (Improved
        # Critical) cannot hide another (Studied Attacks, #231 M1), as saves.
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{', '.join(found)} can change this attack and is not executable here",
        )

    # The weapon, or an Unarmed Strike (CRD Issue 15d, #231).
    unarmed = None if sel.unarmed_strike is None else _unarmed(proposal, index)
    item = next((i for i in actor.items if i.item_id == sel.weapon_item_id), None)
    if item is None and unarmed is None:
        raise _refuse(RefusalKind.MISSING_STATE, "the attacker holds no such weapon")
    for other in actor.items:
        if (other.equipped or other.attuned_subject_id) and index.kind(
            other.record_key
        ) is RecordKind.MAGIC_ITEM:
            raise _refuse(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"magic item {other.record_key} is not executable here",
            )
    weapon: _Weapon | None = None
    props: dict[WeaponProperty, WeaponPropertyFact] = {}
    ammunition: tuple[SheetEffect, dict[str, object]] | None = None
    if unarmed is not None:
        # Its own typed reach and formula; no weapon property, grip or
        # ammunition applies (_unarmed refused every such selection).
        record, range_class = UNARMED_STRIKE, unarmed.reach.range_class
    else:
        assert item is not None  # noqa: S101 — refused above
        weapon = _weapon(index, item)
        record, range_class, props = (
            weapon.record,
            weapon.range_class,
            weapon.properties,
        )
    if sel.two_handed and WeaponProperty.VERSATILE not in props:
        raise _refuse(RefusalKind.INVALID_SELECTION, f"{record} is not Versatile")
    # Martial Arts (#231 M2 P1-03), where gained, typed and its gate holds.
    arts = martial_arts_for(actor, sel.hands, None if unarmed is not None else item)
    if item is not None and unarmed is None:
        # The approved hand/grip facts establish that the weapon is in hand,
        # and how; equipped alone does not (Owner decision 2026-10-12).
        check_weapon_grip(actor, sel.hands, item, set(props), two_handed=sel.two_handed)
        from afterworlds.pipeline.rpg.grapple_ops import check_hands

        check_hands(actor, sel.hands, subjects.values())  # a grappling hand holds none
        if WeaponProperty.AMMUNITION in props:
            ammunition = _ammunition(
                actor, item, props[WeaponProperty.AMMUNITION], sel.ammunition_item_id
            )
    if ammunition is None and sel.ammunition_item_id is not None:
        raise _refuse(RefusalKind.INVALID_SELECTION, f"{record} fires no ammunition")

    ranged = range_class is RangeClass.RANGED or sel.thrown
    if sel.thrown and WeaponProperty.THROWN not in props:
        raise _refuse(RefusalKind.INVALID_SELECTION, f"{record} can't be thrown")
    # "The attack must use a Finesse or a Ranged weapon" (classes.md:6966): a
    # thrown melee weapon is no Ranged weapon, an Unarmed Strike no weapon.
    sneak = (
        _sneak_candidate(actor, weapon, props, proposal, coordination)
        if SNEAK_ATTACK in held & contributors
        and weapon is not None
        and (WeaponProperty.FINESSE in props or weapon.range_class is RangeClass.RANGED)
        else None
    )
    # A melee or thrown weapon, or a body, touches it; fired ammunition is
    # expended (destroyed) either way.
    prose_holds.refuse_contact(
        target, unarmed is not None or WeaponProperty.AMMUNITION not in props
    )

    # The ability.
    rules = facts_of(index, "play.d20_tests", "attack_ability_modifier")
    by_class = {
        f.range_class: f.ability for f in rules if isinstance(f, AttackRollAbilityFact)
    }
    ability = (
        by_class.get(range_class)
        if unarmed is None
        else unarmed.formula.attack_ability  # its formula states it (§5)
    )
    if ability is None:
        raise _refuse(RefusalKind.MISSING_AUTHORITY, "no typed attack ability")
    options = [
        f
        for f in facts_of(index, "equipment.weapons.finesse", "finesse")
        if isinstance(f, AttackAbilityOptionFact)
    ]
    ability_options: tuple[AbilityScore, ...] = ()
    if WeaponProperty.FINESSE in props:
        if not options:
            raise _refuse(
                RefusalKind.MISSING_AUTHORITY, "Finesse states no ability option"
            )
        if sel.ability is None:
            raise _refuse(
                RefusalKind.INVALID_SELECTION, "a Finesse attack names its ability"
            )
        try:
            chosen = AbilityScore(sel.ability)
        except ValueError:
            raise _refuse(
                RefusalKind.INVALID_SELECTION, f"{sel.ability!r} is not an ability"
            ) from None
        if chosen not in options[0].abilities:
            raise _refuse(
                RefusalKind.INVALID_SELECTION, f"Finesse does not admit {chosen.value}"
            )
        ability = chosen
        ability_options = tuple(options[0].abilities)
    elif (
        arts is not None
        and "attack_roll" in arts.dexterous
        and ability is AbilityScore.STRENGTH
        and sel.ability == AbilityScore.DEXTERITY.value
    ):
        # Dexterous Attacks: Dexterity instead of Strength, the attacker's
        # choice (classes.md:5066), for the attack and its damage.
        ability = AbilityScore.DEXTERITY
    elif sel.ability is not None and AbilityScore(sel.ability) is not ability:
        raise _refuse(RefusalKind.INVALID_SELECTION, f"{record} uses {ability.value}")

    score, _ = ability_score(index, state, ability)
    modifier = (score - 10) // 2
    level = sum(c.level for c in state.classes or ())
    breakdown = {f"{ability.value}_modifier": modifier}
    relied: dict[str, str] = {}
    if unarmed is not None:
        # Its formula adds the Proficiency Bonus itself, with no weapon
        # proficiency (glossary.unarmed_strike/damage_option).
        relied[f"rule:{UNARMED_STRIKE}"] = certify_template(index, UNARMED_STRIKE)
        if unarmed.formula.adds_proficiency_bonus:
            breakdown["proficiency_bonus"] = proficiency_bonus(index, level)
    elif weapon is not None and weapon_proficiency(
        index, state, weapon.record, weapon.category, frozenset(props)
    ):
        application = [
            f
            for f in facts_of(index, "play.proficiency", "weapon_proficiency")
            if isinstance(f, ProficiencyApplicationFact)
            and f.proficiency is ProficiencyKind.WEAPON
        ]
        if not application:
            raise _refuse(
                RefusalKind.MISSING_AUTHORITY, "no typed weapon proficiency rule"
            )
        breakdown["proficiency_bonus"] = proficiency_bonus(index, level)
        # The first covering grant is the one weapon_proficiency admitted; its
        # source is subject-specific authority, outside the fingerprint.
        source = next(
            g.source.record_key
            for g in state.weapon_proficiencies or ()
            if (
                g.weapon_record_key == weapon.record
                if g.weapon_record_key is not None
                else g.category is weapon.category
            )
        )
        relied[f"source:{source}"] = certify_template(index, source)
    styles: list[str] = []
    # Archery: "attack rolls you make with Ranged weapons" (feats.md:89); a
    # thrown melee weapon is no Ranged weapon.
    if weapon is not None and weapon.range_class is RangeClass.RANGED:
        archery = fighting_style(index, state, ARCHERY)
        if archery is not None:
            breakdown["archery"], rests_on = archery
            relied |= rests_on
            styles.append(ARCHERY)
    # #231 M2 Paladin: Sacred Weapon begun on this Attack action's attack, or
    # standing on this weapon: its Charisma bonus to the attack roll.
    sacred = channel_divinity.for_attack(
        actor,
        flag=sel.sacred_weapon,
        item=item.item_id if item is not None and unarmed is None else None,
        melee_weapon=weapon is not None and weapon.range_class is RangeClass.MELEE,
        thrown=sel.thrown,
        attack_action=sel.extra is None and proposal.reaction_to is None,
        hidden=proposal.visibility is RollVisibility.HIDDEN,
    )
    if sacred is not None:
        breakdown["sacred_weapon"] = sacred.bonus
        relied |= sacred.authorities

    # Advantage and Disadvantage. A melee attack with a 5-foot reach is made
    # from within 5 feet; otherwise the GameMaster's fact says (OD-15c-1).
    within_5_feet = sel.target_within_5_feet
    if not ranged and WeaponProperty.REACH not in props:
        if within_5_feet is False:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "a melee attack with a 5-foot reach is made from within 5 feet",
            )
        within_5_feet = True
    mods = _Modifiers()
    from afterworlds.pipeline.rpg import retaliation

    judged = retaliation.is_offer(proposal)
    _conditions(
        actor,
        RollActor.SUBJECT,
        target,
        within_5_feet,
        mods,
        judged,
        source_sight=proposal.source_sight,
        target_sees=sight.target_sees if sight else sel.target_sees_attacker,
    )
    _conditions(
        target,
        RollActor.AGAINST_SUBJECT,
        actor,
        within_5_feet,
        mods,
        # #231 M2 everyday: a hidden target
        target_sees=sight.attacker_sees if sight else sel.attacker_sees_target,
    )
    if sight is not None:
        mods.advantage += sight.advantage
        mods.disadvantage += sight.disadvantage
    if mods.exhaustion:
        breakdown["exhaustion"] = mods.exhaustion
    creature_traits(target, actor, not ranged, mods, attacking=False)
    advantage, disadvantage = mods.advantage, mods.disadvantage
    a3, d3, spent = attack_effects(actor, target)
    advantage += a3
    disadvantage += d3
    # #231 M2 everyday: a Help on the target for this ally, spent by the roll.
    a4, spent4, helped = everyday.help_effects(actor, target)
    advantage += a4
    spent += spent4
    if helped is not None:
        relied[f"help:{everyday.HELP}"] = helped["certificate"]["fingerprint"]
    # #231 M2: a resisted Stunning Strike gives the next attack roll against
    # its target Advantage, by anyone, spent by that roll.
    for effect in target.stored.state.active_effects or ():
        if martial.stun_part(effect) == martial.NEXT_ATTACK_ADVANTAGE:
            advantage.append(f"{martial.STUNNING_STRIKE}/stunning_strike")
            spent.append(_end_effect(target, effect))
            break
    # #231 M2 riders (Reckless Attack, Frenzy, Steady Aim, Colossus Slayer),
    # before Sneak Attack's arm reads the Advantage they give.
    early_rage = (
        rage.for_attack(
            actor,
            ability,
            sel,
            proposal.visibility is RollVisibility.HIDDEN,
            AttackMadeWith.WEAPON if unarmed is None else AttackMadeWith.UNARMED_STRIKE,
        )
        if sel.reckless_attack or riders.holds(state, riders.RECKLESS)
        else None
    )
    plan = _rider_plan(
        sel,
        actor,
        target,
        weapon=unarmed is None,
        ability=ability,
        coordination=coordination,
        rage_bonus=early_rage.damage_bonus if early_rage else None,
    )
    advantage += plan.advantage
    spent += plan.spent
    relied |= plan.authorities
    # The GameMaster judged the Retaliation's source exceptionally unseen.
    unseen = retaliation.unseen_target(proposal, index)
    if unseen is not None:
        disadvantage.append(unseen)
    # ...and that the source can't see the character (unseen attacker).
    unseen = retaliation.unseen_attacker(proposal, index)
    if unseen is not None:
        advantage.append(unseen)
    if WeaponProperty.HEAVY in props:
        for req in facts_of(index, "equipment.weapons.heavy", "heavy"):
            if (
                isinstance(req, AbilityScoreRequirementFact)
                and req.range_class
                is (RangeClass.RANGED if ranged else RangeClass.MELEE)
                and ability_score(index, state, req.ability)[0] < req.minimum
            ):
                disadvantage.append("equipment.weapons.heavy/heavy")
    if untrained_armor(actor, index) and ability in (
        AbilityScore.STRENGTH,
        AbilityScore.DEXTERITY,
    ):
        penalty = [
            f
            for f in facts_of(index, "equipment.armor", "light_medium_or_heavy_armor")
            if isinstance(f, ArmorTrainingPenaltyFact)
        ]
        if not penalty:
            raise _refuse(
                RefusalKind.MISSING_AUTHORITY, "no typed armor training penalty"
            )
        disadvantage.append("equipment.armor/light_medium_or_heavy_armor")
    elif ability in (AbilityScore.STRENGTH, AbilityScore.DEXTERITY):
        # The worn armor's training is what spares this attack the penalty.
        relied |= worn_training(actor, index)

    # Range.
    band = _one(
        facts_of(index, "equipment.weapons.range", "range"), RangeBandRuleFact, "range"
    )
    if not ranged:
        if sel.range != "within_reach":
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "a melee attack needs its target within the weapon's reach",
            )
    else:
        if sel.range == "within_reach":
            raise _refuse(
                RefusalKind.INVALID_SELECTION, "a ranged attack is made at a range band"
            )
        if (
            sel.range == "beyond_long_range"
            and band.beyond_long.value == "cannot_attack"
        ):
            raise _refuse(
                RefusalKind.INVALID_SELECTION, "the target is beyond long range"
            )
        if sel.range == "beyond_normal_within_long_range":
            disadvantage.append("equipment.weapons.range/range")
        close = bystanders.enemies(sel.hostiles_within_5_feet, actor, actor, subjects)
        if close:
            disadvantage.append("play.combat/close_combat")

    # The target's AC, with cover.
    ac = armor_class(target)
    ac_breakdown = dict(ac.breakdown)
    relied |= {f"target_{k}": v for k, v in ac.authorities.items()}
    if sel.cover != "none":
        bonuses = [
            f
            for f in facts_of(index, "play.combat", "cover_degrees")
            if isinstance(f, CoverDefensiveBonusFact) and f.degree.value == sel.cover
        ]
        if len(bonuses) != 1:
            raise _refuse(
                RefusalKind.MISSING_AUTHORITY, f"no typed {sel.cover} cover bonus"
            )
        ac_breakdown["cover"] = bonuses[0].bonus

    # Damage.
    flat: int | None
    if unarmed is not None:
        dice, flat = None, unarmed.formula.damage_base
        damage_type: DamageType | None = unarmed.formula.damage_type
    else:
        assert weapon is not None  # noqa: S101 — set with the item
        dice, flat = weapon.damage.dice, weapon.damage.flat_amount
        damage_type = weapon.damage.damage_type
    if sel.two_handed:
        versatile = props[WeaponProperty.VERSATILE].versatile_damage
        if versatile is None:
            raise _refuse(
                RefusalKind.MISSING_AUTHORITY,
                f"{record} states no Versatile die",
            )
        dice = versatile
    arts_die = False
    if arts is not None:
        # "You can roll [the Martial Arts die] in place of the normal damage"
        # (classes.md:5068): a single die, so the larger one is taken (a
        # flat Unarmed Strike's 1 never beats it); an equal one changes nothing.
        die = DiceExpression(1, DieSize(arts.die))
        if dice is None or (
            dice.count == 1
            and dice.modifier == 0
            and int(dice.die.value[1:]) < int(die.die.value[1:])
        ):
            dice, flat, arts_die = die, None, True
        relied |= arts.authorities
    if (dice is None and flat is None) or damage_type is None:
        raise _refuse(RefusalKind.MISSING_AUTHORITY, f"{record} states no damage dice")
    # Sacred Weapon lets each hit deal its normal type or the alternative, so
    # both are checked before any die (#231 M2 Paladin).
    hit_types = (
        (damage_type, sacred.alternative)
        if sacred is not None and sacred.alternative is not damage_type
        else (damage_type,)
    )
    # #231 M2 gear: a Basic Poison coating on the weapon or the ammunition
    # adds its dice of its own type (``roll``): every pre-roll bound counts
    # them, multiplied as the rider dice are, and checks that type too.
    from afterworlds.pipeline.rpg import gear_use

    coated = gear_use.coating(
        actor,
        tuple(
            UUID(str(i))
            for i in (
                sel.weapon_item_id,
                (ammunition[1] if ammunition else {}).get("item_id"),
            )
            if i is not None
        ),
        damage_type.value,
    )
    plan_faces = plan.most_faces()
    # the hit's own types stay its reactions' reading
    bound_types: tuple[DamageType, ...] = hit_types
    if coated is not None:
        poison = coated[1].dice
        faces = str(getattr(poison.die, "value", poison.die)).lstrip("d")
        # Its modifier rides with the faces (doubled on a Critical): an upper
        # bound, never below the true most.
        plan_faces += poison.count * int(faces) + max(0, poison.modifier)
        coat_kind = coated[1].damage_type
        coat_type = DamageType(getattr(coat_kind, "value", coat_kind))
        if coat_type not in bound_types:
            bound_types = (*bound_types, coat_type)
    for kind in bound_types:
        preflight(
            target,
            kind,
            attack="ranged" if ranged else "melee",
            light=sel.target_light,
            reaction_spent=reaction_gone(coordination, target),
            within_5_feet=within_5_feet,
            most=_most(
                proposal,
                actor,
                target,
                unarmed,
                dice,
                flat,
                modifier,
                ability,
                sneak=sneak,
                rider_faces=plan_faces,
            ),
            hit_types=bound_types,
        )
    # Dark One's Blessing, the attacker's or a bystander's (#231 M1, C24):
    # before any die, only where this hit (or its Graze) could drop the target.
    fiend.check_near(sel.enemies_within_10_feet, (sel.target,))
    named_near = fiend.refuse_before(
        target,
        _most(
            proposal,
            actor,
            target,
            unarmed,
            dice,
            flat,
            modifier,
            ability,
            always=True,
            sneak=sneak,
            rider_faces=plan_faces,
        ),
        actor,
        actor,
        subjects,
        operation=Operation.WEAPON_ATTACK,
        types=bound_types,
        light=sel.target_light,
        enemy=sel.target_is_enemy,
        near=sel.enemies_within_10_feet,
    )
    # Another creature's Bound or Confer Fire Resistance (#231 M1).
    prose_holds.check_shared_damage(
        target, bound_types, subjects.values(), sel.auras_in_range
    )
    # The Goliath's Giant Ancestry rider (#231 M2), checked before any die as
    # the hit's own damage is: its type on the target, and its condition.
    from afterworlds.pipeline.rpg import species_traits

    giant = species_traits.hit_rider(actor, target)
    if giant is not None and giant.damage_type is not None:
        preflight(
            target,
            giant.damage_type,
            light=sel.target_light,
            reaction_spent=reaction_gone(coordination, target),
            within_5_feet=within_5_feet,
            most=giant.most,
        )
        prose_holds.check_shared_damage(
            target, (giant.damage_type,), subjects.values(), sel.auras_in_range
        )
        if fiend.holds(actor) or named_near:
            # shortcut: its separate damage can drop the target after the
            # hit's own; Dark One's Blessing is read on the hit's only.
            raise _refuse(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"{giant.name}'s damage can drop the target after this hit, which "
                "Dark One's Blessing answers, and is not executable here",
            )
    # A creature's Reaction to this attack roll, the target's or a
    # bystander's (#231 M1): Parry, Deflect Missile, Protection and kin.
    parry = hit_reactions.refuse(
        target,
        actor,
        ranged=ranged,
        damage_types=hit_types,
        coordination=coordination,
        subjects=subjects.values(),
        in_range=sel.auras_in_range,
        actor_id=actor.subject_id,
        # PR #268: the roll's own sight governs every reader of it.
        sees=vision.target_sees(sight, actor, target),
    )
    # A character target's Uncanny Dodge or Deflect Attacks (#231 M2).
    defense = hit_defense.plan(
        proposal,
        target,
        subjects,
        melee=not ranged,
        reaction_spent=reaction_gone(coordination, target),
        damage_types=list(hit_types),
        attacker=actor,
        actor=actor,
        sees=vision.target_sees(sight, actor, target),
    )
    knockout = knockout_rule(target) if sel.knock_out or not ranged else None
    if sel.knock_out and (
        ranged or knockout is None or knockout.attack is not RangeClass.MELEE
    ):
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "only a melee attack can knock a creature out",
        )
    knockout_available = (
        not ranged and knockout is not None and knockout.attack is RangeClass.MELEE
    )
    rule = _one(
        facts_of(index, "play.damage_and_healing", "damage_rolls"),
        DamageRollRuleFact,
        "damage rolls",
    )
    critical = _one(
        facts_of(index, "play.damage_and_healing", "critical_hits"),
        CriticalDamageFact,
        "critical hits",
    )
    # "you don't add your ability modifier to a fixed damage amount that
    # doesn't use a roll, such as the damage of a Blowgun" (``damage_rolls``).
    adds = rule.adds_attack_ability_modifier and (
        dice is not None or rule.fixed_amount_adds_modifier
    )
    damage_modifier = modifier if adds else 0
    mastery_used = None
    if unarmed is not None:
        # "1 plus your Strength modifier": the formula states the modifier
        # itself, so the fixed-amount rule above does not apply (§5).
        damage_ability = (
            ability  # Dexterous Attacks chose Dexterity for both rolls
            if arts is not None and ability is AbilityScore.DEXTERITY
            else unarmed.formula.damage_ability
        )
        damage_score, _ = ability_score(index, state, damage_ability)
        damage_modifier = (damage_score - 10) // 2
    else:
        assert weapon is not None  # noqa: S101 — set with the item
        mastery_used = _mastery(sel, actor, target, weapon, modifier, level)
        if mastery_used is not None and mastery_used.save is not None:
            # Topple's save is the target's: an Aura of Authority can change it.
            prose_holds.refuse_authority(target)
    if mastery_used is not None or sel.cleave or sel.extra == "nick":
        relied |= _mastery_features(index, state, record)
    if sel.extra == "martial_arts":
        # Martial Arts' Bonus Unarmed Strike (classes.md:5064): an Unarmed
        # Strike, its gate holding; its full damage modifier stands.
        if unarmed is None or arts is None or not arts.bonus_unarmed_strike:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "only a Monk whose Martial Arts applies makes an Unarmed Strike "
                "as a Bonus Action",
            )
    elif sel.extra == "flurry_of_blows":
        if unarmed is None:
            raise _refuse(
                RefusalKind.INVALID_SELECTION, "Flurry of Blows makes Unarmed Strikes"
            )
    elif sel.extra == "horde_breaker":
        # #231 M2 Horde Breaker (classes.md:6748): with the held option, an
        # attack with the same weapon against another creature within 5 feet
        # of the original target. The attack it follows, once per turn and
        # "not attacked this turn" are the turn's record (economy, service);
        # the map checks the 5 feet (riders.check_horde_map). Its own range
        # and target are any attack's.
        if riders.prey_option(state) != "horde_breaker":
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "Horde Breaker's attack needs Hunter's Prey's Horde Breaker held",
            )
        if unarmed is not None:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "Horde Breaker's attack is made with the same weapon, not an "
                "Unarmed Strike",
            )
        if sel.cleave:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "Horde Breaker's attack is not Cleave's",
            )
        if sel.horde_breaker_within_5_feet is None:
            raise _refuse(
                RefusalKind.MISSING_STATE,
                "Horde Breaker needs whether this creature is within 5 feet of "
                "the original target",
            )
        if not sel.horde_breaker_within_5_feet:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "Horde Breaker's creature must be within 5 feet of the original "
                "target",
            )
    elif sel.extra is not None:
        if sel.cleave or sel.mastery:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "Light's extra attack is neither Cleave's nor a mastery selection",
            )
        light = [
            f
            for f in facts_of(index, "equipment.weapons.light", "light")
            if isinstance(f, LightExtraAttackFact)
        ]
        if len(light) != 1:
            raise _refuse(RefusalKind.MISSING_AUTHORITY, "Light is not typed")
        if light[0].ability_modifier_damage is ModifierDamage.ONLY_IF_NEGATIVE:
            # Two-Weapon Fighting adds a modifier Light leaves out (a
            # positive one; feats.md:107), on Nick's extra attack too.
            twf = (
                fighting_style(index, state, TWO_WEAPON_FIGHTING)
                if damage_modifier > 0
                else None
            )
            if twf is not None:
                relied |= twf[1]
                styles.append(TWO_WEAPON_FIGHTING)
            else:
                damage_modifier = min(0, damage_modifier)
    if sel.cleave:
        assert weapon is not None  # noqa: S101 — _unarmed refuses Cleave
        cleave = _cleave_rule(sel, actor, weapon, ranged)
        if cleave.ability_modifier_damage is ModifierDamage.ONLY_IF_NEGATIVE:
            damage_modifier = min(0, damage_modifier)
    # From the final ability: a Finesse switch re-prepares the attack.
    raged = rage.for_attack(
        actor,
        ability,
        sel,
        proposal.visibility is RollVisibility.HIDDEN,
        AttackMadeWith.WEAPON if unarmed is None else AttackMadeWith.UNARMED_STRIKE,
    )
    if raged is not None:
        relied |= raged.authorities
    # Great Weapon Fighting: a Melee weapon held in two hands, with the
    # Two-Handed or Versatile property (feats.md:101); thrown, it is not held.
    floor = None
    if (
        weapon is not None
        and weapon.range_class is RangeClass.MELEE
        and not sel.thrown
        and (WeaponProperty.TWO_HANDED in props or sel.two_handed)
    ):
        gwf = fighting_style(index, state, GREAT_WEAPON_FIGHTING)
        if gwf is not None:
            floor, rests_on = gwf
            relied |= rests_on
            styles.append(GREAT_WEAPON_FIGHTING)
    sneak = _sneak_arm(sneak, advantage, disadvantage, sel, actor, subjects)
    if sneak is not None:
        relied |= sneak.authorities
    cunning = _cunning_plan(sel, actor, target, sneak)
    if cunning is not None:
        relied |= cunning[0].authorities
        plan = replace(plan, cunning=cunning)
    grab = _punch_and_grab(proposal, actor, target, subjects, coordination, arts)
    if grab is not None:
        relied |= grab.authorities
        plan = replace(plan, grab=grab)
    # Improved Critical: a face at its threshold is a Critical Hit, which
    # hits regardless of the target's AC (playing-the-game.md:391,
    # rules-glossary.md:553; the Owner's standing SRD reading, #231 M2).
    critical_from = martial.critical_threshold(
        index, state, "unarmed_strike" if unarmed is not None else "weapon"
    )
    if critical_from is not None:
        relied |= critical_from[1]
    # Remarkable Athlete's move, offered on a Critical Hit: gated before any
    # die (#231 M2 AC3, :mod:`.athlete`).
    athlete = athlete_move.prepare(proposal, actor)
    if athlete is not None:
        relied |= athlete.authorities
    monk = _monk_riders(
        sel, actor, target, unarmed is not None, arts, coordination, subjects
    )
    if monk is not None:
        relied |= monk.authorities
        spent = [*spent, *monk.spent]
    # Savage Attacker: a weapon's damage dice only, so not an Unarmed Strike
    # nor a weapon printing a flat amount.
    savage = _savage_plan(actor, coordination, unarmed is None and dice is not None)
    if savage is not None:
        relied |= savage
        plan = replace(
            plan,
            savage=True,
            savage_prefers=state.savage_attacker_hidden_hit == "use",
        )
    return PreparedAttack(
        selection=sel,
        weapon=record,
        target=target,
        ability=ability,
        attack_modifier=sum(breakdown.values()),
        damage_dice=dice,
        flat_damage=flat if dice is None else None,
        damage_type=damage_type,
        damage_modifier=damage_modifier,
        minimum_damage=rule.minimum_damage,
        critical_multiplier=critical.damage_dice_multiplier,
        target_ac=sum(ac_breakdown.values()),
        advantage_sources=tuple(advantage),
        disadvantage_sources=tuple(disadvantage),
        certificate=certificate,
        templates={**template_digests(target), **relied},
        breakdown=breakdown,
        ac_breakdown=ac_breakdown,
        automatic_critical=tuple(mods.automatic_critical),
        spent=(
            *spent,
            *((ammunition[0],) if ammunition else ()),
            *(sacred.spent if sacred else ()),
        ),
        mastery=mastery_used,
        ammunition=ammunition[1] if ammunition else None,
        ability_options=ability_options,
        knockout_available=knockout_available,
        raging=raged,
        hidden=proposal.visibility is RollVisibility.HIDDEN,
        bystanders=named_near,
        styles=tuple(styles),
        damage_die_floor=floor,
        parry=parry,
        critical_from=critical_from[0] if critical_from else None,
        sneak=sneak,
        giant=giant,
        martial_arts=(
            None
            if arts is None
            else {"die": arts.die, "die_rolled": arts_die, "ability": ability.value}
        ),
        defense=defense,
        monk=monk,
        riders=plan,
        sacred=sacred,
        sight=sight.record if sight else None,
        athlete=athlete,
    )


def _ammunition(
    actor: TurnCharacter,
    weapon: ItemInstance,
    rule: WeaponPropertyFact,
    ammunition_item_id: UUID | None,
) -> tuple[SheetEffect, dict[str, object]]:
    """The ammunition this attack fires and the effect expending one, or a
    refusal: a held item whose typed ``ammunition_supply`` is the weapon's
    kind and, when narrowed, names this weapon (C7; firearm and sling
    bullets are distinct), with one left."""
    assert actor.index is not None
    if ammunition_item_id is None:
        raise _refuse(
            RefusalKind.MISSING_STATE,
            f"{weapon.record_key} fires ammunition: name the held ammunition item",
        )
    ammo = next((i for i in actor.items if i.item_id == ammunition_item_id), None)
    if ammo is None:
        raise _refuse(
            RefusalKind.INVALID_SELECTION, "the attacker holds no such ammunition"
        )
    supplies = [
        f
        for f in facts_of(actor.index, ammo.record_key)
        if isinstance(f, AmmunitionSupplyFact)
    ]
    if len(supplies) != 1:
        raise _refuse(
            RefusalKind.INVALID_SELECTION, f"{ammo.record_key} is not ammunition"
        )
    supply = supplies[0]
    record = actor.index.record(weapon.record_key)
    assert record is not None
    served = {
        (record.semantic_key, c.semantic_key)
        for c in record.components
        if any(
            isinstance(f.fact, WeaponPropertyFact)
            and f.fact.weapon_property is WeaponProperty.AMMUNITION
            for f in c.facts
        )
    }
    if supply.kind is not rule.ammunition or (
        supply.for_weapons is not None
        and not served & {(r.record_key, r.component_key) for r in supply.for_weapons}
    ):
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{ammo.record_key} is not ammunition for {weapon.record_key}",
        )
    if ammo.quantity < 1:
        raise _refuse(RefusalKind.INVALID_SELECTION, f"no {ammo.record_key} is left")
    effect = SheetEffect(
        target=ITEM_QUANTITY,
        operation="delta",
        value_json=json.dumps({"item_id": str(ammo.item_id), "spend": 1}),
        subject_kind="character",
        subject_id=actor.subject_id,
    )
    return effect, {
        "item_id": str(ammo.item_id),
        "record": ammo.record_key,
        "kind": supply.kind.value,
        "quantity_before": ammo.quantity,
    }


def ammunition_held(actor: TurnCharacter, weapon: ItemInstance) -> bool:
    """Whether *actor* holds ammunition *weapon* can fire, with one left, as
    an attack with it would need (issue #211 M2c: a readied attack fires only
    when it can be made); true for a weapon that fires none."""
    assert actor.index is not None
    rule = _weapon(actor.index, weapon).properties.get(WeaponProperty.AMMUNITION)
    if rule is None:
        return True
    for candidate in actor.items:
        try:
            _ammunition(actor, weapon, rule, candidate.item_id)
        except AdjudicationRefusal:
            continue
        return True
    return False


def _title(record: str) -> str:
    return record.rsplit(".", 1)[-1].replace("_", " ").capitalize()


def _components(
    breakdown: dict[str, int], source: str
) -> tuple[tuple[str, int, str | None], ...]:
    return tuple(
        (key.replace("_", " ").capitalize(), value, source)
        for key, value in breakdown.items()
    )


KNOCKOUT_SOURCE = "play.damage_and_healing/knocking_out"


def _split_backstop(
    prepared: PreparedAttack, taken: DamageTaken, coordination: TurnCoordination | None
) -> None:
    """Split's resolution backstop on the damage as rolled (#231 M1)."""
    from afterworlds.pipeline.rpg import split

    target = prepared.target
    split.after_damage(
        target,
        (prepared.damage_type,),
        taken.taken,
        reaction_gone(coordination, target),
    )


def _damage_or_knockout(
    prepared: PreparedAttack,
    dice: DiceService,
    roller: tuple[str, str],
    amount: int,
    critical: bool,
    coordination: TurnCoordination | None = None,
    more: tuple[tuple[int, DamageType], ...] = (),
) -> DamageTaken:
    """The hit's damage. When it would reduce the target to 0 Hit Points and
    a knockout is available, knocking it out instead is the attacker's own
    result-triggered decision (CRD Issue 15b): a decision source (an
    action-resolution sequence) asks the Sojourner, with each option's
    effects computed here. A direct call without one keeps the selection.
    Split's backstop is judged first, so no knockout question precedes it
    (a knockout leaves the target at 0, so it Bloodies wherever the plain
    hit does)."""
    target, kind = prepared.target, prepared.damage_type
    light = prepared.selection.target_light
    plain = take_damage(target, amount, kind, critical=critical, light=light, more=more)
    _split_backstop(prepared, plain, coordination)
    if not prepared.knockout_available:
        return plain
    knocked = take_damage(
        target, amount, kind, critical=critical, knock_out=True, light=light, more=more
    )
    if knocked.outcome != "knocked_out":
        return plain  # the hit would not reduce the target to 0 Hit Points
    name = _title(prepared.weapon)
    choice = decide(
        dice,
        DecisionRequest(
            decider=roller,
            prompt=(
                f"Your {name.lower()} would drop the target to 0 Hit Points. Knock "
                "it out instead?"
            ),
            options=(
                DecisionOption(
                    "knock_out",
                    "Knock it out (it is left at 1 Hit Point, Unconscious)",
                    knocked.effects,
                ),
                DecisionOption("no_knock_out", "No, let the blow land", plain.effects),
            ),
            source_refs=(KNOCKOUT_SOURCE,),
        ),
    )
    if choice is None:
        return knocked if prepared.selection.knock_out else plain
    return knocked if choice == "knock_out" else plain


def roll(
    prepared: PreparedAttack,
    dice: DiceService,
    actor: TurnCharacter,
    coordination: TurnCoordination | None = None,
) -> RolledAttack:
    """Roll the attack; on a hit, roll damage and derive its effects."""
    index = actor.index
    assert index is not None
    natural = {
        f.face: f
        for f in facts_of(index, "play.d20_tests")
        if isinstance(f, NaturalRollOutcomeFact)
        and f.context is RollContext.ATTACK_ROLL
    }
    roller = ("character", str(actor.subject_id))
    weapon_name = _title(prepared.weapon)
    # Asked before the die: the roll extends Rage whatever its result.
    intent = _rage_intent(prepared, actor, dice, coordination)
    attack = request(
        dice,
        prepared.expression,
        RollRequest(
            purpose=RollPurpose.ATTACK,
            roller=roller,
            label=f"{weapon_name} attack",
            modifiers=_components(prepared.breakdown, prepared.weapon),
            dc=prepared.target_ac,
            naturals=tuple(
                sorted(
                    (
                        *(
                            (
                                face,
                                (
                                    "critical_success"
                                    if f.outcome.value == "hit" and f.critical_hit
                                    else (
                                        "success"
                                        if f.outcome.value == "hit"
                                        else "failure"
                                    )
                                ),
                            )
                            for face, f in natural.items()
                        ),
                        # Improved Critical's faces: a Critical Hit, which
                        # hits regardless of AC.
                        *(
                            (face, "critical_success")
                            for face in range(prepared.critical_from or 21, 21)
                            if face not in natural
                        ),
                    )
                )
            ),
            critical_on_success=bool(prepared.automatic_critical),
            source_refs=(Operation.WEAPON_ATTACK.value, prepared.weapon),
            options=tuple(
                (
                    f"finesse_{a.value}",
                    "equipment.weapons.finesse/finesse",
                    f"Use {a.value.capitalize()} instead (Finesse)",
                )
                for a in prepared.ability_options
                if a is not prepared.ability
            ),
        ),
    )
    face = natural.get(attack.chosen)
    total = attack.chosen + prepared.attack_modifier
    # Improved Critical (#231 M2): a Critical Hit, so it hits regardless of
    # any modifier or the target's AC, like a natural 20.
    improved = (
        face is None
        and prepared.critical_from is not None
        and attack.chosen >= prepared.critical_from
    )
    if face is not None:
        hit = face.outcome.value == "hit"
        critical = hit and face.critical_hit
    elif improved:
        hit = critical = True
    else:
        hit, critical = total >= prepared.target_ac, False
    # The target's Parry, on the die that stands and before anything the
    # hit would do (#231 M1): a take is a miss. A fixed outcome (a natural
    # 20, Improved Critical's face) no raised AC can undo.
    if hit and hit_reactions.parried(
        prepared.parry,
        prepared.target,
        dice,
        label=f"{weapon_name} attack",
        roller=roller,
        faces=attack.raw_rolls or (attack.chosen,),
        total=total,
        ac=prepared.target_ac,
        natural=face is not None or improved,
    ):
        hit = critical = False
    if hit and prepared.automatic_critical:
        critical = True
    if not hit:
        effects, result = _mastery_outcome(
            prepared, actor, dice, False, None, coordination
        )
        rage_effects, rage_result = _rage_outcome(
            prepared, actor, coordination, intent, result
        )
        grazed = (result or {}).get("damage")
        blessed = (
            _blessing(prepared, actor, str(grazed["outcome"]), dice)
            if isinstance(grazed, dict)
            else None
        )
        others = (
            _bystanders(prepared, actor, str(grazed["outcome"]), dice)
            if isinstance(grazed, dict)
            else ((), ())
        )
        return RolledAttack(
            prepared,
            attack.raw_rolls,
            attack.chosen,
            False,
            False,
            mastery_effects=tuple(effects),
            mastery_result=result,
            rage_effects=rage_effects,
            rage_result=rage_result,
            blessing_effects=(*(blessed[0] if blessed else ()), *others[0]),
            blessing_result=blessed[1] if blessed else None,
            bystander_results=others[1],
        )
    if prepared.sacred is not None:
        # Sacred Weapon: this hit's normal type or Radiant, asked before its
        # damage dice (#231 M2 Paladin); a hidden roll keeps the normal type.
        kind, imbued = channel_divinity.choose_type(
            prepared.sacred, prepared.damage_type, prepared.hidden, dice, roller
        )
        prepared = replace(prepared, damage_type=kind, sacred=imbued)
    rage_bonus = prepared.raging.damage_bonus if prepared.raging else 0
    counted: tuple[int, ...] = ()
    d = prepared.damage_dice
    savage_used, savage_by = _savage_choice(prepared, dice, actor)
    savage_result: dict[str, object] | None = (
        {"offered": True, "used": False, "by": savage_by}
        if prepared.riders is not None and prepared.riders.savage
        else None
    )
    if d is None:
        # A flat printed amount: no die to roll or to double on a Critical.
        rolled: tuple[int, ...] = ()
        base = prepared.flat_damage or 0
    else:
        count = d.count * (prepared.critical_multiplier if critical else 1)
        damage_roll = request(
            dice,
            f"{count}{d.die.value}",
            RollRequest(
                purpose=RollPurpose.DAMAGE,
                roller=roller,
                label=f"{weapon_name} damage",
                modifiers=(
                    *((("Damage", d.modifier, prepared.weapon),) if d.modifier else ()),
                    *(
                        (
                            (
                                f"{prepared.ability.value.capitalize()} modifier",
                                prepared.damage_modifier,
                                "play.damage_and_healing/damage_rolls",
                            ),
                        )
                        if prepared.damage_modifier
                        else ()
                    ),
                    *(
                        (("Rage Damage", rage_bonus, f"{rage.RAGE}/rage_damage"),)
                        if rage_bonus
                        else ()
                    ),
                ),
                source_refs=(prepared.weapon, "play.damage_and_healing/damage_rolls"),
                faces_counted=prepared.damage_die_floor is not None,
            ),
        )
        rolled, base, counted = _weapon_dice(prepared, damage_roll, count)
        if savage_used:
            rolled, base, counted, savage_result = _savage_second(
                prepared, dice, roller, count, (rolled, base, counted), savage_by
            )
    sneak_rolls, sneak_result, sneak_uses = _sneak_attack(
        prepared, dice, actor, critical
    )
    # Frenzy's and Colossus Slayer's dice (#231 M2), of the attack's type,
    # doubled on a Critical Hit; each takes its once-per-turn use.
    plan = prepared.riders
    multiplier = prepared.critical_multiplier if critical else 1
    me = SubjectRef(kind="character", subject_id=actor.subject_id)
    rider_rolls: dict[str, dict[str, object]] = {}
    rider_damage = 0
    rider_uses: list[TurnUseRef] = []
    for name, rolled_dice, key, where in (
        ("frenzy", plan.frenzy if plan else None, riders.FRENZY_USE, riders.FRENZY),
        (
            "colossus_slayer",
            plan.colossus if plan else None,
            riders.COLOSSUS_USE,
            f"{riders.HUNTERS_PREY}/colossus_slayer",
        ),
    ):
        if rolled_dice is None:
            continue
        label = "Frenzy damage" if name == "frenzy" else "Colossus Slayer damage"
        faces = _rider_dice(dice, actor, rolled_dice, multiplier, label, where)
        rider_damage += sum(faces)
        rider_rolls[name] = {
            "dice": f"{rolled_dice.count * multiplier}d{rolled_dice.die}",
            "rolled": list(faces),
        }
        rider_uses.append(TurnUseRef(by=me, key=key))
    if savage_result is not None:
        rider_rolls["savage_attacker"] = savage_result
        if savage_result["used"]:
            rider_uses.append(TurnUseRef(by=me, key=riders.SAVAGE_USE))
    # #231 M2 gear: a Basic Poison coating on the weapon or the ammunition
    # fired adds its typed dice of its own type, doubled on a Critical.
    from afterworlds.pipeline.rpg import gear_use

    used_ids = tuple(
        UUID(str(i))
        for i in (
            prepared.selection.weapon_item_id,
            (prepared.ammunition or {}).get("item_id"),
        )
        if i is not None
    )
    coated = gear_use.coating(actor, used_ids, prepared.damage_type.value)
    extra: tuple[tuple[int, DamageType], ...] = ()
    coat_effects: tuple[SheetEffect, ...] = ()
    if coated is not None:
        effect, fact = coated
        poison_dice = fact.dice
        where = f"{effect.source.record_key}/{effect.source.component_key}"
        die = str(getattr(poison_dice.die, "value", poison_dice.die))
        drawn = request(
            dice,
            f"{poison_dice.count * multiplier}{die}",
            RollRequest(
                purpose=RollPurpose.DAMAGE,
                roller=("character", str(actor.subject_id)),
                label="Basic Poison damage",
                source_refs=(where, "play.damage_and_healing/critical_hits"),
            ),
        )
        poison = max(0, drawn.chosen + poison_dice.modifier)
        extra = (
            (poison, DamageType(getattr(fact.damage_type, "value", fact.damage_type))),
        )
        coat_effects = (gear_use.spend_coating(actor, effect),)
        rider_rolls["basic_poison"] = {
            "dice": f"{poison_dice.count * multiplier}{die}",
            "rolled": list(drawn.raw_rolls),
            "damage": poison,
            "instance_id": effect.instance_id,
        }
    amount = max(
        prepared.minimum_damage,
        base + prepared.damage_modifier + rage_bonus + sum(sneak_rolls) + rider_damage,
    )
    # A character target's Uncanny Dodge or Deflect Attacks (#231 M2), on the
    # damage as rolled, before any knockout choice.
    answered = hit_defense.answer(
        prepared.defense,
        prepared.target,
        dice,
        [(amount, prepared.damage_type), *extra],
        label=f"{_title(prepared.weapon)} attack",
        light=prepared.selection.target_light,
    )
    amount = answered.parts[0][0]
    extra = tuple(answered.parts[1:])
    taken = _damage_or_knockout(
        prepared, dice, roller, amount, critical, coordination, more=extra
    )
    # Knocked out instead, it was never reduced to 0: nothing to save.
    taken = with_undead_fortitude(
        prepared.target,
        taken,
        dice,
        critical=critical,
        parts=((amount, prepared.damage_type), *extra),
    )
    effects, result = _mastery_outcome(prepared, actor, dice, True, taken, coordination)
    monk_effects, monk_result, monk_uses = _monk_outcome(
        prepared, actor, dice, taken, coordination
    )
    giant_effects: tuple[SheetEffect, ...] = ()
    giant_result = None
    if prepared.giant is not None:
        from afterworlds.pipeline.rpg import species_traits
        from afterworlds.services.dnd5e_state.turn import with_effects

        # After the hit's damage and its mastery (a Topple's Prone counts).
        mine = [e for e in effects if e.subject_id == prepared.target.subject_id]
        giant_effects, giant_result = species_traits.on_hit(
            prepared.giant,
            actor,
            with_effects(prepared.target, mine),
            taken,
            dice,
            coordination,
            hidden=prepared.hidden,
        )
    # Cunning Strike after the damage, only if Sneak Attack was dealt; a
    # Topple's or Open Hand's Prone already on the target counts.
    # Projected only when one was chosen: an unrelated attack's target is
    # never re-validated through with_effects.
    cunning_effects: list[SheetEffect] = []
    cunning_result: dict[str, object] | None = None
    if prepared.riders is not None and prepared.riders.cunning is not None:
        from afterworlds.services.dnd5e_state.turn import with_effects as _with

        landed = [
            e
            for e in (*effects, *monk_effects)
            if e.subject_id == prepared.target.subject_id
        ]
        cunning_effects, cunning_result = _cunning_outcome(
            replace(prepared, target=_with(prepared.target, landed)),
            dice,
            taken,
            bool(
                sneak_result
                and sneak_result.get("applied")
                and not sneak_result.get("cunning_strike_declined")
            ),
        )
        if (
            cunning_result
            and sneak_result
            and sneak_result.get("cunning_strike_declined")
        ):
            cunning_result = cunning_result | {"result": "declined"}
        from afterworlds.pipeline.rpg import withdraw

        if (
            cunning_result
            and cunning_result.get("result") == withdraw.WITHDREW
            and _owns_turn(actor, coordination)
        ):
            # #231 M2 party lane: "you move", though it spends no movement;
            # Steady Aim later this turn reads it ("haven't moved").
            rider_uses.append(TurnUseRef(by=me, key=withdraw.MOVED))
    # Grappler's Punch and Grab: the Grapple on this hit, after its damage.
    grab_effects, grab_result, grab_uses = _grab_outcome(prepared, actor, dice, taken)
    cunning_effects = [*cunning_effects, *grab_effects, *coat_effects]
    rider_uses += grab_uses
    rider_result: dict[str, object] = {
        **rider_rolls,
        **({"cunning_strike": cunning_result} if cunning_result else {}),
        **({"punch_and_grab": grab_result} if grab_result else {}),
    }
    rage_effects, rage_result = _rage_outcome(
        prepared, actor, coordination, intent, result
    )
    # Remarkable Athlete, once the Critical Hit's damage is dealt: the move
    # is staged after this record (:mod:`.withdraw`), so it follows the hit.
    athlete_result = (
        athlete_move.outcome(prepared.athlete, dice, actor) if critical else None
    )
    # On the final outcome: a knockout or a survival effect is no drop to 0.
    blessed = _blessing(prepared, actor, taken.outcome, dice)
    others = _bystanders(prepared, actor, taken.outcome, dice)
    return RolledAttack(
        prepared,
        attack.raw_rolls,
        attack.chosen,
        True,
        critical,
        rolled,
        taken,
        tuple(effects),
        result,
        rage_effects,
        rage_result,
        (*(blessed[0] if blessed else ()), *others[0]),
        blessed[1] if blessed else None,
        others[1],
        counted,
        sneak_rolls=sneak_rolls,
        sneak_result=sneak_result,
        turn_uses=(*sneak_uses, *monk_uses, *rider_uses),
        defense=answered,
        monk_effects=tuple(monk_effects),
        monk_result=monk_result,
        giant_effects=giant_effects,
        giant_result=giant_result,
        rider_effects=tuple(cunning_effects),
        rider_result=rider_result or None,
        athlete_result=athlete_result,
    )


def _weapon_dice(
    prepared: PreparedAttack, out: DiceResult, count: int
) -> tuple[tuple[int, ...], int, tuple[int, ...]]:
    """A roll of the weapon's damage dice: its faces, its amount with the
    dice's own modifier, and each die as Great Weapon Fighting counts it."""
    d = prepared.damage_dice
    assert d is not None  # noqa: S101 — the caller rolled them
    rolled, base = out.raw_rolls, out.chosen + d.modifier
    floor = prepared.damage_die_floor
    if floor is None:
        return rolled, base, ()
    # A reported total is the face of a single die; of several, it hides
    # which die showed what.
    faces = rolled if len(rolled) == count else (out.chosen,)
    if len(faces) != count:
        raise _refuse(
            RefusalKind.MISSING_STATE,
            f"{GREAT_WEAPON_FIGHTING} counts each damage die: report each die's face",
        )
    counted = tuple(max(face, floor) for face in faces)
    return rolled, base + sum(counted) - sum(faces), counted


_SAVAGE, _NO_SAVAGE = "savage_attacker", "no_savage_attacker"
_FIRST, _SECOND = "first_roll", "second_roll"


def _savage_choice(
    prepared: PreparedAttack, dice: DiceService, actor: TurnCharacter
) -> tuple[bool, str | None]:
    """Whether Savage Attacker is used on this hit, asked before its damage
    dice (#231 M2): the attacker's choice ("you can"), a companion's the
    GameMaster's; a hero's hidden hit asks nothing and its standing
    preference (``savage_attacker_hidden_hit``, set at gain) decides, absent
    not used. Without a decision source it is not used: never forced."""
    plan = prepared.riders
    if plan is None or not plan.savage:
        return False, None
    if prepared.hidden and actor.zero_hit_point_treatment is None:
        return plan.savage_prefers, "preference"
    weapon = _title(prepared.weapon)
    answer = decide(
        dice,
        DecisionRequest(
            decider=("character", str(actor.subject_id)),
            prompt=(
                f"Your hit can use Savage Attacker (once per turn): roll the "
                f"{weapon}'s damage dice twice and use either roll. Use it now?"
            ),
            options=(
                DecisionOption(_SAVAGE, "Roll the damage dice twice", ()),
                DecisionOption(
                    _NO_SAVAGE, "Not on this hit (keep it for this turn)", ()
                ),
            ),
            source_refs=(riders.SAVAGE_USE,),
        ),
    )
    return answer == _SAVAGE, "asked" if answer else "not_asked"


def _savage_second(
    prepared: PreparedAttack,
    dice: DiceService,
    roller: tuple[str, str],
    count: int,
    first: tuple[tuple[int, ...], int, tuple[int, ...]],
    by: str | None,
) -> tuple[tuple[int, ...], int, tuple[int, ...], dict[str, object]]:
    """Savage Attacker's second roll of the weapon's damage dice only (a
    Critical Hit's doubled dice included; no modifier or other die), and the
    roll used: the attacker's choice, or on a hidden hit the higher."""
    d = prepared.damage_dice
    assert d is not None  # noqa: S101 — the caller rolled them
    again = request(
        dice,
        f"{count}{d.die.value}",
        RollRequest(
            purpose=RollPurpose.DAMAGE,
            roller=roller,
            label=f"{_title(prepared.weapon)} damage, rolled again (Savage Attacker)",
            source_refs=(riders.SAVAGE_USE, prepared.weapon),
            faces_counted=prepared.damage_die_floor is not None,
        ),
    )
    second = _weapon_dice(prepared, again, count)
    if by == "preference":
        keep = _SECOND if second[1] > first[1] else _FIRST
    else:
        answer = decide(
            dice,
            DecisionRequest(
                decider=roller,
                prompt="Savage Attacker: which roll of the damage dice do you use?",
                options=(
                    DecisionOption(
                        _FIRST, f"The first: {list(first[0])} for {first[1]}", ()
                    ),
                    DecisionOption(
                        _SECOND, f"The second: {list(second[0])} for {second[1]}", ()
                    ),
                ),
                source_refs=(riders.SAVAGE_USE,),
            ),
        )
        # Rolled twice, the use is taken; unanswered, the first stands.
        keep = _SECOND if answer == _SECOND else _FIRST
    kept = second if keep == _SECOND else first
    result: dict[str, object] = {
        "offered": True,
        "used": True,
        "by": by,
        "rolls": [list(first[0]), list(second[0])],
        "kept": keep,
    }
    return kept[0], kept[1], kept[2], result


_SNEAK, _NO_SNEAK = "sneak_attack", "no_sneak_attack"
#: #231 M2 party lane: Sneak Attack dealt in full, its stated Withdraw
#: declined (the Rogue stays where it is).
_SNEAK_STAY = "sneak_attack_no_withdraw"


def _sneak_attack(
    prepared: PreparedAttack, dice: DiceService, actor: TurnCharacter, critical: bool
) -> tuple[tuple[int, ...], dict[str, object] | None, tuple[TurnUseRef, ...]]:
    """Sneak Attack on this hit (#231 M2 P1-02): the source's choice ("you
    can deal"), asked after the hit and before damage; a hidden attack asks
    nothing, and its standing preference (``sneak_attack_hidden_hit``, set
    at gain) decides; with none it is not applied. Without a decision source
    nothing is chosen, and it is not applied: never forced. Applied, its
    dice (doubled on a Critical Hit, ``critical_damage``) add to the hit's
    damage, of the weapon's type, and its once-per-turn use is taken."""
    sneak = prepared.sneak
    if sneak is None:
        return (), None, ()
    where = f"{SNEAK_ATTACK}/sneak_attack"
    # Cunning Strike's dice are removed before rolling (#231 M2).
    cunning = prepared.riders.cunning if prepared.riders else None
    paid = cunning[0].cost if cunning else 0
    count = (sneak.count - paid) * (prepared.critical_multiplier if critical else 1)
    with_cunning = (
        f", with Cunning Strike's {cunning[0].option} for {paid}{sneak.die}"
        if cunning
        else ""
    )
    # A companion's choice is the GameMaster's, asked even after a hidden die
    # (the sequence routes its decider there); only the hero's hidden hit
    # follows the hero's standing preference.
    full = sneak.count * (prepared.critical_multiplier if critical else 1)
    route = prepared.selection.withdraw_route
    withdraw_to = (
        route[-1] if cunning and cunning[0].option == "withdraw" and route else None
    )
    if withdraw_to is not None:
        # #231 M2 party lane: the answer confirms the stated destination, or
        # keeps the full dice and stays put; another square is a new Turn.
        with_cunning = f", Cunning Strike {paid}{sneak.die}"
    declined = False
    if prepared.hidden and actor.zero_hit_point_treatment is None:
        applied, how = sneak.prefers, "preference"
    else:
        answer = decide(
            dice,
            DecisionRequest(
                decider=("character", str(actor.subject_id)),
                prompt=(
                    f"Your hit can deal Sneak Attack ({count}{sneak.die}"
                    f"{with_cunning}). Deal it now?"
                ),
                options=(
                    DecisionOption(
                        _SNEAK,
                        f"Deal Sneak Attack ({count}{sneak.die}{with_cunning})"
                        + (f" and Withdraw to {withdraw_to}" if withdraw_to else ""),
                        (),
                    ),
                    *(
                        (
                            DecisionOption(
                                _SNEAK_STAY,
                                f"Deal Sneak Attack ({full}{sneak.die}) and stay "
                                "put (no Withdraw)",
                                (),
                            ),
                        )
                        if withdraw_to
                        else ()
                    ),
                    DecisionOption(
                        _NO_SNEAK, "Not on this hit (keep it for this turn)", ()
                    ),
                ),
                source_refs=(where,),
            ),
        )
        declined = answer == _SNEAK_STAY
        applied = answer == _SNEAK or declined
        how = "asked" if answer else "not_asked"
    if declined:
        count, cunning = full, None
    result: dict[str, object] = {"offered": True, "applied": applied, "by": how}
    if declined:
        result["cunning_strike_declined"] = True
    if not applied:
        return (), result, ()
    faces: tuple[int, ...] = ()
    if count:  # every die can go to Cunning Strike
        rolled = request(
            dice,
            f"{count}{sneak.die}",
            RollRequest(
                purpose=RollPurpose.DAMAGE,
                roller=("character", str(actor.subject_id)),
                label="Sneak Attack damage",
                source_refs=(where, "play.damage_and_healing/critical_hits"),
            ),
        )
        faces = rolled.raw_rolls if len(rolled.raw_rolls) == count else (rolled.chosen,)
    result |= {"dice": f"{count}{sneak.die}", "rolled": list(faces)}
    if cunning:
        result["cunning_strike_paid"] = f"{paid}{sneak.die}"
    use = TurnUseRef(
        by=SubjectRef(kind="character", subject_id=actor.subject_id),
        key=sneak.use_key,
    )
    return tuple(faces), result, (use,)


def _blessing(
    prepared: PreparedAttack, actor: TurnCharacter, outcome: str, dice: DiceService
) -> tuple[tuple[SheetEffect, ...], dict[str, object]] | None:
    """The attacker's Dark One's Blessing after this attack's damage ended in
    *outcome* (:func:`.fiend.after_reduction`)."""
    return fiend.after_reduction(
        actor,
        prepared.target,
        outcome,
        prepared.selection.target_is_enemy,
        dice,
        hidden=prepared.hidden,
    )


def _bystanders(
    prepared: PreparedAttack, actor: TurnCharacter, outcome: str, dice: DiceService
) -> tuple[tuple[SheetEffect, ...], tuple[dict[str, object], ...]]:
    """The named bystanders' Dark One's Blessing after this attack's damage
    ended in *outcome* (:func:`.fiend.bystander_gains`, #231 M1)."""
    return fiend.bystander_gains(
        prepared.bystanders,
        prepared.target,
        outcome,
        actor,
        dice,
        hidden=prepared.hidden,
    )


#: The player's declared intent: extend by this attack roll, only by a save
#: it forces (Topple), or not at all.
_BY_ATTACK, _BY_SAVE, _KEEP = "extend_rage", "extend_rage_if_save", "keep_rage"


def _rage_intent(
    prepared: PreparedAttack,
    actor: TurnCharacter,
    dice: DiceService,
    coordination: TurnCoordination | None,
) -> str | None:
    """The player's conditional intent to extend the Rage, for an attack in
    the extension window (``classes.md``:250): the standing election they
    made on entering it, applied alike to shown and hidden attacks; with
    none, asked before any die of a shown attack. Never whether the target
    qualifies, which is the GameMaster's private identification. A hidden
    roll never asks; without a decision source nothing is chosen. ``None``:
    no intent."""
    raged = prepared.raging
    if (
        raged is None
        or not raged.means
        or rage.extension_window(actor, coordination) is None
    ):
        return None
    elected = rage.election(actor)
    if elected is not None:
        if EffectExtensionMeans.ATTACK_ROLL_AGAINST_ENEMY in elected:
            return _BY_ATTACK
        return _BY_SAVE if elected else _KEEP
    if raged.hidden:
        return None
    options = [DecisionOption(_BY_ATTACK, "Yes, if this attack can extend it", ())]
    if (
        EffectExtensionMeans.FORCE_ENEMY_SAVING_THROW in raged.means
        and prepared.mastery is not None
        and prepared.mastery.save is not None
    ):
        options.append(
            DecisionOption(_BY_SAVE, "Only if it forces a saving throw (Topple)", ())
        )
    options.append(DecisionOption(_KEEP, "No, let it run its course", ()))
    return decide(
        dice,
        DecisionRequest(
            decider=("character", str(actor.subject_id)),
            prompt=(
                "Your Rage is active. Should this attack extend it to the end "
                "of your next turn if it can? It costs no Bonus Action."
            ),
            options=tuple(options),
            source_refs=(f"{rage.RAGE}/duration",),
        ),
    )


def _rage_outcome(
    prepared: PreparedAttack,
    actor: TurnCharacter,
    coordination: TurnCoordination | None,
    intent: str | None,
    mastery: dict[str, object] | None,
) -> tuple[tuple[SheetEffect, ...], dict[str, object] | None]:
    """The extension the declared *intent* earns, checked privately: an
    attack roll against an enemy, hit or miss; or a saving throw the attack
    actually forced on an enemy (Topple's, rolled on a hit)."""
    raged = prepared.raging
    if raged is None:
        return (), None
    out: dict[str, object] = {
        "effect": raged.instance_id,
        "damage_bonus": raged.damage_bonus,
        "intent": intent,
        "standing_election": rage.election(actor) is not None,
    }
    forced = mastery is not None and "save" in mastery
    means = raged.means
    earned = raged.target_is_enemy is True and (
        (
            intent == _BY_ATTACK
            and EffectExtensionMeans.ATTACK_ROLL_AGAINST_ENEMY in means
        )
        or (
            intent in (_BY_ATTACK, _BY_SAVE)
            and forced
            and EffectExtensionMeans.FORCE_ENEMY_SAVING_THROW in means
        )
    )
    if not earned:
        return (), {**out, "extended": False}
    return rage.attack_extension(actor, coordination), {**out, "extended": True}


def possible_conditions(
    proposal: RollProposal, subjects: dict[tuple[str, str], TurnSubject]
) -> dict[tuple[str, str], frozenset[ConditionKind]]:
    """Every condition this attack could apply, by subject, whatever the dice."""
    sel = proposal.weapon_attack
    if sel is None:
        return {}
    key = (sel.target.kind, str(sel.target.subject_id))
    target = subjects.get(key)
    if target is None:
        return {}
    knocked = {ConditionKind.UNCONSCIOUS} if sel.knock_out else set()
    if sel.mastery:
        # Topple's failed save leaves the target Prone.
        knocked.add(ConditionKind.PRONE)
    if sel.open_hand_technique == "topple" or sel.cunning_strike == "trip":
        knocked.add(ConditionKind.PRONE)
    if sel.cunning_strike == "poison":
        knocked.add(ConditionKind.POISONED)
    if sel.stunning_strike:
        knocked.add(ConditionKind.STUNNED)
    if sel.punch_and_grab:
        knocked.add(ConditionKind.GRAPPLED)
    return {key: damage_conditions(target) | knocked}


def moved_subjects(proposal: RollProposal) -> set[tuple[str, str]]:
    """Subjects this attack could move (Push, Open Hand's Push): a later
    operation's spatial facts about them, asserted before the move, are
    invalid (OD-15c-1)."""
    sel = proposal.weapon_attack
    if sel is None or (sel.push_ft is None and sel.open_hand_technique != "push"):
        return set()
    return {(sel.target.kind, str(sel.target.subject_id))}


def spatial_subjects(
    proposal: RollProposal, actor: TurnCharacter
) -> set[tuple[str, str]]:
    """The subjects this attack's spatial facts are about: attacker,
    target, and the named bystanders whose proximity it consumes."""
    sel = proposal.weapon_attack
    if sel is None:
        return set()
    named = (
        *(sel.hostiles_within_5_feet or ()),
        *(sel.allies_within_5_feet_of_target or ()),
        *(sel.auras_in_range or ()),
    )
    return {
        ("character", str(actor.subject_id)),
        (sel.target.kind, str(sel.target.subject_id)),
        *((r.kind, str(r.subject_id)) for r in named),
    }


def subject_key(subject: TurnSubject) -> tuple[str, str]:
    kind = "creature" if isinstance(subject, TurnCreature) else "character"
    return kind, str(subject.subject_id)


def topples(actor: TurnCharacter, sel: WeaponAttackSelection) -> bool:
    """Whether the selected weapon's printed mastery is Topple (a save)."""
    assert actor.index is not None
    item = next((i for i in actor.items if i.item_id == sel.weapon_item_id), None)
    if item is None:
        return False
    return any(
        isinstance(f, WeaponMasteryFact) and f.mastery is WeaponMastery.TOPPLE
        for f in facts_of(actor.index, item.record_key)
    )
