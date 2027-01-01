"""Typed D&D 5e character and continuing-creature state — CRD Issue 2b.

One authoritative, schema-versioned document per character or creature. It
stores **primitive inputs and choices with exact identities and provenance**;
it computes nothing. Modifiers, totals, AC, DCs, legality and eligibility are
CRD Issue 15c derivations, and recorded state never claims them.

Missing versus empty
--------------------
Every state family is optional and defaults to ``None``. ``None`` means *the
family has not been recorded*; an explicit empty tuple, zero or ``False`` means
*recorded as empty*. Nothing here supplies an empty default, so a fresh read
cannot manufacture state. Whether a missing family is a failure is decided by
:mod:`afterworlds.services.dnd5e_state.validation` against the bound authority.

Identities
----------
Rules identities are exact accepted semantic keys of the bound Rules Package
(``classes.wizard``, ``spells.fireball``, ``equipment.weapons.dart``) or, where
the source states the thing as an accepted closed vocabulary, that vocabulary
(:class:`~afterworlds.ingestion.mechanical.representation.Skill`, ...). The few
vocabularies the accepted schema lacks are in :mod:`.dnd5e_vocabulary`, each
source-cited and checked against the pinned source by test.

ADR-0003
--------
Maximum hit points and spell-slot totals are stored, authoritative values.
``current`` has no floor; ``current <= maximum`` is retained as the D&D
5e-scoped data-integrity rule. ``expended <= total`` is structural.
"""

from __future__ import annotations

from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Any, Literal, Self
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SerializerFunctionWrapHandler,
    model_serializer,
    model_validator,
)

from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    ConditionKind,
    CreatureSize,
    Currency,
    DamageResponseKind,
    DamageType,
    DieSize,
    DurationKind,
    EffectExtensionMeans,
    MovementMode,
    Skill,
    TimeUnit,
    ToolVariant,
    WeaponCategory,
)
from afterworlds.models.dnd5e_vocabulary import (
    Alignment,
    ArmorCategory,
    CreatureType,
    DraconicAncestor,
    ElvenLineage,
    FiendishLegacy,
    GiantAncestry,
    GnomishLineage,
    Language,
)
from afterworlds.models.enums import ConditionVisibility

__all__ = [
    "STATE_SCHEMA_VERSION",
    "AbilityAdjustment",
    "Dnd5eAbilityScores",
    "RepeatSave",
    "ActiveEffect",
    "ActiveTurn",
    "ArmorTrainingGrant",
    "BaseArmorClass",
    "ChoiceRecord",
    "ChoiceSelection",
    "ClassLevel",
    "ConditionInstance",
    "CreaturePresence",
    "CreatureSpeciesSelection",
    "CreatureState",
    "DamageResponseGrant",
    "DeathState",
    "Dnd5eCharacterState",
    "EffectEnd",
    "FeatSelection",
    "GrantSource",
    "Hazard",
    "HitPointDicePool",
    "HitPointGain",
    "HitPoints",
    "LanguageGrant",
    "OptionChoice",
    "OriginSelection",
    "ReactionSpent",
    "RecordChoice",
    "RestAnchors",
    "RestEpisode",
    "RestEvent",
    "SavingThrowGrant",
    "SenseGrant",
    "SkillGrant",
    "SlotLevel",
    "SpeedGrant",
    "StableRecovery",
    "SpellAccess",
    "SpellSlotPool",
    "SubjectReference",
    "SummonOrigin",
    "ToolGrant",
    "TurnBoundEnd",
    "TurnCoordination",
    "TurnUse",
    "UsageCounter",
    "VOCABULARIES",
    "VocabularyChoice",
    "WeaponProficiencyGrant",
    "ZeroHitPointTreatment",
]

#: The state document's own contract version. Independent of the Rules
#: Package schema; a document declaring another version is refused on read.
STATE_SCHEMA_VERSION: Literal[1] = 1

_STRICT = ConfigDict(extra="forbid", frozen=True)


class _Model(BaseModel):
    model_config = _STRICT


# ---------------------------------------------------------------------------
# Provenance and choices
# ---------------------------------------------------------------------------


class GrantSource(_Model):
    """Where a recorded grant, choice or effect came from.

    ``record_key`` is an accepted semantic key; ``component_key`` narrows it to
    the component that states the grant when the grant has one. ``choice_id``
    links a grant to the :class:`ChoiceRecord` that produced it, so the chain
    *choice -> grant* stays explicit.
    """

    record_key: str = Field(min_length=1)
    component_key: str | None = Field(default=None, min_length=1)
    choice_id: str | None = Field(default=None, min_length=1)


#: Closed vocabularies a selection can name, each source-backed: the accepted
#: schema's own, the 2b state vocabularies, and the origin-choice vocabularies
#: (each valid only under the component that offers it).
VOCABULARIES: dict[str, type[StrEnum]] = {
    "ability": AbilityScore,
    "skill": Skill,
    "language": Language,
    "damage_type": DamageType,
    "creature_type": CreatureType,
    "movement_mode": MovementMode,
    "condition": ConditionKind,
    "alignment": Alignment,
    "weapon_category": WeaponCategory,
    "armor_category": ArmorCategory,
    "draconic_ancestor": DraconicAncestor,
    "elven_lineage": ElvenLineage,
    "gnomish_lineage": GnomishLineage,
    "giant_ancestry": GiantAncestry,
    "fiendish_legacy": FiendishLegacy,
    #: The player's standing election on their Rage (CRD Issue 15d).
    "effect_extension_means": EffectExtensionMeans,
}


class RecordChoice(_Model):
    """A selection that is an accepted record (a spell, feat, class, form...)."""

    kind: Literal["record"] = "record"
    record_key: str = Field(min_length=1)


class OptionChoice(_Model):
    """A selection that is one of the source component's structured options.

    Those are the component's own ``options``; a component stating none may
    instead type one schema 40 ``feature_option_selection`` naming sibling
    components of its record (Hunter's Prey: ``colossus_slayer``,
    ``horde_breaker``), and then exactly one of those keys is held, in one
    record at that component (CRD Issue 15d #231;
    ``validation.feature_option_keys``). No other key is admitted."""

    kind: Literal["option"] = "option"
    option_key: str = Field(min_length=1)


class VocabularyChoice(_Model):
    """A selection that is a member of a closed source-backed vocabulary."""

    kind: Literal["vocabulary"] = "vocabulary"
    vocabulary: str
    value: str

    @model_validator(mode="after")
    def a_member(self) -> Self:
        enum = VOCABULARIES.get(self.vocabulary)
        if enum is None:
            raise ValueError(f"{self.vocabulary!r} is not a selection vocabulary")
        if self.value not in {m.value for m in enum}:
            raise ValueError(f"{self.value!r} is not a {self.vocabulary}")
        return self


#: One typed selected identity. Never free text.
ChoiceSelection = Annotated[
    RecordChoice | OptionChoice | VocabularyChoice, Field(discriminator="kind")
]


class ChoiceRecord(_Model):
    """One recorded choice and the exact source schema it was made under.

    ``schema_id`` is the content-derived identity of the source component in
    the bound effective authority when the choice was recorded. A target
    authority whose component differs no longer offers the same choice, and
    adoption refuses rather than applying the obsolete schema.

    ``selected`` holds the chosen identities, each typed: an accepted record,
    an option of the source component, or a member of a closed source-backed
    vocabulary. Validation checks each identity exists; whether the choice was
    legal for the character is not 2b's.
    """

    choice_id: str = Field(min_length=1)
    source: GrantSource
    schema_id: str = Field(min_length=1)
    selected: tuple[ChoiceSelection, ...]


