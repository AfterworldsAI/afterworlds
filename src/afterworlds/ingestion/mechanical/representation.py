"""Records, components, typed facts, and provenance — CRD Issue 5d, Decisions 3–4.

Everything here is keyed by **committed semantic keys**, never by position and
never by a derived identity. That ordering is deliberate: ADR-005d Decision 6
requires identity derivation to be acyclic, so the projection identity is
computed from this keyed content and the stable record/component/fact IDs are
derived from that identity afterwards (see :mod:`projection`). Nothing in this
module may contain a derived ID.

The typed fact union is closed. A structure that is not one of the declared
families is rejected — there is no generic dictionary, no expression string, no
numeric key-value bag to fall back on. When a component's meaning cannot be
reduced faithfully into a declared family, the honest answer is to bind exact
governing prose under a closed irreducibility reason, not to widen the union
into something that can hold anything.

Each family is justified by authority observed in the production SRD 5.2.1
release. The first four came from the required real-corpus canaries in #137:

* ``ability_check`` — the illusion canary's typed check/DC-source authority;
* ``creature_ability_score`` — the composite-creature canary's ability grid;
* ``spell_descriptor`` — the Wish and spell-scoped-creature canaries; and
* ``progression_entry`` — the class-progression-table canary.

The rest were added by the CRD Issue 5d production-authoring checkpoint, which
measured the full release and found substantive authority those four cannot
carry: creature defence, speed, and challenge; attack and damage lines; healing;
damage responses and conditions; action economy; resource and recharge cadence;
equipment descriptors; advantage/disadvantage; spell-slot progression; class
spell-list qualifiers; and stated scaling. Each family names the corpus shape
that justifies it.

Two rules bound that growth, and neither is negotiable:

* **Closed, always.** No generic dictionary, no expression string, no numeric
  key-value bag. A structure outside the declared families is rejected. When a
  component's meaning cannot be reduced faithfully, the honest answer is exact
  governing prose under a closed irreducibility reason.
* **Declarative, never executable.** :class:`ScalingFact` records *what the
  source says scales*; it is not a formula anything evaluates, and nothing here
  defines an adjudication parameter. The typed parameter contract for spell-slot
  upcasting and variable-resource recovery remains the recorded Known Unknown
  owned by an ADR-015b amendment.

This is still not a claim of corpus completeness. Full-corpus accounting has not
run, and #137 contract 3 names family groups that no observed shape has yet
forced. Each is added explicitly here when accounting surfaces it, or the
affected component is classified honestly as prose-bound. That obligation is met
no later than full-corpus closure; it is never met by widening the union into
something that can hold anything.

**Discharged by the conditions batch** (the 15 SRD conditions and the
``Condition`` glossary rule, accounted against the production SRD 5.2.1
release):

* *critical changes* — :class:`CriticalHitRuleFact`, from Paralyzed's and
  Unconscious's *"Any attack roll that hits you is a Critical Hit"* and the
  Champion's lowered threshold;
* *typed state effects* — :class:`StateEffectFact`, over a closed
  evidence-bound vocabulary.

**Narrowed but still deferred:**

* *targeting restrictions* — the batch forced three instances (Charmed's *"can't
  attack the charmer"*, Frightened's *"can't willingly move closer to the source
  of fear"*, Invisible's *"any effect that requires its target to be seen"*), and
  a corpus sweep of the restriction mechanics found their referents range over
  distances, creature relationships, spell schools, spatial areas, and effect
  properties. A closed vocabulary spanning those is a predicate language, so
  these are classified as affirmatively prose-bound under
  ``contextual_applicability`` rather than typed. The sweep, not the
  convenience, is the justification.

**Untouched:** contests, explicit probability, random-table selection,
eligibility, choices, sequencing.
"""

from __future__ import annotations

import re
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, fields, is_dataclass
from dataclasses import field as declared_field
from enum import StrEnum
from types import UnionType
from typing import Any, ClassVar, Union, cast, get_args, get_origin, get_type_hints

from afterworlds.ingestion.corpus.hashing import canonical_bytes, sha256_hex
from afterworlds.ingestion.mechanical.models import ComponentHandling

__all__ = [
    # Vocabularies
    "AbilityScore",
    "ActionCost",
    "AdvantageState",
    "AttackKind",
    "Attitude",
    "AutomaticOutcome",
    "ConditionEffectKind",
    "ConditionKind",
    "CriticalHitChange",
    "Currency",
    "DamageResponseKind",
    "DamageScope",
    "DamageType",
    "DcKind",
    "DieSize",
    "DurationKind",
    "FactFamily",
    "MovementMode",
    "ProficiencyBonusOperation",
    "ProficiencyBonusUse",
    "ProficiencyKind",
    "ProvenanceRole",
    "ProvenanceTargetKind",
    "RangeKind",
    "RecordKind",
    "RecoveryTrigger",
    "RelationshipKind",
    "RollActor",
    "RollContext",
    "ScalingBasis",
    "ScalingDirection",
    "ScalingEffect",
    "SpeedChange",
    "SpellSchool",
    "StateEffectKind",
    "TimeUnit",
    "WeaponCategory",
    "WeaponMastery",
    "WeaponProperty",
    # Shared typed value objects
    "DiceExpression",
    "Money",
    "Rational",
    "RollSpec",
    "SpellCastingTime",
    "SpellComponents",
    "SpellDuration",
    "SpellRange",
    # Typed fact families
    "AbilityCheckFact",
    "ActionEconomyFact",
    "ActionRestrictionFact",
    "AdvantageFact",
    "AttackRollFact",
    "AutomaticOutcomeFact",
    "ConditionEffectFact",
    "CriticalHitRuleFact",
    "CreatureAbilityScoreFact",
    "CreatureChallengeFact",
    "CreatureDefenseFact",
    "CreatureSpeedFact",
    "DamageFact",
    "DamageResponseFact",
    "DefaultAttitudeFact",
    "EquipmentDescriptorFact",
    "HealingFact",
    "MechanicalFact",
    "ProficiencyApplicationFact",
    "ProficiencyBonusBandFact",
    "ProficiencyBonusOperationLimitFact",
    "ProficiencyBonusUseFact",
    "ProgressionEntryFact",
    "ResourceRecoveryFact",
    "ScalingFact",
    "SpeedModificationFact",
    "SpellDescriptorFact",
    "SpellListQualifierFact",
    "SpellSlotProgressionFact",
    "StateEffectFact",
    "WeaponCategoryFact",
    "WeaponMasteryFact",
    "WeaponPropertyFact",
    # Keyed drafts
    "Applicability",
    "ApplicabilityKind",
    "Comparison",
    "ComponentOption",
    "ConditionLevelFact",
    "CreatureSize",
    "LevelDirection",
    "MovementAmount",
    "MovementCostFact",
    "MovementCostKind",
    "MovementPermissionFact",
    "MovementTransportFact",
    "ParticipantRole",
    "Phase",
    "QuantityMultiplierFact",
    "Sense",
    "SensoryCapabilityFact",
    "RoundingRule",
    "SizeComparison",
    "SizeRelation",
    "TrackedQuantity",
    "TransformationFact",
    "TransformedForm",
    "TransportKind",
    "applicability_violations",
    "ConditionRemovalRestrictionFact",
    "DamageModDirection",
    "DamageModificationFact",
    "DerivedQuantityFact",
    "EffectTerminationFact",
    "MeasureUnit",
    "RequiredQuantity",
    "DamageOutcome",
    "SizeKeyedQuantityFact",
    "SizeQuantity",
    "Skill",
    "SKILL_ABILITY",
    "TerminationScope",
    "TimePeriod",
    # Schema 6 — batch actions-1.
    "ActionAllowanceFact",
    "ActivationCostEligibilityFact",
    "AllowanceScope",
    "AttackRelativeTiming",
    "BenefitUseLimit",
    "COMPONENT_WIDE_PROSE",
    "CastingTimeThreshold",
    "CoverDegree",
    "EffectDurationFact",
    "EligibilitySubject",
    "EquipmentChange",
    "EquipmentChangeFact",
    "ExpendableResource",
    "GrantedActivity",
    "InterleavePoint",
    "MovementAllowanceBasis",
    "MovementAllowanceFact",
    "MovementInterleaveFact",
    "ObscurementState",
    "ReactionProvocationFact",
    "RecurringActionRequirementFact",
    "ResolutionTiming",
    "ResourceExpenditureFact",
    "RetryRestrictionFact",
    "SustainedState",
    "SustainedStateRequirementFact",
    "TriggeredReaction",
    "TriggeredResolutionFact",
    "FactQualifier",
    "Recurrence",
    "RecurrenceBoundary",
    "recurrence_violations",
    "build_casting_time_threshold",
    "build_consumption_band",
    "casting_time_meets",
    "component_damage_composition_violations",
    "component_participant_violations",
    "component_roll_outcome_violations",
    "fact_qualifier_target_key",
    "fact_qualifier_violations",
    "RECURRENCE_KEYS",
    "declared_meaning_violations",
    "invariant_manifest",
    "held_structure_violations",
    "size_comparison_violations",
    # Schema 9 — batch areas-of-effect-1.
    "AreaDimension",
    "AreaDimensionRequirementFact",
    "AreaExtentPattern",
    "AreaMovementSuspension",
    "AreaOriginFact",
    "AreaOriginInclusion",
    "AreaOriginInclusionFact",
    "AreaOriginKind",
    "AreaOriginMovementFact",
    "AreaOriginPlacement",
    "AreaWidthRelation",
    "AreaWidthRelationFact",
    "BlockedLineExclusionFact",
    "BlockedLineQuantifier",
    "InterveningObstruction",
    "RelocatedOrigin",
    "UnseenOriginRelocationFact",
    "UnseenPlacement",
    "BenefitOriginSide",
    "CoverBenefitOriginFact",
    "CoverDefense",
    "CoverDefensiveBonusFact",
    "CoverDegreeCombination",
    "CoverDegreeSelection",
    "CoverDegreeSelectionFact",
    "CoverOfferor",
    "CoverProvisionFact",
    "CoverTargetingProhibitionFact",
    "CoverageThreshold",
    "CoveredInteraction",
    "TargetingProhibition",
    "MovementComposition",
    "MovementCompositionFact",
    "MovementDepletionFact",
    "MovementDepletionResolution",
    "MovementDepletionTerminator",
    "MovementWindow",
    "SpecialSpeedFact",
    "SpecialSpeedListing",
    "SpeedChangePropagationFact",
    "SpeedDefinitionFact",
    "SpeedPropagationDuration",
    "SpeedPropagationMagnitude",
    "SpeedPropagationScope",
    "SpeedSelection",
    "SpeedSelectionFact",
    "SpeedSwitchAccounting",
    "SpeedSwitchLimitFact",
    "SpeedSwitchOutcome",
    "ComponentDraft",
    "ProseBindingDraft",
    "ProvenanceClaim",
    "RECORD_OWNED_REFERENCE",
    "RecordDraft",
    "ReferenceDraft",
    "ReferenceSituation",
    "RelationshipDraft",
    "RepresentationDraft",
    # Errors and helpers
    "MalformedFactPayloadError",
    "UncomparableCastingTimeError",
    "UnknownFactFamilyError",
    "UnsupportedRepresentationShapeError",
    "fact_from_payload",
    "fact_invariant_violations",
    "fact_key",
    "fact_payload",
    "REPRESENTATION_SCHEMA_VERSION",
    "representation_schema_hash",
    "representation_schema_payload",
    "prose_bindings_by_target_key",
]


class RecordKind(StrEnum):
    """Closed record vocabulary (#137 contract 3).

    ``CREATURE`` is the record kind for every creature stat block. Source
    ancestry such as *Animals* or *Monsters A–Z* is where a creature was found,
    not what kind of record it is, and rules-defined creature type is a
    descriptor rather than a kind.
    """

    GENERAL_RULE = "general_rule"
    GLOSSARY_RULE = "glossary_rule"
    CHARACTER_CREATION = "character_creation"
    CHARACTER_ADVANCEMENT = "character_advancement"
    CLASS = "class"
    CLASS_FEATURE = "class_feature"
    SPECIES = "species"
    BACKGROUND = "background"
    FEAT = "feat"
    EQUIPMENT = "equipment"
    SPELL = "spell"
    CONDITION = "condition"
    GAMEPLAY_TOOL = "gameplay_tool"
    MAGIC_ITEM = "magic_item"
    CREATURE = "creature"


class RelationshipKind(StrEnum):
    """Closed relationship vocabulary between records."""

    #: A record wholly contained by another, e.g. a spell-scoped stat block.
    SCOPED_WITHIN = "scoped_within"
    #: One record grants another, e.g. a progression level granting a feature.
    GRANTS = "grants"
    #: One record is required before another applies.
    PREREQUISITE = "prerequisite"
    #: A spell belongs to a class's spell list. Distinct from ``GRANTS``: a
    #: class spell list states *eligibility to prepare or know*, which is a
    #: membership classification, while ``GRANTS`` is a level-indexed
    #: entitlement the character actually receives. The production release
    #: carries 73 ``Spell | School | Special`` tables, all inside Classes, and
    #: neither of the other kinds says what they say.
    SPELL_LIST_MEMBER = "spell_list_member"
    #: A record is one of the entries a catalogue section prints, e.g. the
    #: Acolyte under *Backgrounds*. Distinct from ``SCOPED_WITHIN``, which
    #: says only where a record is contained and is read by no consumer: this
    #: says that naming the section names this entry, so a consumer selecting
    #: the section reaches it. It grants nothing, and the entry's own
    #: eligibility and prerequisites still govern. Schema 16, Owner Decision
    #: 2026-09-23.
    CATALOGUE_MEMBER = "catalogue_member"


class ReferenceSituation(StrEnum):
    """The character state one alternative destination of a citation is for.

    Schema 17, Owner Decisions 2026-10-01. A citation such as *"Check your
    class description in 'Classes'"* names one destination per class, and some
    name different destinations for different points in a character's life. Each
    member is a fact about the character the reader may or may not know; none is
    derived from another, so a reader that knows only some of them still gets
    every destination the rest leave open.
    """

    #: Total character level 1: the first class, at creation.
    INITIAL_CHARACTER = "initial_character"
    #: Any level gained after total character level 1, in any class.
    LATER_LEVEL = "later_level"
    #: Gaining the first level in a class other than the initial class.
    ENTERING_CLASS = "entering_class"
    #: Gaining a level in a class the character already has.
    ADVANCING_CLASS = "advancing_class"
    #: The character has levels in one class only.
    SINGLE_CLASS = "single_class"
    #: The character has levels in more than one class.
    MULTICLASS = "multiclass"


class ProvenanceTargetKind(StrEnum):
    """What a provenance claim attaches source text to."""

    RECORD = "record"
    COMPONENT = "component"
    FACT = "fact"
    #: A fact's own applicability qualifier. Distinct from ``FACT`` because a
    #: qualifier is meaning-bearing authority in its own right: the span that
    #: states *"unless you are Tiny or two or more sizes smaller than it"* is
    #: not the span that states the surcharge it limits, and an override that
    #: replaces the fact must not inherit — or discard — the qualifier's
    #: source. The remaining coordinates are identical to the fact's by
    #: design; the kind is what separates them.
    FACT_QUALIFIER = "fact_qualifier"
    PROSE_BINDING = "prose_binding"
    RELATIONSHIP = "relationship"
    REFERENCE = "reference"


class ProvenanceRole(StrEnum):
    """Whether a span *states* the claim or merely supports it.

    Contextual claims may overlap freely — several components can legitimately
    draw context from one sentence. Two primary claims over the same span
    cannot: that is two structures both asserting they are what the text says.
    """

    PRIMARY = "primary"
    CONTEXTUAL = "contextual"


class AbilityScore(StrEnum):
    STRENGTH = "strength"
    DEXTERITY = "dexterity"
    CONSTITUTION = "constitution"
    INTELLIGENCE = "intelligence"
    WISDOM = "wisdom"
    CHARISMA = "charisma"


class Skill(StrEnum):
    """The eighteen printed skills (``Playing the Game > Proficiency``).

    Derived from the source's own Skills table, not invented: the source prints
    the skill in parentheses after the ability — *"a DC 15 Dexterity (Stealth)
    check"* — and without this axis that check and *"Dexterity (Acrobatics)"*
    reduce to the same typed fact. Measured corpus-wide: 128 leaves across 11
    top-level sections state a skill-qualified check.

    Each member's governing ability is fixed by the same printed table and is
    enforced by :func:`roll_spec_violations`, so a mismatched pair is a
    build-time error rather than data a consumer has to second-guess.
    """

    ATHLETICS = "athletics"
    ACROBATICS = "acrobatics"
    SLEIGHT_OF_HAND = "sleight_of_hand"
    STEALTH = "stealth"
    ARCANA = "arcana"
    HISTORY = "history"
    INVESTIGATION = "investigation"
    NATURE = "nature"
    RELIGION = "religion"
    ANIMAL_HANDLING = "animal_handling"
    INSIGHT = "insight"
    MEDICINE = "medicine"
    PERCEPTION = "perception"
    SURVIVAL = "survival"
    DECEPTION = "deception"
    INTIMIDATION = "intimidation"
    PERFORMANCE = "performance"
    PERSUASION = "persuasion"


#: Each skill's governing ability, exactly as the Skills table prints it.
SKILL_ABILITY: Mapping[Skill, AbilityScore] = {
    Skill.ATHLETICS: AbilityScore.STRENGTH,
    Skill.ACROBATICS: AbilityScore.DEXTERITY,
    Skill.SLEIGHT_OF_HAND: AbilityScore.DEXTERITY,
    Skill.STEALTH: AbilityScore.DEXTERITY,
    Skill.ARCANA: AbilityScore.INTELLIGENCE,
    Skill.HISTORY: AbilityScore.INTELLIGENCE,
    Skill.INVESTIGATION: AbilityScore.INTELLIGENCE,
    Skill.NATURE: AbilityScore.INTELLIGENCE,
    Skill.RELIGION: AbilityScore.INTELLIGENCE,
    Skill.ANIMAL_HANDLING: AbilityScore.WISDOM,
    Skill.INSIGHT: AbilityScore.WISDOM,
    Skill.MEDICINE: AbilityScore.WISDOM,
    Skill.PERCEPTION: AbilityScore.WISDOM,
    Skill.SURVIVAL: AbilityScore.WISDOM,
    Skill.DECEPTION: AbilityScore.CHARISMA,
    Skill.INTIMIDATION: AbilityScore.CHARISMA,
    Skill.PERFORMANCE: AbilityScore.CHARISMA,
    Skill.PERSUASION: AbilityScore.CHARISMA,
}


class SpellSchool(StrEnum):
    ABJURATION = "abjuration"
    CONJURATION = "conjuration"
    DIVINATION = "divination"
    ENCHANTMENT = "enchantment"
    EVOCATION = "evocation"
    ILLUSION = "illusion"
    NECROMANCY = "necromancy"
    TRANSMUTATION = "transmutation"


class DcKind(StrEnum):
    """Where a check's difficulty class comes from.

    A missing source value is never invented. Two kinds carry a number and both
    are named here rather than left to a reader: ``FIXED`` is a stated DC, and
    ``HIGHER_OF_FIXED_OR_TARGET_ABILITY_SCORE`` states a floor the source prints
    beside the statistic it is compared against. Every other kind says *where
    the number comes from* rather than guessing one.

    **Schema 6 corrects the "only ``FIXED`` carries a number" rule** rather than
    working around it. ``Influence`` (p184) prints *"a default DC equal to 15 or
    the monster's Intelligence score, whichever is higher"*: the 15 is stated,
    so refusing to carry it would drop printed authority, and ``GAMEMASTER_SET``
    is false — only the *check* is GM-chosen, the DC is stated.
    """

    FIXED = "fixed"
    SPELL_SAVE_DC = "spell_save_dc"
    CONTESTED = "contested"
    GAMEMASTER_SET = "gamemaster_set"
    #: *"Make note of your check's total, which is the DC for a creature to find
    #: you with a Wisdom (Perception) check."* (``Hide``, p183). Schema 6.
    #: ``CONTESTED`` is the near miss and is false: a contest resolves two rolls
    #: against each other at one moment, while this records a value now and
    #: reuses it as a fixed DC later, by a different creature, repeatedly.
    RECORDED_CHECK_TOTAL = "recorded_check_total"
    #: *"a default DC equal to 15 or the monster's Intelligence score, whichever
    #: is higher"* (``Influence``, p184). Schema 6. ``dc_value`` carries the
    #: printed floor and ``dc_ability`` names the statistic it yields to.
    HIGHER_OF_FIXED_OR_TARGET_ABILITY_SCORE = "higher_of_fixed_or_target_ability_score"


class DieSize(StrEnum):
    """The closed set of dice the source rolls.

    A die is named, never a bare integer: ``d100`` and ``d10`` are different
    dice, and an open integer field would admit a ``d7`` the rules do not have.
    """

    D4 = "d4"
    D6 = "d6"
    D8 = "d8"
    D10 = "d10"
    D12 = "d12"
    D20 = "d20"
    D100 = "d100"

    @property
    def faces(self) -> int:
        """The highest number this die can roll.

        Derived from the member's own name rather than kept in a parallel
        table, so a die added to this union cannot arrive without its range.
        """
        return int(self.value[1:])


class DamageType(StrEnum):
    """The closed SRD damage-type vocabulary."""

    ACID = "acid"
    BLUDGEONING = "bludgeoning"
    COLD = "cold"
    FIRE = "fire"
    FORCE = "force"
    LIGHTNING = "lightning"
    NECROTIC = "necrotic"
    PIERCING = "piercing"
    POISON = "poison"
    PSYCHIC = "psychic"
    RADIANT = "radiant"
    SLASHING = "slashing"
    THUNDER = "thunder"


class DamageResponseKind(StrEnum):
    """How a creature or effect responds to a damage type."""

    RESISTANCE = "resistance"
    IMMUNITY = "immunity"
    VULNERABILITY = "vulnerability"


class AttackKind(StrEnum):
    """What kind of attack roll the source declares."""

    MELEE_WEAPON = "melee_weapon"
    RANGED_WEAPON = "ranged_weapon"
    MELEE_SPELL = "melee_spell"
    RANGED_SPELL = "ranged_spell"


class ActionCost(StrEnum):
    """The action-economy slot an effect consumes."""

    ACTION = "action"
    BONUS_ACTION = "bonus_action"
    REACTION = "reaction"
    LEGENDARY_ACTION = "legendary_action"
    #: Costs no part of the actor's economy — e.g. an ongoing trait.
    NONE = "none"
    #: The source states a cost its own vocabulary does not name. Never a
    #: stand-in for "we did not look": a component using this still carries the
    #: exact governing prose that says what actually happens.
    SPECIAL = "special"


class TimeUnit(StrEnum):
    """The closed time vocabulary for durations and casting times."""

    #: Suffocation states its floor in seconds — "(minimum of 30 seconds)" —
    #: while the derived value it floors is in minutes. Converting one into the
    #: other would record a value the source never printed, so both units are
    #: admitted and each stated amount keeps the unit it was written in.
    SECOND = "second"
    ROUND = "round"
    TURN = "turn"
    MINUTE = "minute"
    HOUR = "hour"
    DAY = "day"


class DurationKind(StrEnum):
    """How long an effect lasts, as the source states it."""

    INSTANTANEOUS = "instantaneous"
    TIMED = "timed"
    UNTIL_DISPELLED = "until_dispelled"
    SPECIAL = "special"


class RangeKind(StrEnum):
    """Where an effect can reach, as the source states it."""

    SELF = "self"
    TOUCH = "touch"
    RANGED = "ranged"
    SIGHT = "sight"
    UNLIMITED = "unlimited"
    SPECIAL = "special"


class MovementMode(StrEnum):
    """A creature's movement modes.

    Schema 3 admitted six of the seven. The mode list Playing the Game >
    Movement and Position prints — *"Your movement can include climbing,
    crawling, jumping, and swimming"* — names a fourth mode no earlier batch
    read, and schema 11 is the succession that reads that sentence, so
    ``JUMP`` arrives from the page that states it. Registered against schema
    11 in :data:`_SCHEMA_11_VOCABULARY_MEMBERS`, on the precedent schema 10
    set for :attr:`CoverDegree.HALF`: a schema-3-through-10 artifact carrying
    ``jump`` in a field those contracts already had is refused by
    :func:`post_schema_3_violations` on the member alone.

    The other six need no registry row and get none. They are schema-3
    members, and schema 3 predates the introduction manifest entirely.
    """

    WALK = "walk"
    BURROW = "burrow"
    CLIMB = "climb"
    #: Playing the Game > Movement and Position prints the mode list — "Your
    #: movement can include climbing, crawling, jumping, and swimming" — and
    #: Rules Glossary > Speed cross-references the same set, so this is a
    #: printed-vocabulary member rather than an inferred one.
    CRAWL = "crawl"
    FLY = "fly"
    #: The fourth mode of that same printed list, admitted by schema 11 with
    #: the batch that states it rather than transcribed ahead of it.
    JUMP = "jump"
    SWIM = "swim"


class ConditionKind(StrEnum):
    """The closed SRD condition vocabulary."""

    BLINDED = "blinded"
    CHARMED = "charmed"
    DEAFENED = "deafened"
    EXHAUSTION = "exhaustion"
    FRIGHTENED = "frightened"
    GRAPPLED = "grappled"
    INCAPACITATED = "incapacitated"
    INVISIBLE = "invisible"
    PARALYZED = "paralyzed"
    PETRIFIED = "petrified"
    POISONED = "poisoned"
    PRONE = "prone"
    RESTRAINED = "restrained"
    STUNNED = "stunned"
    UNCONSCIOUS = "unconscious"


class ConditionEffectKind(StrEnum):
    """What a component does with a condition."""

    #: The effect imposes the condition.
    APPLIES = "applies"
    #: The subject cannot receive the condition.
    IMMUNITY = "immunity"
    #: The effect removes the condition.
    REMOVES = "removes"


class RecoveryTrigger(StrEnum):
    """When a limited resource comes back."""

    SHORT_REST = "short_rest"
    LONG_REST = "long_rest"
    DAWN = "dawn"
    #: Recovered by rolling at least a stated minimum on a stated die.
    RECHARGE_ROLL = "recharge_roll"


class AdvantageState(StrEnum):
    """Whether a stated effect confers advantage or disadvantage."""

    ADVANTAGE = "advantage"
    DISADVANTAGE = "disadvantage"


class ProficiencyKind(StrEnum):
    """What a creature is proficient *with*, in the source's own four kinds.

    The Proficiency section names exactly these and treats each differently:
    a skill and a saving throw are proficiencies in a roll, a weapon and a
    tool are proficiencies with an object used to make one. Which specific
    skills, saves, weapons or tools a creature has is character state and
    lives on the sheet; this vocabulary names only the kinds the *rule*
    distinguishes.
    """

    SKILL = "skill"
    SAVING_THROW = "saving_throw"
    WEAPON = "weapon"
    TOOL = "tool"


class ProficiencyBonusOperation(StrEnum):
    """One arithmetic operation the source states a limit on.

    *"can't be added ... more than once"*, *"it can be multiplied only once
    and divided only once"*. Three operations, each with its own printed
    limit, and the multiplication and division are printed as happening
    *before* the addition.
    """

    ADD = "add"
    MULTIPLY = "multiply"
    DIVIDE = "divide"


class ProficiencyBonusUse(StrEnum):
    """One use of the Proficiency Bonus the section states without pairing it
    to a proficiency kind.

    *"The bonus is also used for spell attacks and for calculating the DC of
    saving throws for spells."* Two uses, in one sentence, and the sentence
    names no skill, saving throw, weapon or tool to hold them against -- which
    is why they are a vocabulary of their own rather than two more
    :class:`ProficiencyKind` members. Closed at exactly what that sentence
    prints: a use this vocabulary does not name is a use the section does not
    state.
    """

    SPELL_ATTACK = "spell_attack"
    SPELL_SAVE_DC = "spell_save_dc"


class RollContext(StrEnum):
    """Which roll a fact applies to.

    ``D20_TEST`` is the source's own umbrella term for all three of attack roll,
    ability check, and saving throw — *"When you make a D20 Test, the roll is
    reduced by 2 times your Exhaustion level"* (Exhaustion, p181), and
    *"the target has Advantage on D20 Tests"* (Spells). A rule stated about D20
    Tests is not three rules, and splitting it into three would invent a claim
    per context that the source states once.
    """

    ATTACK_ROLL = "attack_roll"
    ABILITY_CHECK = "ability_check"
    SAVING_THROW = "saving_throw"
    INITIATIVE = "initiative"
    D20_TEST = "d20_test"


class ParticipantRole(StrEnum):
    """Which of the two participants of a binary mechanic a claim is about.

    Closed at two members because every relation admitting it is binary: the
    record's own subject, and the single counterpart the owning mechanic
    *constitutively establishes*. Not an actor namespace, not a participant
    list, and never a semantic key standing in for an entity.

    ``COUNTERPART`` is admissible only where a closed structure in the same
    component establishes it — in this version, :class:`MovementTransportFact`
    and nothing else (see :func:`component_participant_violations`). That
    restriction is the whole reason this is not "some other entity the prose
    mentions": the counterpart is recovered from typed structure, never by
    reading a noun phrase out of the source.

    Deliberately not named for transport, because it is also the payer of a
    cost no transport is involved in — Prone spends *"half your Speed"* with no
    second party at all. Shared for the same reason :class:`RollSpec` is shared
    across families: the common thing is "which of two participants", and three
    spellings of it would drift.

    Deliberately not :class:`RollActor`. ``AGAINST_SUBJECT`` means "the one
    rolling against you", which is adversarial-roll semantics; a grappler rolls
    against nobody, and reusing that vocabulary would assert a relation the
    source does not state.
    """

    SUBJECT = "subject"
    COUNTERPART = "counterpart"


class TransportKind(StrEnum):
    """Whether a carrier may transport the carried creature, or does so always.

    Both members are instantiated by the corpus, and the distinction is stated
    rather than inferred: Grappled says the grappler *can* drag or carry — an
    option the carrier exercises — while Gelatinous Cube and Shambling Mound
    say the target *moves with* the carrier whenever it moves.
    """

    #: Grappled — "The grappler *can* drag or carry you when it moves".
    PERMITTED = "permitted"
    #: Gelatinous Cube, Shambling Mound — "the target moves with it".
    AUTOMATIC = "automatic"


class RoundingRule(StrEnum):
    """How a stated fractional quantity resolves to an integer.

    Two members because the corpus states exactly two. Rules Glossary >
    Round Down establishes the game-wide default and names the only exception
    form: *"Whenever you divide or multiply a number in the game, round down if
    you end up with a fraction, even if the fraction is one-half or greater.
    Some rules make an exception and tell you to round up."*

    ``DOWN`` is therefore a **derived value of a stated rule**, not a runtime
    arithmetic convention this schema is quietly relying on; ``UP`` is the
    marked case and is never inferred. Both are instantiated many times over —
    Prone and Mounting and Dismonting state ``DOWN`` locally, Multiclassing
    Spellcasting and Wizard Arcane Recovery state ``UP``.

    Declared as a shared vocabulary because damage, healing, and progression
    all state rounding too; only :class:`MovementCostFact` uses it in this
    version, and a later family adopting it must reuse this spelling rather
    than mint a second one.
    """

    DOWN = "down"
    UP = "up"


class RollActor(StrEnum):
    """Whose roll a fact is about — the axis the source states constantly.

    The Rules Glossary prints both polarities in one sentence: *"Attack rolls
    against you have Advantage, and your attack rolls have Disadvantage"*
    (Blinded, p177) versus *"Attack rolls against you have Disadvantage, and
    your attack rolls have Advantage"* (Invisible, p184). Those are opposite
    rules. Without this member they reduce to the same two facts, and a
    deterministic consumer reading the typed surface could not tell the two
    conditions apart.

    Measured corpus-wide, not inferred from the conditions: 60 occurrences of
    *"attack rolls against …"* across ten sections.

    Two members until schema 6, and the reasoning for stopping there is kept
    because it is still right about the case it addressed: *"the charmer has
    Advantage on any ability check to interact with you socially"* is a roll
    **directed at the subject** whose actor restriction is applicability prose
    on a ``MIXED`` component, and admitting a member for it would have widened
    the union on speculation.

    **Schema 6 admits a third member, and it is not that case.** ``Help``
    (pp182-183) confers a benefit on a roll that is neither the subject's nor
    directed at the subject: *"That ally has Advantage on the next ability check
    **they** make"* is the ally's own check, resolved against a DC, and *"giving
    Advantage to the next attack roll by one of your allies **against that
    enemy**"* is the ally's roll against a **third** creature. ``SUBJECT`` is
    false of both and ``AGAINST_SUBJECT`` is false of both, so under the
    two-member vocabulary the two arms of one stated choice produce identical
    typed authority — the exact collapse this axis exists to prevent.

    The member names a *beneficiary relationship*, not a participant slot: which
    creature's roll is affected, relative to the subject of the rule.
    """

    #: The subject of the rule makes the roll. "your attack rolls"
    SUBJECT = "subject"
    #: Someone else makes the roll against the subject. "attack rolls against you"
    AGAINST_SUBJECT = "against_subject"
    #: A creature allied to the subject makes the roll, and the roll is not
    #: directed at the subject. ``Help``, both arms. Schema 6.
    ALLY = "ally"


class AutomaticOutcome(StrEnum):
    """A D20 Test resolved without rolling.

    *"You automatically fail Strength and Dexterity saving throws"* (Paralyzed,
    Petrified, Stunned, Unconscious) and *"a chosen creature automatically
    succeeds on its saving throw"* (Classes). This is not advantage taken to an
    extreme; it is the absence of a roll, and 25 occurrences across five
    sections state it.
    """

    SUCCESS = "success"
    FAILURE = "failure"


class DamageScope(StrEnum):
    """Whether a damage response names a type or covers all of them.

    *"You have Resistance to all damage"* (Petrified, p186) is one claim about
    every damage type, not thirteen claims. Enumerating the thirteen would also
    be structurally invalid: each fact would need a ``PRIMARY`` provenance claim
    on the same span, which :mod:`validation` rejects as conflicting primary
    claims.
    """

    #: The source names one damage type.
    SPECIFIC = "specific"
    #: The source says "all damage", optionally with named exceptions.
    ALL = "all"


class SpeedChange(StrEnum):
    """How a rule alters the subject's Speed.

    *"Your Speed is 0 and can't increase"* appears in five conditions and 15
    times corpus-wide; *"Speed is reduced by 15 feet"* / *"Speed is halved"*
    another 19 times across six sections.
    """

    SET_TO = "set_to"
    REDUCED_BY = "reduced_by"
    HALVED = "halved"


class CriticalHitChange(StrEnum):
    """How a rule changes when an attack roll is a Critical Hit.

    The *critical changes* family #137 contract 3 names.
    ``AUTOMATIC_ON_HIT``: *"Any attack roll that hits you is a Critical Hit"*
    (Paralyzed and Unconscious). ``THRESHOLD_LOWERED``: *"Your attack rolls …
    can score a Critical Hit on a roll of 19 or 20"* (Champion, Classes).
    """

    AUTOMATIC_ON_HIT = "automatic_on_hit"
    THRESHOLD_LOWERED = "threshold_lowered"


class StateEffectKind(StrEnum):
    """The closed set of typed state effects observed as stated rules.

    Closed and evidence-bound, exactly like every other vocabulary here: a
    member is admitted only with siblings in more than one section, so this
    cannot become a key/value bucket for whatever a batch could not otherwise
    type. Counts are corpus-wide occurrences of the stated rule, not of the
    words.
    """

    #: "Your Concentration is broken." — 7 across Spells, Glossary, Magic Items.
    CONCENTRATION_BROKEN = "concentration_broken"
    #: "You can't speak." — Glossary and Spells (the Monsters A-Z matches are a
    #: *Languages* descriptor, "understands Draconic but can't speak", and are
    #: deliberately not counted here).
    CANNOT_SPEAK = "cannot_speak"
    #: "you drop whatever you're holding" — Glossary and Spells (×3).
    DROPS_HELD_OBJECTS = "drops_held_objects"
    #: "You're unaware of your surroundings." — Glossary and Spells. The
    #: thinnest member admitted: two instances in two sections.
    UNAWARE_OF_SURROUNDINGS = "unaware_of_surroundings"
    #: "You die if your Exhaustion level is 6." — the death transition itself,
    #: separate from whatever threshold triggers it. 86 occurrences across 8
    #: sections, including Playing the Game's Instant Death rules.
    DIES = "dies"
    #: "you cease aging" — Petrified, and Imprisonment's "it doesn't age".
    #: Two instances in two sections: as thin as UNAWARE_OF_SURROUNDINGS, and
    #: admitted on the same bar rather than on a lower one.
    AGING_SUSPENDED = "aging_suspended"


class Sense(StrEnum):
    """A perceptual capability a rule grants or removes.

    SIGHT and HEARING are what Blinded and Deafened remove. The vocabulary is
    printed rather than inferred: Blindsight, Darkvision, Tremorsense and
    Truesight are Rules Glossary entries, and Blindsight's own text ties
    sight-capability to the condition — "you can see ... even if you have the
    Blinded condition". Only the two members conditions-1 instantiates are
    declared; the printed senses are the extension seam, not decoration, and a
    batch that grants one adds it with its own evidence.
    """

    SIGHT = "sight"
    HEARING = "hearing"


class LevelDirection(StrEnum):
    """Whether a condition-level change adds or removes levels."""

    GAIN = "gain"
    REMOVE = "remove"


class MovementCostKind(StrEnum):
    """What a stated movement cost is charged against."""

    #: "each foot of movement costs 1 extra foot" — a rate change.
    PER_FOOT_SURCHARGE = "per_foot_surcharge"
    #: "spend an amount of movement equal to half your Speed" — a lump cost.
    EXPENDITURE = "expenditure"


class MovementAmount(StrEnum):
    """How the source states a movement amount."""

    FEET = "feet"
    HALF_SPEED = "half_speed"


class TransformedForm(StrEnum):
    """What a transformation turns its subject into."""

    #: Petrified; True Polymorph's "If you turn a creature into an object".
    OBJECT = "object"
    #: Wild Shape, Animal Shapes, and the Monsters A-Z shape-shift traits.
    CREATURE_FORM = "creature_form"


class TrackedQuantity(StrEnum):
    """A quantity the source tests against a threshold or multiplies.

    Closed, and deliberately not a general variable namespace: each member is a
    quantity the corpus states a rule about directly.
    """

    #: "if your Speed is 0" — Prone, and Playing the Game > Dropping Prone.
    SPEED = "speed"
    #: "if your Exhaustion level is 6" / "reaches 0".
    CONDITION_LEVEL = "condition_level"
    #: "Your weight increases by a factor of ten."
    WEIGHT = "weight"


class Comparison(StrEnum):
    """How a quantity is tested against a stated value."""

    #: "if your Exhaustion level is 6", "if your Speed is 0".
    EQUALS = "equals"
    #: "When your Exhaustion level reaches 0".
    REACHES = "reaches"
    #: "drinks less than half the required water for a day".
    LESS_THAN = "less_than"


class TerminationScope(StrEnum):
    """What an effect-termination fact ends.

    One member, and stated as a scope rather than as a named effect on purpose:
    a vocabulary whose members each named one SRD clause would be exactly the
    clause-shaped overfitting this union refuses. ``OWNING_EFFECT`` says "the
    thing this component is about stops", which is what Burning's *"you can
    extinguish fire on yourself"* and *"the fire also goes out"* both state.
    """

    OWNING_EFFECT = "owning_effect"


class DamageModDirection(StrEnum):
    """Whether a stated modification scales damage down or up.

    Falling's *"any damage resulting from the fall is halved"* and the
    Resistance/Vulnerability rules in *Playing the Game* are the two: a factor
    alone would leave the direction implied by whether it is below or above one,
    which is a meaning the schema never declared.
    """

    REDUCE = "reduce"
    INCREASE = "increase"


class MeasureUnit(StrEnum):
    """The closed unit vocabulary for a size-keyed quantity requirement.

    Printed by the tables themselves — gallons of water, pounds of food — rather
    than invented. A quantity with no unit is a number whose meaning depends on
    which table a reader happened to be looking at.
    """

    GALLON = "gallon"
    POUND = "pound"


class DistanceUnit(StrEnum):
    """The closed unit vocabulary for a stated distance.

    Schema 5, and separate from :class:`MeasureUnit` on purpose: that vocabulary
    is volumes and masses drawn from the requirement tables, and folding a
    distance into it would let a size-keyed water requirement state itself in
    feet. One member, because the SRD prints every distance in feet.
    """

    FOOT = "foot"


class TimePeriod(StrEnum):
    """The period a stated requirement is measured over."""

    DAY = "day"


class RequiredQuantity(StrEnum):
    """A consumable the source keys to a printed per-size requirement table.

    Shared with :class:`SizeKeyedQuantityFact`, so this is the vocabulary of
    *what the table states*, not a vocabulary of the two clauses that test it.
    """

    WATER = "water"
    FOOD = "food"


class DamageOutcome(StrEnum):
    """Whether a stated effect turns on damage having been taken.

    *"unless it avoids taking any damage from the fall"* (Falling), *"ends early
    ... if it takes any damage"* (Classes), *"It wakes up if it takes any
    damage"* (Spells) — 25 rules across six top-level sections test a damage
    result rather than a roll result, which is why this is not
    ``AutomaticOutcome``.
    """

    ANY_DAMAGE = "any_damage"
    NO_DAMAGE = "no_damage"


class RecurrenceBoundary(StrEnum):
    """The closed set of boundaries at which a stated effect repeats.

    Measured corpus-wide, not taken from one batch: 88 rules across seven
    top-level sections state a turn boundary — *"at the start of each of its
    turns"* (Burning), *"at the end of each of your turns"* (Spells) — and the
    day boundary is the same shape at the cadence the hazards state their
    accrual at.
    """

    START_OF_TURN = "start_of_turn"
    END_OF_TURN = "end_of_turn"
    END_OF_DAY = "end_of_day"


class Phase(StrEnum):
    """When, relative to the owning effect's life, a component applies."""

    WHILE_ACTIVE = "while_active"
    #: "When this condition ends, you remain Prone." 34 occurrences across 4
    #: sections in the "when the spell/effect/condition ends" form.
    ON_END = "on_end"


# ---------------------------------------------------------------------------
# Schema 6 vocabularies — CRD Issue 5d, batch actions-1
# ---------------------------------------------------------------------------
#
# Declared as one block rather than scattered beside their kin because they
# arrive together and are read together. ``actions-1`` is the first content
# whose subject *grants, spends and sequences* an economy rather than
# describing a state, and these are the closed sets that do it. Each names the
# printed record and clause that forced it; none is admitted on speculation.


class AllowanceScope(StrEnum):
    """Per what an allowance is counted.

    Not a duration. *"On your turn, you can take one action"* renews per turn;
    *"one weapon when you make an attack"* renews per attack; a Readied
    Reaction is granted once per exercise of the mechanic granting it. How long
    the grant then lasts is an :class:`EffectDurationFact` beside it, because
    ``Ready`` states both in one sentence and one field would lose one.
    """

    #: Once per exercise of the mechanic stating it — ``Attack``'s *"you can
    #: make one attack roll"*, ``Ready``'s granted Reaction.
    OWNING_EFFECT = "owning_effect"
    #: *"On your turn, you can take one action."* (``Action``, p176)
    TURN = "turn"
    #: *"one weapon when you make an attack"* (``Attack``, p177) — renewed per
    #: attack of an action that may make several.
    ATTACK = "attack"


class GrantedActivity(StrEnum):
    """What an allowance grants where no action-economy slot is what is granted.

    Deliberately **disjoint from** :class:`ActionCost` rather than a superset of
    it. Two vocabularies admitting overlapping values render identically in
    :func:`representation_schema_payload` — no payload carries a type tag — so a
    second spelling of ``action`` would be indistinguishable from the first on
    the wire. :class:`ActionAllowanceFact` therefore states exactly one of the
    two axes, and this holds only what the economy vocabulary has no member for.
    """

    #: *"you can make one attack roll"* (``Attack``, p177). Not
    #: :class:`AttackRollFact`, which records a stat block's printed *"Melee
    #: Attack Roll: +5"* and requires a to-hit bonus this record never prints.
    ATTACK_ROLL = "attack_roll"
    #: *"You can either equip or unequip one weapon when you make an attack"*
    #: (``Attack``, p177) — the count. The change itself is
    #: :class:`EquipmentChangeFact`.
    EQUIPMENT_CHANGE = "equipment_change"


class EquipmentChange(StrEnum):
    """Taking a weapon in hand, or putting it away.

    Printed rather than inferred: *"Equipping a weapon includes drawing it from
    a sheath or picking it up. Unequipping a weapon includes sheathing, stowing,
    or dropping it."* (``Attack``, p177) defines both terms in the source's own
    words.
    """

    EQUIP = "equip"
    UNEQUIP = "unequip"


class AttackRelativeTiming(StrEnum):
    """When, relative to the attack it accompanies, a change happens.

    *"You do so either before or after the attack."* (``Attack``, p177) — a
    stated binary, and the second axis of one permitted set. Flattening the two
    axes into four options is the exact permitted set and collapses no meaning.
    """

    BEFORE = "before"
    AFTER = "after"


class MovementAllowanceBasis(StrEnum):
    """Which of the subject's own speeds a granted movement budget equals.

    Never a number. *"The increase equals your Speed after applying any
    modifiers"* (``Dash``, p180) states a quantity no integer can carry: a fixed
    number would be false for every creature but one, :class:`MovementAmount`
    admits only ``FEET`` and ``HALF_SPEED``, and a doubling is a different
    claim. :class:`SpeedModificationFact` changes Speed rather than granting
    budget measured by it.
    """

    #: *"equals your Speed after applying any modifiers"* (``Dash``); ``Ready``'s
    #: *"move up to your Speed"*.
    OWN_SPEED = "own_speed"
    #: *"If you have a special speed, such as a Fly Speed or Swim Speed, you can
    #: use that speed instead of your Speed"* (``Dash``, p180). The source names
    #: no single mode — *"such as"* — so neither does this.
    OWN_SPECIAL_SPEED = "own_special_speed"


class InterleavePoint(StrEnum):
    """Where an already-budgeted movement may be spent.

    A sequencing permission, not a grant: the movement is the subject's own and
    already paid for, and this says where inside another action it may be placed.
    """

    #: *"you can use some or all of that movement to move between those
    #: attacks"* (``Attack``, p177), of an action that makes more than one.
    REPEATED_ATTACKS = "repeated_attacks"


class ResolutionTiming(StrEnum):
    """When a triggered effect resolves, relative to its trigger."""

    #: *"you can either take your Reaction right after the trigger finishes or
    #: ignore the trigger"* (``Ready``, p187).
    IMMEDIATELY_AFTER_TRIGGER = "immediately_after_trigger"


class TriggeredReaction(StrEnum):
    """A named reaction another creature's rules give it.

    Distinct from :class:`ActionCost`'s ``REACTION``, which is a slot *the
    subject* spends. This names the printed reaction a subject's action may or
    may not provoke in somebody else — a claim ``ActionRestrictionFact`` cannot
    make, since it states a slot the subject cannot use.
    """

    #: *"your movement doesn't provoke Opportunity Attacks"* (``Disengage``,
    #: p181). ``Opportunity Attack`` is its own Rules Glossary entry.
    OPPORTUNITY_ATTACK = "opportunity_attack"


class SustainedState(StrEnum):
    """A state the subject must keep up for an ongoing effect to continue.

    Three claims are kept apart because the source keeps them apart:
    :class:`StateEffectKind`'s ``CONCENTRATION_BROKEN`` is the negative *event*,
    :attr:`SpellDescriptorFact.concentration` is what a *spell* prints in its
    own descriptor, and this is a duty an *action* imposes — *"you must maintain
    Concentration while you do so"* (``Magic``, p185) and *"holding on to the
    spell's magic requires Concentration"* (``Ready``, p187).
    """

    #: ``Concentration`` is its own Rules Glossary entry (p179).
    CONCENTRATION = "concentration"


class Attitude(StrEnum):
    """A monster's stance toward a player character, as the glossary prints it.

    The **printed closure**, not the subset one entry uses: *"A monster has a
    starting attitude toward a player character: Friendly, Hostile, or
    Indifferent."* (``Attitude``, p177) enumerates the class in one line, and
    each member has its own Rules Glossary entry (pp182-184).

    Admitted for :class:`DefaultAttitudeFact`, which states one of these as the
    default. The two attitudes that state an influence-check bias state it as
    an :class:`AdvantageFact` on a ``MIXED`` component instead, exactly as
    Charmed's social clause does, so nothing here carries an attitude a
    creature currently *has* — that would be runtime state this module does not
    model.
    """

    FRIENDLY = "friendly"
    HOSTILE = "hostile"
    INDIFFERENT = "indifferent"


class AreaOriginKind(StrEnum):
    """What the source says an area of effect's origin *is*.

    Two members, because the class prints two. The general rule states a
    location — *"An area of effect has a point of origin, a location from which
    the effect's energy erupts."* (``Area of Effect``, p176) — and five of the
    six shapes restate it of themselves. ``Emanation`` states the other: it
    *"extends in straight lines from a creature or an object in all
    directions."* (p180), and its own inclusion clause names that origin again
    as *"(creature or object)"*.

    The general rule and the ``Emanation`` rule therefore coexist as two facts
    over one vocabulary rather than as one rule with a footnote. Neither is
    written as an exception to the other, because the source writes neither that
    way.
    """

    POINT = "point"
    CREATURE_OR_OBJECT = "creature_or_object"


class AreaExtentPattern(StrEnum):
    """How the source says an area extends from its origin.

    One member per printed opening clause, carrying the whole clause rather than
    a shortened form of it. A member that dropped ``Cone``'s *"in a direction
    its creator chooses"* would lose who chooses, and one that dropped
    ``Line``'s *"and covers an area defined by its width"* would lose what the
    line covers — in each case the dropped phrase is the mechanic.

    ``Cube`` and ``Cylinder`` share :attr:`STRAIGHT_LINES` because that is all
    their opening clauses state about extending; what distinguishes them is
    where their point of origin sits, which is :class:`AreaOriginPlacement`.
    """

    STRAIGHT_LINES = "straight_lines"
    STRAIGHT_LINES_IN_A_DIRECTION_ITS_CREATOR_CHOOSES = (
        "straight_lines_in_a_direction_its_creator_chooses"
    )
    STRAIGHT_LINES_IN_ALL_DIRECTIONS = "straight_lines_in_all_directions"
    STRAIGHT_LINES_OUTWARD_IN_ALL_DIRECTIONS = (
        "straight_lines_outward_in_all_directions"
    )
    STRAIGHT_PATH_ALONG_ITS_LENGTH_COVERING_THE_AREA_ITS_WIDTH_DEFINES = (
        "straight_path_along_its_length_covering_the_area_its_width_defines"
    )


class AreaOriginPlacement(StrEnum):
    """Where a shape's own rule says to position its point of origin.

    The umbrella defers to the shapes — *"The rules for each shape specify how
    to position its point of origin."* — and exactly two of them answer with a
    position. ``Cone`` answers with a *direction* instead, which is extent;
    ``Line`` and ``Sphere`` state neither; ``Emanation`` has no point to place,
    because its origin is a creature or an object. Those four carry no placement
    at all rather than a placeholder one, which is why the field is nullable.

    **No coordinates and no grid.** *"anywhere on a face of the Cube"* and
    *"the center of the circular top or bottom"* are the source's words for a
    position, not a position this projection computes; nothing here converts
    them into squares, offsets or units.
    """

    ANYWHERE_ON_A_FACE_OF_THE_CUBE = "anywhere_on_a_face_of_the_cube"
    CENTER_OF_THE_CIRCULAR_TOP_OR_BOTTOM = "center_of_the_circular_top_or_bottom"


class AreaDimension(StrEnum):
    """A parameter *name* the effect that creates an area must specify.

    The name, and only the name. **No unit and no value.** Every one of the six
    parameter clauses is prefixed *"The effect that creates a … specifies"*, so
    the values arrive with the spell or feature, not with the shape; and no
    substantive clause in this class prints a unit — the one "feet" in the
    section is ``Cone``'s worked example, which is supporting authority.
    :class:`DistanceUnit` is deliberately *not* referenced by this vocabulary or
    by :class:`AreaDimensionRequirementFact` for that reason.

    ``Emanation`` and ``Sphere`` are separate members rather than one shared
    one: ``Emanation`` specifies *"the distance it extends"*, while ``Sphere``
    specifies *"the distance it extends as the radius of the Sphere"* — the
    second names what the distance *is*, and dropping that would make the two
    clauses identical when the source prints them differently.
    """

    MAXIMUM_LENGTH = "maximum_length"
    SIZE_THE_LENGTH_OF_EACH_SIDE = "size_the_length_of_each_side"
    RADIUS_OF_THE_BASE = "radius_of_the_base"
    HEIGHT = "height"
    DISTANCE_IT_EXTENDS = "distance_it_extends"
    DISTANCE_IT_EXTENDS_AS_THE_RADIUS = "distance_it_extends_as_the_radius"
    LENGTH = "length"
    WIDTH = "width"


class AreaOriginInclusion(StrEnum):
    """Whether an area's own origin lies inside the area.

    Both printed forms, and the second carries its qualification whole. All four
    shapes that exclude their origin state *"unless its creator decides
    otherwise"*; a bare ``EXCLUDED`` would drop the creator's control, which is
    a stated mechanic and not a caveat. ``Cylinder`` and ``Sphere`` include
    theirs unconditionally and state no such clause.
    """

    INCLUDED = "included"
    EXCLUDED_UNLESS_ITS_CREATOR_DECIDES_OTHERWISE = (
        "excluded_unless_its_creator_decides_otherwise"
    )


class AreaWidthRelation(StrEnum):
    """A stated relation between an area's width and a point along its length.

    One member, because ``Cone`` states one relation and no other shape in this
    class states any: *"A Cone's width at any point along its length is equal to
    that point's distance from the point of origin."*

    A single-member vocabulary is accepted precedent in this union —
    :class:`TerminationScope`, :class:`DistanceUnit`, :class:`TimePeriod` — and
    the ``attitudes-1`` rejection of one was narrower than it reads: it applied
    where the source printed a three-member closure in one line and the batch
    proposed admitting only the member it used. There is no wider printed
    closure here to admit.

    The relation is *named*, not evaluated. Nothing in this module computes a
    width from a distance; a consumer that wants a number reads the relation and
    the length its own effect supplies.
    """

    EQUAL_TO_THAT_POINTS_DISTANCE_FROM_THE_POINT_OF_ORIGIN = (
        "equal_to_that_points_distance_from_the_point_of_origin"
    )


class AreaMovementSuspension(StrEnum):
    """An effect character that stops an Emanation moving with its origin.

    Both printed exceptions, and only those: *"An Emanation moves with the
    creature or object that is its origin unless it is an instantaneous or a
    stationary effect."*

    Not members of :class:`DurationKind`. "Stationary" is not a duration, and
    widening an accepted vocabulary to hold it would change what every accepted
    duration means; "instantaneous" overlaps a duration the corpus states
    elsewhere, but here it is one arm of a two-arm printed exception and is
    admitted as that arm rather than as a cross-reference this batch has not
    read.
    """

    INSTANTANEOUS_EFFECT = "instantaneous_effect"
    STATIONARY_EFFECT = "stationary_effect"


class BlockedLineQuantifier(StrEnum):
    """How many lines to a location must be blocked before it drops out.

    One member, and the member *is* the quantifier: *"If **all** straight lines
    extending from the point of origin to a location in the area of effect are
    blocked, that location isn't included in the area of effect."*

    Stating the rule without it would read as "a blocked line excludes", which
    is a different and far larger exclusion — the shorthand loses the quantifier
    and the loss is not visible in the result. The source states no threshold
    short of all, so none is invented; what this vocabulary guarantees is that
    the threshold it *does* state is carried in the payload rather than left to
    a reader's summary of it.
    """

    ALL_STRAIGHT_LINES_FROM_THE_POINT_OF_ORIGIN = (
        "all_straight_lines_from_the_point_of_origin"
    )


class UnseenPlacement(StrEnum):
    """The placement half of the unseen-origin rule's printed conjunction.

    *"If the creator of an area of effect places it at an unseen point and an
    obstruction … is between the creator and that point …"* — this member is the
    first conjunct. It is a field of its own on
    :class:`UnseenOriginRelocationFact` rather than an entry in a list, so that
    the conjunction is structural: a fact stating only one of the two halves
    cannot be constructed at all.
    """

    AT_AN_UNSEEN_POINT = "at_an_unseen_point"


class InterveningObstruction(StrEnum):
    """The obstruction half of the same printed conjunction.

    The second conjunct — *"an obstruction—such as a wall—is between the creator
    and that point"*. *"such as a wall"* is the source's example rather than a
    closure over obstruction kinds, so no obstruction vocabulary is invented
    from it.
    """

    BETWEEN_THE_CREATOR_AND_THE_POINT = "between_the_creator_and_the_point"


class RelocatedOrigin(StrEnum):
    """Where the point of origin comes into being when both conjuncts hold.

    *"… the point of origin comes into being on the near side of the
    obstruction."* The result is stated as a value rather than read off the
    family's name, for the reason :class:`MovementTransportFact` gives: a
    consumer must not have to know a naming convention to read authority.
    """

    NEAR_SIDE_OF_THE_OBSTRUCTION = "near_side_of_the_obstruction"


class MovementWindow(StrEnum):
    """When a stated movement allowance is available.

    *"the distance in feet the creature can cover when it moves on its turn"*
    (Rules Glossary > Speed, p188) · *"On your turn, you can move a distance
    equal to your Speed or less."* (Playing the Game > Combat > Movement and
    Position, p14). Both printings put the whole allowance inside one turn, and
    that ceiling is the claim neither :class:`RecurrenceBoundary` nor
    :class:`Phase` can carry: those name an *instant* a thing happens at, and
    this names the interval a budget is spent across.

    One member, because the two sites state one window. A rule that granted
    movement over some other interval would add its own member here rather than
    re-mean this one.
    """

    OWN_TURN = "own_turn"


class MovementDepletionTerminator(StrEnum):
    """An event at which spending a movement allowance stops.

    *"until it is used up or until you are done moving, whichever comes first"*
    (Movement and Position, p14). Two printed terminators, stated as two
    members rather than as one disjunctive member, so a consumer can tell which
    of them ended a move.
    """

    #: *"until it is used up"* — the allowance itself reaching zero.
    ALLOWANCE_USED_UP = "allowance_used_up"
    #: *"until you are done moving"* — the mover stopping with budget left.
    DONE_MOVING = "done_moving"


class MovementDepletionResolution(StrEnum):
    """How a set of stated terminators resolves against each other.

    *"whichever comes first"*. Carried as its own field rather than left to a
    reader's assumption: first-wins and last-wins are different rules, and the
    page states one of them. Each depletion fact carries it, because the
    relation is true of each terminator the sentence names.
    """

    WHICHEVER_COMES_FIRST = "whichever_comes_first"


class SpeedSelection(StrEnum):
    """A permission the subject has over which of its speeds it uses.

    *"If you have more than one speed, choose which one to use when you move;
    you can switch between the speeds during your move."* (Speed, p188). Two
    permissions in one sentence, separated by a semicolon, and genuinely
    distinct: the first is a choice made at the start, the second is a change
    made partway through.
    """

    CHOOSE_BEFORE_MOVING = "choose_before_moving"
    SWITCH_DURING_MOVE = "switch_during_move"


class SpeedSwitchAccounting(StrEnum):
    """How the distance still available on a newly chosen speed is established.

    *"Whenever you switch, subtract the distance already moved from the new
    speed. The result determines how much farther you can move."* (Speed,
    p188). Names the stated procedure; it does not perform it. No arithmetic
    happens here and no distance is stored — see #137 "Out of scope" and
    ADR-005d Decision 11.
    """

    SUBTRACT_DISTANCE_ALREADY_MOVED = "subtract_distance_already_moved"


class SpeedSwitchOutcome(StrEnum):
    """What a nonpositive result of that accounting means.

    *"If the result is 0 or less, you can't use the new speed during the
    current move."* A **prohibition on using the speed**, which is not the same
    rule as clamping a remaining distance to zero: a clamped speed is still the
    speed being used, and the page says it may not be used at all.
    """

    FORBIDS_USING_THE_NEW_SPEED = "forbids_using_the_new_speed"


class SpeedPropagationScope(StrEnum):
    """Which of the subject's other speeds a change to Speed carries to.

    *"any special speed you have"* (Changes to Your Speeds, p188) — every one
    the subject has, named by no mode in particular. Deliberately not a
    :class:`MovementMode`: naming modes here would close a set the sentence
    leaves open, and the worked examples it prints (a Climb Speed reduced to 0,
    a Fly Speed halved) are illustrations of the general rule rather than its
    membership.
    """

    EVERY_SPECIAL_SPEED = "every_special_speed"


class SpeedPropagationMagnitude(StrEnum):
    """How large the carried change is.

    *"increases or decreases by an equal amount"*. Equality to the stated
    change, not a number: the amount is whatever the originating effect was,
    which no integer can state ahead of it — the same reason
    :class:`MovementAllowanceBasis` carries no number.
    """

    EQUAL_AMOUNT = "equal_amount"


class SpeedPropagationDuration(StrEnum):
    """How long the carried change lasts.

    *"for the same duration"*. Its own field beside the magnitude, because the
    page states two things about the carried change and a single member saying
    both would let a consumer that needed one of them read the other. Distinct
    from :class:`EffectDurationFact`, which names a boundary an effect ends at;
    this names equality to another effect's duration, which
    :class:`RecurrenceBoundary` has no member for.
    """

    SAME_DURATION = "same_duration"


class SpecialSpeedListing(StrEnum):
    """How a named special speed appears in the sentence that names it.

    *"Some creatures have special speeds, such as a Burrow Speed, Climb Speed,
    Fly Speed, or Swim Speed, each of which is defined in this glossary."*
    (Speed, p188). *"such as"* makes the list open, so each member named is
    recorded as one instance of an open list rather than as an element of a
    closed vocabulary of special speeds. A fifth special speed printed
    elsewhere is admitted by the batch that reads it and contradicts nothing
    stated here.
    """

    NAMED_IN_A_NON_EXHAUSTIVE_LIST = "named_in_a_non_exhaustive_list"


class MovementComposition(StrEnum):
    """How a mode of movement may make up a move.

    *"These different modes of movement can be combined with your regular
    movement, or they can constitute your entire move."* (Movement and
    Position, p14). Two stated compositions, and the *"or"* is inclusive of
    both being separately permitted rather than a choice the source resolves.
    """

    COMBINED_WITH_REGULAR_MOVEMENT = "combined_with_regular_movement"
    ENTIRE_MOVE = "entire_move"


class CoverDefense(StrEnum):
    """The defence a degree of cover raises by a stated bonus.

    One member. Both printings of the benefit name exactly two beneficiaries —
    *"+2 bonus to AC and Dexterity saving throws"* — and a saving throw is
    already a vocabulary this module has (:class:`AbilityScore`), so this names
    the other one. AC is not a roll: :class:`RollContext` has no member for it
    and inventing one would claim the source asks for a roll it never asks for.

    It is a required field rather than a flag or a naming convention, so the
    *"and"* in the printed benefit is structural — see
    :class:`CoverDefensiveBonusFact`.
    """

    ARMOR_CLASS = "armor_class"


class TargetingProhibition(StrEnum):
    """What Total Cover forbids, in the source's own words.

    One member, and *"directly"* is load-bearing. The table prints *"Can't be
    targeted directly"* and the glossary prints *"can't be targeted
    directly"* — not *"can't be attacked"* and not *"can't be affected"*. An
    area of effect that includes a target behind Total Cover is a different
    question this record does not answer, and a member spelled
    ``CANNOT_BE_TARGETED`` would silently answer it.

    Kept apart from :class:`ActionRestrictionFact`, which restricts
    action-economy slots rather than what may be chosen as a target.
    """

    DIRECT_TARGETING = "direct_targeting"


class CoverOfferor(StrEnum):
    """What the Cover table's *"Offered By"* column names for a degree.

    Two members, because the source prints two and prints them asymmetrically:
    Half Cover is offered by *"Another creature or an object"*, and both
    Three-Quarters and Total Cover by *"An object"*. The asymmetry is the rule,
    so it is carried rather than normalised into one member.

    Deliberately **not** :class:`AreaOriginKind`, whose
    ``CREATURE_OR_OBJECT`` member reads the same and means something else — what
    an area of effect's point of origin may sit on. Reusing it would merge two
    vocabularies the source keeps apart, for the reason
    :class:`ObscurementState` gives about :class:`CoverDegree`.

    The values keep the printed articles. ``Walls, trees, creatures, and other
    obstacles`` (p15) is open exemplification and no vocabulary is invented from
    it; this column is the closed statement.
    """

    ANOTHER_CREATURE_OR_AN_OBJECT = "another_creature_or_an_object"
    AN_OBJECT = "an_object"


class CoverageThreshold(StrEnum):
    """How much of the target the offeror must cover, for a degree.

    The three printed thresholds: *"covers at least half of the target"*,
    *"covers at least three-quarters of the target"*, *"covers the whole
    target"*.

    Named rather than numeric, by sufficiency rather than by prohibition. Two of
    the three are exact fractional thresholds and the page prints them as
    fractions, so a :class:`Rational` with a :class:`Comparison` beside it would
    state them faithfully too: recording a printed threshold is exact
    declarative data, not the runtime measurement #137 puts out of scope. The
    reason for a closed vocabulary is that the numeric shape buys nothing here.
    The source prints exactly three thresholds, each carrying its comparison
    inside the printed phrase, and no rule in this population varies one,
    derives one or compares two — so three members say everything the page says
    on one axis instead of two, leave no fourth value to invent, and let *"the
    whole target"* stay the phrase the page prints. Nothing here measures:
    a consumer that has a geometry reads the threshold and applies it with its
    own.
    """

    AT_LEAST_HALF = "at_least_half"
    AT_LEAST_THREE_QUARTERS = "at_least_three_quarters"
    WHOLE_TARGET = "whole_target"


class CoveredInteraction(StrEnum):
    """What the directionality rule is about.

    One member, and the breadth is the source's: *"an attack or other effect"*.
    Splitting it into an attack member and an effect member would assert a
    distinction the clause declines to make, and narrowing it to attacks would
    drop the half the clause adds.

    The first conjunct of the printed conjunction — see
    :class:`CoverBenefitOriginFact`.
    """

    AN_ATTACK_OR_OTHER_EFFECT = "an_attack_or_other_effect"


class BenefitOriginSide(StrEnum):
    """Where that attack or effect must originate for cover to help.

    The second conjunct: *"only when an attack or other effect originates on the
    opposite side of the cover"*. Opposite to the target, which is what "the
    cover" is between; the side is named, never computed. Nothing here holds a
    position.
    """

    OPPOSITE_SIDE_OF_THE_COVER = "opposite_side_of_the_cover"


class CoverDegreeSelection(StrEnum):
    """Which degree applies when more than one does.

    One member — *"benefits only from the most protective degree"* (p179),
    *"only the most protective degree of cover applies"* (p15).

    **No rank over the three degrees is stated here, and none is invented.**
    Neither printing orders Half, Three-Quarters and Total; each states the
    selection rule and leaves "most protective" to be read from the benefits
    themselves, which :class:`CoverDefensiveBonusFact` and
    :class:`CoverTargetingProhibitionFact` carry. A rank field would be a
    comparison this record makes up, and choosing a degree for a scene is a
    consumer's job in any case (#137 "Out of scope").
    """

    MOST_PROTECTIVE = "most_protective"


class CoverDegreeCombination(StrEnum):
    """What may not be done with two applicable degrees.

    One member: *"the degrees aren't added together"* (p15). The second half of
    the same printed statement the glossary prints only the first half of, and a
    required field beside :class:`CoverDegreeSelection` rather than a fact of
    its own — see :class:`CoverDegreeSelectionFact`.
    """

    NOT_ADDED_TOGETHER = "not_added_together"


class ExpendableResource(StrEnum):
    """A resource a rule states is, or is not, spent.

    An expenditure *event*, which is why :class:`SpellSlotProgressionFact` —
    a printed progression table — cannot carry it.
    """

    #: *"you don't expend a spell slot"* (``Magic``, p185).
    SPELL_SLOT = "spell_slot"
    #: *"expending any resources used to cast it"* (``Ready``, p187) — the
    #: source's own collective term. Enumerating it would invent a list this
    #: record does not print.
    CASTING_RESOURCES = "casting_resources"
    #: Schema 35 (CRD Issue 15d C23): *"you can expend it to reroll any
    #: die"* (Heroic Inspiration, ``Playing the Game``).
    HEROIC_INSPIRATION = "heroic_inspiration"


class EligibilitySubject(StrEnum):
    """What an activation-cost eligibility rule ranges over."""

    #: *"a spell that has a casting time of an action"* (``Magic``, p185);
    #: *"To be readied, a spell must have a casting time of an action"*
    #: (``Ready``, p187).
    SPELL = "spell"
    #: *"When an object requires an action for its use"* (``Utilize``, p191).
    OBJECT = "object"


class BenefitUseLimit(StrEnum):
    """How a conferred benefit is used up, where the source states a limit.

    Never a bare count. *"Advantage on the **next** ability check they make"*
    (``Help``, p182) fixes *which* roll, not merely how many: a one-use benefit
    could be held back for a later qualifying roll, and this cannot.
    """

    NEXT_QUALIFYING_ROLL = "next_qualifying_roll"


class ObscurementState(StrEnum):
    """A printed degree of obscurement.

    ``Heavily Obscured`` is its own Rules Glossary entry (p182). Kept apart from
    :class:`CoverDegree` because the source keeps them apart — obscurement is
    about vision, cover about attacks and Dexterity saves — and ``Hide``
    disjoins them precisely because two *different* states both permit hiding.
    One merged vocabulary would assert a union the source never makes.
    """

    HEAVILY_OBSCURED = "heavily_obscured"


class CoverDegree(StrEnum):
    """A printed degree of cover.

    Schema 6 admitted the two degrees ``Hide`` (p183) states, and said of the
    third that it "is outside this batch's cut and is admitted by the batch that
    states it — the way :class:`ApplicabilityKind` and :class:`TimeUnit` already
    gained members across a succession". Schema 10 is that batch: ``Cover``
    (p179) and ``Cover`` ("Playing the Game" > "Combat", p15) both print
    *"three degrees of cover"* and both name Half Cover first, so the member
    arrives from the pages that state it rather than from a page no projection
    had read.

    **The vocabulary is now at its printed closure and stays there.** Both
    printings state the cardinality — *"There are three degrees of cover"* — so
    no separate cardinality fact states it: the closure is this enum's own
    membership, on the precedent :data:`_SCHEMA_8_VOCABULARY_MEMBERS` states for
    :class:`Attitude`, which is admitted at its printed closure including
    members no fact instantiates.

    The member is registered against schema 10 rather than schema 6, and schema
    6's row is frozen to the pair it actually admitted — see
    :data:`_SCHEMA_6_VOCABULARY_MEMBERS`. A schema-6 or schema-9 artifact
    carrying ``half`` is refused by :func:`post_schema_3_violations`, which is
    the whole point of registering a member against the succession that added
    it.
    """

    HALF = "half"
    THREE_QUARTERS = "three_quarters"
    TOTAL = "total"


class CreatureSize(StrEnum):
    """The printed size categories — Rules Glossary > Size."""

    TINY = "tiny"
    SMALL = "small"
    MEDIUM = "medium"
    LARGE = "large"
    HUGE = "huge"
    GARGANTUAN = "gargantuan"


class SizeRelation(StrEnum):
    """The direction of a relative size comparison."""

    SMALLER = "smaller"
    LARGER = "larger"


class ApplicabilityKind(StrEnum):
    """The closed set of conditions under which a component applies.

    Each member ranges over a vocabulary that is already closed. A condition
    the source states over anything else is not admitted here and its span
    stays UNRESOLVED — that refusal is what keeps this from becoming a
    predicate language.
    """

    QUANTITY_THRESHOLD = "quantity_threshold"
    SIZE_COMPARISON = "size_comparison"
    TRIGGER = "trigger"
    PHASE = "phase"
    #: "On a successful check, any damage ... is halved" — 112 rules / 9 sections.
    ROLL_OUTCOME = "roll_outcome"
    #: "unless it avoids taking any damage from the fall" — 25 rules / 6 sections.
    DAMAGE_OUTCOME = "damage_outcome"
    #: "drinks less than half the required water for a day". The operand is the
    #: record's own printed requirement table, not world-state judgement.
    CONSUMPTION_THRESHOLD = "consumption_threshold"
    #: "A creature that eats nothing for 5 days".
    ELAPSED_DURATION = "elapsed_duration"
    #: Schema 6. *"if you have the Incapacitated condition"* (``Dodge``, p181),
    #: over the already-closed :class:`ConditionKind`.
    CONDITION_STATE = "condition_state"
    #: Schema 6. *"If your Concentration is broken"* (``Magic`` p185, ``Ready``
    #: p187), over the already-closed :class:`StateEffectKind`. Two kinds rather
    #: than one, because a condition and a state effect are two closed
    #: vocabularies and no closed union of them exists.
    EFFECT_STATE = "effect_state"
    #: Schema 6. *"while you're Heavily Obscured"* (``Hide``, p183).
    OBSCUREMENT = "obscurement"
    #: Schema 6. *"behind Three-Quarters Cover or Total Cover"* (``Hide``, p183).
    COVER = "cover"
    #: Schema 6. A **flat** set of complete applicability values of possibly
    #: different kinds, satisfied when any member is.
    #:
    #: Strictly weaker than a predicate language, and deliberately so: no
    #: nesting, no conjunction, no negation of a sub-term, no operators. It
    #: exists because the source states disjunctions **across** kinds that a
    #: homogeneous set cannot reach — ``Dodge``'s *"if you have the Incapacitated
    #: condition **or** if your Speed is 0"* joins a condition state to a
    #: quantity threshold, and ``Hide``'s prerequisite joins an obscurement to
    #: two cover degrees.
    #:
    #: What it still refuses is the point. ``Hide``'s four-way stop list — two
    #: of whose arms are fiction no closed vocabulary reaches — cannot be stated
    #: here, because a flat disjunction cannot hold an untypeable arm. That
    #: clause stays honest prose, which is the refusal that keeps this from
    #: becoming the predicate language the module already declined to build.
    ANY_OF = "any_of"
    #: Schema 7. *"a spell that has a casting time of 1 minute or longer"*
    #: (``Magic``, p185), over :class:`CastingTimeThreshold` — a threshold on
    #: the printed casting-time descriptor, not on time elapsed in play.
    SPELL_CASTING_TIME = "spell_casting_time"


class Currency(StrEnum):
    """The closed SRD coin vocabulary."""

    CP = "cp"
    SP = "sp"
    EP = "ep"
    GP = "gp"
    PP = "pp"


class WeaponProperty(StrEnum):
    """The closed SRD weapon-property vocabulary.

    Each of these is also a rule record in its own right in the production
    release (``Ammunition``, ``Finesse``, ``Heavy``, ``Light``, … on p89). This
    enum is how a *weapon* cites one; the rule text itself lives in that record.
    """

    AMMUNITION = "ammunition"
    FINESSE = "finesse"
    HEAVY = "heavy"
    LIGHT = "light"
    LOADING = "loading"
    REACH = "reach"
    THROWN = "thrown"
    TWO_HANDED = "two_handed"
    VERSATILE = "versatile"


class WeaponCategory(StrEnum):
    """The closed SRD weapon category: *"Every weapon falls into a category:
    Simple or Martial."* (Weapons, printed 89).

    Melee or Ranged is a separate printed classification, not a category, and
    is deliberately not a member here.
    """

    SIMPLE = "simple"
    MARTIAL = "martial"


class WeaponMastery(StrEnum):
    """The closed SRD mastery-property vocabulary: the eight properties the
    *Mastery Properties* section defines (printed 90-91). Each is also a rule
    record in its own right; this enum is how a weapon names the one it has.
    """

    CLEAVE = "cleave"
    GRAZE = "graze"
    NICK = "nick"
    PUSH = "push"
    SAP = "sap"
    SLOW = "slow"
    TOPPLE = "topple"
    VEX = "vex"


# ---------------------------------------------------------------------------
# Schema 19 vocabularies -- CRD Issue 15c bounded d20 source contract
# ---------------------------------------------------------------------------
#
# Every member below is a value the independently reviewed raw candidate C5
# states (``.claude/review-notes/issue-15c-implementation/candidate-c5``). Where
# C5 printed a phrase rather than a token, the member is the phrase's closed
# reading and the correspondence is disclosed in the native preview's
# ``correspondence.md``; no member is a reading C5 does not state.


class TurnWhich(StrEnum):
    """Which turn a turn boundary names: *"its next turn"*, *"this turn"*."""

    NEXT = "next"
    THIS = "this"


class TurnOwner(StrEnum):
    """Whose turn a boundary or trigger belongs to, relative to the entry.

    ``source`` is the creature or effect the entry belongs to, ``target`` the
    creature it affects, ``subject`` the creature a rule is about, and
    ``caster`` the creature that cast the spell a stat block belongs to.
    """

    SOURCE = "source"
    TARGET = "target"
    SUBJECT = "subject"
    CASTER = "caster"


class EntrySection(StrEnum):
    """The stat-block section an entry is printed under."""

    TRAIT = "trait"
    ACTION = "action"
    BONUS_ACTION = "bonus_action"
    REACTION = "reaction"
    LEGENDARY_ACTION = "legendary_action"


class EntrySubject(StrEnum):
    """Whom a standing trait applies to, relative to the creature printing it."""

    SELF = "self"
    OTHERS = "others"
    SELF_AND_ALLIES = "self_and_allies"
    RIDER = "rider"
    AMULET_WEARER = "amulet_wearer"
    CASTER = "caster"


class CreatureAttackRange(StrEnum):
    """A creature attack's printed kind: *"Melee Attack Roll"*, *"Ranged
    Attack Roll"*, *"Melee or Ranged Attack Roll"*."""

    MELEE = "melee"
    RANGED = "ranged"
    MELEE_OR_RANGED = "melee_or_ranged"


class AttackAdvantageWhen(StrEnum):
    """The printed parenthetical on an attack bonus, *"(with Advantage if
    ...)"*. "Grappled by the <creature>" always names the attacking creature
    itself, so it is one member."""

    TARGET_MISSING_HIT_POINTS = "target_missing_hit_points"
    TARGET_GRAPPLED_BY_SOURCE = "target_grappled_by_source"
    FIRST_ROUND_OF_EACH_COMBAT = "first_round_of_each_combat"


class SizeInput(StrEnum):
    """Which input chooses a size-keyed damage row."""

    RECORDED_SIZE = "recorded_size"


class FormulaInput(StrEnum):
    """A runtime value a parameterized damage term adds."""

    SPELL_LEVEL = "spell_level"
    CASTER_SPELLCASTING_ABILITY_MODIFIER = "caster_spellcasting_ability_modifier"


class FormulaSubject(StrEnum):
    """Whose values a referenced formula is computed for."""

    CASTER = "caster"


class FormulaTerm(StrEnum):
    """A named term a printed formula sums."""

    SPELLCASTING_ABILITY_MODIFIER = "spellcasting_ability_modifier"
    PROFICIENCY_BONUS = "proficiency_bonus"
    ATTACK_ABILITY_MODIFIER = "attack_ability_modifier"


class RiderSubject(StrEnum):
    """Whom a hit or failure rider affects."""

    TARGET = "target"


class DamageMode(StrEnum):
    """Whether a conditional damage term is added to, or replaces, the hit's."""

    ADDITIONAL = "additional"
    INSTEAD = "instead"


class ForcedDirection(StrEnum):
    """The printed direction of a push or pull."""

    STRAIGHT_AWAY = "straight_away"
    STRAIGHT_TOWARD_SOURCE = "straight_toward_source"


class LinkEnd(StrEnum):
    """What ends a condition linked to another effect: *"until the grapple
    ends"*."""

    GRAPPLE_ENDS = "grapple_ends"


class TargetTag(StrEnum):
    """A creature tag a save's target clause or exclusion names: a creature
    type, a species, a tag (Demon) or *"enemy"*."""

    BEAST = "beast"
    CELESTIAL = "celestial"
    DEMON = "demon"
    ELF = "elf"
    ENEMY = "enemy"
    FIEND = "fiend"
    GIANT = "giant"
    HUMANOID = "humanoid"
    UNDEAD = "undead"


class SaveSuccess(StrEnum):
    """A printed success line: *"Half damage."* or *"Half damage only."*"""

    HALF_DAMAGE = "half_damage"
    HALF_DAMAGE_ONLY = "half_damage_only"


class ReuseLimitKind(StrEnum):
    """*"The <creature> can't take this action again until the start of its
    next turn."*"""

    ONCE_UNTIL_START_OF_OWN_TURN = "once_until_start_of_own_turn"


class AreaShape(StrEnum):
    """The area shapes C5's save targets print."""

    CONE = "cone"
    CYLINDER = "cylinder"
    EMANATION = "emanation"
    LINE = "line"
    SPHERE = "sphere"


class TargetExclusion(StrEnum):
    """*"that isn't currently affected by this <effect>"*."""

    CURRENTLY_AFFECTED_BY_THIS_EFFECT = "currently_affected_by_this_effect"


class AreaOriginAnchor(StrEnum):
    """*"originating from the <creature>"*."""

    SOURCE = "source"


class SourceEnvironment(StrEnum):
    """The source's environment a target clause requires."""

    UNDERWATER = "underwater"


class TargetsStatedBy(StrEnum):
    """A save whose participants are stated by its framing sentence."""

    FRAME = "frame"


class MultiattackCondition(StrEnum):
    """A printed condition on one Multiattack alternative."""

    USED_HASTEN_THIS_TURN = "used_hasten_this_turn"


class CountFormula(StrEnum):
    """A Multiattack count stated by a formula, not a number."""

    HALF_SPELL_LEVEL_ROUNDED_DOWN = "half_spell_level_rounded_down"
    HALF_SUMMONER_PROFICIENCY_BONUS_ROUNDED_UP = (
        "half_summoner_proficiency_bonus_rounded_up"
    )
    PER_HEAD = "per_head"


class UsageKind(StrEnum):
    """A stat-block entry's printed usage parenthetical."""

    RECHARGE = "recharge"
    PER_DAY = "per_day"
    LEGENDARY_ACTION_USES = "legendary_action_uses"
    FORM_ONLY = "form_only"
    REQUIRES_ENTRY = "requires_entry"


class CreatureForm(StrEnum):
    """A form a *"(<Form> Form Only)"* parenthetical names."""

    BAT = "bat"
    BEAR = "bear"
    BOAR = "boar"
    CELESTIAL = "celestial"
    CENTIPEDE = "centipede"
    FEY = "fey"
    FIEND = "fiend"
    HUMANOID = "humanoid"
    HYBRID = "hybrid"
    OBJECT = "object"
    RAT = "rat"
    SPIDER = "spider"
    TIGER = "tiger"
    VAMPIRE = "vampire"
    WOLF = "wolf"


class ObserverKind(StrEnum):
    """Who makes a check another creature's entry sets, as printed."""

    ANOTHER_CREATURE = "another_creature"
    A_CREATURE_THAT_HEARS_THE_SOUNDS = "a_creature_that_hears_the_sounds"
    A_HEARER = "a_hearer"


class ObserverPurpose(StrEnum):
    """What an observer check is made for, as printed."""

    TO_DISCERN_THE_SOUNDS_ARE_IMITATIONS = "to_discern_the_sounds_are_imitations"
    TO_NOTICE_THE_SUBJECT = "to_notice_the_subject"


class ContributorStated(StrEnum):
    """A trait's applicability stated as a sentence rather than a state."""

    FORCING_EFFECT_IS_A_SPELL_OR_MAGICAL = "forcing_effect_is_a_spell_or_magical"
    SUBJECT_IN_SUNLIGHT = "subject_in_sunlight"


class ContributorPurpose(StrEnum):
    """The purpose a check about the subject must have (Inscrutable)."""

    TO_ASCERTAIN_INTENTIONS_OR_SINCERITY = "to_ascertain_intentions_or_sincerity"


class SaveOverrideChooser(StrEnum):
    """Who chooses to apply a printed save override."""

    GAMEMASTER = "gamemaster"


class SaveOverrideOutcome(StrEnum):
    """The outcome a save override may substitute."""

    SUCCESS = "success"


class SaveOverrideTrigger(StrEnum):
    """When a save override may be used."""

    FAILED_SAVING_THROW = "failed_saving_throw"


class SaveOverrideUsage(StrEnum):
    """Which usage limit governs a save override."""

    PER_ENTRY_LIMIT = "per_entry_limit"


class SaveDamageScope(StrEnum):
    """The effects a save-damage override applies to (Evasion)."""

    HALF_DAMAGE_EFFECTS = "half_damage_effects"


class SaveDamageResult(StrEnum):
    """The damage a save-damage override substitutes."""

    NO_DAMAGE = "no_damage"
    HALF_DAMAGE = "half_damage"


class SurfaceKind(StrEnum):
    """The surfaces a climb-check removal covers."""

    DIFFICULT_SURFACES_INCLUDING_CEILINGS = "difficult_surfaces_including_ceilings"
    ICY_SURFACES = "icy_surfaces"


class TerrainKind(StrEnum):
    """Terrain a trait says is not Difficult Terrain for its subject."""

    ICE = "ice"
    SNOW = "snow"


class ZeroHitPointTrigger(StrEnum):
    """*"If damage reduces the <creature> to 0 Hit Points"*."""

    DAMAGE_REDUCES_SUBJECT_TO_ZERO_HIT_POINTS = (
        "damage_reduces_subject_to_zero_hit_points"
    )


class DcAddend(StrEnum):
    """A runtime amount a printed DC adds: *"DC 5 plus the damage taken"*."""

    DAMAGE_TAKEN = "damage_taken"


class ClausePart(StrEnum):
    """Which part of an entry a clause was printed in."""

    HIT = "hit"
    FAILURE = "failure"
    SUCCESS = "success"
    FAILURE_OR_SUCCESS = "failure_or_success"
    TARGETS = "targets"
    FRAME = "frame"
    OUTCOMES = "outcomes"


class ClauseBranch(StrEnum):
    """The printed branch a clause piece belongs to: its part, or the
    branch label (*"_Second Failure:_"*) it follows."""

    HIT = "hit"
    FAILURE = "failure"
    SUCCESS = "success"
    FAILURE_OR_SUCCESS = "failure_or_success"
    TARGETS = "targets"
    FRAME = "frame"
    OUTCOMES = "outcomes"
    FIRST_FAILURE = "first_failure"
    SECOND_FAILURE = "second_failure"
    SUBSEQUENT_FAILURES = "subsequent_failures"
    FAILURE_BY_5_OR_MORE = "failure_by_5_or_more"
    HIT_OR_MISS = "hit_or_miss"


class EndingEventKind(StrEnum):
    """An event a clause says ends an effect early."""

    TARGET_TAKES_DAMAGE = "target_takes_damage"
    ENDS_TURN_OUT_OF_LINE_OF_SIGHT = "ends_turn_out_of_line_of_sight"
    WOKEN_BY_AN_ACTION = "woken_by_an_action"


class PredicateWhile(StrEnum):
    """A named effect a *"While <X>"* / *"Until the <X> ends"* predicate
    depends on, other than a condition."""

    CURSE = "curse"
    GRAPPLE = "grapple"
    INFERNAL_WOUND = "infernal_wound"
    SONG = "song"


class PredicateRefersTo(StrEnum):
    """*"Until **this** poison ends"*: the effect this entry inflicted."""

    THIS_POISON = "this_poison"


class RepeatSaveAt(StrEnum):
    """When a repeated save is made."""

    END_OF_EACH_OF_ITS_TURNS = "end_of_each_of_its_turns"
    END_OF_ITS_NEXT_TURN = "end_of_its_next_turn"


class SaveEndsOn(StrEnum):
    """The repeated save's result that ends the effect."""

    SUCCESS = "success"


class ImmunityScope(StrEnum):
    """*"immune to **this** <creature>'s <entry>"*."""

    THIS_SOURCE_ENTRY = "this_source_entry"


class NamedEffect(StrEnum):
    """An effect a clause names without a condition: *"is cursed"*."""

    CURSED = "cursed"


class SpanEnd(StrEnum):
    """An alternative end of an elapsed duration."""

    SOURCE_DIES = "source_dies"


class TimedSpeedChange(StrEnum):
    """A timed Speed change: decreases by N, is halved, is set to N."""

    DECREASE = "decrease"
    HALVE = "halve"
    SET_TO = "set_to"


class NextRollActor(StrEnum):
    """Whose next attack roll a next-roll modifier names."""

    TARGET = "target"
    SOURCE = "source"
    ANY = "any"


class PenaltyTarget(StrEnum):
    """What a penalty die is subtracted from."""

    D20_TEST = "d20_test"


class ReturningWeaponKind(StrEnum):
    """The weapon a *"magically returns"* clause names."""

    SPEAR = "spear"
    SWORD = "sword"


class RescueCost(StrEnum):
    """What a rescuer spends: *"As an action"*."""

    ACTION = "action"


class RescueEnds(StrEnum):
    """What a successful rescue ends."""

    GRAPPLE = "grapple"


class SourceMovementLimit(StrEnum):
    """*"then moves up to its Speed"*."""

    SPEED = "speed"


class TriggerOn(StrEnum):
    """The event a framing sentence triggers on."""

    SOURCE_DIES = "source_dies"


class ClauseZeroHitPointResult(StrEnum):
    """What a clause says a creature at 0 Hit Points becomes."""

    DEAD = "dead"
    STABLE = "stable"


class ClauseZeroHitPointCause(StrEnum):
    """*"if reduced to 0 Hit Points by this attack"*."""

    REDUCED_TO_ZERO_BY_THIS_ATTACK = "reduced_to_0_by_this_attack"


class AreaCenter(StrEnum):
    """*"centered on that point"*: the point the framing sentence chose."""

    THE_FRAME_POINT = "the_frame_point"


class AuraTargets(StrEnum):
    """*"in the aura"*."""

    THE_AURA = "the_aura"


class TargetingExclusion(StrEnum):
    """*"can't be targeted by the <creature>'s Tail"*: whom it excludes."""

    THE_CREATURE_GRAPPLED_BY_THIS_ATTACK = "the_creature_grappled_by_this_attack"


class EffectLastsScope(StrEnum):
    """*"This effect lasts ..."*: the effects stated before it."""

    SENTENCE_EFFECTS_ABOVE = "sentence_effects_above"


class EscapePurpose(StrEnum):
    """*"Ability checks made to escape this grapple"*."""

    ESCAPE_THIS_GRAPPLE = "escape_this_grapple"


class AppendageUse(StrEnum):
    """How many of a creature's appendages a grapple occupies."""

    ONE = "one"
    BOTH = "both"
    ALL = "all"


class Appendage(StrEnum):
    """The appendage a grapple is made with, as printed."""

    CLAWS = "claws"
    CHAINS = "chains"
    FRONT_CLAWS = "front_claws"
    HANDS = "hands"
    PINCERS = "pincers"
    TALONS = "talons"
    TENTACLES = "tentacles"


class RelationKind(StrEnum):
    """A printed relation to the subject: *"its <qualification> master"*."""

    MASTER_OF_THE_SUBJECT = "master_of_the_subject"


class RelationQualifier(StrEnum):
    """The qualification a related creature must have: *"vampire"*."""

    VAMPIRE = "vampire"


class ChoiceAnchor(StrEnum):
    """The printed choice a damage type is read from."""

    DRACONIC_ORIGIN = "draconic_origin"


class Chooser(StrEnum):
    """Who makes a printed choice."""

    GAMEMASTER = "gamemaster"
    CASTER = "caster"


class ChoiceSource(StrEnum):
    """The set a printed damage-type choice is made from."""

    THIS_CREATURES_RESISTANCES = "this_creatures_resistances"


class ChoiceTime(StrEnum):
    """When a printed choice is made."""

    CASTING = "casting"


class ConditionalDefenseKind(StrEnum):
    """Which defensive list a qualified entry was printed in."""

    CONDITION_IMMUNITY = "condition_immunity"
    RESISTANCE = "resistance"
    VULNERABILITY = "vulnerability"


class DefenseAttack(StrEnum):
    """*"from a weapon"*."""

    WEAPON = "weapon"


class ParameterizedHitPointsBasis(StrEnum):
    """*"Half the HP maximum of its summoner"*."""

    SUMMONER_HIT_POINT_MAXIMUM = "summoner_hit_point_maximum"


# Rules, grants and equipment (C5-A, C5-C) ----------------------------------


class GrantContext(StrEnum):
    """*"As a Level 1 Character: Gain all the traits in the Core <Class>
    Traits table."*"""

    LEVEL_1_CHARACTER = "level_1_character"


class ArmorCategory(StrEnum):
    """The printed armor categories."""

    LIGHT = "light"
    MEDIUM = "medium"
    HEAVY = "heavy"


class ToolCategory(StrEnum):
    """The Tools section's two groups."""

    ARTISANS_TOOLS = "artisans_tools"
    OTHER_TOOLS = "other_tools"


class ToolVariant(StrEnum):
    """A kind of Gaming Set or Musical Instrument, each its own proficiency."""

    DICE = "dice"
    DRAGONCHESS = "dragonchess"
    PLAYING_CARDS = "playing_cards"
    THREE_DRAGON_ANTE = "three_dragon_ante"
    BAGPIPES = "bagpipes"
    DRUM = "drum"
    DULCIMER = "dulcimer"
    FLUTE = "flute"
    HORN = "horn"
    LUTE = "lute"
    LYRE = "lyre"
    PAN_FLUTE = "pan_flute"
    SHAWM = "shawm"
    VIOL = "viol"


class ToolActivity(StrEnum):
    """A tool's printed activity: the reviewed C5 activity option keys, each
    the selectable identity of one *"Utilize"* activity. An identity only; its
    text stays governed prose."""

    ADD_A_DESIGN_TO_A_LEATHER_ITEM = "add_a_design_to_a_leather_item"
    APPLY_MAKEUP = "apply_makeup"
    ASSEMBLE_A_TINY_ITEM_COMPOSED_OF_SCRAP_WHICH_FALLS_APART_IN_1_MINUTE = (
        "assemble_a_tiny_item_composed_of_scrap_which_falls_apart_in_1_minute"
    )
    CARVE_A_PATTERN_IN_WOOD = "carve_a_pattern_in_wood"
    CHISEL_A_SYMBOL_OR_HOLE_IN_STONE = "chisel_a_symbol_or_hole_in_stone"
    DETECT_A_POISONED_OBJECT = "detect_a_poisoned_object"
    DETECT_POISONED_DRINK = "detect_poisoned_drink"
    DETECT_SPOILED_OR_POISONED_FOOD = "detect_spoiled_or_poisoned_food"
    DETERMINE_POSITION_BY_STARGAZING = "determine_position_by_stargazing"
    DISARM_A_TRAP = "disarm_a_trap"
    DISCERN_A_GEMS_VALUE = "discern_a_gems_value"
    DISCERN_WHAT_A_CERAMIC_OBJECT_HELD_IN_THE_PAST_24_HOURS = (
        "discern_what_a_ceramic_object_held_in_the_past_24_hours"
    )
    DISCERN_WHAT_A_GLASS_OBJECT_HELD_IN_THE_PAST_24_HOURS = (
        "discern_what_a_glass_object_held_in_the_past_24_hours"
    )
    DISCERN_WHETHER_SOMEONE_IS_CHEATING = "discern_whether_someone_is_cheating"
    DRAFT_A_MAP_OF_A_SMALL_AREA = "draft_a_map_of_a_small_area"
    DUPLICATE_A_WAX_SEAL = "duplicate_a_wax_seal"
    IDENTIFY_A_PLANT = "identify_a_plant"
    IDENTIFY_A_SUBSTANCE = "identify_a_substance"
    IDENTIFY_ALCOHOL = "identify_alcohol"
    IMPROVE_FOODS_FLAVOR = "improve_foods_flavor"
    IMPROVISE_A_SONG = "improvise_a_song"
    MEND_A_TEAR_IN_CLOTHING = "mend_a_tear_in_clothing"
    MIMIC_10_OR_FEWER_WORDS_OF_SOMEONE_ELSES_HANDWRITING = (
        "mimic_10_or_fewer_words_of_someone_elses_handwriting"
    )
    MODIFY_FOOTWEAR_TO_GIVE_ADVANTAGE_ON_THE_WEARERS_NEXT_DEXTERITY_ACROBATICS_CHECK = "modify_footwear_to_give_advantage_on_the_wearers_next_dexterity_acrobatics_check"  # noqa: E501
    PAINT_A_RECOGNIZABLE_IMAGE_OF_SOMETHING_YOUVE_SEEN = (
        "paint_a_recognizable_image_of_something_youve_seen"
    )
    PICK_A_LOCK = "pick_a_lock"
    PLAY_A_KNOWN_TUNE = "play_a_known_tune"
    PLOT_A_COURSE = "plot_a_course"
    PRY_OPEN_A_DOOR_OR_CONTAINER = "pry_open_a_door_or_container"
    SEAL_OR_PRY_OPEN_A_DOOR_OR_CONTAINER = "seal_or_pry_open_a_door_or_container"
    SEW_A_TINY_DESIGN = "sew_a_tiny_design"
    START_A_FIRE = "start_a_fire"
    WIN_THE_GAME = "win_the_game"
    WRITE_TEXT_WITH_IMPRESSIVE_FLOURISHES_THAT_GUARD_AGAINST_FORGERY = (
        "write_text_with_impressive_flourishes_that_guard_against_forgery"
    )


class FeatCategory(StrEnum):
    """A feat's printed category."""

    GENERAL = "general"
    EPIC_BOON = "epic_boon"
    ORIGIN = "origin"


class RequiredFeature(StrEnum):
    """A feature a feat prerequisite names."""

    SPELLCASTING = "spellcasting"


class FeatQualifier(StrEnum):
    """The parenthetical on a granted feat: *"Magic Initiate (Cleric)"*."""

    CLERIC = "cleric"
    WIZARD = "wizard"


class RestKind(StrEnum):
    """The two rests."""

    SHORT_REST = "short_rest"
    LONG_REST = "long_rest"


class SwapScope(StrEnum):
    """How many mastery choices a Long Rest lets the character change."""

    ONE = "one"
    ANY = "any"


class RangeClass(StrEnum):
    """Melee or ranged, as a rule distinguishes them."""

    MELEE = "melee"
    RANGED = "ranged"


class Difficulty(StrEnum):
    """The printed Typical Difficulty Classes."""

    VERY_EASY = "very_easy"
    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"
    VERY_HARD = "very_hard"
    NEARLY_IMPOSSIBLE = "nearly_impossible"


class NaturalOutcome(StrEnum):
    """What a natural 1 or 20 on an attack roll does."""

    HIT = "hit"
    MISS = "miss"


class CriticalDamageScope(StrEnum):
    """*"Roll all of the attack's damage dice twice"*."""

    EVERY_DAMAGE_DIE_OF_THE_ATTACK = "every_damage_die_of_the_attack"


class ModifierApplication(StrEnum):
    """*"add any relevant modifiers as normal"* -- once."""

    ADDED_ONCE = "added_once"


class ZeroHitPointSubject(StrEnum):
    """Whom a zero-HP rule is about."""

    MONSTER = "monster"
    CHARACTER = "character"
    ANY = "any"


class ZeroHitPointResult(StrEnum):
    """What a zero-HP rule says happens."""

    DIES = "dies"
    UNCONSCIOUS_AND_DYING = "unconscious_and_dying"


class GamemasterException(StrEnum):
    """The exception a GameMaster may make to a zero-HP rule."""

    TREAT_AS_CHARACTER = "treat_as_character"


class ExceptionScope(StrEnum):
    """How widely that exception is made: per individual monster."""

    INDIVIDUAL_MONSTER = "individual_monster"


class ZeroHitPointRuleTrigger(StrEnum):
    """*"If your Hit Point maximum drops to 0"*."""

    HIT_POINT_MAXIMUM_ZERO = "hit_point_maximum_zero"


class LifecycleEvent(StrEnum):
    """An event a zero-HP rule names."""

    REGAINS_HIT_POINTS = "regains_hit_points"
    BECOMES_STABLE = "becomes_stable"
    FIRST_AID_SUCCESS = "first_aid_success"


class DeathThreshold(StrEnum):
    """The amount a death determination compares damage against."""

    HIT_POINT_MAXIMUM = "hit_point_maximum"


class StabilizeAction(StrEnum):
    """The action that stabilizes a dying creature."""

    HELP = "help"


class StabilizeOutcome(StrEnum):
    """What a successful stabilization makes the creature."""

    STABLE = "stable"


class RecoveryUnless(StrEnum):
    """*"A Stable creature that isn't healed"*."""

    HEALED = "healed"


class KnockoutTrigger(StrEnum):
    """*"When you would reduce a creature to 0 Hit Points"*."""

    WOULD_REDUCE_TO_ZERO_HIT_POINTS = "would_reduce_to_0_hit_points"


class UnmetEffect(StrEnum):
    """What an unmet weapon requirement imposes."""

    ATTACK_DISADVANTAGE = "attack_disadvantage"


class LightTrigger(StrEnum):
    """*"When you take the Attack action on your turn"*."""

    ATTACK_ACTION_ON_OWN_TURN = "attack_action_on_own_turn"


class LightFirstAttack(StrEnum):
    """*"and attack with a Light weapon"*."""

    WITH_A_LIGHT_WEAPON = "with_a_light_weapon"


class LightRequirement(StrEnum):
    """*"with a different Light weapon"*."""

    DIFFERENT_LIGHT_WEAPON = "different_light_weapon"


class LightTiming(StrEnum):
    """*"later on the same turn"*."""

    LATER_ON_THE_SAME_TURN = "later_on_the_same_turn"


class ModifierDamage(StrEnum):
    """*"you don't add your ability modifier to the extra attack's damage
    unless that modifier is negative"*."""

    ONLY_IF_NEGATIVE = "only_if_negative"


class UseFrequency(StrEnum):
    """*"once per turn"*."""

    ONCE_PER_TURN = "once_per_turn"


class RangeOutcome(StrEnum):
    """What attacking beyond a range band does."""

    ATTACK_DISADVANTAGE = "attack_disadvantage"
    CANNOT_ATTACK = "cannot_attack"


class ReachScope(StrEnum):
    """What a Reach weapon's extra 5 feet applies to."""

    ATTACKS_WITH_IT = "attacks_with_it"
    OPPORTUNITY_ATTACK_REACH = "opportunity_attack_reach"


class ThrownAbility(StrEnum):
    """*"use the same ability modifier ... that you would use for a melee
    attack"*."""

    AS_MELEE_ATTACK = "as_melee_attack"


class HandsWhen(StrEnum):
    """*"requires two hands when you attack with it"*."""

    ATTACKING = "attacking"


class AmmunitionRequirement(StrEnum):
    """*"ammunition of the type specified"*."""

    AMMUNITION_OF_THE_PRINTED_TYPE = "ammunition_of_the_printed_type"


class FreeHandWhen(StrEnum):
    """*"a free hand to load a one-handed weapon"*."""

    WEAPON_IS_ONE_HANDED = "weapon_is_one_handed"


class RecoveryAfter(StrEnum):
    """*"after a fight"*."""

    FIGHT = "fight"


class RecoveryRemainder(StrEnum):
    """*"the rest is lost"*."""

    LOST = "lost"


class AmmunitionKind(StrEnum):
    """The ammunition an Ammunition weapon's row names."""

    ARROW = "arrow"
    BOLT = "bolt"
    BULLET = "bullet"
    NEEDLE = "needle"


class CreatureTypeKind(StrEnum):
    """Schema 21: the fourteen Creature Types, ``rules-glossary.md``:515.

    Declared here, inside the schema hash, rather than imported from the
    state vocabulary; ``test_creature_type_facts`` pins it equal to
    ``afterworlds.models.dnd5e_vocabulary.CreatureType``. Not ``TargetTag``,
    which is predicate vocabulary mixing types, a species tag and "enemy".
    """

    ABERRATION = "aberration"
    BEAST = "beast"
    CELESTIAL = "celestial"
    CONSTRUCT = "construct"
    DRAGON = "dragon"
    ELEMENTAL = "elemental"
    FEY = "fey"
    FIEND = "fiend"
    GIANT = "giant"
    HUMANOID = "humanoid"
    MONSTROSITY = "monstrosity"
    OOZE = "ooze"
    PLANT = "plant"
    UNDEAD = "undead"


class CreatedCreatureTurn(StrEnum):
    """Schema 24 (CRD Issue 15d C11): the turn placements a creating effect
    prints for the creature it brings into play."""

    #: *"takes its turn immediately after yours"* and its printed variants.
    AFTER_CREATOR = "after_creator"
    #: *"acts on your turn in combat"* (Simulacrum): no turn of its own.
    ON_CREATOR_TURN = "on_creator_turn"
    #: *"it shares your Initiative count"* and nothing more. Owner Decision
    #: 2026-12-05 (D2 a): a shared count is a tie, ordered by the printed Ties
    #: rule (``playing-the-game.md``:897), which this value does not restate.
    SHARES_CREATOR_COUNT = "shares_creator_count"
    #: *"It rolls its own Initiative and acts on its own turn."*
    OWN_ROLL = "own_roll"
    #: *"acts on its Initiative"* (Black Pudding and Ochre Jelly, Split). Owner
    #: Decision 2026-12-05: each new creature takes the original creature's
    #: existing Initiative count; ties among them follow the Ties rule.
    INHERITS_CREATOR_COUNT = "inherits_creator_count"


class ClassHitPointsWhen(StrEnum):
    """Schema 25 (CRD Issue 15d C13): which printed by-class Hit Point table a
    :class:`ClassHitPointsFact` row comes from."""

    #: *Level 1 Hit Points by Class* (``character-creation.md``:596).
    LEVEL_1 = "level_1"
    #: *Fixed Hit Points by Class* (``character-creation.md``:777): the value
    #: used in place of the die roll when a level is gained.
    LEVEL_GAINED_FIXED = "level_gained_fixed"


class HitPointGainRoll(StrEnum):
    """Schema 25 (CRD Issue 15d C13): what a gained level rolls for Hit Points."""

    #: *"Roll that die"*: the Hit Point Die of the class the level is gained in.
    CLASS_HIT_POINT_DIE = "class_hit_point_die"


class HitPointIncreasePer(StrEnum):
    """Schema 25 (CRD Issue 15d C13): how often a stated increase of the Hit
    Point maximum applies."""

    #: *"increases by 3"*: when the source is gained, and never again.
    ONCE = "once"
    #: *"again whenever you gain a level"*: at each level gained after the
    #: source is held (in ``class_key`` only, when the fact names one).
    LEVEL_GAINED = "level_gained"
    #: *"increases by 1 for each level you have attained"* when the named
    #: ability modifier increases by 1.
    LEVEL_ATTAINED_PER_MODIFIER_POINT = "level_attained_per_modifier_point"


class TwoHandedException(StrEnum):
    """The Lance's *"unless mounted"*."""

    MOUNTED = "mounted"


class MasteryTrigger(StrEnum):
    """When a mastery property applies."""

    HIT_CREATURE = "hit_creature"
    HIT_AND_DAMAGE = "hit_and_damage"
    HIT_MELEE_ATTACK_ROLL = "hit_melee_attack_roll"
    MISS_CREATURE = "miss_creature"
    LIGHT_EXTRA_ATTACK = "light_extra_attack"


class MasteryAppliesTo(StrEnum):
    """Whom a mastery effect applies to."""

    HIT_CREATURE = "hit_creature"
    WIELDER = "wielder"


class MasteryAgainst(StrEnum):
    """Vex: Advantage against *"that creature"*."""

    THE_HIT_CREATURE = "the_hit_creature"


class MasteryCost(StrEnum):
    """Nick: the extra attack is made *"as part of the Attack action"*."""

    ATTACK_ACTION = "attack_action"


class MasteryDamage(StrEnum):
    """Graze: damage equal to the ability modifier."""

    ATTACK_ABILITY_MODIFIER = "attack_ability_modifier"


class MasteryDamageType(StrEnum):
    """Graze: *"of the same type dealt by the weapon"*."""

    WEAPON = "weapon"


class MasteryIncrease(StrEnum):
    """Graze: *"can be increased only by increasing the ability modifier"*."""

    ONLY_BY_INCREASING_THE_ABILITY_MODIFIER = "only_by_increasing_the_ability_modifier"


class AttackSection(StrEnum):
    """The outcome sections a creature attack prints."""

    HIT = "hit"
    MISS = "miss"
    HIT_OR_MISS = "hit_or_miss"


class DamageNotation(StrEnum):
    """The two printed damage notations."""

    AVERAGE = "average"
    DICE = "dice"


class MultiattackAction(StrEnum):
    """The action a Multiattack is taken as."""

    ATTACK = "attack"


class MultiattackComposition(StrEnum):
    """*"each Multiattack entry states ..."*."""

    PER_ENTRY = "per_entry"


class UsageRuleKind(StrEnum):
    """The limited-usage notations Parts of a Stat Block explains."""

    PER_DAY = "per_day"
    RECHARGE = "recharge"
    RECHARGE_AFTER_REST = "recharge_after_rest"


class LegendaryTiming(StrEnum):
    """*"immediately after another creature's turn"*."""

    AFTER_ANOTHER_CREATURES_TURN = "after_another_creatures_turn"


class LegendaryRegain(StrEnum):
    """*"regains all expended uses at the start of each of its turns"*."""

    START_OF_OWN_TURN = "start_of_own_turn"


class TrainingCondition(StrEnum):
    """*"If you wear armor with which you lack training"*."""

    WEARER_LACKS_TRAINING_WITH_WORN_ARMOR_CATEGORY = (
        "wearer_lacks_training_with_worn_armor_category"
    )


class UntrainedShield(StrEnum):
    """*"you gain the Armor Class benefit of a Shield only if you have
    training"*."""

    NO_ARMOR_CLASS_BENEFIT = "no_armor_class_benefit"


class ScalingBasis(StrEnum):
    """What a stated change scales with."""

    HIGHER_LEVEL_SPELL_SLOT = "higher_level_spell_slot"
    CHARACTER_LEVEL = "character_level"
    CLASS_LEVEL = "class_level"
    #: A condition that accumulates levels — the Exhaustion level the source
    #: multiplies by: "the roll is reduced by 2 times your Exhaustion level".
    CONDITION_LEVEL = "condition_level"
    #: Distance fallen: Falling's *"1d6 Bludgeoning damage ... for every 10 feet
    #: it fell"*.
    #:
    #: **Corrected at schema 5, and the schema-4 reading is withdrawn.** Schema 4
    #: admitted this member on :class:`ScalingFact` and declared that
    #: ``threshold`` carried the per-unit interval. That reading was not
    #: enforceable: under every other basis ``threshold`` is *the level above
    #: which the change begins*, and nothing on the fact said which of the two a
    #: reader should apply — so a damage beside it could be a base the increment
    #: adds to, or the per-interval amount itself. Falling is 3d6 on a 30-foot
    #: fall under one reading and 4d6 under the other.
    #:
    #: Schema 5 states the interval on the damage instead
    #: (:class:`DamageInterval`, :attr:`DamageFact.per`), and ``ScalingFact``
    #: refuses this basis outright. The member survives here because a damage
    #: interval names its basis from this same vocabulary rather than minting a
    #: second spelling of "distance fallen".
    DISTANCE_FALLEN = "distance_fallen"


class ScalingEffect(StrEnum):
    """Which part of an effect a stated change applies to."""

    DAMAGE = "damage"
    HEALING = "healing"
    TARGETS = "targets"
    DURATION = "duration"
    AREA = "area"
    #: "Use the spell slot's level for the spell's level in the stat block."
    EFFECTIVE_SPELL_LEVEL = "effective_spell_level"
    #: "When you make a D20 Test, the roll is reduced by …"
    D20_TEST = "d20_test"
    #: "Your Speed is reduced by a number of feet equal to …"
    SPEED = "speed"


class ScalingDirection(StrEnum):
    """Whether the stated change adds or subtracts.

    ``ScalingFact`` previously recorded only increases, because every observed
    instance was an increase. Exhaustion states two decreases, so the direction
    becomes explicit rather than implied by the family's name. Encoding a
    decrease as a negative ``amount`` would make the sign carry meaning
    the schema never declared.
    """

    INCREASE = "increase"
    DECREASE = "decrease"


class FactFamily(StrEnum):
    """The closed typed-fact union's discriminator."""

    ABILITY_CHECK = "ability_check"
    ACTION_ECONOMY = "action_economy"
    ACTION_RESTRICTION = "action_restriction"
    ADVANTAGE = "advantage"
    ATTACK_ROLL = "attack_roll"
    AUTOMATIC_OUTCOME = "automatic_outcome"
    CONDITION_EFFECT = "condition_effect"
    CONDITION_LEVEL = "condition_level"
    CRITICAL_HIT_RULE = "critical_hit_rule"
    CREATURE_ABILITY_SCORE = "creature_ability_score"
    CREATURE_CHALLENGE = "creature_challenge"
    CREATURE_DEFENSE = "creature_defense"
    CREATURE_SPEED = "creature_speed"
    DAMAGE = "damage"
    DAMAGE_RESPONSE = "damage_response"
    EQUIPMENT_DESCRIPTOR = "equipment_descriptor"
    HEALING = "healing"
    MOVEMENT_COST = "movement_cost"
    MOVEMENT_PERMISSION = "movement_permission"
    MOVEMENT_TRANSPORT = "movement_transport"
    PROFICIENCY_APPLICATION = "proficiency_application"
    PROFICIENCY_BONUS_BAND = "proficiency_bonus_band"
    PROFICIENCY_BONUS_OPERATION_LIMIT = "proficiency_bonus_operation_limit"
    PROFICIENCY_BONUS_USE = "proficiency_bonus_use"
    PROGRESSION_ENTRY = "progression_entry"
    QUANTITY_MULTIPLIER = "quantity_multiplier"
    RESOURCE_RECOVERY = "resource_recovery"
    SCALING = "scaling"
    SENSORY_CAPABILITY = "sensory_capability"
    SPEED_MODIFICATION = "speed_modification"
    SPELL_DESCRIPTOR = "spell_descriptor"
    SPELL_LIST_QUALIFIER = "spell_list_qualifier"
    SPELL_SLOT_PROGRESSION = "spell_slot_progression"
    STATE_EFFECT = "state_effect"
    TRANSFORMATION = "transformation"
    WEAPON_PROPERTY = "weapon_property"
    #: Schema 4. Each is admitted because the closed union cannot carry
    #: substantive authority the corpus states and no honest affirmative
    #: prose-bound classification preserves its meaning (#137 contract 3,
    #: ADR-005d Decision 4).
    CONDITION_REMOVAL_RESTRICTION = "condition_removal_restriction"
    DAMAGE_MODIFICATION = "damage_modification"
    DERIVED_QUANTITY = "derived_quantity"
    EFFECT_TERMINATION = "effect_termination"
    SIZE_KEYED_QUANTITY = "size_keyed_quantity"
    #: Schema 6, batch ``actions-1``. Admitted on the same rule and with the
    #: same evidence discipline: substantive source meaning the union cannot
    #: state, for which no member of the closed irreducibility catalog is
    #: affirmatively true, so contract 3's prose-bound branch is unavailable.
    ACTION_ALLOWANCE = "action_allowance"
    ACTIVATION_COST_ELIGIBILITY = "activation_cost_eligibility"
    EFFECT_DURATION = "effect_duration"
    EQUIPMENT_CHANGE = "equipment_change"
    MOVEMENT_ALLOWANCE = "movement_allowance"
    MOVEMENT_INTERLEAVE = "movement_interleave"
    REACTION_PROVOCATION = "reaction_provocation"
    RECURRING_ACTION_REQUIREMENT = "recurring_action_requirement"
    RESOURCE_EXPENDITURE = "resource_expenditure"
    RETRY_RESTRICTION = "retry_restriction"
    SUSTAINED_STATE_REQUIREMENT = "sustained_state_requirement"
    TRIGGERED_RESOLUTION = "triggered_resolution"
    #: Schema 8, batch ``attitudes-1``. Admitted on the same rule: substantive
    #: source meaning the union cannot state, for which no member of the closed
    #: irreducibility catalog is affirmatively true, so contract 3's
    #: prose-bound branch is unavailable (#137 contract 3, ADR-005d
    #: Decision 4).
    DEFAULT_ATTITUDE = "default_attitude"
    #: Schema 9, batch ``areas-of-effect-1``. Seven families, one per distinct
    #: rule the Area of Effect class prints, admitted on the same gate: #137
    #: contract 3, whose prose-bound branch is unavailable because no member of
    #: the closed irreducibility catalog is affirmatively true of any of the 24
    #: substantive clauses. They are declarative shapes for stated rules; no
    #: geometry is computed, no grid is modelled and nothing is adjudicated
    #: (#137 "Out of scope", ADR-005d Decision 4).
    AREA_ORIGIN = "area_origin"
    AREA_DIMENSION_REQUIREMENT = "area_dimension_requirement"
    AREA_ORIGIN_INCLUSION = "area_origin_inclusion"
    AREA_WIDTH_RELATION = "area_width_relation"
    AREA_ORIGIN_MOVEMENT = "area_origin_movement"
    BLOCKED_LINE_EXCLUSION = "blocked_line_exclusion"
    UNSEEN_ORIGIN_RELOCATION = "unseen_origin_relocation"
    #: Schema 10, batch ``cover-1``. Five families, one per distinct rule the
    #: Cover class prints across its two printings, admitted on the same gate:
    #: #137 contract 3, whose prose-bound branch is unavailable because no
    #: member of the closed irreducibility catalog is affirmatively true of any
    #: of the substantive clauses. Two of them state what a degree *is* —
    #: something schema 9 could consume (``Applicability.cover``,
    #: ``BlockedLineExclusionFact.blocking_cover``) but nowhere define. They are
    #: declarative shapes for stated rules; no geometry is measured, no degree
    #: is chosen for a scene and no attack is executed (#137 "Out of scope",
    #: ADR-005d Decision 4).
    COVER_DEFENSIVE_BONUS = "cover_defensive_bonus"
    COVER_TARGETING_PROHIBITION = "cover_targeting_prohibition"
    COVER_PROVISION = "cover_provision"
    COVER_BENEFIT_ORIGIN = "cover_benefit_origin"
    COVER_DEGREE_SELECTION = "cover_degree_selection"
    #: Schema 11, batch ``speed-1``. Seven families, one per distinct rule
    #: the two Speed sites print — Rules Glossary > Speed and Playing the
    #: Game > Combat > Movement and Position — admitted on the same gate as
    #: every predecessor: #137 contract 3, whose prose-bound branch is
    #: unavailable because no member of the closed irreducibility catalog is
    #: affirmatively true of any substantive clause at either site.
    #:
    #: Accepted authority has consumed a Speed since schema 3 —
    #: ``SpeedModificationFact`` changes one, ``MovementAllowanceFact``
    #: measures a budget by one, ``CreatureSpeedFact`` states one in feet —
    #: and nothing defined what a Speed is, when it is available, how it is
    #: spent, or what happens to it when a creature has more than one. That
    #: is the gap these close. Nothing evaluates: no distance is measured,
    #: subtracted or compared, and no move is executed (#137 "Out of scope",
    #: ADR-005d Decision 4 and Decision 11).
    SPEED_DEFINITION = "speed_definition"
    MOVEMENT_DEPLETION = "movement_depletion"
    SPEED_SELECTION = "speed_selection"
    SPEED_SWITCH_LIMIT = "speed_switch_limit"
    SPEED_CHANGE_PROPAGATION = "speed_change_propagation"
    SPECIAL_SPEED = "special_speed"
    MOVEMENT_COMPOSITION = "movement_composition"
    #: Schema 18, CRD Issue 2b G1. A weapon's printed category and mastery
    #: property, one fact each per Weapons-table row. Declarative only: no
    #: proficiency, attack or mastery effect is computed (CRD Issue 15c).
    WEAPON_CATEGORY = "weapon_category"
    WEAPON_MASTERY = "weapon_mastery"
    #: Schema 19, CRD Issue 15c. The reviewed bounded-d20 source contract:
    #: creature attacks, saves, Multiattack and their clause pieces; the rules,
    #: weapon, tool and convention facts; and the contributing grants. Each
    #: states what the source prints; execution, applicability and
    #: certification are capability, never this union.
    CREATURE_ATTACK = "creature_attack"
    CREATURE_SAVE_EFFECT = "creature_save_effect"
    CREATURE_MULTIATTACK = "creature_multiattack"
    CREATURE_ENTRY_USAGE = "creature_entry_usage"
    CREATURE_ENTRY_REFERENCE = "creature_entry_reference"
    CREATURE_OBSERVER_CHECK = "creature_observer_check"
    CREATURE_CONDITION_GRANT = "creature_condition_grant"
    CREATURE_SAVE_OVERRIDE = "creature_save_override"
    CREATURE_SAVE_DAMAGE_OVERRIDE = "creature_save_damage_override"
    CREATURE_ROLL_MODIFIER = "creature_roll_modifier"
    CREATURE_HIT_POINT_REGAIN_PROHIBITION = "creature_hit_point_regain_prohibition"
    CHECK_REQUIREMENT_REMOVAL = "check_requirement_removal"
    ZERO_HIT_POINT_SAVE = "zero_hit_point_save"
    CREATURE_SIZE = "creature_size"
    CREATURE_CONDITIONAL_DEFENSE = "creature_conditional_defense"
    CREATURE_DEFENSE_PARAMETERIZED = "creature_defense_parameterized"
    CLAUSE_BRANCH = "clause_branch"
    CLAUSE_PREDICATE = "clause_predicate"
    CLAUSE_GRAPPLE = "clause_grapple"
    CLAUSE_CONDITION = "clause_condition"
    CLAUSE_TIMED_CONDITION = "clause_timed_condition"
    CLAUSE_LINKED_CONDITION = "clause_linked_condition"
    CLAUSE_CONDITION_UNTIL_REPEAT = "clause_condition_until_repeat"
    CLAUSE_CONDITION_ENDS = "clause_condition_ends"
    CLAUSE_CONDITION_ENDS_EARLY = "clause_condition_ends_early"
    CLAUSE_EFFECT_ENDS = "clause_effect_ends"
    CLAUSE_EFFECT_LASTS = "clause_effect_lasts"
    CLAUSE_REPEAT_SAVE = "clause_repeat_save"
    CLAUSE_REPEAT_SAVE_LIMIT = "clause_repeat_save_limit"
    CLAUSE_TEMPORARY_IMMUNITY = "clause_temporary_immunity"
    CLAUSE_NESTED_SAVE = "clause_nested_save"
    CLAUSE_NESTED_SAVE_TRIGGER = "clause_nested_save_trigger"
    CLAUSE_TIMED_SPEED_CHANGE = "clause_timed_speed_change"
    CLAUSE_TIMED_AC_MODIFIER = "clause_timed_ac_modifier"
    CLAUSE_NEXT_ROLL_MODIFIER = "clause_next_roll_modifier"
    CLAUSE_D20_TEST_PENALTY_DIE = "clause_d20_test_penalty_die"
    CLAUSE_PENALTY_DIE_APPLICATION = "clause_penalty_die_application"
    CLAUSE_ROLL_MODIFIER = "clause_roll_modifier"
    CLAUSE_DAMAGE_ROLL_PENALTY = "clause_damage_roll_penalty"
    CLAUSE_DAMAGE_BRANCH = "clause_damage_branch"
    CLAUSE_CHOICE_TYPED_DAMAGE = "clause_choice_typed_damage"
    CLAUSE_CONDITIONAL_DAMAGE = "clause_conditional_damage"
    CLAUSE_PERIODIC_DAMAGE = "clause_periodic_damage"
    CLAUSE_PERIODIC_HIT_POINT_LOSS = "clause_periodic_hit_point_loss"
    CLAUSE_HIT_POINT_REGAIN_PROHIBITION = "clause_hit_point_regain_prohibition"
    CLAUSE_HIT_POINTS_SET = "clause_hit_points_set"
    CLAUSE_ZERO_HIT_POINT_OUTCOME = "clause_zero_hit_point_outcome"
    CLAUSE_NAMED_EFFECT = "clause_named_effect"
    CLAUSE_FORCED_MOVEMENT = "clause_forced_movement"
    CLAUSE_FOLLOW_UP_ATTACK = "clause_follow_up_attack"
    CLAUSE_TARGETING_RESTRICTION = "clause_targeting_restriction"
    CLAUSE_DAMAGE_QUALIFICATION = "clause_damage_qualification"
    CLAUSE_RETURNING_WEAPON = "clause_returning_weapon"
    CLAUSE_SAVE_SUCCESS = "clause_save_success"
    CLAUSE_SAVE_TIMING = "clause_save_timing"
    CLAUSE_SELF_SAVE_PREDICATE = "clause_self_save_predicate"
    CLAUSE_SOURCE_MOVEMENT = "clause_source_movement"
    CLAUSE_TRIGGER = "clause_trigger"
    CLAUSE_RESCUE_CHECK = "clause_rescue_check"
    CLAUSE_AREA_ORIGIN_POINT = "clause_area_origin_point"
    CLAUSE_AURA = "clause_aura"
    WEAPON_RANGE_CLASS = "weapon_range_class"
    ATTACK_ROLL_ABILITY = "attack_roll_ability"
    NATURAL_ROLL_OUTCOME = "natural_roll_outcome"
    INITIATIVE_ROLL = "initiative_roll"
    DAMAGE_ROLL_RULE = "damage_roll_rule"
    CRITICAL_DAMAGE = "critical_damage"
    TEMPORARY_HIT_POINT_ABSORPTION = "temporary_hit_point_absorption"
    HIT_POINT_BOUND = "hit_point_bound"
    ZERO_HIT_POINT_OUTCOME = "zero_hit_point_outcome"
    MASSIVE_DAMAGE = "massive_damage"
    DEATH_SAVING_THROW = "death_saving_throw"
    DEATH_SAVE_NATURAL_ROLL = "death_save_natural_roll"
    DAMAGE_AT_ZERO_HIT_POINTS = "damage_at_zero_hit_points"
    STABILIZATION = "stabilization"
    STABLE_STATE = "stable_state"
    KNOCKOUT_ALTERNATIVE = "knockout_alternative"
    REST_DURATION = "rest_duration"
    ATTACK_ABILITY_OPTION = "attack_ability_option"
    ABILITY_SCORE_REQUIREMENT = "ability_score_requirement"
    LIGHT_EXTRA_ATTACK = "light_extra_attack"
    AMMUNITION_PER_ACTIVATION = "ammunition_per_activation"
    RANGE_BAND_RULE = "range_band_rule"
    REACH_EXTENSION = "reach_extension"
    THROWN_ATTACK = "thrown_attack"
    HANDS_REQUIRED = "hands_required"
    VERSATILE_DAMAGE = "versatile_damage"
    AMMUNITION_EXPENDITURE = "ammunition_expenditure"
    MASTERY_EFFECT = "mastery_effect"
    TOOL_ENTRY = "tool_entry"
    TOOL_VARIANTS = "tool_variants"
    TOOL_ACTIVITY = "tool_activity"
    CREATURE_ATTACK_NOTATION = "creature_attack_notation"
    CREATURE_SAVE_NOTATION = "creature_save_notation"
    DAMAGE_NOTATION_OPTION = "damage_notation_option"
    MULTIATTACK_RULE = "multiattack_rule"
    USAGE_LIMIT_RULE = "usage_limit_rule"
    LEGENDARY_ACTION_RULE = "legendary_action_rule"
    SPELL_ATTACK_MODIFIER_FORMULA = "spell_attack_modifier_formula"
    SPELL_SAVE_DC_FORMULA = "spell_save_dc_formula"
    SPELLCASTING_ABILITY = "spellcasting_ability"
    DIFFICULTY_BAND = "difficulty_band"
    SKILL_PROFICIENCY_CHOICE = "skill_proficiency_choice"
    MULTICLASS_SKILL_PROFICIENCY_CHOICE = "multiclass_skill_proficiency_choice"
    SKILL_PROFICIENCY_GRANT = "skill_proficiency_grant"
    SAVING_THROW_PROFICIENCY_GRANT = "saving_throw_proficiency_grant"
    WEAPON_PROFICIENCY_GRANT = "weapon_proficiency_grant"
    ARMOR_TRAINING_GRANT = "armor_training_grant"
    TOOL_PROFICIENCY_GRANT = "tool_proficiency_grant"
    TOOL_PROFICIENCY_CHOICE = "tool_proficiency_choice"
    MULTICLASS_PROFICIENCY_GRANT = "multiclass_proficiency_grant"
    WEAPON_AND_ARMOR_GRANT = "weapon_and_armor_grant"
    WEAPON_MASTERY_CHOICE = "weapon_mastery_choice"
    FEAT_PREREQUISITE = "feat_prerequisite"
    FEAT_CHOICE = "feat_choice"
    FEAT_GRANT = "feat_grant"
    ABILITY_INCREASE_CHOICE = "ability_increase_choice"
    ABILITY_INCREASE_RULE = "ability_increase_rule"
    EXPERTISE_RULE = "expertise_rule"
    EXPERTISE_CHOICE = "expertise_choice"
    ARMOR_CLASS_FORMULA = "armor_class_formula"
    SHIELD_BONUS = "shield_bonus"
    BASE_ARMOR_CLASS = "base_armor_class"
    BASE_ARMOR_CLASS_EXCLUSIVITY = "base_armor_class_exclusivity"
    ARMOR_TRAINING_PENALTY = "armor_training_penalty"
    SHIELD_TRAINING_REQUIREMENT = "shield_training_requirement"
    #: Schema 20, CRD Issue 15c C7. What one Ammunition table row supplies.
    AMMUNITION_SUPPLY = "ammunition_supply"
    #: Schema 21, CRD Issue 15c C8. A creature or species' printed type.
    CREATURE_TYPE = "creature_type"
    #: Schema 21, CRD Issue 15c C8. A source's type choice for the creatures
    #: it brings, instead of their named forms' own type.
    SUMMONED_CREATURE_TYPE = "summoned_creature_type"
    #: Schema 22, CRD Issue 15b C9. A creature profile's printed Skills entry.
    CREATURE_SKILLS = "creature_skills"
    #: Schema 24, CRD Issue 15d C11. A creature profile's printed Initiative.
    CREATURE_INITIATIVE = "creature_initiative"
    #: Schema 24, CRD Issue 15d C11. When a creature an effect creates takes
    #: its turn, as the creating effect prints it.
    CREATED_CREATURE_TURN = "created_creature_turn"
    #: Schema 25, CRD Issue 15d C13. A class's Hit Point Die.
    HIT_POINT_DIE = "hit_point_die"
    #: Schema 25, CRD Issue 15d C13. One row of a printed by-class Hit Point
    #: table: the level 1 amount, or the fixed amount for a level gained.
    CLASS_HIT_POINTS = "class_hit_points"
    #: Schema 25, CRD Issue 15d C13. What a gained level adds to the maximum.
    LEVEL_HIT_POINT_GAIN = "level_hit_point_gain"
    #: Schema 25, CRD Issue 15d C13. A stated increase of the maximum.
    HIT_POINT_MAXIMUM_INCREASE = "hit_point_maximum_increase"
    #: Schema 25, CRD Issue 15d C13. When a class's level 1 amount is gained.
    MULTICLASS_HIT_POINTS = "multiclass_hit_points"
    #: Schema 26, CRD Issue 15d C14. One printed row of the Character
    #: Advancement table: a level, the XP total that reaches it, and that
    #: level's Proficiency Bonus.
    CHARACTER_ADVANCEMENT_ROW = "character_advancement_row"
    #: Schema 27, CRD Issue 15d C15. A class's printed Primary Ability: one
    #: ability, a choice of abilities ("or") or several together ("and").
    CLASS_PRIMARY_ABILITY = "class_primary_ability"
    #: Schema 27, CRD Issue 15d C15. The score a multiclass entry requires in
    #: the primary ability of the new class and of the current classes.
    MULTICLASS_PREREQUISITE = "multiclass_prerequisite"
    #: Schema 28, CRD Issue 15d C16. The Experience Points a creature's stat
    #: block prints, with its printed in-lair alternative.
    CREATURE_EXPERIENCE_POINTS = "creature_experience_points"
    #: Schema 29, CRD Issue 15d C17. How long the effect a record is about
    #: lasts, to an edge of a named turn that may be the next one.
    EFFECT_LASTS = "effect_lasts"
    #: Schema 29, CRD Issue 15d C17. An ability check with one of some skills
    #: that may be made with another ability while a named effect is active.
    CHECK_ABILITY_OPTION = "check_ability_option"
    #: Schema 29, CRD Issue 15d C17. A class feature's uses, from a class
    #: table column: what a use expends and what each rest gives back.
    FEATURE_USES = "feature_uses"
    #: Schema 29, CRD Issue 15d C17. Events that end an effect early.
    EFFECT_ENDS_EARLY = "effect_ends_early"
    #: Schema 29, CRD Issue 15d C17. How the subject may extend an effect.
    EFFECT_EXTENSION = "effect_extension"
    #: Schema 29, CRD Issue 15d C17. The longest an effect may be maintained.
    EFFECT_MAXIMUM_DURATION = "effect_maximum_duration"
    #: Schema 30, CRD Issue 15d C18. Armor the subject cannot be wearing to
    #: enter the effect a class feature is about.
    EFFECT_ENTRY_RESTRICTION = "effect_entry_restriction"
    #: Schema 31, CRD Issue 15d C19. A bonus to the damage of an attack made
    #: with an ability while an effect is active, its class column on the fact.
    ATTACK_DAMAGE_BONUS = "attack_damage_bonus"
    #: Schema 31, CRD Issue 15d C19. What the subject can't do while an effect
    #: is active.
    EFFECT_PROHIBITION = "effect_prohibition"
    #: Schema 31, CRD Issue 15d C19. The Hit Points a rest requires to start.
    REST_START_REQUIREMENT = "rest_start_requirement"
    #: Schema 31, CRD Issue 15d C19. The least length of a rest.
    REST_MINIMUM_DURATION = "rest_minimum_duration"
    #: Schema 31, CRD Issue 15d C19. What stops a rest, and what an
    #: interrupted rest confers.
    REST_INTERRUPTION = "rest_interruption"
    #: Schema 31, CRD Issue 15d C19. Resuming a rest after an interruption.
    REST_RESUMPTION = "rest_resumption"
    #: Schema 31, CRD Issue 15d C19. What a resting creature may do: its least
    #: sleep, its most light activity, or the most strenuous activity allowed.
    REST_ACTIVITY = "rest_activity"
    #: Schema 31, CRD Issue 15d C19. Another way to finish a rest (Trance).
    REST_ALTERNATIVE = "rest_alternative"
    HEROIC_INSPIRATION_GAIN = "heroic_inspiration_gain"
    HEROIC_INSPIRATION_LIMIT = "heroic_inspiration_limit"
    UNARMORED_ARMOR_CLASS = "unarmored_armor_class"
    #: Schema 32, CRD Issue 15d C20. Relentless Rage: a save the subject may
    #: make on dropping to 0 Hit Points while an effect is active.
    ZERO_HIT_POINT_SAVE_OPTION = "zero_hit_point_save_option"
    #: Schema 32, CRD Issue 15d C20. Persistent Rage: an event on which a
    #: feature's expended uses may be regained.
    FEATURE_USE_RESTORATION = "feature_use_restoration"
    #: Schema 32, CRD Issue 15d C20. Persistent Rage: another feature's effect
    #: lasts a span instead of to a turn edge.
    EFFECT_DURATION_REPLACEMENT = "effect_duration_replacement"
    #: Schema 32, CRD Issue 15d C20. Persistent Rage: another feature's effect
    #: ends early on these events instead of its own.
    EFFECT_ENDS_EARLY_REPLACEMENT = "effect_ends_early_replacement"
    #: Schema 32, CRD Issue 15d C20. The most Hit Points a creature can have.
    HIT_POINT_CEILING = "hit_point_ceiling"
    #: Schema 33, CRD Issue 15d C21. A stat block's Regeneration trait.
    CREATURE_REGENERATION = "creature_regeneration"
    #: Schema 34, CRD Issue 15d C22. A character's standing Speed in a mode.
    SPEED_GRANT = "speed_grant"
    #: Schema 34. An armor-conditional increase to a character's Speed.
    SPEED_INCREASE = "speed_increase"
    #: Schema 34. A character's Resistance grant, with its authority.
    DAMAGE_RESPONSE_GRANT = "damage_response_grant"
    #: Schema 34. Advantage on saves to avoid or end one condition.
    CONDITION_SAVE_ADVANTAGE = "condition_save_advantage"
    #: Schema 35, CRD Issue 15d C23. An attack against a creature that
    #: damaged the subject from within a distance.
    DAMAGE_TRIGGERED_ATTACK = "damage_triggered_attack"
    #: Schema 35. A reroll of a die just rolled.
    DIE_REROLL = "die_reroll"
    #: Schema 35. How many of an Advantage or Disadvantage roll's two d20s
    #: a reroll or replacement reaches.
    ADVANTAGE_DIE_ALTERATION_LIMIT = "advantage_die_alteration_limit"
    #: Schema 35. An attack's own range class and reach (the Unarmed Strike).
    ATTACK_REACH = "attack_reach"
    #: Schema 35. One of a record's sibling option components, chosen per use.
    EFFECT_OPTION_CHOICE = "effect_option_choice"
    #: Schema 35. An attack whose bonus and damage are printed formulas.
    FORMULA_ATTACK = "formula_attack"
    #: Schema 36, CRD Issue 15d C24. Heroic Inspiration gained at turn start.
    HEROIC_INSPIRATION_TURN_GAIN = "heroic_inspiration_turn_gain"
    #: Schema 36. Hit Points regained at the start of the subject's turns.
    TURN_START_HIT_POINT_REGAIN = "turn_start_hit_point_regain"
    #: Schema 36. A bonus to some ability checks equal to an ability modifier.
    ABILITY_CHECK_BONUS = "ability_check_bonus"
    #: Schema 36. An amount a feature subtracts from fall damage.
    FALL_DAMAGE_REDUCTION = "fall_damage_reduction"
    #: Schema 36. Hit Points the subject may drop to instead of 0.
    ZERO_HIT_POINT_ALTERNATIVE = "zero_hit_point_alternative"
    #: Schema 36. A fixed number of uses regained on finishing a rest.
    USES_UNTIL_REST = "uses_until_rest"
    #: Schema 36. Temporary Hit Points gained when an enemy drops to 0.
    KILL_TEMPORARY_HIT_POINTS = "kill_temporary_hit_points"
    #: Schema 36. A fall slowed to a rate, with no damage on landing.
    SLOWED_DESCENT = "slowed_descent"
    #: Schema 37, CRD Issue 15d C25. The GameMaster may give Heroic Inspiration.
    HEROIC_INSPIRATION_AWARD = "heroic_inspiration_award"
    #: Schema 37. An aura a class feature radiates from its holder.
    FEATURE_AURA = "feature_aura"
    #: Schema 37. A bonus to saving throws for the holder and its allies in it.
    AURA_SAVE_BONUS = "aura_save_bonus"
    #: Schema 37. How many such auras one creature benefits from, and who picks.
    AURA_BENEFIT_EXCLUSIVITY = "aura_benefit_exclusivity"
    #: Schema 37. Another feature's aura becomes a larger Emanation.
    AURA_SIZE_REPLACEMENT = "aura_size_replacement"
    #: Schema 37. Immunity to a condition while in another feature's aura.
    AURA_CONDITION_IMMUNITY = "aura_condition_immunity"
    #: Schema 37. Immunity to conditions while another feature's effect is active.
    CONDITION_IMMUNITY_WHILE_ACTIVE = "condition_immunity_while_active"
    #: Schema 38, CRD Issue 15d C26. A feat of the Fighting Style category.
    FIGHTING_STYLE_FEAT = "fighting_style_feat"
    #: Schema 38. A bonus to attack rolls with weapons of a range class.
    WEAPON_ATTACK_ROLL_BONUS = "weapon_attack_roll_bonus"
    #: Schema 38. A bonus to Armor Class while wearing armor of named categories.
    ARMORED_ARMOR_CLASS_BONUS = "armored_armor_class_bonus"
    #: Schema 38. Low damage-die faces counted as a higher face.
    DAMAGE_DIE_FLOOR = "damage_die_floor"
    #: Schema 38. An extra attack adds the ability modifier to its damage.
    EXTRA_ATTACK_ABILITY_DAMAGE = "extra_attack_ability_damage"
    #: Schema 38. A class feature's choice of Fighting Style feats.
    FIGHTING_STYLE_FEAT_CHOICE = "fighting_style_feat_choice"
    #: Schema 38. Cantrips learned instead of a Fighting Style feat.
    FIGHTING_STYLE_CANTRIP_OPTION = "fighting_style_cantrip_option"
    #: Schema 38. A creature's limb severed at a turn's end, and what follows.
    CREATURE_LIMB_SEVERANCE = "creature_limb_severance"
    #: Schema 39, CRD Issue 15d C27. A Reaction adding to AC against a hit.
    CREATURE_HIT_ARMOR_CLASS_REACTION = "creature_hit_armor_class_reaction"
    #: Schema 39. A Reaction adding to a check or save once it is made.
    CREATURE_ROLL_BONUS_REACTION = "creature_roll_bonus_reaction"
    #: Schema 39. A creature's Reactions per turn of combat.
    CREATURE_REACTION_ALLOWANCE = "creature_reaction_allowance"


# ---------------------------------------------------------------------------
# Shared typed value objects
# ---------------------------------------------------------------------------
#
# Families compose these rather than each flattening the same shape into its own
# fields. One definition of "a dice expression" means damage, healing, hit
# points, and recharge cannot drift into four incompatible spellings of it.
#
# They are frozen dataclasses, not dicts: a value object is as closed as a
# family, with its own builder and its own invariants.


@dataclass(frozen=True)
class DiceExpression:
    """``count`` dice of one size, plus a signed flat modifier.

    ``2d6 + 3`` is ``DiceExpression(2, DieSize.D6, 3)``. A modifier of 0 is a
    stated absence of one, not a missing value.
    """

    count: int
    die: DieSize
    modifier: int = 0


@dataclass(frozen=True)
class Rational:
    """An exact fraction — never a float.

    Challenge Rating 1/2 and a weight of 1/4 lb are exact source values.
    Rounding them into a float would make identity depend on binary
    representation and would quietly invent precision the source never stated.
    """

    numerator: int
    denominator: int


@dataclass(frozen=True)
class Money:
    """A stated price in one coin denomination."""

    amount: int
    currency: Currency


@dataclass(frozen=True)
class SpellCastingTime:
    """A spell's stated casting time.

    Either an action-economy cost (``Casting Time: Action``) or an elapsed time
    (``Casting Time: 1 Minute``) — the invariant below requires exactly one.
    """

    cost: ActionCost | None = None
    amount: int | None = None
    unit: TimeUnit | None = None


#: How long each printed calendar unit lasts, in seconds.
#:
#: Only the units the calendar itself fixes: sixty seconds in a minute, sixty
#: minutes in an hour, twenty-four hours in a day. These are properties of the
#: words, not rulings about the corpus, and they are what lets
#: :func:`casting_time_meets` compare two stated durations by magnitude instead
#: of by the rank of a unit's name.
#:
#: ``ROUND`` and ``TURN`` are slices of the initiative cycle whose length no
#: printed casting time states, so they are absent rather than assigned a
#: guessed one. :class:`CastingTimeThreshold` refuses them as a threshold unit,
#: and :func:`casting_time_meets` refuses them explicitly on the casting-time
#: side rather than answering a comparison it cannot make.
_CALENDAR_SECONDS: Mapping[TimeUnit, int] = {
    TimeUnit.SECOND: 1,
    TimeUnit.MINUTE: 60,
    TimeUnit.HOUR: 60 * 60,
    TimeUnit.DAY: 24 * 60 * 60,
}

#: The units a threshold may be stated in: exactly those with a fixed length,
#: and never a cadence of the initiative cycle. Derived from the conversion
#: table so no unit can be admitted as a threshold without a length to compare
#: it by.
_THRESHOLD_UNITS: frozenset[TimeUnit] = frozenset(_CALENDAR_SECONDS)


@dataclass(frozen=True)
class CastingTimeThreshold:
    """A least casting time a spell must print for a rule to reach it.

    Schema 7, and the whole of it. *"If you cast a spell that has a casting time
    of 1 minute or longer"* (``Magic``, p185) is a threshold over
    :class:`SpellCastingTime`'s **elapsed-time arm** — a printed property of the
    spell, read before any time passes — so a 1-minute casting satisfies it at
    the instant it begins.

    **Not** :attr:`ApplicabilityKind.ELAPSED_DURATION`, which ranges over time
    that has already passed in play. Stating this clause there would mean "once
    a minute of casting has been spent", which reaches the same spell a minute
    late and reaches a short spell that has been held for a minute.

    **Not** :class:`ActivationCostEligibilityFact` either, and the difference is
    what each clause does. ``Magic`` K1's *"a casting time of an action"* says
    which spells the **Magic action reaches**; this says which spells a
    *further requirement inside that action* applies to. A spell with a
    1-minute casting time falls outside K1, not outside the Magic action.

    **The immediate cases fall outside by structure, not by comparison.** A
    spell whose casting time is an Action, a Bonus Action or a Reaction states
    no amount and no unit at all — :class:`SpellCastingTime` admits exactly one
    arm — so there is nothing for an amount threshold to meet and no comparison
    that could be got wrong.

    **What it cannot answer, refused rather than guessed.** A round and a turn
    state no fixed length (see :data:`_CALENDAR_SECONDS`), so a casting time
    printed in one cannot be compared against a threshold at all:
    :func:`casting_time_meets` raises rather than returning an answer. Every
    other printed unit is compared by magnitude. No SRD casting time is printed
    in rounds or turns, so nothing in the corpus is reached by that refusal; a
    batch that forces one is a schema question rather than an arithmetic one,
    and is recorded in ``known_unknowns.md``.
    """

    #: At least this many of :attr:`at_least_unit`. Never below one: a
    #: threshold of zero reaches every timed casting and states nothing.
    at_least_amount: int
    at_least_unit: TimeUnit


class UncomparableCastingTimeError(ValueError):
    """Raised when a stated casting time has no length to compare.

    Fail loudly, deliberately. ``False`` is a substantive answer — *"this rule
    does not reach that spell"* — and returning it for a comparison that was
    never made would put a wrong eligibility decision behind a plain Boolean.
    """


def casting_time_meets(
    threshold: CastingTimeThreshold, casting_time: SpellCastingTime
) -> bool:
    """Whether a printed casting time satisfies *threshold*.

    Hand-authored code reading declarative data, which is what ADR-005d
    Decision 4 permits; there is no expression to interpret, no operator to
    select, and nothing here is authored in the projection.

    Both sides are reduced to seconds through :data:`_CALENDAR_SECONDS`, so the
    comparison respects the magnitude of the stated duration rather than the
    rank of the unit's name: 60 seconds meets a 1-minute threshold, 1 hour does
    not meet a 120-minute one, and 120 minutes meets a 1-hour one.

    The cost arm returns ``False``, and that is an answer rather than a gap: a
    spell cast as an Action, a Bonus Action or a Reaction prints no amount and
    no unit, so it states no duration for a duration threshold to reach.

    A round or a turn on either side raises
    :class:`UncomparableCastingTimeError`, because their length is not fixed by
    anything this module may read.
    """
    if casting_time.amount is None or casting_time.unit is None:
        return False
    if (
        casting_time.unit not in _CALENDAR_SECONDS
        or threshold.at_least_unit not in _CALENDAR_SECONDS
    ):
        raise UncomparableCastingTimeError(
            f"a casting time of {casting_time.amount} "
            f"{casting_time.unit.value} cannot be compared against a threshold "
            f"of {threshold.at_least_amount} {threshold.at_least_unit.value}: "
            "a round and a turn state no fixed length"
        )
    return casting_time.amount * _CALENDAR_SECONDS[casting_time.unit] >= (
        threshold.at_least_amount * _CALENDAR_SECONDS[threshold.at_least_unit]
    )


@dataclass(frozen=True)
class SpellRange:
    """A spell's stated range. ``feet`` is set exactly for ``RANGED``."""

    kind: RangeKind
    feet: int | None = None


@dataclass(frozen=True)
class SpellComponents:
    """A spell's stated components.

    The material *description* is governing prose, not a typed field: reducing
    "a diamond worth 300+ GP, which the spell consumes" to a boolean would lose
    the requirement. ``material_consumed`` is recorded because the source states
    it as a distinct mechanical fact.
    """

    verbal: bool
    somatic: bool
    material: bool
    material_consumed: bool = False


@dataclass(frozen=True)
class SpellDuration:
    """A spell's stated duration. ``amount``/``unit`` are set for ``TIMED``."""

    kind: DurationKind
    amount: int | None = None
    unit: TimeUnit | None = None
    concentration: bool = False


@dataclass(frozen=True)
class SizeComparison:
    """One size test: an absolute category, or a distance in categories.

    *"unless you are Tiny or two or more sizes smaller than it"* is two of
    these, both over the printed size vocabulary. Absolute and relative are
    distinct forms and never combine: a comparison carrying both would be two
    claims wearing one shape.

    **Operands are explicit, and both were missing.** The corpus reverses them
    using this identical shape: Grappled measures the subject against the
    counterpart (*"**you** are … two or more sizes smaller than **it**"*),
    while Unarmed Strike measures the counterpart against the subject
    (*"**the target** is no more than one size larger than **you**"*). Without
    ``measured``/``reference`` those two produce the same typed authority for
    opposite tests — the defect :class:`RollSpec` already fixed for rolls.

    ``reference`` is set exactly for the relative form and is ``None`` for the
    absolute one, which has no second operand; that is the same
    absolute/relative split the form itself observes, enforced rather than
    trusted.

    **The bound has a direction.** ``at_least`` carries *"two or more sizes
    smaller"*; ``at_most`` carries *"no more than one size larger"*. Exactly
    one is set: no corpus instance states a two-sided range, and admitting one
    would invent a form the source never uses.
    """

    #: Which participant the test is *about*. Required — a defaulted operand
    #: cannot be told from a derived one, because both values are legal.
    measured: ParticipantRole
    category: CreatureSize | None = None
    relation: SizeRelation | None = None
    at_least: int | None = None
    at_most: int | None = None
    #: Which participant the measured one is compared against. Relative form
    #: only; ``None`` for an absolute category test.
    reference: ParticipantRole | None = None


@dataclass(frozen=True)
class SizeQuantity:
    """One row of a printed per-size requirement table."""

    size: CreatureSize
    amount: Rational
    unit: MeasureUnit


@dataclass(frozen=True)
class ConsumptionBand:
    """The share of a printed daily requirement a rule tests, as a bounded band.

    Schema 5, replacing what ``CONSUMPTION_THRESHOLD`` ranged over. A single
    comparison could only ever state one side, so *"eats **but** consumes less
    than half"* and *"eats nothing"* both reduced to ``< 1/2`` — two
    mechanically different rules with one typed form, which is the collapse this
    succession exists to close. Malnutrition states them as two rules with two
    different consequences, so they must not share a payload.

    **One predicate over one operand, and deliberately not a conjunction.** The
    operand is the subject's consumption of ``quantity`` over ``period``,
    measured as a share of the printed requirement for its own size. The band
    has no operators, no nesting, and no way to combine two bands into a third;
    two bands cannot be conjoined any more than two ``Applicability`` values can.
    It is the same closed two-sided shape :class:`SizeComparison` already uses
    for its bounds, admitted here because the corpus states a two-sided form —
    *"eats but consumes less than half"* is ``0 < x < 1/2`` — which the size
    vocabulary never does.

    The four forms the corpus states, and nothing else:

    * *"drinks less than half the required water"* — upper ``1/2`` exclusive,
      no lower bound;
    * *"eats but consumes less than half"* — lower ``0`` exclusive, upper
      ``1/2`` exclusive;
    * *"eats nothing"* — lower and upper ``0``, both inclusive;
    * *"drinks the full amount required for a day"* — lower ``1`` inclusive, no
      upper bound.

    ``sustained_at_least`` is **how long the subject has continuously been inside
    this band**, and it is part of the same single predicate rather than a second
    one: *"a creature that eats nothing **for 5 days**"* is one state with a
    duration, not a zero-food test conjoined with an unrelated elapsed clock.
    Stating it as ``ELAPSED_DURATION(5, DAY)`` beside the band would say "five
    days have passed", which is true of every creature alive on day five.
    **At least**, never exactly: the fifth day and every later day are alike
    while no food is eaten, which is what the source's *"as well as an additional
    level at the end of each subsequent day without food"* states.

    That "each subsequent day" needs no further structure. A component's
    ``applies_when`` says *when this component applies at all*, so a component
    whose applicability is this band and whose ``recurs`` is a daily boundary
    repeats only while the band holds, and stops the day eating resumes.
    """

    quantity: RequiredQuantity
    period: TimePeriod
    #: Unbounded below when ``None``. A share, so never negative.
    lower: Rational | None = None
    lower_inclusive: bool = False
    #: Unbounded above when ``None``.
    upper: Rational | None = None
    upper_inclusive: bool = False
    #: How long the subject has continuously been inside this band, at least.
    sustained_at_least: int | None = None
    sustained_unit: TimeUnit | None = None


@dataclass(frozen=True)
class DamageInterval:
    """The interval a damage amount is dealt *per*, never beside.

    Schema 5. Falling states *"1d6 Bludgeoning damage at the end of the fall for
    every 10 feet it fell, to a maximum of 20d6"*: one amount, repeated per
    interval, with a ceiling. Schema 4 spelled that as a :class:`DamageFact`
    beside a :class:`ScalingFact`, and the pair has two readings — 1d6 *plus*
    1d6 per 10 feet, or 1d6 *per* 10 feet — because nothing on either fact says
    which. A 30-foot fall is 3d6 under one reading and 4d6 under the other, so
    the ambiguity is a wrong answer, not a stylistic one.

    Stating the interval on the damage itself removes the choice: the amount the
    fact carries **is** the per-interval amount, and there is no base beside it.
    ``ScalingFact`` is refused for :attr:`ScalingBasis.DISTANCE_FALLEN`
    accordingly, and a component may not hold this beside a damage-effect
    scaling — one way to say it, checked rather than documented.
    """

    #: What is measured. Restricted to the distance bases, so a level-scaled
    #: increase cannot arrive here wearing a distance unit.
    basis: ScalingBasis
    #: The size of one interval — 10, for *"every 10 feet"*.
    amount: int
    unit: DistanceUnit


@dataclass(frozen=True)
class RollSpec:
    """Exactly which roll a fact is about: whose, what kind, and of what ability.

    One shared definition rather than three fields repeated per family, for the
    same reason :class:`DiceExpression` is shared: *"Disadvantage on Dexterity
    saving throws"* and *"you automatically fail … Dexterity saving throws"*
    name the same roll, and two spellings of it would drift.

    Both axes are load-bearing and both were missing:

    * ``actor`` — without it *"Attack rolls against you have Advantage, and your
      attack rolls have Disadvantage"* (Blinded) and its exact inverse
      (Invisible) produce identical typed authority.
    * ``ability`` — without it *"Disadvantage on Dexterity saving throws"*
      (Restrained) can only be stated as disadvantage on *every* saving throw,
      which is not a lossy representation but a false one.

    ``ability`` is ``None`` when the source does not name one, and is never
    guessed: an attack roll has no ability qualifier in the source's own
    phrasing, so the field stays absent rather than being filled from the
    weapon's or spell's ability.
    """

    actor: RollActor
    context: RollContext
    #: Set exactly when the source names an ability, which it does only for
    #: ability checks and saving throws.
    ability: AbilityScore | None = None
    #: Set exactly when the source prints a skill in parentheses after the
    #: ability. Post-schema-3: omitted from the canonical payload when unset, so
    #: a schema-3 roll keeps its exact key after being lifted. See
    #: :class:`_PostSchema3Field`.
    skill: Skill | None = None


@dataclass(frozen=True)
class AbilityCheckFact:
    """A check or save with a typed DC source.

    Deliberately **not** migrated onto :class:`RollSpec`. This family states
    *that a roll is called for and where its DC comes from*; ``RollSpec`` says
    *which roll a stated modification applies to*, and it selects that roll by
    a :class:`RollActor` polarity this family has no use for.

    Schema 6 added ``against_subject``, which is not that polarity returning by
    another name. It is a single boolean, admitted only where the DC is a
    *recorded check total*, and it names who makes the check the DC is stated
    for — the reading a two-member actor vocabulary cannot express and a merge
    onto ``RollSpec`` would still get wrong.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.ABILITY_CHECK

    #: The ability the source names, or ``None`` where it deliberately names
    #: none. **Optional since schema 6**, and never omitted from the canonical
    #: payload: this is a schema-1 field, so ``"ability": null`` is an explicit
    #: statement that the source fixed no ability rather than an absence that
    #: could also read as a default.
    #:
    #: ``Influence`` (p184) is the forced case: *"you must make an ability
    #: check"* whose ability the GM chooses, beside a **stated** DC. Under a
    #: required ability the fact cannot be emitted at all, and the printed DC
    #: loses its carrier — so requiring the field suppressed authority the
    #: source prints rather than protecting it. A fact stating no ability states
    #: no skill and offers no alternatives either, since both are pairings with
    #: an ability that is not there.
    ability: AbilityScore | None
    dc_kind: DcKind
    #: Which of the D20 Tests the source calls for. **Required, and schema 5.**
    #:
    #: Until schema 5 this family carried no roll-context axis, so *"must
    #: succeed on a DC 10 Constitution saving throw"* (Malnutrition) and a DC 10
    #: Constitution ability check produced byte-identical typed authority. Those
    #: are different rolls — one adds save proficiency, the other skill
    #: proficiency — and a consumer reading the typed surface could not tell
    #: them apart. The family's own docstring had declared its scope as "a check
    #: or save" since schema 1, which made the collapse legal rather than
    #: absent; Owner Decision 2026-09-02 settles it as a required axis.
    #:
    #: Required rather than defaulted, and therefore never omitted from the
    #: canonical payload: a default would make one of the two spellings free and
    #: re-create exactly the collapse, because the omitted form and the stated
    #: form would hash alike. Nothing already accepted moved when this axis was
    #: added — the ``conditions-1`` content the schema-5 lift crossed holds no
    #: ability-check fact at all. ``hazards-1``, reviewed under schema 5, states
    #: the axis outright.
    #:
    #: Exactly two members are admitted. An attack roll has no DC source, and
    #: ``INITIATIVE`` and the ``D20_TEST`` umbrella name no single roll this
    #: family could state a difficulty for.
    #:
    #: **Keyword-only**, so it is required without displacing a positional
    #: argument. A required field must precede every defaulted one, which would
    #: have made ``AbilityCheckFact(WISDOM, FIXED, 15)`` bind ``15`` to this
    #: axis instead of to ``dc_value`` — silently, at every existing call site.
    #: Keyword-only keeps the declared order and forces the distinction to be
    #: named wherever it is stated, which is the whole point of admitting it.
    context: RollContext = declared_field(kw_only=True)
    dc_value: int | None = None
    #: The statistic a two-sided DC yields to, stated exactly for
    #: ``HIGHER_OF_FIXED_OR_TARGET_ABILITY_SCORE``. Schema 6, and omitted from
    #: the canonical payload when unset, so every schema-1 through schema-5
    #: ability check keeps the exact key it was accepted with.
    #:
    #: A separate field from ``ability`` because they name different creatures'
    #: statistics: ``ability`` is what the *roller* rolls, this is a score of
    #: whatever the action is directed at. Folding them would state that the
    #: subject rolls against their own Intelligence.
    dc_ability: AbilityScore | None = None
    #: The roll this DC is stated for is made by someone other than the subject,
    #: against them. Schema 6, and omitted when false.
    #:
    #: ``Hide`` (p183) states its own Stealth check and then a **second** check
    #: — *"the DC for a creature to find you with a Wisdom (Perception) check"* —
    #: made by the finder. Without this the second fact reads as the subject
    #: making a Perception check to find themselves, which is false rather than
    #: lossy. Restricted to the one DC source that states such a roll, so an
    #: absent flag keeps exactly one reading.
    against_subject: bool = False
    #: The skill the source prints in parentheses after the ability, when it
    #: prints one. Its governing ability must be ``ability`` — the Skills table
    #: fixes that pairing, so a mismatch is a build-time error rather than data
    #: a consumer has to second-guess.
    skill: Skill | None = None
    #: The **complete** set of equally-valid rolls the source offers for this
    #: one DC — including the pair this fact carries, not extras beside it:
    #: Falling's *"a DC 15 Strength (Athletics) **or** Dexterity (Acrobatics)
    #: check"*. Neither a bare Strength nor a bare Dexterity claim is true of
    #: that rule, so without this the clause cannot be typed at all.
    #:
    #: Empty means no choice was offered and ``ability``/``skill`` are the whole
    #: claim. Non-empty means the choice is closed and this fact's own
    #: ``ability``/``skill`` pair appears in it exactly once, every member is
    #: rolled as an ability check, and they share the DC above.
    #:
    #: A **closed set of same-shaped rolls**, not an expression: no operators,
    #: no nesting, and nothing to negate. Three rules across two top-level
    #: sections state this shape — Falling, Grappling, and the Rope of
    #: Entanglement.
    #:
    #: The DC stays on the fact because the source states one DC for every
    #: option. Held in canonical order rather than authoring order, so two
    #: authorings of one set produce one ``fact_key``; the invariant enforces it
    #: instead of the serializer, because :func:`fact_payload` is generic over
    #: every family and must not acquire per-family ordering rules.
    alternatives: tuple[RollSpec, ...] = ()


@dataclass(frozen=True)
class CreatureAbilityScoreFact:
    """One row of a creature's ability grid.

    The production release prints **three** columns per ability, and they do not
    always agree with each other by derivation — the Mummy's Wisdom row is
    ``12 / +1 / +3``, where the save bonus reflects proficiency the score alone
    does not state. All three are recorded, and the two printed bonuses stay
    optional because a stat block that prints only a score has not stated them.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.CREATURE_ABILITY_SCORE

    ability: AbilityScore
    score: int
    #: The printed ability modifier column, when the source prints one.
    modifier: int | None = None
    #: The printed saving-throw column, when the source prints one.
    save_modifier: int | None = None


@dataclass(frozen=True)
class SpellDescriptorFact:
    """The typed descriptor line a spell record carries.

    One fact rather than five, because the source prints one line —
    ``Level 9 Conjuration (Sorcerer, Wizard) Casting Time: Action Range: Self
    Components: V Duration: Instantaneous`` — and a component may claim a span
    primarily only once. Splitting it into five families would force the
    accepted classification to cut that line into five sub-spans purely to
    satisfy the provenance rule, which is a representation artefact rather than
    a distinction the source makes.

    The material *description* remains prose-bound: see :class:`SpellComponents`.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.SPELL_DESCRIPTOR

    level: int
    school: SpellSchool
    ritual: bool
    concentration: bool
    casting_time: SpellCastingTime | None = None
    spell_range: SpellRange | None = None
    components: SpellComponents | None = None
    duration: SpellDuration | None = None


@dataclass(frozen=True)
class ProficiencyBonusBandFact:
    """One printed row of the Proficiency Bonus table.

    **The index is the source's own "Level or CR" column**, which reads two
    ways in one column: a character's level, or a monster's Challenge Rating.
    That is not an ambiguity to resolve here. The table prints one progression
    and a creature brings whichever index it has, so this family states the band
    and the bonus, and nothing infers a second axis from the numbers.

    ``minimum`` is nullable because the first row is printed ``Up to 4``, which
    states no lower bound at all. Writing 1 there would author a bound the
    source does not print, and would silently exclude every Challenge Rating
    below 1 -- CR 0, 1/8, 1/4 and 1/2 are all real -- from the only band that
    covers them. It carries no default, so an open band is a stated ``None``
    rather than a forgotten argument.

    A band, never a per-level row. Expanding ``5-8`` into four
    :class:`ProgressionEntryFact` entries would state four levels the table
    never prints, would drop the Challenge Rating reading entirely, and would
    need ``entitlement_key`` to carry the bonus -- which that field's own
    contract forbids in those words.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.PROFICIENCY_BONUS_BAND

    bonus: int
    maximum: int
    minimum: int | None


@dataclass(frozen=True)
class ProficiencyApplicationFact:
    """Where one kind of proficiency adds the Proficiency Bonus.

    **Required use.** Validation and execution need to know, for a given roll,
    whether a proficiency the sheet records adds the bonus to it at all. The
    section states that four times, once per kind, and each names a different
    roll: a skill proficiency adds to ability checks, a saving-throw
    proficiency to saves, a weapon proficiency to attack rolls, a tool
    proficiency to ability checks made using the tool.

    **Consequence of omission.** Left as prose, the four collapse into the
    umbrella sentence *"applied to a D20 Test when the creature has proficiency
    in a skill, in a saving throw, or with an item"*, which reads as *any* D20
    Test for *any* proficiency — a weapon proficiency adding to saves, a
    saving-throw proficiency adding to attack rolls. The umbrella is one
    sentence about four rules, not one rule.

    **What this deliberately does not state.** *Which* skill, save, weapon or
    tool a creature has is character state owned by the sheet, and whether a
    given skill or tool is relevant to the check in front of the table is the
    GameMaster's call by the source's own words. This says only where the bonus
    applies once those two answers exist. ``roll`` reuses :class:`RollSpec`
    rather than minting a roll field, and names no ability: the source says
    *"saves that use a particular ability"* and never which.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.PROFICIENCY_APPLICATION

    proficiency: ProficiencyKind
    roll: RollSpec


@dataclass(frozen=True)
class ProficiencyBonusOperationLimitFact:
    """How many times one arithmetic operation may touch the bonus, and when.

    **Required use.** The section prints three limits and an order:
    *"can't be added to a die roll or another number more than once"*;
    *"might be multiplied or divided (doubled or halved, for example)
    **before being added**"*; *"Whenever the bonus is used, it can be
    multiplied only once and divided only once"*.

    **Consequence of omission.** Arithmetic. Code that adds the bonus and then
    doubles it produces a different number from code that doubles and then
    adds, and code that adds twice from two sources produces a third. Each is
    wrong against a rule the source prints in plain words, and none of the
    three is detectable from the bonus value alone.

    ``precedes`` is the printed ordering and nothing more: ``MULTIPLY`` and
    ``DIVIDE`` are stated to happen before ``ADD``. It is ``None`` on the
    addition itself, which the source orders against nothing. No relative
    order between multiplication and division is stated, so none is authored
    here.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.PROFICIENCY_BONUS_OPERATION_LIMIT

    operation: ProficiencyBonusOperation
    maximum_applications: int
    precedes: ProficiencyBonusOperation | None


@dataclass(frozen=True)
class ProficiencyBonusUseFact:
    """One use of the Proficiency Bonus the section states outside a pairing.

    **Required use.** The section's opening paragraph states where the bonus
    goes twice over. Four clauses pair a proficiency kind with a roll, and one
    sentence adds two uses that name no kind at all: *"The bonus is also used
    for spell attacks and for calculating the DC of saving throws for
    spells."* One fact per stated use.

    **Consequence of omission.** :class:`ProficiencyApplicationFact` is closed
    on the four printed pairings, so with this family absent the typed inputs
    say the bonus reaches ability checks, saves and attack rolls and nothing
    else. A spell attack and a spell save DC would then be computed without a
    bonus the source says is part of them -- a wrong number, from a sentence
    that is printed in plain words.

    **What this deliberately does not state.** No formula, no ability, no
    target DC, no spellcasting proficiency and no consumer. The source
    sentence states *that* the bonus is used for these two things; what else
    goes into a spell attack or into "calculating the DC" is stated elsewhere
    and is not read here. There is deliberately no ``roll``: a spell attack is
    a roll and a spell save DC is not, and one field that was a roll for one
    member and absent for the other would be a shape the sentence does not
    have. ``DcKind.SPELL_SAVE_DC`` is not reused as this field's type for the
    same reason -- it is a vocabulary of *how a DC is set*, and this is not a
    DC-setting fact -- and :class:`AttackKind` is not reused because its
    members force a melee/ranged distinction this sentence never draws.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.PROFICIENCY_BONUS_USE

    use: ProficiencyBonusUse


@dataclass(frozen=True)
class ProgressionEntryFact:
    """One level-indexed entitlement from a progression table.

    ``entitlement_key`` names *what* is granted. It is a semantic key, never a
    place to smuggle a second dimension: spell slots are indexed by slot level
    as well as character level, and they get their own family
    (:class:`SpellSlotProgressionFact`) precisely so nobody writes
    ``entitlement_key="slots_level_3"``.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.PROGRESSION_ENTRY

    level: int
    entitlement_key: str
    quantity: int | None = None


@dataclass(frozen=True)
class SpellSlotProgressionFact:
    """One cell of a class table's spell-slot grid.

    Two typed indices, because the source's grid has two: the class table at
    p31 is ``Level | Class Features | Cantrips | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
    9``, where the row is the character level and each numbered column is a slot
    level. Encoding the slot level into a string key would be exactly the
    stringly escape hatch ADR-005d Decision 4 forbids.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.SPELL_SLOT_PROGRESSION

    character_level: int
    slot_level: int
    slots: int


@dataclass(frozen=True)
class SpellListQualifierFact:
    """A stated qualifier on one entry of a class spell list.

    Membership itself is a :attr:`RelationshipKind.SPELL_LIST_MEMBER` edge; this
    carries what the ``Special`` column of the 73 ``Spell | School | Special``
    tables says *about* that membership. A qualifier fact without its
    membership edge is rejected by :mod:`validation` — the two are one claim.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.SPELL_LIST_QUALIFIER

    spell_record_key: str
    always_prepared: bool = False
    minimum_class_level: int | None = None


@dataclass(frozen=True)
class AttackRollFact:
    """One stated attack roll.

    ``Melee Attack Roll: +5, reach 5 ft.`` — the reach and the two range bands
    are separate optional fields because a melee attack states reach, a ranged
    attack states a normal and a long range, and inventing the absent one would
    be inventing authority.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.ATTACK_ROLL

    attack_kind: AttackKind
    to_hit_bonus: int
    reach_feet: int | None = None
    range_normal_feet: int | None = None
    range_long_feet: int | None = None


@dataclass(frozen=True)
class DamageFact:
    """One stated damage amount of one type.

    ``Hit: 10 (2d6 + 3) Bludgeoning damage`` carries both the rolled expression
    and the printed average, and both are retained: the average is what a stat
    block uses when the GameMaster does not roll, so dropping it would lose a
    stated mechanical value.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.DAMAGE

    damage_type: DamageType
    dice: DiceExpression | None = None
    flat_amount: int | None = None
    stated_average: int | None = None
    #: A stated ceiling on the number of dice, whatever the scaling would
    #: otherwise reach: Falling's *"to a maximum of 20d6"*. The corpus states
    #: this once, and it is admitted anyway — Issue #137 contract 3 and
    #: ADR-005d Decision 4 require a specific typed family where the union
    #: cannot carry substantive authority, unless an honest affirmative
    #: prose-bound classification preserves the meaning. A dice ceiling is
    #: mechanically crisp and not irreducible, so prose would be a backlog
    #: state. This is the smallest faithful form: a nullable integer on the
    #: family that already states the amount, with no vocabulary to overfit.
    #: Post-schema-3, so it is omitted when unset and no accepted damage fact
    #: moves.
    maximum_dice: int | None = None
    #: The interval this amount is dealt **per**, when the source states one:
    #: Falling's *"for every 10 feet it fell"*. When set, ``dice`` is the
    #: per-interval amount and there is no base beside it — see
    #: :class:`DamageInterval` for why the schema-4 damage-plus-scaling pair
    #: could not say that. Post-schema-4, so it is omitted when unset and no
    #: accepted or schema-4 damage fact moves.
    per: DamageInterval | None = None


@dataclass(frozen=True)
class HealingFact:
    """One stated restoration of hit points.

    ``restores_all_hit_points`` is Wish's *Instant Health* — "regain all Hit
    Points" is a stated effect with no amount, not an amount nobody recorded.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.HEALING

    dice: DiceExpression | None = None
    flat_amount: int | None = None
    restores_all_hit_points: bool = False


@dataclass(frozen=True)
class DamageResponseFact:
    """One resistance, immunity, or vulnerability, to a type or to all damage.

    The Mummy prints ``Vulnerabilities Fire`` and ``Immunities Necrotic,
    Poison`` — three facts, not one list, so each carries its own provenance.

    ``scope`` exists because the source also states the whole-set form:
    *"You have Resistance to all damage"* (Petrified) and *"Immunity to all
    damage"* (Damage Threshold), 12 times across seven sections. That is one
    claim, and it must stay one claim — thirteen enumerated facts would each
    need a ``PRIMARY`` provenance claim on the same span, which validation
    rejects.

    ``except_types`` carries the stated exceptions of the ``ALL`` form —
    *"Resistance to all damage except Force damage"* (Barbarian),
    *"except Psychic and Radiant"* (Boon of Truesight), *"Immunity to all
    damage except Fire"* (the mummy lord's heart). It is held sorted and
    duplicate-free so one claim has one canonical payload and therefore one
    fact key.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.DAMAGE_RESPONSE

    response: DamageResponseKind
    scope: DamageScope = DamageScope.SPECIFIC
    #: Set exactly for ``SPECIFIC``.
    damage_type: DamageType | None = None
    #: Permitted only for ``ALL``; sorted, non-empty when present.
    except_types: tuple[DamageType, ...] = ()


@dataclass(frozen=True)
class ConditionEffectFact:
    """One condition a component applies, removes, or is immune to."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CONDITION_EFFECT

    condition: ConditionKind
    effect: ConditionEffectKind


@dataclass(frozen=True)
class CreatureDefenseFact:
    """A creature's stated Armor Class and Hit Points.

    ``AC 11`` … ``HP 58 (9d8 + 18)`` — the average and the expression are both
    printed, and both are recorded for the same reason as :class:`DamageFact`.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.CREATURE_DEFENSE

    armor_class: int
    hit_points: int
    hit_point_dice: DiceExpression | None = None


@dataclass(frozen=True)
class CreatureSpeedFact:
    """One of a creature's movement speeds. ``Speed 20 ft.``

    Schema 23 (#211 M2b3c, raw candidate C10) adds five fields, each omitted
    when unset so every accepted payload keeps its canonical form:

    ``hover``
        Only on a Fly Speed printed *"(hover)"*. It records what the stat
        block prints and nothing more: the creature doesn't fall when it has
        the Prone condition or a Speed of 0 (``rules-glossary.md``:899).
        Whether a hovering creature falls when it is Paralyzed, Unconscious or
        killed is not stated here; that is the GameMaster's call (Owner
        Decision 2026-12-01: magic or effort keeps it aloft).

    The other four say when the speed applies. At most one is set, and a fact
    with none of them is the creature's true form, which always applies:

    ``form``
        Only while the creature is in the named form (a Shape-Shift form or a
        lycanthrope's beast form). A form that states speeds of its own uses
        exactly those in place of the true form's; a form that states none
        keeps the true form's.
    ``variant``
        Only for the named variant chosen when the creature is summoned
        (Giant Insect *"Wasp only"*), in addition to the speeds with no
        condition.
    ``minimum_spell_level``
        Only when the creature was summoned with a spell of at least that
        level (Otherworldly Steed *"requires level 4+ spell"*), in addition.
    ``gamemaster_choice``
        One of the profile's choice speeds applies, chosen by the GameMaster
        (Swarm of Insects *"Climb or Fly 20 ft. (GM's choice)"*), in addition.
        A profile states none or at least two; that count is relational.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.CREATURE_SPEED

    mode: MovementMode
    feet: int
    hover: bool = False
    form: str | None = None
    variant: str | None = None
    minimum_spell_level: int | None = None
    gamemaster_choice: bool = False


@dataclass(frozen=True)
class CreatureChallengeFact:
    """A creature's stated Challenge Rating and proficiency bonus.

    CR is a :class:`Rational` because ``CR 1/2`` is an exact source value.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.CREATURE_CHALLENGE

    challenge_rating: Rational
    proficiency_bonus: int | None = None


@dataclass(frozen=True)
class ActionEconomyFact:
    """What action-economy slot a component's effect consumes."""

    FAMILY: ClassVar[FactFamily] = FactFamily.ACTION_ECONOMY

    cost: ActionCost


@dataclass(frozen=True)
class ResourceRecoveryFact:
    """A limited resource and when the source says it comes back.

    ``recharge_die``/``recharge_minimum`` carry ``Recharge 5–6``; they are set
    exactly for :attr:`RecoveryTrigger.RECHARGE_ROLL`.

    This records *cadence*, not an adjudication parameter. How a variable
    recovery amount is chosen at play time remains the ADR-015b Known Unknown.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.RESOURCE_RECOVERY

    resource_key: str
    recovers_on: RecoveryTrigger
    uses: int | None = None
    recharge_die: DieSize | None = None
    recharge_minimum: int | None = None


@dataclass(frozen=True)
class AdvantageFact:
    """A stated advantage or disadvantage on an exactly identified roll.

    ``You have Disadvantage on attack rolls with a Heavy weapon if …`` — the
    *condition* under which it applies is governing prose; that it is
    disadvantage on the subject's own attack rolls is this fact.

    ``roll`` replaces the former bare ``context``. Which roll a rule modifies is
    not only its kind: Prone states three distinct modifications of attack rolls
    in one clause, and under a bare context two of them collapsed into the same
    payload and were rejected as a duplicate fact.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.ADVANTAGE

    state: AdvantageState
    roll: RollSpec
    #: How the benefit is used up, where the source states a limit. Schema 6,
    #: and omitted from the canonical payload when unset, so every advantage
    #: accepted before it keeps the exact key it already had.
    #:
    #: ``Help`` (pp182-183) states one on both arms — *"the **next** ability
    #: check they make"*, *"the **next** attack roll"* — beside an expiry.
    #: Without it the grant reads as unlimited advantage until the expiry, which
    #: is a stronger rule than the source states.
    use_limit: BenefitUseLimit | None = None
    #: The proficiencies a creature must hold **together** for this advantage
    #: to apply. Schema 14, and omitted from the canonical payload when empty,
    #: so every advantage accepted before it keeps the exact key it already
    #: had.
    #:
    #: Tool proficiency states the one conjunction this corpus has met: *"If
    #: you have proficiency with a tool, you can add your Proficiency Bonus to
    #: any ability check you make that uses the tool. If you have proficiency
    #: in the skill that's also used with that check, you have Advantage on the
    #: check too."* Two proficiencies, both required. Left off, the fact reads
    #: as unconditional Advantage on the check, which is a stronger rule than
    #: the source states; pushed into :class:`Applicability`, it would need a
    #: conjunction that structure deliberately does not have — ``ANY_OF`` is a
    #: flat disjunction, and adding an ``ALL_OF`` beside it would open the
    #: predicate language that contract refuses in its own words.
    #:
    #: A closed tuple of kinds, local to this family, is therefore the whole
    #: extension: it says *which* proficiencies, not *which skill* or *which
    #: tool* — those are sheet state — and it cannot combine into a third
    #: term. Canonically ordered and without repeats, so one requirement has
    #: one payload.
    requires_proficiencies: tuple[ProficiencyKind, ...] = ()


@dataclass(frozen=True)
class AutomaticOutcomeFact:
    """A D20 Test the source resolves without a roll.

    *"You automatically fail Strength and Dexterity saving throws"* is two
    facts, one per named ability, because the source names two rolls. Distinct
    from :class:`AdvantageFact`: an automatic outcome is not an extreme
    advantage, it is the absence of the roll.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.AUTOMATIC_OUTCOME

    roll: RollSpec
    outcome: AutomaticOutcome


@dataclass(frozen=True)
class SpeedModificationFact:
    """A stated change to the subject's own Speed.

    Distinct from :class:`CreatureSpeedFact`, which states what a creature's
    stat block prints. This states what a rule *does* to whatever Speed the
    subject has — *"Your Speed is 0 and can't increase"* (five conditions),
    *"the target's Speed is reduced by 15 feet"* (Classes), *"Speed is halved"*
    (Spells). Using the stat-block family for that would claim the subject's
    printed Speed is 0.

    ``mode`` is ``None`` when the source modifies Speed unqualified, and names a
    mode only where the source does (*"your Fly Speed is reduced to 0"*).
    ``feet`` is set exactly for ``SET_TO`` and ``REDUCED_BY``; ``HALVED`` states
    no number.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.SPEED_MODIFICATION

    change: SpeedChange
    feet: int | None = None
    mode: MovementMode | None = None
    #: "and can't increase" — stated by every condition that zeroes Speed.
    can_increase: bool = True


@dataclass(frozen=True)
class ActionRestrictionFact:
    """An action-economy slot the subject cannot use.

    *"You can't take any action, Bonus Action, or Reaction"* (Incapacitated) is
    three facts, one per named slot. The inverse of
    :class:`ActionEconomyFact`, which states what an effect *consumes*; a cost
    cannot express a prohibition.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.ACTION_RESTRICTION

    cost: ActionCost


@dataclass(frozen=True)
class CriticalHitRuleFact:
    """A stated change to when an attack roll is a Critical Hit.

    ``threshold`` is the lowest d20 face that scores a Critical Hit, set exactly
    for ``THRESHOLD_LOWERED`` (*"on a roll of 19 or 20"* → 19).
    ``AUTOMATIC_ON_HIT`` states no threshold: any hit is a Critical Hit, and the
    circumstance under which the rule applies (*"if the attacker is within 5
    feet of you"*) is governing prose.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.CRITICAL_HIT_RULE

    change: CriticalHitChange
    threshold: int | None = None


@dataclass(frozen=True)
class StateEffectFact:
    """One typed state effect from the closed observed vocabulary.

    The *typed state effects* group #137 contract 3 names. Closed and
    evidence-bound: see :class:`StateEffectKind` for the per-member sibling
    evidence that admitted it. A state a batch cannot type is honestly
    unresolved, never a new member added to make a batch pass.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.STATE_EFFECT

    effect: StateEffectKind


@dataclass(frozen=True)
class SensoryCapabilityFact:
    """A perceptual capability a rule grants or removes.

    *"You can't see"* (Blinded) and *"You can't hear"* (Deafened) state
    deterministic capability states. That some downstream consequences are
    contextual is a fact about narration, not about the rule, so these are
    typed rather than prose-bound. ``range_feet`` is set only for a grant that
    states one; a removal has no range.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.SENSORY_CAPABILITY

    sense: Sense
    can_perceive: bool
    range_feet: int | None = None


@dataclass(frozen=True)
class ConditionLevelFact:
    """A stated change to how many levels of a condition the subject has.

    :class:`ConditionEffectFact` says a condition applies or is removed;
    it cannot say *how many levels*, and for Exhaustion the level is the
    mechanic — level 1 and level 6 differ by death. Exactly one of ``amount``
    and ``all_levels`` is set: *"removes 1 of your Exhaustion levels"* against
    Suffocation's *"removes all levels of Exhaustion"*.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.CONDITION_LEVEL

    condition: ConditionKind
    direction: LevelDirection
    amount: int | None = None
    all_levels: bool = False
    #: "This condition is cumulative." Stated only where the source states it.
    cumulative: bool = False
    #: "Exhaustion caused by dehydration", "levels it gained from suffocating" —
    #: this change reaches only the levels the **owning record** caused, not
    #: every level of the condition. Scoped at record grain because that is the
    #: grain the source states it at; a record with several gain paths scopes
    #: all of them alike, which is exactly what "caused by malnutrition" means.
    #: Post-schema-3: omitted when False, so a schema-3 level fact keeps its key.
    cause_scoped: bool = False


@dataclass(frozen=True)
class MovementCostFact:
    """What movement costs — a per-foot surcharge, or a lump expenditure.

    The movement-economy counterpart of :class:`ActionEconomyFact`: it states
    the cost, never what the cost buys. ``feet`` is set exactly for
    :attr:`MovementAmount.FEET`; ``HALF_SPEED`` states no number, the same way
    :attr:`SpeedChange.HALVED` does.

    Distinct from :class:`SpeedModificationFact`, and the distinction is not
    cosmetic: Prone charges a one-off expenditure derived from Speed, it does
    not halve Speed, so ``SpeedModificationFact(HALVED)`` here would be false
    rather than lossy.

    **``payer`` names whose movement budget is charged.** Grappled charges the
    *grappler* — *"every foot of movement costs **it** 1 extra foot"* — which is
    not the record's subject. Without this field that rule and its exact inverse
    are byte-identical typed authority, which is false rather than lossy.
    Measured corpus-wide: across every movement cost in the SRD, Grappled is the
    only one charged to a non-subject, and it says so explicitly.

    ``payer`` is **required and undefaulted**. ``SUBJECT`` being overwhelmingly
    common is a fact about the corpus, not a licence to supply it by omission:
    no checker can distinguish a payer that was derived from one that was
    defaulted, because both values are legal in isolation. The guarantee has to
    come from the type.

    **``rounding`` is set exactly for a fractional amount.** ``HALF_SPEED``
    states a fraction and the source says how it resolves — Prone's *"half your
    Speed (round down)"*, and Mounting and Dismounting's identical wording.
    ``FEET`` states an exact integer and needs none, so the field is ``None``
    there; that mirrors the existing ``feet`` rule, where ``FEET`` requires a
    distance and ``HALF_SPEED`` forbids one.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.MOVEMENT_COST

    kind: MovementCostKind
    amount: MovementAmount
    #: Whose movement budget is charged. Required; see the class docstring.
    payer: ParticipantRole
    feet: int | None = None
    rounding: RoundingRule | None = None


@dataclass(frozen=True)
class MovementPermissionFact:
    """A movement mode the subject may use.

    Prone's *"to crawl"*, and Tsunami's *"A creature caught in the wall can
    move by swimming."* Two instances in two sections: the thinnest family
    admitted here, and stated as such. Its vocabulary is stronger than its
    sibling count — the mode list is printed at Playing the Game > Movement and
    Position.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.MOVEMENT_PERMISSION

    mode: MovementMode


@dataclass(frozen=True)
class MovementTransportFact:
    """One creature's movement relocates another.

    Grappled's *"The grappler can drag or carry you when it moves"* — a
    mechanical permission that had no typed home and was previously recorded as
    framing prose. Distinct from :class:`MovementPermissionFact`, which names a
    locomotion mode *the subject itself may use* and cannot carry a second
    participant at all.

    **Both roles are stated**, even though two members plus the distinctness
    invariant carry one bit of information. The corpus reverses them: Grappled
    and Darkmantle carry the subject, while Gelatinous Cube and Shambling Mound
    carry the counterpart. An implied carrier would reintroduce exactly the
    by-convention inference that made those pairs indistinguishable, and stating
    both survives a third role being admitted later without re-meaning a field.

    **States the coupling only.** What transport costs is a
    :class:`MovementCostFact` beside it, because the corpus states transport
    with a cost (Grappled), with no cost statement at all (Gelatinous Cube),
    and with an explicit absence of cost (Shambling Mound, whose waiver targets
    a surcharge defined in *another record* and is deliberately not represented
    in this version — see ``docs/architecture/known_unknowns.md``).

    **The family boundary is creature-to-creature transport**, and the test is
    whether the mover spends a movement budget. An effect anchored to a creature
    — an Emanation, Arcane Hand, a Scrying sensor, the Djinni's whirlwind, whose
    *"moves with the whirlwind"* is phrased identically to the cube's — has no
    budget to charge and never states a cost. Admitting those would need a
    participant vocabulary containing "an effect", which is the generic-actor
    escape hatch ADR-005d Decision 4 forbids. Forced displacement (push, pull,
    shove) is a one-off relocation over a stated distance, not a continuing
    coupling, and is likewise out.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.MOVEMENT_TRANSPORT

    #: Whose movement relocates the pair.
    carrier: ParticipantRole
    #: Who is relocated by it.
    carried: ParticipantRole
    kind: TransportKind


@dataclass(frozen=True)
class TransformationFact:
    """The subject's form changes, and whether carried gear changes with it.

    Petrified transforms a creature into an object *"along with any nonmagical
    objects you are wearing and carrying"*; True Polymorph states the identical
    structure, and the Monsters A-Z shape-shift traits state its inverse —
    *"Any equipment it is wearing or carrying isn't transformed."* Both
    ``becomes`` members and both inclusion values are instantiated by the
    corpus.

    What the subject becomes in the fiction — Petrified's *"(usually stone)"* —
    is not here: the source hedges it, so it is governing prose.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.TRANSFORMATION

    becomes: TransformedForm
    carried_nonmagical_included: bool


@dataclass(frozen=True)
class QuantityMultiplierFact:
    """A stated quantity multiplied by a factor.

    *"Your weight increases by a factor of ten."* Distinct from
    :class:`ScalingFact`, which states an increase driven by a *basis* such as
    a spell slot level; this states a flat multiplication with no basis, and
    representing it as scaling would invent a basis the source does not state.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.QUANTITY_MULTIPLIER

    quantity: TrackedQuantity
    factor: int


@dataclass(frozen=True)
class ScalingFact:
    """What the source says increases, and with what.

    ``The damage increases by 1d10 for each spell slot level above 4`` is
    ``ScalingFact(HIGHER_LEVEL_SPELL_SLOT, 4, DAMAGE, dice_amount=1d10)``.

    **Declarative only.** This records a stated increase; it is not evaluated,
    and it defines no adjudication parameter. Choosing a slot level at play time
    — the ``chosen_slot_level`` shape — is the recorded Known Unknown owned by
    an ADR-015b amendment, and nothing in this family supplies it.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.SCALING

    basis: ScalingBasis
    #: The level above which the change begins to apply.
    threshold: int
    effect: ScalingEffect
    #: Whether the stated change adds or subtracts. Exhaustion states the only
    #: observed decreases; a negative ``amount`` would hide the
    #: direction in a sign the schema never declared.
    direction: ScalingDirection = ScalingDirection.INCREASE
    dice_amount: DiceExpression | None = None
    amount: int | None = None


@dataclass(frozen=True)
class EquipmentDescriptorFact:
    """An item's stated price and weight.

    ``weight_pounds`` is a :class:`Rational` so ``1/4 lb`` stays exact.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.EQUIPMENT_DESCRIPTOR

    cost: Money | None = None
    weight_pounds: Rational | None = None


@dataclass(frozen=True)
class WeaponPropertyFact:
    """One weapon property a weapon carries.

    ``versatile_damage`` is set exactly for :attr:`WeaponProperty.VERSATILE`,
    and ``thrown_range`` exactly for :attr:`WeaponProperty.THROWN`, because
    those are the two properties the source parameterizes.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.WEAPON_PROPERTY

    weapon_property: WeaponProperty
    versatile_damage: DiceExpression | None = None
    thrown_range_normal_feet: int | None = None
    thrown_range_long_feet: int | None = None
    #: Schema 19, omitted when unset. The ammunition an Ammunition weapon's
    #: row names, and its normal and long range, stated together and only
    #: for :attr:`WeaponProperty.AMMUNITION`.
    ammunition: AmmunitionKind | None = None
    ammunition_range_normal_feet: int | None = None
    ammunition_range_long_feet: int | None = None
    #: Schema 19, omitted when unset. The Lance's *"unless mounted"*, only
    #: for :attr:`WeaponProperty.TWO_HANDED`.
    unless: TwoHandedException | None = None


@dataclass(frozen=True)
class WeaponCategoryFact:
    """The category a weapon's Weapons-table group row prints for it.

    Stated, not derived: proficiency with the category and what it adds to an
    attack are character state and adjudication (CRD Issues 2b and 15c).
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.WEAPON_CATEGORY

    category: WeaponCategory


@dataclass(frozen=True)
class WeaponMasteryFact:
    """The mastery property a weapon's Weapons-table row prints for it.

    *"Each weapon has a mastery property"* -- exactly one per row. Using it
    needs a feature that unlocks it; that permission and the property's effect
    are not stated here (CRD Issue 15c).
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.WEAPON_MASTERY

    mastery: WeaponMastery


# ---------------------------------------------------------------------------
# Schema 19 value objects -- CRD Issue 15c
# ---------------------------------------------------------------------------
#
# Each is a closed, typed object: every field is declared, nothing is a free
# mapping, and a payload's key set must equal the field set exactly. A field
# typed with an accepted fact class (``ConditionEffectFact``,
# ``AdvantageFact``, ``SpeedModificationFact``) nests that accepted shape and
# is built by its accepted builder, so a nested condition or roll modifier is
# never a second spelling of an accepted family.


@dataclass(frozen=True, kw_only=True)
class TurnBoundary:
    """*"until the start of the <creature>'s next turn"*: an edge of a named
    participant's turn."""

    until: RecurrenceBoundary
    turn: TurnWhich
    turn_of: TurnOwner


@dataclass(frozen=True, kw_only=True)
class ElapsedSpan:
    """*"for 1 hour"*, *"for 24 hours or until the <creature> dies"*."""

    amount: int
    unit: TimeUnit
    or_until: SpanEnd | None


@dataclass(frozen=True, kw_only=True)
class EndingEvent:
    """An event that ends an effect early; a waking action names how near the
    creature taking it must be."""

    event: EndingEventKind
    by_creature_within_ft: int | None


@dataclass(frozen=True, kw_only=True)
class FormulaRef:
    """A value printed as a formula another component states, computed for a
    named participant: *"Bonus equals your spell attack modifier"*.
    ``formula_ref`` addresses that component as ``record_key/component_key``."""

    formula_ref: str
    of: FormulaSubject


@dataclass(frozen=True, kw_only=True)
class FormulaAddend:
    """A runtime value a parameterized damage term adds."""

    input: FormulaInput


@dataclass(frozen=True, kw_only=True)
class DamageTypeChoice:
    """A damage type the source leaves to a choice, keyed by a form
    (celestial/fey/fiend) or stated as a choice rule."""

    chosen_for: ChoiceAnchor | None
    chosen_by: Chooser | None
    chosen_from: ChoiceSource | None
    when: ChoiceTime | None
    celestial: DamageType | None
    fey: DamageType | None
    fiend: DamageType | None


@dataclass(frozen=True, kw_only=True)
class DamageTerm:
    """One printed damage term: an average and dice, or a formula's dice,
    constant and runtime addends, of a stated or chosen type."""

    average: int | None
    dice: DiceExpression | None
    constant: int | None
    addends: tuple[FormulaAddend, ...]
    damage_type: DamageType | None
    damage_type_by_choice: DamageTypeChoice | None


@dataclass(frozen=True, kw_only=True)
class SizedDamage:
    """Hit damage printed per size: *"(Medium or smaller) ... (Large) ...
    (Huge)"*."""

    medium_or_smaller: tuple[DamageTerm, ...]
    large: tuple[DamageTerm, ...]
    huge: tuple[DamageTerm, ...]


@dataclass(frozen=True, kw_only=True)
class DamageWhen:
    """The predicate a conditional damage term is stated under."""

    source_bloodied: bool | None
    target_bloodied: bool | None
    attack_roll_had_advantage: bool | None
    target_grappled_by_source: bool | None
    source_moved_straight_toward_target_ft_min: int | None
    target_maximum_size: CreatureSize | None


@dataclass(frozen=True, kw_only=True)
class ConditionalDamage:
    """Damage added to, or replacing ``hit_damage[replaces_hit_damage_index]``
    of, a hit when ``when`` holds."""

    mode: DamageMode
    term: DamageTerm
    when: DamageWhen
    replaces_hit_damage_index: int | None


@dataclass(frozen=True, kw_only=True)
class ForcedMove:
    """A push or pull: exactly ``distance_ft``, or up to
    ``distance_ft_up_to``."""

    direction: ForcedDirection
    distance_ft: int | None
    distance_ft_up_to: int | None


@dataclass(frozen=True, kw_only=True)
class LinkedCondition:
    """A condition lasting while another effect lasts: *"and it has the
    Restrained condition until the grapple ends"*."""

    condition: ConditionEffectFact
    until: LinkEnd


@dataclass(frozen=True, kw_only=True)
class RiderSave:
    """A save a hit forces, with its failure condition and exclusions."""

    save: AbilityScore
    dc: int
    on_failure: ConditionEffectFact
    duration: TurnBoundary | None
    target_excludes: tuple[TargetTag, ...]


@dataclass(frozen=True, kw_only=True)
class Rider:
    """What a hit or a failed save applies besides damage."""

    applies_to: RiderSubject | None
    condition: ConditionEffectFact | None
    speed: SpeedModificationFact | None
    duration: TurnBoundary | None
    escape_dc: int | None
    maximum_size: CreatureSize | None
    conditional_damage: ConditionalDamage | None
    forced_movement: ForcedMove | None
    linked: LinkedCondition | None
    rider_save: RiderSave | None


@dataclass(frozen=True, kw_only=True)
class SaveArea:
    """An area of effect a save is made in."""

    shape: AreaShape
    size_ft: int
    radius: bool
    width_ft: int | None
    height_ft: int | None


@dataclass(frozen=True, kw_only=True)
class TurnTrigger:
    """*"that starts its turn ..."*."""

    turn_of: TurnOwner
    when: RecurrenceBoundary


@dataclass(frozen=True, kw_only=True)
class SaveTargets:
    """Who must make a save: the printed participant predicates."""

    count: int | None
    each: bool | None
    living: bool | None
    maximum_size: CreatureSize | None
    types: tuple[TargetTag, ...]
    has_conditions: tuple[ConditionKind, ...]
    area: SaveArea | None
    origin: AreaOriginAnchor | None
    origin_point_within_ft: int | None
    within_ft: int | None
    in_source_space: bool | None
    related_to_source: tuple[ConditionKind, ...]
    requires_source_sees_target: bool | None
    requires_source_sees_point: bool | None
    requires_target_sees_source: bool | None
    source_environment: SourceEnvironment | None
    swallow_capacity: int | None
    trigger: TurnTrigger | None
    excludes: TargetExclusion | None
    excludes_types: tuple[TargetTag, ...]
    automatic_failure_types: tuple[TargetTag, ...]
    automatic_success_types: tuple[TargetTag, ...]
    willing_or_conditions: tuple[ConditionKind, ...]
    at_hit_points: int | None
    stated_by: TargetsStatedBy | None


@dataclass(frozen=True, kw_only=True)
class EntryOption:
    """A sibling entry a Multiattack names, optionally used to cast one spell
    (``spell`` a ``spells.*`` record key) at a printed level."""

    entry: str
    spell: str | None
    spell_level: int | None


@dataclass(frozen=True, kw_only=True)
class MultiattackPart:
    """One printed part of a Multiattack alternative."""

    count: int | None
    count_formula: CountFormula | None
    attack: str | None
    any_of: tuple[str, ...]
    uses_one_of: tuple[EntryOption, ...]
    optional: bool | None
    if_available: bool | None


@dataclass(frozen=True, kw_only=True)
class MultiattackAlternative:
    """One selectable composition."""

    condition: MultiattackCondition | None
    parts: tuple[MultiattackPart, ...]


@dataclass(frozen=True, kw_only=True)
class MultiattackReplacement:
    """*"It can replace one/any attack with ..."*."""

    replaces: int | None
    replaces_attack: str | None
    replaces_any: bool | None
    with_one_of: tuple[EntryOption, ...]
    if_available: bool | None


@dataclass(frozen=True, kw_only=True)
class CheckSpec:
    """A fixed-DC ability check with its skill."""

    ability: AbilityScore
    skill: Skill
    dc: int


@dataclass(frozen=True, kw_only=True)
class ObserverCondition:
    """*"if the creature hasn't witnessed the cube move or otherwise act"*."""

    checker_has_not_witnessed_subject_move_or_act: bool


@dataclass(frozen=True, kw_only=True)
class ContributorPredicate:
    """When a standing trait's effects apply."""

    stated: ContributorStated | None
    subject_not: ConditionKind | None
    subject_bloodied: bool | None
    ally_not: ConditionKind | None
    ally_within_ft_of_target: int | None
    target_missing_hit_points: bool | None
    attack: RangeClass | None


@dataclass(frozen=True, kw_only=True)
class SaveOverride:
    """Legendary Resistance: on a failed save, choose to succeed instead."""

    chooser: SaveOverrideChooser
    may_choose: SaveOverrideOutcome
    on: SaveOverrideTrigger
    usage: SaveOverrideUsage


@dataclass(frozen=True, kw_only=True)
class SaveDamageOverride:
    """Evasion: the damage a save takes on success and on failure."""

    save: AbilityScore
    on: SaveDamageScope
    success: SaveDamageResult
    failure: SaveDamageResult


@dataclass(frozen=True, kw_only=True)
class IcyTerrain:
    """Ice Walk: ice and snow aren't Difficult Terrain for the subject."""

    difficult_terrain_of: tuple[TerrainKind, ...]
    extra_movement: bool


@dataclass(frozen=True, kw_only=True)
class SpeedPredicate:
    """*"If the swarm has a Climb Speed"*."""

    subject_has_speed: MovementMode


@dataclass(frozen=True, kw_only=True)
class DamagePlusDc:
    """*"DC 5 plus the damage taken"*."""

    base: int
    plus: DcAddend


@dataclass(frozen=True, kw_only=True)
class ZeroHitPointUnless:
    """*"unless the damage is Radiant or from a Critical Hit"*."""

    damage_type: DamageType
    critical_hit: bool


@dataclass(frozen=True, kw_only=True)
class ZeroHitPointOnSuccess:
    """*"the zombie drops to 1 Hit Point instead"* -- instead of 0."""

    set_hit_points: int
    instead_of_zero_hit_points: bool


@dataclass(frozen=True, kw_only=True)
class RelationQualification:
    """*"its vampire master"*: a relation and the qualification the related
    creature must have. Validating either is runtime state."""

    relation: RelationKind
    qualification: RelationQualifier


@dataclass(frozen=True, kw_only=True)
class DamageTypeSelection:
    """*"the one damage type chosen for Draconic Origin"*."""

    vocabulary: tuple[DamageType, ...]
    chosen_by: Chooser
    chosen_for: ChoiceAnchor


@dataclass(frozen=True, kw_only=True)
class LeveledArmorClass:
    """*"AC 10 + 1 per spell level"*."""

    base: int
    per_spell_level: int


@dataclass(frozen=True, kw_only=True)
class PerLevelAbove:
    """*"10 for each spell level above 4"*."""

    amount: int
    level: int


@dataclass(frozen=True, kw_only=True)
class SizeKeyedHitPoints:
    """*"HP 10 (Medium or smaller), 20 (Large), 40 (Huge)"*."""

    medium_or_smaller: int
    large: int
    huge: int


@dataclass(frozen=True, kw_only=True)
class ParameterizedHitPoints:
    """A summon's printed Hit Points formula."""

    base: int | None
    per_spell_level: int | None
    per_spell_level_above: PerLevelAbove | None
    by_size: SizeKeyedHitPoints | None
    half_of: ParameterizedHitPointsBasis | None


@dataclass(frozen=True, kw_only=True)
class ProgressionReference:
    """The accepted ``progression_entry`` facts that give a grant's levels."""

    entitlement_key: str


@dataclass(frozen=True, kw_only=True)
class ComponentReference:
    """An accepted component, by record and component key."""

    record_key: str
    component_key: str


@dataclass(frozen=True, kw_only=True)
class ToolSelector:
    """A tool choice's option set: one tool's variants, one category, or any
    tool."""

    tool_variants_of: ComponentReference | None
    tool_category: ToolCategory | None
    any_tool_entry: bool | None


@dataclass(frozen=True, kw_only=True)
class ToolChoice:
    """*"proficiency with one Musical Instrument of your choice"*."""

    count: int
    options: tuple[ToolSelector, ...]


@dataclass(frozen=True, kw_only=True)
class SubclassEligibility:
    """The subclass and class level a subclass feature's grant requires."""

    class_key: str
    subclass_key: str
    minimum_class_level: int


@dataclass(frozen=True, kw_only=True)
class QualifiedWeaponCategory:
    """*"Martial weapons that have the Finesse or Light property"*."""

    category: WeaponCategory
    with_any_property: tuple[WeaponProperty, ...]


@dataclass(frozen=True, kw_only=True)
class WeaponCategories:
    """Weapon proficiency by category."""

    categories: tuple[WeaponCategory, ...]


@dataclass(frozen=True, kw_only=True)
class ArmorTraining:
    """Armor training by category, and Shields."""

    armor: tuple[ArmorCategory, ...]
    shields: bool


@dataclass(frozen=True, kw_only=True)
class AbilityMinimum:
    """*"Strength or Dexterity 13+"*."""

    any_of: tuple[AbilityScore, ...]
    score: int


@dataclass(frozen=True, kw_only=True)
class LevelCount:
    """One row of a Features-table count column."""

    level: int
    count: int


@dataclass(frozen=True, kw_only=True)
class RestSwap:
    """*"Whenever you finish a Long Rest, you can change ..."*."""

    after: RestKind
    change: SwapScope


@dataclass(frozen=True, kw_only=True)
class DeathSaveTiming:
    """*"Whenever you start your turn with 0 Hit Points"*."""

    at_hit_points: int
    turn_of: TurnOwner
    when: RecurrenceBoundary


@dataclass(frozen=True, kw_only=True)
class StableRecovery:
    """*"A Stable creature that isn't healed regains 1 Hit Point after 1d4
    hours"*."""

    dice: DiceExpression
    regain_hit_points: int
    unit: TimeUnit
    unless: RecoveryUnless


@dataclass(frozen=True, kw_only=True)
class FreeHandRule:
    """*"you need a free hand to load a one-handed weapon"*."""

    when: FreeHandWhen


@dataclass(frozen=True, kw_only=True)
class AmmunitionRecovery:
    """*"recover half the ammunition (round down) ... after a fight by taking
    a minute"*."""

    after: RecoveryAfter
    minutes: int
    fraction: Rational
    rounding: RoundingRule
    remainder: RecoveryRemainder


@dataclass(frozen=True, kw_only=True)
class MasteryDc:
    """Topple's *"DC 8 plus the ability modifier ... and your Proficiency
    Bonus"*."""

    base: int
    plus: tuple[FormulaTerm, ...]


@dataclass(frozen=True, kw_only=True)
class NextRoll:
    """Whose next attack roll, and against whom."""

    actor: NextRollActor
    context: RollContext
    against: NextRollActor | None


@dataclass(frozen=True, kw_only=True)
class RepeatOnce:
    """*"until the end of its next turn, at which point it repeats the save"*."""

    at: RepeatSaveAt
    turn_of: TurnOwner
    once: bool


@dataclass(frozen=True, kw_only=True)
class RepeatCondition:
    """*"if it is still Restrained"*."""

    has_condition: ConditionKind


@dataclass(frozen=True, kw_only=True)
class ReflectionPredicate:
    """*"If the basilisk sees its reflection in the Cone"*."""

    source_sees_own_reflection_in: AreaShape


@dataclass(frozen=True, kw_only=True)
class AbilityBasedD20Tests:
    """*"Disadvantage on Strength-based D20 Tests"*: every D20 Test made with
    one ability. The accepted roll shape names an ability only for an ability
    check or a saving throw, so the D20 Test umbrella keyed by an ability is
    its own closed value rather than a loosened accepted rule."""

    state: AdvantageState
    ability: AbilityScore


@dataclass(frozen=True, kw_only=True)
class GrappleAppendages:
    """*"from one of two claws"*, *"from both talons"*, *"from all four
    tentacles"*; ``of`` is the printed number, when printed."""

    use: AppendageUse
    of: int | None
    appendage: Appendage


# ---------------------------------------------------------------------------
# Schema 19 families -- creature entries (C5-B)
# ---------------------------------------------------------------------------
#
# Each fact names the stat-block entry it states by its printed name (any
# usage parenthetical removed) and section, which is unique within its
# component; the entry's complete text stays governed prose on the component.


@dataclass(frozen=True, kw_only=True)
class CreatureAttackFact:
    """One printed creature attack: *"Melee Attack Roll: +4, reach 5 ft.
    Hit: 6 (1d8 + 2) Piercing damage ..."*."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CREATURE_ATTACK

    entry: str
    section: EntrySection
    kind: CreatureAttackRange
    attack_bonus: int | None
    attack_bonus_formula: FormulaRef | None
    automatic_hit: bool | None
    reach_ft: int | None
    normal_range_ft: int | None
    long_range_ft: int | None
    advantage_when: AttackAdvantageWhen | None
    hit_damage: tuple[DamageTerm, ...]
    hit_damage_by_size: SizedDamage | None
    size_input: SizeInput | None
    hit_effect: Rider | None


@dataclass(frozen=True, kw_only=True)
class CreatureSaveEffectFact:
    """One printed creature save effect: *"Dexterity Saving Throw: DC 13,
    each creature in a 15-foot Cone. Failure: ... Success: Half damage."*"""

    FAMILY: ClassVar[FactFamily] = FactFamily.CREATURE_SAVE_EFFECT

    entry: str
    section: EntrySection
    save: AbilityScore
    dc: int | None
    dc_formula: FormulaRef | None
    targets: SaveTargets
    failure_damage: tuple[DamageTerm, ...]
    failure_effect: Rider | None
    success: SaveSuccess | None
    reuse_limit: ReuseLimitKind | None


@dataclass(frozen=True, kw_only=True)
class CreatureMultiattackFact:
    """A creature's Multiattack: its selectable alternatives and
    replacements."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CREATURE_MULTIATTACK

    entry: str
    section: EntrySection
    alternatives: tuple[MultiattackAlternative, ...]
    replacements: tuple[MultiattackReplacement, ...]


@dataclass(frozen=True, kw_only=True)
class CreatureEntryUsageFact:
    """An entry's printed usage: Recharge, X/Day, Legendary Action Uses, a
    form restriction or a required entry."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CREATURE_ENTRY_USAGE

    entry: str
    section: EntrySection
    kind: UsageKind
    uses: int | None
    in_lair: int | None
    minimum_d6: int | None
    forms: tuple[CreatureForm, ...]
    recharge_after_long_rest: bool | None
    requires_entry: str | None


@dataclass(frozen=True, kw_only=True)
class CreatureEntryReferenceFact:
    """An entry that uses another entry of the same stat block by name."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CREATURE_ENTRY_REFERENCE

    entry: str
    section: EntrySection
    references: str


@dataclass(frozen=True, kw_only=True)
class CreatureObserverCheckFact:
    """A check another creature makes about this one (Mimicry, Transparent)."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CREATURE_OBSERVER_CHECK

    entry: str
    section: EntrySection
    check: CheckSpec
    made_by: ObserverKind
    purpose: ObserverPurpose
    only_if: ObserverCondition | None


@dataclass(frozen=True, kw_only=True)
class CreatureConditionGrantFact:
    """A trait that gives its subject standing conditions."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CREATURE_CONDITION_GRANT

    entry: str
    section: EntrySection
    subject: EntrySubject
    conditions: tuple[ConditionKind, ...]


@dataclass(frozen=True, kw_only=True)
class CreatureSaveOverrideFact:
    """Legendary Resistance."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CREATURE_SAVE_OVERRIDE

    entry: str
    section: EntrySection
    subject: EntrySubject
    save_override: SaveOverride


@dataclass(frozen=True, kw_only=True)
class CreatureSaveDamageOverrideFact:
    """Evasion."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CREATURE_SAVE_DAMAGE_OVERRIDE

    entry: str
    section: EntrySection
    subject: EntrySubject
    applies_when: ContributorPredicate | None
    save_damage_override: SaveDamageOverride


@dataclass(frozen=True, kw_only=True)
class CreatureRollModifierFact:
    """A standing trait's Advantage or Disadvantage, with its predicate and,
    for a check about the subject, the skill and purpose it is limited to."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CREATURE_ROLL_MODIFIER

    entry: str
    section: EntrySection
    subject: EntrySubject
    applies_when: ContributorPredicate | None
    effects: tuple[AdvantageFact, ...]
    skill: Skill | None
    purpose: ContributorPurpose | None


@dataclass(frozen=True, kw_only=True)
class CreatureHitPointRegainProhibitionFact:
    """Swarm: *"can't regain Hit Points or gain Temporary Hit Points"* --
    unconditional in the source."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CREATURE_HIT_POINT_REGAIN_PROHIBITION

    entry: str
    section: EntrySection
    subject: EntrySubject
    hit_points: bool
    temporary_hit_points: bool | None


@dataclass(frozen=True, kw_only=True)
class CheckRequirementRemovalFact:
    """Spider Climb / Ice Walk: no ability check to climb the named surfaces
    (``check`` addresses the requirement's component)."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CHECK_REQUIREMENT_REMOVAL

    entry: str
    section: EntrySection
    subject: EntrySubject
    check: str
    surfaces: SurfaceKind
    also: IcyTerrain | None
    applies_when: SpeedPredicate | None


@dataclass(frozen=True, kw_only=True)
class ZeroHitPointSaveFact:
    """Undead Fortitude: a damage-triggered save that substitutes 1 Hit
    Point."""

    FAMILY: ClassVar[FactFamily] = FactFamily.ZERO_HIT_POINT_SAVE

    entry: str
    section: EntrySection
    subject: EntrySubject
    trigger: ZeroHitPointTrigger
    save: AbilityScore
    dc: DamagePlusDc
    unless: ZeroHitPointUnless
    on_success: ZeroHitPointOnSuccess


@dataclass(frozen=True, kw_only=True)
class CreatureSizeFact:
    """The sizes a stat block's size line prints (*"Medium or Small"*)."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CREATURE_SIZE

    sizes: tuple[CreatureSize, ...]


@dataclass(frozen=True, kw_only=True)
class CreatureConditionalDefenseFact:
    """A qualified entry in a defensive list: *"Charmed (except from its
    vampire master)"*, *"Piercing from a weapon wielded by a creature under
    Bless"*, *"the damage type chosen for Draconic Origin"*."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CREATURE_CONDITIONAL_DEFENSE

    kind: ConditionalDefenseKind
    condition: ConditionKind | None
    damage_type: DamageType | None
    while_active_effect: str | None
    unless_source_is: RelationQualification | None
    attack: DefenseAttack | None
    attacker_active_effect: str | None
    selection: DamageTypeSelection | None


@dataclass(frozen=True, kw_only=True)
class CreatureDefenseParameterizedFact:
    """A summon's AC and Hit Points, fixed or by printed formula."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CREATURE_DEFENSE_PARAMETERIZED

    armor_class: int | None
    armor_class_formula: LeveledArmorClass | None
    hit_points: ParameterizedHitPoints


# Clause pieces -------------------------------------------------------------


@dataclass(frozen=True, kw_only=True)
class _ClauseLocus:
    """Where a clause piece sits, and its explicit source-local links.

    ``piece`` is the piece's index in its clause; ``under_predicates`` are the
    indices of the leading predicates that scope it. ``effect_id`` names an
    effect this piece creates (``E1``...), entry-local; ``bound_effect``,
    ``lasts_while_effect``, ``ends_effects`` and ``duration_of_effects`` name
    such effects of the same entry. None is a runtime identifier.
    """

    entry: str
    section: EntrySection
    part: ClausePart
    piece: int
    branch: ClauseBranch
    effect_id: str | None
    bound_effect: str | None
    lasts_while_effect: str | None
    ends_effects: tuple[str, ...]
    duration_of_effects: tuple[str, ...]
    under_predicates: tuple[int, ...]


@dataclass(frozen=True, kw_only=True)
class ClauseBranchFact(_ClauseLocus):
    """A printed branch label (*"_Second Failure:_"*)."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CLAUSE_BRANCH


@dataclass(frozen=True, kw_only=True)
class ClausePredicateFact(_ClauseLocus):
    """A leading predicate scoping the rest of its sentence."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CLAUSE_PREDICATE

    target_maximum_size: CreatureSize | None
    source_moved_straight_toward_target_ft_min: int | None
    attack_roll_had_advantage: bool | None
    target_is_creature: bool | None
    target_type: TargetTag | None
    target_reduced_to_0_hit_points_by_this: bool | None
    target_hit_points_at_most: int | None
    otherwise: bool | None
    while_condition: ConditionKind | None
    while_state: PredicateWhile | None
    refers_to: PredicateRefersTo | None
    duration: TurnBoundary | None
    at: RepeatSaveAt | None


@dataclass(frozen=True, kw_only=True)
class ClauseGrappleFact(_ClauseLocus):
    """*"it has the Grappled condition (escape DC 14) from one of two
    claws"*."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CLAUSE_GRAPPLE

    condition: ConditionKind
    escape_dc: int
    appendages: GrappleAppendages | None
    instead_of_damage: bool | None


@dataclass(frozen=True, kw_only=True)
class ClauseConditionFact(_ClauseLocus):
    """Conditions a piece applies, without a duration of its own."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CLAUSE_CONDITION

    effects: tuple[ConditionEffectFact, ...]
    replaces_condition: ConditionKind | None


@dataclass(frozen=True, kw_only=True)
class ClauseTimedConditionFact(_ClauseLocus):
    """Conditions with a turn-edge or elapsed duration and ending events."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CLAUSE_TIMED_CONDITION

    effects: tuple[ConditionEffectFact, ...]
    duration_turn: TurnBoundary | None
    duration_span: ElapsedSpan | None
    ends_early_when: tuple[EndingEvent, ...]
    replaces_condition: ConditionKind | None


@dataclass(frozen=True, kw_only=True)
class ClauseLinkedConditionFact(_ClauseLocus):
    """Conditions lasting while a named effect lasts."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CLAUSE_LINKED_CONDITION

    effects: tuple[ConditionEffectFact, ...]
    while_state: PredicateWhile


@dataclass(frozen=True, kw_only=True)
class ClauseConditionUntilRepeatFact(_ClauseLocus):
    """*"until the end of its next turn, at which point it repeats the
    save"*."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CLAUSE_CONDITION_UNTIL_REPEAT

    effects: tuple[ConditionEffectFact, ...]
    duration: TurnBoundary
    repeat_save: RepeatOnce


@dataclass(frozen=True, kw_only=True)
class ClauseConditionEndsFact(_ClauseLocus):
    """*"The Poisoned condition ends."*"""

    FAMILY: ClassVar[FactFamily] = FactFamily.CLAUSE_CONDITION_ENDS

    condition: ConditionKind


@dataclass(frozen=True, kw_only=True)
class ClauseConditionEndsEarlyFact(_ClauseLocus):
    """*"which ends early if the target takes any damage"*."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CLAUSE_CONDITION_ENDS_EARLY

    ends_early_when: tuple[EndingEvent, ...]


@dataclass(frozen=True, kw_only=True)
class ClauseEffectEndsFact(_ClauseLocus):
    """*"This effect ends for the target if ..."*."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CLAUSE_EFFECT_ENDS

    ends_early_when: tuple[EndingEvent, ...]


@dataclass(frozen=True, kw_only=True)
class ClauseEffectLastsFact(_ClauseLocus):
    """*"This effect lasts until the end of its next turn."*"""

    FAMILY: ClassVar[FactFamily] = FactFamily.CLAUSE_EFFECT_LASTS

    duration: TurnBoundary
    scope: EffectLastsScope


@dataclass(frozen=True, kw_only=True)
class ClauseRepeatSaveFact(_ClauseLocus):
    """A repeated save and what its success ends."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CLAUSE_REPEAT_SAVE

    at: RepeatSaveAt | None
    turn_of: TurnOwner | None
    ends_on: SaveEndsOn | None
    only_if: RepeatCondition | None


@dataclass(frozen=True, kw_only=True)
class ClauseRepeatSaveLimitFact(_ClauseLocus):
    """*"After 1 minute, it succeeds automatically."*"""

    FAMILY: ClassVar[FactFamily] = FactFamily.CLAUSE_REPEAT_SAVE_LIMIT

    automatic_success_after_minutes: int


@dataclass(frozen=True, kw_only=True)
class ClauseTemporaryImmunityFact(_ClauseLocus):
    """*"The target is immune to this <creature>'s <entry> for 24 hours."*"""

    FAMILY: ClassVar[FactFamily] = FactFamily.CLAUSE_TEMPORARY_IMMUNITY

    to: ImmunityScope
    immune_to_entry: str
    hours: int


@dataclass(frozen=True, kw_only=True)
class ClauseNestedSaveFact(_ClauseLocus):
    """*"_Constitution Saving Throw:_ DC 12."* inside a rider."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CLAUSE_NESTED_SAVE

    ability: AbilityScore
    dc: int


@dataclass(frozen=True, kw_only=True)
class ClauseNestedSaveTriggerFact(_ClauseLocus):
    """*"it is subjected to the following effect"*."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CLAUSE_NESTED_SAVE_TRIGGER


@dataclass(frozen=True, kw_only=True)
class ClauseTimedSpeedChangeFact(_ClauseLocus):
    """*"its Speed decreases by 10 feet until the end of its next turn"*."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CLAUSE_TIMED_SPEED_CHANGE

    change: TimedSpeedChange
    feet: int | None
    duration: TurnBoundary | None


@dataclass(frozen=True, kw_only=True)
class ClauseTimedAcModifierFact(_ClauseLocus):
    """*"takes a -2 penalty to AC until the end of its next turn"*."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CLAUSE_TIMED_AC_MODIFIER

    modifier: int
    duration: TurnBoundary


@dataclass(frozen=True, kw_only=True)
class ClauseNextRollModifierFact(_ClauseLocus):
    """Advantage or Disadvantage on one next attack roll, until it expires."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CLAUSE_NEXT_ROLL_MODIFIER

    roll: NextRoll
    state: AdvantageState
    uses: int
    expires: TurnBoundary


@dataclass(frozen=True, kw_only=True)
class ClauseD20TestPenaltyDieFact(_ClauseLocus):
    """*"rolls 1d6 whenever it makes an ability check or attack roll"*."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CLAUSE_D20_TEST_PENALTY_DIE

    contexts: tuple[RollContext, ...]
    count: int
    die: DieSize


@dataclass(frozen=True, kw_only=True)
class ClausePenaltyDieApplicationFact(_ClauseLocus):
    """*"and subtracts the number rolled from the D20 Test"*."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CLAUSE_PENALTY_DIE_APPLICATION

    subtracts_from: PenaltyTarget


@dataclass(frozen=True, kw_only=True)
class ClauseRollModifierFact(_ClauseLocus):
    """Advantage or Disadvantage a clause imposes on its subject's rolls
    (``ability_disadvantage``, ``roll_disadvantage`` and
    ``escape_disadvantage`` pieces)."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CLAUSE_ROLL_MODIFIER

    subject: RiderSubject
    effects: tuple[AdvantageFact, ...]
    ability_based: AbilityBasedD20Tests | None
    purpose: EscapePurpose | None


@dataclass(frozen=True, kw_only=True)
class ClauseDamageRollPenaltyFact(_ClauseLocus):
    """*"subtracts 3 (1d6) from its damage rolls"*."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CLAUSE_DAMAGE_ROLL_PENALTY

    average: int
    dice: DiceExpression


@dataclass(frozen=True, kw_only=True)
class ClauseDamageBranchFact(_ClauseLocus):
    """Damage a branch deals (*"Otherwise, the target takes ..."*)."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CLAUSE_DAMAGE_BRANCH

    terms: tuple[DamageTerm, ...]


@dataclass(frozen=True, kw_only=True)
class ClauseChoiceTypedDamageFact(_ClauseLocus):
    """Damage of a chosen type."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CLAUSE_CHOICE_TYPED_DAMAGE

    average: int | None
    dice: DiceExpression
    damage_type: DamageTypeChoice


@dataclass(frozen=True, kw_only=True)
class ClauseConditionalDamageFact(_ClauseLocus):
    """Replacement damage under a predicate, beside unconditional terms that
    joined the attack's ``hit_damage``."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CLAUSE_CONDITIONAL_DAMAGE

    mode: DamageMode
    term: DamageTerm
    when: DamageWhen
    replaces_hit_damage_index: int | None
    unconditional_hit_damage_indices: tuple[int, ...]


@dataclass(frozen=True, kw_only=True)
class ClausePeriodicDamageFact(_ClauseLocus):
    """*"takes 7 (2d6) Thunder damage at the start of each of the stalker's
    turns"*."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CLAUSE_PERIODIC_DAMAGE

    at: RecurrenceBoundary
    term: DamageTerm
    turn_of: TurnOwner


@dataclass(frozen=True, kw_only=True)
class ClausePeriodicHitPointLossFact(_ClauseLocus):
    """*"loses 5 (1d10) Hit Points at the start of each of its turns"*."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CLAUSE_PERIODIC_HIT_POINT_LOSS

    at: RecurrenceBoundary
    average: int
    dice: DiceExpression
    turn_of: TurnOwner


@dataclass(frozen=True, kw_only=True)
class ClauseHitPointRegainProhibitionFact(_ClauseLocus):
    """*"the target can't regain Hit Points"*."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CLAUSE_HIT_POINT_REGAIN_PROHIBITION

    hit_points: bool


@dataclass(frozen=True, kw_only=True)
class ClauseHitPointsSetFact(_ClauseLocus):
    """*"it drops to 0 Hit Points"*."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CLAUSE_HIT_POINTS_SET

    to: int


@dataclass(frozen=True, kw_only=True)
class ClauseZeroHitPointOutcomeFact(_ClauseLocus):
    """*"the target becomes Stable"*, *"dies if reduced to 0 Hit Points by
    this attack"*."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CLAUSE_ZERO_HIT_POINT_OUTCOME

    becomes: ClauseZeroHitPointResult
    when: ClauseZeroHitPointCause | None


@dataclass(frozen=True, kw_only=True)
class ClauseNamedEffectFact(_ClauseLocus):
    """*"the target is cursed for 1 hour"*."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CLAUSE_NAMED_EFFECT

    name: NamedEffect
    duration: ElapsedSpan | None


@dataclass(frozen=True, kw_only=True)
class ClauseForcedMovementFact(_ClauseLocus):
    """A push or pull a clause states."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CLAUSE_FORCED_MOVEMENT

    direction: ForcedDirection
    distance_ft: int | None
    distance_ft_up_to: int | None


@dataclass(frozen=True, kw_only=True)
class ClauseFollowUpAttackFact(_ClauseLocus):
    """*"the allosaurus can make one Bite attack against it"*."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CLAUSE_FOLLOW_UP_ATTACK

    attack: str
    count: int
    optional: bool


@dataclass(frozen=True, kw_only=True)
class ClauseTargetingRestrictionFact(_ClauseLocus):
    """*"can't be targeted by the crocodile's Tail"*."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CLAUSE_TARGETING_RESTRICTION

    source_attack: str
    excludes: TargetingExclusion


@dataclass(frozen=True, kw_only=True)
class ClauseDamageQualificationFact(_ClauseLocus):
    """*"Being underwater doesn't grant Resistance to this Fire damage."*"""

    FAMILY: ClassVar[FactFamily] = FactFamily.CLAUSE_DAMAGE_QUALIFICATION

    underwater_fire_resistance_applies: bool


@dataclass(frozen=True, kw_only=True)
class ClauseReturningWeaponFact(_ClauseLocus):
    """*"The spear magically returns to the <creature>'s hand"*."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CLAUSE_RETURNING_WEAPON

    weapon: ReturningWeaponKind
    or_hovers_within_ft: int | None


@dataclass(frozen=True, kw_only=True)
class ClauseSaveSuccessFact(_ClauseLocus):
    """*"Half damage"* inside a framed save's success branch."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CLAUSE_SAVE_SUCCESS

    half_damage: bool


@dataclass(frozen=True, kw_only=True)
class ClauseSaveTimingFact(_ClauseLocus):
    """*"at the end of the aboleth's turn"*."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CLAUSE_SAVE_TIMING

    at: RecurrenceBoundary
    turn: TurnWhich
    turn_of: TurnOwner


@dataclass(frozen=True, kw_only=True)
class ClauseSelfSavePredicateFact(_ClauseLocus):
    """*"If the basilisk sees its reflection in the Cone, the basilisk must
    make this save."*"""

    FAMILY: ClassVar[FactFamily] = FactFamily.CLAUSE_SELF_SAVE_PREDICATE

    when: ReflectionPredicate


@dataclass(frozen=True, kw_only=True)
class ClauseSourceMovementFact(_ClauseLocus):
    """*"The kraken then moves up to its Speed."*"""

    FAMILY: ClassVar[FactFamily] = FactFamily.CLAUSE_SOURCE_MOVEMENT

    up_to: SourceMovementLimit


@dataclass(frozen=True, kw_only=True)
class ClauseTriggerFact(_ClauseLocus):
    """*"The mephit explodes when it dies."*"""

    FAMILY: ClassVar[FactFamily] = FactFamily.CLAUSE_TRIGGER

    on: TriggerOn


@dataclass(frozen=True, kw_only=True)
class ClauseRescueCheckFact(_ClauseLocus):
    """*"As an action, a creature within 5 feet ... can pull a creature out of
    it by succeeding on a DC 14 Strength (Athletics) check."*"""

    FAMILY: ClassVar[FactFamily] = FactFamily.CLAUSE_RESCUE_CHECK

    actor_within_ft: int
    uses: RescueCost
    check: CheckSpec
    ends: RescueEnds


@dataclass(frozen=True, kw_only=True)
class ClauseAreaOriginPointFact(_ClauseLocus):
    """*"at a point it can see within 90 feet"* / *"centered on that
    point"*."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CLAUSE_AREA_ORIGIN_POINT

    within_ft: int | None
    requires_source_sees_point: bool | None
    centered_on: AreaCenter | None


@dataclass(frozen=True, kw_only=True)
class ClauseAuraFact(_ClauseLocus):
    """*"emanates an aura in a 20-foot Emanation while it doesn't have the
    Incapacitated condition"* / *"in the aura"*."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CLAUSE_AURA

    emanation_ft: int | None
    suspended_while_source_has: ConditionKind | None
    targets_within: AuraTargets | None


# ---------------------------------------------------------------------------
# Schema 19 families -- rules, weapons, tools and conventions (C5-A, C5-C)
# ---------------------------------------------------------------------------


@dataclass(frozen=True, kw_only=True)
class WeaponRangeClassFact:
    """A weapon's printed Melee or Ranged group."""

    FAMILY: ClassVar[FactFamily] = FactFamily.WEAPON_RANGE_CLASS

    range_class: RangeClass


@dataclass(frozen=True, kw_only=True)
class AttackRollAbilityFact:
    """*"Strength for a melee attack, Dexterity for a ranged attack"*."""

    FAMILY: ClassVar[FactFamily] = FactFamily.ATTACK_ROLL_ABILITY

    ability: AbilityScore
    range_class: RangeClass


@dataclass(frozen=True, kw_only=True)
class NaturalRollOutcomeFact:
    """A natural 1 or 20 on an attack roll."""

    FAMILY: ClassVar[FactFamily] = FactFamily.NATURAL_ROLL_OUTCOME

    context: RollContext
    face: int
    outcome: NaturalOutcome
    critical_hit: bool


@dataclass(frozen=True, kw_only=True)
class InitiativeRollFact:
    """*"Initiative ... a Dexterity check"*."""

    FAMILY: ClassVar[FactFamily] = FactFamily.INITIATIVE_ROLL

    ability: AbilityScore
    context: RollContext


@dataclass(frozen=True, kw_only=True)
class DamageRollRuleFact:
    """How a damage roll adds the attack's ability modifier, and its floor."""

    FAMILY: ClassVar[FactFamily] = FactFamily.DAMAGE_ROLL_RULE

    adds_attack_ability_modifier: bool
    fixed_amount_adds_modifier: bool
    minimum_damage: int


@dataclass(frozen=True, kw_only=True)
class CriticalDamageFact:
    """*"Roll all of the attack's damage dice twice ... add any relevant
    modifiers as normal"*."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CRITICAL_DAMAGE

    applies_to: CriticalDamageScope
    damage_dice_multiplier: int
    modifiers: ModifierApplication


@dataclass(frozen=True, kw_only=True)
class TemporaryHitPointAbsorptionFact:
    """Temporary Hit Points are lost first; leftover damage carries over."""

    FAMILY: ClassVar[FactFamily] = FactFamily.TEMPORARY_HIT_POINT_ABSORPTION

    absorbed_first: bool
    overflow_to_hit_points: bool


@dataclass(frozen=True, kw_only=True)
class HitPointBoundFact:
    """*"Hit Points can't go below 0"* -- a bound on current Hit Points."""

    FAMILY: ClassVar[FactFamily] = FactFamily.HIT_POINT_BOUND

    minimum_current: int


@dataclass(frozen=True, kw_only=True)
class ZeroHitPointOutcomeFact:
    """A zero-HP rule: who, what happens, and the GameMaster's exception."""

    FAMILY: ClassVar[FactFamily] = FactFamily.ZERO_HIT_POINT_OUTCOME

    subject: ZeroHitPointSubject
    outcome: ZeroHitPointResult
    gamemaster_exception: GamemasterException | None
    exception_scope: ExceptionScope | None
    trigger: ZeroHitPointRuleTrigger | None
    until: LifecycleEvent | None


@dataclass(frozen=True, kw_only=True)
class MassiveDamageFact:
    """Instant death when remaining damage equals or exceeds the maximum."""

    FAMILY: ClassVar[FactFamily] = FactFamily.MASSIVE_DAMAGE

    subject: ZeroHitPointSubject
    dies_when_remainder_at_least: DeathThreshold


@dataclass(frozen=True, kw_only=True)
class DeathSavingThrowFact:
    """The Death Saving Throw: its die, thresholds, resets and timing."""

    FAMILY: ClassVar[FactFamily] = FactFamily.DEATH_SAVING_THROW

    ability: AbilityScore | None
    die: DieSize
    failures_to_die: int
    success_minimum: int
    successes_to_stable: int
    reset_on: tuple[LifecycleEvent, ...]
    timing: DeathSaveTiming


@dataclass(frozen=True, kw_only=True)
class DeathSaveNaturalRollFact:
    """A natural 1 (two failures) or 20 (regain 1 Hit Point)."""

    FAMILY: ClassVar[FactFamily] = FactFamily.DEATH_SAVE_NATURAL_ROLL

    face: int
    failures: int | None
    regain_hit_points: int | None


@dataclass(frozen=True, kw_only=True)
class DamageAtZeroHitPointsFact:
    """Damage at 0 Hit Points: failures, critical failures, death threshold."""

    FAMILY: ClassVar[FactFamily] = FactFamily.DAMAGE_AT_ZERO_HIT_POINTS

    failures: int
    critical_hit_failures: int
    dies_when_damage_at_least: DeathThreshold


@dataclass(frozen=True, kw_only=True)
class StabilizationFact:
    """Stabilizing with the Help action."""

    FAMILY: ClassVar[FactFamily] = FactFamily.STABILIZATION

    action: StabilizeAction
    on_success: StabilizeOutcome
    target_at_hit_points: int


@dataclass(frozen=True, kw_only=True)
class StableStateFact:
    """What being Stable means, and its prescribed recovery."""

    FAMILY: ClassVar[FactFamily] = FactFamily.STABLE_STATE

    makes_death_saves: bool
    remains_unconscious: bool
    damage_ends_stable: bool
    recovery: StableRecovery


@dataclass(frozen=True, kw_only=True)
class KnockoutAlternativeFact:
    """Knocking a creature out instead of reducing it to 0 Hit Points."""

    FAMILY: ClassVar[FactFamily] = FactFamily.KNOCKOUT_ALTERNATIVE

    attack: RangeClass
    trigger: KnockoutTrigger
    optional: bool
    set_hit_points: int
    condition: ConditionKind
    starts: RestKind
    ends_after: RestKind
    ends_early_on: tuple[LifecycleEvent, ...]


@dataclass(frozen=True, kw_only=True)
class RestDurationFact:
    """How long a rest lasts."""

    FAMILY: ClassVar[FactFamily] = FactFamily.REST_DURATION

    rest: RestKind
    hours: int


@dataclass(frozen=True, kw_only=True)
class AttackAbilityOptionFact:
    """Finesse: Strength or Dexterity, the same for damage."""

    FAMILY: ClassVar[FactFamily] = FactFamily.ATTACK_ABILITY_OPTION

    abilities: tuple[AbilityScore, ...]
    same_for_damage: bool


@dataclass(frozen=True, kw_only=True)
class AbilityScoreRequirementFact:
    """Heavy: a minimum score, and what being below it imposes."""

    FAMILY: ClassVar[FactFamily] = FactFamily.ABILITY_SCORE_REQUIREMENT

    ability: AbilityScore
    minimum: int
    range_class: RangeClass
    unmet: UnmetEffect


@dataclass(frozen=True, kw_only=True)
class LightExtraAttackFact:
    """Light: the extra attack with a different Light weapon."""

    FAMILY: ClassVar[FactFamily] = FactFamily.LIGHT_EXTRA_ATTACK

    trigger: LightTrigger
    first_attack: LightFirstAttack
    requires: LightRequirement
    cost: ActionCost
    when: LightTiming
    ability_modifier_damage: ModifierDamage
    limit: UseFrequency
    optional: bool


@dataclass(frozen=True, kw_only=True)
class AmmunitionPerActivationFact:
    """Loading: one piece per action, Bonus Action or Reaction."""

    FAMILY: ClassVar[FactFamily] = FactFamily.AMMUNITION_PER_ACTIVATION

    maximum: int
    per: tuple[ActionCost, ...]


@dataclass(frozen=True, kw_only=True)
class RangeBandRuleFact:
    """Range: Disadvantage beyond normal, no attack beyond long."""

    FAMILY: ClassVar[FactFamily] = FactFamily.RANGE_BAND_RULE

    beyond_normal: RangeOutcome
    beyond_long: RangeOutcome


@dataclass(frozen=True, kw_only=True)
class ReachExtensionFact:
    """Reach: 5 more feet for attacks with it and Opportunity Attacks."""

    FAMILY: ClassVar[FactFamily] = FactFamily.REACH_EXTENSION

    feet: int
    applies_to: tuple[ReachScope, ...]


@dataclass(frozen=True, kw_only=True)
class ThrownAttackFact:
    """Thrown: a ranged attack, drawn as part of it, with the melee ability."""

    FAMILY: ClassVar[FactFamily] = FactFamily.THROWN_ATTACK

    attack: RangeClass
    draw_as_part_of_attack: bool
    melee_weapon_ability: ThrownAbility


@dataclass(frozen=True, kw_only=True)
class HandsRequiredFact:
    """Two-Handed: two hands when attacking."""

    FAMILY: ClassVar[FactFamily] = FactFamily.HANDS_REQUIRED

    hands: int
    when: HandsWhen


@dataclass(frozen=True, kw_only=True)
class VersatileDamageFact:
    """Versatile: the two-handed melee damage."""

    FAMILY: ClassVar[FactFamily] = FactFamily.VERSATILE_DAMAGE

    attack: RangeClass
    hands: int


@dataclass(frozen=True, kw_only=True)
class AmmunitionExpenditureFact:
    """Ammunition: one piece per attack, drawing, loading and recovery."""

    FAMILY: ClassVar[FactFamily] = FactFamily.AMMUNITION_EXPENDITURE

    per_attack: int
    requires: AmmunitionRequirement
    drawing_is_part_of_the_attack: bool
    loading_requires_free_hand: FreeHandRule
    recovery: AmmunitionRecovery


@dataclass(frozen=True, kw_only=True)
class MasteryEffectFact:
    """One mastery property's effect, as its Mastery Properties entry prints
    it. Only the fields its property states are set."""

    FAMILY: ClassVar[FactFamily] = FactFamily.MASTERY_EFFECT

    mastery: WeaponMastery
    trigger: MasteryTrigger
    optional: bool
    applies_to: MasteryAppliesTo | None
    against: MasteryAgainst | None
    cost: MasteryCost | None
    damage: MasteryDamage | None
    damage_type: MasteryDamageType | None
    increase: MasteryIncrease | None
    ability_modifier_damage: ModifierDamage | None
    limit: UseFrequency | None
    second_target_within_ft: int | None
    second_target_within_reach: bool | None
    direction: ForcedDirection | None
    distance_ft_up_to: int | None
    maximum_size: CreatureSize | None
    speed_reduction_ft: int | None
    maximum_reduction_ft: int | None
    duration: TurnBoundary | None
    effect: AdvantageFact | None
    save: AbilityScore | None
    dc: MasteryDc | None
    on_failure: tuple[ConditionEffectFact, ...]


@dataclass(frozen=True, kw_only=True)
class ToolEntryFact:
    """A tool's printed ability and Tools-section group."""

    FAMILY: ClassVar[FactFamily] = FactFamily.TOOL_ENTRY

    ability: AbilityScore
    category: ToolCategory


@dataclass(frozen=True, kw_only=True)
class ToolVariantsFact:
    """Gaming Set / Musical Instrument: its kinds, each a separate
    proficiency."""

    FAMILY: ClassVar[FactFamily] = FactFamily.TOOL_VARIANTS

    variants: tuple[ToolVariant, ...]
    separate_proficiency: bool


@dataclass(frozen=True, kw_only=True)
class ToolActivityFact:
    """Which printed activity of a tool a component, or one option of its
    choice, is: the source activity's selectable identity."""

    FAMILY: ClassVar[FactFamily] = FactFamily.TOOL_ACTIVITY

    activity: ToolActivity


@dataclass(frozen=True, kw_only=True)
class CreatureAttackNotationFact:
    """How a stat-block attack is read: one target, its outcome sections."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CREATURE_ATTACK_NOTATION

    targets: int
    sections: tuple[AttackSection, ...]


@dataclass(frozen=True, kw_only=True)
class CreatureSaveNotationFact:
    """How a stat-block save effect is read."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CREATURE_SAVE_NOTATION

    half_damage_rounding: RoundingRule
    half_damage_only_ignores_other_effects: bool


@dataclass(frozen=True, kw_only=True)
class DamageNotationOptionFact:
    """Average or dice, the GameMaster's choice."""

    FAMILY: ClassVar[FactFamily] = FactFamily.DAMAGE_NOTATION_OPTION

    options: tuple[DamageNotation, ...]
    exclusive: bool
    selected_by: Chooser


@dataclass(frozen=True, kw_only=True)
class MultiattackRuleFact:
    """Multiattack is taken as the Attack action, composed per entry."""

    FAMILY: ClassVar[FactFamily] = FactFamily.MULTIATTACK_RULE

    action: MultiattackAction
    composition: MultiattackComposition


@dataclass(frozen=True, kw_only=True)
class UsageLimitRuleFact:
    """One limited-usage notation and how uses come back."""

    FAMILY: ClassVar[FactFamily] = FactFamily.USAGE_LIMIT_RULE

    kind: UsageRuleKind
    regain: tuple[RestKind, ...]
    also_regain: tuple[RestKind, ...]
    die: DieSize | None
    roll_at: RecurrenceBoundary | None
    turn_of: TurnOwner | None


@dataclass(frozen=True, kw_only=True)
class LegendaryActionRuleFact:
    """Legendary actions: timing, one at a time, regain, conditions."""

    FAMILY: ClassVar[FactFamily] = FactFamily.LEGENDARY_ACTION_RULE

    timing: LegendaryTiming
    one_at_a_time: bool
    regain: LegendaryRegain
    not_while_has_conditions: tuple[ConditionKind, ...]


@dataclass(frozen=True, kw_only=True)
class SpellAttackModifierFormulaFact:
    """*"spellcasting ability modifier + Proficiency Bonus"*."""

    FAMILY: ClassVar[FactFamily] = FactFamily.SPELL_ATTACK_MODIFIER_FORMULA

    sum: tuple[FormulaTerm, ...]


@dataclass(frozen=True, kw_only=True)
class SpellSaveDcFormulaFact:
    """*"8 + spellcasting ability modifier + Proficiency Bonus"*."""

    FAMILY: ClassVar[FactFamily] = FactFamily.SPELL_SAVE_DC_FORMULA

    base: int
    plus: tuple[FormulaTerm, ...]


@dataclass(frozen=True, kw_only=True)
class SpellcastingAbilityFact:
    """A class's spellcasting ability."""

    FAMILY: ClassVar[FactFamily] = FactFamily.SPELLCASTING_ABILITY

    ability: AbilityScore


@dataclass(frozen=True, kw_only=True)
class DifficultyBandFact:
    """One Typical Difficulty Class row."""

    FAMILY: ClassVar[FactFamily] = FactFamily.DIFFICULTY_BAND

    applies_to: RollContext
    difficulty: Difficulty
    dc: int


# Grants ---------------------------------------------------------------------


@dataclass(frozen=True, kw_only=True)
class SkillProficiencyChoiceFact:
    """A choice of skill proficiencies: from a list, or from another
    component's list (``from_reference``)."""

    FAMILY: ClassVar[FactFamily] = FactFamily.SKILL_PROFICIENCY_CHOICE

    count: int
    from_skills: tuple[Skill, ...]
    from_reference: ComponentReference | None
    context: GrantContext | None
    eligibility: SubclassEligibility | None
    gain_levels: ProgressionReference | None
    or_tools: ToolSelector | None
    repeatable: bool | None


@dataclass(frozen=True, kw_only=True)
class MulticlassSkillProficiencyChoiceFact:
    """The skill a multiclass entry grants, if any."""

    FAMILY: ClassVar[FactFamily] = FactFamily.MULTICLASS_SKILL_PROFICIENCY_CHOICE

    count: int
    from_skills: tuple[Skill, ...]
    from_reference: ComponentReference | None


@dataclass(frozen=True, kw_only=True)
class SkillProficiencyGrantFact:
    """A background's fixed skills."""

    FAMILY: ClassVar[FactFamily] = FactFamily.SKILL_PROFICIENCY_GRANT

    skills: tuple[Skill, ...]


@dataclass(frozen=True, kw_only=True)
class SavingThrowProficiencyGrantFact:
    """Saving-throw proficiencies a class or feature grants."""

    FAMILY: ClassVar[FactFamily] = FactFamily.SAVING_THROW_PROFICIENCY_GRANT

    abilities: tuple[AbilityScore, ...]
    context: GrantContext | None
    gain_levels: ProgressionReference | None


@dataclass(frozen=True, kw_only=True)
class WeaponProficiencyGrantFact:
    """A class's weapon proficiencies, by category or qualified category."""

    FAMILY: ClassVar[FactFamily] = FactFamily.WEAPON_PROFICIENCY_GRANT

    categories: tuple[WeaponCategory, ...]
    qualified: tuple[QualifiedWeaponCategory, ...]
    context: GrantContext | None


@dataclass(frozen=True, kw_only=True)
class ArmorTrainingGrantFact:
    """A class's armor training."""

    FAMILY: ClassVar[FactFamily] = FactFamily.ARMOR_TRAINING_GRANT

    armor: tuple[ArmorCategory, ...]
    shields: bool
    context: GrantContext | None


@dataclass(frozen=True, kw_only=True)
class ToolProficiencyGrantFact:
    """Fixed tool proficiencies."""

    FAMILY: ClassVar[FactFamily] = FactFamily.TOOL_PROFICIENCY_GRANT

    tools: tuple[ComponentReference, ...]
    context: GrantContext | None


@dataclass(frozen=True, kw_only=True)
class ToolProficiencyChoiceFact:
    """A choice of tool proficiencies."""

    FAMILY: ClassVar[FactFamily] = FactFamily.TOOL_PROFICIENCY_CHOICE

    count: int
    options: tuple[ToolSelector, ...]
    context: GrantContext | None


@dataclass(frozen=True, kw_only=True)
class MulticlassProficiencyGrantFact:
    """What a multiclass entry grants besides a skill -- and that it grants
    no saving throws."""

    FAMILY: ClassVar[FactFamily] = FactFamily.MULTICLASS_PROFICIENCY_GRANT

    saving_throws: tuple[AbilityScore, ...]
    weapons: WeaponCategories
    armor_training: ArmorTraining
    tool_choice: ToolChoice | None
    tool_grant: tuple[ComponentReference, ...]


@dataclass(frozen=True, kw_only=True)
class WeaponAndArmorGrantFact:
    """A chosen class option's weapon proficiency and armor training."""

    FAMILY: ClassVar[FactFamily] = FactFamily.WEAPON_AND_ARMOR_GRANT

    weapons: WeaponCategories
    armor_training: ArmorTraining
    chosen_option_of: str
    gain_levels: ProgressionReference


@dataclass(frozen=True, kw_only=True)
class WeaponMasteryChoiceFact:
    """Weapon Mastery: how many kinds, which are eligible, counts by level and
    the Long Rest swap."""

    FAMILY: ClassVar[FactFamily] = FactFamily.WEAPON_MASTERY_CHOICE

    kinds_of_weapons: int
    categories: tuple[WeaponCategory, ...]
    melee_only: bool | None
    requires_weapon_proficiency: bool | None
    count_by_level: tuple[LevelCount, ...]
    rest_swap: RestSwap
    gain_levels: ProgressionReference


@dataclass(frozen=True, kw_only=True)
class FeatPrerequisiteFact:
    """A feat's category and prerequisites."""

    FAMILY: ClassVar[FactFamily] = FactFamily.FEAT_PREREQUISITE

    category: FeatCategory
    minimum_character_level: int | None
    minimum_ability_score: AbilityMinimum | None
    requires_feature: RequiredFeature | None


@dataclass(frozen=True, kw_only=True)
class FeatChoiceFact:
    """A feat a feature or species entitles: a named feat or any qualifying
    one, of a category."""

    FAMILY: ClassVar[FactFamily] = FactFamily.FEAT_CHOICE

    count: int | None
    count_per_gain: int | None
    category: FeatCategory | None
    named_feat: str | None
    or_any_feat_whose_prerequisites_are_met: bool | None
    gain_levels: ProgressionReference | None


@dataclass(frozen=True, kw_only=True)
class FeatGrantFact:
    """A background's fixed feat (``feat`` a ``feats.*`` record key)."""

    FAMILY: ClassVar[FactFamily] = FactFamily.FEAT_GRANT

    feat: str
    qualifier: FeatQualifier | None


@dataclass(frozen=True, kw_only=True)
class AbilityIncreaseChoiceFact:
    """An ability-score increase: which abilities, which patterns, the cap."""

    FAMILY: ClassVar[FactFamily] = FactFamily.ABILITY_INCREASE_CHOICE

    abilities: tuple[AbilityScore, ...]
    any_ability: bool | None
    patterns: tuple[tuple[int, ...], ...]
    distinct_abilities: bool | None
    maximum_score: int | None
    repeatable: bool | None
    rule: ComponentReference | None


@dataclass(frozen=True, kw_only=True)
class AbilityIncreaseRuleFact:
    """The background ability-score rule."""

    FAMILY: ClassVar[FactFamily] = FactFamily.ABILITY_INCREASE_RULE

    patterns: tuple[tuple[int, ...], ...]
    distinct_abilities: bool
    maximum_score: int


@dataclass(frozen=True, kw_only=True)
class ExpertiseRuleFact:
    """Expertise: requires proficiency, no duplicates, doubled bonus."""

    FAMILY: ClassVar[FactFamily] = FactFamily.EXPERTISE_RULE

    requires_skill_proficiency: bool
    no_duplicate: bool
    proficiency_bonus_multiplier: int


@dataclass(frozen=True, kw_only=True)
class ExpertiseChoiceFact:
    """Expertise a feature grants per gain."""

    FAMILY: ClassVar[FactFamily] = FactFamily.EXPERTISE_CHOICE

    count_per_gain: int
    from_proficient_skills: bool
    from_skills: tuple[Skill, ...]
    gain_levels: ProgressionReference


# Armor and AC (C5-C) ----------------------------------------------------------


@dataclass(frozen=True, kw_only=True)
class ArmorClassFormulaFact:
    """An armor row's AC formula, Strength requirement and Stealth effect."""

    FAMILY: ClassVar[FactFamily] = FactFamily.ARMOR_CLASS_FORMULA

    category: ArmorCategory
    base: int
    adds_dexterity_modifier: bool
    dexterity_maximum: int | None
    strength_minimum: int | None
    stealth_disadvantage: bool


@dataclass(frozen=True, kw_only=True)
class ShieldBonusFact:
    """A Shield's AC bonus."""

    FAMILY: ClassVar[FactFamily] = FactFamily.SHIELD_BONUS

    bonus: int


@dataclass(frozen=True, kw_only=True)
class BaseArmorClassFact:
    """Base AC without armor."""

    FAMILY: ClassVar[FactFamily] = FactFamily.BASE_ARMOR_CLASS

    base: int
    adds_dexterity_modifier: bool


@dataclass(frozen=True, kw_only=True)
class BaseArmorClassExclusivityFact:
    """Only one base AC calculation at a time."""

    FAMILY: ClassVar[FactFamily] = FactFamily.BASE_ARMOR_CLASS_EXCLUSIVITY

    maximum: int


@dataclass(frozen=True, kw_only=True)
class ArmorTrainingPenaltyFact:
    """Wearing armor without training."""

    FAMILY: ClassVar[FactFamily] = FactFamily.ARMOR_TRAINING_PENALTY

    applies_to: tuple[ArmorCategory, ...]
    applies_when: TrainingCondition
    d20_tests: AdvantageState
    abilities: tuple[AbilityScore, ...]
    cannot_cast_spells: bool


@dataclass(frozen=True, kw_only=True)
class ShieldTrainingRequirementFact:
    """A Shield gives no AC benefit without training."""

    FAMILY: ClassVar[FactFamily] = FactFamily.SHIELD_TRAINING_REQUIREMENT

    untrained: UntrainedShield


@dataclass(frozen=True, kw_only=True)
class AmmunitionSupplyFact:
    """Schema 20: the ammunition one Ammunition table row supplies.

    ``kind`` is the weapon-side :class:`AmmunitionKind` the row is.
    ``for_weapons`` narrows a kind several weapon rows share to the weapons
    the row names (*"Bullets, Sling"*); ``None`` means every weapon whose
    Ammunition property names ``kind``. When stated it is non-empty, distinct
    and sorted, so one meaning has one fact key. Whether each reference is
    an accepted Ammunition weapon of ``kind`` is relational and checked by
    the representation validator. Amount, storage, weight and cost are not
    represented.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.AMMUNITION_SUPPLY

    kind: AmmunitionKind
    for_weapons: tuple[ComponentReference, ...] | None


@dataclass(frozen=True, kw_only=True)
class CreatureTypeFact:
    """Schema 21: a creature or species' printed creature type.

    One ``type``, or -- with ``type`` ``None`` -- the types a creator chooses
    among (*"Celestial, Fey, or Fiend (Your Choice)"*), at least two, distinct
    and sorted; exactly one of the two is stated. The type only: descriptive
    tags stay prose, and their absence states nothing (for example, about
    being an elf).
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.CREATURE_TYPE

    type: CreatureTypeKind | None
    type_choice: tuple[CreatureTypeKind, ...]


@dataclass(frozen=True, kw_only=True)
class SummonedCreatureTypeFact:
    """Schema 21: a source gives the creature it brings a type chosen among
    ``type_choice`` instead of its form's own type ``instead_of``, for the
    named ``forms`` only (Find Familiar: *"though it is a Celestial, Fey, or
    Fiend (your choice) instead of a Beast"*).

    Target authority for an existing creature whose source is this one; not
    casting, creation, lifecycle or an attack grant. ``type_choice`` is at
    least two, distinct and sorted; ``forms`` non-empty, distinct and sorted.
    That each form is a creature profile whose own type is ``instead_of`` is
    relational and checked by the representation validator.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.SUMMONED_CREATURE_TYPE

    type_choice: tuple[CreatureTypeKind, ...]
    instead_of: CreatureTypeKind
    forms: tuple[ComponentReference, ...]


@dataclass(frozen=True, kw_only=True)
class CreatureSkillBonus:
    """Schema 22 (CRD Issue 15b C9): one item of a printed Skills entry
    (*"Stealth +6"*).

    ``bonus`` is the printed total for ``skill`` used with ``ability``, the
    skill's usual ability (``SKILL_ABILITY``): the pairing the stat block
    prints it for. It is never decomposed into an ability modifier,
    Proficiency Bonus or Expertise, and it states nothing about the same
    skill used with another ability (*"Strength (Acrobatics)"*,
    ``playing-the-game.md``:239), which this fact does not establish.
    """

    skill: Skill
    ability: AbilityScore
    bonus: int


@dataclass(frozen=True, kw_only=True)
class CreatureSkillsFact:
    """Schema 22 (CRD Issue 15b C9): a creature profile's complete printed
    Skills entry.

    ``skills`` is distinct by skill and sorted by its value. Empty is legal
    and is a positive statement -- the stat block prints no Skills entry --
    distinct from a missing fact, which states nothing. Printed totals only,
    never decomposed into ability modifier, Proficiency Bonus or Expertise.
    That the fact sits on a creature profile, once, is relational and
    checked by the representation validator.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.CREATURE_SKILLS

    skills: tuple[CreatureSkillBonus, ...]


@dataclass(frozen=True, kw_only=True)
class CreatureInitiativeFact:
    """Schema 24 (CRD Issue 15d C11): a creature profile's printed Initiative
    entry, ``Initiative +1 (11)``.

    ``modifier`` and ``score`` are the printed totals, both stated or both
    None. Both None is a positive statement -- the stat block prints no
    Initiative entry -- distinct from a missing fact, which states nothing.
    Never decomposed into Dexterity, Proficiency Bonus or Advantage, and the
    score is not checked against ``10 + modifier``: the SRD prints two scores
    that differ from it by 5. That the fact sits on a creature profile, once,
    is relational and checked by the representation validator.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.CREATURE_INITIATIVE

    modifier: int | None
    score: int | None


@dataclass(frozen=True, kw_only=True)
class CreatedCreatureTurnFact:
    """Schema 24 (CRD Issue 15d C11, Owner Decision 2026-12-05 D1 A): when
    the creatures this effect brings into play take their turns, as the
    effect prints it. It sits on the creating effect's component, never on a
    creature profile, and records only printed clauses. Which creatures the
    effect brings is not restated here.

    ``turn`` is the placement that applies when no branch does. The two
    branches are Find Steed's (``spells.md``:2315) and are stated only with
    ``shares_creator_count``:

    ``controlled_while_ridden``
        While the creator rides it, it functions as a controlled mount, so
        the mounted-combat rule places it (``playing-the-game.md``:1112).
    ``independent_after_incapacitated_creator``
        While the creator has the Incapacitated condition, it takes its turn
        immediately after the creator's and acts independently. This branch
        governs over ``controlled_while_ridden``: an Incapacitated creator's
        steed acts independently, and so is not controlled.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.CREATED_CREATURE_TURN

    turn: CreatedCreatureTurn
    controlled_while_ridden: bool
    independent_after_incapacitated_creator: bool


@dataclass(frozen=True, kw_only=True)
class HitPointDieFact:
    """Schema 25 (CRD Issue 15d C13): a class's Hit Point Die, *"D10 per
    Fighter level"*. Only the die size: how many dice a character holds, and
    how a multiclass character pools them, stays prose. That it sits on a
    class record's ``core_traits``, once per class, is relational and checked
    by the representation validator.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.HIT_POINT_DIE

    die: DieSize


@dataclass(frozen=True, kw_only=True)
class ClassHitPointsFact:
    """Schema 25 (CRD Issue 15d C13): one class's row of a printed by-class
    Hit Point table, *"10 + Con. modifier"*.

    ``when`` names the table: the level 1 amount, or the fixed amount used in
    place of the die roll when a level is gained. ``class_key`` names the
    class record, so a row printed for three classes is three facts. The
    amount is ``base`` plus the ``plus_modifier`` ability modifier; ``base``
    is the printed number and is never derived from the class's die. That
    ``class_key`` names a class record, once per table, is relational.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.CLASS_HIT_POINTS

    when: ClassHitPointsWhen
    class_key: str
    base: int
    plus_modifier: AbilityScore


@dataclass(frozen=True, kw_only=True)
class LevelHitPointGainFact:
    """Schema 25 (CRD Issue 15d C13): what each level gained after the first
    adds to the Hit Point maximum (``character-creation.md``:775).

    The amount is the ``roll`` result plus the ``plus_modifier`` ability
    modifier. ``or_fixed_value`` states that the class's
    ``level_gained_fixed`` amount (:class:`ClassHitPointsFact`) may be used
    in place of the roll.

    ``minimum_total`` is the least a gained level adds, applied after the
    modifier. Owner Decision 2026-12-07: it applies in the same way whether
    the die is rolled or the fixed value is used, so a fixed 4 with a
    modifier of -5 adds 1, as a rolled 1 does. The level 1 amount is not a
    gained level and has no minimum.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.LEVEL_HIT_POINT_GAIN

    roll: HitPointGainRoll
    plus_modifier: AbilityScore
    minimum_total: int
    or_fixed_value: bool


@dataclass(frozen=True, kw_only=True)
class HitPointMaximumIncreaseFact:
    """Schema 25 (CRD Issue 15d C13): a stated increase of the Hit Point
    maximum, held through the record it sits on (a species trait, a subclass
    feature) or, for the ability-modifier rule, by every character.

    ``per`` says how often ``amount`` applies. With ``level_gained``,
    ``class_key`` restricts the count to levels gained in that class
    (*"whenever you gain another Sorcerer level"*) and ``None`` counts every
    level. With ``level_attained_per_modifier_point``, ``modifier`` names the
    ability whose modifier increase triggers it. An increase held from the
    level its source is gained does not apply to levels gained before it;
    that level is the source's own ``progression_entry``, not restated here.
    Nothing is stated for a decrease.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.HIT_POINT_MAXIMUM_INCREASE

    amount: int
    per: HitPointIncreasePer
    class_key: str | None
    modifier: AbilityScore | None


@dataclass(frozen=True, kw_only=True)
class MulticlassHitPointsFact:
    """Schema 25 (CRD Issue 15d C13): the total character level at which a
    class's level 1 Hit Points are gained (``character-creation.md``:899).
    At every other character level a new class gives the amount for a level
    gained, never its level 1 amount.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.MULTICLASS_HIT_POINTS

    level_1_hit_points_at_character_level: int


@dataclass(frozen=True, kw_only=True)
class CharacterAdvancementRowFact:
    """Schema 26 (CRD Issue 15d C14): one printed row of the Character
    Advancement table (``character-creation.md``:655).

    ``level`` is the character's level: the table's own column, which the
    Multiclassing section reads as total character level. ``experience_points``
    is the printed Experience Points cell, and it is a threshold: *"When your
    XP total equals or exceeds a number in the Experience Points column, you
    reach the corresponding level."* ``proficiency_bonus`` is the printed
    bonus *"for a character of that level"*.

    One fact per printed row, all three cells together, because the source
    prints them as one row. Neither accepted neighbour can state it:
    :class:`ProficiencyBonusBandFact` is a band of the *Level or CR* table and
    has no Experience Points, and :class:`ProgressionEntryFact` states an
    entitlement, which a threshold is not.

    **What this deliberately does not state.** Who awards Experience Points,
    how many, or when: the glossary gives that to the Game Master and it stays
    prose. Nothing here grants XP or a level. That a level is stated at most
    once is relational and checked by the representation validator; that the
    rows are levels 1 to 20 is content, proven per release.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.CHARACTER_ADVANCEMENT_ROW

    level: int
    experience_points: int
    proficiency_bonus: int


@dataclass(frozen=True, kw_only=True)
class ClassPrimaryAbilityFact:
    """Schema 27 (CRD Issue 15d C15): the Primary Ability row of a class's
    Core Traits table (``classes.md``), as printed.

    The source prints three shapes, and each keeps its connective: one
    ability (*"Strength"*), a choice (*"Strength or Dexterity"*: ``any_of``)
    and a conjunction (*"Dexterity and Wisdom"*: ``all_of``). Exactly one of
    the two is stated. A single ability is ``all_of`` with one member, so
    every printed row has one canonical form, and ``any_of`` always offers at
    least two. Members keep the printed order.

    **What this deliberately does not state.** What a primary ability is used
    for. The multiclass entry rule reads it
    (:class:`MulticlassPrerequisiteFact`); character-creation advice that
    mentions it stays prose. That a class states it at most once and only on
    its ``core_traits`` is relational and checked by the representation
    validator.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.CLASS_PRIMARY_ABILITY

    any_of: tuple[AbilityScore, ...]
    all_of: tuple[AbilityScore, ...]


@dataclass(frozen=True, kw_only=True)
class MulticlassPrerequisiteFact:
    """Schema 27 (CRD Issue 15d C15): Multiclassing > Prerequisites
    (``character-creation.md``:891). *"To qualify for a new class, you must
    have a score of at least 13 in the primary ability of the new class and
    your current classes."*

    ``minimum_score`` is the printed least score. ``of_new_class`` and
    ``of_current_classes`` say whose primary ability it applies to; the source
    names both. How each class's requirement is met follows that class's own
    :class:`ClassPrimaryAbilityFact`, which keeps its printed "or" and "and".

    **What this deliberately does not state.** Any prerequisite for a level
    in a class the character already has, or for the initial class: the rule
    is stated for qualifying for a new class only. Which class to take is the
    player's choice. That a release states this rule at most once is
    relational and checked by the representation validator.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.MULTICLASS_PREREQUISITE

    minimum_score: int
    of_new_class: bool
    of_current_classes: bool


@dataclass(frozen=True, kw_only=True)
class CreatureExperiencePointsFact:
    """Schema 28 (CRD Issue 15d C16): the Experience Points a creature's stat
    block prints on its CR line, *"CR 10 (XP 5,900, or 7,200 in lair; PB
    +4)"*.

    ``experience_points`` is the printed value; ``in_lair`` is the printed
    in-lair alternative, ``None`` when the line prints none (the
    :class:`CreatureEntryUsageFact` ``in_lair`` convention). A creature with no
    CR (*"CR None (XP 0; ...)"*) states its printed 0.

    **What this deliberately does not state.** The Challenge Rating or
    Proficiency Bonus on the same line (:class:`CreatureChallengeFact` is a
    different family), the Experience Points by Challenge Rating table, when a
    creature is in its lair (the SRD defines no lair), who earns the XP, how
    it is divided, or that it is awarded at all: *"XP is awarded for defeating
    the monster in combat or otherwise neutralizing it"* and the Game Master
    awards it. That a profile states it at most once is relational and checked
    by the representation validator.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.CREATURE_EXPERIENCE_POINTS

    experience_points: int
    in_lair: int | None


@dataclass(frozen=True, kw_only=True)
class EffectLastsFact:
    """Schema 29 (CRD Issue 15d C17): how long the effect a class feature is
    about lasts, to an edge of a named turn. Rage: *"The Rage lasts until the
    end of your next turn"*, ``TurnBoundary(END_OF_TURN, NEXT, SUBJECT)``.

    **Why not** :class:`EffectDurationFact`. Its boundary names no turn:
    accepted Dash and Disengage state ``END_OF_TURN`` for *"for the current
    turn"* and *"for the rest of the current turn"*, so it cannot also say
    *"the end of your next turn"* without changing what those facts mean.
    **Why not** :class:`ClauseEffectLastsFact`: that family is a creature stat
    block clause, addressed by its entry. This one carries the same
    :class:`TurnBoundary` value on a class feature's own component.

    **What it deliberately does not state.** How the effect starts, ends early,
    is extended or is capped: those are :class:`EffectEndsEarlyFact`,
    :class:`EffectExtensionFact` and :class:`EffectMaximumDurationFact` on the
    same component. That it sits on a class feature record is relational and
    checked by the representation validator.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.EFFECT_LASTS

    duration: TurnBoundary


@dataclass(frozen=True, kw_only=True)
class UseRegain:
    """Schema 29 (CRD Issue 15d C17): what one rest gives back of a feature's
    expended uses: ``uses`` of them, or ``all_uses``. Exactly one is stated,
    on the precedent of :class:`ConditionLevelFact`'s ``amount`` and
    ``all_levels``."""

    on: RestKind
    uses: int | None
    all_uses: bool


@dataclass(frozen=True, kw_only=True)
class FeatureUsesFact:
    """Schema 29 (CRD Issue 15d C17): a class feature is used a number of
    times a class table column shows, each use expends some, and rests give
    expended uses back. Rage: *"You can enter your Rage the number of times
    shown for your Barbarian level in the Rages column of the Barbarian
    Features table. You regain one expended use when you finish a Short Rest,
    and you regain all expended uses when you finish a Long Rest."*

    ``count_from`` and ``entitlement_key`` address the column: the component
    holding its :class:`ProgressionEntryFact` rows, and their key. That the
    rows exist is relational and checked by the representation validator.
    ``regain`` holds at most one row per rest, in :class:`RestKind` order.

    **Why not** :class:`ResourceRecoveryFact`. Its ``resource_key`` is a bare
    string nothing resolves, it cannot say *"all"*, and it states no use's
    cost. **Why not** :class:`UsageLimitRuleFact`: its kinds are the stat
    block notations, and its ``regain`` lists rests without an amount.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.FEATURE_USES

    count_from: ComponentReference
    entitlement_key: str
    expended_per_use: int
    regain: tuple[UseRegain, ...]


@dataclass(frozen=True, kw_only=True)
class EarlyEnd:
    """Schema 29 (CRD Issue 15d C17): one event that ends an effect early,
    happening to its subject: donning armor of a category, or having a
    condition. Exactly one is stated."""

    dons_armor: ArmorCategory | None
    has_condition: ConditionKind | None


@dataclass(frozen=True, kw_only=True)
class EffectEndsEarlyFact:
    """Schema 29 (CRD Issue 15d C17): the effect a class feature is about ends
    early when any one of ``when`` happens. Rage: *"it ends early if you don
    Heavy armor or have the Incapacitated condition"*, both alternatives.

    **Why not** :class:`EffectTerminationFact`: it carries no trigger. **Why
    not** :class:`EndingEvent`: its kinds are stat block events, with no armor
    or condition. ``when`` is non-empty and names each event once.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.EFFECT_ENDS_EARLY

    when: tuple[EarlyEnd, ...]


class EffectExtensionMeans(StrEnum):
    """Schema 29 (CRD Issue 15d C17): a way the subject extends an effect, as
    Rage prints its three: *"Make an attack roll against an enemy. Force an
    enemy to make a saving throw. Take a Bonus Action to extend your Rage."*
    Who is an enemy is not stated here."""

    ATTACK_ROLL_AGAINST_ENEMY = "attack_roll_against_enemy"
    FORCE_ENEMY_SAVING_THROW = "force_enemy_saving_throw"
    BONUS_ACTION = "bonus_action"


@dataclass(frozen=True, kw_only=True)
class EffectExtensionFact:
    """Schema 29 (CRD Issue 15d C17): while the effect is still active on
    ``turn_of``'s ``on_turn`` turn, doing any one of ``by_one_of`` then
    extends it to ``lasts``. Rage: *"If your Rage is still active on your next
    turn, you can extend the Rage for another round by doing one of the
    following: ... Each time the Rage is extended, it lasts until the end of
    your next turn."*

    An option the subject may take, not a cost: **why not**
    :class:`RecurringActionRequirementFact`, which is compulsory each turn.
    ``by_one_of`` is non-empty and in :class:`EffectExtensionMeans` order.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.EFFECT_EXTENSION

    on_turn: TurnWhich
    turn_of: TurnOwner
    by_one_of: tuple[EffectExtensionMeans, ...]
    lasts: TurnBoundary


@dataclass(frozen=True, kw_only=True)
class EffectMaximumDurationFact:
    """Schema 29 (CRD Issue 15d C17): however it is extended, the effect lasts
    at most ``span``. Rage: *"You can maintain a Rage for up to 10 minutes."*
    The accepted :class:`ElapsedSpan`, with no alternative end."""

    FAMILY: ClassVar[FactFamily] = FactFamily.EFFECT_MAXIMUM_DURATION

    span: ElapsedSpan


@dataclass(frozen=True, kw_only=True)
class EffectEntryRestrictionFact:
    """Schema 30 (CRD Issue 15d C18): the subject cannot enter the effect a
    class feature is about while wearing armor of ``refused_while_wearing``.
    Rage: *"You can enter it as a Bonus Action if you aren't wearing Heavy
    armor."*

    **Wearing, not donning.** This is a state checked once, at entry.
    :class:`EarlyEnd`'s ``dons_armor`` is an event while the effect is active
    (*"it ends early if you don Heavy armor"*). Neither implies the other, so
    each is its own fact. **Why not** an :class:`Applicability` on the entry's
    ``action_economy``: it would need a new kind and field on an accepted shape
    and would say when the cost applies, not whether entry is allowed. **Why
    not** :class:`ArmorTrainingPenaltyFact`: it is the penalty for armor worn
    without training. That it sits beside the ``action_economy`` entry it
    restricts, on a class feature, is relational and checked by the
    representation validator.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.EFFECT_ENTRY_RESTRICTION

    refused_while_wearing: ArmorCategory


class AttackMadeWith(StrEnum):
    """Schema 31 (CRD Issue 15d C19): what an attack is made with, as Rage
    Damage prints its two: *"with either a weapon or an Unarmed Strike"*."""

    WEAPON = "weapon"
    UNARMED_STRIKE = "unarmed_strike"


@dataclass(frozen=True, kw_only=True)
class LevelBonus:
    """Schema 31 (CRD Issue 15d C19): one row of a Features-table bonus column,
    as printed (``+2`` is ``bonus=2``). :class:`LevelCount`'s sibling for a
    column that is an amount, not a count."""

    level: int
    bonus: int


@dataclass(frozen=True, kw_only=True)
class AttackDamageBonusFact:
    """Schema 31 (CRD Issue 15d C19): while the effect a class feature is about
    is active, an attack the subject makes using ``ability``, with any one of
    ``made_with``, that deals damage to the target gains a bonus to that
    damage: the ``bonus_by_level`` row of the subject's level in that class.
    Rage Damage: *"When you make an attack using Strength—with either a weapon
    or an Unarmed Strike—and deal damage to the target, you gain a bonus to the
    damage that increases as you gain levels as a Barbarian, as shown in the
    Rage Damage column of the Barbarian Features table."*

    **The column rides on the fact**, as Weapon Mastery's does
    (:attr:`WeaponMasteryChoiceFact.count_by_level`). It is not
    ``progression_entry`` rows: that family is a level-indexed *entitlement*,
    the accepted classes packet kept this column as prose for being "a damage
    bonus, not an entitlement count", and delivered readers take every
    ``progression_entry`` of a level as something gained there.

    **What it deliberately does not state.** Melee or ranged (the line names
    neither), a die, a damage type, or the attack's own damage: an Unarmed
    Strike's damage is its own rule. **Why not** :class:`DamageFact` or
    :class:`ScalingFact`: neither names an attack ability or a level column.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.ATTACK_DAMAGE_BONUS

    ability: AbilityScore
    made_with: tuple[AttackMadeWith, ...]
    bonus_by_level: tuple[LevelBonus, ...]


class EffectProhibition(StrEnum):
    """Schema 31 (CRD Issue 15d C19): something the subject can't do while an
    effect is active, as Rage prints its two: *"You can't maintain
    Concentration, and you can't cast spells."*"""

    MAINTAIN_CONCENTRATION = "maintain_concentration"
    CAST_SPELLS = "cast_spells"


@dataclass(frozen=True, kw_only=True)
class EffectProhibitionFact:
    """Schema 31 (CRD Issue 15d C19): while the effect a class feature is about
    is active, the subject can't do any of ``cannot``. Rage: *"No
    Concentration or Spells. You can't maintain Concentration, and you can't
    cast spells."*

    **A standing bar, not an event.** :attr:`StateEffectKind.CONCENTRATION_BROKEN`
    is *"Your Concentration is broken"*, something that happens once;
    this holds for as long as the effect is active. **Why not**
    :class:`ActionRestrictionFact`: it bans an action-economy slot, and casting
    a spell is not one. ``cannot`` is non-empty and in printed order.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.EFFECT_PROHIBITION

    cannot: tuple[EffectProhibition, ...]


@dataclass(frozen=True, kw_only=True)
class RestStartRequirementFact:
    """Schema 31 (CRD Issue 15d C19): to start ``rest`` a creature must have at
    least ``minimum_hit_points`` Hit Points. *"To start a Long Rest, you must
    have at least 1 Hit Point."* and the same of a Short Rest.

    **Why not** :class:`HitPointBoundFact`: it bounds the current value, not
    what starting something requires."""

    FAMILY: ClassVar[FactFamily] = FactFamily.REST_START_REQUIREMENT

    rest: RestKind
    minimum_hit_points: int


@dataclass(frozen=True, kw_only=True)
class RestMinimumDurationFact:
    """Schema 31 (CRD Issue 15d C19): ``rest`` lasts at least
    ``at_least_hours``. *"A Long Rest is a period of extended downtime—at least
    8 hours—available to any creature."*

    **Why not** :class:`RestDurationFact`: it states how long a rest *is*
    (*"A Short Rest is a 1-hour period"*); this states a least length, and
    reusing that family would erase *"at least"*. What a creature does during
    the rest (sleep, light activity) is not stated here.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.REST_MINIMUM_DURATION

    rest: RestKind
    at_least_hours: int


class RestInterruptionEvent(StrEnum):
    """Schema 31 (CRD Issue 15d C19): an event that stops a rest, as the Rules
    Glossary lists them: *"Rolling Initiative"*, *"Casting a spell other than a
    cantrip"*, *"Taking any damage"* and (Long Rest only) *"1 hour of walking or
    other physical exertion"*."""

    ROLLING_INITIATIVE = "rolling_initiative"
    CASTING_SPELL_OTHER_THAN_CANTRIP = "casting_spell_other_than_cantrip"
    TAKING_DAMAGE = "taking_damage"
    PHYSICAL_EXERTION = "physical_exertion"


@dataclass(frozen=True, kw_only=True)
class RestInterrupter:
    """Schema 31 (CRD Issue 15d C19): one interruption. ``hours`` is stated
    exactly for :attr:`RestInterruptionEvent.PHYSICAL_EXERTION`, the only one
    printed with an amount (*"1 hour of walking or other physical
    exertion"*)."""

    event: RestInterruptionEvent
    hours: int | None


@dataclass(frozen=True, kw_only=True)
class RestInterruptionFact:
    """Schema 31 (CRD Issue 15d C19): ``rest`` is stopped by any one of
    ``stopped_by``, and what the interrupted rest confers.

    ``benefits_of`` and ``if_rested_at_least_hours`` are stated together or
    not at all. Long Rest: *"If you rested at least 1 hour before the
    interruption, you gain the benefits of a Short Rest"*, so ``short_rest``
    and ``1``; otherwise nothing. Short Rest: *"An interrupted Short Rest
    confers no benefits"*, so neither.

    **What it deliberately does not state.** From when the hour is counted
    after an earlier interruption: the source does not say, and that is an
    Owner ruling the runtime applies, not a printed fact. Resuming is
    :class:`RestResumptionFact`. ``stopped_by`` is non-empty, names each event
    once and is in printed order.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.REST_INTERRUPTION

    rest: RestKind
    stopped_by: tuple[RestInterrupter, ...]
    benefits_of: RestKind | None
    if_rested_at_least_hours: int | None


@dataclass(frozen=True, kw_only=True)
class RestResumptionFact:
    """Schema 31 (CRD Issue 15d C19): ``rest`` may be resumed immediately
    after an interruption, and then needs ``added_hours_per_interruption`` more
    hours per interruption to finish. *"You can resume a Long Rest immediately
    after an interruption. If you do so, the rest requires 1 additional hour per
    interruption to finish."* That its record also states the interruption it
    resumes from is relational and checked by the representation validator.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.REST_RESUMPTION

    rest: RestKind
    added_hours_per_interruption: int


class RestActivityLevel(StrEnum):
    """Schema 31 (CRD Issue 15d C19): how strenuous a resting creature's
    activity may be. *"reading, talking, eating, or standing watch"*."""

    LIGHT_ACTIVITY = "light_activity"


@dataclass(frozen=True, kw_only=True)
class RestActivityFact:
    """Schema 31 (CRD Issue 15d C19): what a creature does during ``rest``,
    each bound only as printed. Long Rest: *"you sleep for at least 6 hours and
    perform no more than 2 hours of light activity"* (``sleep_at_least_hours``,
    ``light_activity_at_most_hours``). Short Rest: *"a creature does nothing
    more strenuous than reading, talking, eating, or standing watch"*
    (``nothing_more_strenuous_than``, a ceiling on kind with no hours).

    **Separate from** :class:`RestInterruptionFact`: these say what the rest
    is made of, not what stops it (1 hour of exertion stops a Long Rest; that
    trigger stays there). Separate from :class:`RestMinimumDurationFact` and
    :class:`RestDurationFact`, the rest's length.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.REST_ACTIVITY

    rest: RestKind
    sleep_at_least_hours: int | None
    light_activity_at_most_hours: int | None
    nothing_more_strenuous_than: RestActivityLevel | None


class RestAlternativeActivity(StrEnum):
    """Schema 31 (CRD Issue 15d C19): what an alternative rest's hours are
    spent in. *"a trancelike meditation"*."""

    TRANCELIKE_MEDITATION = "trancelike_meditation"


@dataclass(frozen=True, kw_only=True)
class RestAlternativeFact:
    """Schema 31 (CRD Issue 15d C19): a species trait lets its bearer finish
    ``rest`` in ``finish_in_hours`` hours, all spent in ``spent_in``. Elf
    Trance: *"You can finish a Long Rest in 4 hours if you spend those hours in
    a trancelike meditation, during which you retain consciousness."*

    It is an alternative, not an amendment: such a rest is the stated hours of
    that activity, in place of the glossary rule's least length and its sleep
    and light activity. ``retains_consciousness`` is printed, so the sleep's
    Unconscious condition does not apply to it. Interruptions and resuming are
    the rest's own rules, unchanged. *"You don't need to sleep, and magic can't
    put you to sleep"* is not stated here.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.REST_ALTERNATIVE

    rest: RestKind
    finish_in_hours: int
    spent_in: RestAlternativeActivity
    retains_consciousness: bool


@dataclass(frozen=True, kw_only=True)
class HeroicInspirationGainFact:
    """Schema 31 (CRD Issue 15d C19): a species trait gives its bearer Heroic
    Inspiration each time they finish ``on_finishing``. Human Resourceful:
    *"You gain Heroic Inspiration whenever you finish a Long Rest."* Holding
    more than one is the limit's to settle, not this fact's."""

    FAMILY: ClassVar[FactFamily] = FactFamily.HEROIC_INSPIRATION_GAIN

    on_finishing: RestKind


class InspirationRecipient(StrEnum):
    """Schema 31 (CRD Issue 15d C19): who may take a Heroic Inspiration its
    gainer cannot hold. *"a player character in your group who lacks it"*."""

    PLAYER_CHARACTER_IN_GROUP_WHO_LACKS_IT = "player_character_in_group_who_lacks_it"


@dataclass(frozen=True, kw_only=True)
class HeroicInspirationLimitFact:
    """Schema 31 (CRD Issue 15d C19): a character holds at most ``at_most``
    Heroic Inspiration; one gained at the limit may be given to
    ``duplicate_may_go_to``, and is otherwise not held. *"You can never have
    more than one instance of Heroic Inspiration. If something gives you Heroic
    Inspiration and you already have it, you can give it to a player character
    in your group who lacks it."*"""

    FAMILY: ClassVar[FactFamily] = FactFamily.HEROIC_INSPIRATION_LIMIT

    at_most: int
    duplicate_may_go_to: InspirationRecipient | None


@dataclass(frozen=True, kw_only=True)
class UnarmoredArmorClassFact:
    """Schema 31 (CRD Issue 15d C19): while its bearer wears no armor, a class
    feature's base Armor Class is ``base`` plus the modifiers of
    ``adds_modifiers``; ``shield_allowed`` says whether a Shield keeps it.
    Barbarian Unarmored Defense: *"While you aren't wearing any armor, your base
    Armor Class equals 10 plus your Dexterity and Constitution modifiers. You
    can use a Shield and still gain this benefit."*"""

    FAMILY: ClassVar[FactFamily] = FactFamily.UNARMORED_ARMOR_CLASS

    base: int
    adds_modifiers: tuple[AbilityScore, ...]
    shield_allowed: bool


@dataclass(frozen=True, kw_only=True)
class ClassLevelMultiple:
    """Schema 32 (CRD Issue 15d C20): ``times`` the subject's level in the
    class ``class_record_key``. *"twice your Barbarian level"* is
    ``times=2`` of ``classes.barbarian``: the class level, not the character
    level. That the record is a class of this release is relational and
    checked by the representation validator."""

    class_record_key: str
    times: int


@dataclass(frozen=True, kw_only=True)
class ZeroHitPointSaveOptionFact:
    """Schema 32 (CRD Issue 15d C20): if the subject drops to 0 Hit Points
    while the effect of ``while_active`` is active and does not die outright,
    it may make a ``save`` saving throw against ``dc``; on a success its Hit
    Points instead change to ``hit_points_on_success``. Each use after the
    first raises the DC by ``dc_increase_per_later_use``; finishing any rest
    of ``dc_resets_on_finishing`` resets it to ``dc``. Relentless Rage: *"If
    you drop to 0 Hit Points while your Rage is active and don't die outright,
    you can make a DC 10 Constitution saving throw. If you succeed, your Hit
    Points instead change to a number equal to twice your Barbarian level.
    Each time you use this feature after the first, the DC increases by 5.
    When you finish a Short or Long Rest, the DC resets to 10."*

    **An option, not a compulsion** (*"you can"*): the player decides.
    *"Don't die outright"* defers to the Instant Death rules, which stay
    their own facts. **What it deliberately does not state.** What counts as
    a use, whether an interrupted Long Rest's Short Rest benefits finish a
    Short Rest, and any cap against a reduced Hit Point maximum: the source
    prints none of them. **Why not** :class:`ZeroHitPointSaveFact`: it is a
    stat block clause, addressed by entry, with a damage-plus DC and a fixed
    1 Hit Point. ``dc_resets_on_finishing`` is non-empty and in
    :class:`RestKind` order.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.ZERO_HIT_POINT_SAVE_OPTION

    while_active: ComponentReference
    save: AbilityScore
    dc: int
    dc_increase_per_later_use: int
    dc_resets_on_finishing: tuple[RestKind, ...]
    hit_points_on_success: ClassLevelMultiple


class UseRestorationEvent(StrEnum):
    """Schema 32 (CRD Issue 15d C20): an event on which a feature's expended
    uses may be regained. *"When you roll Initiative"*."""

    ROLLING_INITIATIVE = "rolling_initiative"


@dataclass(frozen=True, kw_only=True)
class FeatureUseRestorationFact:
    """Schema 32 (CRD Issue 15d C20): on ``on``, the subject may regain all
    expended uses of the feature whose ``feature_uses`` sits on ``uses_of``;
    after regaining uses this way it cannot do so again until it finishes
    ``not_again_until_finishing``. Persistent Rage: *"When you roll
    Initiative, you can regain all expended uses of Rage. After you regain
    uses of Rage in this way, you can't do so again until you finish a Long
    Rest."*

    **Why not** :class:`UseRegain`: its ``on`` is a rest, and rolling
    Initiative is not one; widening it would change an accepted family.
    **What it deliberately does not state.** Whether electing it with nothing
    expended spends the limit, or how it orders against a rest the same roll
    interrupts. That ``uses_of`` holds a ``feature_uses`` is relational and
    checked by the representation validator.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.FEATURE_USE_RESTORATION

    uses_of: ComponentReference
    on: UseRestorationEvent
    not_again_until_finishing: RestKind


@dataclass(frozen=True, kw_only=True)
class EffectDurationReplacementFact:
    """Schema 32 (CRD Issue 15d C20): for the holder of this feature, the
    effect whose ``effect_lasts`` sits on ``of`` lasts ``lasts``, with nothing
    needed to extend it: that component's ``effect_lasts`` and
    ``effect_extension`` do not apply to it. Persistent Rage: *"your Rage is so
    fierce that it now lasts for 10 minutes without you needing to do anything
    to extend it from round to round."*

    **Why not** :class:`EffectLastsFact`: its duration is a turn edge, and
    this is a span. **Why not** :class:`EffectMaximumDurationFact`: that is a
    ceiling (*"up to"*); this is how long the effect lasts. The component's
    own longest duration is not replaced. That ``of`` holds an ``effect_lasts``
    on another class feature is relational and checked by the representation
    validator.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.EFFECT_DURATION_REPLACEMENT

    of: ComponentReference
    lasts: ElapsedSpan


@dataclass(frozen=True, kw_only=True)
class EffectEndsEarlyReplacementFact:
    """Schema 32 (CRD Issue 15d C20): for the holder of this feature, the
    effect whose ``effect_ends_early`` sits on ``of`` ends early when any one of
    ``when`` happens, instead of on that fact's events. Persistent Rage: *"Your
    Rage ends early if you have the Unconscious condition (not just the
    Incapacitated condition) or don Heavy armor."*

    The accepted :class:`EarlyEnd`, in printed order. **Why not** a second
    :class:`EffectEndsEarlyFact`: on its own component it would sit beside no
    ``effect_lasts``, and it would say nothing of the one it replaces. That
    ``of`` holds an ``effect_ends_early`` on another class feature is
    relational and checked by the representation validator.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.EFFECT_ENDS_EARLY_REPLACEMENT

    of: ComponentReference
    when: tuple[EarlyEnd, ...]


class HitPointCeiling(StrEnum):
    """Schema 32 (CRD Issue 15d C20): what current Hit Points cannot exceed.
    *"your Hit Point maximum"*."""

    HIT_POINT_MAXIMUM = "hit_point_maximum"


@dataclass(frozen=True, kw_only=True)
class HitPointCeilingFact:
    """Schema 32 (CRD Issue 15d C20): a creature's current Hit Points cannot
    exceed ``at_most``. *"Your Hit Points can't exceed your Hit Point
    maximum"* (Playing the Game, Receiving Healing).

    **Why not** :class:`HitPointBoundFact`: it states the floor, and giving it a
    ceiling field would change an accepted family. **What it deliberately does
    not state.** How the maximum is reduced or restored, or what becomes of Hit
    Points above it (*"any Hit Points regained in excess of the maximum are
    lost"* is the healing consequence, read by the runtime). That it sits on a
    general rule is relational and checked by the representation validator.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.HIT_POINT_CEILING

    at_most: HitPointCeiling


@dataclass(frozen=True, kw_only=True)
class CreatureRegenerationFact:
    """Schema 33 (CRD Issue 15d C21): the stat-block entry ``entry`` regains
    ``subject`` ``hit_points`` Hit Points ``at`` each turn of ``turn_of``, if
    it has at least ``minimum_hit_points`` (``None``: no gate). Taking damage
    of a type in ``suppressed_by`` stops it working on ``suppressed_turn`` of
    the creature. Troll: *"The troll regains 15 Hit Points at the start of
    each of its turns. If the troll takes Acid or Fire damage, this trait
    doesn't function on the troll's next turn. The troll dies only if it starts
    its turn with 0 Hit Points and doesn't regenerate."* Oni: *"... if it has
    at least 1 Hit Point."*

    ``death_only_if_starts_turn_at_zero_without_regenerating`` is the Troll's
    last sentence: it dies only then, setting aside Monster Death, the other
    instant deaths and Death Saving Throw failures; at 0 Hit Points before that
    turn the general Falling Unconscious rule applies (Codex, C21).
    **Why not** a ``creature_entry_usage`` or a clause family: it is a standing
    trait with no use, trigger or target. **What it deliberately does not
    state.** Whether the damage was reduced by Resistance or taken at 0 Hit
    Points, or the order against other start-of-turn effects; the source prints
    none of them. ``suppressed_by`` is in :class:`DamageType` order and empty
    exactly when ``suppressed_turn`` is ``None``. That it sits on a creature is
    relational and checked by the representation validator.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.CREATURE_REGENERATION

    entry: str
    section: EntrySection
    subject: EntrySubject
    hit_points: int
    at: RecurrenceBoundary
    turn_of: TurnOwner
    minimum_hit_points: int | None
    suppressed_by: tuple[DamageType, ...]
    suppressed_turn: TurnWhich | None
    death_only_if_starts_turn_at_zero_without_regenerating: bool


class GrantAuthority(StrEnum):
    """Schema 34 (CRD Issue 15d C22): when a character's grant holds.

    ``STANDING`` holds whenever the grant is held, so a sheet may record it.
    ``CONDITIONAL`` holds only while the grant's own typed condition holds,
    judged at the moment it matters; never a recorded sheet number.
    ``REST_SELECTED`` holds for the option last selected on finishing one of
    the grant's rests; the selection is state, not a standing value."""

    STANDING = "standing"
    CONDITIONAL = "conditional"
    REST_SELECTED = "rest_selected"


class Illumination(StrEnum):
    """Schema 34 (CRD Issue 15d C22): a printed degree of light a condition
    names, as Boon of the Night Spirit prints its two: *"While within Dim Light
    or Darkness"*. Bright Light is printed nowhere as a condition here and is
    not admitted."""

    DIM_LIGHT = "dim_light"
    DARKNESS = "darkness"


@dataclass(frozen=True, kw_only=True)
class ChosenOption:
    """Schema 34 (CRD Issue 15d C22): the printed option ``option`` of the
    choice the component ``choice`` offers. A grant carrying one holds only for
    a character who made that choice: Dragonborn Damage Resistance is *"the
    damage type determined by your Draconic Ancestry trait"*, so each grant
    names ``character_origins.dragonborn/draconic_ancestry`` and its row
    (``black``). ``option`` is the printed name in lower snake case, which is
    how a sheet records the choice. That ``choice`` is a component of this
    release is relational and checked by the representation validator."""

    choice: ComponentReference
    option: str


@dataclass(frozen=True, kw_only=True)
class SpeedGrantFact:
    """Schema 34 (CRD Issue 15d C22): the subject has a **standing** ``mode``
    Speed of ``feet``, or (``equal_to_speed``) equal to its Speed, held for as
    long as it holds the granting species, lineage, feature or feat; for the
    option of ``chosen`` only, when set. Species: *"Speed: 30 feet"*. Wood Elf:
    *"Your Speed increases to 35 feet"* (walk 35, ``wood_elf``). Thief Climber:
    *"You gain a Climb Speed equal to your Speed"*.

    **Why not** :class:`CreatureSpeedFact`: that is what a stat block prints,
    and placing it on a character grant would let a reader of creature speeds
    take a species trait for a creature. **Why not**
    :class:`SpeedModificationFact`: it changes whatever Speed the subject has
    and states none. ``equal_to_speed`` is relational, not a number: the value
    follows the subject's current Speed. Exactly one of ``feet`` and
    ``equal_to_speed`` is stated, and a Speed equal to Speed is never Walk."""

    FAMILY: ClassVar[FactFamily] = FactFamily.SPEED_GRANT

    mode: MovementMode
    feet: int | None
    equal_to_speed: bool
    chosen: ChosenOption | None


@dataclass(frozen=True, kw_only=True)
class SpeedIncreaseFact:
    """Schema 34 (CRD Issue 15d C22): the subject's Speed increases by
    ``feet``, or by the ``feet_by_level`` row of its level in the feature's
    class, while it is not wearing armor of any of ``not_wearing`` and (when
    ``not_wielding_shield``) not wielding a Shield. **Conditional** on worn
    equipment, so judged when the subject moves and never folded into a
    recorded Speed. Fast Movement: *"Your speed increases by 10 feet while you
    aren't wearing Heavy armor."* Unarmored Movement: *"... while you aren't
    wearing armor or wielding a Shield. This bonus increases when you reach
    certain Monk levels, as shown on the Monk Features table."*

    The column rides on the fact, as Rage Damage's does
    (:attr:`AttackDamageBonusFact.bonus_by_level`), with ``bonus`` in feet.
    **Why not** :class:`SpeedModificationFact`: it has no increase and no
    equipment condition, and adding either would move an accepted family.
    Exactly one of ``feet`` and ``feet_by_level`` is stated; ``not_wearing`` is
    in :class:`ArmorCategory` order, each once."""

    FAMILY: ClassVar[FactFamily] = FactFamily.SPEED_INCREASE

    feet: int | None
    feet_by_level: tuple[LevelBonus, ...]
    not_wearing: tuple[ArmorCategory, ...]
    not_wielding_shield: bool


@dataclass(frozen=True, kw_only=True)
class DamageResponseGrantFact:
    """Schema 34 (CRD Issue 15d C22): a character's grant of a damage
    response, with the authority it holds under. The response, scope, type and
    exceptions read exactly as :class:`DamageResponseFact`'s.

    ``authority`` is the point of the family. :class:`DamageResponseFact` on a
    held feature cannot say whether it is standing: Rage's three Resistances
    hold only while raging. A sheet reader reads this family alone, so Rage is
    never credited as a standing grant.

    * ``STANDING``: Dwarven Resilience *"You have Resistance to Poison
      damage"*; Dragonborn and Fiendish Legacy, per ``chosen`` option.
    * ``CONDITIONAL``: Boon of the Night Spirit *"While within Dim Light or
      Darkness, you have Resistance to all damage except Psychic and
      Radiant"*: ``while_in`` [dim_light, darkness], the only condition this
      family states, and set exactly then.
    * ``REST_SELECTED``: Fiendish Resilience *"Choose one damage type, other
      than Force, whenever you finish a Short or Long Rest"*: one grant per
      option, ``selected_after`` its rests, set exactly then, with ``chosen``.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.DAMAGE_RESPONSE_GRANT

    response: DamageResponseKind
    scope: DamageScope
    damage_type: DamageType | None
    except_types: tuple[DamageType, ...]
    authority: GrantAuthority
    while_in: tuple[Illumination, ...]
    chosen: ChosenOption | None
    selected_after: tuple[RestKind, ...]


@dataclass(frozen=True, kw_only=True)
class ConditionSaveAdvantageFact:
    """Schema 34 (CRD Issue 15d C22): the subject has ``state`` on saving
    throws it makes to avoid or end ``condition``. Dwarven Resilience: *"You
    also have Advantage on saving throws you make to avoid or end the Poisoned
    condition."* Standing, as its grant is held.

    **Why not** :class:`AdvantageFact`: :class:`RollSpec` has no condition
    axis, and an advantage on saving throws with no ability reads as Advantage
    on every save. A separate family fails closed: no accepted reader of
    ``advantage`` sees it."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CONDITION_SAVE_ADVANTAGE

    state: AdvantageState
    condition: ConditionKind


@dataclass(frozen=True, kw_only=True)
class DamageTriggeredAttackFact:
    """Schema 35 (CRD Issue 15d C23): when the subject takes damage from a
    creature within ``from_creature_within_ft`` feet of it, the component's
    effect is a ``range_class`` attack against **that creature**, made with any
    one of ``made_with``. Berserker Retaliation: *"When you take damage from a
    creature that is within 5 feet of you, you can take a Reaction to make one
    melee attack against that creature, using a weapon or an Unarmed Strike."*

    **Beside the accepted Opportunity Attack shape**, not instead of it: the
    Reaction is ``action_economy`` and the one attack is ``action_allowance``
    (``attack_roll``, ``owning_effect``), exactly as
    ``glossary.opportunity_attacks`` types the same words. This family adds only
    what those cannot state: the trigger, melee, and the means. The target is
    the family's meaning, not a field. **What it deliberately does not state.**
    No sight or awareness (none is printed; the Opportunity Attack's *"a
    creature that you can see"* is that rule's own), no timing (the general
    Reaction rule), and nothing of the Unarmed Strike's own options. **Why not**
    :class:`ReactionProvocationFact`: it says whether an action provokes a named
    reaction, not what triggers this one.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.DAMAGE_TRIGGERED_ATTACK

    from_creature_within_ft: int
    range_class: RangeClass
    made_with: tuple[AttackMadeWith, ...]


@dataclass(frozen=True, kw_only=True)
class DieRerollFact:
    """Schema 35 (CRD Issue 15d C23): the subject may reroll a die it has just
    rolled, and (``must_use_new_roll``) must then use the new roll. With
    ``context``, the die is the d20 of a roll of that kind, rerollable only
    when it shows ``on_face`` (when set); without, it is any die of any roll.
    Halfling Luck: *"When you roll a 1 on the d20 of a D20 Test, you can reroll
    the die, and you must use the new roll."* Heroic Inspiration: *"you can
    expend it to reroll any die immediately after rolling it, and you must use
    the new roll."*

    **What a reroll costs** is beside it, not in it: Heroic Inspiration's is
    ``resource_expenditure``; Luck's is nothing. **What it deliberately does
    not state.** A reroll triggered by an outcome (*"If you fail a saving
    throw, you can reroll it"*) rerolls the roll, not a die just rolled, and is
    not this family. When a roll has Advantage or Disadvantage, which of its two
    d20s may be rerolled is :class:`AdvantageDieAlterationLimitFact`.
    ``on_face`` is stated only with ``context`` and is a d20 face.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.DIE_REROLL

    context: RollContext | None
    on_face: int | None
    must_use_new_roll: bool


@dataclass(frozen=True, kw_only=True)
class AdvantageDieAlterationLimitFact:
    """Schema 35 (CRD Issue 15d C23): when a roll has Advantage or Disadvantage
    and something lets the roller reroll or replace the d20, it reaches at most
    ``at_most_dice`` of the two dice, and (``roller_chooses``) the roller
    chooses which. *"When you have Advantage or Disadvantage and something in
    the game lets you reroll or replace the d20, you can reroll or replace only
    one die, not both. You choose which one."* (``Playing the Game``).

    Binds every roll, so it sits only on a general rule. Which dice a given
    reroll may reach is that reroll's own fact (:class:`DieRerollFact`).
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.ADVANTAGE_DIE_ALTERATION_LIMIT

    at_most_dice: int
    roller_chooses: bool


@dataclass(frozen=True, kw_only=True)
class AttackReachFact:
    """Schema 35 (CRD Issue 15d C23): the record's attack is a ``range_class``
    attack against a target within ``reach_feet`` feet of the attacker. The
    Unarmed Strike: *"a melee attack that involves you using your body to
    damage, grapple, or shove a target within 5 feet of you"*.

    **Why not** :class:`WeaponRangeClassFact`: that is a weapon's printed
    group, and the Unarmed Strike is printed as *"Instead of using a weapon"*;
    a reader of weapons must not find it. **Why not** :class:`AttackRollFact`:
    its bonus is a stat block's printed number. Sits only on a glossary rule,
    at most once per component."""

    FAMILY: ClassVar[FactFamily] = FactFamily.ATTACK_REACH

    range_class: RangeClass
    reach_feet: int


@dataclass(frozen=True, kw_only=True)
class EffectOptionChoiceFact:
    """Schema 35 (CRD Issue 15d C23): each time the record's effect is used,
    the user chooses exactly one of ``options``, each a sibling component of
    the same record, in printed order. The Unarmed Strike: *"Whenever you use
    your Unarmed Strike, choose one of the following options for its effect."*
    (Damage, Grapple, Shove).

    **Why not** :attr:`ComponentDraft.options`: the accepted record prints each
    option as its own component, with its own accepted facts and provenance,
    and folding them into one component would move them. This names them in
    place. That each option is a component of the record is relational and
    checked by the representation validator. Sits only on a glossary rule, at
    most once per component."""

    FAMILY: ClassVar[FactFamily] = FactFamily.EFFECT_OPTION_CHOICE

    options: tuple[str, ...]


@dataclass(frozen=True, kw_only=True)
class FormulaAttackFact:
    """Schema 35 (CRD Issue 15d C23): the user makes an attack roll against the
    target with a bonus of its ``attack_ability`` modifier, plus its
    Proficiency Bonus when ``adds_proficiency_bonus``; on a hit, the target
    takes ``damage_type`` damage equal to ``damage_base`` plus the user's
    ``damage_ability`` modifier. The Unarmed Strike's Damage option: *"You make
    an attack roll against the target. Your bonus to the roll equals your
    Strength modifier plus your Proficiency Bonus. On a hit, the target takes
    Bludgeoning damage equal to 1 plus your Strength modifier."*

    **Why not** :class:`DamageFact` with ``flat_amount``: the accepted damage
    roll rule does not add the ability modifier to a fixed amount (the
    Blowgun's), so ``1`` there would lose *"plus your Strength modifier"*.
    **Why not** a weapon's attack: the bonus here is printed, and needs no
    weapon proficiency. The formula is the whole attack; nothing else adds to
    it unless another rule says so. Sits only on a glossary rule, at most once
    per component."""

    FAMILY: ClassVar[FactFamily] = FactFamily.FORMULA_ATTACK

    attack_ability: AbilityScore
    adds_proficiency_bonus: bool
    damage_type: DamageType
    damage_base: int
    damage_ability: AbilityScore


@dataclass(frozen=True, kw_only=True)
class HeroicInspirationTurnGainFact:
    """Schema 36 (CRD Issue 15d C24): the subject may give itself Heroic
    Inspiration when it starts its turn without it, only ``during_combat``
    when so stated. Heroic Warrior: *"During combat, you can give yourself
    Heroic Inspiration whenever you start your turn without it."*

    **Why not** :class:`HeroicInspirationGainFact`: its ``on_finishing`` is a
    rest and is required; widening it would change an accepted family.
    *"without it"* is this trigger's own condition, not the limit's: the
    limit (:class:`HeroicInspirationLimitFact`) settles a gain while holding
    one, which this trigger never makes. Sits only on a class feature, at
    most once per component."""

    FAMILY: ClassVar[FactFamily] = FactFamily.HEROIC_INSPIRATION_TURN_GAIN

    during_combat: bool


@dataclass(frozen=True, kw_only=True)
class TurnStartHitPointRegainFact:
    """Schema 36 (CRD Issue 15d C24): at the start of each of its turns the
    subject regains ``base`` plus its ``adds_modifier`` modifier in Hit
    Points, if it is Bloodied (when ``while_bloodied``) and has at least
    ``minimum_hit_points``. Heroic Rally: *"At the start of each of your turns,
    you regain Hit Points equal to 5 plus your Constitution modifier if you are
    Bloodied and have at least 1 Hit Point."*

    **Why not** :class:`HealingFact`: it states dice or a flat amount, with no
    modifier term and no trigger. **Why not**
    :class:`CreatureRegenerationFact`: a stat block's fixed amount, with its
    suppression. Sits only on a class feature, at most once per component."""

    FAMILY: ClassVar[FactFamily] = FactFamily.TURN_START_HIT_POINT_REGAIN

    base: int
    adds_modifier: AbilityScore
    while_bloodied: bool
    minimum_hit_points: int


@dataclass(frozen=True, kw_only=True)
class AbilityCheckBonusFact:
    """Schema 36 (CRD Issue 15d C24): the subject's ``ability`` checks with any
    of ``skills`` gain a bonus equal to its ``modifier`` modifier, at least
    ``minimum``. Thaumaturge: *"a bonus to your Intelligence (Arcana or
    Religion) checks. The bonus equals your Wisdom modifier (minimum of
    +1)."*

    **Why not** :class:`CreatureSkillBonus`: a stat block's printed flat
    total. **Why not** :class:`DerivedQuantityFact`: a time quantity. Every
    skill is governed by ``ability`` and named once, in printed order. Sits
    only on a class feature, at most once per component."""

    FAMILY: ClassVar[FactFamily] = FactFamily.ABILITY_CHECK_BONUS

    ability: AbilityScore
    skills: tuple[Skill, ...]
    modifier: AbilityScore
    minimum: int


@dataclass(frozen=True, kw_only=True)
class FallDamageReductionFact:
    """Schema 36 (CRD Issue 15d C24): the damage the subject takes from a fall
    is reduced by ``reduced_by``. Slow Fall: *"reduce any damage you take from
    the fall by an amount equal to five times your Monk level."* The Reaction
    it is taken with is the accepted ``action_economy`` beside it.

    **Why not** :class:`DamageModificationFact`: a factor on Falling's own
    record (*"halved"*), not an amount another feature subtracts. Sits only on
    a class feature, at most once per component; that the class record is a
    class of this release is relational."""

    FAMILY: ClassVar[FactFamily] = FactFamily.FALL_DAMAGE_REDUCTION

    reduced_by: ClassLevelMultiple


@dataclass(frozen=True, kw_only=True)
class ZeroHitPointAlternativeFact:
    """Schema 36 (CRD Issue 15d C24): when the subject is reduced to 0 Hit
    Points but not killed outright, it may drop to ``hit_points`` instead. Orc
    Relentless Endurance: *"When you are reduced to 0 Hit Points but not killed
    outright, you can drop to 1 Hit Point instead."*

    **An option** (*"you can"*). *"Not killed outright"* defers to the
    Instant Death rules, their own facts. **Why not**
    :class:`ZeroHitPointSaveOptionFact`: a save against a DC while an effect is
    active. **Why not** :class:`ZeroHitPointSaveFact`: a stat block clause
    with a damage-plus DC. Its limit, where printed, is
    :class:`UsesUntilRestFact` beside it. Sits only on a species, class
    feature or feat."""

    FAMILY: ClassVar[FactFamily] = FactFamily.ZERO_HIT_POINT_ALTERNATIVE

    hit_points: int


@dataclass(frozen=True, kw_only=True)
class UsesUntilRestFact:
    """Schema 36 (CRD Issue 15d C24): the subject may use the component's
    effect ``uses`` times, then not again until it finishes one of
    ``regained_on_finishing``. Relentless Endurance: *"Once you use this
    trait, you can't do so again until you finish a Long Rest."*

    **Why not** :class:`FeatureUsesFact`: its count is a class table column.
    **Why not** :class:`UsageLimitRuleFact`: its kinds are the stat block
    notations. **Why not** :class:`ResourceRecoveryFact`: its
    ``resource_key`` is a bare string nothing resolves. ``regained_on_finishing``
    is non-empty and in :class:`RestKind` order. Sits only on a species, class
    feature or feat."""

    FAMILY: ClassVar[FactFamily] = FactFamily.USES_UNTIL_REST

    uses: int
    regained_on_finishing: tuple[RestKind, ...]


@dataclass(frozen=True, kw_only=True)
class KillTemporaryHitPointsFact:
    """Schema 36 (CRD Issue 15d C24): when the subject reduces an enemy to 0
    Hit Points, it gains Temporary Hit Points equal to its ``modifier``
    modifier plus ``plus_level``, at least ``minimum``; and the same when
    someone else reduces an enemy within ``also_others_within_ft`` feet of it
    (when set). Dark One's Blessing: *"When you reduce an enemy to 0 Hit
    Points, you gain Temporary Hit Points equal to your Charisma modifier plus
    your Warlock level (minimum of 1 Temporary Hit Point). You also gain this
    benefit if someone else reduces an enemy within 10 feet of you to 0 Hit
    Points."*

    **What it deliberately does not state.** Who is an enemy (the scene's),
    and keeping or replacing Temporary Hit Points already held (the general
    rule's). **Why not** :class:`HealingFact`: Temporary Hit Points are not
    healing. Sits only on a class feature, at most once per component; that
    the class record is a class of this release is relational."""

    FAMILY: ClassVar[FactFamily] = FactFamily.KILL_TEMPORARY_HIT_POINTS

    modifier: AbilityScore
    plus_level: ClassLevelMultiple
    minimum: int
    also_others_within_ft: int | None


@dataclass(frozen=True, kw_only=True)
class SlowedDescentFact:
    """Schema 36 (CRD Issue 15d C24): when the subject falls it descends
    ``feet_per_round`` feet per round and takes no damage from falling.
    Ring of Feather Falling: *"When you fall while wearing this ring, you
    descend 60 feet per round and take no damage from falling."*

    **No damage is the family's meaning**, as the printed sentence pairs
    the rate with it. Wearing and attunement are the item's, read where
    the sheet records them. **Why not** :class:`FallDamageReductionFact`:
    an amount a feature subtracts, taken with a Reaction. Sits only on a
    magic item, at most once per component."""

    FAMILY: ClassVar[FactFamily] = FactFamily.SLOWED_DESCENT

    feet_per_round: int


@dataclass(frozen=True, kw_only=True)
class HeroicInspirationAwardFact:
    """Schema 37 (CRD Issue 15d C25): the GameMaster can give the subject
    Heroic Inspiration. *"Your GM can give you Heroic Inspiration for a variety
    of reasons."* (``Playing the Game``).

    **What it deliberately does not state.** Whether and why to give it: the
    printed reasons (*"Typically, GMs award it when you do something
    particularly heroic, in character, or entertaining"*) are the GameMaster's
    latitude, kept as prose on the same component under its accepted
    ``gamemaster_latitude`` reason. Holding more than one is the limit's
    (:class:`HeroicInspirationLimitFact`). **Why not**
    :class:`HeroicInspirationGainFact`: a species trait's gain on finishing a
    rest, required; this gain has no trigger the code can observe. No field:
    the family is the whole claim. Sits only on a general rule, at most once
    per component."""

    FAMILY: ClassVar[FactFamily] = FactFamily.HEROIC_INSPIRATION_AWARD


@dataclass(frozen=True, kw_only=True)
class FeatureAuraFact:
    """Schema 37 (CRD Issue 15d C25): the holder radiates an aura in an
    ``emanation_ft``-foot Emanation that originates from it, inactive while
    the holder has ``inactive_while_holder_has``. Aura of Protection: *"You
    radiate a protective, unseeable aura in a 10-foot Emanation that originates
    from you. The aura is inactive while you have the Incapacitated
    condition."*

    What the aura does is its own facts beside it
    (:class:`AuraSaveBonusFact`, :class:`AuraBenefitExclusivityFact`) or on the
    features naming it (:class:`AuraSizeReplacementFact`,
    :class:`AuraConditionImmunityFact`). **Why not** :class:`ClauseAuraFact`:
    a stat block clause, addressed by entry and section. *"unseeable"* is not
    stated. Sits only on a class feature, at most once per component."""

    FAMILY: ClassVar[FactFamily] = FactFamily.FEATURE_AURA

    emanation_ft: int
    inactive_while_holder_has: ConditionKind


@dataclass(frozen=True, kw_only=True)
class AuraSaveBonusFact:
    """Schema 37 (CRD Issue 15d C25): the holder and its allies in the
    component's aura gain a bonus to saving throws equal to the holder's
    ``modifier`` modifier, at least ``minimum``. Aura of Protection: *"You and
    your allies in the aura gain a bonus to saving throws equal to your
    Charisma modifier (minimum bonus of +1)."*

    **Who is an ally** is the scene's. **Why not** :class:`AbilityCheckBonusFact`:
    checks, the subject's own modifier, and no aura. Sits only on a class
    feature, at most once per component, beside the ``feature_aura`` it is
    the benefit of."""

    FAMILY: ClassVar[FactFamily] = FactFamily.AURA_SAVE_BONUS

    modifier: AbilityScore
    minimum: int


@dataclass(frozen=True, kw_only=True)
class AuraBenefitExclusivityFact:
    """Schema 37 (CRD Issue 15d C25): a creature benefits from at most
    ``at_most`` auras of this feature at a time, and (``beneficiary_chooses``)
    the creature chooses which while in them. Aura of Protection: *"If another
    Paladin is present, a creature can benefit from only one Aura of Protection
    at a time; the creature chooses which aura while in them."*

    The choice is the beneficiary's, a decision point, not the holders'.
    **Why not** :class:`HeroicInspirationLimitFact`: a cap on a resource held.
    Sits only on a class feature, at most once per component, beside the
    ``feature_aura`` it limits."""

    FAMILY: ClassVar[FactFamily] = FactFamily.AURA_BENEFIT_EXCLUSIVITY

    at_most: int
    beneficiary_chooses: bool


@dataclass(frozen=True, kw_only=True)
class AuraSizeReplacementFact:
    """Schema 37 (CRD Issue 15d C25): for the holder of this feature, the aura
    whose ``feature_aura`` sits on ``of`` is an ``emanation_ft``-foot
    Emanation instead. Aura Expansion: *"Your Aura of Protection is now a
    30-foot Emanation."*

    Everything else of the aura stays its own. **Why not**
    :class:`EffectDurationReplacementFact`: a duration. That ``of`` holds a
    ``feature_aura`` on another class feature is relational and checked by
    the representation validator. Sits only on a class feature, at most once
    per component."""

    FAMILY: ClassVar[FactFamily] = FactFamily.AURA_SIZE_REPLACEMENT

    of: ComponentReference
    emanation_ft: int


@dataclass(frozen=True, kw_only=True)
class AuraConditionImmunityFact:
    """Schema 37 (CRD Issue 15d C25): the holder and its allies have Immunity
    to ``condition`` while in the aura whose ``feature_aura`` sits on
    ``aura``; and an ally that has ``condition`` when it enters that aura is
    unaffected by it while there. Aura of Courage: *"You and your allies have
    Immunity to the Frightened condition while in your Aura of Protection. If
    a Frightened ally enters the aura, that condition has no effect on that
    ally while there."*

    **The second sentence is part of the meaning**: the condition is not
    ended, only without effect while the ally is in the aura. The aura's
    reach and when it is inactive are the named aura's own. **Why not**
    :class:`ConditionEffectFact`: a standing immunity an accepted reader
    credits unconditionally. That ``aura`` holds a ``feature_aura`` on another
    class feature is relational. Sits only on a class feature, at most once per
    component."""

    FAMILY: ClassVar[FactFamily] = FactFamily.AURA_CONDITION_IMMUNITY

    condition: ConditionKind
    aura: ComponentReference


@dataclass(frozen=True, kw_only=True)
class ConditionImmunityWhileActiveFact:
    """Schema 37 (CRD Issue 15d C25): the subject has Immunity to each of
    ``conditions`` while the effect of ``while_active`` is active; and if it
    has one of them when it enters that effect, that condition ends on it.
    Mindless Rage: *"You have Immunity to the Charmed and Frightened conditions
    while your Rage is active. If you're Charmed or Frightened when you enter
    your Rage, the condition ends on you."*

    **The second sentence is part of the meaning**: entering the effect ends
    the condition, unlike an aura's. **Why not** :class:`ConditionEffectFact`:
    a standing immunity an accepted reader credits unconditionally.
    ``conditions`` is non-empty, in :class:`ConditionKind` order. That
    ``while_active`` names another class feature's component is relational.
    Sits only on a class feature, at most once per component."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CONDITION_IMMUNITY_WHILE_ACTIVE

    conditions: tuple[ConditionKind, ...]
    while_active: ComponentReference


@dataclass(frozen=True, kw_only=True)
class FightingStyleFeatFact:
    """Schema 38 (CRD Issue 15d C26): the feat is of the Fighting Style
    category and its prerequisite is the Fighting Style Feature. Archery:
    *"Fighting Style Feat (Prerequisite: Fighting Style Feature)"*.

    Which features are the Fighting Style Feature is the component's accepted
    reference resolution (Owner Decisions 2026-10-01), not restated here.
    **Why not** :class:`FeatPrerequisiteFact`: its category vocabulary has no
    Fighting Style member, and adding one would let the accepted generic feat
    reader admit these feats through its category branch. No field: the family
    is the whole claim. Sits only on a feat, at most once per component."""

    FAMILY: ClassVar[FactFamily] = FactFamily.FIGHTING_STYLE_FEAT


@dataclass(frozen=True, kw_only=True)
class WeaponAttackRollBonusFact:
    """Schema 38 (CRD Issue 15d C26): a ``bonus`` to attack rolls made with a
    weapon of ``range_class``. Archery: *"You gain a +2 bonus to attack rolls
    you make with Ranged weapons."*

    The weapon's range class decides, not how the attack is made: a thrown
    Melee weapon is no Ranged weapon. **Why not** :class:`AttackDamageBonusFact`:
    damage, not the attack roll. Sits only on a feat, at most once per
    component."""

    FAMILY: ClassVar[FactFamily] = FactFamily.WEAPON_ATTACK_ROLL_BONUS

    bonus: int
    range_class: RangeClass


@dataclass(frozen=True, kw_only=True)
class ArmoredArmorClassBonusFact:
    """Schema 38 (CRD Issue 15d C26): a ``bonus`` to Armor Class while the
    subject wears armor of a category in ``while_wearing``. Defense: *"While
    you're wearing Light, Medium, or Heavy armor, you gain a +1 bonus to Armor
    Class."*

    A Shield is not armor. **Why not** :class:`ShieldBonusFact`: a Shield's
    own bonus. ``while_wearing`` is non-empty, in :class:`ArmorCategory` order.
    Sits only on a feat, at most once per component."""

    FAMILY: ClassVar[FactFamily] = FactFamily.ARMORED_ARMOR_CLASS_BONUS

    bonus: int
    while_wearing: tuple[ArmorCategory, ...]


@dataclass(frozen=True, kw_only=True)
class DamageDieFloorFact:
    """Schema 38 (CRD Issue 15d C26): on the damage roll of an attack with a
    ``range_class`` weapon having a property in ``weapon_properties_any_of``
    (held with two hands where ``held_with_two_hands``), any damage die
    showing ``faces_at_most`` or less may be treated as ``treated_as``.
    Great Weapon Fighting: *"When you roll damage for an attack you make with a
    Melee weapon that you are holding with two hands, you can treat any 1 or 2
    on a damage die as a 3. The weapon must have the Two-Handed or Versatile
    property to gain this benefit."*

    ``optional`` is the printed *"can"*. **Why not** :class:`DieRerollFact`:
    a new roll, not a counted face. ``treated_as`` exceeds ``faces_at_most``;
    ``weapon_properties_any_of`` is non-empty, in :class:`WeaponProperty`
    order. Sits only on a feat, at most once per component."""

    FAMILY: ClassVar[FactFamily] = FactFamily.DAMAGE_DIE_FLOOR

    faces_at_most: int
    treated_as: int
    range_class: RangeClass
    held_with_two_hands: bool
    weapon_properties_any_of: tuple[WeaponProperty, ...]
    optional: bool


@dataclass(frozen=True, kw_only=True)
class ExtraAttackAbilityDamageFact:
    """Schema 38 (CRD Issue 15d C26): the extra attack stated by the
    ``light_extra_attack`` on ``of`` adds the attacker's ability modifier to
    its damage. Two-Weapon Fighting: *"When you make an extra attack as a
    result of using a weapon that has the Light property, you can add your
    ability modifier to the damage of that attack if you aren't already adding
    it to the damage."*

    It overrides that fact's ``ability_modifier_damage``; a negative modifier
    is already added, so it is never added twice. That ``of`` holds a
    ``light_extra_attack`` is relational. Sits only on a feat, at most once
    per component."""

    FAMILY: ClassVar[FactFamily] = FactFamily.EXTRA_ATTACK_ABILITY_DAMAGE

    of: ComponentReference


@dataclass(frozen=True, kw_only=True)
class FightingStyleFeatChoiceFact:
    """Schema 38 (CRD Issue 15d C26): the class feature grants ``count``
    Fighting Style feats of the character's choice at the levels of
    ``gain_levels``; where ``replaceable_on_class_level_gain``, whenever the
    character gains a level in that class it can replace the feat chosen
    through this feature with a different Fighting Style feat. Fighter: *"You
    have honed your martial prowess and gain a Fighting Style feat of your
    choice (see "Feats"). ... Whenever you gain a Fighter level, you can
    replace the feat you chose with a different Fighting Style feat."*

    The feats offered are those holding :class:`FightingStyleFeatFact`. A
    feat is taken once unless it says otherwise (``feats.md``), so a second
    style feature's feat differs. **Why not** :class:`FeatChoiceFact`: its
    category vocabulary has no Fighting Style member, and it states no
    replacement. Sits only on a class feature, at most once per component."""

    FAMILY: ClassVar[FactFamily] = FactFamily.FIGHTING_STYLE_FEAT_CHOICE

    count: int
    gain_levels: ProgressionReference
    replaceable_on_class_level_gain: bool


@dataclass(frozen=True, kw_only=True)
class FightingStyleCantripOptionFact:
    """Schema 38 (CRD Issue 15d C26): instead of the Fighting Style feat that
    ``instead_of``'s choice grants, the character learns ``cantrips`` cantrips
    of its choice from ``spell_list_of``'s spell list; they count as
    ``counts_as_spells_of``'s spells, with ``spellcasting_ability``; and where
    ``replace_one_on_class_level_gain``, whenever the character gains a level
    in that class it can replace one of them with another cantrip of the same
    list. Blessed Warrior: *"You learn two Cleric cantrips of your choice ...
    The chosen cantrips count as Paladin spells for you, and Charisma is your
    spellcasting ability for them. Whenever you gain a Paladin level, you can
    replace one of these cantrips with another Cleric cantrip."*

    The recommended cantrips are advice and stay prose. ``instead_of`` names
    another component of the same record holding a
    :class:`FightingStyleFeatChoiceFact`, and the two class keys name class
    records; both are relational. **Why not** a spellcasting family: no
    accepted family grants cantrips known. Sits only on a class feature, at
    most once per component."""

    FAMILY: ClassVar[FactFamily] = FactFamily.FIGHTING_STYLE_CANTRIP_OPTION

    instead_of: ComponentReference
    cantrips: int
    spell_list_of: str
    counts_as_spells_of: str
    spellcasting_ability: AbilityScore
    replace_one_on_class_level_gain: bool


@dataclass(frozen=True, kw_only=True)
class CreatureLimbSeveranceFact:
    """Schema 38 (CRD Issue 15d C26): if, ``at`` the end of a turn (any
    creature's where ``on_any_turn``), the creature is Bloodied (where
    ``requires_bloodied``) and took at least ``minimum_damage_during_turn``
    ``damage_type`` damage during that turn, ``limbs_per_trigger`` of its
    limbs are severed, each becoming a ``becomes`` creature (in its space
    where ``placed_in_source_space``); it has
    ``exhaustion_levels_per_missing_limb`` Exhaustion levels per missing limb,
    and (``regrows_on_next_hit_point_regain``) grows them back the next time
    it regains Hit Points. Troll: *"If the troll ends any turn Bloodied and
    took 15+ Slashing damage during that turn, one of the troll's limbs is
    severed, falls into the troll's space, and becomes a Troll Limb. The limb
    acts immediately after the troll's turn. The troll has 1 Exhaustion level
    for each missing limb, and it grows replacement limbs the next time it
    regains Hit Points."*

    **Not restated:** the entry's uses (its ``creature_entry_usage``, which
    must sit on the same component under the same ``entry`` and
    ``section``), the limb's turn (``created_creature_turn``) and the limb's
    statistics (the ``becomes`` record). **Why not**
    :class:`ConditionLevelFact`: a standing change with no trigger, count per
    limb or regrowth. ``becomes`` naming a creature record is relational.
    Sits only on a creature, at most once per component."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CREATURE_LIMB_SEVERANCE

    entry: str
    section: EntrySection
    at: RecurrenceBoundary
    on_any_turn: bool
    requires_bloodied: bool
    damage_type: DamageType
    minimum_damage_during_turn: int
    limbs_per_trigger: int
    becomes: str
    placed_in_source_space: bool
    exhaustion_levels_per_missing_limb: int
    regrows_on_next_hit_point_regain: bool


@dataclass(frozen=True, kw_only=True)
class CreatureHitArmorClassReactionFact:
    """Schema 39 (CRD Issue 15d C27): the creature's ``section`` Reaction
    ``entry``. When it is hit by a ``range_class`` attack roll (while holding a
    weapon, where ``requires_holding_weapon``), it adds ``armor_class_bonus``
    to its AC against that attack, possibly causing it to miss. Parry: *"Trigger:
    The knight is hit by a melee attack roll while holding a weapon. Response:
    The knight adds 2 to its AC against that attack, possibly causing it to
    miss."*

    **The holder is the target**: *"The knight is hit"*. That range is the
    family's meaning, not a field, as :class:`DamageTriggeredAttackFact`'s
    target is. The bonus is against that attack only, so hit is decided again
    with it. **What it deliberately does not state.** No timing (the general
    Reaction rule), no uses (none is printed; a printed usage would be the
    entry's ``creature_entry_usage``), and nothing about a natural 20 (the
    general attack-roll rule). **Why not** :class:`ArmoredArmorClassBonusFact`:
    a standing feat bonus while armor is worn, not a triggered Reaction. **Why
    not** :class:`CreatureRollModifierFact`: it states Advantage or
    Disadvantage, not a number. ``section`` is ``reaction``. Sits only on a
    creature, at most once per component."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CREATURE_HIT_ARMOR_CLASS_REACTION

    entry: str
    section: EntrySection
    range_class: RangeClass
    requires_holding_weapon: bool
    armor_class_bonus: int


@dataclass(frozen=True, kw_only=True)
class CreatureRollBonusReactionFact:
    """Schema 39 (CRD Issue 15d C27): the creature's ``section`` Reaction
    ``entry``. When it, or (where set) another creature within
    ``also_others_within_ft`` feet of it, makes a roll of a kind in ``rolls``,
    it adds ``bonus`` to that roll. Burst of Ingenuity: *"Trigger: The sphinx or
    another creature within 30 feet makes an ability check or a saving throw.
    Response: The sphinx adds 2 to the roll."*

    **Range** is the holder itself, and the others within
    ``also_others_within_ft`` when that is set, measured from the holder. That
    is the spelling :class:`KillTemporaryHitPointsFact` uses. No sight or
    awareness is printed, so none is stated. **What it deliberately does not
    state.** No timing (the general Reaction rule) and no uses: the printed
    *"(2/Day)"* is the entry's accepted ``creature_entry_usage``, which must sit
    on the same component under the same ``entry`` and ``section``. **Why not**
    :class:`CreatureRollModifierFact`: a standing Advantage or Disadvantage,
    not a triggered number. **Why not** :class:`AuraSaveBonusFact`: a standing
    aura on saves, with no Reaction and no checks. ``rolls`` is non-empty, in
    :class:`RollContext` order; ``section`` is ``reaction``. Sits only on a
    creature, at most once per component."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CREATURE_ROLL_BONUS_REACTION

    entry: str
    section: EntrySection
    rolls: tuple[RollContext, ...]
    also_others_within_ft: int | None
    bonus: int


@dataclass(frozen=True, kw_only=True)
class CreatureReactionAllowanceFact:
    """Schema 39 (CRD Issue 15d C27): the creature's ``section`` entry
    ``entry`` lets it take ``reactions_per_turn`` Reactions on every turn of
    combat. Reactive: *"The marilith can take one Reaction on every turn of
    combat."*

    It replaces, for this creature in combat, the general rule *"Once you take
    a Reaction, you can't take another one until the start of your next turn"*
    (Rules Glossary, Reaction). What each Reaction may be is unchanged. **Why
    not** :class:`ReactionProvocationFact`: it says whether an action provokes
    a named Reaction, not how many a creature has. The Hydra's Reactive Heads
    (extra Reactions *"used only for Opportunity Attacks"*, one per head) is a
    different rule and is not this family. ``section`` is ``trait``. Sits only
    on a creature, at most once per component."""

    FAMILY: ClassVar[FactFamily] = FactFamily.CREATURE_REACTION_ALLOWANCE

    entry: str
    section: EntrySection
    reactions_per_turn: int


@dataclass(frozen=True, kw_only=True)
class CheckAbilityOptionFact:
    """Schema 29 (CRD Issue 15d C17): an ability check using one of
    ``skills`` may be made as an ``ability`` check instead, while the effect
    of the ``while_active`` component is active. Primal Knowledge: *"while
    your Rage is active ... whenever you make an ability check using one of
    the following skills, you can make it as a Strength check even if it
    normally uses a different ability: Acrobatics, Intimidation, Perception,
    Stealth, or Survival."*

    An option, never a replacement: the check may still use its usual
    ability. Made with ``ability``, it is an ``ability`` check, so whatever
    applies to such checks applies to it. **Why not**
    :class:`AttackAbilityOptionFact`: that is a weapon property's choice for
    an attack and its damage, with no skill and no condition.

    ``skills`` is non-empty, held in alphabetical order (the accepted skill
    lists' canonical order) without a repeat, and names no skill ``ability``
    already governs (such an entry would state nothing). ``while_active``
    addresses the component whose effect must be active; it must resolve in
    the release, which the representation validator checks.

    **What it deliberately does not state.** The flavour sentence (*"your
    Strength represents primal power ..."*), and anything about proficiency:
    the skill's own proficiency still decides the Proficiency Bonus.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.CHECK_ABILITY_OPTION

    ability: AbilityScore
    skills: tuple[Skill, ...]
    while_active: ComponentReference


@dataclass(frozen=True)
class EffectTerminationFact:
    """The effect this component is about stops.

    ``ConditionEffectKind.REMOVES`` removes a *condition*, and a hazard is not
    one — using it for Burning would assert the removal of a condition named
    "burning" that ``ConditionKind`` does not have. This states termination of
    the owning effect instead, and carries no trigger: what ends it rides the
    component's ``applies_when`` or its governing prose, exactly as every other
    condition on a component does.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.EFFECT_TERMINATION

    scope: TerminationScope = TerminationScope.OWNING_EFFECT


@dataclass(frozen=True)
class SizeKeyedQuantityFact:
    """A requirement the source keys to the subject's own size.

    *"A creature requires an amount of water per day based on its size, as shown
    in the Water Needs per Day table."* The table is the rule's operand, so the
    rows are the fact rather than supporting decoration.

    **Not a size comparison.** :class:`SizeComparison` relates two creatures;
    this maps one creature's own size to a quantity, and has no second operand
    at all. Encoding six rows as six applicability-qualified components would
    multiply one rule into six and lose that the set is exhaustive.

    ``values`` is canonically ordered by the declaration order of
    :class:`CreatureSize` — the order the table prints — so two authorings of one
    table produce one fact key.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.SIZE_KEYED_QUANTITY

    quantity: RequiredQuantity
    period: TimePeriod
    values: tuple[SizeQuantity, ...] = ()


@dataclass(frozen=True)
class ConditionRemovalRestrictionFact:
    """This record's own condition levels cannot be removed until *until*.

    *"Exhaustion caused by dehydration can't be removed until the creature
    drinks the full amount of water required for a day."*

    **Locally scoped, never a cross-record edit.** ``cause_scoped`` is required
    to be ``True``: the restriction is a property of the levels *this record
    causes*, not an amendment to ``condition.exhaustion``'s own removal rule. A
    consumer composes the two at adjudication time, which is where cross-record
    composition belongs (ADR-005d Decision 11). Without that invariant this
    family would assert something about every level of the condition, which is
    exactly the cross-record modification the schema refuses to represent.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.CONDITION_REMOVAL_RESTRICTION

    condition: ConditionKind
    until: Applicability
    cause_scoped: bool = True


@dataclass(frozen=True)
class DamageModificationFact:
    """A stated change to a damage amount some other rule already stated.

    *"On a successful check, any damage resulting from the fall is halved."*
    :class:`DamageFact` states an amount; nothing modified one, and rewriting
    the dice to express the halving would change what the source printed.

    ``rounding`` is deliberately optional and is left unset where the source
    states none. Falling says only "halved"; the *Round Down* glossary entry
    states the rounding, and that entry is corpus content of its own. A fact
    must not claim provenance over a span its batch never accounted, so the
    projection records what *this* record says and a consumer composes the two.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.DAMAGE_MODIFICATION

    direction: DamageModDirection
    factor: Rational
    rounding: RoundingRule | None = None


@dataclass(frozen=True)
class DerivedQuantityFact:
    """A quantity the source derives from an ability modifier, with a floor.

    *"A creature can hold its breath for a number of minutes equal to 1 plus its
    Constitution modifier (minimum of 30 seconds)."* Nothing else in the union
    derives a value from a character statistic, so this clause had no home at
    all — ``DiceExpression`` and ``Rational`` are literals.

    The floor carries its own unit because the source states it in one:
    *minutes* for the derived value, *seconds* for the minimum. Collapsing them
    would require converting a stated value, which is a claim the source does
    not make.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.DERIVED_QUANTITY

    base: int
    modifier: AbilityScore
    unit: TimeUnit
    floor_amount: int | None = None
    floor_unit: TimeUnit | None = None


# ---------------------------------------------------------------------------
# Schema 6 families — CRD Issue 5d, batch actions-1
# ---------------------------------------------------------------------------
#
# Every family below is admitted under #137 contract 3: substantive source
# meaning the closed union cannot represent, for which no member of the closed
# irreducibility catalog is affirmatively true, so an honest prose-bound
# classification is unavailable and a typed family is what the contract asks
# for. Each states the record and clause forcing it.


@dataclass(frozen=True)
class ActionAllowanceFact:
    """An allowance of N of something, per a named scope.

    The inverse of :class:`ActionEconomyFact`, and the reason that family could
    not carry this: *consuming* an action and *being granted* one are opposite
    claims about the same slot. :class:`ActionRestrictionFact` is a third —
    a slot the subject may not use.

    **Exactly one of ``cost`` and ``activity``**, the shape
    :class:`SpellCastingTime` already uses for the same reason: an action, a
    Bonus Action and a Reaction are :class:`ActionCost` members, while an attack
    roll and a weapon change are not, and minting a second vocabulary spanning
    both would render identically to the first on the wire.

    *"On your turn, you can take one action."* (``Action``, p176) ·
    *"you can make one attack roll"* (``Attack``, p177) · *"You can either equip
    or unequip one weapon when you make an attack"* (``Attack``) · *"which lets
    you act by taking a Reaction before the start of your next turn"*
    (``Ready``, p186). Four records.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.ACTION_ALLOWANCE

    count: int
    per: AllowanceScope
    cost: ActionCost | None = None
    activity: GrantedActivity | None = None


@dataclass(frozen=True)
class MovementAllowanceFact:
    """A movement budget, measured by one of the subject's own speeds.

    *"you gain extra movement … The increase equals your Speed after applying
    any modifiers."* (``Dash``, p180) · *"you can use that speed instead of your
    Speed"* (``Dash``) · *"you choose to move up to your Speed"* (``Ready``,
    p186). Two records.

    Kept out of :class:`ActionAllowanceFact` because the quantity domains
    differ: a count of slots is an integer, and this is a quantity no integer
    can state.

    **Schema 11 adds the window, and the base allowance is this family.**
    *"On your turn, you can move a distance equal to your Speed or less."*
    (Movement and Position, p14) states a movement budget measured by the
    subject's own Speed, which is exactly what ``basis`` already means. The
    word *granted* in ``Dash``'s wording describes where the two accepted
    instances came from, not a restriction this family carries: ``Ready``'s
    *"move up to your Speed"* is already a ceiling rather than a compulsion,
    so *"or less"* and *"Or you can decide not to move"* are the same
    ceiling stated from the other end and claim this fact rather than
    inventing a zero-movement family beside it. What the base allowance adds
    that a granted one never stated is *when* the budget exists, and that is
    ``window``.

    ``window`` is omitted when unset — see :data:`_POST_SCHEMA_3_FIELDS` —
    so ``Dash``'s two accepted facts and ``Ready``'s keep the exact canonical
    form they were accepted with, and their fact keys, component keys and
    provenance coordinates do not move.

    Depletion is deliberately **not** here. A ceiling and the deduction that
    consumes it are two statements printed in two different sentences, and
    :class:`MovementDepletionFact` carries the second.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.MOVEMENT_ALLOWANCE

    basis: MovementAllowanceBasis
    window: MovementWindow | None = None


@dataclass(frozen=True)
class MovementInterleaveFact:
    """Movement already budgeted may be spent inside a repeated action.

    *"If you move on your turn and have a feature, such as Extra Attack, that
    gives you more than one attack as part of the Attack action, you can use
    some or all of that movement to move between those attacks."* (``Attack``,
    p177). The gating feature is contextual prose beside this; the permission
    itself is determinate and no catalog reason is true of it.

    Distinct from :class:`MovementPermissionFact`, which names a *locomotion
    mode* the subject may use and says nothing about when movement is spent.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.MOVEMENT_INTERLEAVE

    between: InterleavePoint


@dataclass(frozen=True)
class EffectDurationFact:
    """When a stated benefit or effect ends.

    A distinct axis from :class:`Recurrence`, which says how often something
    repeats, and from :class:`EffectTerminationFact`, which says *that* an
    effect ends without saying when. ``Dodge`` states an applicability and a
    duration at once, which is why the component's ``applies_when`` cannot carry
    this.

    *"until the start of your next turn"* (``Dodge`` p181, ``Help`` p182) ·
    *"for the current turn"* (``Dash`` p180) · *"for the rest of the current
    turn"* (``Disengage`` p181) · *"before the start of your next turn"* and
    *"up to the start of your next turn"* (``Ready`` pp186-187). Five records.

    ``whose`` follows :class:`Recurrence`'s rule exactly: required for a turn
    boundary, forbidden for the day boundary, and never an ally's — a turn
    belongs to a creature, a day does not, and this axis cannot address a third
    creature's clock.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.EFFECT_DURATION

    until: RecurrenceBoundary
    whose: RollActor | None = None


@dataclass(frozen=True)
class ReactionProvocationFact:
    """Whether a subject's action provokes another creature's named reaction.

    *"your movement doesn't provoke Opportunity Attacks"* (``Disengage``, p181).
    :class:`ActionRestrictionFact` states that *the subject* cannot use a slot,
    which is a different and false claim about this clause.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.REACTION_PROVOCATION

    reaction: TriggeredReaction
    provokes: bool


@dataclass(frozen=True)
class RetryRestrictionFact:
    """A repeat is barred until a stated clock runs out.

    *"On a failed check, you must wait 24 hours (or a duration set by the GM)
    before urging it in the same way again."* (``Influence``, p184).

    :class:`RecoveryTrigger` admits no elapsed-time member, and an
    ``ELAPSED_DURATION`` applicability says when a component *applies*, not that
    a repeat is barred until a clock runs. ``gamemaster_may_set_other`` records
    the source's own stated override of its own default rather than dropping it.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.RETRY_RESTRICTION

    amount: int
    unit: TimeUnit
    gamemaster_may_set_other: bool


@dataclass(frozen=True)
class RecurringActionRequirementFact:
    """An ongoing effect continues only while the subject keeps spending a slot.

    *"you must take the Magic action on each turn of that casting"* (``Magic``,
    p185). A ``START_OF_TURN`` :class:`Recurrence` would be **false** rather
    than lossy: it states that an effect fires at a turn boundary, not that the
    subject must spend an action each turn for the effect to continue at all.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.RECURRING_ACTION_REQUIREMENT

    cost: ActionCost
    per: TimeUnit


@dataclass(frozen=True)
class SustainedStateRequirementFact:
    """An ongoing effect continues only while the subject sustains a state.

    *"and you must maintain Concentration while you do so"* (``Magic``, p185) ·
    *"holding on to the spell's magic requires Concentration"* (``Ready``,
    p187). Two records.

    Kept a sibling of :class:`RecurringActionRequirementFact` rather than folded
    into it: one discriminator over two operand domains would have to refuse
    both cross combinations — an action sustained continuously, a state spent
    each turn — which is two families wearing one field.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.SUSTAINED_STATE_REQUIREMENT

    state: SustainedState


@dataclass(frozen=True)
class ResourceExpenditureFact:
    """A resource a rule states is, or explicitly is not, spent.

    *"the spell fails, but you don't expend a spell slot"* (``Magic``, p185) ·
    *"you cast it as normal (expending any resources used to cast it)"*
    (``Ready``, p187). Two records, and the source states both polarities, which
    is why ``expended`` is stated rather than implied by the fact's presence.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.RESOURCE_EXPENDITURE

    resource: ExpendableResource
    expended: bool


@dataclass(frozen=True)
class EquipmentChangeFact:
    """Equipping or unequipping a weapon, at a stated point around an attack.

    *"You can either equip or unequip one weapon when you make an attack as part
    of this action. You do so either before or after the attack."* (``Attack``,
    p177). Two stated binary axes over one permitted set.

    :class:`EquipmentDescriptorFact` is a price and a weight;
    :class:`WeaponPropertyFact` is a printed property. Neither states a change
    of what is held.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.EQUIPMENT_CHANGE

    change: EquipmentChange
    timing: AttackRelativeTiming


@dataclass(frozen=True)
class TriggeredResolutionFact:
    """When a granted, triggered effect resolves — and that taking it is optional.

    *"When the trigger occurs, you can either take your Reaction right after the
    trigger finishes or ignore the trigger."* (``Ready``, p187).

    ``optional`` is stated because the source states its own negative arm
    outright. A positive timing alone would assert *when* the reaction resolves
    while dropping that it may be declined.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.TRIGGERED_RESOLUTION

    timing: ResolutionTiming
    optional: bool


@dataclass(frozen=True)
class ActivationCostEligibilityFact:
    """Which things a mechanic reaches, by the activation cost they print.

    *"you cast a spell that has a casting time of an action"* (``Magic``, p185)
    · *"To be readied, a spell must have a casting time of an action"*
    (``Ready``, p187) · *"When an object requires an action for its use, you
    take the Utilize action."* (``Utilize``, p191). Three records.

    Substantive eligibility authority, not supporting prose and not contextual
    applicability: a spell's casting time is a printed, enumerable
    :class:`SpellDescriptorFact` field, so nothing here is unenumerable fiction.
    The clause *limits which things the mechanic applies to*, and that limit is
    the rule.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.ACTIVATION_COST_ELIGIBILITY

    subject: EligibilitySubject
    cost: ActionCost


@dataclass(frozen=True)
class DefaultAttitudeFact:
    """Which attitude applies when nothing else has been specified.

    *"Indifferent is the default attitude of a monster."* (``Indifferent``,
    p184). One instance in one section, and stated as such: this is a thinner
    family than :class:`MovementPermissionFact`, which is the thinnest one
    schema 6 and earlier admitted. Sibling count is evidence a reviewer weighs,
    not an admission gate — #137 contract 3 states the gate, and its
    prose-bound branch is unavailable here because no member of the closed
    irreducibility catalog is affirmatively true of this clause: it is not
    contextual, subjective, unbounded, delegated to the GM, an exception, or
    fiction-dependent.

    **A default, not a current state.** It says what holds *absent other
    specification*, which is why no existing family reaches it: an effect, a
    duration, an allowance, a roll and a state transition all describe
    something that has happened. Nothing here asserts that any particular
    monster is Indifferent now, and nothing adjudicates when the default is
    overridden — the source states neither, and inventing either would be the
    runtime rules engine ADR-005d Decision 4 forbids.

    **The attitude is stated rather than inferred from the record it sits on.**
    The record key ``attitude.indifferent`` and the value ``INDIFFERENT`` agree
    today, but reading the value off the key is the by-convention inference
    :class:`MovementTransportFact` refuses for the same reason: a consumer must
    not have to know a naming rule to read authority.

    **The scope is the declared vocabulary, not a field and not provenance.**
    :class:`Attitude` is declared as a monster's stance toward a player
    character, so ``DefaultAttitudeFact(attitude=INDIFFERENT)`` states a
    monster-scoped default in the typed contract itself. That is what both
    consumer views hand a reader and all they hand one: the typed view carries
    the member, and the GameMaster view carries it in ``structured_context``
    on a ``STRUCTURED`` component that resolves no prose and cites no span of
    its own — the fact entry there names the clause by span id, never as
    text. Provenance establishes which
    printed clauses the declared contract rests on — *"Indifferent is the
    default attitude of a monster."* (``Indifferent``, p184), at the closure
    *"A monster has a **starting** attitude toward a player character"*
    (``Attitude``, p177) — rather than carrying the scope to a consumer. A
    ``subject`` field would need a creature vocabulary the source gives no
    second member for, which is the generic escape hatch Decision 4 forbids; a
    later default over a different subject is a later succession's field, not
    a speculative one now.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.DEFAULT_ATTITUDE

    attitude: Attitude


@dataclass(frozen=True)
class AreaOriginFact:
    """What an area of effect's origin is, and how the area extends from it.

    The general rule and the six shape rules are one family because the source
    prints one rule and six restatements of it, not seven unrelated rules:
    *"An area of effect has a point of origin, a location from which the
    effect's energy erupts."* (``Area of Effect``, p176), then each shape's
    opening clause.

    **The general rule and the shape rules coexist rather than override.** The
    umbrella's fact states :attr:`origin` alone, because the umbrella states
    only that an origin exists and what it is; it names no extent and no
    placement, and the two nullable fields are that absence stated rather than
    filled in. ``Emanation``'s fact states ``CREATURE_OR_OBJECT``, which is the
    origin its own clause names. Nothing in this family marks either as
    superseding the other, because the source marks neither.

    **Placement qualifies an extent.** A fact may not state
    :attr:`placement` without :attr:`extent`: the placement clauses are
    subordinate phrases of the opening clause that states the extending, and a
    placement with nothing to place would be a shape this class does not print.

    **Declarative only.** ``STRAIGHT_LINES`` names what the source says the area
    does; it is not a traversal, a ray cast, or an instruction to compute one.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.AREA_ORIGIN

    origin: AreaOriginKind
    extent: AreaExtentPattern | None = None
    placement: AreaOriginPlacement | None = None


@dataclass(frozen=True)
class AreaDimensionRequirementFact:
    """The parameters the effect that creates this area must specify.

    *"The effect that creates a Cylinder specifies the radius of the Cylinder's
    base and the Cylinder's height."* — and five more like it.

    **Arity is meaning, and it varies.** ``Cone``, ``Cube``, ``Emanation`` and
    ``Sphere`` name one parameter; ``Cylinder`` and ``Line`` name two. A shape
    that required a fixed arity would have to invent a parameter for four of the
    six.

    **Source order, not sorted order.** ``DamageResponseFact.except_types``
    sorts because an unordered set of exceptions has no printed order to lose;
    here the source prints *"the radius of the Cylinder's base and the
    Cylinder's height"* and *"its length and width"* in an order, and sorting
    would silently reverse the first. Duplicates are still refused, because a
    parameter named twice is one requirement written twice.

    **Names only — no unit, no value, no default.** See :class:`AreaDimension`.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.AREA_DIMENSION_REQUIREMENT

    dimensions: tuple[AreaDimension, ...]


@dataclass(frozen=True)
class AreaOriginInclusionFact:
    """Whether this area's own origin is part of the area.

    Six clauses, two printed forms, and the creator's control is inside the
    excluded form rather than beside it — see :class:`AreaOriginInclusion`.

    Stated as a value rather than a boolean for the reason
    :class:`DefaultAttitudeFact` states: a ``bool`` would name neither the
    qualification nor which of the two printed sentences a record carries.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.AREA_ORIGIN_INCLUSION

    inclusion: AreaOriginInclusion


@dataclass(frozen=True)
class AreaWidthRelationFact:
    """A width the source relates to a distance, named rather than computed.

    ``Cone``'s second clause, and the only clause of its kind in the class. The
    relation is authority a consumer reads; this module does not evaluate it,
    and could not — the distances it would need arrive with the effect that
    creates the Cone, not with the Cone.

    Not :class:`DerivedQuantityFact`: that family derives a quantity from an
    *ability modifier* and carries a time unit, which is a different derivation
    over different inputs.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.AREA_WIDTH_RELATION

    relation: AreaWidthRelation


@dataclass(frozen=True)
class AreaOriginMovementFact:
    """An area that moves with its origin, and what stops it.

    *"An Emanation moves with the creature or object that is its origin unless
    it is an instantaneous or a stationary effect."*

    The positive rule is the family: a fact of this family says the area moves
    with its origin. :attr:`suspended_by_any_of` carries the printed exceptions,
    and its name carries the quantifier — the source joins them with *"or"*, so
    either one alone suspends the movement. Both are stated, because both are
    printed; a fact naming only one would be a different and weaker rule.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.AREA_ORIGIN_MOVEMENT

    suspended_by_any_of: tuple[AreaMovementSuspension, ...]


@dataclass(frozen=True)
class BlockedLineExclusionFact:
    """When a location inside the shape is nevertheless not in the area.

    Two clauses, one rule: *"If all straight lines extending from the point of
    origin to a location in the area of effect are blocked, that location isn't
    included in the area of effect."* and *"To block a line, an obstruction must
    provide Total Cover."* The second says what "blocked" means, so it is the
    threshold field of the same fact rather than a fact of its own.

    :attr:`blocking_cover` is typed as the whole :class:`CoverDegree`
    vocabulary, not pinned to ``TOTAL`` by an invariant. ``TOTAL`` is what this
    record carries because it is what the source prints; a fact carrying
    ``THREE_QUARTERS`` would be a different rule with a different payload and a
    different identity, which is exactly the property that makes the threshold
    reviewable rather than decorative. ``CoverDegree`` is an accepted schema-6
    vocabulary and is reused unchanged — no member is added, and ``Cover``
    itself stays an unresolved reference target for the batch that reads it.

    **Nothing here traces a line.** The rule is represented; deciding whether a
    particular location's lines are blocked needs a map, and a map is not
    mechanical authority (#137 "Out of scope").
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.BLOCKED_LINE_EXCLUSION

    blocked: BlockedLineQuantifier
    blocking_cover: CoverDegree


@dataclass(frozen=True)
class UnseenOriginRelocationFact:
    """Where an unseen point of origin actually comes into being.

    *"If the creator of an area of effect places it at an unseen point and an
    obstruction—such as a wall—is between the creator and that point, the point
    of origin comes into being on the near side of the obstruction."*

    **The conjunction is structural, and deliberately so.** Both conditions are
    required fields over their own vocabularies, so a fact stating one of them
    cannot be built: the *"and"* is enforced by the shape rather than by a
    combinator. It is not an :class:`Applicability` — ``ANY_OF`` is a flat
    disjunction that states, in its own words, "no nesting, no conjunction, no
    negation of a sub-term, no operators" — and it is not a two-entry tuple with
    an invariant demanding both entries, which would be a conjunction operator
    with exactly one legal operand set and therefore the general predicate
    language ADR-005d Decision 4 refuses.

    Each condition is a single-member vocabulary on the precedent
    :class:`AreaWidthRelation` cites. The result is a third stated value rather
    than the family's name.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.UNSEEN_ORIGIN_RELOCATION

    placement: UnseenPlacement
    obstruction: InterveningObstruction
    relocated_to: RelocatedOrigin


@dataclass(frozen=True)
class CoverDefensiveBonusFact:
    """What a degree of cover adds, and to what.

    *"Half Cover (+2 bonus to AC and Dexterity saving throws)"* and
    *"Three-Quarters Cover (+5 bonus to AC and Dexterity saving throws)"*
    (p179), printed again as the Cover table's *"Benefit to Target"* column
    (p15).

    **The conjunction is structural**, on the :class:`UnseenOriginRelocationFact`
    precedent. The rule is not "a bonus to AC" plus a separate "a bonus to
    Dexterity saving throws"; it is one bonus stated once for both, and a fact
    naming only one of them cannot be built because both are required fields
    over their own vocabularies. Two facts would double the rule; one field
    holding a list would make *"and"* a combinator with exactly one legal
    operand set, which ADR-005d Decision 4 refuses.

    :attr:`bonus` is a plain signed integer on the :attr:`AttackRollFact.to_hit_bonus`
    precedent, with no intrinsic range rule: the schema states that a degree
    carries a numeric bonus, and *which* number is what the reviewed proposal
    states and the identity covers.

    :attr:`to_saving_throw` is typed as the whole :class:`AbilityScore`
    vocabulary rather than pinned to ``DEXTERITY`` by an invariant, for the
    reason :attr:`BlockedLineExclusionFact.blocking_cover` gives: a fact naming
    another ability would be a different rule with a different payload and a
    different identity, which is what makes the field reviewable rather than
    decorative.

    **Total Cover has no row here.** Its benefit is a prohibition, not a bonus,
    and a nullable ``bonus`` would let a stated zero and an absent one hash
    alike — see :class:`CoverTargetingProhibitionFact`.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.COVER_DEFENSIVE_BONUS

    degree: CoverDegree
    bonus: int
    to_defense: CoverDefense
    to_saving_throw: AbilityScore


@dataclass(frozen=True)
class CoverTargetingProhibitionFact:
    """The benefit Total Cover gives, which is not a bonus.

    *"and Total Cover (can't be targeted directly)"* (p179), printed again as
    *"Can't be targeted directly"* in the table's *"Benefit to Target"* column
    (p15).

    Its own family rather than a nullable field on
    :class:`CoverDefensiveBonusFact`, because the two benefits are different
    kinds of statement: one adds a number to two defences, the other removes a
    target from being chosen. Merging them would need every field of both to be
    optional, and a payload with every field absent states nothing while
    canonicalising to something.

    :attr:`degree` is carried rather than implied by the family name, on
    :class:`RelocatedOrigin`'s rule that a consumer must not have to know a
    naming convention to read authority — and because a degree the source later
    prints with the same prohibition would need this fact, not a second family.

    **Nothing here refuses a target.** Executing an attack, resolving an effect
    and deciding whether a particular creature is behind Total Cover all need a
    scene, and a scene is not mechanical authority (#137 "Out of scope").
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.COVER_TARGETING_PROHIBITION

    degree: CoverDegree
    prohibits: TargetingProhibition


@dataclass(frozen=True)
class CoverProvisionFact:
    """What offers a degree of cover, and how much of the target it covers.

    The Cover table's *"Offered By"* column, one row per degree: *"Another
    creature or an object that covers at least half of the target"*, *"An object
    that covers at least three-quarters of the target"*, *"An object that covers
    the whole target"*.

    One fact per row rather than one per column: the offeror and the threshold
    are printed in a single clause and neither stands alone — *"an object"*
    without a threshold names no degree, and *"at least half"* without an
    offeror covers nothing. The asymmetry between the rows (a creature may offer
    Half Cover; only an object offers the other two) is therefore preserved by
    the rows themselves rather than asserted anywhere.

    **Nothing here measures coverage.** :class:`CoverageThreshold` names the
    printed threshold; deciding whether some obstacle covers at least half of
    some target needs a map (#137 "Out of scope").
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.COVER_PROVISION

    degree: CoverDegree
    offered_by: CoverOfferor
    coverage: CoverageThreshold


@dataclass(frozen=True)
class CoverBenefitOriginFact:
    """When cover helps at all, whatever its degree.

    *"A target can benefit from cover only when an attack or other effect
    originates on the opposite side of the cover."* (p15) — printed once, at the
    combat site only, and a precondition on every degree rather than a property
    of any one of them.

    No :attr:`degree` field, deliberately. The clause says *"cover"*, not a
    degree, and per-degree copies of it would be three statements where the
    source makes one. A reader asking whether Half Cover helps against an effect
    originating on the target's own side reads this fact, which is about all
    cover.

    The conjunction is structural, on the :class:`UnseenOriginRelocationFact`
    precedent: both the interaction the rule is about and the side it must come
    from are required fields over their own vocabularies.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.COVER_BENEFIT_ORIGIN

    interaction: CoveredInteraction
    requires_origin: BenefitOriginSide


@dataclass(frozen=True)
class CoverDegreeSelectionFact:
    """Which degree applies when a target is behind more than one.

    Printed twice, and the two printings are the same rule at different lengths:
    *"If behind more than one degree of cover, a target benefits only from the
    most protective degree."* (p179) and *"If a target is behind multiple
    sources of cover, only the most protective degree of cover applies; the
    degrees aren't added together."* (p15).

    **One fact, two authorities.** The longer printing states both halves and
    the shorter states the first; representing them as two facts would duplicate
    an effect the source states once, so the fuller statement is carried once
    and both spans claim it. That is a provenance arrangement, not a schema one:
    a component's provenance already admits many spans, and #137 contract 3
    requires the exact source coordinates of each.

    Both halves are required fields over their own vocabularies, so the rule
    cannot be stated as "most protective" without "not added together" — they
    are one printed sentence, joined by a semicolon.

    **No rank, and no selection performed.** See :class:`CoverDegreeSelection`
    for why no order over the three degrees is invented, and #137 "Out of scope"
    for why choosing a degree for a scene is not this module's job.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.COVER_DEGREE_SELECTION

    selects: CoverDegreeSelection
    combination: CoverDegreeCombination


# Schema 11, batch ``speed-1``. One family per distinct rule the two Speed
# sites print; see :class:`FactFamily` for the gate each is admitted on.
@dataclass(frozen=True)
class SpeedDefinitionFact:
    """What a Speed is.

    *"A creature has a Speed, which is the distance in feet the creature can
    cover when it moves on its turn."* (Rules Glossary > Speed, p188) — the
    definitional half of the entry, and the statement every accepted consumer
    of a Speed has been relying on without it being anywhere represented.

    **Two axes, both printed.** The unit reuses :class:`DistanceUnit`, minted
    at schema 5 for exactly this — a stated distance with the unit the page
    states — rather than a second foot vocabulary. The window is
    :class:`MovementWindow`.

    **No number.** A Speed's value is per creature and belongs to
    :class:`CreatureSpeedFact`, which states one in feet for a creature that
    has one. This states what the quantity *means*, which is why it carries no
    quantity at all.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.SPEED_DEFINITION

    unit: DistanceUnit
    window: MovementWindow


@dataclass(frozen=True)
class MovementDepletionFact:
    """A movement allowance is consumed as it is spent, and stops at an event.

    *"However you're moving with your Speed, you deduct the distance of each
    part of your move from it until it is used up or until you are done moving,
    whichever comes first."* (Movement and Position, p14).

    **Separate from the allowance.** :class:`MovementAllowanceFact` states a
    ceiling; this states that spending draws it down and names where the
    drawing-down stops. Conflating them would make an unspent allowance
    indistinguishable from an exhausted one.

    **One fact, both printed terminators.** The sentence names two and then
    resolves between them: *"whichever comes first"* is a statement about the
    pair, not about either one, so ``resolution`` has nothing to resolve unless
    ``until`` carries both. Splitting the sentence into one fact per terminator
    would make each half assert a race against an opponent it does not name.
    The tuple is the shape :class:`AreaOriginMovementFact` already uses for
    ``suspended_by_any_of``: a printed list whose members are alternatives to
    one another.

    **Nothing is deducted here.** *"the distance of each part of your move"* is
    what the deduction is computed from at runtime; no distance is represented,
    accumulated or compared (#137 "Out of scope").
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.MOVEMENT_DEPLETION

    #: Which of the subject's own speeds is drawn down. The page says *"moving
    #: with your Speed"*, and :class:`MovementAllowanceBasis` already names
    #: that basis without attaching a number to it.
    depletes: MovementAllowanceBasis
    #: Every terminator the sentence names, in printed order. The order is
    #: preserved rather than sorted because the page prints one, and
    #: ``resolution`` is what says the order does not decide the outcome.
    until: tuple[MovementDepletionTerminator, ...]
    resolution: MovementDepletionResolution


@dataclass(frozen=True)
class SpeedSelectionFact:
    """A permission over which of several speeds the subject uses.

    *"If you have more than one speed, choose which one to use when you move;
    you can switch between the speeds during your move."* (Speed, p188). One
    fact per printed permission.

    The *"If you have more than one speed"* protasis is a state of the
    creature, not a rule this fact restates: a creature with one speed has
    nothing to choose between, and the permission is vacuous rather than
    withheld.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.SPEED_SELECTION

    permits: SpeedSelection


@dataclass(frozen=True)
class SpeedSwitchLimitFact:
    """What switching speeds mid-move costs, and when it is forbidden.

    *"Whenever you switch, subtract the distance already moved from the new
    speed. The result determines how much farther you can move. If the result
    is 0 or less, you can't use the new speed during the current move."*
    (Speed, p188) — three sentences stating one procedure and its one negative
    outcome, so one fact carries them with a ``PRIMARY`` claim on each of the
    three spans.

    **The prohibition is a prohibition.** ``when_nonpositive`` says the new
    speed may not be used at all for the rest of the move, which is a stronger
    and different rule from a remaining distance clamped to zero.

    **Nothing subtracts.** ``accounting`` names the stated procedure; the
    subtraction, the comparison against zero and the resulting distance all
    happen at runtime in code that reads this (#137 "Out of scope", ADR-005d
    Decision 11).
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.SPEED_SWITCH_LIMIT

    accounting: SpeedSwitchAccounting
    when_nonpositive: SpeedSwitchOutcome


@dataclass(frozen=True)
class SpeedChangePropagationFact:
    """A change to Speed carries to the subject's special speeds.

    *"If an effect increases or decreases your Speed for a time, any special
    speed you have increases or decreases by an equal amount for the same
    duration."* (Changes to Your Speeds, p188).

    **Distinct from :class:`SpeedModificationFact`**, which states one effect's
    own change to a Speed. This states what happens to the subject's *other*
    speeds when any such change occurs, and no accepted modification fact says
    anything about them.

    **The two worked examples are evidence, not facts.** *"if your Speed is
    reduced to 0 and you have a Climb Speed, your Climb Speed is also reduced
    to 0"* and the halved Fly Speed that follows are instances of this rule,
    carried as ``CONTEXTUAL`` provenance on this fact. Representing them as
    facts would publish two special cases as though the page stated them
    independently, and would close :class:`SpeedPropagationScope` to the two
    modes the examples happen to use.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.SPEED_CHANGE_PROPAGATION

    to: SpeedPropagationScope
    magnitude: SpeedPropagationMagnitude
    duration: SpeedPropagationDuration


@dataclass(frozen=True)
class SpecialSpeedFact:
    """A named special speed, and the openness of the list naming it.

    *"Some creatures have special speeds, such as a Burrow Speed, Climb Speed,
    Fly Speed, or Swim Speed, each of which is defined in this glossary."*
    (Speed, p188). One fact per named speed.

    **The mode reuses :class:`MovementMode`.** A Burrow Speed and the burrow
    mode of movement are the same locomotion named twice, and a parallel
    vocabulary would let the two drift.

    **The list stays open.** ``listing`` records that each of the four is named
    inside a *"such as"* construction, so nothing here asserts that these are
    all the special speeds there are. That reading is what
    :attr:`MovementAllowanceBasis.OWN_SPECIAL_SPEED` already relies on.

    **A pointer is not a definition.** *"each of which is defined in this
    glossary"* makes each named speed a cross-reference this batch must emit
    and cannot resolve; that is a reference with its own provenance, not a
    field here.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.SPECIAL_SPEED

    mode: MovementMode
    listing: SpecialSpeedListing


@dataclass(frozen=True)
class MovementCompositionFact:
    """How a mode of movement may make up a move.

    *"These different modes of movement can be combined with your regular
    movement, or they can constitute your entire move."* (Movement and
    Position, p14). One fact per stated composition.

    Distinct from :class:`MovementPermissionFact`, which says *that* a mode may
    be used and nothing about how much of a move it may be.
    """

    FAMILY: ClassVar[FactFamily] = FactFamily.MOVEMENT_COMPOSITION

    composes: MovementComposition


MechanicalFact = (
    AbilityCheckFact
    | ActionEconomyFact
    | ActionRestrictionFact
    | AdvantageFact
    | AttackRollFact
    | AutomaticOutcomeFact
    | ConditionEffectFact
    | ConditionLevelFact
    | CriticalHitRuleFact
    | MovementCostFact
    | MovementPermissionFact
    | MovementTransportFact
    | QuantityMultiplierFact
    | SensoryCapabilityFact
    | TransformationFact
    | SpeedModificationFact
    | StateEffectFact
    | CreatureAbilityScoreFact
    | CreatureChallengeFact
    | CreatureDefenseFact
    | CreatureSpeedFact
    | DamageFact
    | DamageResponseFact
    | EquipmentDescriptorFact
    | HealingFact
    | ProficiencyBonusBandFact
    | ProgressionEntryFact
    | ResourceRecoveryFact
    | ScalingFact
    | SpellDescriptorFact
    | SpellListQualifierFact
    | SpellSlotProgressionFact
    | WeaponPropertyFact
    | ConditionRemovalRestrictionFact
    | DamageModificationFact
    | DerivedQuantityFact
    | EffectTerminationFact
    | SizeKeyedQuantityFact
    | ActionAllowanceFact
    | ActivationCostEligibilityFact
    | EffectDurationFact
    | EquipmentChangeFact
    | MovementAllowanceFact
    | MovementInterleaveFact
    | ReactionProvocationFact
    | RecurringActionRequirementFact
    | ResourceExpenditureFact
    | RetryRestrictionFact
    | SustainedStateRequirementFact
    | TriggeredResolutionFact
    | DefaultAttitudeFact
    | AreaOriginFact
    | AreaDimensionRequirementFact
    | AreaOriginInclusionFact
    | AreaWidthRelationFact
    | AreaOriginMovementFact
    | BlockedLineExclusionFact
    | UnseenOriginRelocationFact
    | CoverDefensiveBonusFact
    | CoverTargetingProhibitionFact
    | CoverProvisionFact
    | CoverBenefitOriginFact
    | CoverDegreeSelectionFact
    | SpeedDefinitionFact
    | MovementDepletionFact
    | SpeedSelectionFact
    | SpeedSwitchLimitFact
    | SpeedChangePropagationFact
    | SpecialSpeedFact
    | MovementCompositionFact
    | ProficiencyApplicationFact
    | ProficiencyBonusOperationLimitFact
    | ProficiencyBonusUseFact
    | WeaponCategoryFact
    | WeaponMasteryFact
    | CreatureAttackFact
    | CreatureSaveEffectFact
    | CreatureMultiattackFact
    | CreatureEntryUsageFact
    | CreatureEntryReferenceFact
    | CreatureObserverCheckFact
    | CreatureConditionGrantFact
    | CreatureSaveOverrideFact
    | CreatureSaveDamageOverrideFact
    | CreatureRollModifierFact
    | CreatureHitPointRegainProhibitionFact
    | CheckRequirementRemovalFact
    | ZeroHitPointSaveFact
    | CreatureSizeFact
    | CreatureConditionalDefenseFact
    | CreatureDefenseParameterizedFact
    | ClauseBranchFact
    | ClausePredicateFact
    | ClauseGrappleFact
    | ClauseConditionFact
    | ClauseTimedConditionFact
    | ClauseLinkedConditionFact
    | ClauseConditionUntilRepeatFact
    | ClauseConditionEndsFact
    | ClauseConditionEndsEarlyFact
    | ClauseEffectEndsFact
    | ClauseEffectLastsFact
    | ClauseRepeatSaveFact
    | ClauseRepeatSaveLimitFact
    | ClauseTemporaryImmunityFact
    | ClauseNestedSaveFact
    | ClauseNestedSaveTriggerFact
    | ClauseTimedSpeedChangeFact
    | ClauseTimedAcModifierFact
    | ClauseNextRollModifierFact
    | ClauseD20TestPenaltyDieFact
    | ClausePenaltyDieApplicationFact
    | ClauseRollModifierFact
    | ClauseDamageRollPenaltyFact
    | ClauseDamageBranchFact
    | ClauseChoiceTypedDamageFact
    | ClauseConditionalDamageFact
    | ClausePeriodicDamageFact
    | ClausePeriodicHitPointLossFact
    | ClauseHitPointRegainProhibitionFact
    | ClauseHitPointsSetFact
    | ClauseZeroHitPointOutcomeFact
    | ClauseNamedEffectFact
    | ClauseForcedMovementFact
    | ClauseFollowUpAttackFact
    | ClauseTargetingRestrictionFact
    | ClauseDamageQualificationFact
    | ClauseReturningWeaponFact
    | ClauseSaveSuccessFact
    | ClauseSaveTimingFact
    | ClauseSelfSavePredicateFact
    | ClauseSourceMovementFact
    | ClauseTriggerFact
    | ClauseRescueCheckFact
    | ClauseAreaOriginPointFact
    | ClauseAuraFact
    | WeaponRangeClassFact
    | AttackRollAbilityFact
    | NaturalRollOutcomeFact
    | InitiativeRollFact
    | DamageRollRuleFact
    | CriticalDamageFact
    | TemporaryHitPointAbsorptionFact
    | HitPointBoundFact
    | ZeroHitPointOutcomeFact
    | MassiveDamageFact
    | DeathSavingThrowFact
    | DeathSaveNaturalRollFact
    | DamageAtZeroHitPointsFact
    | StabilizationFact
    | StableStateFact
    | KnockoutAlternativeFact
    | RestDurationFact
    | AttackAbilityOptionFact
    | AbilityScoreRequirementFact
    | LightExtraAttackFact
    | AmmunitionPerActivationFact
    | RangeBandRuleFact
    | ReachExtensionFact
    | ThrownAttackFact
    | HandsRequiredFact
    | VersatileDamageFact
    | AmmunitionExpenditureFact
    | MasteryEffectFact
    | ToolEntryFact
    | ToolVariantsFact
    | ToolActivityFact
    | CreatureAttackNotationFact
    | CreatureSaveNotationFact
    | DamageNotationOptionFact
    | MultiattackRuleFact
    | UsageLimitRuleFact
    | LegendaryActionRuleFact
    | SpellAttackModifierFormulaFact
    | SpellSaveDcFormulaFact
    | SpellcastingAbilityFact
    | DifficultyBandFact
    | SkillProficiencyChoiceFact
    | MulticlassSkillProficiencyChoiceFact
    | SkillProficiencyGrantFact
    | SavingThrowProficiencyGrantFact
    | WeaponProficiencyGrantFact
    | ArmorTrainingGrantFact
    | ToolProficiencyGrantFact
    | ToolProficiencyChoiceFact
    | MulticlassProficiencyGrantFact
    | WeaponAndArmorGrantFact
    | WeaponMasteryChoiceFact
    | FeatPrerequisiteFact
    | FeatChoiceFact
    | FeatGrantFact
    | AbilityIncreaseChoiceFact
    | AbilityIncreaseRuleFact
    | ExpertiseRuleFact
    | ExpertiseChoiceFact
    | ArmorClassFormulaFact
    | ShieldBonusFact
    | BaseArmorClassFact
    | BaseArmorClassExclusivityFact
    | ArmorTrainingPenaltyFact
    | ShieldTrainingRequirementFact
    | AmmunitionSupplyFact
    | CreatureTypeFact
    | SummonedCreatureTypeFact
    | CreatureSkillsFact
    | CreatureInitiativeFact
    | CreatedCreatureTurnFact
    | HitPointDieFact
    | ClassHitPointsFact
    | LevelHitPointGainFact
    | HitPointMaximumIncreaseFact
    | MulticlassHitPointsFact
    | CharacterAdvancementRowFact
    | ClassPrimaryAbilityFact
    | MulticlassPrerequisiteFact
    | CreatureExperiencePointsFact
    | EffectLastsFact
    | CheckAbilityOptionFact
    | FeatureUsesFact
    | EffectEndsEarlyFact
    | EffectExtensionFact
    | EffectMaximumDurationFact
    | EffectEntryRestrictionFact
    | AttackDamageBonusFact
    | EffectProhibitionFact
    | RestStartRequirementFact
    | RestMinimumDurationFact
    | RestInterruptionFact
    | RestResumptionFact
    | RestActivityFact
    | RestAlternativeFact
    | HeroicInspirationGainFact
    | HeroicInspirationLimitFact
    | UnarmoredArmorClassFact
    | ZeroHitPointSaveOptionFact
    | FeatureUseRestorationFact
    | EffectDurationReplacementFact
    | EffectEndsEarlyReplacementFact
    | HitPointCeilingFact
    | CreatureRegenerationFact
    | SpeedGrantFact
    | SpeedIncreaseFact
    | DamageResponseGrantFact
    | ConditionSaveAdvantageFact
    | DamageTriggeredAttackFact
    | DieRerollFact
    | AdvantageDieAlterationLimitFact
    | AttackReachFact
    | EffectOptionChoiceFact
    | FormulaAttackFact
    | HeroicInspirationTurnGainFact
    | TurnStartHitPointRegainFact
    | AbilityCheckBonusFact
    | FallDamageReductionFact
    | ZeroHitPointAlternativeFact
    | UsesUntilRestFact
    | KillTemporaryHitPointsFact
    | SlowedDescentFact
    | HeroicInspirationAwardFact
    | FeatureAuraFact
    | AuraSaveBonusFact
    | AuraBenefitExclusivityFact
    | AuraSizeReplacementFact
    | AuraConditionImmunityFact
    | ConditionImmunityWhileActiveFact
    | FightingStyleFeatFact
    | WeaponAttackRollBonusFact
    | ArmoredArmorClassBonusFact
    | DamageDieFloorFact
    | ExtraAttackAbilityDamageFact
    | FightingStyleFeatChoiceFact
    | FightingStyleCantripOptionFact
    | CreatureLimbSeveranceFact
    | CreatureHitArmorClassReactionFact
    | CreatureRollBonusReactionFact
    | CreatureReactionAllowanceFact
)

_FACT_TYPES: dict[FactFamily, type] = {
    FactFamily.ABILITY_CHECK: AbilityCheckFact,
    FactFamily.ACTION_ECONOMY: ActionEconomyFact,
    FactFamily.ACTION_RESTRICTION: ActionRestrictionFact,
    FactFamily.ADVANTAGE: AdvantageFact,
    FactFamily.ATTACK_ROLL: AttackRollFact,
    FactFamily.AUTOMATIC_OUTCOME: AutomaticOutcomeFact,
    FactFamily.CONDITION_EFFECT: ConditionEffectFact,
    FactFamily.CRITICAL_HIT_RULE: CriticalHitRuleFact,
    FactFamily.CREATURE_ABILITY_SCORE: CreatureAbilityScoreFact,
    FactFamily.CREATURE_CHALLENGE: CreatureChallengeFact,
    FactFamily.CREATURE_DEFENSE: CreatureDefenseFact,
    FactFamily.CREATURE_SPEED: CreatureSpeedFact,
    FactFamily.DAMAGE: DamageFact,
    FactFamily.DAMAGE_RESPONSE: DamageResponseFact,
    FactFamily.EQUIPMENT_DESCRIPTOR: EquipmentDescriptorFact,
    FactFamily.HEALING: HealingFact,
    FactFamily.PROFICIENCY_APPLICATION: ProficiencyApplicationFact,
    FactFamily.PROFICIENCY_BONUS_BAND: ProficiencyBonusBandFact,
    FactFamily.PROFICIENCY_BONUS_OPERATION_LIMIT: (ProficiencyBonusOperationLimitFact),
    FactFamily.PROFICIENCY_BONUS_USE: ProficiencyBonusUseFact,
    FactFamily.PROGRESSION_ENTRY: ProgressionEntryFact,
    FactFamily.RESOURCE_RECOVERY: ResourceRecoveryFact,
    FactFamily.SCALING: ScalingFact,
    FactFamily.CONDITION_LEVEL: ConditionLevelFact,
    FactFamily.MOVEMENT_COST: MovementCostFact,
    FactFamily.MOVEMENT_PERMISSION: MovementPermissionFact,
    FactFamily.MOVEMENT_TRANSPORT: MovementTransportFact,
    FactFamily.QUANTITY_MULTIPLIER: QuantityMultiplierFact,
    FactFamily.SENSORY_CAPABILITY: SensoryCapabilityFact,
    FactFamily.TRANSFORMATION: TransformationFact,
    FactFamily.SPEED_MODIFICATION: SpeedModificationFact,
    FactFamily.SPELL_DESCRIPTOR: SpellDescriptorFact,
    FactFamily.SPELL_LIST_QUALIFIER: SpellListQualifierFact,
    FactFamily.SPELL_SLOT_PROGRESSION: SpellSlotProgressionFact,
    FactFamily.STATE_EFFECT: StateEffectFact,
    FactFamily.WEAPON_PROPERTY: WeaponPropertyFact,
    FactFamily.WEAPON_CATEGORY: WeaponCategoryFact,
    FactFamily.WEAPON_MASTERY: WeaponMasteryFact,
    FactFamily.CONDITION_REMOVAL_RESTRICTION: ConditionRemovalRestrictionFact,
    FactFamily.DAMAGE_MODIFICATION: DamageModificationFact,
    FactFamily.DERIVED_QUANTITY: DerivedQuantityFact,
    FactFamily.EFFECT_TERMINATION: EffectTerminationFact,
    FactFamily.SIZE_KEYED_QUANTITY: SizeKeyedQuantityFact,
    FactFamily.ACTION_ALLOWANCE: ActionAllowanceFact,
    FactFamily.ACTIVATION_COST_ELIGIBILITY: ActivationCostEligibilityFact,
    FactFamily.EFFECT_DURATION: EffectDurationFact,
    FactFamily.EQUIPMENT_CHANGE: EquipmentChangeFact,
    FactFamily.MOVEMENT_ALLOWANCE: MovementAllowanceFact,
    FactFamily.MOVEMENT_INTERLEAVE: MovementInterleaveFact,
    FactFamily.REACTION_PROVOCATION: ReactionProvocationFact,
    FactFamily.RECURRING_ACTION_REQUIREMENT: RecurringActionRequirementFact,
    FactFamily.RESOURCE_EXPENDITURE: ResourceExpenditureFact,
    FactFamily.RETRY_RESTRICTION: RetryRestrictionFact,
    FactFamily.SUSTAINED_STATE_REQUIREMENT: SustainedStateRequirementFact,
    FactFamily.TRIGGERED_RESOLUTION: TriggeredResolutionFact,
    FactFamily.DEFAULT_ATTITUDE: DefaultAttitudeFact,
    FactFamily.AREA_ORIGIN: AreaOriginFact,
    FactFamily.AREA_DIMENSION_REQUIREMENT: AreaDimensionRequirementFact,
    FactFamily.AREA_ORIGIN_INCLUSION: AreaOriginInclusionFact,
    FactFamily.AREA_WIDTH_RELATION: AreaWidthRelationFact,
    FactFamily.AREA_ORIGIN_MOVEMENT: AreaOriginMovementFact,
    FactFamily.BLOCKED_LINE_EXCLUSION: BlockedLineExclusionFact,
    FactFamily.UNSEEN_ORIGIN_RELOCATION: UnseenOriginRelocationFact,
    FactFamily.COVER_DEFENSIVE_BONUS: CoverDefensiveBonusFact,
    FactFamily.COVER_TARGETING_PROHIBITION: CoverTargetingProhibitionFact,
    FactFamily.COVER_PROVISION: CoverProvisionFact,
    FactFamily.COVER_BENEFIT_ORIGIN: CoverBenefitOriginFact,
    FactFamily.COVER_DEGREE_SELECTION: CoverDegreeSelectionFact,
    FactFamily.SPEED_DEFINITION: SpeedDefinitionFact,
    FactFamily.MOVEMENT_DEPLETION: MovementDepletionFact,
    FactFamily.SPEED_SELECTION: SpeedSelectionFact,
    FactFamily.SPEED_SWITCH_LIMIT: SpeedSwitchLimitFact,
    FactFamily.SPEED_CHANGE_PROPAGATION: SpeedChangePropagationFact,
    FactFamily.SPECIAL_SPEED: SpecialSpeedFact,
    FactFamily.MOVEMENT_COMPOSITION: MovementCompositionFact,
}


class UnknownFactFamilyError(TypeError):
    """Raised when a structure outside the closed union is offered as a fact."""


class MalformedFactPayloadError(ValueError):
    """Raised when a persisted payload cannot rebuild its declared family."""


# ---------------------------------------------------------------------------
# Intrinsic family invariants
# ---------------------------------------------------------------------------
#
# Class membership is not validity. A fact can belong to the closed union and
# still contradict its own declared contract, and such a fact would persist as
# mechanically unusable authority. Each family therefore declares its intrinsic
# invariants here, next to the family itself, so adding a family without
# thinking about its invariants is a visible omission rather than a silent one.
#
# Only constraints intrinsic to the declared fields belong here. Corpus-specific
# limits — the SRD's 0–9 spell levels, its 1–30 ability scores — are policy about
# a particular Rules Package, not properties of the type, and enforcing them here
# would make the union quietly SRD-only. Bounds below are limited to what the
# field's own meaning requires: an ordinal or magnitude cannot be negative, a
# semantic key cannot be blank, and a stated quantity cannot be zero or less.


# Shared primitive checks. Python's ``bool`` is a subclass of ``int``, so a bare
# ``isinstance(value, int)`` accepts ``True`` — and a string like ``"false"`` is
# truthy, so a mistyped Boolean silently inverts a rule downstream. Every
# integer check below therefore excludes ``bool`` explicitly, and no check ever
# coerces: ``"12"`` is not 12, ``1`` is not ``True``, and normalizing either
# would be inventing authority the source never stated.


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _int_field(value: object, field: str) -> list[str]:
    if not _is_int(value):
        return [f"{field} must be an integer, got {type(value).__name__}"]
    return []


def _optional_int_field(value: object, field: str) -> list[str]:
    if value is None:
        return []
    return _int_field(value, field)


def _bool_field(value: object, field: str) -> list[str]:
    if not isinstance(value, bool):
        return [f"{field} must be a boolean, got {type(value).__name__}"]
    return []


def _str_field(value: object, field: str) -> list[str]:
    if not isinstance(value, str) or isinstance(value, StrEnum):
        return [f"{field} must be a string, got {type(value).__name__}"]
    return []


def _enum_field(value: object, enum_cls: type[StrEnum], field: str) -> list[str]:
    """The field must hold the declared enum member, not a look-alike string.

    ``StrEnum`` members *are* strings, so a plain ``"wisdom"`` would satisfy a
    string check while carrying none of the enum's guarantees.
    """
    if not isinstance(value, enum_cls):
        # Type name only. A rejected member's ``value`` may be an overridden
        # property and its ``__repr__`` arbitrary, so rendering it here would
        # observe what this line refuses — the same reason
        # :func:`exact_type_violations` stopped doing it (#137 round 13).
        return [f"{field} must be {enum_cls.__name__}, got {type(value).__name__}"]
    return []


def _check_skill_context(skill: object, context: object, where: str) -> list[str]:
    """A printed skill qualifies an ability check, and nothing else — schema 5.

    The SRD prints a skill in parentheses after the ability of a *check* —
    *"a DC 15 Dexterity (Acrobatics) check"* — and never after a saving throw,
    an attack roll, Initiative, or the ``D20_TEST`` umbrella. Proficiency in a
    skill applies to the check it names; a save adds save proficiency instead,
    which is a different bonus from a different column of the sheet.

    **Shared, because two structures carry a skill.** :class:`AbilityCheckFact`
    states the roll a DC is set for and :class:`RollSpec` states the roll a
    modification applies to, and both gained a context axis at schema 5. One
    function is what stops them disagreeing about a combination — the asymmetry
    that kept this rule out of schema 5's first cut, since refusing it on one
    structure alone would have left the other admitting it.

    Deliberately silent about a non-:class:`Skill` value: that refusal belongs
    to :func:`_check_skill_pairing`, which owns the skill's own type and its
    governing ability, and reporting it twice would say one defect as two.
    """
    if skill is None or not isinstance(skill, Skill):
        return []
    if context is RollContext.ABILITY_CHECK:
        return []
    return [
        f"{where} states {skill.value} on a "
        f"{getattr(context, 'value', context)!r}; a skill qualifies an ability "
        "check, and a saving throw adds save proficiency rather than a skill"
    ]


def _check_skill_pairing(skill: object, ability: object, where: str) -> list[str]:
    """A printed skill must sit under the ability the Skills table gives it."""
    if skill is None:
        return []
    if not isinstance(skill, Skill):
        return [f"{skill!r} is not a declared Skill"]
    governing = SKILL_ABILITY[skill]
    if ability is not governing:
        return [
            f"{where} {skill.value} is governed by {governing.value}, "
            f"not {getattr(ability, 'value', ability)!r}"
        ]
    return []


def _check_alternatives(
    alternatives: object, ability: object, skill: object
) -> list[str]:
    """The complete closed choice this fact offers, or nothing.

    Empty means an ordinary ability check: the fact's own ``ability`` and
    ``skill`` are the whole claim. Non-empty means the fact states a *choice*,
    and the set is then **complete** — it includes the pair the fact carries
    rather than listing extras beside it. Falling prints *"a DC 15 Strength
    (Athletics) or Dexterity (Acrobatics) check"*: one DC, two equally-valid
    rolls, and the fact's declared pair is one of them.

    That completeness is what the reconciliation rules below enforce, and it is
    why they have to read the fact rather than the tuple alone (#137 round 6).
    A set that omitted the declared pair would describe a different choice than
    the one the fact claims; a set that named it twice would offer the same roll
    under two spellings; a member rolled in another context would not be an
    alternative to a check at all.

    Ordering and uniqueness stay as they were: authoring order must not reach
    the fact key, because two authorings of one set are one claim.
    """
    # The container first, and on its own: ``isinstance`` admitted a subclass,
    # and the element scan behind the ``or`` iterated it to find that out
    # (#137 round 11).
    if drift := exact_tuple_violations(alternatives, "alternatives"):
        return drift
    rolls = cast("tuple[RollSpec, ...]", alternatives)
    if any(type(r) is not RollSpec for r in rolls):
        return ["alternatives is not a tuple of roll specifications"]
    if not rolls:
        return []
    findings: list[str] = []
    if len(rolls) < 2:
        findings.append(
            "alternatives states one option; a choice of one is a single roll "
            "misdescribed"
        )
    for index, roll in enumerate(rolls):
        findings.extend(_check_rollspec(roll, f"alternatives[{index}]"))
        findings.extend(
            _check_skill_pairing(roll.skill, roll.ability, f"alternatives[{index}]")
        )
    if findings:
        return findings
    payloads = [canonical_bytes(_dataclass_payload(r)) for r in rolls]
    if payloads != sorted(payloads):
        findings.append("alternatives is not in canonical order")
    if len(set(payloads)) != len(payloads):
        findings.append("alternatives repeats a roll")

    for index, roll in enumerate(rolls):
        if roll.context is not RollContext.ABILITY_CHECK:
            findings.append(
                f"alternatives[{index}] is rolled as {roll.context.value}; a "
                "check offers alternative checks, and one DC does not govern "
                "two kinds of roll"
            )
    # The declared pair, exactly once. Matched on the ability and skill the
    # fact itself carries — the fact states no actor, so nothing here reads one.
    declared = sum(1 for r in rolls if (r.ability, r.skill) == (ability, skill))
    if declared != 1:
        named = "no member" if declared == 0 else f"{declared} members"
        findings.append(
            f"alternatives is the complete choice, and {named} states the "
            f"fact's own {getattr(ability, 'value', ability)!r}"
            f"/{getattr(skill, 'value', skill)!r} pair"
        )
    return findings


def _check_effect_termination(fact: EffectTerminationFact) -> list[str]:
    return _enum_field(fact.scope, TerminationScope, "scope")


def _check_size_keyed_quantity(fact: SizeKeyedQuantityFact) -> list[str]:
    findings = [
        *_enum_field(fact.quantity, RequiredQuantity, "quantity"),
        *_enum_field(fact.period, TimePeriod, "period"),
    ]
    if drift := exact_tuple_violations(fact.values, "values"):
        return [*findings, *drift]
    if any(type(v) is not SizeQuantity for v in fact.values):
        findings.append("values is not a tuple of size quantities")
    if findings:
        return findings
    if not fact.values:
        findings.append("a size-keyed requirement states no rows")
        return findings
    order = list(CreatureSize)
    seen: list[CreatureSize] = []
    for index, row in enumerate(fact.values):
        where = f"values[{index}]"
        findings.extend(_enum_field(row.size, CreatureSize, f"{where}.size"))
        findings.extend(_enum_field(row.unit, MeasureUnit, f"{where}.unit"))
        findings.extend(_check_rational(row.amount, f"{where}.amount"))
        seen.append(row.size)
    if findings:
        return findings
    if len(set(seen)) != len(seen):
        findings.append("values states one size twice")
    elif seen != sorted(seen, key=order.index):
        # Authoring order must not reach the fact key: two authorings of one
        # printed table are one claim.
        findings.append("values is not in CreatureSize declaration order")
    return findings


def _check_removal_restriction(fact: ConditionRemovalRestrictionFact) -> list[str]:
    findings = _enum_field(fact.condition, ConditionKind, "condition")
    if type(fact.cause_scoped) is not bool:
        findings.append("cause_scoped is not a boolean")
    if type(fact.until) is not Applicability:
        findings.append("until must be Applicability")
    if findings:
        return findings
    findings.extend(applicability_violations(fact.until))
    if not fact.cause_scoped:
        # The guard that keeps this family local. Unscoped, it would assert
        # something about every level of the condition — an edit to another
        # record's authority rather than a statement about this record's own.
        findings.append(
            "a removal restriction must be cause_scoped; unscoped it would "
            "restrict levels this record never caused"
        )
    return findings


def _check_damage_modification(fact: DamageModificationFact) -> list[str]:
    findings = [
        *_enum_field(fact.direction, DamageModDirection, "direction"),
        *_check_rational(fact.factor, "factor"),
    ]
    if fact.rounding is not None and not isinstance(fact.rounding, RoundingRule):
        findings.append(f"rounding {fact.rounding!r} is not a declared RoundingRule")
    if findings:
        return findings
    if fact.factor.numerator == 0:
        # Settled invariant: the factor is a *positive* Rational other than one.
        # ``_check_rational`` admits zero because a zero share is a real state
        # elsewhere; a zero *factor* is not a modification of an amount, it is
        # the amount's deletion, which this family cannot state.
        findings.append("a modification by zero states no factor")
    if fact.factor.numerator == fact.factor.denominator:
        findings.append("a modification by one changes nothing")
    reduces = fact.factor.numerator < fact.factor.denominator
    if reduces != (fact.direction is DamageModDirection.REDUCE):
        findings.append(
            f"direction {fact.direction.value} disagrees with factor "
            f"{fact.factor.numerator}/{fact.factor.denominator}"
        )
    return findings


def _check_derived_quantity(fact: DerivedQuantityFact) -> list[str]:
    findings = [
        *_enum_field(fact.modifier, AbilityScore, "modifier"),
        *_enum_field(fact.unit, TimeUnit, "unit"),
        *_optional_int_field(fact.floor_amount, "floor_amount"),
    ]
    if type(fact.base) is not int:
        findings.append("base is not an integer")
    if fact.floor_unit is not None and not isinstance(fact.floor_unit, TimeUnit):
        findings.append(f"floor_unit {fact.floor_unit!r} is not a declared TimeUnit")
    if findings:
        return findings
    if (fact.floor_amount is None) != (fact.floor_unit is None):
        findings.append("a floor states both an amount and a unit, or neither")
    return findings


#: The D20 Tests a DC-source fact may state. An attack roll has no DC source,
#: and neither ``INITIATIVE`` nor the ``D20_TEST`` umbrella names a single roll
#: a difficulty could be stated for.
_DC_ROLL_CONTEXTS: frozenset[RollContext] = frozenset(
    {RollContext.ABILITY_CHECK, RollContext.SAVING_THROW}
)


def _check_ability_check(fact: AbilityCheckFact) -> list[str]:
    """The DC-source contract, in the order its clauses depend on each other.

    Three passes, because each reads values the one before it admitted. Vocabulary
    first, so nothing downstream reads a value that is not a member; then the
    **context** rules, because at schema 5 the roll a DC is stated for decides
    what else the fact may carry; then the DC relationship, which is about
    ``dc_kind`` and ``dc_value`` alone.

    Putting the context rules ahead of the skill, alternatives and DC clauses is
    not cosmetic. A saving throw offering a choice of checks fails the
    alternatives *completeness* rule too, and reporting that first would name the
    symptom — "no member states the fact's own pair" — instead of the defect,
    which is that a saving throw offers no choice of checks at all.
    """
    vocabulary = [
        *_optional_enum_field(fact.ability, AbilityScore, "ability"),
        *_enum_field(fact.dc_kind, DcKind, "dc_kind"),
        *_enum_field(fact.context, RollContext, "context"),
        *_optional_enum_field(fact.dc_ability, AbilityScore, "dc_ability"),
        *_bool_field(fact.against_subject, "against_subject"),
    ]
    if vocabulary:
        return vocabulary

    findings: list[str] = []
    if fact.context not in _DC_ROLL_CONTEXTS:
        findings.append(
            "a DC source states an ability check or a saving throw, not a "
            f"{fact.context.value}"
        )
    elif fact.context is not RollContext.ABILITY_CHECK:
        # A saving throw carries neither of the two things a *check* may state.
        # ``_check_alternatives`` already refuses a member rolled as anything but
        # a check; this is the same rule for the fact that offers them, with the
        # halves swapped, and one DC does not govern two kinds of roll.
        findings.extend(_check_skill_context(fact.skill, fact.context, "skill"))
        if fact.alternatives:
            findings.append(
                f"a {fact.context.value} offers alternatives; a choice of "
                "ability checks belongs to an ability check, and one DC does "
                "not govern two kinds of roll"
            )
    if fact.ability is None:
        # Schema 6. Both are pairings with an ability that is not there, so
        # neither can be stated beside its absence. Reported before the pairing
        # and completeness rules below, which would otherwise name the symptom.
        if fact.skill is not None:
            findings.append(
                "an ability check stating no ability states a skill; a skill is "
                "a pairing with the ability that governs it"
            )
        if fact.alternatives:
            findings.append(
                "an ability check stating no ability offers alternatives; a "
                "closed choice of rolls is a choice between stated abilities"
            )
    if findings:
        return findings

    findings = [
        *_optional_int_field(fact.dc_value, "dc_value"),
        # Context admitted, so the pairing rule it never replaced runs here: a
        # skill under the wrong ability stays refused on its own terms.
        *_check_skill_pairing(fact.skill, fact.ability, "skill"),
        *_check_alternatives(fact.alternatives, fact.ability, fact.skill),
    ]
    if findings:
        # The DC relationship below reads dc_kind and dc_value; checking it
        # against mistyped values would report a second, misleading violation.
        return findings
    if fact.dc_kind in _DC_VALUE_KINDS:
        if fact.dc_value is None:
            findings.append(f"{fact.dc_kind.value} DC without a dc_value")
    elif fact.dc_value is not None:
        findings.append(
            f"{fact.dc_kind.value} DC carries dc_value {fact.dc_value}; the "
            "value comes from the named source, not from the fact"
        )
    if fact.dc_kind is DcKind.HIGHER_OF_FIXED_OR_TARGET_ABILITY_SCORE:
        if fact.dc_ability is None:
            findings.append(
                "a two-sided DC states no dc_ability; the score it yields to is "
                "half of what the source prints"
            )
    elif fact.dc_ability is not None:
        findings.append(
            f"{fact.dc_kind.value} DC carries dc_ability "
            f"{fact.dc_ability.value}, which it does not range over"
        )
    if fact.against_subject and fact.dc_kind is not DcKind.RECORDED_CHECK_TOTAL:
        # Restricted to the one DC source that states such a roll, so an absent
        # flag keeps exactly one reading and cannot become a free second
        # spelling of "the subject rolls".
        findings.append(
            f"a {fact.dc_kind.value} DC is stated against the subject; only a "
            "recorded check total states a DC for a roll made by someone else"
        )
    return findings


#: The DC sources that carry a printed number. Two since schema 6: a stated DC,
#: and a stated floor beside the statistic it yields to. Declared as a set rather
#: than as a comparison against ``FIXED`` so a third source carrying a number
#: must join the rule rather than fall through its ``else``.
_DC_VALUE_KINDS: frozenset[DcKind] = frozenset(
    {DcKind.FIXED, DcKind.HIGHER_OF_FIXED_OR_TARGET_ABILITY_SCORE}
)


def _check_creature_ability_score(fact: CreatureAbilityScoreFact) -> list[str]:
    findings = [
        *_enum_field(fact.ability, AbilityScore, "ability"),
        *_int_field(fact.score, "score"),
        *_optional_int_field(fact.modifier, "modifier"),
        *_optional_int_field(fact.save_modifier, "save_modifier"),
    ]
    if findings:
        return findings
    if fact.score < 0:
        findings.append(f"negative ability score {fact.score}")
    return findings


def _check_spell_descriptor(fact: SpellDescriptorFact) -> list[str]:
    findings = [
        *_int_field(fact.level, "level"),
        *_enum_field(fact.school, SpellSchool, "school"),
        *_bool_field(fact.ritual, "ritual"),
        *_bool_field(fact.concentration, "concentration"),
        *(
            []
            if fact.casting_time is None
            else _check_casting_time(fact.casting_time, "casting_time")
        ),
        *(
            []
            if fact.spell_range is None
            else _check_spell_range(fact.spell_range, "spell_range")
        ),
        *(
            []
            if fact.components is None
            else _check_components(fact.components, "components")
        ),
        *([] if fact.duration is None else _check_duration(fact.duration, "duration")),
    ]
    if findings:
        return findings
    if fact.level < 0:
        findings.append(f"negative spell level {fact.level}")
    # The descriptor's own ``concentration`` flag and the duration's are one
    # claim printed once. Two spellings that disagree is a contradiction, not a
    # value to pick between.
    if fact.duration is not None and fact.duration.concentration != fact.concentration:
        findings.append(
            f"concentration {fact.concentration} disagrees with duration's "
            f"{fact.duration.concentration}"
        )
    return findings


def _check_proficiency_bonus_band(fact: ProficiencyBonusBandFact) -> list[str]:
    findings = [
        *_int_field(fact.bonus, "bonus"),
        *_int_field(fact.maximum, "maximum"),
        *_optional_int_field(fact.minimum, "minimum"),
    ]
    if findings:
        return findings
    if fact.bonus < 1:
        findings.append(f"proficiency bonus {fact.bonus} adds nothing")
    if fact.maximum < 1:
        findings.append(f"band upper bound {fact.maximum} covers no level or CR")
    if fact.minimum is not None:
        # A band open below states no minimum. It does not state one nothing can
        # reach, which would read as a bound the source printed.
        if fact.minimum < 1:
            findings.append(
                f"band lower bound {fact.minimum} is below the first level or "
                "CR; a band open below states no minimum instead"
            )
        elif fact.minimum > fact.maximum:
            findings.append(f"band {fact.minimum}-{fact.maximum} runs backwards")
    return findings


def _check_proficiency_application(fact: ProficiencyApplicationFact) -> list[str]:
    findings = [
        *_enum_field(fact.proficiency, ProficiencyKind, "proficiency"),
        *_check_rollspec(fact.roll, "roll"),
    ]
    if findings:
        return findings
    # The four the section prints, each against the roll it names. A pairing
    # the source does not print -- a weapon proficiency on a saving throw --
    # is the umbrella sentence read as four rules instead of one, which is
    # exactly what this family exists to stop.
    expected = _PROFICIENCY_APPLICATION_ROLLS[fact.proficiency]
    if fact.roll.context is not expected:
        findings.append(
            f"a {fact.proficiency.value} proficiency is stated as applying to "
            f"{expected.value}, not {fact.roll.context.value}"
        )
    if fact.roll.actor is not RollActor.SUBJECT:
        findings.append(
            "a proficiency applies to the proficient creature's own roll; "
            f"this states {fact.roll.actor.value}"
        )
    if fact.roll.skill is not None:
        findings.append(
            "this states which skill the proficiency is in; which skills a "
            "creature has is character state, and which one is relevant is "
            "the GM's call"
        )
    if fact.roll.ability is not None:
        findings.append(
            "this names an ability; the source says saves that use a "
            "particular ability and never which"
        )
    return findings


#: Which roll each printed proficiency kind adds the bonus to. One row per
#: sentence the section prints, so a pairing nothing states cannot be authored.
_PROFICIENCY_APPLICATION_ROLLS: dict[ProficiencyKind, RollContext] = {
    ProficiencyKind.SKILL: RollContext.ABILITY_CHECK,
    ProficiencyKind.SAVING_THROW: RollContext.SAVING_THROW,
    ProficiencyKind.WEAPON: RollContext.ATTACK_ROLL,
    ProficiencyKind.TOOL: RollContext.ABILITY_CHECK,
}


def _check_proficiency_bonus_operation_limit(
    fact: ProficiencyBonusOperationLimitFact,
) -> list[str]:
    findings = [
        *_enum_field(fact.operation, ProficiencyBonusOperation, "operation"),
        *_int_field(fact.maximum_applications, "maximum_applications"),
        *_optional_enum_field(fact.precedes, ProficiencyBonusOperation, "precedes"),
    ]
    if findings:
        return findings
    if fact.maximum_applications < 1:
        findings.append(
            f"a limit of {fact.maximum_applications} applications forbids the "
            "operation outright; the source states how many times it may "
            "happen, not that it may not"
        )
    if fact.precedes is fact.operation:
        findings.append(f"{fact.operation.value} is stated as preceding itself")
    return findings


def _check_proficiency_bonus_use(fact: ProficiencyBonusUseFact) -> list[str]:
    # The vocabulary is the whole invariant: the sentence states two uses and
    # nothing about either of them beyond that it is one. A check that asked
    # for more here would be asking the fact to carry a formula the source
    # does not print.
    return _enum_field(fact.use, ProficiencyBonusUse, "use")


def _check_progression_entry(fact: ProgressionEntryFact) -> list[str]:
    findings = [
        *_int_field(fact.level, "level"),
        *_str_field(fact.entitlement_key, "entitlement_key"),
        *_optional_int_field(fact.quantity, "quantity"),
    ]
    if findings:
        return findings
    if fact.level < 0:
        findings.append(f"negative progression level {fact.level}")
    if not fact.entitlement_key.strip():
        findings.append("progression entry without an entitlement key")
    if fact.quantity is not None and fact.quantity < 1:
        findings.append(f"progression quantity {fact.quantity} grants nothing")
    return findings


# -- Value-object invariants ------------------------------------------------
#
# A value object is as closed as a family and gets the same treatment: the exact
# declared type, then its own contract. Checking them here rather than inside
# each family means damage, healing, and hit points cannot disagree about what
# makes a dice expression valid.


def _optional_enum_field(
    value: object, enum_cls: type[StrEnum], field: str
) -> list[str]:
    if value is None:
        return []
    return _enum_field(value, enum_cls, field)


#: Action-economy members that name no slot an obligation or an eligibility
#: threshold could be measured against. ``NONE`` is the explicit absence of a
#: cost and ``SPECIAL`` is a cost this vocabulary cannot name, so neither states
#: something a spell must have or an actor must spend.
_NO_SLOT_COSTS: frozenset[ActionCost] = frozenset({ActionCost.NONE, ActionCost.SPECIAL})

#: Time units at the scale an action obligation can actually recur on. An action
#: is taken inside a turn, so a longer unit names no schedule an actor could
#: meet and a shorter one names no moment at which an action is taken.
_ACTION_CADENCE_UNITS: frozenset[TimeUnit] = frozenset({TimeUnit.TURN, TimeUnit.ROUND})


def _turn_boundary_actor_violations(
    boundary: RecurrenceBoundary, whose: RollActor | None, noun: str
) -> list[str]:
    """The shared turn-boundary rule, stated once for the two shapes that hold it.

    :class:`Recurrence` and :class:`EffectDurationFact` both key a boundary to a
    creature's clock, and both must answer the same three questions: a turn
    belongs to a creature, a day does not, and — since schema 6 admitted
    :attr:`RollActor.ALLY` — a third creature's turn is not a clock either of
    these can address. Written once because a rule enforced in two places
    drifts; the ally case is exactly the drift this would otherwise have had,
    since widening the vocabulary silently widened both fields.
    """
    turn = boundary in (
        RecurrenceBoundary.START_OF_TURN,
        RecurrenceBoundary.END_OF_TURN,
    )
    if turn and whose is None:
        return [f"a turn-boundary {noun} states no whose; a turn belongs to a creature"]
    if not turn and whose is not None:
        return [
            f"a {boundary.value} {noun} carries whose, " "which it does not range over"
        ]
    if whose is not None and whose not in _SUBJECT_POLARITIES:
        return [
            f"a {noun} on {whose.value} names a clock this axis cannot address; "
            "a turn boundary runs on the subject's own turn or on that of "
            "whoever acts against the subject"
        ]
    return []


#: The two :class:`RollActor` members that name a clock a turn boundary can run
#: on. Declared as a set rather than as a pair of comparisons so a member added
#: later must be classified rather than silently admitted.
_SUBJECT_POLARITIES: frozenset[RollActor] = frozenset(
    {RollActor.SUBJECT, RollActor.AGAINST_SUBJECT}
)


def exact_type_violations(value: object, cls: type, field: str) -> list[str]:
    """The field must hold that exact closed type, or nothing.

    A subclass is refused, not accepted as a narrower case. Every closed
    structure here is identified by the payload its declared fields produce, so
    a subclass carrying an undeclared meaning-bearing field would canonicalize —
    and persist, and hash — identically to one asserting something else. A
    subclass may also redefine ``__eq__``, which would let it slip past the
    duplicate checks that use set membership.
    """
    if type(value) is not cls:
        # The type name, and deliberately not the value. ``repr`` on a rejected
        # object runs its ``__repr__`` — and on a frozen dataclass that reads
        # every declared field — so a refusal that rendered the value would be
        # observing the very object it refuses. That is the ordering rule this
        # helper exists to serve, applied to itself (#137 round 12).
        return [f"{field} must be {cls.__name__}, got {type(value).__name__}"]
    return []


def exact_tuple_violations(value: object, field: str) -> list[str]:
    """The field must hold an exact ``tuple``, checked before anything reads it.

    The container half of the closed-structure rule. :func:`exact_type_violations`
    states it for a declared *element*; this states it for the sequence that
    holds them, and it is a separate helper for one reason: it must not touch
    the value.

    A ``tuple`` subclass is a ``tuple``, so ``isinstance`` admits it. It can
    carry undeclared meaning-bearing state that no canonical payload emits — two
    facts asserting different authority then hash identically — and it can
    override ``__iter__``, so a validator and the serializer observe different
    contents from the same object. It can also override ``__hash__`` and
    ``__eq__``, which matters wherever a tuple is used as a key rather than as a
    collection.

    **Nothing about the value reaches the finding.** No iteration, no length, and
    deliberately no ``repr`` — unlike :func:`exact_type_violations`, which
    interpolates the value and is safe only because its callers have already
    established the container. A subclass may override ``__repr__`` too, and a
    refusal that renders the thing it is refusing has observed it. Only the type
    name is reported.
    """
    if type(value) is not tuple:
        return [f"{field} must be tuple, got {type(value).__name__}"]
    return []


def declared_tuple_fields(cls: type) -> tuple[str, ...]:
    """The tuple-valued fields *cls* declares, read from the dataclass itself.

    The inventory half of the container rule, derived rather than listed. A new
    authority dataclass — or a new tuple field on an existing one — joins the
    audited surface by being declared, which is the only way a hand-written list
    of nine field names would not have drifted the first time a tenth appeared.
    """
    if not is_dataclass(cls):
        return ()
    return tuple(f.name for f in fields(cls) if str(f.type).lower().startswith("tuple"))


def held_container_violations(value: object, tag: str) -> list[str]:
    """Every declared tuple field of one *admitted* authority value, checked exactly.

    Runs before any other reader of *value* — before its own invariants, before
    ``fact_key``, before the option-signature comparison, before canonicalization.
    That ordering is the whole point: several functions read a component's facts,
    and a container refused by one of them but reached by another has still been
    iterated. See :func:`exact_tuple_violations` for what a subclass can do.

    **The parent is admitted before its fields are read.** One structural
    admission order governs the whole closed surface:

        parent exact runtime type -> held-container exact runtime type ->
        child exact runtime type -> semantic observation

    An earlier revision resolved *value* through :func:`_declared_type` — which
    narrows a subclass to the base it extends — and then read its tuple fields
    with ``getattr``. That reversed the first two steps: a subclass overriding
    ``__getattribute__`` executed before ``fact_invariant_violations`` or
    ``applicability_violations`` had refused it (#137 round 12). Narrowing is
    right for the *serializer*, whose job is to emit only declared fields; it is
    wrong here, where the question is whether this object may be read at all.

    A value outside the closed declaration is therefore **not read and not
    reported here**. It is refused by the gate that owns it, in that gate's own
    words — ``fact_invariant_violations`` for a fact family,
    ``applicability_violations`` for an applicability, ``exact_type_violations``
    for a top-level element — each of which establishes the exact type before it
    reads anything. Reporting it here as well would be a second spelling of a
    refusal that already exists, and the two could drift.
    """
    if type(value) not in _admitted_structures():
        return []
    # An optional sequence (schema 20's ``for_weapons``) may be unset; when set
    # it is held to the same exact-tuple rule.
    optional = {
        f.name for f in fields(cast(Any, type(value))) if str(f.type).endswith("| None")
    }
    return [
        v
        for name in declared_tuple_fields(type(value))
        if not (name in optional and getattr(value, name) is None)
        for v in exact_tuple_violations(getattr(value, name), f"{tag}: {name}")
    ]


def _admitted_structures() -> frozenset[type]:
    """Every closed structure the generic structural walker may read.

    The closed value objects and fact families, the top-level element types, and
    the draft itself — every surface whose exact runtime type some gate
    establishes. Derived from the same tables the serializer and the top-level
    walker read, so a new declared structure joins by being declared.

    ``RepresentationDraft`` is a member and must stay one: it is the root every
    generic walk starts from, so omitting it would not tighten anything — it
    would silently stop the walk at the first step and turn every rule below
    into a no-op.
    """
    return (
        frozenset(_CLOSED_TYPES)
        | frozenset(_DRAFT_ELEMENT_TYPES.values())
        | {RepresentationDraft}
    )


#: The name this rule has had since the fact-family validators; kept so the
#: many internal call sites read unchanged.
_vo_field = exact_type_violations


def _check_dice(value: object, field: str) -> list[str]:
    if findings := _vo_field(value, DiceExpression, field):
        return findings
    dice = cast(DiceExpression, value)
    findings = [
        *_int_field(dice.count, f"{field}.count"),
        *_enum_field(dice.die, DieSize, f"{field}.die"),
        *_int_field(dice.modifier, f"{field}.modifier"),
    ]
    if findings:
        return findings
    if dice.count < 1:
        findings.append(f"{field}.count {dice.count} rolls no dice")
    return findings


def _check_optional_dice(value: object, field: str) -> list[str]:
    return [] if value is None else _check_dice(value, field)


def _check_rational(value: object, field: str) -> list[str]:
    if findings := _vo_field(value, Rational, field):
        return findings
    r = cast(Rational, value)
    findings = [
        *_int_field(r.numerator, f"{field}.numerator"),
        *_int_field(r.denominator, f"{field}.denominator"),
    ]
    if findings:
        return findings
    if r.denominator <= 0:
        findings.append(f"{field}.denominator {r.denominator} is not positive")
    if r.numerator < 0:
        findings.append(f"{field}.numerator {r.numerator} is negative")
    return findings


def _check_optional_rational(value: object, field: str) -> list[str]:
    return [] if value is None else _check_rational(value, field)


#: The bases a damage interval may measure. Restricted rather than open to the
#: whole vocabulary: a spell-slot level is not a distance, and pairing one with
#: a distance unit would state an interval nothing can measure.
_INTERVAL_BASES: frozenset[ScalingBasis] = frozenset({ScalingBasis.DISTANCE_FALLEN})


def _check_damage_interval(value: object, field: str) -> list[str]:
    """Invariants of the shared damage-interval shape."""
    if findings := _vo_field(value, DamageInterval, field):
        return findings
    interval = cast(DamageInterval, value)
    findings = [
        *_enum_field(interval.basis, ScalingBasis, f"{field}.basis"),
        *_enum_field(interval.unit, DistanceUnit, f"{field}.unit"),
        *_int_field(interval.amount, f"{field}.amount"),
    ]
    if findings:
        return findings
    if interval.basis not in _INTERVAL_BASES:
        findings.append(
            f"{field}.basis {interval.basis.value} is not a distance a damage "
            "interval can be measured over"
        )
    if interval.amount < 1:
        # A zero-length interval repeats without advancing, which is not a
        # quantity of damage but an unbounded one.
        findings.append(f"{field}.amount {interval.amount} is not an interval")
    return findings


def _check_optional_damage_interval(value: object, field: str) -> list[str]:
    return [] if value is None else _check_damage_interval(value, field)


def _check_consumption_band(value: object, field: str) -> list[str]:
    """Invariants of the shared consumption-band shape.

    A band that states no bound states nothing, and a band whose bounds cross
    states an impossible state. Both are refused rather than interpreted, on the
    same standard every other closed shape here is held to.
    """
    if findings := _vo_field(value, ConsumptionBand, field):
        return findings
    band = cast(ConsumptionBand, value)
    findings = [
        *_enum_field(band.quantity, RequiredQuantity, f"{field}.quantity"),
        *_enum_field(band.period, TimePeriod, f"{field}.period"),
        *_check_optional_rational(band.lower, f"{field}.lower"),
        *_check_optional_rational(band.upper, f"{field}.upper"),
        *_optional_int_field(band.sustained_at_least, f"{field}.sustained_at_least"),
    ]
    for name in ("lower_inclusive", "upper_inclusive"):
        if type(getattr(band, name)) is not bool:
            findings.append(f"{field}.{name} is not a boolean")
    if band.sustained_unit is not None and not isinstance(
        band.sustained_unit, TimeUnit
    ):
        findings.append(
            f"{field}.sustained_unit {band.sustained_unit!r} is not a declared TimeUnit"
        )
    if findings:
        return findings

    if band.lower is None and band.upper is None:
        findings.append(f"{field} states no bound, so it tests nothing")
    for bound, inclusive in (
        ("lower", band.lower_inclusive),
        ("upper", band.upper_inclusive),
    ):
        # An inclusivity for a bound that is not there is a claim about an edge
        # the band does not have.
        if getattr(band, bound) is None and inclusive:
            findings.append(f"{field}.{bound}_inclusive states an absent {bound} bound")
    if band.lower is not None and band.upper is not None:
        low = band.lower.numerator * band.upper.denominator
        high = band.upper.numerator * band.lower.denominator
        if low > high:
            findings.append(
                f"{field}.lower is above its upper bound, so no share is inside"
            )
        elif low == high and not (band.lower_inclusive and band.upper_inclusive):
            # "eats nothing" is the point band 0..0; an exclusive edge on a
            # point excludes the only share it names.
            findings.append(
                f"{field} names one share but excludes it, so no share is inside"
            )
    if (band.sustained_at_least is None) != (band.sustained_unit is None):
        findings.append(
            f"{field} states a sustained duration with both an amount and a "
            "unit, or neither"
        )
    elif band.sustained_at_least is not None and band.sustained_at_least < 1:
        findings.append(
            f"{field}.sustained_at_least {band.sustained_at_least} is not a duration"
        )
    return findings


def _check_casting_time_threshold(value: object, field: str) -> list[str]:
    """Invariants of the casting-time threshold shape.

    A threshold that reaches every timed casting states nothing, and one stated
    in a cadence of the initiative cycle names no unit the source prints a
    casting time in. Both are refused rather than interpreted.
    """
    if findings := _vo_field(value, CastingTimeThreshold, field):
        return findings
    threshold = cast(CastingTimeThreshold, value)
    findings = [
        *_int_field(threshold.at_least_amount, f"{field}.at_least_amount"),
        *_enum_field(threshold.at_least_unit, TimeUnit, f"{field}.at_least_unit"),
    ]
    if findings:
        return findings
    if threshold.at_least_amount < 1:
        findings.append(
            f"{field}.at_least_amount {threshold.at_least_amount} is not a "
            "duration, so the threshold reaches every timed casting"
        )
    if threshold.at_least_unit not in _THRESHOLD_UNITS:
        findings.append(
            f"{field}.at_least_unit {threshold.at_least_unit.value} is a cadence "
            "of the initiative cycle, not a unit a casting time is printed in"
        )
    return findings


def _check_money(value: object, field: str) -> list[str]:
    if findings := _vo_field(value, Money, field):
        return findings
    money = cast(Money, value)
    findings = [
        *_int_field(money.amount, f"{field}.amount"),
        *_enum_field(money.currency, Currency, f"{field}.currency"),
    ]
    if findings:
        return findings
    if money.amount < 0:
        findings.append(f"{field}.amount {money.amount} is negative")
    return findings


def _check_casting_time(value: object, field: str) -> list[str]:
    if findings := _vo_field(value, SpellCastingTime, field):
        return findings
    ct = cast(SpellCastingTime, value)
    findings = [
        *_optional_enum_field(ct.cost, ActionCost, f"{field}.cost"),
        *_optional_int_field(ct.amount, f"{field}.amount"),
        *_optional_enum_field(ct.unit, TimeUnit, f"{field}.unit"),
    ]
    if findings:
        return findings
    elapsed = ct.amount is not None or ct.unit is not None
    if (ct.cost is None) == (not elapsed):
        findings.append(
            f"{field}: state exactly one of an action cost or an elapsed time"
        )
    if elapsed and (ct.amount is None or ct.unit is None):
        findings.append(f"{field}: an elapsed casting time needs both amount and unit")
    if ct.amount is not None and ct.amount < 1:
        findings.append(f"{field}.amount {ct.amount} is not a duration")
    return findings


def _check_spell_range(value: object, field: str) -> list[str]:
    if findings := _vo_field(value, SpellRange, field):
        return findings
    rng = cast(SpellRange, value)
    findings = [
        *_enum_field(rng.kind, RangeKind, f"{field}.kind"),
        *_optional_int_field(rng.feet, f"{field}.feet"),
    ]
    if findings:
        return findings
    if rng.kind is RangeKind.RANGED:
        if rng.feet is None:
            findings.append(f"{field}: a ranged spell states a distance")
        elif rng.feet < 1:
            findings.append(f"{field}.feet {rng.feet} is not a distance")
    elif rng.feet is not None:
        findings.append(
            f"{field}: {rng.kind.value} range carries feet {rng.feet}; the "
            "distance comes from the named kind, not from the fact"
        )
    return findings


def _check_components(value: object, field: str) -> list[str]:
    if findings := _vo_field(value, SpellComponents, field):
        return findings
    c = cast(SpellComponents, value)
    findings = [
        *_bool_field(c.verbal, f"{field}.verbal"),
        *_bool_field(c.somatic, f"{field}.somatic"),
        *_bool_field(c.material, f"{field}.material"),
        *_bool_field(c.material_consumed, f"{field}.material_consumed"),
    ]
    if findings:
        return findings
    if c.material_consumed and not c.material:
        findings.append(f"{field}: consumes a material component it does not have")
    return findings


def _check_duration(value: object, field: str) -> list[str]:
    if findings := _vo_field(value, SpellDuration, field):
        return findings
    d = cast(SpellDuration, value)
    findings = [
        *_enum_field(d.kind, DurationKind, f"{field}.kind"),
        *_optional_int_field(d.amount, f"{field}.amount"),
        *_optional_enum_field(d.unit, TimeUnit, f"{field}.unit"),
        *_bool_field(d.concentration, f"{field}.concentration"),
    ]
    if findings:
        return findings
    if d.kind is DurationKind.TIMED:
        if d.amount is None or d.unit is None:
            findings.append(f"{field}: a timed duration needs both amount and unit")
        elif d.amount < 1:
            findings.append(f"{field}.amount {d.amount} is not a duration")
    elif d.amount is not None or d.unit is not None:
        findings.append(
            f"{field}: {d.kind.value} duration carries an amount; the length "
            "comes from the named kind, not from the fact"
        )
    return findings


# -- Family invariants ------------------------------------------------------


def _check_spell_slot_progression(fact: SpellSlotProgressionFact) -> list[str]:
    findings = [
        *_int_field(fact.character_level, "character_level"),
        *_int_field(fact.slot_level, "slot_level"),
        *_int_field(fact.slots, "slots"),
    ]
    if findings:
        return findings
    if fact.character_level < 1:
        findings.append(f"character_level {fact.character_level} is not a level")
    if fact.slot_level < 1:
        findings.append(f"slot_level {fact.slot_level} is not a slot level")
    if fact.slots < 1:
        findings.append(f"slots {fact.slots} grants nothing")
    return findings


def _check_spell_list_qualifier(fact: SpellListQualifierFact) -> list[str]:
    findings = [
        *_str_field(fact.spell_record_key, "spell_record_key"),
        *_bool_field(fact.always_prepared, "always_prepared"),
        *_optional_int_field(fact.minimum_class_level, "minimum_class_level"),
    ]
    if findings:
        return findings
    if not fact.spell_record_key.strip():
        findings.append("spell_list qualifier without a spell record key")
    if fact.minimum_class_level is not None and fact.minimum_class_level < 1:
        findings.append(
            f"minimum_class_level {fact.minimum_class_level} is not a level"
        )
    if not fact.always_prepared and fact.minimum_class_level is None:
        findings.append("spell_list qualifier states no qualifier")
    return findings


def _check_attack_roll(fact: AttackRollFact) -> list[str]:
    findings = [
        *_enum_field(fact.attack_kind, AttackKind, "attack_kind"),
        *_int_field(fact.to_hit_bonus, "to_hit_bonus"),
        *_optional_int_field(fact.reach_feet, "reach_feet"),
        *_optional_int_field(fact.range_normal_feet, "range_normal_feet"),
        *_optional_int_field(fact.range_long_feet, "range_long_feet"),
    ]
    if findings:
        return findings
    for name, value in (
        ("reach_feet", fact.reach_feet),
        ("range_normal_feet", fact.range_normal_feet),
        ("range_long_feet", fact.range_long_feet),
    ):
        if value is not None and value < 1:
            findings.append(f"{name} {value} is not a distance")
    if (
        fact.range_long_feet is not None
        and fact.range_normal_feet is not None
        and fact.range_long_feet < fact.range_normal_feet
    ):
        findings.append(
            f"range_long_feet {fact.range_long_feet} is shorter than "
            f"range_normal_feet {fact.range_normal_feet}"
        )
    if fact.range_long_feet is not None and fact.range_normal_feet is None:
        findings.append("range_long_feet without a normal range")
    return findings


def _check_damage(fact: DamageFact) -> list[str]:
    findings = [
        *_enum_field(fact.damage_type, DamageType, "damage_type"),
        *_check_optional_dice(fact.dice, "dice"),
        *_optional_int_field(fact.flat_amount, "flat_amount"),
        *_optional_int_field(fact.stated_average, "stated_average"),
        *_optional_int_field(fact.maximum_dice, "maximum_dice"),
        *_check_optional_damage_interval(fact.per, "per"),
    ]
    if findings:
        return findings
    if fact.per is not None and fact.dice is None:
        # An interval says the *dice* repeat. A flat amount per interval is a
        # form the corpus does not state, and admitting it would leave the cap
        # above with nothing to cap.
        findings.append(
            "per states an interval for a damage this fact expresses as a flat "
            "amount; an interval repeats a dice expression"
        )
    if fact.maximum_dice is not None:
        if fact.dice is None:
            findings.append(
                "maximum_dice caps a dice expression this damage does not state"
            )
        elif fact.maximum_dice < fact.dice.count:
            findings.append(
                f"maximum_dice {fact.maximum_dice} is below the stated "
                f"{fact.dice.count} dice, so the cap is never reachable"
            )
    if (fact.dice is None) == (fact.flat_amount is None):
        findings.append(
            "damage states exactly one of a dice expression or a flat amount"
        )
    if fact.flat_amount is not None and fact.flat_amount < 1:
        findings.append(f"flat_amount {fact.flat_amount} deals no damage")
    if fact.stated_average is not None and fact.stated_average < 1:
        findings.append(f"stated_average {fact.stated_average} deals no damage")
    return findings


def _check_healing(fact: HealingFact) -> list[str]:
    findings = [
        *_check_optional_dice(fact.dice, "dice"),
        *_optional_int_field(fact.flat_amount, "flat_amount"),
        *_bool_field(fact.restores_all_hit_points, "restores_all_hit_points"),
    ]
    if findings:
        return findings
    stated = [
        fact.dice is not None,
        fact.flat_amount is not None,
        fact.restores_all_hit_points,
    ]
    if sum(stated) != 1:
        findings.append(
            "healing states exactly one of a dice expression, a flat amount, or "
            "full restoration"
        )
    if fact.flat_amount is not None and fact.flat_amount < 1:
        findings.append(f"flat_amount {fact.flat_amount} restores nothing")
    return findings


def _check_rollspec(value: object, field: str) -> list[str]:
    """Invariants of the shared roll specification.

    Held to the same strictness as the families that contain it, exactly like
    :func:`_check_dice`: a value object is as closed as a family.

    The type test goes through :func:`_vo_field`, the same exact-type seam every
    sibling value object uses, rather than ``isinstance``. A subclass passes an
    ``isinstance`` test and then carries its extra fields straight into
    :func:`fact_payload`, so validation would approve authority that
    :func:`fact_from_payload` refuses to rebuild — a candidate that persists and
    then cannot be reconstructed. "Closed" has to mean the declared type, not a
    type compatible with it.
    """
    if findings := _vo_field(value, RollSpec, field):
        return findings
    value = cast(RollSpec, value)
    findings = [
        *_enum_field(value.actor, RollActor, f"{field}.actor"),
        *_enum_field(value.context, RollContext, f"{field}.context"),
        *_optional_enum_field(value.ability, AbilityScore, f"{field}.ability"),
    ]
    if findings:
        return findings
    # The source names an ability only for the two roll kinds that have one. An
    # ability-qualified attack roll or Initiative would be a qualifier the
    # source never states.
    if value.ability is not None and value.context not in (
        RollContext.ABILITY_CHECK,
        RollContext.SAVING_THROW,
    ):
        findings.append(
            f"{field} qualifies a {value.context.value} by ability; the source "
            "names an ability only for ability checks and saving throws"
        )
    # The same rule ``AbilityCheckFact`` is held to, through the same function.
    findings.extend(_check_skill_context(value.skill, value.context, field))
    # Initiative is always rolled by the creature whose turn order it sets;
    # "Initiative against you" is not a thing the source can say.
    if value.context is RollContext.INITIATIVE and value.actor is not RollActor.SUBJECT:
        findings.append(f"{field} states Initiative rolled against the subject")
    return findings


def _check_damage_response(fact: DamageResponseFact) -> list[str]:
    findings = [
        *_enum_field(fact.response, DamageResponseKind, "response"),
        *_enum_field(fact.scope, DamageScope, "scope"),
        *_optional_enum_field(fact.damage_type, DamageType, "damage_type"),
    ]
    if drift := exact_tuple_violations(fact.except_types, "except_types"):
        findings.extend(drift)
    else:
        for i, t in enumerate(fact.except_types):
            findings.extend(_enum_field(t, DamageType, f"except_types[{i}]"))
    if findings:
        return findings

    if fact.scope is DamageScope.SPECIFIC:
        if fact.damage_type is None:
            findings.append("specific damage response names no damage type")
        if fact.except_types:
            findings.append(
                "specific damage response carries exceptions; exceptions "
                "qualify the all-damage form"
            )
    else:
        if fact.damage_type is not None:
            findings.append(
                "all-damage response also names a damage type; the value comes "
                "from the scope, not from both"
            )
        # One claim, one canonical payload: tuple order reaches the fact key, so
        # two orderings of the same exceptions would be two facts.
        codes = [t.value for t in fact.except_types]
        if codes != sorted(codes):
            findings.append("except_types is not sorted")
        if len(set(codes)) != len(codes):
            findings.append("except_types repeats a damage type")
        elif len(set(codes)) == len(DamageType):
            # "Resistance to all damage except <every damage type>" responds to
            # nothing. Derived from the closed vocabulary rather than a written
            # count, so a damage type added later cannot leave this stale.
            findings.append(
                "all-damage response excepts every damage type and therefore "
                "responds to none"
            )
    return findings


def _check_automatic_outcome(fact: AutomaticOutcomeFact) -> list[str]:
    return [
        *_check_rollspec(fact.roll, "roll"),
        *_enum_field(fact.outcome, AutomaticOutcome, "outcome"),
    ]


def _check_action_restriction(fact: ActionRestrictionFact) -> list[str]:
    findings = _enum_field(fact.cost, ActionCost, "cost")
    if findings:
        return findings
    # NONE and SPECIAL describe what an effect costs, not a slot that can be
    # forbidden; "you can't take any none" states nothing.
    if fact.cost in (ActionCost.NONE, ActionCost.SPECIAL):
        findings.append(f"{fact.cost.value} is not an action-economy slot to restrict")
    return findings


def _check_critical_hit_rule(fact: CriticalHitRuleFact) -> list[str]:
    findings = [
        *_enum_field(fact.change, CriticalHitChange, "change"),
        *_optional_int_field(fact.threshold, "threshold"),
    ]
    if findings:
        return findings
    if fact.change is CriticalHitChange.THRESHOLD_LOWERED:
        if fact.threshold is None:
            findings.append("threshold_lowered states no threshold")
        elif not 2 <= fact.threshold <= 19:
            # 20 is the ordinary threshold, so a "lowered" threshold of 20
            # lowers nothing: the variant would claim a change it does not make
            # and still satisfy a typed-family obligation. The upper bound is
            # therefore 19, not the die's top face.
            findings.append(
                f"critical-hit threshold {fact.threshold} is not a lowered d20 "
                "threshold; 20 is the ordinary one and 1 is not a face a rule "
                "can lower to"
            )
    elif fact.threshold is not None:
        findings.append(
            "automatic_on_hit carries a threshold; any hit is a Critical Hit"
        )
    return findings


def _check_state_effect(fact: StateEffectFact) -> list[str]:
    return _enum_field(fact.effect, StateEffectKind, "effect")


def _check_speed_modification(fact: SpeedModificationFact) -> list[str]:
    findings = [
        *_enum_field(fact.change, SpeedChange, "change"),
        *_optional_int_field(fact.feet, "feet"),
        *_optional_enum_field(fact.mode, MovementMode, "mode"),
        *_bool_field(fact.can_increase, "can_increase"),
    ]
    if findings:
        return findings
    if fact.change is SpeedChange.HALVED:
        if fact.feet is not None:
            findings.append("halved speed carries a distance; the source states none")
    elif fact.feet is None:
        findings.append(f"{fact.change.value} speed states no distance")
    elif fact.feet < 0:
        findings.append(f"negative speed distance {fact.feet}")
    elif fact.change is SpeedChange.REDUCED_BY and fact.feet == 0:
        # The same rule ``ScalingFact`` already applies to a zero amount: a
        # stated reduction of nothing is not a weaker reduction, it is no rule.
        # ``SET_TO`` is deliberately exempt — "your Speed is 0" is exactly the
        # form five conditions state.
        findings.append("speed reduced by 0 feet changes nothing")
    return findings


def _check_sensory_capability(fact: SensoryCapabilityFact) -> list[str]:
    findings = [
        *_enum_field(fact.sense, Sense, "sense"),
        *_bool_field(fact.can_perceive, "can_perceive"),
        *_optional_int_field(fact.range_feet, "range_feet"),
    ]
    if findings:
        return findings
    if not fact.can_perceive and fact.range_feet is not None:
        findings.append("a removed capability carries a range; the source states none")
    elif fact.range_feet is not None and fact.range_feet <= 0:
        findings.append(f"sense range {fact.range_feet} is not a distance")
    return findings


def _check_condition_level(fact: ConditionLevelFact) -> list[str]:
    findings = [
        *_enum_field(fact.condition, ConditionKind, "condition"),
        *_enum_field(fact.direction, LevelDirection, "direction"),
        *_optional_int_field(fact.amount, "amount"),
        *_bool_field(fact.all_levels, "all_levels"),
        *_bool_field(fact.cumulative, "cumulative"),
        *_bool_field(fact.cause_scoped, "cause_scoped"),
    ]
    if findings:
        return findings
    if fact.all_levels:
        if fact.amount is not None:
            findings.append("all_levels carries an amount; the two are alternatives")
    elif fact.amount is None:
        findings.append("a level change states neither an amount nor all_levels")
    elif fact.amount <= 0:
        findings.append(f"level change of {fact.amount} changes nothing")
    if fact.cumulative and fact.direction is not LevelDirection.GAIN:
        findings.append("only an accrual can be cumulative")
    if fact.all_levels and fact.direction is not LevelDirection.REMOVE:
        findings.append("all_levels states a removal, not an accrual")
    return findings


#: The legal ``(kind, amount)`` matrix. Stated as the allowed set rather than as
#: two prohibitions, because both prohibitions the review names —
#: ``PER_FOOT_SURCHARGE`` requires ``FEET``, and ``HALF_SPEED`` requires
#: ``EXPENDITURE`` — forbid the *same single cell*, and reporting one malformed
#: fact twice would describe two defects where there is one. An allowed set also
#: stays correct if either vocabulary gains a member: a new pairing is refused
#: until it is deliberately admitted, rather than silently legal.
_MOVEMENT_COST_MATRIX: frozenset[tuple[MovementCostKind, MovementAmount]] = frozenset(
    {
        # "each foot of movement costs 1 extra foot" — a rate, stated in feet.
        (MovementCostKind.PER_FOOT_SURCHARGE, MovementAmount.FEET),
        # "spend 10 feet of movement" — a lump cost stated as a fixed distance.
        (MovementCostKind.EXPENDITURE, MovementAmount.FEET),
        # "spend movement equal to half your Speed" — a lump cost, no number.
        (MovementCostKind.EXPENDITURE, MovementAmount.HALF_SPEED),
    }
)


#: Amounts that state a fraction and therefore must say how it resolves. An
#: allowed *set* rather than a test against ``HALF_SPEED``, for the same reason
#: ``_MOVEMENT_COST_MATRIX`` is a set: a second fractional amount added later is
#: refused until it is deliberately admitted here, instead of silently
#: inheriting whichever branch an inequality happened to take.
_FRACTIONAL_MOVEMENT_AMOUNTS: frozenset[MovementAmount] = frozenset(
    {MovementAmount.HALF_SPEED}
)


def _check_movement_cost(fact: MovementCostFact) -> list[str]:
    findings = [
        *_enum_field(fact.kind, MovementCostKind, "kind"),
        *_enum_field(fact.amount, MovementAmount, "amount"),
        *_enum_field(fact.payer, ParticipantRole, "payer"),
        *_optional_int_field(fact.feet, "feet"),
    ]
    if fact.rounding is not None and not isinstance(fact.rounding, RoundingRule):
        findings.append(f"{fact.rounding!r} is not a declared RoundingRule")
    if findings:
        return findings
    # Rounding belongs to the amount, not to the cost: a fraction must say how
    # it resolves, and an exact distance has nothing to resolve. Stated as the
    # same iff the ``feet`` rule below uses, so neither can drift.
    if fact.amount in _FRACTIONAL_MOVEMENT_AMOUNTS:
        if fact.rounding is None:
            findings.append(
                f"{fact.amount.value} states a fraction but no rounding rule"
            )
    elif fact.rounding is not None:
        findings.append(
            f"{fact.amount.value} is exact; the source states no rounding for it"
        )
    if (fact.kind, fact.amount) not in _MOVEMENT_COST_MATRIX:
        # A per-foot *rate* cannot be stated as half a Speed: the declared kind
        # charges per foot of movement, while HALF_SPEED is the lump form. The
        # combination reads as a rule but names no computable cost.
        return [f"{fact.kind.value} cannot state a {fact.amount.value} amount"]
    if fact.amount is MovementAmount.FEET:
        if fact.feet is None:
            findings.append("a stated distance carries no feet")
        elif fact.feet <= 0:
            findings.append(f"movement cost of {fact.feet} feet costs nothing")
    elif fact.feet is not None:
        findings.append(
            f"{fact.amount.value} carries a distance; the source states none"
        )
    return findings


def _check_movement_permission(fact: MovementPermissionFact) -> list[str]:
    return [*_enum_field(fact.mode, MovementMode, "mode")]


def _check_movement_transport(fact: MovementTransportFact) -> list[str]:
    findings = [
        *_enum_field(fact.carrier, ParticipantRole, "carrier"),
        *_enum_field(fact.carried, ParticipantRole, "carried"),
        *_enum_field(fact.kind, TransportKind, "kind"),
    ]
    if findings:
        return findings
    if fact.carrier is fact.carried:
        # A creature transporting itself is ordinary movement. Admitting it
        # would let a transport fact assert a relation with one participant,
        # which is not the binary mechanic this family represents.
        findings.append(
            f"transport carrier and carried are both {fact.carrier.value}; "
            "a creature moving itself is not transport"
        )
    return findings


def _check_transformation(fact: TransformationFact) -> list[str]:
    return [
        *_enum_field(fact.becomes, TransformedForm, "becomes"),
        *_bool_field(fact.carried_nonmagical_included, "carried_nonmagical_included"),
    ]


def _check_quantity_multiplier(fact: QuantityMultiplierFact) -> list[str]:
    findings = [
        *_enum_field(fact.quantity, TrackedQuantity, "quantity"),
        *_int_field(fact.factor, "factor"),
    ]
    if findings:
        return findings
    if fact.factor < 2:
        # A factor of 1 multiplies nothing and 0 is not a multiplication the
        # corpus states; both would be a rule that changes no value.
        findings.append(f"multiplier of {fact.factor} states no change")
    return findings


def _check_condition_effect(fact: ConditionEffectFact) -> list[str]:
    return [
        *_enum_field(fact.condition, ConditionKind, "condition"),
        *_enum_field(fact.effect, ConditionEffectKind, "effect"),
    ]


def _check_creature_defense(fact: CreatureDefenseFact) -> list[str]:
    findings = [
        *_int_field(fact.armor_class, "armor_class"),
        *_int_field(fact.hit_points, "hit_points"),
        *_check_optional_dice(fact.hit_point_dice, "hit_point_dice"),
    ]
    if findings:
        return findings
    if fact.armor_class < 0:
        findings.append(f"negative armor_class {fact.armor_class}")
    if fact.hit_points < 1:
        findings.append(f"hit_points {fact.hit_points} is not a living creature")
    return findings


def _check_creature_speed(fact: CreatureSpeedFact) -> list[str]:
    findings = [
        *_enum_field(fact.mode, MovementMode, "mode"),
        *_int_field(fact.feet, "feet"),
    ]
    if findings:
        return findings
    if fact.feet < 0:
        findings.append(f"negative speed {fact.feet}")
    return [*findings, *_check_creature_speed_23(fact)]


def _speed_condition_name(value: str | None, name: str) -> list[str]:
    if value is None:
        return []
    if type(value) is not str:
        return [f"{name} is not a string"]
    if not value or value != value.strip() or value != value.lower():
        return [f"{name} {value!r} is not a non-empty lowercase name"]
    return []


def _check_creature_speed_23(fact: CreatureSpeedFact) -> list[str]:
    """The schema-23 fields: hover only on a Fly Speed, and at most one
    condition on when the speed applies."""
    findings = [
        *_bool_field(fact.hover, "hover"),
        *_bool_field(fact.gamemaster_choice, "gamemaster_choice"),
        *_speed_condition_name(fact.form, "form"),
        *_speed_condition_name(fact.variant, "variant"),
        *_optional_int_field(fact.minimum_spell_level, "minimum_spell_level"),
    ]
    if findings:
        return findings
    if fact.hover and fact.mode is not MovementMode.FLY:
        findings.append(f"a {fact.mode.value} speed carries hover")
    level = fact.minimum_spell_level
    if level is not None and not 1 <= level <= 9:
        findings.append(f"minimum_spell_level {level} is not a spell level")
    conditions = [
        fact.form is not None,
        fact.variant is not None,
        level is not None,
        fact.gamemaster_choice,
    ]
    if sum(conditions) > 1:
        findings.append(
            "at most one of form, variant, minimum_spell_level and " "gamemaster_choice"
        )
    return findings


def _check_creature_challenge(fact: CreatureChallengeFact) -> list[str]:
    return [
        *_check_rational(fact.challenge_rating, "challenge_rating"),
        *_optional_int_field(fact.proficiency_bonus, "proficiency_bonus"),
    ]


def _check_action_economy(fact: ActionEconomyFact) -> list[str]:
    return _enum_field(fact.cost, ActionCost, "cost")


def _check_resource_recovery(fact: ResourceRecoveryFact) -> list[str]:
    findings = [
        *_str_field(fact.resource_key, "resource_key"),
        *_enum_field(fact.recovers_on, RecoveryTrigger, "recovers_on"),
        *_optional_int_field(fact.uses, "uses"),
        *_optional_enum_field(fact.recharge_die, DieSize, "recharge_die"),
        *_optional_int_field(fact.recharge_minimum, "recharge_minimum"),
    ]
    if findings:
        return findings
    if not fact.resource_key.strip():
        findings.append("resource recovery without a resource key")
    if fact.uses is not None and fact.uses < 1:
        findings.append(f"uses {fact.uses} grants nothing")
    recharge = fact.recharge_die is not None or fact.recharge_minimum is not None
    if fact.recovers_on is RecoveryTrigger.RECHARGE_ROLL:
        if fact.recharge_die is None or fact.recharge_minimum is None:
            findings.append(
                "recharge_roll recovery needs both a die and a minimum roll"
            )
        elif fact.recharge_minimum < 1:
            findings.append(f"recharge_minimum {fact.recharge_minimum} always succeeds")
        elif fact.recharge_minimum > fact.recharge_die.faces:
            # The mirror of the check above, and it matters more: a threshold
            # the die cannot reach is a resource that never recharges, which
            # would persist and publish as typed authority for a feature that
            # can never come back. ``Recharge 6`` on a d6 is real and must pass,
            # so the bound is inclusive.
            findings.append(
                f"recharge_minimum {fact.recharge_minimum} is unreachable on "
                f"{fact.recharge_die.value}; the resource could never recharge"
            )
    elif recharge:
        findings.append(
            f"{fact.recovers_on.value} recovery carries recharge terms; the "
            "cadence comes from the named trigger, not from the fact"
        )
    return findings


def _check_advantage(fact: AdvantageFact) -> list[str]:
    findings = [
        *_enum_field(fact.state, AdvantageState, "state"),
        *_check_rollspec(fact.roll, "roll"),
    ]
    if drift := exact_tuple_violations(
        fact.requires_proficiencies, "requires_proficiencies"
    ):
        return [*findings, *drift]
    for index, kind in enumerate(fact.requires_proficiencies):
        findings.extend(
            _enum_field(kind, ProficiencyKind, f"requires_proficiencies[{index}]")
        )
    if findings:
        return findings
    # A requirement is a set the source states together, so one requirement has
    # exactly one payload: canonical order, no repeat. A single-member tuple is
    # refused because a conjunction of one is the plain conditional the fact
    # already carries through its component's governing prose, and admitting it
    # would give the same rule two shapes.
    codes = [kind.value for kind in fact.requires_proficiencies]
    if codes != sorted(codes):
        findings.append("requires_proficiencies is not in canonical order")
    if len(set(codes)) != len(codes):
        findings.append("requires_proficiencies repeats a proficiency kind")
    elif len(codes) == 1:
        findings.append(
            "requires_proficiencies states one kind; a conjunction of one is "
            "the condition the component's governing prose already states"
        )
    return findings


def _check_scaling(fact: ScalingFact) -> list[str]:
    findings = [
        *_enum_field(fact.basis, ScalingBasis, "basis"),
        *_int_field(fact.threshold, "threshold"),
        *_enum_field(fact.effect, ScalingEffect, "effect"),
        *_enum_field(fact.direction, ScalingDirection, "direction"),
        *_check_optional_dice(fact.dice_amount, "dice_amount"),
        *_optional_int_field(fact.amount, "amount"),
    ]
    if findings:
        return findings
    if fact.basis is ScalingBasis.DISTANCE_FALLEN:
        # Schema 5. A distance-scaled damage stated here is the ambiguous form:
        # nothing on this fact or on the DamageFact beside it says whether the
        # damage is the increment or a base the increment adds to, and a 30-foot
        # fall is 3d6 under one reading and 4d6 under the other.
        # ``DamageFact.per`` says it once, so this says it never.
        return [
            "distance-fallen damage is stated as DamageFact.per, which says the "
            "amount is dealt per interval rather than added to a base; a scaling "
            "beside a damage cannot say which of the two it is"
        ]
    if fact.threshold < 0:
        findings.append(f"negative scaling threshold {fact.threshold}")
    stated = (fact.dice_amount is not None) + (fact.amount is not None)
    if fact.effect is ScalingEffect.EFFECTIVE_SPELL_LEVEL:
        # "Use the spell slot's level for the spell's level in the stat block"
        # states no increment of its own — the slot level *is* the value.
        if stated:
            findings.append(
                "effective_spell_level scaling carries an increment; the value "
                "comes from the slot level itself"
            )
        if fact.direction is not ScalingDirection.INCREASE:
            findings.append(
                "effective_spell_level scaling states a direction; a higher slot "
                "level is the value, not a change to one"
            )
    elif stated != 1:
        findings.append("scaling states exactly one of a dice amount or an amount")
    # Magnitude only. Which way it goes is ``direction``, so a value below one
    # changes nothing whichever direction it claims.
    if fact.amount is not None and fact.amount < 1:
        findings.append(f"amount {fact.amount} changes nothing")
    # The observed decreases scale a roll or a Speed. A decreasing damage or
    # healing die is not something the source states, and admitting it would let
    # an upcasting fact silently invert.
    if fact.direction is ScalingDirection.DECREASE and fact.effect not in (
        ScalingEffect.D20_TEST,
        ScalingEffect.SPEED,
    ):
        findings.append(
            f"decreasing {fact.effect.value} scaling is not a form the source states"
        )
    return findings


def _check_equipment_descriptor(fact: EquipmentDescriptorFact) -> list[str]:
    findings = [
        *([] if fact.cost is None else _check_money(fact.cost, "cost")),
        *_check_optional_rational(fact.weight_pounds, "weight_pounds"),
    ]
    if findings:
        return findings
    if fact.cost is None and fact.weight_pounds is None:
        findings.append("equipment descriptor states neither a cost nor a weight")
    return findings


def _check_weapon_category(fact: WeaponCategoryFact) -> list[str]:
    return _enum_field(fact.category, WeaponCategory, "category")


def _check_weapon_mastery(fact: WeaponMasteryFact) -> list[str]:
    return _enum_field(fact.mastery, WeaponMastery, "mastery")


def _check_weapon_property(fact: WeaponPropertyFact) -> list[str]:
    findings = [
        *_enum_field(fact.weapon_property, WeaponProperty, "weapon_property"),
        *_check_optional_dice(fact.versatile_damage, "versatile_damage"),
        *_optional_int_field(fact.thrown_range_normal_feet, "thrown_range_normal_feet"),
        *_optional_int_field(fact.thrown_range_long_feet, "thrown_range_long_feet"),
    ]
    if findings:
        return findings
    thrown = (
        fact.thrown_range_normal_feet is not None
        or fact.thrown_range_long_feet is not None
    )
    if fact.weapon_property is not WeaponProperty.VERSATILE:
        if fact.versatile_damage is not None:
            findings.append(
                f"{fact.weapon_property.value} property carries versatile damage"
            )
    elif fact.versatile_damage is None:
        findings.append("versatile property without its two-handed damage")
    if fact.weapon_property is not WeaponProperty.THROWN:
        if thrown:
            findings.append(
                f"{fact.weapon_property.value} property carries a thrown range"
            )
    elif fact.thrown_range_normal_feet is None:
        findings.append("thrown property without a normal range")
    for name, value in (
        ("thrown_range_normal_feet", fact.thrown_range_normal_feet),
        ("thrown_range_long_feet", fact.thrown_range_long_feet),
    ):
        if value is not None and value < 1:
            findings.append(f"{name} {value} is not a distance")
    return [*findings, *_check_weapon_property_19(fact)]


def _check_weapon_property_19(fact: WeaponPropertyFact) -> list[str]:
    """The schema-19 fields: ammunition and its range together, exactly for
    the ammunition property; ``unless`` only for two-handed."""
    findings = [
        *_optional_enum_field(fact.ammunition, AmmunitionKind, "ammunition"),
        *_optional_int_field(
            fact.ammunition_range_normal_feet, "ammunition_range_normal_feet"
        ),
        *_optional_int_field(
            fact.ammunition_range_long_feet, "ammunition_range_long_feet"
        ),
        *_optional_enum_field(fact.unless, TwoHandedException, "unless"),
    ]
    if findings:
        return findings
    ammunition = (
        fact.ammunition,
        fact.ammunition_range_normal_feet,
        fact.ammunition_range_long_feet,
    )
    if fact.weapon_property is WeaponProperty.AMMUNITION:
        if any(v is None for v in ammunition):
            findings.append("ammunition property without its ammunition and range")
    elif any(v is not None for v in ammunition):
        findings.append(
            f"{fact.weapon_property.value} property carries ammunition or its range"
        )
    for name, value in (
        ("ammunition_range_normal_feet", fact.ammunition_range_normal_feet),
        ("ammunition_range_long_feet", fact.ammunition_range_long_feet),
    ):
        if value is not None and value < 1:
            findings.append(f"{name} {value} is not a distance")
    if (
        fact.unless is not None
        and fact.weapon_property is not WeaponProperty.TWO_HANDED
    ):
        findings.append(f"{fact.weapon_property.value} property carries an exception")
    return findings


def _check_action_allowance(fact: ActionAllowanceFact) -> list[str]:
    findings = [
        *_int_field(fact.count, "count"),
        *_enum_field(fact.per, AllowanceScope, "per"),
        *_optional_enum_field(fact.cost, ActionCost, "cost"),
        *_optional_enum_field(fact.activity, GrantedActivity, "activity"),
    ]
    if findings:
        return findings
    stated = (fact.cost is not None) + (fact.activity is not None)
    if stated != 1:
        findings.append(
            "an allowance states exactly one of an action-economy slot or a "
            f"granted activity; {stated} are stated"
        )
    if fact.count < 1:
        # An allowance of zero is not an allowance. The absence of a grant is
        # the absence of this fact, not a fact stating none.
        findings.append(f"an allowance of {fact.count} grants nothing")
    return findings


def _check_movement_allowance(fact: MovementAllowanceFact) -> list[str]:
    return [
        *_enum_field(fact.basis, MovementAllowanceBasis, "basis"),
        *_optional_enum_field(fact.window, MovementWindow, "window"),
    ]


def _check_movement_interleave(fact: MovementInterleaveFact) -> list[str]:
    return _enum_field(fact.between, InterleavePoint, "between")


def _check_effect_duration(fact: EffectDurationFact) -> list[str]:
    findings = [
        *_enum_field(fact.until, RecurrenceBoundary, "until"),
        *_optional_enum_field(fact.whose, RollActor, "whose"),
    ]
    if findings:
        return findings
    findings.extend(_turn_boundary_actor_violations(fact.until, fact.whose, "duration"))
    return findings


def _check_reaction_provocation(fact: ReactionProvocationFact) -> list[str]:
    return [
        *_enum_field(fact.reaction, TriggeredReaction, "reaction"),
        *_bool_field(fact.provokes, "provokes"),
    ]


def _check_retry_restriction(fact: RetryRestrictionFact) -> list[str]:
    findings = [
        *_int_field(fact.amount, "amount"),
        *_enum_field(fact.unit, TimeUnit, "unit"),
        *_bool_field(fact.gamemaster_may_set_other, "gamemaster_may_set_other"),
    ]
    if findings:
        return findings
    if fact.amount < 1:
        findings.append(f"a wait of {fact.amount} {fact.unit.value} bars nothing")
    return findings


def _check_recurring_action_requirement(
    fact: RecurringActionRequirementFact,
) -> list[str]:
    findings = [
        *_enum_field(fact.cost, ActionCost, "cost"),
        *_enum_field(fact.per, TimeUnit, "per"),
    ]
    if findings:
        return findings
    if fact.per not in _ACTION_CADENCE_UNITS:
        # An action obligation is met inside a turn. A cadence longer than the
        # round the turn sits in states no schedule an actor could act on, and a
        # shorter one names no moment at which an action is taken.
        findings.append(
            f"an action requirement recurring per {fact.per.value} states no "
            "cadence an actor could meet"
        )
    if fact.cost in _NO_SLOT_COSTS:
        findings.append(
            f"an action requirement costing {fact.cost.value} requires nothing"
        )
    return findings


def _check_sustained_state_requirement(
    fact: SustainedStateRequirementFact,
) -> list[str]:
    return _enum_field(fact.state, SustainedState, "state")


def _check_resource_expenditure(fact: ResourceExpenditureFact) -> list[str]:
    return [
        *_enum_field(fact.resource, ExpendableResource, "resource"),
        *_bool_field(fact.expended, "expended"),
    ]


def _check_equipment_change(fact: EquipmentChangeFact) -> list[str]:
    return [
        *_enum_field(fact.change, EquipmentChange, "change"),
        *_enum_field(fact.timing, AttackRelativeTiming, "timing"),
    ]


def _check_triggered_resolution(fact: TriggeredResolutionFact) -> list[str]:
    return [
        *_enum_field(fact.timing, ResolutionTiming, "timing"),
        *_bool_field(fact.optional, "optional"),
    ]


def _check_activation_cost_eligibility(
    fact: ActivationCostEligibilityFact,
) -> list[str]:
    findings = [
        *_enum_field(fact.subject, EligibilitySubject, "subject"),
        *_enum_field(fact.cost, ActionCost, "cost"),
    ]
    if findings:
        return findings
    if fact.cost in _NO_SLOT_COSTS:
        # Eligibility is a threshold a thing either meets or does not. "Costs
        # nothing" and "costs something this vocabulary cannot name" are not
        # thresholds, so neither states an eligibility rule.
        findings.append(
            f"eligibility by an activation cost of {fact.cost.value} names no "
            "threshold a spell or object could meet"
        )
    return findings


def _check_default_attitude(fact: DefaultAttitudeFact) -> list[str]:
    return [*_enum_field(fact.attitude, Attitude, "attitude")]


def _check_area_origin(fact: AreaOriginFact) -> list[str]:
    findings = [
        *_enum_field(fact.origin, AreaOriginKind, "origin"),
        *_optional_enum_field(fact.extent, AreaExtentPattern, "extent"),
        *_optional_enum_field(fact.placement, AreaOriginPlacement, "placement"),
    ]
    if findings:
        return findings
    if fact.placement is not None and fact.extent is None:
        findings.append(
            "placement states where a point of origin sits without stating the "
            "extending it qualifies; the source prints the placement inside the "
            "clause that states the extent"
        )
    return findings


def _check_area_dimension_requirement(fact: AreaDimensionRequirementFact) -> list[str]:
    findings: list[str] = []
    if drift := exact_tuple_violations(fact.dimensions, "dimensions"):
        return drift
    for i, d in enumerate(fact.dimensions):
        findings.extend(_enum_field(d, AreaDimension, f"dimensions[{i}]"))
    if findings:
        return findings
    if not fact.dimensions:
        findings.append(
            "dimensions is empty; every parameter clause in this class names at "
            "least one parameter the creating effect must specify"
        )
        return findings
    codes = [d.value for d in fact.dimensions]
    if len(set(codes)) != len(codes):
        # Printed order is preserved rather than sorted — see the family
        # docstring — so uniqueness is checked without touching the order.
        findings.append("dimensions repeats a parameter")
    return findings


def _check_area_origin_inclusion(fact: AreaOriginInclusionFact) -> list[str]:
    return [*_enum_field(fact.inclusion, AreaOriginInclusion, "inclusion")]


def _check_area_width_relation(fact: AreaWidthRelationFact) -> list[str]:
    return [*_enum_field(fact.relation, AreaWidthRelation, "relation")]


def _check_area_origin_movement(fact: AreaOriginMovementFact) -> list[str]:
    findings: list[str] = []
    if drift := exact_tuple_violations(fact.suspended_by_any_of, "suspended_by_any_of"):
        return drift
    for i, s in enumerate(fact.suspended_by_any_of):
        findings.extend(
            _enum_field(s, AreaMovementSuspension, f"suspended_by_any_of[{i}]")
        )
    if findings:
        return findings
    if not fact.suspended_by_any_of:
        findings.append(
            "suspended_by_any_of is empty; an area that moves with its origin "
            "under no exception is not the rule this family states"
        )
        return findings
    codes = [s.value for s in fact.suspended_by_any_of]
    if len(set(codes)) != len(codes):
        findings.append("suspended_by_any_of repeats an exception")
    return findings


def _check_blocked_line_exclusion(fact: BlockedLineExclusionFact) -> list[str]:
    return [
        *_enum_field(fact.blocked, BlockedLineQuantifier, "blocked"),
        *_enum_field(fact.blocking_cover, CoverDegree, "blocking_cover"),
    ]


def _check_unseen_origin_relocation(fact: UnseenOriginRelocationFact) -> list[str]:
    return [
        *_enum_field(fact.placement, UnseenPlacement, "placement"),
        *_enum_field(fact.obstruction, InterveningObstruction, "obstruction"),
        *_enum_field(fact.relocated_to, RelocatedOrigin, "relocated_to"),
    ]


# Schema 10, batch ``cover-1``. None of the five adds a row to
# :data:`_INVARIANTS`: what each admits is exactly its vocabularies, which the
# schema payload already carries, and the one non-enum field is a signed integer
# with no printed range — the same shape and the same silence as
# :attr:`AttackRollFact.to_hit_bonus`.
def _check_cover_defensive_bonus(fact: CoverDefensiveBonusFact) -> list[str]:
    return [
        *_enum_field(fact.degree, CoverDegree, "degree"),
        *_int_field(fact.bonus, "bonus"),
        *_enum_field(fact.to_defense, CoverDefense, "to_defense"),
        *_enum_field(fact.to_saving_throw, AbilityScore, "to_saving_throw"),
    ]


def _check_cover_targeting_prohibition(
    fact: CoverTargetingProhibitionFact,
) -> list[str]:
    return [
        *_enum_field(fact.degree, CoverDegree, "degree"),
        *_enum_field(fact.prohibits, TargetingProhibition, "prohibits"),
    ]


def _check_cover_provision(fact: CoverProvisionFact) -> list[str]:
    return [
        *_enum_field(fact.degree, CoverDegree, "degree"),
        *_enum_field(fact.offered_by, CoverOfferor, "offered_by"),
        *_enum_field(fact.coverage, CoverageThreshold, "coverage"),
    ]


def _check_cover_benefit_origin(fact: CoverBenefitOriginFact) -> list[str]:
    return [
        *_enum_field(fact.interaction, CoveredInteraction, "interaction"),
        *_enum_field(fact.requires_origin, BenefitOriginSide, "requires_origin"),
    ]


def _check_cover_degree_selection(fact: CoverDegreeSelectionFact) -> list[str]:
    return [
        *_enum_field(fact.selects, CoverDegreeSelection, "selects"),
        *_enum_field(fact.combination, CoverDegreeCombination, "combination"),
    ]


# Schema 11, batch ``speed-1``. None of the seven adds a row to
# :data:`_INVARIANTS`: every field is a closed vocabulary the schema payload
# already carries, no family here has a numeric field at all, and no pair of
# their members is mutually contradictory — the two depletion terminators are
# alternatives the page itself resolves with ``resolution``, not a conflict.
def _check_speed_definition(fact: SpeedDefinitionFact) -> list[str]:
    return [
        *_enum_field(fact.unit, DistanceUnit, "unit"),
        *_enum_field(fact.window, MovementWindow, "window"),
    ]


def _check_movement_depletion(fact: MovementDepletionFact) -> list[str]:
    findings = [
        *_enum_field(fact.depletes, MovementAllowanceBasis, "depletes"),
        *_enum_field(fact.resolution, MovementDepletionResolution, "resolution"),
    ]
    if drift := exact_tuple_violations(fact.until, "until"):
        return [*findings, *drift]
    for i, terminator in enumerate(fact.until):
        findings.extend(
            _enum_field(terminator, MovementDepletionTerminator, f"until[{i}]")
        )
    if findings:
        return findings
    if not fact.until:
        findings.append(
            "until is empty; a depletion that never stops is not the rule "
            "this family states"
        )
        return findings
    codes = [terminator.value for terminator in fact.until]
    if len(set(codes)) != len(codes):
        findings.append("until repeats a terminator")
    return findings


def _check_speed_selection(fact: SpeedSelectionFact) -> list[str]:
    return _enum_field(fact.permits, SpeedSelection, "permits")


def _check_speed_switch_limit(fact: SpeedSwitchLimitFact) -> list[str]:
    return [
        *_enum_field(fact.accounting, SpeedSwitchAccounting, "accounting"),
        *_enum_field(fact.when_nonpositive, SpeedSwitchOutcome, "when_nonpositive"),
    ]


def _check_speed_change_propagation(
    fact: SpeedChangePropagationFact,
) -> list[str]:
    return [
        *_enum_field(fact.to, SpeedPropagationScope, "to"),
        *_enum_field(fact.magnitude, SpeedPropagationMagnitude, "magnitude"),
        *_enum_field(fact.duration, SpeedPropagationDuration, "duration"),
    ]


def _check_special_speed(fact: SpecialSpeedFact) -> list[str]:
    return [
        *_enum_field(fact.mode, MovementMode, "mode"),
        *_enum_field(fact.listing, SpecialSpeedListing, "listing"),
    ]


def _check_movement_composition(fact: MovementCompositionFact) -> list[str]:
    return _enum_field(fact.composes, MovementComposition, "composes")


_FACT_INVARIANTS: dict[FactFamily, Callable[[Any], list[str]]] = {
    FactFamily.ABILITY_CHECK: _check_ability_check,
    FactFamily.ACTION_ECONOMY: _check_action_economy,
    FactFamily.ACTION_RESTRICTION: _check_action_restriction,
    FactFamily.ADVANTAGE: _check_advantage,
    FactFamily.ATTACK_ROLL: _check_attack_roll,
    FactFamily.AUTOMATIC_OUTCOME: _check_automatic_outcome,
    FactFamily.CONDITION_EFFECT: _check_condition_effect,
    FactFamily.CONDITION_LEVEL: _check_condition_level,
    FactFamily.MOVEMENT_COST: _check_movement_cost,
    FactFamily.MOVEMENT_PERMISSION: _check_movement_permission,
    FactFamily.MOVEMENT_TRANSPORT: _check_movement_transport,
    FactFamily.QUANTITY_MULTIPLIER: _check_quantity_multiplier,
    FactFamily.SENSORY_CAPABILITY: _check_sensory_capability,
    FactFamily.TRANSFORMATION: _check_transformation,
    FactFamily.CRITICAL_HIT_RULE: _check_critical_hit_rule,
    FactFamily.CREATURE_ABILITY_SCORE: _check_creature_ability_score,
    FactFamily.CREATURE_CHALLENGE: _check_creature_challenge,
    FactFamily.CREATURE_DEFENSE: _check_creature_defense,
    FactFamily.CREATURE_SPEED: _check_creature_speed,
    FactFamily.DAMAGE: _check_damage,
    FactFamily.DAMAGE_RESPONSE: _check_damage_response,
    FactFamily.EQUIPMENT_DESCRIPTOR: _check_equipment_descriptor,
    FactFamily.HEALING: _check_healing,
    FactFamily.PROFICIENCY_APPLICATION: _check_proficiency_application,
    FactFamily.PROFICIENCY_BONUS_BAND: _check_proficiency_bonus_band,
    FactFamily.PROFICIENCY_BONUS_OPERATION_LIMIT: (
        _check_proficiency_bonus_operation_limit
    ),
    FactFamily.PROFICIENCY_BONUS_USE: _check_proficiency_bonus_use,
    FactFamily.PROGRESSION_ENTRY: _check_progression_entry,
    FactFamily.RESOURCE_RECOVERY: _check_resource_recovery,
    FactFamily.SCALING: _check_scaling,
    FactFamily.SPEED_MODIFICATION: _check_speed_modification,
    FactFamily.SPELL_DESCRIPTOR: _check_spell_descriptor,
    FactFamily.SPELL_LIST_QUALIFIER: _check_spell_list_qualifier,
    FactFamily.SPELL_SLOT_PROGRESSION: _check_spell_slot_progression,
    FactFamily.STATE_EFFECT: _check_state_effect,
    FactFamily.WEAPON_PROPERTY: _check_weapon_property,
    FactFamily.WEAPON_CATEGORY: _check_weapon_category,
    FactFamily.WEAPON_MASTERY: _check_weapon_mastery,
    FactFamily.CONDITION_REMOVAL_RESTRICTION: _check_removal_restriction,
    FactFamily.DAMAGE_MODIFICATION: _check_damage_modification,
    FactFamily.DERIVED_QUANTITY: _check_derived_quantity,
    FactFamily.EFFECT_TERMINATION: _check_effect_termination,
    FactFamily.ACTION_ALLOWANCE: _check_action_allowance,
    FactFamily.ACTIVATION_COST_ELIGIBILITY: _check_activation_cost_eligibility,
    FactFamily.EFFECT_DURATION: _check_effect_duration,
    FactFamily.EQUIPMENT_CHANGE: _check_equipment_change,
    FactFamily.MOVEMENT_ALLOWANCE: _check_movement_allowance,
    FactFamily.MOVEMENT_INTERLEAVE: _check_movement_interleave,
    FactFamily.REACTION_PROVOCATION: _check_reaction_provocation,
    FactFamily.RECURRING_ACTION_REQUIREMENT: _check_recurring_action_requirement,
    FactFamily.RESOURCE_EXPENDITURE: _check_resource_expenditure,
    FactFamily.RETRY_RESTRICTION: _check_retry_restriction,
    FactFamily.SUSTAINED_STATE_REQUIREMENT: _check_sustained_state_requirement,
    FactFamily.TRIGGERED_RESOLUTION: _check_triggered_resolution,
    FactFamily.SIZE_KEYED_QUANTITY: _check_size_keyed_quantity,
    FactFamily.DEFAULT_ATTITUDE: _check_default_attitude,
    FactFamily.AREA_ORIGIN: _check_area_origin,
    FactFamily.AREA_DIMENSION_REQUIREMENT: _check_area_dimension_requirement,
    FactFamily.AREA_ORIGIN_INCLUSION: _check_area_origin_inclusion,
    FactFamily.AREA_WIDTH_RELATION: _check_area_width_relation,
    FactFamily.AREA_ORIGIN_MOVEMENT: _check_area_origin_movement,
    FactFamily.BLOCKED_LINE_EXCLUSION: _check_blocked_line_exclusion,
    FactFamily.UNSEEN_ORIGIN_RELOCATION: _check_unseen_origin_relocation,
    FactFamily.COVER_DEFENSIVE_BONUS: _check_cover_defensive_bonus,
    FactFamily.COVER_TARGETING_PROHIBITION: _check_cover_targeting_prohibition,
    FactFamily.COVER_PROVISION: _check_cover_provision,
    FactFamily.COVER_BENEFIT_ORIGIN: _check_cover_benefit_origin,
    FactFamily.COVER_DEGREE_SELECTION: _check_cover_degree_selection,
    FactFamily.SPEED_DEFINITION: _check_speed_definition,
    FactFamily.MOVEMENT_DEPLETION: _check_movement_depletion,
    FactFamily.SPEED_SELECTION: _check_speed_selection,
    FactFamily.SPEED_SWITCH_LIMIT: _check_speed_switch_limit,
    FactFamily.SPEED_CHANGE_PROPAGATION: _check_speed_change_propagation,
    FactFamily.SPECIAL_SPEED: _check_special_speed,
    FactFamily.MOVEMENT_COMPOSITION: _check_movement_composition,
}


def fact_invariant_violations(fact: object) -> tuple[str, ...]:
    """Return violations of *fact*'s own family contract.

    Membership of the closed union is checked first: an unknown family has no
    invariants to check because it has no contract.
    """
    family = getattr(fact, "FAMILY", None)
    if not isinstance(family, FactFamily) or _FACT_TYPES.get(family) is not type(fact):
        return (
            f"{type(fact).__name__} is not a member of the closed typed-fact union",
        )
    return tuple(_FACT_INVARIANTS[family](fact))


# JSON-side primitive checks. A persisted payload arrives as plain JSON values,
# so each builder states the exact primitive shape it accepts before it
# constructs anything. Nothing is coerced: ``"12"`` stays a string and fails,
# because turning it into 12 would be this layer inventing a mechanical value
# the persisted row does not contain.


def _json_enum(value: object, enum_cls: type[StrEnum], field: str) -> list[str]:
    """The stored value must be a plain string naming a declared member."""
    if type(value) is not str:
        return [
            f"{field} must be a string {enum_cls.__name__} value, got "
            f"{type(value).__name__} {value!r}"
        ]
    try:
        enum_cls(value)
    except ValueError:
        return [f"{field} {value!r} is not a declared {enum_cls.__name__}"]
    return []


def _optional_json_enum(
    value: object, enum_cls: type[StrEnum], field: str
) -> list[str]:
    """A declared member or ``null``, for a stored ``Enum | None`` field."""
    if value is None:
        return []
    return _json_enum(value, enum_cls, field)


def _reject(family: FactFamily, findings: list[str]) -> None:
    if findings:
        raise MalformedFactPayloadError(
            f"{family.value} payload has mistyped fields: {'; '.join(findings)}"
        )


def _build_effect_termination(p: Mapping[str, Any]) -> EffectTerminationFact:
    _reject(
        FactFamily.EFFECT_TERMINATION,
        _json_enum(p["scope"], TerminationScope, "scope"),
    )
    return EffectTerminationFact(scope=TerminationScope(p["scope"]))


def _build_size_keyed_quantity(p: Mapping[str, Any]) -> SizeKeyedQuantityFact:
    _reject(
        FactFamily.SIZE_KEYED_QUANTITY,
        [
            *_json_enum(p["quantity"], RequiredQuantity, "quantity"),
            *_json_enum(p["period"], TimePeriod, "period"),
        ],
    )
    raw_values = p["values"]
    if not isinstance(raw_values, (list, tuple)):
        _reject(FactFamily.SIZE_KEYED_QUANTITY, ["values is not an array"])
    rows = []
    for index, raw in enumerate(raw_values):
        where = f"values[{index}]"
        entry = _json_object(raw, ("size", "amount", "unit"), where)
        _reject_at(
            where,
            [
                *_json_enum(entry["size"], CreatureSize, f"{where}.size"),
                *_json_enum(entry["unit"], MeasureUnit, f"{where}.unit"),
            ],
        )
        rows.append(
            SizeQuantity(
                size=CreatureSize(entry["size"]),
                amount=_build_rational(entry["amount"], f"{where}.amount"),
                unit=MeasureUnit(entry["unit"]),
            )
        )
    return SizeKeyedQuantityFact(
        quantity=RequiredQuantity(p["quantity"]),
        period=TimePeriod(p["period"]),
        values=tuple(rows),
    )


def _build_applicability(value: object, where: str) -> Applicability:
    """Rebuild one applicability held *inside a fact*.

    A sibling of the accepted-input and persisted-state builders rather than a
    third contract: each rebuilds the same closed shape and raises its own
    layer's error, and all three finish by asking
    :func:`applicability_violations` the same question. The key set is checked
    first, because a misspelled key never reaches the typed invariants as the
    field it was meant to be.

    The five post-schema-3 keys are optional here for the reason they are
    omitted from the payload: absent and default say the same thing.
    """
    p = _json_object(
        value,
        (
            "kind",
            "negated",
            "quantity",
            "comparison",
            "value",
            "any_of",
            "trigger",
            "phase",
        ),
        where,
        optional=(
            "outcome",
            "damage_outcome",
            "unit",
            "band",
            "condition",
            "effect_state",
            "obscurement",
            "cover",
            "any_of_terms",
            "casting_time",
        ),
    )
    _reject_at(
        where,
        [
            *_json_enum(p["kind"], ApplicabilityKind, f"{where}.kind"),
            *_optional_json_enum(p["quantity"], TrackedQuantity, f"{where}.quantity"),
            *_optional_json_enum(p["comparison"], Comparison, f"{where}.comparison"),
            *_optional_json_enum(p["trigger"], RecoveryTrigger, f"{where}.trigger"),
            *_optional_json_enum(p["phase"], Phase, f"{where}.phase"),
            *_optional_json_enum(
                p.get("outcome"), AutomaticOutcome, f"{where}.outcome"
            ),
            *_optional_json_enum(
                p.get("damage_outcome"), DamageOutcome, f"{where}.damage_outcome"
            ),
            *_optional_json_enum(p.get("unit"), TimeUnit, f"{where}.unit"),
            *_optional_json_enum(
                p.get("condition"), ConditionKind, f"{where}.condition"
            ),
            *_optional_json_enum(
                p.get("effect_state"), StateEffectKind, f"{where}.effect_state"
            ),
            *_optional_json_enum(
                p.get("obscurement"), ObscurementState, f"{where}.obscurement"
            ),
            *_optional_json_enum(p.get("cover"), CoverDegree, f"{where}.cover"),
        ],
    )
    raw_terms = p.get("any_of_terms") or ()
    if not isinstance(raw_terms, (list, tuple)):
        _reject_at(where, [f"{where}.any_of_terms is not an array"])
    # Depth 1 is the typed contract, and this builder is reached through
    # ``fact_from_payload`` — so it is the ingress for every applicability held
    # *inside* a fact, ``ConditionRemovalRestrictionFact.until`` included, and
    # for the override seam that shares it. A term stating terms of its own is
    # refused here by name rather than recursed into: an arbitrarily nested
    # payload would otherwise exhaust the stack and raise ``RecursionError``
    # from the one layer whose contract is to report malformed input.
    built_terms: list[Applicability] = []
    for index, raw in enumerate(raw_terms):
        at = f"{where}.any_of_terms[{index}]"
        if isinstance(raw, Mapping) and raw.get("any_of_terms"):
            _reject_at(where, [f"{at} states terms of its own"])
        built_terms.append(_build_applicability(raw, at))
    terms = tuple(built_terms)
    raw_any_of = p["any_of"]
    if not isinstance(raw_any_of, (list, tuple)):
        _reject_at(where, [f"{where}.any_of is not an array"])
    comparisons = []
    for index, raw in enumerate(raw_any_of):
        at = f"{where}.any_of[{index}]"
        entry = _json_object(
            raw,
            ("category", "relation", "at_least", "at_most", "measured", "reference"),
            at,
        )
        _reject_at(
            at,
            [
                *_optional_json_enum(entry["category"], CreatureSize, f"{at}.category"),
                *_optional_json_enum(entry["relation"], SizeRelation, f"{at}.relation"),
                *_json_enum(entry["measured"], ParticipantRole, f"{at}.measured"),
                *_optional_json_enum(
                    entry["reference"], ParticipantRole, f"{at}.reference"
                ),
            ],
        )
        comparisons.append(
            SizeComparison(
                category=(
                    None
                    if entry["category"] is None
                    else CreatureSize(entry["category"])
                ),
                relation=(
                    None
                    if entry["relation"] is None
                    else SizeRelation(entry["relation"])
                ),
                at_least=entry["at_least"],
                at_most=entry["at_most"],
                measured=ParticipantRole(entry["measured"]),
                reference=(
                    None
                    if entry["reference"] is None
                    else ParticipantRole(entry["reference"])
                ),
            )
        )
    raw_band = p.get("band")
    raw_casting_time = p.get("casting_time")
    built = Applicability(
        kind=ApplicabilityKind(p["kind"]),
        negated=p["negated"],
        quantity=None if p["quantity"] is None else TrackedQuantity(p["quantity"]),
        comparison=None if p["comparison"] is None else Comparison(p["comparison"]),
        value=p["value"],
        any_of=tuple(comparisons),
        trigger=None if p["trigger"] is None else RecoveryTrigger(p["trigger"]),
        phase=None if p["phase"] is None else Phase(p["phase"]),
        condition=(
            None if p.get("condition") is None else ConditionKind(p["condition"])
        ),
        effect_state=(
            None
            if p.get("effect_state") is None
            else StateEffectKind(p["effect_state"])
        ),
        obscurement=(
            None if p.get("obscurement") is None else ObscurementState(p["obscurement"])
        ),
        cover=(None if p.get("cover") is None else CoverDegree(p["cover"])),
        any_of_terms=terms,
        outcome=(None if p.get("outcome") is None else AutomaticOutcome(p["outcome"])),
        damage_outcome=(
            None
            if p.get("damage_outcome") is None
            else DamageOutcome(p["damage_outcome"])
        ),
        unit=None if p.get("unit") is None else TimeUnit(p["unit"]),
        band=(
            None
            if raw_band is None
            else build_consumption_band(raw_band, f"{where}.band")
        ),
        casting_time=(
            None
            if raw_casting_time is None
            else build_casting_time_threshold(raw_casting_time, f"{where}.casting_time")
        ),
    )
    _reject_at(where, applicability_violations(built))
    return built


def _build_removal_restriction(
    p: Mapping[str, Any],
) -> ConditionRemovalRestrictionFact:
    _reject(
        FactFamily.CONDITION_REMOVAL_RESTRICTION,
        [
            *_json_enum(p["condition"], ConditionKind, "condition"),
            *_bool_field(p["cause_scoped"], "cause_scoped"),
        ],
    )
    return ConditionRemovalRestrictionFact(
        condition=ConditionKind(p["condition"]),
        until=_build_applicability(p["until"], "until"),
        cause_scoped=p["cause_scoped"],
    )


def _build_damage_modification(p: Mapping[str, Any]) -> DamageModificationFact:
    _reject(
        FactFamily.DAMAGE_MODIFICATION,
        [
            *_json_enum(p["direction"], DamageModDirection, "direction"),
            *_optional_json_enum(p["rounding"], RoundingRule, "rounding"),
        ],
    )
    return DamageModificationFact(
        direction=DamageModDirection(p["direction"]),
        factor=_build_rational(p["factor"], "factor"),
        rounding=None if p["rounding"] is None else RoundingRule(p["rounding"]),
    )


def _build_derived_quantity(p: Mapping[str, Any]) -> DerivedQuantityFact:
    _reject(
        FactFamily.DERIVED_QUANTITY,
        [
            *_json_enum(p["modifier"], AbilityScore, "modifier"),
            *_json_enum(p["unit"], TimeUnit, "unit"),
            *_optional_int_field(p["floor_amount"], "floor_amount"),
            *_optional_json_enum(p["floor_unit"], TimeUnit, "floor_unit"),
        ],
    )
    return DerivedQuantityFact(
        base=p["base"],
        modifier=AbilityScore(p["modifier"]),
        unit=TimeUnit(p["unit"]),
        floor_amount=p["floor_amount"],
        floor_unit=None if p["floor_unit"] is None else TimeUnit(p["floor_unit"]),
    )


def _build_ability_check(p: Mapping[str, Any]) -> AbilityCheckFact:
    _reject(
        FactFamily.ABILITY_CHECK,
        [
            *_optional_json_enum(p["ability"], AbilityScore, "ability"),
            *_json_enum(p["dc_kind"], DcKind, "dc_kind"),
            *_json_enum(p["context"], RollContext, "context"),
            *_optional_int_field(p["dc_value"], "dc_value"),
            *_optional_json_enum(p.get("skill"), Skill, "skill"),
            *_optional_json_enum(p.get("dc_ability"), AbilityScore, "dc_ability"),
            *_bool_field(p.get("against_subject", False), "against_subject"),
        ],
    )
    raw_alternatives = p.get("alternatives", ())
    if not isinstance(raw_alternatives, (list, tuple)):
        _reject(FactFamily.ABILITY_CHECK, ["alternatives is not an array"])
    return AbilityCheckFact(
        ability=None if p["ability"] is None else AbilityScore(p["ability"]),
        dc_kind=DcKind(p["dc_kind"]),
        context=RollContext(p["context"]),
        dc_value=p["dc_value"],
        skill=None if p.get("skill") is None else Skill(p["skill"]),
        dc_ability=(
            None if p.get("dc_ability") is None else AbilityScore(p["dc_ability"])
        ),
        against_subject=p.get("against_subject", False),
        alternatives=tuple(
            _build_rollspec(entry, f"alternatives[{i}]")
            for i, entry in enumerate(raw_alternatives)
        ),
    )


def _build_creature_ability_score(p: Mapping[str, Any]) -> CreatureAbilityScoreFact:
    _reject(
        FactFamily.CREATURE_ABILITY_SCORE,
        [
            *_json_enum(p["ability"], AbilityScore, "ability"),
            *_int_field(p["score"], "score"),
            *_optional_int_field(p["modifier"], "modifier"),
            *_optional_int_field(p["save_modifier"], "save_modifier"),
        ],
    )
    return CreatureAbilityScoreFact(
        ability=AbilityScore(p["ability"]),
        score=p["score"],
        modifier=p["modifier"],
        save_modifier=p["save_modifier"],
    )


# -- Value-object builders --------------------------------------------------
#
# Same strictness as a family: the exact declared key set, no coercion, no
# defaulting. A nested object is not a free-form dict that happens to live
# inside a typed fact.


def _json_object(
    value: object,
    keys: tuple[str, ...],
    where: str,
    optional: tuple[str, ...] = (),
) -> Mapping[str, Any]:
    """Check a nested value object's key set exactly.

    ``optional`` names post-schema-3 keys, which the canonical payload omits
    when they carry no meaning — so their absence is admissible and reads as the
    declared default. Every other key stays required, and an unknown key is
    still refused rather than ignored.
    """
    if type(value) is not dict:
        raise MalformedFactPayloadError(
            f"{where} must be an object, got {type(value).__name__} {value!r}"
        )
    supplied = set(value)
    if missing := sorted(set(keys) - supplied):
        raise MalformedFactPayloadError(f"{where} is missing {missing}")
    if extra := sorted(supplied - set(keys) - set(optional)):
        raise MalformedFactPayloadError(f"{where} carries extra {extra}")
    return value


def _reject_at(where: str, findings: list[str]) -> None:
    if findings:
        raise MalformedFactPayloadError(f"{where}: {'; '.join(findings)}")


def _build_dice(value: object, where: str) -> DiceExpression:
    p = _json_object(value, ("count", "die", "modifier"), where)
    _reject_at(
        where,
        [
            *_int_field(p["count"], "count"),
            *_json_enum(p["die"], DieSize, "die"),
            *_int_field(p["modifier"], "modifier"),
        ],
    )
    return DiceExpression(
        count=p["count"], die=DieSize(p["die"]), modifier=p["modifier"]
    )


def _build_rational(value: object, where: str) -> Rational:
    p = _json_object(value, ("numerator", "denominator"), where)
    _reject_at(
        where,
        [
            *_int_field(p["numerator"], "numerator"),
            *_int_field(p["denominator"], "denominator"),
        ],
    )
    return Rational(numerator=p["numerator"], denominator=p["denominator"])


def build_consumption_band(value: object, where: str) -> ConsumptionBand:
    """Rebuild a consumption band, or refuse.

    Every key is required on the wire: the band is not a post-schema-3 field of
    its own, and an omitted bound would rebuild as "unbounded" — a wider band
    than the one that was written, which is the silent widening this whole
    succession exists to stop.
    """
    p = _json_object(
        value,
        (
            "quantity",
            "period",
            "lower",
            "lower_inclusive",
            "upper",
            "upper_inclusive",
            "sustained_at_least",
            "sustained_unit",
        ),
        where,
    )
    _reject_at(
        where,
        [
            *_json_enum(p["quantity"], RequiredQuantity, f"{where}.quantity"),
            *_json_enum(p["period"], TimePeriod, f"{where}.period"),
            *_optional_json_enum(
                p["sustained_unit"], TimeUnit, f"{where}.sustained_unit"
            ),
        ],
    )
    built = ConsumptionBand(
        quantity=RequiredQuantity(p["quantity"]),
        period=TimePeriod(p["period"]),
        lower=(
            None
            if p["lower"] is None
            else _build_rational(p["lower"], f"{where}.lower")
        ),
        lower_inclusive=p["lower_inclusive"],
        upper=(
            None
            if p["upper"] is None
            else _build_rational(p["upper"], f"{where}.upper")
        ),
        upper_inclusive=p["upper_inclusive"],
        sustained_at_least=p["sustained_at_least"],
        sustained_unit=(
            None if p["sustained_unit"] is None else TimeUnit(p["sustained_unit"])
        ),
    )
    _reject_at(where, _check_consumption_band(built, where))
    return built


def build_casting_time_threshold(value: object, where: str) -> CastingTimeThreshold:
    """Rebuild a casting-time threshold, or refuse.

    Both keys are required on the wire, for the reason
    :func:`build_consumption_band` states: the threshold is not a
    post-schema-3 field of its own, and an omitted amount or unit would have to
    rebuild as some default, which would be a threshold nobody wrote.
    """
    p = _json_object(value, ("at_least_amount", "at_least_unit"), where)
    _reject_at(
        where,
        _json_enum(p["at_least_unit"], TimeUnit, f"{where}.at_least_unit"),
    )
    built = CastingTimeThreshold(
        at_least_amount=p["at_least_amount"],
        at_least_unit=TimeUnit(p["at_least_unit"]),
    )
    _reject_at(where, _check_casting_time_threshold(built, where))
    return built


def _build_damage_interval(value: object, where: str) -> DamageInterval:
    """Rebuild a damage interval, or refuse."""
    p = _json_object(value, ("basis", "amount", "unit"), where)
    _reject_at(
        where,
        [
            *_json_enum(p["basis"], ScalingBasis, f"{where}.basis"),
            *_json_enum(p["unit"], DistanceUnit, f"{where}.unit"),
            *_int_field(p["amount"], f"{where}.amount"),
        ],
    )
    built = DamageInterval(
        basis=ScalingBasis(p["basis"]),
        amount=p["amount"],
        unit=DistanceUnit(p["unit"]),
    )
    _reject_at(where, _check_damage_interval(built, where))
    return built


def _build_money(value: object, where: str) -> Money:
    p = _json_object(value, ("amount", "currency"), where)
    _reject_at(
        where,
        [
            *_int_field(p["amount"], "amount"),
            *_json_enum(p["currency"], Currency, "currency"),
        ],
    )
    return Money(amount=p["amount"], currency=Currency(p["currency"]))


def _build_casting_time(value: object, where: str) -> SpellCastingTime:
    p = _json_object(value, ("cost", "amount", "unit"), where)
    _reject_at(
        where,
        [
            *_optional_json_enum(p["cost"], ActionCost, "cost"),
            *_optional_int_field(p["amount"], "amount"),
            *_optional_json_enum(p["unit"], TimeUnit, "unit"),
        ],
    )
    return SpellCastingTime(
        cost=None if p["cost"] is None else ActionCost(p["cost"]),
        amount=p["amount"],
        unit=None if p["unit"] is None else TimeUnit(p["unit"]),
    )


def _build_spell_range(value: object, where: str) -> SpellRange:
    p = _json_object(value, ("kind", "feet"), where)
    _reject_at(
        where,
        [
            *_json_enum(p["kind"], RangeKind, "kind"),
            *_optional_int_field(p["feet"], "feet"),
        ],
    )
    return SpellRange(kind=RangeKind(p["kind"]), feet=p["feet"])


def _build_components(value: object, where: str) -> SpellComponents:
    p = _json_object(
        value, ("verbal", "somatic", "material", "material_consumed"), where
    )
    _reject_at(
        where,
        [
            *_bool_field(p["verbal"], "verbal"),
            *_bool_field(p["somatic"], "somatic"),
            *_bool_field(p["material"], "material"),
            *_bool_field(p["material_consumed"], "material_consumed"),
        ],
    )
    return SpellComponents(
        verbal=p["verbal"],
        somatic=p["somatic"],
        material=p["material"],
        material_consumed=p["material_consumed"],
    )


def _build_duration(value: object, where: str) -> SpellDuration:
    p = _json_object(value, ("kind", "amount", "unit", "concentration"), where)
    _reject_at(
        where,
        [
            *_json_enum(p["kind"], DurationKind, "kind"),
            *_optional_int_field(p["amount"], "amount"),
            *_optional_json_enum(p["unit"], TimeUnit, "unit"),
            *_bool_field(p["concentration"], "concentration"),
        ],
    )
    return SpellDuration(
        kind=DurationKind(p["kind"]),
        amount=p["amount"],
        unit=None if p["unit"] is None else TimeUnit(p["unit"]),
        concentration=p["concentration"],
    )


def _build_spell_descriptor(p: Mapping[str, Any]) -> SpellDescriptorFact:
    _reject(
        FactFamily.SPELL_DESCRIPTOR,
        [
            *_int_field(p["level"], "level"),
            *_json_enum(p["school"], SpellSchool, "school"),
            *_bool_field(p["ritual"], "ritual"),
            *_bool_field(p["concentration"], "concentration"),
        ],
    )
    return SpellDescriptorFact(
        level=p["level"],
        school=SpellSchool(p["school"]),
        ritual=p["ritual"],
        concentration=p["concentration"],
        casting_time=(
            None
            if p["casting_time"] is None
            else _build_casting_time(p["casting_time"], "casting_time")
        ),
        spell_range=(
            None
            if p["spell_range"] is None
            else _build_spell_range(p["spell_range"], "spell_range")
        ),
        components=(
            None
            if p["components"] is None
            else _build_components(p["components"], "components")
        ),
        duration=(
            None
            if p["duration"] is None
            else _build_duration(p["duration"], "duration")
        ),
    )


def _build_spell_slot_progression(p: Mapping[str, Any]) -> SpellSlotProgressionFact:
    _reject(
        FactFamily.SPELL_SLOT_PROGRESSION,
        [
            *_int_field(p["character_level"], "character_level"),
            *_int_field(p["slot_level"], "slot_level"),
            *_int_field(p["slots"], "slots"),
        ],
    )
    return SpellSlotProgressionFact(
        character_level=p["character_level"],
        slot_level=p["slot_level"],
        slots=p["slots"],
    )


def _build_spell_list_qualifier(p: Mapping[str, Any]) -> SpellListQualifierFact:
    _reject(
        FactFamily.SPELL_LIST_QUALIFIER,
        [
            *_str_field(p["spell_record_key"], "spell_record_key"),
            *_bool_field(p["always_prepared"], "always_prepared"),
            *_optional_int_field(p["minimum_class_level"], "minimum_class_level"),
        ],
    )
    return SpellListQualifierFact(
        spell_record_key=p["spell_record_key"],
        always_prepared=p["always_prepared"],
        minimum_class_level=p["minimum_class_level"],
    )


def _build_attack_roll(p: Mapping[str, Any]) -> AttackRollFact:
    _reject(
        FactFamily.ATTACK_ROLL,
        [
            *_json_enum(p["attack_kind"], AttackKind, "attack_kind"),
            *_int_field(p["to_hit_bonus"], "to_hit_bonus"),
            *_optional_int_field(p["reach_feet"], "reach_feet"),
            *_optional_int_field(p["range_normal_feet"], "range_normal_feet"),
            *_optional_int_field(p["range_long_feet"], "range_long_feet"),
        ],
    )
    return AttackRollFact(
        attack_kind=AttackKind(p["attack_kind"]),
        to_hit_bonus=p["to_hit_bonus"],
        reach_feet=p["reach_feet"],
        range_normal_feet=p["range_normal_feet"],
        range_long_feet=p["range_long_feet"],
    )


def _build_damage(p: Mapping[str, Any]) -> DamageFact:
    _reject(
        FactFamily.DAMAGE,
        [
            *_json_enum(p["damage_type"], DamageType, "damage_type"),
            *_optional_int_field(p["flat_amount"], "flat_amount"),
            *_optional_int_field(p["stated_average"], "stated_average"),
            *_optional_int_field(p.get("maximum_dice"), "maximum_dice"),
        ],
    )
    raw_per = p.get("per")
    return DamageFact(
        damage_type=DamageType(p["damage_type"]),
        dice=None if p["dice"] is None else _build_dice(p["dice"], "dice"),
        flat_amount=p["flat_amount"],
        stated_average=p["stated_average"],
        maximum_dice=p.get("maximum_dice"),
        per=None if raw_per is None else _build_damage_interval(raw_per, "per"),
    )


def _build_healing(p: Mapping[str, Any]) -> HealingFact:
    _reject(
        FactFamily.HEALING,
        [
            *_optional_int_field(p["flat_amount"], "flat_amount"),
            *_bool_field(p["restores_all_hit_points"], "restores_all_hit_points"),
        ],
    )
    return HealingFact(
        dice=None if p["dice"] is None else _build_dice(p["dice"], "dice"),
        flat_amount=p["flat_amount"],
        restores_all_hit_points=p["restores_all_hit_points"],
    )


def _build_rollspec(value: object, where: str) -> RollSpec:
    """Rebuild the shared roll specification from its persisted payload."""
    p = _json_object(value, ("actor", "context", "ability"), where, optional=("skill",))
    raw_skill = p.get("skill")
    _reject_at(
        where,
        [
            *_json_enum(p["actor"], RollActor, f"{where}.actor"),
            *_json_enum(p["context"], RollContext, f"{where}.context"),
            *_optional_json_enum(p["ability"], AbilityScore, f"{where}.ability"),
            *_optional_json_enum(raw_skill, Skill, f"{where}.skill"),
        ],
    )
    return RollSpec(
        actor=RollActor(p["actor"]),
        context=RollContext(p["context"]),
        ability=None if p["ability"] is None else AbilityScore(p["ability"]),
        skill=None if raw_skill is None else Skill(raw_skill),
    )


def _build_damage_response(p: Mapping[str, Any]) -> DamageResponseFact:
    raw_except = p["except_types"]
    if not isinstance(raw_except, list):
        raise MalformedFactPayloadError("except_types is not a list")
    findings = [
        *_json_enum(p["response"], DamageResponseKind, "response"),
        *_json_enum(p["scope"], DamageScope, "scope"),
        *_optional_json_enum(p["damage_type"], DamageType, "damage_type"),
    ]
    for i, t in enumerate(raw_except):
        findings.extend(_json_enum(t, DamageType, f"except_types[{i}]"))
    _reject(FactFamily.DAMAGE_RESPONSE, findings)
    return DamageResponseFact(
        response=DamageResponseKind(p["response"]),
        scope=DamageScope(p["scope"]),
        damage_type=None if p["damage_type"] is None else DamageType(p["damage_type"]),
        except_types=tuple(DamageType(t) for t in raw_except),
    )


def _build_automatic_outcome(p: Mapping[str, Any]) -> AutomaticOutcomeFact:
    _reject(
        FactFamily.AUTOMATIC_OUTCOME,
        _json_enum(p["outcome"], AutomaticOutcome, "outcome"),
    )
    return AutomaticOutcomeFact(
        roll=_build_rollspec(p["roll"], "roll"),
        outcome=AutomaticOutcome(p["outcome"]),
    )


def _build_action_restriction(p: Mapping[str, Any]) -> ActionRestrictionFact:
    _reject(FactFamily.ACTION_RESTRICTION, _json_enum(p["cost"], ActionCost, "cost"))
    return ActionRestrictionFact(cost=ActionCost(p["cost"]))


def _build_critical_hit_rule(p: Mapping[str, Any]) -> CriticalHitRuleFact:
    _reject(
        FactFamily.CRITICAL_HIT_RULE,
        [
            *_json_enum(p["change"], CriticalHitChange, "change"),
            *_optional_int_field(p["threshold"], "threshold"),
        ],
    )
    return CriticalHitRuleFact(
        change=CriticalHitChange(p["change"]), threshold=p["threshold"]
    )


def _build_state_effect(p: Mapping[str, Any]) -> StateEffectFact:
    _reject(FactFamily.STATE_EFFECT, _json_enum(p["effect"], StateEffectKind, "effect"))
    return StateEffectFact(effect=StateEffectKind(p["effect"]))


def _build_speed_modification(p: Mapping[str, Any]) -> SpeedModificationFact:
    _reject(
        FactFamily.SPEED_MODIFICATION,
        [
            *_json_enum(p["change"], SpeedChange, "change"),
            *_optional_int_field(p["feet"], "feet"),
            *_optional_json_enum(p["mode"], MovementMode, "mode"),
            *_bool_field(p["can_increase"], "can_increase"),
        ],
    )
    return SpeedModificationFact(
        change=SpeedChange(p["change"]),
        feet=p["feet"],
        mode=None if p["mode"] is None else MovementMode(p["mode"]),
        can_increase=p["can_increase"],
    )


def _build_sensory_capability(p: Mapping[str, Any]) -> SensoryCapabilityFact:
    _reject(
        FactFamily.SENSORY_CAPABILITY,
        [
            *_json_enum(p["sense"], Sense, "sense"),
            *_bool_field(p["can_perceive"], "can_perceive"),
            *_optional_int_field(p["range_feet"], "range_feet"),
        ],
    )
    return SensoryCapabilityFact(
        sense=Sense(p["sense"]),
        can_perceive=p["can_perceive"],
        range_feet=p["range_feet"],
    )


def _build_condition_level(p: Mapping[str, Any]) -> ConditionLevelFact:
    _reject(
        FactFamily.CONDITION_LEVEL,
        [
            *_json_enum(p["condition"], ConditionKind, "condition"),
            *_json_enum(p["direction"], LevelDirection, "direction"),
            *_optional_int_field(p["amount"], "amount"),
            *_bool_field(p["all_levels"], "all_levels"),
            *_bool_field(p["cumulative"], "cumulative"),
            *_bool_field(p.get("cause_scoped", False), "cause_scoped"),
        ],
    )
    return ConditionLevelFact(
        condition=ConditionKind(p["condition"]),
        direction=LevelDirection(p["direction"]),
        amount=p["amount"],
        all_levels=p["all_levels"],
        cumulative=p["cumulative"],
        cause_scoped=bool(p.get("cause_scoped", False)),
    )


def _build_movement_cost(p: Mapping[str, Any]) -> MovementCostFact:
    _reject(
        FactFamily.MOVEMENT_COST,
        [
            *_json_enum(p["kind"], MovementCostKind, "kind"),
            *_json_enum(p["amount"], MovementAmount, "amount"),
            *_json_enum(p["payer"], ParticipantRole, "payer"),
            *_optional_int_field(p["feet"], "feet"),
            *_optional_json_enum(p["rounding"], RoundingRule, "rounding"),
        ],
    )
    return MovementCostFact(
        kind=MovementCostKind(p["kind"]),
        amount=MovementAmount(p["amount"]),
        payer=ParticipantRole(p["payer"]),
        feet=p["feet"],
        rounding=None if p["rounding"] is None else RoundingRule(p["rounding"]),
    )


def _build_movement_transport(p: Mapping[str, Any]) -> MovementTransportFact:
    _reject(
        FactFamily.MOVEMENT_TRANSPORT,
        [
            *_json_enum(p["carrier"], ParticipantRole, "carrier"),
            *_json_enum(p["carried"], ParticipantRole, "carried"),
            *_json_enum(p["kind"], TransportKind, "kind"),
        ],
    )
    return MovementTransportFact(
        carrier=ParticipantRole(p["carrier"]),
        carried=ParticipantRole(p["carried"]),
        kind=TransportKind(p["kind"]),
    )


def _build_movement_permission(p: Mapping[str, Any]) -> MovementPermissionFact:
    _reject(
        FactFamily.MOVEMENT_PERMISSION,
        [*_json_enum(p["mode"], MovementMode, "mode")],
    )
    return MovementPermissionFact(mode=MovementMode(p["mode"]))


def _build_transformation(p: Mapping[str, Any]) -> TransformationFact:
    _reject(
        FactFamily.TRANSFORMATION,
        [
            *_json_enum(p["becomes"], TransformedForm, "becomes"),
            *_bool_field(
                p["carried_nonmagical_included"], "carried_nonmagical_included"
            ),
        ],
    )
    return TransformationFact(
        becomes=TransformedForm(p["becomes"]),
        carried_nonmagical_included=p["carried_nonmagical_included"],
    )


def _build_quantity_multiplier(p: Mapping[str, Any]) -> QuantityMultiplierFact:
    _reject(
        FactFamily.QUANTITY_MULTIPLIER,
        [
            *_json_enum(p["quantity"], TrackedQuantity, "quantity"),
            *_int_field(p["factor"], "factor"),
        ],
    )
    return QuantityMultiplierFact(
        quantity=TrackedQuantity(p["quantity"]), factor=p["factor"]
    )


def _build_condition_effect(p: Mapping[str, Any]) -> ConditionEffectFact:
    _reject(
        FactFamily.CONDITION_EFFECT,
        [
            *_json_enum(p["condition"], ConditionKind, "condition"),
            *_json_enum(p["effect"], ConditionEffectKind, "effect"),
        ],
    )
    return ConditionEffectFact(
        condition=ConditionKind(p["condition"]),
        effect=ConditionEffectKind(p["effect"]),
    )


def _build_creature_defense(p: Mapping[str, Any]) -> CreatureDefenseFact:
    _reject(
        FactFamily.CREATURE_DEFENSE,
        [
            *_int_field(p["armor_class"], "armor_class"),
            *_int_field(p["hit_points"], "hit_points"),
        ],
    )
    return CreatureDefenseFact(
        armor_class=p["armor_class"],
        hit_points=p["hit_points"],
        hit_point_dice=(
            None
            if p["hit_point_dice"] is None
            else _build_dice(p["hit_point_dice"], "hit_point_dice")
        ),
    )


def _build_creature_speed(p: Mapping[str, Any]) -> CreatureSpeedFact:
    _reject(
        FactFamily.CREATURE_SPEED,
        [
            *_json_enum(p["mode"], MovementMode, "mode"),
            *_int_field(p["feet"], "feet"),
        ],
    )
    return CreatureSpeedFact(
        mode=MovementMode(p["mode"]),
        feet=p["feet"],
        hover=cast(bool, _declared_from_json(bool, p.get("hover", False), "hover")),
        form=cast(str | None, _declared_from_json(str | None, p.get("form"), "form")),
        variant=cast(
            str | None, _declared_from_json(str | None, p.get("variant"), "variant")
        ),
        minimum_spell_level=cast(
            int | None,
            _declared_from_json(
                int | None, p.get("minimum_spell_level"), "minimum_spell_level"
            ),
        ),
        gamemaster_choice=cast(
            bool,
            _declared_from_json(
                bool, p.get("gamemaster_choice", False), "gamemaster_choice"
            ),
        ),
    )


def _build_creature_challenge(p: Mapping[str, Any]) -> CreatureChallengeFact:
    _reject(
        FactFamily.CREATURE_CHALLENGE,
        _optional_int_field(p["proficiency_bonus"], "proficiency_bonus"),
    )
    return CreatureChallengeFact(
        challenge_rating=_build_rational(p["challenge_rating"], "challenge_rating"),
        proficiency_bonus=p["proficiency_bonus"],
    )


def _build_action_economy(p: Mapping[str, Any]) -> ActionEconomyFact:
    _reject(FactFamily.ACTION_ECONOMY, _json_enum(p["cost"], ActionCost, "cost"))
    return ActionEconomyFact(cost=ActionCost(p["cost"]))


def _build_resource_recovery(p: Mapping[str, Any]) -> ResourceRecoveryFact:
    _reject(
        FactFamily.RESOURCE_RECOVERY,
        [
            *_str_field(p["resource_key"], "resource_key"),
            *_json_enum(p["recovers_on"], RecoveryTrigger, "recovers_on"),
            *_optional_int_field(p["uses"], "uses"),
            *_optional_json_enum(p["recharge_die"], DieSize, "recharge_die"),
            *_optional_int_field(p["recharge_minimum"], "recharge_minimum"),
        ],
    )
    return ResourceRecoveryFact(
        resource_key=p["resource_key"],
        recovers_on=RecoveryTrigger(p["recovers_on"]),
        uses=p["uses"],
        recharge_die=(
            None if p["recharge_die"] is None else DieSize(p["recharge_die"])
        ),
        recharge_minimum=p["recharge_minimum"],
    )


def _build_advantage(p: Mapping[str, Any]) -> AdvantageFact:
    # ``get`` with an explicit default, never ``or ()``: the field is omitted
    # when empty, so an *absent* key is the historical spelling every advantage
    # accepted under schemas 3-13 carries and must keep building. A *present*
    # value has been written deliberately, and ``or ()`` would erase ``False``,
    # ``0``, ``""``, ``{}`` and an explicit ``null`` into the same empty tuple
    # before the type check ever ran -- admitting five malformed payloads and
    # canonicalizing them to one that no longer states what they said.
    raw_requires = p.get("requires_proficiencies", ())
    if not isinstance(raw_requires, (list, tuple)):
        raise MalformedFactPayloadError("requires_proficiencies is not a list")
    _reject(
        FactFamily.ADVANTAGE,
        [
            *_json_enum(p["state"], AdvantageState, "state"),
            *_optional_json_enum(p.get("use_limit"), BenefitUseLimit, "use_limit"),
            *[
                finding
                for index, kind in enumerate(raw_requires)
                for finding in _json_enum(
                    kind, ProficiencyKind, f"requires_proficiencies[{index}]"
                )
            ],
        ],
    )
    return AdvantageFact(
        state=AdvantageState(p["state"]),
        roll=_build_rollspec(p["roll"], "roll"),
        use_limit=(
            None if p.get("use_limit") is None else BenefitUseLimit(p["use_limit"])
        ),
        requires_proficiencies=tuple(ProficiencyKind(k) for k in raw_requires),
    )


def _build_scaling(p: Mapping[str, Any]) -> ScalingFact:
    _reject(
        FactFamily.SCALING,
        [
            *_json_enum(p["basis"], ScalingBasis, "basis"),
            *_int_field(p["threshold"], "threshold"),
            *_json_enum(p["effect"], ScalingEffect, "effect"),
            *_json_enum(p["direction"], ScalingDirection, "direction"),
            *_optional_int_field(p["amount"], "amount"),
        ],
    )
    return ScalingFact(
        basis=ScalingBasis(p["basis"]),
        threshold=p["threshold"],
        effect=ScalingEffect(p["effect"]),
        direction=ScalingDirection(p["direction"]),
        dice_amount=(
            None
            if p["dice_amount"] is None
            else _build_dice(p["dice_amount"], "dice_amount")
        ),
        amount=p["amount"],
    )


def _build_equipment_descriptor(p: Mapping[str, Any]) -> EquipmentDescriptorFact:
    return EquipmentDescriptorFact(
        cost=None if p["cost"] is None else _build_money(p["cost"], "cost"),
        weight_pounds=(
            None
            if p["weight_pounds"] is None
            else _build_rational(p["weight_pounds"], "weight_pounds")
        ),
    )


def _build_weapon_category(p: Mapping[str, Any]) -> WeaponCategoryFact:
    _reject(
        FactFamily.WEAPON_CATEGORY,
        [*_json_enum(p["category"], WeaponCategory, "category")],
    )
    return WeaponCategoryFact(category=WeaponCategory(p["category"]))


def _build_weapon_mastery(p: Mapping[str, Any]) -> WeaponMasteryFact:
    _reject(
        FactFamily.WEAPON_MASTERY,
        [*_json_enum(p["mastery"], WeaponMastery, "mastery")],
    )
    return WeaponMasteryFact(mastery=WeaponMastery(p["mastery"]))


def _build_weapon_property(p: Mapping[str, Any]) -> WeaponPropertyFact:
    _reject(
        FactFamily.WEAPON_PROPERTY,
        [
            *_json_enum(p["weapon_property"], WeaponProperty, "weapon_property"),
            *_optional_int_field(
                p["thrown_range_normal_feet"], "thrown_range_normal_feet"
            ),
            *_optional_int_field(p["thrown_range_long_feet"], "thrown_range_long_feet"),
        ],
    )
    return WeaponPropertyFact(
        weapon_property=WeaponProperty(p["weapon_property"]),
        versatile_damage=(
            None
            if p["versatile_damage"] is None
            else _build_dice(p["versatile_damage"], "versatile_damage")
        ),
        thrown_range_normal_feet=p["thrown_range_normal_feet"],
        thrown_range_long_feet=p["thrown_range_long_feet"],
        ammunition=cast(
            AmmunitionKind | None,
            _declared_from_json(
                AmmunitionKind | None, p.get("ammunition"), "ammunition"
            ),
        ),
        ammunition_range_normal_feet=cast(
            int | None,
            _declared_from_json(
                int | None,
                p.get("ammunition_range_normal_feet"),
                "ammunition_range_normal_feet",
            ),
        ),
        ammunition_range_long_feet=cast(
            int | None,
            _declared_from_json(
                int | None,
                p.get("ammunition_range_long_feet"),
                "ammunition_range_long_feet",
            ),
        ),
        unless=cast(
            TwoHandedException | None,
            _declared_from_json(TwoHandedException | None, p.get("unless"), "unless"),
        ),
    )


def _build_proficiency_application(
    p: Mapping[str, Any],
) -> ProficiencyApplicationFact:
    _reject(
        FactFamily.PROFICIENCY_APPLICATION,
        [*_json_enum(p["proficiency"], ProficiencyKind, "proficiency")],
    )
    return ProficiencyApplicationFact(
        proficiency=ProficiencyKind(p["proficiency"]),
        roll=_build_rollspec(p["roll"], "roll"),
    )


def _build_proficiency_bonus_operation_limit(
    p: Mapping[str, Any],
) -> ProficiencyBonusOperationLimitFact:
    _reject(
        FactFamily.PROFICIENCY_BONUS_OPERATION_LIMIT,
        [
            *_json_enum(p["operation"], ProficiencyBonusOperation, "operation"),
            *_int_field(p["maximum_applications"], "maximum_applications"),
            *_optional_json_enum(p["precedes"], ProficiencyBonusOperation, "precedes"),
        ],
    )
    return ProficiencyBonusOperationLimitFact(
        operation=ProficiencyBonusOperation(p["operation"]),
        maximum_applications=p["maximum_applications"],
        precedes=(
            None if p["precedes"] is None else ProficiencyBonusOperation(p["precedes"])
        ),
    )


def _build_proficiency_bonus_use(p: Mapping[str, Any]) -> ProficiencyBonusUseFact:
    _reject(
        FactFamily.PROFICIENCY_BONUS_USE,
        [*_json_enum(p["use"], ProficiencyBonusUse, "use")],
    )
    return ProficiencyBonusUseFact(use=ProficiencyBonusUse(p["use"]))


def _build_proficiency_bonus_band(
    p: Mapping[str, Any],
) -> ProficiencyBonusBandFact:
    _reject(
        FactFamily.PROFICIENCY_BONUS_BAND,
        [
            *_int_field(p["bonus"], "bonus"),
            *_int_field(p["maximum"], "maximum"),
            *_optional_int_field(p["minimum"], "minimum"),
        ],
    )
    return ProficiencyBonusBandFact(
        bonus=p["bonus"],
        maximum=p["maximum"],
        minimum=p["minimum"],
    )


def _build_progression_entry(p: Mapping[str, Any]) -> ProgressionEntryFact:
    _reject(
        FactFamily.PROGRESSION_ENTRY,
        [
            *_int_field(p["level"], "level"),
            *_str_field(p["entitlement_key"], "entitlement_key"),
            *_optional_int_field(p["quantity"], "quantity"),
        ],
    )
    return ProgressionEntryFact(
        level=p["level"],
        entitlement_key=p["entitlement_key"],
        quantity=p["quantity"],
    )


def _build_action_allowance(p: Mapping[str, Any]) -> ActionAllowanceFact:
    _reject(
        FactFamily.ACTION_ALLOWANCE,
        [
            *_int_field(p["count"], "count"),
            *_json_enum(p["per"], AllowanceScope, "per"),
            *_optional_json_enum(p["cost"], ActionCost, "cost"),
            *_optional_json_enum(p["activity"], GrantedActivity, "activity"),
        ],
    )
    return ActionAllowanceFact(
        count=p["count"],
        per=AllowanceScope(p["per"]),
        cost=None if p["cost"] is None else ActionCost(p["cost"]),
        activity=None if p["activity"] is None else GrantedActivity(p["activity"]),
    )


def _build_movement_allowance(p: Mapping[str, Any]) -> MovementAllowanceFact:
    _reject(
        FactFamily.MOVEMENT_ALLOWANCE,
        [
            *_json_enum(p["basis"], MovementAllowanceBasis, "basis"),
            # ``window`` is omitted when unset, so an accepted schema-3 through
            # schema-10 payload has no such key at all and rebuilds to the
            # declared ``None``.
            *_optional_json_enum(p.get("window"), MovementWindow, "window"),
        ],
    )
    raw_window = p.get("window")
    return MovementAllowanceFact(
        basis=MovementAllowanceBasis(p["basis"]),
        window=None if raw_window is None else MovementWindow(raw_window),
    )


def _build_movement_interleave(p: Mapping[str, Any]) -> MovementInterleaveFact:
    _reject(
        FactFamily.MOVEMENT_INTERLEAVE,
        _json_enum(p["between"], InterleavePoint, "between"),
    )
    return MovementInterleaveFact(between=InterleavePoint(p["between"]))


def _build_effect_duration(p: Mapping[str, Any]) -> EffectDurationFact:
    _reject(
        FactFamily.EFFECT_DURATION,
        [
            *_json_enum(p["until"], RecurrenceBoundary, "until"),
            *_optional_json_enum(p["whose"], RollActor, "whose"),
        ],
    )
    return EffectDurationFact(
        until=RecurrenceBoundary(p["until"]),
        whose=None if p["whose"] is None else RollActor(p["whose"]),
    )


def _build_reaction_provocation(p: Mapping[str, Any]) -> ReactionProvocationFact:
    _reject(
        FactFamily.REACTION_PROVOCATION,
        [
            *_json_enum(p["reaction"], TriggeredReaction, "reaction"),
            *_bool_field(p["provokes"], "provokes"),
        ],
    )
    return ReactionProvocationFact(
        reaction=TriggeredReaction(p["reaction"]), provokes=p["provokes"]
    )


def _build_retry_restriction(p: Mapping[str, Any]) -> RetryRestrictionFact:
    _reject(
        FactFamily.RETRY_RESTRICTION,
        [
            *_int_field(p["amount"], "amount"),
            *_json_enum(p["unit"], TimeUnit, "unit"),
            *_bool_field(p["gamemaster_may_set_other"], "gamemaster_may_set_other"),
        ],
    )
    return RetryRestrictionFact(
        amount=p["amount"],
        unit=TimeUnit(p["unit"]),
        gamemaster_may_set_other=p["gamemaster_may_set_other"],
    )


def _build_recurring_action_requirement(
    p: Mapping[str, Any],
) -> RecurringActionRequirementFact:
    _reject(
        FactFamily.RECURRING_ACTION_REQUIREMENT,
        [
            *_json_enum(p["cost"], ActionCost, "cost"),
            *_json_enum(p["per"], TimeUnit, "per"),
        ],
    )
    return RecurringActionRequirementFact(
        cost=ActionCost(p["cost"]), per=TimeUnit(p["per"])
    )


def _build_sustained_state_requirement(
    p: Mapping[str, Any],
) -> SustainedStateRequirementFact:
    _reject(
        FactFamily.SUSTAINED_STATE_REQUIREMENT,
        _json_enum(p["state"], SustainedState, "state"),
    )
    return SustainedStateRequirementFact(state=SustainedState(p["state"]))


def _build_resource_expenditure(p: Mapping[str, Any]) -> ResourceExpenditureFact:
    _reject(
        FactFamily.RESOURCE_EXPENDITURE,
        [
            *_json_enum(p["resource"], ExpendableResource, "resource"),
            *_bool_field(p["expended"], "expended"),
        ],
    )
    return ResourceExpenditureFact(
        resource=ExpendableResource(p["resource"]), expended=p["expended"]
    )


def _build_equipment_change(p: Mapping[str, Any]) -> EquipmentChangeFact:
    _reject(
        FactFamily.EQUIPMENT_CHANGE,
        [
            *_json_enum(p["change"], EquipmentChange, "change"),
            *_json_enum(p["timing"], AttackRelativeTiming, "timing"),
        ],
    )
    return EquipmentChangeFact(
        change=EquipmentChange(p["change"]),
        timing=AttackRelativeTiming(p["timing"]),
    )


def _build_triggered_resolution(p: Mapping[str, Any]) -> TriggeredResolutionFact:
    _reject(
        FactFamily.TRIGGERED_RESOLUTION,
        [
            *_json_enum(p["timing"], ResolutionTiming, "timing"),
            *_bool_field(p["optional"], "optional"),
        ],
    )
    return TriggeredResolutionFact(
        timing=ResolutionTiming(p["timing"]), optional=p["optional"]
    )


def _build_activation_cost_eligibility(
    p: Mapping[str, Any],
) -> ActivationCostEligibilityFact:
    _reject(
        FactFamily.ACTIVATION_COST_ELIGIBILITY,
        [
            *_json_enum(p["subject"], EligibilitySubject, "subject"),
            *_json_enum(p["cost"], ActionCost, "cost"),
        ],
    )
    return ActivationCostEligibilityFact(
        subject=EligibilitySubject(p["subject"]), cost=ActionCost(p["cost"])
    )


def _build_default_attitude(p: Mapping[str, Any]) -> DefaultAttitudeFact:
    _reject(
        FactFamily.DEFAULT_ATTITUDE,
        [*_json_enum(p["attitude"], Attitude, "attitude")],
    )
    return DefaultAttitudeFact(attitude=Attitude(p["attitude"]))


def _build_area_origin(p: Mapping[str, Any]) -> AreaOriginFact:
    _reject(
        FactFamily.AREA_ORIGIN,
        [
            *_json_enum(p["origin"], AreaOriginKind, "origin"),
            *_optional_json_enum(p["extent"], AreaExtentPattern, "extent"),
            *_optional_json_enum(p["placement"], AreaOriginPlacement, "placement"),
        ],
    )
    raw_extent = p["extent"]
    raw_placement = p["placement"]
    return AreaOriginFact(
        origin=AreaOriginKind(p["origin"]),
        extent=None if raw_extent is None else AreaExtentPattern(raw_extent),
        placement=(
            None if raw_placement is None else AreaOriginPlacement(raw_placement)
        ),
    )


def _build_area_dimension_requirement(
    p: Mapping[str, Any],
) -> AreaDimensionRequirementFact:
    raw = p["dimensions"]
    if not isinstance(raw, list):
        raise MalformedFactPayloadError("dimensions is not a list")
    findings: list[str] = []
    for i, d in enumerate(raw):
        findings.extend(_json_enum(d, AreaDimension, f"dimensions[{i}]"))
    _reject(FactFamily.AREA_DIMENSION_REQUIREMENT, findings)
    return AreaDimensionRequirementFact(dimensions=tuple(AreaDimension(d) for d in raw))


def _build_area_origin_inclusion(p: Mapping[str, Any]) -> AreaOriginInclusionFact:
    _reject(
        FactFamily.AREA_ORIGIN_INCLUSION,
        _json_enum(p["inclusion"], AreaOriginInclusion, "inclusion"),
    )
    return AreaOriginInclusionFact(inclusion=AreaOriginInclusion(p["inclusion"]))


def _build_area_width_relation(p: Mapping[str, Any]) -> AreaWidthRelationFact:
    _reject(
        FactFamily.AREA_WIDTH_RELATION,
        _json_enum(p["relation"], AreaWidthRelation, "relation"),
    )
    return AreaWidthRelationFact(relation=AreaWidthRelation(p["relation"]))


def _build_area_origin_movement(p: Mapping[str, Any]) -> AreaOriginMovementFact:
    raw = p["suspended_by_any_of"]
    if not isinstance(raw, list):
        raise MalformedFactPayloadError("suspended_by_any_of is not a list")
    findings: list[str] = []
    for i, s in enumerate(raw):
        findings.extend(
            _json_enum(s, AreaMovementSuspension, f"suspended_by_any_of[{i}]")
        )
    _reject(FactFamily.AREA_ORIGIN_MOVEMENT, findings)
    return AreaOriginMovementFact(
        suspended_by_any_of=tuple(AreaMovementSuspension(s) for s in raw)
    )


def _build_blocked_line_exclusion(p: Mapping[str, Any]) -> BlockedLineExclusionFact:
    _reject(
        FactFamily.BLOCKED_LINE_EXCLUSION,
        [
            *_json_enum(p["blocked"], BlockedLineQuantifier, "blocked"),
            *_json_enum(p["blocking_cover"], CoverDegree, "blocking_cover"),
        ],
    )
    return BlockedLineExclusionFact(
        blocked=BlockedLineQuantifier(p["blocked"]),
        blocking_cover=CoverDegree(p["blocking_cover"]),
    )


def _build_unseen_origin_relocation(
    p: Mapping[str, Any],
) -> UnseenOriginRelocationFact:
    _reject(
        FactFamily.UNSEEN_ORIGIN_RELOCATION,
        [
            *_json_enum(p["placement"], UnseenPlacement, "placement"),
            *_json_enum(p["obstruction"], InterveningObstruction, "obstruction"),
            *_json_enum(p["relocated_to"], RelocatedOrigin, "relocated_to"),
        ],
    )
    return UnseenOriginRelocationFact(
        placement=UnseenPlacement(p["placement"]),
        obstruction=InterveningObstruction(p["obstruction"]),
        relocated_to=RelocatedOrigin(p["relocated_to"]),
    )


def _build_cover_defensive_bonus(p: Mapping[str, Any]) -> CoverDefensiveBonusFact:
    _reject(
        FactFamily.COVER_DEFENSIVE_BONUS,
        [
            *_json_enum(p["degree"], CoverDegree, "degree"),
            *_int_field(p["bonus"], "bonus"),
            *_json_enum(p["to_defense"], CoverDefense, "to_defense"),
            *_json_enum(p["to_saving_throw"], AbilityScore, "to_saving_throw"),
        ],
    )
    return CoverDefensiveBonusFact(
        degree=CoverDegree(p["degree"]),
        bonus=p["bonus"],
        to_defense=CoverDefense(p["to_defense"]),
        to_saving_throw=AbilityScore(p["to_saving_throw"]),
    )


def _build_cover_targeting_prohibition(
    p: Mapping[str, Any],
) -> CoverTargetingProhibitionFact:
    _reject(
        FactFamily.COVER_TARGETING_PROHIBITION,
        [
            *_json_enum(p["degree"], CoverDegree, "degree"),
            *_json_enum(p["prohibits"], TargetingProhibition, "prohibits"),
        ],
    )
    return CoverTargetingProhibitionFact(
        degree=CoverDegree(p["degree"]),
        prohibits=TargetingProhibition(p["prohibits"]),
    )


def _build_cover_provision(p: Mapping[str, Any]) -> CoverProvisionFact:
    _reject(
        FactFamily.COVER_PROVISION,
        [
            *_json_enum(p["degree"], CoverDegree, "degree"),
            *_json_enum(p["offered_by"], CoverOfferor, "offered_by"),
            *_json_enum(p["coverage"], CoverageThreshold, "coverage"),
        ],
    )
    return CoverProvisionFact(
        degree=CoverDegree(p["degree"]),
        offered_by=CoverOfferor(p["offered_by"]),
        coverage=CoverageThreshold(p["coverage"]),
    )


def _build_cover_benefit_origin(p: Mapping[str, Any]) -> CoverBenefitOriginFact:
    _reject(
        FactFamily.COVER_BENEFIT_ORIGIN,
        [
            *_json_enum(p["interaction"], CoveredInteraction, "interaction"),
            *_json_enum(p["requires_origin"], BenefitOriginSide, "requires_origin"),
        ],
    )
    return CoverBenefitOriginFact(
        interaction=CoveredInteraction(p["interaction"]),
        requires_origin=BenefitOriginSide(p["requires_origin"]),
    )


def _build_cover_degree_selection(p: Mapping[str, Any]) -> CoverDegreeSelectionFact:
    _reject(
        FactFamily.COVER_DEGREE_SELECTION,
        [
            *_json_enum(p["selects"], CoverDegreeSelection, "selects"),
            *_json_enum(p["combination"], CoverDegreeCombination, "combination"),
        ],
    )
    return CoverDegreeSelectionFact(
        selects=CoverDegreeSelection(p["selects"]),
        combination=CoverDegreeCombination(p["combination"]),
    )


# Schema 11, batch ``speed-1``.
def _build_speed_definition(p: Mapping[str, Any]) -> SpeedDefinitionFact:
    _reject(
        FactFamily.SPEED_DEFINITION,
        [
            *_json_enum(p["unit"], DistanceUnit, "unit"),
            *_json_enum(p["window"], MovementWindow, "window"),
        ],
    )
    return SpeedDefinitionFact(
        unit=DistanceUnit(p["unit"]),
        window=MovementWindow(p["window"]),
    )


def _build_movement_depletion(p: Mapping[str, Any]) -> MovementDepletionFact:
    raw = p["until"]
    if not isinstance(raw, list):
        raise MalformedFactPayloadError("until is not a list")
    findings = [
        *_json_enum(p["depletes"], MovementAllowanceBasis, "depletes"),
        *_json_enum(p["resolution"], MovementDepletionResolution, "resolution"),
    ]
    for i, terminator in enumerate(raw):
        findings.extend(
            _json_enum(terminator, MovementDepletionTerminator, f"until[{i}]")
        )
    _reject(FactFamily.MOVEMENT_DEPLETION, findings)
    return MovementDepletionFact(
        depletes=MovementAllowanceBasis(p["depletes"]),
        until=tuple(MovementDepletionTerminator(t) for t in raw),
        resolution=MovementDepletionResolution(p["resolution"]),
    )


def _build_speed_selection(p: Mapping[str, Any]) -> SpeedSelectionFact:
    _reject(
        FactFamily.SPEED_SELECTION,
        _json_enum(p["permits"], SpeedSelection, "permits"),
    )
    return SpeedSelectionFact(permits=SpeedSelection(p["permits"]))


def _build_speed_switch_limit(p: Mapping[str, Any]) -> SpeedSwitchLimitFact:
    _reject(
        FactFamily.SPEED_SWITCH_LIMIT,
        [
            *_json_enum(p["accounting"], SpeedSwitchAccounting, "accounting"),
            *_json_enum(p["when_nonpositive"], SpeedSwitchOutcome, "when_nonpositive"),
        ],
    )
    return SpeedSwitchLimitFact(
        accounting=SpeedSwitchAccounting(p["accounting"]),
        when_nonpositive=SpeedSwitchOutcome(p["when_nonpositive"]),
    )


def _build_speed_change_propagation(
    p: Mapping[str, Any],
) -> SpeedChangePropagationFact:
    _reject(
        FactFamily.SPEED_CHANGE_PROPAGATION,
        [
            *_json_enum(p["to"], SpeedPropagationScope, "to"),
            *_json_enum(p["magnitude"], SpeedPropagationMagnitude, "magnitude"),
            *_json_enum(p["duration"], SpeedPropagationDuration, "duration"),
        ],
    )
    return SpeedChangePropagationFact(
        to=SpeedPropagationScope(p["to"]),
        magnitude=SpeedPropagationMagnitude(p["magnitude"]),
        duration=SpeedPropagationDuration(p["duration"]),
    )


def _build_special_speed(p: Mapping[str, Any]) -> SpecialSpeedFact:
    _reject(
        FactFamily.SPECIAL_SPEED,
        [
            *_json_enum(p["mode"], MovementMode, "mode"),
            *_json_enum(p["listing"], SpecialSpeedListing, "listing"),
        ],
    )
    return SpecialSpeedFact(
        mode=MovementMode(p["mode"]),
        listing=SpecialSpeedListing(p["listing"]),
    )


def _build_movement_composition(
    p: Mapping[str, Any],
) -> MovementCompositionFact:
    _reject(
        FactFamily.MOVEMENT_COMPOSITION,
        _json_enum(p["composes"], MovementComposition, "composes"),
    )
    return MovementCompositionFact(composes=MovementComposition(p["composes"]))


_FACT_BUILDERS: dict[FactFamily, Callable[[Mapping[str, Any]], MechanicalFact]] = {
    FactFamily.ABILITY_CHECK: _build_ability_check,
    FactFamily.ACTION_ECONOMY: _build_action_economy,
    FactFamily.ACTION_RESTRICTION: _build_action_restriction,
    FactFamily.ADVANTAGE: _build_advantage,
    FactFamily.ATTACK_ROLL: _build_attack_roll,
    FactFamily.AUTOMATIC_OUTCOME: _build_automatic_outcome,
    FactFamily.CONDITION_EFFECT: _build_condition_effect,
    FactFamily.CONDITION_LEVEL: _build_condition_level,
    FactFamily.MOVEMENT_COST: _build_movement_cost,
    FactFamily.MOVEMENT_PERMISSION: _build_movement_permission,
    FactFamily.MOVEMENT_TRANSPORT: _build_movement_transport,
    FactFamily.QUANTITY_MULTIPLIER: _build_quantity_multiplier,
    FactFamily.SENSORY_CAPABILITY: _build_sensory_capability,
    FactFamily.TRANSFORMATION: _build_transformation,
    FactFamily.CRITICAL_HIT_RULE: _build_critical_hit_rule,
    FactFamily.CREATURE_ABILITY_SCORE: _build_creature_ability_score,
    FactFamily.CREATURE_CHALLENGE: _build_creature_challenge,
    FactFamily.CREATURE_DEFENSE: _build_creature_defense,
    FactFamily.CREATURE_SPEED: _build_creature_speed,
    FactFamily.DAMAGE: _build_damage,
    FactFamily.DAMAGE_RESPONSE: _build_damage_response,
    FactFamily.EQUIPMENT_DESCRIPTOR: _build_equipment_descriptor,
    FactFamily.HEALING: _build_healing,
    FactFamily.PROFICIENCY_APPLICATION: _build_proficiency_application,
    FactFamily.PROFICIENCY_BONUS_BAND: _build_proficiency_bonus_band,
    FactFamily.PROFICIENCY_BONUS_OPERATION_LIMIT: (
        _build_proficiency_bonus_operation_limit
    ),
    FactFamily.PROFICIENCY_BONUS_USE: _build_proficiency_bonus_use,
    FactFamily.PROGRESSION_ENTRY: _build_progression_entry,
    FactFamily.RESOURCE_RECOVERY: _build_resource_recovery,
    FactFamily.SCALING: _build_scaling,
    FactFamily.SPEED_MODIFICATION: _build_speed_modification,
    FactFamily.SPELL_DESCRIPTOR: _build_spell_descriptor,
    FactFamily.SPELL_LIST_QUALIFIER: _build_spell_list_qualifier,
    FactFamily.SPELL_SLOT_PROGRESSION: _build_spell_slot_progression,
    FactFamily.STATE_EFFECT: _build_state_effect,
    FactFamily.WEAPON_PROPERTY: _build_weapon_property,
    FactFamily.WEAPON_CATEGORY: _build_weapon_category,
    FactFamily.WEAPON_MASTERY: _build_weapon_mastery,
    FactFamily.CONDITION_REMOVAL_RESTRICTION: _build_removal_restriction,
    FactFamily.DAMAGE_MODIFICATION: _build_damage_modification,
    FactFamily.DERIVED_QUANTITY: _build_derived_quantity,
    FactFamily.EFFECT_TERMINATION: _build_effect_termination,
    FactFamily.ACTION_ALLOWANCE: _build_action_allowance,
    FactFamily.ACTIVATION_COST_ELIGIBILITY: _build_activation_cost_eligibility,
    FactFamily.EFFECT_DURATION: _build_effect_duration,
    FactFamily.EQUIPMENT_CHANGE: _build_equipment_change,
    FactFamily.MOVEMENT_ALLOWANCE: _build_movement_allowance,
    FactFamily.MOVEMENT_INTERLEAVE: _build_movement_interleave,
    FactFamily.REACTION_PROVOCATION: _build_reaction_provocation,
    FactFamily.RECURRING_ACTION_REQUIREMENT: _build_recurring_action_requirement,
    FactFamily.RESOURCE_EXPENDITURE: _build_resource_expenditure,
    FactFamily.RETRY_RESTRICTION: _build_retry_restriction,
    FactFamily.SUSTAINED_STATE_REQUIREMENT: _build_sustained_state_requirement,
    FactFamily.TRIGGERED_RESOLUTION: _build_triggered_resolution,
    FactFamily.SIZE_KEYED_QUANTITY: _build_size_keyed_quantity,
    FactFamily.DEFAULT_ATTITUDE: _build_default_attitude,
    FactFamily.AREA_ORIGIN: _build_area_origin,
    FactFamily.AREA_DIMENSION_REQUIREMENT: _build_area_dimension_requirement,
    FactFamily.AREA_ORIGIN_INCLUSION: _build_area_origin_inclusion,
    FactFamily.AREA_WIDTH_RELATION: _build_area_width_relation,
    FactFamily.AREA_ORIGIN_MOVEMENT: _build_area_origin_movement,
    FactFamily.BLOCKED_LINE_EXCLUSION: _build_blocked_line_exclusion,
    FactFamily.UNSEEN_ORIGIN_RELOCATION: _build_unseen_origin_relocation,
    FactFamily.COVER_DEFENSIVE_BONUS: _build_cover_defensive_bonus,
    FactFamily.COVER_TARGETING_PROHIBITION: _build_cover_targeting_prohibition,
    FactFamily.COVER_PROVISION: _build_cover_provision,
    FactFamily.COVER_BENEFIT_ORIGIN: _build_cover_benefit_origin,
    FactFamily.COVER_DEGREE_SELECTION: _build_cover_degree_selection,
    FactFamily.SPEED_DEFINITION: _build_speed_definition,
    FactFamily.MOVEMENT_DEPLETION: _build_movement_depletion,
    FactFamily.SPEED_SELECTION: _build_speed_selection,
    FactFamily.SPEED_SWITCH_LIMIT: _build_speed_switch_limit,
    FactFamily.SPEED_CHANGE_PROPAGATION: _build_speed_change_propagation,
    FactFamily.SPECIAL_SPEED: _build_special_speed,
    FactFamily.MOVEMENT_COMPOSITION: _build_movement_composition,
}

# ---------------------------------------------------------------------------
# Schema 19 -- builders, checks and declared invariants
# ---------------------------------------------------------------------------
#
# The schema-19 families are built and checked from their declared fields:
# every field is a typed dataclass field, a payload's key set must equal the
# field set exactly, nothing is coerced, and a field typed with an accepted fact
# class is built by that family's accepted builder (``fact_from_payload``) and
# checked by its accepted check. Reflection over declared fields is safe here
# for the reason ``_shape`` is: the grammar it walks is closed, and anything it
# cannot describe raises instead of passing through.

_SCHEMA_19_FACT_CLASSES: tuple[type[Any], ...] = (
    CreatureAttackFact,
    CreatureSaveEffectFact,
    CreatureMultiattackFact,
    CreatureEntryUsageFact,
    CreatureEntryReferenceFact,
    CreatureObserverCheckFact,
    CreatureConditionGrantFact,
    CreatureSaveOverrideFact,
    CreatureSaveDamageOverrideFact,
    CreatureRollModifierFact,
    CreatureHitPointRegainProhibitionFact,
    CheckRequirementRemovalFact,
    ZeroHitPointSaveFact,
    CreatureSizeFact,
    CreatureConditionalDefenseFact,
    CreatureDefenseParameterizedFact,
    ClauseBranchFact,
    ClausePredicateFact,
    ClauseGrappleFact,
    ClauseConditionFact,
    ClauseTimedConditionFact,
    ClauseLinkedConditionFact,
    ClauseConditionUntilRepeatFact,
    ClauseConditionEndsFact,
    ClauseConditionEndsEarlyFact,
    ClauseEffectEndsFact,
    ClauseEffectLastsFact,
    ClauseRepeatSaveFact,
    ClauseRepeatSaveLimitFact,
    ClauseTemporaryImmunityFact,
    ClauseNestedSaveFact,
    ClauseNestedSaveTriggerFact,
    ClauseTimedSpeedChangeFact,
    ClauseTimedAcModifierFact,
    ClauseNextRollModifierFact,
    ClauseD20TestPenaltyDieFact,
    ClausePenaltyDieApplicationFact,
    ClauseRollModifierFact,
    ClauseDamageRollPenaltyFact,
    ClauseDamageBranchFact,
    ClauseChoiceTypedDamageFact,
    ClauseConditionalDamageFact,
    ClausePeriodicDamageFact,
    ClausePeriodicHitPointLossFact,
    ClauseHitPointRegainProhibitionFact,
    ClauseHitPointsSetFact,
    ClauseZeroHitPointOutcomeFact,
    ClauseNamedEffectFact,
    ClauseForcedMovementFact,
    ClauseFollowUpAttackFact,
    ClauseTargetingRestrictionFact,
    ClauseDamageQualificationFact,
    ClauseReturningWeaponFact,
    ClauseSaveSuccessFact,
    ClauseSaveTimingFact,
    ClauseSelfSavePredicateFact,
    ClauseSourceMovementFact,
    ClauseTriggerFact,
    ClauseRescueCheckFact,
    ClauseAreaOriginPointFact,
    ClauseAuraFact,
    WeaponRangeClassFact,
    AttackRollAbilityFact,
    NaturalRollOutcomeFact,
    InitiativeRollFact,
    DamageRollRuleFact,
    CriticalDamageFact,
    TemporaryHitPointAbsorptionFact,
    HitPointBoundFact,
    ZeroHitPointOutcomeFact,
    MassiveDamageFact,
    DeathSavingThrowFact,
    DeathSaveNaturalRollFact,
    DamageAtZeroHitPointsFact,
    StabilizationFact,
    StableStateFact,
    KnockoutAlternativeFact,
    RestDurationFact,
    AttackAbilityOptionFact,
    AbilityScoreRequirementFact,
    LightExtraAttackFact,
    AmmunitionPerActivationFact,
    RangeBandRuleFact,
    ReachExtensionFact,
    ThrownAttackFact,
    HandsRequiredFact,
    VersatileDamageFact,
    AmmunitionExpenditureFact,
    MasteryEffectFact,
    ToolEntryFact,
    ToolVariantsFact,
    ToolActivityFact,
    CreatureAttackNotationFact,
    CreatureSaveNotationFact,
    DamageNotationOptionFact,
    MultiattackRuleFact,
    UsageLimitRuleFact,
    LegendaryActionRuleFact,
    SpellAttackModifierFormulaFact,
    SpellSaveDcFormulaFact,
    SpellcastingAbilityFact,
    DifficultyBandFact,
    SkillProficiencyChoiceFact,
    MulticlassSkillProficiencyChoiceFact,
    SkillProficiencyGrantFact,
    SavingThrowProficiencyGrantFact,
    WeaponProficiencyGrantFact,
    ArmorTrainingGrantFact,
    ToolProficiencyGrantFact,
    ToolProficiencyChoiceFact,
    MulticlassProficiencyGrantFact,
    WeaponAndArmorGrantFact,
    WeaponMasteryChoiceFact,
    FeatPrerequisiteFact,
    FeatChoiceFact,
    FeatGrantFact,
    AbilityIncreaseChoiceFact,
    AbilityIncreaseRuleFact,
    ExpertiseRuleFact,
    ExpertiseChoiceFact,
    ArmorClassFormulaFact,
    ShieldBonusFact,
    BaseArmorClassFact,
    BaseArmorClassExclusivityFact,
    ArmorTrainingPenaltyFact,
    ShieldTrainingRequirementFact,
)


def _declared_from_json(annotation: object, value: object, where: str) -> object:
    """Build one declared field from its stored JSON value, exactly."""
    origin, args = get_origin(annotation), get_args(annotation)
    if origin in (Union, UnionType):
        inner = next(a for a in args if a is not type(None))
        return None if value is None else _declared_from_json(inner, value, where)
    if origin in (tuple, list):
        (item,) = (a for a in args if a is not Ellipsis)
        if type(value) is not list:
            raise MalformedFactPayloadError(
                f"{where} must be an array, got {type(value).__name__}"
            )
        return tuple(
            _declared_from_json(item, v, f"{where}[{i}]") for i, v in enumerate(value)
        )
    if annotation in (bool, int, str):
        if type(value) is not annotation:
            raise MalformedFactPayloadError(
                f"{where} must be {_PRIMITIVE_SHAPES[cast(type, annotation)]}, got "
                f"{type(value).__name__}"
            )
        return value
    if isinstance(annotation, type) and issubclass(annotation, StrEnum):
        _reject_at(where, _json_enum(value, annotation, where))
        return annotation(cast(str, value))
    if isinstance(annotation, type) and is_dataclass(annotation):
        family = getattr(annotation, "FAMILY", None)
        if isinstance(family, FactFamily):
            # A nested accepted shape: its own accepted builder, under its own
            # declared family, so it is never a second spelling of it.
            if type(value) is not dict or "family" in value:
                raise MalformedFactPayloadError(
                    f"{where} must be an untagged {family.value} object"
                )
            return fact_from_payload({**value, "family": family.value})
        p = _json_object(value, tuple(f.name for f in fields(annotation)), where)
        hints = get_type_hints(annotation)
        return annotation(
            **{
                f.name: _declared_from_json(
                    hints[f.name], p[f.name], f"{where}.{f.name}"
                )
                for f in fields(annotation)
            }
        )
    raise UnsupportedRepresentationShapeError(
        f"{where}: {annotation!r} has no schema-19 builder"
    )


def _build_declared(cls: type[Any]) -> Callable[[Mapping[str, Any]], MechanicalFact]:
    def build(p: Mapping[str, Any]) -> MechanicalFact:
        hints = get_type_hints(cls)
        family = cast(FactFamily, cls.FAMILY)
        return cast(
            MechanicalFact,
            cls(
                **{
                    f.name: _declared_from_json(
                        hints[f.name], p[f.name], f"{family.value}.{f.name}"
                    )
                    for f in fields(cls)
                }
            ),
        )

    return build


#: The source-valid domain of every integer field schema 19 declares, by
#: owner then field: the least value the field can state, or ``SIGNED`` for a
#: printed bonus, modifier or delta. A sequence of integers takes its element
#: domain from the same row. Completeness is asserted at import, so an integer
#: field nobody gave a domain fails the build rather than admitting anything.
SIGNED = "signed"
_SCHEMA_19_INT_DOMAINS: dict[type, dict[str, int | str]] = {
    ElapsedSpan: {"amount": 1},
    EndingEvent: {"by_creature_within_ft": 1},
    DamageTerm: {"average": 0, "constant": 0},
    DamageWhen: {"source_moved_straight_toward_target_ft_min": 1},
    ConditionalDamage: {"replaces_hit_damage_index": 0},
    ForcedMove: {"distance_ft": 1, "distance_ft_up_to": 1},
    RiderSave: {"dc": 1},
    Rider: {"escape_dc": 1},
    SaveArea: {"size_ft": 1, "width_ft": 1, "height_ft": 1},
    SaveTargets: {
        "count": 1,
        "origin_point_within_ft": 1,
        "within_ft": 1,
        "swallow_capacity": 1,
        "at_hit_points": 0,
    },
    EntryOption: {"spell_level": 1},
    MultiattackPart: {"count": 1},
    MultiattackReplacement: {"replaces": 1},
    CheckSpec: {"dc": 1},
    ContributorPredicate: {"ally_within_ft_of_target": 1},
    DamagePlusDc: {"base": 0},
    ZeroHitPointOnSuccess: {"set_hit_points": 0},
    LeveledArmorClass: {"base": 0, "per_spell_level": 0},
    PerLevelAbove: {"amount": 1, "level": 1},
    SizeKeyedHitPoints: {"medium_or_smaller": 1, "large": 1, "huge": 1},
    ParameterizedHitPoints: {"base": 1, "per_spell_level": 1},
    ToolChoice: {"count": 1},
    SubclassEligibility: {"minimum_class_level": 1},
    AbilityMinimum: {"score": 1},
    LevelCount: {"level": 1, "count": 1},
    DeathSaveTiming: {"at_hit_points": 0},
    StableRecovery: {"regain_hit_points": 1},
    AmmunitionRecovery: {"minutes": 1},
    MasteryDc: {"base": 0},
    GrappleAppendages: {"of": 1},
    CreatureAttackFact: {
        "attack_bonus": SIGNED,
        "reach_ft": 1,
        "normal_range_ft": 1,
        "long_range_ft": 1,
    },
    CreatureSaveEffectFact: {"dc": 1},
    CreatureEntryUsageFact: {"uses": 1, "in_lair": 1, "minimum_d6": 1},
    CreatureDefenseParameterizedFact: {"armor_class": 0},
    _ClauseLocus: {"piece": 0, "under_predicates": 0},
    ClausePredicateFact: {
        "source_moved_straight_toward_target_ft_min": 1,
        "target_hit_points_at_most": 0,
    },
    ClauseGrappleFact: {"escape_dc": 1},
    ClauseRepeatSaveLimitFact: {"automatic_success_after_minutes": 1},
    ClauseTemporaryImmunityFact: {"hours": 1},
    ClauseNestedSaveFact: {"dc": 1},
    ClauseTimedSpeedChangeFact: {"feet": 0},
    ClauseTimedAcModifierFact: {"modifier": SIGNED},
    ClauseNextRollModifierFact: {"uses": 1},
    ClauseD20TestPenaltyDieFact: {"count": 1},
    ClauseDamageRollPenaltyFact: {"average": 0},
    ClauseChoiceTypedDamageFact: {"average": 0},
    ClauseConditionalDamageFact: {
        "replaces_hit_damage_index": 0,
        "unconditional_hit_damage_indices": 0,
    },
    ClausePeriodicHitPointLossFact: {"average": 0},
    ClauseHitPointsSetFact: {"to": 0},
    ClauseFollowUpAttackFact: {"count": 1},
    ClauseForcedMovementFact: {"distance_ft": 1, "distance_ft_up_to": 1},
    ClauseReturningWeaponFact: {"or_hovers_within_ft": 1},
    ClauseRescueCheckFact: {"actor_within_ft": 1},
    ClauseAreaOriginPointFact: {"within_ft": 1},
    ClauseAuraFact: {"emanation_ft": 1},
    NaturalRollOutcomeFact: {"face": 1},
    DamageRollRuleFact: {"minimum_damage": 0},
    CriticalDamageFact: {"damage_dice_multiplier": 1},
    HitPointBoundFact: {"minimum_current": 0},
    DeathSavingThrowFact: {
        "failures_to_die": 1,
        "success_minimum": 1,
        "successes_to_stable": 1,
    },
    DeathSaveNaturalRollFact: {"face": 1, "failures": 1, "regain_hit_points": 1},
    DamageAtZeroHitPointsFact: {"failures": 1, "critical_hit_failures": 1},
    StabilizationFact: {"target_at_hit_points": 0},
    KnockoutAlternativeFact: {"set_hit_points": 0},
    RestDurationFact: {"hours": 1},
    AbilityScoreRequirementFact: {"minimum": 1},
    AmmunitionPerActivationFact: {"maximum": 1},
    ReachExtensionFact: {"feet": 1},
    HandsRequiredFact: {"hands": 1},
    VersatileDamageFact: {"hands": 1},
    AmmunitionExpenditureFact: {"per_attack": 1},
    MasteryEffectFact: {
        "second_target_within_ft": 1,
        "distance_ft_up_to": 1,
        "speed_reduction_ft": 1,
        "maximum_reduction_ft": 1,
    },
    CreatureAttackNotationFact: {"targets": 1},
    SpellSaveDcFormulaFact: {"base": 0},
    DifficultyBandFact: {"dc": 1},
    SkillProficiencyChoiceFact: {"count": 1},
    MulticlassSkillProficiencyChoiceFact: {"count": 0},
    ToolProficiencyChoiceFact: {"count": 1},
    WeaponMasteryChoiceFact: {"kinds_of_weapons": 1},
    FeatPrerequisiteFact: {"minimum_character_level": 1},
    FeatChoiceFact: {"count": 1, "count_per_gain": 1},
    AbilityIncreaseChoiceFact: {"patterns": 1, "maximum_score": 1},
    AbilityIncreaseRuleFact: {"patterns": 1, "maximum_score": 1},
    ExpertiseRuleFact: {"proficiency_bonus_multiplier": 1},
    ExpertiseChoiceFact: {"count_per_gain": 1},
    ArmorClassFormulaFact: {"base": 0, "dexterity_maximum": 0, "strength_minimum": 1},
    ShieldBonusFact: {"bonus": 0},
    BaseArmorClassFact: {"base": 0},
    BaseArmorClassExclusivityFact: {"maximum": 1},
    # Schema 22 (CRD Issue 15b C9): a printed skill total.
    CreatureSkillBonus: {"bonus": SIGNED},
    # Schema 24 (CRD Issue 15d C11): a printed Initiative modifier and score.
    CreatureInitiativeFact: {"modifier": SIGNED, "score": 0},
    # Schema 25 (CRD Issue 15d C13): printed Hit Point amounts and levels.
    ClassHitPointsFact: {"base": 1},
    LevelHitPointGainFact: {"minimum_total": 1},
    HitPointMaximumIncreaseFact: {"amount": 1},
    MulticlassHitPointsFact: {"level_1_hit_points_at_character_level": 1},
    # Schema 26 (CRD Issue 15d C14): a printed level, its XP threshold (the
    # level 1 row prints 0) and its Proficiency Bonus.
    CharacterAdvancementRowFact: {
        "level": 1,
        "experience_points": 0,
        "proficiency_bonus": 1,
    },
    # Schema 27 (CRD Issue 15d C15): a printed least ability score.
    MulticlassPrerequisiteFact: {"minimum_score": 1},
    # Schema 28 (CRD Issue 15d C16): printed XP; a creature with no CR prints 0.
    CreatureExperiencePointsFact: {"experience_points": 0, "in_lair": 1},
    # Schema 29 (CRD Issue 15d C17): a use expends and a rest regains at least one.
    FeatureUsesFact: {"expended_per_use": 1},
    UseRegain: {"uses": 1},
    # Schema 31 (CRD Issue 15d C19): Hit Points and hours a rest prints.
    RestStartRequirementFact: {"minimum_hit_points": 1},
    RestMinimumDurationFact: {"at_least_hours": 1},
    RestInterrupter: {"hours": 1},
    LevelBonus: {"level": 1, "bonus": 1},
    RestInterruptionFact: {"if_rested_at_least_hours": 1},
    RestResumptionFact: {"added_hours_per_interruption": 1},
    RestActivityFact: {"sleep_at_least_hours": 1, "light_activity_at_most_hours": 1},
    RestAlternativeFact: {"finish_in_hours": 1},
    HeroicInspirationLimitFact: {"at_most": 1},
    UnarmoredArmorClassFact: {"base": 1},
    # Schema 32 (CRD Issue 15d C20): a printed DC, its step and a multiple.
    ZeroHitPointSaveOptionFact: {"dc": 1, "dc_increase_per_later_use": 1},
    ClassLevelMultiple: {"times": 1},
    # Schema 33 (CRD Issue 15d C21): Hit Points regained and the gate.
    CreatureRegenerationFact: {"hit_points": 1, "minimum_hit_points": 1},
    # Schema 34 (CRD Issue 15d C22): a granted Speed and an increase, in feet.
    SpeedGrantFact: {"feet": 1},
    SpeedIncreaseFact: {"feet": 1},
    # Schema 35 (CRD Issue 15d C23): a distance, a d20 face, a count of dice.
    DamageTriggeredAttackFact: {"from_creature_within_ft": 1},
    DieRerollFact: {"on_face": 1},
    AdvantageDieAlterationLimitFact: {"at_most_dice": 1},
    # A reach in feet, and the damage formula's printed base (1).
    AttackReachFact: {"reach_feet": 1},
    FormulaAttackFact: {"damage_base": 0},
    # Schema 36 (CRD Issue 15d C24): printed amounts, floors, counts, a distance.
    TurnStartHitPointRegainFact: {"base": 1, "minimum_hit_points": 1},
    AbilityCheckBonusFact: {"minimum": 1},
    ZeroHitPointAlternativeFact: {"hit_points": 1},
    UsesUntilRestFact: {"uses": 1},
    KillTemporaryHitPointsFact: {"minimum": 1, "also_others_within_ft": 1},
    SlowedDescentFact: {"feet_per_round": 1},
    # Schema 37 (CRD Issue 15d C25): distances, floors and counts.
    FeatureAuraFact: {"emanation_ft": 1},
    AuraSaveBonusFact: {"minimum": 1},
    AuraBenefitExclusivityFact: {"at_most": 1},
    AuraSizeReplacementFact: {"emanation_ft": 1},
    # Schema 38 (CRD Issue 15d C26): bonuses, faces, counts and thresholds.
    WeaponAttackRollBonusFact: {"bonus": 1},
    ArmoredArmorClassBonusFact: {"bonus": 1},
    DamageDieFloorFact: {"faces_at_most": 1, "treated_as": 2},
    FightingStyleFeatChoiceFact: {"count": 1},
    FightingStyleCantripOptionFact: {"cantrips": 1},
    CreatureLimbSeveranceFact: {
        "minimum_damage_during_turn": 1,
        "limbs_per_trigger": 1,
        "exhaustion_levels_per_missing_limb": 1,
    },
    # Schema 39 (CRD Issue 15d C27): bonuses, a distance and a count.
    CreatureHitArmorClassReactionFact: {"armor_class_bonus": 1},
    CreatureRollBonusReactionFact: {"bonus": 1, "also_others_within_ft": 1},
    CreatureReactionAllowanceFact: {"reactions_per_turn": 1},
}


def _int_leaves(annotation: object) -> bool:
    """Whether *annotation* is an integer, optionally, or a sequence of them."""
    origin, args = get_origin(annotation), get_args(annotation)
    if origin in (Union, UnionType, tuple, list):
        return any(_int_leaves(a) for a in args if a not in (type(None), Ellipsis))
    return annotation is int


def _domain_of(cls: type, field_name: str) -> int | str:
    for owner in cls.__mro__:
        domain = _SCHEMA_19_INT_DOMAINS.get(owner, {}).get(field_name)
        if domain is not None:
            return domain
    raise AssertionError(f"{cls.__name__}.{field_name} has no declared integer domain")


def _schema_19_declared_classes() -> list[type]:
    seen: list[type] = []

    def walk(cls: type) -> None:
        if (
            cls in seen
            or cls in (DiceExpression, Rational)
            or isinstance(getattr(cls, "FAMILY", None), FactFamily)
            and cls not in _SCHEMA_19_FACT_CLASSES
        ):
            return
        seen.append(cls)
        hints = get_type_hints(cls)
        for f in fields(cls):
            for a in (hints[f.name], *get_args(hints[f.name])):
                for b in (a, *get_args(a)):
                    if isinstance(b, type) and is_dataclass(b):
                        walk(b)

    for cls in _SCHEMA_19_FACT_CLASSES:
        walk(cls)
    return seen


def _domain_findings(value: object, domain: int | str, where: str) -> list[str]:
    if domain == SIGNED or not _is_int(value):
        return []
    if cast(int, value) < cast(int, domain):
        return [f"{where} {value} is below its least source-valid value {domain}"]
    return []


def _declared_typed_findings(
    annotation: object, value: object, where: str, domain: int | str = SIGNED
) -> list[str]:
    """Check one declared field of a built object, exactly, then its rules.

    An integer is checked against its declared source-valid ``domain``; a
    nested accepted value object (``DiceExpression``, ``Rational``) is checked
    by its accepted validator, so neither is admitted on type alone.
    """
    origin, args = get_origin(annotation), get_args(annotation)
    if origin in (Union, UnionType):
        inner = next(a for a in args if a is not type(None))
        return (
            []
            if value is None
            else _declared_typed_findings(inner, value, where, domain)
        )
    if origin in (tuple, list):
        (item,) = (a for a in args if a is not Ellipsis)
        if type(value) is not tuple:
            return [f"{where} must be a tuple, got {type(value).__name__}"]
        return [
            finding
            for i, v in enumerate(value)
            for finding in _declared_typed_findings(item, v, f"{where}[{i}]", domain)
        ]
    if annotation is bool:
        return _bool_field(value, where)
    if annotation is int:
        return _int_field(value, where) or _domain_findings(value, domain, where)
    if annotation is DiceExpression:
        return _check_dice(value, where)
    if annotation is Rational:
        return _check_rational(value, where)
    if annotation is str:
        return _str_field(value, where)
    if isinstance(annotation, type) and issubclass(annotation, StrEnum):
        return _enum_field(value, annotation, where)
    if isinstance(annotation, type) and is_dataclass(annotation):
        if type(value) is not annotation:
            return [
                f"{where} must be {annotation.__name__}, got {type(value).__name__}"
            ]
        family = getattr(annotation, "FAMILY", None)
        if isinstance(family, FactFamily):
            return [f"{where}: {x}" for x in _FACT_INVARIANTS[family](value)]
        hints = get_type_hints(annotation)
        findings = [
            finding
            for f in fields(annotation)
            for finding in _declared_typed_findings(
                hints[f.name],
                getattr(value, f.name),
                f"{where}.{f.name}",
                (
                    _domain_of(annotation, f.name)
                    if _int_leaves(hints[f.name])
                    else SIGNED
                ),
            )
        ]
        rule = _SCHEMA_19_SHAPE_RULES.get(annotation)
        return findings or ([f"{where}: {x}" for x in rule(value)] if rule else [])
    return [f"{where}: {annotation!r} has no schema-19 check"]


def _check_declared(fact: Any) -> list[str]:
    cls = type(fact)
    hints = get_type_hints(cls)
    findings = [
        finding
        for f in fields(cls)
        for finding in _declared_typed_findings(
            hints[f.name],
            getattr(fact, f.name),
            f.name,
            _domain_of(cls, f.name) if _int_leaves(hints[f.name]) else SIGNED,
        )
    ]
    if findings:
        return findings
    rule = _SCHEMA_19_FAMILY_RULES.get(cast(FactFamily, cls.FAMILY))
    return rule(fact) if rule else []


def _stated(value: object) -> bool:
    """Stated means not None, not an empty tuple and not ``False`` -- by
    identity, so an integer 0 is a stated value."""
    return not (value is None or value is False or value == ())


def _exactly_one(
    names: tuple[str, ...], values: tuple[object, ...], what: str
) -> list[str]:
    stated = [n for n, v in zip(names, values, strict=True) if _stated(v)]
    if len(stated) != 1:
        return [f"{what} states exactly one of {list(names)}, got {stated}"]
    return []


def _at_most_one(
    names: tuple[str, ...], values: tuple[object, ...], what: str
) -> list[str]:
    stated = [n for n, v in zip(names, values, strict=True) if _stated(v)]
    if len(stated) > 1:
        return [f"{what} states at most one of {list(names)}, got {stated}"]
    return []


def _rule_attack_bonus(fact: CreatureAttackFact) -> list[str]:
    names = ("attack_bonus", "attack_bonus_formula")
    values = (fact.attack_bonus, fact.attack_bonus_formula)
    if fact.automatic_hit:
        return _at_most_one(names, values, "an automatic-hit attack")
    return _exactly_one(names, values, "an attack")


def _rule_save_dc(fact: CreatureSaveEffectFact) -> list[str]:
    return _exactly_one(
        ("dc", "dc_formula"), (fact.dc, fact.dc_formula), "a save effect"
    )


def _rule_defense_parameterized(fact: CreatureDefenseParameterizedFact) -> list[str]:
    return _exactly_one(
        ("armor_class", "armor_class_formula"),
        (fact.armor_class, fact.armor_class_formula),
        "a parameterized defense",
    )


def _rule_timed_condition(fact: ClauseTimedConditionFact) -> list[str]:
    return _exactly_one(
        ("duration_turn", "duration_span"),
        (fact.duration_turn, fact.duration_span),
        "a timed condition",
    )


def _rule_clause_roll_modifier(fact: ClauseRollModifierFact) -> list[str]:
    return _exactly_one(
        ("effects", "ability_based"),
        (fact.effects, fact.ability_based),
        "a clause roll modifier",
    )


def _rule_skill_choice(
    fact: SkillProficiencyChoiceFact | MulticlassSkillProficiencyChoiceFact,
) -> list[str]:
    return _at_most_one(
        ("from_skills", "from_reference"),
        (fact.from_skills, fact.from_reference),
        "a skill choice",
    )


def _rule_damage_term(term: DamageTerm) -> list[str]:
    return _exactly_one(
        ("damage_type", "damage_type_by_choice"),
        (term.damage_type, term.damage_type_by_choice),
        "a damage term",
    )


def _rule_multiattack_part(part: MultiattackPart) -> list[str]:
    return [
        *_exactly_one(
            ("count", "count_formula"),
            (part.count, part.count_formula),
            "a Multiattack part",
        ),
        *_exactly_one(
            ("attack", "any_of", "uses_one_of"),
            (part.attack, part.any_of, part.uses_one_of),
            "a Multiattack part",
        ),
    ]


def _rule_multiattack_replacement(r: MultiattackReplacement) -> list[str]:
    return _exactly_one(
        ("replaces", "replaces_attack", "replaces_any"),
        (r.replaces, r.replaces_attack, r.replaces_any),
        "a Multiattack replacement",
    )


def _rule_save_targets(t: SaveTargets) -> list[str]:
    return _at_most_one(
        ("origin", "origin_point_within_ft"),
        (t.origin, t.origin_point_within_ft),
        "a save's targets",
    )


def _rule_tool_selector(s: ToolSelector) -> list[str]:
    return _exactly_one(
        ("tool_variants_of", "tool_category", "any_tool_entry"),
        (s.tool_variants_of, s.tool_category, s.any_tool_entry),
        "a tool selector",
    )


def _rule_forced_move(m: ForcedMove) -> list[str]:
    return _exactly_one(
        ("distance_ft", "distance_ft_up_to"),
        (m.distance_ft, m.distance_ft_up_to),
        "a forced movement",
    )


def _rule_parameterized_hit_points(h: ParameterizedHitPoints) -> list[str]:
    findings = _exactly_one(
        ("per_spell_level", "per_spell_level_above", "by_size", "half_of"),
        (h.per_spell_level, h.per_spell_level_above, h.by_size, h.half_of),
        "parameterized Hit Points",
    )
    scaled = h.per_spell_level is not None or h.per_spell_level_above is not None
    if not findings and scaled != (h.base is not None):
        findings.append("parameterized Hit Points state a base exactly when they scale")
    return findings


def _rule_ammunition_supply(fact: AmmunitionSupplyFact) -> list[str]:
    weapons = fact.for_weapons
    if weapons is None:
        return []
    keys = [(w.record_key, w.component_key) for w in weapons]
    if not keys or keys != sorted(set(keys)):
        return ["for_weapons, when stated, is non-empty, distinct and sorted"]
    return []


def _choice_violations(choice: tuple[CreatureTypeKind, ...]) -> list[str]:
    values = [t.value for t in choice]
    if len(values) < 2 or values != sorted(set(values)):
        return ["type_choice is at least two types, distinct and sorted"]
    return []


def _rule_creature_type(fact: CreatureTypeFact) -> list[str]:
    if fact.type is not None:
        if fact.type_choice:
            return ["a creature type states exactly one of type / type_choice"]
        return []
    if not fact.type_choice:
        return ["a creature type states exactly one of type / type_choice"]
    return _choice_violations(fact.type_choice)


def _rule_summoned_creature_type(fact: SummonedCreatureTypeFact) -> list[str]:
    findings = _choice_violations(fact.type_choice)
    if fact.instead_of in fact.type_choice:
        findings.append("type_choice may not offer the instead_of type it replaces")
    keys = [(f.record_key, f.component_key) for f in fact.forms]
    if not keys or keys != sorted(set(keys)):
        findings.append("forms is non-empty, distinct and sorted")
    return findings


def _rule_creature_skills(fact: CreatureSkillsFact) -> list[str]:
    findings = []
    values = [s.skill.value for s in fact.skills]
    if values != sorted(set(values)):
        findings.append("skills is distinct by skill and sorted by skill")
    if any(s.ability is not SKILL_ABILITY[s.skill] for s in fact.skills):
        findings.append("each printed skill bonus is for the skill's usual ability")
    return findings


def _rule_creature_initiative(fact: CreatureInitiativeFact) -> list[str]:
    if (fact.modifier is None) != (fact.score is None):
        return ["an Initiative entry states both modifier and score, or neither"]
    return []


def _rule_created_creature_turn(fact: CreatedCreatureTurnFact) -> list[str]:
    branched = fact.controlled_while_ridden or (
        fact.independent_after_incapacitated_creator
    )
    if branched and fact.turn is not CreatedCreatureTurn.SHARES_CREATOR_COUNT:
        return ["a printed branch is stated only on a shared Initiative count"]
    return []


def _rule_hit_point_maximum_increase(fact: HitPointMaximumIncreaseFact) -> list[str]:
    findings = []
    per_point = fact.per is HitPointIncreasePer.LEVEL_ATTAINED_PER_MODIFIER_POINT
    if per_point != (fact.modifier is not None):
        findings.append(
            "modifier is stated exactly with level_attained_per_modifier_point"
        )
    if fact.class_key is not None and fact.per is not HitPointIncreasePer.LEVEL_GAINED:
        findings.append("class_key is stated only with level_gained")
    return findings


def _rule_class_primary_ability(fact: ClassPrimaryAbilityFact) -> list[str]:
    findings = _exactly_one(
        ("any_of", "all_of"), (fact.any_of, fact.all_of), "a primary ability"
    )
    if len(fact.any_of) == 1:
        findings.append("any_of offers at least two abilities; one is all_of")
    stated = (*fact.any_of, *fact.all_of)
    if len(set(stated)) != len(stated):
        findings.append("a primary ability names each ability at most once")
    return findings


def _rule_multiclass_prerequisite(fact: MulticlassPrerequisiteFact) -> list[str]:
    if not (fact.of_new_class or fact.of_current_classes):
        return ["a multiclass prerequisite applies to the new or the current classes"]
    return []


def _rule_creature_experience_points(fact: CreatureExperiencePointsFact) -> list[str]:
    if fact.in_lair is not None and fact.in_lair == fact.experience_points:
        return ["an in-lair XP equal to the printed XP states no alternative"]
    return []


def _rule_effect_lasts(fact: EffectLastsFact) -> list[str]:
    if fact.duration.until is RecurrenceBoundary.END_OF_DAY:
        return ["an effect lasts to the start or end of a turn, not of a day"]
    return []


def _rule_check_ability_option(fact: CheckAbilityOptionFact) -> list[str]:
    findings = []
    if not fact.skills:
        findings.append("a check ability option names at least one skill")
    # The accepted skill lists' canonical order: alphabetical by value.
    if list(fact.skills) != sorted(set(fact.skills), key=lambda s: s.value):
        findings.append(
            "a check ability option names each skill once, in alphabetical order"
        )
    if any(SKILL_ABILITY[s] is fact.ability for s in fact.skills):
        findings.append(
            "a check ability option names no skill its ability already governs"
        )
    return findings


def _rule_feature_uses(fact: FeatureUsesFact) -> list[str]:
    findings = []
    if not fact.entitlement_key.strip():
        findings.append("feature uses name the column's entitlement key")
    for i, row in enumerate(fact.regain):
        findings += _exactly_one(
            ("uses", "all_uses"), (row.uses, row.all_uses), f"regain[{i}]"
        )
    order = list(RestKind)
    if [r.on for r in fact.regain] != sorted(
        {r.on for r in fact.regain}, key=order.index
    ):
        findings.append("feature uses regain once per rest, in rest order")
    return findings


def _rule_effect_ends_early(fact: EffectEndsEarlyFact) -> list[str]:
    findings = [] if fact.when else ["an early end names at least one event"]
    for i, end in enumerate(fact.when):
        findings += _exactly_one(
            ("dons_armor", "has_condition"),
            (end.dons_armor, end.has_condition),
            f"when[{i}]",
        )
    if len(set(fact.when)) != len(fact.when):
        findings.append("an early end names each event once")
    return findings


def _rule_effect_extension(fact: EffectExtensionFact) -> list[str]:
    findings = [] if fact.by_one_of else ["an extension names at least one means"]
    order = list(EffectExtensionMeans)
    if list(fact.by_one_of) != sorted(set(fact.by_one_of), key=order.index):
        findings.append("an extension names each means once, in printed order")
    if fact.lasts.until is RecurrenceBoundary.END_OF_DAY:
        findings.append("an extension lasts to the start or end of a turn")
    return findings


def _rule_effect_maximum_duration(fact: EffectMaximumDurationFact) -> list[str]:
    if fact.span.or_until is not None:
        return ["a longest duration names no alternative end"]
    return []


def _in_order(values: tuple[Any, ...], order: list[Any]) -> bool:
    """Non-empty, each once, in *order*."""
    return bool(values) and list(values) == sorted(set(values), key=order.index)


def _rule_attack_damage_bonus(fact: AttackDamageBonusFact) -> list[str]:
    findings = []
    if not _in_order(fact.made_with, list(AttackMadeWith)):
        findings.append(
            "an attack damage bonus names each means once, in printed order"
        )
    levels = [row.level for row in fact.bonus_by_level]
    if not levels or levels != sorted(set(levels)):
        findings.append("an attack damage bonus names each level once, ascending")
    return findings


def _rule_effect_prohibition(fact: EffectProhibitionFact) -> list[str]:
    if not _in_order(fact.cannot, list(EffectProhibition)):
        return ["a prohibition names each activity once, in printed order"]
    return []


def _rule_rest_interruption(fact: RestInterruptionFact) -> list[str]:
    findings = []
    if not _in_order(
        tuple(x.event for x in fact.stopped_by), list(RestInterruptionEvent)
    ):
        findings.append("a rest interruption names each event once, in printed order")
    for i, x in enumerate(fact.stopped_by):
        if (x.hours is not None) is not (
            x.event is RestInterruptionEvent.PHYSICAL_EXERTION
        ):
            findings.append(f"stopped_by[{i}] states hours exactly for exertion")
    if (fact.benefits_of is None) is not (fact.if_rested_at_least_hours is None):
        findings.append(
            "an interrupted rest's benefits and the hours they need are stated "
            "together"
        )
    if fact.benefits_of is fact.rest:
        findings.append("an interrupted rest does not confer its own benefits")
    return findings


def _rule_rest_activity(fact: RestActivityFact) -> list[str]:
    if (
        fact.sleep_at_least_hours is None
        and fact.light_activity_at_most_hours is None
        and fact.nothing_more_strenuous_than is None
    ):
        return ["a rest's activity states at least one bound"]
    return []


def _rule_unarmored_armor_class(fact: UnarmoredArmorClassFact) -> list[str]:
    mods = fact.adds_modifiers
    if not mods or len(set(mods)) != len(mods):
        return ["an unarmored Armor Class adds at least one modifier, each once"]
    return []


def _rule_zero_hit_point_save_option(fact: ZeroHitPointSaveOptionFact) -> list[str]:
    if not _in_order(fact.dc_resets_on_finishing, list(RestKind)):
        return ["a save option's DC resets on each rest once, in rest order"]
    return []


def _rule_effect_duration_replacement(
    fact: EffectDurationReplacementFact,
) -> list[str]:
    if fact.lasts.or_until is not None:
        return ["a replaced duration names no alternative end"]
    return []


def _rule_effect_ends_early_replacement(
    fact: EffectEndsEarlyReplacementFact,
) -> list[str]:
    return _rule_effect_ends_early(EffectEndsEarlyFact(when=fact.when))


def _rule_creature_regeneration(fact: CreatureRegenerationFact) -> list[str]:
    findings = []
    if fact.suppressed_by and not _in_order(fact.suppressed_by, list(DamageType)):
        findings.append(
            "a regeneration's suppressing damage types are each once, in order"
        )
    if bool(fact.suppressed_by) != (fact.suppressed_turn is not None):
        findings.append(
            "a regeneration names suppressing damage exactly when it names the "
            "turn it is suppressed on"
        )
    if (
        fact.death_only_if_starts_turn_at_zero_without_regenerating
        and fact.minimum_hit_points is not None
    ):
        findings.append(
            "a regeneration gated on Hit Points above 0 cannot be what keeps its "
            "creature alive at 0"
        )
    return findings


def _rule_speed_grant(fact: SpeedGrantFact) -> list[str]:
    findings = _exactly_one(
        ("feet", "equal_to_speed"),
        (fact.feet, fact.equal_to_speed),
        "a granted Speed",
    )
    if fact.equal_to_speed and fact.mode is MovementMode.WALK:
        findings.append("a Speed equal to the subject's Speed is never Walk")
    return findings


def _rule_speed_increase(fact: SpeedIncreaseFact) -> list[str]:
    findings = _exactly_one(
        ("feet", "feet_by_level"),
        (fact.feet, fact.feet_by_level),
        "a Speed increase",
    )
    levels = [row.level for row in fact.feet_by_level]
    if levels != sorted(set(levels)):
        findings.append("a Speed increase names each level once, ascending")
    if fact.not_wearing and not _in_order(fact.not_wearing, list(ArmorCategory)):
        findings.append("a Speed increase names each armor category once, in order")
    return findings


def _rule_damage_response_grant(fact: DamageResponseGrantFact) -> list[str]:
    findings = []
    if (fact.scope is DamageScope.SPECIFIC) is not (fact.damage_type is not None):
        findings.append("a grant names a damage type exactly when its scope is one")
    if fact.except_types and (
        fact.scope is not DamageScope.ALL
        or not _in_order(fact.except_types, list(DamageType))
    ):
        findings.append(
            "a grant's exceptions qualify all damage, each once, in type order"
        )
    conditional = fact.authority is GrantAuthority.CONDITIONAL
    if conditional is not bool(fact.while_in) or (
        fact.while_in and not _in_order(fact.while_in, list(Illumination))
    ):
        findings.append(
            "a grant states its illumination exactly when conditional, each once, "
            "in order"
        )
    rest_selected = fact.authority is GrantAuthority.REST_SELECTED
    if rest_selected is not bool(fact.selected_after) or (
        fact.selected_after and not _in_order(fact.selected_after, list(RestKind))
    ):
        findings.append(
            "a grant states its selecting rests exactly when rest-selected, each "
            "once, in rest order"
        )
    if rest_selected and fact.chosen is None:
        findings.append("a rest-selected grant names the option it is")
    return findings


def _rule_chosen_option(value: ChosenOption) -> list[str]:
    if re.fullmatch(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*", value.option) is None:
        return ["a chosen option is a printed name in lower snake case"]
    return []


def _rule_damage_triggered_attack(fact: DamageTriggeredAttackFact) -> list[str]:
    if not _in_order(fact.made_with, list(AttackMadeWith)):
        return ["a triggered attack names each means once, in printed order"]
    return []


def _rule_die_reroll(fact: DieRerollFact) -> list[str]:
    if fact.on_face is not None and (fact.context is None or fact.on_face > 20):
        return ["a reroll names a face only of the d20 it names, from 1 to 20"]
    return []


def _rule_effect_option_choice(fact: EffectOptionChoiceFact) -> list[str]:
    if (
        len(fact.options) < 2
        or len(set(fact.options)) != len(fact.options)
        or not all(isinstance(o, str) and o for o in fact.options)
    ):
        return ["an effect choice names at least two distinct option components"]
    return []


def _rule_ability_check_bonus(fact: AbilityCheckBonusFact) -> list[str]:
    if not _in_order(fact.skills, list(Skill)) or any(
        SKILL_ABILITY[s] is not fact.ability for s in fact.skills
    ):
        return ["a check bonus names each skill of its ability once, in skill order"]
    return []


def _rule_uses_until_rest(fact: UsesUntilRestFact) -> list[str]:
    if not _in_order(fact.regained_on_finishing, list(RestKind)):
        return ["uses come back on finishing each named rest once, in rest order"]
    return []


def _rule_condition_immunity_while_active(
    fact: ConditionImmunityWhileActiveFact,
) -> list[str]:
    if not _in_order(fact.conditions, list(ConditionKind)):
        return ["an immunity names each condition once, in condition order"]
    return []


def _rule_armored_armor_class_bonus(fact: ArmoredArmorClassBonusFact) -> list[str]:
    if not _in_order(fact.while_wearing, list(ArmorCategory)):
        return ["a bonus while armored names each armor category once, in order"]
    return []


def _rule_damage_die_floor(fact: DamageDieFloorFact) -> list[str]:
    findings = []
    if not _in_order(fact.weapon_properties_any_of, list(WeaponProperty)):
        findings.append("a die floor names each weapon property once, in order")
    if fact.treated_as <= fact.faces_at_most:
        findings.append("a die floor counts a low face as a higher one")
    return findings


def _rule_creature_hit_armor_class_reaction(
    fact: CreatureHitArmorClassReactionFact,
) -> list[str]:
    if fact.section is not EntrySection.REACTION:
        return ["a hit's armor class reaction is printed under Reactions"]
    return []


def _rule_creature_roll_bonus_reaction(
    fact: CreatureRollBonusReactionFact,
) -> list[str]:
    findings = []
    if fact.section is not EntrySection.REACTION:
        findings.append("a roll bonus reaction is printed under Reactions")
    if not fact.rolls or not _in_order(fact.rolls, list(RollContext)):
        findings.append("a roll bonus reaction names each roll once, in order")
    return findings


def _rule_creature_reaction_allowance(
    fact: CreatureReactionAllowanceFact,
) -> list[str]:
    if fact.section is not EntrySection.TRAIT:
        return ["a reaction allowance is printed under Traits"]
    return []


_SCHEMA_19_FAMILY_RULES: dict[FactFamily, Callable[[Any], list[str]]] = {
    FactFamily.CREATURE_ATTACK: _rule_attack_bonus,
    FactFamily.CREATURE_SAVE_EFFECT: _rule_save_dc,
    FactFamily.CREATURE_DEFENSE_PARAMETERIZED: _rule_defense_parameterized,
    FactFamily.CLAUSE_TIMED_CONDITION: _rule_timed_condition,
    FactFamily.CLAUSE_ROLL_MODIFIER: _rule_clause_roll_modifier,
    FactFamily.SKILL_PROFICIENCY_CHOICE: _rule_skill_choice,
    FactFamily.MULTICLASS_SKILL_PROFICIENCY_CHOICE: _rule_skill_choice,
    # Schema 20 (CRD Issue 15c C7), checked by the same declared machinery.
    FactFamily.AMMUNITION_SUPPLY: _rule_ammunition_supply,
    # Schema 21 (CRD Issue 15c C8), likewise.
    FactFamily.CREATURE_TYPE: _rule_creature_type,
    FactFamily.SUMMONED_CREATURE_TYPE: _rule_summoned_creature_type,
    # Schema 22 (CRD Issue 15b C9), likewise.
    FactFamily.CREATURE_SKILLS: _rule_creature_skills,
    # Schema 24 (CRD Issue 15d C11), likewise.
    FactFamily.CREATURE_INITIATIVE: _rule_creature_initiative,
    FactFamily.CREATED_CREATURE_TURN: _rule_created_creature_turn,
    # Schema 25 (CRD Issue 15d C13), likewise.
    FactFamily.HIT_POINT_MAXIMUM_INCREASE: _rule_hit_point_maximum_increase,
    # Schema 27 (CRD Issue 15d C15), likewise.
    FactFamily.CLASS_PRIMARY_ABILITY: _rule_class_primary_ability,
    FactFamily.MULTICLASS_PREREQUISITE: _rule_multiclass_prerequisite,
    # Schema 28 (CRD Issue 15d C16), likewise.
    FactFamily.CREATURE_EXPERIENCE_POINTS: _rule_creature_experience_points,
    # Schema 29 (CRD Issue 15d C17), likewise.
    FactFamily.EFFECT_LASTS: _rule_effect_lasts,
    FactFamily.CHECK_ABILITY_OPTION: _rule_check_ability_option,
    FactFamily.FEATURE_USES: _rule_feature_uses,
    FactFamily.EFFECT_ENDS_EARLY: _rule_effect_ends_early,
    FactFamily.EFFECT_EXTENSION: _rule_effect_extension,
    FactFamily.EFFECT_MAXIMUM_DURATION: _rule_effect_maximum_duration,
    # Schema 31 (CRD Issue 15d C19), likewise.
    FactFamily.ATTACK_DAMAGE_BONUS: _rule_attack_damage_bonus,
    FactFamily.EFFECT_PROHIBITION: _rule_effect_prohibition,
    FactFamily.REST_INTERRUPTION: _rule_rest_interruption,
    FactFamily.REST_ACTIVITY: _rule_rest_activity,
    FactFamily.UNARMORED_ARMOR_CLASS: _rule_unarmored_armor_class,
    # Schema 32 (CRD Issue 15d C20), likewise.
    FactFamily.ZERO_HIT_POINT_SAVE_OPTION: _rule_zero_hit_point_save_option,
    FactFamily.EFFECT_DURATION_REPLACEMENT: _rule_effect_duration_replacement,
    FactFamily.EFFECT_ENDS_EARLY_REPLACEMENT: _rule_effect_ends_early_replacement,
    # Schema 33 (CRD Issue 15d C21), likewise.
    FactFamily.CREATURE_REGENERATION: _rule_creature_regeneration,
    # Schema 34 (CRD Issue 15d C22), likewise.
    FactFamily.SPEED_GRANT: _rule_speed_grant,
    FactFamily.SPEED_INCREASE: _rule_speed_increase,
    FactFamily.DAMAGE_RESPONSE_GRANT: _rule_damage_response_grant,
    # Schema 35 (CRD Issue 15d C23), likewise.
    FactFamily.DAMAGE_TRIGGERED_ATTACK: _rule_damage_triggered_attack,
    FactFamily.DIE_REROLL: _rule_die_reroll,
    FactFamily.EFFECT_OPTION_CHOICE: _rule_effect_option_choice,
    # Schema 36 (CRD Issue 15d C24), likewise.
    FactFamily.ABILITY_CHECK_BONUS: _rule_ability_check_bonus,
    FactFamily.USES_UNTIL_REST: _rule_uses_until_rest,
    # Schema 37 (CRD Issue 15d C25), likewise.
    FactFamily.CONDITION_IMMUNITY_WHILE_ACTIVE: (_rule_condition_immunity_while_active),
    # Schema 38 (CRD Issue 15d C26), likewise.
    FactFamily.ARMORED_ARMOR_CLASS_BONUS: _rule_armored_armor_class_bonus,
    FactFamily.DAMAGE_DIE_FLOOR: _rule_damage_die_floor,
    # Schema 39 (CRD Issue 15d C27), likewise.
    FactFamily.CREATURE_HIT_ARMOR_CLASS_REACTION: (
        _rule_creature_hit_armor_class_reaction
    ),
    FactFamily.CREATURE_ROLL_BONUS_REACTION: _rule_creature_roll_bonus_reaction,
    FactFamily.CREATURE_REACTION_ALLOWANCE: _rule_creature_reaction_allowance,
}

_SCHEMA_19_SHAPE_RULES: dict[type, Callable[[Any], list[str]]] = {
    DamageTerm: _rule_damage_term,
    MultiattackPart: _rule_multiattack_part,
    MultiattackReplacement: _rule_multiattack_replacement,
    SaveTargets: _rule_save_targets,
    ToolSelector: _rule_tool_selector,
    ForcedMove: _rule_forced_move,
    ParameterizedHitPoints: _rule_parameterized_hit_points,
    ChosenOption: _rule_chosen_option,
}


def _int_domain_rows() -> tuple[_Invariant, ...]:
    """The integer domains as manifest rows, one per bound, in wire loci only."""
    by_bound: dict[str, list[str]] = {}
    for cls in _schema_19_declared_classes():
        family = getattr(cls, "FAMILY", None)
        locus = (
            f"fact:{family.value}"
            if isinstance(family, FactFamily)
            else _shape_locus(cls)
        )
        hints = get_type_hints(cls)
        for f in fields(cls):
            if _int_leaves(hints[f.name]):
                by_bound.setdefault(str(_domain_of(cls, f.name)), []).append(
                    f"{locus}.{f.name}"
                )
    rules = {
        SIGNED: "a printed signed bonus, modifier or delta; any integer",
        "0": "an integer, never below zero",
        "1": "an integer of at least one",
    }
    return tuple(
        _Invariant(
            id=f"integer-field.domain.{bound}",
            locus="fields:integer",
            field="|".join(sorted(names)),
            rule=rules[bound],
        )
        for bound, names in sorted(by_bound.items())
    )


_FACT_TYPES.update(
    {cast(FactFamily, cls.FAMILY): cls for cls in _SCHEMA_19_FACT_CLASSES}
)
_FACT_BUILDERS.update(
    {
        cast(FactFamily, cls.FAMILY): _build_declared(cls)
        for cls in _SCHEMA_19_FACT_CLASSES
    }
)
_FACT_INVARIANTS.update(
    {cast(FactFamily, cls.FAMILY): _check_declared for cls in _SCHEMA_19_FACT_CLASSES}
)

#: The families schema 20 admitted (CRD Issue 15c C7), built and checked by
#: the schema-19 declared machinery but introduced, and manifested, as 20.
_SCHEMA_20_FACT_CLASSES: tuple[type[Any], ...] = (AmmunitionSupplyFact,)
_FACT_TYPES.update(
    {cast(FactFamily, cls.FAMILY): cls for cls in _SCHEMA_20_FACT_CLASSES}
)
_FACT_BUILDERS.update(
    {
        cast(FactFamily, cls.FAMILY): _build_declared(cls)
        for cls in _SCHEMA_20_FACT_CLASSES
    }
)
_FACT_INVARIANTS.update(
    {cast(FactFamily, cls.FAMILY): _check_declared for cls in _SCHEMA_20_FACT_CLASSES}
)

#: The families schema 21 admitted (CRD Issue 15c C8), on the same terms.
_SCHEMA_21_FACT_CLASSES: tuple[type[Any], ...] = (
    CreatureTypeFact,
    SummonedCreatureTypeFact,
)
_FACT_TYPES.update(
    {cast(FactFamily, cls.FAMILY): cls for cls in _SCHEMA_21_FACT_CLASSES}
)
_FACT_BUILDERS.update(
    {
        cast(FactFamily, cls.FAMILY): _build_declared(cls)
        for cls in _SCHEMA_21_FACT_CLASSES
    }
)
_FACT_INVARIANTS.update(
    {cast(FactFamily, cls.FAMILY): _check_declared for cls in _SCHEMA_21_FACT_CLASSES}
)

#: The family schema 22 admitted (CRD Issue 15b C9), on the same terms.
_SCHEMA_22_FACT_CLASSES: tuple[type[Any], ...] = (CreatureSkillsFact,)
_FACT_TYPES.update(
    {cast(FactFamily, cls.FAMILY): cls for cls in _SCHEMA_22_FACT_CLASSES}
)
_FACT_BUILDERS.update(
    {
        cast(FactFamily, cls.FAMILY): _build_declared(cls)
        for cls in _SCHEMA_22_FACT_CLASSES
    }
)
_FACT_INVARIANTS.update(
    {cast(FactFamily, cls.FAMILY): _check_declared for cls in _SCHEMA_22_FACT_CLASSES}
)

#: The families schema 24 admitted (CRD Issue 15d C11), on the same terms.
_SCHEMA_24_FACT_CLASSES: tuple[type[Any], ...] = (
    CreatureInitiativeFact,
    CreatedCreatureTurnFact,
)
_FACT_TYPES.update(
    {cast(FactFamily, cls.FAMILY): cls for cls in _SCHEMA_24_FACT_CLASSES}
)
_FACT_BUILDERS.update(
    {
        cast(FactFamily, cls.FAMILY): _build_declared(cls)
        for cls in _SCHEMA_24_FACT_CLASSES
    }
)
_FACT_INVARIANTS.update(
    {cast(FactFamily, cls.FAMILY): _check_declared for cls in _SCHEMA_24_FACT_CLASSES}
)

#: The families schema 25 admitted (CRD Issue 15d C13), on the same terms.
_SCHEMA_25_FACT_CLASSES: tuple[type[Any], ...] = (
    HitPointDieFact,
    ClassHitPointsFact,
    LevelHitPointGainFact,
    HitPointMaximumIncreaseFact,
    MulticlassHitPointsFact,
)
_FACT_TYPES.update(
    {cast(FactFamily, cls.FAMILY): cls for cls in _SCHEMA_25_FACT_CLASSES}
)
_FACT_BUILDERS.update(
    {
        cast(FactFamily, cls.FAMILY): _build_declared(cls)
        for cls in _SCHEMA_25_FACT_CLASSES
    }
)
_FACT_INVARIANTS.update(
    {cast(FactFamily, cls.FAMILY): _check_declared for cls in _SCHEMA_25_FACT_CLASSES}
)

#: The family schema 26 admitted (CRD Issue 15d C14), on the same terms.
_SCHEMA_26_FACT_CLASSES: tuple[type[Any], ...] = (CharacterAdvancementRowFact,)
_FACT_TYPES.update(
    {cast(FactFamily, cls.FAMILY): cls for cls in _SCHEMA_26_FACT_CLASSES}
)
_FACT_BUILDERS.update(
    {
        cast(FactFamily, cls.FAMILY): _build_declared(cls)
        for cls in _SCHEMA_26_FACT_CLASSES
    }
)
_FACT_INVARIANTS.update(
    {cast(FactFamily, cls.FAMILY): _check_declared for cls in _SCHEMA_26_FACT_CLASSES}
)

#: The two families schema 27 admitted (CRD Issue 15d C15), on the same terms.
_SCHEMA_27_FACT_CLASSES: tuple[type[Any], ...] = (
    ClassPrimaryAbilityFact,
    MulticlassPrerequisiteFact,
)
_FACT_TYPES.update(
    {cast(FactFamily, cls.FAMILY): cls for cls in _SCHEMA_27_FACT_CLASSES}
)
_FACT_BUILDERS.update(
    {
        cast(FactFamily, cls.FAMILY): _build_declared(cls)
        for cls in _SCHEMA_27_FACT_CLASSES
    }
)
_FACT_INVARIANTS.update(
    {cast(FactFamily, cls.FAMILY): _check_declared for cls in _SCHEMA_27_FACT_CLASSES}
)

#: The one family schema 28 admitted (CRD Issue 15d C16), on the same terms.
_SCHEMA_28_FACT_CLASSES: tuple[type[Any], ...] = (CreatureExperiencePointsFact,)
_FACT_TYPES.update(
    {cast(FactFamily, cls.FAMILY): cls for cls in _SCHEMA_28_FACT_CLASSES}
)
_FACT_BUILDERS.update(
    {
        cast(FactFamily, cls.FAMILY): _build_declared(cls)
        for cls in _SCHEMA_28_FACT_CLASSES
    }
)
_FACT_INVARIANTS.update(
    {cast(FactFamily, cls.FAMILY): _check_declared for cls in _SCHEMA_28_FACT_CLASSES}
)

#: The six families schema 29 admitted (CRD Issue 15d C17), on the same terms.
_SCHEMA_29_FACT_CLASSES: tuple[type[Any], ...] = (
    EffectLastsFact,
    CheckAbilityOptionFact,
    FeatureUsesFact,
    EffectEndsEarlyFact,
    EffectExtensionFact,
    EffectMaximumDurationFact,
)
_FACT_TYPES.update(
    {cast(FactFamily, cls.FAMILY): cls for cls in _SCHEMA_29_FACT_CLASSES}
)
_FACT_BUILDERS.update(
    {
        cast(FactFamily, cls.FAMILY): _build_declared(cls)
        for cls in _SCHEMA_29_FACT_CLASSES
    }
)
_FACT_INVARIANTS.update(
    {cast(FactFamily, cls.FAMILY): _check_declared for cls in _SCHEMA_29_FACT_CLASSES}
)

#: The one family schema 30 admitted (CRD Issue 15d C18), on the same terms.
_SCHEMA_30_FACT_CLASSES: tuple[type[Any], ...] = (EffectEntryRestrictionFact,)
_FACT_TYPES.update(
    {cast(FactFamily, cls.FAMILY): cls for cls in _SCHEMA_30_FACT_CLASSES}
)
_FACT_BUILDERS.update(
    {
        cast(FactFamily, cls.FAMILY): _build_declared(cls)
        for cls in _SCHEMA_30_FACT_CLASSES
    }
)
_FACT_INVARIANTS.update(
    {cast(FactFamily, cls.FAMILY): _check_declared for cls in _SCHEMA_30_FACT_CLASSES}
)

#: The eleven families schema 31 admitted (CRD Issue 15d C19), on the same terms.
_SCHEMA_31_FACT_CLASSES: tuple[type[Any], ...] = (
    AttackDamageBonusFact,
    EffectProhibitionFact,
    RestStartRequirementFact,
    RestMinimumDurationFact,
    RestInterruptionFact,
    RestResumptionFact,
    RestActivityFact,
    RestAlternativeFact,
    HeroicInspirationGainFact,
    HeroicInspirationLimitFact,
    UnarmoredArmorClassFact,
)
_FACT_TYPES.update(
    {cast(FactFamily, cls.FAMILY): cls for cls in _SCHEMA_31_FACT_CLASSES}
)
_FACT_BUILDERS.update(
    {
        cast(FactFamily, cls.FAMILY): _build_declared(cls)
        for cls in _SCHEMA_31_FACT_CLASSES
    }
)
_FACT_INVARIANTS.update(
    {cast(FactFamily, cls.FAMILY): _check_declared for cls in _SCHEMA_31_FACT_CLASSES}
)

#: The five families schema 32 admitted (CRD Issue 15d C20), on the same terms.
_SCHEMA_32_FACT_CLASSES: tuple[type[Any], ...] = (
    ZeroHitPointSaveOptionFact,
    FeatureUseRestorationFact,
    EffectDurationReplacementFact,
    EffectEndsEarlyReplacementFact,
    HitPointCeilingFact,
)
_FACT_TYPES.update(
    {cast(FactFamily, cls.FAMILY): cls for cls in _SCHEMA_32_FACT_CLASSES}
)
_FACT_BUILDERS.update(
    {
        cast(FactFamily, cls.FAMILY): _build_declared(cls)
        for cls in _SCHEMA_32_FACT_CLASSES
    }
)
_FACT_INVARIANTS.update(
    {cast(FactFamily, cls.FAMILY): _check_declared for cls in _SCHEMA_32_FACT_CLASSES}
)

#: The one family schema 33 admitted (CRD Issue 15d C21), on the same terms.
_SCHEMA_33_FACT_CLASSES: tuple[type[Any], ...] = (CreatureRegenerationFact,)
_FACT_TYPES.update(
    {cast(FactFamily, cls.FAMILY): cls for cls in _SCHEMA_33_FACT_CLASSES}
)
_FACT_BUILDERS.update(
    {
        cast(FactFamily, cls.FAMILY): _build_declared(cls)
        for cls in _SCHEMA_33_FACT_CLASSES
    }
)
_FACT_INVARIANTS.update(
    {cast(FactFamily, cls.FAMILY): _check_declared for cls in _SCHEMA_33_FACT_CLASSES}
)

#: The four families schema 34 admitted (CRD Issue 15d C22), on the same terms.
_SCHEMA_34_FACT_CLASSES: tuple[type[Any], ...] = (
    SpeedGrantFact,
    SpeedIncreaseFact,
    DamageResponseGrantFact,
    ConditionSaveAdvantageFact,
)
_FACT_TYPES.update(
    {cast(FactFamily, cls.FAMILY): cls for cls in _SCHEMA_34_FACT_CLASSES}
)
_FACT_BUILDERS.update(
    {
        cast(FactFamily, cls.FAMILY): _build_declared(cls)
        for cls in _SCHEMA_34_FACT_CLASSES
    }
)
_FACT_INVARIANTS.update(
    {cast(FactFamily, cls.FAMILY): _check_declared for cls in _SCHEMA_34_FACT_CLASSES}
)

#: The six families schema 35 admitted (CRD Issue 15d C23), on the same terms.
_SCHEMA_35_FACT_CLASSES: tuple[type[Any], ...] = (
    DamageTriggeredAttackFact,
    DieRerollFact,
    AdvantageDieAlterationLimitFact,
    AttackReachFact,
    EffectOptionChoiceFact,
    FormulaAttackFact,
)
_FACT_TYPES.update(
    {cast(FactFamily, cls.FAMILY): cls for cls in _SCHEMA_35_FACT_CLASSES}
)
_FACT_BUILDERS.update(
    {
        cast(FactFamily, cls.FAMILY): _build_declared(cls)
        for cls in _SCHEMA_35_FACT_CLASSES
    }
)
_FACT_INVARIANTS.update(
    {cast(FactFamily, cls.FAMILY): _check_declared for cls in _SCHEMA_35_FACT_CLASSES}
)

#: The eight families schema 36 admitted (CRD Issue 15d C24), on the same terms.
_SCHEMA_36_FACT_CLASSES: tuple[type[Any], ...] = (
    HeroicInspirationTurnGainFact,
    TurnStartHitPointRegainFact,
    AbilityCheckBonusFact,
    FallDamageReductionFact,
    ZeroHitPointAlternativeFact,
    UsesUntilRestFact,
    KillTemporaryHitPointsFact,
    SlowedDescentFact,
)
_FACT_TYPES.update(
    {cast(FactFamily, cls.FAMILY): cls for cls in _SCHEMA_36_FACT_CLASSES}
)
_FACT_BUILDERS.update(
    {
        cast(FactFamily, cls.FAMILY): _build_declared(cls)
        for cls in _SCHEMA_36_FACT_CLASSES
    }
)
_FACT_INVARIANTS.update(
    {cast(FactFamily, cls.FAMILY): _check_declared for cls in _SCHEMA_36_FACT_CLASSES}
)

#: The seven families schema 37 admitted (CRD Issue 15d C25), on the same terms.
_SCHEMA_37_FACT_CLASSES: tuple[type[Any], ...] = (
    HeroicInspirationAwardFact,
    FeatureAuraFact,
    AuraSaveBonusFact,
    AuraBenefitExclusivityFact,
    AuraSizeReplacementFact,
    AuraConditionImmunityFact,
    ConditionImmunityWhileActiveFact,
)
_FACT_TYPES.update(
    {cast(FactFamily, cls.FAMILY): cls for cls in _SCHEMA_37_FACT_CLASSES}
)
_FACT_BUILDERS.update(
    {
        cast(FactFamily, cls.FAMILY): _build_declared(cls)
        for cls in _SCHEMA_37_FACT_CLASSES
    }
)
_FACT_INVARIANTS.update(
    {cast(FactFamily, cls.FAMILY): _check_declared for cls in _SCHEMA_37_FACT_CLASSES}
)

#: The eight families schema 38 admitted (CRD Issue 15d C26), on the same terms.
_SCHEMA_38_FACT_CLASSES: tuple[type[Any], ...] = (
    FightingStyleFeatFact,
    WeaponAttackRollBonusFact,
    ArmoredArmorClassBonusFact,
    DamageDieFloorFact,
    ExtraAttackAbilityDamageFact,
    FightingStyleFeatChoiceFact,
    FightingStyleCantripOptionFact,
    CreatureLimbSeveranceFact,
)
_FACT_TYPES.update(
    {cast(FactFamily, cls.FAMILY): cls for cls in _SCHEMA_38_FACT_CLASSES}
)
_FACT_BUILDERS.update(
    {
        cast(FactFamily, cls.FAMILY): _build_declared(cls)
        for cls in _SCHEMA_38_FACT_CLASSES
    }
)
_FACT_INVARIANTS.update(
    {cast(FactFamily, cls.FAMILY): _check_declared for cls in _SCHEMA_38_FACT_CLASSES}
)

#: The three families schema 39 admitted (CRD Issue 15d C27), on the same terms.
_SCHEMA_39_FACT_CLASSES: tuple[type[Any], ...] = (
    CreatureHitArmorClassReactionFact,
    CreatureRollBonusReactionFact,
    CreatureReactionAllowanceFact,
)
_FACT_TYPES.update(
    {cast(FactFamily, cls.FAMILY): cls for cls in _SCHEMA_39_FACT_CLASSES}
)
_FACT_BUILDERS.update(
    {
        cast(FactFamily, cls.FAMILY): _build_declared(cls)
        for cls in _SCHEMA_39_FACT_CLASSES
    }
)
_FACT_INVARIANTS.update(
    {cast(FactFamily, cls.FAMILY): _check_declared for cls in _SCHEMA_39_FACT_CLASSES}
)

#: Every family must declare a builder and an invariant checker. A family added
#: to the union with neither is a family nothing validates and nothing can
#: reconstruct — a silent hole rather than a visible omission, which is exactly
#: what this module's per-family structure exists to prevent.
assert (
    set(_FACT_TYPES) == set(_FACT_BUILDERS) == set(_FACT_INVARIANTS) == set(FactFamily)
), "every FactFamily needs a type, a builder, and an invariant checker"


# ---------------------------------------------------------------------------
# Representation-schema identity (ADR-005d Decisions 4 and 6)
# ---------------------------------------------------------------------------
#
# The closed union is versioned and identity-bound, for the same reason the
# semantic policy is: authority is only meaningful under the contract it was
# built against. Without this, a projection whose facts all belong to families
# this release did not touch keeps its old UUID across a union that now means
# something different, and a stored binding cannot say which contract governs
# it.
#
# **Distinct from the semantic policy, deliberately.** ``5d-semantic-policy-1``
# identifies the closed *classification* catalogs and the canonicalization rule —
# what makes a span's disposition checkable. This identifies the closed
# *representation* contract — what a fact may say. They change for different
# reasons and on different schedules, and overloading one to carry the other
# would remint every accepted classification whenever a fact family was added.

#: Bumped whenever the closed representation contract changes meaning. Two
#: distinct triggers, and the second is easy to miss:
#:
#: * **structural** — a family added or removed, a field added, removed, or
#:   retyped, a closed vocabulary gaining or losing a member. These also move
#:   :func:`representation_schema_hash`, because it is derived from the declared
#:   types.
#: * **invariant** — a per-family invariant that changes which values the union
#:   admits, with the declared structure untouched. Rejecting a
#:   ``THRESHOLD_LOWERED`` critical-hit threshold of 20, or a Speed reduction of
#:   zero feet, narrows what a fact may say without altering a single field or
#:   enum member, so the structural hash does **not** move. The version must be
#:   bumped by hand in that case: two projections admitting different value sets
#:   are not built under the same contract, and only the version can say so.
#:
#: The hash deliberately does not cover checker implementations — hashing code
#: would remint authority for a refactor, which is the failure the structural
#: derivation exists to avoid. The cost of that choice is exactly this manual
#: obligation, and it is stated here rather than left to be inferred.
#:
#: What the identity **owns**, settled during review and enforced by tests: the
#: canonical *serialized* contract, never the Python implementation expressing
#: it. Renaming a fact class, a value-object class, an enum class, a module, or
#: a local symbol changes nothing any payload can observe, and must therefore
#: move nothing here. Renaming a family discriminator or a serialized field,
#: adding or removing an admitted vocabulary value, or changing a primitive,
#: nullability, array, or nested-object shape still must.
#: :func:`representation_schema_payload` renders that contract in a closed
#: shape grammar which has nowhere to put a Python name.
#:
#: **When a version must be succeeded rather than corrected in place.** Version
#: ``1`` was corrected in place during its own review because it was unmerged:
#: nothing outside that change could have been built against it. That rationale
#: expired at merge and must not be reused. Once a version is **merged**, it is
#: the contract other work builds against, and any meaning-changing addition
#: succeeds it — whether or not a projection has yet been accepted, persisted,
#: or published under it. Acceptance is not the test; reachability is. A schema
#: addition that changes what the union admits therefore always bumps this
#: constant, and the absence of an accepted release never licenses retaining
#: the previous number.
#:
#: Version ``2`` adds the conditions-1 zero-path bundle: six fact families, the
#: component-level applicability qualifier, and the exhaustive actor-choice
#: option set, together with their closed vocabularies.
#:
#: Version ``3`` closes the conditions-1 semantic-review rejection: actor-
#: relative creature transport (:class:`MovementTransportFact`), the movement
#: cost's payer, explicit rounding for a fractional amount, and size
#: comparisons that keep their operands and admit an at-most bound — with
#: :class:`ParticipantRole`, :class:`TransportKind`, and :class:`RoundingRule`
#: as their closed vocabularies. Version 2 is merged and therefore reachable,
#: so it is succeeded rather than corrected in place, exactly as the rule above
#: requires.
#: Version ``5`` closes the hazards-1 semantic-review rejection: the roll
#: context a DC source states (:class:`RollContext` on
#: :class:`AbilityCheckFact`), the two-sided consumption band a requirement rule
#: tests (:class:`ConsumptionBand`), and the interval a damage amount is dealt
#: per rather than beside (:class:`DamageInterval`), with :class:`DistanceUnit`
#: as its closed vocabulary. Each closes a case where two mechanically distinct
#: source meanings shared one canonical payload.
#:
#: Version ``7`` closes the ``actions-1`` schema stop S-1 and nothing else:
#: :class:`CastingTimeThreshold` and the one
#: :attr:`ApplicabilityKind.SPELL_CASTING_TIME` kind that ranges over it, so
#: *"a spell that has a casting time of 1 minute or longer"* can gate the
#: requirements it governs. No fact family, no widened eligibility fact, and no
#: comparison the schema cannot state without a conversion constant it does not
#: declare. Schema 6 is merged and therefore reachable, so it is succeeded
#: rather than corrected in place.
#:
#: Version ``8`` closes the ``attitudes-1`` schema stop S-2 and nothing else:
#: one fact family, :class:`DefaultAttitudeFact`, over one closed vocabulary,
#: :class:`Attitude`, so *"Indifferent is the default attitude of a monster."*
#: can be stated rather than left ``UNRESOLVED``. No field is added to, made
#: required on, or made nullable on any accepted family, and no ownership form
#: changes, so every accepted fact key and provenance coordinate has the same
#: canonical form under both contracts.
#:
#: Version ``9`` closes the ``areas-of-effect-1`` schema stop and nothing else.
#: The Area of Effect class prints eight distinct rules that schema 8 had no
#: shape for and no composition of accepted families states, so schema 9 adds
#: seven fact families over eleven closed vocabularies, one per printed rule.
#: It reuses :class:`CoverDegree` unchanged, adds no member to any accepted
#: vocabulary, adds no field to an accepted family, makes no accepted field
#: required or nullable, and changes no ownership form — so every accepted fact
#: key and provenance coordinate has the same canonical form under both
#: contracts. Nothing here computes geometry, models a grid, or adjudicates:
#: the rules are represented declaratively and consumed by hand-authored code
#: (#137 "Out of scope", ADR-005d Decision 4).
#:
#: Version ``12`` carries the Owner Decision of 2026-09-16 (ADR-005d, #137
#: contract 2) into the serialized grammar, and nothing else. It adds one
#: key, ``prose_retention_reason_code``, to :class:`ComponentDraft` and
#: :class:`ProseBindingDraft`, and makes
#: :attr:`ProseBindingDraft.irreducibility_reason_code` nullable. The two
#: changes are one statement: prose retained because *judgement is
#: required* and prose retained because *no separate structured use was
#: identified* are different claims about the same passage, and schema 11
#: could only make the first. Without the nullable half, recording the
#: second would mean relabelling reducible meaning with an irreducibility
#: code, which the amendment forbids in those words.
#:
#: **This is the first *component* key any schema has added since 4.** It
#: is omitted when unset, registered in :data:`_POST_SCHEMA_3_FIELDS` and
#: in ``projection._COMPONENT_FIELDS`` with ``omit_when_empty``, so every
#: component and binding accepted under schemas 1-11 renders byte-identically
#: under 12 and no accepted component key, provenance coordinate or
#: projection identity moves. It adds no fact family, no vocabulary member,
#: no ownership form and no required field.
#:
#: Version ``13`` admitted one fact family, :class:`ProficiencyBonusBandFact`,
#: for batch ``proficiency-1``. It mints no vocabulary -- every field is an
#: integer or a nullable integer -- adds no field to an accepted family, makes
#: no accepted field required or nullable, adds no component key and changes no
#: ownership form, so every accepted fact key and provenance coordinate has the
#: same canonical form under 12 and 13.
#:
#: The family exists because no accepted one can hold a *band*. The Proficiency
#: Bonus table prints eight rows indexed by a single ``Level or CR`` column, and
#: the three families that come closest each state something else:
#: :class:`ProgressionEntryFact` is indexed by one integer level and carries
#: what is granted as a semantic key; :class:`SpellSlotProgressionFact` is two
#: exact levels; and :class:`ScalingFact` states an *increment* at a threshold,
#: while the table prints the total bonus for each band. Reusing any of them
#: would mean authoring rows the source does not print.
#:
#: Version ``14`` admitted two fact families,
#: :class:`ProficiencyApplicationFact` and
#: :class:`ProficiencyBonusOperationLimitFact`, two whole vocabularies,
#: :class:`ProficiencyKind` and :class:`ProficiencyBonusOperation`, and one
#: omit-when-empty field on a family schema 3 already had,
#: ``AdvantageFact.requires_proficiencies``. It adds no ownership form, no
#: component key, and makes no accepted field required or nullable, so every
#: accepted fact key and provenance coordinate has the same canonical form
#: under 13 and 14.
#:
#: The families exist because the Proficiency section states two things no
#: accepted family can hold. *Where* a proficiency adds the bonus is a pairing
#: of a proficiency kind with a roll, and the closest accepted families state
#: the roll without the proficiency. *How many times* the bonus may be added,
#: multiplied or divided, and in which printed order, is arithmetic governance
#: rather than a quantity: :class:`ScalingFact` states an increment at a
#: threshold and :class:`QuantityMultiplierFact` states a factor, and neither
#: can say "only once, and before the addition".
#:
#: The field exists because the source states one conjunction — tool
#: proficiency *and* skill proficiency — and :class:`Applicability` refuses
#: conjunction by design.
#:
#: Version ``15`` admits one fact family, :class:`ProficiencyBonusUseFact`,
#: and the one vocabulary minted with it, :class:`ProficiencyBonusUse`. It
#: adds no field to any accepted family, no ownership form and no component
#: key, and makes no accepted field required or nullable, so every accepted
#: fact key and provenance coordinate has the same canonical form under 14
#: and 15.
#:
#: The family exists because the Proficiency section's opening paragraph
#: states two uses of the bonus that schema 14 left as prose: *"The bonus is
#: also used for spell attacks and for calculating the DC of saving throws
#: for spells."* Neither fits :class:`ProficiencyApplicationFact`, whose
#: whole shape is a proficiency kind paired with the roll that kind's bonus
#: is added to — this sentence names no kind, and a spell save DC is not a
#: roll. Widening :class:`ProficiencyKind` to carry them would author a
#: spellcasting proficiency the section never prints.
#:
#: Version ``16`` admits one vocabulary member,
#: :attr:`RelationshipKind.CATALOGUE_MEMBER`, on a field every schema has had.
#: No family, no field, no ownership form and no component key, so every
#: accepted fact key and provenance coordinate has the same canonical form
#: under 15 and 16.
#:
#: The member exists because a catalogue section's record holds only its
#: introduction, and the source's pointers to the section mean its entries
#: (Owner Decision 2026-09-23). ``SCOPED_WITHIN`` already states containment
#: and no consumer expands it; giving it that meaning would change what every
#: existing containment edge says.
#:
#: Version ``17`` admits five omit-when-empty reference fields and one closed
#: vocabulary, :class:`ReferenceSituation`: a destination component, and the
#: label and conditions of one reviewed alternative destination of a citation
#: (Owner Decisions 2026-10-01). Every accepted reference states none of them,
#: so every accepted reference payload and provenance coordinate has the same
#: canonical form under 16 and 17. The reference's own wire fields join this
#: payload from 17 on; until then nothing in it described them.
#:
#: Version ``18`` admits two fact families, :class:`WeaponCategoryFact` and
#: :class:`WeaponMasteryFact`, and the two vocabularies minted with them,
#: :class:`WeaponCategory` and :class:`WeaponMastery` (CRD Issue 2b G1). No
#: field on any accepted family, no ownership form and no component key, so
#: every accepted fact key and provenance coordinate has the same canonical
#: form under 17 and 18.
#:
#: Version ``19`` admits the CRD Issue 15c bounded-d20 source contract:
#: 126 fact families and the 135 vocabularies minted with them
#: (creature attacks, saves, Multiattack, usage, contributors and clause
#: pieces; rule, weapon, tool and notation facts; contributing grants), and
#: four omit-when-empty fields on :class:`WeaponPropertyFact`. No accepted
#: component states any of them and no accepted field changes meaning, so
#: every accepted fact key and provenance coordinate has the same canonical
#: form under 18 and 19.
#:
#: Version ``20`` admits one fact family, :class:`AmmunitionSupplyFact`
#: (CRD Issue 15c C7): what an Ammunition table row supplies, by the
#: existing schema-19 :class:`AmmunitionKind` and, where a row narrows a
#: shared kind, the weapons it names. No vocabulary, no field on any
#: accepted family and no component key, so every accepted fact key and
#: provenance coordinate has the same canonical form under 19 and 20.
#:
#: Version ``21`` admits two fact families, :class:`CreatureTypeFact` and
#: :class:`SummonedCreatureTypeFact`, and the one vocabulary minted with
#: them, :class:`CreatureTypeKind` (CRD Issue 15c C8). No field on any
#: accepted family and no component key, so every accepted fact key and
#: provenance coordinate has the same canonical form under 20 and 21.
#:
#: Version ``22`` admits one fact family, :class:`CreatureSkillsFact`, and the
#: one value shape it holds, :class:`CreatureSkillBonus` (CRD Issue 15b C9).
#: No vocabulary member (``Skill`` is accepted), no field on any accepted
#: family and no component key, so every accepted fact key and provenance
#: coordinate has the same canonical form under 21 and 22.
#:
#: Version ``23`` adds five fields to :class:`CreatureSpeedFact` (#211 M2b3c,
#: raw candidate C10): ``hover`` and four conditions on when a speed applies
#: (``form``, ``variant``, ``minimum_spell_level``, ``gamemaster_choice``).
#: Each is omitted when unset, so every accepted fact key and provenance
#: coordinate has the same canonical form under 22 and 23. No family, value
#: shape, vocabulary member or component key.
#:
#: Version ``24`` admits two fact families, :class:`CreatureInitiativeFact`
#: and :class:`CreatedCreatureTurnFact`, and the one vocabulary minted with
#: them, :class:`CreatedCreatureTurn` (CRD Issue 15d C11). No field on any
#: accepted family and no component key, so every accepted fact key and
#: provenance coordinate has the same canonical form under 23 and 24.
#:
#: Version ``25`` admits five fact families for a character's Hit Point
#: maximum (CRD Issue 15d C13): :class:`HitPointDieFact`,
#: :class:`ClassHitPointsFact`, :class:`LevelHitPointGainFact`,
#: :class:`HitPointMaximumIncreaseFact` and :class:`MulticlassHitPointsFact`,
#: with the three vocabularies minted with them. No field on any accepted
#: family and no component key, so every accepted fact key and provenance
#: coordinate has the same canonical form under 24 and 25.
#:
#: Version ``26`` admits one fact family, :class:`CharacterAdvancementRowFact`,
#: a printed row of the Character Advancement table (CRD Issue 15d C14). No
#: vocabulary, no field on any accepted family and no component key, so every
#: accepted fact key and provenance coordinate has the same canonical form
#: under 25 and 26.
#:
#: Version ``27`` admits two fact families for multiclass entry (CRD Issue 15d
#: C15): :class:`ClassPrimaryAbilityFact`, a class's printed Primary Ability
#: with its "or" or "and", and :class:`MulticlassPrerequisiteFact`, the score
#: entry requires. No vocabulary, no field on any accepted family and no
#: component key, so every accepted fact key and provenance coordinate has the
#: same canonical form under 26 and 27.
#:
#: Version ``28`` admits one fact family, :class:`CreatureExperiencePointsFact`,
#: the XP a creature's stat block prints with its in-lair alternative (CRD
#: Issue 15d C16). No vocabulary, no field on any accepted family and no
#: component key, so every accepted fact key and provenance coordinate has the
#: same canonical form under 27 and 28.
#:
#: Version ``29`` admits six fact families for Rage and Primal Knowledge (CRD
#: Issue 15d C17): :class:`EffectLastsFact`, an effect lasting to an edge of a
#: named turn; :class:`CheckAbilityOptionFact`, a check that may use another
#: ability while an effect is active; :class:`FeatureUsesFact`, a feature's
#: uses and their rest recovery; :class:`EffectEndsEarlyFact`,
#: :class:`EffectExtensionFact` and :class:`EffectMaximumDurationFact`, how
#: the effect ends early, is extended and is capped. One vocabulary is minted
#: with them, :class:`EffectExtensionMeans`. No field on any accepted family
#: and no component key, so every accepted fact key and provenance coordinate
#: has the same canonical form under 28 and 29.
#:
#: Version ``30`` admits one fact family for Rage's entry (CRD Issue 15d C18):
#: :class:`EffectEntryRestrictionFact`, armor the subject cannot be wearing to
#: enter the effect. It reuses the accepted :class:`ArmorCategory`; no
#: vocabulary, no field on any accepted family and no component key, so every
#: accepted fact key and provenance coordinate has the same canonical form
#: under 29 and 30.
#:
#: Version ``31`` admits eight fact families for the rest of Rage and the rests
#: that give its uses back (CRD Issue 15d C19): :class:`AttackDamageBonusFact`,
#: :class:`EffectProhibitionFact`, :class:`RestStartRequirementFact`,
#: :class:`RestMinimumDurationFact`, :class:`RestInterruptionFact`,
#: :class:`RestResumptionFact`, :class:`RestActivityFact` and
#: :class:`RestAlternativeFact`, with the five vocabularies minted for them
#: (:class:`AttackMadeWith`, :class:`EffectProhibition`,
#: :class:`RestInterruptionEvent`, :class:`RestActivityLevel`,
#: :class:`RestAlternativeActivity`) and two value objects (:class:`LevelBonus`,
#: :class:`RestInterrupter`). No field on any accepted family and no
#: component key, so every accepted fact key and provenance coordinate has the
#: same canonical form under 30 and 31.
#:
#: Version ``32`` admits five fact families for Relentless and Persistent Rage
#: (CRD Issue 15d C20): :class:`ZeroHitPointSaveOptionFact`,
#: :class:`FeatureUseRestorationFact`, :class:`EffectDurationReplacementFact`,
#: :class:`EffectEndsEarlyReplacementFact` and the Hit Point ceiling a
#: Relentless Rage success is held under, :class:`HitPointCeilingFact`, with
#: two vocabularies minted for them (:class:`UseRestorationEvent`,
#: :class:`HitPointCeiling`) and one value object
#: (:class:`ClassLevelMultiple`). No field on any accepted family and no
#: component key, so every accepted fact key and provenance coordinate has the
#: same canonical form under 31 and 32.
#:
#: Version ``33`` admits one fact family, the monster Regeneration trait (CRD
#: Issue 15d C21): :class:`CreatureRegenerationFact`. It mints no vocabulary
#: and no value object, and adds no field on any accepted family and no
#: component key, so every accepted fact key and provenance coordinate has the
#: same canonical form under 32 and 33.
#:
#: Version ``34`` admits four fact families for a character's sheet grants (CRD
#: Issue 15d C22): :class:`SpeedGrantFact`, :class:`SpeedIncreaseFact`,
#: :class:`DamageResponseGrantFact` and :class:`ConditionSaveAdvantageFact`,
#: with two vocabularies (:class:`GrantAuthority`, :class:`Illumination`) and
#: one value object (:class:`ChosenOption`). No field on any accepted family and
#: no component key, so every accepted fact key and provenance coordinate has
#: the same canonical form under 33 and 34.
#:
#: Version ``35`` admits six fact families (CRD Issue 15d C23):
#: :class:`DamageTriggeredAttackFact`, :class:`DieRerollFact`,
#: :class:`AdvantageDieAlterationLimitFact`, and the Unarmed Strike's
#: :class:`AttackReachFact`, :class:`EffectOptionChoiceFact` and
#: :class:`FormulaAttackFact`, and one member of an accepted
#: vocabulary, ``ExpendableResource.HEROIC_INSPIRATION``, for the accepted
#: ``resource_expenditure``. No field on any accepted family and no
#: component key, so every accepted fact key and provenance coordinate has
#: the same canonical form under 34 and 35.
#:
#: Version ``36`` admits eight fact families (CRD Issue 15d C24):
#: :class:`HeroicInspirationTurnGainFact`, :class:`TurnStartHitPointRegainFact`,
#: :class:`AbilityCheckBonusFact`, :class:`FallDamageReductionFact`,
#: :class:`ZeroHitPointAlternativeFact`, :class:`UsesUntilRestFact`,
#: :class:`KillTemporaryHitPointsFact` and :class:`SlowedDescentFact`.
#: No vocabulary member, no value object,
#: no field on any accepted family and no component key, so every accepted fact
#: key and provenance coordinate has the same canonical form under 35 and 36.
#:
#: Version ``37`` admits seven fact families (CRD Issue 15d C25):
#: :class:`HeroicInspirationAwardFact`, :class:`FeatureAuraFact`,
#: :class:`AuraSaveBonusFact`, :class:`AuraBenefitExclusivityFact`,
#: :class:`AuraSizeReplacementFact`, :class:`AuraConditionImmunityFact` and
#: :class:`ConditionImmunityWhileActiveFact`. No vocabulary member, no value
#: object, no field on any accepted family and no component key, so every
#: accepted fact key and provenance coordinate has the same canonical form
#: under 36 and 37.
#:
#: Version ``38`` admits eight fact families (CRD Issue 15d C26):
#: :class:`FightingStyleFeatFact`, :class:`WeaponAttackRollBonusFact`,
#: :class:`ArmoredArmorClassBonusFact`, :class:`DamageDieFloorFact`,
#: :class:`ExtraAttackAbilityDamageFact`, :class:`FightingStyleFeatChoiceFact`,
#: :class:`FightingStyleCantripOptionFact` and
#: :class:`CreatureLimbSeveranceFact`. No vocabulary member, no value object,
#: no field on any accepted family and no component key, so every accepted
#: fact key and provenance coordinate has the same canonical form under 37
#: and 38.
#:
#: Version ``39`` admits three fact families (CRD Issue 15d C27):
#: :class:`CreatureHitArmorClassReactionFact`,
#: :class:`CreatureRollBonusReactionFact` and
#: :class:`CreatureReactionAllowanceFact`. No vocabulary member, no value
#: object, no field on any accepted family and no component key, so every
#: accepted fact key and provenance coordinate has the same canonical form
#: under 38 and 39.
REPRESENTATION_SCHEMA_VERSION = "5d-representation-schema-39"


class UnsupportedRepresentationShapeError(TypeError):
    """Raised when a declared annotation has no canonical wire shape.

    Fail closed, deliberately. The alternative — rendering an undescribed
    annotation as its Python name or its ``str()`` — is precisely the leak this
    grammar exists to remove, and it would return silently the first time the
    union grew a shape nobody described. A family whose contract cannot be
    stated at the wire is a family whose identity cannot be honestly computed.
    """


#: Closed vocabularies the drafts use directly rather than through a fact
#: field, keyed by the **serialized path** they appear at. They are part of the
#: representation contract — #137 contract 3 names the record and relationship
#: vocabularies as closed — but nothing reaches them by walking fact fields, so
#: they are named here explicitly.
#:
#: Keyed by path rather than by class because the path is what a payload
#: exposes: ``records[].kind`` is where a reader finds these values, and
#: ``RecordKind`` is a name no payload carries. The enum classes appear here
#: only as the source of their admitted values.
#:
#: These paths are written in the module that owns the schema, while the
#: payload emitting them is built in :mod:`projection`. That duplication is
#: real, and it is held honest rather than trusted: a test serializes a
#: representative draft through ``representation_payload`` and resolves every
#: path below against it, so a serializer change that moved one of these keys
#: fails loudly instead of leaving this table describing a path nothing emits.
_DRAFT_VOCABULARIES: Mapping[str, type[StrEnum]] = {
    "components[].handling": ComponentHandling,
    "provenance[].role": ProvenanceRole,
    "provenance[].target_kind": ProvenanceTargetKind,
    "records[].kind": RecordKind,
    "references[].situation": ReferenceSituation,
    "relationships[].kind": RelationshipKind,
}

#: JSON primitive shapes, matched by **exact type identity**. Both hazards this
#: avoids are silent ones: ``bool`` is a subclass of ``int``, and every
#: :class:`StrEnum` is a subclass of ``str``, so a subclass test would render
#: all 33 closed vocabularies as one unconstrained string — collapsing distinct
#: contracts into a single shape with no error raised anywhere. An identity
#: lookup cannot do that.
_PRIMITIVE_SHAPES: Mapping[type, str] = {
    bool: "boolean",
    int: "integer",
    str: "string",
}


def _shape(annotation: object, seen: tuple[type, ...] = ()) -> dict[str, object]:
    """Render one declared annotation as its canonical wire shape.

    The grammar is closed: ``integer``, ``string``, ``boolean``,
    ``enum(values)``, ``object(fields)``, ``array(items)``, ``self(of)`` for a
    shape that nests itself, and a ``nullable`` flag. Every member describes
    something a JSON payload can exhibit, which is the entire rule — a Python
    class name describes the implementation, so this grammar has nowhere to put
    one, and an annotation it cannot describe raises instead of falling back to
    a name.
    """
    if annotation == MechanicalFact:
        # The closed typed-fact union, described once under ``facts`` and
        # referenced here. A component and an option both carry a list of
        # them, so the reference must be nameable without repeating 31 family
        # descriptions at every site that holds facts.
        return {"kind": "fact"}

    origin = get_origin(annotation)
    args = get_args(annotation)

    if origin in (Union, UnionType):
        # ``X | None`` admits null under the same key. Nothing else in the
        # closed union is a union, and a genuine sum type would need a wire
        # discriminator this grammar does not define — so it is refused rather
        # than flattened into something that reads as settled.
        inner = tuple(a for a in args if a is not type(None))
        if len(inner) != 1 or len(inner) == len(args):
            raise UnsupportedRepresentationShapeError(
                f"{annotation!r} is not an optional of a single shape; the "
                "closed representation admits no other union at the wire"
            )
        return {**_shape(inner[0], seen), "nullable": True}

    if origin in (tuple, list):
        # ``tuple[X, ...]`` and ``list[X]`` are the same JSON array — the
        # canonical serializer maps both to one — so the container's Python
        # spelling is not part of the contract and must not reach identity.
        items = tuple(a for a in args if a is not Ellipsis)
        if len(items) != 1:
            raise UnsupportedRepresentationShapeError(
                f"{annotation!r} is not a homogeneous sequence of one shape"
            )
        return {"kind": "array", "items": _shape(items[0], seen)}

    if origin is None and isinstance(annotation, type):
        primitive = _PRIMITIVE_SHAPES.get(annotation)
        if primitive is not None:
            return {"kind": primitive}
        if issubclass(annotation, StrEnum):
            # A closed vocabulary *is* its admitted value set at the wire.
            return {"kind": "enum", "values": sorted(m.value for m in annotation)}
        if is_dataclass(annotation):
            if annotation in seen:
                # A shape that nests itself. Schema 6's flat disjunction is the
                # first: ``Applicability.any_of_terms`` holds applicabilities.
                #
                # Inlining it would not terminate, and naming the type would put
                # a Python name in the identity, which nothing in this payload
                # does. So it is identified the way every other tagless value
                # object here is — by its own sorted field set — which is the
                # same answer ``_shape_locus`` gives and moves for the same
                # edits. That the nested term may not itself be a disjunction is
                # a rule about combinations, and rules about combinations are
                # declared in ``invariant_manifest``.
                return {
                    "kind": "self",
                    "of": sorted(f.name for f in fields(annotation)),
                }
            # Inlined, not referenced by name: a nested value object serializes
            # as a bare object carrying no type tag, so there is no name to
            # record and no reference that could dangle or alias. Reshaping one
            # is a contract change, and it shows up here directly.
            return {"kind": "object", "fields": _wire_fields(annotation, seen)}

    raise UnsupportedRepresentationShapeError(
        f"{annotation!r} has no canonical wire shape in the closed "
        "representation; describe it in the grammar rather than letting "
        "identity fall back to a Python name"
    )


def _wire_fields(cls: type, seen: tuple[type, ...] = ()) -> list[dict[str, object]]:
    """Serialized fields of *cls* — one ``{name, shape}`` entry each, by name.

    **Sorted by field name, not by declaration order.** The contract this
    describes is a named-field set: a payload names its fields, and
    ``fact_from_payload`` matches them by name and rejects on the name set
    rather than on position. Declaration order is Python layout, so letting it
    reach the hash would remint every projection for moving a field up two
    lines — and, since the version must be bumped whenever the hash moves,
    would remint stored authority for an edit that changed no meaning.

    Iterates :func:`dataclasses.fields` rather than the resolved hints:
    ``family`` is a ``ClassVar`` that ``fact_payload`` emits as the
    discriminator, so it is described once per family instead of appearing as a
    field of every one.
    """
    hints = get_type_hints(cls)
    # *cls* itself joins the stack before its fields are walked, so a field
    # annotated with the class that declares it terminates on the first
    # re-entry rather than on the second.
    inner = (*seen, cls)
    omitted = _POST_SCHEMA_3_FIELDS.get(cls.__name__, {})
    required_since = _REQUIRED_SINCE.get(cls.__name__, {})
    entries: list[dict[str, object]] = []
    for f in fields(cls):
        entry: dict[str, object] = {
            "name": f.name,
            "shape": _shape(hints[f.name], inner),
        }
        if f.name in required_since:
            # The other half of the same grammar statement: this key is never
            # absent, and an earlier contract could not have carried it. Declared
            # here so the identity moves if the rule is ever relaxed into a
            # default.
            entry["required_since"] = required_since[f.name]
        if f.name in omitted:
            # Part of the serialized grammar, not an implementation detail: a
            # reader of a payload needs to know that this key's absence is a
            # declared state rather than lost content, and the identity has to
            # move if that rule is ever changed for a field.
            entry["omitted_when_empty"] = True
            entry["introduced_in"] = omitted[f.name].introduced_in
        entries.append(entry)
    return sorted(entries, key=lambda entry: cast(str, entry["name"]))


def representation_schema_payload() -> dict[str, object]:
    """Canonical, identity-bearing description of the closed representation.

    Describes the **serialized contract**: derived from the declared types, and
    never from the source file's bytes or the names written in it. A comment, a
    docstring, a reordered definition, a renamed class, or a moved module
    leaves this identical; adding a family, adding, removing, renaming, or
    retyping a field, reshaping a nested value object, changing nullability or
    a container shape, or altering an admitted vocabulary value changes it.
    That is the whole point: authority must be reminted when the contract moves
    and left alone when only the implementation does.

    **What is emitted, and what deliberately is not.** Families are keyed by
    their discriminator — the string ``fact_payload`` writes and
    ``fact_from_payload`` dispatches on; fields by their serialized name;
    vocabularies by their sorted admitted values; nested value objects by their
    inlined structure. No class name appears anywhere, because no payload
    carries one, and identity may not depend on what a payload cannot show.

    **Canonicalization.** Every collection here is named or set-like in
    meaning, so each is ordered by its own semantic key: families by
    discriminator, fields by name, vocabulary values by value, draft
    vocabularies by path. Reordering declarations therefore leaves this payload
    — and the hash over it — untouched.

    **Structurally identical shapes render identically, and that is correct.**
    Two vocabularies admitting the same values, or two value objects with the
    same fields, are indistinguishable to anything reading a payload, because
    neither carries a type tag. Context comes from the enclosing family
    discriminator, the field name, or the draft path; there is no global
    uniqueness invariant to enforce, and inventing one would assert a
    distinction the wire does not make.
    """
    return {
        "representation_schema_version": REPRESENTATION_SCHEMA_VERSION,
        "facts": [
            {"family": family.value, "fields": _wire_fields(_FACT_TYPES[family])}
            for family in sorted(FactFamily, key=lambda f: f.value)
        ],
        "components": _wire_fields(ComponentDraft),
        "references": _wire_fields(ReferenceDraft),
        "draft_vocabularies": [
            {"path": path, "shape": _shape(_DRAFT_VOCABULARIES[path])}
            for path in sorted(_DRAFT_VOCABULARIES)
        ],
        # The version-legality contract, carried inside the identity it governs.
        # Removing a row to let something through moves this hash, so the
        # destination pin in ``schema_lift`` no longer matches and ``lift_for``
        # refuses the transition. The contract cannot be loosened while the
        # registered lift keeps working.
        "introductions": introduction_manifest(),
        # The intrinsic validation contract, carried inside the identity it
        # governs, for the same reason and with the same consequence: two builds
        # agreeing on every field and vocabulary while disagreeing about which
        # combinations of them mean anything do not implement one contract.
        "invariants": invariant_manifest(),
    }


def representation_schema_hash() -> str:
    """SHA-256 of the closed representation contract."""
    return sha256_hex(canonical_bytes(representation_schema_payload()))


def fact_from_payload(
    payload: Mapping[str, Any], *, declared_family: str | None = None
) -> MechanicalFact:
    """Rebuild a typed fact from its persisted payload.

    Strict by design. A persisted payload is only authority if it still says
    exactly what it said when it was written, so this rejects rather than
    repairs:

    * an unknown family — not a forward-compatible unknown, but a fact this
      build cannot honestly represent;
    * a missing field, which would otherwise rebuild into a fact with a
      silently defaulted value;
    * an extra field, which would otherwise be dropped, hiding whatever was
      added to the row; and
    * a payload discriminator that disagrees with the column that stores it
      alongside — one of the two has been rewritten, and guessing which is
      not reconstruction.

    Explicit per-family builders rather than reflection, so each family states
    the exact field set it accepts.
    """
    raw = payload.get("family")
    try:
        family = FactFamily(str(raw))
    except ValueError:
        raise UnknownFactFamilyError(
            f"{raw!r} is not a member of the closed typed-fact union"
        ) from None

    if declared_family is not None and declared_family != family.value:
        raise MalformedFactPayloadError(
            f"persisted family {declared_family!r} disagrees with payload family "
            f"{family.value!r}"
        )

    fact_type = _FACT_TYPES[family]
    expected = {f.name for f in fields(fact_type)} | {"family"}
    # A post-schema-3 field is omitted from the canonical payload when it
    # carries no meaning, so its *absence* is admissible and has exactly one
    # reading — the declared default. Nothing else is defaulted: a field whose
    # absence could mean two things stays required, so a truncated payload is
    # still refused rather than silently completed.
    optional = set(_POST_SCHEMA_3_FIELDS.get(fact_type.__name__, {}))
    supplied = set(payload)
    if missing := sorted(expected - optional - supplied):
        raise MalformedFactPayloadError(f"{family.value} payload is missing {missing}")
    if extra := sorted(supplied - expected):
        raise MalformedFactPayloadError(f"{family.value} payload carries extra {extra}")

    try:
        return _FACT_BUILDERS[family](payload)
    except (TypeError, ValueError) as exc:
        raise MalformedFactPayloadError(
            f"{family.value} payload does not rebuild its declared family: {exc}"
        ) from exc


@dataclass(frozen=True)
class _PostSchema3Field:
    """One field introduced after representation schema 3.

    **Why these fields serialize differently from every earlier one.**

    Owner Decision 2026-08-20 settled that historical state must keep its
    identity across a schema succession, and :mod:`projection` implements that
    for *component* keys by emitting exactly the key set the declared version
    had. That mechanism cannot reach a fact: ``fact_key`` is derived from the
    fact's own canonical payload, and a fact nested in an accepted component has
    no version of its own to key on.

    Owner Decision 2026-08-24 extends the same guarantee to facts and their
    nested value objects, and settles the rule that makes it possible: a field
    introduced after schema 3 is **omitted when it carries no meaning**. An
    absent field and a field at its declared default say the same thing, so one
    canonical form serves both — which is what lets a schema-3 fact lifted into
    schema 4 hash to the byte-identical key it already had.

    The rule is deliberately *value*-keyed rather than *version*-keyed, so the
    canonical form of a fact does not depend on which schema is declared. The
    declared version decides only **legality**: a post-schema-3 field holding
    meaning under an older declaration is refused by
    :func:`post_schema_3_violations`, never silently dropped.

    Fields introduced at or before schema 3 are deliberately **not** listed
    here. Their unconditional emission is load-bearing — the committed
    conditions-1 artifact contains ``"applies_when": null`` and
    ``"fact_qualifiers": []`` — so switching them to omit-when-empty would move
    exactly the identities this rule exists to hold still.
    """

    owner: str
    key: str
    introduced_in: str
    is_empty: Callable[[object], bool]


def _empty_none(value: object) -> bool:
    return value is None


def _empty_false(value: object) -> bool:
    return value is False


def _empty_seq(value: object) -> bool:
    return not value


def _empty_str(value: object) -> bool:
    return value == ""


def _empty_zero(value: object) -> bool:
    return type(value) is int and value == 0


#: Post-schema-3 fields, by owning dataclass name then field name. Keyed by
#: ``__name__`` rather than by the class so this table can be declared before
#: the classes it names, which keeps it next to the rule it implements.
_POST_SCHEMA_3_FIELDS: dict[str, dict[str, _PostSchema3Field]] = {}


def _register_post_schema_3(*specs: _PostSchema3Field) -> None:
    for spec in specs:
        _POST_SCHEMA_3_FIELDS.setdefault(spec.owner, {})[spec.key] = spec


@dataclass(frozen=True)
class _Introduction:
    """One thing a schema admitted that its predecessor could not state.

    The *type and vocabulary* half of version legality, beside
    :class:`_PostSchema3Field`'s *field* half. Both answer one question — may
    this content exist under the declared schema — and both are read by
    :func:`post_schema_3_violations`.

    **Why a field registry alone was not enough.** A field registry gates a
    field's *presence*. It says nothing about a fact family that did not exist,
    or about an enum member added to a field that did. An
    ``EffectTerminationFact`` in a schema-3 prior declared no post-schema-3
    field, so it produced no legality violation, serialized identically under
    both requested versions, and would let ``verify_lift`` authorize restamped
    authority no schema-3 reviewer could have reviewed.

    ``kind`` is one of:

    ``fact_family``
        A family the union did not have. ``name`` is the discriminator
        ``fact_payload`` writes — never a class name, because no payload
        carries one.
    ``vocabulary_member``
        One admitted value of one closed vocabulary. ``owner`` is the
        vocabulary, ``name`` the value. Registered for **every** member schema 4
        added, including members of vocabularies that are themselves entirely
        new. Those are reachable only through a family or field already
        registered, so the rows are redundant — deliberately. Redundancy here
        costs a duplicate finding; the alternative costs an argument about
        reachability that has to be re-derived correctly at every future
        succession, and getting a member into the wrong group is silent in both
        directions.
    ``reference_ownership``
        The H-8 record-owned reference form. Its serialization seam refuses it
        already; this row is what makes the *legality* contract see it too, so
        ``verify_lift`` and ``accept_proposal`` refuse a restamped prior rather
        than relying on a payload raise from somewhere else.
    ``nullable_field``
        A field a later schema made optional on a family an earlier schema
        already had, so the *null* is the new meaning. ``owner`` is the family
        discriminator and ``name`` the key. Registered for the same reason the
        family rows are: the payload's key set is complete under both
        contracts, so nothing short of the legality contract can tell that the
        value is one the declared schema never admitted.
    """

    kind: str
    owner: str
    name: str
    introduced_in: str


def _introductions() -> tuple[_Introduction, ...]:
    """Every schema-4 admission, derived from the declarations themselves.

    Built from the live types rather than transcribed beside them. A literal
    list would be a second statement of the same contract, and the two would
    drift the first time a family or a vocabulary changed — with the schema hash
    then certifying whichever one it happened to read.

    The three vocabularies below name the members schema 4 added to
    vocabularies schema 3 already had; the rest of each such vocabulary stays
    legal under schema 3, which is the case the committed artifact exercises.
    """
    four = SCHEMA_4
    rows: list[_Introduction] = [
        _Introduction("fact_family", "FactFamily", family.value, four)
        for family in _SCHEMA_4_FAMILIES
    ]
    for vocabulary, members in _SCHEMA_4_VOCABULARY_MEMBERS.items():
        rows.extend(
            _Introduction("vocabulary_member", vocabulary, member, four)
            for member in members
        )
    rows.append(
        _Introduction("reference_ownership", "ReferenceDraft", "record_owned", four)
    )
    # Schema 5 adds no family and no ownership form: its whole surface is a
    # required axis, a new closed vocabulary, and two value objects the ``facts``
    # and ``components`` halves of this payload already describe by shape.
    for vocabulary, members in _SCHEMA_5_VOCABULARY_MEMBERS.items():
        rows.extend(
            _Introduction("vocabulary_member", vocabulary, member, SCHEMA_5)
            for member in members
        )
    # Schema 6 adds twelve families and no ownership form. Its field additions
    # are all omit-when-empty keys on structures earlier schemas already had, so
    # the ``components``/``facts`` halves of the payload describe them by shape
    # and the omission registry states their legality.
    rows.extend(
        _Introduction("fact_family", "FactFamily", family.value, SCHEMA_6)
        for family in _SCHEMA_6_FAMILIES
    )
    for vocabulary, members in _SCHEMA_6_VOCABULARY_MEMBERS.items():
        rows.extend(
            _Introduction("vocabulary_member", vocabulary, member, SCHEMA_6)
            for member in members
        )
    # Schema 7 adds one applicability kind and no family, no ownership form and
    # no nullable field. Its value object is described by the ``components``
    # half of the payload, and its intrinsic rules by the invariant manifest.
    for vocabulary, members in _SCHEMA_7_VOCABULARY_MEMBERS.items():
        rows.extend(
            _Introduction("vocabulary_member", vocabulary, member, SCHEMA_7)
            for member in members
        )
    # Schema 8 adds one family and one whole vocabulary, and no ownership form,
    # no required field and no nullable field.
    rows.extend(
        _Introduction("fact_family", "FactFamily", family.value, SCHEMA_8)
        for family in _SCHEMA_8_FAMILIES
    )
    for vocabulary, members in _SCHEMA_8_VOCABULARY_MEMBERS.items():
        rows.extend(
            _Introduction("vocabulary_member", vocabulary, member, SCHEMA_8)
            for member in members
        )
    # Schema 9 adds seven families and eleven whole vocabularies, and no
    # ownership form, no required field and no nullable field on any family an
    # earlier schema already had.
    rows.extend(
        _Introduction("fact_family", "FactFamily", family.value, SCHEMA_9)
        for family in _SCHEMA_9_FAMILIES
    )
    for vocabulary, members in _SCHEMA_9_VOCABULARY_MEMBERS.items():
        rows.extend(
            _Introduction("vocabulary_member", vocabulary, member, SCHEMA_9)
            for member in members
        )
    # Schema 10 adds five families, eight whole vocabularies and — for the first
    # time since schema 6 — one member to a vocabulary an earlier schema already
    # had. It adds no ownership form, no required field and no nullable field on
    # any family an earlier schema already had.
    rows.extend(
        _Introduction("fact_family", "FactFamily", family.value, SCHEMA_10)
        for family in _SCHEMA_10_FAMILIES
    )
    for vocabulary, members in _SCHEMA_10_VOCABULARY_MEMBERS.items():
        rows.extend(
            _Introduction("vocabulary_member", vocabulary, member, SCHEMA_10)
            for member in members
        )
    # Schema 11 adds seven families, eleven whole vocabularies and one
    # member to ``MovementMode``, which schema 3 already had. It adds one
    # field to a family an earlier schema had —
    # ``MovementAllowanceFact.window`` — and that field is omitted when unset,
    # so it is registered in :data:`_POST_SCHEMA_3_FIELDS` rather than here:
    # its absence reads as the declared default and every accepted allowance
    # payload is byte-identical under both contracts. No ownership form and
    # no newly required or newly nullable field on any accepted family.
    rows.extend(
        _Introduction("fact_family", "FactFamily", family.value, SCHEMA_11)
        for family in _SCHEMA_11_FAMILIES
    )
    for vocabulary, members in _SCHEMA_11_VOCABULARY_MEMBERS.items():
        rows.extend(
            _Introduction("vocabulary_member", vocabulary, member, SCHEMA_11)
            for member in members
        )
    # Schema 12 adds no family, no vocabulary member and no ownership form. Its
    # two additions are a nullable key on ``ProseBindingDraft`` — registered in
    # ``_OPTIONAL_SINCE`` and emitted by the loop below — and one omit-when-empty
    # key on ``ComponentDraft`` and ``ProseBindingDraft``, registered in
    # ``_POST_SCHEMA_3_FIELDS`` rather than here, exactly as schema 11's
    # ``MovementAllowanceFact.window`` is.
    # Schema 13 adds one family and nothing else: no vocabulary whole, no
    # member on a vocabulary an earlier schema had, no ownership form, no
    # component key, and no field on any family an earlier schema had.
    rows.extend(
        _Introduction("fact_family", "FactFamily", family.value, SCHEMA_13)
        for family in _SCHEMA_13_FAMILIES
    )
    # Schema 14 adds two families and two whole vocabularies, and one
    # omit-when-empty field on a family schema 3 already had --
    # ``AdvantageFact.requires_proficiencies``, registered in
    # :data:`_POST_SCHEMA_3_FIELDS` rather than here, exactly as schema 11's
    # ``MovementAllowanceFact.window`` is. No ownership form, no component key,
    # and no newly required or newly nullable field on any accepted family.
    rows.extend(
        _Introduction("fact_family", "FactFamily", family.value, SCHEMA_14)
        for family in _SCHEMA_14_FAMILIES
    )
    for vocabulary, members in _SCHEMA_14_VOCABULARY_MEMBERS.items():
        rows.extend(
            _Introduction("vocabulary_member", vocabulary, member, SCHEMA_14)
            for member in members
        )
    # Schema 15 adds one family and the one vocabulary minted with it. No
    # field on any accepted family, no ownership form and no component key,
    # so both hand-maintained tables above are the whole registration --
    # which is the failure packet section 9 records as Diagnosis 1b.
    rows.extend(
        _Introduction("fact_family", "FactFamily", family.value, SCHEMA_15)
        for family in _SCHEMA_15_FAMILIES
    )
    for vocabulary, members in _SCHEMA_15_VOCABULARY_MEMBERS.items():
        rows.extend(
            _Introduction("vocabulary_member", vocabulary, member, SCHEMA_15)
            for member in members
        )
    # Schema 16 adds one relationship kind and nothing else.
    for vocabulary, members in _SCHEMA_16_VOCABULARY_MEMBERS.items():
        rows.extend(
            _Introduction("vocabulary_member", vocabulary, member, SCHEMA_16)
            for member in members
        )
    # Schema 17 adds one vocabulary, reachable only through a reference field
    # the field registry already gates; its rows are redundant on purpose, as
    # schema 4's rows for wholly new vocabularies are.
    for vocabulary, members in _SCHEMA_17_VOCABULARY_MEMBERS.items():
        rows.extend(
            _Introduction("vocabulary_member", vocabulary, member, SCHEMA_17)
            for member in members
        )
    # Schema 18 adds two families and the two vocabularies minted with them,
    # and nothing else, as schema 15 does.
    rows.extend(
        _Introduction("fact_family", "FactFamily", family.value, SCHEMA_18)
        for family in _SCHEMA_18_FAMILIES
    )
    for vocabulary, members in _SCHEMA_18_VOCABULARY_MEMBERS.items():
        rows.extend(
            _Introduction("vocabulary_member", vocabulary, member, SCHEMA_18)
            for member in members
        )
    # Schema 19 adds its families and the vocabularies minted with them; its
    # four WeaponPropertyFact fields are gated by the field registry.
    rows.extend(
        _Introduction("fact_family", "FactFamily", family.value, SCHEMA_19)
        for family in _SCHEMA_19_FAMILIES
    )
    for vocabulary, members in _SCHEMA_19_VOCABULARY_MEMBERS.items():
        rows.extend(
            _Introduction("vocabulary_member", vocabulary, member, SCHEMA_19)
            for member in members
        )
    # Schema 20 adds one family and no vocabulary.
    rows.extend(
        _Introduction("fact_family", "FactFamily", family.value, SCHEMA_20)
        for family in _SCHEMA_20_FAMILIES
    )
    # Schema 21 adds two families and the one vocabulary minted with them.
    rows.extend(
        _Introduction("fact_family", "FactFamily", family.value, SCHEMA_21)
        for family in _SCHEMA_21_FAMILIES
    )
    for vocabulary, members in _SCHEMA_21_VOCABULARY_MEMBERS.items():
        rows.extend(
            _Introduction("vocabulary_member", vocabulary, member, SCHEMA_21)
            for member in members
        )
    # Schema 22 adds one family and no vocabulary; its one value shape is
    # reachable only through that family.
    rows.extend(
        _Introduction("fact_family", "FactFamily", family.value, SCHEMA_22)
        for family in _SCHEMA_22_FAMILIES
    )
    # Schema 24 adds two families and the one vocabulary minted with them.
    rows.extend(
        _Introduction("fact_family", "FactFamily", family.value, SCHEMA_24)
        for family in _SCHEMA_24_FAMILIES
    )
    for vocabulary, members in _SCHEMA_24_VOCABULARY_MEMBERS.items():
        rows.extend(
            _Introduction("vocabulary_member", vocabulary, member, SCHEMA_24)
            for member in members
        )
    # Schema 25 adds five families and the three vocabularies minted with them.
    rows.extend(
        _Introduction("fact_family", "FactFamily", family.value, SCHEMA_25)
        for family in _SCHEMA_25_FAMILIES
    )
    for vocabulary, members in _SCHEMA_25_VOCABULARY_MEMBERS.items():
        rows.extend(
            _Introduction("vocabulary_member", vocabulary, member, SCHEMA_25)
            for member in members
        )
    # Schema 26 adds one family and no vocabulary.
    rows.extend(
        _Introduction("fact_family", "FactFamily", family.value, SCHEMA_26)
        for family in _SCHEMA_26_FAMILIES
    )
    # Schema 27 adds two families and no vocabulary.
    rows.extend(
        _Introduction("fact_family", "FactFamily", family.value, SCHEMA_27)
        for family in _SCHEMA_27_FAMILIES
    )
    # Schema 28 adds one family and no vocabulary.
    rows.extend(
        _Introduction("fact_family", "FactFamily", family.value, SCHEMA_28)
        for family in _SCHEMA_28_FAMILIES
    )
    # Schema 29 adds six families and the one vocabulary minted with them.
    rows.extend(
        _Introduction("fact_family", "FactFamily", family.value, SCHEMA_29)
        for family in _SCHEMA_29_FAMILIES
    )
    for vocabulary, members in _SCHEMA_29_VOCABULARY_MEMBERS.items():
        rows.extend(
            _Introduction("vocabulary_member", vocabulary, member, SCHEMA_29)
            for member in members
        )
    # Schema 30 adds one family and no vocabulary.
    rows.extend(
        _Introduction("fact_family", "FactFamily", family.value, SCHEMA_30)
        for family in _SCHEMA_30_FAMILIES
    )
    # Schema 31 adds six families and the three vocabularies minted with them.
    rows.extend(
        _Introduction("fact_family", "FactFamily", family.value, SCHEMA_31)
        for family in _SCHEMA_31_FAMILIES
    )
    for vocabulary, members in _SCHEMA_31_VOCABULARY_MEMBERS.items():
        rows.extend(
            _Introduction("vocabulary_member", vocabulary, member, SCHEMA_31)
            for member in members
        )
    # Schema 32 adds five families and the two vocabularies minted with them.
    rows.extend(
        _Introduction("fact_family", "FactFamily", family.value, SCHEMA_32)
        for family in _SCHEMA_32_FAMILIES
    )
    for vocabulary, members in _SCHEMA_32_VOCABULARY_MEMBERS.items():
        rows.extend(
            _Introduction("vocabulary_member", vocabulary, member, SCHEMA_32)
            for member in members
        )
    # Schema 33 adds one family and no vocabulary.
    rows.extend(
        _Introduction("fact_family", "FactFamily", family.value, SCHEMA_33)
        for family in _SCHEMA_33_FAMILIES
    )
    # Schema 34 adds four families and the two vocabularies minted with them.
    rows.extend(
        _Introduction("fact_family", "FactFamily", family.value, SCHEMA_34)
        for family in _SCHEMA_34_FAMILIES
    )
    for vocabulary, members in _SCHEMA_34_VOCABULARY_MEMBERS.items():
        rows.extend(
            _Introduction("vocabulary_member", vocabulary, member, SCHEMA_34)
            for member in members
        )
    # Schema 35 adds three families and one member of an accepted vocabulary.
    rows.extend(
        _Introduction("fact_family", "FactFamily", family.value, SCHEMA_35)
        for family in _SCHEMA_35_FAMILIES
    )
    for vocabulary, members in _SCHEMA_35_VOCABULARY_MEMBERS.items():
        rows.extend(
            _Introduction("vocabulary_member", vocabulary, member, SCHEMA_35)
            for member in members
        )
    # Schema 36 adds seven families and nothing else.
    rows.extend(
        _Introduction("fact_family", "FactFamily", family.value, SCHEMA_36)
        for family in _SCHEMA_36_FAMILIES
    )
    # Schema 37 adds seven families and nothing else.
    rows.extend(
        _Introduction("fact_family", "FactFamily", family.value, SCHEMA_37)
        for family in _SCHEMA_37_FAMILIES
    )
    # Schema 38 adds eight families and nothing else.
    rows.extend(
        _Introduction("fact_family", "FactFamily", family.value, SCHEMA_38)
        for family in _SCHEMA_38_FAMILIES
    )
    # Schema 39 adds three families and nothing else.
    rows.extend(
        _Introduction("fact_family", "FactFamily", family.value, SCHEMA_39)
        for family in _SCHEMA_39_FAMILIES
    )
    rows.extend(
        _Introduction("nullable_field", _OPTIONAL_SINCE_WIRE_NAMES[owner], key, arrived)
        for owner, keys in _OPTIONAL_SINCE.items()
        for key, arrived in keys.items()
    )
    return tuple(sorted(rows, key=lambda r: (r.kind, r.owner, r.name)))


def introduction_manifest() -> list[dict[str, object]]:
    """The manifest, in the shape the schema payload carries it.

    **Identity-bound on purpose.** This is emitted by
    :func:`representation_schema_payload`, so the schema hash covers it.
    Removing a row to let something through changes the hash, which no longer
    matches the destination pin in
    :mod:`~afterworlds.ingestion.mechanical.schema_lift`, so ``lift_for``
    refuses the transition. The legality contract therefore cannot be quietly
    loosened while the registered lift keeps working — loosening it invalidates
    the lift, which is the failure this whole module is built around.
    """
    return [
        {
            "kind": row.kind,
            # **No class name, here or anywhere in this payload.** A vocabulary
            # is identified the way ``draft_vocabularies`` identifies one and the
            # way the wire actually constrains it — by its complete admitted
            # value set — because no payload carries a type tag and identity may
            # not depend on what a payload cannot show. Two structurally
            # identical vocabularies render identically, which this module
            # already holds to be correct.
            #
            # The *lookup* keeps its class key internally and is deliberately not
            # emitted: two vocabularies genuinely share the values ``day`` and
            # ``increase`` across the schema-3/4 boundary, so a value-only
            # decision would refuse content schema 3 states.
            "vocabulary": _vocabulary_shape(row.owner),
            "name": row.name,
            "introduced_in": row.introduced_in,
        }
        for row in _introductions()
    ]


def _vocabulary_shape(owner: str) -> list[str] | None:
    """The admitted values of *owner*, or ``None`` where it is not a vocabulary.

    ``fact_family``, ``reference_ownership`` and ``nullable_field`` rows name a
    discriminator, an ownership form and a key respectively; none is a
    vocabulary, and inventing a value set for them would assert a shape the wire
    does not have.
    """
    members = (
        _SCHEMA_4_VOCABULARY_ALL.get(owner)
        or _SCHEMA_5_VOCABULARY_ALL.get(owner)
        or _SCHEMA_6_VOCABULARY_ALL.get(owner)
        or _SCHEMA_7_VOCABULARY_ALL.get(owner)
        or _SCHEMA_8_VOCABULARY_ALL.get(owner)
        or _SCHEMA_9_VOCABULARY_ALL.get(owner)
        or _SCHEMA_10_VOCABULARY_ALL.get(owner)
        or _SCHEMA_11_VOCABULARY_ALL.get(owner)
        or _SCHEMA_14_VOCABULARY_ALL.get(owner)
        or _SCHEMA_15_VOCABULARY_ALL.get(owner)
        or _SCHEMA_16_VOCABULARY_ALL.get(owner)
        or _SCHEMA_17_VOCABULARY_MEMBERS.get(owner)
        or _SCHEMA_18_VOCABULARY_MEMBERS.get(owner)
        or _SCHEMA_19_VOCABULARY_MEMBERS.get(owner)
        or _SCHEMA_21_VOCABULARY_MEMBERS.get(owner)
        or _SCHEMA_24_VOCABULARY_MEMBERS.get(owner)
        or _SCHEMA_25_VOCABULARY_MEMBERS.get(owner)
        or _SCHEMA_29_VOCABULARY_MEMBERS.get(owner)
        or _SCHEMA_31_VOCABULARY_MEMBERS.get(owner)
        or _SCHEMA_32_VOCABULARY_MEMBERS.get(owner)
        or _SCHEMA_34_VOCABULARY_MEMBERS.get(owner)
    )
    return None if members is None else sorted(members)


def post_schema_3_violations(obj: object, schema_version: str) -> list[str]:
    """Post-schema-3 fields holding meaning that *schema_version* cannot state.

    The legality half of the omission rule. Recurses through nested value
    objects and collections so a ``RollSpec.skill`` buried in an
    ``AdvantageFact`` inside a ``ComponentOption`` is still caught.

    **Precondition: the graph is already structurally admitted.** This asks
    whether admitted meaning is *legal* under a declared schema; it does not ask
    whether a value may be read at all. That is
    :func:`structural_admission_violations`, and every production path reaches
    this through :func:`declared_meaning_violations`, which runs it to completion
    first and returns on any finding.

    Stated as a contract rather than defended in here on purpose. Schema-version
    legality does not own structural admission, and adding type cases to this
    walker until it could survive arbitrary input would turn it into a second
    recursive validator with its own drifting copy of the field contracts
    (#137 round 13).
    """
    findings: list[str] = []
    _collect_post_schema_3(obj, schema_version, "", findings)
    return findings


def declared_meaning_violations(
    draft: RepresentationDraft, schema_version: str
) -> list[str]:
    """Meaning *draft* carries that its declared schema cannot state.

    The reusable half of one invariant: **a representation interpreted under a
    declared schema must reject meaning that schema cannot state.** Two ways a
    representation breaks it, and both have to be checked together or the pair
    keeps being rediscovered one seam at a time:

    * a field, family, vocabulary member or ownership form the declared version
      never had (:func:`post_schema_3_violations`); and
    * a structure outside the closed declaration — a subclass canonicalizes to
      its declared base's payload, so its extra state is real and invisible
      (:func:`held_structure_violations`).

    Version-independent by design where the rule is version-independent: the
    structural checks do not take *schema_version* because holding an undeclared
    structure is illegal under every contract.

    **The closed structure is checked whole, and first.**
    :func:`representation_draft_violations` covers the top-level boundary — the
    draft itself, the exact ``tuple`` type of each of the six collections, and
    the exact type of every element in them — and
    :func:`held_structure_violations` covers everything nested below it. Only
    together do they state "outside the closed declaration"; separately, each is
    a rule with three uncovered axes, and ``verify_lift`` certified a subclassed
    draft, a subclassed collection and a subclassed record as unchanged for
    exactly that reason (#137 round 10).

    The top-level check **returns immediately** rather than accumulating. It is
    not tidiness: ``RepresentationDraft`` is not a closed value object, so
    :func:`_declared_type` resolves a hostile draft subclass to *itself* and the
    post-schema-3 walk below would iterate and read its smuggled fields, while
    ``held_structure_violations`` would consult a hostile collection's
    ``__iter__``. Observing the value is the thing being refused, so nothing may
    look at it after the shape is known to be wrong.

    Callers add the *contract recognition* half — that the declared
    ``(version, hash)`` pair is one this build accepts authority under — which
    lives in :mod:`schema_lift` beside the registry that knows the answer. See
    :func:`~afterworlds.ingestion.mechanical.schema_lift.schema_binding_violations`.
    """
    if structural := structural_admission_violations(draft):
        return structural
    return post_schema_3_violations(draft, schema_version) + held_structure_violations(
        draft
    )


def _collect_post_schema_3(
    value: object, schema_version: str, path: str, findings: list[str]
) -> None:
    if isinstance(value, StrEnum):
        # A vocabulary member added to a field the declared schema already had.
        # The field registry cannot see this case at all: the field is old, and
        # only the *value* is new.
        for member_index, arrived in (
            (_SCHEMA_4_MEMBER_INDEX, SCHEMA_4),
            (_SCHEMA_5_MEMBER_INDEX, SCHEMA_5),
            (_SCHEMA_6_MEMBER_INDEX, SCHEMA_6),
            (_SCHEMA_7_MEMBER_INDEX, SCHEMA_7),
            (_SCHEMA_8_MEMBER_INDEX, SCHEMA_8),
            (_SCHEMA_9_MEMBER_INDEX, SCHEMA_9),
            (_SCHEMA_10_MEMBER_INDEX, SCHEMA_10),
            (_SCHEMA_11_MEMBER_INDEX, SCHEMA_11),
            (_SCHEMA_14_MEMBER_INDEX, SCHEMA_14),
            (_SCHEMA_15_MEMBER_INDEX, SCHEMA_15),
            (_SCHEMA_16_MEMBER_INDEX, SCHEMA_16),
            (_SCHEMA_17_MEMBER_INDEX, SCHEMA_17),
            (_SCHEMA_18_MEMBER_INDEX, SCHEMA_18),
            (_SCHEMA_19_MEMBER_INDEX, SCHEMA_19),
            (_SCHEMA_21_MEMBER_INDEX, SCHEMA_21),
            (_SCHEMA_24_MEMBER_INDEX, SCHEMA_24),
            (_SCHEMA_25_MEMBER_INDEX, SCHEMA_25),
            (_SCHEMA_29_MEMBER_INDEX, SCHEMA_29),
            (_SCHEMA_31_MEMBER_INDEX, SCHEMA_31),
            (_SCHEMA_32_MEMBER_INDEX, SCHEMA_32),
            (_SCHEMA_34_MEMBER_INDEX, SCHEMA_34),
            (_SCHEMA_35_MEMBER_INDEX, SCHEMA_35),
        ):
            if (
                type(value).__name__,
                value.value,
            ) in member_index and not _version_states(schema_version, arrived):
                findings.append(
                    f"{path or 'value'}: declares schema {schema_version!r}, "
                    f"whose {type(value).__name__} does not admit "
                    f"{value.value!r} — that arrived with {arrived}; refusing to "
                    "read a value the declared contract cannot state"
                )
        return
    if is_dataclass(value) and not isinstance(value, type):
        # Parent admission, on the same rule as the structural walker. This one
        # reads every declared field with ``getattr`` to recurse, so narrowing a
        # subclass to its base here would let the subclass execute before any
        # gate had refused it — the ordering this round settles (#137 round 12).
        # An unadmitted value is not walked and not reported: the refusal
        # belongs to ``held_structure_violations``, which
        # ``declared_meaning_violations`` runs beside this.
        declared = type(value)
        if declared not in _admitted_structures():
            return
        # A family the declared union did not have. Keyed by discriminator
        # rather than class, because that is what a payload carries.
        family = getattr(declared, "FAMILY", None)
        if isinstance(family, FactFamily):
            for families, arrived in _FAMILY_INTRODUCTIONS:
                if family in families and not _version_states(schema_version, arrived):
                    findings.append(
                        f"{path or 'fact'}: declares schema {schema_version!r}, "
                        f"whose closed union has no {family.value!r} family — "
                        f"that arrived with {arrived}; refusing to read "
                        "authority the declared contract cannot state"
                    )
        if (
            declared is ReferenceDraft
            and getattr(value, "from_component_key", None) == RECORD_OWNED_REFERENCE
            and not _version_states(schema_version, SCHEMA_4)
        ):
            findings.append(
                f"{path or 'reference'}: declares schema {schema_version!r}, "
                "which has no 'record_owned' reference form — that arrived "
                f"with {SCHEMA_4}; refusing to read an ownership the declared "
                "contract cannot state"
            )
        # A field a later schema made *required* on a family an earlier schema
        # already had. The omission registry below cannot see this case: the key
        # is never absent, so there is no empty state to gate on, and its mere
        # presence is meaning the earlier contract could not state.
        for key, arrived in _REQUIRED_SINCE.get(declared.__name__, {}).items():
            if not _version_states(schema_version, arrived):
                where = f"{path}.{key}" if path else key
                findings.append(
                    f"{where}: declares schema {schema_version!r}, which has no "
                    f"{key!r} key — that arrived with {arrived} and is required "
                    "there; refusing to read a distinction the declared contract "
                    "cannot state"
                )
        # A field a later schema made *optional* on a family an earlier schema
        # already had. The key is present under both contracts, so neither the
        # omission registry nor the required-since one fires: what the earlier
        # contract cannot state is the null itself.
        for key, arrived in _OPTIONAL_SINCE.get(declared.__name__, {}).items():
            if getattr(value, key, None) is None and not _version_states(
                schema_version, arrived
            ):
                where = f"{path}.{key}" if path else key
                findings.append(
                    f"{where}: declares schema {schema_version!r}, which "
                    f"requires {key!r} to be stated — stating none arrived "
                    f"with {arrived}; refusing to read a distinction the "
                    "declared contract cannot state"
                )
        omitted = _POST_SCHEMA_3_FIELDS.get(declared.__name__, {})
        for field in fields(declared):
            child = getattr(value, field.name)
            where = f"{path}.{field.name}" if path else field.name
            rule = omitted.get(field.name)
            if (
                rule is not None
                and not rule.is_empty(child)
                and not _version_states(schema_version, rule.introduced_in)
            ):
                findings.append(
                    f"{where}: declares schema {schema_version!r}, which has "
                    f"no {rule.key!r} key — that arrived with "
                    f"{rule.introduced_in}; refusing to omit meaning-bearing "
                    "data to reproduce a legacy identity"
                )
            _collect_post_schema_3(child, schema_version, where, findings)
        return
    if isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            _collect_post_schema_3(item, schema_version, f"{path}[{index}]", findings)


def _version_states(declared: str, introduced_in: str) -> bool:
    """Whether *declared* is a version whose contract includes *introduced_in*.

    Membership, never ordering: a lexical or numeric ">=" on version strings is
    exactly the "newer version is compatible" inference this module refuses. The
    table is explicit, so an unrecognised declaration states nothing.
    """
    return introduced_in in _VERSION_STATES.get(declared, frozenset())


#: Which post-schema-3 introductions each merged version is allowed to state.
#: Explicit rows for the same reason ``_MERGED_COMPONENT_FIELDS`` uses them: a
#: later succession must not silently inherit an earlier row.
SCHEMA_4 = "5d-representation-schema-4"

#: The families schema 4 admitted. Named by member so the set is auditable at a
#: glance, and resolved to live enum members so a rename cannot leave a stale
#: string behind.
_SCHEMA_4_FAMILIES: tuple[FactFamily, ...] = (
    FactFamily.CONDITION_REMOVAL_RESTRICTION,
    FactFamily.DAMAGE_MODIFICATION,
    FactFamily.DERIVED_QUANTITY,
    FactFamily.EFFECT_TERMINATION,
    FactFamily.SIZE_KEYED_QUANTITY,
)

#: Every vocabulary value schema 4 admitted, by vocabulary.
#:
#: Two groups, deliberately in one table. The first four vocabularies existed at
#: schema 3 and *gained* members, so only the named members are new and the rest
#: stay legal — this is the group a field-keyed registry can never catch, since
#: the field itself is old. The remainder are vocabularies schema 4 introduced
#: whole; every member is new, and listing them is redundant with the family or
#: field that reaches them. See :class:`_Introduction` for why the redundancy is
#: kept.
_SCHEMA_4_VOCABULARY_MEMBERS: dict[str, tuple[str, ...]] = {
    # Added to vocabularies schema 3 already had.
    "ApplicabilityKind": (
        ApplicabilityKind.CONSUMPTION_THRESHOLD.value,
        ApplicabilityKind.DAMAGE_OUTCOME.value,
        ApplicabilityKind.ELAPSED_DURATION.value,
        ApplicabilityKind.ROLL_OUTCOME.value,
    ),
    "Comparison": (Comparison.LESS_THAN.value,),
    "ScalingBasis": (ScalingBasis.DISTANCE_FALLEN.value,),
    "TimeUnit": (TimeUnit.SECOND.value,),
    # Vocabularies schema 4 introduced whole.
    "DamageModDirection": tuple(m.value for m in DamageModDirection),
    "DamageOutcome": tuple(m.value for m in DamageOutcome),
    "MeasureUnit": tuple(m.value for m in MeasureUnit),
    "RecurrenceBoundary": tuple(m.value for m in RecurrenceBoundary),
    "RequiredQuantity": tuple(m.value for m in RequiredQuantity),
    "Skill": tuple(m.value for m in Skill),
    "TerminationScope": tuple(m.value for m in TerminationScope),
    "TimePeriod": tuple(m.value for m in TimePeriod),
}

#: Every admitted value of each vocabulary the manifest names, for rendering it
#: in the schema payload without naming its class. Derived from the live enums,
#: so a member added later cannot leave a stale rendering behind.
_SCHEMA_4_VOCABULARY_ALL: dict[str, tuple[str, ...]] = {
    "ApplicabilityKind": tuple(m.value for m in ApplicabilityKind),
    "Comparison": tuple(m.value for m in Comparison),
    "ScalingBasis": tuple(m.value for m in ScalingBasis),
    "TimeUnit": tuple(m.value for m in TimeUnit),
    "DamageModDirection": tuple(m.value for m in DamageModDirection),
    "DamageOutcome": tuple(m.value for m in DamageOutcome),
    "MeasureUnit": tuple(m.value for m in MeasureUnit),
    "RecurrenceBoundary": tuple(m.value for m in RecurrenceBoundary),
    "RequiredQuantity": tuple(m.value for m in RequiredQuantity),
    "Skill": tuple(m.value for m in Skill),
    "TerminationScope": tuple(m.value for m in TerminationScope),
    "TimePeriod": tuple(m.value for m in TimePeriod),
}

#: Fast lookup for the recursion: ``(vocabulary, value) -> introduced_in``.
_SCHEMA_4_MEMBER_INDEX: frozenset[tuple[str, str]] = frozenset(
    (vocabulary, member)
    for vocabulary, members in _SCHEMA_4_VOCABULARY_MEMBERS.items()
    for member in members
)

SCHEMA_5 = "5d-representation-schema-5"

#: Every vocabulary value schema 5 admitted, by vocabulary. One entry: schema 5
#: adds no member to a vocabulary schema 4 already had, and introduces
#: :class:`DistanceUnit` whole.
_SCHEMA_5_VOCABULARY_MEMBERS: dict[str, tuple[str, ...]] = {
    "DistanceUnit": tuple(m.value for m in DistanceUnit),
}

_SCHEMA_5_VOCABULARY_ALL: dict[str, tuple[str, ...]] = {
    "DistanceUnit": tuple(m.value for m in DistanceUnit),
}

_SCHEMA_5_MEMBER_INDEX: frozenset[tuple[str, str]] = frozenset(
    (vocabulary, member)
    for vocabulary, members in _SCHEMA_5_VOCABULARY_MEMBERS.items()
    for member in members
)

SCHEMA_6 = "5d-representation-schema-6"

#: The families schema 6 admitted, for batch ``actions-1``. Named by member for
#: the same reason schema 4's are: the set stays auditable at a glance and a
#: rename cannot leave a stale string behind.
_SCHEMA_6_FAMILIES: tuple[FactFamily, ...] = (
    FactFamily.ACTION_ALLOWANCE,
    FactFamily.ACTIVATION_COST_ELIGIBILITY,
    FactFamily.EFFECT_DURATION,
    FactFamily.EQUIPMENT_CHANGE,
    FactFamily.MOVEMENT_ALLOWANCE,
    FactFamily.MOVEMENT_INTERLEAVE,
    FactFamily.REACTION_PROVOCATION,
    FactFamily.RECURRING_ACTION_REQUIREMENT,
    FactFamily.RESOURCE_EXPENDITURE,
    FactFamily.RETRY_RESTRICTION,
    FactFamily.SUSTAINED_STATE_REQUIREMENT,
    FactFamily.TRIGGERED_RESOLUTION,
)

#: Every vocabulary value schema 6 admitted, by vocabulary — the same two groups
#: schema 4's table holds, and in one table for the same reason.
_SCHEMA_6_VOCABULARY_MEMBERS: dict[str, tuple[str, ...]] = {
    # Added to vocabularies earlier schemas already had. This is the group no
    # field-keyed registry can catch: the field is old and only the value is new.
    "ApplicabilityKind": (
        ApplicabilityKind.ANY_OF.value,
        ApplicabilityKind.CONDITION_STATE.value,
        ApplicabilityKind.COVER.value,
        ApplicabilityKind.EFFECT_STATE.value,
        ApplicabilityKind.OBSCUREMENT.value,
    ),
    "DcKind": (
        DcKind.HIGHER_OF_FIXED_OR_TARGET_ABILITY_SCORE.value,
        DcKind.RECORDED_CHECK_TOTAL.value,
    ),
    "RollActor": (RollActor.ALLY.value,),
    # Vocabularies schema 6 introduced whole.
    "AllowanceScope": tuple(m.value for m in AllowanceScope),
    "AttackRelativeTiming": tuple(m.value for m in AttackRelativeTiming),
    "BenefitUseLimit": tuple(m.value for m in BenefitUseLimit),
    # **Frozen to the pair schema 6 actually admitted**, and the only row in
    # this table that may not be derived from its live enum. Schema 10 adds
    # ``half``; a derived row would hand that member to schema 6 retroactively
    # and a schema-6 artifact carrying it would pass a check that exists to
    # refuse it. The whole live vocabulary is still what the payload renders —
    # see :data:`_SCHEMA_6_VOCABULARY_ALL`.
    "CoverDegree": (CoverDegree.THREE_QUARTERS.value, CoverDegree.TOTAL.value),
    "EligibilitySubject": tuple(m.value for m in EligibilitySubject),
    "EquipmentChange": tuple(m.value for m in EquipmentChange),
    # **Frozen to the pair schema 6 admitted**, as ``CoverDegree`` is: schema
    # 35 adds ``heroic_inspiration``, and a derived row would hand it to
    # schema 6 retroactively. The live vocabulary is what the payload renders
    # (:data:`_SCHEMA_6_VOCABULARY_ALL`).
    "ExpendableResource": (
        ExpendableResource.SPELL_SLOT.value,
        ExpendableResource.CASTING_RESOURCES.value,
    ),
    "GrantedActivity": tuple(m.value for m in GrantedActivity),
    "InterleavePoint": tuple(m.value for m in InterleavePoint),
    "MovementAllowanceBasis": tuple(m.value for m in MovementAllowanceBasis),
    "ObscurementState": tuple(m.value for m in ObscurementState),
    "ResolutionTiming": tuple(m.value for m in ResolutionTiming),
    "SustainedState": tuple(m.value for m in SustainedState),
    "TriggeredReaction": tuple(m.value for m in TriggeredReaction),
}

#: ``CoverDegree`` joins the three written-out rows rather than the derived
#: ones: :data:`_SCHEMA_6_VOCABULARY_MEMBERS` now names two of its members, and
#: inheriting that here would render a vocabulary two thirds of its real size in
#: the identity-bound payload.
_SCHEMA_6_VOCABULARY_ALL: dict[str, tuple[str, ...]] = {
    "ApplicabilityKind": tuple(m.value for m in ApplicabilityKind),
    "CoverDegree": tuple(m.value for m in CoverDegree),
    "DcKind": tuple(m.value for m in DcKind),
    "ExpendableResource": tuple(m.value for m in ExpendableResource),
    "RollActor": tuple(m.value for m in RollActor),
    **{
        name: members
        for name, members in _SCHEMA_6_VOCABULARY_MEMBERS.items()
        if name
        not in (
            "ApplicabilityKind",
            "CoverDegree",
            "DcKind",
            "ExpendableResource",
            "RollActor",
        )
    },
}

_SCHEMA_6_MEMBER_INDEX: frozenset[tuple[str, str]] = frozenset(
    (vocabulary, member)
    for vocabulary, members in _SCHEMA_6_VOCABULARY_MEMBERS.items()
    for member in members
)

SCHEMA_7 = "5d-representation-schema-7"

#: Schema 7 adds **no fact family**. Its whole surface is one applicability
#: kind, one closed value object the ``components`` half of the payload already
#: describes by shape, and the intrinsic rules that make a threshold name a real
#: casting time. That is deliberately the smallest extension that closes the
#: ``actions-1`` schema stop S-1, and nothing else rides along with it.
_SCHEMA_7_VOCABULARY_MEMBERS: dict[str, tuple[str, ...]] = {
    "ApplicabilityKind": (ApplicabilityKind.SPELL_CASTING_TIME.value,),
}

_SCHEMA_7_VOCABULARY_ALL: dict[str, tuple[str, ...]] = {
    "ApplicabilityKind": tuple(m.value for m in ApplicabilityKind),
}

_SCHEMA_7_MEMBER_INDEX: frozenset[tuple[str, str]] = frozenset(
    (vocabulary, member)
    for vocabulary, members in _SCHEMA_7_VOCABULARY_MEMBERS.items()
    for member in members
)

SCHEMA_8 = "5d-representation-schema-8"

#: The one family schema 8 admitted, for batch ``attitudes-1``. Named by member
#: for the same reason schema 4's and schema 6's are.
_SCHEMA_8_FAMILIES: tuple[FactFamily, ...] = (FactFamily.DEFAULT_ATTITUDE,)

#: Schema 8 introduces :class:`Attitude` whole and adds nothing to a vocabulary
#: an earlier schema already had. Every member is registered, including the two
#: no fact in this build instantiates: the vocabulary is admitted at its
#: *printed* closure, and a member reachable only through a family this schema
#: also introduced is registered redundantly for the reason
#: :class:`_Introduction` states.
_SCHEMA_8_VOCABULARY_MEMBERS: dict[str, tuple[str, ...]] = {
    "Attitude": tuple(m.value for m in Attitude),
}

_SCHEMA_8_VOCABULARY_ALL: dict[str, tuple[str, ...]] = dict(
    _SCHEMA_8_VOCABULARY_MEMBERS
)

_SCHEMA_8_MEMBER_INDEX: frozenset[tuple[str, str]] = frozenset(
    (vocabulary, member)
    for vocabulary, members in _SCHEMA_8_VOCABULARY_MEMBERS.items()
    for member in members
)

SCHEMA_9 = "5d-representation-schema-9"

#: The seven families schema 9 admitted, for batch ``areas-of-effect-1``. One
#: per distinct rule the class prints, named by member for the same reason
#: schema 4's, 6's and 8's are.
_SCHEMA_9_FAMILIES: tuple[FactFamily, ...] = (
    FactFamily.AREA_ORIGIN,
    FactFamily.AREA_DIMENSION_REQUIREMENT,
    FactFamily.AREA_ORIGIN_INCLUSION,
    FactFamily.AREA_WIDTH_RELATION,
    FactFamily.AREA_ORIGIN_MOVEMENT,
    FactFamily.BLOCKED_LINE_EXCLUSION,
    FactFamily.UNSEEN_ORIGIN_RELOCATION,
)

#: Schema 9 introduces eleven vocabularies whole and adds nothing to a
#: vocabulary an earlier schema already had. :class:`CoverDegree` is *not* here:
#: :class:`BlockedLineExclusionFact` reuses it exactly as schema 6 declared it,
#: and a row here would claim schema 9 introduced a member it did not.
_SCHEMA_9_VOCABULARY_MEMBERS: dict[str, tuple[str, ...]] = {
    "AreaOriginKind": tuple(m.value for m in AreaOriginKind),
    "AreaExtentPattern": tuple(m.value for m in AreaExtentPattern),
    "AreaOriginPlacement": tuple(m.value for m in AreaOriginPlacement),
    "AreaDimension": tuple(m.value for m in AreaDimension),
    "AreaOriginInclusion": tuple(m.value for m in AreaOriginInclusion),
    "AreaWidthRelation": tuple(m.value for m in AreaWidthRelation),
    "AreaMovementSuspension": tuple(m.value for m in AreaMovementSuspension),
    "BlockedLineQuantifier": tuple(m.value for m in BlockedLineQuantifier),
    "UnseenPlacement": tuple(m.value for m in UnseenPlacement),
    "InterveningObstruction": tuple(m.value for m in InterveningObstruction),
    "RelocatedOrigin": tuple(m.value for m in RelocatedOrigin),
}

_SCHEMA_9_VOCABULARY_ALL: dict[str, tuple[str, ...]] = dict(
    _SCHEMA_9_VOCABULARY_MEMBERS
)

_SCHEMA_9_MEMBER_INDEX: frozenset[tuple[str, str]] = frozenset(
    (vocabulary, member)
    for vocabulary, members in _SCHEMA_9_VOCABULARY_MEMBERS.items()
    for member in members
)

SCHEMA_10 = "5d-representation-schema-10"

#: The five families schema 10 admitted, for batch ``cover-1``. One per distinct
#: rule the Cover class prints across its two printings, named by member for the
#: same reason schema 4's, 6's, 8's and 9's are.
_SCHEMA_10_FAMILIES: tuple[FactFamily, ...] = (
    FactFamily.COVER_DEFENSIVE_BONUS,
    FactFamily.COVER_TARGETING_PROHIBITION,
    FactFamily.COVER_PROVISION,
    FactFamily.COVER_BENEFIT_ORIGIN,
    FactFamily.COVER_DEGREE_SELECTION,
)

#: Schema 10 introduces eight vocabularies whole **and adds one member to a
#: vocabulary an earlier schema already had** — the first succession to do that
#: since schema 6, and the case schema 9's comment said belonged to "the batch
#: that reads it".
#:
#: ``CoverDegree`` therefore sits in the first group, the one no field-keyed
#: registry can catch: :attr:`Applicability.cover` and
#: :attr:`BlockedLineExclusionFact.blocking_cover` are schema-6 and schema-9
#: fields respectively, and only the *value* ``half`` is new. Both are the real
#: legality witnesses: a schema-9 artifact stating ``Applicability(kind=COVER,
#: cover=HALF)`` carries a member schema 9 never admitted, in a field schema 9
#: had.
_SCHEMA_10_VOCABULARY_MEMBERS: dict[str, tuple[str, ...]] = {
    # Added to a vocabulary an earlier schema already had.
    "CoverDegree": (CoverDegree.HALF.value,),
    # Vocabularies schema 10 introduced whole.
    "CoverDefense": tuple(m.value for m in CoverDefense),
    "TargetingProhibition": tuple(m.value for m in TargetingProhibition),
    "CoverOfferor": tuple(m.value for m in CoverOfferor),
    "CoverageThreshold": tuple(m.value for m in CoverageThreshold),
    "CoveredInteraction": tuple(m.value for m in CoveredInteraction),
    "BenefitOriginSide": tuple(m.value for m in BenefitOriginSide),
    "CoverDegreeSelection": tuple(m.value for m in CoverDegreeSelection),
    "CoverDegreeCombination": tuple(m.value for m in CoverDegreeCombination),
}

#: ``CoverDegree`` is written out for the reason schema 4's and 6's mixed tables
#: are: its ``_MEMBERS`` row names one member and its rendering must name all
#: three.
_SCHEMA_10_VOCABULARY_ALL: dict[str, tuple[str, ...]] = {
    "CoverDegree": tuple(m.value for m in CoverDegree),
    **{
        name: members
        for name, members in _SCHEMA_10_VOCABULARY_MEMBERS.items()
        if name != "CoverDegree"
    },
}

_SCHEMA_10_MEMBER_INDEX: frozenset[tuple[str, str]] = frozenset(
    (vocabulary, member)
    for vocabulary, members in _SCHEMA_10_VOCABULARY_MEMBERS.items()
    for member in members
)


SCHEMA_11 = "5d-representation-schema-11"

#: Schema 12 mints no family and no vocabulary, so it has no ``_SCHEMA_12_*``
#: companion tables. Its whole surface is the retention key registered in
#: :data:`_POST_SCHEMA_3_FIELDS` and the nullable binding code registered in
#: :data:`_OPTIONAL_SINCE`.
SCHEMA_12 = "5d-representation-schema-12"

SCHEMA_13 = "5d-representation-schema-13"

#: The one family schema 13 admitted, for batch ``proficiency-1``. Named by
#: member for the same reason schema 4's, 6's, 8's, 9's, 10's and 11's are.
#: It has no ``_SCHEMA_13_VOCABULARY_MEMBERS`` companion because the family
#: mints no vocabulary: its three fields are two integers and a nullable
#: integer, so there is no member index a schema-12 declaration could trip on.
_SCHEMA_13_FAMILIES: tuple[FactFamily, ...] = (FactFamily.PROFICIENCY_BONUS_BAND,)

SCHEMA_14 = "5d-representation-schema-14"

#: The two families schema 14 admitted, for batch ``proficiency-1``'s typed
#: rule inputs. Named by member for the same reason every predecessor's are.
_SCHEMA_14_FAMILIES: tuple[FactFamily, ...] = (
    FactFamily.PROFICIENCY_APPLICATION,
    FactFamily.PROFICIENCY_BONUS_OPERATION_LIMIT,
)

#: Every vocabulary value schema 14 admitted, by vocabulary. Both vocabularies
#: are new whole, so every member is listed; :class:`ProficiencyKind` is
#: reachable through the new application family *and* through
#: ``AdvantageFact.requires_proficiencies``, which is a field on a family
#: schema 3 already had, so listing it here is what makes the legality contract
#: see the members on that second path too.
_SCHEMA_14_VOCABULARY_MEMBERS: dict[str, tuple[str, ...]] = {
    "ProficiencyKind": tuple(sorted(k.value for k in ProficiencyKind)),
    "ProficiencyBonusOperation": tuple(
        sorted(o.value for o in ProficiencyBonusOperation)
    ),
}

#: Both vocabularies are new whole, so the rendering and the introduction are
#: the same set: there is no earlier member a schema-14 row would fail to name.
#: Schema 11's companion exists only because ``MovementMode`` was widened.
_SCHEMA_14_VOCABULARY_ALL: dict[str, tuple[str, ...]] = dict(
    _SCHEMA_14_VOCABULARY_MEMBERS
)

_SCHEMA_14_MEMBER_INDEX: frozenset[tuple[str, str]] = frozenset(
    (vocabulary, member)
    for vocabulary, members in _SCHEMA_14_VOCABULARY_MEMBERS.items()
    for member in members
)

SCHEMA_15 = "5d-representation-schema-15"

#: The one family schema 15 admitted, for the two uses batch ``proficiency-1``
#: read from ``main.spells``. Named by member for the same reason every
#: predecessor's is.
_SCHEMA_15_FAMILIES: tuple[FactFamily, ...] = (FactFamily.PROFICIENCY_BONUS_USE,)

#: Every vocabulary value schema 15 admitted, by vocabulary. One vocabulary,
#: new whole, reachable only through the family minted with it.
_SCHEMA_15_VOCABULARY_MEMBERS: dict[str, tuple[str, ...]] = {
    "ProficiencyBonusUse": tuple(sorted(u.value for u in ProficiencyBonusUse)),
}

#: New whole, so the rendering and the introduction are the same set, exactly
#: as schema 14's are.
_SCHEMA_15_VOCABULARY_ALL: dict[str, tuple[str, ...]] = dict(
    _SCHEMA_15_VOCABULARY_MEMBERS
)

_SCHEMA_15_MEMBER_INDEX: frozenset[tuple[str, str]] = frozenset(
    (vocabulary, member)
    for vocabulary, members in _SCHEMA_15_VOCABULARY_MEMBERS.items()
    for member in members
)

SCHEMA_16 = "5d-representation-schema-16"

#: The one value schema 16 admitted, added to a vocabulary schema 3 already
#: had. Its earlier members get no row, for the reason ``MovementMode``'s do
#: not under schema 11.
_SCHEMA_16_VOCABULARY_MEMBERS: dict[str, tuple[str, ...]] = {
    "RelationshipKind": (RelationshipKind.CATALOGUE_MEMBER.value,),
}

#: Written out because the ``_MEMBERS`` row names one member and the rendering
#: must name all of them, as schema 11's mixed table does.
_SCHEMA_16_VOCABULARY_ALL: dict[str, tuple[str, ...]] = {
    "RelationshipKind": tuple(k.value for k in RelationshipKind),
}

_SCHEMA_16_MEMBER_INDEX: frozenset[tuple[str, str]] = frozenset(
    (vocabulary, member)
    for vocabulary, members in _SCHEMA_16_VOCABULARY_MEMBERS.items()
    for member in members
)

SCHEMA_17 = "5d-representation-schema-17"

#: The one vocabulary schema 17 admitted, wholly new, so its ``_MEMBERS`` row
#: already names all of it.
_SCHEMA_17_VOCABULARY_MEMBERS: dict[str, tuple[str, ...]] = {
    "ReferenceSituation": tuple(s.value for s in ReferenceSituation),
}

_SCHEMA_17_MEMBER_INDEX: frozenset[tuple[str, str]] = frozenset(
    (vocabulary, member)
    for vocabulary, members in _SCHEMA_17_VOCABULARY_MEMBERS.items()
    for member in members
)

SCHEMA_18 = "5d-representation-schema-18"

#: The two families schema 18 admitted, CRD Issue 2b G1.
_SCHEMA_18_FAMILIES: tuple[FactFamily, ...] = (
    FactFamily.WEAPON_CATEGORY,
    FactFamily.WEAPON_MASTERY,
)

#: The two vocabularies minted with them, each wholly new, so the ``_MEMBERS``
#: rows already name all of each, as schema 15's does.
_SCHEMA_18_VOCABULARY_MEMBERS: dict[str, tuple[str, ...]] = {
    "WeaponCategory": tuple(sorted(c.value for c in WeaponCategory)),
    "WeaponMastery": tuple(sorted(m.value for m in WeaponMastery)),
}

_SCHEMA_18_MEMBER_INDEX: frozenset[tuple[str, str]] = frozenset(
    (vocabulary, member)
    for vocabulary, members in _SCHEMA_18_VOCABULARY_MEMBERS.items()
    for member in members
)

SCHEMA_19 = "5d-representation-schema-19"

#: The families schema 19 admitted, CRD Issue 15c.
_SCHEMA_19_FAMILIES: tuple[FactFamily, ...] = tuple(
    cast(FactFamily, cls.FAMILY) for cls in _SCHEMA_19_FACT_CLASSES
)

#: The vocabularies minted with them, each wholly new.
_SCHEMA_19_VOCABULARIES: tuple[type[StrEnum], ...] = (
    TurnWhich,
    TurnOwner,
    EntrySection,
    EntrySubject,
    CreatureAttackRange,
    AttackAdvantageWhen,
    SizeInput,
    FormulaInput,
    FormulaSubject,
    FormulaTerm,
    RiderSubject,
    DamageMode,
    ForcedDirection,
    LinkEnd,
    TargetTag,
    SaveSuccess,
    ReuseLimitKind,
    AreaShape,
    TargetExclusion,
    AreaOriginAnchor,
    SourceEnvironment,
    TargetsStatedBy,
    MultiattackCondition,
    CountFormula,
    UsageKind,
    CreatureForm,
    ObserverKind,
    ObserverPurpose,
    ContributorStated,
    ContributorPurpose,
    SaveOverrideChooser,
    SaveOverrideOutcome,
    SaveOverrideTrigger,
    SaveOverrideUsage,
    SaveDamageScope,
    SaveDamageResult,
    SurfaceKind,
    TerrainKind,
    ZeroHitPointTrigger,
    DcAddend,
    ClausePart,
    ClauseBranch,
    EndingEventKind,
    PredicateWhile,
    PredicateRefersTo,
    RepeatSaveAt,
    SaveEndsOn,
    ImmunityScope,
    NamedEffect,
    SpanEnd,
    TimedSpeedChange,
    NextRollActor,
    PenaltyTarget,
    ReturningWeaponKind,
    RescueCost,
    RescueEnds,
    SourceMovementLimit,
    TriggerOn,
    ClauseZeroHitPointResult,
    ClauseZeroHitPointCause,
    AreaCenter,
    AuraTargets,
    TargetingExclusion,
    EffectLastsScope,
    EscapePurpose,
    AppendageUse,
    Appendage,
    RelationKind,
    RelationQualifier,
    ChoiceAnchor,
    Chooser,
    ChoiceSource,
    ChoiceTime,
    ConditionalDefenseKind,
    DefenseAttack,
    ParameterizedHitPointsBasis,
    GrantContext,
    ArmorCategory,
    ToolCategory,
    ToolVariant,
    ToolActivity,
    FeatCategory,
    RequiredFeature,
    FeatQualifier,
    RestKind,
    SwapScope,
    RangeClass,
    Difficulty,
    NaturalOutcome,
    CriticalDamageScope,
    ModifierApplication,
    ZeroHitPointSubject,
    ZeroHitPointResult,
    GamemasterException,
    ExceptionScope,
    ZeroHitPointRuleTrigger,
    LifecycleEvent,
    DeathThreshold,
    StabilizeAction,
    StabilizeOutcome,
    RecoveryUnless,
    KnockoutTrigger,
    UnmetEffect,
    LightTrigger,
    LightFirstAttack,
    LightRequirement,
    LightTiming,
    ModifierDamage,
    UseFrequency,
    RangeOutcome,
    ReachScope,
    ThrownAbility,
    HandsWhen,
    AmmunitionRequirement,
    FreeHandWhen,
    RecoveryAfter,
    RecoveryRemainder,
    AmmunitionKind,
    TwoHandedException,
    MasteryTrigger,
    MasteryAppliesTo,
    MasteryAgainst,
    MasteryCost,
    MasteryDamage,
    MasteryDamageType,
    MasteryIncrease,
    AttackSection,
    DamageNotation,
    MultiattackAction,
    MultiattackComposition,
    UsageRuleKind,
    LegendaryTiming,
    LegendaryRegain,
    TrainingCondition,
    UntrainedShield,
)
_SCHEMA_19_VOCABULARY_MEMBERS: dict[str, tuple[str, ...]] = {
    vocabulary.__name__: tuple(sorted(m.value for m in vocabulary))
    for vocabulary in _SCHEMA_19_VOCABULARIES
}

_SCHEMA_19_MEMBER_INDEX: frozenset[tuple[str, str]] = frozenset(
    (vocabulary, member)
    for vocabulary, members in _SCHEMA_19_VOCABULARY_MEMBERS.items()
    for member in members
)

SCHEMA_20 = "5d-representation-schema-20"

#: The family schema 20 admitted, CRD Issue 15c C7.
_SCHEMA_20_FAMILIES: tuple[FactFamily, ...] = tuple(
    cast(FactFamily, cls.FAMILY) for cls in _SCHEMA_20_FACT_CLASSES
)

SCHEMA_21 = "5d-representation-schema-21"

#: The families schema 21 admitted, CRD Issue 15c C8.
_SCHEMA_21_FAMILIES: tuple[FactFamily, ...] = tuple(
    cast(FactFamily, cls.FAMILY) for cls in _SCHEMA_21_FACT_CLASSES
)

#: The vocabulary minted with them, wholly new.
_SCHEMA_21_VOCABULARY_MEMBERS: dict[str, tuple[str, ...]] = {
    CreatureTypeKind.__name__: tuple(sorted(m.value for m in CreatureTypeKind))
}

_SCHEMA_21_MEMBER_INDEX: frozenset[tuple[str, str]] = frozenset(
    (vocabulary, member)
    for vocabulary, members in _SCHEMA_21_VOCABULARY_MEMBERS.items()
    for member in members
)

SCHEMA_22 = "5d-representation-schema-22"
SCHEMA_23 = "5d-representation-schema-23"

#: The family schema 22 admitted, CRD Issue 15b C9.
_SCHEMA_22_FAMILIES: tuple[FactFamily, ...] = tuple(
    cast(FactFamily, cls.FAMILY) for cls in _SCHEMA_22_FACT_CLASSES
)

SCHEMA_24 = "5d-representation-schema-24"

#: The families schema 24 admitted, CRD Issue 15d C11.
_SCHEMA_24_FAMILIES: tuple[FactFamily, ...] = tuple(
    cast(FactFamily, cls.FAMILY) for cls in _SCHEMA_24_FACT_CLASSES
)

#: The vocabulary minted with them, wholly new.
_SCHEMA_24_VOCABULARY_MEMBERS: dict[str, tuple[str, ...]] = {
    CreatedCreatureTurn.__name__: tuple(sorted(m.value for m in CreatedCreatureTurn))
}

_SCHEMA_24_MEMBER_INDEX: frozenset[tuple[str, str]] = frozenset(
    (vocabulary, member)
    for vocabulary, members in _SCHEMA_24_VOCABULARY_MEMBERS.items()
    for member in members
)

SCHEMA_25 = "5d-representation-schema-25"

#: The families schema 25 admitted, CRD Issue 15d C13.
_SCHEMA_25_FAMILIES: tuple[FactFamily, ...] = tuple(
    cast(FactFamily, cls.FAMILY) for cls in _SCHEMA_25_FACT_CLASSES
)

#: The vocabularies minted with them, each wholly new.
_SCHEMA_25_VOCABULARY_MEMBERS: dict[str, tuple[str, ...]] = {
    cls.__name__: tuple(sorted(m.value for m in cls))
    for cls in (ClassHitPointsWhen, HitPointGainRoll, HitPointIncreasePer)
}

_SCHEMA_25_MEMBER_INDEX: frozenset[tuple[str, str]] = frozenset(
    (vocabulary, member)
    for vocabulary, members in _SCHEMA_25_VOCABULARY_MEMBERS.items()
    for member in members
)

SCHEMA_26 = "5d-representation-schema-26"

#: The family schema 26 admitted, CRD Issue 15d C14. No vocabulary with it.
_SCHEMA_26_FAMILIES: tuple[FactFamily, ...] = tuple(
    cast(FactFamily, cls.FAMILY) for cls in _SCHEMA_26_FACT_CLASSES
)

SCHEMA_27 = "5d-representation-schema-27"

#: The two families schema 27 admitted, CRD Issue 15d C15. No vocabulary.
_SCHEMA_27_FAMILIES: tuple[FactFamily, ...] = tuple(
    cast(FactFamily, cls.FAMILY) for cls in _SCHEMA_27_FACT_CLASSES
)

SCHEMA_28 = "5d-representation-schema-28"

#: The family schema 28 admitted, CRD Issue 15d C16. No vocabulary.
_SCHEMA_28_FAMILIES: tuple[FactFamily, ...] = tuple(
    cast(FactFamily, cls.FAMILY) for cls in _SCHEMA_28_FACT_CLASSES
)

SCHEMA_29 = "5d-representation-schema-29"

#: The six families schema 29 admitted, CRD Issue 15d C17.
_SCHEMA_29_FAMILIES: tuple[FactFamily, ...] = tuple(
    cast(FactFamily, cls.FAMILY) for cls in _SCHEMA_29_FACT_CLASSES
)

#: The vocabulary minted with them, wholly new.
_SCHEMA_29_VOCABULARY_MEMBERS: dict[str, tuple[str, ...]] = {
    EffectExtensionMeans.__name__: tuple(sorted(m.value for m in EffectExtensionMeans))
}

_SCHEMA_29_MEMBER_INDEX: frozenset[tuple[str, str]] = frozenset(
    (vocabulary, member)
    for vocabulary, members in _SCHEMA_29_VOCABULARY_MEMBERS.items()
    for member in members
)

SCHEMA_30 = "5d-representation-schema-30"

#: The one family schema 30 admitted, CRD Issue 15d C18. No vocabulary.
_SCHEMA_30_FAMILIES: tuple[FactFamily, ...] = tuple(
    cast(FactFamily, cls.FAMILY) for cls in _SCHEMA_30_FACT_CLASSES
)

SCHEMA_31 = "5d-representation-schema-31"

#: The eleven families schema 31 admitted, CRD Issue 15d C19.
_SCHEMA_31_FAMILIES: tuple[FactFamily, ...] = tuple(
    cast(FactFamily, cls.FAMILY) for cls in _SCHEMA_31_FACT_CLASSES
)

#: The six vocabularies minted with them, wholly new.
_SCHEMA_31_VOCABULARY_MEMBERS: dict[str, tuple[str, ...]] = {
    cls.__name__: tuple(sorted(m.value for m in cls))
    for cls in (
        AttackMadeWith,
        EffectProhibition,
        RestInterruptionEvent,
        RestActivityLevel,
        RestAlternativeActivity,
        InspirationRecipient,
    )
}

_SCHEMA_31_MEMBER_INDEX: frozenset[tuple[str, str]] = frozenset(
    (vocabulary, member)
    for vocabulary, members in _SCHEMA_31_VOCABULARY_MEMBERS.items()
    for member in members
)

SCHEMA_32 = "5d-representation-schema-32"

#: The five families schema 32 admitted, CRD Issue 15d C20.
_SCHEMA_32_FAMILIES: tuple[FactFamily, ...] = tuple(
    cast(FactFamily, cls.FAMILY) for cls in _SCHEMA_32_FACT_CLASSES
)

#: The two vocabularies minted with them, wholly new.
_SCHEMA_32_VOCABULARY_MEMBERS: dict[str, tuple[str, ...]] = {
    cls.__name__: tuple(sorted(m.value for m in cls))
    for cls in (UseRestorationEvent, HitPointCeiling)
}

_SCHEMA_32_MEMBER_INDEX: frozenset[tuple[str, str]] = frozenset(
    (vocabulary, member)
    for vocabulary, members in _SCHEMA_32_VOCABULARY_MEMBERS.items()
    for member in members
)

SCHEMA_33 = "5d-representation-schema-33"

#: The one family schema 33 admitted, CRD Issue 15d C21. No vocabulary.
_SCHEMA_33_FAMILIES: tuple[FactFamily, ...] = tuple(
    cast(FactFamily, cls.FAMILY) for cls in _SCHEMA_33_FACT_CLASSES
)

SCHEMA_34 = "5d-representation-schema-34"

#: The four families schema 34 admitted, CRD Issue 15d C22.
_SCHEMA_34_FAMILIES: tuple[FactFamily, ...] = tuple(
    cast(FactFamily, cls.FAMILY) for cls in _SCHEMA_34_FACT_CLASSES
)

#: The two vocabularies minted with them, wholly new.
_SCHEMA_34_VOCABULARY_MEMBERS: dict[str, tuple[str, ...]] = {
    cls.__name__: tuple(sorted(m.value for m in cls))
    for cls in (GrantAuthority, Illumination)
}

_SCHEMA_34_MEMBER_INDEX: frozenset[tuple[str, str]] = frozenset(
    (vocabulary, member)
    for vocabulary, members in _SCHEMA_34_VOCABULARY_MEMBERS.items()
    for member in members
)

SCHEMA_35 = "5d-representation-schema-35"

#: The six families schema 35 admitted, CRD Issue 15d C23.
_SCHEMA_35_FAMILIES: tuple[FactFamily, ...] = tuple(
    cast(FactFamily, cls.FAMILY) for cls in _SCHEMA_35_FACT_CLASSES
)

#: One member added to a vocabulary schema 6 already had. The rendering
#: (:data:`_SCHEMA_6_VOCABULARY_ALL`) already names the live vocabulary.
_SCHEMA_35_VOCABULARY_MEMBERS: dict[str, tuple[str, ...]] = {
    "ExpendableResource": (ExpendableResource.HEROIC_INSPIRATION.value,),
}

_SCHEMA_35_MEMBER_INDEX: frozenset[tuple[str, str]] = frozenset(
    (vocabulary, member)
    for vocabulary, members in _SCHEMA_35_VOCABULARY_MEMBERS.items()
    for member in members
)

SCHEMA_36 = "5d-representation-schema-36"

#: The eight families schema 36 admitted, CRD Issue 15d C24.
_SCHEMA_36_FAMILIES: tuple[FactFamily, ...] = tuple(
    cast(FactFamily, cls.FAMILY) for cls in _SCHEMA_36_FACT_CLASSES
)

SCHEMA_37 = "5d-representation-schema-37"

#: The seven families schema 37 admitted, CRD Issue 15d C25.
_SCHEMA_37_FAMILIES: tuple[FactFamily, ...] = tuple(
    cast(FactFamily, cls.FAMILY) for cls in _SCHEMA_37_FACT_CLASSES
)

SCHEMA_38 = "5d-representation-schema-38"

#: The eight families schema 38 admitted, CRD Issue 15d C26.
_SCHEMA_38_FAMILIES: tuple[FactFamily, ...] = tuple(
    cast(FactFamily, cls.FAMILY) for cls in _SCHEMA_38_FACT_CLASSES
)

SCHEMA_39 = "5d-representation-schema-39"

#: The three families schema 39 admitted, CRD Issue 15d C27.
_SCHEMA_39_FAMILIES: tuple[FactFamily, ...] = tuple(
    cast(FactFamily, cls.FAMILY) for cls in _SCHEMA_39_FACT_CLASSES
)

#: The seven families schema 11 admitted, for batch ``speed-1``. One per
#: distinct rule the Rules Glossary Speed entry and Playing the Game > Combat >
#: Movement and Position print between them, named by member for the same
#: reason schema 4's, 6's, 8's, 9's and 10's are.
_SCHEMA_11_FAMILIES: tuple[FactFamily, ...] = (
    FactFamily.SPEED_DEFINITION,
    FactFamily.MOVEMENT_DEPLETION,
    FactFamily.SPEED_SELECTION,
    FactFamily.SPEED_SWITCH_LIMIT,
    FactFamily.SPEED_CHANGE_PROPAGATION,
    FactFamily.SPECIAL_SPEED,
    FactFamily.MOVEMENT_COMPOSITION,
)

#: Schema 11 introduces eleven vocabularies whole **and adds one member to a
#: vocabulary schema 3 already had**, the second succession to do that after
#: schema 10.
#:
#: ``MovementMode`` therefore sits in the first group, the one no field-keyed
#: registry can catch: :attr:`MovementPermissionFact.mode`,
#: :attr:`CreatureSpeedFact.mode` and :attr:`SpeedModificationFact.mode` are all
#: schema-3 fields, and only the *value* ``jump`` is new. A schema-10 artifact
#: stating ``MovementPermissionFact(mode=JUMP)`` carries a member schema 10
#: never admitted, in a field schema 3 had, and is refused on the member alone.
#:
#: Its six earlier members get no row, here or anywhere: schema 3 predates the
#: introduction manifest, and inventing rows for it would claim a legality
#: contract that never existed. The whole live vocabulary is still what the
#: payload renders — see :data:`_SCHEMA_11_VOCABULARY_ALL`.
_SCHEMA_11_VOCABULARY_MEMBERS: dict[str, tuple[str, ...]] = {
    # Added to a vocabulary schema 3 already had.
    "MovementMode": (MovementMode.JUMP.value,),
    # Vocabularies schema 11 introduced whole.
    "MovementWindow": tuple(m.value for m in MovementWindow),
    "MovementDepletionTerminator": tuple(m.value for m in MovementDepletionTerminator),
    "MovementDepletionResolution": tuple(m.value for m in MovementDepletionResolution),
    "SpeedSelection": tuple(m.value for m in SpeedSelection),
    "SpeedSwitchAccounting": tuple(m.value for m in SpeedSwitchAccounting),
    "SpeedSwitchOutcome": tuple(m.value for m in SpeedSwitchOutcome),
    "SpeedPropagationScope": tuple(m.value for m in SpeedPropagationScope),
    "SpeedPropagationMagnitude": tuple(m.value for m in SpeedPropagationMagnitude),
    "SpeedPropagationDuration": tuple(m.value for m in SpeedPropagationDuration),
    "SpecialSpeedListing": tuple(m.value for m in SpecialSpeedListing),
    "MovementComposition": tuple(m.value for m in MovementComposition),
}

#: ``MovementMode`` is written out for the reason schema 4's, 6's and 10's mixed
#: tables are: its ``_MEMBERS`` row names one member and its rendering must name
#: all seven.
_SCHEMA_11_VOCABULARY_ALL: dict[str, tuple[str, ...]] = {
    "MovementMode": tuple(m.value for m in MovementMode),
    **{
        name: members
        for name, members in _SCHEMA_11_VOCABULARY_MEMBERS.items()
        if name != "MovementMode"
    },
}

_SCHEMA_11_MEMBER_INDEX: frozenset[tuple[str, str]] = frozenset(
    (vocabulary, member)
    for vocabulary, members in _SCHEMA_11_VOCABULARY_MEMBERS.items()
    for member in members
)


#: Every family-bearing succession, newest last. A family added later must join
#: this table rather than the one comparison schema 4 was checked by, which
#: could only ever ask about schema 4.
_FAMILY_INTRODUCTIONS: tuple[tuple[tuple[FactFamily, ...], str], ...] = (
    (_SCHEMA_4_FAMILIES, SCHEMA_4),
    (_SCHEMA_6_FAMILIES, SCHEMA_6),
    (_SCHEMA_8_FAMILIES, SCHEMA_8),
    (_SCHEMA_9_FAMILIES, SCHEMA_9),
    (_SCHEMA_10_FAMILIES, SCHEMA_10),
    (_SCHEMA_11_FAMILIES, SCHEMA_11),
    (_SCHEMA_13_FAMILIES, SCHEMA_13),
    (_SCHEMA_14_FAMILIES, SCHEMA_14),
    (_SCHEMA_15_FAMILIES, SCHEMA_15),
    (_SCHEMA_18_FAMILIES, SCHEMA_18),
    (_SCHEMA_19_FAMILIES, SCHEMA_19),
    (_SCHEMA_20_FAMILIES, SCHEMA_20),
    (_SCHEMA_21_FAMILIES, SCHEMA_21),
    (_SCHEMA_22_FAMILIES, SCHEMA_22),
    (_SCHEMA_24_FAMILIES, SCHEMA_24),
    (_SCHEMA_25_FAMILIES, SCHEMA_25),
    (_SCHEMA_26_FAMILIES, SCHEMA_26),
    (_SCHEMA_27_FAMILIES, SCHEMA_27),
    (_SCHEMA_28_FAMILIES, SCHEMA_28),
    (_SCHEMA_29_FAMILIES, SCHEMA_29),
    (_SCHEMA_30_FAMILIES, SCHEMA_30),
    (_SCHEMA_31_FAMILIES, SCHEMA_31),
    (_SCHEMA_32_FAMILIES, SCHEMA_32),
    (_SCHEMA_33_FAMILIES, SCHEMA_33),
    (_SCHEMA_34_FAMILIES, SCHEMA_34),
    (_SCHEMA_35_FAMILIES, SCHEMA_35),
    (_SCHEMA_36_FAMILIES, SCHEMA_36),
    (_SCHEMA_37_FAMILIES, SCHEMA_37),
    (_SCHEMA_38_FAMILIES, SCHEMA_38),
    (_SCHEMA_39_FAMILIES, SCHEMA_39),
)

#: Fields a later schema made **required** on a family an earlier schema already
#: had, by owning dataclass name then field name.
#:
#: Deliberately a second registry rather than a flag on
#: :class:`_PostSchema3Field`. That one says *this key may be absent, and its
#: absence reads as the declared default*; this one says *this key must be
#: present, and no earlier contract could have carried it*. One table answering
#: both questions would have to make a required field wire-optional to be
#: registered at all — which is exactly the free default
#: :attr:`AbilityCheckFact.context` must not have, because an omitted context
#: and a stated one would then hash alike and re-create the collapse schema 5
#: exists to close.
#:
#: **Schema 6 adds no row here, and that is a decision rather than an
#: omission.** It made :attr:`AbilityCheckFact.ability` *optional*, which is the
#: opposite movement: nothing becomes newly required, and the key stays emitted
#: unconditionally because it is a schema-1 field. That belongs in
#: :data:`_OPTIONAL_SINCE` instead.
_REQUIRED_SINCE: dict[str, dict[str, str]] = {
    "AbilityCheckFact": {"context": SCHEMA_5},
}

#: A field a later schema made **optional** on a family an earlier schema
#: already had: the key is present under every contract, and it is the *null*
#: that is new meaning.
#:
#: The third legality question, and neither of the other two registries can
#: answer it. :data:`_POST_SCHEMA_3_FIELDS` gates a key that *carries* meaning
#: an earlier contract had no name for, and reads absence as the declared
#: default; here absence is the meaning, and the key is never omitted at all.
#: :data:`_REQUIRED_SINCE` gates a key made newly *required*, which is this
#: movement's mirror image and fires on the wrong side of it.
#:
#: Without a row here, ``{"ability": null}`` under a schema-5 declaration is a
#: statement schema 5 cannot make — a check that fixes no ability, beside a
#: stated DC — read as authority a schema-5 reviewer signed off on. The
#: canonical payload is *complete* in that case rather than short, so nothing
#: downstream of the key set has any reason to look twice, which is exactly why
#: the legality contract has to say it.
#:
#: **Historical payloads are unchanged.** A row here refuses a value, never a
#: shape: every accepted ability check states an ability, so every accepted
#: payload and every accepted ``fact_key`` is byte-identical either way.
_OPTIONAL_SINCE: dict[str, dict[str, str]] = {
    "AbilityCheckFact": {"ability": SCHEMA_6},
    # Schema 12, and the same movement for the same reason. Every binding
    # accepted under schemas 1-11 states an irreducibility code, so every
    # accepted payload is byte-identical either way; what a row here refuses is
    # the *null* — a schema-11 declaration carrying a binding that states no
    # irreducibility reason, which under schema 11 is a binding with the
    # mandatory reason missing rather than one retained for a different reason.
    "ProseBindingDraft": {"irreducibility_reason_code": SCHEMA_12},
}

#: The name each :data:`_OPTIONAL_SINCE` owner goes by **on the wire**. Stated
#: rather than derived from the class name for the reason
#: :func:`introduction_manifest` gives: no payload carries a type tag, so the
#: manifest may not either.
#:
#: A fact owner is named by its family discriminator. A draft collection has no
#: discriminator, so it is named by the serialized path a reader finds it at —
#: the same identification :data:`_DRAFT_VOCABULARIES` uses, and for the same
#: reason.
_OPTIONAL_SINCE_WIRE_NAMES: dict[str, str] = {
    "AbilityCheckFact": FactFamily.ABILITY_CHECK.value,
    "ProseBindingDraft": "prose_bindings[]",
}

_VERSION_STATES: dict[str, frozenset[str]] = {
    "5d-representation-schema-1": frozenset(),
    "5d-representation-schema-2": frozenset(),
    "5d-representation-schema-3": frozenset(),
    "5d-representation-schema-4": frozenset({"5d-representation-schema-4"}),
    # A later contract states every earlier introduction as well as its own.
    # Written out rather than accumulated, for the same reason
    # ``_MERGED_COMPONENT_FIELDS`` writes its rows out: a succession must not
    # silently inherit a row nobody reviewed.
    SCHEMA_5: frozenset({"5d-representation-schema-4", SCHEMA_5}),
    SCHEMA_6: frozenset({"5d-representation-schema-4", SCHEMA_5, SCHEMA_6}),
    SCHEMA_7: frozenset({"5d-representation-schema-4", SCHEMA_5, SCHEMA_6, SCHEMA_7}),
    SCHEMA_8: frozenset(
        {"5d-representation-schema-4", SCHEMA_5, SCHEMA_6, SCHEMA_7, SCHEMA_8}
    ),
    SCHEMA_9: frozenset(
        {
            "5d-representation-schema-4",
            SCHEMA_5,
            SCHEMA_6,
            SCHEMA_7,
            SCHEMA_8,
            SCHEMA_9,
        }
    ),
    SCHEMA_10: frozenset(
        {
            "5d-representation-schema-4",
            SCHEMA_5,
            SCHEMA_6,
            SCHEMA_7,
            SCHEMA_8,
            SCHEMA_9,
            SCHEMA_10,
        }
    ),
    SCHEMA_11: frozenset(
        {
            "5d-representation-schema-4",
            SCHEMA_5,
            SCHEMA_6,
            SCHEMA_7,
            SCHEMA_8,
            SCHEMA_9,
            SCHEMA_10,
            SCHEMA_11,
        }
    ),
    SCHEMA_12: frozenset(
        {
            "5d-representation-schema-4",
            SCHEMA_5,
            SCHEMA_6,
            SCHEMA_7,
            SCHEMA_8,
            SCHEMA_9,
            SCHEMA_10,
            SCHEMA_11,
            SCHEMA_12,
        }
    ),
    SCHEMA_13: frozenset(
        {
            "5d-representation-schema-4",
            SCHEMA_5,
            SCHEMA_6,
            SCHEMA_7,
            SCHEMA_8,
            SCHEMA_9,
            SCHEMA_10,
            SCHEMA_11,
            SCHEMA_12,
            SCHEMA_13,
        }
    ),
    SCHEMA_14: frozenset(
        {
            "5d-representation-schema-4",
            SCHEMA_5,
            SCHEMA_6,
            SCHEMA_7,
            SCHEMA_8,
            SCHEMA_9,
            SCHEMA_10,
            SCHEMA_11,
            SCHEMA_12,
            SCHEMA_13,
            SCHEMA_14,
        }
    ),
    SCHEMA_15: frozenset(
        {
            "5d-representation-schema-4",
            SCHEMA_5,
            SCHEMA_6,
            SCHEMA_7,
            SCHEMA_8,
            SCHEMA_9,
            SCHEMA_10,
            SCHEMA_11,
            SCHEMA_12,
            SCHEMA_13,
            SCHEMA_14,
            SCHEMA_15,
        }
    ),
    SCHEMA_16: frozenset(
        {
            "5d-representation-schema-4",
            SCHEMA_5,
            SCHEMA_6,
            SCHEMA_7,
            SCHEMA_8,
            SCHEMA_9,
            SCHEMA_10,
            SCHEMA_11,
            SCHEMA_12,
            SCHEMA_13,
            SCHEMA_14,
            SCHEMA_15,
            SCHEMA_16,
        }
    ),
    SCHEMA_17: frozenset(
        {
            "5d-representation-schema-4",
            SCHEMA_5,
            SCHEMA_6,
            SCHEMA_7,
            SCHEMA_8,
            SCHEMA_9,
            SCHEMA_10,
            SCHEMA_11,
            SCHEMA_12,
            SCHEMA_13,
            SCHEMA_14,
            SCHEMA_15,
            SCHEMA_16,
            SCHEMA_17,
        }
    ),
    SCHEMA_18: frozenset(
        {
            "5d-representation-schema-4",
            SCHEMA_5,
            SCHEMA_6,
            SCHEMA_7,
            SCHEMA_8,
            SCHEMA_9,
            SCHEMA_10,
            SCHEMA_11,
            SCHEMA_12,
            SCHEMA_13,
            SCHEMA_14,
            SCHEMA_15,
            SCHEMA_16,
            SCHEMA_17,
            SCHEMA_18,
        }
    ),
    SCHEMA_19: frozenset(
        {
            "5d-representation-schema-4",
            SCHEMA_5,
            SCHEMA_6,
            SCHEMA_7,
            SCHEMA_8,
            SCHEMA_9,
            SCHEMA_10,
            SCHEMA_11,
            SCHEMA_12,
            SCHEMA_13,
            SCHEMA_14,
            SCHEMA_15,
            SCHEMA_16,
            SCHEMA_17,
            SCHEMA_18,
            SCHEMA_19,
        }
    ),
    SCHEMA_20: frozenset(
        {
            "5d-representation-schema-4",
            SCHEMA_5,
            SCHEMA_6,
            SCHEMA_7,
            SCHEMA_8,
            SCHEMA_9,
            SCHEMA_10,
            SCHEMA_11,
            SCHEMA_12,
            SCHEMA_13,
            SCHEMA_14,
            SCHEMA_15,
            SCHEMA_16,
            SCHEMA_17,
            SCHEMA_18,
            SCHEMA_19,
            SCHEMA_20,
        }
    ),
    SCHEMA_21: frozenset(
        {
            "5d-representation-schema-4",
            SCHEMA_5,
            SCHEMA_6,
            SCHEMA_7,
            SCHEMA_8,
            SCHEMA_9,
            SCHEMA_10,
            SCHEMA_11,
            SCHEMA_12,
            SCHEMA_13,
            SCHEMA_14,
            SCHEMA_15,
            SCHEMA_16,
            SCHEMA_17,
            SCHEMA_18,
            SCHEMA_19,
            SCHEMA_20,
            SCHEMA_21,
        }
    ),
    SCHEMA_22: frozenset(
        {
            "5d-representation-schema-4",
            SCHEMA_5,
            SCHEMA_6,
            SCHEMA_7,
            SCHEMA_8,
            SCHEMA_9,
            SCHEMA_10,
            SCHEMA_11,
            SCHEMA_12,
            SCHEMA_13,
            SCHEMA_14,
            SCHEMA_15,
            SCHEMA_16,
            SCHEMA_17,
            SCHEMA_18,
            SCHEMA_19,
            SCHEMA_20,
            SCHEMA_21,
            SCHEMA_22,
        }
    ),
    SCHEMA_23: frozenset(
        {
            "5d-representation-schema-4",
            SCHEMA_5,
            SCHEMA_6,
            SCHEMA_7,
            SCHEMA_8,
            SCHEMA_9,
            SCHEMA_10,
            SCHEMA_11,
            SCHEMA_12,
            SCHEMA_13,
            SCHEMA_14,
            SCHEMA_15,
            SCHEMA_16,
            SCHEMA_17,
            SCHEMA_18,
            SCHEMA_19,
            SCHEMA_20,
            SCHEMA_21,
            SCHEMA_22,
            SCHEMA_23,
        }
    ),
    SCHEMA_24: frozenset(
        {
            "5d-representation-schema-4",
            SCHEMA_5,
            SCHEMA_6,
            SCHEMA_7,
            SCHEMA_8,
            SCHEMA_9,
            SCHEMA_10,
            SCHEMA_11,
            SCHEMA_12,
            SCHEMA_13,
            SCHEMA_14,
            SCHEMA_15,
            SCHEMA_16,
            SCHEMA_17,
            SCHEMA_18,
            SCHEMA_19,
            SCHEMA_20,
            SCHEMA_21,
            SCHEMA_22,
            SCHEMA_23,
            SCHEMA_24,
        }
    ),
    SCHEMA_25: frozenset(
        {
            "5d-representation-schema-4",
            SCHEMA_5,
            SCHEMA_6,
            SCHEMA_7,
            SCHEMA_8,
            SCHEMA_9,
            SCHEMA_10,
            SCHEMA_11,
            SCHEMA_12,
            SCHEMA_13,
            SCHEMA_14,
            SCHEMA_15,
            SCHEMA_16,
            SCHEMA_17,
            SCHEMA_18,
            SCHEMA_19,
            SCHEMA_20,
            SCHEMA_21,
            SCHEMA_22,
            SCHEMA_23,
            SCHEMA_24,
            SCHEMA_25,
        }
    ),
    SCHEMA_26: frozenset(
        {
            "5d-representation-schema-4",
            SCHEMA_5,
            SCHEMA_6,
            SCHEMA_7,
            SCHEMA_8,
            SCHEMA_9,
            SCHEMA_10,
            SCHEMA_11,
            SCHEMA_12,
            SCHEMA_13,
            SCHEMA_14,
            SCHEMA_15,
            SCHEMA_16,
            SCHEMA_17,
            SCHEMA_18,
            SCHEMA_19,
            SCHEMA_20,
            SCHEMA_21,
            SCHEMA_22,
            SCHEMA_23,
            SCHEMA_24,
            SCHEMA_25,
            SCHEMA_26,
        }
    ),
    SCHEMA_27: frozenset(
        {
            "5d-representation-schema-4",
            SCHEMA_5,
            SCHEMA_6,
            SCHEMA_7,
            SCHEMA_8,
            SCHEMA_9,
            SCHEMA_10,
            SCHEMA_11,
            SCHEMA_12,
            SCHEMA_13,
            SCHEMA_14,
            SCHEMA_15,
            SCHEMA_16,
            SCHEMA_17,
            SCHEMA_18,
            SCHEMA_19,
            SCHEMA_20,
            SCHEMA_21,
            SCHEMA_22,
            SCHEMA_23,
            SCHEMA_24,
            SCHEMA_25,
            SCHEMA_26,
            SCHEMA_27,
        }
    ),
    SCHEMA_28: frozenset(
        {
            "5d-representation-schema-4",
            SCHEMA_5,
            SCHEMA_6,
            SCHEMA_7,
            SCHEMA_8,
            SCHEMA_9,
            SCHEMA_10,
            SCHEMA_11,
            SCHEMA_12,
            SCHEMA_13,
            SCHEMA_14,
            SCHEMA_15,
            SCHEMA_16,
            SCHEMA_17,
            SCHEMA_18,
            SCHEMA_19,
            SCHEMA_20,
            SCHEMA_21,
            SCHEMA_22,
            SCHEMA_23,
            SCHEMA_24,
            SCHEMA_25,
            SCHEMA_26,
            SCHEMA_27,
            SCHEMA_28,
        }
    ),
    SCHEMA_29: frozenset(
        {
            "5d-representation-schema-4",
            SCHEMA_5,
            SCHEMA_6,
            SCHEMA_7,
            SCHEMA_8,
            SCHEMA_9,
            SCHEMA_10,
            SCHEMA_11,
            SCHEMA_12,
            SCHEMA_13,
            SCHEMA_14,
            SCHEMA_15,
            SCHEMA_16,
            SCHEMA_17,
            SCHEMA_18,
            SCHEMA_19,
            SCHEMA_20,
            SCHEMA_21,
            SCHEMA_22,
            SCHEMA_23,
            SCHEMA_24,
            SCHEMA_25,
            SCHEMA_26,
            SCHEMA_27,
            SCHEMA_28,
            SCHEMA_29,
        }
    ),
    SCHEMA_30: frozenset(
        {
            "5d-representation-schema-4",
            SCHEMA_5,
            SCHEMA_6,
            SCHEMA_7,
            SCHEMA_8,
            SCHEMA_9,
            SCHEMA_10,
            SCHEMA_11,
            SCHEMA_12,
            SCHEMA_13,
            SCHEMA_14,
            SCHEMA_15,
            SCHEMA_16,
            SCHEMA_17,
            SCHEMA_18,
            SCHEMA_19,
            SCHEMA_20,
            SCHEMA_21,
            SCHEMA_22,
            SCHEMA_23,
            SCHEMA_24,
            SCHEMA_25,
            SCHEMA_26,
            SCHEMA_27,
            SCHEMA_28,
            SCHEMA_29,
            SCHEMA_30,
        }
    ),
    SCHEMA_31: frozenset(
        {
            "5d-representation-schema-4",
            SCHEMA_5,
            SCHEMA_6,
            SCHEMA_7,
            SCHEMA_8,
            SCHEMA_9,
            SCHEMA_10,
            SCHEMA_11,
            SCHEMA_12,
            SCHEMA_13,
            SCHEMA_14,
            SCHEMA_15,
            SCHEMA_16,
            SCHEMA_17,
            SCHEMA_18,
            SCHEMA_19,
            SCHEMA_20,
            SCHEMA_21,
            SCHEMA_22,
            SCHEMA_23,
            SCHEMA_24,
            SCHEMA_25,
            SCHEMA_26,
            SCHEMA_27,
            SCHEMA_28,
            SCHEMA_29,
            SCHEMA_30,
            SCHEMA_31,
        }
    ),
    SCHEMA_32: frozenset(
        {
            "5d-representation-schema-4",
            SCHEMA_5,
            SCHEMA_6,
            SCHEMA_7,
            SCHEMA_8,
            SCHEMA_9,
            SCHEMA_10,
            SCHEMA_11,
            SCHEMA_12,
            SCHEMA_13,
            SCHEMA_14,
            SCHEMA_15,
            SCHEMA_16,
            SCHEMA_17,
            SCHEMA_18,
            SCHEMA_19,
            SCHEMA_20,
            SCHEMA_21,
            SCHEMA_22,
            SCHEMA_23,
            SCHEMA_24,
            SCHEMA_25,
            SCHEMA_26,
            SCHEMA_27,
            SCHEMA_28,
            SCHEMA_29,
            SCHEMA_30,
            SCHEMA_31,
            SCHEMA_32,
        }
    ),
    SCHEMA_33: frozenset(
        {
            "5d-representation-schema-4",
            SCHEMA_5,
            SCHEMA_6,
            SCHEMA_7,
            SCHEMA_8,
            SCHEMA_9,
            SCHEMA_10,
            SCHEMA_11,
            SCHEMA_12,
            SCHEMA_13,
            SCHEMA_14,
            SCHEMA_15,
            SCHEMA_16,
            SCHEMA_17,
            SCHEMA_18,
            SCHEMA_19,
            SCHEMA_20,
            SCHEMA_21,
            SCHEMA_22,
            SCHEMA_23,
            SCHEMA_24,
            SCHEMA_25,
            SCHEMA_26,
            SCHEMA_27,
            SCHEMA_28,
            SCHEMA_29,
            SCHEMA_30,
            SCHEMA_31,
            SCHEMA_32,
            SCHEMA_33,
        }
    ),
    SCHEMA_34: frozenset(
        {
            "5d-representation-schema-4",
            SCHEMA_5,
            SCHEMA_6,
            SCHEMA_7,
            SCHEMA_8,
            SCHEMA_9,
            SCHEMA_10,
            SCHEMA_11,
            SCHEMA_12,
            SCHEMA_13,
            SCHEMA_14,
            SCHEMA_15,
            SCHEMA_16,
            SCHEMA_17,
            SCHEMA_18,
            SCHEMA_19,
            SCHEMA_20,
            SCHEMA_21,
            SCHEMA_22,
            SCHEMA_23,
            SCHEMA_24,
            SCHEMA_25,
            SCHEMA_26,
            SCHEMA_27,
            SCHEMA_28,
            SCHEMA_29,
            SCHEMA_30,
            SCHEMA_31,
            SCHEMA_32,
            SCHEMA_33,
            SCHEMA_34,
        }
    ),
    SCHEMA_35: frozenset(
        {
            "5d-representation-schema-4",
            SCHEMA_5,
            SCHEMA_6,
            SCHEMA_7,
            SCHEMA_8,
            SCHEMA_9,
            SCHEMA_10,
            SCHEMA_11,
            SCHEMA_12,
            SCHEMA_13,
            SCHEMA_14,
            SCHEMA_15,
            SCHEMA_16,
            SCHEMA_17,
            SCHEMA_18,
            SCHEMA_19,
            SCHEMA_20,
            SCHEMA_21,
            SCHEMA_22,
            SCHEMA_23,
            SCHEMA_24,
            SCHEMA_25,
            SCHEMA_26,
            SCHEMA_27,
            SCHEMA_28,
            SCHEMA_29,
            SCHEMA_30,
            SCHEMA_31,
            SCHEMA_32,
            SCHEMA_33,
            SCHEMA_34,
            SCHEMA_35,
        }
    ),
    SCHEMA_36: frozenset(
        {
            "5d-representation-schema-4",
            SCHEMA_5,
            SCHEMA_6,
            SCHEMA_7,
            SCHEMA_8,
            SCHEMA_9,
            SCHEMA_10,
            SCHEMA_11,
            SCHEMA_12,
            SCHEMA_13,
            SCHEMA_14,
            SCHEMA_15,
            SCHEMA_16,
            SCHEMA_17,
            SCHEMA_18,
            SCHEMA_19,
            SCHEMA_20,
            SCHEMA_21,
            SCHEMA_22,
            SCHEMA_23,
            SCHEMA_24,
            SCHEMA_25,
            SCHEMA_26,
            SCHEMA_27,
            SCHEMA_28,
            SCHEMA_29,
            SCHEMA_30,
            SCHEMA_31,
            SCHEMA_32,
            SCHEMA_33,
            SCHEMA_34,
            SCHEMA_35,
            SCHEMA_36,
        }
    ),
    SCHEMA_37: frozenset(
        {
            "5d-representation-schema-4",
            SCHEMA_5,
            SCHEMA_6,
            SCHEMA_7,
            SCHEMA_8,
            SCHEMA_9,
            SCHEMA_10,
            SCHEMA_11,
            SCHEMA_12,
            SCHEMA_13,
            SCHEMA_14,
            SCHEMA_15,
            SCHEMA_16,
            SCHEMA_17,
            SCHEMA_18,
            SCHEMA_19,
            SCHEMA_20,
            SCHEMA_21,
            SCHEMA_22,
            SCHEMA_23,
            SCHEMA_24,
            SCHEMA_25,
            SCHEMA_26,
            SCHEMA_27,
            SCHEMA_28,
            SCHEMA_29,
            SCHEMA_30,
            SCHEMA_31,
            SCHEMA_32,
            SCHEMA_33,
            SCHEMA_34,
            SCHEMA_35,
            SCHEMA_36,
            SCHEMA_37,
        }
    ),
    SCHEMA_38: frozenset(
        {
            "5d-representation-schema-4",
            SCHEMA_5,
            SCHEMA_6,
            SCHEMA_7,
            SCHEMA_8,
            SCHEMA_9,
            SCHEMA_10,
            SCHEMA_11,
            SCHEMA_12,
            SCHEMA_13,
            SCHEMA_14,
            SCHEMA_15,
            SCHEMA_16,
            SCHEMA_17,
            SCHEMA_18,
            SCHEMA_19,
            SCHEMA_20,
            SCHEMA_21,
            SCHEMA_22,
            SCHEMA_23,
            SCHEMA_24,
            SCHEMA_25,
            SCHEMA_26,
            SCHEMA_27,
            SCHEMA_28,
            SCHEMA_29,
            SCHEMA_30,
            SCHEMA_31,
            SCHEMA_32,
            SCHEMA_33,
            SCHEMA_34,
            SCHEMA_35,
            SCHEMA_36,
            SCHEMA_37,
            SCHEMA_38,
        }
    ),
    SCHEMA_39: frozenset(
        {
            "5d-representation-schema-4",
            SCHEMA_5,
            SCHEMA_6,
            SCHEMA_7,
            SCHEMA_8,
            SCHEMA_9,
            SCHEMA_10,
            SCHEMA_11,
            SCHEMA_12,
            SCHEMA_13,
            SCHEMA_14,
            SCHEMA_15,
            SCHEMA_16,
            SCHEMA_17,
            SCHEMA_18,
            SCHEMA_19,
            SCHEMA_20,
            SCHEMA_21,
            SCHEMA_22,
            SCHEMA_23,
            SCHEMA_24,
            SCHEMA_25,
            SCHEMA_26,
            SCHEMA_27,
            SCHEMA_28,
            SCHEMA_29,
            SCHEMA_30,
            SCHEMA_31,
            SCHEMA_32,
            SCHEMA_33,
            SCHEMA_34,
            SCHEMA_35,
            SCHEMA_36,
            SCHEMA_37,
            SCHEMA_38,
            SCHEMA_39,
        }
    ),
}

_register_post_schema_3(
    # Schema 23 (#211 M2b3c, raw candidate C10). CreatureSpeedFact's hover
    # marker and its four conditions on when a speed applies, each omitted
    # when unset, so every accepted creature speed keeps its canonical payload
    # and fact key.
    *(
        _PostSchema3Field(
            owner="CreatureSpeedFact",
            key=key,
            introduced_in=SCHEMA_23,
            is_empty=is_empty,
        )
        for key, is_empty in (
            ("hover", _empty_false),
            ("form", _empty_none),
            ("variant", _empty_none),
            ("minimum_spell_level", _empty_none),
            ("gamemaster_choice", _empty_false),
        )
    )
)

_register_post_schema_3(
    # Schema 19. WeaponPropertyFact's ammunition, ammunition range and
    # two-handed exception, omitted when unset, so every accepted weapon
    # property keeps its canonical payload and fact key.
    *(
        _PostSchema3Field(
            owner="WeaponPropertyFact",
            key=key,
            introduced_in=SCHEMA_19,
            is_empty=lambda v: v is None,
        )
        for key in (
            "ammunition",
            "ammunition_range_normal_feet",
            "ammunition_range_long_feet",
            "unless",
        )
    )
)

_register_post_schema_3(
    # Schema 17. A destination component and one reviewed alternative's label
    # and conditions, each omitted when unset, so every reference accepted
    # under schemas 1-16 keeps the exact canonical payload -- and therefore the
    # exact provenance coordinate -- it was accepted with.
    *(
        _PostSchema3Field(
            owner="ReferenceDraft",
            key=key,
            introduced_in=SCHEMA_17,
            is_empty=is_empty,
        )
        for key, is_empty in (
            ("target_component_key", _empty_str),
            ("alternative_label", _empty_str),
            ("situation", _empty_none),
            ("class_record_key", _empty_str),
            ("minimum_class_level", _empty_zero),
        )
    ),
    # Schema 14. Omitted when empty, so every advantage accepted under schemas
    # 3-13 keeps the exact canonical payload -- and therefore the exact fact
    # key and provenance coordinate -- it was accepted with. Only the tool
    # advantage states a conjunction, and it is unaccepted.
    _PostSchema3Field(
        owner="AdvantageFact",
        key="requires_proficiencies",
        introduced_in=SCHEMA_14,
        is_empty=_empty_seq,
    ),
    # Schema 12, and the first *component* key any schema has added since 4's
    # ``recurs``. Omitted when unset, so every component and prose binding
    # accepted under schemas 1-11 keeps the exact canonical payload — and
    # therefore the exact component key and provenance coordinate — it was
    # accepted with, and ``verify_lift`` proves that element by element.
    _PostSchema3Field(
        owner="ComponentDraft",
        key="prose_retention_reason_code",
        introduced_in=SCHEMA_12,
        is_empty=_empty_none,
    ),
    _PostSchema3Field(
        owner="ProseBindingDraft",
        key="prose_retention_reason_code",
        introduced_in=SCHEMA_12,
        is_empty=_empty_none,
    ),
    # Schema 11. Omitted when unset, so ``Dash``'s two accepted movement
    # allowances and ``Ready``'s keep the exact canonical form they were
    # accepted with: the base allowance the speed-1 sites state is the only
    # instance that carries a window, and no accepted payload, fact key or
    # provenance coordinate moves.
    _PostSchema3Field(
        owner="MovementAllowanceFact",
        key="window",
        introduced_in=SCHEMA_11,
        is_empty=_empty_none,
    ),
    _PostSchema3Field(
        owner="RollSpec",
        key="skill",
        introduced_in="5d-representation-schema-4",
        is_empty=_empty_none,
    ),
    _PostSchema3Field(
        owner="AbilityCheckFact",
        key="skill",
        introduced_in="5d-representation-schema-4",
        is_empty=_empty_none,
    ),
    _PostSchema3Field(
        owner="AbilityCheckFact",
        key="alternatives",
        introduced_in="5d-representation-schema-4",
        is_empty=_empty_seq,
    ),
    _PostSchema3Field(
        owner="DamageFact",
        key="maximum_dice",
        introduced_in="5d-representation-schema-4",
        is_empty=_empty_none,
    ),
    # Schema 5. Omitted when unset, so every schema-3 and schema-4 damage fact
    # and applicability keeps the exact canonical form it already had.
    _PostSchema3Field(
        owner="DamageFact",
        key="per",
        introduced_in=SCHEMA_5,
        is_empty=_empty_none,
    ),
    _PostSchema3Field(
        owner="Applicability",
        key="band",
        introduced_in=SCHEMA_5,
        is_empty=_empty_none,
    ),
    # Schema 7. Omitted when unset, so every applicability accepted under
    # schemas 3 through 6 keeps the exact canonical form it was accepted with.
    _PostSchema3Field(
        owner="Applicability",
        key="casting_time",
        introduced_in=SCHEMA_7,
        is_empty=_empty_none,
    ),
    _PostSchema3Field(
        owner="ConditionLevelFact",
        key="cause_scoped",
        introduced_in="5d-representation-schema-4",
        is_empty=_empty_false,
    ),
    *(
        _PostSchema3Field(
            owner="Applicability",
            key=key,
            introduced_in="5d-representation-schema-4",
            is_empty=_empty_none,
        )
        for key in (
            "outcome",
            "damage_outcome",
            "unit",
        )
    ),
    # Schema 6. Every one of these is a *new* key on a structure earlier schemas
    # already carried, so each is omitted when it carries no meaning and every
    # accepted fact, applicability and provenance coordinate keeps the exact
    # canonical form it was accepted with.
    #
    # ``AbilityCheckFact.ability`` is deliberately **absent** from this table
    # even though schema 6 made it optional. It is a schema-1 field, so it has
    # always been emitted unconditionally; ``"ability": null`` is an explicit
    # statement that the source fixes none, and registering it here would make
    # that statement and a legacy absence hash alike — the collapse
    # ``_REQUIRED_SINCE`` exists to refuse, arrived at from the other direction.
    _PostSchema3Field(
        owner="AdvantageFact",
        key="use_limit",
        introduced_in=SCHEMA_6,
        is_empty=_empty_none,
    ),
    _PostSchema3Field(
        owner="AbilityCheckFact",
        key="dc_ability",
        introduced_in=SCHEMA_6,
        is_empty=_empty_none,
    ),
    _PostSchema3Field(
        owner="AbilityCheckFact",
        key="against_subject",
        introduced_in=SCHEMA_6,
        is_empty=_empty_false,
    ),
    *(
        _PostSchema3Field(
            owner="Applicability",
            key=key,
            introduced_in=SCHEMA_6,
            is_empty=_empty_none,
        )
        for key in ("condition", "effect_state", "obscurement", "cover")
    ),
    _PostSchema3Field(
        owner="Applicability",
        key="any_of_terms",
        introduced_in=SCHEMA_6,
        is_empty=_empty_seq,
    ),
)


def fact_key(fact: object) -> str:
    """Stable content-derived key for one fact within its component.

    Derived from the canonical payload, never from a position in the component's
    fact tuple, so reordering or inserting a sibling fact cannot churn it.

    Version-independent by construction: the payload omits post-schema-3 fields
    that carry no meaning (see :class:`_PostSchema3Field`), so a fact accepted
    under schema 3 keeps this exact key after being lifted into schema 4.
    """
    return sha256_hex(canonical_bytes(fact_payload(fact)))[:16]


def fact_payload(fact: object) -> dict[str, object]:
    """Canonical payload for one typed fact.

    Raises rather than returning findings: an unknown family has no canonical
    form, so there is nothing honest to serialize. Callers that want a
    collected report use :func:`validation.validate_representation`.
    """
    family = getattr(fact, "FAMILY", None)
    if not isinstance(family, FactFamily) or _FACT_TYPES.get(family) is not type(fact):
        raise UnknownFactFamilyError(
            f"{type(fact).__name__} is not a member of the closed typed-fact union"
        )
    # Safe now: the family check above proved *fact* is one of the declared
    # frozen dataclasses, which is what the walker needs.
    return {"family": family.value, **_dataclass_payload(cast(Any, fact))}


def _declared_type(obj: object) -> type:
    """The closed declared class *obj* is an instance of.

    A subclass is resolved to the declared class it extends, so the payload
    stays a **whitelist of declared fields**. Undeclared subclass state must
    never reach a canonical payload: it would let a class nobody declared inject
    keys into an identity. The exact-type gates refuse such a value before it can
    be persisted, and this keeps the serializer from depending on that.
    """
    if type(obj) in _CLOSED_TYPES:
        return type(obj)
    for base in type(obj).__mro__:
        if base in _CLOSED_TYPES:
            return base
    return type(obj)


def _dataclass_payload(obj: Any) -> dict[str, object]:
    """Canonical payload of one declared dataclass, field by field.

    Walks declared fields rather than calling ``asdict`` because ``asdict``
    flattens a nested value object into a plain dict and loses the type — and
    the type is exactly what says whether a field is subject to the
    post-schema-3 omission rule below. ``RollSpec`` nested inside an
    ``AdvantageFact`` has to be recognised as a ``RollSpec``.
    """
    declared = _declared_type(obj)
    omitted = _POST_SCHEMA_3_FIELDS.get(declared.__name__, {})
    payload: dict[str, object] = {}
    for field in fields(declared):
        value = getattr(obj, field.name)
        rule = omitted.get(field.name)
        if rule is not None and rule.is_empty(value):
            # Absent and default mean the same thing for a post-schema-3 field,
            # so the empty case is not written. See _PostSchema3Field.
            continue
        payload[field.name] = _canonical_value(value)
    return payload


def _canonical_value(value: object) -> object:
    """Canonical JSON form of one field value, however deeply nested.

    ``StrEnum`` members are normalized to their value: they *are* strings, so a
    serializer would accept them — and then a payload rebuilt from storage would
    hold a plain ``str`` where the freshly built one holds an enum, and the two
    would be the same bytes but different objects. Normalizing here means the
    canonical form is the *stored* form, so a round trip is a fixed point rather
    than something that merely happens to hash the same.

    Nested dataclasses recurse through :func:`_dataclass_payload` so the
    omission rule reaches them with their type intact.
    """
    if isinstance(value, StrEnum):
        return value.value
    if is_dataclass(value) and not isinstance(value, type):
        return _dataclass_payload(cast(Any, value))
    if isinstance(value, dict):
        return {k: _canonical_value(v) for k, v in sorted(value.items())}
    if isinstance(value, (list, tuple)):
        return [_canonical_value(v) for v in value]
    return value


# ---------------------------------------------------------------------------
# Keyed drafts — semantic keys only, no derived identities
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RecordDraft:
    """A semantic record assembled from accepted membership.

    ``parent_key`` is set for a nested record — the complete creature stat block
    embedded in spell authority is a record in its own right, not a copy.
    """

    semantic_key: str
    kind: RecordKind
    parent_key: str | None = None


@dataclass(frozen=True)
class Applicability:
    """One closed condition under which a component or option applies.

    Deliberately **not** a predicate language. ``kind`` selects exactly one
    closed vocabulary, ``negated`` negates the whole predicate and never a
    sub-term, and there are no sub-terms to negate: no operator, no nesting,
    and no way to combine two of these into a third. A condition the source
    states over anything outside these vocabularies is not admitted, and its
    span stays UNRESOLVED rather than being coerced into an approximation.

    *"unless you are Tiny or two or more sizes smaller than it"* is one
    ``SIZE_COMPARISON`` with ``negated=True`` and two entries in ``any_of`` —
    a homogeneous set of size tests, not a Boolean expression.
    """

    kind: ApplicabilityKind
    negated: bool = False
    #: QUANTITY_THRESHOLD
    quantity: TrackedQuantity | None = None
    comparison: Comparison | None = None
    value: int | None = None
    #: SIZE_COMPARISON — satisfied when *any* member matches.
    any_of: tuple[SizeComparison, ...] = ()
    #: TRIGGER — reuses the recovery-cadence vocabulary rather than a second
    #: spelling of "finishing a Long Rest".
    trigger: RecoveryTrigger | None = None
    #: PHASE
    phase: Phase | None = None
    #: ROLL_OUTCOME — reuses the existing automatic-outcome vocabulary rather
    #: than a second spelling of "on a success".
    outcome: AutomaticOutcome | None = None
    #: DAMAGE_OUTCOME
    damage_outcome: DamageOutcome | None = None
    #: ELAPSED_DURATION — ``value`` carries the count, this its unit.
    unit: TimeUnit | None = None
    #: CONDITION_STATE, schema 6.
    condition: ConditionKind | None = None
    #: EFFECT_STATE, schema 6.
    effect_state: StateEffectKind | None = None
    #: OBSCUREMENT, schema 6.
    obscurement: ObscurementState | None = None
    #: COVER, schema 6.
    cover: CoverDegree | None = None
    #: ANY_OF, schema 6 — the flat cross-kind disjunction. Held in **canonical
    #: order rather than authoring order**, and the invariant enforces it rather
    #: than the serializer, exactly as ``AbilityCheckFact.alternatives`` does:
    #: two authorings of one disjunction are one claim, and an authoring-ordered
    #: set would give it two keys.
    #:
    #: Named apart from ``any_of`` above, which holds the homogeneous size set
    #: schema 3 declared. Two fields rather than one widened field because the
    #: element types differ and the accepted payloads of the first must not move.
    any_of_terms: tuple[Applicability, ...] = ()
    #: CONSUMPTION_THRESHOLD, schema 5. One closed band over one operand,
    #: replacing the ``required_quantity``/``fraction``/``comparison`` triple
    #: schema 4 ranged this kind over. That triple could state only one side of
    #: the requirement, so *"eats but consumes less than half"* and *"eats
    #: nothing"* shared a payload. See :class:`ConsumptionBand`.
    band: ConsumptionBand | None = None
    #: SPELL_CASTING_TIME, schema 7. One closed threshold over the printed
    #: casting-time descriptor. Named apart from ``value``/``unit``, which
    #: ``ELAPSED_DURATION`` ranges over: the two mean different things about
    #: the same minute, and one shared pair of fields would give them one
    #: canonical payload.
    casting_time: CastingTimeThreshold | None = None


@dataclass(frozen=True)
class ComponentOption:
    """One complete typed option of an exhaustive actor choice.

    Holds no options of its own, so the structure is exactly one level deep by
    construction rather than by a check that could be forgotten. Each option is
    mutually exclusive with its siblings per exercise of the choice; selecting
    one does not permanently remove the others.

    ``semantic_key`` is what makes an option's facts addressable — for
    provenance, for override targeting, and for the duplicate check — without
    depending on position, which canonical ordering would make unstable.
    """

    semantic_key: str
    facts: tuple[MechanicalFact, ...] = ()
    applies_when: Applicability | None = None


@dataclass(frozen=True)
class Recurrence:
    """How often a component's stated effect repeats, and on whose clock.

    A distinct axis from :class:`DurationKind`, which says how long something
    lasts. Burning's damage repeats without ending and Suffocation's accrual
    repeats while a state holds, so a duration field would assert an end the
    source never states. Kept as its own optional field on the component rather
    than folded into ``applies_when`` because Dodge states an applicability and
    a duration at once, and collapsing the axes would lose one.

    ``whose`` is required for a turn boundary and forbidden for the day
    boundary: a turn belongs to a creature, a day does not.
    """

    boundary: RecurrenceBoundary
    whose: RollActor | None = None


#: The exact key set a serialized recurrence carries, derived from the declared
#: type rather than restated. ``recurrence_payload`` emits every field of this
#: value object unconditionally — ``whose`` is *not* omitted when empty, and the
#: schema grammar does not declare it so — therefore a present recurrence object
#: holds both keys, with ``whose`` free to be JSON null.
#:
#: Read by the three JSON builders that rebuild a stored recurrence, each of
#: which keeps its own typed error. One statement of the rule with three readers,
#: which is how every other shape here is checked; treating the key as optional
#: independently in all three is what let ``{"boundary": "end_of_day"}`` rebuild
#: as an explicit null nobody wrote (#137 round 9).
RECURRENCE_KEYS: frozenset[str] = frozenset(f.name for f in fields(Recurrence))


def recurrence_violations(recurrence: Recurrence) -> list[str]:
    """Violations of one recurrence's own contract."""
    if drift := _vo_field(recurrence, Recurrence, "recurrence"):
        return drift
    if not isinstance(recurrence.boundary, RecurrenceBoundary):
        return [f"{recurrence.boundary!r} is not a declared RecurrenceBoundary"]
    if recurrence.whose is not None and not isinstance(recurrence.whose, RollActor):
        return [f"{recurrence.whose!r} is not a declared RollActor"]
    return _turn_boundary_actor_violations(
        recurrence.boundary, recurrence.whose, "recurrence"
    )


@dataclass(frozen=True)
class FactQualifier:
    """One fact's own condition, where it differs from its siblings'.

    A component's ``applies_when`` says when the *whole component* applies, and
    that is too broad whenever the source qualifies only part of what a
    component states. Grappled is the forced instance: *"The grappler can drag
    or carry you when it moves, but every foot of movement costs it 1 extra
    foot **unless you are Tiny or two or more sizes smaller than it**"* — the
    exception attaches to the surcharge, and the transport permission is
    unconditional. Represented component-wide, a Tiny subject would stop being
    transportable at all, which the source never says.

    Not a Grappled anomaly. Water Elemental's Whelm — *"the target has the
    Restrained condition, **is suffocating unless it can breathe water**, and
    takes 9 (2d8) Bludgeoning damage"* — and the Aboleth's curse — *"the
    target's skin becomes slimy, the target can breathe air and water, and
    **it can't regain Hit Points unless it is underwater**"* — each qualify
    exactly one of three coordinate claims. Cleave and Light do the same for a
    damage modifier.

    **Addressed by content, not position.** ``fact_key`` is the same
    content-derived key provenance and override targeting already use, and
    ``option_key`` scopes it exactly as :func:`fact_target_key`'s fourth
    element does — so this introduces no second way to name a fact and nothing
    that canonical reordering could invalidate.

    **Composes conjunctively, and redefines nothing.** A component's
    ``applies_when`` keeps its existing meaning; an option's keeps its own; a
    qualified fact additionally requires this. Scopes narrow inward and never
    replace one another.
    """

    #: The fact this condition belongs to, by its content-derived key.
    fact_key: str
    applies_when: Applicability
    #: The owning option, or ``""`` for a fact held directly on the component —
    #: the same scoping distinction ``fact_target_key`` draws.
    option_key: str = ""


@dataclass(frozen=True)
class ComponentDraft:
    """One publishable component of a record.

    A component is either a **conjunction** — everything in ``facts`` holds
    together — or an exhaustive **actor choice** — exactly one member of
    ``options`` is taken per exercise. Never both: the two fields are mutually
    exclusive, so nothing can be authored that reads as either.

    ``options`` is exhaustive by definition in this schema version. Prone's
    *"your **only** movement options are"* is the evidence, and no corpus
    instance of a non-exhaustive option set has been found; a future version
    may add one when evidence requires it.
    """

    record_key: str
    semantic_key: str
    handling: ComponentHandling
    #: Required for PROSE_BOUND and MIXED; must name a closed catalog reason.
    irreducibility_reason_code: str | None = None
    facts: tuple[MechanicalFact, ...] = ()
    #: When this component applies at all. ``None`` means unconditionally.
    applies_when: Applicability | None = None
    #: An exhaustive actor choice. Empty, or at least two uniquely keyed
    #: options; never non-empty alongside ``facts``.
    options: tuple[ComponentOption, ...] = ()
    #: Per-fact conditions, for facts the source qualifies individually. Each
    #: names one fact in this component by ``(option_key, fact_key)``; a fact
    #: with no entry here is conditioned only by its enclosing scopes.
    fact_qualifiers: tuple[FactQualifier, ...] = ()
    #: How often this component's effect repeats. Post-schema-3, so it is
    #: omitted from the canonical payload when unset — which is what keeps an
    #: inherited schema-3 component byte-identical under schema 4.
    recurs: Recurrence | None = None
    #: Why this component's meaning is carried as exact governing prose *when
    #: that meaning is reducible*. Schema 12, and never interchangeable with
    #: ``irreducibility_reason_code``: exactly one of the two is stated on a
    #: PROSE_BOUND or MIXED component, and stating the irreducibility code for
    #: reducible meaning is the relabelling ADR-005d forbids. Omitted from the
    #: canonical payload when unset, which is what keeps every component
    #: accepted under schemas 1-11 byte-identical under 12.
    prose_retention_reason_code: str | None = None

    def qualifier_for(self, fact: object, option_key: str = "") -> Applicability | None:
        """This component's own condition for *fact* in the given scope.

        Scoped lookup rather than a bare ``fact_key`` match: the same fact may
        legitimately appear in two option arms, and a qualifier on one must
        never be read as governing the other.
        """
        key = fact_key(fact)
        for qualifier in self.fact_qualifiers:
            # A malformed qualifier resolves to nothing rather than being
            # coerced into a match: it is a finding, not authority.
            if not _usable_qualifier_coordinates(qualifier):
                continue
            if qualifier.fact_key == key and qualifier.option_key == option_key:
                return qualifier.applies_when
        return None

    def all_facts(self) -> tuple[MechanicalFact, ...]:
        """Every typed fact this component publishes, direct and per-option.

        For counting, family recognition, and obligation satisfaction, an
        option's facts are authority exactly as direct facts are. This
        deliberately **loses** the option boundary, so it must never be used
        where mutual exclusivity matters — the runtime views build from
        ``facts`` and ``options`` separately for exactly that reason.
        """
        return (*self.facts, *(f for o in self.options for f in o.facts))


@dataclass(frozen=True)
class ProseBindingDraft:
    """Exact governing prose for a component: one accepted span of one chunk.

    Two halves, and #137 contract 3 requires both:

    * **the text comes from 5c.** ``chunk_id`` names the authoritative
      ``RuleChunk``, so nothing here copies source text into a second prose
      store; and
    * **the authority is the accepted span, not the whole passage.**
      ``span_id`` names one accepted classification span, and
      ``chunk_char_start``/``chunk_char_end`` are that span's offsets *into the
      chunk's own text*. A component governed by one clause of a paragraph
      resolves to that clause — the rest of the paragraph is other components'
      authority, or none.

    The offsets are redundant with the span, deliberately and checkably: they
    let runtime resolution slice the chunk without re-reading the 5c projection
    relation, and :mod:`validation` recomputes them from the bound release and
    rejects a binding whose declared offsets do not match. Redundancy that is
    verified on every build cannot drift; redundancy that is trusted can.

    A component may bind several passages; each is a separate binding, and the
    provenance key below keeps them distinct.
    """

    component_key: str
    record_key: str
    chunk_id: str
    #: The accepted span this binding governs. Governing prose is accepted
    #: authority, so it resolves through the classification, not around it.
    span_id: str
    #: Half-open offsets into ``chunk_id``'s own text.
    chunk_char_start: int
    chunk_char_end: int
    #: Why the bound passage is irreducible, or ``None`` when it is retained
    #: under :attr:`prose_retention_reason_code` instead. Nullable since schema
    #: 12; every binding accepted before that states one.
    irreducibility_reason_code: str | None
    #: The :class:`ComponentOption` this binding governs, or
    #: :data:`COMPONENT_WIDE_PROSE` when it governs the whole component. Schema
    #: 6, and the same widening :attr:`FactQualifier.option_key` already
    #: performs for an applicability.
    #:
    #: ``Help`` (pp182-183) forces it. The record states an exhaustive actor
    #: choice — *"you do one of the following"* — and governing prose on each
    #: arm: *"The GM has final say on whether your assistance is possible"*
    #: governs the ability-check arm alone, and the five-foot range and the
    #: *"that enemy"* coreference govern the attack-roll arm alone. Bound at
    #: component grain each would silently govern the other arm too, which is a
    #: false statement of scope rather than a lossy one.
    #:
    #: Sibling components are not the alternative: components are conjunctive,
    #: so two of them would assert both benefits apply at once, which the source
    #: denies.
    option_key: str = ""
    #: Why this passage is retained as exact prose when its meaning is
    #: reducible. Schema 12; the binding-level half of the component field of
    #: the same name, and validated to agree with it.
    prose_retention_reason_code: str | None = None


@dataclass(frozen=True)
class RelationshipDraft:
    """A typed relationship between two records."""

    source_record_key: str
    target_record_key: str
    kind: RelationshipKind


#: ``ReferenceDraft.from_component_key`` when the *record itself* authored the
#: reference. Schema 4, and the same spelling ``fact_target_key`` already uses
#: for an absent option: the sentinel is the absence of a component, never a
#: component whose key happens to be empty. It stays collision-free because
#: :func:`~afterworlds.ingestion.mechanical.validation.validate_representation`
#: refuses a component with a blank semantic key.
RECORD_OWNED_REFERENCE = ""

#: ``ProseBindingDraft.option_key`` when the binding governs the whole
#: component rather than one arm of its choice. Schema 6, and the same spelling
#: :data:`RECORD_OWNED_REFERENCE` and :func:`fact_target_key` already use: the
#: sentinel is the *absence* of an option, never an option whose key happens to
#: be empty, which ``option_set_violations`` refuses outright.
COMPONENT_WIDE_PROSE = ""


@dataclass(frozen=True)
class ReferenceDraft:
    """A source-authored mechanical reference resolved at build time.

    ``scope_key`` is the committed source scope the reference was resolved
    within, which is what makes a repeated name resolvable: the same wording in
    two scopes is two references, not one ambiguity.

    **Ownership, schema 4.** Some records cite other records in their own right:
    a hazard umbrella names the five hazards it collects, and no component of
    that umbrella states the naming — the record does. Before schema 4 the only
    way to project such a reference was to invent a component to hang it on,
    which publishes a component the source never states. ``from_component_key``
    is therefore widened rather than joined by a second field: it holds a real
    component key for a component-owned reference, and
    :data:`RECORD_OWNED_REFERENCE` for one the record owns directly.

    Widened, not added, on purpose. A new ownership field would change every
    reference's canonical payload and every reference provenance coordinate,
    which Owner Decision 2026-08-24 forbids; a widened domain leaves all fifteen
    accepted conditions-1 references byte-identical, because none of them is
    empty. The two forms are mutually exclusive by construction — a reference
    has exactly one ``from_component_key`` — so "exactly one ownership form"
    needs no invariant to hold it, only the cross-form check in
    ``validate_representation`` that stops one record from publishing the same
    citation both ways.
    """

    from_record_key: str
    #: A component key, or :data:`RECORD_OWNED_REFERENCE`.
    from_component_key: str
    source_text: str
    scope_key: str
    target_record_key: str
    #: Schema 17. The component of ``target_record_key`` the citation lands on,
    #: where the destination is narrower than the record; empty for the record.
    target_component_key: str = ""
    #: Schema 17. The reviewed route this destination belongs to, for a
    #: citation that names several (Owner Decisions 2026-10-01), in words.
    #: Destinations sharing a label are one route, read together in order: the
    #: first is where the reader lands, the rest is the text that route needs.
    #: Routes are not exclusive — several may apply to one character — and a
    #: route is never ambiguity.
    alternative_label: str = ""
    #: Schema 17. The character state this route is for; ``None`` for any.
    situation: ReferenceSituation | None = None
    #: Schema 17. The class this route is for, where it is for one.
    class_record_key: str = ""
    #: Schema 17. The level *in* ``class_record_key`` — never total character
    #: level — at which the destination applies; 0 where no level is stated.
    minimum_class_level: int = 0


@dataclass(frozen=True)
class ProvenanceClaim:
    """An exact 5c leaf-subspan claim by one representation element."""

    target_kind: ProvenanceTargetKind
    target_key: tuple[str, ...]
    span_id: str
    role: ProvenanceRole


@dataclass(frozen=True)
class RepresentationDraft:
    """The complete keyed representation for one candidate projection."""

    records: tuple[RecordDraft, ...]
    components: tuple[ComponentDraft, ...]
    prose_bindings: tuple[ProseBindingDraft, ...]
    relationships: tuple[RelationshipDraft, ...]
    references: tuple[ReferenceDraft, ...]
    provenance: tuple[ProvenanceClaim, ...]


# ---------------------------------------------------------------------------
# Canonical provenance target identities
# ---------------------------------------------------------------------------
#
# One definition per target kind, used everywhere a target is enumerated,
# required, claimed, or checked. Building these tuples inline in more than one
# place is how a key drifts: the enumerator and the validator then disagree
# about what "the same element" means, and a claim can match an element it was
# never about.
#
# Each key must identify exactly one declared element. Two elements that differ
# semantically must not share a key — that is why a prose binding carries its
# chunk and reason (one component may bind several passages) and a reference
# carries its owning component (the same wording in one scope may be cited by
# more than one component).


def record_target_key(record: RecordDraft) -> tuple[str, ...]:
    """Provenance key of a record."""
    return (record.semantic_key,)


def component_target_key(component: ComponentDraft) -> tuple[str, ...]:
    """Provenance key of a component."""
    return (component.record_key, component.semantic_key)


def fact_target_key(
    record_key: str, component_key: str, fact: object, option_key: str = ""
) -> tuple[str, ...]:
    """Provenance key of one typed fact, keyed by content rather than position.

    ``option_key`` names the owning :class:`ComponentOption`. A fact held
    directly on the component keeps the **three**-element key it has always
    had, so every existing claim, override target, and stored id is unchanged;
    only an option fact carries the fourth element. Without it, the same fact
    appearing in two options of one component would collapse to a single key
    and one option's provenance would silently address the other's.
    """
    base = (record_key, component_key, fact_key(fact))
    return base if not option_key else (*base, option_key)


def fact_qualifier_target_key(
    record_key: str, component_key: str, fact_key_: str, option_key: str = ""
) -> tuple[str, ...]:
    """Provenance key of one fact's applicability qualifier.

    Deliberately the *same coordinates* a fact target carries — the qualifier
    is addressed by the fact it belongs to and that fact's scope — with
    :attr:`ProvenanceTargetKind.FACT_QUALIFIER` doing the separating. Encoding
    the distinction in the key instead would either change
    :func:`fact_target_key`'s shape, which stored override targets and the
    schema-1 identity literals both depend on, or invent a second spelling of a
    fact's coordinates that could drift from the first.

    ``option_key`` is always present here, unlike in :func:`fact_target_key`
    where it is appended only for an option fact. A qualifier's scope is part
    of how it resolves — the same fact may appear in two arms — so the key
    states it explicitly rather than by length.
    """
    return (record_key, component_key, fact_key_, option_key)


def _binding_reason(binding: ProseBindingDraft) -> str:
    """The one reason a binding states, whichever catalog it comes from.

    Schema 12 gives a binding two catalogs to be backed by and requires exactly
    one of them, so the provenance coordinate names *the* reason rather than one
    named field. The two catalogs are disjoint by construction, so a single
    element still identifies one reason unambiguously, and every binding
    accepted under schemas 1-11 states an irreducibility reason — so every
    accepted key is the key it already had.

    An empty string for a binding that states neither. That draft is refused by
    :mod:`~afterworlds.ingestion.mechanical.validation`, and a coordinate
    builder is not the place to raise about it: provenance is assembled for
    drafts that are about to be *reported on*, so crashing here would replace a
    stated finding with a traceback.
    """
    return (
        binding.irreducibility_reason_code or binding.prose_retention_reason_code or ""
    )


def prose_binding_target_key(binding: ProseBindingDraft) -> tuple[str, ...]:
    """Provenance key of one prose binding.

    ``(record_key, component_key)`` alone cannot address a component that binds
    more than one passage, so the bound chunk, the accepted span within it, and
    the reason it is bound are all part of the identity. The span is what keeps
    two clauses of the *same* chunk distinct — without it, a component binding
    two sentences of one paragraph would collapse to one key.
    """
    base = (
        binding.record_key,
        binding.component_key,
        binding.chunk_id,
        binding.span_id,
        _binding_reason(binding),
    )
    # Appended only for an option-scoped binding, exactly as
    # ``fact_target_key`` appends its fourth element: every binding accepted
    # before schema 6 keeps the five-element key it already has, so no stored
    # provenance claim, override target or recorded identity moves.
    return base if not binding.option_key else (*base, binding.option_key)


def relationship_target_key(relationship: RelationshipDraft) -> tuple[str, ...]:
    """Provenance key of one typed relationship."""
    return (
        relationship.source_record_key,
        relationship.target_record_key,
        relationship.kind.value,
    )


def reference_target_key(reference: ReferenceDraft) -> tuple[str, ...]:
    """Provenance key of one resolved reference, including its source ownership.

    A record-owned reference carries :data:`RECORD_OWNED_REFERENCE` in the
    ownership position rather than a shorter key. The tuple keeps its shape so
    stored coordinates, claim matching, and the accepted conditions-1 keys are
    all unchanged, and so nothing downstream has to read a key's *length* to
    learn what it addresses.

    Schema 17 appends the destination component and the alternative's label,
    and only where either is stated, so every accepted coordinate keeps its five
    elements. Two alternatives of one citation differ in one of the last three.
    """
    key = (
        reference.from_record_key,
        reference.from_component_key,
        reference.source_text,
        reference.scope_key,
        reference.target_record_key,
    )
    if reference.target_component_key or reference.alternative_label:
        return (*key, reference.target_component_key, reference.alternative_label)
    return key


def prose_bindings_by_target_key(
    draft: RepresentationDraft,
) -> dict[tuple[str, ...], ProseBindingDraft]:
    """Map each prose binding's provenance key back to the binding itself.

    Provenance validation needs the binding, not just its key, to check that a
    claimed span lies inside the chunk that binding names. Recovering it
    through the same key function keeps one definition of "the same element".
    """
    return {prose_binding_target_key(b): b for b in draft.prose_bindings}


#: Which ``Applicability`` fields each kind populates. A kind carrying a field
#: outside its set is not a weaker claim — it is a claim about a vocabulary it
#: does not range over, and accepting it would let identity depend on fields
#: that mean nothing for that kind.
_APPLICABILITY_FIELDS: Mapping[ApplicabilityKind, frozenset[str]] = {
    ApplicabilityKind.QUANTITY_THRESHOLD: frozenset(
        {"quantity", "comparison", "value"}
    ),
    ApplicabilityKind.SIZE_COMPARISON: frozenset({"any_of"}),
    ApplicabilityKind.TRIGGER: frozenset({"trigger"}),
    ApplicabilityKind.PHASE: frozenset({"phase"}),
    ApplicabilityKind.ROLL_OUTCOME: frozenset({"outcome"}),
    ApplicabilityKind.DAMAGE_OUTCOME: frozenset({"damage_outcome"}),
    # Schema 5: one closed band, not a triple that could state one side.
    ApplicabilityKind.CONSUMPTION_THRESHOLD: frozenset({"band"}),
    ApplicabilityKind.ELAPSED_DURATION: frozenset({"value", "unit"}),
    # Schema 6. Each ranges over exactly one already-closed vocabulary, which is
    # the rule that keeps this a matrix rather than a grammar.
    ApplicabilityKind.CONDITION_STATE: frozenset({"condition"}),
    ApplicabilityKind.EFFECT_STATE: frozenset({"effect_state"}),
    ApplicabilityKind.OBSCUREMENT: frozenset({"obscurement"}),
    ApplicabilityKind.COVER: frozenset({"cover"}),
    ApplicabilityKind.ANY_OF: frozenset({"any_of_terms"}),
    # Schema 7: one closed threshold over the printed casting-time descriptor.
    ApplicabilityKind.SPELL_CASTING_TIME: frozenset({"casting_time"}),
}

#: Kinds whose ``value`` is a count rather than an arbitrary integer. Keyed by
#: kind rather than written inside one kind's branch, so a later kind that
#: ranges over ``value`` joins the rule by joining this set — which is exactly
#: what ``elapsed_duration`` failed to do when it was added.
_NONNEGATIVE_VALUE_KINDS: frozenset[ApplicabilityKind] = frozenset(
    {
        ApplicabilityKind.QUANTITY_THRESHOLD,
        ApplicabilityKind.ELAPSED_DURATION,
    }
)

_APPLICABILITY_ALL_FIELDS = frozenset(
    {
        "quantity",
        "comparison",
        "value",
        "any_of",
        "trigger",
        "phase",
        "outcome",
        "damage_outcome",
        "unit",
        "band",
        "condition",
        "effect_state",
        "obscurement",
        "cover",
        "any_of_terms",
        "casting_time",
    }
)


#: Every closed declared structure the canonical serializer may emit fields of.
#:
#: :func:`_declared_type` resolves an instance to its member here, so a subclass
#: is serialized as the class it extends and undeclared state can never enter a
#: canonical payload. Built from the fact union plus the shared value objects,
#: rather than listed by hand twice, so a new family joins it automatically.
_CLOSED_TYPES: frozenset[type] = frozenset(_FACT_TYPES.values()) | frozenset(
    {
        Applicability,
        CastingTimeThreshold,
        ComponentOption,
        ConsumptionBand,
        DamageInterval,
        DiceExpression,
        FactQualifier,
        Money,
        Rational,
        Recurrence,
        RollSpec,
        SizeComparison,
        SizeQuantity,
        SpellCastingTime,
        SpellComponents,
        SpellDuration,
        SpellRange,
    }
)

#: Schema 19's nested value objects (CRD Issue 15c), closed like the shared
#: ones above.
_CLOSED_TYPES |= frozenset(
    {
        TurnBoundary,
        ElapsedSpan,
        EndingEvent,
        FormulaRef,
        FormulaAddend,
        DamageTypeChoice,
        DamageTerm,
        SizedDamage,
        DamageWhen,
        ConditionalDamage,
        ForcedMove,
        LinkedCondition,
        RiderSave,
        Rider,
        SaveArea,
        TurnTrigger,
        SaveTargets,
        EntryOption,
        MultiattackPart,
        MultiattackAlternative,
        MultiattackReplacement,
        CheckSpec,
        ObserverCondition,
        ContributorPredicate,
        SaveOverride,
        SaveDamageOverride,
        IcyTerrain,
        SpeedPredicate,
        DamagePlusDc,
        ZeroHitPointUnless,
        ZeroHitPointOnSuccess,
        RelationQualification,
        DamageTypeSelection,
        LeveledArmorClass,
        PerLevelAbove,
        SizeKeyedHitPoints,
        ParameterizedHitPoints,
        ProgressionReference,
        ComponentReference,
        ToolSelector,
        ToolChoice,
        SubclassEligibility,
        QualifiedWeaponCategory,
        WeaponCategories,
        ArmorTraining,
        AbilityMinimum,
        LevelCount,
        RestSwap,
        DeathSaveTiming,
        StableRecovery,
        FreeHandRule,
        AmmunitionRecovery,
        MasteryDc,
        NextRoll,
        RepeatOnce,
        RepeatCondition,
        ReflectionPredicate,
        AbilityBasedD20Tests,
        GrappleAppendages,
    }
)

#: Schema 22's one nested value object (CRD Issue 15b C9).
_CLOSED_TYPES |= frozenset({CreatureSkillBonus})

#: Schema 31's nested value objects (CRD Issue 15d C19).
_CLOSED_TYPES |= frozenset({LevelBonus, RestInterrupter})

#: Schema 32's nested value object (CRD Issue 15d C20).
_CLOSED_TYPES |= frozenset({ClassLevelMultiple})

#: Schema 34's nested value object (CRD Issue 15d C22).
_CLOSED_TYPES |= frozenset({ChosenOption})


#: Applicability fields whose emptiness is an empty container rather than
#: ``None``. Keyed by name rather than tested by ``isinstance`` so a tuple-valued
#: field added later has to be classified here instead of silently reading as
#: "stated" whenever it is empty.
_APPLICABILITY_SET_FIELDS: frozenset[str] = frozenset({"any_of", "any_of_terms"})


def _is_set(applicability: Applicability, field: str) -> bool:
    value = getattr(applicability, field)
    return bool(value) if field in _APPLICABILITY_SET_FIELDS else value is not None


def _exact_optional_int(value: object, where: str) -> str | None:
    """Reject anything that is not exactly a JSON integer or ``None``.

    ``bool`` is an ``int`` subclass, so ``True`` would otherwise satisfy every
    downstream range test as the quantity ``1``; a string would raise an
    incidental ``TypeError`` from the comparison rather than a stated finding.
    Both are malformed authority and both must be refused here, before any
    range comparison reads them.
    """
    if value is None or type(value) is int:
        return None
    return f"{where} is {type(value).__name__} {value!r}, not an integer"


def size_comparison_violations(comparison: SizeComparison) -> list[str]:
    """Violations of one size test's own contract."""
    # Exactly this closed type, before any field is read. A subclass is not a
    # narrower size test: it can carry a meaning-bearing field that
    # ``applicability_payload`` does not emit, so two comparisons asserting
    # different conditions would share one canonical payload and one identity.
    # It can also redefine equality, which would let a duplicate slip past the
    # ``seen`` check in :func:`applicability_violations`.
    if drift := _vo_field(comparison, SizeComparison, "size comparison"):
        return drift
    findings: list[str] = []
    if comparison.category is not None and not isinstance(
        comparison.category, CreatureSize
    ):
        findings.append(f"{comparison.category!r} is not a declared CreatureSize")
    if comparison.relation is not None and not isinstance(
        comparison.relation, SizeRelation
    ):
        findings.append(f"{comparison.relation!r} is not a declared SizeRelation")
    if not isinstance(comparison.measured, ParticipantRole):
        findings.append(f"{comparison.measured!r} is not a declared ParticipantRole")
    if comparison.reference is not None and not isinstance(
        comparison.reference, ParticipantRole
    ):
        findings.append(f"{comparison.reference!r} is not a declared ParticipantRole")
    if finding := _exact_optional_int(comparison.at_least, "size distance"):
        findings.append(finding)
    if finding := _exact_optional_int(comparison.at_most, "size distance"):
        findings.append(finding)
    if findings:
        # The type domain first, with its own early return: the relative and
        # absolute checks below read these fields, and reporting a range
        # opinion about a value that is not of the declared type at all would
        # be a second, misleading finding about the same defect.
        return findings
    absolute = comparison.category is not None
    bounds = [b for b in (comparison.at_least, comparison.at_most) if b is not None]
    relative = comparison.relation is not None or bool(bounds)
    if absolute and relative:
        findings.append(
            "size comparison states both an absolute category and a relative "
            "distance; they are alternatives"
        )
    elif not absolute and not relative:
        findings.append("size comparison states neither a category nor a distance")
    if relative:
        if comparison.relation is None:
            findings.append("relative size comparison states no direction")
        if not bounds:
            findings.append("relative size comparison states no distance")
        elif len(bounds) == 2:
            # "two or more sizes smaller" and "no more than one size larger"
            # are the two forms the corpus states, and it never states a
            # two-sided range. Admitting one would invent a form and leave the
            # bound direction ambiguous to every consumer.
            findings.append(
                "relative size comparison states both a minimum and a maximum "
                "distance; the source states one bound or the other"
            )
        elif bounds[0] < 1:
            findings.append(f"relative size distance {bounds[0]} compares nothing")
        # The reference operand is what makes the direction mean anything:
        # "two sizes smaller" is not a claim until it says smaller *than whom*.
        if comparison.reference is None:
            findings.append("relative size comparison names no reference participant")
        elif comparison.reference is comparison.measured:
            findings.append(
                f"size comparison measures {comparison.measured.value} against "
                "itself; a creature is never a size apart from itself"
            )
    elif comparison.reference is not None:
        findings.append(
            "absolute size comparison names a reference participant; an absolute "
            "category test has no second operand"
        )
    return findings


#: The closed structures that establish a binary counterpart. A component may
#: name :attr:`ParticipantRole.COUNTERPART` only when one of these is present in
#: it, so the counterpart is recovered from typed structure rather than from a
#: noun phrase in the prose. Stated as a set because widening it is a deliberate
#: act with its own evidence — an attack/target relation would be a second
#: member, and until one is admitted the spans needing it stay UNRESOLVED.
_COUNTERPART_ESTABLISHING_FACTS: tuple[type, ...] = (MovementTransportFact,)

#: Every declared fact type, by exact identity. The participant scan runs after
#: other validators have already reported a value as outside the closed union,
#: so it must decline to inspect one rather than read fields off it: raising
#: there would replace a collected violation report with a crash, losing every
#: finding the pass had gathered.
_DECLARED_FACT_TYPES: frozenset[type] = frozenset(_FACT_TYPES.values())


def _is_declared_fact(fact: object) -> bool:
    """Whether *fact* is exactly one of the closed union's declared types.

    Exact type, not ``isinstance``: a subclass can carry an undeclared
    meaning-bearing field, which is the case the closed-structure rule refuses
    everywhere else in this module.
    """
    return type(fact) in _DECLARED_FACT_TYPES


def _usable_qualifier_coordinates(qualifier: object) -> bool:
    """Whether a qualifier's scope can be used as a key.

    A qualifier is addressed by ``(option_key, fact_key)``, and every consumer
    puts that pair into a set, a dict, or a provenance target tuple. A
    coordinate of the wrong type is already
    :func:`fact_qualifier_violations`' finding to report — but reporting it
    does not stop the pass, and the next consumer to *hash* it raises
    ``TypeError`` and destroys the whole collected report.

    So the rule this encodes: an invalid coordinate is reported by validation
    and is never subsequently consumed by code that assumes a valid one.
    Exact ``str``, not ``isinstance``: a ``str`` subclass can redefine
    ``__eq__``/``__hash__`` and make two distinct scopes collide, which is the
    same closed-structure argument used for facts and options.
    """
    return (
        type(qualifier) is FactQualifier
        and type(qualifier.fact_key) is str
        and type(qualifier.option_key) is str
    )


def _names_counterpart(fact: object) -> bool:
    """Whether *fact* names the counterpart in any of its own fields.

    Only ever called for a value :func:`_is_declared_fact` has already
    admitted, so ``fields()`` has a dataclass to read.
    """
    return any(
        getattr(fact, f.name, None) is ParticipantRole.COUNTERPART
        for f in fields(fact)  # type: ignore[arg-type]
    )


def _establishes_counterpart(facts: Sequence[object]) -> bool:
    """Whether any declared fact in *facts* establishes the binary relation."""
    return any(
        _is_declared_fact(f) and isinstance(f, _COUNTERPART_ESTABLISHING_FACTS)
        for f in facts
    )


def _counterpart_scope_violations(
    facts: Sequence[object],
    applicabilities: Sequence[object],
    established: bool,
    where: str,
) -> list[str]:
    """Counterpart references in one scope, given whether it is established.

    **Declines to inspect anything already outside the closed types.** A fact
    that is not exactly a declared family, an applicability that is not exactly
    :class:`Applicability`, and an ``any_of`` member that is not exactly
    :class:`SizeComparison` are each another validator's finding to report —
    ``fact_invariant_violations`` and ``applicability_violations`` have run on
    the same component and already named them. Reading fields off such a value
    here would raise ``TypeError``/``AttributeError`` and replace the whole
    collected report with a crash, losing the findings that identified the
    defect in the first place.
    """
    if established:
        return []
    findings: list[str] = []
    for fact in facts:
        if not _is_declared_fact(fact):
            continue
        if _names_counterpart(fact):
            findings.append(
                f"{fact_key(fact)} names the counterpart, but nothing in "
                f"{where} establishes one"
            )
    for held in applicabilities:
        for applicability in _stated_applicabilities(held):
            any_of = applicability.any_of
            if type(any_of) is not tuple:
                continue
            for comparison in any_of:
                if type(comparison) is not SizeComparison:
                    continue
                if ParticipantRole.COUNTERPART in (
                    comparison.measured,
                    comparison.reference,
                ):
                    findings.append(
                        "size comparison names the counterpart, but nothing "
                        f"in {where} establishes one"
                    )
    return findings


def component_damage_composition_violations(
    facts: Sequence[object],
    options: Sequence[object],
    tag: str,
) -> list[str]:
    """One component states one damage composition — schema 5.

    :attr:`DamageFact.per` says an amount is dealt *per* interval, and
    :class:`ScalingFact` says an amount *increases by* an increment. A component
    holding both over damage states the amount twice under two readings, and a
    consumer has no way to know whether to add them: for Falling that is the
    difference between 3d6 and 4d6 on a 30-foot fall.

    Component-scoped for the same reason
    :func:`component_participant_violations` is: no single fact can see whether
    its neighbour already stated the composition it belongs to. Stated over
    ``(facts, options)`` rather than a whole :class:`ComponentDraft` so the same
    rule governs the build-time representation and the effective view an
    override set produces, rather than a looser second copy of it.

    ``ScalingFact`` already refuses ``DISTANCE_FALLEN`` outright, so this is not
    that rule restated: it catches the composition where the scaling names a
    *different* basis — a level-scaled damage increase beside a distance-dealt
    damage — which is legal fact by fact and unreadable together.
    """
    scopes: list[tuple[str, Sequence[object]]] = [("", facts)]
    scopes.extend(
        (getattr(o, "semantic_key", ""), getattr(o, "facts", ()))
        for o in options
        if type(o) is ComponentOption
    )
    findings: list[str] = []
    for option_key, scoped in scopes:
        where = tag if not option_key else f"{tag} option {option_key}"
        intervals = [f for f in scoped if type(f) is DamageFact and f.per is not None]
        scalings = [
            f
            for f in scoped
            if type(f) is ScalingFact and f.effect is ScalingEffect.DAMAGE
        ]
        if intervals and scalings:
            findings.append(
                f"{where}: states damage both per interval and as a scaling "
                "increase; one component states one damage composition, and "
                "nothing says whether the two add"
            )
    return findings


#: The families that establish a roll an outcome condition can be about. A DC
#: source states the roll and where its difficulty comes from; an attack roll
#: states one directly. Nothing else in the union calls for a roll, so nothing
#: else can own an outcome.
_ROLL_ESTABLISHING_FAMILIES: frozenset[FactFamily] = frozenset(
    {FactFamily.ABILITY_CHECK, FactFamily.ATTACK_ROLL}
)


def _rolls_established(facts: Sequence[object]) -> int:
    return sum(
        1
        for f in facts
        if getattr(f, "FAMILY", None) in _ROLL_ESTABLISHING_FAMILIES
        and _declared_type(f) is _FACT_TYPES.get(cast(Any, getattr(f, "FAMILY", None)))
    )


def _stated_applicabilities(value: object) -> tuple[Applicability, ...]:
    """One applicability and every condition it actually states.

    ``ANY_OF`` is a condition *holder*: the applicability itself states no
    operand, and what governs is each of its terms. A scope rule that read only
    the outer value would therefore see a disjunction as stating nothing, and
    wrapping a refused condition in one would make it legal — which is a
    strictly worse outcome than the refusal, because the disjunction's whole
    point is that any term suffices.

    Depth is 1 by invariant, so this is a flatten rather than a walk. Values
    outside the closed type are declined here exactly as the callers decline
    them: another validator has already named them, and reading fields off one
    would replace a collected report with a crash.

    **The container is checked before it is iterated**, for that same reason
    one level down. ``any_of_terms`` is a declared field, not a validated one:
    a draft may hold ``None`` or an integer there, ``applicability_violations``
    has already reported it as the malformed container it is, and iterating it
    here would raise ``TypeError`` out of a collecting validator and lose every
    finding gathered beside it — including that one. A string is refused by the
    same check rather than iterated into its characters, which would decline
    each one for the right reason by accident.
    """
    if type(value) is not Applicability or type(value.any_of_terms) is not tuple:
        return ()
    return (value, *(t for t in value.any_of_terms if type(t) is Applicability))


def _roll_outcome_scope_violations(
    conditions: Sequence[object], established: int, whose: str
) -> list[str]:
    findings: list[str] = []
    for held in conditions:
        for condition in _stated_applicabilities(held):
            if condition.kind is not ApplicabilityKind.ROLL_OUTCOME:
                continue
            if established == 0:
                findings.append(
                    "states a roll outcome, but no fact in scope calls for a "
                    f"roll; {whose} names an outcome of nothing"
                )
            elif established > 1:
                findings.append(
                    f"states a roll outcome, but {whose} calls for "
                    f"{established} rolls, so which one the outcome is about "
                    "is unstated"
                )
    return findings


def component_roll_outcome_violations(
    facts: Sequence[object],
    options: Sequence[object],
    applies_when: object,
    tag: str,
    fact_qualifiers: Sequence[object] = (),
) -> list[str]:
    """A roll outcome answers to exactly one roll in its own scope — schema 5.

    *"On a successful check, any damage resulting from the fall is halved"* is a
    condition **on the check the same rule already called for**. Stated in a
    component that calls for no roll, it names the outcome of nothing: a
    consumer has no way to know which D20 Test to read, and the halving becomes
    unreachable authority. Stated where two rolls are called for, it is
    ambiguous rather than absent, which is worse — a consumer picks one.

    Component-scoped for the same reason
    :func:`component_participant_violations` is, and scoped by the same rule: a
    component's own facts hold whichever option is taken, so they establish the
    roll for every scope, while an *option's* facts establish it only within
    that option, because the arms of an exhaustive choice are mutually
    exclusive.

    The honest authoring this forces is the one the source states: put the
    modifier in the component that holds the check, and qualify only that fact
    with the outcome. That is a :class:`FactQualifier`, and it is checked here
    exactly as a component's own ``applies_when`` is.
    """
    established = _rolls_established(facts)
    scoped_qualifiers: dict[str, list[object]] = {}
    for qualifier in fact_qualifiers:
        if not _usable_qualifier_coordinates(qualifier):
            continue
        assert isinstance(qualifier, FactQualifier)
        scoped_qualifiers.setdefault(qualifier.option_key, []).append(
            qualifier.applies_when
        )
    findings = [
        f"{tag}: {v}"
        for v in _roll_outcome_scope_violations(
            [applies_when, *scoped_qualifiers.get("", [])],
            established,
            "the component",
        )
    ]
    for option in options:
        if type(option) is not ComponentOption:
            continue
        findings.extend(
            f"{tag} option {option.semantic_key}: {v}"
            for v in _roll_outcome_scope_violations(
                [option.applies_when, *scoped_qualifiers.get(option.semantic_key, [])],
                established + _rolls_established(option.facts),
                "the component or this option",
            )
        )
    return findings


def component_participant_violations(
    facts: Sequence[object],
    options: Sequence[object],
    applies_when: object,
    tag: str,
    fact_qualifiers: Sequence[object] = (),
) -> list[str]:
    """Violations of the counterpart-establishment rule within one component.

    ``COUNTERPART`` is only meaningful where the owning mechanic constitutively
    establishes exactly one other participant. Grappled's ``movable`` component
    carries :class:`MovementTransportFact` beside its cost and its size
    exception, so all three resolve against the same established counterpart.
    A component that names the counterpart without establishing it is asserting
    a relation it never stated, which is the "some other entity in the prose"
    failure this role exists to prevent.

    Component-scoped rather than fact-scoped on purpose: no single fact can see
    whether its neighbour establishes the relation it depends on.

    Stated over ``(facts, options, applies_when)`` rather than over a whole
    :class:`ComponentDraft` for the same reason :func:`option_set_violations`
    is: the *same* rule has to govern both places a component's content can
    exist — the build-time representation, and the final effective view after
    an override set has been applied. A runtime layer restating it would be a
    looser second copy of the schema, and the two would drift.

    **Establishment does not cross option arms.** A component's own facts
    establish the counterpart for every scope, because they hold whichever
    option is taken. An *option's* facts establish it only within that option:
    the arms of an exhaustive choice are mutually exclusive, so a transport
    stated in one arm has not happened when a sibling arm is exercised, and
    letting it establish the counterpart there would license a reference to a
    creature that scope never named.
    """
    component_establishes = _establishes_counterpart(facts)
    # A qualifier is counterpart-bearing authority exactly as an applicability
    # on the component is, and it is scoped the same way: one attached to a
    # direct fact answers to the component, one attached to an option's fact
    # answers to that option.
    scoped_qualifiers: dict[str, list[object]] = {}
    for qualifier in fact_qualifiers:
        # Shape *and* coordinates: the scope is used as a dict key below, so a
        # non-string one would raise instead of letting
        # fact_qualifier_violations report it.
        if not _usable_qualifier_coordinates(qualifier):
            continue
        assert isinstance(qualifier, FactQualifier)
        scoped_qualifiers.setdefault(qualifier.option_key, []).append(
            qualifier.applies_when
        )
    findings = [
        f"{tag}: {v}"
        for v in _counterpart_scope_violations(
            facts,
            [applies_when, *scoped_qualifiers.get("", [])],
            component_establishes,
            "the component",
        )
    ]
    for option in options:
        if type(option) is not ComponentOption:
            # Option-shape drift belongs to option_set_violations.
            continue
        findings.extend(
            f"{tag} option {option.semantic_key}: {v}"
            for v in _counterpart_scope_violations(
                option.facts,
                [
                    option.applies_when,
                    *scoped_qualifiers.get(option.semantic_key, []),
                ],
                component_establishes or _establishes_counterpart(option.facts),
                "the component or this option",
            )
        )
    return findings


def fact_qualifier_violations(
    facts: Sequence[object],
    options: Sequence[object],
    fact_qualifiers: Sequence[object],
    tag: str,
) -> list[str]:
    """Violations of one component's per-fact qualifier contract.

    Stated over the component's parts rather than over a whole
    :class:`ComponentDraft`, for the same reason :func:`option_set_violations`
    and :func:`component_participant_violations` are: one rule governs both the
    build-time representation and the final effective view after overrides.

    Three ways a qualifier can be dishonest, and each is refused:

    * **dangling** — naming a fact the component does not hold. A condition on
      nothing is not a weaker condition, it is a claim about authority that
      does not exist, and it would survive silently as unreadable data;
    * **wrong scope** — naming a fact that exists in a *different* option arm.
      The same fact may legitimately appear in two arms, so a qualifier that
      resolved by ``fact_key`` alone could condition the arm it was never
      written for; and
    * **duplicated** — two qualifiers for one scoped fact. No corpus instance
      states two independent conditions on one fact, and admitting a pair would
      leave their composition undefined: nothing says whether they conjoin or
      alternate. A single closed :class:`Applicability` is the whole contract.
    """
    findings: list[str] = []
    scoped_keys: set[tuple[str, str]] = {
        ("", fact_key(f)) for f in facts if _is_declared_fact(f)
    }
    for option in options:
        if type(option) is not ComponentOption:
            continue
        scoped_keys |= {
            (option.semantic_key, fact_key(f))
            for f in option.facts
            if _is_declared_fact(f)
        }

    seen: set[tuple[str, str]] = set()
    for qualifier in fact_qualifiers:
        if drift := exact_type_violations(
            qualifier, FactQualifier, f"{tag} fact qualifier"
        ):
            findings.extend(drift)
            continue
        assert isinstance(qualifier, FactQualifier)
        where = (
            f"{tag}: fact qualifier {qualifier.fact_key}"
            if not qualifier.option_key
            else f"{tag} option {qualifier.option_key}: "
            f"fact qualifier {qualifier.fact_key}"
        )
        # **Exact ``str``, and before ``scope`` is built or hashed.** The
        # consumers decline anything that is not exactly a string, so an
        # ``isinstance`` check here would disagree with them in both
        # directions: a ``str`` subclass with ``__hash__ = None`` would reach
        # the membership test below and raise, and an ordinarily hashable
        # subclass would pass validation silently while every consumer dropped
        # it — losing the qualifier with no finding to say so. The predicate is
        # shared so the two can never drift again.
        if type(qualifier.fact_key) is not str:
            findings.append(f"{where}: fact key is not a string")
            continue
        if type(qualifier.option_key) is not str:
            findings.append(f"{where}: option scope is not a string")
            continue
        if not qualifier.fact_key.strip():
            findings.append(f"{where}: names no fact")
            continue
        assert _usable_qualifier_coordinates(qualifier)
        scope = (qualifier.option_key, qualifier.fact_key)
        if scope in seen:
            findings.append(f"{where}: duplicate qualifier for one scoped fact")
        seen.add(scope)
        if scope not in scoped_keys:
            # Distinguish "no such fact anywhere" from "that fact is in another
            # scope": the second is the subtler defect and the more useful
            # report, because the key resolves and the authoring still misses.
            elsewhere = any(k == qualifier.fact_key for _, k in scoped_keys)
            findings.append(
                f"{where}: names a fact this scope does not hold"
                + (" (it exists in another scope)" if elsewhere else "")
            )
        findings.extend(
            f"{where}: {v}" for v in applicability_violations(qualifier.applies_when)
        )
    return findings


#: Every direct element type of :class:`RepresentationDraft`, keyed by the field
#: that holds it. An **explicit map guarded by a dataclass-derived change
#: detector**: this literal is maintained by hand, and a test reads
#: ``dataclasses.fields(RepresentationDraft)`` and fails if the two disagree —
#: so a seventh collection added later must appear here or the suite breaks,
#: and a new sibling cannot enter the authority boundary ungated.
#:
#: Stated precisely because an earlier revision of this comment claimed the map
#: was *derived* from the dataclass. It is not; the guarantee comes from the
#: detector, not from derivation.
_DRAFT_ELEMENT_TYPES: Mapping[str, type] = {
    "records": RecordDraft,
    "components": ComponentDraft,
    "prose_bindings": ProseBindingDraft,
    "relationships": RelationshipDraft,
    "references": ReferenceDraft,
    "provenance": ProvenanceClaim,
}


#: The collections a representation payload is made of, derived from the same
#: table the exact-type walker reads. A lift's proof extent is stated over
#: exactly these, so deriving it here rather than restating six strings in
#: ``schema_lift`` is what keeps the proof and the payload from drifting apart
#: the first time a collection is added.
REPRESENTATION_COLLECTIONS: frozenset[str] = frozenset(_DRAFT_ELEMENT_TYPES)


def representation_draft_violations(draft: object) -> list[str]:
    """Exact runtime type of the draft and of every element it holds.

    The closed-structure identity leak, closed at the top-level boundary. A
    subclass of any of these may carry an undeclared meaning-bearing field,
    shadow a declared one, or redefine ``__eq__``/``__hash__``. Validation reads
    them as their base classes and ``representation_payload`` emits only the
    declared base fields, so two drafts asserting *different* authority would
    validate identically, canonicalize to the same bytes, and share one
    projection identity.

    ``isinstance`` is not enough and is deliberately not used: a subclass *is*
    an instance of its base, which is exactly the case being refused. The rule
    is :func:`exact_type_violations`, the same one the fact families,
    applicability structures, and options already use.

    Called **before** any field access, key construction, comprehension, or
    equality/hash-based deduplication downstream — a hostile ``__eq__`` only
    has to be consulted once to collapse two distinct elements into one, and by
    then the finding it should have produced is gone.
    """
    if findings := exact_type_violations(draft, RepresentationDraft, "representation"):
        return findings
    assert isinstance(draft, RepresentationDraft)
    violations: list[str] = []
    for field_name, expected in _DRAFT_ELEMENT_TYPES.items():
        held = getattr(draft, field_name)
        # Exactly ``tuple``, and checked **before** the collection is iterated.
        # ``isinstance`` was the original spelling here and was wrong for the
        # same reason it is wrong everywhere else in this family: a tuple
        # subclass *is* a tuple. It can carry undeclared metadata that
        # ``representation_payload`` never emits — so two drafts asserting
        # different authority canonicalize to identical bytes — and it can
        # override ``__iter__``, so validation and serialization would observe
        # different elements from the same object. Iterating first to find out
        # is exactly the observation being refused.
        if drift := exact_tuple_violations(held, f"representation.{field_name}"):
            violations.extend(drift)
            continue
        for index, element in enumerate(held):
            at = f"representation.{field_name}[{index}]"
            if drift := exact_type_violations(element, expected, at):
                violations.extend(drift)
                continue
            # ...and the containers that element itself declares, before any
            # later pass reads one. ``ProvenanceClaim.target_key`` is the case
            # that makes this belong here rather than only deeper down: it is a
            # *key*, resolved by set membership in ``validate_representation``'s
            # provenance pass, so a subclass overriding ``__hash__`` or
            # ``__eq__`` could match a target it is not (#137 round 11).
            violations.extend(held_container_violations(element, at))
    return violations


def held_structure_violations(draft: RepresentationDraft) -> list[str]:
    """The closed-structure identity leak, closed at every depth below the top.

    The other half of :func:`representation_draft_violations`, which closes the
    leak at the *top-level boundary* — the draft and the six collections it
    holds. Everything nested inside a component is out of that function's reach
    by design, and this one covers exactly that remainder: the facts, the
    options, the qualifiers, the applicabilities, and the cadence.

    **Why the depth split matters here rather than everywhere.** A subclass of a
    closed value object canonicalizes to its declared base's payload — see
    :func:`_declared_type`, and the merged decision behind it: the serializer
    narrows rather than raises, and the exact-type gates refuse the value before
    it can be persisted. That is sound wherever a validator runs first.
    ``accept_proposal`` is the one authority-bearing seam where none does. It
    merges two representations and mints an oracle identity from the result, and
    it has neither a ledger nor a bound corpus, so it cannot call
    :func:`~afterworlds.ingestion.mechanical.validation.validate_representation`.
    Without this, two proposals asserting *different* nested authority would
    merge identically and share one accepted identity.

    Deliberately not a second validator. Every finding here comes from the
    validator that already owns the rule — a fact's own family contract, an
    applicability's closed shape, an option set's exhaustiveness, a qualifier's
    scope, a cadence's boundary — so there is one statement of each rule and
    this is another reader of it.
    """
    # The same admission, because this function keys facts. ``fact_key`` runs
    # ``fact_payload`` -> ``_canonical_value``, which reads a ``StrEnum`` child's
    # ``.value`` — and it does that whether or not the fact's own invariants
    # produced findings, so an unadmitted scalar child executed there (#137
    # round 13). Structural admission is one rule with two readers, as elsewhere
    # in this module: ``declared_meaning_violations`` runs it too, and this
    # function is also called on its own at the merge seam.
    if unadmitted := structural_admission_violations(draft):
        return unadmitted

    findings: list[str] = []
    for component in draft.components:
        # Parent admission, before this function reads a single field. In
        # production ``representation_draft_violations`` has already refused a
        # subclassed component and returned — but this function is exported and
        # called on its own, and an ordering rule that holds only when some
        # other caller ran first is not the rule (#137 round 12). The refusal
        # belongs to the top-level gate, so nothing is reported here.
        if type(component) is not ComponentDraft:
            continue
        tag = f"component {component.record_key}/{component.semantic_key}"
        # **Containers before contents.** A component's three collections are
        # iterated to build ``scopes`` below and are handed to
        # ``option_set_violations`` and ``fact_qualifier_violations`` already
        # unpacked, so neither of those can be the place this is checked — by
        # then the caller has read them. A subclass here would smuggle state no
        # payload emits, or answer ``__iter__`` with contents that disagree with
        # what the serializer writes (#137 round 11).
        if container := [
            v
            for field, held in (
                ("facts", component.facts),
                ("options", component.options),
                ("fact_qualifiers", component.fact_qualifiers),
            )
            for v in exact_tuple_violations(held, f"{tag}: {field}")
        ]:
            findings.extend(container)
            continue

        # Every container this component holds, at every depth, before any
        # reader touches one. Several functions read a component's facts — the
        # fact invariants, ``option_set_violations``' arm signatures,
        # ``fact_qualifier_violations``' scoped keys — and a container refused by
        # one but reached by another has still been iterated. So the whole
        # component is scanned first and skipped entirely if anything here is
        # not an exact tuple. The per-field checks in the individual validators
        # stay: they own the rule when called directly.
        containers = [
            v
            for o in component.options
            if type(o) is ComponentOption
            for v in exact_tuple_violations(
                o.facts, f"{tag} option {o.semantic_key}: facts"
            )
        ]
        for scope_tag, held in [
            (tag, component.facts),
            *(
                (f"{tag} option {o.semantic_key}", o.facts)
                for o in component.options
                if type(o) is ComponentOption
                and type(o.facts) is tuple  # already reported above otherwise
            ),
        ]:
            for index, fact in enumerate(held):
                containers.extend(
                    held_container_violations(fact, f"{scope_tag}: facts[{index}]")
                )
        for owner_tag, applies in (
            (tag, component.applies_when),
            *(
                (f"{tag} option {o.semantic_key}", o.applies_when)
                for o in component.options
                if type(o) is ComponentOption
            ),
            *(
                (f"{tag} qualifier {index}", q.applies_when)
                for index, q in enumerate(component.fact_qualifiers)
                if type(q) is FactQualifier
            ),
        ):
            if applies is not None:
                containers.extend(
                    held_container_violations(applies, f"{owner_tag}: applies_when")
                )
        if containers:
            findings.extend(containers)
            continue

        scopes: list[tuple[str, Sequence[object], object]] = [
            (tag, component.facts, component.applies_when)
        ]
        scopes.extend(
            (f"{tag} option {o.semantic_key}", o.facts, o.applies_when)
            for o in component.options
            # An option that is not exactly ``ComponentOption`` is
            # ``option_set_violations``' finding below; reading its fields here
            # first would report the subclass as its contents instead.
            if type(o) is ComponentOption
        )

        for scope_tag, facts, applies_when in scopes:
            for held_fact in facts:
                findings.extend(
                    f"{scope_tag}: {v}"
                    for v in fact_invariant_violations(cast(Any, held_fact))
                )
            if applies_when is not None:
                findings.extend(
                    f"{scope_tag}: {v}"
                    for v in applicability_violations(cast(Any, applies_when))
                )
        findings.extend(
            f"{v}"
            for v in option_set_violations(component.facts, component.options, tag)
        )
        findings.extend(
            f"{v}"
            for v in fact_qualifier_violations(
                component.facts, component.options, component.fact_qualifiers, tag
            )
        )
        if component.recurs is not None:
            findings.extend(
                f"{tag}: {v}"
                for v in recurrence_violations(cast(Any, component.recurs))
            )

    # ``target_key`` is the one audited container that is a *key* rather than a
    # collection. ``representation_draft_violations`` states the same rule at the
    # top-level boundary, which is what protects ``validate_representation``'s
    # provenance pass; this is the second reader of it, so that a caller reaching
    # only this function — ``accept_proposal``'s merge seam does call both — is
    # not left depending on the other having run.
    for index, claim in enumerate(draft.provenance):
        if type(claim) is not ProvenanceClaim:
            continue
        findings.extend(
            exact_tuple_violations(claim.target_key, f"provenance[{index}]: target_key")
        )
    return findings


def _declared_field_types(cls: type) -> Mapping[str, object]:
    """Resolved annotations for one declared authority dataclass, cached.

    ``from __future__ import annotations`` makes ``field.type`` a string, so the
    declared contract has to be resolved before it can be compared against a
    runtime value. Resolved once per class: the annotation set is fixed at import
    and the admission gate walks the whole graph on every validation.
    """
    if cls not in _DECLARED_FIELD_TYPES:
        hints = get_type_hints(cls, vars(sys.modules[cls.__module__]))
        _DECLARED_FIELD_TYPES[cls] = {
            f.name: hints[f.name] for f in fields(cls) if f.name in hints
        }
    return _DECLARED_FIELD_TYPES[cls]


_DECLARED_FIELD_TYPES: dict[type, Mapping[str, object]] = {}


def _admit(value: object, declared: object, path: str) -> list[str]:
    """Admit one value against the type its field declares. Shape only.

    **Field-relative, and that is the whole point.** A global set of admitted
    runtime classes is not enough for a scalar child: ``ActionCost`` and
    ``DamageType`` are both legitimate closed vocabularies, and
    ``ActionEconomyFact(cost=DamageType.FIRE)`` is still structurally wrong. The
    question this answers is never "is this a known type" but "is this the type
    *this field* declares" (#137 round 13).

    ``type(x) is cls`` rather than ``isinstance``. For the enums the two coincide
    — Python forbids subclassing an enum that has members — but for the closed
    dataclasses they do not, and one rule reading the same way everywhere is
    worth more than an exception that has to be re-derived. Do not "tighten" the
    enum case into something else on the strength of that coincidence.

    This gate owns **shape**, never meaning. Whether an admitted value is *legal*
    under a declared schema is :func:`post_schema_3_violations`' question, and
    whether it satisfies its family's contract is the owning validator's. Both
    may assume admitted structure because this ran first.
    """
    origin = get_origin(declared)
    if origin in (Union, UnionType):
        options = [a for a in get_args(declared) if a is not type(None)]
        if value is None:
            return (
                []
                if len(options) < len(get_args(declared))
                else _refuse(value, declared, path)
            )
        # A closed union of declared classes — the fact union is the one that
        # matters. Exact membership, then the member's own fields if it has any.
        for option in options:
            # An optional sequence (schema 20's ``for_weapons``): the tuple rule.
            if get_origin(option) is tuple and type(value) is tuple:
                return _admit(value, option, path)
            if type(value) is option:
                return (
                    _admit_declared_object(value, path) if is_dataclass(option) else []
                )
        return _refuse(value, declared, path)
    if origin is tuple:
        # The container before its members, on the round-11 rule and through the
        # same helper, so this cannot drift from it.
        if drift := exact_tuple_violations(value, path):
            return drift
        element, *rest = get_args(declared) or (object,)
        if rest[:1] != [Ellipsis]:
            element = object
        return [
            v
            for index, item in enumerate(cast("tuple[object, ...]", value))
            for v in _admit(item, element, f"{path}[{index}]")
        ]
    if isinstance(declared, type):
        if declared is object:
            return []
        if type(value) is not declared:
            return _refuse(value, declared, path)
        if is_dataclass(declared):
            return _admit_declared_object(value, path)
        return []
    # An annotation this gate does not model. Nothing is claimed about it here;
    # the owning validator still checks it. Recorded rather than silently passed
    # by ``test_the_admission_gate_models_every_declared_annotation``.
    return []


def _admit_declared_object(value: object, path: str) -> list[str]:
    """Every declared field of one already-exact authority object."""
    return [
        v
        for name, declared in _declared_field_types(type(value)).items()
        for v in _admit(
            getattr(value, name), declared, f"{path}.{name}" if path else name
        )
    ]


def _refuse(value: object, declared: object, path: str) -> list[str]:
    """The refusal. Declared contract and runtime type name, never the value."""
    return [f"{path} must be {_name_of(declared)}, got {type(value).__name__}"]


def _name_of(declared: object) -> str:
    if isinstance(declared, type):
        return declared.__name__
    if get_origin(declared) in (Union, UnionType):
        args = get_args(declared)
        # The closed fact union by its declared alias. Listing its members would
        # make every refusal a wall of thirty-seven class names, and the alias is
        # what the contract actually calls this.
        if frozenset(a for a in args if a is not type(None)) == frozenset(
            _FACT_TYPES.values()
        ):
            return "MechanicalFact" + (" | None" if type(None) in args else "")
        return " | ".join(_name_of(a) if a is not type(None) else "None" for a in args)
    if get_origin(declared) is tuple:
        args = get_args(declared)
        return f"tuple[{_name_of(args[0])}, ...]" if args else "tuple"
    return str(declared)


def structural_admission_violations(draft: object) -> list[str]:
    """The whole authority graph's runtime shape, admitted before it is read.

    The completion of the ordering rule round 12 stated:

        parent exact runtime type -> held-container exact runtime type ->
        child exact runtime type -> semantic observation

    Round 12 closed the first two steps. The third was still open for scalar
    children and sequence members: ``_collect_post_schema_3`` reached a
    ``StrEnum`` leaf and read ``.value``, and reached a sequence and iterated it,
    before any owner validator had admitted either. An undeclared hostile
    vocabulary member therefore executed instead of being refused (#137 round 13).

    **Schema-version legality does not own structural admission.** This runs to
    completion first, and a graph with any finding here never enters
    :func:`post_schema_3_violations` at all — so that function stays what it is,
    a question about *already-admitted* meaning, rather than accumulating type
    cases until it becomes a second recursive validator.

    Two layers, one rule:

    * :func:`representation_draft_violations` — the draft, the six collections'
      exact ``tuple`` type, and each element's exact type (rounds 10-12);
    * the field-relative walk below, which is what round 10-12's global
      class-admission could not do. ``ActionCost`` and ``DamageType`` are both
      legitimate closed vocabularies, so admitting a value because its class is
      *known* would still have let ``ActionEconomyFact(cost=DamageType.FIRE)``
      reach the legality walker.

    The corpus/ledger-free validators already cover most of this surface, and
    the overlap is deliberate — one rule with two readers, as elsewhere in this
    module. They do not cover all of it: ``RecordDraft.kind``,
    ``RelationshipDraft.kind``, ``ComponentDraft.handling``,
    ``ProvenanceClaim.target_kind`` and ``ProvenanceClaim.role`` are structurally
    checked only by ``validate_representation``, which needs a ledger and a bound
    corpus and so cannot run at these seams. That gap is why this is a gate of
    its own rather than a reordering of existing calls.
    """
    if findings := representation_draft_violations(draft):
        return findings
    return _admit_declared_object(draft, "")


def option_set_violations(
    facts: tuple[MechanicalFact, ...],
    options: tuple[ComponentOption, ...],
    tag: str,
) -> list[str]:
    """Violations of one component's exhaustive actor-choice contract.

    Stated over ``(facts, options)`` rather than over a whole
    :class:`ComponentDraft` so the *same* rule governs both places a component's
    content can be authored: the build-time representation, and an
    override-supplied complete component patch. A runtime patch layer restating
    these rules would be a looser second copy of the schema, and the two would
    drift.

    Everything rejected here is a shape that would read as something else: a
    conjunction wearing a choice's clothes, a choice with nothing to choose
    between, or two options a consumer could not tell apart.
    """
    findings: list[str] = []
    if not options:
        return findings

    if facts:
        # A component is a conjunction or a choice. Both at once has no single
        # reading: are the direct facts always true, or only alongside the
        # chosen option? The source never states that shape, so it is refused
        # rather than given an invented meaning.
        findings.append(
            f"{tag}: states both direct facts and an actor choice; a component "
            "is a conjunction or a choice, never both"
        )
    if len(options) < 2:
        findings.append(
            f"{tag}: actor choice with {len(options)} option; a choice "
            "of one is a plain component misdescribed"
        )

    seen_keys: set[str] = set()
    seen_facts: set[tuple[str, ...]] = set()
    for option in options:
        otag = f"{tag} option {option.semantic_key}"
        # Exactly this closed type. Same family as the applicability
        # structures: an option subclass could carry a meaning-bearing field
        # that no payload emits, so two options asserting different authority
        # would persist and canonicalize identically — and a redefined
        # ``__eq__`` could evade the duplicate checks immediately below.
        if drift := exact_type_violations(option, ComponentOption, otag):
            findings.extend(drift)
            continue
        if not option.semantic_key.strip():
            findings.append(f"{tag}: option with a blank semantic key")
        elif option.semantic_key in seen_keys:
            # Keys address an option's facts for provenance and for override
            # targeting; two options sharing one would make both unaddressable.
            findings.append(f"{tag}: duplicate option key {option.semantic_key!r}")
        seen_keys.add(option.semantic_key)

        if not option.facts:
            findings.append(f"{otag}: option states no typed facts")
        try:
            signature = tuple(sorted(fact_key(f) for f in option.facts))
        except UnknownFactFamilyError:
            signature = ()
        if signature and signature in seen_facts:
            findings.append(f"{tag}: two options state the same typed facts")
        seen_facts.add(signature)

        if option.applies_when is not None:
            findings.extend(
                f"{otag}: {v}" for v in applicability_violations(option.applies_when)
            )
    return findings


@dataclass(frozen=True)
class _Invariant:
    """One intrinsic validation rule, named the way the wire names things.

    ``locus`` is a serialized identifier and never a Python name: a fact family
    discriminator (``fact:ability_check``), an applicability kind
    (``applicability:elapsed_duration``), or — for a nested value object, which
    carries no tag at all — its sorted wire field set (``shape:...``). The same
    reasoning ``introduction_manifest`` uses for vocabularies: a payload cannot
    show a class name, so identity may not depend on one.
    """

    #: A stable semantic identity for the rule itself. Two independent rules can
    #: constrain the same field — a scaling threshold's range and a scaling
    #: increment's exclusivity both live on ``fact:scaling`` — so ``(locus,
    #: field)`` is not an identity and cannot key a witness (#137 round 7).
    id: str
    locus: str
    field: str
    rule: str


def _shape_locus(cls: type) -> str:
    """A tagless nested value object, identified by the keys it serializes.

    Two structurally identical value objects render identically here, which is
    the same answer ``representation_schema_payload`` already gives for two
    vocabularies admitting the same values — and correct for the same reason:
    nothing reading a payload could tell them apart either.
    """
    return "shape:" + "+".join(sorted(f.name for f in fields(cls)))


#: The intrinsic validation contract, carried inside the schema identity.
#:
#: **Scope, stated once so the declaration stays stable.** Every intrinsic
#: invariant a schema-4 addition settled and this module's validators enforce,
#: plus the shared value-object rules those additions delegate to. Where an
#: addition joined a rule that already existed, the rule's *full* extent is
#: declared — a declaration naming half of a shared rule would be false about
#: the other half.
#:
#: Deliberately excluded, and neither is an oversight:
#:
#: * **Schema-3-era rules this succession did not touch** — a flat damage
#:   amount's minimum, an armour class's floor, a multiplier's minimum. Declaring
#:   them would make this manifest churn on edits that have nothing to do with
#:   schema 4, and a churning identity re-mints authority for no reason.
#: * **Relational rules** — provenance closure, reference resolution, obligation
#:   reconciliation. Those are not properties of a serialized value; they are
#:   checked against the corpus and the rest of the draft, and this manifest
#:   describes the grammar, not the world it is checked against.
#: The schema-19 invariant manifest rows: exactly the rules the two tables
#: above enforce, plus the weapon-property additions, each demonstrated in both
#: directions by ``test_schema_4_invariant_closure``.
_SCHEMA_19_INVARIANTS: tuple[_Invariant, ...] = (
    _Invariant(
        id="creature_attack.bonus.exactly-one-unless-automatic-hit",
        locus="fact:creature_attack",
        field="attack_bonus+attack_bonus_formula",
        rule="exactly one of a printed bonus and a bonus formula; at most one for an "
        "automatic hit",
    ),
    _Invariant(
        id="creature_save_effect.dc.exactly-one",
        locus="fact:creature_save_effect",
        field="dc+dc_formula",
        rule="exactly one of a printed DC and a DC formula",
    ),
    _Invariant(
        id="creature_defense_parameterized.armor-class.exactly-one",
        locus="fact:creature_defense_parameterized",
        field="armor_class+armor_class_formula",
        rule="exactly one of a fixed Armor Class and an Armor Class formula",
    ),
    _Invariant(
        id="clause_timed_condition.duration.exactly-one",
        locus="fact:clause_timed_condition",
        field="duration_turn+duration_span",
        rule="exactly one of a turn-edge duration and an elapsed duration",
    ),
    _Invariant(
        id="clause_roll_modifier.effects-or-ability-based.exactly-one",
        locus="fact:clause_roll_modifier",
        field="effects+ability_based",
        rule="exactly one of accepted roll modifiers and an ability-based D20 Test "
        "modifier",
    ),
    _Invariant(
        id="skill_proficiency_choice.from.at-most-one",
        locus="fact:skill_proficiency_choice",
        field="from_skills+from_reference",
        rule="a printed skill list or a referenced list, never both",
    ),
    _Invariant(
        id="multiclass_skill_proficiency_choice.from.at-most-one",
        locus="fact:multiclass_skill_proficiency_choice",
        field="from_skills+from_reference",
        rule="a printed skill list or a referenced list, never both",
    ),
    _Invariant(
        id="damage_term.type.exactly-one",
        locus=_shape_locus(DamageTerm),
        field="damage_type+damage_type_by_choice",
        rule="exactly one of a printed damage type and a damage-type choice",
    ),
    _Invariant(
        id="multiattack_part.count.exactly-one",
        locus=_shape_locus(MultiattackPart),
        field="count+count_formula",
        rule="exactly one of a printed count and a count formula",
    ),
    _Invariant(
        id="multiattack_part.selection.exactly-one",
        locus=_shape_locus(MultiattackPart),
        field="attack+any_of+uses_one_of",
        rule="exactly one of a named attack, a choice of attacks and a choice of uses",
    ),
    _Invariant(
        id="multiattack_replacement.replaces.exactly-one",
        locus=_shape_locus(MultiattackReplacement),
        field="replaces+replaces_attack+replaces_any",
        rule="exactly one of a count, a named attack and any attack",
    ),
    _Invariant(
        id="save_targets.origin.at-most-one",
        locus=_shape_locus(SaveTargets),
        field="origin+origin_point_within_ft",
        rule="an area anchored on the source or at a chosen point, never both",
    ),
    _Invariant(
        id="tool_selector.exactly-one",
        locus=_shape_locus(ToolSelector),
        field="tool_variants_of+tool_category+any_tool_entry",
        rule="exactly one of a tool's variants, a tool category and any tool",
    ),
    _Invariant(
        id="forced_move.distance.exactly-one",
        locus=_shape_locus(ForcedMove),
        field="distance_ft+distance_ft_up_to",
        rule="exactly one of an exact distance and an up-to distance",
    ),
    _Invariant(
        id="parameterized_hit_points.basis.exactly-one",
        locus=_shape_locus(ParameterizedHitPoints),
        field="per_spell_level+per_spell_level_above+by_size+half_of+base",
        rule="exactly one basis, with a base exactly when the basis scales by level",
    ),
    _Invariant(
        id="weapon_property.ammunition.ammunition-only",
        locus="fact:weapon_property",
        field="ammunition+ammunition_range_normal_feet+ammunition_range_long_feet",
        rule="stated together, exactly for the ammunition property",
    ),
    _Invariant(
        id="weapon_property.unless.two-handed-only",
        locus="fact:weapon_property",
        field="unless",
        rule="stated only for the two-handed property",
    ),
    _Invariant(
        id="nested-value-object.accepted-rules",
        locus="fields:nested-value-objects",
        field="dice|fraction",
        rule="a nested dice expression or rational number is held to its accepted "
        "rules (at least one die; a positive denominator, a non-negative numerator)",
    ),
    *_int_domain_rows(),
    # Schema 20 (CRD Issue 15c C7).
    _Invariant(
        id="ammunition_supply.for_weapons.non-empty-distinct-sorted",
        locus="fact:ammunition_supply",
        field="for_weapons",
        rule="when stated, non-empty, distinct and sorted by record and component "
        "key, so one narrowing has one fact key",
    ),
    # Schema 21 (CRD Issue 15c C8).
    _Invariant(
        id="creature_type.type.exactly-one-of-type-or-choice",
        locus="fact:creature_type",
        field="type|type_choice",
        rule="exactly one of: type stated and type_choice empty; type null and "
        "type_choice at least two types, distinct and sorted",
    ),
    _Invariant(
        id="summoned_creature_type.type_choice.at-least-two-distinct-sorted",
        locus="fact:summoned_creature_type",
        field="type_choice|instead_of",
        rule="at least two types, distinct and sorted, none of them instead_of",
    ),
    _Invariant(
        id="summoned_creature_type.forms.non-empty-distinct-sorted",
        locus="fact:summoned_creature_type",
        field="forms",
        rule="non-empty, distinct and sorted by record and component key",
    ),
    # Schema 23 (#211 M2b3c, raw candidate C10).
    _Invariant(
        id="creature_speed.hover.fly-only",
        locus="fact:creature_speed",
        field="hover",
        rule="stated only on a fly speed: the creature doesn't fall when Prone "
        "or at Speed 0",
    ),
    _Invariant(
        id="creature_speed.condition.at-most-one",
        locus="fact:creature_speed",
        field="form+variant+minimum_spell_level+gamemaster_choice",
        rule="at most one condition on when the speed applies; none is the true "
        "form, which always applies",
    ),
    _Invariant(
        id="creature_speed.minimum_spell_level.spell-level",
        locus="fact:creature_speed",
        field="minimum_spell_level",
        rule="a spell level, 1 to 9",
    ),
    _Invariant(
        id="creature_speed.form+variant.lowercase-name",
        locus="fact:creature_speed",
        field="form+variant",
        rule="a non-empty lowercase name without surrounding whitespace",
    ),
    # Schema 24 (CRD Issue 15d C11).
    _Invariant(
        id="creature_initiative.modifier+score.both-or-neither",
        locus="fact:creature_initiative",
        field="modifier+score",
        rule="both printed totals or neither; neither states that the stat block "
        "prints no Initiative entry",
    ),
    _Invariant(
        id="created_creature_turn.branches.shared-count-only",
        locus="fact:created_creature_turn",
        field="controlled_while_ridden+independent_after_incapacitated_creator",
        rule="a printed branch is stated only with shares_creator_count; the "
        "Incapacitated branch governs over the ridden one",
    ),
    # Schema 25 (CRD Issue 15d C13).
    _Invariant(
        id="hit_point_maximum_increase.modifier.per-modifier-point-only",
        locus="fact:hit_point_maximum_increase",
        field="per+modifier",
        rule="modifier names the ability exactly when per is "
        "level_attained_per_modifier_point",
    ),
    _Invariant(
        id="hit_point_maximum_increase.class_key.level-gained-only",
        locus="fact:hit_point_maximum_increase",
        field="per+class_key",
        rule="class_key restricts the levels counted and is stated only with "
        "level_gained",
    ),
    # Schema 22 (CRD Issue 15b C9).
    _Invariant(
        id="creature_skills.skills.distinct-sorted-by-skill",
        locus="fact:creature_skills",
        field="skills",
        rule="distinct by skill and sorted by skill value; empty states that the "
        "stat block prints no skills entry",
    ),
    _Invariant(
        id="creature_skills.skills.usual-ability",
        locus="fact:creature_skills",
        field="skills",
        rule="each item's ability is its skill's usual ability (SKILL_ABILITY): the "
        "printed total is for that pairing only",
    ),
)


_INVARIANTS: tuple[_Invariant, ...] = (
    # The shared numeric shape every rational-valued field delegates to.
    _Invariant(
        locus=_shape_locus(Rational),
        id="rational.numerator.not-below-zero",
        field="numerator",
        rule="an integer, never below zero",
    ),
    _Invariant(
        locus=_shape_locus(Rational),
        id="rational.denominator.at-least-one",
        field="denominator",
        rule="an integer of at least one",
    ),
    # The shared roll shape H-11's alternatives are made of.
    _Invariant(
        locus=_shape_locus(RollSpec),
        id="roll.skill.governing-ability-agrees",
        field="skill",
        rule="a skill whose printed governing ability equals this roll's ability",
    ),
    # Schema 5: the context half of the same axis, on both structures that
    # carry a skill, so neither can admit a combination the other refuses.
    _Invariant(
        locus=_shape_locus(RollSpec),
        id="roll.skill.ability-check-only",
        field="skill+context",
        rule=(
            "stated only for an ability check; a saving throw, an attack roll, "
            "Initiative and the D20 Test umbrella carry no skill"
        ),
    ),
    # H-1 recurrence.
    _Invariant(
        locus=_shape_locus(Recurrence),
        id="recurrence.whose.turn-boundary-only",
        field="whose",
        rule="stated exactly for a turn boundary, and never for another boundary",
    ),
    # H-3 size-keyed quantity.
    _Invariant(
        id="size_keyed_quantity.values.one-row-per-size-in-order",
        locus="fact:size_keyed_quantity",
        field="values",
        rule=(
            "at least one row, each creature size at most once, in creature-size "
            "declaration order rather than authoring order"
        ),
    ),
    # Schema 5 consumption band, replacing schema 4's single-sided fraction:
    # the kind ranges over one closed band, and the rules that make a band name
    # a real set of shares are part of the contract that replaced it.
    _Invariant(
        id="consumption_band.bounds.names-a-real-share-set",
        locus=_shape_locus(ConsumptionBand),
        field="lower+upper",
        rule=(
            "at least one bound is stated; an inclusivity is stated only for a "
            "bound that exists; a lower bound never exceeds its upper; and two "
            "equal bounds are both inclusive, so a band always names at least "
            "one share"
        ),
    ),
    _Invariant(
        id="consumption_band.bounds.shared-rational-rules",
        locus=_shape_locus(ConsumptionBand),
        field="lower+upper",
        rule="rational shares, held to the shared rational rules",
    ),
    _Invariant(
        id="consumption_band.sustained.amount-and-unit-together",
        locus=_shape_locus(ConsumptionBand),
        field="sustained_at_least",
        rule=(
            "a sustained duration states both an amount and a unit, or neither, "
            "and the amount is at least one"
        ),
    ),
    # Schema 7. The kind ranges over one closed threshold, and the rules that
    # make a threshold name a real printed casting time are part of that
    # contract rather than beside it.
    _Invariant(
        id="casting_time_threshold.at_least_amount.states-a-duration",
        locus=_shape_locus(CastingTimeThreshold),
        field="at_least_amount",
        rule=(
            "an integer of at least one, so a threshold never reaches every "
            "timed casting"
        ),
    ),
    _Invariant(
        id="casting_time_threshold.at_least_unit.calendar-units-only",
        locus=_shape_locus(CastingTimeThreshold),
        field="at_least_unit",
        rule=(
            "a second, minute, hour or day — never a round or a turn, which are "
            "cadences of the initiative cycle rather than units a printed "
            "casting time is measured in"
        ),
    ),
    _Invariant(
        id="quantity_threshold.value.not-below-zero",
        locus="applicability:quantity_threshold",
        field="value",
        rule="an integer count, never below zero",
    ),
    _Invariant(
        id="elapsed_duration.value.not-below-zero",
        locus="applicability:elapsed_duration",
        field="value",
        rule="an integer count, never below zero",
    ),
    # H-10 and H-12 add kinds; the rule they join is the closed field matrix.
    _Invariant(
        id="applicability.kind.closed-field-matrix",
        locus="applicability",
        field="kind",
        rule=(
            "the kind determines the populated field set exactly: every field it "
            "ranges over is stated, and no other field is"
        ),
    ),
    # H-5 cause-scoped condition levels.
    _Invariant(
        id="condition_level.cumulative.accrual-only",
        locus="fact:condition_level",
        field="cumulative",
        rule="stated only for an accrual",
    ),
    # H-6 removal restriction.
    _Invariant(
        id="condition_removal_restriction.cause_scoped.always",
        locus="fact:condition_removal_restriction",
        field="cause_scoped",
        rule=(
            "always true; unscoped, the restriction would reach levels this "
            "record never caused"
        ),
    ),
    # H-7 distance-fallen scaling.
    _Invariant(
        id="scaling.threshold.not-below-zero",
        locus="fact:scaling",
        field="threshold",
        rule="an integer, never below zero",
    ),
    # H-7 again, one invariant at a time rather than one addition at a time:
    # distance-fallen scaling states *"1d6 for every 10 feet"*, so the rule that
    # makes that increment mandatory and exclusive is part of the contract H-7
    # joined, and was omitted when the addition was declared by its threshold
    # alone (#137 round 7).
    _Invariant(
        id="scaling.increment.exactly-one",
        locus="fact:scaling",
        field="amount+dice_amount",
        rule=(
            "scaling other than effective_spell_level states exactly one of a "
            "dice increment or a flat amount"
        ),
    ),
    # H-9 maximum damage dice.
    _Invariant(
        id="damage.maximum_dice.caps-a-stated-expression",
        locus="fact:damage",
        field="maximum_dice",
        rule=(
            "caps a stated dice expression, and is never below the count that "
            "expression already states"
        ),
    ),
    # H-11 check alternatives.
    _Invariant(
        id="ability_check.alternatives.complete-closed-choice",
        locus="fact:ability_check",
        field="alternatives",
        rule=(
            "empty, or the complete closed choice: at least two unique members in "
            "canonical order, every member rolled as an ability check, and this "
            "fact's own ability and skill named exactly once"
        ),
    ),
    # H-13 damage modification.
    _Invariant(
        id="damage_modification.factor.positive-and-not-one",
        locus="fact:damage_modification",
        field="factor",
        rule=(
            "a positive rational other than one, whose side of one agrees with "
            "the stated direction"
        ),
    ),
    # H-15 ability-modifier-derived quantity.
    _Invariant(
        id="derived_quantity.floor.amount-and-unit-together",
        locus="fact:derived_quantity",
        field="floor_amount",
        rule="a floor states both an amount and a unit, or neither",
    ),
    # Schema 5, requirement 1: the roll a DC source states.
    _Invariant(
        id="ability_check.context.dc-bearing-roll-only",
        locus="fact:ability_check",
        field="context",
        rule=(
            "an ability check or a saving throw, never an attack roll, "
            "Initiative, or the D20 Test umbrella, none of which names one roll "
            "a difficulty could be stated for"
        ),
    ),
    _Invariant(
        id="ability_check.skill.ability-check-only",
        locus="fact:ability_check",
        field="skill+context",
        rule=(
            "stated only for an ability check; a saving throw adds save "
            "proficiency rather than a skill"
        ),
    ),
    _Invariant(
        id="ability_check.context.alternatives-are-checks",
        locus="fact:ability_check",
        field="context+alternatives",
        rule=(
            "a fact offering alternatives is itself rolled as an ability check, "
            "as every alternative already must be; one DC does not govern two "
            "kinds of roll"
        ),
    ),
    # Schema 5, requirement 3: one reading for a distance-scaled damage.
    _Invariant(
        id="damage.per.repeats-a-dice-expression",
        locus="fact:damage",
        field="per",
        rule=(
            "an interval repeats a stated dice expression, so a damage stating "
            "one states dice rather than a flat amount"
        ),
    ),
    _Invariant(
        id="damage_interval.basis.distance-only",
        locus=_shape_locus(DamageInterval),
        field="basis",
        rule=(
            "a distance the interval can be measured over, and an interval of "
            "at least one unit"
        ),
    ),
    _Invariant(
        id="scaling.basis.no-distance-fallen",
        locus="fact:scaling",
        field="basis",
        rule=(
            "never distance_fallen: a distance-scaled damage is stated as the "
            "damage's own interval, because a scaling beside a damage cannot say "
            "whether the damage is the increment or a base it adds to"
        ),
    ),
    # Schema 5, requirement 2: a component's damage composition is stated once.
    _Invariant(
        id="component.roll_outcome.one-established-roll-in-scope",
        locus="component",
        field="applies_when+fact_qualifiers",
        rule=(
            "a roll-outcome condition answers to exactly one roll called for in "
            "its own scope; none makes it an outcome of nothing, and more than "
            "one leaves which roll unstated"
        ),
    ),
    _Invariant(
        id="component.damage.interval-excludes-damage-scaling",
        locus="component",
        field="facts",
        rule=(
            "a component holding a damage with a stated interval holds no "
            "damage-effect scaling, so the damage is never both dealt per "
            "interval and increased beside itself"
        ),
    ),
    # -----------------------------------------------------------------------
    # Schema 6, batch ``actions-1``. Same scope rule as above: every intrinsic
    # invariant this succession settled, plus the full extent of a shared rule
    # it joined — the turn-boundary rule gained an actor clause because schema 6
    # widened the vocabulary that clause ranges over, so the clause is declared
    # on both shapes that hold it rather than on the one that forced it.
    # -----------------------------------------------------------------------
    _Invariant(
        id="action_allowance.axis.exactly-one",
        locus="fact:action_allowance",
        field="cost+activity",
        rule=(
            "exactly one of an action-economy slot or a granted activity; the "
            "two vocabularies are disjoint, and stating both or neither names "
            "no allowance"
        ),
    ),
    _Invariant(
        id="action_allowance.count.at-least-one",
        locus="fact:action_allowance",
        field="count",
        rule=(
            "an integer of at least one; the absence of a grant is the absence "
            "of this fact, not a fact granting none"
        ),
    ),
    _Invariant(
        id="effect_duration.whose.turn-boundary-only",
        locus="fact:effect_duration",
        field="whose",
        rule="stated exactly for a turn boundary, and never for another boundary",
    ),
    _Invariant(
        id="effect_duration.whose.subject-polarity-only",
        locus="fact:effect_duration",
        field="whose",
        rule=(
            "the subject's own turn or that of whoever acts against the "
            "subject; an ally's turn is a clock this axis cannot address"
        ),
    ),
    _Invariant(
        id="recurrence.whose.subject-polarity-only",
        locus=_shape_locus(Recurrence),
        field="whose",
        rule=(
            "the subject's own turn or that of whoever acts against the "
            "subject; an ally's turn is a clock this axis cannot address"
        ),
    ),
    _Invariant(
        id="retry_restriction.amount.at-least-one",
        locus="fact:retry_restriction",
        field="amount",
        rule="an integer of at least one; a wait of none bars nothing",
    ),
    _Invariant(
        id="recurring_action_requirement.per.turn-scale-cadence",
        locus="fact:recurring_action_requirement",
        field="per",
        rule=(
            "a turn or a round; an action is taken inside a turn, so a longer "
            "unit states no schedule an actor could meet"
        ),
    ),
    _Invariant(
        id="recurring_action_requirement.cost.names-a-real-slot",
        locus="fact:recurring_action_requirement",
        field="cost",
        rule=(
            "never none or special: an obligation to spend a slot the "
            "vocabulary does not name, or no slot at all, requires nothing"
        ),
    ),
    _Invariant(
        id="activation_cost_eligibility.cost.names-a-real-threshold",
        locus="fact:activation_cost_eligibility",
        field="cost",
        rule=(
            "never none or special: eligibility is a threshold a thing meets, "
            "and neither of those names one"
        ),
    ),
    _Invariant(
        id="ability_check.ability.absence-states-neither-skill-nor-alternatives",
        locus="fact:ability_check",
        field="ability+skill+alternatives",
        rule=(
            "a fact stating no ability states no skill and offers no "
            "alternatives; both are pairings with an ability that is not there"
        ),
    ),
    _Invariant(
        id="ability_check.dc_value.kinds-that-carry-a-number",
        locus="fact:ability_check",
        field="dc_kind+dc_value",
        rule=(
            "a fixed DC and a two-sided DC each state a value; every other "
            "source states none, because the number comes from the source it "
            "names rather than from the fact"
        ),
    ),
    _Invariant(
        id="ability_check.dc_ability.two-sided-dc-only",
        locus="fact:ability_check",
        field="dc_kind+dc_ability",
        rule=(
            "stated exactly for a DC that is the higher of a fixed value and a "
            "target's ability score, whose second half it names"
        ),
    ),
    _Invariant(
        id="ability_check.against_subject.recorded-total-only",
        locus="fact:ability_check",
        field="dc_kind+against_subject",
        rule=(
            "stated only for a DC recorded from an earlier check total, the "
            "one source that states a DC for a roll made by someone else"
        ),
    ),
    _Invariant(
        id="any_of.terms.flat-and-canonically-ordered",
        locus="applicability:any_of",
        field="any_of_terms",
        rule=(
            "a flat set: no term is itself a disjunction, each is a valid "
            "applicability on its own, none repeats another, and the set is "
            "held in canonical order rather than authoring order"
        ),
    ),
    _Invariant(
        id="any_of.terms.at-least-two",
        locus="applicability:any_of",
        field="any_of_terms",
        rule=(
            "at least two terms; a disjunction of one is a plain applicability "
            "misdescribed"
        ),
    ),
    # -----------------------------------------------------------------------
    # Schema 9, batch ``areas-of-effect-1``. Same scope rule as above. Three of
    # the seven new families carry an intrinsic rule beyond the enum domain
    # their wire shape already reflects, and each of those rules is declared
    # separately from the others it shares a field with: emptiness and
    # repetition are different claims about a sequence, refused by different
    # branches with different messages, so a witness for one is no witness for
    # the other. The remaining four families add no row — what they admit is
    # exactly their vocabularies, which the payload already states.
    # -----------------------------------------------------------------------
    _Invariant(
        id="area_origin.placement.requires-a-stated-extent",
        locus="fact:area_origin",
        field="extent+placement",
        rule=(
            "a stated placement states an extent beside it; the source prints "
            "where a point of origin sits inside the clause that states what "
            "extends from it, so a placement without one qualifies nothing"
        ),
    ),
    _Invariant(
        id="area_dimension_requirement.dimensions.at-least-one",
        locus="fact:area_dimension_requirement",
        field="dimensions",
        rule=(
            "at least one parameter; every parameter clause in this class "
            "names one the creating effect must specify, and requiring none is "
            "the absence of this fact rather than a fact requiring nothing"
        ),
    ),
    _Invariant(
        id="area_dimension_requirement.dimensions.no-repeats",
        locus="fact:area_dimension_requirement",
        field="dimensions",
        rule=(
            "no parameter twice; printed order is preserved rather than "
            "sorted, so this is checked without imposing an order the source "
            "does not state"
        ),
    ),
    _Invariant(
        id="area_origin_movement.suspended_by_any_of.at-least-one",
        locus="fact:area_origin_movement",
        field="suspended_by_any_of",
        rule=(
            "at least one exception; an area that moves with its origin under "
            "no exception is not the rule this family states"
        ),
    ),
    _Invariant(
        id="area_origin_movement.suspended_by_any_of.no-repeats",
        locus="fact:area_origin_movement",
        field="suspended_by_any_of",
        rule=(
            "no exception twice; the same suspension stated again suspends "
            "nothing further"
        ),
    ),
    _Invariant(
        id="movement_depletion.until.at-least-one",
        locus="fact:movement_depletion",
        field="until",
        rule=(
            "at least one terminator; a depletion that never stops is not "
            "the rule this family states, and a resolution between "
            "terminators would resolve nothing"
        ),
    ),
    _Invariant(
        id="movement_depletion.until.no-repeats",
        locus="fact:movement_depletion",
        field="until",
        rule=(
            "no terminator twice; printed order is preserved rather than "
            "sorted, so this is checked without imposing an order the "
            "source does not state"
        ),
    ),
    *_SCHEMA_19_INVARIANTS,
)


def invariant_manifest() -> list[dict[str, str]]:
    """The intrinsic validation contract, in the shape the schema payload carries.

    **Identity-bound on purpose**, exactly as :func:`introduction_manifest` is.
    The Owner requires schema identity to describe the complete serialized
    grammar, and a grammar is not only which fields exist and which values they
    admit — it is also which combinations of them mean anything. Two builds that
    agree on every field and vocabulary and disagree about whether a duration may
    be negative do not implement one contract, and before this they hashed
    identically.

    Removing or weakening a row moves the hash, so the destination pin in
    :mod:`~afterworlds.ingestion.mechanical.schema_lift` stops matching and
    ``lift_for`` refuses the transition. The invariant contract therefore cannot
    be loosened while the registered lift keeps working.

    Declarations, never source: no function name, no module path, no docstring
    and no bytecode is read here. Each row names a serialized locus, a serialized
    field, and the rule in prose that is checked by
    ``test_every_declared_invariant_is_executable`` — which refuses a row nothing
    demonstrates, so the manifest cannot decay into decorative text.
    """
    return [
        {"id": row.id, "locus": row.locus, "field": row.field, "rule": row.rule}
        for row in sorted(_INVARIANTS, key=lambda r: r.id)
    ]


def applicability_violations(applicability: Applicability) -> list[str]:
    """Violations of one applicability's own contract.

    The kind determines the populated field set exactly. This is what keeps the
    shape from drifting into a general predicate: a payload cannot carry a
    threshold *and* a size set and mean their conjunction, because carrying
    both is rejected rather than interpreted.
    """
    # The exact closed type first — before ``kind`` is even read, since a
    # subclass could shadow it. Same reasoning as
    # :func:`size_comparison_violations`: undeclared state that
    # ``applicability_payload`` omits would give distinct authority one
    # canonical representation.
    if drift := _vo_field(applicability, Applicability, "applicability"):
        return drift
    if not isinstance(applicability.kind, ApplicabilityKind):
        return [f"{applicability.kind!r} is not a declared ApplicabilityKind"]
    # The type domain, before ``_is_set`` and before any range comparison.
    # ``_is_set`` reports ``value=True`` as populated and ``True < 0`` is
    # ``False``, so a malformed boolean would otherwise pass every later check
    # silently; ``value="3"`` would raise an incidental ``TypeError`` instead
    # of a stated finding. Neither is an acceptable answer for malformed
    # authority, and both loaders inherit this guard through their existing
    # post-construction call.
    typed: list[str] = []
    if type(applicability.negated) is not bool:
        typed.append(
            f"negated is {type(applicability.negated).__name__} "
            f"{applicability.negated!r}, not a boolean"
        )
    if finding := _exact_optional_int(applicability.value, "threshold value"):
        typed.append(finding)
    for name, member in (
        ("quantity", TrackedQuantity),
        ("comparison", Comparison),
        ("trigger", RecoveryTrigger),
        ("phase", Phase),
        ("outcome", AutomaticOutcome),
        ("damage_outcome", DamageOutcome),
        ("unit", TimeUnit),
        ("condition", ConditionKind),
        ("effect_state", StateEffectKind),
        ("obscurement", ObscurementState),
        ("cover", CoverDegree),
    ):
        held = getattr(applicability, name)
        if held is not None and not isinstance(held, member):
            typed.append(f"{held!r} is not a declared {member.__name__}")
    if drift := exact_tuple_violations(applicability.any_of, "any_of"):
        # Short-circuits the element scan below without disturbing the exact-type
        # refusals above or the delegated ``fraction`` check that follows.
        typed.extend(drift)
    elif any(type(c) is not SizeComparison for c in applicability.any_of):
        typed.append("any_of is not a tuple of size comparisons")
    if drift := exact_tuple_violations(applicability.any_of_terms, "any_of_terms"):
        typed.extend(drift)
    elif any(type(a) is not Applicability for a in applicability.any_of_terms):
        typed.append("any_of_terms is not a tuple of applicabilities")
    # Delegated, never restated. The exact-type refusal is only half of what a
    # Rational has to satisfy: a zero or negative denominator is not a number,
    # and a negative numerator is not a *share* of a requirement. Checking the
    # type here and the invariants elsewhere is how ``Rational(1, 0)`` reached
    # acceptance, committed loading, persistence, overrides and publication —
    # every one of those delegates to this function (#137 round 5).
    typed.extend(
        []
        if applicability.band is None
        else _check_consumption_band(applicability.band, "band")
    )
    typed.extend(
        []
        if applicability.casting_time is None
        else _check_casting_time_threshold(applicability.casting_time, "casting_time")
    )
    if typed:
        return typed
    allowed = _APPLICABILITY_FIELDS[applicability.kind]
    findings: list[str] = []
    for field in sorted(_APPLICABILITY_ALL_FIELDS - allowed):
        if _is_set(applicability, field):
            findings.append(
                f"{applicability.kind.value} applicability carries {field}, "
                "which it does not range over"
            )
    for field in sorted(allowed):
        if not _is_set(applicability, field):
            findings.append(
                f"{applicability.kind.value} applicability states no {field}"
            )
    if findings:
        return findings
    if applicability.kind in _NONNEGATIVE_VALUE_KINDS:
        # Both kinds range over a count: a quantity consumed and a duration
        # elapsed. Neither can be below zero, and the rule was written on the
        # first kind rather than on the field, so the second inherited nothing
        # when it was added (#137 round 6). Zero stays legal — "no time has
        # elapsed" and "the pool is empty" are both real states, and nothing in
        # the governing contract asks for a positive bound.
        if applicability.value is not None and applicability.value < 0:
            findings.append(
                f"{applicability.kind.value} applicability states "
                f"{applicability.value}, which is not a count"
            )
    elif applicability.kind is ApplicabilityKind.SIZE_COMPARISON:
        seen: set[SizeComparison] = set()
        for comparison in applicability.any_of:
            findings.extend(size_comparison_violations(comparison))
            if comparison in seen:
                findings.append("duplicate size comparison in one applicability")
            seen.add(comparison)
    elif applicability.kind is ApplicabilityKind.ANY_OF:
        findings.extend(_any_of_term_violations(applicability.any_of_terms))
    return findings


def _any_of_term_violations(terms: tuple[Applicability, ...]) -> list[str]:
    """The flat disjunction's own contract — the three rules that keep it flat.

    **Depth one.** A term that is itself a disjunction would make this a tree,
    and a tree with a stated ``negated`` on each node is a Boolean expression
    language. Refused outright rather than flattened, because flattening would
    silently rewrite what an author stated.

    **Canonical order.** Two authorings of one disjunction are one claim, so the
    order is derived from the terms' own canonical payloads rather than from the
    order they were written in. Enforced here rather than fixed by the
    serializer, exactly as ``AbilityCheckFact.alternatives`` is: a serializer
    that reordered would hide an authoring mistake instead of reporting it.

    **At least two, each distinct and each valid on its own.** A disjunction of
    one is a plain applicability misdescribed, and a repeated term offers the
    same condition under two spellings.
    """
    findings: list[str] = []
    for index, term in enumerate(terms):
        if term.kind is ApplicabilityKind.ANY_OF:
            findings.append(
                f"any_of_terms[{index}] is itself a disjunction; the set is flat, "
                "and a nested one would make this a predicate language"
            )
            continue
        findings.extend(
            f"any_of_terms[{index}]: {v}" for v in applicability_violations(term)
        )
    if findings:
        return findings
    if len(terms) < 2:
        findings.append(
            f"a disjunction of {len(terms)} term(s); a choice of one is a plain "
            "applicability misdescribed"
        )
    payloads = [canonical_bytes(_dataclass_payload(a)) for a in terms]
    if payloads != sorted(payloads):
        findings.append("any_of_terms is not in canonical order")
    if len(set(payloads)) != len(payloads):
        findings.append("any_of_terms repeats a term")
    return findings


def declared_provenance_targets(
    draft: RepresentationDraft,
) -> dict[ProvenanceTargetKind, set[tuple[str, ...]]]:
    """Every element a provenance claim may legitimately name.

    Facts whose family is unknown are omitted: they have no content-derived key,
    and they are reported separately as facts outside the closed union.
    """
    facts: set[tuple[str, ...]] = set()
    for component in draft.components:
        # Direct facts and option facts alike: an option's fact is authority
        # that must carry its own provenance, and omitting it here would make
        # every such claim read as naming an undeclared element.
        scopes: list[tuple[str, tuple[MechanicalFact, ...]]] = [("", component.facts)]
        scopes.extend((o.semantic_key, o.facts) for o in component.options)
        for option_key, scoped in scopes:
            for fact in scoped:
                try:
                    facts.add(
                        fact_target_key(
                            component.record_key,
                            component.semantic_key,
                            fact,
                            option_key,
                        )
                    )
                except UnknownFactFamilyError:
                    continue

    qualifiers: set[tuple[str, ...]] = set()
    for component in draft.components:
        for qualifier in component.fact_qualifiers:
            # Coordinates first: a malformed one is another validator's
            # finding, and building a target key out of it would raise here
            # rather than letting that finding be returned.
            if not _usable_qualifier_coordinates(qualifier):
                continue
            qualifiers.add(
                fact_qualifier_target_key(
                    component.record_key,
                    component.semantic_key,
                    qualifier.fact_key,
                    qualifier.option_key,
                )
            )

    return {
        ProvenanceTargetKind.RECORD: {record_target_key(r) for r in draft.records},
        ProvenanceTargetKind.COMPONENT: {
            component_target_key(c) for c in draft.components
        },
        ProvenanceTargetKind.FACT: facts,
        ProvenanceTargetKind.FACT_QUALIFIER: qualifiers,
        ProvenanceTargetKind.PROSE_BINDING: {
            prose_binding_target_key(b) for b in draft.prose_bindings
        },
        ProvenanceTargetKind.RELATIONSHIP: {
            relationship_target_key(r) for r in draft.relationships
        },
        ProvenanceTargetKind.REFERENCE: {
            reference_target_key(r) for r in draft.references
        },
    }


#: Element kinds that must each carry their own provenance (ADR-005d Decision 3).
#: Records and components are deliberately absent: their obligation is span
#: coverage under the classification contract, not a per-element edge, and
#: conflating the two would let a component claim stand in for the traceability
#: of every fact beneath it.
#:
#: ``FACT_QUALIFIER`` joins them: a qualifier states a limitation the source
#: puts in words, so it owes the same per-element traceability a fact does.
#: Letting the fact's claim stand in for it is exactly the conflation the note
#: above rejects for components.
PROVENANCE_REQUIRED_KINDS: tuple[ProvenanceTargetKind, ...] = (
    ProvenanceTargetKind.FACT,
    ProvenanceTargetKind.FACT_QUALIFIER,
    ProvenanceTargetKind.PROSE_BINDING,
    ProvenanceTargetKind.RELATIONSHIP,
    ProvenanceTargetKind.REFERENCE,
)