class SubjectReference(_Model):
    """A story-scoped reference to who a recorded entry is about.

    A character or continuing creature of the same story, or a Story Bible
    cast entry (read-only: a reference writes no canon). Checked against the
    story on every production write.
    """

    kind: Literal["character", "creature", "cast_member"]
    subject_id: UUID


class TurnBoundEnd(_Model):
    """An end at an actor-turn edge (CRD Issue 15c, contract G2): the start or
    end of a named subject's next turn. ``created_in_turn`` is that subject's
    turn instance active when the effect began, if any, so an end-of-next-turn
    boundary passes over that turn's own end."""

    boundary: Literal["start", "end"]
    of: SubjectReference
    created_in_turn: int | None = Field(default=None, ge=1)


class EffectEnd(_Model):
    """How a recorded condition or effect lasts, as recorded. Never executed.

    ``kind`` and the stated ``amount``/``unit`` (timed only) record the
    duration; ``expires_marker`` the fiction-time marker it was recorded to
    expire at, if known.
    """

    kind: DurationKind
    amount: int | None = Field(default=None, ge=1)
    unit: TimeUnit | None = None
    expires_marker: str | None = Field(default=None, min_length=1)
    #: CRD Issue 15c: an end at an actor-turn edge (kind ``special``).
    turn: TurnBoundEnd | None = None

    @model_validator(mode="after")
    def amount_only_when_timed(self) -> Self:
        if self.turn is not None and self.kind is not DurationKind.SPECIAL:
            raise ValueError("a turn-edge end is a special duration")
        timed = self.kind is DurationKind.TIMED
        if timed != (self.amount is not None) or timed != (self.unit is not None):
            raise ValueError(
                "a timed end records amount and unit; others record neither"
            )
        return self


# ---------------------------------------------------------------------------
# F1-F4: alignment, origin, classes, abilities
# ---------------------------------------------------------------------------


class OriginSelection(_Model):
    """A species or background: its accepted record and lineage-type choices."""

    record_key: str = Field(min_length=1)
    choice_ids: tuple[str, ...] = ()


class ClassLevel(_Model):
    """Levels in one class, and its subclass once chosen.

    ``hit_die`` is recorded rather than derived: the class's die is printed in
    prose, so code does not invent it.
    """

    class_record_key: str = Field(min_length=1)
    level: int = Field(ge=1, le=20)
    subclass_record_key: str | None = Field(default=None, min_length=1)
    hit_die: DieSize


class Dnd5eAbilityScores(_Model):
    """Base ability scores before any sourced adjustment.

    The 1-30 range is D&D 5e-scoped (ADR-0003 Decision 1), not universal.
    """

    strength: int = Field(ge=1, le=30)
    dexterity: int = Field(ge=1, le=30)
    constitution: int = Field(ge=1, le=30)
    intelligence: int = Field(ge=1, le=30)
    wisdom: int = Field(ge=1, le=30)
    charisma: int = Field(ge=1, le=30)


class AbilityAdjustment(_Model):
    """One sourced change to an ability score, kept apart from the base.

    ``maximum`` is the cap the source states for this adjustment, if any;
    totals and caps are applied by 15c, never folded into the base here.
    """

    ability: AbilityScore
    amount: int
    maximum: int | None = Field(default=None, ge=1, le=30)
    source: GrantSource


# ---------------------------------------------------------------------------
# F5-F8: proficiencies, feats, feature choices, traits
# ---------------------------------------------------------------------------


class SkillGrant(_Model):
    skill: Skill
    expertise: bool
    source: GrantSource


class SkillSpecialization(_Model):
    """A feature's answer when it would give a new skill and no legal path
    yields one (Owner ruling C for Primal Knowledge, #231, relayed by the 10
    December 2026 assignment): a narrower domain of a skill the character is
    proficient in, chosen from those offered, or, with ``skill`` and
    ``domain`` both ``None``, the player's explicit choice to forgo it.
    Either completes the feature's choice. Owner ruling: the narrower the
    subject, the deeper the knowledge the GameMaster grants of it in play;
    checks use the usual skill modifier (Expertise included when held). It
    adds no bonus and is not itself Expertise."""

    source: GrantSource
    skill: Skill | None = None
    domain: str | None = Field(default=None, min_length=1, max_length=60)

    @model_validator(mode="after")
    def both_or_neither(self) -> Self:
        if (self.skill is None) != (self.domain is None):
            raise ValueError("a specialization names a skill and a domain, or neither")
        if self.domain is not None and (
            self.domain != self.domain.strip() or not self.domain.isprintable()
        ):
            raise ValueError("a domain is one line of printable text, trimmed")
        return self


class SavingThrowGrant(_Model):
    ability: AbilityScore
    source: GrantSource


class WeaponProficiencyGrant(_Model):
    """Proficiency with a weapon category, or with one accepted weapon."""

    category: WeaponCategory | None = None
    weapon_record_key: str | None = Field(default=None, min_length=1)
    source: GrantSource

    @model_validator(mode="after")
    def exactly_one_target(self) -> Self:
        if (self.category is None) == (self.weapon_record_key is None):
            raise ValueError("a weapon proficiency names a category or a weapon")
        return self


class ArmorTrainingGrant(_Model):
    category: ArmorCategory
    source: GrantSource


class ToolGrant(_Model):
    """Proficiency with a tool: an accepted record, or (record, component).

    ``variant`` is the kind of a Gaming Set or Musical Instrument, each kind
    its own proficiency (CRD Issue 15c): one of that tool's typed variants.
    """

    record_key: str = Field(min_length=1)
    component_key: str | None = Field(default=None, min_length=1)
    expertise: bool
    source: GrantSource
    variant: ToolVariant | None = None


class LanguageGrant(_Model):
    language: Language
    source: GrantSource


class FeatSelection(_Model):
    feat_record_key: str = Field(min_length=1)
    source: GrantSource
    choice_ids: tuple[str, ...] = ()


class SpeedGrant(_Model):
    mode: MovementMode
    feet: int = Field(ge=0)
    source: GrantSource
    #: Hover, for a fly speed only (``rules-glossary.md`` "Hover").
    hover: bool | None = None

    @model_validator(mode="after")
    def hover_only_when_flying(self) -> Self:
        if self.hover is not None and self.mode is not MovementMode.FLY:
            raise ValueError("hover is recorded on a fly speed only")
        return self


class SenseGrant(_Model):
    """A special sense, identified by its accepted Rules Glossary record."""

    sense_record_key: str = Field(min_length=1)
    range_feet: int = Field(ge=0)
    source: GrantSource


class DamageResponseGrant(_Model):
    damage_type: DamageType
    response: DamageResponseKind
    source: GrantSource

    @model_validator(mode="after")
    def a_damage_response(self) -> Self:
        allowed = {
            DamageResponseKind.RESISTANCE,
            DamageResponseKind.IMMUNITY,
            DamageResponseKind.VULNERABILITY,
        }
        if self.response not in allowed:
            raise ValueError(f"{self.response.value} is not a damage response")
        return self


# ---------------------------------------------------------------------------
# F9-F13: hit points, Hit Point Dice, death, inspiration, conditions
# ---------------------------------------------------------------------------


class HitPoints(_Model):
    """ADR-0003: ``maximum`` is authoritative and stored; ``current`` has no
    floor; ``current <= maximum`` is the retained D&D 5e integrity rule.

    ``maximum_reduction`` records an effect's reduction of the maximum apart
    from the authoritative ``maximum`` (``rules-glossary.md`` "Hit Points");
    applying it is 15c's. ``temporary_source`` is what granted the current
    temporary hit points, when recorded.
    """

    current: int
    maximum: int = Field(ge=0)
    temporary: int = Field(ge=0)
    maximum_reduction: int | None = Field(default=None, ge=0)
    temporary_source: GrantSource | None = None

    @model_validator(mode="after")
    def current_within_maximum(self) -> Self:
        if self.current > self.maximum:
            raise ValueError(
                f"current ({self.current}) cannot exceed maximum ({self.maximum})"
            )
        return self


class HitPointDicePool(_Model):
    die: DieSize
    total: int = Field(ge=0)
    expended: int = Field(ge=0)

    @model_validator(mode="after")
    def expended_within_total(self) -> Self:
        if self.expended > self.total:
            raise ValueError(f"expended ({self.expended}) exceeds total ({self.total})")
        return self


class HitPointGain(_Model):
    """How one character level's Hit Points were gained (CRD Issue 15d, AC2).

    One entry per entry of ``level_history``, in the same order. ``rolled``
    records the Hit Point Die's result alone, before any modifier. ``level_1``
    and ``fixed`` record a choice; their amounts are the bound Rules Package's
    and are never stored here. This is evidence for the stored
    ``HitPoints.maximum``, not a second copy of it.
    """

    method: Literal["level_1", "rolled", "fixed"]
    roll: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def a_roll_only_when_rolled(self) -> Self:
        if (self.method == "rolled") != (self.roll is not None):
            raise ValueError("a rolled gain records its die result; others none")
        return self


class StableRecovery(_Model):
    """A Stable subject's pending recovery (CRD Issue 15c, OD-15c-2): the
    interval code rolled from ``StableStateFact.recovery`` when it became
    Stable. An elapsed-time attestation names ``instance_id``; damage, healing
    or death ends the instance."""

    instance_id: str = Field(min_length=1)
    interval: int = Field(ge=1)
    unit: TimeUnit


class DeathState(_Model):
    successes: int = Field(ge=0, le=3)
    failures: int = Field(ge=0, le=3)
    stable: bool
    dead: bool
    stable_recovery: StableRecovery | None = None

    @model_validator(mode="after")
    def recovery_only_when_stable(self) -> Self:
        if self.stable_recovery is not None and (not self.stable or self.dead):
            raise ValueError("a recovery instance belongs to a living Stable subject")
        return self


class RepeatSave(_Model):
    """A save repeated at the end of each of the subject's turns: its ability
    and DC as fixed when the condition was applied (#231 M2)."""

    ability: AbilityScore
    dc: int = Field(ge=1)


class GraspingPart(_Model):
    """The grasping part a creature's grapple holds with (#231 M2; One
    Grapple per Hand, rules-glossary.md:840): its stat-block entry and which
    of that entry's parts (1-based), as the GameMaster named it, of ``of``
    parts that grapple separately (printed, or the GameMaster's)."""

    entry: str = Field(min_length=1)
    part: int = Field(ge=1)
    of: int = Field(ge=1)

    @model_validator(mode="after")
    def part_within(self) -> Self:
        if self.part > self.of:
            raise ValueError("a grasping part is one of its entry's parts")
        return self


class ConditionInstance(_Model):
    """One applied condition. Instances are distinct, never merged by kind.

    ``level`` is the Exhaustion level and is set for Exhaustion only.
    ``source`` names what applied it (a hazard such as ``glossary.dehydration``,
    a spell, a feature) when known.
    """

    instance_id: str = Field(min_length=1)
    condition: ConditionKind
    #: Whether the Sojourner may see it (ADR-015 hidden-state handling).
    visibility: ConditionVisibility
    level: int | None = Field(default=None, ge=1, le=6)
    source: GrantSource | None = None
    applied_marker: str | None = Field(default=None, min_length=1)
    #: Who the condition is about: the grappler, the charmer, the source of fear.
    referent: SubjectReference | None = None
    #: Grappled's escape DC, fixed when the grapple was applied.
    escape_dc: int | None = Field(default=None, ge=1)
    #: A check total the source says to record (Hide's Stealth total).
    recorded_check_total: int | None = None
    #: The item instance that applied it (a cursed or sentient item).
    item_id: UUID | None = None
    ends: EffectEnd | None = None
    #: CRD Issue 15c: the Grappled instance this condition lasts while
    #: (*"Restrained until the grapple ends"*), on the same subject from the
    #: same source application; it ends when that instance ends.
    lasts_while_instance: str | None = Field(default=None, min_length=1)
    #: CRD Issue 15d (#231 M2): the saving throw the subject repeats at the
    #: end of each of its turns, ending the condition on a success, fixed
    #: when it was applied (Cunning Strike's Poison). ``None``: none.
    repeat_save: RepeatSave | None = None
    #: CRD Issue 15d (#231 M2, Owner ruling A): the game time since it was
    #: applied, in seconds, as the GameMaster last attested it (on the
    #: subject's ``end_turn``); never derived from rounds or chat turns. Code
    #: ends the instance at its timed ``ends``. ``None``: not attested-timed.
    elapsed_seconds: int | None = Field(default=None, ge=0)
    #: CRD Issue 15d (#231 M2): a creature grappler's holding part
    #: (:class:`GraspingPart`). ``None``: not recorded (a character's hand).
    grasping_part: GraspingPart | None = None

    @model_validator(mode="after")
    def level_only_for_exhaustion(self) -> Self:
        if self.escape_dc is not None and self.condition is not ConditionKind.GRAPPLED:
            raise ValueError("an escape DC is recorded on Grappled only")
        if (
            self.grasping_part is not None
            and self.condition is not ConditionKind.GRAPPLED
        ):
            raise ValueError("a grasping part is recorded on Grappled only")
        if self.condition is ConditionKind.EXHAUSTION and self.level is None:
            raise ValueError("an Exhaustion instance records its level")
        if self.condition is not ConditionKind.EXHAUSTION and self.level is not None:
            raise ValueError(f"{self.condition.value} carries no level")
        return self


class _HazardEntry(_Model):
    """A persistent hazard input: what the source says to track, not its rule.

    ``source`` names the accepted record that states the hazard. What the
    inputs mean (Exhaustion gained, damage taken, a requirement by size, the
    breath a Constitution modifier allows) is a 15c derivation. Exhaustion a
    hazard caused is an Exhaustion :class:`ConditionInstance` whose ``source``
    names the hazard, so per-source removal stays possible.
    """

    source: GrantSource


class BurningHazard(_HazardEntry):
    """Burning [Hazard], ``rules-glossary.md``:365: it persists across turns."""

    kind: Literal["burning"] = "burning"
    started_marker: str | None = Field(default=None, min_length=1)


class DehydrationHazard(_HazardEntry):
    """Dehydration [Hazard], ``rules-glossary.md``:686: water drunk on a day,
    in gallons as the Water Needs table states them."""

    kind: Literal["dehydration"] = "dehydration"
    day_marker: str = Field(min_length=1)
    water_gallons: Decimal = Field(ge=0)


class MalnutritionHazard(_HazardEntry):
    """Malnutrition [Hazard], ``rules-glossary.md``:1064: food eaten on a day
    (pounds, as the Food Needs table states them) and consecutive days with
    no food."""

    kind: Literal["malnutrition"] = "malnutrition"
    day_marker: str = Field(min_length=1)
    food_pounds: Decimal = Field(ge=0)
    days_without_food: int = Field(ge=0)


class SuffocationHazard(_HazardEntry):
    """Suffocation [Hazard], ``rules-glossary.md``:1429: breath remaining while
    holding it, and whether the creature has run out (is suffocating)."""

    kind: Literal["suffocation"] = "suffocation"
    breath_remaining: int | None = Field(default=None, ge=0)
    breath_unit: TimeUnit | None = None
    suffocating: bool
    started_marker: str | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def remaining_has_a_unit(self) -> Self:
        if (self.breath_remaining is None) != (self.breath_unit is None):
            raise ValueError("breath remaining records an amount and its unit")
        return self


class ContagionHazard(_HazardEntry):
    """A Magical Contagion, ``gameplay-toolbox.md``:215: infection, onset,
    successful saves, suppression (Sight Rot) and cure anchors."""

    kind: Literal["contagion"] = "contagion"
    infected_marker: str = Field(min_length=1)
    onset_marker: str | None = Field(default=None, min_length=1)
    successful_saves: int = Field(ge=0)
    suppression_hours: int | None = Field(default=None, ge=0)
    cured_marker: str | None = Field(default=None, min_length=1)


#: One persistent hazard input. Instances are distinct (two contagions are two).
Hazard = Annotated[
    BurningHazard
    | DehydrationHazard
    | MalnutritionHazard
    | SuffocationHazard
    | ContagionHazard,
    Field(discriminator="kind"),
]


# ---------------------------------------------------------------------------
# F14-F17: active effects, usage counters, slots, spell access
# ---------------------------------------------------------------------------


class ActiveEffect(_Model):
    """One active effect instance (a spell, feature or item in effect).

    Concurrent effects are separate instances. ``cast_level`` records the
    slot level a spell was cast with; what that level changes is not defined
    here (Known Unknown: upcasting). ``form_record_key`` names an assumed form
    (Wild Shape's Beast) without merging its statistics, which is 15c's.
    """

    instance_id: str = Field(min_length=1)
    source: GrantSource
    cast_level: int | None = Field(default=None, ge=0, le=9)
    concentration: bool
    started_marker: str | None = Field(default=None, min_length=1)
    form_record_key: str | None = Field(default=None, min_length=1)
    #: Who created it, and whom it is on (Hex's and Hunter's Mark's target).
    caster: SubjectReference | None = None
    targets: tuple[SubjectReference, ...] | None = None
    #: Parameters chosen for it (Hex's ability, a selected mode), typed.
    selections: tuple[ChoiceSelection, ...] | None = None
    #: The item instance it comes from (a curse's item, a per-item effect).
    item_id: UUID | None = None
    #: A curse entry (``glossary.curses``); it persists through death.
    curse: bool = False
    ends: EffectEnd | None = None
    #: The game time since it began, in seconds, as the GameMaster last
    #: attested it for this instance (Rage, CRD Issue 15d, Owner ruling A of
    #: #231): carried across exploration, combat and reload, never derived
    #: from rounds or chat turns. ``None``: not a time-capped effect.
    elapsed_seconds: int | None = Field(default=None, ge=0)


class ItemGrantRecord(_Model):
    """A GameMaster grant of gear in play (#231 M2 gear, ``item_grant``): its
    once-only key, the stated reason, the items it created and the coins it
    added. The Turn's
    record holds the full evidence."""

    grant_key: str = Field(min_length=1)
    reason: str = Field(min_length=1)
    item_ids: tuple[UUID, ...] = ()
    #: Coins the grant added to the sheet's currency, once with the record.
    coins: dict[Currency, int] | None = None

    @model_validator(mode="after")
    def _something_granted(self) -> ItemGrantRecord:
        if self.coins is not None and any(v < 1 for v in self.coins.values()):
            raise ValueError("item_grants: each coin amount is at least 1")
        if not self.item_ids and not self.coins:
            raise ValueError("item_grants: a grant adds items or coins")
        return self


class PurchaseRecord(_Model):
    """A purchase in play (#231 M2 gear, ``purchase``): its once-only key,
    who offered the items, what was created and the coins exchanged. The
    Turn's record holds the full evidence, the table price included."""

    purchase_key: str = Field(min_length=1)
    available_from: str = Field(min_length=1)
    item_ids: tuple[UUID, ...] = Field(min_length=1)
    paid: dict[Currency, int] = Field(min_length=1)
    change: dict[Currency, int] = Field(default_factory=dict)


class UsageCounter(_Model):
    """Expended uses of one resource.

    ``entitlement_key`` names the accepted ``progression_entry`` whose
    quantity is the maximum (``rages``, ``focus_points``, ...); validation
    checks ``maximum`` against it. Without one, ``maximum`` is ``None`` when
    the source states the maximum only in prose — no prose-derived limit is
    invented.
    """

    counter_id: str = Field(min_length=1)
    source: GrantSource
    #: The item instance whose property this counts (per-instance uses).
    item_id: UUID | None = None
    entitlement_key: str | None = Field(default=None, min_length=1)
    maximum: int | None = Field(default=None, ge=0)
    expended: int = Field(ge=0)

    @model_validator(mode="after")
    def expended_within_maximum(self) -> Self:
        if self.maximum is not None and self.expended > self.maximum:
            raise ValueError(
                f"{self.counter_id}: expended ({self.expended}) exceeds "
                f"maximum ({self.maximum})"
            )
        return self


class SlotLevel(_Model):
    level: int = Field(ge=1, le=9)
    total: int = Field(ge=0)
    expended: int = Field(ge=0)

    @model_validator(mode="after")
    def expended_within_total(self) -> Self:
        if self.expended > self.total:
            raise ValueError(
                f"level {self.level}: expended ({self.expended}) exceeds "
                f"total ({self.total})"
            )
        return self


class SpellSlotPool(_Model):
    """One distinct pool of spell slots (Spellcasting, Pact Magic, ...).

    ``total`` per level is stored and authoritative (ADR-0003). Pools are never
    merged: Pact Magic slots and Spellcasting slots stay apart.
    """

    pool_id: str = Field(min_length=1)
    source: GrantSource
    levels: tuple[SlotLevel, ...]

    @model_validator(mode="after")
    def one_row_per_level(self) -> Self:
        levels = [s.level for s in self.levels]
        if len(levels) != len(set(levels)):
            raise ValueError(f"pool {self.pool_id} repeats a slot level")
        return self


SpellAccessMode = Literal[
    "cantrip_known", "known", "prepared", "always_prepared", "spellbook", "granted"
]


class SpellAccess(_Model):
    """One spell a pool gives access to, and how.

    ``pool_id`` keeps each class's (or feature's) spells distinct: a
    multiclass character's Wizard and Cleric spells never share a list.
    """

    pool_id: str = Field(min_length=1)
    spell_record_key: str = Field(min_length=1)
    mode: SpellAccessMode
    source: GrantSource


class BaseArmorClass(_Model):
    """The selected base-AC calculation when more than one applies.

    ``source`` is the feature, spell or item that supplies it; ``None`` is the
    recorded choice of the default calculation. The AC value is 15c's.
    """

    source: GrantSource | None = None


# ---------------------------------------------------------------------------
# F20: rest anchors
# ---------------------------------------------------------------------------


#: What stops a rest (``rules-glossary.md``:1045-1048, :1289-1291), as
#: schema 31's ``RestInterruptionEvent`` names them.
RestEvent = Literal[
    "rolling_initiative",
    "casting_spell_other_than_cantrip",
    "taking_damage",
    "physical_exertion",
]


class RestEpisode(_Model):
    """One rest in progress (CRD Issue 15d, #231): code-named, one at a time.

    ``running``: being rested now, in a segment that began at the rest's
    start or its latest resumption. ``interrupted``: a Long Rest stopped,
    which may be resumed. ``rested_seconds`` is the game time rested in
    earlier segments, each attested by the GameMaster when it ended;
    ``interruptions`` counts them. ``stopped_by`` is an interruption the
    application executed and recorded as it happened (Initiative rolled,
    damage taken), awaiting the GameMaster's attestation of its time.

    ``segment`` names the segment every later step must name back
    (``<instance_id>.<n>``): the running one, or the one an interruption
    ended, so a step proposed again after a resumption is stale.

    ``rage_*`` anchor a Rage standing when the rest began or was resumed:
    its instance, its attested time then, and the time rested before that
    point. Each timed step moves that Rage to at least its anchored time
    plus the time rested since.

    ``regain_waits``: the character rolled Initiative while this rest was
    unsettled, with Persistent Rage's regain then due, and how it is settled
    once the interruption is, after any benefits it earned (#231): ``ask``
    the player (a shown roll), or ``regain_expended_uses`` without asking (a
    hidden roll, the standing preference as of that roll). A hidden roll
    whose preference saves the regain leaves nothing waiting.
    """

    instance_id: str = Field(min_length=1)
    rest: Literal["short_rest", "long_rest"]
    status: Literal["running", "interrupted"] = "running"
    rested_seconds: int = Field(default=0, ge=0)
    interruptions: int = Field(default=0, ge=0)
    stopped_by: RestEvent | None = None
    segment: str = Field(min_length=1)
    rage_instance: str | None = Field(default=None, min_length=1)
    rage_seconds: int = Field(default=0, ge=0)
    rage_rested_from: int = Field(default=0, ge=0)
    regain_waits: Literal["ask", "regain_expended_uses"] | None = None
    #: The same for Uncanny Metabolism (#231 M2): ``ask`` (a shown roll, or a
    #: companion's, the GameMaster's), or ``use`` (a hidden roll whose standing
    #: preference uses it), offered at the settlement if anything remains.
    metabolism_waits: Literal["ask", "use"] | None = None

    @model_validator(mode="after")
    def stopped_while_running(self) -> Self:
        if self.stopped_by is not None and self.status != "running":
            raise ValueError("only a running rest records an unsettled interruption")
        if (self.regain_waits or self.metabolism_waits) and self.stopped_by is None:
            raise ValueError("a regain waits only on an unsettled interruption")
        if self.status == "interrupted" and self.rest != "long_rest":
            raise ValueError("an interrupted Short Rest is over, not held")
        n = self.interruptions + (1 if self.status == "running" else 0)
        if self.segment != f"{self.instance_id}.{n}":
            raise ValueError(f"segment {self.segment!r} is not segment {n}")
        return self


class RestAnchors(_Model):
    """When rests last finished, as fiction-time markers, and the rest in
    progress.

    ``None`` inside a recorded anchor means *recorded: never*. ``begun``
    counts the rests ever started, so each is named once by code
    (``rest-<n>``); a sheet from before episodes records none (0).
    """

    last_short_rest_marker: str | None = Field(default=None, min_length=1)
    last_long_rest_marker: str | None = Field(default=None, min_length=1)
    begun: int = Field(default=0, ge=0)
    episode: RestEpisode | None = None


# ---------------------------------------------------------------------------
# Documents
# ---------------------------------------------------------------------------


def _unique(name: str, ids: list[str]) -> None:
    if len(ids) != len(set(ids)):
        raise ValueError(f"{name} repeats an identifier")


class _SharedState(_Model):
    """Families a character and a continuing creature both carry."""

    state_schema_version: Literal[1] = STATE_SCHEMA_VERSION
    hit_points: HitPoints | None = None
    conditions: tuple[ConditionInstance, ...] | None = None
    active_effects: tuple[ActiveEffect, ...] | None = None
    usage_counters: tuple[UsageCounter, ...] | None = None
    ability_adjustments: tuple[AbilityAdjustment, ...] | None = None
    choices: tuple[ChoiceRecord, ...] | None = None
    death_state: DeathState | None = None
    hazards: tuple[Hazard, ...] | None = None

    @model_validator(mode="after")
    def instance_ids_unique(self) -> Self:
        _unique("conditions", [c.instance_id for c in self.conditions or ()])
        _linked_conditions_resolve(self.conditions or ())
        _unique("active_effects", [e.instance_id for e in self.active_effects or ()])
        _unique("usage_counters", [c.counter_id for c in self.usage_counters or ()])
        _unique("choices", [c.choice_id for c in self.choices or ()])
        known = {c.choice_id for c in self.choices or ()}
        for cited in self._cited_choice_ids():
            if cited not in known:
                raise ValueError(f"choice {cited!r} is cited but not recorded")
        return self

    def _cited_choice_ids(self) -> list[str]:
        cited: list[str] = []
        for value in self.model_dump(mode="python").values():
            _collect_choice_ids(value, cited)
        return cited


def _linked_conditions_resolve(conditions: tuple[ConditionInstance, ...]) -> None:
    """Every link names a Grappled instance of the same subject, from the
    same referent, that is not itself linked: a dangling or malformed link
    must not survive as a permanent condition (CRD Issue 15c)."""
    by_id = {c.instance_id: c for c in conditions}
    for c in conditions:
        if c.lasts_while_instance is None:
            continue
        held = by_id.get(c.lasts_while_instance)
        if (
            held is None
            or held.condition is not ConditionKind.GRAPPLED
            or held.lasts_while_instance is not None
            or held.referent != c.referent
        ):
            raise ValueError(
                f"condition {c.instance_id} lasts while {c.lasts_while_instance!r}, "
                "which is not a Grappled instance of this subject from its referent"
            )


def _collect_choice_ids(value: object, out: list[str]) -> None:
    if isinstance(value, dict):
        for k, v in value.items():
            if k == "choice_id" and isinstance(v, str) and "schema_id" not in value:
                out.append(v)
            elif k == "choice_ids" and isinstance(v, (list, tuple)):
                out.extend(str(x) for x in v)
            else:
                _collect_choice_ids(v, out)
    elif isinstance(value, (list, tuple)):
        for v in value:
            _collect_choice_ids(v, out)


class Dnd5eCharacterState(_SharedState):
    """The complete persistent mechanical state of one D&D 5e character."""

    alignment: Alignment | None = None
    species: OriginSelection | None = None
    background: OriginSelection | None = None
    classes: tuple[ClassLevel, ...] | None = None
    #: Class record keys in the order levels were gained; the first is the
    #: initial class.
    level_history: tuple[str, ...] | None = None
    experience_points: int | None = Field(default=None, ge=0)
    ability_scores: Dnd5eAbilityScores | None = None
    #: How the base ``ability_scores`` were generated (``character-creation.md``
    #: :298-351; #231 M2). Absent on every earlier sheet: only the 3-18 bound
    #: any method yields is then judged.
    ability_score_method: Literal["standard_array", "point_cost", "rolled"] | None = (
        None
    )
    skill_proficiencies: tuple[SkillGrant, ...] | None = None
    #: Optional: absent on every sheet that never needed one.
    skill_specializations: tuple[SkillSpecialization, ...] | None = None
    #: Primal Knowledge's standing hidden-check preference (CRD Issue 15d,
    #: #231 Owner ruling on hidden checks): the option's skills whose hidden
    #: checks the player makes with Strength while raging. Any other option
    #: skill, and every skill when absent, keeps its usual ability.
    primal_strength_skills: tuple[Skill, ...] | None = None
    #: Persistent Rage's standing hidden-Initiative preference (CRD Issue
    #: 15d, #231 Owner decision of 12 December 2026): set when the feature is
    #: gained. On a hidden Initiative the player is never asked; with
    #: ``regain_expended_uses`` the regain is taken, and absent (every earlier
    #: sheet) it is saved for later.
    persistent_rage_hidden_initiative: Literal["regain_expended_uses"] | None = None
    #: Uncanny Metabolism's standing hidden-Initiative preference (#231 M2),
    #: set when the feature is gained, as Persistent Rage's: a hidden
    #: Initiative never asks; with ``use`` it is used where it gains anything,
    #: and absent (every earlier sheet) it is saved for later.
    uncanny_metabolism_hidden_initiative: Literal["use"] | None = None
    #: Alert's standing hidden-Initiative preference (#231 M2), set when the
    #: feat is gained: a hidden Initiative never asks; with ``take_higher``
    #: the hero swaps with the willing ally holding the highest Initiative
    #: above theirs and agrees to a swap that raises theirs, and absent (every
    #: earlier sheet) neither swaps nor agrees.
    alert_hidden_initiative: Literal["take_higher"] | None = None
    #: Heroic Inspiration's standing hidden-roll preference (CRD Issue 15d,
    #: #231), set when Resourceful is gained and kept across Long Rests. A
    #: hidden roll never asks; with ``reroll_natural_1`` a natural 1 on the
    #: d20 of a hidden D20 Test is rerolled, and absent it is saved.
    heroic_inspiration_hidden_reroll: Literal["reroll_natural_1"] | None = None
    #: Relentless Endurance's standing hidden-drop preference (CRD Issue 15d,
    #: #231 Owner guidance: set at acquisition), chosen at setup. A hidden drop
    #: to 0 never asks; with ``use`` the trait is used, and absent the limited
    #: use is saved for later.
    relentless_endurance_hidden_drop: Literal["use"] | None = None
    #: Heroic Warrior's standing hidden-turn preference (as above), set when
    #: the feature is gained. A hidden ``begin_turn`` never asks; absent the
    #: free Heroic Inspiration is taken, and with ``decline`` it is not.
    heroic_warrior_hidden_turn: Literal["decline"] | None = None
    #: Sneak Attack's standing hidden-hit preference (CRD Issue 15d, #231 M2
    #: R-SA-1), set when the feature is gained (Rogue 1, at setup). A hidden
    #: eligible hit never asks; with ``apply`` Sneak Attack is dealt, and
    #: absent it is not (never forced).
    sneak_attack_hidden_hit: Literal["apply"] | None = None
    #: Tactical Mind's standing hidden-fail preference (CRD Issue 15d, #231
    #: M2 R-TM-2), set when the feature is gained (Fighter 2). A hidden failed
    #: check never asks; with ``spend`` a use of Second Wind is risked on the
    #: 1d10, and absent the use is kept.
    tactical_mind_hidden_fail: Literal["spend"] | None = None
    #: Savage Attacker's standing hidden-hit preference (CRD Issue 15d, #231
    #: M2), set when the feat is gained (setup or a level's feat). A hidden
    #: weapon hit never asks; with ``use`` the damage dice are rolled twice
    #: and the higher roll used, and absent it is not used (kept this turn).
    savage_attacker_hidden_hit: Literal["use"] | None = None
    saving_throw_proficiencies: tuple[SavingThrowGrant, ...] | None = None
    weapon_proficiencies: tuple[WeaponProficiencyGrant, ...] | None = None
    armor_training: tuple[ArmorTrainingGrant, ...] | None = None
    tool_proficiencies: tuple[ToolGrant, ...] | None = None
    languages: tuple[LanguageGrant, ...] | None = None
    feats: tuple[FeatSelection, ...] | None = None
    size: CreatureSize | None = None
    creature_type: CreatureType | None = None
    speeds: tuple[SpeedGrant, ...] | None = None
    senses: tuple[SenseGrant, ...] | None = None
    damage_responses: tuple[DamageResponseGrant, ...] | None = None
    condition_immunities: tuple[ConditionKind, ...] | None = None
    hit_point_dice: tuple[HitPointDicePool, ...] | None = None
    #: One entry per level of ``level_history``; ``None`` is *not recorded*
    #: (a sheet accepted before this evidence was kept).
    hit_point_gains: tuple[HitPointGain, ...] | None = None
    heroic_inspiration: bool | None = None
    spell_slot_pools: tuple[SpellSlotPool, ...] | None = None
    spell_access: tuple[SpellAccess, ...] | None = None
    currency: dict[Currency, int] | None = None
    rest_anchors: RestAnchors | None = None
    base_armor_class: BaseArmorClass | None = None
    #: #231 M2 gear: each GameMaster grant of gear in play this character
    #: received (``item_grant``), once per ``grant_key``. ``None``: none.
    item_grants: tuple[ItemGrantRecord, ...] | None = None
    #: #231 M2 gear: each purchase in play (``purchase``), once per key.
    purchases: tuple[PurchaseRecord, ...] | None = None

    @model_validator(mode="after")
    def character_invariants(self) -> Self:
        classes = self.classes or ()
        _unique("classes", [c.class_record_key for c in classes])
        _unique(
            "primal_strength_skills",
            [s.value for s in self.primal_strength_skills or ()],
        )
        _unique("spell_slot_pools", [p.pool_id for p in self.spell_slot_pools or ()])
        if self.level_history is not None and self.classes is not None:
            per_class: dict[str, int] = {}
            for key in self.level_history:
                per_class[key] = per_class.get(key, 0) + 1
            if per_class != {c.class_record_key: c.level for c in classes}:
                raise ValueError("level_history does not match the class levels")
        if (
            self.hit_point_gains is not None
            and self.level_history is not None
            and len(self.hit_point_gains) != len(self.level_history)
        ):
            raise ValueError("hit_point_gains records one gain per level gained")
        if sum(c.level for c in classes) > 20:
            raise ValueError("a character has at most 20 levels")
        if self.currency is not None and any(v < 0 for v in self.currency.values()):
            raise ValueError("currency amounts cannot be negative")
        return self


class SummonOrigin(_Model):
    """Source-specific origin of a summoned or created creature.

    ``source`` is the spell, feature or item that created it; ``item_id``
    names the item instance when an item did (Bag of Tricks).
    ``summoner_subject`` is the character or creature that created it and
    ``effect_instance_id`` the active effect on that subject that sustains it,
    if any. ``ends_marker``/``dismissed_marker`` record the source-stated end and
    a dismissal; ``controller_subject`` who currently controls it. Executing
    any of these lifecycle rules is not 2b's.
    """

    source: GrantSource
    item_id: UUID | None = None
    summoner_subject: UUID | None = None
    effect_instance_id: str | None = Field(default=None, min_length=1)
    controller_subject: UUID | None = None
    ends_marker: str | None = Field(default=None, min_length=1)
    dismissed_marker: str | None = Field(default=None, min_length=1)


class CreatureSpeciesSelection(_Model):
    """The exact accepted species of one creature whose source leaves it open.

    CRD Issue 15c, Owner decision of 2026-10-13 (bounded species input): a
    Humanoid stat block is "people defined by their roles and professions
    ... members of varied species" (``monsters.md``:55), so the individual's
    species is a recorded fact, never inferred from a name or a missing tag.
    It is recorded only through the code-validated ``creature_species``
    operation, solely so a target predicate such as the Ghoul's Elf exception
    can be decided. It grants no species traits, numbers or type change.

    It holds under the template and binding it was recorded under; a
    different template or binding invalidates it, and it must be recorded
    again.
    """

    species_record_key: str = Field(min_length=1)
    template_record_key: str = Field(min_length=1)
    mechanical_projection_uuid: UUID
    override_set_uuid: UUID


class CreaturePresence(StrEnum):
    """Where a continuing creature is, for creatures whose source tracks it.

    Find Familiar: present, dismissed to a pocket dimension, or gone. Absence
    is never death and never a reset.
    """

    PRESENT = "present"
    POCKET_DIMENSION = "pocket_dimension"
    GONE = "gone"


class ActiveTurn(_Model):
    """The turn in progress: whose it is, and its instance number."""

    subject: SubjectReference
    instance: int = Field(ge=1)


class TurnUse(_Model):
    """A once-per-turn use a subject took in a turn instance."""

    instance: int = Field(ge=1)
    subject: SubjectReference
    key: str = Field(min_length=1)


class InitiativeEntry(_Model):
    """One combatant's place in the recorded Initiative order (ADR-015b
    15b-48): its subject and the Initiative total the dice rails gave it."""

    subject: SubjectReference
    total: int


class SunlightFinding(_Model):
    """Whether a combatant was in sunlight when it entered the fight or, since,
    when it last made a roll that turns on it (CRD Issue 15d, Owner ruling of
    2026-12-06), as the GameMaster determined it
    for the combatant's position and time or, when that was entirely
    ambiguous, as a fair coin settled it (``decided``). ``basis`` is the
    GameMaster's stated ground, kept for consistent adjudication and replay;
    it is backend and GameMaster only."""

    subject: SubjectReference
    in_sunlight: bool
    decided: Literal["gamemaster", "coin"]
    basis: str = Field(min_length=1, max_length=400)


class SizeFinding(_Model):
    """A map token's size as the GameMaster privately determined it, on
    demand, where a turn's end in a shared space turned on it (CRD Issue
    15d, #231 M2; Owner decision A, 1 January 2027; ADR-015b 15b-56): a
    story-placed token, or an instance printing more than one size. Scoped
    to the token on its map while it keeps ``ref`` (bound to an instance,
    the instance's own size governs). Once remembered it never changes.
    ``basis`` is backend and GameMaster only."""

    map_id: UUID
    token: str = Field(min_length=1)
    ref: str = Field(min_length=1)
    size: CreatureSize
    basis: str = Field(min_length=1, max_length=400)


class ReactionSpent(_Model):
    """A Reaction a combatant took (ADR-015b 15b-42, 15b-48): spent until the
    start of its own next turn (``glossary.reaction`` › ``reaction``).
    ``taken_in_turn`` is the turn instance active when it was taken (#231
    M1), ``None`` when none was or the record predates it: a reader that
    knows a holder's per-turn Reaction (the Marilith's Reactive) tells this
    turn's Reaction from an earlier one by it. ``every_turn`` marks one taken
    under a typed allowance of one Reaction on every turn of combat (#231
    M1): its taker's Ready outlasts it (:mod:`.coordination`)."""

    subject: SubjectReference
    ends: TurnBoundEnd
    taken_in_turn: int | None = Field(default=None, ge=1)
    every_turn: bool = False

    @model_validator(mode="after")
    def _until_its_next_turn(self) -> Self:
        if self.ends.boundary != "start" or self.ends.of != self.subject:
            raise ValueError("a Reaction is spent until the start of its taker's turn")
        if self.every_turn and self.taken_in_turn is None:
            raise ValueError("a per-turn Reaction names the turn it was taken in")
        return self

    @model_serializer(mode="wrap")
    def _legacy_form(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        # A record naming no turn dumps as it was stored before the field, so
        # a paused sequence's exact reads still match (sequence.py _read).
        out: dict[str, Any] = handler(self)
        if self.taken_in_turn is None:
            out.pop("taken_in_turn", None)
        if not self.every_turn:
            out.pop("every_turn", None)
        return out


class ReadyTrigger(_Model):
    """A Ready's trigger that code checks on the map (ADR-015b 15b-43): a
    creature entering one of the named squares, or, with ``by``, that one
    creature. ``squares`` are the map's square labels ("C4")."""

    kind: Literal["enters"] = "enters"
    squares: tuple[str, ...] = Field(min_length=1)
    by: SubjectReference | None = None


class ReadyResponse(_Model):
    """What a Ready does when its trigger comes (ADR-015b 15b-38): one
    attack, with a weapon a character carries (``weapon_item_id``) or one
    of a creature's printed attack entries (``entry``, issue #211 M2c), or
    shutting a door (a typed spatial update)."""

    kind: Literal["attack", "close_door"]
    weapon_item_id: UUID | None = None
    entry: str | None = Field(default=None, min_length=1)
    door_id: str | None = None

    @model_validator(mode="after")
    def _one_response(self) -> Self:
        attacks_with = (self.weapon_item_id is not None) + (self.entry is not None)
        if attacks_with != (1 if self.kind == "attack" else 0):
            raise ValueError(
                "a readied attack names its weapon or entry, and only it does"
            )
        if (self.kind == "close_door") != (self.door_id is not None):
            raise ValueError("a readied door names its door, and only it does")
        return self


class ReadiedAction(_Model):
    """A Ready its reactor holds (ADR-015b 15b-43): readied on its own turn
    with its action, it lasts until the start of its next turn or until it
    takes a Reaction, whichever comes first (a Reaction spent can't come
    back before that turn, so the Ready could never fire)."""

    reactor: SubjectReference
    trigger: ReadyTrigger
    response: ReadyResponse


class PlacedAfter(_Model):
    """A creature placed in a fight's order immediately after its creator's
    turn (CRD Issue 15d: a Troll Limb after its troll)."""

    creator: SubjectReference
    member: SubjectReference


class Encounter(_Model):
    """A story's encounter state (ADR-015b 15b-48, issue #211 M2).

    ``order`` is the recorded Initiative order, highest total first, ties
    already settled and recorded when combat started. ``upcoming`` is the
    index in ``order`` of the combatant whose turn is next, and ``round`` the
    round that turn belongs to. ``movement_spent_ft`` is what the active
    turn's subject has moved in it. ``reactions_spent`` holds each Reaction
    taken and not yet renewed by its taker's next turn, and ``readied``
    each Ready held (issue #211 M2c). ``travelled`` is the route, square by
    square from where it set out, that the active turn's subject has moved
    on the map since it began its turn or last attacked (issue #211 M2c3,
    ADR-015b 15b-46): an attack whose extra effect turns on moving straight
    toward its target reads it. ``sunlight`` holds each combatant's sunlight
    finding, the latest per combatant, from its entry or a later roll's
    reassessment (CRD Issue 15d): a roll in the same circumstances names it
    and reuses it, coin included; no roll reads it unasked. Holds no Hit Points,
    conditions or effects.
    """

    encounter_id: UUID
    order: tuple[InitiativeEntry, ...] = Field(min_length=1)
    upcoming: int = Field(default=0, ge=0)
    round: int = Field(default=1, ge=1)
    movement_spent_ft: int = Field(default=0, ge=0)
    reactions_spent: tuple[ReactionSpent, ...] = ()
    readied: tuple[ReadiedAction, ...] = ()
    travelled: tuple[str, ...] = ()
    sunlight: tuple[SunlightFinding, ...] = ()
    #: CRD Issue 15d: each creature placed in the order directly after its
    #: creator mid-fight (a severed Troll Limb), in the order placed.
    placed: tuple[PlacedAfter, ...] = ()

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        subjects = [e.subject for e in self.order]
        if len(set(subjects)) != len(subjects):
            raise ValueError("a combatant appears once in the Initiative order")
        if any(s.kind not in ("character", "creature") for s in subjects):
            raise ValueError("only characters and creatures take combatant turns")
        totals = [e.total for e in self.order]
        if totals != sorted(totals, reverse=True):
            raise ValueError("the Initiative order runs from highest total down")
        if self.upcoming >= len(self.order):
            raise ValueError("the upcoming combatant is a place in the order")
        spenders = [r.subject for r in self.reactions_spent]
        if len(set(spenders)) != len(spenders):
            raise ValueError("a combatant has one Reaction to spend")
        if not set(spenders) <= set(subjects):
            raise ValueError("only a combatant in the order spends a Reaction")
        holders = [r.reactor for r in self.readied]
        if len(set(holders)) != len(holders):
            raise ValueError("a combatant holds one Ready at a time")
        if not set(holders) <= set(subjects):
            raise ValueError("only a combatant in the order holds a Ready")
        # A per-turn Reaction leaves its taker's Ready to fire on a later turn.
        ordinary = {r.subject for r in self.reactions_spent if not r.every_turn}
        if set(holders) & ordinary:
            raise ValueError("a Ready ends when its holder takes a Reaction")
        return self

    def reaction_spent(self, subject: SubjectReference) -> bool:
        return any(r.subject == subject for r in self.reactions_spent)

    def readied_by(self, subject: SubjectReference) -> ReadiedAction | None:
        return next((r for r in self.readied if r.reactor == subject), None)

    @property
    def next_subject(self) -> SubjectReference:
        return self.order[self.upcoming].subject

    def advanced(self) -> Encounter:
        """After the upcoming combatant's turn begins: the next one is up,
        wrapping to a new round, no movement is spent yet, and the starting
        combatant has its Reaction again and no longer holds a Ready, and it
        has travelled no route yet."""
        following = self.upcoming + 1
        wrapped = following == len(self.order)
        starting = self.next_subject
        return self.model_copy(
            update={
                "upcoming": 0 if wrapped else following,
                "round": self.round + 1 if wrapped else self.round,
                "movement_spent_ft": 0,
                # Its Reaction comes back at the start of its turn.
                "reactions_spent": tuple(
                    r for r in self.reactions_spent if r.subject != starting
                ),
                # A Ready lasts until the start of its holder's next turn.
                "readied": tuple(r for r in self.readied if r.reactor != starting),
                "travelled": (),
            }
        )

    def without(self, subject: SubjectReference) -> Encounter:
        """After *subject* leaves the order: the same combatant stays next,
        or, when the leaver was the last of the round, the next round
        starts at the top. Raises ``ValueError`` when it is not in the order
        or is the only combatant."""
        index = next(
            (i for i, e in enumerate(self.order) if e.subject == subject), None
        )
        if index is None:
            raise ValueError("not in the Initiative order")
        if len(self.order) == 1:
            raise ValueError("the last combatant can't leave; end the encounter")
        order = self.order[:index] + self.order[index + 1 :]
        upcoming, round_ = self.upcoming, self.round
        if index < upcoming:
            upcoming -= 1
        elif upcoming == len(order):
            upcoming, round_ = 0, round_ + 1
        return self.model_copy(
            update={
                "order": order,
                "upcoming": upcoming,
                "round": round_,
                "reactions_spent": tuple(
                    r for r in self.reactions_spent if r.subject != subject
                ),
                "readied": tuple(r for r in self.readied if r.reactor != subject),
            }
        )


class TurnCoordination(_Model):
    """A story's actor-turn coordination (CRD Issue 15c, contract G1), and
    its encounter state while combat is tracked (ADR-015b 15b-48).

    Changed only by explicit GameMaster edges (``begin_turn``/``end_turn``,
    starting and ending an encounter) and the movement a delivered Turn
    spends. Outside an encounter nothing schedules whose turn is next; inside
    one, a turn begins only for the next combatant in the recorded order.
    Holds no hit points, conditions, effects or pending state. ``sizes``
    holds the map tokens' sizes the GameMaster determined (#231 M2,
    :class:`SizeFinding`), in or out of a fight.
    """

    active: ActiveTurn | None = None
    next_instance: int = Field(default=1, ge=1)
    #: Once-per-turn uses taken in the active turn (Cleave); a new turn
    #: clears them.
    uses: tuple[TurnUse, ...] = ()
    encounter: Encounter | None = None
    sizes: tuple[SizeFinding, ...] = ()

    @model_serializer(mode="wrap")
    def _legacy_form(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        # No size remembered: dumps as stored before the field, so a paused
        # sequence's exact reads still match (sequence.py _read).
        out: dict[str, Any] = handler(self)
        if not self.sizes:
            out.pop("sizes", None)
        return out


class ZeroHitPointTreatment(_Model):
    """How a continuing creature is treated when it drops to 0 Hit Points
    (CRD Issue 15c; ``play.damage_and_healing`` falling unconscious / monster
    death), recorded per subject.

    ``subject`` is the source treatment that applies to it: ``character``
    (unconscious and dying) or ``monster`` (dies). ``gamemaster_exception``
    records the GameMaster's per-subject choice to treat a monster like a
    character (``treat_as_character``), which the source admits for an
    individual monster only. A template's location in a Monsters or Animals
    section never decides it; an unrecorded treatment refuses an operation
    that would reduce the creature to 0 Hit Points.
    """

    subject: Literal["character", "monster"]
    gamemaster_exception: Literal["treat_as_character"] | None = None

    @model_validator(mode="after")
    def exception_only_for_a_monster(self) -> Self:
        if self.gamemaster_exception is not None and self.subject != "monster":
            raise ValueError("the treat-as-character exception applies to a monster")
        return self

    @property
    def as_character(self) -> bool:
        return self.subject == "character" or self.gamemaster_exception is not None


class TurnSlashing(_Model):
    """Slashing damage a creature took during one turn (CRD Issue 15d):
    ``instance`` is the coordination's active turn instance when it took it
    (0: no turn was active), ``taken`` the total after damage responses."""

    instance: int = Field(ge=0)
    taken: int = Field(ge=0)


class CreatureState(_SharedState):
    """The persistent mechanical state of one continuing creature instance.

    ``template_record_key`` is the accepted stat block it is an instance of;
    the template never holds mutable state. Two creatures of one template are
    two documents. ``creature_type`` and ``speeds`` record source choices that
    differ from the template (a familiar's chosen type; Investment of the
    Chain Master's fly or swim speed), independent of template and association.
    """

    template_record_key: str = Field(min_length=1)
    summon: SummonOrigin | None = None
    creature_type: CreatureType | None = None
    speeds: tuple[SpeedGrant, ...] | None = None
    presence: CreaturePresence | None = None
    #: CRD Issue 15c: the recorded zero-HP treatment (see the class above).
    zero_hit_point_treatment: ZeroHitPointTreatment | None = None
    #: CRD Issue 15c: a source-open Humanoid's recorded species (see the
    #: class above). ``None``: not recorded, never "not an Elf".
    species: CreatureSpeciesSelection | None = None
    #: CRD Issue 15d (#231): its rests, as the GameMaster names them for it
    #: (``rest`` with ``subject``). ``None``: it has never rested in play.
    rest_anchors: RestAnchors | None = None
    #: CRD Issue 15d (#231): it took damage of a type its Regeneration names
    #: since its last turn began, so the trait doesn't function when its next
    #: turn begins (which clears this). ``None``/false: nothing suppresses it.
    regeneration_suppressed: bool | None = None
    #: CRD Issue 15d (#231): the Slashing damage it took in one turn, for a
    #: trait that turns on it (Loathsome Limbs, :mod:`.troll_limbs`). A tally
    #: of another turn counts as none, so nothing clears it.
    turn_slashing: TurnSlashing | None = None
